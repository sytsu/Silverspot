<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-07) -->
# Shader scavenger (roadmap S7)

**State: built, not tried on a device.** Off by default. `shader-scavenge = 1` in bcd.cfg turns it on, and so does
`experimental-speed = 1` unless `shader-scavenge = 0` is set.

## What it does

A Direct3D 10 or 11 game hands DXMT its shaders as DXBC bytecode while it loads. DXMT converts each one with airconv into a
Metal library, and keeps the result in its shader cache (`dxmt/<program>/shaders_<Metal version>.db`). The first start of a game
pays for every conversion. Later starts find them in the cache.

S7 does the conversions before the first start, when you tap Prepare:

1. **Finding the shaders.** Prepare walks the game's install folder and looks inside its files:
   - **Any file:** a DXBC container anywhere in it. It counts only when the container's sizes, chunk table and checksum all add up.
     The checksum is DXBC's MD5 variant, cross-checked against `check-dx-tests.py`'s own port.
   - **Unity:** `.assets`, `level*`, `globalgamemanagers` and similar files are also searched for the Shader object's
     compressed program blob. That is the offsets, compressed lengths and decompressed lengths lists, in the 5.5 and the
     2019.3 forms, followed by the blob. Each LZ4 chunk is opened and searched.
   - **UnityFS bundles** (`.unity3d`, `.bundle`): every block is opened, whether stored, LZ4, LZ4HC or LZMA, and the
     data is searched the same way.
   - **Unreal:** `.ushaderbytecode` ShaderArchives (version 2, Unreal 4.25 to 5) are read entry by entry. Each program is
     stored, LZ4 or zlib.
   - **Skipped:** videos, audio, images, programs and Unity's streamed resources are not read.

   Files are read in 64 MB windows, and a container cut by a window's end is found with the next one. Each program is
   converted once per run, whichever file it was found in.
2. **Converting them.** Each program goes to airconv, with the same calls DXMT's `d3d11_shader.cpp` makes:
   `SM50Initialize`, then `SM50Compile` with the same arguments, the same function name and the Metal version DXMT's device
   picks (3.2 on an A14 or later, 3.1 before).

   It makes only the variants whose cache key does not depend on the game's state:

   | Program | Variants made |
   | --- | --- |
   | Compute | its one variant |
   | Vertex, no inputs other than system values | the variant without an input layout, no geometry pass-through, rasterisation on |
   | Pixel | four: with and without a depth buffer, times colour targets 0 to the highest it writes all 8-bit UNORM or none of them. Sample mask `0xffffffff`, no dual-source blending. |

   Vertex shaders with inputs, and geometry, hull and domain shaders, depend on the game's input layouts and pipeline state.
   They are left to the game, as before.
3. **Storing them.** The results go into DXMT's own database, with the same file, table (`cache_<kDXMTShaderCacheVersion>`),
   columns and key: the bytecode's SHA-1, then the variant digest.

   Which program the game runs as is not known before it runs. Each of up to four candidate names gets its own database,
   tried in this order:
   - Unreal's `*-Shipping.exe`;
   - names DXMT already has a folder for;
   - programs at the top of the install folder;
   - the rest.

   Helpers such as uninstallers, crash reporters, redistributables and anti-cheat services are left out. A conversion
   already in one database is copied into the others, not made again.
4. **Resuming.** A state file (`Application Support/Silverspot/ShaderScavenge/`) records every file that was looked at by
   path, size and modification time. A stopped run goes on where it stopped. A new app build or a different set of program
   names looks at every file again, but what is already in the databases is not converted again.

The 64-bit games' DXMT cache folder (`env.SILVERSPOT_DXMT_CACHE_64`, see shader-caches.md) comes on with the switch. Without it,
a 64-bit game would not look where the conversions are.

The whole stage is CPU work: no Metal device, no GPU. It runs on two or three utility threads (the performance cores minus
one). Stop on the game page, or Cancel in iOS 26's progress view, stops it between files.

## Files

| What | Where |
| --- | --- |
| Scan core (plain C, header only) | `build/silverspot-shaders/SilverspotShaderScan.h` |
| Conversion and databases | `tools/patch-winemetal-shader-scavenge.py` → `dxmt/src/winemetal/unix/winemetal_unix.c` (build-time patch) |
| Prepare's stage, the switch | `app/Madeira/SilverspotShaderScavenge.swift`, hooks in `SilverspotPrepare.swift`, `SilverspotPrepareTask.swift`, `SilverspotFastLoad.swift`, the bridging header |
| Host check | `tests/host/check-silverspot-shader-scavenge.py` (with `tests/host/shaders/`) |

