"""What the player said, turned into what the squad does.

    parse("Alpha, left three, then up two.")  ->  [{"kind": "move", "dir": "left", "steps": 3, "far": False, "who": ["alpha"]},
                                                   {"kind": "move", "dir": "up", "steps": 2, "far": False, "who": ["alpha"]}]

The squad is Alpha, Bravo, Charlie and Delta. A name first says who the commands after it are for ("who"), till
another name: "Alpha right three, Bravo up two". Names said together make a group ("Alpha and Bravo, down one"), and
"squad" (or "everyone") is all four. A soldier moves only when told by name, a way (left, right, up or down, as seen on
the screen: the page turns them into ways on the battlefield for its camera; or north, east, south or west, fixed on the
battlefield) and a distance in meters: steps=n is
to the square n meters that way, round anything in the way (the match server finds the way; "Alpha, up five meters", "Alpha, up five", "Bravo, move left 12 m"; a meter is a
square of the battlefield). Without a name or a number,
"all the way down", "forward" and "again" move nothing (parse() leaves them out; incomplete() says when a move or shot
was left out for want of a name or a number), so a word said in the room doesn't send anyone off. parse_words() is
everything understood, these included: steps=None and far=False is a dash, far=True straight on until a wall,
"forward" the way the soldier faces and "back" the opposite way.

Other kinds: face ("Alpha, watch north", "face east", "look left", "turn to the south": turns it where it stands; a
soldier sees a cone the way it faces), cover ("take cover", "get behind cover", "hide": to the nearest square with cover between it and the other
squad; "Alpha, east ten and take cover" goes ten meters first), patrol ("search and destroy", "patrol", "go hunting",
"sweep the map": it patrols the battlefield slowly by itself, fighting what it finds, till its next order; needs a
name, like cover), stop, undo, restart, new (a new battlefield), hint, again
(parse_words only), faster, slower, sleep (ignore everything until "wake up") and wake.

Each squad also has an artillery piece, which answers to "Artillery" (never to "squad"). "Artillery, shoot 20 east and
10 north" is a fire mission: {"kind": "shell", "legs": [{"dir": "east", "steps": 20}, {"dir": "north", "steps": 10}],
"who": ["artillery"]}: the square that far from where it stands, one or two ways, each with its meters ("shoot east
twenty, north ten"; "fire at 15 west"). A way with no number ("Artillery, shoot east") is a leg with "steps": 0: the
match server picks how far, at random. It moves a square at a time: "Artillery, east" (or "east five") is
{"kind": "move", "dir": "east", "steps": 1, ...}. "Cease fire" (or "Artillery, stop") is a stop; once its guns are
firing, the match server takes no order for it until its last shell is away.

Shooting: {"kind": "shoot", "dir": ..., "shots": n}. "Shoot" (fire, blast, zap, pew) takes the direction said after
it, so "shoot left" fires left and does not move; "shoot" on its own fires the way the soldier faces ("forward"), and
"shoot again" the way it last fired ("same"). "Shoot left twice" is two shots (at most ten).

Talk is not commands. Commands are short, so a stretch (between commas, "then", names ...) counts only if few of its
words are not command words: at most two for a move ("I think you should go left"), at most one for stop/again/hint
and the rest ("Gary's calling me again" is talk), none for a bare number or "go" ("two more, please" is understood,
though it moves nothing; "give me one second" is not). Everyday phrases like "what's up" and "you're right" are not
commands at all. Pure Python, no game state: the page decides what each one means at the moment it arrives.
"""
import re

DIRS = {
    "left": "left", "lift": "left", "lef": "left", "leftward": "left", "leftwards": "left",
    "right": "right", "write": "right", "rite": "right", "wright": "right", "rightward": "right",
    "rightwards": "right",
    "up": "up", "upward": "up", "upwards": "up", "op": "up", "hup": "up", "upper": "up", "upstairs": "up",
    "down": "down", "downward": "down", "downwards": "down", "dawn": "down", "town": "down",
    "downstairs": "down",
    "forward": "forward", "forwards": "forward", "ahead": "forward", "straight": "forward", "onward": "forward",
    "onwards": "forward",
    "back": "back", "backward": "back", "backwards": "back", "reverse": "back",
    # the compass: fixed on the battlefield, however the camera turns (north is the top of the map as first drawn)
    "north": "north", "northward": "north", "northwards": "north", "east": "east", "eastward": "east",
    "eastwards": "east", "south": "south", "southward": "south", "southwards": "south", "west": "west",
    "westward": "west", "westwards": "west",
}

NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
    "once": 1, "twice": 2, "thrice": 3, "couple": 2, "few": 3, "single": 1,
}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80}      # "twenty five" is 25
ONES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
# said after a direction, these are usually a number Whisper wrote as the wrong word ("Left to." is "left two")
SOUNDALIKE = {"to": 2, "too": 2, "for": 4, "fore": 4, "ate": 8, "won": 1, "tree": 3, "free": 3}
# Whisper's "one" straight after a direction, heard in tools/hear_test.py ("Right ones.", "Right wand.", "Down want.").
# Only there (and at the end of what was said), so "do you want to go?" stays talk.
ONE_SOUNDALIKE = {"ones", "wand", "want", "wan", "wun"}

# words that go with a number and add nothing ("three meters", "three steps", "two more times")
UNITS = {"meter", "meters", "metre", "metres", "m", "step", "steps", "space", "spaces", "square", "squares", "time",
         "times", "block", "blocks", "tile",
         "tiles", "cell", "cells", "more", "of", "the", "a", "an", "and", "go", "move", "head", "walk", "please",
         "over", "to", "towards", "toward", "way", "side", "bot", "robot", "buddy", "now", "just", "little", "bit",
         "steps'", "turn", "take", "drive", "roll", "keep", "going", "goes", "on"}

