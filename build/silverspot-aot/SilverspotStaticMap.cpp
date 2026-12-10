// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-06): see SilverspotStaticMap.h (roadmap C4c).
//
// Block starts, each inside an executable section:
//   - the entry point, exported functions (not forwarders), TLS callbacks (any image);
//   - x64: every RUNTIME_FUNCTION's BeginAddress in .pdata (the exception directory);
//   - the Control Flow Guard function table (GuardCFFunctionTable), x86 and x64;
//   - x86: the targets of HIGHLOW base relocations (function pointers, vtables, jump tables, pushed addresses).
// Nothing here decodes x86: a start that does not decode is refused by FEX's frontend when it is compiled, and costs nothing else.
#include "SilverspotStaticMap.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <set>

namespace SilverspotStaticMap {
namespace {
  struct Section {
    uint32_t VA, VSize, RawPtr, RawSize, Flags;
  };

  struct Image {
    const std::vector<uint8_t>& F;
    std::vector<Section> Sections;
    bool Is64 = false;
    uint64_t Base = 0;
    uint32_t Dirs[16][2] {};

    bool Has(uint64_t Off, uint64_t Len) const {
      return Off <= F.size() && Len <= F.size() - Off;
    }
    uint16_t U16(uint64_t Off) const {
      return Has(Off, 2) ? uint16_t(F[Off] | F[Off + 1] << 8) : 0;
    }
    uint32_t U32(uint64_t Off) const {
      return Has(Off, 4) ? uint32_t(F[Off] | F[Off + 1] << 8 | F[Off + 2] << 16 | uint32_t(F[Off + 3]) << 24) : 0;
    }
    uint64_t U64(uint64_t Off) const {
      return Has(Off, 8) ? (uint64_t(U32(Off + 4)) << 32 | U32(Off)) : 0;
    }
    // File offset of [Rva, Rva+Len) when it lies in one section's raw data; ~0 when not.
    uint64_t Off(uint32_t Rva, uint32_t Len = 1) const {
      for (auto& S : Sections) {
        if (Rva >= S.VA && uint64_t(Rva) - S.VA + Len <= S.RawSize) {
          return uint64_t(S.RawPtr) + (Rva - S.VA);
        }
      }
      return ~0ull;
    }
    bool Exec(uint32_t Rva) const {
      for (auto& S : Sections) {
        const uint32_t Size = std::max(S.VSize, S.RawSize);
        if (Rva >= S.VA && Rva - S.VA < Size) {
          return (S.Flags & 0x20000000u) || (S.Flags & 0x20u); // MEM_EXECUTE or CNT_CODE
        }
      }
      return false;
    }
    std::string Str(uint32_t Rva, size_t Max = 256) const {
      const uint64_t O = Off(Rva);
      std::string S;
      for (uint64_t i = O; O != ~0ull && i < F.size() && S.size() < Max && F[i]; ++i) {
        S.push_back(char(F[i]));
      }
      return S;
    }
  };

  // One x86-32 instruction: its length, where a 32-bit displacement or immediate sits (a relocation may only land there), and
  // what it does to the flow. Anything this does not know is Bad: the path ends there, and a start whose first run hits it is
  // not code this keeps ("never translate bytes that don't decode").
  struct Insn {
    enum Kind { Plain, Jcc, Jmp, Call, Ret, End, Trap, Bad } K = Bad;
    uint32_t Len = 0;
    int DispAt = -1, ImmAt = -1;
    int32_t Rel = 0;
  };

