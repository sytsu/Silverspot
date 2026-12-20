#!/usr/bin/env python3
"""Silverspot (2026-12-20): two switches for Unreal Engine 5 games.

env.MADEIRA_UE_DIRECT = 1 (build/ntdll-unix/ios_ue_direct.h, process_ios.c ue_direct_apply): <folder>\\<Game>.exe, Unreal's bootstrap,
starts as <folder>\\<Game>\\Binaries\\Win64\\<Game>-Win64-Shipping.exe <Game> <its arguments> when that program exists.

bcd.cfg ue-pool-mb = 512 | 256 | 128 (build/ntdll-unix/ios_ue_pool.h, virtual_ios.c ios_ue_pool_patch): the loads of 0x7fffffff that
FMallocBinned3's pool shift starts from (mov r32, 0x7fffffff ... bsr/lzcnt of it ... bsf/tzcnt) are set to (pool size << 1) - 1.

A: the glue in the sources, the catalog, the list policy, the remote's log search and the CI step.
B: the pure helpers compiled against synthetic code and paths (skipped without a C compiler).
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

R = Path(__file__).resolve().parents[2]
NT = R / "build/ntdll-unix"
virt = (NT / "virtual_ios.c").read_text()
proc = (NT / "process_ios.c").read_text()
gen = (R / "build/tools/gen-config-catalog.py").read_text()
catalog = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
policy = (R / "app/Madeira/GameRecommendationsList.swift").read_text()
remote = (R / "app/Madeira/SilverspotRemote.swift").read_text()
ci = (R / ".github/workflows/build-ipa.yml").read_text()
ok = True


def check(what, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (("\n     " + str(detail)) if detail and not cond else ""))
    ok = ok and bool(cond)


def function(src, sig):
    a = src.index(sig)
    return src[a:src.index("\n}\n", a) + 3]


# ---------------------------------------------------------------- A: sources
patch = function(virt, "static void ios_ue_pool_patch( char *base, const IMAGE_NT_HEADERS *nt, const IMAGE_SECTION_HEADER *sec, SIZE_T total_size,")
call = "ios_ue_pool_patch( ptr, nt, sec, total_size, nt_name );"
check("virtual_ios.c includes ios_ue_pool.h once", virt.count('#include "ios_ue_pool.h"') == 1)
check("the patch runs once from map_image_into_view, after the other image patches and before the protections",
      virt.count(call) == 1 and
      virt.index("ios_oversize_scan( ptr, nt, sec, total_size, nt_name );") < virt.index(call) <
      virt.index("    /* set the image protections */\n\n#ifdef WINE_IOS"))
check("it needs the key, a 64-bit program that is not a DLL, a name ending in -shipping.exe, and no comb",
      all(t in patch for t in ('madeira_cfg_int( "ue-pool-mb", 0 )', "IMAGE_NT_OPTIONAL_HDR64_MAGIC", "IMAGE_FILE_DLL", '"-shipping.exe"',
                               "if (ios_comb_on())")) and
      patch.index('"-shipping.exe"') < patch.index('madeira_cfg_int( "ue-pool-mb", 0 )') < patch.index("if (ios_comb_on())") <
      patch.index("ue_pool_find("))
check("only executable sections are scanned, bounded by the image", "IMAGE_SCN_MEM_EXECUTE" in patch and "total_size - sec[i].VirtualAddress" in patch)
check("all or none: 4 to 32 loads, no pool copy yet, every page writable before the first write",
      "if (n < 4 || n > 32)" in patch and "ios_jit_mappings[i].pe_base == base" in patch and
      patch.index("if (n < 4 || n > 32)") < patch.index("mprotect(") < patch.index("memcpy( base + rva[k], &imm, sizeof(imm) );") and
      patch.count("memcpy( base + rva[k]") == 1)
check("each load is logged ([ue-pool]) with its RVA", "[ue-pool]   load %u at rva 0x%lx" in patch)
check("the comb names the direct start when a 32-bit window cannot be found",
      "if (status && ios_comb_on())" in function(virt, "NTSTATUS ios_wow_window_reserve(void)\n{") and
      "env.MADEIRA_UE_DIRECT = 1" in function(virt, "NTSTATUS ios_wow_window_reserve(void)\n{"))

apply_ = function(proc, "static BOOL ue_direct_apply( UNICODE_STRING *path, RTL_USER_PROCESS_PARAMETERS *params )")
create = proc[proc.index("NTSTATUS WINAPI NtCreateUserProcess("):]
ue_call = "if (ue && ue[0] == '1' && !ue[1]) ue_direct_apply( &path, params );"
check("process_ios.c includes ios_ue_direct.h once", proc.count('#include "ios_ue_direct.h"') == 1)
check("the direct start runs for exactly 1, after the spawn swap and before the lines that name the program",
      'getenv( "MADEIRA_UE_DIRECT" )' in create and create.count(ue_call) == 1 and
      create.index("spawn_swap_apply( swap, &path, params )") < create.index(ue_call) < create.index("winios_phase( pbuf );"))
check("it changes nothing before the Shipping program is found and the command line is built",
      apply_.index("get_nt_and_unix_names") < apply_.index("path->Buffer = new_nt;") and
      apply_.index("if (!new_line) goto fail;") < apply_.index("path->Buffer = new_nt;") and apply_.count("[ue-direct]") == 1)

check("the catalog lists both (generator overlay and generated file)",
      all(('"%s"' % k) in gen and ('key: "%s"' % k) in catalog for k in ("ue-pool-mb", "env.MADEIRA_UE_DIRECT")))
allowed = policy.split("static let allowedEnvNames")[1].split("\n    ]\n")[0]
check("a game's settings may set env.MADEIRA_UE_DIRECT, 0 or 1", '"MADEIRA_UE_DIRECT"' in allowed and "MADEIRA_UE_DIRECT is 0 or 1" in policy)
check("the remote searches the session log (a=grep)", 'case "grep":' in remote and "private static func grep(_ needle: String) -> String" in remote and
      "LogStore.shared.logFileURL" in function(remote, "private static func grep(_ needle: String) -> String"))
check("CI runs this check", "python3 tests/host/check-ue-direct-pool.py" in ci)

# ---------------------------------------------------------------- B: the helpers
HARNESS = r'''
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
typedef unsigned short WCHAR;
#include "ios_ue_pool.h"
#include "ios_ue_direct.h"

static int fails;
#define T(what, cond) do { if (!(cond)) { printf("FAIL %s\n", what); fails++; } else printf("ok   %s\n", what); } while (0)

static unsigned char buf[16384];
static size_t put(size_t o, const unsigned char *b, size_t n) { memcpy(buf + o, b, n); return o + n; }
static size_t nops(size_t o, size_t n) { memset(buf + o, 0x90, n); return o + n; }

static size_t W(WCHAR *out, const char *s) { size_t n = 0; while (s[n]) { out[n] = (unsigned char)s[n]; n++; } out[n] = 0; return n; }
static int same(const WCHAR *w, size_t n, const char *s) { size_t i; if (strlen(s) != n) return 0; for (i = 0; i < n; i++) if (w[i] != (unsigned char)s[i]) return 0; return 1; }

static const unsigned char mov_r12[] = { 0x41, 0xbc, 0xff, 0xff, 0xff, 0x7f };          /* mov r12d, 0x7fffffff */
static const unsigned char mov_eax[] = { 0xb8, 0xff, 0xff, 0xff, 0x7f };                /* mov eax, 0x7fffffff */
static const unsigned char mov_r8[]  = { 0x41, 0xb8, 0xff, 0xff, 0xff, 0x7f };          /* mov r8d, 0x7fffffff */
static const unsigned char bsr_ecx_r12[] = { 0x41, 0x0f, 0xbd, 0xcc };                  /* bsr ecx, r12d */
static const unsigned char bsr_edx_r12[] = { 0x41, 0x0f, 0xbd, 0xd4 };                  /* bsr edx, r12d */
static const unsigned char lzcnt_r8_r12[] = { 0xf3, 0x45, 0x0f, 0xbd, 0xc4 };           /* lzcnt r8d, r12d */
static const unsigned char bsr_ecx_eax[] = { 0x0f, 0xbd, 0xc8 };                        /* bsr ecx, eax */
static const unsigned char bsr_ecx_mem[] = { 0x0f, 0xbd, 0x08 };                        /* bsr ecx, [rax] */
static const unsigned char one_shl_bsf[] = { 0xb8, 0x01, 0x00, 0x00, 0x00, 0xd3, 0xe0, 0x0f, 0xbc, 0xc8 };   /* mov eax,1; shl eax,cl; bsf ecx,eax */
static const unsigned char one_shl_tzcnt[] = { 0xb8, 0x01, 0x00, 0x00, 0x00, 0xd3, 0xe0, 0xf3, 0x0f, 0xbc, 0xd0 };
static const unsigned char store_48[] = { 0x48, 0x89, 0x44, 0x24, 0x48 };               /* mov [rsp+0x48], rax: ends in 0x48 */
static const unsigned char x48[] = { 0x48, 0x8d, 0x14, 0x40, 0x48, 0xc1, 0xe2, 0x04 };  /* lea rdx,[rax+rax*2]; shl rdx,4 */
static const unsigned char x48_other[] = { 0x48, 0x8d, 0x14, 0x40, 0x48, 0xc1, 0xe0, 0x04 };  /* shl of another register */

int main(void)
{
    size_t sites[UE_POOL_MAX_SITES], n, o, a;

    /* one r12d load feeding two scans, each followed by a count of trailing zeros; nops between (an alignment block) */
    memset(buf, 0xcc, sizeof(buf)); o = 100;
    o = put(o, mov_r12, sizeof(mov_r12)); a = o - 4;
    o = nops(o, 40); o = put(o, bsr_ecx_r12, sizeof(bsr_ecx_r12)); o = put(o, one_shl_bsf, sizeof(one_shl_bsf));
    o = nops(o, 1500); o = put(o, bsr_edx_r12, sizeof(bsr_edx_r12)); o = put(o, one_shl_tzcnt, sizeof(one_shl_tzcnt));
    o = put(o, x48, sizeof(x48));
    n = ue_pool_find(buf, o + 16, sites, UE_POOL_MAX_SITES);
    T("a load that feeds two scans is found once, at its immediate", n == 1 && sites[0] == a);
    T("the 48-pool block size after it is seen", ue_pool_x48_after(buf, o + 16, a));

    /* eax load after a store whose last byte is 0x48; lzcnt of r12d */
    memset(buf, 0xcc, sizeof(buf)); o = 50;
    o = put(o, store_48, sizeof(store_48)); o = put(o, mov_eax, sizeof(mov_eax)); a = o - 4;
    o = nops(o, 8); o = put(o, bsr_ecx_eax, sizeof(bsr_ecx_eax)); o = put(o, one_shl_bsf, sizeof(one_shl_bsf));
    o = nops(o, 64); o = put(o, mov_r12, sizeof(mov_r12)); size_t b = o - 4;
    o = put(o, lzcnt_r8_r12, sizeof(lzcnt_r8_r12)); o = nops(o, 20); o = put(o, one_shl_tzcnt, sizeof(one_shl_tzcnt));
    n = ue_pool_find(buf, o + 16, sites, UE_POOL_MAX_SITES);
    T("an eax load after a byte 0x48 and an lzcnt-fed r12d load are both found", n == 2 && sites[0] == a && sites[1] == b);
    T("no 48-pool block size there", !ue_pool_x48_after(buf, o + 16, a));

    /* not loads of the pool shift */
    memset(buf, 0xcc, sizeof(buf)); o = 50;
    o = put(o, mov_eax, sizeof(mov_eax)); o = put(o, bsr_ecx_eax, sizeof(bsr_ecx_eax)); o = nops(o, 120);
    o = put(o, one_shl_bsf, sizeof(one_shl_bsf));
    T("a scan without a count within UE_POOL_CTZ bytes: no load", ue_pool_find(buf, o + 16, sites, UE_POOL_MAX_SITES) == 0);
    memset(buf, 0xcc, sizeof(buf)); o = 50;
    o = put(o, mov_r8, sizeof(mov_r8)); o = put(o, bsr_ecx_eax, sizeof(bsr_ecx_eax)); o = put(o, one_shl_bsf, sizeof(one_shl_bsf));
    T("r8d loaded, eax scanned: no load (the REX.B byte decides)", ue_pool_find(buf, o + 16, sites, UE_POOL_MAX_SITES) == 0);
    memset(buf, 0xcc, sizeof(buf)); o = 50;
    o = put(o, mov_eax, sizeof(mov_eax)); o = put(o, bsr_ecx_mem, sizeof(bsr_ecx_mem)); o = put(o, one_shl_bsf, sizeof(one_shl_bsf));
    T("a scan of memory: no load", ue_pool_find(buf, o + 16, sites, UE_POOL_MAX_SITES) == 0);

    memset(buf, 0xcc, sizeof(buf)); o = 10;
    o = put(o, mov_eax, sizeof(mov_eax)); o = nops(o, UE_POOL_BACK); o = put(o, bsr_ecx_eax, sizeof(bsr_ecx_eax));
    o = put(o, one_shl_bsf, sizeof(one_shl_bsf));
    T("a load more than UE_POOL_BACK bytes before the scan is not taken", ue_pool_find(buf, o + 16, sites, UE_POOL_MAX_SITES) == 0);

    memset(buf, 0xcc, sizeof(buf));
    T("a scan at the very start reads nothing before it", ue_pool_find(buf, 3, sites, UE_POOL_MAX_SITES) == 0);
    memcpy(buf, bsr_ecx_eax, 3);
    T("a scan in the first bytes finds no load", ue_pool_find(buf, 16, sites, UE_POOL_MAX_SITES) == 0);

    memset(buf, 0xcc, sizeof(buf)); o = 0;
    o = put(o, x48_other, sizeof(x48_other));
    T("lea and shl of different registers are not the block size", !ue_pool_x48_after(buf, 64, 0));

    T("512 MB pools: 0x3fffffff", ue_pool_imm(512) == 0x3fffffffu);
    T("256 MB pools: 0x1fffffff", ue_pool_imm(256) == 0x1fffffffu);
    T("128 MB pools: 0x0fffffff", ue_pool_imm(128) == 0x0fffffffu);
    T("any other value: 0", !ue_pool_imm(0) && !ue_pool_imm(1024) && !ue_pool_imm(300) && !ue_pool_imm(-512));

    /* the direct start */
    {
        WCHAR p[400], out[400], line[400], cl[600];
        size_t len, at, m, ll;

        len = W(p, "\\??\\C:\\Program Files (x86)\\Steam\\steamapps\\common\\GAME_X\\GAME_X.exe");
        m = ue_direct_path(p, len, out, 400);
        T("the NT path becomes the Shipping program's", same(out, m, "\\??\\C:\\Program Files (x86)\\Steam\\steamapps\\common\\GAME_X\\GAME_X\\Binaries\\Win64\\GAME_X-Win64-Shipping.exe") && out[m] == 0);
        T("too small a buffer: 0", ue_direct_path(p, len, out, m) == 0 && ue_direct_path(p, len, out, m + 1) == m);
        T("the name, its start and its length", ue_direct_stem(p, len, &at) == 6 && same(p + at, 6, "GAME_X"));
        len = W(p, "C:\\g\\Game.EXE");
        T("the extension in any case", ue_direct_stem(p, len, &at) == 4);
        len = W(p, "C:\\g\\Game-Win64-Shipping.exe");
        T("a Shipping program is not redirected", ue_direct_stem(p, len, &at) == 0 && ue_direct_path(p, len, out, 400) == 0);
        len = W(p, "C:\\g\\Game.dll");
        T("not a program: no", ue_direct_stem(p, len, &at) == 0);
        len = W(p, "C:\\g\\.exe");
        T("an empty name: no", ue_direct_stem(p, len, &at) == 0);
        len = W(p, "game.exe");
        T("a bare name works", ue_direct_stem(p, len, &at) == 4 && at == 0);

        len = W(p, "C:\\g\\GAME_X.exe");
        m = ue_direct_path(p, len, out, 400);
        ue_direct_stem(p, len, &at);
        ll = W(line, "\"C:\\g\\GAME_X.exe\"");
        T("a quoted program alone: \"<shipping>\" GAME_X",
          same(cl, ue_direct_cmdline(line, ll, out, m, p + at, 6, cl, 600), "\"C:\\g\\GAME_X\\Binaries\\Win64\\GAME_X-Win64-Shipping.exe\" GAME_X"));
        ll = W(line, "\"C:\\g\\GAME_X.exe\" -dx11 -log");
        T("its arguments follow the game's name",
          same(cl, ue_direct_cmdline(line, ll, out, m, p + at, 6, cl, 600), "\"C:\\g\\GAME_X\\Binaries\\Win64\\GAME_X-Win64-Shipping.exe\" GAME_X -dx11 -log"));
        ll = W(line, "C:\\g\\GAME_X.exe -dx11");
        T("an unquoted program too",
          same(cl, ue_direct_cmdline(line, ll, out, m, p + at, 6, cl, 600), "\"C:\\g\\GAME_X\\Binaries\\Win64\\GAME_X-Win64-Shipping.exe\" GAME_X -dx11"));
        ll = W(line, "\"C:\\g\\GAME_X.exe\"-x");
        T("an argument glued to the quote gets a blank",
          same(cl, ue_direct_cmdline(line, ll, out, m, p + at, 6, cl, 600), "\"C:\\g\\GAME_X\\Binaries\\Win64\\GAME_X-Win64-Shipping.exe\" GAME_X -x"));
        T("an empty line: the program and the name", same(cl, ue_direct_cmdline(line, 0, out, m, p + at, 6, cl, 600), "\"C:\\g\\GAME_X\\Binaries\\Win64\\GAME_X-Win64-Shipping.exe\" GAME_X"));
        ll = W(line, "\"C:\\g\\GAME_X.exe\" -dx11");
        T("too small a buffer: 0", ue_direct_cmdline(line, ll, out, m, p + at, 6, cl, m + 10) == 0);
    }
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
