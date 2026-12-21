#!/usr/bin/env python3
"""Silverspot (build 95): the mouse-look stick.

A touch stick that moves the mouse, for a game that turns its camera with the mouse and does not read the touch
controller. It is stored as TouchControl.mouseLook with the action `.none`: no switch over the stored actions
changes (tests/fixtures/classic-touch-control.swift.txt switches over all of them), and a build before 95 reads it
as an unbound control. It is drawn as a stick (BCDTouchAction.keyStick(.mouse)) and holds no key; its thumb's
deflection is a speed (BCDTouchRules.lookMotion) that BCDLookStick (BCDTouchLive.swift) posts as relative mouse
motion while the thumb is off centre.

Static: the stored actions gain no case, the conversion keeps the field both ways, the editor offers it,
BCDLookStick posts through HardwareInput.postRelative and stops when the thumb lets go, the release workflow runs
this check.
Behaviour (swiftc on the host; --require-swift makes its absence a failure): BCDTouchPress on the look stick
reports the deflection, clamped to the ring, and never a key; lifting reports 0, 0; the speed curve; the stored
control round-trips through the editor's values, JSON and a shared layout file; the WASD stick is unchanged.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

R = Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
ap = argparse.ArgumentParser()
ap.add_argument("--require-swift", action="store_true")
args = ap.parse_args()

failures = 0


def check(ok, label, detail=""):
    global failures
    print(("PASS: " if ok else "FAIL: ") + label + (f" ({detail})" if detail and not ok else ""))
    if not ok:
        failures += 1


def read(name):
    return (APP / name).read_text()


content = read("ContentView.swift")
core = read("BCDTouchCore.swift")
live = read("BCDTouchLive.swift")
controls = read("BCDTouchControls.swift")
editor = read("BCDTouchEditor.swift")
workflow = (R / ".github/workflows/build-ipa.yml").read_text()

# ---------------------------------------------------------------- static
actions = content[content.index("enum ControlAction: Codable"):content.index("final class TouchControlsModel")]
stored_actions = actions[:actions.index("struct TouchControl:")]
check("var mouseLook: Bool?" in actions, "a stored control can be the mouse-look stick")
check("mouseLook" not in stored_actions and "joystickMouse" not in stored_actions, "the stored actions gain no case")
check("case mouse" in core and "case .mouse: return []" in core, "the look stick is a key stick that holds no key")
check("case .keyStick(.mouse): return .none" in live
      and "var bcdAction: BCDTouchAction { mouseLook == true ? .keyStick(.mouse) : BCDTouchAction(stored: action) }" in live
      and "action: c.bcdAction, padLink:" in live and "c.mouseLook = action == .keyStick(.mouse) ? true : nil" in live,
      "stored and drawn values convert both ways")
check("$0.action = action.stored; $0.mouseLook = action == .keyStick(.mouse) ? true : nil" in live,
      "choosing an action in the editor sets or clears the field")
check('("Mouse look", .keyStick(.mouse))' in editor, "the editor offers it with the sticks")
check("func look(dx: Double, dy: Double)" in controls and "p.look = { [weak self] x, y in self?.input?.look(dx: x, dy: y) }" in controls,
      "the key surface hands the deflection to the input")
check("func look(dx: Double, dy: Double) { BCDLookStick.shared.deflect(dx, dy) }" in live, "the live input moves the mouse")
look = live[live.index("final class BCDLookStick"):]
check("HardwareInput.shared.postRelative(d.dx, d.dy)" in look, "the motion goes through the relative mouse path")
check("if x == 0 && y == 0 { stop(); return }" in look and "timer?.invalidate()" in look, "letting go stops the motion")
check("BCDTouchRules.lookMotion(" in look and "InputSettings.shared.sensRel" in look,
      "the speed is the rules' curve at the player's Mouse-look speed")
check("check-silverspot-look-stick.py" in workflow, "the release workflow runs this check")

# ---------------------------------------------------------------- behaviour
SWIFTC = os.environ.get("SWIFTC") or shutil.which("swiftc")
if not SWIFTC:
    check(not args.require_swift, "swiftc for the behaviour checks", "not found")
else:
    conversion = live.split("// MARK: - Stored controls <-> BCD's values", 1)[1].split("// MARK: - Input and edits", 1)[0]
    share_core = read("BCDControlShareCore.swift")
    checks = r'''
var failures = 0
func require(_ ok: Bool, _ label: String) {
    print((ok ? "PASS: " : "FAIL: ") + label)
    if !ok { failures += 1 }
}
func near(_ a: Double, _ b: Double, _ e: Double = 1e-9) -> Bool { abs(a - b) <= e }

// The press: deflection out, never a key.
var sent: [BCDTouchEvent] = []
var looks: [(Double, Double)] = []
let press = BCDTouchPress(action: .keyStick(.mouse), diameter: 100, send: { sent.append($0) })
press.look = { looks.append(($0, $1)) }
press.begin()
require(sent.isEmpty && looks.isEmpty, "touching the look stick sends nothing yet")
press.move(dx: 50, dy: 0)
require(looks.count == 1 && near(looks[0].0, 1) && near(looks[0].1, 0), "a thumb at the ring's edge is full deflection")
press.move(dx: 0, dy: -25)
require(looks.count == 2 && near(looks[1].0, 0) && near(looks[1].1, -0.5), "half way up is -0.5 (y down)")
press.move(dx: 300, dy: 400)
require(looks.count == 3 && near(looks[2].0, 0.6) && near(looks[2].1, 0.8), "past the ring the deflection is clamped to it")
require(sent.isEmpty, "the look stick never sends a key")
press.end()
require(looks.count == 4 && looks[3].0 == 0 && looks[3].1 == 0 && sent.isEmpty, "letting go reports 0, 0 and nothing else")
press.move(dx: 40, dy: 0)
require(looks.count == 4, "no deflection after the lift")
require(BCDTouchAction.keyStick(.mouse).isStick && !BCDTouchAction.keyStick(.mouse).latchable, "it is drawn as a stick and cannot hold")
require(BCDKeyStick.mouse.keys.isEmpty && BCDTouchRules.held(3, BCDKeyStick.mouse.keys).isEmpty, "it holds no key in any direction")
require(BCDTouchNames.title(.keyStick(.mouse)) == "Mouse-look stick", "the editor's title")

// The speed.
let full = BCDTouchRules.lookMotion(x: 1, y: 0, dt: 1, gain: 2, deadzone: 0.15, fullRate: 360)
require(near(full.dx, 720, 1e-6) && near(full.dy, 0), "full deflection for a second is fullRate x gain counts")
let still = BCDTouchRules.lookMotion(x: 0.1, y: 0.05, dt: 1, gain: 2, deadzone: 0.15, fullRate: 360)
require(still.dx == 0 && still.dy == 0, "inside the dead zone nothing moves")
let half = BCDTouchRules.lookMotion(x: 0, y: 0.5, dt: 1, gain: 2, deadzone: 0.15, fullRate: 360)
let m = (0.5 - 0.15) / 0.85
require(near(half.dx, 0) && near(half.dy, 720 * m * m, 1e-6), "half way down: the rescaled deflection squared, downwards")
var last = 0.0, rising = true
for i in 1...100 {
    let v = BCDTouchRules.lookMotion(x: Double(i) / 100, y: 0, dt: 1.0 / 120, gain: 2, deadzone: 0.15, fullRate: 360).dx
    if v < last { rising = false }
    last = v
}
require(rising, "more deflection is never slower")
let diag = BCDTouchRules.lookMotion(x: -0.6, y: -0.8, dt: 0.5, gain: 1, deadzone: 0.15, fullRate: 360)
require(near((diag.dx * diag.dx + diag.dy * diag.dy).squareRoot(), 180, 1e-6) && near(diag.dx / diag.dy, 0.75), "a diagonal keeps its direction and speed")
let bad = [BCDTouchRules.lookMotion(x: .nan, y: 0, dt: 1, gain: 1, deadzone: 0.15, fullRate: 360),
           BCDTouchRules.lookMotion(x: 1, y: 0, dt: 0, gain: 1, deadzone: 0.15, fullRate: 360),
           BCDTouchRules.lookMotion(x: 1, y: 0, dt: .infinity, gain: 1, deadzone: 0.15, fullRate: 360)]
require(bad.allSatisfy { $0.dx == 0 && $0.dy == 0 }, "a bad input or no time moves nothing")

// Stored, shared and read back.
var item = BCDTouchItem(stored: TouchControl())
item.action = .keyStick(.mouse)
let kept = item.stored
require(kept.mouseLook == true && kept.action == ControlAction.none, "the editor's look stick is stored as mouseLook on an unbound action")
require(BCDTouchItem(stored: kept).action == .keyStick(.mouse), "and reads back as the look stick")
let json = String(data: try! JSONEncoder().encode(kept), encoding: .utf8)!
require(json.contains("\"mouseLook\":true"), "the field is written when set")
let back = try! JSONDecoder().decode(TouchControl.self, from: json.data(using: .utf8)!)
require(back.mouseLook == true && back.bcdAction == .keyStick(.mouse), "and read back from JSON")
var plainItem = BCDTouchItem(stored: TouchControl())
plainItem.action = .keyStick(.wasd)
let plainJSON = String(data: try! JSONEncoder().encode(plainItem.stored), encoding: .utf8)!
require(!plainJSON.contains("mouseLook") && plainItem.stored.action == .joystickWASD, "any other control is the file it always was")
var shaped = kept
shaped.face = TouchControl.Face(shape: "square", aspect: nil, text: nil)
require(shaped.bcdOwnShape == nil, "a look stick keeps its ring whatever shape it was given")
let file = """
{"bcdControls": 1, "name": "Walk and look", "app": "95", "controls": [
  {"id": "x", "nx": 0.16, "ny": 0.8, "scale": 1.45, "action": {"joystickWASD": {}}},
  {"id": "y", "nx": 0.84, "ny": 0.8, "scale": 1.45, "action": {"none": {}}, "mouseLook": true},
  {"id": "z", "nx": 0.74, "ny": 0.6, "scale": 0.8, "action": {"key": {"_0": 69}}, "face": {"text": "Inspect"}}]}
