#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): GnuTLS 3.8.13 and Nettle 3.10.2, built from the tracked sources and linked (docs/silverspot/gnutls.md).
"""Checks the GnuTLS stack the app links.

- build/gnutls-ios/build.sh builds GMP 6.3.0, Nettle 3.10.2 and GnuTLS 3.8.13, and SHA256SUMS has the three tracked tarballs'
  checksums (GnuTLS 3.8.13's is the one in Ubuntu's signed source index, Nettle 3.10.2's is upstream's signed release);
- each tarball holds its version's folder and NEWS;
- the old tarballs and the archives Madeira built are no longer tracked, and .gitignore lists the archives;
- build-ipa.yml restores and saves the stack under a key with the new versions, and copies the four built archives into
  app/Madeira after the build, checking that libgnutls.a is 3.8.13, before anything links them;
- every GnuTLS function Wine's bcrypt, secur32 and crypt32 unix sides look up is declared in 3.8.13's public headers;
- the notices name the new versions.
"""
import hashlib
import re
import subprocess
import sys
import tarfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
failed = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failed.append(what)


src = root / "build/gnutls-ios/src"
build = (root / "build/gnutls-ios/build.sh").read_text()
for name, ver in (("GMP", "6.3.0"), ("NETTLE", "3.10.2"), ("GNUTLS", "3.8.13")):
    check(re.search(rf"^{name}_VER={re.escape(ver)}$", build, re.M) is not None, f"build/gnutls-ios/build.sh builds {name} {ver}")

expected = {
    "gmp-6.3.0.tar.xz": "a3c2b80201b89e68616f4ad30bc66aee4927c3ce50e33929ca819d5c43538898",
    "gnutls-3.8.13.tar.xz": "ffed8ec1bf09c2426d4f14aae377de4753b53e537d685e604e99a8b16ca9c97e",
    "nettle-3.10.2.tar.gz": "fe9ff51cb1f2abb5e65a6b8c10a92da0ab5ab6eaf26e7fc2b675c45f1fb519b5",
}
sums = {}
for line in (src / "SHA256SUMS").read_text().splitlines():
    digest, name = line.split()
    sums[name] = digest
check(sums == expected, "SHA256SUMS holds the three tarballs' checksums")
for name, digest in expected.items():
    path = src / name
    check(path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"{name} is tracked and matches")
for gone in ("gnutls-3.8.9.tar.xz", "nettle-3.10.1.tar.gz"):
    check(not (src / gone).exists(), f"{gone} is gone")

headers = ""
for name, top in (("gnutls-3.8.13.tar.xz", "gnutls-3.8.13"), ("nettle-3.10.2.tar.gz", "nettle-3.10.2")):
    path = src / name
    if not path.exists():
        continue
    with tarfile.open(path) as t:
        names = t.getnames()
        check(all(n == top or n.startswith(top + "/") for n in names) and f"{top}/NEWS" in names,
              f"{name} holds {top}/ with its NEWS")
        if top.startswith("gnutls"):
            news = t.extractfile(f"{top}/NEWS").read().decode("utf-8", "replace")
            check(news.lstrip().startswith("GnuTLS NEWS") and "* Version 3.8.13 (released 2026-04-29)" in news,
                  "GnuTLS's NEWS starts at 3.8.13")
            for n in names:
                if re.fullmatch(rf"{top}/lib/includes/gnutls/[a-z0-9_]+\.h(\.in)?", n):
                    headers += t.extractfile(n).read().decode("utf-8", "replace")

tracked = subprocess.run(["git", "-C", str(root), "ls-files", "app/Madeira"], capture_output=True, text=True).stdout.split()
archives = ["libgmp.a", "libnettle.a", "libhogweed.a", "libgnutls.a"]
check(not any(f"app/Madeira/{a}" in tracked for a in archives), "the archives Madeira built are no longer tracked")
ignore = (root / ".gitignore").read_text().splitlines()
check(all(f"app/Madeira/{a}" in ignore for a in archives), ".gitignore lists the four archives")

wf = (root / ".github/workflows/build-ipa.yml").read_text()
key = "key: gnutls-ios-gmp6.3.0-nettle3.10.2-gnutls3.8.13-v1"
check(wf.count(key) == 2 and "gnutls3.8.9" not in wf, "the cache key names the new versions (restore and save)")
link = wf.find("- name: Link the GnuTLS stack built from build/gnutls-ios/src (Silverspot)")
build_step = wf.find("- name: Build GnuTLS stack for iOS")
verify = wf.find("- name: Verify all linked archives exist")
check(0 < build_step < link < verify, "the built archives are copied after the build and before the archives are checked")
step = wf[link:wf.find("\n      - name:", link + 10)]
check(all(a in step for a in archives) and 'cp "toolchains/gnutls-ios/lib/$a" "app/Madeira/$a"' in step
      and 'grep -qx "3.8.13"' in step, "the copy step copies all four and checks the version")

wine = root / "wine"
sources = [wine / "dlls/bcrypt/gnutls.c", wine / "dlls/secur32/schannel_gnutls.c", wine / "dlls/crypt32/unixlib.c"]
if all(p.exists() for p in sources) and headers:
    wanted = set()
    for p in sources:
        text = p.read_text(errors="replace")
        wanted |= set(re.findall(r"LOAD_FUNCPTR(?:_OPT)?\(\s*([A-Za-z0-9_]+)", text))
        wanted |= set(re.findall(r'dlsym\([^,]+,\s*"([A-Za-z0-9_]+)"', text))
    wanted.discard("f")
    missing = sorted(w for w in wanted if not re.search(rf"\b{w}\s*\(", headers))
    check(len(wanted) > 80 and not missing,
          f"the {len(wanted)} GnuTLS functions Wine looks up are declared in 3.8.13" + (f" (missing: {missing})" if missing else ""))
else:
    print("SKIP the Wine sources or the headers are not here")

for rel in ["THIRD-PARTY-NOTICES.md", "app/Madeira/legal/THIRD-PARTY-NOTICES.md"]:
    text = (root / rel).read_text()
    check("| **GnuTLS** 3.8.13 |" in text and "| **Nettle / Hogweed** 3.10.2 |" in text
          and "build/gnutls-ios/src/gnutls-3.8.13.tar.xz" in text and "build/gnutls-ios/src/nettle-3.10.2.tar.gz" in text,
          f"{rel} names GnuTLS 3.8.13 and Nettle 3.10.2")
txt = (root / "app/Madeira/licenses/THIRD-PARTY-NOTICES.txt").read_text()
check("GnuTLS 3.8.13:" in txt and "Nettle 3.10.2 and Hogweed 3.10.2:" in txt, "app/Madeira/licenses/THIRD-PARTY-NOTICES.txt")
doc = (root / "docs/silverspot/gnutls.md").read_text()
check("3.8.13" in doc and "## Limits" in doc, "docs/silverspot/gnutls.md")
check("GnuTLS 3.8.13" in (root / "CHANGES-Silverspot.md").read_text(), "CHANGES-Silverspot.md")

if failed:
    print(f"{len(failed)} check(s) failed")
    sys.exit(1)
print("all good")
