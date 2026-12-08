// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): the .NET lane (roadmap N4): a .NET 5+ game on Microsoft's ARM64 .NET runtime, natively.

import CryptoKit
import Foundation

// A framework-dependent .NET 5+ game is IL (its <Game>.dll) plus a runtimeconfig.json naming the runtime it needs; its <Game>.exe is
// only a small x64 launcher that loads Microsoft's x64 runtime, so today the whole runtime and its JIT run emulated. This lane starts
// Microsoft's ARM64 .NET host (dotnet.exe) on the game's assembly instead: the runtime, its JIT and the game's code run natively in
// Wine's aarch64-windows core (WineProcessBridge.m sends any ARM64 program there).
//
//   engine-lane = native | emulated | auto      the same switch as the Godot lane (SilverspotGodotLane.swift)
//
// Only when it matches (verdict): a runtimeconfig.json that names Microsoft.NETCore.App 5.0 or later and nothing else (no WinForms/WPF,
// no ASP.NET), not self-contained, a main assembly that is AnyCPU (or ARM64) IL, and no x64-only, 32-bit or native x64 code in the
// folder, including NuGet's runtimes/win-x64/native libraries without a win-arm64 twin. The runtime is the latest patch of the game's
// major.minor (the default roll-forward picks it), from Microsoft's release metadata, its SHA-512 checked, kept in
// C:\silverspot\engines\dotnet\<major.minor>\. CoreCLR's write-xor-execute double mapping is turned off for these starts
// (DOTNET_EnableWriteXorExecute=0; docs/silverspot/jit-memory.md). Nothing in the game's folder changes. A start that crashes, or ends
// by itself before its first frame, falls back to the game's own launcher until the game page's Try again. Log tag: [dotnet-lane].
enum SilverspotDotnetLane {
    static let fellBackKey = "silverspot.dotnetLane.fellBack"
    static let rowID = "silverspot.dotnetLane"
    /// Engine families whose games passed a device test on this lane. Empty until then.
    static let passedFamilies: Set<String> = []
    /// The families whose games may be framework-dependent .NET 5+ (E1's classifier).
    static let families: Set<String> = ["dotnet", "fna", "monogame"]
    static let firstMajor = 5
    static let allowedHosts: Set<String> = ["builds.dotnet.microsoft.com", "dotnetcli.azureedge.net", "dotnetcli.blob.core.windows.net",
                                            "download.visualstudio.microsoft.com"]

    // MARK: PE files

    struct PEInfo: Equatable {
        var machine: Int
        var clrFlags: UInt32?   // nil: no CLR header (native code)
    }

    enum Kind: Equatable {
        case anyCPU, arm64IL, x64IL, x86IL, mixed, native(Int), notPE
    }

    static func u16(_ b: [UInt8], _ o: Int) -> Int { o >= 0 && o + 2 <= b.count ? Int(b[o]) | Int(b[o + 1]) << 8 : 0 }
    static func u32(_ b: [UInt8], _ o: Int) -> Int { o >= 0 && o + 4 <= b.count ? u16(b, o) | u16(b, o + 2) << 16 : 0 }

    /// The machine and CLR flags of a PE file. `head` is its first bytes (headers and section table); `read(offset, count)` reads more.
    static func peInfo(head: [UInt8], read: (Int, Int) -> [UInt8]) -> PEInfo? {
        guard head.count >= 64, head[0] == 0x4D, head[1] == 0x5A else { return nil }
        let pe = u32(head, 60)
        guard pe > 0, pe + 24 <= head.count, head[pe] == 0x50, head[pe + 1] == 0x45, head[pe + 2] == 0, head[pe + 3] == 0 else { return nil }
        let machine = u16(head, pe + 4), sections = u16(head, pe + 6), optSize = u16(head, pe + 20)
        let opt = pe + 24
        let magic = u16(head, opt)
        guard magic == 0x10B || magic == 0x20B else { return PEInfo(machine: machine, clrFlags: nil) }
        let count = u32(head, opt + (magic == 0x10B ? 92 : 108))
        let dirs = opt + (magic == 0x10B ? 96 : 112)
        guard count > 14 else { return PEInfo(machine: machine, clrFlags: nil) }
        let rva = u32(head, dirs + 14 * 8)
        guard rva != 0 else { return PEInfo(machine: machine, clrFlags: nil) }
        let table = opt + optSize
        for i in 0..<min(sections, 96) {
            let s = table + i * 40
            guard s + 40 <= head.count else { break }
            let vsize = u32(head, s + 8), va = u32(head, s + 12), raw = u32(head, s + 16), ptr = u32(head, s + 20)
            if rva >= va && rva < va + max(vsize, raw) {
                let cor = read(rva - va + ptr, 20)
                guard cor.count == 20 else { return nil }
                return PEInfo(machine: machine, clrFlags: UInt32(u32(cor, 16)))
            }
        }
        return nil
    }

