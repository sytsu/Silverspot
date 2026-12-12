// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): the launch timeline. Every start is stamped stage by stage, from Play until the game has loaded.

import Darwin
import Foundation

// Stages, in seconds after Play (LibraryModel.launchStartedAt):
//   environment  SilverspotFastLoad.apply: the launch worker has its JIT pool and has set the environment
//   wineserver   winiosPhase("wineserver-up")
//   wine         winiosPhase("wine-start")
//   steam        a BCD Dock start has left Steam's sign-in (the starting screen's step is past "Signing in")
//   process      Wine's process runs (wine_process_is_running)
//   graphics     the first Metal pipeline is compiled (tools/patch-winemetal-pipeline-count.py): the game has its Direct3D or Vulkan device
//   first-frame  the first present (madeira_get_present_count)
//   loaded       the start of 5 s of presents with no gap over 250 ms (the frame ring, through a reader of its own)
// Counted alongside: Metal pipelines compiled and their time (winemetal, found with dlsym: nothing without the patch), blocks the
// translation cache reused and translated anew ("[ircache]" lines), pipelines found and missed in the Direct3D 12 archive
// ("[pso-archive]" lines), and bytes read from storage (proc_pid_rusage).
// Roadmap M1 (2026-12-06): the shared counters (SilverspotStats.c) add translation time by stage (frontend, IR passes, backend),
// blocks by origin (native cache, IR cache, new), the code buffer's high-water mark and DXMT's shader conversions. After "loaded"
// SilverspotSessionStats.swift watches the rest of the session (slow frames and what overlapped them, pipelines compiled late,
// audio underruns, damaged cache entries) and adds that to the same record when the game closes.
// At the end: one "[launch-timeline]" log line and the last 10 starts of the game in Application Support/Silverspot/Timelines/<game>.json.
// The game page's Faster starts section shows the last one (SilverspotPrepare.swift); the starting screen names the stage.
// Engine-bound (not in the preview app). Costs: a 0.5 s timer while a start is open; a log line is looked at only then.
final class SilverspotLaunchTimeline {
    static let shared = SilverspotLaunchTimeline()
    static let keep = 10
    static let steadyGap = 0.25, steadyFor = 5.0, giveUpAfter = 900.0

    struct Record: Codable, Equatable {
        var game: String
        var title: String
        var date: Date
        /// Stage name → seconds after Play.
        var stages: [String: Double]
        /// Play to "loaded", or to the end when the game never ran steadily.
        var total: Double
        /// loaded, closed or timeout.
        var ended: String
        var pipelines = 0
        var pipelineSeconds = 0.0
        var codeReused: Int?
        var codeNew: Int?
        var archiveFound: Int?
        var archiveMissed: Int?
        var bytesRead: Int64?
        // M1, to "loaded" (or the end): translation and conversion.
        var jitMs: Double?
        var jitFrontendMs: Double?
        var jitPassesMs: Double?
        var jitBackendMs: Double?
        var blocksNativeHit: Int?
        var blocksIRHit: Int?
        var blocksNew: Int?
        var jitRegionBytes: Int?
        var convertMs: Double?
        var converts: Int?
        // M1, after "loaded" until the game closed (SilverspotSessionStats).
        var sessionSeconds: Double?
        var psoAfterLoaded: Int?
        var slowFrames: Int?
        var slowJIT: Int?
        var slowPSO: Int?
        var slowOther: Int?
        var audioUnderruns: Int?
        // R1 (2026-12-08): the session's median frame, the GPU's busy time per frame, the frame cap (SilverspotAdvice.swift).
        var medianFrameMs: Double?
        var gpuFrameMs: Double?
        var frameCap: Int?
        // Silverspot (2026-12-08): the app build (CFBundleVersion) the start ran on, so readiness can tell a start after an app update.
        var build: String?
    }

    static let order = ["pool", "environment", "wineserver", "wine", "steam", "process", "graphics", "first-frame", "loaded"]

    private let lock = NSLock()
    private var record: Record?
    private var startedAt = Date.distantPast
    private var pending: [(String, Date)] = []
    private var timer: Timer?
    private var reader = bcd_frame_reader()
    private var ring = [UInt64](repeating: 0, count: 1024)
    private var ringZero = 0.0          // Play, on the frame ring's clock (seconds)
    private var lastPresent = 0.0, steadySince = 0.0
    private var bytesAtStart: Int64?
    private var pipelinesAtStart: (UInt64, UInt64) = (0, 0)
    private var statsAtStart = [UInt64](repeating: 0, count: Int(SILVERSPOT_STAT_COUNT))
    /// A log line is looked at only while a start is open (read without the lock: a stale answer costs one line).
    nonisolated(unsafe) private static var listening = false

