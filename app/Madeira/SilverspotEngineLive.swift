// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): the engine classifier's memory, its log line and its row on the game page (roadmap E1).

import Foundation

// SilverspotEngine.classify runs in the background (a utility queue, one game at a time) when a game page opens or a game starts and
// the game's program is new or changed since the last look; nothing waits for it. The answer is kept per game in
// Application Support/Silverspot/Engines.json, logged once as "[engine] <game>: <family> <version> (<variant>) from <file>", and
// shown in the game page's Faster starts section. The engine lanes and the Prepare plan read it from here.
enum SilverspotEngineStore {
    struct Stored: Codable {
        var result: SilverspotEngine.Result
        var root: String
        var program: String
        var stamp: Double      // the program's modification time: a game update looks again
        var at: Date
    }

    private static let queue = DispatchQueue(label: "silverspot.engine", qos: .utility)
    private static let lock = NSLock()
    private static var memory: [String: Stored]?

    static var file: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/Engines.json")
    }

    static func loadAll() -> [String: Stored] {
        lock.lock(); defer { lock.unlock() }
        if let memory { return memory }
        let all = file.flatMap { try? Data(contentsOf: $0) }.flatMap { try? JSONDecoder().decode([String: Stored].self, from: $0) } ?? [:]
        memory = all
        return all
    }

    private static func save(_ game: String, _ s: Stored) {
        var all = loadAll()
        all[game] = s
        lock.lock(); memory = all; lock.unlock()
        guard let file, let data = try? JSONEncoder().encode(all) else { return }
        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? data.write(to: file, options: .atomic)
    }

    /// The game's engine as last classified (nil before the first look).
    static func known(_ game: String) -> SilverspotEngine.Result? { loadAll()[game]?.result }

    /// The same, for the game whose program this is (a start knows its program, not the page's game id). Roadmap N1.
    static func known(program: URL) -> SilverspotEngine.Result? { loadAll().values.first { $0.program == program.path }?.result }

    private static func stamp(_ program: URL) -> Double {
        ((try? FileManager.default.attributesOfItem(atPath: program.path))?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0
    }

    /// Classifies the game's folder in the background when it was never classified or its program changed; `done` runs on the main
    /// thread after a new answer.
    static func refresh(game: String, program: URL, done: (() -> Void)? = nil) {
        queue.async {
            let s = stamp(program)
            if let old = loadAll()[game], old.program == program.path, old.stamp == s { return }
            let root = SilverspotSkipIntro.root(ofProgram: program)
            let r = SilverspotEngine.classify(root)
            save(game, Stored(result: r, root: root.path, program: program.path, stamp: s, at: Date()))
            LogStore.shared.log(logLine(game, r))
            if let done { DispatchQueue.main.async(execute: done) }
        }
    }

    /// The game about to start (SilverspotDefaults.lines, before Wine): a look in the background if needed.
    static func refreshAtStart() {
        guard let entry = LibraryModel.shared.activeEntry, entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) else { return }
        refresh(game: entry.steamAppID.map(BCDLiveID.steam) ?? BCDLiveID.local(entry.id), program: program)
    }

    static func libraryWords(_ r: SilverspotEngine.Result) -> String {
        r.libraries.sorted { $0.key < $1.key }.map { $0.value.isEmpty ? $0.key : "\($0.key) \($0.value)" }.joined(separator: ", ")
    }

    static func logLine(_ game: String, _ r: SilverspotEngine.Result) -> String {
        var line = "[engine] \(game): \(r.words)"
        if !r.evidence.isEmpty { line += " from \(r.evidence)" }
        if !r.libraries.isEmpty { line += "; libraries: " + libraryWords(r) }
        if !r.complete { line += " (the folder was only partly read)" }
        return line
    }
}

// MARK: - The game page

extension BCDGamePageLive {
    /// Faster starts › Engine: what the folder holds, and the open-source libraries beside it.
    func silverspotEngineRow(_ game: BCDGame) -> BCDGameSetting? {
        guard let entry = entry(for: game), entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) else { return nil }
        SilverspotEngineStore.refresh(game: game.id, program: program) { [weak self] in self?.onChange?() }
        guard let r = SilverspotEngineStore.known(game.id) else {
            return BCDGameSetting(id: "silverspot.engine", title: "Engine", kind: .info, value: "Looking…", note: nil)
        }
        var note = r.family == .unknown ? "No engine Silverspot knows was found in the game's folder." : "Found from \(r.evidence)."
        if !r.libraries.isEmpty { note += " Open-source libraries: " + SilverspotEngineStore.libraryWords(r) + "." }
        if !r.complete { note += " The folder was only partly read." }
        return BCDGameSetting(id: "silverspot.engine", title: "Engine", kind: .info, value: r.words, note: note)
    }
}
