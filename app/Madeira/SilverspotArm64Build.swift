// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): roadmap N3, a game's own Windows ARM64 build from Steam, started natively (no FEX).

import Foundation

// A few Steam games now ship a native Windows ARM64 build beside the x64 one (Kingdom Come: Deliverance II since its patch 1.5.3,
// March 2026). Wine's aarch64-windows core runs any ARM64 program natively (WineProcessBridge.m, madeira_target_is_native_arm64), so
// such a game needs no FEX at all. Valve has not documented how appinfo marks those builds, so this lane does not trust a key: it
// looks in the game's install folder for a program whose PE header says ARM64 (machine 0xAA64) and whose name is the game's own
// program (the same file name in another folder, or the name with an arm64 suffix). The ARM64 program qualifies only when every
// library it imports (and delay-loads) that sits in its own folder is ARM64 too; an x64 library there could not load into it.
//
//   steam-arm64 = native | emulated        a game's own file wins over bcd.cfg; unset is automatic
//   automatic                              native with experimental-speed = 1, emulated otherwise
//
// The depot side (SteamAppInfo.installDepots): with the lane on in bcd.cfg, a Windows depot whose osarch looks like ARM (armLike) is
// taken as well as the x64 ones, so the fallback keeps working. The install log's [steam-depot] selection line and Dock's launch
// option lines show every osarch value, which answers on a device how Steam marks them. Only a game started directly (not through
// Steam's client, which runs its own x64 choice) can take the lane. A start on it that crashes, or ends before its first frame, falls
// back to the game's own x64 program until the game page's Try again, as the other lanes do. Log tag: [arm64-build].
enum SilverspotArm64Build {
    static let key = "steam-arm64"
    static let fellBackKey = "silverspot.arm64Build.fellBack"
    static let rowID = "silverspot.arm64Build"
    static let arm64 = 0xAA64
    /// The folder walk's bounds: files and folders visited, folder depth below the install root, programs whose header is read.
    static let maxEntries = 6000, maxDepth = 6, maxPrograms = 128
    /// Folders the walk skips: redistributable installers and anti-cheat, never the game's own program.
    static let skippedFolders = ["_commonredist", "redist", "directx", "vcredist", "__installer", "easyanticheat", "battleye", "support"]

    /// A Steam osarch value that could mean ARM64. Valve documents "32" and "64" only; the device logs show what an ARM64 depot uses.
    static func armLike(_ osarch: String) -> Bool {
        ["arm64", "aarch64", "arm", "a64", "arm64ec"].contains(osarch.trimmingCharacters(in: .whitespaces).lowercased())
    }

    // MARK: PE headers

    static func u16(_ b: [UInt8], _ o: Int) -> Int { o >= 0 && o + 2 <= b.count ? Int(b[o]) | Int(b[o + 1]) << 8 : 0 }
    static func u32(_ b: [UInt8], _ o: Int) -> Int { o >= 0 && o + 4 <= b.count ? u16(b, o) | u16(b, o + 2) << 16 : 0 }

    /// IMAGE_FILE_HEADER.Machine of a PE file's first bytes, nil when it is not one.
    static func machine(_ head: Data) -> Int? {
        let b = [UInt8](head)
        guard b.count >= 64, b[0] == 0x4D, b[1] == 0x5A else { return nil }
        let pe = u32(b, 60)
        guard pe > 0, pe + 6 <= b.count, b[pe] == 0x50, b[pe + 1] == 0x45, b[pe + 2] == 0, b[pe + 3] == 0 else { return nil }
        return u16(b, pe + 4)
    }

    struct PE: Equatable {
        var machine: Int
        var imports: [String]   // the libraries it imports and delay-loads, as written, in order, without repeats
    }

