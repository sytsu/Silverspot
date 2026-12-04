#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): Silverspot is Steam only (app/Madeira/SilverspotSteamOnly.swift). Each hook that keeps GOG, Epic Games,
# itch.io, EA, Amazon Games and the launchers off and out of sight is still in place after a BCD merge, and every store switch that BCD
# reads with MadeiraConfig.flag is one SilverspotSteamOnly turns off.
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


gate = text("SilverspotSteamOnly.swift")
check("static let on = true" in gate, "Steam only is on")
switches = set(re.findall(r'"(BCD_[A-Z]+)"', gate.split("storeSwitches", 1)[1].split("\n", 1)[0]))
# Every store engine BCD switches with MadeiraConfig.flag("BCD_<STORE>") is in the list.
found = set()
for p in list(APP.rglob("*.swift")):
    for name in re.findall(r'MadeiraConfig\.flag\("(BCD_(?:GOG|EPIC|ITCH|EA|AMAZON))"', p.read_text(errors="replace")):
        found.add(name)
check(found and found <= switches, f"the store switches turned off cover BCD's ({sorted(found)} in {sorted(switches)})")
check("SilverspotSteamOnly.apply()" in text("MadeiraApp.swift"), "MadeiraApp.init applies it")
acc = text("BCDAccounts.swift")
check("backend.epicAccount.available { epicCard }" in acc and "backend.gogAccount.available { gogCard }" in acc,
      "Accounts shows Epic's and GOG's cards only while on")
check("if !SilverspotSteamOnly.on { backend.extraStoreCards }" in text("BCDAccounts.swift"), "Accounts has no itch.io, EA or Amazon card")
check(".filter { SilverspotSteamOnly.lists($0.store) || $0.available }" in text("BCDLiveStore.swift"), "the account list is Steam's")
check("BCDStoreFront.allCases.filter(SilverspotSteamOnly.lists)" in text("BCDLibraryView.swift"), "the library's chips are Steam's")
check("static let hiddenInThisBuild = true   // Silverspot: Steam only" in text("BCDLaunchers.swift"), "the launchers are hidden")
check(text("BCDRecommendedCatalogView.swift").count("BCDRecommendedFilter.choices.filter(SilverspotSteamOnly.offers)") == 2,
      "the recommended list has no Epic or GOG chip")
check('case .accounts: return "Steam"   // Silverspot: Steam only' in text("BCDSettingsCore.swift"), "Settings › Accounts names Steam")
sections = text("BCDSettingsSections.swift")
check('("Epic Games", "Sign in' not in sections and '("GOG", "Sign in' not in sections, "Settings search has no Epic or GOG entry")
check("SilverspotSteamOnly.swift" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "the Xcode project builds it")
check('"SilverspotSteamOnly.swift"' in (R / "tools/ui-preview.py").read_text(), "the preview app builds it")
sys.exit(0 if ok else 1)
