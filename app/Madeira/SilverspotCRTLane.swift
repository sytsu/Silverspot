// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): the native C runtime lane (roadmap N1).

import Foundation

// A 64-bit game gets Microsoft's x64 C++ runtime in its system32 (WineProcessBridge.m links concrt140, msvcp140_1/_2, vcomp140 and the
// rest from vc_redist.x64.exe), so its memcpy, string, math and allocation calls run emulated. vcruntime140 and msvcp140 already stay
// Wine's ARM64EC builtins. MADEIRA_WINE_VCRT=1 keeps every one of them Wine's: the whole C runtime then runs as native ARM64 code. Until
// now only the game page's "Wine's C++ runtime" switch set it. This lane sets it too, by rule:
//
//   crt = builtin | native | auto     a game's own file wins over bcd.cfg; unset is auto
//   auto                              builtin when bcd.cfg has experimental-speed = 1, or when the game's engine family (E1) is in
//                                     passedFamilies (empty until device passes); native otherwise
//
// A start on the builtin lane that crashes, or ends by itself before its first frame, puts that game back on Microsoft's runtime for
// the next start ("fell back"), until the game page's "Try Wine's C runtime again". The page's own switch is the player's choice and
// never falls back. 32-bit games are not affected (their runtime is Wine's i386 one either way).
enum SilverspotCRTLane {
    static let key = "crt"
    static let fellBackKey = "silverspot.crtLane.fellBack"
    static let rowID = "silverspot.crtLane"
    /// Engine families (SilverspotEngine.Family raw values) whose games passed a device test on the builtin lane. The rollout adds
    /// to this list one family at a time; empty until then.
    static let passedFamilies: Set<String> = []

    enum Lane: String { case builtin, native }

    struct Choice: Equatable {
        var lane: Lane
        var why: String
        var byRule: Bool   // false: the player's own switch, which never falls back
    }

    /// The lane for one start. Pure (tests/host/check-silverspot-crt-lane.py runs it on macOS).
    static func choose(userSwitch: Bool, setting: String?, experimentalSpeed: Bool, family: String?, fellBack: String?) -> Choice {
        if userSwitch { return Choice(lane: .builtin, why: "the game's Wine's C++ runtime switch", byRule: false) }
        let value = (setting ?? "").trimmingCharacters(in: .whitespaces).lowercased()
        if value == "native" { return Choice(lane: .native, why: "crt = native", byRule: true) }
        let wanted: String?
        if value == "builtin" {
            wanted = "crt = builtin"
        } else if experimentalSpeed {
            wanted = "experimental-speed = 1"
        } else if let family, passedFamilies.contains(family) {
            wanted = "its engine (\(family)) passed on a device"
        } else {
            wanted = nil
        }
        guard let wanted else { return Choice(lane: .native, why: "the default", byRule: true) }
        if let fellBack { return Choice(lane: .native, why: "fell back: \(fellBack)", byRule: true) }
        return Choice(lane: .builtin, why: wanted, byRule: true)
    }

    /// IMAGE_FILE_HEADER.Machine of a program: true for x64 (0x8664), false for i386, nil when it is not a PE file.
    static func is64(_ program: URL) -> Bool? {
        guard let h = try? FileHandle(forReadingFrom: program) else { return nil }
        defer { try? h.close() }
        guard let head = try? h.read(upToCount: 4096), head.count >= 64, head[0] == 0x4D, head[1] == 0x5A else { return nil }
        let pe = Int(head[60]) | Int(head[61]) << 8 | Int(head[62]) << 16 | Int(head[63]) << 24
        guard pe > 0, pe + 6 <= head.count, head[pe] == 0x50, head[pe + 1] == 0x45, head[pe + 2] == 0, head[pe + 3] == 0 else { return nil }
        let machine = Int(head[pe + 4]) | Int(head[pe + 5]) << 8
        return machine == 0x8664 ? true : (machine == 0x14C ? false : nil)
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

    /// The session running now: its game, title and lane (set by apply, read by sessionEnded on the main thread).
    private static var current: (path: String, title: String, choice: Choice)?
}

extension SilverspotCRTLane {
    /// The game about to start (ContentView.reassertBCDSwitches, after the game's own switches): sets MADEIRA_WINE_VCRT=1 when the lane
    /// is builtin. Returns true when it did.
    static func apply(_ entry: LibraryEntry) -> Bool {
        current = nil
        guard entry.desktop != true, let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath),
              is64(program) == true else { return false }
        let path = entry.windowsPath
        let profile = GameProfile(windowsPath: path)
        let choice = choose(userSwitch: LibraryPrefs.wineVCRT(path), setting: profile.get(key) ?? MadeiraConfig.get(key),
                            experimentalSpeed: MadeiraConfig.get("experimental-speed") == "1",
                            family: SilverspotEngineStore.known(program: program)?.family.rawValue, fellBack: fellBack(path))
        current = (path, entry.title, choice)
        LogStore.shared.log("[crt-lane] \(entry.title): \(choice.lane == .builtin ? "Wine's ARM64EC C runtime (native)" : "Microsoft's x64 C runtime (emulated)") "
                            + "because \(choice.why)")
        guard choice.lane == .builtin, getenv("MADEIRA_WINE_VCRT").map({ String(cString: $0) }) != "1" else { return false }
        setenv("MADEIRA_WINE_VCRT", "1", 1)
        return true
    }

