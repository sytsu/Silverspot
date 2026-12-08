#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): the FEX module's source identity, for the translation cache's bucket.
#
# build/fex-ircache/SilverspotIRCache.cpp picks its file by a hash that mixed the module's compile time (__DATE__ __TIME__), so
# every IPA build -- BCD's sync rebuilds often, and each rebuild compiles FEX again -- threw away every game's translated code
# even when FEX had not changed. This writes SilverspotSourceId.h beside it, with a SHA-256 over everything the module is built
# from: FEX's commit, every submodule's commit, the patched tree's diff (the build scripts' patches, submodules included), the
# untracked files the patches add (build directories left out), the compiler's and CMake's versions, and the build script that
# calls this (its CMake flags). Same inputs, same id; any change, a new id, and so a new cache file. The module's address and
# FEX's options are still mixed in at run time; with SILVERSPOT_FEX_IRCACHE_SOURCE unset the compile time is used as before.
#
#   silverspot-fex-source-id.py <FEX> <header> <compiler> [file...]
#
# Run it after the last patch and before the build. Prints the id. Never fails the build: on any error it writes no header
# (the cache then keeps its per-build file) and says so.

import hashlib
import os
import subprocess
import sys

HEADER = "SilverspotSourceId.h"


def git(fex, *args):
    return subprocess.run(["git", "-C", fex, *args], check=True, capture_output=True).stdout


def untracked(fex, header):
    """Untracked, not ignored files of FEX and its submodules, relative to FEX, without build directories or the header."""
    names = git(fex, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
    for sub in git(fex, "submodule", "foreach", "--recursive", "--quiet", 'echo "$displaypath"').splitlines():
        if sub:
            names += [sub + b"/" + n for n in git(os.path.join(fex, sub.decode()), "ls-files", "--others", "--exclude-standard",
                                                      "-z").split(b"\0") if n]
    skip = os.path.relpath(header, fex).encode()
    out = []
    for n in names:
        if not n or n == skip:
            continue
        top = n.split(b"/", 1)[0]
        if top.startswith(b"build") or top.startswith(b"Build"):
            continue
        out.append(n)
    return sorted(set(out))


def version(cmd):
    try:
        return subprocess.run([cmd, "--version"], capture_output=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return b"(none: " + cmd.encode() + b")"


def source_id(fex, header, compiler, files):
    h = hashlib.sha256()

    def part(name, data):
        h.update(name.encode() + b"\0" + str(len(data)).encode() + b"\0")
        h.update(data)

    part("head", git(fex, "rev-parse", "HEAD"))
    part("submodules", git(fex, "submodule", "status", "--recursive"))
    part("diff", git(fex, "diff", "HEAD", "--binary", "--no-ext-diff", "--submodule=diff"))
    for n in untracked(fex, header):
        p = os.path.join(fex, n.decode())
        if os.path.isfile(p):
            with open(p, "rb") as f:
                part("file:" + n.decode(), f.read())
    part("compiler", version(compiler))
    part("cmake", version("cmake"))
    for p in files:
        with open(p, "rb") as f:
            part("script:" + os.path.basename(p), f.read())
    return h.hexdigest()


def main(argv):
    if len(argv) < 4:
        print("usage: silverspot-fex-source-id.py <FEX> <header> <compiler> [file...]", file=sys.stderr)
        return 2
    fex, header, compiler, files = argv[1], argv[2], argv[3], argv[4:]
    try:
        os.remove(header)
    except FileNotFoundError:
        pass
    try:
        sid = source_id(fex, header, compiler, files)
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"::warning::no FEX source id ({e}); the translation cache keeps one file per build", file=sys.stderr)
        return 0
    with open(header, "w") as f:
        f.write("// Silverspot: written by tools/silverspot-fex-source-id.py for this build; not part of FEX.\n")
        f.write(f'#define SILVERSPOT_FEX_SOURCE_ID "{sid}"\n')
    print(sid)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
