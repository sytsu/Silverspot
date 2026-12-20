#!/usr/bin/env python3
"""Silverspot (2026-12-20): bcd.cfg ue-pool-mb, the load a loop repeats before it branches back.

FMallocBinned3's free path scans its pool-shift register inside a loop that reuses the register, so the compiler loads 0x7fffffff once before
the loop and again at its end, right before the branch back to the loop's start. That second load comes after the scan; ue_pool_find
missed it, the free path kept the 1 GB pool size while the rest used 512 MB, and the game stopped on "FMallocBinned3 Attempt to free an
unrecognized small block". ue_pool_reload (build/ntdll-unix/ios_ue_pool.h) takes a load of the same register at most UE_POOL_BACK bytes
after the scan when a jmp or jcc within UE_POOL_JMP bytes after it targets the stretch between the first load and the scan.

A: the header uses the rule. B: the helpers against synthetic code (skipped without a C compiler).
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

R = Path(__file__).resolve().parents[2]
NT = R / "build/ntdll-unix"
hdr = (NT / "ios_ue_pool.h").read_text()
ci = (R / ".github/workflows/build-ipa.yml").read_text()
ok = True


def check(what, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (("\n     " + str(detail)) if detail and not cond else ""))
    ok = ok and bool(cond)


# ---------------------------------------------------------------- A: the sources
find = hdr[hdr.index("static size_t ue_pool_find("):]
find = find[:find.index("\n}\n") + 3]
check("ue_pool_find adds what ue_pool_reload finds", "ue_pool_reload( code, size, at, i, reg )" in find)
check("UE_POOL_JMP is defined", "#define UE_POOL_JMP" in hdr)
check("the CI runs this check", "tests/host/check-ue-pool-reload.py" in ci)

# ---------------------------------------------------------------- B: the helpers
HARNESS = r'''
#include <stdio.h>
#include <string.h>
#include "ios_ue_pool.h"

static int fails;
#define T(what, cond) do { if (!(cond)) { printf("FAIL %s\n", what); fails++; } else printf("ok   %s\n", what); } while (0)

static unsigned char buf[16384];
static size_t put(size_t o, const unsigned char *b, size_t n) { memcpy(buf + o, b, n); return o + n; }
static size_t nops(size_t o, size_t n) { memset(buf + o, 0x90, n); return o + n; }

static const unsigned char mov_edx[] = { 0xba, 0xff, 0xff, 0xff, 0x7f };                /* mov edx, 0x7fffffff */
static const unsigned char mov_ecx[] = { 0xb9, 0xff, 0xff, 0xff, 0x7f };                /* mov ecx, 0x7fffffff */
static const unsigned char mov_r10[] = { 0x41, 0xba, 0xff, 0xff, 0xff, 0x7f };          /* mov r10d, 0x7fffffff */
static const unsigned char align[] = { 0x66, 0x66, 0x66, 0x0f, 0x1f, 0x84, 0, 0, 0, 0, 0 };   /* an 11-byte nop */
static const unsigned char body[] = { 0x49, 0x8b, 0x06, 0x4d, 0x8b, 0xc6, 0xb8, 0x01, 0, 0, 0 };   /* mov rax,[r14]; mov r8,r14; mov eax,1 */
static const unsigned char scan_rdx[] = { 0x48, 0x0f, 0xbd, 0xca };                     /* bsr rcx, rdx */
static const unsigned char scan_r10[] = { 0x49, 0x0f, 0xbd, 0xca };                     /* bsr rcx, r10 */
static const unsigned char count[] = { 0xd3, 0xe0, 0xb9, 0x20, 0, 0, 0, 0x0f, 0xbc, 0xd0 };   /* shl eax,cl; mov ecx,32; bsf edx,eax */
static const unsigned char tail[] = { 0x49, 0x8b, 0xf0, 0x48, 0x85, 0xc0 };             /* mov rsi,r8; test rax,rax */

/* jne rel32 from o to t */
static size_t jne32(size_t o, size_t t) { int d = (int)t - (int)(o + 6); buf[o] = 0x0f; buf[o + 1] = 0x85; memcpy(buf + o + 2, &d, 4); return o + 6; }
/* jne rel8 from o to t */
static size_t jne8(size_t o, size_t t) { buf[o] = 0x75; buf[o + 1] = (unsigned char)(signed char)((int)t - (int)(o + 2)); return o + 2; }

/* load; alignment; loop: body, scan, count, filler; the load again; tail; branch back to `back` (relative to the loop's start) */
static size_t loop(const unsigned char *ld, size_t ldn, const unsigned char *sc, const unsigned char *again, size_t againn,
                   size_t filler, size_t gap, int back, int rel8, size_t *first, size_t *second)
{
    size_t o = 200, head;

    memset(buf, 0xcc, sizeof(buf));
    o = put(o, ld, ldn); *first = o - 4;
    o = put(o, align, sizeof(align)); head = o;
    o = put(o, body, sizeof(body)); o = put(o, sc, 4); o = put(o, count, sizeof(count));
    o = nops(o, filler);
    o = put(o, again, againn); *second = o - 4;
    o = put(o, tail, sizeof(tail)); o = nops(o, gap);
    o = rel8 ? jne8(o, head + back) : jne32(o, head + back);
    return o + 16;
}

int main(void)
{
    size_t sites[UE_POOL_MAX_SITES], n, end, a, b;

    end = loop(mov_edx, 5, scan_rdx, mov_edx, 5, 400, 0, 0, 0, &a, &b);
    n = ue_pool_find(buf, end, sites, UE_POOL_MAX_SITES);
    T("the load before the loop and the one before its branch back are both found", n == 2 && sites[0] == a && sites[1] == b);

    end = loop(mov_edx, 5, scan_rdx, mov_edx, 5, 40, 0, 0, 1, &a, &b);
    n = ue_pool_find(buf, end, sites, UE_POOL_MAX_SITES);
    T("a short branch back (rel8) too", n == 2 && sites[1] == b);

    end = loop(mov_r10, 6, scan_r10, mov_r10, 6, 400, 0, 0, 0, &a, &b);
    n = ue_pool_find(buf, end, sites, UE_POOL_MAX_SITES);
    T("r10d: the REX.B byte is read for the second load as for the first", n == 2 && sites[0] == a && sites[1] == b);

    end = loop(mov_edx, 5, scan_rdx, mov_ecx, 5, 400, 0, 0, 0, &a, &b);
    n = ue_pool_find(buf, end, sites, UE_POOL_MAX_SITES);
    T("a load of another register before the branch back is not taken", n == 1 && sites[0] == a);

    end = loop(mov_edx, 5, scan_rdx, mov_edx, 5, 400, 0, -30, 0, &a, &b);
    n = ue_pool_find(buf, end, sites, UE_POOL_MAX_SITES);
    T("a branch to before the first load is not a branch back into the loop", n == 1 && sites[0] == a);

    end = loop(mov_edx, 5, scan_rdx, mov_edx, 5, 400, 0, 40, 0, &a, &b);
    n = ue_pool_find(buf, end, sites, UE_POOL_MAX_SITES);
    T("a branch to after the scan is not taken", n == 1 && sites[0] == a);

    end = loop(mov_edx, 5, scan_rdx, mov_edx, 5, 400, UE_POOL_JMP, 0, 0, &a, &b);
    n = ue_pool_find(buf, end, sites, UE_POOL_MAX_SITES);
    T("a branch more than UE_POOL_JMP bytes after the load is not taken", n == 1 && sites[0] == a);

    end = loop(mov_edx, 5, scan_rdx, mov_edx, 5, UE_POOL_BACK, 0, 0, 0, &a, &b);
    n = ue_pool_find(buf, end, sites, UE_POOL_MAX_SITES);
    T("a load more than UE_POOL_BACK bytes after the scan is not taken", n == 1 && sites[0] == a);

    /* the branch decoder */
    memset(buf, 0, 64);
    buf[10] = 0xeb; buf[11] = 0xfe;
    T("jmp rel8 -2: to itself", ue_pool_branch_target(buf, 64, 10) == 10);
    buf[20] = 0xe9; buf[21] = 0xf0; buf[22] = 0xff; buf[23] = 0xff; buf[24] = 0xff;
    T("jmp rel32 -16", ue_pool_branch_target(buf, 64, 20) == 9);
    buf[30] = 0xe9; buf[31] = 0x00; buf[32] = 0x00; buf[33] = 0x00; buf[34] = 0x80;
    T("a target before the code: none", ue_pool_branch_target(buf, 64, 30) == (size_t)-1);
    T("a jcc rel32 cut off by the end: none", (buf[60] = 0x0f, buf[61] = 0x84, ue_pool_branch_target(buf, 64, 60) == (size_t)-1));
    T("not a branch: none", ue_pool_branch_target(buf, 64, 0) == (size_t)-1);
    return fails ? 1 : 0;
}
'''

cc = shutil.which(os.environ.get("CC", "cc")) or shutil.which("clang") or shutil.which("gcc")
if not cc:
    print("note: no C compiler; part B skipped")
else:
    with tempfile.TemporaryDirectory() as tmp:
        c = Path(tmp) / "t.c"
        c.write_text(HARNESS)
        exe = Path(tmp) / "t"
        r = subprocess.run([cc, "-std=gnu11", "-O1", "-g", "-fsanitize=address,undefined", "-Wall", "-Wno-unused-function",
                            "-I", str(NT), str(c), "-o", str(exe)], capture_output=True, text=True)
        check("the helpers compile", r.returncode == 0, r.stderr[-2000:])
        if r.returncode == 0:
            p = subprocess.run([str(exe)], capture_output=True, text=True)
            print(p.stdout, end="")
            check("the helpers pass", p.returncode == 0, p.stderr[-2000:])

print("PASS" if ok else "FAIL")
raise SystemExit(0 if ok else 1)
