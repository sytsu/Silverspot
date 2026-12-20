// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-19): remote control through the Live Logs server, for debugging a game from a Mac.

import Foundation

#if !BCD_PREVIEW
/// Silverspot (2026-12-19): what /api/do may do. a=status | play&id= | config&id= | setconfig&id=&text= (every line passes the policy a
/// downloaded list must pass) | restart&id= (closes Silverspot; the game starts by itself if it opens again within
/// five minutes) | file&text=C:\... (a folder's names and sizes, or a file's last 96 KB; only under AppData or steamapps\common, so never
/// Steam's own config) | grep&text= (the session log's lines that contain it). Logged as "[remote]".
@MainActor enum SilverspotRemote {
    static func install() { BCDLiveLogServer.remote = { a, id, text in MainActor.assumeIsolated { run(a, id: id, text: text) } } }

    static func run(_ action: String, id: String?, text: String?) -> String {
        LogStore.shared.log("[remote] \(action) \(id ?? "")")
        let entry = id.flatMap(entry(for:))
        switch action {
        case "status":
            return "running=\(LibraryModel.shared.current != nil) sessions=\(LibraryModel.sessionsThisRun) restart-needed=\(SilverspotRelaunch.needed)"
        case "play":
            guard let id, entry != nil else { return "error: no such game" }
            if SilverspotRelaunch.needed { return "error: restart needed (a=restart&id=\(id))" }
            SilverspotLinks.shared.run(.play(id))
            return "ok"
        case "config":
            guard let entry else { return "error: no such game" }
            return GameProfile(windowsPath: entry.windowsPath).text
        case "setconfig":
            guard let entry, let text else { return "error: no such game or no text" }
            for raw in text.split(whereSeparator: \.isNewline) {
                let line = RecommendationLine(text: raw.trimmingCharacters(in: .whitespaces))
                if line.text.isEmpty || line.isComment { continue }
                guard line.key != nil else { return "error: not a key = value line: \(line.text)" }
                do { try RecommendationsStore.policy.check(line, at: "remote") } catch { return "error: \(error)" }
            }
            let profile = GameProfile(windowsPath: entry.windowsPath)   // as BCDGamePageLive.saveConfig
            if profile.text != text { profile.text = text }
            if !LibraryModel.shared.entries.contains(where: { $0.id == entry.id }) { LibraryModel.shared.save(entry) }
            return "ok"
        case "restart":
            guard let id, entry != nil else { return "error: no such game" }
            UserDefaults.standard.set(["id": id, "at": Date().timeIntervalSince1970], forKey: SilverspotRelaunch.playKey)
            SilverspotRelaunch.noteAgreed()
            BCDSessionRecorder.closingOnPurpose()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { exit(0) }   // after the answer has left
            return "ok: closing; open Silverspot again within five minutes"
        case "file":
            return file(text ?? "")
        case "grep":
            return grep(text ?? "")
        default:
            return "error: unknown action (status, play, config, setconfig, restart, file, grep)"
        }
    }

    /// Silverspot (2026-12-20): the session log's lines that contain `needle` (as written), the last 400, each cut at 600 characters.
    /// /api/log replays only the log's end, and a game's first lines (its memory layout, a patch) fall out of it. Read in 1 MB pieces.
    private static func grep(_ needle: String) -> String {
        guard !needle.isEmpty, let handle = try? FileHandle(forReadingFrom: LogStore.shared.logFileURL) else { return "error: give text; the log must exist" }
        defer { try? handle.close() }
        let want = Data(needle.utf8)
        var found: [String] = [], carry = Data()
        func scan(_ line: Data) {
            guard line.range(of: want) != nil else { return }
            found.append(String(String(decoding: line, as: UTF8.self).prefix(600)))
            if found.count > 400 { found.removeFirst() }
        }
        while let piece = try? handle.read(upToCount: 1 << 20), !piece.isEmpty {
            carry.append(piece)
            var lines = carry.split(separator: UInt8(ascii: "\n"), omittingEmptySubsequences: false)
            carry = Data(lines.removeLast())
            lines.forEach(scan)
        }
        scan(carry)
        return found.isEmpty ? "no line contains it" : found.joined(separator: "\n")
    }

    /// Silverspot (2026-12-20): a folder's entries (name, size) or a file's last 96 KB, to read a game's own logs (Unreal: Saved/Logs).
    private static func file(_ path: String) -> String {
        let lower = path.lowercased() + "\\"
        guard lower.contains("\\appdata\\") || lower.contains("\\steamapps\\common\\"),
              let url = LibraryEntry.hostURL(ofWindowsPath: path) else { return "error: a path on drive C: under AppData or steamapps\\common, without .." }
        var isDir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) else { return "error: not found" }
        if isDir.boolValue {
            let keys: [URLResourceKey] = [.fileSizeKey, .isDirectoryKey]
            let items = (try? FileManager.default.contentsOfDirectory(at: url, includingPropertiesForKeys: keys)) ?? []
            return items.sorted { $0.lastPathComponent < $1.lastPathComponent }.prefix(500).map { item in
                let values = try? item.resourceValues(forKeys: Set(keys))
                return values?.isDirectory == true ? item.lastPathComponent + "\\" : "\(item.lastPathComponent) \(values?.fileSize ?? 0)"
            }.joined(separator: "\n")
        }
        guard let handle = try? FileHandle(forReadingFrom: url) else { return "error: unreadable" }
        defer { try? handle.close() }
        let end = (try? handle.seekToEnd()) ?? 0
        try? handle.seek(toOffset: end > 98_304 ? end - 98_304 : 0)
        return String(decoding: (try? handle.readToEnd()) ?? Data(), as: UTF8.self)
    }

    /// The game's library entry. While a game runs BCDLiveStore empties the store's list to give the game its memory, so the
    /// library is asked then. shortcut: an installed Steam game never opened on its page has no library entry until it is.
    private static func entry(for id: String) -> LibraryEntry? {
        if let game = BCDLiveStore.shared.store.games.first(where: { $0.id == id }) { return BCDGamePageLive().entry(for: game) }
        switch BCDLiveID.parse(id) {
        case .steam(let appID)?: return LibraryModel.shared.entries.first { $0.steamAppID == appID }
        case .local(let uuid)?: return LibraryModel.shared.entries.first { $0.id == uuid }
        case nil: return nil
        }
    }
}
#endif
