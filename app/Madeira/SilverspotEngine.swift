// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-06): the engine classifier (roadmap E1). On by default: it only reads files.

import Foundation

// Which engine a game's folder holds, and its version, from signatures (file and folder names, a few headers and version strings),
// never from a list of titles. The engine lanes (N1, N2, N4, N7) and the Prepare plan read the answer; the game page shows it.
//
//   LÖVE                 love.dll (with lua51.dll); version from love.dll's or the fused game program's version resource
//   Godot 3/4            a .pck beside the program, or one embedded in it ("GDPC" at its end); version from the pack's header;
//                        "C#" when GodotSharp.dll is there
//   Unity Mono / IL2CPP  UnityPlayer.dll or a <name>_Data folder; IL2CPP with GameAssembly.dll or il2cpp_data; version from the
//                        data files' header (2021.3.16f1), else UnityPlayer.dll's version resource
//   FNA / MonoGame / XNA FNA.dll, MonoGame.Framework.dll, Microsoft.Xna.Framework*.dll; version from their version resource
//   .NET Core / 5+       hostfxr.dll, coreclr.dll or *.runtimeconfig.json; version from the runtimeconfig (also the runtime of an
//                        FNA or MonoGame game: `variant`)
//   Unreal               Engine/Binaries, or Content/Paks/*.pak; 4.x or 5.x from the -Shipping program's version resource
//   GameMaker            data.win; its bytecode version from the GEN8 chunk
//   RPG Maker MV / MZ    www/js/rpg_core.js (MV) or js/rmmz_core.js (MZ); version from the file's first lines
//   Ren'Py               renpy/ and lib/; version from renpy/vc_version.py or renpy/__init__.py
//   Source / Source 2    bin/engine.dll with gameinfo.txt; engine2.dll with gameinfo.gi
//
// Also records the open-source libraries beside the programs (SDL2, OpenAL Soft, FAudio, FNA3D, LuaJIT/Lua 5.1, zlib, Ogg/Vorbis,
// PhysicsFS...) with their versions, for the middleware lanes (N2). Bounded: a walk of at most 4 folders deep, 20,000 entries and
// 1.5 s, and at most 64 KB read from any one file (a version resource up to 4 MB). Never follows a symbolic link, never writes.
// Pure Foundation, no app types: tests/host/check-silverspot-engine.py compiles this file and runs it on synthetic folders.
enum SilverspotEngine {
    enum Family: String, Codable, CaseIterable {
        case love, godot, unityMono = "unity-mono", unityIL2CPP = "unity-il2cpp", fna, monogame, xna, dotnet, unreal, gamemaker
        case rpgmakerMV = "rpgmaker-mv", rpgmakerMZ = "rpgmaker-mz", renpy, source, source2, unknown

        var words: String {
            switch self {
            case .love: return "LÖVE"
            case .godot: return "Godot"
            case .unityMono: return "Unity (Mono)"
            case .unityIL2CPP: return "Unity (IL2CPP)"
            case .fna: return "FNA"
            case .monogame: return "MonoGame"
            case .xna: return "XNA"
            case .dotnet: return ".NET"
            case .unreal: return "Unreal Engine"
            case .gamemaker: return "GameMaker"
            case .rpgmakerMV: return "RPG Maker MV"
            case .rpgmakerMZ: return "RPG Maker MZ"
            case .renpy: return "Ren'Py"
            case .source: return "Source"
            case .source2: return "Source 2"
            case .unknown: return "Not recognised"
            }
        }
        /// Open source, with official or reproducible ARM64 builds (the lanes' candidates).
        var openSource: Bool { [.love, .godot, .fna, .monogame, .dotnet, .renpy].contains(self) }
    }

    struct Result: Codable, Equatable {
        var family: Family = .unknown
        var version: String?
        var variant: String?                    // Godot "C#"; the .NET runtime of an FNA or MonoGame game
        var evidence = ""                       // the file or folder that decided, relative to the root
        var libraries: [String: String] = [:]   // open-source DLL (lowercased) -> its version, "" when it has none
        var complete = true                     // false when a bound was hit before the walk ended

