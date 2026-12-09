# Upstream Wine fixes

*Silverspot (2026-12-08).* The Wine pin is BCD's fork of Wine 11.4. Upstream has reached 11.23 since. Silverspot takes upstream bug
fixes one by one, with no switch. A fix goes in only if it applies cleanly and needs nothing newer from upstream.

## Where a fix reaches
| Part | Built from | Who gets the fix |
|---|---|---|
| PE DLLs, 32-bit (every DLL the fixes touch) | this Wine tree, into the i386 farm | 32-bit games |
| PE DLLs, 64-bit, that upstream's arm64ec set does not ship: d3dx9_24 to _42, d3dx10, d3dx11, d3dcompiler_33 to _46, d3d10, msvcp60 to msvcp120, riched20, gdiplus, cabinet, hnetcfg, d2d1 | this Wine tree, by the extra-DLL step (`tools/build-wine-extra-dlls.sh`) | 64-bit games |
| PE DLLs, 64-bit, the rest | committed binaries | nobody (they stay as they are) |
| win32u's `freetype.c`, `bitmap.c`, `menu.c`, `opengl.c`, `window.c`; ntdll's unix `file.c`, `socket.c` and `sync.c`; `server/sock.c`, `server/thread.c` | this Wine tree, for iOS | every game |
| ntdll's `virtual.c`, the wineserver's `fd.c` and `window.c`, win32u's `sysparams.c`, `defwnd.c` and `winstation.c` | BCD's iOS copies (`build/ntdll-unix/virtual_ios.c`, `build/wineserver/fd_ios.c`, `build/wineserver/window_ios.c`, `build/win32u-unix/sysparams_ios.c`, `build/win32u-unix/defwnd_ios.c`, `build/win32u-unix/winstation_ios.c`) | every game |

## Done: seventeen fixes in the tree, three in the iOS copies
`tools/patch-wine-upstream-fixes.py` carries 30 hunks from 17 upstream commits. The workflow applies it before the unix sides are
compiled. It puts each file back after the i386 farm, so the 64-bit DLLs built later from the tree stay as they were. d3dx9's three
files and xaudio2's `xaudio_dll.c` are the exception: they are put back after the extra-DLL step, so the arm64ec d3dx9_24 to _42 and
xaudio2_0 to _9 it builds get those fixes too.
Its docstring lists what each commit fixes.

