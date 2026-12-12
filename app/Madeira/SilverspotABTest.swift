// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): measure the experimental speed-ups on one game, off against on, by itself (the game page).
// Silverspot (2026-12-08, later): any one of the start-up switches below, not only experimental-speed.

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
    static let switchRowID = "silverspot.ab.switch"
    /// The switch the game page measures (one for every game, the last chosen).
    static let switchKey = "silverspot.ab.switch"

    /// A switch that changes how a game starts, measured off against on. `what` names it in the row's sentences.
    struct Switch: Equatable {
        let id: String
        let title: String
        let what: String
    }

    /// experimental-speed first: the default, and the one every earlier result measured.
    static let switches = [
        Switch(id: "experimental-speed", title: "Experimental speed-ups", what: "experimental speed-ups"),
        Switch(id: "translation-cache", title: "Keep translated game code", what: "the translation cache"),
        Switch(id: "native-cache", title: "Keep translated ARM64 code", what: "kept ARM64 code"),
        Switch(id: "dxmt-cache-64", title: "Shaders of 64-bit Direct3D 11 games", what: "DXMT's shader cache"),
        Switch(id: "pso-archive", title: "Direct3D 12 pipeline archives", what: "pipeline archives"),
    ]

    static func named(_ id: String?) -> Switch { switches.first { $0.id == id } ?? switches[0] }

    /// Where a result is saved: the game alone for experimental-speed (as before this list), the game and the switch otherwise.
    static func resultID(game: String, switch id: String) -> String { id == switches[0].id ? game : game + "|" + id }

    /// Why `id` cannot be measured: a line that wins over what the measurement sets. `game` is the game's own lines, `config`
    /// bcd.cfg's; the other facts are the switches that keep it on regardless. Nil: it can.
    static func blocked(_ id: String, game: [String: String], config: [String: String], translationCache: Bool,
                        scavenger: Bool, manifest: Bool) -> String? {
        func line(_ key: String, inConfig: Bool = true) -> String? {
            if let v = game[key], !v.isEmpty { return "This game's own settings set \(key); remove that line to measure it." }
            if inConfig, let v = config[key], !v.isEmpty { return "bcd.cfg sets \(key); remove that line to measure it." }
            return nil
        }
        switch id {
        case "translation-cache": return line("env.SILVERSPOT_FEX_IRCACHE")
        case "native-cache":
            guard translationCache else { return "Needs Keep translated game code on (Settings › Storage)." }
            return line("env.SILVERSPOT_FEX_NATIVECACHE", inConfig: false)
        case "dxmt-cache-64":
            if scavenger { return "The shader scavenger keeps it on (shader-scavenge)." }
            return line("env.SILVERSPOT_DXMT_CACHE_64")
        case "pso-archive":
            if manifest { return "Pipelines written down for Prepare keep it on (pso-manifest)." }
            return line("pso-archive")
        default: return nil
        }
    }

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

    /// A run between starts, kept across Silverspot's restarts (SilverspotRelaunch: one game session per run of the app). `original`
    /// is the switch as the player had it ("1", "0", another value of bcd.cfg, or nil: not set).
    struct Saved: Codable, Equatable {
        var game: String
        var sw: String
        var original: String?
        var index: Int
        var samples: [Sample]
        var saved: Double
    }

    static let savedKey = "silverspot.ab.saved"
    static func encode(_ s: Saved) -> Data? { try? JSONEncoder().encode(s) }
    static func decode(_ d: Data?) -> Saved? { d.flatMap { try? JSONDecoder().decode(Saved.self, from: $0) } }

    static func median(_ xs: [Double]) -> Double? {
        guard !xs.isEmpty else { return nil }
        let s = xs.sorted()
        return s.count % 2 == 1 ? s[s.count / 2] : (s[s.count / 2 - 1] + s[s.count / 2]) / 2
    }

    static func one(_ x: Double) -> String { String(format: "%.1f", x) }

    /// Seconds from the launch timeline's "environment" stage (the JIT pool is there) to "loaded", or to the end without it. Every
    /// start after Silverspot opened again waits for JIT first, for however long that takes; that wait is not the switch's doing.
    static func sinceEnvironment(_ stages: [String: Double], total: Double) -> Double {
        max(0, (stages["loaded"] ?? total) - (stages["environment"] ?? 0))
    }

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

    /// How a switch is read, set for one side and put back.
    private struct Lever {
        let save: () -> String?
        let set: (Bool) -> Void
        let restore: (String?) -> Void
    }

    /// A bcd.cfg key. An env line is exported at each start and stays in Silverspot's process after it: gone from bcd.cfg, it goes
    /// from there too.
    private static func configLever(_ key: String, env: String? = nil) -> Lever {
        Lever(save: { MadeiraConfig.get(key) },
              set: { MadeiraConfig.set(key, $0 ? "1" : "0") },
              restore: { old in
                  MadeiraConfig.set(key, old)
                  if let env, old == nil { unsetenv(env) }
              })
    }

    /// A switch of Settings › Storage › Faster starts ("1" or "0" while saved; nil: never set by hand).
    private static func defaultsLever(_ key: String) -> Lever {
        Lever(save: { (UserDefaults.standard.object(forKey: key) as? Bool).map { $0 ? "1" : "0" } },
              set: { UserDefaults.standard.set($0, forKey: key) },
              restore: { old in
                  if let old { UserDefaults.standard.set(old == "1", forKey: key) } else { UserDefaults.standard.removeObject(forKey: key) }
              })
    }

    private static func lever(_ id: String) -> Lever {
        switch id {
        case "translation-cache": return defaultsLever(SilverspotTranslationCache.key)
        case "native-cache": return configLever("env.SILVERSPOT_FEX_NATIVECACHE", env: "SILVERSPOT_FEX_NATIVECACHE")
        case "dxmt-cache-64": return defaultsLever(SilverspotTranslationCache.dxmt64Key)
        case "pso-archive": return defaultsLever(SilverspotTranslationCache.psoArchiveKey)
        default: return configLever("experimental-speed")
        }
    }

    static var chosen: SilverspotAB.Switch {
        get { SilverspotAB.named(UserDefaults.standard.string(forKey: SilverspotAB.switchKey)) }
        set { UserDefaults.standard.set(newValue.id, forKey: SilverspotAB.switchKey) }
    }

    /// Why the chosen switch cannot be measured on the game whose program is `path` (nil: no library entry).
    static func blocked(_ sw: SilverspotAB.Switch, path: String?) -> String? {
        SilverspotAB.blocked(sw.id, game: path.map { GameProfile(windowsPath: $0).values } ?? [:],
                             config: MadeiraConfig.all(), translationCache: SilverspotTranslationCache.on,
                             scavenger: SilverspotShaderScavenge.enabled, manifest: SilverspotPipelineRebuild.enabled)
    }

    private struct Run {
        let game: BCDGame
        let sw: SilverspotAB.Switch
        let lever: Lever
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

    static func result(_ gameID: String, _ sw: SilverspotAB.Switch) -> (value: String, note: String, date: Double)? {
        let id = SilverspotAB.resultID(game: gameID, switch: sw.id)
        guard let d = (UserDefaults.standard.dictionary(forKey: SilverspotAB.resultKey)?[id] as? [String: Any]),
              let v = d["value"] as? String, let n = d["note"] as? String, let t = d["date"] as? Double else { return nil }
        return (v, n, t)
    }

    /// Says why it cannot start, or nil once it started.
    func start(_ game: BCDGame, path: String?) -> String? {
        guard run == nil else { return "Another game is being measured." }
        guard LibraryModel.shared.current == nil else { return "Close the game that is running first." }
        guard SilverspotPrepare.shared.preparing == nil, SilverspotPrepare.shared.queue.isEmpty else { return "A game is being prepared." }
        let sw = Self.chosen
        if let why = Self.blocked(sw, path: path) { return why }
        let lever = Self.lever(sw.id)
        run = Run(game: game, sw: sw, lever: lever, original: lever.save())
        log("\(game.title): measuring \(sw.id), \(SilverspotAB.arms.count) starts of \(Int(SilverspotAB.holdSeconds)) s, off and on in turn")
        begin()
        return nil
    }

    /// At launch (SilverspotRelaunch.resumeAtLaunch): a measurement Silverspot closed for goes on; one saved too long ago puts the
    /// switch back and stops.
    /// Silverspot (2026-12-12): by itself only after the player's "Close Silverspot" (`agreed`); else it asks first.
    func resumeSaved(agreed: Bool) {
        guard run == nil, let saved = SilverspotAB.decode(UserDefaults.standard.data(forKey: SilverspotAB.savedKey)) else { return }
        let sw = SilverspotAB.named(saved.sw), lever = Self.lever(sw.id)
        guard SilverspotRelaunch.fresh(saved: Date(timeIntervalSince1970: saved.saved), now: Date()), saved.index < SilverspotAB.arms.count else {
            lever.restore(saved.original)
            Self.clearSaved()
            log("a measurement of \(sw.id) left from an earlier run of Silverspot, saved too long ago: stopped, the switch put back")
            return
        }
        SilverspotRelaunch.game(saved.game) { game in
            let me = SilverspotABTest.shared
            guard me.run == nil else { return }
            guard let game else {
                lever.restore(saved.original)
                SilverspotABTest.clearSaved()
                me.log("a measurement's game is not in the library: stopped, the switch put back")
                return
            }
            let goOn: @MainActor () -> Void = {
                guard me.run == nil else { return }
                me.run = Run(game: game, sw: sw, lever: lever, original: saved.original, index: saved.index, samples: saved.samples)
                me.log("\(game.title): going on after Silverspot opened again, start \(saved.index + 1) of \(SilverspotAB.arms.count)")
                me.onChange?()
                DispatchQueue.main.asyncAfter(deadline: .now() + (agreed ? 6 : 1)) { MainActor.assumeIsolated { SilverspotABTest.shared.begin() } }
            }
            if agreed { goOn(); return }
            SilverspotRelaunch.confirm("Go on measuring \(game.title)?",
                                       "Silverspot closed in the middle of a measurement (start \(saved.index + 1) of \(SilverspotAB.arms.count)). "
                                       + "The game starts by itself for it.", yes: "Go on", no: "Stop") { yes in
                guard let yes else { return }   // not shown: asked again at the next opening
                if yes { goOn(); return }
                lever.restore(saved.original)
                SilverspotABTest.clearSaved()
                me.log("\(game.title): the measurement left from an earlier run was stopped by the player, the switch put back")
            }
        }
    }

    private func save(_ r: Run) {
        UserDefaults.standard.set(SilverspotAB.encode(.init(game: r.game.id, sw: r.sw.id, original: r.original, index: r.index, samples: r.samples,
                                                            saved: Date().timeIntervalSince1970)), forKey: SilverspotAB.savedKey)
    }

    private static func clearSaved() { UserDefaults.standard.removeObject(forKey: SilverspotAB.savedKey) }

    func cancel() {
        guard let r = run else { return }
        log("\(r.game.title): stopped by the player after \(r.samples.count) start(s)")
        restore(r)
        Self.clearSaved()
        run = nil
        timer?.invalidate(); timer = nil
        if LibraryModel.shared.current != nil { LibraryModel.shared.requestQuit() }
        onChange?()
    }

    private func restore(_ r: Run) { r.lever.restore(r.original) }

    private func begin() {
        guard var r = run else { return }
        save(r)
        if SilverspotRelaunch.needed {   // one Wine session per run of the app (SilverspotRelaunch.swift): the start after it opens again
            timer?.invalidate(); timer = nil
            log("\(r.game.title): start \(r.index + 1) of \(SilverspotAB.arms.count) waits for Silverspot to open again")
            SilverspotRelaunch.ask(SilverspotRelaunch.message(
                done: r.index == 0 ? "To measure \(r.game.title), Silverspot needs a fresh start."
                                   : "Measuring \(r.game.title): \(r.index) of \(SilverspotAB.arms.count) starts done.",
                next: "the next start begins"))
            onChange?()
            return
        }
        let on = SilverspotAB.arms[r.index]
        r.lever.set(on)
        r.startedAt = Date(); r.running = nil; r.quitAsked = nil; r.ended = nil
        run = r
        log("\(r.game.title): start \(r.index + 1) of \(SilverspotAB.arms.count), \(r.sw.id) \(on ? "on" : "off")")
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
                                       toLoaded: SilverspotAB.sinceEnvironment(rec.stages, total: rec.total), stutters: slow,
                                       seconds: rec.sessionSeconds, code: code)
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
        Self.clearSaved()
        run = nil
        let s = SilverspotAB.summary(r.samples)
        var all = UserDefaults.standard.dictionary(forKey: SilverspotAB.resultKey) ?? [:]
        all[SilverspotAB.resultID(game: r.game.id, switch: r.sw.id)] = ["value": s.value, "note": s.note, "date": Date().timeIntervalSince1970,
                                                                         "switch": r.sw.id]
        UserDefaults.standard.set(all, forKey: SilverspotAB.resultKey)
        log("\(r.game.title), \(r.sw.id): \(s.value). \(s.note)")
        onChange?()
    }
}