    // MARK: Stamps

    /// From any thread: a stage reached now (winiosPhase's names are mapped).
    static func phase(_ name: String) {
        let stage: String
        switch name {
        case "pool-ready": stage = "pool"
        case "wineserver-up": stage = "wineserver"
        case "wine-start": stage = "wine"
        case "environment": stage = "environment"
        default: return
        }
        shared.stamp(stage, at: Date())
    }

    private func stamp(_ stage: String, at date: Date) {
        lock.lock(); defer { lock.unlock() }
        guard var r = record else {
            pending.append((stage, date))
            if pending.count > 32 { pending.removeFirst() }
            return
        }
        if r.stages[stage] == nil { r.stages[stage] = max(0, date.timeIntervalSince(startedAt)) }
        record = r
    }

    /// From LogStore, any thread: the counts that only the engine's log says.
    static func line(_ raw: String) {
        guard listening else { return }
        if raw.contains("[ircache]"), let m = match(ircache, raw), m.count == 2 {
            shared.update { $0.codeReused = max($0.codeReused ?? 0, m[0]); $0.codeNew = m[1] }
        } else if raw.contains("[pso-archive]"), let m = match(archive, raw), m.count == 2 {
            shared.update { $0.archiveFound = m[0]; $0.archiveMissed = m[1] }
        }
    }