    /// Reads a PE file's machine and import names through `read(offset, count)` (a file or test bytes). nil when it is not a PE
    /// file; a damaged import table gives the names read before it.
    static func pe(_ read: (Int, Int) -> Data?) -> PE? {
        guard let headData = read(0, 65536) else { return nil }
        let h = [UInt8](headData)
        guard let m = machine(headData) else { return nil }
        let pe = u32(h, 60)
        let sections = u16(h, pe + 6), optSize = u16(h, pe + 20), opt = pe + 24
        let magic = u16(h, opt)
        let dirs: Int, count: Int
        switch magic {
        case 0x20B: dirs = opt + 112; count = u32(h, opt + 108)
        case 0x10B: dirs = opt + 96; count = u32(h, opt + 92)
        default: return PE(machine: m, imports: [])
        }
        struct Section { var va: Int; var size: Int; var raw: Int; var ptr: Int }
        var table: [Section] = []
        for i in 0..<min(sections, 96) {
            let s = opt + optSize + i * 40
            guard s + 40 <= h.count else { break }
            table.append(Section(va: u32(h, s + 12), size: max(u32(h, s + 8), u32(h, s + 16)), raw: u32(h, s + 16), ptr: u32(h, s + 20)))
        }
        func offset(_ rva: Int) -> Int? {
            guard rva > 0 else { return nil }
            for s in table where rva >= s.va && rva < s.va + s.size && rva - s.va < s.raw { return s.ptr + (rva - s.va) }
            return nil
        }
        func name(_ rva: Int) -> String? {
            guard let o = offset(rva), let d = read(o, 256) else { return nil }
            let bytes = [UInt8](d.prefix { $0 != 0 })
            guard !bytes.isEmpty, bytes.count < 256, bytes.allSatisfy({ $0 > 0x20 && $0 < 0x7F }) else { return nil }
            return String(decoding: bytes, as: UTF8.self)
        }
        var names: [String] = [], seen = Set<String>()
        func add(_ n: String?) {
            guard let n, seen.insert(n.lowercased()).inserted else { return }
            names.append(n)
        }
        // Directory 1: IMAGE_IMPORT_DESCRIPTOR, 20 bytes, the name's RVA at 12. Directory 13: the delay-load descriptor, 32 bytes, the
        // name's RVA at 4 (bit 0 of its attributes set; the old form holds addresses, not RVAs, and is skipped).
        for (index, size, at) in [(1, 20, 12), (13, 32, 4)] where index < count {
            let rva = u32(h, dirs + index * 8), length = u32(h, dirs + index * 8 + 4)
            guard rva > 0, length > 0, let o = offset(rva), let d = read(o, min(length, 64 * 1024)) else { continue }
            let b = [UInt8](d)
            var i = 0
            while i + size <= b.count, i / size < 512 {
                let n = u32(b, i + at)
                if n == 0 { break }
                if index == 1 || u32(b, i) & 1 == 1 { add(name(n)) }
                i += size
            }
        }
        return PE(machine: m, imports: names)
    }

    /// The same for a file on disk.
    static func pe(_ url: URL) -> PE? {
        guard let h = try? FileHandle(forReadingFrom: url) else { return nil }
        defer { try? h.close() }
        return pe { offset, count in
            guard (try? h.seek(toOffset: UInt64(offset))) != nil else { return nil }
            return try? h.read(upToCount: count)
        }
    }

    // MARK: Which program

    /// A program's name, lowercased and without ".exe".
    static func stem(_ name: String) -> String {
        let n = name.lowercased()
        return n.hasSuffix(".exe") ? String(n.dropLast(4)) : n
    }

    /// The name with an ARM64 suffix taken off ("Game_arm64", "Game-ARM64", "GameArm64", "Game_a64" give "game").
    static func withoutArmSuffix(_ stem: String) -> String {
        for suffix in ["_arm64ec", "-arm64ec", "_arm64", "-arm64", ".arm64", "arm64", "_aarch64", "-aarch64", "_a64", "-a64"]
        where stem.hasSuffix(suffix) && stem.count > suffix.count {
            return String(stem.dropLast(suffix.count))
        }
        return stem
    }

    struct Program: Equatable {
        var path: String    // relative to the install root, "/" between folders
        var machine: Int
    }

    /// The ARM64 build of `program` among the programs found, nil when there is none. The same file name in another folder comes
    /// first, then the name with an ARM64 suffix; then the shorter path, then the path's order.
    static func pick(program: String, among programs: [Program]) -> String? {
        let name = (program as NSString).lastPathComponent
        let own = withoutArmSuffix(stem(name))
        func rank(_ p: Program) -> Int? {
            guard p.machine == arm64, p.path.lowercased() != program.lowercased() else { return nil }
            let other = (p.path as NSString).lastPathComponent
            if other.lowercased() == name.lowercased() { return 0 }
            if withoutArmSuffix(stem(other)) == own, stem(other) != own { return 1 }
            return nil
        }
        return programs.compactMap { p in rank(p).map { (rank: $0, path: p.path) } }
            .min { a, b in
                if a.rank != b.rank { return a.rank < b.rank }
                if a.path.count != b.path.count { return a.path.count < b.path.count }
                return a.path < b.path
            }?.path
    }

