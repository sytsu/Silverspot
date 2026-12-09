# Upstream Wine fixes

*Silverspot (2026-12-08).* The Wine pin is BCD's fork of Wine 11.4. Upstream has reached 11.23 since. Silverspot takes upstream bug
fixes one by one, with no switch. A fix goes in only if it applies cleanly and needs nothing newer from upstream.

## Where a fix reaches
| Part | Built from | Who gets the fix |
|---|---|---|
| PE DLLs, 32-bit (every DLL the fixes touch) | this Wine tree, into the i386 farm | 32-bit games |
| PE DLLs, 64-bit, that upstream's arm64ec set does not ship: d3dx9_24 to _42, d3dx10, d3dx11, d3dcompiler_33 to _46, d3d10, msvcp60 to msvcp120, riched20, gdiplus, cabinet, hnetcfg, d2d1 | this Wine tree, by the extra-DLL step (`tools/build-wine-extra-dlls.sh`) | 64-bit games |
| PE DLLs, 64-bit, the rest | committed binaries | nobody (they stay as they are) |
| win32u's `freetype.c`, `bitmap.c`, `menu.c`, `opengl.c`, `window.c`, `input.c`, `font.c`, `dibdrv/primitives.c`; ntdll's unix `file.c`, `socket.c` and `sync.c`; `server/sock.c`, `server/thread.c` | this Wine tree, for iOS | every game |
| ntdll's `virtual.c`, the wineserver's `fd.c` and `window.c`, win32u's `sysparams.c`, `defwnd.c`, `winstation.c` and `class.c` | BCD's iOS copies (`build/ntdll-unix/virtual_ios.c`, `build/wineserver/fd_ios.c`, `build/wineserver/window_ios.c`, `build/win32u-unix/sysparams_ios.c`, `build/win32u-unix/defwnd_ios.c`, `build/win32u-unix/winstation_ios.c`, `build/win32u-unix/class_ios.c`) | every game |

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

## Done: twenty-two fixes for audio, video and input (third batch, 2026-12-09)
`tools/patch-wine-upstream-media-fixes.py` carries 32 hunks from 22 upstream commits since 11.4 that fix Media Foundation, DirectShow,
winegstreamer's PE side, XInput, winmm's joysticks, mmdevapi and DirectMusic but have no Wine-Bug line, so the second batch did not take
them. The hunks were rebuilt against the tree as the workflow leaves it after `patch-wine-mf-session-keep-node.py` and the first two
batches; what each removes and adds is upstream's, line for line. The workflow runs it after the second batch and puts its 15 files back
after the i386 farm, so they reach 32-bit games only: the 64-bit DLLs are committed binaries, and the extra-DLL step's winegstreamer and
xinput builds keep the pinned files. The touched DLLs (mf, mfplat, mfreadwrite, quartz, xinput1_3, xinput1_4, mmdevapi, dmime, winmm)
were built here for i386 with llvm-mingw without a warning; winegstreamer's three files were compiled with Wine's own command line.

