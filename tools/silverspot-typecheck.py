#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot: type-checks every Swift source of the app target in one module (no engine, no signing material), for the
# iOS device SDK. A cloud session with no Mac relies on this, run by .github/workflows/silverspot-preview.yml, to know a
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
        print(f"silverspot-typecheck: {rel} is not in the Xcode project's sources (skipped)")
# The device SDK, as the IPA is built (the simulator SDK lacks some of the device's Metal names, MTLGPUFamily.metal4 among them).
# A type-check links nothing, so any Mac can use it.
sdk = subprocess.run(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], capture_output=True, text=True, check=True).stdout.strip()
cmd = ["xcrun", "swiftc", "-typecheck", "-wmo", "-swift-version", "5", "-target", "arm64-apple-ios18.0", "-sdk", sdk,
       "-module-name", "Madeira", "-import-objc-header", str(APP / "Madeira-Bridging-Header.h"), "-I", str(APP)] + files
print(f"silverspot-typecheck: {len(files)} Swift files")
r = subprocess.run(cmd)
if r.returncode:
    sys.exit("silverspot-typecheck: FAILED")
print("silverspot-typecheck: PASS")
