#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): the native tier of the translation cache (roadmap C3; build/fex-ircache/SilverspotIRCache.cpp).
#
# With SILVERSPOT_FEX_NATIVECACHE set, a block whose IR the IR cache keeps is also kept as the ARM64 code the backend made: copied from
# the backend's temporary buffer before it goes into the code buffer, with FEX's own relocations (JIT/Relocations.h) applied for
# storage. A later run places such a block through the same path compiled code takes (the copy into the code buffer, the icache
# flush, publication), with every relocation applied for that run, and skips the frontend, the IR passes and the backend. With
# SILVERSPOT_FEX_NATIVECACHE = verify nothing is placed; each block compiled again is compared with the kept copy instead.
# Relocated constants always get their full encoding space while the switch is set (the emitter's AUTOPAD), as FEX's own code cache
# requires. Without the switch nothing changes. Run after tools/patch-fex-ios-ircache.py; refuses when an anchor is missing;
# idempotent. Usage: patch-fex-ios-nativecache.py <FEX checkout>
import pathlib
import sys

MARK = "silverspot-nativecache-v1"
fex = pathlib.Path(sys.argv[1])
core = fex / "FEXCore/Source/Interface/Core"


def edit(path, pairs):
    text = path.read_text()
    if MARK in text:
        return
    for anchor, new in pairs:
        n = text.count(anchor)
        if n != 1:
            sys.exit(f"patch-fex-ios-nativecache: {path.name}: anchor found {n} times: {anchor[:70]!r}")
        text = text.replace(anchor, new, 1)
    path.write_text(text)


if not (core / "SilverspotIRCache.cpp").is_file():
    sys.exit("patch-fex-ios-nativecache: the IR cache is not in place (run tools/patch-fex-ios-ircache.py first)")

edit(core / "ArchHelpers/Arm64Emitter.cpp", [
    ('#include "Interface/Core/ArchHelpers/Arm64Emitter.h"\n',
     f'#include "Interface/Core/ArchHelpers/Arm64Emitter.h"\n#include "Interface/Core/SilverspotIRCache.h" // {MARK}\n'),
    ("    NOPPad = EnableCodeCaching;\n",
     f"    NOPPad = EnableCodeCaching || FEXCore::SilverspotIRCache::NativePadding(); // {MARK}\n"),
])

edit(core / "CPUBackend.h", [
    ("#include <FEXCore/fextl/map.h>\n",
     f"#include <FEXCore/fextl/map.h>\n#include \"Interface/Core/SilverspotIRCache.h\" // {MARK}\n"),
    ("    virtual void ClearRelocations() {}\n",
     "    virtual void ClearRelocations() {}\n\n"
     f"    // {MARK} (Interface/Core/SilverspotIRCache.cpp): the next CompileCode keeps a copy of its output for the native cache\n"
     "    // (GuestBase: the image's start; 0 = no), or places a kept block instead of compiling IR (nullptr: back to IR).\n"
     "    virtual void SilverspotKeep(uint64_t) {}\n"
     "    virtual bool SilverspotTakeKept(FEXCore::SilverspotIRCache::NativeBlock&) {\n      return false;\n    }\n"
     "    virtual void SilverspotBake(const FEXCore::SilverspotIRCache::NativeBlock*, uint64_t) {}\n"),
])

