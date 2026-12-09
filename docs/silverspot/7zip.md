<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-09) -->
# 7-Zip 26.06

BCD ships 7-Zip's File Manager (`7zFM.exe`) and command-line program (`7z.exe`) as x86-64 Windows programs in the Wine desktop's Start
menu, built by `tools/build-7zip.py` from the tracked source package in `third-party/7zip/`, without the RAR code. BCD took 26.05.
Silverspot moves to 26.06 (2026-11-06).

## What changes

7-Zip's `DOC/src-history.txt` for 26.06: "Improved support for split files created by "split" utility in Linux. Some bugs and
vulnerabilities were fixed." Users open downloaded archives (mods, patches) with these programs, so the archive handlers' fixes matter.
The licence text did not change.

## The source

`7z2606-src.tar.xz` is the release asset of tag 26.06 on the project's GitHub release page (linked from 7-zip.org). 26.05's asset from
that page is byte for byte the tarball BCD tracked, so the source is taken the same way. SHA-256
`a4e374c8f864f51df48c2cfd0e1413ec3b2ea030deae852d6a655402ebb61ac4`, 1567328 bytes.

## The tracked programs

The workflow builds both programs again on every IPA build (a failed build keeps the tracked ones), so the tracked programs are the
fallback. They were rebuilt here for 26.06 with the Linux build of the same llvm-mingw release BCD pins (20260421). Linux's file system is
case-sensitive, so the scratch toolchain got symlinks such as `CommCtrl.h` -> `commctrl.h`; the repository is unchanged by that. The same
setup rebuilt 26.05's programs at exactly the tracked sizes (3053568 and 2434560 bytes), though not byte for byte (the layout differs
between the Linux and macOS toolchain builds).

## Tests

- `tests/host/check-7zip.py` (BCD's, updated): the tarball, the RAR exclusion, the programs, the notices. Passes.
- `tests/host/check-silverspot-7zip-2606.py`: 26.06 only, the source note, both programs are 26.06 builds.
- `tests/host/check-bcd-startmenu.py` and `check-game-setup.py` pass.

## Limits

- The programs were not started here or on a device. They come from the same build recipe as before.
