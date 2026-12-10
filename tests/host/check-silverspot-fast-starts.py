#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-10): faster starts for every game by default (app/Madeira/SilverspotFastStart.swift, docs/silverspot/fast-starts.md).
"""1. Wiring: SilverspotFastStart.applyAtStart first in SilverspotFastLoad.apply (the cache switches read plainThisStart after it);
sessionEnded with the lanes in Library.silverspotCRTSessionEnded (so never for the ahead-of-time stage); the game page rows and
their actions; the Settings row; every cache switch's default; the catalog; the Xcode project; the docs and CHANGES.
2. The names the app and the engine share: the environment variables and the check files' suffixes.
3. Where swiftc is (macOS): the pure part compiled alone and run: the switch, the default rule, the game's name, the verdict and
the check files of a game among a folder's names."""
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


lane = (A / "SilverspotFastStart.swift").read_text()
fast = (A / "SilverspotFastLoad.swift").read_text()
rows = (A / "SilverspotSettingsRows.swift").read_text()
lib = (A / "Library.swift").read_text()
prep = (A / "SilverspotPrepare.swift").read_text()
cache = (R / "build/fex-ircache/SilverspotIRCache.cpp").read_text()

a = fast.find("        SilverspotFastStart.applyAtStart()")
check(0 < a < fast.find("SilverspotCacheAge.pruneAtStart()") and a < fast.find("SilverspotTranslationCache.dxmt64") and a < fast.find("        SilverspotDefaults.apply()"),
      "applyAtStart comes before every cache switch is read")
ended = lib[lib.find("private func silverspotCRTSessionEnded()"):]
check("SilverspotFastStart.sessionEnded(crashStatus: crashed ? status : nil, presents: presents, quitRequested: quitRequested)" in ended[:2400],
      "sessionEnded runs with the lanes' (never for the ahead-of-time stage)")
check("if !silverspotAOT { silverspotCRTSessionEnded() }" in lib, "the ahead-of-time stage's session is not judged")
check("rows += silverspotFastStartRows(game)" in prep and "if silverspotFastStartSet(setting, for: game) { return true }" in prep,
      "the game page shows the rows and takes their actions")
check('"Try faster starts again"' in lane and '"Check kept code again"' in lane, "the rows: try again after a fall back, check again after a refusal")

check('static var fastStarts: Bool { MadeiraConfig.get("fast-starts") != "0" }' in rows, "fast-starts: on unless the line says 0")
check('MadeiraConfig.set("fast-starts", on ? nil : "0")' in rows, "the Settings switch: off writes 0, on removes the line")
check("static var cachesByDefault: Bool { (fastStarts || experimentalSpeed) && !plainThisStart }" in rows, "the default of a cache switch nobody set")
view = rows[rows.find("struct SilverspotTranslationCacheRows: View {"):]
check(view.find('BCDSettingsID.control(.storage, "fast-starts")') == view.find("BCDSettingsID.control("), "it is the first row of Faster starts")
check("Not tried on a device yet." in view[:view.find('"experimental-speed")')], "the row says it is untried")
for name, text, want in (
        ("SilverspotAOT.swift", None, 'default: return SilverspotTranslationCache.fastStarts || MadeiraConfig.get("experimental-speed") == "1"'),
        ("SilverspotPipelineRebuild.swift", None, "default: return SilverspotTranslationCache.cachesByDefault"),
        ("SilverspotShaderScavenge.swift", None, "default: return SilverspotTranslationCache.cachesByDefault"),
        ("SilverspotCacheAge.swift", None, "experimentalSpeed: SilverspotTranslationCache.fastStarts || SilverspotTranslationCache.experimentalSpeed"),
        ("SilverspotDefaults.swift", None, 'if SilverspotTranslationCache.cachesByDefault, getenv("SILVERSPOT_FEX_CODEMAP") == nil'),
        ("SilverspotDefaults.swift", None, 'if SilverspotTranslationCache.fastStarts || SilverspotTranslationCache.experimentalSpeed, getenv("SILVERSPOT_FEX_IRCACHE_SOURCE") == nil')):
    check(want in (A / name).read_text(), f"{name}: on with fast-starts")
for key in ("dxmt64Key", "psoArchiveKey"):
    check(f"UserDefaults.standard.object(forKey: {key}) as? Bool ?? cachesByDefault" in rows, f"{key}: on with fast-starts unless set by hand")
check('default: return MadeiraConfig.get("experimental-speed") == "1"' not in (A / "SilverspotAOT.swift").read_text(), "the ahead-of-time stage no longer waits for experimental-speed")
for lane_file in ("SilverspotCRTLane.swift", "SilverspotGodotLane.swift", "SilverspotDotnetLane.swift", "SilverspotArm64Build.swift", "SilverspotDLLCompat.swift"):
    check("fastStarts" not in (A / lane_file).read_text() and "cachesByDefault" not in (A / lane_file).read_text(),
          f"{lane_file}: the lane stays behind experimental-speed")

# the names both sides use
check('static let envName = "SILVERSPOT_FEX_NATIVECACHE"' in lane and 'setenv(envName, "auto", 1)' in lane and 'strcmp(Mode, "auto") == 0' in cache,
      "the app asks for auto, the engine knows it")
