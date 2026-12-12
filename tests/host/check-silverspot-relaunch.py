#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): runs of several starts across Silverspot's restarts (app/Madeira/SilverspotRelaunch.swift).
# BCD starts one Wine session per run of the app (env.MADEIRA_ONE_SESSION_PER_RUN, default on). Prepare every game, Prepare's
# ahead-of-time stage (a session of its own before the game's) and the A/B measurement start more than one, so each saves where it
# is, asks for the restart BCD already asks for, and goes on by itself when Silverspot opens again; a run saved over 6 h ago is
# dropped (the A/B puts its switch back).
# 1. Wiring, read from the sources. 2. Where swiftc is (macOS): the pure parts on cases (BCD_PREVIEW leaves the app side out).
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
A = R / "app/Madeira"
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + (("\n" + detail) if detail and not cond else ""))
    failures += 0 if cond else 1


rl = (A / "SilverspotRelaunch.swift").read_text()
check(rl.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "SPDX header and date")
check("static let maxAge: TimeInterval = 6 * 3600" in rl, "a run saved over 6 h ago is old")
check("sessionsThisRun > 0 && onePerRun" in rl and 'MadeiraConfig.flag("MADEIRA_ONE_SESSION_PER_RUN")' in rl
      and "LibraryModel.sessionsThisRun" in rl, "a restart is needed after a session, while BCD's one-session rule is on")
check("now >= saved && now.timeIntervalSince(saved) <= maxAge" in rl, "fresh: not older than maxAge, and a clock set back counts as old")
check("LibraryModel.shared.restartNotice = message" in rl, "the question is BCD's own restart question")
check("guard UIApplication.shared.applicationState != .active else { return }" in rl and 'identifier: "silverspot.relaunch"' in rl,
      "with Silverspot not in front (a Prepare with the phone locked), a notification asks too")
check(rl.index("#if !BCD_PREVIEW\nimport UIKit") < rl.index("enum SilverspotRelaunch"), "UIKit only outside the preview (the pure part builds alone)")
check(rl.index("#if !BCD_PREVIEW") < rl.index("@MainActor static var needed"), "the app side stays out of the preview build")
check("SilverspotPrepare.shared.resumeSaved(agreed: agreed)" in rl and "SilverspotABTest.shared.resumeSaved(agreed: agreed)" in rl, "both runs go on at launch")
check("(!games.isEmpty && BCDLiveStore.shared.canLaunch) || tries >= 12" in rl,
      "a game is looked up once the library has loaded and Play is connected (about a minute at most)")
# Play on a game while BCD needs a restart: it starts by itself when Silverspot opens again within 5 minutes.
check("static let playMaxAge: TimeInterval = 5 * 60" in rl and "now >= saved && now.timeIntervalSince(saved) <= playMaxAge" in rl, "a held Play keeps 5 minutes")
i = rl.find("static func rememberPlay(")
check(i > 0 and "guard needed else { return }" in rl[i:rl.find("\n    }\n", i)], "only a Play BCD is about to hold is remembered")
i = rl.find("static func resumeAtLaunch() {")
body = rl[i:rl.find("\n    }\n", i)]
check(body.find("UserDefaults.standard.removeObject(forKey: playKey)") < body.find("playFresh(") < body.find("BCDLiveStore.shared.play(found)")
      < body.rfind("return\n") < body.find("SilverspotPrepare.shared.resumeSaved(agreed: agreed)"),
      "at launch: a held Play is used once, starts first, and Prepare's list and a measurement wait for the next opening")
# Silverspot (2026-12-12): no game starts without a tap in this run of the app, except right after "Close Silverspot" on the restart question.
check(body.startswith("static func resumeAtLaunch() {\n        let agreed = takeAgreed()"), "at launch: whether the player agreed to the restart is read first")
check("if how == .start { BCDLiveStore.shared.play(found); return }" in body
      and body.find("if how == .start {") < body.find('SilverspotRelaunch.confirm("Start \\(found.title)?"') < body.find("guard yes == true"),
      "a held Play starts by itself only after the agreed restart; else it asks")
check("static func atLaunch(fresh: Bool, agreed: Bool) -> AtLaunch { !fresh ? .drop : agreed ? .start : .ask }" in rl
      and "static let agreedMaxAge: TimeInterval = 10 * 60" in rl, "the rule: old is dropped, agreed starts, anything else asks")
