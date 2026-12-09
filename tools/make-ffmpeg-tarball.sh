#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): make build/ffmpeg/src/ffmpeg-<version>.tar.xz from upstream's tag, or check the tracked one.
#
# FFmpeg's release tarballs hold the files of the release tag without the .gitignore and .gitattributes files, plus a
# VERSION file with the version. ffmpeg.org's ffmpeg-7.1.5.tar.xz has exactly those files. This script makes a tarball the
# same way from a tag of https://github.com/FFmpeg/FFmpeg (upstream's mirror), for when ffmpeg.org cannot be reached.
#
#   tools/make-ffmpeg-tarball.sh 7.1.6 OUT_DIR     make OUT_DIR/ffmpeg-7.1.6.tar.xz (GNU tar and xz; prints its SHA-256)
#   tools/make-ffmpeg-tarball.sh --verify 7.1.6    check that the tracked tarball has the files of tag n7.1.6, no more, no less
#
# The xz bytes depend on the tar and xz versions, so a tarball made again can have another checksum. --verify compares the
# files, which is what matters. It needs network access to github.com.
set -euo pipefail

verify=0
if [ "${1:-}" = "--verify" ]; then
    verify=1
    shift
fi
version="${1:?usage: $0 [--verify] VERSION [OUT_DIR]}"
root="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "${work:?}"' EXIT

git -C "$work" init -q repo
git -C "$work/repo" fetch -q --depth=1 https://github.com/FFmpeg/FFmpeg.git "refs/tags/n$version:refs/tags/n$version"
mkdir -p "$work/tag"
git -C "$work/repo" archive --prefix="ffmpeg-$version/" "n$version" | tar -x -C "$work/tag"
find "$work/tag/ffmpeg-$version" -name .gitignore -delete
rm -f "$work/tag/ffmpeg-$version/.gitattributes"
printf '%s\n' "$version" > "$work/tag/ffmpeg-$version/VERSION"

if [ "$verify" = 1 ]; then
    tarball="$root/build/ffmpeg/src/ffmpeg-$version.tar.xz"
    mkdir -p "$work/tracked"
    tar -C "$work/tracked" -xJf "$tarball"
    if diff -r -q "$work/tag/ffmpeg-$version" "$work/tracked/ffmpeg-$version"; then
        echo "ok: $tarball has the files of tag n$version"
    else
        echo "$tarball differs from tag n$version" >&2
        exit 1
    fi
    exit 0
fi

out="${2:?usage: $0 VERSION OUT_DIR}"
mkdir -p "$out"
mtime="$(git -C "$work/repo" log -1 --format=%ct "n$version")"
tar -C "$work/tag" --sort=name --owner=0 --group=0 --numeric-owner --mtime="@$mtime" --format=gnu -cf - "ffmpeg-$version" |
    xz -6 -T1 > "$out/ffmpeg-$version.tar.xz"
sha256sum "$out/ffmpeg-$version.tar.xz"
