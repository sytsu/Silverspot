<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# Keeping translated ARM64 code between starts (roadmap C3)

Not tried on a device. Built for ARM64EC and WOW64 in CI and checked on the host (`tests/host/check-silverspot-native-cache.py`).
Since 2026-12-10 it is on by default in the mode that checks itself, `SILVERSPOT_FEX_NATIVECACHE=auto`: kept blocks are compared on
the device before any is placed ([fast-starts.md](fast-starts.md)). `= 1` places without comparing, `= verify` only compares,
`= 0` is off.

## What it does

The translation cache (`SILVERSPOT_FEX_IRCACHE`, Settings › Storage › Keep translated game code) already keeps each block's IR, so a
second start skips FEX's frontend and IR passes. It still runs the backend on every block. With `env.SILVERSPOT_FEX_NATIVECACHE = 1`
in `bcd.cfg`, the backend's output (ARM64 code) is kept as well. A later start copies that code into the code buffer, fixes it up
for this run's addresses and publishes it as if it had just been compiled, with no frontend, passes or backend.

## Decision: a tier in Silverspot's cache, using FEX's own relocations (option B)

FEX has a code cache of its own (`FEX_ENABLECODECACHINGWIP`), but on Windows that flag also turns on the code map writer and a
maximum code size. Silverspot takes only the parts it needs:

- **Relocations.** FEX already records every host pointer and guest address a block embeds (`JIT/Relocations.h`). Before a block
  is stored, each relocation is applied "for storage" (host pointers become 0). Guest addresses are kept relative to the start of
  the image (`FileStartVA`). On reuse, `CodeCache::ApplyCodeRelocations` writes them back for this run's addresses.
- **Padding.** A relocated constant must have room for any value, so the emitter pads it to its full length. FEX does this only with
  code caching on; Silverspot also turns it on when this switch is set (`NativePadding()`). That padding is the only change to code
  generation, and it applies only while the switch is set.
- **Records.** Kept code goes into the translation cache's own file as `SSNC` records next to the `SSIR` ones. It uses the same
  bucket (everything that changes translation), the same key (image, address, block size, Mono state) and the same checks: checksum,
  the guest code's hash, and hot self-modifying-code pages. A record is used only if every relocation is of a kind it may hold (a
  named symbol literal, a guest RIP literal or a guest RIP move) and writes inside the code. A thunk move is never kept.
- **Only blocks whose IR is cached.** A block is kept only when the IR cache kept or found its IR in the same compile, so everything
  the IR cache refuses (code outside an image, invalid instructions, custom IR handlers, single stepping, GDB symbols) is refused
  here too.

## Image-relative records (roadmap C4a, 2026-12-06)

A native record is keyed by the block's offset in its image (the file's ID, the offset from `FileStartVA`, the block size and the
Mono state), not by its address in the run that kept it. Everything else the record holds about guest code is also relative to the
image's start: the decoded ranges, entry points, code pages, start address and the guest-code hash. Guest addresses inside the ARM64
code already were relocations. A record kept while a DLL loaded at one address is therefore placed when the DLL loads at another.
This is what an ahead-of-time compiler (C4b) needs, since it maps images wherever they land.

The guest-code hash covers the bytes, so a rebase that made the loader rewrite absolute addresses inside a block's code changes the
hash, and the block is translated again. Images that do not start on a page boundary keep no native records. IR records stay keyed
by address, because the IR holds absolute guest addresses.

The roadmap's C4a item asked to fill FEX's two `ImageTracker.cpp` TODOs (`CodeCache::EnableLoadedSection`, `LoadCache`). That
applies to FEX's own code cache (option A). C3 chose option B, so its loader is `NativeLookup`. It finalizes eagerly: a block is
copied and relocated at its first lookup, and no code page is protected. There is no lazy page-fault mode, so
`env.SILVERSPOT_FEX_LAZY_FINALIZE` is not offered.

## Verify mode

