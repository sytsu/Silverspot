// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): Prepare every game, one after another (Settings › Storage › Faster starts).

import Foundation

/// Which games "Prepare every game" takes, in order. Foundation only, so the host check runs it and the preview build takes it.
/// A game goes in when it is installed and was never prepared (or played far enough to count), or when it is marked for re-warming
/// (SilverspotRewarm: an iOS update, a new GPU, or an app update that brought another FEX). The most recently played go first, then
/// games never played, by title. SilverspotPrepare runs them one at a time, each closing by itself when its code is translated.
enum SilverspotPrepareQueue {
    struct Candidate: Equatable {
        var id: String
        var title: String
        var installed: Bool
        var lastPlayed: Date?
        var preparedAt: Date?
        var stale: Bool
    }

    /// What is left, kept across Silverspot's restarts (SilverspotRelaunch): the games still to start and, when Silverspot had to open
    /// again between a game's ahead-of-time stage and the game itself, that game, which then starts at once.
    struct Saved: Codable, Equatable {
        var ids: [String]
        var warm: String?
        var saved: Double
    }

    static func encode(_ s: Saved) -> Data? { try? JSONEncoder().encode(s) }
    static func decode(_ d: Data?) -> Saved? { d.flatMap { try? JSONDecoder().decode(Saved.self, from: $0) } }

    /// `id` first, once, keeping the rest in order (a game asked for by hand goes ahead of the list).
    static func front(_ id: String, of ids: [String]) -> [String] { [id] + ids.filter { $0 != id } }

    static func order(_ games: [Candidate]) -> [String] {
        games.filter { $0.installed && ($0.preparedAt == nil || $0.stale) }
            .sorted { a, b in
                switch (a.lastPlayed, b.lastPlayed) {
                case let (x?, y?) where x != y: return x > y
                case (_?, nil): return true
                case (nil, _?): return false
                default: return a.title.localizedCaseInsensitiveCompare(b.title) == .orderedAscending
                }
            }
            .map(\.id)
    }

    /// The Settings row's words: idle with n games to prepare, running with n left after the current one, or (`paused`) n games waiting
    /// for Silverspot to open again (SilverspotRelaunch: one game session per run of the app).
    static func row(waiting: Int, running: Bool, paused: Bool = false) -> (title: String, note: String, enabled: Bool) {
        if running, paused {
            return ("Stop preparing every game",
                    "\(waiting == 1 ? "1 game waits" : "\(waiting) games wait") for Silverspot to open again: close it and open it, and the "
                    + "next one starts by itself.", true)
        }
        if running {
            return ("Stop preparing every game",
                    waiting == 0 ? "The last game is being prepared now." : "\(waiting) more after the one being prepared now.", true)
        }
        if waiting == 0 { return ("Prepare every game", "Every installed game is prepared.", false) }
        return ("Prepare every game",
                "Starts \(waiting == 1 ? "the 1 installed game" : "the \(waiting) installed games") not prepared yet, or not since an update, one "
                + "after another with their sound off; each closes by itself when its code is translated (3 to 20 minutes). Silverspot starts one "
                + "game each time it opens, so between games it asks you to close it and open it again; the next one then starts by itself. "
                + "You can lock your phone while one runs.", true)
    }
}
