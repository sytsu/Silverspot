// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): Settings › JIT's diagnostics card: the method Enable JIT used, its last success and its last failure (brief J1).

import Foundation
import SwiftUI

// ContentView.enableJIT hands each result here (method, success or the failure's words, and this device's TXM gate from
// JITNoDebuggerPool, StikDebug's rule); each is one "[jit] method=... result=..." log line and is kept in UserDefaults for the card.
// Preview-safe (tools/ui-preview.py builds it into the preview app): Foundation and SwiftUI only.
enum SilverspotJITDiagnostics {
    struct Attempt: Codable, Equatable {
        var method: String
        var date: Date
        var ok: Bool
        var reason: String
        var device: String
    }

    static let lastKey = "silverspot.jit.last", okKey = "silverspot.jit.lastSuccess", failKey = "silverspot.jit.lastFailure"

    static func note(method: String, ok: Bool, reason: String, device: String, log: (String) -> Void) {
        let a = Attempt(method: method, date: Date(), ok: ok, reason: reason, device: device)
        save(a, lastKey)
        save(a, ok ? okKey : failKey)
        log("[jit] method=\(method) result=\(ok ? "on" : "failed")" + (ok ? "" : " reason=\(reason)") + " device=\(device)")
    }

    static func load(_ key: String) -> Attempt? {
        guard let data = UserDefaults.standard.data(forKey: key) else { return nil }
        return try? JSONDecoder().decode(Attempt.self, from: data)
    }

    private static func save(_ a: Attempt, _ key: String) {
        if let data = try? JSONEncoder().encode(a) { UserDefaults.standard.set(data, forKey: key) }
    }

    static func when(_ d: Date, now: Date = Date()) -> String {
        let s = Int(now.timeIntervalSince(d))
        if s < 60 { return "just now" }
        if s < 3600 { return "\(s / 60) min ago" }
        if s < 86_400 { return "\(s / 3600) h ago" }
        return BCDFormat.fullDate(d)   // from numbers: no ICU date formatter (check-bcd-game-page.py; udat_open killed BCD)
    }
}

/// Settings › JIT: what the last Enable JIT did.
struct SilverspotJITDiagnosticsCard: View {
    @State private var last = SilverspotJITDiagnostics.load(SilverspotJITDiagnostics.lastKey)
    @State private var success = SilverspotJITDiagnostics.load(SilverspotJITDiagnostics.okKey)
    @State private var failure = SilverspotJITDiagnostics.load(SilverspotJITDiagnostics.failKey)

    var body: some View {
        BCDSectionKit.Card(eyebrow: "Diagnostics", symbol: "stethoscope") {
            if let last {
                BCDSectionKit.Headline(text: last.ok ? "Last Enable JIT worked" : "Last Enable JIT failed",
                                       symbol: last.ok ? "checkmark.circle.fill" : "xmark.octagon.fill",
                                       tone: last.ok ? .good : .bad,
                                       detail: "\(last.method) · \(SilverspotJITDiagnostics.when(last.date))")
            } else {
                BCDSectionKit.Note(text: "No Enable JIT yet on this install.", symbol: "clock")
            }
            if let success {
                BCDSectionKit.Note(text: "Last success: \(success.method), \(SilverspotJITDiagnostics.when(success.date)).",
                                   symbol: "checkmark.circle", tone: .good)
            }
            if let failure {
                BCDSectionKit.Note(text: "Last failure: \(failure.method), \(SilverspotJITDiagnostics.when(failure.date)). \(failure.reason)",
                                   symbol: "exclamationmark.triangle", tone: .warn)
            }
            if let device = (last ?? success ?? failure)?.device, !device.isEmpty {
                BCDSectionKit.Note(text: device, symbol: "iphone")
            }
        }
        .onAppear {
            last = SilverspotJITDiagnostics.load(SilverspotJITDiagnostics.lastKey)
            success = SilverspotJITDiagnostics.load(SilverspotJITDiagnostics.okKey)
            failure = SilverspotJITDiagnostics.load(SilverspotJITDiagnostics.failKey)
        }
    }
}
