"""Voice Ops (once Voice Maze): two players, each commanding a squad of four soldiers by voice, shoot it out on a
battlefield, built from Callers.

    python voicemaze.py            the page on http://127.0.0.1:8330 (--port N for another)
           --relay wss://...       the match server for matches online (default: settings.RELAY; relay/relay.py)
           --lan                   no online match server: matches on this PC, and a page for a second player on
                                   https://<this PC>:8340 (--lan-port N, --lan-host 127.0.0.1 to keep it on this PC)

Each player runs this on their own PC. Here, the squad's ears hear the player (the page streams the microphone: 16 kHz,
16-bit, over a websocket), Whisper writes it down on this PC's graphics card (ears.py), commands.py turns the words into
orders, and the page sends the orders to the match server, which runs the battle for both players and sends each of
them the battle as it stands, 20 times a second (relay/relay.py, relay/battle.py). Only orders go there, never sound or
words. Online, the match server is on the internet, and the players find each other by a match code. Without one, this
server runs the match server itself, at /match: for practice, and for a second player on the same network, who opens
the https address in a browser without Voice Ops of their own; then this PC hears both players, and words heard on
both microphones at once count only for the player whose microphone heard them louder.

The squad's lines (botvoice.py: made ahead in a natural voice, or else by Kokoro) are fetched from /line/<kind>/<n>.
Started by launch.ps1 (start-voicemaze.bat), with the Python that install-voiceops.bat put in runtime\\ (or Callers'
Python, on a PC that has Callers); settings.py says where the models are. A click-to-join link (voiceops://join/KQFT)
runs launch.ps1 too, which sends the game's open window to that match (POST /join?code=KQFT).
"""
import asyncio
import concurrent.futures
import difflib
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))        # the embedded Python does not add the script's folder by itself

import numpy as np  # noqa: E402
from aiohttp import web  # noqa: E402

import commands  # noqa: E402
import settings  # noqa: E402

sys.path.insert(0, str(HERE / "relay"))
import relay as matches  # noqa: E402  (the match server: practice, and matches on one network)



def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def build(folder=HERE):
    """This copy's version, shown by the game's name: version.txt's commit, short ("" in a git clone, which has a
    placeholder there; GitHub's zips and setup/update.ps1 write the commit)."""
    try:
        v = (folder / "version.txt").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return ""
    return v[:7] if re.fullmatch(r"[0-9a-f]{40}", v) else ""


BUILD = build()


PORT = int(arg("--port", 8330))           # another, to test beside a game
LAN_PORT = int(arg("--lan-port", PORT + 10))   # the other player's page, over https
LAN_HOST = arg("--lan-host", "0.0.0.0")   # 0.0.0.0: open to the other PCs on the network


def relay_url(url):
    """The online server's websocket address, from what settings say (https://host works too)."""
    url = (url or "").strip()
    if not url:
        return ""
    for http, ws in (("https://", "wss://"), ("http://", "ws://")):
        if url.startswith(http):
            url = ws + url[len(http):]
    if not url.startswith(("ws://", "wss://")):
        url = "wss://" + url
    if url.count("/") == 2:                  # no path: the server's own
        url += "/ws"
    return url


RELAY = "" if "--lan" in sys.argv else relay_url(arg("--relay", None) or settings.RELAY)
LOG = "--log" in sys.argv
EXIT_WHEN_CLOSED = "--exit-when-closed" in sys.argv
CLOSE_GRACE = 15            # seconds with no window open before it stops and frees the graphics card
CERT = HERE / "cert"        # the https certificate for the other player's page, made on the first start
WHISPER = concurrent.futures.ThreadPoolExecutor(1, thread_name_prefix="whisper")   # both players share one Whisper


class Shared:
    ears = None
    voice = None
    status = "starting"
    pages = 0               # the host's windows open
    closer = None
    host = None             # the host's page (Session): the newest of its windows still open
    hosts = []              # the host's windows open, oldest first
    guest = None            # the other player's page (Session)
    lan_url = None          # the address the other player opens


S = Shared()


def say(msg):
    print(f"[maze] {msg}", flush=True)


def load_all():
    t0 = time.time()
    S.status = "warming up the squad's ears"
    import ears                      # imported here: torch and Whisper take a few seconds
    S.ears = ears.Ears()
    S.ears.transcribe(np.zeros(16000, np.float32))    # Whisper's first run on the card is slow: not on a command
    S.status = "warming up the squad's voice"
    import botvoice
    S.voice = botvoice.BotVoice()
    S.status = "ready"
    say(f"ready on http://127.0.0.1:{PORT} in {time.time() - t0:.1f}s")
    total = sum(len(v) for v in botvoice.LINES.values())
    say(f"{len(S.voice.made)} of the squad's {total} lines in its natural voice (voice/), the rest by Kokoro")
    S.voice.make_all()               # every line made now, so none waits the first time it is needed
    say("all of the squad's lines are made")