edit(core / "JIT/JITClass.h", [
    ("  void ClearRelocations() override {\n    Relocations.clear();\n  }\n",
     "  void ClearRelocations() override {\n    Relocations.clear();\n  }\n\n"
     f"  // {MARK}: the native cache's copy of a block, and a kept block to place (Interface/Core/SilverspotIRCache.cpp).\n"
     "  void SilverspotKeep(uint64_t GuestBase) override {\n    SilverspotKeepBase = GuestBase;\n    SilverspotHasKept = false;\n  }\n"
     "  bool SilverspotTakeKept(FEXCore::SilverspotIRCache::NativeBlock& Out) override {\n"
     "    if (!SilverspotHasKept) {\n      return false;\n    }\n"
     "    Out = std::move(SilverspotKept);\n    SilverspotHasKept = false;\n    return true;\n  }\n"
     "  void SilverspotBake(const FEXCore::SilverspotIRCache::NativeBlock* Block, uint64_t GuestBase) override {\n"
     "    SilverspotBaked = Block;\n    SilverspotBakedBase = GuestBase;\n  }\n"
     "  uint64_t SilverspotKeepBase {};\n  bool SilverspotHasKept {};\n  FEXCore::SilverspotIRCache::NativeBlock SilverspotKept;\n"
     "  const FEXCore::SilverspotIRCache::NativeBlock* SilverspotBaked {};\n  uint64_t SilverspotBakedBase {};\n"),
])