i = rl.find("private static func takeAgreed() -> Bool {")
check(i > 0 and "d.removeObject(forKey: agreedKey)" in rl[i:rl.find("\n    }\n", i)], "the agreement counts for one launch")
i = rl.find("static func confirm(")
cf = rl[i:rl.find("\n    }\n", i)]
check("if LibraryModel.shared.current != nil || tries >= 30 { answer(nil); return }" in cf and "BCDCrashPrompt.presenter()" in cf
      and "style: .cancel" in cf, "the question waits for a free screen, gives up when a game runs, and can be declined")
cv = (A / "ContentView.swift").read_text()
i = cv.find('Button("Close Silverspot") {')
check(i > 0 and cv.find("SilverspotRelaunch.noteAgreed()", i) < cv.find("exit(0)", i), "the classic restart question's Close notes the agreement")
lsx = (A / "BCDLiveStore.swift").read_text()
i = lsx.find("store.closeForRestart = {")
check(i > 0 and lsx.find("SilverspotRelaunch.noteAgreed()", i) < lsx.find("exit(0)", i), "BCD's restart question's Close notes it too")
check(rl.count("noteAgreed()") == 1 and cv.count("noteAgreed()") == 1 and lsx.count("noteAgreed()") == 1, "nothing else notes an agreement")
ls = (A / "BCDLiveStore.swift").read_text()
i = ls.find("    func play(_ game: BCDGame) {")
body = ls[i:ls.find("\n    }\n", i)]
check(body.find("guard !starting, library.current == nil else { return }") < body.find("SilverspotRelaunch.rememberPlay(game.id)") < body.find("starting = true"),
      "BCDLiveStore.play remembers it, after its own guards")
check("var canLaunch: Bool { launch != nil }" in ls, "BCDLiveStore says when Play is connected")
rw = (A / "SilverspotRewarm.swift").read_text()
i = rw.find("static func prepareNext() {")
body = rw[i:rw.find("\n    }\n", i)]
check("guard !SilverspotRelaunch.needed, !SilverspotRelaunch.startingAfterLaunch, SilverspotPrepare.shared.queue.isEmpty," in body
      and body.find("SilverspotRelaunch.needed") < body.find("SilverspotPrepare.shared.start("),
      "automatic re-warm only in a fresh run, and not over Prepare's list, a measurement or a held Play")
check("startingAfterLaunch = true" in rl and "startingAfterLaunch = false" in rl, "a held Play marks itself while it waits for the library")
links = (A / "SilverspotLinks.swift").read_text()
i = links.find("func start() {")
check(i > 0 and "SilverspotRelaunch.resumeAtLaunch()" in links[i:links.find("\n    }\n", i)], "at the first scene")

# The premise: BCD holds a second session and asks for the restart.
cv = (A / "ContentView.swift").read_text()
check(cv.count('if LibraryModel.sessionsThisRun > 0, MadeiraConfig.flag("MADEIRA_ONE_SESSION_PER_RUN") {') == 2
      and cv.count("library.restartNotice = LibraryModel.restartMessage") >= 2, "BCD still holds a second session in one run of the app")
cat = (A / "ConfigCatalog.generated.swift").read_text()
check(re.search(r'key: "env\.MADEIRA_ONE_SESSION_PER_RUN", [^\n]*defaultValue: "1"', cat) is not None, "and that is on by default")

pr = (A / "SilverspotPrepare.swift").read_text()
check("private(set) var queue: [String] = [] { didSet { saveQueue() } }" in pr and "private var warm: String? { didSet { saveQueue() } }" in pr,
      "Prepare's list is saved whenever it changes")
check('private static let queueKey = "silverspot.prepare.queue"' in pr and "UserDefaults.standard.removeObject(forKey: Self.queueKey)" in pr,
      "an empty list leaves nothing saved")
i = pr.find("func start(_ game: BCDGame, title: String) {")
body = pr[i:pr.find("\n    }\n", i)]
check("if SilverspotRelaunch.needed {" in body and body.find("if SilverspotRelaunch.needed {") < body.find("run = Run(")
      and "queue = SilverspotPrepareQueue.front(game.id, of: queue)" in body, "a Prepare that would be held goes first in the list, before it runs anything")
