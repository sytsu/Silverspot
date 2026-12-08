// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): roadmap R1, turning M1's measurements into one line on the game page with a one-tap fix.
//
// From the game's last sessions (SilverspotLaunchTimeline's records, filled by SilverspotSessionStats.swift after "loaded"):
//   - "Stutter: mostly code"     slow frames, most of them while new code was translated  -> Prepare again
//   - "Stutter: mostly shaders"  slow frames, most of them while pipelines or shaders were built -> Prepare with the pipeline
//                                manifest and the shader scavenger (S6, S7) on
//   - "CPU-bound"                frames slower than the target while the GPU idles for much of each -> a looser speed profile
// The speed profiles are the game's existing FEX lines (BCDSpeedProfile.swift: FEX_TSOENABLED, FEX_VECTORTSOENABLED,
// FEX_MEMCPYSETTSOENABLED, FEX_HALFBARRIERTSOENABLED, FEX_MULTIBLOCK), so there is no new mechanism. Two safety rules:
//   1. Silverspot may make the setting stricter on its own (a start on a profile it loosened that crashes, or that ends before its
//      first frame, goes back to the profile before). It only suggests looser settings: the player confirms, and the question
//      says that saves are at risk.
//   2. The lines are part of the translation cache's key (build/fex-ircache/SilverspotIRCache.cpp), so a change re-translates the
//      game, and the question says so.
// Nothing changes without a tap. stutter-advice = 0 hides the line and stops the session's GPU reading. Log tag: [advice].
// docs/silverspot/stutter-advice.md.

import Foundation

enum SilverspotAdvice {
    static let key = "stutter-advice"
    static let rowID = "silverspot.advice"

    /// stutter-advice: "0" off; otherwise on (it only reads measurements and suggests).
    static var enabled: Bool { MadeiraConfig.get(key) != "0" }

    /// A session counts when it ran at least a minute after "loaded"; the last three such sessions are read.
    static let minSeconds = 60.0, recent = 3
    /// Stutter: at least 3 slow frames a minute; a cause is named when it has at least half of them.
    static let slowPerMinute = 3.0, majority = 0.5
    /// CPU-bound: the median frame over 115 % of the target's, while the GPU is busy for under 60 % of it.
    static let slack = 1.15, gpuShare = 0.6, defaultFPS = 60

    /// The numbers of one session that R1 reads.
    struct Session: Equatable {
        var seconds: Double
        var slow = 0, jit = 0, pso = 0, other = 0
        var medianMs: Double? = nil
        var gpuMs: Double? = nil
        var cap: Int? = nil
    }

    enum Finding: Equatable {
        case code(perMinute: Double)
        case shaders(perMinute: Double)
        case cpuBound(fps: Double, gpuShare: Double)
    }

    /// What the last sessions say, or nil (too little measured, smooth, or a cause that can't be named).
    static func finding(_ sessions: [Session]) -> Finding? {
        let s = Array(sessions.filter { $0.seconds >= minSeconds }.suffix(recent))
        guard !s.isEmpty else { return nil }
        let minutes = s.reduce(0) { $0 + $1.seconds } / 60
        let slow = s.reduce(0) { $0 + $1.slow }, jit = s.reduce(0) { $0 + $1.jit }, pso = s.reduce(0) { $0 + $1.pso }
        let perMinute = Double(slow) / minutes
        if perMinute >= slowPerMinute {
            if Double(jit) >= majority * Double(slow), jit >= pso { return .code(perMinute: perMinute) }
            if Double(pso) >= majority * Double(slow) { return .shaders(perMinute: perMinute) }
        }
        // The latest session with both numbers: frames slower than the target while the GPU idles for much of each.
        guard let last = s.last(where: { $0.medianMs != nil && $0.gpuMs != nil }), let m = last.medianMs, let g = last.gpuMs, m > 0 else {
            return nil
        }
        let target = 1000 / Double(max(1, last.cap ?? defaultFPS))
        if m > target * slack, g < gpuShare * m { return .cpuBound(fps: 1000 / m, gpuShare: g / m) }
        return nil
    }

    /// The looser profile to suggest from the game's current one: Standard to Fast, Fast to Fastest. Nothing from a profile the
    /// player picked for a reason (Accurate, Battery), from Fastest, or from lines set by hand (Custom).
    static func looser(than current: BCDSpeedProfile?) -> BCDSpeedProfile? {
        switch current {
        case .standard?: return .fast
        case .fast?: return .fastest
        default: return nil
        }
    }

    /// Rule 1: a start on a profile Silverspot loosened that crashed, or that ended by itself before its first frame, goes back.
    static func goesBack(crashed: Bool, presents: Int, quitRequested: Bool) -> Bool {
        crashed || (presents == 0 && !quitRequested)
    }

    /// The game's line.
    static func title(_ f: Finding) -> String {
        switch f {
        case .code: return "Stutter: mostly code"
        case .shaders: return "Stutter: mostly shaders"
        case .cpuBound: return "CPU-bound"
        }
    }

