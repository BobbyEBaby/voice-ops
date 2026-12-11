"""Voice Ops: the battle's rules, run by the match server (relay.py), online or in a player's own Voice Ops.

Two squads of four (team 0 Orange, landing on the left; team 1 Blue, on the right) on a battlefield with cover. Each
player's own Voice Ops hears them and turns what they said into orders (commands.py); the orders come here, and only
ever move that player's own squad. Here the soldiers move along their orders, the shots fly, one hit takes a soldier
out, and a squad all down ends the round. Each player gets the battle as it stands many times a second (state_for),
with their own squad's orders and notes, and the battlefield (field_msg) when a round starts on a new one.

With three or four players (team 2 Green, team 3 Purple) the battlefield is a cross, a squad landing at the end of
each arm, and the round goes to the last side standing: every squad for itself ("ffa"), or with four players two
against two ("2v2": Orange and Green against Blue and Purple). A match server's match starts in its lobby: the
players say they're ready, the first player (team 0) picks the game and starts it, and nobody new joins till that
player takes it back to the lobby.

Nothing here talks to the network or keeps time by itself: the server calls obey() with each player's orders and
step() many times a second, with the time.
"""
import math
import random

DX = {"up": 0, "right": 1, "down": 0, "left": -1}
DY = {"up": -1, "right": 0, "down": 1, "left": 0}
OPP = {"up": "down", "right": "left", "down": "up", "left": "right"}
DIR_NAMES = ["up", "right", "down", "left"]
SPEEDS = [3, 4.5, 6.5, 9, 13]          # squares (meters) a second
REWIND_SPEED = 18
QUEUE_MAX = 16
NEXT_ROUND_AFTER = 5                   # seconds of the "round over" banner
SHOT_SPEED = 16                        # squares a second
SHOT_GAP = 0.22                        # seconds between the shots of "shoot left three times"
MAP_W, MAP_H = 40, 26                  # squares: the battlefield. A square is a meter: orders are in meters
VOICE_GAP = 1.2                        # a squad says a line not more often than this (unless it must)
ANSWERS_WAITING = 6                    # a squad's answers to orders, said one after another: at most this many wait
# A squad: each soldier's name, its name on screen, and where it starts from its landing zone's middle square
SQUAD = [("alpha", "Alpha", (0, -1)), ("bravo", "Bravo", (1, -1)), ("charlie", "Charlie", (0, 0)), ("delta", "Delta", (1, 0))]
NAMES = [s[0] for s in SQUAD]
LABELS = {s[0]: s[1] for s in SQUAD}
TEAMS = ["Orange", "Blue", "Green", "Purple"]
MAX_SQUADS = len(TEAMS)
CROSS, CROSS_ARM = 44, 16              # three or four squads: a cross this long each way, its arms this wide
MODES = ("ffa", "2v2")                 # every squad for itself; or two against two (four players)
ORDER_KINDS = {"move", "shoot", "stop", "undo", "restart", "new", "hint", "faster", "slower", "sleep", "wake", "focus",
               "bots", "ready", "mode", "start", "lobby"}
# 1 player: the computer commands the other squad, by the same rules as a player (its soldiers move and fire only as
# it tells them, and one hit takes one out). It sends each soldier a few squares at a time toward the player's squad,
# and when one of theirs is in a soldier's line of fire (its row or column, no cover between), that soldier halts,
# takes a moment to aim, and fires. The times below are its pace at level 3: about as long as saying an order takes.
BOT_START = (4.0, 6.0)                 # seconds into a round before each of its soldiers sets off
BOT_PAUSE = (1.2, 2.6)                 # seconds it waits between one go forward and the next
BOT_AIM = (1.4, 2.6)                   # seconds from having a soldier in its line of fire to its shot
BOT_LOOK = 0.15                        # seconds between a soldier's looks round
# Its level: 1 at the start of a match, one more for each round the player wins (a round lost is played again at the
# same level), LEVEL_MAX at most. Level 1 is at half pace and simple; each level is quicker and knows more.
#   slow: its times (above) take this many times as long, and its soldiers walk that much slower (never faster than
#         a player's)
#   bound: squares a soldier goes at a time            sees: how far along its row or column it notices a soldier
#   flank: two of its soldiers come round a side       stray: how often a soldier wanders off its way instead
LEVEL_MAX = 9
BOT_LEVELS = [
    {"slow": 2.0, "bound": 2, "sees": 8, "flank": False, "stray": 0.3},      # level 1: half the pace of level 3
    {"slow": 1.5, "bound": 3, "sees": 12, "flank": False, "stray": 0.15},
    {"slow": 1.0, "bound": 4, "sees": 18, "flank": True, "stray": 0.0},
    {"slow": 0.85, "bound": 4, "sees": 99, "flank": True, "stray": 0.0},
    {"slow": 0.7, "bound": 5, "sees": 99, "flank": True, "stray": 0.0},
    {"slow": 0.6, "bound": 6, "sees": 99, "flank": True, "stray": 0.0},
    {"slow": 0.5, "bound": 6, "sees": 99, "flank": True, "stray": 0.0},
    {"slow": 0.42, "bound": 6, "sees": 99, "flank": True, "stray": 0.0},
    {"slow": 0.35, "bound": 6, "sees": 99, "flank": True, "stray": 0.0},     # level 9: a shot well inside a second
]


def bot_level(level):
    return BOT_LEVELS[max(1, min(LEVEL_MAX, level)) - 1]
DIR_WORDS = set(DIR_NAMES) | {"forward", "back", "same"}

