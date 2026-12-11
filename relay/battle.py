"""Voice Ops: the battle's rules, run by the match server (relay.py), online or in a player's own Voice Ops.

Two squads of four (team 0 Orange, landing on the left; team 1 Blue, on the right) on a battlefield with cover. Each
player's own Voice Ops hears them and turns what they said into orders (commands.py); the orders come here, and only
ever move that player's own squad. Here the soldiers move along their orders (finding the way round what's in it),
fight by themselves, the shots fly, three hits take a soldier out, and a squad all down ends the round. Each player gets the battle as it stands many times a second (state_for),
with their own squad's orders and notes, and the battlefield (field_msg) when a round starts on a new one.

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
HITPOINTS = 3                          # hits a soldier takes before it's out for the round
MAP_W, MAP_H = 80, 52                  # squares: the battlefield. A square is a meter: orders are in meters
MAX_STEPS = 90                         # meters: the longest move (as in commands.py), the battlefield's width and more
VOICE_GAP = 1.2                        # a squad says a line not more often than this (unless it must)
ANSWERS_WAITING = 6                    # a squad's answers to orders, said one after another: at most this many wait
# A squad: each soldier's name, its name on screen, and where it starts from its landing zone's middle square
SQUAD = [("alpha", "Alpha", (0, -1)), ("bravo", "Bravo", (1, -1)), ("charlie", "Charlie", (0, 0)), ("delta", "Delta", (1, 0))]
NAMES = [s[0] for s in SQUAD]
LABELS = {s[0]: s[1] for s in SQUAD}
TEAMS = ["Orange", "Blue"]
ORDER_KINDS = {"move", "shoot", "cover", "face", "patrol", "stop", "undo", "restart", "new", "hint", "faster", "slower",
               "sleep", "wake", "focus", "ready", "bots", "shell"}
COMPASS = {"north": "up", "east": "right", "south": "down", "west": "left"}     # fixed on the battlefield
DIR_WORDS = set(DIR_NAMES) | {"forward", "back", "same"} | set(COMPASS)
COVER_REACH = 12                       # "take cover": cover at most this many meters' walk away
SHIELD_WORTH = 4                       # a square with its cover toward the other squad: worth this many meters' walk
# What a soldier sees: its cone, the way it faces, and the squares round it; never through cover. Each player is sent
# only the soldiers of the other squad that one of theirs sees.
VIEW_RANGE = 14                        # meters
VIEW_HALF = math.radians(50)           # either side of the way it faces: a cone of 100 degrees
VIEW_NEAR = 1.6                        # meters all round: the squares next to it
# Each round opens with time to give orders: the squads stand, orders wait (moves in each soldier's queue, shots ready
# to fire) and all start when it's over, or when every player there is ready.
PLAN_SECS = 3
# Every soldier fights by itself, as a soldier would, whatever its orders: it fires at the nearest soldier of the
# other squad it sees, once it has taken aim, straight at it (leading one on the move), and keeps its eyes on that one
# while nothing is between them, wherever it's going. Its own shots fly at any angle, and spread: a few degrees
# standing, twice that on the move. (A shot you order, "shoot left", flies straight along the row or column.) A
# player's soldier with no orders, standing in the open, takes cover by itself after a moment, at once when it's hit,
# unless told to hold ("stop", or "watch" a way); hit, it turns toward the shot. Practising against bots: the other
# squad roams at random, stands to fight one it sees, and goes after one it has lost sight of.
AIM_TIME = 0.6                         # seconds from seeing a target to the first shot
FIRE_GAP = 0.8                         # seconds between the shots a soldier fires by itself (a little more, at random)
SPREAD = math.radians(2.5)             # its own shots: how far off they go (one standard deviation), standing
SPREAD_MOVING = math.radians(5)        # and on the move
AUTO_COVER_AFTER = 2.0                 # seconds standing in the open, with no orders, before it takes cover
BOT_MEMORY = 3.0                       # seconds a bot goes on after a target it has lost sight of
# "Search and destroy" (a patrol): the soldier goes through the battlefield by itself, slowly, a few meters at a time,
# stopping to look round, toward the zones its squad hasn't been in lately (nearest first, leaning toward the other
# squad's side; not where another pair on patrol is heading), and fights what it finds: it stands to fight, goes after
# one it loses sight of, then patrols on. Soldiers on patrol go in pairs, as soldiers do: Bravo with Alpha, Delta with
# Charlie (each alone if the other isn't on patrol). Its next order (a move, cover, watch, stop or undo) ends it.
PATROL_PACE = 0.5                      # of the squad's speed
PATROL_LEG = (4, 8)                    # meters at a time
PATROL_LOOK = (1.2, 2.4)               # seconds it stops to look round between them
PATROL_ZONE = 10                       # meters: the battlefield in zones this size, for where its squad has been
PATROL_LEAD = {"bravo": "alpha", "delta": "charlie"}   # on patrol, each of these goes where the other goes
NEXT_TO = [(1, 1), (-1, 1), (1, -1), (-1, -1), (2, 0), (0, 2), (-2, 0), (0, -2), (1, 0), (0, 1), (-1, 0), (0, -1)]
# Each squad's artillery piece, its fifth unit: it answers to "Artillery", never to "Squad". It starts at the back of
# its landing zone and moves one square for each move it's ordered, slowly. "Artillery, shoot 20 east and 10 north" is
# a fire mission on the square that far from where it stands, anywhere on the battlefield: it loads for ART_DELAY
# seconds, fires a shell, and fires again every ART_DELAY seconds, ART_ROUNDS shells in all. A way with no number
# ("Artillery, shoot east") is a square that way picked at random. Once the round is under way a fire mission can't
# be changed: the artillery takes no order (no move, no stop, no other target) until its last shell is away, and says
# so; during the time to give orders, when nothing has loaded yet, its orders can still be changed. A shell flies
# over cover and hits its square and the four next to it (above, below, left and right): a soldier of
# the other squad on it is out, one next to it takes a hit. It carries no rifle, takes three hits like a soldier, and
# its squad isn't beaten while it stands. With nothing to do for ART_IDLE seconds it asks for orders.
# It isn't on the battlefield when the round starts: it comes ART_ARRIVE seconds after Go (till then it is nowhere:
# not seen, not hit, and it takes no order), and its first fire mission is its own, on a square near the middle of
# the battlefield. When that mission's last shell is away it waits for orders. (Still to come, it counts as
# standing: its squad isn't beaten before it has come.)
ARTILLERY = "artillery"
ART_AT = [(-1, 0), (2, 0)]             # where each squad's starts, from its landing zone's middle square (as SQUAD)
ART_DELAY = 6.0                        # seconds from the order to the first shell, and between shells
ART_ROUNDS = 5                         # shells in a fire mission
ART_PACE = 0.2                         # of the squad's speed
ART_IDLE = 30.0                        # seconds with no orders before it asks for some (and again every so long)
ART_ARRIVE = 15.0                      # seconds into the round, from Go, before each squad's comes onto the battlefield
ART_OPENING = 4                        # its first fire mission, its own: a square this far each way from the middle at most
ART_DIRECT_OUT = True                  # a soldier on the very square a shell lands on is out (False: one hit, as beside it)
SHELL_TIME = (1.2, 0.03)               # seconds a shell flies: this, and this much more for each meter
UNIT_NAMES = NAMES + [ARTILLERY]
LABELS[ARTILLERY] = "Artillery"

# What the soldiers say (their speech bubbles here; each player's own Voice Ops plays line i of a kind in the squad's
# voice, botvoice.py). Short on purpose, shortest of all in a fight: clipped radio talk, like soldiers on comms. Never
# a command word in them (a way, a number, "go", "down" as in "man down", "cover" as in "to cover" ...). Also kept out: words that are commands only in a phrase ("never", "hang on", "my bad", "from the beginning");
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
    "ack_cover": ["Roger, taking cover.", "Copy, taking cover."],    # never "to cover": that is the order
    "ack_patrol": ["Roger, moving out.", "Copy, beginning sweep."],  # never "search and destroy": that is the order
    "ack_copy": ["Copy!", "Roger that!", "On it!", "Wilco!"],
    # the artillery, with nothing to do for a while (ART_IDLE). ("Artillery" is its name, but with no order after it
    # these move nothing: commands.py)
    "art_idle": ["Artillery waiting for orders, sir.", "Artillery waiting for coordinates."],
    # ... and given an order in the middle of a fire mission, which it can't take
    "art_busy": ["Negative, fire mission in progress.", "Artillery committed, sir. Stand by."],
    # ... coming onto the battlefield, ART_ARRIVE seconds into the round: its first fire mission is its own
    "art_here": ["Artillery on station. First shells on the centre.", "Artillery in position. Opening fire on the centre."],
    # ... and given an order before it has come
    "art_away": ["Artillery still inbound, sir.", "Artillery not on station yet."],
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

    def __init__(self, w, h, seed):
        rand = random.Random(seed).random
        self.w, self.h, self.seed = w, h, seed
        self.solid = bytearray(w * h)
        self.cover, self.marks = [], []
        my = h // 2
        self.starts = [(1, my), (w - 3, my)]             # each squad's 2 by 2 block starts here (see SQUAD)
        self.lzs = [(0, my - 1, 2, my + 1), (w - 3, my - 1, w - 1, my + 1)]
        keep = bytearray(w * h)                           # the zones and a square round them: no cover
        for x0, y0, x1, y1 in self.lzs:
            for y in range(y0 - 1, y1 + 2):
                for x in range(x0 - 1, x1 + 2):
                    if self.inside(x, y):
                        keep[y * w + x] = 1
        most = {"building": max(2, half_up(w * h / 170)), "wreck": max(1, half_up(w * h / 450))}
        made, want, covered, tries = {}, half_up(w * h * COVER_SHARE), 0, 0
        while covered < want and tries < 4000:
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
            # open ground all round it (the gap) and off the edges, a piece can't cut anything off: what went through
            # its squares goes round it (a nest's hollow opens onto that ground)
            inner = x0 >= 1 and y0 >= 1 and x0 + p["w"] < w and y0 + p["h"] < h
            if not inner and not self._all_reachable():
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
        w, n = self.w, len(self.solid)
        seen = bytearray(self.solid)                      # cover counts as seen: never gone into
        start = self.starts[0][1] * w + self.starts[0][0]
        seen[start] = 1
        q = [start]
        for i in q:
            x = i % w
            if x > 0 and not seen[i - 1]:
                seen[i - 1] = 1
                q.append(i - 1)
            if x < w - 1 and not seen[i + 1]:
                seen[i + 1] = 1
                q.append(i + 1)
            if i >= w and not seen[i - w]:
                seen[i - w] = 1
                q.append(i - w)
            if i + w < n and not seen[i + w]:
                seen[i + w] = 1
                q.append(i + w)
        return len(q) == n - sum(self.solid)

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

    def walk_toward(self, x, y, tx, ty, most):
        """The way from (x, y) to (tx, ty), round whatever is in between, as the squares after the first: the shortest
        way there; or, when (tx, ty) is cover, off the field or more than most squares' walk away, the shortest way to
        the open square nearest it that is in reach. [] if no square in reach is nearer than (x, y)."""
        w, h = self.w, self.h
        prev, dist = [-1] * (w * h), [0] * (w * h)
        start = y * w + x
        prev[start] = start
        best, best_key = start, ((x - tx) ** 2 + (y - ty) ** 2, 0)
        q = [start]
        for i in q:
            cx, cy = i % w, i // w
            key = ((cx - tx) ** 2 + (cy - ty) ** 2, dist[i])
            if key < best_key:
                best, best_key = i, key
                if key[0] == 0:
                    break
            if dist[i] >= most:
                continue
            for d in DIR_NAMES:
                if not self.is_open(cx, cy, d):
                    continue
                j = (cy + DY[d]) * w + cx + DX[d]
                if prev[j] == -1:
                    prev[j], dist[j] = i, dist[i] + 1
                    q.append(j)
        out, i = [], best
        while i != start:
            out.append((i % w, i // w))
            i = prev[i]
        return out[::-1]

    def ray(self, x0, y0, ux, uy, most):
        """How far from the point (x0, y0) along the way (ux, uy) (of length 1) the first square of cover or the
        battlefield's edge is, at most most meters (the square it starts in doesn't count)."""
        cx, cy = math.floor(x0), math.floor(y0)
        sx, sy = (1 if ux > 0 else -1), (1 if uy > 0 else -1)
        tdx = abs(1 / ux) if ux else math.inf
        tdy = abs(1 / uy) if uy else math.inf
        tx = ((cx + 1 - x0) if ux > 0 else (x0 - cx)) * tdx if ux else math.inf
        ty = ((cy + 1 - y0) if uy > 0 else (y0 - cy)) * tdy if uy else math.inf
        while True:
            if tx < ty:
                t, cx, tx = tx, cx + sx, tx + tdx
            else:
                t, cy, ty = ty, cy + sy, ty + tdy
            if t >= most:
                return most
            if not self.inside(cx, cy) or self.solid[cy * self.w + cx]:
                return t

    def clear_line(self, x0, y0, x1, y1):
        """No cover between the points (x0, y0) and (x1, y1), in meters (a square's middle is x + 0.5): the line crosses
        no square of cover, other than the two it starts and ends in (a soldier at a wall sees the wall)."""
        cx, cy, ex, ey = math.floor(x0), math.floor(y0), math.floor(x1), math.floor(y1)
        dx, dy = x1 - x0, y1 - y0
        sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
        tdx = abs(1 / dx) if dx else math.inf
        tdy = abs(1 / dy) if dy else math.inf
        tx = ((cx + 1 - x0) if dx > 0 else (x0 - cx)) * tdx if dx else math.inf
        ty = ((cy + 1 - y0) if dy > 0 else (y0 - cy)) * tdy if dy else math.inf
        for _ in range(abs(ex - cx) + abs(ey - cy)):
            if tx < ty:
                cx, tx = cx + sx, tx + tdx
            else:
                cy, ty = cy + sy, ty + tdy
            if (cx, cy) == (ex, ey):
                return True
            if self.inside(cx, cy) and self.solid[cy * self.w + cx]:
                return False
        return True

    def msg(self):
        """The battlefield, for the pages to draw."""
        return {"type": "field", "seed": self.seed, "w": self.w, "h": self.h,
                "view": {"range": VIEW_RANGE, "half": round(VIEW_HALF, 4), "near": VIEW_NEAR},
                "cover": [{**p, "cells": [list(c) for c in p["cells"]]} for p in self.cover],
                "marks": self.marks, "starts": [list(s) for s in self.starts],
                "lzs": [{"x0": a, "y0": b, "x1": c, "y1": d} for a, b, c, d in self.lzs]}


# ---- orders as they come ------------------------------------------------------------------------------------------
def clean_names(names):
    return [n for n in names if n in UNIT_NAMES][:5] if isinstance(names, list) else []


def clean_orders(actions):
    """A player's orders as their page sent them: only known kinds, ways and names, numbers kept in bounds."""
    out = []
    for a in actions[:20] if isinstance(actions, list) else []:
        if not isinstance(a, dict) or a.get("kind") not in ORDER_KINDS:
            continue
        o = {"kind": a["kind"]}
        if a.get("dir") in DIR_WORDS:
            o["dir"] = a["dir"]
        for k, lo, hi in (("steps", 0, MAX_STEPS), ("shots", 1, 10)):
            v = a.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
                o[k] = max(lo, min(hi, int(v)))
        if "far" in a:
            o["far"] = bool(a["far"])
        if "on" in a:                         # "bots": on or off
            o["on"] = bool(a["on"])
        if a["kind"] == "shell":              # the artillery's target: so far each way ("20 east and 10 north")
            legs = a.get("legs") if isinstance(a.get("legs"), list) else []
            o["legs"] = [{"dir": g["dir"], "steps": number(g.get("steps"), 0, MAX_STEPS)} for g in legs[:4]
                         if isinstance(g, dict) and g.get("dir") in DIR_WORDS]
        who = clean_names(a.get("who"))
        if who:
            o["who"] = who
        out.append(o)
    return out


def number(v, lo, hi, default=0):
    return max(lo, min(hi, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else default


# ---- the soldiers -------------------------------------------------------------------------------------------------
class Soldier:
    def __init__(self, team, name, x, y):
        self.team, self.name, self.label = team, name, LABELS[name]
        self.x, self.y, self.rx, self.ry = x, y, float(x), float(y)
        self.facing = "left" if team else "right"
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
        self.hp = HITPOINTS          # hits it can still take
        self.down = False            # out of hitpoints: out for the rest of the round
        # its own fight (Match.auto_fire): the soldier of the other squad it's after, when it first saw it, where and
        # when it last saw it, when it may fire again by itself
        self.target, self.spotted_at, self.last_seen, self.next_own_shot = None, 0.0, None, 0.0
        # a bot's: where it's roaming to, and when it may set off again
        self.bot_goal, self.bot_wait = None, 0.0
        # a player's soldier, between orders (Match.soldier_sense): told to hold where it is; standing with no orders
        # since; the square it last looked for cover from
        self.hold, self.idle_since, self.cover_tried = False, None, None
        # on patrol ("search and destroy"): the square it's making for, and when it may set off again (None: it stops
        # to look round first)
        self.patrol, self.patrol_goal, self.patrol_wait = False, None, 0.0
        self.patrol_follow = None    # following its partner (PATROL_LEAD): the goal of the partner's it made for
        # the squad's artillery piece (Match.artillery): its fire mission {"tx", "ty": the square, "wait": seconds to
        # its next shell, "left": shells still to fire}, and since when it has had nothing to do
        self.art = name == ARTILLERY
        self.mission, self.art_idle = None, None
        self.away = False            # the artillery, not on the battlefield yet (Match.art_arrives)

    def orders(self):
        """Its orders, for its player's Squad card: the one under way first ("c"), then those queued, and last "patrol"
        while it's on one (not the legs it walks by itself); "rw" while it rewinds."""
        rw = bool(self.current and self.current.get("rewind"))
        cur = [self.current["action"]] if self.current and not rw and self.current["action"]["kind"] != "goto" else []
        acts = cur + [a for a in self.queue if a["kind"] != "goto"]
        c = len(cur)
        if self.patrol:
            c = c or (0 if acts else 1)
            acts.append({"kind": "patrol"})
        if self.mission:
            c = c or (0 if acts else 1)
            acts.append({"kind": "shell", "tx": self.mission["tx"], "ty": self.mission["ty"],
                         "left": self.mission["left"]})
        return {"rw": 1 if rw else 0, "c": c, "a": acts}


# ---- a match ------------------------------------------------------------------------------------------------------
class Match:
    """Two squads on a battlefield, round after round. present[team]: that squad's player is connected (with nobody
    there, a squad just stands, unless bots[team]: then bots drive it; an order to start the next round mid-round
    counts only then)."""

    def __init__(self, seed=None, size=None, artillery=True, art_arrive=None):
        self.rng = random.Random(seed)
        self.size = size or (MAP_W, MAP_H)   # the battlefield's, in squares (the tests' rules use a smaller one)
        self.with_artillery = artillery      # each squad has its artillery piece (off in the tests of the soldiers' rules)
        # seconds into each round before it comes (0: there from the start, with no mission of its own: the tests of
        # its other rules)
        self.art_arrive = ART_ARRIVE if art_arrive is None else art_arrive
        self.present = [False, False]
        self.outbox = [[], []]       # each player's sounds, sparks, lines and notes, till their next state
        self.now = 0.0
        self.last_step = None
        self.score, self.round, self.speed = [0, 0], 0, 2
        self.asleep = [False, False]         # each player's "stop listening": their spoken orders wait for "wake up"
        self.voice_at = [-100.0, -100.0]
        self.last_pick = {}
        self.seed = None
        self.bots = [False, False]           # a squad driven by bots: the player of the other is practising against them
        self.auto = True                     # players' soldiers fire and take cover by themselves (off in some tests)
        self.plan_left, self.ready = 0.0, [False, False]
        self.setup_round(self.new_seed())

    # -- the players --
    def set_present(self, team, there, now):
        self.now = now
        self.present[team] = there
        if there:
            self.bots[team] = False          # a player came: no bots for their squad
        self.outbox[team] = []
        self.answers[team] = []
        if not there:
            self.asleep[team] = False
            for m in self.standing(team):
                self.stop_soldier(m)

    def ev(self, e, team=None):
        """Something for one player (team), or both: sent with their next state."""
        for t in (0, 1):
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
        self.field = Field(*self.size, seed)
        self.squad = []
        for team in (0, 1):
            sx, sy = self.field.starts[team]
            self.squad += [Soldier(team, name, sx + at[0], sy + at[1]) for name, _, at in SQUAD]
            if self.with_artillery:
                self.squad.append(Soldier(team, ARTILLERY, sx + ART_AT[team][0], sy + ART_AT[team][1]))
                self.squad[-1].away = self.art_arrive > 0
        self.focus = [self.soldier_of(0, "alpha"), self.soldier_of(1, "alpha")]
        self.t0 = self.final_time = None
        self.round += 1
        self.over, self.winner, self.over_at = False, -1, 0.0
        self.bolts = []
        self.shells = []                     # the artillery's, in flight
        self.live = 0.0                      # seconds of this round since Go (the artillery comes at art_arrive)
        self.answers = [[], []]              # each squad's answers to orders, waiting their turn to be said
        self.answered_until = [0.0, 0.0]     # when each squad's answer being said ends
        self.plan_left, self.ready = float(PLAN_SECS), [False, False]
        f = self.field
        zones = -(-f.w // PATROL_ZONE) * -(-f.h // PATROL_ZONE)
        self.searched = [[-1e9] * zones, [-1e9] * zones]     # when each squad last had a soldier in each zone
        self.ev({"k": "round"})

    def new_match(self, now):
        """A new match (the other player has just joined): 0 - 0, round 1, a fresh battlefield."""
        self.now = now
        self.score, self.round, self.asleep = [0, 0], 0, [False, False]
        self.setup_round(self.new_seed())
        for team in (0, 1):
            self.bot_says("hello", True, self.key_soldier(team))

    def next_round(self, same_map=False):
        """The next round: a fresh battlefield, or the same one again ("start over"). The score stays."""
        self.setup_round(self.seed if same_map else self.new_seed())
        for team in (0, 1):
            self.bot_says("restart" if same_map else "fresh", True, self.key_soldier(team))

    def planning(self):
        """The time to give orders at the start of the round: nobody moves or fires yet."""
        return self.plan_left > 0 and not self.over

    def set_ready(self, team):
        """A player is done giving orders: once every player there is, the round starts."""
        if not self.planning():
            return
        self.ready[team] = True
        if all(self.ready[t] or not self.present[t] for t in (0, 1)):
            self.end_plan()

    def end_plan(self):
        self.plan_left = 0.0
        self.ev({"k": "go"})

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
        if f is not None and not f.down and not f.away:
            return f
        up = [m for m in self.standing(team) if not m.away]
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
        if a["kind"] in ("shoot", "stop", "shell"):
            kind = "ack_stop" if a["kind"] == "stop" else "ack_fire"
            return kind, self.pick(team, kind)
        if any(x["kind"] == "cover" for x in acts):         # "east ten and take cover" too
            return "ack_cover", self.pick(team, "ack_cover")
        if any(x["kind"] == "patrol" for x in acts):        # "east ten, then search and destroy" too
            return "ack_patrol", self.pick(team, "ack_patrol")
        if all(x["kind"] == "face" for x in acts):          # "Alpha, watch north": "Copy!"
            return "ack_copy", self.pick(team, "ack_copy")
        n = a.get("steps")
        if len(acts) == 1 and not a.get("far") and n and n <= len(LINES["ack_move"]):
            return "ack_move", n - 1
        return "ack_go", self.pick(team, "ack_go")

    def say_answers(self):
        """The answers whose turn it is, said: in a bubble both players see, and in its voice on its own player's PC."""
        for team in (0, 1):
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
            if self.asleep[team] and spoken:
                continue
            if kind == "ready":
                self.set_ready(team)
                continue
            if kind == "bots":                # practise against bots: the other squad's, while its player isn't here
                on = bool(a.get("on"))
                if on and self.present[1 - team]:
                    self.note(team, "The other player is here")
                elif on != self.bots[1 - team]:
                    self.bots[1 - team] = on
                    self.new_match(self.now)
                continue
            if kind in ("restart", "new"):
                # between rounds, either player at once; in the middle of one only while practising alone (by key or
                # typing: a stray "new map" in a sentence shouldn't throw a round away)
                if self.over or (not spoken and not self.present[1 - team]):
                    self.next_round(kind == "restart")
                else:
                    self.note(team, "Finish the round first")
                continue
            if self.over:
                continue
            if kind in ("faster", "slower"):
                self.change_speed(1 if kind == "faster" else -1, team)
                continue
            if kind in ("move", "shoot", "face") and a.get("dir") not in DIR_WORDS:
                continue
            # in the order named: the first answers first ("Bravo and Alpha ...": Bravo)
            named = [m for n in dict.fromkeys(a["who"]) for m in self.squad if m.team == team and m.name == n] \
                if "who" in a else None
            able = [m for m in named or [] if not m.down]
            for m in named or []:
                m.called_at = now
            if any(not m.away for m in able):
                self.focus[team] = next(m for m in able if not m.away)
            if named and not able:
                self.note(team, " · ".join(f"{m.label} is down" for m in named))
            gone = [m for m in able if m.away]
            if gone:                          # the artillery, not on the battlefield yet: no order till it has come
                able = [m for m in able if not m.away]
                if self.now - getattr(gone[0], "said_away", -9) > 1.5:
                    gone[0].said_away = self.now
                    self.bot_says("art_away", True, gone[0])
                    self.note(team, "The artillery hasn't arrived yet")
            busy = [m for m in able if self.committed(m)]
            if busy:                          # the artillery, in the middle of a fire mission: no order till it's done
                able = [m for m in able if m not in busy]
                if not self.planning() and self.now - getattr(busy[0], "said_busy", -9) > 1.5:
                    busy[0].said_busy = self.now
                    self.bot_says("art_busy", True, busy[0])
            for m in able:                    # told to hold: "stop", or "watch" a way; any other move lets it go
                if kind in ("stop", "face"):
                    m.hold = True
                elif kind in ("move", "cover", "patrol"):
                    m.hold = False
                if kind in ("move", "cover", "face", "patrol", "stop", "undo"):
                    self.end_patrol(m)        # its next order ends a patrol (a shot doesn't)
                if m.art and kind in ("move", "face", "stop", "undo"):
                    m.mission = None          # the artillery's next order ends its fire mission (a new target
                                              # takes its place: fire_mission)
            if kind in ("cover", "patrol", "shoot"):
                able = [m for m in able if not m.art]         # not for the artillery: it has no rifle and no legs
            if kind == "move":
                for m in able:
                    if len(m.queue) < QUEUE_MAX:
                        one = {"steps": 1, "far": False} if m.art else {}     # the artillery: a square at a time
                        m.queue.append({"kind": "move", "dir": a["dir"], "steps": a.get("steps") or None,
                                        "far": bool(a.get("far")), "who": a.get("who"), **one})
                        given.setdefault(m, []).append({**a, **one})
            elif kind == "shell":             # "Artillery, shoot 20 east and 10 north": at once, like a shot
                for m in able:
                    if m.art and self.fire_mission(m, a.get("legs") or []):
                        given.setdefault(m, []).append(a)
            elif kind == "face":              # "Alpha, watch north": turns, without a step, when its turn comes
                for m in able:
                    if len(m.queue) < QUEUE_MAX:
                        m.queue.append({"kind": "face", "dir": a["dir"], "who": a.get("who")})
                        given.setdefault(m, []).append(a)
            elif kind == "cover":             # waits its turn like a move: the cover is found from where it starts
                for m in able:
                    if len(m.queue) < QUEUE_MAX:
                        m.queue.append({"kind": "cover", "who": a.get("who")})
                        given.setdefault(m, []).append(a)
            elif kind == "patrol":            # waits its turn too: "east ten, then search and destroy"
                for m in able:
                    if len(m.queue) < QUEUE_MAX:
                        m.queue.append({"kind": "patrol", "who": a.get("who")})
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
                    if self.planning():       # nothing done yet: the last order given goes
                        if m.queue:
                            m.queue.pop()
                        elif m.shot_queue:
                            m.shot_queue.pop()
                        m.mission = None
                        self.sfx("rewind", team)
                    else:
                        self.undo(m)
            elif kind == "hint":
                self.note(team, "No hints in a battle: scout them out")
            # "focus" (a soldier picked by key): done above
        if answer and given:
            self.answer(team, given)

    def end_patrol(self, m):
        """Soldier m off its patrol: the leg it's walking stops at the next square, for the order just given."""
        if not m.patrol:
            return
        m.patrol, m.patrol_goal = False, None
        m.queue = [a for a in m.queue if a["kind"] != "goto"]
        if m.current and m.current.get("action", {}).get("kind") == "goto":
            m.current["stop"] = True

    def stop_soldier(self, m):
        if self.committed(m):                 # the artillery, firing: it sees its mission through
            return
        m.queue = []
        m.mission = None                      # the artillery's, not begun: no mission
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
        return COMPASS.get(d, d)

    # -- moving --
    def begin(self, m, a):
        self.start_clock()
        if a["kind"] == "face":               # turns where it stands: done at once
            m.facing = self.resolve_dir(a["dir"], m.facing)
            return {"action": a, "cells": [], "i": 0, "taken": 0, "trail": [(m.x, m.y)]}
        if a["kind"] == "patrol":             # "search and destroy": from here on, by itself (soldier_sense)
            m.patrol, m.patrol_goal, m.patrol_wait = True, None, 0.0
            m.hold = False
            return {"action": a, "cells": [], "i": 0, "taken": 0, "trail": [(m.x, m.y)]}
        if a["kind"] == "goto":               # a way somewhere it goes by itself (players can't send it): square by square
            return {"action": a, "cells": self.field.path_to(m.x, m.y, *a["to"]) or [], "i": 0, "taken": 0,
                    "trail": [(m.x, m.y)]}
        if a["kind"] == "cover":              # the way there, found now: from where the moves before it ended
            spot = self.cover_spot(m)
            if spot is None:
                m.bubble = ("No cover near here!", self.now + 2.2)
            return {"action": a, "cover": spot, "cells": self.field.path_to(m.x, m.y, *spot) if spot else [], "i": 0,
                    "taken": 0, "trail": [(m.x, m.y)]}
        d, n = self.resolve_dir(a["dir"], m.facing), a.get("steps")
        if n:                                 # n meters that way: to that square, round anything in the way
            f = self.field
            tx, ty = min(f.w - 1, max(0, m.x + DX[d] * n)), min(f.h - 1, max(0, m.y + DY[d] * n))
            cells = f.walk_toward(m.x, m.y, tx, ty, n * 2 + 8)
            if not cells:
                self.bonk(m, d)
            return {"action": a, "dir": d, "cells": cells, "i": 0, "taken": 0, "trail": [(m.x, m.y)]}
        return {"action": a, "dir": d, "steps": None, "far": a.get("far"), "taken": 0, "trail": [(m.x, m.y)]}

    def cover_spot(self, m):
        """Where soldier m takes cover: an open square next to cover, the nearest by the way it walks (at most
        COVER_REACH meters), best one with its cover between it and the nearest standing soldier of the other squad
        (cover that way stops their shots); not a square a squadmate stands on or is making
        for. None if there's none in reach."""
        f, w = self.field, self.field.w
        foes = [e for e in self.squad if e.team != m.team and not e.down and not e.away]
        foe = min(foes, key=lambda e: (e.x - m.x) ** 2 + (e.y - m.y) ** 2) if foes else None
        taken = set()
        for o in self.squad:
            if o is m or o.team != m.team or o.down:
                continue
            # making for cover: that square; else where it is ("Squad, take cover": who's next to cover stays there)
            taken.add(o.current["cover"] if o.current and o.current.get("cover") else (o.x, o.y))
        dist = {(m.x, m.y): 0}
        q = [(m.x, m.y)]
        best, best_score = None, None
        for x, y in q:
            d = dist[(x, y)]
            if best_score is not None and d > best_score:
                break                             # nothing further can beat it
            if (x, y) not in taken:
                walls = [k for k in DIR_NAMES if f.inside(x + DX[k], y + DY[k]) and f.solid[(y + DY[k]) * w + x + DX[k]]]
                if walls:
                    shielded = foe is None or self.toward(x, y, foe.x, foe.y) in walls
                    score = d + (0 if shielded else SHIELD_WORTH)
                    if best_score is None or score < best_score:
                        best, best_score = (x, y), score
            if d < COVER_REACH:
                for k in DIR_NAMES:
                    if f.is_open(x, y, k):
                        n = (x + DX[k], y + DY[k])
                        if n not in dist:
                            dist[n] = d + 1
                            q.append(n)
        return best

    @staticmethod
    def toward(x, y, tx, ty):
        """The way from (x, y) most toward (tx, ty): along the row, or the column, whichever is further."""
        if abs(tx - x) >= abs(ty - y):
            return "right" if tx > x else "left"
        return "down" if ty > y else "up"

    def decide(self, m, cur):
        """Which way soldier m steps next for the order under way, or None if that order is done."""
        x, y = m.x, m.y
        if "cells" in cur:                    # a move of n meters, a rewind, the way to cover: square by square
            if cur["i"] >= len(cur["cells"]):
                return None
            nx, ny = cur["cells"][cur["i"]]
            cur["i"] += 1
            return next((d for d in DIR_NAMES if x + DX[d] == nx and y + DY[d] == ny), None)
        if cur["taken"] == 0 and not self.field.is_open(x, y, cur["dir"]):
            self.bonk(m, cur["dir"])          # a run blocked from the start
            return None
        return cur["dir"] if self.field.is_open(x, y, cur["dir"]) else None    # a run: on till something's in the way

    def think(self, m):
        if self.over or m.moving or m.down or self.planning():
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
                if m.current.get("action", {}).get("kind") == "cover" and not m.current.get("stop"):
                    m.facing = self.watch_way(m)      # in cover: it looks out, not at the wall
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
                speed = REWIND_SPEED if m.current and m.current.get("rewind") else SPEEDS[self.speed]
                if m.current and m.current.get("action", {}).get("patrol"):
                    speed *= PATROL_PACE          # a patrol walks
                if m.art:
                    speed *= ART_PACE             # and the artillery is hauled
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

    # -- seeing --
    def sees(self, m, x, y):
        """Soldier m sees the point (x, y) (in squares, as soldiers stand: its middle at x + 0.5): next to it, or in its
        cone (VIEW_HALF either side of the way it faces, VIEW_RANGE meters out), with no cover between."""
        if m.down or m.away:
            return False
        dx, dy = x - m.rx, y - m.ry
        d2 = dx * dx + dy * dy
        if d2 > VIEW_RANGE ** 2:
            return False
        if d2 > VIEW_NEAR ** 2 and dx * DX[m.facing] + dy * DY[m.facing] < math.cos(VIEW_HALF) * math.sqrt(d2):
            return False
        return self.field.clear_line(m.rx + 0.5, m.ry + 0.5, x + 0.5, y + 0.5)

    def seen_by(self, team, x, y):
        return any(self.sees(m, x, y) for m in self.squad if m.team == team)

    def eyes_on(self, m, o):
        """Soldier m sees soldier o: in its sight (sees), or o is the one it's fighting and nothing is between them
        (it keeps its eyes on that one wherever it's going), VIEW_RANGE meters at most."""
        if o.away:                              # the artillery, not on the battlefield yet
            return False
        if self.sees(m, o.rx, o.ry):
            return True
        if o is not m.target or m.down or o.down or (o.rx - m.rx) ** 2 + (o.ry - m.ry) ** 2 > VIEW_RANGE ** 2:
            return False
        return self.field.clear_line(m.rx + 0.5, m.ry + 0.5, o.rx + 0.5, o.ry + 0.5)

    def in_sight(self, team, o):
        """Soldier o, for the player of team: their own squad always; the other squad's when one of theirs has eyes on
        it, when it's down, and once the round is over."""
        if o.away:                              # the artillery still to come: its own player is told when
            return o.team == team
        return o.team == team or o.down or self.over or any(self.eyes_on(m, o) for m in self.squad if m.team == team)

    # -- a soldier's own sense --
    def auto_fire(self, m):
        """Soldier m fights by itself: it fires at the nearest soldier of the other squad it sees, and sticks with that
        one while it has eyes on it (eyes_on), once it has taken aim (AIM_TIME), every FIRE_GAP or so, moving or not
        (a shot you ordered goes first). Returns the soldier it's after, or None."""
        now = self.now
        foes = [o for o in self.standing(1 - m.team) if self.eyes_on(m, o)]
        target = m.target if m.target in foes else \
            min(foes, key=lambda o: (o.rx - m.rx) ** 2 + (o.ry - m.ry) ** 2) if foes else None
        if target is not m.target:
            m.target, m.spotted_at = target, now
        if target is None:
            return None
        m.last_seen = (target.x, target.y, now)
        if now - m.spotted_at >= AIM_TIME and now >= m.next_own_shot and now >= m.next_shot_at and not m.shot_queue:
            self.fire_at(m, target)
            m.next_own_shot = now + FIRE_GAP * self.rng.uniform(0.9, 1.3)
            m.next_shot_at = now + SHOT_GAP
        return target

    def soldier_sense(self, m):
        """A soldier of a player's squad, besides its orders: it fires at the soldiers of the other squad that come into
        its sight (auto_fire), and standing in the open with no orders it takes cover by itself after a moment, unless
        it was told to hold. On patrol, it patrols (patrol_think)."""
        target = self.auto_fire(m)
        if m.patrol:
            self.patrol_think(m, target)
            return
        if target is not None and not (m.moving or m.current or m.queue):
            m.facing = self.toward(m.x, m.y, target.x, target.y)     # standing, it turns to the fight
        if m.moving or m.current or m.queue or m.pending_undo or m.hold:
            m.idle_since = None
            return
        if m.idle_since is None:
            m.idle_since = self.now
        if self.now - m.idle_since >= AUTO_COVER_AFTER:
            self.auto_cover(m)

    def patrol_think(self, m, target):
        """Soldier m on patrol: someone in sight, it stands to fight (the leg it's walking stops); one it has lost sight
        of it goes after (chase); else, once it has looked round, its next few meters toward the zone it's searching."""
        now = self.now
        if target is not None:
            m.queue = [a for a in m.queue if a["kind"] != "goto"]
            if m.current and m.current.get("action", {}).get("kind") == "goto":
                m.current["stop"] = True
            if not (m.moving or m.current or m.queue):
                m.facing = self.toward(m.x, m.y, target.x, target.y)
            m.patrol_wait = None
            return
        if m.moving or m.current or m.queue or m.pending_undo:
            return
        if self.chase(m):
            m.patrol_wait = None
            return
        lead = self.patrol_lead(m)
        if lead and lead.patrol_goal != m.patrol_follow:
            m.patrol_goal = None                     # its partner is off somewhere new: with it
        if m.patrol_wait is None:                    # a leg done: it stops and looks round
            m.patrol_wait = now + self.rng.uniform(*PATROL_LOOK)
            m.facing = self.look_round(m)
            return
        if now < m.patrol_wait:
            return
        if m.patrol_goal is None or (m.x, m.y) == m.patrol_goal:
            m.patrol_goal = self.patrol_goal(m)
        cells = self.field.path_to(m.x, m.y, *m.patrol_goal) if m.patrol_goal else []
        if not cells:
            m.patrol_goal = None
            return
        n = min(len(cells), self.rng.randint(*PATROL_LEG))
        m.queue.append({"kind": "goto", "to": cells[n - 1], "patrol": True})
        m.patrol_wait = None

    def look_round(self, m):
        """Where a soldier on patrol looks when it stops: down one of the longer clear lines from its square, not back the
        way it came."""
        came = OPP[m.facing]
        runs = {d: self.open_run(m.x, m.y, d, VIEW_RANGE) + self.rng.uniform(0, 4) for d in DIR_NAMES if d != came}
        return max(runs, key=runs.get)

    def zone_of(self, x, y):
        f = self.field
        return (y // PATROL_ZONE) * -(-f.w // PATROL_ZONE) + x // PATROL_ZONE

    def patrol_lead(self, m):
        """The partner soldier m follows on patrol (PATROL_LEAD), if that one is on patrol with somewhere to go."""
        lead = self.soldier_of(m.team, PATROL_LEAD[m.name]) if m.name in PATROL_LEAD else None
        return lead if lead and not lead.down and lead.patrol and lead.patrol_goal else None

    def patrol_goal(self, m):
        """Where soldier m patrols to next: by its partner's goal, if it follows one (patrol_lead); else a square in
        the zone that suits best: not searched by its squad for longest (60 seconds and more counts the same), near
        it, toward the other squad's side, and not where another pair on patrol is making for. None if there's no
        open square to go to."""
        f, rng, now = self.field, self.rng, self.now
        lead = self.patrol_lead(m)
        if lead:
            m.patrol_follow = lead.patrol_goal
            gx, gy = lead.patrol_goal
            for dx, dy in NEXT_TO:
                x, y = gx + dx, gy + dy
                if f.inside(x, y) and not f.solid[y * f.w + x] and (x, y) != (m.x, m.y):
                    return (x, y)
        m.patrol_follow = None
        cols, rows = -(-f.w // PATROL_ZONE), -(-f.h // PATROL_ZONE)
        searched = self.searched[m.team]
        taken = {self.zone_of(*o.patrol_goal) for o in self.standing(m.team)
                 if o is not m and o.patrol and o.patrol_goal and PATROL_LEAD.get(o.name) != m.name}
        best, best_score = None, None
        for z in range(cols * rows):
            zx, zy = z % cols, z // cols
            cx, cy = min(f.w, zx * PATROL_ZONE + PATROL_ZONE / 2), min(f.h, zy * PATROL_ZONE + PATROL_ZONE / 2)
            ahead = cx / f.w if m.team == 0 else 1 - cx / f.w
            score = (min(60.0, now - searched[z]) - 0.5 * math.hypot(cx - m.x, cy - m.y) + 12 * ahead
                     - (40 if z in taken else 0) + rng.uniform(0, 6))
            if best_score is None or score > best_score:
                best, best_score = z, score
        zx, zy = best % cols, best // cols
        for _ in range(60):
            x = min(f.w - 1, zx * PATROL_ZONE + rng.randrange(PATROL_ZONE))
            y = min(f.h - 1, zy * PATROL_ZONE + rng.randrange(PATROL_ZONE))
            if not f.solid[y * f.w + x] and (x, y) != (m.x, m.y):
                return (x, y)
        return None

    def chase(self, m):
        """Soldier m has lost sight of the one it was fighting (BOT_MEMORY seconds at most): it looks its way, then goes
        after it, a few meters at a time. False if there's nobody to go after."""
        now, last = self.now, m.last_seen
        if not last or now - last[2] >= BOT_MEMORY:
            return False
        m.facing = self.toward(m.x, m.y, last[0], last[1])          # a look its way
        if now - last[2] > 0.8 and (m.x, m.y) != last[:2]:         # then after it
            cells = self.field.path_to(m.x, m.y, last[0], last[1])
            if cells:
                m.queue.append({"kind": "goto", "to": cells[min(len(cells), 4) - 1]})
        return True

    def watch_way(self, m):
        """The way a soldier in cover looks out: the longest clear line from its square (cover cuts a shot's line as
        it cuts sight), toward the other squad's side if that's as long or longer."""
        ahead = "left" if m.team == 1 else "right"
        return max(DIR_NAMES, key=lambda d: self.open_run(m.x, m.y, d, VIEW_RANGE) + (3 if d == ahead else 0)
                   - (3 if d == OPP[ahead] else 0))

    def auto_cover(self, m):
        """Soldier m takes cover by itself, if it's in the open and there's cover near (looked for once a square)."""
        if (m.x, m.y) == m.cover_tried or m.down:
            return
        m.cover_tried = (m.x, m.y)
        f = self.field
        if any(f.inside(m.x + DX[d], m.y + DY[d]) and f.solid[(m.y + DY[d]) * f.w + m.x + DX[d]] for d in DIR_NAMES):
            return                           # next to cover already
        if self.cover_spot(m) is not None:
            m.queue.append({"kind": "cover", "who": None})

    # -- bots --
    def bot_think(self, m):
        """A bot soldier: it fights as every soldier does (auto_fire), standing still for it, turned toward the one it's
        after; one it has lost sight of it looks for, then goes after, a few meters at a time; with nobody about it
        roams, a few meters at a time toward a spot picked at random (half the time on the other squad's side of the
        battlefield)."""
        now = self.now
        target = self.auto_fire(m)
        if target is not None:
            if m.queue or m.current:
                self.stop_soldier(m)
            if not m.moving:
                m.facing = self.toward(m.x, m.y, target.x, target.y)
            return
        if m.moving or m.current or m.queue:
            return
        if self.chase(m):
            return
        if now < m.bot_wait:
            return
        f, rng = self.field, self.rng
        if m.bot_goal is None or (m.x, m.y) == m.bot_goal or rng.random() < 0.2:
            for _ in range(40):
                gx, gy = rng.randrange(f.w), rng.randrange(f.h)
                if rng.random() < 0.5:                       # the other squad's half
                    gx = gx // 2 + (0 if m.team == 1 else f.w - f.w // 2)
                if not f.solid[gy * f.w + gx] and abs(gx - m.x) + abs(gy - m.y) > 4:
                    m.bot_goal = (gx, gy)
                    break
        cells = f.path_to(m.x, m.y, *m.bot_goal) if m.bot_goal else None
        if not cells:
            m.bot_goal = None
            return
        n = min(len(cells), rng.randint(3, 8))
        m.queue.append({"kind": "goto", "to": cells[n - 1]})
        m.bot_wait = now + n / SPEEDS[self.speed] + rng.uniform(0.2, 1.2)

    def open_run(self, x, y, d, n):
        """How many of the next n squares that way are open (at least 1: the first is)."""
        k = 0
        while k < n and self.field.is_open(x + DX[d] * k, y + DY[d] * k, d):
            k += 1
        return max(1, k)

    # -- the artillery --
    def committed(self, m):
        """The artillery piece m is in the middle of a fire mission (the round under way): it takes no order until its
        last shell is away."""
        return bool(m.art and m.mission and not self.planning() and not self.over)

    def art_arrives(self, m):
        """The artillery piece m comes onto the battlefield, art_arrive seconds into the round, and opens fire by itself:
        a fire mission on a square near the middle of the battlefield (ART_OPENING squares each way at most, as
        chance has it). Like any fire mission it takes no order till its last shell is away; then it waits for
        orders."""
        f = self.field
        m.away = False
        self.aim_artillery(m, f.w // 2 + self.rng.randint(-ART_OPENING, ART_OPENING),
                           f.h // 2 + self.rng.randint(-ART_OPENING, ART_OPENING))
        if self.present[m.team] and not self.bots[m.team]:
            self.bot_says("art_here", True, m)

    def fire_mission(self, m, legs):
        """The artillery piece m is given a target: the square so far each way from where it stands ("20 east and 10
        north"; a way of the screen was made a way on the battlefield by the player's page), kept on the battlefield.
        A way with no distance ("shoot east"): a square that way, as far as chance has it (2 meters at least, the
        edge of the battlefield at most). It loads for ART_DELAY seconds, then fires ART_ROUNDS shells, ART_DELAY
        apart. False with no way to go."""
        f = self.field
        dx = dy = 0
        for g in legs:
            d = self.resolve_dir(g["dir"], m.facing)
            n = g["steps"]
            if not n:
                room = (f.w - 1 - m.x if DX[d] > 0 else m.x) if DX[d] else (f.h - 1 - m.y if DY[d] > 0 else m.y)
                n = self.rng.randint(min(2, room), room) if room > 0 else 0
            dx += DX[d] * n
            dy += DY[d] * n
        if not dx and not dy:
            return False
        return self.aim_artillery(m, m.x + dx, m.y + dy)

    def aim_artillery(self, m, tx, ty):
        f = self.field
        tx, ty = max(0, min(f.w - 1, tx)), max(0, min(f.h - 1, ty))
        m.mission = {"tx": tx, "ty": ty, "wait": ART_DELAY, "left": ART_ROUNDS}
        m.art_idle = None
        if (tx, ty) != (m.x, m.y) and not m.moving:
            m.facing = self.toward(m.x, m.y, tx, ty)
        self.start_clock()
        return True

    def artillery(self, m, dt):
        """The artillery piece m, on by dt seconds: its fire mission counts down and fires (not while it's being
        moved); with none, and nothing else to do for ART_IDLE seconds, it asks its player for orders, and again every
        ART_IDLE seconds. A bot's shells a soldier of the other squad that its squad sees."""
        busy = bool(m.moving or m.current or m.queue)
        if self.bots[m.team] and not m.mission and not busy:
            mates = self.standing(m.team)
            foe = next((o for o in self.standing(1 - m.team) if any(self.eyes_on(x, o) for x in mates)), None)
            if foe:
                self.aim_artillery(m, foe.x, foe.y)
        if busy:
            m.art_idle = None
            return
        ms = m.mission
        if ms:
            ms["wait"] -= dt
            if ms["wait"] <= 0:
                self.launch_shell(m, ms["tx"], ms["ty"])
                ms["left"] -= 1
                ms["wait"] += ART_DELAY
                if ms["left"] <= 0:
                    m.mission = None
            return
        if m.art_idle is None:
            m.art_idle = self.now
        elif self.now - m.art_idle >= ART_IDLE:
            m.art_idle = self.now
            if self.present[m.team] and not self.bots[m.team]:
                self.bot_says("art_idle", True, m)

    def launch_shell(self, m, tx, ty):
        """A shell from the artillery piece m, in a high arc over everything, to land on the square (tx, ty)."""
        sx, sy = half_up(m.rx), half_up(m.ry)
        self.shells.append({"sx": sx, "sy": sy, "tx": tx, "ty": ty, "t": 0.0, "by": m,
                            "dur": SHELL_TIME[0] + SHELL_TIME[1] * math.hypot(tx - sx, ty - sy)})
        m.flash = (m.facing, self.now + 0.25)
        self.sfx("thump")

    def update_shells(self, dt):
        for s in self.shells:
            s["t"] += dt
            if s["t"] >= s["dur"]:
                self.land_shell(s)
        self.shells = [s for s in self.shells if s["t"] < s["dur"]]

    def land_shell(self, s):
        """A shell lands: it hits its square and the four next to it (above, below, left and right; not the corners).
        A soldier (or the artillery) of the other squad on its square is out, one on the four takes a hit; a soldier
        between squares counts for the one it is nearer. Both players see and hear it land."""
        tx, ty, by = s["tx"], s["ty"], s["by"]
        self.ev({"k": "blast", "x": tx + 0.5, "y": ty + 0.5})
        self.sfx("boom")
        for o in list(self.squad):
            if self.over or o.down or o.away or o.team == by.team:
                continue
            d = abs(half_up(o.rx) - tx) + abs(half_up(o.ry) - ty)
            if d == 0 and ART_DIRECT_OUT:
                self.kill(o, by)
            elif d <= 1:
                self.hit(o, by)

    # -- shooting and rounds --
    def shoot(self, m, a):
        """"Alpha, shoot left": the shots wait their turn only behind that soldier's other shots, a moment apart."""
        d = (m.last_shot_dir or m.facing) if a["dir"] == "same" else self.resolve_dir(a["dir"], m.facing)
        for _ in range(a.get("shots") or 1):
            if len(m.shot_queue) >= 12:
                break
            m.shot_queue.append(d)

    def fire(self, m, d):
        """A shot you ordered: from soldier m's square straight on that way, until it hits cover or the edge."""
        self.launch(m, DX[d], DY[d])
        m.last_shot_dir = d

    def fire_at(self, m, o):
        """Soldier m's own shot at o: aimed where o will be when it gets there (o on the move), and off by a little."""
        sx, sy = half_up(m.rx), half_up(m.ry)
        tx, ty = o.rx, o.ry
        if o.moving and o.frm and o.to:
            lead = math.hypot(tx - sx, ty - sy) / SHOT_SPEED * SPEEDS[self.speed]
            tx += (o.to[0] - o.frm[0]) * lead
            ty += (o.to[1] - o.frm[1]) * lead
        a = math.atan2(ty - sy, tx - sx) + self.rng.gauss(0.0, SPREAD_MOVING if m.moving else SPREAD)
        self.launch(m, math.cos(a), math.sin(a))

    def launch(self, m, ux, uy):
        """A shot from soldier m's square along the way (ux, uy), until it hits cover or the edge of the field."""
        sx, sy = half_up(m.rx), half_up(m.ry)
        end = self.field.ray(sx + 0.5, sy + 0.5, ux, uy, 64) - 0.08     # just short of the cover it hits
        d = self.toward(0, 0, ux, uy)
        self.bolts.append({"sx": sx, "sy": sy, "ux": ux, "uy": uy, "dir": d, "d": 0.0, "end": max(0.1, end),
                           "done": False, "by": m})
        if not m.moving:
            m.facing = d                        # standing still, it turns to fire
        m.flash = (d, self.now + 0.11)
        self.start_clock()
        self.sfx("pew")

    def burst(self, x, y, color, n):
        self.ev({"k": "burst", "x": r2(x), "y": r2(y), "c": color, "n": n})

    def update_shots(self, dt):
        now = self.now
        if not self.over and not self.planning():
            for m in self.squad:
                if m.down or not m.shot_queue or now < m.next_shot_at:
                    continue
                self.fire(m, m.shot_queue.pop(0))
                m.next_shot_at = now + SHOT_GAP
        for s in self.bolts:
            dx, dy, before = s["ux"], s["uy"], s["d"]
            s["d"] = min(s["end"], s["d"] + SHOT_SPEED * dt)
            # a soldier of the other squad it passed over since the last step is hit; shots pass through their own squad
            hit = None
            if not self.over:
                for o in self.squad:
                    if o.down or o.away or o.team == s["by"].team:
                        continue
                    along = (o.rx - s["sx"]) * dx + (o.ry - s["sy"]) * dy
                    across = abs((o.rx - s["sx"]) * dy - (o.ry - s["sy"]) * dx)
                    if across < 0.45 and before - 0.45 < along < s["d"] + 0.45:
                        hit = o
                        break
            if hit:
                self.hit(hit, s["by"])
                s["done"] = True
            elif s["d"] >= s["end"]:
                s["done"] = True
                self.burst(s["sx"] + 0.5 + dx * s["end"], s["sy"] + 0.5 + dy * s["end"], "#ffe7a3", 5)   # cover hit
        self.bolts = [s for s in self.bolts if not s["done"]]

    def hit(self, m, by):
        """Soldier m is hit (by soldier by): a hitpoint gone, and with none left it's out for the rest of the round."""
        m.hp -= 1
        if m.hp <= 0:
            self.kill(m, by)
            return
        self.burst(m.rx + 0.5, m.ry + 0.5, "#ff4d5e", 10)
        self.sfx("hurt", m.team)
        self.sfx("blip", by.team)               # the shooter's: a hit
        self.bot_says("hurt", True, m)          # "Taking hits!", to its own player
        self.ev({"k": "hurt", "name": m.name, "hp": m.hp}, m.team)
        if not m.moving:
            m.facing = self.toward(m.x, m.y, by.x, by.y)    # it turns toward the shot
        if self.auto and self.present[m.team] and not self.bots[m.team] and not (m.moving or m.current or m.queue) \
                and not m.art:
            m.hold, m.cover_tried = False, None  # shot at, standing: to cover at once, held or not
            self.auto_cover(m)

    def kill(self, m, by):
        """Soldier m is out for the rest of the round (its last hitpoint gone, by soldier by)."""
        m.hp = 0
        m.down, m.moving, m.current, m.queue, m.shot_queue = True, False, None, [], []
        m.mission = None
        m.x, m.y = half_up(m.rx), half_up(m.ry)
        self.burst(m.rx + 0.5, m.ry + 0.5, "#ff4d5e", 26)
        self.sfx("zap")
        self.bot_says("caught", True, m)        # "They got me!", to its own player
        self.bot_says("zap", False, by)         # "Got him!", to the shooter's
        left = len(self.standing(m.team))
        if left:
            self.ev({"k": "down", "name": m.name, "left": left}, m.team)
        if not self.standing(0) or not self.standing(1):
            self.end_round()

    def end_round(self):
        """A squad is down: the other wins the round. The next starts on a fresh battlefield in a moment."""
        a, b = len(self.standing(0)), len(self.standing(1))
        self.final_time = self.elapsed()
        self.over = True
        self.winner = 0 if a and not b else 1 if b and not a else -1
        self.over_at = self.now
        if self.winner >= 0:
            self.score[self.winner] += 1
        for m in self.squad:
            m.queue, m.shot_queue = [], []
            m.mission = None
            if m.current:
                m.current["stop"] = True
        if self.winner >= 0:
            self.sfx("win", self.winner)
            self.sfx("caught", 1 - self.winner)
            up = self.standing(self.winner)
            self.bot_says("win", True, up[0] if up else None)

    # -- time --
    def step(self, now):
        """The battle, on to this moment."""
        dt = 0.0 if self.last_step is None else max(0.0, min(0.1, now - self.last_step))
        self.last_step = self.now = now
        if self.plan_left > 0 and not self.over and any(self.present):
            self.plan_left = max(0.0, self.plan_left - dt)
            if self.plan_left == 0:
                self.end_plan()
        if not self.over and not self.planning():
            self.live += dt
            for m in self.squad:
                if m.away and not m.down and self.live >= self.art_arrive:
                    self.art_arrives(m)
                if m.down or m.away:
                    continue
                if m.art:
                    self.artillery(m, dt)
                elif self.bots[m.team]:
                    self.bot_think(m)
                elif self.auto and self.present[m.team]:     # a squad with nobody there just stands
                    self.soldier_sense(m)
                self.searched[m.team][self.zone_of(m.x, m.y)] = now
        self.move_squads(dt)
        self.update_shots(dt)
        self.update_shells(dt)
        self.say_answers()
        if self.over and now - self.over_at >= NEXT_ROUND_AFTER:
            self.next_round(False)

    # -- what the players get --
    def art_state(self, m, team):
        if not m.art:
            return 0
        away = max(1, round((self.art_arrive - self.live) * 1000)) if m.away else 0
        ms = m.mission
        if not ms:
            return [0, 0, -1, -1, away]
        target = [ms["tx"], ms["ty"]] if m.team == team else [-1, -1]
        return [max(0, round(ms["wait"] * 1000)), ms["left"]] + target + [away]

    def field_msg(self):
        return self.field.msg()

    def state_for(self, team):
        """The battle as it stands, for one player: their own squad with its orders, the soldiers of the other squad that
        theirs see (each with its hitpoints left; nothing at all of the rest: not where they are, nor their bubbles), the
        shots in flight that are theirs or in sight, how many of each squad stand, and the sounds, sparks, lines and notes
        for them since the last one. An artillery piece comes with its fire mission (the last item of its row):
        [milliseconds to its next shell, shells left, the target square's x, y], the target only for its own player;
        [0, 0, -1, -1] with no mission; and a fifth item, the milliseconds till it comes onto the battlefield while it
        hasn't yet (0 once there; the other player isn't sent it at all till then). "shells": those in flight that are theirs or over ground they see, each
        [from x, y, to x, y, how far along 0..1, its squad]."""
        now = self.now
        sq = []
        for m in self.squad:
            if not self.in_sight(team, m):
                continue
            sq.append([m.team, m.name, r2(m.rx), r2(m.ry), m.facing, int(m.moving), int(m.down),
                       [m.bubble[0], round((m.bubble[1] - now) * 1000)] if m.bubble else 0,
                       m.flash[0] if m.flash and now < m.flash[1] else 0,
                       [r2(m.shake), m.shake_dir] if m.shake > 0 else 0,
                       min(99999, round((now - m.called_at) * 1000)),
                       m.orders() if m.team == team else 0, m.hp, self.art_state(m, team)])
        out = {"type": "state", "seed": self.seed, "round": self.round, "score": self.score, "over": self.over,
               "winner": self.winner,
               "next": max(0, math.ceil(NEXT_ROUND_AFTER - (now - self.over_at))) if self.over else 0,
               "t": r2(self.elapsed()), "speed": self.speed, "asleep": self.asleep, "present": self.present,
               "focus": [m.name if m else None for m in self.focus], "sq": sq,
               "bolts": [[b["sx"], b["sy"], b["dir"], r2(b["d"]), r2(b["end"]), b["by"].team, round(b["ux"], 3),
                          round(b["uy"], 3)] for b in self.bolts
                         if b["by"].team == team or self.over
                         or self.seen_by(team, b["sx"] + b["ux"] * b["d"], b["sy"] + b["uy"] * b["d"])],
               "shells": [[s["sx"], s["sy"], s["tx"], s["ty"], round(s["t"] / s["dur"], 3), s["by"].team]
                          for s in self.shells
                          if s["by"].team == team or self.over
                          or self.seen_by(team, s["sx"] + (s["tx"] - s["sx"]) * s["t"] / s["dur"],
                                          s["sy"] + (s["ty"] - s["sy"]) * s["t"] / s["dur"])],
               "alive": [len(self.standing(0)), len(self.standing(1))],
               "plan": math.ceil(round(self.plan_left, 3)) if self.planning() else 0, "ready": self.ready, "bots": self.bots,
               "ev": self.outbox[team]}
        self.outbox[team] = []
        return out
