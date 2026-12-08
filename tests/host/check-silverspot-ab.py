#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): the experimental speed-ups measured on one game by itself (app/Madeira/SilverspotABTest.swift).
# 1. Wiring: four starts off/on in turn, each closed after the hold; the setting comes back after, and on stop; it never runs over
#    Prepare (nor Prepare's list over it); the game page row; the Xcode project, docs, CHANGES, the IPA build.
# 2. Where swiftc is (macOS): the comparison on cases (BCD_PREVIEW leaves the run itself out).
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + (("\n" + detail) if detail and not cond else ""))
    failures += 0 if cond else 1


src = (R / "app/Madeira/SilverspotABTest.swift").read_text()
check(src.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "SPDX header and date")
check("static let arms = [false, true, false, true]" in src, "four starts, off and on in turn")
check('MadeiraConfig.set("experimental-speed", on ? "1" : "0")' in src, "each start sets experimental-speed for its side")
check('private func restore(_ r: Run) { MadeiraConfig.set("experimental-speed", r.original) }' in src
      and src.count("restore(r)") == 2, "the player's setting comes back at the end and on stop")
check("now.timeIntervalSince(r.running!) >= SilverspotAB.holdSeconds" in src and "LibraryModel.shared.requestQuit()" in src,
      "each start is closed after the hold")
check("SilverspotPrepare.shared.preparing == nil, SilverspotPrepare.shared.queue.isEmpty" in src, "not while a game is prepared")
check("$0.date >= r.startedAt.addingTimeInterval(-1)" in src, "only the record of this start counts")
p = (R / "app/Madeira/SilverspotPrepare.swift").read_text()
check("rows.append(silverspotABRow(game))" in p and "if silverspotABSet(setting, for: game) { return true }" in p, "the game page row")
check("SilverspotABTest.shared.testing == nil" in p, "Prepare's list waits for it")
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check(pbx.count("SilverspotABTest.swift") == 6, "in the Xcode project")
check("SilverspotABTest.swift" in (R / "docs/silverspot/device-test-protocol.md").read_text(), "the device test protocol has it")
check("SilverspotABTest.swift" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
check("python3 tests/host/check-silverspot-ab.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs it")

if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
typealias A = SilverspotAB
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
func s(_ on: Bool, _ t: Double, loaded: Bool = true, stutters: Int? = nil, seconds: Double? = nil, code: Int? = nil) -> A.Sample {
    A.Sample(on: on, loaded: loaded, toLoaded: t, stutters: stutters, seconds: seconds, code: code)
}
ok(A.median([3, 1, 2]) == 2 && A.median([4, 1, 2, 3]) == 2.5 && A.median([]) == nil, "median")
var r = A.summary([s(false, 20, stutters: 10, seconds: 120, code: 40), s(true, 15, stutters: 2, seconds: 120, code: 90),
                   s(false, 22, stutters: 14, seconds: 120, code: 60), s(true, 17, stutters: 4, seconds: 120, code: 92)])
ok(r.conclusive && r.value == "24 % faster on", "faster on: \(r.value)")
ok(r.note.contains("21.0 s off, 16.0 s on") && r.note.contains("6.0 a minute off, 1.5 on") && r.note.contains("50 % off, 91 % on"),
   "the note: times, stutter a minute, code: \(r.note)")
r = A.summary([s(false, 10), s(true, 12), s(false, 10), s(true, 12)])
ok(r.value == "20 % slower on" && !r.note.contains("a minute"), "slower on; no stutter line without session numbers")
r = A.summary([s(false, 10), s(true, 10), s(false, 10), s(true, 10)])
ok(r.value == "No change", "no change")
r = A.summary([s(false, 10), s(true, 0, loaded: false), s(false, 10), s(true, 12)])
ok(!r.conclusive && r.value == "Not enough" && r.note.contains("1 of 2 on"), "a side with fewer than two steady starts: not enough")
r = A.summary([s(false, 10, stutters: 1, seconds: 10), s(true, 8, stutters: 1, seconds: 10), s(false, 10, stutters: 1, seconds: 10), s(true, 8, stutters: 1, seconds: 10)])
ok(!r.note.contains("a minute"), "no stutter rate from under 30 s of session")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "ab.swift").write_text(src)
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-D", "BCD_PREVIEW", "-O", "-o", str(t / "run"), str(t / "ab.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "the pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
