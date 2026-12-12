<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-12) -->
# Faster starts and loads: what is built, what is next

The owner's goal (2026-12-12): after one translation session, opening a game should feel like opening a mobile game. This page is
the plan to continue from. **Nothing here is tried on a device.** The order below is a judgement, not a measurement: the first
device logs (`[launch-timeline]`, `[stutter]`, [device-test-protocol.md](device-test-protocol.md)) should reorder it.

## Where a later start spends its time

The launch timeline ([measurement.md](measurement.md)) stamps each start by stage. What already works on each stage, and what is
left:

| Stage | What it is | Covered by | Left |
| --- | --- | --- | --- |
| pool, environment | JIT is on, the environment is set | BCD's JIT paths | nothing here |
| wineserver, wine | Wine's server, then wineboot and the services | BCD's fast server start | A1, A2 below |
| steam | Steam's client signs in (Dock starts) | nothing | A5 |
| process | the game's EXE and DLLs load, start-up code runs | kept code ([fast-starts.md](fast-starts.md), [aot.md](aot.md)) | A3, A4 |
| graphics, first-frame | the device, the first shaders and pipelines | DXMT's cache, pipeline archives, the scavenger | A6 |
| loaded | intros, the first level's files | skip intro, read-ahead (below) | A7 |

## Built on 2026-12-12: read-ahead on by default, and before the tap

`app/Madeira/SilverspotReadAhead.swift`, `readahead` in bcd.cfg. Check: `tests/host/check-silverspot-readahead.py`. Log tag `[readahead]`.

- It was off unless `readahead = 1`. Now no line means on with `fast-starts`; `readahead = 0` is off (in a game's own file: for that
  game); `readahead = 1` is on even without `fast-starts`. A game whose faster starts fell back is left out unless `readahead = 1`.
- Recording is as before: for the first 60 s of a start, the large files the process holds open, in the order first seen.
- New: the list is read ahead **before Play is tapped**, when an installed game's page opens and when Silverspot comes to the front
  with a game to continue (the most recently played installed one). Once a game per run of the app, two games at most. Not while a
  game runs, in Low Power Mode, or when the device is hot. The tap reads the list ahead again, which costs nothing for files
  already in memory.
- Same caps: 128 MB a file, 1 GB in all, and it stops when iOS leaves Silverspot under 1.5 GB. The memory filled is the system's
  file cache, which iOS takes back first.

Limits: files opened and closed between two looks (0.25 s) are not recorded. A game on a slow external drive gains the most; on
the phone's own storage the gain may be small. A game's own `readahead = 0` is only seen at its next start, which then removes its
list.

## Built on 2026-12-12: the starting screen says how long is left

`SilverspotLaunchTimeline.stageWords`. From a game's second start on, the note under the step reads, for example, "Loading the
game's files: 120 MB · about 12 s left". The time is the last start's time from Play to its first picture, minus the time since
Play. It is not shown at a first start, when the last start took under 5 s, or in the last 2 s. A start that runs past one and a
half times the last one plus 5 s says "longer than last time". This changes no speed; it tells the player what to expect.

## Next, in order

### A1. A second game without restarting Silverspot

The largest gap to a mobile app. BCD starts one Wine session per run of the app: a second one stops in the Wine server's registry
setup, because the first session's permanent objects are still there ([relaunch.md](relaunch.md)). Two ways:

1. **Keep the server.** When a game ends, end its processes but keep the server, explorer and the services. The next Play starts a
   new process in the same session. The per-game settings are process-wide environment variables today (FEX, DXMT, `bcd-game.cfg`
   through `MADEIRA_CFG_GAME`; `SilverspotFastLoad.apply`, `SilverspotFastStart.applyAtStart`, `WineProcessBridge.m`). They would have
   to go into the new process's own environment block, and everything that reads `getenv` once per run (FEX's config, winemetal)
   would have to read it per process.
2. **Reset the server.** Free the server's global state at session end (`wine/server`: the object lists, the registry, the master
   socket) so a new session can start in the same process. A build-time patch script over `wine/`, never a commit in the submodule.

Way 1 also gives A2, but it is large: a count on 2026-12-12 (`grep` for `getenv("NAME")`) finds about 600 distinct names read from
the environment (FEX 59, DXMT 37, madeira-d3d12 11, the build's patches 396, the app's Wine bridge 78, Wine's unix side 31), many
of them read once and kept. Way 2 touches one program (the server) and is the one to try first. Either needs a device to prove; `env.MADEIRA_ONE_SESSION_PER_RUN = 0` already lets a tester see where the second session stops.

### A2. A warm session

With A1 way 1: start the server, wineboot and the services when Silverspot opens and JIT is on, not at Play. Play then starts only
the game's process. The timeline's `wine` stage minus its `environment` stage says how many seconds this saves on a given device.
Without A1 it cannot be done: the session's environment is the game's.

### A3. Kept code placed ahead of the game

Today a kept block is placed when the game first asks for it: a miss in the dispatcher, a lookup in the cache file's index, a copy
and its relocations. The cache file's order is the order blocks were first run. A thread at utility priority can walk the file in
that order from the start of the process and place blocks before the game asks, so the game's own thread finds them already there.
This is the first half of [speculative-translation.md](speculative-translation.md) (R3), with no translation at all, only placing.
Where: `build/fex-ircache/SilverspotIRCache.cpp`. It can be tested on the host as the cache already is
(`tests/host/check-silverspot-native-cache.py`). Gate: `tools/silverspot-bench.py --gates` on a device log; worth it only if block
placing is a visible part of the `process` and `loaded` stages.

### A4. Shared block maps

[static-map.md](static-map.md) part 3. A map holds addresses where blocks start, not code. For a 32-bit game, or code a 64-bit game
only reaches at run time, the first play session is still the translation session. A map from another player's session, keyed by
the EXE's SHA-256, lets Prepare's ahead-of-time stage translate that code before the first start. Steps: export a game's map from
its page; a public index (a release asset of this repository); download only when the player turns it on, because the request
tells GitHub which game is installed. Packed or encrypted code stays out, as now.

### A5. The Steam stage

Not measured. If the `steam` stage is long: with A1 way 1 the client stays signed in between games. A game without Steam DRM could
start without the client at all; that belongs to BCD's Dock, so ask BCD before building it here.

### A6. Pipelines rebuilt after an iOS update, with no game running

[shader-caches.md](shader-caches.md): after an iOS update the saved Metal pipelines no longer match and the next start compiles
them again. Rebuilding them from the recorded descriptors at utility priority (brief S3, step 2) needs madeira-d3d12 and DXMT to
keep pipeline lists. Until then Prepare does it by starting the game.

### A7. Loading under translation

A game's loading screens are mostly decompression and parsing, run through FEX. The native zlib, SDL2, OpenAL and FAudio DLLs
([middleware.md](middleware.md)) and the native C runtime ([crt-lane.md](crt-lane.md)) are built and behind
`experimental-speed = 1`. They move to the default after one device pass each, with the fall back they already have.

## Not worth building now

- Saving a running game's memory to resume it later: iOS gives an app no way to restore mapped JIT memory and Metal state.
- Unity Mono on native code: [unity-mono.md](unity-mono.md), no-go.
