#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): upstream DXMT fixes (Feb-Dec 2026, up to v0.81) that the pinned DXMT lacks, at build time.
"""Thirty upstream DXMT fixes (3Shain/dxmt; the code is upstream's, LGPL-2.1-or-later like the files it goes into), taken
verbatim, hunk by hunk, into BCD's pinned DXMT after every other DXMT/airconv/winemetal patch of the workflow.

The pinned fork matches upstream's tree of early March 2026 most closely (231 identical files; db4720e/2da814b). Of upstream's fixes since,
these apply to the patched tree and were taken:
  5c6ca00  winemetal: the WoW64 conversion of the pixel shader's compile arguments copies pixel_formats. A 32-bit game's pixel shaders
           were compiled without their render-target formats (zeros), so outputs to integer or packed formats were converted wrong.
  46b1146  airconv: udiv by zero gives D3D's 0xFFFFFFFF (quotient and remainder) instead of Metal's undefined value.
  92438a3  airconv: a hull shader's control-point pass-through accepts a vertex shader with more outputs than it reads (it was refused).
  aa9df0b  airconv: a geometry shader with point input works whatever the input-assembler topology.
  7d59ed1  d3d11: OMSetRenderTargets unbinds the pixel shader UAVs, as D3D11 does.
  b49afe0  d3d11: RSSetState with a state equal to the default still binds it, so RSGetState returns it instead of NULL.
  778d70f  d3d11: MIP_AUTOGEN is reported only for formats that can be rendered to (not for compressed or depth formats).
  589adb7  d3d11: CreateGeometryShaderWithStreamOutput falls back to a plain geometry shader instead of failing (missing effects).
  05e4a9f  d3d11: ID3D11BlendState::GetDesc reports DestBlend and SrcBlendAlpha in their own fields (they were swapped).
  ab984cf  d3d11: a geometry/tessellation (mesh) pipeline without a pixel shader has no colour attachments (a Metal assertion).
  66277b8  d3d11: a pure virtual call is logged, not a trap, in release builds (Skyrim Anniversary Edition releases a dead texture).
  1df5dd9  d3d11: a fence is held by a smart pointer, so a failed QueryInterface does not leak it.
  7130169  dxmt: a 3D render target's zero-fill uses the mip level's depth.
  cde48cb  dxmt: the depth-stencil read-back kernel reads stencil from .x (it read .y).
  3260451  d3d11: an append/counter UAV's counter starts at zero (it started with whatever the allocation held). Adapted: the
           fork names the allocation, so the anchor carries its label.
  46911d7  d3d11: Draw, DrawIndexed, DrawInstanced and DrawIndexedInstanced with a zero vertex, index or instance count return
           before any work (Draw and DrawInstanced encoded an empty draw). Its dxmt_command.metal half is BCD's
           patch-dxmt-gsts-marshal.py already.
Added the same day, from October to December 2026 (up to the v0.81 tag):
  9839e55  airconv: a call's return point is copied before the branch is redirected (a shader with a subroutine call returned to
           a dangling target).
  ae91269  airconv: a geometry shader counts as pass-through only when its signature passes through too; an unknown instruction is
           a no-op; the sample-position interpolant takes float offsets.
  0b63990  d3d11: Signal() and Wait() on the immediate context take the device lock.
  acda4f9  d3d11: the device mutex has no try_lock() that always succeeded.
  e94c312  d3d11: a ResizeTarget() that re-enters itself (through the window procedure) no longer deadlocks on the swap chain lock.
  186a232  d3d11: Map() with a NULL pMappedResource is accepted where D3D11 accepts it, and a NULL resource is refused.
  68af85e  d3d11: CreateBlendState and CreateRasterizerState with a NULL output pointer (a validation call) do not crash.
  5e85544  d3d11: QueryInterface for a Direct3D 10 device on a device not created for it answers E_NOINTERFACE.
  bf14438  d3d11: CreateDeferredContext on a single-threaded device fails as D3D11 does, and the output is written only on success.
  fae6cb8  d3d11: D3D11CreateDeviceAndSwapChain refuses an unknown driver type, and a software one without a module.
  ce79ad0  d3d11: DLSS's dilated motion vectors keep their format and full view (the MetalFX upscale took them as RG32Float).
  50102f9  nvngx: a resource passed as void * is read as a Direct3D resource.
  542ca17  nvngx: the default pre-exposure is 1.0 instead of 0.
  59eb4c1  nvngx: the NGX error codes are 0xBAD00000 and up (they had one zero too few).
Added 2026-12-09, ported against the patched tree (each upstream commit's code verbatim; the anchors carry more context):
  ce001df  airconv: a hull shader that indexes the input patch with its output control point ID (OUTPUT_CONTROL_POINT_ID as a
           relative index) compiles. readOperandRelativeIndex() did not know that register type and returned an uninitialised index,
           and the shader compiler crashed (upstream: S.T.A.L.K.E.R.: Call of Pripyat's R4 renderer, hair and gas-mask materials).
  ffd907f+d1c926c  airconv: firstbit_shi of a negative integer counts from the most significant bit (it counted trailing zeros),
           for vectors too. Taken as upstream's code after the second commit; ffd907f's licence header for the file is not.
Not taken: cc59982 (staging texture pitch: it
copies nothing for 1D textures upstream too, and needs a helper the fork lacks), the warning and Xcode 27 fixes, and every fix that
does not apply to the patched tree (the D3D12 ones and those BCD's scripts rework).

What it reaches: like every DXMT patch here, what CI compiles from DXMT's source: the native library (winemetal, airconv: every
game) and the i386 farm's d3d10/d3d11 (32-bit games); _nvngx.dll (tools/build-dxmt-nvngx.sh) is built from this tree too. The 64-bit
d3d11.dll is a committed binary and keeps its own copy. airconv's changes reach shaders compiled after the update; shaders already
in a game's shader cache keep their old code until the cache is cleared (the cache version is not raised, so nobody loses a warm
cache).

tools/build-d3d11-dll.sh also runs it with --only src/d3d11,src/dxmt on its copy for d3d11-src.dll, the opt-in 64-bit d3d11
(env.MADEIRA_D3D11_SRC / MADEIRA_DXMT_FRESH), so a 64-bit game that asks for that DLL gets the d3d11 and dxmt fixes too.

Each hunk is applied when its upstream "before" text is found exactly once, is skipped when its "after" text is already there, and
otherwise stops the script by commit and file. Run from the repository root (like the other DXMT patch scripts)."""
import pathlib
import sys

ROOT = pathlib.Path("dxmt")

