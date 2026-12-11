<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# Native builds of open-source middleware (roadmap N2)

Not tried on a device. The wineserver side is checked on the host against synthetic DLLs and against the real ARM64EC builds
(`tests/host/check-silverspot-dll-compat.py`). The libraries build with llvm-mingw for `arm64ec-w64-mingw32`
(`build/arm64ec-middleware/build.sh`). Off unless asked for: `env.MADEIRA_DLL_COMPAT = 1`, or `experimental-speed = 1` in `bcd.cfg`.

## What it does

Many games ship open-source libraries as x64 DLLs, and FEX emulates every instruction in them. Silverspot builds the same libraries
as ARM64EC: native ARM64 code that x64 code can call directly. When a game maps its copy, the wineserver maps Silverspot's build
in its place. This is the same mechanism `luajit_compat.c` uses for LÖVE's LuaJIT. The game's files on disk are never changed.

| Library | Licence | File here | Also replaces |
| --- | --- | --- | --- |
| SDL2 2.30.9 | zlib | `SDL2.dll` | |
| OpenAL Soft 1.24.1 | LGPL-2.1+ | `OpenAL32.dll` | `soft_oal.dll` |
| FAudio 24.11 | zlib | `FAudio.dll` (imports the SDL2 above) | |
| zlib 1.3.1 | zlib | `zlib1.dll` | |

The libraries go in `compat/arm64ec/` in the app bundle, with `manifest.txt`. Their licences go in `licenses/`. CI builds them once per
version of the build script and caches them.

## When a copy is replaced (`build/wineserver/dll_compat.c`)

Every condition must hold, or the game's copy is left as it is and `[dll-compat]` says why (once per library):

1. The session allows it: `MADEIRA_DLL_COMPAT=1` (any library in the manifest) or a comma list such as `SDL2.dll,zlib1.dll`.
2. The image is a plain x64 DLL. An ARM64EC or ARM64X DLL is native already.
3. The name in its export directory is a name in the manifest, in any case. A renamed file is still found; a different library under
   a known file name is not.
4. It has a file version with the same major version as the build here, and is not newer than it.
5. Every name it exports, the build here exports too, and it exports nothing by ordinal only.

Example log lines:

    [dll-compat] SDL2.dll 2.0.22.0 mapped as ARM64EC SDL2.dll 2.30.9.0 (612 exports covered)
    [dll-compat] OpenAL32.dll left as the game's x64 copy: it is version 6.14.357.24; the build here is 1.24.1.0

The second line is Creative's OpenAL router, which is not OpenAL Soft: refused by its version.

## Building

    LLVM_MINGW_BIN=/path/to/llvm-mingw/bin bash build/arm64ec-middleware/build.sh

Under ARM64EC, clang defines `__x86_64__`, so each library would otherwise take its x86 paths (inline assembly, cpuid, SSE). The
script rewrites those tests in the libraries' own sources so they skip ARM64EC, and the portable C paths are built. libc++ is linked
statically, so OpenAL Soft needs no extra DLL. The script refuses any DLL that is not ARM64EC or that imports something no DLL here
provides.

Every CMake configure passes `-DCMAKE_POLICY_VERSION_MINIMUM=3.5`: FAudio 24.11 asks for CMake 2.8.12, which CMake 4 refuses.
The first whole IPA build (v0.1.1000.59, 2026-12-11) stopped there and shipped none of these DLLs; the build step is allowed to
fail, so look for `app/Madeira/compat/arm64ec/manifest.txt` in the build's log to know whether a build has them.

## Steps for Liz

1. Pick a 64-bit game that ships `SDL2.dll`, `OpenAL32.dll`/`soft_oal.dll`, `FAudio.dll` or `zlib1.dll` (the game page's Engine row
   lists open-source libraries E1 found). FNA games usually ship SDL2 and FAudio.
2. Add `env.MADEIRA_DLL_COMPAT = 1` to its settings. Start it and play a few minutes.
3. In the log, look for `[dll-compat] ... mapped as ARM64EC`. Check sound, input and the window.
4. Compare with a start without the line using `tools/silverspot-bench.py`.
5. To narrow a problem down, allow one library at a time: `env.MADEIRA_DLL_COMPAT = SDL2.dll`.

## Falling back by itself (`app/Madeira/SilverspotDLLCompat.swift`, 2026-12-08)

When `experimental-speed = 1` allowed the middleware (no `env.MADEIRA_DLL_COMPAT` line in the game's settings or `bcd.cfg`), and the
log shows at least one library mapped as ARM64EC, a start that crashes or ends by itself before its first frame falls back: that
game's next starts keep its own x64 copies, and the log says

    [dll-compat] Celeste: a start with native FAudio.dll, SDL2.dll crashed (c0000005); its next start keeps the game's own x64 libraries
    [dll-compat] Celeste: the game's own x64 libraries this start (fell back: a start with native FAudio.dll, SDL2.dll crashed (c0000005), 8 Dec 2026)

The game page's Faster starts section then offers "Try native middleware again". An `env.MADEIRA_DLL_COMPAT` line is the player's own
choice and never falls back; nor does a start where nothing was mapped, or one the player quit. Checked by
`tests/host/check-silverspot-dll-compat-fallback.py` (the pure rules run under `swiftc` on macOS).

## Limits

- Not tried on a device. Calls between the game's emulated x64 code and a native library cross Wine's ARM64EC thunks. A chatty
  boundary, such as per-sample audio callbacks, may gain less than expected. The roadmap's advice is to swap whole clusters (N7).
- A library's struct layouts must match across versions. Its own ABI promise covers that: SDL2 and zlib within a major version,
  OpenAL Soft's stable AL/ALC API, and FAudio within a year's releases (its major version is the year). A copy built from a fork
  with the same exports is not detected.
- The fall back (below) needs the `[dll-compat] ... mapped as ARM64EC` line in the start's log. The wineserver writes it once per library
  per wineserver; a second game in the same app run that maps a library the first one mapped is not watched, so it does not fall back.
- Not built yet: libogg and libvorbis (games ship them under many names, such as `libogg-0.dll` and `ogg.dll`, which import each
  other by those names), FNA3D (MojoShader and a graphics backend), and PhysFS (LÖVE links it statically). SDL3 and 32-bit games
  are not covered: a 32-bit game has no ARM64EC side.
