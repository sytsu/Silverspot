#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): checks the static block map (roadmap C4c, build/silverspot-aot/SilverspotStaticMap.cpp) on PE files this
# script builds: an x64 DLL (entry, exports but not forwarders or data, TLS callbacks, .pdata, the CFG table with its stride), an x86
# EXE (relocation targets kept only when they decode, jump tables and padding refused, calls followed), a game folder in Prepare's
# order, and damaged files read under the address and undefined-behaviour sanitizers.
import os
import pathlib
import random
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


# ---- wiring
check("tests/host/check-silverspot-static-map.py" in read(".github/workflows/build-ipa.yml"), "build-ipa.yml runs this check")
for rel in ("build/silverspot-aot/SilverspotStaticMap.h", "build/silverspot-aot/SilverspotStaticMap.cpp", "tools/silverspot-static-map.cpp"):
    text = read(rel)
    check(text.startswith("// SPDX-License-Identifier:") and "Silverspot (2026-12-06)" in text, f"{rel}: SPDX header and date")
check("windows.h" not in read("build/silverspot-aot/SilverspotStaticMap.cpp").lower(), "the map is plain C++ (no Windows headers)")

# ---- PE files
TEXT, RDATA, DATA = 0x60000020, 0x40000040, 0xC0000040


class Image:
    """Sections at RVA 0x1000 * (i + 1), 0x1000 bytes each, raw data at 0x400 + 0x1000 * i."""

    def __init__(self, is64, base, sections):
        self.is64, self.base, self.names = is64, base, sections
        self.data = [bytearray(0x1000) for _ in sections]
        self.dirs, self.entry = {}, 0

    def put(self, rva, b):
        i, off = rva // 0x1000 - 1, rva % 0x1000
        self.data[i][off:off + len(b)] = b

    def u32(self, rva, v):
        self.put(rva, struct.pack("<I", v & 0xFFFFFFFF))

    def u64(self, rva, v):
        self.put(rva, struct.pack("<Q", v))

    def ptr(self, rva, v):
        (self.u64 if self.is64 else self.u32)(rva, v)

    def build(self, extra=b""):
        n = len(self.names)
        h = bytearray(0x400)
        h[0:2] = b"MZ"
        struct.pack_into("<I", h, 60, 0x80)
        h[0x80:0x84] = b"PE\0\0"
        opt = 240 if self.is64 else 224
        struct.pack_into("<HHIIIHH", h, 0x84, 0x8664 if self.is64 else 0x14C, n, 0, 0, 0, opt, 0x22)
        o = 0x98
        struct.pack_into("<H", h, o, 0x20B if self.is64 else 0x10B)
        struct.pack_into("<I", h, o + 16, self.entry)
        if self.is64:
            struct.pack_into("<Q", h, o + 24, self.base)
        else:
            struct.pack_into("<I", h, o + 28, self.base)
        struct.pack_into("<II", h, o + 32, 0x1000, 0x200)
        struct.pack_into("<II", h, o + 56, 0x1000 * (n + 1), 0x400)
        nd = o + (108 if self.is64 else 92)
        struct.pack_into("<I", h, nd, 16)
        for k, (rva, size) in self.dirs.items():
            struct.pack_into("<II", h, nd + 4 + 8 * k, rva, size)
        for i, (name, flags) in enumerate(self.names):
            struct.pack_into("<8sIIIIIIHHI", h, o + opt + 40 * i, name, 0x1000, 0x1000 * (i + 1), 0x1000, 0x400 + 0x1000 * i, 0, 0, 0, 0, flags)
        return bytes(h) + b"".join(bytes(d) for d in self.data) + extra

    def imports(self, at, names):
        for i, nm in enumerate(names):
            self.u32(at + 20 * i + 12, at + 0x100 + 0x20 * i)
            self.put(at + 0x100 + 0x20 * i, nm.encode() + b"\0")
        self.dirs[1] = (at, 20 * (len(names) + 1))