| Area | Commits |
|---|---|
| Crashes and hangs | 4241f00fb7 (XInput waited forever when `CancelIoEx` failed), 5fc7c7958b (`ReadSample`'s error path read past the streams), 26b318f826 (`InsertElementAt` inside a collection wrote past its end), 14ce5342a4 (the byte stream's write callback found the wrong stream), 3e2bd8f3a7 (a topology that failed to resolve was started) |
| Leaks | 8f15e858e3 (one event handle per filter graph), 2f73d9efc2 (one command object per source-reader read), 2dce08ea74 (the MIDI parser's collection) |
| Wrong results | e18697c3b8 (an open controller answered with a free slot), 38ef683d6d (a joystick listed again on each enumeration), ddefc3d456 (audio period rounding), 578728cf40 (a music segment's chunk stretched to the loop end), 47cb71e9e2 (`WaitForCompletion` with default handling off), 50c2ab952f (a 0x0 frame size from a VIDEOINFOHEADER2), bb33d1d342, f360ce3e9b and 82fa5e33d3 (source reader and sink writer types and notifications), 601c15ae64 (clock sink notification), 0016dd69fa and 29ca3c9235 (winegstreamer copy-paste mistakes), 1f8d7f1cd3 (inactive streams selected), 8f4826ad8c (`SetSite(NULL)`) |

Left out after a try: 12154421e3, c195a0b807, c20c9d9109, 55f6c30184, 16672b69f5, 712b80316c, 37fd158bfc, ed402589a4, bdf8e9b570 and
146fbbe78b (their context is not in the pin), 24e09df9a0 (winegstreamer's unix side, not built here) and 0e1616f1f6 (hidclass.sys,
64-bit only). `tests/host/check-silverspot-wine-media-fixes.py` checks the wiring and the put-back, and with a Wine tree applies the
script after the earlier patches, twice, and with a moved anchor.

## Done: twenty-nine fixes for the runtimes and Direct3D helpers (fourth batch, 2026-12-09)
`tools/patch-wine-upstream-runtime-fixes.py` carries 142 hunks from 29 upstream commits since 11.4 for msvcrt, ucrtbase, the C++
runtime (msvcp60 to msvcp140 are built from msvcp90's sources), d3dx9, d3dx10, d3dx11, d3dcompiler, d3d10 and DirectInput, again only
commits without a Wine-Bug line. The hunks were rebuilt against the tree after the third batch. Two groups go in as units because a
later commit rewrites lines an earlier one adds: c8a59256d7+beee00b852 (d3dx9 colour conversion) and 2058888b45+c09aa53c43+71640a8cc9
(msvcrt's standard handles). The i386 farm gets everything. The Direct3D helpers' and msvcp90's files are put back after the extra-DLL
step, so its arm64ec d3dx9_24 to _42, d3dx10, d3dx11, d3dcompiler_33 to _46, d3d10 and msvcp60 to msvcp120 get them too; msvcrt's,
ucrtbase's, musl's and DirectInput's files are put back after the farm. Built here for i386 with llvm-mingw (msvcrt, ucrtbase, msvcp60,
msvcp90, msvcp120, msvcp140, msvcr100, d3dx9_36, d3dx9_43, d3dx10_43, d3dx11_43, d3dcompiler_43, d3dcompiler_47, d3d10, dinput, dinput8)
without a warning, and the extras' files (including msvcp60's, msvcp110's and msvcp120's and d3dx9_24's builds of them) compiled for
arm64ec with Wine's command lines, also without a warning.

| Area | Commits |
|---|---|
| Crashes and memory errors | 62621e50ba (`fscanf` on a NULL file), 3d27b08dde and c54fd1eac5 (C++ stream operators on a stream with no buffer), 9ead75872d (d3dx9 .x loading used a freed name), 686123da83, 9727d07d07 and cee9e84782 (d3dx9 vertex declaration overflows), 490f6d5dcb (d3dx NULL after a failed allocation), f011c203a0 (a double free in a locale error path), e74adffc04 (a failed shader blob serialisation went unnoticed) |
| Wrong results | b9304e759a (`rint` ignored the rounding mode), b0150eda77 (`exp(NaN)`), c8a59256d7+beee00b852 (DXT2/DXT4 and sRGB textures in d3dx9), 16c13088f9 and 547e01858d (d3dx10/11 texture sizes rounded to the block size), a5c665c30f (d3d10 state block masks), d5eb523015 (d3dx10 sprite Begin/End state), 72ffda26fa (DirectInput action maps applied to the wrong device), 2058888b45+c09aa53c43+71640a8cc9 (standard handles at start), a0f1ef41f4 (`_wmktemp`), d5c7ea9089, 0740f54989, bbf2ae736c, 199cc0386e, f0fef9fef7 and 00469cf5cf (C++ runtime: vector capacity, `mbsrtowcs`, locale and number formatting, UTF-16 conversion) |

Left out after a try: 4770bb50e6 and 0fd77d9dde (dinput), 0497d0ff62 (msvcrt `time()`), bbc4ceb829, 86e8b52efb and c0ab42fe30
(d3dx10), c62acc73f2 (d3d9) and b40cc57f3b (d3dx10's compiler version): their context is not in the pin. b383d99849 (d3dx9 box
filtering) applies but calls helpers from a later d3dx9 rework, so it does not compile here. 86b80d02b6 (vcruntime140_1) is 64-bit-only
code in committed binaries. `tests/host/check-silverspot-wine-runtime-fixes.py` checks the wiring and both put-backs, and with a Wine
tree applies the script after the earlier patches, twice, and with a moved anchor.

## Done: forty-one fixes for networking, crypto and OLE (fifth batch, 2026-12-09)
`tools/patch-wine-upstream-system-fixes.py` carries 59 hunks from 41 upstream commits since 11.4 for winhttp, wininet, urlmon,
iphlpapi, dnsapi, crypt32, rsaenh, ncrypt, secur32 and msv1_0 (PE side only), sechost, ole32, oleaut32, shell32 and kernelbase, again
only commits without a Wine-Bug line. Launchers, store front ends and online games use the networking and TLS DLLs; anything that
formats or converts VARIANTs (VB-style scripting, many old games' tools) uses oleaut32. The hunks were rebuilt against the tree after
the fourth batch. 199ef80eb0+863ffbe877 goes in as one unit because the second rewrites the first's lines; the result matches
upstream's `VarImp` line for line. Everything reaches the i386 farm only: every file is put back after it, and the 64-bit DLLs stay
the committed ones (the extra-DLL step builds none of these). Built here for i386 with llvm-mingw (all fifteen DLLs) without a warning.

| Area | Commits |
|---|---|
| Crashes and memory errors | 4781a7128e (iphlpapi read past its table with no network interface), c031c7a265 (`OutputDebugStringW(NULL)`), df71145f22 and 99b764e094 (winhttp wrote past a buffer, a redirect's URL unterminated), a1cc1b9c98 and d52e2c87ae (winhttp failed allocations), a5ea938598 (a NULL count to the response stream's Read), cb47d15fc2 (`SafeArrayGetElement` checked the wrong allocation), 4220de1c29 and f8ca33aab8 (oleaut32 format buffers sized wrong), e240785fcb (secur32's ANSI package comment copied with the wrong length), eb4d67e498 (`ConvertStringSidToSid` read past a short string), 3f4bff72fa (urlmon download lengths), 244a31a814 (`SHRegGetUSValueW` with NULL data), bf9b5e567c (crypt32 returned from inside `__TRY`, leaving its handler registered), 70b5903fde (`HttpSendRequestExA` buffer sizes) |
| Leaks | cb3de0f05b (wininet authorization), 703ae78590 and c034186e97 (schannel error paths) |
| Wrong results | 020d0e36c4 (winhttp reported data for an empty response), 35b1e7eb9a (schannel's missing size for an incomplete TLS record), 8060d2d91d (`GetModuleFileName` truncation), 199ef80eb0+863ffbe877 (`VarImp` with NULL and CY or DATE), 777485c3f5, 3e48860db4, f8b1ce3c42 and f6317153b1 (oleaut32 conversions, `VarSub`, `VarFormatPercent`, the last second of the maximum date), ad7a877df2 (the Documents folder's display path), 84f282bd2a, 1b0c0e3b41 and f16ee9c3ea (rsaenh provider type, HMAC with an unknown hash, an ncrypt property that must stay read-only), 73e1322a1c (NTLM server token), 349d6af5b5, cfff3d00fb and 5df2ef62da (crypt32 OID registration, base64 line separators, a root certificate that fails to load), 0aabb19436 and 087af9aff4 (winhttp URL escaping length, out parameters on error), c1f55d60f3 (wininet cache sync time), 68302741b2 (`DnsRecordCopyEx` data length), 01599743e2 (`DoDragDrop` without OLE) |

Left out after a try: eef8e97dd3 and e9ab7a9d63 (crypt32), a48b1ff36b, fd4f05012d, 93ef2498b3, 6f5922a916, eff89ef29c and d7f953859d
(winhttp), the five iertutil URI fixes, f43cb2df17, 97fb9f9ad8 and f3770adbd1 (bcrypt), 95b5a111cb, c9d2b5d34f and 770f0b9c7b (secur32),
d6086ff34c (rsaenh) and 2020261203 (ncrypt): their context is not in the pin. 08bdb1dcdd allocates with `VirtualAlloc` what the pin's
`LsaFreeReturnBuffer` frees with `free()`, and 558b407d2f relies on later LSA changes. bf2a7ffd7a, f4a9724c89, df5c23cc34 and 1170e76ca5
change unix-side code. f7ddcd148f (a public header), 0c3635270b (`GetUserNameW` rewritten), f0021d7919 and 00580f7d6b (behaviour
changes), 46b4efbb47, c71e441de3 and 684e847754 (their rebuilt hunks did not match upstream's line for line) and 62fdad0b6d (a trace)
are not taken. `tests/host/check-silverspot-wine-system-fixes.py` checks the wiring and the put-back, and with a Wine tree applies the
script after the earlier patches, twice, and with a moved anchor.

## Done: forty-two Wine-Bug fixes for scripting, installers, WMI and 16-bit programs (sixth batch, 2026-12-09)
`tools/patch-wine-upstream-app-fixes.py` carries 88 hunks from 42 upstream commits from 11.5 to 11.22 that have a `Wine-Bug:` line and
touch DLLs `tools/patch-wine-upstream-game-fixes.py`'s list left out: VBScript and JScript, MSI, MSXML, MSHTML and ieframe, WMI
(wbemprox), the firewall (hnetcfg), windowscodecs' format converter, kernelbase's console start, ncrypt and the 16-bit kernel, GDI,
multimedia and COM. Installers (their custom actions and dialogs), launchers and their scripts, and old 16-bit games use them. The
hunks were rebuilt against the tree after the fifth batch; only one candidate needed fuzz to apply (af38a86cfa, left out below). Two
pairs go in as units because the later commit rewrites lines the earlier one adds: f23999d574+a400877e1e and e43cf3a6ef+0df8488bb3.
The i386 farm gets everything. msi's, msxml3's, wbemprox's and hnetcfg's files are put back after the extra-DLL step, so its arm64ec
msi (the EA app's 64-bit service needs it), msxml3, wbemprox and hnetcfg get them too; the rest are put back after the farm. Built here
for i386 with llvm-mingw (vbscript, jscript, msi, msxml3, mshtml, ieframe, kernelbase, ncrypt, windowscodecs, wbemprox, hnetcfg and the
four 16-bit DLLs) without a compiler warning, and the extras' files compiled for arm64ec with Wine's command lines, also without one.
VBScript's grammar has 12 shift/reduce conflicts after it, as upstream's had after the same commits (8 before).

| Area | Commits |
|---|---|
| VBScript and JScript | e031842647 and b54977d65b (`GetScriptDispatch("")`), 2bebd1ce8c (`Split("")`), f23999d574+a400877e1e (a colon-prefixed statement and an empty Else in an If block), 5b9aef78f7 (inline and multi-line ElseIf and Else), a5b34ee111 (`Me(Idx)`), 2873b4d077 (named items called with arguments), 0664e975b0 (a Const used before its declaration), 549eb9b2e5 (objects passed to Property Let), 826e839cbf (a dot after a line continuation), 8706a2f366 (indexing a call's result), e43cf3a6ef+0df8488bb3 (`GetRef`; comparing a string with a number), 5e64abec5b (parentheses around a Sub's first argument), a01fc7d63b (no implicit semicolon after a dot), 8e9a31365b (`RegExp.prototype`) |
| Installers and HTML | d91a8a7cf6 (any exception in a custom action DLL is caught, so the install goes on), 65d26d9bd4 and c64f5444b0 (custom action results and arguments), d1c23af127 (the RPC connection closed at unload), fd1a09b870 (a saved database's string table), 3bc60211a3, 46e5cabca7 and d2432859b1 (combo boxes in installer dialogs), 0da47ca592 (MSXML SAX and UTF-16 big-endian), c8ee376048 (a double free in MSHTML), 5b9e1f26e3 (a reference count in MSHTML), ecfb065fd4 (ieframe post data sent twice) |
| System | 8f15e13a19, d218a44f67 and b9a6fa8ec4 (WMI: processor and service properties, the SecurityCenter2 namespace), a16303e893 (the firewall's `IsPortAllowed`), 56605d46f9 (windowscodecs' BlackWhite conversion), b39663ddd8 (conhost.exe started in system32), c30414f652 (ncrypt padding flags) |
| 16-bit programs | 514aa86410 and f88c7dbef0 (krnl386 resources), ce759db674 (volume labels for INT 21h FindFirst), 6ae4e3b2d1 (gdi.exe DIB pitch), f5a506d386 (mmsystem timer callbacks), c034fa3ea4 (compobj's allocator) |

Left out: ff4ceb83af (`GetComboBoxInfo`) needs `get_control_state`, and af38a86cfa (a minimised window's Present in wined3d and dxgi)
the swapchain's frame latency semaphore; the pin has neither, and af38a86cfa applied only with fuzz, in the wrong place, and did not
compile. 55719ae5f1 is for Wine's d3d11, which DXMT replaces here. The others that apply are stubs or new features, drivers this build
does not ship (winex11, winewayland, scanners) or the unix side. `tests/host/check-silverspot-wine-app-fixes.py` checks the wiring and
both put-backs, and with a Wine tree applies the script after the earlier patches, twice, and with a moved anchor.

## Done: eighty-one fixes for text, 2D graphics, windows and controls (seventh batch, 2026-12-09)
`tools/patch-wine-upstream-graphics-fixes.py` carries 203 hunks from 81 upstream commits from 11.5 to 12.0-rc1 without a Wine-Bug
line for DirectWrite, GDI+, Direct2D, GDI and Uniscribe, user32's and comctl32's controls, comdlg32, uxtheme, wined3d's OpenGL path,
DirectDraw, dbghelp, DirectSound capture, rpcrt4, sechost, hidclass and windowscodecs' DDS decoder. Games' menus, launchers and
their font rendering use these DLLs. Every commit applied without fuzz to the tree after the sixth batch. Two also change a
Makefile.in, and those lines are hunks here too: a776725194 (dwrite imports kernelbase) and 5d013145a9 (hidclass.sys no longer
imports user32; 496eed7a, in the pin since 9.4, made the window-station check it drops unnecessary). The i386 farm gets everything.
GDI+'s, Direct2D's and DirectDraw's files are put back after the extra-DLL step, so its arm64ec gdiplus, d2d1 and ddraw (opt-in) get
them too; the rest are put back after the farm. sechost's service.c goes back to the pin before the extra-DLL step, which applies BCD's
own guard for the same function (`tools/patch-wine-sechost-notify.py`) to the pin's text. Built here for i386 with llvm-mingw (the
sixteen DLLs and hidclass.sys) without a new warning (rpcrt4's two come from the pin's own diagnostics), and the extras' files compiled
for arm64ec with Wine's command lines without one.

| Area | Commits |
|---|---|
| Text | 0246a13dcf, 1b4280dde2 and cec6b8117e (DirectWrite file streams checked offsets wrongly), a6fc12e4a9 (TTC header size), 2b3e3d7666 (format 10 CMAP header), 691c9e3143 (contextual lookups), eb76babec3 (a use-after-free in layout), 48ab4f271b and 208d17c5b4 (leaks), 4d3f7928b6 and 0847b545cd (QueryInterface), 81537369ec (font fallback), 70577c3e3c (hidden variation axes), 941f8a14bf (format property changes), d6c6461733 (bidi classes), a776725194 (a font with no subfamily name), 20ee7c3cb2 (Uniscribe wrote past its glyph buffer), 874a751aa3 (Tamil), 8597bca23e, 4f9fccac48 and 524df1b830 (GDI and EMF recording) |
| 2D graphics | 228557e936 (GDI+ NULL checks), 568aca4e2a (an integer overflow drawing images), 89ce36638f, 0441dbfc73, 4a771f32a8, 614887f33c and b02a929e6b (images without a metafile handle or graphics), 76be398f17 and deacf31e09 (empty streams, files that cannot be opened), 1535a94119 (palettes), a579004836, fe840ce474, 9af1cb53eb, 8bb2a57669 and 191766ac0a (string layout and measuring), f6a397054c (path points), d20b224e0b (EMF+ images), e6e9d7627c (font families after substitution); 4334512575 and 9b1eb46383 (Direct2D use-after-frees), 6f981b85d7, 535d68f02a, ee607cf42b, 7fccdf7e1c and 662ebcb03b (leaks), 9e375e9f93 (effect properties), 8818d2aca6 (layers in command lists), ccd9f75e68, 7de470a0b9, 4d0f243727 and 1f6d226351 (geometry), 38f1edde7a (brush unit modes); 258ee951ab (an integer overflow in the DDS decoder) |
| Windows and controls | 48740ec274 (class name lengths), cd3e9ba0a7 (dialog results), e0551578d6 (the desktop window check), 2f66b17d51, 27ee4f5db2 and d173753872 (list boxes), 3d37b45b9e (tree views), 5c286288d9 (tab focus), 7ab107afe6 (file dialogs' default extension), 6737c00857 and be8fe5d69d (uxtheme) |
| Direct3D and DirectDraw | 0ff2188fb1 (non-colour blits), b58c221630 (shaders reading buffers and multisample textures), a0eb3b8e53 (buffer views without buffer textures), 01e1aeaa3c (backbuffer clears), 1ec446b9ae (swapchain latency), b3f63962dd (the command stream queue on separate cache lines), 7586644cad (format parsing), 303b790376 (DirectDraw exclusive fullscreen) |
| Other | e235a4500c, 53bac7c5f3, 53a0cdd776 and f4eea401e4 (dbghelp, which crash reporters use), 07eb3a56ca (DirectSound capture locks), 8023acff4a (RPC range unmarshalling), d8aa0abfb5 (device notifications), 5d013145a9 (hidclass.sys) |

Left out: comments, traces, typos and header-only changes; wined3d's Vulkan renderer (wined3d draws with OpenGL here), Wine's dxgi and
d3d11 (DXMT replaces them) and win32u (the unix side). `tests/host/check-silverspot-wine-graphics-fixes.py` checks the wiring and both
put-backs, and with a Wine tree applies the script after the earlier patches, twice, and with a moved anchor.

## Done: twenty-four fixes for media, devices, time zones, LDAP, .NET's loader and the thread pool (eighth batch, 2026-12-09)
`tools/patch-wine-upstream-misc-fixes.py` carries 34 hunks from 24 upstream commits from 11.5 to 12.0-rc1 without a Wine-Bug line for
Media Foundation (mfplat, mfreadwrite, the audio renderer), DirectShow's video window, spatial audio, winmm's MIDI streams, AVI files,
cfgmgr32 (device properties and notifications), kernelbase's time zones, wintrust, mscoree, dbgeng, LDAP and ntdll's thread pool.
Cutscene players, .NET launchers and controller hot-plug use them. The hunks were rebuilt against the tree as the workflow leaves it at this step, BCD's own
Wine patches included (`tools/patch-wine-mfplat-d3d9-discard-copy.py` and `tools/patch-wine-wintrust-diag.py` change two of these files
first), and every commit applied there without fuzz. The i386 farm gets everything; avifil32's file is put back after the extra-DLL
step, so its arm64ec avifil32 gets it too, and the rest after the farm. Built here for i386 with llvm-mingw (all fourteen DLLs) without
a warning, and avifile.c compiled for arm64ec with Wine's command line, also without one.

| Area | Commits |
|---|---|
| Video and audio | 277cfd53fe and 9a26041b38 (the source reader ended a stream early, or drained one sample only, with a second transform), 328a20b8a2 (byte streams without an extension), 5ff02cf188 (`MFCalculateImageSize` with zero height), f436af4047 and bfb465e290 (a buffer left uninitialised after a failed surface lock), d93ccd7221 (a presentation clock without a time source), 4edd8205ad (video size on an unconnected pin), e237972495 (spatial audio formats), 0e7224e852 (MIDI streams freed the right way), 55ac249ed7 (AVI stream types) |
| Devices and system | 3501d052ce (unnamed device properties), a0236b658e (invalid notification handles), 37279f3648 (time zone years out of range), 2974626684 (a parameter check in wintrust), 4bd7fd80be (mscoree's class factory with NULL), 97227defd0 (dbgeng module parameters) |
| LDAP | c6b04cebc0 (a buffer overflow escaping filters), ab46fffadd (a double free), 19f5f55984 (a static buffer freed), 7025063aa2 and d18c3f4d79 (leaks) |
| Thread pool (32-bit ntdll) | c37cb58e4c (an idle worker waits 60 seconds before it exits, not 5; Windows 10 waits about 67. Upstream: Denuvo crashed Dead Cells when a worker exited at the wrong moment. Bursts of pool work also start fewer threads, which costs more under the emulator), b8ed8fc7f4 (`TpAllocIoCompletion` reports `STATUS_NO_MEMORY` when its allocation fails) |

Left out: 2c6cef02a5 (dbgeng) changes a public header; da00e5f5cc (ntdll's vectored handlers) is in already as BCD's
`tools/patch-wine-veh-next-handler.py`; the opengl32 changes (BCD patches the same code), winegstreamer's and ntdll's unix side, traces
and refactors. `tests/host/check-silverspot-wine-misc-fixes.py` checks the wiring and both put-backs, and with a Wine tree applies the
script after the earlier patches (BCD's two included), twice, and with a moved anchor.

## Done: nineteen fixes for the C and C++ runtimes (ninth batch, 2026-12-09)
`tools/patch-wine-upstream-crt-fixes.py` carries 103 hunks from 19 upstream commits from 11.5 to 12.0-rc1 without a Wine-Bug line for
msvcrt's sources (msvcrt, msvcr80 to msvcr120 and ucrtbase) and msvcp90's (msvcp60 to msvcp140). Seven exports that were stubs now
work, so a program that calls one no longer crashes on it. The hunks were rebuilt against the tree as the workflow leaves it at this
step (`tools/patch-wine-upstream-fixes.py`, `tools/patch-wine-upstream-game-fixes.py` and `tools/patch-wine-upstream-runtime-fixes.py`
change some of these files first), and every commit applied there without fuzz. Two groups change neighbouring export-list lines and go
in as one unit each (03f9037eb2+9bd34b1c62+ac8f33323b+2ab1f5057e and 2e6693e529+cfed9efa76+8bbb0f1988). The i386 farm gets everything;
msvcp90's files and the msvcp export lists are put back after the extra-DLL step, so its arm64ec msvcp60 to msvcp120 get them too, and
msvcrt's, ucrtbase's and the msvcr export lists after the farm (the 64-bit msvcrt.dll and ucrtbase.dll are committed binaries, and the
arm64ec msvcr builds share msvcrt's sources). Built here for i386 with llvm-mingw (msvcrt, ucrtbase, msvcr80, msvcr100, msvcr120 and
its app variant, msvcp60, msvcp70, msvcp90, msvcp120 and its app variant, msvcp140, msvcp_win) without a warning, the new exports
checked in the DLLs, and msvcp90's three files compiled for arm64ec with Wine's command line, also without one.

| Area | Commits |
|---|---|
| Exports that were stubs | 2581b7d7b2 and f129aee16a (`_vwprintf_l`, `_wprintf_l`), ba392e9016 (`_aligned_recalloc`, `_aligned_offset_recalloc`), 03f9037eb2, 9bd34b1c62, ac8f33323b and 2ab1f5057e (`_FCosh`, `_Cosh`, `_LCosh`, `_LSinh`), 2e6693e529, cfed9efa76 and 8bbb0f1988 (`_Ctraits<>::_Isinf`), 15e6c350d2 (Concurrency's `GetNextAsyncId`, msvcp110 and later) |
| Files and time | ebf00fc6bf (`ctime_s` takes a zero time; a negative one returns `EINVAL` instead of calling the invalid-parameter handler, which ends the program by default), 815330fa9a (`_commit` on a closed descriptor sets `errno`), 38303d0d8d (a child inherits a descriptor's at-EOF and read-newline state), d8e85ca62a (the UCRT's `tmpnam()` names are full paths in the temporary folder, not the drive root, which a program on a read-only drive could not write), 8571f65844 and 9514f099f3 (`strftime`'s `%O`, passed along by msvcp140's `time_put`) |
| Other | b7643150b1 (`_wassert` ends through `abort()`), 19b112a917 (`time_put<>`'s RTTI names) |

Left out: 53cdeec659 makes `abort()` raise a non-continuable exception when `_CALL_REPORTFAULT` is set, and it is set by default, so
every `abort()` would start the crash handler instead of ending the process quietly; traces and refactors.
`tests/host/check-silverspot-wine-crt-fixes.py` checks the wiring and both put-backs, and with a Wine tree applies the script after the
earlier patches, twice, and with a moved anchor.

## Done: thirteen fixes for win32u (tenth batch, 2026-12-09)
win32u is the unix side of user32 and gdi32, built for iOS, so every game gets these, 32-bit and 64-bit. Seven are upstream commits
from 11.5 to 12.0-rc1 without a Wine-Bug line that `tools/patch-wine-upstream-win32u-fixes.py` applies to the tree before
`build/win32u-unix/build.sh` compiles it (25 hunks, rebuilt against the tree at that step; game-fixes changes three of the files first,
and `tools/patch-wine-enumfonts-facename.py` still applies to font.c after it). The files are put back after the i386 farm. Six more go
into BCD's iOS copies, which this tree does not build, edited in the repository. Built here: the seven tree files compiled as win32u's
unix side for x86-64 with the pinned tree's flags, without a warning before or after; `class_ios.c` and `defwnd_ios.c` syntax-checked the
same way without an error; `sysparams_ios.c` fails that check on its iOS-only globals before and after alike, so the iOS build in CI is
its real compile.

| Where | Commits |
|---|---|
| Tree | 8bbb829c72 (`UpdateLayeredWindow` with the window's own DC as the source deadlocked), e93c13bec0 (window-icon bitmaps were left for the driver to delete; iOS's driver has no `SetWindowIcons`, so every `WM_SETICON` leaked two to four GDI handles), eb3bde5485 (halftone `StretchBlt` in 32.32 fixed point instead of floats: upstream measured 18% faster on x86 with no visual change, and floats cost more under the emulator), 8cfb78cb0e (`SetMenuItemInfo` refuses a checkmark handle that is not a bitmap), 702e44767a (the US keyboard table's `bMaxVSCtoVK` one past its array), b4622e972d (`get_locale_data()` read the wrong locale), 0405e200e2 (`WGL_RENDERER_VERSION_WINE` returned three bytes of the version) |
| `build/win32u-unix/class_ios.c` | 27aad48fa8 (registering and unregistering one class from two threads deadlocked; upstream: a program failed to start now and then), f7fed8d7d5 (`NtUserGetClassInfoEx` left the user lock held when the class's shared data was gone, which hangs every later window call; ported by hand, BCD's copy checks `menu_name` for NULL on the line between), 3e132b3cbb (`NtUserGetAtomName`'s buffer has room for the terminator) |
| `build/win32u-unix/defwnd_ios.c` | d36039e588 (`WM_PRINT` excludes a child's whole rectangle from the parent's non-client area), e93c13bec0's other half |
| `build/win32u-unix/sysparams_ios.c` | da3b638c85 (`VendorId` and `DeviceId` in the DirectX key are whole DWORDs, not two bytes) |

Left out: e45f9ad9bd (X11 drag and drop), 98243d5be9 (restores a check the pin never lost), a755cb30cf, 9d12d135ad, f90e1febde and
0fd66c4ffe (their context is not in the pin), the OpenGL and Vulkan reworks (BCD's iOS drivers), traces and refactors.
`tests/host/check-silverspot-wine-win32u-fixes.py` checks the wiring, the put-back and the iOS copies, and with a Wine tree applies the
script after game-fixes, twice, with the font.c patch after it, and with a moved anchor.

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
