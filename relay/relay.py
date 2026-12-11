"""Voice Ops match server: runs the battle for two to four players, who find each other by a match code.

Each player runs Voice Ops on their own PC: its ears (Whisper, on that PC's graphics card) hear only that player, and
it turns what they say into orders. Only those orders come here, never sound or words: an order says which soldiers do
what, and at most how many words it had. Here the battle runs (battle.py), 20 steps a second, and each player gets it
back as it stands, with their own squad's orders and notes. Each player's orders only ever move their own squad.

The player who starts a match gets a code, such as KQFT, and commands Orange; up to three more type the code in and
get Blue, Green and Purple, in the order they come. They gather in the match's lobby: each says they're ready, and
the first player picks the game (every squad for itself, or with four players two against two) and starts it. Once it
has started nobody new can join, till the first player takes the match back to its lobby. A player whose line drops
comes back to the same match with the key they were given, score and all; a match whose Orange player stays away is
closed after a while. Nothing is kept on disk, and the log has only codes and counts.

    python relay.py                listens on port 8080, or $PORT (--port N, --host 0.0.0.0)

/join/KQFT is the match's click-to-join link: the page's button opens the other player's Voice Ops straight into it.

Voice Ops runs this same server inside itself (voicemaze.py, at /match) for practice and for a second player on
the same network, so the pages always play the same way.

From a page, the first message on its websocket:
    {"type": "create", "v": 5, "code": "KQFT", "key": "..."}   start a match (code and key: the same one back)
    {"type": "join", "v": 5, "code": "KQFT", "key": "..."}     join one (key: the same seat back)
then its player's orders, any time:
    {"type": "orders", "actions": [...], "spoken": true, "words": 3, "quiet": true, ...}   (battle.Match.obey;
    "words" means said or typed, not keyed, so the soldiers given an order answer it)
To a page:
    {"type": "room", "code": "KQFT", "role": "host" | "guest", "team": 0..3, "key": "..."}
    {"type": "peer", "joined": true | false, "team": 0..3}     another player came or went
    {"type": "field", ...}                                     a new battlefield (battle.Field.msg)
    {"type": "state", ...}                                     the battle, 20 times a second (battle.Match.state_for)
    {"type": "nomatch"} / {"type": "full"} / {"type": "started"} / {"type": "version", "need": 5} / {"type": "closed"}
                                                               and it closes ("started": the game is under way)
"""
import asyncio
import json
import os
import random
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))     # battle.py (the embedded Python doesn't add this folder)

from aiohttp import WSMsgType, web  # noqa: E402

import battle  # noqa: E402

VERSION = 5                           # the pages' protocol; a page sends its own as "v"
SEATS = battle.MAX_SQUADS             # players a match has room for
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O: codes are read out over the phone
CODE_LEN = 4
MAX_ROOMS = 1000
MAX_MSG = 64 * 1024                   # orders are small
FIRST_WAIT = 15                       # seconds for a page to say what it wants
TICK = 0.05                           # the battle steps 20 times a second, and each player gets it each time
HOST_GRACE = 120                      # seconds a match waits for its Orange player to come back
BACKLOG = 8                           # messages waiting for a slow line: past this, a state is skipped


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def say(text):
    print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)


def pack(obj):
    return json.dumps(obj, separators=(",", ":"))


class Seat:
    """A player's line to their match: what goes out waits in a queue, so a slow line never holds the battle up."""

    def __init__(self, ws, key):
        self.ws, self.key = ws, key
        self.out = asyncio.Queue()
        self.sent_seed = None
        self.writer = asyncio.create_task(self._write())

    async def _write(self):
        while True:
            data = await self.out.get()
            if data is None or self.ws.closed:
                return
            try:
                await self.ws.send_str(data)
            except (ConnectionError, RuntimeError):
                return

    def put(self, obj):
        self.out.put_nowait(pack(obj))

    def close(self):
        self.out.put_nowait(None)


class Room:
    def __init__(self, code):
        self.code = code
        self.match = battle.Match(seats=SEATS, lobby=True)
        self.seats = [None] * SEATS                # each player's line: Orange's, Blue's, Green's, Purple's
        self.keys = [secrets.token_urlsafe(12)] + [None] * (SEATS - 1)
        self.made = time.time()
        self.host_gone_at = None

    def tick(self, now):
        self.match.step(now)
        for team, seat in enumerate(self.seats):
            if seat is None:
                continue
            if seat.sent_seed != self.match.seed:
                seat.put(self.match.field_msg())
                seat.sent_seed = self.match.seed
            if seat.out.qsize() < BACKLOG:         # a slow line skips a state; its sounds and notes wait for the next
                seat.put(self.match.state_for(team))


ROOMS = {}


