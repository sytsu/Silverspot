#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# syt: shows the app as "syt" instead of "BCD". Rewrites the word BCD inside Swift string literals the player reads, and nothing
# else: type and file names (BCDStore, BCDThemes.json), storage keys (bcd.*), environment names (BCD_*), log lines (auto-tune and
# Send Log read them), generated files, and the credit to BCD and thebcd69 that LICENSE-BCD.md requires all stay as they are.
# Idempotent. tools/syt-sync.py runs it after every merge from BCD, so new BCD text comes in as syt.
#   tools/syt-brand.py            rewrite in place
#   tools/syt-brand.py --check    exit 1 if anything would change
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIRS = [ROOT / "app" / "Madeira", ROOT / "app" / "BCDPreview"]
SKIP_FILES = {"AutoTuneRules.generated.swift", "ConfigCatalog.generated.swift"}
LITERAL = re.compile(r'"(?:[^"\\\n]|\\.)*"')
WORD = re.compile(r"\bBCD\b")
# Lines whose strings are not shown to the player, or must keep the name.
KEEP_LINE = re.compile(
    r"LogStore\.shared\.log|logStore\.log|\blog\(|fputs|os_log|NSLog|SteamLog|BCDEpicLog|print\(|LOG\("
    r"|thebcd69|Includes work from BCD|BCDCredit|UserDefaults|setenv|getenv|MadeiraConfig|Notification\.Name"
    r"|accessibilityIdentifier|appendingPathComponent|hasPrefix|hasSuffix|==|\.contains\(|URL\(string|"
    r"forResource|Bundle\.main|forHTTPHeaderField: \"X-|Text\(\"(BCD|syt)\"\)\.font\(\.body\.weight")


def brand_line(line: str) -> str:
    stripped = line.lstrip()
    if stripped.startswith("//") or KEEP_LINE.search(line):
        return line
    return LITERAL.sub(lambda m: WORD.sub("syt", m.group(0)), line)


def brand_text(text: str) -> str:
    return "\n".join(brand_line(l) for l in text.split("\n"))


def files():
    for d in DIRS:
        for f in sorted(d.rglob("*.swift")):
            if f.name not in SKIP_FILES:
                yield f


def main():
    check = "--check" in sys.argv
    changed = []
    for f in files():
        text = f.read_text()
        new = brand_text(text)
        if new != text:
            changed.append(f)
            if not check:
                f.write_text(new)
    print(f"syt-brand: {len(changed)} file(s) {'would change' if check else 'changed'}")
    if check and changed:
        for f in changed:
            print("  " + str(f.relative_to(ROOT)))
        sys.exit(1)


if __name__ == "__main__":
    main()
