#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): Wine's bundled libpng, libtiff, zlib, mpg123, Little CMS and FAudio at upstream Wine's newer imports.
"""Checks tools/patch-wine-bundled-libs.py, its diffs and its wiring (docs/silverspot/wine-libs.md).

- each diff in tools/wine-libs/ has the SHA-256 the script names, changes only files under libs/<its library>/ (none added, none
  removed), and adds the version line the script looks for;
- the workflow runs the script after the other Wine source patches and before the i386 farm and the arm64ec extras are built, and
  puts the six libraries back after the extra-DLL step;
- zlib's bundled licence copy carries 1.4's notice, and the notices name the new releases;
- when a Wine tree is at hand (wine/libs, or MADEIRA_WINE_LIBS_TREE pointing at a tree with libs/), the script applies, a second run
  finds everything already in, and --verify agrees; the run happens in a copy, never in that tree.
"""
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
failed = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failed.append(what)


script = root / "tools/patch-wine-bundled-libs.py"
spec = importlib.util.spec_from_file_location("patch_wine_bundled_libs", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
entries = [(lib, name, sha, mf, marker) for lib, name, sha, (mf, marker) in mod.LIBS]
check([e[0] for e in entries] == ["png", "tiff", "zlib", "mpg123", "lcms2", "faudio"], "the script lists png, tiff, zlib, mpg123, lcms2 and faudio")
diffs = sorted(p.name for p in (root / "tools/wine-libs").glob("*.diff"))
check(diffs == sorted(e[1] for e in entries), "tools/wine-libs holds exactly the script's six diffs")
for lib, name, sha, marker_file, marker in entries:
    d = root / "tools/wine-libs" / name
    if not d.exists():
        check(False, f"{name} exists")
        continue
    body = d.read_bytes()
    check(hashlib.sha256(body).hexdigest() == sha, f"{name} has the SHA-256 the script names")
    s = body.decode("utf-8", "replace")
    paths = re.findall(r"^diff --git a/(\S+) b/(\S+)$", s, re.M)
    check(paths and all(a == b and a.startswith(f"libs/{lib}/") for a, b in paths), f"{name} changes only libs/{lib}/")
    check(not re.search(r"^(new|deleted) file mode", s, re.M) and "rename from" not in s, f"{name} adds and removes no file")
    check(marker_file.startswith(f"libs/{lib}/") and any(l.startswith("+") and marker in l for l in s.splitlines()),
          f"{name} brings the version line the script looks for")

wf = (root / ".github/workflows/build-ipa.yml").read_text()


def at(s):
    i = wf.find(s)
    return i if i >= 0 else None


step = at("run: python3 tools/patch-wine-bundled-libs.py wine")
game = at("run: python3 tools/patch-wine-upstream-game-fixes.py wine")
farm = at("- name: Build i386 farm (WoW64)")
extra = at("- name: Build extra Wine DLLs for arm64ec")
back = at("git -C wine checkout -- libs/png libs/tiff libs/zlib libs/mpg123 libs/lcms2 libs/faudio   # tools/patch-wine-bundled-libs.py")
check(None not in (step, game, farm, extra, back) and game < step < farm < extra < back,
      "the workflow patches after the game-DLL fixes, before the i386 farm and the arm64ec extras, and puts the libraries back after")
check(wf.count("tools/patch-wine-bundled-libs.py wine") == 1, "the workflow runs the script once")
check("python3 tests/host/check-silverspot-wine-libs.py" in wf, "the workflow runs this check")
key = re.search(r"tools/patch-wine-\*\.py", wf)
check(key is not None, "the i386 farm's cache key hashes tools/patch-wine-*.py, so a changed diff (and its SHA-256) rebuilds the farm")

lic = (root / "app/Madeira/legal/LICENSES/wine-libs/zlib-LICENSE.txt").read_text()
check("(C) 1995-2026 Jean-loup Gailly and Mark Adler" in lic, "the bundled zlib licence carries 1.4's notice")
for p in ("THIRD-PARTY-NOTICES.md", "app/Madeira/legal/THIRD-PARTY-NOTICES.md"):
    check("libpng 1.6.59, libtiff 4.7.2, zlib 1.4, mpg123 1.33.7, Little CMS 2.20 and FAudio 26.10" in (root / p).read_text(),
          f"{p} names the new releases")
doc = root / "docs/silverspot/wine-libs.md"
check(doc.exists() and "Honest limits" in doc.read_text(), "docs/silverspot/wine-libs.md exists, with its limits")
check("patch-wine-bundled-libs.py" in (root / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has the entry")

tree = None
for cand in (os.environ.get("MADEIRA_WINE_LIBS_TREE"), str(root / "wine")):
    if cand and (Path(cand) / "libs/zlib/zlib.h").exists():
        tree = Path(cand)
        break
if tree is None:
    print("note: no Wine tree with libs/ here; the script is not run")
else:
    with tempfile.TemporaryDirectory() as t:
        copy = Path(t) / "wine"
        shutil.copytree(tree / "libs", copy / "libs", symlinks=True)

        def run(*a):
            r = subprocess.run([sys.executable, str(script), str(copy), *a], capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

        c1, o1 = run()
        c2, o2 = run()
        c3, o3 = run("--verify")
        check(c1 == 0 and "::warning::" not in o1 and ("applied png, tiff, zlib, mpg123, lcms2, faudio" in o1 or "already applied" in o1),
              f"the script brings all six libraries into a copy of {tree}/libs")
        check(c2 == 0 and "already applied" in o2, "a second run finds them already in")
        check(c3 == 0 and "already" in o3, "--verify agrees")
        for lib, name, sha, marker_file, marker in entries:
            check(marker in (copy / marker_file).read_text(errors="replace"), f"{marker_file} has the new version")

print("check-silverspot-wine-libs:", "FAIL" if failed else "PASS")
sys.exit(1 if failed else 0)
