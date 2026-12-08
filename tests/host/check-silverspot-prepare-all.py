#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): Prepare every game (app/Madeira/SilverspotPrepareQueue.swift, SilverspotPrepare.swift, Settings).
# 1. Wiring: the queue chains from the run's end, only in front with nothing running; stopping empties it; the Settings row (not in
#    the preview build); the Xcode project, docs, CHANGES, the IPA build.
# 2. Where swiftc is (macOS): the order and the row's words on cases.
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


q = (R / "app/Madeira/SilverspotPrepareQueue.swift").read_text()
check(q.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)") and "import UIKit" not in q,
      "SPDX header; Foundation only")
p = (R / "app/Madeira/SilverspotPrepare.swift").read_text()
check("didSet { if run == nil, oldValue != nil, !queue.isEmpty { startQueued(after: 8) } }" in p, "the next game when a run ends")
sq = p[p.index("private func startQueued"):]
sq = sq[:sq.index("\n    }\n")]
check("me.run == nil, LibraryModel.shared.current == nil, UIApplication.shared.applicationState == .active" in sq
      and "SilverspotABTest.shared.testing == nil" in sq, "only in front, with nothing running, prepared or measured")
tn = p[p.index("private func takeNext() {"):]
tn = tn[:tn.index("\n    }\n")]
check("game.state.isInstalled else {" in tn and "continue\n" in tn, "a game no longer installed is skipped")
check("SilverspotPrepare.shared.startQueued(after: 5)" in p, "the list goes on when Silverspot comes back to the front")
c = p[p.index("    func cancel() {"):]
check(c.index("queue.removeAll()") < c.index("guard let run else { return }"), "stopping a game empties the list")
check("stale: SilverspotRewarm.isMarked($0.id)" in p and "preparedAt: preparedAt($0.id)" in p, "candidates: prepared and re-warm marks")
s = (R / "app/Madeira/SilverspotSettingsRows.swift").read_text()
check("#if !BCD_PREVIEW\n        SilverspotPrepareAllRow()\n        #endif" in s and 'BCDSettingsID.control(.storage, "prepare-all")' in s,
      "the Settings row, outside the preview build")
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check(pbx.count("SilverspotPrepareQueue.swift") == 6, "in the Xcode project")
doc = R / "docs/silverspot/prepare-all.md"
check(doc.exists() and "Not tried on a device" in doc.read_text(), "docs with limits")
check("SilverspotPrepareQueue.swift" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
check("python3 tests/host/check-silverspot-prepare-all.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs it")

if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
typealias Q = SilverspotPrepareQueue
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
let t = Date(timeIntervalSince1970: 1_000_000)
func g(_ id: String, _ title: String, installed: Bool = true, played: Double? = nil, prepared: Bool = false, stale: Bool = false) -> Q.Candidate {
    Q.Candidate(id: id, title: title, installed: installed, lastPlayed: played.map { t.addingTimeInterval($0) },
                preparedAt: prepared ? t : nil, stale: stale)
}
let order = Q.order([g("a", "Alpha", played: 10), g("b", "beta"), g("c", "Gamma", played: 50), g("d", "Delta", installed: false),
                     g("e", "Echo", played: 99, prepared: true), g("f", "Fox", played: 5, prepared: true, stale: true), g("h", "alpha2")])
ok(order == ["c", "a", "f", "h", "b"], "unprepared or marked, installed; most recently played first, then never played by title: \(order)")
ok(Q.order([]).isEmpty, "nothing to prepare")
var r = Q.row(waiting: 3, running: false)
ok(r.title == "Prepare every game" && r.enabled && r.note.contains("the 3 installed games"), "idle with games waiting")
r = Q.row(waiting: 1, running: false)
ok(r.note.contains("the 1 installed game "), "one game")
r = Q.row(waiting: 0, running: false)
ok(!r.enabled && r.note == "Every installed game is prepared.", "nothing waiting: off")
r = Q.row(waiting: 2, running: true)
ok(r.title == "Stop preparing every game" && r.enabled && r.note.hasPrefix("2 more"), "running")
r = Q.row(waiting: 0, running: true)
ok(r.note == "The last game is being prepared now.", "the last one")
r = Q.row(waiting: 2, running: true, paused: true)
ok(r.title == "Stop preparing every game" && r.enabled && r.note.hasPrefix("2 games wait for Silverspot to open again"), "waiting for the restart")
ok(Q.row(waiting: 1, running: true, paused: true).note.hasPrefix("1 game waits"), "one waiting")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "q.swift").write_text(q)
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-O", "-o", str(t / "run"), str(t / "q.swift"), str(t / "main.swift")], capture_output=True, text=True)
        check(r.returncode == 0, "the pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
