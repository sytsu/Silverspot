#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot FORK-ONLY: the facts of one pulled log, for triage. BCD keeps a tool of its own at this path but does not publish it; this one
# was written for Silverspot (2026-11-29) from the lines the app writes (BCDSessionCore.swift's [session] line, BCDPerfTraceCore.swift's
# [trace] block) and BCD's checks (tests/host/check-cluster-logs.py, check-bcd-session-record.py, check-bcd-perftrace.py).
#
#   tools/log-facts.py LOG...      a short card per log: how the session ran, its trace, its exceptions
import re
import sys
from collections import Counter
from pathlib import Path

EXCEPTION = re.compile(r"^D ([0-9A-Fa-f]+) Exception: Code: ([0-9A-Fa-f]{8}) Address: ([0-9A-Fa-f]+)(?: AV (READ|WRITE|EXEC\w*) of ([0-9A-Fa-f]+))?")
CLEAN_EXIT = re.compile(r"^([0-9a-fA-F]{4}):err:process:NtTerminateProcess NtTerminateProcess\(handle=0x0, exit_code=0x0\)")
TRACE_COLUMNS = ["t", "fps", "ms", "worst", "cpu", "top", "mem", "free", "swap", "jit", "th", "lp", "batt"]
TRACE_INTS = {"t", "mem", "free", "swap", "jit", "th", "lp", "batt"}


def strip_prefix(line):
    """A log line without the app's "[hh:mm:ss.mmm] [LEVEL] " prefix."""
    return re.sub(r"^\[\d\d:\d\d:\d\d(?:\.\d+)?\] \[[A-Z]+\] ", "", line)


def where(address):
    """host~XYZ for an address in the app's own (host) range, guest~XYZ for a Windows program's; the last three hex digits."""
    a = int(address, 16)
    return ("host" if a >= 0x1_0000_0000 else "guest") + "~" + address.upper()[-3:]


def faults(lines):
    """Each exception line: (thread, code, kind, address, target, after its thread's clean exit)."""
    exited, out = set(), []
    for raw in lines:
        line = strip_prefix(raw)
        m = CLEAN_EXIT.match(line)
        if m:
            exited.add(int(m.group(1), 16))
            continue
        m = EXCEPTION.match(line)
        if m:
            thread = int(m.group(1), 16)
            kind = (m.group(4) or "").upper()
            out.append((thread, m.group(2).upper(), kind, m.group(3), m.group(5), thread in exited))
    return out


def exceptions(lines):
    """Exceptions counted by (code, kind, where); a thread's faults after its own clean exit (exit code 0, FEX tearing it down) are
    counted apart as "after-clean-exit"."""
    c = Counter()
    for _, code, kind, address, _, after in faults(lines):
        c[(code, kind, "after-clean-exit" if after else where(address))] += 1
    return c.most_common()


def parse_session(line):
    """The fields of a [session] summary line, as text; None for any other line (the unclean-session notice is no summary)."""
    i = line.find("[session] ")
    if i < 0:
        return None
    rest, out = line[i + len("[session] "):], {}
    while rest:
        if rest.startswith("game="):
            out["game"] = rest[5:]
            break
        word, sep, rest = rest.partition(" ")
        k, eq, v = word.partition("=")
        if eq:
            out[k] = v
        if not sep:
            break
    return out if ("length" in out or "frames" in out) else None


def session_facts(lines):
    """The summaries (line number, fields), the lines saying a session did not end cleanly, and how many screenshots were saved."""
    found, unclean, shots = [], [], 0
    for n, line in enumerate(lines):
        if "[session] " in line:
            fields = parse_session(line)
            if fields is not None:
                found.append((n, fields))
            elif "did not end cleanly" in line:
                unclean.append(n)
        if "[screenshot] saved " in line:
            shots += 1
    return found, unclean, shots


def number(text):
    m = re.match(r"^(\d+(?:\.\d+)?)", text or "")
    return float(m.group(1)) if m else None


