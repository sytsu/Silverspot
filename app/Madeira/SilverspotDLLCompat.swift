// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): the ARM64EC middleware's fall back (roadmap N2's open item).

import Foundation

// build/wineserver/dll_compat.c maps Silverspot's ARM64EC builds of SDL2, OpenAL Soft, FAudio and zlib in place of a game's x64 copies
// when MADEIRA_DLL_COMPAT allows it. experimental-speed = 1 allows it for every game (SilverspotDefaults.apply). Until now a game that
// broke on it needed env.MADEIRA_DLL_COMPAT = 0 by hand. Now, like the C runtime lane (N1):
//
//   a start where the rule (experimental-speed, no env.MADEIRA_DLL_COMPAT line of the game's or bcd.cfg's) allowed it, and the log
//   says at least one library was mapped as ARM64EC, that crashes or ends by itself before its first frame, "falls back": that game's
//   next starts leave its own x64 copies in place, until the game page's "Try native middleware again".
//
// An env.MADEIRA_DLL_COMPAT line is the player's choice and never falls back. A start where nothing was mapped never falls back either:
// the middleware was not in it.
enum SilverspotDLLCompat {
    static let fellBackKey = "silverspot.dllCompat.fellBack"
    static let rowID = "silverspot.dllCompat"
    static let envName = "MADEIRA_DLL_COMPAT"

    /// True when this start's MADEIRA_DLL_COMPAT comes from the rule, not from a line the player wrote. Pure.
    static func byRule(experimentalSpeed: Bool, gameLine: String?, globalLine: String?) -> Bool {
        experimentalSpeed && gameLine == nil && globalLine == nil
    }

    /// The library a "[dll-compat] <name> <version> mapped as ARM64EC ..." line names, else nil. Pure.
    static func mappedName(_ raw: String) -> String? {
        guard let tag = raw.range(of: "[dll-compat] "), raw.contains(" mapped as ARM64EC ") else { return nil }
        let rest = raw[tag.upperBound...]
        guard let name = rest.split(separator: " ", maxSplits: 1).first, !name.isEmpty else { return nil }
        return String(name)
    }

    /// Why a start falls back, or nil. Pure (tests/host/check-silverspot-dll-compat-fallback.py runs it on macOS).
    static func verdict(byRule: Bool, mapped: [String], crashStatus: UInt32?, presents: Int, quitRequested: Bool) -> String? {
        guard byRule, !mapped.isEmpty else { return nil }
        let names = mapped.sorted().joined(separator: ", ")
        if let crashStatus { return String(format: "a start with native %@ crashed (%08x)", names, crashStatus) }
        if presents == 0 && !quitRequested { return "a start with native \(names) ended before its first frame" }
        return nil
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

    /// The session running now, when the rule allowed the middleware, and the libraries the log said were mapped in it (the launch
    /// worker sets it, the log's tail thread adds to it, the main thread reads it at the end; all under the lock).
    private static let lock = NSLock()
    private static var current: (path: String, title: String)?
    private static var watching = false
    private static var mapped: Set<String> = []
}

extension SilverspotDLLCompat {
    /// The launch worker, before Wine starts (SilverspotFastLoad.apply, right after SilverspotDefaults.apply, which sets MADEIRA_DLL_COMPAT
    /// by the rule): a game that fell back starts without the middleware. The game's own env lines are exported after this and win.
    static func applyAtStart() {
        lock.lock(); current = nil; watching = false; mapped = []; lock.unlock()
        guard let entry = LibraryModel.shared.activeEntry, entry.desktop != true, getenv(envName) != nil else { return }
        let path = entry.windowsPath
        guard byRule(experimentalSpeed: MadeiraConfig.get("experimental-speed") == "1",
                     gameLine: GameProfile(windowsPath: path).get("env." + envName), globalLine: MadeiraConfig.get("env." + envName)) else { return }
        if let fell = fellBack(path) {
            unsetenv(envName)
            LogStore.shared.log("[dll-compat] \(entry.title): the game's own x64 libraries this start (fell back: \(fell))")
            return
        }
        lock.lock(); current = (path, entry.title); watching = true; lock.unlock()
    }

    /// Every log line (LogStore.handleRawLine, the tail's thread). Cheap when no start is watched.
    static func line(_ raw: String) {
        lock.lock(); defer { lock.unlock() }
        guard watching, let name = mappedName(raw) else { return }
        mapped.insert(name)
    }

    /// The session applyAtStart watched has ended (LibraryModel.silverspotCRTSessionEnded).
    static func sessionEnded(crashStatus: UInt32?, presents: Int, quitRequested: Bool) {
        lock.lock(); let names = Array(mapped), session = current; watching = false; mapped = []; current = nil; lock.unlock()
        guard let s = session else { return }
        guard let reason = verdict(byRule: true, mapped: names, crashStatus: crashStatus, presents: presents, quitRequested: quitRequested) else { return }
        let day = DateFormatter.localizedString(from: Date(), dateStyle: .medium, timeStyle: .none)
        setFellBack("\(reason), \(day)", s.path)
        LogStore.shared.log("[dll-compat] \(s.title): \(reason); its next start keeps the game's own x64 libraries")
    }
}

extension BCDGamePageLive {
    /// The game page's Faster starts row, only after a fall back: a way back to the native middleware.
    func silverspotDLLCompatRow(_ game: BCDGame) -> BCDGameSetting? {
        guard let entry = entry(for: game), entry.desktop != true, let fell = SilverspotDLLCompat.fellBack(entry.windowsPath) else { return nil }
        return BCDGameSetting(id: SilverspotDLLCompat.rowID, title: "Try native middleware again", kind: .action,
                              note: "Experimental. The game's last start with Silverspot's native builds of its open-source libraries (SDL2, OpenAL, "
                                  + "FAudio, zlib) went wrong (\(fell)), so it uses its own x64 copies, emulated. Its next start tries the native ones again.")
    }

    /// True when `setting` was the row: Try again.
    func silverspotDLLCompatSet(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotDLLCompat.rowID else { return false }
        if let entry = entry(for: game) { SilverspotDLLCompat.setFellBack(nil, entry.windowsPath) }
        onChange?()
        return true
    }
}