    static func peInfo(_ url: URL) -> PEInfo? {
        guard let h = try? FileHandle(forReadingFrom: url) else { return nil }
        defer { try? h.close() }
        guard let head = try? h.read(upToCount: 4096) else { return nil }
        return peInfo(head: [UInt8](head)) { offset, count in
            guard (try? h.seek(toOffset: UInt64(offset))) != nil, let d = try? h.read(upToCount: count) else { return [] }
            return [UInt8](d)
        }
    }

    static func kind(_ info: PEInfo?) -> Kind {
        guard let info else { return .notPE }
        guard let flags = info.clrFlags else { return .native(info.machine) }
        guard flags & 0x1 != 0 else { return .mixed }                       // COMIMAGE_FLAGS_ILONLY
        switch info.machine {
        case 0xAA64: return .arm64IL
        case 0x8664: return .x64IL
        case 0x14C: return flags & 0x2 != 0 ? .x86IL : .anyCPU            // COMIMAGE_FLAGS_32BITREQUIRED
        default: return .mixed
        }
    }

    // MARK: runtimeconfig.json

    struct RuntimeConfig: Equatable {
        var frameworks: [String: String]   // name: version
        var selfContained: Bool
    }

    static func runtimeConfig(_ data: Data) -> RuntimeConfig? {
        guard let root = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let options = root["runtimeOptions"] as? [String: Any] else { return nil }
        var list: [[String: Any]] = []
        if let one = options["framework"] as? [String: Any] { list.append(one) }
        list += (options["frameworks"] as? [[String: Any]]) ?? []
        let included = (options["includedFrameworks"] as? [[String: Any]]) ?? []
        var frameworks: [String: String] = [:]
        for f in list + included {
            if let name = f["name"] as? String { frameworks[name] = (f["version"] as? String) ?? "" }
        }
        return RuntimeConfig(frameworks: frameworks, selfContained: !included.isEmpty)
    }

    /// "8.0.0" -> "8.0".
    static func channel(_ version: String) -> String { version.split(separator: ".").prefix(2).joined(separator: ".") }

    static func major(_ version: String) -> Int { Int(version.split(separator: ".").first ?? "") ?? 0 }

    // MARK: the verdict and the choice

    enum Verdict: Equatable {
        case eligible(channel: String, app: String)   // the main assembly's file name in the program's folder
        case no(String)
    }

    /// Whether the game can run on the lane at all. `files`: the folder's .dll files (lowercased) and their kinds; `x64Only`: NuGet
    /// native libraries with a win-x64 build and no win-arm64 one. Pure.
    static func verdict(family: String?, config: RuntimeConfig?, app: String?, files: [String: Kind], x64Only: [String]) -> Verdict {
        guard let family, families.contains(family) else { return .no("it is not a .NET game") }
        guard let config else {
            return .no("it has no runtimeconfig.json: a .NET Framework game, which waits for an ARM64 build of Wine Mono")
        }
        if config.selfContained { return .no("it brings its own x64 .NET runtime (a self-contained game)") }
        let others = config.frameworks.keys.filter { $0 != "Microsoft.NETCore.App" }.sorted()
        guard others.isEmpty else { return .no("it also needs " + others.joined(separator: " and ") + ", which this lane does not get") }
        guard let version = config.frameworks["Microsoft.NETCore.App"] else { return .no("its runtimeconfig.json names no runtime") }
        guard major(version) >= firstMajor else {
            return .no(".NET Core \(version) has no Windows ARM64 runtime (Microsoft ships them from .NET 5)")
        }
        guard let app, let main = files[app.lowercased()] else { return .no("its main assembly was not found") }
        guard main == .anyCPU || main == .arm64IL else { return .no("its main assembly (\(app)) is not built for any CPU") }
        var blocking = files.filter { name, kind in
            guard name != app.lowercased() else { return false }
            switch kind {
            case .anyCPU, .arm64IL, .notPE: return false
            case .native(let m): return m != 0xAA64
            case .x64IL, .x86IL, .mixed: return true
            }
        }.map(\.key)
        blocking += x64Only
        blocking.sort()
        guard blocking.isEmpty else {
            return .no("its folder has x64 or 32-bit code the ARM64 runtime cannot load (" + blocking.prefix(3).joined(separator: ", ")
                       + (blocking.count > 3 ? ", …" : "") + ")")
        }
        return .eligible(channel: channel(version), app: app)
    }

