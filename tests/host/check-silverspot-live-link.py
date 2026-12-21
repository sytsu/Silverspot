#!/usr/bin/env python3
"""Silverspot (build 97): the Live Logs link from the in-game menu.

Tools in the in-game menu gains a Live Logs section (BCDMenuMore.liveLinkSection), so the link can leave the phone
while the game runs: copied (Universal Clipboard gives it to a Mac on the same Apple Account) or sent with the share
sheet (AirDrop). With Live Logs off the section turns them on; while they start or wait for Wi-Fi it says so; after a
failure it offers to start them again.

Static: the section is placed in the Tools tab, each state of BCDLiveLogAccess has its rows, the copy and turn-on
rows have handlers, the copy puts the link on the pasteboard and keeps it out of the log, the send row shares the link
itself, the release workflow runs this check.
"""
import re
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[2]
APP = R / "app/Madeira"
failures = 0


def check(ok, label):
    global failures
    print(("PASS: " if ok else "FAIL: ") + label)
    if not ok:
        failures += 1


def body(src, start):
    """The text from `start` to the end of its brace block."""
    i = src.find(start)
    if i < 0:
        return ""
    j = src.find("{", i)
    depth = 0
    for k in range(j, len(src)):
        depth += {"{": 1, "}": -1}.get(src[k], 0)
        if depth == 0:
            return src[i:k + 1]
    return ""


more = (APP / "BCDMenuMore.swift").read_text()
arrange = body(more, "static func arrange(")
tools = arrange[arrange.find("case .tools:"):]
section = body(more, "private static var liveLinkSection: BCDMenuSection")
act = body(more, "static func act(_ row: String, refresh:")

check('insert(liveLinkSection, after: "screenshot")' in tools, "the section is placed in the Tools tab, after Screenshot")
check("switch BCDLiveLogAccess.shared.state" in section, "the section follows the Live Logs state")
for state in ("case .sharing(let url):", "case .off:", "case .starting:", "case .waitingForWiFi:", "case .failed(let message):"):
    check(state in section, f"the section has rows for {state.split('(')[0].replace('case ', '').rstrip(':')}")
sharing = section[section.find("case .sharing"):section.find("case .off:")]
check('id: "mm.link.copy"' in sharing and "kind: .action()" in sharing, "with a link: a Copy row")
check('id: "mm.link.send"' in sharing and "kind: .share([url])" in sharing, "... and a row that shares the link itself (AirDrop)")
check(section.count('id: "mm.link.on"') == 2, "off and failed: a row that turns Live Logs on")
check(set(re.findall(r'BCDMenuRow\(id: "([^"]+)"', section)) == {"mm.link.copy", "mm.link.send", "mm.link.on", "mm.link.wait"},
      "every row id starts with mm. (BCDMenuMore.handles routes them here)")

copy = act[act.find('case "mm.link.copy":'):act.find('case "mm.link.on":')]
check("BCDLiveLogAccess.shared.state" in copy and "UIPasteboard.general.string = url.absoluteString" in copy,
      "Copy puts the current link on the pasteboard")
log_lines = re.findall(r"LogStore\.shared\.log\((.*)\)", copy)
check(log_lines and all("url" not in line for line in log_lines), "the log says a link was copied, never the link (its key)")
turn_on = act[act.find('case "mm.link.on":'):act.find("default: break", act.find('case "mm.link.on":'))]
check("BCDLiveLogAccess.shared.setEnabled(true)" in turn_on and "refresh()" in turn_on,
      "Turn on starts Live Logs and draws the section again as the server comes up")

workflow = (R / ".github/workflows/build-ipa.yml").read_text()
check("python3 tests/host/check-silverspot-live-link.py" in workflow, "the release workflow runs this check")

print("check-silverspot-live-link: " + ("PASS" if failures == 0 else f"{failures} FAILED"))
sys.exit(1 if failures else 0)
