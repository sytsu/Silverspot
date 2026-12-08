#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): checks the .NET lane (roadmap N4; app/Madeira/SilverspotDotnetLane.swift).
"""1. The wiring: the start hook after the Godot lane's, the session end with the other lanes, the game page's row and action, Prepare's
download stage and its Stop, the switch shared with the Godot lane, the Xcode project, the workflow, the doc and its limits.
2. Where swiftc is (macOS): the pure part compiled alone and run on PE files built here (AnyCPU, 32-bit-only, x64-only and ARM64
IL, mixed mode, native x64 and ARM64, PE32 and PE32+), runtimeconfig.json files (framework-dependent, several frameworks,
self-contained), the verdict, the choice, Microsoft's release list (the latest runtime's win-arm64 zip, a foreign host refused) and
SHA-512 against Python's."""
import hashlib
import json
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


lane = read("app/Madeira/SilverspotDotnetLane.swift")
check(lane.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "the lane's file and its header")

# ---- 1. wiring
fast = read("app/Madeira/SilverspotFastLoad.swift")
i, j = fast.find("SilverspotGodotLane.applyAtStart()"), fast.find("SilverspotDotnetLane.applyAtStart()")
check(0 <= i < j and fast[i:j].count("\n") == 1, "the lane is applied at the start, right after the Godot lane (both before Wine)")
check("SilverspotDotnetLane.sessionEnded(crashStatus: crashed ? status : nil, presents: presents, quitRequested: quitRequested)"
      in read("app/Madeira/Library.swift"), "every session end reaches the lane")
prep = read("app/Madeira/SilverspotPrepare.swift")
check("if let dotnet = silverspotDotnetRow(game) { rows.append(dotnet) }" in prep and "if silverspotDotnetSet(setting, for: game) { return true }" in prep,
      "the game page shows the lane, its download and its Try again")
f = prep[prep.find("    private func fetchNativeEngine("):]
f = f[:f.find("\n    }\n")]
check("SilverspotDotnetDownload.shared.start(channel)" in f and "self.afterEngine(game, title: title)" in f,
      "Prepare downloads the runtime before the other stages, which follow")
c = prep[prep.find("    func cancel() {"):]
c = c[:c.find("\n    }\n")]
check("SilverspotDotnetDownload.shared.cancel()" in c, "Prepare's Stop reaches the download")
check("GameProfile(windowsPath: path).get(SilverspotGodotLane.key)" in lane and 'static let key = "engine-lane"' in read("app/Madeira/SilverspotGodotLane.swift"),
      "the switch is engine-lane, shared with the Godot lane")
check("app/Madeira/SilverspotDotnetLane.swift" in read("build/tools/gen-config-catalog.py"), "the catalog names the lane's file")
check("static let passedFamilies: Set<String> = []" in lane, "no engine family is on the lane by default until a device pass")
check('setenv("DOTNET_EnableWriteXorExecute", "0", 1)' in lane and 'unsetenv("DOTNET_EnableWriteXorExecute")' in lane,
      "CoreCLR's double mapping is off for a start on the lane only (N0)")
check("exe.caseInsensitiveCompare(entry.launchWindowsPath) == .orderedSame" in lane,
      "only a start of the game's own program is swapped (not the Wine desktop, a batch file or the services batch)")
check("sha512(zip) == file.sha512" in lane and "allowedHosts" in lane, "the runtime is Microsoft's, its SHA-512 checked")
check("madeira_target_is_native_arm64(madeira_exe, target_machine)" in read("app/Madeira/WineProcessBridge.m"),
      "the bridge still sends an ARM64 program to the aarch64-windows core")
check(read("app/Madeira.xcodeproj/project.pbxproj").count("SilverspotDotnetLane.swift") >= 4, "the file is in the Xcode project")
doc = read("docs/silverspot/dotnet-lane.md")
check(doc.startswith("<!-- SPDX-License-Identifier: GPL-3.0-only -->") and "not tried on a device" in doc.lower()
      and "mscoree" in doc, "docs/silverspot/dotnet-lane.md: what is untried, and the .NET Framework status")
check("ios_native_has_mscoree" in read("build/wineserver/mapping_ios.c"),
      "the wineserver still decides AnyCPU .NET Framework programs by an ARM64 mscoree.dll (what the doc says)")
check("roadmap N4" in read("CHANGES-Silverspot.md"), "CHANGES-Silverspot.md has the entry")
check("tests/host/check-silverspot-dotnet-lane.py" in read(".github/workflows/build-ipa.yml"), "build-ipa.yml runs this check")


