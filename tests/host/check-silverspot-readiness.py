#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): the game page's readiness row (roadmap section 9, C3b; app/Madeira/SilverspotReadiness.swift).
"""1. Wiring: Prepare stores this build with each prepared game; the row sits under Prepare's own; the section's headline says
"Prepared" only when the row says ready; the Xcode project; docs and CHANGES.
2. Where swiftc is (macOS): the pure part compiled alone and run: percentages (rounded down, none without a whole), coverage from
M1's block counters or the cache's reused/new line, and the line for each state (an app update, an iOS update, no start yet, a start
under the target)."""
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
A = R / "app/Madeira"
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else "\n" + detail))
    failures += 0 if cond else 1


src = (A / "SilverspotReadiness.swift").read_text()
check(src.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "the file has its SPDX header")
prep = (A / "SilverspotPrepare.swift").read_text()
mark = prep[prep.find("private static func markPrepared("):]
mark = mark[:mark.find("\n    }\n")]
check("SilverspotReadiness.notePrepared(gameID)" in mark, "Prepare stores this build with each prepared game")
group = prep[prep.find("func silverspotPrepareGroup("):]
check(group.find("var rows = [row]") < group.find("if let readiness { rows.append(readiness.row) }") < group.find("silverspotSkipIntroRow"),
      "the row sits right under Prepare's own")
check('readiness?.ready == true ? "Prepared"' in group, "the headline says Prepared only when the row says ready")
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check(pbx.count("SilverspotReadiness.swift") == 6, "in the Xcode project")
check("SilverspotReadiness.swift" in (R / "docs/silverspot/native-cache.md").read_text(), "docs/silverspot/native-cache.md has the row")
check("SilverspotReadiness.swift" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
check("python3 tests/host/check-silverspot-readiness.py" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs this check")

lt = (R / "app/Madeira/SilverspotLaunchTimeline.swift").read_text()
check("        var build: String?\n" in lt and lt.count('if r.build == nil { r.build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion")') == 2,
      "each start's record keeps the build it ran on")
check("measuredSinceUpdate: r?.build != nil && r?.build == SilverspotReadiness.build" in src, "the row compares it with this build")
rw = (R / "app/Madeira/SilverspotRewarm.swift").read_text()
check("static func codeCheck(previous: SilverspotLaunchTimeline.Record?, current: SilverspotLaunchTimeline.Record)" in rw
      and "SilverspotReadiness.fexChanged(" in rw and "d.string(forKey: codeBuildKey) != build" in rw, "Rewarm marks every other game once per build")
check("let previous = Self.last(record.game)\n            Self.save(record)\n            SilverspotRewarm.codeCheck(previous: previous, current: record)" in lt,
      "each finished start is compared with the one before it, off the main thread")
stop = src.find("\nextension SilverspotReadiness {")
check(stop > 0 and src.find("enum SilverspotReadiness {") < stop, "the pure enum comes before the app-side extensions")
if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
typealias S = SilverspotReadiness
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
ok(S.percent(995, 1000) == 99 && S.percent(0, 0) == nil && S.percent(5, 5) == 100, "percent: rounded down, none without a whole")
var c = S.coverage(nativeHit: 900, irHit: 50, blocksNew: 50, codeReused: 1, codeNew: 999, archiveFound: 30, archiveMissed: 10)
ok(c.code == 95 && c.pipelines == 75, "M1's block counters win over the cache's line")
c = S.coverage(nativeHit: nil, irHit: nil, blocksNew: nil, codeReused: 80, codeNew: 20, archiveFound: nil, archiveMissed: nil)
ok(c.code == 80 && c.pipelines == nil, "the cache's line when M1 logged no counters; no pipelines without archive counts")
var l = S.line(prepared: true, appUpdatedSince: false, graphicsStale: false, coverage: S.Coverage(code: 96, pipelines: 100))
ok(l.value == "Code ✓ · Graphics ✓" && l.ready && l.note.contains("code from the cache 96 %"), "prepared, met the target: ready")
l = S.line(prepared: true, appUpdatedSince: false, graphicsStale: false, coverage: S.Coverage(code: 96, pipelines: nil))
ok(l.ready, "a game with no pipeline archive is judged on code alone")
l = S.line(prepared: true, appUpdatedSince: false, graphicsStale: false, coverage: S.Coverage(code: 70, pipelines: 100))
ok(!l.ready && l.value == "Code ✓ · Graphics ✓", "under the target: done but not ready")
l = S.line(prepared: true, appUpdatedSince: true, graphicsStale: false, coverage: S.Coverage(code: 99, pipelines: 99))
ok(!l.ready && l.value.hasPrefix("Code — after the app update"), "an app update undoes Code")
l = S.line(prepared: true, appUpdatedSince: true, measuredSinceUpdate: true, graphicsStale: false, coverage: S.Coverage(code: 95, pipelines: 99))
ok(l.ready && l.value == "Code ✓ · Graphics ✓", "unless a start on the new build found its code in the cache (the same FEX)")
l = S.line(prepared: true, appUpdatedSince: true, measuredSinceUpdate: true, graphicsStale: false, coverage: S.Coverage(code: 40, pipelines: 99))
ok(!l.ready && l.value.hasPrefix("Code — after the app update"), "a start on the new build that translated again: still undone")
l = S.line(prepared: true, appUpdatedSince: true, measuredSinceUpdate: false, graphicsStale: false, coverage: S.Coverage(code: 99, pipelines: 99))
ok(!l.ready, "a high share from a start before the update does not count")
ok(S.fexChanged(previousBuild: "10", previousCode: 95, currentBuild: "11", currentCode: 3), "a new build whose start lost the cache: FEX changed")
ok(!S.fexChanged(previousBuild: "10", previousCode: 95, currentBuild: "11", currentCode: 93), "a new build that kept it: not changed")
ok(!S.fexChanged(previousBuild: "11", previousCode: 95, currentBuild: "11", currentCode: 3), "the same build: never (other causes)")
ok(!S.fexChanged(previousBuild: "10", previousCode: 60, currentBuild: "11", currentCode: 3), "a previous start that had little cached: tells nothing")
ok(!S.fexChanged(previousBuild: nil, previousCode: 95, currentBuild: "11", currentCode: 3) && !S.fexChanged(previousBuild: "10", previousCode: 95, currentBuild: "11", currentCode: nil),
   "a start without a build or counts: tells nothing")
l = S.line(prepared: true, appUpdatedSince: false, graphicsStale: true, coverage: S.Coverage(code: 99, pipelines: 99))
ok(!l.ready && l.value.hasSuffix("Graphics — after the update"), "an iOS update or a new GPU undoes Graphics")
l = S.line(prepared: true, appUpdatedSince: false, graphicsStale: false, coverage: nil)
ok(!l.ready && !l.note.contains("%"), "no start measured: no percentage")
l = S.line(prepared: true, appUpdatedSince: false, graphicsStale: false, coverage: S.Coverage(code: nil, pipelines: nil))
ok(!l.ready && l.note.contains("no cache counts"), "a start without counts says so")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "lane.swift").write_text(src[:stop] + "\n")
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-O", "-o", str(t / "run"), str(t / "lane.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "the pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
