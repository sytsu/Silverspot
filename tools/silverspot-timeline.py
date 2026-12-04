#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): reads the "[launch-timeline]" lines of a log (Send Log's, or a session log) and prints each start's
# stages and counts, so starts can be compared before and after a change (app/Madeira/SilverspotLaunchTimeline.swift writes them).
#   tools/silverspot-timeline.py session.log [more.log ...]      a table
#   tools/silverspot-timeline.py --json session.log              one JSON object a start
import json
import re
import sys

LINE = re.compile(r"\[launch-timeline\] (.*)$")


def parse(line):
    """One "[launch-timeline]" line → dict (numbers as float/int, "-" as None); None when the line is not one."""
    m = LINE.search(line.rstrip("\n"))
    if not m:
        return None
    out = {}
    for part in m.group(1).split():
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        if v == "-":
            out[k] = None
        elif re.fullmatch(r"-?\d+", v):
            out[k] = int(v)
        elif re.fullmatch(r"-?\d+(\.\d+)?s?", v):
            out[k] = float(v.rstrip("s"))
        else:
            out[k] = v
    return out


def main(argv):
    as_json = "--json" in argv
    files = [a for a in argv if a != "--json"]
    starts = []
    for f in files or ["-"]:
        stream = sys.stdin if f == "-" else open(f, errors="replace")
        starts += [s for s in map(parse, stream) if s]
    if as_json:
        for s in starts:
            print(json.dumps(s))
        return 0
    cols = ["game", "ended", "total", "wine", "process", "graphics", "first-frame", "loaded", "pipelines", "pipeline-s", "code-reused",
            "code-new", "read-mb"]
    print("\t".join(cols))
    for s in starts:
        print("\t".join("-" if s.get(c) is None else str(s.get(c)) for c in cols))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
