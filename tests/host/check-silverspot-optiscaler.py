#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): OptiScaler as a per-game download (brief G2): the pin, the refusals, the hooks and the repack workflow.
import pathlib, re, sys

R = pathlib.Path(__file__).resolve().parents[2]
fail = []
def need(cond, what):
    if not cond: fail.append(what)

sw = (R / "app/Madeira/SilverspotOptiScaler.swift").read_text()
tag = re.search(r'static let tag = "(v[0-9.]+)"', sw)
need(tag, "a pinned OptiScaler tag")
need(re.search(r'static let sha256 = "[0-9a-f]{64}"', sw), "a pinned SHA-256 (64 hex digits)")
need(re.search(r"static let bytes: Int64 = [1-9][0-9_]*", sw), "the pinned size")
need('releases/download/optiscaler-\\(tag)/optiscaler-\\(tag).tar.xz' in sw, "the package URL is the workflow's prerelease asset")
need("WineMonoInstaller.sha256(of: file) == Pin.sha256" in sw, "the download is checked against the pin before use")
need("BCDProtection.names" in sw and "online.contains(appID)" in sw, "refused for online games and games with anti-cheat")
need('("Dx11Upscaler", "dlss"), ("Dx12Upscaler", "dlss")' in sw, "OptiScaler.ini hands Direct3D 11 and 12 to DLSS")
need('dll + "=n,b"' in sw, "WINEDLLOVERRIDES loads the placed DLL from the game's folder")
need("removePlaced(in: dir)" in sw and "== sha { try? fm.removeItem" in sw, "only unchanged files Silverspot placed are taken away")
need('GameProfile(windowsPath: windowsPath).set(key, "0")' in sw, "off for the game after a crash")
need(len(re.findall(r"\b\d{3,7}\b", sw[sw.index("static let online"):sw.index("// MARK: Download")])) >= 10, "the online list names games")

d = (R / "app/Madeira/SilverspotDefaults.swift").read_text()
need(0 < d.find("SilverspotOptiScaler.linesAtStart()") < d.find("SilverspotDLSS.linesAtStart()"), "SilverspotDefaults: OptiScaler before DLSS")
dl = (R / "app/Madeira/SilverspotDLSS.swift").read_text()
need("SilverspotOptiScaler.placedThisSession" in dl and "SilverspotOptiScaler.crashed(path)" in dl, "DLSS follows OptiScaler and reports its crash")
need("silverspotUpscalerRows(game, entry)" in (R / "app/Madeira/BCDGamePageLive.swift").read_text(), "game page shows the rows")
need("silverspotUpscalerSet(setting, to: value, for: game)" in (R / "app/Madeira/SilverspotBackend.swift").read_text(), "game page rows are set")
need("SilverspotOptiScaler.swift" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "in the Xcode project")
need(re.search(r'ConfigOption\(key: "optiscaler", .*kind: \.bool, defaultValue: "0"', (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()),
     "catalog: optiscaler, bool, default 0")

wf = (R / ".github/workflows/silverspot-optiscaler.yml").read_text()
need("--prerelease --latest=false" in wf, "the package is a prerelease, never latest")
need("archive/refs/tags/$TAG.tar.gz" in wf, "upstream's source is published with it")
need(tag and f"default: {tag.group(1)}" in wf, "the workflow's default tag is the pinned one")

if fail:
    print("check-silverspot-optiscaler: FAIL"); [print("  -", f) for f in fail]; sys.exit(1)
print("check-silverspot-optiscaler: ok")