    enum Verdict: Equatable {
        case no(String)
        case eligible(String)   // the ARM64 program, relative to the install root
    }

    /// Pure: whether the game can start on its ARM64 build. `foreign` are the libraries the ARM64 program loads from its own folder
    /// that are not ARM64.
    static func verdict(programMachine: Int?, pick: String?, foreign: [String]) -> Verdict {
        if programMachine == arm64 { return .no("its program is ARM64 already, so it runs natively as it is") }
        guard let pick else { return .no("its install folder holds no Windows ARM64 build of its program") }
        guard foreign.isEmpty else {
            return .no("the ARM64 build loads libraries from its folder that are not ARM64 (" + foreign.prefix(3).joined(separator: ", ")
                       + (foreign.count > 3 ? ", …" : "") + ")")
        }
        return .eligible(pick)
    }

    struct Choice: Equatable {
        var native: Bool
        var why: String
    }

    /// Native or emulated for one start. Pure.
    static func choose(setting: String?, experimentalSpeed: Bool, fellBack: String?) -> Choice {
        let value = (setting ?? "").trimmingCharacters(in: .whitespaces).lowercased()
        if value == "emulated" { return Choice(native: false, why: "steam-arm64 = emulated") }
        let wanted: String
        if value == "native" { wanted = "steam-arm64 = native" } else if experimentalSpeed { wanted = "experimental-speed = 1" } else {
            return Choice(native: false, why: "the default")
        }
        if let fellBack { return Choice(native: false, why: "fell back: \(fellBack)") }
        return Choice(native: true, why: wanted)
    }

    /// The game's install root: the folder under steamapps/common, else the program's own folder.
    static func installRoot(of program: URL) -> URL {
        let parts = program.standardizedFileURL.pathComponents
        for i in stride(from: parts.count - 2, through: 1, by: -1)
        where parts[i].lowercased() == "common" && parts[i - 1].lowercased() == "steamapps" && i + 2 < parts.count {
            return URL(fileURLWithPath: NSString.path(withComponents: Array(parts[...(i + 1)])), isDirectory: true)
        }
        return program.deletingLastPathComponent()
    }

    struct Look: Equatable {
        var programMachine: Int?
        var pick: String?
        var foreign: [String]
        var programs: Int   // programs whose header was read
    }

    /// Looks for the ARM64 build under the install root (bounded: maxEntries, maxDepth, maxPrograms) and checks its libraries.
    static func scan(program: URL, root: URL) -> Look {
        let fm = FileManager.default
        let base = root.standardizedFileURL.path
        func relative(_ url: URL) -> String? {
            let p = url.standardizedFileURL.path
            return p.hasPrefix(base + "/") ? String(p.dropFirst(base.count + 1)) : nil
        }
        func head(_ url: URL) -> Int? {
            guard let h = try? FileHandle(forReadingFrom: url) else { return nil }
            defer { try? h.close() }
            return (try? h.read(upToCount: 4096)).flatMap { machine($0) }
        }
        let own = relative(program) ?? program.lastPathComponent
        var look = Look(programMachine: head(program), pick: nil, foreign: [], programs: 0)
        var found: [Program] = []
        if let walk = fm.enumerator(at: root, includingPropertiesForKeys: [.isDirectoryKey], options: [.skipsHiddenFiles, .skipsPackageDescendants]) {
            var visited = 0
            for case let url as URL in walk {
                visited += 1
                if visited > maxEntries || look.programs >= maxPrograms { break }
                let isFolder = (try? url.resourceValues(forKeys: [.isDirectoryKey]))?.isDirectory == true
                if isFolder {
                    let name = url.lastPathComponent.lowercased()
                    if walk.level >= maxDepth || skippedFolders.contains(name) { walk.skipDescendants() }
                    continue
                }
                guard url.pathExtension.lowercased() == "exe", let rel = relative(url), rel.lowercased() != own.lowercased() else { continue }
                look.programs += 1
                if let m = head(url) { found.append(Program(path: rel, machine: m)) }
            }
        }
        look.pick = pick(program: own, among: found)
        if let p = look.pick {
            let exe = root.appendingPathComponent(p)
            let folder = exe.deletingLastPathComponent()
            var here: [String: URL] = [:]
            for f in (try? fm.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? [] { here[f.lastPathComponent.lowercased()] = f }
            for lib in pe(exe)?.imports ?? [] {
                guard let f = here[lib.lowercased()] else { continue }
                if head(f) != arm64 { look.foreign.append(lib) }
            }
        }
        return look
    }
}

// MARK: - The game's folder, looked at once per program

extension SilverspotArm64Build {
    private static let lock = NSLock()
    private static var looks: [String: (stamp: Double, look: Look)] = [:]
    private static var looking: Set<String> = []
    private static let queue = DispatchQueue(label: "silverspot.arm64-build", qos: .utility)

