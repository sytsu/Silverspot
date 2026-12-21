#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-21): checks the owner's list of that day:
#   - Prepare shows its stage, a bar and about how long is left on the game's page (and in the system's progress view);
#   - a long press on a game's card opens the system's menu (touch), BCD's card stays for a controller's X;
#   - the interface: the Silverspot colour profile first (silver on near-black, readable), no white words on the silver accent, the
#     home bar without its tray of states, a grouped Settings list on an upright phone, the date under Home's name;
#   - the version: 1.<BCD build>.<run>, and BCD's once-a-day alert left out of a Silverspot (it told of BCD's builds as Silverspot's);
#   - the Unreal row connects player 1 from the session's start (env.MADEIRA_PAD_EARLY_SLOT).
# The pure parts (the time left's words, the grouped count) are compiled and run with swiftc when there is one.
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
A = R / "app/Madeira"
failed = 0


def check(cond, what):
    global failed
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        failed += 1


def read(rel):
    return (R / rel).read_text()


wf = read(".github/workflows/build-ipa.yml")
check("python3 tests/host/check-silverspot-polish.py" in wf, "build-ipa.yml runs this check")

# ---- Prepare's progress
page = read("app/Madeira/BCDGamePage.swift")
check("struct BCDPrepareProgress: Equatable {" in page, "the page's progress type")
proto = page[page.index("@MainActor protocol BCDGameDetailBackend"):]
proto = proto[:proto.index("\n}\n")]
check("func prepareProgress(for game: BCDGame) -> BCDPrepareProgress?" in proto, "the backend says the progress")
check("    func prepareProgress(for game: BCDGame) -> BCDPrepareProgress? { nil }" in page, "a backend that prepares nothing says nil")
col = page[page.index("private func mainColumn("):]
col = col[:col.index("actionRows(plan, m)")]
check("BCDPrepareProgressBlock(game: game, backend: model.backend" in col, "the block stands above the game's buttons")
block = page[page.index("struct BCDPrepareProgressBlock: View {"):]
check("TimelineView" not in block and "BCDProgressBar(fraction:" in block and "progress.left" in block,
      "the block shows a bar and the time left, with no timer of its own (check-bcd-game-page.py)")
check("defer { onChange?() }" in read("app/Madeira/SilverspotPrepare.swift"), "Prepare's tick redraws the page")
prep = read("app/Madeira/SilverspotPrepare.swift")
check("func measure(_ gameID: String, stage: String, done: Double, total: Double, detail: String?, after: TimeInterval = 0)" in prep,
      "Prepare measures each stage's rate")
check('measure(current.gameID, stage: "Translating ahead of time"' in prep and 'stage: "Rebuilding saved pipelines"' in prep
      and 'stage: "Converting shaders"' in prep, "the ahead-of-time, pipeline and shader stages are measured")
check('"About " + BCDFormat.duration(' in prep and '"Up to " + BCDFormat.duration(' in prep and "span >= 20, last.done > first.done" in prep,
      "an estimate only from a count that moved over 20 s at least; the game's run says its upper bound")
check("guard let progress = prepare.progress(for: game.id) else { return nil }" in prep
      and "prepare.onChange = { [weak self] in self?.onChange?() }" in prep, "the app's backend gives Prepare's progress and is redrawn by it")
task = read("app/Madeira/SilverspotPrepareTask.swift")
check('"Translating ahead of time: \\(compiled) of \\(starts) blocks" + (left.map' in task, "the system's view carries the estimate")

