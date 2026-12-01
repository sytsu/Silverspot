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
enum SilverspotFastLoad {
    static let defaults: [(name: String, value: String)] = [("MADEIRA_DIRCACHE", "1"), ("MADEIRA_SRV_FGETPATH", "1")]

    /// Before the Wine server starts (ContentView's launch worker). Never replaces a value already set.
    static func apply() {
        for item in defaults where getenv(item.name) == nil {
            setenv(item.name, item.value, 0)
            LogStore.shared.log("[fast-load] Silverspot: \(item.name)=\(item.value) (bcd.cfg env.\(item.name) = 0 turns it off)")
        }
        // The translation cache (tools/patch-fex-ios-ircache.py): FEX keeps each translated block in C:\ProgramData\Silverspot\
        // TranslationCache, so a game started again skips translating the code it ran before.
        if SilverspotTranslationCache.on, getenv(SilverspotTranslationCache.env) == nil {
            if let folder = translationCacheFolder {   // FEX makes only the last folder of the path
                try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            }
            setenv(SilverspotTranslationCache.env, SilverspotTranslationCache.windowsPath, 0)
            LogStore.shared.log("[fast-load] Silverspot: translation cache on (\(SilverspotTranslationCache.windowsPath))")
        }
    }

    /// The folder on this device: drive C: of the Windows prefix.
    static var translationCacheFolder: URL? {
        GameLibrary.driveC?.appendingPathComponent("ProgramData/Silverspot/TranslationCache", isDirectory: true)
    }
}
