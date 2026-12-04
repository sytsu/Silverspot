#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): DXMT's nvngx.cpp, patched in a copy at build time for _nvngx.dll (brief G1; tools/build-dxmt-nvngx.sh).
#
# - The DLSS quality modes' render scale is clamped to this device's MetalFX temporal limit: SilverspotDLSS.swift exports
#   SILVERSPOT_DLSS_MAX_SCALE (MTLFXTemporalScalerDescriptor.supportedInputContentMaxScale), so Ultra Performance (3x) asks for a render
#   size the scaler accepts instead of one it cannot be made for.
# - A "[dlss]" line in the session log once a game asks for optimal settings (which quality, which sizes).
# - NVSDK_NGX_D3D11_GetScratchBufferSize answers 0 bytes instead of aborting (DXMT's IMPLEMENT_ME): the scaler needs no scratch.
# The submodule stays untouched. Exits 1 when an anchor is missing, so a DXMT update that moves them stops the build step.
import sys

path = sys.argv[1]
s = open(path, encoding="utf-8").read()

def rep(old, new):
    global s
    if s.count(old) != 1:
        sys.exit(f"patch-dxmt-nvngx: anchor not found once: {old[:60]!r}")
    s = s.replace(old, new)

rep("""  out_width = std::ceil(width * scale);""",
    """  { // Silverspot: this device's MetalFX temporal limit (SILVERSPOT_DLSS_MAX_SCALE, SilverspotDLSS.swift)
    char b[32] = {0};
    float max_scale = GetEnvironmentVariableA("SILVERSPOT_DLSS_MAX_SCALE", b, sizeof b) ? (float)atof(b) : 0.0f;
    if (!(max_scale >= 1.0f && max_scale <= 3.0f)) max_scale = 2.0f;
    if (scale < 1.0f / max_scale) scale = 1.0f / max_scale;
  }
  out_width = std::ceil(width * scale);""")
rep("""  params->Set("DLSSMode", 1);""",
    """  params->Set("DLSSMode", 1);
  { // Silverspot: one line per quality asked for
    static unsigned said;
    if (said++ < 6) {
      char line[160];
      snprintf(line, sizeof line, "[dlss] optimal settings: quality %d, %ux%u -> render %ux%u (scale %.3f)\\n",
               (int)perf_quality_value, width, height, out_width, out_height, scale);
      OutputDebugStringA(line);
      Logger::info(line);
    }
  }""")
rep("""NVSDK_NGX_D3D11_GetScratchBufferSize(unsigned int feature, const NVNGXParameter *params, size_t *out_size) {
  IMPLEMENT_ME
  return NVNGX_RESULT_FAIL;""",
    """NVSDK_NGX_D3D11_GetScratchBufferSize(unsigned int feature, const NVNGXParameter *params, size_t *out_size) {
  if (!out_size) return NVNGX_RESULT_INVALID_PARAMETER;   // Silverspot: no scratch needed
  *out_size = 0;
  return NVNGX_RESULT_OK;""")
if "#include <cstdio>" not in s:
    s = s.replace("#include <cmath>", "#include <cmath>\n#include <cstdio>\n#include <cstdlib>", 1)
open(path, "w", encoding="utf-8").write(s)
print("patch-dxmt-nvngx: render scale clamp, [dlss] settings line, scratch size")