HUNKS = [
    ('5c6ca00', 'src/winemetal/unix/winemetal_unix.c',
     '  bool dual_source_blending;\n  bool disable_depth_output;\n  uint32_t unorm_output_reg_mask;\n};\n\nstruct SM50_SHADER_GS_PASS_THROUGH_DATA32 {\n',
     '  bool dual_source_blending;\n  bool disable_depth_output;\n  uint32_t unorm_output_reg_mask;\n  /** MTLPixelFormat */\n  uint32_t pixel_formats[8];\n};\n\nstruct SM50_SHADER_GS_PASS_THROUGH_DATA32 {\n'),
    ('5c6ca00', 'src/winemetal/unix/winemetal_unix.c',
     '      data->disable_depth_output = src->disable_depth_output;\n      data->sample_mask = src->sample_mask;\n      data->dual_source_blending = src->dual_source_blending;\n      break;\n    }\n    case SM50_SHADER_IA_INPUT_LAYOUT: {\n',
     '      data->disable_depth_output = src->disable_depth_output;\n      data->sample_mask = src->sample_mask;\n      data->dual_source_blending = src->dual_source_blending;\n      memcpy(data->pixel_formats, src->pixel_formats, sizeof(data->pixel_formats));\n      break;\n    }\n    case SM50_SHADER_IA_INPUT_LAYOUT: {\n'),
    ('46b1146', 'src/airconv/nt/dxbc_converter_base.cpp',
     '  }\n  case IntegerBinaryOpWithTwoDst::UDiv:\n    if (!IsNull(bin.dst_hi))\n      StoreOperand(bin.dst_hi, ir.CreateUDiv(Src0Hi, Src1Hi));\n    if (!IsNull(bin.dst_low))\n      StoreOperand(bin.dst_low, ir.CreateURem(Src0Lo, Src1Lo));\n    break;\n  case IntegerBinaryOpWithTwoDst::UAddCarry: {\n    if (!IsNull(bin.dst_hi))\n',
     '  }\n  case IntegerBinaryOpWithTwoDst::UDiv:\n    if (!IsNull(bin.dst_hi))\n      StoreOperand(\n          bin.dst_hi,\n          ir.CreateSelect(\n              ir.CreateIsNull(Src1Hi), ConstantInt::getAllOnesValue(Src1Hi->getType()), ir.CreateUDiv(Src0Hi, Src1Hi)\n          )\n      );\n    if (!IsNull(bin.dst_low))\n      StoreOperand(\n          bin.dst_low,\n          ir.CreateSelect(\n              ir.CreateIsNull(Src1Lo), ConstantInt::getAllOnesValue(Src1Lo->getType()), ir.CreateURem(Src0Lo, Src1Lo)\n          )\n      );\n    break;\n  case IntegerBinaryOpWithTwoDst::UAddCarry: {\n    if (!IsNull(bin.dst_hi))\n'),
    ('92438a3', 'src/airconv/dxbc_converter_basicblock.cpp',
     '              );\n              builder.SetInsertPoint(active);\n\n              builder.CreateStore(\n                builder.CreateLoad(\n                  ctx.resource.hull_cp_passthrough_type,\n                  ctx.resource.hull_cp_passthrough_src\n              ), ctx.resource.hull_cp_passthrough_dst);\n\n              builder.CreateBr(sync);\n              builder.SetInsertPoint(sync);\n',
     '              );\n              builder.SetInsertPoint(active);\n\n              auto src = ctx.resource.hull_cp_passthrough_src;\n              if (src->getType()->getNonOpaquePointerElementType() != ctx.resource.hull_cp_passthrough_type) {\n                src = builder.CreateBitCast(\n                    src, ctx.resource.hull_cp_passthrough_type->getPointerTo(src->getType()->getPointerAddressSpace())\n                );\n              }\n              assert(src->getType()->getNonOpaquePointerElementType() == ctx.resource.hull_cp_passthrough_type);\n              builder.CreateStore(\n                  builder.CreateLoad(ctx.resource.hull_cp_passthrough_type, src), ctx.resource.hull_cp_passthrough_dst\n              );\n\n              builder.CreateBr(sync);\n              builder.SetInsertPoint(sync);\n'),
    ('92438a3', 'src/airconv/dxbc_converter_ts.cpp',
     '      resource_map.output_element_count = max_hs_output_register;\n    } else {\n      /* since no control point phase */\n      if (vertex_max_output_register != max_hs_output_register) {\n        return llvm::make_error<UnsupportedFeature>(\n            "Hull shader has control point phase pass-through, but vertex shader "\n            "output signature doesn\'t match hull shader input signature."\n',
     '      resource_map.output_element_count = max_hs_output_register;\n    } else {\n      /* since no control point phase */\n      if (vertex_max_output_register < max_hs_output_register) {\n        return llvm::make_error<UnsupportedFeature>(\n            "Hull shader has control point phase pass-through, but vertex shader "\n            "output signature doesn\'t match hull shader input signature."\n'),
    ('aa9df0b', 'src/airconv/dxbc_converter_gs.cpp',
     '    }\n  };\n\n  if (is_strip) {\n    auto leading_vertex_index = primitive_id_in_warp;\n    switch (pShaderInternal->gs_input_primitive) {\n    case microsoft::D3D10_SB_PRIMITIVE_TRIANGLE: {\n',
     '    }\n  };\n\n  if (is_strip && pShaderInternal->gs_input_primitive != D3D10_SB_PRIMITIVE_POINT) {\n    auto leading_vertex_index = primitive_id_in_warp;\n    switch (pShaderInternal->gs_input_primitive) {\n    case microsoft::D3D10_SB_PRIMITIVE_TRIANGLE: {\n'),
    ('aa9df0b', 'src/airconv/dxbc_converter_gs.cpp',
     '    pvalue primitive_valid_result = builder.getInt1(1);\n    uint32_t primitive_vertices_mask = 0;\n    // TODO: check primitive is valid\n    if (is_strip) {\n      switch (pGeometryStage->gs_input_primitive) {\n      case microsoft::D3D10_SB_PRIMITIVE_TRIANGLE: {\n        primitive_vertices_mask = 0b111 << primitive_id;\n',
     '    pvalue primitive_valid_result = builder.getInt1(1);\n    uint32_t primitive_vertices_mask = 0;\n    // TODO: check primitive is valid\n    if (is_strip && pGeometryStage->gs_input_primitive != D3D10_SB_PRIMITIVE_POINT) {\n      switch (pGeometryStage->gs_input_primitive) {\n      case microsoft::D3D10_SB_PRIMITIVE_TRIANGLE: {\n        primitive_vertices_mask = 0b111 << primitive_id;\n'),
    ('7d59ed1', 'src/d3d11/d3d11_context_impl.cpp',
     '      UINT NumViews, ID3D11RenderTargetView *const *ppRenderTargetViews, ID3D11DepthStencilView *pDepthStencilView\n  ) override {\n    OMSetRenderTargetsAndUnorderedAccessViews(\n        NumViews, ppRenderTargetViews, pDepthStencilView, 0, D3D11_KEEP_UNORDERED_ACCESS_VIEWS, NULL, NULL\n    );\n  }\n\n',
     '      UINT NumViews, ID3D11RenderTargetView *const *ppRenderTargetViews, ID3D11DepthStencilView *pDepthStencilView\n  ) override {\n    OMSetRenderTargetsAndUnorderedAccessViews(\n        NumViews, ppRenderTargetViews, pDepthStencilView, NumViews, 0, NULL, NULL\n    );\n  }\n\n'),
    ('b49afe0', 'src/d3d11/d3d11_context_impl.cpp',
     '\n    if (pRasterizerState) {\n      if (auto expected = com_cast<IMTLD3D11RasterizerState>(pRasterizerState)) {\n        auto current_rs =\n            state_.Rasterizer.RasterizerState ? state_.Rasterizer.RasterizerState : default_rasterizer_state;\n        if (current_rs == expected.ptr()) {\n          return;\n        }\n        if (current_rs->IsScissorEnabled() != expected->IsScissorEnabled()) {\n          dirty_state.set(DirtyState::Scissors);\n        }\n',
     '\n    if (pRasterizerState) {\n      if (auto expected = com_cast<IMTLD3D11RasterizerState>(pRasterizerState)) {\n        if (state_.Rasterizer.RasterizerState == expected.ptr())\n          return;\n        auto current_rs =\n            state_.Rasterizer.RasterizerState ? state_.Rasterizer.RasterizerState : default_rasterizer_state;\n        if (current_rs->IsScissorEnabled() != expected->IsScissorEnabled()) {\n          dirty_state.set(DirtyState::Scissors);\n        }\n'),
    ('778d70f', 'src/d3d11/d3d11_device.cpp',
     '\n      /* UNCHECKED */\n      outFormatSupport |= D3D11_FORMAT_SUPPORT_TEXTURE1D | D3D11_FORMAT_SUPPORT_TEXTURE2D |\n                          D3D11_FORMAT_SUPPORT_TEXTURE3D | D3D11_FORMAT_SUPPORT_TEXTURECUBE | D3D11_FORMAT_SUPPORT_MIP |\n                          D3D11_FORMAT_SUPPORT_MIP_AUTOGEN | // ?\n                          D3D11_FORMAT_SUPPORT_CAST_WITHIN_BIT_LAYOUT;\n\n      if (!(metal_format.Flag & (MTL_DXGI_FORMAT_BC | MTL_DXGI_FORMAT_DEPTH_PLANER | MTL_DXGI_FORMAT_STENCIL_PLANER))) {\n        outFormatSupport |= D3D11_FORMAT_SUPPORT_BUFFER;\n      }\n\n      if (metal_format.Flag & MTL_DXGI_FORMAT_BACKBUFFER) {\n',
     '\n      /* UNCHECKED */\n      outFormatSupport |= D3D11_FORMAT_SUPPORT_TEXTURE1D | D3D11_FORMAT_SUPPORT_TEXTURE2D |\n                          D3D11_FORMAT_SUPPORT_TEXTURE3D | D3D11_FORMAT_SUPPORT_TEXTURECUBE |\n                          D3D11_FORMAT_SUPPORT_MIP |\n                          D3D11_FORMAT_SUPPORT_CAST_WITHIN_BIT_LAYOUT;\n\n      if (!(metal_format.Flag & (MTL_DXGI_FORMAT_BC | MTL_DXGI_FORMAT_DEPTH_PLANER | MTL_DXGI_FORMAT_STENCIL_PLANER))) {\n        outFormatSupport |= D3D11_FORMAT_SUPPORT_BUFFER | D3D11_FORMAT_SUPPORT_MIP_AUTOGEN;\n      }\n\n      if (metal_format.Flag & MTL_DXGI_FORMAT_BACKBUFFER) {\n'),
    ('589adb7', 'src/d3d11/d3d11_device.cpp',
     '      HRESULT hr = pipeline_cache_->AddStreamOutputLayout(\n          pShaderBytecode, NumEntries, pSODeclaration, NumStrides,\n          pBufferStrides, RasterizedStream, &so_layout);\n      if (FAILED(hr))\n        return hr;\n      return so_layout->QueryInterface(IID_PPV_ARGS(ppGeometryShader));\n    }\n    ERR("CreateGeometryShaderWithStreamOutput: not supported, expect problem");\n    return pipeline_cache_->AddGeometryShader(pShaderBytecode, BytecodeLength,\n',
     '      HRESULT hr = pipeline_cache_->AddStreamOutputLayout(\n          pShaderBytecode, NumEntries, pSODeclaration, NumStrides,\n          pBufferStrides, RasterizedStream, &so_layout);\n      if (SUCCEEDED(hr))\n        return so_layout->QueryInterface(IID_PPV_ARGS(ppGeometryShader));\n    }\n    ERR("CreateGeometryShaderWithStreamOutput: not supported, expect problem");\n    return pipeline_cache_->AddGeometryShader(pShaderBytecode, BytecodeLength,\n'),
    ('05e4a9f', 'src/d3d11/d3d11_state_object.cpp',
     '    pDesc->IndependentBlendEnable = desc_.IndependentBlendEnable;\n    pDesc->AlphaToCoverageEnable = desc_.AlphaToCoverageEnable;\n    for (size_t i = 0; i < 8; i++) {\n      auto &renderTarget = desc_.RenderTarget[i];\n      pDesc->RenderTarget[i].RenderTargetWriteMask =\n          renderTarget.RenderTargetWriteMask;\n      pDesc->RenderTarget[i].BlendEnable = renderTarget.BlendEnable;\n      pDesc->RenderTarget[i].BlendOp = renderTarget.BlendOp;\n      pDesc->RenderTarget[i].BlendOpAlpha = renderTarget.BlendOpAlpha;\n      pDesc->RenderTarget[i].SrcBlend = renderTarget.SrcBlend;\n      pDesc->RenderTarget[i].DestBlend = renderTarget.SrcBlendAlpha;\n      pDesc->RenderTarget[i].SrcBlendAlpha = renderTarget.DestBlend;\n      pDesc->RenderTarget[i].DestBlendAlpha = renderTarget.DestBlendAlpha;\n    }\n  }\n\n',
     '    pDesc->IndependentBlendEnable = desc_.IndependentBlendEnable;\n    pDesc->AlphaToCoverageEnable = desc_.AlphaToCoverageEnable;\n    for (size_t i = 0; i < 8; i++) {\n      pDesc->RenderTarget[i].BlendEnable = desc_.RenderTarget[i].BlendEnable;\n      pDesc->RenderTarget[i].SrcBlend = desc_.RenderTarget[i].SrcBlend;\n      pDesc->RenderTarget[i].DestBlend = desc_.RenderTarget[i].DestBlend;\n      pDesc->RenderTarget[i].BlendOp = desc_.RenderTarget[i].BlendOp;\n      pDesc->RenderTarget[i].SrcBlendAlpha = desc_.RenderTarget[i].SrcBlendAlpha;\n      pDesc->RenderTarget[i].DestBlendAlpha = desc_.RenderTarget[i].DestBlendAlpha;\n      pDesc->RenderTarget[i].BlendOpAlpha = desc_.RenderTarget[i].BlendOpAlpha;\n      pDesc->RenderTarget[i].RenderTargetWriteMask = desc_.RenderTarget[i].RenderTargetWriteMask;\n    }\n  }\n\n'),
    ('ab984cf', 'src/d3d11/d3d11_pipeline_gs.cpp',
     '        pBlendState(pDesc->BlendState),\n        RasterizationEnabled(pDesc->RasterizationEnabled),\n        SampleCount(pDesc->SampleCount) {\n    uint32_t unorm_output_reg_mask = 0;\n    for (unsigned i = 0; i < num_rtvs; i++) {\n      rtv_formats[i] = pDesc->ColorAttachmentFormats[i];\n',
     '        pBlendState(pDesc->BlendState),\n        RasterizationEnabled(pDesc->RasterizationEnabled),\n        SampleCount(pDesc->SampleCount) {\n    if (pDesc->RasterizationEnabled && !pDesc->PixelShader)\n      num_rtvs = 0;\n    uint32_t unorm_output_reg_mask = 0;\n    for (unsigned i = 0; i < num_rtvs; i++) {\n      rtv_formats[i] = pDesc->ColorAttachmentFormats[i];\n'),
    ('ab984cf', 'src/d3d11/d3d11_pipeline_ts.cpp',
     '        pBlendState(pDesc->BlendState),\n        RasterizationEnabled(pDesc->RasterizationEnabled),\n        SampleCount(pDesc->SampleCount) {\n    uint32_t unorm_output_reg_mask = 0;\n    for (unsigned i = 0; i < num_rtvs; i++) {\n      rtv_formats[i] = pDesc->ColorAttachmentFormats[i];\n',
     '        pBlendState(pDesc->BlendState),\n        RasterizationEnabled(pDesc->RasterizationEnabled),\n        SampleCount(pDesc->SampleCount) {\n    if (pDesc->RasterizationEnabled && !pDesc->PixelShader)\n      num_rtvs = 0;\n    uint32_t unorm_output_reg_mask = 0;\n    for (unsigned i = 0; i < num_rtvs; i++) {\n      rtv_formats[i] = pDesc->ColorAttachmentFormats[i];\n'),
    ('66277b8', 'src/d3d11/d3d11.cpp',
     '\nextern "C" void __cxa_pure_virtual() {\n  dxmt::Logger::err(dxmt::str::format("Pure virtual function called"));\n  __builtin_trap();\n}',
     '\nextern "C" void __cxa_pure_virtual() {\n  dxmt::Logger::err(dxmt::str::format("Pure virtual function called"));\n#ifndef NDEBUG\n  __builtin_trap();\n#endif\n}'),
    ('1df5dd9', 'src/d3d11/d3d11_fence.cpp',
     '    }\n  }\n  event.signalValue(InitialValue);\n  auto fence = new MTLD3D11FenceImpl(pDevice, std::move(event), local_kmt);\n  return fence->QueryInterface(riid, ppFence);\n}\n\n',
     '    }\n  }\n  event.signalValue(InitialValue);\n  auto fence = Com(new MTLD3D11FenceImpl(pDevice, std::move(event), local_kmt));\n  return fence->QueryInterface(riid, ppFence);\n}\n\n'),
    ('1df5dd9', 'src/d3d11/d3d11_fence.cpp',
     '    return E_INVALIDARG;\n  }\n\n  auto fence = new MTLD3D11FenceImpl(\n      pDevice,\n      pDevice->GetMTLDevice().newSharedEventWithMachPort(mach_port),\n      open.hSyncObject);\n  return fence->QueryInterface(riid, ppFence);\n}\n\n',
     '    return E_INVALIDARG;\n  }\n\n  auto fence = Com(new MTLD3D11FenceImpl(\n      pDevice,\n      pDevice->GetMTLDevice().newSharedEventWithMachPort(mach_port),\n      open.hSyncObject));\n  return fence->QueryInterface(riid, ppFence);\n}\n\n'),
    ('7130169', 'src/dxmt/dxmt_resource_initializer.cpp',
     '    RETAIN(allocation);\n    ALLOC_CLEAR(info);\n\n    info->render_target_array_length = texture->textureType() == WMTTextureType3D ? texture->depth() : 0;\n    info->render_target_width = width_sub;\n    info->render_target_height = height_sub;\n    info->colors[0].texture = allocation->texture();\n',
     '    RETAIN(allocation);\n    ALLOC_CLEAR(info);\n\n    info->render_target_array_length = texture->textureType() == WMTTextureType3D ? (texture->depth() >> level) : 0;\n    info->render_target_width = width_sub;\n    info->render_target_height = height_sub;\n    info->colors[0].texture = allocation->texture();\n'),
    ('cde48cb', 'src/dxmt/dxmt_command.metal',
     '  if (width > pos.x && height > pos.y) {\n    auto dst = reinterpret_cast<device packed_d32s8x24 *>(buffer + buffer_offset);\n    dst->depth = tex_depth.read(pos).x;\n    dst->stencil = tex_stencil.read(pos).y;\n  }\n}\n\n',
     '  if (width > pos.x && height > pos.y) {\n    auto dst = reinterpret_cast<device packed_d32s8x24 *>(buffer + buffer_offset);\n    dst->depth = tex_depth.read(pos).x;\n    dst->stencil = tex_stencil.read(pos).x;\n  }\n}\n\n'),
    ('cde48cb', 'src/dxmt/dxmt_command.metal',
     '  if (width > pos.x && height > pos.y) {\n    auto dst = reinterpret_cast<device uint *>(buffer + buffer_offset);\n    float depth = tex_depth.read(pos).x;\n    uint stencil = tex_stencil.read(pos).y;\n    *dst = (uint(0xffffff * clamp(depth, 0.0, 1.0)) & 0xffffff) | (stencil << 24);\n  }\n}\n',
     '  if (width > pos.x && height > pos.y) {\n    auto dst = reinterpret_cast<device uint *>(buffer + buffer_offset);\n    float depth = tex_depth.read(pos).x;\n    uint stencil = tex_stencil.read(pos).x;\n    *dst = (uint(0xffffff * clamp(depth, 0.0, 1.0)) & 0xffffff) | (stencil << 24);\n  }\n}\n'),
    # 3260451, adapted: the fork names the allocation ("d3d11_buffer:counter"); upstream's lines otherwise verbatim
    ('3260451', 'src/d3d11/d3d11_buffer.cpp',
     '        counter = new dxmt::Buffer(sizeof(uint32_t), m_parent->GetMTLDevice());\n        counter->rename(counter->allocate(BufferAllocationFlag::GpuManaged, "d3d11_buffer:counter"));\n',
     '        counter = new dxmt::Buffer(sizeof(uint32_t), m_parent->GetMTLDevice());\n        auto allocation = counter->allocate(BufferAllocationFlag::GpuManaged, "d3d11_buffer:counter");\n        const uint32_t initial_counter = 0;\n        allocation->updateContents(0, &initial_counter, sizeof(initial_counter));\n        allocation->buffer().didModifyRange(0, sizeof(initial_counter));\n        counter->rename(std::move(allocation));\n'),
    # 46911d7: the d3d11 part (BCD's patch-dxmt-gsts-marshal.py already has the dxmt_command.metal part; upstream's file header is not taken)
    ('46911d7', 'src/d3d11/d3d11_context_impl.cpp',
     '  void\n  STDMETHODCALLTYPE\n  Draw(UINT VertexCount, UINT StartVertexLocation) override {\n    std::lock_guard<mutex_t> lock(mutex);\n\n    WMTPrimitiveType Primitive;\n',
     '  void\n  STDMETHODCALLTYPE\n  Draw(UINT VertexCount, UINT StartVertexLocation) override {\n    if (unlikely(!VertexCount))\n      return;\n    std::lock_guard<mutex_t> lock(mutex);\n\n    WMTPrimitiveType Primitive;\n'),
    ('46911d7', 'src/d3d11/d3d11_context_impl.cpp',
     '  void\n  STDMETHODCALLTYPE\n  DrawIndexed(UINT IndexCount, UINT StartIndexLocation, INT BaseVertexLocation) override {\n    std::lock_guard<mutex_t> lock(mutex);\n\n    if (!IndexCount)\n      return;\n    WMTPrimitiveType Primitive;\n    uint32_t ControlPointCount;\n    if(!to_metal_primitive_type(state_.InputAssembler.Topology, Primitive, ControlPointCount))\n',
     '  void\n  STDMETHODCALLTYPE\n  DrawIndexed(UINT IndexCount, UINT StartIndexLocation, INT BaseVertexLocation) override {\n    if (unlikely(!IndexCount))\n      return;\n    std::lock_guard<mutex_t> lock(mutex);\n\n    WMTPrimitiveType Primitive;\n    uint32_t ControlPointCount;\n    if(!to_metal_primitive_type(state_.InputAssembler.Topology, Primitive, ControlPointCount))\n'),
    ('46911d7', 'src/d3d11/d3d11_context_impl.cpp',
     '  STDMETHODCALLTYPE\n  DrawInstanced(UINT VertexCountPerInstance, UINT InstanceCount, UINT StartVertexLocation, UINT StartInstanceLocation)\n      override {\n    std::lock_guard<mutex_t> lock(mutex);\n\n    WMTPrimitiveType Primitive;\n',
     '  STDMETHODCALLTYPE\n  DrawInstanced(UINT VertexCountPerInstance, UINT InstanceCount, UINT StartVertexLocation, UINT StartInstanceLocation)\n      override {\n    if (unlikely(!VertexCountPerInstance || !InstanceCount))\n      return;\n    std::lock_guard<mutex_t> lock(mutex);\n\n    WMTPrimitiveType Primitive;\n'),
    ('46911d7', 'src/d3d11/d3d11_context_impl.cpp',
     '      UINT IndexCountPerInstance, UINT InstanceCount, UINT StartIndexLocation, INT BaseVertexLocation,\n      UINT StartInstanceLocation\n  ) override {\n    std::lock_guard<mutex_t> lock(mutex);\n\n    if (!IndexCountPerInstance)\n      return;\n    WMTPrimitiveType Primitive;\n    uint32_t ControlPointCount;\n    if(!to_metal_primitive_type(state_.InputAssembler.Topology, Primitive, ControlPointCount))\n',
     '      UINT IndexCountPerInstance, UINT InstanceCount, UINT StartIndexLocation, INT BaseVertexLocation,\n      UINT StartInstanceLocation\n  ) override {\n    if (unlikely(!IndexCountPerInstance || !InstanceCount))\n      return;\n    std::lock_guard<mutex_t> lock(mutex);\n\n    WMTPrimitiveType Primitive;\n    uint32_t ControlPointCount;\n    if(!to_metal_primitive_type(state_.InputAssembler.Topology, Primitive, ControlPointCount))\n'),
    ('0b63990', 'src/d3d11/d3d11_context_imm.cpp',
     '  };\n\n  HRESULT STDMETHODCALLTYPE Signal(ID3D11Fence *pFence, UINT64 Value) override {\n    auto fence = static_cast<MTLD3D11Fence *>(pFence);\n\n    InvalidateCurrentPass();\n',
     '  };\n\n  HRESULT STDMETHODCALLTYPE Signal(ID3D11Fence *pFence, UINT64 Value) override {\n    std::lock_guard<d3d11_device_mutex> lock(mutex);\n    auto fence = static_cast<MTLD3D11Fence *>(pFence);\n\n    InvalidateCurrentPass();\n'),
    ('0b63990', 'src/d3d11/d3d11_context_imm.cpp',
     '  }\n\n  HRESULT STDMETHODCALLTYPE Wait(ID3D11Fence *pFence, UINT64 Value) override {\n    auto fence = static_cast<MTLD3D11Fence *>(pFence);\n\n    Flush();\n',
     '  }\n\n  HRESULT STDMETHODCALLTYPE Wait(ID3D11Fence *pFence, UINT64 Value) override {\n    std::lock_guard<d3d11_device_mutex> lock(mutex);\n    auto fence = static_cast<MTLD3D11Fence *>(pFence);\n\n    Flush();\n'),
    ('acda4f9', 'src/d3d11/d3d11_multithread.hpp',
     'public:\n  void lock();\n  void unlock() noexcept;\n  bool try_lock() { return true; }\n\n  bool set_protected(bool Protected);\n  bool get_protected();\n',
     'public:\n  void lock();\n  void unlock() noexcept;\n\n  bool set_protected(bool Protected);\n  bool get_protected();\n'),
    ('542ca17', 'src/nvngx/nvngx.cpp',
     '    if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_MV_Scale_Y, &desc.MotionVectorScaleY)))\n      desc.MotionVectorScaleY = 1.0;\n    if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_DLSS_Pre_Exposure, &desc.PreExposure)))\n      desc.PreExposure = 0;\n\n    pCtxExt->TemporalUpscale(&desc);\n\n',
     '    if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_MV_Scale_Y, &desc.MotionVectorScaleY)))\n      desc.MotionVectorScaleY = 1.0;\n    if (NVNGX_FAILED(parameters->Get(NVNGX_Parameter_DLSS_Pre_Exposure, &desc.PreExposure)))\n      desc.PreExposure = 1.0;\n\n    pCtxExt->TemporalUpscale(&desc);\n\n'),
    ('59eb4c1', 'src/nvngx/nvngx.hpp',
     '\nenum NVNGX_RESULT : unsigned int {\n  NVNGX_RESULT_OK = 1,\n  NVNGX_RESULT_FAIL = 0xbad0000,\n  NVNGX_RESULT_FEATURE_NOT_SUPPORTED = 0xbad0001,\n  NVNGX_RESULT_INVALID_PARAMETER = 0xbad0005,\n};\n\n#define NVNGX_FAILED(result) (result & NVNGX_RESULT_FAIL) == NVNGX_RESULT_FAIL\n',
     '\nenum NVNGX_RESULT : unsigned int {\n  NVNGX_RESULT_OK = 1,\n  NVNGX_RESULT_FAIL = 0xbad00000,\n  NVNGX_RESULT_FEATURE_NOT_SUPPORTED = 0xbad00001,\n  NVNGX_RESULT_INVALID_PARAMETER = 0xbad00005,\n};\n\n#define NVNGX_FAILED(result) (result & NVNGX_RESULT_FAIL) == NVNGX_RESULT_FAIL\n'),
    ('ce79ad0', 'src/d3d11/d3d11_context_impl.cpp',
     '      if(output->pixelFormat() != entry.output_pixel_format) continue;\n      if(depth->pixelFormat() != entry.depth_pixel_format) continue;\n      if(motion_vector_format != entry.motion_vector_pixel_format) continue;\n\n      scaler = entry.scaler;\n      mv_downscaled = entry.mv_downscaled;\n',
     '      if(output->pixelFormat() != entry.output_pixel_format) continue;\n      if(depth->pixelFormat() != entry.depth_pixel_format) continue;\n      if(motion_vector_format != entry.motion_vector_pixel_format) continue;\n      if(pDesc->MotionVectorInDisplayRes != (entry.mv_downscaled != nullptr)) continue;\n\n      scaler = entry.scaler;\n      mv_downscaled = entry.mv_downscaled;\n'),
    ('ce79ad0', 'src/d3d11/d3d11_context_impl.cpp',
     '        tex_info.depth = 1;\n        tex_info.array_length = 1;\n        tex_info.mipmap_level_count = 1;\n        tex_info.pixel_format = WMTPixelFormatRG32Float;\n        tex_info.sample_count = 1;\n        tex_info.type = WMTTextureType2D;\n        tex_info.usage = WMTTextureUsageShaderRead | WMTTextureUsageShaderWrite;\n',
     '        tex_info.depth = 1;\n        tex_info.array_length = 1;\n        tex_info.mipmap_level_count = 1;\n        tex_info.pixel_format = motion_vector_format;\n        tex_info.sample_count = 1;\n        tex_info.type = WMTTextureType2D;\n        tex_info.usage = WMTTextureUsageShaderRead | WMTTextureUsageShaderWrite;\n'),
    ('ce79ad0', 'src/d3d11/d3d11_context_impl.cpp',
     '        WMTFXTemporalScalerProps new_props = props;\n        new_props.motion_vector_scale_x = 1.0;\n        new_props.motion_vector_scale_y = 1.0;\n        enc.upscaleTemporal(input, output, depth, mv_downscaled, 0, exposure, scaler, new_props);\n      } else {\n        enc.upscaleTemporal(input, output, depth, motion_vector, mv_view, exposure, scaler, props);\n      }\n',
     '        WMTFXTemporalScalerProps new_props = props;\n        new_props.motion_vector_scale_x = 1.0;\n        new_props.motion_vector_scale_y = 1.0;\n        enc.upscaleTemporal(input, output, depth, mv_downscaled, mv_downscaled->fullView, exposure, scaler, new_props);\n      } else {\n        enc.upscaleTemporal(input, output, depth, motion_vector, mv_view, exposure, scaler, props);\n      }\n'),
    ('68af85e', 'src/d3d11/d3d11_device.cpp',
     '      desc.RenderTarget[i].RenderTargetWriteMask =\n          pBlendStateDesc->RenderTarget[i].RenderTargetWriteMask;\n    }\n    auto hr = CreateBlendState1(&desc, &pBlendState1);\n    *ppBlendState = pBlendState1;\n    return hr;\n  }\n\n',
     '      desc.RenderTarget[i].RenderTargetWriteMask =\n          pBlendStateDesc->RenderTarget[i].RenderTargetWriteMask;\n    }\n    auto hr = CreateBlendState1(&desc, ppBlendState ? &pBlendState1: nullptr);\n    if (ppBlendState)\n      *ppBlendState = pBlendState1;\n    return hr;\n  }\n\n'),
    ('68af85e', 'src/d3d11/d3d11_device.cpp',
     '    desc.AntialiasedLineEnable = pRasterizerDesc->AntialiasedLineEnable;\n    desc.ForcedSampleCount = 0;\n    desc.ConservativeRaster = D3D11_CONSERVATIVE_RASTERIZATION_MODE_OFF;\n    auto hr = CreateRasterizerState2(&desc, &pRasterizerState);\n    *ppRasterizerState = pRasterizerState;\n    return hr;\n  }\n\n',
     '    desc.AntialiasedLineEnable = pRasterizerDesc->AntialiasedLineEnable;\n    desc.ForcedSampleCount = 0;\n    desc.ConservativeRaster = D3D11_CONSERVATIVE_RASTERIZATION_MODE_OFF;\n    auto hr = CreateRasterizerState2(&desc, ppRasterizerState ? &pRasterizerState: nullptr);\n    if (ppRasterizerState)\n      *ppRasterizerState = pRasterizerState;\n    return hr;\n  }\n\n'),
    ('68af85e', 'src/d3d11/d3d11_device.cpp',
     '    desc.AntialiasedLineEnable = pRasterizerDesc->AntialiasedLineEnable;\n    desc.ForcedSampleCount = pRasterizerDesc->ForcedSampleCount;\n    desc.ConservativeRaster = D3D11_CONSERVATIVE_RASTERIZATION_MODE_OFF;\n    auto hr = CreateRasterizerState2(&desc, &pRasterizerState);\n    *ppRasterizerState = pRasterizerState;\n    return hr;\n  }\n\n',
     '    desc.AntialiasedLineEnable = pRasterizerDesc->AntialiasedLineEnable;\n    desc.ForcedSampleCount = pRasterizerDesc->ForcedSampleCount;\n    desc.ConservativeRaster = D3D11_CONSERVATIVE_RASTERIZATION_MODE_OFF;\n    auto hr = CreateRasterizerState2(&desc, ppRasterizerState ? &pRasterizerState: nullptr);\n    if (ppRasterizerState)\n      *ppRasterizerState = pRasterizerState;\n    return hr;\n  }\n\n'),
    ('ae91269', 'src/airconv/dxbc_converter.cpp',
     '      pRefl->PostTessellator = {.MaxPotentialTessFactor = max_potential_tess_factor};\n    }\n    if (sm50_shader->shader_type == microsoft::D3D10_SB_GEOMETRY_SHADER) {\n      if (binding_cbuffer_mask || binding_sampler_mask || binding_uav_mask ||\n          binding_srv_hi_mask || binding_srv_lo_mask ||\n          !CheckGSBBIsPassThrough(sm50_shader->entry())) {\n        pRefl->GeometryShader.GSPassThrough = ~0u;\n      } else {\n        CheckGSSignatureIsPassThrough(\n          inputParser, outputParser, pRefl->GeometryShader.Data\n        );\n      }\n      pRefl->GeometryShader.Primitive = sm50_shader->gs_input_primitive;\n    }\n',
     '      pRefl->PostTessellator = {.MaxPotentialTessFactor = max_potential_tess_factor};\n    }\n    if (sm50_shader->shader_type == microsoft::D3D10_SB_GEOMETRY_SHADER) {\n      if (binding_cbuffer_mask || binding_sampler_mask || binding_uav_mask || binding_srv_hi_mask ||\n          binding_srv_lo_mask ||\n          !(CheckGSBBIsPassThrough(sm50_shader->entry()) &&\n            CheckGSSignatureIsPassThrough(inputParser, outputParser, pRefl->GeometryShader.Data))) {\n        pRefl->GeometryShader.GSPassThrough = ~0u;\n      }\n      pRefl->GeometryShader.Primitive = sm50_shader->gs_input_primitive;\n    }\n'),
    ('ae91269', 'src/airconv/dxbc_instructions.cpp',
     '  default: {\n    llvm::outs() << "unhandled dxbc instruction " << Inst.OpCode() << "\\n";\n    assert(0 && "unhandled dxbc instruction");\n  }\n  }\n};\n',
     '  default: {\n    llvm::outs() << "unhandled dxbc instruction " << Inst.OpCode() << "\\n";\n    assert(0 && "unhandled dxbc instruction");\n    return InstNop {};\n  }\n  }\n};\n'),
    ('ae91269', 'src/airconv/nt/air_builder.cpp',
     '\n  auto Fn = getModule()->getOrInsertFunction(\n      Perspective ? "air.interpolate_offset_perspective.v4f32" : "air.interpolate_offset_no_perspective.v4f32",\n      FunctionType::get(getFloatTy(4), {Interpoant->getType(), getIntTy(2)}, false), Attrs\n  );\n\n  return builder.CreateCall(Fn, {Interpoant, Offset});\n',
     '\n  auto Fn = getModule()->getOrInsertFunction(\n      Perspective ? "air.interpolate_offset_perspective.v4f32" : "air.interpolate_offset_no_perspective.v4f32",\n      FunctionType::get(getFloatTy(4), {Interpoant->getType(), getFloatTy(2)}, false), Attrs\n  );\n\n  return builder.CreateCall(Fn, {Interpoant, Offset});\n'),
    ('ae91269', 'src/airconv/nt/air_builder.cpp',
     '  static char const *FnNames[] = {\n      "max",\n      "min",\n  };\n\n  if (uint32_t(Op) >= std::size(FnNames)) {\n',
     '  static char const *FnNames[] = {\n      "max",\n      "min",\n      "mul_hi",\n  };\n\n  if (uint32_t(Op) >= std::size(FnNames)) {\n'),
    ('e94c312', 'src/d3d11/d3d11_swapchain.cpp',
     '    fullscreen_desc_.Scaling = newDisplayMode.Scaling;\n\n    if (fullscreen_desc_.Windowed) {\n      wsi::resizeWindow(hWnd, &window_state_, newDisplayMode.Width,\n                        newDisplayMode.Height);\n    } else {\n',
     '    fullscreen_desc_.Scaling = newDisplayMode.Scaling;\n\n    if (fullscreen_desc_.Windowed) {\n      lock = {};\n      wsi::resizeWindow(hWnd, &window_state_, newDisplayMode.Width,\n                        newDisplayMode.Height);\n    } else {\n'),
    ('186a232', 'src/d3d11/d3d11_context_def.cpp',
     '      D3D11_MAPPED_SUBRESOURCE *pMappedResource) override {\n    UINT buffer_length = 0, &row_pitch = buffer_length;\n    UINT bind_flag = 0, &depth_pitch = bind_flag;\n    if (auto dynamic = GetDynamicBuffer(pResource, &buffer_length, &bind_flag)) {\n      if (!pMappedResource)\n        return E_INVALIDARG;\n',
     '      D3D11_MAPPED_SUBRESOURCE *pMappedResource) override {\n    UINT buffer_length = 0, &row_pitch = buffer_length;\n    UINT bind_flag = 0, &depth_pitch = bind_flag;\n    if (unlikely(!pResource))\n      return E_INVALIDARG;\n    if (auto dynamic = GetDynamicBuffer(pResource, &buffer_length, &bind_flag)) {\n      if (!pMappedResource)\n        return E_INVALIDARG;\n'),
    ('186a232', 'src/d3d11/d3d11_context_def.cpp',
     '      }\n      return S_OK;\n    }\n    return E_FAIL;\n  }\n\n',
     '      }\n      return S_OK;\n    }\n    if (pMappedResource == nullptr) {\n      UNIMPLEMENTED("map-on-default: map");\n    }\n    return E_FAIL;\n  }\n\n'),
    ('186a232', 'src/d3d11/d3d11_context_def.cpp',
     '  Unmap(ID3D11Resource *pResource, UINT Subresource) override {\n    UINT buffer_length = 0, &row_pitch = buffer_length;\n    UINT bind_flag = 0, &depth_pitch = bind_flag;\n    if (auto dynamic = GetDynamicTexture(pResource, Subresource, &row_pitch, &depth_pitch)) {\n      BlitObject texture(device, pResource);\n      UpdateTexture(TextureUpdateCommand(texture, Subresource, nullptr),\n',
     '  Unmap(ID3D11Resource *pResource, UINT Subresource) override {\n    UINT buffer_length = 0, &row_pitch = buffer_length;\n    UINT bind_flag = 0, &depth_pitch = bind_flag;\n    if (unlikely(!pResource))\n      return;\n    if (auto dynamic = GetDynamicTexture(pResource, Subresource, &row_pitch, &depth_pitch)) {\n      BlitObject texture(device, pResource);\n      UpdateTexture(TextureUpdateCommand(texture, Subresource, nullptr),\n'),
    ('186a232', 'src/d3d11/d3d11_context_imm.cpp',
     '      D3D11_MAPPED_SUBRESOURCE *pMappedResource) override {\n    std::lock_guard<d3d11_device_mutex> lock(mutex);\n\n    if (unlikely(!pResource || !pMappedResource))\n      return E_INVALIDARG;\n    UINT buffer_length = 0, &row_pitch = buffer_length;\n    UINT bind_flag = 0, &depth_pitch = bind_flag;\n    auto current_seq_id = cmd_queue.CurrentSeqId();\n    auto coherent_seq_id = cmd_queue.CoherentSeqId();\n    if (auto dynamic = GetDynamicBuffer(pResource, &buffer_length, &bind_flag)) {\n      switch (MapType) {\n      case D3D11_MAP_READ:\n      case D3D11_MAP_WRITE:\n',
     '      D3D11_MAPPED_SUBRESOURCE *pMappedResource) override {\n    std::lock_guard<d3d11_device_mutex> lock(mutex);\n\n    if (unlikely(!pResource))\n      return E_INVALIDARG;\n    UINT buffer_length = 0, &row_pitch = buffer_length;\n    UINT bind_flag = 0, &depth_pitch = bind_flag;\n    auto current_seq_id = cmd_queue.CurrentSeqId();\n    auto coherent_seq_id = cmd_queue.CoherentSeqId();\n    if (auto dynamic = GetDynamicBuffer(pResource, &buffer_length, &bind_flag)) {\n      if (!pMappedResource)\n        return E_INVALIDARG;\n      switch (MapType) {\n      case D3D11_MAP_READ:\n      case D3D11_MAP_WRITE:\n'),
    ('186a232', 'src/d3d11/d3d11_context_imm.cpp',
     '      return S_OK;\n    }\n    if (auto dynamic = GetDynamicTexture(pResource, Subresource, &row_pitch, &depth_pitch)) {\n      switch (MapType) {\n      case D3D11_MAP_READ:\n      case D3D11_MAP_WRITE:\n',
     '      return S_OK;\n    }\n    if (auto dynamic = GetDynamicTexture(pResource, Subresource, &row_pitch, &depth_pitch)) {\n      if (!pMappedResource)\n        return E_INVALIDARG;\n      switch (MapType) {\n      case D3D11_MAP_READ:\n      case D3D11_MAP_WRITE:\n'),
    ('186a232', 'src/d3d11/d3d11_context_imm.cpp',
     '      return S_OK;\n    }\n    if (auto dynamic = GetDynamicLinearTexture(pResource, &row_pitch, &depth_pitch)) {\n      switch (MapType) {\n      case D3D11_MAP_READ:\n      case D3D11_MAP_WRITE:\n',
     '      return S_OK;\n    }\n    if (auto dynamic = GetDynamicLinearTexture(pResource, &row_pitch, &depth_pitch)) {\n      if (!pMappedResource)\n        return E_INVALIDARG;\n      switch (MapType) {\n      case D3D11_MAP_READ:\n      case D3D11_MAP_WRITE:\n'),
    ('186a232', 'src/d3d11/d3d11_context_imm.cpp',
     '      return S_OK;\n    }\n    if (auto staging = GetStagingResource(pResource, Subresource)) {\n      if (MapType > 3 || MapType == 0)\n          return E_INVALIDARG;\n\n      if (ignore_map_flag_no_wait_)\n        MapFlags &= ~D3D11_MAP_FLAG_DO_NOT_WAIT;\n',
     '      return S_OK;\n    }\n    if (auto staging = GetStagingResource(pResource, Subresource)) {\n      if (!pMappedResource)\n        return E_INVALIDARG;\n\n      if (MapType > 3 || MapType == 0)\n        return E_INVALIDARG;\n\n      if (ignore_map_flag_no_wait_)\n        MapFlags &= ~D3D11_MAP_FLAG_DO_NOT_WAIT;\n'),
    ('50102f9', 'src/nvngx/nvngx_parameter.hpp',
     '  return false;\n}\n\ntemplate <>\ninline bool\ncastable(int val, unsigned int *out) {\n',
     '  return false;\n}\n\ntemplate <>\ninline bool\ncastable(void *val, ID3D11Resource **out) {\n  *out = static_cast<ID3D11Resource *>(val);\n  return true;\n}\n\ntemplate <>\ninline bool\ncastable(ID3D11Resource *val, void **out) {\n  *out = static_cast<void *>(val);\n  return true;\n}\n\ntemplate <>\ninline bool\ncastable(void *val, ID3D12Resource **out) {\n  *out = static_cast<ID3D12Resource *>(val);\n  return true;\n}\n\ntemplate <>\ninline bool\ncastable(ID3D12Resource *val, void **out) {\n  *out = static_cast<void *>(val);\n  return true;\n}\n\ntemplate <>\ninline bool\ncastable(int val, unsigned int *out) {\n'),
    ('9839e55', 'src/airconv/dxbc_converter_cfg.cpp',
     '        return cloned;\n      };\n\n      bb->target = BasicBlockUnconditionalBranch{clone(func_entries.at(call->func_id))};\n\n      while (!block_to_redirect.empty()) {\n',
     '        return cloned;\n      };\n\n      auto call_return_point = call->return_point;\n      bb->target = BasicBlockUnconditionalBranch{clone(func_entries.at(call->func_id))};\n\n      while (!block_to_redirect.empty()) {\n'),
    ('9839e55', 'src/airconv/dxbc_converter_cfg.cpp',
     '        cloned->target = std::visit(\n            patterns{\n                [](BasicBlockUndefined) -> BasicBlockTarget { return BasicBlockUndefined{}; },\n                [&](BasicBlockReturn ret) -> BasicBlockTarget {\n                  return BasicBlockUnconditionalBranch{call->return_point};\n                },\n                [&](BasicBlockUnconditionalBranch uncond) -> BasicBlockTarget {\n                  return BasicBlockUnconditionalBranch{clone(uncond.target)};\n',
     '        cloned->target = std::visit(\n            patterns{\n                [](BasicBlockUndefined) -> BasicBlockTarget { return BasicBlockUndefined{}; },\n                [=](BasicBlockReturn ret) -> BasicBlockTarget {\n                  return BasicBlockUnconditionalBranch{call_return_point};\n                },\n                [&](BasicBlockUnconditionalBranch uncond) -> BasicBlockTarget {\n                  return BasicBlockUnconditionalBranch{clone(uncond.target)};\n'),
    ('5e85544', 'src/d3d11/d3d11_device.cpp',
     '    }\n\n    if (riid == __uuidof(ID3D10Device) || riid == __uuidof(ID3D10Device1)) {\n      *ppvObject = ref_and_cast<ID3D10Device>(d3d11_device_.d3d10_.get());\n      return S_OK;\n    }\n',
     '    }\n\n    if (riid == __uuidof(ID3D10Device) || riid == __uuidof(ID3D10Device1)) {\n      if (!(d3d11_device_.feature_flags_ & 0x80000000)) {\n        return E_NOINTERFACE;\n      }\n      *ppvObject = ref_and_cast<ID3D10Device>(d3d11_device_.d3d10_.get());\n      return S_OK;\n    }\n'),
    ('bf14438', 'src/d3d11/d3d11_device.cpp',
     '      ID3D11DeviceContext **ppDeferredContext) override{\n    ID3D11DeviceContext3 *ppDeferredContext3;\n    HRESULT hr = CreateDeferredContext3(ContextFlags, &ppDeferredContext3);\n    *ppDeferredContext = static_cast<ID3D11DeviceContext *>(ppDeferredContext3);\n    return hr;\n  }\n\n',
     '      ID3D11DeviceContext **ppDeferredContext) override{\n    ID3D11DeviceContext3 *ppDeferredContext3;\n    HRESULT hr = CreateDeferredContext3(ContextFlags, &ppDeferredContext3);\n    if (hr == S_OK)\n      *ppDeferredContext = static_cast<ID3D11DeviceContext *>(ppDeferredContext3);\n    return hr;\n  }\n\n'),
    ('bf14438', 'src/d3d11/d3d11_device.cpp',
     '      ID3D11DeviceContext1 **ppDeferredContext) override{\n    ID3D11DeviceContext3 *ppDeferredContext3;\n    HRESULT hr = CreateDeferredContext3(ContextFlags, &ppDeferredContext3);\n    *ppDeferredContext = static_cast<ID3D11DeviceContext1 *>(ppDeferredContext3);\n    return hr;\n  }\n\n',
     '      ID3D11DeviceContext1 **ppDeferredContext) override{\n    ID3D11DeviceContext3 *ppDeferredContext3;\n    HRESULT hr = CreateDeferredContext3(ContextFlags, &ppDeferredContext3);\n    if (hr == S_OK)\n      *ppDeferredContext = static_cast<ID3D11DeviceContext1 *>(ppDeferredContext3);\n    return hr;\n  }\n\n'),
    ('bf14438', 'src/d3d11/d3d11_device.cpp',
     '  CreateDeferredContext2(UINT ContextFlags, ID3D11DeviceContext2 **ppDeferredContext) override {\n    ID3D11DeviceContext3 *ppDeferredContext3;\n    HRESULT hr = CreateDeferredContext3(ContextFlags, &ppDeferredContext3);\n    *ppDeferredContext = static_cast<ID3D11DeviceContext2 *>(ppDeferredContext3);\n    return hr;\n  }\n\n',
     '  CreateDeferredContext2(UINT ContextFlags, ID3D11DeviceContext2 **ppDeferredContext) override {\n    ID3D11DeviceContext3 *ppDeferredContext3;\n    HRESULT hr = CreateDeferredContext3(ContextFlags, &ppDeferredContext3);\n    if (hr == S_OK)\n      *ppDeferredContext = static_cast<ID3D11DeviceContext2 *>(ppDeferredContext3);\n    return hr;\n  }\n\n'),
    ('bf14438', 'src/d3d11/d3d11_device.cpp',
     '\n  HRESULT STDMETHODCALLTYPE CreateDeferredContext3(\n    UINT ContextFlags, ID3D11DeviceContext3 **ppDeferredContext) override {\n    *ppDeferredContext = std::move(dxmt::CreateDeferredContext(this, ContextFlags));\n    return S_OK;\n  }\n',
     '\n  HRESULT STDMETHODCALLTYPE CreateDeferredContext3(\n    UINT ContextFlags, ID3D11DeviceContext3 **ppDeferredContext) override {\n    if (feature_flags_ & D3D11_CREATE_DEVICE_SINGLETHREADED)\n      return DXGI_ERROR_INVALID_CALL;\n    *ppDeferredContext = std::move(dxmt::CreateDeferredContext(this, ContextFlags));\n    return S_OK;\n  }\n'),
    ('fae6cb8', 'src/d3d11/d3d11.cpp',
     '    return E_INVALIDARG;\n\n  if (!pAdapter) {\n    // Ignore DriverType\n    if (DriverType != D3D_DRIVER_TYPE_HARDWARE)\n      WARN("D3D11CreateDevice: Unsupported driver type ", DriverType);\n    // We\'ll use the first adapter returned by a DXGI factory\n',
     '    return E_INVALIDARG;\n\n  if (!pAdapter) {\n    // https://msdn.microsoft.com/en-us/library/windows/desktop/ff476082(v=vs.85).aspx\n    if (DriverType == D3D_DRIVER_TYPE_UNKNOWN || (DriverType == D3D_DRIVER_TYPE_SOFTWARE && !Software)) {\n      return E_INVALIDARG;\n    }\n    if (DriverType != D3D_DRIVER_TYPE_HARDWARE)\n      WARN("D3D11CreateDevice: Unsupported driver type ", DriverType);\n    // We\'ll use the first adapter returned by a DXGI factory\n'),
    ('ce001df', 'src/airconv/dxbc_instructions.cpp',
     '      .component = (uint8_t)OpIndex.m_ComponentName,\n      .offset = offset,\n    };\n  }\n\n  case D3D10_SB_OPERAND_TYPE_INDEXABLE_TEMP: {\n',
     '      .component = (uint8_t)OpIndex.m_ComponentName,\n      .offset = offset,\n    };\n  }\n\n  case D3D11_SB_OPERAND_TYPE_OUTPUT_CONTROL_POINT_ID: {\n    // Hull shaders index the input patch with the control point they run for.\n    return IndexByControlPointId{\n      .offset = offset,\n    };\n  }\n\n  case D3D10_SB_OPERAND_TYPE_INDEXABLE_TEMP: {\n'),
    ('ce001df', 'src/airconv/dxbc_instructions.cpp',
     '  default:\n    DXASSERT_DXBC(false);\n  };\n};\n\nauto readOperandIndex(\n',
     '  default:\n    DXASSERT_DXBC(false);\n    return 0u;\n  };\n};\n\nauto readOperandIndex(\n'),
    ('ce001df', 'src/airconv/dxbc_instructions.hpp',
     '  uint8_t component;\n  uint32_t offset;\n};\n\nstruct IndexByIndexableTempComponent {\n',
     '  uint8_t component;\n  uint32_t offset;\n};\n\nstruct IndexByControlPointId {\n  uint32_t offset;\n};\n\nstruct IndexByIndexableTempComponent {\n'),
    ('ce001df', 'src/airconv/dxbc_instructions.hpp',
     'using OperandIndex =\n  std::variant<uint32_t, IndexByIndexableTempComponent, IndexByTempComponent>;\n',
     'using OperandIndex = std::variant<uint32_t, IndexByIndexableTempComponent,\n                                  IndexByTempComponent, IndexByControlPointId>;\n'),
    ('ce001df', 'src/airconv/nt/dxbc_converter_base.cpp',
     '  return ir.CreateAdd(Rel, ir.getInt32(SrcOpIndex.offset));\n}\n\nllvm::Value *\nConverter::LoadOperandIndex(const IndexByIndexableTempComponent &SrcOpIndex) {\n',
     '  return ir.CreateAdd(Rel, ir.getInt32(SrcOpIndex.offset));\n}\n\nllvm::Value *\nConverter::LoadOperandIndex(const IndexByControlPointId &SrcOpIndex) {\n  return ir.CreateAdd(res.thread_id_in_patch, ir.getInt32(SrcOpIndex.offset));\n}\n\nllvm::Value *\nConverter::LoadOperandIndex(const IndexByIndexableTempComponent &SrcOpIndex) {\n'),
    ('ce001df', 'src/airconv/nt/dxbc_converter_base.hpp',
     '  llvm::Value *LoadOperandIndex(const IndexByIndexableTempComponent &SrcOpIndex);\n  llvm::Value *LoadOperandIndex(const IndexByTempComponent &SrcOpIndex);\n',
     '  llvm::Value *LoadOperandIndex(const IndexByIndexableTempComponent &SrcOpIndex);\n  llvm::Value *LoadOperandIndex(const IndexByControlPointId &SrcOpIndex);\n  llvm::Value *LoadOperandIndex(const IndexByTempComponent &SrcOpIndex);\n'),
    ('ffd907f+d1c926c', 'src/airconv/nt/dxbc_converter_base.cpp',
     '  case IntegerUnaryOp::FirstHiBitSigned:\n    Value = ir.CreateSelect(\n        ir.CreateIsNotNeg(Value), air.CreateCountZero(Value, false), air.CreateCountZero(ir.CreateNot(Value), true)\n    );\n',
     '  case IntegerUnaryOp::FirstHiBitSigned:\n    Value = ir.CreateSelect(\n        ir.CreateIsNotNeg(Value), air.CreateCountZero(Value, false),\n        ir.CreateAdd(\n            air.CreateCountZero(ir.CreateShl(ir.CreateNot(Value), 1ull), false),\n            llvm::ConstantInt::get(Value->getType(), 1)\n        )\n    );\n'),
]
TITLES = {'46911d7': 'fix(d3d11, dxmt): sanitize invalid draw calls', '3260451': 'fix(d3d11): initialize UAV counters to zero', '5c6ca00': 'fix(winemetal): add missing `pixel_formats` member in WoW64 struct `SM50_SHADER_PSO_PIXEL_SHADER_DATA32` conversion', '46b1146': 'fix(airconv): respect division-by-zero behavior of `udiv`', '92438a3': 'fix(airconv): handle unmatched hs-input/vs-output element count of control point passthrough', 'aa9df0b': 'fix(airconv): allow gs input primitive to be point regardless of IA topology', '7d59ed1': 'fix(d3d11): unbind all UAVs on `OMSetRenderTargets()`', 'b49afe0': 'fix(d3d11): set rasterizer state even if it is identical to default state', '778d70f': "fix(d3d11): don't unconditionally advertise `_SUPPORT_MIP_AUTOGEN`", '589adb7': 'fix(d3d11): always create geometry shader with stream output', '05e4a9f': 'fix(d3d11): correct reported `DestBlend` and `SrcBlendAlpha` values in `ID3D11BlendState::GetDesc()`', 'ab984cf': 'fix(d3d11): disable color attachments in mesh pipeline if no pixel shader is bound and rasterization is enabled', '66277b8': 'fix(d3d11): make pure virtual call non-fatal', '1df5dd9': 'fix(d3d11): create `MTLD3D11FenceImpl` with a smart pointer container', '7130169': 'fix(dxmt): populate correct render target array length for RT zero-init', 'cde48cb': 'fix(dxmt): correct stencil read component in blit kernel', '0b63990': 'fix(d3d11): lock device in `Signal()` and `Wait()`', 'acda4f9': 'fix(d3d11): remove `d3d11_device_mutex::try_lock()`', '542ca17': 'fix(nvngx): use 1.0 as default pre-exposure value', '59eb4c1': 'fix(nvngx): use correct nvngx error value (0xbad00000)', 'ce79ad0': 'fix(d3d11): fix some logic flaws in dilated motion vector handling', '68af85e': 'fix(d3d11): handle legitimate null parameter in `Create{Blend|Rasterizer}State()`', 'ae91269': 'fix(airconv): fix some logic flaws', 'e94c312': 'fix(d3d11): avoid deadlock on reentrant `ResizeTarget()`', '186a232': 'fix(d3d11): `pMappedResource` argument in `ID3D11DeviceContext::Map` can be NULL', '50102f9': 'fix(nvngx): allow resources stored as `void *` to be read as D3D resources', '9839e55': 'fix(airconv): store call return point before redirecting to branch', '5e85544': 'fix(d3d11): fixed handling invalid device query in `QueryInterface`', 'bf14438': 'fix(d3d11): handle invalid call for deferred context when device is single threaded enabled.', 'fae6cb8': 'fix(d3d11): fixed handling invalid Driver Type in `D3D11CreateDeviceAndSwapChain`', 'ce001df': 'fix(airconv): handle OUTPUT_CONTROL_POINT_ID relative indexing', 'ffd907f+d1c926c': 'fix(airconv): correct `firstbit_shi` implementation for negative integer; fix(airconv): properly handle vectorized `firstbit_shi`'}


