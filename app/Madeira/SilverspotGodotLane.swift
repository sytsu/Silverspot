// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): the Godot lane (roadmap N7): a Godot 4 game's data on Godot's own Windows ARM64 build.

import Compression
import Foundation

// A Godot game ships Godot's x64 export template as its program plus its data (a .pck beside it, or embedded in the program). Godot
// publishes official Windows ARM64 templates from 4.3. This lane starts the ARM64 template of the game's exact version with
// `--main-pack <the game's data>`, so the whole engine runs natively in Wine's aarch64-windows core (WineProcessBridge.m sends any
// ARM64 program there) instead of being emulated.
//
//   engine-lane = native | emulated | auto      a game's own file wins over bcd.cfg; unset is auto
//   auto                                       native with experimental-speed = 1, or when the family passed on a device
//                                              (passedFamilies, empty until then); emulated otherwise
//
// Only when it matches exactly (verdict): the program carries Godot's official version string ("4.3.stable.official", so not a custom
// engine build), the version is 4.3 or later, it is not a C# (.NET) build, its data is found, and its folder has no other libraries
// (GDExtensions: x64 code the ARM64 engine cannot load). The template comes from Godot's release archive
// (github.com/godotengine/godot-builds), and only its one member is read (HTTP ranges, about 25 MB of a 1 GB archive). It goes to
// C:\silverspot\engines\godot\<tag>\; nothing in the game's folder changes. A start on the lane that crashes, or ends by itself before
// its first frame, falls back to the emulated program until the game page's Try again, as the C runtime lane does (roadmap N1).
// Log tag: [godot-lane].
enum SilverspotGodotLane {
    static let key = "engine-lane"
    static let fellBackKey = "silverspot.godotLane.fellBack"
    static let rowID = "silverspot.godotLane"
    /// Engine families whose games passed a device test on this lane. Empty until then.
    static let passedFamilies: Set<String> = []
    /// The archive member: Godot's release template for Windows on ARM64.
    static let member = "templates/windows_release_arm64.exe"
    /// The first Godot with official Windows ARM64 templates.
    static let firstVersion = [4, 3]
    /// Libraries a Godot export may put beside the program that the ARM64 engine does not need (the Direct3D 12 Agility SDK, the DXIL
    /// signer): the ARM64 engine starts from its own folder and never loads these.
    static let ignoredLibraries: Set<String> = ["d3d12core.dll", "d3d12sdklayers.dll", "dxil.dll"]

    struct Build: Equatable, Codable {
        var version: String   // "4.3", "4.4.1"
        var status: String    // "stable", "rc1"
        var mono: Bool        // the C# (.NET) build
        /// The release's tag in godot-builds: "4.3-stable".
        var tag: String { "\(version)-\(status)" }
        var words: String { status == "stable" ? "Godot \(version)" : "Godot \(version) \(status)" }
    }

