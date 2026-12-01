#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot: shows the app as "Silverspot" instead of "BCD". Rewrites the word BCD inside Swift string literals the player reads, and nothing
# else: type and file names (BCDStore, BCDThemes.json), storage keys (bcd.*), environment names (BCD_*), log lines (auto-tune and
# Send Log read them), generated files, and the credit to BCD and thebcd69 that LICENSE-BCD.md requires all stay as they are.
# Idempotent. tools/silverspot-sync.py runs it after every merge from BCD, so new BCD text comes in as Silverspot.
#   tools/silverspot-brand.py            rewrite in place
#   tools/silverspot-brand.py --check    exit 1 if anything would change
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIRS = [ROOT / "app" / "Madeira", ROOT / "app" / "BCDPreview"]
SKIP_FILES = {"AutoTuneRules.generated.swift", "ConfigCatalog.generated.swift"}
LITERAL = re.compile(r'"(?:[^"\\\n]|\\.)*"')
WORD = re.compile(r"(?:\b|(?<=\\[ntr]))BCD\b")   # also right after an escape such as \n in a literal
# Lines whose strings are not shown to the player, or must keep the name.
KEEP_LINE = re.compile(
    r"LogStore\.shared\.log|logStore\.log|\blog\(|fputs|os_log|NSLog|SteamLog|BCDEpicLog|print\(|LOG\("
    r"|thebcd69|Includes work from BCD|BCDCredit|UserDefaults|setenv|getenv|MadeiraConfig|Notification\.Name"
    r"|accessibilityIdentifier|appendingPathComponent|URL\(string|"
    r"forResource|Bundle\.main|forHTTPHeaderField: \"X-|Text\(\"(BCD|Silverspot)\"\)\.font\(\.body\.weight"
    # Windows and drive paths (C:\\ProgramData\\BCD\\...), lines written into config files ("# BCD ..."), and the Dock installers'
    # provider labels, which other code compares: data, not words on screen.
    r"|ProgramData|\"# |#\"# |isDirectXSetup|for by in \[|Madeira Dock \(BCD Dock|\"rem |As BCD does by default")


def brand_line(line: str) -> str:
    stripped = line.lstrip()
    if stripped.startswith("//") or KEEP_LINE.search(line):
        return line
    return LITERAL.sub(lambda m: WORD.sub("Silverspot", m.group(0)), line)


# Calls whose text never reaches the screen; their arguments may run over several lines.
LOG_CALL = re.compile(r"LogStore\.shared\.log\(|logStore\.log\(|\blog\(|fputs\(|os_log\(|NSLog\(|SteamLog\.\w+\(|BCDEpicLog\.\w+\(|print\(|LOG\(")


def kept_lines(text: str):
    """Per line, whether it is left alone: a KEEP_LINE match, a comment, or the rest of a kept statement (a log call whose
    text runs over several lines (LOG_CALL): until its parentheses close, or while a line ends in +)."""
    depth, cont, out = 0, False, []
    for line in text.split("\n"):
        code = LITERAL.sub('""', line).split("//")[0]
        kept = depth > 0 or cont or bool(KEEP_LINE.search(line))
        if depth > 0 or cont or LOG_CALL.search(line):
            depth = max(0, depth + code.count("(") - code.count(")"))
            cont = code.rstrip().endswith("+")
        else:
            depth, cont = 0, False
        out.append(kept or line.lstrip().startswith("//"))
    return out


# A literal another value is compared with, or looked for, is data: `== "BCD"`, `"BCD" ==`, `.contains("BCD")`, `hasPrefix("...")`.
COMPARED_BEFORE = re.compile(r'(==|!=|\.contains\(|hasPrefix\(|hasSuffix\(|\bcase|range\(of:|firstRange\(of:|replacingOccurrences\(of:)\s*$')
COMPARED_AFTER = re.compile(r'^\s*(==|!=)')


def brand_literals(line: str) -> str:
    def one(m):
        if COMPARED_BEFORE.search(line[:m.start()]) or COMPARED_AFTER.match(line[m.end():]):
            return m.group(0)
        return WORD.sub("Silverspot", m.group(0))
    return LITERAL.sub(one, line)


def brand_text(text: str) -> str:
    lines = text.split("\n")
    keep = kept_lines(text)
    return "\n".join(l if k else brand_literals(l) for l, k in zip(lines, keep))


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
    print(f"silverspot-brand: {len(changed)} file(s) {'would change' if check else 'changed'}")
    if check and changed:
        for f in changed:
            print("  " + str(f.relative_to(ROOT)))
        sys.exit(1)


if __name__ == "__main__":
    main()
