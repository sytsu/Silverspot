/* SPDX-License-Identifier: GPL-3.0-only
 *
 * Silverspot (2026-12-20) [comb] (bcd.cfg oversize-comb = 1, default off): the decisions of virtual_ios.c's "comb", as pure functions so
 * tests/host/check-oversize-comb.py can compile this header on the host and run them.
 *
 * WHY: Unreal Engine 5's small-block allocator (MallocBinned3) reserves one block of 48 x 1 GB at start (MEM_RESERVE, no address: one
 * 1 GB pool per size class) and commits each pool from its own start upward. The address space this app can use on an iPhone is one
 * band of 48 GB, [0x7000000000, 0x7c00000000), below the emulator's arena, and part of it is taken before any program runs: 48 GB in
 * one piece never exists. oversize-reserve hands out a 15 GB real part, which leaves pools 15 to 47 with no memory at all, and the
 * game stops on its first allocation in one of them.
 *
 * WHAT: when the app starts, before any program runs, one HEAD view (PAGE_NOACCESS reserve, default 256 MB) at every 1 GB step from
 * the band's floor: the comb. The first unhinted reserve of 16 GB up to the comb's size is answered with the comb's base. A commit
 * past a pool's head grows that pool's view in place (64 MB steps, then 64 KB) when the address space after it is free, and is
 * refused with STATUS_NO_MEMORY and a line that names the occupant when it is not. The space between heads stays free for
 * everything else.
 *
 * KEEP-OUT: the allocator takes every address inside its block for one of its pools (it frees by address), so memory the same
 * program gets from VirtualAlloc must never lie there: freed as a pool block, it corrupts the pool. While the comb is on, the
 * emulator's arena starts 1 GB higher, so that the whole block ends below it, and is made smaller (default 8 GB; it uses about
 * 2); the space this leaves at the top of the address map is held for the comb owner's own VirtualAlloc memory (and thread
 * stacks); nothing else may place there.
 */
#ifndef IOS_COMB_H
#define IOS_COMB_H

#include <stdint.h>

#define IOS_COMB_STRIDE      0x40000000ULL   /* 1 GB: one pool */
#define IOS_COMB_STEP        0x4000000ULL    /* 64 MB: the planner's step and the first growth step */
#define IOS_COMB_POOLS_MAX   64
#define IOS_COMB_MIN_REQUEST (16ULL << 30)   /* a smaller reserve is never the allocator's block */
#define IOS_COMB_ARENA_AT    0x7c40000000ULL /* the arena's start while the comb is on: a 48 GB block from a floor up to 0x7040000000 ends below it */

enum { IOS_COMB_PASS, IOS_COMB_GROW, IOS_COMB_OWN, IOS_COMB_FOREIGN, IOS_COMB_PAST, IOS_COMB_NOT_OURS };

struct ios_comb_iv { uint64_t base, end; };   /* an occupied range */

/* oversize-comb-head-mb: 64 to 1024, rounded down to 64 MB; 256 when unset or not above 0. */
static inline uint64_t ios_comb_head_bytes( long long mb )
{
    if (mb <= 0) mb = 256;
    if (mb < 64) mb = 64;
    if (mb > 1024) mb = 1024;
    return ((uint64_t)mb << 20) & ~(IOS_COMB_STEP - 1);
}

/* oversize-comb-pools: 8 to 64; 48 (Unreal Engine 5) when unset or not above 0. */
static inline unsigned ios_comb_pools( long long n )
{
    if (n <= 0) return 48;
    if (n < 8) return 8;
    return n > IOS_COMB_POOLS_MAX ? IOS_COMB_POOLS_MAX : (unsigned)n;
}

/* oversize-comb-arena-mb: the emulator arena's size while the comb is on, 2048 to 15360 (from IOS_COMB_ARENA_AT to 1 GB below the
 * end of the 16 GB window), rounded down to 1 GB; 8192 when unset. */
static inline uint64_t ios_comb_arena_bytes( long long mb )
{
    if (mb <= 0) mb = 8192;
    if (mb < 2048) mb = 2048;
    if (mb > 15360) mb = 15360;
    return ((uint64_t)mb << 20) & ~(IOS_COMB_STRIDE - 1);
}

static inline int ios_comb_busy( const struct ios_comb_iv *iv, unsigned n, uint64_t b, uint64_t e )
{
    unsigned i;

    for (i = 0; i < n; i++) if (iv[i].base < e && b < iv[i].end) return 1;
    return 0;
}

/* The comb's base, and in *free_mask the heads that are free there (bit i: head i). The candidates are `want` alone when it is not 0
 * (it must be 64 KB aligned and at or above lo), otherwise every 64 MB from lo while the whole block still ends at or below top. The
 * first candidate where every head is free wins; otherwise the one with the most free heads (the lowest of equals). 0: no candidate,
 * or not one free head. */