def session_words(f):
    """A session summary in words: "20 min played, 58.7 FPS avg, 1% low 41.2, ..."."""
    parts = []
    play = number(f.get("play"))
    if play is not None:
        parts.append(f"{round(play / 60)} min played" if play >= 60 else f"{play:.0f} s played")
    if f.get("avg"):
        parts.append(f"{f['avg']} FPS avg")
    if f.get("low1"):
        parts.append(f"1% low {f['low1']}")
    if f.get("low01"):
        parts.append(f"0.1% low {f['low01']}")
    if f.get("worst"):
        parts.append(f"worst {f['worst']}")
    if f.get("stalls"):
        parts.append(f"stalls {f['stalls']}")
    if f.get("peak"):
        parts.append(f"peak {f['peak']}" + (f" of {f['limit']}" if f.get("limit") else ""))
    if f.get("thermal"):
        parts.append(f"thermal {f['thermal']}")
    if f.get("api"):
        parts.append(f"API {f['api']}")
    if f.get("cap"):
        parts.append(f"cap {f['cap']}")
    if f.get("partial") == "1":
        parts.append("partial")
    return ", ".join(parts)


def parse_trace(lines):
    """The performance trace Send Log appends ("[trace] begin ..." to "[trace] end"): its header fields and its rows."""
    header, rows, inside = None, [], False
    for line in lines:
        if line.startswith("[trace] begin"):
            header, rows, inside = {}, [], True
            for word in line[len("[trace] begin"):].split():
                k, eq, v = word.partition("=")
                if eq:
                    header[k] = v
            continue
        if not inside:
            continue
        if line.startswith("[trace] end"):
            inside = False
            continue
        if not line.startswith("[trace] "):
            continue
        cells = line[len("[trace] "):].split(",")
        if len(cells) != len(TRACE_COLUMNS) or not cells[0].isdigit():
            continue
        row = {}
        for name, cell in zip(TRACE_COLUMNS, cells):
            if cell == "":
                row[name] = None
            else:
                try:
                    row[name] = int(cell) if name in TRACE_INTS else float(cell)
                except ValueError:
                    row[name] = None
        rows.append(row)
    return header, rows


def trace_words(header, rows):
    """A trace in words: its length, the frame rate, the memory and JIT pool peaks."""
    if not rows:
        return "no trace"
    span = rows[-1]["t"] or 0
    parts = [f"{round(span / 60)} min" if span >= 60 else f"{span} s"]
    fps = [r["fps"] for r in rows if r.get("fps") is not None]
    if fps:
        parts.append(f"fps avg {sum(fps) / len(fps):.0f}, low {min(fps):.0f}")
    mem = [r["mem"] for r in rows if r.get("mem") is not None]
    if mem:
        parts.append(f"memory peak {max(mem)} MB")
    jit = [r["jit"] for r in rows if r.get("jit") is not None]
    if jit:
        parts.append(f"JIT pool peak {max(jit)}" + (f" of {header.get('jit_total')} MB" if header and header.get("jit_total") else " MB"))
    hot = max((r["th"] for r in rows if r.get("th") is not None), default=None)
    if hot:
        parts.append(f"heat level {hot}")
    return ", ".join(parts)


def card(path):
    lines = Path(path).read_text(errors="replace").split("\n")
    found, unclean, shots = session_facts(lines)
    out = [str(path)]
    for _, f in found:
        out.append("  session: " + session_words(f) + (f"  ({f['game']})" if f.get("game") else ""))
    if unclean:
        out.append(f"  {len(unclean)} session(s) did not end cleanly")
    if shots:
        out.append(f"  {shots} screenshot(s) saved")
    header, rows = parse_trace(lines)
    if rows:
        out.append("  trace: " + trace_words(header, rows))
    for (code, kind, at), n in exceptions(lines)[:6]:
        out.append(f"  exception {code} {kind or '-'} @{at} x{n}")
    return "\n".join(out)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(card(p))
