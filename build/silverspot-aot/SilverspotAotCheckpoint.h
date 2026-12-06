// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-06): silverspot-aot.exe's checkpoint (roadmap C4b), plain C++17 so the host checks run it
// (tests/host/aot/main.cpp). One line per event: "begin|done|skip <size> <write time, hex> <path>"; the last line about a path wins.
//   - done (same size and time): the module is not compiled again;
//   - begin without done (same size and time): a run stopped inside it (killed, crashed): skipped once, and "skip" is written so a
//     module that crashes the compiler does not crash every later run;
//   - anything else, or the file changed: compiled.
#pragma once

#include <cstdint>
#include <cstdio>
#include <map>
#include <string>

namespace SilverspotAotCheckpoint {

struct Entry {
  std::string What;
  uint64_t Size = 0, Time = 0;
};

inline std::map<std::string, Entry> Parse(const std::string& Text) {
  std::map<std::string, Entry> Out;
  size_t At = 0;
  while (At < Text.size()) {
    size_t End = Text.find('\n', At);
    if (End == std::string::npos) {
      End = Text.size();
    }
    std::string Line = Text.substr(At, End - At);
    At = End + 1;
    if (!Line.empty() && Line.back() == '\r') {
      Line.pop_back();
    }
    char What[8];
    unsigned long long Size, Time;
    int Used = 0;
    if (sscanf(Line.c_str(), "%7s %llu %llx %n", What, &Size, &Time, &Used) == 3 && Used > 0 && size_t(Used) < Line.size()) {
      const std::string W = What;
      if (W == "begin" || W == "done" || W == "skip") {
        Out[Line.substr(Used)] = {W, Size, Time};
      }
    }
  }
  return Out;
}

enum class Decision { Compile, Done, Skip, SkipAfterStop };

inline Decision Decide(const std::map<std::string, Entry>& State, const std::string& Path, uint64_t Size, uint64_t Time) {
  const auto It = State.find(Path);
  if (It == State.end() || It->second.Size != Size || It->second.Time != Time) {
    return Decision::Compile;
  }
  if (It->second.What == "done") {
    return Decision::Done;
  }
  if (It->second.What == "skip") {
    return Decision::Skip;
  }
  return Decision::SkipAfterStop; // "begin": write "skip" for it
}

inline std::string Line(const char* What, uint64_t Size, uint64_t Time, const std::string& Path) {
  char Head[64];
  snprintf(Head, sizeof(Head), "%s %llu %llx ", What, (unsigned long long)Size, (unsigned long long)Time);
  return Head + Path + "\n";
}

} // namespace SilverspotAotCheckpoint
