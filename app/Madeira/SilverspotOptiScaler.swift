// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): OptiScaler as an optional per-game download, so a game with only FSR or XeSS reaches MetalFX through
// DLSS on MetalFX (brief G2, on top of G1). Off by default; not tried on a device.

import CryptoKit
import Foundation

// OptiScaler (https://github.com/optiscaler/OptiScaler, GPL-3.0, like Silverspot) takes a game's DLSS, FSR 2+ or XeSS calls and hands
// them to another upscaler. Its authors warn that anti-cheat may ban players who use it online.
// - The download: OptiScaler's own release, unchanged, repacked as .tar.xz by .github/workflows/silverspot-optiscaler.yml (iOS cannot
//   unpack its .7z) and published with upstream's source as the prerelease optiscaler-<tag>. Pinned below by size and SHA-256,
//   unpacked with Wine Mono's reader into Application Support/Silverspot/OptiScaler/<tag> (not backed up). Nothing is bundled.
// - Per game: optiscaler = 1 in the game's own file (the game page's row). Refused for a game in `online` (Steam App IDs) or whose
//   folder holds an anti-cheat program (BCDProtection's names): there the row is locked and nothing is placed.
// - At a start (SilverspotDefaults.lines, before Wine): OptiScaler.dll goes next to the game's program as winmm.dll (version.dll when
//   the game has its own winmm.dll), with OptiScaler.ini set to hand Direct3D 11 and 12 to DLSS (Dx11Upscaler=dlss, Dx12Upscaler=dlss),
//   WINEDLLOVERRIDES gets that name as n,b, and DLSS on MetalFX turns on for the session (SilverspotDLSS). The files placed are listed
//   in silverspot-optiscaler.json beside them; a later start without optiscaler = 1 takes exactly those away (only if unchanged).
// - A crash with it on turns both off for the game (SilverspotDLSS.sessionEnded). Log tag: [optiscaler].
enum SilverspotOptiScaler {
    static let key = "optiscaler"

    enum Pin {
        static let tag = "v0.9.5"
        static let url = URL(string: "https://github.com/sytsu/Silverspot/releases/download/optiscaler-\(tag)/optiscaler-\(tag).tar.xz")!
        /// From the workflow's summary (run 47278646495, from Optiscaler_0.9.5-final.20261116.7z). Empty: nothing is offered.
        static let sha256 = "328a1fd03b69aa9fef62dbff507de8ee19c2cdedf216701dadf287adf24ffe56"
        static let bytes: Int64 = 90_053_976
    }
    static var offered: Bool { !Pin.sha256.isEmpty }

    /// Steam games that are played online, where OptiScaler is refused whatever their folder holds.
    static let online: Set<Int> = [
        730, 570, 440, 578080, 1172470, 252490, 359550, 1085660, 230410, 1422450, 2357570, 1938090, 236390, 238960, 2073850,
        1599340, 1203220, 218620, 1240440, 1517290, 2139460, 444090, 291550, 1665460,
    ]

    // MARK: Download

