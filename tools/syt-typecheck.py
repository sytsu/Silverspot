#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# syt: type-checks every Swift source of the app target in one module (no engine, no signing material), for the
# iOS simulator SDK. A cloud session with no Mac relies on this, run by .github/workflows/syt-preview.yml, to know a
# change compiles before the full IPA build. Swift files that the Xcode project does not build are left out.
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "app" / "Madeira"
pbx = (ROOT / "app" / "Madeira.xcodeproj" / "project.pbxproj").read_text()
built = set(re.findall(r"/\* (.+?) in Sources \*/", pbx))
files = []
for f in sorted(APP.rglob("*.swift")):
    rel = str(f.relative_to(APP))
    if rel in built or f.name in built:
        files.append(str(f))
    else:
        print(f"syt-typecheck: {rel} is not in the Xcode project's sources (skipped)")
sdk = subprocess.run(["xcrun", "--sdk", "iphonesimulator", "--show-sdk-path"], capture_output=True, text=True, check=True).stdout.strip()
arch = "arm64" if os.uname().machine == "arm64" else "x86_64"
cmd = ["xcrun", "swiftc", "-typecheck", "-wmo", "-swift-version", "5", "-target", f"{arch}-apple-ios18.0-simulator", "-sdk", sdk,
       "-module-name", "Madeira", "-import-objc-header", str(APP / "Madeira-Bridging-Header.h"), "-I", str(APP)] + files
print(f"syt-typecheck: {len(files)} Swift files")
r = subprocess.run(cmd)
if r.returncode:
    sys.exit("syt-typecheck: FAILED")
print("syt-typecheck: PASS")
