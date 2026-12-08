// SPDX-License-Identifier: GPL-3.0-or-later
// Silverspot (2026-12-01): FEX's translation of a game's x86 code kept between starts.
//
// A block's IR (its x86 code decoded and optimised, registers allocated) is written to a file the first time it is translated and
// read back the next time the same code runs, so a game started again skips the frontend and the IR passes for every block it
// ran before: only the backend turns the IR into this run's ARM64 code, at this run's addresses. The IR holds no host address.
//
// Kept only for code of an executable image (EXE or DLL) at the address it had when the entry was written, with the same file
// (name, link time, size) and the same bytes (each decoded range is hashed and checked before use); never for code a game wrote,
// a block with an invalid instruction, a custom IR handler, single stepping, or a page that has become hot for self-modifying code.
// Everything that changes translation (this FEX build, the FEX_* and MADEIRA_FEX_* settings, 32- or 64-bit, the host's features)
// picks its own file. Off unless SILVERSPOT_FEX_IRCACHE names the folder (a Windows path in the game's prefix).
#pragma once

#include <FEXCore/fextl/set.h>
#include <FEXCore/fextl/vector.h>

#include <cstdint>
#include <optional>

namespace FEXCore::Context {
class ContextImpl;
}
namespace FEXCore::Core {
struct InternalThreadState;
}

namespace FEXCore::SilverspotIRCache {

struct Hit {
  // The IR, as IRListView takes it: data then list, both within Storage (kept until the thread's next lookup).
  void* Data {};
  void* List {};
  uint64_t DataSize {};
  uint64_t ListSize {};
  uint64_t TotalInstructions {};
  uint64_t TotalInstructionsLength {};
  uint64_t StartAddr {};
  uint64_t Length {};
  fextl::set<uint64_t> EntryPoints;
  fextl::set<uint64_t> CodePages;
};

// Once per context, after its configuration is read.
void Init(FEXCore::Context::ContextImpl* CTX);

bool Enabled();

// A block translated before, still the same code: its IR and block information.
bool Lookup(FEXCore::Context::ContextImpl* CTX, FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst,
            bool MonoBackpatcher, Hit& Out);

// A block just translated: keeps it when it may be kept. `Blocks` are the decoded ranges (entry, size), all decoded cleanly.
void Store(FEXCore::Context::ContextImpl* CTX, FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst,
           bool MonoBackpatcher, const void* Data, uint64_t DataSize, const void* List, uint64_t ListSize, uint64_t TotalInstructions,
           uint64_t TotalInstructionsLength, uint64_t StartAddr, uint64_t Length, const fextl::vector<std::pair<uint64_t, uint64_t>>& Blocks,
           const fextl::set<uint64_t>& EntryPoints, const fextl::set<uint64_t>& CodePages);

// Silverspot (2026-12-06, roadmap C3): the native tier, in the same file as "SSNC" records. A block's ARM64 code as the backend made
// it, relocatable through FEX's own relocations (JIT/Relocations.h): host pointers and guest addresses are relocations, and guest
// addresses are kept relative to the image's start. SILVERSPOT_FEX_NATIVECACHE = 1 keeps and reuses blocks; = verify keeps them,
// never reuses them, and compares each block translated again with the copy an earlier run kept ([nativecache] verify). Needs the
// IR cache (SILVERSPOT_FEX_IRCACHE): a block is kept only when its IR is.
struct NativeBlock {
  fextl::vector<uint8_t> Code;                              // every relocation applied for storage (host pointers 0)
  fextl::vector<uint8_t> Relocations;                       // FEXCore::CPU::Relocation records, guest addresses image-relative
  fextl::vector<std::pair<uint64_t, uint64_t>> EntryPoints; // image-relative guest address -> offset in Code
  uint64_t CodeBeginOffset {};
  uint64_t CodeOnlySize {};
};

struct NativeHit {
  NativeBlock Block;
  uint64_t GuestBase {}; // the image's start in this run
  uint64_t TotalInstructions {};
  uint64_t StartAddr {};
  uint64_t Length {};
  fextl::set<uint64_t> EntryPoints;
  fextl::set<uint64_t> CodePages;
};

// Relocated constants always get their full encoding space while the switch is set (the emitter asks, before Init).
bool NativePadding();

bool NativeEnabled();

// A block kept from an earlier run, still the same guest code. Never with verify.
bool NativeLookup(FEXCore::Context::ContextImpl* CTX, FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst,
                  bool MonoBackpatcher, NativeHit& Out);

// The image's start when the block about to be compiled is to be kept (its IR was cacheable), else 0.
uint64_t NativeKeepBase(FEXCore::Core::InternalThreadState* Thread, uint64_t GuestRIP, uint64_t MaxInst);

// After the compile NativeKeepBase allowed: keep the block (or, with verify, compare it).
void NativeStore(FEXCore::Core::InternalThreadState* Thread, const NativeBlock& Block);

} // namespace FEXCore::SilverspotIRCache
