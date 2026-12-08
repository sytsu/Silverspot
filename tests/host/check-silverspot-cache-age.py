#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): translation cache files no start uses are removed (app/Madeira/SilverspotCacheAge.swift).
# 1. Wiring: LogStore hands it every line; SilverspotFastLoad prunes before Wine starts, before the cache's folder is exported;
#    the catalog switch (translation-cache-age, automatic with experimental-speed), the Xcode project, docs, CHANGES, the IPA build.
# 2. The bucket parser agrees with the cache's own log line and file name (build/fex-ircache/SilverspotIRCache.cpp).
# 3. Where swiftc is (macOS): the pure part compiled alone (BCD_PREVIEW leaves the app part out) and run on cases.
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + (("\n" + detail) if detail and not cond else ""))
    failures += 0 if cond else 1


src = (R / "app/Madeira/SilverspotCacheAge.swift").read_text()
check(src.startswith("// SPDX-License-Identifier: GPL-3.0-only\n// Silverspot (2026-12-08)"), "SPDX header and date")
log = (R / "app/Madeira/LogStore.swift").read_text()
h = log[log.index("func handleRawLine"):]
check("SilverspotCacheAge.line(raw)" in h[:h.index("\n    }\n")], "LogStore.handleRawLine hands it every line")
fl = (R / "app/Madeira/SilverspotFastLoad.swift").read_text()
check("SilverspotCacheAge.pruneAtStart()" in fl, "SilverspotFastLoad prunes at start")
check(fl.index("SilverspotCacheAge.pruneAtStart()") < fl.index("setenv(SilverspotTranslationCache.env"),
      "before the cache's folder is exported (nothing has a file open)")
