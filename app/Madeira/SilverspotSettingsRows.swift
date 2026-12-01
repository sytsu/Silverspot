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
}

/// Settings › Storage › Faster starts: the translation cache's switch.
struct SilverspotTranslationCacheRows: View {
    @State private var on = SilverspotTranslationCache.on

    var body: some View {
        BCDSettingsToggleRow(id: BCDSettingsID.control(.storage, "translation-cache"), title: "Keep translated game code",
                             note: on ? "A game you have played starts and loads faster next time: Silverspot reuses the code it already translated. From the next start."
                                      : "Every start translates the game's code again. From the next start.",
                             isOn: on) { value in
            SilverspotTranslationCache.on = value
            on = value
        }
    }
}