def new_code(wanted=None):
    if isinstance(wanted, str) and len(wanted) == CODE_LEN and all(c in LETTERS for c in wanted) and wanted not in ROOMS:
        return wanted
    for _ in range(200):
        code = "".join(random.choice(LETTERS) for _ in range(CODE_LEN))
        if code not in ROOMS:
            return code
    return None


async def ticker():
    """Every match on by one step, 20 times a second; a match its Orange player left long ago is closed."""
    next_at = time.monotonic()
    while True:
        now = time.monotonic()
        for room in list(ROOMS.values()):
            try:
                room.tick(now)
            except Exception as e:          # one match's bug must not stop the others
                say(f"{room.code}: {type(e).__name__}: {e}")
            if room.host_gone_at is not None and now - room.host_gone_at > HOST_GRACE:
                close_room(room, "the other player's game didn't come back")
        next_at = max(next_at + TICK, time.monotonic())
        await asyncio.sleep(next_at - time.monotonic())


def close_room(room, why):
    if ROOMS.get(room.code) is room:
        del ROOMS[room.code]
        say(f"{room.code} closed after {(time.time() - room.made) / 60:.0f} min ({why}; {len(ROOMS)} matches)")
    for seat in room.seats:
        if seat is not None:
            seat.put({"type": "closed"})
            seat.close()
            asyncio.create_task(seat.ws.close())
    room.seats = [None] * SEATS


async def start_ticker(app):
    app["ticker"] = asyncio.create_task(ticker())


async def refuse(ws, msg):
    try:
        await ws.send_json(msg)
        await ws.close()
    except (ConnectionError, RuntimeError):
        pass
    return ws


async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=MAX_MSG)
    await ws.prepare(request)
    try:
        first = await ws.receive_json(timeout=FIRST_WAIT)
    except (asyncio.TimeoutError, TypeError, ValueError):
        return await refuse(ws, {"type": "error", "why": "say create or join first"})
    if not isinstance(first, dict) or first.get("type") not in ("create", "join"):
        return await refuse(ws, {"type": "error", "why": "say create or join first"})
    if first.get("v") != VERSION:
        return await refuse(ws, {"type": "version", "need": VERSION})

    code, key = str(first.get("code") or "").upper()[:8], first.get("key")
    room = ROOMS.get(code)
    if first["type"] == "create":
        team = 0
        if room is None or not key or key != room.keys[0]:      # not this match's Orange player coming back
            if len(ROOMS) >= MAX_ROOMS:
                return await refuse(ws, {"type": "error", "why": "the server is full, try again later"})
            code = new_code(code)
            if code is None:
                return await refuse(ws, {"type": "error", "why": "no code free, try again"})
            room = ROOMS[code] = Room(code)
            say(f"{code} opened ({len(ROOMS)} matches)")
    else:
        if room is None:
            return await refuse(ws, {"type": "nomatch", "code": code})
        match = room.match
        team = next((t for t in range(1, SEATS) if key and key == room.keys[t]), None)    # one of its players, back
        if team is not None and not match.lobby and team not in match.active:
            team = None                             # ... who left before the game started: a newcomer now
        if team is None:
            if not match.lobby:                     # the game is under way: nobody new till it's back in its lobby
                return await refuse(ws, {"type": "started", "code": code})
            team = next((t for t in range(1, SEATS) if room.seats[t] is None), None)
            if team is None:
                return await refuse(ws, {"type": "full", "code": code})
            room.keys[team] = secrets.token_urlsafe(12)
            say(f"{code} joined ({battle.TEAMS[team]})")

    now = time.monotonic()
    old, seat = room.seats[team], Seat(ws, room.keys[team])
    room.seats[team] = seat
    if old is not None:                             # the same player again (a reload): the old line goes
        old.close()
        asyncio.create_task(old.ws.close())
    if team == 0:
        room.host_gone_at = None
    room.match.set_present(team, True, now)
    others = [s for t, s in enumerate(room.seats) if s is not None and t != team]
    seat.put({"type": "room", "code": code, "role": "host" if team == 0 else "guest", "team": team,
              "key": room.keys[team]})
    seat.put({"type": "peer", "joined": bool(others), "team": 0 if team else 1})
    if old is None:
        for other in others:
            other.put({"type": "peer", "joined": True, "team": team})

    try:
        async for msg in ws:
            if msg.type == WSMsgType.ERROR:
                break
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                data = json.loads(msg.data)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("type") == "orders" and room.seats[team] is seat:
                room.match.obey(team, data, time.monotonic())
    finally:
        seat.close()
        if room.seats[team] is seat:
            room.seats[team] = None
            room.match.set_present(team, False, time.monotonic())
            for other in room.seats:
                if other is not None:
                    other.put({"type": "peer", "joined": False, "team": team})
            if team == 0:
                room.host_gone_at = time.monotonic()
            say(f"{code}: {battle.TEAMS[team]}'s game left")
    return ws


async def index(request):
    return web.Response(text=f"Voice Ops match server: {len(ROOMS)} matches open.\n")


