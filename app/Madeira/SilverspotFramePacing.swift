// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): roadmap R2, Deck-style frame pacing.
//
// The fixed frame cap (env.MADEIRA_FPS_CAP, Settings › Graphics › Frame cap) is held by server_ios.c's governor: DXMT's encode
// thread and madeira-d3d12's Present wait for the next deadline (mach_wait_until), and the frame is then shown at whichever refresh
// comes next. That's a wait before the present, not paced by the display, so frame times jitter by up to one refresh. The
// per-game Frame-rate limit already paces by the display: presentDrawable:afterMinimumDuration: (DXMT's vsync modes 1, 3 and 4)
// shows each frame for the same whole number of refreshes.
//
// With frame-pacing = 1 (or experimental-speed = 1), a fixed cap the panel can pace evenly becomes that kind of limit for the
// session:
//   30 -> mode 3, 40 -> mode 4 (120 Hz panels; 3 refreshes a frame, the Deck's 40 Hz), 60 -> mode 1, 120 -> mode 0 (the panel's
//   maximum, on a 120 Hz panel)
// The lower of it and the game's own limit wins. MADEIRA_FPS_CAP_PACED = 1 tells the governor not to wait as well, so the
// display is the only pacer. Other caps (20, 24, 25) and devices that can't pace a cap evenly keep the governor's wait. The HUD
// shows the frame-time target. Log tag: [frame-pacing]. docs/silverspot/frame-pacing.md.

import Foundation

enum SilverspotFramePacing {
    static let key = "frame-pacing"
    static let pacedEnv = "MADEIRA_FPS_CAP_PACED"
    /// The caps a 120 Hz panel shows for a whole number of refreshes each, as Settings offers them (60 Hz panels: 30 and 60).
    static let presets = [30, 40, 60, 120]

    /// frame-pacing: "1" on, "0" off, otherwise on with experimental-speed = 1.
    static func enabled(_ setting: String?, experimentalSpeed: Bool) -> Bool {
        switch setting {
        case "1"?: return true
        case "0"?: return false
        default: return experimentalSpeed
        }
    }

    /// DXMT's vsync mode that holds a cap by the display; nil when it can't (30 needs DXMT's mode 3, 40 a 120 Hz panel and DXMT's
    /// mode 4, 120 a 120 Hz panel).
    static func mode(cap: Int, panelHz: Int, has30: Bool = true, has40: Bool) -> Int32? {
        switch cap {
        case 30: return has30 ? 3 : nil
        case 40: return has40 && panelHz >= 120 ? 4 : nil
        case 60: return 1
        case 120: return panelHz >= 120 ? 0 : nil
        default: return nil
        }
    }

    /// The frame rate a vsync mode holds (0: the panel's maximum; 2, uncapped: none).
    static func fps(mode: Int32, panelHz: Int) -> Int? {
        switch mode {
        case 1: return 60
        case 3: return 30
        case 4: return 40
        case 0: return panelHz
        default: return nil
        }
    }

    /// The session's mode when the cap is paced by the display: the lower of the game's limit and the cap's mode. nil: the cap
    /// stays the governor's (none set, or one the panel can't pace evenly).
    static func session(gameMode: Int32, cap: Int?, panelHz: Int, has30: Bool = true, has40: Bool) -> Int32? {
        guard let cap, let capMode = mode(cap: cap, panelHz: panelHz, has30: has30, has40: has40), let capFPS = fps(mode: capMode, panelHz: panelHz) else {
            return nil
        }
        if let gameFPS = fps(mode: gameMode, panelHz: panelHz), gameFPS <= capFPS { return gameMode }
        return capMode
    }

    /// True when each frame at `fps` lasts the same whole number of refreshes.
    static func even(fps: Int, panelHz: Int) -> Bool { fps > 0 && panelHz > 0 && panelHz % fps == 0 }

    /// The HUD's words for a cap: "cap 40 · 25.0 ms · 120 Hz", with "uneven" when the panel can't show it evenly.
    static func words(cap: Double, panelHz: Int) -> String {
        let fps = Int(cap.rounded())
        return "cap \(fps) · " + String(format: "%.1f ms", 1000 / cap) + (even(fps: fps, panelHz: panelHz) ? "" : " uneven") + " · \(panelHz) Hz"
    }
}

// MARK: - The session

extension SilverspotFramePacing {
    static var on: Bool { enabled(MadeiraConfig.get(key), experimentalSpeed: MadeiraConfig.get("experimental-speed") == "1") }

    /// The game's fixed cap: its own line, else bcd.cfg's (10 to 120, as the governor reads it).
    static func cap(for entry: LibraryEntry) -> Int? {
        let own = entry.gameConfigText.map(GameProfile.parse)?["env.MADEIRA_FPS_CAP"]
        return (own ?? MadeiraConfig.get("env.MADEIRA_FPS_CAP")).flatMap { Int($0.trimmingCharacters(in: .whitespaces)) }
            .flatMap { (10...120).contains($0) ? $0 : nil }
    }

    /// The paced mode of the entry's next session; nil: as before (LibraryEntry.effectiveFPSMode reads this first).
    static func sessionMode(for entry: LibraryEntry) -> Int32? {
        guard on else { return nil }
        return session(gameMode: ProMotionIntent.supportedMode(entry.fpsMode), cap: cap(for: entry), panelHz: ProMotionIntent.panelMaxFPS,
                       has30: ProMotionIntent.has30Cap, has40: ProMotionIntent.has40Cap)
    }

    /// LibraryEntry.applyEnvironment: the session's vsync mode and rate already come from LibraryEntry.effectiveFPSMode, which is
    /// sessionMode when it applies; here the governor is told not to wait as well.
    static func applyAtSessionStart(_ entry: LibraryEntry) {
        guard let paced = sessionMode(for: entry) else {
            unsetenv(pacedEnv)
            if on, let cap = cap(for: entry) {
                LogStore.shared.log("[frame-pacing] \(entry.title): \(cap) fps is not a cap this \(ProMotionIntent.panelMaxFPS) Hz panel paces evenly; "
                                    + "the governor holds it as before")
            }
            return
        }
        setenv(pacedEnv, "1", 1)
        let panel = ProMotionIntent.panelMaxFPS
        LogStore.shared.log("[frame-pacing] \(entry.title): the \(cap(for: entry) ?? 0) fps cap is paced by the display (vsync mode \(paced), "
                            + "\(fps(mode: paced, panelHz: panel) ?? 0) fps on a \(panel) Hz panel); the governor does not wait")
    }
}
