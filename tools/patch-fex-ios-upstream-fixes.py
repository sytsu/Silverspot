#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): twenty-four upstream FEX bug fixes into the pinned FEX, at build time.
"""Upstream FEX bug fixes (MIT) into BCD's pinned FEX (c2c6997, FEX-2607 based), code verbatim from upstream; no switch.

Taken (commit: title; what it fixes for a game):
  3d65c030a  32-bit CMPXCHG with EAX as the destination operand wrote the unextended 64-bit value
  4d7890142  MOVD with an extra 0x66 prefix moved 16 bits instead of 32
  54263bb5a  32-bit MulH (the high half of a 32x32 multiply) multiplied in 32 bits, so the high half was lost
  655102fc7  PDEP gave a wrong result when the destination register is also a source
  6646a5cc7  SHLD of a 16-bit operand by an immediate 16 did not set the carry flag
  6ebcf6545  CVTPD2DQ/CVTTPD2DQ lost precision on hosts without SVE (every Apple chip)
  fe08b9684  CVTTSS2SI with an extra 0x66 prefix stored a 16-bit result
  852e93aa7  Core: the forced-TSO instruction lookup dereferenced the end iterator
  9e26c5764  x87 stack pass: isValid() tested the wrong field of the slot
  517a1836e  ARM64EC: ThreadTerm read a thread's context without THREAD_GET_CONTEXT access or context flags
  b9fc587ac  CPUID: a CPU number past the per-CPU table read past its end (crash)
  eb7a9f233  CPUID: the HTT bit and Windows' MaximumProcessors now match the reported core count
  65da98d64  CPUID 0x80000008: ApicIdSize is a bit count, not the core count rounded up
  849d60253  CPUID: the MIDR walk for the little-core check indexed the wrong entry
  f5ae88859  SetFilePointerEx(FILE_END) ignored the distance (the WinAPI shim)
  cf2f831ad  a forced assert inside FEX ends the process (0x42) instead of being passed to the game as an exception
  5080c6ffc  an unaligned indexed context load/store added the base offset twice
  613e9ef70  setting round-up/round-down left the other rounding bit of FPCR as it was
  9e8e87bbb  the telemetry store-exclusive used one register for both status and value (unpredictable on ARM)
  34a87cc94  LEA with a register operand (an illegal encoding) decoded instead of raising #UD
  ea67665bb  INT 0x2C reaches the game as STATUS_ASSERTION_FAILURE (Windows' __int2c)
  85efb47a3  INT 3 in its two-byte form (CD 03) reaches the game as a breakpoint, as on Windows
  635befb4c  BLSMSK and BLSR on 32-bit operands computed the carry flag from 64 bits
  8ed4c52d5  a MOVQ between the same MMX register skipped the switch into MMX state

Not taken: 9d18ecc5c (RDTSCP as an unimplemented op under Wine while CPUID still advertises it), 7d0cf9b16 (no effect: iOS has its
own FEX_IOS_HOST path), 21b8f8e20/e4e45bcc5/7236c2bf0 (the x87 stack pass, which BCD's x87-exact changes rework), 8e6060827 (SWAPGS,
not reachable from a game), 38c9f14db (no code change), b21a8dafa (its new text contains the old, so it cannot be made idempotent
here), 35bc50206 (refactor), b5660c8a9 (the ProcessorID path it fixes is the Linux one; a Windows build stops before it), and
6646a5cc7's unit-test hunks (FEX's test data, not built).

Idempotent: a hunk whose new text is in and old text out counts as already in. Any other hunk fails by commit and title, and then
nothing is written. Usage: patch-fex-ios-upstream-fixes.py FEX-ROOT"""
from pathlib import Path
import sys

