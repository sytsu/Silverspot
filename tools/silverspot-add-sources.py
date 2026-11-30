#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot: adds new Swift files under app/Madeira to the app target of app/Madeira.xcodeproj (a PBXBuildFile, a file reference,
# the group child and the Sources entry, as for BCDGPUCardsLive.swift). Idempotent: a file already in the project is left alone.
#   tools/silverspot-add-sources.py BCDGlass.swift BCDOffline.swift
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PBX = ROOT / "app" / "Madeira.xcodeproj" / "project.pbxproj"
ANCHOR = "BCDGPUCardsLive.swift"

def ids(name):
    h = hashlib.sha256(name.encode()).hexdigest().upper()[:5]
    return f"A15E7{h}"[:8], f"A25E7{h}"[:8]

text = PBX.read_text()
lines = text.split("\n")
for name in sys.argv[1:]:
    if not (ROOT / "app" / "Madeira" / name).exists():
        sys.exit(f"silverspot-add-sources: app/Madeira/{name} does not exist")
    if f"/* {name} in Sources */" in text:
        print(f"silverspot-add-sources: {name} is already built")
        continue
    build, ref = ids(name)
    assert build not in text and ref not in text, name
    out = []
    for line in lines:
        out.append(line)
        s = line.strip()
        if s.startswith("A1004711 /* " + ANCHOR + " in Sources */ = {isa = PBXBuildFile"):
            out.append(f"\t\t{build} /* {name} in Sources */ = {{isa = PBXBuildFile; fileRef = {ref} /* {name} */; }};")
        elif s.startswith("A2004711 /* " + ANCHOR + " */ = {isa = PBXFileReference"):
            out.append(f"\t\t{ref} /* {name} */ = {{isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = {name}; sourceTree = \"<group>\"; }};")
        elif s == "A2004711 /* " + ANCHOR + " */,":
            out.append(f"\t\t\t\t{ref} /* {name} */,")
        elif s == "A1004711 /* " + ANCHOR + " in Sources */,":
            out.append(f"\t\t\t\t{build} /* {name} in Sources */,")
    assert len(out) == len(lines) + 4, f"{name}: expected 4 insertions, got {len(out) - len(lines)}"
    lines = out
    text = "\n".join(lines)
    print(f"silverspot-add-sources: added {name} ({build}, {ref})")
PBX.write_text(text)
