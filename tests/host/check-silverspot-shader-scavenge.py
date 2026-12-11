#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-07): the shader scavenger (roadmap S7; docs/silverspot/shader-scavenger.md).
"""Checks, no device:
  1. The scan core (build/silverspot-shaders/SilverspotShaderScan.h) under ASan and UBSan: tests/host/shaders/scan_test.c
     (containers, checksum, program info, SHA-1, variants, LZ4, windows, the hash set, file kinds), its DXBC checksum against
     check-dx-tests.py's own Python port on lengths around every block edge, and its pixel variant digests against hashlib
     over DXMT's field order (d3d11_shader.cpp's CreateVariantShader).
  2. The glue end to end: winemetal_unix.c staged as a stub holding the patch's anchors, patched by
     tools/patch-winemetal-shader-scavenge.py (twice: the second run changes nothing), compiled on this host with stand-ins for
     Apple's APIs (tests/host/shaders/glue_shim.h) and airconv (glue_main.c), and run on a game folder made here: loose files,
     a Unity serialized file (shader blobs as LZ4 chunks, the 5.5 and the 2019.3 list forms), a UnityFS bundle (LZ4 block
     info; LZ4, stored and LZMA blocks; data padded to 16 bytes), an Unreal ShaderArchive (stored, LZ4, zlib and an
     unopenable program) and a video file that is left alone. The databases (two program names) must then hold exactly the
     keys DXMT looks up (SHA-1 of the bytecode, variant digest; computed here independently) in DXMT's table
     (cache_<kDXMTShaderCacheVersion>, cache.c's columns), each made with the function name and compile arguments
     CreateVariantShader uses. A second run with the same state file looks at nothing again; a run with a new state file
     converts nothing (all in the cache); a third database added later gets copies, not conversions.
  3. On a copy of the real winemetal_unix.c: the patch applies once, says so the second time, and refuses a moved anchor by
     name. With Xcode (macOS CI): the patched file compiles for iOS arm64 and no warning names the new code.
     check-dxmt-patch-chain.py runs it in the workflow's order with every other patch.
  4. The app: the switch, the Prepare stage, the bridging header, the Xcode project, the catalog, the workflow.
"""
import hashlib
import lzma
import os
import random
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

R = Path(__file__).resolve().parents[2]
failures = []


def check(what, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not detail else "\n     " + detail))
    if not ok:
        failures.append(what)


def compiler():
    for cc in ("cc", "gcc", "clang"):
        if shutil.which(cc):
            return cc
    return None


_lzma = []


def lzma_flags(tmp):
    """Compiler flags for liblzma (the test's Unity LZMA codec), or -DSSX_TEST_NO_LZMA when there is none: macOS's SDK has no
    lzma.h; Homebrew's xz has."""
    if _lzma:
        return _lzma[0]
    cc = compiler()
    probe = tmp / "lzma_probe.c"
    probe.write_text("#include <lzma.h>\nint main(void) { return lzma_version_number() == 0; }\n")
    candidates = [[]] + [["-I" + p + "/include", "-L" + p + "/lib"] for p in ("/opt/homebrew", "/usr/local", "/opt/homebrew/opt/xz", "/usr/local/opt/xz")]
    for extra in candidates:
        if run([cc] + extra + [str(probe), "-o", str(tmp / "lzma_probe"), "-llzma"]).returncode == 0:
            _lzma.append(extra + ["-llzma"])
            return _lzma[0]
    print("note no liblzma here: the LZMA cases are left out (Unity's LZMA blocks become LZ4 blocks in the fixture)")
    _lzma.append(["-DSSX_TEST_NO_LZMA"])
    return _lzma[0]


def have_lzma():
    return bool(_lzma) and "-DSSX_TEST_NO_LZMA" not in _lzma[0]


# check-dx-tests.py's checksum (it runs its checks when imported, so only that part of it is taken).
_dx = (R / "tests/host/check-dx-tests.py").read_text()
_ns = {"struct": struct}
exec(_dx[_dx.index("K = [int(abs("):_dx.index("def parse_dxbc(")], _ns)
dxbc_checksum = _ns["dxbc_checksum"]

