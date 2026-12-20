// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-06): silverspot-aot.exe, Prepare's first stage (roadmap C4b). A native ARM64EC program that runs in the game's
// prefix with no window and translates the game's x64 code before its first start:
//
//   silverspot-aot.exe <game folder> <main exe, relative to it> <state folder> [workers]
//
// For each module of the static map (SilverspotStaticMap.cpp, C4c: the main EXE first, then the DLLs imported most), it maps the
// image (SEC_IMAGE: Wine tells FEX, whose image trackers then know it as they know a loaded DLL), hands the block starts to the FEX
// module's SilverspotCompileFromMap (tools/patch-fex-ios-aot.py), a slice per worker thread, and unmaps it. FEX compiles each start
// as a lookup miss in the game would, so the translation cache and its native tier (C3, image-relative since C4a) keep the blocks;
// the game's first start finds them. Nothing of the game runs.
//
// Resumable: <state>/aot-checkpoint.txt gets "begin" before a module and "done" after it (with the file's size and write time, so a
// changed file is done again). A run that stopped (killed, task expired, low memory) continues after the last done module; a
// module that began and never finished is skipped once ("skip") instead of crashing the next run the same way.
// <state>/aot-progress.txt holds the running count for the app's progress view.
//
// Exit: 0 every module done, 1 usage, 2 the FEX module has no SilverspotCompileFromMap, 3 stopped for memory, 4 stopped for storage.
// SILVERSPOT_AOT_AS (the game's executable name, set by the app) makes FEX load the game's configuration in this process.
#include "SilverspotAotCheckpoint.h"
#include "SilverspotCodeMap.h"
#include "SilverspotStaticMap.h"

#include <windows.h>

#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <string>
#include <vector>

namespace {
using CompileFn = uint64_t (*)(uint64_t, const uint32_t*, uint64_t, uint64_t);

std::wstring Wide(const std::string& S) {
  if (S.empty()) {
    return {};
  }
  const int N = MultiByteToWideChar(CP_UTF8, 0, S.data(), int(S.size()), nullptr, 0);
  std::wstring W(N, L'\0');
  MultiByteToWideChar(CP_UTF8, 0, S.data(), int(S.size()), W.data(), N);
  return W;
}

std::string Utf8(const wchar_t* W) {
  const int N = WideCharToMultiByte(CP_UTF8, 0, W, -1, nullptr, 0, nullptr, nullptr);
  std::string S(N > 0 ? N - 1 : 0, '\0');
  if (N > 1) {
    WideCharToMultiByte(CP_UTF8, 0, W, -1, S.data(), N, nullptr, nullptr);
  }
  return S;
}

void Log(const char* Fmt, ...) {
  va_list Args;
  va_start(Args, Fmt);
  fputs("[aot] ", stderr);
  vfprintf(stderr, Fmt, Args);
  fputc('\n', stderr);
  va_end(Args);
  fflush(stderr);
}

// The NT_TIB's ArbitraryUserPointer: Wine tells the emulator about an image view only while it is set (the loader sets it to the
// DLL's name for every LoadLibrary).
void** ArbitraryUserPointer() {
  void* Teb;
#if defined(__aarch64__) || defined(__arm64ec__)
  __asm__ volatile("mov %0, x18" : "=r"(Teb));
#else
  Teb = NtCurrentTeb();
#endif
  return &reinterpret_cast<NT_TIB*>(Teb)->ArbitraryUserPointer;
}

struct Stamp {
  uint64_t Size = 0, Time = 0;
};

Stamp FileStamp(const std::wstring& Path) {
  WIN32_FILE_ATTRIBUTE_DATA A;
  if (!GetFileAttributesExW(Path.c_str(), GetFileExInfoStandard, &A)) {
    return {};
  }
  return {uint64_t(A.nFileSizeHigh) << 32 | A.nFileSizeLow, uint64_t(A.ftLastWriteTime.dwHighDateTime) << 32 | A.ftLastWriteTime.dwLowDateTime};
}

std::string ReadAll(const std::wstring& Path) {
  std::string Text;
  if (FILE* F = _wfopen(Path.c_str(), L"rb")) {
    char Buf[65536];
    size_t N;
    while ((N = fread(Buf, 1, sizeof(Buf), F)) > 0) {
      Text.append(Buf, N);
    }
    fclose(F);
  }
  return Text;
}

struct Slice {
  CompileFn Compile;
  uint64_t Base;
  const uint32_t* Rvas;
  uint64_t Count;
  std::atomic<uint64_t>* Done;
};

DWORD WINAPI Worker(void* P) {
  auto* S = static_cast<Slice*>(P);
  for (uint64_t i = 0; i < S->Count; i += 64) {
    const uint64_t N = S->Count - i < 64 ? S->Count - i : 64;
    S->Done->fetch_add(S->Compile(S->Base, S->Rvas + i, N, N), std::memory_order_relaxed);
  }
  return 0;
}
} // namespace

