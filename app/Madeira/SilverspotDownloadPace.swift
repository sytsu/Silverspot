// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): Steam download speed: chunks in flight, per-server numbers and the work spent per chunk (brief D1).

import Foundation

// BCD's DepotDownloader keeps 8 chunks in flight. bcd.cfg's env.SILVERSPOT_DOWNLOAD_CONCURRENCY changes that:
//   unset or 8   as before;
//   1 to 32      that many, fixed;
//   auto         starts at 8 and adds 4 while each step raises the speed by more than 5% (at most 24); drops back 4 and stays
//                there when a step slows it by more than 10% or a content server fails twice in a step.
// env.SILVERSPOT_DOWNLOAD_LOW_DATA = 0 holds downloads while Low Data Mode is on, env.SILVERSPOT_DOWNLOAD_CELLULAR = 0 on cellular
// (URLSession's constrained and expensive flags; the chunk then fails with "not connected" and Try again resumes). Both default on.
// A slow drive's lower number (bcd.cfg drive-gentle-writes) and a PC on the network (16) are kept; auto does not change them.
// Each download logs one line when its chunks are done:
//   [steam-download] app=<id> chunks=<n> mb=<MB> seconds=<s> mb/s=<rate> in-flight=<start>-><end> (<mode>) work-s=<seconds spent
//   decrypting, decompressing and hashing> hosts=<host>:<chunks>/<median ms>/<failures>,...
// Chunks are decrypted, decompressed and hashed on Swift's cooperative pool, whose threads number the cores, so that work is
// already bounded apart from the network waits.
final class SilverspotDownloadPace: @unchecked Sendable {
    static let key = "SILVERSPOT_DOWNLOAD_CONCURRENCY"
    static let usual = 8, step = 4, ceiling = 24, window: TimeInterval = 4

    enum Mode: Equatable { case fixed(Int), auto }

    static func mode(_ value: String?) -> Mode {
        let v = (value ?? "").trimmingCharacters(in: .whitespaces).lowercased()
        if v == "auto" { return .auto }
        if let n = Int(v), (1...32).contains(n) { return .fixed(n) }
        return .fixed(usual)
    }

    /// bcd.cfg's env.<name>, else the environment. The app hands in its reader of bcd.cfg (MadeiraApp.init); the host check of the Steam library
    /// (tests/host/check-steam-library.py) builds this file with the downloader and leaves the environment's.
    nonisolated(unsafe) static var setting: (String) -> String? = { getenv($0).map { String(cString: $0) } }

    static var configured: Mode { mode(setting(key)) }

    /// For URLSession: room for the most chunks one download can have in flight.
    static var connectionsPerHost: Int {
        switch configured { case .auto: return ceiling; case .fixed(let n): return max(usual, n) }
    }
    static var allowsLowData: Bool { setting("SILVERSPOT_DOWNLOAD_LOW_DATA") != "0" }
    static var allowsCellular: Bool { setting("SILVERSPOT_DOWNLOAD_CELLULAR") != "0" }

    // MARK: One download

    let mode: Mode
    let start: Int
    private let lock = NSLock()
    private(set) var target: Int
    private var settled: Bool
    private var windowStart = Date()
    private var windowBytes: UInt64 = 0
    private var windowFailures = 0
    private var lastRate: Double = 0
    private var raised = false
    private let began = Date()
    private var bytes: UInt64 = 0
    private var chunks = 0
    private var workNanos: UInt64 = 0
    private var hosts: [String: (chunks: Int, millis: [Double], failures: Int)] = [:]

    /// `fixed`: a slow drive's or a PC's number, kept as it is.
    init(fixed: Int? = nil, mode: Mode = SilverspotDownloadPace.configured) {
        self.mode = fixed.map { .fixed($0) } ?? mode
        switch self.mode {
        case .fixed(let n): start = n; settled = true
        case .auto: start = Self.usual; settled = false
        }
        target = start
    }

    var current: Int { lock.lock(); defer { lock.unlock() }; return target }

    /// A chunk fetched (a content server) and checked: the bytes over the network, the wait and the work after it.
    func fetched(host: String, bytes count: Int, waitNanos: UInt64, workNanos work: UInt64) {
        lock.lock(); defer { lock.unlock() }
        var h = hosts[host] ?? (0, [], 0)
        h.chunks += 1
        if h.millis.count < 4096 { h.millis.append(Double(waitNanos) / 1e6) }
        hosts[host] = h
        workNanos &+= work
    }

    func failed(host: String) {
        lock.lock(); defer { lock.unlock() }
        hosts[host, default: (0, [], 0)].failures += 1
        windowFailures += 1
    }

    /// A chunk written (any source): returns the number to keep in flight.
    @discardableResult
    func done(bytes count: UInt64, now: Date = Date()) -> Int {
        lock.lock(); defer { lock.unlock() }
        bytes &+= count
        chunks += 1
        windowBytes &+= count
        let elapsed = now.timeIntervalSince(windowStart)
        guard !settled, elapsed >= Self.window else { return target }
        let rate = Double(windowBytes) / elapsed
        let before = target
        if windowFailures >= 2 {
            target = max(start, target - Self.step); settled = true
        } else if lastRate == 0 || rate > lastRate * 1.05 {
            lastRate = rate
            if target < Self.ceiling { target = min(Self.ceiling, target + Self.step); raised = true } else { settled = true }
        } else if raised, rate < lastRate * 0.9 {
            target = max(start, target - Self.step); settled = true
        } else {
            settled = true
        }
        if target != before {
            SteamLog.event("[steam-download] in-flight \(before)->\(target) at \(String(format: "%.1f", rate / 1_048_576)) MB/s" + (windowFailures >= 2 ? " (\(windowFailures) failures)" : ""))
        }
        windowStart = now
        windowBytes = 0
        windowFailures = 0
        return target
    }

    func summary(app: some CustomStringConvertible) -> String {
        lock.lock(); defer { lock.unlock() }
        let seconds = max(Date().timeIntervalSince(began), 0.001)
        let mb = Double(bytes) / 1_048_576
        let modeWord: String
        switch mode { case .auto: modeWord = "auto"; case .fixed: modeWord = "fixed" }
        let perHost = hosts.sorted { $0.value.chunks > $1.value.chunks }.prefix(6).map { host, h -> String in
            let sorted = h.millis.sorted()
            let median = sorted.isEmpty ? 0 : sorted[sorted.count / 2]
            let name = URL(string: host)?.host ?? host
            return "\(name):\(h.chunks)/\(Int(median))ms/\(h.failures)"
        }.joined(separator: ",")
        return "[steam-download] app=\(app) chunks=\(chunks) mb=\(Int(mb)) seconds=\(Int(seconds)) "
            + "mb/s=\(String(format: "%.1f", mb / seconds)) in-flight=\(start)->\(target) (\(modeWord)) "
            + "work-s=\(String(format: "%.1f", Double(workNanos) / 1e9)) hosts=\(perHost.isEmpty ? "-" : perHost)"
    }

    /// Set by the download that is fetching (DepotDownloader.install), read by its chunk tasks.
    private static let currentLock = NSLock()
    nonisolated(unsafe) private static var _active: SilverspotDownloadPace?
    static var active: SilverspotDownloadPace? {
        get { currentLock.lock(); defer { currentLock.unlock() }; return _active }
        set { currentLock.lock(); _active = newValue; currentLock.unlock() }
    }

    static func now() -> UInt64 { DispatchTime.now().uptimeNanoseconds }
}
