#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-06): checks Prepare's ahead-of-time stage (roadmap C4b): the FEX patch (tools/patch-fex-ios-aot.py) on a copy
# of the pinned FEX, the checkpoint's resume rules (build/silverspot-aot/SilverspotAotCheckpoint.h, run by tests/host/aot/main.cpp as
# silverspot-aot.exe's loop would), silverspot-aot.exe itself when an ARM64EC toolchain is here (AOT_BUILT=1 after
# build/silverspot-aot/build.sh in CI), and the app's wiring. Not run here: Wine, FEX, a device.
import os
import pathlib
import shutil
import struct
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
wf = read(".github/workflows/build-ipa.yml")
check("tests/host/check-silverspot-aot.py" in wf, "build-ipa.yml runs this check")
check("bash build/silverspot-aot/build.sh" in wf and "AOT_BUILT=1 python3 tests/host/check-silverspot-aot.py" in wf,
      "build-ipa.yml builds silverspot-aot.exe and checks it")
check(wf.find("run: bash tools/build-xtajit64.sh") < wf.find("bash build/silverspot-aot/build.sh"), "it is built after xtajit64.dll")
xs = read("tools/build-xtajit64.sh")
i, n = xs.find("patch-fex-ios-nativecache.py"), xs.find("patch-fex-ios-aot.py")
check(0 <= i < n, "build-xtajit64.sh applies the AOT patch after the native tier")
check("an ahead-of-time compile export was not applied" in xs or "the ahead-of-time compile export was not applied" in xs,
      "a FEX that moved builds without it, with a warning")
restore = [l for l in xs.splitlines() if "checkout" in l and "Source/Windows/ARM64EC/Module.cpp" in l]
check(any("Source/Windows/ARM64EC/libarm64ecfex.def" in l for l in restore) and xs.rfind(restore[0] if restore else "\0") > n,
      "Module.cpp and libarm64ecfex.def are restored after it")
check("app/Madeira/arm64ec-windows/silverspot-aot.exe" in read(".gitignore"), "the built exe is not committed")
catalog = read("build/tools/gen-config-catalog.py")
check('"silverspot-aot"' in catalog and '"silverspot-aot"' in read("app/Madeira/ConfigCatalog.generated.swift"),
      "the switch is in the settings catalog (and gen-config-catalog.py ran)")
pbx = read("app/Madeira.xcodeproj/project.pbxproj")
check(pbx.count("SilverspotAOT.swift") == 6, "SilverspotAOT.swift is in the app target")
lib = read("app/Madeira/Library.swift")
check(lib.count("SilverspotAOT.applyLaunch(for: id)") == 1 and
      lib.find("Self.restoreEpicHostStart(for: id)") < lib.find("SilverspotAOT.applyLaunch(for: id)") < lib.find("servicesScriptEnvironment {"),
      "Library.applyEnvironment: the stage's launch is set after configureLaunch and the Epic hold")
fin = lib[lib.find("    private func finish() {"):]
fin = fin[:fin.find("\n    }\n")]
check("let silverspotAOT = SilverspotAOT.sessionEnded()" in fin and "let sawProcess = self.sawProcess && !silverspotAOT" in fin
      and "AutoTune.enabled && !silverspotAOT" in fin and "if !silverspotAOT { SilverspotDLSS.sessionEnded() }" in fin
      and "if !silverspotAOT { GameSaveAuto.sessionEnded(" in fin,
      "Library.finish: the stage is no game session (no crash report, auto-tune, DLSS rule or save timing)")
prep = read("app/Madeira/SilverspotPrepare.swift")
check("SilverspotAOT.enabled" in prep and "SilverspotAOT.arm(plan)" in prep and "BCDLiveStore.shared.play(game)" in prep
      and "aotProgress(" in prep, "Prepare runs the stage first, shows its progress, then starts the game")
