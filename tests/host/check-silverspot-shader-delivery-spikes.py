#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): checks the shader delivery spikes' write-up (roadmap S10; docs/silverspot/shader-delivery-spikes.md).
"""Both verdicts and their conditions; the pieces the Fossilize design builds on are still where it says (the kk-retry shim, the
shader cache folder, S6's manifest format); the changelog entry and the workflow line."""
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


doc = read("docs/silverspot/shader-delivery-spikes.md")
check(doc.startswith("<!-- SPDX-License-Identifier: GPL-3.0-only -->\n<!-- Silverspot (2026-12-08)"), "the write-up and its header")
for part in ["## 1. Fossilize on the KosmicKrisp route", "**Verdict: go, as a brief modelled on S6", "### Why Steam's `.foz` files do not help",
             "## 2. An SODB importer", "**Verdict: wait.**", "### What to watch, and the first step", "## Sources"]:
    check(part in doc, f"the write-up has {part!r}")
check((R / "build/mesa-ios/kk-retry").is_dir(), "the kk-retry shim the recording would live in exists")
check("MESA_SHADER_CACHE_DIR" in read("app/Madeira/SilverspotFastLoad.swift"), "the Mesa shader cache folder the replay would fill is set")
check((R / "build/silverspot-pso/SilverspotPsoManifest.h").exists(), "S6's manifest format the SODB would map to exists")
check("roadmap S10" in read("CHANGES-Silverspot.md"), "the changelog entry")
check("          python3 tests/host/check-silverspot-shader-delivery-spikes.py\n" in read(".github/workflows/build-ipa.yml"),
      "build-ipa.yml runs this check")
print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