# phrases first: several contain a direction word that must not be read as one ("speed up", "slow down", "back up")
PHRASES = [
    (r"\bupwind\b", " up one "),            # Whisper's "up one"
    # Whisper's spellings in tools/hear_test.py: "Rite III", "left fives", "Shootwright", "Charlie Stomp"
    (r"\biii\b", " three "), (r"\bii\b", " two "), (r"\biv\b", " four "),
    (r"\bsixes\b", " six "), (r"\b(two|three|four|five|seven|eight|nine|ten)s\b", r" \1 "),
    (r"\bshoot(left|right|wright|write|rite|up|down)\b", r" shoot \1 "),
    (r"\b(stomp|stopp|stopper)\b", " stop "),
    # the squad: a name (or "squad", "everyone" ...) says who the commands after it are for
    (r"\b(alpha|alfa|alpha's|alphas)\b", " _alpha_ "),
    (r"\b(bravo|bravo's|bravos|brava)\b", " _bravo_ "),
    (r"\b(charlie|charley|charly|charlie's|charlies)\b", " _charlie_ "),
    (r"\b(delta|delta's|deltas)\b", " _delta_ "),
    (r"\b(squad|everyone|everybody|all of you|all units|team)\b", " _squad_ "),
    # the squad's artillery piece: named like a soldier, but never part of "squad"
    (r"\b(artillery's|artillery|artilleries|artilery|arty|our tillery|art tillery)\b", " _artillery_ "),
    # ... and it is the squad's fifth letter: "Echo", or just "E" (not the "e" typed after a number, as in "20 e")
    (r"\b(echo's|echoes|echos|echo|ecco|eko)\b", " _artillery_ "),
    (r"(?<!\d )\be\b(?!')", " _artillery_ "),
    (r"\b(cease ?fire|cease firing|hold (your )?fire|stop (firing|shooting|shelling))\b", " _stop_ "),
    (r"\b(stop listening|go to sleep|sleep|nap time|take a nap|take a break|mute|ignore me|be quiet)\b", " _sleep_ "),
    (r"\b(wake up|start listening|listen( to me)?|i'm back|i am back|unmute|hey bot|hey robot)\b", " _wake_ "),
    (r"\b(all right|alright|that's right|okay|ok|right now|right away)\b", " , "),
    # everyday phrases with a command word in them, heard from people talking nearby
    # ("up to" only with more words after it, or "you up to": a command can end "up to", Whisper's "up two")
    (r"\b(what's up|what is up|whats up|wassup|sup|(you|are|were) up to|up to(?= [a-z])|you're right|"
     r"you are right|right there|right here|come on|back then|way back|let it go|let go)\b", " _chat_ "),
    # taking cover: the nearest square with cover between it and the other squad ("run to cover" is no dash)
    (r"\b((run|dash|sprint|hurry|rush|dive|go|get|move|head|walk|hop|jump|scramble) )?(to|into|in|behind|for|towards?) "
     r"(the )?((nearest|closest|best|some|any|good) )?cover\b|\b(take|find|seek|grab|get) (some )?cover\b|"
     r"\b(the )?(nearest|closest) cover\b|\bhide\b|\bduck\b", " _cover_ "),
    # where to look: "Alpha, watch north", "Bravo, face east", "Charlie, eyes left", "Delta, turn to the west": turns
    # it where it stands (what a soldier sees is a cone the way it faces). Not "about face" or "turn around": those
    # are "back", below
    (r"\b((?<!about )face|facing|look|looking|watch|watching|eyes( on)?|aim|aiming|scan|scanning|keep (an )?eye"
     r"( out)?|turn(?! around| back))( to| towards?| at| on| over)?( the| your)?\b", " _face_ "),
    (r"\b(shoot|shoots|shooting|shooter|fire|fires|firing|blast|zap|pew( pew)*)\b", " _shoot_ "),
    # search and destroy: "Alpha, search and destroy", "Squad, patrol", "Bravo, go hunting": it patrols the battlefield
    # slowly by itself and fights what it finds (a "slowly" with it is part of the patrol, not the game's speed)
    (r"\b(slowly )?((go |start )?(search|seek)( and| n| &)? destroy|(go |start )?(on )?patrol(ling)?|"
     r"(go |start )?hunt(ing)?( (them|the enemy|the enemies|for them|for the enemy))?( down)?|"
     r"sweep (the )?(map|area|field|battlefield)|clear (the )?(map|area|field|battlefield))"
     r"( (through |round |around |across )?(the )?(map|area|field|battlefield))?(,? slowly)?\b", " _patrol_ "),
    (r"\b(speed it up|speed up|hurry up|hurry|go faster|faster|quicker|quickly)\b", " _faster_ "),
    (r"\b(slow it down|slow down|go slower|slower|slowly|slow)\b", " _slower_ "),
    (r"\b(hold up|hold on|hold it|hang on|stop it|stop there|stop|halt|freeze|whoa+|woah+|wait|pause|enough)\b",
     " _stop_ "),
    (r"\b(give up|(new|next|another|different) (maze|mays|maize|map|level|mission|battlefield|field)|"
     r"skip( this)?( one| maze| map| mission| level)?)\b", " _new_ "),
    (r"\b(start over|start again|from the (start|beginning)|restart|reset|try again|back to (the )?start)\b",
     " _restart_ "),
    (r"\b(undo( that| it)?|oops+|whoops+|take (that|it) back|never mind|nevermind|my bad)\b", " _undo_ "),
    (r"\b(hint|help( me)?|which way|where (do|should|can) i go|show me( the way)?|a clue|clue|"
     r"where (are|is) the (enemy|enemies)|where's the enemy|find (the )?(enemy|enemies))\b", " _hint_ "),
    (r"\b(do it again|again|repeat( that)?|same again|one more time|same thing)\b", " _again_ "),
    (r"\b(turn around|turn back|about face|u turn|u-turn|go back|back up|come back)\b", " back "),
    (r"\b(keep going|carry on|go on|go ahead|continue|keep moving)\b", " forward "),
    (r"\b(all the way( to the (end|wall))?|as far as (you|it|he|she|we) can( go)?|as far as possible|"
     r"(un)?til (you|it) (hit|hits|reach|reaches) (a|the) wall|(un)?til the (end|wall)|to the (end|wall)|"
     r"run|dash|sprint|zoom)\b", " _far_ "),
    (r"\b(a step|one step|single step|a space|one space|a square|one square|a met(er|re)|one met(er|re)|a bit|"
     r"a little( bit)?|nudge|step)\b", " _one_ "),
    (r"\b(after that|and then|then|afterwards|next)\b", " , "),
    (r"\b(don't|do not|dont|never)\b", " _not_ "),
]
PHRASES = [(re.compile(p), r) for p, r in PHRASES]

