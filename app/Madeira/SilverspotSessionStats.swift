// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): the rest of a session after "loaded" (roadmap M1: stutter attribution and cache health).

import Darwin
import Foundation

// From "loaded" until the game closes, once a second:
//   - every frame longer than twice the median of the last 120 is a slow frame, blamed on what overlapped it in the shared event
//     ring (SilverspotStats.c): a FEX block translated ("jit"), a Metal pipeline compiled or a shader converted ("pso"), the larger
//     overlap wins; neither is "other". A gap over 2 s (paused, in the background) is no frame.
//   - pipelines compiled after "loaded" and audio callbacks that found a stream short (audio_null_ios.c) are counted.
// When the game closes: "[stutter] game= frames= jit= pso= other= pso-after-loaded= audio-underruns= session-s=", one
// "[cache-miss-corrupt] <tier> <reason> ×N" line per kind of damage seen in the whole session (never one per entry), and the start's
// record in Timelines/<game>.json gets the same numbers. Roadmap R1 (2026-12-08) adds the median frame and the GPU's busy time per
// frame (frame-ms=, gpu-ms=), which SilverspotAdvice.swift reads for the game page's one-line advice. Engine-bound (not in the preview app). Costs: a 1 s timer while a game runs,
// a sort of 120 numbers and a pass over that second's frames and events.
final class SilverspotSessionStats {
    static let shared = SilverspotSessionStats()
    static let window = 120, slowFactor = 2.0, pauseGap = 2.0, keepEvents = 5.0

    private var record: SilverspotLaunchTimeline.Record?
    private var statsAtStart: [UInt64] = []
    private var timer: Timer?
    private var reader = bcd_frame_reader()
    private var ring = [UInt64](repeating: 0, count: 2048)
    private var cursor: UInt64 = 0
    private var starts = [UInt64](repeating: 0, count: 4096), ends = [UInt64](repeating: 0, count: 4096)
    private var kinds = [UInt8](repeating: 0, count: 4096)
    private var events: [(start: UInt64, end: UInt64, kind: UInt8)] = []
    private var intervals: [Double] = []
    private var lastPresent: UInt64 = 0
    private var began = Date()
    private var pipelinesAtLoaded: UInt64 = 0
    private var audioAtLoaded: UInt64?
    private var slow = 0, slowJIT = 0, slowPSO = 0, slowOther = 0
    // Roadmap R1 (2026-12-08, SilverspotAdvice.swift): the session's frame times in 0.5 ms steps (to 200 ms), for its median, and
    // the GPU meter's reading at "loaded", for the GPU's time per frame. Both together say whether the game was CPU-bound.
    private var histogram = [UInt32](repeating: 0, count: 400)
    private var gpuAtLoaded: (busy: Double, buffers: UInt64, presents: UInt64)?

