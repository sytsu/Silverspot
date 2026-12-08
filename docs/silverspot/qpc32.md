<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08) -->
# 32-bit QueryPerformanceCounter in user mode

Switch: `env.SILVERSPOT_QPC32` (Settings › All settings › x86 emulation (FEX)). It is off by default.

## What it changes
Games read `QueryPerformanceCounter` to time frames, animation and physics. Many read it several times a frame, and some read it in a
spin loop while they wait for the next frame. The 64-bit ntdll has read the counter in user mode since iOS-Madeira ml1117. Before that
change, the system call was 5 to 13 % of running guest samples in RDR2.

The 32-bit ntdll still made a full system call on every read. The x86 `SYSCALL` leaves FEX's translated code, then WOW64 converts the
call, then the 64-bit ntdll makes its own system call. With the switch on, the i386 `RtlQueryPerformanceCounter` (from
`tools/patch-wine-qpc32.py`, applied to the i386 farm only) works like this:

- It reads the counter with `INT 0x81`, the instruction Windows' own x86 code uses on ARM64. FEX answers it in 32-bit code since
  `tools/patch-fex-ios-upstream-int81.py` (upstream FEX 63ff922e7), with CNTVCT in EDX:EAX.
- It takes the counter's rate from CPUID leaf 0x15, which FEX fills from CNTFRQ.
- It keeps the offset to the system call's clock the way the 64-bit path does. The offset is measured once per epoch, which is about
  a second of counter time. It moves only forward, and only by more than 1 ms, which means the device slept. So readings stay
  monotonic within a thread and across threads.
- Plain 32-bit x86 has no atomic 64-bit load. So the offset is read with `CMPXCHG8B`, and the once-a-second test uses a 32-bit
  epoch number.

The hot path is one `INT 0x81`, one 32-bit load, one `CMPXCHG8B` and the conversion to 100 ns units. It makes no system call.

## When it stays the system call
The decision is made once per process, at the first read:
- the switch is not `1`;
- CPUID reports no leaf 0x15, or leaf 0x15 is not in FEX's form (EAX 1, ECX the rate);
- the first `INT 0x81` faults, as it does on a FEX built without the port (the patch warns and the build goes on). The fault is
  caught inside ntdll, once. A vectored handler the game installed may still see it.

## Limits
- It has not been tried on a device. The host check runs the patched function with stand-ins for the counter, CPUID, the fault and
  the system call. It covers the fallbacks, monotonic reads, one re-check per epoch, a 30 s sleep and a clock that runs slightly
  behind. It does not run under FEX.
- It applies to 32-bit programs only. 64-bit programs already read the counter in user mode.
- 32-bit and 64-bit code in the same process keep separate offsets. Each is close to the system call's clock (within the system
  call's own duration), but a value read by one side and compared with a value read by the other can differ by a few microseconds.
- `timeGetTime` and `GetTickCount` do not use this path and are unchanged.
- The gain is the cost of one WOW64 system call per read. It is large for games that read the counter in a loop and small for games
  that read it once a frame. Compare the A/B's steady frames on a 32-bit game before you turn it on by default.
