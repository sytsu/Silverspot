#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): two small upstream FEX changes from FEX-2612, at build time, each behind its own switch (default off).
"""Upstream FEX, taken as its authors wrote them (MIT), into BCD's pinned FEX (c2c6997, FEX-2607 based):

* 604f0188f "OpcodeDispatcher: Lower SHUFPS with matching sources as PSHUFD" (FEX-2612). SHUFPS xmm, xmm, imm with both sources
  the same register is a one-source shuffle, so it can take PSHUFD's lowering (Single128Bit4ByteVectorShuffle): a broadcast is one
  DUP instead of DUP + DUP + ZIP1, and the TBL fallback needs one table register instead of two. MSVC emits this form for float
  shuffles all the time (upstream counted 6,554 of them in one game's executable, its skeleton transform hot under FEX).
  Here only with MADEIRA_FEX_SHUFPS_SAME=1 when the program starts; off, SHUFOpImpl is exactly as before. The results are the same
  either way (a shuffle is a shuffle), so the translation cache's entries from either state stay correct.
* ba800514b "wow64/arm64ec: Stop tracking reserve only allocations" (FEX-2612). NtAllocateVirtualMemory with MEM_RESERVE and no
  MEM_COMMIT makes no memory usable, so the invalidation tracker need not hear about it (the commit that follows is reported on
  its own). .NET, Unity and Unreal reserve large ranges up front; each such reserve was a pass through the tracker's intervals.
  Here only with MADEIRA_FEX_RESERVE_UNTRACKED=1 (read in ProcessInit / BTCpuProcessInit after InitCRTProcess, never in the hook);
  off, NotifyMemoryAlloc / BTCpuNotifyMemoryAlloc report every allocation as before.

Runs after BCD's overlays that edit the same functions (notify-nocpuarea, process-term), whose lines it does not touch.
Idempotent; all-or-nothing; fails by name. Usage: patch-fex-ios-upstream-2612.py FEX-ROOT"""
from pathlib import Path
import sys

MARKER = "silverspot-upstream-2612-v1"
root = Path(sys.argv[1])
VEC = root / "FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp"
EC = root / "Source/Windows/ARM64EC/Module.cpp"
WOW = root / "Source/Windows/WOW64/Module.cpp"
files = {p: p.read_text() for p in (VEC, EC, WOW)}
if all(MARKER in t for t in files.values()):
    print("patch-fex-ios-upstream-2612: already applied"); sys.exit(0)
if any(MARKER in t for t in files.values()):
    sys.exit("patch-fex-ios-upstream-2612: partly applied; restore the FEX files and run it again")

SHUF_OLD = '''  const auto SingleLane = [&](Ref LHS, Ref RHS, uint32_t LaneShuffle) -> Ref {
    if (LHS == RHS && LaneShuffle == 0) {
'''
SHUF_NEW = '''  const auto SingleLane = [&](Ref LHS, Ref RHS, uint32_t LaneShuffle) -> Ref {
    if (LHS == RHS && ElementSize == OpSize::i32Bit && SilverspotShufpsSame()) {   // ''' + MARKER + ''' (upstream 604f0188f)
      // With matching sources SHUFPS is PSHUFD: every immediate has a single-source implementation, e.g. a broadcast
      // is one DUP instead of DUP+DUP+ZIP1, and the TBL fallback needs one table register instead of two.
      // Compilers emit this a lot for float data, where PSHUFD would cross into the integer domain on x86.
      return Single128Bit4ByteVectorShuffle(LHS, LaneShuffle);
    }
    if (LHS == RHS && LaneShuffle == 0) {
'''
SHUF_HEAD = "Ref OpDispatchBuilder::SHUFOpImpl(IR::OpSize DstSize, IR::OpSize ElementSize, Ref Src1, Ref Src2, uint8_t Shuffle) {\n"
SHUF_HELPER = '''// ''' + MARKER + ''' (tools/patch-fex-ios-upstream-2612.py): read once, when the first SHUFPS is translated.
static bool SilverspotShufpsSame() {
  static const bool On = [] {
    const char* Env = getenv("MADEIRA_FEX_SHUFPS_SAME");
    return Env && Env[0] == '1';
  }();
  return On;
}

'''