    struct Choice: Equatable {
        var native: Bool
        var why: String
    }

    /// Native or emulated for one start (engine-lane, as for Godot). Pure.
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

    // MARK: Microsoft's release metadata

    static func metadataURL(_ channel: String) -> URL {
        URL(string: "https://builds.dotnet.microsoft.com/dotnet/release-metadata/\(channel)/releases.json")!
    }

    struct RuntimeFile: Equatable {
        var version: String
        var url: URL
        var sha512: String   // lowercase hex
    }

    /// The latest runtime of a channel for Windows on ARM64: its zip and SHA-512, from releases.json. Pure.
    static func runtimeFile(_ json: Data) -> RuntimeFile? {
        guard let root = (try? JSONSerialization.jsonObject(with: json)) as? [String: Any],
              let latest = root["latest-runtime"] as? String,
              let releases = root["releases"] as? [[String: Any]] else { return nil }
        for release in releases {
            guard let runtime = release["runtime"] as? [String: Any], runtime["version"] as? String == latest,
                  let files = runtime["files"] as? [[String: Any]] else { continue }
            for f in files {
                guard f["rid"] as? String == "win-arm64", let name = f["name"] as? String,
                      name.hasPrefix("dotnet-runtime"), name.hasSuffix(".zip"),
                      let s = f["url"] as? String, let url = URL(string: s), url.scheme == "https", let host = url.host,
                      allowedHosts.contains(host.lowercased()),
                      let hash = (f["hash"] as? String)?.lowercased(), hash.count == 128 else { continue }
                return RuntimeFile(version: latest, url: url, sha512: hash)
            }
        }
        return nil
    }

    /// SHA-512 of a file, lowercase hex.
    static func sha512(_ url: URL) throws -> String {
        let h = try FileHandle(forReadingFrom: url)
        defer { try? h.close() }
        var hasher = SHA512()
        while let d = try h.read(upToCount: 1 << 20), !d.isEmpty { hasher.update(data: d) }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    enum Failure: LocalizedError, Equatable {
        case network(String), check(String), files(String)
        var errorDescription: String? {
            switch self {
            case .network(let s): return "download: " + s
            case .check(let s): return s
            case .files(let s): return s
            }
        }
    }
}

// MARK: - The game's folder, looked at once per program

extension SilverspotDotnetLane {
    struct Look: Equatable {
        var program: String
        var stamp: Double
        var config: RuntimeConfig?
        var app: String?
        var files: [String: Kind]
        var x64Only: [String]
    }

    private static let lock = NSLock()
    private static var looks: [String: Look] = [:]
    private static var looking: Set<String> = []
    private static let queue = DispatchQueue(label: "silverspot.dotnet-lane", qos: .utility)

