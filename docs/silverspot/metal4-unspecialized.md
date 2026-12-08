<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-04): brief S4 spike plan. Silverspot (2026-12-08): the count is built (roadmap S4); S8 waits for it. -->
# Metal 4 unspecialized pipelines (roadmap S4, then S8)

**State:** the S4 count is built but has not run on a device. It is on by default and only reads files. S8 is not built: it waits
for the count.

## The question

How many of a game's render pipelines share their vertex and fragment functions and differ only in output state? Metal 4 can
compile such a pipeline once with the output state left open (`MTLPixelFormatUnspecialized`, an unspecialized write mask and
blend state) and then specialize it cheaply with `MTL4Compiler newRenderPipelineStateBySpecializationWithDescriptor:pipeline:error:`.
Depth and stencil formats are not part of a Metal 4 render pipeline at all. If many pipelines repeat a shader pair, S8 turns most
pipeline compiles into specializations.

## What S4 counts

The count runs after Prepare rebuilds a game's pipeline manifest (S6, `docs/silverspot/pipeline-manifest.md`). For each of the
game's manifests, `silverspot_pso_count_pairs` (in winemetal, `tools/patch-winemetal-pso-manifest.py`) reads `manifest.ssm` and
calls `ssm_pairs_count` (`build/silverspot-pso/SilverspotPsoManifest.h`).

- **Render pipelines:** every recorded render pipeline, each once (the manifest never writes the same record twice). Compute
  records are counted apart and left out.
- **Shader pairs:** distinct (vertex function, fragment function) pairs. A function is its metallib, its name and its constants,
  so the same shader with other function constants is another function.
- **To compile with the output state left open:** distinct pipelines once these `WMTRenderPipelineInfo` fields are ignored:
  - the colour attachments: formats, write masks and blending;
  - the depth and stencil formats;
  - function handles, archive fields and padding.

  Everything else stays part of the pipeline: the sample count, alpha to coverage, rasterization on or off, the topology class,
  the immutable buffer masks, the tessellation fields, and the vertex descriptor (it is fetch code).
- **The share:** (render pipelines − to compile) ÷ render pipelines. That is how much S8 would turn from compiles into
  specializations.

The host check fails when `WMTRenderPipelineInfo` gains a field that is neither kept nor named as left open, so a new DXMT field
has to be decided.

### Log lines

- `[pso-pairs] <folder>: N render pipelines over P shader pairs; C to compile with the output state left open, the other K (X %) only specialized (S8 is worth building at 30 %); …`
- `[prepare] <game>: shared shaders (roadmap S4): … S8 go (at least 30 %)`, or `S8 no-go (under 30 %)`, or "too few render
  pipelines to judge" under 200 pipelines. Several manifests of one game are added up.

### Switch

| Key | Values |
| --- | --- |
| `pso-pairs` | empty (the default): count after each rebuild. `0`: don't count. It only runs when `pso-manifest` is on and a manifest exists. |

## Go / no-go (roadmap S8's gate)

- **Go** when at least 30 % of a game's render pipelines are only specialized, over at least 200 render pipelines, in both test
  games.
- **No-go** below that: S1's archive and S6's rebuild already remove repeat compiles, and S8 would add a Metal 4-only path for
  little gain.
- The brief also asked that those compiles take at least 20 % of the pipeline seconds. The manifest records no time, so that part
  comes from the launch timeline's `pipeline-s` (L1) on the same start. Read both.

## Device steps (for Liz)

1. Set `pso-manifest = 1` (S6's steps 1–3): play a Direct3D 12 game for about 10 minutes, close it, and tap Prepare.
2. In the log, after `[pso-manifest] rebuilt …`, read the `[pso-pairs]` line and `[prepare] … shared shaders (roadmap S4)`.
3. Do this for GTA V Enhanced or RDR2, and for a second Direct3D 12 game from another engine.
4. Write both shares and the `pipeline-s` of a cold start into the device test protocol. S8 starts only on a go.

## S8, as it would be built (not built)

1. **Where:** winemetal's render builders (the same three that S6 hooks). On iOS 26 and later with a Metal 4 device, a render
   pipeline whose shader pair already has an unspecialized pipeline is made with
   `newRenderPipelineStateBySpecializationWithDescriptor:` from it. The first pipeline of a pair is compiled once with its output
   state left open, then specialized.
2. **Prepare:** S6's rebuild compiles one unspecialized pipeline per (pair, kept state) from the manifest, so the game's first
   frames only specialize. S7's converted shaders give the pairs before a game was ever played, but not the kept state. That is
   the "without having played" part, and it is limited by what S7 can find.
3. **Unknowns to settle first, on a device:**
   - whether a pipeline from `MTL4Compiler` can be used with DXMT's existing (non-Metal 4) render encoders;
   - what a specialization costs next to a cached archive lookup;
   - whether unspecialized pipelines can be stored in an `MTL4Archive` that iOS 26 reads back.
4. A build-time patch with its own switch, off by default until a device pass, like every speed change.

## Honest limits

- **Direct3D 12 only.** The count reads S6's manifests, and only madeira-d3d12 records them. DXMT's Direct3D 9–11 pipelines go
  through the same builders but aren't written down (S6's own limit). A Direct3D 11 count needs the archive's lookup for Direct3D 11
  first.
- **Only what was played is counted.** A manifest holds the pipelines created while it recorded, so a short session can read low
  or high. That is why the gate asks for 200 pipelines and two games.
- **The "left open" list follows Apple's documentation and forum answers, not a device.** If iOS 26 can't leave a field open that
  the count treats as open, the real saving is smaller. Checking that is S8's first step.
- **Padding is ignored, so the count never sees a difference that isn't one.** Explicit and implicit padding is masked out.
- **Several manifests of one game are added up**, so a pair seen in two folders counts twice (normally a game has one folder).
- **Not run on a device or under Metal here.** The count's C is compiled and run on this host against the real `winemetal.h` and a
  manifest of real `WMTRenderPipelineInfo` records, under ASan and UBSan. macOS CI compiles the patched `winemetal_unix.c` for iOS
  (S6's check). The Swift is compiled by the preview workflow's typecheck.