edit(core / "JIT/JIT.cpp", [
    ("  uint32_t SSACount = IR->GetSSACount();\n",
     f"  uint32_t SSACount = IR ? IR->GetSSACount() : 0; // {MARK}: no IR for a kept block\n"),
    ("  JumpTargets.resize(IR->GetHeader()->BlockCount, {});\n",
     "  JumpTargets.resize(IR ? IR->GetHeader()->BlockCount : 0, {});\n"),
    ("  const uint32_t DesiredBufferRange = AlignUp(FEXCore::Utils::FEX_PAGE_SIZE * 2 + SSACount * SSANodeMultiplier, FEXCore::Utils::FEX_PAGE_SIZE);\n",
     "  const uint32_t DesiredBufferRange = AlignUp(FEXCore::Utils::FEX_PAGE_SIZE * 2 + SSACount * SSANodeMultiplier +\n"
     "                                                (SilverspotBaked ? SilverspotBaked->Code.size() : 0),\n"
     "                                              FEXCore::Utils::FEX_PAGE_SIZE);\n"),
    ("  auto CodeBegin = GetCursorAddress<uint8_t*>();\n",
     "  auto CodeBegin = GetCursorAddress<uint8_t*>();\n\n"
     f"  // {MARK}: a block an earlier run kept, in place of the code the IR would give: its bytes with every relocation applied\n"
     "  // for this run, then the same copy into the code buffer as compiled code.\n"
     "  uint64_t SilverspotCodeOnlySize = 0;\n"
     "  if (SilverspotBaked) {\n"
     "    const auto& Baked = *SilverspotBaked;\n"
     "    uint8_t* BakedAt = CodeData.BlockBegin;\n"
     "    memcpy(BakedAt, Baked.Code.data(), Baked.Code.size());\n"
     "    fextl::vector<FEXCore::CPU::Relocation> BakedRelocations(Baked.Relocations.size() / sizeof(FEXCore::CPU::Relocation));\n"
     "    memcpy(static_cast<void*>(BakedRelocations.data()), Baked.Relocations.data(), BakedRelocations.size() * sizeof(FEXCore::CPU::Relocation));\n"
     "    if (!CTX->GetCodeCache().ApplyCodeRelocations(SilverspotBakedBase, std::span<std::byte>(reinterpret_cast<std::byte*>(BakedAt), Baked.Code.size()),\n"
     "                                   BakedRelocations, 0, false)) {\n"
     "      LogMan::Msg::EFmt(\"[nativecache] a kept block's relocations did not apply\");\n"
     "    }\n"
     "    for (const auto& [RelRIP, Offset] : Baked.EntryPoints) {\n"
     "      CodeData.EntryPoints[RelRIP + SilverspotBakedBase] = BakedAt + Offset;\n"
     "    }\n"
     "    SetCursorOffset(Baked.Code.size());\n"
     "    CodeData.Size = Baked.Code.size();\n"
     "    CodeBegin = BakedAt + Baked.CodeBeginOffset;\n"
     "    SilverspotCodeOnlySize = Baked.CodeOnlySize;\n"
     "  } else {\n"),
    ("  // Migrate the compile output from temporary storage to the actual CodeBuffer.\n",
     f"  // {MARK}: a copy of the block for the native cache, relocated for storage (guest addresses relative to the image, host\n"
     "  // pointers 0). A relocation of a kind the tier does not keep (a thunk) keeps nothing.\n"
     "  if (SilverspotKeepBase) {\n"
     "    static_assert(sizeof(FEXCore::CPU::Relocation) == 48, \"SSNC records hold 48-byte relocations\");\n"
     "    auto& Kept = SilverspotKept;\n"
     "    Kept.Code.assign(CodeData.BlockBegin, CodeData.BlockBegin + CodeData.Size);\n"
     "    fextl::vector<FEXCore::CPU::Relocation> KeptRelocations(Relocations.begin() + PrevNumAllocations, Relocations.end());\n"
     "    bool KeptOK = true;\n"
     "    for (auto& Reloc : KeptRelocations) {\n"
     "      switch (Reloc.Header.Type) {\n"
     "      case FEXCore::CPU::RelocationTypes::RELOC_GUEST_RIP_MOVE:\n"
     "      case FEXCore::CPU::RelocationTypes::RELOC_GUEST_RIP_LITERAL: Reloc.GuestRIP.GuestRIP -= SilverspotKeepBase; break;\n"
     "      case FEXCore::CPU::RelocationTypes::RELOC_NAMED_SYMBOL_LITERAL: break;\n"
     "      default: KeptOK = false; break;\n"
     "      }\n"
     "      KeptOK = KeptOK && Reloc.Header.Offset < CodeData.Size;\n"
     "    }\n"
     "    KeptOK = KeptOK && CTX->GetCodeCache().ApplyCodeRelocations(0, std::span<std::byte>(reinterpret_cast<std::byte*>(Kept.Code.data()), Kept.Code.size()),\n"
     "                                                 KeptRelocations, 0, true);\n"
     "    if (KeptOK) {\n"
     "      Kept.Relocations.resize(KeptRelocations.size() * sizeof(FEXCore::CPU::Relocation));\n"
     "      memcpy(Kept.Relocations.data(), static_cast<const void*>(KeptRelocations.data()), Kept.Relocations.size());\n"
     "      Kept.EntryPoints.clear();\n"
     "      for (const auto& [RIP, Host] : CodeData.EntryPoints) {\n"
     "        Kept.EntryPoints.emplace_back(RIP - SilverspotKeepBase, static_cast<uint64_t>(Host - CodeData.BlockBegin));\n"
     "      }\n"
     "      Kept.CodeBeginOffset = static_cast<uint64_t>(CodeBegin - CodeData.BlockBegin);\n"
     "      Kept.CodeOnlySize = CodeOnlySize;\n"
     "      SilverspotHasKept = true;\n"
     "    }\n"
     "    SilverspotKeepBase = 0;\n"
     "  }\n"
     "  SilverspotCodeOnlySize = CodeOnlySize;\n"
     f"  }} // {MARK}: end of the compiled (not kept) block\n"
     "  const uint64_t CodeOnlySize = SilverspotCodeOnlySize;\n\n"
     "  // Migrate the compile output from temporary storage to the actual CodeBuffer.\n"),
])

