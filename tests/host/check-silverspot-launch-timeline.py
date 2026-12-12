#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): the launch timeline (app/Madeira/SilverspotLaunchTimeline.swift). Its "[launch-timeline]" line, as the Swift
# source builds it, is parsed back by tools/silverspot-timeline.py with every stage and count; each hook that feeds it is in place; and
# tools/patch-winemetal-pipeline-count.py times every pipeline entry of a unix call table and is idempotent.
import importlib.util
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


src = (APP / "SilverspotLaunchTimeline.swift").read_text()
order = re.findall(r'"([a-z-]+)"', re.search(r"static let order = \[(.*?)\]", src).group(1))
check("environment" in order and order[-2:] == ["first-frame", "loaded"], f"the stages run from environment to loaded ({order})")
counts = re.findall(r'parts\.append\("([a-z-]+)=', src)
check({"pipelines", "pipeline-s", "code-reused", "code-new", "archive-found", "archive-missed", "read-mb"} <= set(counts),
      f"the line carries every count ({counts})")

spec = importlib.util.spec_from_file_location("timeline", R / "tools/silverspot-timeline.py")
timeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(timeline)
values = {s: f"{i * 1.5:.1f}" for i, s in enumerate(order)}
values["steam"] = "-"
line = ("12:00:01 [launch-timeline] game=steam.620 ended=loaded total=38.2s "
        + " ".join(f"{s}={values[s]}" for s in order)
        + " " + " ".join(f"{c}={n}" for n, c in enumerate(counts)))
parsed = timeline.parse(line)
check(parsed is not None and parsed["game"] == "steam.620" and parsed["total"] == 38.2, "a line parses: game and total")
check(parsed is not None and all(parsed[s] == (None if values[s] == "-" else float(values[s])) for s in order), "every stage parses")
check(parsed is not None and all(parsed[c] == n for n, c in enumerate(counts)), "every count parses")
check(timeline.parse("[session] something else") is None, "another line is not a start")

hooks = {
    "BCDSessionRecorderLive.swift": "SilverspotLaunchTimeline.phase(name)",
    "BCDSessionLive.swift": "SilverspotLaunchTimeline.shared.sessionStarted(game: startingGame, startedAt: model.launchStartedAt)",
    "LogStore.swift": "SilverspotLaunchTimeline.line(raw)",
    "SilverspotFastLoad.swift": 'SilverspotLaunchTimeline.phase("environment")',
    "SilverspotPrepare.swift": "SilverspotLaunchTimeline.last(game.id)",
}
for f, h in hooks.items():
    check(h in (APP / f).read_text(), f"{f} feeds it")
check("SilverspotLaunchTimeline.shared.stageWords()" in (APP / "BCDSessionLive.swift").read_text(), "the starting screen names the stage")
# Silverspot (2026-12-12): the starting screen says about how long is left, by the game's last start that reached its first picture.
tsrc = (APP / "SilverspotLaunchTimeline.swift").read_text()
check('expected = game.flatMap { g in Self.load(g.id).last { $0.stages["first-frame"] != nil } }?.stages["first-frame"]' in tsrc,
      "the last start to its first picture is the expectation")
check('if left >= 2 { return "about \\(Int(left.rounded())) s left" }' in tsrc and "guard let expected, expected >= 5, elapsed >= 0 else { return nil }" in tsrc
      and 'return elapsed > expected * 1.5 + 5 ? "longer than last time' in tsrc, "about N s left; nothing at a first start or near the end; says when slower")
check(tsrc.count("Self.stageLine(") == 4 and 'return stage + " · " + left' in tsrc, "every stage's words carry it")

check("SilverspotLaunchTimeline.swift" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "the Xcode project builds it")
check("python3 tools/patch-winemetal-pipeline-count.py" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build patches winemetal")

sample = """static NTSTATUS
_MTLDevice_newComputePipelineState(void *obj) { return STATUS_SUCCESS; }
static NTSTATUS
_MTLDevice_newRenderPipelineState(void *obj) { return STATUS_SUCCESS; }
static NTSTATUS _MTLDevice_newRenderPipelineStateVD_wow64(void *args) { (void)args; return STATUS_NOT_IMPLEMENTED; }
const void *__wine_unix_call_funcs[] = {
    &_NSObject_retain,
    &_MTLDevice_newComputePipelineState,
    &_MTLDevice_newRenderPipelineState,
};
const void *__wine_unix_call_wow64_funcs[] = {
    &_MTLDevice_newRenderPipelineState,
    &_MTLDevice_newRenderPipelineStateVD_wow64,
};
"""
with tempfile.TemporaryDirectory() as d:
    f = pathlib.Path(d) / "winemetal_unix.c"
    f.write_text(sample)
    first = subprocess.run([sys.executable, str(R / "tools/patch-winemetal-pipeline-count.py"), str(f)], capture_output=True, text=True)
    out = f.read_text()
    again = subprocess.run([sys.executable, str(R / "tools/patch-winemetal-pipeline-count.py"), str(f)], capture_output=True, text=True)
    check(first.returncode == 0 and "3 entries timed" in first.stdout, f"the patch times the three pipeline entries ({first.stdout.strip()})")
    check(out.count("&silverspot_timed_MTLDevice_") == 4 and "&_MTLDevice_new" not in out, "every table entry goes through its wrapper")
    check("&_NSObject_retain," in out, "other entries are untouched")
    check("void silverspot_pipeline_stats(" in out and out.index("silverspot_pipeline_stats") < out.index("__wine_unix_call_funcs"),
          "the counters come before the table")
    check(again.returncode == 0 and f.read_text() == out, "a second run changes nothing")
sys.exit(0 if ok else 1)
