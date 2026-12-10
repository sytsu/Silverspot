// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-01): FEX's translation of a game's x86 code kept between starts. See SilverspotIRCache.h.
//
// One file per bucket (everything that changes translation, hashed) in the folder SILVERSPOT_FEX_IRCACHE names. The file is a run of
// records, each [magic, size, key, checksum of the payload, payload]; it is read once at start into an index (key -> offset) and
// appended to as blocks are translated. A record that does not check out ends the scan, and a lookup checks its record again before
// use, so a torn write (two processes of one game appending at once) costs entries, never wrong code.
#define XXH_STATIC_LINKING_ONLY // XXH3_state_t on the stack
#include <xxhash.h>

#include "Interface/Core/SilverspotIRCache.h"
#if __has_include("Interface/Core/SilverspotSourceId.h")
#include "Interface/Core/SilverspotSourceId.h" // Silverspot: tools/silverspot-fex-source-id.py, written for each build
#endif
// Silverspot (2026-12-06, roadmap M1): damaged records counted for [cache-miss-corrupt] (tools/patch-fex-ios-stats.py adds the header).
#if __has_include("Interface/Core/SilverspotStatsFEX.h")
#include "Interface/Core/SilverspotStatsFEX.h"
#define SILVERSPOT_IR_CORRUPT(Reason) FEXCore::SilverspotStats::Corrupt(SILVERSPOT_TIER_IR, Reason)
#else
#define SILVERSPOT_IR_CORRUPT(Reason) ((void)0)
#endif
// Silverspot (2026-12-06, roadmap C3): the native tier's counters (blocks-native-hit, [cache-miss-corrupt] native).
#if __has_include("Interface/Core/SilverspotStatsFEX.h")
#define SILVERSPOT_NATIVE_CORRUPT(Reason) FEXCore::SilverspotStats::Corrupt(SILVERSPOT_TIER_NATIVE, Reason)
#define SILVERSPOT_NATIVE_HIT() \
  do { \
    if (auto* SS = FEXCore::SilverspotStats::Page()) silverspot_stats_add(&SS->blocks_native_hit, 1); \
  } while (0)
#else
#define SILVERSPOT_NATIVE_CORRUPT(Reason) ((void)0)
#define SILVERSPOT_NATIVE_HIT() ((void)0)
#endif

#include "Interface/Context/Context.h"
#include "Interface/Core/Frontend.h"

#include <FEXCore/Debug/InternalThreadState.h>
#include <FEXCore/HLE/SyscallHandler.h>
#include <FEXCore/Utils/LogManager.h>
#include <FEXCore/fextl/fmt.h>
#include <FEXCore/fextl/string.h>
#include <FEXCore/fextl/unordered_map.h>

#include <algorithm>
#include <atomic>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <xxhash.h>

#ifdef _WIN32
#include <direct.h>
#else
#include <sys/stat.h>
#endif

namespace FEXCore::SilverspotIRCache {
namespace {
  constexpr uint32_t Magic = 0x52495353;       // "SSIR"
  constexpr uint32_t NativeMagic = 0x434E5353; // "SSNC" (roadmap C3)
  constexpr uint64_t MaxFileBytes = 384ull << 20;
  constexpr uint32_t MaxRecordBytes = 4u << 20;

  struct RecordHeader {
    uint32_t Magic;
    uint32_t PayloadSize;
    uint64_t Key;
    uint64_t Checksum;
  };

  struct PayloadHeader {
    uint64_t TotalInstructions;
    uint64_t TotalInstructionsLength;
    uint64_t StartAddr;
    uint64_t Length;
    uint64_t GuestHash;
    uint64_t DataSize;
    uint64_t ListSize;
    uint32_t RangeCount;
    uint32_t EntryCount;
    uint32_t PageCount;
    uint32_t Pad;
  };

  struct Entry {
    uint64_t Offset; // of the payload
    uint32_t Size;
  };

  // An SSNC payload: this header, the guest ranges (start, size), the guest entry points and code pages, the host entry points
  // (image-relative guest address, offset in the code), the relocations, then the code.
  struct NativePayload {
    uint64_t TotalInstructions;
    uint64_t TotalInstructionsLength;
    uint64_t StartAddr;
    uint64_t Length;
    uint64_t GuestHash;
    uint64_t CodeSize;
    uint64_t RelocationBytes;
    uint64_t CodeBeginOffset;
    uint64_t CodeOnlySize;
    uint32_t RangeCount;
    uint32_t EntryCount;
    uint32_t PageCount;
    uint32_t HostEntryCount;
  };
  constexpr uint32_t RelocationSize = 48; // sizeof(FEXCore::CPU::Relocation), checked where the backend fills a NativeBlock

  // What the IR side knew about the block the backend is compiling now, per thread (the native record repeats it).
  struct Pending {
    uint64_t GuestRIP;
    uint64_t MaxInst;
    uint64_t Key;
    uint64_t GuestBase;
    NativePayload P;
    fextl::vector<std::pair<uint64_t, uint64_t>> Ranges;
    fextl::set<uint64_t> EntryPoints;
    fextl::set<uint64_t> CodePages;
  };

  std::mutex Lock;
  bool On = false;
  bool Initialized = false;
  uint64_t Bucket = 0;
  FILE* File = nullptr; // read and appended, under Lock
  uint64_t FileBytes = 0;
  fextl::unordered_map<uint64_t, Entry>* Index = nullptr;
  // A hit's IR stays in its thread's buffer until that thread's next hit (the backend compiles from it after GenerateIR returns).
  fextl::unordered_map<const void*, fextl::vector<uint64_t>>* Buffers = nullptr;
  std::atomic<uint64_t> Hits {0}, Misses {0}, Stores {0}, Refused {0};
  std::atomic<int> NativeMode {0}; // 0 off, 1 on, 2 verify
  // Silverspot (2026-12-10): SILVERSPOT_FEX_NATIVECACHE=auto, the tier checking itself on this device. Kept code is compared (as
  // verify does) until NativeTrustNeed blocks have come out the same for this file, then it is placed; one kept block in 32 is still
  // translated again and compared. One block that comes out different turns the tier off for this file for good (a marker file
  // beside it, so no later writer undoes it).
  bool NativeAuto = false;
  uint64_t NativeTrustNeed = 256, NativeTrustBase = 0;
  fextl::string TrustPath, DistrustPath;
  std::atomic<uint64_t> NativeSpot {0};
  uint64_t TornEnd = 0; // where the file ended when its tail did not read as records
  fextl::unordered_map<uint64_t, Entry>* NativeIndex = nullptr;
  fextl::unordered_map<const void*, Pending>* PendingNative = nullptr;
  std::atomic<uint64_t> NativeHits {0}, NativeStores {0}, NativeSame {0}, NativeDifferent {0}, NativeRefused {0};

