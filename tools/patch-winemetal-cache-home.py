#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): DXMT's shader caches (its converted shaders and Metal's pipeline cache, both through cache.c's
# resolve_cache_dir) go to Application Support/Silverspot/DXMTCache, which iOS keeps, instead of Library/Caches, which iOS empties
# when storage runs low (every shader is then compiled again, mid-game). The app keeps the folder out of backups
# (SilverspotBackup.swift) and moved the old Library/Caches/dxmt there once (SilverspotFastLoad.apply).
#   env.SILVERSPOT_DXMT_CACHE_HOME = 0   back to Library/Caches.
#   env.SILVERSPOT_DXMT_CACHE_64 = 1     64-bit callers use this folder too (BCD keeps Darwin's user cache lookup for them, which may
#                                        find nothing on iOS: then such a game has no DXMT shader cache). Off until tried on a device.
# env.DXMT_IOS_CACHE_DIR still decides first, as in BCD. Native only; idempotent; fails by name if an anchor moved.
import pathlib
import sys

PATH = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("dxmt/src/winemetal/unix/cache.c")
MARK = "Silverspot (2026-12-04): cache home"

EDITS = [
    ("""  if (e && *e)
    return strcmp(e, "0") != 0;
  return ios_wow_base() != 0;
}""",
     """  if (e && *e)
    return strcmp(e, "0") != 0;
  /* Silverspot (2026-12-04): cache home -- env.SILVERSPOT_DXMT_CACHE_64 = 1 gives 64-bit callers the app's folder too. */
  const char *s64 = getenv("SILVERSPOT_DXMT_CACHE_64");
  if (s64 && strcmp(s64, "1") == 0)
    return true;
  return ios_wow_base() != 0;
}"""),
    ("""    NSString *base = NSSearchPathForDirectoriesInDomains(NSCachesDirectory, NSUserDomainMask, YES).firstObject;""",
     """    /* Silverspot: Application Support/Silverspot/DXMTCache unless env.SILVERSPOT_DXMT_CACHE_HOME = 0 (then Library/Caches). */
    const char *home = getenv("SILVERSPOT_DXMT_CACHE_HOME");
    NSString *base = (home && strcmp(home, "0") == 0)
        ? NSSearchPathForDirectoriesInDomains(NSCachesDirectory, NSUserDomainMask, YES).firstObject
        : [NSSearchPathForDirectoriesInDomains(NSApplicationSupportDirectory, NSUserDomainMask, YES).firstObject
              stringByAppendingPathComponent:@"Silverspot/DXMTCache"];"""),
]

text = PATH.read_text()
if MARK in text:
    print("patch-winemetal-cache-home: already applied")
    sys.exit(0)
for old, new in EDITS:
    if text.count(old) != 1:
        sys.exit(f"patch-winemetal-cache-home: anchor not found once: {old.splitlines()[0].strip()}")
    text = text.replace(old, new)
PATH.write_text(text)
print("patch-winemetal-cache-home: DXMT's caches in Application Support/Silverspot/DXMTCache")
