<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-04): brief S4 spike plan. -->
# Metal 4 unspecialized pipelines (brief S4, spike)

## The question

How many of a game's render pipelines share their vertex and fragment functions and differ only in output state (colour
formats, blend, write masks, sample count)? Metal 4 can compile such a pipeline once with unspecialized outputs and specialize
it cheaply, and colour-attachment mapping lets one pipeline serve passes with different outputs.

## How to count (one Direct3D 11 game on DXMT, one Direct3D 12 game on madeira-d3d12)

- `tools/patch-winemetal-pipeline-count.py` already wraps every `MTLDevice new*PipelineState*` call and exports
  `silverspot_pipeline_stats` (count and seconds); `[launch-timeline]` prints them per start.
- The spike adds, behind an environment switch, a key per render pipeline: (vertex function, fragment function) and the
  full descriptor's hash. At the session's end it logs `pipelines=`, `shader-pairs=` and the share of pipelines whose pair was
  already seen with other output state. No other behaviour changes.

## Go / no-go

- Go when at least 30% of a game's pipelines repeat a shader pair with other output state, and those compiles take at least
  20% of L1's pipeline seconds; then a Metal 4 path in DXMT and madeira-d3d12 is worth a build-time patch.
- No-go below that: S1's archive and S3's re-warm already remove repeat compiles.

## Status

Not measured: it needs a device and the two test games. Nothing built yet, as the brief asks.
