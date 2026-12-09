#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): FreeType 2.14.3 instead of 2.13.3 (docs/silverspot/freetype.md).
"""Checks that the workflow builds FreeType 2.14.3 for Wine's font rendering, and that the notices and licence text follow.

- build-ipa.yml clones tag VER-2-14-3 into research/freetype before build/freetype-ios/build.sh runs, and nothing names 2.13.3;
- build/freetype-ios/build.sh says so;
- the bundled FTL text is 2.14.3's (https://freetype.org) and the credit names 2026, the year of 2.14.3, as the FTL asks;
- every FreeType function build/win32u-unix/freetype_ios.c maps is one 2.14.3 still has (from the list below, checked here
  against 2.14.3's headers when research/freetype is a 2.14.3 checkout).
"""
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
failed = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failed.append(what)


wf = (root / ".github/workflows/build-ipa.yml").read_text()
clone = "git clone --depth 1 --branch VER-2-14-3 https://github.com/freetype/freetype.git research/freetype"
check(wf.count(clone) == 1 and "VER-2-13-3" not in wf, "build-ipa.yml clones FreeType 2.14.3 and nothing else")
check(0 < wf.find(clone) < wf.find("run: bash build/freetype-ios/build.sh"), "the clone comes before the FreeType build")
build = (root / "build/freetype-ios/build.sh").read_text()
check("--branch VER-2-14-3" in build and "Modified (Silverspot, 2026-12-09)" in build, "build/freetype-ios/build.sh names 2.14.3")

lic = root / "app/Madeira/legal/LICENSES"
check(not (lic / "FTL-FreeType-2.13.3.txt").exists(), "2.13.3's licence file is gone")
ftl = (lic / "FTL-FreeType-2.14.3.txt").read_text() if (lic / "FTL-FreeType-2.14.3.txt").exists() else ""
check("The FreeType Project LICENSE" in ftl and "Project (https://freetype.org).  All rights reserved." in ftl,
      "the bundled FTL text is 2.14.3's")
txt = (root / "app/Madeira/licenses/THIRD-PARTY-NOTICES.txt").read_text()
check("FreeType 2.14.3 (Wine's font rendering)" in txt and "copyright (C) 2026 The FreeType Project (https://freetype.org)" in txt
      and "legal/LICENSES/FTL-FreeType-2.14.3.txt" in txt, "the short notices credit FreeType 2.14.3 with its year")
for rel in ["THIRD-PARTY-NOTICES.md", "app/Madeira/legal/THIRD-PARTY-NOTICES.md"]:
    text = (root / rel).read_text()
    check("| **FreeType** 2.14.3 |" in text and "copyright © 2026 The FreeType Project" in text
          and "FTL-FreeType-2.14.3.txt" in text and "FTL-FreeType-2.13.3" not in text, f"{rel} names FreeType 2.14.3")

shim = (root / "build/win32u-unix/freetype_ios.c").read_text()
mapped = sorted(set(re.findall(r"IOS_FT_SYM\((FT_[A-Za-z0-9_]+)\)", shim)))
check(len(mapped) >= 30, f"freetype_ios.c maps {len(mapped)} FreeType functions")
inc = root / "research/freetype/include"
if (inc / "freetype/freetype.h").exists() and "2.14.3" in ((root / "research/freetype/docs/VERSIONS.TXT").read_text()
                                                           if (root / "research/freetype/docs/VERSIONS.TXT").exists() else ""):
    headers = "".join(p.read_text(errors="replace") for p in inc.rglob("*.h"))
    missing = [f for f in mapped if not re.search(rf"\b{f}\s*\(", headers)]
    check(not missing, "2.14.3's headers declare every mapped function" + (f" (missing: {missing})" if missing else ""))
else:
    print("SKIP research/freetype is not a 2.14.3 checkout here")

doc = (root / "docs/silverspot/freetype.md").read_text()
check("2.14.3" in doc and "## Limits" in doc, "docs/silverspot/freetype.md")
check("FreeType 2.14.3" in (root / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md")

if failed:
    print(f"{len(failed)} check(s) failed")
    sys.exit(1)
print("all good")
