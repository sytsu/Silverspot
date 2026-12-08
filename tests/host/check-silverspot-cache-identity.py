#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): the translation cache keyed by the FEX sources, not the compile time (tools/silverspot-fex-source-id.py,
# SILVERSPOT_FEX_IRCACHE_SOURCE). Both FEX builds write the id after their last patch and remove it after; the id is the same for
# the same tree, compiler and script, and changes with a tracked edit, a submodule edit, an added file, the compiler or the script,
# but not with build directories or the header itself; a tree it cannot read gets no header and does not fail the build; the cache
# takes it only with the switch at exactly 1 and keeps the compile time otherwise; experimental-speed sets it, an env line wins.
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
TOOL = R / "tools/silverspot-fex-source-id.py"
HDR = "FEXCore/Source/Interface/Core/SilverspotSourceId.h"
ok = True


def check(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what)
    ok = ok and cond


# Wiring.
x64 = (R / "tools/build-xtajit64.sh").read_text()
b = x64[x64.index("build() {"):x64.index("\n}\n", x64.index("build() {"))]
check("silverspot-fex-source-id.py" in b and b.index("silverspot-fex-source-id.py") < b.index("cmake --build"),
      "xtajit64: build() writes the id before compiling")
check('if [ -f "$R/FEX/FEXCore/Source/Interface/Core/SilverspotIRCache.cpp" ]' in b, "xtajit64: only in the patched build (the cache is in)")
check('patch-fex-ios-ec-exit-pool.py" "$R/FEX"\nbuild\n' in x64, "xtajit64: the patched build still follows the last patch")
check(f'rm -f "$R/FEX/{HDR}"' in x64[x64.rindex("\nbuild\n"):], "xtajit64: the header goes after the build")
wow = (R / "tools/build-xtajit-wow64.sh").read_text()
i = wow.index("silverspot-fex-source-id.py")
check(wow.rindex("patch-fex-ios-upstream-") < i < wow.index('cmake --build "$B" --target wow64fex'), "wow64: after every patch, before compiling")
check(f'rm -f "$R/FEX/{HDR}"' in wow[wow.index('cmake --build "$B" --target wow64fex'):], "wow64: the header goes after the build")
for s, name in ((x64, "xtajit64"), (wow, "wow64")):
    check('"$MINGW/clang"' in s and f"tools/{'build-xtajit64.sh' if name == 'xtajit64' else 'build-xtajit-wow64.sh'}\"" in s,
          f"{name}: hashes its compiler and its own script")

# The cache side.
cpp = (R / "build/fex-ircache/SilverspotIRCache.cpp").read_text()
check('#if __has_include("Interface/Core/SilverspotSourceId.h")' in cpp, "the cache includes the id when it is there")
check('getenv("SILVERSPOT_FEX_IRCACHE_SOURCE")' in cpp and "BySource[0] == '1' && !BySource[1]" in cpp, "only with the switch at exactly 1")
check('"silverspot-ircache-v1 " __DATE__ " " __TIME__' in cpp and "#else\n  Mix(&S, Build, sizeof(Build));\n#endif" in cpp,
      "the compile time otherwise, and without an id")
check("Mix(&S, &Self, sizeof(Self))" in cpp, "the module's address is still mixed in")
check('"by source: kept across app updates" : "by build"' in cpp, "the log says which")

# The id itself, on a scratch tree with a submodule.
tmp = pathlib.Path(tempfile.mkdtemp())
env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", GIT_ALLOW_PROTOCOL="file")


def sh(*a, cwd):
    subprocess.run(a, cwd=cwd, env=env, check=True, capture_output=True)


