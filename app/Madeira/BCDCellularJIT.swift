// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import SwiftUI

// Silverspot: Enable JIT on cellular data, and offline, without the Shortcuts app.
//
// Built-in JIT and StikDebug reach this device's lockdownd through LocalDevVPN's loopback (JITNetwork.swift). That loopback works on
// Wi-Fi and with no network at all, but not while cellular data carries the traffic. Before, Enable JIT on cellular failed with "Connect
// LocalDevVPN" unless the iOS 27 JIT shortcut was set up to switch cellular data off and on again. Now, without the shortcut, Enable
// JIT (and Play, which enables it first) waits instead: a card says what to switch in Control Center (Cellular Data off, or Airplane
// Mode on; LocalDevVPN connected), the loopback is checked twice a second, and the moment it answers JIT turns on by itself. Once it is
// on (it stays on for this app run), the card says cellular data can go back on. With no network at all nothing has to be switched:
// the loopback answers at once. On by default; Settings › JIT › "JIT on cellular data" (UserDefaults silverspot.jit.cellularWait) turns it off.
//
// Plain values and a view: the preview build compiles this file. JITCoordinator (JITSetup.swift) runs the wait.

struct BCDCellularJITWait: Equatable {
    /// LocalDevVPN's tunnel is up (traffic to its address leaves by it).
    var vpnUp: Bool
    var started: Date
}

enum BCDCellularJITRules {
    static let key = "silverspot.jit.cellularWait"
    /// Seconds Enable JIT waits for the loopback before it goes on and reports the usual LocalDevVPN problem.
    static let window: TimeInterval = 180

    static var enabled: Bool { (UserDefaults.standard.object(forKey: key) as? Bool) ?? true }
    static func set(_ on: Bool) { UserDefaults.standard.set(on, forKey: key) }

    /// Wait only where the wait can help: the loopback did not answer and cellular data is what carries the traffic.
    static func shouldWait(cellularOnly: Bool, enabled: Bool) -> Bool { enabled && cellularOnly }

    /// The steps the card lists, in order.
    static func steps(vpnUp: Bool) -> [String] {
        var list: [String] = []
        if !vpnUp { list.append("Connect LocalDevVPN (it works without a connection).") }
        list.append("Open Control Center and turn off Cellular Data, or turn on Airplane Mode.")
        list.append("Stay here: JIT turns on by itself, then you can turn cellular data back on.")
        return list
    }
}

/// The card over the interface while Enable JIT waits for cellular data to go off, and the note after it worked.
struct BCDCellularJITCard: View {
    let wait: BCDCellularJITWait?
    let restoreHint: Bool
    let cancel: () -> Void
    let connectVPN: () -> Void
    let dismissHint: () -> Void

    var body: some View {
        Group {
            if let wait {
                waiting(wait)
            } else if restoreHint {
                done
            }
        }
        .animation(.spring(duration: 0.35), value: wait)
        .animation(.spring(duration: 0.35), value: restoreHint)
    }