RES_OLD = '''    // MEM_RESET(_UNDO) ignores the passed permissions
    if (!Status && !(Type & (MEM_RESET | MEM_RESET_UNDO))) {
'''
RES_NEW = '''    // MEM_RESET(_UNDO) ignores the passed permissions
    // ''' + MARKER + ''' (upstream ba800514b): with MADEIRA_FEX_RESERVE_UNTRACKED=1, a reserve without a commit is not reported;
    // nothing can use that memory until the commit, which is reported on its own.
    if (!Status && !(Type & (MEM_RESET | MEM_RESET_UNDO)) &&
        !(SilverspotReserveUntracked && (Type & (MEM_COMMIT | MEM_RESERVE)) == MEM_RESERVE)) {
'''
RES_HELPER = '''// ''' + MARKER + ''' (tools/patch-fex-ios-upstream-2612.py): MADEIRA_FEX_RESERVE_UNTRACKED, read once at process init right after
// the CRT's environment is set up (not in the hook: getenv there could wait on the CRT's lock from inside an allocation).
static bool SilverspotReserveUntracked = false;

'''
CRT = "  FEX::Windows::InitCRTProcess();\n"
CRT_NEW = CRT + '''  {   // ''' + MARKER + '''
    const char* Env = getenv("MADEIRA_FEX_RESERVE_UNTRACKED");
    SilverspotReserveUntracked = Env && Env[0] == '1';
  }
'''
INITS = {EC: "NTSTATUS ProcessInit() {\n", WOW: "void BTCpuProcessInit() {\n"}
HEADS = {EC: "void NotifyMemoryAlloc(void* Address, SIZE_T Size, ULONG Type, ULONG Prot, BOOL After, NTSTATUS Status) {\n",
         WOW: "void BTCpuNotifyMemoryAlloc(void* Address, SIZE_T Size, ULONG Type, ULONG Prot, BOOL After, ULONG Status) {\n"}

missing = []
v = files[VEC]
if v.count(SHUF_OLD) != 1: missing.append(f"{VEC.name}: SHUFOpImpl's SingleLane head")
if v.count(SHUF_HEAD) != 1: missing.append(f"{VEC.name}: SHUFOpImpl's definition")
if "Single128Bit4ByteVectorShuffle(Ref Src, uint8_t Shuffle)" not in v: missing.append(f"{VEC.name}: Single128Bit4ByteVectorShuffle")
for p, head in HEADS.items():
    t = files[p]
    if t.count(head) != 1:
        missing.append(f"{p.parent.name}/{p.name}: {head.split('(')[0].split()[-1]}")
        continue
    body = t[t.index(head):]
    body = body[:body.index("\n}\n")]
    if body.count(RES_OLD) != 1: missing.append(f"{p.parent.name}/{p.name}: the MEM_RESET check in {head.split('(')[0].split()[-1]}")
    if t.count(CRT) != 1 or t.count(INITS[p]) != 1 or not t.index(INITS[p]) < t.index(CRT) < t.index(INITS[p]) + 4000:
        missing.append(f"{p.parent.name}/{p.name}: InitCRTProcess() in {INITS[p].split('(')[0].split()[-1]}")
if missing:
    sys.exit("patch-fex-ios-upstream-2612: anchors not found (FEX changed?):\n  " + "\n  ".join(missing))

v = v.replace(SHUF_OLD, SHUF_NEW).replace(SHUF_HEAD, SHUF_HELPER + SHUF_HEAD)
if "#include <cstdlib>" not in v:
    v = v.replace("#include <cstdint>\n", "#include <cstdint>\n#include <cstdlib>\n", 1)
files[VEC] = v
for p, head in HEADS.items():
    t = files[p]
    i = t.index(head)
    j = i + t[i:].index("\n}\n")
    t = t[:i] + t[i:j].replace(RES_OLD, RES_NEW) + t[j:]
    i = min(i, t.index(INITS[p]))   # the flag is defined before both functions that use it
    k = t.rfind("\n\n", 0, i) + 2   # before the function and any comment right above it
    t = t[:k] + RES_HELPER + t[k:]
    files[p] = t.replace(CRT, CRT_NEW)
for p, t in files.items():
    p.write_text(t)
print("patch-fex-ios-upstream-2612: SHUFPS with one source as PSHUFD with MADEIRA_FEX_SHUFPS_SAME=1 (upstream FEX 604f0188f); "
      "reserve-only allocations untracked with MADEIRA_FEX_RESERVE_UNTRACKED=1 (upstream FEX ba800514b); off: as before")
