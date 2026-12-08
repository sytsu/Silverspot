#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): a 32-bit program's QueryPerformanceCounter in user mode (tools/patch-wine-qpc32.py, env.SILVERSPOT_QPC32)
# and upstream FEX 63ff922e7's INT 0x81 for 32-bit code (tools/patch-fex-ios-upstream-int81.py), which it reads the counter with.
# Both FEX builds run the port after the range guard and restore OpcodeDispatcher.cpp; it applies to the pinned FEX and every script
# behind it still applies; twice is a no-op. The Wine patch applies to the pinned time.c for i386 only (the ARM64 path is unchanged),
# the workflow applies it for the i386 farm and puts time.c back; the catalog switch is off. The patched i386 function, compiled here
# with stand-ins for the counter, CPUID, the fault probe and the system call, takes the system call when off or in doubt, reads the
# counter in user mode when on, stays monotonic, re-checks once an epoch, and moves the offset only forward past 1 ms (a sleep).
import pathlib
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "tests/host"))
import fex_chain  # noqa: E402

ok = True


def check(cond, what, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + what + (("\n" + str(detail)) if detail and not cond else ""))
    ok = ok and bool(cond)


fex_script = R / "tools/patch-fex-ios-upstream-int81.py"
wine_script = R / "tools/patch-wine-qpc32.py"
for sc in (fex_script, wine_script):
    check(sc.read_text().startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-only\n# Silverspot (2026-12-08)"), f"{sc.name}: SPDX header and date")

# --- FEX: the build scripts
for name in ("build-xtajit64.sh", "build-xtajit-wow64.sh"):
    s = (R / "tools" / name).read_text()
    i, j = s.find("tools/patch-fex-ios-upstream-range-wrap.py"), s.find("tools/patch-fex-ios-upstream-int81.py")
    check(0 <= i < j, f"{name}: after the range guard")
    if name == "build-xtajit64.sh":
        check(j < s.find('python3 "$R/tools/patch-fex-ios-ec-exit-pool.py" "$R/FEX"'), f"{name}: before the exit pool, which stays last")
    check("FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp" in s[s.find("checkout --"):], f"{name}: OpcodeDispatcher.cpp is restored after the build")
    check("upstream INT 0x81 counter read was not applied" in s, f"{name}: a moved anchor warns and builds without it")

fex = R / "FEX"
if not (fex / "FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp").is_file():
    print("skip the FEX part: the submodule is not checked out")
else:
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        od = t / "FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp"
        od.parent.mkdir(parents=True)
        orig = (fex / "FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp").read_text()
        od.write_text(orig)
        r1 = subprocess.run([sys.executable, str(fex_script), str(t)], capture_output=True, text=True)
        once = od.read_text()
        r2 = subprocess.run([sys.executable, str(fex_script), str(t)], capture_output=True, text=True)
        check(r1.returncode == 0 and "applied" in r1.stdout, "FEX: applies to the pinned FEX", r1.stdout + r1.stderr)
        check(r2.returncode == 0 and "already applied" in r2.stdout and od.read_text() == once, "FEX: twice is a no-op")
        k = once.find("void OpDispatchBuilder::INTOp(")
        body = once[k:once.find("\n}\n", k)]
        check("HostTypeEnum::Arm64ec) {\n        // This is used when QueryPerformanceCounter" not in body
              and "StoreGPRRegister(X86State::REG_RDX, _Bfe(OpSize::i64Bit, 32, 32, Counter));" in body
              and "StoreGPRRegister(X86State::REG_RAX, _Bfe(OpSize::i64Bit, 32, 0, Counter));" in body
              and body.find("SYSCALL_LITERAL = 0x2E") < body.find("GET_CNTVCT_LITERAL = 0x81"),
              "FEX: INT 0x81 answers 32-bit code (EDX:EAX) as well as ARM64EC, inside the Windows branch")
        moved = orig.replace("constexpr uint8_t GET_CNTVCT_LITERAL = 0x81;", "constexpr uint8_t GET_CNTVCT = 0x81;", 1)
        od.write_text(moved)
        r3 = subprocess.run([sys.executable, str(fex_script), str(t)], capture_output=True, text=True)
        check(r3.returncode != 0 and "anchor changed" in r3.stderr and od.read_text() == moved, "FEX: a moved anchor is refused and nothing is written")
        for kind, label in (("wow", "WOW64"), ("ec", "ARM64EC")):
            tree = fex_chain.copy_sources(fex, t / ("tree-" + kind))
            before = fex_chain.run_chain(R, kind, tree, before=fex_script.name)
            check(not fex_chain.failures(before), f"FEX {label}: every script ahead of it applies", fex_chain.failures(before))
            p = subprocess.run([sys.executable, str(fex_script), str(tree)], capture_output=True, text=True)
            check(p.returncode == 0 and "applied (" in p.stdout, f"FEX {label}: it applies after them", p.stdout + p.stderr)
            after = fex_chain.run_chain(R, kind, tree, after=fex_script.name)
            if kind == "wow":
                check(not fex_chain.failures(after), f"FEX {label}: every script behind it still applies", fex_chain.failures(after))
            else:
                check(not fex_chain.failures(after) and bool(after), f"FEX {label}: every script behind it still applies", fex_chain.failures(after))

# --- Wine
wf = (R / ".github/workflows/build-ipa.yml").read_text()
a, b = wf.find("python3 tools/patch-wine-qpc32.py wine/dlls/ntdll/time.c"), wf.find("- name: i386 farm revision")
check(0 <= a < b, "workflow: applied before the i386 farm is built")
put = wf[wf.find("- name: Put back the files patched for the i386 farm only"):]
check("git -C wine checkout -- dlls/ntdll/time.c" in put[:put.find("\n\n")], "workflow: time.c is put back right after the farm")
check("python3 tests/host/check-silverspot-qpc32.py\n" in wf, "the IPA build runs this check")
cat = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check('key: "env.SILVERSPOT_QPC32"' in cat and 'kind: .bool, defaultValue: "0"' in cat[cat.find('key: "env.SILVERSPOT_QPC32"'):][:300], "catalog: env.SILVERSPOT_QPC32, off by default")

tc = R / "wine/dlls/ntdll/time.c"
if not tc.is_file():
    print("skip the Wine part: the submodule is not checked out")
else:
    orig = tc.read_text()
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d)
        f = t / "time.c"
        f.write_text(orig)
        r1 = subprocess.run([sys.executable, str(wine_script), str(f)], capture_output=True, text=True)
        once = f.read_text()
        r2 = subprocess.run([sys.executable, str(wine_script), str(f)], capture_output=True, text=True)
        check(r1.returncode == 0 and "patched" in r1.stdout, "Wine: applies to the pinned time.c", r1.stdout + r1.stderr)
        check(r2.returncode == 0 and "already patched" in r2.stdout and f.read_text() == once, "Wine: twice is a no-op")
        cut = once.find("#elif defined(__i386__)\n/* silverspot-qpc32-v1")
        check(cut > 0 and once[:cut] == orig[:cut] and once.endswith(orig[orig.find("#else\nBOOL WINAPI DECLSPEC_HOTPATCH RtlQueryPerformanceCounter"):]),
              "Wine: only an i386 branch is added; the ARM64 path and the other targets are unchanged")
        moved = orig.replace("    NtQueryPerformanceCounter( counter, NULL );\n    return TRUE;\n}\n#endif\n", "    NtQueryPerformanceCounter( counter, 0 );\n    return TRUE;\n}\n#endif\n", 1)
        f.write_text(moved)
        r3 = subprocess.run([sys.executable, str(wine_script), str(f)], capture_output=True, text=True)
        check(r3.returncode != 0 and "time.c moved" in r3.stderr and f.read_text() == moved, "Wine: a moved anchor is refused and nothing is written", r3.stdout + r3.stderr)

        block = once[cut + len("#elif defined(__i386__)\n"):once.find("#else\nBOOL WINAPI DECLSPEC_HOTPATCH RtlQueryPerformanceCounter", cut)]
        # stand-ins: the counter, CPUID and the probe are the harness's, everything else is the patched code
        rd = block.find("static inline ULONGLONG qpc32_read(void)")
        rd_end = block.find("\n}\n", rd) + 3
        cp = block.find("static inline void qpc32_cpuid(")
        cp_end = block.find("\n}\n", cp) + 3
        check(rd > 0 and cp > 0 and '"int $0x81" : "=a"(lo), "=d"(hi)' in block[rd:rd_end] and '"cpuid"' in block[cp:cp_end],
              "Wine: the counter is read with INT 0x81 (EDX:EAX) and the rate with CPUID")
        code = block[:rd] + "static inline ULONGLONG qpc32_read(void) { return h_read(); }\n" + block[rd_end:cp] + \
            "static inline void qpc32_cpuid( ULONG leaf, ULONG regs[4] ) { h_cpuid( leaf, regs ); }\n" + block[cp_end:]
        cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
        if not cc:
            print("skip the host run: no C compiler")
        else:
            harness = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef int32_t LONG; typedef uint32_t ULONG; typedef int64_t LONGLONG; typedef uint64_t ULONGLONG; typedef int BOOL;
