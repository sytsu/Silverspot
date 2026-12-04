#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): upstream FEX's inline SSE4.2 string instructions (FEX-2609, commit 638329278 "Inlined PCMPXSTRX", MIT,
# tools/fex-upstream/638329278-pcmpxstrx.patch without its unit-test files), at build time, behind MADEIRA_FEX_PCMPX_INLINE (default off).
"""PCMPESTRI/PCMPESTRM/PCMPISTRI/PCMPISTRM (and their VEX forms) are translated to inline vector code instead of a call into a C++
helper per instruction: upstream measured about 10x on the instructions themselves (string search, JSON and XML parsers, some CRT
string functions). The upstream change replaces OpDispatchBuilder::PCMPXSTRXOpImpl; this keeps the old body as
SilverspotPCMPXSTRXHelperOpImpl and uses it unless MADEIRA_FEX_PCMPX_INLINE=1 when the program starts, so without the switch the
translation is the one before, instruction for instruction. Default off until tried on a device. Log: none (translation only).

Applies after the iOS overlays and patch-fex-ios-upstream-pmulhrsw.py (it touches IR.json, JIT/VectorOps.cpp and
OpcodeDispatcher/Vector.cpp after them). Idempotent; all-or-nothing; fails by name. Usage: patch-fex-ios-upstream-pcmpxstrx.py FEX-ROOT"""
from pathlib import Path
import re
import subprocess
import sys

MARKER = "silverspot-pcmpxstrx-v1"
root = Path(sys.argv[1])
patch = Path(__file__).resolve().parent / "fex-upstream/638329278-pcmpxstrx.patch"
vec = root / "FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp"
hdr = root / "FEXCore/Source/Interface/Core/OpcodeDispatcher.h"
v = vec.read_text()
if MARKER in v:
    print("patch-fex-ios-upstream-pcmpxstrx: already applied"); sys.exit(0)

SIG = "void OpDispatchBuilder::PCMPXSTRXOpImpl(OpcodeArgs, bool IsExplicit, bool IsMask, bool IsAVX) {\n"
DECL = "  void PCMPXSTRXOpImpl(OpcodeArgs, bool IsExplicit, bool IsMask, bool IsAVX);\n"
h = hdr.read_text()
if v.count(SIG) != 1 or h.count(DECL) != 1 or "_VPCMPISTRX(Src1, Src2, Control)" not in v:
    print("patch-fex-ios-upstream-pcmpxstrx: not applied: PCMPXSTRXOpImpl is not FEX-2607's (Vector.cpp / OpcodeDispatcher.h)"); sys.exit(1)
if "PCMPXSTRXEqualOrdered" in v:
    print("patch-fex-ios-upstream-pcmpxstrx: not applied: this FEX already has it (a newer pin: drop this patch)"); sys.exit(1)
start = v.index(SIG)
end = v.index("\n}\n", start) + 3
old = v[start:end]

# Upstream's change adds a named vector constant (bytes 0..15), which grows CpuStateFrame and moves the fields BCD's Module.S reads at
# fixed offsets (IOS_FRAME_CPU_AREA and the rest). Its three hunks for that (IR.h, CPUBackend.cpp, IRDumper.cpp) are left out, and
# the byte index is made from the two u16 index constants the pinned FEX has (UZP1 of their even bytes gives 0..15).
EXCLUDE = ["FEXCore/include/FEXCore/IR/IR.h", "FEXCore/Source/Interface/Core/CPUBackend.cpp", "FEXCore/Source/Interface/IR/IRDumper.cpp"]
U8_OLD = "Ref Indices = LoadAndCacheNamedVectorConstant(OpSize::i128Bit, IsWords ? NAMED_VECTOR_INCREMENTAL_U16_INDEX : NAMED_VECTOR_INCREMENTAL_U8_INDEX);\n"
U8_NEW = ("Ref Indices = IsWords ? LoadAndCacheNamedVectorConstant(OpSize::i128Bit, NAMED_VECTOR_INCREMENTAL_U16_INDEX) :\n"
          "                         _VUnZip(OpSize::i128Bit, OpSize::i8Bit,\n"
          "                                 LoadAndCacheNamedVectorConstant(OpSize::i128Bit, NAMED_VECTOR_INCREMENTAL_U16_INDEX),\n"
          "                                 LoadAndCacheNamedVectorConstant(OpSize::i128Bit, NAMED_VECTOR_INCREMENTAL_U16_INDEX_UPPER)); // "
          + MARKER + ": bytes 0..15 without a new constant\n")

