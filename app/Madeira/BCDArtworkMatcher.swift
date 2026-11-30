// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import SwiftUI

// Silverspot: artwork by title. A game with no pictures of its own (one added from Files, or a GOG, Epic, itch.io or EA game whose store
// gave none) is looked up by its title in Steam's public store search, and the best match's public pictures become its cover,
// header, hero and logo. Only a confident match is used; a miss is remembered for a week so the same title is not asked again
// at every start. Matches are kept by title, so the same game in two stores shares one lookup. Nothing about the game changes but
// its pictures; a cover the player chose, and "Find on Steam" on the game's page, always win.
//
// Plain values (the preview build compiles this file); BCDArtworkMatcherLive.swift asks Steam and fills the library.

enum BCDArtworkMatcher {
    static let enabledKey = "silverspot.artwork.auto"
    static let cacheKey = "silverspot.artwork.matches"
    static let missKey = "silverspot.artwork.misses"
    /// A match below this score is not used.
    static let threshold = 0.82
    /// How long a title Steam had no match for is left alone.
    static let missRetry: TimeInterval = 7 * 86400

    static var enabled: Bool { (UserDefaults.standard.object(forKey: enabledKey) as? Bool) ?? true }
    static func setEnabled(_ on: Bool) { UserDefaults.standard.set(on, forKey: enabledKey) }

    // MARK: Titles

    /// Words that name an edition or a packaging, not the game: left out of the comparison on both sides.
    static let editionWords: Set<String> = ["edition", "goty", "definitive", "complete", "enhanced", "deluxe", "ultimate", "gold",
                                            "premium", "anniversary", "collection", "bundle", "directors", "cut", "game", "of", "the",
                                            "year", "standard", "digital", "launcher", "pc", "windows", "x64", "x86", "win64", "win32"]
    private static let romans: [String: String] = ["i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7",
                                                   "viii": "8", "ix": "9", "x": "10", "xi": "11", "xii": "12", "xiii": "13"]

    /// "The Witcher® 3: Wild Hunt - GOTY Edition" -> ["witcher", "3", "wild", "hunt"].
    static func words(_ title: String) -> [String] {
        var text = title.lowercased()
        for mark in ["™", "®", "©", "'", "’"] { text = text.replacingOccurrences(of: mark, with: "") }
        // "Assassins_Creed.Unity" from a folder name reads as words too.
        let pieces = text.unicodeScalars.map { CharacterSet.alphanumerics.contains($0) ? String($0) : " " }.joined()
        return pieces.split(separator: " ").map(String.init).map { romans[$0] ?? $0 }
    }

    /// The words that identify the game (edition words left out, unless nothing else is left).
    static func key(_ title: String) -> [String] {
        let all = words(title)
        let core = all.filter { !editionWords.contains($0) }
        return core.isEmpty ? all : core
    }

    /// The cache's key for a title.
    static func cacheID(_ title: String) -> String { key(title).joined(separator: " ") }

    /// How alike two titles are, 0 to 1: equal identifying words score 1; otherwise the share of words they have in common
    /// (Sørensen-Dice), a little lower when the candidate has words the title lacks (a sequel's number, a spin-off's subtitle).
    static func score(_ title: String, _ candidate: String) -> Double {
        let a = key(title), b = key(candidate)
        guard !a.isEmpty, !b.isEmpty else { return 0 }
        if a == b { return 1 }
        let sa = Set(a), sb = Set(b)
        let shared = Double(sa.intersection(sb).count)
        var dice = 2 * shared / Double(sa.count + sb.count)
        // A number on one side only is a different game (Portal vs Portal 2).
        let numbersA = sa.filter { Int($0) != nil }, numbersB = sb.filter { Int($0) != nil }
        if numbersA != numbersB { dice *= 0.6 }
        return dice
    }

    struct Candidate: Equatable {
        let id: Int
        let name: String
    }

