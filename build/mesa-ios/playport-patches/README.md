# Experimental Playport KosmicKrisp profile

These are the Playport authors' Mesa patches 0001 through 0019 from
playportdev/playport@412de5f8c0bdd26d84e0127eb5776ba992e3b152.
The accidental `kk_shader.c.bak` diff in 0006 is omitted. Other patch contents
and authorship are preserved. See Playport's docs/LICENSING.md for its Mesa terms.

The required upstream Mesa commit is b39d173ca9369c19fda2635be6655d308067e52d
(26.3.0-devel). These patches do not apply unchanged to Madeira's Mesa 26.2.4.
`build/mesa-ios/build-playport-kosmickrisp.sh` selects this source and series.
The existing `build-kosmickrisp.sh` route still builds the release source by default.

The profile adds geometry shaders, line/point fill, transform feedback, texel-buffer
alignment, shader-key fixes, driver caches, texture-compression changes and the
iOS presentation fixes those depend on. It does not replace Madeira's native
Direct3D 12 path, import BCD code, or change the default rendering choice.

Validation must distinguish patch application and host compilation from iPhone GPU
execution. Before promoting this profile, run geometry/transform-feedback draws,
both cold and warm shader-cache launches, and background/resume on a supported device.

## The series as BCD builds it (Silverspot: this README was not in BCD's public source; written from the patches)

This README came from Madeira's branch `playport/kosmickrisp` (commit 07471e3, intraducine). BCD's series goes further:
0001 to 0019 as above; 0020 to 0031 from the Playport authors at playportdev/playport@06e83ca5 (round 669, renumbered to
follow on); and BCD's own 0032 to 0036. `build/mesa-ios/build-kosmickrisp-bcd.sh` applies all 36 in order to Mesa at
b39d173c. Each of BCD's patches is off unless its key is set, so without the key the driver does exactly what it did:

