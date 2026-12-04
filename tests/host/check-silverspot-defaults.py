#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): Silverspot's own defaults ($SILVERSPOT_CFG_DEFAULTS, app/Madeira/SilverspotDefaults.swift) are read by
# build/madeira_cfg.h before bcd.cfg and a game's own lines, so either always wins; unset or missing, nothing changes. Compiles the
# production header into a small reader (as check-cfg-game.py does) and checks the source hooks.
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
CC = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
ok = True


def check(cond, what, detail=None):
    global ok
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or detail is None else f"  {detail!r}"))
    ok = ok and cond


HARNESS = r'''
#include <stdio.h>
#include "madeira_cfg.h"
int main(int argc, char **argv)
{
    for (int i = 1; i < argc; i++) {
        char v[256];
        int found = madeira_cfg_get(argv[i], v, sizeof v);
        printf("%s=%s\n", argv[i], found ? v : "<unset>");
    }
    return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    (tmp / "c.c").write_text(HARNESS)
    subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-I", str(R / "build"),
                    str(tmp / "c.c"), "-o", str(tmp / "c")], check=True)
    docs = tmp / "Documents"
    docs.mkdir()
    defaults, game = tmp / "defaults.cfg", tmp / "game.cfg"

    def run(defaults_path=None, game_path=None, keys=("pso-archive", "pool", "fence-chain")):
        env = {k: v for k, v in os.environ.items() if k not in ("MADEIRA_CFG_GAME", "SILVERSPOT_CFG_DEFAULTS", "CFFIXED_USER_HOME")}
        env["MADEIRA_DOCS_DIR"] = str(docs)
        if defaults_path is not None:
            env["SILVERSPOT_CFG_DEFAULTS"] = str(defaults_path)
        if game_path is not None:
            env["MADEIRA_CFG_GAME"] = str(game_path)
        out = subprocess.run([str(tmp / "c")] + list(keys), check=True, capture_output=True, text=True, env=env).stdout
        return dict(line.split("=", 1) for line in out.split())

    defaults.write_text("# Silverspot\npso-archive = 1\npool = 512\n")
    r = run(defaults)
    check(r["pso-archive"] == "1" and r["pool"] == "512", "without bcd.cfg, Silverspot's defaults count", r)
    (docs / "bcd.cfg").write_text("pool = 896\n")
    r = run(defaults)
    check(r["pool"] == "896" and r["pso-archive"] == "1", "bcd.cfg wins; keys it does not set come from the defaults", r)
    game.write_text("pso-archive = 0\n")
    r = run(defaults, game)
    check(r["pso-archive"] == "0" and r["pool"] == "896", "the game's own line wins over the defaults", r)
    r = run(None)
    check(r["pso-archive"] == "<unset>" and r["pool"] == "896", "no defaults file named: as before", r)
    r = run(tmp / "missing.cfg")
    check(r["pso-archive"] == "<unset>" and r["fence-chain"] == "<unset>", "a missing defaults file: as before", r)

APP = R / "app/Madeira"
check("SilverspotDefaults.apply()" in (APP / "SilverspotFastLoad.swift").read_text(), "each start writes the file before Wine starts")
src = (APP / "SilverspotDefaults.swift").read_text()
check('setenv("SILVERSPOT_CFG_DEFAULTS"' in src and '("pso-archive", "1")' in src, "the file is named to the engine and carries pso-archive")
check("SilverspotDefaults.swift" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "the Xcode project builds it")
sys.exit(0 if ok else 1)
