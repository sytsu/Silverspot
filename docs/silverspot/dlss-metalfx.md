<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-04): brief G1, DLSS Super Resolution on MetalFX. -->
# DLSS on MetalFX (brief G1)

Status: built, **not tried on a device**. Off unless a game's own file (or bcd.cfg) says `dlss-metalfx = 1`.

## How a game reaches MetalFX

1. `SilverspotDLSS.swift` (at the start, before Wine) checks MetalFX's temporal scaler on this GPU and `_nvngx.dll` in the build, then
   turns on Report an NVIDIA GPU for the session (`DXMT_ENABLE_NVEXT`, the two display switches, DXGI device id 2544 unless a GPU card
   is chosen) and exports `SILVERSPOT_DLSS_MAX_SCALE` (`MTLFXTemporalScalerDescriptor.supportedInputContentMaxScale`).
2. DXMT's `dxgi.dll` registers `HKLM\SOFTWARE\NVIDIA Corporation\Global\NGXCore\FullPath = C:\Windows\System32` when the switch is
   on (`dxmt/src/dxgi/dxgi.cpp`). The game's NGX library loads `_nvngx.dll` from there; Wine serves it from its builtin DLLs.
3. `_nvngx.dll` (`tools/build-dxmt-nvngx.sh`):
   - Direct3D 11: DXMT's own `dxmt/src/nvngx/nvngx.cpp` → `IMTLD3D11ContextExt1::TemporalUpscale` → `MTLFXTemporalScaler`. Patched in a
     copy (`tools/patch-dxmt-nvngx.py`): the quality modes' render scale is clamped to the device's limit, a `[dlss]` line per quality,
     and `GetScratchBufferSize` answers 0 instead of aborting.
   - Direct3D 12: `build/silverspot-nvngx/nvngx_d3d12.cpp` (Init, capability and parameter calls, CreateFeature, EvaluateFeature,
     ReleaseFeature). EvaluateFeature hands color, output, depth, motion vectors, exposure, jitter, motion-vector scale, pre-exposure,
     reset and the depth/exposure flags to `MadeiraD3D12TemporalScale` in madeira-d3d12's `d3d12.dll`.
4. madeira-d3d12 records one `MC_TSCALE` command (`silverspot_ngx_export.inc`); the replay (`silverspot_ngx_exec.inc`) ends the open
   encoder, applies pending clears and encodes `MTLFXTemporalScaler` on the list's command buffer with the device fence, as the present
   path's spatial scaler does. Scalers are made once per size/format set (synchronous initialisation) and kept (8 at most).

## Limits now

- Direct3D 12 motion vectors must be at render size (DLSS's `MVLowRes` flag) in RG16Float, RG32Float or RGBA16Float. Display-size
  vectors make CreateFeature answer "not supported" (the game keeps its other upscalers); DXMT's Direct3D 11 path converts them.
- A crash with DLSS on writes `dlss-metalfx = 0` into the game's own file (`SilverspotDLSS.sessionEnded`).
- No MetalFX temporal scaler: `metalfx-upscale = fit` as Silverspot's default (Direct3D 12's spatial path) instead.
- Frame Generation (`MTLFXFrameInterpolator`) is the brief's separate step 5, not started.

## To try on a device

Warframe or Deadlock (Direct3D 11, named in DXMT's notes) and one Direct3D 12 DLSS game: `dlss-metalfx = 1` in the game's file, DLSS
Quality in its options. The log should show `[dlss] on`, `[dlss] optimal settings`, and for Direct3D 12 `[dlss] MetalFX temporal
scaler ... made` and `[dlss] first MetalFX temporal upscale`. Done when both run faster than native resolution with no ghosting on a
still scene.
