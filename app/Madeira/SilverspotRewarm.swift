// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): after an iOS update, an app update or a new GPU, games' saved Metal pipelines are compiled again (brief S3).

import Foundation
import Metal
import UIKit

// Metal binary archives and DXMT's compiled libraries are tied to the GPU and the OS's shader compiler: after an iOS update they stop
// matching and the next start of every game compiles its pipelines again, mid-game. Here:
// - A stamp (iOS build, app build, Metal device) is compared at each start and when the game page opens. When it changed, every game
//   that has started before (a launch timeline file) is marked; a game's next start that reaches steady frames (SilverspotLaunchTimeline
//   "loaded") clears its mark, its pipelines being compiled and saved again by then.
// - The game page's Faster starts section says so ("Getting ready after the iOS update") and its Prepare row does the work before play.
// - bcd.cfg's rewarm-after-update = 1 also prepares the most recently played marked game by itself when Silverspot comes to the front
//   with nothing running (one game per visit), as Steam's shader pre-caching does. Off until tried on a device.
// Rebuilding archives offline from recorded descriptors (MTL4Compiler at utility QoS, the brief's step 2) needs madeira-d3d12 and DXMT
// to keep pipeline lists; not done yet (docs/silverspot/shader-caches.md). Log tag: [rewarm].
enum SilverspotRewarm {
    static let stampKey = "silverspot.rewarm.stamp", markedKey = "silverspot.rewarm.games", whyKey = "silverspot.rewarm.why"
    static let autoKey = "rewarm-after-update"

    struct Stamp: Codable, Equatable {
        var os: String
        var app: String
        var gpu: String
    }

    static func osBuild() -> String {
        var size = 0
        guard sysctlbyname("kern.osversion", nil, &size, nil, 0) == 0, size > 0 else { return "?" }
        var buf = [CChar](repeating: 0, count: size)
        guard sysctlbyname("kern.osversion", &buf, &size, nil, 0) == 0 else { return "?" }
        return String(cString: buf)
    }

    static let current = Stamp(os: ProcessInfo.processInfo.operatingSystemVersionString.replacingOccurrences(of: "Version ", with: "")
                                   + " / " + osBuild(),
                               app: Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "?",
                               gpu: MTLCreateSystemDefaultDevice()?.name ?? "?")

    /// What changed between two stamps, in words; nil when nothing did.
    static func change(from old: Stamp, to new: Stamp) -> String? {
        var parts: [String] = []
        if old.os != new.os { parts.append("iOS \(old.os) → \(new.os)") }
        if old.gpu != new.gpu { parts.append("GPU \(old.gpu) → \(new.gpu)") }
        if old.app != new.app { parts.append("Silverspot build \(old.app) → \(new.app)") }
        return parts.isEmpty ? nil : parts.joined(separator: ", ")
    }

    /// Compares the stamp with the last one; on a change, marks every game that started before. Cheap after the first call.
    private static var checked = false
    private static let lock = NSLock()
    static func check() {
        lock.lock(); defer { lock.unlock() }
        guard !checked else { return }
        checked = true
        let d = UserDefaults.standard
        let old = d.data(forKey: stampKey).flatMap { try? JSONDecoder().decode(Stamp.self, from: $0) }
        if let data = try? JSONEncoder().encode(current) { d.set(data, forKey: stampKey) }
        guard let old, let why = change(from: old, to: current) else { return }
        // Only an OS or GPU change invalidates compiled pipelines; an app update alone is noted but marks nothing.
        guard old.os != current.os || old.gpu != current.gpu else {
            LogStore.shared.log("[rewarm] \(why): saved pipelines still match")
            return
        }
        let games = timelineGames()
        d.set(games, forKey: markedKey)
        d.set(why, forKey: whyKey)
        LogStore.shared.log("[rewarm] \(why): \(games.count) game(s) compile their pipelines again at their next start")
    }

    static func timelineGames() -> [String] {
        guard let folder = SilverspotLaunchTimeline.folder,
              let names = try? FileManager.default.contentsOfDirectory(atPath: folder.path) else { return [] }
        return names.filter { $0.hasSuffix(".json") }.compactMap { name in
            SilverspotLaunchTimeline.load(String(name.dropLast(5))).last?.game
        }
    }

