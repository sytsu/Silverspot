<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-04) -->
# Shader and pipeline caches (brief S1, S2)

## Where each cache lives now

| Cache | Folder | Backups | Notes |
| --- | --- | --- | --- |
| DXMT converted shaders (Direct3D 9 to 11) | Application Support/Silverspot/DXMTCache/dxmt/<exe>/shaders_*.db | excluded | `tools/patch-winemetal-cache-home.py`; was Library/Caches/dxmt, moved once |
| Metal's pipeline cache for DXMT (MTLSetShaderCachePath) | the same folder | excluded | same `resolve_cache_dir` |
| Mesa (KosmicKrisp, Zink) | Application Support/Silverspot/ShaderCache | excluded | `MESA_SHADER_CACHE_DIR`, 1 GB; `opengl_ios.c` uses it when set |
| madeira-d3d12 converted shaders | Documents/shadercache | excluded | the converter's unix side; left in place |
| madeira-d3d12 DXIL / pipeline archive | C:\users\<name>\AppData\Local\BCD\ShaderCache | excluded | reached by a Windows path, so it stays in drive C |
| FEX translation cache | C:\ProgramData\Silverspot\TranslationCache | excluded | reached by a Windows path |

`SilverspotBackup.swift` marks every folder above, the Steam install root and download staging at app start and before each game.

## Findings

- **64-bit DXMT callers.** BCD's `cache.c` sends only 32-bit (WoW64) callers to the app's Caches folder; 64-bit callers keep
  Darwin's user cache lookup (`confstr(_CS_DARWIN_USER_CACHE_DIR)`), which BCD's own comment says is not available in the iOS
  sandbox. If that holds on a device, 64-bit Direct3D 11 games keep no DXMT shader cache and compile every shader on every start.
  `env.SILVERSPOT_DXMT_CACHE_64 = 1` (Settings › Storage › Faster starts) gives them the Application Support folder. To check on a
  device: start a 64-bit Direct3D 11 game twice and compare the `[launch-timeline]` lines' `pipelines` and `pipeline-s`, with the switch
  off and on.
- **DXMT v0.71's caches (S1 step 3).** BCD's DXMT (`bcd-dxmt`, branch `ios-port`) already has both: the converted-shader cache
  (`src/dxmt/dxmt_shader_cache.cpp`, `CacheReader`/`CacheWriter` in `winemetal/unix/cache.c`) and Metal's pipeline cache through
  `MTLSetShaderCachePath`. Nothing to port; the gap was where they were kept.
- **Pipeline archive (S1).** `pso-archive` stays off by default: it is not tried on a device. Settings › Storage › Faster starts ›
  "Keep compiled Direct3D 12 pipelines" turns it on through Silverspot's defaults file (`SilverspotDefaults.swift`,
  `$SILVERSPOT_CFG_DEFAULTS`, read by `build/madeira_cfg.h` before bcd.cfg). Validation: start GTA V Enhanced or RDR2 twice with it
  off, twice with it on; the second start's `[pso-archive] ... N pipelines found ..., M not` line should show at least 90 % found and
  `[launch-timeline]`'s `pipeline-s` should fall. Then make it the default in `SilverspotDefaults.lines()`. (Device steps and the master switch,
  `experimental-speed`: `cache-switches.md`.)

## After an iOS update (brief S3)

`SilverspotRewarm.swift` compares a stamp (iOS version and build, app build, Metal device) at launch and at each start. An iOS or GPU
change marks every game that has started before; the game page says "Getting ready after the update" and offers Prepare, and a start
that reaches steady frames clears the mark. `rewarm-after-update = 1` prepares the most recently played marked game by itself.

Still to do for the brief's offline rebuild: madeira-d3d12 and DXMT would each keep a pipeline list next to their archives
(descriptors plus the hashes of the AIR libraries they use, both valid across an OS update) and rebuild into a fresh archive on an
`MTL4Compiler` at utility QoS. That is engine work inside the submodules, to be done as build-time patches with a device to test on;
harvest with one serializer per thread (a crash was reported with many threads on one `MTL4PipelineDataSetSerializer`).
