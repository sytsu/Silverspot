<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-08) -->
# Several starts in a row, across restarts

BCD starts one Wine session per run of the app. A second session in the same process stops in the Wine server's registry setup:
the first session's permanent objects are still there (`LibraryModel.sessionsThisRun`). So `ContentView` holds the second start
and asks "Close Silverspot to restart?". `env.MADEIRA_ONE_SESSION_PER_RUN = 1` is the default, and 0 turns the hold off at your
own risk.

Three Silverspot features start more than one session, and before this change each one stopped after its first:

| Feature | Its sessions | What happened |
| --- | --- | --- |
| Prepare every game | one per game | The second game was held. Prepare said "did not start" after 3 min and dropped the rest of the list. |
| Prepare with the ahead-of-time stage (`silverspot-aot`) | `silverspot-aot.exe`, then the game | The game was held. Its code was translated, but Prepare said "did not start". |
| Measure (the game page's A/B) | four, one per side | Starts 2 to 4 were held. The result was "Not enough". |
| Any Prepare after a game was played in this run (after a download, from the game page) | one | It was held. |

The same was true for Prepare after a game was played in that run of the app.

## What happens now

`app/Madeira/SilverspotRelaunch.swift`: before each start, a run checks whether this run of the app already had a session while the
rule is on. When it did:

1. The run saves where it is.
   - Prepare saves its list (`silverspot.prepare.queue`), with the game asked for by hand first. When the ahead-of-time stage
     already ran, that game is marked to start at once.
   - The A/B saves the game, the switch, the switch as the player had it, the next start and the samples so far
     (`silverspot.ab.saved`).
2. It asks BCD's own question, once per run of the app, saying what is done and what comes next. If Silverspot is not in front
   (Prepare runs with the phone locked), a notification asks too.
3. When Silverspot opens again (`SilverspotLinks.start`, the first scene), the run waits for the library to load (a minute at most),
   then goes on by itself after the question's "Close Silverspot", and asks first otherwise (below). A game whose ahead-of-time
   stage ran starts at once, without the stages.

A run saved more than 6 hours ago is dropped instead, because the player opened Silverspot for something else. The A/B then puts
its switch back as the player had it. So does a game that is no longer in the library. Stopping a run (its row) also drops what was
saved.

## Play on another game

Suppose a game has ended and the player taps Play on another one. BCD holds that start and asks for the restart. `BCDLiveStore.play`
remembers the game (`silverspot.relaunch.play`). If Silverspot opens again within 5 minutes, the game starts by itself (after "Close Silverspot"; else it asks), once the
library has loaded and Play is connected. It uses the same path as a tap, so JIT and the rest of the start happen as usual.

That opening belongs to the game. Prepare's list and a measurement keep their saved runs and go on at the next opening, if it comes
within their 6 hours. A Play asked for more than 5 minutes before the opening is forgotten: the player may have changed their mind.

## No game starts without the player's word (2026-12-12)

The bug: a game could start although nobody tapped it in this run of the app. Three paths did it:

| Path | What started the game |
| --- | --- |
| Prepare a game after it downloads (on by default) | The download ended, or Silverspot was opened within a day of it: the game started 3 to 4 s later. |
| A held Play | Play was tapped while a restart was needed and the question was answered "Later"; Silverspot opened again within 5 minutes (iOS often closes it in the background after a game). |
| Prepare's list or a measurement left from an earlier run | Silverspot opened within 6 hours for anything else. |

The rule now: a saved start goes on by itself only when the player tapped "Close Silverspot" on the restart question at most
10 minutes before (`silverspot.relaunch.agreed`, written just before `exit(0)`, read once at launch). In every other case Silverspot
asks first (`SilverspotRelaunch.confirm`, a system alert with "Not now" or "Stop"), and a declined run is dropped:

- A finished download: "Prepare <game> now?". "Not now" forgets it; the game page's Prepare row is still there.
- A held Play: "Start <game>?".
- Prepare's list: "Go on preparing N games?". "Stop" drops the list.
- A measurement: "Go on measuring <game>?". "Stop" puts the switch back.

The question waits up to a minute for a free screen (Silverspot in front, nothing presented, no game running). When it cannot be
shown, the saved run keeps and it asks at the next opening. `rewarm-after-update = 1` (off by default, set by hand in bcd.cfg) still
prepares by itself: it is the player's own switch. Links, quick actions and Shortcuts start a game because the player asked there.

Not tried on a device yet.

## Limits

- Silverspot cannot open itself again: iOS does not let an app relaunch. Each step needs the player to close Silverspot in the app
  switcher (or with the question's button) and open it again. That means four times for the A/B, and once or twice per game for
  Prepare every game (twice with the ahead-of-time stage).
- JIT has to be on again after each restart. On a device without automatic JIT, that is the usual JIT step each time.
- The A/B's switch stays at the last start's side between a restart and the next start. If the player never opens Silverspot again,
  the switch is put back at the first launch after the 6 hours.
- Not tried on a device yet: the resume at launch, the wait for the library, and BCD's question in both interfaces.

## Checks

`tests/host/check-silverspot-relaunch.py` checks the premise: BCD still holds a second session, and the rule is on by default. It
also checks the wiring in Prepare, the queue and the A/B. Where swiftc is available (macOS CI), it runs the pure parts on test cases:
the rule, the 6 hours, the saved list and the saved measurement round-trip.
