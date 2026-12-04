#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): build DXMT's NGX (dxmt/src/nvngx) plus Silverspot's Direct3D 12 half as _nvngx.dll for arm64ec (brief G1).
#
# DXMT's DLSS Super Resolution on MetalFX's temporal scaler: the Direct3D 11 half is DXMT's nvngx.cpp (a patched copy,
# tools/patch-dxmt-nvngx.py), the Direct3D 12 half build/silverspot-nvngx/nvngx_d3d12.cpp, which records into madeira-d3d12
# (MadeiraD3D12TemporalScale). A game's NGX library loads _nvngx.dll from the folder DXMT's dxgi.dll registers under NGXCore (only with
# DXMT_ENABLE_NVEXT=1); Wine finds it among the builtin DLLs. Shipped as _nvngx.dll and nvngx.dll. The DLL refuses to load unless the
# NVIDIA extension is on (its DllMain), so it does nothing for a game without dlss-metalfx = 1 (SilverspotDLSS.swift).
# Linked like tools/build-dxmt-nvapi.sh: import libraries derived from the shipped winemetal.dll and dxgi.dll. Run from the repository root.
set -eu
R="$(pwd)"
MINGW="${MINGW:-$R/toolchains/llvm-mingw-20260421-ucrt-macos-universal/bin}"
D="$R/dxmt"
U="$D/src/util"
SHIP="$R/app/Madeira/arm64ec-windows"
OUT="$R/build/dxmt-nvngx"
mkdir -p "$OUT"

[ -f "$D/src/nvngx/nvngx.cpp" ] || { echo "::error::dxmt/src/nvngx is not checked out"; exit 1; }

for dll in winemetal dxgi; do
    { echo "LIBRARY $dll.dll"; echo "EXPORTS"
      "$MINGW/llvm-readobj" --coff-exports "$SHIP/$dll.dll" | awk '$1 == "Name:" { print $2 }' | sort -u; } > "$OUT/$dll.def"
    "$MINGW/llvm-dlltool" -m arm64ec -d "$OUT/$dll.def" -l "$OUT/lib$dll.a"
done

cp "$D/src/nvngx/nvngx.cpp" "$OUT/nvngx.cpp"
python3 "$R/tools/patch-dxmt-nvngx.py" "$OUT/nvngx.cpp"

"$MINGW/arm64ec-w64-mingw32-clang++" -std=c++20 -O2 -shared -o "$OUT/_nvngx.dll" \
    "$OUT/nvngx.cpp" "$R/build/silverspot-nvngx/nvngx_d3d12.cpp" \
    "$U/util_env.cpp" "$U/util_string.cpp" "$U/util_futex.cpp" "$U/thread.cpp" \
    "$U/com/com_guid.cpp" "$U/com/com_private_data.cpp" "$U/config/config.cpp" "$U/log/log.cpp" \
    -I"$D/include" -I"$D/libs" -I"$U" -I"$D/src/winemetal" -I"$D/src/nvngx" -I"$D/src/d3d11" -I"$D/src/dxgi" \
    -DNOMINMAX -D_WIN32_WINNT=0xa00 -DDXMT_IOS=1 -DDXMT_PAGE_SIZE=4096 -fblocks \
    -Wno-microsoft-exception-spec \
    -L"$OUT" -lwinemetal -ldxgi -lntdll -static -Wl,--file-alignment=4096 \
    2> "$OUT/nvngx.err" || { grep -m 20 "error" "$OUT/nvngx.err"; exit 1; }
"$MINGW/llvm-strip" --strip-debug "$OUT/_nvngx.dll"

for name in NVSDK_NGX_D3D11_EvaluateFeature NVSDK_NGX_D3D12_EvaluateFeature NVSDK_NGX_D3D12_CreateFeature NVSDK_NGX_D3D12_Init_with_ProjectID; do
    "$MINGW/llvm-readobj" --coff-exports "$OUT/_nvngx.dll" | grep -q "Name: $name\$" \
        || { echo "::error::_nvngx.dll lacks $name"; exit 1; }
done
cp "$OUT/_nvngx.dll" "$SHIP/_nvngx.dll"
cp "$OUT/_nvngx.dll" "$SHIP/nvngx.dll"
echo "::notice::_nvngx.dll built from dxmt/src/nvngx + build/silverspot-nvngx ($(wc -c < "$OUT/_nvngx.dll" | tr -d ' ') bytes) and shipped as _nvngx.dll and nvngx.dll"