    private func waiting(_ wait: BCDCellularJITWait) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 10) {
                ProgressView().controlSize(.small)
                Text("Turning on JIT over cellular").font(.system(size: 17, weight: .semibold))
                Spacer(minLength: 0)
                TimelineView(.periodic(from: wait.started, by: 1)) { context in
                    let left = max(0, Int(BCDCellularJITRules.window - context.date.timeIntervalSince(wait.started)))
                    Text("\(left / 60):\(String(format: "%02d", left % 60))")
                        .font(.system(size: 13, weight: .medium)).monospacedDigit().foregroundStyle(BCDStyle.textSoft)
                }
            }
            Text("iOS doesn't let LocalDevVPN reach this device while cellular data is on.")
                .font(.system(size: 14)).foregroundStyle(BCDStyle.textSoft)
                .fixedSize(horizontal: false, vertical: true)
            VStack(alignment: .leading, spacing: 6) {
                ForEach(Array(BCDCellularJITRules.steps(vpnUp: wait.vpnUp).enumerated()), id: \.offset) { index, step in
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        Text("\(index + 1)").font(.system(size: 13, weight: .bold)).foregroundStyle(BCDStyle.onAccent)
                            .frame(width: 20, height: 20).background(BCDStyle.violet, in: Circle())
                        Text(step).font(.system(size: 14)).fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
            HStack(spacing: 10) {
                if !wait.vpnUp {
                    Button("Connect LocalDevVPN", action: connectVPN)
                        .font(.system(size: 15, weight: .semibold))
                        .padding(.horizontal, 14).padding(.vertical, 9)
                        .bcdGlass(in: Capsule(), tint: BCDStyle.violet, interactive: true)
                }
                Spacer(minLength: 0)
                Button("Cancel", action: cancel)
                    .font(.system(size: 15, weight: .medium))
                    .padding(.horizontal, 14).padding(.vertical, 9)
                    .bcdGlass(in: Capsule(), interactive: true)
            }
            .buttonStyle(.plain)
        }
        .foregroundStyle(BCDStyle.text)
        .padding(18)
        .frame(maxWidth: 520)
        .bcdGlass(in: RoundedRectangle(cornerRadius: 26, style: .continuous))
        .padding(.horizontal, 16).padding(.top, 8)
        .transition(.move(edge: .top).combined(with: .opacity))
        .accessibilityElement(children: .contain)
    }

    private var done: some View {
        HStack(spacing: 12) {
            Image(systemName: "bolt.fill").font(.system(size: 18, weight: .bold)).foregroundStyle(BCDStyle.mint)
            VStack(alignment: .leading, spacing: 2) {
                Text("JIT is on").font(.system(size: 16, weight: .semibold))
                Text("You can turn Cellular Data back on. JIT stays on until the app closes.")
                    .font(.system(size: 13)).foregroundStyle(BCDStyle.textSoft).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
            Button("OK", action: dismissHint).font(.system(size: 15, weight: .semibold)).buttonStyle(.plain)
                .padding(.horizontal, 14).padding(.vertical, 8)
                .bcdGlass(in: Capsule(), interactive: true)
        }
        .foregroundStyle(BCDStyle.text)
        .padding(14)
        .frame(maxWidth: 520)
        .bcdGlass(in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .padding(.horizontal, 16).padding(.top, 8)
        .transition(.move(edge: .top).combined(with: .opacity))
        .task {
            try? await Task.sleep(nanoseconds: 15_000_000_000)
            dismissHint()
        }
    }
}

/// Settings › JIT: the cellular wait's switch and what offline JIT needs.
struct BCDCellularJITSettingsCard: View {
    let prefix: String
    @State private var on = BCDCellularJITRules.enabled

    var body: some View {
        BCDSectionKit.Card(eyebrow: "Cellular and offline", symbol: "antenna.radiowaves.left.and.right") {
            BCDSectionKit.SwitchRow(title: "JIT on cellular data",
                                    detail: "On cellular data, Enable JIT waits while you turn Cellular Data off (or Airplane Mode on) in Control Center, turns JIT on by itself, then tells you to turn cellular back on. No shortcut needed.",
                                    isOn: on, id: prefix + "cellular") { value in
                BCDCellularJITRules.set(value)
                on = value
            }
            BCDSectionKit.Note(text: "One tap: a Home Screen shortcut that opens silverspot://enable-jit (Shortcuts › Open URLs) turns JIT on, and so can a Shortcuts automation when the app opens.",
                               symbol: "bolt.fill")
            BCDSectionKit.Note(text: "With no connection at all, JIT works as on Wi-Fi: keep LocalDevVPN connected. After the device restarts, the first Enable JIT needs Wi-Fi once (Apple signs the developer disk image, and cellular data has to be off for LocalDevVPN); after that it works on cellular and offline until the next restart.",
                               symbol: "airplane")
        }
    }
}
