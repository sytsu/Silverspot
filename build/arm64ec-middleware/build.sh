#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): ARM64EC builds of open-source libraries games ship as x64 DLLs (roadmap N2). The wineserver maps one of
# these in place of a game's copy when build/wineserver/dll_compat.c finds it covers the copy (same name, same major version, no older,
# every export), so the library runs as native ARM64 code inside the x64 game. Nothing a game ships is changed on disk.
#
#   build/arm64ec-middleware/build.sh            -> app/Madeira/compat/arm64ec/<dll> + manifest.txt, licenses in app/Madeira/licenses
#
# LLVM_MINGW_BIN: llvm-mingw's bin folder (it needs the arm64ec-w64-mingw32 target). MW_SRC: where sources are cloned (cached by CI).
#
# Under ARM64EC clang defines __x86_64__ and __amd64__ (the data model is x64's), so every source here takes its x86 paths (inline
# x86 assembly, cpuid, SSE intrinsics) unless told otherwise. unguard() rewrites each "defined(__x86_64__)"-style test in a library's
# own sources to also require !defined(__arm64ec__), so it takes its portable C path instead. The toolchain's own headers are left as
# they are (they need __x86_64__ for the x64 data model).
set -euo pipefail
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="${MW_SRC:-$R/toolchains/arm64ec-middleware-src}"
OUT="$R/app/Madeira/compat/arm64ec"
LIC="$R/app/Madeira/licenses"
export PATH="${LLVM_MINGW_BIN:-$R/toolchains/llvm-mingw-20260421-ucrt-macos-universal/bin}:$PATH"
CC_EC=arm64ec-w64-mingw32-clang
command -v "$CC_EC" >/dev/null || { echo "build/arm64ec-middleware: $CC_EC is not on PATH (LLVM_MINGW_BIN)" >&2; exit 1; }
JOBS="${MW_JOBS:-$( (nproc || sysctl -n hw.ncpu) 2>/dev/null || echo 4)}"

# name, git URL, tag. Pinned: a new version is a deliberate change here (and in the manifest the wineserver reads).
SDL2_TAG=release-2.30.9
OPENAL_TAG=1.24.1
FAUDIO_TAG=24.11
ZLIB_TAG=v1.3.1

staging="$(mktemp -d "${TMPDIR:-/tmp}/silverspot-mw.XXXXXXXX")"
trap 'rm -rf "$staging"' EXIT
mkdir -p "$SRC" "$OUT" "$LIC"

fetch() {   # fetch <dir> <url> <tag>: a clean copy of the tag in $staging/<dir>
    local dir="$1" url="$2" tag="$3"
    if [ ! -d "$SRC/$dir/.git" ] || [ "$(git -C "$SRC/$dir" describe --tags --exact-match 2>/dev/null)" != "$tag" ]; then
        rm -rf "${SRC:?}/$dir"
        git -c advice.detachedHead=false clone -q --depth 1 --branch "$tag" "$url" "$SRC/$dir"
    fi
    rm -rf "${staging:?}/$dir"
    cp -R "$SRC/$dir" "$staging/$dir"
    rm -rf "$staging/$dir/.git"
}

unguard() {   # unguard <dir>: x86-only tests in the library's sources exclude ARM64EC
    find "$1" -type f \( -name '*.c' -o -name '*.h' -o -name '*.cpp' -o -name '*.hpp' -o -name '*.inl' \) -print0 |
        xargs -0 perl -pi -e '
            s/defined\s*\(\s*(__x86_64__|__x86_64|__amd64__|__amd64|_M_X64|_M_AMD64)\s*\)/(defined($1) \&\& !defined(__arm64ec__))/g;
            s/defined\s+(__x86_64__|__x86_64|__amd64__|__amd64|_M_X64|_M_AMD64)\b/(defined($1) \&\& !defined(__arm64ec__))/g;
            s/^(\s*)#\s*ifdef\s+(__x86_64__|__x86_64|__amd64__|__amd64|_M_X64|_M_AMD64)\b/$1#if defined($2) \&\& !defined(__arm64ec__)/;
            s/^(\s*)#\s*ifndef\s+(__x86_64__|__x86_64|__amd64__|__amd64|_M_X64|_M_AMD64)\b/$1#if !(defined($2) \&\& !defined(__arm64ec__))/;'
}