        /// "Unity (IL2CPP) 2021.3.16f1", "Godot 4.2.1 (C#)", "Not recognised".
        var words: String {
            var s = family.words
            if let version { s += " " + version }
            if let variant { s += " (\(variant))" }
            return s
        }
    }

    struct Limits {
        var depth = 4
        var entries = 20_000
        var seconds = 1.5
        var headBytes = 64 << 10
        var resourceBytes = 4 << 20
    }

    static let skippedFolders: Set<String> = ["_commonredist", "redist", "redistributable", "redistributables", "vcredist", "directx",
                                              "__installer", "installer", "dotnetfx", "$pluginsdir"]
    /// Open-source libraries the middleware lanes can swap (N2), by file name.
    static let knownLibraries: Set<String> = ["sdl2.dll", "sdl3.dll", "sdl.dll", "openal32.dll", "soft_oal.dll", "faudio.dll", "fna3d.dll",
                                              "lua51.dll", "lua5.1.dll", "luajit.dll", "lua54.dll", "zlib1.dll", "zlib.dll", "libogg-0.dll",
                                              "libvorbis-0.dll", "libvorbisfile-3.dll", "ogg.dll", "vorbis.dll", "vorbisfile.dll", "physfs.dll",
                                              "libtheorafile.dll", "mojoshader.dll", "libpng16-16.dll", "freetype.dll", "libfreetype-6.dll",
                                              "steam_api64.dll"]

    // MARK: - reading files

    /// At most `count` bytes from `offset` (fewer at the end of the file).
    static func read(_ url: URL, at offset: UInt64 = 0, count: Int) -> Data {
        guard count > 0, let h = try? FileHandle(forReadingFrom: url) else { return Data() }
        defer { try? h.close() }
        do { try h.seek(toOffset: offset) } catch { return Data() }
        return (try? h.read(upToCount: count)) ?? Data()
    }

    static func size(_ url: URL) -> UInt64 {
        ((try? FileManager.default.attributesOfItem(atPath: url.path))?[.size] as? NSNumber)?.uint64Value ?? 0
    }

    private static func u16(_ d: Data, _ o: Int) -> Int {
        guard o >= 0, o + 2 <= d.count else { return 0 }
        return Int(d[d.startIndex + o]) | Int(d[d.startIndex + o + 1]) << 8
    }

    private static func u32(_ d: Data, _ o: Int) -> UInt32 {
        guard o >= 0, o + 4 <= d.count else { return 0 }
        return (0..<4).reduce(UInt32(0)) { $0 | UInt32(d[d.startIndex + o + $1]) << (8 * UInt32($1)) }
    }

    /// The version in a program's VS_FIXEDFILEINFO (its .rsrc section): file version, else product version, as four numbers.
    static func fileVersion(_ url: URL, limit: Int = 4 << 20) -> [Int]? {
        let dos = read(url, count: 64)
        guard dos.count == 64, dos.prefix(2) == Data("MZ".utf8) else { return nil }
        let base = UInt64(u32(dos, 60))
        let header = read(url, at: base, count: 24)
        guard header.count == 24, header.prefix(4) == Data([0x50, 0x45, 0, 0]) else { return nil }
        let sections = u16(header, 6), optSize = u16(header, 20)
        guard sections > 0, sections < 100 else { return nil }
        let table = read(url, at: base + 24 + UInt64(optSize), count: sections * 40)
        for i in 0..<sections where i * 40 + 40 <= table.count {
            let name = String(decoding: table[(table.startIndex + i * 40)..<(table.startIndex + i * 40 + 8)].prefix(while: { $0 != 0 }), as: UTF8.self)
            guard name == ".rsrc" else { continue }
            let raw = Int(u32(table, i * 40 + 16)), at = UInt64(u32(table, i * 40 + 20))
            let data = read(url, at: at, count: min(raw, limit))
            let signature = Data([0xBD, 0x04, 0xEF, 0xFE])
            var from = data.startIndex
            while let r = data.range(of: signature, in: from..<data.endIndex) {
                let o = r.lowerBound - data.startIndex
                from = r.upperBound
                guard o % 4 == 0, o + 24 <= data.count else { continue }
                for field in [8, 16] {   // dwFileVersionMS/LS, then dwProductVersionMS/LS
                    let ms = u32(data, o + field), ls = u32(data, o + field + 4)
                    let v = [Int(ms >> 16), Int(ms & 0xFFFF), Int(ls >> 16), Int(ls & 0xFFFF)]
                    if v.contains(where: { $0 != 0 }) { return v }
                }
                return nil
            }
        }
        return nil
    }

