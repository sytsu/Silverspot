// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): NGX's Direct3D 12 entry points for DLSS Super Resolution on MetalFX (brief G1).
//
// Built into _nvngx.dll with DXMT's own nvngx.cpp (the Direct3D 11 half, unchanged but for tools/patch-dxmt-nvngx.py) by
// tools/build-dxmt-nvngx.sh. A game's NGX library loads _nvngx.dll from the folder DXMT's dxgi.dll registers under
// HKLM\SOFTWARE\NVIDIA Corporation\Global\NGXCore (FullPath, only with DXMT_ENABLE_NVEXT=1, which SilverspotDLSS.swift sets for a game
// with dlss-metalfx = 1). Here the Direct3D 12 calls go to madeira-d3d12's MadeiraD3D12TemporalScale (silverspot_ngx_export.inc), found
// by name in d3d12.dll: with another Direct3D 12 (vkd3d-proton) it is not there and DLSS reads as unavailable. Capability and
// parameter calls are DXMT's Direct3D 11 ones (the same parameter object). Log tag: [dlss].

#include "com/com_pointer.hpp"
#include "nvngx.hpp"
#include "nvngx_feature.hpp"
#include "nvngx_parameter.hpp"
#include "log/log.hpp"
#include <d3d12.h>
#include <cstring>

namespace dxmt {

struct SsTemporalScaleDesc {     // struct ss_tscale_desc in silverspot_ngx_export.inc
  UINT size;
  ID3D12Resource *color, *output, *depth, *motion, *exposure;
  UINT width, height;
  float jitter_x, jitter_y, mv_scale_x, mv_scale_y, pre_exposure;
  UINT reset, depth_reversed, auto_exposure;
};
typedef HRESULT (*SsTemporalScale)(ID3D12GraphicsCommandList *, const SsTemporalScaleDesc *);

static SsTemporalScale ss_temporal_scale() {
  static SsTemporalScale fn = nullptr;
  static bool looked = false;
  if (!looked) {
    looked = true;
    if (HMODULE d3d12 = GetModuleHandleW(L"d3d12.dll"))
      fn = (SsTemporalScale)(void *)GetProcAddress(d3d12, "MadeiraD3D12TemporalScale");
    Logger::info(str::format("[dlss] Direct3D 12: ", fn ? "madeira-d3d12's MetalFX temporal scaler" : "this d3d12.dll has no MadeiraD3D12TemporalScale; DLSS unavailable"));
  }
  return fn;
}

static void ss_say(const char *what) {
  Logger::info(what);
  OutputDebugStringA(what);
}

} // namespace dxmt

using namespace dxmt;

// DXMT's Direct3D 11 entry points (nvngx.cpp), shared where the API does not name a device.
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D11_GetCapabilityParameters(NVNGXParameter **out_params);
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D11_GetParameters(NVNGXParameter **out_params);
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D11_AllocateParameters(NVNGXParameter **out_params);
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D11_DestroyParameters(NVNGXParameter *params);
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D11_GetFeatureRequirements(IDXGIAdapter *adapter, const NVNGX_FeatureDiscoveryInfo *info, NVNGX_FeatureRequirement *req);

static NVNGX_RESULT ss_init() { return ss_temporal_scale() ? NVNGX_RESULT_OK : NVNGX_RESULT_FEATURE_NOT_SUPPORTED; }

NVNGX_API NVNGX_RESULT
NVSDK_NGX_D3D12_Init_Ext(unsigned long long id, const wchar_t *path, ID3D12Device *device, unsigned int sdk_version, const void *feature_info) {
  return ss_init();
}

NVNGX_API NVNGX_RESULT
NVSDK_NGX_D3D12_Init(unsigned long long id, const wchar_t *path, ID3D12Device *device, const void *feature_info, unsigned int sdk_version) {
  return ss_init();
}

