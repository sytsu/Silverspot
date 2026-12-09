#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): the newer libpng, libtiff, zlib, mpg123, Little CMS and FAudio that upstream Wine imported since 11.4.
r"""Brings six libraries Wine bundles under libs/ to the releases upstream Wine imported after 11.4 (docs/silverspot/wine-libs.md).

The pinned Wine (BCD's fork of 11.4) has the same libs/png, libs/tiff, libs/zlib, libs/mpg123, libs/lcms2 and libs/faudio as
upstream's wine-11.4. Upstream replaced them since with newer releases ("<lib>: Import upstream release ..."). Each diff in tools/wine-libs/ is
`git diff wine-11.4 <upstream> -- libs/<lib>` of upstream Wine, so it holds only those imports (and, for FAudio, two fixes Wine
made in its copy): library code as the library's own release has it, with Wine's build glue. No file outside libs/<lib> changes, and no file is added or removed.

  libpng 1.6.54 -> 1.6.59   windowscodecs (PNG), user32 (PNG icons)
  libtiff 4.7.1 -> 4.7.2    windowscodecs (TIFF)
  zlib 1.3.1 -> 1.4         cabinet, dbghelp, opcservices, wininet, and libpng/libtiff
  mpg123 1.33.0 -> 1.33.7   l3codeca.acm (the MP3 ACM codec), mp3dmod (the MP3 DMO)
  lcms2 2.17 -> 2.20        mscms (colour management)
  FAudio 26.02 -> 26.10     xaudio2_0 to xaudio2_9, x3daudio1_*, xapofx1_*, xactengine (XAudio2: most games' sound)

Each library goes in on its own, with `git apply` run in the Wine tree: a diff that does not apply leaves that library as it is, with a
warning, and the others still go in. A library whose diff applies in reverse is already in. The SHA-256 of each diff is checked first,
so this script (which the i386 farm's cache key hashes) changes whenever a diff does.

Usage: tools/patch-wine-bundled-libs.py WINE_DIR [--verify]
  --verify  only report what would happen; change nothing (exit 1 if a library would be left out)
"""
import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIBS = [
    # (library, diff in tools/wine-libs/, its SHA-256, the version line the new release has)
    ("png", "png-1.6.54-to-1.6.59.diff", "9bb365bf16a7d2bab387e0ef37f1826843347add56375b9ce89144075cde0fce",
     ("libs/png/png.h", '#define PNG_LIBPNG_VER_STRING "1.6.59"')),
    ("tiff", "tiff-4.7.1-to-4.7.2.diff", "79224c2a60289413b56594dad9c9cf5d4eaca744abda2d9524e2d7a298ed3884",
     ("libs/tiff/libtiff/tiffvers.h", '"LIBTIFF, Version 4.7.2')),
    ("zlib", "zlib-1.3.1-to-1.4.diff", "158d54e3efc5b7d34989132f6019e95c42cfa2f1602f612265ac03d5b08748ab",
     ("libs/zlib/zlib.h", '#define ZLIB_VERSION "1.4"')),
    ("mpg123", "mpg123-1.33.0-to-1.33.7.diff", "db52b7141d094646b9c5fa33725b075c26a88c81351ac85692ca62048c07175e",
     ("libs/mpg123/src/version.h", "#define MPG123_PATCH 7")),
    ("lcms2", "lcms2-2.17-to-2.20.diff", "80d580f0dff8dbae377eb95b27d22a61c2342196500222c524ad842a1a464efc",
     ("libs/lcms2/include/lcms2.h", "#define LCMS_VERSION        2200")),
    ("faudio", "faudio-26.02-to-26.10.diff", "f5868622def9f315c053690db4e733d9e003012fc2459a893ce2d72c3711f3ac",
     ("libs/faudio/include/FAudio.h", "#define FAUDIO_MINOR_VERSION\t10")),
]


def git_apply(wine, diff, *args):
    r = subprocess.run(["git", "apply", "-p1", *args, str(diff)], cwd=wine, capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    verify = "--verify" in sys.argv[1:]
    if len(args) != 1:
        print(__doc__)
        return 2
    wine = Path(args[0]).resolve()
    if not (wine / "libs").is_dir():
        print(f"::error::{wine}/libs is missing")
        return 1
    applied, already, left = [], [], []
    for lib, name, digest, (marker_file, marker) in LIBS:
        diff = HERE / "wine-libs" / name
        got = hashlib.sha256(diff.read_bytes()).hexdigest() if diff.exists() else "(missing)"
        if got != digest:
            print(f"::warning::patch-wine-bundled-libs: {name} has SHA-256 {got}, expected {digest}; {lib} left out")
            left.append(lib)
            continue
        ok, _ = git_apply(wine, diff, "--check")
        if ok:
            if not verify:
                ok, msg = git_apply(wine, diff)
                if not ok:
                    print(f"::warning::patch-wine-bundled-libs: {lib}: {msg}; left out")
                    left.append(lib)
                    continue
            applied.append(lib)
            continue
        rev, _ = git_apply(wine, diff, "--reverse", "--check")
        text = (wine / marker_file).read_text(errors="replace") if (wine / marker_file).exists() else ""
        if rev and marker in text:
            already.append(lib)
            continue
        print(f"::warning::patch-wine-bundled-libs: {lib}: {name} does not apply to this tree; {lib} left as it is")
        left.append(lib)
    if applied:
        verb = "would apply" if verify else "applied"
        print(f"patch-wine-bundled-libs: {verb} {', '.join(applied)}"
              + (f"; already in: {', '.join(already)}" if already else "")
              + (f"; left out: {', '.join(left)}" if left else ""))
    elif already and not left:
        print("patch-wine-bundled-libs: already applied")
    else:
        print(f"patch-wine-bundled-libs: nothing applied"
              + (f"; already in: {', '.join(already)}" if already else "")
              + (f"; left out: {', '.join(left)}" if left else ""))
    return 1 if (verify and left) else 0


if __name__ == "__main__":
    sys.exit(main())