# What the soldiers say (their speech bubbles here; each player's own Voice Ops plays line i of a kind in the squad's
# voice, botvoice.py). Short on purpose, shortest of all in a fight. Said like a person, a cheerful little buddy, not a
# robot. Also kept out: words that are commands only in a phrase ("never", "hang on", "my bad", "from the beginning");
# shoot, fire, blast, zap, pew; and anything a lone command word could be heard in ("Whoosh" as "whoa", "No rush" as
# "no"). Changing a line here means making its recording again (tools/make_voice.py).
LINES = {
    "hello": ["Ready when you are.", "In position.", "Locked and loaded."],
    "bonk": ["Blocked!", "Path's blocked!", "Can't get through!", "Solid wall."],
    "huh": ["Didn't catch that.", "Unclear, over.", "Garbled, over.", "Didn't copy."],
    "win": ["Objective secure.", "Good work.", "Hostiles neutralized.", "Mission complete!"],
    "hint": ["No intel on that.", "Checking the map."],
    "undo": ["Reversing.", "As you were."],
    "restart": ["Resetting.", "Regrouping."],
    "fresh": ["Fresh terrain.", "Unknown ground. Stay sharp."],
    "faster": ["Double time!", "Pushing the pace."],
    "slower": ["Easing off.", "Steady pace."],
    "sleep": ["Radio silence.", "Going dark."],
    "wake": ["Comms open.", "Reading you loud and clear."],
    "zap": ["Got him!", "Target hit!", "Enemy hit!"],     # a soldier of the other squad hit
    "hurt": ["Contact!", "Incoming!", "Taking hits!"],
    "caught": ["I'm hit!", "They got me!"],               # hit
    "clear": ["All clear! Head for the chopper!", "Area secure! Time to fly!"],
    "locked": ["Not yet, hostiles remain!", "We can't leave yet!"],
    # Answers to an order (said or typed; keys get none): the first soldier named says what it does, and the rest of a
    # group that they heard, one after another. Unlike the lines above, these say the order back ("firing" and all), so
    # Voice Ops also takes out anything shaped like one (botvoice.without_bot_lines). None has a name or a way in it,
    # so heard back, none can move a soldier. "ack_move" line i is a move of i + 1 meters (a square is a meter).
    "ack_move": ["Roger, moving one meter."] + [
        f"Roger, moving {n} meters." for n in ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
                                               "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
                                               "seventeen", "eighteen", "nineteen", "twenty")],
    "ack_go": ["Roger, on my way.", "Copy, on my way."],    # all the way, a dash, further, or several moves at once
    "ack_fire": ["Roger, firing!", "Copy, firing!"],
    "ack_stop": ["Roger, holding.", "Copy, holding."],
    "ack_copy": ["Copy!", "Roger that!", "On it!", "Wilco!"],
}


def talk_time(text):
    """About how long a line takes to say, in seconds: the next answer waits that long."""
    return 0.4 + 0.065 * len(text)      # the recordings: "Roger, moving two meters." 1.7 s, "Copy!" 0.5 s

COVER_SHARE = 0.2        # about this share of a battlefield is cover
# what the cover is made of, and how often: (kind, weight)
COVER_KINDS = [("sandbags", 5), ("nest", 2), ("building", 2), ("crates", 2), ("trees", 2), ("barrels", 1),
               ("barrier", 1), ("wreck", 1)]


def half_up(v):
    """Rounds .5 up, as the page does (Python's round() goes to the even number)."""
    return int(math.floor(v + 0.5))


def r2(v):
    return round(v, 2)


# ---- the battlefield ----------------------------------------------------------------------------------------------
def cover_piece(rand):
    """One piece of cover, at (0, 0): its kind, size and squares."""
    r, kind = rand() * sum(w for _, w in COVER_KINDS), COVER_KINDS[0][0]
    for k, weight in COVER_KINDS:
        r -= weight
        if r < 0:
            kind = k
            break

    def n(lo, hi):
        return lo + int(rand() * (hi - lo + 1))

    def rect(w, h):
        return [(x, y) for y in range(h) for x in range(w)]

    across = rand() < 0.5                    # lying left-right (else up-down)

    def line(length):
        return rect(length, 1) if across else rect(1, length)

    if kind == "sandbags":
        cells = line(n(2, 5))
    elif kind == "barrier":
        cells = line(n(2, 4))
    elif kind == "barrels":
        cells = line(n(1, 2))
    elif kind == "crates":
        cells = rect(2, 2) if rand() < 0.35 else line(n(1, 2))
    elif kind == "trees":
        k, drop = rand(), int(rand() * 4)
        cells = [(0, 0)] if k < 0.3 else rect(2, 2) if k < 0.6 else [c for i, c in enumerate(rect(2, 2)) if i != drop]
    elif kind == "building":
        cells = rect(n(3, 5), n(2, 4))
    elif kind == "wreck":
        cells = rect(3, 2) if across else rect(2, 3)
    else:                                    # a nest: sandbags round a square to crouch in, open on one side
        gap = {"up": (1, 0), "down": (1, 2), "left": (0, 1), "right": (2, 1)}[DIR_NAMES[int(rand() * 4)]]
        cells = [c for c in rect(3, 3) if c != (1, 1) and c != gap]
    return {"kind": kind, "across": across, "cells": cells,
            "w": max(c[0] for c in cells) + 1, "h": max(c[1] for c in cells) + 1}


