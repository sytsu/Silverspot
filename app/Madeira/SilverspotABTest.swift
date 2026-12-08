// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): measure the experimental speed-ups on one game, off against on, by itself (the game page).

import Foundation

/// The device test protocol (docs/silverspot/device-test-protocol.md) by itself, for one game: four starts, experimental-speed off,
/// on, off, on, each closed by Silverspot after 150 s; then the starts' launch timeline records (SilverspotLaunchTimeline: time to
/// steady frames, frames blamed on translation or pipelines, code from the cache) compared, off against on. The result is a row on
/// the game page and an [ab] line in the log. Foundation only here; the run itself is below, outside the preview build.
enum SilverspotAB {
    /// The order of the starts: alternating, so caches that fill over the run help both sides alike.
    static let arms = [false, true, false, true]
    static let holdSeconds: TimeInterval = 150
    static let resultKey = "silverspot.ab.results"
    static let rowID = "silverspot.ab.run"

    struct Sample: Equatable, Codable {
        var on: Bool
        /// Reached steady frames ("loaded"); its time is then from Play to there.
        var loaded: Bool
        var toLoaded: Double
        /// Frames over budget after "loaded", blamed on translation or pipelines, and the seconds they were counted over.
        var stutters: Int?
        var seconds: Double?
        /// Code from the translation cache, percent.
        var code: Int?
    }

    static func median(_ xs: [Double]) -> Double? {
        guard !xs.isEmpty else { return nil }
        let s = xs.sorted()
        return s.count % 2 == 1 ? s[s.count / 2] : (s[s.count / 2 - 1] + s[s.count / 2]) / 2
    }

    static func one(_ x: Double) -> String { String(format: "%.1f", x) }

    /// The comparison, in words. Needs two starts on each side that reached steady frames.
    static func summary(_ samples: [Sample]) -> (value: String, note: String, conclusive: Bool) {
        let off = samples.filter { !$0.on }, on = samples.filter(\.on)
        let offLoaded = off.filter(\.loaded), onLoaded = on.filter(\.loaded)
        let counts = "Starts that reached steady frames: \(offLoaded.count) of \(off.count) off, \(onLoaded.count) of \(on.count) on."
        guard offLoaded.count >= 2, onLoaded.count >= 2, let a = median(offLoaded.map(\.toLoaded)), let b = median(onLoaded.map(\.toLoaded)) else {
            return ("Not enough", counts + " Each side needs two to compare; a game that needs a tap before it draws steadily cannot be measured this way.", false)
        }
        let change = a > 0 ? Int(((b - a) / a * 100).rounded()) : 0
        var parts = ["To steady frames: \(one(a)) s off, \(one(b)) s on (median)."]
        func perMinute(_ xs: [Sample]) -> Double? {
            let s = xs.compactMap { x in x.stutters.flatMap { n in x.seconds.map { (n, $0) } } }
            let secs = s.reduce(0.0) { $0 + $1.1 }
            return secs >= 30 ? Double(s.reduce(0) { $0 + $1.0 }) * 60 / secs : nil
        }
        if let x = perMinute(offLoaded), let y = perMinute(onLoaded) {
            parts.append("Stutter blamed on translation or pipelines: \(one(x)) a minute off, \(one(y)) on.")
        }
        let codeOff = offLoaded.compactMap(\.code), codeOn = onLoaded.compactMap(\.code)
        if let x = median(codeOff.map(Double.init)), let y = median(codeOn.map(Double.init)) {
            parts.append("Code from the cache: \(Int(x)) % off, \(Int(y)) % on.")
        }
        parts.append(counts)
        let value = change == 0 ? "No change" : change < 0 ? "\(-change) % faster on" : "\(change) % slower on"
        return (value, parts.joined(separator: " "), true)
    }
}

#if !BCD_PREVIEW
@MainActor final class SilverspotABTest {
    static let shared = SilverspotABTest()

    private struct Run {
        let game: BCDGame
        let original: String?
        var index = 0
        var startedAt = Date()
        var running: Date?
        var quitAsked: Date?
        var ended: Date?
        var samples: [SilverspotAB.Sample] = []
    }

    private var run: Run?
    private var timer: Timer?
    var onChange: (() -> Void)?

    var testing: String? { run?.game.id }

    private func log(_ line: String) { LogStore.shared.log("[ab] " + line) }

    static func result(_ gameID: String) -> (value: String, note: String, date: Double)? {
        guard let d = (UserDefaults.standard.dictionary(forKey: SilverspotAB.resultKey)?[gameID] as? [String: Any]),
              let v = d["value"] as? String, let n = d["note"] as? String, let t = d["date"] as? Double else { return nil }
        return (v, n, t)
    }

    /// Says why it cannot start, or nil once it started.
    func start(_ game: BCDGame) -> String? {
        guard run == nil else { return "Another game is being measured." }
        guard LibraryModel.shared.current == nil else { return "Close the game that is running first." }
        guard SilverspotPrepare.shared.preparing == nil, SilverspotPrepare.shared.queue.isEmpty else { return "A game is being prepared." }
        run = Run(game: game, original: MadeiraConfig.get("experimental-speed"))
        log("\(game.title): measuring experimental-speed, \(SilverspotAB.arms.count) starts of \(Int(SilverspotAB.holdSeconds)) s, off and on in turn")
        begin()
        return nil
    }

    func cancel() {
        guard let r = run else { return }
        log("\(r.game.title): stopped by the player after \(r.samples.count) start(s)")
        restore(r)
        run = nil
        timer?.invalidate(); timer = nil
        if LibraryModel.shared.current != nil { LibraryModel.shared.requestQuit() }
        onChange?()
    }

