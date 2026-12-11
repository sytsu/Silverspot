<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08) -->
# DXMT and upstream

The pinned DXMT is BCD's fork, a shallow checkout. Its upstream base is not recorded. Comparing file contents with upstream
(3Shain/dxmt) puts it closest to upstream's tree of early March 2026: 231 identical files at db4720e and 2da814b. Upstream has 329
commits since then up to v0.81 (tagged 2026-12-08); a second pass covered the fixes from October to December. Each fix was tried against the pinned tree with every DXMT, airconv and
winemetal patch of the workflow applied.

## Taken: `tools/patch-dxmt-upstream-081.py`
Thirty-one fixes (thirty-two commits) are taken, upstream's code verbatim, hunk by hunk (one adapted to a label the fork adds). The script runs after every other DXMT patch of the workflow, and
there is no switch.

| Upstream | Part | What changes |
|---|---|---|
| 46b1146 | airconv | `udiv` by zero gives D3D's 0xFFFFFFFF for the quotient and the remainder, not Metal's undefined value. |
| 92438a3 | airconv | A hull shader's control-point pass-through accepts a vertex shader with more outputs than it reads. Before, the shader was refused. |
| aa9df0b | airconv | A geometry shader with point input works with any input-assembler topology. |
| 7d59ed1 | d3d11 | `OMSetRenderTargets` unbinds the pixel shader UAVs, as D3D11 does. |
| b49afe0 | d3d11 | `RSSetState` with a state equal to the default still binds it, so `RSGetState` returns it, not NULL. |
| 778d70f | d3d11 | `MIP_AUTOGEN` is reported only for formats that can be rendered to. Compressed and depth formats no longer report it. |
| 589adb7 | d3d11 | `CreateGeometryShaderWithStreamOutput` falls back to a plain geometry shader instead of failing. Upstream: missing effects in Overwatch 2. |
| 05e4a9f | d3d11 | `ID3D11BlendState::GetDesc` no longer swaps `DestBlend` and `SrcBlendAlpha`. Upstream: wrong blending in "Nino2" (its commit message). |
| ab984cf | d3d11 | A geometry or tessellation (mesh) pipeline without a pixel shader has no colour attachments. Before, it hit a Metal assertion. |
| 66277b8 | d3d11 | A pure virtual call is logged, not a trap, in release builds. Upstream: Skyrim Anniversary Edition releases a destroyed texture. |
| 1df5dd9 | d3d11 | A fence is held by a smart pointer, so a failed `QueryInterface` does not leak it. |
| 7130169 | dxmt | A 3D render target's zero-fill uses the mip level's depth. |
| cde48cb | dxmt | The depth-stencil read-back kernel reads stencil from `.x`. Before, it read `.y`. |
| 3260451 | d3d11 | An append or counter UAV's hidden counter starts at zero. Before, it started with whatever the new allocation held. Adapted: the fork names the allocation, so the anchor carries its label. |
| 46911d7 | d3d11 | A draw with a zero vertex, index or instance count returns before any work. Before, `Draw` and `DrawInstanced` encoded an empty draw. The `dxmt_command.metal` half is BCD's `patch-dxmt-gsts-marshal.py` already. |
| 9839e55 | airconv | A subroutine call's return point is copied before the branch is redirected. A shader that calls a subroutine returned to a dangling target. |
| ae91269 | airconv | A geometry shader counts as pass-through only when its signature passes through too. An unknown instruction is a no-op. The sample-position interpolant takes float offsets. |
| 0b63990 | d3d11 | `Signal()` and `Wait()` on the immediate context take the device lock. |
| acda4f9 | d3d11 | The device mutex no longer has a `try_lock()` that always succeeded. |
| e94c312 | d3d11 | A `ResizeTarget()` that re-enters itself through the window procedure no longer deadlocks on the swap chain lock. |
| 186a232 | d3d11 | `Map()` accepts a NULL `pMappedResource` where D3D11 does, and refuses a NULL resource. |
| 68af85e | d3d11 | `CreateBlendState` and `CreateRasterizerState` with a NULL output pointer (a validation call) no longer crash. |
| 5e85544 | d3d11 | `QueryInterface` for a Direct3D 10 device answers `E_NOINTERFACE` on a device not created for it. |
| bf14438 | d3d11 | `CreateDeferredContext` on a single-threaded device fails, as D3D11 does. The output is written only on success. |
| fae6cb8 | d3d11 | `D3D11CreateDeviceAndSwapChain` refuses an unknown driver type, and a software one without a module. |
| ce79ad0 | d3d11 | DLSS's dilated motion vectors keep their format and full view. The MetalFX upscale took them as RG32Float. |
| 50102f9 | nvngx | A resource passed as `void *` is read as a Direct3D resource. |
| 542ca17 | nvngx | The default pre-exposure is 1.0 instead of 0. |
| 59eb4c1 | nvngx | The NGX error codes start at 0xBAD00000. They had one zero too few. |
| ce001df (added 2026-12-09) | airconv | A hull shader that indexes the input patch with its output control point ID compiles. The converter did not know that register type as a relative index, returned an uninitialised index and crashed while compiling the tessellation pipeline. Upstream: S.T.A.L.K.E.R.: Call of Pripyat's R4 renderer (hair and gas-mask materials) crashed before its first frame. The port's anchors carry one more line, so a second run can tell the fix is in. Tried with the host converter (`tools/host-airconv.sh`) and a vertex and hull shader compiled with vkd3d: the converter without the fix stops at its assertion in `readOperandRelativeIndex` (a release build reads an uninitialised index), and with it the hull pipeline compiles. |
| ffd907f+d1c926c (added 2026-12-09) | airconv | `firstbit_shi` of a negative integer counts from the most significant bit, as D3D defines it. It counted trailing zeros. The second commit makes it work on vectors too; the port takes the code as it stands after it. ffd907f's licence header for the file is not taken. With the host converter, an `int4` `firstbithigh` compiled with vkd3d now converts to leading-zero counts (`air.clz`) on both sides, and the IR verifies. |