cat > "$staging/arm64ec.cmake" <<EOF
set(CMAKE_SYSTEM_NAME Windows)
set(CMAKE_SYSTEM_PROCESSOR ARM64)
set(CMAKE_C_COMPILER arm64ec-w64-mingw32-clang)
set(CMAKE_CXX_COMPILER arm64ec-w64-mingw32-clang++)
set(CMAKE_RC_COMPILER arm64ec-w64-mingw32-windres)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_SHARED_LIBRARY_PREFIX "")
set(CMAKE_IMPORT_LIBRARY_PREFIX "")
EOF

# -static: libc++ and libunwind go inside each DLL (OpenAL Soft is C++); the C runtime stays Windows' (api-ms-win-crt, Wine's builtin).
cmake_build() {   # cmake_build <dir> <options...>: configure and build in $staging/<dir>-b
    local dir="$1"; shift
    # Silverspot (2026-12-11): CMAKE_POLICY_VERSION_MINIMUM because FAudio 24.11 asks for CMake 2.8.12 and CMake 4 refuses anything
    # below 3.5 (the first whole IPA build shipped none of these DLLs for it). The libraries that ask for more are not changed by it.
    cmake -S "$staging/$dir" -B "$staging/$dir-b" -G Ninja -DCMAKE_TOOLCHAIN_FILE="$staging/arm64ec.cmake" -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DCMAKE_INSTALL_PREFIX="$staging/prefix" -DBUILD_SHARED_LIBS=ON -DCMAKE_SHARED_LINKER_FLAGS=-static "$@" >"$staging/$dir.cfg.log" 2>&1 ||
        { tail -40 "$staging/$dir.cfg.log" >&2; return 1; }
    cmake --build "$staging/$dir-b" -j "$JOBS" >"$staging/$dir.build.log" 2>&1 || { grep -m5 -A5 'error' "$staging/$dir.build.log" >&2; return 1; }
    cmake --install "$staging/$dir-b" >/dev/null
}

manifest=()
ship() {   # ship <built dll> <name games use> <version> [<other name games use>...]: strip into $OUT, one manifest line per name
    local built="$1" file="$2" version="$3"; shift 3
    arm64ec-w64-mingw32-strip -o "$OUT/$file" "$built"
    manifest+=("$file $file $version")
    for alias in "$@"; do manifest+=("$alias $file $version"); done
}

# zlib (zlib licence): zlib1.dll, as zlib's own Windows build names it.
fetch zlib https://github.com/madler/zlib "$ZLIB_TAG"
unguard "$staging/zlib"
make -C "$staging/zlib" -f win32/Makefile.gcc -j"$JOBS" PREFIX=arm64ec-w64-mingw32- SHAREDLIB=zlib1.dll zlib1.dll >"$staging/zlib.build.log" 2>&1 ||
    { tail -20 "$staging/zlib.build.log" >&2; exit 1; }
ship "$staging/zlib/zlib1.dll" zlib1.dll 1.3.1
cp "$staging/zlib/LICENSE" "$LIC/zlib-Zlib.txt"

# SDL2 (zlib licence).
fetch SDL2 https://github.com/libsdl-org/SDL "$SDL2_TAG"
unguard "$staging/SDL2"
cmake_build SDL2 -DSDL_STATIC=OFF -DSDL_TEST=OFF -DSDL_ASSEMBLY=OFF
ship "$staging/SDL2-b/SDL2.dll" SDL2.dll 2.30.9
cp "$staging/SDL2/LICENSE.txt" "$LIC/SDL2-Zlib.txt"

