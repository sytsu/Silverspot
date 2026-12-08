#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): checks the lane for a game's own Windows ARM64 build (roadmap N3; app/Madeira/SilverspotArm64Build.swift).
"""1. The wiring: the start hook after the Godot and .NET lanes, the session end beside theirs, the game page's row and its Try again,
the depot rule in SteamAppInfo, the catalog key and experimental-speed's note, the Xcode project, the workflow, the doc.
2. Where swiftc is (macOS): the pure part compiled alone and run on PE files built here: the machine, imports and delay-loads (the old
delay form skipped), the ARM64 suffixes, the pick, the verdict, the choice, the install root, and the bounded folder walk with an x64
library beside the ARM64 build (refused) and an ARM64 one (taken), the redistributables folder skipped."""
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f"\n     {detail}"))
    failures += 0 if cond else 1


def read(rel):
    p = R / rel
    return p.read_text(errors="replace") if p.exists() else ""


lane = read("app/Madeira/SilverspotArm64Build.swift")
check(lane.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "the lane's file and its header")

# ---- 1. wiring
fast = read("app/Madeira/SilverspotFastLoad.swift")
i, j = fast.find("SilverspotDotnetLane.applyAtStart()"), fast.find("SilverspotArm64Build.applyAtStart()")
check(0 <= i < j and fast[i:j].count("\n") == 1, "the lane is applied at the start right after the .NET lane (the engine lanes win)")
check('env("MADEIRA_EXE")?.caseInsensitiveCompare(entry.launchWindowsPath) == .orderedSame' in lane,
      "it acts only while the start still runs the game's own program")
lib = read("app/Madeira/Library.swift")
check("SilverspotArm64Build.sessionEnded(crashStatus: crashed ? status : nil, presents: presents, quitRequested: quitRequested)" in lib,
      "every session end reaches the lane")
prep = read("app/Madeira/SilverspotPrepare.swift")
check("if let arm = silverspotArm64Row(game) { rows.append(arm) }" in prep and "if silverspotArm64Set(setting, for: game) { return true }" in prep,
      "the game page shows the lane and its Try again")
info = read("app/Madeira/SwiftSteam/Library/SteamAppInfo.swift")
check('let arm = os == "windows" && SilverspotArm64Build.takesDepots' in info
      and "(d.osarch.isEmpty || d.osarch == arch || (arm && SilverspotArm64Build.armLike(d.osarch)))" in info,
      "the depot rule takes ARM-looking Windows depots beside the x64 ones when the lane is on")
cat = read("app/Madeira/ConfigCatalog.generated.swift")
check('ConfigOption(key: "steam-arm64"' in cat and '"steam-arm64": {' in read("build/tools/gen-config-catalog.py"),
      "steam-arm64 is in the settings catalog")
es = cat[cat.find('ConfigOption(key: "experimental-speed"'):]
es = es[:es.find("\n")]
check("(steam-arm64)" in es and "SilverspotArm64Build.swift" in es, "experimental-speed names the lane")
pbx = read("app/Madeira.xcodeproj/project.pbxproj")
check(pbx.count("SilverspotArm64Build.swift") == 6, "the Xcode project builds the file", str(pbx.count("SilverspotArm64Build.swift")))
wf = read(".github/workflows/build-ipa.yml")
check("          python3 tests/host/check-silverspot-steam-arm64.py\n" in wf, "build-ipa.yml runs this check")
doc = read("docs/silverspot/steam-arm64.md")
check("Honest limits" in doc and "0xAA64" in doc, "the doc, with its limits")
check("roadmap N3" in read("CHANGES-Silverspot.md"), "the changelog entry")


