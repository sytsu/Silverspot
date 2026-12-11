#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): upstream DXMT fixes at build time (tools/patch-dxmt-upstream-081.py).
# The workflow runs it after every other DXMT/airconv/winemetal patch; on the pinned DXMT with that whole chain applied, every one of
# its hunks applies, twice is a no-op, a moved anchor stops it by commit without writing anything, and each fix's upstream code is
# in the result. Docs and the change log name it.
import ast
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(cond, what, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (("\n" + str(detail)) if detail and not cond else ""))
    ok = ok and bool(cond)


script = R / "tools/patch-dxmt-upstream-081.py"
src = script.read_text()
check(src.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-08)"), "SPDX header and date")
mod = ast.parse(src)
hunks = next(ast.literal_eval(n.value) for n in mod.body if isinstance(n, ast.Assign) and n.targets[0].id == "HUNKS")
titles = next(ast.literal_eval(n.value) for n in mod.body if isinstance(n, ast.Assign) and n.targets[0].id == "TITLES")
commits = sorted({c for c, *_ in hunks})
want = sorted("46b1146 92438a3 aa9df0b 7d59ed1 b49afe0 778d70f 589adb7 05e4a9f ab984cf 66277b8 1df5dd9 7130169 cde48cb 3260451 46911d7 "
              "9839e55 ae91269 0b63990 acda4f9 e94c312 186a232 68af85e 5e85544 bf14438 fae6cb8 ce79ad0 50102f9 542ca17 59eb4c1 "
              "ce001df ffd907f+d1c926c".split())
check(commits == want and set(titles) == set(want), "the thirty-one upstream fixes (thirty-two commits), each with its title", commits)
check(all(c in src.split('"""')[1] for c in want), "the docstring names every fix taken")

wf = (R / ".github/workflows/build-ipa.yml").read_text()
chain = re.findall(r"python3 (tools/patch-(?:dxmt|airconv|winemetal)-[\w.-]+\.py)", wf)
check(chain and chain[-1] == "tools/patch-dxmt-upstream-081.py", "workflow: last of the DXMT/airconv/winemetal patches")
check(wf.find("python3 tools/patch-dxmt-upstream-081.py") < wf.find("- name: Build i386 farm (WoW64)"), "workflow: before the i386 farm is built")
check("python3 tests/host/check-silverspot-dxmt-upstream.py\n" in wf, "the IPA build runs this check")

dx = R / "dxmt/src"
if not (dx / "airconv").is_dir():
    print("skip the DXMT part: the submodule is not checked out")
