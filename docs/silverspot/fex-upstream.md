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

## Done, opt-in: two FEX-2612 changes (604f0188f, ba800514b)
`tools/patch-fex-ios-upstream-2612.py`, after the inline divide in both builds (the 64-bit one before the exit pool, which stays
last), its three files restored with the rest. Each part has its own switch, read once per program, default off:
- `MADEIRA_FEX_SHUFPS_SAME=1` (catalog `env.MADEIRA_FEX_SHUFPS_SAME`): `SHUFPS xmm, xmm, imm` with both sources the same register is
  lowered like `PSHUFD` (`Single128Bit4ByteVectorShuffle`): one `DUP` for a broadcast instead of `DUP` + `DUP` + `ZIP1`, and one
  table register instead of two on the `TBL` fallback. MSVC writes float shuffles this way; upstream counted 6,554 such SHUFPS in
  one game's executable, its skeleton transform a hot block. Same results for every immediate (the check compares all 256), so
  translation-cache entries from either state stay correct. Off: `SHUFOpImpl` as before.
- `MADEIRA_FEX_RESERVE_UNTRACKED=1` (catalog `env.MADEIRA_FEX_RESERVE_UNTRACKED`): `NotifyMemoryAlloc` (ARM64EC) and
  `BTCpuNotifyMemoryAlloc` (WOW64) stop reporting a `MEM_RESERVE` without `MEM_COMMIT` to the invalidation tracker; nothing can run
  from reserved memory, and the commit that follows is reported as before. Fewer tracker passes when .NET, Unity or Unreal reserve
  their heaps. The switch is read in `ProcessInit` / `BTCpuProcessInit` right after `InitCRTProcess()`, never inside the hook (a
  `getenv` there could wait on the CRT's lock from inside an allocation). Off: every allocation reported as before.

**Limits:** neither is measured on a device. The SHUFPS gain is per instruction, so it shows only where a hot loop is SHUFPS-heavy
(skinning, matrix maths); try it with a frame-time capture on such a game. The reserve change saves tracker work at load, not per
frame.

## Done: the range wraparound guard (6f29dfcbb, Frontend.cpp part)
`tools/patch-fex-ios-upstream-range-wrap.py` makes `Decoder::CheckRangeExecutable` return false when `Address + Size` wraps past the
top of the address space. Before, a block start just below the top made the sum small, the range test passed, and the decoder read
bytes that were not the guest's. There is no switch, because nothing changes for a range that does not wrap. Upstream's Linux
signal test is not taken. Both FEX builds apply it after the FEX-2612 changes.

## Done: INT 0x81 in 32-bit code (63ff922e7)
`tools/patch-fex-ios-upstream-int81.py` answers `INT 0x81` (Windows' counter read on ARM64) in 32-bit code too: the counter goes to
EDX:EAX, the low half in EAX. The pinned FEX answered it only in ARM64EC code and raised a general-protection fault in a 32-bit
process. There is no switch. Nothing in the shipped 32-bit Wine executes it unless `env.SILVERSPOT_QPC32 = 1` (see `qpc32.md`).
Both FEX builds apply it after the range guard.

## Done: twenty-four upstream bug fixes (after FEX-2607)
`tools/patch-fex-ios-upstream-fixes.py` carries 38 hunks from 24 upstream commits, code verbatim, with no switch. Its docstring lists
each commit and what it fixes.

| Area | Commits |
|---|---|
| Instruction results | 3d65c030a (32-bit CMPXCHG, EAX destination), 4d7890142 (MOVD with 0x66), fe08b9684 (CVTTSS2SI with 0x66), 54263bb5a (32-bit MulH), 655102fc7 (PDEP overlap), 6646a5cc7 (SHLD by 16, carry flag), 635befb4c (32-bit BLSMSK/BLSR, carry flag), 6ebcf6545 (f64 to i32 without SVE), 613e9ef70 (FPCR rounding bits), 5080c6ffc (unaligned indexed context access), 8ed4c52d5 (MMX state on a same-register MOVQ), 34a87cc94 (register-form LEA faults) |
| Exceptions | 85efb47a3 (`INT 3`, two-byte form, is a breakpoint), ea67665bb (`INT 0x2C` is an assertion failure), cf2f831ad (an assert inside FEX ends the process) |
| CPUID | b9fc587ac (per-CPU table clamp), eb7a9f233 (HTT and MaximumProcessors), 65da98d64 (ApicIdSize), 849d60253 (MIDR walk) |
| Other | 852e93aa7 (forced-TSO end iterator), 9e26c5764 (x87 stack pass validity), 517a1836e (ARM64EC ThreadTerm context), f5ae88859 (`SetFilePointerEx(FILE_END)`), 9e8e87bbb (telemetry store-exclusive) |

Both FEX builds apply it after the INT 0x81 port; the ARM64EC build applies it before the exit pool. Each build restores the files
it touches. Left out:
- 9d18ecc5c: it makes RDTSCP an unimplemented op under Wine while CPUID still advertises it.
- 7d0cf9b16: no effect here, because iOS has its own `FEX_IOS_HOST` path.
- b5660c8a9: it fixes the Linux path of the ProcessorID op; a Windows build stops before that path.
- 21b8f8e20, e4e45bcc5, 7236c2bf0: x87 stack pass changes. BCD's x87-exact changes rework the same code, so they do not apply as they are.
- 8e6060827: SWAPGS in 32-bit code, which a game cannot use.
- 38c9f14db: no change to the generated code.
- b21a8dafa: its new text contains the old, so the port could not tell it was applied.
- 35bc50206: a refactor.
- 6646a5cc7's unit-test data.

eb7a9f233 sets CPUID's HTT bit, and Windows' processor count now follows the reported core count. A game that sizes its thread pool
from either may start more threads than before. Not tried on a device.

## Not done, and why
| Upstream | What | Why not here |
|---|---|---|
| FEX-2611.1 rebase | everything since 2607, the on-disk code cache | BCD's overlays edit the same files (Module.cpp, the JIT, the dispatcher, the code cache); a rebase means porting about 40 patches and BCD's alias table and re-testing on a device. Silverspot's own cache (`patch-fex-ios-ircache.py`) covers starts in the meantime. |
| 179b4423a | Wine SMC: NtReadFile into code | does not apply: BCD's `patch-fex-ios-launcher-smc.py` and `smc-store-fastpath` rework the same path |
| 6734c9ed3, c9c5a75b7 | SharedCodeBufferManager JIT lock | does not apply: BCD's iOS JIT (one dual-mapped region, `IosJitAlias.cpp`) replaces the buffer manager it changes |
| 1bab28dad | lock-free bitset | applies, but only feeds the JIT-lock change above |
| e7a190420, c4a5ac892, 5ec147109 | SHA256RNDS2 peephole, 256-bit VMOVMSKPD, VPCMPEQD+VGATHERDPS | do not apply cleanly; AVX paths are off by default here anyway |
| 5f8b5d670 (FEX-2612) | SHA-1 peepholes (SHA1RNDS4 and friends) | the same dispatcher code as the SHA256 peephole, which does not apply cleanly; SHA instructions are rare in games outside DRM/hashing at load |
| 502a1900e | syscall return through the L1 lookup | fixes a regression from upstream #5978, which the pinned FEX does not have |
| 503968891 (FEX-2612) | 8 MB of 32-bit address space returned | the Linux allocator path (jemalloc, FEXInterpreter); the Windows builds here use rpmalloc and WOW64's own layout |
| DiskCache series (#5832 on) | upstream's on-disk code cache | BCD's `patch-fex-ios-ircache.py` (and Silverspot's native tier) is the cache here; the two would key and store differently |
| x87StackOptimizationPass series | x87 tag-word fixes | do not apply: BCD's x87 exact-int64 work edits the same pass |
| 74270a77e (after FEX-2612) | WOW64: the JIT context is locked while the ThreadCreationMutex is held, so Wine's cooperative suspend cannot leave it locked | it is written for upstream's cooperative suspend (`InSimulation`, `SuspendDoorbell`), which the pinned FEX does not have: its WOW64 module pauses threads through the control word's `PAUSED` and `IN_JIT` bits, and the pinned Wine never calls `BTCpuSuspendLocalThread` |

**Next, when a rebase is worth it:** take FEX-2611.1, re-apply the overlays in `build-xtajit64.sh`'s order one at a time with their
`tests/host/check-fex-*.py`, then drop `patch-fex-ios-upstream-pmulhrsw.py` (it refuses to apply once `VRSHRN` is in the tree and says so).
