#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): roadmap R2, the fixed frame cap paced by the display (docs/silverspot/frame-pacing.md).
"""1. app/Madeira/SilverspotFramePacing.swift: the switch, the presets and their vsync modes (30 -> 3, 40 -> 4 on 120 Hz with DXMT's
mode 4, 60 -> 1, 120 -> 0 on 120 Hz), the lower of the game's limit and the cap wins, other caps stay the governor's.
2. The hooks: LibraryEntry.effectiveFPSMode reads it first (so the vsync mode, BCD_SESSION_HZ and the display intent all follow
without new lines in BCD's own), applyEnvironment tells the governor (MADEIRA_FPS_CAP_PACED) after them; server_ios.c's governor
skips its own wait for a paced cap before it arms; the HUD shows the frame-time target; Settings offers 120; the catalog.
3. Where swiftc is (macOS): the pure part compiled alone and run.
SKIP for part 3 without xcrun swiftc."""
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


fp = (APP / "SilverspotFramePacing.swift").read_text()
pure = fp[:fp.index("\n// MARK: - The session")]
check("new file: SPDX header and date", fp.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"))
check("the switch: 1 on, 0 off, otherwise experimental-speed", 'static let key = "frame-pacing"' in pure
      and 'case "1"?: return true' in pure and 'case "0"?: return false' in pure and "default: return experimentalSpeed" in pure)
check("the presets are 30, 40, 60 and 120", "static let presets = [30, 40, 60, 120]" in pure)
check("30 needs DXMT's mode 3, 40 a 120 Hz panel and mode 4, 120 a 120 Hz panel",
      "case 30: return has30 ? 3 : nil" in pure and "case 40: return has40 && panelHz >= 120 ? 4 : nil" in pure
      and "case 60: return 1" in pure and "case 120: return panelHz >= 120 ? 0 : nil" in pure)
check("the game's own limit wins when it is lower or the same", "gameFPS <= capFPS { return gameMode }" in pure)

# ---- 2. hooks ------------------------------------------------------------------------------------------------------------------
lib = (APP / "Library.swift").read_text()
check("LibraryEntry.effectiveFPSMode reads the paced mode first",
      "var effectiveFPSMode: Int32 { SilverspotFramePacing.sessionMode(for: self) ?? ProMotionIntent.supportedMode(fpsMode) }" in lib)
check("sessionMode never reads effectiveFPSMode (no loop)", "effectiveFPSMode" not in fp.replace("LibraryEntry.effectiveFPSMode", ""))
env = lib[lib.index("    func applyEnvironment() {"):]
check("applyEnvironment tells the governor after the vsync mode and the session's rate",
      env.index("madeira_set_vsync_locked(effectiveFPSMode)") < env.index('setenv("BCD_SESSION_HZ"')
      < env.index("SilverspotFramePacing.applyAtSessionStart(self)"))
start = fp[fp.index("static func applyAtSessionStart("):]
check("the governor's flag is set only for a paced cap, and cleared otherwise",
      start.index("unsetenv(pacedEnv)") < start.index('setenv(pacedEnv, "1", 1)') and 'static let pacedEnv = "MADEIRA_FPS_CAP_PACED"' in fp)
srv = (R / "build/ntdll-unix/server_ios.c").read_text()
gov = srv[srv.index("static void ios_fps_gov_step("):]
check("server_ios.c: a paced cap is not armed (read after the cap, before it arms)",
      gov.index("if (fixed < 10 || fixed > 120) fixed = 0;") < gov.index('getenv( "MADEIRA_FPS_CAP_PACED" )')
      < gov.index("ios_fps_cap = fixed;") and "paced[0] == '1' && !paced[1]" in gov and "fixed = 0;" in gov)
hud = (APP / "BCDHUDLive.swift").read_text()
check("the HUD shows the frame-time target of the cap it already computes",
      "d.limitWords = d.cap.map { SilverspotFramePacing.words(cap: $0, panelHz: UIScreen.main.maximumFramesPerSecond) }" in hud
      and hud.index("d.cap = BCDHUDRules.cap(") < hud.index("SilverspotFramePacing.words("))
check("its words name the ms and an uneven cap", 'String(format: "%.1f ms", 1000 / cap)' in pure and '" uneven"' in pure)
sec = (APP / "BCDSettingsSections.swift").read_text()
check("Settings › Frame cap offers 120", "private let frameCaps = [20, 24, 25, 30, 40, 60, 120]" in sec)
cat = (APP / "ConfigCatalog.generated.swift").read_text()
check("the catalog lists frame-pacing and the governor's flag",
      'ConfigOption(key: "frame-pacing"' in cat and 'ConfigOption(key: "env.MADEIRA_FPS_CAP_PACED"' in cat)
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check("the Xcode project builds SilverspotFramePacing.swift", pbx.count("SilverspotFramePacing.swift") == 6)
check("the workflow runs this check", re.search(r"^\s*(?:run: )?python3 tests/host/check-silverspot-frame-pacing\.py\s*$",
                                                (R / ".github/workflows/build-ipa.yml").read_text(), re.M) is not None)
doc = (R / "docs/silverspot/frame-pacing.md").read_text()
check("the doc has device steps and honest limits", "## Device steps" in doc and "## Honest limits" in doc)

# ---- 3. the Swift, run ----------------------------------------------------------------------------------------------------------
MAIN = r'''
var failed = false
func expect(_ what: String, _ cond: Bool) { print((cond ? "ok   " : "FAIL ") + what); if !cond { failed = true } }
typealias P = SilverspotFramePacing
expect("120 Hz: 30 3, 40 4, 60 1, 120 0", P.mode(cap: 30, panelHz: 120, has40: true) == 3 && P.mode(cap: 40, panelHz: 120, has40: true) == 4
       && P.mode(cap: 60, panelHz: 120, has40: true) == 1 && P.mode(cap: 120, panelHz: 120, has40: true) == 0)
expect("60 Hz: 40 and 120 are not paced", P.mode(cap: 40, panelHz: 60, has40: true) == nil && P.mode(cap: 120, panelHz: 60, has40: true) == nil)
expect("without DXMT's mode 3 or 4, those caps are not paced", P.mode(cap: 30, panelHz: 120, has30: false, has40: true) == nil
       && P.mode(cap: 40, panelHz: 120, has40: false) == nil)
expect("20, 24 and 25 stay the governor's", [20, 24, 25].allSatisfy { P.mode(cap: $0, panelHz: 120, has40: true) == nil })
expect("no cap: nothing", P.session(gameMode: 1, cap: nil, panelHz: 120, has40: true) == nil)
expect("limit 60, cap 40: 40", P.session(gameMode: 1, cap: 40, panelHz: 120, has40: true) == 4)
expect("limit 30, cap 40: the game's 30", P.session(gameMode: 3, cap: 40, panelHz: 120, has40: true) == 3)
expect("uncapped, cap 60: 60", P.session(gameMode: 2, cap: 60, panelHz: 120, has40: true) == 1)
expect("display maximum, cap 120 on 120 Hz: the same mode", P.session(gameMode: 0, cap: 120, panelHz: 120, has40: true) == 0)
expect("limit 60, cap 25: the governor's", P.session(gameMode: 1, cap: 25, panelHz: 120, has40: true) == nil)
expect("even: 40 on 120 Hz, not 40 on 60 Hz", P.even(fps: 40, panelHz: 120) && !P.even(fps: 40, panelHz: 60) && !P.even(fps: 25, panelHz: 120))
expect("words", P.words(cap: 40, panelHz: 120) == "cap 40 · 25.0 ms · 120 Hz" && P.words(cap: 25, panelHz: 120) == "cap 25 · 40.0 ms uneven · 120 Hz")
expect("switch", P.enabled("1", experimentalSpeed: false) && !P.enabled("0", experimentalSpeed: true) && P.enabled(nil, experimentalSpeed: true)
       && !P.enabled(nil, experimentalSpeed: false))
print(failed ? "FAILED" : "PASSED")
exit(failed ? 1 : 0)
'''
swiftc = shutil.which("xcrun") and subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode == 0
if not swiftc:
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        (t / "pacing.swift").write_text(pure + "\n")
        (t / "main.swift").write_text("import Foundation\n" + MAIN)
        b = subprocess.run(["xcrun", "swiftc", "-O", "-o", str(t / "run"), str(t / "pacing.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        if check("the pure part compiles alone", b.returncode == 0, b.stderr[-3000:]):
            r = subprocess.run([str(t / "run")], capture_output=True, text=True, timeout=60)
            print("\n".join("     " + l for l in r.stdout.splitlines()))
            check("the presets hold", r.returncode == 0 and "FAIL" not in r.stdout, r.stderr[-1500:])

print("PASS" if ok else "FAILED")
sys.exit(0 if ok else 1)