HUNKS = [
    ('3d65c030a', 'FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp',
     '        // This allows us to only hit the ZEXT case on failure\n        Ref RAXResult = NZCVSelect(OpSize::i64Bit, CondClass::EQ, Src3, Src1Lower);\n\n        // When the size is 4 we need to make sure not zext the GPR when the comparison fails\n        StoreGPRRegister(X86State::REG_RAX, RAXResult);\n      } else {\n        StoreGPRRegister(X86State::REG_RAX, Src1Lower, Size);\n',
     '        // This allows us to only hit the ZEXT case on failure\n        Ref RAXResult = NZCVSelect(OpSize::i64Bit, CondClass::EQ, Src3, Src1Lower);\n\n        StoreGPRRegister(X86State::REG_RAX, RAXResult);\n      } else {\n        StoreGPRRegister(X86State::REG_RAX, Src1Lower, Size);\n'),
    ('3d65c030a', 'FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp',
     '    if (GPRSize == OpSize::i64Bit && Size == OpSize::i32Bit) {\n      Src2Lower = _Bfe(GPRSize, IR::OpSizeAsBits(Size), 0, Src2);\n    }\n    Ref DestResult = Trivial ? Src2 : NZCVSelect(OpSize::i64Bit, CondClass::EQ, Src2Lower, Src1);\n\n    // Store in to GPR Dest\n    if (GPRSize == OpSize::i64Bit && Size == OpSize::i32Bit) {\n',
     '    if (GPRSize == OpSize::i64Bit && Size == OpSize::i32Bit) {\n      Src2Lower = _Bfe(GPRSize, IR::OpSizeAsBits(Size), 0, Src2);\n    }\n    Ref DestResult = Trivial ? Src2Lower : NZCVSelect(OpSize::i64Bit, CondClass::EQ, Src2Lower, Src1);\n\n    // Store in to GPR Dest\n    if (GPRSize == OpSize::i64Bit && Size == OpSize::i32Bit) {\n'),
    ('4d7890142', 'FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp',
     '    if (Op->Src[0].IsGPR()) {\n      // Loading from GPR and moving to Vector.\n      Ref Src = LoadSourceFPR_WithOpSize(Op, Op->Src[0], GetGPROpSize(), Op->Flags);\n      // zext to 128bit\n      Result = _VCastFromGPR(OpSize::i128Bit, OpSizeFromSrc(Op), Src);\n    } else {\n      // Loading from Memory as a scalar. Zero extend\n      Result = LoadSourceFPR(Op, Op->Src[0], Op->Flags);\n    }\n\n    StoreResult_WithAVXInsert(VectorType, RegClass::FPR, Op, Result);\n',
     '    if (Op->Src[0].IsGPR()) {\n      // Loading from GPR and moving to Vector.\n      Ref Src = LoadSourceFPR_WithOpSize(Op, Op->Src[0], GetGPROpSize(), Op->Flags);\n\n      const auto SrcSize = std::max(OpSize::i32Bit, OpSizeFromSrc(Op));\n      // zext to 128bit\n      Result = _VCastFromGPR(OpSize::i128Bit, SrcSize, Src);\n    } else {\n      // Loading from Memory as a scalar. Zero extend\n\n      const auto SrcSize = std::max(OpSize::i32Bit, OpSizeFromSrc(Op));\n      Result = LoadSourceFPR_WithOpSize(Op, Op->Src[0], SrcSize, Op->Flags);\n    }\n\n    StoreResult_WithAVXInsert(VectorType, RegClass::FPR, Op, Result);\n'),
    ('4d7890142', 'FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp',
     '    Ref Src = LoadSourceFPR(Op, Op->Src[0], Op->Flags);\n\n    if (Op->Dest.IsGPR()) {\n      const auto ElementSize = OpSizeFromDst(Op);\n      // Extract element from GPR. Zero extending in the process.\n      Src = _VExtractToGPR(OpSizeFromSrc(Op), ElementSize, Src, 0);\n      StoreResultGPR(Op, Op->Dest, Src);\n    } else {\n      // Storing first element to memory.\n      Ref Dest = LoadSourceGPR(Op, Op->Dest, Op->Flags, {.LoadData = false});\n      _StoreMemFPR(OpSizeFromDst(Op), Dest, Src, OpSize::i8Bit);\n    }\n  }\n}\n',
     '    Ref Src = LoadSourceFPR(Op, Op->Src[0], Op->Flags);\n\n    if (Op->Dest.IsGPR()) {\n      const auto DstSize = std::max(OpSize::i32Bit, OpSizeFromDst(Op));\n\n      // Extract element from GPR. Zero extending in the process.\n      Src = _VExtractToGPR(OpSizeFromSrc(Op), DstSize, Src, 0);\n      StoreResultGPR(Op, Op->Dest, Src);\n\n      StoreResultGPR_WithOpSize(Op, Op->Dest, Src, DstSize);\n    } else {\n      const auto DstSize = std::max(OpSize::i32Bit, OpSizeFromDst(Op));\n\n      // Storing first element to memory.\n      Ref Dest = LoadSourceGPR(Op, Op->Dest, Op->Flags, {.LoadData = false});\n      _StoreMemFPR(DstSize, Dest, Src, OpSize::i8Bit);\n    }\n  }\n}\n'),
    ('54263bb5a', 'FEXCore/Source/Interface/Core/JIT/ALUOps.cpp',
     '  if (OpSize == IR::OpSize::i32Bit) {\n    sxtw(TMP1, Src1.W());\n    sxtw(TMP2, Src2.W());\n    mul(ARMEmitter::Size::i32Bit, Dst, TMP1, TMP2);\n    ubfx(ARMEmitter::Size::i32Bit, Dst, Dst, 32, 32);\n  } else {\n    smulh(Dst.X(), Src1.X(), Src2.X());\n  }\n',
     '  if (OpSize == IR::OpSize::i32Bit) {\n    sxtw(TMP1, Src1.W());\n    sxtw(TMP2, Src2.W());\n    mul(ARMEmitter::Size::i64Bit, Dst, TMP1, TMP2);\n    ubfx(ARMEmitter::Size::i64Bit, Dst, Dst, 32, 32);\n  } else {\n    smulh(Dst.X(), Src1.X(), Src2.X());\n  }\n'),
    ('655102fc7', 'FEXCore/Source/Interface/Core/JIT/ALUOps.cpp',
     "    // Now, they're copied, so we can start setting Dest (even if it overlaps with\n    // one of them).  Handle early exit case\n    mov(EmitSize, Dest, 0);\n    (void)cbz(EmitSize, OrigMask, &Done);\n\n    // Setup for first iteration\n    neg(EmitSize, T0, Mask);\n",
     "    // Now, they're copied, so we can start setting Dest (even if it overlaps with\n    // one of them).  Handle early exit case\n    mov(EmitSize, Dest, 0);\n    (void)cbz(EmitSize, Mask, &Done);\n\n    // Setup for first iteration\n    neg(EmitSize, T0, Mask);\n"),
    ('6646a5cc7', 'FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp',
     '      Res = _Extr(OpSizeFromSrc(Op), Dest, Src, Size - Shift);\n    }\n\n    CalculateFlags_ShiftLeftImmediate(OpSizeFromSrc(Op), Res, Dest, Shift);\n    CalculateDeferredFlags();\n    StoreResultGPR(Op, Res);\n  } else if (Shift == 0 && Size == 32) {\n',
     '      Res = _Extr(OpSizeFromSrc(Op), Dest, Src, Size - Shift);\n    }\n\n    CalculateFlags_ShiftLeftImmediate(OpSizeFromSrc(Op), Res, Dest, Shift, true);\n    CalculateDeferredFlags();\n    StoreResultGPR(Op, Res);\n  } else if (Shift == 0 && Size == 32) {\n'),
    ('6646a5cc7', 'FEXCore/Source/Interface/Core/OpcodeDispatcher.h',
     '  void CalculateFlags_MUL(IR::OpSize SrcSize, Ref Res, Ref High);\n  void CalculateFlags_UMUL(Ref High);\n  void CalculateFlags_Logical(IR::OpSize SrcSize, Ref Res);\n  void CalculateFlags_ShiftLeftImmediate(IR::OpSize SrcSize, Ref Res, Ref Src1, uint64_t Shift);\n  void CalculateFlags_ShiftRightImmediate(IR::OpSize SrcSize, Ref Res, Ref Src1, uint64_t Shift);\n  void CalculateFlags_ShiftRightDoubleImmediate(IR::OpSize SrcSize, Ref Res, Ref Src1, uint64_t Shift);\n  void CalculateFlags_ShiftRightImmediateCommon(IR::OpSize SrcSize, Ref Res, Ref Src1, uint64_t Shift);\n',
     '  void CalculateFlags_MUL(IR::OpSize SrcSize, Ref Res, Ref High);\n  void CalculateFlags_UMUL(Ref High);\n  void CalculateFlags_Logical(IR::OpSize SrcSize, Ref Res);\n  void CalculateFlags_ShiftLeftImmediate(IR::OpSize SrcSize, Ref Res, Ref Src1, uint64_t Shift, bool DoubleWide = false);\n  void CalculateFlags_ShiftRightImmediate(IR::OpSize SrcSize, Ref Res, Ref Src1, uint64_t Shift);\n  void CalculateFlags_ShiftRightDoubleImmediate(IR::OpSize SrcSize, Ref Res, Ref Src1, uint64_t Shift);\n  void CalculateFlags_ShiftRightImmediateCommon(IR::OpSize SrcSize, Ref Res, Ref Src1, uint64_t Shift);\n'),
    ('6646a5cc7', 'FEXCore/Source/Interface/Core/OpcodeDispatcher/Flags.cpp',
     '  SetNZP_ZeroCV(SrcSize, Res);\n}\n\nvoid OpDispatchBuilder::CalculateFlags_ShiftLeftImmediate(IR::OpSize SrcSize, Ref UnmaskedRes, Ref Src1, uint64_t Shift) {\n  // No flags changed if shift is zero\n  if (Shift == 0) {\n    return;\n',
     '  SetNZP_ZeroCV(SrcSize, Res);\n}\n\nvoid OpDispatchBuilder::CalculateFlags_ShiftLeftImmediate(IR::OpSize SrcSize, Ref UnmaskedRes, Ref Src1, uint64_t Shift, bool DoubleWide) {\n  // No flags changed if shift is zero\n  if (Shift == 0) {\n    return;\n'),
    ('6646a5cc7', 'FEXCore/Source/Interface/Core/OpcodeDispatcher/Flags.cpp',
     "    // Extract the last bit shifted in to CF. Shift is already masked, but for\n    // 8/16-bit it might be >= SrcSizeBits, in which case CF is cleared. There's\n    // nothing to do in that case since we already cleared CF above.\n    const auto SrcSizeBits = IR::OpSizeAsBits(SrcSize);\n    if (Shift < SrcSizeBits) {\n      SetCFDirect(Src1, SrcSizeBits - Shift, true);\n    }\n  }\n",
     "    // Extract the last bit shifted in to CF. Shift is already masked, but for\n    // 8/16-bit it might be >= SrcSizeBits, in which case CF is cleared. There's\n    // nothing to do in that case since we already cleared CF above.\n    //\n    // - Double-wide shift has UB when shift is GREATER-THAN operand.\n    // - Single-wide shift has UB when shift is GREATER-THAN-EQUAL operand.\n    const auto SrcSizeBits = IR::OpSizeAsBits(SrcSize);\n    const bool ShouldSetCF = DoubleWide ? (Shift <= SrcSizeBits) : (Shift < SrcSizeBits);\n    if (ShouldSetCF) {\n      SetCFDirect(Src1, SrcSizeBits - Shift, true);\n    }\n  }\n"),
    ('6ebcf6545', 'FEXCore/Source/Interface/Core/JIT/ConversionOps.cpp',
     "      }\n    }\n  } else {\n    // This has a known precision issue that isn't easily resolvable without throwing away performance.\n    // Doing the conversion in multi-stage steps has an issue that you can lose precision in the f32->i32 step if your source was f64.\n    // To get around this with ASIMD FEX needs to use fcvtzs (Scalar, Integer, to GPR) for each F64 to be directly converted to i32.\n    // This is a very costly transform that the SVE path doesn't need to do since it supports f64->i32 directly.\n    // If this precision issue is necessary then we can add an option for it in the future.\n\n    ///< Round float to integral depending on rounding mode.\n    switch (Round) {\n    case IR::RoundMode::Nearest: frintn(ARMEmitter::SubRegSize::i64Bit, Dst.Q(), Vector.Q()); break;\n",
     '      }\n    }\n  } else {\n    ///< Round float to integral depending on rounding mode.\n    switch (Round) {\n    case IR::RoundMode::Nearest: frintn(ARMEmitter::SubRegSize::i64Bit, Dst.Q(), Vector.Q()); break;\n'),
    ('6ebcf6545', 'FEXCore/Source/Interface/Core/JIT/ConversionOps.cpp',
     '    case IR::RoundMode::Host: frinti(ARMEmitter::SubRegSize::i64Bit, Dst.Q(), Vector.Q()); break;\n    }\n\n    // Now narrow from f64 to f32.\n    fcvtn(ARMEmitter::SubRegSize::i32Bit, Dst.Q(), Dst.Q());\n\n    ///< Convert the two F32 integrals to real integers.\n    fcvtzs(ARMEmitter::SubRegSize::i32Bit, Dst.D(), Dst.D());\n  }\n}\n\n',
     "    case IR::RoundMode::Host: frinti(ARMEmitter::SubRegSize::i64Bit, Dst.Q(), Vector.Q()); break;\n    }\n\n    ///< Convert f64 directly to i64\n    fcvtzs(ARMEmitter::SubRegSize::i64Bit, Dst.Q(), Dst.Q());\n\n    ///< Saturating narrow i64 -> i32\n    ///\n    ///< The caller(Vector_CVT_Float_To_Int32Impl) only fixes up positive overflow:\n    ///< it tests MaxF > Src (MaxF = 2^31) and swaps in CVTMAX_I32 (0x80000000) where\n    ///< the test fails.\n    ///\n    ///< Sources below INT32_MIN are handled by sqxtn:\n    ///< ARM saturates to INT32_MIN, which is 0x80000000 the same value as\n    ///< x86's integer-indefinite value.\n    sqxtn(ARMEmitter::SubRegSize::i32Bit, Dst.D(), Dst.D());\n  }\n}\n\n"),
    ('fe08b9684', 'FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp',
     '}\n\nRef OpDispatchBuilder::CVTFPR_To_GPRImpl(OpcodeArgs, Ref Src, IR::OpSize SrcElementSize, bool HostRoundingMode) {\n  // GPR size is determined by REX.W\n  // Source Element size is determined by instruction\n  const auto GPRSize = OpSizeFromDst(Op);\n\n  if (CTX->HostFeatures.SupportsFRINTTS) {\n    // When we have FRINTTS, this is a two-step process. First, we round to the\n',
     '}\n\nRef OpDispatchBuilder::CVTFPR_To_GPRImpl(OpcodeArgs, Ref Src, IR::OpSize SrcElementSize, bool HostRoundingMode) {\n  // Source Element size is determined by instruction\n  // GPR size is determined by REX.W\n  // But instruction does not support 16bit register operands\n  const auto GPRSize = std::max(OpSize::i32Bit, OpSizeFromDst(Op));\n\n  if (CTX->HostFeatures.SupportsFRINTTS) {\n    // When we have FRINTTS, this is a two-step process. First, we round to the\n'),
    ('fe08b9684', 'FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp',
     '  const auto SrcSize = Op->Src[0].IsGPR() ? OpSize::i128Bit : SrcElementSize;\n  Ref Src = LoadSourceFPR_WithOpSize(Op, Op->Src[0], SrcSize, Op->Flags);\n  Ref Result = CVTFPR_To_GPRImpl(Op, Src, SrcElementSize, HostRoundingMode);\n  StoreResultGPR(Op, Result);\n}\n\nRef OpDispatchBuilder::Vector_CVT_Int_To_FloatImpl(OpcodeArgs, IR::OpSize SrcElementSize, bool Widen) {\n',
     '  const auto SrcSize = Op->Src[0].IsGPR() ? OpSize::i128Bit : SrcElementSize;\n  Ref Src = LoadSourceFPR_WithOpSize(Op, Op->Src[0], SrcSize, Op->Flags);\n  Ref Result = CVTFPR_To_GPRImpl(Op, Src, SrcElementSize, HostRoundingMode);\n\n  const auto DestSize = std::max(OpSize::i32Bit, OpSizeFromDst(Op));\n  StoreResultGPR_WithOpSize(Op, Op->Dest, Result, DestSize);\n}\n\nRef OpDispatchBuilder::Vector_CVT_Int_To_FloatImpl(OpcodeArgs, IR::OpSize SrcElementSize, bool Widen) {\n'),
    ('852e93aa7', 'FEXCore/Source/Interface/Core/Core.cpp',
     '      bool BlockInForceTSOValidRange = false;\n      auto InstForceTSOIt = ForceTSOInstructions.end();\n      if (ForceTSOValidRanges.Contains({Block.Entry, Block.Entry + Block.Size})) {\n        if (auto It = ForceTSOInstructions.lower_bound(Block.Entry); *It < Block.Entry + Block.Size) {\n          InstForceTSOIt = It;\n          BlockInForceTSOValidRange = true;\n        }\n',
     '      bool BlockInForceTSOValidRange = false;\n      auto InstForceTSOIt = ForceTSOInstructions.end();\n      if (ForceTSOValidRanges.Contains({Block.Entry, Block.Entry + Block.Size})) {\n        if (auto It = ForceTSOInstructions.lower_bound(Block.Entry); It != ForceTSOInstructions.end() && *It < Block.Entry + Block.Size) {\n          InstForceTSOIt = It;\n          BlockInForceTSOValidRange = true;\n        }\n'),
    ('9e26c5764', 'FEXCore/Source/Interface/IR/Passes/x87StackOptimizationPass.cpp',
     '  }\n\n  bool isValid(size_t Offset) const {\n    return buffer[Offset].first;\n  }\n\n  void clear() {\n',
     '  }\n\n  bool isValid(size_t Offset) const {\n    return buffer[Offset].Type == StackSlot::VALID;\n  }\n\n  void clear() {\n'),
    ('517a1836e', 'Source/Windows/ARM64EC/Module.cpp',
     '    return STATUS_ACCESS_DENIED;\n  }\n\n  auto ThreadDup = FEX::Windows::DupHandle(Thread, THREAD_QUERY_INFORMATION | THREAD_SUSPEND_RESUME);\n\n  THREAD_BASIC_INFORMATION Info;\n  if (auto Err = NtQueryInformationThread(*ThreadDup, ThreadBasicInformation, &Info, sizeof(Info), nullptr); Err) {\n',
     '    return STATUS_ACCESS_DENIED;\n  }\n\n  auto ThreadDup = FEX::Windows::DupHandle(Thread, THREAD_QUERY_INFORMATION | THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT);\n\n  THREAD_BASIC_INFORMATION Info;\n  if (auto Err = NtQueryInformationThread(*ThreadDup, ThreadBasicInformation, &Info, sizeof(Info), nullptr); Err) {\n'),
    ('517a1836e', 'Source/Windows/ARM64EC/Module.cpp',
     "    // If we are suspending a thread that isn't ourselves, try to suspend it first so we know internal JIT locks aren't being held.\n    NtSuspendThread(*ThreadDup, NULL);\n    // This will wait for the thread to be suspended\n    NtGetContextThread(*ThreadDup, &TmpContext);\n  }\n\n",
     "    // If we are suspending a thread that isn't ourselves, try to suspend it first so we know internal JIT locks aren't being held.\n    NtSuspendThread(*ThreadDup, NULL);\n    // This will wait for the thread to be suspended\n    TmpContext.ContextFlags = CONTEXT_CONTROL;\n    NtGetContextThread(*ThreadDup, &TmpContext);\n  }\n\n"),
    ('b9fc587ac', 'FEXCore/Source/Interface/Core/CPUID.cpp',
     '\nFEXCore::CPUID::FunctionResults CPUIDEmu::Function_8000_0002h(uint32_t Leaf, uint32_t CPU) const {\n  FEXCore::CPUID::FunctionResults Res {};\n  auto& Data = PerCPUData[CPU];\n  memcpy(&Res, Data.ProductName, std::min(strlen(Data.ProductName), sizeof(FEXCore::CPUID::FunctionResults)));\n  return Res;\n}\n\nFEXCore::CPUID::FunctionResults CPUIDEmu::Function_8000_0003h(uint32_t Leaf, uint32_t CPU) const {\n  FEXCore::CPUID::FunctionResults Res {};\n  auto& Data = PerCPUData[CPU];\n  const auto RemainingStringSize = std::max<ssize_t>(0, strlen(Data.ProductName) - 16);\n  memcpy(&Res, Data.ProductName + 16, std::min<size_t>(RemainingStringSize, sizeof(FEXCore::CPUID::FunctionResults)));\n  return Res;\n',
     '\nFEXCore::CPUID::FunctionResults CPUIDEmu::Function_8000_0002h(uint32_t Leaf, uint32_t CPU) const {\n  FEXCore::CPUID::FunctionResults Res {};\n  auto& Data = PerCPUData[std::min<uint32_t>(CPU, PerCPUData.size() - 1)];\n  memcpy(&Res, Data.ProductName, std::min(strlen(Data.ProductName), sizeof(FEXCore::CPUID::FunctionResults)));\n  return Res;\n}\n\nFEXCore::CPUID::FunctionResults CPUIDEmu::Function_8000_0003h(uint32_t Leaf, uint32_t CPU) const {\n  FEXCore::CPUID::FunctionResults Res {};\n  auto& Data = PerCPUData[std::min<uint32_t>(CPU, PerCPUData.size() - 1)];\n  const auto RemainingStringSize = std::max<ssize_t>(0, strlen(Data.ProductName) - 16);\n  memcpy(&Res, Data.ProductName + 16, std::min<size_t>(RemainingStringSize, sizeof(FEXCore::CPUID::FunctionResults)));\n  return Res;\n'),
    ('b9fc587ac', 'FEXCore/Source/Interface/Core/CPUID.cpp',
     '\nFEXCore::CPUID::FunctionResults CPUIDEmu::Function_8000_0004h(uint32_t Leaf, uint32_t CPU) const {\n  FEXCore::CPUID::FunctionResults Res {};\n  auto& Data = PerCPUData[CPU];\n  const auto RemainingStringSize = std::max<ssize_t>(0, strlen(Data.ProductName) - 32);\n  memcpy(&Res, Data.ProductName + 32, std::min<size_t>(RemainingStringSize, sizeof(FEXCore::CPUID::FunctionResults)));\n  return Res;\n',
     '\nFEXCore::CPUID::FunctionResults CPUIDEmu::Function_8000_0004h(uint32_t Leaf, uint32_t CPU) const {\n  FEXCore::CPUID::FunctionResults Res {};\n  auto& Data = PerCPUData[std::min<uint32_t>(CPU, PerCPUData.size() - 1)];\n  const auto RemainingStringSize = std::max<ssize_t>(0, strlen(Data.ProductName) - 32);\n  memcpy(&Res, Data.ProductName + 32, std::min<size_t>(RemainingStringSize, sizeof(FEXCore::CPUID::FunctionResults)));\n  return Res;\n'),
    ('eb7a9f233', 'FEXCore/Source/Interface/Core/CPUID.cpp',
     '            (1 << 25) | // SSE\n            (1 << 26) | // SSE2\n            (0 << 27) | // Self Snoop\n            (0 << 28) | // (HTT) Max APIC IDs reserved field is valid\n            (1 << 29) | // Thermal monitor\n            (0 << 30) | // Reserved\n            (0 << 31);  // Pending break enable\n',
     '            (1 << 25) | // SSE\n            (1 << 26) | // SSE2\n            (0 << 27) | // Self Snoop\n            (1 << 28) | // (HTT) Max APIC IDs reserved field is valid\n            (1 << 29) | // Thermal monitor\n            (0 << 30) | // Reserved\n            (0 << 31);  // Pending break enable\n'),
    ('eb7a9f233', 'Source/Windows/Common/CPUFeatures.cpp',
     '  CpuInfo.ProcessorRevision = (FamilyIdentifier & 0xf0000) >> 4;                                // Extended Model\n  CpuInfo.ProcessorRevision |= (FamilyIdentifier & 0xf0) << 4;                                  // Model\n  CpuInfo.ProcessorRevision |= FamilyIdentifier & 0xf;                                          // Stepping\n}\n\nbool CPUFeatures::IsFeaturePresent(uint32_t Feature) {\n',
     '  CpuInfo.ProcessorRevision = (FamilyIdentifier & 0xf0000) >> 4;                                // Extended Model\n  CpuInfo.ProcessorRevision |= (FamilyIdentifier & 0xf0) << 4;                                  // Model\n  CpuInfo.ProcessorRevision |= FamilyIdentifier & 0xf;                                          // Stepping\n  // 8-bits in CPUID 01.ebx for up to 256 cores.\n  CpuInfo.MaximumProcessors = ((CPUIDResult01.ebx >> 16) & 0xFF) + 1;\n}\n\nbool CPUFeatures::IsFeaturePresent(uint32_t Feature) {\n'),
    ('eb7a9f233', 'Source/Windows/Common/CPUFeatures.cpp',
     '}\n\nvoid CPUFeatures::UpdateInformation(SYSTEM_CPU_INFORMATION* Info) {\n  Info->ProcessorArchitecture = CpuInfo.ProcessorArchitecture;\n  Info->ProcessorLevel = CpuInfo.ProcessorLevel;\n  Info->ProcessorRevision = CpuInfo.ProcessorRevision;\n',
     '}\n\nvoid CPUFeatures::UpdateInformation(SYSTEM_CPU_INFORMATION* Info) {\n  Info->MaximumProcessors = CpuInfo.MaximumProcessors;\n  Info->ProcessorArchitecture = CpuInfo.ProcessorArchitecture;\n  Info->ProcessorLevel = CpuInfo.ProcessorLevel;\n  Info->ProcessorRevision = CpuInfo.ProcessorRevision;\n'),
    ('65da98d64', 'FEXCore/Source/Interface/Core/CPUID.cpp',
     '            (CTX->HostFeatures.SupportsCLZERO << 0); // CLZERO support\n\n  uint32_t CoreCount = Cores - 1;\n  Res.ecx = (0 << 16) |                    // PerfTscSize: Performance timestamp count size\n            (std::bit_ceil(Cores) << 12) | // ApicIdSize: Number of bits in ApicID\n            (CoreCount << 0);              // Count count subtract one\n\n  return Res;\n}\n',
     '            (CTX->HostFeatures.SupportsCLZERO << 0); // CLZERO support\n\n  uint32_t CoreCount = Cores - 1;\n  Res.ecx = (0 << 16) |                                    // PerfTscSize: Performance timestamp count size\n            (FEXCore::ilog2(std::bit_ceil(Cores)) << 12) | // ApicIdSize: Number of bits in ApicID\n            (CoreCount << 0);                              // Count count subtract one\n\n  return Res;\n}\n'),
    ('849d60253', 'FEXCore/Source/Interface/Core/CPUID.cpp',
     '\n        // Walk our list of CPUMIDRs to find the most little core\n        for (size_t j = LowestMIDRIdx; j < CPUMIDRs.size(); ++j) {\n          auto& MIDROption = CPUMIDRs[i];\n          if ((MIDROption.Implementer == Implementer && MIDROption.Part == Part) || (MIDROption.Implementer == 0 && MIDROption.Part == 0)) {\n\n            LowestMIDRIdx = j;\n            LowestMIDR = MIDR;\n            break;\n',
     '\n        // Walk our list of CPUMIDRs to find the most little core\n        for (size_t j = LowestMIDRIdx; j < CPUMIDRs.size(); ++j) {\n          const auto& MIDROption = CPUMIDRs[j];\n          if ((MIDROption.Implementer == Implementer && MIDROption.Part == Part) || (MIDROption.Implementer == 0 && MIDROption.Part == 0)) {\n            LowestMIDRIdx = j;\n            LowestMIDR = MIDR;\n            break;\n'),
    ('f5ae88859', 'Source/Windows/Common/WinAPI/IO.cpp',
     '  }\n\n  switch (dwMoveMethod) {\n  case FILE_BEGIN: PositionInfo.CurrentByteOffset = liDistanceToMove; break;\n  case FILE_CURRENT: PositionInfo.CurrentByteOffset.QuadPart += liDistanceToMove.QuadPart; break;\n  case FILE_END: PositionInfo.CurrentByteOffset = StandardInfo.EndOfFile; break;\n  default: UNIMPLEMENTED();\n  }\n  if (NTSTATUS Status = NtSetInformationFile(hFile, &IOSB, &PositionInfo, sizeof(PositionInfo), FilePositionInformation); Status) {\n',
     '  }\n\n  switch (dwMoveMethod) {\n  case FILE_BEGIN: {\n    PositionInfo.CurrentByteOffset = liDistanceToMove;\n    break;\n  }\n  case FILE_CURRENT: {\n    PositionInfo.CurrentByteOffset.QuadPart += liDistanceToMove.QuadPart;\n    break;\n  }\n  case FILE_END: {\n    PositionInfo.CurrentByteOffset.QuadPart = StandardInfo.EndOfFile.QuadPart + liDistanceToMove.QuadPart;\n    break;\n  }\n  default: UNIMPLEMENTED();\n  }\n  if (NTSTATUS Status = NtSetInformationFile(hFile, &IOSB, &PositionInfo, sizeof(PositionInfo), FilePositionInformation); Status) {\n'),
    ('cf2f831ad', 'Source/Windows/ARM64EC/Module.cpp',
     '    return true;\n  }\n\n  if (!IsJIT && !IsDispatcherAddress(NativeContext->Pc)) {\n    LogMan::Msg::DFmt("Passing through exception");\n    return false;\n',
     '    return true;\n  }\n\n  if (NativeContext->Pc == reinterpret_cast<uint64_t>(&FEXCore::Assert::ForcedAssert)) {\n    LogMan::Msg::DFmt("FEX: Forced assert");\n    NtTerminateProcess(NtCurrentProcess(), 0x42);\n  }\n\n  if (!IsJIT && !IsDispatcherAddress(NativeContext->Pc)) {\n    LogMan::Msg::DFmt("Passing through exception");\n    return false;\n'),
    ('cf2f831ad', 'Source/Windows/WOW64/Module.cpp',
     '    }\n  }\n\n  if (!Thread || !IsAddressInJit(Context->Pc)) {\n    return false;\n  }\n',
     '    }\n  }\n\n  if (Context->Pc == reinterpret_cast<uint64_t>(&FEXCore::Assert::ForcedAssert)) {\n    LogMan::Msg::DFmt("FEX: Forced assert");\n    NtTerminateProcess(NtCurrentProcess(), 0x42);\n  }\n\n  if (!Thread || !IsAddressInJit(Context->Pc)) {\n    return false;\n  }\n'),
    ('5080c6ffc', 'FEXCore/Source/Interface/Core/JIT/MemoryOps.cpp',
     '          ldr(Dst.Q(), TMP1, Op->BaseOffset);\n        } else {\n          add(ARMEmitter::Size::i64Bit, TMP1, TMP1, Op->BaseOffset);\n          ldur(Dst.Q(), TMP1, Op->BaseOffset);\n        }\n        break;\n      case IR::OpSize::i256Bit:\n',
     '          ldr(Dst.Q(), TMP1, Op->BaseOffset);\n        } else {\n          add(ARMEmitter::Size::i64Bit, TMP1, TMP1, Op->BaseOffset);\n          ldur(Dst.Q(), TMP1);\n        }\n        break;\n      case IR::OpSize::i256Bit:\n'),
    ('5080c6ffc', 'FEXCore/Source/Interface/Core/JIT/MemoryOps.cpp',
     '          str(Value.Q(), TMP1, Op->BaseOffset);\n        } else {\n          add(ARMEmitter::Size::i64Bit, TMP1, TMP1, Op->BaseOffset);\n          stur(Value.Q(), TMP1, Op->BaseOffset);\n        }\n        break;\n      case IR::OpSize::i256Bit:\n',
     '          str(Value.Q(), TMP1, Op->BaseOffset);\n        } else {\n          add(ARMEmitter::Size::i64Bit, TMP1, TMP1, Op->BaseOffset);\n          stur(Value.Q(), TMP1);\n        }\n        break;\n      case IR::OpSize::i256Bit:\n'),
    ('613e9ef70', 'FEXCore/Source/Interface/Core/JIT/MiscOps.cpp',
     '  } else {\n    LOGMAN_THROW_A_FMT(Op->RoundMode == 1 || Op->RoundMode == 2, "expect a valid round mode");\n\n    and_(ARMEmitter::Size::i64Bit, TMP1, Dest, ~(Op->RoundMode << 22));\n    orr(ARMEmitter::Size::i64Bit, TMP1, TMP1, (Op->RoundMode == 2 ? 1 : 2) << 22);\n  }\n\n',
     '  } else {\n    LOGMAN_THROW_A_FMT(Op->RoundMode == 1 || Op->RoundMode == 2, "expect a valid round mode");\n\n    and_(ARMEmitter::Size::i64Bit, TMP1, Dest, ~(3 << 22));\n    orr(ARMEmitter::Size::i64Bit, TMP1, TMP1, (Op->RoundMode == 2 ? 1 : 2) << 22);\n  }\n\n'),
    ('9e8e87bbb', 'FEXCore/Source/Interface/Core/JIT/AtomicOps.cpp',
     '    (void)Bind(&LoopTop);\n    ldaxr(ARMEmitter::SubRegSize::i64Bit, TMP3, TMP2);\n    orr(ARMEmitter::Size::i32Bit, TMP3, TMP3, Src);\n    stlxr(ARMEmitter::SubRegSize::i64Bit, TMP3, TMP3, TMP2);\n    (void)cbnz(ARMEmitter::Size::i32Bit, TMP3, &LoopTop);\n  }\n#endif\n}\n',
     '    (void)Bind(&LoopTop);\n    ldaxr(ARMEmitter::SubRegSize::i64Bit, TMP3, TMP2);\n    orr(ARMEmitter::Size::i32Bit, TMP3, TMP3, Src);\n    stlxr(ARMEmitter::SubRegSize::i64Bit, TMP4, TMP3, TMP2);\n    (void)cbnz(ARMEmitter::Size::i32Bit, TMP4, &LoopTop);\n  }\n#endif\n}\n'),
    ('34a87cc94', 'FEXCore/Source/Interface/Core/X86Tables/BaseTables.cpp',
     '    {0x8A, 1, X86InstInfo{"MOV",    TYPE_INST, GenFlagsSameSize(SIZE_8BIT) | FLAGS_MODRM,         0}},\n    {0x8B, 1, X86InstInfo{"MOV",    TYPE_INST, FLAGS_MODRM,                         0}},\n    {0x8C, 1, X86InstInfo{"MOV",    TYPE_INST, GenFlagsSrcSize(SIZE_16BIT) | FLAGS_MODRM | FLAGS_SF_MOD_DST,                      0}},\n    {0x8D, 1, X86InstInfo{"LEA",    TYPE_INST, GenFlagsSameSize(SIZE_64BITDEF) | FLAGS_MODRM,                         0}},\n    {0x8E, 1, X86InstInfo{"MOV",    TYPE_INST, GenFlagsSameSize(SIZE_16BIT) | FLAGS_MODRM,                      0}},\n    {0x8F, 1, X86InstInfo{"POP",    TYPE_INST, GenFlagsSameSize(SIZE_64BITDEF) | FLAGS_MODRM | FLAGS_SF_MOD_DST | FLAGS_SF_MOD_ZERO_REG | FLAGS_DEBUG_MEM_ACCESS, 0}},\n    {0x90, 8, X86InstInfo{"XCHG",   TYPE_INST, FLAGS_SF_REX_IN_BYTE | FLAGS_SF_SRC_RAX, 0}},\n',
     '    {0x8A, 1, X86InstInfo{"MOV",    TYPE_INST, GenFlagsSameSize(SIZE_8BIT) | FLAGS_MODRM,         0}},\n    {0x8B, 1, X86InstInfo{"MOV",    TYPE_INST, FLAGS_MODRM,                         0}},\n    {0x8C, 1, X86InstInfo{"MOV",    TYPE_INST, GenFlagsSrcSize(SIZE_16BIT) | FLAGS_MODRM | FLAGS_SF_MOD_DST,                      0}},\n    {0x8D, 1, X86InstInfo{"LEA",    TYPE_INST, GenFlagsSameSize(SIZE_64BITDEF) | FLAGS_MODRM | FLAGS_SF_MOD_MEM_ONLY, 0}},\n    {0x8E, 1, X86InstInfo{"MOV",    TYPE_INST, GenFlagsSameSize(SIZE_16BIT) | FLAGS_MODRM,                      0}},\n    {0x8F, 1, X86InstInfo{"POP",    TYPE_INST, GenFlagsSameSize(SIZE_64BITDEF) | FLAGS_MODRM | FLAGS_SF_MOD_DST | FLAGS_SF_MOD_ZERO_REG | FLAGS_DEBUG_MEM_ACCESS, 0}},\n    {0x90, 8, X86InstInfo{"XCHG",   TYPE_INST, FLAGS_SF_REX_IN_BYTE | FLAGS_SF_SRC_RAX, 0}},\n'),
    ('ea67665bb', 'Source/Windows/Common/Exception.h',
     '          Dst.NumberParameters = 1;\n          Dst.ExceptionInformation[0] = Cx;\n          return Dst;\n        case 0x2d:\n          Rip += 3;\n          Dst.ExceptionCode = EXCEPTION_BREAKPOINT;\n',
     '          Dst.NumberParameters = 1;\n          Dst.ExceptionInformation[0] = Cx;\n          return Dst;\n        case 0x2c: Dst.ExceptionCode = STATUS_ASSERTION_FAILURE; return Dst;\n        case 0x2d:\n          Rip += 3;\n          Dst.ExceptionCode = EXCEPTION_BREAKPOINT;\n'),
    ('85efb47a3', 'Source/Windows/Common/Exception.h',
     '    case FEXCore::X86State::X86_TRAPNO_GP:\n      if ((Fault.err_code & 0b111) == 0b010) {\n        switch (Fault.err_code >> 3) {\n        case 0x29:\n          Dst.ExceptionCode = STATUS_STACK_BUFFER_OVERRUN;\n          Dst.ExceptionAddress = reinterpret_cast<void*>(Rip);\n',
     '    case FEXCore::X86State::X86_TRAPNO_GP:\n      if ((Fault.err_code & 0b111) == 0b010) {\n        switch (Fault.err_code >> 3) {\n        case 3:\n          Rip += 2;\n          Dst.ExceptionAddress = reinterpret_cast<void*>(Rip - 1);\n          Dst.ExceptionCode = EXCEPTION_BREAKPOINT;\n          Dst.NumberParameters = 1;\n          Dst.ExceptionInformation[0] = 0;\n          return Dst;\n        case 0x29:\n          Dst.ExceptionCode = STATUS_STACK_BUFFER_OVERRUN;\n          Dst.ExceptionAddress = reinterpret_cast<void*>(Rip);\n'),
    ('635befb4c', 'FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp',
     '  InvalidatePF_AF();\n\n  // CF set according to the Src\n  auto CFInv = To01(OpSize::i64Bit, Src);\n\n  // The output of BLSMSK is always nonzero, so TST will clear Z (along with C\n  // and O) while setting S.\n',
     '  InvalidatePF_AF();\n\n  // CF set according to the Src\n  auto CFInv = To01(Size, Src);\n\n  // The output of BLSMSK is always nonzero, so TST will clear Z (along with C\n  // and O) while setting S.\n'),
    ('635befb4c', 'FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp',
     '\n  StoreResultGPR(Op, Result);\n\n  auto CFInv = To01(OpSize::i64Bit, Src);\n\n  SetNZ_ZeroCV(Size, Result);\n  SetCFInverted(CFInv);\n',
     '\n  StoreResultGPR(Op, Result);\n\n  auto CFInv = To01(Size, Src);\n\n  SetNZ_ZeroCV(Size, Result);\n  SetCFInverted(CFInv);\n'),
    ('8ed4c52d5', 'FEXCore/Source/Interface/Core/OpcodeDispatcher/Vector.cpp',
     '}\n\nvoid OpDispatchBuilder::MOVVectorUnalignedOp(OpcodeArgs) {\n  if (Op->Dest.IsGPR() && Op->Src[0].IsGPR() && Op->Dest.Data.GPR.GPR == Op->Src[0].Data.GPR.GPR) {\n    // Nop\n    return;\n  }\n',
     '}\n\nvoid OpDispatchBuilder::MOVVectorUnalignedOp(OpcodeArgs) {\n  const bool DestIsMMX =\n    Op->Dest.IsGPR() && Op->Dest.Data.GPR.GPR >= FEXCore::X86State::REG_MM_0 && Op->Dest.Data.GPR.GPR <= FEXCore::X86State::REG_MM_7;\n\n  if (!DestIsMMX && Op->Dest.IsGPR() && Op->Src[0].IsGPR() && Op->Dest.Data.GPR.GPR == Op->Src[0].Data.GPR.GPR) {\n    // Nop\n    return;\n  }\n'),
]
TITLES = {'3d65c030a': 'OpcodeDispatcher: Fix 32bit cmpxchg zero extension with eax as destination operand and remove incorrect comment.', '4d7890142': 'OpcodeDispatcher: Fix movd when prefixed with 0x66', '54263bb5a': 'ALUOps: Fix 32-bit MulH case', '655102fc7': 'JIT/ALUOps: Fix operand overlapping bug for pdep', '6646a5cc7': 'OpcodeDispatcher: Fixes SHLD by 16 behaviour', '6ebcf6545': 'JIT: Fix f64->i32 precision loss in non-SVE path in Vector_F64ToI32', 'fe08b9684': 'OpcodeDispatcher: Fix cvttss2si when prefixed with 0x66', '852e93aa7': 'Core: Fix dereference of invalid iterator', '9e26c5764': 'x87StackOptimizationPass: Fix isValid()', '517a1836e': 'ARM64EC: Use correct context flags in ThreadTerm', 'b9fc587ac': 'CPUID: Fixes crash in CPUID', 'eb7a9f233': 'CPUID: Fixes for CPU count', '65da98d64': 'CPUID: Fixes ApicIdSize.', '849d60253': 'CPUID: Fix MIDR walking in SetupHostHybridFlag()', 'f5ae88859': 'WinAPI/IO: Fix handling of end of file offset in SetFilePointerEx', 'cf2f831ad': 'Windows: Fixes forced assert', '5080c6ffc': 'MemoryOps: Avoid double application of base offset in {Load,Store}ContextIndexed unaligned case', '613e9ef70': 'MiscOps: Fix round mode clearing for RP/RM modes in PushRoundingMode', '9e8e87bbb': 'AtomicOps: Avoid constrained unpredictable case in TelemetrySetValue()', '34a87cc94': 'Decoder: fix illegal LEA encoding', 'ea67665bb': 'Windows: Handle 0x2c interrupt in HandleGuestException', '85efb47a3': 'Windows: Handle interrupt 3 in HandleGuestException', '635befb4c': 'FEXCore: Fix CF calculation for BLSMSK and BLSR for 32-bit operands', '8ed4c52d5': "OpcodeDispatcher: Don't skip the MMX state transition for same-register writes in MOVVectorUnalignedOp"}


def main():
    root = Path(sys.argv[1])
    texts, changed, already = {}, 0, 0
    for commit, path, old, new in HUNKS:
        t = texts.get(path)
        if t is None:
            t = (root / path).read_text()
        if t.count(old) == 1:
            t = t.replace(old, new)
            changed += 1
        elif new in t and old not in t:
            already += 1
        else:
            sys.exit(f"patch-fex-ios-upstream-fixes: {commit} ({TITLES[commit]}) does not apply to {path} (anchor moved)")
        texts[path] = t
    for path, t in texts.items():   # written only when every hunk applied or was already in
        f = root / path
        if f.read_text() != t:
            f.write_text(t)
    if changed == 0:
        print("patch-fex-ios-upstream-fixes: already applied")
    else:
        n = len(set(c for c, *_ in HUNKS))
        print(f"patch-fex-ios-upstream-fixes: applied ({changed} hunks of {n} upstream fixes; {already} already in)")


if __name__ == "__main__":
    main()
