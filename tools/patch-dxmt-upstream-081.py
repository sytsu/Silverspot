#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): upstream DXMT fixes (Feb-Sep 2026, up to v0.81) that the pinned DXMT lacks, at build time.
"""Sixteen upstream DXMT fixes (3Shain/dxmt; the code is upstream's, LGPL-2.1-or-later like the files it goes into), taken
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
Not taken: cc59982 (staging texture pitch: it copies nothing for 1D textures upstream too, and needs a helper the fork lacks), the
warning and Xcode 27 fixes, and every fix that does not apply to the patched tree (the D3D12 ones and those BCD's scripts rework).

What it reaches: like every DXMT patch here, what CI compiles from DXMT's source: the native library (winemetal, airconv: every game)
and the i386 farm's d3d10/d3d11 (32-bit games). The 64-bit d3d11.dll is a committed binary and keeps its own copy. airconv's changes
reach shaders compiled after the update; shaders already in a game's shader cache keep their old code until the cache is cleared
(the cache version is not raised, so nobody loses a warm cache).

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
]
TITLES = {'46911d7': 'fix(d3d11, dxmt): sanitize invalid draw calls', '3260451': 'fix(d3d11): initialize UAV counters to zero', '5c6ca00': 'fix(winemetal): add missing `pixel_formats` member in WoW64 struct `SM50_SHADER_PSO_PIXEL_SHADER_DATA32` conversion', '46b1146': 'fix(airconv): respect division-by-zero behavior of `udiv`', '92438a3': 'fix(airconv): handle unmatched hs-input/vs-output element count of control point passthrough', 'aa9df0b': 'fix(airconv): allow gs input primitive to be point regardless of IA topology', '7d59ed1': 'fix(d3d11): unbind all UAVs on `OMSetRenderTargets()`', 'b49afe0': 'fix(d3d11): set rasterizer state even if it is identical to default state', '778d70f': "fix(d3d11): don't unconditionally advertise `_SUPPORT_MIP_AUTOGEN`", '589adb7': 'fix(d3d11): always create geometry shader with stream output', '05e4a9f': 'fix(d3d11): correct reported `DestBlend` and `SrcBlendAlpha` values in `ID3D11BlendState::GetDesc()`', 'ab984cf': 'fix(d3d11): disable color attachments in mesh pipeline if no pixel shader is bound and rasterization is enabled', '66277b8': 'fix(d3d11): make pure virtual call non-fatal', '1df5dd9': 'fix(d3d11): create `MTLD3D11FenceImpl` with a smart pointer container', '7130169': 'fix(dxmt): populate correct render target array length for RT zero-init', 'cde48cb': 'fix(dxmt): correct stencil read component in blit kernel'}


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
