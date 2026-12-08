<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08): roadmap N5, Unity Mono on native code: spike write-up. -->
# Unity Mono on native code (roadmap N5, spike)

**Verdict: no-go for now.** No prototype was built. This page records what was checked, why the obvious routes do not work, the
one route that might, and the measurement that has to come first.

## What a Unity Mono game runs

A Unity Mono game for Windows ships:
- `UnityPlayer.dll`: the engine, x64 C++;
- `MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll`: Unity's fork of Mono, with the Boehm garbage collector, also x64;
- the game's code as .NET IL (`Assembly-CSharp.dll`, plugins).

At run time Mono compiles the IL to **x64** machine code, and FEX then translates that x64 code to ARM64. So the game's own C# code
is compiled twice on every start, and Mono's call-site patching hits FEX's self-modifying-code handling. BCD's FEX already carries
FEX's Mono-specific handling for that (`MonoHacks`, on by default; the `[mono-cfg]` log line in `InvalidationTracker.cpp`), and
Silverspot's IR cache keys it (`SilverspotIRCache.cpp`).

## What was checked (Unity-Technologies/mono, unity-main, 2026-11-30)

- **Unity's fork already builds for Windows ARM64:** `external/buildscripts/build_runtime_win_arm64.pl` and the `ARM64` platform in
  `msvc/*.vcxproj`. That runtime is pure ARM64 with Mono's ARM64 JIT, made for Unity's own Windows ARM64 player.
- **It cannot be swapped into an x64 game.** The game's process runs x64 code (`UnityPlayer.dll`) and ARM64EC code. Windows' rules,
  which Wine follows, let such a process load x64, ARM64EC and ARM64X libraries, never a pure ARM64 one.
- **There is no ARM64EC support anywhere in the fork** (no `_M_ARM64EC`, no `arm64ec` in the sources or projects).
- **The Windows runtime is built with MSVC projects** (`msvc/mono.sln`). Silverspot's CI has llvm-mingw on macOS, not Visual Studio.
  The fork's autotools path is not used by Unity for Windows, and parts of its headers carry x86 inline assembly
  (`mono/utils/mono-context.h`).

## Routes

| Route | What runs natively | Why not now |
| --- | --- | --- |
| A. Unity's own ARM64 player for the same version | everything | Unity's player is not ours to redistribute. A game that ships one is already caught by N3 (`steam-arm64`). |
| B. An ARM64EC Mono with an **ARM64EC JIT** | the runtime, the GC and the game's C# code | Mono's ARM64 JIT would need an ARM64EC mode: no x13, x14, x23, x24, x28 or v16–v31; every indirect call through `__os_arm64x_dispatch_icall`; exit thunks for each call into x64 code (UnityPlayer's internal calls, P/Invoke); x64-callable entry points for delegates handed to the engine; and its code pages registered as EC code with Wine. That is a new JIT backend, weeks of work, and none of it can be tested without a device. |
| C. An ARM64EC Mono with Mono's **x64 JIT** (hybrid) | the runtime and the GC; the game's C# code stays x64, under FEX | Smaller: the JIT keeps emitting x64, and x64 code calling ARM64EC functions is ordinary ARM64EC traffic. It still needs an ARM64EC build of the fork (MSVC `ARM64EC` platform or a llvm-mingw port), the x86 inline assembly replaced, and thread suspension, stack walking and exceptions checked across mixed frames. It only pays if the runtime and the GC are a large share of the frame. |

Route C is the only candidate, and **whether it pays is not known**: nobody has measured how a Unity Mono game's time splits
between `UnityPlayer.dll`, `mono-2.0-bdwgc.dll` (runtime and GC) and Mono's generated code. M1 can show that translation is the
stutter (`jit`), not where steady-state time goes.

## Gate

Build route C only if a per-module time split on the device shows **at least 15 % of frame time inside `mono-2.0-bdwgc.dll`** for
two Unity Mono games over a 10-minute session. That needs a guest-side profile by module, which Silverspot does not have yet; it is
listed as the next measurement brief.

## Honest limits

- Nothing was built or run. The ARM64EC register and call rules above are Microsoft's documented ABI; how Wine and FEX handle JIT
  code registered as EC code at run time was not tested.
- Unity ships many fork versions (one per Unity release line). Any native build would be per version, like the Godot lane, and a
  game with a custom-built Mono would stay emulated.
- IL2CPP games (the other Unity backend) are native x64 code already; nothing here applies to them. Their speed comes from C3/C4
  (the native cache and AOT Prepare).
