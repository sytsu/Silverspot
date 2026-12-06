#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): the engine classifier (roadmap E1; app/Madeira/SilverspotEngine.swift, SilverspotEngineLive.swift). Its
# wiring always; where xcrun swiftc runs (macOS), the classifier itself on synthetic game folders, one per engine family, with real
# headers: a version resource, a Godot pack (beside the program and embedded in it), Unity's data files, data.win, a runtimeconfig.
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ok = True


def check(cond, what, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (f"  -- {detail}" if detail and not cond else ""))
    ok = ok and bool(cond)


core = (APP / "SilverspotEngine.swift").read_text()
live = (APP / "SilverspotEngineLive.swift").read_text()
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
prepare = (APP / "SilverspotPrepare.swift").read_text()
defaults = (APP / "SilverspotDefaults.swift").read_text()
ipa = (R / ".github/workflows/build-ipa.yml").read_text()

check("SilverspotEngine.swift in Sources" in pbx and "SilverspotEngineLive.swift in Sources" in pbx, "the Xcode project builds both files")
check("if let engine = silverspotEngineRow(game) { rows.append(engine) }" in prepare, "the game page's Faster starts section shows the engine")
check("SilverspotEngineStore.refreshAtStart()" in defaults, "a start looks at the folder (in the background) when the program changed")
check("queue.async {" in live and "qos: .utility" in live, "the look runs on a utility queue: nothing waits for it")
check('"Silverspot/Engines.json"' in live and "old.stamp == s" in live, "the answer is kept per game and looked at again after an update")
check("python3 tests/host/check-silverspot-engine.py" in ipa, "the IPA build runs this check")
for word in ("LibraryModel", "LogStore", "UIKit", "SwiftUI", ".write(", "createFile", "removeItem", "moveItem"):
    check(word not in core, f"the classifier is pure Foundation and never writes ({word} absent)")


# ---- synthetic folders
def pe(version=None, extra=b""):
    """A minimal PE: one .rsrc section holding a VS_FIXEDFILEINFO with `version` (four numbers), or none."""
    rsrc = b"\0" * 16
    if version:
        a, b, c, d = version
        ms, ls = (a << 16) | b, (c << 16) | d
        rsrc += struct.pack("<IIIIII", 0xFEEF04BD, 0x00010000, ms, ls, ms, ls) + b"\0" * 28
    dos = b"MZ" + b"\0" * 58 + struct.pack("<I", 64)
    coff = b"PE\0\0" + struct.pack("<HHIIIHH", 0x8664, 1, 0, 0, 0, 0, 0x22)
    section = b".rsrc\0\0\0" + struct.pack("<IIIIIIHHI", len(rsrc), 0x1000, len(rsrc), 512, 0, 0, 0, 0, 0x40000040)
    head = dos + coff + section
    return head + b"\0" * (512 - len(head)) + rsrc + extra


def gdpc(fmt, major, minor, patch, payload=b"\0" * 64):
    return b"GDPC" + struct.pack("<IIII", fmt, major, minor, patch) + payload


def make(root, files):
    for rel, data in files.items():
        p = root / rel
        if rel.endswith("/"):
            p.mkdir(parents=True, exist_ok=True)
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())


