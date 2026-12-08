<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08): roadmap section 10, the device test protocol. -->
# Device test protocol

Every Silverspot speed change since the roadmap is off by default until it passes this protocol on a device. This page says how to
run one pass, which games to use, and what passes. Each brief's own page has its exact log lines and steps; the table at the end
links them.

## The device and the run

- **Device:** iPhone 16 (A18, TXM, iOS 26.x). The same JIT method for every run of a comparison. Plugged in, under 80 % charge,
  cool to the touch (let it rest between runs if it got warm).
- **Build:** note the Silverspot build number. Settings › Developer › Logs on.
- **Network:** the same for every run of a comparison (Steam's client and downloads change start times).

## The games

One game per engine family and one per graphics route. These are proposals from the games BCD's compatibility list already
documents (`recommended/compatibility.json`), so they are known to start. **Check the game page's Engine row (E1) before testing:**
it reads the game's files, and a title whose engine differs from this table is replaced by one that matches.

| Family / route | Proposed game | Tier | Lanes and switches it exercises |
| --- | --- | --- | --- |
| LÖVE | Balatro (not in BCD's list; any LÖVE game) | A | N7-LÖVE (native LuaJIT), C3, C4 |
| Godot (.NET) | Slay the Spire 2 | A | N7-Godot, N4 (.NET), C3 |
| Unity Mono | Hollow Knight: Silksong, Timberborn or PEAK | A | C3, C4, N1, N2 if it ships SDL2/OpenAL, S5 caches |
| Unity IL2CPP | Schedule I (default branch) or Megabonk | A | C3, C4, N1, S5 caches |
| XNA / FNA | Celeste | A | N4 (FNA), N2 (SDL2, FAudio) |
| Source | Half-Life 2 | A | C3, C4, N1, S5 DXMT cache |
| Unreal, Direct3D 11 | Kingdom Hearts III or Batman: Arkham Knight | A/B | C3, C4, S5 DXMT cache, S7 scavenger |
| Direct3D 12 | Marvel's Spider-Man Remastered | B | S5 pso-archive, S6 manifest, S8, S9 |

GameMaker games (Undertale, DELTARUNE, Pizza Tower, Risk of Rain Returns) are not a roadmap family yet; one of them is a useful
control: nothing in the engine lanes applies to it, so only C3, C4 and the caches can change it.

## For each switch

1. **Clear the caches:** Settings › Storage › Faster starts › Clear shaders of the game, and turn "Keep translated game code" off and
   on again if the brief tests the translation cache from empty.
2. **Prepare, or not,** as the brief's page says (the game page › Faster starts › Prepare for a fast start).
3. **Three starts** of the same 2-minute route (the same save, the same path), each closed from the game's own menu. For a Tier A
   game, then one **10-minute session**.
4. **Export the logs:** Settings › Logs › Export Silverspot's log (keep each run's file, named `off.txt` / `on.txt`).
5. **Compare:** `tools/silverspot-bench.py off.txt on.txt` (switch off against on), or `tools/silverspot-bench.py bcd-log.txt` (first
   start against the later ones). `--gates` prints the R3 and S8 gates. Paste the table into the PR or the issue.

Do the off runs and the on runs on the same day, in the order off, on, off for a switch whose result looks marginal (a second off run
shows how much the device itself drifts).

### By itself, for a first look

The game page › Faster starts › **Measure experimental speed-ups** (`app/Madeira/SilverspotABTest.swift`) does steps 3 to 5 for one
game on its own: four starts, `experimental-speed` off, on, off, on, each closed by Silverspot after 150 s, then the median time to
steady frames, the stutter blamed on translation or pipelines per minute, and the code from the cache, off against on. The result
stays on the row and goes into the log as an `[ab]` line. The player's own `experimental-speed` comes back afterwards, and when
stopped. It never runs while a game is prepared.

Its limits: nobody plays, so it measures the start and whatever the game shows by itself (a menu, an attract mode). A game that needs
a tap before it draws steadily never reaches "loaded" and gives "Not enough". The caches fill over the four starts, and alternating
spreads that over both sides; it does not clear them. Switches set one by one in Settings keep their own value on both sides. It is
a first look, not a pass: a switch still needs the full protocol above before it becomes a default.

**Across restarts (2026-12-08).** BCD starts one game session per run of the app, so the four starts need Silverspot opened four
times. After each start, Silverspot saves the measurement and asks to be closed and opened again. The next start then begins by itself
(`relaunch.md`). A measurement saved more than 6 hours ago is dropped, and its switch is put back. The time to steady frames
is counted from the launch timeline's `environment` stage, not from Play. Each start after Silverspot opens again waits for JIT
first, and that wait is not the switch's doing.

**Any one switch (2026-12-08).** The "What to measure" row above it picks the switch the four starts turn off and on:

| Row | What moves | Held (not measured) when |
| --- | --- | --- |
| Experimental speed-ups | bcd.cfg's `experimental-speed` | never |
| Keep translated game code | Settings › Storage's switch | bcd.cfg or the game's own settings set `env.SILVERSPOT_FEX_IRCACHE` |
| Keep translated ARM64 code | bcd.cfg's `env.SILVERSPOT_FEX_NATIVECACHE` | the translation cache is off; the game's own settings set it |
| Shaders of 64-bit Direct3D 11 games | Settings › Storage's switch | the shader scavenger is on; a line sets `env.SILVERSPOT_DXMT_CACHE_64` |
| Direct3D 12 pipeline archives | Settings › Storage's switch | the pipeline manifest is on; a line sets `pso-archive` |

Each is put back as it was afterwards and when stopped, including a Settings switch never set by hand (it goes back to following
`experimental-speed`). The other switches keep their value on both sides, so measuring one with `experimental-speed = 1` measures it
on top of the rest. A cache measured this way may be cold on the first "on" start, which fills it; with two starts a side the median is
their mean, so that cold start shows in the result (as it would for a player). Measuring Keep translated game code fills that cache on the
"on" starts and leaves it, so the next play is as fast as before.

## What passes

- **The brief's own acceptance line** (its page, "Measuring it" or "Device acceptance").
- **Tier A** (2D and indie, LÖVE, Godot, FNA/XNA, Unity with moderate scenes, moderate Direct3D 9 to 11): from start to steady frames
  close to the game's own load time; **zero** frames blamed on translation or pipeline stutter after "loaded" in the 10-minute session
  (the `[stutter]` line); the chosen cap held with the 1 % low at or above 90 % of it; no audio underruns.
- **Tier B** (heavy AAA, open worlds, large Direct3D 12): Prepare removes most repeat stutter; what remains is reported and blamed in
  `[stutter]`, never hidden.
- **No new crash class:** Auto-tune's crash notes and the lanes' fall-back lines (`[crt-lane]`, `[dll-compat]`, `[arm64-build]`,
  `[engine-lane]`) show no new kind of crash. A lane that fell back is a failure for that lane on that game, even if the next start
  was fine.
- **The fall back works:** for each engine lane, the same game with the lane forced off (its switch at 0) still starts and plays.

A switch becomes a default only after its pass, one family at a time where the lane has a family list (`passedFamilies` in the lane's
Swift file).

## The switches and their pages

The master switch is Settings › Storage › Faster starts › Experimental speed-ups (`experimental-speed = 1`); each switch below can
also be set alone, and a switch set by hand wins.

| Brief | Switch | Page |
| --- | --- | --- |
| M1, E1 | on already (measurement, classifier) | `measurement.md`, `engine-classifier.md` |
| S5 | `env.SILVERSPOT_DXMT_CACHE_64`, `pso-archive` | `cache-switches.md` |
| C3, C4a | `env.SILVERSPOT_FEX_NATIVECACHE = 1` (`= verify` first) | `native-cache.md` |
| C4b, C4c | `silverspot-aot = 1` | `aot.md`, `static-map.md` |
| Cache identity | `env.SILVERSPOT_FEX_IRCACHE_SOURCE = 1`, `translation-cache-age = 1` (play, install an IPA of the same FEX, play again) | `cache-identity.md` |
| N1 | `crt = builtin` | `crt-lane.md` |
| N2 | `env.MADEIRA_DLL_COMPAT = 1` | `middleware.md` |
| N3 | `steam-arm64 = native` | `steam-arm64.md` |
| N4, N7 | `engine-lane` | `dotnet-lane.md`, `godot-lane.md`, `love-native.md` |
| S6 | `pso-manifest` | `pipeline-manifest.md` |
| S7 | `shader-scavenge` | `shader-scavenger.md` |
| S4, S8 | `pso-pairs` (the gate's count; S8 itself is not built) | `metal4-unspecialized.md` |
| S9 | `async-pipelines` (opt-in only) | `async-pipelines.md` |
| R1 | the advice row (on); loosened ordering stays opt-in | `stutter-advice.md` |
| R2 | `frame-pacing` | `frame-pacing.md` |
| R3 | gate only | `speculative-translation.md` |
| FEX upstream | `env.MADEIRA_FEX_PCMPX_INLINE`, `env.MADEIRA_FEX_INLINE_DIV`, `env.MADEIRA_FEX_SHUFPS_SAME`, `env.MADEIRA_FEX_RESERVE_UNTRACKED` | `fex-upstream.md` |
| 32-bit timer | `env.SILVERSPOT_QPC32` (a 32-bit game; frame times and the A/B's steady frames) | `qpc32.md` |

## Limits

- The proposed titles are not tested by this page; the engine named for each is from the game's public modding and engine
  information and is confirmed only by the Engine row on the device.
- One device. A result on the A18 says little about an older chip's memory or a ProMotion display's cap.
- `tools/silverspot-bench.py` compares the lines a start logged; a start closed before "loaded" has no timeline and is left out.

