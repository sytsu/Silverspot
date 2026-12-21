# Silverspot: changes to BCD

Silverspot is a fork of [BCD](https://github.com/thebcd69/bcd-games) by thebcd69, itself a fork of Madeira.
Includes work from BCD by thebcd69 (https://github.com/thebcd69/bcd-games). This file records the
changes Silverspot makes to BCD Material, as LICENSE-BCD.md (c)(2) asks; the git history has each one in
detail.

## 2026-11-28

### Native interface (first Apple Music style, then made calmer the same day)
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
- **Modified:** `BCDThemes.json` adds the new default colour profile (now Slate: neutral greys, one blue accent).

### Calmer design pass (anti-slop rules, owner's direction: like Steam's library or Delta)
- `BCDStyle.swift`: flat background, solid accent buttons with a 10 pt corner, quieter cards.
- `BCDComponents.swift`: sentence-case labels, grey placeholders, plain status text, 6 pt cover corners.
- `BCDHomeView.swift`, `BCDGlass.swift`, `BCDLibraryView.swift`, `BCDUpdates.swift`, `BCDGamePage.swift`: no glow, badges or pills; text tabs; a Browse list in Search; See All on shelves.
- `BCDTheme.swift`: the first bundled profile is the default and the fallback.

### Artwork by title
- New `BCDArtworkMatcher.swift` and `BCDArtworkMatcherLive.swift`; `BCDLiveStore.swift` (the rebuild fills artwork; `rebuild` not private).
- `BCDSettingsAppearance.swift`: the Artwork group.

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
- `SavesAndShortcuts.swift`, `ContentView.swift`: `silverspot://enable-jit` turns JIT on from a Home Screen shortcut or an automation.
- `BCDGlass.swift`: the mini player says Offline while offline mode is on.

### Saves and touch
- New `BCDLocalSaves.swift`: Local saves (Settings › Accounts), on by default. Every game's saves are backed up on the
  device when it closes, and a Steam game's page can choose **This device only**, which keeps Steam Cloud away from that
  game. Hooks: `GameSaveAuto.swift`, `BCDGamePageLiveSaves.swift`, `SteamOwnedLibrary.swift` (`localOnly` guards) and
  `BCDAccounts.swift`.
- `ContentView.swift`: touch is the default pointer mode, and a finger acts as on the Steam Deck's screen: the cursor
  jumps to the finger, a press clicks and a drag drags (`deckTouch`).

### Game pictures
- New `BCDCustomArt.swift`: a game's own **banner** and **logo** from Files (beside BCD's cover picture), with Remove.
  Hooks: `BCDGamePage.swift` (`artPicture` screen, `setArt` request), `BCDGamePageLive.swift` (Library rows),
  `BCDArtworkMatcherLive.swift` (applied on every library rebuild).

### Loading
- New `SilverspotFastLoad.swift`, called in `ContentView.swift` before the Wine server starts: BCD's directory-lookup cache
  (`MADEIRA_DIRCACHE`, off in BCD) is on by default. `env.MADEIRA_DIRCACHE = 0` in bcd.cfg turns it off.

### Steam Deck interface
- `SteamDesktop.swift`, `BCDSteamDesktop.swift`: the Steam for Windows session opens in Steam's own Steam Deck interface
  (`-gamepadui`, the gamepad UI SteamOS shows) unless its switch is off; only with BCD's default arguments.
  `tests/host/steam_desktop_checks.swift` checks both.
- `Assets.xcassets`: Silverspot's app icon (a simplified protein) and logo.

### Tooling
- **Replaced:** `README.md` is Silverspot's own (BCD's is linked from it); `tools/silverspot-sync.py` keeps it whole when BCD's changes.
- **New:** `.github/workflows/silverspot-preview.yml`, `tools/silverspot-typecheck.py` and
  `tools/silverspot-add-sources.py`.
- **Modified:** `tools/ui-preview.py` adds a whole-module build and the engine-bound files.
- **Modified:** `app/BCDPreview/BCDPreviewApp.swift` (via `BCDFrontEnd.swift`): `-BCDTab search`
  opens the Search tab.

## 2026-12-04

### Steam only
Silverspot is a Steam app: GOG, Epic Games, itch.io, EA, Amazon Games and the Windows launchers are off and out of sight. BCD's
store code stays in the source; `app/Madeira/SilverspotSteamOnly.swift` (new) turns their engines off at start (`env.BCD_GOG`,
`BCD_EPIC`, `BCD_ITCH`, `BCD_EA`, `BCD_AMAZON` = 0 unless bcd.cfg says otherwise). `tests/host/check-silverspot-steam-only.py` (new).
- **Modified:** `MadeiraApp.swift` (calls it), `BCDAccounts.swift` (Epic's and GOG's cards only while on;
  no itch.io, EA or Amazon cards), `BCDLiveStore.swift` (Steam's account only), `BCDLibraryView.swift` (Steam's chip only),
  `BCDLaunchers.swift` (launchers hidden), `BCDRecommendedCatalogView.swift` (no Epic or GOG chip), `BCDSettingsCore.swift` (Accounts says "Steam"),
  `BCDSettingsSections.swift` and `BCDOffline.swift` (text names Steam alone), `README.md`.
- **Modified:** `.github/workflows/build-ipa.yml` runs `tests/host/check-silverspot-*.py`; `tools/ui-preview.py` builds the file.

### Earlier hooks, logged here (2026-11-29 to 2026-12-03)
- `WineProcessBridge.m`: includes `SilverspotD3D.h` (new) and calls `silverspot_d3d_session_setup` (DXVK and vkd3d-proton on
  KosmicKrisp, per game). `BCDGamePageLive.swift`: the backend rows (`SilverspotBackend.swift`, new) and Prepare's.
- `StorageModel.swift`, `BCDSettingsSections.swift`: the shader cache item. `ContentView.swift`: `SilverspotFastLoad.apply()`.
- `tools/build-xtajit64.sh`, `tools/build-xtajit-wow64.sh`: the translation cache patch (`tools/patch-fex-ios-ircache.py`, new).
- `build/mesa-ios/build-kosmickrisp.sh`, `build-kosmickrisp-bcd.sh`: the `silverspot-kk` series; `tests/host/check-kk-stale-source.py`
  accepts it.
- `.github/workflows/build-ipa.yml`: runner choice, glslang, the Vulkan backend step. `THIRD-PARTY-NOTICES.md` and its copies:
  DXVK and vkd3d-proton.

### Launch timeline (brief L1)
Every start is stamped from Play to "loaded" (5 s of steady frames): environment, JIT pool, Wine server, Wine, Steam sign-in (Dock),
Wine's process, first pipeline, first frame. Counted with it: Metal pipelines and their compile time, translation-cache blocks reused
and new, Direct3D 12 archive hits and misses, bytes read. One `[launch-timeline]` log line and the last 10 starts per game in
Application Support/Silverspot/Timelines. The starting screen names the stage ("Compiling shaders: 1,240"); the game page's Faster
starts section shows the last start. New: `SilverspotLaunchTimeline.swift`, `tools/patch-winemetal-pipeline-count.py`,
`tools/silverspot-timeline.py` (reads the lines of a log), `tests/host/check-silverspot-launch-timeline.py`.
- **Modified:** `BCDSessionRecorderLive.swift` (`winiosPhase` stamps), `BCDSessionLive.swift` (begin; the starting screen's stage
  note), `LogStore.swift` (the counts from log lines, only while a start is open), `.github/workflows/build-ipa.yml` (the patch).

### Backups and cache home (brief L2, S2)
Games, download staging and every cache are kept out of iCloud and computer backups at app start and before each game starts; saves,
the registry and Steam's userdata stay in. DXMT's converted shaders and Metal's pipeline cache move from Library/Caches (which iOS
empties when storage runs low) to Application Support/Silverspot/DXMTCache, moved once from the old place; 64-bit Direct3D 9 to 11
games can use it too (a switch, off until tried on a device). Settings › Storage lists DXMT's cache, each game's shaders with a Clear,
and says what backups keep. OpenGL's cache follows MESA_SHADER_CACHE_DIR (confirmed in `build/win32u-unix/opengl_ios.c`). New:
`SilverspotBackup.swift`, `tools/patch-winemetal-cache-home.py`, `tests/host/check-silverspot-backup.py`.
- **Modified:** `MadeiraApp.swift` (marks at start), `StorageModel.swift` (the DXMT cache item), `BCDSettingsSections.swift` (its words;
  the cache rows), `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (`env.SILVERSPOT_DXMT_CACHE_HOME`,
  `env.SILVERSPOT_DXMT_CACHE_64`, the OpenGL cache note), `.github/workflows/build-ipa.yml` (the patch).

### Silverspot's defaults and the pipeline archive switch (brief S1)
- **New:** `SilverspotDefaults.swift` writes Application Support/Silverspot/defaults.cfg before each start; `build/madeira_cfg.h`
  (**modified**) reads it first, so bcd.cfg and a game's lines win. Settings › Storage › Faster starts › "Keep compiled Direct3D 12
  pipelines" sets `pso-archive = 1` there (off until tried on a device). `tests/host/check-silverspot-defaults.py`,
  `docs/silverspot/shader-caches.md` (where each cache lives; DXMT already has v0.71's caches; how to validate).

### Skip intro videos (brief L3)
A game's rule: its own file (`skip-intro = args:<flags>`, `hide:<path>`, `1`, `0`), else `-novid` for Source and Source 2 games (on
by default), else Silverspot's list by App ID (Unreal Engine 3 games with `-nostartupmovies`, off until the game page turns it on).
Flags go after the game's arguments in MADEIRA_ARGS for a program started directly; hide rules rename files to `*.silverspot-hidden`
and back, at every start. The game page's Faster starts section has the switch where a rule exists. New: `SilverspotSkipIntro.swift`,
`tests/host/check-silverspot-skip-intro.py`. No BCD file changed beyond the workflow's check list.

### Prepare as a continued-processing task (brief L5)
On iOS 26 Prepare is submitted as a `BGContinuedProcessingTask` (`<bundle id>.download.prepare`): the system's progress view shows the time
against the 20-minute cap, the run keeps going with the screen locked, and the system's Cancel (or expiry) stops it as Stop does. A
Prepare after a download in the background is not submitted from the download's task (a game cannot start while Silverspot is in the
background); the notification asks to open Silverspot, as before. New: `SilverspotPrepareTask.swift`.
- `Info.plist` is unchanged: the identifier falls under BCD's `.download.*` (check-steam-library.py permits only it and `.pairing.*`).

### App Intents, Spotlight and quick actions (brief I1)
Shortcuts and Siri get Play Game, Continue Last Game, Prepare Game and Enable JIT (`SilverspotIntents.swift`: a `GameEntity` over the
installed games, an `AppShortcutsProvider`). Spotlight lists installed games with Steam's header picture, and a result opens the game's
page. A long press on the icon shows the last three games played and Enable JIT. Every way in ends in `SilverspotLinks.swift`, which
waits for the library at a cold start; new links `silverspot://play?id=`, `game?id=`, `prepare?id=`, `continue`. All in the app (no
extension). Check: `tests/host/check-silverspot-links.py`.
- **Modified:** `SavesAndShortcuts.swift` (`ShortcutRouter.handle` asks `SilverspotLinks.handle` first), `MadeiraApp.swift`
  (`onContinueUserActivity` for Spotlight), `BCDLiveStore.swift` (`canStart`), `BCDFrontEnd.swift` (both front ends open a game's page
  on `SilverspotOpenGamePage`). `BCDOrientationDelegate` gets its scene configuration from an extension in `SilverspotLinks.swift`.

### Steam download pace (brief D1)
`SilverspotDownloadPace.swift`: bcd.cfg's `env.SILVERSPOT_DOWNLOAD_CONCURRENCY` sets the chunks in flight (unset: 8 as before; 1-32
fixed; `auto` climbs from 8 by 4 while each 4-second step is more than 5% faster, at most 24, and backs off after a slower step or two
server failures). `env.SILVERSPOT_DOWNLOAD_LOW_DATA = 0` and `env.SILVERSPOT_DOWNLOAD_CELLULAR = 0` turn off URLSession's constrained
and expensive access. Each download logs `[steam-download] app= chunks= mb= seconds= mb/s= in-flight= work-s= hosts=host:chunks/median
ms/failures`. Decrypt, decompress and SHA-1 already run on the cooperative pool (one thread per core). Default unchanged until tried on
a device. Check: `tests/host/check-silverspot-download-pace.py`.
- **Modified:** `SwiftSteam/Content/DepotDownloader.swift` (connections per host and the two network flags; the pace in the install
  loop, keeping a slow drive's and a PC's numbers; per-chunk wait, work and failures; the summary line), `MadeiraApp.swift` (hands
  bcd.cfg to the pace), `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (three keys),
  `tests/host/check-steam-library.py` (builds the new file with the downloader).

### Graphics: Automatic (brief G3)
`SilverspotGraphicsAuto.swift`, off until bcd.cfg says `graphics-auto = 1` (catalog key). At each start it picks the game's Direct3D
backend: Silverspot's measured list (empty until device A/B tests), then Direct3D 9 through DXVK as Playport does (Direct3D 10, 11
and 12 keep the default until measured), then, after a start that showed no picture (launch timeline: no first frame), the other
backend; two such starts return the game to the default for good. The choice is written as Silverspot's defaults (`d3d = dxvk`,
`d3d12 = vkd3d`, `vulkan = kosmickrisp`), so bcd.cfg and the game's own lines win. Only with the Vulkan backend and KosmicKrisp.
Memory: Application Support/Silverspot/GraphicsAuto.json. Check: `tests/host/check-silverspot-graphics-auto.py`.
- **Modified:** `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (`graphics-auto`).

### JIT diagnostics and iOS 27 (brief J1)
`SilverspotJITDiagnostics.swift` (preview-safe): each Enable JIT result logs `[jit] method= result= reason= device=` and Settings › JIT
gets a Diagnostics card (last attempt, last success, last failure and why). The debugger-free pool's TXM gate was compared with
StikDebug's iOS 27 rule: Silverspot refuses on every iOS 27 device, stricter than StikDebug (which exempts iPad8,11/12), and safe;
unchanged. The StikJIT framework comes from BCD with each sync. Notes: `docs/silverspot/jit-ios27.md`. Check:
`tests/host/check-silverspot-jit-diagnostics.py`.
- **Modified:** `ContentView.swift` (`enableJIT` hands its result on), `BCDJIT.swift` (the card), `tools/ui-preview.py` (builds the file),
  `README.md` (iOS 27 under JIT).

