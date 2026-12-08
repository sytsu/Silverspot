#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): recorded code maps (roadmap C4c part 1). The translation cache writes each translated block's offset in
# its image (build/fex-ircache/SilverspotIRCache.cpp, SILVERSPOT_FEX_CODEMAP=1); silverspot-aot.exe reads them first
# (build/silverspot-aot/SilverspotCodeMap.h). Checks the two sides agree on the file's name and format, the reader and the merge on
# cases (compiled here), the PE time stamp the name needs, the switch, the checkpoint reset after an app update, and the delivery.
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + (("\n" + detail) if detail and not cond else ""))
    failures += 0 if cond else 1


fex = (R / "build/fex-ircache/SilverspotIRCache.cpp").read_text()
hdr = (R / "build/silverspot-aot/SilverspotCodeMap.h").read_text()
aot = (R / "build/silverspot-aot/silverspot-aot.cpp").read_text()
check('fextl::fmt::format("{}-{:08x}-{:08x}.ssmap", Base, Stamp, Size)' in fex and 'snprintf(Tail, sizeof(Tail), "-%08x-%08x.ssmap", TimeDateStamp, SizeOfImage)' in hdr,
      "both sides name a map <base>-<TimeDateStamp>-<SizeOfImage>.ssmap")
check("C = static_cast<char>(tolower(static_cast<unsigned char>(C)));" in fex and "std::tolower(static_cast<unsigned char>(C))" in hdr,
      "both lower-case the base name")
check("memcpy(&Stamp, Image + Nt + 8, 4);" in fex and "memcpy(&Size, Image + Nt + 24 + 56, 4);" in fex, "FEX reads TimeDateStamp and SizeOfImage from the image")
check("static const uint8_t Header[8] = {'S', 'S', 'M', 'P', 1, 0, 0, 0};" in fex and 'memcmp(Bytes.data(), "SSMP", 4) != 0 || Bytes[4] != 1' in hdr,
      "the same header, version 1")
check("uint32_t MapRva = 0;" in fex and "fwrite(&Rva, sizeof(Rva), 1, It->second)" in fex, "4-byte offsets")
check('getenv("SILVERSPOT_FEX_CODEMAP"); M && M[0] == \'1\' && !M[1] && CTX->Config.Is64BitMode() && !getenv("SILVERSPOT_AOT_AS")' in fex,
      "only with the switch, 64-bit games, never in silverspot-aot.exe")
st = fex[fex.index("\nvoid Store("):]
st = st[:st.index("\n}\n")]
check(st.index("Stores.fetch_add(1") < st.index("RecordMap(MapId, MapFile, MapRva)"), "a block is written down only once the cache kept it")
check(st.index("LookupExecutableFileSection(Thread, GuestRIP)") < st.index("std::lock_guard Guard(Lock);"), "the image lookup happens outside the cache's lock")
check("At >= MaxMapBytes" in fex and "constexpr long MaxMapBytes = 4l << 20;" in fex, "a map stops at 4 MB")
check('#include "SilverspotCodeMap.h"' in aot and "SilverspotCodeMap::Merge(R, M.Starts)" in aot and 'getenv("SILVERSPOT_FEX_IRCACHE")' in aot,
      "silverspot-aot.exe reads the maps from the cache's folder")
check(aot.index("SilverspotCodeMap::Merge(R, M.Starts)") < aot.index("uint64_t Total = 0;"), "before it counts the starts")
sm = (R / "build/silverspot-aot/SilverspotStaticMap.cpp").read_text()
check("M.TimeDateStamp = I.U32(Nt + 8);" in sm, "the static map reads TimeDateStamp")

cat = (R / "build/tools/gen-config-catalog.py").read_text()
gen = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check('"env.SILVERSPOT_FEX_CODEMAP"' in cat and 'key: "env.SILVERSPOT_FEX_CODEMAP"' in gen, "catalog switch, generated")
d = (R / "app/Madeira/SilverspotDefaults.swift").read_text()
check('setenv("SILVERSPOT_FEX_CODEMAP", "1", 1)' in d and 'unsetenv("SILVERSPOT_FEX_CODEMAP")' in d and "private static var codeMapByUs = false" in d,
      "experimental-speed sets it when no env line did")
a = (R / "app/Madeira/SilverspotAOT.swift").read_text()
check("resetAfterUpdate(plan.state)" in a and 'appendingPathComponent("aot-build.txt")' in a and 'appendingPathComponent("aot-checkpoint.txt")' in a,
      "another app build compiles every module again")
