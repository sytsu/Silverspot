#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): docs/silverspot/device-test-protocol.md (roadmap section 10) stays true to the tree: every page it links
# exists, every switch it names is in the settings catalog, every proposed game but the LÖVE one is in BCD's compatibility list, and
# the bench tool it runs takes the arguments it shows.
import json
import pathlib
import re
import sys

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


doc = (R / "docs/silverspot/device-test-protocol.md").read_text()
check(doc.startswith("<!-- SPDX-License-Identifier: GPL-3.0-only -->\n<!-- Silverspot (2026-12-08)"), "the page has its SPDX header")
pages = set(re.findall(r"`([a-z0-9-]+\.md)`", doc))
missing = sorted(p for p in pages if not (R / "docs/silverspot" / p).is_file())
check(len(pages) >= 15 and not missing, f"every page it links exists ({len(pages)}; missing: {missing})")
gen = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
table = doc[doc.index("## The switches and their pages"):doc.index("## Limits")]
keys = {k for k in re.findall(r"`((?:env\.)?[A-Za-z0-9_-]+)(?: = [^`]*)?`", table) if not k.endswith(".md")}
absent = sorted(k for k in keys if f'ConfigOption(key: "{k}"' not in gen)
check(len(keys) >= 15 and not absent, f"every switch it names is in the catalog ({len(keys)}; absent: {absent})")
compat = {g["title"] for g in json.loads((R / "recommended/compatibility.json").read_text())["documentedGames"]}
games = doc[doc.index("## The games"):doc.index("## For each switch")]
named = ["Slay the Spire 2", "Hollow Knight: Silksong", "Timberborn", "PEAK", "Schedule I", "Megabonk", "Celeste", "Half-Life 2",
         "Kingdom Hearts III", "Batman: Arkham Knight", "Marvel's Spider-Man Remastered", "Undertale", "DELTARUNE", "Pizza Tower",
         "Risk of Rain Returns"]
check(all(n in games for n in named), "the games table names the proposed titles")
check(all(n in compat for n in named), "each proposed title (LÖVE's aside) is in BCD's compatibility list")
check("not in BCD's list" in games, "the LÖVE proposal says it is not in BCD's list")
bench = (R / "tools/silverspot-bench.py").read_text()
check("--gates" in bench and "off.txt on.txt" in bench, "tools/silverspot-bench.py takes the arguments the page shows")
check("python3 tests/host/check-silverspot-device-protocol.py" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs this check")
print("RESULT", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
