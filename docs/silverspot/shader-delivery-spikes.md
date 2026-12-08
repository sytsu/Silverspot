<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08): roadmap S10, two shader-delivery spikes: Fossilize on the KosmicKrisp route, and an SODB importer. -->
# Shader delivery spikes (roadmap S10)

Two write-ups, no code. Each ends with a verdict and the condition that would change it.

## 1. Fossilize on the KosmicKrisp route

**Verdict: go, as a brief modelled on S6, once the Vulkan route carries real games.** Steam's own `.foz` files: no.

### The idea

[Fossilize](https://github.com/ValveSoftware/Fossilize) records every Vulkan pipeline a game creates (its SPIR-V and all of its
state) into a `.foz` database. `fossilize-replay` later creates the same pipelines, so the driver compiles and caches them without the
game. On the KosmicKrisp route (DXVK or vkd3d-proton, then `vulkan = kosmickrisp`, `docs/VULKAN.md`), Mesa keeps what it compiles in
`MESA_SHADER_CACHE_DIR` (Application Support/Silverspot/ShaderCache, `SilverspotFastLoad.swift`). A replay at Prepare would fill
that cache, and Metal's own function cache with it, before the first real start. That is S6's pipeline manifest and rebuild,
applied to the Vulkan route.

### What fits Silverspot

- **Recording without a layer.** Wine's `winevulkan` opens the driver library directly (`MADEIRA_VULKAN_LIBRARY`), with no Vulkan
  loader, so Fossilize's layer cannot be inserted. The kk-retry shim (`build/mesa-ios/kk-retry`) already sits in front of
  `libvulkan_kosmickrisp_real.dylib`. Its `vkCreateGraphicsPipelines`, `vkCreateComputePipelines` and `vkCreateShaderModule`
  wrappers can call Fossilize's `StateRecorder` (a C++ library, MIT) and append to a per-game `.foz` file.
- **Replaying in the app.** Prepare runs in the app process, which can load `libvulkan_kosmickrisp.dylib` itself and create a
  `VkDevice` on the same GPU, with the same `MESA_SHADER_CACHE_DIR`. A replay thread at Prepare's pipeline stage (stage 4, next to
  S6's rebuild) creates each recorded pipeline and destroys it. The cache keys match, because the driver build, the device and the
  SPIR-V are the same.
- **Invalidation** follows S6: a new KosmicKrisp build, an iOS update or a new GPU rebuilds from the recording; a game update
  records again as it plays.

### Why Steam's `.foz` files do not help

Steam's shader pre-caching on Linux ships Fossilize databases recorded under Proton. Their SPIR-V is what Proton's DXVK or
vkd3d-proton generated. Another DXVK version, other DXVK options or another vkd3d-proton produce different SPIR-V, so nothing would
hit. Silverspot pins its own DXVK and Steam serves those files to the Linux client. They would only help with an identically pinned
DXVK, as the roadmap says.

### What would make it a go now

- Real games on the Vulkan route. Today `vulkan = kosmickrisp` is per game, needs iOS 26 and a Metal 4 GPU, and upstream Mesa still
  calls KosmicKrisp macOS-only (Mesa's KosmicKrisp page, November 2026). Silverspot's iOS build carries the Playport and BCD
  patches.
- M1 showing a high `pso` share on those games: `tools/silverspot-bench.py --gates` gives the share per game.

### Limits

- Not built. Whether KosmicKrisp implements `VK_EXT_graphics_pipeline_library` (which would let DXVK compile shaders at load and
  link pipelines cheaply, a different fix) was not checked against Silverspot's Mesa commit.
- A replay compiles each pipeline once more on the device. It is CPU and GPU-driver work, so it runs in Prepare's background task.

## 2. An SODB importer (Advanced Shader Delivery)

**Verdict: wait.** Steam does not deliver these databases yet.

### What it is

Microsoft's Advanced Shader Delivery (Agility SDK, Direct3D 12): a game's developer collects a **state object database (SODB)**,
the game's DXIL shaders and pipeline states in a vendor-neutral form. A store compiles it for each GPU and driver into a
**precompiled shader database (PSDB)**, and the Direct3D 12 runtime loads the PSDB, so the game compiles nothing on its first
start.

### What Silverspot could use

The PSDB is AMD, NVIDIA or Intel machine code: useless here. The **SODB** is exactly the input S6 lacks: every pipeline a game
can create, without having played. An importer at Prepare would read the SODB, convert its DXIL through madeira-d3d12's shader
path and build each pipeline into Metal's cache. That is S6's rebuild without the written-down manifest, for every Direct3D 12 game
that ships an SODB.

### Why wait

- **No Steam delivery.** As of October 2026, Microsoft's partners listed the Microsoft Store and the Xbox PC app as the only
  channels; Steam and Epic are planned with no date.
- **No public file format.** Microsoft documents the API (the runtime and the collection tools), not the file layout. Reading one
  means either Microsoft's tools under Wine at Prepare, which may not be redistributable, or work on a real file.

### What to watch, and the first step

Valve's Steamworks documentation and the DirectX developer blog. When a Steam game ships an SODB (in its depots or as a separate
download), the first step is a spike on that real file: its container, whether the DXIL inside is stock DXIL that madeira-d3d12's
converter takes, and how the pipeline states map to S6's manifest records (`build/silverspot-pso/SilverspotPsoManifest.h`).

## Sources

- Fossilize: <https://github.com/ValveSoftware/Fossilize>
- Mesa's KosmicKrisp page: <https://docs.mesa3d.org/drivers/kosmickrisp.html>
- Microsoft, Advanced Shader Delivery overview: <https://learn.microsoft.com/en-us/windows/win32/direct3d12/advanced-shader-delivery>
- Microsoft, GDC 2026: Advanced Shader Delivery on Windows:
  <https://developer.microsoft.com/en-us/games/articles/2026/03/gdc-2026-advanced-shader-delivery-on-windows/>