static inline uint64_t ios_comb_plan( const struct ios_comb_iv *iv, unsigned n, uint64_t lo, uint64_t top, uint64_t want,
                                      unsigned pools, uint64_t head, uint64_t *free_mask )
{
    uint64_t b, best = 0, best_mask = 0, all;
    int best_n = -1;

    *free_mask = 0;
    if (!pools || pools > IOS_COMB_POOLS_MAX || !head || head > IOS_COMB_STRIDE) return 0;
    if (want && ((want & 0xffff) || want < lo)) return 0;
    all = pools == 64 ? ~0ULL : (1ULL << pools) - 1;
    for (b = want ? want : (lo + IOS_COMB_STEP - 1) & ~(IOS_COMB_STEP - 1);
         b + (uint64_t)pools * IOS_COMB_STRIDE <= top; b += IOS_COMB_STEP)
    {
        uint64_t mask = 0;
        int cnt = 0;
        unsigned i;

        for (i = 0; i < pools; i++)
        {
            uint64_t hb = b + (uint64_t)i * IOS_COMB_STRIDE;

            if (!ios_comb_busy( iv, n, hb, hb + head )) { mask |= 1ULL << i; cnt++; }
        }
        if (cnt > best_n) { best_n = cnt; best = b; best_mask = mask; }
        if (mask == all || want) break;
    }
    if (best_n <= 0) return 0;   /* no head is free anywhere */
    *free_mask = best_mask;
    return best;
}

/* The pool an address belongs to, -1 outside the comb. */
static inline int ios_comb_pool_of( uint64_t base, unsigned pools, uint64_t addr )
{
    if (!base || addr < base || addr - base >= (uint64_t)pools * IOS_COMB_STRIDE) return -1;
    return (int)((addr - base) / IOS_COMB_STRIDE);
}

/* Where pool i may grow to: its end, or the top of the band when that is lower. */
static inline uint64_t ios_comb_pool_cap( uint64_t base, unsigned i, uint64_t top )
{
    uint64_t c = base + (uint64_t)(i + 1) * IOS_COMB_STRIDE;

    return c < top ? c : top;
}

/* The size a pool's view must have to reach e: from the pool's start, rounded up to step (a power of two), at most to cap.
 * 0 when e is not after the pool's start or is past cap. */
static inline uint64_t ios_comb_grow_to( uint64_t pool_base, uint64_t e, uint64_t cap, uint64_t step )
{
    uint64_t s;

    if (e <= pool_base || e > cap) return 0;
    s = (e - pool_base + step - 1) & ~(step - 1);
    return pool_base + s > cap ? cap - pool_base : s;
}

/* 1 when an unhinted reserve of `want` bytes is answered with the comb. */
static inline int ios_comb_fits( uint64_t want, unsigned pools )
{
    return want >= IOS_COMB_MIN_REQUEST && want <= (uint64_t)pools * IOS_COMB_STRIDE;
}

/* What a commit [a, e) by the comb's owner is. pv_end: the end of the pool's own view (0: it has none; the view starts at the
 * pool's start). cover: the other views in [max(a, pv_end), e): 0 none, 1 one view of the same program holds all of it, 2 any other
 * case. PASS: inside the pool's view. GROW: after it, or the pool has no view yet. OWN: wholly inside another view of the same
 * program (passed: its own heap, made before it held the comb). FOREIGN: anyone else's view is there (refused). PAST: beyond what
 * the pool may grow to (refused). NOT_OURS: outside the comb. */
static inline int ios_comb_commit_class( uint64_t base, unsigned pools, uint64_t top, uint64_t a, uint64_t e, uint64_t pv_end, int cover )
{
    int i = ios_comb_pool_of( base, pools, a );

    if (i < 0) return IOS_COMB_NOT_OURS;
    if (e > ios_comb_pool_cap( base, (unsigned)i, top )) return IOS_COMB_PAST;
    if (pv_end && e <= pv_end) return IOS_COMB_PASS;
    if (cover == 1) return IOS_COMB_OWN;
    if (cover) return IOS_COMB_FOREIGN;
    return IOS_COMB_GROW;
}

/* The keep-out area above the emulator's arena: from lo up to next (the first mapping above lo, or the end of the address map),
 * rounded down to 64 MB; 0 when less than 1 GB is left. */
static inline uint64_t ios_comb_top_size( uint64_t lo, uint64_t next )
{
    uint64_t s;

    if (next <= lo) return 0;
    s = (next - lo) & ~(IOS_COMB_STEP - 1);
    return s >= IOS_COMB_STRIDE ? s : 0;
}

/* 1 when a placement goes to the keep-out area first: the program that holds the comb, memory of its own (not an image or a file
 * view), no address limits. */
static inline int ios_comb_keepout_wants( const void *owner, const void *peb, int own_memory, int limited )
{
    return owner && peb == owner && own_memory && !limited;
}

#endif /* IOS_COMB_H */
