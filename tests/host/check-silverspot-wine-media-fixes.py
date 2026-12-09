#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): twenty-two upstream Wine fixes for audio, video and input DLLs (tools/patch-wine-upstream-media-fixes.py).
"""Checks the third batch of upstream Wine fixes and its wiring (docs/silverspot/wine-upstream.md).

- the script: SPDX header and date, 22 commits, each titled and listed in the docstring, every hunk idempotent, only PE files of the
  DLLs it names (no unix side, no iOS copy);
- the workflow: it runs after the second batch and before the i386 farm, every file it touches is put back after the farm (before the
  extra-DLL step), the farm's cache key hashes it, and this check runs;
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


script = R / "tools/patch-wine-upstream-media-fixes.py"
text = script.read_text()
check(text.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-09)"), "SPDX header and date")
spec = importlib.util.spec_from_file_location("mfixes", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
commits = sorted(set(c for c, *_ in mod.HUNKS))
check(len(commits) == 22 and set(commits) == set(mod.TITLES), "twenty-two upstream commits, each titled", commits)
check(all(c in mod.__doc__ for c in commits), "the docstring lists every commit")
check(all(new != old and old not in new for _, _, old, new in mod.HUNKS), "every hunk is idempotent (its new text does not contain the old)")
files = sorted(set(p for _, p, *_ in mod.HUNKS))
dlls = ("dmime", "mf", "mfplat", "mfreadwrite", "mmdevapi", "quartz", "winegstreamer", "winmm", "xinput1_3")
check(all(f.split("/")[0] == "dlls" and f.split("/")[1] in dlls for f in files), "only the DLLs it names", files)
check("dlls/winegstreamer/wg_parser.c" not in files and not any("/unix" in f for f in files), "no unix-side file")

wf = (R / ".github/workflows/build-ipa.yml").read_text()
step = wf.find("run: python3 tools/patch-wine-upstream-media-fixes.py wine\n")
check(0 < wf.find("run: python3 tools/patch-wine-upstream-game-fixes.py wine\n") < step < wf.find("- name: Build i386 farm (WoW64)"),
      "workflow: after the second batch, before the i386 farm")
check(wf.count("tools/patch-wine-upstream-media-fixes.py wine") == 1, "workflow: run once")
check("'tools/patch-wine-*.py'" in wf[wf.find("- name: i386 farm revision"):][:600], "the i386 farm's cache key hashes the script")


def put_back(name):
    put = wf[wf.find(name):]
    put = put[:put.find("\n\n")]
    got = set()
    for m in re.finditer(r"git -C wine checkout -- ([^\n#]+)", put):
        got.update(m.group(1).split())
    return got


farm_put = put_back("- name: Put back the files patched for the i386 farm only")
check(files and all(f in farm_put for f in files)
      and wf.find("- name: Build i386 farm (WoW64)") < wf.find("- name: Put back the files patched for the i386 farm only")
      < wf.find("- name: Build extra Wine DLLs for arm64ec"),
      "workflow: every file it touches is put back after the i386 farm, before the extra-DLL step",
      [f for f in files if f not in farm_put])
check("python3 tests/host/check-silverspot-wine-media-fixes.py" in wf, "workflow: runs this check")

doc = (R / "docs/silverspot/wine-upstream.md").read_text()
check("patch-wine-upstream-media-fixes.py" in doc and all(c in doc for c in commits), "docs/silverspot/wine-upstream.md describes the batch")
check("patch-wine-upstream-media-fixes.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has the entry")

wine = pathlib.Path(os.environ.get("MADEIRA_WINE_TREE") or R / "wine")
if not (wine / "dlls/xinput1_3/main.c").is_file():
    print("skip the Wine part: no Wine tree with dlls/ here")
else:
    # the workflow's earlier Wine patches that touch these files, in its order
    before = ["tools/patch-wine-mf-session-keep-node.py", "tools/patch-wine-upstream-fixes.py", "tools/patch-wine-upstream-game-fixes.py"]
    check(all(0 < wf.find(f"run: python3 {sc} wine\n") < step for sc in before)
          and wf.find(f"run: python3 {before[0]} wine\n") < wf.find(f"run: python3 {before[1]} wine\n") < wf.find(f"run: python3 {before[2]} wine\n"),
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
        check(p.returncode == 0 and "applied (32 hunks of 22 upstream fixes; 0 already in; 0 left out)" in p.stdout,
              "after the steps before it, every commit applies", p.stdout + p.stderr)
        p2 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p2.returncode == 0 and "already applied" in p2.stdout, "a second run is a no-op", p2.stdout + p2.stderr)
        for f, s in snap.items():
            (tree / f).write_text(s)
        moved = "dlls/winmm/joystick.c"
        (tree / moved).write_text(snap[moved].replace("static", "static  "))
        p3 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p3.returncode == 0 and "::warning::" in p3.stdout and "38ef683d6d" in p3.stdout and "1 left out" in p3.stdout,
              "a moved anchor leaves that commit out, with a warning, and the others go in", p3.stdout + p3.stderr)

print("check-silverspot-wine-media-fixes:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
