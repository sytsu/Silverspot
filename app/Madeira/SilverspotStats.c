// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): the start's shared counters (roadmap M1). The page lives here, in the app; FEX, winemetal and DXMT find
// it through SILVERSPOT_STATS (build/silverspot-stats/silverspot_stats.h) and add to it from the threads that do the work. This
// file only hands out what they wrote. No lock: every field is a relaxed atomic, and the event ring is read as its comment says.

#include "SilverspotStats.h"
#include "../../build/silverspot-stats/silverspot_stats.h"

#include <mach/mach_time.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static struct silverspot_stats g_page __attribute__((aligned(64))) = {.magic = SILVERSPOT_STATS_MAGIC, .version = SILVERSPOT_STATS_VERSION};

void silverspot_stats_publish(void) {
    if (getenv(SILVERSPOT_STATS_ENV)) return;
    char value[32];
    snprintf(value, sizeof(value), "0x%llx", (unsigned long long)(uintptr_t)&g_page);
    setenv(SILVERSPOT_STATS_ENV, value, 0);
}

void silverspot_stats_read(uint64_t *out) {
    uint64_t *const fields[] = {&g_page.jit_frontend, &g_page.jit_passes, &g_page.jit_backend, &g_page.blocks_native_hit,
                                &g_page.blocks_ir_hit, &g_page.blocks_new, &g_page.jit_code_bytes, &g_page.convert_ticks,
                                &g_page.converts};
    for (int i = 0; i < SILVERSPOT_STAT_CORRUPT; i++) out[i] = __atomic_load_n(fields[i], __ATOMIC_RELAXED);
    for (int t = 0; t < SILVERSPOT_TIERS; t++)
        for (int r = 0; r < SILVERSPOT_BADS; r++)
            out[SILVERSPOT_STAT_CORRUPT + t * SILVERSPOT_BADS + r] = __atomic_load_n(&g_page.corrupt[t][r], __ATOMIC_RELAXED);
}

double silverspot_stats_seconds(uint64_t ticks) {
    uint64_t freq = 0;
#if defined(__aarch64__)
    __asm__ volatile("mrs %0, CNTFRQ_EL0" : "=r"(freq));
#endif
    if (freq == 0) freq = 24000000;   // Apple's counter runs at 24 MHz
    return (double)ticks / (double)freq;
}

uint64_t silverspot_stats_events_cursor(void) {
    return __atomic_load_n(&g_page.ring_head, __ATOMIC_ACQUIRE);
}

uint32_t silverspot_stats_events(uint64_t *cursor, uint64_t *start, uint64_t *end, uint8_t *kind, uint32_t max) {
    const uint64_t head = __atomic_load_n(&g_page.ring_head, __ATOMIC_ACQUIRE);
    uint64_t from = *cursor;
    // A writer may have taken a slot and not filled it yet: stay 16 behind the head's far edge, and never read further back than
    // the ring holds.
    if (head - from > SILVERSPOT_STATS_RING - 16u) from = head - (SILVERSPOT_STATS_RING - 16u);
    // mach_absolute_time is the counter less an offset (it stops while the device sleeps): measured now, both read back to back.
    const uint64_t mach = mach_absolute_time(), counter = silverspot_stats_ticks();
    const int64_t offset = (int64_t)(mach - counter);
    uint32_t n = 0;
    for (; from < head && n < max; from++) {
        const uint64_t i = from & (SILVERSPOT_STATS_RING - 1u);
        const uint64_t e = __atomic_load_n(&g_page.ring[i][1], __ATOMIC_ACQUIRE);
        const uint64_t s = __atomic_load_n(&g_page.ring[i][0], __ATOMIC_RELAXED);
        const uint64_t t = e & 0x0FFFFFFFFFFFFFFFull;
        if (e == 0 || t < s || t - s > 240000000ull) continue;   // empty, torn, or over 10 s: not a real interval
        start[n] = (uint64_t)((int64_t)s + offset);
        end[n] = (uint64_t)((int64_t)t + offset);
        kind[n] = (uint8_t)(e >> 60);
        n++;
    }
    *cursor = from;
    return n;
}
