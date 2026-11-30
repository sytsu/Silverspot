// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import Foundation

// Silverspot: artwork by title on the engine (BCDArtworkMatcher.swift has the rules). The library's rebuild gives every game without
// pictures the cached match's; titles not looked up yet are asked of Steam's public store search (SteamCatalog, no account), one
// at a time, at most 25 per app run, never in offline mode or while a game runs, and the library is rebuilt once matches came in.

extension BCDLiveStore {
    /// Part of the rebuild: cached matches dress their games; the rest are looked up in the background.
    func fillArtwork(_ games: inout [BCDGame]) {
        // The player's own banner and logo (BCDCustomArt.swift) go in front of whatever the store or the matcher found.
        SilverspotCustomArt.onChange = { [weak self] in self?.rebuildForArtwork() }
        if BCDGameArtHook.set == nil { SilverspotCustomArt.lendHook() }
        // Silverspot: offline mode for the files that read it through a hook (BCD's checks build them alone).
        SteamOwnedLibrary.silverspotOfflineProbe = { DockOffline.offlineMode }
        BCDEpicSytOffline.isOn = { DockOffline.offlineMode }
        defer { SilverspotCustomArt.apply(&games) }
        guard BCDArtworkMatcher.enabled else { return }
        var wanted: [String] = []
        for i in games.indices where BCDArtworkMatcher.wantsArtwork(games[i]) {
            if let appID = BCDArtworkMatcher.cached(games[i].title) {
                games[i] = BCDArtworkMatcher.dressed(games[i], appID: appID)
            } else if !BCDArtworkMatcher.recentlyMissed(games[i].title) {
                wanted.append(games[i].title)
            }
        }
        if !wanted.isEmpty { BCDArtworkLookup.shared.lookUp(wanted) { [weak self] in self?.rebuildForArtwork() } }
    }
}

@MainActor final class BCDArtworkLookup {
    static let shared = BCDArtworkLookup()
    private var running = false
    /// Titles asked about in this app run (a failed request is not asked again until the next start).
    private var asked = Set<String>()
    private static let perRun = 25

    func lookUp(_ titles: [String], then done: @escaping () -> Void) {
        guard !running, !DockOffline.offlineMode, asked.count < Self.perRun else { return }
        let fresh = Array(titles.filter { asked.insert(BCDArtworkMatcher.cacheID($0)).inserted }.prefix(Self.perRun))
        guard !fresh.isEmpty else { return }
        running = true
        Task { @MainActor in
            var found = 0
            for title in fresh {
                if LibraryModel.shared.current != nil || DockOffline.offlineMode { break }   // a game started, or offline mode came on
                do {
                    let results = try await SteamCatalog.search(title)
                    let candidates = results.map { BCDArtworkMatcher.Candidate(id: $0.id, name: $0.name) }
                    if let match = BCDArtworkMatcher.best(for: title, among: candidates) {
                        BCDArtworkMatcher.remember(title, appID: match.id)
                        found += 1
                        LogStore.shared.log("[artwork] \(title): matched \(match.name) (\(match.id))")
                    } else {
                        BCDArtworkMatcher.rememberMiss(title)
                        LogStore.shared.log("[artwork] \(title): no confident match in \(candidates.count) results")
                    }
                } catch {
                    LogStore.shared.log("[artwork] the store search failed (\(error.localizedDescription)); next start tries again")
                    break
                }
                try? await Task.sleep(nanoseconds: 400_000_000)
            }
            running = false
            if found > 0 { done() }
        }
    }
}
