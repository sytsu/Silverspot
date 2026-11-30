#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot FORK-ONLY: sorts pulled logs (tools/pull-logs.py's tree: <dir>/<day>/<code>.txt with a .json record) by how they failed.
# BCD keeps a tool of its own at this path but does not publish it; this one was written for Silverspot (2026-11-29) from BCD's check
# (tests/host/check-cluster-logs.py). Triage only.
#
# A log's signature is its first exception that is not a thread's own teardown after it exited cleanly: "av:read@host~BD1:9B2" is
# an access violation reading 0x9B2 (a null pointer and an offset) at a host address ending in BD1. A log whose session summary
# says it played (60 s and 600 frames or more; a partial summary counts) gets "played+" in front and is listed after the failures.
#   tools/cluster-logs.py --dir ~/silverspot-logs [--json]
import argparse
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

_spec = importlib.util.spec_from_file_location("log_facts", Path(__file__).resolve().parent / "log-facts.py")
facts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(facts)

SMALL_TARGET = 0x10000


def signature(lines):
    for _, code, kind, address, target, after in facts.faults(lines):
        if after:
            continue
        head = "av:" + kind.lower() if code == "C0000005" else "exc:" + code
        sig = head + "@" + facts.where(address)
        if target is not None and int(target, 16) < SMALL_TARGET:
            sig += ":" + target.upper()
        return sig
    return "none"


def played(lines):
    """The longest session summary says the game played: 60 s or more and 600 frames or more."""
    best = None
    for _, f in facts.session_facts(lines)[0]:
        play = facts.number(f.get("play")) or 0
        if best is None or play > (facts.number(best.get("play")) or 0):
            best = f
    if best is None:
        return False
    return (facts.number(best.get("play")) or 0) >= 60 and (facts.number(best.get("frames")) or 0) >= 600


def entries(root):
    for log in sorted(Path(root).glob("*/*.txt")):
        lines = log.read_text(errors="replace").split("\n")
        try:
            rec = json.loads(log.with_suffix(".json").read_text())
        except (OSError, ValueError):
            rec = {}
        sig = signature(lines)
        if played(lines):
            sig = "played+" + sig
        meta = rec.get("meta", {})
        yield {"code": log.stem, "day": log.parent.name, "signature": sig, "game": meta.get("game"), "build": meta.get("build"),
               "device": meta.get("device"), "os": meta.get("os")}


def main():
    ap = argparse.ArgumentParser(description="Sort pulled logs by how they failed.")
    ap.add_argument("--dir", default=str(Path.home() / "silverspot-logs"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    all_ = list(entries(a.dir))
    if a.json:
        print(json.dumps(all_, indent=1))
        return
    groups = defaultdict(list)
    for e in all_:
        groups[e["signature"]].append(e)
    order = sorted(groups, key=lambda s: (s.startswith("played+"), -len(groups[s]), s))
    for sig in order:
        logs = groups[sig]
        games = sorted({str(e["game"]) for e in logs if e["game"]})
        print(f"{len(logs):4d}  {sig}  " + ", ".join(games[:4]) + ("…" if len(games) > 4 else ""))
        for e in logs[:8]:
            print(f"        {e['day']}/{e['code']}  build {e['build']}  {e['device']}  iOS {e['os']}")


if __name__ == "__main__":
    sys.exit(main())
