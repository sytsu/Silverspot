// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): record a game's startup files and read them ahead at the next Play (brief L4).
// Silverspot (2026-12-12): on with fast-starts, and read ahead before the tap too (docs/silverspot/next-speed.md). Not tried on a device.

import Darwin
import Foundation
import os

// With fast-starts on (the default), or bcd.cfg's readahead = 1; readahead = 0 turns it off (in a game's own file: for that game):
// - Record: for the first 60 s of each start, every 0.25 s, the files Silverspot's process holds open (Wine runs in this process, so
//   these are the game's) are listed with proc_pidinfo and F_GETPATH; regular files of 64 KB or more outside the app bundle are kept
//   in the order first seen, with their sizes. Files opened and closed between two looks are missed; the big archives a game keeps
//   open, which is where the time goes, are not. Saved at 60 s (or at the end, after at least 20 s) in
//   Application Support/Silverspot/ReadAhead/<game>.json, paths under the app's home kept relative to it (the container moves on an
//   app update).
// - Replay: at the next Play (SilverspotLaunchTimeline.begin, the tap), a utility-QoS thread asks the kernel to read each file ahead
//   (fcntl F_RDADVISE), in the recorded order: at most 128 MB a file and 1 GB in all, and it stops when iOS leaves Silverspot less than
//   1.5 GB (os_proc_available_memory). The page cache it fills is clean file memory, not the app's own.
// - Before the tap (2026-12-12): when a game's page opens, or Silverspot comes to the front with a game to continue, the same list is
//   read ahead once per run of the app (two games at most), so the files are in memory when Play is tapped. Not while a game runs,
//   in Low Power Mode or when the device is hot.
// Log tag: [readahead].
final class SilverspotReadAhead: @unchecked Sendable {
    static let shared = SilverspotReadAhead()
    static let key = "readahead"
    static let recordFor: TimeInterval = 60, minimumToSave: TimeInterval = 20, every: TimeInterval = 0.25
    static let minimumFile: Int64 = 64 << 10, perFileCap: Int64 = 128 << 20, totalCap: Int64 = 1 << 30
    static let memoryMargin = 1536 << 20

    struct File: Codable, Equatable {
        var path: String
        var size: Int64
    }

    struct List: Codable {
        var game: String
        var recorded: Date
        var files: [File]
    }

    private let queue = DispatchQueue(label: "silverspot.readahead", qos: .utility)
    private var timer: DispatchSourceTimer?
    private var game: String?
    private var started = Date()
    private var seen = Set<String>()
    private var files: [File] = []
    private var replaying = false

    static let warmLimit = 2

    /// readahead: "1" on, "0" off; no line: on with fast-starts. Pure.
    static func enabled(setting: String?, fastStarts: Bool) -> Bool { setting == "1" || (setting != "0" && fastStarts) }

    /// Whether a game's list is read ahead before Play is tapped: once per run of the app, `warmLimit` games at most. Pure.
    static func shouldWarm(on: Bool, already: [String], game: String, running: Bool, lowPower: Bool, hot: Bool) -> Bool {
        on && !running && !lowPower && !hot && !already.contains(game) && already.count < warmLimit
    }

    static var on: Bool { enabled(setting: MadeiraConfig.get(key), fastStarts: SilverspotTranslationCache.fastStarts || SilverspotTranslationCache.experimentalSpeed) }

    // MARK: Hooks (SilverspotLaunchTimeline)

    /// Play was tapped: read the last list ahead and record this start's.
    func begin(game id: String?) {
        guard Self.on, let id, id != "unknown" else { return }
        // The game's own readahead = 0, or (unless readahead = 1 was written) a game whose faster starts fell back: nothing is read
        // ahead or recorded, and the list from before goes, so nothing is read ahead before the tap either.
        guard !Self.gameOptedOut() else {
            queue.async { if let url = Self.file(id) { try? FileManager.default.removeItem(at: url) } }
            return
        }
        queue.async { [self] in
            stopTimer(save: true)
            if let list = Self.load(id) { replay(list) }
            game = id
            started = Date()
            seen.removeAll()
            files.removeAll()
            let t = DispatchSource.makeTimerSource(queue: queue)
            t.schedule(deadline: .now() + Self.every, repeating: Self.every)
            t.setEventHandler { [weak self] in self?.sample() }
            timer = t
            t.resume()
        }
    }

    /// The start ended (the timeline finished it).
    func end() {
        queue.async { [self] in stopTimer(save: true) }
    }

    /// A game's own readahead = 0.
    private static func gameOptedOut() -> Bool {
        guard let entry = LibraryModel.shared.activeEntry else { return false }
        if GameProfile(windowsPath: entry.windowsPath).get(key) == "0" { return true }
        return MadeiraConfig.get(key) != "1" && SilverspotFastStart.fellBack(entry.windowsPath) != nil
    }

    // MARK: Before the tap (Silverspot, 2026-12-12)

    /// Games read ahead before the tap in this run of the app.
    private var warmed: [String] = []

    /// A game's page opened, or Silverspot came to the front with a game to continue: its last list is read ahead now.
    func warm(game id: String, running: Bool) {
        let on = Self.on, lowPower = ProcessInfo.processInfo.isLowPowerModeEnabled
        let thermal = ProcessInfo.processInfo.thermalState
        let hot = thermal == .serious || thermal == .critical
        queue.async { [self] in
            guard timer == nil, Self.shouldWarm(on: on, already: warmed, game: id, running: running, lowPower: lowPower, hot: hot),
                  let list = Self.load(id) else { return }
            warmed.append(id)
            replay(list, why: "before Play")
        }
    }

