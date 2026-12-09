#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): eighty-one upstream Wine fixes for text, 2D graphics, windows and controls
# (tools/patch-wine-upstream-graphics-fixes.py).
"""Checks the seventh batch of upstream Wine fixes and its wiring (docs/silverspot/wine-upstream.md).

- the script: SPDX header and date, 81 commits, each titled and listed in the docstring, every hunk idempotent, only the PE files of
  the DLLs it names (no unix side, no iOS copy);
- the workflow: it runs after the sixth batch and before the i386 farm; GDI+'s, Direct2D's and DirectDraw's files are put back after
  the extra-DLL step and not before, the rest after the farm; the farm's cache key hashes it, and this check runs;
- the docs and CHANGES describe it;
- with the Wine submodule checked out (or MADEIRA_WINE_TREE): in a copy, after the steps before it in the workflow, every commit applies,
  a second run is a no-op, and a moved anchor leaves that commit out with a warning while the others go in.
"""
import importlib.util
import os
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


script = R / "tools/patch-wine-upstream-graphics-fixes.py"
text = script.read_text()
check(text.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-09)"), "SPDX header and date")
spec = importlib.util.spec_from_file_location("gfixes", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
units = sorted(set(c for c, *_ in mod.HUNKS))
commits = sorted(c for u in units for c in u.split("+"))
check(len(commits) == 81 and len(set(commits)) == 81 and set(units) == set(mod.TITLES) and not any("+" in u for u in units),
      "eighty-one upstream commits, one unit each, each titled", units)
check(all(f"  {c}  {mod.TITLES[c]}"[:60] in mod.__doc__ for c in commits), "the docstring lists every commit with its upstream subject")
check(all(new != old and old not in new for _, _, old, new in mod.HUNKS), "every hunk is idempotent (its new text does not contain the old)")
files = sorted(set(p for _, p, *_ in mod.HUNKS))
extras_dlls = ("gdiplus", "d2d1", "ddraw")
farm_dlls = ("dwrite", "gdi32", "user32", "comctl32", "comctl32_v6", "comdlg32", "uxtheme", "wined3d", "dbghelp", "dsound", "rpcrt4",
             "sechost", "hidclass.sys", "windowscodecs")
extras_files = [f for f in files if f.split("/")[1] in extras_dlls]
farm_files = [f for f in files if f not in extras_files]
check(all(f.startswith("dlls/") and f.split("/")[1] in extras_dlls + farm_dlls for f in files), "only the DLLs it names", files)
check(sorted(f for f in files if f.endswith("Makefile.in")) == ["dlls/dwrite/Makefile.in", "dlls/hidclass.sys/Makefile.in"],
      "build files: only dwrite's and hidclass.sys's imports")
check(not any("/unix" in f for f in files), "no unix-side file")

wf = (R / ".github/workflows/build-ipa.yml").read_text()
step = wf.find("run: python3 tools/patch-wine-upstream-graphics-fixes.py wine\n")
check(0 < wf.find("run: python3 tools/patch-wine-upstream-app-fixes.py wine\n") < step < wf.find("- name: Build i386 farm (WoW64)"),
      "workflow: after the sixth batch, before the i386 farm")
check(wf.count("tools/patch-wine-upstream-graphics-fixes.py wine") == 1, "workflow: run once")
check("'tools/patch-wine-*.py'" in wf[wf.find("- name: i386 farm revision"):][:600], "the i386 farm's cache key hashes the script")


def put_back(name):
    put = wf[wf.find(name):]
    put = put[:put.find("\n\n")]
    got = set()
    for m in re.finditer(r"git -C wine checkout -- ([^\n#]+)", put):
        got.update(m.group(1).split())
    return got


farm_put = put_back("- name: Put back the files patched for the i386 farm only")
extras_put = put_back("- name: Put back the upstream fixes' files of the arm64ec extras (Silverspot)")
check(farm_files and all(f in farm_put for f in farm_files)
      and wf.find("- name: Build i386 farm (WoW64)") < wf.find("- name: Put back the files patched for the i386 farm only")
      < wf.find("- name: Build extra Wine DLLs for arm64ec"),
      "workflow: the other DLLs' files are put back after the i386 farm",
      [f for f in farm_files if f not in farm_put])
check(extras_files and all(f in extras_put and f not in farm_put for f in extras_files)
      and wf.find("- name: Build extra Wine DLLs for arm64ec") < wf.find("- name: Put back the upstream fixes' files of the arm64ec extras (Silverspot)"),
      "workflow: GDI+'s, Direct2D's and DirectDraw's files are put back after the extra-DLL step, not before",
      [f for f in extras_files if f not in extras_put or f in farm_put])
check("python3 tests/host/check-silverspot-wine-graphics-fixes.py" in wf, "workflow: runs this check")

doc = (R / "docs/silverspot/wine-upstream.md").read_text()
check("patch-wine-upstream-graphics-fixes.py" in doc and all(c in doc for c in commits), "docs/silverspot/wine-upstream.md describes the batch")
check("patch-wine-upstream-graphics-fixes.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has the entry")

wine = pathlib.Path(os.environ.get("MADEIRA_WINE_TREE") or R / "wine")
if not all((wine / f).is_file() for f in files):
    print("skip the Wine part: no Wine tree with these files here (a sparse checkout lacks libs/)")
else:
    # the workflow's earlier Wine patches that touch these files, in its order
    before = ["tools/patch-wine-mf-session-keep-node.py", "tools/patch-wine-upstream-fixes.py", "tools/patch-wine-upstream-game-fixes.py",
              "tools/patch-wine-upstream-media-fixes.py", "tools/patch-wine-upstream-runtime-fixes.py",
              "tools/patch-wine-upstream-system-fixes.py", "tools/patch-wine-upstream-app-fixes.py"]
    check(all(0 < wf.find(f"run: python3 {sc} wine\n") < step for sc in before)
          and sorted(before, key=lambda sc: wf.find(f"run: python3 {sc} wine\n")) == before,
          "workflow: the earlier patches of these files run before it, in this order")
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        tree = t / "wine"
        shutil.copytree(wine, tree, ignore=shutil.ignore_patterns(".git"), symlinks=True)
        for n in ("tools", "build", "tests"):
            (t / n).symlink_to(R / n)
        for sc in before:
            q = subprocess.run([sys.executable, str(R / sc), "wine"], cwd=t, capture_output=True, text=True)
            check(q.returncode == 0, f"{sc} applies to the copy", q.stdout + q.stderr)
        snap = {f: (tree / f).read_text() for f in files}
        p = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p.returncode == 0 and "applied (203 hunks of 81 upstream fixes; 0 already in; 0 left out)" in p.stdout,
              "after the steps before it, every commit applies", p.stdout + p.stderr)
        p2 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p2.returncode == 0 and "already applied" in p2.stdout, "a second run is a no-op", p2.stdout + p2.stderr)
        for f, s in snap.items():
            (tree / f).write_text(s)
        moved = "dlls/windowscodecs/ddsformat.c"
        (tree / moved).write_text(snap[moved].replace("frame_stride = This->info.width * bpp / 8;", "frame_stride = (This->info.width * bpp) / 8;"))
        p3 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p3.returncode == 0 and "::warning::" in p3.stdout and "258ee951ab" in p3.stdout and "1 left out" in p3.stdout,
              "a moved anchor leaves that commit out, with a warning, and the others go in", p3.stdout + p3.stderr)

print("check-silverspot-wine-graphics-fixes:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
