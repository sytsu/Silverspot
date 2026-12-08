<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# Measuring a start and a session (roadmap M1)

Not tried on a device. Everything below is built and checked on the host (`tests/host/check-silverspot-m1.py`); the numbers come
from the first device runs.

## What is measured

One shared page of counters (`build/silverspot-stats/silverspot_stats.h`) lives in the app (`app/Madeira/SilverspotStats.c`). Its
address goes into the environment as `SILVERSPOT_STATS` before Wine starts (`SilverspotFastLoad.apply`). FEX and winemetal run in the
same process, find the page through that variable and add to it with relaxed atomics. Without the variable every hook is one load
and a branch. Times are the CPU's counter (CNTVCT_EL0, 24 MHz on Apple chips).

| Counter | Where it is added | Line |
| --- | --- | --- |
| Translation: frontend, IR passes, backend | FEX `Core.cpp` (`tools/patch-fex-ios-stats.py`) | `jit-ms`, `jit-frontend-ms`, `jit-passes-ms`, `jit-backend-ms` |
| Blocks from the IR cache / translated anew | FEX `Core.cpp` (the IR cache's hit, then a new compile) | `blocks-ir-hit`, `blocks-new` |
| Blocks from the native cache | nothing yet: 0 until C3 | `blocks-native-hit` |
| Code buffer high-water mark | FEX `JIT.cpp` | `jit-region-bytes` |
| DXMT shader conversion | winemetal's shader-cache calls: a thread's read, then its write | `dxmt-convert-ms` |
| Metal pipelines compiled | winemetal's pipeline entries (as before, 2026-12-04) | `pso-runtime-compiled` |
| Pipelines from an archive | the existing archive count (`archive-found`) | `pso-prewarmed` |
| A damaged cache entry | the IR cache's scan and lookup | `[cache-miss-corrupt] ir checksum ×N` |
| Audio callbacks that found a stream short | `audio_null_ios.c` | `audio-underruns` |

Each translated block, compiled pipeline and converted shader is also an event (start, end, kind) in a 4096-slot ring on the page.

## The lines

- `[launch-timeline]` (at "loaded", as before) now ends with the counters above, for this start only.
- `[stutter] game= frames= jit= pso= other= pso-after-loaded= audio-underruns= session-s=` when the game closes. From "loaded" on,
  once a second, every frame longer than twice the median of the last 120 frames is slow; it is blamed on translation or on
  shaders and pipelines by whichever overlapped it longer in the ring, else "other". Gaps over 2 s (paused) are not frames.
- `[cache-miss-corrupt] <tier> <reason> ×N game=` once per kind of damage per session, never per entry.

The start's record in `Timelines/<game>.json` gets the same numbers.

## Comparing

    tools/silverspot-bench.py bcd-log.txt            first start against each later one, per game
    tools/silverspot-bench.py off.txt on.txt         last start per game, switch off against on
    tools/silverspot-bench.py bcd-log.txt --game 367520

Prints Markdown tables (values and the change in percent).

## Limits

- The native-code tier (`blocks-native-hit`, `[cache-miss-corrupt] native`) stays 0 until C3. The shader and pipeline tiers
  get their damage counts when S6/S7 give those caches their own formats.
- DXMT conversion happens in d3d11.dll's airconv on the Windows side (upstream's committed binary), so it is timed from the
  outside: from a thread's last shader-cache read to its write. A conversion whose result is not written to the cache is not seen;
  time between the miss and the conversion is counted in.
- A frame is blamed only on what was recorded: madeira-d3d12's pipelines and Mesa's shaders are not in the ring yet ("other").
- The host check measures 19 ns of counting per translated block on an x86 build machine; not measured on a device.
- Both FEX builds (ARM64EC and WoW64) get the same hooks.
