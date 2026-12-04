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

Same results for every pair of words: `(a*b + 2^14) >> 15` both ways (`tests/host/check-silverspot-fex-upstream.py` compares them).
Used by video decoders, audio mixers and some engines' skinning; upstream saw up to 2x in code that leans on it. The IR op numbers move,
so the translation cache starts empty after this build (its files are keyed by the build's date and time anyway).

## Done, opt-in: inline SSE4.2 string instructions (FEX-2609, 638329278)
`tools/patch-fex-ios-upstream-pcmpxstrx.py` applies `tools/fex-upstream/638329278-pcmpxstrx.patch` (upstream's change minus its
unit-test JSON) after the PMULHRSW patch. PCMPESTRI/M and PCMPISTRI/M become inline vector code (new IR op `VUCMPGT`, a byte-index
constant) instead of a call into `VPCMP?STRX`'s C++ helper. Upstream's microbenchmark: about 10x per instruction. The old dispatcher
body is kept as `SilverspotPCMPXSTRXHelperOpImpl` and stays in use unless `MADEIRA_FEX_PCMPX_INLINE=1` (catalog
`env.MADEIRA_FEX_PCMPX_INLINE`, default off). Try it on a game that parses a lot of text at load (JSON/XML configs, Unity/Unreal
asset tables) and compare the launch timeline's load stage with it on and off. One adaptation: the pinned FEX's `VAnd`/`VOr`/...
still take an element size (upstream dropped it later); the patcher passes `OpSize::i8Bit`, which bitwise ops ignore.

## Done, opt-in: inline 128-bit divide (FEX-2611, 9f7913edb + 01b344b44)
`tools/patch-fex-ios-upstream-divllu.py` splices `tools/fex-upstream/divllu-FEX-2611.1.cpp` (upstream's `EmitDivllu` and the two
long-divide blocks, verbatim) into `JIT/ALUOps.cpp`. A 64-bit `DIV`/`IDIV` with RDX not zero (or not RAX's sign) called
`LUDIVHandler`/`LDIVHandler`; with `MADEIRA_FEX_INLINE_DIV=1` (catalog `env.MADEIRA_FEX_INLINE_DIV`, default off) it is Knuth long
division inline instead (upstream: about 4x on that path). Divides that fit in 64 bits were one instruction already. Upstream's
removal of the helpers is not taken, so the off state is the old code byte for byte.

## Not done, and why
| Upstream | What | Why not here |
|---|---|---|
| FEX-2611.1 rebase | everything since 2607, the on-disk code cache | BCD's overlays edit the same files (Module.cpp, the JIT, the dispatcher, the code cache); a rebase means porting about 40 patches and BCD's alias table and re-testing on a device. Silverspot's own cache (`patch-fex-ios-ircache.py`) covers starts in the meantime. |
| 179b4423a | Wine SMC: NtReadFile into code | does not apply: BCD's `patch-fex-ios-launcher-smc.py` and `smc-store-fastpath` rework the same path |
| 6734c9ed3, c9c5a75b7 | SharedCodeBufferManager JIT lock | does not apply: BCD's iOS JIT (one dual-mapped region, `IosJitAlias.cpp`) replaces the buffer manager it changes |
| 6f29dfcbb | wraparound check in `CheckRangeExecutable` | applies; a guard for a range that wraps past the top of the address space, left for the rebase |
| 1bab28dad | lock-free bitset | applies, but only feeds the JIT-lock change above |
| e7a190420, c4a5ac892, 5ec147109 | SHA256RNDS2 peephole, 256-bit VMOVMSKPD, VPCMPEQD+VGATHERDPS | do not apply cleanly; AVX paths are off by default here anyway |
| x87StackOptimizationPass series | x87 tag-word fixes | do not apply: BCD's x87 exact-int64 work edits the same pass |

**Next, when a rebase is worth it:** take FEX-2611.1, re-apply the overlays in `build-xtajit64.sh`'s order one at a time with their
`tests/host/check-fex-*.py`, then drop `patch-fex-ios-upstream-pmulhrsw.py` (it refuses to apply once `VRSHRN` is in the tree and says so).
