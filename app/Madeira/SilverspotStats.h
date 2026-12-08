// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): the start's shared counters, the app's side (SilverspotStats.c; roadmap M1). Read by
// SilverspotLaunchTimeline.swift and SilverspotSessionStats.swift.
#pragma once
#include <stdint.h>

/// Fields silverspot_stats_read hands out, in this order (plain numbers: Swift takes them as constants).
#define SILVERSPOT_STAT_JIT_FRONTEND 0
#define SILVERSPOT_STAT_JIT_PASSES 1
#define SILVERSPOT_STAT_JIT_BACKEND 2
#define SILVERSPOT_STAT_BLOCKS_NATIVE 3
#define SILVERSPOT_STAT_BLOCKS_IR 4
#define SILVERSPOT_STAT_BLOCKS_NEW 5
#define SILVERSPOT_STAT_JIT_CODE_BYTES 6
#define SILVERSPOT_STAT_CONVERT_TICKS 7
#define SILVERSPOT_STAT_CONVERTS 8
/// 16 from here: tier (native, ir, shader, pipeline) x reason (checksum, truncated, version, key).
#define SILVERSPOT_STAT_CORRUPT 9
#define SILVERSPOT_STAT_COUNT 25

/// Puts the page's address in the environment (SILVERSPOT_STATS) for the engine; once, before Wine starts. Never replaces a value.
void silverspot_stats_publish(void);
/// Copies the counters (SILVERSPOT_STAT_COUNT values) into `out`.
void silverspot_stats_read(uint64_t *out);
/// Counter ticks (CNTVCT) in seconds.
double silverspot_stats_seconds(uint64_t ticks);
/// Where a reader starts: events from now on.
uint64_t silverspot_stats_events_cursor(void);
/// Events since `*cursor` (moved on), at most `max`, oldest first, in mach_absolute_time ticks (the frame ring's clock).
/// kind: 1 a block translated, 2 a pipeline compiled, 3 a shader converted. Events overwritten before they were read are skipped.
uint32_t silverspot_stats_events(uint64_t *cursor, uint64_t *start, uint64_t *end, uint8_t *kind, uint32_t max);
