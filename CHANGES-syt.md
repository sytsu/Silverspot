# syt: changes to BCD

syt is a fork of [BCD](https://github.com/thebcd69/bcd-games) by thebcd69, itself a fork of Madeira.
Includes work from BCD by thebcd69 (https://github.com/thebcd69/bcd-games). This file records the
changes syt makes to BCD Material, as LICENSE-BCD.md (c)(2) asks; the git history has each one in
detail.

## 2026-11-28

### Liquid Glass interface, Apple Music style
- **New:** `app/Madeira/BCDGlass.swift` adds the mini player above the tab bar (the running download
  or the game to continue, with Play), the Search tab with browse tiles and result rows, and
  section headers.
- **Modified:** `BCDFoldable.swift` (`BCDDuoFeatures`): the native interface is the Liquid Glass
  interface on every device, on by default from iOS 26. Settings › Appearance › Interface switches
  between it and Classic.
- **Modified:** `BCDFrontEnd.swift` adds the Search tab with the search role, the floating glass tab
  bar (the foldable iPhone keeps its sidebar), shrinking the tab bar on scroll, the mini player and
  the Offline button.
- **Modified:** `BCDHomeView.swift`: Home is now shelves, with a large Continue card, a glass Play
  capsule and Recently Played with names.
- **Modified:** `BCDComponents.swift`: covers drawn as album art (no glow, smaller corners, a
  quieter edge).
- **Modified:** `BCDLibraryView.swift`: the library pills show only their names.
- **Modified:** `BCDStyle.swift`: SF Pro titles and a quieter backdrop.
- **Modified:** `BCDSettingsAppearance.swift` adds the Interface choice.
- **Modified:** `BCDThemes.json` adds the new default colour profile, Midnight Glass.

### Offline mode
- **New:** `BCDOffline.swift`.
- **Modified:** `MadeiraDock.swift`: `DockOffline.offlineMode` exists, and the offline logon is
  requested at once.
- **Modified:** `SteamOwnedLibrary.swift`: Steam Cloud and the automatic refresh stand aside while
  offline mode is on.
- **Modified:** `BCDEpic/BCDEpicStart.swift`: Epic games start as "Play offline" does.
- **Modified:** `BCDAccounts.swift` adds the Offline mode card.

### JIT on cellular data and offline
- **New:** `BCDCellularJIT.swift`.
- **Modified:** `JITSetup.swift`: Enable JIT waits for cellular data to go off, then carries on by
  itself.
- **Modified:** `ContentView.swift` adds the card.
- **Modified:** `BCDJIT.swift` adds the settings card.

### Files & Mods
- **New:** `BCDFiles.swift` (file browser, text editor, the Files & Mods page), `BCDMods.swift`
  (the mod manager) and `BCDModsLive.swift`.
- **Modified:** `BCDGamePage.swift` adds the Files & Mods row and sheet, and the `modHooks`
  backend call.
- **Modified:** `BCDGamePageLive.swift` adds the game's folder.

### Speed and Renderer
- **New:** `BCDSpeedProfile.swift` and `BCDSpeedProfileLive.swift`: Speed profiles, and the
  Renderer section built from the config catalog.
- **Modified:** `BCDGamePageLive.swift` adds the groups and their settings.

### From Madeira 0.2.0 and more
- New `BCDSetupShareLive.swift`; `BCDGamePage.swift` (Share setup / Import setup rows): a game's settings as a file to send and import.
- `BCDLibraryView.swift`: pinch to zoom the library's cover grid (remembered).
- `SavesAndShortcuts.swift`, `ContentView.swift`: `bcd://enable-jit` turns JIT on from a Home Screen shortcut or an automation.
- `BCDGlass.swift`: the mini player says Offline while offline mode is on.

### Tooling
- **New:** `.github/workflows/syt-preview.yml`, `tools/syt-typecheck.py` and
  `tools/syt-add-sources.py`.
- **Modified:** `tools/ui-preview.py` adds a whole-module build and the engine-bound files.
- **Modified:** `app/BCDPreview/BCDPreviewApp.swift` (via `BCDFrontEnd.swift`): `-BCDTab search`
  opens the Search tab.