NVNGX_API NVNGX_RESULT
NVSDK_NGX_D3D12_Init_ProjectID(const char *project, unsigned int engine_type, const char *engine_version, const wchar_t *path,
                               ID3D12Device *device, unsigned int sdk_version, const void *feature_info) {
  return ss_init();
}

NVNGX_API NVNGX_RESULT
NVSDK_NGX_D3D12_Init_with_ProjectID(const char *project, unsigned int engine_type, const char *engine_version, const wchar_t *path,
                                    ID3D12Device *device, const void *feature_info, unsigned int sdk_version) {
  return ss_init();
}

NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D12_Shutdown() { return NVNGX_RESULT_OK; }
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D12_Shutdown1(ID3D12Device *device) { return NVNGX_RESULT_OK; }

NVNGX_API NVNGX_RESULT
NVSDK_NGX_D3D12_GetScratchBufferSize(unsigned int feature, const NVNGXParameter *params, size_t *out_size) {
  if (!out_size) return NVNGX_RESULT_INVALID_PARAMETER;
  *out_size = 0;
  return NVNGX_RESULT_OK;
}

NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D12_GetCapabilityParameters(NVNGXParameter **out_params) {
  return NVSDK_NGX_D3D11_GetCapabilityParameters(out_params);
}
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D12_GetParameters(NVNGXParameter **out_params) {
  return NVSDK_NGX_D3D11_GetParameters(out_params);
}
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D12_AllocateParameters(NVNGXParameter **out_params) {
  return NVSDK_NGX_D3D11_AllocateParameters(out_params);
}
NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D12_DestroyParameters(NVNGXParameter *params) {
  return NVSDK_NGX_D3D11_DestroyParameters(params);
}
NVNGX_API NVNGX_RESULT
NVSDK_NGX_D3D12_GetFeatureRequirements(IDXGIAdapter *adapter, const NVNGX_FeatureDiscoveryInfo *info, NVNGX_FeatureRequirement *req) {
  return NVSDK_NGX_D3D11_GetFeatureRequirements(adapter, info, req);
}

NVNGX_API NVNGX_RESULT
NVSDK_NGX_D3D12_CreateFeature(ID3D12GraphicsCommandList *list, unsigned int feature, NVNGXParameter *params, unsigned int **out_handle) {
  auto parameters = static_cast<ParametersImpl *>(params);
  if (!list || !params || !out_handle)
    return NVNGX_RESULT_INVALID_PARAMETER;
  if (feature != NVNGX_FEATURE_SUPERSAMPLING) {
    ERR("[dlss] NVSDK_NGX_D3D12_CreateFeature: feature ", feature, " not handled");
    return NVNGX_RESULT_FEATURE_NOT_SUPPORTED;
  }
  auto scale = ss_temporal_scale();
  if (!scale || FAILED(scale(list, nullptr))) {
    ss_say("[dlss] Direct3D 12: no MetalFX temporal scaler here; DLSS not created\n");
    return NVNGX_RESULT_FEATURE_NOT_SUPPORTED;
  }
  auto dlss = std::make_unique<DLSSFeature>();
  dlss->feature = NVNGX_FEATURE_SUPERSAMPLING;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_Width, &dlss->width)) ||
      NVNGX_FAILED(parameters->Get(NVNGX_Parameter_Height, &dlss->height)) ||
      NVNGX_FAILED(parameters->Get(NVNGX_Parameter_OutWidth, &dlss->target_width)) ||
      NVNGX_FAILED(parameters->Get(NVNGX_Parameter_OutHeight, &dlss->target_height)))
    return NVNGX_RESULT_INVALID_PARAMETER;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_PerfQualityValue, &dlss->quality)))
    dlss->quality = 0;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_DLSS_Feature_Create_Flags, &dlss->flag)))
    dlss->flag = 0;
  if (NVNGX_FAILED(parameters->Get("DLSS.Enable.Output.Subrects", &dlss->enable_output_subrects)))
    dlss->enable_output_subrects = 0;
  // MetalFX takes motion vectors at the render size; DXMT's Direct3D 11 path scales display-size ones with a compute pass, which
  // madeira-d3d12 does not have yet.
  if (!(dlss->flag & NVNGX_DLSS_FLAG_MV_LOWRES)) {
    ss_say("[dlss] Direct3D 12: the game's motion vectors are at display size; not supported yet, DLSS not created\n");
    return NVNGX_RESULT_FEATURE_NOT_SUPPORTED;
  }
  Logger::info(str::format("[dlss] Direct3D 12 DLSS: ", dlss->width, "x", dlss->height, " -> ", dlss->target_width, "x",
                           dlss->target_height, ", quality ", dlss->quality, ", flags ", dlss->flag));
  *out_handle = &dlss.release()->handle;
  return NVNGX_RESULT_OK;
}

