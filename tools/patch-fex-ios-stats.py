#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): FEX's share of the start's counters (roadmap M1; build/silverspot-stats/silverspot_stats.h).
#
# Time spent translating, split into frontend (decoding and IR emission), IR passes and backend (ARM64 code), in CNTVCT ticks;
# blocks by where their translation came from (the IR cache, or new); the code buffer's high-water mark; and one event per compiled
# block in the shared ring, so the app can tell whether a slow frame overlapped a translation. All of it goes to the page that
# SILVERSPOT_STATS names; with no page, each hook is one load of a static and a branch. Translation itself is unchanged.
#
# Run after tools/patch-fex-ios-ircache.py (the IR cache's hit is counted where that patch returns it; without it, no hits are
# counted). Refuses when an anchor is missing; idempotent. Usage: patch-fex-ios-stats.py <FEX checkout>
import pathlib
import shutil
import sys

MARK = "silverspot-stats-v1"
fex = pathlib.Path(sys.argv[1])
root = pathlib.Path(__file__).resolve().parent.parent
core = fex / "FEXCore/Source/Interface/Core"


def edit(path, pairs, optional=()):
    text = path.read_text()
    if MARK in text:
        return
    for anchor, new in pairs:
        n = text.count(anchor)
        if n != 1:
            sys.exit(f"patch-fex-ios-stats: {path.name}: anchor found {n} times: {anchor[:70]!r}")
        text = text.replace(anchor, new, 1)
    for anchor, new in optional:
        if text.count(anchor) == 1:
            text = text.replace(anchor, new, 1)
    path.write_text(text)


shutil.copyfile(root / "build/silverspot-stats/silverspot_stats.h", core / "silverspot_stats.h")
shutil.copyfile(root / "build/fex-ircache/SilverspotStatsFEX.h", core / "SilverspotStatsFEX.h")

edit(core / "Core.cpp", [
    ("#include <xxhash.h>\n",
     f"#include <xxhash.h>\n#include \"Interface/Core/SilverspotStatsFEX.h\" // {MARK}\n"),
    ('  FEXCORE_PROFILE_SCOPED("GenerateIR");\n',
     f'  FEXCORE_PROFILE_SCOPED("GenerateIR");\n  const uint64_t SilverspotFrontT0 = silverspot_stats_ticks(); // {MARK}\n'),
    ("  Thread->PassManager->Run(IREmitter);\n",
     f"  const uint64_t SilverspotPassT0 = silverspot_stats_ticks(); // {MARK}\n"
     "  Thread->PassManager->Run(IREmitter);\n"
     "  if (auto* SS = FEXCore::SilverspotStats::Page()) {\n"
     "    silverspot_stats_add(&SS->jit_frontend, SilverspotPassT0 - SilverspotFrontT0);\n"
     "    silverspot_stats_add(&SS->jit_passes, silverspot_stats_ticks() - SilverspotPassT0);\n"
     "    silverspot_stats_add(&SS->blocks_new, 1);\n"
     "  }\n"),
    ("  // Generate IR + Meta Info\n",
     f"  const uint64_t SilverspotCompileT0 = silverspot_stats_ticks(); // {MARK}\n  // Generate IR + Meta Info\n"),
    ("  auto CompiledCode = Thread->CPUBackend->CompileCode(GuestRIP, Length, TotalInstructions == 1, &*IRView, DebugData.get(), TFSet);\n",
     f"  const uint64_t SilverspotBackT0 = silverspot_stats_ticks(); // {MARK}\n"
     "  auto CompiledCode = Thread->CPUBackend->CompileCode(GuestRIP, Length, TotalInstructions == 1, &*IRView, DebugData.get(), TFSet);\n"
     "  if (auto* SS = FEXCore::SilverspotStats::Page()) {\n"
     "    const uint64_t SilverspotNow = silverspot_stats_ticks();\n"
     "    silverspot_stats_add(&SS->jit_backend, SilverspotNow - SilverspotBackT0);\n"
     "    silverspot_stats_event(SS, SILVERSPOT_EV_JIT, SilverspotCompileT0, SilverspotNow);\n"
     "  }\n"),
], optional=[
    ("    if (FEXCore::SilverspotIRCache::Lookup(this, Thread, GuestRIP, MaxInst, SilverspotMono, Cached)) {\n",
     "    if (FEXCore::SilverspotIRCache::Lookup(this, Thread, GuestRIP, MaxInst, SilverspotMono, Cached)) {\n"
     f"      if (auto* SS = FEXCore::SilverspotStats::Page()) silverspot_stats_add(&SS->blocks_ir_hit, 1); // {MARK}\n"),
])

edit(core / "JIT/JIT.cpp", [
    ('#include "Interface/Core/LookupCache.h"\n',
     f'#include "Interface/Core/LookupCache.h"\n#include "Interface/Core/SilverspotStatsFEX.h" // {MARK}\n'),
    ("      CodeBuffers.LatestOffset = GetCursorOffset();\n    }\n",
     "      CodeBuffers.LatestOffset = GetCursorOffset();\n    }\n"
     f"    if (auto* SS = FEXCore::SilverspotStats::Page()) {{ // {MARK}: the code buffer's high-water mark\n"
     "      silverspot_stats_max(&SS->jit_code_bytes, CodeBuffers.LatestOffset + TempSize);\n"
     "    }\n"),
])
print("patch-fex-ios-stats: translation timed and counted (frontend, passes, backend; IR-cache hits, new blocks; code buffer)")
