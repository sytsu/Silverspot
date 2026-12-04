// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): the preview library the README's screenshots show (.github/workflows/silverspot-preview.yml sets
// SILVERSPOT_README, tools/ui-preview.py passes -SilverspotReadme YES). Only the preview app compiles this file.

import Foundation

extension BCDStore {
    /// BCD's sample library as Silverspot shows it: Steam games and games added from Files only (Silverspot is a Steam app,
    /// SilverspotSteamOnly), and a Steam game with its pictures as the last one played, so Home's top card shows art.
    /// BCD's own preview checks never pass the switch and keep the whole sample library.
    func silverspotReadme(now: Date) {
        games = games.filter { SilverspotSteamOnly.lists($0.store) }
        downloads = downloads.filter { SilverspotSteamOnly.lists($0.store) }
        finishedToday = finishedToday.filter { done in games.contains { $0.id == done.id } }
        let h: TimeInterval = 3600
        for (id, hoursAgo) in [("367520", 0.2), ("wc3", 3.0)] {
            if let i = games.firstIndex(where: { $0.id == id }) { games[i].lastPlayed = now - hoursAgo * h }
        }
    }
}
