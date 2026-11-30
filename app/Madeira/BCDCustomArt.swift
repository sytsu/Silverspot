// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-11-29): a game's banner and logo, chosen by the player, beside BCD's own cover picture.

import Foundation
import ImageIO
import UniformTypeIdentifiers

// Pictures the player chooses for a game, in place of the store's: the banner (the wide picture at the top of the game's
// page and behind Continue) and the logo (the title drawn over the banner). The cover is BCD's own row (Choose a cover
// picture). Each is a picture from Files, made at most 2400 pixels on its long side, kept in Documents/bcd-art under a new
// name each time (so no cached copy of the last one shows), and remembered per game in UserDefaults. Foundation and ImageIO
// only: the preview builds it.

enum SilverspotCustomArt {
    enum Kind: String, CaseIterable {
        case banner, logo

        var title: String { self == .banner ? "banner" : "logo" }
        var note: String {
            self == .banner ? "A wide picture from Files for the top of this page and Continue, in place of the store's."
                            : "A picture from Files, best a PNG with a clear background, drawn over the banner in place of the title."
        }
    }

    static let key = "silverspot.art.custom"
    static let rowPrefix = "silverspot.art."
    /// The library reads the pictures again (set by the live store).
    @MainActor static var onChange: (() -> Void)?

    /// Lends the game page its picture step (BCDGameArtHook in BCDGamePage.swift); the live store calls it.
    @MainActor static func lendHook() {
        BCDGameArtHook.set = { raw, file, gameID in
            guard let kind = Kind(rawValue: raw) else { return "" }
            try await set(kind, from: file, gameID: gameID)
            return "Your picture is the \(kind.title) now."
        }
    }

    static var folder: URL {
        FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("bcd-art", isDirectory: true)
    }

    private static var all: [String: [String: String]] {
        get { UserDefaults.standard.dictionary(forKey: key) as? [String: [String: String]] ?? [:] }
        set { UserDefaults.standard.set(newValue, forKey: key) }
    }

    /// The chosen picture's address (its change time in the query, as BCD's covers), or nil.
    static func url(_ gameID: String, _ kind: Kind) -> URL? {
        guard let name = all[gameID]?[kind.rawValue] else { return nil }
        let file = folder.appendingPathComponent(name)
        guard let changed = (try? file.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate else { return nil }
        var address = URLComponents(url: file, resolvingAgainstBaseURL: false)
        address?.queryItems = [URLQueryItem(name: "changed", value: String(Int64(changed.timeIntervalSince1970 * 1000)))]
        return address?.url ?? file
    }

    /// The player's pictures first, the store's after them.
    static func apply(_ games: inout [BCDGame]) {
        let chosen = all
        guard !chosen.isEmpty else { return }
        for i in games.indices where chosen[games[i].id] != nil {
            if let banner = url(games[i].id, .banner) { games[i].heroArt.insert(banner, at: 0) }
            if let logo = url(games[i].id, .logo) { games[i].logoArt.insert(logo, at: 0) }
        }
    }

    /// Makes the picture the game's `kind` (a logo stays a PNG, to keep its clear background).
    @MainActor static func set(_ kind: Kind, from file: URL, gameID: String) async throws {
        let ext = kind == .logo ? "png" : "jpg"
        let safe = gameID.map { $0.isLetter || $0.isNumber ? $0 : "-" }
        let name = "silverspot-\(String(safe))-\(kind.rawValue)-\(Int(Date().timeIntervalSince1970)).\(ext)"
        let target = folder.appendingPathComponent(name)
        try await Task.detached(priority: .userInitiated) { try write(file, to: target, png: kind == .logo) }.value
        let old = all[gameID]?[kind.rawValue]
        var map = all
        map[gameID, default: [:]][kind.rawValue] = name
        all = map
        if let old, old != name { try? FileManager.default.removeItem(at: folder.appendingPathComponent(old)) }
        onChange?()
    }

    @MainActor static func reset(_ kind: Kind, gameID: String) {
        var map = all
        guard let name = map[gameID]?[kind.rawValue] else { return }
        map[gameID]?[kind.rawValue] = nil
        if map[gameID]?.isEmpty == true { map[gameID] = nil }
        all = map
        try? FileManager.default.removeItem(at: folder.appendingPathComponent(name))
        onChange?()
    }

    private static func write(_ file: URL, to target: URL, png: Bool) throws {
        let opened = file.startAccessingSecurityScopedResource()
        defer { if opened { file.stopAccessingSecurityScopedResource() } }
        let bytes = (try? file.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0
        guard bytes <= 30_000_000 else { throw BCDGameError("Choose a picture under 30 MB.") }
        let options: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true,
                                        kCGImageSourceThumbnailMaxPixelSize: 2400,
                                        kCGImageSourceCreateThumbnailWithTransform: true,
                                        kCGImageSourceShouldCacheImmediately: true]
        guard let source = CGImageSourceCreateWithURL(file as CFURL, [kCGImageSourceShouldCache: false] as CFDictionary),
              let picture = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else {
            throw BCDGameError("Silverspot couldn't read this picture. Choose a JPEG, PNG or HEIC picture.")
        }
        try FileManager.default.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
        let type = (png ? UTType.png : UTType.jpeg).identifier as CFString
        guard let out = CGImageDestinationCreateWithURL(target as CFURL, type, 1, nil) else { throw BCDGameError("Silverspot couldn't save the picture.") }
        CGImageDestinationAddImage(out, picture, (png ? [:] : [kCGImageDestinationLossyCompressionQuality: 0.88]) as CFDictionary)
        guard CGImageDestinationFinalize(out) else {
            try? FileManager.default.removeItem(at: target)
            throw BCDGameError("Silverspot couldn't save the picture.")
        }
    }

    // MARK: The game page (Library section)

    static func rows(_ gameID: String) -> [BCDGameSetting] {
        var rows: [BCDGameSetting] = []
        for kind in Kind.allCases {
            let has = all[gameID]?[kind.rawValue] != nil
            rows.append(BCDGameSetting(id: rowPrefix + kind.rawValue, title: has ? "Choose another \(kind.title) picture" : "Choose a \(kind.title) picture",
                                       kind: .opens(.artPicture(kind.rawValue)), note: kind.note))
            if has {
                rows.append(BCDGameSetting(id: rowPrefix + "reset." + kind.rawValue, title: "Remove your \(kind.title) picture",
                                           kind: .action, note: "The store's \(kind.title) shows again."))
            }
        }
        return rows
    }

    /// A Remove row: true when `setting` was one.
    @MainActor static func handle(_ setting: String, gameID: String) -> Bool {
        guard setting.hasPrefix(rowPrefix + "reset."), let kind = Kind(rawValue: String(setting.dropFirst((rowPrefix + "reset.").count))) else { return false }
        reset(kind, gameID: gameID)
        return true
    }
}
