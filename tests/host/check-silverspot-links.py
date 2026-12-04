#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): App Intents, Spotlight and quick actions (brief I1; app/Madeira/SilverspotLinks.swift and
# SilverspotIntents.swift). Each hook in BCD's files is still in place after a merge, the links the intents make are ones the router
# reads, and every App Shortcut phrase names the app (App Intents rejects a phrase without it at build time).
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


links = text("SilverspotLinks.swift")
intents = text("SilverspotIntents.swift")

# Hooks in BCD files.
router = text("SavesAndShortcuts.swift")
body = router.split("func handle(_ url: URL) {", 1)[1]
check(body.lstrip().startswith("if SilverspotLinks.handle(url) { return }"), "ShortcutRouter asks SilverspotLinks first")
check(".onContinueUserActivity(SilverspotLinks.spotlightActivity)" in text("MadeiraApp.swift"), "MadeiraApp hands Spotlight results on")
check("var canStart: Bool { launch != nil }" in text("BCDLiveStore.swift"), "BCDLiveStore says when Play can start")
name = re.search(r'static let openPage = Notification\.Name\("([^"]+)"\)', links)
front = text("BCDFrontEnd.swift")
check(name is not None and front.count(f'Notification.Name("{name.group(1)}")') == 2,
      "both front ends open a game's page on SilverspotLinks.openPage")

# The router reads every host link(_:) makes (enable-jit is ShortcutRouter's).
made = set(re.findall(r'c\.host = "([a-z-]+)"', links))
read = set(re.findall(r'case "([a-z-]+)"', links.split("nonisolated static func handle", 1)[1].split("static func link", 1)[0]))
check(made - {"enable-jit"} == read, f"links made {sorted(made - {'enable-jit'})} are the links read {sorted(read)}")
check('"enable-jit"' in router, "ShortcutRouter still reads silverspot://enable-jit")

# The scene delegate that receives quick actions.
check("func application(_ application: UIApplication, configurationForConnecting" in links and "config.delegateClass = SilverspotSceneDelegate.self" in links,
      "quick actions reach SilverspotSceneDelegate")
others = [p.name for p in APP.rglob("*.swift") if p.name != "SilverspotLinks.swift" and "configurationForConnecting" in p.read_text(errors="replace")]
check(not others, f"no other scene configuration ({others})")
check('item.type.hasSuffix(".jit")' in links and 'bundle + ".jit"' in links and 'item.type.hasSuffix(".play")' in links and 'bundle + ".play"' in links,
      "quick action types made are the types read")

# App Shortcuts: every phrase names the app; at most one parameter, and only an entity one.
phrases = re.findall(r'"((?:[^"\\]|\\.)*)"', intents.split("struct SilverspotShortcuts", 1)[1])
spoken = [p for p in phrases if "\\(" in p]
check(spoken and all("\\(.applicationName)" in p for p in spoken), f"{len(spoken)} phrases each name the app")
check(all(p.count("\\(\\.$") <= 1 for p in spoken), "a phrase holds at most one parameter")
for intent in re.findall(r"struct (Silverspot\w+Intent): AppIntent", intents):
    check(f"AppShortcut(intent: {intent}()" in intents, f"{intent} is in the App Shortcuts")
    block = intents.split(f"struct {intent}: AppIntent", 1)[1].split("\nstruct ", 1)[0]
    check("static let openAppWhenRun = true" in block, f"{intent} opens Silverspot")

# Files are in the Xcode project.
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
for f in ("SilverspotLinks.swift", "SilverspotIntents.swift"):
    check(f"{f} in Sources" in pbx, f"{f} is built")
sys.exit(0 if ok else 1)
