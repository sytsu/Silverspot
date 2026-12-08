#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): upstream FEX-2612's SHUFPS-as-PSHUFD (604f0188f) and reserve-only allocations untracked (ba800514b), at
# build time (tools/patch-fex-ios-upstream-2612.py), each behind its own switch (MADEIRA_FEX_SHUFPS_SAME, MADEIRA_FEX_RESERVE_UNTRACKED;
# catalog, default off). Both FEX builds run it after the other upstream patches (the 64-bit one before the exit pool, which stays last)
# and restore the files it touches; it applies to the pinned FEX after BCD's overlays of the same functions, twice is a no-op; the
# reserve check, compiled from the patched file, is the old one with the switch off; SHUFPS with one source is PSHUFD for every imm.
import pathlib
import re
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


VEC = "FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp"
EC = "Source/Windows/ARM64EC/Module.cpp"
WOW = "Source/Windows/WOW64/Module.cpp"
for script, tag, mod in (("build-xtajit64.sh", "xtajit64.dll", EC), ("build-xtajit-wow64.sh", "xtajit.dll", WOW)):
    s = (R / "tools" / script).read_text()
    i = s.find("tools/patch-fex-ios-upstream-2612.py")
    check(i > s.find("tools/patch-fex-ios-upstream-divllu.py") > 0, f"{script} runs it after the inline divide")
    check(f"upstream FEX-2612 changes were not applied (FEX anchor changed); {tag} is built without them" in s, f"{script} goes on without it, with a warning")
    check(VEC in s[i:] and mod in s, f"{script} restores Vector.cpp and {mod.split('/')[2]}/Module.cpp")
x64 = (R / "tools/build-xtajit64.sh").read_text()
check(x64.index("patch-fex-ios-upstream-2612.py") < x64.index('patch-fex-ios-ec-exit-pool.py" "$R/FEX"\nbuild'), "before the exit pool, which stays last")
check(x64.index("patch-fex-ios-notify-nocpuarea.py") < x64.index("patch-fex-ios-upstream-2612.py")
      and x64.index("patch-fex-ios-process-term.py") < x64.index("patch-fex-ios-upstream-2612.py"), "after BCD's overlays of NotifyMemoryAlloc")

cat = (R / "build/tools/gen-config-catalog.py").read_text()
gen = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
for key in ("env.MADEIRA_FEX_SHUFPS_SAME", "env.MADEIRA_FEX_RESERVE_UNTRACKED"):
    check(f'"{key}": {{"category": "x86 emulation (FEX)"' in cat and f'ConfigOption(key: "{key}"' in gen, f"catalog has {key}")
    check(re.search(r'ConfigOption\(key: "' + re.escape(key) + r'", [^\n]*kind: \.bool, defaultValue: "0"', gen) is not None, f"{key} is off by default")

p = (R / "tools/patch-fex-ios-upstream-2612.py").read_text()
check(p.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-08)"), "the patch has its SPDX header")
check('getenv("MADEIRA_FEX_RESERVE_UNTRACKED")' in p and "InitCRTProcess" in p, "the reserve switch is read at process init, after the CRT's environment")