    static var root: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Silverspot/OptiScaler", isDirectory: true)
    }
    static var folder: URL { root.appendingPathComponent(Pin.tag, isDirectory: true) }
    static var downloaded: Bool { FileManager.default.fileExists(atPath: folder.appendingPathComponent("OptiScaler.dll").path) }

    nonisolated(unsafe) private(set) static var downloading = false
    private static let lock = NSLock()

    /// Fetches and unpacks the pinned package once (in the background); `done` gets nil or what went wrong, on the main queue.
    static func download(done: @escaping (String?) -> Void = { _ in }) {
        lock.lock()
        guard offered, !downloaded, !downloading else { lock.unlock(); return }
        downloading = true
        lock.unlock()
        func finish(_ error: String?) {
            lock.lock(); downloading = false; lock.unlock()
            LogStore.shared.log("[optiscaler] \(Pin.tag): " + (error ?? "downloaded and unpacked"))
            DispatchQueue.main.async { done(error) }
        }
        LogStore.shared.log("[optiscaler] downloading OptiScaler \(Pin.tag) (\(Pin.bytes >> 20) MB)")
        URLSession.shared.downloadTask(with: Pin.url) { file, response, error in
            guard let file, (response as? HTTPURLResponse)?.statusCode == 200 else {
                return finish("download failed (\(error?.localizedDescription ?? "HTTP \((response as? HTTPURLResponse)?.statusCode ?? 0)"))")
            }
            do {
                let fm = FileManager.default
                guard try WineMonoInstaller.sha256(of: file) == Pin.sha256 else { return finish("the download's SHA-256 is not the pinned one; not used") }
                let staging = root.appendingPathComponent(".unpack-\(UUID().uuidString)", isDirectory: true)
                defer { try? fm.removeItem(at: staging) }
                try WineMonoInstaller.unpack(tarXZ: file, into: staging)
                guard fm.fileExists(atPath: staging.appendingPathComponent("OptiScaler.dll").path) else { return finish("the package has no OptiScaler.dll") }
                try? fm.removeItem(at: folder)
                try fm.moveItem(at: staging, to: folder)
                var values = URLResourceValues(); values.isExcludedFromBackup = true
                var r = root; try? r.setResourceValues(values)
                finish(nil)
            } catch {
                finish("unpacking failed (\(error.localizedDescription))")
            }
        }.resume()
    }

    // MARK: Per game

    /// Why OptiScaler is refused for this game, or nil.
    static func refusal(appID: Int?, gameRoot: URL?) -> String? {
        if let appID, online.contains(appID) { return "an online game: anti-cheat may ban players who use OptiScaler" }
        guard let gameRoot, let top = try? FileManager.default.contentsOfDirectory(atPath: gameRoot.path) else { return nil }
        var names = top
        for dir in top.prefix(200) {
            if let inner = try? FileManager.default.contentsOfDirectory(atPath: gameRoot.appendingPathComponent(dir).path) { names += inner.prefix(200) }
        }
        if let hit = names.first(where: { BCDProtection.names($0) }) { return "the game ships an anti-cheat program (\(hit))" }
        return nil
    }

    struct Placed: Codable { var files: [String: String] }   // file name in the program's folder → SHA-256 as placed

    static let markerName = "silverspot-optiscaler.json"

    /// Set by linesAtStart: OptiScaler is in place for this session.
    nonisolated(unsafe) private(set) static var placedThisSession = false

    /// At a start, before Wine (SilverspotDefaults.lines, ahead of SilverspotDLSS).
    static func linesAtStart() -> [(String, String)] {
        placedThisSession = false
        guard let entry = LibraryModel.shared.activeEntry, entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) else { return [] }
        let dir = program.deletingLastPathComponent()
        let profile = GameProfile(windowsPath: entry.windowsPath)
        guard profile.get(key) == "1" else { removePlaced(in: dir); return [] }
        if let why = refusal(appID: entry.steamAppID, gameRoot: SilverspotSkipIntro.root(ofProgram: program)) {
            LogStore.shared.log("[optiscaler] not used: \(why)")
            removePlaced(in: dir)
            return []
        }
        guard downloaded else {
            LogStore.shared.log("[optiscaler] optiscaler = 1, but OptiScaler is not downloaded yet" + (offered ? " (downloading now; ready at the next start)" : " (not offered in this build)"))
            download()
            return []
        }
        do {
            let name = try place(in: dir)
            var overrides = getenv("WINEDLLOVERRIDES").map { String(cString: $0) } ?? ""
            let dll = (name as NSString).deletingPathExtension
            if !overrides.lowercased().contains(dll + "=") { overrides += (overrides.isEmpty ? "" : ";") + dll + "=n,b" }
            setenv("WINEDLLOVERRIDES", overrides, 1)
            placedThisSession = true
            LogStore.shared.log("[optiscaler] \(Pin.tag) in place as \(name) (FSR and XeSS handed to DLSS on MetalFX); WINEDLLOVERRIDES=\(overrides)")
        } catch {
            LogStore.shared.log("[optiscaler] not placed: \(error.localizedDescription)")
        }
        return []
    }

    /// Copies OptiScaler.dll and its ini next to the program; returns the DLL's name there.
    static func place(in dir: URL) throws -> String {
        let fm = FileManager.default
        let marker = dir.appendingPathComponent(markerName)
        var placed = (try? JSONDecoder().decode(Placed.self, from: Data(contentsOf: marker)))?.files ?? [:]
        let ours = { (n: String) in placed[n] != nil }
        guard let name = ["winmm.dll", "version.dll"].first(where: { ours($0) || !fm.fileExists(atPath: dir.appendingPathComponent($0).path) }) else {
            throw NSError(domain: "SilverspotOptiScaler", code: 1, userInfo: [NSLocalizedDescriptionKey: "the game has its own winmm.dll and version.dll"])
        }
        guard !fm.fileExists(atPath: dir.appendingPathComponent("OptiScaler.ini").path) || ours("OptiScaler.ini") else {
            throw NSError(domain: "SilverspotOptiScaler", code: 2, userInfo: [NSLocalizedDescriptionKey: "the game folder already has an OptiScaler.ini (someone else's install)"])
        }
        let dllSource = folder.appendingPathComponent("OptiScaler.dll")
        let dllTarget = dir.appendingPathComponent(name)
        try? fm.removeItem(at: dllTarget)
        try fm.copyItem(at: dllSource, to: dllTarget)
        let ini = iniText(try String(contentsOf: folder.appendingPathComponent("OptiScaler.ini"), encoding: .utf8))
        let iniTarget = dir.appendingPathComponent("OptiScaler.ini")
        try Data(ini.utf8).write(to: iniTarget, options: .atomic)
        placed = [name: try WineMonoInstaller.sha256(of: dllTarget), "OptiScaler.ini": try WineMonoInstaller.sha256(of: iniTarget)]
        try JSONEncoder().encode(Placed(files: placed)).write(to: marker, options: .atomic)
        return name
    }

    /// OptiScaler's own ini with Direct3D 11 and 12 handed to DLSS.
    static func iniText(_ text: String) -> String {
        var lines = text.components(separatedBy: "\n")
        for (k, v) in [("Dx11Upscaler", "dlss"), ("Dx12Upscaler", "dlss")] {
            if let i = lines.firstIndex(where: { $0.trimmingCharacters(in: .whitespaces).hasPrefix(k + "=") }) { lines[i] = "\(k)=\(v)" }
            else { lines.insert("\(k)=\(v)", at: min(1, lines.count)) }
        }
        return "; Silverspot (SilverspotOptiScaler.swift): Dx11Upscaler and Dx12Upscaler set to dlss (DLSS on MetalFX)\n" + lines.joined(separator: "\n")
    }

    /// Takes away what a start placed, file by file, only where it is unchanged.
    static func removePlaced(in dir: URL) {
        let fm = FileManager.default
        let marker = dir.appendingPathComponent(markerName)
        guard let data = try? Data(contentsOf: marker), let placed = try? JSONDecoder().decode(Placed.self, from: data) else { return }
        var kept: [String] = []
        for (name, sha) in placed.files {
            let url = dir.appendingPathComponent(name)
            if (try? WineMonoInstaller.sha256(of: url)) == sha { try? fm.removeItem(at: url) } else if fm.fileExists(atPath: url.path) { kept.append(name) }
        }
        try? fm.removeItem(at: marker)
        LogStore.shared.log("[optiscaler] taken out of the game's folder" + (kept.isEmpty ? "" : " (left, changed since: \(kept.joined(separator: ", ")))"))
    }

    /// A crash with it on (SilverspotDLSS.sessionEnded): off for the game.
    static func crashed(_ windowsPath: String) {
        guard placedThisSession else { return }
        placedThisSession = false
        GameProfile(windowsPath: windowsPath).set(key, "0")
        LogStore.shared.log("[optiscaler] off for the game after the crash (optiscaler = 0 in its own settings)")
    }
}

