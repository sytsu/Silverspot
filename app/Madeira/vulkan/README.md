# Windows Vulkan modules

*Silverspot: BCD tracks this README but does not publish it; written for Silverspot from `tools/build-vulkan-dlls.sh`.*

Wine's `winevulkan.dll` and `vulkan-1.dll`, built in CI by `tools/build-vulkan-dlls.sh` (`build/wine-pe/build-modules.sh
winevulkan vulkan-1`) and not committed:

- `arm64ec-windows/` for 64-bit programs;
- `i386-windows/` for 32-bit programs (build 660, docs/VULKAN.md, "32-bit programlar").

They are kept here rather than in the DLL farms, which are linked into every prefix: a program that probes for `vulkan-1.dll`
must keep finding what it found before unless its own file says `vulkan = ...`. Both sets are PE code only; the unix side is
in `libntdll_unix.a` and `libwin32u_unix.a`.
