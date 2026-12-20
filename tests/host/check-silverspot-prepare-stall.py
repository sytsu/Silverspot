#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-21): checks Prepare's ahead-of-time stage against the stop seen on the device (two compiling workers, "compiled 0" for
# good, nothing on screen) and the four Silverspot rows of 2026-12-21:
#   - silverspot-aot.exe compiles on its main thread only, writing its count at least once a second;
#   - SilverspotPrepare ends a stage whose count has not moved for aotStallSeconds, marks the game's stage stalled for this app build and goes on
#     to the game (after the relaunch), and a later Prepare on the same build skips the stage;
#   - the rows: the Unreal row keeps its program at 0x140000000 (exe-window-mb above its image size), the Godot row drops its Unity lines and leaves
#     OpenGL to the game page (check-opengl-ui.py pins the rows that turn it on), the Electron row
#     loses the line that named a program it does not have, and no Silverspot row names a program file.
# Not run here: Wine, FEX, a device.
import json
import pathlib
import sys

R = pathlib.Path(__file__).resolve().parents[2]
failed = 0


def check(cond, what):
    global failed
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        failed += 1


def read(rel):
    return (R / rel).read_text()


def body(text, start, end="\n    }\n"):
    i = text.find(start)
    return text[i:text.find(end, i)] if i >= 0 else ""


wf = read(".github/workflows/build-ipa.yml")
check("python3 tests/host/check-silverspot-prepare-stall.py" in wf, "build-ipa.yml runs this check")

# ---- silverspot-aot.exe: one compiling thread
aot = read("build/silverspot-aot/silverspot-aot.cpp")
clamp = aot.find("Workers = Workers < 1 ? 1 : Workers > 8 ? 8 : Workers;")
one = aot.find("  Workers = 1;\n")
check(0 <= clamp < one < aot.find("CompileFn Compile = nullptr;"), "the worker count is forced to 1 after the argument is read")
inline = aot.find("if (Workers == 1 && Slices.size() == 1) {")
create = aot.find("CreateThread(nullptr, 1 << 20, Worker, &Sl, 0, nullptr)")
check(0 <= inline < create, "one worker compiles on the main thread; threads only in the other branch")
loop = aot[inline:create]
check("Progress(m, M.Path);" in loop and "GetTickCount() - Said >= 1000" in loop and "Sl.Compile(Sl.Base, Sl.Rvas + i, N, N)" in loop,
      "the inline loop compiles in batches and writes the count at least once a second")

# ---- the app: one worker, the stalled mark
a = read("app/Madeira/SilverspotAOT.swift")
check("workers: 1)" in a and "performanceCores" not in a, "the plan asks for one worker")
st = body(a, "static func stalled(_ plan: Plan) -> Bool {")
mk = body(a, "static func markStalled(_ plan: Plan) {")
check('appendingPathComponent("aot-stalled.txt")' in st and "== SilverspotReadiness.build" in st, "stalled: the mark holds this app build")
check('appendingPathComponent("aot-stalled.txt")' in mk and "SilverspotReadiness.build.write(" in mk, "markStalled writes this app build")

pr = read("app/Madeira/SilverspotPrepare.swift")
check("static let aotStallSeconds: TimeInterval = 180" in pr, "a stage is stuck after 180 s without a new block start")
check("let plan = SilverspotAOT.plan(for: LibraryModel.shared.steamEntry(installed, title: title)), !SilverspotAOT.stalled(plan) {" in pr,
      "Prepare skips the stage for a game whose stage stalled on this build")
tick = body(pr, "    private func tick() {")
watch = tick[tick.find("        if let plan = current.aot {"):]
watch = watch[:watch.find("\n            return\n        }\n")]
check("if current.aotCompiled >= 0 { current.lastGrowth = now }" in watch, "only a count that moved after the first one seen is progress")
check("now.timeIntervalSince(current.lastGrowth ?? started)" in watch and "still >= Self.aotStallSeconds" in watch,
      "the stall is measured from the last move, or from the start")
w = watch[watch.find("if still >= Self.aotStallSeconds {"):]
check("SilverspotAOT.markStalled(plan)" in w and "current.quitAsked = .distantFuture" in w and "current.aotCompiled = -2" in w
      and "wine_session_dock_game_quit(0)" in w, "a stalled stage is marked and its session ended")
end = tick[tick.find("if !running, let plan = current.aot {"):]
end = end[:end.find("BCDLiveStore.shared.play(game)")]
check("if current.quitAsked != nil, current.aotCompiled != -2 {" in end, "an ended stall is not taken for the player's Stop")
check(end.find("if SilverspotRelaunch.needed {") > 0 and "let stalled = current.aotCompiled == -2" in end,
      "after a stall the game follows the relaunch, with its own words")
check("current.quitAsked = nil; current.aotCompiled = -1" in end, "without a relaunch the game's run starts with no close request left over")
check(tick.find("if !running, let plan = current.aot {") < tick.find("if let asked = current.quitAsked {") < tick.find("        if let plan = current.aot {"),
      "order: the stage's end, then the close request, then the watch")

# ---- the rows
recs = json.loads(read("recommended/recommendations.json"))
rows = {r["id"]: r for r in recs["rules"] if r["id"].startswith("silverspot-")}


def lines(rid):
    return [x if isinstance(x, str) else x["line"] for x in rows[rid]["config"]]


check(sorted(rows) == ["silverspot-ss1", "silverspot-ss2", "silverspot-ss3", "silverspot-ss4"], "four Silverspot rows")
check(all(".exe" not in l.lower() for r in rows for l in lines(r)), "no Silverspot row line names a program file")
ue = lines("silverspot-ss2")
check(rows["silverspot-ss2"]["version"] == 3 and "env.MADEIRA_UE_DIRECT = 1" in ue and "ue-pool-mb = 512" in ue, "the Unreal row: direct start and 512 MB pools")
image = 0x93DE000   # the Shipping program's SizeOfImage on the device's copy
mb = [int(l.split(" = ")[1]) for l in ue if l.startswith("exe-window-mb = ")]
check(len(mb) == 1 and (mb[0] << 20) >= image > (128 << 20) and mb[0] <= 1024,
      "exe-window-mb holds the 148 MB program the 128 MB window could not (up to the setting's 1024)")
gd = lines("silverspot-ss1")
check(rows["silverspot-ss1"]["version"] == 2 and not any("gl-backend" in l for l in gd) and not any("WINTYPES" in l or "MZ_VIEW" in l or "DXMT_WSI" in l for l in gd),
      "the Godot row: no Unity lines, and no OpenGL line (BCD's pinned set)")
el = lines("silverspot-ss3")
check(rows["silverspot-ss3"]["version"] == 2 and not any("MADEIRA_CHILD_ARGS" in l for l in el) and "env.MADEIRA_GUEST_LOG = all" in el,
      "the Electron row: no child-arguments line, the guest log")
check(rows["silverspot-ss4"]["version"] == 2 and "env.MADEIRA_GUEST_LOG = all" in lines("silverspot-ss4") and "env.MADEIRA_WINTYPES = 1" in lines("silverspot-ss4"),
      "the IL2CPP row keeps its lines and adds the guest log")

print("check-silverspot-prepare-stall: " + ("all passed" if not failed else f"{failed} failed"))
sys.exit(1 if failed else 0)