## What it reaches
The script reaches what CI compiles from DXMT's source, like every DXMT patch here:
- the native library (winemetal and airconv), which every game uses;
- the i386 farm's d3d10 and d3d11, which 32-bit games use;
- `_nvngx.dll` (`tools/build-dxmt-nvngx.sh`, DLSS on MetalFX), which is built from the same tree.

The 64-bit games' default `d3d11.dll` is a committed binary and keeps its own copy. A 64-bit game gets the d3d11 and dxmt rows only through the opt-in `d3d11-src.dll` (`env.MADEIRA_D3D11_SRC = 1` or `env.MADEIRA_DXMT_FRESH = 1`):
`tools/build-d3d11-dll.sh` runs the script with `--only src/d3d11,src/dxmt` on that DLL's copy. A miss there only warns. The
airconv rows apply to shaders compiled after the update. Shaders already in a game's shader cache keep their old code until that
cache is cleared. The cache version is not raised, so nobody loses a warm cache.

## Not taken, and why
| Upstream | Why |
|---|---|
| 5c6ca00 (the WoW64 conversion of the pixel shader's compile arguments copies `pixel_formats`) | Taken on 2026-12-08, left out again on 2026-12-11. Its text applied, but the pinned DXMT's native `SM50_SHADER_PSO_PIXEL_SHADER_DATA` has no `pixel_formats` member (upstream added it later), so `winemetal_unix.c` did not compile for iOS. The host check compares text and could not see that; the first IPA build that reached dxmt-ios did. |
| cc59982 (staging texture pitch) | Upstream copies nothing for 1D textures (it copies `min(row pitch, 0)` bytes), and the code needs a helper the fork lacks. |
| 2acf75a, 14045ed, 6aeae15, 594f3ec, 41b6868, 04d43e6, e67727f | Compiler warnings, a header and Xcode 27. They change no behaviour here. |
| 654f547 | The macOS 27 HUD metrics. |
| 40fae03 | The d3dkmt present rectangle for the macOS window system. Not this platform's present path. |
| The D3D12 fixes (09a7045, 1bc139d, 28349b8, 38a10bd, 4c5c1c4, 8b6cf21, 97e1509, c01cbbc, ca431e4, d022796, dd78f1a, e55ad28, ecb2085, f80f198) | They do not apply. The fork's D3D12 is older than upstream's rework. |
| a11ff7f, bd18e5f, c0b3a37, c7da5a5, b1f8bdf, fd7763b, 20af9fc, 430d64d, 6449d48 | They do not apply to the patched tree, because BCD's scripts or older code are in the same lines. Each would need its own port. |
| 767d462, eec0b65 | They are in already in another form. 767d462 (clip and cull distances read by a geometry shader) is part of BCD's `patch-airconv-gs-input-siv.py`, which also takes the render-target and viewport array indices. eec0b65 covers the same case as BCD's `MADEIRA_SAMPLE_L_BIAS` switch. |
| ca4f7fb (hotpatchable methods called from each other, a Steam overlay double hook) | Its hunks are in the swap chain code that BCD reworked. It needs its own port against the fork. |
| 41cb137, 0060b56 (memory budget event set at registration) | The fork's method is BCD's. By default it answers `DXGI_ERROR_UNSUPPORTED`: BCD measured RDR2 hang on a registration whose event never fires. With `MADEIRA_DXGI_BUDGET_EVENTS=1`, `patch-dxgi-budget-events.py` registers and sets the event at once, as 41cb137 does. |
| f0f9000 (`simd_ballot` intrinsic name) | The pinned airconv has no SIMD ballot. |
| The other October to December fixes | They do not apply to the patched tree as they are (airconv tessellation and geometry, winemetal leaks, d3d11 shared textures, swap chain formats), or they are D3D12, warnings, or a build with `DXMT_NO_PRIVATE_API`. |

## Limits
- Nothing here was tried on a device. These are upstream's fixes for games upstream tested on macOS.
- The host check applies the whole chain and verifies that each fix's code is in place. It does not compile DXMT, because the
  native library needs the macOS SDK and DXMT's LLVM. An i686 syntax pass of the changed d3d11 files showed the same environment
  errors before and after the port, and no new ones. The IPA build is the first full compile.
- The fork's base is inferred from file contents, not recorded. A fix that matches by text but relies on a refactor in between
  would fail to compile in the IPA build. The DXMT build would then fail and name it.
