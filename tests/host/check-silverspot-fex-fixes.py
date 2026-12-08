#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): twenty-four upstream FEX bug fixes into the pinned FEX (tools/patch-fex-ios-upstream-fixes.py), no switch.
# Both FEX builds run it after the INT 0x81 port (the ARM64EC build before the exit pool, which stays last) and restore every file
# it touches; it applies on top of every script ahead of it and every script behind it still applies, for both builds; twice is a
# no-op; a moved anchor is refused by commit and nothing is written. A few hunks are checked for the upstream text they carry.
import importlib.util
import pathlib
import re
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "tests/host"))
import fex_chain  # noqa: E402

ok = True


def check(cond, what, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (("\n" + str(detail)) if detail and not cond else ""))
    ok = ok and bool(cond)


script = R / "tools/patch-fex-ios-upstream-fixes.py"
check(script.read_text().startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-08)"), "SPDX header and date")
spec = importlib.util.spec_from_file_location("fixes", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
commits = sorted(set(c for c, *_ in mod.HUNKS))
check(len(commits) == 24 and set(commits) == set(mod.TITLES), "twenty-four upstream commits, each titled", commits)
doc = mod.__doc__
check(all(c in doc for c in commits) and all(c in doc for c in ("9d18ecc5c", "7d0cf9b16", "b21a8dafa", "35bc50206")),
      "the docstring lists every commit taken and the ones left out")
check(all(new != old and old not in new for _, _, old, new in mod.HUNKS), "every hunk is idempotent (its new text does not contain the old)")
files = sorted(set(p for _, p, *_ in mod.HUNKS))

wf = (R / ".github/workflows/build-ipa.yml").read_text()
check("python3 tests/host/check-silverspot-fex-fixes.py\n" in wf, "the IPA build runs this check")

for name in ("build-xtajit64.sh", "build-xtajit-wow64.sh"):
    s = (R / "tools" / name).read_text()
    i, j = s.find("tools/patch-fex-ios-upstream-int81.py"), s.find("tools/patch-fex-ios-upstream-fixes.py")
    check(0 <= i < j, f"{name}: after the INT 0x81 port")
    check("the upstream FEX bug fixes were not applied" in s, f"{name}: a moved anchor warns and builds without them")
    if name == "build-xtajit64.sh":
        check(j < s.find('python3 "$R/tools/patch-fex-ios-ec-exit-pool.py" "$R/FEX"'), f"{name}: before the exit pool, which stays last")
    restored = set()
    for m in re.finditer(r"checkout -- ([^\n;']+)", s):
        restored.update(m.group(1).split("#")[0].split())
    for var in ("CPUF", "CPUIDF", "OPDISPF"):
        v = re.search(rf'^{var}=([^\s#]+)', s, re.M)
        if v and f'"${var}"' in restored:
            restored.add(v.group(1).strip('"'))
    missing = [f for f in files if f not in restored]
    check(not missing, f"{name}: every file it touches is restored after the build", missing)

fex = R / "FEX"
if not (fex / "FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp").is_file():
    print("skip the FEX part: the submodule is not checked out")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        for kind, label in (("wow", "WOW64"), ("ec", "ARM64EC")):
            tree = fex_chain.copy_sources(fex, t / ("tree-" + kind))
            before = fex_chain.run_chain(R, kind, tree, before=script.name)
            check(not fex_chain.failures(before), f"{label}: every script ahead of it applies", fex_chain.failures(before))
            snap = {f: (tree / f).read_text() for f in files}
            p = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
            check(p.returncode == 0 and "applied (38 hunks of 24 upstream fixes; 0 already in)" in p.stdout, f"{label}: all 38 hunks apply after them", p.stdout + p.stderr)
            once = {f: (tree / f).read_text() for f in files}
            p2 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
            check(p2.returncode == 0 and "already applied" in p2.stdout and all((tree / f).read_text() == once[f] for f in files), f"{label}: twice is a no-op")
            after = fex_chain.run_chain(R, kind, tree, after=script.name)
            check(not fex_chain.failures(after) and (kind == "wow" or bool(after)), f"{label}: every script behind it still applies", fex_chain.failures(after))
            if kind == "wow":
                cpuid = once["FEXCore/Source/Interface/Core/CPUID.cpp"]
                check("PerCPUData[std::min<uint32_t>(CPU, PerCPUData.size() - 1)]" in cpuid and "FEXCore::ilog2(std::bit_ceil(Cores)) << 12" in cpuid
                      and "const auto& MIDROption = CPUMIDRs[j];" in cpuid and "(1 << 28) | // (HTT)" in cpuid, "CPUID: the clamp, ApicIdSize, the MIDR walk and HTT")
                check("PositionInfo.CurrentByteOffset.QuadPart = StandardInfo.EndOfFile.QuadPart + liDistanceToMove.QuadPart;"
                      in once["Source/Windows/Common/WinAPI/IO.cpp"], "SetFilePointerEx(FILE_END) adds the distance")
                check("It != ForceTSOInstructions.end() && *It" in once["FEXCore/Source/Interface/Core/Core.cpp"], "Core: the end iterator is not dereferenced")
                check("sqxtn(ARMEmitter::SubRegSize::i32Bit, Dst.D(), Dst.D());" in once["FEXCore/Source/Interface/Core/JIT/ConversionOps.cpp"],
                      "f64->i32 without SVE converts directly and narrows with saturation")
                # a moved anchor: restore the pre-script text, move one hunk's anchor, nothing is written
                for f in files:
                    (tree / f).write_text(snap[f])
                core = tree / "FEXCore/Source/Interface/Core/Core.cpp"
                moved = snap["FEXCore/Source/Interface/Core/Core.cpp"].replace("ForceTSOInstructions.lower_bound(Block.Entry); *It", "ForceTSOInstructions.lower_bound(Block.Entry);  *It", 1)
                core.write_text(moved)
                p3 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
                check(p3.returncode != 0 and "852e93aa7" in p3.stderr and "anchor moved" in p3.stderr and core.read_text() == moved
                      and all((tree / f).read_text() == snap[f] for f in files if f != "FEXCore/Source/Interface/Core/Core.cpp"),
                      "a moved anchor is refused by commit and nothing is written", p3.stdout + p3.stderr)

doc = (R / "docs/silverspot/fex-upstream.md").read_text()
check("patch-fex-ios-upstream-fixes.py" in doc, "docs/silverspot/fex-upstream.md describes it")
check("tools/patch-fex-ios-upstream-fixes.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has an entry")
sys.exit(0 if ok else 1)