    private static func stamp(_ url: URL) -> Double {
        ((try? url.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate?.timeIntervalSince1970) ?? 0
    }

    static func look(_ program: URL) -> Look {
        let l = scan(program: program, root: installRoot(of: program))
        lock.lock(); looks[program.path] = (stamp(program), l); lock.unlock()
        return l
    }

    static func cached(_ program: URL) -> Look? {
        lock.lock(); defer { lock.unlock() }
        guard let c = looks[program.path], c.stamp == stamp(program) else { return nil }
        return c.look
    }

    /// The cached look, or nil while one runs on the utility queue (`done` then runs on the main queue).
    static func lookLater(_ program: URL, done: @escaping () -> Void) -> Look? {
        if let c = cached(program) { return c }
        lock.lock(); let first = looking.insert(program.path).inserted; lock.unlock()
        guard first else { return nil }
        queue.async {
            _ = look(program)
            lock.lock(); looking.remove(program.path); lock.unlock()
            DispatchQueue.main.async(execute: done)
        }
        return nil
    }

    static func fellBack(_ windowsPath: String) -> String? {
        (UserDefaults.standard.dictionary(forKey: fellBackKey) as? [String: String])?[windowsPath]
    }

    static func setFellBack(_ reason: String?, _ windowsPath: String) {
        var all = (UserDefaults.standard.dictionary(forKey: fellBackKey) as? [String: String]) ?? [:]
        all[windowsPath] = reason
        UserDefaults.standard.set(all, forKey: fellBackKey)
    }

    static func choice(for entry: LibraryEntry) -> Choice {
        let path = entry.windowsPath
        return choose(setting: GameProfile(windowsPath: path).get(key) ?? MadeiraConfig.get(key),
                      experimentalSpeed: MadeiraConfig.get("experimental-speed") == "1", fellBack: fellBack(path))
    }

    /// The depot side, for SteamAppInfo.installDepots: bcd.cfg's own choice (a game's file does not exist before its install).
    static var takesDepots: Bool {
        choose(setting: MadeiraConfig.get(key), experimentalSpeed: MadeiraConfig.get("experimental-speed") == "1", fellBack: nil).native
    }
}

// MARK: - At a start

extension SilverspotArm64Build {
    private static var current: (path: String, title: String)?

    static func env(_ name: String) -> String? { getenv(name).map { String(cString: $0) } }

    /// The launch worker, before Wine starts (SilverspotFastLoad.apply, after the Godot and .NET lanes, which win when they took the
    /// start): on the lane, the program becomes the game's own ARM64 build.
    static func applyAtStart() {
        lock.lock(); current = nil; lock.unlock()
        guard let entry = LibraryModel.shared.activeEntry, SilverspotGodotLane.direct(entry), env("MADEIRA_DOCK_SESSION") == nil,
              env("MADEIRA_EXE")?.caseInsensitiveCompare(entry.launchWindowsPath) == .orderedSame,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) else { return }
        let c = choice(for: entry)
        guard c.native else { return }
        let l = cached(program) ?? look(program)
        let v = verdict(programMachine: l.programMachine, pick: l.pick, foreign: l.foreign)
        guard case .eligible(let rel) = v else {
            if case .no(let why) = v, l.pick != nil { LogStore.shared.log("[arm64-build] \(entry.title): the game's own program (emulated): \(why)") }
            return
        }
        let arm = installRoot(of: program).appendingPathComponent(rel)
        guard let armPath = GameLibrary.windowsPath(for: arm) else { return }
        let x64Folder = LibraryEntry.folder(of: entry.launchWindowsPath), armFolder = LibraryEntry.folder(of: armPath)
        let workdir = entry.launchDirectory.caseInsensitiveCompare(x64Folder) == .orderedSame ? armFolder : entry.launchDirectory
        setenv("MADEIRA_EXE", armPath, 1)
        if workdir.caseInsensitiveCompare(armFolder) == .orderedSame { unsetenv("MADEIRA_WORKDIR") } else { setenv("MADEIRA_WORKDIR", workdir, 1) }
        lock.lock(); current = (entry.windowsPath, entry.title); lock.unlock()
        LogStore.shared.log("[arm64-build] \(entry.title): its own ARM64 build \(rel) (native, no FEX), because \(c.why)")
    }

