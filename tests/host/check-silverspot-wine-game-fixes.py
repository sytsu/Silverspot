#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): 189 more upstream Wine bug fixes for the DLLs games load (tools/patch-wine-upstream-game-fixes.py) and four
# into BCD's iOS copies of win32u and wineserver files, no switch. The workflow applies the script after tools/patch-wine-upstream-fixes.py
# and before the unix sides are compiled, and puts every file it touches back: the arm64ec extras' files after the extra-DLL step, the
# rest after the i386 farm. On the pinned tree after the first batch every commit applies (alone, all but the one that needs the first
# batch), twice is a no-op, a commit whose anchor moved is left out with a warning while the others still go in, and the workflow's
# other Wine patches on the same files still apply.
import importlib.util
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


script = R / "tools/patch-wine-upstream-game-fixes.py"
first = R / "tools/patch-wine-upstream-fixes.py"
text = script.read_text()
check(text.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-08)"), "SPDX header and date")
spec = importlib.util.spec_from_file_location("wgfixes", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
units = []
for c, *_ in mod.HUNKS:
    if c not in units:
        units.append(c)
commits = [c for u in units for c in u.split("+")]
check(len(units) == 185 and len(commits) == 189 and len(set(commits)) == 189 and set(units) == set(mod.TITLES),
      "189 upstream commits in 185 units (four pairs), each titled", (len(units), len(commits)))
check(all(c in mod.__doc__ for c in commits) and all(u in mod.__doc__ for u in units if "+" in u), "the docstring lists every commit and names the four pairs")
check(all(c in mod.__doc__ for c in ("79e718d7bf", "45f00f925f", "abbb05d476", "d0ae314156", "178f11f1c5", "154443024b", "bfdb48f4e1", "d04adb1f32", "1d2603e020")),
      "the docstring names the four iOS-copy fixes and the five left out")
spec1 = importlib.util.spec_from_file_location("wfixes", first)
mod1 = importlib.util.module_from_spec(spec1)
spec1.loader.exec_module(mod1)
check(not set(commits) & set(c for c, *_ in mod1.HUNKS), "no commit of the first batch again")
check(all(new != old and old not in new for _, _, old, new in mod.HUNKS), "every hunk is idempotent (its new text does not contain the old)")
files = sorted(set(p for _, p, *_ in mod.HUNKS))
EXTRAS = ("d3dx9_36", "d3dx10_43", "d3dx11_43", "d3dcompiler_43", "d3d10", "riched20", "gdiplus", "cabinet", "hnetcfg", "d2d1")
extras = [f for f in files if f.startswith("include/") or (f.startswith("dlls/") and (f.split("/")[1] in EXTRAS or f.split("/")[1].startswith("msvcp")))]

# --- the workflow
wf = (R / ".github/workflows/build-ipa.yml").read_text()
check("python3 tests/host/check-silverspot-wine-game-fixes.py\n" in wf, "the IPA build runs this check")
step = wf.find("run: python3 tools/patch-wine-upstream-game-fixes.py wine\n")
check(0 < wf.find("run: python3 tools/patch-wine-upstream-fixes.py wine\n") < step < wf.find("- name: Build ntdll-unix") < wf.find("- name: Build wineserver")
      < wf.find("- name: Build win32u-unix") < wf.find("- name: Build i386 farm (WoW64)"),
      "workflow: applied after the first batch and before ntdll-unix, the wineserver, win32u-unix and the i386 farm")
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
check(not [f for f in files if f not in extras and f not in farm_put], "workflow: every other file is put back after the i386 farm",
      [f for f in files if f not in extras and f not in farm_put])
check(extras and not [f for f in extras if f not in extras_put or f in farm_put],
      "workflow: the arm64ec extras' files (d3dx, d3dcompiler, d3d10, msvcp, riched20, gdiplus, cabinet, hnetcfg, d2d1, the header) are put back after the extra-DLL step only",
      [f for f in extras if f not in extras_put or f in farm_put])
check(wf.find("- name: Build i386 farm (WoW64)") < wf.find("- name: Put back the files patched for the i386 farm only")
      < wf.find("- name: Build extra Wine DLLs for arm64ec") < wf.find("- name: Put back the upstream fixes' files of the arm64ec extras (Silverspot)"),
      "workflow: farm, its put-back, the extra-DLL step, then the extras' put-back")
xs = wf[wf.find("- name: Put back the upstream fixes' files of the arm64ec extras (Silverspot)"):][:200]
check("if: always()" in xs, "the extras' put-back runs even when the extra-DLL step failed")
check(all(f in farm_put for f in files if f.startswith("dlls/winegstreamer/")), "winegstreamer's files are put back after the farm (the 64-bit winegstreamer.dll stays as it is)")
lines = (R / "tools/build-wine-extra-dlls.sh").read_text()
want = lines[lines.find('WANT="'):lines.find('"', lines.find('WANT="') + 6)]
check(all(m in want for m in ("d3dx10_43", "d3dx11_43", "d3dcompiler_46", "d3d10", "msvcp90", "riched20", "gdiplus", "cabinet", "hnetcfg", "d2d1"))
      and "d3dx9_$n" in lines, "the extra-DLL script builds those modules for arm64ec")

wine = R / "wine"
if not (wine / "dlls/ntdll/loader.c").is_file():
    print("skip the Wine part: the submodule is not checked out")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)

        def copy(name):
            dst = t / name / "wine"
            shutil.copytree(wine, dst, ignore=shutil.ignore_patterns(".git"), symlinks=True)
            for n in ("tools", "build", "tests"):
                (dst.parent / n).symlink_to(R / n)
            return dst.parent

        def run(sc, cwd):
            return subprocess.run([sys.executable, str(sc), "wine"], cwd=cwd, capture_output=True, text=True)

        a = copy("alone")
        p = run(script, a)
        check(p.returncode == 0 and "applied (324 hunks of 188 upstream fixes; 0 already in; 1 left out)" in p.stdout
              and p.stdout.count("::warning::") == 1 and "::warning::patch-wine-upstream-game-fixes: 60551e1d7b" in p.stdout,
              "alone on the pinned tree: all but 60551e1d7b, which needs the first batch's c5c79c0f6a (the workflow runs that first)", p.stdout + p.stderr)
        p2 = run(script, a)
        check(p2.returncode == 0 and "applied (0 hunks of 188 upstream fixes; 324 already in; 1 left out)" in p2.stdout,
              "alone, a second run changes nothing", p2.stdout + p2.stderr)
        check("FILE_SUPPORTS_OPEN_BY_FILE_ID" in (a / "wine/dlls/ntdll/unix/file.c").read_text()
              and "IPPROTO_IP, IPV6_MTU_DISCOVER" not in (a / "wine/dlls/ntdll/unix/socket.c").read_text()
              and "thread->inflight[i].server = thread->inflight[i].client = -1;\n                clear_error();\n" in (a / "wine/server/thread.c").read_text(),
              "the unix-side and server fixes are in the tree the iOS builds compile")

        f = copy("full")
        base = copy("base")
        q1 = run(first, f)
        q2 = run(script, f)
        check(q1.returncode == 0 and q2.returncode == 0 and "applied (326 hunks of 189 upstream fixes; 0 already in; 0 left out)" in q2.stdout
              and "::warning::" not in q2.stdout and "already applied" in run(script, f).stdout,
              "after the first batch, as in the workflow, every commit applies, and twice is a no-op", q1.stdout + q2.stdout + q2.stderr)
        run(first, base)
        # every later Wine patch of the workflow, in order, on the tree with and without this script: what applies without it applies with it
        later = [(m.group(1), m.group(2).strip())
                 for m in re.finditer(r"python3 (tools/patch-wine(?:server)?-[A-Za-z0-9_-]+\.py)([^|#&;\n]*\bwine\b[^|#&;\n]*)", wf[step:])
                 if m.group(1) not in ("tools/patch-wine-upstream-game-fixes.py", "tools/patch-wine-upstream-fixes.py")]
        bad, both = [], 0
        for sc, args in later:
            rb = subprocess.run(f"python3 {sc} {args}", shell=True, cwd=base, capture_output=True, text=True)
            r = subprocess.run(f"python3 {sc} {args}", shell=True, cwd=f, capture_output=True, text=True)
            if rb.returncode == 0:
                both += 1
                if r.returncode != 0:
                    bad.append((sc, (r.stdout + r.stderr)[-300:]))
        check(len(later) >= 12 and not bad, f"the workflow's later Wine patches ({both} of {len(later)} apply here without it) still apply with it", bad)

        m_ = copy("moved")
        run(first, m_)
        sock = m_ / "wine/dlls/ntdll/unix/socket.c"
        s = sock.read_text()
        check(s.count("IPPROTO_IP, IPV6_MTU_DISCOVER") == 1, "the moved-anchor case has its anchor")
        sock.write_text(s.replace("IPPROTO_IP, IPV6_MTU_DISCOVER", "IPPROTO_IP,  IPV6_MTU_DISCOVER"))
        p3 = run(script, m_)
        check(p3.returncode == 0 and "::warning::patch-wine-upstream-game-fixes: fc5dd34cc3" in p3.stdout and "(anchor moved); left out" in p3.stdout
              and "1 left out" in p3.stdout and "of 188 upstream fixes" in p3.stdout,
              "a moved anchor leaves that unit out with a warning; the other 188 commits go in", p3.stdout + p3.stderr)
        check("IPPROTO_IP,  IPV6_MTU_DISCOVER" in sock.read_text()
              and "FILE_SUPPORTS_OPEN_BY_FILE_ID" in (m_ / "wine/dlls/ntdll/unix/file.c").read_text(),
              "the left-out commit's file is unchanged there, the others are applied")

