#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): roadmap M1, the start's measurements. Checks the shared counter page (build/silverspot-stats/
# silverspot_stats.h, app/Madeira/SilverspotStats.c) by compiling and running it on the host, the FEX patch on the pinned FEX
# (tools/patch-fex-ios-stats.py), the winemetal and audio hooks, the app's log lines and tools/silverspot-bench.py on sample lines.
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(cond, what, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (f"  -- {detail}" if detail and not cond else ""))
    ok = ok and bool(cond)


def read(rel):
    return (R / rel).read_text()


header = read("build/silverspot-stats/silverspot_stats.h")
app_c = read("app/Madeira/SilverspotStats.c")
app_h = read("app/Madeira/SilverspotStats.h")
timeline = read("app/Madeira/SilverspotLaunchTimeline.swift")
session = read("app/Madeira/SilverspotSessionStats.swift")
fastload = read("app/Madeira/SilverspotFastLoad.swift")
pbx = read("app/Madeira.xcodeproj/project.pbxproj")
bridging = read("app/Madeira/Madeira-Bridging-Header.h")
x64 = read("tools/build-xtajit64.sh")
wow = read("tools/build-xtajit-wow64.sh")
ipa = read(".github/workflows/build-ipa.yml")
audio = read("build/ntdll-unix/audio_null_ios.c")

# ---- wiring
check("SilverspotStats.c in Sources" in pbx and "SilverspotSessionStats.swift in Sources" in pbx, "the Xcode project builds both new files")
check('#include "SilverspotStats.h"' in bridging, "Swift sees the C side through the bridging header")
check("silverspot_stats_publish()" in fastload and fastload.index("silverspot_stats_publish()") < fastload.index("for item in defaults"),
      "the page's address is in the environment before Wine starts (SilverspotFastLoad.apply)")
for script, text in (("build-xtajit64.sh", x64), ("build-xtajit-wow64.sh", wow)):
    i, s = text.find("patch-fex-ios-ircache.py"), text.find("patch-fex-ios-stats.py")
    check(i >= 0 and s > i, f"{script}: the counters are patched in after the translation cache")
    check("Interface/Core/silverspot_stats.h" in text and "Interface/Core/SilverspotStatsFEX.h" in text
          and "Interface/Core/JIT/JIT.cpp" in text, f"{script}: the copied headers go and JIT.cpp is restored after the build")
check("python3 tests/host/check-silverspot-m1.py" in ipa, "the IPA build runs this check")
check("python3 tools/patch-winemetal-pipeline-count.py" in ipa, "the IPA build patches winemetal (pipelines, conversions)")
check("#ifdef SILVERSPOT_AUDIO_SHORT_COUNTED" in audio and "uint64_t silverspot_audio_underruns(void)" in audio
      and audio.index("SILVERSPOT_AUDIO_SHORT_COUNTED 1") < audio.index("#ifdef SILVERSPOT_AUDIO_SHORT_COUNTED"),
      "the audio endpoint counts short callbacks for the app")

