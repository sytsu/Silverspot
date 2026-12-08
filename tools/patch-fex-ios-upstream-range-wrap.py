#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): upstream FEX's wraparound guard in the frontend's executable-range check, at build time.
"""Upstream FEX 6f29dfcbb "Probe before taking lock in Compile*()" (MIT), the Frontend.cpp part, into BCD's pinned FEX (c2c6997,
FEX-2607 based): Decoder::CheckRangeExecutable returns false when Address + Size wraps past the top of the address space.

Without it, a block start near the top (a guest jump to a small negative address, as a program that branches through a bad
pointer and catches the fault does) makes Address + Size a small number. The range test then passes against the cached range, and
the decoder reads guest bytes from wherever the wrapped address points, instead of the start being refused and the guest getting
its access violation. The guard changes nothing for any range that does not wrap. No switch: the old behaviour is a read of
memory that is not the guest's. Upstream's test (FEXLinuxTests, siglongjmp_branch_invalid) is Linux-only and not taken.

Idempotent; fails by name when the anchor moved. Usage: patch-fex-ios-upstream-range-wrap.py FEX-ROOT"""
from pathlib import Path
import sys

MARKER = "silverspot-upstream-range-wrap-v1"
root = Path(sys.argv[1])
FE = root / "FEXCore/Source/Interface/Core/Frontend.cpp"
text = FE.read_text()
if MARKER in text:
    print("patch-fex-ios-upstream-range-wrap: already applied"); sys.exit(0)
OLD = """bool Decoder::CheckRangeExecutable(uint64_t Address, uint64_t Size) {
  while (Address < ExecutableRangeBase || Address + Size > ExecutableRangeEnd) {
"""
NEW = """bool Decoder::CheckRangeExecutable(uint64_t Address, uint64_t Size) {
  // Check for wraparound (""" + MARKER + """: upstream 6f29dfcbb)
  if (Address + Size < Address) {
    return false;
  }

  while (Address < ExecutableRangeBase || Address + Size > ExecutableRangeEnd) {
"""
if text.count(OLD) != 1:
    sys.exit("patch-fex-ios-upstream-range-wrap: CheckRangeExecutable's opening lines are not as expected (FEX anchor changed)")
FE.write_text(text.replace(OLD, NEW))
print("patch-fex-ios-upstream-range-wrap: applied (Frontend.cpp)")
