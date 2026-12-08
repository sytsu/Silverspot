#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): QueryPerformanceCounter in user mode for 32-bit programs (i386 farm only), behind SILVERSPOT_QPC32=1.
"""A 32-bit program's QueryPerformanceCounter without a system call.

The ARM64 ntdll (iOS-Madeira ml1117) reads the counter in user mode: QueryPerformanceCounter was 5-13 % of running guest samples in RDR2
while it was a system call. The 32-bit ntdll still makes one on every read: x86 SYSCALL, FEX leaves the translated code, WOW64 converts
the call, then the 64-bit ntdll's own system call. 32-bit games read the counter every frame and often many times a frame (Unity,
Source, GameMaker, most of the 2000s).

With SILVERSPOT_QPC32=1 the i386 RtlQueryPerformanceCounter reads the counter with INT 0x81, the instruction Windows' own x86 ntdll uses
on ARM64; FEX answers it in 32-bit code with tools/patch-fex-ios-upstream-int81.py (upstream FEX 63ff922e7): CNTVCT in EDX:EAX. The
counter's rate comes from CPUID leaf 0x15, which FEX fills from CNTFRQ. Converting to the 100 ns units and keeping the offset to the
system call's clock follow the ARM64 path: measured against NtQueryPerformanceCounter, re-checked about once a second of counter time,
moved only forward and only by more than 1 ms (a real sleep), so readings stay monotonic within and across threads. Unlike ARM64,
32-bit x86 has no atomic plain 64-bit load, so the offset is read and moved with CMPXCHG8B and the once-a-second check is a 32-bit
epoch. Off, unset, or when CPUID has no leaf 0x15 or the first INT 0x81 faults (a FEX without the port), it is the system call as
before; the decision is made once per process.

Silverspot code (LGPL-2.1-or-later like the file it goes into). i386 farm only, like tools/patch-wine-heap-exec-flush.py: the
workflow puts time.c back right after the farm. Usage: patch-wine-qpc32.py [path/to/wine/dlls/ntdll/time.c]
Idempotent ("already patched"); exits non-zero, naming the anchor, when time.c has moved."""
import sys

MARKER = "silverspot-qpc32-v1"

OLD = """#else
BOOL WINAPI DECLSPEC_HOTPATCH RtlQueryPerformanceCounter( LARGE_INTEGER *counter )
{
    NtQueryPerformanceCounter( counter, NULL );
    return TRUE;
}
#endif
"""