VS = (R / "tests/dxmt/out-x64/cube/vs.dxbc").read_bytes()
PS = (R / "tests/dxmt/out-x64/cube/ps.dxbc").read_bytes()
CACHE_VERSION = int(re.search(r"kDXMTShaderCacheVersion = (\d+);", (R / "dxmt/src/dxmt/dxmt_shader_cache.hpp").read_text()).group(1))


# ------------------------------------------------------------------ fixtures

def dxbc(chunks):
    """A container of (fourcc, data) chunks with its checksum."""
    head = 32 + 4 * len(chunks)
    offs, body = [], b""
    for cc, data in chunks:
        offs.append(head + len(body))
        body += cc + struct.pack("<I", len(data)) + data
    total = head + len(body)
    rest = struct.pack("<II", 1, total) + struct.pack("<I", len(chunks)) + b"".join(struct.pack("<I", o) for o in offs) + body
    return b"DXBC" + dxbc_checksum(rest) + rest


def signature(elems):
    """ISGN/OSGN: (name, system value, register) each, 24 bytes, names after."""
    names, table = b"", b""
    base = 8 + 24 * len(elems)
    for name, sv, reg in elems:
        table += struct.pack("<IIIIIBBH", base + len(names), 0, sv, 3, reg, 15, 0, 0)
        names += name + b"\0"
    while len(names) % 4:
        names += b"\xab"
    return struct.pack("<II", len(elems), 8) + table + names


def program(kind, salt, inputs=(), outputs=()):
    """A shader-model-5 program of the kind (0 PS, 1 VS, 2 GS, 5 CS): a version token, its length and ret, salted so each
    is its own."""
    code = struct.pack("<III", kind << 16 | 5 << 4, 4, 0x0100003E) + struct.pack("<I", salt)
    return dxbc([(b"ISGN", signature(inputs)), (b"OSGN", signature(outputs)), (b"SHEX", code)])


CS1, CS2 = program(5, 1), program(5, 2)
VS0A = program(1, 3, inputs=[(b"SV_VertexID", 6, 0)], outputs=[(b"SV_Position", 1, 0)])
VS0B = program(1, 4, outputs=[(b"SV_Position", 1, 0)])
VS0C = program(1, 5, inputs=[(b"SV_InstanceID", 8, 0)], outputs=[(b"SV_Position", 1, 0)])
VSIN = program(1, 6, inputs=[(b"POSITION", 0, 0)], outputs=[(b"SV_Position", 1, 0)])
GS = program(2, 7)
PS2 = program(0, 8, outputs=[(b"SV_Target", 0, 0), (b"SV_TARGET", 0, 1)])
PS3 = program(0, 9, outputs=[(b"SV_Target", 0, 2)])
PS4 = program(0, 10, outputs=[(b"SV_Depth", 0, 0xFFFFFFFF)])
CS3 = program(5, 11)


def lz4(data):
    """An LZ4 block (greedy, 4-byte hash) whose last 5 bytes are literals, as the format asks."""
    out, table, i, anchor, n = bytearray(), {}, 0, 0, len(data)

    def emit(lit, off=None, mlen=0):
        token = (min(len(lit), 15) << 4) | (min(mlen - 4, 15) if off else 0)
        out.append(token)
        if len(lit) >= 15:
            k = len(lit) - 15
            while k >= 255:
                out.append(255)
                k -= 255
            out.append(k)
        out.extend(lit)
        if off:
            out.extend(struct.pack("<H", off))
            if mlen - 4 >= 15:
                k = mlen - 4 - 15
                while k >= 255:
                    out.append(255)
                    k -= 255
                out.append(k)

    while i + 12 <= n:
        key = data[i:i + 4]
        cand = table.get(key)
        table[key] = i
        if cand is not None and i - cand <= 65535:
            m = 4
            while i + m < n - 5 and data[cand + m] == data[i + m]:
                m += 1
            emit(data[anchor:i], i - cand, m)
            i += m
            anchor = i
        else:
            i += 1
    emit(data[anchor:])
    return bytes(out)


