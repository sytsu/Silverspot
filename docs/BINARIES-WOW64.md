# The i386 DLL farm (32-bit Windows binaries)

*Silverspot: BCD keeps its binary inventory in its own repository but does not publish it. This part of it was written for Silverspot from
`WineProcessBridge.m`, `build/wine-i386/build.sh` and `tests/host/check-system32-x86-tools.py`; it lists what those name.*

`app/Madeira/i386-windows` is the farm of Wine's 32-bit PE modules, built by `build/wine-i386/build.sh` (docs/WOW64.md) and not
committed. A 32-bit program runs as WoW64 with these modules in `syswow64`; the 64-bit farms are `aarch64-windows` and
`arm64ec-windows`. The farm deliberately leaves out `winevulkan.dll` and `vulkan-1.dll`, which live in
`app/Madeira/vulkan/i386-windows` (docs/VULKAN.md).

## Command-line tools linked into system32

The 26 i386 command-line tools below ship in the i386 farm only, never in a 64-bit farm. With `env.MADEIRA_SYSTEM32_X86_TOOLS`
on, each is linked into `C:\windows\system32` where that name is absent (a real file, or another place's link, stays); at 0 BCD's
links go and nothing else is touched. Not listed on purpose: `msiexec.exe` (its own switch, `MADEIRA_MSIEXEC_SYSTEM32`),
`regsvr32.exe`, `rundll32.exe` and the service tools (`sc.exe`, `net.exe`, `schtasks.exe`, `shutdown.exe`).

| File | What |
|---|---|
| `i386-windows/attrib.exe` | Wine's attrib for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/cacls.exe` | Wine's cacls for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/cscript.exe` | Wine's cscript for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/expand.exe` | Wine's expand for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/fc.exe` | Wine's fc for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/find.exe` | Wine's find for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/findstr.exe` | Wine's findstr for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/hostname.exe` | Wine's hostname for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/icacls.exe` | Wine's icacls for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/ipconfig.exe` | Wine's ipconfig for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/ping.exe` | Wine's ping for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/reg.exe` | Wine's reg for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/robocopy.exe` | Wine's robocopy for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/sdbinst.exe` | Wine's sdbinst for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/setx.exe` | Wine's setx for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/sort.exe` | Wine's sort for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/subst.exe` | Wine's subst for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/systeminfo.exe` | Wine's systeminfo for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/taskkill.exe` | Wine's taskkill for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/tasklist.exe` | Wine's tasklist for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/timeout.exe` | Wine's timeout for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/where.exe` | Wine's where for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/whoami.exe` | Wine's whoami for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/wmic.exe` | Wine's wmic for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/wscript.exe` | Wine's wscript for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |
| `i386-windows/xcopy.exe` | Wine's xcopy for i386, linked into system32 by `MADEIRA_SYSTEM32_X86_TOOLS` where the name is absent |

## Other 32-bit modules from outside Wine

| File | What |
|---|---|
| `i386-windows/d3d8to9.dll` | crosire's d3d8to9 (BSD 2-Clause, `third-party/d3d8to9`), linked as `syswow64\d3d8.dll` only for a game whose file says `env.MADEIRA_D3D8 = d3d9` |
| `i386-windows/cnc-ddraw.dll` | cnc-ddraw (`tools/build-cnc-ddraw-dll.sh`), next to Wine's `ddraw.dll`, which stays the default; linked as `syswow64\ddraw.dll`, only for a game whose file says `env.MADEIRA_DDRAW = cnc` |