SEPARATORS = {",", ".", ";", "!", "?", ":"}
COMMANDS = {"_stop_": "stop", "_new_": "new", "_restart_": "restart", "_undo_": "undo", "_hint_": "hint",
            "_again_": "again", "_faster_": "faster", "_slower_": "slower", "_sleep_": "sleep", "_wake_": "wake"}
# words that can sit in a command without making it chat ("can you go two more, please")
FILLER = UNITS | {"let's", "lets", "let", "now", "please", "hey", "yeah", "yes", "just", "come", "another", "so",
                  "oh", "guy", "you", "can", "could", "would", "will", "i", "me", "us", "we", "no", "nope", "um",
                  "uh", "it", "do", "that", "this", "there", "here"}
# How many other words a stretch may have and still be a command. Said to the bot, commands are short: "I think you
# should go left" (2) is a move; "Gary's calling me again" (2) is not an "again".
MOVE_CHAT = 2
COMMAND_CHAT = 1
TOKEN = re.compile(r"_[a-z]+_|\d+|[a-z']+|[,.;!?:]")
SQUAD = ("alpha", "bravo", "charlie", "delta")
ARTILLERY = "artillery"
NAMES = {"_alpha_": ("alpha",), "_bravo_": ("bravo",), "_charlie_": ("charlie",), "_delta_": ("delta",), "_squad_": SQUAD,
         "_artillery_": (ARTILLERY,)}
MAX_STEPS = 90                # meters (the battlefield is 80 wide); as in relay/battle.py
MAX_SHOTS = 10
SHOT_SOUNDALIKE = {"laughter": "left", "lifted": "left", "writer": "right", "rider": "right", "dumb": "down"}


def tokens(text):
    t = " " + text.lower().replace("’", "'").replace("-", " ") + " "
    for rx, rep in PHRASES:
        t = rx.sub(rep, t)
    toks = TOKEN.findall(t)
    # Whisper's spellings of a direction said straight after "shoot" ("Shoot laughter."); only there, so a writer
    # mentioned in talk doesn't move the bot
    toks = [SHOT_SOUNDALIKE.get(tok, tok) if i and toks[i - 1] == "_shoot_" else tok for i, tok in enumerate(toks)]

    def heard_one(i):                       # "Right ones." / "Right, wand." is "right one"
        if toks[i] not in ONE_SOUNDALIKE or i == 0:
            return False
        before = toks[i - 2] if toks[i - 1] == "," and i > 1 else toks[i - 1]
        after = toks[i + 1] if i + 1 < len(toks) else None
        return before in DIRS and (after is None or after in SEPARATORS or after in UNITS)
    toks = ["one" if heard_one(i) else tok for i, tok in enumerate(toks)]
    # "twenty five" (or "twenty-five") is one number: 25
    merged = []
    for tok in toks:
        if merged and merged[-1] in TENS and tok in ONES:
            merged[-1] = str(TENS[merged[-1]] + NUMBERS[tok])
        else:
            merged.append(tok)
    toks = merged
    # Whisper's commas that split what belongs together: "Shoot, left!" (the direction goes with "shoot") and
    # "Right, too." (Whisper's "right two": the number goes with the direction)
    def joined(i):
        tok = toks[i]
        if tok not in SEPARATORS or not 0 < i < len(toks) - 1:
            return False
        before, after = toks[i - 1], toks[i + 1]
        then = toks[i + 2] if i + 2 < len(toks) else None
        return ((before == "_shoot_" and after in DIRS) or
                (before in DIRS and after in SOUNDALIKE and (then is None or then in SEPARATORS or then in UNITS)))
    return [tok for i, tok in enumerate(toks) if not joined(i)]


def _count(tok):
    if tok.isdigit():
        return int(tok)
    if tok == "_one_":
        return 1
    return NUMBERS.get(tok)


def _segments(toks):
    """The stretches between separators, each with the separator that ends it ("" for the last)."""
    seg = []
    for t in toks:
        if t in SEPARATORS:
            if seg:
                yield seg, t
            seg = []
        else:
            seg.append(t)
    if seg:
        yield seg, ""


def _known(t):
    return (t in DIRS or t in COMMANDS or t in FILLER or t in SOUNDALIKE or _count(t) is not None
            or (t.startswith("_") and t.endswith("_") and t != "_chat_"))


