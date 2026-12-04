#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): Steam download pace (brief D1; app/Madeira/SilverspotDownloadPace.swift). The downloader's hooks are in
# place, the catalog has the keys, and (where swiftc runs) the controller's steps: fixed numbers stay, auto climbs while faster and
# backs off on a slower step or on failures.
import os
import pathlib
import shutil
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


pace = (APP / "SilverspotDownloadPace.swift").read_text()
dd = (APP / "SwiftSteam/Content/DepotDownloader.swift").read_text()
check("config.httpMaximumConnectionsPerHost = SilverspotDownloadPace.connectionsPerHost" in dd, "URLSession has room for the chunks")
check("allowsConstrainedNetworkAccess = SilverspotDownloadPace.allowsLowData" in dd and "allowsExpensiveNetworkAccess = SilverspotDownloadPace.allowsCellular" in dd,
      "Low Data Mode and cellular follow bcd.cfg")
check("let pace = SilverspotDownloadPace(fixed: gentleChunks)" in dd and "let paced = gentleChunks == nil && peer?.serves(plan.depotID) != true" in dd,
      "a slow drive's and a PC's numbers are kept")
check("let want = pace.done(bytes: bytes)" in dd and "if paced { while inFlight < want, next < work.count { enqueue() } } else { enqueue() }" in dd,
      "the loop keeps the pace's number in flight")
check("SteamLog.event(pace.summary(app: app.appID))" in dd, "each download logs its numbers")
check("SilverspotDownloadPace.active?.fetched(host: host" in dd and "SilverspotDownloadPace.active?.failed(host: host)" in dd, "per-server times and failures")
check(all(w not in pace for w in ("MadeiraConfig", "LogStore", "import UIKit", "import SwiftUI")),
      "Foundation only (the Steam library check builds it with the downloader)")
check("app / 'SilverspotDownloadPace.swift'" in (R / "tests/host/check-steam-library.py").read_text(), "the Steam library check builds it")
check('SilverspotDownloadPace.setting = { MadeiraConfig.get("env." + $0)' in (APP / "MadeiraApp.swift").read_text(), "the app reads bcd.cfg")
cat = (APP / "ConfigCatalog.generated.swift").read_text()
for k in ("env.SILVERSPOT_DOWNLOAD_CONCURRENCY", "env.SILVERSPOT_DOWNLOAD_LOW_DATA", "env.SILVERSPOT_DOWNLOAD_CELLULAR"):
    check(f'key: "{k}"' in cat, f"{k} is in the catalog")
check('"SILVERSPOT_DOWNLOAD_CONCURRENCY"' in pace, "the key the catalog names is the one read")

HARNESS = r'''
import Foundation
enum SteamLog { static func event(_ s: String) {} }
var failed = false
func expect(_ c: Bool, _ what: String) { if !c { print("FAIL " + what); failed = true } }
typealias P = SilverspotDownloadPace
expect(P.mode(nil) == .fixed(8) && P.mode("") == .fixed(8) && P.mode("16") == .fixed(16) && P.mode(" AUTO ") == .auto
       && P.mode("0") == .fixed(8) && P.mode("99") == .fixed(8), "values")
let fixed = P(fixed: nil, mode: .fixed(16))
var t = Date()
for _ in 0..<100 { t += 1; expect(fixed.done(bytes: 1_000_000, now: t) == 16, "a fixed number stays") }
let gentle = P(fixed: 2, mode: .auto)
expect(gentle.current == 2, "a slow drive's number wins over auto")
// Auto: faster each window up to the ceiling.
let up = P(fixed: nil, mode: .auto)
var now = Date(), rate = 10_000_000.0
for _ in 0..<12 { now += 4.1; rate *= 1.2; up.done(bytes: UInt64(rate * 4.1), now: now) }
expect(up.current == 24, "auto climbs to 24 while faster (\(up.current))")
// Auto: a step that is slower goes back and stays.
let back = P(fixed: nil, mode: .auto)
now = Date()
back.done(bytes: 40_000_000, now: now + 4.1)      // first window: 8 -> 12
back.done(bytes: 60_000_000, now: now + 8.2)      // faster: 12 -> 16
back.done(bytes: 20_000_000, now: now + 12.3)     // much slower: 16 -> 12, settled
back.done(bytes: 90_000_000, now: now + 16.4)
expect(back.current == 12, "auto backs off after a slower step and stays (\(back.current))")
// Failures in a window back off.
let fails = P(fixed: nil, mode: .auto)
now = Date()
fails.done(bytes: 40_000_000, now: now + 4.1)
fails.failed(host: "https://a"); fails.failed(host: "https://a")
fails.done(bytes: 80_000_000, now: now + 8.2)
expect(fails.current == 8, "two failures in a step back off (\(fails.current))")
fails.fetched(host: "https://cache1.steamcontent.com", bytes: 1000, waitNanos: 40_000_000, workNanos: 2_000_000)
let line = fails.summary(app: 620)
expect(line.hasPrefix("[steam-download] app=620 ") && line.contains("cache1.steamcontent.com:1/40ms/0") && line.contains("in-flight=8->8 (auto)"), line)
exit(failed ? 1 : 0)
'''
swiftc = os.environ.get("SWIFTC") or shutil.which("swiftc")
cmd = ["xcrun", "swiftc"] if sys.platform == "darwin" else ([swiftc] if swiftc else None)
if cmd is None:
    print("SKIP the controller's steps: no swiftc")
else:
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        (t / "main.swift").write_text(HARNESS)
        b = subprocess.run(cmd + ["-swift-version", "5", "-o", str(t / "run"), str(t / "main.swift"), str(APP / "SilverspotDownloadPace.swift")],
                           capture_output=True, text=True)
        check(b.returncode == 0, "the controller builds" + ("" if b.returncode == 0 else ": " + b.stderr[-1500:]))
        if b.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the controller's steps")
sys.exit(0 if ok else 1)