def load_or_report():
    try:
        load_all()
    except BaseException as e:      # SystemExit too: settings says so when the models aren't installed
        traceback.print_exc()
        S.status = f"could not start: {e}"
        say(S.status)


CALL_WAIT = 4.0     # seconds: "Alpha..." then a pause, then the order: the order is still Alpha's
TWIN_WAIT = 1.2     # seconds to wait for the other microphone's copy of the same words


def loudness(audio):
    """How loud a turn is, in dB: the loudest tenth of its 20 ms frames."""
    n = len(audio) // 320
    if n == 0:
        return -120.0
    rms = np.sqrt((audio[:n * 320].reshape(n, 320) ** 2).mean(axis=1) + 1e-12)
    return float(20 * np.log10(np.percentile(rms, 90)))


def similar(a, b):
    """Two microphones' writing of the same words: much the same once read as commands ("Alpha, write three" and
    "Alpha right tree")."""
    ta = [t for t in commands.tokens(a or "") if t not in commands.SEPARATORS]
    tb = [t for t in commands.tokens(b or "") if t not in commands.SEPARATORS]
    return bool(ta and tb) and difflib.SequenceMatcher(None, ta, tb).ratio() >= 0.5


class Session:
    """One page's ears: this PC's player (role "host") or, on one network, the other player's page ("guest"). What its
    microphone hears goes back to that page only, which sends the orders to its own squad, through the match server."""

    def __init__(self, ws, role):
        self.ws = ws
        self.role = role
        self.team = 0 if role == "host" else 1
        self.turns = S.ears.detector()
        self.call = None    # (names, when): soldiers called on their own, waiting for the order in the next breath
        self.speaking = False       # its microphone is in the middle of a turn
        self.speech_start = 0.0
        self.last_audio = 0.0       # when its microphone last sent sound
        self.turns_heard = []       # recent turns: {"start", "end", "level", "text", "done"}

    @property
    def peer(self):
        return S.guest if self.role == "host" else S.host

    async def send(self, obj):
        if not self.ws.closed:
            try:
                await self.ws.send_json(obj)
            except ConnectionError:
                pass

    def twin_of(self, turn):
        """This microphone's turn at the same moment as another microphone's turn, if any."""
        for u in reversed(self.turns_heard):
            overlap = min(u["end"], turn["end"]) - max(u["start"], turn["start"])
            if overlap > 0.5 * min(u["end"] - u["start"], turn["end"] - turn["start"], 1.0):
                return u
        return None

    async def said_by_other(self, turn, text):
        """True if these words were the other player's: in one room each microphone hears both players, so the same
        words heard at the same moment on the other microphone, louder, were said by the player at that one."""
        other = self.peer
        if other is None or time.monotonic() - other.last_audio > 1.0:     # no other microphone on
            return False
        deadline = time.monotonic() + TWIN_WAIT
        while True:
            twin = other.twin_of(turn)
            if twin is not None and twin["done"]:
                break
            if twin is None and not (other.speaking and other.speech_start <= turn["end"] + 0.2):
                return False        # the other microphone heard nothing then
            if time.monotonic() > deadline:
                return False
            await asyncio.sleep(0.05)
        return twin["level"] > turn["level"] and similar(twin["text"], text)

    async def heard(self, text, source, ms=None, turn=None):
        took = f" in {ms} ms" if ms is not None else ""
        if source == "voice":           # the page keeps listening while the bot talks: take out what the bot said
            import botvoice
            text = botvoice.without_bot_lines(text)
            if not text:
                say(f"voice: (only the squad's own voice){took}")
                await self.send({"type": "idle"})
                return
        now = time.monotonic()
        if self.call and now - self.call[1] < CALL_WAIT and not commands.named(text) \
                and not re.search(r"\bfiring\b", text, re.I):
            # "Alpha..." and then, after a pause, "right three": the order is for the soldier just called ("firing" is
            # a soldier answering another order, "Roger, firing!", heard by the microphone: not one for this soldier)
            joined = " and ".join(n.capitalize() for n in self.call[0]) + ", " + text
            if commands.parse(joined):
                text = joined
        call = commands.called(text)
        actions = commands.parse(text)
        short = commands.incomplete(text)    # a move or shot without a name or a number: the page says what's missing
        who = f"{self.role} {source}"
        if turn is not None and (actions or call or short) and await self.said_by_other(turn, text):
            # the other player's words, heard here too: not for this squad (and not shown to this player)
            say(f"{who}: (the other player's words, louder on their microphone){took}")
            await self.send({"type": "heard", "text": "", "actions": [], "incomplete": False, "named": [],
                             "called": [], "source": "other", "ms": ms})
            return
        self.call = (call, now) if call else None
        if actions:
            say(f"{who}: {text!r} -> {' '.join(commands.describe(a) for a in actions)}{took}")
        elif call:
            say(f"{who}: called {' and '.join(call)}, waiting for the order{took}")
        else:      # the microphone hears the whole room: what was not a command is not written down
            what = "a move or shot without a name or a number" if short else "not a command"
            say(f"{who}: ({len(text.split())} words, {what}){took}")
        # the page shows it, and sends the orders (and how many words, not which) to the match server
        await self.send({"type": "heard", "text": text, "actions": actions, "incomplete": short,
                         "named": commands.named(text), "called": call, "source": source, "ms": ms})

    async def mic(self, data):
        self.last_audio = time.monotonic()
        pcm = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
        for kind, audio in self.turns.feed(pcm):
            if kind == "start":
                self.speaking, self.speech_start = True, time.monotonic()
                await self.send({"type": "hearing"})
            elif kind == "end":
                self.speaking = False
                now = time.monotonic()
                import ears
                turn = {"start": min(self.speech_start, now - ears.END_SILENCE - 0.1), "end": now - ears.END_SILENCE,
                        "level": loudness(audio), "text": None, "done": False}
                self.turns_heard = [u for u in self.turns_heard if now - u["end"] < 10] + [turn]
                await self.send({"type": "thinking"})
                t0 = time.time()
                text = await asyncio.get_running_loop().run_in_executor(WHISPER, S.ears.transcribe, audio)
                ms = int((time.time() - t0) * 1000)
                turn["text"], turn["done"] = text, True
                if text:
                    await self.heard(text, "voice", ms, turn)
                else:
                    await self.send({"type": "idle"})
            elif kind == "cancel":
                self.speaking = False
                await self.send({"type": "idle"})