# ---- the page, compiled and run on the host (the FEX side and the app side in one program)
cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    (d / "mach").mkdir()
    (d / "mach/mach_time.h").write_text("#include <stdint.h>\nstatic inline uint64_t mach_absolute_time(void) { return 1000; }\n")
    (d / "stats").mkdir()
    shutil.copy(R / "build/silverspot-stats/silverspot_stats.h", d / "stats/silverspot_stats.h")
    # The app file includes the header by a path relative to itself: give it the same layout.
    (d / "app/Madeira").mkdir(parents=True)
    (d / "build/silverspot-stats").mkdir(parents=True)
    shutil.copy(R / "app/Madeira/SilverspotStats.c", d / "app/Madeira/SilverspotStats.c")
    shutil.copy(R / "app/Madeira/SilverspotStats.h", d / "app/Madeira/SilverspotStats.h")
    shutil.copy(R / "build/silverspot-stats/silverspot_stats.h", d / "build/silverspot-stats/silverspot_stats.h")
    (d / "t.c").write_text(r'''
#include "app/Madeira/SilverspotStats.h"
#include "build/silverspot-stats/silverspot_stats.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
int main(void) {
    if (silverspot_stats_from_env(getenv(SILVERSPOT_STATS_ENV))) return 10;      /* nothing before publish */
    silverspot_stats_publish();
    const char *env = getenv(SILVERSPOT_STATS_ENV);
    struct silverspot_stats *s = silverspot_stats_from_env(env);
    if (!s) return 11;
    if (silverspot_stats_from_env("0x11") || silverspot_stats_from_env("12") || silverspot_stats_from_env("0xzz")) return 12;
    uint64_t cur = silverspot_stats_events_cursor();
    silverspot_stats_add(&s->jit_frontend, 5); silverspot_stats_add(&s->jit_passes, 6); silverspot_stats_add(&s->jit_backend, 7);
    silverspot_stats_add(&s->blocks_ir_hit, 3); silverspot_stats_add(&s->blocks_new, 4);
    silverspot_stats_max(&s->jit_code_bytes, 900); silverspot_stats_max(&s->jit_code_bytes, 100);
    silverspot_stats_add(&s->corrupt[SILVERSPOT_TIER_IR][SILVERSPOT_BAD_CHECKSUM], 2);
    silverspot_stats_event(s, SILVERSPOT_EV_JIT, 100, 200);
    silverspot_stats_event(s, SILVERSPOT_EV_PSO, 300, 250);                      /* end before start: skipped */
    silverspot_stats_event(s, SILVERSPOT_EV_CONVERT, 400, 500);
    uint64_t v[SILVERSPOT_STAT_COUNT];
    silverspot_stats_read(v);
    if (v[SILVERSPOT_STAT_JIT_FRONTEND] != 5 || v[SILVERSPOT_STAT_JIT_PASSES] != 6 || v[SILVERSPOT_STAT_JIT_BACKEND] != 7) return 13;
    if (v[SILVERSPOT_STAT_BLOCKS_IR] != 3 || v[SILVERSPOT_STAT_BLOCKS_NEW] != 4 || v[SILVERSPOT_STAT_JIT_CODE_BYTES] != 900) return 14;
    if (v[SILVERSPOT_STAT_CORRUPT + SILVERSPOT_TIER_IR * SILVERSPOT_BADS + SILVERSPOT_BAD_CHECKSUM] != 2) return 15;
    uint64_t st[8], en[8]; uint8_t k[8];
    uint32_t n = silverspot_stats_events(&cur, st, en, k, 8);
    if (n != 2 || k[0] != SILVERSPOT_EV_JIT || k[1] != SILVERSPOT_EV_CONVERT || en[0] - st[0] != 100) return 16;
    if (silverspot_stats_events(&cur, st, en, k, 8) != 0) return 17;              /* the cursor moved on */
    /* A reader far behind skips what was overwritten and never reads a slot twice. */
    for (int i = 0; i < 3 * SILVERSPOT_STATS_RING; i++) silverspot_stats_event(s, SILVERSPOT_EV_JIT, 10, 20);
    uint64_t total = 0, got;
    static uint64_t bs[SILVERSPOT_STATS_RING], be[SILVERSPOT_STATS_RING]; static uint8_t bk[SILVERSPOT_STATS_RING];
    while ((got = silverspot_stats_events(&cur, bs, be, bk, SILVERSPOT_STATS_RING)) > 0) total += got;
    if (total == 0 || total > SILVERSPOT_STATS_RING) return 18;
    /* Cost: the hooks a block compile runs (three adds, an event), a million times. */
    struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < 1000000; i++) { silverspot_stats_add(&s->jit_backend, 1); silverspot_stats_add(&s->blocks_new, 1);
        silverspot_stats_add(&s->jit_passes, 1); silverspot_stats_event(s, SILVERSPOT_EV_JIT, i, i + 1); }
    clock_gettime(CLOCK_MONOTONIC, &b);
    printf("ns-per-block %.1f\n", ((b.tv_sec - a.tv_sec) * 1e9 + (b.tv_nsec - a.tv_nsec)) / 1e6);
    printf("page-bytes %zu\n", sizeof(struct silverspot_stats));
    return 0;
}
''')
    if cc:
        build = subprocess.run([cc, "-O2", "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-I", str(d), "-o", str(d / "t"), str(d / "t.c"),
                                str(d / "app/Madeira/SilverspotStats.c")], capture_output=True, text=True)
        check(build.returncode == 0, "the page and the app's reader compile together (C11)", build.stderr[-600:])
        if build.returncode == 0:
            env = {k: v for k, v in os.environ.items() if k != "SILVERSPOT_STATS"}
            run = subprocess.run([str(d / "t")], capture_output=True, text=True, env=env)
            check(run.returncode == 0, "publish, read, events, a torn slot skipped, an overrun reader (exit 0)", f"exit {run.returncode}")
            out = dict(line.split() for line in run.stdout.split("\n") if line.strip())
            ns = float(out.get("ns-per-block", "1e9"))
            check(ns < 250, f"a translated block's counting costs {ns:.0f} ns here (under 250: nothing next to a block compile)")
            check(int(out.get("page-bytes", "0")) < 128 * 1024, f"the page is {out.get('page-bytes')} bytes")
        cxx = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
        if cxx:
            (d / "x.cpp").write_text('#include "stats/silverspot_stats.h"\nint main() { return silverspot_stats_from_env(nullptr) ? 1 : 0; }\n')
            r = subprocess.run([cxx, "-std=c++17", "-Wall", "-Werror", "-I", str(d), "-fsyntax-only", str(d / "x.cpp")], capture_output=True, text=True)
            check(r.returncode == 0, "the header is plain C that C++ takes too (FEX, DXMT), with no unused-function warning", r.stderr[-400:])
    else:
        print("skip the compiled page: no C compiler")

