<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-04): brief I2 research, before building anything. -->
# Widgets and Control Center controls (brief I2, research)

## Extensions and the ways Silverspot is installed

- **Free Apple ID (SideStore, AltStore):** every app extension needs its own App ID, and a free account gets 10 App IDs per
  7 days. AltStore and SideStore ask whether to keep an app's extensions and can strip them. A WidgetKit extension would cost
  every free-account player one more App ID at each refresh.
- **LiveContainer:** a guest app runs inside LiveContainer's own process, and iOS never registers the guest's extensions, so a
  widget or control from Silverspot would not appear.
- **Direct install (paid account, TrollStore-free signing services):** extensions work.

## What I1 already gives without an extension

- iOS 18 Control Center has a "Shortcut" control that runs any App Shortcut. Silverspot's App Shortcuts (I1:
  Enable JIT, Continue Last Game) can be placed there, on the Lock Screen and on the Action button, with no extension and no
  App ID.
- Spotlight and Siri suggestions show the same App Shortcuts.

## Recommendation

1. Document the I1 route first (Settings › JIT could say: Control Center › Add a Control › Shortcuts › Silverspot › Enable JIT).
2. If a real widget is still wanted, build it as an optional target in a separate IPA flavour, with its intents compiled into
   the app as well, so an install whose signer strips the extension behaves exactly like today's app (no code in the app may
   depend on the extension).
3. Never make the default IPA carry an extension while most players sign with a free account.