NEW = """#elif defined(__i386__)
/* """ + MARKER + """ (Silverspot, tools/patch-wine-qpc32.py): SILVERSPOT_QPC32=1 reads the counter in
 * user mode, as the ARM64 path above does. INT 0x81 is Windows' x86-on-ARM64 counter read; FEX
 * answers it with CNTVCT in EDX:EAX (upstream FEX 63ff922e7). CPUID leaf 0x15 gives its rate. The
 * offset to the system call's clock is measured once per epoch (about a second of counter time) and
 * only ever moves forward by more than 1 ms (a sleep). x86 has no plain atomic 64-bit load, so the
 * offset goes through CMPXCHG8B. Off, or on any doubt at the first call: the system call. */
static LONG qpc32_state;        /* 0 not decided yet, 1 user mode, -1 system call */
static ULONG qpc32_freq, qpc32_shift;
static LONG qpc32_epoch;
static LONGLONG qpc32_offset;

static inline ULONGLONG qpc32_read(void)
{
    ULONG lo, hi;
    __asm__ __volatile__( "int $0x81" : "=a"(lo), "=d"(hi) :: "memory" );
    return ((ULONGLONG)hi << 32) | lo;
}

static inline void qpc32_cpuid( ULONG leaf, ULONG regs[4] )
{
    __asm__ __volatile__( "cpuid" : "=a"(regs[0]), "=b"(regs[1]), "=c"(regs[2]), "=d"(regs[3]) : "a"(leaf), "c"(0) );
}

static inline ULONGLONG qpc32_ticks( ULONGLONG c )
{
    return (c / qpc32_freq) * TICKSPERSEC + (c % qpc32_freq) * TICKSPERSEC / qpc32_freq;
}

/* the offset at counter value c0, measured against the system call; returns the counter after it */
static ULONGLONG qpc32_measure( ULONGLONG c0, LONGLONG *off )
{
    LARGE_INTEGER sys;
    ULONGLONG c1;
    NtQueryPerformanceCounter( &sys, NULL );
    c1 = qpc32_read();
    *off = sys.QuadPart - (LONGLONG)qpc32_ticks( c0 + (c1 - c0) / 2 );
    return c1;
}

static BOOL qpc32_enabled(void)
{
    static const WCHAR nameW[] = {'S','I','L','V','E','R','S','P','O','T','_','Q','P','C','3','2',0};
    UNICODE_STRING name, value;
    WCHAR buffer[4];
    ULONG regs[4];
    volatile LONG ok = 0;
    LONGLONG off;
    ULONGLONG c;

    RtlInitUnicodeString( &name, nameW );
    value.Buffer = buffer;
    value.Length = 0;
    value.MaximumLength = sizeof(buffer);
    if (RtlQueryEnvironmentVariable_U( NULL, &name, &value ) || value.Length != sizeof(WCHAR) || buffer[0] != '1') goto off;
    qpc32_cpuid( 0, regs );
    if (regs[0] < 0x15) goto off;
    qpc32_cpuid( 0x15, regs );
    if (regs[0] != 1 || !regs[2]) goto off;   /* FEX: EAX 1, ECX the counter's rate in Hz */
    qpc32_freq = regs[2];
    for (qpc32_shift = 0; (2u << qpc32_shift) <= qpc32_freq; qpc32_shift++) ;   /* 2^shift <= freq: an epoch is 0.5-1 s */
    __TRY
    {
        qpc32_read();
        ok = 1;
    }
    __EXCEPT_ALL
    {
        ok = 0;   /* a FEX without the INT 0x81 port: a general-protection fault, once */
    }
    __ENDTRY
    if (!ok) goto off;
    c = qpc32_read();
    c = qpc32_measure( c, &off );
    {
        LONGLONG cur = InterlockedCompareExchange64( &qpc32_offset, 0, 0 ), prev;
        while ((prev = InterlockedCompareExchange64( &qpc32_offset, off, cur )) != cur) cur = prev;
    }
    InterlockedExchange( &qpc32_epoch, (LONG)(c >> qpc32_shift) );
    InterlockedCompareExchange( &qpc32_state, 1, 0 );
    return qpc32_state > 0;
off:
    InterlockedCompareExchange( &qpc32_state, -1, 0 );
    return qpc32_state > 0;
}

BOOL WINAPI DECLSPEC_HOTPATCH RtlQueryPerformanceCounter( LARGE_INTEGER *counter )
{
    ULONGLONG c;
    LONGLONG off;
    LONG epoch, seen;

    if (qpc32_state <= 0 && (qpc32_state < 0 || !qpc32_enabled())) goto slow;
    c = qpc32_read();
    epoch = (LONG)(c >> qpc32_shift);
    seen = ReadNoFence( &qpc32_epoch );
    if ((LONG)((ULONG)epoch - (ULONG)seen) > 0 && InterlockedCompareExchange( &qpc32_epoch, epoch, seen ) == seen)
    {
        /* this thread re-checks the offset for the new epoch; the others keep the one they have */
        LONGLONG cur = InterlockedCompareExchange64( &qpc32_offset, 0, 0 ), prev;
        c = qpc32_measure( c, &off );
        while (off > cur + TICKSPERSEC / 1000)
        {
            if ((prev = InterlockedCompareExchange64( &qpc32_offset, off, cur )) == cur) break;
            cur = prev;
        }
    }
    off = InterlockedCompareExchange64( &qpc32_offset, 0, 0 );
    counter->QuadPart = (LONGLONG)qpc32_ticks( c ) + off;
    return TRUE;
slow:
    NtQueryPerformanceCounter( counter, NULL );
    return TRUE;
}
#else
BOOL WINAPI DECLSPEC_HOTPATCH RtlQueryPerformanceCounter( LARGE_INTEGER *counter )
{
    NtQueryPerformanceCounter( counter, NULL );
    return TRUE;
}
#endif
"""


def apply(src):
    if src.count(OLD) != 1:
        raise SystemExit("patch-wine-qpc32: the generic RtlQueryPerformanceCounter (#else branch) not found exactly once (time.c moved)")
    return src.replace(OLD, NEW)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "wine/dlls/ntdll/time.c"
    src = open(path).read()
    if MARKER in src:
        print("patch-wine-qpc32: already patched")
        return
    out = apply(src)   # before the file is opened for writing: a refused anchor leaves it as it was
    with open(path, "w") as f:
        f.write(out)
    print("patch-wine-qpc32: patched " + path)


if __name__ == "__main__":
    main()