    /// "1.2.3" from [1, 2, 3, 0]: trailing zeros after the second number dropped.
    static func dotted(_ v: [Int], keep: Int = 2) -> String {
        var parts = v
        while parts.count > keep, parts.last == 0 { parts.removeLast() }
        return parts.map(String.init).joined(separator: ".")
    }

    /// The first match of `pattern`'s first group in the head of a file (read as Latin-1, so any bytes are text).
    static func firstMatch(_ pattern: String, in url: URL, bytes: Int, group: Int = 1) -> String? {
        let data = read(url, count: bytes)
        guard !data.isEmpty, let text = String(data: data, encoding: .isoLatin1),
              let re = try? NSRegularExpression(pattern: pattern) else { return nil }
        let ns = text as NSString
        guard let m = re.firstMatch(in: text, range: NSRange(location: 0, length: ns.length)), m.numberOfRanges > group,
              m.range(at: group).location != NSNotFound else { return nil }
        return ns.substring(with: m.range(at: group))
    }

    /// A Godot pack's version: "3.5.2" / "4.2.1" from the header (magic "GDPC", format, major, minor, patch), at `offset`.
    static func godotPack(_ url: URL, at offset: UInt64 = 0) -> String? {
        let h = read(url, at: offset, count: 20)
        guard h.count == 20, h.prefix(4) == Data("GDPC".utf8) else { return nil }
        let major = u32(h, 8), minor = u32(h, 12), patch = u32(h, 16)
        guard (2...9).contains(major), minor < 100, patch < 100 else { return nil }
        return "\(major).\(minor).\(patch)"
    }

    /// A pack embedded at the end of a program (Godot's "embed pack"): ... pack, u64 its size, "GDPC".
    static func embeddedGodotPack(_ url: URL) -> String? {
        let n = size(url)
        guard n > 32 else { return nil }
        let tail = read(url, at: n - 12, count: 12)
        guard tail.count == 12, tail.suffix(4) == Data("GDPC".utf8) else { return nil }
        let packSize = UInt64(u32(tail, 0)) | UInt64(u32(tail, 4)) << 32
        guard packSize > 0, packSize < n - 12 else { return "?" }
        return godotPack(url, at: n - 12 - packSize) ?? "?"
    }

    /// GameMaker's data.win: "FORM" then the "GEN8" chunk, whose second byte is the bytecode version.
    static func gameMakerBytecode(_ url: URL) -> String? {
        let h = read(url, count: 24)
        guard h.count == 24, h.prefix(4) == Data("FORM".utf8), h[h.startIndex + 8..<h.startIndex + 12] == Data("GEN8".utf8) else { return nil }
        return "bytecode \(h[h.startIndex + 17])"
    }

