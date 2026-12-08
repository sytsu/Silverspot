// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): roadmap S9, asynchronous pipelines (opt-in per game; only the player turns it on).

import Foundation

// A new Metal pipeline takes tens of milliseconds to compile, and the frame that first draws with it waits. With `async-pipelines`
// on, the draw is skipped instead, for at most a budget, while the pipeline compiles on DXMT's thread pool (Direct3D 10 and 11,
// tools/patch-dxmt-async-pipelines.py) or on madeira-d3d12's background builders (Direct3D 12, the same switch as pso-async). An
// object or an effect can then be missing for a few frames: a correctness trade-off, so it is never on by default and AutoTune
// (SilverspotAdvice, roadmap R1) only mentions it.
//
//   async-pipelines = 1        a game's own file wins over bcd.cfg; 100 ms budget, after which the frame waits as before
//   async-pipelines = 2...1000 the budget in ms (Direct3D 10 and 11; Direct3D 12 has no budget)
//
// The app sets SILVERSPOT_ASYNC_PIPELINES for the session, and MADEIRA_D3D11_SRC = 1 when nothing set it, because a 64-bit game's
// patched Direct3D 11 is d3d11-src.dll. Log tag: [async-pipelines].
enum SilverspotAsyncPipelines {
    static let key = "async-pipelines"
    static let envName = "SILVERSPOT_ASYNC_PIPELINES"

    /// Pure: the environment value for a setting: nil when off, "1" (100 ms) or a budget in ms from 2 to 1000.
    static func envValue(_ setting: String?) -> String? {
        guard let s = setting?.trimmingCharacters(in: .whitespaces), let n = Int(s), n > 0 else { return nil }
        return n == 1 ? "1" : String(min(n, 1000))
    }

    /// Pure: the budget in ms an environment value gives.
    static func budget(_ value: String) -> Int { value == "1" ? 100 : Int(value) ?? 100 }

    static func setting(for entry: LibraryEntry) -> String? {
        GameProfile(windowsPath: entry.windowsPath).get(key) ?? MadeiraConfig.get(key)
    }

    static func on(_ entry: LibraryEntry) -> Bool { envValue(setting(for: entry)) != nil }

    private static var ownsD3D11Src = false

    /// The launch worker, before Wine starts (SilverspotFastLoad.apply).
    static func applyAtStart() {
        if ownsD3D11Src { unsetenv("MADEIRA_D3D11_SRC"); ownsD3D11Src = false }
        guard let entry = LibraryModel.shared.activeEntry, let v = envValue(setting(for: entry)) else {
            unsetenv(envName)
            return
        }
        setenv(envName, v, 1)
        if getenv("MADEIRA_D3D11_SRC") == nil {
            setenv("MADEIRA_D3D11_SRC", "1", 1)
            ownsD3D11Src = true
        }
        LogStore.shared.log("[async-pipelines] \(entry.title): a draw whose new pipeline is still compiling is skipped for up to "
                            + "\(budget(v)) ms instead of waiting; an object can be missing for a few frames")
    }
}
