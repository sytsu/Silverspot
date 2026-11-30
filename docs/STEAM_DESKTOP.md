# Steam for Windows (experimental)

*Silverspot: BCD keeps this document in its own repository but does not publish it. This copy was written for Silverspot from
`SteamDesktop.swift`, `BCDSteamDesktopLive.swift`, `BCDSteamDesktop.swift` and `tests/host/check-steam-desktop.py`.*

Valve's own Steam client, `steam.exe` with its window, store and library, in a Wine desktop. It is a separate choice beside
Silverspot Dock, off unless Settings › Silverspot Dock › Steam for Windows turns it on, and the library then shows its tile, "Steam for Windows
(experimental)". Silverspot opens it in Steam's own Steam Deck interface (`-gamepadui`) unless the card's switch says otherwise.

## The client's files

The client lives in its own folder, `C:\Program Files (x86)\Steam Desktop` (the "Steam Desktop" folder), never in Silverspot Dock's
`Steam` folder: Valve's client updates itself and would replace the pinned build the Dock host checks. `steam.exe` is fetched
and unpacked with the app's own ZIP reader, and Valve's other packages are read from Valve's public client manifest
(`steam_client_win64` on the update host: each package with its size and SHA-256) and put into the client's own `package`
folder, each file checked against the manifest. Only one HTTPS host serves them, and every redirect is checked; a download goes
on where it stopped. "Download the client's files with Silverspot first" (on by default) fetches about 260 MB more up front so that
Steam only unpacks them at its first start.

No Valve file is in Silverspot. The client is Valve's unchanged program, signed in by the player in Valve's own window; Silverspot hands it
no sign-in, no licence and no ticket.

## A session

Before a start, Silverspot waits for its own Steam connection to log off and writes the session's registry values, then starts the
Windows services first (Valve's client asks the service manager at its first step) and `steam.exe` with BCD's default options:
no friends list at start, no file check after an unclean exit, web views without the GPU, no crash uploader, no hang timeouts
under emulation, no shader work, no VR. The entry's own Launch arguments replace them when the player wrote some.

The app sets `MADEIRA_STEAM_DESKTOP_SESSION = 1` for a Steam for Windows session and unsets it for every other launch;
`WineProcessBridge.m` then publishes no fixed Steam game identity. The session's settings are written to
`bcd-steam-desktop.cfg` at every start, for that session alone:

```
pool = 1152
pool-split = 1
pool-low = 1
swap-mb = 2048
swap-mode = 2
swap-images = 1
avail-phys = 1
avail-phys-cef-mb = 900
env.MADEIRA_X64_IMAGE_NOCOPY = 1
env.MADEIRA_SC_PA_POOLS = 2
env.MADEIRA_CEF_POOL_IMAGES = steamwebhelper.exe
env.MADEIRA_BG_QOS_PROCS = steam.exe;steamwebhelper.exe;steamservice.exe
env.MADEIRA_GDI_SHARED_SECTION = 1
env.MADEIRA_WOW_MIN_FREE_GB = 2
env.MADEIRA_WOW_PLACEHOLDER_SLOTS = 1
env.MADEIRA_WOW_HOLD_FOR = C:\Program Files (x86)\Steam Desktop\steamapps\common\
env.MADEIRA_WOW_HIGH_SIDE_CAP = 1
```

`pool = 1152` is the JIT pool at its largest: Steam's processes filled a 592 MB pool and its web helper then restarted in a loop.
The others keep Chromium's memory in check, give the 64-bit web helper its PartitionAlloc pools, run Steam's processes at utility
priority while a game presents, and keep a 32-bit window free for the 32-bit programs Steam starts (its service and 32-bit
games). The reasons, with the builds that showed them, are in `SteamDesktopProfile` (SteamDesktop.swift). The entry's own
settings come after these, so they win.

## Logs

Log tag `[steam-desktop]`: the switch, the install and its packages, the library entry, each start's arguments (BCD's defaults
as "default", the player's own text only as the known options it holds), and what the session's log says about Steam's
processes, windows, memory and the JIT pool (`SteamDesktopWatch`). Words a log must not carry (an account name) are never
written.

## Checks

`tests/host/check-steam-desktop.py` compiles `SteamDesktop.swift` with `SteamRuntime.swift` on the host and checks the folder,
the entry, the switch, the command line, the manifest, the installer, the profile and the registry values.
