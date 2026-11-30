# Vulkan for Windows games

*Silverspot: BCD keeps this document in its own repository but does not publish it. This copy was written for Silverspot from BCD's
build scripts, patches and checks (the headings the checks name are BCD's own, some of them in Turkish).*

A Windows game that draws with Vulkan gets Vulkan only when its own file asks for it, with one line:

| Line in the game's file | Library | Built by |
|---|---|---|
| `vulkan = moltenvk` | `gl/libMoltenVK.dylib`, MoltenVK v1.4.2 unmodified (Vulkan on Metal) | `build/moltenvk-ios/build.sh` |
| `vulkan = moltenvk-patched` | `gl/libMoltenVK_patched.dylib`, MoltenVK v1.4.2 with later fixes | `build/moltenvk-ios/build-patched.sh` |
| `vulkan = kosmickrisp` | `gl/libvulkan_kosmickrisp.dylib`, Mesa's KosmicKrisp (Vulkan 1.4 on Metal 4; iOS 26 and a Metal 4 GPU) | `build/mesa-ios/build-kosmickrisp-bcd.sh` |

Without the line the game finds no Vulkan and uses its Direct3D path. The Windows side is Wine's `winevulkan.dll` and
`vulkan-1.dll`, kept in the bundle's `vulkan` folder rather than the DLL farms (`tools/build-vulkan-dlls.sh`,
`app/Madeira/vulkan/README.md`), so a program that probes for `vulkan-1.dll` without the line finds what it found before.
`WineProcessBridge.m` names the library a game asked for (`MADEIRA_VULKAN_LIBRARY`).

## Yamalı MoltenVK (build 669): `vulkan = moltenvk-patched` (patched MoltenVK)

A second, opt-in MoltenVK: v1.4.2 plus MoltenVK commits made after it, open MoltenVK pull requests, the fixes of
github.com/nivogli/MoltenVK and a few local fixes (`build/moltenvk-ios/patches/0001-moltenvk-enshrouded.patch`), with
SPIRV-Cross at the commit that patch names and `instance_relative_patch_id` for tessellation's `gl_PrimitiveID`. Only a game
whose file says `vulkan = moltenvk-patched` loads it, and then Zink loads the same library, so one MoltenVK runs in the
process. The plain `libMoltenVK.dylib` stays the library of `vulkan = moltenvk` and of Zink. A failure of the script leaves the
second library out of the build; a game that asks for it then keeps Vulkan off and the log says so. Checked by
`tests/host/check-moltenvk-patched.py`.

## KosmicKrisp: `vulkan = kosmickrisp`

Mesa at commit b39d173c (26.3.0-devel) with the Playport authors' patches and BCD's own
(`build/mesa-ios/playport-patches/README.md`): geometry shaders, transform feedback, the driver's shader cache and the iOS
presentation fixes. A small shim (`build/mesa-ios/kk-retry`) sits in front of the real library. Checked by
`tests/host/check-kosmickrisp.py` and the `check-kk-*.py` checks.

### Lossless Scaling for Vulkan games

Lossless Scaling frame generation lived in DXMT's present, so a Vulkan game never got it. Patch 0036 adds
`src/vulkan/wsi/wsi_common_metal_lsfg.m` to Mesa's Metal WSI: with the game's switch on, the swapchain's presents go through
the same passes (it follows Porthole's GPL code, so the library as built is GPL-3.0-or-later). Checked by
`tests/host/check-kk-lsfg.py`.

### Apple frame interpolation

Patch 0036 (`0036-wsi-metal-apple-frame-interpolation-MADEIRA_VT_INTERP.patch`) also brings Apple frame interpolation
(VideoToolbox's low-latency frame interpolation, iOS 26) to a Vulkan swapchain: with `MADEIRA_VT_INTERP=1` or `3` (the app
exports it for a game whose own line `vt-interpolation` asks) the game draws into stand-in textures of the module's own and a
worker presents one or three made pictures between two of the game's frames. Without the key nothing changes. Checked by
`tests/host/check-kk-vt-interp.py`.

## 32-bit programlar (32-bit programs)

Since build 660 a 32-bit program gets Vulkan too: Wine's two modules are built for i386 into `app/Madeira/vulkan/i386-windows`.
A 32-bit program on iOS lives in a guest window (its address `a` is host address B + a, docs/WOW64.md), and Wine's generated
WoW64 thunks for Vulkan turned 32-bit pointers into host pointers as if the two were the same number.
`tools/patch-wine-vulkan-wow64.py`, run on the wine tree at build time, makes the generator (`make_vulkan`) and the generated
thunks convert addresses with `ios_wow_host_ptr` / `ios_wow_guest_ptr32` and keep numbers (handles, callbacks) as they are.
Memory a 32-bit program maps must land inside its window: the Vulkan library has to offer `VK_EXT_map_memory_placed` or
`VK_EXT_external_memory_host` (with `VK_KHR_external_memory`); with neither, no memory can be mapped into the program's
window and the log says why. Checked by `tests/host/check-vulkan-wow64.py`.

## The checks

`check-vulkan-bcd.py`, `check-vulkan-wow64.py`, `check-moltenvk-patched.py`, `check-kosmickrisp.py`, `check-kk-retry.py`,
`check-kk-lsfg.py`, `check-kk-vt-interp.py`, `check-kk-opaque-fd.py`, `check-kk-snorm-blend.py`, `check-kk-msl-fail.py`,
`check-kk-ms-store-drop.py`, `check-kk-stale-source.py`.
