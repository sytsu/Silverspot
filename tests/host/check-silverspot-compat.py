#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): opt-in compatibility reports (brief X1). The app sends exactly the fields the intake accepts and nothing
# with the key off; the worker's tests pass under node where node runs.
import pathlib
import re
import shutil
import subprocess
import sys

R = pathlib.Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


src = (APP / "SilverspotCompat.swift").read_text()
worker = (R / "bcd-logs/worker/worker.js").read_text()
fields = re.search(r"struct Report: Codable, Equatable \{(.*?)\n    \}", src, re.S).group(1)
app_fields = re.findall(r"var (\w+):", fields)
accepted = re.findall(r'"(\w+)"', re.search(r"const COMPAT_FIELDS = \[(.*?)\]", worker).group(1))
check(app_fields == accepted, f"the app sends the fields the intake accepts ({app_fields})")
check(not any(w in fields.lower() for w in ("steamid", "account", "name", "path", "user")), "nothing that names a person")
check('guard on, let body' in src and 'guard Self.on, let id' in src and 'guard Self.on, case .steam(let app)?' in src,
      "with compat-reports off nothing is sent or fetched")
m = re.search(r'ConfigOption\(key: "compat-reports".*?defaultValue: "(\d)"', (APP / "ConfigCatalog.generated.swift").read_text())
check(m is not None and m.group(1) == "0", "compat-reports is in the catalog, default off")
check("SilverspotCompat.shared.begin(game: game?.id)" in (APP / "SilverspotLaunchTimeline.swift").read_text(), "a session is watched from the tap")
check("SilverspotCompat.shared.line(for: game.id" in (APP / "SilverspotPrepare.swift").read_text(), "the game page shows the reports")
check('"POST" && url.pathname === "/v1/compat"' in worker and 'url.pathname.startsWith("/v1/compat/")' in worker, "the intake has both routes")
check('trim(env, COMPAT_BUDGET_BYTES, COMPAT_TRIM_TO_BYTES, "compat/")' in worker, "reports are trimmed to a budget")
check("SilverspotCompat.swift in Sources" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "the app builds it")
node = shutil.which("node")
if node:
    r = subprocess.run([node, "--test", str(R / "bcd-logs/worker/worker.test.mjs")], capture_output=True, text=True)
    check(r.returncode == 0, "the worker's tests pass" + ("" if r.returncode == 0 else ": " + r.stdout[-1500:]))
else:
    print("SKIP the worker's tests: no node")
sys.exit(0 if ok else 1)