check("bash build/silverspot-aot/build.sh" in (R / ".github/workflows/silverspot-fex.yml").read_text(), "the FEX workflow compiles silverspot-aot.exe")
check("SilverspotCodeMap.h" in (R / "docs/silverspot/static-map.md").read_text(), "docs/silverspot/static-map.md has it")
check("SilverspotCodeMap.h" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
check("python3 tests/host/check-silverspot-code-maps.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs it")

cxx = shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")
if not cxx:
    print("SKIP the C++ run: no compiler")
else:
    harness = r'''
#include "SilverspotCodeMap.h"
#include "SilverspotStaticMap.h"
#include <cstdio>
#include <fstream>
#include <iterator>
static int Bad = 0;
static void Ok(bool C, const char* What) { printf("%s%s\n", C ? "ok   " : "FAIL ", What); Bad += !C; }
static std::vector<uint8_t> Map(std::initializer_list<uint32_t> V, bool Torn = false) {
  std::vector<uint8_t> B = {'S', 'S', 'M', 'P', 1, 0, 0, 0};
  for (uint32_t X : V) for (int i = 0; i < 4; ++i) B.push_back(uint8_t(X >> (8 * i)));
  if (Torn) { B.push_back(0x34); B.push_back(0x12); }
  return B;
}
int main(int, char** Argv) {
  using namespace SilverspotCodeMap;
  Ok(Name("Bin\\Game.EXE", 0x5f3a2b1c, 0x1a2000) == "game.exe-5f3a2b1c-001a2000.ssmap", "the name: base, lower case, two 8-digit hex");
  Ok(Name("c:/x/y/Lib.dll", 1, 2) == "lib.dll-00000001-00000002.ssmap", "either slash");
  auto R = Read(Map({0x3000, 0x1000, 0x3000, 0x100, 0x9000, 0x2000}, true), 0x8000);
  Ok((R == std::vector<uint32_t>{0x1000, 0x2000, 0x3000}), "read: sorted, unique, inside the image, past the headers, a torn tail dropped");
  Ok(Read({'S', 'S', 'M', 'X', 1, 0, 0, 0, 0, 0x10, 0, 0}, 0x8000).empty() && Read({'S', 'S', 'M', 'P', 2, 0, 0, 0, 0, 0x10, 0, 0}, 0x8000).empty()
     && Read({}, 0x8000).empty(), "another magic, another version, or nothing: no offsets");
  std::vector<uint32_t> Starts = {0x1000, 0x1500, 0x4000};
  const size_t New = Merge({0x1000, 0x2000, 0x3000}, Starts);
  Ok(New == 2 && (Starts == std::vector<uint32_t>{0x1000, 0x2000, 0x3000, 0x1500, 0x4000}), "merge: recorded first, then the static rest, no repeats");
  std::vector<uint32_t> Empty;
  Ok(Merge({0x10}, Empty) == 1 && Empty.size() == 1, "a module the static map found nothing in");
  std::ifstream F(Argv[1], std::ios::binary);
  std::vector<uint8_t> Pe((std::istreambuf_iterator<char>(F)), {});
  auto M = SilverspotStaticMap::Read("Game.exe", Pe);
  Ok(M.TimeDateStamp == 0x5f3a2b1cu && M.ImageSize == 0x2000u, "the static map reads TimeDateStamp and SizeOfImage");
  Ok(Name(M.Path, M.TimeDateStamp, M.ImageSize) == "game.exe-5f3a2b1c-00002000.ssmap", "so the module finds its map");
  return Bad ? 1 : 0;
}
'''
    with tempfile.TemporaryDirectory() as td:
        t = pathlib.Path(td)
        (t / "main.cpp").write_text(harness)
        # A minimal x64 image: headers, one .text section with a ret at its start.
        h = bytearray(0x400)
        h[0:2] = b"MZ"
        struct.pack_into("<I", h, 60, 0x80)
        h[0x80:0x84] = b"PE\0\0"
        struct.pack_into("<HHIIIHH", h, 0x84, 0x8664, 1, 0x5F3A2B1C, 0, 0, 240, 0x22)
        o = 0x98
        struct.pack_into("<H", h, o, 0x20B)
        struct.pack_into("<I", h, o + 16, 0x1000)
        struct.pack_into("<Q", h, o + 24, 0x140000000)
        struct.pack_into("<II", h, o + 32, 0x1000, 0x200)
        struct.pack_into("<II", h, o + 56, 0x2000, 0x400)
        struct.pack_into("<I", h, o + 108, 16)
        struct.pack_into("<8sIIIIIIHHI", h, o + 240, b".text", 0x1000, 0x1000, 0x1000, 0x400, 0, 0, 0, 0, 0x60000020)
        text = bytearray(0x1000)
        text[0] = 0xC3
        (t / "game.exe").write_bytes(bytes(h) + bytes(text))
        b = subprocess.run([cxx, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{R / 'build/silverspot-aot'}", str(t / "main.cpp"),
                            str(R / "build/silverspot-aot/SilverspotStaticMap.cpp"), "-o", str(t / "run")], capture_output=True, text=True)
        check(b.returncode == 0, "the reader builds with -Wall -Wextra -Werror", b.stderr[-2000:])
        if b.returncode == 0:
            r = subprocess.run([str(t / "run"), str(t / "game.exe")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the reader on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
