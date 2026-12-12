#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): startup reads recorded and read ahead (brief L4; app/Madeira/SilverspotReadAhead.swift). Off by default and in
# the catalog; begun at the tap and ended with the start by the launch timeline; capped (per file, in all, by free memory); and paths
# under the app's home are kept relative to it, checked on the host where swiftc runs.
import pathlib
import re
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


src = (APP / "SilverspotReadAhead.swift").read_text()
tl = (APP / "SilverspotLaunchTimeline.swift").read_text()
cat = (APP / "ConfigCatalog.generated.swift").read_text()
m = re.search(r'ConfigOption\(key: "readahead".*?defaultValue: "(\d)"', cat)
check(m is not None and m.group(1) == "1", "readahead is in the catalog, on by default")
ON = ("    static var on: Bool { enabled(setting: MadeiraConfig.get(key), fastStarts: SilverspotTranslationCache.fastStarts "
      "|| SilverspotTranslationCache.experimentalSpeed) }\n")
check(ON in src and "guard Self.on," in src
      and 'static func enabled(setting: String?, fastStarts: Bool) -> Bool { setting == "1" || (setting != "0" && fastStarts) }' in src,
      "on with fast-starts; readahead = 0 turns it off, readahead = 1 on without them")
# Silverspot (2026-12-12): read ahead before the tap (a game's page opens, Silverspot comes to the front with a game to continue).
warm = src.split("    func warm(game id: String, running: Bool) {", 1)[1].split("\n    }\n", 1)[0]
check("guard timer == nil, Self.shouldWarm(on: on, already: warmed, game: id, running: running, lowPower: lowPower, hot: hot)," in warm
      and "warmed.append(id)" in warm and 'replay(list, why: "before Play")' in warm and "queue.async" in warm,
      "before the tap: once a game per run, never while a start is being recorded, on the utility queue")
check("on && !running && !lowPower && !hot && !already.contains(game) && already.count < warmLimit" in src and "static let warmLimit = 2" in src,
      "not while a game runs, in Low Power Mode or when hot; two games a run at most")
opt = src.split("    private static func gameOptedOut() -> Bool {", 1)[1].split("\n    }\n", 1)[0]
check('GameProfile(windowsPath: entry.windowsPath).get(key) == "0"' in opt
      and 'MadeiraConfig.get(key) != "1" && SilverspotFastStart.fellBack(entry.windowsPath) != nil' in opt,
      "a game's own readahead = 0 and a game that fell back are left out")
beg = src.split("    func begin(game id: String?) {", 1)[1].split("\n    }\n", 1)[0]
check(0 < beg.find("guard !Self.gameOptedOut() else {") < beg.find("try? FileManager.default.removeItem(at: url)") < beg.find("replay(list)"),
      "a game left out loses its list, so nothing is read ahead before the tap either")
links = (APP / "SilverspotLinks.swift").read_text()
check(links.count("SilverspotReadAhead.warmContinue()") == 2, "the game to continue is read ahead when Silverspot comes to the front")
wc = src.split("    @MainActor static func warmContinue() {", 1)[1].split("\n    }\n", 1)[0]
check("guard LibraryModel.shared.current == nil," in wc and "$0.state.isInstalled && !$0.isWindowsDesktop" in wc, "only with nothing running, an installed game")
prep = (APP / "SilverspotPrepare.swift").read_text()
check("if game.state.isInstalled { SilverspotReadAhead.shared.warm(game: game.id, running: LibraryModel.shared.current != nil) }" in prep,
      "an installed game's page reads its list ahead")
doc = R / "docs/silverspot/next-speed.md"
check(doc.is_file() and "readahead" in doc.read_text(), "docs/silverspot/next-speed.md")
check("SilverspotReadAhead.shared.begin(game: game?.id)" in tl.split("func sessionStarted(game:", 1)[1].split("\n    }\n", 1)[0], "the tap begins it")
check("SilverspotReadAhead.shared.end()" in tl.split("func finish(", 1)[1].split("\n    }\n", 1)[0], "the end of a start ends recording")
check("perFileCap: Int64 = 128 << 20, totalCap: Int64 = 1 << 30" in src and "os_proc_available_memory() < Self.memoryMargin" in src,
      "capped per file, in all and by free memory")
