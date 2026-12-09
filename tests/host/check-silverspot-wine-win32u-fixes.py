#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): upstream Wine fixes for win32u's unix side (tools/patch-wine-upstream-win32u-fixes.py and BCD's iOS copies).
"""Checks the tenth batch of upstream Wine fixes and its wiring (docs/silverspot/wine-upstream.md).

- the script: SPDX header and date, 7 commits, each titled and listed in the docstring with the iOS-copy commits and the left-out ones,
  every hunk idempotent, only win32u's unix files that build/win32u-unix/build.sh compiles from the tree;
- the workflow: it runs after the ninth batch and before ntdll-unix, win32u-unix and the i386 farm; the files are put back after the
  farm; the farm's cache key hashes it, and this check runs;
- BCD's iOS copies carry the other six fixes (sysparams_ios.c, class_ios.c, defwnd_ios.c);
- the docs and CHANGES describe it;
- with the Wine submodule checked out (or MADEIRA_WINE_TREE): in a copy, after the steps before it in the workflow, every commit applies,
  a second run is a no-op, the later font.c patch still applies, and a moved anchor leaves that commit out with a warning while the
  others go in.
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


script = R / "tools/patch-wine-upstream-win32u-fixes.py"
text = script.read_text()
check(text.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-09)"), "SPDX header and date")
spec = importlib.util.spec_from_file_location("wfixes", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
units = sorted(set(c for c, *_ in mod.HUNKS))
want = sorted(["8bbb829c72", "eb3bde5485", "702e44767a", "b4622e972d", "0405e200e2", "e93c13bec0", "8cfb78cb0e"])
check(units == want and set(units) == set(mod.TITLES), "seven upstream commits, one unit each, each titled", units)
check(all(f"  {c}  {mod.TITLES[c]}" in mod.__doc__ for c in units), "the docstring lists every commit with its upstream subject")
ios = ["da3b638c85", "27aad48fa8", "f7fed8d7d5", "3e132b3cbb", "d36039e588"]
check(all(f"  {c}  " in mod.__doc__ for c in ios) and all(c in mod.__doc__ for c in ("e45f9ad9bd", "98243d5be9", "a755cb30cf")),
      "the docstring lists the iOS-copy commits and the left-out ones")
check(all(new != old and old not in new for _, _, old, new in mod.HUNKS), "every hunk is idempotent (its new text does not contain the old)")
files = sorted(set(p for _, p, *_ in mod.HUNKS))
ios_copies = {"class", "defwnd", "sysparams", "winstation", "message", "driver"}
check(files and all(re.fullmatch(r"dlls/win32u/(dibdrv/)?[a-z_]+\.c", f) and pathlib.PurePath(f).stem not in ios_copies
                    and pathlib.PurePath(f).stem != "main" for f in files),
      "only win32u's unix files that win32u-unix builds from the tree (not main.c, not the iOS copies)", files)
bs = (R / "build/win32u-unix/build.sh").read_text()
check("for src in $WINE_SRC/dlls/win32u/*.c $WINE_SRC/dlls/win32u/dibdrv/*.c; do" in bs, "build/win32u-unix/build.sh compiles the tree's files")

wf = (R / ".github/workflows/build-ipa.yml").read_text()
step = wf.find("run: python3 tools/patch-wine-upstream-win32u-fixes.py wine\n")
check(0 < wf.find("run: python3 tools/patch-wine-upstream-crt-fixes.py wine\n") < step < wf.find("- name: Build ntdll-unix")
      < wf.find("- name: Build win32u-unix") < wf.find("- name: Build i386 farm (WoW64)"),
      "workflow: after the ninth batch, before ntdll-unix, win32u-unix and the i386 farm")
check(wf.count("tools/patch-wine-upstream-win32u-fixes.py wine") == 1, "workflow: run once")
check("'tools/patch-wine-*.py'" in wf[wf.find("- name: i386 farm revision"):][:600], "the i386 farm's cache key hashes the script")
put = wf[wf.find("- name: Put back the files patched for the i386 farm only"):]
put = put[:put.find("\n\n")]
got = set()
for m in re.finditer(r"git -C wine checkout -- ([^\n#]+)", put):
    got.update(m.group(1).split())
check(all(f in got for f in files) and wf.find("- name: Build i386 farm (WoW64)") < wf.find("- name: Put back the files patched for the i386 farm only"),
      "workflow: the files are put back after the i386 farm", [f for f in files if f not in got])
check("python3 tests/host/check-silverspot-wine-win32u-fixes.py" in wf, "workflow: runs this check")

# --- BCD's iOS copies
sp = (R / "build/win32u-unix/sysparams_ios.c").read_text()
check("value = pci->device;" in sp and "value = pci->vendor;" in sp and "&pci->device, sizeof(pci->device)" not in sp
      and "&pci->vendor, sizeof(pci->vendor)" not in sp, "sysparams_ios.c: da3b638c85 (VendorId and DeviceId written as DWORDs)")
cl = (R / "build/win32u-unix/class_ios.c").read_text()
reg = cl[cl.find("ATOM WINAPI NtUserRegisterClassExWOW("):]
reg = reg[:reg.find("\n}\n")]
check(0 < reg.find("user_lock();") < reg.find("SERVER_START_REQ( create_class )") and "failed:\n    user_unlock();\n    NtUserDestroyCursor( sm_icon, 0 );\n    free( class );" in reg,
      "class_ios.c: 27aad48fa8 (the user lock is held across class creation)")
unr = cl[cl.find("BOOL WINAPI NtUserUnregisterClass("):]
unr = unr[:unr.find("\n}\n")]
check(0 < unr.find("user_lock();") < unr.find("SERVER_START_REQ( destroy_class )") and "if (!class)\n    {\n        user_unlock();\n        return FALSE;" in unr,
      "class_ios.c: 27aad48fa8 (and across class destruction)")
gci = cl[cl.find("ATOM WINAPI NtUserGetClassInfoEx("):]
gci = gci[:gci.find("\n}\n")]
check("return status ? 0 : atom;" in gci and "if (status) return 0;" not in gci and "release_class_ptr( class );" in gci,
      "class_ios.c: f7fed8d7d5 (the user lock is released on the error path)")
check("WCHAR buffer[MAX_ATOM_LEN + 1];" in cl, "class_ios.c: 3e132b3cbb (NtUserGetAtomName's buffer has room for the terminator)")
dw = (R / "build/win32u-unix/defwnd_ios.c").read_text()
check("NtUserGetWindowRect( *child, &rect, dpi );\n                        NtUserMapWindowPoints( NULL, hwnd, (POINT *)&rect, 2, dpi );" in dw,
      "defwnd_ios.c: d36039e588 (WM_PRINT excludes a child's whole rectangle)")
icon = dw[dw.find("static HICON set_window_icon("):]
icon = icon[:icon.find("\n}\n")]
check(icon.find("user_driver->pSetWindowIcons( hwnd, icon, &ii, icon_small, &ii_small );")
      < icon.find("NtGdiDeleteObjectApp( ii_small.hbmColor );") and "NtGdiDeleteObjectApp( ii.hbmMask );" in icon,
      "defwnd_ios.c: e93c13bec0 (the icon bitmaps are deleted after the driver call)")
drv = (R / "build/win32u-unix/driver_ios.c").read_text()
check("static void nulldrv_SetWindowIcons( HWND hwnd, HICON icon, const ICONINFO *ii, HICON icon_small, const ICONINFO *ii_small )\n{\n}" in drv,
      "driver_ios.c: the iOS driver's SetWindowIcons deletes nothing (so win32u must)")

doc = (R / "docs/silverspot/wine-upstream.md").read_text()
check("patch-wine-upstream-win32u-fixes.py" in doc and all(c in doc for c in units + ios), "docs/silverspot/wine-upstream.md describes the batch")
check("patch-wine-upstream-win32u-fixes.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has the entry")

wine = pathlib.Path(os.environ.get("MADEIRA_WINE_TREE") or R / "wine")
if not all((wine / f).is_file() for f in files):
    print("skip the Wine part: no Wine tree with these files here")
else:
    before = ["tools/patch-wine-upstream-game-fixes.py"]
    after = "tools/patch-wine-enumfonts-facename.py"
    check(all(0 < wf.find(f"run: python3 {sc} wine\n") < step for sc in before) and step < wf.find(f"python3 {after} wine\n"),
          "workflow: game-fixes runs before it and the font.c patch after it")
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        tree = t / "wine"
        shutil.copytree(wine, tree, ignore=shutil.ignore_patterns(".git"), symlinks=True)
        for n in ("tools", "build", "tests"):
            (t / n).symlink_to(R / n)
        for sc in ["tools/patch-wine-upstream-fixes.py"] + before:   # game-fixes expects the first batch in
            q = subprocess.run([sys.executable, str(R / sc), "wine"], cwd=t, capture_output=True, text=True)
            check(q.returncode == 0, f"{sc} applies to the copy", q.stdout + q.stderr)
        snap = {f: (tree / f).read_text() for f in files}
        p = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p.returncode == 0 and "applied (25 hunks of 7 upstream fixes; 0 already in; 0 left out)" in p.stdout,
              "after the steps before it, every commit applies", p.stdout + p.stderr)
        p2 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p2.returncode == 0 and "already applied" in p2.stdout, "a second run is a no-op", p2.stdout + p2.stderr)
        q = subprocess.run([sys.executable, str(R / after), "wine"], cwd=t, capture_output=True, text=True)
        check(q.returncode == 0, f"{after} still applies after it", q.stdout + q.stderr)
        for f, s in snap.items():
            (tree / f).write_text(s)
        moved = "dlls/win32u/input.c"
        (tree / moved).write_text(snap[moved].replace(".bMaxVSCtoVK = ARRAY_SIZE(vsc_to_vk),", ".bMaxVSCtoVK = ARRAY_SIZE( vsc_to_vk ),"))
        p3 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p3.returncode == 0 and "::warning::" in p3.stdout and "702e44767a" in p3.stdout and "1 left out" in p3.stdout,
              "a moved anchor leaves that commit out, with a warning, and the others go in", p3.stdout + p3.stderr)

print("check-silverspot-wine-win32u-fixes:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
