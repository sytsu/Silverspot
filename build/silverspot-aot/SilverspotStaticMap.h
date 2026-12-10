// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-06): where a game's code starts, read from its PE files without running them (roadmap C4c). Pure C++17, no
// FEX and no Windows: built into silverspot-aot.exe (C4b) and as a host tool (tools/silverspot-static-map.cpp) for the checks.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace SilverspotStaticMap {

// Where a block start was found (bits: a start found several ways has several).
enum Source : uint8_t { Entry = 1, Export = 2, Tls = 4, Pdata = 8, GuardCF = 16, Reloc = 32, Descent = 64 };

struct Module {
  std::string Path;          // as given (relative to the game folder for a folder scan)
  bool Is64 = false;
  uint64_t ImageBase = 0;
  uint32_t ImageSize = 0;
  uint32_t TimeDateStamp = 0;          // the PE file header's (Silverspot 2026-12-08: names its recorded code map)
  uint64_t FileSize = 0;
  std::vector<uint32_t> Starts;        // RVAs inside executable sections, sorted, unique
  std::vector<uint8_t> StartSources;   // Source bits per start (same order)
  std::vector<std::string> Imports;    // DLL names it imports, lower case
  uint32_t Refs = 0;                   // modules in the scan that import this one (folder scans)
  std::string Error;                   // non-empty: not a PE this reads (no starts)
  bool Packed = false;                 // its code is packed or encrypted on disk (Silverspot 2026-12-10): no starts
};

// Reads one PE image as laid out on disk. Never throws; a damaged file gives Error and whatever was read before the damage.
// MaxStarts bounds the list (a start beyond it is dropped; Error says so).
Module Read(const std::string& Path, const std::vector<uint8_t>& File, size_t MaxStarts = 1u << 20);

// A game folder: every .exe and .dll under Root (bounded: depth 6, 4096 files, 512 MB each), Main first, then the DLLs the most
// modules import, larger first among equals, then the rest by path. Main is a path relative to Root ("" picks the largest .exe).
std::vector<Module> ScanFolder(const std::string& Root, const std::string& Main);

// The map file C4b compiles from: "# silverspot-static-map v1", then per module "module <path> <64|32> <imagesize> <count>" and one
// line of hex RVAs per 16 starts.
std::string Format(const std::vector<Module>& Modules);

} // namespace SilverspotStaticMap
