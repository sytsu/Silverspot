#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): upstream FEX's faster PMULHRSW (FEX-2609, commit 61d94ac11 "Potential improvement for *PMULHRSW", MIT),
# applied at build time to the pinned FEX (brief C1's fallback: the rebase onto FEX-2611.1 is not done; this is one of its free wins).
"""PMULHRSW / VPMULHRSW (SSSE3/AVX: multiply signed words, round, keep the high half) become SMULL(2) + RSHRN(2) #15: two IR ops
for 64-bit registers and three for 128/256-bit instead of five and nine (shift right 14, add one, shift right one, narrow). Upstream
measured up to 2x in games that lean on it (FEX-2609 notes). Same results: (a*b + 2^14) >> 15 either way, the rounding shift doing the
add.

Adds the IR ops VRSHRN and VRSHRNPair (IR.json, before VSXTL), their ARM64 lowering (JIT/VectorOps.cpp, before DEF_OP(VSXTL)) and
the new PMULHRSWOpImpl body (OpcodeDispatcher/Vector.cpp). The IR op numbering moves, so the IR cache's files change with the build
(build/fex-ircache keys them by the build's date and time). Idempotent, all-or-nothing, fails by name when an anchor moves.
Usage: patch-fex-ios-upstream-pmulhrsw.py FEX-ROOT"""
from pathlib import Path
import sys

MARKER = "silverspot-pmulhrsw-v1"
root = Path(sys.argv[1])
files = {
    "ir": root / "FEXCore/Source/Interface/IR/IR.json",
    "jit": root / "FEXCore/Source/Interface/Core/JIT/VectorOps.cpp",
    "disp": root / "FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp",
}
text = {k: p.read_text() for k, p in files.items()}
if all(MARKER in t for t in text.values()):
    print("patch-fex-pmulhrsw: already applied"); sys.exit(0)

IR_ANCHOR = '      "FPR = VSXTL OpSize:#RegisterSize, OpSize:#ElementSize, FPR:$Vector": {\n'
IR_NEW = '''      "FPR = VRSHRN OpSize:#RegisterSize, OpSize:#ElementSize, FPR:$Vector, u8:$BitShift": {
        "TiedSource": 0,
        "Desc": ["Rounding shift right each element and then narrows to the next lower element size",
                 "Writes result to the bottom half of the destination register, upper half is zeroed",
                 "''' + MARKER + ''' (upstream FEX 61d94ac11)"
                ],
        "DestSize": "RegisterSize",
        "ElementSize": "ElementSize >> 1",
        "EmitValidation": [
          "ElementSize >= FEXCore::IR::OpSize::i16Bit && ElementSize <= FEXCore::IR::OpSize::i64Bit",
          "BitShift > 0 && BitShift <= IR::OpSizeAsBits(ElementSize)"
        ]
      },

      "FPR = VRSHRNPair OpSize:#RegisterSize, OpSize:#ElementSize, FPR:$VectorLower, FPR:$VectorUpper, u8:$BitShift": {
        "Desc": ["Rounding shift right and narrow a pair of vectors into one result"],
        "DestSize": "RegisterSize",
        "ElementSize": "ElementSize >> 1",
        "EmitValidation": [
          "RegisterSize == FEXCore::IR::OpSize::i128Bit || RegisterSize == FEXCore::IR::OpSize::i256Bit",
          "ElementSize >= FEXCore::IR::OpSize::i16Bit && ElementSize <= FEXCore::IR::OpSize::i64Bit",
          "BitShift > 0 && BitShift <= IR::OpSizeAsBits(ElementSize)"
        ]
      },
'''

JIT_ANCHOR = "DEF_OP(VSXTL) {\n"
JIT_NEW = '''// ''' + MARKER + ''': upstream FEX 61d94ac11 (tools/patch-fex-ios-upstream-pmulhrsw.py)
DEF_OP(VRSHRN) {
  const auto Op = IROp->C<IR::IROp_VRSHRN>();
  const auto OpSize = IROp->Size;

  const auto BitShift = Op->BitShift;
  const auto SubRegSize = ConvertSubRegSize4(IROp);
  const auto Is256Bit = OpSize == IR::OpSize::i256Bit;
  LOGMAN_THROW_A_FMT(!Is256Bit || HostSupportsSVE256, "Need SVE256 support in order to use {} with 256-bit operation", __func__);

  const auto Dst = GetVReg(Node);
  const auto Vector = GetVReg(Op->Vector);

  if (HostSupportsSVE256 && Is256Bit) {
    rshrnb(SubRegSize, Dst.Z(), Vector.Z(), BitShift);
    uzp1(SubRegSize, Dst.Z(), Dst.Z(), Dst.Z());
  } else {
    rshrn(SubRegSize, Dst.D(), Vector.D(), BitShift);
  }
}

DEF_OP(VRSHRNPair) {
  const auto Op = IROp->C<IR::IROp_VRSHRNPair>();
  const auto OpSize = IROp->Size;

  const auto BitShift = Op->BitShift;
  const auto SubRegSize = ConvertSubRegSize4(IROp);
  const auto Is256Bit = OpSize == IR::OpSize::i256Bit;
  LOGMAN_THROW_A_FMT(!Is256Bit || HostSupportsSVE256, "Need SVE256 support in order to use {} with 256-bit operation", __func__);

  const auto Dst = GetVReg(Node);
  const auto VectorLower = GetVReg(Op->VectorLower);
  auto VectorUpper = GetVReg(Op->VectorUpper);

  if (HostSupportsSVE256 && Is256Bit) {
    rshrnb(SubRegSize, VTMP1.Z(), VectorLower.Z(), BitShift);
    rshrnb(SubRegSize, VTMP2.Z(), VectorUpper.Z(), BitShift);
    uzp1(SubRegSize, Dst.Z(), VTMP1.Z(), VTMP2.Z());
  } else {
    if (Dst == VectorUpper) {
      // RSHRN writes the lower half and would destroy the upper input.
      mov(VTMP1.Q(), VectorUpper.Q());
      VectorUpper = VTMP1;
    }

    rshrn(SubRegSize, Dst.D(), VectorLower.D(), BitShift);
    rshrn2(SubRegSize, Dst.Q(), VectorUpper.Q(), BitShift);
  }
}

'''

