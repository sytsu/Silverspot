# External drives

*Silverspot: BCD keeps this document in its own repository but does not publish it. This copy was written for Silverspot from
`ExternalDrives.swift`, `ExternalStorage.swift`, `THIRD-PARTY-NOTICES.md` and Madeira's `docs/EXTERNAL_STORAGE.md` (included below,
GPL-3.0-or-later, Madeira contributors).*

Games can live on a USB or SSD drive. iOS lets the app reach a folder outside it only through the folder picker, so a drive is a
folder the player picked (Settings › Storage › External drives). The picked URL is kept as a full bookmark in
`Documents/bcd-external.json`, and before the Wine server starts each drive is opened again and linked into the prefix twice: as
`drive_c/External/<name>`, so the library and the program browser work unchanged, and as `dosdevices/<letter>:`, so Windows lists
it as a drive. A drive that is not plugged in is left out until it is; its games stay in the library, and Play says what to do.

## Where it comes from

- Madeira's external drive support, pull request #464 ("Add external drive support": Connor Gow, with intraducine and David
  Brookes), with #501 (Jelly-RayTian) and #536 (alantangok); David Brookes's safety checks from Madeira's PR #235.
- BCD's earlier External SSD feature, thebcd69/bcd-games#12 by Pardoxum: one folder linked as `C:\External`. Its folder becomes a
  drive (`migrateLegacyFolder`).
- BCD's additions: the bookmarks are full ones (a minimal bookmark is what iOS refused with -2001 after a replug), a drive picked
  again while iOS no longer opens its bookmark opens its own registration again, Find games on a drive, the game page's Location
  rows and Move to, and nothing is created or read while no drive was ever added.

## Checked devices

Host checks cannot prove a physical drive. `tests/host/check-external-storage.py` checks the sources and the decisions; a drive
works when a game installed on it starts after the drive was unplugged and plugged in again.

## Madeira's notes (from Madeira's docs/EXTERNAL_STORAGE.md)

PR #464 supports several external folders. This change adapts useful safety
checks from David Brookes's PR #235 to that model.

- New writable registrations keep a `.madeira-library-id` UUID in the selected
  folder. Reopening that folder checks its identity before changing mappings.
  Existing registrations and read-only folders retain bookmark-only access.
- Invalid saved registrations stop registration changes. Real files and folders
  at mapping paths are kept. New registrations cannot take an existing link.
- Downloads keep their chosen library through pause, completion and repair.
  An unavailable external default stays external. A successful move updates the
  saved destination. Automatic deletion of stray partial installs is removed.
- Uninstall waits for the active downloader. It checks deletion paths and reports
  errors. It removes the main install record and library entry only after the
  preceding file operations succeed. A failed delete can leave a partial install
  that needs repair.
- Cloud audits and transfers check external folder availability and identity.
  GameInstall paths reject nested links. A missing drive cannot become an empty
  save audit. Reconnect clears failed checks and keeps unresolved save choices.
- Steam library metadata is parsed and updated with escaping. Existing app data,
  legacy entries and unrelated fields are kept. Invalid metadata is left alone.
- Encrypted download chunks must contain a full IV and complete cipher blocks.

The single-library settings, fixed E: mapping, separate storage catalog and
single-drive native resolver from #235 are not used. The existing multi-drive
interface and security-scoped bookmark lifetime remain in place.

## Checks

Run `python3 tests/host/check-external-storage.py`,
`python3 tests/host/check-steam-cloud.py`,
`python3 tests/host/check-steam-library.py` and
`python3 tests/host/check-steam-games.py`.
The storage fixture runs production path, mapping, identity, metadata and deletion
helpers against temporary files under AddressSanitizer. It also checks the saved
registration validator. The Steam library fixture runs real download and decoder
code against a local content server. On macOS it uses Apple's native crypto and
compression libraries; Linux retains the existing test shims.

Host checks and iOS Swift type checks do not prove physical drive behavior.
Before release, test folder-picker access, exFAT and APFS drives, unplug and
reconnect during reads and writes, paused-download resume after relaunch, cloud
save conflicts, moves and background expiration on iPad. Native Wine launch and
file-provider coordination also need device checks. The device results reported
in #235 apply to its own build.
