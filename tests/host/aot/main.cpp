// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-06): a host stand-in for silverspot-aot.exe's module loop (roadmap C4b), for check-silverspot-aot.py: the same
// checkpoint decisions and lines (SilverspotAotCheckpoint.h), with "compiling" a module replaced by printing it.
//   main <checkpoint file> <stop at index or -1> <path:size:time>...
// A module at the stop index gets its "begin" line and then the process ends, as a killed or crashed compiler would.
#include "SilverspotAotCheckpoint.h"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <string>

int main(int argc, char** argv) {
  using namespace SilverspotAotCheckpoint;
  if (argc < 3) {
    return 2;
  }
  std::ifstream In(argv[1], std::ios::binary);
  const std::string Text((std::istreambuf_iterator<char>(In)), std::istreambuf_iterator<char>());
  In.close();
  const auto State = Parse(Text);
  FILE* Out = fopen(argv[1], "ab");
  const int Stop = atoi(argv[2]);
  for (int i = 3; i < argc; ++i) {
    std::string A = argv[i];
    const size_t c2 = A.rfind(':'), c1 = A.rfind(':', c2 - 1);
    const std::string Path = A.substr(0, c1);
    const uint64_t Size = strtoull(A.substr(c1 + 1, c2 - c1 - 1).c_str(), nullptr, 10), Time = strtoull(A.substr(c2 + 1).c_str(), nullptr, 16);
    switch (Decide(State, Path, Size, Time)) {
    case Decision::Done: printf("done %s\n", Path.c_str()); continue;
    case Decision::Skip: printf("skip %s\n", Path.c_str()); continue;
    case Decision::SkipAfterStop:
      printf("skip-after-stop %s\n", Path.c_str());
      fputs(Line("skip", Size, Time, Path).c_str(), Out);
      continue;
    case Decision::Compile: break;
    }
    fputs(Line("begin", Size, Time, Path).c_str(), Out);
    fflush(Out);
    if (i - 3 == Stop) {
      printf("stopped %s\n", Path.c_str());
      fflush(stdout);
      _Exit(9);
    }
    printf("compile %s\n", Path.c_str());
    fputs(Line("done", Size, Time, Path).c_str(), Out);
    fflush(Out);
  }
  fclose(Out);
  return 0;
}