sub = tmp / "subsrc"
sub.mkdir()
sh("git", "init", "-q", ".", cwd=sub)
(sub / "s.c").write_text("int s;\n")
sh("git", "add", ".", cwd=sub)
sh("git", "commit", "-qm", "s", cwd=sub)
fex = tmp / "FEX"
fex.mkdir()
sh("git", "init", "-q", ".", cwd=fex)
(fex / "a.cpp").write_text("int a;\n")
sh("git", "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "External/sub", cwd=fex)
sh("git", "add", ".", cwd=fex)
sh("git", "commit", "-qm", "a", cwd=fex)
(fex / os.path.dirname(HDR)).mkdir(parents=True)
script = tmp / "build.sh"
script.write_text("cmake -DX=1\n")
cc = tmp / "cc"
cc.write_text("#!/bin/sh\necho 'clang version 20.1.0'\n")
cc.chmod(0o755)
hdr = fex / HDR


def run(compiler=cc):
    p = subprocess.run([sys.executable, str(TOOL), str(fex), str(hdr), str(compiler), str(script)], env=env, capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), hdr.read_text() if hdr.exists() else None


rc, base, text = run()
check(rc == 0 and len(base) == 64 and text and f'#define SILVERSPOT_FEX_SOURCE_ID "{base}"' in text, "writes the header with the id")
check(run()[1] == base, "the same tree, the same id (the header it wrote is not part of it)")
(fex / "build-arm64ec").mkdir()
(fex / "build-arm64ec" / "x.o").write_text("obj")
(fex / "build-wow64.cfg.log").write_text("log")
check(run()[1] == base, "build directories and logs are not part of it")
(fex / "a.cpp").write_text("int a = 1;\n")
edited = run()[1]
check(edited != base, "a patched tracked file changes it")
(fex / "a.cpp").write_text("int a;\n")
check(run()[1] == base, "and back")
(fex / "FEXCore/Source/Interface/Core/SilverspotIRCache.cpp").write_text("// cache\n")
added = run()[1]
check(added not in (base, edited), "a file a patch adds changes it")
(fex / "FEXCore/Source/Interface/Core/SilverspotIRCache.cpp").write_text("// cache v2\n")
check(run()[1] not in (base, edited, added), "and so does its content")
(fex / "FEXCore/Source/Interface/Core/SilverspotIRCache.cpp").unlink()
(fex / "External/sub/s.c").write_text("int s = 2;\n")
check(run()[1] != base, "a patched submodule file changes it")
(fex / "External/sub/s.c").write_text("int s;\n")
(fex / "External/sub/new.c").write_text("int n;\n")
check(run()[1] != base, "a file added in a submodule changes it")
(fex / "External/sub/new.c").unlink()
check(run()[1] == base, "and back")
script.write_text("cmake -DX=2\n")
check(run()[1] != base, "the build script's flags change it")
script.write_text("cmake -DX=1\n")
cc2 = tmp / "cc2"
cc2.write_text("#!/bin/sh\necho 'clang version 21.0.0'\n")
cc2.chmod(0o755)
check(run(cc2)[1] != base, "another compiler changes it")
check(run()[1] == base, "and back")
(fex / "a.cpp").write_text("int a;\n")
sh("git", "commit", "-qam", "same", "--allow-empty", cwd=fex)
check(run()[1] != base, "another commit changes it")

# A tree it cannot read: no header, no failure.
hdr.write_text("stale\n")
bad = tmp / "notgit"
bad.mkdir()
p = subprocess.run([sys.executable, str(TOOL), str(bad), str(hdr), str(cc)], env=env, capture_output=True, text=True)
check(p.returncode == 0 and not hdr.exists() and "no FEX source id" in p.stderr, "outside a git tree: no header (a stale one goes), the build goes on")

# The header compiles where the cache uses it.
gxx = shutil.which("g++") or shutil.which("clang++")
if gxx:
    rc, sid, _ = run()
    src = tmp / "t.cpp"
    src.write_text(f'#include "{hdr}"\n#include <cstring>\nstatic const char Source[] = "silverspot-ircache-v1 src " SILVERSPOT_FEX_SOURCE_ID;\n'
                   f'int main() {{ return std::strlen(Source) == {len("silverspot-ircache-v1 src ") + 64} ? 0 : 1; }}\n')
    exe = tmp / "t"
    c = subprocess.run([gxx, "-std=c++17", str(src), "-o", str(exe)], capture_output=True, text=True)
    check(c.returncode == 0 and subprocess.run([str(exe)]).returncode == 0, "the header is a valid C++ string define")
else:
    print("skip no C++ compiler")
shutil.rmtree(tmp)

# Catalog, app, docs, changelog.
cat = (R / "build/tools/gen-config-catalog.py").read_text()
gen = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check('"env.SILVERSPOT_FEX_IRCACHE_SOURCE"' in cat and 'key: "env.SILVERSPOT_FEX_IRCACHE_SOURCE"' in gen, "a catalog switch, generated")
d = (R / "app/Madeira/SilverspotDefaults.swift").read_text()
a = d[d.index("static func apply()"):]
check('setenv("SILVERSPOT_FEX_IRCACHE_SOURCE", "1", 1)' in a and 'getenv("SILVERSPOT_FEX_IRCACHE_SOURCE") == nil' in a
      and 'MadeiraConfig.get("experimental-speed") == "1"' in a and 'unsetenv("SILVERSPOT_FEX_IRCACHE_SOURCE")' in a,
      "experimental-speed sets it when no env line did, and takes back its own")
check("    private static var irSourceByUs = false\n" in d, "the flag it keeps is declared")
doc = R / "docs/silverspot/cache-identity.md"
check(doc.exists() and "Not tried on a device" in doc.read_text() and "SILVERSPOT_FEX_IRCACHE_SOURCE" in doc.read_text(), "docs with limits")
check("silverspot-fex-source-id.py" in (R / "CHANGES-Silverspot.md").read_text(), "a CHANGES entry")
check("python3 tests/host/check-silverspot-cache-identity.py\n" in (R / ".github/workflows/build-ipa.yml").read_text(), "run by the IPA build")

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