typedef uint16_t WCHAR; typedef int NTSTATUS;
typedef union { LONGLONG QuadPart; } LARGE_INTEGER;
typedef struct { unsigned short Length, MaximumLength; WCHAR *Buffer; } UNICODE_STRING;
#define TRUE 1
#define FALSE 0
#define WINAPI
#define DECLSPEC_HOTPATCH
#define TICKSPERSEC 10000000
#define __TRY if (!h_probe_faults)
#define __EXCEPT_ALL else
#define __ENDTRY
static LONG InterlockedCompareExchange( volatile LONG *d, LONG x, LONG c ) { return __sync_val_compare_and_swap( d, c, x ); }
static LONGLONG InterlockedCompareExchange64( volatile LONGLONG *d, LONGLONG x, LONGLONG c ) { return __sync_val_compare_and_swap( d, c, x ); }
static LONG InterlockedExchange( volatile LONG *d, LONG v ) { return __sync_lock_test_and_set( d, v ); }
static LONG ReadNoFence( const volatile LONG *s ) { return *s; }
/* the world: a 24 MHz counter, the system call's clock (100 ns) = counter time + a base + time spent asleep */
static ULONGLONG h_counter = 1000000000ull;  static LONGLONG h_base = 77777777, h_asleep;
static int h_probe_faults, h_env_on, h_maxleaf = 0x16, h_syscalls, h_env_reads, h_reads;
static ULONGLONG h_read(void) { h_reads++; return h_counter += 3; }
static void h_cpuid( ULONG leaf, ULONG regs[4] ) {
  memset( regs, 0, 16 );
  if (leaf == 0) regs[0] = h_maxleaf; else if (leaf == 0x15) { regs[0] = 1; regs[1] = 1; regs[2] = 24000000; } }