    private static func stamp(_ url: URL) -> Double {
        ((try? FileManager.default.attributesOfItem(atPath: url.path))?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0
    }

    /// Reads the program's folder: the runtimeconfig.json, every .dll's PE header, NuGet's per-platform native libraries.
    static func look(_ program: URL) -> Look {
        let fm = FileManager.default
        let folder = program.deletingLastPathComponent()
        let names = (try? fm.contentsOfDirectory(atPath: folder.path)) ?? []
        let stem = program.deletingPathExtension().lastPathComponent.lowercased()
        let configs = names.filter { $0.lowercased().hasSuffix(".runtimeconfig.json") }
            .sorted { ($0.lowercased() == stem + ".runtimeconfig.json" ? 0 : 1, $0) < ($1.lowercased() == stem + ".runtimeconfig.json" ? 0 : 1, $1) }
        var config: RuntimeConfig?, app: String?
        if let c = configs.first {
            config = (try? Data(contentsOf: folder.appendingPathComponent(c))).flatMap { runtimeConfig($0) }
            app = String(c.dropLast(".runtimeconfig.json".count)) + ".dll"
        }
        var files: [String: Kind] = [:]
        for n in names where n.lowercased().hasSuffix(".dll") {
            files[n.lowercased()] = kind(peInfo(folder.appendingPathComponent(n)))
        }
        if let a = app, let real = names.first(where: { $0.lowercased() == a.lowercased() }) { app = real }
        let x64 = folder.appendingPathComponent("runtimes/win-x64/native", isDirectory: true)
        let arm = folder.appendingPathComponent("runtimes/win-arm64/native", isDirectory: true)
        let armNames = Set(((try? fm.contentsOfDirectory(atPath: arm.path)) ?? []).map { $0.lowercased() })
        let x64Only = ((try? fm.contentsOfDirectory(atPath: x64.path)) ?? [])
            .filter { $0.lowercased().hasSuffix(".dll") && !armNames.contains($0.lowercased()) }
            .map { "runtimes/win-x64/native/" + $0 }
        let l = Look(program: program.path, stamp: stamp(program), config: config, app: app, files: files, x64Only: x64Only)
        lock.lock(); looks[program.path] = l; lock.unlock()
        return l
    }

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

    static func verdict(_ l: Look, family: String?) -> Verdict {
        verdict(family: family, config: l.config, app: l.app, files: l.files, x64Only: l.x64Only)
    }

    // MARK: the runtime on the drive

    static func folderPath(_ channel: String) -> String { "C:\\silverspot\\engines\\dotnet\\\(channel)" }
    static func hostPath(_ channel: String) -> String { folderPath(channel) + "\\dotnet.exe" }
    static func folderURL(_ channel: String) -> URL? { LibraryEntry.hostURL(ofWindowsPath: folderPath(channel)) }
    static let versionFile = "silverspot-runtime.txt"

    /// The runtime's version when an ARM64 runtime of this channel is on the drive.
    static func installed(_ channel: String) -> String? {
        guard let folder = folderURL(channel),
              peInfo(folder.appendingPathComponent("dotnet.exe"))?.machine == 0xAA64,
              let v = try? String(contentsOf: folder.appendingPathComponent(versionFile), encoding: .utf8)
                .trimmingCharacters(in: .whitespacesAndNewlines), !v.isEmpty,
              FileManager.default.fileExists(atPath: folder.appendingPathComponent("shared/Microsoft.NETCore.App/" + v).path) else { return nil }
        return v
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
        return choose(setting: GameProfile(windowsPath: path).get(SilverspotGodotLane.key) ?? MadeiraConfig.get(SilverspotGodotLane.key),
                      experimentalSpeed: MadeiraConfig.get("experimental-speed") == "1", family: family, fellBack: fellBack(path))
    }

    private static var current: (path: String, title: String)?

    /// Games whose Prepare should download a runtime first (the game page fills it), by game id: the channel.
    @MainActor static var wanted: [String: String] = [:]
}

// MARK: - At a start

extension SilverspotDotnetLane {
    /// The launch worker, before Wine starts (SilverspotFastLoad.apply, after the Godot lane): on the lane, the program becomes
    /// Microsoft's ARM64 dotnet.exe with the game's assembly, in the game's own folder.
    static func applyAtStart() {
        lock.lock(); current = nil; lock.unlock()
        guard let entry = LibraryModel.shared.activeEntry, SilverspotGodotLane.direct(entry),
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath),
              let known = SilverspotEngineStore.known(program: program), families.contains(known.family.rawValue) else { return }
        let exe = SilverspotGodotLane.env("MADEIRA_EXE") ?? ""
        guard SilverspotGodotLane.env("MADEIRA_DOCK_SESSION") == nil, exe.caseInsensitiveCompare(entry.launchWindowsPath) == .orderedSame
                || exe.lowercased().hasSuffix("\\" + program.lastPathComponent.lowercased()) else { return }
        let c = choice(for: entry, family: known.family.rawValue)
        guard c.native else {
            LogStore.shared.log("[dotnet-lane] \(entry.title): the game's own launcher (emulated .NET) because \(c.why)")
            return
        }
        let l = cached(program) ?? look(program)
        let v = verdict(l, family: known.family.rawValue)
        guard case .eligible(let channel, let app) = v else {
            if case .no(let why) = v { LogStore.shared.log("[dotnet-lane] \(entry.title): the game's own launcher (emulated .NET): \(why)") }
            return
        }
        guard let version = installed(channel) else {
            LogStore.shared.log("[dotnet-lane] \(entry.title): .NET \(channel) for ARM64 is not downloaded yet (the game page or Prepare gets it); emulated this time")
            return
        }
        let folder = entry.launchWindowsPath.split(separator: "\\", omittingEmptySubsequences: false).dropLast().joined(separator: "\\")
        let args = SilverspotGodotLane.env("MADEIRA_ARGS") ?? ""
        setenv("MADEIRA_EXE", hostPath(channel), 1)
        setenv("MADEIRA_ARGS", "\"\(folder)\\\(app)\"" + (args.isEmpty ? "" : " " + args), 1)
        setenv("MADEIRA_WORKDIR", entry.launchDirectory, 1)
        setenv("DOTNET_EnableWriteXorExecute", "0", 1)   // CoreCLR's double-mapped code heap (docs/silverspot/jit-memory.md)
        lock.lock(); current = (entry.windowsPath, entry.title); lock.unlock()
        LogStore.shared.log("[dotnet-lane] \(entry.title): .NET \(version) ARM64 (native) runs \(app), because \(c.why)")
    }

