<p align="center">
  <img src="assets/readme/silverspot-icon.png" width="128" alt="Silverspot">
</p>

<h1 align="center">Silverspot</h1>

<p align="center">
  <b>Windows games on iPhone and iPad.</b><br>
  A fork of <a href="https://github.com/thebcd69/bcd-games">BCD</a>, kept up to date with it automatically.<br>
  <sub>Alpha, like BCD: many games run, many do not yet.</sub>
</p>

<p align="center">
  <a href="https://github.com/sytsu/Silverspot/releases/latest/download/Silverspot.ipa"><b>Download the IPA</b></a>
  &nbsp;·&nbsp; <a href="#install">Install</a>
  &nbsp;·&nbsp; <a href="#what-silverspot-adds">What Silverspot adds</a>
  &nbsp;·&nbsp; <a href="#roadmap">Roadmap</a>
  &nbsp;·&nbsp; <a href="#to-do">To do</a>
  &nbsp;·&nbsp; <a href="#games">Games</a>
  &nbsp;·&nbsp; <a href="#credits">Credits</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-alpha-orange" alt="Alpha">
  <img src="https://img.shields.io/badge/iOS-18%2B-blue" alt="iOS 18+">
  <img src="https://img.shields.io/badge/license-GPL--3.0-green" alt="GPL-3.0">
  <img src="https://img.shields.io/badge/graphics-Metal-lightgrey" alt="Metal">
</p>

<table>
  <tr>
    <td><img src="docs/screenshots/iPhone_17_Pro_Max--home--portrait.jpg" alt="Home"></td>
    <td><img src="docs/screenshots/iPhone_17_Pro_Max--library--portrait.jpg" alt="Library"></td>
    <td><img src="docs/screenshots/iPhone_17_Pro_Max--game-367520--portrait.jpg" alt="A game's page"></td>
    <td><img src="docs/screenshots/iPhone_17_Pro_Max--downloads--portrait.jpg" alt="Downloads"></td>
  </tr>
</table>

Silverspot runs Windows PC games on iOS and iPadOS. Wine provides Windows, FEX runs x86 and x64 code on Apple's chips,
and DXMT plus BCD's Direct3D 12 runtime draw with Metal. It is a Steam app: it signs in to Steam, downloads the
games you own, and starts them directly or through Valve's own Steam client.

