#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): Graphics: Automatic (brief G3; app/Madeira/SilverspotGraphicsAuto.swift). Off by default and in the catalog;
# its lines are Silverspot's defaults (so a game's own lines win) and name only keys SilverspotD3D.h and WineProcessBridge read; and,
# where swiftc runs, the choice: measured list, then the Direct3D-version rule, then the other backend after a start with no picture,
# and the default after two.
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


src = (APP / "SilverspotGraphicsAuto.swift").read_text()
defaults = (APP / "SilverspotDefaults.swift").read_text()
d3d = (APP / "SilverspotD3D.h").read_text()
bridge = (APP / "WineProcessBridge.m").read_text()
cat = (APP / "ConfigCatalog.generated.swift").read_text()
check("out += SilverspotGraphicsAuto.linesAtStart()" in defaults, "its lines go into Silverspot's defaults (bcd.cfg and the game's lines win)")
check('guard MadeiraConfig.get(key) == "1", vulkanBackendReady,' in src, "off unless graphics-auto = 1, and only with the Vulkan backend")
check('profile.get(key) != "0", (profile.get("d3d") ?? "").isEmpty, (profile.get("d3d12") ?? "").isEmpty' in src,
      "a game's own d3d or d3d12 line, or graphics-auto = 0, leaves it alone")
m = re.search(r'ConfigOption\(key: "graphics-auto".*?defaultValue: "(\d)"', cat)
check(m is not None and m.group(1) == "0", "graphics-auto is in the catalog, default off")
keys = set(re.findall(r'\("(\w+)", "\w+"\)', src.split("var lines:", 1)[1].split("var words", 1)[0]))
check(keys == {"d3d", "d3d12", "vulkan"}, f"it writes only d3d, d3d12 and vulkan ({sorted(keys)})")
check('d3dKey = "d3d", *const d3d12Key = "d3d12"' in d3d and '!strcmp(d3d, "dxvk")' in d3d and '!strcmp(d3d12, "vkd3d")' in d3d,
      "SilverspotD3D.h reads d3d = dxvk and d3d12 = vkd3d")
check('madeira_cfg_get("vulkan", want, sizeof(want))' in bridge and '"kosmickrisp"' in bridge, "WineProcessBridge reads vulkan = kosmickrisp")
check("vulkan/silverspot/arm64ec-windows/d3d11.dll" in src
      and "gl/libvulkan_kosmickrisp.dylib" in src and "supportsFamily(.metal4)" in src, "the same readiness as the game page's rows")
check("static let measured: [Int: Backend] = [:]" in src or re.search(r"static let measured: \[Int: Backend\] = \[\n", src) is not None,
      "the measured list is there (filled from device A/B tests)")

HARNESS = r'''
import Foundation
enum SilverspotLaunchTimeline {
    struct Record { var date: Date; var stages: [String: Double]; var ended: String }
}
var failed = false
func expect(_ c: Bool, _ what: String) { if !c { print("FAIL " + what); failed = true } }
typealias A = SilverspotGraphicsAuto
let t0 = Date(timeIntervalSince1970: 1_000_000)
// First start of a Direct3D 9 game: the rule.
var m = A.decide(appID: 42, version: .d3d9, memory: nil, records: [], program: "/g/a.exe")
expect(m.backend == .dxvk && m.why.contains("rule"), "Direct3D 9 goes to DXVK first (\(m))")
// Direct3D 11 and 12 keep the default.
expect(A.decide(appID: 1, version: .d3d11, memory: nil, records: [], program: "/g").backend == .dxmt, "Direct3D 11: DXMT")
expect(A.decide(appID: 1, version: .d3d12, memory: nil, records: [], program: "/g").backend == .d3d12, "Direct3D 12: the default")
// A start with a picture keeps it.
m.startedAt = t0
var ok1 = A.decide(appID: 42, version: .d3d9, memory: m, records: [.init(date: t0 + 1, stages: ["first-frame": 9], ended: "closed")], program: "/g/a.exe")
expect(ok1.backend == .dxvk && ok1.failures == 0, "a start with a picture keeps DXVK")
// A start without one tries the other; a second goes back to the default for good.
var bad = A.decide(appID: 42, version: .d3d9, memory: m, records: [.init(date: t0 + 1, stages: ["wine": 2], ended: "closed")], program: "/g/a.exe")
expect(bad.backend == .dxmt && bad.failures == 1, "no picture: the other backend (\(bad))")
bad.startedAt = t0 + 100
let gone = A.decide(appID: 42, version: .d3d9, memory: bad, records: [.init(date: t0 + 101, stages: [:], ended: "timeout")], program: "/g/a.exe")
expect(gone.gaveUp && gone.backend == .dxmt, "two starts without a picture: the default, for good")
let later = A.decide(appID: 42, version: .d3d9, memory: gone, records: [], program: "/g/a.exe")
expect(later.backend == .dxmt && later.gaveUp, "and it stays there")
// No record yet (the app was closed mid-start): nothing changes.
let none = A.decide(appID: 42, version: .d3d9, memory: m, records: [], program: "/g/a.exe")
expect(none.backend == .dxvk && none.failures == 0, "no record: unchanged")
// Another program (an update moved the exe) starts afresh.
let moved = A.decide(appID: 42, version: .d3d11, memory: gone, records: [], program: "/g/b.exe")
expect(!moved.gaveUp && moved.backend == .dxmt, "another program starts afresh")
expect(A.Backend.dxvk.lines.map { $0.0 } == ["d3d", "vulkan"] && A.Backend.dxmt.lines.isEmpty && A.Backend.vkd3d.other == .d3d12, "lines")
exit(failed ? 1 : 0)
'''
part = src.split("    // MARK: At a start", 1)[0] + "}\n"
part = part.replace("import Metal\n", "")
if sys.platform != "darwin":
    print("SKIP the choice's steps: xcrun swiftc is on macOS")
else:
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        (t / "main.swift").write_text(HARNESS)
        (t / "auto.swift").write_text(part)
        b = subprocess.run(["xcrun", "swiftc", "-swift-version", "5", "-o", str(t / "run"), str(t / "main.swift"), str(t / "auto.swift"),
                            str(APP / "BCDGraphicsScan.swift")], capture_output=True, text=True)
        check(b.returncode == 0, "the choice builds" + ("" if b.returncode == 0 else ": " + b.stderr[-1500:]))
        if b.returncode == 0:
            r = subprocess.run([str(t / "run")], capture_output=True, text=True)
            print(r.stdout, end="")
            check(r.returncode == 0, "the choice's steps")
sys.exit(0 if ok else 1)