    static func number(_ v: Double) -> String { v >= 10 ? String(Int(v.rounded())) : String(format: "%.1f", v) }
}

// MARK: - The GPU meter, shared by the HUD and the session

/// winemetal's GPU meter (madeira_gpu_meter_enable) is on while the HUD shows GPU numbers or a session reads them for R1. Main thread.
enum SilverspotGPUMeter {
    nonisolated(unsafe) private static var hudWants = false, sessionWants = false

    static func hud(_ on: Bool) { hudWants = on; apply() }
    static func session(_ on: Bool) { sessionWants = on; apply() }
    private static func apply() { madeira_gpu_meter_enable(hudWants || sessionWants ? 1 : 0) }
}

// MARK: - The game's sessions and what Silverspot loosened

extension SilverspotAdvice {
    static func session(_ r: SilverspotLaunchTimeline.Record) -> Session? {
        guard let seconds = r.sessionSeconds else { return nil }
        return Session(seconds: seconds, slow: r.slowFrames ?? 0, jit: r.slowJIT ?? 0, pso: r.slowPSO ?? 0, other: r.slowOther ?? 0,
                       medianMs: r.medianFrameMs, gpuMs: r.gpuFrameMs, cap: r.frameCap)
    }

    static func finding(game: String) -> Finding? {
        finding(SilverspotLaunchTimeline.load(game).compactMap(session))
    }

    /// A profile Silverspot loosened for a game (by its Windows path): the one before and the one set.
    struct Loosened: Codable, Equatable {
        var from: String
        var to: String
        var date: Date
    }

    private static func defaultsKey(_ path: String) -> String { "silverspot.advice.loosened." + path.lowercased() }

    static func loosened(_ path: String) -> Loosened? {
        UserDefaults.standard.data(forKey: defaultsKey(path)).flatMap { try? JSONDecoder().decode(Loosened.self, from: $0) }
    }

    static func setLoosened(_ l: Loosened?, _ path: String) {
        if let l, let data = try? JSONEncoder().encode(l) { UserDefaults.standard.set(data, forKey: defaultsKey(path)) }
        else { UserDefaults.standard.removeObject(forKey: defaultsKey(path)) }
    }

    /// What went back after a crash, for the game page: "Went back to Standard after a crash, <day>".
    private static func backKey(_ path: String) -> String { "silverspot.advice.back." + path.lowercased() }
    static func wentBack(_ path: String) -> String? { UserDefaults.standard.string(forKey: backKey(path)) }
    static func setWentBack(_ s: String?, _ path: String) { UserDefaults.standard.set(s, forKey: backKey(path)) }

    /// The game's file gets a profile's lines (the same writes as Options › Speed).
    static func write(_ profile: BCDSpeedProfile, path: String) {
        let file = GameProfile(windowsPath: path)
        for (key, line) in profile.edits where (file.get(key) ?? "") != line { file.set(key, line.isEmpty ? nil : line) }
    }

    /// The session has ended (LibraryModel.silverspotCRTSessionEnded). Rule 1: on a profile Silverspot loosened, a crash or an end
    /// before the first frame puts the profile before back. When the player changed the profile since, Silverspot forgets its own.
    static func sessionEnded(path: String?, title: String, crashStatus: UInt32?, presents: Int, quitRequested: Bool) {
        guard let path, let l = loosened(path) else { return }
        let file = GameProfile(windowsPath: path)
        guard let now = BCDSpeedProfile.current({ file.get($0) }), now.rawValue == l.to else {
            setLoosened(nil, path)
            return
        }
        guard goesBack(crashed: crashStatus != nil, presents: presents, quitRequested: quitRequested),
              let before = BCDSpeedProfile(rawValue: l.from) else { return }
        write(before, path: path)
        setLoosened(nil, path)
        let why = crashStatus.map { String(format: "it crashed (%08x)", $0) } ?? "it closed before its first frame"
        let day = DateFormatter.localizedString(from: Date(), dateStyle: .medium, timeStyle: .none)
        setWentBack("Went back to \(before.title) after \(why), \(day).", path)
        LogStore.shared.log("[advice] \(title): \(why) on \(BCDSpeedProfile(rawValue: l.to)?.title ?? l.to); speed back to \(before.title)")
    }
}

// MARK: - The game page

