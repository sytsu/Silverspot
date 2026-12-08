#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): checks the native C runtime lane (roadmap N1; app/Madeira/SilverspotCRTLane.swift): its hooks, its catalog
# key, and, where swiftc is (macOS), its choice and its PE check run on cases.
import pathlib
import shutil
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
    return (R / rel).read_text(errors="replace")


lane = read("app/Madeira/SilverspotCRTLane.swift")
content = read("app/Madeira/ContentView.swift")
library = read("app/Madeira/Library.swift")
prepare = read("app/Madeira/SilverspotPrepare.swift")
bridge = read("app/Madeira/WineProcessBridge.m")

# ---- wiring
i, j = content.find('if LibraryPrefs.wineVCRT(path) { setenv("MADEIRA_WINE_VCRT", "1", 1)'), content.find("if SilverspotCRTLane.apply(entry)")
check(0 <= i < j and content[i:j].count("\n") == 1, "the lane is applied right after the game's own Wine's C++ runtime switch")
check('if wineVcrt && wineVcrt[0] == \'1\'' in bridge.replace('"', "'") or "wineVcrt[0] == '1'" in bridge,
      "the bridge still reads MADEIRA_WINE_VCRT=1 to keep Wine's runtime")
end = library[library.find("    private func finish() {"):]
a, b = end.find("if AutoTune.enabled && !silverspotAOT { autoTuneSessionEnded() }"), end.find("if !silverspotAOT { silverspotCRTSessionEnded() }")
check(0 <= a < b and end[a:b].count("\n") == 1,
      "every session end reaches the lane, with auto-tune off too (not Prepare's ahead-of-time run, roadmap C4b)")
check("SilverspotCRTLane.sessionEnded(crashStatus: crashed ? status : nil" in library, "the lane hears the crash status and the frame count")
check("if let crt = silverspotCRTRow(game) { rows.append(crt) }" in prepare and "if silverspotCRTSet(setting, for: game) { return true }" in prepare,
      "the game page shows the lane and its Try again")
check('static let passedFamilies: Set<String> = []' in lane, "no engine family is on the lane by default until a device pass")
check("SilverspotEngineStore.known(program: program)" in lane and "static func known(program: URL)" in read("app/Madeira/SilverspotEngineLive.swift"),
      "a start finds its engine family by program")
check('ConfigOption(key: "crt"' in read("app/Madeira/ConfigCatalog.generated.swift"), "crt is in the settings catalog")
check((R / "docs/silverspot/crt-lane.md").is_file() and "not tried on a device" in read("docs/silverspot/crt-lane.md").lower(),
      "docs/silverspot/crt-lane.md says what is untried")
check("roadmap N1" in read("CHANGES-Silverspot.md"), "CHANGES-Silverspot.md has the entry")
check("tests/host/check-silverspot-crt-lane.py" in read(".github/workflows/build-ipa.yml"), "build-ipa.yml runs this check")
pbx = read("app/Madeira.xcodeproj/project.pbxproj")
check(pbx.count("SilverspotCRTLane.swift") >= 4, "the file is in the Xcode project (file, build file, group, sources)")

# ---- the pure part, run (macOS)
swiftc = shutil.which("xcrun")
start, stop = lane.find("enum SilverspotCRTLane {"), lane.find("\nextension SilverspotCRTLane {")
check(0 <= start < stop, "the lane's pure enum comes before its app-side extensions")
if not swiftc:
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
var bad = 0
func expect(_ c: SilverspotCRTLane.Choice, _ lane: SilverspotCRTLane.Lane, _ byRule: Bool, _ why: String, _ what: String) {
    let ok = c.lane == lane && c.byRule == byRule && c.why.contains(why)
    print((ok ? "ok   " : "FAIL ") + what + (ok ? "" : " (\(c))"))
    if !ok { bad += 1 }
}
typealias L = SilverspotCRTLane
expect(L.choose(userSwitch: false, setting: nil, experimentalSpeed: false, family: "unity-mono", fellBack: nil), .native, true, "default", "unset: Microsoft's")
expect(L.choose(userSwitch: true, setting: "native", experimentalSpeed: false, family: nil, fellBack: "x"), .builtin, false, "switch", "the page's switch wins and never falls back")
expect(L.choose(userSwitch: false, setting: " Builtin ", experimentalSpeed: false, family: nil, fellBack: nil), .builtin, true, "crt = builtin", "crt = builtin")
expect(L.choose(userSwitch: false, setting: "builtin", experimentalSpeed: false, family: nil, fellBack: "a start on it crashed"), .native, true, "fell back", "fallen back")
expect(L.choose(userSwitch: false, setting: "native", experimentalSpeed: true, family: nil, fellBack: nil), .native, true, "crt = native", "crt = native beats experimental-speed")
expect(L.choose(userSwitch: false, setting: nil, experimentalSpeed: true, family: nil, fellBack: nil), .builtin, true, "experimental-speed", "experimental-speed = 1")
expect(L.choose(userSwitch: false, setting: "auto", experimentalSpeed: true, family: nil, fellBack: "x"), .native, true, "fell back", "experimental-speed, fallen back")
let dir = FileManager.default.temporaryDirectory.appendingPathComponent("crt-lane-\(getpid())")
try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
func pe(_ machine: UInt16) -> URL {
    var b = [UInt8](repeating: 0, count: 512)
    b[0] = 0x4D; b[1] = 0x5A; b[60] = 0x80
    b[0x80] = 0x50; b[0x81] = 0x45; b[0x84] = UInt8(machine & 0xff); b[0x85] = UInt8(machine >> 8)
    let u = dir.appendingPathComponent("\(machine).exe")
    try? Data(b).write(to: u)
    return u
}
let text = dir.appendingPathComponent("a.txt"); try? Data("hello".utf8).write(to: text)
for (u, want, what) in [(pe(0x8664), true as Bool?, "x64"), (pe(0x14C), false, "i386"), (pe(0xAA64), nil, "ARM64"), (text, nil, "not a PE file")] {
    let got = L.is64(u)
    print((got == want ? "ok   " : "FAIL ") + "is64: " + what)
    if got != want { bad += 1 }
}
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "lane.swift").write_text(lane[:stop] + "\n")
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-o", str(t / "run"), str(t / "lane.swift"), str(t / "main.swift")], capture_output=True, text=True)
        check(r.returncode == 0, "the lane's pure part compiles alone", r.stderr[-1500:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the lane's choice and PE check")

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
