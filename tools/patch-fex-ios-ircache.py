#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-01): FEX keeps a block's translation (its IR) between starts, so a game started again skips the frontend and
# the IR passes for the code it ran before (build/fex-ircache/SilverspotIRCache.h says what is kept and when). Off unless the app
# sets SILVERSPOT_FEX_IRCACHE. Applied by tools/build-xtajit64.sh after BCD's own FEX changes; idempotent, and it refuses (names the
# anchor) rather than half-applies.
#
#   tools/patch-fex-ios-ircache.py FEX
import pathlib
import shutil
import sys

MARK = "silverspot-ircache-v1"
fex = pathlib.Path(sys.argv[1])
here = pathlib.Path(__file__).resolve().parent.parent / "build" / "fex-ircache"
core = fex / "FEXCore/Source/Interface/Core"


def edit(path, pairs):
    text = path.read_text()
    if MARK in text:
        return
    for anchor, new in pairs:
        n = text.count(anchor)
        if n != 1:
            sys.exit(f"patch-fex-ios-ircache: {path.name}: anchor found {n} times: {anchor[:70]!r}")
        text = text.replace(anchor, new, 1)
    path.write_text(text)


for name in ("SilverspotIRCache.h", "SilverspotIRCache.cpp"):
    shutil.copyfile(here / name, core / name)

edit(fex / "FEXCore/Source/CMakeLists.txt", [
    ("  Interface/Core/Core.cpp\n", f"  Interface/Core/Core.cpp\n  Interface/Core/SilverspotIRCache.cpp # {MARK}\n"),
])

edit(core / "Frontend.h", [
    ("  const DecodedBlockInformation* GetDecodedBlockInfo() const {\n    return &BlockInfo;\n  }\n",
     "  const DecodedBlockInformation* GetDecodedBlockInfo() const {\n    return &BlockInfo;\n  }\n\n"
     f"  // {MARK}: a block's information as it was when translated (Interface/Core/SilverspotIRCache.cpp).\n"
     "  void SilverspotRestoreBlockInfo(const fextl::set<uint64_t>& EntryPoints, const fextl::set<uint64_t>& CodePages, uint64_t Min,\n"
     "                                  uint64_t Max, uint64_t TotalInstructions) {\n"
     "    BlockInfo.Blocks.clear();\n"
     "    BlockInfo.EntryPoints = EntryPoints;\n"
     "    BlockInfo.CodePages = CodePages;\n"
     "    BlockInfo.TotalInstructionCount = TotalInstructions;\n"
     "    DecodedMinAddress = Min;\n"
     "    DecodedMaxAddress = Max;\n"
     "  }\n"),
])

edit(core / "Core.cpp", [
    ("#include <xxhash.h>\n",
     f"#include <xxhash.h>\n#include \"Interface/Core/SilverspotIRCache.h\" // {MARK}\n"),
    ("    // BlockDebuggerTracker.AddWriteWatchPoint(0x420BA5ED);\n  }\n\n  return true;\n}\n",
     "    // BlockDebuggerTracker.AddWriteWatchPoint(0x420BA5ED);\n  }\n\n"
     f"  FEXCore::SilverspotIRCache::Init(this); // {MARK}\n"
     "  return true;\n}\n"),
    # A block translated before: its IR, without the frontend or the passes.
    ("  if (!HasCustomIR) {\n    const uint8_t* GuestCode {};\n",
     f"  // {MARK}: a block translated in an earlier run, still the same code.\n"
     "  const bool SilverspotMono = AreMonoHacksActive() && MonoBackpatcherBlock.load(std::memory_order_relaxed) == GuestRIP;\n"
     "  const bool SilverspotCacheable = !HasCustomIR && !ExtendedDebugInfo && FEXCore::SilverspotIRCache::Enabled() &&\n"
     "                                   !Thread->CurrentFrame->State.flags[X86State::RFLAG_TF_RAW_LOC];\n"
     "  if (SilverspotCacheable) {\n"
     "    FEXCore::SilverspotIRCache::Hit Cached;\n"
     "    if (FEXCore::SilverspotIRCache::Lookup(this, Thread, GuestRIP, MaxInst, SilverspotMono, Cached)) {\n"
     "      Thread->FrontendDecoder->SilverspotRestoreBlockInfo(Cached.EntryPoints, Cached.CodePages, Cached.StartAddr,\n"
     "                                                          Cached.StartAddr + Cached.Length, Cached.TotalInstructions);\n"
     "      return {\n"
     "        .IRView = IR::IRListView(Cached.Data, Cached.List, Cached.DataSize, Cached.ListSize),\n"
     "        .TotalInstructions = Cached.TotalInstructions,\n"
     "        .TotalInstructionsLength = Cached.TotalInstructionsLength,\n"
     "        .StartAddr = Cached.StartAddr,\n"
     "        .Length = Cached.Length,\n"
     "        .NeedsAddGuestCodeRanges = true,\n"
     "      };\n"
     "    }\n"
     "  }\n\n"
     "  if (!HasCustomIR) {\n    const uint8_t* GuestCode {};\n"),
    # A block just translated: kept when every range decoded cleanly.
    ("  return {\n    .IRView = IREmitter->ViewIR(),\n",
     f"  if (SilverspotCacheable) {{ // {MARK}\n"
     "    const auto* Info = Thread->FrontendDecoder->GetDecodedBlockInfo();\n"
     "    fextl::vector<std::pair<uint64_t, uint64_t>> Ranges;\n"
     "    bool Clean = !Info->Blocks.empty();\n"
     "    for (const auto& Block : Info->Blocks) {\n"
     "      Clean = Clean && Block.BlockStatus == Frontend::Decoder::DecodedBlockStatus::SUCCESS && Block.Size != 0;\n"
     "      Ranges.emplace_back(Block.Entry, Block.Size);\n"
     "    }\n"
     "    if (Clean) {\n"
     "      auto View = IREmitter->ViewIR();\n"
     "      FEXCore::SilverspotIRCache::Store(this, Thread, GuestRIP, MaxInst, SilverspotMono, reinterpret_cast<const void*>(View.GetData()), View.GetDataSize(),\n"
     "                                        reinterpret_cast<const void*>(View.GetListData()), View.GetListSize(), TotalInstructions, TotalInstructionsLength,\n"
     "                                        Thread->FrontendDecoder->DecodedMinAddress,\n"
     "                                        Thread->FrontendDecoder->DecodedMaxAddress - Thread->FrontendDecoder->DecodedMinAddress,\n"
     "                                        Ranges, Info->EntryPoints, Info->CodePages);\n"
     "    }\n"
     "  }\n\n"
     "  return {\n    .IRView = IREmitter->ViewIR(),\n"),
])
print(f"{MARK}: FEX keeps translated blocks between starts when SILVERSPOT_FEX_IRCACHE names a folder")
