// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-01): Prepare for a fast start.
//
// The translation cache (SilverspotSettingsRows.swift, tools/patch-fex-ios-ircache.py) keeps every block of a game's code FEX has
// translated, so the second start skips that work. Preparing does the first start for the player: the game starts as usual, may be
// left alone with the screen locked (it keeps running in the background with its sound off, as Settings › Memory & performance ›
// In the background does, held under the same CPU cap), and Silverspot closes it by itself once it stops translating new code: three
// minutes at least, then a minute and a half in which the cache did not grow, and twenty minutes at most. What was translated stays;
// the next real start of the game begins with it. In the background iOS lets the game do CPU work only (loading, translating,
// decompressing); its first frames wait until Silverspot is on the screen again, so a game that loads while it draws gets further
// when the screen stays on.
//
// Log tag: [prepare].

import Foundation
import UIKit
import UserNotifications

@MainActor final class SilverspotPrepare {
    static let shared = SilverspotPrepare()

    /// Minutes the prepared game may keep running in the background, and the bounds of a run.
    static let backgroundMinutes = 25
    static let minimumSeconds: TimeInterval = 180
    static let quietSeconds: TimeInterval = 90
    static let maximumSeconds: TimeInterval = 20 * 60
    /// Silverspot (2026-12-21): the ahead-of-time stage writes its count at least once a second while it compiles; this long without a new
    /// block start (Wine's start and the scan of the game's files included) and it is stuck.
    static let aotStallSeconds: TimeInterval = 180

    private struct Run {
        let gameID: String
        let title: String
        var asked: Date
        let game: BCDGame
        var aot: SilverspotAOT.Plan?   // Silverspot (2026-12-06, roadmap C4b): the ahead-of-time stage runs first
        var aotCompiled = -1   // the stage's last count seen (-1: none yet); lastGrowth is when it last moved
        var started: Date?
        var lastGrowth: Date?
        var cacheBytes: Int64 = 0
        var quitAsked: Date?
    }

    private var run: Run? {
        didSet { if run == nil, oldValue != nil, !queue.isEmpty { startQueued(after: 8) } }   // Prepare every game: the next one
    }
    private var timer: Timer?
    /// Silverspot (2026-12-21): the stage's counts with their times (the last 10 minutes), and what the game page shows from them.
    private var meter: (stage: String, samples: [(at: Date, done: Double)])?
    private var shown: (gameID: String, at: Date, progress: BCDPrepareProgress)?
    /// What the game page's row says for a game, by game id (the last run's outcome).
    private(set) var notes: [String: String] = [:]
    var onChange: (() -> Void)?

    static let rowID = "silverspot.prepare.run"
    private static let preparedKey = "silverspot.prepare.done"

    var preparing: String? { run?.gameID }

    /// When the game was last prepared (or played far enough to count), nil if never.
    static func preparedAt(_ gameID: String) -> Date? {
        (UserDefaults.standard.dictionary(forKey: preparedKey)?[gameID] as? Double).map(Date.init(timeIntervalSince1970:))
    }

    private static func markPrepared(_ gameID: String) {
        var all = UserDefaults.standard.dictionary(forKey: preparedKey) ?? [:]
        all[gameID] = Date().timeIntervalSince1970
        UserDefaults.standard.set(all, forKey: preparedKey)
        SilverspotReadiness.notePrepared(gameID)   // this build, so an app update shows on the readiness row (SilverspotReadiness.swift)
    }

    private func log(_ line: String) { LogStore.shared.log("[prepare] " + line) }

    // MARK: After a download

    /// Steam games downloaded and not prepared yet, newest last: prepared when Silverspot is in front and nothing runs. Saved, so a
    /// download that ended while iOS later closed Silverspot in the background is still prepared at the next opening (within a day).
    private var pending: [Int] = [] {
        didSet {
            UserDefaults.standard.set(pending.isEmpty ? nil : ["ids": pending, "saved": Date().timeIntervalSince1970] as [String: Any],
                                      forKey: Self.pendingKey)
        }
    }
    private static let pendingKey = "silverspot.prepare.pending"
    private static let pendingMaxAge: TimeInterval = 24 * 3600
    private var activeWatch: NSObjectProtocol?

