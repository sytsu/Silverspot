// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): just enough of FEX for build/fex-ircache/SilverspotIRCache.cpp to compile and run on the host
// (tests/host/check-silverspot-native-cache.py lays these out under the include paths the file uses).
#pragma once
#include <cstdint>
#include <cstdio>
#include <set>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
#include <fmt/format.h>

namespace fextl {
using string = std::string;
template<class T>
using vector = std::vector<T>;
template<class T>
using set = std::set<T>;
template<class K, class V>
using unordered_map = std::unordered_map<K, V>;
namespace fmt {
  template<typename... A>
  std::string format(::fmt::format_string<A...> F, A&&... Args) {
    return ::fmt::format(F, std::forward<A>(Args)...);
  }
} // namespace fmt
} // namespace fextl

namespace LogMan::Msg {
template<typename... A>
void IFmt(::fmt::format_string<A...> F, A&&... Args) {
  printf("I %s\n", ::fmt::format(F, std::forward<A>(Args)...).c_str());
}
template<typename... A>
void EFmt(::fmt::format_string<A...> F, A&&... Args) {
  printf("E %s\n", ::fmt::format(F, std::forward<A>(Args)...).c_str());
}
} // namespace LogMan::Msg

namespace FEXCore::Config {
enum ConfigSMCChecks { CONFIG_SMC_NONE, CONFIG_SMC_MTRACK, CONFIG_SMC_FULL };
}
namespace FEXCore::Core {
struct InternalThreadState {
  int Id;
};
} // namespace FEXCore::Core

namespace FEXCore::Context {
struct StubOpt {
  uint64_t V;
  uint64_t operator()() const {
    return V;
  }
};
struct StubSMC {
  FEXCore::Config::ConfigSMCChecks V;
  FEXCore::Config::ConfigSMCChecks operator()() const {
    return V;
  }
  bool operator==(FEXCore::Config::ConfigSMCChecks O) const {
    return V == O;
  }
};
struct StubFileInfo {
  uint64_t FileId;
  fextl::string Filename;
};
struct StubSection {
  uint64_t FileStartVA, BeginVA, EndVA;
  StubFileInfo FileInfo;
};
struct StubSyscalls {
  StubSection S {};
  bool Hot = false;
  const StubSection* LookupExecutableFileSection(FEXCore::Core::InternalThreadState*, uint64_t RIP) {
    return RIP >= S.BeginVA && RIP < S.EndVA ? &S : nullptr;
  }
  bool IsHotSMCCodePage(uint64_t) {
    return Hot;
  }
};
struct StubConfig {
  StubOpt Is64BitMode {1}, Multiblock {1}, TSOEnabled {1}, VectorTSOEnabled {0}, MemcpySetTSOEnabled {0}, MaxInstPerBlock {0},
    x87ReducedPrecision {0}, StrictInProcessSplitLocks {0}, MonoHacks {0}, GDBSymbols {0}, SingleStepConfig {0};
  StubSMC SMCChecks {FEXCore::Config::CONFIG_SMC_MTRACK};
};
struct StubHostFeatures {
  bool SupportsAES {}, SupportsCRC {}, SupportsAtomics {}, SupportsRCPC {}, SupportsTSOImm9 {}, SupportsRAND {}, SupportsAVX {},
    SupportsSVE128 {}, SupportsSVE256 {}, SupportsSHA {}, SupportsPMULL_128Bit {}, SupportsCSSC {}, SupportsFCMA {}, SupportsFlagM {},
    SupportsFlagM2 {}, SupportsRPRES {}, SupportsAFP {}, SupportsFloatExceptions {}, SupportsFRINTTS {}, SupportsMOPS {}, SupportsWFXT {},
    SupportsECV {}, SupportsCPUIndexInTPIDRRO {};
  uint8_t HostType {};
};
class ContextImpl {
public:
  StubConfig Config;
  StubHostFeatures HostFeatures;
  StubSyscalls* SyscallHandler = nullptr;
  uint64_t GetGuestBase() const {
    return 0;
  }
  bool AreMonoHacksActive() const {
    return false;
  }
};
} // namespace FEXCore::Context
