// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): games and caches stay out of iCloud and computer backups; saves, the registry and Save Backups stay in.

import Foundation

// iOS backs up Documents and Application Support. Steam installs to Documents/wine/drive_c/Program Files (x86)/Steam/steamapps, so a
// backup could try to copy tens of gigabytes. Every folder below that exists is marked isExcludedFromBackup (its whole tree then
// stays out) at app start and before each game starts, since the mark is lost when a folder is deleted and made again or moved.
// tests/host/check-silverspot-backup.py fails when BCD names an install root this list does not have.
enum SilverspotBackup {
    /// Inside drive C: install roots, download staging and caches. Saves (C:\users\<name>\Documents, Saved Games, AppData\Roaming,
    /// Steam's userdata) and the registry are not here.
    static let driveFolders = [
        "Program Files (x86)/Steam/steamapps",     // Steam's games, its downloads (steamapps/downloading) and their shader caches
        "Program Files (x86)/Steam/depotcache",
        "Program Files (x86)/Steam/package",       // Steam for Windows' own update packages
        "Program Files (x86)/Steam/appcache",
        "Games",                                   // games added from Files
        "bcd-games",
        "bcd-launchers",
        "GOG Games",                               // BCD's other stores (off in Silverspot; earlier installs stay out of backups)
        "Program Files/Epic Games",
        "Program Files/EA Games",
        "itch",
        "ProgramData/Silverspot",                  // the translation cache
    ]
    /// Inside Documents.
    static let documentFolders = ["shadercache", "logs", "capture"]
    /// Inside Application Support: the shader caches, DXMT's (tools/patch-winemetal-cache-home.py) and the launch timelines.
    static let supportFolders = ["Silverspot"]

    static func roots() -> [URL] {
        let fm = FileManager.default
        var out: [URL] = []
        if let c = GameLibrary.driveC {
            out += driveFolders.map { c.appendingPathComponent($0, isDirectory: true) }
            // Every Windows user's Direct3D 12 shader cache (C:\users\<name>\AppData\Local\BCD\ShaderCache).
            let users = c.appendingPathComponent("users", isDirectory: true)
            for name in (try? fm.contentsOfDirectory(atPath: users.path)) ?? [] {
                out.append(users.appendingPathComponent(name).appendingPathComponent("AppData/Local/BCD/ShaderCache", isDirectory: true))
            }
        }
        if let docs = fm.urls(for: .documentDirectory, in: .userDomainMask).first {
            out += documentFolders.map { docs.appendingPathComponent($0, isDirectory: true) }
        }
        if let support = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first {
            out += supportFolders.map { support.appendingPathComponent($0, isDirectory: true) }
        }
        return out.filter { fm.fileExists(atPath: $0.path) }
    }

    /// Marks every root that exists. Off the main thread; a few resource-value calls.
    static func apply() {
        DispatchQueue.global(qos: .utility).async {
            var marked = 0, failed = 0
            for root in roots() {
                var url = root
                if (try? url.resourceValues(forKeys: [.isExcludedFromBackupKey]))?.isExcludedFromBackup == true { continue }
                var values = URLResourceValues()
                values.isExcludedFromBackup = true
                if (try? url.setResourceValues(values)) != nil { marked += 1 } else { failed += 1 }
            }
            if marked > 0 || failed > 0 {
                LogStore.shared.log("[backup] Silverspot: \(marked) game and cache folder(s) kept out of backups" + (failed > 0 ? ", \(failed) could not be marked" : ""))
            }
        }
    }
}