static LONGLONG h_true(void) { return (LONGLONG)(h_counter * 10000000ull / 24000000ull) + h_base + h_asleep; }
static NTSTATUS NtQueryPerformanceCounter( LARGE_INTEGER *c, void *f ) { h_syscalls++; h_counter += 1200; c->QuadPart = h_true(); h_counter += 1200; return 0; }
static void RtlInitUnicodeString( UNICODE_STRING *s, const WCHAR *w ) { s->Buffer = (WCHAR *)w; s->Length = 0; while (w[s->Length / 2]) s->Length += 2; }
static NTSTATUS RtlQueryEnvironmentVariable_U( void *env, UNICODE_STRING *n, UNICODE_STRING *v ) {
  static const char want[] = "SILVERSPOT_QPC32"; int i;
  h_env_reads++;
  for (i = 0; want[i]; i++) if (n->Buffer[i] != want[i]) return 1;
  if (!h_env_on) return 0xc0000100;
  v->Buffer[0] = '1'; v->Length = 2; return 0; }
'''
            harness += code + r'''
int main(int argc, char **argv) {
  int scenario = argv[1][0] - '0', i, bad = 0; LARGE_INTEGER a, b; LONGLONG prev = 0;
  h_env_on = scenario != 0; h_maxleaf = scenario == 1 ? 0x0d : 0x16; h_probe_faults = scenario == 2;
  if (scenario <= 2) {
    for (i = 0; i < 100; i++) RtlQueryPerformanceCounter( &a );
    printf( "%s off or in doubt: every read is the system call (%d of 100), decided once (%d env reads)\n",
            h_syscalls == 100 && h_env_reads <= 1 ? "ok  " : "FAIL", h_syscalls, h_env_reads );
    return !(h_syscalls == 100 && h_env_reads <= 1);
  }
  RtlQueryPerformanceCounter( &a );
  int init = h_syscalls;
  for (i = 0; i < 100000; i++) { RtlQueryPerformanceCounter( &b ); if (b.QuadPart < prev) bad++; prev = b.QuadPart; h_counter += 50; }
  RtlQueryPerformanceCounter( &b );
  LONGLONG err = b.QuadPart - h_true(); if (err < 0) err = -err;
  printf( "%s on: 100000 reads in about 0.2 s of counter time took %d system calls after the first (%d), %d went backwards, off by %lld ticks\n",
          h_syscalls - init <= 1 && !bad && err <= 2 ? "ok  " : "FAIL", h_syscalls - init, init, bad, (long long)err );
  int fails = !(h_syscalls - init <= 1 && !bad && err <= 2);
  /* five seconds awake: about one re-check per epoch (2^24 / 24 MHz = 0.7 s), the offset stays */
  int s0 = h_syscalls; LONGLONG off0 = qpc32_offset;
  for (i = 0; i < 1000; i++) { h_counter += 120000; RtlQueryPerformanceCounter( &b ); if (b.QuadPart < prev) bad++; prev = b.QuadPart; }
  printf( "%s five seconds awake: %d re-checks, offset unchanged (%s), monotonic (%d back)\n",
          h_syscalls - s0 >= 5 && h_syscalls - s0 <= 9 && qpc32_offset == off0 && !bad ? "ok  " : "FAIL", h_syscalls - s0, qpc32_offset == off0 ? "yes" : "no", bad );
  fails |= !(h_syscalls - s0 >= 5 && h_syscalls - s0 <= 9 && qpc32_offset == off0 && !bad);
  /* a sleep of 30 s: the system call's clock jumps, the counter does not; the next epoch moves the offset forward */
  h_asleep += 300000000; s0 = h_syscalls;
  for (i = 0; i < 200; i++) { h_counter += 120000; RtlQueryPerformanceCounter( &b ); if (b.QuadPart < prev) bad++; prev = b.QuadPart; }
  err = b.QuadPart - h_true(); if (err < 0) err = -err;
  printf( "%s after a 30 s sleep: the offset caught up (off by %lld ticks), monotonic (%d back)\n", err <= 2 && !bad ? "ok  " : "FAIL", (long long)err, bad );
  fails |= !(err <= 2 && !bad);
  /* the system call's clock 0.5 ms behind (jitter, not a sleep): the offset never moves back */
  LONGLONG off1 = qpc32_offset; h_asleep -= 5000;
  for (i = 0; i < 200; i++) { h_counter += 120000; RtlQueryPerformanceCounter( &b ); if (b.QuadPart < prev) bad++; prev = b.QuadPart; }
  printf( "%s a clock 0.5 ms behind: offset kept (%s), monotonic (%d back)\n", qpc32_offset == off1 && !bad ? "ok  " : "FAIL", qpc32_offset == off1 ? "yes" : "no", bad );
  fails |= !(qpc32_offset == off1 && !bad);
  printf( "%s the environment is read once (%d)\n", h_env_reads == 1 ? "ok  " : "FAIL", h_env_reads );
  fails |= h_env_reads != 1;
  return fails;
}
'''
            (t / "h.c").write_text(harness)
            r = subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wno-unused-function", "-o", str(t / "h"), str(t / "h.c")], capture_output=True, text=True)
            check(r.returncode == 0, "Wine: the patched i386 function compiles on the host with stand-ins", r.stderr[-2000:])
            if r.returncode == 0:
                for sc, what in (("0", "switch off"), ("1", "CPUID without leaf 0x15"), ("2", "INT 0x81 faults (FEX without the port)"), ("3", "switch on")):
                    r = subprocess.run([str(t / "h"), sc], capture_output=True, text=True)
                    print(r.stdout, end="")
                    check(r.returncode == 0, f"Wine: {what}")
check("63ff922e7" in (R / "docs/silverspot/fex-upstream.md").read_text().split("## Not done")[0], "fex-upstream.md lists 63ff922e7 as done")
check("SILVERSPOT_QPC32" in (R / "docs/silverspot/qpc32.md").read_text(), "docs/silverspot/qpc32.md")
print("all good" if ok else "FAILED")
sys.exit(0 if ok else 1)