  Insn Decode32(const uint8_t* P, size_t Avail) {
    Insn D;
    size_t i = 0;
    bool Op16 = false;
    for (; i < Avail && i < 14; ++i) {
      const uint8_t b = P[i];
      if (b == 0x66) {
        Op16 = true;
      } else if (b == 0x67) {
        return D; // 16-bit addressing: not in game code this cares about
      } else if (!(b == 0xF0 || b == 0xF2 || b == 0xF3 || b == 0x2E || b == 0x36 || b == 0x3E || b == 0x26 || b == 0x64 || b == 0x65)) {
        break;
      }
    }
    if (i >= Avail) {
      return D;
    }
    const uint8_t Op = P[i++];
    const uint32_t Z = Op16 ? 2 : 4;
    bool ModRM = false;
    uint32_t Imm = 0;
    int RelSize = 0;
    Insn::Kind K = Insn::Plain;
    int Group = -1; // F6/F7/FE/FF: the reg field decides
    if (Op == 0x0F) {
      if (i >= Avail) {
        return D;
      }
      const uint8_t Op2 = P[i++];
      if (Op2 == 0x38) {
        if (i >= Avail) {
          return D;
        }
        ++i;
        ModRM = true;
      } else if (Op2 == 0x3A) {
        if (i >= Avail) {
          return D;
        }
        ++i;
        ModRM = true;
        Imm = 1;
      } else if (Op2 >= 0x80 && Op2 <= 0x8F) {
        K = Insn::Jcc;
        RelSize = int(Z);
      } else if (Op2 == 0x0B || Op2 == 0xB9 || Op2 == 0xFF) {
        K = Insn::Trap;
        ModRM = Op2 != 0x0B;
      } else if (Op2 == 0x04 || Op2 == 0x0A || Op2 == 0x0C || Op2 == 0x0F || (Op2 >= 0x24 && Op2 <= 0x27) || Op2 == 0x36 || Op2 == 0x39 ||
                 (Op2 >= 0x3B && Op2 <= 0x3F) || Op2 == 0x7A || Op2 == 0x7B || Op2 == 0xA6 || Op2 == 0xA7) {
        return D;
      } else if ((Op2 >= 0x05 && Op2 <= 0x09) || Op2 == 0x0E || (Op2 >= 0x30 && Op2 <= 0x37) || Op2 == 0x77 || Op2 == 0xA0 || Op2 == 0xA1 ||
                 Op2 == 0xA2 || (Op2 >= 0xA8 && Op2 <= 0xAA) || (Op2 >= 0xC8 && Op2 <= 0xCF)) {
        // no operands
      } else {
        ModRM = true;
        if ((Op2 >= 0x70 && Op2 <= 0x73) || Op2 == 0xA4 || Op2 == 0xAC || Op2 == 0xBA || Op2 == 0xC2 || (Op2 >= 0xC4 && Op2 <= 0xC6)) {
          Imm = 1;
        }
      }
    } else if (Op < 0x40) {
      const uint8_t Lo = Op & 7;
      if (Lo < 4) {
        ModRM = true;
      } else if (Lo == 4) {
        Imm = 1;
      } else if (Lo == 5) {
        Imm = Z;
      } // 6, 7: push/pop segment, daa/das/aaa/aas (prefixes were taken above)
    } else if (Op < 0x62 || (Op >= 0x6C && Op <= 0x6F) || (Op >= 0x90 && Op <= 0x99) || (Op >= 0x9B && Op <= 0x9F) ||
               (Op >= 0xA4 && Op <= 0xA7) || (Op >= 0xAA && Op <= 0xAF) || Op == 0xC9 || Op == 0xCE || Op == 0xD7 ||
               (Op >= 0xEC && Op <= 0xEF) || Op == 0xF5 || (Op >= 0xF8 && Op <= 0xFD)) {
      // no operands
    } else if (Op == 0x62 || Op == 0x63 || (Op >= 0x84 && Op <= 0x8F) || (Op >= 0xD0 && Op <= 0xD3) || (Op >= 0xD8 && Op <= 0xDF)) {
      ModRM = true;
    } else if (Op == 0x68) {
      Imm = Z;
    } else if (Op == 0x69 || Op == 0x81 || Op == 0xC7) {
      ModRM = true;
      Imm = Z;
    } else if (Op == 0x6A || Op == 0xA8 || (Op >= 0xB0 && Op <= 0xB7) || Op == 0xCD || Op == 0xD4 || Op == 0xD5 || (Op >= 0xE4 && Op <= 0xE7)) {
      Imm = 1;
    } else if (Op == 0x6B || Op == 0x80 || Op == 0x82 || Op == 0x83 || Op == 0xC0 || Op == 0xC1 || Op == 0xC6) {
      ModRM = true;
      Imm = 1;
    } else if ((Op >= 0x70 && Op <= 0x7F) || (Op >= 0xE0 && Op <= 0xE3)) {
      K = Insn::Jcc;
      RelSize = 1;
    } else if (Op >= 0xA0 && Op <= 0xA3) {
      D.DispAt = int(i);
      i += 4; // moffs32
    } else if (Op == 0xA9 || (Op >= 0xB8 && Op <= 0xBF)) {
      Imm = Z;
    } else if (Op == 0xC2 || Op == 0xCA) {
      K = Insn::Ret;
      Imm = 2;
    } else if (Op == 0xC3 || Op == 0xCB || Op == 0xCF) {
      K = Insn::Ret;
    } else if (Op == 0xC4 || Op == 0xC5) {
      if (i >= Avail || (P[i] >> 6) == 3) {
        return D; // VEX
      }
      ModRM = true;
    } else if (Op == 0xC8) {
      Imm = 3;
    } else if (Op == 0xCC || Op == 0xF1 || Op == 0xF4) {
      K = Insn::Trap;
    } else if (Op == 0xE8) {
      K = Insn::Call;
      RelSize = int(Z);
    } else if (Op == 0xE9) {
      K = Insn::Jmp;
      RelSize = int(Z);
    } else if (Op == 0xEB) {
      K = Insn::Jmp;
      RelSize = 1;
    } else if (Op == 0xF6 || Op == 0xF7 || Op == 0xFE || Op == 0xFF) {
      ModRM = true;
      Group = Op;
    } else {
      return D; // 9A/EA far transfers, D6, and the rest
    }
    if (RelSize == 2) {
      return D; // 16-bit branch targets: not game code
    }
    if (ModRM) {
      if (i >= Avail) {
        return D;
      }
      const uint8_t M = P[i++], Mod = M >> 6, Rm = M & 7, Reg = (M >> 3) & 7;
      if (Group == 0xF6 || Group == 0xF7) {
        Imm = Reg < 2 ? (Group == 0xF6 ? 1 : Z) : 0;
      } else if (Group == 0xFE && Reg > 1) {
        return D;
      } else if (Group == 0xFF) {
        if (Reg == 7) {
          return D;
        }
        if (Reg == 4 || Reg == 5) {
          K = Insn::End; // indirect jmp: the target is not known here
        }
      }
      if (Mod != 3) {
        uint8_t Base = Rm;
        if (Rm == 4) {
          if (i >= Avail) {
            return D;
          }
          Base = P[i++] & 7;
        }
        if (Mod == 1) {
          i += 1;
        } else if (Mod == 2 || (Mod == 0 && Base == 5)) {
          D.DispAt = int(i);
          i += 4;
        }
      }
    }
    if (Imm == 4) {
      D.ImmAt = int(i);
    }
    i += Imm;
    if (RelSize) {
      if (i + RelSize > Avail) {
        return D;
      }
      D.Rel = RelSize == 1 ? int8_t(P[i]) : int32_t(uint32_t(P[i]) | uint32_t(P[i + 1]) << 8 | uint32_t(P[i + 2]) << 16 | uint32_t(P[i + 3]) << 24);
      i += RelSize;
    }
    if (i > 15 || i > Avail) {
      return D;
    }
    D.K = K;
    D.Len = uint32_t(i);
    return D;
  }