def x64_dll(imports=("KERNEL32.dll", "B.DLL")):
    b = 0x180000000
    m = Image(True, b, [(b".text", TEXT), (b".rdata", RDATA), (b".pdata", RDATA), (b".data", DATA)])
    m.put(0x1000, b"\xcc" * 0x1000)
    m.entry = 0x1000
    # exports: a function, a data export (not code), a forwarder (inside the export directory), an empty slot
    m.u32(0x2000 + 20, 4)
    m.u32(0x2000 + 28, 0x2040)
    for i, v in enumerate((0x1010, 0x4000, 0x2080, 0)):
        m.u32(0x2040 + 4 * i, v)
    m.put(0x2080, b"b.Func\0")
    m.dirs[0] = (0x2000, 0xA0)
    m.imports(0x2200, imports)
    # TLS: two callbacks in .text, one pointing at data
    m.u64(0x2500 + 24, b + 0x2540)
    for i, v in enumerate((b + 0x1020, b + 0x1030, b + 0x4010, 0)):
        m.u64(0x2540 + 8 * i, v)
    m.dirs[9] = (0x2500, 40)
    # load config: the CFG table, 5-byte entries (GuardFlags stride 1), one entry outside code
    m.u32(0x2600, 0x100)
    m.u64(0x2600 + 0x80, b + 0x2700)
    m.u64(0x2600 + 0x88, 3)
    m.u32(0x2600 + 0x90, 0x10000500)
    for i, v in enumerate((0x1040, 0x1050, 0x2000)):
        m.u32(0x2700 + 5 * i, v)
    m.dirs[10] = (0x2600, 0x100)
    # .pdata: 3 functions, the first also exported
    for i, v in enumerate((0x1010, 0x1060, 0x1070)):
        m.put(0x3000 + 12 * i, struct.pack("<III", v, v + 8, 0x2800))
    m.dirs[3] = (0x3000, 36)
    return m


def rel32(at, target):
    return struct.pack("<i", target - (at + 4))


def x86_exe(imports=("a.dll", "B.dll")):
    b = 0x400000
    m = Image(False, b, [(b".text", TEXT), (b".rdata", RDATA), (b".reloc", RDATA)])
    m.entry = 0x1000
    code = {
        0x1000: b"\x55\x8b\xec" + b"\x68" + struct.pack("<I", b + 0x1100)   # push ebp; mov ebp, esp; push offset 0x1100 (relocated)
        + b"\xe8" + rel32(0x1009, 0x1200)                                     # call 0x1200
        + b"\x85\xc0\x74\x07"                                                 # test eax, eax; jz 0x1018
        + b"\xff\x24\x85" + struct.pack("<I", b + 0x1300)                     # jmp [eax*4 + table] (relocated displacement)
        + b"\xe8" + rel32(0x1019, 0x1500) + b"\xc3",                          # 0x1018: call 0x1500; ret
        0x1100: b"\x8b\xff\x55\x8b\xec\x5d\xc3",                              # reached only through a relocated pointer
        0x1200: b"\x33\xc0\xeb\x02\xcc\xcc\xe8" + rel32(0x1207, 0x1900) + b"\xc3",  # jmp over padding, call 0x1900
        0x1300: struct.pack("<II", b + 0x1310, b + 0x1320),                   # jump table inside .text
        0x1310: b"\xb8\x01\x00\x00\x00\xc3",
        0x1320: b"\xb8\x02\x00\x00\x00\xc3",
        0x1400: b"\x00\x00\x00\x00",                                          # zero data a pointer reaches
        0x1440: b"\x0f\x04\x00\x00",                                          # bytes that do not decode
        0x1500: b"\x56\xe8" + rel32(0x1502, 0x1600) + b"\xe8" + rel32(0x1507, 0x1800) + b"\x5e\xc3",
        0x1600: b"\xc3",
        0x1700: b"\xc3",
        0x1710: b"\xcc",                                                      # a CFG entry is kept as given
        0x1800: b"\x00\x00",                                                  # a call into zeros is not a start
        0x1900: b"\xc3",
        0x1A00: b"\x55\xc3",                                                  # nothing points here
    }
    for at, c in code.items():
        m.put(at, c)
    for i, v in enumerate((b + 0x1400, b + 0x1440, b + 0x2100, b + 0x1A00)):
        m.u32(0x2000 + 4 * i, v)
    # load config: the CFG table, 4-byte entries
    m.u32(0x2100, 0x60)
    m.u32(0x2100 + 0x50, b + 0x2200)
    m.u32(0x2100 + 0x54, 2)
    m.u32(0x2100 + 0x58, 0)
    m.u32(0x2200, 0x1700)
    m.u32(0x2204, 0x1710)
    m.dirs[10] = (0x2100, 0x60)
    m.imports(0x2300, imports)
    # relocations: HIGHLOW sites in .text and .rdata; the 0x200c entry is DIR64 (not a 32-bit target)
    blocks = b""
    for page, entries in ((0x1000, [(3, 0x004), (3, 0x014), (3, 0x300), (3, 0x304), (0, 0)]),
                          (0x2000, [(3, 0x000), (3, 0x004), (3, 0x008), (10, 0x00C)])):
        body = b"".join(struct.pack("<H", t << 12 | o) for t, o in entries)
        blocks += struct.pack("<II", page, 8 + len(body)) + body
    m.put(0x3000, blocks)
    m.dirs[5] = (0x3000, len(blocks))
    return m


