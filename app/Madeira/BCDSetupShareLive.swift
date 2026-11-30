// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import Foundation

// Silverspot: Share setup and Import setup on a game's page (Madeira 0.2.0 has Share Setup; BCD had none). The file is JSON:
//   {"format": "silverspot-setup", "version": 1, "game": "...", "steamAppID": 620, "resolution": "1280x720", "display": "fit",
//    "fpsMode": 1, "config": "<the game's own config lines>"}
// Import puts the config over the game's own file and takes the resolution, scaling and frame-rate limit. Lines that would change
// what the session starts or where (the program, its arguments and folder, the Steam identity, BCD Host's request) never come in
// from a shared file, and a file over 256 KB is refused.

struct BCDSharedSetup: Codable {
    var format = "silverspot-setup"
    var version = 1
    var game: String
    var steamAppID: Int?
    var resolution: String?
    var display: String?
    var fpsMode: Int?
    var config: String

    /// Keys a shared file may not set (they pick the program a session starts, or speak for another store).
    static let refused = ["env.MADEIRA_EXE", "env.MADEIRA_ARGS", "env.MADEIRA_WORKDIR", "env.MADEIRA_STEAM_APPID", "env.MADEIRA_STEAM_APPPATH",
                          "env.BCD_HOST_REQUEST", "env.BCD_EPIC_HOST_START", "env.MADEIRA_DESKTOP", "env.BCD_GAME_FOLDER"]

    /// The config lines with the refused keys left out (comments and blank lines kept).
    static func cleaned(_ text: String) -> (text: String, dropped: [String]) {
        var dropped: [String] = []
        let lines = text.components(separatedBy: "\n").filter { line in
            let key = line.split(separator: "=", maxSplits: 1).first.map { $0.trimmingCharacters(in: .whitespaces) } ?? ""
            if refused.contains(where: { $0.caseInsensitiveCompare(key) == .orderedSame }) { dropped.append(key); return false }
            return true
        }
        return (lines.joined(separator: "\n"), dropped)
    }
}

extension BCDGamePageLive {
    func exportSetup(for game: BCDGame) -> URL? {
        guard let entry = entry(for: game) else { return nil }
        let config = GameProfile(windowsPath: entry.windowsPath).text
        let setup = BCDSharedSetup(game: game.title, steamAppID: entry.steamAppID, resolution: entry.resolution, display: entry.display,
                                   fpsMode: entry.fpsMode, config: BCDSharedSetup.cleaned(config).text)
        let bad = CharacterSet(charactersIn: "/\\:?%*|\"<>").union(.controlCharacters)
        let name = game.title.unicodeScalars.map { bad.contains($0) ? "_" : String($0) }.joined().prefix(60)
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("\(name).silverspot-setup.json")
        do {
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            try encoder.encode(setup).write(to: file, options: .atomic)
            LogStore.shared.log("[setup-share] \(game.title): exported (\(GameProfile.parse(setup.config).count) lines)")
            return file
        } catch {
            return nil
        }
    }

    func importSetup(from file: URL, for game: BCDGame) throws {
        guard let entry = entry(for: game) else { throw BCDGameError("Install the game first, then import its setup.") }
        let size = (try? file.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
        guard size <= 256 << 10 else { throw BCDGameError("That file is too big to be a setup.") }
        let data = try Data(contentsOf: file)
        guard let setup = try? JSONDecoder().decode(BCDSharedSetup.self, from: data), setup.format == "silverspot-setup", setup.version == 1 else {
            throw BCDGameError("That file isn't a shared setup. Use Share setup on a game's page to make one.")
        }
        let (config, dropped) = BCDSharedSetup.cleaned(setup.config)
        GameProfile(windowsPath: entry.windowsPath).text = config
        change(game) { e in
            if let resolution = setup.resolution {
                let size = resolution.split(separator: "x").compactMap { Int($0) }
                if size.count == 2, (320...4096).contains(size[0]), (240...4096).contains(size[1]) { e.resolution = resolution }
            }
            if let display = setup.display, DisplayMode(rawValue: display) != nil { e.display = display }
            if let fps = setup.fpsMode, (0...4).contains(fps) { e.fpsMode = fps }
        }
        if !LibraryModel.shared.entries.contains(where: { $0.id == entry.id }) { LibraryModel.shared.save(entry) }
        LogStore.shared.log("[setup-share] \(game.title): imported the setup of \(setup.game)"
                            + (dropped.isEmpty ? "" : " (left out: \(dropped.joined(separator: ", ")))"))
        onChange?()
    }
}
