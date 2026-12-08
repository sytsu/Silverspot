<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-07): roadmap N0 spike, native JIT memory inside Wine. -->
# Native JIT memory inside Wine (roadmap N0, spike)

This is a spike. It changes no code and adds no switch. It records how BCD's Wine on iOS handles `PAGE_EXECUTE_*` today, what that
means for the native runtimes the later briefs need (CoreCLR, Mono, LuaJIT), and a design for what is missing.
`tests/host/check-silverspot-jit-memory.py` pins every anchor cited here, so a BCD sync that moves one fails the check and flags
this page as stale.

Everything below comes from reading the code. None of it has been run on a device for this spike.

## The pool

- The app reserves one **dual-mapped JIT pool** before Wine starts (`app/Madeira/JITAllocator.h`: `jit_region_create`,
  `jit_region_rw_ptr`, `jit_region_rx_ptr`). The pool has two views of the same pages: an RX view that the debugger blessed, and an
  RW view at another address. On TXM devices (which ones: `docs/silverspot/jit-ios27.md`), write and execute **must** use different
  addresses. A page cannot be both writable and executable at one address, and you cannot `mprotect` a page to executable.
- It hands Wine the pool through `WINE_IOS_JIT_RX`, `WINE_IOS_JIT_RW` and `WINE_IOS_JIT_SIZE`, plus `WINE_IOS_JIT_HOLE` when the
  pool is split. `ntdll-unix` reads these once, in `mprotect_exec`, and exports them as `ios_jit_rx_base_global`,
  `ios_jit_rw_base_global` and `ios_jit_pool_size_global` for the signal handler.

## How `PAGE_EXECUTE_*` is serviced

Every executable protection request ends up in `mprotect_exec` (`build/ntdll-unix/virtual_ios.c`). Plain `mprotect(PROT_EXEC)` is
refused on iOS, so the function chooses one of these paths:

1. **Write without execute** (`PAGE_READWRITE` on code that already ran) uses `vm_protect` read+write. It falls back to
   `VM_PROT_COPY` only when the maximum protection refuses writes (ml391). This path matters here because `VM_PROT_COPY` would
   quietly disconnect a `MAP_SHARED` section view from its section.
2. **Pages that are data to the host:**
   - A 32-bit guest image page (ml1030) and guest x86 RWX data (`ios_guest_anon_rwx_is_host_data`) get plain read/write and no
     execute. FEX translates them, so the host never runs them.
   - For Wine Mono's 32-bit RWX, and for Unity's own Mono when `MADEIRA_WOW_UNITY_PLAIN=1` is set, the trigger is
     `ios_wow_note_image`.
   - `MADEIRA_X64_RWX_PLAIN=1` does the same for 64-bit x86 RWX views of 64 KB or more.
3. **PE images** (an `MZ` header below the request whose view reaches it, ml348 and round 624) have their code section **copied
   into the pool**.
   - The image then runs from the pool's RX address.
   - Wine's entry points are translated with `ios_jit_translate_addr`.
   - FEX's ARM64EC exit thunk translates PE addresses to pool addresses through `IosJitAlias.cpp` (256 entries).
4. **Anonymous RWX** covers everything else with execute. Examples are FEX's 16 MB `CodeBuffer` and a native JIT's code heap.
   1. Wine takes a slot from the pool (`ios_anon_pool_offset`).
   2. It copies any existing bytes into the slot's RW view and invalidates the instruction cache.
   3. It calls `vm_remap(... VM_FLAGS_FIXED | VM_FLAGS_OVERWRITE ...)` to put the slot's RX view over the caller's address, then
      `vm_protect` read+execute.
   4. It records the mapping from the caller's address to the RW view with `ios_jit_anon_alias_add`; the table holds
      `IOS_JIT_MAX_ANON_ALIASES` = 4096 entries.
   5. For an ARM64EC view, it calls `set_arm64ec_range`.
   - A later request for an address that is already live only changes the protection (ml625). It never puts a new slot under the
     address.
5. **Writes into that code** fault, because the caller's address is now read+execute. The store emulator in
   `build/ntdll-unix/signal_arm64_ios.c` looks the address up with `ios_jit_anon_alias_lookup`. It then does the store through the
   RW view and returns past the instruction.

In short, a native JIT inside Wine **works today, but slowly**. Every code write costs a Mach exception, a decode and an emulated
store. The emitter has no way to learn its RW address and write there directly. Only Wine's Unix side can see
`ios_jit_anon_alias_lookup`, and no Windows API exposes it.

## What that means for each runtime

| Runtime | Today | Why |
| --- | --- | --- |
| LuaJIT (traces, `mcode`) | Works, slowly. Every `mcode` write is an emulated store. | `mcode` is `VirtualAlloc` RWX, so it takes path 4. Patching and linking traces writes code all the time. |
| Mono JIT | Works, slowly. The same cost on every method compile and patch. | Mono's code manager also uses anonymous RWX. |
| CoreCLR, W^X off (`DOTNET_EnableWriteXorExecute=0`) | Like Mono. | Anonymous RWX. |
| CoreCLR, W^X on (the default since .NET 7) | **Probably broken.** | The two views are explained below. |