store = read("app/Madeira/BCDStore.swift")
dur = re.search(r"    static func duration\(_ seconds: Double\) -> String \{.*?\n    \}\n", store, re.S)
grp = re.search(r"    static func grouped\(_ n: Int\) -> String \{.*?\n    \}\n", prep, re.S)
check(dur is not None and grp is not None, "the words' functions are where this check reads them")
swiftc = shutil.which("swiftc")
if swiftc and dur and grp:
    harness = "import Foundation\nenum F {\n" + dur.group(0) + grp.group(0) + "}\n" + r'''
var bad = 0
func want(_ a: String, _ b: String) { if a != b { print("FAIL: \(a) != \(b)"); bad += 1 } }
want(F.duration(30), "1 min"); want(F.duration(89), "1 min"); want(F.duration(25 * 60), "25 min")
want(F.duration(3600), "1 h"); want(F.duration(2 * 3600 + 40 * 60), "2 h 40 min"); want(F.duration(.infinity), "")
want(F.grouped(0), "0"); want(F.grouped(999), "999"); want(F.grouped(1000), "1,000"); want(F.grouped(469463), "469,463")
want(F.grouped(1234567), "1,234,567")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / "main.swift"
        src.write_text(harness)
        b = subprocess.run([swiftc, "-o", str(pathlib.Path(tmp) / "t"), str(src)], capture_output=True, text=True)
        check(b.returncode == 0, "the words' functions compile by themselves" + ("" if b.returncode == 0 else ": " + b.stderr[-800:]))
        if b.returncode == 0:
            r = subprocess.run([str(pathlib.Path(tmp) / "t")], capture_output=True, text=True)
            check(r.returncode == 0, "1 min, 25 min, 1 h, 2 h 40 min; 469,463" + ("" if r.returncode == 0 else ": " + r.stdout))
else:
    print("SKIP the words' functions: no swiftc")

# ---- the long press
menu = read("app/Madeira/BCDMenu.swift")
glass = read("app/Madeira/BCDGlass.swift")
check("}, including: BCDGameSystemMenu.on ? .subviews : .all)" in menu and ".modifier(BCDGameSystemMenu(gameID: gameID, menu: menu))" in menu,
      "with the system's menu on, BCD's own long press stands aside")
check("guard !isOpen, let content = cardContent(gameID) else { return }" in menu and "func cardContent(_ gameID: String) -> BCDMenuContent?" in menu
      and "func choose(_ item: BCDMenuItem) {" in menu, "the card and the system's menu hold the same choices")
sm = glass[glass.index("struct BCDGameSystemMenu: ViewModifier {"):]
check("static var on: Bool { BCDDuoFeatures.active && !BCDDuoFeatures.controllerPrompts }" in sm
      and ".contextMenu { BCDGameSystemMenuItems(gameID: gameID, menu: menu) }" in sm
      and ".contentShape(.contextMenuPreview," in sm, "touch on the glass interface: the system's menu, lifting the card")
check("Button(role: item.destructive ? .destructive : nil) { menu.choose(item) }" in sm, "a deleting choice is red and asks first")

# ---- the look
themes = json.loads(read("app/Madeira/BCDThemes.json"))
first = themes[0]
check(first["id"] == "silverspot" and first["name"] == "Silverspot", "the Silverspot profile is the first (what a first start shows)")


def lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


c = first["colors"]
grounds = [c[k] for k in ("ground", "groundTop", "panel", "surface", "surfaceRaised")]
check(all(ratio(c[k], g) >= 4.5 for k in ("text", "textSoft", "accentSoft") for g in grounds), "its words read on every ground (4.5:1)")
check(ratio(c["onAccent"], c["accent"]) >= 7 and ratio(c["accent"], c["ground"]) >= 7, "dark words on the silver accent; the accent stands out")
for fn, needle in [("BCDExtraKeyBar.swift", "held ? BCDStyle.onAccent"), ("BCDGameDLCChooser.swift", "primary ? BCDStyle.onAccent"),
                   ("BCDHUDView.swift", "prominent ? BCDStyle.onAccent"), ("BCDInGameMenu.swift", "on ? BCDStyle.onAccent"),
                   ("BCDInGameMenu.swift", "answer.destructive ? Color.white : BCDStyle.onAccent"), ("BCDSession.swift", "held ? BCDStyle.onAccent"),
                   ("BCDRecommendedCatalogView.swift", "chosen ? BCDStyle.onAccent"), ("BCDSettingsFeedback.swift", "chosen ? BCDStyle.onAccent")]:
    check(needle in (A / fn).read_text(), f"{fn}: the accent's own word colour on it ({needle})")
fe = read("app/Madeira/BCDFrontEnd.swift")
check("if !BCDInterfaceDesign.isEdition && store.system.jit != .on {\n                    ToolbarItem(placement: .topBarLeading) { jitStatus }" in fe
      and "if offline.manual {" in fe and "@ObservedObject private var offline = BCDOfflineModel.shared" in fe,
      "the home bar: JIT only while it is not on, the airplane only while offline")
st = read("app/Madeira/BCDSettings.swift")
check(".modifier(BCDSettingsRootListStyle(stacked: mode == .stacked))" in st and "if stacked { content.listStyle(.insetGrouped) } else { content.listStyle(.sidebar) }" in st,
      "an upright phone's Settings: a grouped list")
heading = glass[glass.index("struct BCDGlassPageHeading: View {"):]
heading = heading[:heading.index("// MARK: - Section headers")]
check(heading.index("Text(title)") < heading.index("Text(Self.today())") and '"Sunday", "Monday"' in heading,
      "Home's name first, the date under it, not in capitals")

# ---- the version and the update alert
check('[ "${{ github.repository }}" = "sytsu/Silverspot" ] && V="1.${{ steps.bn.outputs.n }}.$GITHUB_RUN_NUMBER"' in wf
      and '-c "Set :CFBundleShortVersionString $V"' in wf and '"SilverspotRelease:$V"' in wf, "1.<BCD build>.<run>, stamped as SilverspotRelease")
check('gh release create "v1.$n.$r" Silverspot.ipa' in wf and '--title "Silverspot 1.$n.$r"' in wf, "the release's tag and title follow it")
note = read("app/Madeira/UpdateNotice.swift")
start = note[note.index("func start()"):]
check(start.index('guard Bundle.main.object(forInfoDictionaryKey: "SilverspotRelease") == nil else { return }') < start.index("BCDUpdateCheck.due("),
      "a Silverspot never shows BCD's once-a-day alert (BCDUpdateChecker checks Silverspot's own releases)")
upd = read("app/Madeira/BCDUpdates.swift")
check('URL(string: "https://api.github.com/repos/sytsu/Silverspot/releases/latest")!' in upd, "Silverspot's own check reads Silverspot's releases")
# The new numbers against the old: 1.1000.94 is newer than 0.1.1000 (build 93), and 0.1.1000.93 is not newer than 1.1000.94.
nums = lambda s: [int(x) for x in re.findall(r"\d+", s)]
check(nums("1.1000.94") > nums("0.1.1000") + [93] and not nums("0.1.1000.93") > nums("1.1000.94") + [94], "the new version reads as newer")

# ---- the Unreal row
recs = json.loads(read("recommended/recommendations.json"))
ue = next(r for r in recs["rules"] if r["id"] == "silverspot-ss2")
lines = [x if isinstance(x, str) else x["line"] for x in ue["config"]]
check(ue["version"] >= 4 and "env.MADEIRA_PAD_EARLY_SLOT = 1" in lines, "the Unreal row connects player 1 from the session's start")

print("check-silverspot-polish: " + ("all passed" if not failed else f"{failed} failed"))
sys.exit(1 if failed else 0)
