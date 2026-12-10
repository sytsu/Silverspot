// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-07): Direct3D 12 pipelines written down while a game plays, compiled again when it is prepared (roadmap S6).
//
// With pso-manifest = 1 (or experimental-speed = 1) and the pipeline archive on (pso-archive, which this turns on unless bcd.cfg
// says 0), winemetal writes every render and compute pipeline a game creates into a manifest next to the archive's chunks, with the
// shaders those pipelines use (tools/patch-winemetal-pso-manifest.py; Application Support/Silverspot/PipelineManifests.txt says
// which game's folder each manifest belongs to). Prepare (SilverspotPrepare.swift) first hands each of the game's manifests to
// silverspot_pso_rebuild, which compiles every pipeline not in a chunk this Metal reads into new chunks, on utility threads, one
// archive per thread. After an iOS or GPU update (SilverspotRewarm.swift) the old chunks are unreadable; when the game was prepared
// before and every pipeline came back, that is all Prepare does: the code translated before is still valid. Otherwise the game
// starts afterwards as Prepare always did. Not tried on a device yet: docs/silverspot/pipeline-manifest.md.
//
// Log tag: [pso-manifest] (the rebuild's own line comes from winemetal).

import Foundation

enum SilverspotPipelineRebuild {
    static let key = "pso-manifest"

    /// pso-manifest: "1" on, "0" off, otherwise on with fast-starts (the default; SilverspotFastStart.swift) or experimental-speed = 1,
    /// and off for a game whose start with the caches went wrong.
    static var enabled: Bool {
        switch MadeiraConfig.get(key) {
        case "1"?: return true
        case "0"?: return false
        default: return SilverspotTranslationCache.cachesByDefault
        }
    }

    /// SilverspotDefaults: the engine's lines. The manifest lives next to the pipeline archive, so that comes on too, unless bcd.cfg
    /// turned it off or Settings already did.
    static func linesAtStart() -> [(String, String)] {
        guard enabled else { return [] }
        var out = [("pso-manifest", "1")]
        if !SilverspotTranslationCache.psoArchive, MadeiraConfig.get("pso-archive") != "0" { out.append(("pso-archive", "1")) }
        return out
    }

