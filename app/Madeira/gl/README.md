# OpenGL and Vulkan libraries

*Silverspot: BCD tracks this README but does not publish it; written for Silverspot from the build scripts.*

The libraries here are built in CI and not committed (`.gitignore`: `*.dylib`, `*.version`):

| File | What | Built by |
|---|---|---|
| `libMoltenVK.dylib` | MoltenVK v1.4.2 unmodified: `vulkan = moltenvk`, and Zink | `build/moltenvk-ios/build.sh` |
| `libMoltenVK_patched.dylib` | MoltenVK v1.4.2 with later fixes: `vulkan = moltenvk-patched` (docs/VULKAN.md) | `build/moltenvk-ios/build-patched.sh` |
| OSMesa + Zink (two dylibs) | OpenGL for Windows games, on Vulkan | `build/mesa-ios/build.sh` |
| `libvulkan_kosmickrisp.dylib` | the kk-retry shim in front of `libvulkan_kosmickrisp_real.dylib`, Mesa's KosmicKrisp: `vulkan = kosmickrisp` | `build/mesa-ios/build-kosmickrisp-bcd.sh`, `build/mesa-ios/kk-retry/build.sh` |

The Xcode build phase signs them. A library that failed to build is left out, and a game that asks for it keeps that path off.
