#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): upstream FEX changes at build time (brief C1). PMULHRSW (61d94ac11, tools/patch-fex-ios-upstream-pmulhrsw.py):
# both FEX builds run it and restore its three files; it applies to the pinned FEX (when checked out) and twice is a no-op; the new
# sequence (SMULL, rounding shift right 15, narrow) gives the old one's results (SMULL, >>14, +1, >>1, narrow) for every pair of words.
# Inline PCMPxSTRx (638329278, tools/patch-fex-ios-upstream-pcmpxstrx.py): after it in both builds, behind MADEIRA_FEX_PCMPX_INLINE
# (catalog, default off), the old translation kept for the switch's off state, the files it touches restored. Inline 128-bit divide
# (9f7913edb + 01b344b44, tools/patch-fex-ios-upstream-divllu.py): last of the three, behind MADEIRA_FEX_INLINE_DIV (default off),
# the helper call kept for the off state.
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

PC_FILES = FILES + ["FEXCore/Source/Interface/Core/CPUBackend.cpp", "FEXCore/Source/Interface/Core/Interpreter/Fallbacks/InterpreterFallbacks.cpp",
                    "FEXCore/Source/Interface/Core/Interpreter/Fallbacks/StringCompareFallbacks.cpp",
                    "FEXCore/Source/Interface/Core/Interpreter/Fallbacks/VectorFallbacks.h", "FEXCore/Source/Interface/Core/OpcodeDispatcher.h",
                    "FEXCore/Source/Interface/IR/IRDumper.cpp", "FEXCore/include/FEXCore/IR/IR.h"]
for script in ("build-xtajit64.sh", "build-xtajit-wow64.sh"):
    s = (R / "tools" / script).read_text()
    i = s.find("patch-fex-ios-upstream-pcmpxstrx.py")
    check(i > s.find("patch-fex-ios-upstream-pmulhrsw.py") > 0, f"{script} runs the PCMPxSTRx patch after PMULHRSW's")
    check(all(f in s[i:] for f in PC_FILES), f"{script} restores the files it touches")
pc = (R / "tools/patch-fex-ios-upstream-pcmpxstrx.py").read_text()
check('getenv("MADEIRA_FEX_PCMPX_INLINE")' in pc and "Env[0] == '1'" in pc, "inline only with MADEIRA_FEX_PCMPX_INLINE=1")
check("unittests/" not in (R / "tools/fex-upstream/638329278-pcmpxstrx.patch").read_text(), "the stored upstream patch has no unit-test files")
cat = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check('key: "env.MADEIRA_FEX_PCMPX_INLINE"' in cat and 'defaultValue: "0", category: "x86 emulation (FEX)"' in cat.split('key: "env.MADEIRA_FEX_PCMPX_INLINE"')[1][:300],
      "the switch is in the catalog, default off")
if all((fex / f).is_file() for f in PC_FILES) and (fex / ".git").exists():
    with tempfile.TemporaryDirectory() as t:
        tree = pathlib.Path(t) / "fex"
        subprocess.run(["git", "init", "-q", str(tree)], check=True)
        for f in PC_FILES:
            (tree / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(fex / f, tree / f)
        run = lambda p: subprocess.run([sys.executable, str(R / "tools" / p), str(tree)], capture_output=True, text=True)
        a = run("patch-fex-ios-upstream-pmulhrsw.py")
        b, c = run("patch-fex-ios-upstream-pcmpxstrx.py"), run("patch-fex-ios-upstream-pcmpxstrx.py")
        check(a.returncode == 0 and b.returncode == 0 and "MADEIRA_FEX_PCMPX_INLINE" in b.stdout, "PCMPxSTRx applies to the pinned FEX after PMULHRSW: " + b.stdout.strip()[:120])
        check(c.returncode == 0 and "already applied" in c.stdout, "a second run changes nothing")
        v = (tree / FILES[2]).read_text()
        check(v.count("void OpDispatchBuilder::SilverspotPCMPXSTRXHelperOpImpl(") == 1 and "_VPCMPISTRX(Src1, Src2, Control)" in v
              and "PCMPXSTRXEqualOrdered" in v and "if (!SilverspotPcmpxInline()) {" in v, "the old translation is kept for the switch's off state")
        check("NAMED_VECTOR_INCREMENTAL_U8_INDEX" not in (tree / "FEXCore/include/FEXCore/IR/IR.h").read_text()
              and "NAMED_VECTOR_INCREMENTAL_U8_INDEX" not in v and "_VUnZip(OpSize::i128Bit, OpSize::i8Bit," in v,
              "no new named constant (CpuStateFrame keeps the offsets Module.S reads); the byte index comes from UZP1 of the u16 ones")
else:
    print("skip the PCMPxSTRx apply: the pinned FEX is not checked out")
DV_FILES = ["FEXCore/Source/Interface/Core/JIT/ALUOps.cpp", "FEXCore/Source/Interface/Core/JIT/JITClass.h"]
for script in ("build-xtajit64.sh", "build-xtajit-wow64.sh"):
    s = (R / "tools" / script).read_text()
    i = s.find("patch-fex-ios-upstream-divllu.py")
    check(i > s.find("patch-fex-ios-upstream-pcmpxstrx.py") > 0, f"{script} runs the divide patch after PCMPxSTRx's")
    check(all(f in s[i:] for f in DV_FILES), f"{script} restores ALUOps.cpp and JITClass.h")
dv = (R / "tools/patch-fex-ios-upstream-divllu.py").read_text()
check('getenv("MADEIRA_FEX_INLINE_DIV")' in dv and "Env[0] == '1'" in dv, "inline division only with MADEIRA_FEX_INLINE_DIV=1")
check('key: "env.MADEIRA_FEX_INLINE_DIV"' in cat and 'defaultValue: "0"' in cat.split('key: "env.MADEIRA_FEX_INLINE_DIV"')[1][:200],
      "the divide switch is in the catalog, default off")
if all((fex / f).is_file() for f in DV_FILES):
    with tempfile.TemporaryDirectory() as t:
        for f in DV_FILES:
            (pathlib.Path(t) / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(fex / f, pathlib.Path(t) / f)
        run = lambda: subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-upstream-divllu.py"), t], capture_output=True, text=True)
        a, b = run(), run()
        check(a.returncode == 0 and "MADEIRA_FEX_INLINE_DIV" in a.stdout, "the divide patch applies to the pinned FEX: " + (a.stdout + a.stderr).strip()[:120])
        check(b.returncode == 0 and "already applied" in b.stdout, "a second run changes nothing")
        alu = (pathlib.Path(t) / DV_FILES[0]).read_text()
        check(alu.count("if (SilverspotInlineDiv()) {") == 2 and "Pointers.LDIVHandler" in alu and "Pointers.LUDIVHandler" in alu
              and alu.count("void Arm64JITCore::EmitDivllu(") == 1, "both divides keep the helper call for the off state")
else:
    print("skip the divide apply: the pinned FEX is not checked out")
sys.exit(0 if ok else 1)
