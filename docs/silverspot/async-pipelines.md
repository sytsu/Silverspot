<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08): roadmap S9, asynchronous pipelines. -->
# Asynchronous pipelines (roadmap S9, opt-in)

The first draw with a new Metal pipeline waits while Metal compiles it, often 35 to 50 ms on an A18, and a new area or a cutscene can
bring dozens at once. Prepare (S6, S7) moves much of that work ahead of time, but not what a game builds only when you get there.
`async-pipelines` trades a few frames of missing geometry for no wait: the draw is skipped while its pipeline compiles.

Code: `tools/patch-dxmt-async-pipelines.py` (Direct3D 10 and 11), `madeira-d3d12/src/pe/madeira_d3d12.c` (`mad_pso_async_on`,
Direct3D 12), `app/Madeira/SilverspotAsyncPipelines.swift` (the switch). Check: `tests/host/check-silverspot-async-pipelines.py`.
Log tag: `[async-pipelines]`.

## The switch

Best in a game's own settings (Game config), or in `bcd.cfg` for every game:

| Value | What happens |
| --- | --- |
| *(unset)* or `0` | Off: the frame waits for a new pipeline, as before. The default, always. |
| `1` | On, with a 100 ms budget per pipeline. |
| `2` to `1000` | On, with that budget in ms (Direct3D 10 and 11). |

Only the player turns it on. The stutter advice (R1) mentions it in its "mostly shaders" note, after Prepare.

## Direct3D 10 and 11 (DXMT)

DXMT already compiles pipelines on its thread pool; what waits is the encode thread, in `GetPipeline` ("may block"), when it
reaches the pipeline. The patch changes the ordinary graphics pipeline's `GetPipeline`: while the pipeline is still compiling and
younger than the budget, it hands back no pipeline at once, and the failed-pipeline guard (`enc.ordinary_pso_failed`,
`tools/patch-dxmt-d11-graphics-pso-failed.py`) drops every ordinary draw until the next pipeline is set. A new render encoder sets
the pipeline again, so the next frame tries again. After the budget, the encode thread waits as before, so a pipeline that takes very
long still shows up. The guard's file is left as it is (both patches stay idempotent), so its `[graphics-pso-skip]` line counts these
skips too.

Only ordinary graphics pipelines change. Tessellation, geometry and compute pipelines still wait: skipping a compute dispatch can
leave data that later frames read, which is a worse failure than a missing object.

A 64-bit game's patched Direct3D 11 is `d3d11-src.dll`, so the app also sets `MADEIRA_D3D11_SRC = 1` for the session when nothing
else set it. 32-bit games' DXMT carries the patch directly.

## Direct3D 12

madeira-d3d12 already has this as `pso-async` (upstream Madeira #516): two background builders, and the draws are skipped until the
pipeline is ready. `async-pipelines = 1` turns it on too. There is no budget there: a pipeline's draws are skipped until it is built.

## Device steps

1. Pick a game that stutters when entering new areas (the advice row says "mostly shaders", or `tools/silverspot-bench.py` shows a high
   `pso` count).
2. Prepare it, play a 2-minute route twice, and export the log.
3. Add `async-pipelines = 1` to its settings, clear its shader caches, and play the same route twice.
4. Compare with `tools/silverspot-bench.py`: slow frames a minute and the `pso` column should fall. Count the `[async-pipelines]` lines.
   Watch for objects that stay missing (they should not: the budget makes the frame wait after 100 ms).

## Honest limits

- **Not tried on a device**, and not compiled into a DLL yet on this branch's checks (the IPA build compiles it). The host check
  compiles the patched `GetPipeline` against stand-ins and runs its cases.
- **Visible glitches by design:** an object, a shadow or an effect can be missing for up to the budget. A pipeline used to draw into
  a texture that later frames read (a reflection, a shadow map) can leave that texture stale for a frame.
- **Measured time is not saved:** each skipped frame is shorter, but the pipeline still compiles on the GPU driver's threads, which
  share the CPU with the game.
- **Direct3D 9 is not covered** (DXMT's Direct3D 9 path has its own pipeline code), and neither are the Vulkan routes.
