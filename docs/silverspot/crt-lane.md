<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# The native C runtime lane (roadmap N1)

Not tried on a device. Checked on the host (`tests/host/check-silverspot-crt-lane.py`; its Swift part runs in macOS CI).
Off unless asked for: `crt = builtin` in a game's settings, or `experimental-speed = 1` in `bcd.cfg`.

## What it changes

A 64-bit game normally gets Microsoft's x64 C++ runtime from `vc_redist.x64.exe`: `WineProcessBridge.m` links concrt140,
msvcp140_1/_2, vcomp140 and the others into its system32. Their `memcpy`, string, math and allocation code then runs through FEX.
vcruntime140 and msvcp140 are already Wine's ARM64EC builtins, because of the exception-path exemptions in the bridge.

BCD already has a per-game switch that keeps all of them Wine's: the game page's "Wine's C++ runtime" (`MADEIRA_WINE_VCRT=1`). With it
on, the whole C runtime runs as native ARM64 code. This lane sets the same variable by rule, so no bridge code changes:

| `crt` (game file, else `bcd.cfg`) | Lane |
| --- | --- |
| `builtin` | Wine's ARM64EC runtime, native |
| `native` | Microsoft's x64 runtime, emulated (as before) |
| unset / `auto` | builtin with `experimental-speed = 1`, or when the game's engine family (E1) is in `passedFamilies`; else native |

The game page's own switch always wins and never falls back. 32-bit games are not affected: Wine's i386 runtime is x86 code either way.

## Fallback

A start on the lane (chosen by rule) that crashes, or that ends by itself before its first frame, is recorded for that game. Its next
start uses Microsoft's runtime again. The log shows:

    [crt-lane] Some Game: Wine's ARM64EC C runtime (native) because crt = builtin
    [crt-lane] Some Game: a start on it crashed (c0000005); its next start uses Microsoft's x64 C runtime again

The game page's Faster starts section shows the lane as "C runtime: Native (Wine's)" or "Emulated (Microsoft's)". After a fallback it
shows "Try Wine's C runtime again" instead.

## Rollout

`SilverspotCRTLane.passedFamilies` is empty. After a device pass for an engine family (E1's family name, for example `unity-mono`), add
that family. Its games then get the builtin lane by default, with the same fallback.

## Steps for Liz

1. Pick a 64-bit game that runs today. Add `crt = builtin` to its settings (or `experimental-speed = 1` to `bcd.cfg`).
2. Start it and play a few minutes. In the log, look for `[crt-lane] ...: Wine's ARM64EC C runtime (native)` and
   `MADEIRA_WINE_VCRT=1: MS VC++ runtime overlay skipped`.
3. Compare the starts with `tools/silverspot-bench.py` (off log against on log). Note FPS and stutter, and the game's engine from its
   page.
4. A crash or a black screen should be followed by `[crt-lane] ... its next start uses Microsoft's x64 C runtime again`, and the next
   start should work as before. Report the game and its engine either way.

## Limits

- Not tried on a device. Wine's ARM64EC msvcp140 and concrt140 are incomplete: a game that calls a function Wine lacks stops with
  `unimplemented function`. That is what the fallback is for.
- The fallback cannot tell a crash in the C runtime from any other crash, so any crash, or an end before the first frame, counts.
  A game that crashes for another reason loses the lane until Try again.
- A copy of the runtime in the game's own folder still loads as Microsoft's x64 copy (Wine's load order prefers a DLL beside the
  program). Overriding those copies is left for N2's DLL table.