    /// The session has ended (LibraryModel, with the other lanes'): a start on the lane that crashed, or ended by itself before its
    /// first frame, falls back.
    static func sessionEnded(crashStatus: UInt32?, presents: Int, quitRequested: Bool) {
        lock.lock(); let s = current; current = nil; lock.unlock()
        guard let s else { return }
        let reason: String
        if let crashStatus {
            reason = String(format: "a start on it crashed (%08x)", crashStatus)
        } else if presents == 0 && !quitRequested {
            reason = "a start on it ended before its first frame"
        } else {
            return
        }
        let day = DateFormatter.localizedString(from: Date(), dateStyle: .medium, timeStyle: .none)
        setFellBack("\(reason), \(day)", s.path)
        LogStore.shared.log("[arm64-build] \(s.title): \(reason); its next start uses the game's own x64 program (emulated) again")
    }
}

// MARK: - The game page

extension BCDGamePageLive {
    /// Faster starts › ARM64 build: shown only for a game whose install folder holds an ARM64 build of its program.
    func silverspotArm64Row(_ game: BCDGame) -> BCDGameSetting? {
        guard let entry = entry(for: game), entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) else { return nil }
        typealias A = SilverspotArm64Build
        let id = A.rowID, title = "ARM64 build"
        guard let l = A.lookLater(program, done: { [weak self] in self?.onChange?() }), l.pick != nil, l.programMachine != A.arm64 else { return nil }
        let v = A.verdict(programMachine: l.programMachine, pick: l.pick, foreign: l.foreign)
        guard case .eligible(let rel) = v else {
            if case .no(let why) = v {
                return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated", note: "The game ships an ARM64 build, but \(why).")
            }
            return nil
        }
        let c = A.choice(for: entry)
        if let fell = A.fellBack(entry.windowsPath), !c.native, c.why.hasPrefix("fell back") {
            return BCDGameSetting(id: id, title: "Try its ARM64 build again", kind: .action,
                                  note: "Experimental. The last start on the game's own ARM64 build went wrong (\(fell)), so it runs its x64 program, "
                                      + "emulated. Its next start tries the ARM64 build again.")
        }
        guard c.native else {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated",
                                  note: "The game ships its own Windows ARM64 build (\(rel)), which runs natively with no translation. steam-arm64 = native "
                                      + "in the game's settings (or experimental-speed = 1 in bcd.cfg) starts it. Not tried on a device yet.")
        }
        guard A.direct(entry) else {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated",
                                  note: "The game starts through Steam's client, which runs its x64 program. Game details › Steam › Program › The game "
                                      + "starts it directly, and then on its ARM64 build.")
        }
        return BCDGameSetting(id: id, title: title, kind: .info, value: "Native",
                              note: "The game's own ARM64 build (\(rel)) runs natively, because \(c.why). Experimental: a start that crashes goes back "
                                  + "to its x64 program by itself.")
    }

    /// True when `setting` was the row: Try again.
    func silverspotArm64Set(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotArm64Build.rowID else { return false }
        if let entry = entry(for: game) { SilverspotArm64Build.setFellBack(nil, entry.windowsPath) }
        onChange?()
        return true
    }
}

extension SilverspotArm64Build {
    static func direct(_ entry: LibraryEntry) -> Bool { SilverspotGodotLane.direct(entry) }
}
