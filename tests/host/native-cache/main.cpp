// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): drives the native tier of build/fex-ircache/SilverspotIRCache.cpp the way Core.cpp does (roadmap C3).
//   main <store|lookup|verify|thunk|keepbase|storeafter> [change|other|<command>]   with SILVERSPOT_FEX_IRCACHE (and
//   SILVERSPOT_FEX_NATIVECACHE) set. storeafter runs <command> (another process of the game) after the cache is open, then stores.
//   SS_TEST_SLOT=n picks another block of the image.
// The guest "image" sits at a fixed address so keys and guest hashes match from one run to the next.
#include "Interface/Core/SilverspotIRCache.h"
#include "Interface/Context/Context.h"

#include <cstdlib>
#include <cstring>
#include <sys/mman.h>
#ifdef WITH_STATS
#include "Interface/Core/SilverspotStatsFEX.h"
static silverspot_stats Page {};
#endif

namespace SIC = FEXCore::SilverspotIRCache;
// SS_TEST_REBASE=1 loads the same image 0x100000000 higher (roadmap C4a: a record kept at one address is placed at another).
static const uint64_t Image = getenv("SS_TEST_REBASE") ? 0x2100000000ull : 0x2000000000ull;
static constexpr uint64_t ImageSize = 0x10000;
static const uint64_t Base = Image - 0x1000, RIP = Image + 0x40 + (getenv("SS_TEST_SLOT") ? 0x100 * strtoull(getenv("SS_TEST_SLOT"), nullptr, 10) : 0);

static SIC::NativeBlock Block(uint8_t Seed, uint32_t RelocType) {
  SIC::NativeBlock B;
  for (int i = 0; i < 256; ++i) B.Code.push_back(static_cast<uint8_t>(Seed + i * 7));
  auto Reloc = [&](uint64_t Offset, uint32_t Type) {
    uint8_t R[48] {};
    memcpy(R, &Offset, 8);
    memcpy(R + 8, &Type, 4);
    B.Relocations.insert(B.Relocations.end(), R, R + 48);
  };
  Reloc(16, RelocType);   // a guest RIP move (16 bytes), or the type asked for
  Reloc(64, 0);           // a named symbol literal (8 bytes)
  B.EntryPoints.emplace_back(RIP - Base, 4);
  B.CodeBeginOffset = 4;
  B.CodeOnlySize = 200;
  return B;
}

int main(int argc, char** argv) {
#ifdef MAP_FIXED_NOREPLACE
  const int Fixed = MAP_FIXED_NOREPLACE;
#else
  const int Fixed = 0; // a hint: macOS places it there when the range is free
#endif
  void* Mem = mmap(reinterpret_cast<void*>(Image), ImageSize, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | Fixed, -1, 0);
  if (Mem != reinterpret_cast<void*>(Image)) return 90;
#ifdef WITH_STATS
  Page.magic = SILVERSPOT_STATS_MAGIC;
  Page.version = SILVERSPOT_STATS_VERSION;
  char Env[32];
  snprintf(Env, sizeof(Env), "%#llx", (unsigned long long)reinterpret_cast<uintptr_t>(&Page));
  setenv(SILVERSPOT_STATS_ENV, Env, 1);
#endif
  for (uint64_t i = 0; i < ImageSize; ++i) reinterpret_cast<uint8_t*>(Image)[i] = static_cast<uint8_t>(i * 13);
  if (argc > 2 && !strcmp(argv[2], "change")) reinterpret_cast<uint8_t*>(RIP)[3] ^= 0xff;   // the game was updated
  FEXCore::Context::StubSyscalls Sys;
  Sys.S = {Base, Image, Image + ImageSize, {42}};
  FEXCore::Context::ContextImpl CTX;
  CTX.SyscallHandler = &Sys;
  FEXCore::Core::InternalThreadState Thread {1};
  SIC::Init(&CTX);
  printf("padding=%d native=%d\n", SIC::NativePadding(), SIC::NativeEnabled());
  const std::string Mode = argv[1];

  // What GenerateIR does on a miss: the IR goes into the IR cache (which notes the block for the native tier).
  auto StoreIR = [&] {
    std::vector<std::pair<uint64_t, uint64_t>> Ranges {{RIP, 32}};
    uint64_t Data[4] {1, 2, 3, 4}, List[2] {5, 6};
    SIC::Store(&CTX, &Thread, RIP, 0, false, Data, sizeof(Data), List, sizeof(List), 5, 32, RIP, 32, Ranges, {RIP}, {RIP >> 12});
  };
  if (Mode == "storeafter" && argc > 2 && system(argv[2]) != 0) return 91;
  if (Mode == "store" || Mode == "verify" || Mode == "thunk" || Mode == "keepbase" || Mode == "storeafter") {
    SIC::NativeHit Hit;
    if (Mode == "verify" && SIC::NativeLookup(&CTX, &Thread, RIP, 0, false, Hit)) printf("placed-in-verify\n");
    StoreIR();
    const uint64_t Keep = SIC::NativeKeepBase(&Thread, RIP, 0);
    printf("keepbase=%#llx other=%#llx\n", (unsigned long long)Keep, (unsigned long long)SIC::NativeKeepBase(&Thread, RIP + 1, 0));
    if (Mode == "keepbase") return 0;
    StoreIR();   // the RIP+1 question dropped the note: take it again
    if (SIC::NativeKeepBase(&Thread, RIP, 0)) {
      SIC::NativeStore(&Thread, Block(argc > 2 && !strcmp(argv[2], "other") ? 9 : 1, Mode == "thunk" ? 1 : 3));
      printf("stored\n");
    }
    return 0;
  }
  if (Mode == "lookup") {
    SIC::NativeHit Hit;
    if (!SIC::NativeLookup(&CTX, &Thread, RIP, 0, false, Hit)) {
      printf("miss\n");
#ifdef WITH_STATS
      uint64_t Corrupt = 0;
      for (auto V : Page.corrupt[SILVERSPOT_TIER_NATIVE]) Corrupt += V;
      for (auto V : Page.corrupt[SILVERSPOT_TIER_IR]) Corrupt += V;
      printf("stats corrupt=%llu\n", (unsigned long long)Corrupt);
#endif
      return 0;
    }
    const auto Want = Block(1, 3);
    printf("hit base=%#llx same-code=%d same-relocations=%d entries=%zu entry0=%#llx@%llu codebegin=%llu codeonly=%llu pages=%zu\n",
           (unsigned long long)Hit.GuestBase, Hit.Block.Code == Want.Code, Hit.Block.Relocations == Want.Relocations,
           Hit.Block.EntryPoints.size(), (unsigned long long)(Hit.Block.EntryPoints[0].first + Hit.GuestBase),
           (unsigned long long)Hit.Block.EntryPoints[0].second, (unsigned long long)Hit.Block.CodeBeginOffset,
           (unsigned long long)Hit.Block.CodeOnlySize, Hit.CodePages.size());
    printf("rip=%#llx\n", (unsigned long long)RIP);
#ifdef WITH_STATS
    printf("stats native-hit=%llu\n", (unsigned long long)Page.blocks_native_hit);
#endif
    return 0;
  }
  return 2;
}