# ---- 2. the pure part, run (macOS)
def pe_file(machine, imports=(), delay=(), old_delay=()):
    """A minimal PE32+ file: one section at RVA 0x1000 (file 0x400) with the import and delay-load tables and their names."""
    names, blob = {}, bytearray()
    for n in list(imports) + list(delay) + list(old_delay):
        names[n] = 0x1100 + len(blob)
        blob += n.encode() + b"\0"
    imp = b"".join(struct.pack("<5I", 0, 0, 0, names[n], 0) for n in imports) + bytes(20)
    dl = b"".join(struct.pack("<8I", 1, names[n], 0, 0, 0, 0, 0, 0) for n in delay)
    dl += b"".join(struct.pack("<8I", 0, names[n], 0, 0, 0, 0, 0, 0) for n in old_delay) + bytes(32)
    sec = bytearray(0x200)
    sec[0:len(imp)] = imp
    sec[0x80:0x80 + len(dl)] = dl
    sec[0x100:0x100 + len(blob)] = blob
    dos = b"MZ" + bytes(58) + struct.pack("<I", 0x80) + bytes(0x80 - 64)
    coff = b"PE\0\0" + struct.pack("<HHIIIHH", machine, 1, 0, 0, 0, 0xF0, 0x22)
    opt = bytearray(0xF0)
    struct.pack_into("<H", opt, 0, 0x20B)
    struct.pack_into("<I", opt, 108, 16)
    struct.pack_into("<II", opt, 112 + 8 * 1, 0x1000, len(imp))
    struct.pack_into("<II", opt, 112 + 8 * 13, 0x1080, len(dl))
    section = b".idata\0\0" + struct.pack("<IIIIIIHHI", 0x200, 0x1000, 0x200, 0x400, 0, 0, 0, 0, 0)
    head = dos + coff + bytes(opt) + section
    return head + bytes(0x400 - len(head)) + bytes(sec)