async def ws_handler(request):
    """A page's websocket. The page on the https address (the network) is the other player's; the one on this PC's
    own address is the host's (?as=guest makes it the other player's, to try both on one PC)."""
    role = "guest" if request.secure or request.query.get("as") == "guest" else "host"
    if role == "host":
        S.pages += 1
        say(f"the host's window connected ({S.pages} open)")
    else:
        say("the other player's page connected")
    try:
        return await page_session(request, role)
    finally:
        if role == "host":
            S.pages -= 1
            say(f"the host's window closed ({S.pages} open)")
            if EXIT_WHEN_CLOSED and S.pages == 0:
                S.closer = asyncio.create_task(stop_if_no_window())
        else:
            say("the other player's page closed")


async def page_session(request, role):
    ws = web.WebSocketResponse(max_msg_size=4 * 1024 * 1024, heartbeat=20)
    await ws.prepare(request)
    try:
        while S.status != "ready" and not ws.closed:
            await ws.send_json({"type": "status", "status": S.status})
            if S.status.startswith("could not start"):
                return ws
            await asyncio.sleep(0.5)
    except ConnectionError:
        return ws
    if ws.closed:
        return ws
    if role == "guest" and S.guest is not None and not S.guest.ws.closed:
        await ws.send_json({"type": "full"})
        await ws.close()
        return ws
    import botvoice
    sess = Session(ws, role)
    if role == "host":
        S.hosts.append(sess)
        S.host = sess
    else:
        S.guest = sess
    await ws.send_json({"type": "ready", "lines": botvoice.LINES, "voice": S.voice.version, "role": role,
                        "join": S.lan_url, "relay": RELAY, "build": BUILD})
    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.BINARY:
                await sess.mic(msg.data)
            elif msg.type == web.WSMsgType.TEXT:
                m = json.loads(msg.data)
                if m.get("type") == "text":
                    text = str(m.get("text", ""))[:300].strip()
                    if text:
                        await sess.heard(text, "typed")
                elif m.get("type") == "reset_ears":
                    sess.turns.reset()           # the microphone was off: start each turn afresh
                    sess.speaking = False
    finally:
        if sess in S.hosts:
            S.hosts.remove(sess)
        if S.host is sess:
            S.host = S.hosts[-1] if S.hosts else None
        if S.guest is sess:
            S.guest = None
    return ws


async def stop_if_no_window():
    await asyncio.sleep(CLOSE_GRACE)
    if S.pages == 0:
        say("stopped (no window open)")
        os._exit(0)


async def index(request):
    return web.FileResponse(HERE / "static" / "index.html")


async def line(request):
    if S.voice is None:
        return web.Response(status=503, text="not ready")
    try:
        i = int(request.match_info["i"])
    except ValueError:
        return web.Response(status=404)
    wav = await asyncio.get_running_loop().run_in_executor(None, S.voice.wav, request.match_info["kind"], i)
    if wav is None:
        return web.Response(status=404)
    return web.Response(body=wav, content_type="audio/wav", headers={"Cache-Control": "max-age=3600"})


