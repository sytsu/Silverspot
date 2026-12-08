#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): upstream FEX's INT 0x81 counter read for 32-bit programs too, at build time.
"""Upstream FEX 63ff922e7 "Misc: Support int 0x81 for WOW64" (MIT), into BCD's pinned FEX (c2c6997, FEX-2607 based).

Windows' QueryPerformanceCounter on ARM64 reads the counter with INT 0x81: the emulator puts CNTVCT in RAX. The pinned FEX answers it
for ARM64EC (64-bit) code only; in a 32-bit process the instruction raised a general-protection fault. Upstream answers both: RAX in
64-bit code, EDX:EAX (low, high) in 32-bit code, like RDTSC. Nothing in the shipped 32-bit Wine executes INT 0x81 unless
SILVERSPOT_QPC32=1 (tools/patch-wine-qpc32.py, which also checks the answer once before using it); a program that executes it itself
now gets the counter instead of an access violation, as on Windows. Code verbatim from upstream.

Idempotent; fails by name when the anchor moved. Usage: patch-fex-ios-upstream-int81.py FEX-ROOT"""
from pathlib import Path
import sys

MARKER = "silverspot-upstream-int81-v1"
root = Path(sys.argv[1])
OD = root / "FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp"
text = OD.read_text()
if MARKER in text:
    print("patch-fex-ios-upstream-int81: already applied"); sys.exit(0)
OLD = """      if (CTX->HostFeatures.HostType == FEXCore::HostFeatures::HostTypeEnum::Arm64ec) {
        // This is used when QueryPerformanceCounter is called on recent Windows versions, it causes CNTVCT to be written into RAX.
        constexpr uint8_t GET_CNTVCT_LITERAL = 0x81;
        if (Literal == GET_CNTVCT_LITERAL) {
          StoreGPRRegister(X86State::REG_RAX, _CycleCounter(false));
          return;
        }
      }
"""
NEW = """      // This is used when QueryPerformanceCounter is called on recent Windows versions, it causes CNTVCT to be written into RAX,
      // or EDX:EAX for 32-bit processes. (""" + MARKER + """: upstream 63ff922e7)
      constexpr uint8_t GET_CNTVCT_LITERAL = 0x81;
      if (Literal == GET_CNTVCT_LITERAL) {
        auto Counter = _CycleCounter(false);
        if (Is64BitMode) {
          StoreGPRRegister(X86State::REG_RAX, Counter);

        } else {
          StoreGPRRegister(X86State::REG_RAX, _Bfe(OpSize::i64Bit, 32, 0, Counter));
          StoreGPRRegister(X86State::REG_RDX, _Bfe(OpSize::i64Bit, 32, 32, Counter));
        }

        return;
      }
"""
if text.count(OLD) != 1:
    sys.exit("patch-fex-ios-upstream-int81: INTOp's ARM64EC-only INT 0x81 block is not as expected (FEX anchor changed)")
OD.write_text(text.replace(OLD, NEW))
print("patch-fex-ios-upstream-int81: applied (OpcodeDispatcher.cpp)")