stop = lane.find("\n// MARK: - The game's folder, looked at once per program")
check(lane.find("enum SilverspotArm64Build {") >= 0 and stop > 0, "the lane's pure enum comes before its app-side extensions")
if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        g = t / "lib" / "steamapps" / "common" / "Game"
        for sub in ["Bin/Win64", "Bin/WinArm64", "_CommonRedist", "Tools"]:
            (g / sub).mkdir(parents=True)
        (g / "Bin/Win64/Game.exe").write_bytes(pe_file(0x8664, ["KERNEL32.dll", "steam_api64.dll"]))
        (g / "Bin/WinArm64/Game.exe").write_bytes(pe_file(0xAA64, ["KERNEL32.dll", "steam_api64.dll", "kernel32.dll"], ["fmod.dll"], ["old.dll"]))
        (g / "Bin/WinArm64/steam_api64.dll").write_bytes(pe_file(0x8664))
        (g / "_CommonRedist/Game.exe").write_bytes(pe_file(0xAA64))
        (g / "Tools/CrashReporter.exe").write_bytes(pe_file(0xAA64))
        (t / "arm64ok.dll").write_bytes(pe_file(0xAA64))
        test = r'''
import Foundation
typealias A = SilverspotArm64Build
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
let dir = URL(fileURLWithPath: CommandLine.arguments[1])
let g = dir.appendingPathComponent("lib/steamapps/common/Game")
let x64 = g.appendingPathComponent("Bin/Win64/Game.exe"), arm = g.appendingPathComponent("Bin/WinArm64/Game.exe")
ok(A.pe(x64) == A.PE(machine: 0x8664, imports: ["KERNEL32.dll", "steam_api64.dll"]), "an x64 program: machine and imports")
ok(A.pe(arm) == A.PE(machine: 0xAA64, imports: ["KERNEL32.dll", "steam_api64.dll", "fmod.dll"]),
   "an ARM64 program: imports without repeats, delay-loads, the old delay form skipped")
ok(A.pe(dir.appendingPathComponent("arm64ok.dll"))?.imports == [], "a library with empty tables")
ok(A.machine(Data("not a program".utf8)) == nil && A.pe { _, _ in Data(count: 10) } == nil, "not a PE file")
ok(A.armLike("arm64") && A.armLike(" ARM64 ") && A.armLike("aarch64") && !A.armLike("64") && !A.armLike("") && !A.armLike("32"),
   "the osarch values that look like ARM64")
ok(A.withoutArmSuffix("game_arm64") == "game" && A.withoutArmSuffix("game-arm64ec") == "game" && A.withoutArmSuffix("gamearm64") == "game"
   && A.withoutArmSuffix("arm64") == "arm64" && A.withoutArmSuffix("game") == "game", "the ARM64 suffixes")
let ps = [A.Program(path: "Bin/Win64/Game.exe", machine: 0x8664), A.Program(path: "Game_arm64.exe", machine: 0xAA64),
          A.Program(path: "Bin/WinArm64/Game.exe", machine: 0xAA64), A.Program(path: "Game_arm64x.exe", machine: 0xAA64),
          A.Program(path: "Other.exe", machine: 0xAA64)]
ok(A.pick(program: "Bin/Win64/Game.exe", among: ps) == "Bin/WinArm64/Game.exe", "the same name in another folder comes first")
ok(A.pick(program: "Bin/Win64/Game.exe", among: Array(ps.prefix(2))) == "Game_arm64.exe", "then the name with an ARM64 suffix")
ok(A.pick(program: "Bin/Win64/Game.exe", among: [ps[0], ps[3], ps[4]]) == nil, "no ARM64 build: other names and x64 programs are not one")
ok(A.pick(program: "Game.exe", among: [A.Program(path: "game.exe", machine: 0xAA64)]) == nil, "the program itself is not its own build")
ok(A.verdict(programMachine: 0xAA64, pick: "x", foreign: []) == .no("its program is ARM64 already, so it runs natively as it is")
   && A.verdict(programMachine: 0x8664, pick: nil, foreign: []) == .no("its install folder holds no Windows ARM64 build of its program")
   && A.verdict(programMachine: 0x8664, pick: "a.exe", foreign: ["x.dll"])
       == .no("the ARM64 build loads libraries from its folder that are not ARM64 (x.dll)")
   && A.verdict(programMachine: 0x8664, pick: "a.exe", foreign: []) == .eligible("a.exe"), "the verdict")
ok(A.choose(setting: nil, experimentalSpeed: false, fellBack: nil) == A.Choice(native: false, why: "the default")
   && A.choose(setting: nil, experimentalSpeed: true, fellBack: nil) == A.Choice(native: true, why: "experimental-speed = 1")
   && A.choose(setting: " Native", experimentalSpeed: false, fellBack: nil) == A.Choice(native: true, why: "steam-arm64 = native")
   && A.choose(setting: "emulated", experimentalSpeed: true, fellBack: nil).native == false
   && A.choose(setting: "native", experimentalSpeed: true, fellBack: "x") == A.Choice(native: false, why: "fell back: x"), "the choice")
ok(A.installRoot(of: x64).standardizedFileURL.path == g.standardizedFileURL.path, "the install root is the folder under steamapps/common")
ok(A.installRoot(of: URL(fileURLWithPath: "/a/b/c.exe")).path == "/a/b", "elsewhere, the program's folder")
var l = A.scan(program: x64, root: A.installRoot(of: x64))
ok(l.programMachine == 0x8664 && l.pick == "Bin/WinArm64/Game.exe", "the walk finds the ARM64 build and skips the redistributables")
ok(l.foreign == ["steam_api64.dll"], "an x64 library beside it is refused")
try! FileManager.default.removeItem(at: g.appendingPathComponent("Bin/WinArm64/steam_api64.dll"))
try! FileManager.default.copyItem(at: dir.appendingPathComponent("arm64ok.dll"), to: g.appendingPathComponent("Bin/WinArm64/STEAM_API64.DLL"))
l = A.scan(program: x64, root: A.installRoot(of: x64))
ok(l.foreign == [] && A.verdict(programMachine: l.programMachine, pick: l.pick, foreign: l.foreign) == .eligible("Bin/WinArm64/Game.exe"),
   "an ARM64 library beside it (any case) is taken")
l = A.scan(program: arm, root: A.installRoot(of: arm))
ok(l.programMachine == 0xAA64, "an ARM64 program is seen as one")
exit(bad == 0 ? 0 : 1)
'''
        (t / "lane.swift").write_text(lane[:stop] + "\n")
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-O", "-o", str(t / "run"), str(t / "lane.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "the lane's pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run"), str(t)], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the lane's pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