def unity_lzma(data):
    alone = lzma.compress(data, format=lzma.FORMAT_ALONE)
    return alone[:5] + alone[13:]


def noise(n, seed):
    rnd = random.Random(seed)
    return bytes(rnd.getrandbits(8) for _ in range(n))


def unity_shader(chunks, nested):
    """Unity's Shader blob fields: offsets, compressedLengths, decompressedLengths (flat, or per platform), compressedBlob."""
    comp = [lz4(c) for c in chunks]
    offs, at = [], 0
    for c in comp:
        offs.append(at)
        at += len(c)

    def lst(vals):
        if not nested:
            return struct.pack("<I", len(vals)) + b"".join(struct.pack("<I", v) for v in vals)
        half = len(vals) // 2
        parts = [vals[:half], vals[half:]]
        return struct.pack("<I", 2) + b"".join(struct.pack("<I", len(p)) + b"".join(struct.pack("<I", v) for v in p) for p in parts)

    blob = b"".join(comp)
    return lst(offs) + lst([len(c) for c in comp]) + lst([len(c) for c in chunks]) + struct.pack("<I", len(blob)) + blob


def subprogram(prog, seed):
    return noise(24, seed) + prog + noise(40, seed + 1)


def unityfs(stream):
    """A version 7 UnityFS bundle: LZ4 block info, then the stream in an LZ4, a stored and an LZMA block, data padded."""
    third = len(stream) // 3
    parts = [stream[:third], stream[third:2 * third], stream[2 * third:]]
    last = (unity_lzma(parts[2]), len(parts[2]), 1) if have_lzma() else (lz4(parts[2]), len(parts[2]), 3)
    blocks = [(lz4(parts[0]), len(parts[0]), 2), (parts[1], len(parts[1]), 0), last]
    info = b"\0" * 16 + struct.pack(">I", 3) + b"".join(struct.pack(">IIH", raw, len(c), m) for c, raw, m in blocks)
    info += struct.pack(">I", 1) + struct.pack(">QQI", 0, len(stream), 4) + b"CAB-0123\0"
    cinfo = lz4(info)
    head = b"UnityFS\0" + struct.pack(">I", 7) + b"5.x.x\0" + b"2021.3.5f1\0"
    flags = 2 | 0x40 | 0x200
    head += struct.pack(">QIII", 0, len(cinfo), len(info), flags)
    head += b"\0" * (-len(head) % 16)
    body = head + cinfo
    body += b"\0" * (-len(body) % 16)
    return body + b"".join(c for c, _, _ in blocks)


def ue_archive(programs):
    """GShaderCodeArchiveVersion 2: hashes, entries, then code. programs: (bytes, method) with method stored, lz4, zlib, junk."""
    code, entries = b"", []
    for data, method in programs:
        raw = len(data)
        if method == "lz4":
            stored = lz4(data)
        elif method == "zlib":
            stored = zlib.compress(data)
        elif method == "junk":
            stored, raw = b"\x8c\x06" + noise(300, 5), 900
        else:
            stored = data
        entries.append(struct.pack("<QIIB", len(code), len(stored), raw, 1))
        code += stored
    n = len(programs)
    head = struct.pack("<I", 2)
    head += struct.pack("<I", 1) + b"\x11" * 20
    head += struct.pack("<I", n) + b"".join(hashlib.sha1(bytes([i])).digest() for i in range(n))
    head += struct.pack("<I", 1) + struct.pack("<IIII", 0, n, 0, 0)
    head += struct.pack("<I", n) + b"".join(entries)
    head += struct.pack("<I", 0)
    head += struct.pack("<I", n) + b"".join(struct.pack("<I", i) for i in range(n))
    return head + code