pack3 = gdpc(1, 3, 5, 2)
CASES = {
    "unity-il2cpp": ({"Game.exe": pe((1, 0, 0, 0)), "UnityPlayer.dll": pe((2021, 3, 16, 1)), "GameAssembly.dll": pe(),
                      "Game_Data/globalgamemanagers": b"\0" * 20 + b"2021.3.16f1\0" + b"\0" * 40, "Game_Data/il2cpp_data/Metadata/x.dat": b"x"},
                     dict(family="unity-il2cpp", version="2021.3.16f1", evidence="gameassembly.dll")),
    "unity-mono-old": ({"Game.exe": pe(), "Game_Data/Managed/Assembly-CSharp.dll": pe(), "Game_Data/mainData": b"\0" * 20 + b"5.6.7f1\0"},
                       dict(family="unity-mono", version="5.6.7f1")),
    "unity-player-version": ({"Game.exe": pe(), "UnityPlayer.dll": pe((2019, 4, 40, 0)), "MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll": pe()},
                             dict(family="unity-mono", version="2019.4.40", evidence="unityplayer.dll")),
    "godot4-cs": ({"game.exe": pe(), "game.pck": gdpc(2, 4, 2, 1), "data_game_windows_x86_64/GodotSharp.dll": pe()},
                  dict(family="godot", version="4.2.1", variant="C#", evidence="game.pck")),
    "godot3-embedded": ({"game.exe": pe(extra=pack3 + struct.pack("<Q", len(pack3)) + b"GDPC")},
                        dict(family="godot", version="3.5.2", evidence="game.exe (embedded pack)")),
    "wwise-not-godot": ({"game.exe": pe(), "audio/Init.pck": b"AKPK" + b"\0" * 64, "_CommonRedist/dotnet/hostfxr.dll": pe()},
                        dict(family="unknown")),
    "love": ({"game.exe": pe((11, 4, 0, 0)), "love.dll": pe(), "lua51.dll": pe(), "SDL2.dll": pe((2, 28, 5, 0)), "OpenAL32.dll": pe()},
             dict(family="love", version="11.4", evidence="love.dll",
                  libraries={"lua51.dll": "", "sdl2.dll": "2.28.5", "openal32.dll": ""})),
    "fna-net6": ({"Game.exe": pe(), "FNA.dll": pe((23, 3, 0, 0)), "FAudio.dll": pe((23, 3, 0, 0)), "FNA3D.dll": pe(),
                  "Game.runtimeconfig.json": json.dumps({"runtimeOptions": {"tfm": "net6.0", "framework": {"name": "Microsoft.NETCore.App", "version": "6.0.0"}}})},
                 dict(family="fna", version="23.3", variant=".NET 6.0.0", libraries={"faudio.dll": "23.3.0", "fna3d.dll": ""})),
    "monogame": ({"Game.exe": pe(), "MonoGame.Framework.dll": pe((3, 8, 1, 303))}, dict(family="monogame", version="3.8.1.303")),
    "xna": ({"Game.exe": pe(), "Microsoft.Xna.Framework.Game.dll": pe((4, 0, 0, 0))}, dict(family="xna", version="4.0")),
    "dotnet8": ({"Game.exe": pe(), "hostfxr.dll": pe(),
                 "Game.runtimeconfig.json": json.dumps({"runtimeOptions": {"tfm": "net8.0", "includedFrameworks": [{"name": "Microsoft.NETCore.App", "version": "8.0.1"}]}})},
                dict(family="dotnet", version="8.0.1")),
    "unreal4": ({"Game.exe": pe(), "Engine/Binaries/ThirdParty/x.dll": pe(), "Game/Binaries/Win64/Game-Win64-Shipping.exe": pe((4, 27, 2, 0)),
                 "Game/Content/Paks/Game-WindowsNoEditor.pak": b"x"},
                dict(family="unreal", version="4.27.2", evidence="engine/binaries")),
    "unreal5-paks-only": ({"Game/Binaries/Win64/Game-Win64-Shipping.exe": pe((5, 3, 2, 0)), "Game/Content/Paks/pakchunk0-Windows.pak": b"x"},
                          dict(family="unreal", version="5.3.2", evidence="game/content/paks/pakchunk0-windows.pak")),
    "gamemaker": ({"game.exe": pe(), "data.win": b"FORM" + struct.pack("<I", 100) + b"GEN8" + struct.pack("<I", 80) + bytes([0, 17]) + b"\0" * 80},
                  dict(family="gamemaker", version="bytecode 17")),
    "rpgmaker-mv": ({"Game.exe": pe(), "www/js/rpg_core.js": "//===\n// rpg_core.js v1.6.2\n//===\n", "www/index.html": "x"},
                    dict(family="rpgmaker-mv", version="1.6.2")),
    "rpgmaker-mz": ({"Game.exe": pe(), "js/rmmz_core.js": "//===\n// rmmz_core.js v1.4.4\n", "package.json": "{}"},
                    dict(family="rpgmaker-mz", version="1.4.4")),
    "renpy7": ({"Game.exe": pe(), "renpy/__init__.py": "vc_version = 0\nversion_tuple = (7, 4, 11, vc_version)\n", "lib/py2-windows-x86_64/python.exe": pe()},
               dict(family="renpy", version="7.4.11", evidence="renpy")),
    "renpy8": ({"Game.exe": pe(), "renpy/vc_version.py": "branch = 'fix'\nversion = '8.1.3.23091805'\n", "lib/py3-windows-x86_64/": None},
               dict(family="renpy", version="8.1.3")),
    "source": ({"hl2.exe": pe(), "bin/engine.dll": pe(), "hl2/gameinfo.txt": "GameInfo {}"}, dict(family="source", evidence="bin/engine.dll")),
    "source2": ({"game/bin/win64/engine2.dll": pe(), "game/csgo/gameinfo.gi": "x"}, dict(family="source2")),
}