  // Roadmap C4c part 1 (Silverspot, 2026-12-08): recorded code maps, with SILVERSPOT_FEX_CODEMAP=1. Each block a 64-bit game has
  // translated is written down as its offset in its image, one file per image build, so silverspot-aot.exe (Prepare's ahead-of-time
  // stage) compiles everything the game ran before when the cache starts over (a new FEX), without playing. Maps hold module names
  // and offsets only, no game bytes. Under Lock.
  bool MapsOn = false;
  fextl::string MapsFolder;
  fextl::unordered_map<uint64_t, FILE*>* Maps = nullptr; // by FileId; nullptr: not written (no header, or the file is full)
  constexpr long MaxMapBytes = 4l << 20;
  std::atomic<uint64_t> MapEntries {0};

  // <base name>-<TimeDateStamp>-<SizeOfImage>.ssmap, the name silverspot-aot.exe gives the module it reads
  // (build/silverspot-aot/SilverspotCodeMap.h). Empty when the image's headers do not read.
  fextl::string MapName(uint64_t GuestBase, uint64_t FileStartVA, const fextl::string& Filename) {
    const auto* Image = reinterpret_cast<const uint8_t*>(GuestBase + FileStartVA);
    if (Image[0] != 'M' || Image[1] != 'Z') {
      return {};
    }
    uint32_t Nt, Stamp, Size;
    memcpy(&Nt, Image + 60, 4);
    if (Nt < 64 || Nt > 4096 - 24 - 60 || memcmp(Image + Nt, "PE\0\0", 4) != 0) {
      return {};
    }
    memcpy(&Stamp, Image + Nt + 8, 4);
    memcpy(&Size, Image + Nt + 24 + 56, 4);
    const auto Slash = Filename.find_last_of("\\/");
    fextl::string Base = Slash == fextl::string::npos ? Filename : Filename.substr(Slash + 1);
    if (Base.empty()) {
      return {};
    }
    for (auto& C : Base) {
      C = static_cast<char>(tolower(static_cast<unsigned char>(C)));
    }
    return fextl::fmt::format("{}-{:08x}-{:08x}.ssmap", Base, Stamp, Size);
  }

  void RecordMap(uint64_t Id, const fextl::string& Name, uint32_t Rva) {
    auto It = Maps->find(Id);
    if (It == Maps->end()) {
      FILE* F = Name.empty() ? nullptr : fopen((MapsFolder + Name).c_str(), "ab");
      if (F) {
        fseek(F, 0, SEEK_END);
        const long At = ftell(F);
        static const uint8_t Header[8] = {'S', 'S', 'M', 'P', 1, 0, 0, 0};
        if (At >= MaxMapBytes || (At == 0 && fwrite(Header, sizeof(Header), 1, F) != 1)) {
          fclose(F);
          F = nullptr;
        }
      }
      It = Maps->emplace(Id, F).first;
    }
    if (It->second) {
      if (fwrite(&Rva, sizeof(Rva), 1, It->second) == 1 && fflush(It->second) == 0) {
        MapEntries.fetch_add(1, std::memory_order_relaxed);
      } else {
        fclose(It->second);
        It->second = nullptr;
      }
    }
  }

  uint64_t Hash(const void* Data, size_t Size, uint64_t Seed = 0) {
    return XXH3_64bits_withSeed(Data, Size, Seed);
  }

  void Mix(XXH3_state_t* S, const void* Data, size_t Size) {
    XXH3_64bits_update(S, Data, Size);
  }

  void MixEnv(XXH3_state_t* S, const char* Name) {
    const char* Value = getenv(Name);
    Mix(S, Name, strlen(Name));
    if (Value) {
      Mix(S, "=", 1);
      Mix(S, Value, strlen(Value));
    }
    Mix(S, ";", 1);
  }

  void MakeDir(const fextl::string& Path) {
#ifdef _WIN32
    _mkdir(Path.c_str());
#else
    mkdir(Path.c_str(), 0755);
#endif
  }

  uint64_t GuestHash(const fextl::vector<std::pair<uint64_t, uint64_t>>& Ranges, uint64_t GuestBase) {
    XXH3_state_t S;
    XXH3_64bits_reset(&S);
    for (auto& [Start, Size] : Ranges) {
      Mix(&S, &Start, sizeof(Start));
      Mix(&S, reinterpret_cast<const void*>(GuestBase + Start), Size);
    }
    return XXH3_64bits_digest(&S);
  }

  // Roadmap C4a: the same over image-relative ranges (Start - ImageBase), so a native record still matches when the image loads at
  // another address with the same bytes. A rebase that changed bytes (absolute addresses the loader fixed up) changes the hash.
  uint64_t GuestHashRel(const fextl::vector<std::pair<uint64_t, uint64_t>>& RelRanges, uint64_t GuestBase, uint64_t ImageBase) {
    XXH3_state_t S;
    XXH3_64bits_reset(&S);
    for (auto& [Start, Size] : RelRanges) {
      Mix(&S, &Start, sizeof(Start));
      Mix(&S, reinterpret_cast<const void*>(GuestBase + ImageBase + Start), Size);
    }
    return XXH3_64bits_digest(&S);
  }

  // The file a block belongs to, at the address it has in this run. Code outside an image is never kept.
  bool BlockKey(FEXCore::Context::ContextImpl* CTX, FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst,
                bool MonoBackpatcher, uint64_t& Key, uint64_t& ImageBegin, uint64_t& ImageEnd, uint64_t* FileStartVA = nullptr,
                uint64_t* NativeKey = nullptr) {
    if (!CTX->SyscallHandler) {
      return false;
    }
    auto Region = CTX->SyscallHandler->LookupExecutableFileSection(Thread, GuestRIP);
    if (!Region || Region->FileStartVA == 0 || Region->FileInfo.FileId == 0) {
      return false;
    }
    ImageBegin = Region->BeginVA;
    ImageEnd = Region->EndVA;
    if (FileStartVA) {
      *FileStartVA = Region->FileStartVA;
    }
    struct {
      uint64_t Bucket;
      uint64_t FileId;
      uint64_t FileStartVA;
      uint64_t GuestRIP;
      uint64_t MaxInst;
      uint64_t Flags;
    } K = {Bucket, Region->FileInfo.FileId, Region->FileStartVA, GuestRIP, MaxInst, (MonoBackpatcher ? 1u : 0u) | (CTX->AreMonoHacksActive() ? 2u : 0u)};
    Key = Hash(&K, sizeof(K));
    if (NativeKey) {
      // Roadmap C4a: native records are keyed by the block's offset in its image, not its address in this run.
      struct {
        uint64_t Bucket;
        uint64_t FileId;
        uint64_t Offset;
        uint64_t MaxInst;
        uint64_t Flags;
        uint64_t Tag;
      } N = {Bucket, Region->FileInfo.FileId, GuestRIP - Region->FileStartVA, MaxInst, K.Flags, 0x53534E32 /* "SSN2" */};
      *NativeKey = Hash(&N, sizeof(N));
    }
    return true;
  }