async def status(request):
    return web.json_response({"status": S.status, "game": "voicemaze"})


async def quit_game(request):
    """The page's Quit button: stops the server at once, which frees the graphics card. Only the game's own page may
    ask (a browser sends where a request comes from as Origin): another website open in the browser could otherwise
    stop the game."""
    origin = request.headers.get("Origin")
    if request.secure:                  # the other player's page can leave, but not stop the host's game
        return web.Response(status=403, text="only the host can stop the game")
    if origin is not None and origin != f"{request.scheme}://{request.host}":
        return web.Response(status=403, text="only the game's own page can stop it")
    say("stopped (Quit button)")
    asyncio.get_running_loop().call_later(0.3, os._exit, 0)     # time for this answer to reach the page
    return web.json_response({"stopping": True})


async def join_link(request):
    """A click-to-join link (voiceops://join/KQFT, given to launch.ps1): the game's window, if one is open, goes to that
    match, and the answer says whether it did (if not, launch.ps1 opens a window there). Only the launcher may ask: a
    browser always says where a request comes from (Origin, Sec-Fetch-Site), so no website open in it can send the game
    off to a match; and never the other player's page."""
    if request.secure or "Origin" in request.headers or "Sec-Fetch-Site" in request.headers:
        return web.Response(status=403, text="only Voice Ops' own launcher can do that")
    code = request.query.get("code", "").upper()
    if not re.fullmatch(r"[A-Z]{4}", code):
        return web.Response(status=400, text="a match code is four letters")
    host = S.host
    if host is None or host.ws.closed:
        return web.json_response({"opened": False})
    await host.send({"type": "join", "code": code})
    say(f"going to match {code} (a join link)")
    return web.json_response({"opened": True})


async def on_start(app):
    app["loading"] = asyncio.get_running_loop().run_in_executor(None, load_or_report)


@web.middleware
async def fresh(request, handler):
    resp = await handler(request)
    if request.path == "/" or request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def lan_ip():
    """This PC's address on the network (no packet is sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("10.254.254.254", 1))
            return sk.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def find_openssl():
    for path in (shutil.which("openssl"), r"C:\Program Files\Git\usr\bin\openssl.exe",
                 r"C:\Program Files\Git\mingw64\bin\openssl.exe"):
        if path and Path(path).exists():
            return path
    return None


def lan_ssl(ip):
    """The https certificate for the other player's page: browsers let a page use the microphone only over https (or
    on the PC's own address). Made once, signed by itself: the other player's browser warns about it the first time."""
    cert, key = CERT / "cert.pem", CERT / "key.pem"
    if not (cert.exists() and key.exists()):
        openssl = find_openssl()
        if openssl is None:
            say("no openssl (it comes with Git for Windows): the other player's page can't use a microphone")
            return None
        CERT.mkdir(exist_ok=True)
        subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out",
                        str(cert), "-days", "3650", "-subj", "/CN=Voice Ops",
                        "-addext", f"subjectAltName=IP:{ip},IP:127.0.0.1,DNS:localhost"],
                       check=True, capture_output=True, timeout=60)
        say(f"made the https certificate in {CERT}")
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.load_cert_chain(str(cert), str(key))
    return ctx


async def serve(app):
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()
    if RELAY:
        say(f"matches online through {RELAY}")
        await asyncio.Event().wait()
    ip = lan_ip() if LAN_HOST == "0.0.0.0" else LAN_HOST
    try:
        ctx = lan_ssl(ip)
        if ctx is not None:
            await web.TCPSite(runner, LAN_HOST, LAN_PORT, ssl_context=ctx).start()
            S.lan_url = f"https://{ip}:{LAN_PORT}"
            say(f"the other player opens {S.lan_url}")
    except (OSError, subprocess.SubprocessError) as e:
        say(f"no page for the other player: {e}")
    await asyncio.Event().wait()


def main():
    if LOG:
        (HERE / "logs").mkdir(exist_ok=True)
        sys.stdout = sys.stderr = open(HERE / "logs" / "server.log", "a", buffering=1, encoding="utf-8")
        say(f"{time.strftime('%Y-%m-%d %H:%M:%S')} starting")
    app = web.Application(middlewares=[fresh])
    app.router.add_get("/", index)
    app.router.add_get("/status", status)
    app.router.add_post("/quit", quit_game)
    app.router.add_post("/join", join_link)
    app.router.add_get("/line/{kind}/{i}", line)
    app.router.add_get("/ws", ws_handler)
    matches.say = lambda text: say(f"match {text}")
    matches.add_routes(app, "/match")      # practice, and matches on one network (online: the match server's own)
    app.router.add_static("/static", HERE / "static")
    app.on_startup.append(on_start)
    try:
        asyncio.run(serve(app))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
