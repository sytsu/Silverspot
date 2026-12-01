# KosmicKrisp as Silverspot builds it

Mesa at b39d173ca9369c19fda2635be6655d308067e52d (the commit `build/mesa-ios/fetch-playport.py` fetches) with:

- `0001` to `0159` (125 patches): the Playport authors' whole Mesa series, `patches/mesa` of playportdev/playport (main, taken
  2026-12-01), unchanged and in its own order. MIT, as Mesa (Playport's docs/LICENSING.md: "Playport's patches keep that
  licence"). Among them: the device pipeline cache and the disk cache, compressed MSL and NIR for built shaders, the CPU-cost
  batch (`MESA_KK_BATCH2`), graphics pipeline libraries (`MESA_KK_EXPERIMENTAL=gpl`), MSL 4.0 on iOS 27, the depth-stencil
  states kept for dynamic state, `VK_EXT_dynamic_rendering_unused_attachments`, and the fixes and logs Playport made on
  the devices it tests.
- `9032` to `9036`: BCD's own patches `0032` to `0036` (`build/mesa-ios/playport-patches/`), rebased onto that series: the
  in-process opaque fd memory and semaphores, SNORM blending, the refused-MSL log, the multisampled storage stores, and Apple
  frame interpolation. Each is still off unless its key is set.

`build/mesa-ios/build-kosmickrisp-bcd.sh` builds this series; `SILVERSPOT_KK_SERIES=bcd` builds BCD's own
(`playport-patches/`) instead. Series hash 6940819028a0a391 (the first 16 hex digits of the SHA-256 of the patches in name order);
`tests/host/check-silverspot-kk.py` checks it.