extension BCDGamePageLive {
    /// The game page's Faster starts rows: which switch, then measure, stop, or the last result.
    func silverspotABRows(_ game: BCDGame) -> [BCDGameSetting] {
        let ab = SilverspotABTest.shared, sw = SilverspotABTest.chosen
        let pick = BCDGameSetting(
            id: SilverspotAB.switchRowID, title: "What to measure",
            kind: .choice(SilverspotAB.switches.map { BCDGameChoice(value: $0.id, label: $0.title) }),
            value: sw.id, defaultValue: SilverspotAB.switches[0].id,
            note: "The switch the measurement below turns off and on in turn. Your own setting comes back afterwards.",
            locked: ab.testing != nil ? "A game is being measured." : nil)
        if ab.testing == game.id {
            return [pick, BCDGameSetting(id: SilverspotAB.rowID, title: "Stop measuring", kind: .action,
                                         note: "Silverspot starts the game \(SilverspotAB.arms.count) times, \(sw.what) off and on in turn, and closes it each time by itself. Keep Silverspot in front.")]
        }
        let last = SilverspotABTest.result(game.id, sw)
        let blocked = SilverspotABTest.blocked(sw, path: entry(for: game)?.windowsPath)
        return [pick, BCDGameSetting(
            id: SilverspotAB.rowID, title: "Measure \(sw.what)", kind: .action,
            note: last.map { "\($0.value) (\(BCDFormat.dateTime(Date(timeIntervalSince1970: $0.date)))). \($0.note)" }
                ?? "Starts the game \(SilverspotAB.arms.count) times, \(sw.what) off and on in turn, \(Int(SilverspotAB.holdSeconds)) s each, and compares them. About 12 minutes.",
            locked: blocked,
            question: BCDGameQuestion(
                title: "Measure \(game.title)?",
                message: "Silverspot starts the game \(SilverspotAB.arms.count) times and closes it by itself each time. Keep Silverspot in front and leave the game alone: the result compares how fast it reaches steady frames and how much it stutters, with \(sw.what) off and on. Silverspot starts one game each time it opens, so between starts it asks you to close it and open it again; the next start then begins by itself. Your setting comes back afterwards.",
                confirm: "Measure", destructive: false))]
    }

    /// The switch row: true when `setting` was it.
    func silverspotABChoose(_ setting: String, to value: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotAB.switchRowID else { return false }
        if SilverspotABTest.shared.testing == nil { SilverspotABTest.chosen = SilverspotAB.named(value) }
        onChange?()
        return true
    }

    func silverspotABSet(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotAB.rowID else { return false }
        let ab = SilverspotABTest.shared
        ab.onChange = { [weak self] in self?.onChange?() }
        if ab.testing == game.id { ab.cancel() } else if let why = ab.start(game, path: entry(for: game)?.windowsPath) { LogStore.shared.log("[ab] \(game.title): \(why)") }
        return true
    }
}
#endif
