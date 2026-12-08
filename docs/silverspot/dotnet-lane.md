<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08): roadmap N4, the .NET lane. -->
# The .NET lane (roadmap N4)

A .NET 5 or later game that relies on an installed runtime ("framework-dependent") ships three parts:
- its code as IL (`<Game>.dll`);
- a `<Game>.runtimeconfig.json` that names the runtime it needs;
- a `<Game>.exe`, which is only Microsoft's small x64 launcher.

That launcher loads Microsoft's x64 runtime, so today the runtime, its JIT and everything they compile run emulated. This lane
starts **Microsoft's ARM64 .NET host** (`dotnet.exe`) on the game's assembly instead. The runtime, the JIT and the game's code then
run natively in Wine's aarch64-windows core, the same core BCD uses for any ARM64 program (`madeira_target_is_native_arm64` in
`WineProcessBridge.m`).

Code: `app/Madeira/SilverspotDotnetLane.swift`. Check: `tests/host/check-silverspot-dotnet-lane.py`. Log tag: `[dotnet-lane]`.

## The switch

`engine-lane`, the same switch as the Godot lane (`docs/silverspot/godot-lane.md`). It goes in a game's own settings, where it wins,
or in `bcd.cfg`:

| Value | What happens |
| --- | --- |
| *(unset)* | Automatic: `native` with `experimental-speed = 1`, otherwise `emulated`. `passedFamilies` is empty until a device pass. |
| `native` | Uses the lane when the game qualifies. |
| `emulated` | The game's own launcher, as before. |

The game page's Faster starts section shows a ".NET runtime" row. It says one of these:
- Emulated, with the reason;
- Download .NET x.y for ARM64 (an action);
- Native;
- Try again, after a fall back.

## When a game qualifies

The engine classifier (roadmap E1) must say .NET, FNA or MonoGame, and all of these must hold. Otherwise the game stays emulated and
the row says why.

1. There is a `runtimeconfig.json`. Without one, the game is a .NET Framework program; see below.
2. The game is not self-contained. With `includedFrameworks`, it brings its own x64 runtime.
3. It needs `Microsoft.NETCore.App` and nothing else. WinForms and WPF (`Microsoft.WindowsDesktop.App`) and ASP.NET need further
   runtimes, which this lane does not download.
4. The version is 5.0 or later. Microsoft publishes Windows ARM64 runtimes from .NET 5 on.
5. The main assembly (`<runtimeconfig name>.dll`) is IL built for any CPU, or for ARM64. "32-bit preferred" still loads as 64-bit.
6. Nothing in the program's folder is x64-only IL, 32-bit-only IL, mixed-mode C++/CLI or native non-ARM64 code. This includes
   `steam_api64.dll` and the SDL2, FNA3D and FAudio libraries. NuGet's `runtimes/win-x64/native/*.dll` files also block the game
   unless `runtimes/win-arm64/native/` has the same file; the ARM64 host then picks those up by itself.
7. The game starts directly, as for the Godot lane. A start through Steam's client runs whatever Steam starts.

## The runtime

1. The lane reads Microsoft's release list: `https://builds.dotnet.microsoft.com/dotnet/release-metadata/<major.minor>/releases.json`.
2. From it, it takes the latest runtime of the game's major.minor (`latest-runtime`). The default roll-forward picks that patch.
3. The download is that release's `dotnet-runtime-…-win-arm64.zip`, from Microsoft's hosts only, about 30 MB.
4. The zip's SHA-512 must match the list.
5. The zip is unpacked with Silverspot's zip reader (`ItchArchive`).
6. The lane checks that `dotnet.exe` is an ARM64 program and that `shared/Microsoft.NETCore.App/<version>/` is there.
7. The runtime goes to `C:\silverspot\engines\dotnet\<major.minor>\` and is excluded from backups.

The game page's row downloads it, and so does Prepare, as its first stage. Prepare's Stop cancels the download. .NET is MIT-licensed.

## At a start

The lane does this before Wine starts, after the Godot lane. It only does it when the start is the game's own program, not the Wine
desktop, a batch file or the services batch.

| | The game's own start | On the lane |
| --- | --- | --- |
| Program (`MADEIRA_EXE`) | the game's x64 launcher | `C:\silverspot\engines\dotnet\<major.minor>\dotnet.exe` |
| Arguments (`MADEIRA_ARGS`) | the game's own | `"<game folder>\<Game>.dll"`, then the game's own |
| Working folder (`MADEIRA_WORKDIR`) | the game's folder | the game's folder |
| `DOTNET_EnableWriteXorExecute` | not set | `0`, for this start only |

`DOTNET_EnableWriteXorExecute=0` is there because the N0 spike (`docs/silverspot/jit-memory.md`) predicts that CoreCLR's
double-mapped code heap does not work inside Wine on iOS. With it off, CoreCLR's code heap is plain RWX memory. That memory works
through the JIT pool's store emulator: slow writes, but correct.

A start on the lane that crashes, or that ends by itself before its first frame, falls back to the game's own launcher until Try
again. This is the same rule as the other lanes.

## .NET Framework programs (IL-only executables)

Upstream Wine already runs an AnyCPU IL-only executable as a process of the native machine, which here is ARM64. The roadmap also
tracks Wine MR 11557, which runs such programs as ARM64EC. BCD's wineserver (`build/wineserver/mapping_ios.c`, `ios_native_has_mscoree`) withholds that
while `aarch64-windows` has no `mscoree.dll`. That file comes from Wine Mono, which has no ARM64 build. Until then such programs run
as 32-bit WoW64 processes on the i386 Wine Mono. Nothing in this lane changes that.

When an ARM64 Wine Mono arrives (track Wine Mono's releases and BCD's Wine), its `mscoree.dll` in `aarch64-windows` turns the native
path back on by itself. Its interpreter, or its JIT once N0's design is built, then runs those games natively.

## Honest limits

- **Not tried on a device.** Whether Microsoft's ARM64 runtime starts in this iOS Wine at all is the first thing a device test
  answers (`[dotnet-lane]` and the game's own log).
- **Few games qualify today.** Most FNA, MonoGame and Steam games bring native x64 libraries (SDL2, FNA3D, FAudio,
  `steam_api64.dll`). N2's middleware builds are ARM64EC, which an ARM64 process cannot load. An ARM64 (or ARM64X) set of those
  libraries is the step that makes this lane reach most .NET games.
- **Self-contained games stay emulated.** They ship x64 copies of the runtime's own assemblies beside the game. Running them on our
  runtime without changing the game's folder needs more work.
- **The JIT is slow.** CoreCLR's JIT writes code through the store emulator, until N0's RW alias query is built. A game that JITs a
  lot at start may start slower than the emulated x64 runtime, which writes its code through FEX's own path. It should run faster
  once warm.
- **Possible missed fall backs:** the first-frame rule uses Silverspot's present count.