    /// The .NET runtime a runtimeconfig.json names: ".NET 6.0.0" (the first framework).
    static func runtimeConfig(_ url: URL) -> String? {
        let data = read(url, count: 64 << 10)
        guard !data.isEmpty, let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let options = json["runtimeOptions"] as? [String: Any] else { return nil }
        var frameworks: [[String: Any]] = []
        if let f = options["framework"] as? [String: Any] { frameworks.append(f) }
        frameworks += (options["frameworks"] as? [[String: Any]]) ?? []
        frameworks += (options["includedFrameworks"] as? [[String: Any]]) ?? []
        if let version = frameworks.compactMap({ $0["version"] as? String }).first { return ".NET \(version)" }
        if let tfm = options["tfm"] as? String { return tfm }
        return nil
    }

    // MARK: - the walk

    /// What the folder holds, lowercased and relative to the root ("game_data/managed/assembly-csharp.dll"), up to the bounds.
    struct Listing {
        var files: [String: URL] = [:]
        var folders: Set<String> = []
        var complete = true
        /// Files with this name, shallowest first.
        func named(_ name: String) -> [(path: String, url: URL)] {
            files.filter { ($0.key as NSString).lastPathComponent == name }
                .sorted { ($0.key.split(separator: "/").count, $0.key) < ($1.key.split(separator: "/").count, $1.key) }
                .map { ($0.key, $0.value) }
        }
        func withSuffix(_ suffix: String) -> [(path: String, url: URL)] {
            files.filter { $0.key.hasSuffix(suffix) }
                .sorted { ($0.key.split(separator: "/").count, $0.key) < ($1.key.split(separator: "/").count, $1.key) }
                .map { ($0.key, $0.value) }
        }
        func hasFolder(endingWith suffix: String) -> String? {
            folders.filter { $0 == suffix || $0.hasSuffix("/" + suffix) }.min { $0.count < $1.count }
        }
    }

    static func list(_ root: URL, limits: Limits, now: () -> Date) -> Listing {
        var out = Listing()
        let started = now()
        let keys: [URLResourceKey] = [.isRegularFileKey, .isSymbolicLinkKey, .isDirectoryKey]
        guard let walker = FileManager.default.enumerator(at: root, includingPropertiesForKeys: keys, options: [],
                                                          errorHandler: { _, _ in true }) else {
            out.complete = false
            return out
        }
        // The walker can hand back the root's resolved form (/private/var for /var): either prefix is the root.
        let prefixes = [root.standardizedFileURL.path, root.resolvingSymlinksInPath().standardizedFileURL.path]
            .map { $0.hasSuffix("/") ? $0 : $0 + "/" }
        var entries = 0
        while let item = walker.nextObject() as? URL {
            entries += 1
            if entries > limits.entries || (entries % 256 == 0 && now().timeIntervalSince(started) > limits.seconds) {
                out.complete = false
                break
            }
            guard let values = try? item.resourceValues(forKeys: Set(keys)) else { continue }
            if values.isSymbolicLink == true { walker.skipDescendants(); continue }
            let full = item.standardizedFileURL.path
            guard let prefix = prefixes.first(where: { full.hasPrefix($0) }) else { continue }
            let rel = String(full.dropFirst(prefix.count)).lowercased()
            let depth = rel.split(separator: "/").count
            if values.isDirectory == true {
                if skippedFolders.contains(item.lastPathComponent.lowercased()) || depth >= limits.depth { walker.skipDescendants() }
                out.folders.insert(rel)
            } else if values.isRegularFile == true {
                out.files[rel] = item
            }
        }
        return out
    }

    // MARK: - the answer

    static func classify(_ root: URL, limits: Limits = Limits(), now: () -> Date = Date.init) -> Result {
        let l = list(root, limits: limits, now: now)
        var r = identify(l, limits: limits)
        r.complete = l.complete
        // Middleware beside the programs (N2).
        for (path, url) in l.files.sorted(by: { $0.key < $1.key }) where knownLibraries.contains((path as NSString).lastPathComponent) {
            let name = (path as NSString).lastPathComponent
            if r.libraries[name] != nil || r.libraries.count >= 24 { continue }
            r.libraries[name] = fileVersion(url, limit: limits.resourceBytes).map { dotted($0, keep: 3) } ?? ""
        }
        return r
    }