### Research notes (briefs S4, C2, I2)
`docs/silverspot/metal4-unspecialized.md` (S4: how to count shared shader pairs, go/no-go; not measured, needs a device),
`docs/silverspot/code-maps.md` (C2: the vendored FEX already writes code maps; a map is module hashes plus block offsets, so a
shared map per Steam build is sound once paths are relative; the Windows loader's use of a cache is still a TODO in this tree),
`docs/silverspot/widgets-and-controls.md` (I2: extensions cost free-account App IDs and never load in LiveContainer; I1's App
Shortcuts already reach Control Center through its Shortcut control). No code.

### Startup reads recorded and read ahead (brief L4)
`SilverspotReadAhead.swift`, off until bcd.cfg says `readahead = 1` (catalog key; a game's `readahead = 0` leaves it out). For the first
60 s of a start it samples the files Silverspot's process holds open (Wine runs in-process; `proc_pidinfo` and `F_GETPATH` every
0.25 s) and keeps regular files of 64 KB or more in first-seen order. At the next Play (the tap) a utility thread asks the kernel to
read them ahead with `F_RDADVISE`: at most 128 MB a file, 1 GB in all, stopping under 1.5 GB of free memory. Sampling instead of
`MADEIRA_FILE_TRACE`: the in-process Wine decides its trace switch once per app run, and the trace has no offsets either. Logs
`[readahead]`. Check: `tests/host/check-silverspot-readahead.py`.
- **Modified:** `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (`readahead`).

### Compatibility reports (brief X1)
`SilverspotCompat.swift`, off until bcd.cfg says `compat-reports = 1` (catalog key). After a Steam session of a minute or more it sends
one report to Silverspot's intake: App ID and build, device model, iOS and app versions, a hash of the game's settings file, gameplay
reached (frames for 30 s), average fps and minutes. No account, name, path or log. The game page's Faster starts section shows
"Other players" (this model first) from `GET /v1/compat/<id>`, cached 6 h. Off: nothing sent or fetched. The worker needs a redeploy
(`npx wrangler deploy` in `bcd-logs/worker`). Check: `tests/host/check-silverspot-compat.py` (runs the worker's node tests).
- **Modified:** `bcd-logs/worker/worker.js` and `worker.test.mjs` (`POST /v1/compat`, `GET /v1/compat/<id>`, a 200 MB trim),
  `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (`compat-reports`).

### Getting ready after an iOS update (brief S3, app side)
`SilverspotRewarm.swift`: a stamp of iOS build, app build and Metal device, compared at launch and each start. An iOS or GPU change
marks every game that started before; its game page shows "Getting ready after the update" with Prepare, and its next steady start
clears the mark. `rewarm-after-update = 1` (catalog key, default off) prepares the most recently played marked game by itself, one per
visit. The offline rebuild from pipeline lists is engine work, noted in `docs/silverspot/shader-caches.md`. Check:
`tests/host/check-silverspot-rewarm.py`.
- **Modified:** `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (`rewarm-after-update`).

### DLSS on MetalFX (brief G1)
A game's `dlss-metalfx = 1` (catalog key, default off) turns on Report an NVIDIA GPU for the session and ships its DLSS calls to
MetalFX's temporal scaler through `_nvngx.dll`, new in the build (`tools/build-dxmt-nvngx.sh`): DXMT's own NGX for Direct3D 11
(patched in a copy by `tools/patch-dxmt-nvngx.py`: render scale clamped to the device's limit, `[dlss]` lines, no abort in
GetScratchBufferSize) and Silverspot's Direct3D 12 half (`build/silverspot-nvngx/nvngx_d3d12.cpp`), which records a MetalFX temporal
upscale into madeira-d3d12 (`silverspot_ngx_export.inc`, replayed by `silverspot_ngx_exec.inc`). No temporal scaler: `metalfx-upscale =
fit` as Silverspot's default. A crash with DLSS on writes `dlss-metalfx = 0` into the game's file. `SilverspotDLSS.swift`;
`docs/silverspot/dlss-metalfx.md`. Not tried on a device. Check: `tests/host/check-silverspot-dlss.py`.
- **Modified:** `madeira-d3d12/src/pe/madeira_d3d12.c` (`MC_TSCALE` in `enum mad_ck`, `u.tscale` in `struct mad_cmd`, a
  `mad_cmd_names` case, a replay case, the two `#include`s), `madeira-d3d12/src/pe/d3d12.def` (`MadeiraD3D12TemporalScale`),
  `app/Madeira/Library.swift` (`SilverspotDLSS.sessionEnded()` in `finish`), `.github/workflows/build-ipa.yml` (the `_nvngx.dll` step),
  `.gitignore` (its outputs), `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (`dlss-metalfx`).

### OptiScaler as a per-game download (brief G2)
`SilverspotOptiScaler.swift`: a game's `optiscaler = 1` (catalog key, default off; a row on the game page next to "DLSS on MetalFX")
downloads OptiScaler v0.9.5 once (GPL-3.0; repacked unchanged as `.tar.xz` by `.github/workflows/silverspot-optiscaler.yml` and
published with upstream's source as the prerelease `optiscaler-v0.9.5`; pinned by size and SHA-256) and, at each start, places
`OptiScaler.dll` as `winmm.dll` with an `OptiScaler.ini` handing Direct3D 11 and 12 to DLSS, loads it with `WINEDLLOVERRIDES`, and
turns on DLSS on MetalFX for the session. Refused for online games and games that ship anti-cheat. Placed files are listed beside
them and taken away when the switch is off. A crash turns it off. Not tried on a device. `docs/silverspot/dlss-metalfx.md`. Check:
`tests/host/check-silverspot-optiscaler.py`.
- **Modified:** `app/Madeira/BCDGamePageLive.swift` (the Direct3D group gets `silverspotUpscalerRows`), `build/tools/gen-config-catalog.py`
  and `ConfigCatalog.generated.swift` (`optiscaler`), `.github/workflows/build-ipa.yml` (the check).

### FEX: upstream's faster PMULHRSW, and the 2611.1 rebase deferred (brief C1)
`tools/patch-fex-ios-upstream-pmulhrsw.py`: upstream FEX commit 61d94ac11 ("Potential improvement for *PMULHRSW", FEX-2609) applied at build time
to the pinned FEX (c2c6997): new IR ops `VRSHRN` / `VRSHRNPair` and SMULL + RSHRN #15 for (V)PMULHRSW, two IR ops instead of five
(64-bit) and three instead of nine (128/256-bit), same results. Always on (no new behaviour, only fewer instructions); not measured on a
device. The full rebase onto FEX-2611.1 and its disk cache is not done: BCD's FEX carries about 40 iOS overlays and its own JIT alias
and code-cache changes, and upstream's SMC (179b4423a) and JIT-lock (6734c9ed3, c9c5a75b7) commits do not apply to them; Silverspot's
own translation cache (`patch-fex-ios-ircache.py`) stays. `docs/silverspot/fex-upstream.md`. Check:
`tests/host/check-silverspot-fex-upstream.py`.
Also `tools/patch-fex-ios-upstream-pcmpxstrx.py`: upstream 638329278 (FEX-2609, `tools/fex-upstream/638329278-pcmpxstrx.patch`
without its unit tests) translates PCMPESTRI/M and PCMPISTRI/M inline instead of one helper call each (upstream: about 10x on those
instructions). Behind `env.MADEIRA_FEX_PCMPX_INLINE` (catalog, default off): without it the old translation, kept beside the new one,
is used. Adapted to the pinned FEX in one way: its vector bitwise ops still take an element size. Not tried on a device.
And `tools/patch-fex-ios-upstream-divllu.py`: upstream 9f7913edb + 01b344b44 (FEX-2611, `tools/fex-upstream/divllu-FEX-2611.1.cpp`)
does a 64-bit DIV/IDIV whose dividend needs 128 bits inline (Knuth long division) instead of a helper call (upstream: about 4x on that
path). Behind `env.MADEIRA_FEX_INLINE_DIV` (catalog, default off); without it the helper call as before. Not tried on a device.
- **Modified:** `tools/build-xtajit64.sh` and `tools/build-xtajit-wow64.sh` (run both patches after the translation cache, restore the
  files they touch), `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (`env.MADEIRA_FEX_PCMPX_INLINE`, `env.MADEIRA_FEX_INLINE_DIV`),
  `.github/workflows/build-ipa.yml` (the check).

### BCD's checks kept green (2026-12-04)
Silverspot's hooks changed so BCD's own host checks pass as written: no ICU date formatter in Silverspot's files (`BCDFormat` instead;
udat_open killed BCD on devices), `SilverspotLaunchTimeline.sessionStarted` (BCD's session files may not call `.begin(`),
`hiddenInThisBuild = true` as a literal, `MC_TSCALE` before `MC_DISCARD` (BCD's check wants `MC_WBI` last; nothing indexes the enum),
the Steam-only filters moved out of files BCD's checks compile alone, and the backup list names Steam's install root only.
- **Modified:** `BCDAccounts.swift`, `BCDAccountsLive.swift` (BCD's line back), `BCDLaunchers.swift`, `BCDSessionLive.swift`,
  `BCDRecommendedCatalog.swift` (BCD's line back), `BCDRecommendedCatalogView.swift`, `BCDSettingsCore.swift`, `madeira_d3d12.c`.

### README screenshots from a Steam-only library (2026-12-04)
The README's pictures are taken with the preview's sample library cut to its Steam games (each has Steam's pictures) and Hollow
Knight on the Home hero; the iPad is left out (on iPadOS 26 the preview opens in a window and does not turn). `SILVERSPOT_README=1` (set by `silverspot-preview.yml`) passes `-SilverspotReadme YES`; the preview then
calls `BCDStore.silverspotReadme(now:)`. The preview workflow also commits its screenshots when run by hand. The README gets a
Steam-only feature list, fixed links to this file, and the game page and Downloads shots. A Steam game's root for skip-intro rules is
found by text (`/steamapps/common/<name>`), as macOS rebuilt the path differently from Linux. `silverspot-checks.yml` takes a runner.
- **New:** `app/BCDPreview/SilverspotReadmeData.swift`.
- **Modified:** `app/BCDPreview/BCDPreviewData.swift` (one line), `tools/ui-preview.py` (the launch argument), `.github/workflows/silverspot-preview.yml`, `.github/workflows/silverspot-checks.yml`, `README.md`,
  `app/Madeira/SilverspotSkipIntro.swift`.

### Two BCD checks kept green (2026-12-04)
`tools/patch-winemetal-pipeline-count.py` finds winemetal_unix.c from the working directory, as BCD's patch-winemetal-*.py do, so
check-d3d11-src-fixes.py's chain on a copy no longer writes into the dxmt submodule. Prepare's continued-processing task is
`<bundle id>.download.prepare`, under BCD's `.download.*`: check-steam-library.py permits only that and `.pairing.*` in Info.plist.
- **Modified:** `app/Madeira/Info.plist` (Silverspot's `.prepare.*` line removed), `app/Madeira/SilverspotPrepareTask.swift`,
  `tools/patch-winemetal-pipeline-count.py`.

### The update button in glass (2026-12-04)
In the native interface the toolbar's "Update available" button (a down arrow) stood bare beside the JIT and Library buttons, which
sit in iOS 26's glass. The toolbar keeps it out of its shared glass (BCD's check-bcd-foldable.py pins that line), so the button now
draws its own 44-point glass circle on iOS 26 (`SilverspotToolbarGlass`); before iOS 26 nothing changes.
- **Modified:** `app/Madeira/BCDUpdates.swift` (the native branch of `BCDUpdateChip`, Silverspot's own).

## 2026-12-06

### The engine classifier (roadmap E1)
Each game's folder is classified by engine family and version from signatures (file and folder names, a pack or data file's header,
version resources, a runtimeconfig), never a list of titles, along with the open-source libraries in it. In the background when a
game page opens or a game starts and its program changed; kept per game, logged as `[engine]` and shown in the game page's Faster
starts section. On by default (it only reads files). See `docs/silverspot/engine-classifier.md`.
- **New:** `app/Madeira/SilverspotEngine.swift`, `app/Madeira/SilverspotEngineLive.swift`, `tests/host/check-silverspot-engine.py`,
  `docs/silverspot/engine-classifier.md`.
- **Modified (BCD, small hooks):** `app/Madeira.xcodeproj/project.pbxproj` (two files), `.github/workflows/build-ipa.yml` (the check).
- **Modified (Silverspot's):** `app/Madeira/SilverspotPrepare.swift` (the row), `app/Madeira/SilverspotDefaults.swift` (the look at a start).


### The native C runtime lane (roadmap N1)
`crt = builtin` (in a game's settings or in `bcd.cfg`), or `experimental-speed = 1`, gives a 64-bit game Wine's ARM64EC C runtime,
run natively, in place of Microsoft's x64 one. It uses BCD's existing `MADEIRA_WINE_VCRT` switch. A start on it that crashes, or that
ends before its first frame, falls back to Microsoft's runtime until the game page's Try again. Off by default. Not tried on a device.
See `docs/silverspot/crt-lane.md`.
- **New:** `app/Madeira/SilverspotCRTLane.swift`, `tests/host/check-silverspot-crt-lane.py`, `docs/silverspot/crt-lane.md`.
- **Modified (BCD, small hooks):** `app/Madeira/ContentView.swift` (one line after the game's own switches),
  `app/Madeira/Library.swift` (the session end tells the lane), `app/Madeira.xcodeproj/project.pbxproj` (one file),
  `build/tools/gen-config-catalog.py` and `app/Madeira/ConfigCatalog.generated.swift` (`crt`), `.github/workflows/build-ipa.yml` (the check).
- **Modified (Silverspot's):** `app/Madeira/SilverspotEngineLive.swift` (the family by program), `app/Madeira/SilverspotPrepare.swift`
  (the row).

### Native builds of open-source middleware (roadmap N2)
ARM64EC builds of SDL2, OpenAL Soft, FAudio and zlib. When a session allows it (`env.MADEIRA_DLL_COMPAT = 1`, or
`experimental-speed = 1`), the wineserver maps one in place of a game's x64 copy if the build covers that copy: same name in its export
directory, same major version and no newer, every export. The game's files are not changed. Off by default. Not tried on a device.
See `docs/silverspot/middleware.md`.
- **New:** `build/arm64ec-middleware/build.sh`, `build/wineserver/dll_compat.c`, `tests/host/check-silverspot-dll-compat.py`,
  `docs/silverspot/middleware.md`.
- **Modified (BCD, small hooks):** `build/wineserver/mapping_ios.c` (one call after luajit_compat.c's), `build/wineserver/build.sh`
  (the object, both lists), `.github/workflows/build-ipa.yml` (build, check and cache), `build/tools/gen-config-catalog.py` and
  `app/Madeira/ConfigCatalog.generated.swift` (`env.MADEIRA_DLL_COMPAT`), `.gitignore` (the build's outputs).
- **Modified (Silverspot's):** `app/Madeira/SilverspotDefaults.swift` (experimental-speed allows it).

### LÖVE on native ARM64EC: spike (roadmap N7, LÖVE lane)
A write-up only: upstream LuaJIT has no ARM64EC support, so the LÖVE cluster (love.dll, lua51.dll, SDL2, OpenAL) cannot run natively
yet. It records what was checked, what is ready (E1, N2) and the order of work. See `docs/silverspot/love-native.md`.
- **New:** `docs/silverspot/love-native.md`.

## 2026-12-12

### The native interface in Liquid Glass
The owner's new direction: modern, Liquid Glass, like an app Apple wrote. In the native interface, Play, the second buttons, the game
page's action chips and the Library's filters are capsules of Liquid Glass (tinted for the one action that matters); cards, covers
and the Continue card take iOS 26's larger continuous corners; Home has its own heading with the date; a shelf's title with a chevron
is the way to everything. Symbols in lists stay one quiet colour (coloured tiles were tried and taken out: the owner wants no
coloured icons). Before iOS 26, and with Reduce
Transparency or Increase Contrast, the capsules are filled flat. BCD's classic interface and Edition are unchanged. Photographed in
CI; not tried on a device.
- **New:** `tests/host/check-silverspot-glass.py`, `docs/silverspot/liquid-glass.md`.
- **Modified (BCD's):** `app/Madeira/BCDGlass.swift` (`BCDGlassMetrics`, `BCDGlassCapsule`, `BCDGlassPageHeading`, the shelf
  header), `BCDStyle.swift` (the two button styles and `bcdCard` in the native
  interface), `BCDHomeView.swift`, `BCDFrontEnd.swift` (Home's bar has no title), `BCDLibraryView.swift`, `BCDGamePage.swift`,
  `BCDComponents.swift`, `.github/workflows/build-ipa.yml` (the check).

### The starting screen says about how long is left
From a game's second start on, the starting screen's note ends with "about 12 s left", counted from the last start that reached its
first picture; a start clearly slower than that says so. Nothing is shown at a first start.
- **Changed:** `app/Madeira/SilverspotLaunchTimeline.swift` (`leftWords`, `stageLine`, `stageWords`),
  `tests/host/check-silverspot-launch-timeline.py`, `docs/silverspot/next-speed.md`.

### Startup files are read ahead by default, and before Play is tapped
Read-ahead (2026-12-04) was off unless `readahead = 1`. It is now on with `fast-starts`, and a game's recorded startup files are
also read ahead when its page opens and when Silverspot comes to the front with a game to continue, so they are in memory before
the tap. `docs/silverspot/next-speed.md` holds the plan for the next speed work (a second game without a restart, a warm session,
kept code placed ahead, shared block maps). Not tried on a device.
- **New:** `docs/silverspot/next-speed.md`.
- **Changed:** `app/Madeira/SilverspotReadAhead.swift` (`enabled`, `shouldWarm`, `warm`, `warmContinue`), `SilverspotLinks.swift`,
  `SilverspotPrepare.swift`, `SilverspotLaunchTimeline.swift` (a comment), `build/tools/gen-config-catalog.py` and the generated
  catalog (`readahead` on by default), `tests/host/check-silverspot-readahead.py`, `docs/silverspot/fast-starts.md`.

### A game no longer starts by itself
A game could start although nobody tapped it in this run of Silverspot: after a Steam download ended (Prepare after a download was on
by default and started the game 3 s later, or at the next opening within a day), after Play was tapped while a restart was needed
and Silverspot opened again within 5 minutes, and when Prepare's list or a measurement was left from a run up to 6 hours earlier.
Now a saved start goes on by itself only right after the player's "Close Silverspot" on the restart question; everything else asks
first, and "Not now" drops it. Not tried on a device.
- **Changed:** `app/Madeira/SilverspotRelaunch.swift` (`agreed`, `atLaunch`, `noteAgreed`, `confirm`; `resumeAtLaunch` asks),
  `app/Madeira/SilverspotPrepare.swift` (a finished download asks "Prepare … now?"; the list asks "Go on preparing …?"),
  `app/Madeira/SilverspotABTest.swift` (asks "Go on measuring …?"), `app/Madeira/SilverspotSettingsRows.swift` (the row is now
  "Offer to prepare a game after it downloads"), `tests/host/check-silverspot-relaunch.py`, `docs/silverspot/relaunch.md`.
- **Modified (BCD's):** `app/Madeira/ContentView.swift` and `app/Madeira/BCDLiveStore.swift`: the restart question's "Close
  Silverspot" notes the agreement (one line each).

## 2026-12-11

### The ARM64EC middleware builds with CMake 4
The first whole IPA build (v0.1.1000.59) shipped without the native SDL2, OpenAL Soft, FAudio and zlib DLLs: their build step is
allowed to fail, and it did, at FAudio 24.11, whose `cmake_minimum_required(VERSION 2.8.12)` CMake 4 on GitHub's Mac refuses
("Compatibility with CMake < 3.5 has been removed"). zlib, SDL2 and OpenAL Soft had built; the script stops at the first failure and
writes no manifest, so none shipped. Every configure now passes `-DCMAKE_POLICY_VERSION_MINIMUM=3.5`, CMake's own way through.
Tried on Linux with CMake 4.5.1 against FAudio 24.11: the configure fails without the flag and passes with it. The ARM64EC build
itself only runs on the build's Mac.
- **Changed (Silverspot's):** `build/arm64ec-middleware/build.sh`, `tests/host/check-silverspot-dll-compat.py`,
  `docs/silverspot/middleware.md`.

### The pipeline rebuild and the shader scavenger go in front of BCD's late-store helper
The first IPA build that got past dxmt-ios (GitHub's Mac, 2026-12-11) stopped at step 764 of 960, BCD's
`check-render-pass-traffic.py`: it cuts the patched `winemetal_unix.c` from BCD's late render-pass store helper to `_madeira_ctl`
and compiles that cut as plain C, and Silverspot's two patches had put their Objective-C (the pipeline rebuild with the pair count,
and the shader scavenger) right in front of `_madeira_ctl`, inside the cut. Both now put their code in front of BCD's helper when
it is in the file, and in front of `_madeira_ctl` as before when it is not. The code itself is unchanged. Found only on the real
build, because the check runs on the fully patched tree; a run of the workflow's patch steps and its later checks on Linux now
shows no other check that the patched tree breaks, with the limit that 27 of those checks need a Mac and could not be judged there.
- **Changed (Silverspot's):** `tools/patch-winemetal-pso-manifest.py`, `tools/patch-winemetal-shader-scavenge.py`,
  `tests/host/check-silverspot-pso-manifest.py`, `tests/host/check-silverspot-shader-scavenge.py`,
  `docs/silverspot/pipeline-manifest.md`, `docs/silverspot/shader-scavenger.md`.

### DXMT: one upstream fix left out again (it did not compile for iOS)
The first IPA build that got as far as dxmt-ios (GitHub's Mac, 2026-12-11, step 630 of 955) stopped on `winemetal_unix.c`: upstream
DXMT 5c6ca00, taken on 2026-12-08, copies `pixel_formats` into the native pixel-shader compile arguments, and the pinned DXMT's
`SM50_SHADER_PSO_PIXEL_SHADER_DATA` has no such member (upstream added it after the fork's base). Without the member there is nothing
for the WoW64 conversion to lose, so the fix is left out; thirty-one upstream fixes remain. The host check compares text and could
not see a compile error; it now refuses any hunk that brings `pixel_formats` in while the native struct lacks it.
- **Changed (Silverspot's):** `tools/patch-dxmt-upstream-081.py`, `tests/host/check-silverspot-dxmt-upstream.py`,
  `docs/silverspot/dxmt-upstream.md`.

### A self-hosted build starts from clean submodule trees
The second full build on the owner's Mac stopped in its sixth minute with "No space left on device": the checkout cleans the
repository but not what the last build left inside the submodules, so `check-silverspot-wine-game-fixes.py`, which copies `wine/`
whole into a temporary folder, copied `wine/build-native` too and filled the system volume. On a self-hosted runner only, a step
after the checkout now runs `git reset --hard` and `git clean -ffdx` in every submodule. GitHub's runners are not touched. A first
version also pointed `TMPDIR` at the runner's drive; that was taken out again, because with temporary files on an external drive
BCD's content engine check no longer saw its folder as "on the device" and failed. Temporary files so still need room on the
system volume (a few GB).
- **Modified:** `.github/workflows/build-ipa.yml`.

### BCD's frame interpolation check gives a slow Mac's first model load one more run
On the owner's 8 GB MacBook Air the IPA build stopped at `check-kk-vt-interp.py`: its first run makes 100 frames in about 4.5 s,
VideoToolbox's first load of the model took 4.7 s there, so the session got ready after the frames and no picture was made (the
later runs of the same check, with the model already loaded, passed). The check now repeats that one run when the session reported
a load of 2 s or more and no picture was made; every assertion on the run is as before. Seen on that Mac only; GitHub's Macs load
the model in time.
- **Modified (BCD's):** `tests/host/check-kk-vt-interp.py`.

## 2026-12-10

### The IPA build runs in a private build copy, on the owner's own Mac
GitHub's free Apple Silicon Macs were out of capacity (the build's job was dropped unstarted, twice), so the owner's Mac became a
self-hosted runner of a private copy of this repository. `build-ipa.yml` was tied to the repository's name: the job and four of
Silverspot's build steps ran only in `sytsu/Silverspot`, and anywhere else the build wanted BCD's private bucket. A copy that sets
the repository variable `SILVERSPOT_BUILD_COPY = 1` now builds the same IPA and leaves it in `build-out/` (no release from there,
no bucket); the copy needs its own `silverspot-vulkan-pe` draft release for DXVK and vkd3d-proton. The runner choice gained
`self-hosted`, and "Select newest Xcode" runs only on GitHub's runners (a self-hosted Mac keeps the Xcode its owner selected; the
step's `sudo` would ask for a password there). Not tried before today's build.
- **Modified:** `.github/workflows/build-ipa.yml`.

### BCD's host checks pass on Silverspot again (they stop the IPA build)
`build-ipa.yml` runs every host check in turn and stops at the first that fails, and twelve of BCD's checks failed on Silverspot
alone: they compile BCD's Swift files with stand-ins and Silverspot's hooks in those files had none, they start DXMT's patch chain
from a base without the pipeline archive, or they assert BCD's own words. The "Silverspot checks" workflow shows such failures only
in its logs (it always ends green), so they went unseen. Now: `patch-winemetal-pso-manifest.py` leaves a `winemetal_unix.c` without
a pipeline archive alone (it still refuses a file that has one and lacks an anchor); the HUD reads the panel's rate in one place
(`BCDHUDLive.panelHz`); the checks got stand-ins for `SilverspotArm64Build`, `SilverspotPrepare`, `SilverspotFramePacing` and
`SilverspotAOT`, accept the meter shared through `SilverspotGPUMeter`, and expect the app's name in the JIT notice.
- **Modified:** `tools/patch-winemetal-pso-manifest.py`.
- **Modified (BCD's):** `app/Madeira/BCDHUDLive.swift`, `tests/host/check-bcd-hud.py`, `check-d11-query-park.py`,
  `check-frontend.py`, `check-jit-pool-wait.py`, `check-steam-dlc.py`, `check-steam-games.py`, `check-steam-language.py`,
  `check-steam-library.py`.

### Faster starts for every game, on by default
Kept ARM64 code (roadmap C3/C4a), Prepare's ahead-of-time stage (C4b) with its code maps (C4c), the cache file kept across app
updates, the cache's size limit, DXMT's 64-bit shader cache, Direct3D 12 pipeline archives with their manifest (S1, S6) and the
shader scavenger (S7) waited behind `experimental-speed = 1` for a device pass. The owner asked for them on for every game. They are
on now unless `fast-starts = 0` (Settings › Storage › Faster starts › Faster starts for every game), and two checks on the player's
own device stand in for the pass. Kept code checks itself: `SILVERSPOT_FEX_NATIVECACHE=auto` translates kept blocks again and
compares them until 256 came out the same for that game, places kept code from then on (in the same start), and still compares one
block in 32; one block that differs turns kept code off for that game. A start that crashes or ends before its first frame makes
the game's next starts plain, until its page's "Try faster starts again"; a plain start that goes wrong too clears that. So a
prepared 64-bit game runs on kept code from its first start, and any other game from its second. Also: a game's processes no
longer write over each other's records in the cache file; a record of other guest code under the same key (code unpacked in memory)
is replaced instead of refused at every start; and code packed or encrypted on disk (Steam's DRM wrapper, UPX) is left out of the
ahead-of-time stage, told by its entropy. The lanes and frame pacing stay behind `experimental-speed`. Not tried on a device:
`docs/silverspot/fast-starts.md`.
- **Added:** `app/Madeira/SilverspotFastStart.swift`, `tests/host/check-silverspot-fast-starts.py`, `docs/silverspot/fast-starts.md`.
- **Modified:** `build/fex-ircache/SilverspotIRCache.cpp` (auto, the check files, appends after other processes', replaced records),
  `build/silverspot-aot/SilverspotStaticMap.cpp`/`.h`, `silverspot-aot.cpp`, `tools/silverspot-static-map.cpp` (packed code),
  `SilverspotSettingsRows.swift`, `SilverspotFastLoad.swift`, `SilverspotDefaults.swift`, `SilverspotAOT.swift`,
  `SilverspotPipelineRebuild.swift`, `SilverspotShaderScavenge.swift`, `SilverspotCacheAge.swift`, `SilverspotPrepare.swift`,
  `build/tools/gen-config-catalog.py`, the Xcode project, `build-ipa.yml`, five host checks.
- **Modified (BCD's):** `app/Madeira/Library.swift` (the session's end reaches `SilverspotFastStart`).

## 2026-12-09

### Wine: thirteen upstream fixes for win32u (tenth batch)
win32u, the unix side of user32 and gdi32, is built for iOS, so every game gets these. `tools/patch-wine-upstream-win32u-fixes.py`
applies seven upstream commits (11.5 to 12.0-rc1, no Wine-Bug line) to the tree before win32u-unix is compiled: an
`UpdateLayeredWindow` deadlock, window-icon bitmaps that iOS's driver never deleted (each `WM_SETICON` leaked GDI handles), halftone
stretching in fixed point instead of floats (upstream: 18% faster; floats cost more under the emulator), menu checkmark handles, the US
keyboard table, locale lookup and the WGL renderer version. Six more go into BCD's iOS copies: a deadlock between registering and
unregistering a window class on two threads, a user lock left held by `NtUserGetClassInfoEx` (later window calls hang), an atom-name
buffer, `WM_PRINT` of child windows, the icon fix's other half and the GPU's `VendorId`/`DeviceId` as DWORDs. Verbatim, no switch.
Compiled here as win32u's unix side for x86-64 without a warning; the iOS build in CI is the real compile. Not tried on a device.
- **Added:** `tools/patch-wine-upstream-win32u-fixes.py`, `tests/host/check-silverspot-wine-win32u-fixes.py`.
- **Modified (BCD's):** `build/win32u-unix/class_ios.c`, `build/win32u-unix/defwnd_ios.c`, `build/win32u-unix/sysparams_ios.c`.
- **Modified:** `.github/workflows/build-ipa.yml` (the step, the put-back, the check), `docs/silverspot/wine-upstream.md`.

### Wine: nineteen upstream fixes for the C and C++ runtimes (ninth batch)
`tools/patch-wine-upstream-crt-fixes.py` takes 19 upstream Wine commits from 11.5 to 12.0-rc1 without a Wine-Bug line for msvcrt's
sources (msvcrt, msvcr80 to msvcr120, ucrtbase) and msvcp90's (msvcp60 to msvcp140), 103 hunks, verbatim, no switch. Seven exports
that were stubs work now (`_vwprintf_l`, `_wprintf_l`, `_aligned_recalloc`, `_aligned_offset_recalloc`, the complex hyperbolic
helpers, `_Ctraits<>::_Isinf`, `GetNextAsyncId`), so a program that calls one no longer crashes on it. `ctime_s` takes a zero time
and returns `EINVAL` for a negative one instead of ending the program; the UCRT's `tmpnam()` names are full paths in the temporary
folder; `strftime` takes `%O`; a child inherits a descriptor's EOF state; `_commit` sets `errno`. The i386 farm gets all of it, the
arm64ec msvcp60 to msvcp120 the C++ part. Left out: the commit that makes every default `abort()` raise a fast-fail exception. Built
here for i386 (thirteen DLLs) and msvcp90's files for arm64ec without a warning. Not tried on a device.
- **Added:** `tools/patch-wine-upstream-crt-fixes.py`, `tests/host/check-silverspot-wine-crt-fixes.py`.
- **Modified:** `.github/workflows/build-ipa.yml` (the step, both put-backs, the check; the eighth batch's comment says twenty-four),
  `docs/silverspot/wine-upstream.md`.

### DXMT: two more upstream shader-converter fixes (a tessellation crash, firstbit_shi)
`tools/patch-dxmt-upstream-081.py` takes three more upstream airconv commits, ported against the patched tree: ce001df lets a hull
shader index the input patch with its output control point ID. The converter returned an uninitialised index there and crashed while
compiling the tessellation pipeline (upstream: S.T.A.L.K.E.R.: Call of Pripyat's R4 renderer crashed before its first frame).
ffd907f and d1c926c make `firstbit_shi` of a negative integer count from the most significant bit, for vectors too. Every game's
shader converter gets them; shaders already in a cache keep their old code until it is cleared. Code verbatim, no switch. Applied here
to the whole patched chain and built with the host converter (`tools/host-airconv.sh`): a test hull shader that reads
`v[vOutputControlPointID]` stopped the converter before (its assertion; a release build reads an uninitialised index) and compiles
after, and an `int4` `firstbithigh` now counts leading bits. Not tried on a device.
- **Modified:** `tools/patch-dxmt-upstream-081.py`, `tests/host/check-silverspot-dxmt-upstream.py`, `docs/silverspot/dxmt-upstream.md`.

### Wine: twenty-four upstream fixes for media, devices, time zones, LDAP, .NET's loader and the thread pool
An eighth batch, `tools/patch-wine-upstream-misc-fixes.py`: upstream commits from 11.5 to 12.0-rc1 without a Wine-Bug line. Among them:
Media Foundation's source reader no longer ends a video early or drains only one sample when a second transform is in the chain, and
no longer hands out an uninitialised buffer after a failed surface lock; MIDI streams are freed the right way; cfgmgr32 catches invalid
notification handles; time zone years out of range are clamped; LDAP no longer overflows a buffer, frees twice or frees a static
buffer; an idle thread-pool worker waits 60 seconds before it exits instead of 5, as Windows roughly does (upstream: a Denuvo crash in
Dead Cells when a worker exited; bursts of pool work also start fewer threads under the emulator). Code verbatim, no switch. 32-bit programs get all of it; the arm64ec avifil32 that the extra-DLL step builds gets its fix too.
Built here for i386 without a warning. Not tried on a device.
- **New:** `tools/patch-wine-upstream-misc-fixes.py`, `tests/host/check-silverspot-wine-misc-fixes.py`.
- **Modified:** `docs/silverspot/wine-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step, both put-backs, the check).

### Wine: eighty-one upstream fixes for text, 2D graphics, windows and controls
A seventh batch, `tools/patch-wine-upstream-graphics-fixes.py`: upstream commits from 11.5 to 12.0-rc1 without a Wine-Bug line for
DirectWrite, GDI+, Direct2D, GDI and Uniscribe, user32's and comctl32's controls, comdlg32, uxtheme, wined3d's OpenGL path, DirectDraw,
dbghelp, DirectSound capture, rpcrt4, sechost, hidclass and windowscodecs. Among them: Uniscribe no longer writes past its glyph
buffer; DirectWrite checks font file offsets correctly and no longer uses freed memory when a layout fails; GDI+ and Direct2D gain
missing NULL checks, an integer overflow check and fixes for leaks and use-after-frees on error paths; the DDS decoder checks for an
integer overflow; wined3d keeps its command stream queue fields on separate cache lines. Code verbatim, no switch. 32-bit programs get
all of it; the arm64ec gdiplus, d2d1 and ddraw that the extra-DLL step builds get their fixes too. Built here for i386 and, for the
extras' files, compiled for arm64ec, without a new warning. Not tried on a device.
- **New:** `tools/patch-wine-upstream-graphics-fixes.py`, `tests/host/check-silverspot-wine-graphics-fixes.py`.
- **Modified:** `docs/silverspot/wine-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step, both put-backs, the check).

### Wine: forty-two upstream fixes for scripting, installers, WMI and 16-bit programs
A sixth batch, `tools/patch-wine-upstream-app-fixes.py`: upstream commits from 11.5 to 11.22 with a Wine-Bug line for the DLLs the
game-fixes list left out. Among them: an exception of any kind in an MSI custom action DLL is caught and the install goes on; installer
combo boxes show their values; VBScript gets `GetRef`, compares a string with a number as Windows does and parses several If/Else and
call forms it rejected; WMI reports more processor and service properties and the SecurityCenter2 namespace; 16-bit programs keep their
discardable resources. Code verbatim, no switch; two pairs go in as units. 32-bit programs get all of it; the arm64ec msi, msxml3,
wbemprox and hnetcfg DLLs that the extra-DLL step builds get their fixes too. Built here for i386 and, for the extras' files, compiled
for arm64ec, without a compiler warning. Not tried on a device.
- **New:** `tools/patch-wine-upstream-app-fixes.py`, `tests/host/check-silverspot-wine-app-fixes.py`.
- **Modified:** `docs/silverspot/wine-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step, both put-backs, the check).

### Wine: forty-one upstream fixes for networking, TLS and crypto, OLE automation and kernelbase
A fifth batch, `tools/patch-wine-upstream-system-fixes.py`: upstream commits since 11.4 for winhttp, wininet, urlmon, iphlpapi, dnsapi,
crypt32, rsaenh, ncrypt, secur32 and msv1_0, sechost, ole32, oleaut32, shell32 and kernelbase without a Wine-Bug line. Among them:
iphlpapi no longer reads past its table on a machine with no network interface; winhttp no longer writes past a buffer or leaves a
redirect's URL unterminated, and reports no data for an empty response; schannel reports the right missing size for an incomplete TLS
record and no longer leaks on two error paths; `OutputDebugStringW(NULL)` no longer crashes; several oleaut32 conversions and formats
give the right result. Code verbatim, no switch; one pair goes in as a unit. 32-bit games and launchers get it (the i386 farm); the 64-bit
DLLs stay the committed ones. Built here for i386 without a warning. Thirty-five more were tried or reviewed and left out. Not tried on
a device.
- **New:** `tools/patch-wine-upstream-system-fixes.py`, `tests/host/check-silverspot-wine-system-fixes.py`.
- **Modified:** `docs/silverspot/wine-upstream.md`; `tests/host/check-silverspot-wine-runtime-fixes.py` (skips its Wine part on a
  sparse checkout without `libs/`).
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step, the put-back, the check).

### Wine: twenty-nine upstream fixes for the C and C++ runtimes and the Direct3D helpers
A fourth batch, `tools/patch-wine-upstream-runtime-fixes.py`: upstream commits since 11.4 for msvcrt, ucrtbase, the C++ runtime, d3dx9,
d3dx10, d3dx11, d3dcompiler, d3d10 and DirectInput without a Wine-Bug line. Among them: `fscanf` on a NULL file and C++ stream
operators on a stream with no buffer no longer crash; d3dx9 no longer writes past a vertex declaration or uses a freed name when an .x
file fails to load; `rint` follows the program's rounding mode; DXT2/DXT4 and sRGB textures load correctly in d3dx9. Code verbatim, no
switch; two groups of commits go in as units. 32-bit games get all of it; the arm64ec d3dx, d3dcompiler, d3d10 and msvcp DLLs that the
extra-DLL step builds get the Direct3D helper and C++ runtime fixes too. Built here for i386 and, for the extras' files, compiled for
arm64ec, without a warning. Ten more were tried and left out. Not tried on a device.
- **New:** `tools/patch-wine-upstream-runtime-fixes.py`, `tests/host/check-silverspot-wine-runtime-fixes.py`.
- **Modified:** `docs/silverspot/wine-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step, both put-backs, the check).

### Wine: twenty-two upstream fixes for audio, video and input DLLs (32-bit games)
A third batch of upstream Wine fixes, `tools/patch-wine-upstream-media-fixes.py`: commits since 11.4 for Media Foundation, DirectShow,
winegstreamer, XInput, winmm's joysticks, mmdevapi and DirectMusic that carry no Wine-Bug line. Among them: XInput no longer waits
forever when a controller's read cannot be cancelled and finds an open controller in its own slot; a joystick is no longer listed twice;
the source reader no longer reads past its streams or leaks a command per read; a collection insert no longer writes past its end; a
filter graph no longer leaks an event handle. Hunks rebuilt against the tree after the first two batches, code verbatim, no switch. The
files reach the i386 farm and are put back after it. The touched DLLs built here for i386 without a warning. Ten more were tried and
left out. Not tried on a device.
- **New:** `tools/patch-wine-upstream-media-fixes.py`, `tests/host/check-silverspot-wine-media-fixes.py`.
- **Modified:** `docs/silverspot/wine-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step, the put-back after the i386 farm, the check).

### Wine: XAudio2's failed source voice no longer leaves a lock held
Upstream Wine b68ea3b878 (Wine 11.16): when FAudio could not create a source voice (an xWMA voice, say), `CreateSourceVoice` released
the engine's lock, which it had already released, and kept the voice's own lock, so the audio thread could hang later. It goes into
`tools/patch-wine-upstream-fixes.py` (17 commits, 30 hunks now), verbatim. The i386 farm's XAudio2 DLLs and the arm64ec xaudio2_0 to
_9 that the extra-DLL step builds get it; `xaudio_dll.c` is put back after that step, as d3dx9's files are. Not tried on a device.
- **Modified:** `tools/patch-wine-upstream-fixes.py`, `tests/host/check-silverspot-wine-fixes.py`, `docs/silverspot/wine-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (a comment and the put-back after the extra-DLL step).

### Wine's bundled FAudio, libpng, libtiff, zlib, mpg123 and Little CMS at upstream's newer releases
Wine builds these six libraries from its own `libs/` into its Windows modules. The pin has wine-11.4's; upstream Wine imported FAudio
26.10 (XAudio2, X3DAudio and XACT: most DirectX 9 to 11 games' sound), libpng 1.6.59, libtiff 4.7.2, zlib 1.4, mpg123 1.33.7 and Little
CMS 2.20 since. `tools/patch-wine-bundled-libs.py` applies upstream's own diffs of those imports (`tools/wine-libs/`, SHA-256 checked)
at build time, no switch; a diff that does not apply leaves its library as it is, with a warning. Applied to wine-11.4's `libs/`, the
result is upstream's, file for file. The 32-bit modules that link them (windowscodecs, user32, the MP3 codecs, mscms, cabinet, wininet,
xaudio2, x3daudio, xapofx, xactengine and others) built here with llvm-mingw without a warning, and all six libraries compile for
arm64ec with Wine's own command lines. They reach the i386 farm's DLLs and the arm64ec extras (xaudio2_0 to 2_9, cabinet, mscms); the
prebuilt 64-bit DLLs BCD commits keep theirs. zlib 1.4's licence copy has the new year. Not tried on a device.
- **New:** `tools/patch-wine-bundled-libs.py`, `tools/wine-libs/` (six diffs), `tests/host/check-silverspot-wine-libs.py`,
  `docs/silverspot/wine-libs.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step and the put-back), `tests/host/check-notices.py` (accepts the
  patched licence file), `app/Madeira/legal/LICENSES/wine-libs/zlib-LICENSE.txt`, the two `THIRD-PARTY-NOTICES.md`.

### Wine: thirteen more upstream fixes, and the touched 32-bit DLLs compiled
Thirteen more upstream Wine bug fixes (11.5 to 11.23) go into `tools/patch-wine-upstream-game-fixes.py`. Their context lines moved in
the pin, so their hunks carry the pin's context; the lines they remove and add are upstream's, checked line for line. They cover
GdipCreateBitmapFromGdiDib, `_Sinh`, overflow in msvcrt's aligned allocation, `_wassert`, `NtReleaseSemaphore`'s count check (unix
side: every game), signature attribute order, menu bar height, the 8-bit DIB palette, empty OpenType name records, a DirectMusic leak
and `SetupCopyOEMInf` retrying forever. Four of them change lines an earlier fix adds and go with it as one unit, so a second run stays a
no-op. Two more go into BCD's iOS copies (Wine-Bug 60698: the desktop handle asks for `MAXIMUM_ALLOWED`, and creating a window no
longer checks the desktop's access rights). The full pinned tree with both upstream scripts applied was built here for i386 with
llvm-mingw, every touched module but winegstreamer; that build found 1d2603e020 (GDI+ antialiased fills), which needs code the pin
lacks, and it is left out. 189 fixes in this script now. Not tried on a device.
- **Modified:** `tools/patch-wine-upstream-game-fixes.py`, `tests/host/check-silverspot-wine-game-fixes.py`, `docs/silverspot/wine-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the two put-back lists), `build/win32u-unix/winstation_ios.c`,
  `build/wineserver/window_ios.c`.

### 7-Zip 26.06
The 7-Zip File Manager and command-line program in the Wine desktop's Start menu move from 26.05 to 26.06 ("some bugs and
vulnerabilities were fixed"). The source package is the release asset of tag 26.06; 26.05's asset from the same page is byte for byte the
tarball BCD tracked. Both programs were rebuilt here with the same llvm-mingw release (its Linux build) and replace the tracked ones;
the workflow builds them again as before. Not started on a device.
- **New:** `tests/host/check-silverspot-7zip-2606.py`, `docs/silverspot/7zip.md`, `third-party/7zip/7z2606-src.tar.xz` (in place of 26.05's).
- **Modified (BCD's):** `third-party/7zip/BCD-SOURCE.txt`, `third-party/7zip/SHA256SUMS`, `tools/build-7zip.py` (the pin),
  `tests/host/check-7zip.py`, `app/Madeira/arm64ec-windows/7zFM.exe` and `7z.exe` (rebuilt), `.github/workflows/build-ipa.yml` (a
  comment), the three notices files.

### FreeType 2.14.3
Wine's font rendering moves from FreeType 2.13.3 to 2.14.3: two releases of security fixes for font parsing (games ship their own fonts),
a faster TrueType interpreter and glyph loading, and faster LCD filtering. Built here for Linux with the same options; the 31 functions
the iOS shim maps are all there, and the shim with Wine's `freetype.c` compiles against 2.14.3's headers without a warning. The licence
text and the credit (2026) follow the version. Not built for iOS here, not tried on a device.
- **New:** `tests/host/check-silverspot-freetype-2143.py`, `docs/silverspot/freetype.md`,
  `app/Madeira/legal/LICENSES/FTL-FreeType-2.14.3.txt` (in place of 2.13.3's).
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the clone), `build/freetype-ios/build.sh` (a comment), the three notices
  files, `tests/host/check-notices.py`.

### GnuTLS 3.8.13 and Nettle 3.10.2, built from the tracked sources
Wine's TLS (schannel), certificates and bcrypt run on GnuTLS. The app linked GnuTLS 3.8.9 and Nettle 3.10.1 archives that Madeira built and
committed; the workflow built the stack too, but only for headers. Now it builds GnuTLS 3.8.13 (2026-04-29) and Nettle 3.10.2 from
`build/gnutls-ios/src/` and the app links that build. The archives are no longer tracked. GnuTLS's NEWS lists 20 security advisories since
3.8.9, six rated high (DTLS reassembly overruns, name constraints), and overreads and double-frees in certificate parsing and an OCSP
revocation bypass. The tarballs come from
Ubuntu's archive: Nettle's upstream signature checks out, and GnuTLS's checksum is the one in Ubuntu's signed source index. Built here for
Linux with the same configure flags; all 106 GnuTLS functions Wine looks up are there. Not built for iOS here, not tried on a device.
- **New:** `tests/host/check-silverspot-gnutls-3813.py`, `docs/silverspot/gnutls.md`, `build/gnutls-ios/src/gnutls-3.8.13.tar.xz`,
  `build/gnutls-ios/src/nettle-3.10.2.tar.gz` (in place of 3.8.9's and 3.10.1's).
- **Modified (BCD's):** `build/gnutls-ios/build.sh`, `build/gnutls-ios/src/SHA256SUMS`, `.github/workflows/build-ipa.yml` (cache key, the copy
  step), `.gitignore`, the three notices files.
- **Removed (BCD's):** `app/Madeira/libgmp.a`, `libnettle.a`, `libhogweed.a`, `libgnutls.a` from git (now built).

### FFmpeg 7.1.6
The FFmpeg the app links for game media (WMA, WMV/VC-1, MP3, WAV, MP4/MOV, ASF) goes from 7.1.5 to 7.1.6, the release of 2026-11-30.
131 of its commits touch the decoders, demuxers and libraries the app builds. Among them: VC-1 checks every bit reader it sets up and
frees its slice buffer on failure, the VC-1 parser resets after a header with complete frames, ASF reads image attachments again, a
failed decoder open no longer crashes the demuxer, and MP4/MOV fixes for fragment index sizes, timestamp overflow and leaks. ffmpeg.org
cannot be reached from here, so the tarball was made from upstream's `n7.1.6` tag the way ffmpeg.org's tarballs are made (7.1.5's
has exactly its tag's files); its checksum is not ffmpeg.org's. `tools/make-ffmpeg-tarball.sh --verify 7.1.6` checks it against the tag.
The host builds of the WMA, WMV/ASF and media-parser tests pass with it. Not tried on a device.
- **New:** `tools/make-ffmpeg-tarball.sh`, `tests/host/check-silverspot-ffmpeg-716.py`, `docs/silverspot/ffmpeg.md`,
  `build/ffmpeg/src/ffmpeg-7.1.6.tar.xz` (in place of `ffmpeg-7.1.5.tar.xz`).
- **Modified (BCD's):** `build/ffmpeg/build.sh`, `build/ffmpeg/src/SHA256SUMS`, `.github/workflows/build-ipa.yml`,
  `THIRD-PARTY-NOTICES.md`, `app/Madeira/legal/THIRD-PARTY-NOTICES.md`, `app/Madeira/licenses/THIRD-PARTY-NOTICES.txt`,
  `build/ntdll-unix/winegstreamer_unixlib_ios.c` (a comment), `tests/host/check-wg-parser.py`, `tests/host/check-wma-decoder.py`,
  `tests/host/check-wmv-asf.py`, `tests/host/check-vproc.py`, `tools/gen-video-test-clips.sh`.

## 2026-12-08

### DXMT: an append/counter UAV's counter starts at zero, empty draws return early; the fixes in the 64-bit opt-in d3d11-src.dll
Upstream DXMT 3260451 and the d3d11 half of 46911d7 (a draw with a zero count returns before any work) are added to `tools/patch-dxmt-upstream-081.py`, 3260451 adapted to the label the fork gives the allocation. A UAV
created with the append or counter flag started with whatever the new allocation held. Not tried on a device. The
opt-in 64-bit `d3d11-src.dll` now gets the d3d11 and dxmt fixes as well (`--only src/d3d11,src/dxmt` on its copy).
- **Changed (Silverspot's):** `tools/patch-dxmt-upstream-081.py`, `tests/host/check-silverspot-dxmt-upstream.py`,
  `docs/silverspot/dxmt-upstream.md`.
- **Modified (BCD's):** `tools/build-d3d11-dll.sh`.

### DXMT: fourteen upstream fixes
The pinned DXMT fork is closest to upstream's tree of early March 2026. Of upstream's fixes since (up to v0.81), fourteen apply to
the patched tree. They are now applied at build time, verbatim and with no switch, after every other DXMT patch. They include:
- a 32-bit game's pixel shaders getting their render-target formats (the WoW64 conversion dropped them);
- `udiv` by zero;
- two geometry and hull shader conversion cases;
- `OMSetRenderTargets` unbinding UAVs;
- `RSGetState` after a default state;
- `MIP_AUTOGEN` reporting;
- the stream-output fallback;
- the blend state's `GetDesc`;
- a mesh pipeline with no pixel shader;
- a pure virtual call that no longer traps;
- a fence leak;
- 3D render target zero-fill;
- the stencil read-back component.

The d3d11 fixes reach 32-bit games only (the 64-bit `d3d11.dll` is a committed binary). The airconv fixes reach shaders compiled
after the update. Not tried on a device.
- **New:** `tools/patch-dxmt-upstream-081.py`, `tests/host/check-silverspot-dxmt-upstream.py`, `docs/silverspot/dxmt-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml`.

### 32-bit QueryPerformanceCounter without a system call (opt-in)
A 32-bit game's `QueryPerformanceCounter` made a full WOW64 system call on every read; the 64-bit ntdll already reads the counter in
user mode. With `env.SILVERSPOT_QPC32 = 1` the i386 ntdll reads it with `INT 0x81`, which FEX now answers in 32-bit code (upstream
FEX 63ff922e7, ported at build time, no switch). The rate comes from CPUID leaf 0x15, and the offset to the system clock follows the
64-bit path (moves forward only, for a sleep). It falls back to the system call when FEX does not answer. Off by default, not tried
on a device.
- **New:** `tools/patch-fex-ios-upstream-int81.py`, `tools/patch-wine-qpc32.py`, `tests/host/check-silverspot-qpc32.py`,
  `docs/silverspot/qpc32.md`.
- **Changed (Silverspot's):** `docs/silverspot/fex-upstream.md`, `docs/silverspot/device-test-protocol.md`.
- **Modified (BCD's):** `tools/build-xtajit64.sh`, `tools/build-xtajit-wow64.sh`, `.github/workflows/build-ipa.yml` (the i386 farm
  patch and its put-back), `build/tools/gen-config-catalog.py` and `app/Madeira/ConfigCatalog.generated.swift` (`env.SILVERSPOT_QPC32`).

### FEX: upstream's range wraparound guard
Upstream FEX 6f29dfcbb, the `Frontend.cpp` part, is now applied at build time in both FEX builds. A block start whose range wraps
past the top of the address space is refused, so the guest gets its fault. Before, the decoder read memory that was not the guest's.
There is no switch, because nothing changes for any other range. Not tried on a device.
- **New:** `tools/patch-fex-ios-upstream-range-wrap.py`, `tests/host/check-silverspot-fex-range-wrap.py`.
- **Changed (Silverspot's):** `docs/silverspot/fex-upstream.md`.
- **Modified (BCD's):** `tools/build-xtajit64.sh`, `tools/build-xtajit-wow64.sh`, `.github/workflows/build-ipa.yml`,
  `tests/host/fex_chain.py` (it also reads the `"$R"/tools/` call spelling, so a check runs the chain the build runs).

### Wine: 176 more upstream bug fixes for the DLLs games load
A second batch from upstream Wine (11.5 to 11.23): every commit with a `Wine-Bug:` line that touches a DLL a game, its launcher or its
installer loads and applies to the pin, 176 in all, at build time with no switch. They cover the Direct3D helpers (d3dx9/10/11,
d3dcompiler, d3d10, d3d8, wined3d), DirectMusic, Media Foundation and winegstreamer, the C and C++ runtimes, kernel32/kernelbase/ntdll,
menus, fonts and text, GDI+, Direct2D and image codecs, OLE storage, and networking and certificates: mostly crashes on bad input or
failed allocations, leaks, and wrong results. 32-bit games get all of them. The arm64ec extras built from the tree (d3dx9_24 to _42,
d3dx10, d3dx11, d3dcompiler_33 to _46, d3d10, msvcp60 to msvcp120, riched20, gdiplus, cabinet, hnetcfg, d2d1) get theirs, and so do
the first batch's d3dx9 fixes, so 64-bit games using those DLLs get them too. Every game gets the unix-side ones: OpenGL contexts on a DC
with another pixel format, 8- and 16-bit display bitmaps, menu bar layout, tool-window borders, an IPv6 socket option, Unix paths with no
drive, and a leftover server error. Two more go into BCD's iOS copies of win32u (`WM_PRINT` clipping, a display-device race). A commit
whose anchor moves later is left out with a warning, not a failed build. Not tried on a device.
- **New:** `tools/patch-wine-upstream-game-fixes.py`, `tests/host/check-silverspot-wine-game-fixes.py`.
- **Modified:** `docs/silverspot/wine-upstream.md`, `tests/host/check-silverspot-wine-fixes.py` (d3dx9's put-back moved after the extra-DLL step).
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step after the first batch, the put-back after the i386 farm, and a new
  put-back after the extra-DLL step), `build/win32u-unix/defwnd_ios.c`, `build/win32u-unix/sysparams_ios.c`.

### DXMT: fourteen more upstream fixes (October to December, v0.81)
`tools/patch-dxmt-upstream-081.py` now carries thirty upstream DXMT fixes. The new ones fix: an airconv subroutine return
point; geometry shader pass-through; d3d11 locking in `Signal`/`Wait`; a `ResizeTarget` deadlock; NULL arguments to `Map`,
`CreateBlendState` and `CreateRasterizerState`; deferred contexts on a single-threaded device; device creation with a bad driver
type; and DLSS's motion vectors, pre-exposure and error codes (`_nvngx.dll`). Same reach as before: the native library, the i386
farm, `_nvngx.dll` and the opt-in `d3d11-src.dll`. Not tried on a device.
- **Changed (Silverspot's):** `tools/patch-dxmt-upstream-081.py`, `tests/host/check-silverspot-dxmt-upstream.py`,
  `docs/silverspot/dxmt-upstream.md`.

### Wine: nineteen upstream bug fixes
Sixteen fixes from upstream Wine (11.5 to 11.23) now go into the pinned Wine 11.4 tree at build time, with no switch. 32-bit games
get those in ntdll's loader and strings, kernelbase, kernel32, msvcrt, user32, dsound and d3dx9: crashes with a read-only /GS cookie,
an i386 C++ exception filter, string compares past a null and d3dx9 meshes; one DirectSound device per `DirectSoundCreate`; no
byte-order mark in a binary `fopen`. Every game gets the glyph outline size fix and a socket's cleared connect failure. Three more fixes go into BCD's iOS copies:
`mmap_is_in_reserved_area` for a range that starts before a reserved area, unlocking an unlocked file range, and display/GPU registry
paths compared without case. The 64-bit PE DLLs are committed binaries and stay as they are. Not tried on a device.
- **New:** `tools/patch-wine-upstream-fixes.py`, `tests/host/check-silverspot-wine-fixes.py`, `docs/silverspot/wine-upstream.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the step, before the unix sides, and the put-back after the i386 farm),
  `build/ntdll-unix/virtual_ios.c`, `build/wineserver/fd_ios.c`, `build/win32u-unix/sysparams_ios.c`.

### FEX: twenty-four upstream bug fixes
Twenty-four fixes from upstream FEX since the pinned FEX-2607 are now applied at build time in both FEX builds, with no switch. They
cover wrong results in 32-bit CMPXCHG, MOVD and CVTTSS2SI with an extra 0x66 prefix, the high half of a 32-bit multiply, PDEP with
overlapping registers, the carry flag of SHLD by 16 and of 32-bit BLSMSK/BLSR, CVT(T)PD2DQ precision on chips without SVE (every
Apple chip), the FPCR rounding bits for round-up/round-down, an unaligned indexed context access, and the MMX state switch on a
same-register MOVQ. An illegal register-form LEA now faults, and `INT 3` (two-byte form) and `INT 0x2C` reach the game as a
breakpoint and an assertion failure, as on Windows. They also fix crashes and wrong answers in CPUID (the per-CPU table, HTT and the
processor count, ApicIdSize, the MIDR walk), an end iterator in the forced-TSO lookup, the x87 stack pass's validity test, ARM64EC
thread termination, `SetFilePointerEx(FILE_END)`, the telemetry store, and an assert inside FEX that reached the game as an
exception. Not tried on a device.
- **New:** `tools/patch-fex-ios-upstream-fixes.py`, `tests/host/check-silverspot-fex-fixes.py`.
- **Changed (Silverspot's):** `docs/silverspot/fex-upstream.md`.
- **Modified (BCD's):** `tools/build-xtajit64.sh`, `tools/build-xtajit-wow64.sh` (the script, and its files in the restore lists),
  `.github/workflows/build-ipa.yml`.

### The A/B leaves the JIT wait out
The measurement's time to steady frames is now counted from the launch timeline's `environment` stage (the JIT pool is there), not
from Play. Each of its starts comes after Silverspot opened again, so each waits for JIT first, and that wait varied with the
player, not with the switch.
- **Changed (Silverspot's):** `SilverspotABTest.swift` (`sinceEnvironment`), `tests/host/check-silverspot-ab.py`,
  `docs/silverspot/device-test-protocol.md`.

### A download that ended while Silverspot was away is still prepared
Steam games that finished downloading while Silverspot was in the background were remembered only in memory. If iOS then closed
Silverspot, the "Open Silverspot to prepare it" notification led nowhere. The list is now saved and prepared at the next opening,
within a day.
- **Changed (Silverspot's):** `SilverspotPrepare.swift` (`pending`), `tests/host/check-silverspot-relaunch.py`.

### Prepare every game says when it waits for a restart
When the list waits for Silverspot to open again, Settings › Storage › Faster starts › Prepare every game now says "N games wait for
Silverspot to open again". Before, it said one was "being prepared now".
- **Changed (Silverspot's):** `SilverspotPrepareQueue.swift` (`row(paused:)`), `SilverspotSettingsRows.swift`,
  `tests/host/check-silverspot-prepare-all.py`, `tests/host/check-silverspot-relaunch.py`.

### Automatic re-warm waits for a fresh run
With `rewarm-after-update = 1`, Silverspot prepared the next marked game each time it came to the front. After a game had been
played in that run of the app, this asked for a restart every time Silverspot came back. It now runs only before the run's game
session, and never over Prepare's list, a measurement, or a game starting after the restart.
- **Changed (Silverspot's):** `SilverspotRewarm.swift` (`prepareNext`), `SilverspotRelaunch.swift` (`startingAfterLaunch`),
  `tests/host/check-silverspot-relaunch.py`.

### Play another game: it starts after the restart
After a game, Play on another one gets BCD's "Close Silverspot to restart?" (one game session per run of the app). Before, the
player then had to find the game again and tap Play. Now the game is remembered, and when Silverspot opens again within 5 minutes
it starts by itself. That opening is the game's: Prepare's list and a measurement go on at the next one. Not tried on a device.
- **Changed (Silverspot's):** `app/Madeira/SilverspotRelaunch.swift` (`rememberPlay`, the launch order),
  `tests/host/check-silverspot-relaunch.py`, `docs/silverspot/relaunch.md`.
- **Modified (BCD's):** `BCDLiveStore.swift` (`play` remembers; `canLaunch`).

### Several starts in a row, across Silverspot's restarts
BCD starts one game session per run of the app (`env.MADEIRA_ONE_SESSION_PER_RUN`, on by default). Before this change, every
Silverspot feature that starts more than one session stopped after its first:
- Prepare every game stopped after its first game.
- Prepare with the ahead-of-time stage never started the game (the stage is a session of its own).
- The A/B measurement ended with "Not enough".

Now each of these saves where it is, asks BCD's own "Close Silverspot to restart?", and goes on by itself when Silverspot opens again:
- the next game;
- the game whose code was translated ahead of time, at once;
- the next start of the measurement.

A run saved more than 6 hours ago is dropped, and the A/B then puts its switch back. A Prepare asked for after a game was played
goes first in line for the next opening. No switch: this only changes what happens when BCD would hold the start anyway. Not tried
on a device: `docs/silverspot/relaunch.md`.
- **New:** `app/Madeira/SilverspotRelaunch.swift`, `tests/host/check-silverspot-relaunch.py`, `docs/silverspot/relaunch.md`.
- **Changed (Silverspot's):**
  - `SilverspotPrepare.swift`: the saved list, the resume, and the handoff from the stage to the game.
  - `SilverspotPrepareQueue.swift`: the saved form, and the Settings row's words.
  - `SilverspotABTest.swift`: the saved measurement and the resume.
  - `SilverspotLinks.swift`: the resume at launch.
  - `tests/host/check-silverspot-ab.py`.
- **Modified (BCD's):** the Xcode project, `.github/workflows/build-ipa.yml`.

### Recorded code maps for Prepare (roadmap C4c part 1)
The translation cache writes down where each block a 64-bit game translated starts in its EXE or DLL (one small file per module
build, offsets only). Prepare's ahead-of-time stage compiles those first, so after an update that brought another FEX a game gets
back everything it ran, without playing. Its checkpoint is reset when the app build changed. With `env.SILVERSPOT_FEX_CODEMAP = 1`,
or `experimental-speed = 1`. Not tried on a device.
- **New:** `build/silverspot-aot/SilverspotCodeMap.h`, `tests/host/check-silverspot-code-maps.py`.
- **Changed (Silverspot's):** `build/fex-ircache/SilverspotIRCache.cpp` (`RecordMap`), `build/silverspot-aot/silverspot-aot.cpp`,
  `SilverspotStaticMap.h`/`.cpp` (the PE time stamp), `app/Madeira/SilverspotAOT.swift` (`resetAfterUpdate`),
  `SilverspotDefaults.swift`, `build/tools/gen-config-catalog.py`, `docs/silverspot/static-map.md`,
  `.github/workflows/silverspot-fex.yml` (compiles `silverspot-aot.exe` too).
- **Modified (BCD's):** `.github/workflows/build-ipa.yml`.
- **Fixed:** `SilverspotDefaults.swift` had lost the declaration of the flag the cache identity switch keeps (`irSourceByUs`).

### Measure any start-up switch on a game
The game page's measurement can now take one of five switches, not only experimental speed-ups: Keep translated game code, Keep
translated ARM64 code, DXMT's shader cache for 64-bit games and Direct3D 12 pipeline archives (a "What to measure" row above it).
Each start sets that switch for its side and puts it back afterwards, as it was (a Settings switch never set by hand stays unset).
A switch that something else holds is not measured, and the row says what: a line in the game's own settings or bcd.cfg, the shader
scavenger (which keeps DXMT's cache on), the pipeline manifest (which keeps the archives on), or the translation cache being off.
Earlier results of experimental speed-ups stay where they were.
- **Fixed:** turning off Keep translated game code or Keep shaders of 64-bit Direct3D 11 games held only from the app's next launch:
  Silverspot's process keeps its environment between games, and the variables these switches set stayed. Now a start after the
  switch went off takes them back (`SilverspotFastLoad.swift`).
- **Changed (Silverspot's):** `app/Madeira/SilverspotABTest.swift`, `SilverspotPrepare.swift`, `SilverspotFastLoad.swift`,
  `tests/host/check-silverspot-ab.py`, `tests/host/check-silverspot-s5.py`, `docs/silverspot/device-test-protocol.md`.
- **Modified (BCD's):** `BCDGamePageLive.swift` (the switch row's choice).

### Measure experimental speed-ups on a game
The game page's Faster starts gets "Measure experimental speed-ups": four starts with `experimental-speed` off, on, off, on, each
closed after 150 s, then the median time to steady frames, the stutter a minute and the code from the cache, off against on, kept
on the row and logged as `[ab]`. The player's setting comes back afterwards. A first look before the device test protocol.
- **New:** `app/Madeira/SilverspotABTest.swift`, `tests/host/check-silverspot-ab.py`.
- **Changed (Silverspot's):** `SilverspotPrepare.swift` (the row; Prepare's list waits for it),
  `docs/silverspot/device-test-protocol.md`.
- **Modified (BCD's):** the Xcode project, `.github/workflows/build-ipa.yml`.

### Prepare every game
Settings › Storage › Faster starts › Prepare every game runs Prepare on each installed game that was never prepared, or is marked
for re-warming after an update, one after another, most recently played first. Each closes by itself; the next starts while
Silverspot is in front and nothing runs. Not tried on a device.
- **New:** `app/Madeira/SilverspotPrepareQueue.swift`, `tests/host/check-silverspot-prepare-all.py`, `docs/silverspot/prepare-all.md`.
- **Changed (Silverspot's):** `SilverspotPrepare.swift` (the list, `prepareAll`, `stopAll`), `SilverspotSettingsRows.swift` (the row).
- **Modified (BCD's):** the Xcode project, `.github/workflows/build-ipa.yml`.

### Readiness after an app update that kept the cache
The game page's Ready row read "Code — after the app update" after every update. With the cache keyed by FEX's sources, an update
that rebuilt the same FEX keeps the translated code, so a first start on the new build that finds 90 % or more of its code in the
cache now turns it back to Code ✓. When the first start after an update found under half of its code there instead, while the one
before found 90 % or more, the update brought another FEX: every other played game is marked for re-warming, once per build.
- **Changed (Silverspot's):** `SilverspotLaunchTimeline.swift` (each start's record keeps the build it ran on, and is compared with
  the one before), `SilverspotRewarm.swift` (`codeCheck`), `SilverspotReadiness.swift` (`fexChanged`), `tests/host/check-silverspot-readiness.py`, `docs/silverspot/native-cache.md`.

### Old translation cache files removed
Nothing ever removed a translation cache file, and each FEX build or option set writes its own, so old ones piled up. Each start's
`[ircache]` line now records which file it opened. Before a game starts, a file no start has opened for 30 days is removed, and
beyond 2 GB in all the least recently used go too (never one used in the last day). Off by default (`translation-cache-age = 1`,
or `experimental-speed = 1`). Not tried on a device.
- **New:** `app/Madeira/SilverspotCacheAge.swift`, `tests/host/check-silverspot-cache-age.py`.
- **Modified (BCD's):** `LogStore.swift` (`handleRawLine` hands it each line), the Xcode project,
  `.github/workflows/build-ipa.yml`.
- **Changed (Silverspot's):** `SilverspotFastLoad.swift`, `build/tools/gen-config-catalog.py`, `docs/silverspot/cache-identity.md`.

### Translated code kept across app updates
The translation cache chose its file by the FEX module's compile time. Every IPA build compiles FEX again, so every app update (BCD's
sync rebuilds often) started every game's translated code over, even when FEX had not changed. Each FEX build now writes a hash of
everything the module is built from: FEX's commit, its submodules, the patched tree with the files the patches add, the compiler,
CMake and the build script. With `env.SILVERSPOT_FEX_IRCACHE_SOURCE = 1` (on with `experimental-speed = 1`) the cache picks its file
by that hash, so an update that rebuilt the same FEX keeps it. Off, it keeps the old per-build file. Not tried on a device.
- **New:** `tools/silverspot-fex-source-id.py`, `tests/host/check-silverspot-cache-identity.py`, `docs/silverspot/cache-identity.md`.
- **Changed (Silverspot's):** `build/fex-ircache/SilverspotIRCache.cpp` (its bucket and its `[ircache]` line),
  `app/Madeira/SilverspotDefaults.swift`, `build/tools/gen-config-catalog.py`.
- **Modified (BCD's):** `tools/build-xtajit64.sh` (`build()`, in the patched build) and `tools/build-xtajit-wow64.sh` write the hash
  after their last patch and remove it after the build. `.github/workflows/build-ipa.yml` runs the check.

### Shared shaders counted for Metal 4 (roadmap S4)
After Prepare rebuilds a game's written-down Direct3D 12 pipelines (S6), Silverspot now counts how many of its render pipelines
share their vertex and fragment functions and differ only in output state (colour formats, write masks, blending, depth and stencil
formats). Metal 4 could compile those once and specialize them cheaply (roadmap S8). The `[pso-pairs]` and `[prepare]` log lines give
the share and say whether S8 is worth building for the game (30 % or more, over at least 200 pipelines). It only reads the manifest.
- **Changed:** `build/silverspot-pso/SilverspotPsoManifest.h` (`ssm_pairs_count`), `tools/patch-winemetal-pso-manifest.py`
  (`silverspot_pso_count_pairs`), `app/Madeira/SilverspotPipelineRebuild.swift`, `SilverspotPrepare.swift`, the bridging header,
  `build/tools/gen-config-catalog.py` (`pso-pairs`, on by default, `0` turns it off).
- **New:** `tests/host/check-silverspot-pso-pairs.py` (with `tests/host/pso/pairs_test.c`), `docs/silverspot/metal4-unspecialized.md`
  rewritten (what is counted, device steps, S8's design, honest limits).
- **Not built:** S8 itself. It waits for this count on a device.

### Speculative translation on idle cores (roadmap R3, spike) and the measured gates
`tools/silverspot-bench.py --gates LOG` prints the roadmap's two measured gates per game:
- **R3:** is translation still most of the stutter once the native cache is in? It reads M1's `[stutter]` and `[launch-timeline]`
  with R1's thresholds.
- **S8:** do enough pipelines share their shaders? It reads Prepare's shared-shader lines.

R3's translation itself is designed in `docs/silverspot/speculative-translation.md`: static branch targets from FEX's frontend,
translated on an efficiency-core worker into C3's native cache, bounded by the JIT region. It is not built: it waits for C3/C4 and a
go on a device. The bench tables also show R1's median frame and GPU time.
- **New:** `tests/host/check-silverspot-speculative-translation.py`, `docs/silverspot/speculative-translation.md`.
- **Modified (Silverspot's):** `tools/silverspot-bench.py` (`--gates`, two metrics), `.github/workflows/build-ipa.yml` (the check).

### Deck-style frame pacing (roadmap R2)
With `frame-pacing = 1` (or `experimental-speed = 1`), a fixed frame cap the panel can show evenly is paced by the display: DXMT's vsync
mode (30, 40 on 120 Hz, 60, 120 on 120 Hz) instead of the governor's wait before each present, so every frame stays for the same
number of refreshes. The lower of the game's limit and the cap wins. Other caps are held as before. Settings › Frame cap offers 120,
and the HUD shows the frame-time target (`cap 40 · 25.0 ms · 120 Hz`). Off by default. Not tried on a device. See
`docs/silverspot/frame-pacing.md`.
- **New:** `app/Madeira/SilverspotFramePacing.swift`, `tests/host/check-silverspot-frame-pacing.py`, `docs/silverspot/frame-pacing.md`.
- **Modified (BCD, small hooks):**
  - `app/Madeira/Library.swift`: `LibraryEntry.effectiveFPSMode` reads the paced mode first, and `applyEnvironment` sets the governor's flag;
  - `build/ntdll-unix/server_ios.c`: the governor doesn't arm a cap the display paces;
  - `app/Madeira/BCDHUDLive.swift`: the limit words;
  - `app/Madeira/BCDSettingsSections.swift`: 120;
  - `app/Madeira.xcodeproj/project.pbxproj`: one file;
  - `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift`: `frame-pacing`, `env.MADEIRA_FPS_CAP_PACED`, and the
    notes of `env.MADEIRA_FPS_CAP` and `experimental-speed`;
  - `.github/workflows/build-ipa.yml`: the check.

### Advice from the last sessions (roadmap R1)
The game page's Faster starts section says in one line why a game stutters or is slow, from M1's measurements of its last sessions,
with a one-tap fix:
- **"Stutter: mostly code"** offers Prepare again.
- **"Stutter: mostly shaders"** offers Prepare with the pipeline manifest and the shader scavenger. If they are off, it asks before
  turning them on.
- **"CPU-bound"** offers the game's speed profile one step looser, after a question that says saves are at risk and the game is
  translated again.

A start on a profile Silverspot loosened that crashes, or ends before its first frame, goes back to the profile before by itself.
To support this, sessions now also record their median frame and the GPU's busy time per frame. On by default (nothing changes
without a tap); `stutter-advice = 0` turns it off. Not tried on a device. See `docs/silverspot/stutter-advice.md`.
- **New:** `app/Madeira/SilverspotAdvice.swift`, `tests/host/check-silverspot-stutter-advice.py`, `docs/silverspot/stutter-advice.md`.
- **Modified (BCD, small hooks):**
  - `app/Madeira/BCDHUDLive.swift`: the GPU meter goes through a shared switch;
  - `app/Madeira/Library.swift`: the session end;
  - `app/Madeira.xcodeproj/project.pbxproj`: one file;
  - `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift`: `stutter-advice`;
  - `.github/workflows/build-ipa.yml`: the check.
- **Modified (Silverspot's):** `app/Madeira/SilverspotSessionStats.swift` and `SilverspotLaunchTimeline.swift` (M1's: the median frame,
  the GPU's time, the frame cap), `app/Madeira/SilverspotPrepare.swift` (the row).
- **Merged:** M1 (measurement) comes in with this branch, since R1 reads it.

### The .NET lane (roadmap N4)
A framework-dependent .NET 5 or later game can run on Microsoft's ARM64 .NET runtime, natively, in Wine's aarch64-windows core. The
lane runs `dotnet.exe <Game>.dll` in place of the game's x64 launcher.
- **When it applies:** `engine-lane = native` (the Godot lane's switch) or `experimental-speed = 1`, for a game that:
  - needs only `Microsoft.NETCore.App`;
  - is not self-contained;
  - has no x64-only, 32-bit or native x64 code in its folder;
  - starts directly.
- **The runtime:** the latest patch of the game's major.minor. It comes from Microsoft's release list (about 30 MB), its SHA-512 is
  checked, and it goes to `C:\silverspot\engines\dotnet\`. Prepare and the game page both download it.
- **On the lane:** CoreCLR's write-xor-execute mapping is off (N0). A start that crashes or ends before its first frame falls back
  until Try again.
- **.NET Framework programs:** they wait for an ARM64 Wine Mono, as documented.
- Off by default. Not tried on a device. See `docs/silverspot/dotnet-lane.md`.
- **New:** `app/Madeira/SilverspotDotnetLane.swift`, `tests/host/check-silverspot-dotnet-lane.py`, `docs/silverspot/dotnet-lane.md`.
- **Modified (BCD, small hooks):**
  - `app/Madeira/Library.swift`: the session end;
  - `app/Madeira.xcodeproj/project.pbxproj`: one file;
  - `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift`: `engine-lane` and `experimental-speed`;
  - `.github/workflows/build-ipa.yml`: the check.
- **Modified (Silverspot's):** `app/Madeira/SilverspotFastLoad.swift` (the start) and `app/Madeira/SilverspotPrepare.swift` (the
  row, its action, the download stage, which is now shared by both lanes, and Stop).

### The Godot lane (roadmap N7, Godot)
A Godot 4.3 or later game can run its data on Godot's own Windows ARM64 build of the same version, natively, in Wine's
aarch64-windows core, with `--main-pack`. This needs `engine-lane = native` (in the game's settings or in `bcd.cfg`) or
`experimental-speed = 1`. It applies only to official builds, without C# or GDExtension libraries, that start directly.
- The download reads only the ARM64 template's bytes from Godot's release archive (about 25 MB of 1 GB), using HTTP ranges. Prepare
  and the game page both start it. The file goes to `C:\silverspot\engines\godot\`, and the game's folder is not touched.
- A start on the lane that crashes, or that ends before its first frame, falls back until Try again.
- Off by default. Not tried on a device. See `docs/silverspot/godot-lane.md`.
- **New:** `app/Madeira/SilverspotGodotLane.swift`, `tests/host/check-silverspot-godot-lane.py`, `docs/silverspot/godot-lane.md`.
- **Modified (BCD, small hooks):**
  - `app/Madeira/Library.swift`: the session end tells the lane, next to the C runtime lane;
  - `app/Madeira.xcodeproj/project.pbxproj`: one file;
  - `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift`: `engine-lane`, and the sources and note of
    `experimental-speed`;
  - `.github/workflows/build-ipa.yml`: the check.
- **Modified (Silverspot's):** `app/Madeira/SilverspotFastLoad.swift` (the start), `app/Madeira/SilverspotPrepare.swift` (the row,
  its action, the download stage and Stop).

### A game's own Windows ARM64 build (roadmap N3)
Some Steam games now ship a native Windows ARM64 build next to the x64 one. Wine's aarch64-windows core already runs any ARM64
program natively, so such a game needs no FEX at all. With `steam-arm64 = native` (in the game's settings or in `bcd.cfg`) or
`experimental-speed = 1`, a game whose install folder holds an ARM64 build of its program starts on it.
- The build is found by its PE header (machine `0xAA64`) and its name: the same file name in another folder, or the name with an
  arm64 suffix. Every library it loads from its own folder must be ARM64 too, otherwise the game stays on its x64 program and the
  row says which library.
- With the lane on in `bcd.cfg`, Steam downloads also take Windows depots whose architecture looks like ARM64, beside the x64 ones.
  Valve has not documented how those depots are marked; the install log's depot line shows it on a device.
- A start that crashes, or that ends before its first frame, falls back to the x64 program until Try again. Only direct starts.
- Off by default. Not tried on a device. See `docs/silverspot/steam-arm64.md`.
- **New:** `app/Madeira/SilverspotArm64Build.swift`, `tests/host/check-silverspot-steam-arm64.py`, `docs/silverspot/steam-arm64.md`.
- **Modified (BCD, small hooks):**
  - `app/Madeira/Library.swift`: the session end tells the lane;
  - `app/Madeira/SwiftSteam/Library/SteamAppInfo.swift`: the depot rule;
  - `app/Madeira.xcodeproj/project.pbxproj`: one file;
  - `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift`: `steam-arm64`, and the note of `experimental-speed`;
  - `.github/workflows/build-ipa.yml`: the check.
- **Modified (Silverspot's):** `app/Madeira/SilverspotFastLoad.swift` (the start), `app/Madeira/SilverspotPrepare.swift` (the row).

### Unity Mono on native code (roadmap N5, spike)
A write-up, no code: `docs/silverspot/unity-mono.md`. Unity's Mono fork already builds for pure Windows ARM64, but a Unity Mono game's
process runs x64 `UnityPlayer.dll`, which can only load x64, ARM64EC or ARM64X libraries. An ARM64EC JIT is a new backend. The one
candidate is an ARM64EC runtime and GC that keeps Mono's x64 JIT, and it is built only if a per-module profile on a device shows at
least 15 % of frame time in `mono-2.0-bdwgc.dll`.
- **New:** `docs/silverspot/unity-mono.md`, `tests/host/check-silverspot-unity-mono.py`; the check in `build-ipa.yml`.

### Asynchronous pipelines (roadmap S9, opt-in)
`async-pipelines = 1` in a game's settings: a draw whose new Metal pipeline is still compiling is skipped instead of making the frame
wait, for up to 100 ms (or the number given, up to 1000 ms), then the frame waits as before. Direct3D 10 and 11 through a DXMT patch
that reuses the failed-pipeline guard; Direct3D 12 through madeira-d3d12's existing background builders (the same as `pso-async`).
An object can be missing for a few frames, so only the player turns it on; the stutter advice (R1) mentions it when the stutter is
mostly shaders. Not tried on a device. See `docs/silverspot/async-pipelines.md`.
- **New:** `tools/patch-dxmt-async-pipelines.py`, `app/Madeira/SilverspotAsyncPipelines.swift`,
  `tests/host/check-silverspot-async-pipelines.py`, `docs/silverspot/async-pipelines.md`.
- **Modified (BCD, small hooks):**
  - `madeira-d3d12/src/pe/madeira_d3d12.c`: `async-pipelines` also turns on `pso-async` (and `tests/host/check-pso-async.py` reads the
    new line);
  - `tools/build-d3d11-dll.sh` and `.github/workflows/build-ipa.yml`: the patch after the failed-pipeline guard, and the check;
  - `app/Madeira.xcodeproj/project.pbxproj`: one file;
  - `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift`: `async-pipelines`.
- **Modified (Silverspot's):** `app/Madeira/SilverspotFastLoad.swift` (the start), `app/Madeira/SilverspotAdvice.swift` (the mention).

### Shader delivery spikes (roadmap S10)
Two write-ups, no code: `docs/silverspot/shader-delivery-spikes.md`.
- **Fossilize on the KosmicKrisp route: go, as a brief modelled on S6,** once the Vulkan route carries real games. Recording goes in
  the kk-retry shim (Wine opens the driver directly, so no layer); the replay runs in the app at Prepare into Mesa's shader cache.
  Steam's Linux `.foz` files do not help: their SPIR-V comes from Proton's DXVK.
- **SODB importer: wait.** Steam does not deliver Advanced Shader Delivery databases yet, and their file format is not public. The
  first step, once a Steam game ships one, is a spike on that real file.
- **New:** `docs/silverspot/shader-delivery-spikes.md`, `tests/host/check-silverspot-shader-delivery-spikes.py`; the check in
  `build-ipa.yml`.

### FEX: two FEX-2612 changes, opt-in
Upstream FEX 604f0188f: `SHUFPS xmm, xmm, imm` with one source register is translated like `PSHUFD` (one `DUP` for a broadcast
instead of three instructions, one table register instead of two otherwise); MSVC writes float shuffles this way. Upstream
ba800514b: memory that is only reserved, not committed, is no longer reported to the code-invalidation tracker. Each behind its
own switch, default off (`env.MADEIRA_FEX_SHUFPS_SAME`, `env.MADEIRA_FEX_RESERVE_UNTRACKED`). Not tried on a device.
- **New:** `tools/patch-fex-ios-upstream-2612.py` (applied at build time; the submodule is not changed),
  `tests/host/check-silverspot-fex-2612.py`.
- **Modified (BCD's):** `tools/build-xtajit64.sh`, `tools/build-xtajit-wow64.sh` apply it; `.github/workflows/build-ipa.yml` runs
  the check.
- **Modified (Silverspot's):** `docs/silverspot/fex-upstream.md` (both done; the FEX-2612 changes not taken, and why),
  `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` (the two switches).

### ARM64EC middleware falls back by itself (roadmap N2)
A game where `experimental-speed = 1` mapped Silverspot's native SDL2, OpenAL Soft, FAudio or zlib, and whose start then crashed or
ended before its first frame, keeps its own x64 copies from its next start on, until the game page's "Try native middleware again".
A player's own `env.MADEIRA_DLL_COMPAT` line never falls back. Not tried on a device.
- **New:** `app/Madeira/SilverspotDLLCompat.swift`, `tests/host/check-silverspot-dll-compat-fallback.py`.
- **Modified (BCD's):** `LogStore.swift` (each log line), `Library.swift` (the session's end), the Xcode project,
  `.github/workflows/build-ipa.yml` (the check).
- **Modified (Silverspot's):** `SilverspotFastLoad.swift` (the start), `SilverspotPrepare.swift` (the row),
  `docs/silverspot/middleware.md`.

### Experimental speed-ups in Settings
Settings › Storage › Faster starts has an "Experimental speed-ups" switch that writes bcd.cfg's `experimental-speed`, the master
switch for every speed change not yet tried on a device. Off by default; nothing changes until it is turned on.
- **New:** `tests/host/check-silverspot-experimental-switch.py`.
- **Modified (Silverspot's):** `SilverspotSettingsRows.swift` (the row), `docs/silverspot/cache-switches.md`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the check).

### The device test protocol (roadmap section 10)
How to run one device pass of any speed change: the device, one proposed game per engine family and graphics route (from BCD's
compatibility list, confirmed by the game page's Engine row), the three starts and the 10-minute session, the bench tool, and what
passes. Documentation only.
- **New:** `docs/silverspot/device-test-protocol.md`, `tests/host/check-silverspot-device-protocol.py`.
- **Modified (BCD's):** `.github/workflows/build-ipa.yml` (the check).

### Readiness on the game page (roadmap section 9)
The game page's Faster starts section shows "Code ✓ · Graphics ✓" under Prepare, with the last start's share of code and pipelines
that came from the caches; its headline says "Prepared" only when both hold and the last start reached 90 %. After an app update or an
iOS update the row says which part needs preparing again.
- **New:** `app/Madeira/SilverspotReadiness.swift`, `tests/host/check-silverspot-readiness.py`.
- **Modified (Silverspot's):** `SilverspotPrepare.swift` (the build stored with a prepared game, the row, the headline),
  `docs/silverspot/native-cache.md`.
- **Modified (BCD's):** the Xcode project, `.github/workflows/build-ipa.yml` (the check).

## 2026-12-07

### Native JIT memory inside Wine (roadmap N0, spike)
- **New:** `docs/silverspot/jit-memory.md` describes how Wine on iOS handles `PAGE_EXECUTE_*` today. PE code is copied into the
  dual-mapped pool. Anonymous RWX is remapped from the pool, and its writes go through the store emulator.
- The page predicts, by reading the code, that CoreCLR's W^X double mapping is broken. It also gives the design for executable
  section views backed by the pool, and an RW-alias query for LuaJIT and Mono. Until both are built, native lanes run their
  interpreters.
- No code changes and no switch. Nothing was tested on a device.
- **New:** `tests/host/check-silverspot-jit-memory.py` pins every anchor the page cites. It runs in `build-ipa.yml`.

### BCD 0.1.1000 merged (BCD 39baf94)
- **Merged:** BCD 0.1.724 and 0.1.1000 (Arcade interface, store catalog, achievements, the signed compatibility list, TV output,
  touch acceleration, BCD's own mod manager), with `tools/silverspot-sync.py` and by hand where it stopped.
- **Modified:** `BCDTheme.swift` (`BCDInterfaceDesign`): Silverspot's own interface stays the default; BCD's Arcade design is a
  choice in Settings › Appearance (BCD turns it on for every device that has not chosen).
- **Modified:** `BCDStyle.swift`, `BCDComponents.swift`, `BCDHomeView.swift`, `BCDLibraryView.swift`,
  `BCDSettingsAppearance.swift`: where Silverspot's native interface and Arcade both style something, the native interface wins;
  Arcade's styling applies otherwise.
- **Modified:** `BCDFrontEnd.swift`: BCD's new shell, with Silverspot's Search tab, mini player, offline button, game-page links and
  floating tab bar put back.
- **Moved:** Silverspot's Files & Mods code from `BCDMods.swift` and `BCDModsLive.swift` to `SilverspotMods.swift` and
  `SilverspotModsLive.swift`, since BCD now ships a `BCDMods.swift` and a `BCDMods/BCDModsLive.swift` of its own. Both mod
  managers are in the app.
- **Modified:** `tools/ota-variants.py`: one app, `com.sytsu.silverspot`, as BCD now has one; `ContentView.swift`: BCD's
  touch acceleration settings next to Silverspot's touch mode defaults.
- **Modified:** `tests/host/check-bcd-themes.py`, `check-ota-variants.py`, `check-parity.py`, `check-jit-pool-wait.py`: Silverspot's
  defaults and names.

### Shader scavenger (roadmap S7)
- **New:** Prepare first converts a game's Direct3D 10 and 11 shaders into DXMT's own shader cache, so the game's first start
  finds them there. Off by default; `shader-scavenge = 1` or `experimental-speed = 1` turns it on. Not tried on a device yet:
  `docs/silverspot/shader-scavenger.md`.
  - `build/silverspot-shaders/SilverspotShaderScan.h` (new, plain C) finds DXBC containers and checks their checksum. It opens
    Unity's serialized shader blobs and UnityFS bundles, and Unreal's ShaderArchives. It also works out the cache keys and
    function names of the variants that need no game state.
  - `tools/patch-winemetal-shader-scavenge.py` (new, a build-time patch of `winemetal_unix.c`) adds
    `silverspot_shader_scavenge`. It walks the install folder, converts each program with airconv as `d3d11_shader.cpp` does,
    and writes DXMT's databases (one per candidate program name). It resumes from a state file.
  - `app/Madeira/SilverspotShaderScavenge.swift` (new) holds the switch, the candidate program names, the Metal version, the
    zlib and LZMA codecs and the stage. Hooks in `SilverspotPrepare.swift` (the stage before the warm run, Stop) and
    `SilverspotPrepareTask.swift` ("Converting shaders: N").
  - `SilverspotFastLoad.swift` turns `env.SILVERSPOT_DXMT_CACHE_64` on with it, so 64-bit games read the same folder.
  - The bridging header declares the entry. The catalog gains `shader-scavenge` and `experimental-speed`.
- **New:** `tests/host/check-silverspot-shader-scavenge.py`, with `tests/host/shaders/`. Run in `build-ipa.yml` with the patch
  step.

### README brought up to date
- **Modified:** `README.md` now covers:
  - the current state: the download is still the build of 2 December, and the work of 4 December is not released yet;
  - features already on `main` that it did not list: the translation cache, Prepare, the Vulkan route and the app icon colours;
  - the speed roadmap, with each step's branch, page and state;
  - a To do list.

### Pipeline manifest and rebuild (roadmap S6)
With the pipeline archive on and `pso-manifest = 1` (or `experimental-speed = 1`), winemetal writes down every Direct3D 12 render
and compute pipeline a game creates, and keeps the metallibs those pipelines use. The record sits in `manifest.ssm`, next to the
archive's chunks. Prepare first compiles every recorded pipeline the archive lacks into new chunks. It uses the same builders as the
game, with one archive per utility thread. After an iOS or GPU update, a game prepared before is ready again without being played.
Off by default and not tried on a device yet: `docs/silverspot/pipeline-manifest.md`.
- **New:**
  - `build/silverspot-pso/SilverspotPsoManifest.h` (the format);
  - `tools/patch-winemetal-pso-manifest.py` (a build-time patch of winemetal_unix.c);
  - `app/Madeira/SilverspotPipelineRebuild.swift`;
  - `tests/host/check-silverspot-pso-manifest.py` and `tests/host/pso/manifest_test.c`;
  - `docs/silverspot/pipeline-manifest.md`.
- **Modified (small hooks):**
  - `app/Madeira/SilverspotPrepare.swift`: the stage runs before the warm run, and Stop reaches it;
  - `app/Madeira/SilverspotPrepareTask.swift`: progress for the stage;
  - `app/Madeira/SilverspotDefaults.swift`: one line;
  - `app/Madeira/Madeira-Bridging-Header.h`: the rebuild's declaration;
  - `.github/workflows/build-ipa.yml`: the patch step before the pipeline count, and the check;
  - `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift`: `pso-manifest`, and `experimental-speed` as on the S5 branch;
  - the Xcode project.

### Measuring every start and session (roadmap M1)
A shared page of counters, in the app, that FEX and winemetal add to: translation time (frontend, IR passes, backend), blocks from the
IR cache or new, the code buffer's high-water mark, DXMT shader conversion, pipelines, damaged cache entries and short audio
callbacks, plus an event ring the app uses to blame slow frames on translation or on shaders. `[launch-timeline]` gains the counters;
`[stutter]` and `[cache-miss-corrupt]` are new lines when a game closes. `tools/silverspot-bench.py` compares starts from logs.
On by default (it only measures). See `docs/silverspot/measurement.md`.
- **New:** `build/silverspot-stats/silverspot_stats.h`, `app/Madeira/SilverspotStats.{c,h}`, `app/Madeira/SilverspotSessionStats.swift`,
  `build/fex-ircache/SilverspotStatsFEX.h`, `tools/patch-fex-ios-stats.py`, `tools/silverspot-bench.py`,
  `tests/host/check-silverspot-m1.py`, `docs/silverspot/measurement.md`.
- **Modified (BCD, small hooks):** `build/ntdll-unix/audio_null_ios.c` (a counter beside `st_short_cbs` and
  `silverspot_audio_underruns()`), `app/Madeira/Madeira-Bridging-Header.h` (one include), `app/Madeira.xcodeproj/project.pbxproj`
  (two files), `tools/build-xtajit64.sh` and `tools/build-xtajit-wow64.sh` (the patch after the IR cache's, and the restore lists),
  `.github/workflows/build-ipa.yml` (the check).
- **Modified (Silverspot's):** `app/Madeira/SilverspotLaunchTimeline.swift`, `app/Madeira/SilverspotFastLoad.swift`,
  `tools/patch-winemetal-pipeline-count.py`, `build/fex-ircache/SilverspotIRCache.cpp`.
### The master switch and the cache switches' device steps (roadmap S5)
`experimental-speed = 1` in bcd.cfg turns on every speed change still waiting for a device test; today the DXMT shader cache for
64-bit games and Direct3D 12 pipeline archives. A switch set by hand in Settings keeps its value. Default off. The device steps that
decide whether each switch becomes the default are in `docs/silverspot/cache-switches.md`.
- **New:** `docs/silverspot/cache-switches.md`, `tests/host/check-silverspot-s5.py`.
- **Modified (BCD, small hooks):** `build/tools/gen-config-catalog.py` (one overlay entry), `app/Madeira/ConfigCatalog.generated.swift`
  (regenerated), `.github/workflows/build-ipa.yml` (the check).
- **Modified (Silverspot's):** `app/Madeira/SilverspotSettingsRows.swift`, `docs/silverspot/shader-caches.md`.



### Keeping translated ARM64 code between starts (roadmap C3)
A tier of the translation cache keeps the ARM64 code FEX's backend made of each block whose IR is kept. A later start places that code
(relocated for this run through FEX's own relocations) instead of running the frontend, passes and backend again. It is off by default
behind `env.SILVERSPOT_FEX_NATIVECACHE` (`1`, or `verify`, which keeps blocks but only compares each new compile with the kept copy). Not
tried on a device. See `docs/silverspot/native-cache.md`.
- **New:** `tools/patch-fex-ios-nativecache.py`, `tests/host/check-silverspot-native-cache.py`, `tests/host/native-cache/` (stand-ins
  for FEX and a driver), `docs/silverspot/native-cache.md`.
- **Modified (BCD, small hooks):** `tools/build-xtajit64.sh` and `tools/build-xtajit-wow64.sh` (the patch after the counters', and the
  restore lists), `build/tools/gen-config-catalog.py` and `app/Madeira/ConfigCatalog.generated.swift` (the switch),
  `.github/workflows/build-ipa.yml` (the check).
- **Modified (Silverspot's):** `build/fex-ircache/SilverspotIRCache.{h,cpp}` (`SSNC` records, verify mode).

### Image-relative native records (roadmap C4a)
The native tier's records (C3) are keyed and stored relative to their image's start, so code kept while a DLL loaded at one address
is placed when it loads at another. The guest-code hash still refuses a block whose bytes the loader changed. This is what C4b's
ahead-of-time compiler needs. FEX's own `ImageTracker` TODOs are for its code cache, which C3 does not use. Off by default with C3's
switch. Not tried on a device.
- **Modified (Silverspot's):** `build/fex-ircache/SilverspotIRCache.cpp`, `tests/host/native-cache/main.cpp`,
  `tests/host/check-silverspot-native-cache.py`, `docs/silverspot/native-cache.md`.

### Static block map (roadmap C4c, part 2)
Reads where a game's code starts from its EXE and DLLs, without running them, for C4b's ahead-of-time compiler: the entry point,
exports, TLS callbacks, x64 `.pdata`, the Control Flow Guard function table, and for 32-bit images the relocation targets in
executable sections that decode, plus a bounded descent that follows direct calls. Order: the main EXE, then the DLLs imported
most. Nothing in the app calls it yet (C4b does). Recorded maps (part 1) and shared maps (part 3) are not built.
- **New:** `build/silverspot-aot/SilverspotStaticMap.{h,cpp}`, `tools/silverspot-static-map.cpp` (host tool),
  `tests/host/check-silverspot-static-map.py`, `docs/silverspot/static-map.md`.
- **Modified:** `.github/workflows/build-ipa.yml` runs the check.

### Translate ahead of time (roadmap C4b)
Prepare can first run `silverspot-aot.exe` in the game's place. This native ARM64EC program compiles every block start of the
static map through FEX with the translation cache on, without running the game, and resumes from a checkpoint if it was stopped.
Then the game starts as before. 64-bit games only. Off by default (`silverspot-aot = 1`, or `experimental-speed = 1`). Not tried on a
device.
- **New:** `build/silverspot-aot/silverspot-aot.cpp`, `SilverspotAotCheckpoint.h`, `build.sh`, `tools/patch-fex-ios-aot.py`
  (`SilverspotCompileFromMap`; FEX loads the named game's configuration in `silverspot-aot.exe`), `app/Madeira/SilverspotAOT.swift`,
  `tests/host/check-silverspot-aot.py`, `tests/host/aot/main.cpp`, `docs/silverspot/aot.md`.
- **Modified (BCD's):**
  - `Library.swift`: `applyEnvironment` calls `SilverspotAOT.applyLaunch`. `finish()` treats the stage as no game session, so it
    produces no crash report, Auto-tune reading, DLSS rule or save timing.
  - `tests/host/check-autotune.py` registers that guarded line.
  - `.github/workflows/build-ipa.yml` builds and checks the program.
  - `tools/build-xtajit64.sh` applies the patch.
  - `.gitignore`, the Xcode project.
- **Modified (Silverspot's):**
  - `SilverspotPrepare.swift`: the stage, then the game.
  - `SilverspotPrepareTask.swift`: the stage's progress.
  - `SilverspotStaticMap.cpp`: UTF-8 paths, and ARM64EC images are skipped.
  - `build/tools/gen-config-catalog.py`: `silverspot-aot`.

## 2026-12-17

### Silverspot's own recommended settings
- **Modified:** `recommended/recommendations.json` adds four Silverspot rows (`silverspot-ss1` to `silverspot-ss4`), matched by
  Steam App ID, for games BCD's list does not have: two Unity games (one IL2CPP), one Unreal Engine 5 game and one RPG Maker MZ
  game on NW.js. Each row gives the lines BCD's rows for the same engine start with. None is tried on a device yet.
- **Modified:** `GameRecommendationsList.swift` (`withSilverspotRules`, `regression`) and `GameRecommendationsSource.swift`: BCD's
  signed online list never has these rows, so a newer download no longer fails for lacking them. The built-in Silverspot rows
  are added to it, before the standard row.
- **Modified:** `tests/host/check-game-recommendations.py` and `check-zero-mitigation-policy.py` check Silverspot's rows on their
  own and leave them out of BCD's pins. `check-remote-recommendations.py` checks that a newer BCD list without them is used and
  keeps them.

## 2026-12-19

### Native menus for touch
- **Modified:** `BCDMenu.swift` (`BCDMenuHost`): with touch, BCD's menu card and its questions are shown as the system's action sheet
  and alert (`BCDMenuNative`, new in `BCDGlass.swift`). The card stays for a controller and for the foldable's Duo interface
  (`BCDDuoFeatures.controllerPrompts`, `BCDFoldable.swift`).

### Remote control over Live Logs
- **New:** `SilverspotRemote.swift`: `/api/do?k=<key>&a=status|play|config|setconfig|restart&id=<game>` on the Live Logs server.
  Config lines must pass the policy a downloaded list passes; `restart` closes Silverspot and the game starts by itself when it
  opens again within five minutes.
- **Modified:** `BCDLiveLogServer.swift` routes `/api/do` behind the same key and Host check as the log; `MadeiraApp.swift`
  installs it.

## 2026-12-20

### Live Logs survives the app being suspended
- **Modified:** `BCDLiveLogServer.swift` (`reopen(port:status:)`), `BCDSettingsLive.swift` (`BCDLiveLogAccess.reopen()`),
  `MadeiraApp.swift`: back on screen, the listener iOS may have taken back while Silverspot was suspended is made again on
  the same port with the same key, so a link already sent keeps working. A server that stopped with an error starts again.
- **Modified:** `SilverspotRemote.swift`: a game is found in the library while a game runs (the store's list is empty then).

### Recommended lines compare with BCD's build number again
- **Modified:** `build-ipa.yml` stamps `MadeiraBuild` (docs/local-build/BUILD-NUMBER) into Info.plist;
  `GameRecommendationsSource.swift` (`RecommendationsStore.build`) and `BCDCompatibility.swift` read it before
  CFBundleVersion. Silverspot's CFBundleVersion is the CI run number, so every recommended line with a minBuild above it was
  dropped from every game's settings.

### Comb for an allocator's 48 GB block (off unless a game's settings turn it on)
- **New:** `build/ntdll-unix/ios_comb.h` and the glue in `virtual_ios.c`: with `oversize-comb = 1`, a head view is held at every
  1 GB of the band below the emulator's arena when the session starts; the first unhinted reserve of 16 to 48 GB (Unreal Engine 5's
  small-block allocator asks for 48 x 1 GB) is answered with them, and a pool that outgrows its head grows in place while the
  space after it is free, or is refused with a `[comb]` line naming the occupant. The emulator's arena starts 1 GB higher, so the
  whole block ends below it, and is made smaller (`oversize-comb-arena-mb`, 8 GB); the space it leaves at the top is kept for that
  program's own memory, which must never lie inside its allocator's block, and the steering valve leaves that program's reserves
  alone. Heads, growth and the kept space stay out of CoreAnimation's range when it is a real one (16 GB or less). The key also
  keeps the 8 GB cage stretch free, its guard page included. `oversize-trace = 1` logs each growth and each
  pool's highest commit; `oversize-comb-head-mb`, `oversize-comb-pools` and `oversize-comb-base` tune it.
- **New:** `tests/host/check-oversize-comb.py` compiles the header and the glue on the host against a model of the views.
- **Modified:** `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` list the new keys.

### Remote control reads a game's own logs
- **Modified:** `SilverspotRemote.swift` adds `a=file&text=C:\...`: a folder's entries or a file's last 96 KB, only under AppData
  or `steamapps\common`. `BCDLiveLogServer.swift` reads `+` in a query as a space.

### Unreal games start without their bootstrap; Unreal Engine 5's allocator pools at a smaller size (both off unless a game's settings turn them on)
- **New:** `build/ntdll-unix/ios_ue_direct.h` and `ue_direct_apply` in `process_ios.c`: with `env.MADEIRA_UE_DIRECT = 1`, a program
  `<Game>.exe` whose folder holds `<Game>\Binaries\Win64\<Game>-Win64-Shipping.exe` starts as that program, with the command line
  Unreal's bootstrap would give it (`"<path>" <Game> <arguments>`). The bootstrap's Visual C++ check fails here on every start and
  runs Microsoft's 32-bit installer, which needs 4 GB windows that `oversize-comb` leaves none of. Logged as `[ue-direct]`.
- **New:** `build/ntdll-unix/ios_ue_pool.h` and `ios_ue_pool_patch` in `virtual_ios.c`: with `ue-pool-mb = 512` (or 256, 128), a
  64-bit `*-Shipping.exe` is patched in memory as it loads so that Unreal Engine 5's small-block pools (FMallocBinned3) are that
  size: each load of 0x7fffffff that a bsr or lzcnt scans and a bsf or tzcnt follows becomes (size << 1) - 1, so the 48 x 1 GB block
  becomes 24 GB at 512. Written only when 4 to 32 loads are found, all or none, never with `oversize-comb`; each load is logged
  (`[ue-pool]`). The file on disk is not changed.
- **Modified:** `SilverspotRemote.swift` adds `a=grep&text=`: the session log's lines that contain the text (the last 400), since
  `/api/log` replays only the log's end.
- **Modified:** `GameRecommendationsList.swift` lets a game's settings set `env.MADEIRA_UE_DIRECT` (0 or 1);
  `build/tools/gen-config-catalog.py` and `ConfigCatalog.generated.swift` list both keys.
- **New:** `tests/host/check-ue-direct-pool.py`, run by `build-ipa.yml`.
- **Fixed:** `ue-pool-mb` missed a load: the allocator's free path scans the register inside a loop that reuses it, and the compiler
  loads 0x7fffffff again at the loop's end, after the scan, right before the branch back. Left at 1 GB, the free path disagreed with
  the rest and the game stopped on "FMallocBinned3 Attempt to free an unrecognized small block". `ue_pool_reload` now takes a load of
  the same register after the scan when a jmp or jcc within 32 bytes after it goes back between the first load and the scan: 12 loads
  in the program that showed it, the count the player who patched the file by hand had. New check: `tests/host/check-ue-pool-reload.py`.

## 2026-12-21

### Prepare: the ahead-of-time stage no longer stops for good
- **Fixed:** `build/silverspot-aot/silverspot-aot.cpp` compiles on its main thread only, and writes `aot-progress.txt` at least once a
  second. On the device, with two workers, the first one stopped on its first block while the second was still starting: it held a FEX
  lock shared and waited for it exclusively. The progress stayed at "compiled 0" and nothing moved on screen. FEX's iOS code-buffer
  sweep treats a thread outside translated code as parked in a syscall, and a compiling worker is neither.
- **Modified:** `SilverspotAOT.swift` asks for one worker and keeps a per-game `aot-stalled.txt` mark (the app build).
- **Modified:** `SilverspotPrepare.swift` ends a stage whose count does not move for 180 s (`aotStallSeconds`), the way it ends a game
  that does not close, and marks it. The game's own run follows after the relaunch. Prepare skips the stage for that game until the
  next build.
- **Modified:** `docs/silverspot/aot.md`. New check: `tests/host/check-silverspot-prepare-stall.py`, run by `build-ipa.yml`.

### Silverspot's own rows (`recommended/recommendations.json`)
- `silverspot-ss2` v3 (Unreal Engine 5): `env.MADEIRA_UE_DIRECT = 1` and `ue-pool-mb = 512` (52.6 fps for 146 s on build 91), and
  `exe-window-mb = 160`. The Shipping program's 148 MB image did not fit the 128 MB window at 0x140000000. It was placed elsewhere at
  every start, so the translation cache, keyed by address, reused about 1 block in 10. Now it lands at the same address every time.
- `silverspot-ss1` v2: the game is Godot 4 (GL Compatibility), not Unity, so the Unity lines go. Without OpenGL 3.3 it fell back to
  Godot's own ANGLE, emulated, with frames up to 25 s apart. BCD's OpenGL is chosen on the game page: `check-opengl-ui.py` pins
  which list rows may turn it on.
- `silverspot-ss3` v2: the game is RPG Maker MZ inside Electron, and its program is not `Game.exe`. The child-arguments line goes; the
  lines that name the program go in the game's own file.
- `silverspot-ss4` v2: the guest log lines, so the next log carries Unity's own.

### The owner's list, later the same day
- **New:** Prepare shows its progress on the game's page: the stage, a bar and about how long is left (`BCDPrepareProgress`,
  `BCDPrepareProgressBlock` in `BCDGamePage.swift`). The estimate comes from each stage's rate over the last 10 minutes. The
  ahead-of-time, pipeline and shader stages add the game's own run that follows; the game's run gives its upper bound ("Up to
  12 min left"). `SilverspotPrepare.swift` measures; `SilverspotPrepareTask.swift` puts the estimate in the system's progress view
  too. `BCDFormat.duration` words it from numbers.
- **Modified:** a long press on a game's card opens the system's menu (the card lifts, the screen behind it blurs), with the card
  menu's choices (`BCDGameSystemMenu` in `BCDGlass.swift`; `BCDMenuModel.cardContent` and `choose` in `BCDMenu.swift`). It replaces the
  sheet that came up from the bottom. A controller's X, the foldable's prompts and the Classic interface keep BCD's card.
- **Modified:** the interface. A new first colour profile, Silverspot (`BCDThemes.json`): silver on near-black, dark words on the
  silver accent. Slate and the others stay in Settings › Appearance. The words drawn on the accent use its own colour (`onAccent`)
  in `BCDExtraKeyBar`, `BCDGameDLCChooser`, `BCDHUDView`, `BCDInGameMenu`, `BCDSession`, `BCDRecommendedCatalogView`,
  `BCDSettingsFeedback` and `BCDTouchEditor`. Home's bar shows JIT only while it is not on, and the airplane only while offline.
  Home's date sits under its name, not in capitals above it. Settings on an upright phone is a grouped list with the system's row
  height.
- **Modified:** the version is 1.<BCD build>.<run> (BCD 1000, run 94: 1.1000.94), and so are the release's tag and title
  (`build-ipa.yml`; `SilverspotRelease` in Info.plist). `UpdateNotice.swift` leaves BCD's once-a-day alert out of a Silverspot: it
  compared BCD's builds (1.0.1023) with Silverspot's run number and said "Silverspot 1.0.1023 is available". Silverspot's own check
  (`BCDUpdates.swift`, the home chip and Settings › Updates) reads Silverspot's releases.
- `silverspot-ss2` v4: `env.MADEIRA_PAD_EARLY_SLOT = 1`. Unreal's XInput looks for pads at its start and then only on a
  device-arrival message, which Wine on iOS does not send, and the touch controller connected after that look.
- New check: `tests/host/check-silverspot-polish.py`, run by `build-ipa.yml`. `check-silverspot-prepare-stall.py` (added the same
  day) now takes the Unreal row from version 3 on.

## 2026-12-21 (build 95)

### A touch stick that moves the mouse
- **New:** the mouse-look stick, for a game that turns its camera with the mouse and does not read the touch controller. It is
  stored as `TouchControl.mouseLook` on an unbound action (`ContentView.swift`): no switch over the stored actions changes, and a
  build before 95 reads it as an unbound control. It is drawn as `BCDTouchAction.keyStick(.mouse)`, a stick with an eye and no keys
  around its ring (`BCDTouchCore.swift`, `BCDTouchControls.swift`). `BCDTouchPress` reports the thumb's deflection, clamped to the
  ring; `BCDTouchRules.lookMotion` makes it a speed (the right stick's dead zone and rate, squared, at the player's Mouse-look
  speed); `BCDLookStick` (`BCDTouchLive.swift`) posts it as relative mouse motion 120 times a second while the thumb is off centre
  and stops when it lets go. The editor lists it with the sticks as "Mouse look", and a shared layout file carries it. Taps on the
  game still click, so one layout covers walking, looking and clicking. `tests/host/check-silverspot-look-stick.py` checks it and
  runs in `build-ipa.yml`.

## 2026-12-22 (build 97)

### The Live Logs link from the in-game menu
- **Modified:** `BCDMenuMore.swift`: Tools in the in-game menu gains a Live Logs section after Screenshot, so the link can leave the
  phone while the game runs. With a link: "Copy the Live Logs link" (iOS's Universal Clipboard gives it to a Mac on the same Apple
  Account with Handoff on) and "Send the link with AirDrop" (the share sheet with the link; a Mac opens it in its browser). With
  Live Logs off it turns them on and draws the section again as the server comes up; while they start or wait for Wi-Fi it says
  so; after a failure it offers to start them again. The log notes a copy without the link, whose key opens the log.
  `tests/host/check-silverspot-live-link.py` checks it and runs in `build-ipa.yml`.

### Building without BCD's account

BCD's GitHub account (thebcd69) no longer exists, so the build could not fetch Wine, FEX, DXMT or the dock, and could not take
the Metal Shader Converter from BCD's release. The submodules now point at public copies that carry the very commits pinned
here (a pin is the commit's hash, so the sources are unchanged), and the converter is taken from Silverspot's own last release
when BCD's is gone, with the same checks.
