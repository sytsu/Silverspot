// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-07): a game's Direct3D 10 and 11 shaders converted before its first start (roadmap S7).
//
// With shader-scavenge = 1 (or experimental-speed = 1), Prepare (SilverspotPrepare.swift) first hands the game's install folder
// to silverspot_shader_scavenge (winemetal, tools/patch-winemetal-shader-scavenge.py). It finds the shader programs in the
// game's files (loose files, Unity bundles and serialized files, Unreal ShaderArchives), converts each with airconv exactly as
// DXMT would and stores the results in DXMT's own shader cache, under each name the game's program may run as
// (Application Support/Silverspot/DXMTCache/dxmt/<program>/shaders_<Metal version>.db). The game's first start then finds them
// there instead of converting them while it loads. CPU only. 64-bit games look in that folder too while this is on
// (env.SILVERSPOT_DXMT_CACHE_64, SilverspotFastLoad.swift). Which files were looked at is remembered, so a stopped run goes on
// where it stopped. Not tried on a device yet: docs/silverspot/shader-scavenger.md.
//
// Log tag: [shader-scavenge] (the summary line comes from winemetal).

import Compression
import Foundation
import Metal

enum SilverspotShaderScavenge {
    static let key = "shader-scavenge"

    /// shader-scavenge: "1" on, "0" off, otherwise on with fast-starts (the default; SilverspotFastStart.swift) or experimental-speed = 1,
    /// and off for a game whose start with the caches went wrong.
    static var enabled: Bool {
        switch MadeiraConfig.get(key) {
        case "1"?: return true
        case "0"?: return false
        default: return SilverspotTranslationCache.cachesByDefault
        }
    }

    /// The Metal version DXMT's device converts for (dxmt_device.cpp): 3.2 on an Apple7 GPU (A14 and later), 3.1 otherwise.
    static var metalVersion: UInt32 {
        MTLCreateSystemDefaultDevice()?.supportsFamily(.apple7) == true ? 320 : 310
    }

    /// One game's run: its install folder, the databases (one per program name) and the state file.
    struct Job {
        var folder: URL
        var programs: [String]
        var databases: [String]
        var state: String
        var metal: UInt32
    }

    /// Names a game's process may have: DXMT's folder is the running program's file name. Unreal's -Shipping programs first,
    /// then names DXMT has a folder for already, then programs at the top of the install folder, then the rest; helpers left out;
    /// four at most.
    static func programNames(_ relative: [String], known: Set<String>) -> [String] {
        let helpers = ["unins", "crash", "setup", "redist", "report", "helper", "vc_", "dxsetup", "easyanticheat", "battleye",
                       "prereq", "dotnet", "directx", "uninstall", "updater", "launcherhelper", "cefprocess", "webhelper"]
        var ranked: [(rank: Int, depth: Int, name: String)] = []
        for path in relative {
            let name = (path as NSString).lastPathComponent
            let lower = name.lowercased()
            guard lower.hasSuffix(".exe"), !helpers.contains(where: { lower.contains($0) }) else { continue }
            let depth = path.split(separator: "/").count - 1
            let rank = lower.hasSuffix("-shipping.exe") ? 0 : known.contains(name) ? 1 : depth == 0 ? 2 : 3
            ranked.append((rank, depth, name))
        }
        ranked.sort { a, b in a.rank != b.rank ? a.rank < b.rank : a.depth != b.depth ? a.depth < b.depth : a.name < b.name }
        var out: [String] = []
        for entry in ranked where !out.contains(entry.name) && out.count < 4 { out.append(entry.name) }
        return out
    }

    /// The game's install folder, from Steam's install record.
    @MainActor static func installFolder(for game: BCDGame) -> URL? {
        guard case .steam(let appID)? = BCDLiveID.parse(game.id),
              let installed = SteamGamesModel.shared.games.first(where: { $0.id == appID }), installed.installed else { return nil }
        return MadeiraDock.drive.appendingPathComponent(installed.library + "/common/" + installed.installDir, isDirectory: true)
    }

    /// Works out the run (it walks the folder for programs, so off the main thread). Nil when there is nothing to do it for.
    static func job(folder: URL, gameID: String) -> Job? {
        guard let cache = SilverspotCaches.dxmt,
              FileManager.default.fileExists(atPath: folder.path) else { return nil }
        let known = Set((try? FileManager.default.contentsOfDirectory(atPath: cache.path)) ?? [])
        let programs = programNames(SteamDirectStart.programs(in: folder), known: known)
        guard !programs.isEmpty else { return nil }
        let metal = metalVersion
        let databases = programs.map { cache.appendingPathComponent($0, isDirectory: true).appendingPathComponent("shaders_\(metal).db").path }
        // A new build or another set of programs looks at every file again (what is in the databases already is not converted again).
        let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "0"
        let tag = stableTag(programs.joined(separator: "|") + "|" + build)
        let safeID = gameID.map { $0.isLetter || $0.isNumber ? $0 : "-" }
        let state = SilverspotCaches.support?.appendingPathComponent("Silverspot/ShaderScavenge/\(String(safeID))-\(metal)-\(tag).txt").path ?? ""
        return Job(folder: folder, programs: programs, databases: databases, state: state, metal: metal)
    }