  bool HotPage(FEXCore::Context::ContextImpl* CTX, const fextl::set<uint64_t>& Pages) {
    if (!(CTX->Config.SMCChecks == FEXCore::Config::CONFIG_SMC_MTRACK) || !CTX->SyscallHandler) {
      return false;
    }
    for (auto Page : Pages) {
      if (CTX->SyscallHandler->IsHotSMCCodePage(Page)) {
        return true;
      }
    }
    return false;
  }

  // Indexes the records from Offset up to End; returns where the good ones stop.
  uint64_t ScanFrom(uint64_t Offset, uint64_t End, bool Count) {
    fseek(File, static_cast<long>(Offset), SEEK_SET);
    fextl::vector<uint8_t> Payload;
    while (Offset + sizeof(RecordHeader) <= End) {
      RecordHeader H;
      if (fread(&H, sizeof(H), 1, File) != 1 || (H.Magic != Magic && H.Magic != NativeMagic) || H.PayloadSize == 0 ||
          H.PayloadSize > MaxRecordBytes || Offset + sizeof(H) + H.PayloadSize > End) {
        if (Count) {
          SILVERSPOT_IR_CORRUPT(H.Magic != Magic && H.Magic != NativeMagic ? SILVERSPOT_BAD_VERSION : SILVERSPOT_BAD_TRUNCATED);
        }
        break;
      }
      Payload.resize(H.PayloadSize);
      if (fread(Payload.data(), H.PayloadSize, 1, File) != 1 || Hash(Payload.data(), Payload.size()) != H.Checksum) {
        if (Count) {
          SILVERSPOT_IR_CORRUPT(SILVERSPOT_BAD_CHECKSUM);
        }
        break;
      }
      (*(H.Magic == NativeMagic ? NativeIndex : Index))[H.Key] = Entry {Offset + sizeof(H), H.PayloadSize};
      Offset += sizeof(H) + H.PayloadSize;
    }
    return Offset;
  }

  void Scan() {
    fseek(File, 0, SEEK_END);
    const long End = ftell(File);
    // Anything after the last good record (a torn write) is left behind: new records go after it and are found by the next scan
    // only if that scan reaches them, so cut it off.
    FileBytes = ScanFrom(0, End > 0 ? static_cast<uint64_t>(End) : 0, true);
    TornEnd = End > 0 ? static_cast<uint64_t>(End) : 0;
    fseek(File, static_cast<long>(FileBytes), SEEK_SET);
  }

  // Silverspot (2026-12-10): the game's other processes append to the same file. Before this one appends, it indexes what they
  // wrote since (and so can use it), and writes after it rather than over it. False while another process is in the middle of a
  // record: this block is not kept this time. A tail nobody finishes (the file's end has not moved since) is written over. Under Lock.
  bool CatchUp() {
    fseek(File, 0, SEEK_END);
    const long EndL = ftell(File);
    const uint64_t End = EndL > 0 ? static_cast<uint64_t>(EndL) : 0;
    if (End <= FileBytes) {
      return true;
    }
    FileBytes = ScanFrom(FileBytes, End, false);
    if (FileBytes == End || End == TornEnd) {
      return true;
    }
    TornEnd = End;
    return false;
  }

  // Roadmap C3: what the native tier needs of a block whose IR is cacheable, for when the backend has compiled it. Under Lock.
  void SetPending(const void* Thread, uint64_t GuestRIP, uint64_t MaxInst, uint64_t Key, uint64_t GuestBase, uint64_t TotalInstructions,
                  uint64_t TotalInstructionsLength, uint64_t StartAddr, uint64_t Length, uint64_t MemBase,
                  const fextl::vector<std::pair<uint64_t, uint64_t>>& Ranges, const fextl::set<uint64_t>& EntryPoints,
                  const fextl::set<uint64_t>& CodePages) {
    // Roadmap C4a: everything a native record holds about the guest is relative to the image's start (GuestBase, page aligned), so
    // the record is placed wherever the image loads next time.
    if (!NativeMode || GuestBase == 0 || (GuestBase & 0xfff) || StartAddr < GuestBase) {
      return;
    }
    for (auto& [Start, Size] : Ranges) {
      if (Start < GuestBase) {
        return;
      }
    }
    auto& Pd = (*PendingNative)[Thread];
    Pd.GuestRIP = GuestRIP;
    Pd.MaxInst = MaxInst;
    Pd.Key = Key;
    Pd.GuestBase = GuestBase;
    Pd.P = {};
    Pd.P.TotalInstructions = TotalInstructions;
    Pd.P.TotalInstructionsLength = TotalInstructionsLength;
    Pd.P.StartAddr = StartAddr - GuestBase;
    Pd.P.Length = Length;
    Pd.Ranges.clear();
    for (auto& [Start, Size] : Ranges) {
      Pd.Ranges.emplace_back(Start - GuestBase, Size);
    }
    Pd.P.GuestHash = GuestHashRel(Pd.Ranges, MemBase, GuestBase);
    Pd.EntryPoints.clear();
    for (auto V : EntryPoints) {
      Pd.EntryPoints.insert(V - GuestBase);
    }
    Pd.CodePages.clear();
    for (auto V : CodePages) {
      Pd.CodePages.insert(V - (GuestBase >> 12));
    }
  }

  // A record's payload, read again and checked, in the thread's buffer; nullptr when it does not check out. Under Lock.
  uint8_t* ReadRecord(const void* Thread, uint32_t Want, uint64_t Key, const Entry& E) {
    auto& Buffer = (*Buffers)[Thread];
    Buffer.resize((E.Size + 15) / 8 + 2);
    uint8_t* Bytes = reinterpret_cast<uint8_t*>((reinterpret_cast<uintptr_t>(Buffer.data()) + 15) & ~uintptr_t {15});
    RecordHeader H;
    const long At = static_cast<long>(E.Offset - sizeof(H));
    const bool Good = fseek(File, At, SEEK_SET) == 0 && fread(&H, sizeof(H), 1, File) == 1 && H.Magic == Want && H.Key == Key &&
                      H.PayloadSize == E.Size && fread(Bytes, E.Size, 1, File) == 1 && Hash(Bytes, E.Size) == H.Checksum;
    fseek(File, static_cast<long>(FileBytes), SEEK_SET);
    return Good ? Bytes : nullptr;
  }