    /// The session has ended (LibraryModel, with the other lanes): a start on the lane that crashed, or ended by itself before its
    /// first frame, falls back.
    static func sessionEnded(crashStatus: UInt32?, presents: Int, quitRequested: Bool) {
        lock.lock(); let s = current; current = nil; lock.unlock()
        guard let s else { return }
        unsetenv("DOTNET_EnableWriteXorExecute")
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
        LogStore.shared.log("[dotnet-lane] \(s.title): \(reason); its next start uses the game's own launcher (emulated) again")
    }
}

// MARK: - The download

extension SilverspotDotnetLane {
    /// Gets the latest ARM64 runtime of a channel into C:\silverspot\engines\dotnet\<channel>\ (off the main actor).
    static func fetch(_ channel: String) async throws -> String {
        guard let target = folderURL(channel) else { throw Failure.files("no C: drive") }
        let (json, response) = try await URLSession.shared.data(from: metadataURL(channel))
        guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw Failure.network("Microsoft's release list for .NET \(channel)") }
        guard let file = runtimeFile(json) else { throw Failure.check("no Windows ARM64 runtime in .NET \(channel)'s release list") }
        try Task.checkCancellation()
        let (zip, zipResponse) = try await URLSession.shared.download(from: file.url)
        defer { try? FileManager.default.removeItem(at: zip) }
        guard (zipResponse as? HTTPURLResponse)?.statusCode == 200,
              let host = zipResponse.url?.host?.lowercased(), allowedHosts.contains(host) || host.hasSuffix(".microsoft.com") else {
            throw Failure.network("the runtime was not served by Microsoft")
        }
        guard try sha512(zip) == file.sha512 else { throw Failure.check("the runtime's SHA-512 does not match Microsoft's") }
        try Task.checkCancellation()
        let fm = FileManager.default
        let staging = target.deletingLastPathComponent().appendingPathComponent(".\(channel).unpacked", isDirectory: true)
        try? fm.removeItem(at: staging)
        try fm.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
        try ItchArchive.unpack(zip, to: staging)
        guard peInfo(staging.appendingPathComponent("dotnet.exe"))?.machine == 0xAA64,
              fm.fileExists(atPath: staging.appendingPathComponent("shared/Microsoft.NETCore.App/" + file.version).path) else {
            try? fm.removeItem(at: staging)
            throw Failure.check("the archive is not an ARM64 .NET \(file.version) runtime")
        }
        try Data((file.version + "\n").utf8).write(to: staging.appendingPathComponent(versionFile))
        try? fm.removeItem(at: target)
        try fm.moveItem(at: staging, to: target)
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        var excluded = target
        try? excluded.setResourceValues(values)
        return file.version
    }
}

@MainActor final class SilverspotDotnetDownload {
    static let shared = SilverspotDotnetDownload()
    private(set) var running: String?   // the channel
    private(set) var notes: [String: String] = [:]
    var onChange: (() -> Void)?
    private var task: Task<Void, Never>?

