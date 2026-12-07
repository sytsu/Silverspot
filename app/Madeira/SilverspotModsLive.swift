// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import Foundation

// Silverspot: Files & Mods on the engine (BCDFiles.swift, SilverspotMods.swift): the game's folder for the page, the archive unpacker for added
// mods (ItchArchive: .zip and .7z, names made safe), and the DLL overrides a mod loader needs, written into the game's own file as
// the game page's "Load from the game's folder first" row writes them (env.WINEDLLOVERRIDES ...=n,b).

extension BCDGamePageLive {
    /// The installed game's folder on this device, when it is on drive C: and there.
    static func modsFolder(of entry: LibraryEntry) -> URL? {
        guard entry.desktop != true, let windows = entry.gameFolder, let folder = LibraryEntry.hostURL(ofWindowsPath: windows),
              FileManager.default.fileExists(atPath: folder.path) else { return nil }
        return folder
    }

    func modHooks(for game: BCDGame) -> BCDModHooks {
        if BCDModStore.unpacker == nil {
            BCDModStore.unpacker = { archive, destination in try ItchArchive.unpackAny(archive, to: destination) != nil }
        }
        return BCDModHooks(nativeFirst: { [weak self] in
            guard let entry = self?.entry(for: game) else { return [] }
            let line = GameProfile(windowsPath: entry.windowsPath).get(BCDDllComponents.overridesKey)
            return Set(BCDDllComponents.nativeFirst(line).map(BCDDllComponents.bare))
        }, loadNativeFirst: { [weak self] names in
            guard let self, let entry = self.entry(for: game) else { return }
            let file = GameProfile(windowsPath: entry.windowsPath)
            let current = file.get(BCDDllComponents.overridesKey)
            let off = Set(BCDDllComponents.switchedOff(current).map(BCDDllComponents.bare))
            let wanted = BCDDllComponents.nativeFirst(current).map(BCDDllComponents.bare)
                + names.map(BCDDllComponents.bare).filter { !off.contains($0) }
            let line = BCDDllComponents.settingNativeFirst(current, to: wanted)
            if (current ?? "") != line { file.set(BCDDllComponents.overridesKey, line.isEmpty ? nil : line) }
            if !LibraryModel.shared.entries.contains(where: { $0.id == entry.id }) { LibraryModel.shared.save(entry) }
            LogStore.shared.log("[mods] \(game.title): loads \(wanted.joined(separator: ", ")) from the game's folder first")
            self.onChange?()
        })
    }
}