else:
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        shutil.copytree(dx, t / "dxmt/src")
        (t / "build").mkdir()
        shutil.copy(R / "build/madeira_cfg.h", t / "build/madeira_cfg.h")
        shutil.copytree(R / "research/remote-metal", t / "research/remote-metal")
        bad = []
        for s in chain[:-1]:
            p = subprocess.run([sys.executable, str(R / s)], cwd=t, capture_output=True, text=True)
            if p.returncode:
                bad.append((s, (p.stdout + p.stderr)[-300:]))
        check(not bad, "every DXMT patch ahead of it applies", bad)
        before = {path: (t / "dxmt" / path).read_text() for path in {h[1] for h in hunks}}
        r1 = subprocess.run([sys.executable, str(script)], cwd=t, capture_output=True, text=True)
        after = {path: (t / "dxmt" / path).read_text() for path in before}
        r2 = subprocess.run([sys.executable, str(script)], cwd=t, capture_output=True, text=True)
        check(r1.returncode == 0 and f"patched ({len(hunks)} hunks of 31 upstream fixes; 0 already in)" in r1.stdout, "it applies after them, every hunk", r1.stdout + r1.stderr)
        check(r2.returncode == 0 and "already patched" in r2.stdout and all((t / "dxmt" / p).read_text() == after[p] for p in after), "twice is a no-op")
        for c, path, old, new in hunks:
            if not (new in after[path] and old not in after[path]):
                check(False, f"{c}: its upstream code is in {path}")
        check(all(new in after[p] for _, p, _, new in hunks), "every fix's upstream code is in place")
        # Silverspot (2026-12-11): 5c6ca00 copied pixel_formats into the native pixel-shader arguments, a member the pinned DXMT's struct
        # does not have; winemetal_unix.c then did not compile for iOS. It is left out, and no hunk may bring the member back while the
        # native struct lacks it.
        native = (t / "dxmt/src/airconv/airconv_public.h").read_text().split("struct SM50_SHADER_PSO_PIXEL_SHADER_DATA {")[1].split("};")[0]
        check("5c6ca00" not in commits and ("pixel_formats" in native or not any("pixel_formats" in new for *_, new in hunks)),
              "5c6ca00 is left out: the pinned DXMT's native pixel-shader arguments have no pixel_formats (it did not compile for iOS)")
        check("pDesc->RenderTarget[i].DestBlend = desc_.RenderTarget[i].DestBlend;" in after["src/d3d11/d3d11_state_object.cpp"]
              and "DestBlend = renderTarget.SrcBlendAlpha" not in after["src/d3d11/d3d11_state_object.cpp"], "05e4a9f: GetDesc no longer swaps DestBlend and SrcBlendAlpha")
        check("case D3D11_SB_OPERAND_TYPE_OUTPUT_CONTROL_POINT_ID: {" in after["src/airconv/dxbc_instructions.cpp"]
              and "    DXASSERT_DXBC(false);\n    return 0u;\n" in after["src/airconv/dxbc_instructions.cpp"]
              and "IndexByTempComponent, IndexByControlPointId>;" in after["src/airconv/dxbc_instructions.hpp"]
              and "ir.CreateAdd(res.thread_id_in_patch, ir.getInt32(SrcOpIndex.offset))" in after["src/airconv/nt/dxbc_converter_base.cpp"],
              "ce001df: a control-point-ID relative index is read and loaded, and the switch's default returns")
        check("air.CreateCountZero(ir.CreateNot(Value), true)" not in after["src/airconv/nt/dxbc_converter_base.cpp"]
              and "llvm::ConstantInt::get(Value->getType(), 1)" in after["src/airconv/nt/dxbc_converter_base.cpp"],
              "ffd907f+d1c926c: firstbit_shi of a negative value counts leading bits, for vectors too")
        # a moved anchor: the first hunk's file changed; nothing is written anywhere
        for p in before:
            (t / "dxmt" / p).write_text(before[p])
        c0, p0, old0, _ = hunks[-1]
        moved = before[p0].replace(old0, old0.replace("\n", "\n\n", 1), 1)
        (t / "dxmt" / p0).write_text(moved)
        r3 = subprocess.run([sys.executable, str(script)], cwd=t, capture_output=True, text=True)
        check(r3.returncode != 0 and c0 in r3.stderr and "anchor moved" in r3.stderr
              and all((t / "dxmt" / p).read_text() == (moved if p == p0 else before[p]) for p in before),
              "a moved anchor stops it by commit and nothing is written", r3.stdout + r3.stderr)

# the 64-bit opt-in d3d11-src.dll: tools/build-d3d11-dll.sh runs it on its copy (no airconv there), before the fresh shaders
b = (R / "tools/build-d3d11-dll.sh").read_text()
k = b.find('python3 "$R/tools/patch-dxmt-upstream-081.py" --only src/d3d11,src/dxmt')
check(0 < k < b.find("FRESH_SHADERS=0") and b.find('[ "$LSFG_BRIDGE" = 1 ]') < k and "did not apply to the d3d11-src.dll copy" in b,
      "d3d11-src.dll: its copy gets the d3d11 and dxmt fixes after BCD's patches, before the fresh shaders; a miss only warns")
if (dx / "d3d11").is_dir():
    with tempfile.TemporaryDirectory() as tmp:
        t2 = pathlib.Path(tmp)
        for d in ("d3d11", "d3d10", "dxmt", "util", "winemetal"):
            shutil.copytree(dx / d, t2 / "dxmt/src" / d)
        r = subprocess.run([sys.executable, str(script), "--only", "src/d3d11,src/dxmt"], cwd=t2, capture_output=True, text=True)
        n = len([h for h in hunks if h[1].startswith(("src/d3d11/", "src/dxmt/"))])
        wm = (t2 / "dxmt/src/winemetal/unix/winemetal_unix.c").read_text() == (dx / "winemetal/unix/winemetal_unix.c").read_text()
        check(r.returncode == 0 and f"patched ({n} hunks of 21 upstream fixes" in r.stdout and wm,
              "--only src/d3d11,src/dxmt: those hunks on a copy without airconv, nothing else touched", r.stdout + r.stderr)

doc = (R / "docs/silverspot/dxmt-upstream.md").read_text()
check(all(c in doc for c in want) and "cc59982" in doc, "docs/silverspot/dxmt-upstream.md lists what was taken and what was not")
check("tools/patch-dxmt-upstream-081.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md")
print("all good" if ok else "FAILED")
sys.exit(0 if ok else 1)