    /// FNV-1a of a string, in hex: the same in every run of the app (String.hashValue is not).
    static func stableTag(_ s: String) -> String {
        var h: UInt64 = 0xcbf29ce484222325
        for b in s.utf8 { h = (h ^ UInt64(b)) &* 0x100000001b3 }
        return String(h, radix: 16)
    }

    struct Outcome {
        var files: Int64 = 0, found: Int64 = 0, converted: Int64 = 0, cached: Int64 = 0, failed: Int64 = 0
        var skipped: Int64 = 0, other: Int64 = 0
        var refused: String?
        var stopped = false
        var seconds: TimeInterval = 0

        var summary: String {
            if let refused { return "not converted: " + refused }
            var s = "\(found) programs in \(files) files: \(converted) variants converted, \(cached) already in DXMT's cache, " +
                "\(failed) failed, \(other) left to the game, \(skipped) blobs skipped"
            if stopped { s += "; stopped" }
            return s + " (\(Int(seconds.rounded())) s)"
        }
    }

    @MainActor private(set) static var running = false
    nonisolated(unsafe) private static var status: UnsafeMutablePointer<silverspot_shader_status>?
    @MainActor private static var timer: Timer?

    static func refusal(_ code: Int32) -> String {
        switch code {
        case -1: return "the install folder is not there"
        case -2: return "DXMT's cache databases could not be opened"
        case -4: return "an unknown Metal version"
        default: return "error \(code)"
        }
    }

    /// Worker threads: the performance cores but one, two to three (each conversion holds an LLVM context).
    static var workers: Int32 {
        var cores: Int32 = 0
        var size = MemoryLayout<Int32>.size
        if sysctlbyname("hw.perflevel0.physicalcpu", &cores, &size, nil, 0) != 0 || cores <= 0 { cores = 2 }
        return min(3, max(2, cores - 1))
    }

    /// zlib (Unreal): Compression's ZLIB is raw deflate, so the two-byte header is skipped.
    nonisolated(unsafe) private static let zlib: @convention(c) (UnsafePointer<UInt8>?, Int, UnsafeMutablePointer<UInt8>?, Int) -> Int = { src, sn, dst, dn in
        guard let src, let dst, sn > 2, src[0] & 0x0f == 8, src[1] & 0x20 == 0 else { return -1 }
        let got = compression_decode_buffer(dst, dn, src + 2, sn - 2, nil, COMPRESSION_ZLIB)
        return got == dn ? got : -1
    }

    /// Unity's LZMA: five property bytes, then the raw stream (lzma_shim, as Steam's VZip chunks).
    nonisolated(unsafe) private static let lzma: @convention(c) (UnsafePointer<UInt8>?, Int, UnsafeMutablePointer<UInt8>?, Int) -> Int = { src, sn, dst, dn in
        guard let src, let dst, sn > 5 else { return -1 }
        var produced = 0
        return lzma_shim_decode(src, 5, src + 5, sn - 5, dst, dn, &produced) == 0 && produced == dn ? dn : -1
    }

    /// Converts a game's shaders on a utility thread; progress (programs converted, files looked at, files) every second, then
    /// done. The job is worked out on that thread too; done gets nil when there was nothing to do.
    @MainActor static func start(folder: URL, gameID: String, progress: @escaping @MainActor (Int64, Int64, Int64) -> Void,
                                 done: @escaping @MainActor (Job?, Outcome) -> Void) {
        guard !running else { return }
        running = true
        let st = UnsafeMutablePointer<silverspot_shader_status>.allocate(capacity: 1)
        st.initialize(to: silverspot_shader_status())
        st.pointee.workers = workers
        status = st
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
            MainActor.assumeIsolated {
                guard let st = status else { return }
                progress(st.pointee.converted, st.pointee.files_done, st.pointee.files_total)
            }
        }
        let started = Date()
        DispatchQueue.global(qos: .utility).async {
            let job = Self.job(folder: folder, gameID: gameID)
            var outcome = Outcome()
            if let job, st.pointee.cancel == 0 {
                var codecs = silverspot_shader_codecs()
                codecs.zlib = zlib
                codecs.lzma = lzma
                let code = job.databases.joined(separator: "\n").withCString { dbs in
                    job.folder.path.withCString { dir in
                        job.state.withCString { state in silverspot_shader_scavenge(dir, dbs, job.metal, state, &codecs, st) }
                    }
                }
                if code < 0 { outcome.refused = refusal(code) }
                outcome.files = st.pointee.files_done
                outcome.found = st.pointee.found
                outcome.converted = st.pointee.converted
                outcome.cached = st.pointee.cached
                outcome.failed = st.pointee.failed
                outcome.skipped = st.pointee.skipped
                outcome.other = st.pointee.other
            }
            outcome.stopped = st.pointee.cancel != 0
            outcome.seconds = Date().timeIntervalSince(started)
            let finished = outcome
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    timer?.invalidate()
                    timer = nil
                    status = nil
                    st.deinitialize(count: 1)
                    st.deallocate()
                    running = false
                    done(job, finished)
                }
            }
        }
    }

    /// Stops between files (conversions under way finish); what was converted stays. The run's done follows.
    @MainActor static func cancel() {
        status?.pointee.cancel = 1
    }
}
