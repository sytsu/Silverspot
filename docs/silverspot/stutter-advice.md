<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08) -->
# Advice from the last sessions (roadmap R1)

**State:** built, not tried on a device. On by default, because it only reads measurements and changes nothing without a tap.
`stutter-advice = 0` in bcd.cfg turns it off. It needs M1 (`docs/silverspot/measurement.md`), which this branch carries.

## What the game page says

The game page's Faster starts section gets one line, second from the top, from the game's last three sessions that ran at least
a minute after "loaded". These come from M1's records in `Timelines/<game>.json`.

| Line | When | The tap |
| --- | --- | --- |
| Stutter: mostly code: Prepare again | 3 or more slow frames a minute, at least half of them while new code was translated | Prepare, as its own row does |
| Stutter: mostly shaders: Prepare its shaders | 3 or more slow frames a minute, at least half of them while pipelines or shaders were built | If they are off, it asks before turning on `pso-manifest` and `shader-scavenge` (S6, S7) for every game, then runs Prepare |
| CPU-bound: try Fast (or Fastest) | the last session's median frame is over 115 % of the target (the frame cap, or 60 fps), while the GPU was busy for under 60 % of it | A question, then the game's speed profile one step looser |
| Speed: back to strict | a start on a profile Silverspot loosened crashed, or closed before its first frame | Hides the line |

A slow frame is M1's: over twice the median of the last 120 frames. It is blamed on translation, or on shaders and pipelines, by
whichever overlapped it longer. When neither has half of them, no cause is named and no line is shown.

## The CPU tuning, and its two safety rules

The speed profiles are the game's existing lines (Options › Speed, `BCDSpeedProfile.swift`): `FEX_TSOENABLED`,
`FEX_VECTORTSOENABLED`, `FEX_MEMCPYSETTSOENABLED`, `FEX_HALFBARRIERTSOENABLED`, `FEX_MULTIBLOCK` and `FEX_X87REDUCEDPRECISION`.
Nothing new is added.

- Silverspot only suggests Standard to Fast, and Fast to Fastest. It never suggests a change from Accurate or Battery (picked for a
  reason), from Fastest, or from lines set by hand (Custom).
1. **Looser only with the player's yes.** The question says:
   - that memory is ordered less strictly than on an Intel processor;
   - that a game with many threads can then corrupt data without any sign, saves included, so back up the saves first;
   - that it goes back by itself after a crash.

   **Stricter on its own:** after a start on the profile Silverspot set that crashes, or that ends by itself before its first
   frame, the profile before goes back at the session's end. The page then says so, and the log has an `[advice]` line. If the player
   changed the profile since, Silverspot leaves it alone and forgets its own.
2. **The lines are part of the translation cache's key** (`build/fex-ircache/SilverspotIRCache.cpp`), so a change re-translates the
   game. The question says so: "about 2 minutes of Prepare, or a slower first start".

## What the session now measures (added to M1)

- **The median frame of the whole session.** It comes from a histogram of frame times in 0.5 ms steps (to 200 ms), filled by
  M1's once-a-second pass. Gaps over 2 s (paused) are not frames, as in M1.
- **The GPU's busy time per frame.** winemetal's GPU meter (the HUD's) runs from "loaded" to the end. The reading is the busy
  seconds added in that time divided by the frames presented. It counts only when Metal command buffers were counted at all.
- **The frame cap** (`MADEIRA_FPS_CAP`), when set.
- `[stutter]` gains `frame-ms=` and `gpu-ms=` at its end. The record gains `medianFrameMs`, `gpuFrameMs` and `frameCap` (optional,
  so older files still read).
- The GPU meter is shared: it is on while the HUD shows GPU numbers or a session reads them (`SilverspotGPUMeter`). Its cost is one
  completion handler per command buffer.

## Device steps (for Liz)

1. Play a game that stutters while exploring (new areas) for 5 minutes, close it, and open its page. Expect "Stutter: mostly code"
   or "mostly shaders". The log's `[stutter]` line should agree (jit= or pso= over half of frames=).
2. Tap the line. Prepare should start (for shaders: after the question, with both switches on in bcd.cfg).
3. Play a heavy CPU game (many NPCs, a simulation) at a steady low frame rate for 5 minutes. Expect "CPU-bound: try Fast"
   with an fps close to the HUD's, and `gpu-ms=` well under `frame-ms=`. Check the question's text, then tap Use Fast. Options › Speed
   should say Fast.
4. **Rule 1:** with Fast set by step 3, make the game crash (or stop it from the debugger), then reopen its page. It should say
   "Went back to Standard after it crashed", and Options › Speed should say Standard.
5. A GPU-heavy game at a low frame rate should show no CPU-bound line (`gpu-ms=` close to `frame-ms=`).

## Honest limits

- **The GPU's time is Metal command buffers through winemetal (DXMT, madeira-d3d12).** Vulkan through KosmicKrisp and the remote
  path are not counted, so those games get no CPU-bound verdict. Stutter advice still works.
- **The target is the frame cap, or 60 fps.** A game the player expects at 120 Hz isn't called CPU-bound at 70 fps, and one the
  game caps itself (a 30 fps console port without `MADEIRA_FPS_CAP`) can look CPU-bound. The question names the measured fps, so
  the player can judge.
- **CPU-bound is not proof that loosening helps.** Memory ordering is one CPU cost among many (translation, the game's own code,
  Wine). The player sees the result on the HUD and can go back in Options › Speed.
- **Going back covers crashes and starts with no frame**, not silent corruption, which nothing can detect. That is why loosening
  stays a question.
- **"Mostly shaders" turns on two switches for every game**, because they are global today. The question says so.
- **The session's GPU reading costs a completion handler per command buffer.** This hasn't been measured on a device;
  `stutter-advice = 0` stops it.
- **Not run on a device.** The rules are compiled and run on made-up sessions by the host check where `swiftc` exists (macOS CI).
  The preview workflow type-checks the app.
