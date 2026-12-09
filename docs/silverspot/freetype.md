<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-09) -->
# FreeType 2.14.3

Wine renders every font a game draws through GDI (and DirectWrite's fallbacks) with FreeType. On this port FreeType is built static by
`build/freetype-ios/build.sh` from a clone the workflow makes, and merged into `libwin32u_unix.a`. BCD cloned 2.13.3 (2024-08).
Silverspot clones 2.14.3 (2026-03-22), the last release of the 2.14 series.

## What changes

From FreeType's `docs/CHANGES`:

- 2.14.2 and 2.14.3 each fix "a bunch of potential security problems" and ask all users to update. Games ship their own fonts, and
  Wine parses each one the game loads.
- 2.14.0: TrueType instruction interpreter 15% faster, TrueType and CFF glyph loading 5 to 10% faster on 64-bit, variation fonts
  considerably faster. The auto-hinter keeps diacritics apart from base glyphs at small sizes.
- 2.14.2: LCD (ClearType-like) filtering only on non-zero spans, over 40% faster above 32 ppem. Setting filter weights through
  `FT_Face_Properties` and the legacy libXft filter are gone. Wine sets only `FT_LCD_FILTER_DEFAULT`.
- Bitmap-only TrueType fonts load their bitmaps even with `FT_LOAD_NO_BITMAP`.

2.15.0 (2026-10) was not taken: it adds new table support with much new code (OFF edition 5, fonts over 65536 glyphs). 2.14.3 keeps
the step small.

## Checked here

- FreeType 2.14.3 built for Linux with `build.sh`'s options (no zlib, bzip2, PNG, HarfBuzz or Brotli): the static library defines all 31
  functions `build/win32u-unix/freetype_ios.c` maps.
- `freetype_ios.c` (which includes Wine's `freetype.c`) passes a syntax check against 2.14.3's headers with no error or warning, as it
  does against 2.13.3's (host clang, Wine's configured headers, stubs for the Apple-only headers).
- `tests/host/check-silverspot-freetype-2143.py`: the clone tag, the notices, the licence text (2.14.3's, with the credit year 2026), and
  the mapped functions against 2.14.3's headers where a 2.14.3 checkout is at hand. `tests/host/check-notices.py` follows the new version.

## Limits

- Not built for iOS here and not tried on a device; the iOS build runs in `build-ipa.yml` on the owner's Mac.
- Text can look slightly different: the auto-hinter and the LCD filter changed. Wine asks for grayscale or subpixel rendering per font
  as before.