# ---- FEX: the patch on the pinned FEX, with and without the translation cache before it
fex = R / "FEX/FEXCore/Source/Interface/Core"
if (fex / "Core.cpp").is_file():
    for with_cache in (True, False):
        with tempfile.TemporaryDirectory() as d:
            t = pathlib.Path(d)
            core = t / "FEXCore/Source/Interface/Core"
            (core / "JIT").mkdir(parents=True)
            for f in ("Core.cpp", "Frontend.h"):
                shutil.copy(fex / f, core / f)
            shutil.copy(fex / "JIT/JIT.cpp", core / "JIT/JIT.cpp")
            shutil.copy(R / "FEX/FEXCore/Source/CMakeLists.txt", t / "FEXCore/Source/CMakeLists.txt")
            if with_cache:
                subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-ircache.py"), str(t)], capture_output=True)
            first = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-stats.py"), str(t)], capture_output=True, text=True)
            core_txt, jit_txt = (core / "Core.cpp").read_text(), (core / "JIT/JIT.cpp").read_text()
            again = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-stats.py"), str(t)], capture_output=True, text=True)
            label = "after the translation cache" if with_cache else "without the translation cache"
            check(first.returncode == 0, f"FEX ({label}): the counters patch applies", first.stderr[-300:])
            check(core_txt.count("silverspot-stats-v1") == (6 if with_cache else 5), f"FEX ({label}): every hook is in Core.cpp")
            check("blocks_ir_hit" in core_txt if with_cache else "blocks_ir_hit" not in core_txt, f"FEX ({label}): IR-cache hits counted where they return")
            check("silverspot_stats_max(&SS->jit_code_bytes, CodeBuffers.LatestOffset + TempSize)" in jit_txt, f"FEX ({label}): the code buffer's high-water mark")
            check(again.returncode == 0 and (core / "Core.cpp").read_text() == core_txt, f"FEX ({label}): a second run changes nothing")
            check((core / "silverspot_stats.h").read_text() == header and (core / "SilverspotStatsFEX.h").is_file(), f"FEX ({label}): the headers are copied")
            front = core_txt.index("SilverspotFrontT0 = silverspot_stats_ticks()")
            passes = core_txt.index("SilverspotPassT0 = silverspot_stats_ticks()")
            check(core_txt.rfind("ContextImpl::GenerateIR(", 0, front) > core_txt.rfind("ContextImpl::CompileCode(", 0, front)
                  and core_txt.rfind("ContextImpl::GenerateIR(", 0, passes) == core_txt.rfind("ContextImpl::GenerateIR(", 0, front),
                  f"FEX ({label}): frontend and passes are timed inside GenerateIR, one function")
            check("std::mutex" not in core_txt[front:passes + 600] and "Lock" not in core_txt[passes:passes + 600], f"FEX ({label}): no lock in the hooks")
else:
    print("skip FEX: the submodule is not checked out")
ircache = read("build/fex-ircache/SilverspotIRCache.cpp")
check(ircache.count("SILVERSPOT_IR_CORRUPT(") == 5 and '__has_include("Interface/Core/SilverspotStatsFEX.h")' in ircache,
      "the IR cache counts a damaged record (checksum, torn tail, old format) and builds without the counters too")

