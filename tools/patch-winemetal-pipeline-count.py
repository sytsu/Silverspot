#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): the launch timeline (app/Madeira/SilverspotLaunchTimeline.swift) counts the Metal pipelines a start
# compiles and the time they took. Every pipeline-creating entry of winemetal's unix call tables (64- and 32-bit) goes through a
# wrapper that adds one to silverspot_pipeline_count and its mach_absolute_time ticks to silverspot_pipeline_ticks, when the call
# succeeded. silverspot_pipeline_stats() hands both out; the app finds it with dlsym, so an app without this patch reads nothing.
# Two relaxed atomics and two clock reads a pipeline; nothing else changes. Idempotent; run after every other patch-winemetal-*.
import pathlib
import re
import sys

# Relative to the working directory, as BCD's patch-winemetal-*.py: check-d3d11-src-fixes.py runs the chain on a copy.
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("dxmt/src/winemetal/unix/winemetal_unix.c")
MARK = "/* Silverspot (2026-12-04): pipeline count */"
TABLE = "const void *__wine_unix_call_funcs[] = {"
ENTRY = re.compile(r"^(\s*)&(_MTLDevice_new\w*PipelineState\w*),\s*$", re.M)

text = SRC.read_text()
if MARK in text:
    print("patch-winemetal-pipeline-count: already applied")
    sys.exit(0)
if text.count(TABLE) != 1:
    sys.exit("patch-winemetal-pipeline-count: the unix call table was not found once")
start = text.index(TABLE)
names = []
for m in ENTRY.finditer(text, start):
    if m.group(2) not in names:
        names.append(m.group(2))
for name in names:
    if not re.search(r"^static NTSTATUS\s*\n?\s*" + re.escape(name) + r"\(void \*\w+\)", text[:start], re.M):
        sys.exit(f"patch-winemetal-pipeline-count: {name} is not a static NTSTATUS (void *) function above the table")
if not any(n.startswith("_MTLDevice_newRenderPipelineState") for n in names):
    sys.exit("patch-winemetal-pipeline-count: no render pipeline entry in the table")

# Silverspot (2026-12-06, roadmap M1): each compiled pipeline is also an event in the start's shared ring (silverspot_stats.h, pasted
# in: the app tells slow frames that overlapped a pipeline compile from the rest).
STATS = (pathlib.Path(__file__).resolve().parents[1] / "build/silverspot-stats/silverspot_stats.h").read_text()
block = [MARK,
         "#include <mach/mach_time.h>",
         "#include <stdlib.h>",
         STATS,
         "static struct silverspot_stats *silverspot_stats_page(void) {",
         "  static struct silverspot_stats *page; static _Atomic int looked;",
         "  if (!atomic_load_explicit(&looked, memory_order_acquire)) {",
         "    page = silverspot_stats_from_env(getenv(SILVERSPOT_STATS_ENV)); atomic_store_explicit(&looked, 1, memory_order_release); }",
         "  return page; }",
         "static _Atomic uint64_t silverspot_pipeline_count, silverspot_pipeline_ticks;",
         "__attribute__((visibility(\"default\"), used)) void silverspot_pipeline_stats(uint64_t *count, uint64_t *ticks) {",
         "  if (count) *count = atomic_load_explicit(&silverspot_pipeline_count, memory_order_relaxed);",
         "  if (ticks) *ticks = atomic_load_explicit(&silverspot_pipeline_ticks, memory_order_relaxed);",
         "}",
         "#define SILVERSPOT_TIMED(fn) static NTSTATUS silverspot_timed##fn(void *a) { \\",
         "    uint64_t t0 = mach_absolute_time(), c0 = silverspot_stats_ticks(); NTSTATUS r = fn(a); \\",
         "    if (r == STATUS_SUCCESS) { \\",
         "      struct silverspot_stats *s = silverspot_stats_page(); \\",
         "      atomic_fetch_add_explicit(&silverspot_pipeline_ticks, mach_absolute_time() - t0, memory_order_relaxed); \\",
         "      atomic_fetch_add_explicit(&silverspot_pipeline_count, 1, memory_order_relaxed); \\",
         "      if (s) silverspot_stats_event(s, SILVERSPOT_EV_PSO, c0, silverspot_stats_ticks()); } \\",
         "    return r; }"]
block += [f"SILVERSPOT_TIMED({n})" for n in names]
# Silverspot (2026-12-06, roadmap M1): DXMT's shader cache (the AIR of converted shaders): a write follows the miss that made the
# thread convert the shader, so the time from a thread's last read to its write is the conversion (DXBC to AIR, done on the Windows
# side, in d3d11.dll's airconv). Counted as convert_ticks/converts and a CONVERT event. Without these entries nothing is wrapped.
cache = [n for n in ("_CacheReader_get", "_CacheReader_get32", "_CacheWriter_set", "_CacheWriter_set32")
         if re.search(r"^\s*&" + n + r",\s*$", text[start:], re.M)
         and re.search(r"^(?:static )?NTSTATUS\s*\n?\s*" + n + r"\(void \*\w*\)", text[:start], re.M)]   # defined here, or declared (another file)
if cache:
    block += ["static __thread uint64_t silverspot_cache_read_at;",
              "#define SILVERSPOT_CACHE_READ(fn) static NTSTATUS silverspot_timed##fn(void *a) { \\",
              "    silverspot_cache_read_at = silverspot_stats_ticks(); return fn(a); }",
              "#define SILVERSPOT_CACHE_WRITE(fn) static NTSTATUS silverspot_timed##fn(void *a) { \\",
              "    uint64_t at = silverspot_cache_read_at, now = silverspot_stats_ticks(); struct silverspot_stats *s; \\",
              "    silverspot_cache_read_at = 0; \\",
              "    if (at && now > at && (s = silverspot_stats_page())) { \\",
              "      silverspot_stats_add(&s->convert_ticks, now - at); silverspot_stats_add(&s->converts, 1); \\",
              "      silverspot_stats_event(s, SILVERSPOT_EV_CONVERT, at, now); } \\",
              "    return fn(a); }"]
    block += [f"SILVERSPOT_CACHE_{'READ' if 'Reader' in n else 'WRITE'}({n})" for n in cache]
head, tail = text[:start], text[start:]
tail = ENTRY.sub(lambda m: f"{m.group(1)}&silverspot_timed{m.group(2)},", tail)
for n in cache:
    tail = re.sub(r"^(\s*)&" + n + r",(\s*)$", lambda m: f"{m.group(1)}&silverspot_timed{n},{m.group(2)}", tail, count=1, flags=re.M)
SRC.write_text(head + "\n".join(block) + "\n\n" + tail)
print(f"patch-winemetal-pipeline-count: {len(names)} entries timed ({', '.join(names)})"
      + (f"; shader-cache conversion timed through {', '.join(cache)}" if cache else ""))
