// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import Foundation

// Silverspot: the mod manager. Each game has a folder of its own under Documents/Mods (in the Files app: On My iPhone › Silverspot › Mods ›
// <game>), and every folder in it is one mod, laid out as its files go into the game's folder (a mod's single wrapper folder is
// looked through: see `contentRoot`). Turning a mod on copies its files into the game's folder; the game's own file at that place
// is kept first, once, under Mods/<game>/.Silverspot/originals. Turning it off takes its files out again: where another mod that is on
// has the same file, that mod's copy goes back; else the game's original; else the file goes. Several mods can share a file: the
// one turned on last wins, as in every mod manager that copies. What is on and which mod gave which file is in
// Mods/<game>/.Silverspot/manifest.json. Nothing outside the game's folder and its Mods folder is touched.
//
// Plain Foundation (the preview build compiles this file); the archive unpacker comes from the live side (`BCDModStore.unpacker`).

struct BCDModManifest: Codable, Equatable {
    struct Record: Codable, Equatable {
        var enabled = false
        /// Where the mod's files go, relative to the game's folder ("" is the folder itself; "Data" for a Bethesda game's mods).
        var target = ""
        /// The files the mod put in, relative to the game's folder, while it is on.
        var files: [String] = []
        var enabledAt: Date?
    }
    var version = 1
    var mods: [String: Record] = [:]
    /// For each file mods put in (relative to the game's folder): the mods that provide it, oldest first. The last one's copy is in place.
    var stacks: [String: [String]] = [:]
    /// The files whose game original is kept under .Silverspot/originals.
    var originals: [String] = []
}

struct BCDMod: Identifiable, Equatable {
    var id: String { name }
    let name: String
    var enabled: Bool
    var target: String
    /// Files in the mod (relative to its content root).
    var fileCount: Int
    var bytes: Int64
    /// Proxy DLLs a mod loader puts beside the game's program (dinput8.dll, version.dll ...): Wine loads its own copy unless told otherwise.
    var loaderDLLs: [String]
    /// Files another mod that is on also provides (the later one wins).
    var conflicts: Int
}

enum BCDModError: LocalizedError {
    case message(String)
    var errorDescription: String? { if case .message(let m) = self { return m }; return nil }
}

/// One game's mods.
struct BCDModStore {
    let gameFolder: URL
    let modsFolder: URL

    /// Unpacks a .zip or .7z into a folder (ItchArchive.unpackAny, set by the live side at start). nil in the preview build.
    nonisolated(unsafe) static var unpacker: ((URL, URL) throws -> Bool)?

    static var root: URL {
        FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("Mods", isDirectory: true)
    }

    /// A game's Mods folder: its title, made safe as a folder name.
    static func folder(forTitle title: String) -> URL {
        let bad = CharacterSet(charactersIn: "/\\:?%*|\"<>").union(.controlCharacters)
        var name = title.unicodeScalars.map { bad.contains($0) ? "_" : String($0) }.joined()
        name = name.trimmingCharacters(in: CharacterSet(charactersIn: " .")).prefix(80).description
        return root.appendingPathComponent(name.isEmpty ? "Game" : name, isDirectory: true)
    }

    init(gameFolder: URL, title: String) {
        self.gameFolder = gameFolder.standardizedFileURL
        self.modsFolder = Self.folder(forTitle: title)
    }

    private var meta: URL { modsFolder.appendingPathComponent(".Silverspot", isDirectory: true) }
    private var manifestURL: URL { meta.appendingPathComponent("manifest.json") }
    private var originalsFolder: URL { meta.appendingPathComponent("originals", isDirectory: true) }
    private var fm: FileManager { .default }

    /// Known proxy DLLs of mod loaders (ASI loaders, BepInEx, ReShade, SKSE-style hooks). Lower case, without ".dll".
    static let loaderNames: Set<String> = ["dinput8", "winmm", "version", "dsound", "winhttp", "xinput1_3", "xinput1_4", "xinput9_1_0",
                                           "dxgi", "d3d9", "d3d11", "d3d8", "ddraw", "opengl32", "wininet", "msacm32", "dbghelp", "binkw32", "binkw64"]
    /// Of those, the ones that stand in for the graphics Silverspot draws with: loading the mod's copy replaces Silverspot's own.
    static let graphicsNames: Set<String> = ["dxgi", "d3d9", "d3d11", "d3d8", "ddraw", "opengl32"]

