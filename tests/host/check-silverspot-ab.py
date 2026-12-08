#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): the experimental speed-ups measured on one game by itself (app/Madeira/SilverspotABTest.swift).
# Later the same day: any one of five start-up switches, each put back as it was; a line that wins over the switch blocks it.
# 1. Wiring: four starts off/on in turn, each closed after the hold; the setting comes back after, and on stop; it never runs over
#    Prepare (nor Prepare's list over it); the game page row; the Xcode project, docs, CHANGES, the IPA build.
# 2. Where swiftc is (macOS): the comparison on cases (BCD_PREVIEW leaves the run itself out).
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + (("\n" + detail) if detail and not cond else ""))
    failures += 0 if cond else 1


src = (R / "app/Madeira/SilverspotABTest.swift").read_text()
check(src.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "SPDX header and date")
check("static let arms = [false, true, false, true]" in src, "four starts, off and on in turn")
check("r.lever.set(on)" in src and 'set: { MadeiraConfig.set(key, $0 ? "1" : "0") }' in src, "each start sets the switch for its side")
check("private func restore(_ r: Run) { r.lever.restore(r.original) }" in src and src.count("restore(r)") == 2
      and "original: lever.save()" in src, "the player's setting comes back at the end and on stop")
check("UserDefaults.standard.removeObject(forKey: key)" in src, "a Settings switch never touched by hand is left untouched again")
check("if let env, old == nil { unsetenv(env) }" in src, "an env line the run added leaves Silverspot's process with it")
ids = ["experimental-speed", "translation-cache", "native-cache", "dxmt-cache-64", "pso-archive"]
i = src.find("static let switches = [")
check(i > 0 and [src.find(f'Switch(id: "{x}"', i) for x in ids] == sorted(src.find(f'Switch(id: "{x}"', i) for x in ids)
      and all(f'Switch(id: "{x}"' in src for x in ids), "five switches, experimental-speed first (the default)")
for x, key in (("translation-cache", "SilverspotTranslationCache.key"), ("native-cache", '"env.SILVERSPOT_FEX_NATIVECACHE"'),
               ("dxmt-cache-64", "SilverspotTranslationCache.dxmt64Key"), ("pso-archive", "SilverspotTranslationCache.psoArchiveKey")):
    check(f'case "{x}": return defaultsLever({key})' in src or f'case "{x}": return configLever({key}' in src, f"{x} moves its own switch")
check("id == switches[0].id ? game : game + \"|\" + id" in src, "experimental-speed's results keep their old key")
check('"switch": r.sw.id' in src, "a result says which switch it measured")
check("if let why = Self.blocked(sw, path: path) { return why }" in src, "a switch something else holds is not measured")
cat = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check(all(f'key: "{k}"' in cat for k in ("experimental-speed", "env.SILVERSPOT_FEX_NATIVECACHE", "env.SILVERSPOT_DXMT_CACHE_64", "pso-archive")),
      "the keys it reads are in the catalog")
fast = (R / "app/Madeira/SilverspotFastLoad.swift").read_text()
check("if irCacheByUs { unsetenv(SilverspotTranslationCache.env); irCacheByUs = false }" in fast
      and 'if dxmt64ByUs { unsetenv("SILVERSPOT_DXMT_CACHE_64"); dxmt64ByUs = false }' in fast
      and fast.count("irCacheByUs = true") == 1 and fast.count("dxmt64ByUs = true") == 1,
      "a cache switch turned off is off from the next start (the process keeps its environment between games)")
live = (R / "app/Madeira/BCDGamePageLive.swift").read_text()
check(live.find("if silverspotABChoose(setting, to: value, for: game) { return }") >= 0
      and live.find("if silverspotABChoose(") < live.find("if silverspotPrepareSet(setting, for: game) { return }"), "the switch row's choice")
check("now.timeIntervalSince(r.running!) >= SilverspotAB.holdSeconds" in src and "LibraryModel.shared.requestQuit()" in src,
      "each start is closed after the hold")
