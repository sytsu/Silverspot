<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08) -->
# Translated code kept across app updates

The translation cache (`build/fex-ircache/SilverspotIRCache.cpp`) keeps each game's translated x86 code in a file. The file's name
is a hash of everything that changes how FEX translates: the FEX build, its options, the host's features, and the FEX
environment variables. Its native tier (`native-cache.md`) keys its records by the same hash.

## What changed

Until now, the "FEX build" part was the module's compile time (`__DATE__ __TIME__`). The IPA workflow compiles FEX again on every
build, and BCD's auto-sync rebuilds often. So every app update gave every game a new, empty file, even when FEX had not changed.
The old files stayed on disk until the cache's own clean-up removed them.

Each FEX build now runs `tools/silverspot-fex-source-id.py` after its last patch. The script writes `SilverspotSourceId.h` beside the
cache, holding a SHA-256 over:

- FEX's commit, and every submodule's commit (`git submodule status --recursive`);
- the patched tree's diff, including inside submodules (`git diff HEAD --submodule=diff`);
- every untracked file the patches add, in FEX and its submodules, by content. Build directories and logs (`build*`) and the
  header itself are left out;
- the compiler's and CMake's `--version`;
- the build script that runs it (`tools/build-xtajit64.sh` or `tools/build-xtajit-wow64.sh`), which holds the CMake flags.

With `SILVERSPOT_FEX_IRCACHE_SOURCE=1`, the cache mixes in that hash instead of the compile time. The module's own load address,
FEX's options, the host features and the environment names are still mixed in as before. An app update that rebuilt the same FEX
with the same patches and toolchain picks the same file, so the game starts with everything it had already translated.

The `[ircache]` line ends in `(by source: kept across app updates)` or `(by build)`.

## Switch

`env.SILVERSPOT_FEX_IRCACHE_SOURCE` (catalog, Silverspot):

| Value | Meaning |
|---|---|
| empty | Automatic: on with `experimental-speed = 1`, else off. |
| `1` | By source. |
| `0` | By build: a new file for each build, as before. |

An env line in bcd.cfg or the game's own settings wins over experimental-speed. A build without the header (the script failed, or a
local build that skipped it) always uses the compile time, whatever the switch says.

## Honest limits

- **Not tried on a device yet.** Tested with `tests/host/check-silverspot-cache-identity.py`, and the header is compiled into both
  FEX modules by `silverspot-fex.yml`. Check on a device by playing a game, installing an IPA built from the same FEX, playing
  again, and comparing the second start's `[ircache] ... reused` count with the first start's.
- **The hash covers the sources, not the binary.** Two builds of the same sources with the same compiler should produce the same
  code; clang is deterministic for the same input. Anything that changes the compiled code without changing a hashed input would
  reuse translations made by a different module. That would mean a change in the environment the IPA build runs in, such as a
  different system header or a CMake module outside FEX. The module's address is still mixed in, so a module the loader placed
  elsewhere starts over. If in doubt, `0` keeps the old behaviour.
- **A Silverspot patch change starts over.** Any patch script that changes FEX's tree, even only a comment, gives a new hash. This
  is deliberate: the script cannot tell which changes affect translation.
- **The 64-bit and 32-bit modules get different hashes.** Their trees and scripts differ, and their files were already apart
  (`x64-` and `x86-`).
- **The IPA build itself is unchanged.** It still compiles FEX every time. Only the cache's choice of file changes.