i = pr.find("private func startQueued(after seconds: Double) {")
body = pr[i:pr.find("\n    }\n", i)]
check("if SilverspotRelaunch.needed {" in body and "if !me.askedRelaunch {" in body and "SilverspotRelaunch.game(first)" in body
      and body.find("if SilverspotRelaunch.needed {") < body.find("SilverspotRelaunch.game(first)"),
      "the list asks once instead of taking a game it cannot start, and waits for the library at launch")
i = pr.find("private func takeNext() {")
body = pr[i:pr.find("\n    }\n", i)]
check("warmRun(game, title: game.title, aheadOfTime: false)" in body and "if warm == id {" in body,
      "a game whose ahead-of-time stage ran starts at once after the restart")
check("if aheadOfTime, SilverspotAOT.enabled," in pr, "and does not run the stage again")
i = pr.find("if !running, let plan = current.aot {")
body = pr[i:pr.find("BCDLiveStore.shared.play(game)", i)]
body = body[body.find("if SilverspotRelaunch.needed {"):]
check("if SilverspotRelaunch.needed {" in body and "warm = current.gameID" in body and body.find("warm = current.gameID") < body.find("self.run = nil")
      and "SilverspotPrepareTask.shared.end(success: true)" in body, "after the ahead-of-time stage, the game waits for the restart")
check("queue.removeAll()   // stopping one game stops \"Prepare every game\" too\n        warm = nil" in pr, "stopping forgets what was saved")
check('private static let pendingKey = "silverspot.prepare.pending"' in pr and "private static let pendingMaxAge: TimeInterval = 24 * 3600" in pr
      and "if age >= 0, age <= Self.pendingMaxAge { pending = ids }" in pr, "games downloaded while Silverspot was away are kept a day")
i = pr.find("func resumeSaved(agreed: Bool) {")
body = pr[i:pr.find("\n    }\n", i)]
check(i > 0 and body.count("startPending(after: 4)") == 2, "and offered at the next opening")
check("SilverspotRelaunch.atLaunch(fresh: n > 0 && SilverspotRelaunch.fresh(saved:" in body and body.count("UserDefaults.standard.removeObject(forKey: Self.queueKey)") == 2
      and "case .start: goOn()" in body and 'SilverspotRelaunch.confirm("Go on preparing' in body and "if yes { goOn(); return }" in body,
      "at launch: a list goes on after the agreed restart, asks otherwise, and an old or declined one is dropped")
i = pr.find("private func startPending(after seconds: Double) {")
body = pr[i:pr.find("\n    }\n", i)]
check(body.find('SilverspotRelaunch.confirm("Prepare \\(game.title) now?"') > 0
      and body.find("SilverspotRelaunch.confirm(") < body.find("guard let yes else { return }") < body.find("guard yes else {") < body.find("me.start(game, title: game.title)")
      and body.count("me.start(") == 1, "a finished download asks before it starts the game; not now starts nothing")

ab = (A / "SilverspotABTest.swift").read_text()
i = ab.find("private func begin() {")
body = ab[i:ab.find("\n    }\n", i)]
check(body.find("save(r)") < body.find("if SilverspotRelaunch.needed {") < body.find("r.lever.set(on)"),
      "the measurement saves itself before each start, and sets the switch only for a start that goes ahead")
check(ab.count("Self.clearSaved()") >= 3 and "static let savedKey = \"silverspot.ab.saved\"" in ab, "finished, stopped or too old: nothing saved")
i = ab.find("func resumeSaved(agreed: Bool) {")
body = ab[i:ab.find("\n    private func save", i)]
check(i > 0 and body.count("lever.restore(saved.original)") == 3, "an old or declined measurement or a missing game puts the switch back")
check(body.find("if agreed { goOn(); return }") < body.find('SilverspotRelaunch.confirm("Go on measuring') < body.find("if yes { goOn(); return }"),
      "a measurement goes on by itself only after the agreed restart; else it asks")
rows = (A / "SilverspotSettingsRows.swift").read_text()
check('title: "Offer to prepare a game after it downloads"' in rows and "Nothing starts until you say so." in rows, "the Settings row says it asks")
check("struct Saved: Codable, Equatable {" in ab and "var original: String?" in ab, "the switch as the player had it is saved too")
check('save: { (UserDefaults.standard.object(forKey: key) as? Bool).map { $0 ? "1" : "0" } }' in ab, "a Settings switch saves as 1, 0, or never set")

