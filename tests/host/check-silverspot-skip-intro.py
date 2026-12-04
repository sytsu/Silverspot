#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): skipping intro videos (app/Madeira/SilverspotSkipIntro.swift). On a Mac the rules are compiled alone and
# run: a game file line wins, Source games get -novid on, the table's games are off until turned on, flags are not added twice, a
# hide rule renames files and puts them back, and paths that leave the game's folder are refused. Everywhere: the hooks are in place.
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ok = True


def check(cond, what, detail=None):
    global ok
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or detail is None else f"\n{detail}"))
    ok = ok and cond


src = (APP / "SilverspotSkipIntro.swift").read_text()
check("SilverspotSkipIntro.applyAtStart()" in (APP / "SilverspotFastLoad.swift").read_text(), "each start applies the game's rule")
check("silverspotSkipIntroRow(game)" in (APP / "SilverspotPrepare.swift").read_text(), "the game page shows the switch")
check("silverspotSkipIntroSet(setting, to: value, for: game)" in (APP / "SilverspotBackend.swift").read_text(), "the switch is handled")
check("SilverspotSkipIntro.swift" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "the Xcode project builds it")

HARNESS = r'''
import Foundation
var failed = false
func expect(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { failed = true } }
typealias S = SilverspotSkipIntro
let tmp = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("skipintro-\(getpid())")
let fm = FileManager.default
let source = tmp.appendingPathComponent("steamapps/common/Half-Life 2")
try! fm.createDirectory(at: source.appendingPathComponent("bin"), withIntermediateDirectories: true)
fm.createFile(atPath: source.appendingPathComponent("bin/engine.dll").path, contents: Data())
let other = tmp.appendingPathComponent("steamapps/common/Borderlands 2")
try! fm.createDirectory(at: other.appendingPathComponent("Binaries/Win32"), withIntermediateDirectories: true)
expect(S.root(ofProgram: other.appendingPathComponent("Binaries/Win32/Borderlands2.exe")).path == other.path, "a Steam game's root is steamapps/common/<name>")
expect(S.decide(line: nil, appID: 220, root: source) == S.Decision(rule: .args("-novid"), on: true, source: "Source engine"), "Source: -novid, on")
expect(S.decide(line: "0", appID: 220, root: source)?.on == false, "Source turned off by the game's line")
expect(S.decide(line: nil, appID: 49520, root: other) == S.Decision(rule: .args("-nostartupmovies"), on: false, source: "Silverspot's list"), "the table: off until turned on")
expect(S.decide(line: "1", appID: 49520, root: other)?.on == true, "the table turned on")
expect(S.decide(line: nil, appID: 1, root: other) == nil, "no rule: no switch")
expect(S.decide(line: "args: -skipintro", appID: 1, root: other) == S.Decision(rule: .args("-skipintro"), on: true, source: "the game's file"), "the game's own flags win")
expect(S.Rule.parse("hide:../x.mp4") == nil && S.Rule.parse("hide:/etc/x") == nil, "a path out of the game's folder is refused")
expect(S.arguments("-windowed -novid", adding: "-novid") == "-windowed -novid", "a flag already there is not added again")
expect(S.arguments("", adding: "-novid") == "-novid" && S.arguments("-a", adding: "-b -c") == "-a -b -c", "flags go after the game's own")
let movies = other.appendingPathComponent("Movies")
try! fm.createDirectory(at: movies, withIntermediateDirectories: true)
fm.createFile(atPath: movies.appendingPathComponent("logo.bik").path, contents: Data([1]))
guard case .hide(let paths)? = S.Rule.parse("hide: Movies/logo.bik; Movies/missing.bik") else { expect(false, "hide parses"); exit(1) }
expect(S.hide(paths, in: other, true) == 1 && fm.fileExists(atPath: movies.appendingPathComponent("logo.bik.silverspot-hidden").path), "hide renames the file")
expect(S.hide(paths, in: other, true) == 0, "hiding again changes nothing")
expect(S.hide(paths, in: other, false) == 1 && fm.fileExists(atPath: movies.appendingPathComponent("logo.bik").path), "off puts it back")
try? fm.removeItem(at: tmp)
exit(failed ? 1 : 0)
'''

swiftc = shutil.which("xcrun")
if not swiftc:
    print("skip the compiled rules: no xcrun (they run on the Mac build)")
else:
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        (t / "Rules.swift").write_text(src.split("// MARK: - At a start", 1)[0])
        (t / "main.swift").write_text(HARNESS)
        b = subprocess.run(["xcrun", "swiftc", "-swift-version", "5", "-o", str(t / "rules"), str(t / "Rules.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        check(b.returncode == 0, "the rules compile alone", b.stderr[-1500:])
        if b.returncode == 0:
            r = subprocess.run([str(t / "rules")], capture_output=True, text=True, timeout=60)
            print(r.stdout, end="")
            check(r.returncode == 0, "the rules hold")
sys.exit(0 if ok else 1)
