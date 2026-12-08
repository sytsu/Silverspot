#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): checks the Godot lane (roadmap N7; app/Madeira/SilverspotGodotLane.swift).
"""1. The wiring: the start hook after the intro rule, the session end next to the C runtime lane's, the game page's row and its
action, Prepare's engine stage before the pipeline stage and its Stop, the catalog key, the Xcode project, the workflow, the doc.
2. The reader of Godot's release archive in Python, on a zip64 end record built here, as the Swift code reads it.
3. Where swiftc is (macOS): the pure part compiled alone and run: the version string, the version floor, the release URL, the
verdict and the choice, the end records (classic and zip64), the member's entry and data offset, inflating with its CRC checked, a
damaged archive refused, the PE machine, and the program scan across its 4 MB pieces."""
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f"\n     {detail}"))
    failures += 0 if cond else 1


def read(rel):
    p = R / rel
    return p.read_text(errors="replace") if p.exists() else ""


lane = read("app/Madeira/SilverspotGodotLane.swift")
check(lane.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "the lane's file and its header")

# ---- 1. wiring
fast = read("app/Madeira/SilverspotFastLoad.swift")
i, j = fast.find("SilverspotSkipIntro.applyAtStart()"), fast.find("SilverspotGodotLane.applyAtStart()")
check(0 <= i < j and fast[i:j].count("\n") == 1, "the lane is applied at the start, right after the intro rule (both before Wine)")
lib = read("app/Madeira/Library.swift")
check("SilverspotCRTLane.sessionEnded(crashStatus: crashed ? status : nil, presents: presents, quitRequested: quitRequested)" in lib
      and "SilverspotGodotLane.sessionEnded(crashStatus: crashed ? status : nil, presents: presents, quitRequested: quitRequested)" in lib,
      "every session end reaches the lane with the C runtime lane's verdict data")
prep = read("app/Madeira/SilverspotPrepare.swift")
check("if let godot = silverspotGodotRow(game) { rows.append(godot) }" in prep and "if silverspotGodotSet(setting, for: game) { return true }" in prep,
      "the game page shows the lane, its download and its Try again")
s = prep[prep.find("    func start(_ game: BCDGame, title: String) {"):]
s = s[:s.find("\n    }\n")]
a, b = s.find("if fetchNativeEngine(game, title: title) { return }"), s.find("if rebuildPipelines(game, title: title) { return }")
check(0 <= a < b, "Prepare gets Godot's ARM64 build before its pipeline stage")
ae = prep[prep.find("    private func afterEngine("):]
ae = ae[:ae.find("\n    }\n")]
check("if rebuildPipelines(game, title: title) { return }" in ae and ae.rstrip().endswith("afterPipelines(game, title: title)")
      and "self.afterEngine(game, title: title)" in prep, "after the download, the other stages follow")
c = prep[prep.find("    func cancel() {"):]
c = c[:c.find("\n    }\n")]
check("SilverspotGodotDownload.shared.cancel()" in c, "Prepare's Stop reaches the download")
check('ConfigOption(key: "engine-lane"' in read("app/Madeira/ConfigCatalog.generated.swift")
      and '"engine-lane": {' in read("build/tools/gen-config-catalog.py"), "engine-lane is in the settings catalog")
check("static let passedFamilies: Set<String> = []" in lane, "no engine family is on the lane by default until a device pass")
check('MadeiraConfig.get("experimental-speed") == "1"' in lane, "experimental-speed = 1 turns the lane on")
check("getenv(\"MADEIRA_DOCK_SESSION\") == nil" in lane and "startsSteamGameDirectly" in lane,
      "a start through Steam's client (BCD Dock) keeps its own program")
check('setenv("MADEIRA_WORKDIR", entry.launchDirectory, 1)' in lane and "--main-pack" in lane,
      "on the lane the game's folder stays the working folder and its data goes in --main-pack")
check("C:\\\\silverspot\\\\engines\\\\godot\\\\" in lane, "the template lives outside the game's folder")
bridge = read("app/Madeira/WineProcessBridge.m")
check("madeira_target_is_native_arm64(madeira_exe, target_machine)" in bridge,
      "the bridge still sends an ARM64 program to the aarch64-windows core")
pbx = read("app/Madeira.xcodeproj/project.pbxproj")
check(pbx.count("SilverspotGodotLane.swift") >= 4, "the file is in the Xcode project (file, build file, group, sources)")
doc = read("docs/silverspot/godot-lane.md")
check(doc.startswith("<!-- SPDX-License-Identifier: GPL-3.0-only -->") and "not tried on a device" in doc.lower(),
      "docs/silverspot/godot-lane.md says what is untried")
check("roadmap N7, Godot" in read("CHANGES-Silverspot.md"), "CHANGES-Silverspot.md has the entry")
check("tests/host/check-silverspot-godot-lane.py" in read(".github/workflows/build-ipa.yml"), "build-ipa.yml runs this check")