check("F_RDADVISE" in src and "qos: .utility" in src, "advisory reads on a utility queue")
check("guard !path.hasPrefix(bundle)" in src, "the app bundle's own files are not recorded")
check("SilverspotReadAhead.swift in Sources" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "the app builds it")

HARNESS = r'''
import Foundation
var failed = false
func expect(_ c: Bool, _ w: String) { if !c { print("FAIL " + w); failed = true } }
typealias S = SilverspotReadAhead
let home = "/var/mobile/Containers/Data/Application/AAAA"
expect(S.stored(home + "/Documents/wine/drive_c/g.pak", home: home) == "~/Documents/wine/drive_c/g.pak", "relative")
expect(S.stored("/private" + home + "/Documents/x", home: home) == "~/Documents/x", "/private alias")
expect(S.stored("/private/var/mobile/Library/Mobile Documents/ext/g.pak", home: home) == "/private/var/mobile/Library/Mobile Documents/ext/g.pak", "external stays")
expect(S.resolved("~/Documents/x", home: "/new/home") == "/new/home/Documents/x", "resolved under the new home")
expect(S.enabled(setting: nil, fastStarts: true) && !S.enabled(setting: nil, fastStarts: false) && !S.enabled(setting: "0", fastStarts: true)
       && S.enabled(setting: "1", fastStarts: false), "on with fast-starts, 0 off, 1 on")
expect(S.shouldWarm(on: true, already: [], game: "a", running: false, lowPower: false, hot: false)
       && !S.shouldWarm(on: true, already: ["a"], game: "a", running: false, lowPower: false, hot: false)
       && !S.shouldWarm(on: true, already: ["a", "b"], game: "c", running: false, lowPower: false, hot: false)
       && !S.shouldWarm(on: false, already: [], game: "a", running: false, lowPower: false, hot: false)
       && !S.shouldWarm(on: true, already: [], game: "a", running: true, lowPower: false, hot: false)
       && !S.shouldWarm(on: true, already: [], game: "a", running: false, lowPower: true, hot: false)
       && !S.shouldWarm(on: true, already: [], game: "a", running: false, lowPower: false, hot: true), "before the tap: the rule")
// This process's open files include one we open now.
let tmp = NSTemporaryDirectory() + "readahead-check"
FileManager.default.createFile(atPath: tmp, contents: Data(count: 1 << 17))
let fd = open(tmp, O_RDONLY)
let paths = S.openPaths()
expect(paths.contains { $0.hasSuffix("readahead-check") }, "open files are listed (\(paths.count))")
close(fd)
exit(failed ? 1 : 0)
'''
if sys.platform != "darwin":
    print("SKIP the path steps: xcrun swiftc is on macOS")
else:
    part = src.split("    // MARK: Hooks (SilverspotLaunchTimeline)", 1)[0] + src.split("    // MARK: Files", 1)[1]
    part = part.replace(ON, "")
    # The recording pieces in between (proc_pidinfo, F_GETPATH) are what the harness exercises: keep them.
    rec = src.split("    private typealias PidInfo", 1)[1].split("    // MARK: Replay", 1)[0]
    part = part.replace("    // MARK: Files", "") .rstrip().rstrip("}") + "\n    private typealias PidInfo" + rec + "}\n"
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        (t / "main.swift").write_text(HARNESS)
        (t / "ra.swift").write_text(part)
        b = subprocess.run(["xcrun", "swiftc", "-swift-version", "5", "-o", str(t / "run"), str(t / "main.swift"), str(t / "ra.swift")],
                           capture_output=True, text=True)
        check(b.returncode == 0, "the path code builds" + ("" if b.returncode == 0 else ": " + b.stderr[-1500:]))
        if b.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the path steps")
sys.exit(0 if ok else 1)