check("SilverspotPrepare.shared.preparing == nil, SilverspotPrepare.shared.queue.isEmpty" in src, "not while a game is prepared")
check("$0.date >= r.startedAt.addingTimeInterval(-1)" in src, "only the record of this start counts")
check("toLoaded: SilverspotAB.sinceEnvironment(rec.stages, total: rec.total)" in src, "the JIT wait before a start is left out")
p = (R / "app/Madeira/SilverspotPrepare.swift").read_text()
check("rows += silverspotABRows(game)" in p and "if silverspotABSet(setting, for: game) { return true }" in p, "the game page row")
check("SilverspotABTest.shared.testing == nil" in p, "Prepare's list waits for it")
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check(pbx.count("SilverspotABTest.swift") == 6, "in the Xcode project")
check("SilverspotABTest.swift" in (R / "docs/silverspot/device-test-protocol.md").read_text(), "the device test protocol has it")
check("SilverspotABTest.swift" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
check("python3 tests/host/check-silverspot-ab.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs it")

if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
typealias A = SilverspotAB
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
func s(_ on: Bool, _ t: Double, loaded: Bool = true, stutters: Int? = nil, seconds: Double? = nil, code: Int? = nil) -> A.Sample {
    A.Sample(on: on, loaded: loaded, toLoaded: t, stutters: stutters, seconds: seconds, code: code)
}
ok(A.median([3, 1, 2]) == 2 && A.median([4, 1, 2, 3]) == 2.5 && A.median([]) == nil, "median")
var r = A.summary([s(false, 20, stutters: 10, seconds: 120, code: 40), s(true, 15, stutters: 2, seconds: 120, code: 90),
                   s(false, 22, stutters: 14, seconds: 120, code: 60), s(true, 17, stutters: 4, seconds: 120, code: 92)])
ok(r.conclusive && r.value == "24 % faster on", "faster on: \(r.value)")
ok(r.note.contains("21.0 s off, 16.0 s on") && r.note.contains("6.0 a minute off, 1.5 on") && r.note.contains("50 % off, 91 % on"),
   "the note: times, stutter a minute, code: \(r.note)")
r = A.summary([s(false, 10), s(true, 12), s(false, 10), s(true, 12)])
ok(r.value == "20 % slower on" && !r.note.contains("a minute"), "slower on; no stutter line without session numbers")
r = A.summary([s(false, 10), s(true, 10), s(false, 10), s(true, 10)])
ok(r.value == "No change", "no change")
r = A.summary([s(false, 10), s(true, 0, loaded: false), s(false, 10), s(true, 12)])
ok(!r.conclusive && r.value == "Not enough" && r.note.contains("1 of 2 on"), "a side with fewer than two steady starts: not enough")
r = A.summary([s(false, 10, stutters: 1, seconds: 10), s(true, 8, stutters: 1, seconds: 10), s(false, 10, stutters: 1, seconds: 10), s(true, 8, stutters: 1, seconds: 10)])
ok(!r.note.contains("a minute"), "no stutter rate from under 30 s of session")
ok(A.sinceEnvironment(["environment": 40, "loaded": 52.5], total: 60) == 12.5 && A.sinceEnvironment(["loaded": 9], total: 20) == 9
   && A.sinceEnvironment(["environment": 30], total: 50) == 20 && A.sinceEnvironment(["environment": 30, "loaded": 10], total: 50) == 0,
   "from the environment stage (after JIT) to steady frames")
ok(A.named(nil) == A.switches[0] && A.named("pso-archive").id == "pso-archive" && A.named("gone") == A.switches[0], "named, unknown: the default")
ok(A.resultID(game: "g", switch: "experimental-speed") == "g" && A.resultID(game: "g", switch: "pso-archive") == "g|pso-archive", "result keys")
func b(_ id: String, game: [String: String] = [:], config: [String: String] = [:], tc: Bool = true, sc: Bool = false, mf: Bool = false) -> String? {
    A.blocked(id, game: game, config: config, translationCache: tc, scavenger: sc, manifest: mf)
}
ok(A.switches.allSatisfy { b($0.id) == nil }, "nothing holds any switch: all can be measured")
ok(b("translation-cache", config: ["env.SILVERSPOT_FEX_IRCACHE": "C:\\x"])?.contains("bcd.cfg") == true, "bcd.cfg's cache line holds the cache")
ok(b("native-cache", tc: false) != nil && b("native-cache", config: ["env.SILVERSPOT_FEX_NATIVECACHE": "1"]) == nil
   && b("native-cache", game: ["env.SILVERSPOT_FEX_NATIVECACHE": "1"])?.contains("own settings") == true, "kept ARM64 code: needs the cache; the game's line holds it, bcd.cfg's is the one moved")
ok(b("dxmt-cache-64", sc: true) != nil && b("dxmt-cache-64", game: ["env.SILVERSPOT_DXMT_CACHE_64": "0"]) != nil && b("dxmt-cache-64", game: ["env.SILVERSPOT_DXMT_CACHE_64": ""]) == nil,
   "DXMT's cache: the scavenger or a line holds it; an empty line does not")
ok(b("pso-archive", mf: true) != nil && b("pso-archive", config: ["pso-archive": "1"]) != nil, "pipeline archives: the manifest or a line holds them")
ok(b("experimental-speed", config: ["experimental-speed": "1"]) == nil, "experimental-speed is itself the line moved")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "ab.swift").write_text(src)
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-D", "BCD_PREVIEW", "-O", "-o", str(t / "run"), str(t / "ab.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "the pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
