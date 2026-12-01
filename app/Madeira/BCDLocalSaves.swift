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
    nonisolated static let manualKey = "silverspot.saves.cloudManual"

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

    /// A Steam game whose saves move only when its page says so (Steam Cloud then neither syncs it on its own nor holds Play).
    nonisolated static func manual(_ appID: Int) -> Bool { strings(manualKey).contains(String(appID)) }

    nonisolated static func setManual(_ appID: Int, _ on: Bool) {
        var manual = strings(manualKey)
        if on { manual.insert(String(appID)) } else { manual.remove(String(appID)) }
        UserDefaults.standard.set(manual.sorted(), forKey: manualKey)
    }

    private nonisolated static func strings(_ key: String) -> Set<String> {
        Set(UserDefaults.standard.stringArray(forKey: key) ?? [])
    }

    // MARK: The game page

    static let cloudID = "savebackups.silverspot.cloud"
    static let modeID = "savebackups.silverspot.cloudmode"
    static let upID = "savebackups.silverspot.up"
    static let downID = "savebackups.silverspot.down"

    /// The game's Save backups section with Silverspot's rows: the switch reads Local saves when the game has none of its own,
    /// and a Steam game (`appID`) gets Steam Cloud's three ways: copied automatically or only when chosen (this phone's saves to
    /// Steam Cloud, or Steam Cloud's to this phone), or kept separate (the switch off). `notes`: what the copies last said.
    static func extend(_ group: BCDGameSettingGroup, appID: Int?, cloudAvailable: Bool,
                       notes: [String: String] = [:], busy: Set<String> = []) -> BCDGameSettingGroup {
        var group = group
        if let index = group.settings.firstIndex(where: { $0.id == "savebackups.auto" }) {
            group.settings[index].defaultValue = byDefault ? "1" : "0"
        }
        guard let appID, cloudAvailable else { return group }
        let on = !localOnly(appID), manual = manual(appID)
        var rows = [BCDGameSetting(
            id: cloudID, title: "Sync with Steam Cloud", kind: .toggle, value: on ? "1" : "0", defaultValue: "1",
            note: notes[cloudID] ?? (on ? "On: this phone and Steam Cloud share this game's saves."
                                        : "Off: kept separate. Nothing is copied between this phone and Steam Cloud, either way."),
            heading: "Steam Cloud")]
        if on {
            rows.append(BCDGameSetting(
                id: modeID, title: "When saves are copied",
                kind: .choice([BCDGameChoice(value: "auto", label: "Automatically"),
                               BCDGameChoice(value: "manual", label: "Only when I choose")]),
                value: manual ? "manual" : "auto", defaultValue: "auto",
                note: notes[modeID] ?? (manual
                    ? "Nothing moves on its own and Play never waits for Steam Cloud. Use the two rows below."
                    : "Before Play and after the game, saves changed on one side are copied to the other. When both changed, the game's page asks.")))
            rows.append(BCDGameSetting(
                id: upID, title: "Copy this phone's saves to Steam Cloud", kind: .action,
                note: notes[upID] ?? (busy.contains(upID) ? "Copying to Steam Cloud…" : "This phone's saves replace Steam Cloud's."),
                question: BCDGameQuestion(title: "Replace Steam Cloud's saves?",
                                          message: "This phone's saves of this game go up and replace the copies in Steam Cloud. Saves only in Steam Cloud stay there. The copies replaced are kept in Files › Silverspot › Steam Cloud Backups.",
                                          confirm: "Copy to Steam Cloud", destructive: true)))
            rows.append(BCDGameSetting(
                id: downID, title: "Copy Steam Cloud's saves to this phone", kind: .action,
                note: notes[downID] ?? (busy.contains(downID) ? "Copying to this phone…" : "Steam Cloud's saves replace this phone's."),
                question: BCDGameQuestion(title: "Replace this phone's saves?",
                                          message: "Steam Cloud's saves of this game come down and replace the ones on this phone. Saves only on this phone stay. The files replaced are backed up first, in Files › Silverspot › Steam Cloud Backups.",
                                          confirm: "Copy to this phone", destructive: true)))
        }
        let at = (group.settings.firstIndex(where: { $0.id == "savebackups.auto" }) ?? -1) + 1
        group.settings.insert(contentsOf: rows, at: at)
        return group
    }
}
