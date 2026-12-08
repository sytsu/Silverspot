// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): runs of several starts (Prepare every game, Prepare's ahead-of-time stage, the A/B measurement) across
// Silverspot's restarts.

import Foundation
#if !BCD_PREVIEW
import UIKit
import UserNotifications
#endif

/// BCD starts one Wine session per run of the app (env.MADEIRA_ONE_SESSION_PER_RUN, on by default): a second one in the same process
/// stops in the Wine server's registry setup (LibraryModel.sessionsThisRun), so ContentView holds the start and asks for a restart.
/// Everything Silverspot starts more than once in a row therefore saves where it is, asks the player to close Silverspot (BCD's own
/// "Close Silverspot to restart?"), and goes on by itself when Silverspot opens again. A run saved longer ago than `maxAge` is
/// dropped instead: the player opened Silverspot for something else. Foundation only here; the app side is below.
enum SilverspotRelaunch {
    static let maxAge: TimeInterval = 6 * 3600

    /// Whether the next start needs Silverspot to open again first.
    static func isNeeded(sessionsThisRun: Int, onePerRun: Bool) -> Bool { sessionsThisRun > 0 && onePerRun }

    /// Whether a run saved at `saved` still goes on at `now` (a clock set back counts as old).
    static func fresh(saved: Date, now: Date) -> Bool { now >= saved && now.timeIntervalSince(saved) <= maxAge }

    /// A game the player tapped Play on while BCD needed a restart starts by itself when Silverspot opens within this time.
    static let playMaxAge: TimeInterval = 5 * 60
    static let playKey = "silverspot.relaunch.play"

    static func playFresh(saved: Date, now: Date) -> Bool { now >= saved && now.timeIntervalSince(saved) <= playMaxAge }

    /// The question's words: what is done, and what starts by itself after.
    static func message(done: String, next: String) -> String {
        done + " Silverspot starts one game each time it opens: close it now and open it again, and " + next + " by itself."
    }
}

#if !BCD_PREVIEW
extension SilverspotRelaunch {
    @MainActor static var needed: Bool {
        isNeeded(sessionsThisRun: LibraryModel.sessionsThisRun, onePerRun: MadeiraConfig.flag("MADEIRA_ONE_SESSION_PER_RUN"))
    }

    /// BCD's "Close Silverspot to restart?" (BCDFrontEnd; the classic interface shows LibraryModel's notice). With Silverspot not in
    /// front (Prepare runs with the phone locked), a notification says so too.
    @MainActor static func ask(_ message: String) {
        LogStore.shared.log("[relaunch] " + message)
        LibraryModel.shared.restartNotice = message
        guard UIApplication.shared.applicationState != .active else { return }
        let content = UNMutableNotificationContent()
        content.title = "Silverspot needs to open again"
        content.body = message
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "silverspot.relaunch", content: content, trigger: nil))
    }

    /// A game asked for before Silverspot closed is on its way (resumeAtLaunch); automatic work waits for it.
    @MainActor static var startingAfterLaunch = false

    /// BCDLiveStore.play: a start BCD is about to hold for a restart is remembered, so it begins by itself when Silverspot opens again
    /// within `playMaxAge`. Prepare and the measurement never get here while a restart is needed; they save their own runs.
    @MainActor static func rememberPlay(_ id: String) {
        guard needed else { return }
        UserDefaults.standard.set(["id": id, "at": Date().timeIntervalSince1970], forKey: playKey)
        LogStore.shared.log("[relaunch] \(id) starts by itself if Silverspot opens again within \(Int(playMaxAge / 60)) minutes")
    }

    /// Once, at the first scene (SilverspotLinks.start). A game the player asked for just before Silverspot closed starts first; Prepare's
    /// list and a measurement then wait for the next opening (their saved runs keep). Otherwise a saved run goes on when Silverspot is in
    /// front and nothing runs.
    @MainActor static func resumeAtLaunch() {
        if let d = UserDefaults.standard.dictionary(forKey: playKey), let id = d["id"] as? String, let at = d["at"] as? Double {
            UserDefaults.standard.removeObject(forKey: playKey)
            if playFresh(saved: Date(timeIntervalSince1970: at), now: Date()) {
                LogStore.shared.log("[relaunch] starting \(id), asked for before Silverspot closed")
                startingAfterLaunch = true
                game(id) { found in
                    SilverspotRelaunch.startingAfterLaunch = false
                    guard let found, LibraryModel.shared.current == nil else { return }
                    BCDLiveStore.shared.play(found)
                }
                return
            }
        }
        SilverspotPrepare.shared.resumeSaved()
        SilverspotABTest.shared.resumeSaved()
    }

    /// A game of the library by id, once the library has loaded and the interface's Play is connected: `found` gets it, or nil after
    /// about a minute without it.
    @MainActor static func game(_ id: String, tries: Int = 0, found: @escaping @MainActor (BCDGame?) -> Void) {
        let games = BCDLiveStore.shared.store.games
        if (!games.isEmpty && BCDLiveStore.shared.canLaunch) || tries >= 12 { found(games.first { $0.id == id }); return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) { MainActor.assumeIsolated { SilverspotRelaunch.game(id, tries: tries + 1, found: found) } }
    }
}
#endif
