#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): seventeen upstream Wine bug fixes (b68ea3b878, xaudio2, added 2026-12-09) into the pinned Wine tree (tools/patch-wine-upstream-fixes.py) and three into
# BCD's iOS copies of Wine files, no switch. The workflow applies the script before the unix sides are compiled and puts every file it
# touches back after the i386 farm (d3dx9's and xaudio2's after the extra-DLL step, which builds the arm64ec d3dx9 and xaudio2 DLLs); it applies to the pinned
# tree, twice is a no-op, a moved anchor is refused by commit and nothing is written; the workflow's other Wine patches that touch
# the same files still apply after it. The iOS copies carry the three fixes, and mmap_is_in_reserved_area, compiled here from build/ntdll-unix/virtual_ios.c, answers a range that starts before a reserved
# area and ends inside it as partly reserved (-1) instead of not reserved (0).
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


script = R / "tools/patch-wine-upstream-fixes.py"
check(script.read_text().startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-08)"), "SPDX header and date")
spec = importlib.util.spec_from_file_location("wfixes", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
commits = sorted(set(c for c, *_ in mod.HUNKS))
check(len(commits) == 17 and set(commits) == set(mod.TITLES), "seventeen upstream commits, each titled", commits)
check(all(c in mod.__doc__ for c in commits + ["a5d6a7b0bf", "93939c0659", "2c6bc069d4"]), "the docstring lists every commit, the iOS-copy ones too")
check(all(new != old and old not in new for _, _, old, new in mod.HUNKS), "every hunk is idempotent (its new text does not contain the old)")
files = sorted(set(p for _, p, *_ in mod.HUNKS))

wf = (R / ".github/workflows/build-ipa.yml").read_text()
check("python3 tests/host/check-silverspot-wine-fixes.py\n" in wf, "the IPA build runs this check")
step = wf.find("run: python3 tools/patch-wine-upstream-fixes.py wine\n")
check(0 < wf.find("python3 tools/patch-wine-vulkan-wow64.py") < step < wf.find("- name: Build ntdll-unix") < wf.find("- name: Build wineserver")
      < wf.find("- name: Build win32u-unix") < wf.find("- name: Build i386 farm (WoW64)"),
      "workflow: applied before ntdll-unix, the wineserver, win32u-unix and the i386 farm")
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
d3dx9 = [f for f in files if f.startswith(("dlls/d3dx9_36/", "dlls/xaudio2_7/"))]   # the extras build both for arm64ec
check(not [f for f in files if f not in d3dx9 and f not in farm_put], "workflow: every file it touches but d3dx9's and xaudio2's is put back after the i386 farm",
      [f for f in files if f not in d3dx9 and f not in farm_put])
check(d3dx9 and all(f in extras_put and f not in farm_put for f in d3dx9)
      and wf.find("- name: Build i386 farm (WoW64)") < wf.find("- name: Build extra Wine DLLs for arm64ec")
      < wf.find("- name: Put back the upstream fixes' files of the arm64ec extras (Silverspot)"),
      "workflow: d3dx9's and xaudio2's files are put back after the extra-DLL step (the arm64ec d3dx9_24 to _42 and xaudio2_0 to _9 get the fixes)")

wine = R / "wine"
if not (wine / "dlls/ntdll/loader.c").is_file():
    print("skip the Wine part: the submodule is not checked out")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        tree = t / "wine"
        for f in files:
            (tree / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(wine / f, tree / f)
        snap = {f: (tree / f).read_text() for f in files}
        p = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p.returncode == 0 and "applied (30 hunks of 17 upstream fixes; 0 already in)" in p.stdout, "applies to the pinned Wine", p.stdout + p.stderr)
        once = {f: (tree / f).read_text() for f in files}
        p2 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p2.returncode == 0 and "already applied" in p2.stdout and all((tree / f).read_text() == once[f] for f in files), "twice is a no-op")
        check("if (!NtProtectVirtualMemory( NtCurrentProcess(), &addr, &size, PAGE_READWRITE, &old_prot ))" in once["dlls/ntdll/loader.c"],
              "loader: a read-only security cookie is set through NtProtectVirtualMemory")
        check('"pushl %ebx\\n\\t"' in once["dlls/msvcrt/except_i386.c"], "msvcrt: the i386 exception filter call keeps EBX, ESI, EDI")
        check("sock->pending_events &= ~AFD_POLL_CONNECT_ERR;" in once["server/sock.c"], "server: an earlier connect failure is cleared")
        check("DirectSoundDevice_AddRef" not in once["dlls/dsound/dsound.c"], "dsound: no shared device per endpoint")
        # a moved anchor: one hunk's anchor changed, nothing is written
        for f in files:
            (tree / f).write_text(snap[f])
        k = tree / "server/sock.c"
        old = next(o for c, f, o, _ in mod.HUNKS if c == "864ca426a3")
        moved = snap["server/sock.c"].replace(old, old.replace("htonl( INADDR_LOOPBACK );", "htonl(INADDR_LOOPBACK);"), 1)
        check(moved != snap["server/sock.c"], "the moved-anchor test edits server/sock.c")
        k.write_text(moved)
        p3 = subprocess.run([sys.executable, str(script), str(tree)], capture_output=True, text=True)
        check(p3.returncode != 0 and "864ca426a3" in p3.stderr and "anchor moved" in p3.stderr and k.read_text() == moved
              and all((tree / f).read_text() == snap[f] for f in files if f != "server/sock.c"), "a moved anchor is refused by commit and nothing is written", p3.stdout + p3.stderr)

        # the workflow's other Wine patches that touch the same files still apply after it, in the workflow's order
        full = t / "full"
        shutil.copytree(wine, full / "wine", ignore=shutil.ignore_patterns(".git"), symlinks=True)
        for n in ("tools", "build", "tests"):
            (full / n).symlink_to(R / n)
        p4 = subprocess.run([sys.executable, str(script), "wine"], cwd=full, capture_output=True, text=True)
        check(p4.returncode == 0, "applies to a full copy", p4.stdout + p4.stderr)
        later = []
        for m in re.finditer(r"python3 (tools/patch-wine-[A-Za-z0-9_-]+\.py)([^|#&;\n]*)", wf[step:]):
            src = (R / m.group(1)).read_text()
            if any(f in src for f in files) and m.group(1) != "tools/patch-wine-upstream-fixes.py":
                later.append((m.group(1), m.group(2).strip()))
        bad = []
        for sc, args in later:
            r = subprocess.run(f"python3 {sc} {args}", shell=True, cwd=full, capture_output=True, text=True)
            if r.returncode != 0:
                bad.append((sc, (r.stdout + r.stderr)[-300:]))
        check(later and not bad, f"the {len(later)} later Wine patches on the same files still apply", bad)

