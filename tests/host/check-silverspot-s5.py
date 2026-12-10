#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): roadmap S5. The master switch experimental-speed is in the catalog, default off; the two cache switches
# that wait for a device test default to it, and a value set by hand in Settings keeps winning.
import pathlib
import re
import sys

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and bool(cond)


rows = (R / "app/Madeira/SilverspotSettingsRows.swift").read_text()
cat = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
gen = (R / "build/tools/gen-config-catalog.py").read_text()
fast = (R / "app/Madeira/SilverspotFastLoad.swift").read_text()
defaults = (R / "app/Madeira/SilverspotDefaults.swift").read_text()
ipa = (R / ".github/workflows/build-ipa.yml").read_text()

m = re.search(r'ConfigOption\(key: "experimental-speed".*?defaultValue: "(\d)"', cat)
check(m is not None and m.group(1) == "0", "experimental-speed is in the catalog, default off")
check('"experimental-speed": {' in gen, "it comes from gen-config-catalog.py's overlay (the catalog is regenerated, not edited)")
check('static var experimentalSpeed: Bool { MadeiraConfig.get("experimental-speed") == "1" }' in rows, "the app reads it from bcd.cfg")
for key in ("dxmt64Key", "psoArchiveKey"):
    check(f"UserDefaults.standard.object(forKey: {key}) as? Bool ?? cachesByDefault" in rows,
          f"{key}: a switch never touched follows fast-starts (the default) or experimental-speed; one set by hand keeps its value")
check("static var cachesByDefault: Bool { (fastStarts || experimentalSpeed) && !plainThisStart }" in rows,
      "the default: fast-starts or experimental-speed, never for a game that fell back")
check(rows.count("On by default with Faster starts for every game.") == 2, "both Settings rows say so")
check('if SilverspotTranslationCache.dxmt64 || SilverspotShaderScavenge.enabled, getenv("SILVERSPOT_DXMT_CACHE_64") == nil {\n            setenv("SILVERSPOT_DXMT_CACHE_64", "1", 0)' in fast,
      "the DXMT switch still reaches the engine (S7's scavenger turns it on too)")
check('if SilverspotTranslationCache.psoArchive { out.append(("pso-archive", "1")) }' in defaults, "pso-archive still goes through Silverspot's defaults")
check("python3 tests/host/check-silverspot-s5.py" in ipa, "the IPA build runs this check")
check((R / "docs/silverspot/cache-switches.md").is_file(), "the device steps are written down")
sys.exit(0 if ok else 1)