    /// Godot's official version string, as every official build carries it: "4.3.stable.official", "4.4.1.stable.mono.official",
    /// "4.3.rc1.official". A build from changed sources says "custom_build" instead and gets nil.
    static func build(in text: String) -> Build? {
        let pattern = #"([0-9]+\.[0-9]+(?:\.[0-9]+)?)\.(stable|rc[0-9]+|beta[0-9]+|dev[0-9]+|alpha[0-9]+)(\.mono)?\.official"#
        guard let re = try? NSRegularExpression(pattern: pattern),
              let m = re.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)),
              let v = Range(m.range(at: 1), in: text), let s = Range(m.range(at: 2), in: text) else { return nil }
        return Build(version: String(text[v]), status: String(text[s]), mono: m.range(at: 3).location != NSNotFound)
    }

    /// The version string in a program: every ".official" in it, read in 4 MB pieces (the string sits about three quarters in).
    static func scan(_ program: URL) -> Build? {
        guard let h = try? FileHandle(forReadingFrom: program) else { return nil }
        defer { try? h.close() }
        let needle = Data(".official".utf8)
        var carry = Data()
        while let chunk = try? h.read(upToCount: 4 << 20), !chunk.isEmpty {
            let piece = carry + chunk
            var from = piece.startIndex
            while let r = piece.range(of: needle, in: from..<piece.endIndex) {
                let start = max(piece.startIndex, r.lowerBound - 40)
                let text = String(decoding: piece[start..<r.upperBound], as: UTF8.self)
                if let b = build(in: text) { return b }
                from = r.upperBound
            }
            carry = Data(piece.suffix(64))
        }
        return nil
    }

    static func parts(_ version: String) -> [Int] { version.split(separator: ".").map { Int($0) ?? 0 } }

    static func atLeast(_ version: String, _ minimum: [Int]) -> Bool {
        let v = parts(version)
        for i in 0..<max(v.count, minimum.count) {
            let a = i < v.count ? v[i] : 0, b = i < minimum.count ? minimum[i] : 0
            if a != b { return a > b }
        }
        return true
    }

    static func templateURL(_ b: Build) -> URL {
        URL(string: "https://github.com/godotengine/godot-builds/releases/download/\(b.tag)/Godot_v\(b.tag)_export_templates.tpz")!
    }

    enum Verdict: Equatable {
        case eligible(Build, pack: String)   // the pack's file name in the program's folder (the program's own when embedded)
        case no(String)
    }

    /// Whether the game can run on the lane at all. Pure.
    static func verdict(family: String?, variant: String?, build: Build?, pack: String?, libraries: [String]) -> Verdict {
        guard family == "godot" else { return .no("it is not a Godot game") }
        if variant == "C#" || build?.mono == true {
            return .no("it is a Godot C# game, which needs an ARM64 .NET runtime first (roadmap N4)")
        }
        guard let build else { return .no("its program is not an official Godot build (a custom engine build stays emulated)") }
        guard atLeast(build.version, firstVersion) else {
            return .no("\(build.words) has no official Windows ARM64 build (Godot publishes them from 4.3)")
        }
        guard let pack else { return .no("its game data (.pck) was not found") }
        let own = libraries.filter { !ignoredLibraries.contains($0.lowercased()) }.sorted()
        guard own.isEmpty else {
            return .no("its folder has libraries the ARM64 engine cannot load (" + own.prefix(3).joined(separator: ", ")
                       + (own.count > 3 ? ", …" : "") + ")")
        }
        return .eligible(build, pack: pack)
    }

    struct Choice: Equatable {
        var native: Bool
        var why: String
    }

    /// Native or emulated for one start. Pure.
    static func choose(setting: String?, experimentalSpeed: Bool, family: String?, fellBack: String?) -> Choice {
        let value = (setting ?? "").trimmingCharacters(in: .whitespaces).lowercased()
        if value == "emulated" { return Choice(native: false, why: "engine-lane = emulated") }
        let wanted: String?
        if value == "native" {
            wanted = "engine-lane = native"
        } else if experimentalSpeed {
            wanted = "experimental-speed = 1"
        } else if let family, passedFamilies.contains(family) {
            wanted = "its engine (\(family)) passed on a device"
        } else {
            wanted = nil
        }
        guard let wanted else { return Choice(native: false, why: "the default") }
        if let fellBack { return Choice(native: false, why: "fell back: \(fellBack)") }
        return Choice(native: true, why: wanted)
    }

    // MARK: zip, read by ranges

    struct ZipEnd: Equatable {
        var cdOffset: UInt64
        var cdSize: UInt64
        var zip64End: UInt64?   // where the zip64 end record is, when the classic one is saturated
    }

    struct ZipEntry: Equatable {
        var name: String
        var method: Int
        var crc: UInt32
        var compressed: UInt64
        var size: UInt64
        var localOffset: UInt64
    }

    static func u16(_ b: [UInt8], _ o: Int) -> UInt64 { o + 2 <= b.count ? UInt64(b[o]) | UInt64(b[o + 1]) << 8 : 0 }
    static func u32(_ b: [UInt8], _ o: Int) -> UInt64 { o + 4 <= b.count ? u16(b, o) | u16(b, o + 2) << 16 : 0 }
    static func u64(_ b: [UInt8], _ o: Int) -> UInt64 { o + 8 <= b.count ? u32(b, o) | u32(b, o + 4) << 32 : 0 }

    /// The end record in the archive's last bytes.
    static func zipEnd(_ tail: Data) -> ZipEnd? {
        let b = [UInt8](tail)
        guard b.count >= 22 else { return nil }
        var i = b.count - 22
        while i >= 0 {
            if b[i] == 0x50, b[i + 1] == 0x4B, b[i + 2] == 0x05, b[i + 3] == 0x06 { break }
            i -= 1
        }
        guard i >= 0 else { return nil }
        let size = u32(b, i + 12), offset = u32(b, i + 16), entries = u16(b, i + 10)
        if size == 0xFFFF_FFFF || offset == 0xFFFF_FFFF || entries == 0xFFFF {
            let l = i - 20
            guard l >= 0, b[l] == 0x50, b[l + 1] == 0x4B, b[l + 2] == 0x06, b[l + 3] == 0x07 else { return nil }
            return ZipEnd(cdOffset: 0, cdSize: 0, zip64End: u64(b, l + 8))
        }
        return ZipEnd(cdOffset: offset, cdSize: size, zip64End: nil)
    }

    /// The zip64 end record (56 bytes): the central directory's size and offset.
    static func zip64End(_ d: Data) -> (cdOffset: UInt64, cdSize: UInt64)? {
        let b = [UInt8](d)
        guard b.count >= 56, b[0] == 0x50, b[1] == 0x4B, b[2] == 0x06, b[3] == 0x06 else { return nil }
        return (u64(b, 48), u64(b, 40))
    }

    /// One member of the central directory, with zip64 sizes and offset when the classic fields are saturated.
    static func centralEntry(_ cd: Data, named wanted: String) -> ZipEntry? {
        let b = [UInt8](cd)
        var p = 0
        while p + 46 <= b.count, b[p] == 0x50, b[p + 1] == 0x4B, b[p + 2] == 0x01, b[p + 3] == 0x02 {
            let n = Int(u16(b, p + 28)), e = Int(u16(b, p + 30)), c = Int(u16(b, p + 32))
            guard p + 46 + n + e + c <= b.count else { return nil }
            let name = String(decoding: b[(p + 46)..<(p + 46 + n)], as: UTF8.self)
            if name == wanted {
                var entry = ZipEntry(name: name, method: Int(u16(b, p + 10)), crc: UInt32(u32(b, p + 16)), compressed: u32(b, p + 20),
                                     size: u32(b, p + 24), localOffset: u32(b, p + 42))
                var x = p + 46 + n
                let end = x + e
                while x + 4 <= end {
                    let id = u16(b, x), len = Int(u16(b, x + 2))
                    if id == 1 {
                        var f = x + 4
                        if entry.size == 0xFFFF_FFFF { entry.size = u64(b, f); f += 8 }
                        if entry.compressed == 0xFFFF_FFFF { entry.compressed = u64(b, f); f += 8 }
                        if entry.localOffset == 0xFFFF_FFFF { entry.localOffset = u64(b, f) }
                    }
                    x += 4 + len
                }
                return entry
            }
            p += 46 + n + e + c
        }
        return nil
    }

    /// Where a member's data starts, from its local header's first 30 bytes.
    static func dataOffset(_ header: Data, entryOffset: UInt64) -> UInt64? {
        let b = [UInt8](header)
        guard b.count >= 30, b[0] == 0x50, b[1] == 0x4B, b[2] == 0x03, b[3] == 0x04 else { return nil }
        return entryOffset + 30 + u16(b, 26) + u16(b, 28)
    }

    static let crcTable: [UInt32] = (0..<256).map { n -> UInt32 in
        var c = UInt32(n)
        for _ in 0..<8 { c = c & 1 != 0 ? 0xEDB8_8320 ^ (c >> 1) : c >> 1 }
        return c
    }

    /// CRC-32 (zip's), continued from `crc` (0 to start).
    static func crc32(_ data: Data, _ crc: UInt32 = 0) -> UInt32 {
        var c = ~crc
        data.withUnsafeBytes { raw in
            for byte in raw { c = crcTable[Int((c ^ UInt32(byte)) & 0xFF)] ^ (c >> 8) }
        }
        return ~c
    }

    /// IMAGE_FILE_HEADER.Machine of a PE file's first bytes (0xAA64 for ARM64), nil when it is not one.
    static func machine(_ head: Data) -> Int? {
        let b = [UInt8](head)
        guard b.count >= 64, b[0] == 0x4D, b[1] == 0x5A else { return nil }
        let pe = Int(u32(b, 60))
        guard pe > 0, pe + 6 <= b.count, b[pe] == 0x50, b[pe + 1] == 0x45, b[pe + 2] == 0, b[pe + 3] == 0 else { return nil }
        return Int(u16(b, pe + 4))
    }

    /// Inflates a zip member's data (stored or deflated) from `source` into `target`; throws unless its size and CRC match.
    static func unpack(_ source: URL, to target: URL, method: Int, size: UInt64, crc: UInt32) throws {
        let fm = FileManager.default
        try? fm.removeItem(at: target)
        guard fm.createFile(atPath: target.path, contents: nil) else { throw Failure.files("cannot write \(target.lastPathComponent)") }
        let input = try FileHandle(forReadingFrom: source)
        defer { try? input.close() }
        let output = try FileHandle(forWritingTo: target)
        defer { try? output.close() }
        var sum: UInt32 = 0, written: UInt64 = 0
        let piece = 1 << 20
        switch method {
        case 0:
            while let d = try input.read(upToCount: piece), !d.isEmpty {
                sum = crc32(d, sum); written += UInt64(d.count); try output.write(contentsOf: d)
            }
        case 8:
            let stream = UnsafeMutablePointer<compression_stream>.allocate(capacity: 1)
            defer { stream.deallocate() }
            guard compression_stream_init(stream, COMPRESSION_STREAM_DECODE, COMPRESSION_ZLIB) == COMPRESSION_STATUS_OK else {
                throw Failure.archive("the decompressor did not start")
            }
            defer { compression_stream_destroy(stream) }
            let inBuf = UnsafeMutablePointer<UInt8>.allocate(capacity: piece)
            defer { inBuf.deallocate() }
            let outBuf = UnsafeMutablePointer<UInt8>.allocate(capacity: piece)
            defer { outBuf.deallocate() }
            stream.pointee.src_ptr = UnsafePointer(inBuf)
            stream.pointee.src_size = 0
            var eof = false
            while true {
                if stream.pointee.src_size == 0 && !eof {
                    let d = try input.read(upToCount: piece) ?? Data()
                    if d.isEmpty {
                        eof = true
                    } else {
                        d.copyBytes(to: inBuf, count: d.count)
                        stream.pointee.src_ptr = UnsafePointer(inBuf)
                        stream.pointee.src_size = d.count
                    }
                }
                stream.pointee.dst_ptr = outBuf
                stream.pointee.dst_size = piece
                let status = compression_stream_process(stream, eof ? Int32(bitPattern: COMPRESSION_STREAM_FINALIZE.rawValue) : 0)
                let produced = piece - stream.pointee.dst_size
                if produced > 0 {
                    let d = Data(bytes: outBuf, count: produced)
                    sum = crc32(d, sum); written += UInt64(produced); try output.write(contentsOf: d)
                }
                if status == COMPRESSION_STATUS_END { break }
                if status == COMPRESSION_STATUS_ERROR { throw Failure.archive("the data does not inflate") }
                if eof && produced == 0 && stream.pointee.src_size == 0 { throw Failure.archive("the data ends early") }
            }
        default:
            throw Failure.archive("compression method \(method) is not one Silverspot reads")
        }
        guard written == size else { throw Failure.archive("\(written) bytes instead of \(size)") }
        guard sum == crc else { throw Failure.archive(String(format: "checksum %08x instead of %08x", sum, crc)) }
    }

    enum Failure: LocalizedError, Equatable {
        case network(String), archive(String), files(String), cancelled
        var errorDescription: String? {
            switch self {
            case .network(let s): return "download: " + s
            case .archive(let s): return "Godot's archive: " + s
            case .files(let s): return s
            case .cancelled: return "stopped"
            }
        }
    }
}

