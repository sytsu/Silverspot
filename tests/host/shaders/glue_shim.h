// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-07): stand-ins for Apple's APIs, so the shader scavenger's glue (tools/patch-winemetal-shader-scavenge.py)
// compiles and runs on this host (tests/host/check-silverspot-shader-scavenge.py). Dispatch runs each job at once on the
// calling thread, locks do nothing, NSLog prints. airconv is the stand-in in glue_main.c; sqlite is the host's.
#ifndef SILVERSPOT_GLUE_SHIM_H
#define SILVERSPOT_GLUE_SHIM_H
#define _GNU_SOURCE
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "airconv_public.h"

typedef int NTSTATUS;

static inline void ssv_test_log(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vprintf(fmt, ap);
  va_end(ap);
  printf("\n");
}
#define NSLog(...) ssv_test_log(__VA_ARGS__)

typedef struct { int unused; } os_unfair_lock;
#define OS_UNFAIR_LOCK_INIT ((os_unfair_lock){0})
static inline void os_unfair_lock_lock(os_unfair_lock *l) { (void)l; }
static inline void os_unfair_lock_unlock(os_unfair_lock *l) { (void)l; }

typedef void *dispatch_group_t;
typedef void *dispatch_semaphore_t;
typedef void *dispatch_queue_t;
#define DISPATCH_TIME_FOREVER (~0ull)
#define DISPATCH_QUEUE_CONCURRENT NULL
#define QOS_CLASS_UTILITY 0
static inline dispatch_group_t dispatch_group_create(void) { return (void *)1; }
static inline dispatch_semaphore_t dispatch_semaphore_create(long n) { (void)n; return (void *)1; }
static inline long dispatch_semaphore_wait(dispatch_semaphore_t s, unsigned long long t) { (void)s; (void)t; return 0; }
static inline long dispatch_semaphore_signal(dispatch_semaphore_t s) { (void)s; return 0; }
static inline long dispatch_group_wait(dispatch_group_t g, unsigned long long t) { (void)g; (void)t; return 0; }
static inline void dispatch_group_async_f(dispatch_group_t g, dispatch_queue_t q, void *ctx, void (*fn)(void *)) { (void)g; (void)q; fn(ctx); }
static inline dispatch_queue_t dispatch_get_global_queue(long a, unsigned long b) { (void)a; (void)b; return (void *)1; }
static inline dispatch_queue_t dispatch_queue_create_with_target(const char *l, void *attr, dispatch_queue_t t) { (void)l; (void)attr; (void)t; return (void *)1; }
static inline void dispatch_release(void *o) { (void)o; }

typedef struct { uint32_t numer, denom; } mach_timebase_info_data_t;
static inline uint64_t mach_absolute_time(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}
static inline void mach_timebase_info(mach_timebase_info_data_t *tb) { tb->numer = 1; tb->denom = 1; }

#endif
