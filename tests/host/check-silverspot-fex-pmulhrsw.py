#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): upstream FEX 61d94ac11's PMULHRSW lowering at build time (brief C1; tools/patch-fex-ios-upstream-pmulhrsw.py). Both FEX
# builds run it and restore its three files; it applies to the pinned FEX (when checked out) and twice is a no-op; the new sequence
# (SMULL, rounding shift right 15, narrow) gives the old one's results (SMULL, >>14, +1, >>1, narrow) for every pair of words.
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


FILES = ["FEXCore/Source/Interface/IR/IR.json", "FEXCore/Source/Interface/Core/JIT/VectorOps.cpp",
         "FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp"]
for script, tag in (("build-xtajit64.sh", "xtajit64.dll"), ("build-xtajit-wow64.sh", "xtajit.dll")):
    s = (R / "tools" / script).read_text()
    check("tools/patch-fex-ios-upstream-pmulhrsw.py" in s, f"{script} runs the patch")
    check(all(f in s.split("patch-fex-ios-upstream-pmulhrsw.py", 1)[1] for f in FILES), f"{script} restores its three files")
    check(f"{tag} is built without it" in s, f"{script} goes on without it, with a warning")
x64 = (R / "tools/build-xtajit64.sh").read_text()
check(x64.index("patch-fex-ios-upstream-pmulhrsw.py") < x64.index('patch-fex-ios-ec-exit-pool.py" "$R/FEX"\nbuild'), "before the exit pool, which stays last")

fex = R / "FEX"
if all((fex / f).is_file() for f in FILES):
    with tempfile.TemporaryDirectory() as t:
        for f in FILES:
            (pathlib.Path(t) / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(fex / f, pathlib.Path(t) / f)
        run = lambda: subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-upstream-pmulhrsw.py"), t], capture_output=True, text=True)
        a, b = run(), run()
        check(a.returncode == 0 and "VRSHRN" in a.stdout, "applies to the pinned FEX")
        check(b.returncode == 0 and "already applied" in b.stdout, "a second run changes nothing")
        v = (pathlib.Path(t) / FILES[2]).read_text()
        check("_VRSHRN(Size << 1, OpSize::i32Bit, Res, 15)" in v and "_VRSHRNPair(Size, OpSize::i32Bit, ResultLow, ResultHigh, 15)" in v,
              "PMULHRSW uses the rounding narrow by 15")
else:
    print("skip the pinned FEX is not checked out")


def narrow16(x):
    x &= 0xFFFF
    return x - 0x10000 if x & 0x8000 else x


def old(a, b):  # SMULL, SSHR #14, ADD #1, SHRN #1 (the 32-bit product's arithmetic shift, then a logical one on the narrow)
    p = ((a * b) >> 14) + 1
    return narrow16((p & 0xFFFFFFFF) >> 1)


def new(a, b):  # SMULL, RSHRN #15
    p = (a * b) & 0xFFFFFFFF
    return narrow16((p + (1 << 14)) >> 15)


vals = list(range(-32768, 32768, 97)) + [-32768, -32767, -1, 0, 1, 16383, 16384, 32767]
check(all(old(a, b) == new(a, b) for a in vals for b in vals), "same results as before (sampled words, the corners included)")
sys.exit(0 if ok else 1)
