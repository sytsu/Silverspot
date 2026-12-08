// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-08): recorded code maps for silverspot-aot.exe (roadmap C4c part 1). Header only, standard C++ only, so the host
// check builds it (tests/host/check-silverspot-code-maps.py).
//
// The translation cache (build/fex-ircache/SilverspotIRCache.cpp, SILVERSPOT_FEX_CODEMAP=1) writes each block a 64-bit game translated
// as its offset in its image: <cache folder>\maps\<base name>-<TimeDateStamp>-<SizeOfImage>.ssmap, an 8-byte header ("SSMP", version
// 1) then 4-byte little-endian offsets, appended as blocks are translated. The name ties the map to one build of the module: a game
// update that changes the file changes its name. silverspot-aot.exe compiles these offsets first, then the static map's.
#pragma once

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iterator>
#include <string>
#include <vector>

namespace SilverspotCodeMap {

// The map file name of a module: its base name in lower case, its PE TimeDateStamp and SizeOfImage.
inline std::string Name(const std::string& Path, uint32_t TimeDateStamp, uint32_t SizeOfImage) {
  const auto Slash = Path.find_last_of("\\/");
  std::string Base = Slash == std::string::npos ? Path : Path.substr(Slash + 1);
  for (auto& C : Base) {
    C = static_cast<char>(std::tolower(static_cast<unsigned char>(C)));
  }
  char Tail[32];
  snprintf(Tail, sizeof(Tail), "-%08x-%08x.ssmap", TimeDateStamp, SizeOfImage);
  return Base + Tail;
}

// The offsets of a map file's bytes: sorted, unique, each inside the image (below SizeOfImage, past the headers). A file without
// the header gives nothing; a torn last entry is dropped.
inline std::vector<uint32_t> Read(const std::vector<uint8_t>& Bytes, uint32_t SizeOfImage) {
  std::vector<uint32_t> Out;
  if (Bytes.size() < 8 || memcmp(Bytes.data(), "SSMP", 4) != 0 || Bytes[4] != 1) {
    return Out;
  }
  Out.reserve((Bytes.size() - 8) / 4);
  for (size_t i = 8; i + 4 <= Bytes.size(); i += 4) {
    const uint32_t V = uint32_t(Bytes[i]) | uint32_t(Bytes[i + 1]) << 8 | uint32_t(Bytes[i + 2]) << 16 | uint32_t(Bytes[i + 3]) << 24;
    if (V >= 0x200 && V < SizeOfImage) {
      Out.push_back(V);
    }
  }
  std::sort(Out.begin(), Out.end());
  Out.erase(std::unique(Out.begin(), Out.end()), Out.end());
  return Out;
}

// The starts to compile: every recorded offset first (code the game really ran), then the static map's starts not among them.
// Both inputs sorted and unique. Returns how many of the recorded ones the static map did not have.
inline size_t Merge(const std::vector<uint32_t>& Recorded, std::vector<uint32_t>& Starts) {
  std::vector<uint32_t> Rest;
  Rest.reserve(Starts.size());
  std::set_difference(Starts.begin(), Starts.end(), Recorded.begin(), Recorded.end(), std::back_inserter(Rest));
  const size_t Known = Starts.size() - Rest.size();
  std::vector<uint32_t> Out;
  Out.reserve(Recorded.size() + Rest.size());
  Out.insert(Out.end(), Recorded.begin(), Recorded.end());
  Out.insert(Out.end(), Rest.begin(), Rest.end());
  Starts.swap(Out);
  return Recorded.size() - Known;
}

} // namespace SilverspotCodeMap