    private static func depth(_ path: String) -> Int { path.split(separator: "/").count }

    static func identify(_ l: Listing, limits: Limits) -> Result {
        var r = Result()
        func found(_ f: Family, _ evidence: String, version: String? = nil, variant: String? = nil) -> Result {
            r.family = f; r.evidence = evidence; r.version = version; r.variant = variant
            return r
        }
        let programs = l.withSuffix(".exe").filter { depth($0.path) <= 3 }

        // Unity: UnityPlayer.dll, or a <name>_Data folder with Unity's data files (older games link the player into the program).
        let player = l.named("unityplayer.dll").first
        let dataFolder = l.folders.filter { $0.hasSuffix("_data") && depth($0) <= 2 }.sorted { $0.count < $1.count }.first {
            l.files["\($0)/globalgamemanagers"] != nil || l.files["\($0)/maindata"] != nil || l.files["\($0)/data.unity3d"] != nil
                || l.folders.contains("\($0)/managed") || l.folders.contains("\($0)/il2cpp_data")
        }
        if player != nil || dataFolder != nil {
            let il2cpp = l.named("gameassembly.dll").first.map { $0.path } ?? dataFolder.flatMap { l.folders.contains("\($0)/il2cpp_data") ? "\($0)/il2cpp_data" : nil }
            var version: String?
            if let d = dataFolder {
                for f in ["globalgamemanagers", "maindata", "data.unity3d", "level0"] {
                    if let url = l.files["\(d)/\(f)"], let v = firstMatch(#"((?:20[1-9]\d|[3-6])\.\d{1,2}\.\d{1,3}[abfpx]\d{1,3})"#, in: url, bytes: 4096) {
                        version = v; break
                    }
                }
            }
            if version == nil, let p = player, let v = fileVersion(p.url, limit: limits.resourceBytes) { version = dotted(v, keep: 3) }
            return found(il2cpp != nil ? .unityIL2CPP : .unityMono, il2cpp ?? player?.path ?? dataFolder!, version: version)
        }

        // Unreal: Engine/Binaries, or a project's Content/Paks/*.pak.
        let pak = l.withSuffix(".pak").first { $0.path.contains("/content/paks/") }
        if let engine = l.hasFolder(endingWith: "engine/binaries") ?? pak?.path {
            let shipping = l.withSuffix("-shipping.exe").first ?? programs.first { $0.path.contains("/binaries/win64/") }
            let version = shipping.flatMap { fileVersion($0.url, limit: limits.resourceBytes) }.flatMap { [4, 5].contains($0[0]) ? dotted($0) : nil }
            return found(.unreal, engine, version: version)
        }

        // Godot: a .pck beside a program, or embedded in one.
        // (Wwise's sound banks are .pck files too: only a pack with Godot's header counts.)
        for pck in l.withSuffix(".pck").filter({ depth($0.path) <= 2 }).prefix(16) {
            guard let v = godotPack(pck.url) else { continue }
            return found(.godot, pck.path, version: v, variant: l.named("godotsharp.dll").isEmpty ? nil : "C#")
        }
        for p in programs.prefix(8) where depth(p.path) <= 2 {
            if let v = embeddedGodotPack(p.url) {
                return found(.godot, p.path + " (embedded pack)", version: v == "?" ? nil : v,
                             variant: l.named("godotsharp.dll").isEmpty ? nil : "C#")
            }
        }

        // LÖVE: love.dll (a fused game is love.exe with the game's zip appended, beside love.dll).
        if let love = l.named("love.dll").first {
            let folder = (love.path as NSString).deletingLastPathComponent
            var version = fileVersion(love.url, limit: limits.resourceBytes).flatMap { $0[0] < 20 ? dotted($0) : nil }
            if version == nil {
                for p in programs where (p.path as NSString).deletingLastPathComponent == folder {
                    if let v = fileVersion(p.url, limit: limits.resourceBytes), v[0] < 20, v != [0, 0, 0, 0] { version = dotted(v); break }
                }
            }
            return found(.love, love.path, version: version)
        }
        if let fused = l.withSuffix(".love").first { return found(.love, fused.path) }

        // FNA, MonoGame, XNA, with the .NET runtime they run on.
        let runtime = l.withSuffix(".runtimeconfig.json").first.flatMap { runtimeConfig($0.url) }
        for (name, family) in [("fna.dll", Family.fna), ("monogame.framework.dll", .monogame)] {
            if let f = l.named(name).first {
                let v = fileVersion(f.url, limit: limits.resourceBytes).map { dotted($0) }
                return found(family, f.path, version: v, variant: runtime)
            }
        }
        if let xna = l.files.keys.filter({ ($0 as NSString).lastPathComponent.hasPrefix("microsoft.xna.framework") && $0.hasSuffix(".dll") }).sorted().first {
            let v = l.files[xna].flatMap { fileVersion($0, limit: limits.resourceBytes) }.map { dotted($0) }
            return found(.xna, xna, version: v, variant: runtime)
        }

        // .NET Core / 5+.
        if let config = l.withSuffix(".runtimeconfig.json").first {
            return found(.dotnet, config.path, version: runtime.map { $0.replacingOccurrences(of: ".NET ", with: "") })
        }
        if let host = l.named("hostfxr.dll").first ?? l.named("coreclr.dll").first {
            let v = l.named("coreclr.dll").first.flatMap { fileVersion($0.url, limit: limits.resourceBytes) }.map { dotted($0, keep: 3) }
            return found(.dotnet, host.path, version: v)
        }

        // GameMaker.
        if let data = l.named("data.win").first(where: { depth($0.path) <= 2 }) {
            return found(.gamemaker, data.path, version: gameMakerBytecode(data.url))
        }

        // RPG Maker MV (www/js/rpg_core.js) and MZ (js/rmmz_core.js), on NW.js.
        if let mz = l.withSuffix("js/rmmz_core.js").first {
            return found(.rpgmakerMZ, mz.path, version: firstMatch(#"rmmz_core\.js v(\d+\.\d+\.\d+)"#, in: mz.url, bytes: 2048))
        }
        if let mv = l.withSuffix("js/rpg_core.js").first {
            return found(.rpgmakerMV, mv.path, version: firstMatch(#"rpg_core\.js v(\d+\.\d+\.\d+)"#, in: mv.url, bytes: 2048))
        }

        // Ren'Py: renpy/ beside lib/.
        if let renpy = l.folders.filter({ ($0 as NSString).lastPathComponent == "renpy" && depth($0) <= 2 }).min(by: { $0.count < $1.count }),
           l.folders.contains(((renpy as NSString).deletingLastPathComponent as NSString).appendingPathComponent("lib")) {
            var version: String?
            if let vc = l.files["\(renpy)/vc_version.py"] { version = firstMatch(#"(?m)^version\s*=\s*u?['"](\d+\.\d+\.\d+)"#, in: vc, bytes: 4096) }
            if version == nil, let initPy = l.files["\(renpy)/__init__.py"],
               let t = firstMatch(#"version_tuple\s*=\s*\(\s*(\d+\s*,\s*\d+\s*,\s*\d+)"#, in: initPy, bytes: 64 << 10) {
                version = t.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.joined(separator: ".")
            }
            return found(.renpy, renpy, version: version)
        }

        // Source 2, then Source.
        if let e2 = l.named("engine2.dll").first, !l.withSuffix("gameinfo.gi").isEmpty { return found(.source2, e2.path) }
        if let e = l.named("engine.dll").first(where: { $0.path.hasSuffix("bin/engine.dll") }), !l.named("gameinfo.txt").isEmpty {
            return found(.source, e.path)
        }
        return r
    }
}