`env.SILVERSPOT_FEX_NATIVECACHE = verify` keeps blocks but never places them. Whenever a block that has a kept copy is compiled
again, the new output (relocated for storage) is compared byte for byte with the kept copy. The log shows:

    [nativecache] verify: 1000 blocks the same as the copy kept earlier, 0 different
    [nativecache] verify: block 0x140012340 differs from the copy kept earlier (code+0x1c; sizes 412 and 412)

This is the on-device relocation test: the code buffer sits at a different address each start, so "the same" across two starts
means every embedded address was a relocation. Any "different" line means `1` is not safe for that game yet. Send the log.

## Steps for Liz (one device pass)

1. Settings › Storage › Keep translated game code: on (the default).
2. In `bcd.cfg`, add `env.SILVERSPOT_FEX_NATIVECACHE = verify`. Start a game you know well, play a minute and close it. Start it again
   and play the same minute. In the second start's log, look for `[nativecache] verify:` lines. Note how many blocks were the same and
   whether any `differs` line appears.
3. If no `differs` line appeared, change the line to `env.SILVERSPOT_FEX_NATIVECACHE = 1`. Start the game twice. In the second start's
   log, look for `[nativecache] N blocks placed from earlier runs` and the `[launch-timeline]` counters `blocks-native-hit`,
   `jit-backend-ms` and `total`.
4. Compare the two logs with `tools/silverspot-bench.py off.txt on.txt`.
   Verify mode across starts also checks image-relative placement whenever one of the game's DLLs loads at a different address
   than when its blocks were kept: any embedded absolute guest address would show up as a `differs` line. Report any crash, wrong drawing or hang, and which game.
5. To turn it off, remove the line or set it to `0`. A start without it ignores the `SSNC` records already in the file.

## Limits (honest)

- Not tried on a device. The host check runs the record format, refusals, torn and damaged files, and verify mode against stand-ins
  for FEX. It cannot run real ARM64 code at two buffer addresses; verify mode does that on the device.
- One record is read per block on its first miss. Nothing is loaded in bulk, so there is no low-memory behaviour to test yet; that
  belongs to C4.
- No eviction and no size limit beyond the file's 384 MB cap, which is shared with the IR records. No Settings row for it either:
  Settings › Storage shows DXMT's caches only.
- With the switch on, `jit-backend-ms` includes writing the kept record. Placement time is not timed. `blocks-native-hit` counts
  placements.
- The file is still named and kept by the translation cache (`C:\ProgramData\Silverspot\TranslationCache`). A rename to a
  general Silverspot cache waits for C4.

## Readiness on the game page (roadmap section 9, 2026-12-08)

`app/Madeira/SilverspotReadiness.swift` adds a "Ready" row under Prepare once a game was prepared (or played far enough to count):

- **Code ✓** when it was prepared with this build of Silverspot. An app update may bring a new FEX, whose cache starts empty, so the
  row reads "Code — after the app update" until the game is prepared or played again. With the cache keyed by FEX's sources
  (`cache-identity.md`), an update that rebuilt the same FEX keeps the cache: a first start on the new build that found 90 % or more
  of its code there turns it back to Code ✓ (each start's record keeps the build it ran on). When instead the first start after an
  update found under half of its code there, while the one before the update found 90 % or more, the update brought another FEX:
  every other game that has started before is marked for re-warming (`SilverspotRewarm.codeCheck`, once per build, logs
  `[rewarm] ... FEX changed`), so its page says it is getting ready again and Prepare, or `rewarm-after-update = 1`, translates it
  before play.
- **Graphics ✓** unless an iOS update or a new GPU marked the game for re-warming (`SilverspotRewarm`).
- Its note gives the last start's coverage from M1's counters: code from the cache (blocks found translated, native or IR, over all
  blocks the start needed) and pipelines from the archive (found over looked up). No percentage before a start that logged counts.
- The section's headline says **Prepared** only when both hold and the last start reached 90 % on each it measured.

Limits: a game prepared before this build has no build stored and is not shown as updated; the coverage is the last start's, which may
be a short one; shader conversions (DXMT) are not counted yet.
