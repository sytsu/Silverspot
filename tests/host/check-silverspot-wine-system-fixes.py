#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): forty-one upstream Wine fixes for networking, TLS and crypto, OLE automation and kernelbase
# (tools/patch-wine-upstream-system-fixes.py).
"""Checks the fifth batch of upstream Wine fixes and its wiring (docs/silverspot/wine-upstream.md).

- the script: SPDX header and date, 41 commits (one unit of two), each titled and listed in the docstring, every hunk idempotent, only
  the PE files of the DLLs it names (no unix side, no iOS copy);
- the workflow: it runs after the fourth batch and before the i386 farm; every file is put back after the farm, before the extra-DLL
  step (the 64-bit DLLs stay the committed ones); the farm's cache key hashes it, and this check runs;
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


script = R / "tools/patch-wine-upstream-system-fixes.py"
text = script.read_text()
check(text.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-09)"), "SPDX header and date")
spec = importlib.util.spec_from_file_location("sfixes", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
units = sorted(set(c for c, *_ in mod.HUNKS))
commits = sorted(c for u in units for c in u.split("+"))
check(len(commits) == 41 and len(set(commits)) == 41 and set(units) == set(mod.TITLES)
      and [u for u in units if "+" in u] == ["199ef80eb0+863ffbe877"], "forty-one upstream commits in 40 units, one of them grouped, each titled", units)
check(all(c in mod.__doc__ for c in commits) and all(u in mod.__doc__ for u in units if "+" in u), "the docstring lists every commit and unit")
check(all(new != old and old not in new for _, _, old, new in mod.HUNKS), "every hunk is idempotent (its new text does not contain the old)")
files = sorted(set(p for _, p, *_ in mod.HUNKS))
dlls = ("winhttp", "wininet", "urlmon", "iphlpapi", "dnsapi", "crypt32", "rsaenh", "ncrypt", "secur32", "msv1_0", "sechost", "ole32",
        "oleaut32", "shell32", "kernelbase")
check(all(f.startswith("dlls/") and f.split("/")[1] in dlls and f.endswith(".c") for f in files), "only the DLLs it names", files)
check(not any("/unix" in f for f in files), "no unix-side file")

wf = (R / ".github/workflows/build-ipa.yml").read_text()
step = wf.find("run: python3 tools/patch-wine-upstream-system-fixes.py wine\n")
check(0 < wf.find("run: python3 tools/patch-wine-upstream-runtime-fixes.py wine\n") < step < wf.find("- name: Build i386 farm (WoW64)"),
      "workflow: after the fourth batch, before the i386 farm")
check(wf.count("tools/patch-wine-upstream-system-fixes.py wine") == 1, "workflow: run once")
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
check(files and all(f in farm_put for f in files)
      and wf.find("- name: Build i386 farm (WoW64)") < wf.find("- name: Put back the files patched for the i386 farm only")
      < wf.find("- name: Build extra Wine DLLs for arm64ec"),
      "workflow: every file is put back after the i386 farm, before the extra-DLL step", [f for f in files if f not in farm_put])
check(not any(f in extras_put for f in files), "workflow: none waits for the extras' put-back")
check("python3 tests/host/check-silverspot-wine-system-fixes.py" in wf, "workflow: runs this check")

doc = (R / "docs/silverspot/wine-upstream.md").read_text()
check("patch-wine-upstream-system-fixes.py" in doc and all(c in doc for c in commits), "docs/silverspot/wine-upstream.md describes the batch")
check("patch-wine-upstream-system-fixes.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has the entry")

wine = pathlib.Path(os.environ.get("MADEIRA_WINE_TREE") or R / "wine")
if not all((wine / f).is_file() for f in files):
    print("skip the Wine part: no Wine tree with these files here (a sparse checkout lacks libs/)")
else:
    # the workflow's earlier Wine patches that touch these files, in its order
    before = ["tools/patch-wine-mf-session-keep-node.py", "tools/patch-wine-upstream-fixes.py", "tools/patch-wine-upstream-game-fixes.py",
              "tools/patch-wine-upstream-media-fixes.py", "tools/patch-wine-upstream-runtime-fixes.py"]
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
        check(p.returncode == 0 and "applied (59 hunks of 41 upstream fixes; 0 already in; 0 left out)" in p.stdout,
              "after the steps before it, every commit applies", p.stdout + p.stderr)
        p2 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p2.returncode == 0 and "already applied" in p2.stdout, "a second run is a no-op", p2.stdout + p2.stderr)
        for f, s in snap.items():
            (tree / f).write_text(s)
        moved = "dlls/dnsapi/record.c"
        (tree / moved).write_text(snap[moved].replace("dst->wDataLength = sizeof(dst->Data.MX);", "dst->wDataLength = sizeof( dst->Data.MX );"))
        p3 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p3.returncode == 0 and "::warning::" in p3.stdout and "68302741b2" in p3.stdout and "1 left out" in p3.stdout,
              "a moved anchor leaves that commit out, with a warning, and the others go in", p3.stdout + p3.stderr)

print("check-silverspot-wine-system-fixes:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