def tiny(is64, imports=()):
    m = Image(is64, 0x10000000, [(b".text", TEXT)])
    m.entry = 0x1000
    m.put(0x1000, b"\xc3")
    return m


# ---- build the tool (sanitized when the compiler can)
cxx = shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")
check(cxx is not None, "a C++ compiler is available")
if not cxx:
    sys.exit(1)
with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    tool = t / "static-map"
    srcs = [str(R / "tools/silverspot-static-map.cpp"), str(R / "build/silverspot-aot/SilverspotStaticMap.cpp")]
    base = [cxx, "-std=c++17", "-O1", "-g", "-Wall", "-Wextra", "-Werror", f"-I{R / 'build/silverspot-aot'}", *srcs, "-o", str(tool)]
    san = subprocess.run(base[:2] + ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"] + base[2:], capture_output=True, text=True)
    sanitized = san.returncode == 0
    if not sanitized:
        print("     (no sanitizers here; built without them)")
        b = subprocess.run(base, capture_output=True, text=True)
        check(b.returncode == 0, "the tool builds with -Wall -Wextra -Werror", b.stderr[-2000:])
        if b.returncode:
            sys.exit(1)
    else:
        check(True, "the tool builds with -Wall -Wextra -Werror and the sanitizers")
    env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0", UBSAN_OPTIONS="print_stacktrace=1")

    def run(*args):
        p = subprocess.run([str(tool), *map(str, args)], capture_output=True, text=True, env=env, timeout=120)
        return p.returncode, p.stdout, p.stderr

    def starts(path):
        code, out, err = run("--file", path, "--list")
        lines = out.splitlines()
        return code, lines[0] if lines else "", {int(a, 16): int(s) for a, s in (l.split() for l in lines[1:])}, err

    # x64
    p = t / "a.dll"
    p.write_bytes(x64_dll().build())
    code, head, got, err = starts(p)
    want = {0x1000: 1, 0x1010: 2 | 8, 0x1020: 4, 0x1030: 4, 0x1040: 16, 0x1050: 16, 0x1060: 8, 0x1070: 8}
    check(code == 0 and got == want, "x64: entry, exports, TLS callbacks, CFG (5-byte stride) and .pdata, each start once", f"{head}\n{got}\n{err}")
    check(0x4000 not in got and 0x2080 not in got and 0x2000 not in got, "x64: data exports, forwarders and non-code CFG entries are not starts")
    check("imports=2" in head, "x64: imports read", head)

    # Silverspot (2026-12-10): code packed or encrypted on disk (Steam's DRM wrapper, UPX, protectors) has no starts.
    import random
    rng = random.Random(7)
    packed = x64_dll()
    packed.put(0x1000, bytes(rng.randrange(256) for _ in range(0x1000)))
    p = t / "packed.dll"
    p.write_bytes(packed.build())
    code, head, got, err = starts(p)
    check(code == 0 and " packed" in head and got == {} and "starts=0" in head, "x64: code that is packed on disk has no starts (left for the game's own run)", head + err)
    codeish = x64_dll()
    codeish.put(0x1000, bytes(rng.choice(b"\x48\x8b\x89\x00\xff\xe8\x0f\x44\x24\xc3\x90\x01\x83\x85\x74\x75\x4c\x8d\x05\xcc" + bytes(range(64))) for _ in range(0x1000)))
    p = t / "codeish.dll"
    p.write_bytes(codeish.build())
    code, head, got, err = starts(p)
    check(code == 0 and " packed" not in head and len(got) == 8, "x64: bytes spread like code (about 6 bits a byte) are not taken for packed", head + err)

    # x86
    p = t / "main.exe"
    p.write_bytes(x86_exe().build())
    code, head, got, err = starts(p)
    want = {0x1000: 1, 0x1100: 32, 0x1200: 64, 0x1310: 32, 0x1320: 32, 0x1500: 64, 0x1600: 64, 0x1700: 16, 0x1710: 16, 0x1900: 64}
    check(code == 0 and got == want, "x86: entry, relocated code pointers, jump-table targets, CFG, and call targets found by descent",
          f"{head}\n{ {hex(k): v for k, v in got.items()} }\n{err}")
    check(0x1300 not in got, "x86: a jump table inside .text (relocations on its first bytes) is not a start")
    check(0x1400 not in got and 0x1440 not in got and 0x1800 not in got, "x86: zeros and bytes that do not decode are not starts")
    check(0x2100 not in got, "x86: no 32-bit target outside executable sections")
    check(0x1A00 not in got, "x86: DIR64 entries are not read as 32-bit targets; unreferenced code is not invented")
    check(all(r < 0x2000 for r in got), "every start is in .text")

    # bounds: a huge export count, a huge .pdata size, MaxStarts
    m = x64_dll()
    m.u32(0x2000 + 20, 0x7FFFFFFF)
    m.dirs[3] = (0x3000, 0xFFFFFFF0)
    p = t / "huge.dll"
    p.write_bytes(m.build())
    code, head, got, err = starts(p)
    check(code == 0 and 0x1000 in got and not err, "counts past the file are bounded, not trusted", head + err)

    # not ours
    p = t / "arm64.dll"
    data = bytearray(x64_dll().build())
    struct.pack_into("<H", data, 0x84, 0xAA64)
    p.write_bytes(bytes(data))
    code, head, _, _ = starts(p)
    check(code == 1 and "not an x86 or x64 image" in head, "an ARM64 image is not read", head)
    m = x64_dll()
    m.u64(0x2600 + 0xC8, m.base + 0x2800)   # CHPEMetadataPointer: an ARM64EC image
    p = t / "arm64ec.dll"
    p.write_bytes(m.build())
    code, head, _, _ = starts(p)
    check(code == 1 and "ARM64EC" in head, "an ARM64EC image (CHPE metadata) is native code: no starts", head)
    p = t / "text.dll"
    p.write_bytes(b"hello")
    code, head, _, _ = starts(p)
    check(code == 1 and "not a PE file" in head, "a file that is not a PE is not read", head)

    # ---- a game folder in Prepare's order
    g = t / "game"
    (g / "sub").mkdir(parents=True)
    (g / "main.exe").write_bytes(x86_exe().build())
    (g / "a.dll").write_bytes(x64_dll(("KERNEL32.dll", "B.DLL")).build())
    (g / "b.dll").write_bytes(tiny(True).build(b"\0" * 0x3000))
    (g / "c.dll").write_bytes(tiny(True).build(b"\0" * 0x8000))
    (g / "launcher.exe").write_bytes(tiny(False).build())
    (g / "sub" / "d.dll").write_bytes(tiny(True).build())
    (g / "junk.dll").write_bytes(b"MZ not really")
    (g / "notes.txt").write_bytes(b"MZ")
    code, out, err = run(g)
    mods = [l.split()[1] for l in out.splitlines() if l.startswith("module ")]
    check(code == 0 and out.startswith("# silverspot-static-map v1\n"), "folder: the map starts with its version line", out[:200] + err)
    check(mods == ["main.exe", "b.dll", "a.dll", "c.dll", "launcher.exe", "sub/d.dll"],
          "folder: the main EXE (largest), then the DLLs imported most, larger first, then by path; non-PE files left out", f"{mods}\n{err}")
    line = next((l for l in out.splitlines() if l.startswith("module main.exe ")), "")
    check(line == "module main.exe 32 16384 10", "folder: a module line names path, bitness, image size and count", line)
    rvas = out.splitlines()[out.splitlines().index(line) + 1].split() if line else []
    check(rvas[:3] == ["1000", "1100", "1200"], "folder: starts as hex RVAs, sorted", str(rvas))
    code, out, err = run(g, "launcher.exe")
    mods = [l.split()[1] for l in out.splitlines() if l.startswith("module ")]
    check(mods[:1] == ["launcher.exe"], "folder: a named main EXE goes first", str(mods))

    # ---- damaged files: truncated and byte-flipped copies, all read in one folder scan
    f = t / "fuzz"
    f.mkdir()
    rnd = random.Random(0x5155)
    n = 0
    for src in (x86_exe().build(), x64_dll().build()):
        for cut in (0, 1, 2, 63, 64, 0x80, 0x84, 0x98, 0x188, 0x200, 0x3FF, 0x400, 0x1003, 0x2000, 0x2104, 0x3004, len(src) - 1):
            (f / f"cut{n}.dll").write_bytes(src[:cut])
            n += 1
        for _ in range(400):
            d = bytearray(src)
            for _ in range(rnd.randint(1, 8)):
                at = rnd.randrange(0x400) if rnd.random() < 0.6 else rnd.randrange(len(d))
                d[at] = rnd.randrange(256)
            (f / f"flip{n}.dll").write_bytes(bytes(d))
            n += 1
    code, out, err = run(f)
    bad = [l for l in err.splitlines() if "runtime error" in l or "AddressSanitizer" in l or "Sanitizer" in l]
    check(code == 0 and not bad, f"{n} damaged files read without a crash" + (" (sanitized)" if sanitized else ""), "\n".join(bad[:5]) or err[-1500:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