    private init() {
        if let d = UserDefaults.standard.dictionary(forKey: Self.pendingKey), let ids = d["ids"] as? [Int], let t = d["saved"] as? Double {
            let age = Date().timeIntervalSince1970 - t
            if age >= 0, age <= Self.pendingMaxAge { pending = ids } else { UserDefaults.standard.removeObject(forKey: Self.pendingKey) }
        }
        activeWatch = NotificationCenter.default.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main) { _ in
            MainActor.assumeIsolated { SilverspotPrepare.shared.startPending(after: 4); SilverspotPrepare.shared.startQueued(after: 5) }
        }
    }

    /// A Steam download finished (SteamDownloadBackground.downloadEnded).
    func downloaded(appID: Int, name: String) {
        guard SilverspotTranslationCache.afterDownload else { return }
        pending.removeAll { $0 == appID }
        pending.append(appID)
        log("\(name) finished downloading; preparing it for a fast start when Silverspot is in front and nothing runs")
        if UIApplication.shared.applicationState == .active { startPending(after: 3) }
        else { Self.notify("\(name) is downloaded", "Open Silverspot to prepare it for a fast first start.") }
    }

    /// The download question is on screen (one at a time).
    private var askingPending = false

    /// Silverspot (2026-12-12): asks before it starts the game; a game never starts by itself because its download ended.
    private func startPending(after seconds: Double) {
        guard !pending.isEmpty, !askingPending else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) {
            MainActor.assumeIsolated {
                let me = SilverspotPrepare.shared
                guard !me.askingPending, me.run == nil, me.queue.isEmpty, LibraryModel.shared.current == nil,
                      UIApplication.shared.applicationState == .active, !SilverspotRelaunch.startingAfterLaunch,
                      let appID = me.pending.last else { return }
                guard let game = BCDLiveStore.shared.store.games.first(where: { $0.id == BCDLiveID.steam(appID) }), game.state.isInstalled else {
                    guard !BCDLiveStore.shared.store.games.isEmpty else { return }   // the library has not loaded yet: at the next visit
                    me.pending.removeAll { $0 == appID }
                    me.log("Steam app \(appID) is not in the library as installed; not prepared")
                    return
                }
                me.askingPending = true
                SilverspotRelaunch.confirm("Prepare \(game.title) now?",
                                           "It finished downloading. Silverspot starts it once with its sound off and closes it by itself "
                                           + "(3 to 20 minutes), so it opens fast when you play. You can lock your phone meanwhile. "
                                           + "Later: its page › Faster starts.", yes: "Prepare") { yes in
                    me.askingPending = false
                    guard let yes else { return }   // not shown: asked again at the next visit
                    me.pending.removeAll { $0 == appID }
                    guard yes else { me.log("\(game.title): the player said not now; not prepared after its download"); return }
                    me.start(game, title: game.title)
                }
            }
        }
    }

    // MARK: Every game (Silverspot, 2026-12-08; SilverspotPrepareQueue.swift)

    /// The games "Prepare every game" still has to start, in order. Saved across Silverspot's restarts (SilverspotRelaunch).
    private(set) var queue: [String] = [] { didSet { saveQueue() } }
    /// The game whose ahead-of-time stage ran before Silverspot had to open again: it starts at once, without the stages.
    private var warm: String? { didSet { saveQueue() } }
    /// "Close Silverspot to restart?" asked in this run of the app for what is waiting (asked once; a tap asks again).
    private var askedRelaunch = false
    private static let queueKey = "silverspot.prepare.queue"

    private func saveQueue() {
        guard !queue.isEmpty || warm != nil else { UserDefaults.standard.removeObject(forKey: Self.queueKey); return }
        UserDefaults.standard.set(SilverspotPrepareQueue.encode(.init(ids: queue, warm: warm, saved: Date().timeIntervalSince1970)),
                                  forKey: Self.queueKey)
    }

    /// At launch (SilverspotRelaunch.resumeAtLaunch): what was left when Silverspot closed goes on, unless it was saved too long ago.
    /// Silverspot (2026-12-12): by itself only after the player's "Close Silverspot" (`agreed`); else it asks first.
    func resumeSaved(agreed: Bool) {
        guard run == nil, queue.isEmpty, let saved = SilverspotPrepareQueue.decode(UserDefaults.standard.data(forKey: Self.queueKey)) else {
            startPending(after: 4)   // downloads that ended before Silverspot closed (didBecomeActive may have come before this object)
            return
        }
        let n = saved.ids.count
        let goOn: @MainActor () -> Void = {
            let me = SilverspotPrepare.shared
            guard me.run == nil, me.queue.isEmpty else { return }
            me.warm = saved.warm
            me.queue = saved.ids
            me.log("going on after Silverspot opened again: \(n) game(s) to prepare" + (saved.warm != nil ? ", the first already translated ahead of time" : ""))
            me.onChange?()
            me.startQueued(after: agreed ? 6 : 1)
        }
        switch SilverspotRelaunch.atLaunch(fresh: n > 0 && SilverspotRelaunch.fresh(saved: Date(timeIntervalSince1970: saved.saved), now: Date()),
                                           agreed: agreed) {
        case .drop:
            log("\(n) game(s) left from an earlier run of Silverspot, saved too long ago; not started")
            UserDefaults.standard.removeObject(forKey: Self.queueKey)
            startPending(after: 4)
        case .start: goOn()
        case .ask:
            SilverspotRelaunch.confirm("Go on preparing \(n == 1 ? "1 game" : "\(n) games")?",
                                       "Silverspot closed before \(n == 1 ? "it was" : "they were") prepared. "
                                       + "\(n == 1 ? "It starts" : "Each starts") by itself with its sound off and closes when its code is translated.",
                                       yes: "Go on", no: "Stop") { yes in
                guard let yes else { return }   // not shown: asked again at the next opening
                if yes { goOn(); return }
                SilverspotPrepare.shared.log("\(n) game(s) left from an earlier run of Silverspot: stopped by the player")
                UserDefaults.standard.removeObject(forKey: Self.queueKey)
            }
        }
    }

    /// The games the queue would take now.
    static func candidates() -> [String] {
        let games = BCDLiveStore.shared.store.games.map {
            SilverspotPrepareQueue.Candidate(id: $0.id, title: $0.title, installed: $0.state.isInstalled, lastPlayed: $0.lastPlayed,
                                             preparedAt: preparedAt($0.id), stale: SilverspotRewarm.isMarked($0.id))
        }
        return SilverspotPrepareQueue.order(games)
    }

    func prepareAll() {
        askedRelaunch = false
        queue = Self.candidates().filter { $0 != run?.gameID }
        log("every game: \(queue.count) to prepare, one after another")
        onChange?()
        if run == nil { startQueued(after: 1) }
    }

    func stopAll() {
        let left = queue.count
        queue.removeAll()
        if left > 0 { log("every game: stopped by the player, \(left) not started") }
        cancel()
        onChange?()
    }

    private func startQueued(after seconds: Double) {
        guard !queue.isEmpty else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) {
            MainActor.assumeIsolated {
                let me = SilverspotPrepare.shared
                guard me.run == nil, LibraryModel.shared.current == nil, UIApplication.shared.applicationState == .active,
                      SilverspotABTest.shared.testing == nil, let first = me.queue.first else { return }
                if SilverspotRelaunch.needed {   // one Wine session per run of the app: the next game after Silverspot opens again
                    if !me.askedRelaunch {
                        me.askedRelaunch = true
                        let n = me.queue.count
                        SilverspotRelaunch.ask(SilverspotRelaunch.message(done: "Preparing: \(n) game\(n == 1 ? "" : "s") to go.", next: "the next one starts"))
                    }
                    return
                }
                SilverspotRelaunch.game(first) { _ in SilverspotPrepare.shared.takeNext() }   // after the library loaded (at launch)
            }
        }
    }

    /// The queue's next installed game.
    private func takeNext() {
        guard run == nil, LibraryModel.shared.current == nil, SilverspotABTest.shared.testing == nil else { return }
        while !queue.isEmpty {
            let id = queue.removeFirst()
            guard let game = BCDLiveStore.shared.store.games.first(where: { $0.id == id }), game.state.isInstalled else {
                if warm == id { warm = nil }
                continue
            }
            log("next: \(game.title), \(queue.count) after it")
            if warm == id {
                warm = nil
                run = Run(gameID: game.id, title: game.title, asked: Date(), game: game)
                SilverspotPrepareTask.shared.begin(title: game.title)
                warmRun(game, title: game.title, aheadOfTime: false)
            } else {
                start(game, title: game.title)
            }
            break
        }
        onChange?()
    }

    private func say(_ gameID: String, _ text: String) {
        notes[gameID] = text
        onChange?()
    }

    /// Starts the game to fill the translation cache. Says why when it cannot.
    func start(_ game: BCDGame, title: String) {
        guard run == nil else { say(game.id, "Another game is being prepared."); return }
        guard LibraryModel.shared.current == nil else { say(game.id, "Close the game that is running first."); return }
        if SilverspotRelaunch.needed {   // one Wine session per run of the app (SilverspotRelaunch.swift): first in line after it opens again
            queue = SilverspotPrepareQueue.front(game.id, of: queue)
            askedRelaunch = true
            say(game.id, "Waiting for Silverspot to open again.")
            SilverspotRelaunch.ask(SilverspotRelaunch.message(done: "To prepare \(title), Silverspot needs a fresh start.", next: "\(title) is prepared"))
            return
        }
        if !SilverspotTranslationCache.on {
            SilverspotTranslationCache.on = true
            log("turned the translation cache on to prepare \(title)")
        }
        run = Run(gameID: game.id, title: title, asked: Date(), game: game)
        SilverspotPrepareTask.shared.begin(title: title)   // iOS 26: the system's progress view with Cancel
        if fetchNativeEngine(game, title: title) { return }   // Silverspot N7: Godot's ARM64 build first; afterEngine follows
        if rebuildPipelines(game, title: title) { return }   // Silverspot S6: saved pipelines first; afterPipelines follows
        afterPipelines(game, title: title)
    }

    /// After the engine stage (roadmap N7): the pipeline stage, then the rest.
    private func afterEngine(_ game: BCDGame, title: String) {
        if rebuildPipelines(game, title: title) { return }
        afterPipelines(game, title: title)
    }

    /// Roadmap N7 and N4 (SilverspotGodotLane.swift, SilverspotDotnetLane.swift): a game on the Godot or the .NET lane gets its ARM64
    /// engine or runtime first, when the game page found it missing. True while that runs; the other stages follow, also when it
    /// failed (the game then runs emulated).
    private func fetchNativeEngine(_ game: BCDGame, title: String) -> Bool {
        let finished: (Error?) -> Void = { [weak self] error in
            guard let self, let current = self.run, current.gameID == game.id else { return }
            if let e = error, e is CancellationError || (e as? URLError)?.code == .cancelled {
                self.run = nil
                SilverspotPrepareTask.shared.end(success: false)
                self.say(game.id, "Stopped.")
                return
            }
            if let e = error { self.log("\(title): its ARM64 engine was not downloaded (\(e.localizedDescription)); it runs emulated") }
            self.afterEngine(game, title: title)
        }
        if let b = SilverspotGodotLane.wanted[game.id], !SilverspotGodotLane.installed(b) {
            log("\(title): downloading \(b.words) for ARM64 first")
            say(game.id, "Downloading \(b.words) for ARM64… You can lock your phone.")
            SilverspotGodotDownload.shared.start(b) { result in
                if case .failure(let e) = result { finished(e) } else { finished(nil) }
            }
            return true
        }
        if let channel = SilverspotDotnetLane.wanted[game.id], SilverspotDotnetLane.installed(channel) == nil {
            log("\(title): downloading .NET \(channel) for ARM64 first")
            say(game.id, "Downloading .NET \(channel) for ARM64… You can lock your phone.")
            SilverspotDotnetDownload.shared.start(channel) { result in
                if case .failure(let e) = result { finished(e) } else { finished(nil) }
            }
            return true
        }
        return false
    }

    /// After the pipeline stage: the shader stage (roadmap S7), then the warm run.
    private func afterPipelines(_ game: BCDGame, title: String) {
        if convertShaders(game, title: title) { return }   // Silverspot S7: its shaders next; warmRun follows
        warmRun(game, title: title)
    }

    /// The run that starts the game (after the pipeline and shader stages, when there were any).
    private func warmRun(_ game: BCDGame, title: String, aheadOfTime: Bool = true) {
        guard var current = run, current.gameID == game.id else { return }
        current.asked = Date()   // the 3 minutes the game has to start count from here
        run = current
        // Roadmap C4b: with SilverspotAOT on, the game's code is first translated without running it (SilverspotAOT.swift).
        if aheadOfTime, SilverspotAOT.enabled, case .steam(let appID)? = BCDLiveID.parse(game.id),
           let installed = SteamGamesModel.shared.games.first(where: { $0.id == appID }),
           let plan = SilverspotAOT.plan(for: LibraryModel.shared.steamEntry(installed, title: title)), !SilverspotAOT.stalled(plan) {
            run?.aot = plan
            SilverspotAOT.arm(plan)
            log("\(title): translating its code ahead of time first (silverspot-aot.exe), then starting it")
            say(game.id, "Translating its code ahead of time… You can lock your phone; the game starts by itself afterwards.")
        } else {
            log("\(title): starting it to translate its code (closed by itself when done)")
            say(game.id, "Starting… You can lock your phone: Silverspot closes the game by itself when it is ready.")
        }
        BCDLiveStore.shared.play(game)
        timer?.invalidate()
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.tick() }
        }
    }

    /// Stops preparing (the game page's row while it runs): the game is asked to close.
    func cancel() {
        queue.removeAll()   // stopping one game stops "Prepare every game" too
        warm = nil
        guard let run else { return }
        if SilverspotGodotDownload.shared.running != nil {   // Silverspot N7: the download stops; its end clears the run
            log("\(run.title): stopped by the player while downloading Godot")
            SilverspotGodotDownload.shared.cancel()
            return
        }
        if SilverspotDotnetDownload.shared.running != nil {   // Silverspot N4: the same for the .NET runtime
            log("\(run.title): stopped by the player while downloading .NET")
            SilverspotDotnetDownload.shared.cancel()
            return
        }
        if SilverspotPipelineRebuild.running {   // Silverspot S6: the rebuild stops between pipelines; its end clears the run
            log("\(run.title): stopped by the player while rebuilding pipelines")
            SilverspotPipelineRebuild.cancel()
            return
        }
        if SilverspotShaderScavenge.running {   // Silverspot S7: the conversion stops between files; its end clears the run
            log("\(run.title): stopped by the player while converting shaders")
            SilverspotShaderScavenge.cancel()
            return
        }
        if run.aot != nil, run.started == nil { SilverspotAOT.disarm() }
        log("\(run.title): stopped by the player")
        finish(prepared: false, reason: "Stopped. What was translated so far is kept.")
    }

    /// Roadmap S6 (SilverspotPipelineRebuild.swift): the game's written-down pipelines are compiled first. True while that runs; the
    /// warm run follows, unless the pipelines were all that an iOS or GPU update left stale.
    private func rebuildPipelines(_ game: BCDGame, title: String) -> Bool {
        guard SilverspotPipelineRebuild.enabled else { return false }
        let folders = SilverspotPipelineRebuild.folders(for: game)
        guard !folders.isEmpty else { return false }
        log("\(title): compiling its written-down pipelines first (\(folders.count) manifest(s))")
        say(game.id, "Rebuilding its saved pipelines… You can lock your phone.")
        SilverspotPipelineRebuild.start(folders: folders, progress: { done, total in
            SilverspotPrepareTask.shared.pipelineProgress(done: done, total: total)
            SilverspotPrepare.shared.measure(game.id, stage: "Rebuilding saved pipelines", done: Double(done), total: Double(total),
                                             detail: "\(Self.grouped(Int(done))) of \(Self.grouped(Int(total)))", after: Self.warmGuess)
        }) { [weak self] outcome in
            guard let self, let current = self.run, current.gameID == game.id else { return }
            self.log("\(title): pipelines: " + outcome.summary)
            if let pairs = outcome.pairs { self.log("\(title): shared shaders (roadmap S4): " + pairs.summary) }
            if outcome.stopped {
                self.run = nil
                SilverspotPrepareTask.shared.end(success: false)
                self.say(game.id, "Stopped. The pipelines rebuilt so far are kept.")
                return
            }
            // After an iOS or GPU update only the pipelines were stale: the code translated before still holds.
            if SilverspotRewarm.isMarked(game.id), outcome.complete, Self.preparedAt(game.id) != nil {
                let why = SilverspotRewarm.why
                SilverspotRewarm.warmed(game.id)
                self.run = nil
                SilverspotPrepareTask.shared.end(success: true)
                self.say(game.id, "Ready again after \(why): \(outcome.built) pipelines rebuilt. Nothing else needed redoing.")
                Self.notify("\(title) is ready", "Its pipelines were rebuilt after \(why).")
                return
            }
            self.afterPipelines(game, title: title)
        }
        return true
    }

    /// Roadmap S7 (SilverspotShaderScavenge.swift): the game's Direct3D 10 and 11 shaders are converted into DXMT's cache first.
    /// True while that runs; the warm run follows.
    private func convertShaders(_ game: BCDGame, title: String) -> Bool {
        guard SilverspotShaderScavenge.enabled, let folder = SilverspotShaderScavenge.installFolder(for: game) else { return false }
        log("\(title): converting its Direct3D 10 and 11 shaders first")
        say(game.id, "Converting its shaders… You can lock your phone.")
        SilverspotShaderScavenge.start(folder: folder, gameID: game.id, progress: { converted, files, total in
            SilverspotPrepareTask.shared.shaderProgress(converted: converted, files: files, total: total)
            SilverspotPrepare.shared.measure(game.id, stage: "Converting shaders", done: Double(files), total: Double(total),
                                             detail: "\(Self.grouped(Int(converted))) converted", after: Self.warmGuess)
        }) { [weak self] job, outcome in
            guard let self, let current = self.run, current.gameID == game.id else { return }
            if let job { self.log("\(title): shaders (\(job.programs.joined(separator: ", ")), Metal \(job.metal)): " + outcome.summary) }
            if outcome.stopped {
                self.run = nil
                SilverspotPrepareTask.shared.end(success: false)
                self.say(game.id, "Stopped. The shaders converted so far are kept.")
                return
            }
            self.warmRun(game, title: title)
        }
        return true
    }

    private func tick() {
        guard var current = run else { timer?.invalidate(); timer = nil; return }
        defer { onChange?() }   // Silverspot (2026-12-21): the game's page redraws its progress (BCDPrepareProgressBlock)
        let now = Date()
        let running = LibraryModel.shared.current != nil
        guard let started = current.started else {
            if running {
                current.started = now
                current.lastGrowth = now
                current.cacheBytes = Self.cacheBytes()
                run = current
                keepRunningInBackground()
                LibraryModel.shared.sessionMessage = current.aot != nil
                    ? "Translating \(current.title)'s code ahead of time. You can lock your phone; the game starts by itself afterwards."
                    : "Preparing \(current.title) for a fast start. You can lock your phone; Silverspot closes the game when it is ready."
                log("\(current.title): running; translation cache \(current.cacheBytes / 1024) KB")
            } else if now.timeIntervalSince(current.asked) > 180 {
                log("\(current.title): the game did not start within 3 min; not prepared")
                self.run = nil
                SilverspotPrepareTask.shared.end(success: false)
                timer?.invalidate(); timer = nil
                say(current.gameID, "The game did not start. Try Play once, then prepare it.")
            }
            return
        }
        if !running, let plan = current.aot {
            // The ahead-of-time stage ended: by itself (done, or stopped for memory or storage; the next Prepare continues it), or
            // stopped by the player. Then the game itself starts, unless the player stopped Prepare.
            let outcome = SilverspotAOT.outcome(plan), counts = SilverspotAOT.progress(plan)
            log("\(current.title): ahead-of-time stage ended after \(Int(now.timeIntervalSince(started))) s: \(outcome.done) modules done, "
                + "\(outcome.skipped) skipped, \(counts?.compiled ?? 0) of \(counts?.starts ?? 0) block starts handled")
            if current.quitAsked != nil, current.aotCompiled != -2 {
                self.run = nil
                SilverspotPrepareTask.shared.end(success: false)
                timer?.invalidate(); timer = nil
                return
            }
            if SilverspotRelaunch.needed {   // the stage was this run's Wine session: the game after Silverspot opens again
                askedRelaunch = true
                warm = current.gameID
                queue = SilverspotPrepareQueue.front(current.gameID, of: queue)
                self.run = nil
                SilverspotPrepareTask.shared.end(success: true)
                timer?.invalidate(); timer = nil
                let stalled = current.aotCompiled == -2
                say(current.gameID, stalled ? "The game starts when Silverspot opens again; it translates its code while it runs."
                                            : "Translated ahead of time. The game starts when Silverspot opens again.")
                SilverspotRelaunch.ask(SilverspotRelaunch.message(done: stalled ? "The ahead-of-time step for \(current.title) stopped moving and was ended."
                                                                                : "\(current.title)'s code is translated ahead of time.",
                                                                  next: "the game starts to finish preparing it"))
                return
            }
            current.aot = nil; current.started = nil; current.lastGrowth = nil; current.asked = now
            current.quitAsked = nil; current.aotCompiled = -1   // a stage ended for a stall asked to close; the game's run is watched afresh
            run = current
            say(current.gameID, "Translated ahead of time. Starting the game… You can lock your phone.")
            let game = current.game
            DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
                MainActor.assumeIsolated { if SilverspotPrepare.shared.preparing == game.id { BCDLiveStore.shared.play(game) } }
            }
            return
        }
        if !running {
            // The game ended (by itself, by the player, or after Silverspot asked it to).
            let enough = now.timeIntervalSince(started) >= 60
            log("\(current.title): the game ended after \(Int(now.timeIntervalSince(started))) s" + (enough ? "; prepared" : ""))
            if enough { Self.markPrepared(current.gameID) }
            self.run = nil
            SilverspotPrepareTask.shared.end(success: enough)
            timer?.invalidate(); timer = nil
            say(current.gameID, enough ? "Prepared. Its next start reuses the code translated now." : "The game closed before it got far. Try again.")
            if enough { Self.notify("\(current.title) is ready", "Its next start reuses the code Silverspot translated.") }
            return
        }
        if let asked = current.quitAsked {
            // Asked to close 20 s ago and still running: end the session the way "End the game now" does.
            if now.timeIntervalSince(asked) > 20 {
                current.quitAsked = .distantFuture
                run = current
                log("\(current.title): still running 20 s after the close request; ending the session")
                DispatchQueue.global(qos: .userInitiated).async { _ = wine_session_dock_game_quit(0) }
            }
            return
        }
        if let plan = current.aot {
            // The ahead-of-time stage ends by itself; no time limit while it moves (the checkpoint keeps what was done if iOS stops it).
            let counts = SilverspotAOT.progress(plan)
            SilverspotPrepareTask.shared.aotProgress(compiled: counts?.compiled ?? 0, starts: counts?.starts ?? 0)
            if let counts, counts.starts > 0 {
                measure(current.gameID, stage: "Translating ahead of time", done: Double(counts.compiled), total: Double(counts.starts),
                        detail: "\(Self.grouped(counts.compiled)) of \(Self.grouped(counts.starts)) blocks", after: Self.warmGuess)
            }
            // Silverspot (2026-12-21): one that stops moving is ended, like a game that does not close: on the device it stopped for good on
            // its first block ("compiled 0" for an hour, nothing on screen). The game's own run follows (after Silverspot opens again) and
            // translates what the game uses; this build does not start the stage for this game again.
            let compiled = counts?.compiled ?? 0
            if compiled != current.aotCompiled {
                if current.aotCompiled >= 0 { current.lastGrowth = now }
                current.aotCompiled = compiled
                run = current
            }
            let still = now.timeIntervalSince(current.lastGrowth ?? started)
            if still >= Self.aotStallSeconds {
                log("\(current.title): the ahead-of-time stage handled no block start for \(Int(still)) s (\(compiled) so far); ending it, "
                    + "the game's own run translates the rest")
                SilverspotAOT.markStalled(plan)
                current.quitAsked = .distantFuture
                current.aotCompiled = -2   // ended for a stall: the game follows, as after a stage that ended by itself
                run = current
                DispatchQueue.global(qos: .userInitiated).async { _ = wine_session_dock_game_quit(0) }
            }
            return
        }
        let bytes = Self.cacheBytes()
        if bytes > current.cacheBytes { current.cacheBytes = bytes; current.lastGrowth = now }
        run = current
        let elapsed = now.timeIntervalSince(started)
        let quiet = now.timeIntervalSince(current.lastGrowth ?? started)
        SilverspotPrepareTask.shared.progress(elapsed: elapsed, cap: Self.maximumSeconds)
        if (elapsed >= Self.minimumSeconds && quiet >= Self.quietSeconds) || elapsed >= Self.maximumSeconds {
            log("\(current.title): done after \(Int(elapsed)) s (cache \(bytes / 1024) KB, no new code for \(Int(quiet)) s); closing the game")
            Self.markPrepared(current.gameID)
            finish(prepared: true, reason: "Prepared. Its next start reuses the code translated now.")
        }
    }

    private func finish(prepared: Bool, reason: String) {
        guard var current = run else { return }
        current.quitAsked = Date()
        run = current
        say(current.gameID, reason)
        LibraryModel.shared.requestQuit()
        if prepared { Self.notify("\(current.title) is ready", "Its next start reuses the code Silverspot translated.") }
    }

    /// The session keeps running in the background with its sound off: the running game's own lines (the file
    /// MADEIRA_CFG_GAME names, read by BackgroundRun while the session runs) get background-run and background-sound, in a copy
    /// of their own, so the game's file is never changed.
    private func keepRunningInBackground() {
        let extra = "\n# Silverspot: Prepare for a fast start\nbackground-run = \(Self.backgroundMinutes)\nbackground-sound = 0\n"
        let base = getenv("MADEIRA_CFG_GAME").map { String(cString: $0) }
        let text = (base.flatMap { try? String(contentsOfFile: $0, encoding: .utf8) } ?? "") + extra
        guard let url = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("silverspot-prepare.cfg") else { return }
        do {
            try text.write(to: url, atomically: true, encoding: .utf8)
            setenv("MADEIRA_CFG_GAME", url.path, 1)
        } catch {
            log("cannot keep the game running in the background: \(error.localizedDescription)")
        }
    }

    nonisolated static func cacheBytes() -> Int64 {
        guard let folder = SilverspotFastLoad.translationCacheFolder,
              let files = try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.fileSizeKey]) else { return 0 }
        return files.reduce(Int64(0)) { $0 + Int64((try? $1.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0) }
    }

    private static func notify(_ title: String, _ body: String) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "silverspot.prepare", content: content, trigger: nil))
    }
}

