#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): brief J1. Enable JIT's result reaches the diagnostics card and the log, the card is on Settings › JIT and in
# the preview app, and the debugger-free pool's TXM gate stays at least as strict as StikDebug's own rule on iOS 27.
import pathlib
import re
import sys

R = pathlib.Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


cv = (APP / "ContentView.swift").read_text()
enable = cv.split("private func enableJIT() {", 1)[1].split("\n    }\n", 1)[0]
check("SilverspotJITDiagnostics.note(method: jitCoordinator.resolvedMethod.title" in enable, "Enable JIT hands its method and result on")
check(enable.index("SilverspotJITDiagnostics.note(") < enable.index("switch result {"), "before either branch returns")
check("SilverspotJITDiagnosticsCard()" in (APP / "BCDJIT.swift").read_text(), "Settings › JIT shows the card")
check('"SilverspotJITDiagnostics.swift"' in (R / "tools/ui-preview.py").read_text(), "the preview app builds it")
diag = (APP / "SilverspotJITDiagnostics.swift").read_text()
imports = set(re.findall(r"^import (\w+)", diag, re.M))
check(imports <= {"Foundation", "SwiftUI"}, f"preview-safe imports ({sorted(imports)})")
check('"[jit] method=' in diag, "one [jit] log line per result")
helper = (APP / "StikJITHelper.swift").read_text()
check('if osMajor >= 27 { return machine != "iPad8,11" && machine != "iPad8,12" }' in helper, "StikDebug's iOS 27 rule is the one copied")
check('if osMajor >= 27 { return .refused(' in helper, "the debugger-free pool is refused on every iOS 27 device (stricter than StikDebug)")
check("iOS 27" in (R / "README.md").read_text(), "the README's requirements name iOS 27")
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check("SilverspotJITDiagnostics.swift in Sources" in pbx, "the app builds it")
sys.exit(0 if ok else 1)