// MARK: - The game's folder, looked at once per program

extension SilverspotGodotLane {
    struct Look: Codable, Equatable {
        var program: String
        var stamp: Double
        var build: Build?
        var pack: String?          // file name in the program's folder
        var libraries: [String]    // other .dll files in the program's folder
    }

    private static let lock = NSLock()
    private static var looks: [String: Look] = [:]
    private static var looking: Set<String> = []
    private static let queue = DispatchQueue(label: "silverspot.godot-lane", qos: .utility)

    private static func stamp(_ url: URL) -> Double {
        ((try? FileManager.default.attributesOfItem(atPath: url.path))?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0
    }

    /// Reads the program and its folder (a full read of the program: off the main thread).
    static func look(_ program: URL) -> Look {
        let fm = FileManager.default
        let folder = program.deletingLastPathComponent()
        let names = (try? fm.contentsOfDirectory(atPath: folder.path)) ?? []
        let stem = program.deletingPathExtension().lastPathComponent.lowercased()
        let packs = names.filter { $0.lowercased().hasSuffix(".pck") }
            .sorted { ($0.lowercased() == stem + ".pck" ? 0 : 1, $0) < ($1.lowercased() == stem + ".pck" ? 0 : 1, $1) }
        var pack = packs.first { SilverspotEngine.godotPack(folder.appendingPathComponent($0)) != nil }
        if pack == nil, SilverspotEngine.embeddedGodotPack(program) != nil { pack = program.lastPathComponent }
        let libraries = names.filter { $0.lowercased().hasSuffix(".dll") }
        let l = Look(program: program.path, stamp: stamp(program), build: scan(program), pack: pack, libraries: libraries)
        lock.lock(); looks[program.path] = l; lock.unlock()
        return l
    }

    /// The last look when the program did not change since.
    static func cached(_ program: URL) -> Look? {
        lock.lock(); let l = looks[program.path]; lock.unlock()
        guard let l, l.stamp == stamp(program) else { return nil }
        return l
    }

    /// The cached look, else one in the background (`done` on the main thread).
    static func lookLater(_ program: URL, done: @escaping () -> Void) -> Look? {
        if let l = cached(program) { return l }
        lock.lock()
        let busy = looking.contains(program.path)
        looking.insert(program.path)
        lock.unlock()
        if !busy {
            queue.async {
                _ = look(program)
                lock.lock(); looking.remove(program.path); lock.unlock()
                DispatchQueue.main.async(execute: done)
            }
        }
        return nil
    }

    // MARK: the template on the drive

    static func windowsPath(_ b: Build) -> String {
        "C:\\silverspot\\engines\\godot\\\(b.tag)\\godot.windows.template_release.arm64.exe"
    }

    static func hostURL(_ b: Build) -> URL? { LibraryEntry.hostURL(ofWindowsPath: windowsPath(b)) }

    /// True when the ARM64 template of this release is on the drive.
    static func installed(_ b: Build) -> Bool {
        guard let url = hostURL(b), let h = try? FileHandle(forReadingFrom: url) else { return false }
        defer { try? h.close() }
        return (try? h.read(upToCount: 4096)).flatMap { machine($0) } == 0xAA64
    }

    // MARK: state

    static func fellBack(_ windowsPath: String) -> String? {
        (UserDefaults.standard.dictionary(forKey: fellBackKey) as? [String: String])?[windowsPath]
    }

    static func setFellBack(_ reason: String?, _ windowsPath: String) {
        var all = (UserDefaults.standard.dictionary(forKey: fellBackKey) as? [String: String]) ?? [:]
        all[windowsPath] = reason
        UserDefaults.standard.set(all, forKey: fellBackKey)
    }

    static func choice(for entry: LibraryEntry, family: String?) -> Choice {
        let path = entry.windowsPath
        return choose(setting: GameProfile(windowsPath: path).get(key) ?? MadeiraConfig.get(key),
                      experimentalSpeed: MadeiraConfig.get("experimental-speed") == "1", family: family, fellBack: fellBack(path))
    }

    /// A start that the lane can take: a program started directly (not through Steam's client in BCD Dock, a batch file or the
    /// services batch).
    static func direct(_ entry: LibraryEntry) -> Bool {
        entry.desktop != true && (entry.steamAppID == nil || entry.startsSteamGameDirectly) && !entry.launchWindowsPath.lowercased().hasSuffix(".bat")
            && !entry.launchWindowsPath.lowercased().hasSuffix(".cmd")
    }

    private static var current: (path: String, title: String)?

    /// Games whose Prepare should download a template first (the game page fills it when it shows the lane), by game id.
    @MainActor static var wanted: [String: Build] = [:]
}

// MARK: - At a start

extension SilverspotGodotLane {
    /// The launch worker, before Wine starts (SilverspotFastLoad.apply, after the intro rule): on the lane, the program becomes the ARM64
    /// template with the game's data, in the game's own folder.
    static func applyAtStart() {
        lock.lock(); current = nil; lock.unlock()
        guard let entry = LibraryModel.shared.activeEntry, direct(entry),
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath),
              let known = SilverspotEngineStore.known(program: program), known.family == .godot else { return }
        let exe = env("MADEIRA_EXE") ?? ""
        guard env("MADEIRA_DOCK_SESSION") == nil, !exe.lowercased().hasSuffix("cmd.exe"), !exe.lowercased().hasSuffix("explorer.exe") else { return }
        let c = choice(for: entry, family: known.family.rawValue)
        guard c.native else {
            LogStore.shared.log("[godot-lane] \(entry.title): the game's own program (emulated) because \(c.why)")
            return
        }
        let l = cached(program) ?? look(program)
        guard case .eligible(let b, let pack) = verdict(family: known.family.rawValue, variant: known.variant, build: l.build, pack: l.pack,
                                                        libraries: l.libraries) else {
            if case .no(let why) = verdict(family: known.family.rawValue, variant: known.variant, build: l.build, pack: l.pack, libraries: l.libraries) {
                LogStore.shared.log("[godot-lane] \(entry.title): the game's own program (emulated): \(why)")
            }
            return
        }
        guard installed(b) else {
            LogStore.shared.log("[godot-lane] \(entry.title): \(b.words) for ARM64 is not downloaded yet (the game page or Prepare gets it); emulated this time")
            return
        }
        let folder = entry.launchWindowsPath.split(separator: "\\", omittingEmptySubsequences: false).dropLast().joined(separator: "\\")
        let args = env("MADEIRA_ARGS") ?? ""
        setenv("MADEIRA_EXE", windowsPath(b), 1)
        setenv("MADEIRA_ARGS", "--main-pack \"\(folder)\\\(pack)\"" + (args.isEmpty ? "" : " " + args), 1)
        setenv("MADEIRA_WORKDIR", entry.launchDirectory, 1)
        lock.lock(); current = (entry.windowsPath, entry.title); lock.unlock()
        LogStore.shared.log("[godot-lane] \(entry.title): \(b.words) ARM64 (native) with its data \(pack), because \(c.why)")
    }