pq = (A / "SilverspotPrepareQueue.swift").read_text()
check("struct Saved: Codable, Equatable {" in pq and "static func front(" in pq, "the list's saved form")
check("between games it asks you to close it and open it again" in pq, "the Settings row says so")
rows = (A / "SilverspotSettingsRows.swift").read_text()
check("paused = p.preparing == nil && !p.queue.isEmpty && SilverspotRelaunch.needed" in rows and "paused: paused)" in rows,
      "the row says when the list waits for Silverspot to open again")

pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check(pbx.count("SilverspotRelaunch.swift") == 6, "in the Xcode project")
check("SilverspotRelaunch.swift" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
doc = R / "docs/silverspot/relaunch.md"
check(doc.is_file() and "MADEIRA_ONE_SESSION_PER_RUN" in doc.read_text(), "docs/silverspot/relaunch.md")
check("python3 tests/host/check-silverspot-relaunch.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs it")

if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
typealias L = SilverspotRelaunch
ok(!L.isNeeded(sessionsThisRun: 0, onePerRun: true) && L.isNeeded(sessionsThisRun: 1, onePerRun: true)
   && !L.isNeeded(sessionsThisRun: 3, onePerRun: false), "needed after a session, with the rule on")
let t = Date(timeIntervalSince1970: 1_000_000)
ok(L.fresh(saved: t, now: t) && L.fresh(saved: t, now: t.addingTimeInterval(6 * 3600)) && !L.fresh(saved: t, now: t.addingTimeInterval(6 * 3600 + 1))
   && !L.fresh(saved: t, now: t.addingTimeInterval(-60)), "fresh for 6 h; a clock set back is old")
ok(L.playFresh(saved: t, now: t.addingTimeInterval(300)) && !L.playFresh(saved: t, now: t.addingTimeInterval(301))
   && !L.playFresh(saved: t, now: t.addingTimeInterval(-1)), "a held Play: 5 minutes")
ok(L.agreed(at: t, now: t.addingTimeInterval(600)) && !L.agreed(at: t, now: t.addingTimeInterval(601)) && !L.agreed(at: nil, now: t)
   && !L.agreed(at: t, now: t.addingTimeInterval(-1)), "an agreed restart counts for 10 minutes")
ok(L.atLaunch(fresh: true, agreed: true) == .start && L.atLaunch(fresh: true, agreed: false) == .ask
   && L.atLaunch(fresh: false, agreed: true) == .drop && L.atLaunch(fresh: false, agreed: false) == .drop, "at launch: start, ask or drop")
ok(L.message(done: "A.", next: "B starts") == "A. Silverspot starts one game each time it opens: close it now and open it again, and B starts by itself.", "the words")
typealias Q = SilverspotPrepareQueue
ok(Q.front("b", of: ["a", "b", "c"]) == ["b", "a", "c"] && Q.front("x", of: []) == ["x"] && Q.front("a", of: ["a"]) == ["a"], "front: first, once")
let qs = Q.Saved(ids: ["a", "b"], warm: "a", saved: 12)
ok(Q.decode(Q.encode(qs)) == qs && Q.decode(nil) == nil && Q.decode(Data("x".utf8)) == nil, "the list round-trips; junk reads as nothing")
let s = SilverspotAB.Saved(game: "g", sw: "pso-archive", original: nil, index: 2,
                           samples: [SilverspotAB.Sample(on: false, loaded: true, toLoaded: 12.5, stutters: 3, seconds: 140, code: 80)], saved: 99)
ok(SilverspotAB.decode(SilverspotAB.encode(s)) == s, "the measurement round-trips, an unset original too")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "main.swift").write_text(test)
        files = [str(A / n) for n in ("SilverspotRelaunch.swift", "SilverspotPrepareQueue.swift", "SilverspotABTest.swift")]
        r = subprocess.run(["xcrun", "swiftc", "-D", "BCD_PREVIEW", "-O", "-o", str(t / "run"), *files, str(t / "main.swift")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "the pure parts compile alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the pure parts on cases", r.stderr[-1000:])

print("all good" if failures == 0 else "FAILED")
sys.exit(1 if failures else 0)
