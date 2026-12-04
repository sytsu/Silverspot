#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): re-warm after an iOS update (brief S3; app/Madeira/SilverspotRewarm.swift). The stamp is checked at launch and
# at each start, a steady start clears a game's mark, the page says so, the automatic run is off by default; where swiftc runs, which
# changes mark games.
import pathlib
import re
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


src = (APP / "SilverspotRewarm.swift").read_text()
check("SilverspotRewarm.check()" in (APP / "SilverspotDefaults.swift").read_text(), "each start compares the stamp")
check("SilverspotRewarm.check()" in (APP / "SilverspotLinks.swift").read_text(), "so does the launch")
check('if how == "loaded" { SilverspotRewarm.warmed(r.game) }' in (APP / "SilverspotLaunchTimeline.swift").read_text(), "a steady start clears the mark")
check("SilverspotRewarm.isMarked(game.id)" in (APP / "SilverspotPrepare.swift").read_text(), "the game page says so")
check("guard old.os != current.os || old.gpu != current.gpu" in src, "an app update alone marks nothing")
m = re.search(r'ConfigOption\(key: "rewarm-after-update".*?defaultValue: "(\d)"', (APP / "ConfigCatalog.generated.swift").read_text())
check(m is not None and m.group(1) == "0", "rewarm-after-update is in the catalog, default off")
check('guard watch == nil, MadeiraConfig.get(autoKey) == "1"' in src, "nothing starts by itself without it")
check("SilverspotRewarm.swift in Sources" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "the app builds it")

HARNESS = r'''
import Foundation
typealias S = SilverspotRewarm
let a = S.Stamp(os: "26.1 / 23B85", app: "740", gpu: "Apple A18 Pro GPU")
var failed = false
func expect(_ c: Bool, _ w: String) { if !c { print("FAIL " + w); failed = true } }
expect(S.change(from: a, to: a) == nil, "no change")
var b = a; b.os = "26.2 / 23C55"
expect(S.change(from: a, to: b) == "iOS 26.1 / 23B85 → 26.2 / 23C55", "iOS")
var c = a; c.app = "741"
expect(S.change(from: a, to: c) == "Silverspot build 740 → 741", "app")
exit(failed ? 1 : 0)
'''
if sys.platform != "darwin":
    print("SKIP the stamp steps: xcrun swiftc is on macOS")
else:
    stamp = re.search(r"(    struct Stamp: Codable, Equatable \{.*?\n    \}\n)", src, re.S).group(1)
    change = re.search(r"(    static func change\(from old: Stamp.*?\n    \}\n)", src, re.S).group(1)
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        (t / "main.swift").write_text(HARNESS)
        (t / "s.swift").write_text("import Foundation\nenum SilverspotRewarm {\n" + stamp + change + "}\n")
        b = subprocess.run(["xcrun", "swiftc", "-swift-version", "5", "-o", str(t / "run"), str(t / "main.swift"), str(t / "s.swift")],
                           capture_output=True, text=True)
        check(b.returncode == 0, "the stamp builds" + ("" if b.returncode == 0 else ": " + b.stderr[-1200:]))
        if b.returncode == 0:
            check(subprocess.run([str(t / "run")]).returncode == 0, "the stamp steps")
sys.exit(0 if ok else 1)