def _parse_segment(seg, out):
    """Adds the actions of one stretch between separators to out."""
    other = sum(1 for t in seg if not _known(t))
    if other > MOVE_CHAT:                   # "so what I was saying is we go up to the shops": talk
        return
    has_dir = any(t in DIRS for t in seg)
    if other > COMMAND_CHAT:                # a move (or a shot one way) may sit in a few words; "again", "help",
        seg = [t for t in seg if t not in COMMANDS and (t != "_shoot_" or has_dir)]   # a bare "shoot" may not
    shoot_again = "_shoot_" in seg and "_again_" in seg
    if shoot_again:                         # "shoot again": the last shot's way, not the last move once more
        seg = [t for t in seg if t != "_again_"]
    # ("dir", d) | ("count", n) | ("far",) | ("cmd", kind) | ("go",) | ("not",) | ("shoot",) | ("cover",) | ("face",)
    items = []
    for i, t in enumerate(seg):
        prev = seg[i - 1] if i else None
        nxt = seg[i + 1] if i + 1 < len(seg) else None
        if t in DIRS:
            items.append(("dir", DIRS[t]))
        elif t in COMMANDS:
            items.append(("cmd", COMMANDS[t]))
        elif t == "_far_":
            items.append(("far",))
        elif t == "_not_":
            items.append(("not",))
        elif t == "_shoot_":
            items.append(("shoot",))
        elif t == "_cover_":
            items.append(("cover",))
        elif t == "_patrol_":
            items.append(("patrol",))
        elif t == "_face_":
            items.append(("face",))
        elif t in ("go", "move", "walk", "drive", "roll"):
            items.append(("go",))
        elif _count(t) is not None:
            items.append(("count", _count(t)))
        elif t in SOUNDALIKE and prev in DIRS and (nxt is None or nxt in UNITS):
            items.append(("count", SOUNDALIKE[t]))
    # A number or "all the way" goes with a direction. Which one: the way the player says it. If the first of them in
    # this stretch comes before any direction ("three left, two up"), each goes with the direction after it;
    # otherwise ("left three, up two", "up three and right") each goes with the direction before it.
    kinds = [x[0] for x in items]
    if not {"dir", "cmd", "shoot", "cover", "face", "patrol"} & set(kinds) and other:
        return                              # "give me one second", "let me go and see": a number or "go" in talk
    first_mod = next((i for i, k in enumerate(kinds) if k in ("count", "far")), None)
    first_dir = next((i for i, k in enumerate(kinds) if k == "dir"), None)
    prefix = first_mod is not None and (first_dir is None or first_mod < first_dir)
    # moves: moves and shots said in this stretch, which a number can go with ("shoot left twice" is two shots)
    moves, pending = [], []          # pending: modifiers waiting for the next direction
    # shoot (face): "shoot" ("watch") was said, so the next direction is where to fire (look), not to go
    negate = shoot = face = False
    for k, it in enumerate(items):
        if it[0] == "dir":
            if negate:
                negate, pending, shoot, face = False, [], False, False
                continue
            mv = {"kind": "shoot" if shoot else "face" if face else "move", "dir": it[1], "steps": None, "far": False}
            shoot = face = False
            for mod in pending:
                _apply(mv, mod)
            pending = []
            moves.append(mv)
            out.append(mv)
        elif it[0] == "shoot":
            if shoot and not negate:         # "shoot shoot": the first had no direction of its own
                mv = {"kind": "shoot", "dir": "forward", "steps": None, "far": False}
                moves.append(mv)
                out.append(mv)
            shoot = True
        elif it[0] == "not":
            negate = True
        elif it[0] == "face":
            face = True
        elif it[0] == "cover":
            if negate:                       # "don't take cover"
                negate = False
                continue
            pending = []
            out.append({"kind": "cover"})
        elif it[0] == "patrol":
            if negate:                       # "don't patrol"
                negate = False
                continue
            pending = []
            out.append({"kind": "patrol"})
        elif it[0] == "cmd":
            pending = []
            out.append({"kind": it[1]})
        elif it[0] in ("count", "far"):
            later_dir = any(x[0] == "dir" for x in items[k + 1:])
            free_before = moves and moves[-1]["steps"] is None and not moves[-1]["far"] and not pending
            if prefix and later_dir:
                pending.append(it)
            elif free_before:
                _apply(moves[-1], it)
            else:
                pending.append(it)
    if shoot and not negate:                 # "shoot", "shoot three times": no direction said, so straight ahead
        mv = {"kind": "shoot", "dir": "same" if shoot_again else "forward", "steps": None, "far": False}
        for mod in pending:
            _apply(mv, mod)
        pending = []
        moves.append(mv)
        out.append(mv)
    if pending and not moves:
        # a number or "all the way" on its own: the last move said, if it can take it, else the last direction again
        last = next((a for a in reversed(out) if a["kind"] == "move"), None)
        if last and last["steps"] is None and not last["far"]:
            for mod in pending:
                _apply(last, mod)
        else:
            mv = {"kind": "move", "dir": "same", "steps": None, "far": False}
            for mod in pending:
                _apply(mv, mod)
            out.append(mv)
    elif "go" in kinds and not {"dir", "cmd", "shoot", "cover", "face", "patrol"} & set(kinds):
        out.append({"kind": "move", "dir": "forward", "steps": None, "far": False})