All of that is [BCD](https://github.com/thebcd69/bcd-games) by thebcd69, itself a fork of
[Madeira](https://github.com/willfaust/Madeira). Silverspot keeps everything BCD does and adds the list below. Every
change to BCD's files is listed, dated, in [CHANGES-Silverspot.md](CHANGES-Silverspot.md).

**State, 7 December 2026.** The download is still
[v0.1.721.26](https://github.com/sytsu/Silverspot/releases/tag/v0.1.721.26) from 2 December. Everything dated 4 December in
CHANGES-Silverspot.md is on `main` but not in a release yet: Steam only, the launch timeline, Siri and Spotlight, DLSS on MetalFX
and the rest. The IPA builds of 4 December never got a macOS runner (see [To do](#to-do)). The speed work of the
[roadmap](#roadmap) is on branches, waiting for a pass on a device.

## What Silverspot adds

**Looks**
- **Artwork by title.** A game with no pictures (added from Files) gets its cover, banner
  and logo from Steam's public store, matched by title. Only confident matches are used.
- **Your own pictures.** Choose a game's cover, banner and logo from Files on its page, and remove them again.
- **Pinch to zoom** the library's cover grid.
- **The app icon in other colours** (Settings › Appearance › App icon): eight single colours and ten prints.

**Playing**
- **Touch like a Steam Deck.** Touch is the default pointer mode: a finger presses where it touches, drags, and
  lets go when it lifts, as on the Deck's screen. The trackpad mode is still in Settings.
- **The Steam Deck interface.** Steam for Windows opens in Steam's own Deck interface, the one SteamOS shows
  (a switch turns it back to the desktop window).
- **Speed profiles** (Accurate, Standard, Fast, Fastest, Battery) and a **Renderer** section on each game's
  Options: Direct3D 8 through d3d8to9, DirectDraw through cnc-ddraw, the 64-bit Direct3D 9 route, DXMT fixes,
  Unity texture compression, Metal call batching and more.
- **Faster loading.** BCD's directory-lookup cache is on by default: games that probe thousands of files while
  loading get through them faster (`env.MADEIRA_DIRCACHE = 0` in bcd.cfg turns it off). The Wine server names an open
  file in one call instead of a check per folder, and KosmicKrisp's shader cache lives where iOS does not empty it.

**Saves**
- **Local saves**, on by default (Settings › Accounts): every game's saves are backed up on the device when it
  closes, in Files › Silverspot › Save Backups, and any backup can be put back from the game's page.
- **Steam Cloud or this device only**, per Steam game: "This device only" keeps Steam Cloud away from that game.

**Getting started**
- **Offline mode** (Settings › Accounts, or the airplane button): installed games start with no Steam sign-in
  round trip, no Steam Cloud check and no store refresh. It turns on by itself when there is no connection.
- **JIT on cellular data, no shortcut needed:** Enable JIT waits while you turn Cellular Data off in Control
  Center, turns JIT on, then tells you to turn it back on. `silverspot://enable-jit` does it from a Home Screen shortcut.
- **Files & Mods** on every game's page: browse the game's folder and C:, edit .ini and .cfg files (the original
  is kept), and turn mods (.zip, .7z or a folder) on and off with a switch. Mod-loader DLLs are found and loaded
  with one tap.
- **Share setup / Import setup:** a game's settings as a file to send to someone else.

**Starting faster**
- **The translation cache**, on by default (Settings): FEX keeps every block of x86 code it has translated, so a game's
  next start skips translating the code it ran before.
- **Translated code is kept as ARM64 code**, on by default: a block a game ran before is placed, not translated again.
  Silverspot compares kept code on your device before it uses it, and a game whose start goes wrong with it starts plain
  next time by itself.
- **Translate ahead of time.** Prepare translates a 64-bit game's code from its files before the game ever runs, so its
  first start already runs on kept code. A 32-bit game runs on kept code from its second start.
- **Shaders and pipelines kept and made ahead**, on by default: DXMT's shaders for 64-bit games, Direct3D 12 pipelines,
  and shaders Prepare finds in a game's files.
- **Prepare for a fast start**, on each game's page: Silverspot does the first start for you. You can lock the phone;
  the game keeps running with its sound off, and Silverspot closes it once it stops translating new code (3 to 20
  minutes). It can also run by itself after a Steam download.
- **Launch timeline.** Every start is timed from Play to steady frames (Wine, Steam sign-in, shaders, first frame).
  The starting screen names the stage; the game's page shows the last start.
- **Prepare in the background.** On iOS 26 Prepare runs as a system background task, with its own progress view and Cancel.
- **Skip intro videos** for games that support it (`-novid` for Source games, or a game's own rule).
- **Getting ready after an iOS update:** after an iOS or GPU change a game's page offers Prepare before the next start.
- **Caches out of backups.** Games, downloads and caches stay out of iCloud and computer backups; saves stay in.

**Steam**
- **Steam only.** GOG, Epic Games, itch.io, EA, Amazon and the Windows launchers are gone from the app.
- **Download pace** for Steam downloads (`env.SILVERSPOT_DOWNLOAD_CONCURRENCY` in bcd.cfg).
- **Shortcuts, Siri and Spotlight:** Play Game, Continue Last Game, Prepare Game and Enable JIT, and the installed
  games in Spotlight, and the last three games played on the app icon's long press.

**Experimental, off until turned on** (bcd.cfg or a game's Options)
- **Graphics: Automatic** picks the Direct3D route per game (`graphics-auto = 1`).
- **The Vulkan route**, per game in Graphics, where the device can run KosmicKrisp: Direct3D 8 to 11 through DXVK and
  Direct3D 12 through vkd3d-proton.
- **DLSS on MetalFX** (`dlss-metalfx = 1`) and **OptiScaler** as a per-game download (`optiscaler = 1`).
- **Startup read-ahead** (`readahead = 1`) and **compatibility reports** (`compat-reports = 1`).
- **Faster x86 emulation:** upstream FEX's quicker PMULHRSW is always on; its inline PCMPxSTRx and 64-bit division
  are behind `env.MADEIRA_FEX_PCMPX_INLINE = 1` and `env.MADEIRA_FEX_INLINE_DIV = 1`.

**Kept current**
- **BCD's updates, automatically.** Every six hours Silverspot merges BCD's newest source, renames it to Silverspot, and builds
  a new IPA as a [GitHub release](https://github.com/sytsu/Silverspot/releases). Silverspot's Settings › Updates checks these
  releases. A change that needs a person opens an issue instead.

## Roadmap

The roadmap ("Translate once, play smooth") is in `main`. Its goal: translate a game's code once, keep the result, and have
shaders ready before the game asks. None of it has been tried on a device yet; each step's page says how to try it and what its
limits are.

**On by default** (Settings › Storage › Faster starts › Faster starts for every game; `fast-starts = 0` in bcd.cfg turns them
off). Kept code is compared on your device before it is used, and a game whose start goes wrong starts plain next time by itself:
[fast-starts.md](docs/silverspot/fast-starts.md).

| Step | What it does | Page |
|---|---|---|
| M1 | Counters for every start and session: translation time, cache hits, shader conversion, slow frames and what caused them. `tools/silverspot-bench.py` compares two starts. | [measurement](docs/silverspot/measurement.md) |
| E1 | Names a game's engine and the open-source libraries in its folder, on its page. | [engine-classifier](docs/silverspot/engine-classifier.md) |
| C3, C4a | The translation cache keeps the ARM64 code FEX made, relative to its EXE or DLL. A kept block is placed instead of translated. | [native-cache](docs/silverspot/native-cache.md) |
| C4b, C4c | Prepare translates a 64-bit game's code before it ever runs: block starts read from its files, plus the blocks earlier starts ran. | [aot](docs/silverspot/aot.md), [static-map](docs/silverspot/static-map.md) |
| S5 | DXMT's shader cache for 64-bit games and Direct3D 12 pipeline archives. | [cache-switches](docs/silverspot/cache-switches.md) |
| S6 | Direct3D 12 pipelines are written down while a game plays; Prepare compiles them again, for example after an iOS update. | [pipeline-manifest](docs/silverspot/pipeline-manifest.md) |
| S7 | Prepare finds a game's Direct3D 10 and 11 shaders in its files and converts them before the first start. | [shader-scavenger](docs/silverspot/shader-scavenger.md) |
| S4 | Counts pipelines that share shaders, to decide S8. | [metal4-unspecialized](docs/silverspot/metal4-unspecialized.md) |
| R1 | One line of advice on the game page from the last sessions' numbers, with a one-tap fix. | [stutter-advice](docs/silverspot/stutter-advice.md) |

**Behind `experimental-speed = 1`** (Settings › Storage › Faster starts › Experimental speed-ups). These swap parts of a game for
native ones; each goes back by itself for a game whose start crashes on it.

| Step | What it does | Page |
|---|---|---|
| N1 | Wine's native ARM64EC C runtime for 64-bit games. | [crt-lane](docs/silverspot/crt-lane.md) |
| N2 | ARM64EC builds of SDL2, OpenAL Soft, FAudio and zlib in place of a game's x64 copies. | [middleware](docs/silverspot/middleware.md) |
| N3 | A game's own Windows ARM64 build from Steam, where it ships one. | [steam-arm64](docs/silverspot/steam-arm64.md) |
| N4 | .NET 5+ games on Microsoft's ARM64 runtime. | [dotnet-lane](docs/silverspot/dotnet-lane.md) |
| N7 (Godot) | A Godot game's data on Godot's official ARM64 build of the same version. | [godot-lane](docs/silverspot/godot-lane.md) |
| R2 | Frame caps the display paces evenly (30, 40, 60, 120). | [frame-pacing](docs/silverspot/frame-pacing.md) |

**Opt-in on its own:** S9, draws skipped while their pipeline compiles (`async-pipelines`,
[async-pipelines](docs/silverspot/async-pipelines.md)).

**Written up, not built:** N0 (native JIT memory inside Wine, [jit-memory](docs/silverspot/jit-memory.md)); N5 (Unity's Mono,
no-go for now, [unity-mono](docs/silverspot/unity-mono.md)); N7 for LÖVE (blocked: no ARM64EC LuaJIT,
[love-native](docs/silverspot/love-native.md)); R3 (translation on idle cores: its gate is built, the translation waits for
device numbers, [speculative-translation](docs/silverspot/speculative-translation.md)); S8 (waits for S4's count); S10
([shader-delivery-spikes](docs/silverspot/shader-delivery-spikes.md)).

## To do

- **A device pass.** Nothing above has run on a device. [fast-starts.md](docs/silverspot/fast-starts.md) has the first steps;
  [device-test-protocol.md](docs/silverspot/device-test-protocol.md) has the rest.
- **Translating 32-bit games ahead of time.** On iOS the 32-bit guest lives in a relocated 4 GB window inside FEX's WOW64 module,
  so mapping a game's files there without running it needs work on a device. Until then a 32-bit game's first session is its
  translation session; from the second start it runs on kept code.
- **C4c's shared maps:** a map of the code a game ran, shared per Steam build with consent.
- **R3 and S8**, once device numbers say they are worth building.
- **N7 for LÖVE:** an ARM64EC LuaJIT.
- **FEX:** rebase on upstream 2611.1.
- **Turn on GitHub Issues** for this repository. The issue links below need it.

## What you need

- **iPhone or iPad on iOS / iPadOS 18 or later, with an A13 chip or newer.** Games with geometry shaders or
  tessellation need an A14 or newer; the heaviest games need an A17 Pro or M-series chip and plenty of memory.
- **JIT.** iOS 26 or later on A15 / M2 and newer: the built-in helper or StikDebug. iOS 18, and iOS 26 on older
  chips: StikDebug, with "Always Run Scripts" on. iOS 27: every device is treated as a TXM device, so StikDebug runs
  Silverspot's script without that switch. Settings › JIT › Diagnostics shows the method the last Enable JIT used and
  why it last failed.
- **A way to install the IPA:** SideStore, AltStore, LiveContainer or your own signing. GetMoreRam adds the
  Increased Memory Limit entitlement for big games.
- **Room:** each game needs its full install size on the device.

Silverspot has its own bundle ID (`com.sytsu.silverspot`), so it installs beside BCD rather than over it.

## Install

1. Download [`Silverspot.ipa`](https://github.com/sytsu/Silverspot/releases/latest/download/Silverspot.ipa) from the latest
   [release](https://github.com/sytsu/Silverspot/releases).
2. Install it with SideStore, AltStore or LiveContainer.
3. Open Silverspot. Setup walks you through JIT, LocalDevVPN, Steam and the extra runtimes.

With a free Apple ID only three sideloaded apps stay active at once; LiveContainer runs more inside one. See
[BCD's notes](https://github.com/thebcd69/bcd-games#free-apple-id) for a typical setup.

## Games

Silverspot runs what BCD runs. The games with tuned settings, and the long list seen running in testers' logs, are in
[BCD's README](https://github.com/thebcd69/bcd-games#games). How well a game runs varies a lot with the device,
the iOS version and the settings.

## Reporting a problem

A crash, freeze or iOS closing the game starts **auto-tune**, which suggests a fix: close Silverspot, open it again and
start the game again until it is done. If it gives up, its message offers **Send Log**. For a problem that is
Silverspot's own (anything in [What Silverspot adds](#what-silverspot-adds)), open an [issue](https://github.com/sytsu/Silverspot/issues)
once Issues are on (see [To do](#to-do)).

## Building

The IPA is built by [.github/workflows/build-ipa.yml](.github/workflows/build-ipa.yml) and the scripts under
`build/` and `tools/`. [tools/silverspot-sync.py](tools/silverspot-sync.py) and
[.github/workflows/silverspot-sync.yml](.github/workflows/silverspot-sync.yml) bring in BCD's changes;
[tools/silverspot-brand.py](tools/silverspot-brand.py) renames the text the player reads. The interface preview and its
screenshots are [.github/workflows/silverspot-preview.yml](.github/workflows/silverspot-preview.yml).

## License

Silverspot is free software under the GNU General Public License, version 3 ([LICENSE](LICENSE)), with the Madeira
Converter Exception ([LICENSE-EXCEPTION.md](LICENSE-EXCEPTION.md)). BCD's files (marked "BCD Material") are under
version 3 only, with additional terms under section 7 ([LICENSE-BCD.md](LICENSE-BCD.md)): **Includes work from
BCD by thebcd69 (https://github.com/thebcd69/bcd-games).** Their copyright lines are kept, and every file Silverspot
changed is listed in [CHANGES-Silverspot.md](CHANGES-Silverspot.md). Third-party components and their licences:
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). There is no warranty.

No Microsoft software is in the package: the Visual C++ runtime is downloaded from Microsoft inside the app after
you accept its terms, and Wine Mono comes from WineHQ the same way.

Steam and the Steam Deck are trademarks of Valve Corporation.
Windows, DirectX and Direct3D are trademarks of Microsoft. Apple, iPhone, iPad, iOS
and Metal are trademarks of Apple Inc. Silverspot is an independent project, not affiliated with or endorsed by any of
them, or by the authors of BCD or Madeira.

## Credits

**BCD** by thebcd69 and its contributors ([thebcd69/bcd-games](https://github.com/thebcd69/bcd-games)), which Silverspot
is built on; its full credits are in [BCD's README](https://github.com/thebcd69/bcd-games#credits) and in the app.

**Madeira** by Will Faust ([willfaust](https://github.com/willfaust)) and its contributors, and **Porthole**
([tylerkaska112/Porthole](https://github.com/tylerkaska112/Porthole)) by The Porthole authors. Every file, author
and source is listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

**The projects underneath:** [Wine](https://www.winehq.org), [FEX-Emu](https://github.com/FEX-Emu/FEX),
[DXMT](https://github.com/3Shain/dxmt) by Feifan He (3Shain) with the Direct3D 9 frontend by David Acevedo
(dacevedo12), rpmalloc, StikDebug, StikJIT, idevice, FreeType, and every library in THIRD-PARTY-NOTICES.md.
