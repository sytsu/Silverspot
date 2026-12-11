<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-07) -->
# Pipeline manifest and rebuild (roadmap S6)

**State: built, not tried on a device.** Off by default. `pso-manifest = 1` in bcd.cfg turns it on, and so does
`experimental-speed = 1` unless `pso-manifest = 0` is set.

## What it does

The pipeline archive (`pso-archive`, brief S1) keeps the Direct3D 12 pipelines a game compiled in Metal binary archives. After an
iOS update, or on another GPU, those archives can't be read any more. The archive's own load deletes them, and the game then
compiles every pipeline again while you play.

S6 writes down *what* was compiled, so the archive can be rebuilt without playing:

1. **Recording, while a game plays.** With the archive on and `pso-manifest = 1`, winemetal writes every render and compute pipeline
   the game creates into `manifest.ssm`, in the archive's folder. Each record is winemetal's own pipeline info, with pointers
   zeroed. For each of the pipeline's functions it also holds the metallib's id, the function's name and its constants. The
   metallibs themselves are kept once each in `lib/<id>.metallib`.

   Mechanics:
   - The file only grows, and every record has a checksum.
   - A write that didn't finish is cut off the next time the file is opened.
   - A pipeline seen before is not written again.
   - `Application Support/Silverspot/PipelineManifests.txt` records which game's folder (`BCD_GAME_FOLDER`) each manifest belongs
     to.
2. **Rebuilding, when you Prepare the game.** Prepare first hands each of the game's manifests to `silverspot_pso_rebuild`. For each
   recorded pipeline, it:
   - builds the descriptor again with the same builders the game used, stopping before they look in any archive;
   - looks the pipeline up in the folder's chunks that this Metal can read, and skips it if it is there;
   - otherwise compiles it into a new archive.

   Threads and chunks:
   - It runs on utility-QoS threads, two to four of them (the performance cores minus one).
   - Each thread has its own archive, because many threads on one serializer have crashed Metal's compiler.
   - Every 128 pipelines are saved as the folder's next chunk, the same `chunk-N.metalar` files the archive already loads.
   - Chunks this Metal can't read are deleted first, as the archive's own load does.
   - `MADEIRA_PSO_ARCHIVE_MB` still caps the folder.
3. **After an iOS or GPU update** (`SilverspotRewarm.swift`): if the game was prepared before and every pipeline came back, Prepare
   ends there. The game page says "Ready again after the update", and the game is no longer marked. The code translated before is
   still valid, so nothing else re-runs. Otherwise the game starts afterwards, as Prepare always did.

Stop on the game page, or Cancel in iOS 26's progress view, stops the rebuild between pipelines. Chunks already saved are kept.

## Files

| What | Where |
| --- | --- |
| Format (plain C, the one copy) | `build/silverspot-pso/SilverspotPsoManifest.h` |
| Recorder and rebuild | `tools/patch-winemetal-pso-manifest.py` → `dxmt/src/winemetal/unix/winemetal_unix.c` (build-time patch) |
| Prepare's stage, the switch | `app/Madeira/SilverspotPipelineRebuild.swift`, hooks in `SilverspotPrepare.swift`, `SilverspotPrepareTask.swift`, `SilverspotDefaults.swift`, the bridging header |
| Host check | `tests/host/check-silverspot-pso-manifest.py` (with `tests/host/pso/manifest_test.c`) |

The patch puts its code in front of BCD's late render-pass store helper when that helper is in the file (in front of `_madeira_ctl` when it is not): BCD's `check-render-pass-traffic.py` compiles the cut from that helper to `_madeira_ctl` as plain C, so nothing of Silverspot's may stand in it (2026-12-11; the first whole IPA build stopped there).

### Switches