cat = (R / "build/tools/gen-config-catalog.py").read_text()
gen = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check('"translation-cache-age"' in cat and 'key: "translation-cache-age"' in gen, "catalog switch, generated")
check('MadeiraConfig.get("translation-cache-age")' in src and "SilverspotTranslationCache.experimentalSpeed" in src,
      "the switch, automatic with experimental-speed")
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check(pbx.count("SilverspotCacheAge.swift") == 6, "in the Xcode project")
doc = R / "docs/silverspot/cache-identity.md"
check(doc.exists() and "SilverspotCacheAge.swift" in doc.read_text() and "translation-cache-age" in doc.read_text(), "documented")
check("SilverspotCacheAge.swift" in (R / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md has it")
check("python3 tests/host/check-silverspot-cache-age.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs it")

cpp = (R / "build/fex-ircache/SilverspotIRCache.cpp").read_text()
check('"[ircache] silverspot-ircache-v1 on: {} blocks kept from earlier runs, {} KB, bucket {:016x}' in cpp,
      "the cache's line names its bucket as 16 hex digits")
check('Path += CTX->Config.Is64BitMode() ? "x64-" : "x86-";' in cpp and 'fextl::fmt::format("{:016x}.ssir", Bucket)' in cpp,
      "and its files are x64-/x86-<16 hex>.ssir")
check('"[ircache-age] removed' in src and "translation-cache-age = 0 keeps them" in src, "logs what it removed and how to stop it")

if not shutil.which("xcrun"):
    print("SKIP the Swift run: no xcrun swiftc here (macOS CI runs it)")
else:
    test = r'''
import Foundation
typealias A = SilverspotCacheAge
var bad = 0
func ok(_ c: Bool, _ what: String) { print((c ? "ok   " : "FAIL ") + what); if !c { bad += 1 } }
let day = 86_400.0
let now = 1_000 * day
ok(A.bucket(line: "[ircache] silverspot-ircache-v1 on: 12 blocks kept from earlier runs, 40 KB, bucket 00ab12cd34ef5678 (by build)") == "00ab12cd34ef5678",
   "the bucket of the cache's line")
ok(A.bucket(line: "[ircache] 3 blocks from earlier runs reused (1 new, 0 changed since)") == nil, "not of other [ircache] lines")
ok(A.bucket(line: "[ircache] silverspot-ircache-v1 on: 1 blocks, bucket 12ab") == nil, "not of a short one")
ok(A.bucket(file: "x64-00AB12CD34EF5678.ssir") == "00ab12cd34ef5678" && A.bucket(file: "x86-00ab12cd34ef5678.ssir") == "00ab12cd34ef5678",
   "the bucket of x64- and x86- files, any case")
ok(A.bucket(file: "notes.txt") == nil && A.bucket(file: "x64-zz.ssir") == nil && A.bucket(file: "arm-00ab12cd34ef5678.ssir") == nil,
   "no bucket for other files")
let mb: Int64 = 1 << 20
var p = A.plan(files: [("x64-aaaaaaaaaaaaaaaa.ssir", 10 * mb), ("x64-bbbbbbbbbbbbbbbb.ssir", 5 * mb), ("readme.txt", 1)],
               lastUsed: ["aaaaaaaaaaaaaaaa": now - 31 * day, "bbbbbbbbbbbbbbbb": now - 2 * day], now: now)
ok(p.remove == ["x64-aaaaaaaaaaaaaaaa.ssir"] && p.freed == 10 * mb, "a file no start used for 30 days goes; a recent one and other files stay")
ok(p.lastUsed == ["bbbbbbbbbbbbbbbb": now - 2 * day], "a bucket with no file left is forgotten")
p = A.plan(files: [("x64-cccccccccccccccc.ssir", 10 * mb)], lastUsed: [:], now: now)
ok(p.remove.isEmpty && p.lastUsed["cccccccccccccccc"] == now, "a file never seen counts as used now: it gets its 30 days")
p = A.plan(files: [("x64-aaaaaaaaaaaaaaaa.ssir", 10 * mb), ("x86-aaaaaaaaaaaaaaaa.ssir", 1 * mb)],
           lastUsed: ["aaaaaaaaaaaaaaaa": now - 40 * day], now: now)
ok(p.remove == ["x64-aaaaaaaaaaaaaaaa.ssir", "x86-aaaaaaaaaaaaaaaa.ssir"] && p.lastUsed.isEmpty, "both modules' files of a stale bucket")
let files: [(name: String, bytes: Int64)] = [("x64-1111111111111111.ssir", 6 * mb), ("x64-2222222222222222.ssir", 6 * mb),
                                              ("x64-3333333333333333.ssir", 6 * mb)]
let used = ["1111111111111111": now - 10 * day, "2222222222222222": now - 5 * day, "3333333333333333": now - 2 * day]
p = A.plan(files: files, lastUsed: used, now: now, cap: 13 * mb)
ok(p.remove == ["x64-1111111111111111.ssir"] && p.freed == 6 * mb, "over the cap: the least recently used go until under it")
p = A.plan(files: files, lastUsed: used, now: now, cap: 1 * mb)
ok(p.remove == ["x64-1111111111111111.ssir", "x64-2222222222222222.ssir", "x64-3333333333333333.ssir"], "all of them, under a tiny cap, when none is recent")
p = A.plan(files: files, lastUsed: ["1111111111111111": now - 10 * day, "2222222222222222": now - 3600, "3333333333333333": now - 60],
           now: now, cap: 1 * mb)
ok(p.remove == ["x64-1111111111111111.ssir"], "but never one used in the last day")
p = A.plan(files: files, lastUsed: used, now: now)
ok(p.remove.isEmpty, "under 2 GB and 30 days: nothing goes")
ok(A.enabled(setting: "1", experimentalSpeed: false) && !A.enabled(setting: "0", experimentalSpeed: true)
   && A.enabled(setting: nil, experimentalSpeed: true) && !A.enabled(setting: "", experimentalSpeed: false), "the switch")
exit(bad == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "age.swift").write_text(src)
        (t / "main.swift").write_text(test)
        r = subprocess.run(["xcrun", "swiftc", "-D", "BCD_PREVIEW", "-O", "-o", str(t / "run"), str(t / "age.swift"), str(t / "main.swift")],
                           capture_output=True, text=True)
        check(r.returncode == 0, "the pure part compiles alone", r.stderr[-2000:])
        if r.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the pure part on cases", r.stderr[-1000:])

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
