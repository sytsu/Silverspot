// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): skip intro videos with per-game launch flags or by hiding the video files (brief L3).

import Foundation

// A game's rule, in order:
//   1. its own file: skip-intro = args:<flags>, hide:<path relative to the game's folder>[;<path>...], 1 (the rule below, on) or 0 (off);
//   2. a Source or Source 2 game (bin/engine.dll, game/bin/win64/engine2.dll in its folder): -novid, on by default;
//   3. the table below, by Steam App ID: off until the game page's switch turns it on (flags are per game: -nostartupmovies froze one
//      modded Borderlands 3 setup).
// At a start (SilverspotFastLoad.apply, before Wine) the flags go after the game's own arguments in MADEIRA_ARGS for a program started
// directly (not for a BCD Dock start, a batch file or the services batch, which carry their own command lines); a hide rule renames the
// files to *.silverspot-hidden, and an off rule renames them back. Applied at every start, so a Steam update or verify that brings a
// video back is handled at the next one.
enum SilverspotSkipIntro {
    static let key = "skip-intro"
    static let hiddenSuffix = ".silverspot-hidden"

    enum Rule: Equatable {
        case args(String)
        case hide([String])

        static func parse(_ text: String) -> Rule? {
            let t = text.trimmingCharacters(in: .whitespaces)
            if t.lowercased().hasPrefix("args:") {
                let flags = String(t.dropFirst(5)).trimmingCharacters(in: .whitespaces)
                return flags.isEmpty ? nil : .args(flags)
            }
            if t.lowercased().hasPrefix("hide:") {
                let paths = t.dropFirst(5).split(separator: ";").map { $0.trimmingCharacters(in: .whitespaces) }
                    .filter { !$0.isEmpty && !$0.hasPrefix("/") && !$0.split(separator: "/").contains("..") && !$0.contains("\\..") }
                return paths.isEmpty ? nil : .hide(paths.map { $0.replacingOccurrences(of: "\\", with: "/") })
            }
            return nil
        }

        var words: String {
            switch self {
            case .args(let flags): return "starts with \(flags)"
            case .hide(let paths): return "hides " + (paths.count == 1 ? paths[0] : "\(paths.count) video files")
            }
        }
    }

    /// Unreal Engine 3 games whose -nostartupmovies is known to skip the logos (PCGamingWiki). Off until turned on per game.
    static let table: [Int: Rule] = [
        8870: .args("-nostartupmovies"),     // BioShock Infinite
        49520: .args("-nostartupmovies"),    // Borderlands 2
        200510: .args("-nostartupmovies"),   // XCOM: Enemy Unknown
        261640: .args("-nostartupmovies"),   // Borderlands: The Pre-Sequel
    ]

    struct Decision: Equatable {
        var rule: Rule
        var on: Bool
        /// Where the rule comes from, for the page and the log.
        var source: String
    }

    /// The game's rule and whether it is on; nil where none exists.
    static func decide(line: String?, appID: Int?, root: URL?) -> Decision? {
        let value = (line ?? "").trimmingCharacters(in: .whitespaces)
        if let custom = Rule.parse(value) { return Decision(rule: custom, on: true, source: "the game's file") }
        let builtIn: Decision?
        if let root, isSource(root) {
            builtIn = Decision(rule: .args("-novid"), on: true, source: "Source engine")
        } else if let appID, let rule = table[appID] {
            builtIn = Decision(rule: rule, on: false, source: "Silverspot's list")
        } else {
            builtIn = nil
        }
        guard var d = builtIn else { return nil }
        if value == "0" { d.on = false } else if value == "1" { d.on = true }
        return d
    }

    /// Source (bin/engine.dll, or bin/x64) or Source 2 (game/bin/win64/engine2.dll).
    static func isSource(_ root: URL) -> Bool {
        let fm = FileManager.default
        return ["bin/engine.dll", "bin/x64/engine.dll", "bin/win64/engine.dll", "game/bin/win64/engine2.dll"]
            .contains { fm.fileExists(atPath: root.appendingPathComponent($0).path) }
    }

    /// The game's own folder: steamapps/common/<name> for a Steam game, else the program's folder.
    static func root(ofProgram url: URL) -> URL {
        // On the path's text: rebuilding from pathComponents started with "/" twice on macOS (the host check's failure).
        let path = url.path
        if let r = path.range(of: "/steamapps/common/", options: [.caseInsensitive, .backwards]),
           let name = path[r.upperBound...].split(separator: "/").first {
            return URL(fileURLWithPath: String(path[..<r.upperBound]) + name, isDirectory: true)
        }
        return url.deletingLastPathComponent()
    }

