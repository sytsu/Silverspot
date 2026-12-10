<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# Validating the two cache switches (roadmap S5)

**2026-12-10:** both switches, and the other caches, are now on by default through `fast-starts`, with a fall back per game instead
of the device pass below ([fast-starts.md](fast-starts.md)). `experimental-speed` now gates the lanes and frame pacing; it still
turns the caches on when `fast-starts = 0`. The steps below still measure each switch.

Both switches exist since brief S1/S2 (`shader-caches.md`) and are off by default: neither has been tried on a device. This brief
adds the roadmap's master switch and the steps that decide whether each becomes the default.

## The master switch

`experimental-speed = 1` in bcd.cfg turns on every Silverspot speed change that waits for a device test. Today that is:

| Switch | Settings › Storage › Faster starts | What it does |
| --- | --- | --- |
| `env.SILVERSPOT_DXMT_CACHE_64` | Keep shaders of 64-bit Direct3D 11 games | 64-bit Direct3D 9 to 11 games keep DXMT's converted shaders and Metal's pipeline cache in Application Support, as 32-bit games already do |
| `pso-archive` | Keep compiled Direct3D 12 pipelines | madeira-d3d12 keeps each game's pipelines in Metal binary archives |

A switch set by hand in Settings keeps its value either way (on or off); `experimental-speed` only changes the default of a switch
never touched. Loosened memory ordering (R1) and draw skipping (S9) will stay opt-in on their own, outside this switch. Later briefs
add their own off-until-tested changes to it.

### In Settings (2026-12-08)

Settings › Storage › Faster starts › **Experimental speed-ups** writes this line (on: `experimental-speed = 1`; off: the line is
removed), so it needs no text editor. The two cache switches below it follow it until set by hand. Each lane that changes what code
runs (C runtime, middleware, Godot and .NET, a game's ARM64 build) goes back by itself for a game whose start crashes on it, and that
game's page offers to try again. Limits: the switch is global (no per-game value), and the preview build shows it without writing
anything.

## Device steps (for Liz)

Before: Settings › Developer › Logs on; note the build number. The `[launch-timeline]` line is logged when a start reaches "loaded".
With M1 merged it also carries `pso-runtime-compiled` and `dxmt-convert-ms`.

**A. DXMT shader cache, 64-bit Direct3D 11.** A 64-bit Direct3D 11 game that compiles many shaders (for example a Unity or Unreal 4
game), played to the same place each time:

1. Switch off. Start, wait for "loaded", close. Start again, wait, close.
2. Switch on (Settings › Storage › Faster starts › Keep shaders of 64-bit Direct3D 11 games). Start, close. Start again, close.
3. Pass when the fourth start's `pipelines`/`pso-runtime-compiled` is at least 50 % below the second's and `pipeline-s` (and
   `dxmt-convert-ms`) fell, the game draws right, and `Application Support/Silverspot/DXMTCache/dxmt/<exe>/` holds files.
4. Fail when the game draws wrong, crashes at the first frame, or the numbers do not move (then the folder lookup was not the gap).

**B. Direct3D 12 pipeline archives.** GTA V Enhanced or RDR2 (or any Direct3D 12 game that loads past its menu):

1. Switch off: start twice to "loaded".
2. Switch on (Keep compiled Direct3D 12 pipelines): start twice to "loaded".
3. Pass when the fourth start's `[pso-archive] ... N pipelines found ..., M not` shows at least 90 % found, `pipeline-s` falls,
   and the game draws right.
4. Fail on wrong drawing, a crash, or a `[pso-archive]` line that finds nothing.

**C. The master switch.** Fresh install (or both switches never touched): `experimental-speed = 1` in bcd.cfg, then both rows in
Settings show on. Turn one off by hand: it stays off with `experimental-speed = 1`.

Send: the four `[launch-timeline]` lines of A and of B, the `[pso-archive]` lines, and pass or fail for each.

## After a pass

Flip the passing switch's default (one line each in `SilverspotSettingsRows.swift`: `?? cachesByDefault` becomes `?? true`),
change its catalog note in `build/tools/gen-config-catalog.py` and its Settings note, and log the change in `CHANGES-Silverspot.md`.
A switch that fails stays off and its row says why.

## Limits

- Not tried on a device: the steps above are the test.
- Pipeline archives are tied to the iOS version and GPU; after an update the first start compiles again (`SilverspotRewarm`).
