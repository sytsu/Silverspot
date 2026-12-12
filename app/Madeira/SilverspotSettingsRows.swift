// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-01): Settings rows of Silverspot's own that need nothing of the engine, so the preview build takes them too.

import SwiftUI

/// FEX's translation cache (tools/patch-fex-ios-ircache.py): each translated block is kept in C:\\ProgramData\\Silverspot\\
/// TranslationCache, so a game started again skips translating the code it ran before. SilverspotFastLoad.apply() exports the folder.
enum SilverspotTranslationCache {
    static let key = "silverspot.translationCache"
    static let env = "SILVERSPOT_FEX_IRCACHE"
    static let windowsPath = "C:\\ProgramData\\Silverspot\\TranslationCache"

    /// On unless turned off in Settings › Storage.
    static var on: Bool {
        get { UserDefaults.standard.object(forKey: key) as? Bool ?? true }
        set { UserDefaults.standard.set(newValue, forKey: key) }
    }

    /// bcd.cfg's experimental-speed = 1 (roadmap S5): the switches below that wait for a device test default to on. A switch set by
    /// hand in Settings keeps its value.
    /// (The preview build, tools/ui-preview.py, has no MadeiraConfig: there it is off.)
    #if BCD_PREVIEW
    static var experimentalSpeed: Bool { false }
    #else
    static var experimentalSpeed: Bool { MadeiraConfig.get("experimental-speed") == "1" }
    #endif

    /// bcd.cfg's fast-starts (Silverspot, 2026-12-10; SilverspotFastStart.swift): the cache switches below, kept ARM64 code that
    /// checks itself on the device, and Prepare's ahead-of-time stage are on unless the line says 0.
    /// (The preview build has no MadeiraConfig: there it is on.)
    #if BCD_PREVIEW
    static var fastStarts: Bool { true }
    #else
    static var fastStarts: Bool { MadeiraConfig.get("fast-starts") != "0" }
    #endif

    /// Settings › Storage › Faster starts' first switch: off writes fast-starts = 0, on removes the line (the default).
    static func setFastStarts(_ on: Bool) {
        #if !BCD_PREVIEW
        MadeiraConfig.set("fast-starts", on ? nil : "0")
        #endif
    }

    /// True during a start of a game whose last start with them went wrong (SilverspotFastStart.applyAtStart): the defaults are off.
    static var plainThisStart = false

    /// What a cache switch nobody set by hand is: on with fast-starts or experimental-speed, off for a game that fell back.
    static var cachesByDefault: Bool { (fastStarts || experimentalSpeed) && !plainThisStart }

    /// Settings › Storage › Faster starts' "Experimental speed-ups" (Silverspot, 2026-12-08): writes bcd.cfg's experimental-speed, so the
    /// master switch needs no text editor. Off removes the line (the default). Nothing to write in the preview build.
    static func setExperimentalSpeed(_ on: Bool) {
        #if !BCD_PREVIEW
        MadeiraConfig.set("experimental-speed", on ? "1" : nil)
        #endif
    }

    /// 64-bit Direct3D 9 to 11 games keep DXMT's compiled shaders (env.SILVERSPOT_DXMT_CACHE_64). On with fast-starts (the default)
    /// or experimental-speed = 1, unless set by hand.
    static let dxmt64Key = "silverspot.dxmtCache64"
    static var dxmt64: Bool {
        get { UserDefaults.standard.object(forKey: dxmt64Key) as? Bool ?? cachesByDefault }
        set { UserDefaults.standard.set(newValue, forKey: dxmt64Key) }
    }

    /// Direct3D 12 pipelines kept in Metal binary archives (pso-archive through SilverspotDefaults). On with fast-starts (the default)
    /// or experimental-speed = 1, unless set by hand.
    static let psoArchiveKey = "silverspot.psoArchive"
    static var psoArchive: Bool {
        get { UserDefaults.standard.object(forKey: psoArchiveKey) as? Bool ?? cachesByDefault }
        set { UserDefaults.standard.set(newValue, forKey: psoArchiveKey) }
    }

