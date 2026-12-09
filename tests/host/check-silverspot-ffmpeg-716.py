#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): FFmpeg 7.1.6 instead of 7.1.5 (docs/silverspot/ffmpeg.md).
"""Checks that the FFmpeg the app links is 7.1.6 and that its tracked tarball is the release.

- build/ffmpeg/build.sh builds 7.1.6, SHA256SUMS has the tracked tarball's checksum, and 7.1.5's tarball is gone;
- the tarball has upstream's release layout: one ffmpeg-7.1.6/ folder, a VERSION file with 7.1.6, RELEASE with 7.1.6,
  no .gitignore or .gitattributes files;
- it holds upstream's 7.1.6 fixes for the code the app builds (vc1, mov, asf, demux, swresample, avutil);
- the tests and tools that build a host FFmpeg use the same tarball, and the notices name 7.1.6;
- tools/make-ffmpeg-tarball.sh exists and says how the tarball was made.
Without network access it does not compare the tarball with the tag; tools/make-ffmpeg-tarball.sh --verify 7.1.6 does.
"""
import hashlib
import re
import sys
import tarfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
failed = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failed.append(what)


src = root / "build/ffmpeg/src"
tarball = src / "ffmpeg-7.1.6.tar.xz"
build = (root / "build/ffmpeg/build.sh").read_text()
check(re.search(r"^FFMPEG_VERSION=7\.1\.6$", build, re.M) is not None, "build/ffmpeg/build.sh builds 7.1.6")
check(not (src / "ffmpeg-7.1.5.tar.xz").exists(), "7.1.5's tarball is gone")
check(tarball.exists(), "build/ffmpeg/src/ffmpeg-7.1.6.tar.xz is tracked")
sums = (src / "SHA256SUMS").read_text().split()
digest = hashlib.sha256(tarball.read_bytes()).hexdigest() if tarball.exists() else ""
check(sums == [digest, "ffmpeg-7.1.6.tar.xz"], "SHA256SUMS holds the tarball's checksum and nothing else")
check("Modified (Silverspot, 2026-12-09)" in build and "tools/make-ffmpeg-tarball.sh" in build
      and "not ffmpeg.org's" in build, "build/ffmpeg/build.sh says how the tarball was made")

wanted = {
    # vc1dec: every init_get_bits() return value is checked (2f82643), and the slice buffer is freed on failure (6204ff6)
    "libavcodec/vc1dec.c": ["ret = init_get_bits8(&gb, buf2, buf2_size);", "av_freep(&slices[n_slices].buf);"],
    # vc1 parser: unesc_index reset after a header with complete frames (0f1a046)
    "libavcodec/vc1_parser.c": ["vc1_extract_header(s, avctx, unesc_buffer, unesc_index);\n            unesc_index = 0;\n            break;"],
    # asf: image attachments read again (ceeb7f9)
    "libavformat/asfdec_f.c": ["value_len >= (INT_MAX - LEN) / 2"],
    # demux: no crash when avcodec_open2 fails (47686f8)
    "libavformat/demux.c": ["avcodec_find_decoder(sti->pub.codecpar->codec_id)"],
    # mov: corrected_dts saturates (9af9432); trun makes room by the index entry count (245e4b4)
    "libavformat/mov.c": ["corrected_dts = av_sat_add64(corrected_dts,",
                          "sizeof(*sc->ctts_data) * (sti->nb_index_entries - index_entry_pos)"],
}
files = {}
layout = {"dirs": set(), "git": [], "version": None, "release": None}
if tarball.exists():
    with tarfile.open(tarball, "r:xz") as t:
        for m in t:
            top = m.name.split("/", 1)[0]
            layout["dirs"].add(top)
            base = m.name.rsplit("/", 1)[-1]
            if base in (".gitignore", ".gitattributes"):
                layout["git"].append(m.name)
            rel = m.name.split("/", 1)[1] if "/" in m.name else ""
            if rel in ("VERSION", "RELEASE"):
                layout[rel.lower()] = t.extractfile(m).read().decode()
            if rel in wanted:
                files[rel] = t.extractfile(m).read().decode("utf-8", "replace")
check(layout["dirs"] == {"ffmpeg-7.1.6"}, "the tarball holds one ffmpeg-7.1.6/ folder")
check(layout["version"] == "7.1.6\n" and layout["release"] == "7.1.6\n", "VERSION and RELEASE say 7.1.6")
check(not layout["git"], "no .gitignore or .gitattributes files, as in upstream's release tarballs")
for rel, needles in wanted.items():
    text = files.get(rel, "")
    check(all(n in text for n in needles), f"{rel} has upstream's 7.1.6 fixes")

users = ["tests/host/check-wg-parser.py", "tests/host/check-wma-decoder.py", "tests/host/check-wmv-asf.py",
         "tests/host/check-vproc.py", "tools/gen-video-test-clips.sh", "build/ntdll-unix/winegstreamer_unixlib_ios.c"]
for rel in users:
    text = (root / rel).read_text()
    check("7.1.6" in text and "7.1.5" not in text, f"{rel} uses 7.1.6")
for rel in ["THIRD-PARTY-NOTICES.md", "app/Madeira/legal/THIRD-PARTY-NOTICES.md"]:
    text = (root / rel).read_text()
    check("| **FFmpeg** 7.1.6 —" in text and "ffmpeg-7.1.6.tar.xz" in text and digest in text
          and "de668509caf9" not in text, f"{rel} names FFmpeg 7.1.6 and its checksum")
check("FFmpeg 7.1.6 (" in (root / "app/Madeira/licenses/THIRD-PARTY-NOTICES.txt").read_text(),
      "app/Madeira/licenses/THIRD-PARTY-NOTICES.txt names FFmpeg 7.1.6")

maker = (root / "tools/make-ffmpeg-tarball.sh").read_text()
check("--verify" in maker and ".gitattributes" in maker and "VERSION" in maker, "tools/make-ffmpeg-tarball.sh makes and checks it")
doc = (root / "docs/silverspot/ffmpeg.md").read_text()
check("7.1.6" in doc and "## Limits" in doc, "docs/silverspot/ffmpeg.md")
check("FFmpeg 7.1.6" in (root / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md")

if failed:
    print(f"{len(failed)} check(s) failed")
    sys.exit(1)
print("all good")