    /// The candidate to use for `title`, or nil when none is confident; ties go to the first (Steam's own order).
    static func best(for title: String, among candidates: [Candidate]) -> Candidate? {
        var winner: (Candidate, Double)?
        for candidate in candidates {
            let s = score(title, candidate.name)
            if s >= threshold, s > (winner?.1 ?? 0) { winner = (candidate, s) }
        }
        return winner?.0
    }

    // MARK: The cache

    static func cached(_ title: String) -> Int? {
        let all = UserDefaults.standard.dictionary(forKey: cacheKey) as? [String: Int] ?? [:]
        return all[cacheID(title)]
    }

    static func remember(_ title: String, appID: Int) {
        var all = UserDefaults.standard.dictionary(forKey: cacheKey) as? [String: Int] ?? [:]
        all[cacheID(title)] = appID
        UserDefaults.standard.set(all, forKey: cacheKey)
    }

    /// No confident match now: not asked again for a week.
    static func rememberMiss(_ title: String, now: Date = Date()) {
        var all = UserDefaults.standard.dictionary(forKey: missKey) as? [String: Double] ?? [:]
        all[cacheID(title)] = now.timeIntervalSince1970
        UserDefaults.standard.set(all, forKey: missKey)
    }

    static func recentlyMissed(_ title: String, now: Date = Date()) -> Bool {
        let all = UserDefaults.standard.dictionary(forKey: missKey) as? [String: Double] ?? [:]
        guard let t = all[cacheID(title)] else { return false }
        return now.timeIntervalSince1970 - t < missRetry
    }

    /// Forgets every match and miss (Settings › Appearance › Find artwork again).
    static func reset() {
        UserDefaults.standard.removeObject(forKey: cacheKey)
        UserDefaults.standard.removeObject(forKey: missKey)
    }

    // MARK: Pictures

    /// Steam's public pictures of an app: the tall cover, the wide header, the hero banner and the title logo.
    static func pictures(_ appID: Int) -> (cover: [URL], header: [URL], hero: [URL], logo: [URL]) {
        let cdn = "https://cdn.cloudflare.steamstatic.com/steam/apps/\(appID)/"
        let assets = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/\(appID)/"
        func urls(_ name: String) -> [URL] { [URL(string: cdn + name), URL(string: assets + name)].compactMap { $0 } }
        return (urls("library_600x900.jpg"), urls("header.jpg"), urls("library_hero.jpg"), urls("logo.png"))
    }

    /// The game with Steam's pictures of `appID` where it has none of its own.
    static func dressed(_ game: BCDGame, appID: Int) -> BCDGame {
        var g = game
        let p = pictures(appID)
        if g.coverArt.isEmpty { g.coverArt = p.cover + p.header }
        if g.headerArt.isEmpty { g.headerArt = p.header }
        if g.heroArt.isEmpty { g.heroArt = p.hero }
        if g.logoArt.isEmpty { g.logoArt = p.logo }
        return g
    }

    /// A game that should be looked up: no cover of its own, not the Windows desktop, and a title with words in it.
    static func wantsArtwork(_ game: BCDGame) -> Bool {
        !game.isWindowsDesktop && game.coverArt.isEmpty && !key(game.title).isEmpty
    }
}

/// Settings › Appearance: the switch, and starting over.
struct BCDArtworkSettingsRows: View {
    let id: (String) -> String
    @State private var on = BCDArtworkMatcher.enabled
    @State private var cleared = false

    var body: some View {
        BCDSettingsToggleRow(id: id("artwork"), title: "Find artwork automatically",
                             note: "Games without pictures get their cover from Steam's store, matched by title. Nothing else about the game changes.",
                             isOn: on) { value in
            BCDArtworkMatcher.setEnabled(value)
            on = value
        }
        BCDSettingsActionRow(id: id("artwork-reset"), title: cleared ? "Artwork will be matched again" : "Match artwork again",
                             note: "Forgets earlier matches and misses, for after a game was renamed.", symbol: "arrow.clockwise") {
            BCDArtworkMatcher.reset()
            cleared = true
        }
    }
}