edit(core / "Core.cpp", [
    ("  // Generate IR + Meta Info\n",
     f"  // {MARK}: a block whose ARM64 code an earlier run kept, still the same guest code: no frontend, no passes, no backend.\n"
     "  // The code goes through the backend's usual copy into the code buffer (relocated there) and is published as compiled code is.\n"
     "  if (FEXCore::SilverspotIRCache::NativeEnabled() && !Config.GDBSymbols() && !HasCustomIRHandlers.load(std::memory_order_relaxed) &&\n"
     "      !Thread->CurrentFrame->State.flags[X86State::RFLAG_TF_RAW_LOC]) {\n"
     "    const bool SilverspotNativeMono = AreMonoHacksActive() && MonoBackpatcherBlock.load(std::memory_order_relaxed) == GuestRIP;\n"
     "    FEXCore::SilverspotIRCache::NativeHit SilverspotNative;\n"
     "    if (FEXCore::SilverspotIRCache::NativeLookup(this, Thread, GuestRIP, MaxInst, SilverspotNativeMono, SilverspotNative)) {\n"
     "      if (MaxInst != 1 && !FEXCore::Utils::WritePriorityMutex::IosUnpublishedCompileActive()) {\n"
     "        if (auto Block = Thread->LookupCache->FindBlock(Thread, GuestRIP)) {\n"
     "          return {.CompiledCode = {.BlockBegin = reinterpret_cast<uint8_t*>(Block), .EntryPoints = {{GuestRIP, reinterpret_cast<uint8_t*>(Block)}}},\n"
     "                  .DebugData = nullptr,\n"
     "                  .StartAddr = 0,\n"
     "                  .Length = 0,\n"
     "                  .NeedsAddGuestCodeRanges = false};\n"
     "        }\n"
     "      }\n"
     "      auto SilverspotDebugData = fextl::make_unique<FEXCore::Core::DebugData>();\n"
     "      Thread->CPUBackend->SilverspotBake(&SilverspotNative.Block, SilverspotNative.GuestBase);\n"
     "      auto SilverspotCode = Thread->CPUBackend->CompileCode(GuestRIP, SilverspotNative.Length, SilverspotNative.TotalInstructions == 1, nullptr,\n"
     "                                                            SilverspotDebugData.get(), false);\n"
     "      Thread->CPUBackend->SilverspotBake(nullptr, 0);\n"
     "      if (SilverspotCode.BlockBegin) {\n"
     "        Thread->FrontendDecoder->SilverspotRestoreBlockInfo(SilverspotNative.EntryPoints, SilverspotNative.CodePages, SilverspotNative.StartAddr,\n"
     "                                                            SilverspotNative.StartAddr + SilverspotNative.Length, SilverspotNative.TotalInstructions);\n"
     "        return {.CompiledCode = std::move(SilverspotCode),\n"
     "                .DebugData = std::move(SilverspotDebugData),\n"
     "                .StartAddr = SilverspotNative.StartAddr,\n"
     "                .Length = SilverspotNative.Length,\n"
     "                .NeedsAddGuestCodeRanges = true};\n"
     "      }\n"
     "    }\n"
     "  }\n\n"
     "  // Generate IR + Meta Info\n"),
    ("  auto CompiledCode = Thread->CPUBackend->CompileCode(GuestRIP, Length, TotalInstructions == 1, &*IRView, DebugData.get(), TFSet);\n",
     f"  const uint64_t SilverspotKeepBase = FEXCore::SilverspotIRCache::NativeKeepBase(Thread, GuestRIP, MaxInst); // {MARK}\n"
     "  Thread->CPUBackend->SilverspotKeep(SilverspotKeepBase);\n"
     "  auto CompiledCode = Thread->CPUBackend->CompileCode(GuestRIP, Length, TotalInstructions == 1, &*IRView, DebugData.get(), TFSet);\n"
     "  if (SilverspotKeepBase) {\n"
     "    FEXCore::SilverspotIRCache::NativeBlock SilverspotKept;\n"
     "    if (CompiledCode.BlockBegin && Thread->CPUBackend->SilverspotTakeKept(SilverspotKept)) {\n"
     "      FEXCore::SilverspotIRCache::NativeStore(Thread, SilverspotKept);\n"
     "    }\n"
     "  }\n"),
])
print("patch-fex-ios-nativecache: blocks kept and placed as ARM64 code with SILVERSPOT_FEX_NATIVECACHE (relocated; verify mode compares)")
