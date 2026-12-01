#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot: the KosmicKrisp series (build/mesa-ios/silverspot-kk) is what the build script names: its hash is the one written
# there (the script is in the KosmicKrisp cache key, so a changed series must change the script), Playport's patches come first in
# name order and BCD's five rebased last, and the build applies it unless SILVERSPOT_KK_SERIES=bcd.
import hashlib
import pathlib
import sys

R = pathlib.Path(__file__).resolve().parents[2]
mesa = R / "build/mesa-ios"
series = sorted((mesa / "silverspot-kk").glob("*.patch"))
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


digest = hashlib.sha256(b"".join(p.read_bytes() for p in series)).hexdigest()[:16]
bcd = (mesa / "build-kosmickrisp-bcd.sh").read_text()
recipe = (mesa / "build-kosmickrisp.sh").read_text()
check(f"silverspot-kk series hash {digest}" in bcd, f"the build script names the series' hash ({digest})")
check(f"Series hash {digest}" in (mesa / "silverspot-kk/README.md").read_text(), "the README names it too")
names = [p.name for p in series]
check(len(names) == 130 and names[-5:] == [
    "9032-kk-in-process-opaque-fd-memory-and-semaphores.patch", "9033-kk-snorm-color-attachments-report-blending.patch",
    "9034-kk-log-the-msl-source-metal-refused.patch", "9035-kk-drop-stores-to-multisampled-storage-images.patch",
    "9036-wsi-metal-apple-frame-interpolation-MADEIRA_VT_INTERP.patch"], "125 Playport patches, then BCD's five")
check(all(p.read_text(errors="replace").startswith("From: BCD <190844990+thebcd69@users.noreply.github.com>") for p in series[-5:]),
      "BCD's five keep their authorship")
check('set -- "$HERE"/silverspot-kk/*.patch' in recipe and '"${SILVERSPOT_KK_SERIES:-full}" = full' in bcd,
      "the build applies it unless SILVERSPOT_KK_SERIES=bcd")
print("PASS: Silverspot's KosmicKrisp series" if ok else "FAIL: Silverspot's KosmicKrisp series")
sys.exit(0 if ok else 1)