extension BCDGamePageLive {
    /// Faster starts › the one line from the last sessions, with its fix (roadmap R1).
    func silverspotAdviceRow(_ game: BCDGame) -> BCDGameSetting? {
        guard SilverspotAdvice.enabled, let entry = entry(for: game), entry.desktop != true else { return nil }
        typealias A = SilverspotAdvice
        let id = A.rowID, path = entry.windowsPath
        if let back = A.wentBack(path) {
            return BCDGameSetting(id: id, title: "Speed", kind: .action, value: "Back to strict",
                                  note: back + " Tap to hide this. Options › Speed can still change it.")
        }
        guard let f = A.finding(game: game.id) else { return nil }
        switch f {
        case .code(let perMinute):
            return BCDGameSetting(id: id, title: A.title(f) + ": Prepare again", kind: .action,
                                  note: "In its last sessions the game had \(A.number(perMinute)) slow frames a minute, most of them while new code was "
                                      + "being translated. Prepare runs it once more so more of its code is translated ahead of time.")
        case .shaders(let perMinute):
            let on = SilverspotPipelineRebuild.enabled && SilverspotShaderScavenge.enabled
            return BCDGameSetting(id: id, title: A.title(f) + ": Prepare its shaders", kind: .action,
                                  note: "In its last sessions the game had \(A.number(perMinute)) slow frames a minute, most of them while Metal "
                                      + "pipelines or shaders were being built. "
                                      + (on ? "Prepare builds the ones written down so far ahead of time. If the stutter stays after that, "
                                              + "async-pipelines = 1 in the game's settings skips a draw while its pipeline compiles instead of "
                                              + "waiting (an object can be missing for a few frames)."
                                            : "This turns on writing down pipelines and converting shaders when preparing (pso-manifest and "
                                              + "shader-scavenge, for every game), then prepares this game. Pipelines are written down while you "
                                              + "play, so the Prepare after the next session builds those too."),
                                  question: on ? nil : BCDGameQuestion(
                                      title: "Prepare shaders ahead of time?",
                                      message: "Turns on pso-manifest and shader-scavenge in bcd.cfg (for every game; Settings can turn them off "
                                          + "again), then prepares \(game.title). Not tried on a device yet.",
                                      confirm: "Turn on and prepare", destructive: false))
        case .cpuBound(let fps, let share):
            let file = GameProfile(windowsPath: path)
            let current = BCDSpeedProfile.current { file.get($0) }
            let measured = "In its last session the game ran at about \(A.number(fps)) frames a second while the GPU was busy for "
                + "\(Int((share * 100).rounded())) % of each frame, so the processor side is the limit."
            guard let next = A.looser(than: current) else {
                return BCDGameSetting(id: id, title: A.title(f), kind: .info, value: current?.title ?? "Custom",
                                      note: measured + " Its speed profile is already as loose as Silverspot suggests.")
            }
            return BCDGameSetting(id: id, title: A.title(f) + ": try \(next.title)", kind: .action,
                                  note: measured + " \(next.title) orders memory less strictly than an Intel processor, which is faster.",
                                  question: BCDGameQuestion(
                                      title: "Use \(next.title) for \(game.title)?",
                                      message: "\(next.title) orders memory less strictly than an Intel processor. A game with many threads can "
                                          + "then corrupt data without any sign, saves included: back up its saves first. Changing it re-translates "
                                          + "the game (about 2 minutes of Prepare, or a slower first start). If a start on it crashes, Silverspot "
                                          + "goes back to \(current?.title ?? "Standard") by itself. Options › Speed changes it back at any time.",
                                      confirm: "Use \(next.title)", destructive: true))
        }
    }

    /// True when `setting` was the advice row: its fix.
    func silverspotAdviceSet(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotAdvice.rowID else { return false }
        typealias A = SilverspotAdvice
        guard let entry = entry(for: game) else { return true }
        let path = entry.windowsPath
        if A.wentBack(path) != nil {
            A.setWentBack(nil, path)
            onChange?()
            return true
        }
        switch A.finding(game: game.id) {
        case .code?:
            LogStore.shared.log("[advice] \(game.title): stutter mostly code; Prepare again")
            _ = silverspotPrepareSet(SilverspotPrepare.rowID, for: game)
        case .shaders?:
            if !(SilverspotPipelineRebuild.enabled && SilverspotShaderScavenge.enabled) {
                if !SilverspotPipelineRebuild.enabled { _ = MadeiraConfig.set(SilverspotPipelineRebuild.key, "1") }
                if !SilverspotShaderScavenge.enabled { _ = MadeiraConfig.set(SilverspotShaderScavenge.key, "1") }
                LogStore.shared.log("[advice] \(game.title): stutter mostly shaders; pso-manifest and shader-scavenge on")
            }
            _ = silverspotPrepareSet(SilverspotPrepare.rowID, for: game)
        case .cpuBound?:
            let file = GameProfile(windowsPath: path)
            let current = BCDSpeedProfile.current { file.get($0) }
            guard let from = current, let next = A.looser(than: current) else { break }
            A.write(next, path: path)
            if !LibraryModel.shared.entries.contains(where: { $0.id == entry.id }) { LibraryModel.shared.save(entry) }
            A.setLoosened(.init(from: from.rawValue, to: next.rawValue, date: Date()), path)
            LogStore.shared.log("[advice] \(game.title): CPU-bound; speed \(from.title) to \(next.title), confirmed by the player")
        case nil:
            break
        }
        onChange?()
        return true
    }
}
