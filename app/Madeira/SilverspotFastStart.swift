// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-10): faster starts for every game by default, with a check on the device and a fall back per game.

import Foundation

// Until now everything that makes a second start fast beyond the translation cache's IR waited behind experimental-speed = 1 for a
// device pass: translated ARM64 code kept and placed (roadmap C3/C4a), Prepare's ahead-of-time stage (C4b) and its code maps (C4c),
// the cache file kept across app updates, DXMT's 64-bit shader cache, Direct3D 12's pipeline archives and their manifest (S1, S6),
// the shader scavenger (S7) and the cache's size limit. Now they are on unless bcd.cfg says fast-starts = 0, and two things stand in
// for the device pass:
//
//   1. The kept ARM64 code checks itself. SILVERSPOT_FEX_NATIVECACHE=auto (build/fex-ircache/SilverspotIRCache.cpp): on this device,
//      for this game, kept blocks are translated again and compared until 256 came out the same; only then is kept code placed, and
//      one block in 32 is still compared after that. One block that differs turns kept code off for the game (a marker beside the
//      cache file; the game page's "Check kept code again" removes it).
//   2. A start with them that crashes, or ends by itself before its first frame, "falls back": that game's next starts are plain
//      (as with fast-starts = 0), until the game page's "Try faster starts again". A plain start that goes wrong the same way
//      clears the fall back: they were not the cause.
//
// A line the player wrote (env.SILVERSPOT_FEX_NATIVECACHE, a switch set by hand in Settings, silverspot-aot = 0, ...) always wins
// and never falls back. The lanes (the C runtime, middleware, Godot, .NET, a game's ARM64 build) and frame pacing stay behind
// experimental-speed. Log tag: [fast-start]. Not tried on a device: docs/silverspot/fast-starts.md.
enum SilverspotFastStart {
    static let key = "fast-starts"
    static let fellBackKey = "silverspot.fastStart.fellBack"
    static let rowID = "silverspot.fastStart"
    static let checkRowID = "silverspot.fastStart.check"
    static let envName = "SILVERSPOT_FEX_NATIVECACHE"
    static let gameEnv = "SILVERSPOT_FEX_NATIVECACHE_GAME"

    /// fast-starts: "0" off; anything else, or no line, on. Pure.
    static func enabled(_ setting: String?) -> Bool { setting != "0" }

    /// What the cache switches default to: on with fast-starts or experimental-speed, off for a game that fell back. Pure.
    static func byDefault(fastStarts: String?, experimentalSpeed: Bool, fellBack: Bool) -> Bool {
        (enabled(fastStarts) || experimentalSpeed) && !fellBack
    }

    /// The name a game's check files carry (SILVERSPOT_FEX_NATIVECACHE_GAME): FNV-1a of its path, case ignored. Pure.
    static func gameID(_ windowsPath: String) -> String {
        var h: UInt64 = 0xcbf29ce484222325
        for b in windowsPath.lowercased().utf8 { h = (h ^ UInt64(b)) &* 0x100000001b3 }
        return String(format: "%016llx", h)
    }

    /// What a session's end means. Pure (tests/host/check-silverspot-fast-starts.py runs it on macOS).
    ///   .fallBack(reason): a start with faster starts went wrong.
    ///   .restore: a plain start (after a fall back) went wrong too, so they were not the cause.
    enum Verdict: Equatable { case none, fallBack(String), restore }
    static func verdict(fast: Bool, plain: Bool, crashStatus: UInt32?, presents: Int, quitRequested: Bool) -> Verdict {
        let wrong: String?
        if let crashStatus { wrong = String(format: "crashed (%08x)", crashStatus) }
        else if presents == 0 && !quitRequested { wrong = "ended before its first frame" }
        else { wrong = nil }
        guard let wrong else { return .none }
        if fast { return .fallBack("a start with faster starts \(wrong)") }
        return plain ? .restore : .none
    }

    /// The check files of a game among a folder's names: (kept code refused, blocks that came out the same). Pure.
    static func checkState(names: [String], gameID: String, counts: (String) -> Int) -> (refused: Bool, same: Int) {
        var refused = false, same = 0
        for name in names where name.contains("-" + gameID + ".") {
            if name.hasSuffix(".ssnd") { refused = true }
            if name.hasSuffix(".ssnt") { same = max(same, counts(name)) }
        }
        return (refused, same)
    }

    // MARK: state

    static func fellBack(_ windowsPath: String) -> String? {
        (UserDefaults.standard.dictionary(forKey: fellBackKey) as? [String: String])?[windowsPath]
    }

    static func setFellBack(_ reason: String?, _ windowsPath: String) {
        var all = (UserDefaults.standard.dictionary(forKey: fellBackKey) as? [String: String]) ?? [:]
        all[windowsPath] = reason
        UserDefaults.standard.set(all, forKey: fellBackKey)
    }

    private static let lock = NSLock()
    private static var current: (path: String, title: String, fast: Bool)?
    private static var nativeByUs = false
}

