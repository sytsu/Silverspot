<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08): roadmap R3, spike: the gate, built; the translation itself, designed. -->
# Speculative translation on idle cores (roadmap R3, spike)

**State:** the gate is built (`tools/silverspot-bench.py --gates`). The translation is designed but not built. The roadmap says
"after C3 and C4, measure first": R3 is worth building only if translation still causes most of the stutter once the native cache
(C3) and Prepare's ahead-of-time translation (C4) are in. Neither is on main yet (branches `claude/c3-native-cache`,
`claude/c4a-image-relative`, `claude/c4b-aot-prepare`, `claude/c4c-static-map`). So nothing here changes what code runs.

## The gate

`tools/silverspot-bench.py --gates bcd-log.txt` reads each game's `[stutter]` lines (M1, `SilverspotSessionStats.swift`) and its
`[launch-timeline]` lines. For each game it prints:

- the slow frames a minute;
- the share blamed on translation;
- the native cache's hits at its starts;
- R3's verdict.

| Verdict | When |
| --- | --- |
| go | over the game's sessions of a minute or more: at least 3 slow frames a minute, at least half of them blamed on translation, with the native cache used at its starts |
| measure again with the native cache | no start used the native cache (`blocks-native-hit` 0): C3/C4 aren't in this build, or are off |
| no-go | the cache is in and translation is not most of the stutter |
| too little measured | under a minute of sessions after "loaded" |

The thresholds are R1's "Stutter: mostly code" (`SilverspotAdvice.swift`), so the game page and the gate agree. Each Tier A game
(the roadmap's near-perfect tier) needs its own verdict. R3 is built when most of them say go.

The same mode prints S8's gate from Prepare's `shared shaders (roadmap S4)` lines
(`docs/silverspot/metal4-unspecialized.md`). One log then answers both measured gates.

## The design (for a go)

1. **What to translate.** FEX's frontend already collects the static branch targets that leave a decoded block
   (`Frontend::Decoder`'s `ExternalBranches`, `FEXCore/Source/Interface/Core/Frontend.h`). Direct jumps and calls, and both sides of
   a conditional branch, are known without running anything. Each target that isn't in the lookup cache or the native cache goes on
   a bounded queue: per process, deduplicated, and only inside images FEX already tracks (the C4a image tracker).
2. **Where.** One worker thread at background QoS (on the efficiency cores) with an `InternalThreadState` of its own. C4b's headless
   compiler (`tools/patch-fex-ios-aot.py`) builds that state without a guest thread. The worker runs the same `CompileCode` path
   (frontend, passes, backend) as a guest thread.
3. **Into the native cache, not the live code buffer.** The worker writes C3's `SSNC` records (relocated "for storage") and does
   not publish into the lookup cache. A guest thread that later reaches the target finds the record, as a second start does. This
   adds no lock against the guest threads' `CodeBufferWriteMutex`, and code not yet reached never takes up the JIT region.
4. **Bounded.**
   - The queue holds at most a few thousand targets.
   - The worker pauses while the code buffer's high-water mark (`jit-region-bytes`, M1) is over three quarters of the JIT region.
   - It pauses while a guest thread is compiling (the stutter it is there to prevent), and while the game is in the background.
   - It stops for thermal state serious or worse.
5. **Measured.** M1 gains `blocks-speculative` (records written) and `blocks-speculative-hit` (used by a guest thread), and the
   gate compares the jit share with the worker on and off.

## Honest limits

- **Not built.** Building it before the gate says go would add a thread and a FEX patch for an unmeasured gain. The roadmap orders
  it after C3/C4 for that reason.
- **Indirect branches aren't covered.** Virtual calls, jump tables and returns are not static targets. They are often a large share
  of new code in games, so R3's ceiling is below "no translation stutter".
- **Speculation costs energy.** Every translated target that the game never reaches is wasted work. The efficiency cores and the
  pauses keep it small, but it isn't zero. The gate's go is required for that reason.
- **The native cache's own limits apply** (`docs/silverspot/native-cache.md` on the C3 branch): only blocks whose relocations it may
  hold, and the same key and checks.
- **FEX takes no AI contributions.** As with every FEX change in Silverspot, the work would be a build-time patch script in this
  repository, not a change to FEX.