check('static let gameEnv = "SILVERSPOT_FEX_NATIVECACHE_GAME"' in lane and 'getenv("SILVERSPOT_FEX_NATIVECACHE_GAME")' in cache, "the game's name reaches the engine")
check('Stem + ".ssnt"' in cache and 'Stem + ".ssnd"' in cache and 'hasSuffix(".ssnd")' in lane and 'hasSuffix(".ssnt")' in lane and 'Stem += \'-\';' in cache
      and 'name.contains("-" + gameID + ".")' in lane, "the check files: <cache file>-<game>.ssnt and .ssnd on both sides")
check("%s %llu\\n" in cache and "split(whereSeparator:" in lane, "the count is the last word of the .ssnt file on both sides")
check("getenv(envName) == nil" in lane and "if nativeByUs { unsetenv(envName); unsetenv(gameEnv); nativeByUs = false }" in lane,
      "a line the player wrote wins, and what the app set is taken back at the next start")
age = (A / "SilverspotCacheAge.swift").read_text()
check('f.name.hasSuffix(".ssnt") || f.name.hasSuffix(".ssnd")' in age, "a removed cache file's check files go with it")

catalog = (R / "build/tools/gen-config-catalog.py").read_text()
generated = (A / "ConfigCatalog.generated.swift").read_text()
check('"fast-starts": {' in catalog and 'ConfigOption(key: "fast-starts"' in generated, "fast-starts is in the catalog (gen-config-catalog.py ran)")
check('("auto", "Automatic")' in catalog and "256 came out" in catalog, "the catalog explains auto")
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check(pbx.count("SilverspotFastStart.swift") == 6, "in the Xcode project (file, build file, group, sources)")
check("tests/host/check-silverspot-fast-starts.py" in (R / ".github/workflows/build-ipa.yml").read_text(), "build-ipa.yml runs this check")
doc = R / "docs/silverspot/fast-starts.md"
check(doc.is_file() and "not tried on a device" in doc.read_text().lower() and "Try faster starts again" in doc.read_text() and "256" in doc.read_text(),
      "docs/silverspot/fast-starts.md says what is on, what checks it and what is untried")
check("SilverspotFastStart.swift" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")

stop = lane.find("\nextension SilverspotFastStart {")
check(lane.find("enum SilverspotFastStart {") >= 0 and stop > 0, "the pure enum comes before its app-side extensions")
if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
typealias F = SilverspotFastStart
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
ok(F.enabled(nil) && F.enabled("1") && F.enabled("yes") && !F.enabled("0"), "fast-starts: only 0 is off")
ok(F.byDefault(fastStarts: nil, experimentalSpeed: false, fellBack: false), "no lines at all: the caches are on")
ok(!F.byDefault(fastStarts: "0", experimentalSpeed: false, fellBack: false), "fast-starts = 0: off")
ok(F.byDefault(fastStarts: "0", experimentalSpeed: true, fellBack: false), "experimental-speed turns them on again")
ok(!F.byDefault(fastStarts: nil, experimentalSpeed: true, fellBack: true), "a game that fell back starts plain either way")
ok(F.gameID("C:\\Games\\A\\a.exe") == F.gameID("c:\\games\\a\\A.EXE"), "the game's name ignores case")
ok(F.gameID("C:\\Games\\A\\a.exe") != F.gameID("C:\\Games\\B\\a.exe"), "two games, two names")
let id = F.gameID("C:\\Games\\A\\a.exe")
ok(id.count == 16 && id.allSatisfy { $0.isHexDigit }, "16 hex digits (the engine keeps letters and digits)")
ok(F.gameID("") == "cbf29ce484222325", "FNV-1a")
ok(F.verdict(fast: true, plain: false, crashStatus: 0xC0000005, presents: 900, quitRequested: false) == .fallBack("a start with faster starts crashed (c0000005)"),
   "a crash with them on falls back")
ok(F.verdict(fast: true, plain: false, crashStatus: nil, presents: 0, quitRequested: false) == .fallBack("a start with faster starts ended before its first frame"),
   "an end before the first frame falls back")
ok(F.verdict(fast: true, plain: false, crashStatus: nil, presents: 0, quitRequested: true) == .none, "a quit the player asked for does not")
ok(F.verdict(fast: true, plain: false, crashStatus: nil, presents: 40, quitRequested: false) == .none, "a game that drew and ended does not")
ok(F.verdict(fast: false, plain: true, crashStatus: 0xC0000005, presents: 0, quitRequested: false) == .restore, "a plain start that crashes too clears the fall back")
ok(F.verdict(fast: false, plain: true, crashStatus: nil, presents: 500, quitRequested: true) == .none, "a plain start that went well keeps it")
ok(F.verdict(fast: false, plain: false, crashStatus: 0xC0000005, presents: 0, quitRequested: false) == .none, "fast-starts off: nothing to judge")
let names = ["x64-0123456789abcdef.ssir", "x64-0123456789abcdef-\(id).ssnt", "x86-0123456789abcdef-\(id).ssnt", "x64-0123456789abcdef-ffffffffffffffff.ssnd", "maps"]
let counts: (String) -> Int = { $0.hasPrefix("x64") ? 300 : 12 }
ok(F.checkState(names: names, gameID: id, counts: counts) == (false, 300), "a game's check: its own files only, the highest count")
ok(F.checkState(names: names, gameID: "ffffffffffffffff", counts: counts) == (true, 0), "another game's refusal is its own")
ok(F.checkState(names: [], gameID: id, counts: counts) == (false, 0), "no files, no state")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "lane.swift").write_text(lane[:stop] + "\n")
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