    private func restore(_ r: Run) { MadeiraConfig.set("experimental-speed", r.original) }

    private func begin() {
        guard var r = run else { return }
        let on = SilverspotAB.arms[r.index]
        MadeiraConfig.set("experimental-speed", on ? "1" : "0")
        r.startedAt = Date(); r.running = nil; r.quitAsked = nil; r.ended = nil
        run = r
        log("\(r.game.title): start \(r.index + 1) of \(SilverspotAB.arms.count), experimental-speed \(on ? "on" : "off")")
        LibraryModel.shared.sessionMessage = "Measuring \(r.game.title) (\(r.index + 1) of \(SilverspotAB.arms.count)). Keep Silverspot in front; it closes the game by itself."
        BCDLiveStore.shared.play(r.game)
        timer?.invalidate()
        timer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { _ in MainActor.assumeIsolated { SilverspotABTest.shared.tick() } }
        onChange?()
    }

    private func tick() {
        guard var r = run else { timer?.invalidate(); timer = nil; return }
        let now = Date(), playing = LibraryModel.shared.current != nil
        if r.running == nil {
            if playing { r.running = now; run = r }
            else if now.timeIntervalSince(r.startedAt) > 180 { log("\(r.game.title): the game did not start within 3 min"); next(r, sample: nil) }
            return
        }
        if playing {
            if r.quitAsked == nil, now.timeIntervalSince(r.running!) >= SilverspotAB.holdSeconds {
                r.quitAsked = now; run = r
                LibraryModel.shared.requestQuit()
            }
            return
        }
        // Ended: give the launch timeline and the session's numbers a moment to be written (both are saved off the main thread).
        if r.ended == nil { r.ended = now; run = r; return }
        guard now.timeIntervalSince(r.ended!) >= 4 else { return }
        let rec = SilverspotLaunchTimeline.last(r.game.id).flatMap { $0.date >= r.startedAt.addingTimeInterval(-1) ? $0 : nil }
        next(r, sample: rec.map { rec in
            let slow = rec.slowJIT.flatMap { j in rec.slowPSO.map { j + $0 } }
            let code = SilverspotReadiness.coverage(nativeHit: rec.blocksNativeHit, irHit: rec.blocksIRHit, blocksNew: rec.blocksNew,
                                                    codeReused: rec.codeReused, codeNew: rec.codeNew, archiveFound: nil, archiveMissed: nil).code
            return SilverspotAB.Sample(on: SilverspotAB.arms[r.index], loaded: rec.ended == "loaded" || rec.stages["loaded"] != nil,
                                       toLoaded: rec.stages["loaded"] ?? rec.total, stutters: slow, seconds: rec.sessionSeconds, code: code)
        })
    }

    private func next(_ current: Run, sample: SilverspotAB.Sample?) {
        var r = current
        if let sample { r.samples.append(sample) } else { r.samples.append(SilverspotAB.Sample(on: SilverspotAB.arms[r.index], loaded: false, toLoaded: 0)) }
        r.index += 1
        run = r
        timer?.invalidate(); timer = nil
        guard r.index < SilverspotAB.arms.count else { finish(r); return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 6) { MainActor.assumeIsolated { SilverspotABTest.shared.begin() } }
    }

    private func finish(_ r: Run) {
        restore(r)
        run = nil
        let s = SilverspotAB.summary(r.samples)
        var all = UserDefaults.standard.dictionary(forKey: SilverspotAB.resultKey) ?? [:]
        all[r.game.id] = ["value": s.value, "note": s.note, "date": Date().timeIntervalSince1970]
        UserDefaults.standard.set(all, forKey: SilverspotAB.resultKey)
        log("\(r.game.title): \(s.value). \(s.note)")
        onChange?()
    }
}

extension BCDGamePageLive {
    /// The game page's Faster starts row: measure, stop, or the last result.
    func silverspotABRow(_ game: BCDGame) -> BCDGameSetting {
        let ab = SilverspotABTest.shared
        if ab.testing == game.id {
            return BCDGameSetting(id: SilverspotAB.rowID, title: "Stop measuring", kind: .action,
                                  note: "Silverspot starts the game \(SilverspotAB.arms.count) times, experimental speed-ups off and on in turn, and closes it each time by itself. Keep Silverspot in front.")
        }
        let last = SilverspotABTest.result(game.id)
        return BCDGameSetting(
            id: SilverspotAB.rowID, title: "Measure experimental speed-ups", kind: .action,
            note: last.map { "\($0.value) (\(BCDFormat.dateTime(Date(timeIntervalSince1970: $0.date)))). \($0.note)" }
                ?? "Starts the game \(SilverspotAB.arms.count) times, experimental speed-ups off and on in turn, \(Int(SilverspotAB.holdSeconds)) s each, and compares them. About 12 minutes.",
            question: BCDGameQuestion(
                title: "Measure \(game.title)?",
                message: "Silverspot starts the game \(SilverspotAB.arms.count) times and closes it by itself each time. Keep Silverspot in front and leave the game alone: the result compares how fast it reaches steady frames and how much it stutters. Your experimental speed-ups setting comes back afterwards.",
                confirm: "Measure", destructive: false))
    }

    func silverspotABSet(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotAB.rowID else { return false }
        let ab = SilverspotABTest.shared
        ab.onChange = { [weak self] in self?.onChange?() }
        if ab.testing == game.id { ab.cancel() } else if let why = ab.start(game) { LogStore.shared.log("[ab] \(game.title): \(why)") }
        return true
    }
}
#endif
