#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot: runs the host checks that .github/workflows/build-ipa.yml runs (every "python3 tests/host/..." command in it), one shard of
# them, and prints one RESULT line per check, then the end of the output of each failed one. .github/workflows/silverspot-checks.yml
# runs it on Silverspot and on the BCD commit Silverspot is built on, so a check that fails on Silverspot alone is Silverspot's to fix, and one that fails on
# BCD too is BCD's (BCD's public source lacks some of the files its checks read: docs, the log intake, local tools).
#   tools/silverspot-run-checks.py --list                  the commands
#   tools/silverspot-run-checks.py --shard 2 --of 6 [--out results.json]
import json, os, pathlib, re, shlex, subprocess, sys, time

ROOT = pathlib.Path.cwd()
WORKFLOW = ROOT / ".github" / "workflows" / "build-ipa.yml"   # the checked-out tree's own list
COMMAND = re.compile(r"^\s*(?:run: )?(python3 tests/host/[^\n#|&;]+?)\s*$", re.M)


def commands():
    seen = []
    text = re.sub(r"\\\n\s*", " ", WORKFLOW.read_text())   # a command continued on the next line is one command
    for m in COMMAND.finditer(text):
        c = m.group(1).strip()
        if c not in seen:
            seen.append(c)
    return seen


def main():
    args = sys.argv[1:]
    cmds = commands()
    if "--list" in args:
        print("\n".join(cmds))
        return
    shard = int(args[args.index("--shard") + 1]) if "--shard" in args else 0
    of = int(args[args.index("--of") + 1]) if "--of" in args else 1
    out = args[args.index("--out") + 1] if "--out" in args else None
    mine = [c for i, c in enumerate(cmds) if i % of == shard]
    if "--only" in args:   # names of check scripts (check-foo or check-foo.py), space separated
        want = {w.removesuffix(".py") for w in args[args.index("--only") + 1].split()}
        mine = [c for c in cmds if c.split()[1].rsplit("/", 1)[-1].removesuffix(".py") in want]
    results = []
    for c in mine:
        t0 = time.time()
        try:
            r = subprocess.run(shlex.split(c), cwd=ROOT, capture_output=True, text=True, timeout=900,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
            rc, text = r.returncode, (r.stdout + r.stderr)
        except subprocess.TimeoutExpired:
            rc, text = "timeout", ""
        except (ValueError, OSError) as e:   # a command that does not parse or start is a failure, not the end of the run
            rc, text = "error", str(e)
        fails = [l for l in text.splitlines() if "FAIL" in l or "Assertion failed" in l or "error:" in l][:40]
        results.append({"cmd": c, "rc": rc, "fails": fails, "tail": text[-2500:], "s": round(time.time() - t0, 1)})
        print(f"RESULT {'ok  ' if rc == 0 else 'FAIL'} {c}", flush=True)
    failed = [r for r in results if r["rc"] != 0]
    for r in failed:
        print(f"\n===== {r['cmd']} (rc {r['rc']})")
        for l in r.get("fails", []):
            print("  ! " + l[:400])
        print("\n".join(l for l in r["tail"].splitlines() if l.strip())[-(6000 if "--only" in args else 1200):])
    print(f"\nsilverspot-run-checks: shard {shard}/{of}: {len(results) - len(failed)} passed, {len(failed)} failed")
    if out:
        pathlib.Path(out).write_text(json.dumps(results))


if __name__ == "__main__":
    main()