    func start(_ channel: String, done: ((Result<String, Error>) -> Void)? = nil) {
        guard running == nil else { done?(.failure(SilverspotDotnetLane.Failure.files("another download is running"))); return }
        running = channel
        notes[channel] = "Downloading .NET \(channel) for ARM64 from Microsoft (about 30 MB)…"
        onChange?()
        LogStore.shared.log("[dotnet-lane] downloading .NET \(channel) for ARM64 from Microsoft")
        task = Task.detached(priority: .utility) {
            let result: Result<String, Error>
            do { result = .success(try await SilverspotDotnetLane.fetch(channel)) } catch { result = .failure(error) }
            await MainActor.run {
                let s = SilverspotDotnetDownload.shared
                s.running = nil
                s.task = nil
                switch result {
                case .success(let v):
                    s.notes[channel] = ".NET \(v) for ARM64 is ready."
                    LogStore.shared.log("[dotnet-lane] .NET \(v) for ARM64 ready at \(SilverspotDotnetLane.folderPath(channel))")
                case .failure(let e):
                    s.notes[channel] = "The download stopped: \(e.localizedDescription)"
                    LogStore.shared.log("[dotnet-lane] .NET \(channel) for ARM64: \(e.localizedDescription)")
                }
                s.onChange?()
                done?(result)
            }
        }
    }

    func cancel() { task?.cancel() }
}

// MARK: - The game page

extension BCDGamePageLive {
    /// Faster starts › .NET runtime: whether a .NET game runs on Microsoft's ARM64 runtime, why not, and its download.
    func silverspotDotnetRow(_ game: BCDGame) -> BCDGameSetting? {
        guard let entry = entry(for: game), entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath),
              let known = SilverspotEngineStore.known(game.id), SilverspotDotnetLane.families.contains(known.family.rawValue) else { return nil }
        typealias L = SilverspotDotnetLane
        L.wanted[game.id] = nil
        let id = L.rowID, title = ".NET runtime"
        guard let l = L.lookLater(program, done: { [weak self] in self?.onChange?() }) else {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Looking…", note: nil)
        }
        let v = L.verdict(l, family: known.family.rawValue)
        guard case .eligible(let channel, _) = v else {
            if case .no(let why) = v {
                return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated", note: "The game's .NET runs through FEX: \(why).")
            }
            return nil
        }
        let c = L.choice(for: entry, family: known.family.rawValue)
        if let fell = L.fellBack(entry.windowsPath), !c.native, c.why.hasPrefix("fell back") {
            return BCDGameSetting(id: id, title: "Try .NET \(channel) for ARM64 again", kind: .action,
                                  note: "Experimental. The game's last start on Microsoft's ARM64 .NET runtime went wrong (\(fell)), so it uses its own "
                                      + "launcher, emulated. Its next start tries the ARM64 runtime again.")
        }
        guard c.native else {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated",
                                  note: "The game could run on Microsoft's ARM64 .NET \(channel) runtime, natively. engine-lane = native in the game's "
                                      + "settings (or experimental-speed = 1 in bcd.cfg) tries it. Not tried on a device yet.")
        }
        guard SilverspotGodotLane.direct(entry) else {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Emulated",
                                  note: "The game starts through Steam's client, which runs its own launcher. Game details › Steam › Program › The game "
                                      + "starts it directly, and then on .NET \(channel) for ARM64.")
        }
        let downloads = SilverspotDotnetDownload.shared
        downloads.onChange = { [weak self] in self?.onChange?() }
        if downloads.running == channel {
            return BCDGameSetting(id: id, title: title, kind: .info, value: "Downloading…", note: downloads.notes[channel])
        }
        guard let version = L.installed(channel) else {
            L.wanted[game.id] = channel
            return BCDGameSetting(id: id, title: "Download .NET \(channel) for ARM64", kind: .action,
                                  note: (downloads.notes[channel].map { $0 + " " } ?? "")
                                      + "Microsoft's runtime (MIT license), about 30 MB, its SHA-512 checked. Until it is here the game runs emulated; "
                                      + "Prepare downloads it too.")
        }
        return BCDGameSetting(id: id, title: title, kind: .info, value: "Native (.NET \(version) ARM64)",
                              note: "The game runs on Microsoft's ARM64 .NET runtime, natively, because \(c.why). Experimental: a start that crashes "
                                  + "goes back to its own launcher by itself.")
    }

    /// True when `setting` was the lane's row: Try again, or the download.
    func silverspotDotnetSet(_ setting: String, for game: BCDGame) -> Bool {
        guard setting == SilverspotDotnetLane.rowID else { return false }
        if let entry = entry(for: game), SilverspotDotnetLane.fellBack(entry.windowsPath) != nil {
            SilverspotDotnetLane.setFellBack(nil, entry.windowsPath)
        } else if let channel = SilverspotDotnetLane.wanted[game.id] {
            SilverspotDotnetDownload.shared.start(channel)
        }
        onChange?()
        return true
    }
}
