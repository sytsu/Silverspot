#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): games and caches stay out of backups (app/Madeira/SilverspotBackup.swift) and DXMT's caches live in
# Application Support (tools/patch-winemetal-cache-home.py). Fails when BCD names an install root (BCDInstallRoot, installRoot,
# Steam's relative root) that SilverspotBackup does not mark, when a hook is gone, or when the patch no longer applies.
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


backup = (APP / "SilverspotBackup.swift").read_text()
listed = re.findall(r'^\s*"([^"]+)",', backup.split("static let driveFolders", 1)[1].split("]", 1)[0], re.M)
covered = lambda folder: any(folder == f or folder.startswith(f + "/") for f in listed)

roots = set()
for p in APP.rglob("*.swift"):
    t = p.read_text(errors="replace")
    roots |= set(re.findall(r'BCDInstallRoot\(drive: "C", folder: "([^"]+)"\)', t))
    roots |= set(re.findall(r'static let installRoot = "([^"]+)"', t))
steam = re.search(r'static let relativeRoot = "([^"]+)"', (APP / "SteamRuntime.swift").read_text()).group(1)
roots.add(steam + "/steamapps")
# Steam only (SilverspotSteamOnly): BCD's other stores are off, so only Steam's install root has to be listed. External drives are never
# backed up. The other stores' roots are left out on purpose: BCD's checks want each named in one place (check-epic.py).
missing = sorted(r for r in roots if not covered(r) and not r.startswith("External/") and "Steam" in r)
check(not missing, f"Steam's install root is kept out of backups ({sorted(roots)}; missing {missing})")
check(not any(x in (APP / "SilverspotBackup.swift").read_text() for x in ("Epic Games", "GOG Games", "EA Games")),
      "no other store's install root is named here (Steam only; BCD's checks want each in one place)")
check(any(f.startswith("ProgramData/Silverspot") for f in listed), "the translation cache is kept out")
for f in ["users", "Program Files (x86)/Steam/userdata", "Program Files (x86)/Steam/config"]:
    check(not covered(f), f"{f} stays in backups (saves, Steam's userdata)")
check("SilverspotBackup.apply()" in (APP / "MadeiraApp.swift").read_text(), "app start marks them")
fast = (APP / "SilverspotFastLoad.swift").read_text()
check("SilverspotBackup.apply()" in fast and "moveDXMTCache()" in fast, "each game start marks them and moves DXMT's old cache")
check('"Silverspot"' in backup.split("supportFolders", 1)[1].split("\n", 1)[0], "Application Support/Silverspot is kept out")
check('id: "dxmtcache"' in (APP / "StorageModel.swift").read_text(), "Storage lists DXMT's cache")
check("SilverspotCacheRows()" in (APP / "BCDSettingsSections.swift").read_text(), "Storage shows each game's shaders and the backup note")
wf = (R / ".github/workflows/build-ipa.yml").read_text()
check("python3 tools/patch-winemetal-cache-home.py" in wf, "the IPA build patches DXMT's cache home")
cat = (APP / "ConfigCatalog.generated.swift").read_text()
check('key: "env.SILVERSPOT_DXMT_CACHE_HOME"' in cat and 'key: "env.SILVERSPOT_DXMT_CACHE_64"' in cat, "both switches are in the catalog")

sample = '''static bool
use_ios_cache_dir(void) {
  const char *e = getenv("DXMT_IOS_CACHE_DIR");
  if (e && *e)
    return strcmp(e, "0") != 0;
  return ios_wow_base() != 0;
}
  if (![path hasPrefix:@"/"]) {
    NSString *base = NSSearchPathForDirectoriesInDomains(NSCachesDirectory, NSUserDomainMask, YES).firstObject;
    static dispatch_once_t once;
'''
with tempfile.TemporaryDirectory() as d:
    f = pathlib.Path(d) / "cache.c"
    f.write_text(sample)
    first = subprocess.run([sys.executable, str(R / "tools/patch-winemetal-cache-home.py"), str(f)], capture_output=True, text=True)
    out = f.read_text()
    again = subprocess.run([sys.executable, str(R / "tools/patch-winemetal-cache-home.py"), str(f)], capture_output=True, text=True)
    check(first.returncode == 0 and "Silverspot/DXMTCache" in out and "SILVERSPOT_DXMT_CACHE_64" in out, "the patch applies")
    check(again.returncode == 0 and f.read_text() == out, "a second run changes nothing")
sys.exit(0 if ok else 1)
