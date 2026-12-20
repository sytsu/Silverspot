// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): Prepare's first stage, translating a 64-bit game's code ahead of time (roadmap C4b).
//
// With the switch on (silverspot-aot = 1; or fast-starts, the default, or experimental-speed = 1, unless silverspot-aot = 0), Prepare first starts
// silverspot-aot.exe (build/silverspot-aot/, shipped in arm64ec-windows) in the game's place: the same prefix, settings and
// environment, with the game's executable name in SILVERSPOT_AOT_AS so FEX loads that game's configuration and keeps the blocks in
// the cache file the game reads. It finds the block starts in the game's PE files (C4c), compiles each through FEX with the
// translation cache on, and ends by itself: no window, CPU only, so it runs with the screen locked under Prepare's
// continued-processing task. Then Prepare goes on as before: the game runs and what it uses beyond that is translated too.
// Resumable: the checkpoint in C:\ProgramData\Silverspot\AOT\<game>\ lets an interrupted run continue where it stopped.
// 64-bit games only: 32-bit code is translated by FEX's WOW64 module, which silverspot-aot.exe's process does not have.
// Log tag: [aot].

import Darwin
import Foundation

enum SilverspotAOT {
    static let key = "silverspot-aot"

    /// The switch; without it, on with fast-starts (the default; SilverspotFastStart.swift) or experimental-speed = 1.
    static var enabled: Bool {
        switch MadeiraConfig.get(key) {
        case "1": return true
        case "0": return false
        default: return SilverspotTranslationCache.fastStarts || MadeiraConfig.get("experimental-speed") == "1"
        }
    }

    struct Plan {
        let entry: UUID
        let folder: String       // Windows path of the game's install folder
        let main: String         // its main executable, relative to the folder ("" lets the compiler pick the largest .exe)
        let state: URL           // checkpoint and progress, on this device
        let stateWindows: String
        let workers: Int
    }

    private static let lock = NSLock()
    private static var armed: Plan?
    private static var live = false

    private static func log(_ line: String) { LogStore.shared.log("[aot] " + line) }

    /// What the stage would do for `entry`, or nil when it does not apply (a 32-bit game, no drive).
    static func plan(for entry: LibraryEntry) -> Plan? {
        guard entry.bits != 32, entry.desktop != true, let drive = GameLibrary.driveC else { return nil }
        let steam = entry.steamAppID != nil
        let folder = steam ? entry.relativePath : (entry.relativePath as NSString).deletingLastPathComponent
        var main = steam ? (entry.steamProgram ?? "") : (entry.relativePath as NSString).lastPathComponent
        if main.isEmpty { main = largestProgram(in: drive.appendingPathComponent(folder, isDirectory: true)) ?? "" }
        let name = entry.steamAppID.map { "steam-\($0)" } ?? entry.id.uuidString
        let state = "ProgramData/Silverspot/AOT/" + name
        return Plan(entry: entry.id, folder: "C:\\" + folder.replacingOccurrences(of: "/", with: "\\"), main: main,
                    state: drive.appendingPathComponent(state, isDirectory: true),
                    stateWindows: "C:\\" + state.replacingOccurrences(of: "/", with: "\\"), workers: 1)   // one compiling thread (silverspot-aot.cpp)
    }

    /// The next launch of `plan.entry` starts the compiler instead of the game (applyLaunch, on the launch worker).
    static func arm(_ plan: Plan) {
        try? FileManager.default.createDirectory(at: plan.state, withIntermediateDirectories: true)
        resetAfterUpdate(plan.state)
        lock.lock(); armed = plan; lock.unlock()
        log("armed: \(plan.folder) main=\(plan.main.isEmpty ? "(largest .exe)" : plan.main) workers=\(plan.workers)")
    }

    /// Silverspot (2026-12-08): another app build may bring another FEX, whose translation cache starts over, so the checkpoint's
    /// "done" modules are compiled again (from the static map and the recorded code maps, SilverspotCodeMap.h). With the same FEX
    /// the cache is kept and the run is quick: every start is found in the cache.
    static func resetAfterUpdate(_ state: URL) {
        let stamp = state.appendingPathComponent("aot-build.txt")
        let build = SilverspotReadiness.build
        guard (try? String(contentsOf: stamp, encoding: .utf8)) != build else { return }
        let checkpoint = state.appendingPathComponent("aot-checkpoint.txt")
        if FileManager.default.fileExists(atPath: checkpoint.path) {
            try? FileManager.default.removeItem(at: checkpoint)
            log("another app build since the last run: every module is compiled again")
        }
        try? build.write(to: stamp, atomically: true, encoding: .utf8)
    }

    static func disarm() {
        lock.lock(); armed = nil; lock.unlock()
    }

