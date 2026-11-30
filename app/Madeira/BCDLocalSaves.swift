// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-11-29): local saves, an option alongside Steam Cloud saves.

import Combine
import Foundation

// Local saves: Silverspot keeps its own copy of every game's saves on this device. When a game closes, Save backups makes an
// Automatic backup (Files › Silverspot › Save Backups › the game) of the saves the session changed; that is on for every game unless
// Settings › Accounts › Local saves, or the game's own switch, turns it off. A Steam game can also keep its saves on this
// device only: Steam Cloud then neither checks, downloads nor uploads that game. Foundation and Combine only: the preview builds it.

@MainActor final class SilverspotLocalSaves: ObservableObject {
    static let shared = SilverspotLocalSaves()
    nonisolated static let defaultKey = "silverspot.saves.local"
    nonisolated static let offKey = "silverspot.saves.localOff"
    nonisolated static let onlyKey = "silverspot.saves.localOnly"

    /// Local saves for every game that has no switch of its own. On unless turned off.
    @Published var on: Bool { didSet { UserDefaults.standard.set(on, forKey: Self.defaultKey) } }

    init() { on = Self.byDefault }

    nonisolated static var byDefault: Bool { UserDefaults.standard.object(forKey: defaultKey) as? Bool ?? true }

    /// Whether the game (its save key) is backed up when it closes: its own switch when it was turned on, else Local saves,
    /// unless the game's switch was turned off.
    nonisolated static func automatic(_ key: String, explicit: Bool) -> Bool {
        explicit || (byDefault && !strings(offKey).contains(key))
    }

    nonisolated static func setAutomatic(_ key: String, _ on: Bool) {
        var off = strings(offKey)
        if on { off.remove(key) } else { off.insert(key) }
        UserDefaults.standard.set(off.sorted(), forKey: offKey)
    }

    /// A Steam game whose saves stay on this device: Steam Cloud leaves it alone.
    nonisolated static func localOnly(_ appID: Int) -> Bool { strings(onlyKey).contains(String(appID)) }

    nonisolated static func setLocalOnly(_ appID: Int, _ on: Bool) {
        var only = strings(onlyKey)
        if on { only.insert(String(appID)) } else { only.remove(String(appID)) }
        UserDefaults.standard.set(only.sorted(), forKey: onlyKey)
    }

    private nonisolated static func strings(_ key: String) -> Set<String> {
        Set(UserDefaults.standard.stringArray(forKey: key) ?? [])
    }

    // MARK: The game page

    static let whereID = "savebackups.silverspot.where"

    /// The game's Save backups section with Silverspot's rows: the switch reads Local saves when the game has none of its own,
    /// and a Steam game (`appID`) gets the choice between Steam Cloud and this device only.
    static func extend(_ group: BCDGameSettingGroup, appID: Int?, cloudAvailable: Bool) -> BCDGameSettingGroup {
        var group = group
        if let index = group.settings.firstIndex(where: { $0.id == "savebackups.auto" }) {
            group.settings[index].defaultValue = byDefault ? "1" : "0"
        }
        guard let appID, cloudAvailable else { return group }
        let only = localOnly(appID)
        let row = BCDGameSetting(
            id: whereID, title: "Where saves sync",
            kind: .choice([BCDGameChoice(value: "cloud", label: "Steam Cloud and this device"),
                           BCDGameChoice(value: "local", label: "This device only")]),
            value: only ? "local" : "cloud", defaultValue: "cloud",
            note: only ? "Steam Cloud leaves this game alone. Its saves stay on this device, backed up when it closes."
                       : "Steam Cloud keeps the saves in step with your other devices. Silverspot also backs them up here.")
        let at = (group.settings.firstIndex(where: { $0.id == "savebackups.auto" }) ?? -1) + 1
        group.settings.insert(row, at: at)
        return group
    }
}