    /// Silverspot is in front with nothing running: the game to continue (the most recently played installed one).
    @MainActor static func warmContinue() {
        guard LibraryModel.shared.current == nil,
              let game = BCDLiveStore.shared.store.recent.first(where: { $0.state.isInstalled && !$0.isWindowsDesktop }) else { return }
        shared.warm(game: game.id, running: false)
    }

    // MARK: Recording

    private func sample() {
        let elapsed = Date().timeIntervalSince(started)
        if elapsed >= Self.recordFor { stopTimer(save: true); return }
        let bundle = Bundle.main.bundlePath
        for path in Self.openPaths() where !seen.contains(path) {
            seen.insert(path)
            guard !path.hasPrefix(bundle) else { continue }
            var st = stat()
            guard stat(path, &st) == 0, (st.st_mode & S_IFMT) == S_IFREG, Int64(st.st_size) >= Self.minimumFile else { continue }
            files.append(File(path: Self.stored(path), size: Int64(st.st_size)))
        }
    }

    private func stopTimer(save: Bool) {
        guard let t = timer else { return }
        t.cancel()
        timer = nil
        guard save, let game, Date().timeIntervalSince(started) >= Self.minimumToSave, !files.isEmpty else { return }
        Self.save(List(game: game, recorded: Date(), files: files))
        let mb = files.reduce(Int64(0)) { $0 + $1.size } >> 20
        LogStore.shared.log("[readahead] \(game): recorded \(files.count) startup file(s), \(mb) MB, for the next start")
    }

    private typealias PidInfo = @convention(c) (Int32, Int32, UInt64, UnsafeMutableRawPointer?, Int32) -> Int32
    private static let pidInfo: PidInfo? = {
        guard let h = dlopen(nil, RTLD_NOW), let sym = dlsym(h, "proc_pidinfo") else { return nil }
        return unsafeBitCast(sym, to: PidInfo.self)
    }()

    /// The paths of this process's open vnode descriptors (PROC_PIDLISTFDS, else every descriptor up to 4096).
    static func openPaths() -> [String] {
        var fds: [Int32] = []
        if let pidInfo {
            let pid = getpid()
            let need = pidInfo(pid, 1, 0, nil, 0)   // PROC_PIDLISTFDS: struct proc_fdinfo { int32 fd; uint32 type }
            if need > 0 {
                let count = Int(need) / 8 + 64
                var buf = [UInt32](repeating: 0, count: count * 2)
                let got = buf.withUnsafeMutableBytes { pidInfo(pid, 1, 0, $0.baseAddress, Int32($0.count)) }
                if got > 0 {
                    for i in 0..<(Int(got) / 8) where buf[i * 2 + 1] == 1 { fds.append(Int32(bitPattern: buf[i * 2])) }   // PROX_FDTYPE_VNODE
                }
            }
        }
        if fds.isEmpty { fds = (0..<min(Int32(getdtablesize()), 4096)).filter { fcntl($0, F_GETFD) != -1 } }
        var out: [String] = []
        var path = [CChar](repeating: 0, count: Int(MAXPATHLEN))
        for fd in fds {
            let r = path.withUnsafeMutableBytes { fcntl(fd, F_GETPATH, $0.baseAddress!) }
            if r != -1 { out.append(String(cString: path)) }
        }
        return out
    }

    // MARK: Replay

    private func replay(_ list: List, why: String = "at Play") {
        guard !replaying else { return }
        replaying = true
        defer { replaying = false }
        let t0 = Date()
        var advised: Int64 = 0, count = 0, stoppedForMemory = false
        for file in list.files {
            if advised >= Self.totalCap { break }
            if os_proc_available_memory() < Self.memoryMargin { stoppedForMemory = true; break }
            let path = Self.resolved(file.path)
            let fd = open(path, O_RDONLY)
            guard fd >= 0 else { continue }
            let length = min(file.size, Self.perFileCap, Self.totalCap - advised)
            var advice = radvisory(ra_offset: 0, ra_count: Int32(clamping: length))
            if fcntl(fd, F_RDADVISE, &advice) != -1 { advised += length; count += 1 }
            close(fd)
        }
        LogStore.shared.log("[readahead] \(list.game): \(count) file(s), \(advised >> 20) MB read ahead \(why) in "
                            + String(format: "%.2f", Date().timeIntervalSince(t0)) + " s" + (stoppedForMemory ? " (stopped: memory)" : ""))
    }

    // MARK: Files

    private static var folder: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/ReadAhead", isDirectory: true)
    }

    static func file(_ game: String) -> URL? {
        let safe = String(game.map { $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" ? $0 : "_" }.prefix(80))
        return folder?.appendingPathComponent(safe + ".json")
    }

    static func load(_ game: String) -> List? {
        guard let url = file(game), let data = try? Data(contentsOf: url) else { return nil }
        return try? JSONDecoder().decode(List.self, from: data)
    }

    private static func save(_ list: List) {
        guard let url = file(list.game), let data = try? JSONEncoder().encode(list) else { return }
        try? FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? data.write(to: url, options: .atomic)
    }

    /// "~/" + the path under the app's home, else the path as it is (an external drive).
    static func stored(_ path: String, home: String = NSHomeDirectory()) -> String {
        let h = home.hasSuffix("/") ? home : home + "/"
        if path.hasPrefix(h) { return "~/" + path.dropFirst(h.count) }
        // /private/var/... and /var/... are the same folder.
        if path.hasPrefix("/private" + h) { return "~/" + path.dropFirst(("/private" + h).count) }
        return path
    }

    static func resolved(_ stored: String, home: String = NSHomeDirectory()) -> String {
        stored.hasPrefix("~/") ? (home as NSString).appendingPathComponent(String(stored.dropFirst(2))) : stored
    }
}