# --- BCD's iOS copies
dw = (R / "build/win32u-unix/defwnd_ios.c").read_text()
check("clip_rgn = NtGdiCreateRectRgn( 0, 0, 0, 0 );" in dw and "old_clip = NtGdiGetRandomRgn( hdc, clip_rgn, NTGDI_RGN_MIRROR_RTL | 1 );" in dw
      and "NtGdiIntersectClipRect( hdc, rect.left, rect.top, rect.right, rect.bottom );" in dw and "NtGdiDeleteObjectApp( clip_rgn );" in dw,
      "defwnd_ios.c: 79e718d7bf (WM_PRINT with PRF_CHILDREN clips each child)")
ws = (R / "build/win32u-unix/winstation_ios.c").read_text()
check("NtUserCreateDesktopEx( &attr, NULL, NULL, 0, MAXIMUM_ALLOWED, 0 );" in ws and "STANDARD_RIGHTS_REQUIRED | DESKTOP_ALL_ACCESS, 0 );" not in ws,
      "winstation_ios.c: abbb05d476 (the desktop handle asks for MAXIMUM_ALLOWED)")
wn = (R / "build/wineserver/window_ios.c").read_text()
check("if (!(desktop = get_thread_desktop( current, 0 ))) return NULL;" in wn and "get_thread_desktop( current, DESKTOP_CREATEWINDOW )" not in wn,
      "window_ios.c: d0ae314156 (creating a window does not check the desktop's access rights)")
sp = (R / "build/win32u-unix/sysparams_ios.c").read_text()
rel = sp[sp.find("static void release_display_manager_ctx( struct device_manager_ctx *ctx )"):]
rel = rel[:rel.find("\n}\n")]
check(0 < rel.find("if (ctx->gpu_count) cleanup_devices();") < rel.find("release_display_device_init_mutex( ctx->mutex );"),
      "sysparams_ios.c: 45f00f925f (cleanup_devices() before the display mutex is released)")

# --- docs
doc = (R / "docs/silverspot/wine-upstream.md").read_text()
check("tools/patch-wine-upstream-game-fixes.py" in doc and "189" in doc and "left out" in doc, "docs/silverspot/wine-upstream.md describes the second batch")
ch = (R / "CHANGES-Silverspot.md").read_text()
check("tools/patch-wine-upstream-game-fixes.py" in ch, "CHANGES-Silverspot.md has the entry")

sys.exit(0 if ok else 1)
