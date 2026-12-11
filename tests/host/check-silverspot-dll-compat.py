#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): checks the ARM64EC middleware swap (roadmap N2): build/wineserver/dll_compat.c compiled on the host and run
# on synthetic PE files (a game's x64 copy against an ARM64EC build: names, versions, exports, ordinals, the session switch), its
# hooks in the wineserver, and build/arm64ec-middleware/build.sh. With MW_BUILT=1 (after the build script ran), the built DLLs too.
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f"\n     {detail}"))
    failures += 0 if cond else 1


def read(rel):
    return (R / rel).read_text(errors="replace")


def pe(*, dll_name, exports, version=None, hybrid=False, ordinal_only=False, machine=0x8664, dll=True):
    """A PE32+ image as a file: one section at RVA 0x1000 (file 0x200) with the export directory, a VS_FIXEDFILEINFO and a load config."""
    names = sorted(exports)
    nfuncs = len(names) + (1 if ordinal_only else 0)
    rva0, sec = 0x1000, bytearray(0x3000)
    ed, fn, nm, od, strs = 0, 40, 40 + 4 * nfuncs, 40 + 4 * nfuncs + 4 * len(names), 0x800
    cur = strs
    name_rvas = []
    for n in names:
        sec[cur:cur + len(n) + 1] = n.encode() + b"\0"
        name_rvas.append(rva0 + cur)
        cur += len(n) + 1
    dll_rva = rva0 + cur
    sec[cur:cur + len(dll_name) + 1] = dll_name.encode() + b"\0"
    struct.pack_into("<IIHHIIIIIII", sec, ed, 0, 0, 0, 0, dll_rva, 1, nfuncs, len(names), rva0 + fn, rva0 + nm, rva0 + od)
    for i in range(nfuncs):
        struct.pack_into("<I", sec, fn + 4 * i, rva0 + 0x2000)
    for i, r in enumerate(name_rvas):
        struct.pack_into("<I", sec, nm + 4 * i, r)
        struct.pack_into("<H", sec, od + 2 * i, i)
    rsrc, lc = 0x1800, 0x1c00
    if version:
        a, b, c, d = version
        struct.pack_into("<IIII", sec, rsrc + 0x40, 0xFEEF04BD, 0x10000, (a << 16) | b, (c << 16) | d)
    struct.pack_into("<I", sec, lc, 0x140)
    if hybrid:
        struct.pack_into("<Q", sec, lc + 0xc8, 0x180002000)
    head = bytearray(0x200)
    head[0:2] = b"MZ"
    struct.pack_into("<I", head, 60, 0x80)
    head[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", head, 0x84, machine, 1, 0, 0, 0, 240, 0x2022 if dll else 0x22)
    opt = 0x98
    struct.pack_into("<H", head, opt, 0x20b)
    struct.pack_into("<I", head, opt + 108, 16)
    dirs = {0: (rva0, 40), 2: (rva0 + rsrc, 0x400) if version else (0, 0), 10: (rva0 + lc, 0x140)}
    for i, (r, s) in dirs.items():
        struct.pack_into("<II", head, opt + 112 + i * 8, r, s)
    sh = opt + 240
    head[sh:sh + 8] = b".data\0\0\0"
    struct.pack_into("<IIII", head, sh + 8, len(sec), rva0, len(sec), 0x200)
    return bytes(head + sec)


# ---- wiring
mapping = read("build/wineserver/mapping_ios.c")
i = mapping.find("int compat_fd = madeira_luajit_compat_fd( unix_fd, st.st_size );")
j = mapping.find("if (compat_fd == -1) compat_fd = madeira_dll_compat_fd( unix_fd, st.st_size );")
check(0 <= i < j < mapping.find("err = get_image_params( mapping, st.st_size, unix_fd );"),
      "mapping_ios.c asks dll_compat.c after luajit_compat.c, before the image is read")
wsb = read("build/wineserver/build.sh")
check('"dll_compat:$BUILD_DIR/dll_compat.c:dll_compat.o"' in wsb and '"dll_compat.o:dll_compat.o"' in wsb, "the wineserver build compiles and links it")
script = read("build/arm64ec-middleware/build.sh")
check(all(t in script for t in ("SDL2_TAG=release-2.30.9", "OPENAL_TAG=1.24.1", "FAUDIO_TAG=24.11", "ZLIB_TAG=v1.3.1")), "the libraries are pinned")
# Silverspot (2026-12-11): FAudio 24.11 asks for CMake 2.8.12, which CMake 4 refuses; without the DLLs' build nothing here ships.
_cm = script[script.index("cmake_build() {"):script.index("\n}\n", script.index("cmake_build() {"))]
check("-DCMAKE_POLICY_VERSION_MINIMUM=3.5" in _cm and _cm.index("-DCMAKE_POLICY_VERSION_MINIMUM=3.5") < _cm.index('"$@"'),
      "every CMake configure passes CMAKE_POLICY_VERSION_MINIMUM=3.5 (FAudio 24.11 on CMake 4)")
check("is not an ARM64EC image" in script and "which nothing provides" in script, "the build refuses a DLL that is not ARM64EC or imports a stranger")
check(all(f in script for f in ("SDL2-Zlib.txt", "OpenAL-Soft-LGPL-2.1.txt", "FAudio-Zlib.txt", "zlib-Zlib.txt")), "each library's licence ships")
wf = read(".github/workflows/build-ipa.yml")
check("bash build/arm64ec-middleware/build.sh" in wf and "tests/host/check-silverspot-dll-compat.py" in wf, "build-ipa.yml builds them and runs this check")
check('"env.MADEIRA_DLL_COMPAT"' in read("build/tools/gen-config-catalog.py"), "the switch is in the settings catalog")
check((R / "docs/silverspot/middleware.md").is_file() and "not tried on a device" in read("docs/silverspot/middleware.md").lower(),
      "docs/silverspot/middleware.md says what is untried")
check("roadmap N2" in read("CHANGES-Silverspot.md"), "CHANGES-Silverspot.md has the entry")

# ---- dll_compat.c on the host
cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
if not cc:
    print("SKIP the host run: no C compiler")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        harness = t / "h.c"
        harness.write_text(r'''
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
int madeira_dll_compat_fd( int unix_fd, off_t file_size );
int main( int argc, char **argv )
{
    int i;
    for (i = 1; i < argc; i++)
    {
        struct stat st;
        int fd = open( argv[i], O_RDONLY ), ret;
        fstat( fd, &st );
        ret = madeira_dll_compat_fd( fd, st.st_size );
        if (ret == -1) printf( "%s: kept\n", argv[i] );
        else
        {
            char head[2];
            printf( "%s: mapped%s\n", argv[i], pread( ret, head, 2, 0 ) == 2 && head[0] == 'M' ? " MZ" : "" );
            close( ret );
        }
        close( fd );
    }
    return 0;
}
''')
        exe = t / "h"
        r = subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Wno-unused-parameter", "-o", str(exe), str(harness),
                            str(R / "build/wineserver/dll_compat.c")], capture_output=True, text=True)
        check(r.returncode == 0 and not r.stderr.strip(), "dll_compat.c compiles on the host without warnings", r.stderr)
        if r.returncode == 0:
            bundle = t / "bundle"
            ec = bundle / "compat/arm64ec"
            ec.mkdir(parents=True)
            full = ["SDL_Init", "SDL_Quit", "SDL_CreateWindow", "SDL_GetError", "SDL_NewIn2_30"]
            (ec / "SDL2.dll").write_bytes(pe(dll_name="SDL2.dll", exports=full, version=(2, 30, 9, 0), hybrid=True))
            (ec / "zlib1.dll").write_bytes(pe(dll_name="zlib1.dll", exports=["inflate"], version=(1, 3, 1, 0), hybrid=False))  # not ARM64EC
            (ec / "manifest.txt").write_text("# test\nSDL2.dll SDL2.dll 2.30.9\nzlib1.dll zlib1.dll 1.3.1\nbad ../escape.dll 1.0\n")
            g = t / "game"
            g.mkdir()
            files = {
                "ok": pe(dll_name="SDL2.dll", exports=full[:4], version=(2, 0, 22, 0)),
                "lowercase": pe(dll_name="sdl2.DLL", exports=full[:2], version=(2, 26, 0, 0)),
                "same": pe(dll_name="SDL2.dll", exports=full, version=(2, 30, 9, 0)),
                "newer": pe(dll_name="SDL2.dll", exports=full[:4], version=(2, 32, 0, 0)),
                "major": pe(dll_name="SDL2.dll", exports=full[:4], version=(3, 1, 0, 0)),
                "noversion": pe(dll_name="SDL2.dll", exports=full[:4]),
                "missing": pe(dll_name="SDL2.dll", exports=full[:4] + ["SDL_OnlyInAFork"], version=(2, 0, 22, 0)),
                "ordinal": pe(dll_name="SDL2.dll", exports=full[:4], version=(2, 0, 22, 0), ordinal_only=True),
                "hybrid": pe(dll_name="SDL2.dll", exports=full[:4], version=(2, 0, 22, 0), hybrid=True),
                "arm64": pe(dll_name="SDL2.dll", exports=full[:4], version=(2, 0, 22, 0), machine=0xAA64),
                "exe": pe(dll_name="SDL2.dll", exports=full[:4], version=(2, 0, 22, 0), dll=False),
                "other": pe(dll_name="d3d11.dll", exports=["D3D11CreateDevice"], version=(10, 0, 0, 0)),
                "zlib": pe(dll_name="zlib1.dll", exports=["inflate"], version=(1, 2, 11, 0)),
            }
            for k, v in files.items():
                (g / f"{k}.dll").write_bytes(v)

            def run(env_value, *names):
                env = dict(os.environ, WINEDLLPATH=str(bundle))
                env.pop("MADEIRA_DLL_COMPAT", None)
                if env_value is not None:
                    env["MADEIRA_DLL_COMPAT"] = env_value
                r = subprocess.run([str(exe)] + [str(g / f"{n}.dll") for n in names], capture_output=True, text=True, env=env, timeout=30)
                out = {pathlib.Path(l.split(":")[0]).stem: l.split(": ", 1)[1] for l in r.stdout.splitlines() if ": " in l}
                return out, r.stderr

            out, err = run(None, "ok")
            check(out.get("ok") == "kept" and not err, "without MADEIRA_DLL_COMPAT nothing is mapped, and nothing logged", err)
            out, err = run("0", "ok")
            check(out.get("ok") == "kept", "MADEIRA_DLL_COMPAT=0 is off")
            out, err = run("1", *files)
            check(out.get("ok") == "mapped MZ", "an older SDL2 2.x whose exports the build covers is mapped from the build", err)
            check("[dll-compat] SDL2.dll 2.0.22.0 mapped as ARM64EC SDL2.dll 2.30.9.0 (4 exports covered)" in err, "and logged", err)
            check(out.get("lowercase") == "mapped MZ" and out.get("same") == "mapped MZ", "names match in any case; the same version is mapped")
            for k in ("newer", "major", "noversion", "missing", "ordinal", "hybrid", "arm64", "exe", "other", "zlib"):
                check(out.get(k) == "kept", f"kept: {k}")
            out, err = run("1", "newer")
            check("is version 2.32.0.0; the build here is 2.30.9.0" in err, "a newer copy than the build is left, with why", err)
            out, err = run("1", "missing")
            check("lacks its export SDL_OnlyInAFork" in err, "a copy exporting something the build lacks is left, with what", err)
            out, err = run("1", "zlib")
            check("is not an ARM64EC DLL with exports" in err, "a build that is not ARM64EC is never mapped", err)
            out, err = run("zlib1.dll,SDL2.DLL", "ok")
            check(out.get("ok") == "mapped MZ", "a comma list of names allows those")
            out, err = run("zlib1.dll", "ok")
            check(out.get("ok") == "kept" and not err, "a list without SDL2 leaves it, silently")
            out, err = run("1", "ok", "ok", "ok")
            check(err.count("[dll-compat]") == 1, "one log line per library, however often it is mapped", err)
            (ec / "manifest.txt").unlink()
            out, err = run("1", "ok")
            check(out.get("ok") == "kept" and "no " in err, "no manifest: nothing mapped, said once", err)

# ---- the built libraries (MW_BUILT=1, after build/arm64ec-middleware/build.sh)
built = R / "app/Madeira/compat/arm64ec"
if os.environ.get("MW_BUILT") == "1":
    man = (built / "manifest.txt").read_text() if (built / "manifest.txt").is_file() else ""
    for name in ("SDL2.dll", "OpenAL32.dll", "FAudio.dll", "zlib1.dll"):
        f = built / name
        ok = f.is_file()
        if ok:
            b = f.read_bytes()
            off = struct.unpack_from("<I", b, 60)[0]
            ok = struct.unpack_from("<H", b, off + 4)[0] == 0x8664
        check(ok and f" {name} " in man, f"built: {name} is an x64-headed (ARM64EC) DLL in the manifest")
else:
    print("SKIP the built libraries: MW_BUILT=1 after build/arm64ec-middleware/build.sh checks them")

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