def make_game(root):
    (root / "loose").mkdir(parents=True)
    (root / "Game_Data").mkdir()
    (root / "Content/Paks").mkdir(parents=True)
    (root / "loose/cs.cso").write_bytes(CS1)
    (root / "loose/vs.fxo").write_bytes(VS0A)
    (root / "loose/gs.cso").write_bytes(GS)
    (root / "loose/vsin.cso").write_bytes(VSIN)
    blob = bytearray(noise(300000, 1))
    blob[1000:1000 + len(PS)] = PS
    blob[200000:200000 + len(CS1)] = CS1
    broken = bytearray(CS3)
    broken[60] ^= 1
    blob[250000:250000 + len(broken)] = broken
    (root / "data.bin").write_bytes(bytes(blob))
    serialized = (noise(4000, 2) + unity_shader([subprogram(PS2, 10), subprogram(VS, 12)], nested=False) + noise(1000, 3) +
                  unity_shader([subprogram(PS4, 14), noise(500, 15), subprogram(VSIN, 16)], nested=True) + noise(2000, 4))
    (root / "Game_Data/sharedassets0.assets").write_bytes(serialized)
    stream = noise(3000, 6) + unity_shader([subprogram(VS0B, 20)], nested=False) + noise(500, 7) + PS3 + noise(5000, 8)
    (root / "Game_Data/data.unity3d").write_bytes(unityfs(stream))
    (root / "Content/ShaderArchive-Game-PCD3D_SM5.ushaderbytecode").write_bytes(
        ue_archive([(noise(64, 9) + CS2, "stored"), (noise(64, 10) + PS4, "lz4"), (noise(64, 11) + VS0C, "zlib"), (b"", "junk")]))
    (root / "intro.bk2").write_bytes(noise(100, 12) + CS3)


def expected(metal):
    """{key: value} DXMT would look up for every program the scavenger can make, with the stand-in's value."""
    out = {}
    for prog in (CS1, CS2):
        sha = hashlib.sha1(prog).digest()
        out[sha + sha] = "AIR shader_%s common metal=%d" % (sha.hex()[:8], metal)
    for prog in (VS0A, VS0B, VS0C):
        sha = hashlib.sha1(prog).digest()
        dig = hashlib.sha1(struct.pack("<IB", 0, 0)).digest()
        out[sha + dig] = "AIR vs_%s_%s gs data=0 rasterization-disabled=0 common metal=%d" % (sha.hex()[:8], dig.hex(), metal)
    for prog, full in ((PS, 1), (PS2, 3), (PS3, 7), (PS4, 0)):
        sha = hashlib.sha1(prog).digest()
        for depth in (0, 1):
            for unorm in ((0, full) if full else (0,)):
                dig = hashlib.sha1(struct.pack("<IIBB", 0xFFFFFFFF, unorm, 0, depth)).digest()
                out[sha + dig] = "AIR ps_%s_%s ps mask=ffffffff unorm=%x dual=0 nodepth=%d common metal=%d" % (
                    sha.hex()[:8], dig.hex(), unorm, depth, metal)
    return out


def db_rows(path):
    con = sqlite3.connect(str(path))
    try:
        rows = dict(con.execute("SELECT key, value FROM cache_%d" % CACHE_VERSION).fetchall())
        schema = con.execute("SELECT sql FROM sqlite_master WHERE name = 'cache_%d'" % CACHE_VERSION).fetchone()[0]
    finally:
        con.close()
    return {bytes(k): bytes(v).decode() for k, v in rows.items()}, schema


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def status(out):
    line = [l for l in out.splitlines() if l.startswith("ret=")]
    return dict(kv.split("=") for kv in line[-1].split()) if line else {}


# ------------------------------------------------------------------ 1. the scan core