  std::string Lower(std::string S) {
    for (auto& C : S) {
      C = char(std::tolower(static_cast<unsigned char>(C)));
    }
    return S;
  }
  // Code bytes at Rva: inside an executable section's raw data, with how many follow in it.
  const uint8_t* Code(const Image& I, uint32_t Rva, size_t& Avail) {
    for (auto& S : I.Sections) {
      if ((S.Flags & 0x20000000u || S.Flags & 0x20u) && Rva >= S.VA && Rva - S.VA < S.RawSize &&
          uint64_t(S.RawPtr) + S.RawSize <= I.F.size()) {
        Avail = S.RawSize - (Rva - S.VA);
        return I.F.data() + S.RawPtr + (Rva - S.VA);
      }
    }
    return nullptr;
  }

  // One instruction at Rva, Bad unless every relocation inside it sits on its 32-bit displacement or immediate.
  Insn At(const Image& I, uint32_t Rva, const std::vector<uint32_t>& RelocSites) {
    size_t Avail = 0;
    const uint8_t* P = Code(I, Rva, Avail);
    Insn D = P ? Decode32(P, Avail) : Insn {};
    if (D.K == Insn::Bad) {
      return D;
    }
    for (auto It = std::lower_bound(RelocSites.begin(), RelocSites.end(), Rva > 3 ? Rva - 3 : 0); It != RelocSites.end() && *It < Rva + D.Len;
         ++It) {
      const int64_t Off = int64_t(*It) - Rva;
      if (Off != D.DispAt && Off != D.ImmAt) {
        return Insn {};
      }
    }
    return D;
  }