    /// A Steam game that finishes downloading is prepared for a fast start (SilverspotPrepare.swift). On unless turned off.
    static let afterDownloadKey = "silverspot.prepare.afterDownload"
    static var afterDownload: Bool {
        get { UserDefaults.standard.object(forKey: afterDownloadKey) as? Bool ?? true }
        set { UserDefaults.standard.set(newValue, forKey: afterDownloadKey) }
    }
}

/// Settings › Storage › Faster starts: the translation cache's switch.
struct SilverspotTranslationCacheRows: View {
    @State private var experimental = SilverspotTranslationCache.experimentalSpeed
    @State private var fast = SilverspotTranslationCache.fastStarts
    @State private var on = SilverspotTranslationCache.on
    @State private var afterDownload = SilverspotTranslationCache.afterDownload
    @State private var dxmt64 = SilverspotTranslationCache.dxmt64
    @State private var psoArchive = SilverspotTranslationCache.psoArchive

    var body: some View {
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "fast-starts"), title: "Faster starts for every game",
                             note: fast
                                ? "On. After one session (Prepare, or playing once) a game starts and runs on the code and shaders Silverspot already made for it: translated code is kept and reused, 64-bit games are translated ahead of time when prepared, and shaders and pipelines are kept. Kept code is compared on this device before it is used, and a game whose start goes wrong with any of this starts plain next time by itself. Not tried on a device yet. From the next start."
                                : "Off: a game reuses only the first step of its translation. Turn on to keep translated code, shaders and pipelines for every game (bcd.cfg's fast-starts = 0 is this switch off). From the next start.",
                             isOn: fast) { value in
            SilverspotTranslationCache.setFastStarts(value)
            fast = value
            dxmt64 = SilverspotTranslationCache.dxmt64   // the two caches below follow it unless set by hand
            psoArchive = SilverspotTranslationCache.psoArchive
        }
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "experimental-speed"), title: "Experimental speed-ups",
                             note: experimental
                                ? "On. Every Silverspot speed change that still waits for a device test is on, unless its own switch says off: the native C runtime and libraries (SDL2, OpenAL, FAudio, zlib), the Godot and .NET lanes, a game's own ARM64 build and display-paced frame caps. A game whose start crashes on one goes back for that change by itself (its page says so). bcd.cfg's experimental-speed. From the next start."
                                : "Off. Turn on to try the Silverspot speed changes that replace parts of a game with native ones (native runtimes and libraries, engine lanes, a game's own ARM64 build) and display-paced frame caps. A game whose start crashes on one goes back for that change by itself. bcd.cfg's experimental-speed. From the next start.",
                             isOn: experimental) { value in
            SilverspotTranslationCache.setExperimentalSpeed(value)
            experimental = value
            dxmt64 = SilverspotTranslationCache.dxmt64   // the two caches below follow it unless set by hand
            psoArchive = SilverspotTranslationCache.psoArchive
        }
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "translation-cache"), title: "Keep translated game code",
                             note: on ? "A game you have played starts and loads faster next time: Silverspot reuses the code it already translated. From the next start."
                                      : "Every start translates the game's code again. From the next start.",
                             isOn: on) { value in
            SilverspotTranslationCache.on = value
            on = value
        }
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "prepare-after-download"), title: "Offer to prepare a game after it downloads",
                             note: "When a Steam download finishes, Silverspot asks whether to start the game once with its sound off; it closes by itself, so its code is translated before you play. Nothing starts until you say so. Any game: its page › Faster starts.",
                             isOn: afterDownload) { value in
            SilverspotTranslationCache.afterDownload = value
            afterDownload = value
        }
        #if !BCD_PREVIEW
        SilverspotPrepareAllRow()
        #endif
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "dxmt-cache-64"), title: "Keep shaders of 64-bit Direct3D 11 games",
                             note: "Experimental, not tried on a device yet. 64-bit Direct3D 9 to 11 games keep the shaders DXMT compiled, as 32-bit ones already do, so their next start compiles fewer. Turn it off if such a game starts drawing wrong. From the next start. On by default with Faster starts for every game.",
                             isOn: dxmt64) { value in
            SilverspotTranslationCache.dxmt64 = value
            dxmt64 = value
        }
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "pso-archive"), title: "Keep compiled Direct3D 12 pipelines",
                             note: "Experimental, not tried on a device yet. Direct3D 12 games keep the pipelines they compile in archives of their own, so a second start finds them instead of compiling each again (hundreds of milliseconds each). The launch log's [pso-archive] and [launch-timeline] lines show how many were found. A pso-archive line in bcd.cfg or a game's file wins. From the next start. On by default with Faster starts for every game.",
                             isOn: psoArchive) { value in
            SilverspotTranslationCache.psoArchive = value
            psoArchive = value
        }
    }
}

