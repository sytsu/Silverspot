// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 syt contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import Foundation

// syt: the Speed section of a game's Options (BCDSpeedProfile.swift) on the game's own file.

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
