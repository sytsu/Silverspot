<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# LÖVE on native ARM64EC: spike (roadmap N7, LÖVE lane)

This is a write-up, not a feature: nothing here changes what runs. The roadmap's LÖVE lane, which swaps `love.dll` and
`lua51.dll` together with SDL2 and OpenAL, is blocked on one piece: an ARM64EC LuaJIT. This page records what was checked, what
is ready, and the order of work once that piece exists.

## What was checked (2026-12-06)

- **LuaJIT upstream** (branch v2.1, commit b82d612 of 2026-11-28): no ARM64EC support. There is no `_M_ARM64EC` or `__arm64ec__` in
  `src/`. Building it for `arm64ec-w64-mingw32` selects the x64 interpreter, because clang defines `__x86_64__` under ARM64EC, and
  that interpreter's x86 assembly cannot be assembled for ARM64EC.
- **The ARM64EC port described at FOSDEM 2024** ("Arm64EC: Microsoft's emulation Frankenstein"): its slides describe what such a
  port costs and needs:
  - five general-purpose and sixteen vector registers lost to ARM64EC;
  - FFI calls marshalled between the ARM64 and x64 conventions, interpreted and compiled;
  - FFI callbacks from x64 code as the hard part.

  No published patch set or upstream merge was found.
- **LÖVE 11.5** (tag 11.5) needs on Windows: SDL2, OpenAL, FreeType, libmodplug, libtheora, libvorbis, libogg, zlib, mpg123,
  OpenGL, and LuaJIT or Lua 5.1. PhysFS, Box2D, enet, LuaSocket and lodepng are vendored.

## What is ready

- **E1** identifies LÖVE games and their version (`love.dll` file version, or the fused `.love` archive).
- **N2** builds ARM64EC SDL2, OpenAL Soft and zlib, and maps them over a game's copies after checking versions and exports.
- **The GC64 LuaJIT swap** (`luajit_compat.c`, BCD's) keeps LÖVE games running emulated with an interpreter-only x64 LuaJIT.

## Why not just the libraries, or PUC Lua

- **Swapping only `love.dll`** leaves `lua51.dll` emulated. LÖVE calls the Lua C API on nearly every operation, so each call
  would cross an ARM64EC↔x64 thunk. The roadmap's "swap clusters" rule exists for this case.
- **A PUC Lua 5.1 `lua51.dll` built for ARM64EC** would run, but LÖVE games use LuaJIT's `bit`, `jit` and often `ffi` modules.
  `bit` can be added (LuaBitOp); `ffi` cannot. It could serve only games whose Lua never uses `ffi`. Telling that requires
  scanning the game's `.love` archive, and a miss means a crash in the middle of play.

## Order of work once an ARM64EC LuaJIT exists

1. Build LuaJIT for ARM64EC, interpreter only (`LUAJIT_DISABLE_JIT`) until N0 provides executable memory, with GC64 kept.
2. Build LÖVE 11.5's remaining dependencies with N2's script: FreeType, libogg, libvorbis, libtheora, libmodplug and mpg123. Then
   build `love.dll` at the version E1 detected.
3. Add cluster entries to `dll_compat.c`'s manifest: `love.dll`, `lua51.dll`, `SDL2.dll`, `OpenAL32.dll` and `mpg123.dll`, each
   mapped only when every member is covered. That needs a per-session decision, made from E1's result before Wine starts, rather
   than per image.
4. Device acceptance per the roadmap: one LÖVE game meets Tier A, and the emulated path still works with the lane forced off.

## Not done

- No ARM64EC LuaJIT; nothing for LÖVE is built or mapped. LÖVE games keep running as they do today.
- Not tried on a device (nothing to try).
