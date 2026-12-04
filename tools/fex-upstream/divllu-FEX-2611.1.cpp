// SPDX-License-Identifier: MIT
// From FEX (https://github.com/FEX-Emu/FEX) tag FEX-2611.1, FEXCore/Source/Interface/Core/JIT/ALUOps.cpp: commits 9f7913edb, 01b344b44 and
// eedb8be51 (Justin Becker, "JIT: Inline 128 bit unsigned divide"). Unchanged; tools/patch-fex-ios-upstream-divllu.py splices the
// three sections below into the pinned FEX. Silverspot (2026-12-04).
//@@ EmitDivllu
// Divide a uint128_t by a uint64_t, producing quotient and remainder.
//
// Adapted from divllu() in libdivide: https://github.com/ridiculousfish/libdivide/blob/master/doc/divlu.c
// divllu() specifically is licensed as public domain, despite the zlib license that covers the rest of libdivide.
// divllu() is itself an adaptation of Knuth's classic Algorithm D for long division, with some optimizations.
// Where possible we have followed divllu() to the letter, including comments, but some changes were needed
// due to our limited set of temp registers. Some comments below represent the original C code from divllu()
// which is intended to match the assembly we emit.
//
// Additional reading:
// https://ridiculousfish.com/blog/posts/labor-of-division-episode-iv.html
// https://ridiculousfish.com/blog/posts/labor-of-division-episode-v.html
void Arm64JITCore::EmitDivllu(ARMEmitter::Register Quotient, ARMEmitter::Register Remainder, ARMEmitter::Register Upper,
                              ARMEmitter::Register Lower, ARMEmitter::Register Divisor) {
  const auto EmitSize = ARMEmitter::Size::i64Bit;
  ARMEmitter::ForwardLabel UpperReduced {};
  ARMEmitter::ForwardLabel HighDigitDone {};
  ARMEmitter::ForwardLabel LowDigitDone {};

  // We work in base 2**32.
  // A uint32 holds a single digit. A uint64 holds two digits.
  // Our numerator is conceptually [num3, num2, num1, num0].
  // Our denominator is [den1, den0].

  // The normalization shift factor.
  const auto Shift = TMP1;

  // The divisor, and the high and low words of the dividend.
  const auto Den = TMP2;
  const auto NumHi = TMP3;
  const auto NumLo = TMP4;

  // A partial remainder.
  const auto Rem = TMP3;

  // Check for overflow and divide by 0.
  // TODO: IF FEX handled #DE, we could simplify this I think.
  if (NumHi != Upper) {
    mov(EmitSize, NumHi, Upper);
  }
  cmp(EmitSize, Upper, Divisor);
  (void)b(ARMEmitter::Condition::CC_LO, &UpperReduced);
  udiv(EmitSize, Quotient, Upper, Divisor);
  msub(EmitSize, NumHi, Quotient, Divisor, Upper);
  (void)Bind(&UpperReduced);

  // Determine the normalization factor. We multiply den by this, so that its leading digit is at
  // least half b. In binary this means just shifting left by the number of leading zeros, so that
  // there's a 1 in the MSB.
  // We also shift numer by the same amount. This cannot overflow because numhi < den.
  // The expression (-shift & 63) is the same as (64 - shift), except it avoids the UB of shifting
  // by 64. The funny bitwise 'and' ensures that numlo does not get shifted into numhi if shift is 0.

  // shift = divlu_count_leading_zeros64(den);
  clz(EmitSize, Shift, Divisor);
  // den <<= shift;
  lslv(EmitSize, Den, Divisor, Shift);
  // numhi <<= shift;
  lslv(EmitSize, NumHi, NumHi, Shift);
  // numhi |= (numlo >> (-shift & 63)) & (-(int64_t)shift >> 63);
  mvn(EmitSize, Quotient, Shift);
  lsr(EmitSize, Remainder, Lower, 1);
  lsrv(EmitSize, Remainder, Remainder, Quotient);
  orr(EmitSize, NumHi, NumHi, Remainder);
  // numlo <<= shift;
  lslv(EmitSize, NumLo, Lower, Shift);

  // We wish to compute q1 = [n3 n2 n1] / [d1 d0].
  // Estimate q1 as [n3 n2] / [d1], and then correct it.
  // Note while qhat may be 2 digits, q1 is always 1 digit.
  {
    const auto Den1 = TMP1;
    const auto Den0 = TMP1;

    // The estimated quotient, and estimated remainder.
    const auto QHat = Quotient;
    const auto RHat = Remainder;

    // Variables used to correct the estimated quotient.
    const auto C1 = TMP1;
    const auto C2 = Remainder;

    // qhat = numhi / den1;
    lsr(EmitSize, Den1, Den, 32);
    udiv(EmitSize, QHat, NumHi, Den1);
    // rhat = numhi % den1;
    msub(EmitSize, RHat, QHat, Den1, NumHi);
    // c1 = qhat * den0;
    mov(ARMEmitter::Size::i32Bit, Den0, Den);
    mul(EmitSize, C1, QHat, Den0);
    // c2 = rhat * b + num1;
    extr(EmitSize, C2, RHat, NumLo, 32);
    // if (c1 > c2)
    //     qhat -= (c1 - c2 > den) ? 2 : 1;
    // C1 holds c1 - c2 after the subs.
    subs(EmitSize, C1, C1, C2);
    (void)b(ARMEmitter::Condition::CC_LS, &HighDigitDone);
    sub(EmitSize, QHat, QHat, 1);
    cmp(EmitSize, C1, Den);
    (void)b(ARMEmitter::Condition::CC_LS, &HighDigitDone);
    sub(EmitSize, QHat, QHat, 1);
    (void)Bind(&HighDigitDone);
    // q1 = (uint32_t)qhat;
    // This move is a nop for us.
  }

  // Compute the true (partial) remainder.
  // rem = numhi * b + num1 - q1 * den;
  extr(EmitSize, Rem, NumHi, NumLo, 32);
  msub(EmitSize, Rem, Quotient, Den, Rem);

  // We wish to compute q0 = [rem1 rem0 n0] / [d1 d0].
  // Estimate q0 as [rem1 rem0] / [d1] and correct it.
  {
    const auto Den1 = TMP1;
    const auto Den0 = TMP3;

    // The estimated quotient, and its corresponding remainder
    const auto QHat = Remainder;
    const auto RHat = TMP1;

    // Variables used to correct the estimated quotient.
    const auto C1 = TMP3;
    const auto C2 = NumLo;

    // qhat = rem / den1;
    lsr(EmitSize, Den1, Den, 32);
    udiv(EmitSize, QHat, Rem, Den1);
    // rhat = rem % den1;
    msub(EmitSize, RHat, QHat, Den1, Rem);
    // c1 = qhat * den0;
    mov(ARMEmitter::Size::i32Bit, Den0, Den);
    mul(EmitSize, C1, QHat, Den0);
    // c2 = rhat * b + num0;
    bfi(EmitSize, C2, RHat, 32, 32);
    // if (c1 > c2)
    //     qhat -= (c1 - c2 > den) ? 2 : 1;
    // C1 holds c1 - c2 after the subs.
    subs(EmitSize, C1, C1, C2);
    (void)b(ARMEmitter::Condition::CC_LS, &LowDigitDone);
    sub(EmitSize, QHat, QHat, 1);
    cmp(EmitSize, C1, Den);
    (void)b(ARMEmitter::Condition::CC_LS, &LowDigitDone);
    sub(EmitSize, QHat, QHat, 1);
    (void)Bind(&LowDigitDone);
    // q0 = (uint32_t)qhat;
    // This move is a nop for us.
  }

  // q = ((uint64_t)q1 << 32) | q0;
  orr(EmitSize, Quotient, Remainder, Quotient, ARMEmitter::ShiftType::LSL, 32);
}
//@@ Div
    {
      const auto Sign = TMP1;
      const auto AbsUpper = TMP3;
      const auto AbsLower = TMP4;
      const auto AbsDivisor = TMP2;

      mrs(TMP1, ARMEmitter::SystemRegister::NZCV);
      str(TMP1.W(), STATE.R(), offsetof(FEXCore::Core::CpuStateFrame, State.flags[X86State::RFLAG_NZCV_LOC]));

      // Extract sign bit of the dividend.
      asr(EmitSize, Sign, Upper, 63);

      // Compute absolute value of the 128 bit dividend.
      eor(EmitSize, AbsLower, Lower, Sign);
      eor(EmitSize, AbsUpper, Upper, Sign);
      subs(EmitSize, AbsLower, AbsLower, Sign);
      sbc(EmitSize, AbsUpper, AbsUpper, Sign);

      // Absolute value of the divisor.
      cmp(EmitSize, Divisor, 0);
      cneg(EmitSize, AbsDivisor, Divisor, ARMEmitter::Condition::CC_LT);

      // Now do the unsigned divide.
      EmitDivllu(Quotient, Remainder, AbsUpper, AbsLower, AbsDivisor);

      // The quotient is negative when the dividend and the divisor have different signs.
      eor(EmitSize, TMP1, Upper, Divisor);
      cmp(EmitSize, TMP1, 0);
      cneg(EmitSize, Quotient, Quotient, ARMEmitter::Condition::CC_LT);

      ldr(TMP1.W(), STATE.R(), offsetof(FEXCore::Core::CpuStateFrame, State.flags[X86State::RFLAG_NZCV_LOC]));
      msr(ARMEmitter::SystemRegister::NZCV, TMP1);

      // Compute the remainder.
      msub(EmitSize, Remainder, Quotient, Divisor, Lower);

      // Skip 64-bit path
//@@ UDiv
      mrs(TMP1, ARMEmitter::SystemRegister::NZCV);
      str(TMP1.W(), STATE.R(), offsetof(FEXCore::Core::CpuStateFrame, State.flags[X86State::RFLAG_NZCV_LOC]));

      EmitDivllu(Quotient, Remainder, Upper, Lower, Divisor);

      ldr(TMP1.W(), STATE.R(), offsetof(FEXCore::Core::CpuStateFrame, State.flags[X86State::RFLAG_NZCV_LOC]));
      msr(ARMEmitter::SystemRegister::NZCV, TMP1);

      // Compute the remainder.
      msub(EmitSize, Remainder, Quotient, Divisor, Lower);

      // Skip 64-bit path
//@@ end
