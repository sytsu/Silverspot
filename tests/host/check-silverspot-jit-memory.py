#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-07): native JIT memory inside Wine (roadmap N0 spike; docs/silverspot/jit-memory.md).
"""The N0 spike is a write-up of code Silverspot takes from BCD. This check pins every anchor the page cites, so a sync that moves
or renames one fails here and the page gets reread instead of silently going stale:
1. ntdll-unix: mprotect_exec and its paths (plain RW without COPY first, host-data RWX, PE copy, anonymous RWX remapped from the
   pool with an alias), the alias table's size, the pool's environment and its free list.
2. The store emulator looks code writes up in the alias table.
3. FEX's ARM64EC alias table, the app's dual-mapped region API and the pool size the app hands Wine.
4. The page itself: SPDX header, every section, the switch it names stays unbuilt (not in the catalog yet) and the limits."""
import pathlib
import re
import sys

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        ok = False
        if detail:
            print("     " + str(detail)[:2000])
    return cond


def read(rel):
    p = R / rel
    if not p.exists():
        check(rel + " exists", False)
        return ""
    return p.read_text(errors="replace")


# 1. ntdll-unix
v = read("build/ntdll-unix/virtual_ios.c")
m = re.search(r"\nstatic inline int mprotect_exec\( *void \*base, size_t size, int unix_prot *\)\n\{", v)
check("virtual_ios.c: mprotect_exec(base, size, unix_prot)", m)
fn = v[m.start():v.index("\n}\n", m.start())] if m else ""
check("mprotect_exec reads the pool from WINE_IOS_JIT_RX/RW/SIZE",
      all('getenv("WINE_IOS_JIT_%s")' % k in fn for k in ("RX", "RW", "SIZE")))
check("mprotect_exec exports the pool globals for the signal handler",
      all("ios_jit_%s_global = jit_%s" % (a, b) in fn for a, b in (("rx_base", "rx_base"), ("rw_base", "rw_base"), ("pool_size", "pool_size"))))
check("mprotect_exec: RW without VM_PROT_COPY first (ml391), COPY only after",
      "ml391" in fn and fn.find("VM_PROT_READ | VM_PROT_WRITE);") < fn.find("VM_PROT_READ | VM_PROT_WRITE | VM_PROT_COPY"))
check("mprotect_exec: 32-bit image pages are host data (ml1030)", "ml1030" in fn)
check("mprotect_exec: guest RWX host data via ios_guest_anon_rwx_is_host_data",
      "ios_guest_anon_rwx_is_host_data( base, size )" in fn)
check("ios_guest_anon_rwx_is_host_data defined", "\nstatic int ios_guest_anon_rwx_is_host_data( const void *base, size_t size )\n" in v)
check("Wine Mono / Unity Mono noticed (ios_wow_note_image, MADEIRA_WOW_UNITY_PLAIN)",
      "static void ios_wow_note_image(" in v and 'getenv( "MADEIRA_WOW_UNITY_PLAIN" )' in v)
check("MADEIRA_X64_RWX_PLAIN: 64-bit views of 64 KB or more", "MADEIRA_X64_RWX_PLAIN" in v and "view->size < 0x10000" in v)
check("PE image found by nearest MZ (ml348) whose view reaches it (round 624)",
      "ml348" in fn and "ios_mz_view_reaches(" in fn)
i = fn.find("anonymous RWX request (e.g. FEX's CodeBuffer")
check("mprotect_exec: anonymous RWX path", i >= 0)
anon = fn[i:] if i >= 0 else ""
check("anonymous RWX: pool slot from ios_anon_pool_offset", "ios_anon_pool_offset(" in fn)
check("anonymous RWX: copies existing bytes, then invalidates icache",
      "memcpy( rw_dst, src, size );" in anon and "sys_icache_invalidate" in anon)
check("anonymous RWX: vm_remap the pool's RX over the caller (FIXED | OVERWRITE)",
      re.search(r"vm_remap\(mach_task_self\(\),", anon) and "VM_FLAGS_OVERWRITE" in anon)
