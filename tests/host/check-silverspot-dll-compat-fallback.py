#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): the ARM64EC middleware's fall back (roadmap N2's open item, app/Madeira/SilverspotDLLCompat.swift).
"""1. Wiring: applyAtStart right after SilverspotDefaults.apply in SilverspotFastLoad; every log line through line(); sessionEnded with the
other lanes in Library.silverspotCRTSessionEnded (so never for the ahead-of-time stage); the game page row and its action in Prepare's
section; the Xcode project; the docs and CHANGES.
2. The log line the lane reads is the one build/wineserver/dll_compat.c writes ("[dll-compat] <name> <version> mapped as ARM64EC ...").
3. Where swiftc is (macOS): the pure part compiled alone and run: the rule (experimental-speed without an env line of the game's or
bcd.cfg's), the names read from log lines, and the verdict (a crash or an end before the first frame with something mapped; never
without, never for a player's own line, never after a quit the player asked for)."""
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


lane = (A / "SilverspotDLLCompat.swift").read_text()
check(lane.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "the lane has its SPDX header")
fast = (A / "SilverspotFastLoad.swift").read_text()
d, c = fast.find("        SilverspotDefaults.apply()"), fast.find("        SilverspotDLLCompat.applyAtStart()")
check(0 < d < c and fast[d:c].count("\n") == 1, "applyAtStart runs right after SilverspotDefaults.apply, which sets MADEIRA_DLL_COMPAT by the rule")
log = (A / "LogStore.swift").read_text()
h = log.find("private func handleRawLine(_ raw: String) {")
check(h > 0 and "SilverspotDLLCompat.line(raw)" in log[h:h + 400], "every log line reaches line(), before the display filter")
lib = (A / "Library.swift").read_text()
s = lib.find("private func silverspotCRTSessionEnded() {")
body = lib[s:lib.find("\n    }\n", s)]
check("SilverspotDLLCompat.sessionEnded(crashStatus: crashed ? status : nil, presents: presents, quitRequested: quitRequested)   // roadmap N2" in body,
      "sessionEnded with the other lanes")
check("if !silverspotAOT { silverspotCRTSessionEnded() }" in lib, "not for the ahead-of-time stage (the lanes' call is guarded)")
prep = (A / "SilverspotPrepare.swift").read_text()
check("if let dll = silverspotDLLCompatRow(game) { rows.append(dll) }" in prep and "if silverspotDLLCompatSet(setting, for: game) { return true }" in prep,
      "the game page's row and its action")
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check(pbx.count("SilverspotDLLCompat.swift") == 6, "in the Xcode project (file, build file, group, sources)")
check("unsetenv(envName)" in lane and lane.count("setenv(") == lane.count("unsetenv("), "it only ever takes MADEIRA_DLL_COMPAT back, never sets it")

dc = (R / "build/wineserver/dll_compat.c").read_text()
check('"[dll-compat] %s %u.%u.%u.%u mapped as ARM64EC %s' in dc, "dll_compat.c writes the line the lane reads")

docs = (R / "docs/silverspot/middleware.md").read_text()
check("SilverspotDLLCompat.swift" in docs and "Try native middleware again" in docs, "docs/silverspot/middleware.md has the fall back")
check("SilverspotDLLCompat.swift" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")

stop = lane.find("\nextension SilverspotDLLCompat {")
check(lane.find("enum SilverspotDLLCompat {") >= 0 and stop > 0, "the lane's pure enum comes before its app-side extensions")
if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
typealias D = SilverspotDLLCompat
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
ok(D.byRule(experimentalSpeed: true, gameLine: nil, globalLine: nil), "experimental-speed alone is the rule")
ok(!D.byRule(experimentalSpeed: true, gameLine: "1", globalLine: nil), "a game's env line is the player's")
ok(!D.byRule(experimentalSpeed: true, gameLine: nil, globalLine: "SDL2.dll"), "bcd.cfg's env line is the player's")
ok(!D.byRule(experimentalSpeed: false, gameLine: nil, globalLine: nil), "no experimental-speed, no rule")
ok(D.mappedName("[dll-compat] SDL2.dll 2.0.22.0 mapped as ARM64EC SDL2.dll 2.30.9.0 (612 exports covered)") == "SDL2.dll", "a mapped line names its library")
ok(D.mappedName("12:01:02.123 [dll-compat] soft_oal.dll 1.23.1.0 mapped as ARM64EC OpenAL32.dll 1.24.1.0 (98 exports covered)") == "soft_oal.dll",
   "with a timestamp before it")
ok(D.mappedName("[dll-compat] OpenAL32.dll left as the game's x64 copy: it is version 6.14.357.24; the build here is 1.24.1.0") == nil, "a refusal is not a mapping")
ok(D.mappedName("[dll-compat] experimental-speed = 1: ARM64EC middleware allowed this start (env.MADEIRA_DLL_COMPAT wins)") == nil, "the rule's own line is not")
ok(D.mappedName("[stats] blocks 1200") == nil, "other lines are not")
let some = ["zlib1.dll", "SDL2.dll"]
ok(D.verdict(byRule: true, mapped: some, crashStatus: 0xC0000005, presents: 300, quitRequested: false) == "a start with native SDL2.dll, zlib1.dll crashed (c0000005)",
   "a crash with something mapped falls back, names sorted")
ok(D.verdict(byRule: true, mapped: some, crashStatus: nil, presents: 0, quitRequested: false)?.hasSuffix("ended before its first frame") == true,
   "an end before the first frame falls back")
ok(D.verdict(byRule: true, mapped: some, crashStatus: nil, presents: 0, quitRequested: true) == nil, "a quit the player asked for does not")
ok(D.verdict(byRule: true, mapped: some, crashStatus: nil, presents: 50, quitRequested: false) == nil, "a game that drew and ended does not")
ok(D.verdict(byRule: true, mapped: [], crashStatus: 0xC0000005, presents: 0, quitRequested: false) == nil, "nothing mapped: nothing to blame")
ok(D.verdict(byRule: false, mapped: some, crashStatus: 0xC0000005, presents: 0, quitRequested: false) == nil, "the player's own line never falls back")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "lane.swift").write_text(lane[:stop] + "\n")
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-O", "-o", str(t / "run"), str(t / "lane.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "the lane's pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the lane's pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