def _apply(mv, mod):
    if mod[0] == "count":
        mv["steps"] = max(1, min(MAX_STEPS, mod[1]))
        mv["far"] = False
    elif mod[0] == "far":
        mv["far"] = True
        mv["steps"] = None


SCREEN_DIRS = ("left", "right", "up", "down")
COMPASS = ("north", "east", "south", "west")
MOVE_DIRS = SCREEN_DIRS + COMPASS


def _kept(a):
    """What the game acts on: a move needs a name first, a way (left/right/up/down, or north/east/south/west) and a
    number of meters; a shot, "take cover" or "search and destroy" needs a name first, and "watch" a name and a way
    (or "back"). Everything else ("stop", "new map" ...) is kept, with or without a name, except "again"."""
    if a["kind"] == "move":
        return bool(a.get("who")) and a["dir"] in MOVE_DIRS and a["steps"] is not None
    if a["kind"] in ("shoot", "cover", "patrol"):
        return bool(a.get("who"))
    if a["kind"] == "shell":               # the artillery's target: at least one way (how far may be left to chance)
        return bool(a.get("who")) and bool(a["legs"])
    if a["kind"] == "face":
        return bool(a.get("who")) and a["dir"] in MOVE_DIRS + ("back",)
    return a["kind"] != "again"


def parse(text):
    """What the squad does for what the player said, in order. [] if none.

    A soldier moves only when told by name, then a way (left, right, up or down) and a number of meters: "Alpha,
    right three meters", "Bravo and Charlie, two up", "Squad, down one". A way without a number ("Alpha, right"), a move or a
    shot without a name ("right three", "shoot left"), "all the way", "forward", "turn around", a number alone and
    "again" do nothing: a word said in the room is not enough to send anyone off. Other commands are kept, with "who"
    if a name came first ("Charlie, stop")."""
    return [a for a in parse_words(text) if _kept(a)]


def incomplete(text):
    """True if a move, a shot or "take cover" was said but parse() left it out: no name first, or a move without a
    number. Not "watch north" without a name: "look" and "watch" come up in talk ("did you look up the address?")."""
    return any(a["kind"] in ("move", "shoot", "cover", "shell") and not _kept(a)
               and (a["kind"] != "move" or a["dir"] in MOVE_DIRS)
               for a in parse_words(text))


def named(text):
    """The soldiers named in what was said, in order."""
    out = []
    for t in tokens(text or ""):
        for n in NAMES.get(t, ()):
            if n not in out:
                out.append(n)
    return out


def called(text):
    """The soldiers called with no order yet ("Alpha?", "Bravo and Charlie,", "Delta, come in"), else []. The order
    may come in the next breath, after a pause. Not a call: an order ("Alpha, stop"), or talk that has a name in it
    ("hey Charlie, how was your weekend")."""
    rest = [t for t in tokens(text or "") if t not in SEPARATORS and t not in NAMES and t not in FILLER]
    if len(rest) > 2 or parse_words(text):
        return []
    return named(text)