if shutil.which("xcrun") is None:
    print("SKIP the classifier on synthetic folders: xcrun swiftc is on macOS")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "main.swift").write_text('''import Foundation
let args = CommandLine.arguments
var limits = SilverspotEngine.Limits()
if args.count > 2, let n = Int(args[2]) { limits.entries = n }
let r = SilverspotEngine.classify(URL(fileURLWithPath: args[1]), limits: limits)
print(String(data: try! JSONEncoder().encode(r), encoding: .utf8)!)
''')
        shutil.copy(APP / "SilverspotEngine.swift", t / "engine.swift")
        b = subprocess.run(["xcrun", "swiftc", "-swift-version", "5", "-O", "-o", str(t / "run"), str(t / "main.swift"), str(t / "engine.swift")],
                           capture_output=True, text=True)
        check(b.returncode == 0, "SilverspotEngine.swift compiles on its own (pure Foundation)", b.stderr[-1500:])
        if b.returncode == 0:
            def classify(root, entries=None):
                r = subprocess.run([str(t / "run"), str(root)] + ([str(entries)] if entries else []), capture_output=True, text=True, timeout=60)
                return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {"error": r.stderr[-300:]}

            for name, (files, want) in CASES.items():
                root = t / "games" / name
                make(root, {k: v for k, v in files.items() if v is not None})
                for k, v in files.items():
                    if v is None:
                        (root / k).mkdir(parents=True, exist_ok=True)
                got = classify(root)
                bad = {k: (got.get(k), v) for k, v in want.items() if got.get(k) != v}
                check(not bad and got.get("complete") is True, f"{name}: {got.get('family')} {got.get('version', '')} {got.get('variant', '')}".rstrip(),
                      f"got != want: {bad}")
            # A symbolic link is not followed (the link points at the whole case folder).
            love = t / "games" / "love"
            os.symlink(t / "games", love / "link")
            got = classify(love)
            check(got.get("family") == "love" and got.get("complete") is True, "a symbolic link in the folder is not followed")
            # The bounds: a folder larger than the entry bound is "partly read", and says so.
            big = t / "games" / "big"
            make(big, {f"d{i // 50}/f{i}.bin": b"" for i in range(300)} | {"love.dll": pe()})
            got = classify(big, entries=100)
            check(got.get("complete") is False, "a folder past the entry bound is marked partly read")
            # An empty folder: unknown, complete, no libraries.
            (t / "games" / "empty").mkdir()
            got = classify(t / "games" / "empty")
            check(got.get("family") == "unknown" and got.get("complete") is True and got.get("libraries") == {}, "an empty folder is not recognised")
sys.exit(0 if ok else 1)
