// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): runs of several starts (Prepare every game, Prepare's ahead-of-time stage, the A/B measurement) across
// Silverspot's restarts.
// Silverspot (2026-12-12): nothing saved from an earlier run starts a game without the player's word (agreed, atLaunch, confirm).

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

    /// Silverspot (2026-12-12): a start goes on by itself after a restart only when the player tapped "Close Silverspot" on the restart
    /// question at most this long before. Anything else saved from an earlier run (iOS closed Silverspot, the player swiped it away
    /// or opened it hours later for something else) is asked about first: no game starts without a tap in this run of the app.
    static let agreedMaxAge: TimeInterval = 10 * 60
    static let agreedKey = "silverspot.relaunch.agreed"

    static func agreed(at: Date?, now: Date) -> Bool { at.map { now >= $0 && now.timeIntervalSince($0) <= agreedMaxAge } ?? false }

    enum AtLaunch: Equatable { case start, ask, drop }
    /// What happens at launch to a saved start: dropped when too old, started when the player agreed to the restart, else asked.
    static func atLaunch(fresh: Bool, agreed: Bool) -> AtLaunch { !fresh ? .drop : agreed ? .start : .ask }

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

    /// The restart question's "Close Silverspot" (ContentView's alert, BCDLiveStore's closeForRestart), just before exit.
    static func noteAgreed() {
        UserDefaults.standard.set(Date().timeIntervalSince1970, forKey: agreedKey)
        UserDefaults.standard.synchronize()
    }

    /// Whether this run of the app follows a restart the player agreed to; read once, at launch.
    private static func takeAgreed() -> Bool {
        let d = UserDefaults.standard
        let at = (d.object(forKey: agreedKey) as? Double).map(Date.init(timeIntervalSince1970:))
        d.removeObject(forKey: agreedKey)
        return agreed(at: at, now: Date())
    }

    /// Asks before a start nobody tapped for in this run. Waits (about a minute) until Silverspot is in front with nothing over its
    /// interface and no game running; `answer` gets true, false, or nil when the question could not be shown.
    @MainActor static func confirm(_ title: String, _ message: String, yes: String, no: String = "Not now", tries: Int = 0,
                                   answer: @escaping @MainActor (Bool?) -> Void) {
        if LibraryModel.shared.current != nil || tries >= 30 { answer(nil); return }
        guard UIApplication.shared.applicationState == .active, LibraryModel.shared.error == nil, LibraryModel.shared.restartNotice == nil,
              let top = BCDCrashPrompt.presenter() else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                MainActor.assumeIsolated { SilverspotRelaunch.confirm(title, message, yes: yes, no: no, tries: tries + 1, answer: answer) }
            }
            return
        }
        LogStore.shared.log("[relaunch] asking: \(title)")
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: no, style: .cancel) { _ in MainActor.assumeIsolated { answer(false) } })
        let go = UIAlertAction(title: yes, style: .default) { _ in MainActor.assumeIsolated { answer(true) } }
        alert.addAction(go)
        alert.preferredAction = go
        top.present(alert, animated: true)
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

    /// Once, at the first scene (SilverspotLinks.start). A game the player asked for just before Silverspot closed comes first; Prepare's
    /// list and a measurement then wait for the next opening (their saved runs keep). Otherwise a saved run goes on when Silverspot is in
    /// front and nothing runs. Each starts by itself only after "Close Silverspot" on the restart question (takeAgreed); else it asks.
    @MainActor static func resumeAtLaunch() {
        let agreed = takeAgreed()
        if let d = UserDefaults.standard.dictionary(forKey: playKey), let id = d["id"] as? String, let at = d["at"] as? Double {
            UserDefaults.standard.removeObject(forKey: playKey)
            let how = atLaunch(fresh: playFresh(saved: Date(timeIntervalSince1970: at), now: Date()), agreed: agreed)
            if how != .drop {
                LogStore.shared.log("[relaunch] \(id) was asked for before Silverspot closed: " + (how == .start ? "starting it" : "asking first"))
                startingAfterLaunch = true
                game(id) { found in
                    SilverspotRelaunch.startingAfterLaunch = false
                    guard let found, LibraryModel.shared.current == nil else { return }
                    if how == .start { BCDLiveStore.shared.play(found); return }
                    SilverspotRelaunch.confirm("Start \(found.title)?", "You tapped Play on it before Silverspot closed.", yes: "Start") { yes in
                        guard yes == true, LibraryModel.shared.current == nil else { return }
                        BCDLiveStore.shared.play(found)
                    }
                }
                return
            }
        }
        SilverspotPrepare.shared.resumeSaved(agreed: agreed)
        SilverspotABTest.shared.resumeSaved(agreed: agreed)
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