// MARK: Progress and the time left (Silverspot, 2026-12-21)

extension SilverspotPrepare {
    /// What the game's own run usually takes after an earlier stage: its minimum and the quiet stretch that ends it.
    static let warmGuess: TimeInterval = minimumSeconds + quietSeconds

    /// 469463 as "469,463" (no formatter: the page's words are built from numbers).
    static func grouped(_ n: Int) -> String {
        let digits = String(abs(n))
        var out = ""
        for (i, c) in digits.enumerated() {
            if i > 0, (digits.count - i) % 3 == 0 { out.append(",") }
            out.append(c)
        }
        return (n < 0 ? "-" : "") + out
    }

    /// A stage's count: kept with its time, and the estimate made from the rate over the last 10 minutes (at least 20 s of it), plus
    /// `after` for what follows the stage (the game's own run).
    func measure(_ gameID: String, stage: String, done: Double, total: Double, detail: String?, after: TimeInterval = 0) {
        let now = Date()
        if meter?.stage != stage { meter = (stage, []) }
        meter?.samples.append((now, done))
        meter?.samples.removeAll { now.timeIntervalSince($0.at) > 600 }
        var left = "Estimating time left"
        if let first = meter?.samples.first, let last = meter?.samples.last {
            let span = last.at.timeIntervalSince(first.at)
            if span >= 20, last.done > first.done {
                let rate = (last.done - first.done) / span
                left = "About " + BCDFormat.duration(max(0, total - done) / rate + after) + " left"
            }
        }
        shown = (gameID, now, BCDPrepareProgress(stage: stage, detail: detail, fraction: total > 0 ? done / total : nil, left: left))
    }