- `0032-kk-in-process-opaque-fd-memory-and-semaphores.patch`: `MADEIRA_KK_OPAQUE_FD=1`, opaque fd memory and semaphores
  inside this process (X-Plane 12's Vulkan and OpenGL sharing through Wine and Zink).
- `0033-kk-snorm-color-attachments-report-blending.patch`: `MADEIRA_KK_SNORM_BLEND=1`, SNORM colour attachments report
  blending (KosmicKrisp blends them in the fragment shader already).
- `0034-kk-log-the-msl-source-metal-refused.patch`: when Metal refuses a library, the first sources are logged with line
  numbers (`[kk-msl-fail]`); only on a failure.
- `0035-kk-drop-stores-to-multisampled-storage-images.patch`: `MADEIRA_KK_MS_STORE_DROP=1`, a multisampled storage image is
  bound read-only and stores to it are left out (Metal has no writable multisampled texture).
- `0036-wsi-metal-apple-frame-interpolation-MADEIRA_VT_INTERP.patch`: `MADEIRA_VT_INTERP=1` or `3`, Apple's frame
  interpolation and Lossless Scaling for a Vulkan swapchain's presents; the game draws into three stand-in textures of the
  module's own and a worker presents the pictures.

| Patch | By | What it does |
|---|---|---|
| `0001-wsi-metal-no-displaySyncEnabled-on-iOS.patch` | Playport authors | wsi/metal: no displaySyncEnabled on iOS |
| `0002-vulkan-link-CoreGraphics-for-the-Metal-WSI.patch` | Playport authors | vulkan: link CoreGraphics for the Metal WSI |
| `0003-kk-use-the-vm_-calls-on-iOS-for-placed-maps.patch` | Playport authors | kk: use the vm_* calls on iOS for placed maps |
| `0004-util-available-memory-on-iOS-is-the-process-s-limit.patch` | Playport authors | util: available memory on iOS is the process's limit |
| `0005-kk-geometry-shaders-and-fillModeNonSolid.patch` | Playport authors | kk: geometry shaders and fillModeNonSolid |
| `0006-kk-transform-feedback.patch` | Playport authors | kk: transform feedback |
| `0007-kk-texel-buffer-views-at-any-texel.patch` | Playport authors | kk: texel buffer views at any texel |
| `0008-kk-export-vkGetInstanceProcAddr-and-vkGetDeviceProcA.patch` | Playport authors | kk: export vkGetInstanceProcAddr and vkGetDeviceProcAddr |
| `0009-wsi-metal-make-the-layer-s-drawables-resident-on-iOS.patch` | Playport authors | wsi/metal: make the layer's drawables resident on iOS too |
| `0010-wsi-metal-kk-a-present-wait-no-longer-hangs-on-a-mis.patch` | Playport authors | wsi/metal, kk: a present wait no longer hangs on a missed presented handler; trace presents |
| `0011-wsi-metal-on-iOS-a-swap-chain-the-layer-scales-is-no.patch` | Playport authors | wsi/metal: on iOS a swap chain the layer scales is not suboptimal |
| `0012-wsi-metal-an-opaque-swap-chain-s-layer-is-opaque-on-.patch` | Playport authors | wsi/metal: an opaque swap chain's layer is opaque on iOS |
| `0013-kk-split-a-large-timestamp-query-pool-over-several-c.patch` | Playport authors | kk: split a large timestamp query pool over several counter heaps |
| `0014-kk-key-cached-shaders-on-all-the-pipeline-state-they.patch` | Playport authors | kk: key cached shaders on all the pipeline state they read |
| `0015-kk-a-device-pipeline-cache-and-the-Mesa-disk-cache.patch` | Playport authors | kk: a device pipeline cache and the Mesa disk cache |
| `0016-kk-MESA_KK_DEBUG-compile-counts-shader-sources-and-s.patch` | Playport authors | kk: MESA_KK_DEBUG=compile counts shader sources and slow Metal builds |
| `0017-kk-MESA_KK_GPU_CAPTURE_FRAME-N-captures-one-frame.patch` | Playport authors | kk: MESA_KK_GPU_CAPTURE_FRAME=N captures one frame |
| `0018-kk-no-present-wait-on-iOS.patch` | Playport authors | kk: no present wait on iOS |
| `0019-kk-texture-usage-that-keeps-lossless-compression-on-render.patch` | Playport authors | kk: texture usage that keeps lossless compression on render targets |
| `0020-kk-enumerate-no-instance-layers.patch` | Playport authors | kk: enumerate no instance layers |
| `0021-kk-custom-border-colours-for-Zink.patch` | Playport authors | kk: custom border colours for Zink |
| `0022-kk-drop-sampling-of-an-undefined-image-before-descri.patch` | Playport authors | kk: drop sampling of an undefined image before descriptor lowering |
| `0023-kk-accept-pipeline-statistics-query-pools-with-every.patch` | Playport authors | kk: accept pipeline-statistics query pools, with every counter 0 |
| `0024-kk-build-a-pipeline-with-too-many-samples-at-the-hig.patch` | Playport authors | kk: build a pipeline with too many samples at the highest supported count |
| `0025-kk-drop-storage-image-access-to-an-undefined-image-b.patch` | Playport authors | kk: drop storage image access to an undefined image before descriptor lowering |
| `0026-kk-translate-fcanonicalize-and-name-an-untranslated-.patch` | Playport authors | kk: translate fcanonicalize, and name an untranslated ALU op in the MSL |
| `0027-kk-a-timestamp-resolve-updates-a-fence-the-next-comp.patch` | Playport authors | kk: a timestamp resolve updates a fence the next compute encoder waits for |
| `0028-kk-refuse-a-texel-buffer-view-in-a-format-with-no-te.patch` | Playport authors | kk: refuse a texel buffer view in a format with no texel buffer entry |
| `0029-kk-a-draw-the-geometry-heap-has-no-room-for-draws-no.patch` | Playport authors | kk: a draw the geometry heap has no room for draws nothing |
| `0030-kk-keep-workaround-6-outside-fragment-shaders-on-iOS.patch` | Playport authors | kk: keep workaround 6 outside fragment shaders on iOS 27 |
| `0031-kk-four-small-correctness-fixes-dispatch-counts-an-a.patch` | Playport authors | kk: four small correctness fixes: dispatch counts, an attribute without data, occlusion across a split, the commit log line |
| `0032-kk-in-process-opaque-fd-memory-and-semaphores.patch` | BCD | kk: in-process opaque fd memory and semaphores (MADEIRA_KK_OPAQUE_FD=1) |
| `0033-kk-snorm-color-attachments-report-blending.patch` | BCD | kk: SNORM color attachments report blending (MADEIRA_KK_SNORM_BLEND=1) |
| `0034-kk-log-the-msl-source-metal-refused.patch` | BCD | kk: log the MSL source Metal refused ([kk-msl-fail]) |
| `0035-kk-drop-stores-to-multisampled-storage-images.patch` | BCD | kk: drop stores to multisampled storage images (MADEIRA_KK_MS_STORE_DROP=1) |
| `0036-wsi-metal-apple-frame-interpolation-MADEIRA_VT_INTERP.patch` | BCD | wsi/metal: Apple frame interpolation and Lossless Scaling for a swapchain's presents |