# ---- 2. the pure part, run (macOS)
def pe(machine, plus=False, clr=None):
    b = bytearray(0x400)
    b[0:2] = b"MZ"
    struct.pack_into("<I", b, 60, 0x80)
    b[0x80:0x84] = b"PE\0\0"
    opt_size = 240 if plus else 224
    struct.pack_into("<HH", b, 0x84, machine, 1)
    struct.pack_into("<H", b, 0x80 + 20, opt_size)
    opt = 0x80 + 24
    struct.pack_into("<H", b, opt, 0x20B if plus else 0x10B)
    struct.pack_into("<I", b, opt + (108 if plus else 92), 16)
    dirs = opt + (112 if plus else 96)
    sec = opt + opt_size
    b[sec:sec + 8] = b".text\0\0\0"
    struct.pack_into("<IIII", b, sec + 8, 0x200, 0x2000, 0x200, 0x200)
    if clr is not None:
        struct.pack_into("<II", b, dirs + 14 * 8, 0x2008, 72)
        struct.pack_into("<IHH", b, 0x208, 72, 2, 5)
        struct.pack_into("<I", b, 0x208 + 16, clr)
    return bytes(b)


stop = lane.find("\n// MARK: - The game's folder, looked at once per program")
check(lane.find("enum SilverspotDotnetLane {") >= 0 and stop > 0, "the lane's pure enum comes before its app-side extensions")
if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        files = {"anycpu.dll": pe(0x14C, clr=0x1), "x86.dll": pe(0x14C, clr=0x3), "x64il.dll": pe(0x8664, True, clr=0x1),
                 "arm64il.dll": pe(0xAA64, True, clr=0x1), "mixed.dll": pe(0x8664, True, clr=0x0), "native64.dll": pe(0x8664, True),
                 "nativearm.dll": pe(0xAA64, True), "prefer32.dll": pe(0x14C, clr=0x20001)}
        for n, b in files.items():
            (t / n).write_bytes(b)
        (t / "text.dll").write_bytes(b"not a program")
        releases = {"channel-version": "8.0", "latest-runtime": "8.0.11", "releases": [
            {"runtime": {"version": "8.0.11", "files": [
                {"name": "dotnet-runtime-win-x64.zip", "rid": "win-x64", "url": "https://builds.dotnet.microsoft.com/x64.zip", "hash": "a" * 128},
                {"name": "dotnet-runtime-win-arm64.exe", "rid": "win-arm64", "url": "https://builds.dotnet.microsoft.com/a.exe", "hash": "b" * 128},
                {"name": "dotnet-runtime-win-arm64.zip", "rid": "win-arm64",
                 "url": "https://builds.dotnet.microsoft.com/dotnet/Runtime/8.0.11/dotnet-runtime-8.0.11-win-arm64.zip", "hash": "C" * 128}]}},
            {"runtime": {"version": "8.0.10", "files": [
                {"name": "dotnet-runtime-win-arm64.zip", "rid": "win-arm64", "url": "https://builds.dotnet.microsoft.com/old.zip", "hash": "d" * 128}]}}]}
        (t / "releases.json").write_text(json.dumps(releases))
        evil = json.loads(json.dumps(releases))
        evil["releases"][0]["runtime"]["files"][2]["url"] = "https://example.com/dotnet-runtime.zip"
        (t / "evil.json").write_text(json.dumps(evil))
        blob = bytes(range(256)) * 5000
        (t / "blob.bin").write_bytes(blob)
        test = r'''
import Foundation
typealias L = SilverspotDotnetLane
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
let dir = URL(fileURLWithPath: CommandLine.arguments[1])
func k(_ n: String) -> L.Kind { L.kind(L.peInfo(dir.appendingPathComponent(n))) }
ok(k("anycpu.dll") == .anyCPU, "AnyCPU IL (PE32, ILONLY)")
ok(k("prefer32.dll") == .anyCPU, "AnyCPU with 32-bit preferred still runs 64-bit")
ok(k("x86.dll") == .x86IL, "32BITREQUIRED")
ok(k("x64il.dll") == .x64IL, "x64-only IL (PE32+)")
ok(k("arm64il.dll") == .arm64IL, "ARM64 IL")
ok(k("mixed.dll") == .mixed, "mixed mode (no ILONLY)")
ok(k("native64.dll") == .native(0x8664), "native x64")
ok(k("nativearm.dll") == .native(0xAA64), "native ARM64")
ok(k("text.dll") == .notPE, "not a program")

func rc(_ s: String) -> L.RuntimeConfig? { L.runtimeConfig(Data(s.utf8)) }
ok(rc(#"{"runtimeOptions":{"tfm":"net8.0","framework":{"name":"Microsoft.NETCore.App","version":"8.0.0"}}}"#)
   == L.RuntimeConfig(frameworks: ["Microsoft.NETCore.App": "8.0.0"], selfContained: false), "a framework-dependent runtimeconfig")
ok(rc(#"{"runtimeOptions":{"frameworks":[{"name":"Microsoft.NETCore.App","version":"6.0.0"},{"name":"Microsoft.WindowsDesktop.App","version":"6.0.0"}]}}"#)?
   .frameworks.count == 2, "several frameworks")
ok(rc(#"{"runtimeOptions":{"includedFrameworks":[{"name":"Microsoft.NETCore.App","version":"8.0.4"}]}}"#)?.selfContained == true, "self-contained")
ok(rc("not json") == nil, "not JSON")
ok(L.channel("8.0.11") == "8.0" && L.major("10.0.1") == 10, "channel and major")

let fd = L.RuntimeConfig(frameworks: ["Microsoft.NETCore.App": "8.0.0"], selfContained: false)
let good: [String: L.Kind] = ["game.dll": .anyCPU, "fna.dll": .anyCPU, "native.dll": .native(0xAA64), "readme.dll": .notPE]
ok(L.verdict(family: "fna", config: fd, app: "Game.dll", files: good, x64Only: []) == .eligible(channel: "8.0", app: "Game.dll"), "eligible")
func no(_ v: L.Verdict, _ w: String) -> Bool { if case .no(let why) = v { return why.contains(w) }; return false }
ok(no(L.verdict(family: "unity-mono", config: fd, app: "Game.dll", files: good, x64Only: []), "not a .NET"), "another engine")
ok(no(L.verdict(family: "xna", config: nil, app: nil, files: good, x64Only: []), "not a .NET"), "XNA is .NET Framework")
ok(no(L.verdict(family: "dotnet", config: nil, app: nil, files: good, x64Only: []), "Wine Mono"), "no runtimeconfig: .NET Framework")
ok(no(L.verdict(family: "dotnet", config: L.RuntimeConfig(frameworks: ["Microsoft.NETCore.App": "8.0.4"], selfContained: true), app: "Game.dll",
                files: good, x64Only: []), "self-contained"), "self-contained")
ok(no(L.verdict(family: "dotnet", config: L.RuntimeConfig(frameworks: ["Microsoft.NETCore.App": "6.0.0", "Microsoft.WindowsDesktop.App": "6.0.0"],
                                                          selfContained: false), app: "Game.dll", files: good, x64Only: []), "WindowsDesktop"), "WinForms/WPF")
ok(no(L.verdict(family: "dotnet", config: L.RuntimeConfig(frameworks: ["Microsoft.NETCore.App": "3.1.0"], selfContained: false), app: "Game.dll",
                files: good, x64Only: []), ".NET 5"), ".NET Core 3.1 has no ARM64 Windows runtime")
var x64main = good; x64main["game.dll"] = .x64IL
ok(no(L.verdict(family: "dotnet", config: fd, app: "Game.dll", files: x64main, x64Only: []), "any CPU"), "an x64-only main assembly")
var steam = good; steam["steam_api64.dll"] = .native(0x8664); steam["sdl2.dll"] = .native(0x8664)
ok(no(L.verdict(family: "monogame", config: fd, app: "Game.dll", files: steam, x64Only: []), "sdl2.dll, steam_api64.dll"), "native x64 libraries, named")
ok(no(L.verdict(family: "dotnet", config: fd, app: "Game.dll", files: good, x64Only: ["runtimes/win-x64/native/e_sqlite3.dll"]), "e_sqlite3"),
   "a NuGet native library without an ARM64 twin")
ok(no(L.verdict(family: "dotnet", config: fd, app: "Missing.dll", files: good, x64Only: []), "not found"), "no main assembly")

ok(!L.choose(setting: nil, experimentalSpeed: false, family: "dotnet", fellBack: nil).native, "off by default")
ok(L.choose(setting: "native", experimentalSpeed: false, family: nil, fellBack: nil).native, "engine-lane = native")
ok(!L.choose(setting: "emulated", experimentalSpeed: true, family: nil, fellBack: nil).native, "emulated beats experimental-speed")
ok(!L.choose(setting: nil, experimentalSpeed: true, family: nil, fellBack: "crashed").native, "fallen back")

let rf = L.runtimeFile(try! Data(contentsOf: dir.appendingPathComponent("releases.json")))
ok(rf?.version == "8.0.11" && rf?.url.lastPathComponent == "dotnet-runtime-8.0.11-win-arm64.zip" && rf?.sha512 == String(repeating: "c", count: 128),
   "the latest runtime's win-arm64 zip, its hash lowercased")
ok(L.runtimeFile(try! Data(contentsOf: dir.appendingPathComponent("evil.json"))) == nil, "a download from another host is refused")
ok(L.metadataURL("8.0").absoluteString == "https://builds.dotnet.microsoft.com/dotnet/release-metadata/8.0/releases.json", "the release list's URL")
ok((try? L.sha512(dir.appendingPathComponent("blob.bin"))) == CommandLine.arguments[2], "SHA-512")
exit(bad == 0 ? 0 : 1)
'''
        (t / "lane.swift").write_text(lane[:stop] + "\n")
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-o", str(t / "run"), str(t / "lane.swift"), str(t / "main.swift")], capture_output=True, text=True)
        check(r.returncode == 0, "the lane's pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run"), str(t), hashlib.sha512(blob).hexdigest()], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the lane's pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
