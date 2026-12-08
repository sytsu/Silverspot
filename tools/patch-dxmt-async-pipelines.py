#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): roadmap S9, asynchronous pipelines for Direct3D 11 (DXMT), opt-in.
"""Opt-in (SILVERSPOT_ASYNC_PIPELINES, which the app sets from a game's `async-pipelines` line): a draw whose new graphics pipeline
Metal is still compiling is skipped instead of waiting for it, for at most a budget (100 ms by default; a number from 2 to 1000 is
the budget in ms). After the budget the encode thread waits, as before. DXMT already compiles pipelines on its thread pool; only the
wait at the encode thread (the ordinary pipeline's `GetPipeline`, "may block") changes: it hands back no pipeline. The skipped draws
reuse the failed-pipeline guard (tools/patch-dxmt-d11-graphics-pso-failed.py, which must run first and whose text is left as it is):
`enc.ordinary_pso_failed` drops every ordinary draw until the next pipeline is set, and a new render encoder sets it again. Its
[graphics-pso-skip] line then counts these skips too. Logs [async-pipelines]. Refuses loudly when an anchor is missing."""

from pathlib import Path
import sys

HEADER = Path("dxmt/src/d3d11/d3d11_pipeline.hpp")
IMPL = Path("dxmt/src/d3d11/d3d11_pipeline.cpp")
SOURCE = Path("dxmt/src/d3d11/d3d11_context_impl.cpp")
MARK = "silverspot_async_pipelines_ms"

INCLUDE_ANCHOR = "namespace dxmt {\n"
INCLUDES = "#include <cstdlib>\n#include <chrono>\n\n"
BUDGET = """
// Silverspot (2026-12-08, roadmap S9): the async budget in ms, 0 when off. SILVERSPOT_ASYNC_PIPELINES: unset or 0 off, 1 = 100 ms,
// 2 to 1000 = that many ms. Read once.
inline unsigned silverspot_async_pipelines_ms() {
  static const unsigned ms = [] {
    const char *v = std::getenv("SILVERSPOT_ASYNC_PIPELINES");
    long n = v ? std::strtol(v, nullptr, 10) : 0;
    return n <= 0 ? 0u : n == 1 ? 100u : n > 1000 ? 1000u : (unsigned)n;
  }();
  return ms;
}
"""
IFACE_ANCHOR = """class MTLCompiledGraphicsPipeline : public ThreadpoolWork {
"""

GET_ANCHOR = """  void GetPipeline(MTL_COMPILED_GRAPHICS_PIPELINE *pPipeline) final {
    dxmt::atomic_wait(ready_, false, std::memory_order_acquire);
    *pPipeline = {state_};
  }
"""
GET = """  void GetPipeline(MTL_COMPILED_GRAPHICS_PIPELINE *pPipeline) final {
    // Silverspot (2026-12-08, roadmap S9): with async pipelines on, a pipeline still compiling and younger than the budget hands
    // back no pipeline at once, and the failed-pipeline guard drops its draws until the next pipeline is set.
    if (unsigned budget = silverspot_async_pipelines_ms()) {
      if (!ready_.load(std::memory_order_acquire) &&
          std::chrono::steady_clock::now() - silverspot_created_ < std::chrono::milliseconds(budget)) {
        *pPipeline = {};
        static std::atomic<uint32_t> skipped{0};
        uint32_t n = skipped.fetch_add(1, std::memory_order_relaxed) + 1;
        if (n == 1 || (n & 0xff) == 0)
          ERR("[async-pipelines] draws skipped while a pipeline compiles (#", n, ", budget ", budget, " ms)");
        return;
      }
    }
    dxmt::atomic_wait(ready_, false, std::memory_order_acquire);
    *pPipeline = {state_};
  }
"""
MEMBER_ANCHOR = """  WMT::Reference<WMT::RenderPipelineState> state_;
  bool RasterizationEnabled;
  UINT SampleCount;
};
"""
MEMBER = """  WMT::Reference<WMT::RenderPipelineState> state_;
  bool RasterizationEnabled;
  UINT SampleCount;
  std::chrono::steady_clock::time_point silverspot_created_ = std::chrono::steady_clock::now();   // Silverspot, roadmap S9
};
"""

# The failed-pipeline guard (tools/patch-dxmt-d11-graphics-pso-failed.py) must be in the context: it is what drops the draws of a
# pipeline handed back empty. Without it the old code would draw with the previous pipeline. This patch does not touch that file.
GUARD = "      enc.ordinary_pso_failed = !GraphicsPipeline.PipelineState;\n"


def once(text, anchor, new, what):
    if text.count(anchor) != 1:
        raise ValueError(f"{what}: expected one anchor, found {text.count(anchor)}")
    return text.replace(anchor, new, 1)


def main():
    header, impl, source = HEADER.read_text(), IMPL.read_text(), SOURCE.read_text()
    done = [MARK in header, "silverspot_created_" in impl]
    if all(done):
        print("DXMT async pipelines already applied")
        return 0
    if any(done):
        print("::error::DXMT async pipelines only partially applied")
        return 1
    if GUARD not in source:
        print("::error::DXMT async pipelines: the failed-pipeline guard is missing (run tools/patch-dxmt-d11-graphics-pso-failed.py first)")
        return 1
    try:
        header = once(header, INCLUDE_ANCHOR, INCLUDES + INCLUDE_ANCHOR, str(HEADER) + " includes")
        header = once(header, IFACE_ANCHOR, BUDGET.lstrip("\n") + "\n" + IFACE_ANCHOR, str(HEADER) + " budget")
        impl = once(impl, GET_ANCHOR, GET, str(IMPL) + " GetPipeline")
        impl = once(impl, MEMBER_ANCHOR, MEMBER, str(IMPL) + " members")
    except ValueError as error:
        print(f"::error::DXMT async pipelines: {error}")
        return 1
    HEADER.write_text(header)
    IMPL.write_text(impl)
    print("DXMT async pipelines applied (opt-in: SILVERSPOT_ASYNC_PIPELINES)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