  // The bytes a relocation of this type rewrites (JIT/Relocations.h: 0 named symbol literal, 1 named thunk move, 2 guest RIP literal,
  // 3 guest RIP move); 0 for a type a native record never holds.
  uint64_t RelocationWrites(uint32_t Type) {
    switch (Type) {
    case 0:
    case 2: return 8;
    case 3: return 16;
    default: return 0;
    }
  }

  // ---- SILVERSPOT_FEX_NATIVECACHE=auto: the count of blocks that came out the same, kept beside the cache file.
  constexpr char TrustTag[] = "silverspot-nativetrust-v1";

  uint64_t ReadTrust() {
    uint64_t N = 0;
    if (FILE* F = fopen(TrustPath.c_str(), "rb")) {
      char Line[96] {};
      if (fgets(Line, sizeof(Line), F) && strncmp(Line, TrustTag, sizeof(TrustTag) - 1) == 0) {
        N = strtoull(Line + sizeof(TrustTag) - 1, nullptr, 10);
      }
      fclose(F);
    }
    return N;
  }

  bool Distrusted() {
    if (FILE* F = fopen(DistrustPath.c_str(), "rb")) {
      fclose(F);
      return true;
    }
    return false;
  }

  // A compare's result, under Lock. SameNow: this process's compares that came out the same so far.
  void AutoNote(bool Same, uint64_t SameNow) {
    if (!NativeAuto) {
      return;
    }
    if (!Same) {
      if (FILE* F = fopen(DistrustPath.c_str(), "wb")) {
        fputs("silverspot-nativetrust-v1 different\n", F);
        fclose(F);
      }
      NativeMode = 0;
      LogMan::Msg::EFmt("[nativecache] auto: a block came out different from the copy kept earlier: kept ARM64 code is not used for this "
                        "file again");
      return;
    }
    const uint64_t Total = NativeTrustBase + SameNow;
    if (Total == NativeTrustNeed || SameNow < 16 || (SameNow & 15) == 0) { // a short-lived process counts too
      const uint64_t Now = std::max(Total, ReadTrust()); // another process of the game may be ahead
      if (FILE* F = fopen(TrustPath.c_str(), "wb")) {
        fprintf(F, "%s %llu\n", TrustTag, static_cast<unsigned long long>(Now));
        fclose(F);
      }
    }
    if (NativeMode == 2 && Total >= NativeTrustNeed) {
      NativeMode = 1;
      LogMan::Msg::IFmt("[nativecache] auto: {} blocks came out the same as the copies kept earlier: kept ARM64 code is used from here on", Total);
    }
  }
} // namespace

bool Enabled() {
  return On;
}

void Init(FEXCore::Context::ContextImpl* CTX) {
  std::lock_guard Guard(Lock);
  if (Initialized) {
    return;
  }
  Initialized = true;
  const char* Folder = getenv("SILVERSPOT_FEX_IRCACHE");
  static const char* const IRCapture = "MADEIRA_IRCAP_RVA"; // BCD's IR capture (a diagnostic): nothing is kept while it runs
  if (!Folder || !*Folder || getenv(IRCapture) || CTX->Config.GDBSymbols() || CTX->Config.SingleStepConfig()) {
    return;
  }

  // Everything that changes how x86 code is translated picks its own file.
  XXH3_state_t S;
  XXH3_64bits_reset(&S);
  bool KeyedBySource = false;
  // The module's build: its compile time, or -- with SILVERSPOT_FEX_IRCACHE_SOURCE=1 and an id from tools/silverspot-fex-source-id.py --
  // a hash of the sources, the compiler and the build script, so an app update that rebuilt the same FEX keeps the file.
  static const char Build[] = "silverspot-ircache-v1 " __DATE__ " " __TIME__;
#ifdef SILVERSPOT_FEX_SOURCE_ID
  static const char Source[] = "silverspot-ircache-v1 src " SILVERSPOT_FEX_SOURCE_ID;
  const char* const BySource = getenv("SILVERSPOT_FEX_IRCACHE_SOURCE");
  if (BySource && BySource[0] == '1' && !BySource[1]) {
    Mix(&S, Source, sizeof(Source));
    KeyedBySource = true;
  } else {
    Mix(&S, Build, sizeof(Build));
  }
#else
  Mix(&S, Build, sizeof(Build));
#endif
  const uintptr_t Self = reinterpret_cast<uintptr_t>(&Init); // this FEX module's own address: a module moved elsewhere starts over
  Mix(&S, &Self, sizeof(Self));
  const uint64_t Opts[] = {
    CTX->Config.Is64BitMode(),
    CTX->Config.Multiblock(),
    CTX->Config.TSOEnabled(),
    CTX->Config.VectorTSOEnabled(),
    CTX->Config.MemcpySetTSOEnabled(),
    static_cast<uint64_t>(CTX->Config.SMCChecks()),
    static_cast<uint64_t>(CTX->Config.MaxInstPerBlock()),
    CTX->Config.x87ReducedPrecision(),
    CTX->Config.StrictInProcessSplitLocks(),
    CTX->Config.MonoHacks(),
    static_cast<uint64_t>(CTX->GetGuestBase()),
  };
  Mix(&S, Opts, sizeof(Opts));
  const auto& HF = CTX->HostFeatures;
  const uint8_t Features[] = {
    HF.SupportsAES,    HF.SupportsCRC,   HF.SupportsAtomics, HF.SupportsRCPC,   HF.SupportsTSOImm9, HF.SupportsRAND,
    HF.SupportsAVX,    HF.SupportsSVE128, HF.SupportsSVE256, HF.SupportsSHA,    HF.SupportsPMULL_128Bit, HF.SupportsCSSC,
    HF.SupportsFCMA,   HF.SupportsFlagM, HF.SupportsFlagM2,  HF.SupportsRPRES,  HF.SupportsAFP,     HF.SupportsFloatExceptions,
    HF.SupportsFRINTTS, HF.SupportsMOPS, HF.SupportsWFXT,    HF.SupportsECV,    HF.SupportsCPUIndexInTPIDRRO,
    static_cast<uint8_t>(HF.HostType),
  };
  Mix(&S, Features, sizeof(Features));
  static const char* const Env[] = {
    "FEX_SMCCHECKS", "FEX_HOSTFEATURES", "FEX_GUEST32BASE", "FEX_MULTIBLOCK", "FEX_TSOENABLED", "FEX_VECTORTSOENABLED",
    "FEX_MEMCPYSETTSOENABLED", "FEX_HALFBARRIERTSOENABLED", "FEX_X87REDUCEDPRECISION", "FEX_MAXINST", "FEX_PARANOIDTSO",
    "FEX_MONOHACKS", "FEX_STRICTINPROCESSSPLITLOCKS", "STEAM_FEX_MULTIBLOCK", "STEAM_FEX_TSOENABLED", "MADEIRA_FEX_AVX",
    "MADEIRA_FEX_BRANCH_HISTORY", "MADEIRA_FEX_CALLRET_ELIDE", "MADEIRA_FEX_CALLRET_LEAN", "MADEIRA_FEX_CPUID_CLASSIC",
    "MADEIRA_FEX_EC_BITMAP_CACHE", "MADEIRA_FEX_EC_EXIT_LEAN", "MADEIRA_FEX_EC_EXIT_POOL", "MADEIRA_FEX_EC_RET",
    "MADEIRA_FEX_EC_RET_DIRECT", "MADEIRA_FEX_KEEP_DEAD_LOADS", "MADEIRA_FEX_SMC_FASTPATH", "MADEIRA_FEX_SPLIT_LOCK",
    "MADEIRA_FEX_X87_EXACT_INT64", "MADEIRA_LAUNCHER_FULL_SMC", "MADEIRA_MONO_BP_UNLOCKED_MISS", "MADEIRA_NO_DFE",
    "MADEIRA_SMC_HOT_PAGE", "MADEIRA_STRICT_SPLITLOCK", "MADEIRA_IR_TOPO", "MADEIRA_IR_TOPO_MIN", "MADEIRA_FEX_SECTION_SKIP",
  };
  for (auto* Name : Env) {
    MixEnv(&S, Name);
  }
  Bucket = XXH3_64bits_digest(&S);

  fextl::string Path = Folder;
  if (!Path.empty() && Path.back() != '\\' && Path.back() != '/') {
    Path += '\\';
  }
  MakeDir(Path);
  // Roadmap C4c part 1: recorded code maps, 64-bit games only (silverspot-aot.exe is 64-bit), never in silverspot-aot.exe itself.
  if (const char* M = getenv("SILVERSPOT_FEX_CODEMAP"); M && M[0] == '1' && !M[1] && CTX->Config.Is64BitMode() && !getenv("SILVERSPOT_AOT_AS")) {
    MapsFolder = Path + "maps\\";
    MakeDir(MapsFolder);
    Maps = new fextl::unordered_map<uint64_t, FILE*>();
    MapsOn = true;
  }
  Path += CTX->Config.Is64BitMode() ? "x64-" : "x86-";
  Path += fextl::fmt::format("{:016x}.ssir", Bucket);
  File = fopen(Path.c_str(), "r+b");
  if (!File) {
    File = fopen(Path.c_str(), "w+b");
  }
  if (!File) {
    LogMan::Msg::EFmt("[ircache] silverspot: cannot open {}: off", Path);
    return;
  }
  Index = new fextl::unordered_map<uint64_t, Entry>();
  Buffers = new fextl::unordered_map<const void*, fextl::vector<uint64_t>>();
  NativeIndex = new fextl::unordered_map<uint64_t, Entry>();
  PendingNative = new fextl::unordered_map<const void*, Pending>();
  Scan();
  On = true;
  if (NativePadding()) {
    const char* Mode = getenv("SILVERSPOT_FEX_NATIVECACHE");
    NativeMode = strcmp(Mode, "verify") == 0 ? 2 : 1;
    const char* State = NativeMode == 2 ? "verify" : "on";
    if (strcmp(Mode, "auto") == 0) {
      NativeAuto = true;
      // The check is each game's own (the app names it in SILVERSPOT_FEX_NATIVECACHE_GAME; games of one configuration share the
      // cache file): one game's blocks that differ do not turn kept code off for the others.
      fextl::string Stem = Path.substr(0, Path.size() - 5);
      if (const char* Game = getenv("SILVERSPOT_FEX_NATIVECACHE_GAME"); Game && *Game) {
        Stem += '-';
        for (size_t i = 0; Game[i] && i < 32; ++i) {
          const char C = Game[i];
          Stem += (C >= '0' && C <= '9') || (C >= 'a' && C <= 'z') || (C >= 'A' && C <= 'Z') ? C : '_';
        }
      }
      TrustPath = Stem + ".ssnt";
      DistrustPath = Stem + ".ssnd";
      if (const char* Need = getenv("SILVERSPOT_FEX_NATIVECACHE_TRUST"); Need && *Need >= '1' && *Need <= '9') {
        NativeTrustNeed = strtoull(Need, nullptr, 10);
      }
      NativeTrustBase = ReadTrust();
      const bool Off = Distrusted();
      NativeMode = Off ? 0 : NativeTrustBase >= NativeTrustNeed ? 1 : 2;
      State = Off ? "auto, off (a block came out different on this device)" : NativeMode == 1 ? "auto, on (checked on this device)" : "auto, checking";
    }
    LogMan::Msg::IFmt("[nativecache] silverspot-nativecache-v1 {}: {} blocks of ARM64 code kept from earlier runs", State, NativeIndex->size());
  }
  LogMan::Msg::IFmt("[ircache] silverspot-ircache-v1 on: {} blocks kept from earlier runs, {} KB, bucket {:016x} ({})", Index->size(),
                    FileBytes / 1024, Bucket, KeyedBySource ? "by source: kept across app updates" : "by build");
  if (MapsOn) {
    LogMan::Msg::IFmt("[ircache] code maps on: {}", MapsFolder);
  }
}

bool Lookup(FEXCore::Context::ContextImpl* CTX, FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst,
            bool MonoBackpatcher, Hit& Out) {
  if (!On) {
    return false;
  }
  uint64_t Key, ImageBegin, ImageEnd, GuestBase = 0;
  uint64_t NKey = 0;
  if (!BlockKey(CTX, Thread, GuestRIP, MaxInst, MonoBackpatcher, Key, ImageBegin, ImageEnd, &GuestBase, &NKey)) {
    return false;
  }

  std::lock_guard Guard(Lock);
  auto It = Index->find(Key);
  if (It == Index->end()) {
    Misses.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  auto& Buffer = (*Buffers)[Thread];
  const uint32_t Size = It->second.Size;
  Buffer.resize((Size + 15) / 8 + 2);
  uint8_t* Bytes = reinterpret_cast<uint8_t*>((reinterpret_cast<uintptr_t>(Buffer.data()) + 15) & ~uintptr_t {15});
  RecordHeader H;
  const long At = static_cast<long>(It->second.Offset - sizeof(H));
  if (fseek(File, At, SEEK_SET) != 0 || fread(&H, sizeof(H), 1, File) != 1 || H.Magic != Magic || H.Key != Key || H.PayloadSize != Size ||
      fread(Bytes, Size, 1, File) != 1 || Hash(Bytes, Size) != H.Checksum) {
    SILVERSPOT_IR_CORRUPT(SILVERSPOT_BAD_CHECKSUM);
    Index->erase(It);
    fseek(File, static_cast<long>(FileBytes), SEEK_SET);
    return false;
  }
  fseek(File, static_cast<long>(FileBytes), SEEK_SET);

  PayloadHeader P;
  memcpy(&P, Bytes, sizeof(P));
  const uint8_t* Cursor = Bytes + sizeof(P);
  fextl::vector<std::pair<uint64_t, uint64_t>> Ranges(P.RangeCount);
  memcpy(Ranges.data(), Cursor, P.RangeCount * sizeof(Ranges[0]));
  Cursor += P.RangeCount * sizeof(Ranges[0]);
  for (auto& [Start, Length] : Ranges) {
    if (Start < ImageBegin || Start + Length > ImageEnd) {
      return false; // the image is not where it was: translate again
    }
  }
  Out.EntryPoints.clear();
  Out.CodePages.clear();
  for (uint32_t i = 0; i < P.EntryCount; ++i, Cursor += 8) {
    uint64_t V;
    memcpy(&V, Cursor, 8);
    Out.EntryPoints.insert(V);
  }
  for (uint32_t i = 0; i < P.PageCount; ++i, Cursor += 8) {
    uint64_t V;
    memcpy(&V, Cursor, 8);
    Out.CodePages.insert(V);
  }
  if (HotPage(CTX, Out.CodePages) || GuestHash(Ranges, CTX->GetGuestBase()) != P.GuestHash) {
    Refused.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  // The IR: 16-byte aligned data, then the list.
  const uint64_t Skip = (16 - (reinterpret_cast<uintptr_t>(Cursor) & 15)) & 15;
  Cursor += Skip;
  Out.Data = const_cast<uint8_t*>(Cursor);
  Out.DataSize = P.DataSize;
  Cursor += (P.DataSize + 15) & ~uint64_t {15};
  Out.List = const_cast<uint8_t*>(Cursor);
  Out.ListSize = P.ListSize;
  Out.TotalInstructions = P.TotalInstructions;
  Out.TotalInstructionsLength = P.TotalInstructionsLength;
  Out.StartAddr = P.StartAddr;
  Out.Length = P.Length;
  SetPending(Thread, GuestRIP, MaxInst, NKey, GuestBase, P.TotalInstructions, P.TotalInstructionsLength, P.StartAddr, P.Length,
             CTX->GetGuestBase(), Ranges, Out.EntryPoints, Out.CodePages);
  const uint64_t N = Hits.fetch_add(1, std::memory_order_relaxed) + 1;
  if (N == 1 || N == 1000 || N == 10000 || N == 100000) {
    LogMan::Msg::IFmt("[ircache] {} blocks from earlier runs reused ({} new, {} changed since)", N, Misses.load(), Refused.load());
  }
  return true;
}

void Store(FEXCore::Context::ContextImpl* CTX, FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst,
           bool MonoBackpatcher, const void* Data, uint64_t DataSize, const void* List, uint64_t ListSize, uint64_t TotalInstructions,
           uint64_t TotalInstructionsLength, uint64_t StartAddr, uint64_t Length, const fextl::vector<std::pair<uint64_t, uint64_t>>& Blocks,
           const fextl::set<uint64_t>& EntryPoints, const fextl::set<uint64_t>& CodePages) {
  if (!On || Blocks.empty() || DataSize == 0 || ListSize == 0) {
    return;
  }
  uint64_t Key, ImageBegin, ImageEnd, GuestBase = 0;
  uint64_t NKey = 0;
  if (!BlockKey(CTX, Thread, GuestRIP, MaxInst, MonoBackpatcher, Key, ImageBegin, ImageEnd, &GuestBase, &NKey)) {
    return;
  }
  for (auto& [Start, Size] : Blocks) {
    if (Start < ImageBegin || Start + Size > ImageEnd) {
      return; // a block that runs out of the image (or into another) is not kept
    }
  }
  if (HotPage(CTX, CodePages)) {
    return;
  }

  PayloadHeader P {};
  P.TotalInstructions = TotalInstructions;
  P.TotalInstructionsLength = TotalInstructionsLength;
  P.StartAddr = StartAddr;
  P.Length = Length;
  P.GuestHash = GuestHash(Blocks, CTX->GetGuestBase());
  P.DataSize = DataSize;
  P.ListSize = ListSize;
  P.RangeCount = static_cast<uint32_t>(Blocks.size());
  P.EntryCount = static_cast<uint32_t>(EntryPoints.size());
  P.PageCount = static_cast<uint32_t>(CodePages.size());

  fextl::vector<uint8_t> Payload;
  const uint64_t Fixed = sizeof(P) + Blocks.size() * 16 + (EntryPoints.size() + CodePages.size()) * 8;
  const uint64_t Total = Fixed + 15 + ((DataSize + 15) & ~uint64_t {15}) + ListSize;
  if (Total > MaxRecordBytes) {
    return;
  }
  Payload.reserve(Total);
  auto Put = [&](const void* V, size_t N) {
    Payload.insert(Payload.end(), reinterpret_cast<const uint8_t*>(V), reinterpret_cast<const uint8_t*>(V) + N);
  };
  Put(&P, sizeof(P));
  Put(Blocks.data(), Blocks.size() * 16);
  for (auto V : EntryPoints) {
    Put(&V, 8);
  }
  for (auto V : CodePages) {
    Put(&V, 8);
  }

  // Roadmap C4c part 1: the block's image and offset, for its recorded code map.
  uint64_t MapId = 0;
  uint32_t MapRva = 0;
  fextl::string MapFile;
  if (MapsOn) {
    if (auto Region = CTX->SyscallHandler->LookupExecutableFileSection(Thread, GuestRIP); Region && GuestRIP - Region->FileStartVA < (1ull << 32)) {
      MapId = Region->FileInfo.FileId;
      MapRva = static_cast<uint32_t>(GuestRIP - Region->FileStartVA);
      MapFile = MapName(CTX->GetGuestBase(), Region->FileStartVA, Region->FileInfo.Filename);
    }
  }

  std::lock_guard Guard(Lock);
  SetPending(Thread, GuestRIP, MaxInst, NKey, GuestBase, TotalInstructions, TotalInstructionsLength, StartAddr, Length, CTX->GetGuestBase(),
             Blocks, EntryPoints, CodePages);
  const bool CanAppend = CatchUp();
  if (auto Old = Index->find(Key); Old != Index->end()) {
    // Kept under this key already. The same guest code: nothing to do. Other guest code (an image unpacked in memory after it was
    // translated ahead of time from its file): the new block takes the key, since the old record would be refused at every start.
    const uint8_t* Kept = ReadRecord(Thread, Magic, Key, Old->second);
    PayloadHeader KP {};
    if (Kept && Old->second.Size >= sizeof(KP)) {
      memcpy(&KP, Kept, sizeof(KP));
    }
    if (Kept && KP.GuestHash == P.GuestHash) {
      return;
    }
  }
  if (!CanAppend || FileBytes + sizeof(RecordHeader) + Total > MaxFileBytes) {
    return;
  }
  // The payload starts right after the record header, which is 8-byte aligned in the file and read into a 16-byte aligned buffer:
  // pad so the IR data lands on 16 bytes there too.
  const uint64_t Skip = (16 - ((Payload.size()) & 15)) & 15;
  Payload.insert(Payload.end(), Skip, 0);
  Put(Data, DataSize);
  Payload.insert(Payload.end(), ((DataSize + 15) & ~uint64_t {15}) - DataSize, 0);
  Put(List, ListSize);

  RecordHeader H {Magic, static_cast<uint32_t>(Payload.size()), Key, Hash(Payload.data(), Payload.size())};
  fseek(File, static_cast<long>(FileBytes), SEEK_SET);
  if (fwrite(&H, sizeof(H), 1, File) != 1 || fwrite(Payload.data(), Payload.size(), 1, File) != 1) {
    On = false; // a full disk: stop, the entries written so far stay good
    return;
  }
  fflush(File);
  (*Index)[Key] = Entry {FileBytes + sizeof(H), static_cast<uint32_t>(Payload.size())};
  FileBytes += sizeof(H) + Payload.size();
  Stores.fetch_add(1, std::memory_order_relaxed);
  if (MapId) {
    RecordMap(MapId, MapFile, MapRva);
  }
}

// ---- Roadmap C3: the native tier.

bool NativePadding() {
  static const bool Set = [] {
    const char* V = getenv("SILVERSPOT_FEX_NATIVECACHE");
    return V && *V && strcmp(V, "0") != 0;
  }();
  return Set;
}

bool NativeEnabled() {
  return On && NativeMode == 1;
}

bool NativeLookup(FEXCore::Context::ContextImpl* CTX, FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst,
                  bool MonoBackpatcher, NativeHit& Out) {
  if (!On || NativeMode != 1) {
    return false;
  }
  uint64_t Key, ImageBegin, ImageEnd, GuestBase = 0;
  uint64_t IRKey;
  if (!BlockKey(CTX, Thread, GuestRIP, MaxInst, MonoBackpatcher, IRKey, ImageBegin, ImageEnd, &GuestBase, &Key) || GuestBase == 0 ||
      (GuestBase & 0xfff)) {
    return false;
  }
  std::lock_guard Guard(Lock);
  auto It = NativeIndex->find(Key);
  if (It == NativeIndex->end()) {
    return false;
  }
  if (NativeAuto && (NativeSpot.fetch_add(1, std::memory_order_relaxed) & 31) == 31) {
    return false; // auto: one kept block in 32 is translated again and compared (NativeStore)
  }
  const uint64_t Size = It->second.Size;
  const uint8_t* Bytes = ReadRecord(Thread, NativeMagic, Key, It->second);
  if (!Bytes) {
    SILVERSPOT_NATIVE_CORRUPT(SILVERSPOT_BAD_CHECKSUM);
    NativeIndex->erase(It);
    return false;
  }
  NativePayload P;
  memcpy(&P, Bytes, sizeof(P));
  const uint64_t Need = sizeof(P) + P.RangeCount * 16ull + (static_cast<uint64_t>(P.EntryCount) + P.PageCount) * 8ull + P.HostEntryCount * 16ull +
                        P.RelocationBytes + P.CodeSize;
  if (Need != Size || P.CodeSize == 0 || P.HostEntryCount == 0 || P.RelocationBytes % RelocationSize != 0 || P.CodeBeginOffset > P.CodeSize ||
      P.CodeOnlySize > P.CodeSize) {
    SILVERSPOT_NATIVE_CORRUPT(SILVERSPOT_BAD_TRUNCATED);
    NativeIndex->erase(It);
    return false;
  }
  const uint8_t* Cursor = Bytes + sizeof(P);
  fextl::vector<std::pair<uint64_t, uint64_t>> Ranges(P.RangeCount);
  memcpy(Ranges.data(), Cursor, P.RangeCount * sizeof(Ranges[0]));
  Cursor += P.RangeCount * sizeof(Ranges[0]);
  // Roadmap C4a: the record is image-relative; this run's image start (GuestBase) places it.
  for (auto& [Start, Length] : Ranges) {
    if (Start + GuestBase < ImageBegin || Start + GuestBase + Length > ImageEnd) {
      return false; // not inside this image section
    }
  }
  Out = {};
  for (uint32_t i = 0; i < P.EntryCount; ++i, Cursor += 8) {
    uint64_t V;
    memcpy(&V, Cursor, 8);
    Out.EntryPoints.insert(V + GuestBase);
  }
  for (uint32_t i = 0; i < P.PageCount; ++i, Cursor += 8) {
    uint64_t V;
    memcpy(&V, Cursor, 8);
    Out.CodePages.insert(V + (GuestBase >> 12));
  }
  if (HotPage(CTX, Out.CodePages) || GuestHashRel(Ranges, CTX->GetGuestBase(), GuestBase) != P.GuestHash) {
    NativeRefused.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  Out.Block.EntryPoints.resize(P.HostEntryCount);
  memcpy(Out.Block.EntryPoints.data(), Cursor, P.HostEntryCount * 16ull);
  Cursor += P.HostEntryCount * 16ull;
  bool HasEntry = false;
  for (auto& [RelRIP, Offset] : Out.Block.EntryPoints) {
    HasEntry = HasEntry || RelRIP + GuestBase == GuestRIP;
    if (Offset >= P.CodeSize) {
      HasEntry = false;
      break;
    }
  }
  Out.Block.Relocations.assign(Cursor, Cursor + P.RelocationBytes);
  Cursor += P.RelocationBytes;
  // Every relocation is of a kind this tier keeps and rewrites bytes inside the code.
  for (uint64_t At = 0; HasEntry && At < P.RelocationBytes; At += RelocationSize) {
    uint64_t Offset;
    uint32_t Type;
    memcpy(&Offset, Out.Block.Relocations.data() + At, 8);
    memcpy(&Type, Out.Block.Relocations.data() + At + 8, 4);
    const uint64_t Writes = RelocationWrites(Type);
    HasEntry = Writes != 0 && Offset + Writes <= P.CodeSize;
  }
  if (!HasEntry) {
    SILVERSPOT_NATIVE_CORRUPT(SILVERSPOT_BAD_KEY);
    NativeIndex->erase(It);
    return false;
  }
  Out.Block.Code.assign(Cursor, Cursor + P.CodeSize);
  Out.Block.CodeBeginOffset = P.CodeBeginOffset;
  Out.Block.CodeOnlySize = P.CodeOnlySize;
  Out.GuestBase = GuestBase;
  Out.TotalInstructions = P.TotalInstructions;
  Out.StartAddr = P.StartAddr + GuestBase;
  Out.Length = P.Length;
  SILVERSPOT_NATIVE_HIT();
  const uint64_t N = NativeHits.fetch_add(1, std::memory_order_relaxed) + 1;
  if (N == 1 || N == 1000 || N == 10000 || N == 100000) {
    LogMan::Msg::IFmt("[nativecache] {} blocks placed from earlier runs as ARM64 code ({} changed since)", N, NativeRefused.load());
  }
  return true;
}

uint64_t NativeKeepBase(FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst) {
  if (!On || !NativeMode) {
    return 0;
  }
  std::lock_guard Guard(Lock);
  auto It = PendingNative->find(Thread);
  if (It == PendingNative->end()) {
    return 0;
  }
  if (It->second.GuestRIP != GuestRIP || It->second.MaxInst != MaxInst) {
    PendingNative->erase(It); // left from a block that was never compiled
    return 0;
  }
  return It->second.GuestBase;
}

void NativeStore(FEXCore::Core::InternalThreadState* Thread, const NativeBlock& Block) {
  if (!On || !NativeMode) {
    return;
  }
  std::lock_guard Guard(Lock);
  auto It = PendingNative->find(Thread);
  if (It == PendingNative->end()) {
    return;
  }
  Pending Pd = std::move(It->second);
  PendingNative->erase(It);
  if (Block.Code.empty() || Block.EntryPoints.empty() || Block.Relocations.size() % RelocationSize != 0 ||
      Block.CodeBeginOffset > Block.Code.size() || Block.CodeOnlySize > Block.Code.size()) {
    return;
  }

  NativePayload P = Pd.P;
  P.CodeSize = Block.Code.size();
  P.RelocationBytes = Block.Relocations.size();
  P.CodeBeginOffset = Block.CodeBeginOffset;
  P.CodeOnlySize = Block.CodeOnlySize;
  P.RangeCount = static_cast<uint32_t>(Pd.Ranges.size());
  P.EntryCount = static_cast<uint32_t>(Pd.EntryPoints.size());
  P.PageCount = static_cast<uint32_t>(Pd.CodePages.size());
  P.HostEntryCount = static_cast<uint32_t>(Block.EntryPoints.size());
  const uint64_t Total = sizeof(P) + P.RangeCount * 16ull + (static_cast<uint64_t>(P.EntryCount) + P.PageCount) * 8ull +
                         P.HostEntryCount * 16ull + P.RelocationBytes + P.CodeSize;
  if (Total > MaxRecordBytes) {
    return;
  }
  fextl::vector<uint8_t> Payload;
  Payload.reserve(Total);
  auto Put = [&](const void* V, size_t N) {
    Payload.insert(Payload.end(), reinterpret_cast<const uint8_t*>(V), reinterpret_cast<const uint8_t*>(V) + N);
  };
  Put(&P, sizeof(P));
  Put(Pd.Ranges.data(), Pd.Ranges.size() * 16);
  for (auto V : Pd.EntryPoints) {
    Put(&V, 8);
  }
  for (auto V : Pd.CodePages) {
    Put(&V, 8);
  }
  Put(Block.EntryPoints.data(), Block.EntryPoints.size() * 16);
  Put(Block.Relocations.data(), Block.Relocations.size());
  Put(Block.Code.data(), Block.Code.size());

  const bool CanAppend = CatchUp();
  auto Existing = NativeIndex->find(Pd.Key);
  if (Existing != NativeIndex->end()) {
    const uint8_t* Kept = ReadRecord(Thread, NativeMagic, Pd.Key, Existing->second);
    NativePayload KP {};
    if (Kept && Existing->second.Size >= sizeof(KP)) {
      memcpy(&KP, Kept, sizeof(KP));
    }
    const bool SameGuest = Kept && KP.GuestHash == P.GuestHash;
    if (SameGuest && NativeMode != 2 && !NativeAuto) {
      return;
    }
    if (SameGuest) {
      // Verify (and auto): the block translated again against the copy an earlier run kept, byte for byte (both relocated for storage).
      const bool Same = Existing->second.Size == Payload.size() && memcmp(Kept, Payload.data(), Payload.size()) == 0;
      const uint64_t Same_ = Same ? NativeSame.fetch_add(1, std::memory_order_relaxed) + 1 : NativeSame.load(std::memory_order_relaxed);
      const uint64_t Different = Same ? NativeDifferent.load(std::memory_order_relaxed) : NativeDifferent.fetch_add(1, std::memory_order_relaxed) + 1;
      if (!Same && Different <= 20) {
        uint64_t At = 0;
        const uint64_t Shorter = std::min<uint64_t>(Existing->second.Size, Payload.size());
        while (At < Shorter && Kept[At] == Payload[At]) {
          ++At;
        }
        const uint64_t CodeAt = Total - P.CodeSize;
        LogMan::Msg::EFmt("[nativecache] verify: block {:#x} differs from the copy kept earlier ({}{:#x}; sizes {} and {})", Pd.GuestRIP,
                          At >= CodeAt ? "code+" : "header+", At >= CodeAt ? At - CodeAt : At, Existing->second.Size, Payload.size());
      }
      const uint64_t Seen = Same_ + Different;
      if (Seen == 1 || Seen == 1000 || Seen == 10000 || Seen == 100000) {
        LogMan::Msg::IFmt("[nativecache] verify: {} blocks the same as the copy kept earlier, {} different", Same_, Different);
      }
      AutoNote(Same, Same_);
      return;
    }
    // A record that no longer reads, or one of other guest code (an image unpacked in memory after it was translated ahead of time
    // from its file): the new block takes the key, since the old record would be refused at every start.
  }
  if (!CanAppend || FileBytes + sizeof(RecordHeader) + Payload.size() > MaxFileBytes) {
    return;
  }
  RecordHeader H {NativeMagic, static_cast<uint32_t>(Payload.size()), Pd.Key, Hash(Payload.data(), Payload.size())};
  fseek(File, static_cast<long>(FileBytes), SEEK_SET);
  if (fwrite(&H, sizeof(H), 1, File) != 1 || fwrite(Payload.data(), Payload.size(), 1, File) != 1) {
    On = false; // a full disk: stop, the entries written so far stay good
    return;
  }
  fflush(File);
  (*NativeIndex)[Pd.Key] = Entry {FileBytes + sizeof(H), static_cast<uint32_t>(Payload.size())};
  FileBytes += sizeof(H) + Payload.size();
  NativeStores.fetch_add(1, std::memory_order_relaxed);
}

} // namespace FEXCore::SilverspotIRCache
