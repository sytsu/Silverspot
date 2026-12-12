#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-12): the native interface's Liquid Glass (app/Madeira/BCDGlass.swift; docs/silverspot/liquid-glass.md).
# Glass is for controls (Play, the action capsules, the filters), content keeps opaque surfaces with large continuous corners, and
# every glass surface has a flat fallback (before iOS 26, Reduce Transparency, Increase Contrast). The hooks in BCD's files are
# still in place after a merge.
import pathlib
import re
import sys

R = pathlib.Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


def text(rel):
    return (APP / rel).read_text()


glass = text("BCDGlass.swift")
style = text("BCDStyle.swift")

# The tokens and the capsule.
check("static let card: CGFloat = 24" in glass and "static let hero: CGFloat = 28" in glass
      and "static func cover(pad: Bool) -> CGFloat { pad ? 14 : 12 }" in glass, "the corners: card 24, Continue card 28, covers 12 and 14")
cap = glass.split("struct BCDGlassCapsule: ViewModifier {", 1)[1].split("\n}\n", 1)[0]
check("if #available(iOS 26.0, *), !reduceTransparency, contrast != .increased {" in cap
      and "content.glassEffect(.regular.tint(tint).interactive(enabled), in: Capsule())" in cap,
      "the capsule is Liquid Glass from iOS 26, interactive only while enabled")
check("content.background((tint ?? BCDStyle.surfaceRaised).opacity(pressed ? 0.75 : 1), in: Capsule())" in cap,
      "and a flat capsule before iOS 26, with Reduce Transparency or Increase Contrast")
check(len(re.findall(r"\.glassEffect\(", glass)) == 1, "one place in BCDGlass.swift draws glass (the fallback cannot be forgotten)")

# Where it is used: controls only.
primary = style.split("struct BCDPrimaryButtonStyle: ButtonStyle {", 1)[1].split("\n}\n", 1)[0]
outline = style.split("struct BCDOutlineButtonStyle: ButtonStyle {", 1)[1].split("\n}\n", 1)[0]
check(".modifier(BCDGlassCapsule(tint: BCDStyle.violet, pressed: configuration.isPressed))" in primary.split("} else if BCDInterfaceDesign.isEdition", 1)[0],
      "the native interface's main button is a tinted capsule")
check(".modifier(BCDGlassCapsule(pressed: configuration.isPressed))" in outline.split("} else if BCDInterfaceDesign.isEdition", 1)[0],
      "its second button a clear one")
check("BCDDuoFeatures.active ? BCDGlassMetrics.card : BCDInterfaceDesign.isEdition ? 12 : 20" in style, "cards take the card corner; BCD's interfaces keep theirs")
home = text("BCDHomeView.swift")
check(".modifier(BCDGlassCapsule(tint: BCDStyle.violet))" in home and home.count("desktopAsUtility ? BCDGlassMetrics.hero : 22") == 3,
      "Home: Play on the Continue card is a tinted capsule, the card has the hero corner")
check('if layout != .phoneLandscape { BCDGlassPageHeading(title: "Home")' in home, "Home writes its own heading (not on a phone on its side)")
front = text("BCDFrontEnd.swift")
check('.navigationTitle(item == .home && !BCDInterfaceDesign.isEdition ? "" : item.title)' in front
      and ".navigationBarTitleDisplayMode(item == .home && !BCDInterfaceDesign.isEdition ? .inline : .large)" in front,
      "so Home's bar has no title; the other tabs keep the large one")
lib = text("BCDLibraryView.swift")
check(".modifier(BCDGlassCapsule(tint: filter == item ? BCDStyle.violet : nil))" in lib, "the Library's filters are capsules, the chosen one tinted")
page = text("BCDGamePage.swift")
check("Color.clear.modifier(BCDGlassCapsule(pressed: configuration.isPressed))" in page, "the game page's action chips are clear capsules")
check(page.count("BCDDuoFeatures.active ? BCDGlassMetrics.card : 18") == 2, "its facts are an inset list with the card corner")
check("BCDDuoFeatures.active ? BCDGlassMetrics.cover(pad: layout == .pad)" in text("BCDComponents.swift"), "covers take the cover corner")

# Shelves, tiles, the heading.
head = glass.split("struct BCDGlassSectionHeader: View {", 1)[1].split("\n}\n", 1)[0]
check('Image(systemName: "chevron.right")' in head and 'accessibilityLabel("See all: \\(title)")' in head and ".frame(minHeight: 44)" in head,
      "a shelf's title with a chevron is the button, 44 points high, read out as See all")
check("BCDGlassSymbolTile(symbol: section.symbol, color: section.tile)" in text("BCDSettings.swift")
      and "BCDGlassSymbolTile(symbol: item.symbol, color: item.color)" in glass, "Settings' list and Search's Browse draw symbols on coloured tiles")
sections = re.findall(r"^    case ([a-z, ]+)$", text("BCDSettingsCore.swift").split("enum BCDSettingsSection", 1)[1].split("var id", 1)[0], re.M)
names = [n.strip() for line in sections for n in line.split(",")]
tile = glass.split("extension BCDSettingsSection {", 1)[1].split("\n}\n", 1)[0]
check(len(names) >= 15 and all(f"case .{n}:" in tile for n in names), f"every Settings section has a tile colour ({len(names)})")
check("import SwiftUI" not in text("BCDSettingsCore.swift"), "BCDSettingsCore.swift stays plain Swift (its host check compiles it alone)")
today = glass.split("static func today(", 1)[1].split("\n    }\n", 1)[0]
check("calendar.dateComponents([.weekday, .month, .day], from: date)" in today and ".formatted(" not in glass,
      "the heading's date is made from numbers (no ICU date formatter: check-bcd-game-page.py)")

doc = R / "docs/silverspot/liquid-glass.md"
check(doc.is_file() and "BCDGlassCapsule" in doc.read_text(), "docs/silverspot/liquid-glass.md")
check("python3 tests/host/check-silverspot-glass.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs it")
check("check-silverspot-glass.py" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
print("all good" if ok else "FAILED")
sys.exit(0 if ok else 1)
