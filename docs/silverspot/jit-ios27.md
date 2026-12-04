<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-04): brief J1, StikJIT on iOS 27. -->
# JIT on iOS 27 (brief J1)

## What the code does today

- `JITNoDebuggerPool.stikDebugRunsScript` (`StikJITHelper.swift`) copies StikDebug 3.1.15's `hasTXM`: from iOS 27 every device
  except iPad8,11 and iPad8,12 runs the script; on iOS 26 an iPhone from 14,2 and an iPad from 14,5.
- `JITNoDebuggerPool.gate` refuses the debugger-free pool on every iOS 27 device, including those two iPads. That is stricter than
  StikDebug's rule and safe: on a device without TXM the debugger path still works, while executing an unblessed page on a TXM
  device can end the process. No change needed.
- `JITBuiltInHost.swift` needs iOS 26 (`#available(iOS 26.0, *)`); `JITPairing.swift` and `JITNetwork.swift` branch on iOS 27 for
  their texts only.

## The framework

`app/Frameworks/StikJIT.xcframework` is BCD's prebuilt copy of upstream's binary (the IPA build only rewrites its Swift interface
for the runner, `tools/stikjit-interface-compat.py`). Silverspot takes it from BCD with every sync (`tools/silverspot-sync.py`), so
a newer StikJIT arrives the same way; a framework swapped in here would be replaced by the next sync. This container cannot fetch
github.com release assets, so the update itself waits for BCD or a manual drop-in.

## Diagnostics

`SilverspotJITDiagnostics.swift`: each Enable JIT result writes one log line,

    [jit] method=<method> result=on|failed [reason=<words>] device=iOS <n> on <model>: <TXM gate reason>

and Settings › JIT shows a Diagnostics card: the last attempt, the last success and the last failure with its reason.

## Done when

Enable JIT logs that line on one iOS 26 and one iOS 27 device (needs devices; not done here).
