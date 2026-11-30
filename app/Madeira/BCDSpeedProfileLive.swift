// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import Foundation

// Silverspot: the Speed section of a game's Options (BCDSpeedProfile.swift) on the game's own file.

extension BCDGamePageLive {
    func speedGroup(_ entry: LibraryEntry) -> BCDGameSettingGroup {
        let file = GameProfile(windowsPath: entry.windowsPath)
        let current = BCDSpeedProfile.current { file.get($0) }
        var choices = BCDSpeedProfile.allCases.map { BCDGameChoice(value: $0.rawValue, label: $0.title) }
        if current == nil { choices.append(BCDGameChoice(value: "custom", label: "Custom")) }
        let setting = BCDGameSetting(id: BCDSpeedProfile.key, title: "Speed", kind: .choice(choices),
                                     value: current?.rawValue ?? "custom", defaultValue: "", note: BCDSpeedProfile.note)
        return BCDGameSettingGroup(id: "speed", title: "Speed", symbol: "gauge.with.dots.needle.67percent", settings: [setting],
                                   headline: current.map { $0 == .standard ? "Standard" : $0.title } ?? "Custom")
    }

    /// True when `setting` is the Speed choice (then it was written).
    func speedSet(_ setting: String, to value: String, for game: BCDGame) -> Bool {
        guard setting == BCDSpeedProfile.key else { return false }
        guard let profile = BCDSpeedProfile(rawValue: value), let entry = entry(for: game) else { return true }
        let file = GameProfile(windowsPath: entry.windowsPath)
        for (key, line) in profile.edits where (file.get(key) ?? "") != line {
            file.set(key, line.isEmpty ? nil : line)
        }
        if !LibraryModel.shared.entries.contains(where: { $0.id == entry.id }) { LibraryModel.shared.save(entry) }
        LogStore.shared.log("[speed-profile] \(game.title): \(profile.title)")
        onChange?()
        return true
    }
}

// MARK: - Silverspot: Renderer

// The renderer switches the engine reads (ConfigCatalog.generated.swift) that a game's Options had no row for, gathered in one section
// next to Speed: which Direct3D 8, DirectDraw and 64-bit Direct3D 9 a game gets, the DXMT builds with Silverspot's later fixes, the Direct3D 11
// texture compression Unity games lose, the Metal call batching, OpenGL's driver, and the GPU pause in the background. Each row is the
// game's own line (the same line the config editor shows); Default takes the line out, and the catalog's own words explain each one.

enum BCDRendererRows {
    static let prefix = "renderer."
    static let keys = ["env.MADEIRA_D3D9_X64", "env.MADEIRA_D3D8", "env.MADEIRA_DDRAW", "env.MADEIRA_D3D11_SRC", "env.MADEIRA_DXGI_SRC",
                       "env.DXMT_TYPELESS_COMPRESSION", "encode-batch", "env.MADEIRA_MIP_CLAMP_AUTO", "env.MADEIRA_ZINK_VULKAN",
                       "env.MADEIRA_PAUSE_IN_BACKGROUND"]
    /// Shorter names for the page (the catalog's titles are written for the full list).
    static let titles: [String: String] = [
        "env.MADEIRA_D3D9_X64": "Direct3D 9 (64-bit)", "env.MADEIRA_D3D8": "Direct3D 8 (32-bit)", "env.MADEIRA_DDRAW": "DirectDraw (32-bit)",
        "env.MADEIRA_D3D11_SRC": "Direct3D 11 with Silverspot's fixes", "env.MADEIRA_DXGI_SRC": "DXGI with Factory 7",
        "env.DXMT_TYPELESS_COMPRESSION": "Keep texture compression (Unity)", "encode-batch": "Batch Metal calls",
        "env.MADEIRA_MIP_CLAMP_AUTO": "Shrink big textures near the memory limit", "env.MADEIRA_ZINK_VULKAN": "OpenGL's Vulkan driver",
        "env.MADEIRA_PAUSE_IN_BACKGROUND": "Pause the GPU in the background"]
    /// Text options offered as choices.
    static let textChoices: [String: [(String, String)]] = [
        "env.MADEIRA_MIP_CLAMP_AUTO": [("", "Automatic (on for 32-bit games)"), ("1", "On"), ("0", "Off")]]

    static func option(_ key: String) -> ConfigOption? { ConfigCatalog.generated.first { $0.key == key } }

    /// The catalog's note, cut to its first sentences (the page shows a note under each row).
    static func note(_ option: ConfigOption) -> String {
        let text = option.note.replacingOccurrences(of: "\\\"", with: "\"")
        let sentences = text.components(separatedBy: ". ")
        let short = sentences.prefix(3).joined(separator: ". ")
        return (short.hasSuffix(".") ? short : short + ".") + " From the next start."
    }
}

extension BCDGamePageLive {
    func rendererGroup(_ entry: LibraryEntry) -> BCDGameSettingGroup? {
        let file = GameProfile(windowsPath: entry.windowsPath)
        var settings: [BCDGameSetting] = []
        for key in BCDRendererRows.keys {
            guard let option = BCDRendererRows.option(key) else { continue }
            let id = BCDRendererRows.prefix + key
            let title = BCDRendererRows.titles[key] ?? option.displayTitle
            let value = file.get(key) ?? ""
            switch option.kind {
            case .bool:
                let on = (value.isEmpty ? option.defaultValue : value) == "1"
                settings.append(BCDGameSetting(id: id, title: title, kind: .toggle, value: on ? "1" : "0",
                                               defaultValue: option.defaultValue == "1" ? "1" : "0", note: BCDRendererRows.note(option)))
            case .choice, .text:
                let labels = option.kind == .choice ? option.choices.map { ($0.value, $0.label) } : (BCDRendererRows.textChoices[key] ?? [])
                guard !labels.isEmpty else { continue }
                var choices = labels.map { BCDGameChoice(value: $0.0, label: $0.1) }
                if !choices.contains(where: { $0.value == value }) { choices.append(BCDGameChoice(value: value, label: value)) }
                settings.append(BCDGameSetting(id: id, title: title, kind: .choice(choices), value: value, defaultValue: "",
                                               note: BCDRendererRows.note(option)))
            case .int:
                continue
            }
        }
        guard !settings.isEmpty else { return nil }
        return BCDGameSettingGroup(id: "renderer", title: "Renderer", symbol: "paintbrush.pointed",
                                   settings: settings, note: "How the game draws: the Direct3D, DirectDraw and OpenGL that Silverspot gives it, and how DXMT talks to Metal.")
    }

    /// True when `setting` is one of the Renderer rows (then it was written).
    func rendererSet(_ setting: String, to value: String, for game: BCDGame) -> Bool {
        guard setting.hasPrefix(BCDRendererRows.prefix) else { return false }
        let key = String(setting.dropFirst(BCDRendererRows.prefix.count))
        guard BCDRendererRows.keys.contains(key), let option = BCDRendererRows.option(key), let entry = entry(for: game) else { return true }
        let file = GameProfile(windowsPath: entry.windowsPath)
        // A switch back to the default takes the line out; a choice's "" is its default.
        let line = option.kind == .bool ? (value == (option.defaultValue == "1" ? "1" : "0") ? "" : value) : value
        if (file.get(key) ?? "") != line { file.set(key, line.isEmpty ? nil : line) }
        if !LibraryModel.shared.entries.contains(where: { $0.id == entry.id }) { LibraryModel.shared.save(entry) }
        LogStore.shared.log("[renderer] \(game.title): \(key) = \(line.isEmpty ? "(default)" : line)")
        onChange?()
        return true
    }
}
