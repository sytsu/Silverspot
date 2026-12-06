#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): compares starts from Silverspot's logs (roadmap M1). Reads the "[launch-timeline]" line of each start and
# the "[stutter]" line the same game logs when it closes (app/Madeira/SilverspotLaunchTimeline.swift, SilverspotSessionStats.swift),
# and prints a Markdown table of the differences.
#
#   tools/silverspot-bench.py bcd-log.txt              each game's first start against its later ones (first start vs second)
#   tools/silverspot-bench.py off.txt on.txt           each game's last start in the first log against the second (switch off vs on)
#   --game <id>                                        one game only
import re
import sys

METRICS = [
    ("total", "Play to loaded (s)"), ("first-frame", "First picture (s)"),
    ("jit-ms", "Translation (ms)"), ("jit-frontend-ms", "  frontend (ms)"), ("jit-passes-ms", "  IR passes (ms)"),
    ("jit-backend-ms", "  backend (ms)"), ("blocks-native-hit", "Blocks from the native cache"), ("blocks-ir-hit", "Blocks from the IR cache"),
    ("blocks-new", "Blocks translated anew"), ("jit-region-bytes", "Code buffer high-water (bytes)"),
    ("dxmt-convert-ms", "Shader conversion (ms)"), ("pso-prewarmed", "Pipelines from the archive"),
    ("pso-runtime-compiled", "Pipelines compiled to loaded"), ("pipeline-s", "Pipeline compile time (s)"), ("read-mb", "Read (MB)"),
    ("frames", "Slow frames after loaded"), ("jit", "  blamed on translation"), ("pso", "  blamed on shaders/pipelines"),
    ("other", "  blamed on neither"), ("pso-after-loaded", "Pipelines compiled after loaded"), ("audio-underruns", "Audio underruns"),
]
PAIR = re.compile(r"([a-z-]+)=([^\s]+)")


def number(v):
    if v is None or v == "-":
        return None
    v = v.rstrip("s")
    try:
        return float(v)
    except ValueError:
        return None


def starts(path, only=None):
    """[(game, {metric: value})] in the order the log has them; a [stutter] line joins the game's latest start."""
    out, latest = [], {}
    with open(path, errors="replace") as f:
        for line in f:
            if "[launch-timeline]" in line:
                fields = dict(PAIR.findall(line[line.index("[launch-timeline]"):]))
                game = fields.get("game", "?")
                if only and game != only:
                    continue
                entry = (game, fields)
                out.append(entry)
                latest[game] = fields
            elif "[stutter]" in line:
                fields = dict(PAIR.findall(line[line.index("[stutter]"):]))
                game = fields.get("game", "?")
                if game in latest:
                    latest[game].update({k: v for k, v in fields.items() if k != "game"})
    return out


def table(title, a, b, a_name, b_name):
    rows = [f"### {title}", "", f"| | {a_name} | {b_name} | change |", "|---|---:|---:|---:|"]
    for key, label in METRICS:
        x, y = number(a.get(key)), number(b.get(key))
        if x is None and y is None:
            continue
        cell = lambda v: "-" if v is None else (f"{v:.0f}" if abs(v) >= 100 or v == int(v) else f"{v:.1f}")
        if x is not None and y is not None:
            d = y - x
            pct = f" ({d / x * 100:+.0f} %)" if x else ""
            change = f"{d:+.1f}{pct}" if abs(d) < 100 else f"{d:+.0f}{pct}"
        else:
            change = ""
        rows.append(f"| {label} | {cell(x)} | {cell(y)} | {change} |")
    return "\n".join(rows) + "\n"


def main(argv):
    only = None
    if "--game" in argv:
        i = argv.index("--game")
        only = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if len(argv) == 1:
        runs = starts(argv[0], only)
        games = []
        for g, _ in runs:
            if g not in games:
                games.append(g)
        printed = False
        for g in games:
            mine = [f for game, f in runs if game == g]
            for n, later in enumerate(mine[1:], start=2):
                print(table(f"{g}: start 1 against start {n}", mine[0], later, "start 1", f"start {n}"))
                printed = True
        if not printed:
            print("No game was started twice in this log.")
        return 0
    if len(argv) == 2:
        a, b = starts(argv[0], only), starts(argv[1], only)
        last_a = {g: f for g, f in a}
        last_b = {g: f for g, f in b}
        shared = [g for g in last_a if g in last_b]
        for g in shared:
            print(table(g, last_a[g], last_b[g], argv[0].rsplit("/", 1)[-1], argv[1].rsplit("/", 1)[-1]))
        if not shared:
            print("No game was started in both logs.")
        return 0
    print(__doc__ or "usage: silverspot-bench.py LOG [LOG2] [--game ID]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
