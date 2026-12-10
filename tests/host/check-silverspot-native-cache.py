#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): checks the native tier of the translation cache (roadmap C3): the FEX patch (tools/patch-fex-ios-nativecache.py)
# on the pinned FEX after the translation cache's, and build/fex-ircache/SilverspotIRCache.cpp compiled against stand-ins for FEX
# (tests/host/native-cache) and run as three "starts" of one game: a block kept, found again, refused when the game's code changed, when
# a relocation is of a kind the tier never keeps, when the file is torn or damaged, and compared rather than used with verify.
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
failures = 0


def check(cond, what, detail=""):
    global failures
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f"\n     {detail}"))
    failures += 0 if cond else 1


def read(rel):
    return (R / rel).read_text(errors="replace")


# ---- wiring
for script in ("tools/build-xtajit64.sh", "tools/build-xtajit-wow64.sh"):
    text = read(script)
    i, s, c = text.find("patch-fex-ios-ircache.py"), text.find("patch-fex-ios-stats.py"), text.find("patch-fex-ios-nativecache.py")
    check(0 <= i < s < c, f"{script}: the native tier is patched in after the translation cache and the counters")
    check("the native translation cache was not applied" in text, f"{script}: a FEX that moved builds without it, with a warning")
    restores = [l for l in text.splitlines() if "checkout" in l and "JIT/JIT.cpp" in l]
    check(any(all(f in l for f in ("ArchHelpers/Arm64Emitter.cpp", "CPUBackend.h", "JIT/JITClass.h", "Core.cpp")) for l in restores),
          f"{script}: every FEX file the patch touches is restored afterwards")
check("tests/host/check-silverspot-native-cache.py" in read(".github/workflows/build-ipa.yml"), "build-ipa.yml runs this check")
catalog = read("build/tools/gen-config-catalog.py")
check('"env.SILVERSPOT_FEX_NATIVECACHE"' in catalog, "the switch is in the settings catalog")
check("env.SILVERSPOT_FEX_NATIVECACHE" in read("app/Madeira/ConfigCatalog.generated.swift"), "the generated catalog has it (gen-config-catalog.py ran)")
check((R / "docs/silverspot/native-cache.md").is_file() and "not tried on a device" in read("docs/silverspot/native-cache.md").lower(),
      "docs/silverspot/native-cache.md says what is untried")
check("roadmap C3" in read("CHANGES-Silverspot.md"), "CHANGES-Silverspot.md has the entry")
src = read("build/fex-ircache/SilverspotIRCache.cpp")
check(src.count("SILVERSPOT_NATIVE_CORRUPT(") >= 5 and "SILVERSPOT_NATIVE_HIT()" in src, "native refusals and hits reach the counters")
check('strcmp(V, "0") != 0' in src and 'strcmp(Mode, "verify") == 0' in src, "SILVERSPOT_FEX_NATIVECACHE: unset or 0 off, verify compares")
check('strcmp(Mode, "auto") == 0' in src and "NativeTrustNeed = 256" in src, "SILVERSPOT_FEX_NATIVECACHE=auto: 256 blocks the same before kept code is used")

