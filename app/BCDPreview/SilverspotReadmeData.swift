// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): the preview library the README's screenshots show (.github/workflows/silverspot-preview.yml sets
// SILVERSPOT_README, tools/ui-preview.py passes -SilverspotReadme YES). Only the preview app compiles this file.

import Foundation

extension BCDStore {
    /// BCD's sample library cut to its Steam games (Silverspot is a Steam app; each has Steam's pictures), and Hollow Knight as
    /// the last one played, so Home's top card shows art.
    /// BCD's own preview checks never pass the switch and keep the whole sample library.
    func silverspotReadme(now: Date) {
        games = games.filter { $0.store == .steam }   // Steam games only: each has Steam's pictures
        downloads = downloads.filter { $0.store == .steam }
        finishedToday = finishedToday.filter { done in games.contains { $0.id == done.id } }
        if let i = games.firstIndex(where: { $0.id == "367520" }) { games[i].lastPlayed = now - 12 * 60 }
    }
}