aot = read("app/Madeira/SilverspotAOT.swift")
check('MadeiraConfig.get("experimental-speed") == "1"' in aot and 'case "0": return false' in aot,
      "off by default; on with the switch or experimental-speed unless the switch says 0")
check("entry.bits != 32" in aot, "32-bit games are left to the play stage")
check('"C:\\\\windows\\\\system32\\\\silverspot-aot.exe"' in aot and 'setenv("MADEIRA_USE_ARM64EC", "1", 1)' in aot,
      "the stage starts the ARM64EC program by its full path (the bridge's ARM64EC set)")
for rel in ("build/silverspot-aot/silverspot-aot.cpp", "build/silverspot-aot/SilverspotAotCheckpoint.h", "app/Madeira/SilverspotAOT.swift",
            "tools/patch-fex-ios-aot.py", "build/silverspot-aot/build.sh", "tests/host/aot/main.cpp"):
    text = read(rel)
    check("SPDX-License-Identifier:" in text.split("\n", 3)[0] + text.split("\n", 3)[1] and "Silverspot (2026-12-06)" in text,
          f"{rel}: SPDX header and date")

# ---- the FEX patch on a copy
with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    ec = t / "fex/Source/Windows/ARM64EC"
    ec.mkdir(parents=True)
    for f in ("Module.cpp", "libarm64ecfex.def"):
        shutil.copy(R / "FEX/Source/Windows/ARM64EC" / f, ec / f)
    p = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-aot.py"), str(t / "fex")], capture_output=True, text=True)
    check(p.returncode == 0, "the patch applies to the pinned FEX", p.stderr + p.stdout)
    mod, d = (ec / "Module.cpp").read_text(), (ec / "libarm64ecfex.def").read_text()
    check('extern "C" uint64_t SilverspotCompileFromMap(uint64_t ModuleBase, const uint32_t* Rvas, uint64_t Count, uint64_t Budget)' in mod
          and "CTX->CompileRIP(Thread, ModuleBase + Rvas[i]);" in mod, "Module.cpp: the export compiles each start through CompileRIP")
    check("  SilverspotCompileFromMap\n" in d, "libarm64ecfex.def exports it")
    check('_stricmp(fextl::string {SilverspotRealName}.c_str(), "silverspot-aot.exe") == 0' in mod
          and "FEX::Config::LoadConfig(fextl::string {ExecutableName}" in mod,
          "SILVERSPOT_AOT_AS is read in silverspot-aot.exe only, and names the configuration FEX loads")
    before = (mod, d)
    p = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-aot.py"), str(t / "fex")], capture_output=True, text=True)
    check(p.returncode == 0 and ((ec / "Module.cpp").read_text(), (ec / "libarm64ecfex.def").read_text()) == before, "the patch is idempotent")
    shutil.copy(R / "FEX/Source/Windows/ARM64EC/Module.cpp", ec / "Module.cpp")
    (ec / "Module.cpp").write_text((ec / "Module.cpp").read_text().replace("void UpdateProcessorInformation(", "void UpdateProcessorInfo("))
    p = subprocess.run([sys.executable, str(R / "tools/patch-fex-ios-aot.py"), str(t / "fex")], capture_output=True, text=True)
    check(p.returncode != 0 and "anchor found 0 times" in (p.stderr + p.stdout), "a FEX that moved is refused loudly", p.stderr)

    # ---- checkpoint and resume
    cxx = shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")
    check(cxx is not None, "a C++ compiler is available")
    drv = t / "aot-loop"
    b = subprocess.run([cxx, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{R / 'build/silverspot-aot'}", str(R / "tests/host/aot/main.cpp"),
                        "-o", str(drv)], capture_output=True, text=True)
    check(b.returncode == 0, "the checkpoint driver builds", b.stderr[-1500:])
    if b.returncode == 0:
        cp = t / "aot-checkpoint.txt"
        mods = ["Game.exe:900:1a", "bin/Engine.dll:500:2b", "bin/Physics Lib.dll:300:3c", "bin/Audio.dll:100:4d"]

        def run(stop, ms):
            p = subprocess.run([str(drv), str(cp), str(stop), *ms], capture_output=True, text=True)
            return p.returncode, p.stdout.splitlines()

        code, out = run(2, mods)
        check(code == 9 and out == ["compile Game.exe", "compile bin/Engine.dll", "stopped bin/Physics Lib.dll"],
              "first run: modules in order; it stops inside the third (killed or crashed)", str(out))
        code, out = run(-1, mods)
        check(code == 0 and out == ["done Game.exe", "done bin/Engine.dll", "skip-after-stop bin/Physics Lib.dll", "compile bin/Audio.dll"],
              "second run: done modules are not compiled again; the one it stopped in is skipped once; the rest is compiled", str(out))
        code, out = run(-1, mods)
        check(code == 0 and out == ["done Game.exe", "done bin/Engine.dll", "skip bin/Physics Lib.dll", "done bin/Audio.dll"],
              "third run: nothing left to do (the skipped module stays skipped)", str(out))
        changed = [mods[0], "bin/Engine.dll:501:2b", "bin/Physics Lib.dll:300:3d", mods[3]]
        code, out = run(-1, changed)
        check(code == 0 and out == ["done Game.exe", "compile bin/Engine.dll", "compile bin/Physics Lib.dll", "done bin/Audio.dll"],
              "a file that changed (size or write time) is compiled again, a skipped one too", str(out))
        cp.write_bytes(cp.read_bytes() + b"garbage line\ndone x\n\xff\xfe\n")
        code, out = run(-1, changed)
        check(code == 0 and out[:2] == ["done Game.exe", "done bin/Engine.dll"], "damaged lines are ignored", str(out))

