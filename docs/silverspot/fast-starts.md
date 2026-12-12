<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-10) -->
# Faster starts for every game, on by default

**Not tried on a device.** Built in CI and checked on the host (`tests/host/check-silverspot-fast-starts.py`,
`check-silverspot-native-cache.py`). The roadmap's rule was "off until one device pass". The owner asked for the caches to be on for
every game without that wait, so two checks that run on the player's own device stand in for the pass.

## What is on now

`fast-starts` in bcd.cfg (Settings › Storage › Faster starts › **Faster starts for every game**). No line means on; `fast-starts = 0`
is off.

| Part | Its own switch (wins) | Doc |
| --- | --- | --- |
| Kept ARM64 code, checking itself | `env.SILVERSPOT_FEX_NATIVECACHE` (`auto` by default) | [native-cache.md](native-cache.md) |
| Translating ahead of time at Prepare (64-bit games) | `silverspot-aot` | [aot.md](aot.md) |
| Recorded code maps for that stage | `env.SILVERSPOT_FEX_CODEMAP` | [code-maps.md](code-maps.md) |
| The cache file kept across app updates | `env.SILVERSPOT_FEX_IRCACHE_SOURCE` | [cache-identity.md](cache-identity.md) |
| The cache's size limit (30 days, 2 GB) | `translation-cache-age` | [cache-identity.md](cache-identity.md) |
| DXMT's shader cache for 64-bit games | Settings switch, `env.SILVERSPOT_DXMT_CACHE_64` | [shader-caches.md](shader-caches.md) |
| Direct3D 12 pipeline archives and their manifest | Settings switch, `pso-archive`, `pso-manifest` | [pipeline-manifest.md](pipeline-manifest.md) |
| The shader scavenger at Prepare | `shader-scavenge` | [shader-scavenger.md](shader-scavenger.md) |
| Startup files read ahead, also before the tap (2026-12-12) | `readahead` | [next-speed.md](next-speed.md) |

The lanes that swap parts of a game for native ones (C runtime, middleware, Godot, .NET, a game's ARM64 build) and display-paced
frame caps stay behind `experimental-speed = 1`. That switch also turns on everything above when `fast-starts = 0`.

## One translation session

- **A 64-bit game, prepared.** Prepare's ahead-of-time stage translates the code it finds in the game's files and keeps the ARM64
  code. The game's first start translates its first 256 blocks again and compares them with the kept copies (under a second of
  work). They match: every block after that is placed from the cache, in the same start.
- **Any other game** (32-bit, or one whose code is packed on disk). Its first session is the translation session: what it runs is
  kept. The second start compares 256 blocks and places the rest.

Code that is packed or encrypted on disk (Steam's DRM wrapper, UPX, most protectors) is not translated ahead of time: the file does
not hold what runs. `SilverspotStaticMap` tells by the bytes (over 7.2 bits of entropy a byte in the executable sections; x86 code
has about 6) and leaves the module for the game's own run. When such code was translated from the file anyway (an older cache), the
block that really runs takes the record's place instead of being refused at every start.

## Check 1: kept code compares itself (`SILVERSPOT_FEX_NATIVECACHE=auto`)

In `build/fex-ircache/SilverspotIRCache.cpp`. Per game (`SILVERSPOT_FEX_NATIVECACHE_GAME`, a hash of the game's path) and per
cache file, two small files beside the cache file:

- `<file>-<game>.ssnt`: how many blocks came out the same when translated a second time.
- `<file>-<game>.ssnd`: a block came out different. Its existence is the answer, so no later writer undoes it.

Below 256 the same: blocks are kept and compared, never placed (as `verify`). At 256: kept code is placed from then on, in the same
process. After that one kept block in 32 is still translated and compared. One difference: the tier is off for that game at once
and at every later start, and the game page shows **Check kept code again**, which removes both files.

A block whose guest code changed is not a difference: the new block takes the record's place.

Limits:

- The compare is byte for byte, after relocation for storage. A translation that depends on what ran before (not only on the
  guest code and the settings) shows as a difference and turns the tier off for that game. That is safe and costs the speed-up.
- Blocks placed before a difference was found stay in that process. Check 2 covers a crash from them.
- 256 blocks at the start of a game are mostly start-up code. The 1-in-32 compare is what watches the rest.

## Check 2: a start that goes wrong falls back (`SilverspotFastStart.swift`)

A start with the parts above that crashes, or ends by itself before its first frame, marks the game. Its next starts are plain: no
kept ARM64 code, and the cache switches nobody set by hand are off. The game page shows **Try faster starts again**. A plain start
that goes wrong the same way clears the mark: the caches were not the cause. Prepare's ahead-of-time stage never counts (no game
runs in it). A line or switch the player set always wins and never falls back.

Limit: the first step of the translation cache (kept IR, on since 2026-12-01) stays on in a plain start.

## Several processes of one game

The game's processes append to one cache file. Before a process appends, it now indexes what the others wrote since and writes
after it, so they no longer write over each other and can use each other's blocks. Two appends at the same instant can still tear a
record; the checksum drops it, as before.

## Device steps

1. Fresh install. Prepare a 64-bit game (its page › Faster starts › Prepare). Silverspot closes and opens once for the
   ahead-of-time stage.
2. Start the game. In the log: `[nativecache] silverspot-nativecache-v1 auto, checking`, then
   `[nativecache] auto: 256 blocks came out the same ...: kept ARM64 code is used from here on`, then `blocks placed from earlier runs`.
3. Start it again: `auto, on (checked on this device)`.
4. Send the `[nativecache]`, `[fast-start]` and `[launch-timeline]` lines of the three starts, and whether the game played right.

A line `auto: a block came out different` is the result that matters most: send the `[nativecache] verify: block ... differs` lines
with it.
