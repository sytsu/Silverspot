#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-01): the Vulkan backend's Direct3D DLLs, as Playport builds them (playportdev/playport build/stages/vulkan-pe.sh):
# DXVK (Direct3D 8 to 11) and vkd3d-proton (Direct3D 12) for arm64ec-windows, the architecture an x86-64 game's DLLs load as under
# Wine ARM64EC, and DXVK's Direct3D 9 to 11 for i386-windows (32-bit games through winevulkan's WoW64 side). Both at Playport's pins
# with Playport's patches (patches/ here; DXVK is zlib-licensed, vkd3d-proton LGPL-2.1, and the patches keep those licences). The DLLs
# go to OUT/{arm64ec,i386}-windows, debug info stripped; the app links them over DXMT's when a game's file says d3d = dxvk
# (SilverspotD3D.m). Linux or macOS with llvm-mingw, meson, ninja and glslangValidator.
#
#   MINGW=<llvm-mingw>/bin build/silverspot-vulkan-pe/build.sh WORK OUT
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(realpath -m "$1"); OUT=$(realpath -m "$2")
MINGW=${MINGW:?MINGW names the bin folder of llvm-mingw}
JOBS=${JOBS:-$(nproc 2>/dev/null || sysctl -n hw.ncpu)}
DXVK_PIN=e5ffd0fe5e5d62e68b2831d1285b51e61bb454d8         # Playport's pins.lock (2026-12-01)
VKD3D_PIN=31d1f89ca5b3f2fd3b6f025c8e6f73ed3eaa852b
mkdir -p "$WORK" "$OUT"

fetch() {   # fetch URL REV DIR SERIES
    local url=$1 rev=$2 dir=$3 series=$4
    rm -rf "$dir"; git init -q "$dir"
    git -C "$dir" fetch -q --depth 1 "$url" "$rev"
    git -c advice.detachedHead=false -C "$dir" checkout -q FETCH_HEAD
    git -C "$dir" submodule update -q --init --recursive --depth 1
    for p in "$HERE/patches/$series"/*.patch; do
        git -C "$dir" -c user.name=Silverspot -c user.email=silverspot@localhost am -q -3 "$p" \
            || { echo "::error::$series: $(basename "$p") does not apply"; exit 1; }
    done
    echo "$series $rev + $(ls "$HERE/patches/$series"/*.patch | wc -l | tr -d ' ') patches"
}

cross() {   # cross ARCH: the meson cross file
    local arch=$1 family=aarch64
    [ "$arch" = i686 ] && family=x86
    cat > "$WORK/cross-$arch.txt" <<EOT
[binaries]
c = '$MINGW/$arch-w64-mingw32-clang'
cpp = '$MINGW/$arch-w64-mingw32-clang++'
ar = '$MINGW/llvm-ar'
strip = '$MINGW/llvm-strip'
windres = '$MINGW/$arch-w64-mingw32-windres'
widl = '$MINGW/$arch-w64-mingw32-widl'

[built-in options]
c_link_args = ['-Wl,--no-insert-timestamp']
cpp_link_args = ['-Wl,--no-insert-timestamp']

[properties]
needs_exe_wrapper = true

[host_machine]
system = 'windows'
cpu_family = '$family'
cpu = '$family'
endian = 'little'
EOT
}

put() {     # put DLL DIR
    mkdir -p "$OUT/$2"
    "$MINGW/llvm-strip" --strip-debug -o "$OUT/$2/$(basename "$1")" "$1"
}

build() {   # build SRC BUILD ARCH MESON-OPTIONS...
    local src=$1 b=$2 arch=$3; shift 3
    cross "$arch"
    rm -rf "$b"
    (cd "$src" && PATH="$MINGW:$PATH" meson setup --cross-file "$WORK/cross-$arch.txt" --buildtype release "$@" "$b") > "$b.meson.log" 2>&1 \
        || { tail -40 "$b.meson.log"; exit 1; }
    PATH="$MINGW:$PATH" ninja -C "$b" -j "$JOBS" > "$b.ninja.log" 2>&1 || { grep -B2 -A8 -m5 "error" "$b.ninja.log"; tail -20 "$b.ninja.log"; exit 1; }
}

fetch https://github.com/doitsujin/dxvk.git "$DXVK_PIN" "$WORK/dxvk" dxvk
fetch https://github.com/HansKristian-Work/vkd3d-proton.git "$VKD3D_PIN" "$WORK/vkd3d-proton" vkd3d-proton

build "$WORK/dxvk" "$WORK/build-dxvk" arm64ec -Dbuild_id=false
for f in d3d8/d3d8.dll d3d9/d3d9.dll d3d10/d3d10core.dll d3d11/d3d11.dll dxgi/dxgi.dll; do put "$WORK/build-dxvk/src/$f" arm64ec-windows; done

build "$WORK/dxvk" "$WORK/build-dxvk32" i686 -Dbuild_id=false -Denable_d3d8=false
for f in d3d9/d3d9.dll d3d10/d3d10core.dll d3d11/d3d11.dll dxgi/dxgi.dll; do put "$WORK/build-dxvk32/src/$f" i386-windows; done

build "$WORK/vkd3d-proton" "$WORK/build-vkd3d" arm64ec -Denable_tests=false -Denable_extras=false
for f in d3d12/d3d12.dll d3d12core/d3d12core.dll; do put "$WORK/build-vkd3d/libs/$f" arm64ec-windows; done

cat > "$OUT/VERSIONS" <<EOT
dxvk $DXVK_PIN + Playport's $(ls "$HERE"/patches/dxvk/*.patch | wc -l | tr -d ' ') patches
vkd3d-proton $VKD3D_PIN + Playport's $(ls "$HERE"/patches/vkd3d-proton/*.patch | wc -l | tr -d ' ') patches
EOT
(cd "$OUT" && find . -name '*.dll' | sort | xargs sha256sum 2>/dev/null || find . -name '*.dll' | sort | xargs shasum -a 256)
