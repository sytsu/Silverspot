#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): upstream FEX 6f29dfcbb's wraparound guard (tools/patch-fex-ios-upstream-range-wrap.py).
# Both FEX builds run it after the FEX-2612 changes (the 64-bit one before the exit pool, which stays last) and restore Frontend.cpp;
# it applies to the pinned FEX, twice is a no-op; the patched function, compiled here with a stand-in for the range query, refuses a
# wrapped range and keeps every other answer.
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
ok = True


def check(cond, what, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (("\n" + detail) if detail and not cond else ""))
    ok = ok and cond


script = R / "tools/patch-fex-ios-upstream-range-wrap.py"
check(script.read_text().startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-08)"), "SPDX header and date")
for name, exit_pool in (("build-xtajit64.sh", True), ("build-xtajit-wow64.sh", False)):
    s = (R / "tools" / name).read_text()
    i, j = s.find("tools/patch-fex-ios-upstream-2612.py"), s.find("tools/patch-fex-ios-upstream-range-wrap.py")
    check(0 <= i < j, f"{name}: after the FEX-2612 changes")
    if exit_pool:
        check(j < s.find('python3 "$R/tools/patch-fex-ios-ec-exit-pool.py" "$R/FEX"'), f"{name}: before the exit pool, which stays last")
    check("FEXCore/Source/Interface/Core/Frontend.cpp" in s[s.find("checkout --"):], f"{name}: Frontend.cpp is restored after the build")
    check("upstream range wraparound guard was not applied" in s, f"{name}: a moved anchor warns and builds without it")

src = R / "FEX/FEXCore/Source/Interface/Core/Frontend.cpp"
if not src.is_file():
    print("skip the FEX part: the submodule is not checked out")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        fe = t / "FEXCore/Source/Interface/Core/Frontend.cpp"
        fe.parent.mkdir(parents=True)
        shutil.copy(src, fe)
        r1 = subprocess.run([sys.executable, str(script), str(t)], capture_output=True, text=True)
        once = fe.read_text()
        r2 = subprocess.run([sys.executable, str(script), str(t)], capture_output=True, text=True)
        check(r1.returncode == 0 and "applied" in r1.stdout, "applies to the pinned FEX", r1.stdout + r1.stderr)
        check(r2.returncode == 0 and "already applied" in r2.stdout and fe.read_text() == once, "twice is a no-op")
        i = once.find("bool Decoder::CheckRangeExecutable(")
        body = once[i:once.find("\n}\n", i) + 3]
        check("if (Address + Size < Address) {\n    return false;\n  }" in body and body.find("Address + Size < Address") < body.find("while ("),
              "the guard comes first in CheckRangeExecutable")
        cxx = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
        if not cxx:
            print("skip the host run: no C++ compiler")
        else:
            # The function as patched, against a stand-in query: one executable range [0x10000, 0x20000).
            harness = r'''
#include <cstdint>
#include <cstdio>
struct RangeInfo { uint64_t Base, Size; bool Writable; };
struct Syscalls { RangeInfo QueryGuestExecutableRange(void*, uint64_t A) {
  return A >= 0x10000 && A < 0x20000 ? RangeInfo{0x10000, 0x10000, false} : RangeInfo{A, 0, false}; } };
struct Ctx { Syscalls* SyscallHandler; };
struct Decoder {
  Ctx* CTX; void* Thread = nullptr;
  uint64_t ExecutableRangeBase = 0, ExecutableRangeEnd = 0; bool ExecutableRangeWritable = false;
  bool CheckRangeExecutable(uint64_t Address, uint64_t Size);
};
''' + body.replace("bool Decoder::CheckRangeExecutable(", "bool Decoder::CheckRangeExecutable(", 1) + r'''
int main() {
  Syscalls S; Ctx C{&S}; int bad = 0;
  auto t = [&](uint64_t a, uint64_t n, bool want, uint64_t base, uint64_t end, const char* what) {
    Decoder D{&C}; D.ExecutableRangeBase = base; D.ExecutableRangeEnd = end;
    bool got = D.CheckRangeExecutable(a, n);
    printf("%s %s\n", got == want ? "ok  " : "FAIL", what); bad += got != want; };
  t(0x10000, 16, true, 0, 0, "inside the range");
  t(0x1fff8, 16, false, 0, 0, "running off its end");
  t(0x30000, 16, false, 0, 0, "outside any range");
  t(~0ull - 7, 16, false, 0x10000, 0x20000, "a range that wraps past the top, with a range cached: refused");
  t(~0ull - 7, 16, false, 0, 0, "a range that wraps past the top, nothing cached: refused");
  return bad != 0;
}
'''
            (t / "h.cpp").write_text(harness)
            r = subprocess.run([cxx, "-std=c++17", "-O1", "-Wall", "-o", str(t / "h"), str(t / "h.cpp")], capture_output=True, text=True)
            check(r.returncode == 0, "the patched function compiles on the host", r.stderr[-1500:])
            if r.returncode == 0:
                r = subprocess.run([str(t / "h")], capture_output=True, text=True)
                print(r.stdout, end="")
                check(r.returncode == 0, "it refuses a wrapped range and keeps the other answers")
check("python3 tests/host/check-silverspot-fex-range-wrap.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "the IPA build runs it")
check("6f29dfcbb" in (R / "docs/silverspot/fex-upstream.md").read_text().split("## Not done")[0], "fex-upstream.md lists it as done")
print("all good" if ok else "FAILED")
sys.exit(0 if ok else 1)