    /// An environment variable the launch has set (read through here so the settings catalog keeps the bridge's notes for them).
    static func env(_ name: String) -> String? { getenv(name).map { String(cString: $0) } }

    /// The session has ended (LibraryModel, with the C runtime lane's): a start on the lane by rule that crashed, or ended by itself
    /// before its first frame, falls back.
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
        LogStore.shared.log("[godot-lane] \(s.title): \(reason); its next start uses the game's own program (emulated) again")
    }
}

// MARK: - The download

@MainActor final class SilverspotGodotDownload {
    static let shared = SilverspotGodotDownload()
    private(set) var running: String?   // the release's tag
    private(set) var notes: [String: String] = [:]   // by tag: the last outcome
    var onChange: (() -> Void)?
    private var task: Task<Void, Never>?

    /// Gets the release's ARM64 template; `done` on the main thread.
    func start(_ b: SilverspotGodotLane.Build, done: ((Result<URL, Error>) -> Void)? = nil) {
        guard running == nil else { done?(.failure(SilverspotGodotLane.Failure.files("another download is running"))); return }
        running = b.tag
        notes[b.tag] = "Downloading \(b.words) for ARM64 (about 25 MB)…"
        onChange?()
        LogStore.shared.log("[godot-lane] downloading \(b.words) for ARM64 from \(SilverspotGodotLane.templateURL(b).host ?? "?")")
        task = Task.detached(priority: .utility) {
            let result: Result<URL, Error>
            do { result = .success(try await SilverspotGodotLane.fetch(b)) } catch { result = .failure(error) }
            await MainActor.run {
                let s = SilverspotGodotDownload.shared
                s.running = nil
                s.task = nil
                switch result {
                case .success:
                    s.notes[b.tag] = "\(b.words) for ARM64 is ready."
                    LogStore.shared.log("[godot-lane] \(b.words) for ARM64 ready at \(SilverspotGodotLane.windowsPath(b))")
                case .failure(let e):
                    s.notes[b.tag] = "The download stopped: \(e.localizedDescription)"
                    LogStore.shared.log("[godot-lane] \(b.words) for ARM64: \(e.localizedDescription)")
                }
                s.onChange?()
                done?(result)
            }
        }
    }

