// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import SwiftUI

// Silverspot: Offline mode. Games already on the device start without the network: no Steam sign-in round trip, no Steam Cloud check
// or sync before and after a game, no automatic library refresh, Epic games start without Epic's sign-in, and BCD Dock asks
// Valve's client for its offline logon at once instead of trying the network first. Turned on by hand (Settings › Accounts,
// or the Offline button on Home), and on its own while the device has no connection ("When there's no connection", on by
// default). Nothing is deleted or changed: saves stay on the device, and Steam Cloud compares them again once offline mode ends.
//
// Plain values and views (the preview build compiles this file). The engine reads `BCDOfflineMode.manual` / `.automatic` from any
// thread; `DockOffline.offlineMode` (MadeiraDock.swift) adds the network path to them.

enum BCDOfflineMode {
    static let manualKey = "silverspot.offline.manual"
    static let automaticKey = "silverspot.offline.automatic"
    static let changed = Notification.Name("SilverspotOfflineModeChanged")

    /// Turned on by hand.
    static var manual: Bool { UserDefaults.standard.bool(forKey: manualKey) }
    /// Also while the device has no network path (default on).
    static var automatic: Bool { (UserDefaults.standard.object(forKey: automaticKey) as? Bool) ?? true }

    /// The rule: by hand, or automatically with no network path.
    static func effective(manual: Bool, automatic: Bool, networkDown: Bool) -> Bool { manual || (automatic && networkDown) }

    static func set(manual on: Bool) {
        UserDefaults.standard.set(on, forKey: manualKey)
        fputs("[offline-mode] manual=\(on ? 1 : 0)\n", stderr)
        NotificationCenter.default.post(name: changed, object: nil)
    }

    static func set(automatic on: Bool) {
        UserDefaults.standard.set(on, forKey: automaticKey)
        fputs("[offline-mode] automatic=\(on ? 1 : 0)\n", stderr)
        NotificationCenter.default.post(name: changed, object: nil)
    }
}

/// The switches as SwiftUI sees them.
@MainActor final class BCDOfflineModel: ObservableObject {
    static let shared = BCDOfflineModel()
    @Published private(set) var manual = BCDOfflineMode.manual
    @Published private(set) var automatic = BCDOfflineMode.automatic
    private var observer: NSObjectProtocol?

    private init() {
        observer = NotificationCenter.default.addObserver(forName: BCDOfflineMode.changed, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated {
                self?.manual = BCDOfflineMode.manual
                self?.automatic = BCDOfflineMode.automatic
            }
        }
    }

    func setManual(_ on: Bool) { BCDOfflineMode.set(manual: on); manual = on }
    func setAutomatic(_ on: Bool) { BCDOfflineMode.set(automatic: on); automatic = on }
}

/// Settings › Accounts: the offline mode card.
struct BCDOfflineCard: View {
    @ObservedObject private var model = BCDOfflineModel.shared
    let prefix: String

    var body: some View {
        BCDSectionKit.Card(eyebrow: "Offline mode", symbol: "airplane", accent: model.manual) {
            BCDSectionKit.SwitchRow(title: "Play offline", detail: Self.detail, isOn: model.manual, id: prefix + "offline.manual") {
                model.setManual($0)
            }
            Divider().overlay(BCDStyle.stroke)
            BCDSectionKit.SwitchRow(title: "When there's no connection", detail: "Offline mode turns itself on while this device has no network.",
                                    isOn: model.automatic, id: prefix + "offline.automatic") {
                model.setAutomatic($0)
            }
            BCDSectionKit.Note(text: Self.note, symbol: "info.circle")
        }
    }

    static let detail = "Installed games start right away: no Steam sign-in, no Steam Cloud check or sync, no store refresh. Epic games start without Epic's sign-in."
    static let note = "A Steam game started through Silverspot Dock needs one online start on this device first, so Valve's client can sign in offline later. Your saves stay on this device; Steam Cloud compares them again once you're back online."
}

/// The Offline button in the Liquid Glass interface's toolbar: an airplane that turns offline mode on or off.
struct BCDOfflineToolbarButton: View {
    @ObservedObject private var model = BCDOfflineModel.shared

    var body: some View {
        Button { model.setManual(!model.manual) } label: {
            Label(model.manual ? "Offline" : "Online", systemImage: model.manual ? "airplane" : "wifi")
                .labelStyle(.iconOnly)
                .foregroundStyle(model.manual ? BCDStyle.amber : BCDStyle.textSoft)
        }
        .accessibilityLabel(model.manual ? "Offline mode is on. Turn it off" : "Turn offline mode on")
        .accessibilityIdentifier("silverspot.offline.toggle")
    }
}