CoreCLR's W^X mode creates one section and maps it twice, as an RW view and an RX view at different addresses. That is exactly
what TXM needs.

1. The RX view's exec request reaches path 4.
2. Path 4 replaces the RX view with a private copy from the pool.
3. Code that CoreCLR later writes through its RW view goes to the section and never appears in the pool copy, so CoreCLR runs stale
   code.

`map_file_into_view_ex` maps a non-image section view `MAP_SHARED`, without execute. Nothing on that path recognizes a section that
is already mapped writable elsewhere, so the code does not prevent this. A device test (below) should confirm it before anyone
builds on it.

## Design

### A. Executable section views backed by the pool (for CoreCLR W^X)

1. **`NtCreateSection`:** when the section is anonymous (backed by the pagefile, `SEC_COMMIT`), may be executable
   (`PAGE_EXECUTE_READWRITE` maximum protection) and the pool has room, reserve a pool slot for the section and remember it on the
   section's Unix side. Do it lazily, so that no slot is used until the first executable view.
2. **`NtMapViewOfSection`:**
   - A view that asks for **write** gets the slot's **RW** pages remapped (`vm_remap`, shared, not a copy) at the view address.
   - A view that asks for **execute** gets the slot's **RX** pages.
   - Both views then hold the same physical pages, so CoreCLR's double mapping works with no change to CoreCLR.
3. **Unmapping** a view leaves the slot alone. Closing the last handle and unmapping the last view frees it. That needs a release
   inside a process: today the pool's free list (task #25) only gets a range back when its pseudo-process exits.
4. **Limits:**
   - The pool is finite: 896 MB by default, less on a Dock or compact launch (`ContentView.swift`). A section that does not fit keeps today's behavior and logs it.
   - A section shared across processes cannot be backed this way, because the pool belongs to one process. Executable shared
     sections across processes are rare, and they keep today's path.

The switch, when this is built, is `jit-section-views = 0/1` in `gen-config-catalog.py`, off by default and under
`experimental-speed`. It needs a device pass before it is turned on.

### B. An RW alias query (for LuaJIT, and to speed up Mono)

- Export one function from ntdll: `__wine_ios_jit_rw_alias(const void *rx, size_t len) -> void *`.
  - It returns the RW address for a range in the pool or the alias table, and NULL otherwise.
  - Its Unix side is `ios_jit_anon_alias_find_cover`, which already exists.
- **LuaJIT** gets a small `mcode` patch:
  - In `lj_mcode.c`, `mcode_alloc_at` records `rw = __wine_ios_jit_rw_alias(p, sz)`.
  - The emitter (`lj_asm`, `lj_mcode_patch`) writes at `p - rx + rw` when `rw` is set, and directly otherwise.
  - This is the same idea as FEX's alias table. It is a build-time patch script under `tools/`, not a commit into a submodule.
- **Mono** has a single choke point (`mono_codeman_*` and `mono_arch_patch_code`). The same query removes the emulated stores
  there.
- Builds without the export (desktop Wine, older Silverspot) look it up with `GetProcAddress` and fall back to writing directly.

### C. Until A and B are built

The native lanes (N4, N5, N7) run their **interpreters natively**:
- LuaJIT with `-joff` (or the plain Lua interpreter);
- Mono's interpreter (`MONO_ENV_OPTIONS=--interpreter`);
- CoreCLR with `DOTNET_EnableWriteXorExecute=0` (anonymous RWX, slow but correct), or its interpreter where the runtime ships one.

An interpreter running natively still beats today's x86 interpreter emulated one instruction at a time. It is the safe default for
every native lane until A and B have each passed on a device.

## Honest limits

- Nothing in this spike has run on a device. The CoreCLR W^X finding is a prediction from the code. The first device test should
  be a small ARM64EC program that maps a pagefile section RW and RX, writes `ret` through RW and calls it through RX. Expected
  today: stale code or a crash.
- The pool's size is fixed for the life of the process. Designs A and B take slots from the same pool that FEX's code buffer and
  PE copies use, so a large .NET game can use it up. Exhaustion falls back to today's path and is logged; it never crashes.
- The alias table (4096) and FEX's PE table (256) are hard limits. Design B makes no new entries. Design A makes one per section.
- On iOS versions or devices without TXM, nothing here is needed, but all of it still works. Silverspot always uses the pool.
- `ntdll-unix` (`build/ntdll-unix/*.c`) is BCD's tree, which Silverspot takes with every sync. Designs A and B change it, so they
  either go upstream to BCD or become build-time patch scripts that refuse loudly when an anchor moves.
