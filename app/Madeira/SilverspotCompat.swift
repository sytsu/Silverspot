// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): opt-in compatibility reports, and what other players' reports say on a game's page (brief X1).

import CryptoKit
import Foundation

// Off until bcd.cfg says compat-reports = 1 (Settings › all settings). Then, for a Steam game:
// - At the end of a session of at least a minute (watched from the tap, SilverspotLaunchTimeline.begin), one report goes to
//   Silverspot's intake (bcd-logs/worker, POST /v1/compat): the Steam App ID and installed build, the device model (iPhone17,1), the
//   iOS and app versions, a hash of the game's own settings file, whether gameplay was reached (frames for 30 s), the average fps over
//   that time, and the minutes played. No account, name, path or log.
// - The game page's Faster starts section shows what the reports say (GET /v1/compat/<id>, kept for 6 hours): this model's first.
// With the key off nothing is sent or fetched. Log tag: [compat].
final class SilverspotCompat: @unchecked Sendable {
    static let shared = SilverspotCompat()
    static let key = "compat-reports"
    static var on: Bool { MadeiraConfig.get(key) == "1" }

    static var endpoint: URL { LogUpload.endpoint.deletingLastPathComponent().appendingPathComponent("compat") }

    struct Report: Codable, Equatable {
        var game: Int
        var build: Int?
        var model: String
        var ios: String
        var app: String
        var settings: String
        var reached: Bool
        var fps: Double
        var minutes: Int
    }

    struct Summary: Codable, Equatable {
        struct Model: Codable, Equatable {
            var model: String
            var reports: Int
            var reached: Int
            var fps: Double?
        }
        var game: Int
        var models: [Model]
    }

    // MARK: A session

    private var timer: Timer?
    private var appID: Int?
    private var windowsPath: String?
    private var started = Date()
    private var running = false
    private var firstCount: UInt64?, firstAt: Date?, lastCount: UInt64 = 0, lastAt: Date?