    /// The game page's progress for the game being prepared, nil for any other.
    func progress(for gameID: String) -> BCDPrepareProgress? {
        guard let current = run, current.gameID == gameID else { return nil }
        let now = Date()
        if current.aot == nil, let started = current.started {
            // The game's own run: it ends when no new code shows up for a while, after 3 minutes at least and 20 at most.
            let elapsed = now.timeIntervalSince(started)
            return BCDPrepareProgress(stage: "Running the game", detail: "It closes by itself once no new code shows up",
                                      fraction: min(1, elapsed / Self.maximumSeconds),
                                      left: "Up to " + BCDFormat.duration(max(60, Self.maximumSeconds - elapsed)) + " left")
        }
        if let shown, shown.gameID == gameID, now.timeIntervalSince(shown.at) < 30 { return shown.progress }
        return BCDPrepareProgress(stage: current.aot != nil ? "Translating ahead of time" : "Starting",
                                  detail: current.aot != nil ? "Looking through the game's files" : nil)
    }
}

extension BCDGamePageLive {
    /// The page that asks is the one that shows: Prepare's tick redraws it.
    func prepareProgress(for game: BCDGame) -> BCDPrepareProgress? {
        let prepare = SilverspotPrepare.shared
        guard let progress = prepare.progress(for: game.id) else { return nil }
        prepare.onChange = { [weak self] in self?.onChange?() }
        return progress
    }
}

