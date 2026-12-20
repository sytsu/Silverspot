<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# Translate ahead of time (roadmap C4b)

Prepare can translate a 64-bit game's code before the game ever runs. With the switch on, Prepare's first stage starts
`silverspot-aot.exe` instead of the game. It reads where the game's code starts (the static map, [static-map.md](static-map.md)),
has FEX compile every start with the translation cache on, and ends by itself. Then Prepare starts the game as before, and that
stage keeps whatever the game runs beyond the map.

On by default since 2026-12-10, with `fast-starts` ([fast-starts.md](fast-starts.md)); `silverspot-aot = 0` turns it off. Not tried
on a device. A module whose code is packed or encrypted on disk is left for the game's own run.

## How it works

1. **Prepare** (`SilverspotPrepare.swift`) arms the stage for the game's library entry (`SilverspotAOT.plan`): the install folder,
   the main EXE (Steam's program, else the largest `.exe`), a state folder `C:\ProgramData\Silverspot\AOT\steam-<appid>`, and one
   worker. (Until 2026-12-21 one per performance core. On the device two workers stopped for good on the first block: one held a FEX
   lock shared and waited for it exclusively while the other was still starting. `silverspot-aot.exe` now compiles on its main thread
   whatever the argument says.)
2. **The launch** (`Library.applyEnvironment`, after `configureLaunch`) keeps every setting and variable of the game and replaces
   only the program: `C:\windows\system32\silverspot-aot.exe "<folder>" "<main>" "<state>" <workers>`, with
   `MADEIRA_USE_ARM64EC=1` and `SILVERSPOT_AOT_AS=<the game's exe name>`.
3. **FEX** (`tools/patch-fex-ios-aot.py`): in `silverspot-aot.exe` only, `SILVERSPOT_AOT_AS` names the configuration FEX loads, so
   the per-game FEX options, and so the translation cache's bucket, are the game's. The new export `SilverspotCompileFromMap`
   compiles each start through `CompileRIP`, the path a lookup miss takes during play. The IR cache and its native tier (C3,
   image-relative since C4a) keep the blocks as they would in play.
4. **silverspot-aot.exe** (`build/silverspot-aot/silverspot-aot.cpp`, native ARM64EC, built in CI by `build.sh`) works through one
   module at a time, in the map's order. For each module it:
   - maps the image with `SEC_IMAGE`, setting `ArbitraryUserPointer` as the loader does, so Wine tells FEX about it;
   - compiles the starts on its main thread in batches of 64, writing `aot-progress.txt` at least once a second;
   - unmaps the image.

   Between modules it stops with exit 3 if free memory falls under 600 MB (`SILVERSPOT_AOT_MIN_FREE_MB`), and with exit 4 if
   storage falls under 1 GB. Exit 2 means the FEX module lacks the export.
5. **The session's end** (`Library.finish`): no game ran, so there is no crash report, Auto-tune reading, DLSS crash rule or save
   timing.

## Resuming

`aot-checkpoint.txt` gets `begin` before each module and `done` after it, with the file's size and write time. The next Prepare:

- skips done modules;
- compiles again a file that changed;
- skips a module a run stopped inside, once, and writes `skip` for it. A module that crashes the compiler can't crash every run.

The system's Cancel, the task's expiry or the app being killed lose at most the module being compiled. Prepare sets no time limit
on this stage while it moves. A stage whose count does not move for 180 s (`SilverspotPrepare.aotStallSeconds`, Wine's start and the
scan included) is ended the way a game that does not close is. `aot-stalled.txt` in the state folder then holds the app build, so
Prepare goes straight to the game for this game until the next build. The game's own run follows after the relaunch.

`aot-progress.txt` feeds the system progress view: "Translating ahead of time: 12400 of 30000 blocks".

## Checks

`tests/host/check-silverspot-aot.py` checks:

- the FEX patch on a copy of the pinned FEX: it applies, is idempotent, and refuses when FEX moves;
- checkpoint and resume, through `tests/host/aot/main.cpp`, which runs the exe's loop: a stop inside a module, a resumed run,
  nothing left to do, changed files, damaged lines;
- `silverspot-aot.exe` itself, when an ARM64EC toolchain is present (`AOT_BUILT=1` in CI after the build);
- the wiring in the workflow, the build script, the catalog, the Xcode project, `Library.swift` and Prepare.

`check-autotune.py` registers the guarded Auto-tune line.

## Measuring it (device acceptance)

`aot-coverage` is AOT hits divided by all lookups, on the first real start of a game that was only prepared ahead of time and
never played. Everything the native tier has for such a game came from this stage, so M1's counters give it directly:
`blocks-native-hit / (blocks-native-hit + blocks-compiled)` in that start's `[stats]` line. Target: at least 60 %.

## Steps for Liz

1. In the game's config (or globally), set:
   - `silverspot-aot = 1`;
   - Keep translated game code on;
   - `env.SILVERSPOT_FEX_NATIVECACHE = 1`.
2. Pick a 64-bit game that has never been started. On its page, choose Prepare for a fast start, then lock the phone.
3. In the log, look for:
   - `[aot] armed`, then `[aot] launch`;
   - silverspot-aot's `[aot] silverspot-aot-v1: N modules, M block starts`;
   - one line per module;
   - `ahead-of-time stage ended`, followed by the game starting.
4. Kill the app during the stage, then prepare again. The checkpoint should skip the modules that are done.
5. Play the game once. In its `[stats]` line, compute aot-coverage. Also note `jit-ms` and any new crash.

## Limits

- Not tried on a device. Nothing here has run under Wine or FEX.
- 64-bit games only. 32-bit code needs FEX's WOW64 module, which a native ARM64EC process doesn't have. Those games keep the
  play stage only.
- Cache records match only when the FEX module loads at the same address in both processes, because the cache's bucket includes
  it. `xtajit64.dll` normally loads at its preferred base. If not, the records land in another bucket and aot-coverage shows 0.
- The game's own FEX settings come from the name in `SILVERSPOT_AOT_AS`. A Steam game that starts through Steam with no known
  program gets the largest `.exe`, which may not be the game's process.
- Blocks compiled here occupy the code buffer of the `silverspot-aot.exe` process. FEX clears it when it is full, as it does in
  play. Records already written stay.
- A start in the static map that is data (an x64 export that points at data, for example) is compiled as code: FEX decodes
  whatever bytes are there. The block is never entered at run time, so it only costs time and cache space.
- If the app is killed during the stage while Auto-tune is on for the game, Auto-tune's recovery at the next launch may count the
  stage as an unfinished session.

**The game after the stage (2026-12-08).** The stage is a game session of its own, and BCD starts one per run of the app. So after
it, Silverspot asks to be closed and opened again. The game then starts by itself, without running the stage again
(`relaunch.md`). Before this change, the game was held and Prepare reported that it did not start.