def part1(tmp):
    cc = compiler()
    if not cc:
        check("a C compiler on PATH", False)
        return
    exe = tmp / "scan_test"
    flags = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-g", "-O1", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=undefined"]
    b = run([cc] + flags + [str(R / "tests/host/shaders/scan_test.c"), "-o", str(exe), "-lz"] + lzma_flags(tmp))
    check("scan_test.c builds with -Wall -Wextra -Werror under ASan and UBSan", b.returncode == 0, b.stderr[-2000:])
    if b.returncode:
        return
    r = run([str(exe), str(R / "tests/dxmt/out-x64/cube/vs.dxbc"), str(R / "tests/dxmt/out-x64/cube/ps.dxbc")])
    lines = r.stdout.splitlines()
    oks = [l for l in lines if l.startswith("ok ")]
    check("scan_test: every check passes (%d)" % len(oks), r.returncode == 0 and not any(l.startswith("FAIL") for l in lines) and len(oks) >= 24,
          r.stdout[-3000:] + r.stderr[-2000:])
    digs = dict(re.findall(r"ps digest (\d) ([0-9a-f]{40})", r.stdout))
    want = [hashlib.sha1(struct.pack("<IIBB", 0xFFFFFFFF, u, 0, d)).hexdigest() for d in (0, 1) for u in (0, 1)]
    check("the pixel variant digests are SHA-1 of sample mask, UNORM mask, dual source, no depth (DXMT's order)",
          [digs.get(str(i)) for i in range(4)] == want, str(digs))
    bad = []
    rnd = random.Random(3)
    for n in list(range(0, 140)) + [183, 184, 191, 192, 1000, 4097]:
        data = bytes(rnd.getrandbits(8) for _ in range(n))
        f = tmp / "sum.bin"
        f.write_bytes(data)
        got = run([str(exe), "--checksum", str(f)]).stdout.strip()
        if got != dxbc_checksum(data).hex():
            bad.append(n)
    check("the C checksum is check-dx-tests.py's on 146 lengths around every block edge", not bad, "lengths %s" % bad[:10])


# ------------------------------------------------------------------ 2. the glue, end to end

STUB = """/* stub for check-silverspot-shader-scavenge.py; the patch's needed lines:
#include "../airconv_thunks.h"
#include <os/lock.h>
#include <mach/mach_time.h>
*/
#include "glue_shim.h"

static NTSTATUS _madeira_ctl(void *args) {
  (void)args;
  return 0;
}
"""


