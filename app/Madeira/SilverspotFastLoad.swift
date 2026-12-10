// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-11-29): faster loading by default.

import Foundation

// Switches BCD ships off that make games load faster, turned on by Silverspot before Wine starts. A line in bcd.cfg, or a game's own
// config, still wins: WineProcessBridge exports those after this, over it (env.MADEIRA_DIRCACHE = 0 turns this one off again).
//
// - MADEIRA_DIRCACHE: a file name that does not match in its exact case is looked up in a remembered copy of its directory
//   instead of a volume query and a directory read each time. BCD's file lookup census shows games spending up to 95 % of a
//   ten-second loading window in such lookups (Source-engine games and many others probe thousands of absent paths). A listing
//   is trusted for 1 s while Wine created, renamed or deleted nothing, then one check of the directory decides.
// - MADEIRA_SRV_FGETPATH (2026-12-01): the Wine server names a file it has just opened from its descriptor (one call) instead of
//   realpath, which checks the path one folder at a time (~0.5 ms a file on the device). The same path; realpath stays the fallback.
// - MESA_SHADER_CACHE_DIR (2026-12-01): KosmicKrisp's and Zink's compiled shaders and pipelines go to Application Support, which iOS
//   keeps, instead of Library/Caches, which iOS empties when storage runs low (every shader is then compiled again, mid-game, as
//   stutter). 1 GB at most; Settings > Storage can delete it. Not backed up.
enum SilverspotFastLoad {
    static let defaults: [(name: String, value: String)] = [("MADEIRA_DIRCACHE", "1"), ("MADEIRA_SRV_FGETPATH", "1")]

    /// Silverspot (2026-12-08): the translation cache's and DXMT's 64-bit cache variables as set here (not by an env line).
    /// Silverspot's process keeps its environment from one game to the next, so a start after the switch went off takes them back;
    /// before, turning either off in Settings held only from the app's next launch.
    private static var irCacheByUs = false
    private static var dxmt64ByUs = false

    /// Before the Wine server starts (ContentView's launch worker). Never replaces a value already set.
    static func apply() {
        SilverspotLaunchTimeline.phase("environment")   // the launch timeline (SilverspotLaunchTimeline.swift)
        SilverspotFastStart.applyAtStart()   // faster starts by default, a game that fell back starts plain (SilverspotFastStart.swift); before the cache switches below
        silverspot_stats_publish()   // M1: the engine finds the start's shared counters through SILVERSPOT_STATS (SilverspotStats.c)
        for item in defaults where getenv(item.name) == nil {
            setenv(item.name, item.value, 0)
            LogStore.shared.log("[fast-load] Silverspot: \(item.name)=\(item.value) (bcd.cfg env.\(item.name) = 0 turns it off)")
        }
        SilverspotCacheAge.pruneAtStart()   // translation cache files no start used for 30 days, or beyond 2 GB (SilverspotCacheAge.swift)
        // The translation cache (tools/patch-fex-ios-ircache.py): FEX keeps each translated block in C:\ProgramData\Silverspot\
        // TranslationCache, so a game started again skips translating the code it ran before.
        if irCacheByUs { unsetenv(SilverspotTranslationCache.env); irCacheByUs = false }
        if SilverspotTranslationCache.on, getenv(SilverspotTranslationCache.env) == nil {
            if let folder = translationCacheFolder {   // FEX makes only the last folder of the path
                try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            }
            setenv(SilverspotTranslationCache.env, SilverspotTranslationCache.windowsPath, 0)
            irCacheByUs = true
            LogStore.shared.log("[fast-load] Silverspot: translation cache on (\(SilverspotTranslationCache.windowsPath))")
        }
        if getenv("MESA_SHADER_CACHE_DIR") == nil, let folder = shaderCacheFolder {
            var url = folder
            try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try? url.setResourceValues(values)
            setenv("MESA_SHADER_CACHE_DIR", folder.path, 0)
            setenv("MESA_SHADER_CACHE_MAX_SIZE", "1G", 0)
            LogStore.shared.log("[fast-load] Silverspot: Vulkan and OpenGL shader cache kept in \(folder.path) (1 GB)")
        }
        moveDXMTCache()
        // 64-bit Direct3D 9 to 11 games keep DXMT's shaders in the same folder (tools/patch-winemetal-cache-home.py), from Settings ›
        // Storage › Faster starts. Off until tried on a device; bcd.cfg env.SILVERSPOT_DXMT_CACHE_64 wins.
        // The shader scavenger (roadmap S7, SilverspotShaderScavenge.swift) writes there for 64-bit games too, so it turns this on.
        if dxmt64ByUs { unsetenv("SILVERSPOT_DXMT_CACHE_64"); dxmt64ByUs = false }
        if SilverspotTranslationCache.dxmt64 || SilverspotShaderScavenge.enabled, getenv("SILVERSPOT_DXMT_CACHE_64") == nil {
            setenv("SILVERSPOT_DXMT_CACHE_64", "1", 0)
            dxmt64ByUs = true
        }
        SilverspotBackup.apply()   // games and caches out of backups (SilverspotBackup.swift)
        SilverspotDefaults.apply()   // Silverspot's defaults for engine keys (SilverspotDefaults.swift)
        SilverspotDLLCompat.applyAtStart()   // a game whose start with the ARM64EC middleware went wrong keeps its own copies (SilverspotDLLCompat.swift, roadmap N2)
        SilverspotSkipIntro.applyAtStart()   // intro videos skipped (SilverspotSkipIntro.swift)
        SilverspotGodotLane.applyAtStart()   // a Godot game on Godot's own ARM64 build (SilverspotGodotLane.swift, roadmap N7)
        SilverspotDotnetLane.applyAtStart()   // a .NET 5+ game on Microsoft's ARM64 runtime (SilverspotDotnetLane.swift, roadmap N4)
        SilverspotArm64Build.applyAtStart()   // a game's own Windows ARM64 build from Steam (SilverspotArm64Build.swift, roadmap N3)
        SilverspotAsyncPipelines.applyAtStart()   // opt-in: draws skipped while their pipeline compiles (SilverspotAsyncPipelines.swift, roadmap S9)
    }

    /// DXMT's caches were in Library/Caches/dxmt, which iOS empties when storage runs low: moved once to Application Support/Silverspot/
    /// DXMTCache/dxmt (where the patched winemetal looks now), unless that folder exists already.
    static func moveDXMTCache() {
        let fm = FileManager.default
        guard let old = fm.urls(for: .cachesDirectory, in: .userDomainMask).first?.appendingPathComponent("dxmt", isDirectory: true),
              let new = SilverspotCaches.dxmt, fm.fileExists(atPath: old.path), !fm.fileExists(atPath: new.path) else { return }
        try? fm.createDirectory(at: new.deletingLastPathComponent(), withIntermediateDirectories: true)
        do {
            try fm.moveItem(at: old, to: new)
            LogStore.shared.log("[fast-load] Silverspot: DXMT's shader cache moved from Library/Caches to \(new.path)")
        } catch {
            LogStore.shared.log("[fast-load] Silverspot: DXMT's shader cache stays in Library/Caches (\(error.localizedDescription))")
        }
    }

    /// Where KosmicKrisp and Zink keep compiled shaders (MESA_SHADER_CACHE_DIR).
    static var shaderCacheFolder: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/ShaderCache", isDirectory: true)
    }

    /// The folder on this device: drive C: of the Windows prefix.
    static var translationCacheFolder: URL? {
        GameLibrary.driveC?.appendingPathComponent("ProgramData/Silverspot/TranslationCache", isDirectory: true)
    }
}