#if !BCD_PREVIEW
/// Settings › Storage › Faster starts (Silverspot, 2026-12-08): Prepare every game, one after another (SilverspotPrepareQueue.swift).
struct SilverspotPrepareAllRow: View {
    @State private var waiting = 0
    @State private var running = false
    @State private var paused = false

    var body: some View {
        let r = SilverspotPrepareQueue.row(waiting: waiting, running: running, paused: paused)
        BCDSettingsActionRow(id: BCDSettingsID.control(.storage, "prepare-all"), title: r.title, note: r.note,
                             detail: running || waiting == 0 ? nil : "\(waiting)", enabled: r.enabled) {
            if running { SilverspotPrepare.shared.stopAll() } else { SilverspotPrepare.shared.prepareAll() }
            refresh()
        }
        .onAppear(perform: refresh)
    }

    private func refresh() {
        let p = SilverspotPrepare.shared
        running = p.preparing != nil || !p.queue.isEmpty
        paused = p.preparing == nil && !p.queue.isEmpty && SilverspotRelaunch.needed   // waits for Silverspot to open again
        waiting = running ? p.queue.count : SilverspotPrepare.candidates().count
    }
}
#endif

/// Settings › Storage › Faster starts (Silverspot, 2026-12-04): the shader and code caches each game has, largest first, with a Clear
/// for each, and what backups keep. Foundation only, so the preview build takes it too.
enum SilverspotCaches {
    static var support: URL? { FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first }
    /// DXMT's caches, one folder per program (tools/patch-winemetal-cache-home.py): Application Support/Silverspot/DXMTCache/dxmt.
    static var dxmt: URL? { support?.appendingPathComponent("Silverspot/DXMTCache/dxmt", isDirectory: true) }
    static let backupNote = "Games and caches are not backed up to iCloud or a computer; saves and settings are."

    struct Game: Identifiable, Equatable { var id: String { name }; var name: String; var bytes: Int64 }

    static func games() -> [Game] {
        let fm = FileManager.default
        guard let dxmt, let names = try? fm.contentsOfDirectory(atPath: dxmt.path) else { return [] }
        return names.map { Game(name: $0, bytes: size(dxmt.appendingPathComponent($0))) }.filter { $0.bytes > 0 }.sorted { $0.bytes > $1.bytes }
    }

    static func clear(_ name: String) {
        guard let dxmt, !name.isEmpty, !name.contains("/") else { return }
        try? FileManager.default.removeItem(at: dxmt.appendingPathComponent(name, isDirectory: true))
    }

    static func size(_ url: URL) -> Int64 {
        guard let e = FileManager.default.enumerator(at: url, includingPropertiesForKeys: [.totalFileAllocatedSizeKey]) else { return 0 }
        var total: Int64 = 0
        for case let f as URL in e { total += Int64((try? f.resourceValues(forKeys: [.totalFileAllocatedSizeKey]))?.totalFileAllocatedSize ?? 0) }
        return total
    }
}

struct SilverspotCacheRows: View {
    @State private var games: [SilverspotCaches.Game] = []

    var body: some View {
        ForEach(games) { game in
            BCDSettingsActionRow(id: BCDSettingsID.control(.storage, "cache-" + game.name), title: "Clear shaders of \(game.name)",
                                 note: ByteCountFormatter.string(fromByteCount: game.bytes, countStyle: .file)
                                    + ". The next start compiles them again.", symbol: "trash", destructive: true) {
                SilverspotCaches.clear(game.name)
                refresh()
            }
        }
        BCDSettingsInfoRow(title: "Backups", note: SilverspotCaches.backupNote, value: "")
            .onAppear(perform: refresh)
    }

    private func refresh() {
        DispatchQueue.global(qos: .utility).async {
            let list = SilverspotCaches.games()
            DispatchQueue.main.async { games = list }
        }
    }
}