    static var indexFile: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/PipelineManifests.txt")
    }

    /// A Windows folder as BCD_GAME_FOLDER carries it, compared without case or a trailing separator.
    static func normalized(_ folder: String) -> String {
        var s = folder.replacingOccurrences(of: "/", with: "\\").lowercased()
        while s.hasSuffix("\\") { s.removeLast() }
        return s
    }

    /// The manifest folders an index lists for a game folder, each once, in the order first written.
    static func folders(in index: String, gameFolder: String) -> [String] {
        let want = normalized(gameFolder)
        guard !want.isEmpty else { return [] }
        var out: [String] = []
        for line in index.split(whereSeparator: \.isNewline) {
            let parts = line.split(separator: "\t", maxSplits: 1, omittingEmptySubsequences: false)
            guard parts.count == 2, normalized(String(parts[0])) == want else { continue }
            let dir = String(parts[1])
            if !dir.isEmpty, !out.contains(dir) { out.append(dir) }
        }
        return out
    }

    /// The game's manifest folders that still hold a manifest.
    @MainActor static func folders(for game: BCDGame) -> [String] {
        guard case .steam(let appID)? = BCDLiveID.parse(game.id),
              let installed = SteamGamesModel.shared.games.first(where: { $0.id == appID }),
              let url = indexFile, let text = try? String(contentsOf: url, encoding: .utf8) else { return [] }
        return folders(in: text, gameFolder: installed.windowsInstallPath)
            .filter { FileManager.default.fileExists(atPath: $0 + "/manifest.ssm") }
    }

    struct Outcome {
        var folders = 0
        var total: Int64 = 0, built: Int64 = 0, found: Int64 = 0, failed: Int64 = 0, skipped: Int64 = 0
        var refused: [String] = []
        var stopped = false
        var pairs: Pairs?   // roadmap S4, when pso-pairs is not 0
        var seconds: TimeInterval = 0

        /// Every recorded pipeline is in a chunk this Metal reads now.
        var complete: Bool { !stopped && refused.isEmpty && total > 0 && built + found == total }

        var summary: String {
            var s = "\(total) in \(folders) manifest(s): \(built) compiled, \(found) already saved, \(failed) failed, \(skipped) skipped"
            if !refused.isEmpty { s += "; " + refused.joined(separator: ", ") }
            if stopped { s += "; stopped" }
            return s + " (\(Int(seconds.rounded())) s)"
        }
    }

    @MainActor private(set) static var running = false
    nonisolated(unsafe) private static var status: UnsafeMutablePointer<silverspot_pso_status>?
    @MainActor private static var timer: Timer?

    /// What a refusal of silverspot_pso_rebuild means.
    static func refusal(_ code: Int32) -> String {
        switch code {
        case -1: return "no readable manifest"
        case -2: return "a manifest from another engine build (it starts again on the next play)"
        case -3: return "no Metal device"
        case -5: return "remote Metal"
        default: return "error \(code)"
        }
    }

    /// Worker threads: one archive each (several threads on one serializer have crashed Metal's compiler). The performance cores but
    /// one, two to four.
    static var workers: Int32 {
        var cores: Int32 = 0
        var size = MemoryLayout<Int32>.size
        if sysctlbyname("hw.perflevel0.physicalcpu", &cores, &size, nil, 0) != 0 || cores <= 0 { cores = 2 }
        return min(4, max(2, cores - 1))
    }

    /// Rebuilds the folders' pipelines on a utility thread; progress (done, total of the folder being rebuilt) every second, then done.
    @MainActor static func start(folders: [String], progress: @escaping (Int64, Int64) -> Void, done: @escaping (Outcome) -> Void) {
        guard !running else { return }
        running = true
        let st = UnsafeMutablePointer<silverspot_pso_status>.allocate(capacity: 1)
        st.initialize(to: silverspot_pso_status())
        st.pointee.workers = workers
        status = st
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
            MainActor.assumeIsolated {
                guard let st = status else { return }
                progress(st.pointee.done, st.pointee.total)
            }
        }
        let started = Date()
        DispatchQueue.global(qos: .utility).async {
            var outcome = Outcome()
            for dir in folders {
                if st.pointee.cancel != 0 { break }
                let code = dir.withCString { silverspot_pso_rebuild($0, st) }
                outcome.folders += 1
                if code < 0 { outcome.refused.append(refusal(code)); continue }
                outcome.total += st.pointee.total
                outcome.built += st.pointee.built
                outcome.found += st.pointee.found
                outcome.failed += st.pointee.failed
                outcome.skipped += st.pointee.skipped
                if countsPairs, st.pointee.cancel == 0, let found = Pairs.count(dir) { outcome.pairs = (outcome.pairs ?? Pairs()) + found }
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
                    done(finished)
                }
            }
        }
    }

    // MARK: - Roadmap S4: render pipelines that share their shaders

    /// pso-pairs: "0" turns the count off. Otherwise Prepare, after the rebuild, counts how many of the manifest's render pipelines
    /// share their vertex and fragment functions and differ only in output state (colour formats, write masks, blending, depth and
    /// stencil formats): what Metal 4's unspecialized pipelines (S8) would compile once and specialize cheaply. Read-only; the
    /// [pso-pairs] and [prepare] log lines carry it (docs/silverspot/metal4-unspecialized.md).
    static var countsPairs: Bool { MadeiraConfig.get("pso-pairs") != "0" }

    struct Pairs: Equatable {
        var render: Int64 = 0, pairs: Int64 = 0, compiles: Int64 = 0

        /// The roadmap's gate for S8: at least 30 % of the render pipelines only specialized, over enough pipelines to judge.
        static let goPermille: Int64 = 300
        static let enough: Int64 = 200

        static func + (a: Pairs, b: Pairs) -> Pairs {
            Pairs(render: a.render + b.render, pairs: a.pairs + b.pairs, compiles: a.compiles + b.compiles)
        }

        /// Tenths of a percent of the render pipelines that Metal 4 would specialize instead of compiling.
        var permille: Int64 { render > 0 ? (render - compiles) * 1000 / render : 0 }

        var verdict: String {
            guard render >= Self.enough else { return "too few render pipelines to judge (S8 wants at least \(Self.enough))" }
            return permille >= Self.goPermille ? "S8 go (at least 30 %)" : "S8 no-go (under 30 %)"
        }

        var summary: String {
            "\(render) render pipelines over \(pairs) shader pairs, \(compiles) to compile with the output state left open, "
                + "\(permille / 10).\(permille % 10) % only specialized: " + verdict
        }

        /// One manifest folder's count (silverspot_pso_count_pairs; nil when it has no readable manifest of this engine build).
        static func count(_ dir: String) -> Pairs? {
            var c = silverspot_pso_pairs()
            guard dir.withCString({ silverspot_pso_count_pairs($0, &c) }) == 0 else { return nil }
            return Pairs(render: c.render, pairs: c.pairs, compiles: c.compiles)
        }
    }

    /// Stops between pipelines; what was compiled stays saved. The run's done follows.
    @MainActor static func cancel() {
        status?.pointee.cancel = 1
    }
}