    /// Silverspot (2026-12-21): the stage stopped handling block starts on this app build (SilverspotPrepare's stall watch ended it). Prepare
    /// then goes straight to the game for this game until another build comes, whose FEX may not stop the same way.
    static func stalled(_ plan: Plan) -> Bool {
        (try? String(contentsOf: plan.state.appendingPathComponent("aot-stalled.txt"), encoding: .utf8)) == SilverspotReadiness.build
    }

    static func markStalled(_ plan: Plan) {
        try? FileManager.default.createDirectory(at: plan.state, withIntermediateDirectories: true)
        try? SilverspotReadiness.build.write(to: plan.state.appendingPathComponent("aot-stalled.txt"), atomically: true, encoding: .utf8)
        log("stalled on this build: Prepare goes straight to the game until the next app build")
    }

    /// Library.applyEnvironment, after configureLaunch: the armed entry's launch runs silverspot-aot.exe with the game's environment.
    /// Any other launch: nothing set (SILVERSPOT_AOT_AS removed).
    static func applyLaunch(for entry: UUID) {
        lock.lock()
        let plan = armed?.entry == entry ? armed : nil
        if plan != nil { armed = nil; live = true }
        lock.unlock()
        guard let plan else { unsetenv("SILVERSPOT_AOT_AS"); return }
        func quoted(_ s: String) -> String { "\"\(s)\"" }
        let exe = plan.main.isEmpty ? "" : ((plan.main as NSString).lastPathComponent)
        setenv("MADEIRA_EXE", "C:\\windows\\system32\\silverspot-aot.exe", 1)
        setenv("MADEIRA_ARGS", [quoted(plan.folder), quoted(plan.main.replacingOccurrences(of: "\\", with: "/")), quoted(plan.stateWindows),
                                String(plan.workers)].joined(separator: " "), 1)
        if exe.isEmpty { unsetenv("SILVERSPOT_AOT_AS") } else { setenv("SILVERSPOT_AOT_AS", exe, 1) }
        setenv("MADEIRA_USE_ARM64EC", "1", 1)
        unsetenv("MADEIRA_DESKTOP")
        log("launch: silverspot-aot.exe for \(plan.folder) as \(exe.isEmpty ? "(unknown exe)" : exe)")
    }

    /// Library.finish: true once, when the session that ended was this stage (no game ran: no crash report, auto-tune or save timing).
    static func sessionEnded() -> Bool {
        lock.lock(); defer { lock.unlock() }
        let was = live
        live = false
        return was
    }

    /// Blocks handled so far and block starts in all, from the compiler's progress file.
    static func progress(_ plan: Plan) -> (compiled: Int, starts: Int)? {
        guard let text = try? String(contentsOf: plan.state.appendingPathComponent("aot-progress.txt"), encoding: .utf8) else { return nil }
        var compiled: Int?, starts: Int?
        for line in text.split(separator: "\n") {
            let words = line.split(separator: " ")
            guard words.count >= 2 else { continue }
            if words[0] == "compiled" { compiled = Int(words[1]) }
            if words[0] == "starts" { starts = Int(words[1]) }
        }
        guard let compiled, let starts else { return nil }
        return (compiled, starts)
    }

    /// Modules done and skipped, from the checkpoint (the last word about each file).
    static func outcome(_ plan: Plan) -> (done: Int, skipped: Int) {
        guard let text = try? String(contentsOf: plan.state.appendingPathComponent("aot-checkpoint.txt"), encoding: .utf8) else { return (0, 0) }
        var last: [String: String] = [:]
        for line in text.split(separator: "\n") {
            let words = line.split(separator: " ", maxSplits: 3)
            if words.count == 4 { last[String(words[3])] = String(words[0]) }
        }
        return (last.values.filter { $0 == "done" }.count, last.values.filter { $0 == "skip" }.count)
    }

    /// The largest .exe under `folder` (6 levels), relative to it: the compiler's own choice, so FEX's configuration can be the game's.
    private static func largestProgram(in folder: URL) -> String? {
        guard let walk = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: [.fileSizeKey, .isRegularFileKey],
                                                        options: [.skipsHiddenFiles]) else { return nil }
        var best: (path: String, size: Int)?
        for case let url as URL in walk {
            if walk.level > 6 { walk.skipDescendants(); continue }
            guard url.pathExtension.lowercased() == "exe",
                  let values = try? url.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey]), values.isRegularFile == true,
                  let size = values.fileSize, size > (best?.size ?? 0) else { continue }
            best = (String(url.standardizedFileURL.path.dropFirst(folder.standardizedFileURL.path.count + 1)), size)
        }
        return best?.path
    }
}