check("anonymous RWX: records the RW alias (ios_jit_anon_alias_add)",
      "ios_jit_anon_alias_add(base, alloc_size, (char *)jit_rw_base + offset)" in anon)
check("anonymous RWX: ARM64EC views marked (set_arm64ec_range)", "set_arm64ec_range(jit_base, alloc_size)" in anon)
check("anonymous RWX: a live VA is never re-backed (ml625)", "ml625" in anon)
check("alias table holds 4096 entries", re.search(r"#define IOS_JIT_MAX_ANON_ALIASES 4096\b", v))
check("ios_jit_anon_alias_find_cover exists (design B's Unix side)",
      re.search(r"\nint ios_jit_anon_alias_find_cover\(", v), "")
check("pool free list releases at pseudo-process exit (task #25)",
      "Pool reclamation (task #25)" in v and "process_exit_wrapper releases the dead process's ranges into a free list" in v)
check("non-image section views map MAP_SHARED without exec (map_file_into_view_ex)",
      "static NTSTATUS map_file_into_view_ex(" in v and "flags |= MAP_SHARED;   /* shared section" in v)

# 2. the store emulator
s = read("build/ntdll-unix/signal_arm64_ios.c")
check("signal_arm64_ios.c: store emulator looks writes up via ios_jit_anon_alias_lookup",
      s.count("ios_jit_anon_alias_lookup(") >= 3 and "rw_addr = ios_jit_anon_alias_lookup(fault_addr);" in s)

# 3. FEX and the app
f = read("FEX/Source/Windows/ARM64EC/IosJitAlias.cpp")
check("FEX IosJitAlias.cpp: 256 PE→pool entries", "constexpr int kMaxEntries = 256;" in f)
check("FEX Module.S translates through IosJitAlias", "IosJitAlias.cpp" in read("FEX/Source/Windows/ARM64EC/Module.S"))
j = read("app/Madeira/JITAllocator.h")
check("JITAllocator.h: dual-mapped region API",
      all(x in j for x in ("JITRegion *jit_region_create(size_t size);", "void *jit_region_rw_ptr(JITRegion *region);",
                           "void *jit_region_rx_ptr(JITRegion *region);")))
c = read("app/Madeira/ContentView.swift")
check("ContentView.swift: 896 MB standard pool, handed over as WINE_IOS_JIT_SIZE",
      "sessionPoolMB(standard: 896" in c and 'setenv("WINE_IOS_JIT_SIZE"' in c)

# 4. the page
d = read("docs/silverspot/jit-memory.md")
check("doc: SPDX header and Silverspot date", d.startswith("<!-- SPDX-License-Identifier: GPL-3.0-only -->\n<!-- Silverspot (2026-12-07)"))
for h in ("## The pool", "## How `PAGE_EXECUTE_*` is serviced", "## What that means for each runtime", "## Design",
          "### A. Executable section views backed by the pool", "### B. An RW alias query", "### C. Until A and B are built",
          "## Honest limits"):
    check("doc has " + h, ("\n" + h) in d)
check("doc says nothing ran on a device", "None of it has been run on a device" in d)
for a in ("mprotect_exec", "ios_guest_anon_rwx_is_host_data", "ios_anon_pool_offset", "ios_jit_anon_alias_add",
          "ios_jit_anon_alias_lookup", "ios_jit_anon_alias_find_cover", "IOS_JIT_MAX_ANON_ALIASES", "map_file_into_view_ex",
          "IosJitAlias.cpp", "jit_region_create"):
    check("doc cites " + a, a in d)
cat = read("build/tools/gen-config-catalog.py")
check("switch jit-section-views not built yet (spike: no catalog entry)", "jit-section-views" not in cat,
      "the switch exists now: update this check and the page")
check("CHANGES-Silverspot.md has the N0 entry", "### Native JIT memory inside Wine (roadmap N0, spike)" in read("CHANGES-Silverspot.md"))

print("RESULT " + ("ok" if ok else "FAIL"))
sys.exit(0 if ok else 1)
