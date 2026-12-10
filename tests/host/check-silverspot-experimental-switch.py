#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): Settings › Storage › Faster starts' "Experimental speed-ups" writes bcd.cfg's experimental-speed (the
# master switch of roadmap S5), off by default; the two cache switches it governs are refreshed when it moves; the preview build
# writes nothing; the catalog still documents the key.
import pathlib
import sys

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


rows = (R / "app/Madeira/SilverspotSettingsRows.swift").read_text()
setter = rows[rows.find("static func setExperimentalSpeed(_ on: Bool) {"):]
setter = setter[:setter.find("\n    }\n")]
check('MadeiraConfig.set("experimental-speed", on ? "1" : nil)' in setter, "on writes experimental-speed = 1, off removes the line")
check("#if !BCD_PREVIEW" in setter, "the preview build writes nothing (it has no MadeiraConfig)")
view = rows[rows.find("struct SilverspotTranslationCacheRows: View {"):]
check("@State private var experimental = SilverspotTranslationCache.experimentalSpeed" in view, "the row shows bcd.cfg's value")
first = view.find("BCDSettingsToggleRow(")
ids = [view[i:view.find(")", i) + 1] for i in range(len(view)) if view.startswith("BCDSettingsID.control(", i)]
check(first > 0 and ids[:2] == ['BCDSettingsID.control(.storage, "fast-starts")', 'BCDSettingsID.control(.storage, "experimental-speed")'],
      "it is the second row of Faster starts, after the switch that is on by default (fast-starts, 2026-12-10)")
check("dxmt64 = SilverspotTranslationCache.dxmt64" in view and "psoArchive = SilverspotTranslationCache.psoArchive" in view,
      "the two cache switches that follow it are read again when it moves")
check(rows.count('control(.storage, "experimental-speed")') == 1, "its ID is used once")
gen = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check('ConfigOption(key: "experimental-speed", title: "Speed changes not yet tried on a device", kind: .bool, defaultValue: "0"' in gen,
      "the catalog keeps the key, off by default")
check("Experimental speed-ups" in (R / "docs/silverspot/cache-switches.md").read_text(), "docs/silverspot/cache-switches.md has the row")
check("python3 tests/host/check-silverspot-experimental-switch.py" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs this check")
print("RESULT", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
