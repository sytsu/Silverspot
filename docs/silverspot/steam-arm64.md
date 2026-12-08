<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08): roadmap N3, a game's own Windows ARM64 build from Steam. -->
# A game's own Windows ARM64 build (roadmap N3)

A few Steam games ship a native Windows ARM64 build next to their x64 one. Kingdom Come: Deliverance II added one in its patch
1.5.3 (March 2026), for Snapdragon laptops. Wine's aarch64-windows core already runs any ARM64 program natively
(`madeira_target_is_native_arm64` in `WineProcessBridge.m`, the same path the Godot and .NET lanes use). So such a game can run
with **no FEX at all**: no translation, no JIT stutter, no translation cache.

Code: `app/Madeira/SilverspotArm64Build.swift`. Check: `tests/host/check-silverspot-steam-arm64.py`. Log tag: `[arm64-build]`.

## The switch

`steam-arm64` can be set in a game's own settings, where it wins, or in `bcd.cfg`:

| Value | What happens |
| --- | --- |
| *(unset)* | Automatic: `native` when `experimental-speed = 1` is set, otherwise `emulated`. |
| `native` | The game starts on its ARM64 build when it qualifies (see below). |
| `emulated` | The game's own x64 program, as before. |

The game page's Faster starts section shows an **ARM64 build** row only for a game whose folder holds one: Emulated (with the
reason, or how to turn it on), Native, or **Try its ARM64 build again** after a fall back.

## How the build is found

Valve has not documented how appinfo marks an ARM64 build, so the lane does not depend on a key. It walks the game's install root
(the folder under `steamapps/common`, else the program's folder), bounded to 6,000 entries, 6 folders deep and 128 programs, and
skips redistributable and anti-cheat folders. It reads the first 4 KB of each `.exe` and keeps those whose PE header says ARM64
(machine `0xAA64`). Of those, it takes, in this order:

1. a program with the **same file name** as the game's own, in another folder (`Bin/Win64/Game.exe` → `Bin/WinArm64/Game.exe`);
2. a program whose name is the game's own with an ARM64 suffix (`Game_arm64.exe`, `Game-ARM64.exe`, `GameArm64.exe`, `Game_a64.exe`);
3. on a tie, the shorter path.

It then reads the ARM64 program's import and delay-load tables. **Every library it loads from its own folder must be ARM64 too.**
An ARM64 process cannot load an x64 or ARM64EC library, so a folder with one (for example an x64 `steam_api64.dll`) keeps the game
on its x64 program, and the row names the library. Libraries that are not in the folder come from Wine.

At a start, the lane runs after the Godot and .NET lanes, and only when the start still runs the game's own program. It sets the
program to the ARM64 build and keeps the game's working folder: when the game started in its program's folder, it starts in the
ARM64 build's folder.

## Depots

With the lane on in `bcd.cfg` (a game's own settings do not exist before it is installed), `SteamAppInfo.installDepots` also takes
Windows depots whose `osarch` looks like ARM64 (`arm64`, `aarch64`, `arm`, `a64`, `arm64ec`), **beside** the x64 ones, so the x64
program stays as the fallback. If a game ships its ARM64 build inside its normal depots (as far as we can tell, the common case),
nothing changes in the download.

## Device steps (the spike's question)

1. With `steam-arm64 = native` in `bcd.cfg`, install or update Kingdom Come: Deliverance II (or any game listed with native
   Windows on Arm support).
2. Export the log. The `[steam-depot] selection` line gives every depot with its `osarch` in brackets, and Dock's `launch option`
   lines give each launch option's `osarch`. Any value other than `64`, `32` or empty answers how Steam marks ARM64 builds.
3. Set the game to start directly (Game details › Steam › Program › The game) and start it. `[arm64-build]` says which program it
   took. Run the protocol's 2-minute route and compare with `steam-arm64 = emulated` in `tools/silverspot-bench.py`.

## Honest limits

- **Not tried on a device.** No game with an ARM64 build has been run this way yet.
- **The depot marking is a guess.** If Valve marks ARM64 depots another way (or not at all), the depot rule does nothing; the folder
  walk still finds a build that the normal depots carry.
- **Direct starts only.** A game started through Steam's client in BCD Dock runs what the x64 client chooses, which is the x64
  program. Valve has not published a native Windows-on-Arm Steam client, so the client itself stays emulated.
- **Graphics still go through Wine and DXMT** (or the D3D12 route). An ARM64 build removes CPU translation, not the GPU layer.
- **Anti-cheat and DRM** inside the ARM64 build are untested. A game whose DRM wrapper is x64-only will fail; the lane falls back
  after that start.
- **ARM64EC games are not taken.** An ARM64EC program has the x64 machine number in its header and loads x64 code through FEX's
  ARM64EC support, which is a different route (roadmap N2).
- **Name matching is narrow on purpose.** A build with an unrelated name (say `GameNative.exe`) is not found; that keeps crash
  reporters and tools from being started by mistake.