fex = R / "FEX"
if all((fex / f).is_file() for f in (VEC, EC, WOW)):
    with tempfile.TemporaryDirectory() as t:
        T = pathlib.Path(t)
        for f in (VEC, EC, WOW):
            (T / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(fex / f, T / f)
        pre = [subprocess.run([sys.executable, str(R / "tools" / n), t], capture_output=True, text=True)
               for n in ("patch-fex-ios-notify-nocpuarea.py", "patch-fex-ios-process-term.py")]
        check(all(r.returncode == 0 for r in pre), "BCD's overlays of the same functions apply first")
        run = lambda: subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-upstream-2612.py"), t], capture_output=True, text=True)
        a, b = run(), run()
        check(a.returncode == 0 and "604f0188f" in a.stdout and "ba800514b" in a.stdout, "applies to the pinned FEX")
        check(b.returncode == 0 and "already applied" in b.stdout, "a second run changes nothing")
        v = (T / VEC).read_text()
        lane = v[v.index("const auto SingleLane = [&]"):]
        lane = lane[:lane.index("if (ElementSize == OpSize::i32Bit) {")]
        check("LHS == RHS && ElementSize == OpSize::i32Bit && SilverspotShufpsSame()" in lane
              and "return Single128Bit4ByteVectorShuffle(LHS, LaneShuffle);" in lane, "SHUFPS with one source takes PSHUFD's lowering when on")
        check(lane.index("SilverspotShufpsSame()") < lane.index("LHS == RHS && LaneShuffle == 0"), "ahead of the old broadcast case, which stays")
        check(v.index("static bool SilverspotShufpsSame()") < v.index("Ref OpDispatchBuilder::SHUFOpImpl("), "its switch is defined before SHUFOpImpl")
        conds = []
        for f, init in ((EC, "NTSTATUS ProcessInit() {"), (WOW, "void BTCpuProcessInit() {")):
            m = (T / f).read_text()
            d = m.index("static bool SilverspotReserveUntracked = false;")
            check(d < m.index(init) and d < m.index("NotifyMemoryAlloc(void* Address"), f"{f.split('/')[2]}: the flag is defined before both users")
            body = m[m.index(init):]
            body = body[:body.index("\n}\n")]
            check(body.index("FEX::Windows::InitCRTProcess();") < body.index('getenv("MADEIRA_FEX_RESERVE_UNTRACKED")'), f"{f.split('/')[2]}: read after InitCRTProcess")
            hook = m[m.index("NotifyMemoryAlloc(void* Address"):]
            hook = hook[:hook.index("\n}\n")]
            check("getenv" not in hook, f"{f.split('/')[2]}: no getenv in the allocation hook")
            c = re.search(r"    if \((!Status && .*?)\) \{\n      InvalidationTracker->HandleMemoryProtectionNotification", hook, re.S)
            check(c is not None, f"{f.split('/')[2]}: the hook's check found")
            if c:
                conds.append(" ".join(c.group(1).split()))
        check(len(set(conds)) == 1, "the same check in both hooks")
        cxx = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
        if conds and cxx:
            src = T / "reserve.cpp"
            src.write_text(f"""#include <cstdio>
#include <initializer_list>
typedef unsigned long ULONG;
enum {{ MEM_COMMIT = 0x1000, MEM_RESERVE = 0x2000, MEM_RESET = 0x80000, MEM_RESET_UNDO = 0x1000000, MEM_TOP_DOWN = 0x100000 }};
static bool SilverspotReserveUntracked;
static bool now(ULONG Status, ULONG Type) {{ return {conds[0]}; }}
static bool old(ULONG Status, ULONG Type) {{ return !Status && !(Type & (MEM_RESET | MEM_RESET_UNDO)); }}
int main() {{
  const ULONG types[] = {{MEM_COMMIT, MEM_RESERVE, MEM_COMMIT | MEM_RESERVE, MEM_RESERVE | MEM_TOP_DOWN, MEM_COMMIT | MEM_TOP_DOWN,
                          MEM_RESET, MEM_RESET_UNDO, MEM_RESERVE | MEM_RESET}};
  int bad = 0;
  for (ULONG s : {{0ul, 0xC0000017ul}})
    for (ULONG t : types) {{
      SilverspotReserveUntracked = false;
      if (now(s, t) != old(s, t)) bad++;
      SilverspotReserveUntracked = true;
      bool reserveOnly = (t & (MEM_COMMIT | MEM_RESERVE)) == MEM_RESERVE;
      if (now(s, t) != (old(s, t) && !reserveOnly)) bad++;
    }}
  std::printf("%d\\n", bad);
  return bad != 0;
}}
""")
            exe = T / "reserve"
            comp = subprocess.run([cxx, "-std=c++17", "-o", str(exe), str(src)], capture_output=True, text=True)
            check(comp.returncode == 0, "the hook's check compiles" + ("" if comp.returncode == 0 else ": " + comp.stderr[:400]))
            if comp.returncode == 0:
                r = subprocess.run([str(exe)], capture_output=True, text=True)
                check(r.returncode == 0, "off: every allocation reported as before; on: only reserve-only ones skipped (failures, success, reset)")
        elif not cxx:
            print("skip no C++ compiler for the hook's check")
else:
    print("skip the pinned FEX is not checked out")


def shufps(a, b, imm):
    return [a[imm & 3], a[(imm >> 2) & 3], b[(imm >> 4) & 3], b[(imm >> 6) & 3]]


def pshufd(a, imm):
    return [a[(imm >> (2 * i)) & 3] for i in range(4)]


x = [1.5, -2.0, 3.25, 7.0]
check(all(shufps(x, x, imm) == pshufd(x, imm) for imm in range(256)), "SHUFPS x, x, imm is PSHUFD x, imm for all 256 immediates")

docs = (R / "docs/silverspot/fex-upstream.md").read_text()
check("604f0188f" in docs and "ba800514b" in docs, "docs/silverspot/fex-upstream.md has both")
check("patch-fex-ios-upstream-2612.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
print("RESULT", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
