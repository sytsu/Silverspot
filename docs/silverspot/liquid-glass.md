<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-12) -->
# The native interface: Liquid Glass

The owner's direction (2026-12-12): modern, Liquid Glass, like an app Apple wrote. It replaces the direction of 2026-11-28 ("calm
and plain, closer to Steam's library"). It applies to the native interface (`BCDDuoFeatures.active`: the default from iOS 26;
Settings › Appearance › Interface). BCD's classic interface and Edition are not changed.

Photographed in CI on an iPhone and an iPad simulator (`docs/screenshots/`, `.github/workflows/silverspot-preview.yml`). Not tried
on a device.

## The rule

Apple's rule for iOS 26: glass is the layer of controls that floats over the content. Content does not sit on glass.

| Layer | What | How it is drawn |
| --- | --- | --- |
| Bars | the tab bar with Search, the mini player above it, the toolbars | the system's own (as before) |
| Controls | Play, Install, the second buttons, the game page's action chips, the Library's filters | `BCDGlassCapsule`: a capsule of Liquid Glass, tinted with the accent for the one action that matters |
| Content | covers, cards, lists, the Continue card | opaque surfaces with large continuous corners (`BCDGlassMetrics`): cards 24, the Continue card 28, covers 12 (14 on an iPad) |

Everything is in `app/Madeira/BCDGlass.swift`. `BCDGlassCapsule` is the only place that calls `glassEffect`, so its fallback cannot
be forgotten: before iOS 26, and with Reduce Transparency or Increase Contrast, the same capsule is filled flat.

## What changed on each screen

- **Home.** Its own heading in the page (the date small above "Home", as the App Store's Today; the date is made from numbers, no
  ICU formatter). Play on the Continue card is a tinted capsule. A shelf's title with a chevron is the button to see everything
  ("Recently Played ›"), in place of "See All" on the right.
- **Library.** The filters are capsules, the chosen one tinted, in place of text tabs with an underline.
- **A game's page.** Play is a tinted capsule across the page, Options and the other actions clear capsules, the facts an inset
  list with the card corner and no outline.
- **Search.** Browse rows carry their symbols on coloured tiles, as the Settings app does.
- **Settings.** Each section's symbol on a coloured tile (`BCDSettingsSection.tile`).

## Limits

- Glass over artwork changes with what is behind it; the accent tint keeps Play readable, and the text on it stays `onAccent`.
- The controller's focus ring still uses each control's old corner radius in a few places, so on a capsule it is a rounded
  rectangle a little inside the capsule's ends.
- Colour profiles (Settings › Appearance) still choose the accent and the ground; the tiles use the system's colours.

## Check

`tests/host/check-silverspot-glass.py`: the tokens, the one `glassEffect` with its fallback, each hook in BCD's files, a tile
colour for every Settings section, and that `BCDSettingsCore.swift` stays plain Swift.
