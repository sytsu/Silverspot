#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot: brings in BCD's newest source (thebcd69/bcd-games, main) and keeps Silverspot on top of it.
#   1. merge BCD's main into the current branch (diff3 conflicts);
#   2. Silverspot's README stays Silverspot's (KEEP_WHOLE); a conflict where Silverspot's side differs from the common base only by the Silverspot rename (tools/silverspot-brand.py) takes BCD's side,
#      renamed; Silverspot's app icon keeps Silverspot's; any other conflict stops the sync (exit 2) and lists the files;
#   3. tools/silverspot-brand.py renames the new BCD text, committed with the merge.
# Prints "synced=0|1" and "bcd=<sha>" for the workflow (.github/workflows/silverspot-sync.yml).
import pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
UPSTREAM = "https://github.com/thebcd69/bcd-games"
KEEP_OURS = ("app/Madeira/Assets.xcassets/AppIcon.appiconset/", "app/Madeira/Assets.xcassets/BCDLogo.imageset/")
# Files that stay Silverspot's whole, even where BCD's changes would merge cleanly: Silverspot's own README (BCD's is linked from it).
KEEP_WHOLE = ("README.md",)
import importlib.util
sys.dont_write_bytecode = True   # no tools/__pycache__ in the merge's tree
spec = importlib.util.spec_from_file_location("brand", ROOT / "tools" / "silverspot-brand.py")
brand = importlib.util.module_from_spec(spec); spec.loader.exec_module(brand)


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"git {' '.join(args)} failed:\n{r.stderr or r.stdout}")
    return r


HUNK = re.compile(r"<<<<<<< [^\n]*\n(.*?)\|\|\|\|\|\|\| [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", re.S)


def resolve(text):
    """The file with every rename-only conflict taken from BCD (renamed); None if any other conflict is left."""
    left = False

    def one(m):
        nonlocal left
        ours, base, theirs = m.group(1), m.group(2), m.group(3)
        if brand.brand_text(base) == ours or ours == base:
            return brand.brand_text(theirs)
        if theirs == base:
            return ours
        left = True
        return m.group(0)

    out = HUNK.sub(one, text)
    return None if left else out


def main():
    git("fetch", "--quiet", UPSTREAM, "main")
    bcd = git("rev-parse", "FETCH_HEAD").stdout.strip()
    print(f"bcd={bcd}")
    if git("merge-base", "--is-ancestor", bcd, "HEAD", check=False).returncode == 0:
        print("synced=0")
        return
    ours = git("rev-parse", "HEAD").stdout.strip()
    merge = git("-c", "merge.conflictstyle=diff3", "merge", "--no-ff", "--no-commit", bcd, check=False)
    if merge.returncode:
        conflicted = [l for l in git("diff", "--name-only", "--diff-filter=U").stdout.split() if l]
        stuck = []
        for path in conflicted:
            if path.startswith(KEEP_OURS) or path in KEEP_WHOLE:
                git("checkout", "--ours", "--", path); git("add", "--", path); continue
            f = ROOT / path
            try:
                text = f.read_text()
            except (UnicodeDecodeError, FileNotFoundError):
                stuck.append(path); continue
            fixed = resolve(text)
            if fixed is None:
                stuck.append(path)
            else:
                f.write_text(fixed); git("add", "--", path)
        if stuck:
            git("merge", "--abort", check=False)
            print("synced=0")
            print("conflicts=" + " ".join(stuck))
            sys.exit(2)
    for path in KEEP_WHOLE:
        git("checkout", ours, "--", path, check=False)
    # BCD's own README, as BCD publishes it, is README-BCD.md here (its checks read it under that name).
    (ROOT / "README-BCD.md").write_text(git("show", f"{bcd}:README.md").stdout)
    git("add", "--", "README-BCD.md")
    git("commit", "--no-edit", "-m", f"Merge BCD {bcd[:7]} into Silverspot")
    subprocess.run([sys.executable, str(ROOT / "tools" / "silverspot-brand.py")], cwd=ROOT, check=True)
    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        git("commit", "-am", "Silverspot: rename BCD's new text to Silverspot (tools/silverspot-brand.py)")
    print("synced=1")


if __name__ == "__main__":
    main()