// MARK: The game page (Direct3D group)

extension BCDGamePageLive {
    static let silverspotDLSSRow = "silverspot.dlss"
    static let silverspotOptiScalerRow = "silverspot.optiscaler"

    func silverspotUpscalerRows(_ game: BCDGame, _ entry: LibraryEntry) -> [BCDGameSetting] {
        let profile = GameProfile(windowsPath: entry.windowsPath)
        var rows = [
            BCDGameSetting(id: Self.silverspotDLSSRow, title: "DLSS on MetalFX", kind: .toggle,
                           value: profile.get(SilverspotDLSS.key) == "1" ? "1" : "0", defaultValue: "0",
                           note: "The game's DLSS Super Resolution runs on MetalFX's temporal scaler (Direct3D 11 and 12). Turns on Report an "
                             + "NVIDIA GPU for the game's sessions; then pick DLSS in the game's options. Turns itself off after a crash. "
                             + "Not tried on a device yet. From the next start."),
        ]
        guard SilverspotOptiScaler.offered else { return rows }
        let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath)
        let why = SilverspotOptiScaler.refusal(appID: entry.steamAppID, gameRoot: program.map { SilverspotSkipIntro.root(ofProgram: $0) })
        let size = SilverspotOptiScaler.Pin.bytes >> 20
        rows.append(BCDGameSetting(id: Self.silverspotOptiScalerRow, title: "OptiScaler (FSR and XeSS to DLSS)", kind: .toggle,
                                   value: profile.get(SilverspotOptiScaler.key) == "1" && why == nil ? "1" : "0", defaultValue: "0",
                                   note: "For a game with only FSR or XeSS: OptiScaler (GPL-3.0, optiscaler/OptiScaler on GitHub) hands its upscaler "
                                     + "to DLSS on MetalFX, which it turns on too. "
                                     + (SilverspotOptiScaler.downloaded ? "Downloaded. " : "A \(size) MB download the first time. ")
                                     + "Never with online games: anti-cheat may ban players. Not tried on a device yet. From the next start.",
                                   locked: why.map { "Not for this game: \($0)." }))
        return rows
    }

    /// True when `setting` was one of the rows above (called from silverspotBackendSet).
    func silverspotUpscalerSet(_ setting: String, to value: String, for game: BCDGame) -> Bool {
        switch setting {
        case Self.silverspotDLSSRow:
            setLine(game, SilverspotDLSS.key, value == "1" ? "1" : "")
        case Self.silverspotOptiScalerRow:
            setLine(game, SilverspotOptiScaler.key, value == "1" ? "1" : "")
            if value == "1" { SilverspotOptiScaler.download { [weak self] _ in self?.onChange?() } }
        default:
            return false
        }
        onChange?()
        return true
    }
}