def part2(tmp):
    cc = compiler()
    if not cc:
        return
    stub = tmp / "glue/winemetal_unix.c"
    stub.parent.mkdir()
    stub.write_text(STUB)
    patch = R / "tools/patch-winemetal-shader-scavenge.py"
    first = run([sys.executable, str(patch), str(stub)])
    text1 = stub.read_text()
    second = run([sys.executable, str(patch), str(stub)])
    check("the patch applies to the stub, then says it is already applied and changes nothing",
          first.returncode == 0 and second.returncode == 0 and "already applied" in second.stdout and stub.read_text() == text1,
          first.stdout + first.stderr + second.stdout + second.stderr)
    check("the glue's table version is DXMT's kDXMTShaderCacheVersion (%d)" % CACHE_VERSION,
          "#define SSV_CACHE_VERSION %d " % CACHE_VERSION in text1)
    stub.write_text(text1.replace('@"', '"'))
    exe = tmp / "glue_test"
    flags = ["-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-Wno-attributes", "-Wno-ignored-attributes",
             "-Wno-unknown-warning-option", "-g", "-O1",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined"]
    b = run([cc] + flags + ["-I", str(R / "tests/host/shaders"), "-I", str(R / "dxmt/src/airconv"), str(stub),
                            str(R / "tests/host/shaders/glue_main.c"), "-o", str(exe), "-lsqlite3", "-lz"] + lzma_flags(tmp))
    check("the patched glue builds on this host with -Wall -Wextra -Werror under ASan and UBSan", b.returncode == 0, b.stderr[-3000:])
    if b.returncode:
        return
    game = tmp / "game"
    make_game(game)
    cache = tmp / "Application Support/Silverspot/DXMTCache/dxmt"
    dbs = [cache / "Game.exe/shaders_320.db", cache / "Game-Win64-Shipping.exe/shaders_320.db"]
    state = tmp / "state/game.txt"
    r = run([str(exe), str(game), ",".join(map(str, dbs)), "320", str(state)])
    st = status(r.stdout)
    want = expected(320)
    programs = 2 + 3 + 4   # compute, vertex without inputs, pixel
    check("the run ends (0) and looks at every file", st.get("ret") == "0" and st.get("files_done") == st.get("files_total") == "9",
          r.stdout[-3000:] + r.stderr[-3000:])
    check("each program is converted once: %d variants from %d programs, nothing failed" % (len(want), programs),
          st.get("converted") == str(len(want)) and st.get("initialized") == str(programs) and st.get("failed") == "0", str(st))
    check("programs DXMT compiles with the game's state are left to it (cube VS, the input-layout VS, GS)",
          st.get("other") == "3", str(st))
    check("the unopenable Unreal program is counted as skipped", st.get("skipped") == "1", str(st))
    log = [l for l in r.stdout.splitlines() if l.startswith("[shader-scavenge]")]
    check("one [shader-scavenge] summary line", len(log) == 1 and "converted" in log[0], r.stdout[-2000:])
    for db in dbs:
        try:
            rows, schema = db_rows(db)
        except Exception as e:  # noqa: BLE001
            check("%s opens" % db.parent.name, False, str(e))
            continue
        missing = [k.hex()[:16] for k in want if k not in rows]
        extra = [k.hex()[:16] for k in rows if k not in want]
        wrong = [rows[k] for k in want if k in rows and rows[k] != want[k]]
        check("%s: exactly the keys DXMT looks up (%d)" % (db.parent.name, len(want)), not missing and not extra,
              "missing %s, extra %s" % (missing[:4], extra[:4]))
        check("%s: each made with CreateVariantShader's function name and arguments, Metal 320" % db.parent.name, not wrong, str(wrong[:2]))
        check("%s: cache.c's table (key BLOB PRIMARY KEY, value BLOB NOT NULL)" % db.parent.name,
              "key BLOB PRIMARY KEY" in schema and "value BLOB NOT NULL" in schema, schema)
    cache_c = (R / "dxmt/src/winemetal/unix/cache.c").read_text()
    check("cache.c still names its table cache_<version> with those columns",
          '@"cache_%llu"' in cache_c and '"key BLOB PRIMARY KEY, "' in cache_c and '"value BLOB NOT NULL);"' in cache_c)

    r2 = run([str(exe), str(game), ",".join(map(str, dbs)), "320", str(state)])
    st2 = status(r2.stdout)
    check("again with the same state file: every file was looked at already, nothing found or converted",
          st2.get("found") == "0" and st2.get("converted") == "0" and st2.get("files_done") == "9", str(st2))
    r3 = run([str(exe), str(game), ",".join(map(str, dbs)), "320", str(tmp / "state/fresh.txt")])
    st3 = status(r3.stdout)
    check("with a new state file: every program is in the cache already, none converted",
          st3.get("converted") == "0" and st3.get("cached") == str(programs) and st3.get("initialized") == "0", str(st3))
    third = cache / "Game2.exe/shaders_320.db"
    r4 = run([str(exe), str(game), ",".join(map(str, dbs + [third])), "320", str(tmp / "state/third.txt")])
    st4 = status(r4.stdout)
    rows3 = db_rows(third)[0] if third.exists() else {}
    check("a database added later gets copies from the others, nothing converted",
          st4.get("converted") == "0" and rows3 == db_rows(dbs[0])[0], str(st4))
    r5 = run([str(exe), str(game), str(cache / "Game.exe/shaders_310.db"), "310", str(tmp / "state/m310.txt")])
    rows310 = db_rows(cache / "Game.exe/shaders_310.db")[0]
    check("Metal 310 goes into its own database, made for 310", rows310 == expected(310), status(r5.stdout).__repr__())
    r6 = run([str(exe), str(game), str(dbs[0]), "300", str(tmp / "state/x.txt")])
    r7 = run([str(exe), str(tmp / "nowhere"), str(dbs[0]), "320", str(tmp / "state/x.txt")])
    check("another Metal version is refused (-4), a missing folder too (-1)",
          status(r6.stdout).get("ret") == "-4" and status(r7.stdout).get("ret") == "-1")


# ------------------------------------------------------------------ 3. the real winemetal_unix.c

def part3(tmp):
    real = R / "dxmt/src/winemetal/unix/winemetal_unix.c"
    if not real.is_file():
        check("dxmt submodule checked out (winemetal_unix.c)", False)
        return
    work = tmp / "real"
    shutil.copytree(R / "dxmt/src/winemetal", work / "dxmt/src/winemetal")
    (work / "dxmt/src/dxmt").mkdir(parents=True)
    shutil.copy(R / "dxmt/src/dxmt/dxmt_shader_cache.hpp", work / "dxmt/src/dxmt/dxmt_shader_cache.hpp")
    # winemetal_unix.c includes ../../../../build/madeira_cfg.h by relative path,
    (work / "build").mkdir(parents=True, exist_ok=True)
    shutil.copy(R / "build/madeira_cfg.h", work / "build/madeira_cfg.h")
    # ...and ../../../../research/remote-metal/host/wmt_decode.h (which includes ../wmt_wire.h).
    shutil.copytree(R / "research/remote-metal", work / "research/remote-metal")
    src = work / "dxmt/src/winemetal/unix/winemetal_unix.c"
    patch = R / "tools/patch-winemetal-shader-scavenge.py"
    a = run([sys.executable, str(patch)], cwd=work)
    once = src.read_text()
    b = run([sys.executable, str(patch)], cwd=work)
    check("the real winemetal_unix.c: patched once, then already applied", a.returncode == 0 and "patched in" in a.stdout and
          b.returncode == 0 and "already applied" in b.stdout and src.read_text() == once, a.stdout + a.stderr + b.stdout + b.stderr)
    check("the glue sits before _madeira_ctl and after airconv's header",
          once.index("/* Silverspot (2026-12-07): shader scavenger */") < once.index("static NTSTATUS _madeira_ctl(void *args) {") and
          once.index('#include "../airconv_thunks.h"') < once.index("/* Silverspot (2026-12-07): shader scavenger */"))
    # Silverspot (2026-12-11): BCD's tests/host/check-render-pass-traffic.py compiles the cut from its late-store helper to
    # _madeira_ctl as plain C, so with that helper in the file the glue goes in front of it (the first whole IPA build stopped there).
    rp, ctl = "/* madeira-bcd: late render-pass store actions (tools/patch-winemetal-rp-store.py).\n", "static NTSTATUS _madeira_ctl(void *args) {\n"
    plain = real.read_text()
    if rp not in plain:
        plain = plain.replace(ctl, rp + " * (a stand-in for BCD's helper) */\nstatic int madeira_rp_store_stand_in;\n\n" + ctl)
    src.write_text(plain)
    d = run([sys.executable, str(patch)], cwd=work)
    withrp = src.read_text()
    check("with BCD's late-store helper in the file, the glue is in front of it and nothing of Silverspot's is between it and _madeira_ctl",
          d.returncode == 0 and "patched in" in d.stdout and withrp.index("/* Silverspot (2026-12-07): shader scavenger */") < withrp.index(rp)
          and "Silverspot" not in withrp[withrp.index(rp):withrp.index(ctl)], d.stdout + d.stderr)
    moved = real.read_text().replace("static NTSTATUS _madeira_ctl(void *args) {\n", "static NTSTATUS _madeira_ctl(void *a) {\n")
    src.write_text(moved)
    c = run([sys.executable, str(patch)], cwd=work)
    check("a moved anchor is refused by name", c.returncode != 0 and "_madeira_ctl" in (c.stderr + c.stdout))
    if shutil.which("xcrun"):
        sdk = run(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"]).stdout.strip()
        src.write_text(once)
        d = R / "dxmt"
        cmd = ["xcrun", "-sdk", "iphoneos", "clang", "-arch", "arm64", "-isysroot", sdk, "-miphoneos-version-min=18.0", "-fblocks",
               "-O2", "-x", "objective-c", "-fsyntax-only", f"-I{d}/include", f"-I{d}/libs", f"-I{work}/dxmt/src/winemetal",
               f"-I{d}/src/airconv", str(src)]
        s = run(cmd)
        check("with Xcode: the patched winemetal_unix.c compiles for iOS arm64", s.returncode == 0,
              "\n".join(l for l in s.stderr.splitlines() if "error" in l))
        check("with Xcode: no compiler warning names the new code",
              not any(w in l for l in s.stderr.splitlines() if "warning" in l for w in ("ssx_", "ssv_", "silverspot_shader")),
              "\n".join(l for l in s.stderr.splitlines() if "warning" in l and ("ssx_" in l or "ssv_" in l)))
    else:
        print("SKIP iOS syntax check (no Xcode here; macOS CI runs it)")


# ------------------------------------------------------------------ 4. the app

def part4():
    swift = (R / "app/Madeira/SilverspotShaderScavenge.swift").read_text()
    prepare = (R / "app/Madeira/SilverspotPrepare.swift").read_text()
    task = (R / "app/Madeira/SilverspotPrepareTask.swift").read_text()
    bridge = (R / "app/Madeira/Madeira-Bridging-Header.h").read_text()
    pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
    catalog = (R / "build/tools/gen-config-catalog.py").read_text()
    generated = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
    fast = (R / "app/Madeira/SilverspotFastLoad.swift").read_text()
    wf = (R / ".github/workflows/build-ipa.yml").read_text()
    check("the switch: shader-scavenge 1 / 0, otherwise fast-starts (the default) or experimental-speed",
          'static let key = "shader-scavenge"' in swift and "default: return SilverspotTranslationCache.cachesByDefault" in swift)
    check("the stage calls silverspot_shader_scavenge with the codecs, the databases and the Metal version",
          "silverspot_shader_scavenge(" in swift and "lzma_shim_decode" in swift and "COMPRESSION_ZLIB" in swift and
          "shaders_\\(" in swift and "supportsFamily(.apple7)" in swift)
    check("Prepare converts shaders before it starts the game, and Stop stops the conversion",
          "convertShaders(game, title: title)" in prepare and "SilverspotShaderScavenge.cancel()" in prepare and
          prepare.index("convertShaders(game, title: title)") < prepare.index("BCDLiveStore.shared.play(game)"))
    check("the progress view says Converting shaders", "Converting shaders" in task)
    check("64-bit games look in the same DXMT folder when the scavenger is on",
          "SilverspotShaderScavenge.enabled" in fast and "SILVERSPOT_DXMT_CACHE_64" in fast)
    check("the bridging header declares the entry, its codecs and its status",
          "int silverspot_shader_scavenge(" in bridge and "struct silverspot_shader_status {" in bridge and
          "struct silverspot_shader_codecs {" in bridge)
    glue = (R / "tools/patch-winemetal-shader-scavenge.py").read_text()
    sb = re.search(r"struct silverspot_shader_status \{(.*?)\};", bridge, re.S).group(1).split()
    sg = re.search(r"struct silverspot_shader_status \{(.*?)\};", glue, re.S).group(1).split()
    check("the status struct is the same in the bridging header and the glue", sb == sg, "%s vs %s" % (sb, sg))
    check("the Xcode project builds SilverspotShaderScavenge.swift", pbx.count("SilverspotShaderScavenge.swift") >= 3)
    check("the catalog lists shader-scavenge", '"shader-scavenge"' in catalog and 'key: "shader-scavenge"' in generated)
    check("the workflow runs the patch and this check",
          "python3 tools/patch-winemetal-shader-scavenge.py" in wf and "python3 tests/host/check-silverspot-shader-scavenge.py" in wf)
    if "python3 tools/patch-winemetal-shader-scavenge.py" in wf and "patch-winemetal-pipeline-count" in wf:
        check("the patch runs before the pipeline count", wf.index("python3 tools/patch-winemetal-shader-scavenge.py") <
              wf.index("patch-winemetal-pipeline-count"))


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        part1(tmp)
        part2(tmp)
        part3(tmp)
    part4()
    print("FAIL: %d" % len(failures) if failures else "PASS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
