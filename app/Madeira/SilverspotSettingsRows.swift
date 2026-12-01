// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-01): Settings rows of Silverspot's own that need nothing of the engine, so the preview build takes them too.

import SwiftUI

/// FEX's translation cache (tools/patch-fex-ios-ircache.py): each translated block is kept in C:\\ProgramData\\Silverspot\\
/// TranslationCache, so a game started again skips translating the code it ran before. SilverspotFastLoad.apply() exports the folder.
enum SilverspotTranslationCache {
    static let key = "silverspot.translationCache"
    static let env = "SILVERSPOT_FEX_IRCACHE"
    static let windowsPath = "C:\\ProgramData\\Silverspot\\TranslationCache"

    /// On unless turned off in Settings › Storage.
    static var on: Bool {
        get { UserDefaults.standard.object(forKey: key) as? Bool ?? true }
        set { UserDefaults.standard.set(newValue, forKey: key) }
    }

    /// A Steam game that finishes downloading is prepared for a fast start (SilverspotPrepare.swift). On unless turned off.
    static let afterDownloadKey = "silverspot.prepare.afterDownload"
    static var afterDownload: Bool {
        get { UserDefaults.standard.object(forKey: afterDownloadKey) as? Bool ?? true }
        set { UserDefaults.standard.set(newValue, forKey: afterDownloadKey) }
    }
}

/// Settings › Storage › Faster starts: the translation cache's switch.
struct SilverspotTranslationCacheRows: View {
    @State private var on = SilverspotTranslationCache.on
    @State private var afterDownload = SilverspotTranslationCache.afterDownload

    var body: some View {
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "translation-cache"), title: "Keep translated game code",
                             note: on ? "A game you have played starts and loads faster next time: Silverspot reuses the code it already translated. From the next start."
                                      : "Every start translates the game's code again. From the next start.",
                             isOn: on) { value in
            SilverspotTranslationCache.on = value
            on = value
        }
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "prepare-after-download"), title: "Prepare a game after it downloads",
                             note: "When a Steam download finishes, Silverspot starts the game once with its sound off and closes it by itself, so its code is translated before you play. You can lock your phone meanwhile. Any game: its page › Faster starts.",
                             isOn: afterDownload) { value in
            SilverspotTranslationCache.afterDownload = value
            afterDownload = value
        }
    }
}
