#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""bcd.cfg oversize-comb (Silverspot, 2026-12-20): the comb for an allocator's 48 GB block (build/ntdll-unix/ios_comb.h, the glue in
virtual_ios.c); no Wine runs.

Unreal Engine 5's MallocBinned3 reserves 48 x 1 GB in one block and commits each 1 GB pool from its own start. The band this app can use
on an iPhone is [0x7000000000, 0x7c00000000) below the emulator's arena: 48 GB in one piece never exists there. With the key, a head view
is held at every 1 GB from the band's floor when the app starts, the block is answered with the comb, a commit past a head grows its pool
in place when the address space is free and is refused with a line naming the occupant when it is not, and the program's own VirtualAlloc
memory goes to a keep-out area above a smaller emulator arena (the allocator frees by address).

  A. the sources: every hook is skipped until the comb exists (ios_comb.base, set by ios_comb_boot alone, which starts with the key and is
     called from ios_reserve_fex_arena only) or is held (ios_comb.owner); the arena is made smaller only with the key; the key keeps the
     8 GB cage stretch free; the release, the process reclaim and the periodic report are wired; the keys are in the settings catalog.
  B. ios_comb.h on the host: the key parsers, the planner against the iPhone's band (free band, a blocking view, the 8 GB cage holdback),
     the pool arithmetic, the growth sizes, the request filter, the commit classification and the keep-out area's size.
  C. the production glue compiled on the host (ASAN/UBSAN) against a model of Wine's views and the kernel's regions: boot, take, pass,
     grow, a foreign view that stops growth, the program's own view, the pool's cap, another program's commit, the keep-out area, a
     leak line, a second taker, the owner's end and a new taker.
