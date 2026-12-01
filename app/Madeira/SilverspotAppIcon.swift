// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-01): the app icon in other colours.

import SwiftUI
import UIKit

// The yellow butterfly is the app's own icon; seventeen more are alternate icons in the asset catalog (AppIcon-<Name>.appiconset,
// built in by ASSETCATALOG_COMPILER_INCLUDE_ALL_APPICON_ASSETS), after the colour versions Andy Warhol printed of his Silverspot
// (Endangered Species, 1983): eight single colours and ten prints of mixed colours. Settings › Appearance › App icon picks one.

enum SilverspotAppIcon {
    struct Icon: Identifiable, Hashable {
        /// The alternate icon's name; "" is the app's own icon.
        let id: String
        let label: String
        /// The picture Settings shows (IconPreview-<Name>.imageset).
        var preview: String { "IconPreview-" + (id.isEmpty ? "Yellow" : String(id.dropFirst("AppIcon-".count))) }
    }

    static let colors: [Icon] = [Icon(id: "", label: "Yellow")]
        + ["Blue", "Red", "Green", "Pink", "Orange", "Purple", "Teal"].map { Icon(id: "AppIcon-" + $0, label: $0) }
    static let prints: [Icon] = (1...10).map { Icon(id: "AppIcon-Print\($0)", label: "Print \($0)") }
    static var all: [Icon] { colors + prints }

    @MainActor static var current: String { UIApplication.shared.alternateIconName ?? "" }

    /// Changes the icon; `done` gets nil, or why it could not.
    @MainActor static func set(_ id: String, done: @escaping @MainActor (String?) -> Void) {
        guard UIApplication.shared.supportsAlternateIcons else { done("This device cannot change the app icon."); return }
        guard id != current else { done(nil); return }
        UIApplication.shared.setAlternateIconName(id.isEmpty ? nil : id) { error in
            Task { @MainActor in done(error?.localizedDescription) }
        }
    }
}

/// Settings › Appearance › App icon: the icon in use, the single colours, the prints.
struct SilverspotAppIconRows: View {
    let id: (String) -> String
    @State private var current = ""
    @State private var problem: String?

    var body: some View {
        HStack(spacing: 14) {
            Image(icon(current).preview).resizable().interpolation(.high).frame(width: 60, height: 60)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(icon(current).label).font(BCDStyle.heading(17)).foregroundStyle(BCDStyle.text)
                Text(problem ?? "The icon on your Home Screen").font(BCDStyle.body(13))
                    .foregroundStyle(problem == nil ? BCDStyle.textSoft : BCDStyle.alert)
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 14).padding(.vertical, 10)
        .onAppear { current = SilverspotAppIcon.current }
        row("icon-color", "Single color", SilverspotAppIcon.colors)
        row("icon-print", "Print", SilverspotAppIcon.prints)
    }

    private func icon(_ id: String) -> SilverspotAppIcon.Icon {
        SilverspotAppIcon.all.first { $0.id == id } ?? SilverspotAppIcon.colors[0]
    }

    /// One row per kind; the row whose kind is not in use says so with a dash.
    private func row(_ name: String, _ title: String, _ icons: [SilverspotAppIcon.Icon]) -> some View {
        BCDSettingsValueRow(id: id(name), title: title,
                            choices: icons.map { BCDSettingsChoice(value: $0.id.isEmpty ? "yellow" : $0.id, label: $0.label) },
                            value: icons.contains { $0.id == current } ? (current.isEmpty ? "yellow" : current) : "—") { value in
            let wanted = value == "yellow" ? "" : value
            SilverspotAppIcon.set(wanted) { error in
                problem = error
                if error == nil { current = wanted }
            }
        }
    }
}