class Field:
    """A battlefield: open ground with cover on it (buildings, sandbags, crates, trees ...). Cover fills whole squares,
    and nothing walks or shoots through it. Each squad lands in its landing zone (3 by 3): Orange's in the middle of the
    left edge, Blue's in the middle of the right. Each piece of cover keeps open ground all round it (two squares round a
    building or a wreck), the zones are kept clear, and a piece that would cut any open square off is not put down, so
    every soldier can reach every open square."""

    def __init__(self, w, h, seed, squads=2):
        rand = random.Random(seed).random
        self.w, self.h, self.seed = w, h, seed
        self.solid = bytearray(w * h)
        self.cover, self.marks = [], []
        mx, my = w // 2, h // 2
        # each squad's 2 by 2 block starts here (see SQUAD), in its zone, facing this way: the first two squads at the
        # left and right, a third at the top, a fourth at the bottom
        places = [((1, my), (0, my - 1, 2, my + 1), "right"), ((w - 3, my), (w - 3, my - 1, w - 1, my + 1), "left"),
                  ((mx - 1, 2), (mx - 1, 0, mx + 1, 2), "down"), ((mx - 1, h - 2), (mx - 1, h - 3, mx + 1, h - 1), "up")]
        self.starts = [p[0] for p in places[:squads]]
        self.lzs = [p[1] for p in places[:squads]]
        self.facings = [p[2] for p in places[:squads]]
        self.void = []                                    # not ground at all: the corners round a cross (x0, y0, x1, y1)
        if squads > 2:
            a = CROSS_ARM // 2
            self.void = [(0, 0, mx - a - 1, my - a - 1), (mx + a, 0, w - 1, my - a - 1),
                         (0, my + a, mx - a - 1, h - 1), (mx + a, my + a, w - 1, h - 1)]
            for x0, y0, x1, y1 in self.void:
                for y in range(y0, y1 + 1):
                    for x in range(x0, x1 + 1):
                        self.solid[y * w + x] = 1
        ground = w * h - sum(self.solid)
        keep = bytearray(w * h)                           # the zones and a square round them: no cover
        for x0, y0, x1, y1 in self.lzs:
            for y in range(y0 - 1, y1 + 2):
                for x in range(x0 - 1, x1 + 2):
                    if self.inside(x, y):
                        keep[y * w + x] = 1
        most = {"building": max(2, half_up(ground / 170)), "wreck": max(1, half_up(ground / 450))}
        made, want, covered, tries = {}, half_up(ground * COVER_SHARE), 0, 0
        while covered < want and tries < (4000 if not self.void else 9000):
            tries += 1
            p = cover_piece(rand)
            if made.get(p["kind"], 0) >= most.get(p["kind"], 10 ** 9):
                continue
            x0, y0 = int(rand() * (w - p["w"] + 1)), int(rand() * (h - p["h"] + 1))
            cells = [(x0 + dx, y0 + dy) for dx, dy in p["cells"]]
            gap = 2 if p["kind"] in ("building", "wreck") else 1
            if not all(self._fits(keep, x, y, gap) for x, y in cells):
                continue
            for x, y in cells:
                self.solid[y * w + x] = 1
            if not self._all_reachable():
                for x, y in cells:
                    self.solid[y * w + x] = 0
                continue
            self.cover.append({**p, "x0": x0, "y0": y0, "cells": cells, "seed": int(rand() * 2 ** 32)})
            made[p["kind"]] = made.get(p["kind"], 0) + 1
            covered += len(cells)
        for _ in range(half_up(w * h / 8)):                # marks on the ground, only for looks
            r = rand()
            self.marks.append({"x": round(rand() * w, 3), "y": round(rand() * h, 3), "size": round(0.6 + rand() * 0.8, 3),
                               "turn": round(rand() * math.pi, 3),
                               "kind": "crater" if r < 0.1 else "dirt" if r < 0.3 else "scorch" if r < 0.38 else "grass"})
        if self.void:                                     # none off the ground, nor over its edge
            self.marks = [m for m in self.marks if not any(
                x0 - 1 <= m["x"] <= x1 + 2 and y0 - 1 <= m["y"] <= y1 + 2 for x0, y0, x1, y1 in self.void)]

    def inside(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h

    def _fits(self, keep, x, y, gap):
        """A square cover may go on: on the field, out of the zones, and gap squares from other cover (corners too)."""
        if not self.inside(x, y) or keep[y * self.w + x]:
            return False
        for dy in range(-gap, gap + 1):
            for dx in range(-gap, gap + 1):
                if self.inside(x + dx, y + dy) and self.solid[(y + dy) * self.w + x + dx]:
                    return False
        return True

    def _all_reachable(self):
        """Every open square can be reached from Orange's landing zone."""
        w = self.w
        open_ = len(self.solid) - sum(self.solid)
        start = self.starts[0][1] * w + self.starts[0][0]
        seen, q = bytearray(w * self.h), [start]
        seen[start] = 1
        for i in q:
            x, y = i % w, i // w
            for d in DIR_NAMES:
                nx, ny = x + DX[d], y + DY[d]
                j = ny * w + nx
                if self.inside(nx, ny) and not self.solid[j] and not seen[j]:
                    seen[j] = 1
                    q.append(j)
        return len(q) == open_

    def is_open(self, x, y, d):
        """A soldier (or a shot) can go from (x, y) one square that way: not off the field, not into cover."""
        nx, ny = x + DX[d], y + DY[d]
        return self.inside(x, y) and self.inside(nx, ny) and not self.solid[ny * self.w + nx]

    def path_to(self, x, y, tx, ty):
        """The shortest way from (x, y) to (tx, ty), as the squares after the first."""
        w = self.w
        prev = [-1] * (w * self.h)
        start, goal = y * w + x, ty * w + tx
        prev[start] = start
        q = [start]
        for i in q:
            if i == goal:
                break
            cx, cy = i % w, i // w
            for d in DIR_NAMES:
                if not self.is_open(cx, cy, d):
                    continue
                j = (cy + DY[d]) * w + cx + DX[d]
                if prev[j] == -1:
                    prev[j] = i
                    q.append(j)
        if prev[goal] == -1:
            return []
        out, i = [], goal
        while i != start:
            out.append((i % w, i // w))
            i = prev[i]
        return out[::-1]

    def msg(self):
        """The battlefield, for the pages to draw."""
        return {"type": "field", "seed": self.seed, "w": self.w, "h": self.h,
                "cover": [{**p, "cells": [list(c) for c in p["cells"]]} for p in self.cover],
                "marks": self.marks, "starts": [list(s) for s in self.starts], "void": [list(v) for v in self.void],
                "lzs": [{"x0": a, "y0": b, "x1": c, "y1": d} for a, b, c, d in self.lzs]}


# ---- orders as they come ------------------------------------------------------------------------------------------
def clean_names(names):
    return [n for n in names if n in NAMES][:4] if isinstance(names, list) else []


def clean_orders(actions):
    """A player's orders as their page sent them: only known kinds, ways and names, numbers kept in bounds."""
    out = []
    for a in actions[:20] if isinstance(actions, list) else []:
        if not isinstance(a, dict) or a.get("kind") not in ORDER_KINDS:
            continue
        o = {"kind": a["kind"]}
        if a.get("dir") in DIR_WORDS:
            o["dir"] = a["dir"]
        for k, lo, hi in (("steps", 0, 40), ("shots", 1, 10)):
            v = a.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
                o[k] = max(lo, min(hi, int(v)))
        if "far" in a:
            o["far"] = bool(a["far"])
        if "on" in a:                         # "bots" and "ready": on or off
            o["on"] = bool(a["on"])
        if a.get("mode") in MODES:
            o["mode"] = a["mode"]
        who = clean_names(a.get("who"))
        if who:
            o["who"] = who
        out.append(o)
    return out


def number(v, lo, hi, default=0):
    return max(lo, min(hi, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else default


# ---- the soldiers -------------------------------------------------------------------------------------------------
class Soldier:
    def __init__(self, team, name, x, y, facing=None):
        self.team, self.name, self.label = team, name, LABELS[name]
        self.x, self.y, self.rx, self.ry = x, y, float(x), float(y)
        self.facing = facing or ("left" if team else "right")
        self.moving, self.frm, self.to, self.t = False, None, None, 0.0
        self.shake, self.shake_dir = 0.0, "right"
        self.bubble = None           # (text, until)
        self.flash = None            # (way, until): the muzzle flash
        self.called_at = -100.0
        self.current = None          # the order being carried out
        self.queue = []              # orders waiting
        self.history = []            # the squares each finished move went through, for "undo"
        self.pending_undo = False
        self.shot_queue = []         # ways of the shots still to fire ("shoot left three times")
        self.next_shot_at = 0.0
        self.last_shot_dir = None    # for "shoot again"
        self.down = False            # hit: out for the rest of the round
        # commanded by the computer: when it next looks round, when it may next set off, and its aim (way, fires at)
        self.bot_at, self.bot_go, self.bot_aim = 0.0, 0.0, None

    def orders(self):
        """Its orders, for its player's Squad card: the one under way first ("c"), then those queued; "rw" while it
        rewinds."""
        rw = bool(self.current and self.current.get("rewind"))
        cur = [self.current["action"]] if self.current and not rw else []
        return {"rw": 1 if rw else 0, "c": len(cur), "a": cur + self.queue}


# ---- a match ------------------------------------------------------------------------------------------------------
class Match:
    """Squads on a battlefield, round after round. present[team]: that squad's player is connected (with nobody
    there, a squad just stands, unless bots[team]: then the computer commands it; an order to start the next round
    mid-round counts only then).

    seats: how many players it has room for (2, or MAX_SQUADS on a match server); every list by team is that long.
    active: the teams in the battle (two of them on the plain battlefield, more on the cross); side[team]: squads
    with the same number are on one side, and a round goes to the last side standing.
    lobby: the players are still gathering (a match server's match starts so): nothing moves, each says "ready", and
    team 0 picks the game ("mode") and starts it ("start") with whoever is there, or takes it back ("lobby")."""

    def __init__(self, seed=None, seats=2, lobby=False):
        self.rng = random.Random(seed)
        self.size = seats
        self.present = [False] * seats
        self.bots = [False] * seats  # a squad the computer commands: the other squad's player is playing by themself
        self.level = 1               # ... and how well it does (see BOT_LEVELS)
        self.outbox = [[] for _ in range(seats)]     # each player's sounds, sparks, lines and notes, till their next state
        self.now = 0.0
        self.last_step = None
        self.score, self.round, self.speed = [0] * seats, 0, 2
        self.asleep = [False] * seats        # each player's "stop listening": their spoken orders wait for "wake up"
        self.voice_at = [-100.0] * seats
        self.last_pick = {}
        self.active, self.side, self.mode = [0, 1], list(range(seats)), "ffa"
        self.has_lobby = self.lobby = lobby
        self.ready = [False] * seats
        self.seed = None
        self.setup_round(self.new_seed())

    # -- the players --
    def set_present(self, team, there, now):
        self.now = now
        self.present[team] = there
        self.ready[team] = False
        if there:
            self.bots[team] = False          # a player came: the squad is theirs
        self.outbox[team] = []
        self.answers[team] = []
        if not there:
            self.asleep[team] = False
            for m in self.standing(team):
                self.stop_soldier(m)

    def ev(self, e, team=None):
        """Something for one player (team), or all: sent with their next state."""
        for t in range(self.size):
            if (team is None or t == team) and self.present[t]:
                self.outbox[t].append(e)
                del self.outbox[t][:-200]

    def sfx(self, name, team=None):
        self.ev({"k": "sfx", "n": name}, team)

    def note(self, team, text):
        self.ev({"k": "note", "text": text}, team)

    # -- rounds --
    def new_seed(self):
        return self.rng.randrange(2 ** 32)

    def setup_round(self, seed):
        """A round on the battlefield with this seed (the same seed again: "start over"), both squads in their zones."""
        self.seed = seed
        plain = len(self.active) <= 2                    # two squads: the plain battlefield; more: the cross
        self.field = Field(MAP_W if plain else CROSS, MAP_H if plain else CROSS, seed, len(self.active))
        self.squad = []
        for slot, team in enumerate(self.active):
            sx, sy = self.field.starts[slot]
            self.squad += [Soldier(team, name, sx + at[0], sy + at[1], self.field.facings[slot]) for name, _, at in SQUAD]
        for m in self.squad:
            m.bot_at = self.now + self.rng.uniform(*BOT_START) * bot_level(self.level)["slow"]
        self.focus = [self.soldier_of(t, "alpha") for t in range(self.size)]
        self.t0 = self.final_time = None
        self.round += 1
        self.over, self.winner, self.winners, self.over_at = False, -1, [], 0.0
        self.bolts = []
        self.answers = [[] for _ in range(self.size)]     # each squad's answers to orders, waiting their turn to be said
        self.answered_until = [0.0] * self.size          # when each squad's answer being said ends
        self.ev({"k": "round"})

    def new_match(self, now, hello=True):
        """A new match (the players have just come together): 0 - 0, round 1, a fresh battlefield."""
        self.now = now
        self.score, self.round, self.asleep, self.level = [0] * self.size, 0, [False] * self.size, 1
        self.setup_round(self.new_seed())
        for team in self.active if hello else []:
            self.bot_says("hello", True, self.key_soldier(team))

    def next_round(self, same_map=False):
        """The next round: a fresh battlefield, or the same one again ("start over"). The score stays."""
        self.setup_round(self.seed if same_map else self.new_seed())
        for team in self.active:
            self.bot_says("restart" if same_map else "fresh", True, self.key_soldier(team))

    # -- the lobby --
    def to_lobby(self):
        """Back to the lobby: nobody is ready, no computer's squad, and two squads on the plain battlefield behind it."""
        self.lobby = True
        self.bots, self.ready = [False] * self.size, [False] * self.size
        self.active, self.side = [0, 1], list(range(self.size))
        self.new_match(self.now, hello=False)

    def lobby_order(self, team, a):
        """"ready" from any player; "mode", "start" and "lobby" from the first player (team 0) only."""
        kind = a["kind"]
        if not self.has_lobby:
            return
        if kind == "lobby":
            if team == 0 and not self.lobby:
                self.to_lobby()
            return
        if not self.lobby:
            return
        if kind == "ready":
            self.ready[team] = bool(a.get("on", True))
        elif team != 0:
            return
        elif kind == "mode":
            if a.get("mode") in MODES:
                self.mode = a["mode"]
        elif kind == "start":
            here = [t for t in range(self.size) if self.present[t]]
            if len(here) < 2:
                self.note(0, "Nobody has joined yet")
            elif not all(self.ready[t] for t in here if t != 0):
                self.note(0, "Not everyone is ready yet")
            elif self.mode == "2v2" and len(here) != MAX_SQUADS:
                self.note(0, "2 v 2 needs four players")
            else:
                self.active = here
                self.side = [t % 2 for t in range(self.size)] if self.mode == "2v2" else list(range(self.size))
                self.lobby = False
                self.new_match(self.now)

    def elapsed(self):
        if self.final_time is not None:
            return self.final_time
        return 0.0 if self.t0 is None else self.now - self.t0

    def start_clock(self):
        if self.t0 is None and not self.over:
            self.t0 = self.now

    # -- soldiers --
    def standing(self, team):
        return [m for m in self.squad if m.team == team and not m.down]

    def soldier_of(self, team, name):
        return next((m for m in self.squad if m.team == team and m.name == name), None)

    def key_soldier(self, team):
        """The soldier a squad's keys (and a nameless "undo") are for: the one spoken to last, or the next standing."""
        f = self.focus[team]
        if f is not None and not f.down:
            return f
        up = self.standing(team)
        return up[0] if up else None

    def bot_says(self, kind, always=False, m=None):
        """Soldier m says one of the lines of this kind: in a bubble both players see, and in its voice on its own
        player's PC. Each squad not more often than every VOICE_GAP seconds, unless it must."""
        if m is None:
            return
        team = m.team
        if not always and self.now - self.voice_at[team] < VOICE_GAP:
            return
        if not LINES.get(kind):
            return
        self.voice_at[team] = self.now
        i = self.pick(team, kind)
        m.bubble = (LINES[kind][i], self.now + 1.8)
        self.ev({"k": "say", "name": m.name, "kind": kind, "i": i}, team)

    def pick(self, team, kind):
        """One of the lines of this kind, at random, but not the one this squad said last time."""
        n = len(LINES[kind])
        i = self.rng.randrange(n)
        if n > 1 and i == self.last_pick.get((team, kind)):
            i = (i + 1) % n
        self.last_pick[(team, kind)] = i
        return i

    def answer(self, team, given):
        """Each soldier given an order says so, after the answers already waiting: the first named says what it does
        ("Roger, moving two meters."), the others "Copy!" and the like. given: {soldier: its orders just now}, in the order
        named. A soldier's answer still waiting from an earlier order gives way to this one."""
        waiting = [w for w in self.answers[team] if w["m"] not in given]
        at = max([self.now, self.answered_until[team]] + [w["at"] + w["takes"] for w in waiting])
        for k, (m, acts) in enumerate(given.items()):
            kind, i = self.answer_line(team, acts) if k == 0 else ("ack_copy", self.pick(team, "ack_copy"))
            takes = talk_time(LINES[kind][i])
            waiting.append({"m": m, "kind": kind, "i": i, "at": at, "takes": takes})
            at += takes
        self.answers[team] = waiting[-ANSWERS_WAITING:]
        self.say_answers()

    def answer_line(self, team, acts):
        """What a soldier says back to its orders: (kind, line) in LINES."""
        a = acts[0]
        if a["kind"] in ("shoot", "stop"):
            kind = "ack_fire" if a["kind"] == "shoot" else "ack_stop"
            return kind, self.pick(team, kind)
        n = a.get("steps")
        if len(acts) == 1 and not a.get("far") and n and n <= len(LINES["ack_move"]):
            return "ack_move", n - 1
        return "ack_go", self.pick(team, "ack_go")

    def say_answers(self):
        """The answers whose turn it is, said: in a bubble both players see, and in its voice on its own player's PC."""
        for team in range(self.size):
            q = self.answers[team]
            while q and q[0]["at"] <= self.now:
                w = q.pop(0)
                if w["m"].down or self.over:
                    continue
                text = LINES[w["kind"]][w["i"]]
                w["m"].bubble = (text, self.now + max(1.6, w["takes"] + 0.6))
                self.voice_at[team] = self.now
                self.answered_until[team] = self.now + w["takes"]
                self.ev({"k": "say", "name": w["m"].name, "kind": w["kind"], "i": w["i"]}, team)

    # -- orders --
    def obey(self, team, msg, now):
        """What one player said (or keyed, or typed), as their own Voice Ops read it: orders for their squad only. A name
        said with no order yet, a move with no name or number, or a word or two of nothing get an answer in a bubble."""
        self.now = now
        if not isinstance(msg, dict):
            return
        actions = clean_orders(msg.get("actions"))
        spoken = bool(msg.get("spoken"))
        if spoken and self.asleep[team] and not any(a["kind"] == "wake" for a in actions):
            return
        if actions:
            # said or typed (these come with how many words): the soldiers given an order answer; keys get no answer
            self.perform(actions, spoken, team, answer="words" in msg)
            return
        if self.lobby:
            return
        words = number(msg.get("words"), 0, 999)
        quiet = msg.get("quiet", True) is not False          # not a soldier's own voice, heard as it finished

        def pick(names):
            return next((x for x in (self.soldier_of(team, n) for n in clean_names(names)) if x and not x.down), None)
        called = clean_names(msg.get("called"))
        if called:
            x = pick(called)        # "Alpha..." on its own: Alpha listens; the order may come in the next breath
            if x:
                self.focus[team] = x
                x.called_at = now
                x.bubble = ("Go ahead.", now + 1.8)
        elif msg.get("incomplete"):
            x = pick(msg.get("named"))     # a move or shot with no name or number does nothing: a soldier named asks
            if x and (not spoken or (words <= 5 and quiet)):
                x.bubble = ("How many meters?", now + 2.2)
        elif spoken and words <= 3 and quiet:
            self.bot_says("huh", False, self.key_soldier(team))

    def perform(self, actions, spoken, team, answer=False):
        """Orders for one squad, in order. Each says who it is for (names in that squad), and moves and shots always do.
        Moves wait their turn in that soldier's queue; the rest happen at once. "Stop" with no name stops the whole squad;
        "undo" with no name is for the soldier spoken to last. While a player is asleep, their spoken orders other than
        "wake up" are ignored (keys and typing still work). answer: each soldier given a move, a shot or a stop says so."""
        now = self.now
        given = {}                    # soldier: its moves, shots and stops just now, for its answer
        for a in actions:
            kind = a["kind"]
            if kind in ("wake", "sleep"):
                sleep = kind == "sleep"
                if sleep != self.asleep[team]:
                    self.asleep[team] = sleep
                    if sleep:
                        for m in self.standing(team):
                            self.stop_soldier(m)
                    self.bot_says(kind, True, self.key_soldier(team))
                continue
            if kind in ("ready", "mode", "start", "lobby"):
                self.lobby_order(team, a)
                continue
            if self.asleep[team] and spoken:
                continue
            if kind == "bots":                # 1 player: the computer commands Blue, while no other player is there
                on = bool(a.get("on"))
                if team != 0:
                    pass
                elif on and any(self.present[t] for t in range(self.size) if t != team):
                    self.note(team, "The other player is here")
                elif on != self.bots[1]:
                    self.bots[1] = on
                    if on or not self.has_lobby:
                        self.lobby = False
                        self.active, self.side = [0, 1], list(range(self.size))
                        self.new_match(self.now)
                    else:
                        self.to_lobby()
                continue
            if self.lobby:
                continue
            if kind in ("restart", "new"):
                # between rounds, any player at once; in the middle of one only while practising alone (by key or
                # typing: a stray "new map" in a sentence shouldn't throw a round away)
                if self.over or (not spoken and not any(self.present[t] for t in self.active if t != team)):
                    self.next_round(kind == "restart")
                else:
                    self.note(team, "Finish the round first")
                continue
            if self.over:
                continue
            if kind in ("faster", "slower"):
                self.change_speed(1 if kind == "faster" else -1, team)
                continue
            if kind in ("move", "shoot") and a.get("dir") not in DIR_WORDS:
                continue
            # in the order named: the first answers first ("Bravo and Alpha ...": Bravo)
            named = [m for n in dict.fromkeys(a["who"]) for m in self.squad if m.team == team and m.name == n] \
                if "who" in a else None
            able = [m for m in named or [] if not m.down]
            for m in named or []:
                m.called_at = now
            if able:
                self.focus[team] = able[0]
            if named and not able:
                self.note(team, " · ".join(f"{m.label} is down" for m in named))
            if kind == "move":
                for m in able:
                    if len(m.queue) < QUEUE_MAX:
                        m.queue.append({"kind": "move", "dir": a["dir"], "steps": a.get("steps") or None,
                                        "far": bool(a.get("far")), "who": a.get("who")})
                        given.setdefault(m, []).append(a)
            elif kind == "shoot":
                for m in able:
                    self.shoot(m, a)          # at once: a shot doesn't wait behind the moves
                    given.setdefault(m, []).append(a)
            elif kind == "stop":
                for m in able if named is not None else self.standing(team):
                    self.stop_soldier(m)
                    given.setdefault(m, []).append(a)
                self.sfx("stop", team)
            elif kind == "undo":
                key = self.key_soldier(team)
                for m in able if named is not None else ([key] if key else []):
                    self.undo(m)
            elif kind == "hint":
                self.note(team, "No hints in a battle: every soldier is in sight")
            # "focus" (a soldier picked by key): done above
        if answer and given:
            self.answer(team, given)

    def stop_soldier(self, m):
        m.queue = []
        if m.current:
            m.current["stop"] = True          # the step under way finishes, then it stops

    def undo(self, m):
        m.queue = []
        if m.current and not m.current.get("rewind"):
            m.current["stop"] = True          # a rewind under way finishes first
        m.pending_undo = True

    def change_speed(self, by, team):
        """Both squads' speed: either player can change it."""
        s = max(0, min(len(SPEEDS) - 1, self.speed + by))
        if s != self.speed:
            self.speed = s
            self.bot_says("faster" if by > 0 else "slower", False, self.key_soldier(team))

    @staticmethod
    def resolve_dir(d, facing):
        if d in ("forward", "same"):
            return facing
        if d == "back":
            return OPP[facing]
        return d

    # -- moving --
    def begin(self, m, a):
        self.start_clock()
        return {"action": a, "dir": self.resolve_dir(a["dir"], m.facing), "steps": a.get("steps"),
                "far": a.get("far"), "taken": 0, "trail": [(m.x, m.y)]}

    def decide(self, m, cur):
        """Which way soldier m steps next for the order under way, or None if that order is done."""
        x, y = m.x, m.y
        if cur.get("rewind"):
            if cur["i"] >= len(cur["cells"]):
                return None
            nx, ny = cur["cells"][cur["i"]]
            cur["i"] += 1
            return next((d for d in DIR_NAMES if x + DX[d] == nx and y + DY[d] == ny), None)
        if cur["taken"] == 0 or cur["steps"]:          # the first step; or exactly n squares, straight
            if cur["steps"] and cur["taken"] >= cur["steps"]:
                return None
            if not self.field.is_open(x, y, cur["dir"]):
                self.bonk(m, cur["dir"])
                return None
            return cur["dir"]
        return cur["dir"] if self.field.is_open(x, y, cur["dir"]) else None    # a run: on till something's in the way

    def think(self, m):
        if self.over or m.moving or m.down:
            return
        if m.pending_undo and not (m.current and m.current.get("rewind")):
            m.pending_undo = False
            if m.current:
                self.finish(m, m.current)
                m.current = None
            trail = m.history.pop() if m.history else None
            if trail:
                # back to where that move started, the shortest way (the way it came, unless a rewind was cut short)
                m.current = {"rewind": True, "cells": self.field.path_to(m.x, m.y, *trail[0]), "i": 0}
                self.sfx("rewind", m.team)
                self.bot_says("undo", False, m)
            else:
                self.sfx("huh", m.team)
        for _ in range(24):
            if not m.current:
                if not m.queue:
                    break
                m.current = self.begin(m, m.queue.pop(0))
            d = None if m.current.get("stop") else self.decide(m, m.current)
            if not d:
                self.finish(m, m.current)
                m.current = None
                continue
            m.facing = d
            m.frm, m.to = (m.x, m.y), (m.x + DX[d], m.y + DY[d])
            m.t = 0.0
            m.moving = True
            self.sfx("step", m.team)
            return

    @staticmethod
    def finish(m, cur):
        if not cur.get("rewind") and len(cur["trail"]) > 1:
            m.history.append(cur["trail"])

    @staticmethod
    def arrive(m):
        cur = m.current
        m.x, m.y = m.to
        m.moving = False
        if cur and not cur.get("rewind"):
            cur["taken"] += 1
            cur["trail"].append((m.x, m.y))

    def bonk(self, m, d):
        m.shake, m.shake_dir = 0.35, d
        self.sfx("bonk", m.team)
        self.bot_says("bonk", False, m)

    def move_squads(self, dt):
        """Every soldier along its orders. Time left over from one square carries into the next: smooth runs."""
        now = self.now
        for m in self.squad:
            if m.shake > 0:
                m.shake = max(0.0, m.shake - dt)
            if m.bubble and now > m.bubble[1]:
                m.bubble = None
            budget = dt
            for _ in range(40):
                if budget <= 0 or m.down:
                    break
                if not m.moving:
                    self.think(m)
                    if not m.moving:
                        break
                speed = REWIND_SPEED if m.current and m.current.get("rewind") else self.pace(m)
                need = (1 - m.t) / speed
                if budget >= need:
                    budget -= need
                    m.t = 1.0
                    self.arrive(m)
                else:
                    m.t += budget * speed
                    budget = 0
            if m.moving:
                m.rx = m.frm[0] + (m.to[0] - m.frm[0]) * m.t
                m.ry = m.frm[1] + (m.to[1] - m.frm[1]) * m.t
            elif not m.down:
                m.rx, m.ry = float(m.x), float(m.y)

    # -- shooting and rounds --
    def shoot(self, m, a):
        """"Alpha, shoot left": the shots wait their turn only behind that soldier's other shots, a moment apart."""
        d = (m.last_shot_dir or m.facing) if a["dir"] == "same" else self.resolve_dir(a["dir"], m.facing)
        for _ in range(a.get("shots") or 1):
            if len(m.shot_queue) >= 12:
                break
            m.shot_queue.append(d)

    def fire(self, m, d):
        """A shot from soldier m's square straight on that way, until it hits cover or the edge of the field."""
        sx, sy = half_up(m.rx), half_up(m.ry)
        k = 0                                   # open squares that way before cover
        while k < 64 and self.field.is_open(sx + DX[d] * k, sy + DY[d] * k, d):
            k += 1
        self.bolts.append({"sx": sx, "sy": sy, "dir": d, "d": 0.0, "end": k + 0.42, "done": False, "by": m})
        m.last_shot_dir = d
        if not m.moving:
            m.facing = d                        # standing still, it turns to fire
        m.flash = (d, self.now + 0.11)
        self.start_clock()
        self.sfx("pew")

    def burst(self, x, y, color, n):
        self.ev({"k": "burst", "x": r2(x), "y": r2(y), "c": color, "n": n})

    def update_shots(self, dt):
        now = self.now
        if not self.over:
            for m in self.squad:
                if m.down or not m.shot_queue or now < m.next_shot_at:
                    continue
                self.fire(m, m.shot_queue.pop(0))
                m.next_shot_at = now + SHOT_GAP
        for s in self.bolts:
            dx, dy, before = DX[s["dir"]], DY[s["dir"]], s["d"]
            s["d"] = min(s["end"], s["d"] + SHOT_SPEED * dt)
            # a soldier of another side it passed over since the last step is hit; shots pass through their own side
            hit = None
            if not self.over:
                for o in self.squad:
                    if o.down or self.side[o.team] == self.side[s["by"].team]:
                        continue
                    along = (o.rx - s["sx"]) * dx + (o.ry - s["sy"]) * dy
                    across = abs((o.rx - s["sx"]) * dy - (o.ry - s["sy"]) * dx)
                    if across < 0.45 and before - 0.45 < along < s["d"] + 0.45:
                        hit = o
                        break
            if hit:
                self.kill(hit, s["by"])
                s["done"] = True
            elif s["d"] >= s["end"]:
                s["done"] = True
                self.burst(s["sx"] + 0.5 + dx * s["end"], s["sy"] + 0.5 + dy * s["end"], "#ffe7a3", 5)   # cover hit
        self.bolts = [s for s in self.bolts if not s["done"]]

    def kill(self, m, by):
        """Soldier m is hit (by soldier by): one hit and it's out for the rest of the round."""
        m.down, m.moving, m.current, m.queue, m.shot_queue = True, False, None, [], []
        m.x, m.y = half_up(m.rx), half_up(m.ry)
        self.burst(m.rx + 0.5, m.ry + 0.5, "#ff4d5e", 26)
        self.sfx("zap")
        self.bot_says("caught", True, m)        # "They got me!", to its own player
        self.bot_says("zap", False, by)         # "Gotcha!", to the shooter's
        left = len(self.standing(m.team))
        if left:
            self.ev({"k": "down", "name": m.name, "left": left}, m.team)
        if len(self.sides_standing()) <= 1:
            self.end_round()

    def sides_standing(self):
        """The sides with a soldier still in the fight."""
        return {self.side[t] for t in self.active if self.standing(t)}

    def end_round(self):
        """One side is left (or none): it wins the round. The next starts on a fresh battlefield in a moment."""
        left = self.sides_standing()
        self.final_time = self.elapsed()
        self.over = True
        self.winners = [t for t in self.active if self.side[t] in left] if len(left) == 1 else []
        self.winner = self.winners[0] if self.winners else -1       # (-1: a draw)
        self.over_at = self.now
        for t in self.winners:
            self.score[t] += 1
        if self.winners and any(self.bots[t] for t in self.active if t not in self.winners):
            self.level = min(LEVEL_MAX, self.level + 1)      # the player beat the computer: the next round is a level up
        for m in self.squad:
            m.queue, m.shot_queue = [], []
            if m.current:
                m.current["stop"] = True
        if self.winners:
            for t in self.active:
                self.sfx("win" if t in self.winners else "caught", t)
            up = [m for t in self.winners for m in self.standing(t)]
            self.bot_says("win", True, up[0] if up else None)

    # -- the computer's squad --
    def pace(self, m):
        """How fast soldier m walks, in squares a second: the match's speed, slower for the computer's at a low level."""
        return SPEEDS[self.speed] / max(1.0, bot_level(self.level)["slow"]) if self.bots[m.team] else SPEEDS[self.speed]

    def line_of_fire(self, m, foes, reach=99):
        """The way soldier m fires to hit one of these: the nearest in its row or column with no cover between (and not
        more than reach squares off), or on its own square. None if there is none."""
        x, y = half_up(m.rx), half_up(m.ry)
        best = None
        for o in foes:
            ox, oy = half_up(o.rx), half_up(o.ry)
            if ox == x and oy == y:
                return m.facing
            if ox != x and oy != y:
                continue
            d = ("down" if oy > y else "up") if ox == x else ("right" if ox > x else "left")
            n = abs(ox - x) + abs(oy - y)
            if n <= reach and (best is None or n < best[0]) and all(self.field.is_open(x + DX[d] * k, y + DY[d] * k, d) for k in range(n)):
                best = (n, d)
        return best[1] if best else None

    def bot_think(self, m, foes):
        """What the computer has soldier m do now. One of the other squad in its line of fire: it halts, aims and fires.
        Else, standing with nothing to do: a few squares along the shortest way to one of them, then a wait."""
        now, rng, lv = self.now, self.rng, bot_level(self.level)
        slow = lv["slow"]
        m.bot_at = now + BOT_LOOK * slow
        d = self.line_of_fire(m, foes, lv["sees"])
        if d:
            if m.current or m.queue:
                self.stop_soldier(m)
            if not m.bot_aim or m.bot_aim[0] != d:
                m.bot_aim = (d, now + rng.uniform(*BOT_AIM) * slow)
            elif now >= m.bot_aim[1] and not m.moving and not m.shot_queue:
                self.shoot(m, {"dir": d, "shots": 1})
                m.bot_aim = (d, now + rng.uniform(*BOT_AIM) * slow)   # as long again before its next
            return
        m.bot_aim = None
        if m.moving or m.current or m.queue or now < m.bot_go:
            return
        # the ways to each of them, shortest first: Alpha and Charlie go for the nearest, Bravo and Delta for the next.
        # Alpha and Delta go straight at theirs; Bravo and Charlie come round a side, to a square a few along its column
        f, i = self.field, NAMES.index(m.name)
        if rng.random() < lv["stray"]:              # a low level: now and then it wanders a square or two instead
            open_ = [d for d in DIR_NAMES if f.is_open(m.x, m.y, d)]
            if open_:
                m.queue.append({"kind": "move", "dir": rng.choice(open_), "steps": rng.randint(1, 2), "far": False,
                                "who": [m.name]})
                m.bot_go = now + 2 / self.pace(m) + rng.uniform(*BOT_PAUSE) * slow
                return
        ways = sorted(((p, o) for p, o in ((f.path_to(m.x, m.y, half_up(o.rx), half_up(o.ry)), o) for o in foes) if p),
                      key=lambda w: len(w[0]))
        if not ways:
            return
        path, o = ways[i % 2 % len(ways)]
        if lv["flank"] and i in (1, 2):
            ox, oy = half_up(o.rx), half_up(o.ry)
            for k in (5, 4, 6, 3):
                y = oy + (k if i == 1 else -k)
                if f.inside(ox, y) and not f.solid[y * f.w + ox]:
                    path = f.path_to(m.x, m.y, ox, y) or path          # (there already, and no shot: straight at it)
                    break
        cells = [(m.x, m.y)] + path

        def way(i):
            return next(d for d in DIR_NAMES if cells[i][0] + DX[d] == cells[i + 1][0] and cells[i][1] + DY[d] == cells[i + 1][1])
        d, n = way(0), 1
        while n < min(len(path), lv["bound"]) and way(n) == d:
            n += 1
        m.queue.append({"kind": "move", "dir": d, "steps": n, "far": False, "who": [m.name]})
        m.bot_go = now + n / self.pace(m) + rng.uniform(*BOT_PAUSE) * slow

    def run_bots(self):
        if self.over:
            return
        for team in self.active:
            if not self.bots[team]:
                continue
            foes = [m for t in self.active if self.side[t] != self.side[team] for m in self.standing(t)]
            for m in self.standing(team):
                if self.now >= m.bot_at and foes:
                    self.bot_think(m, foes)

    # -- time --
    def step(self, now):
        """The battle, on to this moment."""
        dt = 0.0 if self.last_step is None else max(0.0, min(0.1, now - self.last_step))
        self.last_step = self.now = now
        if self.lobby:                          # the players are still gathering: nothing moves
            return
        self.run_bots()
        self.move_squads(dt)
        self.update_shots(dt)
        self.say_answers()
        if self.over and now - self.over_at >= NEXT_ROUND_AFTER:
            self.next_round(False)

    # -- what the players get --
    def field_msg(self):
        """The battlefield, and whose each landing zone is (teams, in the zones' order)."""
        return {**self.field.msg(), "teams": self.active}

    def state_for(self, team):
        """The battle as it stands, for one player: both squads, their own squad's orders, the shots in flight, and the
        sounds, sparks, lines and notes for them since the last one."""
        now = self.now
        sq = []
        for m in self.squad:
            sq.append([m.team, m.name, r2(m.rx), r2(m.ry), m.facing, int(m.moving), int(m.down),
                       [m.bubble[0], round((m.bubble[1] - now) * 1000)] if m.bubble else 0,
                       m.flash[0] if m.flash and now < m.flash[1] else 0,
                       [r2(m.shake), m.shake_dir] if m.shake > 0 else 0,
                       min(99999, round((now - m.called_at) * 1000)),
                       m.orders() if m.team == team else 0])
        out = {"type": "state", "seed": self.seed, "round": self.round, "score": self.score, "over": self.over,
               "winner": self.winner,
               "next": max(0, math.ceil(NEXT_ROUND_AFTER - (now - self.over_at))) if self.over else 0,
               "t": r2(self.elapsed()), "speed": self.speed, "asleep": self.asleep, "present": self.present,
               "bots": self.bots, "level": self.level, "lobby": self.lobby, "ready": self.ready, "mode": self.mode,
               "active": self.active, "side": self.side, "winners": self.winners,
               "focus": [m.name if m else None for m in self.focus], "sq": sq,
               "bolts": [[b["sx"], b["sy"], b["dir"], r2(b["d"]), r2(b["end"]), b["by"].team] for b in self.bolts],
               "ev": self.outbox[team]}
        self.outbox[team] = []
        return out