# The click-to-join link's page: /join/KQFT. A link to it works in any chat or email (they make only web addresses into
# links); its button opens voiceops://join/KQFT, which Voice Ops' launcher took for itself on that PC (launch.ps1), and
# the game opens (or goes) straight into that match. Without Voice Ops it says how to get it.
REPO = "https://github.com/BobbyEBaby/voice-ops"     # this version of the game: its own repository
GAME = REPO
DOWNLOAD = REPO + "/archive/refs/heads/main.zip"
SETUP = REPO + "/releases/latest/download/VoiceOpsSetup.exe"      # tools\make_setup.ps1, tools\publish_setup.ps1
JOIN_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Join match @CODE - Voice Ops</title>
<style>
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: #12142a; color: #eef0ff;
         font: 16px/1.5 "Segoe UI", system-ui, sans-serif; }
  main { max-width: 560px; margin: 24px; padding: 28px 32px; background: #1b1e3a; border: 1px solid #2f3460;
         border-radius: 16px; }
  h1 { margin: 0 0 6px; font-size: 24px; } h2 { margin: 26px 0 6px; font-size: 16px; color: #9aa0c8; }
  .code { color: #78e3a6; letter-spacing: 3px; font-weight: 700; }
  .go { display: block; margin: 20px 0 8px; padding: 14px 18px; border-radius: 12px; background: #78e3a6;
        color: #10131f; font-weight: 700; font-size: 18px; text-align: center; text-decoration: none; }
  .go:hover { background: #9af0be; }
  .muted, ol { color: #9aa0c8; font-size: 14px; } a { color: #7cc4ff; } b { color: #eef0ff; }
  li { margin: 4px 0; }
</style></head>
<body><main>
<h1>Voice Ops</h1>
<p>@LEAD</p>
<a class="go" href="voiceops://join/@CODE">Open Voice Ops and join @CODE</a>
<p class="muted">Your browser asks first whether to open it: allow it. Voice Ops starts (or, if it's open, goes) straight
into the match, where you get the next free squad.</p>
<h2>Nothing happened?</h2>
<p class="muted">Then Voice Ops isn't on this PC yet, or hasn't been started since it was updated:</p>
<ol>
<li>Download <a href="@SETUP">VoiceOpsSetup.exe</a> and run it. Windows may say it protected your PC, because the file
  isn't from a known publisher: choose <b>More info</b>, then <b>Run anyway</b>. It puts the game in a folder, an icon
  on your desktop, and starts the game's installer. (Or do that by hand: download <a href="@DOWNLOAD">the zip</a>, or
  get it from <a href="@GAME">its page</a>, unzip it anywhere, and double-click <b>install-voiceops.bat</b>.)</li>
<li>Let the installer finish. It downloads about 5 GB and needs an NVIDIA graphics card, RTX 20 series or newer. A copy
  that's already installed doesn't need it.</li>
<li>Start Voice Ops from the icon on your desktop (or <b>start-voicemaze.bat</b> in its folder), then press the button
  above again. Or type the code <span class="code">@CODE</span> on its start card, under "Joining the other player's
  match instead?".</li>
</ol>
</main></body></html>
"""


async def join_page(request):
    code = request.match_info["code"].upper()
    if len(code) != CODE_LEN or any(c not in LETTERS for c in code):
        return web.Response(status=404, text="That isn't a Voice Ops match code: a code is four letters, such as KQFT.\n")
    room = ROOMS.get(code)
    if room is None:
        lead = (f'No match <span class="code">{code}</span> is open right now: it may have ended. Ask the other player '
                "for a new link: it's on the Battle card in their Voice Ops.")
    elif not room.match.lobby:
        lead = (f'Match <span class="code">{code}</span> has already started. You can join when the player who started '
                "it takes it back to the lobby.")
    elif all(s is not None for s in room.seats):
        lead = f'Match <span class="code">{code}</span> already has all four of its players.'
    else:
        lead = f'The other player\'s match <span class="code">{code}</span> is waiting for you.'
    page = (JOIN_PAGE.replace("@LEAD", lead).replace("@CODE", code).replace("@DOWNLOAD", DOWNLOAD).replace("@SETUP", SETUP)
            .replace("@GAME", GAME))
    return web.Response(text=page, content_type="text/html", headers={
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; "
                                   "frame-ancestors 'none'"})


def add_routes(app, path="/ws"):
    """The match server on an aiohttp app (its own, or Voice Ops' own at /match)."""
    app.router.add_get(path, ws_handler)
    app.on_startup.append(start_ticker)


def main():
    port, host = int(arg("--port", os.environ.get("PORT", 8080))), arg("--host", "0.0.0.0")
    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/join/{code}", join_page)
    add_routes(app)
    say(f"Voice Ops match server on {host}:{port}")
    web.run_app(app, host=host, port=port, print=None)


if __name__ == "__main__":
    main()