def parse_words(text):
    """Everything understood in what the player said, in order, before parse() keeps only what the squad does.
    who: the soldiers named before it (None if no name came first)."""
    toks = tokens(text or "")
    words = [t for t in toks if t not in SEPARATORS and t not in NAMES]
    if words and all(w in ("no", "nope", "nah", "wrong", "not", "_not_") for w in words):
        return [{"kind": "stop", "who": named(text) or None}]
    out = []
    talk = False                            # the stretch before had words but no command in it
    who, gathering = None, False            # gathering: names are being said ("Alpha and Bravo, ..."): each adds

    def run(chunk):
        nonlocal gathering
        n = len(out)
        _parse_segment(chunk, out)
        for a in out[n:]:
            a["who"] = list(who) if who else None
        if len(out) > n:
            gathering = False               # a name said after this starts a new group

    for seg, end in _segments(toks):
        if talk and end == "?" and [t for t in seg if t not in FILLER] == ["right"]:
            continue                        # "... the flag, right?": asking someone, not steering
        n, chunk, names = len(out), [], False
        for t in seg:
            if t in NAMES:                  # a name: the commands after it (till another name) are for that soldier
                names = True
                if chunk:
                    run(chunk)
                    chunk = []
                if not gathering:
                    who, gathering = [], True
                who = who + [x for x in NAMES[t] if x not in who]
            else:
                chunk.append(t)
        if chunk:
            run(chunk)
        talk = len(out) == n and not names
    # "stop" said twice in one breath is still one stop; so is "again" said twice
    tidy = []
    for a in out:
        if tidy and a["kind"] in ("stop", "hint", "new", "restart") and tidy[-1] == a:
            continue
        if a.get("who") == [ARTILLERY] and a["kind"] in ("shoot", "move"):
            a = _artillery(a, tidy)
            if a is None:
                continue
        if a["kind"] == "shell":
            pass
        elif a["kind"] == "shoot":          # a number said with a shot is how many shots
            a = {"kind": "shoot", "dir": a["dir"], "shots": min(MAX_SHOTS, a["steps"] or 1), "who": a.get("who")}
        elif a["kind"] == "face":
            a = {"kind": "face", "dir": a["dir"], "who": a.get("who")}
        tidy.append(a)
    return tidy


_AXIS = {"left": "h", "right": "h", "east": "h", "west": "h", "up": "v", "down": "v", "north": "v", "south": "v"}


def _artillery(a, tidy):
    """An order said to the artillery alone. "Shoot 20 east and 10 north" was read as a shot east and a move north:
    together they are its target, a "shell" with a leg each way (the second leg may come after a comma). A leg with no
    number ("shoot east") has "steps": 0: how far is left to chance. Any other move is one square, whatever number was
    said: it moves a square at a time. None: a added a leg to the target before it."""
    way = a["dir"] in MOVE_DIRS
    if a["kind"] == "shoot":
        return {"kind": "shell", "legs": [{"dir": a["dir"], "steps": a["steps"] or 0}] if way else [], "who": a["who"]}
    last = tidy[-1] if tidy else None
    if (way and last and last["kind"] == "shell" and last.get("who") == [ARTILLERY]
            and len(last["legs"]) == 1 and _AXIS[last["legs"][0]["dir"]] != _AXIS[a["dir"]]):
        last["legs"].append({"dir": a["dir"], "steps": a["steps"] or 0})
        return None
    return {**a, "steps": 1, "far": False} if way else a


ARROWS = {"left": "←", "right": "→", "up": "↑", "down": "↓", "forward": "⇡", "back": "⇣", "same": "⟳",
          "north": "N", "east": "E", "south": "S", "west": "W"}


def describe(a):
    """Short text for one action, for logs and tests: "alpha:right3", "squad:stop", "alpha+bravo:shoot-left"."""
    who = a.get("who")
    if who:
        return ("squad" if sorted(who) == sorted(SQUAD) else "+".join(who)) + ":" + _describe(a)
    return _describe(a)


def _describe(a):
    if a["kind"] == "shoot":
        return f"shoot-{a['dir']}" + (str(a["shots"]) if a["shots"] > 1 else "")
    if a["kind"] == "face":
        return f"face-{a['dir']}"
    if a["kind"] == "shell":
        return "shell" + "".join(f"-{g['dir']}{g['steps'] or ''}" for g in a["legs"])
    if a["kind"] != "move":
        return a["kind"]
    d = a["dir"]
    if a["far"]:
        return f"{d}!"
    if a["steps"]:
        return f"{d}{a['steps']}"
    return d
