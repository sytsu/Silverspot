// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-06): the static block map of a game folder or one PE file, on a computer (roadmap C4c).
//   c++ -std=c++17 -O2 -Ibuild/silverspot-aot tools/silverspot-static-map.cpp build/silverspot-aot/SilverspotStaticMap.cpp -o static-map
//   static-map <folder> [main.exe]      the map C4b compiles from, modules in Prepare's order
//   static-map --file <pe> [--list]     one file: its starts by source (--list: every start, "rva sources")
#include "SilverspotStaticMap.h"

#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>

int main(int argc, char** argv) {
  using namespace SilverspotStaticMap;
  if (argc >= 3 && !strcmp(argv[1], "--file")) {
    std::ifstream In(argv[2], std::ios::binary);
    std::vector<uint8_t> Bytes((std::istreambuf_iterator<char>(In)), std::istreambuf_iterator<char>());
    const Module M = Read(argv[2], Bytes);
    unsigned Counts[7] {};
    for (auto S : M.StartSources) {
      for (int b = 0; b < 7; ++b) {
        Counts[b] += (S >> b) & 1;
      }
    }
    printf("%s: %s base=%#llx starts=%zu entry=%u export=%u tls=%u pdata=%u guardcf=%u reloc=%u descent=%u imports=%zu%s%s\n", argv[2],
           M.Is64 ? "x64" : "x86", (unsigned long long)M.ImageBase, M.Starts.size(), Counts[0], Counts[1], Counts[2], Counts[3], Counts[4],
           Counts[5], Counts[6], M.Imports.size(), M.Packed ? " packed" : M.Error.empty() ? "" : " error=", M.Error.c_str());
    for (size_t i = 0; argc > 3 && !strcmp(argv[3], "--list") && i < M.Starts.size(); ++i) {
      printf("%x %u\n", M.Starts[i], M.StartSources[i]);
    }
    return M.Error.empty() || !M.Starts.empty() ? 0 : 1;
  }
  if (argc < 2) {
    fprintf(stderr, "usage: %s <game folder> [main exe] | --file <pe>\n", argv[0]);
    return 2;
  }
  const auto Modules = ScanFolder(argv[1], argc > 2 ? argv[2] : "");
  for (auto& M : Modules) {
    fprintf(stderr, "%s: %zu starts, imported by %u%s%s\n", M.Path.c_str(), M.Starts.size(), M.Refs, M.Error.empty() ? "" : ", ",
            M.Error.c_str());
  }
  fputs(Format(Modules).c_str(), stdout);
  return 0;
}