# OpenAL Soft (LGPL-2.1-or-later): OpenAL32.dll, which games also ship as soft_oal.dll.
fetch openal-soft https://github.com/kcat/openal-soft "$OPENAL_TAG"
unguard "$staging/openal-soft"
cmake_build openal-soft -DALSOFT_UTILS=OFF -DALSOFT_EXAMPLES=OFF -DALSOFT_TESTS=OFF -DALSOFT_INSTALL_CONFIG=OFF -DALSOFT_INSTALL_HRTF_DATA=OFF \
    -DALSOFT_INSTALL_AMBDEC_PRESETS=OFF -DALSOFT_CPUEXT_SSE=OFF -DALSOFT_CPUEXT_SSE2=OFF -DALSOFT_CPUEXT_SSE3=OFF -DALSOFT_CPUEXT_SSE4_1=OFF \
    -DALSOFT_CPUEXT_NEON=OFF -DALSOFT_REQUIRE_SSE=OFF -DALSOFT_REQUIRE_SSE2=OFF -DALSOFT_ENABLE_SSE2_CODEGEN=OFF -DALSOFT_BACKEND_PIPEWIRE=OFF \
    -DALSOFT_BACKEND_PULSEAUDIO=OFF -DALSOFT_BACKEND_JACK=OFF -DALSOFT_BACKEND_PORTAUDIO=OFF -DALSOFT_BACKEND_SDL2=OFF -DALSOFT_BACKEND_WAVE=OFF
ship "$staging/openal-soft-b/OpenAL32.dll" OpenAL32.dll 1.24.1 soft_oal.dll
cp "$staging/openal-soft/COPYING" "$LIC/OpenAL-Soft-LGPL-2.1.txt"

# FAudio (zlib licence), on the SDL2 above.
fetch FAudio https://github.com/FNA-XNA/FAudio "$FAUDIO_TAG"
unguard "$staging/FAudio"
cmake_build FAudio -DBUILD_SDL3=OFF -DSDL2_DIR="$staging/prefix/lib/cmake/SDL2" -DCMAKE_PREFIX_PATH="$staging/prefix"
ship "$staging/FAudio-b/FAudio.dll" FAudio.dll 24.11.0
cp "$staging/FAudio/LICENSE" "$LIC/FAudio-Zlib.txt"

# Each library imports only Windows' own DLLs, the C runtime and the libraries built here (FAudio: SDL2.dll).
for dll in "$OUT"/*.dll; do
    imports="$(llvm-readobj --coff-imports "$dll" | sed -n 's/^ *Name: \(.*\.dll\)$/\1/Ip' | sort -u)"
    for i in $imports; do
        case "$(printf '%s' "$i" | tr '[:upper:]' '[:lower:]')" in
            kernel32.dll|user32.dll|gdi32.dll|advapi32.dll|ole32.dll|oleaut32.dll|shell32.dll|imm32.dll|setupapi.dll|version.dll|winmm.dll|\
            hid.dll|dinput8.dll|xinput1_4.dll|ucrtbase.dll|msvcrt.dll|api-ms-win-*|sdl2.dll|avrt.dll|uuid.dll|cfgmgr32.dll|dsound.dll|mmdevapi.dll) ;;
            *) echo "build/arm64ec-middleware: $(basename "$dll") imports $i, which nothing provides" >&2; exit 1 ;;
        esac
    done
    machine="$(od -An -tx2 -j "$(( $(od -An -tu4 -j60 -N4 "$dll") + 4 ))" -N2 "$dll" | tr -d ' ')"
    loadcfg="$(llvm-readobj --coff-load-config "$dll")"   # (not piped into grep -q: pipefail and SIGPIPE)
    [ "$machine" = 8664 ] && [[ "$loadcfg" == *CHPEMetadataPointer* ]] ||
        { echo "build/arm64ec-middleware: $(basename "$dll") is not an ARM64EC image" >&2; exit 1; }
done

{
    echo "# Silverspot (roadmap N2): <name a game's DLL exports under> <file here> <version>. Written by build/arm64ec-middleware/build.sh."
    printf '%s\n' "${manifest[@]}"
} > "$OUT/manifest.txt"
echo "build/arm64ec-middleware: $(ls "$OUT"/*.dll | wc -l | tr -d ' ') ARM64EC libraries in $OUT"
