#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): upstream FEX's inline 128-by-64-bit divide (FEX-2611, commits 9f7913edb, 01b344b44, eedb8be51, MIT; the
# code is tools/fex-upstream/divllu-FEX-2611.1.cpp, unchanged), at build time, behind MADEIRA_FEX_INLINE_DIV (default off).
"""x86-64 DIV/IDIV r/m64 divides RDX:RAX by a 64-bit value. FEX does it with one udiv/sdiv when RDX is zero (or RAX's sign), and
otherwise calls a C++ helper (LUDIVHandler / LDIVHandler: a call, a spill of the link register, the helper's 128-bit division).
Upstream replaced that call with inline Knuth long division (libdivide's divllu, public domain), about 4x faster on that path.
Code that hits it: 128-bit muldiv (timer scaling like QueryPerformanceCounter * 10^7 / frequency, fixed-point maths, hashing).

The pinned FEX keeps its helper call; this adds Arm64JITCore::EmitDivllu (before DEF_OP(Div), declared in JITClass.h) and, in the
64-bit cases of DEF_OP(Div) and DEF_OP(UDiv), emits upstream's inline long division when MADEIRA_FEX_INLINE_DIV=1 at program start,
else the helper call exactly as before. Upstream's divide-by-zero branch (to the 64-bit path, which gives 0 like the helper) comes
with the inline one only. Idempotent; all-or-nothing; fails by name. Usage: patch-fex-ios-upstream-divllu.py FEX-ROOT"""
from pathlib import Path
import sys

MARKER = "silverspot-divllu-v1"
root = Path(sys.argv[1])
alu_p = root / "FEXCore/Source/Interface/Core/JIT/ALUOps.cpp"
cls_p = root / "FEXCore/Source/Interface/Core/JIT/JITClass.h"
alu, cls = alu_p.read_text(), cls_p.read_text()
if MARKER in alu:
    print("patch-fex-ios-upstream-divllu: already applied"); sys.exit(0)

src = (Path(__file__).resolve().parent / "fex-upstream/divllu-FEX-2611.1.cpp").read_text()
sec = {}
for part in src.split("//@@ ")[1:]:
    name, _, body = part.partition("\n")
    sec[name.strip()] = body
emit = sec["EmitDivllu"]
inner = lambda b: "".join(l + "\n" for l in b.splitlines() if l not in ("    {", "      // Skip 64-bit path"))

OLD = '''    // Long divide
    {
      mov(EmitSize, TMP1, Upper);
      mov(EmitSize, TMP2, Lower);
      mov(EmitSize, TMP3, Divisor);

      ldr(TMP4, STATE, offsetof(FEXCore::Core::CpuStateFrame, Pointers.{h}));

      str<ARMEmitter::IndexType::PRE>(ARMEmitter::XReg::lr, ARMEmitter::Reg::rsp, -16);
      blr(TMP4);
      ldr<ARMEmitter::IndexType::POST>(ARMEmitter::XReg::lr, ARMEmitter::Reg::rsp, 16);

      // Move results to the destination registers
      mov(EmitSize, Quotient, TMP1);
      mov(EmitSize, Remainder, TMP2);

      // Skip 64-bit path
      (void)b(&LongDIVRet);
    }
'''
DIV_OLD, UDIV_OLD = OLD.replace("{h}", "LDIVHandler"), OLD.replace("{h}", "LUDIVHandler")
ANCHOR = "DEF_OP(Div) {\n"
DECL = "  void EmitTFCheck();\n"
missing = []
if alu.count(DIV_OLD) != 1: missing.append("ALUOps.cpp: DEF_OP(Div)'s helper call as at FEX-2607")
if alu.count(UDIV_OLD) != 1: missing.append("ALUOps.cpp: DEF_OP(UDiv)'s helper call as at FEX-2607")
if alu.count(ANCHOR) != 1: missing.append("ALUOps.cpp: DEF_OP(Div)")
if cls.count(DECL) != 1: missing.append("JITClass.h: EmitTFCheck()")
if "EmitDivllu" in alu or "EmitDivllu" in cls: missing.append("EmitDivllu is already in this FEX (a newer pin: drop this patch)")
if not emit.lstrip().startswith("// Divide a uint128_t") or "void Arm64JITCore::EmitDivllu(" not in emit:
    missing.append("tools/fex-upstream/divllu-FEX-2611.1.cpp: its EmitDivllu section")
if "EmitDivllu(Quotient, Remainder, AbsUpper, AbsLower, AbsDivisor);" not in sec.get("Div", "") or \
   "EmitDivllu(Quotient, Remainder, Upper, Lower, Divisor);" not in sec.get("UDiv", ""):
    missing.append("tools/fex-upstream/divllu-FEX-2611.1.cpp: its Div / UDiv sections")
if missing:
    print("patch-fex-ios-upstream-divllu: not applied: " + "; ".join(missing)); sys.exit(1)

def gated(old, body):
    return ("    // Long divide (" + MARKER + ": upstream FEX's inline division with MADEIRA_FEX_INLINE_DIV=1, else the helper call)\n"
            "    if (SilverspotInlineDiv()) {\n"
            "      // The x86 instruction raises #DE when the divisor is zero which we don't do.\n"
            "      (void)cbz(EmitSize, Divisor, &Only64Bit);\n"
            + inner(body) +
            "      // Skip 64-bit path\n"
            "      (void)b(&LongDIVRet);\n"
            "    } else\n" + old.split("\n", 1)[1])

helper = f"""// {MARKER} (tools/patch-fex-ios-upstream-divllu.py): read once, when the first 128-bit divide is translated.
static bool SilverspotInlineDiv() {{
  static const bool On = [] {{
    const char* Env = getenv("MADEIRA_FEX_INLINE_DIV");
    return Env && Env[0] == '1';
  }}();
  return On;
}}

"""
alu = alu.replace(DIV_OLD, gated(DIV_OLD, sec["Div"]))
alu = alu.replace(UDIV_OLD, gated(UDIV_OLD, sec["UDiv"]))
alu = alu.replace(ANCHOR, helper + emit.rstrip("\n") + "\n\n" + ANCHOR)
if "#include <cstdlib>" not in alu:
    alu = alu.replace("#include ", "#include <cstdlib>\n#include ", 1)
cls = cls.replace(DECL, DECL + "\n  void EmitDivllu(ARMEmitter::Register Quotient, ARMEmitter::Register Remainder, ARMEmitter::Register Upper,\n"
                  "                  ARMEmitter::Register Lower, ARMEmitter::Register Divisor); // " + MARKER + "\n")
alu_p.write_text(alu)
cls_p.write_text(cls)
print("patch-fex-ios-upstream-divllu: inline 128-bit DIV/IDIV with MADEIRA_FEX_INLINE_DIV=1 (upstream FEX 9f7913edb, 01b344b44); off: the helper call")