int main() {
  int Argc = 0;
  wchar_t** Argv = CommandLineToArgvW(GetCommandLineW(), &Argc);
  if (!Argv || Argc < 4) {
    fprintf(stderr, "usage: silverspot-aot.exe <game folder> <main exe> <state folder> [workers]\n");
    return 1;
  }
  const std::string Root = Utf8(Argv[1]), Main = Utf8(Argv[2]);
  const std::wstring State = Argv[3];
  SYSTEM_INFO SI;
  GetSystemInfo(&SI);
  unsigned Workers = Argc > 4 ? unsigned(_wtoi(Argv[4])) : (SI.dwNumberOfProcessors > 1 ? SI.dwNumberOfProcessors / 2 : 1);
  Workers = Workers < 1 ? 1 : Workers > 8 ? 8 : Workers;
  // Silverspot (2026-12-21): one compiling thread, this one. On the device two workers stopped for good on their first block, each run
  // ("compiled 0", the main program "begin" in the checkpoint): the first worker held a FEX lock shared and waited for it exclusively while
  // the second was still starting ([fexlock] STUCK write-wait, read-holder = itself). FEX's iOS code-buffer sweep treats every thread outside
  // translated code as parked in a syscall, which compiling worker threads are not. Compiled on the main thread, no other FEX thread runs.
  // shortcut: the argument is still read; more than one worker needs that sweep to tell compiling threads apart first.
  Workers = 1;

  CompileFn Compile = nullptr;
  for (const wchar_t* Name : {L"xtajit64.dll", L"xtajit64-avx.dll", L"libarm64ecfex.dll"}) {
    if (HMODULE M = GetModuleHandleW(Name)) {
      Compile = reinterpret_cast<CompileFn>(reinterpret_cast<void*>(GetProcAddress(M, "SilverspotCompileFromMap")));
      if (Compile) {
        break;
      }
    }
  }
  if (!Compile) {
    Log("silverspot-aot-v1: the FEX module has no SilverspotCompileFromMap (not this build's xtajit64.dll?); nothing compiled");
    return 2;
  }

  CreateDirectoryW(State.c_str(), nullptr);
  const std::wstring CheckpointPath = State + L"\\aot-checkpoint.txt", ProgressPath = State + L"\\aot-progress.txt";
  const auto Checkpoint = SilverspotAotCheckpoint::Parse(ReadAll(CheckpointPath));
  FILE* Out = _wfopen(CheckpointPath.c_str(), L"ab");
  auto Note = [&](const char* What, const Stamp& S, const std::string& P) {
    if (Out) {
      fputs(SilverspotAotCheckpoint::Line(What, S.Size, S.Time, P).c_str(), Out);
      fflush(Out);
    }
  };

  auto Modules = SilverspotStaticMap::ScanFolder(Root, Main);
  // Roadmap C4c part 1 (Silverspot, 2026-12-08): the blocks earlier starts of the game translated (the translation cache's recorded
  // code maps, SilverspotCodeMap.h) go first in each module's list, so a cache that started over (a new FEX) gets back everything
  // the game ran, without playing. Their order breaks StartSources' pairing with Starts, which nothing here reads after the scan.
  uint64_t Recorded = 0, RecordedNew = 0;
  if (const char* Cache = getenv("SILVERSPOT_FEX_IRCACHE"); Cache && *Cache) {
    const std::wstring Maps = Wide(Cache) + L"\\maps\\";
    for (auto& M : Modules) {
      if (!M.Is64 || M.ImageSize == 0 || M.Packed) {
        continue;
      }
      const std::string Bytes = ReadAll(Maps + Wide(SilverspotCodeMap::Name(M.Path, M.TimeDateStamp, M.ImageSize)));
      const auto R = SilverspotCodeMap::Read(std::vector<uint8_t>(Bytes.begin(), Bytes.end()), M.ImageSize);
      if (R.empty()) {
        continue;
      }
      const size_t New = SilverspotCodeMap::Merge(R, M.Starts);
      M.StartSources.clear();
      Recorded += R.size();
      RecordedNew += New;
      Log("%s: %zu recorded block starts (%zu the static map did not have)", M.Path.c_str(), R.size(), New);
    }
  }
  uint64_t Total = 0;
  for (auto& M : Modules) {
    Total += M.Is64 ? M.Starts.size() : 0;
  }
  Log("silverspot-aot-v1: %zu modules, %llu block starts in 64-bit ones (%llu recorded, %llu of them only recorded), %u workers", Modules.size(),
      (unsigned long long)Total, (unsigned long long)Recorded, (unsigned long long)RecordedNew, Workers);

  std::atomic<uint64_t> Done {0};
  uint64_t Skipped = 0;
  auto Progress = [&](size_t Index, const std::string& Path) {
    if (FILE* P = _wfopen(ProgressPath.c_str(), L"wb")) {
      fprintf(P, "compiled %llu\nstarts %llu\nmodule %zu/%zu %s\n", (unsigned long long)Done.load(), (unsigned long long)Total, Index + 1,
              Modules.size(), Path.c_str());
      fclose(P);
    }
  };

  const char* MinFree = getenv("SILVERSPOT_AOT_MIN_FREE_MB");
  const uint64_t MinFreeBytes = uint64_t(MinFree && atoi(MinFree) > 0 ? atoi(MinFree) : 600) << 20;
  for (size_t m = 0; m < Modules.size(); ++m) {
    const auto& M = Modules[m];
    if (M.Packed) {
      // Silverspot (2026-12-10): its code unpacks itself when the game runs; the game's own run translates it and the cache keeps that.
      Log("%s: its code is packed or encrypted on disk; left for the game's own run", M.Path.c_str());
      continue;
    }
    if (!M.Is64 || M.Starts.empty()) {
      continue; // 32-bit code is translated by the WOW64 module, which this process does not have; non-PE files have no starts
    }
    const std::wstring Path = Wide(Root) + L"\\" + Wide(M.Path);
    const Stamp S = FileStamp(Path);
    using SilverspotAotCheckpoint::Decision;
    const Decision D = SilverspotAotCheckpoint::Decide(Checkpoint, M.Path, S.Size, S.Time);
    if (D == Decision::Done || D == Decision::Skip) {
      Skipped += M.Starts.size();
      continue;
    }
    if (D == Decision::SkipAfterStop) {
      Log("%s: a run stopped inside it before; skipped", M.Path.c_str());
      Note("skip", S, M.Path);
      continue;
    }
    MEMORYSTATUSEX Mem {};
    Mem.dwLength = sizeof(Mem);
    if (GlobalMemoryStatusEx(&Mem) && Mem.ullAvailPhys < MinFreeBytes) {
      Log("stopped for memory before %s (%llu MB free); the next Prepare continues here", M.Path.c_str(),
          (unsigned long long)(Mem.ullAvailPhys >> 20));
      return 3;
    }
    ULARGE_INTEGER Free;
    if (GetDiskFreeSpaceExW(State.c_str(), &Free, nullptr, nullptr) && Free.QuadPart < (1ull << 30)) {
      Log("stopped for storage before %s (%llu MB free)", M.Path.c_str(), (unsigned long long)(Free.QuadPart >> 20));
      return 4;
    }

    HANDLE File = CreateFileW(Path.c_str(), GENERIC_READ | GENERIC_EXECUTE, FILE_SHARE_READ | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, 0, nullptr);
    HANDLE Map = File == INVALID_HANDLE_VALUE ? nullptr : CreateFileMappingW(File, nullptr, PAGE_READONLY | SEC_IMAGE, 0, 0, nullptr);
    void* View = nullptr;
    if (Map) {
      void** AUP = ArbitraryUserPointer();
      void* Saved = *AUP;
      *AUP = const_cast<wchar_t*>(Path.c_str());
      View = MapViewOfFile(Map, FILE_MAP_READ, 0, 0, 0);
      *AUP = Saved;
    }
    if (!View) {
      Log("%s: not mapped as an image (error %lu); skipped", M.Path.c_str(), GetLastError());
      if (Map) {
        CloseHandle(Map);
      }
      if (File != INVALID_HANDLE_VALUE) {
        CloseHandle(File);
      }
      continue;
    }
    Note("begin", S, M.Path);
    const uint64_t Before = Done.load();
    const DWORD Start = GetTickCount();
    std::vector<Slice> Slices;
    std::vector<HANDLE> Threads;
    const uint64_t Per = (M.Starts.size() + Workers - 1) / Workers;
    Slices.reserve(Workers);
    for (unsigned w = 0; w < Workers && w * Per < M.Starts.size(); ++w) {
      const uint64_t From = w * Per, N = M.Starts.size() - From < Per ? M.Starts.size() - From : Per;
      Slices.push_back({Compile, reinterpret_cast<uint64_t>(View), M.Starts.data() + From, N, &Done});
    }
    if (Workers == 1 && Slices.size() == 1) {
      // In this thread, in batches of 64, with the progress file at most once a second (the app's stall watch reads it).
      Progress(m, M.Path);
      DWORD Said = GetTickCount();
      const Slice& Sl = Slices[0];
      for (uint64_t i = 0; i < Sl.Count; i += 64) {
        const uint64_t N = Sl.Count - i < 64 ? Sl.Count - i : 64;
        Done.fetch_add(Sl.Compile(Sl.Base, Sl.Rvas + i, N, N), std::memory_order_relaxed);
        if (GetTickCount() - Said >= 1000) {
          Progress(m, M.Path);
          Said = GetTickCount();
        }
      }
    } else {
      for (auto& Sl : Slices) {
        if (HANDLE T = CreateThread(nullptr, 1 << 20, Worker, &Sl, 0, nullptr)) {
          Threads.push_back(T);
        } else {
          Worker(&Sl);
        }
      }
    }
    while (!Threads.empty() && WaitForMultipleObjects(DWORD(Threads.size()), Threads.data(), TRUE, 1000) == WAIT_TIMEOUT) {
      Progress(m, M.Path);
    }
    for (HANDLE T : Threads) {
      CloseHandle(T);
    }
    UnmapViewOfFile(View);
    CloseHandle(Map);
    CloseHandle(File);
    const uint64_t Handled = Done.load() - Before;
    Note("done", S, M.Path);
    Progress(m, M.Path);
    Log("%s: %zu starts, %llu handled in %lu ms", M.Path.c_str(), M.Starts.size(), (unsigned long long)Handled, GetTickCount() - Start);
  }
  Log("silverspot-aot-v1: done; %llu starts handled now, %llu done by an earlier run", (unsigned long long)Done.load(),
      (unsigned long long)Skipped);
  if (Out) {
    fclose(Out);
  }
  return 0;
}
