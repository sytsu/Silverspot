<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-09) -->
# Wine's bundled libraries: upstream's newer releases

Wine builds some third-party libraries from its own `libs/` into its Windows modules. The pinned Wine (BCD's fork of 11.4) has the
same `libs/png`, `libs/tiff`, `libs/zlib`, `libs/mpg123`, `libs/lcms2` and `libs/faudio` as upstream's wine-11.4. Upstream Wine
imported newer releases of all six since (commits "<lib>: Import upstream release ..." between 2026-04-01 and 2026-11-07).
`tools/patch-wine-bundled-libs.py` brings them in at build time, no switch.

| Library | Pin | Now | Built into |
|---|---|---|---|
| libpng | 1.6.54 | 1.6.59 | windowscodecs (PNG decode and encode), user32 (PNG icons and cursors) |
| libtiff | 4.7.1 | 4.7.2 | windowscodecs (TIFF) |
| zlib | 1.3.1 | 1.4 | cabinet (CAB archives, installers), dbghelp, opcservices, wininet (compressed HTTP), and libpng and libtiff |
| mpg123 | 1.33.0 | 1.33.7 | l3codeca.acm (the MP3 ACM codec), mp3dmod (the MP3 DMO) |
| Little CMS | 2.17 | 2.20 | mscms (colour management) |
| FAudio | 26.02 | 26.10 | xaudio2_0 to xaudio2_9, x3daudio1_*, xapofx1_*, xactengine2_*/3_* (XAudio2, X3DAudio, XACT: the sound of most DirectX 9 to 11 games) |

## How

Each diff in `tools/wine-libs/` is `git diff --full-index wine-11.4 <upstream> -- libs/<lib>` of upstream Wine: the imported release
as the library ships it, with Wine's glue (its `Makefile.in` and the few lines Wine keeps changed); FAudio's also holds two fixes Wine made in its copy after 26.06 (odd
offsets in mono ADPCM blocks, and a WMA bitrate that was already valid). No file outside `libs/<lib>`
changes and none is added or removed. The script checks each diff's SHA-256, then applies it with `git apply` in the Wine tree; a
diff that does not apply leaves that library as the pin has it, with a warning, and the others still go in. A second run finds them
in and changes nothing. `--verify` only reports.

The workflow runs it with the other Wine source patches, before the i386 farm (WoW64) and the arm64ec extras are built, and puts the
six libraries back after the extra-DLL step, like the other upstream fixes. The i386 farm's cache key hashes the script, which
holds the diffs' SHA-256 values, so a changed diff rebuilds the farm.

zlib 1.4's `LICENSE` has a new year (1995-2026). The bundled copy in `app/Madeira/legal/LICENSES/wine-libs/` has it, and
`tests/host/check-notices.py` (which runs before the patch) accepts a copy that matches Wine's file either as the pin has it or as the
diff leaves it. The other five libraries' licence files did not change.

## What was checked here

- The script applied to an extracted wine-11.4 `libs/` gives a tree identical to upstream Wine's `libs/` for these six libraries; a
  second run reports "already applied".
- The full pinned tree with the upstream fix scripts and this one, built for i386 with llvm-mingw 20260421: windowscodecs, user32,
  l3codeca.acm, mp3dmod, mscms, cabinet, dbghelp, opcservices, wininet, xaudio2_0, xaudio2_7, xaudio2_8, xaudio2_9, x3daudio1_7,
  xapofx1_5 and xactengine3_7 link, with no error and no warning.
- All 118 C files of the six libraries compiled for arm64ec (`-target arm64ec-windows`) with the same llvm-mingw and the exact
  command lines Wine's makefile gives them: no error, no warning.
- `tests/host/check-silverspot-wine-libs.py` checks the diffs, the wiring, the licence copy and the notices, and runs the script in a
  copy of `wine/libs` (or `MADEIRA_WINE_LIBS_TREE`) when a Wine tree is at hand.

## Honest limits

- Not tried on a device and no game was run with it. The reason to take these releases is that upstream Wine did, after its own
  tests; Silverspot did not review each library's change log line by line.
- It reaches the modules built from source in this workflow: the i386 farm's 32-bit DLLs and the arm64ec extras (cabinet, xaudio2_0 to
  xaudio2_9, x3daudio1_0 to 1_6, xapofx1_1 to 1_4, and mscms, which is opt-in). The 64-bit Wine DLLs that BCD commits prebuilt (windowscodecs, user32, dbghelp and wininet in `arm64ec-windows` and
  `aarch64-windows`, and `X3DAudio1_7.dll` and `XAPOFX1_5.dll` in `arm64ec-windows`, which the extra-DLL step never rebuilds) keep the libraries they were built with until they are rebuilt.
- zlib 1.4 is a new minor release; upstream Wine builds the same modules against it.
- If a later BCD pin already has some of these releases, the script finds them in (or warns and leaves them), and the diffs should
  then be dropped.