def git_apply(*extra):
    return subprocess.run(["git", "-C", str(root), "apply", *[f"--exclude={e}" for e in EXCLUDE], *extra, str(patch)],
                          capture_output=True, text=True)

r = git_apply("--check")
if r.returncode != 0:
    print("patch-fex-ios-upstream-pcmpxstrx: not applied: the upstream change does not apply here: " + r.stderr.strip().splitlines()[0]); sys.exit(1)
r = git_apply()
if r.returncode != 0:
    print("patch-fex-ios-upstream-pcmpxstrx: git apply failed: " + r.stderr.strip()); sys.exit(1)

v = vec.read_text()
h = hdr.read_text()
if v.count(SIG) != 1 or h.count(DECL) != 1:
    git_apply("-R")
    print("patch-fex-ios-upstream-pcmpxstrx: not applied: the upstream PCMPXSTRXOpImpl was not where expected (reverted)"); sys.exit(1)

# Adaptation to the pinned FEX: its vector bitwise ops still take an element size (upstream dropped it after 2607), which bitwise
# operations ignore; the new string-instruction code gets OpSize::i8Bit, as the pinned dispatcher passes elsewhere.
ns = v.index("Ref OpDispatchBuilder::PCMPXSTRXSaturateExplicitLength(")
ne = v.index("\n}\n", v.index(SIG)) + 3
region, n = re.subn(r"(_V(?:And|Andn|Or|Orn|Xor|Not)\()([^,()]+), ", r"\1\2, OpSize::i8Bit, ", v[ns:ne])
v = v[:ns] + region + v[ne:]
if v.count(U8_OLD) != 1:
    git_apply("-R")
    print("patch-fex-ios-upstream-pcmpxstrx: not applied: upstream's byte-index constant load was not found (reverted)"); sys.exit(1)
v = v.replace(U8_OLD, U8_NEW)

helper = old.replace("void OpDispatchBuilder::PCMPXSTRXOpImpl(", "void OpDispatchBuilder::SilverspotPCMPXSTRXHelperOpImpl(", 1)
gate = f"""// {MARKER} (tools/patch-fex-ios-upstream-pcmpxstrx.py): upstream FEX 638329278 inlines the SSE4.2 string instructions; the
// translation before it (one call into the C++ helper per instruction) stays the default until MADEIRA_FEX_PCMPX_INLINE=1.
static bool SilverspotPcmpxInline() {{
  static const bool On = [] {{
    const char* Env = getenv("MADEIRA_FEX_PCMPX_INLINE");
    return Env && Env[0] == '1';
  }}();
  return On;
}}

{helper}
"""
v = v.replace(SIG, gate + SIG + "  if (!SilverspotPcmpxInline()) {\n    SilverspotPCMPXSTRXHelperOpImpl(Op, IsExplicit, IsMask, IsAVX);\n    return;\n  }\n", 1)
h = h.replace(DECL, DECL + "  void SilverspotPCMPXSTRXHelperOpImpl(OpcodeArgs, bool IsExplicit, bool IsMask, bool IsAVX); // " + MARKER + "\n", 1)
if "#include <cstdlib>" not in v:
    v = v.replace("#include ", "#include <cstdlib>\n#include ", 1)
vec.write_text(v)
hdr.write_text(h)
print("patch-fex-ios-upstream-pcmpxstrx: inline SSE4.2 string instructions with MADEIRA_FEX_PCMPX_INLINE=1 (upstream FEX 638329278); off: as before")