// MARK: The game page

extension BCDGamePageLive {
    /// Silverspot's "Faster starts" section: prepare the game, or stop preparing it.
    func silverspotPrepareGroup(_ game: BCDGame) -> BCDGameSettingGroup {
        let prepare = SilverspotPrepare.shared
        let note = prepare.notes[game.id]
        let busy = prepare.preparing == game.id
        let when = SilverspotPrepare.preparedAt(game.id).map { "Last prepared \(BCDFormat.dateTime($0))." }
        // The page of an installed game is open: its startup files are read ahead before Play is tapped (SilverspotReadAhead.swift).
        if game.state.isInstalled { SilverspotReadAhead.shared.warm(game: game.id, running: LibraryModel.shared.current != nil) }
        let row = BCDGameSetting(
            id: SilverspotPrepare.rowID, title: busy ? "Stop preparing" : "Prepare for a fast start", kind: .action,
            note: note ?? (busy ? "Running now. Silverspot closes the game by itself when it stops translating new code."
                : "Starts the game once so Silverspot translates its code ahead of time; you can lock your phone while it runs. "
                  + "It closes by itself after 3 to 20 minutes. " + (when ?? "")),
            question: busy ? nil : BCDGameQuestion(
                title: "Prepare \(game.title)?",
                message: "The game starts as usual. You can leave it, or lock your phone: it keeps running with its sound off, and Silverspot closes it when it has translated what it ran. Its next start is faster.",
                confirm: "Prepare", destructive: false))
        // The launch timeline's last start of this game (SilverspotLaunchTimeline.swift).
        var rows = [row]
        let readiness = silverspotReadiness(game)   // which Prepare work still holds, and the last start's coverage (SilverspotReadiness.swift)
        if let readiness { rows.append(readiness.row) }
        if let skip = silverspotSkipIntroRow(game) { rows.append(skip) }   // SilverspotSkipIntro.swift
        if let engine = silverspotEngineRow(game) { rows.append(engine) }   // the engine classifier (SilverspotEngineLive.swift, roadmap E1)
        if let crt = silverspotCRTRow(game) { rows.append(crt) }   // the native C runtime lane (SilverspotCRTLane.swift, roadmap N1)
        if let godot = silverspotGodotRow(game) { rows.append(godot) }   // the Godot lane (SilverspotGodotLane.swift, roadmap N7)
        if let dotnet = silverspotDotnetRow(game) { rows.append(dotnet) }   // the .NET lane (SilverspotDotnetLane.swift, roadmap N4)
        if let arm = silverspotArm64Row(game) { rows.append(arm) }   // the game's own ARM64 build (SilverspotArm64Build.swift, roadmap N3)
        if let dll = silverspotDLLCompatRow(game) { rows.append(dll) }   // the ARM64EC middleware after a fall back (SilverspotDLLCompat.swift, roadmap N2)
        rows += silverspotFastStartRows(game)   // after a fall back or a refused check: the way back (SilverspotFastStart.swift)
        rows += silverspotABRows(game)   // one start-up switch off against on, by itself (SilverspotABTest.swift)
        if let advice = silverspotAdviceRow(game) { rows.insert(advice, at: 1) }   // one line from the last sessions (SilverspotAdvice.swift, roadmap R1)
        // After an iOS update or a new GPU (SilverspotRewarm.swift): saved pipelines no longer match until the game runs again.
        let rewarm = SilverspotRewarm.isMarked(game.id)
        if rewarm {
            rows.insert(BCDGameSetting(id: "silverspot.rewarm", title: "Getting ready after the update", kind: .info, value: "Needed",
                                       note: "Since \(SilverspotRewarm.why), this game's saved Metal pipelines no longer match, so its next start "
                                         + "compiles them again and may stutter. Prepare does that now, before you play."), at: 1)
        }
        // Other players' compatibility reports (SilverspotCompat.swift; only with compat-reports = 1).
        if let compat = SilverspotCompat.shared.line(for: game.id, refreshed: { [weak self] in self?.onChange?() }) {
            rows.append(BCDGameSetting(id: "silverspot.compat", title: "Other players", kind: .info, value: compat.value, note: compat.note))
        }
        if let last = SilverspotLaunchTimeline.last(game.id) {
            rows.append(BCDGameSetting(id: "silverspot.timeline", title: "Last start", kind: .info,
                                       value: last.ended == "loaded" ? "\(Int(last.total.rounded())) s" : "Closed",
                                       note: SilverspotLaunchTimeline.summary(last) + "."))
        }
        return BCDGameSettingGroup(id: "silverspot.prepare", title: "Faster starts", symbol: "bolt.fill", settings: rows,
                                   headline: rewarm ? "Getting ready after the update" : readiness?.ready == true ? "Prepared" : (when ?? "Not prepared yet"))
    }

    /// The section's row: true when `setting` was it.
    func silverspotPrepareSet(_ setting: String, for game: BCDGame) -> Bool {
        if silverspotCRTSet(setting, for: game) { return true }   // roadmap N1
        if silverspotGodotSet(setting, for: game) { return true }   // roadmap N7
        if silverspotDotnetSet(setting, for: game) { return true }   // roadmap N4
        if silverspotArm64Set(setting, for: game) { return true }   // roadmap N3
        if silverspotDLLCompatSet(setting, for: game) { return true }   // roadmap N2
        if silverspotFastStartSet(setting, for: game) { return true }   // SilverspotFastStart.swift
        if silverspotAdviceSet(setting, for: game) { return true }   // roadmap R1
        if silverspotABSet(setting, for: game) { return true }   // the A/B measurement (SilverspotABTest.swift)
        guard setting == SilverspotPrepare.rowID else { return false }
        let prepare = SilverspotPrepare.shared
        prepare.onChange = { [weak self] in self?.onChange?() }
        if prepare.preparing == game.id { prepare.cancel() } else { prepare.start(game, title: game.title) }
        return true
    }
}