    private static let ircache = try? NSRegularExpression(pattern: #"\[ircache\] (\d+) blocks from earlier runs reused \((\d+) new"#)
    private static let archive = try? NSRegularExpression(pattern: #"\[pso-archive\] [^:]*: (\d+) pipelines found in the saved chunks, (\d+) not"#)

    private static func match(_ re: NSRegularExpression?, _ s: String) -> [Int]? {
        guard let re, let m = re.firstMatch(in: s, range: NSRange(s.startIndex..., in: s)) else { return nil }
        return (1..<m.numberOfRanges).compactMap { Range(m.range(at: $0), in: s).flatMap { Int(s[$0]) } }
    }

    private func update(_ change: (inout Record) -> Void) {
        lock.lock(); defer { lock.unlock() }
        if var r = record { change(&r); record = r }
    }

    // MARK: A start

    /// The starting screen opened for `game` (BCDSessionLive.startStarting). Main thread.
    func sessionStarted(game: BCDGame?, startedAt: Date) {
        if record != nil { finish("closed") }
        let now = Date()
        lock.lock()
        self.startedAt = startedAt
        var r = Record(game: game?.id ?? "unknown", title: game?.title ?? "", date: startedAt, stages: [:], total: 0, ended: "")
        for (stage, date) in pending where date >= startedAt.addingTimeInterval(-1) && r.stages[stage] == nil {
            r.stages[stage] = max(0, date.timeIntervalSince(startedAt))
        }
        pending.removeAll()
        record = r
        // Silverspot (2026-12-12): the last start that reached its first picture says how long this one should take (stageWords).
        expected = game.flatMap { g in Self.load(g.id).last { $0.stages["first-frame"] != nil } }?.stages["first-frame"]
        lock.unlock()
        reader = bcd_frame_reader_start()
        ringZero = bcd_frame_ticks_to_seconds(bcd_frame_now_ticks()) - now.timeIntervalSince(startedAt)
        lastPresent = 0; steadySince = 0
        bytesAtStart = Self.bytesRead()
        pipelinesAtStart = Self.pipelineStats() ?? (0, 0)
        statsAtStart = Self.stats()
        SilverspotSessionStats.shared.cancel()
        Self.listening = true
        timer?.invalidate()
        let t = Timer(timeInterval: 0.5, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(t, forMode: .common)
        timer = t
        SilverspotReadAhead.shared.begin(game: game?.id)   // L4: read the last start's files ahead, record this one's (on with fast-starts)
        SilverspotCompat.shared.begin(game: game?.id)   // X1: an opt-in report at the session's end (off by default)
    }

    /// The starting screen's step, once a second (BCDSessionLive.startingInfo): a Dock start's sign-in.
    func step(_ step: BCDStartStep) {
        if step == .signingIn { lock.lock(); signingIn = true; lock.unlock() }
        else if signingIn, step != .stopped { stamp("steam", at: Date()) }
    }
    private var signingIn = false

    private func tick() {
        lock.lock(); let open = record; lock.unlock()
        guard let open else { return }
        let elapsed = Date().timeIntervalSince(startedAt)
        if open.stages["process"] == nil, wine_process_is_running() != 0 { stamp("process", at: Date()) }
        if open.stages["graphics"] == nil, let p = Self.pipelineStats(), p.0 > pipelinesAtStart.0 { stamp("graphics", at: Date()) }
        if open.stages["first-frame"] == nil, madeira_get_present_count() > 0 { stamp("first-frame", at: Date()) }
        // Presents since the last tick: is the frame rate steady yet?
        var lost: UInt64 = 0
        let n = ring.withUnsafeMutableBufferPointer { bcd_frame_ring_drain(&reader, $0.baseAddress, UInt32($0.count), &lost) }
        for i in 0..<Int(n) {
            let t = bcd_frame_ticks_to_seconds(ring[i])
            if lastPresent == 0 || t - lastPresent > Self.steadyGap || lost > 0 { steadySince = t; lost = 0 }
            lastPresent = t
        }
        if steadySince > 0, lastPresent - steadySince >= Self.steadyFor {
            lock.lock()
            if var r = record, r.stages["loaded"] == nil { r.stages["loaded"] = max(0, steadySince - ringZero); record = r }
            lock.unlock()
            finish("loaded")
            return
        }
        let model = LibraryModel.shared
        if elapsed > 3, model.current == nil, !model.launching { finish("closed") }
        else if elapsed > Self.giveUpAfter { finish("timeout") }
    }

    /// Ends the open start: the counts, the log line and the file.
    func finish(_ how: String) {
        timer?.invalidate(); timer = nil
        SilverspotReadAhead.shared.end()
        Self.listening = false
        lock.lock()
        guard var r = record else { lock.unlock(); return }
        record = nil
        signingIn = false
        lock.unlock()
        r.ended = how
        if how == "loaded" { SilverspotRewarm.warmed(r.game) }   // S3: its pipelines are compiled again after an iOS update
        r.total = r.stages["loaded"] ?? Date().timeIntervalSince(startedAt)
        if let p = Self.pipelineStats() {
            r.pipelines = Int(p.0 &- pipelinesAtStart.0)
            r.pipelineSeconds = bcd_frame_ticks_to_seconds(p.1 &- pipelinesAtStart.1)
        }
        if let b = Self.bytesRead(), let a = bytesAtStart { r.bytesRead = max(0, b - a) }
        Self.addStats(&r, from: statsAtStart, to: Self.stats())
        LogStore.shared.log(Self.logLine(r))
        // After "loaded", the rest of the session; a start that never loaded says only what was damaged.
        if how == "loaded" { SilverspotSessionStats.shared.begin(record: r, statsAtStart: statsAtStart) }
        else { SilverspotSessionStats.logCorrupt(game: r.game, from: statsAtStart, to: Self.stats()) }
        let record = r
        DispatchQueue.global(qos: .utility).async {
            let previous = Self.last(record.game)
            Self.save(record)
            SilverspotRewarm.codeCheck(previous: previous, current: record)   // an app update whose FEX started the cache over
        }
    }

    // MARK: Words

    static func logLine(_ r: Record) -> String {
        var parts = ["[launch-timeline] game=\(r.game)", "ended=\(r.ended)", "total=\(seconds(r.total))s"]
        for stage in order { parts.append("\(stage)=" + (r.stages[stage].map { seconds($0) } ?? "-")) }
        parts.append("pipelines=\(r.pipelines)")
        parts.append("pipeline-s=\(seconds(r.pipelineSeconds))")
        parts.append("code-reused=" + (r.codeReused.map(String.init) ?? "-"))
        parts.append("code-new=" + (r.codeNew.map(String.init) ?? "-"))
        parts.append("archive-found=" + (r.archiveFound.map(String.init) ?? "-"))
        parts.append("archive-missed=" + (r.archiveMissed.map(String.init) ?? "-"))
        parts.append("read-mb=" + (r.bytesRead.map { String($0 / 1_000_000) } ?? "-"))
        // M1: the names the roadmap's tools read (tools/silverspot-bench.py).
        func ms(_ v: Double?) -> String { v.map { String(format: "%.0f", $0) } ?? "-" }
        func n(_ v: Int?) -> String { v.map(String.init) ?? "-" }
        parts.append("jit-ms=\(ms(r.jitMs))")
        parts.append("jit-frontend-ms=\(ms(r.jitFrontendMs))")
        parts.append("jit-passes-ms=\(ms(r.jitPassesMs))")
        parts.append("jit-backend-ms=\(ms(r.jitBackendMs))")
        parts.append("blocks-native-hit=\(n(r.blocksNativeHit))")
        parts.append("blocks-ir-hit=\(n(r.blocksIRHit))")
        parts.append("blocks-new=\(n(r.blocksNew))")
        parts.append("jit-region-bytes=\(n(r.jitRegionBytes))")
        parts.append("dxmt-convert-ms=\(ms(r.convertMs))")
        parts.append("pso-prewarmed=\(n(r.archiveFound))")
        parts.append("pso-runtime-compiled=\(r.pipelines)")
        return parts.joined(separator: " ")
    }

    static func seconds(_ s: Double) -> String { String(format: "%.1f", s) }

    /// "Last start 38 s: shaders 12 s (1,240), Windows 3 s, 812 MB read" (the game page).
    static func summary(_ r: Record) -> String {
        var parts: [String] = []
        if r.pipelines > 0 { parts.append("shaders \(Int(r.pipelineSeconds.rounded())) s (\(r.pipelines))") }
        if let w = r.stages["wine"] { parts.append("Windows \(Int(w.rounded())) s") }
        if let f = r.stages["first-frame"] { parts.append("first picture at \(Int(f.rounded())) s") }
        if let b = r.bytesRead, b > 0 { parts.append("\(b / 1_000_000) MB read") }
        let head = r.ended == "loaded" ? "Last start \(Int(r.total.rounded())) s" : "Last start: closed after \(Int(r.total.rounded())) s"
        return parts.isEmpty ? head : head + ": " + parts.joined(separator: ", ")
    }

    /// Seconds from Play to the first picture at the game's last start that got there; nil at a first start.
    private var expected: Double?

    /// "about 12 s left", by the last start's time to its first picture. Nil without one (or one under 5 s), in the last 2 s, and
    /// after that until this start is clearly slower, when it says so. Pure.
    static func leftWords(expected: Double?, elapsed: Double) -> String? {
        guard let expected, expected >= 5, elapsed >= 0 else { return nil }
        let left = expected - elapsed
        if left >= 2 { return "about \(Int(left.rounded())) s left" }
        return elapsed > expected * 1.5 + 5 ? "longer than last time (\(Int(expected.rounded())) s)" : nil
    }

    /// `stage` with `left` after it; `left` alone, capitalised, when the stage has no words. Pure.
    static func stageLine(_ stage: String?, left: String?) -> String? {
        guard let left else { return stage }
        guard let stage else { return left.prefix(1).uppercased() + left.dropFirst() }
        return stage + " · " + left
    }

    /// The starting screen's note naming what the start is doing now, and about how long is left; nil before Wine runs at a game's
    /// first start (the step's word says it).
    func stageWords() -> String? {
        lock.lock(); let r = record; let expected = self.expected; let startedAt = self.startedAt; lock.unlock()
        guard let r, r.stages["first-frame"] == nil else { return nil }
        let left = Self.leftWords(expected: expected, elapsed: Date().timeIntervalSince(startedAt))
        if let p = Self.pipelineStats(), p.0 > pipelinesAtStart.0 {
            return Self.stageLine("Compiling shaders: \(Int(p.0 &- pipelinesAtStart.0))", left: left)
        }
        if r.stages["process"] != nil {
            if let b = Self.bytesRead(), let a = bytesAtStart, b - a > 1_000_000 {
                return Self.stageLine("Loading the game's files: \((b - a) / 1_000_000) MB", left: left)
            }
            return Self.stageLine("Loading the game's files", left: left)
        }
        return Self.stageLine(r.stages["wineserver"] != nil ? "Starting Windows" : nil, left: left)
    }

    // MARK: Files

    static var folder: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/Timelines", isDirectory: true)
    }

    static func file(_ game: String) -> URL? {
        let safe = String(game.map { $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" ? $0 : "_" }.prefix(80))
        return folder?.appendingPathComponent(safe + ".json")
    }

    static func load(_ game: String) -> [Record] {
        guard let url = file(game), let data = try? Data(contentsOf: url) else { return [] }
        return (try? JSONDecoder().decode([Record].self, from: data)) ?? []
    }

    static func last(_ game: String) -> Record? { load(game).last }

    static func save(_ r: Record) {
        guard let folder, let url = file(r.game) else { return }
        var r = r
        if r.build == nil { r.build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String }
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let all = Array((load(r.game) + [r]).suffix(keep))
        if let data = try? JSONEncoder().encode(all) { try? data.write(to: url, options: .atomic) }
    }

    /// The session's numbers added to the start they belong to (the same game and date), when the game closed after "loaded".
    static func update(_ r: Record) {
        guard let folder, let url = file(r.game) else { return }
        var r = r
        if r.build == nil { r.build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String }
        var all = load(r.game)
        if let i = all.lastIndex(where: { $0.date == r.date }) { all[i] = r } else { all = Array((all + [r]).suffix(keep)) }
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        if let data = try? JSONEncoder().encode(all) { try? data.write(to: url, options: .atomic) }
    }

    // MARK: The engine's counters

    /// The shared counters now (SilverspotStats.c): SILVERSPOT_STAT_COUNT values.
    static func stats() -> [UInt64] {
        var v = [UInt64](repeating: 0, count: Int(SILVERSPOT_STAT_COUNT))
        v.withUnsafeMutableBufferPointer { silverspot_stats_read($0.baseAddress) }
        return v
    }

    /// The translation and conversion figures between two readings; nothing when FEX never wrote (an engine without the patch).
    static func addStats(_ r: inout Record, from a: [UInt64], to b: [UInt64]) {
        func d(_ i: Int32) -> UInt64 { b[Int(i)] &- a[Int(i)] }
        func ms(_ i: Int32) -> Double { silverspot_stats_seconds(d(i)) * 1000 }
        let translated = [SILVERSPOT_STAT_JIT_FRONTEND, SILVERSPOT_STAT_JIT_PASSES, SILVERSPOT_STAT_JIT_BACKEND,
                          SILVERSPOT_STAT_BLOCKS_NATIVE, SILVERSPOT_STAT_BLOCKS_IR, SILVERSPOT_STAT_BLOCKS_NEW].reduce(UInt64(0)) { $0 + d($1) }
        if translated > 0 {
            r.jitFrontendMs = ms(SILVERSPOT_STAT_JIT_FRONTEND)
            r.jitPassesMs = ms(SILVERSPOT_STAT_JIT_PASSES)
            r.jitBackendMs = ms(SILVERSPOT_STAT_JIT_BACKEND)
            r.jitMs = (r.jitFrontendMs ?? 0) + (r.jitPassesMs ?? 0) + (r.jitBackendMs ?? 0)
            r.blocksNativeHit = Int(d(SILVERSPOT_STAT_BLOCKS_NATIVE))
            r.blocksIRHit = Int(d(SILVERSPOT_STAT_BLOCKS_IR))
            r.blocksNew = Int(d(SILVERSPOT_STAT_BLOCKS_NEW))
            r.jitRegionBytes = Int(b[Int(SILVERSPOT_STAT_JIT_CODE_BYTES)])
        }
        let converts = d(SILVERSPOT_STAT_CONVERTS)
        if converts > 0 { r.converts = Int(converts); r.convertMs = ms(SILVERSPOT_STAT_CONVERT_TICKS) }
    }

    private typealias StatsFn = @convention(c) (UnsafeMutablePointer<UInt64>?, UnsafeMutablePointer<UInt64>?) -> Void
    private static let statsFn: StatsFn? = {
        guard let sym = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "silverspot_pipeline_stats") else { return nil }   // RTLD_DEFAULT
        return unsafeBitCast(sym, to: StatsFn.self)
    }()

    /// (pipelines compiled, their mach ticks) since the process began; nil without the winemetal patch.
    static func pipelineStats() -> (UInt64, UInt64)? {
        guard let statsFn else { return nil }
        var count: UInt64 = 0, ticks: UInt64 = 0
        statsFn(&count, &ticks)
        return (count, ticks)
    }

    private typealias RusageFn = @convention(c) (Int32, Int32, UnsafeMutableRawPointer?) -> Int32
    private static let rusageFn: RusageFn? = {
        guard let sym = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "proc_pid_rusage") else { return nil }
        return unsafeBitCast(sym, to: RusageFn.self)
    }()

    /// Bytes this process has read from storage since it began (RUSAGE_INFO_V4's ri_diskio_bytesread).
    static func bytesRead() -> Int64? {
        guard let rusageFn else { return nil }
        var info = rusage_info_v4()
        let ok = withUnsafeMutablePointer(to: &info) { rusageFn(getpid(), 4, UnsafeMutableRawPointer($0)) }
        return ok == 0 ? Int64(info.ri_diskio_bytesread) : nil
    }
}
