/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* Silverspot (2026-12-20): bcd.cfg ue-pool-mb, the part without Wine (virtual_ios.c: ios_ue_pool_patch; tests/host/check-ue-direct-pool.py).
 *
 * Unreal Engine 5's allocator (FMallocBinned3) reserves its small-block pools as one block: UE_MB3_SMALL_POOL_COUNT pools of
 * UE_MB3_MAX_MEMORY_PER_POOL_SIZE each, 48 x 1 GB = 48 GB on Windows, more than this address map holds in one piece. The pool size is no
 * single constant: MallocBinned3.h defines its shift as CountTrailingZeros(RoundUpToPowerOfTwo(1024 MB)), and MSVC does not fold the
 * bit-scan intrinsics, so each place that uses it loads (1 GB << 1) - 1 = 0x7fffffff, scans it with bsr (FloorLog2), shifts 1 by the
 * result and counts that value's trailing zeros with bsf or tzcnt. A player of one such game set each of the 12 loads in its program to
 * 0x3fffffff (512 MB pools, a 24 GB block) and the game ran. The engine itself builds for iOS with 512 MB pools, and a pool that runs out of
 * room hands its requests to the next larger one (MallocBinned3.cpp, MallocExternalSmall).
 *
 * A load here: `mov r32, 0x7fffffff` (b8+r, or 41 b8+r for r8d-r15d) whose register a bsr or lzcnt scans at most UE_POOL_BACK bytes later,
 * when a bsf or tzcnt follows that scan within UE_POOL_CTZ bytes. One load can feed several scans; it is listed once. */
#ifndef IOS_UE_POOL_H
#define IOS_UE_POOL_H

#include <stddef.h>

#define UE_POOL_BACK      4096   /* how far before a scan its load is looked for */
#define UE_POOL_CTZ       96     /* how far after the scan the trailing-zero count must come */
#define UE_POOL_MAX_SITES 64

/* The register (0-15) that the bsr or lzcnt whose 0f bd is at code[i] scans, or -1: a register operand only (ModRM mod 3), its high bit
 * from a REX prefix right before the 0f (REX.B). */
static int ue_pool_scan_src( const unsigned char *code, size_t size, size_t i )
{
    int rex;

    if (i + 3 > size || code[i] != 0x0f || code[i + 1] != 0xbd || (code[i + 2] & 0xc0) != 0xc0) return -1;
    rex = (i && (code[i - 1] & 0xf0) == 0x40) ? code[i - 1] : 0;
    return (code[i + 2] & 7) | ((rex & 1) << 3);
}

/* A bsf or tzcnt (0f bc) starts within UE_POOL_CTZ bytes after the scan at code[i]. */
static int ue_pool_ctz_follows( const unsigned char *code, size_t size, size_t i )
{
    size_t j, end = i + UE_POOL_CTZ < size ? i + UE_POOL_CTZ : size;

    for (j = i + 3; j + 1 < end; j++)
        if (code[j] == 0x0f && code[j + 1] == 0xbc) return 1;
    return 0;
}

/* The offset of the immediate of the nearest `mov reg32, 0x7fffffff` that ends at or before code[i] and starts at most UE_POOL_BACK bytes
 * before it, or (size_t)-1. The byte before b8+r is read as REX only for its B bit: r8d-r15d need it, eax-edi must not have it (a 0x48
 * there is as often the last byte of the instruction before, a stack offset, as a REX.W). */
static size_t ue_pool_load_before( const unsigned char *code, size_t i, int reg )
{
    unsigned char op = 0xb8 + (reg & 7);
    size_t q, lo = i > UE_POOL_BACK ? i - UE_POOL_BACK : 0;

    if (i < 5) return (size_t)-1;
    for (q = i - 5;; q--)
    {
        if (code[q] == op && code[q + 1] == 0xff && code[q + 2] == 0xff && code[q + 3] == 0xff && code[q + 4] == 0x7f)
        {
            int rex_b = q && (code[q - 1] & 0xf1) == 0x41;

            if (rex_b == (reg >= 8)) return q + 1;
        }
        if (q == lo) break;
    }
    return (size_t)-1;
}

/* The loads in `code` (offsets of their immediates), the first `cap` of them stored in `sites`; returns how many were found. */
static size_t ue_pool_find( const unsigned char *code, size_t size, size_t *sites, size_t cap )
{
    size_t i, k, n = 0;

    for (i = 0; i + 3 <= size; i++)
    {
        size_t at;
        int reg;

        if (code[i] != 0x0f || code[i + 1] != 0xbd) continue;
        if ((reg = ue_pool_scan_src( code, size, i )) < 0 || !ue_pool_ctz_follows( code, size, i )) continue;
        if ((at = ue_pool_load_before( code, i, reg )) == (size_t)-1) continue;
        for (k = 0; k < n && k < cap; k++)
            if (sites[k] == at) break;
        if (k < n && k < cap) continue;
        if (n < cap) sites[n] = at;
        n++;
    }
    return n;
}

/* The block size, pools x pool size with 48 pools: `lea r64, [x + x*2]` then `shl r64, 4` on the same register, starting within 4 KB after
 * code[at]. Logged only, as a sign that the loads belong to the allocator's start (upstream's build had two such pairs in it). */
static int ue_pool_x48_after( const unsigned char *code, size_t size, size_t at )
{
    size_t j, end = at + 4096 < size ? at + 4096 : size;

    for (j = at; j + 8 <= end; j++)
    {
        const unsigned char *p = code + j;

        if ((p[0] & 0xfa) != 0x48 || p[1] != 0x8d || (p[2] & 0xc7) != 0x04 || (p[3] >> 6) != 1 || ((p[3] >> 3) & 7) != (p[3] & 7)) continue;
        if ((p[4] & 0xfe) != 0x48 || p[5] != 0xc1 || (p[6] & 0xf8) != 0xe0 || p[7] != 0x04) continue;
        if ((((p[0] >> 2) & 1) << 3 | ((p[2] >> 3) & 7)) == (((p[4] & 1) << 3) | (p[6] & 7))) return 1;
    }
    return 0;
}

/* The immediate that sets `mb` MB pools: (mb MB << 1) - 1, for 128 to 512 MB in powers of two; 0 for any other value. */
static unsigned int ue_pool_imm( long long mb )
{
    if (mb != 128 && mb != 256 && mb != 512) return 0;
    return ((unsigned int)mb << 21) - 1;
}

#endif /* IOS_UE_POOL_H */
