<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-06) -->
# The engine classifier (roadmap E1)

Not tried on a device. The classifier is checked on synthetic game folders on macOS (`tests/host/check-silverspot-engine.py`);
which real games it names right comes from the first device runs.

## What it does

`app/Madeira/SilverspotEngine.swift` looks at a game's installation folder (the Steam folder under `steamapps/common`, else the
program's folder) and names its engine family and version from signatures, never a list of titles:

| Family | Signature | Version from |
| --- | --- | --- |
| LÖVE | `love.dll`, a `.love` file | love.dll's or the fused program's version resource |
| Godot 3/4 | a `.pck` with Godot's header beside the program, or a pack embedded in it | the pack's header; "C#" with GodotSharp.dll |
| Unity (Mono / IL2CPP) | `UnityPlayer.dll`, or a `<name>_Data` folder with Unity's data files; IL2CPP with `GameAssembly.dll` or `il2cpp_data` | the data files' header (`2021.3.16f1`), else UnityPlayer.dll |
| FNA / MonoGame / XNA | `FNA.dll`, `MonoGame.Framework.dll`, `Microsoft.Xna.Framework*.dll` | their version resource; the .NET runtime as the variant |
| .NET Core / 5+ | `*.runtimeconfig.json`, `hostfxr.dll`, `coreclr.dll` | the runtimeconfig |
| Unreal | `Engine/Binaries`, `Content/Paks/*.pak` | the -Shipping program's version resource, when it is 4.x or 5.x |
| GameMaker | `data.win` | the GEN8 chunk's bytecode version |
| RPG Maker MV / MZ | `www/js/rpg_core.js` / `js/rmmz_core.js` | the file's first lines |
| Ren'Py | `renpy/` beside `lib/` | `renpy/vc_version.py`, else `renpy/__init__.py` |
| Source / Source 2 | `bin/engine.dll` with `gameinfo.txt` / `engine2.dll` with `gameinfo.gi` | none |

It also lists open-source libraries found in the folder (SDL2/3, OpenAL Soft, FAudio, FNA3D, Lua 5.1/LuaJIT, zlib, Ogg/Vorbis,
PhysicsFS, Theorafile, MojoShader, libpng, FreeType, Steamworks' steam_api64) with their versions, for the middleware lanes (N2).

## When it runs, where the answer goes

- In the background (a utility queue) when a game page opens or a game starts, and only when the program is new or changed (by
  its modification time). Nothing waits for it.
- Bounded: 4 folders deep, 20,000 entries, 1.5 s, 64 KB of any one file (4 MB of a version resource). Redistributable folders
  (`_CommonRedist`, `redist`...) are skipped and symbolic links are not followed. It never writes into the game's folder.
- Kept per game in `Application Support/Silverspot/Engines.json`, logged once as
  `[engine] steam.367520: Unity (Mono) 2017.4.10f1 from hollow_knight_data; libraries: steam_api64.dll` and shown in the game
  page's Faster starts section as "Engine".
- On by default: it only reads files.

## Limits

- A folder past a bound is classified on what was read, and says "partly read".
- The order decides mixed folders: Unity, then Unreal, Godot, LÖVE, FNA/MonoGame/XNA, .NET, GameMaker, RPG Maker, Ren'Py, Source.
  A game that ships a second engine's files (a Unity game with a Godot tool beside it) gets the first.
- Unreal's version is the -Shipping program's version resource; a studio that stamps its own version there gives none.
- Unity before 5 and custom engines are "Not recognised" (no lane applies to them anyway).
- Nothing reads the answer yet but the game page and the log: the lanes (N1, N2, N4, N7) and the Prepare plan use it when
  they land.
