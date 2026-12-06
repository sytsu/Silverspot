#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): what silverspot-aot.exe (roadmap C4b, build/silverspot-aot/) needs from the ARM64EC FEX module.
#
# 1. An export, SilverspotCompileFromMap(ModuleBase, Rvas, Count, Budget): every start of a mapped x64 image goes through
#    CompileRIP (CompileBlock: the path a game's own lookup miss takes), so the translation cache and its native tier keep the
#    blocks exactly as they would during play. Nothing runs; nothing is published that the game would not compile itself.
# 2. In silverspot-aot.exe only, SILVERSPOT_AOT_AS names the game's executable: FEX loads that game's configuration (and the
#    per-executable switches that read ExecutableName), so the blocks land in the same cache bucket the game reads.
# Apply to the temporary build copy (tools/build-xtajit64.sh restores Module.cpp and libarm64ecfex.def); refuses when an anchor is
# missing; idempotent. Usage: patch-fex-ios-aot.py <FEX checkout>
import pathlib
import sys

MARK = "silverspot-aot-v1"
fex = pathlib.Path(sys.argv[1])


def edit(path, pairs):
    text = path.read_text()
    if MARK in text:
        return
    for anchor, new in pairs:
        n = text.count(anchor)
        if n != 1:
            sys.exit(f"patch-fex-ios-aot: {path.name}: anchor found {n} times: {anchor[:70]!r}")
        text = text.replace(anchor, new, 1)
    path.write_text(text)


edit(fex / "Source/Windows/ARM64EC/Module.cpp", [
    ("  const auto ExecutableName = FEX::Windows::BaseName(FEX::Windows::GetExecutableFilePath());\n",
     f"  // {MARK}: silverspot-aot.exe compiles for a game, with that game's configuration (SILVERSPOT_AOT_AS, its executable's name).\n"
     "  const auto SilverspotRealName = FEX::Windows::BaseName(FEX::Windows::GetExecutableFilePath());\n"
     "  const char* SilverspotAotAs = getenv(\"SILVERSPOT_AOT_AS\");\n"
     "  const bool SilverspotAot = _stricmp(fextl::string {SilverspotRealName}.c_str(), \"silverspot-aot.exe\") == 0;\n"
     "  const std::string_view ExecutableName = SilverspotAot && SilverspotAotAs && *SilverspotAotAs ? std::string_view {SilverspotAotAs}\n"
     "                                                                                               : SilverspotRealName;\n"
     "  if (SilverspotAot) {\n"
     "    LogMan::Msg::IFmt(\"[aot] {}: configuration of {}\", MARK_PLACEHOLDER, ExecutableName);\n"
     "  }\n".replace("MARK_PLACEHOLDER", f'"{MARK}"')),
    ("void UpdateProcessorInformation(SYSTEM_CPU_INFORMATION* Info) {\n  CPUFeatures->UpdateInformation(Info);\n}\n",
     "void UpdateProcessorInformation(SYSTEM_CPU_INFORMATION* Info) {\n  CPUFeatures->UpdateInformation(Info);\n}\n\n"
     f"// {MARK} (roadmap C4b): silverspot-aot.exe maps an x64 image (SEC_IMAGE, so the image trackers know it) and hands its block\n"
     "// starts here, a slice per worker thread. Each start is compiled as a lookup miss would compile it; the translation cache keeps\n"
     "// it (a start kept already is found, not compiled again). Returns how many starts were handled; stops at Budget.\n"
     "extern \"C\" uint64_t SilverspotCompileFromMap(uint64_t ModuleBase, const uint32_t* Rvas, uint64_t Count, uint64_t Budget) {\n"
     "  auto* Thread = GetCPUArea().ThreadState();\n"
     "  if (!CTX || !Thread || !Rvas || !ModuleBase) {\n"
     "    return 0;\n"
     "  }\n"
     "  uint64_t Done = 0;\n"
     "  for (uint64_t i = 0; i < Count && Done < Budget; ++i) {\n"
     "    CTX->CompileRIP(Thread, ModuleBase + Rvas[i]);\n"
     "    ++Done;\n"
     "  }\n"
     "  return Done;\n"
     "}\n"),
])
edit(fex / "Source/Windows/ARM64EC/libarm64ecfex.def", [
    ("  ResetToConsistentState\n", f"  ResetToConsistentState\n  ; {MARK}: roadmap C4b, silverspot-aot.exe\n  SilverspotCompileFromMap\n"),
])
print("patch-fex-ios-aot: SilverspotCompileFromMap exported; silverspot-aot.exe loads the named game's configuration")