# ---- silverspot-aot.exe
exe = R / "app/Madeira/arm64ec-windows/silverspot-aot.exe"


def is_arm64ec_console(path):
    d = path.read_bytes()
    o = struct.unpack_from("<I", d, 60)[0]
    opt = o + 24
    nsec, optsize = struct.unpack_from("<H", d, o + 6)[0], struct.unpack_from("<H", d, o + 20)[0]
    secs = [struct.unpack_from("<IIII", d, opt + optsize + 40 * i + 8) for i in range(nsec)]

    def off(rva):
        return next(rp + rva - va for vs, va, rs, rp in secs if va <= rva < va + max(vs, rs))
    lc, = struct.unpack_from("<I", d, opt + 112 + 80)
    return (struct.unpack_from("<H", d, o + 4)[0] == 0x8664 and struct.unpack_from("<H", d, opt + 68)[0] == 3
            and lc and struct.unpack_from("<Q", d, off(lc) + 0xC8)[0] != 0)


if os.environ.get("AOT_BUILT") == "1":
    check(exe.is_file() and is_arm64ec_console(exe), "silverspot-aot.exe was built: an ARM64EC console program")
else:
    mingw = os.environ.get("MINGW") or str(R / "toolchains/llvm-mingw-20260421-ucrt-macos-universal/bin")
    clang = pathlib.Path(mingw) / "arm64ec-w64-mingw32-clang++"
    if clang.exists():
        with tempfile.TemporaryDirectory() as td:
            out = pathlib.Path(td) / "silverspot-aot.exe"
            b = subprocess.run([str(clang), "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{R / 'build/silverspot-aot'}",
                                str(R / "build/silverspot-aot/silverspot-aot.cpp"), str(R / "build/silverspot-aot/SilverspotStaticMap.cpp"),
                                "-static", "-o", str(out)], capture_output=True, text=True)
            check(b.returncode == 0 and is_arm64ec_console(out), "silverspot-aot.exe builds for ARM64EC with -Werror", b.stderr[-1500:])
    else:
        print("SKIP silverspot-aot.exe: no ARM64EC toolchain here (CI builds and checks it with AOT_BUILT=1)")

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