DISP_OLD = '''Ref OpDispatchBuilder::PMULHRSWOpImpl(OpSize Size, Ref Src1, Ref Src2) {
  Ref Res {};
  if (Size == OpSize::i64Bit) {
    // Implementation is more efficient for 8byte registers
    Res = _VSMull(Size << 1, OpSize::i16Bit, Src1, Src2);
    Res = _VSShrI(Size << 1, OpSize::i32Bit, Res, 14);
    auto OneVector = _VectorImm(Size << 1, OpSize::i32Bit, 1);
    Res = _VAdd(Size << 1, OpSize::i32Bit, Res, OneVector);
    return _VUShrNI(Size << 1, OpSize::i32Bit, Res, 1);
  } else {
    // 128-bit and 256-bit are less efficient
    Ref ResultLow;
    Ref ResultHigh;

    ResultLow = _VSMull(Size, OpSize::i16Bit, Src1, Src2);
    ResultHigh = _VSMull2(Size, OpSize::i16Bit, Src1, Src2);

    ResultLow = _VSShrI(Size, OpSize::i32Bit, ResultLow, 14);
    ResultHigh = _VSShrI(Size, OpSize::i32Bit, ResultHigh, 14);
    auto OneVector = _VectorImm(Size, OpSize::i32Bit, 1);

    ResultLow = _VAdd(Size, OpSize::i32Bit, ResultLow, OneVector);
    ResultHigh = _VAdd(Size, OpSize::i32Bit, ResultHigh, OneVector);

    // Combine the results
    Res = _VUShrNI(Size, OpSize::i32Bit, ResultLow, 1);
    return _VUShrNI2(Size, OpSize::i32Bit, Res, ResultHigh, 1);
  }
}
'''
DISP_NEW = '''Ref OpDispatchBuilder::PMULHRSWOpImpl(OpSize Size, Ref Src1, Ref Src2) {
  // ''' + MARKER + ''': upstream FEX 61d94ac11 (tools/patch-fex-ios-upstream-pmulhrsw.py)
  if (Size == OpSize::i64Bit) {
    // Implementation is more efficient for 8byte registers
    Ref Res = _VSMull(Size << 1, OpSize::i16Bit, Src1, Src2);
    return _VRSHRN(Size << 1, OpSize::i32Bit, Res, 15);
  } else {
    Ref ResultLow = _VSMull(Size, OpSize::i16Bit, Src1, Src2);
    Ref ResultHigh = _VSMull2(Size, OpSize::i16Bit, Src1, Src2);
    return _VRSHRNPair(Size, OpSize::i32Bit, ResultLow, ResultHigh, 15);
  }
}
'''

missing = []
if text["ir"].count(IR_ANCHOR) != 1: missing.append("IR.json: the VSXTL op")
if text["jit"].count(JIT_ANCHOR) != 1: missing.append("VectorOps.cpp: DEF_OP(VSXTL)")
if text["disp"].count(DISP_OLD) != 1: missing.append("Vector.cpp: PMULHRSWOpImpl as at FEX-2607")
if "IROp_VRSHRN" in text["jit"] or '"FPR = VRSHRN ' in text["ir"]: missing.append("VRSHRN is already in this FEX (a newer pin: drop this patch)")
if missing:
    print("patch-fex-pmulhrsw: not applied: " + "; ".join(missing)); sys.exit(1)

text["ir"] = text["ir"].replace(IR_ANCHOR, IR_NEW + IR_ANCHOR)
text["jit"] = text["jit"].replace(JIT_ANCHOR, JIT_NEW + JIT_ANCHOR)
text["disp"] = text["disp"].replace(DISP_OLD, DISP_NEW)
for k, p in files.items():
    p.write_text(text[k])
print("patch-fex-pmulhrsw: VRSHRN / VRSHRNPair and the shorter PMULHRSW (upstream FEX 61d94ac11)")