# ---- winemetal: pipelines and conversions in the ring
wm = R / "dxmt/src/winemetal/unix/winemetal_unix.c"
if wm.is_file():
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "winemetal_unix.c"
        shutil.copy(wm, f)
        r = subprocess.run([sys.executable, str(R / "tools/patch-winemetal-pipeline-count.py"), str(f)], capture_output=True, text=True)
        out = f.read_text()
        check(r.returncode == 0 and "shader-cache conversion timed through _CacheReader_get, _CacheReader_get32, _CacheWriter_set, _CacheWriter_set32" in r.stdout,
              "winemetal: the shader cache's four entries are timed", r.stdout[-200:] + r.stderr[-200:])
        check("silverspot_stats_event(s, SILVERSPOT_EV_PSO" in out and "silverspot_stats_event(s, SILVERSPOT_EV_CONVERT" in out,
              "winemetal: pipelines and conversions are events in the shared ring")
        check(out.count("&silverspot_timed_Cache") == 4, "winemetal: both call tables go through the wrappers")
else:
    print("skip winemetal: dxmt is not checked out")

# ---- the app's lines, and the bench tool on samples
for key in ("jit-ms=", "jit-frontend-ms=", "jit-passes-ms=", "jit-backend-ms=", "blocks-native-hit=", "blocks-ir-hit=", "blocks-new=",
            "jit-region-bytes=", "dxmt-convert-ms=", "pso-prewarmed=", "pso-runtime-compiled="):
    check(f'"{key}' in timeline, f"[launch-timeline] says {key[:-1]}")
check('"[stutter] game=' in session and "frames=" in session and "pso-after-loaded=" in session and "audio-underruns=" in session,
      "[stutter] says frames, jit, pso, other, pso-after-loaded and audio-underruns")
check('"[cache-miss-corrupt] \\(tiers[t]) \\(reasons[r]) ×\\(n)"' in session, "[cache-miss-corrupt] is one line per tier and reason, with a count")
check("slowFactor = 2.0" in session and "window = 120" in session, "a slow frame is over twice the median of the last 120")
sample = """2026-12-06 10:00:00 [launch-timeline] game=367520 ended=loaded total=40.0s pool=0.1 environment=0.2 wineserver=1.0 wine=2.0 steam=- process=3.0 graphics=8.0 first-frame=9.0 loaded=40.0 pipelines=1200 pipeline-s=12.0 code-reused=0 code-new=50000 archive-found=- archive-missed=- read-mb=800 jit-ms=9000 jit-frontend-ms=4000 jit-passes-ms=3000 jit-backend-ms=2000 blocks-native-hit=0 blocks-ir-hit=0 blocks-new=50000 jit-region-bytes=60000000 dxmt-convert-ms=3000 pso-prewarmed=- pso-runtime-compiled=1200
2026-12-06 10:10:00 [stutter] game=367520 frames=40 jit=30 pso=8 other=2 pso-after-loaded=60 audio-underruns=3 session-s=600
2026-12-06 10:11:00 [launch-timeline] game=367520 ended=loaded total=20.0s pool=0.1 environment=0.2 wineserver=1.0 wine=2.0 steam=- process=3.0 graphics=6.0 first-frame=7.0 loaded=20.0 pipelines=100 pipeline-s=1.0 code-reused=48000 code-new=2000 archive-found=- archive-missed=- read-mb=500 jit-ms=2700 jit-frontend-ms=200 jit-passes-ms=100 jit-backend-ms=2400 blocks-native-hit=0 blocks-ir-hit=48000 blocks-new=2000 jit-region-bytes=61000000 dxmt-convert-ms=100 pso-prewarmed=- pso-runtime-compiled=100
2026-12-06 10:21:00 [stutter] game=367520 frames=4 jit=2 pso=1 other=1 pso-after-loaded=5 audio-underruns=0 session-s=600
"""
with tempfile.TemporaryDirectory() as d:
    log = pathlib.Path(d) / "bcd-log.txt"
    log.write_text(sample)
    r = subprocess.run([sys.executable, str(R / "tools/silverspot-bench.py"), str(log)], capture_output=True, text=True)
    check(r.returncode == 0 and "| Translation (ms) | 9000 | 2700 | -6300 (-70 %) |" in r.stdout, "bench: the second start's translation time against the first", r.stdout[-400:])
    check("| Slow frames after loaded | 40 | 4 | -36.0 (-90 %) |" in r.stdout and "| Blocks from the IR cache | 0 | 48000 |" in r.stdout,
          "bench: the session's stutter joins its start; counts compare", r.stdout[-400:])
    other = pathlib.Path(d) / "on.txt"
    other.write_text(sample.split("\n", 2)[2])
    r2 = subprocess.run([sys.executable, str(R / "tools/silverspot-bench.py"), str(log), str(other)], capture_output=True, text=True)
    check(r2.returncode == 0 and "### 367520" in r2.stdout, "bench: two logs compare each game's last start")
sys.exit(0 if ok else 1)