    /// Play was tapped (main thread).
    func begin(game id: String?) {
        timer?.invalidate(); timer = nil
        guard Self.on, let id, case .steam(let app)? = BCDLiveID.parse(id) else { return }
        appID = app
        windowsPath = LibraryModel.shared.activeEntry?.windowsPath
        started = Date()
        running = false
        firstCount = nil; firstAt = nil; lastCount = 0; lastAt = nil
        let t = Timer(timeInterval: 5, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(t, forMode: .common)
        timer = t
    }

    private func tick() {
        let model = LibraryModel.shared
        if windowsPath == nil { windowsPath = model.activeEntry?.windowsPath }
        if model.current != nil {
            running = true
            let count = madeira_get_present_count()
            if count > 0 {
                if firstCount == nil { firstCount = count; firstAt = Date() }
                lastCount = count; lastAt = Date()
            }
            return
        }
        if running || (Date().timeIntervalSince(started) > 120 && !model.launching) { end() }
    }

    private func end() {
        timer?.invalidate(); timer = nil
        guard let appID, running else { return }
        let minutes = Int(Date().timeIntervalSince(started) / 60)
        let span = (lastAt ?? started).timeIntervalSince(firstAt ?? started)
        let reached = firstCount != nil && span >= 30
        let fps = reached && lastCount > firstCount! ? Double(lastCount - firstCount!) / span : 0
        guard minutes >= 1 else { return }
        let report = Report(game: appID, build: Self.build(appID), model: JITNoDebuggerPool.machine, ios: Self.iosVersion(),
                            app: Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "0",
                            settings: Self.settingsHash(windowsPath), reached: reached, fps: min(240, (fps * 10).rounded() / 10),
                            minutes: min(minutes, 1440))
        Self.send(report)
    }

    static func iosVersion() -> String {
        let v = ProcessInfo.processInfo.operatingSystemVersion
        return v.patchVersion > 0 ? "\(v.majorVersion).\(v.minorVersion).\(v.patchVersion)" : "\(v.majorVersion).\(v.minorVersion)"
    }

    static func build(_ appID: Int) -> Int? {
        // SteamOwnedLibrary is main-actor; the report is made on the main thread (its timer), but say so rather than assume it.
        let steamApps: URL = Thread.isMainThread ? MainActor.assumeIsolated { SteamOwnedLibrary.steamApps }
                                                 : DispatchQueue.main.sync { MainActor.assumeIsolated { SteamOwnedLibrary.steamApps } }
        return SteamInstallFiles.buildID(appID: appID, steamApps: steamApps)
    }

    /// The first 16 hex digits of SHA-256 over the game's settings file (nothing of it leaves the device).
    static func settingsHash(_ windowsPath: String?) -> String {
        let data = windowsPath.flatMap { GameProfile(windowsPath: $0).url }.flatMap { try? Data(contentsOf: $0) } ?? Data()
        return SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined().prefix(16).description
    }

    static func send(_ report: Report) {
        guard on, let body = try? JSONEncoder().encode(report) else { return }
        var req = URLRequest(url: endpoint)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(LogUpload.intake, forHTTPHeaderField: "X-BCD-Intake")
        req.httpBody = body
        req.timeoutInterval = 20
        URLSession.shared.dataTask(with: req) { _, response, error in
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            LogStore.shared.log("[compat] report for Steam app \(report.game): " + (status == 200 ? "sent" : "not sent (\(error?.localizedDescription ?? "HTTP \(status)"))")
                                + ", \(report.minutes) min, gameplay \(report.reached ? "reached" : "not reached"), \(report.fps) fps")
        }.resume()
    }

    // MARK: The game page

    private struct Cached: Codable { var summary: Summary; var at: Date }
    private var cache: [Int: Cached] = [:]
    private var fetching = Set<Int>()
    private let lock = NSLock()

    /// The line for the game page, or nil (key off, not a Steam game, no reports yet). Fetches in the background and calls
    /// `refreshed` when a newer summary came in.
    func line(for gameID: String, refreshed: @escaping () -> Void) -> (value: String, note: String)? {
        guard Self.on, case .steam(let app)? = BCDLiveID.parse(gameID) else { return nil }
        lock.lock()
        let have = cache[app]
        let stale = have == nil || Date().timeIntervalSince(have!.at) > 6 * 3600
        let start = stale && !fetching.contains(app)
        if start { fetching.insert(app) }
        lock.unlock()
        if start { fetch(app, refreshed) }
        guard let summary = have?.summary else { return nil }
        return Self.words(summary, model: JITNoDebuggerPool.machine)
    }

    private func fetch(_ app: Int, _ refreshed: @escaping () -> Void) {
        URLSession.shared.dataTask(with: Self.endpoint.appendingPathComponent(String(app))) { [weak self] data, response, _ in
            guard let self else { return }
            let summary = (response as? HTTPURLResponse)?.statusCode == 200 ? data.flatMap { try? JSONDecoder().decode(Summary.self, from: $0) } : nil
            self.lock.lock()
            self.fetching.remove(app)
            if let summary { self.cache[app] = Cached(summary: summary, at: Date()) }
            self.lock.unlock()
            if summary != nil { DispatchQueue.main.async(execute: refreshed) }
        }.resume()
    }

    /// "This model: 3 of 4 reached gameplay, about 45 fps" first, then every model's count.
    static func words(_ s: Summary, model: String) -> (value: String, note: String)? {
        let total = s.models.reduce(0) { $0 + $1.reports }
        guard total > 0 else { return nil }
        func about(_ m: Summary.Model) -> String {
            "\(m.reached) of \(m.reports) reached gameplay" + (m.fps.map { ", about \(Int($0.rounded())) fps" } ?? "")
        }
        let mine = s.models.first { $0.model == model }
        let value = mine.map { "\(Int((Double($0.reached) / Double($0.reports) * 100).rounded()))% on this model" } ?? "\(total) report\(total == 1 ? "" : "s")"
        var parts: [String] = []
        if let mine { parts.append("This model (\(mine.model)): " + about(mine) + ".") }
        let others = s.models.filter { $0.model != model }.prefix(4).map { "\($0.model): " + about($0) }
        if !others.isEmpty { parts.append("Other devices: " + others.joined(separator: "; ") + ".") }
        parts.append("From players who turned on compatibility reports (compat-reports).")
        return (value, parts.joined(separator: " "))
    }
}