# --- BCD's iOS copies
v = (R / "build/ntdll-unix/virtual_ios.c").read_text()
a = v.find("static int mmap_is_in_reserved_area( void *addr, SIZE_T size )")
fn = v[a:v.find("\n}\n", a) + 3]
check("if ((char *)area->base > (char *)addr + size) break;" in fn and "if (area->base > addr) return -1;" in fn, "virtual_ios.c: a5d6a7b0bf")
fd = (R / "build/wineserver/fd_ios.c").read_text()
u = fd[fd.find("void unlock_fd( struct fd *fd, file_pos_t start, file_pos_t count )"):]
check("set_error( STATUS_RANGE_NOT_LOCKED );\n}" in u[:u.find("\n}\n") + 3], "fd_ios.c: 93939c0659 (an unlocked range is STATUS_RANGE_NOT_LOCKED)")
sp = (R / "build/win32u-unix/sysparams_ios.c").read_text()
check(sp.count("wcsicmp( value_str, guid_devclass_displayW )") == 2 and "wcsicmp( (WCHAR *)value->Data, classW )" in sp
      and "!strcasecmp( gpu->path, path )" in sp and "!strcasecmp( monitor->path, path )" in sp and "!wcsicmp( name, wine_service_station_name )" in sp
      and "strcasecmp( name + name_len + 1, guid_display_device_arrivalA )" in sp and "strcasecmp( name + 4, gpu->path )" in sp,
      "sysparams_ios.c: 2c6bc069d4 (the eight registry-path compares ignore case)")

cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
listh = R / "wine/include/wine/list.h"
if not cc or not listh.is_file():
    print("skip the harness: no C compiler or no wine/include/wine/list.h")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "h.c").write_text(f"""#include <stdio.h>
#include <stddef.h>
#include "{listh}"
typedef size_t SIZE_T;
struct reserved_area {{ struct list entry; void *base; size_t size; }};
static struct list reserved_areas = LIST_INIT(reserved_areas);
{fn}
int main(void) {{
    static char mem[0x10000];
    struct reserved_area a = {{ .base = mem + 0x4000, .size = 0x4000 }};
    list_add_tail( &reserved_areas, &a.entry );
    printf("%d %d %d %d %d\\n",
        mmap_is_in_reserved_area( mem + 0x5000, 0x1000 ),   /* inside: 1 */
        mmap_is_in_reserved_area( mem + 0x3000, 0x2000 ),   /* starts before, ends inside: -1 (was 0) */
        mmap_is_in_reserved_area( mem + 0x7000, 0x2000 ),   /* starts inside, ends after: -1 */
        mmap_is_in_reserved_area( mem + 0x1000, 0x1000 ),   /* below, apart: 0 */
        mmap_is_in_reserved_area( mem + 0x9000, 0x1000 ));  /* above, apart: 0 */
    return 0;
}}
""")
        b = subprocess.run([cc, "-o", str(t / "h"), str(t / "h.c")], capture_output=True, text=True)
        check(b.returncode == 0, "the harness compiles", b.stderr[-800:])
        if b.returncode == 0:
            out = subprocess.run([str(t / "h")], capture_output=True, text=True).stdout.split()
            check(out == ["1", "-1", "-1", "0", "0"], "mmap_is_in_reserved_area: inside 1, straddling either edge -1, apart 0", out)

doc = (R / "docs/silverspot/wine-upstream.md")
check(doc.is_file() and "patch-wine-upstream-fixes.py" in doc.read_text(), "docs/silverspot/wine-upstream.md describes it")
check("tools/patch-wine-upstream-fixes.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has an entry")
sys.exit(0 if ok else 1)