# ---- 2. the archive reader's logic in Python (a zip64 end record, as Godot's 1 GB archives may need one)
def zip_end(tail):
    i = tail.rfind(b"PK\x05\x06")
    if i < 0:
        return None
    n, size, off = struct.unpack_from("<HII", tail, i + 10)
    if 0xFFFFFFFF in (size, off) or n == 0xFFFF:
        loc = i - 20
        if loc < 0 or tail[loc:loc + 4] != b"PK\x06\x07":
            return None
        return ("zip64", struct.unpack_from("<Q", tail, loc + 8)[0])
    return ("classic", off, size)


rec64 = b"PK\x06\x06" + struct.pack("<QHHIIQQQQ", 44, 45, 45, 0, 0, 3, 3, 0x1234, 0x1_0000_0000)
locator = b"PK\x06\x07" + struct.pack("<IQI", 0, 0x2_0000_0000, 1)
eocd = b"PK\x05\x06" + struct.pack("<HHHHIIH", 0, 0, 0xFFFF, 0xFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0)
z = zip_end(rec64 + locator + eocd)
check(z == ("zip64", 0x2_0000_0000), "a saturated end record leads to the zip64 locator", z)
check(struct.unpack_from("<QQ", rec64, 40) == (0x1234, 0x1_0000_0000), "the zip64 record holds the directory's size, then its offset")