    // MARK: Reading

    func manifest() -> BCDModManifest {
        guard let data = try? Data(contentsOf: manifestURL), let m = try? JSONDecoder().decode(BCDModManifest.self, from: data) else {
            return BCDModManifest()
        }
        return m
    }

    private func save(_ m: BCDModManifest) throws {
        try fm.createDirectory(at: meta, withIntermediateDirectories: true)
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        encoder.dateEncodingStrategy = .secondsSince1970
        try encoder.encode(m).write(to: manifestURL, options: .atomic)
    }

    /// The mods in the Mods folder, by name.
    func mods() -> [BCDMod] {
        try? fm.createDirectory(at: modsFolder, withIntermediateDirectories: true)
        let m = manifest()
        let names = ((try? fm.contentsOfDirectory(at: modsFolder, includingPropertiesForKeys: [.isDirectoryKey], options: [.skipsHiddenFiles])) ?? [])
            .filter { (try? $0.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true }
            .map(\.lastPathComponent)
            .sorted { $0.localizedStandardCompare($1) == .orderedAscending }
        return names.map { name -> BCDMod in
            let record = m.mods[name] ?? BCDModManifest.Record(target: defaultTarget(name))
            let files = contentFiles(name)
            let target = record.target
            let keys = files.map { key(target, $0.relative) }
            let loaders = files.compactMap { file -> String? in
                guard !file.relative.contains("/"), target.isEmpty || target == "." else { return nil }
                let lower = file.relative.lowercased()
                guard lower.hasSuffix(".dll") else { return nil }
                let base = String(lower.dropLast(4))
                return Self.loaderNames.contains(base) ? base : nil
            }
            let others = Set(m.mods.filter { $0.key != name && $0.value.enabled }.flatMap { $0.value.files })
            return BCDMod(name: name, enabled: record.enabled, target: target, fileCount: files.count,
                          bytes: files.reduce(0) { $0 + $1.bytes }, loaderDLLs: loaders.sorted(),
                          conflicts: keys.filter { others.contains($0) }.count)
        }
    }

    /// The mod's own folder, looked through single wrapper folders: a zip that holds "CoolMod/Data/..." for a game whose folder has a
    /// Data folder installs "Data/...". A folder is looked through while it is the only thing at its level and the game's folder (at
    /// the target) has nothing of that name.
    func contentRoot(_ name: String, target: String = "") -> URL {
        var here = modsFolder.appendingPathComponent(name, isDirectory: true)
        let game = target.isEmpty ? gameFolder : gameFolder.appendingPathComponent(target, isDirectory: true)
        for _ in 0..<4 {
            let items = (try? fm.contentsOfDirectory(at: here, includingPropertiesForKeys: [.isDirectoryKey], options: [.skipsHiddenFiles])) ?? []
            guard items.count == 1, let only = items.first,
                  (try? only.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true else { break }
            let lower = only.lastPathComponent.lowercased()
            let inGame = ((try? fm.contentsOfDirectory(atPath: game.path)) ?? []).contains { $0.lowercased() == lower }
            if inGame { break }
            here = only
        }
        return here
    }

    /// Bethesda-style games keep mods in Data: a mod whose files are plugins and archives (.esp, .esm, .esl, .bsa, .ba2) at its top
    /// goes there when the game has a Data folder.
    private func defaultTarget(_ name: String) -> String {
        let root = contentRoot(name)
        let top = ((try? fm.contentsOfDirectory(atPath: root.path)) ?? []).map { $0.lowercased() }
        let plugin = top.contains { [".esp", ".esm", ".esl", ".bsa", ".ba2"].contains(where: $0.hasSuffix) }
        let hasData = ((try? fm.contentsOfDirectory(atPath: gameFolder.path)) ?? []).contains { $0.lowercased() == "data" }
        return plugin && hasData && !top.contains("data") ? "Data" : ""
    }

    struct ContentFile { let url: URL; let relative: String; let bytes: Int64 }

    func contentFiles(_ name: String) -> [ContentFile] {
        let target = manifest().mods[name]?.target ?? defaultTarget(name)
        let root = contentRoot(name, target: target).standardizedFileURL
        let base = root.path.hasSuffix("/") ? root.path : root.path + "/"
        var out: [ContentFile] = []
        guard let walker = fm.enumerator(at: root, includingPropertiesForKeys: [.isRegularFileKey, .fileSizeKey], options: [.skipsHiddenFiles]) else { return [] }
        for case let url as URL in walker {
            let values = try? url.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
            guard values?.isRegularFile == true else { continue }
            let path = url.standardizedFileURL.path
            guard path.hasPrefix(base) else { continue }
            let relative = String(path.dropFirst(base.count))
            guard Self.safeRelative(relative) else { continue }
            out.append(ContentFile(url: url, relative: relative, bytes: Int64(values?.fileSize ?? 0)))
        }
        return out.sorted { $0.relative < $1.relative }
    }

    /// A relative path that stays inside the folder it is joined to.
    static func safeRelative(_ path: String) -> Bool {
        !path.isEmpty && !path.hasPrefix("/") && !path.split(separator: "/").contains { $0 == ".." || $0 == "." }
    }

    private func key(_ target: String, _ relative: String) -> String {
        let t = target.trimmingCharacters(in: CharacterSet(charactersIn: "/ ")).replacingOccurrences(of: "\\", with: "/")
        return t.isEmpty || t == "." ? relative : t + "/" + relative
    }

    private func gamePath(_ key: String) -> URL { gameFolder.appendingPathComponent(key) }

    // MARK: Turning mods on and off

    /// Copies the mod's files into the game's folder (the game's own files kept first).
    func enable(_ name: String) throws {
        var m = manifest()
        var record = m.mods[name] ?? BCDModManifest.Record(target: defaultTarget(name))
        guard !record.enabled else { return }
        guard Self.safeRelative(record.target) || record.target.isEmpty else { throw BCDModError.message("The mod's target folder isn't inside the game's folder.") }
        let files = contentFiles(name)
        guard !files.isEmpty else { throw BCDModError.message("\(name) has no files. Put the mod's files in its folder in Files, then try again.") }
        var placed: [String] = []
        do {
            for file in files {
                let k = key(record.target, file.relative)
                let dest = gamePath(k)
                let stack = m.stacks[k] ?? []
                if stack.isEmpty, fm.fileExists(atPath: dest.path), !m.originals.contains(k) {
                    let keep = originalsFolder.appendingPathComponent(k)
                    try fm.createDirectory(at: keep.deletingLastPathComponent(), withIntermediateDirectories: true)
                    if fm.fileExists(atPath: keep.path) { try fm.removeItem(at: keep) }
                    try fm.copyItem(at: dest, to: keep)
                    m.originals.append(k)
                }
                try fm.createDirectory(at: dest.deletingLastPathComponent(), withIntermediateDirectories: true)
                if fm.fileExists(atPath: dest.path) { try fm.removeItem(at: dest) }
                try fm.copyItem(at: file.url, to: dest)
                m.stacks[k] = stack.filter { $0 != name } + [name]
                placed.append(k)
            }
        } catch {
            // Put back what this attempt changed, then say why.
            record.files = placed
            record.enabled = true
            m.mods[name] = record
            try? save(m)
            try? disable(name)
            throw BCDModError.message("\(name) couldn't be turned on: \(error.localizedDescription)")
        }
        record.files = placed
        record.enabled = true
        record.enabledAt = Date()
        m.mods[name] = record
        try save(m)
    }

    /// Takes the mod's files out of the game's folder: another mod's copy, else the game's original, else nothing goes back.
    func disable(_ name: String) throws {
        var m = manifest()
        guard var record = m.mods[name], record.enabled else { return }
        var problems: [String] = []
        for k in record.files.reversed() {
            var stack = m.stacks[k] ?? []
            let wasTop = stack.last == name
            stack.removeAll { $0 == name }
            let dest = gamePath(k)
            do {
                if wasTop {
                    if let below = stack.last, let source = sourceFile(of: below, key: k, manifest: m) {
                        if fm.fileExists(atPath: dest.path) { try fm.removeItem(at: dest) }
                        try fm.copyItem(at: source, to: dest)
                    } else if stack.isEmpty, m.originals.contains(k) {
                        let keep = originalsFolder.appendingPathComponent(k)
                        if fm.fileExists(atPath: dest.path) { try fm.removeItem(at: dest) }
                        try fm.moveItem(at: keep, to: dest)
                        m.originals.removeAll { $0 == k }
                    } else if stack.isEmpty, fm.fileExists(atPath: dest.path) {
                        try fm.removeItem(at: dest)
                    }
                }
            } catch {
                problems.append(k)
            }
            m.stacks[k] = stack.isEmpty ? nil : stack
        }
        record.enabled = false
        record.files = []
        record.enabledAt = nil
        m.mods[name] = record
        try save(m)
        if !problems.isEmpty {
            throw BCDModError.message("\(problems.count) of \(name)'s files couldn't be put back (\(problems.prefix(3).joined(separator: ", "))).")
        }
    }

    private func sourceFile(of mod: String, key k: String, manifest m: BCDModManifest) -> URL? {
        let target = m.mods[mod]?.target ?? ""
        let t = target.trimmingCharacters(in: CharacterSet(charactersIn: "/ "))
        let relative = t.isEmpty || t == "." ? k : (k.hasPrefix(t + "/") ? String(k.dropFirst(t.count + 1)) : k)
        let url = contentRoot(mod, target: target).appendingPathComponent(relative)
        return fm.fileExists(atPath: url.path) ? url : nil
    }

    /// Where an off mod's files go (relative to the game's folder). A mod that is on keeps its place until it is turned off.
    func setTarget(_ name: String, _ target: String) throws {
        let clean = target.trimmingCharacters(in: CharacterSet(charactersIn: "/ ")).replacingOccurrences(of: "\\", with: "/")
        guard clean.isEmpty || Self.safeRelative(clean) else { throw BCDModError.message("Choose a folder inside the game's folder.") }
        var m = manifest()
        var record = m.mods[name] ?? BCDModManifest.Record()
        guard !record.enabled else { throw BCDModError.message("Turn \(name) off first, then change where it goes.") }
        record.target = clean
        m.mods[name] = record
        try save(m)
    }

    /// Removes an off mod's folder.
    func delete(_ name: String) throws {
        var m = manifest()
        if m.mods[name]?.enabled == true { try disable(name); m = manifest() }
        try fm.removeItem(at: modsFolder.appendingPathComponent(name, isDirectory: true))
        m.mods[name] = nil
        try save(m)
    }

    // MARK: Adding mods

    /// A mod from Files: a folder (copied), or a .zip / .7z (unpacked). Returns the mod's name.
    @discardableResult
    func add(from source: URL) throws -> String {
        try fm.createDirectory(at: modsFolder, withIntermediateDirectories: true)
        let isFolder = (try? source.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true
        let base = isFolder ? source.lastPathComponent : source.deletingPathExtension().lastPathComponent
        let name = uniqueName(base)
        let dest = modsFolder.appendingPathComponent(name, isDirectory: true)
        if isFolder {
            try fm.copyItem(at: source, to: dest)
        } else {
            guard let unpack = Self.unpacker else { throw BCDModError.message("This copy can't unpack archives. Unzip the mod in Files, then add its folder.") }
            do {
                guard try unpack(source, dest) else {
                    throw BCDModError.message("\(source.lastPathComponent) isn't a .zip or .7z archive. A .rar has to be unpacked in another app first.")
                }
            } catch {
                try? fm.removeItem(at: dest)
                throw error
            }
        }
        return name
    }

    private func uniqueName(_ base: String) -> String {
        let clean = base.trimmingCharacters(in: CharacterSet(charactersIn: " .")).isEmpty ? "Mod" : base
        var name = clean
        var n = 2
        while fm.fileExists(atPath: modsFolder.appendingPathComponent(name).path) || name.hasPrefix(".") {
            name = "\(clean) \(n)"; n += 1
        }
        return name
    }
}
