#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): roadmap R1, the game page's one line from M1's measurements (docs/silverspot/stutter-advice.md).
"""1. The rules in app/Madeira/SilverspotAdvice.swift: what is read, the thresholds, the safety rules (Silverspot only loosens
after the player confirms, and the question names the risk to saves and the re-translation; a loosened profile goes back by itself
after a crash or a start with no frame, and only while it is still the one Silverspot set), the lines are the cache key's.
2. The session's new numbers (SilverspotSessionStats.swift): the median frame from a histogram, the GPU's time per frame from the
meter's reading at "loaded", the frame cap; the GPU meter shared with the HUD.
3. The hooks: the game page's row and action, the session end, the Xcode project, the catalog, the workflow.
4. Where swiftc is (macOS): the pure part compiled with BCDSpeedProfile.swift and run on made-up sessions.
SKIP for part 4 without xcrun swiftc."""
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        ok = False
        if detail:
            print("     " + str(detail)[:2000])
    return cond


adv = (APP / "SilverspotAdvice.swift").read_text()
pure = adv[:adv.index("\n// MARK: - The GPU meter")]
# ---- 1. the rules ---------------------------------------------------------------------------------------------------------------
check("new file: SPDX header and date", adv.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"))
check("the switch: stutter-advice = 0 off, anything else on", 'static let key = "stutter-advice"' in adv
      and "MadeiraConfig.get(key) != \"0\"" in adv)
check("the thresholds: a minute a session, the last three, 3 slow frames a minute, half for a cause, 115 % of the target, GPU under 60 %",
      "static let minSeconds = 60.0, recent = 3" in pure and "static let slowPerMinute = 3.0, majority = 0.5" in pure
      and "static let slack = 1.15, gpuShare = 0.6, defaultFPS = 60" in pure)
check("stutter is named before CPU-bound, code before shaders on a tie",
      pure.index("return .code(perMinute") < pure.index("return .shaders(perMinute") < pure.index("return .cpuBound(")
      and "jit >= pso" in pure)
check("CPU-bound needs both the median frame and the GPU's time, against the frame cap or 60",
      "last.cap ?? defaultFPS" in pure and "m > target * slack, g < gpuShare * m" in pure)
check("only Standard to Fast and Fast to Fastest are suggested (never from Accurate, Battery, Fastest or Custom)",
      re.search(r"case \.standard\?: return \.fast\n\s*case \.fast\?: return \.fastest\n\s*default: return nil", pure) is not None)
check("rule 1: a crash, or an end before the first frame that the player did not ask for, goes back",
      "crashed || (presents == 0 && !quitRequested)" in pure)
end = adv[adv.index("static func sessionEnded(path: String?"):adv.index("\n// MARK: - The game page")]
check("going back only while the profile is still the one Silverspot set; else it forgets its own",
      "now.rawValue == l.to" in end and end.index("setLoosened(nil, path)") < end.index("guard goesBack(")
      and "write(before, path: path)" in end)
page = adv[adv.index("\n// MARK: - The game page"):]
q = page[page.index("case .cpuBound(let fps, let share):"):page.index("/// True when `setting` was the advice row")]
check("the looser profile is a question: saves at risk, re-translation, going back by itself, destructive",
      "corrupt data without any sign, saves included" in q and "re-translates" in q and "goes back to" in q and "destructive: true" in q)
act = page[page.index("func silverspotAdviceSet("):]
cpu = act[act.index("case .cpuBound?:"):act.index("case nil:")]
check("the action writes the profile and remembers what it loosened from",
      "A.write(next, path: path)" in cpu and "A.setLoosened(.init(from: from.rawValue, to: next.rawValue" in cpu)
check("Silverspot never loosens on its own (only the row's action writes a looser profile)",
      adv.count("A.write(next") == 1 and "write(before" in adv)
irc = (R / "build/fex-ircache/SilverspotIRCache.cpp").read_text()
prof = (APP / "BCDSpeedProfile.swift").read_text()
check("the profile's FEX lines are part of the translation cache's key",
      all(k in irc for k in ("FEX_TSOENABLED", "FEX_VECTORTSOENABLED", "FEX_MEMCPYSETTSOENABLED", "FEX_HALFBARRIERTSOENABLED",
                             "FEX_MULTIBLOCK", "FEX_X87REDUCEDPRECISION"))
      and all(f'"env.{k}"' in prof for k in ("FEX_TSOENABLED", "FEX_MULTIBLOCK")))
sh = page[page.index("case .shaders(let perMinute):"):page.index("case .cpuBound(let fps, let share):")]
check("the shader fix asks before turning pso-manifest and shader-scavenge on for every game",
      "for every game" in sh and "question: on ? nil : BCDGameQuestion(" in sh)

# ---- 2. the session's numbers -----------------------------------------------------------------------------------------------------
ss = (APP / "SilverspotSessionStats.swift").read_text()
check("frame times go into a 0.5 ms histogram (to 200 ms) beside M1's window",
      "private var histogram = [UInt32](repeating: 0, count: 400)" in ss and "histogram[min(histogram.count - 1, Int(dt * 2000))] += 1" in ss)
check("the GPU meter is read at loaded and at the end, only when command buffers were counted",
      "SilverspotGPUMeter.session(true)" in ss and "madeira_gpu_meter_busy_seconds() - g.busy" in ss and "presents > 0, buffers > 0" in ss)
check("the meter is released at the end and on a cancelled session", ss.count("SilverspotGPUMeter.session(false)") == 2)
check("[stutter] gains frame-ms= and gpu-ms= at its end (M1's fields keep their order)",
      ss.index('session-s=') < ss.index('" frame-ms=') < ss.index('" gpu-ms='))
tl = (APP / "SilverspotLaunchTimeline.swift").read_text()
check("the record keeps the median frame, the GPU's time and the cap (optional: older files still decode)",
      all(f in tl for f in ("var medianFrameMs: Double?", "var gpuFrameMs: Double?", "var frameCap: Int?")))
hud = (APP / "BCDHUDLive.swift").read_text()
check("the HUD's meter goes through the shared switch", "madeira_gpu_meter_enable" not in hud
      and "SilverspotGPUMeter.hud(false)" in hud and "SilverspotGPUMeter.hud(wantGPU)" in hud)
check("the shared switch is on while either wants it", "madeira_gpu_meter_enable(hudWants || sessionWants ? 1 : 0)" in adv)
med = ss[ss.index("static func medianMs("):]
med = med[:med.index("\n    }\n") + 6]

# ---- 3. hooks ------------------------------------------------------------------------------------------------------------------
prep = (APP / "SilverspotPrepare.swift").read_text()
check("the row is in Faster starts, second, and its action is handled",
      "if let advice = silverspotAdviceRow(game) { rows.insert(advice, at: 1) }" in prep
      and "if silverspotAdviceSet(setting, for: game) { return true }" in prep)
lib = (APP / "Library.swift").read_text()
check("the session end tells R1, with the game's path", "SilverspotAdvice.sessionEnded(path: activeEntry?.windowsPath" in lib)
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check("the Xcode project builds SilverspotAdvice.swift", pbx.count("SilverspotAdvice.swift") == 6)
cat = (APP / "ConfigCatalog.generated.swift").read_text()
check("the catalog lists stutter-advice", 'ConfigOption(key: "stutter-advice"' in cat)
check("the workflow runs this check", re.search(r"^\s*(?:run: )?python3 tests/host/check-silverspot-stutter-advice\.py\s*$",
                                                (R / ".github/workflows/build-ipa.yml").read_text(), re.M) is not None)
doc = (R / "docs/silverspot/stutter-advice.md").read_text()
check("the doc has device steps and honest limits", "## Device steps" in doc and "## Honest limits" in doc)

# ---- 4. the Swift, run ----------------------------------------------------------------------------------------------------------
MAIN = r'''
var failed = false
func expect(_ what: String, _ cond: Bool) { print((cond ? "ok   " : "FAIL ") + what); if !cond { failed = true } }
typealias A = SilverspotAdvice
typealias S = A.Session
expect("nothing measured: no finding", A.finding([]) == nil)
expect("a short session is not read", A.finding([S(seconds: 30, slow: 100, jit: 100)]) == nil)
expect("smooth: no finding", A.finding([S(seconds: 600, slow: 10, jit: 10)]) == nil)
if case .code(let pm)? = A.finding([S(seconds: 600, slow: 60, jit: 40, pso: 15, other: 5)]) { expect("mostly code, 6 a minute", abs(pm - 6) < 0.01) }
else { expect("mostly code", false) }
if case .shaders? = A.finding([S(seconds: 120, slow: 20, jit: 2, pso: 15, other: 3)]) { expect("mostly shaders", true) } else { expect("mostly shaders", false) }
expect("stutter of unknown cause names none", A.finding([S(seconds: 120, slow: 20, jit: 4, pso: 4, other: 12)]) == nil)
expect("a tie goes to code", A.finding([S(seconds: 120, slow: 20, jit: 10, pso: 10)]) == .code(perMinute: 10))
expect("only the last three sessions count",
       A.finding([S(seconds: 600, slow: 600, jit: 600), S(seconds: 600), S(seconds: 600), S(seconds: 600)]) == nil)
if case .cpuBound(let fps, let share)? = A.finding([S(seconds: 300, medianMs: 25, gpuMs: 10)]) {
    expect("CPU-bound at 40 fps with the GPU busy 40 %", abs(fps - 40) < 0.01 && abs(share - 0.4) < 0.01)
} else { expect("CPU-bound", false) }
expect("GPU-bound is not CPU-bound", A.finding([S(seconds: 300, medianMs: 25, gpuMs: 22)]) == nil)
expect("at the frame cap is not CPU-bound", A.finding([S(seconds: 300, medianMs: 33.5, gpuMs: 8, cap: 30)]) == nil)
expect("without the GPU's time, no CPU verdict", A.finding([S(seconds: 300, medianMs: 40)]) == nil)
expect("Standard to Fast, Fast to Fastest", A.looser(than: .standard) == .fast && A.looser(than: .fast) == .fastest)
expect("nothing from Fastest, Accurate, Battery or Custom", A.looser(than: .fastest) == nil && A.looser(than: .accurate) == nil
       && A.looser(than: .battery) == nil && A.looser(than: nil) == nil)
expect("a crash goes back", A.goesBack(crashed: true, presents: 900, quitRequested: true))
expect("no frame, not quit: goes back", A.goesBack(crashed: false, presents: 0, quitRequested: false))
expect("a normal session stays", !A.goesBack(crashed: false, presents: 900, quitRequested: false)
       && !A.goesBack(crashed: false, presents: 0, quitRequested: true))
var h = [UInt32](repeating: 0, count: 400); h[33] = 20; h[50] = 11
expect("histogram median: 16.75 ms", medianMs(h) == 16.75)
expect("under 30 frames: none", medianMs([UInt32](repeating: 0, count: 400)) == nil)
print(failed ? "FAILED" : "PASSED")
exit(failed ? 1 : 0)
'''
swiftc = shutil.which("xcrun") and subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode == 0
if not swiftc:
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        stub = "import Foundation\nenum MadeiraConfig { static func get(_ k: String) -> String? { nil } }\n"
        (t / "stub.swift").write_text(stub)
        (t / "advice.swift").write_text(pure + "\n")
        (t / "profile.swift").write_text((APP / "BCDSpeedProfile.swift").read_text())
        (t / "main.swift").write_text("import Foundation\n" + med.replace("    static func medianMs", "func medianMs") + MAIN)
        b = subprocess.run(["xcrun", "swiftc", "-O", "-o", str(t / "run"), str(t / "stub.swift"), str(t / "advice.swift"),
                            str(t / "profile.swift"), str(t / "main.swift")], capture_output=True, text=True)
        if check("the pure part compiles alone", b.returncode == 0, b.stderr[-3000:]):
            r = subprocess.run([str(t / "run")], capture_output=True, text=True, timeout=60)
            print("\n".join("     " + l for l in r.stdout.splitlines()))
            check("the rules hold on made-up sessions", r.returncode == 0 and "FAIL" not in r.stdout, r.stderr[-1500:])

print("PASS" if ok else "FAILED")
sys.exit(0 if ok else 1)
