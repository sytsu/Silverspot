// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-19): remote control through the Live Logs server, for debugging a game from a Mac.

import Foundation

#if !BCD_PREVIEW
/// Silverspot (2026-12-19): what /api/do may do. a=status | play&id= | config&id= | setconfig&id=&text= (every line passes the policy a
/// downloaded list must pass) | restart&id= (closes Silverspot; the game starts by itself if it opens again within
/// five minutes). Logged as "[remote]".
@MainActor enum SilverspotRemote {
    static func install() { BCDLiveLogServer.remote = { a, id, text in MainActor.assumeIsolated { run(a, id: id, text: text) } } }

    static func run(_ action: String, id: String?, text: String?) -> String {
        LogStore.shared.log("[remote] \(action) \(id ?? "")")
        let live = BCDGamePageLive()
        let game = id.flatMap { id in BCDLiveStore.shared.store.games.first { $0.id == id } }
        let entry = game.flatMap { live.entry(for: $0) }
        switch action {
        case "status":
            return "running=\(LibraryModel.shared.current != nil) sessions=\(LibraryModel.sessionsThisRun) restart-needed=\(SilverspotRelaunch.needed)"
        case "play":
            guard let id, game != nil else { return "error: no such game" }
            if SilverspotRelaunch.needed { return "error: restart needed (a=restart&id=\(id))" }
            SilverspotLinks.shared.run(.play(id))
            return "ok"
        case "config":
            guard let entry else { return "error: no such game" }
            return GameProfile(windowsPath: entry.windowsPath).text
        case "setconfig":
            guard let game, let text else { return "error: no such game or no text" }
            for raw in text.split(whereSeparator: \.isNewline) {
                let line = RecommendationLine(text: raw.trimmingCharacters(in: .whitespaces))
                if line.text.isEmpty || line.isComment { continue }
                guard line.key != nil else { return "error: not a key = value line: \(line.text)" }
                do { try RecommendationsStore.policy.check(line, at: "remote") } catch { return "error: \(error)" }
            }
            live.saveConfig(text, for: game)
            return "ok"
        case "restart":
            guard let id, game != nil else { return "error: no such game" }
            UserDefaults.standard.set(["id": id, "at": Date().timeIntervalSince1970], forKey: SilverspotRelaunch.playKey)
            SilverspotRelaunch.noteAgreed()
            BCDSessionRecorder.closingOnPurpose()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { exit(0) }   // after the answer has left
            return "ok: closing; open Silverspot again within five minutes"
        default:
            return "error: unknown action (status, play, config, setconfig, restart)"
        }
    }
}
#endif