  // Does the code at Rva look like code: its first straight run (to a return or a jump, at most 32 instructions) decodes, and it
  // does not open with zero bytes or a trap (padding)?
  bool LooksLikeCode(const Image& I, uint32_t Rva, const std::vector<uint32_t>& RelocSites) {
    size_t Avail = 0;
    const uint8_t* P = Code(I, Rva, Avail);
    if (!P || (Avail >= 2 && P[0] == 0 && P[1] == 0)) {
      return false;
    }
    for (int n = 0; n < 32; ++n) {
      const Insn D = At(I, Rva, RelocSites);
      if (D.K == Insn::Bad || (n == 0 && D.K == Insn::Trap)) {
        return false;
      }
      if (D.K == Insn::Ret || D.K == Insn::Jmp || D.K == Insn::End || D.K == Insn::Trap) {
        return true;
      }
      Rva += D.Len;
    }
    return true;
  }

  // x86: a relocation target is kept only when it looks like code (jump tables and data in .text are relocation targets too).
  // Then a bounded recursive descent from every start: each path follows branches until a return, an indirect jump or bytes that
  // do not decode, and every direct call's target that looks like code becomes a start (FEX's multiblock already enters at
  // return sites and branch targets, so only call targets are new blocks). False when the bound stopped it.
  template<typename AddFn>
  bool Descend(const Image& I, uint32_t ImageSize, const std::vector<uint32_t>& RelocSites, std::map<uint32_t, uint8_t>& Starts, AddFn& Add) {
    for (auto It = Starts.begin(); It != Starts.end();) {
      if (It->second == Reloc && !LooksLikeCode(I, It->first, RelocSites)) {
        It = Starts.erase(It);
      } else {
        ++It;
      }
    }
    if (ImageSize == 0 || ImageSize > (1u << 30)) {
      return true;
    }
    std::vector<bool> Seen(ImageSize);
    std::vector<uint32_t> Functions, Paths;
    for (auto& [Rva, Why] : Starts) {
      Functions.push_back(Rva);
    }
    uint64_t Budget = 1u << 23;
    while (!Functions.empty()) {
      Paths.push_back(Functions.back());
      Functions.pop_back();
      while (!Paths.empty()) {
        uint32_t Rva = Paths.back();
        Paths.pop_back();
        while (Rva < ImageSize && !Seen[Rva]) {
          if (!Budget--) {
            return false;
          }
          const Insn D = At(I, Rva, RelocSites);
          if (D.K == Insn::Bad) {
            break;
          }
          Seen[Rva] = true;
          const uint32_t Next = Rva + D.Len, Target = Next + uint32_t(D.Rel);
          if (D.K == Insn::Jcc) {
            Paths.push_back(Target);
          } else if (D.K == Insn::Call && !Starts.count(Target) && LooksLikeCode(I, Target, RelocSites)) {
            Add(Target, Source::Descent);
            if (Starts.count(Target)) {
              Functions.push_back(Target);
            }
          } else if (D.K == Insn::Jmp) {
            Rva = Target;
            continue;
          } else if (D.K == Insn::Ret || D.K == Insn::End || D.K == Insn::Trap) {
            break;
          }
          Rva = Next;
        }
      }
    }
    return true;
  }
} // namespace

Module Read(const std::string& Path, const std::vector<uint8_t>& File, size_t MaxStarts) {
  Module M;
  M.Path = Path;
  M.FileSize = File.size();
  Image I {File, {}};
  if (File.size() < 64 || File[0] != 'M' || File[1] != 'Z') {
    M.Error = "not a PE file";
    return M;
  }
  const uint32_t Nt = I.U32(60);
  if (!I.Has(Nt, 24) || memcmp(&File[Nt], "PE\0\0", 4) != 0) {
    M.Error = "no PE header";
    return M;
  }
  const uint16_t Machine = I.U16(Nt + 4), NSec = I.U16(Nt + 6), OptSize = I.U16(Nt + 20);
  const uint64_t Opt = Nt + 24;
  const uint16_t Magic = I.U16(Opt);
  if (!((Machine == 0x8664 && Magic == 0x20b) || (Machine == 0x14c && Magic == 0x10b))) {
    M.Error = "not an x86 or x64 image";
    return M;
  }
  I.Is64 = M.Is64 = Magic == 0x20b;
  I.Base = M.ImageBase = I.Is64 ? I.U64(Opt + 24) : I.U32(Opt + 28);
  M.ImageSize = I.U32(Opt + 56);
  M.TimeDateStamp = I.U32(Nt + 8);
  const uint64_t DirAt = Opt + (I.Is64 ? 112 : 96);
  const uint32_t NDirs = std::min<uint32_t>(16, I.U32(DirAt - 4));
  for (uint32_t i = 0; i < NDirs && DirAt + i * 8 + 8 <= Opt + OptSize; ++i) {
    I.Dirs[i][0] = I.U32(DirAt + i * 8);
    I.Dirs[i][1] = I.U32(DirAt + i * 8 + 4);
  }
  const uint64_t SecAt = Opt + OptSize;
  if (NSec == 0 || NSec > 96 || !I.Has(SecAt, uint64_t(NSec) * 40)) {
    M.Error = "bad section table";
    return M;
  }
  for (uint16_t i = 0; i < NSec; ++i) {
    const uint64_t S = SecAt + i * 40ull;
    I.Sections.push_back({I.U32(S + 12), I.U32(S + 8), I.U32(S + 20), I.U32(S + 16), I.U32(S + 36)});
  }

  // Silverspot (2026-12-10): code that is packed or encrypted on disk (Steam's DRM wrapper, UPX, most protectors) unpacks itself
  // in memory when the game runs, so what the file holds at a block start is not what runs there: translating it ahead of time is
  // wasted work whose records are never used. The bytes tell: packed data has close to 8 bits of entropy a byte, x86 code about 6.
  // Such a module has no starts here; the game's own run translates it, and the translation cache keeps that.
  {
    uint64_t Count[256] {}, Total = 0;
    for (auto& S : I.Sections) {
      if (!((S.Flags & 0x20000000u) || (S.Flags & 0x20u)) || !I.Has(S.RawPtr, S.RawSize)) {
        continue;
      }
      for (uint32_t i = 0; i < S.RawSize; ++i) {
        ++Count[File[S.RawPtr + i]];
      }
      Total += S.RawSize;
    }
    if (Total >= 4096) {
      double Bits = 0;
      for (auto C : Count) {
        if (C) {
          const double P = double(C) / double(Total);
          Bits -= P * std::log2(P);
        }
      }
      if (Bits > 7.2) {
        M.Packed = true;
        return M;
      }
    }
  }

  // An ARM64EC or ARM64X image (machine AMD64 with CHPE metadata in its load config) holds native code: nothing to translate.
  if (I.Is64 && I.Dirs[10][0]) {
    const uint64_t L = I.Off(I.Dirs[10][0], 0xD0);
    if (L != ~0ull && I.U32(L) >= 0xD0 && I.U64(L + 0xC8)) {
      M.Error = "an ARM64EC image (native code)";
      return M;
    }
  }

  std::map<uint32_t, uint8_t> Starts;
  bool Dropped = false;
  auto Add = [&](uint32_t Rva, Source Why) {
    if (!I.Exec(Rva)) {
      return;
    }
    auto It = Starts.find(Rva);
    if (It != Starts.end()) {
      It->second |= Why;
    } else if (Starts.size() < MaxStarts) {
      Starts.emplace(Rva, uint8_t(Why));
    } else {
      Dropped = true;
    }
  };
  auto VaToRva = [&](uint64_t Va) -> uint32_t {
    return Va >= I.Base && Va - I.Base < 0x100000000ull ? uint32_t(Va - I.Base) : 0;
  };

  // The entry point.
  if (uint32_t E = I.U32(Opt + 16)) {
    Add(E, Entry);
  }
  // Exports (a function RVA inside the export directory is a forwarder string).
  if (I.Dirs[0][0] && I.Off(I.Dirs[0][0], 40) != ~0ull) {
    const uint64_t Ed = I.Off(I.Dirs[0][0], 40);
    const uint32_t NFuncs = std::min<uint32_t>(I.U32(Ed + 20), 1u << 20), Funcs = I.U32(Ed + 28);
    const uint64_t FOff = I.Off(Funcs, NFuncs * 4);
    for (uint32_t i = 0; FOff != ~0ull && i < NFuncs; ++i) {
      const uint32_t F = I.U32(FOff + i * 4ull);
      if (F && !(F >= I.Dirs[0][0] && F - I.Dirs[0][0] < I.Dirs[0][1])) {
        Add(F, Export);
      }
    }
  }
  // Imports (for ordering a folder).
  if (I.Dirs[1][0]) {
    for (uint32_t i = 0; i < 4096; ++i) {
      const uint64_t D = I.Off(I.Dirs[1][0] + i * 20, 20);
      if (D == ~0ull || I.U32(D + 12) == 0) {
        break;
      }
      std::string Name = Lower(I.Str(I.U32(D + 12)));
      if (!Name.empty()) {
        M.Imports.push_back(Name);
      }
    }
  }
  // TLS callbacks: AddressOfCallBacks is a VA of a zero-ended array of VAs.
  if (I.Dirs[9][0]) {
    const uint64_t T = I.Off(I.Dirs[9][0], I.Is64 ? 40 : 24);
    if (T != ~0ull) {
      const uint64_t CbVa = I.Is64 ? I.U64(T + 24) : I.U32(T + 12);
      if (const uint32_t CbRva = VaToRva(CbVa)) {
        for (uint32_t i = 0; i < 256; ++i) {
          const uint64_t At = I.Off(CbRva + i * (I.Is64 ? 8 : 4), I.Is64 ? 8 : 4);
          const uint64_t Va = At == ~0ull ? 0 : (I.Is64 ? I.U64(At) : I.U32(At));
          if (!Va) {
            break;
          }
          if (const uint32_t R = VaToRva(Va)) {
            Add(R, Tls);
          }
        }
      }
    }
  }
  // x64: .pdata.
  if (I.Is64 && I.Dirs[3][0] && I.Dirs[3][1] >= 12) {
    const uint32_t N = std::min<uint32_t>(I.Dirs[3][1] / 12, 1u << 22);
    const uint64_t P = I.Off(I.Dirs[3][0], N * 12);
    for (uint32_t i = 0; P != ~0ull && i < N; ++i) {
      if (const uint32_t B = I.U32(P + i * 12ull)) {
        Add(B, Pdata);
      }
    }
  }
  // Control Flow Guard's function table, from the load config.
  if (I.Dirs[10][0]) {
    const uint64_t L = I.Off(I.Dirs[10][0], 4);
    const uint32_t LSize = L == ~0ull ? 0 : I.U32(L);
    const uint32_t TableAt = I.Is64 ? 0x80 : 0x50, CountAt = I.Is64 ? 0x88 : 0x54, FlagsAt = I.Is64 ? 0x90 : 0x58;
    if (L != ~0ull && LSize >= FlagsAt + 4 && I.Off(I.Dirs[10][0], FlagsAt + 4) != ~0ull) {
      const uint64_t TableVa = I.Is64 ? I.U64(L + TableAt) : I.U32(L + TableAt);
      const uint64_t Count = std::min<uint64_t>(I.Is64 ? I.U64(L + CountAt) : I.U32(L + CountAt), 1u << 22);
      const uint32_t Stride = 4 + ((I.U32(L + FlagsAt) & 0xF0000000u) >> 28);
      const uint32_t TableRva = VaToRva(TableVa);
      const uint64_t T = TableRva ? I.Off(TableRva, uint32_t(std::min<uint64_t>(Count * Stride, 0xffffffffu))) : ~0ull;
      for (uint64_t i = 0; T != ~0ull && i < Count; ++i) {
        Add(I.U32(T + i * Stride), GuardCF);
      }
    }
  }
  // x86: base relocation targets (HIGHLOW) that land in executable sections.
  std::vector<uint32_t> RelocSites;
  if (!I.Is64 && I.Dirs[5][0] && I.Dirs[5][1]) {
    uint32_t At = 0;
    while (At + 8 <= I.Dirs[5][1]) {
      const uint64_t B = I.Off(I.Dirs[5][0] + At, 8);
      if (B == ~0ull) {
        break;
      }
      const uint32_t Page = I.U32(B), Size = I.U32(B + 4);
      if (Size < 8 || At + Size > I.Dirs[5][1]) {
        break;
      }
      const uint64_t E = I.Off(I.Dirs[5][0] + At + 8, Size - 8);
      for (uint32_t k = 0; E != ~0ull && k < (Size - 8) / 2; ++k) {
        const uint16_t V = I.U16(E + k * 2ull);
        if ((V >> 12) == 3) { // IMAGE_REL_BASED_HIGHLOW
          const uint64_t Where = I.Off(Page + (V & 0xfff), 4);
          RelocSites.push_back(Page + (V & 0xfff));
          if (Where != ~0ull) {
            if (const uint32_t R = VaToRva(I.U32(Where))) {
              Add(R, Reloc);
            }
          }
        }
      }
      At += Size;
    }
  }

  if (!I.Is64) {
    std::sort(RelocSites.begin(), RelocSites.end());
    if (!Descend(I, M.ImageSize, RelocSites, Starts, Add)) {
      M.Error = "the 32-bit descent stopped at its bound";
    }
  }

  for (auto& [Rva, Why] : Starts) {
    M.Starts.push_back(Rva);
    M.StartSources.push_back(Why);
  }
  if (Dropped) {
    M.Error = "more starts than the limit; the rest were dropped";
  }
  return M;
}

std::vector<Module> ScanFolder(const std::string& Root, const std::string& Main) {
  namespace fs = std::filesystem;
  std::vector<Module> Out;
  std::error_code Ec;
  const fs::path R = fs::u8path(Root); // UTF-8 on every host (a Windows path is not the ANSI code page)
  auto It = fs::recursive_directory_iterator(R, fs::directory_options::skip_permission_denied, Ec);
  std::vector<std::string> Files;
  for (; !Ec && It != fs::recursive_directory_iterator() && Files.size() < 4096; It.increment(Ec)) {
    if (It.depth() > 6) {
      It.disable_recursion_pending();
      continue;
    }
    const auto& E = *It;
    if (E.is_symlink(Ec) || !E.is_regular_file(Ec)) {
      continue;
    }
    const std::string Ext = Lower(E.path().extension().u8string());
    if ((Ext == ".exe" || Ext == ".dll") && E.file_size(Ec) <= (512ull << 20)) {
      Files.push_back(fs::relative(E.path(), R, Ec).generic_u8string());
    }
  }
  std::string Pick = Main;
  if (Pick.empty()) {
    uint64_t Best = 0;
    for (auto& F : Files) {
      const uint64_t S = fs::file_size(R / fs::u8path(F), Ec);
      if (Lower(fs::u8path(F).extension().u8string()) == ".exe" && !Ec && S > Best) {
        Best = S;
        Pick = F;
      }
    }
  }
  for (auto& F : Files) {
    std::ifstream In(R / fs::u8path(F), std::ios::binary);
    std::vector<uint8_t> Bytes((std::istreambuf_iterator<char>(In)), std::istreambuf_iterator<char>());
    Out.push_back(Read(F, Bytes));
  }
  // How many modules of the folder import each one (by file name, any case).
  std::map<std::string, uint32_t> Refs;
  for (auto& M : Out) {
    std::set<std::string> Seen(M.Imports.begin(), M.Imports.end());
    for (auto& N : Seen) {
      ++Refs[N];
    }
  }
  for (auto& M : Out) {
    M.Refs = Refs[Lower(fs::u8path(M.Path).filename().u8string())];
  }
  std::stable_sort(Out.begin(), Out.end(), [&](const Module& A, const Module& B) {
    const bool AM = A.Path == Pick, BM = B.Path == Pick;
    if (AM != BM) {
      return AM;
    }
    if (A.Refs != B.Refs) {
      return A.Refs > B.Refs;
    }
    if (A.FileSize != B.FileSize) {
      return A.FileSize > B.FileSize;
    }
    return A.Path < B.Path;
  });
  return Out;
}

std::string Format(const std::vector<Module>& Modules) {
  std::string S = "# silverspot-static-map v1\n";
  char Buf[64];
  for (auto& M : Modules) {
    if (M.Starts.empty()) {
      continue;
    }
    S += "module " + M.Path + " " + (M.Is64 ? "64" : "32") + " " + std::to_string(M.ImageSize) + " " + std::to_string(M.Starts.size()) + "\n";
    for (size_t i = 0; i < M.Starts.size(); ++i) {
      snprintf(Buf, sizeof(Buf), i % 16 ? " %x" : "%x", M.Starts[i]);
      S += Buf;
      if (i % 16 == 15 || i + 1 == M.Starts.size()) {
        S += "\n";
      }
    }
  }
  return S;
}

} // namespace SilverspotStaticMap