extension SilverspotFastStart {
    /// The launch worker, first thing in SilverspotFastLoad.apply (the cache switches read plainThisStart after it). The game's own
    /// env lines and bcd.cfg's are exported after this and win.
    static func applyAtStart() {
        lock.lock(); current = nil; lock.unlock()
        if nativeByUs { unsetenv(envName); unsetenv(gameEnv); nativeByUs = false }
        SilverspotTranslationCache.plainThisStart = false
        guard SilverspotTranslationCache.fastStarts || SilverspotTranslationCache.experimentalSpeed else { return }
        let entry = LibraryModel.shared.activeEntry.flatMap { $0.desktop == true ? nil : $0 }
        if let entry, let fell = fellBack(entry.windowsPath) {
            SilverspotTranslationCache.plainThisStart = true
            lock.lock(); current = (entry.windowsPath, entry.title, false); lock.unlock()
            LogStore.shared.log("[fast-start] \(entry.title): a plain start (fell back: \(fell))")
            return
        }
        if SilverspotTranslationCache.on, getenv(envName) == nil {
            setenv(envName, "auto", 1)
            setenv(gameEnv, gameID(entry?.windowsPath ?? "desktop"), 1)
            nativeByUs = true
        }
        guard let entry else { return }
        lock.lock(); current = (entry.windowsPath, entry.title, true); lock.unlock()
        LogStore.shared.log("[fast-start] \(entry.title): kept ARM64 code checks itself on this device (\(envName)=auto), caches on "
                            + "(fast-starts = 0 in bcd.cfg turns them off)")
    }

    /// The session applyAtStart saw has ended (LibraryModel.silverspotCRTSessionEnded, so never Prepare's ahead-of-time stage).
    static func sessionEnded(crashStatus: UInt32?, presents: Int, quitRequested: Bool) {
        lock.lock(); let session = current; current = nil; lock.unlock()
        SilverspotTranslationCache.plainThisStart = false
        guard let s = session else { return }
        switch verdict(fast: s.fast, plain: !s.fast, crashStatus: crashStatus, presents: presents, quitRequested: quitRequested) {
        case .none: return
        case .fallBack(let reason):
            let day = DateFormatter.localizedString(from: Date(), dateStyle: .medium, timeStyle: .none)
            setFellBack("\(reason), \(day)", s.path)
            LogStore.shared.log("[fast-start] \(s.title): \(reason); its next start is plain")
        case .restore:
            setFellBack(nil, s.path)
            LogStore.shared.log("[fast-start] \(s.title): a plain start went wrong too, so faster starts were not the cause: they are back on")
        }
    }

    /// The check files of a game in the translation cache's folder.
    static func checkState(_ windowsPath: String) -> (refused: Bool, same: Int) {
        guard let folder = SilverspotFastLoad.translationCacheFolder,
              let names = try? FileManager.default.contentsOfDirectory(atPath: folder.path) else { return (false, 0) }
        return checkState(names: names, gameID: gameID(windowsPath)) { name in
            let text = (try? String(contentsOf: folder.appendingPathComponent(name), encoding: .utf8)) ?? ""
            return Int(text.split(whereSeparator: { $0 == " " || $0 == "\n" }).last ?? "") ?? 0
        }
    }

    /// "Check kept code again": the game's check files go, so its next start compares from the beginning.
    static func clearCheck(_ windowsPath: String) {
        guard let folder = SilverspotFastLoad.translationCacheFolder,
              let names = try? FileManager.default.contentsOfDirectory(atPath: folder.path) else { return }
        let id = gameID(windowsPath)
        for name in names where name.contains("-" + id + ".") && (name.hasSuffix(".ssnd") || name.hasSuffix(".ssnt")) {
            try? FileManager.default.removeItem(at: folder.appendingPathComponent(name))
        }
    }
}

extension BCDGamePageLive {
    /// The game page's Faster starts rows: after a fall back, the way back; after the device check refused the kept code, likewise.
    func silverspotFastStartRows(_ game: BCDGame) -> [BCDGameSetting] {
        guard let entry = entry(for: game), entry.desktop != true else { return [] }
        var rows: [BCDGameSetting] = []
        if let fell = SilverspotFastStart.fellBack(entry.windowsPath) {
            rows.append(BCDGameSetting(id: SilverspotFastStart.rowID, title: "Try faster starts again", kind: .action,
                                       note: "This game's last start with kept code and caches went wrong (\(fell)), so it starts plain: everything "
                                           + "is translated and compiled again each time. Its next start tries them again."))
        }
        if SilverspotFastStart.checkState(entry.windowsPath).refused {
            rows.append(BCDGameSetting(id: SilverspotFastStart.checkRowID, title: "Check kept code again", kind: .action,
                                       note: "On this device a block of this game's code came out different when it was translated a second "
                                           + "time, so Silverspot does not reuse its translated ARM64 code (it still reuses the step before). "
                                           + "Its next start compares from the beginning."))
        }
        return rows
    }

    /// True when `setting` was one of the rows.
    func silverspotFastStartSet(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotFastStart.rowID || setting == SilverspotFastStart.checkRowID else { return false }
        if let entry = entry(for: game) {
            if setting == SilverspotFastStart.rowID { SilverspotFastStart.setFellBack(nil, entry.windowsPath) }
            else { SilverspotFastStart.clearCheck(entry.windowsPath) }
        }
        onChange?()
        return true
    }
}
