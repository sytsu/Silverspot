// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): readiness on the game page (roadmap section 9, C3b): which Prepare work still holds, and how much of the
// last start came from it.

import Foundation

// The game page's Faster starts section gets one line: "Code ✓ · Graphics ✓", where
//   Code      the game was prepared (or played far enough to count) with this build of Silverspot; an app update may bring a new FEX,
//             whose translation cache starts empty, so it reads "after the app update" until the game is prepared or played again,
//             or until a start on the new build found its code in the cache anyway (the cache keyed by FEX's sources,
//             docs/silverspot/cache-identity.md: an update that rebuilt the same FEX keeps it);
//   Graphics  no iOS update or new GPU since (SilverspotRewarm marks the game when its saved Metal pipelines no longer match).
// Its note gives the last start's measured coverage (M1's counters): code from the cache = blocks found translated / all blocks the
// start needed; pipelines from the archive = found / looked up. No percentage before a first start: nothing to divide by yet.
// "Prepared" (the section's headline) means both stages hold and the last start met the target on both.
enum SilverspotReadiness {
    static let buildKey = "silverspot.prepare.build"
    static let rowID = "silverspot.readiness"
    /// The share of a start that must come from the caches for "Prepared".
    static let target = 90

    struct Coverage: Equatable {
        var code: Int?
        var pipelines: Int?
    }

    struct Line: Equatable {
        var value: String
        var note: String
        var ready: Bool
    }

    /// Whole percent, rounded down (99.6 % is not 100 %); nil without a whole. Pure.
    static func percent(_ part: Int, _ whole: Int) -> Int? {
        guard whole > 0, part >= 0 else { return nil }
        return min(100, part * 100 / whole)
    }

    /// Pure. M1's block counters when the start logged them, else the translation cache's own reused/new line.
    static func coverage(nativeHit: Int?, irHit: Int?, blocksNew: Int?, codeReused: Int?, codeNew: Int?,
                         archiveFound: Int?, archiveMissed: Int?) -> Coverage {
        var c = Coverage()
        if let blocksNew, nativeHit != nil || irHit != nil {
            let hit = (nativeHit ?? 0) + (irHit ?? 0)
            c.code = percent(hit, hit + blocksNew)
        } else if let codeReused, let codeNew {
            c.code = percent(codeReused, codeReused + codeNew)
        }
        if let archiveFound, let archiveMissed { c.pipelines = percent(archiveFound, archiveFound + archiveMissed) }
        return c
    }

    /// Pure (tests/host/check-silverspot-readiness.py runs it on macOS).
    /// Pure. An app update brought another FEX: the game's last start before the update found its code in the cache (the target or
    /// more) and its first start after it found under half, so the cache started over. Starts without counts tell nothing.
    static func fexChanged(previousBuild: String?, previousCode: Int?, currentBuild: String?, currentCode: Int?) -> Bool {
        guard let pb = previousBuild, let cb = currentBuild, !pb.isEmpty, pb != cb, let p = previousCode, let c = currentCode else { return false }
        return p >= target && c < 50
    }

    /// measuredSinceUpdate: the last start ran on this build; with its code from the cache at the target, an app update undid nothing.
    static func line(prepared: Bool, appUpdatedSince: Bool, measuredSinceUpdate: Bool = false, graphicsStale: Bool,
                     coverage: Coverage?) -> Line {
        let kept = measuredSinceUpdate && (coverage?.code ?? 0) >= target
        let updated = appUpdatedSince && !kept
        let code = !prepared ? "Code —" : updated ? "Code — after the app update" : "Code ✓"
        let graphics = graphicsStale ? "Graphics — after the update" : "Graphics ✓"
        var parts: [String] = []
        if let p = coverage?.code { parts.append("code from the cache \(p) %") }
        if let p = coverage?.pipelines { parts.append("pipelines from the archive \(p) %") }
        let note: String
        if parts.isEmpty {
            note = coverage == nil ? "No start measured yet, so there is no share to show." : "The last start logged no cache counts."
        } else {
            note = "The last start: " + parts.joined(separator: ", ") + ". \"Prepared\" needs \(target) % or more of each."
        }
        let met = (coverage?.code).map { $0 >= target } ?? false && ((coverage?.pipelines).map { $0 >= target } ?? true)
        return Line(value: code + " · " + graphics, note: note, ready: prepared && !updated && !graphicsStale && met)
    }
}

extension SilverspotReadiness {
    /// This build of Silverspot (CFBundleVersion), stored with each prepared game (SilverspotPrepare.markPrepared).
    static var build: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "" }

    static func notePrepared(_ gameID: String) {
        var all = UserDefaults.standard.dictionary(forKey: buildKey) ?? [:]
        all[gameID] = build
        UserDefaults.standard.set(all, forKey: buildKey)
    }

    /// True when the game was prepared with another build. A game prepared before this was kept has no build: not counted as updated.
    static func appUpdatedSince(_ gameID: String) -> Bool {
        guard let then = UserDefaults.standard.dictionary(forKey: buildKey)?[gameID] as? String, !then.isEmpty, !build.isEmpty else { return false }
        return then != build
    }
}

extension BCDGamePageLive {
    /// The readiness row and whether the game counts as prepared; nil before the game was ever prepared or played far enough.
    func silverspotReadiness(_ game: BCDGame) -> (row: BCDGameSetting, ready: Bool)? {
        guard SilverspotPrepare.preparedAt(game.id) != nil else { return nil }
        let r = SilverspotLaunchTimeline.last(game.id)
        let c = r.map { SilverspotReadiness.coverage(nativeHit: $0.blocksNativeHit, irHit: $0.blocksIRHit, blocksNew: $0.blocksNew,
                                                     codeReused: $0.codeReused, codeNew: $0.codeNew,
                                                     archiveFound: $0.archiveFound, archiveMissed: $0.archiveMissed) }
        let l = SilverspotReadiness.line(prepared: true, appUpdatedSince: SilverspotReadiness.appUpdatedSince(game.id),
                                         measuredSinceUpdate: r?.build != nil && r?.build == SilverspotReadiness.build,
                                         graphicsStale: SilverspotRewarm.isMarked(game.id), coverage: c)
        return (BCDGameSetting(id: SilverspotReadiness.rowID, title: "Ready", kind: .info, value: l.value, note: l.note), l.ready)
    }
}
