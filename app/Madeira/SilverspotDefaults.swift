// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): Silverspot's own defaults for engine keys (bcd.cfg's keys, not env lines), in a file the engine reads first.

import Foundation

// build/madeira_cfg.h reads $SILVERSPOT_CFG_DEFAULTS before bcd.cfg and the game's own lines, so a line in either always wins. The
// file (Application Support/Silverspot/defaults.cfg) is written before each game starts (SilverspotFastLoad.apply) from the switches
// Silverspot shows in Settings. Keys only: env.NAME lines are exported by WineProcessBridge from bcd.cfg and are not read here.
enum SilverspotDefaults {
    static var file: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/defaults.cfg")
    }

    /// The lines Silverspot sets now (key, value).
    static func lines() -> [(String, String)] {
        var out: [(String, String)] = []
        // Direct3D 12 pipelines kept in Metal binary archives (brief S1; madeira-d3d12's pso-archive). Off until tried on a device.
        if SilverspotTranslationCache.psoArchive { out.append(("pso-archive", "1")) }
        // Pipelines written down for Prepare to rebuild (roadmap S6; SilverspotPipelineRebuild.swift), with the archive they live next to.
        out += SilverspotPipelineRebuild.linesAtStart()
        // Graphics: Automatic (brief G3; SilverspotGraphicsAuto.swift): the starting game's Direct3D backend. Off without graphics-auto = 1.
        out += SilverspotGraphicsAuto.linesAtStart()
        // The engine classifier (roadmap E1; SilverspotEngineLive.swift): a look at the game's folder in the background when its program is
        // new or changed. Nothing waits for it, and it sets no line.
        SilverspotEngineStore.refreshAtStart()
        // DLSS on MetalFX (brief G1; SilverspotDLSS.swift): the NVIDIA switches for a game with dlss-metalfx = 1, or the spatial fallback line.
        // OptiScaler (brief G2; SilverspotOptiScaler.swift), ahead of DLSS, which it turns on: a game with optiscaler = 1.
        out += SilverspotOptiScaler.linesAtStart()
        out += SilverspotDLSS.linesAtStart()
        return out
    }

    /// Roadmap N2: MADEIRA_DLL_COMPAT as set by experimental-speed (not by an env line), so the next start can take it back.
    private static var dllCompatByUs = false
    /// SILVERSPOT_FEX_IRCACHE_SOURCE as set by fast-starts or experimental-speed, likewise (docs/silverspot/cache-identity.md).
    private static var irSourceByUs = false
    /// SILVERSPOT_FEX_CODEMAP as set by fast-starts or experimental-speed, likewise (roadmap C4c part 1).
    private static var codeMapByUs = false

    /// Writes the file and points the engine at it. Before Wine starts.
    static func apply() {
        SilverspotRewarm.check()   // S3: an iOS update or a new GPU marks every game for re-warming (SilverspotRewarm.swift)
        // Roadmap N2 (build/wineserver/dll_compat.c): experimental-speed = 1 maps the ARM64EC middleware; an env.MADEIRA_DLL_COMPAT line in
        // bcd.cfg or the game's settings, exported after this, wins.
        if dllCompatByUs { unsetenv("MADEIRA_DLL_COMPAT"); dllCompatByUs = false }
        if MadeiraConfig.get("experimental-speed") == "1", getenv("MADEIRA_DLL_COMPAT") == nil {
            setenv("MADEIRA_DLL_COMPAT", "1", 1)
            dllCompatByUs = true
            LogStore.shared.log("[dll-compat] experimental-speed = 1: ARM64EC middleware allowed this start (env.MADEIRA_DLL_COMPAT wins)")
        }
        // Silverspot (2026-12-08): the translation cache's file chosen by the FEX sources' identity, not the build's compile time
        // (tools/silverspot-fex-source-id.py), so an app update that rebuilt the same FEX keeps every game's translated code.
        if irSourceByUs { unsetenv("SILVERSPOT_FEX_IRCACHE_SOURCE"); irSourceByUs = false }
        // Roadmap C4c part 1: recorded code maps for Prepare's ahead-of-time stage (build/silverspot-aot/SilverspotCodeMap.h).
        if codeMapByUs { unsetenv("SILVERSPOT_FEX_CODEMAP"); codeMapByUs = false }
        // Both on with fast-starts (the default; SilverspotFastStart.swift) or experimental-speed = 1.
        if SilverspotTranslationCache.cachesByDefault, getenv("SILVERSPOT_FEX_CODEMAP") == nil {
            setenv("SILVERSPOT_FEX_CODEMAP", "1", 1)
            codeMapByUs = true
        }
        if SilverspotTranslationCache.fastStarts || SilverspotTranslationCache.experimentalSpeed, getenv("SILVERSPOT_FEX_IRCACHE_SOURCE") == nil {
            setenv("SILVERSPOT_FEX_IRCACHE_SOURCE", "1", 1)
            irSourceByUs = true
        }
        guard let file else { return }
        let lines = lines()
        let text = "# Silverspot's defaults (SilverspotDefaults.swift). bcd.cfg and a game's own lines win over these.\n"
            + lines.map { "\($0.0) = \($0.1)\n" }.joined()
        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? text.data(using: .utf8)?.write(to: file, options: .atomic)
        setenv("SILVERSPOT_CFG_DEFAULTS", file.path, 1)
        if !lines.isEmpty { LogStore.shared.log("[defaults] Silverspot: " + lines.map { "\($0.0) = \($0.1)" }.joined(separator: ", ") + " (bcd.cfg wins)") }
    }
}
