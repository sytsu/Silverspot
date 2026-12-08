#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): checks the Unity Mono spike's write-up (roadmap N5; docs/silverspot/unity-mono.md).
"""The write-up's verdict, routes, gate and limits; FEX's Mono handling it relies on is still in the tree and keyed by the IR cache;
the changelog entry and the workflow line."""
import pathlib
import sys

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what):
    global failures
    print(("ok   " if cond else "FAIL ") + what)
    failures += 0 if cond else 1


def read(rel):
    p = R / rel
    return p.read_text(errors="replace") if p.exists() else ""


doc = read("docs/silverspot/unity-mono.md")
check(doc.startswith("<!-- SPDX-License-Identifier: GPL-3.0-only -->\n<!-- Silverspot (2026-12-08)"), "the write-up and its header")
for part in ["**Verdict: no-go for now.**", "## Routes", "## Gate", "## Honest limits", "at least 15 % of frame time"]:
    check(part in doc, f"the write-up has {part!r}")
check("MonoHacks" in read("FEX/FEXCore/Source/Interface/Context/Context.h") or not (R / "FEX/FEXCore").exists(),
      "FEX's Mono handling is in the tree (when FEX is checked out)")
check("AreMonoHacksActive()" in read("build/fex-ircache/SilverspotIRCache.cpp"), "the IR cache keys FEX's Mono handling")
check("roadmap N5" in read("CHANGES-Silverspot.md"), "the changelog entry")
check("          python3 tests/host/check-silverspot-unity-mono.py\n" in read(".github/workflows/build-ipa.yml"), "build-ipa.yml runs this check")
print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