    func cancel() { task?.cancel() }
}

// MARK: - The download's network part (off the main actor)

extension SilverspotGodotLane {
    /// Keeps the Range header across GitHub's redirect to its download host.
    final class KeepRange: NSObject, URLSessionTaskDelegate {
        let range: String
        init(_ range: String) { self.range = range }
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
            var r = request
            r.setValue(range, forHTTPHeaderField: "Range")
            completionHandler(r)
        }
    }

    static func request(_ url: URL, _ range: String) -> URLRequest {
        var r = URLRequest(url: url, timeoutInterval: 60)
        r.setValue(range, forHTTPHeaderField: "Range")
        return r
    }

    /// Bytes of a range, with the archive's total size from Content-Range.
    static func range(_ url: URL, _ range: String) async throws -> (Data, UInt64) {
        let (data, response) = try await URLSession.shared.data(for: request(url, range), delegate: KeepRange(range))
        guard let http = response as? HTTPURLResponse, http.statusCode == 206 else {
            throw Failure.network("HTTP \((response as? HTTPURLResponse)?.statusCode ?? 0) for a range")
        }
        let total = (http.value(forHTTPHeaderField: "Content-Range") ?? "").split(separator: "/").last.flatMap { UInt64($0) } ?? 0
        return (data, total)
    }

    static func fetch(_ b: Build) async throws -> URL {
        guard let target = hostURL(b) else { throw Failure.files("no C: drive") }
        let url = templateURL(b)
        let (tail, total) = try await range(url, "bytes=-65557")
        guard total > UInt64(tail.count), let end = zipEnd(tail) else {
            throw Failure.archive("no end record")
        }
        var cdOffset = end.cdOffset, cdSize = end.cdSize
        if let z = end.zip64End {
            let (d, _) = try await range(url, "bytes=\(z)-\(z + 55)")
            guard let r = zip64End(d) else { throw Failure.archive("no zip64 end record") }
            cdOffset = r.cdOffset; cdSize = r.cdSize
        }
        guard cdSize > 0, cdSize < 16 << 20 else { throw Failure.archive("a central directory of \(cdSize) bytes") }
        let (cd, _) = try await range(url, "bytes=\(cdOffset)-\(cdOffset + cdSize - 1)")
        guard let e = centralEntry(cd, named: member) else { throw Failure.archive("no \(member) in \(b.tag)") }
        let (header, _) = try await range(url, "bytes=\(e.localOffset)-\(e.localOffset + 29)")
        guard let start = dataOffset(header, entryOffset: e.localOffset), e.compressed > 0 else { throw Failure.archive("a bad local header") }
        try Task.checkCancellation()
        let span = "bytes=\(start)-\(start + e.compressed - 1)"
        let (file, response) = try await URLSession.shared.download(for: request(url, span), delegate: KeepRange(span))
        defer { try? FileManager.default.removeItem(at: file) }
        guard (response as? HTTPURLResponse)?.statusCode == 206 else { throw Failure.network("the template's bytes were not served") }
        try Task.checkCancellation()
        let fm = FileManager.default
        let folder = target.deletingLastPathComponent()
        try fm.createDirectory(at: folder, withIntermediateDirectories: true)
        let staging = folder.appendingPathComponent(target.lastPathComponent + ".part")
        try unpack(file, to: staging, method: e.method, size: e.size, crc: e.crc)
        let head = try FileHandle(forReadingFrom: staging)
        let arch = (try? head.read(upToCount: 4096)).flatMap { Self.machine($0) }
        try? head.close()
        guard arch == 0xAA64 else {
            try? fm.removeItem(at: staging)
            throw Failure.archive("the template is not an ARM64 program")
        }
        try? fm.removeItem(at: target)
        try fm.moveItem(at: staging, to: target)
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        var excluded = folder
        try? excluded.setResourceValues(values)
        return target
    }
}

