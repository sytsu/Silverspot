<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-04): brief C1, FEX against upstream. -->
# FEX and upstream (brief C1)

**Pin:** BCD's FEX submodule at `c2c6997` (BCD's fork of FEX-2607 plus its iOS work). Built by `tools/build-xtajit64.sh` (ARM64EC,
64-bit games) and `tools/build-xtajit-wow64.sh` (32-bit games), each applying about 40 `tools/patch-fex-ios-*.py` overlays first.

## Done: upstream's PMULHRSW (FEX-2609, 61d94ac11)
`tools/patch-fex-ios-upstream-pmulhrsw.py`, run by both builds, restored after them:
- `IR.json`: `VRSHRN` and `VRSHRNPair` (rounding shift right and narrow; one vector, or a pair into one register).
- `JIT/VectorOps.cpp`: their lowering, `rshrn` / `rshrn2` (and SVE-256 `rshrnb` + `uzp1`).
- `OpcodeDispatcher/Vector.cpp`: `PMULHRSWOpImpl` = `VSMull(2)` then `VRSHRN(Pair) #15`. Before: shift right 14, add a vector of ones,
  shift right 1 and narrow (a constant load too).

Same results for every pair of words: `(a*b + 2^14) >> 15` both ways (`tests/host/check-silverspot-fex-pmulhrsw.py` compares them).
Used by video decoders, audio mixers and some engines' skinning; upstream saw up to 2x in code that leans on it. The IR op numbers move,
so the translation cache starts empty after this build (its files are keyed by the build's date and time anyway).

## Not done, and why
| Upstream | What | Why not here |
|---|---|---|
| FEX-2611.1 rebase | everything since 2607, the on-disk code cache | BCD's overlays edit the same files (Module.cpp, the JIT, the dispatcher, the code cache); a rebase means porting about 40 patches and BCD's alias table and re-testing on a device. Silverspot's own cache (`patch-fex-ios-ircache.py`) covers starts in the meantime. |
| 179b4423a | Wine SMC: NtReadFile into code | does not apply: BCD's `patch-fex-ios-launcher-smc.py` and `smc-store-fastpath` rework the same path |
| 6734c9ed3, c9c5a75b7 | SharedCodeBufferManager JIT lock | does not apply: BCD's iOS JIT (one dual-mapped region, `IosJitAlias.cpp`) replaces the buffer manager it changes |
| 6f29dfcbb | wraparound check in `CheckRangeExecutable` | applies; a guard for a range that wraps past the top of the address space, left for the rebase |
| 1bab28dad | lock-free bitset | applies, but only feeds the JIT-lock change above |

**Next, when a rebase is worth it:** take FEX-2611.1, re-apply the overlays in `build-xtajit64.sh`'s order one at a time with their
`tests/host/check-fex-*.py`, then drop `patch-fex-ios-upstream-pmulhrsw.py` (it refuses to apply once `VRSHRN` is in the tree and says so).
