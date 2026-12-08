<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08): roadmap N7, the Godot lane. -->
# The Godot lane (roadmap N7)

A Godot game for Windows is Godot's x64 export template plus the game's data: a `.pck` file next to the program, or a pack embedded
in it. Run as shipped, the whole engine is emulated through FEX. Godot also publishes official **Windows ARM64** templates from
version 4.3. This lane runs the game's data on the ARM64 template of the **exact** same version, so the engine runs natively. Wine's
aarch64-windows core runs it, the same core BCD already uses for any ARM64 program (`madeira_target_is_native_arm64` in
`WineProcessBridge.m`).

Code: `app/Madeira/SilverspotGodotLane.swift`. Check: `tests/host/check-silverspot-godot-lane.py`. Log tag: `[godot-lane]`.

## The switch

`engine-lane` can be set in a game's own settings, where it wins, or in `bcd.cfg`:

| Value | What happens |
| --- | --- |
| *(unset)* | Automatic: `native` when `experimental-speed = 1` is set, or when Godot is in `passedFamilies` (empty until a device pass); otherwise `emulated`. |
| `native` | Uses the lane when the game qualifies (see below). |
| `emulated` | The game's own program, as before. |

The game page's Faster starts section shows the lane's row:
- **Emulated**, with the reason;
- **Download Godot x.y for ARM64**, an action;
- **Native**;
- **Try again**, after a fall back.

## When a game qualifies

All of these must hold, otherwise the game stays emulated and the row says why:

1. The engine classifier (roadmap E1) says Godot, and not C#.
2. The program carries Godot's official version string, such as `4.3.stable.official`. That rules out custom engine builds,
   including builds with an encryption key compiled in. The lane reads the string from the whole program, because it sits about
   three quarters of the way in, and remembers the answer until the program changes.
3. The version is 4.3 or later. Godot's archive has no Windows ARM64 templates for 4.2 and earlier.
4. The data is found:
   - first `<program>.pck`, if it has Godot's header;
   - otherwise any other `.pck` in the program's folder with that header (Wwise sound banks are `.pck` files too);
   - otherwise a pack embedded at the end of the program.
5. The program's folder holds no `.dll` files except Godot's own Direct3D 12 helpers (`D3D12Core.dll`, `d3d12SDKLayers.dll`,
   `dxil.dll`). Any other library is a GDExtension, such as GodotSteam. Those are x64 code that the ARM64 engine cannot load, and
   it would look for them beside its own program anyway.
6. The game starts directly. A Steam game that starts through Steam's client in BCD Dock runs whatever program Steam starts, so its
   row asks for Game details › Steam › Program › The game.

## The download

The template is one member of Godot's release archive:
`https://github.com/godotengine/godot-builds/releases/download/<tag>/Godot_v<tag>_export_templates.tpz`. The archive is about 1 GB
(1,073,228,327 bytes for 4.3). The lane reads only what it needs, using HTTP ranges:

1. the archive's last 64 KB, which hold the end record and, when needed, the zip64 locator;
2. the central directory;
3. the member's local header;
4. the member's compressed bytes, about 24 MB for 4.3 and 29 MB for 4.4.1.

It then inflates the member with Apple's Compression framework and checks the size and CRC-32 against the directory. It also checks
that the PE header says ARM64 (machine `0xAA64`). Only then does it move the file to
`C:\silverspot\engines\godot\<tag>\godot.windows.template_release.arm64.exe`, which is excluded from backups. Nothing in the game's
folder is touched.

Checked here on 2026-12-08: the archives for 4.3-stable and 4.4.1-stable have `templates/windows_release_arm64.exe`, and 4.1.4 and
4.2.2 do not. GitHub's download host serves byte ranges. Inflating 4.3's x64 template the same way gives the exact CRC from the
directory.

The game page's row downloads the template, and so does Prepare, as its first stage, before pipelines and shaders. Prepare's Stop
cancels the download. A failed download leaves the game emulated and is logged.

## At a start

On the lane, before Wine starts (`SilverspotFastLoad.apply`, after the intro rule), the start changes like this:

| What | Before | On the lane |
| --- | --- | --- |
| Program (`MADEIRA_EXE`) | The game's own program | `C:\silverspot\engines\godot\<tag>\godot.windows.template_release.arm64.exe` |
| Arguments (`MADEIRA_ARGS`) | The game's own arguments | `--main-pack "<game folder>\<pack>"`, then the game's own arguments |
| Working folder (`MADEIRA_WORKDIR`) | The game's folder | The game's folder (unchanged) |

Without everything above in place (no classification yet, the template not downloaded, a Dock start), the game starts as before.

## Falling back

A start on the lane falls back in two cases:
- it crashes;
- it ends by itself before its first frame, meaning no present was counted and the player did not quit.

After that, the game's next starts use its own program until the player taps the row's Try again. This is the same rule as the C
runtime lane (roadmap N1).

## Honest limits

- **Not tried on a device.**
- **Rendering is unverified.** Godot 4.3 tries Vulkan first, then Direct3D 12, then OpenGL (ANGLE over Direct3D 11 on Windows ARM64)
  for a Compatibility project. aarch64-windows ships `d3d12.dll`, `d3d11.dll`, `dxgi.dll` and `opengl32.dll`, but no Vulkan loader.
  The first device test should read Godot's own log for the driver it picked.
- **Missed fall backs:** the first-frame rule uses Silverspot's present count. If that count stays at zero on the path Godot uses, a
  start that ended by itself counts as a failure.
- **Games that look beside their program** (`OS.get_executable_path()`), for mods or extra files, find the template's folder on this
  lane instead. Godot's `user://` data does not depend on the program's location.
- **Not covered yet:**
  - Godot C# games wait for roadmap N4, the ARM64 .NET runtime.
  - Godot 3 has no ARM64 templates.
  - Games with GDExtensions stay emulated.
- **Unproven assumption:** the exact-match rule trusts the version string. A build from modified sources that still says
  `official` would get the official engine. The pack format usually refuses a pack made by a different engine, but that is not
  certain.
