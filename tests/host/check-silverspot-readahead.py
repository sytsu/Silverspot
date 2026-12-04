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
check(m is not None and m.group(1) == "0", "readahead is in the catalog, default off")
check('static var on: Bool { MadeiraConfig.get(key) == "1" }' in src and "guard Self.on," in src, "nothing runs without readahead = 1")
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
    part = part.replace("    static var on: Bool { MadeiraConfig.get(key) == \"1\" }\n", "")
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
