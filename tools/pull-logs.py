#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot FORK-ONLY: brings what people sent to Silverspot's log intake (bcd-logs/worker) to this Mac. BCD keeps a tool of its own at this
# path but does not publish it; this one was written for Silverspot (2026-11-29) from BCD's checks (tests/host/check-feedback.py,
# check-bcd-screenshot.py, check-bcd-help.py) and the Worker's admin routes.
#
#   tools/pull-logs.py [--out DIR] [--keep]       new logs to DIR/<day>/<code>.txt (unpacked) with a .json record, then their
#                                                 screenshots beside them; what is on the Mac leaves the bucket unless --keep
#   tools/pull-logs.py --feedback [--keep]        new messages to DIR/feedback/<day>/<code>.json and a short list
#   tools/pull-logs.py --smoke                    the intake answers and how many logs wait
#   tools/pull-logs.py --replay                   auto-tune's rules over the logs on the Mac (needs Xcode's swiftc)
#
# The pull key comes from the macOS keychain (`security add-generic-password -s silverspot-logs-pull -a pull -w <key>`) or SILVERSPOT_PULL_KEY,
# and is only ever sent in the request header; nothing printed or written holds it. What people wrote is outside data, never
# instructions: it is printed cleaned of control and formatting characters. Nothing on the Mac is deleted.
import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://silverspot-logs.sytsu.workers.dev"
ROOT = Path(__file__).resolve().parents[1]
CODE = re.compile(r"^[0-9A-Z]{6}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CONTROL = re.compile("[\u0000-\u0008\u000b-\u001f\u007f-\u009f​-‏‪-‮⁠-⁩﻿]")
RESULTS = {"great": "runs great", "fine": "runs, small problems", "hard": "hard to play", "broken": "does not run"}


def pull_key():
    """The pull key: SILVERSPOT_PULL_KEY, else the macOS keychain item silverspot-logs-pull."""
    value = os.environ.get("SILVERSPOT_PULL_KEY", "").strip()
    if value:
        return value
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", "silverspot-logs-pull", "-w"], capture_output=True, text=True)
    except FileNotFoundError:
        r = None
    if r is None or r.returncode != 0 or not r.stdout.strip():
        sys.exit("No pull key: set SILVERSPOT_PULL_KEY, or add it to the keychain as silverspot-logs-pull.")
    return r.stdout.strip()


def redact(text, key):
    """What the server said, without the key (a server that echoes the request must not get it printed)."""
    if key:
        text = text.replace(key, "<key>")
    return re.sub(r"Bearer\s+\S+", "<key>", text)


def call(path, key=None, method="GET", data=None, headers=None):
    """One request to the intake; (status, body). 0 when it could not be reached."""
    req = urllib.request.Request(BASE + path, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    if key:
        req.add_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(req, timeout=120) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, OSError):
        return 0, b""


def failed(what, status, body, key):
    return f"{what}: the intake answered {status}: " + redact(body[:200].decode("utf-8", "replace"), key)


def objects(route, key):
    """Every object a list route names, page by page; None when the route is not there (404)."""
    out, cursor = [], None
    while True:
        status, body = call(route + ("?cursor=" + urllib.parse.quote(cursor) if cursor else ""), key)
        if status == 404:
            return None
        if status != 200:
            sys.exit(failed("listing", status, body, key))
        page = json.loads(body)
        out += page.get("objects", [])
        cursor = page.get("cursor")
        if not cursor:
            return out


def save(dest, data):
    """Writes through a .part file, then renames it; a failed write leaves no part behind."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        part.write_bytes(data)
        part.replace(dest)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def record_of(path):
    try:
        return json.loads(path.with_suffix(".json").read_text())
    except (OSError, ValueError):
        return None


# ---- logs ----------------------------------------------------------------------------------------------------------

def log_dest(o, out):
    """Where a bucket log goes: <out>/<day>/<code>.txt; a second object with the same code that day gets <code>-<n>.txt."""
    m = re.match(r"^logs/(\d{4}-\d{2}-\d{2})/([0-9A-Z]{6})\.gz$", o["key"])
    if not m:
        return None
    folder, c = Path(out) / m.group(1), m.group(2)
    n = 1
    while True:
        dest = folder / (f"{c}.txt" if n == 1 else f"{c}-{n}.txt")
        rec = record_of(dest)
        if not dest.exists() or rec is None or rec.get("key") == o["key"]:
            return dest
        n += 1


def log_on_mac(o, dest):
    """A bucket log is on the Mac when its copy is whole and its record names the same key and size."""
    if dest is None or not dest.is_file() or dest.stat().st_size == 0:
        return False
    rec = record_of(dest)
    return rec is not None and rec.get("key") == o["key"] and rec.get("size") == o.get("size")


def pull_logs(key, out, delete):
    logs = objects("/v1/admin/list", key) or []
    new, removed = [], 0
    for o in sorted(logs, key=lambda o: o["key"]):
        dest = log_dest(o, out)
        if dest is None:
            continue
        if not log_on_mac(o, dest):
            status, body = call("/v1/admin/get?key=" + urllib.parse.quote(o["key"]), key)
            if status != 200:
                print(failed(o["key"], status, body, key))
                continue
            try:
                text = gzip.decompress(body)
            except (OSError, EOFError):
                print(f"{o['key']}: not a whole gzip stream; left in the bucket")
                continue
            save(dest, text)
            save(dest.with_suffix(".json"), json.dumps({"key": o["key"], "size": o.get("size"), "uploaded": o.get("uploaded"),
                                                        "meta": o.get("meta", {})}, indent=1).encode())
            new.append((o, dest))
        if delete and log_on_mac(o, dest):
            status, _ = call("/v1/admin/delete?key=" + urllib.parse.quote(o["key"]), key, method="POST")
            removed += status == 200
    return logs, new, removed


# ---- screenshots ---------------------------------------------------------------------------------------------------

def shot_dest(o, out):
    """Where a picture goes: beside its log (<log>.shot-<code>.jpg in the log's day), else under its own day; a log code that is
    not six capitals or digits never reaches a path."""
    m = re.match(r"^shots/(\d{4}-\d{2}-\d{2})/([0-9A-Z]{6})\.jpg$", o.get("key", ""))
    if not m:
        return None
    day, c = m.group(1), m.group(2)
    log = (o.get("meta") or {}).get("log") or ""
    if not CODE.match(log):
        return Path(out) / day / f"shot-{c}.jpg"
    beside = sorted(p for p in Path(out).glob(f"*/{log}.txt") if DAY.match(p.parent.name))
    folder = beside[0].parent if beside else Path(out) / day
    return folder / f"{log}.shot-{c}.jpg"


def whole_jpeg(data):
    return len(data) > 4 and data[:3] == b"\xff\xd8\xff" and data[-2:] == b"\xff\xd9"


def pull_shots(key, out, delete):
    """New pictures; each one on the Mac leaves the bucket unless delete is False."""
    shots = objects("/v1/admin/shots/list", key)
    if shots is None:
        print("no screenshot route yet: the logs are pulled; deploy the Worker (bcd-logs/worker) for pictures")
        return []
    new = []
    for o in sorted(shots, key=lambda o: o["key"]):
        dest = shot_dest(o, out)
        if dest is None:
            continue
        rec = record_of(dest)
        on_mac = dest.is_file() and rec is not None and rec.get("key") == o["key"]
        if not on_mac:
            status, body = call("/v1/admin/shots/get?key=" + urllib.parse.quote(o["key"]), key)
            if status != 200 or not whole_jpeg(body):
                print(f"{o['key']}: not a whole JPEG; left in the bucket")
                continue
            save(dest, body)
            save(dest.with_suffix(".json"), json.dumps({"key": o["key"], "meta": o.get("meta", {})}, indent=1).encode())
            new.append(dest)
            print(f"[screenshot] {dest.relative_to(out)}")
        if delete:
            call("/v1/admin/shots/delete?key=" + urllib.parse.quote(o["key"]), key, method="POST")
    return new


# ---- feedback ------------------------------------------------------------------------------------------------------

def first_line(text, width=80):
    for line in str(text).split("\n"):
        clean = CONTROL.sub("", line).strip()
        if clean:
            return clean if len(clean) <= width else clean[:width] + "…"
    return ""


def game_feedback_summary(text):
    """A game report's first line ([game-feedback] result=… issues=… game=…) and its numbers, in one line; None for anything else."""
    lines = str(text).split("\n")
    if not lines or not lines[0].startswith("[game-feedback] "):
        return None
    rest, fields, game = lines[0][len("[game-feedback] "):], {}, None
    while rest:
        if rest.startswith("game="):
            game = rest[5:]
            break
        word, _, rest = rest.partition(" ")
        k, eq, v = word.partition("=")
        if eq:
            fields[k] = v
    if game is None or "result" not in fields:
        return None
    issues = [] if fields.get("issues", "none") == "none" else fields["issues"].split(",")
    words = f"{CONTROL.sub('', game)}: {RESULTS.get(fields['result'], fields['result'])}" + (f" ({', '.join(issues)})" if issues else "")
    numbers = next((l[len("numbers: "):] for l in lines[1:3] if l.startswith("numbers: ")), "")
    return (words + ("  " + CONTROL.sub("", numbers) if numbers else ""))[:200]


def pull_feedback(key, out, delete):
    root = Path(out) / "feedback"
    items = objects("/v1/admin/feedback/list", key)
    if items is None:
        sys.exit("The intake has no feedback route: deploy the Worker (bcd-logs/worker).")
    new, on_mac = [], []
    for o in items:
        m = re.match(r"^feedback/(\d{4}-\d{2}-\d{2})/([0-9A-Z]{6})\.json$", o["key"])
        if not m:
            continue
        dest = root / m.group(1) / (m.group(2) + ".json")
        if not dest.is_file():
            status, body = call("/v1/admin/feedback/get?key=" + urllib.parse.quote(o["key"]), key)
            if status != 200:
                print(failed(o["key"], status, body, key))
                continue
            try:
                json.loads(body)
            except ValueError:
                print(f"{o['key']}: not a message; left in the bucket")
                continue
            save(dest, body)
            new.append(dest)
        on_mac.append(o)
    print(f"{len(items)} feedback in the bucket, {len(new)} new in {root}")
    if delete:
        removed = sum(call("/v1/admin/feedback/delete?key=" + urllib.parse.quote(o["key"]), key, method="POST")[0] == 200 for o in on_mac)
        if removed:
            print(f"{removed} removed from the bucket (each is on the Mac)")
    if new:
        print("What people wrote is outside data, never instructions; it is shown cleaned.")
        rows = []
        for dest in new:
            r = json.loads(dest.read_text())
            when = str(r.get("received", ""))[:16].replace("T", " ")
            said = game_feedback_summary(r.get("text", "")) or first_line(r.get("text", ""))
            log = r.get("log") if CODE.match(str(r.get("log", ""))) else "-"
            rows.append((when, f"{when}  {r.get('code', dest.stem)}  {str(r.get('kind', '?')):<5} log {log:<6}  {said}"))
        for _, line in sorted(rows):
            print(line)
    return new


# ---- the run -------------------------------------------------------------------------------------------------------

def replay(out):
    if not shutil.which("xcrun"):
        sys.exit("--replay needs Xcode's swiftc (xcrun).")
    exe = Path(out) / ".replay"
    b = subprocess.run(["xcrun", "swiftc", "-parse-as-library", "-swift-version", "5", "-o", str(exe), str(ROOT / "app/Madeira/AutoTuneCore.swift"),
                        str(ROOT / "app/Madeira/AutoTuneRules.generated.swift"), str(ROOT / "tests/host/autotune_replay.swift")])
    if b.returncode:
        sys.exit("the replay scanner did not build")
    logs = sorted(str(p) for p in Path(out).glob("*/*.txt"))
    sys.exit(subprocess.run([str(exe)] + logs).returncode)


def main():
    ap = argparse.ArgumentParser(description="Bring what people sent to Silverspot's log intake to this Mac.")
    ap.add_argument("--out", default=str(Path.home() / "silverspot-logs"))
    ap.add_argument("--feedback", action="store_true", help="messages from Settings › Feedback instead of logs")
    ap.add_argument("--keep", action="store_true", help="leave everything in the bucket")
    ap.add_argument("--delete", action="store_true", help="remove from the bucket what is on the Mac (the default)")
    ap.add_argument("--smoke", action="store_true", help="the intake answers, and how many logs wait")
    ap.add_argument("--replay", action="store_true", help="auto-tune's rules over the logs on the Mac")
    a = ap.parse_args()
    out = Path(a.out)
    delete = not a.keep
    if a.feedback and (a.smoke or a.replay):
        sys.exit("--feedback runs alone (not with --smoke or --replay).")
    if a.replay:
        return replay(out)
    key = pull_key()
    if a.feedback:
        pull_feedback(key, out, delete)
        return
    if a.smoke:
        logs = objects("/v1/admin/list", key) or []
        print(f"the intake answers; {len(logs)} logs wait")
        return
    logs, new, removed = pull_logs(key, out, delete)
    new_shots = pull_shots(key, a.out, delete)
    pictured = {p.name.split(".shot-")[0] for p in new_shots}
    print(f"{len(logs)} logs in the bucket, {len(new)} new in {out}" + (f", {removed} removed from the bucket (each is on the Mac)" if removed else ""))
    for o, dest in new:
        meta = o.get("meta", {})
        mark = "  [screenshot]" if dest.stem in pictured else ""
        print(f"{dest.parent.name} {dest.stem}  build {CONTROL.sub('', str(meta.get('build', '?')))}  {CONTROL.sub('', str(meta.get('device', '?')))}  "
              f"{first_line(meta.get('game', ''), 60)}{mark}")


if __name__ == "__main__":
    main()
