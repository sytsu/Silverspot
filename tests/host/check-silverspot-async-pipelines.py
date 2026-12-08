#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): checks asynchronous pipelines (roadmap S9; tools/patch-dxmt-async-pipelines.py,
# app/Madeira/SilverspotAsyncPipelines.swift, madeira_d3d12.c mad_pso_async_on).
"""1. The wiring: the patch runs after the failed-pipeline guard in the IPA build and in d3d11-src.dll's list (with its marker), the
start hook, Direct3D 12's switch, the catalog key, the stutter advice's mention, the Xcode project, the workflow, the doc.
2. Both DXMT patches on a copy of the sources (when the submodule is checked out): applied, applied again (no change), refused when
only part of it is there or when the failed-pipeline guard is missing.
3. The patched budget and the patched GetPipeline compiled with a C++ compiler against stand-ins, one process per case: the
environment values, off (waits), a ready pipeline, a compiling one handed back empty inside the budget, and one waited for after it."""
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
    p = R / rel
    return p.read_text(errors="replace") if p.exists() else ""


patch = read("tools/patch-dxmt-async-pipelines.py")
check(patch.startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-08)"), "the patch and its header")
wf = read(".github/workflows/build-ipa.yml")
a, b = wf.find("run: python3 tools/patch-dxmt-d11-graphics-pso-failed.py"), wf.find("run: python3 tools/patch-dxmt-async-pipelines.py")
check(0 <= a < b, "the IPA build applies it after the failed-pipeline guard")
check("          python3 tests/host/check-silverspot-async-pipelines.py\n" in wf, "build-ipa.yml runs this check")
sh = read("tools/build-d3d11-dll.sh")
a, b = sh.find('"patch-dxmt-d11-graphics-pso-failed.py" "[graphics-pso-skip] "'), sh.find('"patch-dxmt-async-pipelines.py" "[async-pipelines] draws skipped"')
check(0 <= a < b, "d3d11-src.dll applies it after the guard and looks for its marker")
check('ERR("[async-pipelines] draws skipped while a pipeline compiles (#"' in patch, "the marker is a literal the DLL carries")
fast = read("app/Madeira/SilverspotFastLoad.swift")
check("SilverspotAsyncPipelines.applyAtStart()" in fast, "the start sets the session's switch")
d12 = read("madeira-d3d12/src/pe/madeira_d3d12.c")
check('mad_pso_lazy_on() && (mad_cfg_int_pe("pso-async", 0) > 0 || mad_cfg_int_pe("async-pipelines", 0) > 0)' in d12,
      "Direct3D 12: async-pipelines turns on pso-async")
cat = read("app/Madeira/ConfigCatalog.generated.swift")
check('ConfigOption(key: "async-pipelines"' in cat and '"async-pipelines": {' in read("build/tools/gen-config-catalog.py"),
      "async-pipelines is in the settings catalog")
check("async-pipelines = 1 in the game's settings" in read("app/Madeira/SilverspotAdvice.swift"),
      "the stutter advice mentions it (only the player turns it on)")
swift = read("app/Madeira/SilverspotAsyncPipelines.swift")
check('static let envName = "SILVERSPOT_ASYNC_PIPELINES"' in swift and "std::getenv(\"SILVERSPOT_ASYNC_PIPELINES\")" in patch,
      "the app and DXMT name the same variable")
check(read("app/Madeira.xcodeproj/project.pbxproj").count("SilverspotAsyncPipelines.swift") == 6, "the Xcode project builds the file")
doc = read("docs/silverspot/async-pipelines.md")
check("Honest limits" in doc and "100 ms" in doc, "the doc, with its limits")
check("roadmap S9" in read("CHANGES-Silverspot.md"), "the changelog entry")