| Key | Values |
| --- | --- |
| `pso-manifest` | empty (the default: on only with `experimental-speed = 1`), `1`, or `0` (off even with `experimental-speed`). When it is on, Silverspot's defaults file also sets `pso-archive = 1`, unless bcd.cfg says `pso-archive = 0`. |
| `MADEIRA_PSO_MANIFEST_MB` | Megabytes of kept metallibs per folder. Default 512. Pipelines whose metallib went over the cap are skipped at rebuild time. |
| `MADEIRA_PSO_ARCHIVE_MB` | The archive's existing cap, which the rebuild respects. Default 1024. |

### Log lines

`[pso-manifest]` lines report:
- each session's recording: the folder, the pipelines already recorded, and the metallib megabytes;
- a count every 500 pipelines recorded;
- the rebuild's summary: compiled, already saved, failed, skipped, chunks deleted, and seconds.

`[prepare] … pipelines:` is Prepare's own summary.

## Device steps (for Liz)

1. In bcd.cfg, set `pso-manifest = 1`. This also turns the pipeline archive on.
2. Play a Direct3D 12 game, GTA V Enhanced or RDR2, for about 10 minutes. The log should show `[pso-manifest] recording into …`
   and then a count every 500 pipelines.
3. Close the game and tap Prepare. The log should show `[prepare] … compiling its written-down pipelines first`, then
   `[pso-manifest] rebuilt …`. Most of the pipelines should be "already in the saved chunks", since the archive kept them while
   the game played. Note the seconds.
4. **The real test.** Delete the folder's `chunk-*.metalar` files (Files app, `wine/drive_c/users/<you>/AppData/Local/BCD/PipelineArchive/<folder>`),
   or wait for an iOS update. Then Prepare again:
   - Nearly every pipeline should be "compiled".
   - Start the game: `[pso-archive] … N pipelines found in the saved chunks` should be at least 90 % of what it creates.
   - The launch timeline's `pipeline-s` should be close to that of a warm start.
5. **Background.** Lock the phone during step 4's rebuild, and note whether the count keeps rising (iOS 26 shows "Rebuilding
   pipelines: N of M"). Pipeline compilation is compiler-service work, not GPU submission. Whether iOS lets it run in the background
   has not been measured. If it does, the stage can run fully in the background.
6. **Pass criteria (roadmap S6).** After Prepare, the M1 counters should read:
   - `pso-after-loaded` close to 0;
   - `pso-runtime-compiled` at least 80 % lower on the second start.

   After a pass, the default flips in the next brief.

## Honest limits

- **Direct3D 12 only.** Recording follows the pipeline archive, and only madeira-d3d12 names an archive folder. DXMT's Direct3D 9 to 11
  pipelines go through the same builders but keep Metal's own cache (`MTLSetShaderCachePath`). They are not written down, and
  nothing rebuilds them yet. That needs the archive's lookup for Direct3D 11 first.
- **Mesh pipelines are not covered.** This includes the geometry and tessellation emulation pipelines. On iOS they never look in an
  archive, because that code is compiled for macOS 15 only, so rebuilding them would not help.
- **Only pipelines that were created are recorded.** A pipeline a game never created while it was recording can't be rebuilt.
  Building pipelines without having played is S7 (the shader scavenger) and S8.
- **One game per app run.** The archive takes the first folder named in an app run, and a different game's folder is refused
  (existing behaviour, BCD's `madeira_arch_name`). In that case the recorder records nothing for the second game.
- **Skipped records.** A pipeline whose metallib went over `MADEIRA_PSO_MANIFEST_MB`, or arrived before the folder was named, is
  skipped at rebuild time.
- **A new winemetal layout starts a new manifest.** If the sizes of winemetal's pipeline structs change, the manifest is started
  again on the next play.
- **Wrong or stale records cost time, never correctness.** Metal looks a pipeline up by its own key, so a mismatch is a miss and
  never a wrong pipeline.
- **Disk.** The kept metallibs duplicate what madeira-d3d12's converted-shader cache holds, at up to 512 MB per game by default.
- **Not compiled or run here.** The recorder and rebuild are Objective-C against Metal, and this host can't compile them.
  macOS CI compiles the patched file for iOS. The format is tested here under ASan and UBSan.