| Area | Commits |
|---|---|
| Crashes and hangs | b68ea3b878 (2026-12-09: a source voice FAudio cannot create, say an xWMA one, released the engine's lock a second time and left its own held, so the audio thread later hung), 1aa4e4a8c3 (a /GS cookie in read-only memory), b4186d5764 (an i386 C++ exception filter that uses EBX/ESI/EDI), 7384c8babc (StrCmpN* past a null), f6f8f0b79e (d3dx9 SetDeclaration overflow), d015c25d4e (d3dx9 mesh normals check), 8a68c4fed7 (d3dx9 `make_pow2(0)`) |
| Wrong results | ebc31cfbee (one DirectSound device per `DirectSoundCreate`), a811297907 (no byte-order mark in binary `fopen`), c5c79c0f6a (`_aligned_offset_realloc`), 9c62f14e69 (`CharPrevExA`), 6987ca475f and 8ab37b5ee3 (OEM string sizes), 415a275e38 (`FileTimeToDosDateTime` rounding), 673e09be71 (a handle with no name), 66a1d04995 (glyph outline size) |
| Network | 864ca426a3 (a socket's old connect failure is cleared when it connects again) |
| iOS copies | a5d6a7b0bf (`mmap_is_in_reserved_area` for a range that starts before a reserved area), 93939c0659 (unlocking a range that is not locked returns `STATUS_RANGE_NOT_LOCKED`), 2c6bc069d4 (display and GPU registry paths compared without case; upstream saw missed GPU lookups and out-of-memory crashes in 32-bit games) |

`tests/host/check-silverspot-wine-fixes.py` checks the wiring and the put-back. It also applies the script to the pinned tree, twice,
and with a moved anchor. It runs the workflow's later Wine patches on the same files after it, and compiles `mmap_is_in_reserved_area`
from `virtual_ios.c` with test ranges.

## Done: 189 more fixes for the DLLs games load
`tools/patch-wine-upstream-game-fixes.py` carries 326 hunks from 189 upstream commits: every commit from Wine 11.5 to 11.23 that has a
`Wine-Bug:` line, touches a DLL that a game, its launcher or its installer loads, and applies to the pin. 176 apply as they are. 13 more
apply once their context lines are taken from the pin. Their hunks were rebuilt that way, and the lines they remove and add were
checked line for line against upstream's. The workflow runs the script right after the first one. One of the thirteen, 60551e1d7b,
sits in code the first script's c5c79c0f6a changes, so it needs that script first. Each line of the script's docstring is the upstream
subject.

It works unit by unit. A unit is one commit, or one of four pairs where a later commit changes lines an earlier one adds:
8adc2570ea+506b1585dd, fcb4ce047a+3d1bb905d0, 25f928ad07+80bac98816 and 89b51cc364+f3de8edf99. Pairing them keeps a second run a no-op.
When a unit's anchor has moved (after a pin bump), that unit is left out with a `::warning::` line and the others still go in.

| Area | Commits |
|---|---|
| Direct3D helpers and shaders (26: d3dxof, d3dx9, d3d10, d3dx10, d3dx11, d3dx, d3dcompiler, d3d8, wined3d) | 966929bf4e c00d4e54e4 d6486b89e9 30a1714fb2 15675d8486 2c838cdb31 231b1fc0c7 e7724a3733 f4d8c9ac94 cb426f518d 46040aba51 69b6db4d63 aece4f6315 64e7a99bda 69d54bde77 6b228c68e0 c40ba807b5 cc9ba51a1a 75d269b310 f9784db3da 4f4d68f6a7 6f14a8ea45 42809af4b3 9fc19d626c 837eaae305 1a09125707 |
| Music and sound (14: dmime, dmsynth, dmusic, mmdevapi) | f07eb106c4 822fb6caf8 8c8a6665f3 c052c3d73b 3db306f03d dbcde6558b cb6bdc0f1a 43b83b580f f6c606ea2c 4751826ecd d97cf9ab73 23d161d8c6 bb693b9389 5828347cbb |
| Video and Media Foundation (29: mfreadwrite, mfplat, mf, wmp, quartz, mfmediaengine, mfsrcsnk, winegstreamer) | 4d22860530 4e14f03fed 4066bf413f 3d3cceaff3 fae895880b 005e6677c7 281e7a82ef 9ab1b050c5 30ba741cd1 ed290ca30a bdfd1c5097 ee38ff1725 5451a96017 19a1ee907e 59ee9743db 19c3fc0b1a 98942b91c5 3c8b238af0 93aa62fbee de02cb1c30 73cc740a01 d26a2d2deb 331cb04791 d7c49769d9 33fba6fc26 52f8e6b5a5 774cb470c5 90e98d3d94 e4b6e739a2 |
| C and C++ runtimes (3: msvcrt, msvcp90) | 35800c9b9f fcb4ce047a 6964eb2b01 |
| System (18: shcore, kernelbase, ntdll, sechost, hidclass, dbghelp, kernel32, imm32, msimtf, advapi32, server) | afdd578803 4b63023561 21d5ca9652 2a00c7ea5c 3e388f42b2 135ae82919 b333745f61 e8781e7c8d 8fc5b439ff 5960f8049b 74e2da14e6 fc5dd34cc3 76663fbf83 8fb1daf2a3 bcff0d4155 3d15b75cfa 7a286701df a2a06b2395 |
| Windows, menus, text and fonts (27: user32, gdi32, dwrite, comctl32, win32u, uniscribe, riched20, comctl32_v6) | 120891d014 2629dc2678 2d7046c345 8adc2570ea b7eb1189af c75fb1672f c1c401c19a 44054259cf b99b9a0d08 5909e9070f cdbb7f7d27 7465fd0aeb c5f29253cd 25f928ad07 1276c67de7 72b4a96df5 fe2e89827a 3c5e9cf70d 3e48bc67a2 336df56a67 f59c425f75 4b2e49fb5a 89b51cc364 5b0db6dcd2 dc6711172a 8ea06a6be7 bcd4a666e4 |
| 2D drawing and images (18: d2d1, windowscodecs, gdiplus) | 783df23166 c2f0d81c7b d8c6ee87b3 ae94d31a3e fc407f776b 89b35d3f70 4ae80e26e5 1fc89cc934 86dd3eed9a dec10790fc d4ec67a6f2 456f454324 779bdcb9b8 d22810d47b acedef2f0b 7832417985 7c7438bddb 30a8ee48ce |
| COM and OLE (15: ole32, coml2, combase, oleaut32) | 0996e5c271 32bffb779d 4bf02ed101 d891fd33f6 a50748f6ba 5821f22093 e42cc66975 b7bf171ee7 de7152e0a1 81b91d695a 82e6473430 40551e9e17 968b915ea4 6880117619 e3c3d34867 |
| Network and security (18: bcrypt, ws2_32, crypt32, wininet, mpr, mapi32, urlmon, hnetcfg, cryptnet, dplayx) | 809a5212e0 866547fb1f d71531e780 af25fb409c 98cddabf6a b47d5ddb5c 4afdeb537d acdbd8f9c5 eb02a3235f 793e2e71f3 436ec312c3 1af715fb57 81db815a81 563aa5f6fe 3fef3b5d3a cdc6f6c942 e199427123 412a292464 |
| Thirteen with the pin's context (13) | 47c4fef676 (GdipCreateBitmapFromGdiDib), 3d1bb905d0 (`_Sinh`), e01036ca3a (opengl32 handle index), 105ced5bc1 (`_wassert` buffer size), 60551e1d7b (overflow in aligned allocation), 3e182735ea (`NtReleaseSemaphore` count check, unix side), a358d7ecf1 (signature attribute order), 1e3979fd3c (SysLink break characters), 0568158eca (DirectMusic wave format leak), f3de8edf99 (menu bar height), 80bac98816 (8-bit DIB palette from an 8-bit display DC), 506b1585dd (empty OpenType name records), bba498b42b (`SetupCopyOEMInf` retrying forever) |
| Setup and shell (8: shell32, setupapi, cabinet) | 50f326a462 dc64d49e35 6a1df4121c c9723c90f1 2a662c61b5 2d2dc3db07 aa5d80283c 26df2000ed |

Four more go into BCD's iOS copies:
- 79e718d7bf: `WM_PRINT` with `PRF_CHILDREN` clips each child it draws (`defwnd_ios.c`).
- 45f00f925f: `cleanup_devices()` runs before the display mutex is released, so another process cannot delete a GPU's registry keys it
  just marked (`sysparams_ios.c`).
- abbb05d476 and d0ae314156 (Wine-Bug 60698): the desktop handle asks for `MAXIMUM_ALLOWED`, and creating a window no longer checks the
  desktop's access rights (`winstation_ios.c`, the wineserver's `window_ios.c`).

The files of the modules the extra-DLL step builds for arm64ec stay patched until that step, then are put back. Every other file is put
back after the i386 farm. winegstreamer's files are among those, so the 64-bit `winegstreamer.dll` the extra-DLL step builds stays as it is.

Left out of this batch:
| Upstream | Why |
|---|---|
| 178f11f1c5 | changes the server protocol (the visible rect of `get_window_rectangles`); the wineserver's `window.c` is BCD's iOS copy |
| 154443024b | adds a new header file (`PssQuerySnapshot` stub) |
| bfdb48f4e1 | a `D3D12GetInterface` stub at the end of a file: the text anchor would apply twice |
| d04adb1f32 | wm_reader's streams freed only on the last release; `tools/patch-wine-wmreader-compressed-streams.py` resets the stream count where upstream stops freeing them |
| 1d2603e020 | GDI+ antialiased fills: needs span code from earlier upstream commits the pin lacks (it did not compile) |
| scripting, browser, 16-bit, X11 and Wayland, MSI, scanner and printer fixes | not what games load here |

`tests/host/check-silverspot-wine-game-fixes.py` checks the wiring and both put-backs. It applies the script to the pinned tree alone
(all but 60551e1d7b), after the first batch (everything), twice, and with a moved anchor (only that unit is left out). It runs the
workflow's later Wine patches with and without the script and checks the four iOS copies.

The 32-bit PE side was compiled here: the full pinned tree with both scripts applied, built for i386 with llvm-mingw against native
Wine tools, for every module either script touches but winegstreamer (not configured here without GStreamer; its files were
syntax-checked for i686). That compile is what found 1d2603e020.

## Not taken, and why
| Upstream | What | Why not here |
|---|---|---|
| f4c5b04148 | reserve the top of the 4 GB space in large-address-aware 32-bit programs | changes every such game's memory layout; wants a device test first |
| a081733d48 | a 32-bit limit on cross-process allocations | only for the old WoW64 mode, not used here |
| 1ad0e3fed6 | exit unwind without TEB frames | the ARM, ARM64 and x86-64 ntdll only: committed binaries here |
| d7f7d8031a | `NtUserGetRawInputDeviceList` in WoW64 | wow64win.dll is a 64-bit committed binary |
| ff4ceb83af | `GetComboBoxInfo` without a message | needs `get_control_state`, which the pin does not have |
| 209a01f4e7, 3f4393e5ff, 5fcf25652c, f01b373b05, a1bae27f21, f245eb3c81, c59db3f544, d8b9b7c087, 7c1a2f86e0 | SIMD exception codes, semaphores, export forwarders, the reserved area, i386 exception stack, raw mouse input, mouse clipping, dsound downsampling, XInput, wined3d | do not apply to the pin as they are |

### Reviewed 2026-12-09: the Wine-Bug commits from 11.23 to 12.0-rc1
Of the 28, eleven were already handled above (ten taken, 7c1a2f86e0 in the table). Of the other seventeen, none goes in. 7983864835 (mach ports at thread creation), b58c81c3f6 (a
`get_fd` for `d3dkmt_sync`) and aad77110c0 (wined3d partial-update check) fix code that came after 11.4, which the pin does not have.
00bebd7f54 (msxml3 SAX UTF-8), 7736055841 (win32u framebuffer resize) and 9e9e52e724 (opengl32 `glGetAttachedShaders`) touch code that
was rewritten after 11.4, and their hunks do not apply. 9375e13e1e (button window words) and 50095cecee (tab control notifications)
apply only with fuzz 3 or in part, which is not verbatim. The rest are a refactor (cdb55df800, 690fb750ee), header clean-ups, a build
change, tests or a trace message.

## Limits
None of this has been tried on a device. The committed 64-bit PE DLLs keep the pinned code; only the 64-bit extras listed above get
the fixes. The opt-in rebuilt 64-bit set (`env.MADEIRA_WIN64_FRESH`) does not run these scripts. Every PE fix was syntax-checked for
i686 (and the extras' files for arm64ec) against the pinned headers, before and after; the farm build in CI is the real compile.
The unix-side changes are small and were read against the pinned tree; the iOS build in CI compiles them.
