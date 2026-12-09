#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): nineteen upstream Wine fixes for the C and C++ runtimes (tools/patch-wine-upstream-crt-fixes.py).
"""Checks the ninth batch of upstream Wine fixes and its wiring (docs/silverspot/wine-upstream.md).

- the script: SPDX header and date, 19 commits in 14 units (two grouped), each titled and listed in the docstring, every hunk idempotent
  (the one addition at the end of a file counts as in by its new text), only the PE files of the runtimes it names (no unix side);
- the workflow: it runs after the eighth batch and before the i386 farm; msvcp90's files and the msvcp export lists are put back after the
  extra-DLL step and not before, msvcrt's, ucrtbase's, the msvcr export lists and the header after the farm; the farm's cache key hashes
  it, and this check runs;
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


script = R / "tools/patch-wine-upstream-crt-fixes.py"
text = script.read_text()
check(text.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-09)"), "SPDX header and date")
spec = importlib.util.spec_from_file_location("mfixes", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
units = sorted(set(c for c, *_ in mod.HUNKS))
commits = sorted(c for u in units for c in u.split("+"))
groups = ["03f9037eb2+9bd34b1c62+ac8f33323b+2ab1f5057e", "2e6693e529+cfed9efa76+8bbb0f1988"]
check(len(commits) == 19 and len(set(commits)) == 19 and len(units) == 14 and set(units) == set(mod.TITLES)
      and sorted(u for u in units if "+" in u) == groups, "nineteen upstream commits in 14 units, two of them grouped, each titled", units)
check(all(f"  {c}  " in mod.__doc__ for c in commits) and all(u in mod.__doc__ for u in groups)
      and all(t in mod.__doc__ for u in units for t in mod.TITLES[u].split(" / ")), "the docstring lists every commit with its upstream subject")
appends = [(c, p) for c, p, old, new in mod.HUNKS if old in new]
check(all(new != old for _, _, old, new in mod.HUNKS) and appends == [("15e6c350d2", "dlls/msvcp90/msvcp_main.c")],
      "every hunk is idempotent (only GetNextAsyncId's addition at the end of msvcp_main.c holds its old text)", appends)
check("53cdeec659" in mod.__doc__ and "53cdeec659" not in units, "the abort fastfail commit is left out and says why")
files = sorted(set(p for _, p, *_ in mod.HUNKS))
extras_dlls = ("msvcp60", "msvcp70", "msvcp71", "msvcp80", "msvcp90", "msvcp100", "msvcp110", "msvcp120", "msvcp120_app", "msvcp140",
               "msvcp_win")
farm_dlls = ("msvcrt", "ucrtbase", "msvcr80", "msvcr90", "msvcr100", "msvcr110", "msvcr120", "msvcr120_app")
extras_files = [f for f in files if f.startswith("dlls/") and f.split("/")[1] in extras_dlls]
farm_files = [f for f in files if f not in extras_files]
check(all(f.startswith("dlls/") and f.split("/")[1] in extras_dlls + farm_dlls or f == "include/msvcrt/corecrt_malloc.h" for f in files),
      "only the runtimes it names (and the header that declares _aligned_recalloc)", files)
check(all(f.endswith((".c", ".spec", ".h")) for f in files), "C sources, export lists and the header only")
check(not any("/unix" in f for f in files), "no unix-side file")

wf = (R / ".github/workflows/build-ipa.yml").read_text()
step = wf.find("run: python3 tools/patch-wine-upstream-crt-fixes.py wine\n")
check(0 < wf.find("run: python3 tools/patch-wine-upstream-misc-fixes.py wine\n") < step < wf.find("- name: Build i386 farm (WoW64)"),
      "workflow: after the eighth batch, before the i386 farm")
check(wf.count("tools/patch-wine-upstream-crt-fixes.py wine") == 1, "workflow: run once")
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
      "workflow: msvcp90's files and the msvcp export lists are put back after the extra-DLL step, not before",
      [f for f in extras_files if f not in extras_put or f in farm_put])
check("python3 tests/host/check-silverspot-wine-crt-fixes.py" in wf, "workflow: runs this check")

doc = (R / "docs/silverspot/wine-upstream.md").read_text()
check("patch-wine-upstream-crt-fixes.py" in doc and all(c in doc for c in commits), "docs/silverspot/wine-upstream.md describes the batch")
check("patch-wine-upstream-crt-fixes.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has the entry")

wine = pathlib.Path(os.environ.get("MADEIRA_WINE_TREE") or R / "wine")
if not all((wine / f).is_file() for f in files):
    print("skip the Wine part: no Wine tree with these files here (a sparse checkout lacks libs/)")
else:
    # the workflow's earlier Wine patches that touch these files, in its order
    before = ["tools/patch-wine-upstream-fixes.py", "tools/patch-wine-upstream-game-fixes.py", "tools/patch-wine-upstream-runtime-fixes.py"]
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
        check(p.returncode == 0 and "applied (103 hunks of 19 upstream fixes; 0 already in; 0 left out)" in p.stdout,
              "after the steps before it, every commit applies", p.stdout + p.stderr)
        p2 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p2.returncode == 0 and "already applied" in p2.stdout, "a second run is a no-op", p2.stdout + p2.stderr)
        for f, s in snap.items():
            (tree / f).write_text(s)
        moved = "dlls/msvcrt/time.c"
        (tree / moved).write_text(snap[moved].replace("MSVCRT_CHECK_PMT( *time > 0 )", "MSVCRT_CHECK_PMT( *time >= 1 )"))
        p3 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p3.returncode == 0 and "::warning::" in p3.stdout and "ebf00fc6bf" in p3.stdout and "1 left out" in p3.stdout,
              "a moved anchor leaves that commit out, with a warning, and the others go in", p3.stdout + p3.stderr)

print("check-silverspot-wine-crt-fixes:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
