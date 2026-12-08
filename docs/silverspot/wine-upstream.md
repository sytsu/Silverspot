# Upstream Wine fixes

*Silverspot (2026-12-08).* The Wine pin is BCD's fork of Wine 11.4. Upstream has reached 11.23 since. Silverspot takes upstream bug
fixes one by one, with no switch. A fix goes in only if it applies cleanly and needs nothing newer from upstream.

## Where a fix reaches
| Part | Built from | Who gets the fix |
|---|---|---|
| PE DLLs, 32-bit (ntdll, kernelbase, kernel32, msvcrt, user32, dsound, d3dx9) | this Wine tree, into the i386 farm | 32-bit games |
| PE DLLs, 64-bit | committed binaries | nobody (they stay as they are) |
| win32u's `freetype.c`, `server/sock.c` | this Wine tree, for iOS | every game |
| ntdll's `virtual.c`, the wineserver's `fd.c`, win32u's `sysparams.c` | BCD's iOS copies (`build/ntdll-unix/virtual_ios.c`, `build/wineserver/fd_ios.c`, `build/win32u-unix/sysparams_ios.c`) | every game |

## Done: sixteen fixes in the tree, three in the iOS copies
`tools/patch-wine-upstream-fixes.py` carries 29 hunks from 16 upstream commits. The workflow applies it before the unix sides are
compiled. It puts each file back after the i386 farm, so the 64-bit DLLs built later from the tree stay as they were. Its docstring
lists what each commit fixes.

| Area | Commits |
|---|---|
| Crashes | 1aa4e4a8c3 (a /GS cookie in read-only memory), b4186d5764 (an i386 C++ exception filter that uses EBX/ESI/EDI), 7384c8babc (StrCmpN* past a null), f6f8f0b79e (d3dx9 SetDeclaration overflow), d015c25d4e (d3dx9 mesh normals check), 8a68c4fed7 (d3dx9 `make_pow2(0)`) |
| Wrong results | ebc31cfbee (one DirectSound device per `DirectSoundCreate`), a811297907 (no byte-order mark in binary `fopen`), c5c79c0f6a (`_aligned_offset_realloc`), 9c62f14e69 (`CharPrevExA`), 6987ca475f and 8ab37b5ee3 (OEM string sizes), 415a275e38 (`FileTimeToDosDateTime` rounding), 673e09be71 (a handle with no name), 66a1d04995 (glyph outline size) |
| Network | 864ca426a3 (a socket's old connect failure is cleared when it connects again) |
| iOS copies | a5d6a7b0bf (`mmap_is_in_reserved_area` for a range that starts before a reserved area), 93939c0659 (unlocking a range that is not locked returns `STATUS_RANGE_NOT_LOCKED`), 2c6bc069d4 (display and GPU registry paths compared without case; upstream saw missed GPU lookups and out-of-memory crashes in 32-bit games) |

`tests/host/check-silverspot-wine-fixes.py` checks the wiring and the put-back. It also applies the script to the pinned tree, twice,
and with a moved anchor. It runs the workflow's later Wine patches on the same files after it, and compiles `mmap_is_in_reserved_area`
from `virtual_ios.c` with test ranges.

## Not taken, and why
| Upstream | What | Why not here |
|---|---|---|
| f4c5b04148 | reserve the top of the 4 GB space in large-address-aware 32-bit programs | changes every such game's memory layout; wants a device test first |
| a081733d48 | a 32-bit limit on cross-process allocations | only for the old WoW64 mode, not used here |
| 1ad0e3fed6 | exit unwind without TEB frames | the ARM, ARM64 and x86-64 ntdll only: committed binaries here |
| d7f7d8031a | `NtUserGetRawInputDeviceList` in WoW64 | wow64win.dll is a 64-bit committed binary |
| ff4ceb83af | `GetComboBoxInfo` without a message | needs `get_control_state`, which the pin does not have |
| 209a01f4e7, 3e182735ea, 3f4393e5ff, 5fcf25652c, f01b373b05, a1bae27f21, f245eb3c81, c59db3f544, d8b9b7c087, 7c1a2f86e0 | SIMD exception codes, semaphores, export forwarders, the reserved area, i386 exception stack, raw mouse input, mouse clipping, dsound downsampling, XInput, wined3d | do not apply to the pin as they are |

## Limits
None of this has been tried on a device. The 64-bit PE DLLs keep the pinned code. A fix to a PE file reaches 64-bit games only if
the 64-bit set is rebuilt (`env.MADEIRA_WIN64_FRESH`), and that build does not run this script.