def main():
    # --only src/d3d11,src/dxmt: just the hunks under those folders (tools/build-d3d11-dll.sh's copy for d3d11-src.dll has no airconv)
    only = None
    if len(sys.argv) > 2 and sys.argv[1] == "--only":
        only = tuple(d.rstrip("/") + "/" for d in sys.argv[2].split(","))
    texts, changed, already = {}, 0, 0
    for commit, path, old, new in HUNKS:
        if only and not path.startswith(only):
            continue
        f = ROOT / path
        t = texts.get(path)
        if t is None:
            t = f.read_text()
        if t.count(old) == 1:
            t = t.replace(old, new)
            changed += 1
        elif new in t and old not in t:
            already += 1
        else:
            sys.exit(f"patch-dxmt-upstream-081: {commit} ({TITLES[commit]}) does not apply to {path} (anchor moved)")
        texts[path] = t
    for path, t in texts.items():   # written only when every hunk applied or was already in
        f = ROOT / path
        if f.read_text() != t:
            f.write_text(t)
    if changed == 0:
        print("patch-dxmt-upstream-081: already patched")
    else:
        n = len(set(c for c, path, *_ in HUNKS if not only or path.startswith(only)))
        print(f"patch-dxmt-upstream-081: patched ({changed} hunks of {n} upstream fixes; {already} already in)")


if __name__ == "__main__":
    main()
