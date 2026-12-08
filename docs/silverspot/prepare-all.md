<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08) -->
# Prepare every game

Settings › Storage › Faster starts › **Prepare every game** runs Prepare (the game page's "Prepare for a fast start") on each
installed game that needs it, one after another.

## Which games, in what order

`app/Madeira/SilverspotPrepareQueue.swift` (Foundation only) chooses. A game is taken when it is installed and either:

- it was never prepared, nor played far enough to count; or
- it is marked for re-warming (`SilverspotRewarm`): after an iOS update, on a new GPU, or after an app update that brought another
  FEX (`native-cache.md`, readiness).

The most recently played go first. Games never played come last, by title. The row shows how many are waiting.

## How it runs

`SilverspotPrepare` keeps the list. Each game goes through the usual stages (the engine download, pipelines, ahead-of-time
translation, then the game with its sound off), and closes by itself once it stops translating new code, after 3 to 20 minutes.
When one ends, for any reason, the next starts 8 s later, but only while Silverspot is in front and no game runs. If the phone was
locked between games, the list goes on when Silverspot comes back to the front. A game that is no longer installed is skipped.

The row turns into **Stop preparing every game**. That stops the game being prepared and empties the list. Stopping a game from its
own page empties the list too. The log tags are `[prepare] every game: ...`.

## Honest limits

- **Not tried on a device yet.** The order and the row's words run in `tests/host/check-silverspot-prepare-all.py` on macOS.
- **Silverspot must stay in front between games.** iOS does not let it start a game from the background. Each game itself keeps
  running with the phone locked, as Prepare already does.
- **It takes a while and uses the battery:** 3 to 20 minutes per game. Plug the phone in for a long list.
- **The list is not kept** if Silverspot is closed. Tap the row again: games already prepared are not taken again.
- **"Prepared" is Prepare's own test:** the game ran for at least a minute. A game that needs a menu choice before its real code runs
  is only prepared up to its menu.

**Across restarts (2026-12-08).** BCD starts one game session per run of the app, so between games Silverspot asks to be closed and
opened again. The list is saved, and the next game starts by itself when Silverspot opens. With the ahead-of-time stage, a game takes
two openings: one for the stage and one for the game. A list saved more than 6 hours ago is dropped. See `relaunch.md`.