# ---- 2. the patches on a copy
src = R / "dxmt/src/d3d11"
if not (src / "d3d11_pipeline.cpp").exists():
    print("SKIP the copy: the dxmt submodule is not checked out")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        (t / "dxmt/src").mkdir(parents=True)
        shutil.copytree(src, t / "dxmt/src/d3d11")
        shutil.copytree(R / "dxmt/src/dxmt", t / "dxmt/src/dxmt")

        def run(script):
            return subprocess.run([sys.executable, str(R / "tools" / script)], cwd=t, capture_output=True, text=True)

        r = run("patch-dxmt-async-pipelines.py")
        check(r.returncode == 1 and "patch-dxmt-d11-graphics-pso-failed.py first" in r.stdout,
              "refused before the failed-pipeline guard, nothing written", r.stdout)
        check(run("patch-dxmt-d11-graphics-pso-failed.py").returncode == 0, "the guard applies to the copy")
        guarded = (t / "dxmt/src/d3d11/d3d11_context_impl.cpp").read_text()
        before = (t / "dxmt/src/d3d11/d3d11_pipeline.hpp").read_text()
        r = run("patch-dxmt-async-pipelines.py")
        check(r.returncode == 0 and "applied" in r.stdout, "the patch applies", r.stdout)
        hpp = (t / "dxmt/src/d3d11/d3d11_pipeline.hpp").read_text()
        cpp = (t / "dxmt/src/d3d11/d3d11_pipeline.cpp").read_text()
        ctx = (t / "dxmt/src/d3d11/d3d11_context_impl.cpp").read_text()
        r = run("patch-dxmt-async-pipelines.py")
        check(r.returncode == 0 and "already" in r.stdout and (t / "dxmt/src/d3d11/d3d11_pipeline.hpp").read_text() == hpp,
              "applied again: no change")
        check(ctx == guarded and run("patch-dxmt-d11-graphics-pso-failed.py").stdout.startswith("DXMT ordinary graphics pipeline failure guard already"),
              "the context is left as the guard made it, so the guard stays idempotent")
        check(cpp.count("silverspot_async_pipelines_ms()") == 1 and "class MTLCompiledGraphicsPipelineImpl" in cpp
              and cpp.find("silverspot_async_pipelines_ms()") < cpp.find("class MTLCompiledComputePipelineImpl"),
              "only the ordinary graphics pipeline changes (tessellation, geometry and compute still wait)")
        (t / "dxmt/src/d3d11/d3d11_pipeline.hpp").write_text(before)
        r = run("patch-dxmt-async-pipelines.py")
        check(r.returncode == 1 and "partially" in r.stdout, "a partial patch is refused", r.stdout)

        # ---- 3. the patched code, compiled against stand-ins
        cxx = shutil.which("clang++") or shutil.which("g++")
        if not cxx:
            print("SKIP the C++ run: no C++ compiler")
        else:
            fn = hpp[hpp.find("inline unsigned silverspot_async_pipelines_ms() {"):]
            fn = fn[:fn.find("\n}\n") + 3]
            body = cpp[cpp.find("  void GetPipeline(MTL_COMPILED_GRAPHICS_PIPELINE *pPipeline) final {"):cpp.find("  ThreadpoolWork *RunThreadpoolWork() {")]
            check("[async-pipelines] draws skipped while a pipeline compiles (#" in body, "the marker is in the patched method")
            harness = r'''
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#define ERR(...) ((void)0)
struct MTL_COMPILED_GRAPHICS_PIPELINE { void *PipelineState; };
namespace dxmt {
template <class T> void atomic_wait(std::atomic<T> &a, T old, std::memory_order mo) { while (a.load(mo) == old) std::this_thread::yield(); }
''' + fn + r'''
struct Base {
  virtual void GetPipeline(MTL_COMPILED_GRAPHICS_PIPELINE *p) = 0;
};
struct Impl : Base {
''' + body + r'''
  std::atomic_bool ready_{false};
  void *state_ = (void *)0x1234;
  std::chrono::steady_clock::time_point silverspot_created_ = std::chrono::steady_clock::now();
};
}
using namespace dxmt;
int main(int argc, char **argv) {
  const char *c = argv[1];
  if (!strcmp(c, "ms")) { printf("%u\n", silverspot_async_pipelines_ms()); return 0; }
  Impl p;
  MTL_COMPILED_GRAPHICS_PIPELINE out{(void *)0x99};
  if (!strcmp(c, "ready")) { p.ready_ = true; p.GetPipeline(&out); return out.PipelineState == (void *)0x1234 ? 0 : 1; }
  if (!strcmp(c, "skip")) { p.GetPipeline(&out); return out.PipelineState == nullptr ? 0 : 1; }
  if (!strcmp(c, "wait")) {
    if (argc > 2) std::this_thread::sleep_for(std::chrono::milliseconds(120));
    std::thread t([&] { std::this_thread::sleep_for(std::chrono::milliseconds(50)); p.ready_ = true; });
    p.GetPipeline(&out);
    t.join();
    return out.PipelineState == (void *)0x1234 ? 0 : 1;
  }
  return 2;
}
'''
            (t / "h.cpp").write_text(harness)
            r = subprocess.run([cxx, "-std=c++17", "-O1", "-pthread", "-o", str(t / "h"), str(t / "h.cpp")], capture_output=True, text=True)
            check(r.returncode == 0, "the patched code compiles against stand-ins", r.stderr[-1500:])
            if r.returncode == 0:
                def case(arg, env, *more):
                    e = {k: v for k, v in os.environ.items() if k != "SILVERSPOT_ASYNC_PIPELINES"}
                    if env is not None:
                        e["SILVERSPOT_ASYNC_PIPELINES"] = env
                    return subprocess.run([str(t / "h"), arg, *more], capture_output=True, text=True, env=e)
                got = {v: case("ms", v).stdout.strip() for v in [None, "0", "1", "250", "5000", "-3", "x"]}
                check(got == {None: "0", "0": "0", "1": "100", "250": "250", "5000": "1000", "-3": "0", "x": "0"},
                      "the budget: unset and 0 off, 1 = 100 ms, a number in ms up to 1000", str(got))
                check(case("wait", None).returncode == 0, "off: the encode thread waits for a compiling pipeline, as before")
                check(case("ready", "1").returncode == 0, "a ready pipeline is handed over at once")
                check(case("skip", "1").returncode == 0, "a pipeline still compiling inside the budget is handed back empty at once")
                check(case("wait", "1", "late").returncode == 0, "after the budget the encode thread waits for it, as before")

print("FAILED" if failures else "all good")
sys.exit(1 if failures else 0)
