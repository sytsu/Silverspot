<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08) -->
# Deck-style frame pacing (roadmap R2)

**State:** built, not tried on a device. Off by default. `frame-pacing = 1` in bcd.cfg turns it on, and so does
`experimental-speed = 1` unless `frame-pacing = 0` is set.

## The problem

Silverspot has two ways to hold a game below the panel's rate:

- **The per-game Frame-rate limit** (60, 30, 40, display maximum). This is DXMT's vsync mode:
  `presentDrawable:afterMinimumDuration:` asks the display to keep each frame for at least 1/60, 1/30 or 1/40 s. Each frame then
  stays on screen for the same whole number of refreshes, the way the Steam Deck's 40 Hz mode does.
- **The fixed frame cap** (Settings › Graphics › Frame cap, `env.MADEIRA_FPS_CAP`, 10 to 120). The governor in `server_ios.c`
  makes DXMT's encode thread, or madeira-d3d12's Present, wait for its next deadline. The frame is then shown at whichever refresh
  comes next. That's a wait before the present, not paced by the display, so frame times jitter by up to one refresh around the
  target.

## What R2 changes

With `frame-pacing` on, a fixed cap the panel can show evenly becomes the session's vsync mode, and the governor stops waiting
for it as well:

| Cap | Mode | Each frame | Needs |
| --- | --- | --- | --- |
| 30 | 3 | 4 refreshes at 120 Hz, 2 at 60 Hz | DXMT's mode 3 (`has30Cap`) |
| 40 | 4 | 3 refreshes at 120 Hz | a 120 Hz panel and DXMT's mode 4 (`has40Cap`) |
| 60 | 1 | 2 refreshes at 120 Hz, 1 at 60 Hz | — |
| 120 | 0 (display maximum) | 1 refresh | a 120 Hz panel |

- **The lower of the game's limit and the cap wins.** For example, a game limited to 30 with a cap of 40 stays at 30.
- **The session follows the paced mode.** `LibraryEntry.effectiveFPSMode` reads the paced mode first, so the vsync mode, the
  session's rate (`BCD_SESSION_HZ`) and the display link's intent (`ProMotionIntent.apply`) all follow without new lines in BCD's
  code.
- **The governor is told not to wait.** `applyEnvironment` then sets `MADEIRA_FPS_CAP_PACED = 1`. The governor in `server_ios.c`
  reads it before it arms and leaves the cap to the display. `[fps-gov] the N fps cap is paced by the display` in the log.
- **Direct3D 12 is covered too.** madeira-d3d12 presents through winemetal's `presentDrawable`, so the vsync mode holds it as well.
- **Other caps keep the governor's wait, as before.** These are 20, 24, 25, and 40 or 120 on a 60 Hz panel. With frame-pacing on,
  `[frame-pacing] … not a cap this panel paces evenly` says so.
- **Settings › Frame cap now offers 120.** The governor already accepted up to 120.
- **The HUD shows the frame-time target.** Its limit words become `cap 40 · 25.0 ms · 120 Hz`. They say `uneven` when the panel
  can't show the cap evenly (25 fps on 120 Hz).

## Switches

| Key | Values |
| --- | --- |
| `frame-pacing` | empty (the default: on only with `experimental-speed = 1`), `1`, or `0` (off even with `experimental-speed`) |
| `env.MADEIRA_FPS_CAP` | the existing cap; 30, 40, 60 and 120 are the ones paced by the display |
| `env.MADEIRA_FPS_CAP_PACED` | set by Silverspot for a paced session; not a setting |

## Device steps (for Liz)

1. On a 120 Hz iPhone or iPad, set Settings › Graphics › Frame cap = 40 and `frame-pacing = 1`. Leave the game's own limit at 60.
2. Start a Direct3D 11 game (DXMT) and turn on the HUD with its frame-time graph. Expect:
   - the log shows `[frame-pacing] … paced by the display (vsync mode 4, 40 fps on a 120 Hz panel)`;
   - the log shows `[fps-gov] the 40 fps cap is paced by the display`;
   - the HUD shows `cap 40 · 25.0 ms · 120 Hz`.
3. Compare the frame-time graph with `frame-pacing = 0` (the governor's wait). With pacing, frames should sit on a flat 25 ms line.
   Without it, expect spikes of ±8 ms. Note the HUD's 1 % low for both.
4. Repeat with a Direct3D 12 game (madeira-d3d12) and with cap 30.
5. Set cap 25. The log should say it isn't paced evenly, and the HUD should say `uneven`.
6. On a 60 Hz device, cap 40 should not be paced (the log says so), and cap 30 should be.

## Honest limits

- **Vulkan games (KosmicKrisp) don't present through winemetal.** Their own pacing (`vulkan_ios.c`) follows the vsync mode with a
  timed wait, which is not paced by the display.
- **The power governor (`env.MADEIRA_FPS_GOV_MW`) is unchanged.** It moves its cap between 60, 40, 30, 24 and 20 while a game runs,
  and keeps waiting as before.
- **The display maximum (120) isn't a hard cap.** On a 120 Hz panel mode 0 shows each frame for one refresh, but a game that
  presents faster is held only by the drawable pool, as it is today.
- **Frame-time jitter from the game itself is not fixed.** A game that takes 30 ms for a frame under a 40 cap still misses a
  refresh. The display only stops the cap from adding jitter of its own.
- **Not run on a device.** The rules are compiled and run by the host check where `swiftc` exists (macOS CI). The preview workflow
  type-checks the app.