    /// The start reached "loaded" (SilverspotLaunchTimeline.finish). Main thread.
    func begin(record r: SilverspotLaunchTimeline.Record, statsAtStart: [UInt64]) {
        cancel()
        record = r
        self.statsAtStart = statsAtStart
        reader = bcd_frame_reader_start()
        cursor = silverspot_stats_events_cursor()
        events.removeAll(); intervals.removeAll()
        lastPresent = 0
        slow = 0; slowJIT = 0; slowPSO = 0; slowOther = 0
        began = Date()
        pipelinesAtLoaded = SilverspotLaunchTimeline.pipelineStats()?.0 ?? 0
        audioAtLoaded = Self.audioUnderruns()
        histogram = [UInt32](repeating: 0, count: histogram.count)
        gpuAtLoaded = nil
        if SilverspotAdvice.enabled {   // R1: the GPU meter runs for the session (SilverspotGPUMeter keeps the HUD's own wish)
            SilverspotGPUMeter.session(true)
            gpuAtLoaded = (madeira_gpu_meter_busy_seconds(), madeira_gpu_meter_cmdbufs(), madeira_get_present_count())
        }
        let t = Timer(timeInterval: 1, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(t, forMode: .common)
        timer = t
    }

    /// A new start began before this session was seen to end: drop it without a word.
    func cancel() {
        timer?.invalidate(); timer = nil
        record = nil
        gpuAtLoaded = nil
        SilverspotGPUMeter.session(false)
    }

    private func tick() {
        guard record != nil else { return }
        drain()
        let model = LibraryModel.shared
        if model.current == nil, !model.launching { end() }
    }

    /// This second's events, then its frames.
    private func drain() {
        var got: UInt32 = 0
        repeat {
            got = silverspot_stats_events(&cursor, &starts, &ends, &kinds, UInt32(starts.count))
            for i in 0..<Int(got) { events.append((starts[i], ends[i], kinds[i])) }
        } while got == UInt32(starts.count)
        let median = Self.median(intervals)
        var lost: UInt64 = 0
        let n = ring.withUnsafeMutableBufferPointer { bcd_frame_ring_drain(&reader, $0.baseAddress, UInt32($0.count), &lost) }
        if lost > 0 { lastPresent = 0 }
        for i in 0..<Int(n) {
            let t = ring[i]
            defer { lastPresent = t }
            guard lastPresent > 0, t > lastPresent else { continue }
            let dt = bcd_frame_ticks_to_seconds(t - lastPresent)
            if dt > Self.pauseGap { continue }
            if let median, dt > Self.slowFactor * median {
                slow += 1
                switch Self.blame(events, from: lastPresent, to: t) {
                case .jit: slowJIT += 1
                case .pso: slowPSO += 1
                case .other: slowOther += 1
                }
            }
            intervals.append(dt)
            histogram[min(histogram.count - 1, Int(dt * 2000))] += 1   // R1
            if intervals.count > Self.window { intervals.removeFirst(intervals.count - Self.window) }
        }
        // Events that ended more than a few seconds before the newest frame can overlap no frame still to come.
        if lastPresent > 0 {
            let keep = UInt64(Self.keepEvents / max(bcd_frame_ticks_to_seconds(1), 1e-12))
            let horizon = lastPresent > keep ? lastPresent - keep : 0
            events.removeAll { $0.end < horizon }
        }
    }

    enum Blame { case jit, pso, other }

    /// What overlapped the frame [from, to] the longest: translation (kind 1) or shaders and pipelines (kinds 2 and 3).
    static func blame(_ events: [(start: UInt64, end: UInt64, kind: UInt8)], from: UInt64, to: UInt64) -> Blame {
        var jit: UInt64 = 0, pso: UInt64 = 0
        for e in events where e.start < to && e.end > from {
            let overlap = min(e.end, to) - max(e.start, from)
            if e.kind == 1 { jit += overlap } else { pso += overlap }
        }
        if jit == 0 && pso == 0 { return .other }
        return jit > pso ? .jit : .pso
    }

    /// The median of `values`; nil with fewer than 30 (too few frames to call one slow).
    static func median(_ values: [Double]) -> Double? {
        guard values.count >= 30 else { return nil }
        let sorted = values.sorted()
        return sorted[sorted.count / 2]
    }

    private func end() {
        timer?.invalidate(); timer = nil
        guard var r = record else { return }
        record = nil
        r.sessionSeconds = Date().timeIntervalSince(began)
        if let p = SilverspotLaunchTimeline.pipelineStats()?.0 { r.psoAfterLoaded = Int(p &- pipelinesAtLoaded) }
        if let a = Self.audioUnderruns(), let b = audioAtLoaded { r.audioUnderruns = Int(a &- b) }
        r.slowFrames = slow; r.slowJIT = slowJIT; r.slowPSO = slowPSO; r.slowOther = slowOther
        // R1: the median frame, the GPU's busy time per frame (only when Metal command buffers were counted), the frame cap.
        r.medianFrameMs = Self.medianMs(histogram)
        if let g = gpuAtLoaded {
            let presents = madeira_get_present_count() &- g.presents, buffers = madeira_gpu_meter_cmdbufs() &- g.buffers
            if presents > 0, buffers > 0, presents < 1 << 40 {
                r.gpuFrameMs = max(0, madeira_gpu_meter_busy_seconds() - g.busy) * 1000 / Double(presents)
            }
        }
        gpuAtLoaded = nil
        SilverspotGPUMeter.session(false)
        r.frameCap = getenv("MADEIRA_FPS_CAP").flatMap { Int(String(cString: $0)) }.flatMap { $0 > 0 ? $0 : nil }
        LogStore.shared.log(Self.stutterLine(r))
        Self.logCorrupt(game: r.game, from: statsAtStart, to: SilverspotLaunchTimeline.stats())
        let done = r
        DispatchQueue.global(qos: .utility).async { SilverspotLaunchTimeline.update(done) }
    }

    static func stutterLine(_ r: SilverspotLaunchTimeline.Record) -> String {
        func n(_ v: Int?) -> String { v.map(String.init) ?? "-" }
        return "[stutter] game=\(r.game) frames=\(n(r.slowFrames)) jit=\(n(r.slowJIT)) pso=\(n(r.slowPSO)) other=\(n(r.slowOther)) "
            + "pso-after-loaded=\(n(r.psoAfterLoaded)) audio-underruns=\(n(r.audioUnderruns)) "
            + "session-s=\(r.sessionSeconds.map { String(format: "%.0f", $0) } ?? "-")"
            + " frame-ms=\(r.medianFrameMs.map { String(format: "%.1f", $0) } ?? "-")"   // R1
            + " gpu-ms=\(r.gpuFrameMs.map { String(format: "%.1f", $0) } ?? "-")"
    }

    /// R1: the median of a histogram of frame times in 0.5 ms steps, in milliseconds (the step's middle); nil under 30 frames.
    static func medianMs(_ histogram: [UInt32]) -> Double? {
        let total = histogram.reduce(0) { $0 + Int($1) }
        guard total >= 30 else { return nil }
        var seen = 0
        for (i, n) in histogram.enumerated() {
            seen += Int(n)
            if seen * 2 > total { return (Double(i) + 0.5) / 2 }
        }
        return nil
    }

    static let tiers = ["native", "ir", "shader", "pipeline"], reasons = ["checksum", "truncated", "version", "key"]

    /// One line per kind of damage between two readings of the counters.
    static func corruptLines(from a: [UInt64], to b: [UInt64]) -> [String] {
        var lines: [String] = []
        for t in 0..<tiers.count {
            for r in 0..<reasons.count {
                let i = Int(SILVERSPOT_STAT_CORRUPT) + t * reasons.count + r
                guard i < a.count, i < b.count else { continue }
                let n = b[i] &- a[i]
                if n > 0 { lines.append("[cache-miss-corrupt] \(tiers[t]) \(reasons[r]) ×\(n)") }
            }
        }
        return lines
    }

    static func logCorrupt(game: String, from a: [UInt64], to b: [UInt64]) {
        for line in corruptLines(from: a, to: b) { LogStore.shared.log(line + " game=\(game)") }
    }

    private typealias AudioFn = @convention(c) () -> UInt64
    private static let audioFn: AudioFn? = {
        guard let sym = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "silverspot_audio_underruns") else { return nil }   // RTLD_DEFAULT
        return unsafeBitCast(sym, to: AudioFn.self)
    }()

    /// Audio callbacks that found a stream short since the process began; nil without the counter.
    static func audioUnderruns() -> UInt64? { audioFn?() }
}
