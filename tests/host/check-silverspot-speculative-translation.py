#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): roadmap R3, spike (docs/silverspot/speculative-translation.md).
"""1. tools/silverspot-bench.py --gates on a made-up log: R3's verdicts (go, measure again without the native cache, no-go, too
little), with R1's thresholds, and S8's rows from Prepare's shared-shader lines.
2. The anchors the design names still exist: FEX's frontend keeps the static branch targets that leave a block (ExternalBranches),
CompileCode's signature, M1's [stutter] blame and session seconds, R1's thresholds, the S4 line's wording.
3. Nothing is built: no patch or switch for it; the doc says so."""
import pathlib
import re
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        ok = False
        if detail:
            print("     " + str(detail)[:2000])
    return cond


LOG = """\
2026-12-08 10:00:00 [launch-timeline] game=100 total=40.1 blocks-native-hit=0 blocks-new=9000
2026-12-08 10:10:00 [stutter] game=100 frames=40 jit=30 pso=8 other=2 pso-after-loaded=60 audio-underruns=3 session-s=600 frame-ms=16.8 gpu-ms=9.1
2026-12-08 11:00:00 [launch-timeline] game=200 total=60 blocks-native-hit=120000 blocks-new=300
2026-12-08 11:20:00 [stutter] game=200 frames=90 jit=60 pso=20 other=10 session-s=1200
2026-12-08 11:30:00 [launch-timeline] game=300 total=30 blocks-native-hit=5000 blocks-new=10
2026-12-08 11:40:00 [stutter] game=300 frames=90 jit=10 pso=70 other=10 session-s=600
2026-12-08 11:50:00 [launch-timeline] game=400 total=30 blocks-native-hit=5000 blocks-new=10
2026-12-08 11:50:40 [stutter] game=400 frames=9 jit=9 pso=0 other=0 session-s=40
2026-12-08 12:00:00 [prepare] Grand Theft Auto V: shared shaders (roadmap S4): 3120 render pipelines over 900 shader pairs, 1100 to compile with the output state left open, 64.7 % only specialized: S8 go (at least 30 %)
"""

with tempfile.TemporaryDirectory() as tmp:
    log = pathlib.Path(tmp) / "bcd-log.txt"
    log.write_text(LOG)
    r = subprocess.run([sys.executable, str(R / "tools/silverspot-bench.py"), "--gates", str(log)], capture_output=True, text=True)
    out = r.stdout
    rows = {m.group(1): m.group(0) for m in re.finditer(r"^\| (\d+) \|.*$", out, re.M)}
    check("the gates run", r.returncode == 0 and "### R3" in out and "### S8" in out, out + r.stderr)
    check("no native cache at its starts: measure again", "measure again with the native cache" in rows.get("100", ""), rows.get("100"))
    check("with the cache, 4.5 a minute, 67 % translation: go", "| 4.5 | 67 % |" in rows.get("200", "") and "go:" in rows.get("200", ""),
          rows.get("200"))
    check("with the cache, mostly shaders: no-go", rows.get("300", "").rstrip().endswith("| no-go |"), rows.get("300"))
    check("a session under a minute is too little", "too little measured" in rows.get("400", ""), rows.get("400"))
    check("S8's row from Prepare's line", "| Grand Theft Auto V | 3120 | 900 | 1100 | 64.7 % | S8 go (at least 30 %) |" in out, out)
    one = subprocess.run([sys.executable, str(R / "tools/silverspot-bench.py"), "--gates", str(log), "--game", "200"],
                         capture_output=True, text=True).stdout
    check("--game keeps one game", "| 200 |" in one and "| 100 |" not in one)

bench = (R / "tools/silverspot-bench.py").read_text()
check("the gate uses R1's thresholds", "GATE_SECONDS, GATE_SLOW_PER_MINUTE, GATE_JIT_SHARE = 60.0, 3.0, 0.5" in bench)
adv = (R / "app/Madeira/SilverspotAdvice.swift").read_text()
check("R1's thresholds are the same numbers", "static let minSeconds = 60.0, recent = 3" in adv
      and "static let slowPerMinute = 3.0, majority = 0.5" in adv)

# ---- 2. anchors ----------------------------------------------------------------------------------------------------------------
fe = R / "FEX/FEXCore/Source/Interface/Core/Frontend.h"
core = R / "FEX/FEXCore/Source/Interface/Core/Core.cpp"
if fe.is_file() and core.is_file():
    check("FEX's frontend keeps the static branch targets that leave a block", "fextl::set<uint64_t>* ExternalBranches" in fe.read_text())
    check("CompileCode(Thread, GuestRIP, MaxInst) is the compile path a worker would run",
          "ContextImpl::CompileCode(FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst)" in core.read_text())
else:
    print("SKIP the FEX anchors: no FEX sources here")
ss = (R / "app/Madeira/SilverspotSessionStats.swift").read_text()
check("M1's [stutter] line has the fields the gate reads", all(f in ss for f in ('"[stutter] game=', "frames=", "jit=", "session-s=")))
tl = (R / "app/Madeira/SilverspotLaunchTimeline.swift").read_text()
check("[launch-timeline] has blocks-native-hit", 'parts.append("blocks-native-hit=' in tl)
prep = (R / "app/Madeira/SilverspotPrepare.swift").read_text()
if "shared shaders (roadmap S4)" in prep:
    check("Prepare's S4 line matches the gate's pattern", ': shared shaders (roadmap S4): " + pairs.summary' in prep)
else:
    print("SKIP the S4 line: S4 is not on this branch")

# ---- 3. nothing built ----------------------------------------------------------------------------------------------------------
check("no speculative-translation patch or switch yet",
      not list((R / "tools").glob("patch-fex-*specul*")) and "speculative" not in (R / "build/tools/gen-config-catalog.py").read_text())
doc = (R / "docs/silverspot/speculative-translation.md").read_text()
check("the doc states the gate, the design and the limits", "## The gate" in doc and "## The design" in doc and "## Honest limits" in doc
      and "Not built" in doc)
check("the workflow runs this check", re.search(r"^\s*(?:run: )?python3 tests/host/check-silverspot-speculative-translation\.py\s*$",
                                                (R / ".github/workflows/build-ipa.yml").read_text(), re.M) is not None)

print("PASS" if ok else "FAILED")
sys.exit(0 if ok else 1)