    /// The flags appended to `args`, unless already there.
    static func arguments(_ args: String, adding flags: String) -> String {
        let have = Set(args.split(separator: " ").map { $0.lowercased() })
        let add = flags.split(separator: " ").filter { !have.contains($0.lowercased()) }
        return ([args.trimmingCharacters(in: .whitespaces)] + add.map(String.init)).filter { !$0.isEmpty }.joined(separator: " ")
    }

    /// Renames each path to *.silverspot-hidden (hide) or back (show). Returns how many files moved.
    @discardableResult
    static func hide(_ paths: [String], in root: URL, _ hide: Bool) -> Int {
        let fm = FileManager.default
        var moved = 0
        for p in paths {
            let shown = root.appendingPathComponent(p), hidden = root.appendingPathComponent(p + hiddenSuffix)
            let (from, to) = hide ? (shown, hidden) : (hidden, shown)
            guard fm.fileExists(atPath: from.path), !fm.fileExists(atPath: to.path) else { continue }
            if (try? fm.moveItem(at: from, to: to)) != nil { moved += 1 }
        }
        return moved
    }
}

// MARK: - At a start

extension SilverspotSkipIntro {
    /// The launch worker, before Wine starts: the active library entry's rule.
    static func applyAtStart() {
        guard let entry = LibraryModel.shared.activeEntry, entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) else { return }
        let root = root(ofProgram: program)
        let line = GameProfile(windowsPath: entry.windowsPath).get(key)
        guard let d = decide(line: line, appID: entry.steamAppID, root: root) else { return }
        switch d.rule {
        case .hide(let paths):
            let moved = hide(paths, in: root, d.on)
            if moved > 0 { LogStore.shared.log("[skip-intro] \(d.on ? "hid" : "put back") \(moved) intro file(s) (\(d.source))") }
        case .args(let flags):
            guard d.on else { return }
            let exe = getenv("MADEIRA_EXE").map { String(cString: $0) } ?? ""
            let args = getenv("MADEIRA_ARGS").map { String(cString: $0) } ?? ""
            // Only a program started directly (or through the Wine desktop's explorer): not BCD Dock, a batch file or the services batch.
            guard !exe.lowercased().hasSuffix("cmd.exe"), !args.contains("/desktop=madeira"), getenv("MADEIRA_DOCK_SESSION") == nil else { return }
            let next = arguments(args, adding: flags)
            if next != args {
                setenv("MADEIRA_ARGS", next, 1)
                LogStore.shared.log("[skip-intro] \(flags) added to the game's arguments (\(d.source); the game page's Skip intro videos turns it off)")
            }
        }
    }
}

// MARK: - The game page

extension BCDGamePageLive {
    static let silverspotSkipIntroRow = "silverspot.skipintro"

    /// The Faster starts section's switch, where the game has a rule.
    func silverspotSkipIntroRow(_ game: BCDGame) -> BCDGameSetting? {
        guard let entry = entry(for: game), entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) else { return nil }
        let line = GameProfile(windowsPath: entry.windowsPath).get(SilverspotSkipIntro.key)
        guard let d = SilverspotSkipIntro.decide(line: line, appID: entry.steamAppID, root: SilverspotSkipIntro.root(ofProgram: program)) else { return nil }
        return BCDGameSetting(id: Self.silverspotSkipIntroRow, title: "Skip intro videos", kind: .toggle, value: d.on ? "1" : "0",
                              defaultValue: d.source == "Source engine" ? "1" : "0",
                              note: "The game \(d.rule.words) so its logo videos do not play (\(d.source)). Turn it off if the game stops at a black screen. From the next start.")
    }

    /// True when `setting` was the switch: the game's file gets skip-intro = 1 or 0 (a custom args:/hide: line is kept when on).
    func silverspotSkipIntroSet(_ setting: String, to value: String, for game: BCDGame) -> Bool {
        guard setting == Self.silverspotSkipIntroRow else { return false }
        let entry = entry(for: game)
        let current = entry.flatMap { GameProfile(windowsPath: $0.windowsPath).get(SilverspotSkipIntro.key) } ?? ""
        let custom = SilverspotSkipIntro.Rule.parse(current)
        if value == "1", custom != nil { onChange?(); return true }
        // A hide rule of the game's own file turned off: its files come back now (the line that named them is replaced).
        if value != "1", case .hide(let paths)? = custom, let entry, let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) {
            SilverspotSkipIntro.hide(paths, in: SilverspotSkipIntro.root(ofProgram: program), false)
        }
        setLine(game, SilverspotSkipIntro.key, value == "1" ? "1" : "0")
        onChange?()
        return true
    }
}
