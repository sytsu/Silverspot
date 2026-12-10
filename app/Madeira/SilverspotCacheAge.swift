// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): translation cache files that no start uses any more are removed after a while.

import Foundation

/// The translation cache (build/fex-ircache/SilverspotIRCache.cpp) writes one file per FEX build and option set in
/// C:\ProgramData\Silverspot\TranslationCache (x64-<bucket>.ssir, x86-<bucket>.ssir), and nothing ever removed one. Each start's
/// "[ircache] ... on:" line names the bucket it opened. A file whose bucket no start has used for 30 days is removed. Beyond 2 GB in
/// all, the least recently used files go too, but never one used in the last day. This runs before a game starts, while no FEX has
/// a file open. It is on unless translation-cache-age = 0 or fast-starts = 0 (then only with experimental-speed = 1). Removing a file costs speed only: the next
/// start that needs its bucket translates again.
enum SilverspotCacheAge {
    static let key = "silverspot.ircache.lastUsed"
    static let maxAge: Double = 30 * 86_400
    static let recent: Double = 86_400
    static let capBytes: Int64 = 2 << 30

    // MARK: Pure

    /// The bucket an "[ircache] silverspot-ircache-v1 on: ... bucket <16 hex>" line names.
    static func bucket(line raw: String) -> String? {
        guard raw.contains("[ircache] silverspot-ircache-v1 on:"), let r = raw.range(of: "bucket ") else { return nil }
        let hex = raw[r.upperBound...].prefix(16)
        return hex.count == 16 && hex.allSatisfy(\.isHexDigit) ? hex.lowercased() : nil
    }

    /// The bucket of a cache file's name ("x64-0123456789abcdef.ssir"), or nil for any other file.
    static func bucket(file name: String) -> String? {
        guard name.hasSuffix(".ssir"), name.hasPrefix("x64-") || name.hasPrefix("x86-") else { return nil }
        let hex = name.dropFirst(4).dropLast(5)
        return hex.count == 16 && hex.allSatisfy(\.isHexDigit) ? hex.lowercased() : nil
    }

    struct Plan: Equatable {
        var remove: [String]
        var lastUsed: [String: Double]
        var freed: Int64
    }

    /// Which files go. A bucket seen for the first time counts as used now, so files from before this existed get their 30 days.
    /// Buckets with no file left are forgotten.
    static func plan(files: [(name: String, bytes: Int64)], lastUsed: [String: Double], now: Double,
                     maxAge: Double = maxAge, recent: Double = recent, cap: Int64 = capBytes) -> Plan {
        var used: [String: Double] = [:]
        var keep: [(name: String, bytes: Int64, used: Double)] = []
        var remove: [String] = []
        var freed: Int64 = 0
        for f in files {
            guard let b = bucket(file: f.name) else { continue }
            let t = lastUsed[b] ?? now
            used[b] = max(used[b] ?? 0, t)
            if now - t > maxAge {
                remove.append(f.name)
                freed += f.bytes
            } else {
                keep.append((f.name, f.bytes, t))
            }
        }
        var total = keep.reduce(Int64(0)) { $0 + $1.bytes }
        for f in keep.sorted(by: { $0.used != $1.used ? $0.used < $1.used : $0.name < $1.name }) where total > cap {
            if now - f.used <= recent { break }
            remove.append(f.name)
            freed += f.bytes
            total -= f.bytes
        }
        let removed = Set(remove)
        let left = Set(files.filter { !removed.contains($0.name) }.compactMap { bucket(file: $0.name) })
        return Plan(remove: remove.sorted(), lastUsed: used.filter { left.contains($0.key) }, freed: freed)
    }

    /// translation-cache-age: "1" on, "0" off, anything else follows fast-starts (the default) or experimental-speed.
    static func enabled(setting: String?, experimentalSpeed: Bool) -> Bool {
        switch setting {
        case "1": return true
        case "0": return false
        default: return experimentalSpeed
        }
    }

    // MARK: The app

    #if !BCD_PREVIEW
    /// LogStore.handleRawLine: a start opened this bucket.
    static func line(_ raw: String) {
        guard raw.contains("[ircache]"), let b = bucket(line: raw) else { return }
        var used = UserDefaults.standard.dictionary(forKey: key) as? [String: Double] ?? [:]
        used[b] = Date().timeIntervalSince1970
        UserDefaults.standard.set(used, forKey: key)
    }

    /// SilverspotFastLoad.apply, before Wine starts.
    static func pruneAtStart() {
        // Silverspot (2026-12-10): on with fast-starts too (the default; SilverspotFastStart.swift), since more is kept now.
        guard enabled(setting: MadeiraConfig.get("translation-cache-age"),
                      experimentalSpeed: SilverspotTranslationCache.fastStarts || SilverspotTranslationCache.experimentalSpeed),
              let folder = SilverspotFastLoad.translationCacheFolder,
              let urls = try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.fileSizeKey]) else { return }
        let files = urls.map { (name: $0.lastPathComponent, bytes: Int64((try? $0.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0)) }
        let p = plan(files: files, lastUsed: UserDefaults.standard.dictionary(forKey: key) as? [String: Double] ?? [:],
                     now: Date().timeIntervalSince1970)
        var removed = 0
        for name in p.remove where (try? FileManager.default.removeItem(at: folder.appendingPathComponent(name))) != nil { removed += 1 }
        // A removed file's check files (SILVERSPOT_FEX_NATIVECACHE=auto: "<file's name>-<game>.ssnt" and ".ssnd") go with it.
        for stem in p.remove.map({ String($0.dropLast(5)) }) {
            for f in files where f.name.hasPrefix(stem) && (f.name.hasSuffix(".ssnt") || f.name.hasSuffix(".ssnd")) {
                try? FileManager.default.removeItem(at: folder.appendingPathComponent(f.name))
            }
        }
        UserDefaults.standard.set(p.lastUsed, forKey: key)
        if removed > 0 {
            LogStore.shared.log("[ircache-age] removed \(removed) translation cache file(s), \(p.freed / 1_048_576) MB, "
                                + "that no start used for 30 days or beyond 2 GB (translation-cache-age = 0 keeps them)")
        }
    }
    #endif
}