Needs python3 and a C compiler (part C is skipped without one).
"""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile

R = Path(__file__).resolve().parents[2]
src = (R / "build/ntdll-unix/virtual_ios.c").read_text()
hdr = (R / "build/ntdll-unix/ios_comb.h").read_text()
catalog = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
ok = True


def check(what, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (("\n     " + str(detail)) if detail and not cond else ""))
    ok = ok and bool(cond)


def function(sig):
    a = src.index(sig)
    return src[a:src.index("\n}\n", a) + 3]


# ---------------------------------------------------------------- A: sources
top_a = src.index("/* Silverspot (2026-12-20) [comb] (bcd.cfg oversize-comb = 1, default off): see ios_comb.h.")
top = src[top_a:src.index("static void ios_comb_report( const char *why );\n", top_a) + len("static void ios_comb_report( const char *why );\n")]
blk_a = src.index("#define IOS_VIEW_COMB   0x200")
block = src[blk_a:src.index("#endif /* WINE_IOS */", blk_a)]
boot = function("static void ios_comb_boot( ULONG_PTR alo, ULONG_PTR ahi )")
avm = src[re.search(r"static NTSTATUS allocate_virtual_memory\([^;{]*\)\n\{", src).start():]
avm = avm[:avm.index("    /* Round parameters to a page boundary */")]

check("ios_comb.base is set in ios_comb_boot only", len(re.findall(r"ios_comb\.base = ", src)) == 1 and "ios_comb.base = base;" in boot)
check("ios_comb_boot starts with the key", boot.index("if (!ios_comb_on() || ios_comb.base) return;") < boot.index("server_enter_uninterrupted_section"))
check("ios_comb_boot is called once, from ios_reserve_fex_arena, after the arena is registered",
      src.count("ios_comb_boot( (ULONG_PTR)base, (ULONG_PTR)base + size );") == 1 and
      src.index("void ios_reserve_fex_arena(void)") < src.index("ios_comb_boot( (ULONG_PTR)base, (ULONG_PTR)base + size );") and
      src.index("ios_usva_claim_heads( (ULONG_PTR)base, (ULONG_PTR)base + size );") < src.index("ios_comb_boot( (ULONG_PTR)base, (ULONG_PTR)base + size );"))
check("the owner is set in ios_comb_take only", len(re.findall(r"ios_comb\.owner = peb;", src)) == 1 and "ios_comb.owner = peb;" in function("static int ios_comb_take("))
check("allocate_virtual_memory: the take hook needs the comb and an unhinted reserve-only request",
      "if (!*ret && (type & ~MEM_TOP_DOWN) == MEM_RESERVE && !limit_low && !limit_high && !align && !attributes && ios_comb.base)" in avm and
      "if (ios_comb_take( ret, size_ptr, &comb_status )) return comb_status;" in avm)
check("allocate_virtual_memory: the commit hook needs a holder and a commit without MEM_RESERVE",
      "if (*ret && (type & MEM_COMMIT) && !(type & MEM_RESERVE) && ios_comb.owner)" in avm and
      "if (ios_comb_commit( *ret, *size_ptr, &comb_status )) return comb_status;" in avm)
check("the comb hooks come before the thin and unity-va hooks",
      avm.index("ios_comb_take(") < avm.index("ios_thin_reserve(") and avm.index("ios_comb_commit(") < avm.index("ios_usva_commit("))
check("map_view: the keep-out needs a holder", "if (ios_comb.owner && (ptr = ios_comb_keepout_place( host_size, vprot, unix_prot, align_mask, limit_low || limit_high ))) goto done;" in src)
check("map_view: a view that was made is checked for a leak (the note needs a holder)",
      "    if (status != STATUS_SUCCESS) unmap_area( ptr, size );\n    else ios_comb_note_view( ptr, size, vprot );\n    return status;" in src
      and "if (!ios_comb.owner || ios_comb.placing ||" in function("static void ios_comb_note_view( const void *ptr, size_t size, unsigned int vprot )\n{"))
check("NtFreeVirtualMemory: only the holder's MEM_RELEASE at the comb's base lets it go",
      "if (ios_comb.owner && (type & MEM_RELEASE) && base == (void *)ios_comb.base && ios_jit_current_peb() == ios_comb.owner)" in src)
check("ios_jit_reclaim_process lets the comb go", "    ios_exe_win_note_dead_peb( peb );\n    ios_comb_owner_gone( peb );" in src)
check("the periodic report includes the comb", "    ios_usva_report( why );\n    ios_comb_report( why );" in src)
check("the arena is moved up and made smaller only with the key", "if (i == 0 && ios_comb_on()) addr = IOS_COMB_ARENA_AT;\n" in src and
      "if (i == 0 && ios_comb_on()) size = ios_comb_arena_bytes(" in src)
check("the steering valve leaves the holder's reserves to the keep-out area", "&& !(ios_comb.owner && ios_jit_current_peb() == ios_comb.owner)" in src)
init = src[src.index("void virtual_init(void)\n{"):]
init = init[:init.index("\n}\n")]
check("with the key nothing of the 8 GB cage stretch is held, not even its first page (it would stop head 7)",
      "    if (ios_comb_on())\n        dprintf( 2, \"[cage] holdback NOT reserved (oversize-comb):" in init
      and init.index("    if (ios_comb_on())\n") < init.index("    else if (ios_cage_boot_skip())\n"))
check("a pool's own views are owned by no program (no program's end reclaims them)", "v->ios_owner = NULL;" in function("static NTSTATUS ios_comb_make_view("))
for key, kind in (("oversize-comb", ".bool"), ("oversize-trace", ".bool"), ("oversize-comb-head-mb", ".int"), ("oversize-comb-pools", ".int"),
                  ("oversize-comb-base", ".int"), ("oversize-comb-arena-mb", ".int")):
    m = re.search(r'ConfigOption\(key: "%s", .*?kind: (\.\w+), .*?category: "([^"]+)"' % re.escape(key), catalog)
    check("the catalog has %s (%s, Memory & JIT pool)" % (key, kind), m and m.group(1) == kind and m.group(2) == "Memory & JIT pool", m and m.groups())

cc = shutil.which(os.environ.get("CC", "cc")) or shutil.which("clang") or shutil.which("gcc")
if not cc:
    print("SKIP parts B and C: no C compiler")
    raise SystemExit(0 if ok else 1)

# ---------------------------------------------------------------- B and C: on the host
harness = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <errno.h>
#include <sys/mman.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include "madeira_cfg.h"

typedef uintptr_t ULONG_PTR, UINT_PTR;
typedef size_t SIZE_T;
typedef unsigned int NTSTATUS, ULONG;
typedef unsigned char BYTE;
#define MEM_COMMIT 0x1000
#define MEM_RESERVE 0x2000
#define MEM_RELEASE 0x8000
#define MEM_TOP_DOWN 0x100000
#define PAGE_NOACCESS 0x01
#define STATUS_SUCCESS 0
#define STATUS_NO_MEMORY 0xc0000017
#define STATUS_CONFLICTING_ADDRESSES 0xc0000018
#define STATUS_INVALID_PARAMETER 0xc000000d
#define SEC_FILE 0x800000
#define SEC_IMAGE 0x1000000
#define SEC_RESERVE 0x4000000
#define SEC_COMMIT 0x8000000
#define VPROT_COMMITTED 0x20
#define ROUND_ADDR(addr, mask) ((void *)((UINT_PTR)(addr) & ~(UINT_PTR)(mask)))
static const UINT_PTR page_mask = 0x3fff, granularity_mask = 0xffff;
#define container_of(p, t, f) ((t *)((char *)(p) - offsetof(t, f)))
#define RB_ENTRY_VALUE(e, t, f) container_of(e, t, f)
struct rb_entry { int unused; };
struct list { struct list *next, *prev; };
#define LIST_ENTRY(e, t, f) container_of(e, t, f)
#define LIST_FOR_EACH_ENTRY(elem, l, t, f) for ((elem) = LIST_ENTRY((l)->next, t, f); &(elem)->f != (l); (elem) = LIST_ENTRY((elem)->f.next, t, f))
struct file_view { struct rb_entry entry; void *base; size_t size; unsigned int protect, ios_flags; void *ios_owner; };
struct reserved_area { struct list entry; void *base; size_t size; unsigned int fex_only, thin_only, fixed_only; };
static struct list reserved_areas = { &reserved_areas, &reserved_areas };
typedef struct { struct { void *UniqueProcess, *UniqueThread; } ClientId; } TEB;
static TEB *NtCurrentTeb( void ) { return NULL; }
static int virtual_mutex;
static void server_enter_uninterrupted_section( int *m, sigset_t *s ) { (void)s; (*m)++; }
static void server_leave_uninterrupted_section( int *m, sigset_t *s ) { (void)s; (*m)--; }

/* the model: views sorted by base, host regions, PEBs */
#define NV 512
static struct file_view *views[NV]; static int nviews;
static struct { uint64_t b, e; } host[64]; static int nhost;
static void *cur_peb, *live[8]; static int nlive, decommits;
static void *host_addr_space_limit = (void *)0x8000000000ULL;
static ULONG_PTR model_floor = 0x7038000000ULL;   /* ios_usable_va_floor before the JIT pool is known */
static unsigned long long ios_layerkit_lo, ios_layerkit_hi;
static int ios_layerkit_enforce = 1;
static inline int ios_in_layerkit( unsigned long long a, size_t size ) { return ios_layerkit_enforce && ios_layerkit_hi && a + size > ios_layerkit_lo && a < ios_layerkit_hi; }
#define ios_usable_va_floor (model_floor)
static void *ios_jit_current_peb( void ) { return cur_peb; }
int ios_peb_is_live_child( const void *peb ) { int i; for (i = 0; i < nlive; i++) if (live[i] == peb) return 1; return 0; }
static int over( uint64_t b, uint64_t e, uint64_t b2, uint64_t e2 ) { return b < e2 && b2 < e; }
static struct file_view *add_view( uint64_t b, uint64_t s, void *owner, unsigned prot )
{
    struct file_view *v = calloc( 1, sizeof(*v) ); int i, j;
    v->base = (void *)b; v->size = s; v->ios_owner = owner; v->protect = prot;
    for (i = 0; i < nviews && (uint64_t)views[i]->base < b; i++) ;
    for (j = nviews; j > i; j--) views[j] = views[j - 1];
    views[i] = v; nviews++;
    return v;
}
static struct file_view *find_view( const void *addr, size_t size )
{
    int i; uint64_t a = (uint64_t)addr, e = a + (size ? size : 1);
    for (i = 0; i < nviews; i++) { uint64_t b = (uint64_t)views[i]->base; if (b <= a && e <= b + views[i]->size) return views[i]; }
    return NULL;
}
static struct file_view *find_view_range( const void *addr, size_t size )
{
    int i; for (i = 0; i < nviews; i++) if (over( (uint64_t)addr, (uint64_t)addr + size, (uint64_t)views[i]->base, (uint64_t)views[i]->base + views[i]->size )) return views[i];
    return NULL;
}
static struct file_view *ios_lowest_view_in( char *lo, char *hi ) { return find_view_range( lo, hi - lo ); }
static struct rb_entry *rb_next( struct rb_entry *e )
{
    int i; for (i = 0; i < nviews - 1; i++) if (&views[i]->entry == e) return &views[i + 1]->entry;
    return NULL;
}
static int host_busy( uint64_t b, uint64_t e ) { int i; for (i = 0; i < nhost; i++) if (over( b, e, host[i].b, host[i].e )) return 1; return 0; }
static NTSTATUS map_fixed_area( void *base, size_t size, int prot )
{
    (void)prot;
    if (find_view_range( base, size ) || host_busy( (uint64_t)base, (uint64_t)base + size )) return STATUS_CONFLICTING_ADDRESSES;
    return STATUS_SUCCESS;
}
static NTSTATUS allocate_virtual_memory( void **ret, SIZE_T *size_ptr, ULONG type, ULONG protect, ULONG_PTR ll, ULONG_PTR lh, ULONG_PTR al, ULONG at )
{
    (void)protect; (void)ll; (void)lh; (void)al; (void)at;
    if (!*ret || type != MEM_RESERVE) { fprintf( stderr, "model: unexpected allocate_virtual_memory\n" ); abort(); }
    if (map_fixed_area( *ret, *size_ptr, 0 )) return STATUS_CONFLICTING_ADDRESSES;
    add_view( (uint64_t)*ret, *size_ptr, cur_peb, 0 );
    return STATUS_SUCCESS;
}
static int alloc_pages_vprot( const void *a, size_t s ) { (void)a; (void)s; return 1; }
static void unmap_area( void *a, size_t s ) { (void)a; (void)s; }
static void unregister_view( struct file_view *v ) { (void)v; }
static void register_view( struct file_view *v ) { (void)v; }
static void set_page_vprot( const void *a, size_t s, BYTE p ) { (void)a; (void)s; (void)p; }
static int is_view_valloc( const struct file_view *v ) { return !(v->protect & (SEC_FILE | SEC_RESERVE | SEC_COMMIT)); }
static void ios_va_regions( void *addr, size_t len, char *buf, size_t cap ) { snprintf( buf, cap, "kernel regions at %p+0x%zx", addr, len ); }
static void *anon_mmap_tryfixed( void *start, size_t size, int prot, int flags )
{ (void)prot; (void)flags; if (host_busy( (uint64_t)start, (uint64_t)start + size )) return MAP_FAILED; return start; }
static void *anon_mmap_fixed( void *start, size_t size, int prot, int flags ) { (void)size; (void)prot; (void)flags; return start; }
static int model_munmap( void *a, size_t s ) { (void)a; (void)s; return 0; }
#define munmap model_munmap
static int mmap_add_thin_reserved_area( void *addr, SIZE_T size )
{
    struct reserved_area *a = calloc( 1, sizeof(*a) );
    a->base = addr; a->size = size; a->thin_only = 1;
    a->entry.next = &reserved_areas; a->entry.prev = reserved_areas.prev; reserved_areas.prev->next = &a->entry; reserved_areas.prev = &a->entry;
    return 1;
}
static NTSTATUS decommit_pages( struct file_view *v, char *b, size_t s ) { (void)v; (void)b; (void)s; decommits++; return 0; }
static void *find_reserved_free_area_outside_preloader( void *start, void *end, size_t size, int top_down, size_t align_mask )
{
    uint64_t a = ((uint64_t)end - size) & ~(uint64_t)align_mask;
    (void)top_down;
    for (; a >= (uint64_t)start; a -= align_mask + 1) if (!find_view_range( (void *)a, size )) return (void *)a;
    return NULL;
}
static kern_return_t model_vm_region( vm_map_t t, mach_vm_address_t *a, mach_vm_size_t *s, vm_region_flavor_t f, vm_region_info_t i,
                                      mach_msg_type_number_t *c, mach_port_t *o )
{
    int k, best = -1;
    (void)t; (void)f; (void)i; (void)c; (void)o;
    for (k = 0; k < nhost; k++) if (host[k].e > *a && (best < 0 || host[k].b < host[best].b)) best = k;
    if (best < 0) return KERN_INVALID_ADDRESS;
    *a = host[best].b; *s = host[best].e - host[best].b;
    return KERN_SUCCESS;
}
#define mach_vm_region model_vm_region

@TOP@
@BLOCK@

#define GB (1ULL << 30)
#define MB (1ULL << 20)
static unsigned long long vsize( uint64_t a ) { struct file_view *v = find_view( (void *)a, 0 ); return v ? (unsigned long long)v->size >> 20 : 0; }

int main( int argc, char **argv )
{
    const char *what = argc > 1 ? argv[1] : "";
    struct ios_comb_iv iv[4];
    uint64_t m;

    if (!strcmp( what, "pure" ))
    {
        printf( "head %llu %llu %llu %llu %llu\n", ios_comb_head_bytes( 0 ) >> 20, ios_comb_head_bytes( 10 ) >> 20, ios_comb_head_bytes( 300 ) >> 20,
                ios_comb_head_bytes( 5000 ) >> 20, ios_comb_head_bytes( 512 ) >> 20 );
        printf( "pools %u %u %u %u\n", ios_comb_pools( 0 ), ios_comb_pools( 3 ), ios_comb_pools( 40 ), ios_comb_pools( 99 ) );
        printf( "arena %llu %llu %llu %llu\n", ios_comb_arena_bytes( 0 ) >> 20, ios_comb_arena_bytes( 100 ) >> 20, ios_comb_arena_bytes( 9000 ) >> 20,
                ios_comb_arena_bytes( 99999 ) >> 20 );
        /* the iPhone's band, free: the floor itself */
        printf( "plan-free 0x%llx 0x%llx\n", (unsigned long long)ios_comb_plan( iv, 0, 0x7018000000ULL, 0x7c40000000ULL, 0, 48, 256 * MB, &m ), (unsigned long long)m );
        /* a view across head 8's place moves the comb by 64 MB */
        iv[0].base = 0x7218000000ULL; iv[0].end = 0x7218010000ULL;
        printf( "plan-moved 0x%llx 0x%llx\n", (unsigned long long)ios_comb_plan( iv, 1, 0x7018000000ULL, 0x7c40000000ULL, 0, 48, 256 * MB, &m ), (unsigned long long)m );
        /* the 8 GB cage holdback takes heads 8 to 15 wherever the comb goes: the lowest base, those heads missing */
        iv[0].base = 0x7200000000ULL; iv[0].end = 0x73ffff0000ULL;
        printf( "plan-cage 0x%llx 0x%llx\n", (unsigned long long)ios_comb_plan( iv, 1, 0x7018000000ULL, 0x7c40000000ULL, 0, 48, 256 * MB, &m ), (unsigned long long)m );
        /* the arena at its usual place (0x7c00000000): a 48 GB block from the floor does not end below it */
        printf( "plan-short 0x%llx\n", (unsigned long long)ios_comb_plan( iv, 0, 0x7018000000ULL, 0x7c00000000ULL, 0, 48, 256 * MB, &m ) );
        /* every head busy: no comb */
        iv[0].base = 0x7000000000ULL; iv[0].end = 0x7c40000000ULL;
        printf( "plan-full 0x%llx\n", (unsigned long long)ios_comb_plan( iv, 1, 0x7018000000ULL, 0x7c40000000ULL, 0, 48, 256 * MB, &m ) );
        /* a base asked for: taken as it is, refused below the floor or unaligned */
        printf( "plan-want 0x%llx 0x%llx 0x%llx\n", (unsigned long long)ios_comb_plan( iv, 0, 0x7018000000ULL, 0x7c40000000ULL, 0x7020000000ULL, 48, 256 * MB, &m ),
                (unsigned long long)ios_comb_plan( iv, 0, 0x7018000000ULL, 0x7c40000000ULL, 0x7010000000ULL, 48, 256 * MB, &m ),
                (unsigned long long)ios_comb_plan( iv, 0, 0x7018000000ULL, 0x7c40000000ULL, 0x7020001000ULL, 48, 256 * MB, &m ) );
        printf( "pool %d %d %d %d %d\n", ios_comb_pool_of( 0x7018000000ULL, 48, 0x7017ffffffULL ), ios_comb_pool_of( 0x7018000000ULL, 48, 0x7018000000ULL ),
                ios_comb_pool_of( 0x7018000000ULL, 48, 0x7018000000ULL + GB - 1 ), ios_comb_pool_of( 0x7018000000ULL, 48, 0x7018000000ULL + 47 * GB + 5 ),
                ios_comb_pool_of( 0x7018000000ULL, 48, 0x7018000000ULL + 48 * GB ) );
        printf( "cap 0x%llx 0x%llx 0x%llx\n", (unsigned long long)ios_comb_pool_cap( 0x7018000000ULL, 0, 0x7c40000000ULL ),
                (unsigned long long)ios_comb_pool_cap( 0x7018000000ULL, 47, 0x7c40000000ULL ), (unsigned long long)ios_comb_pool_cap( 0x7018000000ULL, 47, 0x7c00000000ULL ) );
        printf( "arena-at 0x%llx\n", (unsigned long long)IOS_COMB_ARENA_AT );
        printf( "grow %llu %llu %llu %llu %llu\n", ios_comb_grow_to( 0x7000000000ULL, 0x7000000000ULL + 300 * MB, 0x7040000000ULL, 64 * MB ) >> 20,
                ios_comb_grow_to( 0x7000000000ULL, 0x7000000000ULL + 300 * MB + 4096, 0x7040000000ULL, 0x10000 ) >> 16,
                ios_comb_grow_to( 0x7000000000ULL, 0x7000000000ULL + 1000 * MB, 0x7040000000ULL, 64 * MB ) >> 20,
                ios_comb_grow_to( 0x7000000000ULL, 0x7040000001ULL, 0x7040000000ULL, 64 * MB ),
                ios_comb_grow_to( 0x7000000000ULL, 0x7000000000ULL, 0x7040000000ULL, 64 * MB ) );
        printf( "fits %d %d %d %d\n", ios_comb_fits( 48 * GB, 48 ), ios_comb_fits( 16 * GB, 48 ), ios_comb_fits( 15 * GB, 48 ), ios_comb_fits( 48 * GB + 1, 48 ) );
        printf( "class %d %d %d %d %d %d %d\n",
                ios_comb_commit_class( 0x7018000000ULL, 48, 0x7c00000000ULL, 0x7018000000ULL, 0x7018010000ULL, 0x7028000000ULL, 0 ),
                ios_comb_commit_class( 0x7018000000ULL, 48, 0x7c00000000ULL, 0x7028000000ULL, 0x7028010000ULL, 0x7028000000ULL, 0 ),
                ios_comb_commit_class( 0x7018000000ULL, 48, 0x7c00000000ULL, 0x7030000000ULL, 0x7030010000ULL, 0x7028000000ULL, 1 ),
                ios_comb_commit_class( 0x7018000000ULL, 48, 0x7c00000000ULL, 0x7030000000ULL, 0x7030010000ULL, 0x7028000000ULL, 2 ),
                ios_comb_commit_class( 0x7018000000ULL, 48, 0x7c00000000ULL, 0x7018000000ULL + 47 * GB + 700 * MB, 0x7018000000ULL + 47 * GB + 701 * MB, 0, 0 ),
                ios_comb_commit_class( 0x7018000000ULL, 48, 0x7c00000000ULL, 0x7010000000ULL, 0x7010010000ULL, 0, 0 ),
                ios_comb_commit_class( 0x7018000000ULL, 48, 0x7c00000000ULL, 0x7058000000ULL, 0x7058010000ULL, 0, 0 ) );
        printf( "top %llu %llu %llu\n", ios_comb_top_size( 0x7e00000000ULL, 0x8000000000ULL ) >> 20, ios_comb_top_size( 0x7e00000000ULL, 0x7e30000000ULL ) >> 20,
                ios_comb_top_size( 0x7e00000000ULL, 0x7d00000000ULL ) );
        printf( "keep %d %d %d %d\n", ios_comb_keepout_wants( (void *)1, (void *)1, 1, 0 ), ios_comb_keepout_wants( (void *)1, (void *)2, 1, 0 ),
                ios_comb_keepout_wants( (void *)1, (void *)1, 0, 0 ), ios_comb_keepout_wants( (void *)1, (void *)1, 1, 1 ) );
        return 0;
    }
    if (!strcmp( what, "glue" ))
    {
        void *P1 = (void *)0x1111, *P2 = (void *)0x2222, *P3 = (void *)0x3333, *ret = NULL, *k;
        SIZE_T sz = 48 * GB;
        NTSTATUS st = 0;
        uint64_t base, p3, p5, p7, p47;
        int r;

        host[nhost].b = 0x7000000000ULL; host[nhost++].e = 0x7018000000ULL;   /* the JIT pool's alias */
        host[nhost].b = 0x7c40000000ULL; host[nhost++].e = 0x7e40000000ULL;   /* the arena, moved up and made smaller */
        add_view( 0x7238000000ULL, 0x10000, NULL, 0 );                       /* across head 8's place at the floor */
        ios_comb_boot( 0x7c40000000ULL, 0x7e40000000ULL );
        base = ios_comb.base;
        printf( "boot base=0x%llx keep=0x%llx..0x%llx heads=%d\n", (unsigned long long)base, (unsigned long long)ios_comb.keep_lo,
                (unsigned long long)ios_comb.keep_hi, nviews - 1 );
        cur_peb = P1; live[nlive++] = P1;
        sz = 15 * GB;
        printf( "take-small %d\n", ios_comb_take( &ret, &sz, &st ) );
        sz = 48 * GB;
        r = ios_comb_take( &ret, &sz, &st );
        printf( "take %d ret=0x%llx size=%llu st=%x owner=%d\n", r, (unsigned long long)(uintptr_t)ret, (unsigned long long)(sz >> 30), st, ios_comb.owner == P1 );
        st = 0;
        printf( "pass %d hw0=%llu\n", ios_comb_commit( (void *)(base + 0x10000), 0x10000, &st ), (unsigned long long)ios_comb.hw[0] );
        p3 = base + 3 * GB;
        r = ios_comb_commit( (void *)(p3 + 300 * MB), 0x10000, &st );
        printf( "grow %d pool3=%llu hw3=%llu\n", r, vsize( p3 ), (unsigned long long)(ios_comb.hw[3] >> 20) );
        p5 = base + 5 * GB;
        add_view( p5 + 400 * MB, MB, P2, 0 );                                /* another program's view in pool 5's way */
        r = ios_comb_commit( (void *)(p5 + 399 * MB), 0x10000, &st );
        printf( "grow-exact %d pool5=0x%llx\n", r, (unsigned long long)find_view( (void *)p5, 0 )->size );
        st = 0;
        r = ios_comb_commit( (void *)(p5 + 400 * MB), 0x10000, &st );
        printf( "foreign %d st=%x\n", r, st );
        st = 0;
        p7 = base + 7 * GB;
        add_view( p7 + 600 * MB, 2 * MB, P1, 0 );                            /* a heap of the program's own */
        printf( "own %d st=%x\n", ios_comb_commit( (void *)(p7 + 600 * MB + 0x4000), 0x4000, &st ), st );
        p47 = base + 47 * GB;
        r = ios_comb_commit( (void *)(p47 + GB - MB), 0x200000, &st );
        printf( "past %d st=%x cap=0x%llx\n", r, st, (unsigned long long)ios_comb_pool_cap( base, 47, ios_comb.top ) );
        st = 0;
        cur_peb = P2;
        printf( "other %d\n", ios_comb_commit( (void *)(p3 + 900 * MB), 0x10000, &st ) );
        k = ios_comb_keepout_place( 0x100000, 0, 3, 0xffff, 0 );
        printf( "keep-other %d\n", k != NULL );
        cur_peb = P1;
        k = ios_comb_keepout_place( 0x100000, 0, 3, 0xffff, 0 );
        printf( "keep %d in=%d\n", k != NULL, k && (uint64_t)k >= ios_comb.keep_lo && (uint64_t)k + 0x100000 <= ios_comb.keep_hi );
        printf( "keep-image %d keep-limited %d\n", ios_comb_keepout_place( 0x100000, SEC_IMAGE | SEC_FILE, 3, 0xffff, 0 ) != NULL,
                ios_comb_keepout_place( 0x100000, 0, 3, 0xffff, 1 ) != NULL );
        ios_comb_note_view( (void *)(p3 + 800 * MB), 0x10000, 0 );
        ios_comb_note_view( (void *)(p3 + 800 * MB), 0x10000, SEC_IMAGE | SEC_FILE );
        printf( "leaks %u\n", ios_comb.leaks );
        cur_peb = P3; live[nlive++] = P3;
        ret = NULL; sz = 48 * GB;
        printf( "take-second %d\n", ios_comb_take( &ret, &sz, &st ) );
        cur_peb = P1;
        printf( "take-again %d\n", ios_comb_take( &ret, &sz, &st ) );
        ios_comb_report( "test" );
        ios_comb_owner_gone( P2 );
        printf( "gone-other owner=%d\n", ios_comb.owner == P1 );
        nlive = 0;
        ios_comb_owner_gone( P1 );
        printf( "gone owner=%d decommits=%d pool3=%llu\n", ios_comb.owner != NULL, decommits, vsize( p3 ) );
        cur_peb = P3;
        ret = NULL; sz = 40 * GB;
        r = ios_comb_take( &ret, &sz, &st );
        printf( "take-after %d ret=0x%llx owner=%d hw3=%llu mutex=%d\n", r, (unsigned long long)(uintptr_t)ret, ios_comb.owner == P3,
                (unsigned long long)ios_comb.hw[3], virtual_mutex );
        return 0;
    }
    if (!strcmp( what, "off" ))
    {
        host[nhost].b = 0x7c00000000ULL; host[nhost++].e = 0x7e00000000ULL;
        ios_comb_boot( 0x7c00000000ULL, 0x7e00000000ULL );
        printf( "off base=0x%llx views=%d keep=0x%llx\n", (unsigned long long)ios_comb.base, nviews, (unsigned long long)ios_comb.keep_lo );
        return 0;
    }
    if (!strcmp( what, "layerkit" ))
    {
        void *P1 = (void *)0x1111, *ret = NULL;
        SIZE_T sz = 48 * GB;
        NTSTATUS st = 0;
        int r;

        ios_layerkit_lo = 0x7420000000ULL; ios_layerkit_hi = 0x7680000000ULL;   /* CoreAnimation's range inside the band */
        host[nhost].b = 0x7c40000000ULL; host[nhost++].e = 0x7e40000000ULL;
        ios_comb_boot( 0x7c40000000ULL, 0x7e40000000ULL );
        printf( "lk-boot base=0x%llx heads=%d pool16=%llu pool15=%llu\n", (unsigned long long)ios_comb.base, nviews, vsize( ios_comb.base + 16 * GB ),
                vsize( ios_comb.base + 15 * GB ) );
        cur_peb = P1;
        ios_comb_take( &ret, &sz, &st );
        r = ios_comb_commit( (void *)(ios_comb.base + 16 * GB), 0x10000, &st );
        printf( "lk-commit %d st=%x\n", r, st );
        st = 0;
        r = ios_comb_commit( (void *)(ios_comb.base + 15 * GB + 700 * MB), 0x10000, &st );   /* pool 15 may not grow into the range at +640 MB */
        printf( "lk-grow %d st=%x pool15=%llu\n", r, st, vsize( ios_comb.base + 15 * GB ) );
        return 0;
    }
    if (!strcmp( what, "layerkit-top" ))
    {
        ios_layerkit_lo = 0x7f00000000ULL; ios_layerkit_hi = 0x7f80000000ULL;   /* CoreAnimation's range above the arena */
        host[nhost].b = 0x7c40000000ULL; host[nhost++].e = 0x7e40000000ULL;
        ios_comb_boot( 0x7c40000000ULL, 0x7e40000000ULL );
        printf( "lkt keep=0x%llx..0x%llx\n", (unsigned long long)ios_comb.keep_lo, (unsigned long long)ios_comb.keep_hi );
        return 0;
    }
    if (!strcmp( what, "layerkit-huge" ))
    {
        ios_layerkit_lo = 0x12a000000ULL; ios_layerkit_hi = 0x7807000000ULL;   /* a measurement from a real phone: the whole band */
        host[nhost].b = 0x7c40000000ULL; host[nhost++].e = 0x7e40000000ULL;
        ios_comb_boot( 0x7c40000000ULL, 0x7e40000000ULL );
        printf( "lkh base=0x%llx heads=%d\n", (unsigned long long)ios_comb.base, nviews );
        return 0;
    }
    if (!strcmp( what, "blocked" ))
    {
        add_view( 0x7018000000ULL, 0xbe8000000ULL, NULL, 0 );   /* the whole band taken */
        ios_comb_boot( 0x7c00000000ULL, 0x7e00000000ULL );
        printf( "blocked base=0x%llx keep=0x%llx\n", (unsigned long long)ios_comb.base, (unsigned long long)ios_comb.keep_lo );
        return 0;
    }
    return 2;
}
'''
harness = harness.replace("@TOP@", top).replace("@BLOCK@", block)
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    (t / "t.c").write_text(harness)
    exe = t / "t"
    r = subprocess.run([cc, "-std=gnu11", "-O1", "-g", "-fsanitize=address,undefined", "-Wall", "-Wno-unused-function", "-Wno-unused-variable",
                        "-Wno-unused-parameter", "-I", str(R / "build"), "-I", str(R / "build/ntdll-unix"), "-o", str(exe), str(t / "t.c")],
                       capture_output=True, text=True)
    check("ios_comb.h and the production glue compile on the host (ASAN/UBSAN)", r.returncode == 0, r.stderr[-3000:])
    if r.returncode == 0:
        env0 = {k: v for k, v in os.environ.items() if not k.startswith("MADEIRA_")}

        def run(arg, cfg):
            docs = t / "docs"
            docs.mkdir(exist_ok=True)
            (docs / "bcd.cfg").write_text(cfg)
            p = subprocess.run([str(exe), arg], capture_output=True, text=True, env=dict(env0, MADEIRA_DOCS_DIR=str(docs)))
            return p.returncode, dict(line.split(" ", 1) for line in p.stdout.splitlines() if " " in line), p.stderr

        rc, o, err = run("pure", "")
        check("pure: the run ends cleanly", rc == 0, err[-2000:])
        check("head-mb: default 256, at least 64, steps of 64, at most 1024", o.get("head") == "256 64 256 1024 512", o.get("head"))
        check("pools: default 48, 8 to 64", o.get("pools") == "48 8 40 64", o.get("pools"))
        check("arena-mb: default 8192, 2048 to 15360, whole GB", o.get("arena") == "8192 2048 8192 15360", o.get("arena"))
        check("a free band: the comb starts at the floor, all 48 heads", o.get("plan-free") == "0x7018000000 0xffffffffffff", o.get("plan-free"))
        check("a view across head 8's place moves the comb by 64 MB", o.get("plan-moved") == "0x701c000000 0xffffffffffff", o.get("plan-moved"))
        check("the 8 GB cage holdback costs heads 8 to 15 at every base", o.get("plan-cage") == "0x7018000000 0xffffffff00ff", o.get("plan-cage"))
        check("with the arena at its usual place the block does not fit", o.get("plan-short") == "0x0", o.get("plan-short"))
        check("no free head anywhere: no comb", o.get("plan-full") == "0x0", o.get("plan-full"))
        check("a base asked for is taken as it is, refused below the floor or unaligned", o.get("plan-want") == "0x7020000000 0x0 0x0", o.get("plan-want"))
        check("pool of an address: below, first, last byte of pool 0, pool 47, past the block", o.get("pool") == "-1 0 0 47 -1", o.get("pool"))
        check("a pool grows to its end, never past the top of the band", o.get("cap") == "0x7058000000 0x7c18000000 0x7c00000000", o.get("cap"))
        check("the arena starts at 0x7c40000000 while the comb is on", o.get("arena-at") == "0x7c40000000", o.get("arena-at"))
        check("growth sizes: 64 MB steps, 64 KB steps, the cap, past the cap, not after the start", o.get("grow") == "320 4801 1024 0 0", o.get("grow"))
        check("the request filter: 16 to 48 GB", o.get("fits") == "1 1 0 0", o.get("fits"))
        check("commit classes: pass, grow, own, foreign, past, outside, grow without a view",
              o.get("class") == "%d %d %d %d %d %d %d" % (0, 1, 2, 3, 4, 5, 1), o.get("class"))
        check("keep-out area size: 64 MB steps, at least 1 GB", o.get("top") == "8192 0 0", o.get("top"))
        check("keep-out: only the holder's own memory without limits", o.get("keep") == "1 0 0 0", o.get("keep"))

        rc, o, err = run("glue", "oversize-comb = 1\noversize-trace = 1\n")
        check("glue: the run ends cleanly", rc == 0, err[-3000:])
        check("boot: 48 heads from 0x703c000000 (a view moved it), keep-out area above the arena",
              o.get("boot") == "base=0x703c000000 keep=0x7e40000000..0x8000000000 heads=48", o.get("boot"))
        check("boot: the log names the comb", "[comb] base 0x703c000000: 48 of 48 pool heads of 256 MB held" in err, err[:600])
        check("a 15 GB reserve is not the block", o.get("take-small") == "0")
        check("the 48 GB block gets the comb", o.get("take") == "1 ret=0x703c000000 size=48 st=0 owner=1", o.get("take"))
        check("a commit in a head passes and is counted", o.get("pass") == "0 hw0=131072", o.get("pass"))
        check("a commit past pool 3's head grows its view to 320 MB", o.get("grow") == "0 pool3=320 hw3=300", o.get("grow"))
        check("growth stops short of another program's view (64 KB steps)", o.get("grow-exact") == "0 pool5=0x18f10000", o.get("grow-exact"))
        check("a commit where another program's view is: STATUS_NO_MEMORY", o.get("foreign") == "1 st=c0000017", o.get("foreign"))
        check("the refusal names the occupant", "REFUSED #1 (OCCUPIED)" in err and "of program 0x2222" in err, err[-1500:])
        check("a commit in a view of the program's own passes", o.get("own") == "0 st=0", o.get("own"))
        check("a commit past a pool's end is refused", o.get("past") == "1 st=c0000017 cap=0x7c3c000000", o.get("past"))
        check("another program's commit is not the comb's", o.get("other") == "0")
        check("another program's memory does not go to the keep-out area", o.get("keep-other") == "0")
        check("the holder's own memory goes to the keep-out area", o.get("keep") == "1 in=1", o.get("keep"))
        check("images and limited requests do not", o.get("keep-image") == "0 keep-limited 0", o.get("keep-image"))
        check("the holder's own memory inside the comb is a leak line; an image is not", o.get("leaks") == "1" and "KEEP-OUT LEAK #1" in err, o.get("leaks"))
        check("a second program's block does not get the comb", o.get("take-second") == "0")
        check("the holder's second block does not get it either", o.get("take-again") == "0")
        check("trace: the highest commit of every pool", "[comb-hw] (test) highest commit in each pool, MB from its start: 0 0 0 300 0 399 0 0 " in err, err[-800:])
        check("another program's end leaves the holder", o.get("gone-other") == "owner=1")
        check("the holder's end lets the comb go: 48 views decommitted, kept at their size", o.get("gone") == "owner=0 decommits=48 pool3=320", o.get("gone"))
        check("the next block gets the comb, counts start again, no lock is left held",
              o.get("take-after") == "1 ret=0x703c000000 owner=1 hw3=0 mutex=0", o.get("take-after"))

        rc, o, err = run("layerkit", "oversize-comb = 1\n")
        check("CoreAnimation's range: the base with the most free heads, 16 to 24 not held", rc == 0 and o.get("lk-boot") == "base=0x7040000000 heads=39 pool16=0 pool15=256",
              (o.get("lk-boot"), err[-800:]))
        check("a pool whose head lies in CoreAnimation's range gets no view there", o.get("lk-commit") == "1 st=c0000017", o.get("lk-commit"))
        check("a pool does not grow into CoreAnimation's range", o.get("lk-grow") == "1 st=c0000017 pool15=256", o.get("lk-grow"))
        rc, o, err = run("layerkit-top", "oversize-comb = 1\n")
        check("the keep-out area stops below CoreAnimation's range", rc == 0 and o.get("lkt") == "keep=0x7e40000000..0x7f00000000", (o.get("lkt"), err[-500:]))

        rc, o, err = run("layerkit-huge", "oversize-comb = 1\n")
        check("a CoreAnimation range that spans the whole band (measured so on a real phone) is not a real one: all 48 heads",
              rc == 0 and o.get("lkh") == "base=0x7038000000 heads=48", (o.get("lkh"), err[-500:]))

        rc, o, err = run("off", "oversize-trace = 1\n")
        check("without the key nothing is held", rc == 0 and o.get("off") == "base=0x0 views=0 keep=0x0", (o.get("off"), err[-500:]))
        rc, o, err = run("blocked", "oversize-comb = 1\n")
        check("a band with no room: no comb, no keep-out area, a line says so",
              rc == 0 and o.get("blocked") == "base=0x0 keep=0x0" and "[comb] NO COMB" in err, (o.get("blocked"), err[-500:]))

print("PASS" if ok else "FAIL")
raise SystemExit(0 if ok else 1)
