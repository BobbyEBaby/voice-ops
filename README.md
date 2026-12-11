# Voice Ops

Two players, two squads, one battlefield. Each player commands a squad of four soldiers, Alpha, Bravo, Charlie and
Delta, by talking to them, and the squads shoot it out among buildings, sandbags, crates, trees and wrecks. One hit takes
a soldier out; take out the whole other squad to win the round.

**Each player runs Voice Ops on their own PC**, and the heavy work happens there: Whisper writes down what that
player says on their own graphics card, and Voice Ops turns the words into orders. Nothing anyone says leaves their PC.
The battle itself runs on a small **online match server** (`relay\`). Each game sends it only its own player's orders
(which soldiers do what, never the words or the sound), and the match server sends both players the battle as it
stands, 20 times a second. One player starts a match and gets a four-letter **match code**; they command **Orange**,
landing on the left. The other types the code in and commands **Blue**, landing on the right. **Each squad takes
orders only from its own player**: the match server moves Orange's squad only on orders from Orange's game, and Blue's
only on Blue's.

Playing online in one room, each game hears both of you, so sit apart or use headsets. (Without the online server, a
second player on your own network can join from just a browser, and then the same room is fine: see "On one network".)

The battlefield is in 3D, seen at a slant like an isometric game, and the camera turns all the way round it (see "The
view"). Soldiers are people with rifles, helmets and radios on their backs, standing on rings in their squad's colour
(Orange in desert tan, Blue in grey-blue), each with its name under its feet (zoomed out, its first letter by its head).
They walk where they're sent, raise their rifles to fire, and show faintly through a building or a tree that's in front
of them. The soldier you spoke to last has a second ring and a bright name tag. The light on the tip of your soldiers'
radio aerials shows what the game's ears are doing (see below). Each soldier speaks in the same voice, a little higher or lower, and you hear only your own squad.

(It began as Voice Maze, so some files still have that name: `start-voicemaze.bat` and `voicemaze.py`. The folder's
name doesn't matter: `VoiceMaze`, or `voice-ops-main` from GitHub's Download ZIP.)

Voice Ops grew out of **Callers**. Its ears are Silero voice detection plus Whisper large-v3-turbo on the graphics
card. The squad's lines were recorded ahead of time with Callers' natural voice model (Qwen3-TTS) and are played from
`voice\` (a little faster or slower for each soldier); Kokoro says any line that hasn't been recorded. It starts in about
10 seconds and uses about 2 GB of the graphics card. It needs Python with PyTorch, Whisper and Kokoro, about 5 GB in
all: `install-voiceops.bat` puts them in `runtime\` inside this folder (see "Installing"). A PC that has Callers
installed needs no install: Voice Ops then uses Callers' Python and models, and changes nothing in the Callers folder
(Callers pulls a new version from git every time it starts).

## Installing

Each player needs their own copy of this folder. Get it from **https://github.com/BobbyEBaby/voice-ops**:
**Code → Download ZIP**, then unzip it anywhere (or `git clone` it). `tools\make_copy.py` makes a zip of your own copy
instead (see "The online server"). And a PC with:

- Windows 10 or 11 (64-bit) and **an NVIDIA graphics card**, RTX 20 series or newer, with driver **580 or newer**
  (update it from nvidia.com or the NVIDIA App). Voice Ops' ears run on the card.
- About 9 GB of free disk, and the internet for the install: it downloads about 5 GB.

On a PC without Callers, double-click **`install-voiceops.bat`** once. A window shows each step. It checks the graphics
card, then downloads, each from its maker's own site:

| What | From | Size |
| --- | --- | --- |
| Python 3.12.10 and pip | python.org, bootstrap.pypa.io, pypi.org | about 15 MB |
| The Python packages: PyTorch (built for CUDA 13) and 56 smaller ones, each pinned to the version Voice Ops was tested with (`setup\requirements*.txt`) | download.pytorch.org, pypi.org | about 3 GB |
| The squad's ears: Whisper large-v3-turbo | huggingface.co/openai | 1.6 GB |
| The squad's stand-in voice: Kokoro v1.0 | github.com/thewh1teagle/kokoro-onnx | 0.35 GB |

Each download is checked (by size, and the Python and Kokoro files by checksum). Everything goes in `runtime\` in this
folder and nowhere else, so deleting the folder removes it all. It takes a few minutes to half an hour, depending on
the internet connection. If it stops (the connection drops, or the PC sleeps), run it again: it skips what's done and
carries on. At the end, a self-test has Kokoro say "Alpha, right three" and checks that the squad hears it, through
Whisper on the graphics card. What it did is in `logs\install.log`.

If **Smart App Control** is on, the installer stops and explains: it blocks some of the Python parts, so the game can't
run while it's on. Turning it off is the player's own choice (it lowers that protection for every program, and on many
versions of Windows it can't be turned back on without reinstalling Windows).

On a PC that has Callers, `setup\install.ps1 -SeedFrom <Callers folder>` makes Voice Ops' own install from Callers'
copies instead of downloading them (hard links: no extra disk space on the same drive).

### Updates

Each time the game starts, it asks GitHub for the latest version (a few bytes). When there's a newer one, it
downloads it (about 9 MB) and puts the changed files in place before the game starts, so both players play the same
version once they've restarted. It leaves `runtime\`, `logs\`, `cert\` and `local.json` alone, and a folder that is a
git clone isn't updated at all. If the new version needs new Python packages or models, the installer opens and adds
them. Without internet, the game starts as it is. The version shows by the game's name (top left), from
`version.txt`, and
`logs\launch.log` what each update did. To keep a copy as it is, put `"autoUpdate": false` in its `local.json`.

## Play

- Double-click `start-voicemaze.bat`. The game's window opens; allow the microphone the first time it asks. (Not
  installed yet? It says so: run `install-voiceops.bat` first.)
- The start card asks how you want to play. **Against the computer**: bots drive Blue, which roams the battlefield
  and fights your soldiers wherever it meets them. **One player**: you're on your own, and Blue just stands there, to
  practise on. Both start at once and stay on this PC: nothing goes online, and no one can join. (The Battle card
  switches between the two, **Play against bots** and **Stop the bots**; **Change how you play** brings the start card
  back.) **Multiplayer**: another player commands Blue, as follows.
- **To start a match**, choose **Multiplayer**, then press **Start a match**. The **Battle** card (top right) shows your match code, such as `KQFT`, and
  its link, such as `https://voiceops-mine-relay.fly.dev/join/KQFT`: press **Copy** and send the link to the other player
  (or just tell them the code). Till they join, Blue just stands there, and you can practise on it, or press **Play
  against bots** on the Battle card: then Blue roams the battlefield by itself and fights your soldiers wherever it
  meets them, as yours fight by themselves (**Stop the bots** to go back). The bots stop when the other player joins.
- **To join one**, click the other player's link and press **Open Voice Ops and join**; allow it when the browser asks
  whether to open Voice Ops. Your Voice Ops starts in their match (or, if it's open, goes there), and you press **Join
  the battle**. The link's page says how to get Voice Ops if you haven't yet. Or choose **Multiplayer** and type their code on the start card
  ("Joining the other player's match instead?") and press **Join**. **Leave this match** on the Battle card takes you
  back to your own.
- The link works once Voice Ops has been installed or started on that PC: either one tells Windows that `voiceops://`
  links (what the page's button opens) are for this folder's Voice Ops, for your Windows user only. To take that away,
  run `Remove-Item -Recurse HKCU:\Software\Classes\voiceops` in PowerShell. A web page can't send your game anywhere
  by itself: the browser asks you first, and the game takes a link only from its own launcher.
- When Blue joins, the match starts: 0 – 0, round 1, a fresh battlefield. The match lives on the match server, so a
  window can be minimised, covered or reloaded: a game that reloads, or loses touch for a moment, finds its match again
  by itself, in the same seat, score and all. While a player is away, their squad just stands where it is. If Orange's
  game stays away for two minutes, the match closes.
- Press **Quit** (top right) when you're done. The game stops at once, which frees the graphics card, and its window
  closes. Closing the window works too; the game then stops by itself about 15 seconds later. Use
  `stop-voicemaze.bat` only if it gets stuck.
- No microphone? Type commands in the box, or use the keys.

Say a soldier's name first, then the order: **"Alpha, right three meters"** ("meters" is optional: "Alpha, right
three" is the same). Distances are in meters, and a square of the battlefield is a meter. The order is for the soldiers named before it,
until another name: "Alpha right two, Bravo up one" gives each its own. Names said together make a group ("Alpha and
Bravo, down one"), and "squad" or "everyone" is all four. Call a name and pause ("Alpha…"), and the soldier says "Go
ahead": the order said in the next four seconds is for it.

Each soldier you give an order, by voice or by typing, answers on the radio: the first one named says what it's doing
("Roger, moving two meters.", "Roger, firing!", "Roger, holding." to a stop, "Roger, taking cover.", "Roger, on my way."
to a run or several moves),
and the rest of a group follow one after another ("Copy!", "Roger that!"). The keys get no answer, so tapping them
doesn't set the squad chattering. Your microphone hears the answers too; the game takes them back out of what it
hears, and none has a name or a way in it, so an answer can't move anyone.

| Say | The soldiers named |
| --- | --- |
| "Alpha, left three meters", "Bravo, up 12 m", "Charlie, down twenty-five metres", "Delta, right 5" | to the square that many meters that way, going round anything in the way (when that square is cover, to the nearest open square to it; boxed in, it says "Blocked!") |
| "Alpha, east ten", "Bravo, north 3", "Charlie, shoot west" | north, east, south and west are fixed on the battlefield, whichever way the camera turns: the letters N, E, S and W round its edges show them (north in gold, also on the compass at the bottom left) |
| "Alpha, take cover", "Bravo, east ten and take cover", "Squad, get behind cover", "Delta, run to cover", "Charlie, hide" | to the nearest open square next to cover (at most 12 meters' walk), after any moves queued before it, going round what's in the way. It picks, if it can, a square with the cover between it and the nearest soldier of the other squad, even a few meters further. Each soldier gets its own square. "Undo" walks it back |
| "Alpha, search and destroy", "Squad, patrol", "Bravo, go hunting", "Charlie, sweep the map" | a patrol: it goes through the battlefield by itself, slowly (half pace), a few meters at a time, stopping to look round, toward the zones your squad hasn't been in lately (nearest first, leaning toward the enemy's side), and fights whatever it finds, then patrols on. Soldiers on patrol go in pairs, Bravo with Alpha and Delta with Charlie (alone if the other isn't on patrol), and the pairs search different zones. It waits its turn like cover ("east ten, then search and destroy"); its next move, cover, watch, stop or undo ends it (a shot doesn't). The Squad card says "search & destroy" |
| "Alpha, watch north", "Bravo, face east", "Charlie, look left", "Delta, turn to the south", "Alpha, watch your back" | turn that way where it stands: it sees what's that way (see Seeing, below), and holds there |
| "Alpha, left two, then up four", "Bravo, right three up one" | queue them, one after the other |
| "Alpha right two, Charlie up one", "Alpha and Bravo, down one", "Squad, up two" | orders for several at once |
| "right three", "Alpha, right", "Alpha, right left", "all the way down", "forward", "again", "two more" | nothing. A soldier moves only when named, with left, right, up or down **and** a number of meters, so a stray word doesn't send anyone off. Name a soldier and a way without a number and it asks "How many meters?" |
| "Delta, shoot left", "Bravo, shoot up", "Squad, fire down" … | fire straight that way, at once (moves queued meanwhile carry on), until the shot hits cover or a soldier of the other squad. A shot needs a name too |
| "Artillery, shoot 20 east and 10 north", "Artillery, shoot 15 west", "Artillery, fire at 30 right and 4 up" | your squad's artillery piece (its fifth unit; key 5; it also answers to "Echo", or just "E": "Echo, shoot east") shells the square that many meters from where it stands, anywhere on the battlefield, over cover. It loads for 6 seconds (the barrel comes up, the ring round it fills), fires, and fires again every 6 seconds, 5 shells in all. A shell hits its square and the four beside it (above, below, left and right): an enemy on its square is out, one on the four takes a hit (never your own). |
| "Artillery, shoot east", "Artillery, fire left" | no number: it shells a square that way, as far as chance has it |
| "Artillery, east" | it moves one square at a time, slowly, whatever number is said. Once its guns are firing it takes no order (no move, no "stop", no new target) until its fifth shell is away, and says so. It has no rifle, takes three hits like a soldier, is not part of "Squad", and its squad fights on while it stands. Idle for 30 seconds it asks: "Artillery waiting for orders, sir." |
| (the artillery arrives late) | it isn't on the battlefield when a round starts: it comes 15 seconds after Go, and till then it can't be seen or hit and takes no order ("Artillery still inbound, sir"). Arriving, it fires its first five shells by itself at a square near the middle of the battlefield; when the fifth is away it waits for orders |
| "Alpha, shoot", "Alpha, shoot twice", "Alpha, shoot again" | fire the way that soldier faces (standing still, it turns to fire), or the way it last fired |
| "stop", "wait", "no no no" | with no name, your whole squad stops at the next meter and forgets its orders; "Charlie, stop" stops only Charlie |
| "undo", "oops" | goes back to where the last move started: "Bravo, undo" for Bravo, "undo" alone for the soldier you spoke to last |
| "new map", "next mission", "start over" | between rounds, the next round at once, on a fresh battlefield or the same one. In the middle of a round only while you practise alone, with the N and R keys or by typing |
| "faster", "slower" | changes the speed of both squads |
| "stop listening", "go to sleep" … "wake up" | your antenna lights turn purple and your squad ignores what you say until "wake up", so you can talk to someone else. Keys and typing still work |

Chat isn't taken as commands. A move needs a name, a way and a number, a long sentence of other words is ignored, and
everyday phrases such as "you're right" and "what's up" never count. "Stop", "undo" and the rest are single words,
though, so say "stop listening" (or press M) when you're talking to someone. **Push to talk** is on when the game
starts: your squad hears you only while you hold V. The button by the microphone's switches it off, so the squad
listens all the time, till you close the game.

Left, right, up and down always mean as seen on the screen, however the camera is turned: each sends a soldier along
the battlefield's lines, the way nearest to that way on your screen. From the starting view, corner-on, "up" is up and
to the right, "right" down and to the right, "down" down and to the left, "left" up and to the left. The
compass at the bottom left of the battlefield shows which way each word sends a soldier just now. (The match server
goes by ways on the battlefield: your game turns what you said into them as it sends an order, so the other player's
camera makes no difference to yours.)

**The battlefield.** 80 meters by 52, in one-meter squares, checkered so they're easy to count, and a fresh one each
round. About
a fifth of it is cover: buildings, sandbag walls and nests, crates, barrels, concrete barriers, trees and burnt-out
tanks. Nothing walks or shoots through cover, and there is always a way round it. Orange lands in its zone in the middle
of the left edge, Blue in the middle of the right.

**Orders first.** Each round opens with 3 seconds to give orders: a bar at the top counts them down. The squads
stand still meanwhile; moves wait in each soldier's queue (the Squad card shows them; "undo" takes back the last one),
shots wait to be fired, and everything starts at **Go!** Press **Ready** to start sooner: once every player in the
match has, the round starts at once. The clock starts at Go.

**Seeing.** Each soldier sees what's in front of it: a cone 100 degrees wide and 14 meters long, the way it faces,
and the squares right round it, never through cover. You see the other squad's soldiers only while one of yours sees
them; the rest of the battlefield is under fog, and where one was last seen is marked a moment (a dashed ring and a
"?"). A soldier faces the way it last went, or fired; "watch" turns it. The match server sends each player only the
soldiers theirs see, so nothing on your PC knows where the others are.

**The fight.** A shot flies on until it hits cover, the edge of the field or a soldier of the other squad. A shot you
order ("shoot left") flies straight along the row or column; the shots your soldiers fire by themselves go straight at
their target, at any angle, a few degrees off (twice that on the move).
Every soldier has 3 hitpoints, shown as bars over its head and on the Squad card (red on its last): each hit takes one,
and the third takes it out for the rest of the round (it lies there, faded, crossed out on the Squad card). Shots pass
through your own soldiers. When a squad is down, the other wins the round; the score shows at the top (Orange – Blue),
and the next round starts on a fresh battlefield five seconds later.

**Your soldiers' own sense.** You tell your soldiers where to go; they fight by themselves, as soldiers would. A
soldier fires at the nearest soldier of the other squad it sees, once it has taken aim (just over half a second), and
keeps firing, on the move too, wherever its orders take it. It keeps its eyes on that one while nothing is between them,
even walking away, so you keep seeing it too. Hit, it turns toward the shot. Standing in the open with no orders, it
takes cover by itself after two seconds, and at once when it's hit; in cover it looks out along the longest clear line,
toward the other squad's side if it can. A soldier told to stop, or to watch a way, holds where it is until its next
move (unless it's hit). On search and destroy, it stops to fight what it finds (taking cover if it's hit), goes after
one it loses sight of, and patrols on. Your orders always come first.

The **Squad** card on the right shows your soldiers and their orders: the one under way first, then those queued. The
one you spoke to last is outlined in your squad's colour.

Keys: 1, 2, 3 and 4 pick Alpha, Bravo, Charlie or Delta (Tab picks the next one standing), and the keys that follow
are for that soldier: arrows take one step (a meter), Shift + arrows run straight on until something is in the way, W A S D shoot
up, left, down and right (on the screen), F shoots ahead, Z undoes. Space stops your whole squad, M turns the microphone on and off,
and + / − change the speed. Q and E turn the camera. R (the same battlefield again) and N (a fresh one) start the next round: between rounds for
either player, and at any time while you practise alone.

### On one network

With no online match server set (see Settings), your own Voice Ops runs the match server itself (at `/match`, the same
program as online), and opens a page for a second player on your own network, who needs only Chrome or Edge, not Voice
Ops. This PC then does the listening for both: their browser sends its microphone here. It's also where you practise
alone.

- The first time, Windows asks whether to let Python through the firewall: allow it on **private networks** (your
  home network must be set to Private). That's how the other PC reaches the game.
- The **Battle** card shows the address for the other player, such as `https://192.168.4.57:8340`. On their PC, they
  open it in Chrome or Edge. The first time, the browser warns that the connection isn't private (the game makes its
  own certificate, which no browser knows): they choose **Advanced**, then **Continue**. Then **Join the battle**, and
  allow the microphone. Browsers allow a microphone only over https, hence the certificate. Their **Leave** button
  leaves your game running.
- Sitting in one room, each microphone hears the other player too. When both microphones hear the same words at the
  same moment, they count only for the player whose microphone heard them louder (the one who said them), and the
  other player's screen shows "(the other player)" instead of the words.

### The view

The camera looks down on the battlefield at a slant. It starts corner-on, the battlefield a diamond as in the classic
isometric games (Orange's landing zone at the top left, Blue's at the bottom right), and turns all the way round:

- **Q** and **E** turn it an eighth of a turn left or right (Q once from the start looks square to the battlefield,
  Orange's side on the left).
- Drag with the **right** mouse button (or the middle one) to turn it freely: sideways turns it, up and down tilts it,
  from nearly flat to nearly straight down.
- Drag with the **left** button to move the battlefield, and use the **mouse wheel** to zoom in and out on the point
  under the pointer.
- **0** (or the wheel all the way out) shows the whole battlefield again, centred.

Zoomed in, the view follows the soldier you spoke to last whenever it moves, so it never goes out of sight. Clicking
the battlefield gives the keys back to the game after typing a command.

## Settings

Put a `local.json` next to `voicemaze.py` to change these:

```json
{ "callers": "D:/Games/Callers", "bot_voice": "af_heart", "bot_speed": 1.0, "relay": "wss://voiceops-mine-relay.fly.dev" }
```

- `callers`: where Callers is installed, if it is (then Voice Ops can use its Python and models instead of an install
  of its own). The default is `Callers` in your user folder.
- `relay`: the online server's address, for this PC only; `""` for none (then the other player joins on your network).
  The default is `RELAY_DEFAULT` in `settings.py`, which every copy of the game has.
- `bot_voice`: any Kokoro voice. The default is `am_michael`, a grown man's voice (about 112 Hz); `am_onyx` is deeper
  (85 Hz), `am_fenrir`, `bm_george` (British) and `am_eric` higher. The natural voice takes its character from this
  voice, so remake the lines after changing it (below).
- `bot_speed`: how fast Kokoro says a line that hasn't been made in the natural voice.
- `autoUpdate`: `false` keeps this copy as it is (see Updates, above).

### The squad's voice

The squad's 75 lines (32 of them answers to orders) are recorded in `voice\`: a man's voice, clipped radio talk ("In
position.", "Contact!", "Target hit!", "I'm hit!"). Each soldier is played a little higher or lower than the others,
and every line comes over a field radio: a burst of static as the soldier keys it, the voice narrow and a little
crackly with a hiss under it, and the squelch tail as they let go.
Listen to all of them in `voice\sample.wav`. `voice\voice_choices.wav` compares the male voices tried on four lines,
each after its number of beeps: 1 `am_michael` (the one used, 112 Hz), 2 `am_fenrir` (140 Hz), 3 `am_onyx` (85 Hz,
the deepest), 4 `bm_george` (British, 147 Hz), 5 `am_eric` (161 Hz).

To remake the lines, for example after changing a line in `relay\battle.py` (`LINES`) or `bot_voice`, run this (about two minutes
on the graphics card):

```powershell
& "$HOME\Callers\runtime\python\python.exe" -s tools\make_voice.py
```

`--missing` records only the lines that have no recording yet (new or changed ones), close to the pitch of the others,
and keeps the rest just as they are. `--voice af_heart` takes the character of another Kokoro voice for this run only.
To keep the voice gentle, the model
reads each "!" as "." (the speech bubble still shows "!"), the sharpest highs are taken down a little, and the lines
are a little quieter than Kokoro's. The tool makes three takes of each line, has Whisper check that each one says the
line, and keeps the one closest to the voice's usual pitch, so the lines sound like one speaker. A game that is
already running keeps its old lines until it restarts.

## The online server

Both players' games must use the same online match server: `relay\relay.py`, which pairs two games by match code
and runs their battle (`relay\battle.py`: the battlefield, both squads, the shots, the rounds and the score). Each game
sends it only its own player's orders, and it sends each player the battle 20 times a second, with only their own
squad's orders and notes. It needs no graphics card: a match costs it well under a millisecond a step. It keeps nothing
on disk, and its log has only match codes and counts. It runs on any host that runs a Docker container
(`relay\Dockerfile`), as **one** copy: the matches live in its memory, so two copies would split them.

On Fly.io (`relay\fly.toml`): make an account, install `flyctl`, sign in with `fly auth login`, then in `relay\`:

```powershell
fly launch --copy-config --no-deploy     # pick a name for it; it becomes <name>.fly.dev
fly deploy --ha=false                    # one machine
```

It sleeps when no one is connected and wakes in a second or two when a game connects. Then put its
address in `settings.py`, `RELAY_DEFAULT = "wss://<name>.fly.dev"`, and make the other player's copy:

```powershell
& "$HOME\Callers\runtime\python\python.exe" -s tools\make_copy.py   # VoiceOps.zip, next to this folder
```

To try it all on one PC: run `relay\relay.py --port 8350`, start the game with `--relay ws://127.0.0.1:8350`, and open
`http://127.0.0.1:8330/?join=CODE` in a second tab for Blue.

## How it works

| File | What it does |
| --- | --- |
| `voicemaze.py` | This PC's server: the page on http://127.0.0.1:8330. It takes the microphone over a websocket, writes down what it hears and sends the page the orders, and tells the page the online match server's address (`--relay`). The page sends the orders to the match server and draws the battle it sends back. With no online match server (`--lan`, or none set), it runs the match server itself at `/match`, and serves the other player's page on https port 8340 (`--lan-port`; `--lan-host 127.0.0.1` keeps it on this PC); it then writes down both microphones one at a time, and each page sends its own player's orders (the same words heard on both microphones count for the louder one). It makes the https certificate in `cert\` on the first start, with the `openssl` that comes with Git for Windows. |
| `relay\` | The match server (`relay.py`, see above), with its `Dockerfile` and `fly.toml`, and the battle it runs (`battle.py`): a battlefield is open ground with pieces of cover put down at random, each kept clear of the others and never cutting any square off; orders are checked (known kinds and names only) and move only the sending player's squad. The squad's lines (`LINES`) are here too: the match server picks which one a soldier says, and each player's game plays it. |
| `ears.py` | The squad's ears: Silero finds each spoken command in the microphone's audio (a 0.4 s pause ends one), and Whisper writes it down on the graphics card, told it is hearing someone give orders to a squad called by the radio alphabet. |
| `settings.py` | Where the Python and models are (Voice Ops' own install in `runtime\`, else Callers'), and the settings below. |
| `setup\` | The installer (`install.ps1`, run by `install-voiceops.bat`), the pinned package lists, the Whisper download (`fetch_models.py`), the self-test, and `seed_packages.py` for `-SeedFrom`. |
| `commands.py` | Turns words into orders for the soldiers named (`parse("Alpha, left three, then up two")`); a move or shot without a name, or a move without a number, is left out. `called()` spots a name said on its own, and the server gives that soldier the order in the next breath. Also handles common mishearings such as "write" for right and "lift" for left. |
| `botvoice.py` | The squad's voice: the recordings in `voice\`, or Kokoro for any line changed since. No line contains a command word, except the answers to orders, which say the order back but never with a name or a way (a test also checks what Whisper hears from each recording). The page keeps listening while a soldier talks, so a command said over it isn't lost, and the server takes the squad's own lines out of what it hears (`without_bot_lines`), and anything shaped like an answer ("Rodger, moving 2."). |
| `tools/make_voice.py` | Records the squad's lines in the natural voice (Qwen3-TTS from Callers) into `voice\`. |
| `static/` | The page: draws the battle the match server sends in 3D (`view3d.js`: the camera, cover cut into its squares and drawn back to front, the soldiers as jointed figures; moving them and the shots smoothly between its updates), turns up, down, left and right into ways on the battlefield for the camera as it is, plays the sounds, streams the microphone to this PC's server, and sends this player's orders to the match server; and the match: its code, joining by code. |
| `launch.ps1` | Starts the server with Voice Ops' own Python (or Callers', on a PC with Callers) and opens an Edge app window with its own profile, so the microphone permission is remembered. It also takes the click-to-join link (`voiceops://join/KQFT`, from the match server's page `/join/KQFT`): a game already open goes to that match, else it starts there. Before starting the game, it runs `setup/update.ps1`. |
| `setup/update.ps1` | Puts the latest version from GitHub in place, if this folder doesn't have it (see Updates). |
| `version.txt` | Which version this folder has (git writes it into GitHub's zips; a clone shows a placeholder). |
| `tools/make_copy.py` | Makes `VoiceOps.zip` for the other player: the game and its installer, without this PC's `runtime\`, logs, certificate and `local.json`. |

## Tests

```powershell
& "$HOME\Callers\runtime\python\python.exe" -s tests\test_commands.py     # the command parser
& "$HOME\Callers\runtime\python\python.exe" -s tests\test_battle.py       # the battle: moves, shots, rounds, who sees what
& "$HOME\Callers\runtime\python\python.exe" -s tools\hear_test.py         # Whisper on 176 spoken commands
& "$HOME\Callers\runtime\python\python.exe" -s tools\ws_test.py           # the running game, over its websocket
```

(With Voice Ops' own install, use `runtime\python\python.exe` instead; `setup\selftest.py` checks the install itself.)

## If something goes wrong

- **The installer stops:** it says why in red. Fix that (most often the internet connection, or the NVIDIA driver),
  then run `install-voiceops.bat` again: it carries on where it stopped. `logs\install.log` has the details.
- **"Voice Ops isn't installed yet" or "the install didn't finish":** run `install-voiceops.bat`.

- **The window says it can't reach the server:** see `logs\server.log` and `logs\launch.log`.
- **It doesn't hear you:** check the microphone permission (the lock icon in the window's address bar) and Windows'
  microphone privacy settings. The light on your soldiers' radio antennas is green while it listens, blue while it
  hears you, yellow while it works out what you said, purple while it's asleep and grey with the microphone off.
- **"Can't reach the match server":** check this PC's internet connection, and the address in `settings.py` (or
  `local.json`). On Fly.io, `fly status` and `fly logs` in `relay\` show whether it runs. You can practise meanwhile;
  the game keeps trying.
- **"No match KQFT right now":** check the code with the other player (their Battle card shows it), and that their
  game is running. A game keeps its code when its window reloads; a new window gets a new one. A match closes when
  Orange's game has been away for two minutes: then Orange starts a new one.
- **"Doesn't match the online server's version":** both players need the same version of Voice Ops: make a fresh copy
  with `tools\make_copy.py`.
- **The other player can't open the address (on one network):** both PCs must be on the same network, Windows must have let Python
  through the firewall on private networks (Windows Security → Firewall → Allow an app), and the network must be set to
  Private. The address can change when the router gives this PC a new one: the Battle card always shows the current one.
- **The other player has no microphone (on one network):** they must open the https address (not http), and allow the microphone in the
  lock (or "Not secure") icon in their address bar.
- **Callers and Voice Ops at the same time:** both fit on a 32 GB card, but close Voice Ops first if Callers
  complains about memory.
