#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): 7-Zip 26.06 instead of 26.05 (docs/silverspot/7zip.md).
"""Checks the 7-Zip update beyond what tests/host/check-7zip.py (BCD's, updated for 26.06) checks.

- third-party/7zip holds only 26.06's tarball, and BCD-SOURCE.txt says Silverspot changed the version and why the file is upstream's;
- the tracked programs are 26.06 builds: 7z.exe's banner and 7zFM.exe's version resource name 26.06, not 26.05;
- the workflow's comment, the doc and CHANGES name 26.06.
"""
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
failed = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failed.append(what)


tp = root / "third-party/7zip"
check(sorted(p.name for p in tp.glob("*.tar.xz")) == ["7z2606-src.tar.xz"], "third-party/7zip holds 26.06's tarball only")
src = (tp / "BCD-SOURCE.txt").read_text()
check("Modified (Silverspot, 2026-12-09): 26.06 instead of 26.05" in src and "byte for byte the tarball BCD" in src,
      "BCD-SOURCE.txt records the change and where the file came from")
ship = root / "app/Madeira/arm64ec-windows"
console = (ship / "7z.exe").read_bytes()
check(b"7-Zip (z) 26.06 (x64)" in console and b"7-Zip (z) 26.05" not in console, "7z.exe is a 26.06 build")
fm = (ship / "7zFM.exe").read_bytes()
check("26.06".encode("utf-16le") in fm and "26.05".encode("utf-16le") not in fm, "7zFM.exe is a 26.06 build")
wf = (root / ".github/workflows/build-ipa.yml").read_text()
check("# 7-Zip 26.06 (Silverspot 2026-12-09; was 26.05)" in wf and "python3 tests/host/check-silverspot-7zip-2606.py" in wf,
      "build-ipa.yml names 26.06 and runs this check")
check("26.06" in (root / "docs/silverspot/7zip.md").read_text(), "docs/silverspot/7zip.md")
check("### 7-Zip 26.06" in (root / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md")

if failed:
    print(f"{len(failed)} check(s) failed")
    sys.exit(1)
print("all good")