    /// The session that apply chose for has ended (LibraryModel.autoTuneSessionEnded). A builtin start by rule that crashed, or that
    /// ended by itself before its first frame, falls back.
    static func sessionEnded(crashStatus: UInt32?, presents: Int, quitRequested: Bool) {
        guard let s = current else { return }
        current = nil
        guard s.choice.lane == .builtin, s.choice.byRule else { return }
        let reason: String
        if let crashStatus {
            reason = String(format: "a start on it crashed (%08x)", crashStatus)
        } else if presents == 0 && !quitRequested {
            reason = "a start on it ended before its first frame"
        } else {
            return
        }
        let day = DateFormatter.localizedString(from: Date(), dateStyle: .medium, timeStyle: .none)
        setFellBack("\(reason), \(day)", s.path)
        LogStore.shared.log("[crt-lane] \(s.title): \(reason); its next start uses Microsoft's x64 C runtime again")
    }
}

extension BCDGamePageLive {
    /// The game page's Faster starts row: which C runtime the game's next start gets, and a way back after a fall back.
    func silverspotCRTRow(_ game: BCDGame) -> BCDGameSetting? {
        guard let entry = entry(for: game), entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath),
              SilverspotCRTLane.is64(program) == true else { return nil }
        let path = entry.windowsPath
        let fell = SilverspotCRTLane.fellBack(path)
        let c = SilverspotCRTLane.choose(userSwitch: LibraryPrefs.wineVCRT(path),
                                         setting: GameProfile(windowsPath: path).get(SilverspotCRTLane.key) ?? MadeiraConfig.get(SilverspotCRTLane.key),
                                         experimentalSpeed: MadeiraConfig.get("experimental-speed") == "1",
                                         family: SilverspotEngineStore.known(game.id)?.family.rawValue, fellBack: fell)
        if fell != nil && c.lane == .native && c.why.hasPrefix("fell back") {
            return BCDGameSetting(id: SilverspotCRTLane.rowID, title: "Try Wine's C runtime again", kind: .action,
                                  note: "Experimental. The game's last start on Wine's ARM64EC C runtime went wrong (\(fell ?? "")), so it uses "
                                      + "Microsoft's x64 runtime, which runs emulated. Its next start tries Wine's again.")
        }
        return BCDGameSetting(id: SilverspotCRTLane.rowID, title: "C runtime", kind: .info,
                              value: c.lane == .builtin ? "Native (Wine's)" : "Emulated (Microsoft's)",
                              note: c.lane == .builtin
                                ? "The game's C runtime (memcpy, strings, math, memory) runs as native ARM64 code: Wine's own, because \(c.why). "
                                  + "Experimental: a start that crashes goes back to Microsoft's x64 runtime by itself."
                                : "Microsoft's x64 C runtime, run through FEX. crt = builtin in the game's settings (or experimental-speed = 1 in "
                                  + "bcd.cfg) tries Wine's native one.")
    }

    /// True when `setting` was the C runtime row.
    func silverspotCRTSet(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotCRTLane.rowID else { return false }
        if let entry = entry(for: game) { SilverspotCRTLane.setFellBack(nil, entry.windowsPath) }
        onChange?()
        return true
    }
}
