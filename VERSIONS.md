# Versions of this game

This folder is the branch `robert`. Since `robert-v7` it is the original game (the branch `original`: the game of
8 December 2026 with the field-radio voice) plus its own changes; before that it was the main game from where it
left `main` (commit `e88da82`) plus its own changes.
Each state that is played gets a tag, `robert-v1`, `robert-v2`, and a line here. Both players need the same version,
and the online match server must run it too.

| Version | Date | What changed | Match server deployed |
|---|---|---|---|
| `robert-v1` | 2026-12-10 | An artillery piece for each squad. Soldiers redrawn with vest, pack and kit. Its own online match server. | yes, 2026-12-10 |
| `robert-v2` | 2026-12-10 | The artillery comes 15 seconds after Go and fires its first five shells by itself at the middle of the battlefield, then waits for orders. Push to talk on V, switched on or off by a button. | yes, 2026-12-10 |
| `robert-v3` | 2026-12-10 | The start card asks how to play: against the computer, one player, or multiplayer. The first two run on this PC only. | no change (the page only): as `robert-v2` |
| `robert-v4` | 2026-12-10 | The artillery also answers to "Echo" and to "E"; its marker on the map shows E. | no change (the order parser and the page only): as `robert-v2` |
| `robert-v5` | 2026-12-10 | Push to talk is on at every start. The time to give orders before a round is 3 seconds, not 30. | yes, 2026-12-10 |
| `robert-v6` | 2026-12-10 | Soldiers drawn as in the original again (the stockier redraw taken out). Seen from far, each soldier's letter is a bigger badge over its head. | no change (the page only): as `robert-v5` |
| `robert-v7` | 2026-12-10 | Everything as in the original again (40 by 26 battlefield, no fog, one hit takes a soldier out, no artillery, no time to give orders, soldiers move and fire only on orders), keeping the field-radio voice, push to talk (on at start) and the start card's choice: 1 player (the computer commands Blue, new for these rules) or multiplayer. The choice of playing with no opponent is gone. | yes, 2026-12-10 |
| `robert-v8` | 2026-12-10 | The computer opponent plays in levels: level 1 at half pace and simpler, a level up (quicker, smarter) for each round the player wins, to level 9. | yes, 2026-12-10 |
| `robert-v9` | 2026-12-10 | `VoiceOpsSetup.exe`, one file to send a player: it fetches the newest game, makes a desktop icon and starts the installer. The game itself is as in version 8. | yes, 2026-12-10 |
| `robert-v10` | 2026-12-10 | Push to talk starts switched off (the squad listens all the time); its button switches it on. | yes, 2026-12-10 |
| `robert-v11` | 2026-12-11 | Multiplayer for two to four players: a lobby on the start card (each player presses Ready, the first player presses Start game, and nobody joins a game under way); three or four play on a cross-shaped battlefield, free for all or 2 v 2. Two players and 1 player play as before. Protocol 5. | no |

## The match server

This version's matches run on the Fly.io app `voiceops-mine-relay` (`wss://voiceops-mine-relay.fly.dev`), not on the
main game's servers, which do not know its rules. It runs `relay\relay.py` and `relay\battle.py`, so a change to
either does nothing online until it is deployed again, from `relay\`:

```powershell
& "$HOME\.fly\bin\flyctl.exe" deploy --ha=false
```

## For each new version

1. Changes go on the branch `robert` only.
2. Run the tests (`tests\test_battle.py`, `tests\test_commands.py`).
3. If `relay\relay.py` or `relay\battle.py` changed, deploy the match server again. If what the server sends the
   pages changed shape, raise `VERSION` in `relay\relay.py` and `RELAY_VERSION` in `static\game.js` together, so an
   older copy is told to update rather than misreading the battle.
4. Tag it, `git tag -a robert-vN`, and add its line to the table above.
5. Publish it: `tools\publish.ps1` (see below). Copies on other PCs then update themselves at their next start.
6. For a player who has no copy yet: they download it from the repository's page (**Code → Download ZIP**), or
   `tools\make_copy.py` makes a zip to send them.

## Where copies update from

This version has its own repository, **https://github.com/BobbyEBaby/voice-ops** (branch `main`). At each start a
copy asks it for the latest version and, if that isn't the one it has, downloads it (`setup\update.ps1`); the
match server's join page links to it too. That only works while the repository is public.

`tools\publish.ps1` puts the branch `robert` there as it stands: one new commit on `main` holding the game's
files, with none of this branch's history (the local branch `public` keeps that line of commits). The branch
`robert` in the main game's repository is separate and is pushed on its own.

## How far `main` has moved

Before starting a feature, see how far the main game has gone since this branch left it:

```powershell
git fetch origin; git rev-list --left-right --count robert...origin/main
```

The first number is this branch's own commits, the second is the main game's since then (3 and 30 on 2026-12-10).