NVNGX_API NVNGX_RESULT
NVSDK_NGX_D3D12_EvaluateFeature(ID3D12GraphicsCommandList *list, const unsigned int *handle, NVNGXParameter *params, void *callback) {
  auto parameters = static_cast<ParametersImpl *>(params);
  auto scale = ss_temporal_scale();
  if (!list || !handle || !params || !scale)
    return NVNGX_RESULT_INVALID_PARAMETER;
  if (static_cast<const CommonFeature *>((const void *)handle)->feature != NVNGX_FEATURE_SUPERSAMPLING)
    return NVNGX_RESULT_FAIL;
  auto dlss = static_cast<const DLSSFeature *>((const void *)handle);

  SsTemporalScaleDesc d = {};
  d.size = sizeof d;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_Color, &d.color)) ||
      NVNGX_FAILED(parameters->Get(NVNGX_Parameter_Output, &d.output)) ||
      NVNGX_FAILED(parameters->Get(NVNGX_Parameter_Depth, &d.depth)) ||
      NVNGX_FAILED(parameters->Get(NVNGX_Parameter_MotionVectors, &d.motion)))
    return NVNGX_RESULT_INVALID_PARAMETER;
  parameters->Get(NVNGX_Parameter_ExposureTexture, &d.exposure);
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_DLSS_Render_Subrect_Dimensions_Width, &d.width))) d.width = 0;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_DLSS_Render_Subrect_Dimensions_Height, &d.height))) d.height = 0;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_Jitter_Offset_X, &d.jitter_x))) d.jitter_x = 0;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_Jitter_Offset_Y, &d.jitter_y))) d.jitter_y = 0;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_MV_Scale_X, &d.mv_scale_x))) d.mv_scale_x = 1.0f;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_MV_Scale_Y, &d.mv_scale_y))) d.mv_scale_y = 1.0f;
  if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_DLSS_Pre_Exposure, &d.pre_exposure))) d.pre_exposure = 0;
  int reset = 0;
  parameters->Get(NVNGX_Parameter_Reset, &reset);
  d.reset = reset != 0;
  d.depth_reversed = (dlss->flag & NVNGX_DLSS_FLAG_DEPTH_INVERTED) != 0;
  d.auto_exposure = (dlss->flag & NVNGX_DLSS_FLAG_AUTO_EXPOSURE) != 0;

  HRESULT hr = scale(list, &d);
  if (FAILED(hr)) {
    ERR("[dlss] Direct3D 12: MadeiraD3D12TemporalScale failed, hr ", hr);
    return NVNGX_RESULT_FAIL;
  }
  return NVNGX_RESULT_OK;
}

NVNGX_API NVNGX_RESULT NVSDK_NGX_D3D12_ReleaseFeature(unsigned int *handle) {
  if (handle && static_cast<CommonFeature *>((void *)handle)->feature == NVNGX_FEATURE_SUPERSAMPLING)
    delete static_cast<DLSSFeature *>((void *)handle);
  return NVNGX_RESULT_OK;
}
