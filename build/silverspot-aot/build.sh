#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): builds silverspot-aot.exe (roadmap C4b), Prepare's ahead-of-time compiler, with llvm-mingw's ARM64EC target
# into app/Madeira/arm64ec-windows/ (linked into the prefix's system32 like the rest of that folder). Refuses to ship a file that is
# not an ARM64EC console program importing only system DLLs.
set -euo pipefail
R="$(cd "$(dirname "$0")/../.." && pwd)"
MINGW="${MINGW:-$R/toolchains/llvm-mingw-20260421-ucrt-macos-universal/bin}"
OUT="$R/app/Madeira/arm64ec-windows/silverspot-aot.exe"
"$MINGW/arm64ec-w64-mingw32-clang++" -std=c++17 -O2 -Wall -Wextra -Werror -I"$R/build/silverspot-aot" \
  "$R/build/silverspot-aot/silverspot-aot.cpp" "$R/build/silverspot-aot/SilverspotStaticMap.cpp" -static -s -o "$OUT.tmp"
python3 - "$OUT.tmp" <<'PY'
import struct, sys
d = open(sys.argv[1], "rb").read()
o = struct.unpack_from("<I", d, 60)[0]
machine, = struct.unpack_from("<H", d, o + 4)
opt = o + 24
assert struct.unpack_from("<H", d, opt)[0] == 0x20B, "not PE32+"
assert struct.unpack_from("<H", d, opt + 68)[0] == 3, "not a console program"
nsec, optsize = struct.unpack_from("<H", d, o + 6)[0], struct.unpack_from("<H", d, o + 20)[0]
secs = [struct.unpack_from("<IIII", d, opt + optsize + 40 * i + 8) for i in range(nsec)]
def off(rva):
    for vs, va, rs, rp in secs:
        if va <= rva < va + max(vs, rs):
            return rp + rva - va
    raise SystemExit(f"rva {rva:#x} outside sections")
lc_rva, = struct.unpack_from("<I", d, opt + 112 + 8 * 10)
chpe = struct.unpack_from("<Q", d, off(lc_rva) + 0xC8)[0] if lc_rva else 0
assert machine == 0x8664 and chpe, f"not ARM64EC (machine {machine:#x}, CHPE {chpe:#x})"
imp_rva, = struct.unpack_from("<I", d, opt + 112 + 8)
names, i = [], 0
while True:
    name_rva, = struct.unpack_from("<I", d, off(imp_rva) + 20 * i + 12)
    if not name_rva:
        break
    n = d[off(name_rva):].split(b"\0", 1)[0].decode().lower()
    names.append(n)
    i += 1
bad = [n for n in names if not (n.startswith("api-ms-win-crt-") or n in ("kernel32.dll", "shell32.dll"))]
assert not bad, f"unexpected imports: {bad}"
print(f"silverspot-aot.exe: ARM64EC console program, {len(d) // 1024} KB, imports {', '.join(names)}")
PY
mv "$OUT.tmp" "$OUT"
