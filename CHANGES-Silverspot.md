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