# ---- the FEX patch on the pinned FEX
fex = R / "FEX/FEXCore/Source/Interface/Core"
FILES = ("Core.cpp", "Frontend.h", "CPUBackend.h", "JIT/JIT.cpp", "JIT/JITClass.h", "ArchHelpers/Arm64Emitter.cpp")
if (fex / "Core.cpp").is_file():
    for with_stats in (False, True):
        label = "with the counters" if with_stats else "without the counters"
        with tempfile.TemporaryDirectory() as d:
            t = pathlib.Path(d)
            core = t / "FEXCore/Source/Interface/Core"
            for f in FILES:
                (core / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(fex / f, core / f)
            shutil.copy(R / "FEX/FEXCore/Source/CMakeLists.txt", t / "FEXCore/Source/CMakeLists.txt")
            alone = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-nativecache.py"), str(t)], capture_output=True, text=True)
            check(alone.returncode != 0 and (core / "Core.cpp").read_text() == (fex / "Core.cpp").read_text(),
                  f"FEX ({label}): refused, changing nothing, without the translation cache")
            ir = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-ircache.py"), str(t)], capture_output=True, text=True)
            check(ir.returncode == 0, f"FEX ({label}): the translation cache applies first", ir.stderr[-300:])
            if with_stats:
                st = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-stats.py"), str(t)], capture_output=True, text=True)
                check(st.returncode == 0, f"FEX ({label}): the counters apply", st.stderr[-300:])
            first = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-nativecache.py"), str(t)], capture_output=True, text=True)
            check(first.returncode == 0, f"FEX ({label}): the native tier applies", first.stderr[-300:])
            texts = {f: (core / f).read_text() for f in FILES}
            again = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-nativecache.py"), str(t)], capture_output=True, text=True)
            check(again.returncode == 0 and all((core / f).read_text() == texts[f] for f in FILES), f"FEX ({label}): a second run changes nothing")
            mark = "silverspot-nativecache-v1"
            check(all(mark in texts[f] for f in ("Core.cpp", "CPUBackend.h", "JIT/JIT.cpp", "JIT/JITClass.h", "ArchHelpers/Arm64Emitter.cpp")),
                  f"FEX ({label}): every file carries the mark")
            emitter = texts["ArchHelpers/Arm64Emitter.cpp"]
            check("NOPPad = EnableCodeCaching || FEXCore::SilverspotIRCache::NativePadding();" in emitter,
                  f"FEX ({label}): relocated constants are padded with the switch alone (not FEX's code caching, which turns on more)")
            jit = texts["JIT/JIT.cpp"]
            check("GetCodeCache().ApplyCodeRelocations(SilverspotBakedBase" in jit and "GetCodeCache().ApplyCodeRelocations(0" in jit,
                  f"FEX ({label}): a kept block is relocated for this run, a new one for storage")
            core_txt = texts["Core.cpp"]
            hit, gen = core_txt.find("NativeLookup("), core_txt.find("  // Generate IR + Meta Info")
            check(0 <= hit < gen, f"FEX ({label}): the native lookup comes before the frontend")
            check("GDBSymbols" in core_txt[hit - 800:hit] or "GDBSymbols" in core_txt[hit:hit + 800], f"FEX ({label}): not with GDB symbols")
            k, s = core_txt.find("SilverspotKeep("), core_txt.find("NativeStore(")
            check(0 <= k < s, f"FEX ({label}): a block is kept after the compile its IR allowed")
else:
    print("skip FEX: the submodule is not checked out")

# ---- SilverspotIRCache.cpp on the host
cxx = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
xxh, fmt = R / "FEX/External/xxhash/xxhash.h", R / "FEX/External/fmt/include"
if not cxx or not xxh.is_file() or not (fmt / "fmt/format.h").is_file():
    print("skip the host run: no C++ compiler, or FEX's xxhash and fmt are not checked out")
else:
    here = R / "tests/host/native-cache"
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        inc = t / "inc"
        for h in ("Interface/Context/Context.h", "Interface/Core/Frontend.h", "FEXCore/Debug/InternalThreadState.h", "FEXCore/HLE/SyscallHandler.h",
                  "FEXCore/Utils/LogManager.h", "FEXCore/fextl/fmt.h", "FEXCore/fextl/string.h", "FEXCore/fextl/unordered_map.h",
                  "FEXCore/fextl/set.h", "FEXCore/fextl/vector.h"):
            (inc / h).parent.mkdir(parents=True, exist_ok=True)
            (inc / h).write_text(f'#pragma once\n#include "{here / "stubs.h"}"\n')
        shutil.copy(R / "build/fex-ircache/SilverspotIRCache.h", inc / "Interface/Core/SilverspotIRCache.h")
        # The bucket mixes in the module's own address, which moves from run to run here (ASLR): fixed for the test.
        anchor = "reinterpret_cast<uintptr_t>(&Init);"
        check(src.count(anchor) == 1, "the bucket's module address is where the test pins it")
        (t / "SilverspotIRCache.cpp").write_text(src.replace(anchor, "uintptr_t {0x5151};"))
        builds = {}
        for with_stats in (False, True):
            out = t / ("run-stats" if with_stats else "run")
            extra = []
            if with_stats:
                sinc = t / "sinc/Interface/Core"
                sinc.mkdir(parents=True)
                shutil.copy(R / "build/fex-ircache/SilverspotStatsFEX.h", sinc / "SilverspotStatsFEX.h")
                shutil.copy(R / "build/silverspot-stats/silverspot_stats.h", sinc / "silverspot_stats.h")
                extra = ["-DWITH_STATS", "-I", str(t / "sinc")]
            r = subprocess.run([cxx, "-std=c++20", "-O1", "-Wall", "-Wno-unused-function", "-DFMT_HEADER_ONLY", "-DXXH_INLINE_ALL", "-I", str(inc), "-I", str(fmt),
                                "-I", str(xxh.parent), *extra, str(t / "SilverspotIRCache.cpp"), str(here / "main.cpp"), "-o", str(out), "-lpthread"],
                               capture_output=True, text=True)
            check(r.returncode == 0, f"SilverspotIRCache.cpp compiles on the host ({'with' if with_stats else 'without'} the counters)", r.stderr[-1200:] if "error" not in r.stderr else r.stderr[r.stderr.find("error") - 300:][:1500])
            builds[with_stats] = out if r.returncode == 0 else None

        def run(binary, folder, mode, *args, native="1", rebase=False, trust=None, slot=None, game=None):
            env = dict(os.environ, SILVERSPOT_FEX_IRCACHE=str(folder) + "/")
            env.pop("SILVERSPOT_FEX_NATIVECACHE_GAME", None)
            if game is not None:
                env["SILVERSPOT_FEX_NATIVECACHE_GAME"] = game
            env.pop("SILVERSPOT_FEX_NATIVECACHE", None)
            env.pop("SILVERSPOT_FEX_NATIVECACHE_TRUST", None)
            env.pop("SS_TEST_SLOT", None)
            if trust is not None:
                env["SILVERSPOT_FEX_NATIVECACHE_TRUST"] = str(trust)
            if slot is not None:
                env["SS_TEST_SLOT"] = str(slot)
            env.pop("SILVERSPOT_STATS", None)
            env.pop("SS_TEST_REBASE", None)
            if rebase:
                env["SS_TEST_REBASE"] = "1"
            if native is not None:
                env["SILVERSPOT_FEX_NATIVECACHE"] = native
            r = subprocess.run([str(binary), mode, *args], capture_output=True, text=True, env=env, timeout=60)
            return r.returncode, r.stdout

        def cachefile(folder):
            files = [p for p in pathlib.Path(folder).iterdir() if p.suffix == ".ssir"]
            return files[0] if len(files) == 1 else None

        b = builds.get(False)
        code, probe = run(b, t / "probe", "keepbase") if b else (1, "")
        if b and code == 90:
            print("skip the host run: the test image's fixed address is taken on this machine")
        elif b:
            code, out = run(b, t / "off", "keepbase", native=None)
            check(code == 0 and "padding=0 native=0" in out and "keepbase=0 " in out, "unset: no padding, nothing kept", out)
            code, out = run(b, t / "zero", "keepbase", native="0")
            check(code == 0 and "padding=0 native=0" in out, "SILVERSPOT_FEX_NATIVECACHE=0 is off", out)
            code, out = run(b, t / "kb", "keepbase")
            check(code == 0 and "padding=1 native=1" in out and "keepbase=0x1ffffff000 other=0" in out,
                  "a block whose IR was kept is to be kept, at the image's start; a different block is not", out)

            a = t / "a"
            code, out = run(b, a, "store")
            check(code == 0 and "stored" in out, "start 1: the block is kept", out)
            code, out = run(b, a, "lookup")
            check(code == 0 and "hit base=0x1ffffff000 same-code=1 same-relocations=1 entries=1 entry0=0x2000000040@4 codebegin=4 codeonly=200 pages=1" in out,
                  "start 2: the same code, relocations and entry point come back", out)
            code, out = run(b, a, "lookup", "change")
            check(code == 0 and "miss" in out, "start 3, the game updated: refused", out)
            code, out = run(b, a, "lookup")
            check(code == 0 and "hit " in out, "the record is still good for the unchanged code", out)
            # Roadmap C4a: records are image-relative.
            code, out = run(b, a, "lookup", rebase=True)
            check(code == 0 and "hit base=0x20fffff000 same-code=1 same-relocations=1 entries=1 entry0=0x2100000040@4" in out and "pages=1" in out,
                  "C4a: the image loaded elsewhere (same bytes) gets the record, placed at its new address", out)
            code, out = run(b, a, "lookup", "change", rebase=True)
            check(code == 0 and "miss" in out, "C4a: loaded elsewhere with changed bytes: refused", out)
            rb = t / "rebased-first"
            run(b, rb, "store", rebase=True)
            code, out = run(b, rb, "lookup")
            check(code == 0 and "hit base=0x1ffffff000" in out and "entry0=0x2000000040@4" in out, "C4a: kept at the higher address, placed at the lower", out)

            th = t / "thunk"
            run(b, th, "thunk")
            code, out = run(b, th, "lookup")
            check(code == 0 and "miss" in out, "a record with a relocation of a kind the tier never keeps is refused", out)

            for name, damage in (("torn", "tail"), ("damaged", "code")):
                f = t / name
                shutil.copytree(a, f)
                p = cachefile(f)
                data = bytearray(p.read_bytes())
                if damage == "tail":
                    data = data[:-17]
                else:
                    data[-40] ^= 0x5A
                p.write_bytes(bytes(data))
                code, out = run(b, f, "lookup")
                check(code == 0 and "miss" in out, f"a {name} record is refused, not used", out)
                code, out = run(b, f, "store")
                code2, out2 = run(b, f, "lookup")
                check(code == 0 and code2 == 0 and "hit " in out2, f"after a {name} record the block is kept and found again", out + out2)

            v = t / "verify"
            shutil.copytree(a, v)
            code, out = run(b, v, "verify", native="verify")
            check(code == 0 and "placed-in-verify" not in out and "1 blocks the same as the copy kept earlier, 0 different" in out,
                  "verify: never placed, the same block compares the same", out)
            code, out = run(b, v, "verify", "other", native="verify")
            check(code == 0 and "differs from the copy kept earlier (code+" in out and "0 blocks the same as the copy kept earlier, 1 different" in out,
                  "verify: a block translated differently is reported with where it differs", out)
            before = cachefile(a).read_bytes()
            run(b, a, "store")
            check(cachefile(a).read_bytes() == before, "a block kept once is not appended again")

            # Silverspot (2026-12-10): a key held by other guest code (an image unpacked in memory after it was translated from its file).
            u = t / "unpacked"
            shutil.copytree(a, u)
            code, out = run(b, u, "store", "change")
            code2, out2 = run(b, u, "lookup", "change")
            check(code == 0 and code2 == 0 and "hit " in out2, "a key held by other guest code is taken over by the code that runs", out + out2)
            code, out = run(b, u, "lookup")
            check(code == 0 and "miss" in out, "and the old code is no longer found under it", out)
            size = cachefile(u).stat().st_size
            run(b, u, "store", "change")
            check(cachefile(u).stat().st_size == size, "the block that took the key is not appended again")

            # The game's other processes append to the same file.
            m = t / "two"
            other = f"SS_TEST_SLOT=1 '{b}' store >/dev/null"
            code, out = run(b, m, "storeafter", other)
            check(code == 0 and "stored" in out, "a second process appends while the first has the file open", out)
            code, out = run(b, m, "lookup")
            code2, out2 = run(b, m, "lookup", slot=1)
            check(code == 0 and code2 == 0 and "hit " in out and "hit " in out2, "both processes' blocks are found again (neither wrote over the other)", out + out2)
            raw = cachefile(m).read_bytes()
            check(raw.count(b"SSNC") == 2 and raw.count(b"SSIR") == 2, "the file holds both processes' records", f"{raw.count(b'SSNC')} native, {raw.count(b'SSIR')} IR")

            # SILVERSPOT_FEX_NATIVECACHE=auto: the tier checks itself on this device.
            au = t / "auto"
            code, out = run(b, au, "store", native="auto", trust=2)
            check(code == 0 and "padding=1 native=0" in out and "stored" in out and "auto, checking" in out, "auto, start 1: the block is kept, nothing is placed yet", out)
            code, out = run(b, au, "lookup", native="auto", trust=2)
            check(code == 0 and "miss" in out, "auto: kept code is not placed before it has been checked", out)
            code, out = run(b, au, "verify", native="auto", trust=2)
            ssnt = [p for p in au.iterdir() if p.suffix == ".ssnt"]
            check(code == 0 and "placed-in-verify" not in out and len(ssnt) == 1 and ssnt[0].read_text().split()[-1] == "1",
                  "auto, start 2: the block translated again is the same: counted beside the cache file", out)
            code, out = run(b, au, "verify", native="auto", trust=2)
            check(code == 0 and "kept ARM64 code is used from here on" in out and ssnt[0].read_text().split()[-1] == "2",
                  "auto, start 3: enough blocks the same: kept code is used from here on, in the same run", out)
            code, out = run(b, au, "lookup", native="auto", trust=2)
            check(code == 0 and "padding=1 native=1" in out and "hit " in out and "auto, on" in out, "auto, start 4: kept code is placed", out)
            code, out = run(b, au, "lookup", native="auto")
            check(code == 0 and "native=0" in out and "miss" in out, "auto: 2 of the usual 256 is not enough", out)
            code, out = run(b, au, "verify", "other", native="auto", trust=2)
            check(code == 0 and "placed-in-verify" in out and "kept ARM64 code is not used for this file again" in out and
                  len([p for p in au.iterdir() if p.suffix == ".ssnd"]) == 1,
                  "auto: a block that comes out different after that turns the tier off for the file", out)
            code, out = run(b, au, "lookup", native="auto", trust=2)
            check(code == 0 and "native=0" in out and "miss" in out and "auto, off" in out, "auto: and it stays off at the next start", out)
            code, out = run(b, au, "lookup")
            check(code == 0 and "hit " in out, "auto's verdict does not bind SILVERSPOT_FEX_NATIVECACHE=1", out)
            # Each game's check is its own: games of one configuration share the cache file.
            code, out = run(b, au, "lookup", native="auto", trust=2, game="00aa11bb22cc33dd")
            check(code == 0 and "auto, checking" in out and "miss" in out, "auto: another game of the same file starts its own check", out)
            run(b, au, "verify", native="auto", trust=1, game="00aa11bb22cc33dd")
            code, out = run(b, au, "lookup", native="auto", trust=1, game="00aa11bb22cc33dd")
            names = sorted(p.name for p in au.iterdir() if p.suffix in (".ssnt", ".ssnd"))
            check(code == 0 and "hit " in out and len(names) == 3 and any(n.endswith("-00aa11bb22cc33dd.ssnt") for n in names),
                  "auto: and is not held back by the first game's refusal", out + " ".join(names))
            code, out = run(b, au, "store", native="auto", game="../../x")
            check(code == 0 and (au / (cachefile(au).stem + "-______x.ssnt")).is_file() and not (t / "x.ssnt").exists(),
                  "auto: a game name is only letters and digits in the file names", out)
            sp = t / "spot"
            run(b, sp, "store", native="auto", trust=1)
            run(b, sp, "verify", native="auto", trust=1)
            hits = sum("hit " in run(b, sp, "lookup", native="auto", trust=1)[1] for _ in range(3))
            check(hits == 3, "auto: a trusted file places its blocks", str(hits))

            s = builds.get(True)
            if s:
                st = t / "stats"
                run(s, st, "store")
                code, out = run(s, st, "lookup")
                check(code == 0 and "stats native-hit=1" in out, "a hit is counted (blocks-native-hit)", out)
                sth = t / "stats-thunk"
                run(s, sth, "thunk")
                code, out = run(s, sth, "lookup")
                check(code == 0 and "miss" in out and "stats corrupt=1" in out, "a refused relocation kind is counted", out)
                f = t / "stats-damaged"   # (its own build: the bucket names the build, so the other binary's file is not read)
                run(s, f, "store")
                p = cachefile(f)
                data = bytearray(p.read_bytes())
                data[-40] ^= 0x5A
                p.write_bytes(bytes(data))
                code, out = run(s, f, "lookup")
                check(code == 0 and "stats corrupt=1" in out, "a damaged record is counted ([cache-miss-corrupt])", out)

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