"""
switch BCDControlShare.parse(file.data(using: .utf8)!) {
case .success(let parsed):
    let list = try? JSONDecoder().decode([TouchControl].self, from: parsed.controlsJSON)
    require(list?.map(\.bcdAction) == [.keyStick(.wasd), .keyStick(.mouse), .key(69)], "a shared layout with a look stick reads in")
    require(list?.last?.face?.text == "Inspect", "with its words")
case .failure(let why):
    require(false, "a shared layout with a look stick reads in (\(why))")
}

// The WASD stick is what it was.
var keys: [BCDTouchEvent] = []
let wasd = BCDTouchPress(action: .keyStick(.wasd), diameter: 100, send: { keys.append($0) })
var wasdLooks = 0
wasd.look = { _, _ in wasdLooks += 1 }
wasd.begin(); wasd.move(dx: 0, dy: -50); wasd.end()
require(keys == [.key(0x57, down: true), .key(0x57, down: false)] && wasdLooks == 0, "the WASD stick still holds W and moves no mouse")

print(failures == 0 ? "look stick: all checks passed" : "look stick: \(failures) failed")
exit(failures == 0 ? 0 : 1)
'''
    with tempfile.TemporaryDirectory(prefix="ss-look-") as tmp:
        main = Path(tmp) / "main.swift"
        header = "import Foundation\n#if canImport(CoreGraphics)\nimport CoreGraphics\n#endif\n"
        main.write_text(header + actions + core.replace("import Foundation\nimport CoreGraphics\n", "") + conversion
                        + share_core.replace("import Foundation\n", "") + checks)
        exe = Path(tmp) / "check"
        r = subprocess.run([SWIFTC, "-O", str(main), "-o", str(exe)], capture_output=True, text=True)
        check(r.returncode == 0, "the look-stick checks build", (r.stderr or r.stdout)[-3000:])
        if r.returncode == 0:
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
            sys.stdout.write(r.stdout)
            check(r.returncode == 0, "the look-stick behaviour checks pass", r.stderr[-2000:])

print("check-silverspot-look-stick: " + ("PASS" if failures == 0 else f"{failures} FAILED"))
sys.exit(1 if failures else 0)
