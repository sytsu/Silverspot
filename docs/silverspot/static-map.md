<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# Static block map (roadmap C4c)

C4b compiles a game's code ahead of time, before the first start. It needs a list of where blocks start. This is part 2 of C4c:
that list read from the game's own PE files. Part 1 (maps recorded while playing) and part 3 (shared maps) are not built.

## What it reads

| Source | Images | Notes |
| --- | --- | --- |
| Entry point | all | |
| Exports | all | Forwarders (an address inside the export directory) and data exports (outside executable sections) are left out. |
| TLS callbacks | all | |
| `.pdata` (`RUNTIME_FUNCTION.BeginAddress`) | x64 | Every function that can unwind. Most of an x64 game. |
| CFG function table (`GuardCFFunctionTable`) | x86, x64 | Every indirect-call target when the game was linked with `/guard:cf`. The entry stride comes from `GuardFlags`. |
| Relocation targets (`HIGHLOW`) | x86 | Function pointers, vtables, jump-table cases. Kept only when they look like code (below). |
| Call targets (descent) | x86 | From every start, a bounded walk follows branches and records direct `call` targets that look like code. |

Only addresses inside executable sections count. "Looks like code" means the first straight run (to a return or a jump, 32
instructions at most) decodes, does not start with zeros or a trap, and every relocation inside it falls on a 32-bit
displacement or immediate. That last rule drops jump tables inside `.text`: their first bytes are relocations. Bytes the small
x86 decoder does not know end a path; they are never guessed past. FEX's frontend also refuses what does not decode when C4b
compiles it.

Return sites and branch targets are not listed: FEX's multiblock already enters at them when it compiles the function
(`Frontend.cpp` adds the instruction after a `call` as an entry point).

## Order

The main EXE first (the one Prepare starts, or the largest `.exe`), then the DLLs most modules in the folder import, larger
first among equals, then by path. Only the game's folder is read (depth 6, 4096 files, 512 MB a file), so Wine's own modules,
which are native already, are never in it. A game's own copy of a system DLL (for example `d3dx9_43.dll`) is listed even when
Wine loads its builtin instead; C4b spends time on it for nothing. There is no budget: C4b stops on storage (C3's free-space
floor) or when the player interrupts.

## The map file

```
# silverspot-static-map v1
module main.exe 32 16384 10
1000 1100 1200 1310 1320 1500 1600 1700 1710 1900
```

Per module: path relative to the game folder, 64 or 32, image size, count, then hex RVAs, 16 a line. No game bytes are in it.

## Host tool

```
c++ -std=c++17 -O2 -Ibuild/silverspot-aot tools/silverspot-static-map.cpp build/silverspot-aot/SilverspotStaticMap.cpp -o static-map
./static-map <game folder> [main.exe]   # the map, modules in order
./static-map --file <pe> --list         # one file: counts by source and every start
```

## Checks

`tests/host/check-silverspot-static-map.py` builds PE files and checks the starts found for each source, that jump tables,
zeros, undecodable bytes, data exports, forwarders and 64-bit relocation entries are not starts, the folder order, the file
format, and 834 truncated or byte-flipped files read under the address and undefined-behaviour sanitizers. On real 32-bit
programs (Python's launchers, a clipboard tool), every start the descent found lies on an instruction boundary, or on a case
label that `llvm-objdump`'s linear sweep missed because a jump table came before it.

## Limits

- Not tried on a device or on a real game. Nothing in the app calls it yet; C4b will.
- 32-bit code reached only through computed addresses (no relocation, no CFG, no direct call) is not found. Recorded maps
  (part 1) cover that.
- Code a game generates while running (.NET, Mono, LuaJIT, DRM) is not in any PE file.
- The x86 decoder skips 16-bit addressing, far transfers and VEX; a path ends there.