    static func marked() -> Set<String> { Set(UserDefaults.standard.stringArray(forKey: markedKey) ?? []) }
    static func isMarked(_ game: String) -> Bool { check(); return marked().contains(game) }
    static var why: String { UserDefaults.standard.string(forKey: whyKey) ?? "an update" }

    /// A start reached steady frames (SilverspotLaunchTimeline.finish "loaded"): its pipelines are compiled and saved again.
    static func warmed(_ game: String) {
        var left = marked()
        guard left.remove(game) != nil else { return }
        UserDefaults.standard.set(Array(left), forKey: markedKey)
        LogStore.shared.log("[rewarm] \(game): ready again after \(why)" + (left.isEmpty ? "; every game is" : "; \(left.count) game(s) left"))
    }

    // MARK: Translated code (Silverspot, 2026-12-08)

    static let codeBuildKey = "silverspot.rewarm.codeBuild"

    /// A start just ended. When it was the game's first on a new app build and its code no longer came from the translation cache
    /// (SilverspotReadiness.fexChanged), the update brought another FEX and every game's cache started over: every other game that
    /// started before is marked too, once per build, so Prepare (and rewarm-after-update = 1) translates it again before play.
    static func codeCheck(previous: SilverspotLaunchTimeline.Record?, current: SilverspotLaunchTimeline.Record) {
        guard let previous else { return }
        let code = { (r: SilverspotLaunchTimeline.Record) in
            SilverspotReadiness.coverage(nativeHit: r.blocksNativeHit, irHit: r.blocksIRHit, blocksNew: r.blocksNew, codeReused: r.codeReused,
                                         codeNew: r.codeNew, archiveFound: nil, archiveMissed: nil).code
        }
        let build = current.build ?? SilverspotReadiness.build
        guard SilverspotReadiness.fexChanged(previousBuild: previous.build, previousCode: code(previous), currentBuild: build,
                                             currentCode: code(current)) else { return }
        lock.lock(); defer { lock.unlock() }
        let d = UserDefaults.standard
        guard d.string(forKey: codeBuildKey) != build else { return }
        d.set(build, forKey: codeBuildKey)
        var games = marked()
        let before = games.count
        games.formUnion(timelineGames().filter { $0 != current.game })
        d.set(Array(games), forKey: markedKey)
        d.set("the new FEX in Silverspot build \(build)", forKey: whyKey)
        LogStore.shared.log("[rewarm] \(current.title): the first start on build \(build) found \(code(current) ?? 0) % of its code in the "
                            + "translation cache (\(code(previous) ?? 0) % before): FEX changed; \(games.count - before) more game(s) "
                            + "translate their code again at their next start")
    }

    // MARK: By itself (rewarm-after-update = 1)

    private static var watch: NSObjectProtocol?
    /// Once, from the first check on the main thread (SilverspotPrepare's game page group).
    @MainActor static func startAutomatic() {
        guard watch == nil, MadeiraConfig.get(autoKey) == "1" else { return }
        watch = NotificationCenter.default.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main) { _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 6) { MainActor.assumeIsolated { prepareNext() } }
        }
    }

    @MainActor static func prepareNext() {
        let left = marked()
        guard !left.isEmpty, LibraryModel.shared.current == nil, SilverspotPrepare.shared.preparing == nil,
              UIApplication.shared.applicationState == .active else { return }
        // Silverspot (2026-12-08): only in a run of the app that has not had its one game session (SilverspotRelaunch), and not over
        // Prepare's list, a measurement or a game starting after the restart; else every return to Silverspot asked for a restart.
        guard !SilverspotRelaunch.needed, !SilverspotRelaunch.startingAfterLaunch, SilverspotPrepare.shared.queue.isEmpty,
              SilverspotABTest.shared.testing == nil else { return }
        let games = BCDLiveStore.shared.store.games.filter { left.contains($0.id) && $0.state.isInstalled }
        guard let next = games.max(by: { ($0.lastPlayed ?? .distantPast) < ($1.lastPlayed ?? .distantPast) }) else { return }
        LogStore.shared.log("[rewarm] preparing \(next.id) after \(why) (rewarm-after-update = 1)")
        SilverspotPrepare.shared.start(next, title: next.title)
    }
}