# ---- 3. the pure part, run (macOS)
stop = lane.find("\n// MARK: - The game's folder, looked at once per program")
check(lane.find("enum SilverspotGodotLane {") >= 0 and stop > 0, "the lane's pure enum comes before its app-side extensions")
if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        # A Godot-like archive: the ARM64 template (a PE header with machine 0xAA64, then compressible bytes) among others.
        body = bytearray(b"MZ" + bytes(58) + struct.pack("<I", 0x80) + bytes(0x80 - 64) + b"PE\0\0" + struct.pack("<H", 0xAA64))
        body += bytes(range(256)) * 4096 + b"Godot Engine v4.3.stable.official" * 3
        with zipfile.ZipFile(t / "t.tpz", "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("templates/version.txt", "4.3.stable")
            zf.writestr("templates/windows_release_x86_64.exe", b"x" * 5000)
            zf.writestr("templates/windows_release_arm64.exe", bytes(body))
            zf.writestr("templates/windows_release_arm64_console.exe", b"c" * 100)
        (t / "want.bin").write_bytes(bytes(body))
        (t / "tail64.bin").write_bytes(rec64 + locator + eocd)
        crc = zlib.crc32(bytes(body))
        test = r'''
import Foundation
typealias L = SilverspotGodotLane
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
let dir = URL(fileURLWithPath: CommandLine.arguments[1])

ok(L.build(in: "Godot Engine v4.3.stable.official") == L.Build(version: "4.3", status: "stable", mono: false), "4.3.stable.official")
ok(L.build(in: "x4.4.1.stable.mono.official") == L.Build(version: "4.4.1", status: "stable", mono: true), "a C# build")
ok(L.build(in: "4.3.rc1.official")?.tag == "4.3-rc1", "a release candidate's tag")
ok(L.build(in: "4.3.stable.custom_build") == nil, "a custom engine build is not official")
ok(L.atLeast("4.3", [4, 3]) && L.atLeast("4.4.1", [4, 3]) && L.atLeast("5.0", [4, 3]) && !L.atLeast("4.2.2", [4, 3]) && !L.atLeast("3.6", [4, 3]),
   "ARM64 builds from 4.3")
ok(L.templateURL(L.Build(version: "4.3", status: "stable", mono: false)).absoluteString
   == "https://github.com/godotengine/godot-builds/releases/download/4.3-stable/Godot_v4.3-stable_export_templates.tpz", "the release's URL")

let b43 = L.Build(version: "4.3", status: "stable", mono: false)
ok(L.verdict(family: "godot", variant: nil, build: b43, pack: "game.pck", libraries: ["D3D12Core.dll", "dxil.dll"]) == .eligible(b43, pack: "game.pck"),
   "eligible: Godot's own Direct3D 12 helpers do not count")
func no(_ v: L.Verdict, _ word: String) -> Bool { if case .no(let why) = v { return why.contains(word) }; return false }
ok(no(L.verdict(family: "unity-mono", variant: nil, build: b43, pack: "a.pck", libraries: []), "not a Godot"), "another engine")
ok(no(L.verdict(family: "godot", variant: "C#", build: b43, pack: "a.pck", libraries: []), "C#"), "C# by the classifier")
ok(no(L.verdict(family: "godot", variant: nil, build: L.Build(version: "4.3", status: "stable", mono: true), pack: "a.pck", libraries: []), "C#"),
   "C# by the version string")
ok(no(L.verdict(family: "godot", variant: nil, build: nil, pack: "a.pck", libraries: []), "custom"), "no official version string")
ok(no(L.verdict(family: "godot", variant: nil, build: L.Build(version: "4.2.2", status: "stable", mono: false), pack: "a.pck", libraries: []), "4.3"),
   "4.2 has no ARM64 build")
ok(no(L.verdict(family: "godot", variant: nil, build: b43, pack: nil, libraries: []), ".pck"), "no data")
ok(no(L.verdict(family: "godot", variant: nil, build: b43, pack: "a.pck", libraries: ["libgodotsteam.windows.template_release.x86_64.dll"]),
      "libgodotsteam"), "a GDExtension library")

ok(L.choose(setting: nil, experimentalSpeed: false, family: "godot", fellBack: nil) == L.Choice(native: false, why: "the default"), "off by default")
ok(L.choose(setting: " Native ", experimentalSpeed: false, family: nil, fellBack: nil).native, "engine-lane = native")
ok(!L.choose(setting: "emulated", experimentalSpeed: true, family: nil, fellBack: nil).native, "emulated beats experimental-speed")
ok(L.choose(setting: nil, experimentalSpeed: true, family: nil, fellBack: nil).native, "experimental-speed = 1")
ok(!L.choose(setting: "native", experimentalSpeed: false, family: nil, fellBack: "a start on it crashed").native, "fallen back")

ok(L.crc32(Data("123456789".utf8)) == 0xCBF43926, "CRC-32 check value")
let tail64 = try! Data(contentsOf: dir.appendingPathComponent("tail64.bin"))
ok(L.zipEnd(tail64) == L.ZipEnd(cdOffset: 0, cdSize: 0, zip64End: 0x2_0000_0000), "the zip64 locator")
let rec = tail64.prefix(56)
ok(L.zip64End(rec).map { $0.cdOffset == 0x1_0000_0000 && $0.cdSize == 0x1234 } == true, "the zip64 end record")

let zip = try! Data(contentsOf: dir.appendingPathComponent("t.tpz"))
let tail = zip.suffix(65557)
if let end = L.zipEnd(tail), end.zip64End == nil {
    let cd = zip.subdata(in: Int(end.cdOffset)..<Int(end.cdOffset + end.cdSize))
    if let e = L.centralEntry(cd, named: L.member) {
        ok(e.method == 8 && e.crc == UInt32(CommandLine.arguments[2])!, "the member's entry")
        let header = zip.subdata(in: Int(e.localOffset)..<Int(e.localOffset) + 30)
        if let start = L.dataOffset(header, entryOffset: e.localOffset) {
            let packed = dir.appendingPathComponent("packed.bin"), out = dir.appendingPathComponent("out.exe")
            try! zip.subdata(in: Int(start)..<Int(start + e.compressed)).write(to: packed)
            do {
                try L.unpack(packed, to: out, method: e.method, size: e.size, crc: e.crc)
                ok(try! Data(contentsOf: out) == (try! Data(contentsOf: dir.appendingPathComponent("want.bin"))), "inflated exactly")
            } catch { ok(false, "inflate: \(error)") }
            do { try L.unpack(packed, to: out, method: e.method, size: e.size, crc: e.crc ^ 1); ok(false, "a wrong CRC is refused") }
            catch { ok(true, "a wrong CRC is refused") }
            var cut = try! Data(contentsOf: packed); cut = cut.prefix(cut.count / 2)
            try! cut.write(to: packed)
            do { try L.unpack(packed, to: out, method: e.method, size: e.size, crc: e.crc); ok(false, "a cut archive is refused") }
            catch { ok(true, "a cut archive is refused") }
            ok(L.machine(try! Data(contentsOf: dir.appendingPathComponent("want.bin")).prefix(4096)) == 0xAA64, "the template's machine")
        } else { ok(false, "the local header") }
    } else { ok(false, "the member in the central directory") }
    ok(L.centralEntry(cd, named: "templates/nothing.exe") == nil, "a member that is not there")
} else { ok(false, "the classic end record") }

// The version string across the scan's 4 MB pieces.
var big = Data(count: (4 << 20) - 20)
big.append(Data("Godot Engine v4.4.1.stable.official".utf8))
big.append(Data(count: 1000))
let prog = dir.appendingPathComponent("game.exe")
try! big.write(to: prog)
ok(L.scan(prog) == L.Build(version: "4.4.1", status: "stable", mono: false), "the scan finds the string across two pieces")
try! Data(count: 9 << 20).write(to: prog)
ok(L.scan(prog) == nil, "no string, no build")
exit(bad == 0 ? 0 : 1)
'''
        (t / "lane.swift").write_text(lane[:stop] + "\n")
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-O", "-o", str(t / "run"), str(t / "lane.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "the lane's pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run"), str(t), str(crc)], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the lane's pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