// MARK: - The game page

extension BCDGamePageLive {
    /// Faster starts › Engine lane: whether a Godot game runs on Godot's own ARM64 build, why not, and its download.
    func silverspotGodotRow(_ game: BCDGame) -> BCDGameSetting? {
        guard let entry = entry(for: game), entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath),
              let known = SilverspotEngineStore.known(game.id), known.family == .godot else { return nil }
        typealias L = SilverspotGodotLane
        SilverspotGodotLane.wanted[game.id] = nil
        let id = L.rowID, title = "Engine lane"
        guard let l = L.lookLater(program, done: { [weak self] in self?.onChange?() }) else {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Looking…", note: nil)
        }
        let v = L.verdict(family: known.family.rawValue, variant: known.variant, build: l.build, pack: l.pack, libraries: l.libraries)
        guard case .eligible(let b, _) = v else {
            if case .no(let why) = v {
                return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated",
                                      note: "The game's own Godot runs through FEX: \(why).")
            }
            return nil
        }
        let c = L.choice(for: entry, family: known.family.rawValue)
        if let fell = L.fellBack(entry.windowsPath), !c.native, c.why.hasPrefix("fell back") {
            return BCDGameSetting(id: id, title: "Try \(b.words) for ARM64 again", kind: .action,
                                  note: "Experimental. The game's last start on Godot's ARM64 build went wrong (\(fell)), so it runs its own program, "
                                      + "emulated. Its next start tries the ARM64 build again.")
        }
        guard c.native else {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated",
                                  note: "\(b.words) has an official ARM64 build that could run this game natively. engine-lane = native in the game's "
                                      + "settings (or experimental-speed = 1 in bcd.cfg) tries it. Not tried on a device yet.")
        }
        guard L.direct(entry) else {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated",
                                  note: "The game starts through Steam's client, which runs its own program. Game details › Steam › Program › The game "
                                      + "starts it directly, and then on \(b.words) for ARM64.")
        }
        let downloads = SilverspotGodotDownload.shared
        downloads.onChange = { [weak self] in self?.onChange?() }
        if downloads.running == b.tag {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Downloading…", note: downloads.notes[b.tag])
        }
        guard L.installed(b) else {
            SilverspotGodotLane.wanted[game.id] = b
            return BCDGameSetting(id: id, title: "Download \(b.words) for ARM64", kind: .action,
                                  note: (downloads.notes[b.tag].map { $0 + " " } ?? "")
                                      + "About 25 MB from Godot's releases on GitHub. Until it is here the game runs emulated; Prepare downloads it too.")
        }
        return BCDGameSetting(id: id, title: title, kind: .info, value: "Native (\(b.words) ARM64)",
                              note: "The game's data runs on Godot's own ARM64 build, natively, because \(c.why). Experimental: a start that crashes "
                                  + "goes back to the game's own program by itself.")
    }

    /// True when `setting` was the lane's row: Try again, or the download.
    func silverspotGodotSet(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotGodotLane.rowID else { return false }
        if let entry = entry(for: game), SilverspotGodotLane.fellBack(entry.windowsPath) != nil {
            SilverspotGodotLane.setFellBack(nil, entry.windowsPath)
        } else if let b = SilverspotGodotLane.wanted[game.id] {
            SilverspotGodotDownload.shared.start(b)
        }
        onChange?()
        return true
    }
}
