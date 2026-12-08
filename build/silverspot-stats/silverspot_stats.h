/* SPDX-License-Identifier: GPL-3.0-only */
/* Silverspot (2026-12-06): the start's counters, shared by every part of the engine that runs in the app's one process (roadmap M1).
 *
 * The app owns one page of these (app/Madeira/SilverspotStats.c) and puts its address in the environment as SILVERSPOT_STATS
 * ("0x..." hex) before Wine starts. FEX (xtajit64.dll / xtajit.dll, tools/patch-fex-ios-stats.py), winemetal
 * (tools/patch-winemetal-pipeline-count.py) and DXMT's d3d11 (tools/patch-d3d11-src-silverspot-stats.py) read the variable once,
 * check the magic and the version, and add to the fields with relaxed atomics. Nothing waits and nothing allocates: a missing or
 * wrong variable leaves every writer silent.
 *
 * Times are in CNTVCT_EL0 ticks (the counter mach_absolute_time is made from, same rate): the app converts with one offset.
 * The event ring holds the intervals that can stall a frame (a block translated, a pipeline compiled, a shader converted) so the app
 * can say which one overlapped a slow frame. A slot is {start, end | kind << 60}; a reader skips a slot whose end is not after start.
 * This file is copied as-is into FEX and DXMT at build time; it must stay plain C that C++ also takes. */
#ifndef SILVERSPOT_STATS_H
#define SILVERSPOT_STATS_H

#include <stdint.h>

#define SILVERSPOT_STATS_MAGIC 0x54535353u /* "SSST" */
#define SILVERSPOT_STATS_VERSION 1u
#define SILVERSPOT_STATS_ENV "SILVERSPOT_STATS"
#define SILVERSPOT_STATS_RING 4096u
/* Pasted into .c files whole: a helper a file does not call must not warn. */
#define SILVERSPOT_STATS_FN static inline __attribute__((unused))

enum { SILVERSPOT_EV_JIT = 1, SILVERSPOT_EV_PSO = 2, SILVERSPOT_EV_CONVERT = 3 };
/* Cache tiers and why an entry was refused ([cache-miss-corrupt] <tier> <reason>). */
enum { SILVERSPOT_TIER_NATIVE = 0, SILVERSPOT_TIER_IR = 1, SILVERSPOT_TIER_SHADER = 2, SILVERSPOT_TIER_PIPELINE = 3, SILVERSPOT_TIERS = 4 };
enum { SILVERSPOT_BAD_CHECKSUM = 0, SILVERSPOT_BAD_TRUNCATED = 1, SILVERSPOT_BAD_VERSION = 2, SILVERSPOT_BAD_KEY = 3, SILVERSPOT_BADS = 4 };

struct silverspot_stats {
    uint32_t magic;
    uint32_t version;
    /* FEX: time spent translating, by stage (ticks), and blocks by where their translation came from. */
    uint64_t jit_frontend;
    uint64_t jit_passes;
    uint64_t jit_backend;
    uint64_t blocks_native_hit;
    uint64_t blocks_ir_hit;
    uint64_t blocks_new;
    /* FEX: the most of a code buffer ever in use (bytes): the JIT region's high-water mark. */
    uint64_t jit_code_bytes;
    /* DXMT: DXBC turned into Metal shaders (ticks, count). */
    uint64_t convert_ticks;
    uint64_t converts;
    /* Cache entries refused as damaged, by tier and reason. */
    uint64_t corrupt[SILVERSPOT_TIERS][SILVERSPOT_BADS];
    uint64_t reserved[8];
    uint64_t ring_head;
    uint64_t ring[SILVERSPOT_STATS_RING][2];
};

SILVERSPOT_STATS_FN uint64_t silverspot_stats_ticks(void) {
#if defined(__aarch64__) || defined(_M_ARM64) || defined(_M_ARM64EC) || defined(__arm64ec__)
    uint64_t v;
    __asm__ volatile("mrs %0, CNTVCT_EL0" : "=r"(v));
    return v;
#else
    return 0;
#endif
}

SILVERSPOT_STATS_FN void silverspot_stats_add(uint64_t* field, uint64_t v) {
    __atomic_fetch_add(field, v, __ATOMIC_RELAXED);
}

SILVERSPOT_STATS_FN void silverspot_stats_max(uint64_t* field, uint64_t v) {
    uint64_t seen = __atomic_load_n(field, __ATOMIC_RELAXED);
    while (v > seen && !__atomic_compare_exchange_n(field, &seen, v, 1, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
    }
}

SILVERSPOT_STATS_FN void silverspot_stats_event(struct silverspot_stats* s, uint64_t kind, uint64_t start, uint64_t end) {
    uint64_t i = __atomic_fetch_add(&s->ring_head, 1, __ATOMIC_RELAXED) & (SILVERSPOT_STATS_RING - 1u);
    __atomic_store_n(&s->ring[i][1], 0, __ATOMIC_RELAXED);
    __atomic_store_n(&s->ring[i][0], start, __ATOMIC_RELAXED);
    __atomic_store_n(&s->ring[i][1], (end & 0x0FFFFFFFFFFFFFFFull) | (kind << 60), __ATOMIC_RELEASE);
}

/* The page named by SILVERSPOT_STATS, or 0. `env` is the variable's value (the caller reads it, as each side has its own getenv). */
SILVERSPOT_STATS_FN struct silverspot_stats* silverspot_stats_from_env(const char* env) {
    uint64_t v = 0;
    if (!env || env[0] != '0' || (env[1] != 'x' && env[1] != 'X')) return 0;
    for (const char* p = env + 2; *p; ++p) {
        char c = *p;
        uint64_t d = (c >= '0' && c <= '9') ? (uint64_t)(c - '0') : (c >= 'a' && c <= 'f') ? (uint64_t)(c - 'a' + 10)
                   : (c >= 'A' && c <= 'F') ? (uint64_t)(c - 'A' + 10) : 16;
        if (d == 16) return 0;
        v = (v << 4) | d;
    }
    struct silverspot_stats* s = (struct silverspot_stats*)(uintptr_t)v;
    if (!s || (v & 7) || s->magic != SILVERSPOT_STATS_MAGIC || s->version != SILVERSPOT_STATS_VERSION) return 0;
    return s;
}

#endif
