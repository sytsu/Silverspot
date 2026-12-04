<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-04): brief C2 research, read from the FEX tree in this repository. -->
# Code maps and Prepare (brief C2, research)

## What the FEX in this repository already has

The vendored `FEX/` (BCD's fork) already carries FEX's code-map and code-cache work:

- Options `EnableCodeCachingWIP`, `EnableLazyCodeCachingWIP` and `EnableCodeCacheValidation`
  (`FEXCore/Source/Interface/Config/Config.json.in`), all off by default.
- `FEXCore/include/FEXCore/Core/CodeCache.h`: `CodeMap`, `CodeMapWriter`, `ParseCodeMap`.
- Windows (ARM64EC and WOW64), `Source/Windows/Common/ImageTracker.cpp`: with code caching on, loading the main image opens
  `<cache dir>codemap\new\<ID>.<time>.bin` and looks for compiled images in `<cache dir>cache\<ID>`. The step that would put a
  loaded section's cached code to use is still `// TODO: CodeCache::EnableLoadedSection` here, so on Windows this tree records maps
  but does not run code from a cache.

So C1's rebase is what makes cached code usable; C2's first half (write a map on the first real start) only needs the option.

## What a map holds

A stream of `Entry { FileId (u64), BlockOffset (u32) }` records, with two reserved markers:

- `SetExecutableFileId`: which module is the main program.
- `LoadExternalLibrary`: a `FileId` and the library's path, written absolute at run time; the format allows paths relative to the
  program or prefixed `WINE/`, `WINEPREFIX/` or `SLR/`.

`FileId` (`ImageTracker.cpp`, `ComputeCodeMapId`) is an XXH3 hash of the module's file name, its PE `TimeDateStamp` and
`SizeOfImage`. Nothing in a map depends on the device, the user or where memory landed: entries are offsets inside a module.

## Findings

1. A map is module identities plus block offsets. Two players on the same Steam build of a game produce maps with the same
   `FileId`s, so a shared map per Steam build ID is technically sound. The absolute library paths would need rewriting to the
   `WINEPREFIX/` form before sharing (they include the device's container path).
2. The code compiled from a map depends on the host (`HostFeatures`, multiblock: the `-nomb` suffix) and on FEX's cache format,
   so only maps could be shared, never caches.
3. Prepare from a map (no game start) needs an offline compiler that runs inside the app's process (iOS has no separate
   process for it) and writes into JIT memory through `JITAllocator.c`, as C1 step 2 requires.

## Plan (after C1)

1. Turn on map writing only (`EnableCodeCachingWIP` with the cache directory under Application Support/Silverspot) for the
   first real start; size and count the maps on a device.
2. Prepare: when `codemap/<ID>` exists for the installed build, compile offline under the continued-processing task
   (`SilverspotPrepareTask.swift`); otherwise run the game as today.
3. Shared maps: build nothing until the above works on a device.