The patch puts its code in front of BCD's late render-pass store helper when that helper is in the file (in front of `_madeira_ctl` when it is not): BCD's `check-render-pass-traffic.py` compiles the cut from that helper to `_madeira_ctl` as plain C, so nothing of Silverspot's may stand in it (2026-12-11; the first whole IPA build stopped there).

### Switches

| Key | Values |
| --- | --- |
| `shader-scavenge` | empty (the default: on only with `experimental-speed = 1`), `1`, or `0` (off even with `experimental-speed`). |

### Log lines

- `[shader-scavenge] <folder>: …` (winemetal): files, programs found, variants converted, already in the cache, failed, left to
  the game, blobs opened and skipped, the Metal version, the databases, and seconds.
- `[prepare] … shaders (<programs>, Metal <version>): …` is Prepare's own summary.
- With `env.DXMT_CACHE_STATS = 1`, `[shader-cache] ml1160 hits=… misses=…` reports the game's cache lookups at run time.

## Device steps (for Liz)

1. In bcd.cfg, set `shader-scavenge = 1`. Choose a Direct3D 11 game that has never been started, ideally one Unity and one
   Unreal 4 game, plus one with loose `.cso` files if you have one.
2. Tap Prepare. The log should show `[prepare] … converting its Direct3D 10 and 11 shaders first`, then
   `[shader-scavenge] …` with a count of programs found and variants converted. iOS 26 shows "Converting shaders: N". Note:
   - the seconds;
   - the programs found;
   - the blobs skipped.
3. Let Prepare's warm run follow (it starts the game), or stop it there. Then start the game normally with
   `env.DXMT_CACHE_STATS = 1` and read the `[shader-cache] ml1160 hits=… misses=…` lines.
4. **The comparison.** Do the same game's first start on a second install without this switch, or after deleting
   `Application Support/Silverspot/DXMTCache/dxmt/<program>`. Compare the M1 timeline's `dxmt-convert-ms` (or the loading time,
   if M1 is not there yet).
5. **Pass criterion (roadmap S7).** `dxmt-convert-ms` on the first start at least 50 % lower. After a pass, the default flips
   in the next brief.
6. **Background.** Lock the phone during step 2 and note whether the count keeps rising. The stage is pure CPU work, so iOS
   should let it run.

## Honest limits

- **Direct3D 10 and 11 only.** Direct3D 9 shaders have no container to find, and madeira-d3d12 has its own converter and
  cache. Direct3D 12's DXIL containers start with the same `DXBC` magic but hold no SHEX or SHDR program, so they are left
  alone.
- **Only the variants that need no game state.** Vertex shaders with inputs depend on the game's input layouts. Geometry
  and tessellation shaders depend on the stages they are paired with. Those are converted at run time, as before.
  - The pixel variants are guesses. A game that draws with mixed render-target formats (a G-buffer of UNORM and float
    targets), dual-source blending, or a sample mask other than all ones uses keys that were not made.
  - A guess that misses costs disk and time, never correctness: DXMT finds no entry and converts as before.
  - How much of a game's conversion time this covers is what the device pass measures. The −50 % target may not be reached
    for games whose time goes mostly into vertex shaders.
- **Containers it cannot open:**
  - Oodle-compressed data (Unreal 5's default, and many Unreal 4.2x games), counted as skipped;
  - encrypted paks;
  - Unreal `.pak` and `.ucas` compression blocks (only stored containers inside them are found);
  - Unity's LZMA bundles larger than 64 MB in one block;
  - Unity's encrypted (UnityCN) bundles.
- **The program name is a guess.** DXMT's folder is named after the running program. If none of the four candidates is the
  one that runs (a launcher that starts a differently named program in another folder, for example), the conversions sit
  in a folder the game never reads. The log line names the candidates.
- **`dxmt.shaderMetalVersion`.** If dxmt.conf forces another Metal version, the game looks in the other database. The
  scavenger does not read dxmt.conf.
- **Disk.** Each candidate name gets its own copy of the database. Pixel shaders get four variants each, most of which a
  given game may never use.
- **Not compiled or run here.**
  - The conversion and database code is Objective-C inside winemetal. macOS CI compiles the patched file for iOS.
  - The host check runs the same code against stand-ins for Apple's APIs and for airconv, under ASan and UBSan. It checks
    the databases' keys, function names and compile arguments against DXMT's, computed independently.
  - Whether the real airconv output for these arguments matches what the game would make itself is only known on a
    device. A mismatch is a cache entry DXMT can't use: it logs "Failed to create MTLFunction from cache" and converts again.
