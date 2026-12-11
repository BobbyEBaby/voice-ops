"""The battle's rules (relay/battle.py), as the match server runs them: python tests\\test_battle.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "relay"))
import battle  # noqa: E402
from battle import Match  # noqa: E402

STEP = 0.05                   # the match server steps the battle 20 times a second


def run(match, secs, t):
    """Steps the match on from time t for secs; returns the new time."""
    for _ in range(round(secs / STEP)):
        t += STEP
        match.step(t)
    return t


def order(match, team, t, *actions, spoken=False, **extra):
    match.obey(team, {"actions": list(actions), "spoken": spoken, **extra}, t)


def at(match, team, name):
    m = match.soldier_of(team, name)
    return (m.x, m.y)


def open_field(match):
    """No cover: shots and moves in the tests go where they're sent."""
    match.field.solid = bytearray(match.field.w * match.field.h)


def both_here(seed=1):
    m = Match(seed)
    m.set_present(0, True, 0.0)
    m.set_present(1, True, 0.0)
    m.new_match(0.0)
    open_field(m)
    return m


class TestField(unittest.TestCase):
    def test_every_open_square_reachable_and_zones_clear(self):
        for seed in range(12):
            f = battle.Field(battle.MAP_W, battle.MAP_H, seed)
            self.assertTrue(f._all_reachable(), seed)
            share = sum(f.solid) / len(f.solid)
            self.assertTrue(0.15 < share < 0.22, (seed, share))
            for x0, y0, x1, y1 in f.lzs:
                for y in range(y0, y1 + 1):
                    for x in range(x0, x1 + 1):
                        self.assertFalse(f.solid[y * f.w + x])

    def test_same_seed_same_field(self):
        a, b = battle.Field(40, 26, 99), battle.Field(40, 26, 99)
        self.assertEqual(a.solid, b.solid)
        self.assertEqual(a.msg(), b.msg())


class TestOrders(unittest.TestCase):
    def test_moves_only_that_players_squad(self):
        m, t = both_here(), 0.0
        start0, start1 = at(m, 0, "alpha"), at(m, 1, "alpha")
        order(m, 1, t, {"kind": "move", "dir": "up", "steps": 3, "who": ["alpha"]})
        t = run(m, 2, t)
        self.assertEqual(at(m, 1, "alpha"), (start1[0], start1[1] - 3))
        self.assertEqual(at(m, 0, "alpha"), start0)
        order(m, 0, t, {"kind": "move", "dir": "right", "steps": 4, "who": ["alpha"]})
        t = run(m, 2, t)
        self.assertEqual(at(m, 0, "alpha"), (start0[0] + 4, start0[1]))

    def test_queue_run_bonk_and_undo(self):
        m, t = both_here(), 0.0
        x, y = at(m, 1, "bravo")             # (38, 12): one square from the right edge
        order(m, 1, t, {"kind": "move", "dir": "right", "steps": 5, "who": ["bravo"]},
              {"kind": "move", "dir": "up", "steps": 2, "who": ["bravo"]})
        t = run(m, 3, t)
        self.assertEqual(at(m, 1, "bravo"), (39, y - 2))         # stopped at the edge (bonk), then up two
        order(m, 1, t, {"kind": "undo", "who": ["bravo"]})
        t = run(m, 2, t)
        self.assertEqual(at(m, 1, "bravo"), (39, y))             # back to where the last move started
        order(m, 0, t, {"kind": "move", "dir": "down", "far": True, "who": ["delta"]})
        t = run(m, 5, t)
        self.assertEqual(at(m, 0, "delta")[1], m.field.h - 1)    # a run: on to the edge

    def test_stop_and_names_in_the_other_squad_do_nothing(self):
        m, t = both_here(), 0.0
        order(m, 0, t, {"kind": "move", "dir": "up", "steps": 9, "who": ["alpha", "bravo", "charlie", "delta"]})
        t = run(m, 0.3, t)
        order(m, 0, t, {"kind": "stop"})
        t = run(m, 2, t)
        self.assertTrue(all(len(s.queue) == 0 and not s.current for s in m.standing(0)))
        self.assertGreater(at(m, 0, "alpha")[1], 12 - 9)
        before = [at(m, 1, n) for n in battle.NAMES]
        order(m, 0, t, {"kind": "move", "dir": "left", "steps": 2, "who": ["zulu"]})
        t = run(m, 1, t)
        self.assertEqual([at(m, 1, n) for n in battle.NAMES], before)

    def test_bad_orders_are_dropped(self):
        m = both_here()
        for junk in [None, "x", {"actions": "move"}, {"actions": [None, 3, {"kind": "explode"}]},
                     {"actions": [{"kind": "move", "dir": "sideways", "steps": 3, "who": ["alpha"]}]},
                     {"actions": [{"kind": "move", "dir": "up", "steps": float("nan"), "who": ["alpha"]}]},
                     {"actions": [{"kind": "shoot", "dir": "up", "shots": 10 ** 9, "who": ["alpha"]}]}]:
            m.obey(0, junk, 0.0)
        self.assertLessEqual(len(m.soldier_of(0, "alpha").shot_queue), 12)
        self.assertEqual(battle.clean_orders([{"kind": "move", "dir": "up", "steps": 99, "who": ["alpha", "x"]}]),
                         [{"kind": "move", "dir": "up", "steps": 40, "who": ["alpha"]}])

    def test_asleep_ignores_spoken_orders_but_not_keys(self):
        m, t = both_here(), 0.0
        order(m, 0, t, {"kind": "sleep"}, spoken=True)
        start = at(m, 0, "alpha")
        order(m, 0, t, {"kind": "move", "dir": "up", "steps": 2, "who": ["alpha"]}, spoken=True)
        t = run(m, 1, t)
        self.assertEqual(at(m, 0, "alpha"), start)
        order(m, 0, t, {"kind": "move", "dir": "up", "steps": 2, "who": ["alpha"]})        # a key
        t = run(m, 1, t)
        self.assertEqual(at(m, 0, "alpha"), (start[0], start[1] - 2))
        order(m, 0, t, {"kind": "wake"}, spoken=True)
        self.assertFalse(m.asleep[0])

    def test_a_name_alone_and_a_word_or_two(self):
        m, t = both_here(), 0.0
        m.obey(1, {"actions": [], "called": ["charlie"], "spoken": True, "words": 1}, t)
        self.assertEqual(m.focus[1].name, "charlie")
        self.assertEqual(m.soldier_of(1, "charlie").bubble[0], "Go ahead.")
        m.obey(1, {"actions": [], "incomplete": True, "named": ["bravo"], "spoken": True, "words": 2}, t)
        self.assertEqual(m.soldier_of(1, "bravo").bubble[0], "How many meters?")
        m.voice_at[0] = -100
        m.obey(0, {"actions": [], "spoken": True, "words": 2, "quiet": True}, t)
        self.assertIn(m.key_soldier(0).bubble[0], battle.LINES["huh"])


def said(match, team):
    """The lines a player's squad said since the last look: (name, text), in order."""
    return [(e["name"], battle.LINES[e["kind"]][e["i"]]) for e in match.state_for(team)["ev"] if e["k"] == "say"]


class TestAnswers(unittest.TestCase):
    def test_a_soldier_answers_its_order_with_the_squares(self):
        m, t = both_here(), 0.0
        said(m, 0), said(m, 1)                               # their "hello"s
        order(m, 0, t, {"kind": "move", "dir": "up", "steps": 2, "who": ["alpha"]}, spoken=True, words=3)
        self.assertEqual(said(m, 0), [("alpha", "Roger, moving two meters.")])
        self.assertEqual(m.soldier_of(0, "alpha").bubble[0], "Roger, moving two meters.")
        self.assertEqual(said(m, 1), [])                     # in its own player's voice only (the bubble both see)
        t = run(m, 2, t)
        order(m, 0, t, {"kind": "move", "dir": "up", "steps": 25, "who": ["bravo"]}, words=4)    # typed
        order(m, 0, t + 3, {"kind": "shoot", "dir": "left", "who": ["charlie"]}, spoken=True, words=3)
        order(m, 0, t + 6, {"kind": "move", "dir": "down", "far": True, "who": ["delta"]}, spoken=True, words=5)
        order(m, 0, t + 9, {"kind": "move", "dir": "left", "steps": 1, "who": ["alpha"]},
              {"kind": "move", "dir": "up", "steps": 1, "who": ["alpha"]}, spoken=True, words=6)
        got = said(m, 0)
        self.assertEqual([n for n, _ in got], ["bravo", "charlie", "delta", "alpha"])
        self.assertIn(got[0][1], battle.LINES["ack_go"])          # more squares than it has a line for
        self.assertIn(got[1][1], battle.LINES["ack_fire"])
        self.assertIn(got[2][1], battle.LINES["ack_go"])          # all the way
        self.assertIn(got[3][1], battle.LINES["ack_go"])          # two moves at once

    def test_a_group_answers_one_after_another(self):
        m, t = both_here(), 0.0
        said(m, 1)
        order(m, 1, t, {"kind": "move", "dir": "left", "steps": 3, "who": ["bravo", "alpha", "charlie", "delta"]},
              spoken=True, words=3)
        got = said(m, 1)
        self.assertEqual(got, [("bravo", "Roger, moving three meters.")])      # the first named, at once
        for _ in range(3):
            t = run(m, 2, t)
            got += said(m, 1)
        self.assertEqual([n for n, _ in got], ["bravo", "alpha", "charlie", "delta"])
        self.assertTrue(all(text in battle.LINES["ack_copy"] for _, text in got[1:]))
        order(m, 1, t, {"kind": "stop"}, spoken=True, words=1)              # "stop": the whole squad answers
        t = run(m, 6, t)
        got = said(m, 1)
        self.assertEqual(len(got), 4)
        self.assertIn(got[0][1], battle.LINES["ack_stop"])

    def test_keys_get_no_answer_nor_does_a_soldier_down(self):
        m, t = both_here(), 0.0
        said(m, 0)
        order(m, 0, t, {"kind": "move", "dir": "up", "steps": 1, "who": ["alpha"]})          # a key: no words
        self.assertEqual(said(m, 0), [])
        order(m, 0, t, {"kind": "move", "dir": "up", "steps": 2, "who": ["alpha", "bravo"]}, spoken=True, words=4)
        m.kill(m.soldier_of(0, "bravo"), m.soldier_of(1, "alpha"))       # hit before its turn to answer
        t = run(m, 3, t)
        self.assertEqual([n for n, text in said(m, 0) if text.startswith(("Roger,", "Copy", "On it", "Wilco"))],
                         ["alpha"])


class TestFight(unittest.TestCase):
    def test_a_shot_passes_its_own_squad_and_takes_one_out(self):
        m, t = both_here(), 0.0
        # Orange's Alpha (1, 12) fires right along row 12: through Orange's Bravo (2, 12), into Blue's Alpha (37, 12)
        order(m, 0, t, {"kind": "shoot", "dir": "right", "who": ["alpha"]})
        t = run(m, 3, t)
        self.assertFalse(m.soldier_of(0, "bravo").down)
        self.assertTrue(m.soldier_of(1, "alpha").down)
        self.assertFalse(m.soldier_of(1, "bravo").down)          # one shot, one soldier
        self.assertFalse(m.over)
        # the downed soldier's player heard about it; the shooter's didn't get that banner
        ev1 = m.state_for(1)["ev"]
        ev0 = m.state_for(0)["ev"]
        self.assertIn({"k": "down", "name": "alpha", "left": 3}, ev1)
        self.assertFalse(any(e["k"] == "down" for e in ev0))

    def test_a_squad_down_ends_the_round_and_the_next_one_starts(self):
        m, t = both_here(), 0.0
        by = m.soldier_of(0, "alpha")
        for s in list(m.standing(1)):
            m.kill(s, by)
        self.assertTrue(m.over)
        self.assertEqual((m.winner, m.score), (0, [1, 0]))
        order(m, 1, t, {"kind": "move", "dir": "up", "steps": 2, "who": ["alpha"]})     # nothing moves now
        t = run(m, battle.NEXT_ROUND_AFTER + 0.2, t)
        self.assertFalse(m.over)
        self.assertEqual((m.round, m.score), (2, [1, 0]))
        self.assertEqual(len(m.standing(1)), 4)

    def test_next_round_mid_round_only_when_practising_alone(self):
        m, t = both_here(), 0.0
        order(m, 0, t, {"kind": "new"})
        self.assertEqual(m.round, 1)
        self.assertIn({"k": "note", "text": "Finish the round first"}, m.state_for(0)["ev"])
        m.set_present(1, False, t)
        order(m, 0, t, {"kind": "new"}, spoken=True)              # said, not keyed: still no
        self.assertEqual(m.round, 1)
        order(m, 0, t, {"kind": "new"})
        self.assertEqual(m.round, 2)

    def test_each_player_sees_only_their_own_squads_orders(self):
        m, t = both_here(), 0.0
        order(m, 0, t, {"kind": "move", "dir": "up", "steps": 3, "who": ["alpha"]})
        order(m, 1, t, {"kind": "move", "dir": "down", "steps": 3, "who": ["delta"]})
        t = run(m, 0.1, t)
        for team in (0, 1):
            st = m.state_for(team)
            for row in st["sq"]:
                if row[0] == team:
                    self.assertIsInstance(row[11], dict)
                else:
                    self.assertEqual(row[11], 0)


def alone(seed=1, bare=False, level=1):
    """Orange's player by themself, having chosen 1 player: the computer commands Blue (at this level, from the start
    of a fresh round)."""
    m = Match(seed)
    m.set_present(0, True, 0.0)
    order(m, 0, 0.0, {"kind": "bots", "on": True})
    if level != 1:
        m.level = level
        m.setup_round(m.seed)
        m.round = 1
    if bare:
        open_field(m)
    return m


def play_out(m, t, limit=300):
    """Steps the match till its round is over (or limit seconds have gone); returns the time."""
    end = t + limit
    while not m.over and t < end:
        t = run(m, STEP, t)
    return t


class TestComputer(unittest.TestCase):
    def test_one_player_puts_the_computer_in_command_of_blue(self):
        m = Match(1)
        m.set_present(0, True, 0.0)
        self.assertEqual(m.state_for(0)["bots"], [False, False])
        t = run(m, 20, 0.0)
        self.assertEqual([at(m, 1, n) for n in battle.NAMES], [at(Match(1), 1, n) for n in battle.NAMES])   # it stands
        m.score = [2, 1]
        order(m, 0, t, {"kind": "bots", "on": True})
        st = m.state_for(0)
        self.assertEqual((st["bots"], st["round"], st["score"]), ([False, True], 1, [0, 0]))   # ... and a new match

    def test_its_soldiers_set_off_toward_the_players_after_a_moment(self):
        m = alone()
        start = [at(m, 1, n) for n in battle.NAMES]
        slow = battle.bot_level(1)["slow"]
        t = run(m, battle.BOT_START[0] * slow - 0.2, 0.0)
        self.assertEqual([at(m, 1, n) for n in battle.NAMES], start)
        t = run(m, 40, t)
        now = [at(m, 1, n) for n in battle.NAMES]
        self.assertTrue(all(a != b for a, b in zip(start, now)))
        ox = m.soldier_of(0, "alpha").x
        self.assertTrue(any(abs(a[0] - ox) < abs(b[0] - ox) for a, b in zip(now, start)))      # nearer Orange
        self.assertTrue(all(not m.field.solid[y * m.field.w + x] for x, y in now))

    def test_it_fires_at_a_soldier_in_its_line_of_fire_after_taking_aim(self):
        m = alone(bare=True, level=4)                     # no cover: the squads start in each other's rows
        blue, slow = m.soldier_of(1, "alpha"), battle.bot_level(4)["slow"]
        self.assertEqual(m.line_of_fire(blue, m.standing(0)), "left")
        t = run(m, (battle.BOT_START[0] + battle.BOT_AIM[0]) * slow - 0.2, 0.0)
        self.assertEqual((m.bolts, len(m.standing(0))), ([], 4))
        t = play_out(m, t)
        self.assertEqual((len(m.standing(0)), m.score, m.winner), (0, [0, 1], 1))    # nobody moved out of the way
        self.assertLess(t, (battle.BOT_START[1] + 3 * battle.BOT_AIM[1]) * slow + 2)

    def test_cover_between_them_is_no_line_of_fire(self):
        m = alone(bare=True)
        blue, f = m.soldier_of(1, "alpha"), m.field
        f.solid[blue.y * f.w + 20] = 1
        self.assertIsNone(m.line_of_fire(blue, [m.soldier_of(0, "alpha"), m.soldier_of(0, "bravo")]))
        self.assertEqual(m.line_of_fire(m.soldier_of(1, "charlie"), m.standing(0)), "left")

    def test_a_player_can_beat_it(self):
        m = alone(bare=True)
        order(m, 0, 0.0, {"kind": "shoot", "dir": "right", "shots": 2, "who": ["alpha", "charlie"]})    # two in each row
        t = run(m, 4, 0.0)
        self.assertEqual((len(m.standing(1)), m.score), (0, [1, 0]))

    def test_a_player_who_joins_takes_the_squad_over(self):
        m = alone()
        m.set_present(1, True, 1.0)
        self.assertEqual(m.bots, [False, False])
        order(m, 0, 1.0, {"kind": "bots", "on": True})
        self.assertEqual(m.bots, [False, False])
        self.assertIn("The other player is here", [e.get("text") for e in m.state_for(0)["ev"]])

    def test_each_round_the_player_wins_is_a_level_up(self):
        m = alone(bare=True)
        self.assertEqual(m.state_for(0)["level"], 1)
        order(m, 0, 0.0, {"kind": "shoot", "dir": "right", "shots": 2, "who": ["alpha", "charlie"]})
        t = play_out(m, 0.0)
        self.assertEqual((m.winner, m.level), (0, 2))
        t = run(m, battle.NEXT_ROUND_AFTER + 0.2, t)      # the next round, at level 2
        self.assertEqual((m.round, m.state_for(0)["level"]), (2, 2))
        t = play_out(m, t)                                # the player does nothing: the computer wins it
        self.assertEqual((m.winner, m.level, m.score), (1, 2, [1, 1]))                # ... and it's played again at 2
        m.level = battle.LEVEL_MAX
        t = run(m, battle.NEXT_ROUND_AFTER + 0.2, t)
        open_field(m)
        order(m, 0, t, {"kind": "shoot", "dir": "right", "shots": 2, "who": ["alpha", "charlie"]})
        t = play_out(m, t)
        self.assertEqual((m.winner, m.level), (0, battle.LEVEL_MAX))                  # no level past the last
        order(m, 0, t, {"kind": "bots", "on": False})
        order(m, 0, t, {"kind": "bots", "on": True})
        self.assertEqual(m.level, 1)                      # a new match starts at level 1

    def test_no_levels_between_two_players(self):
        m = both_here()
        order(m, 0, 0.0, {"kind": "shoot", "dir": "right", "shots": 2, "who": ["alpha", "charlie"]})
        play_out(m, 0.0)
        self.assertEqual((m.winner, m.level), (0, 1))
        self.assertEqual(m.pace(m.soldier_of(1, "alpha")), battle.SPEEDS[m.speed])

    def test_level_1_is_at_half_the_pace_of_level_3_and_simpler(self):
        one, three = battle.bot_level(1), battle.bot_level(3)
        self.assertEqual((one["slow"], three["slow"]), (2.0, 1.0))
        self.assertEqual((one["flank"], three["flank"], one["stray"] > 0, three["stray"]), (False, True, True, 0.0))
        self.assertLess(one["sees"], three["sees"])
        slows = [battle.bot_level(n)["slow"] for n in range(1, battle.LEVEL_MAX + 1)]
        self.assertEqual(slows, sorted(slows, reverse=True))                           # quicker at every level
        self.assertEqual(len(set(slows)), battle.LEVEL_MAX)
        m = alone(bare=True)
        blue = m.soldier_of(1, "alpha")
        self.assertEqual(m.pace(blue), battle.SPEEDS[m.speed] / 2)                     # its soldiers walk at half speed
        self.assertEqual(m.pace(m.soldier_of(0, "alpha")), battle.SPEEDS[m.speed])    # the player's as ever
        self.assertIsNone(m.line_of_fire(blue, m.standing(0), one["sees"]))            # too far off for it to notice
        m.level = battle.LEVEL_MAX
        self.assertEqual(m.pace(blue), battle.SPEEDS[m.speed])                         # never faster than a player's

    def test_a_higher_level_wins_sooner(self):
        def took(level):                                  # against a squad that never moves, on the same battlefields
            total = 0.0
            for seed in (1, 2, 3):
                m = alone(seed, level=level)
                total += play_out(m, 0.0)
                self.assertEqual(m.winner, 1)
            return total
        a, b, c = took(1), took(3), took(6)
        self.assertGreater(a, b * 1.5)
        self.assertGreater(b, c * 1.2)

    def test_switched_off_the_squad_stands_again(self):
        m = alone()
        t = run(m, 10, 0.0)
        order(m, 0, t, {"kind": "bots", "on": False})
        self.assertEqual(m.bots, [False, False])
        start = [at(m, 1, n) for n in battle.NAMES]
        run(m, 10, t)
        self.assertEqual([at(m, 1, n) for n in battle.NAMES], start)


def room(players=2, seed=1):
    """A match server's match, in its lobby, with this many players there."""
    m = Match(seed, seats=battle.MAX_SQUADS, lobby=True)
    for t in range(players):
        m.set_present(t, True, 0.0)
    return m


def bare(match):
    """No cover (the corners round a cross stay as they are)."""
    f = match.field
    f.solid = bytearray(f.w * f.h)
    for x0, y0, x1, y1 in f.void:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                f.solid[y * f.w + x] = 1


def started(players, mode="ffa", seed=1):
    """A match server's match with this many players, all ready, started by the host; no cover."""
    m = room(players, seed)
    for t in range(1, players):
        order(m, t, 0.0, {"kind": "ready", "on": True})
    order(m, 0, 0.0, {"kind": "mode", "mode": mode})
    order(m, 0, 0.0, {"kind": "start"})
    bare(m)
    return m


def notes(match, team):
    return [e.get("text") for e in match.outbox[team] if e.get("k") == "note"]


def put(match, team, name, x, y):
    s = match.soldier_of(team, name)
    s.x, s.y, s.rx, s.ry = x, y, float(x), float(y)
    return s


class TestCross(unittest.TestCase):
    def test_a_cross_with_a_zone_at_the_end_of_each_arm(self):
        n, a = battle.CROSS, battle.CROSS_ARM // 2
        for seed in range(6):
            f = battle.Field(n, n, seed, 4)
            self.assertTrue(f._all_reachable(), seed)
            self.assertEqual(len(f.void), 4)
            for x, y in ((0, 0), (n - 1, 0), (0, n - 1), (n - 1, n - 1), (n // 2 - a - 1, n // 2 - a - 1)):
                self.assertTrue(f.solid[y * n + x], (seed, x, y))            # the corners are not ground
            ground = n * n - sum((x1 - x0 + 1) * (y1 - y0 + 1) for x0, y0, x1, y1 in f.void)
            self.assertEqual(ground, 2 * n * 2 * a - (2 * a) ** 2)
            cover = sum(len(c["cells"]) for c in f.cover)
            self.assertTrue(0.13 < cover / ground < 0.22, (seed, cover / ground))
            self.assertEqual(f.facings, ["right", "left", "down", "up"])
            self.assertEqual(len(f.starts), 4)
            for x0, y0, x1, y1 in f.lzs:
                for y in range(y0, y1 + 1):
                    for x in range(x0, x1 + 1):
                        self.assertTrue(f.inside(x, y) and not f.solid[y * n + x], (seed, x, y))
            for m in f.marks:
                self.assertFalse(f.solid[int(min(n - 1, m["y"])) * n + int(min(n - 1, m["x"]))] and any(
                    x0 <= m["x"] <= x1 and y0 <= m["y"] <= y1 for x0, y0, x1, y1 in f.void))

    def test_two_squads_keep_the_plain_battlefield(self):
        f = battle.Field(battle.MAP_W, battle.MAP_H, 7)
        self.assertEqual((f.void, len(f.starts), f.facings), ([], 2, ["right", "left"]))
        self.assertEqual(f.msg()["void"], [])


class TestLobby(unittest.TestCase):
    def test_nothing_moves_in_the_lobby_and_the_host_starts_it_when_all_are_ready(self):
        m = room(2)
        st = m.state_for(1)
        self.assertEqual((st["lobby"], st["ready"], st["present"]), (True, [False] * 4, [True, True, False, False]))
        order(m, 0, 0.0, {"kind": "move", "dir": "right", "steps": 3, "who": ["alpha"]})
        t = run(m, 2, 0.0)
        self.assertEqual(at(m, 0, "alpha"), at(Match(1), 0, "alpha"))
        order(m, 0, t, {"kind": "start"})
        self.assertTrue(m.lobby)
        self.assertIn("Not everyone is ready yet", notes(m, 0))
        order(m, 1, t, {"kind": "start"})                          # only the host starts it
        order(m, 1, t, {"kind": "mode", "mode": "2v2"})            # ... and picks the game
        self.assertEqual((m.lobby, m.mode), (True, "ffa"))
        order(m, 1, t, {"kind": "ready", "on": True})
        self.assertEqual(m.state_for(0)["ready"], [False, True, False, False])
        order(m, 0, t, {"kind": "start"})
        st = m.state_for(0)
        self.assertEqual((st["lobby"], st["active"], st["round"], st["score"]), (False, [0, 1], 1, [0, 0, 0, 0]))
        self.assertEqual((m.field.w, m.field.h), (battle.MAP_W, battle.MAP_H))     # two players: the game as it was
        self.assertEqual(m.field_msg()["teams"], [0, 1])
        order(m, 0, t, {"kind": "move", "dir": "right", "steps": 3, "who": ["alpha"]})
        bare(m)
        run(m, 2, t)
        self.assertEqual(at(m, 0, "alpha")[0], at(Match(1), 0, "alpha")[0] + 3)

    def test_nobody_to_play_with_is_no_start(self):
        m = room(1)
        order(m, 0, 0.0, {"kind": "start"})
        self.assertTrue(m.lobby)
        self.assertIn("Nobody has joined yet", notes(m, 0))

    def test_a_player_who_leaves_the_lobby_is_not_ready_when_back(self):
        m = room(3)
        order(m, 2, 0.0, {"kind": "ready", "on": True})
        m.set_present(2, False, 1.0)
        m.set_present(2, True, 2.0)
        self.assertEqual(m.ready, [False] * 4)

    def test_the_host_takes_it_back_to_the_lobby(self):
        m = started(3)
        order(m, 1, 1.0, {"kind": "lobby"})
        self.assertFalse(m.lobby)
        order(m, 0, 1.0, {"kind": "lobby"})
        st = m.state_for(0)
        self.assertEqual((st["lobby"], st["ready"], st["active"], st["score"]), (True, [False] * 4, [0, 1], [0] * 4))

    def test_one_player_against_the_computer_skips_the_lobby(self):
        m = room(1)
        order(m, 0, 0.0, {"kind": "bots", "on": True})
        self.assertEqual((m.lobby, m.bots, m.active), (False, [False, True, False, False], [0, 1]))
        start = [at(m, 1, n) for n in battle.NAMES]
        run(m, 40, 0.0)
        self.assertNotEqual([at(m, 1, n) for n in battle.NAMES], start)
        order(m, 0, 41.0, {"kind": "bots", "on": False})           # Multiplayer chosen instead: its lobby
        self.assertEqual((m.lobby, m.bots), (True, [False] * 4))

    def test_a_plain_match_has_no_lobby(self):
        m = both_here()
        order(m, 0, 0.0, {"kind": "lobby"})
        order(m, 0, 0.0, {"kind": "start"})
        st = m.state_for(0)
        self.assertEqual((st["lobby"], st["score"], st["present"]), (False, [0, 0], [True, True]))


class TestThreeAndFour(unittest.TestCase):
    def test_three_players_land_on_a_cross(self):
        m = started(3)
        self.assertEqual((m.field.w, m.field.h, m.active), (battle.CROSS, battle.CROSS, [0, 1, 2]))
        self.assertEqual(len(m.squad), 12)
        self.assertEqual(m.field_msg()["teams"], [0, 1, 2])
        green = m.soldier_of(2, "alpha")
        self.assertEqual((green.facing, green.y < 3, abs(green.x - battle.CROSS // 2) < 2), ("down", True, True))
        self.assertIsNone(m.soldier_of(3, "alpha"))
        self.assertEqual(len(m.state_for(2)["sq"]), 12)
        self.assertTrue(all(row[11] for row in m.state_for(2)["sq"] if row[0] == 2))      # its own squad's orders
        self.assertFalse(any(row[11] for row in m.state_for(2)["sq"] if row[0] != 2))

    def test_each_player_moves_only_their_own_squad(self):
        m = started(4)
        order(m, 3, 0.0, {"kind": "move", "dir": "up", "steps": 4, "who": ["alpha"]})
        before = {(s.team, s.name): (s.x, s.y) for s in m.squad}
        run(m, 3, 0.0)
        moved = [k for k, v in before.items() if (m.soldier_of(*k).x, m.soldier_of(*k).y) != v]
        self.assertEqual(moved, [(3, "alpha")])
        self.assertEqual(at(m, 3, "alpha")[1], before[(3, "alpha")][1] - 4)

    def test_free_for_all_goes_to_the_last_squad_standing(self):
        m = started(3)
        orange = m.soldier_of(0, "alpha")
        for s in list(m.standing(1)):
            m.kill(s, orange)
        self.assertFalse(m.over)                                    # Green still stands
        for s in list(m.standing(2)):
            m.kill(s, orange)
        st = m.state_for(1)
        self.assertEqual((st["over"], st["winner"], st["winners"], st["score"]), (True, 0, [0], [1, 0, 0, 0]))

    def test_a_shot_hits_any_other_squad_in_a_free_for_all(self):
        m = started(3)
        y = battle.CROSS // 2 + 3
        put(m, 0, "alpha", 10, y)
        put(m, 2, "alpha", 14, y)
        order(m, 0, 0.0, {"kind": "shoot", "dir": "right", "shots": 1, "who": ["alpha"]})
        run(m, 1, 0.0)
        self.assertTrue(m.soldier_of(2, "alpha").down)

    def test_two_against_two_needs_four_players(self):
        m = room(3)
        for t in (1, 2):
            order(m, t, 0.0, {"kind": "ready", "on": True})
        order(m, 0, 0.0, {"kind": "mode", "mode": "2v2"})
        order(m, 0, 0.0, {"kind": "start"})
        self.assertTrue(m.lobby)
        self.assertIn("2 v 2 needs four players", notes(m, 0))

    def test_two_against_two(self):
        m = started(4, "2v2")
        self.assertEqual((m.side, m.active, m.state_for(0)["mode"]), ([0, 1, 0, 1], [0, 1, 2, 3], "2v2"))
        y = battle.CROSS // 2 + 3
        put(m, 0, "alpha", 10, y)
        green, blue = put(m, 2, "alpha", 12, y), put(m, 1, "alpha", 14, y)
        order(m, 0, 0.0, {"kind": "shoot", "dir": "right", "shots": 1, "who": ["alpha"]})
        run(m, 1, 0.0)
        self.assertEqual((green.down, blue.down), (False, True))    # through its own side, into the other
        for s in list(m.standing(1)) + list(m.standing(3)):
            m.kill(s, green)
        self.assertEqual((m.over, m.winners, m.score), (True, [0, 2], [1, 0, 1, 0]))

    def test_a_side_with_one_squad_left_fights_on(self):
        m = started(4, "2v2")
        blue = m.soldier_of(1, "alpha")
        for s in list(m.standing(0)):
            m.kill(s, blue)
        self.assertFalse(m.over)                                    # Green is still up for that side
        for s in list(m.standing(2)):
            m.kill(s, blue)
        self.assertEqual((m.over, m.winners), (True, [1, 3]))

    def test_the_next_round_is_on_a_cross_again_with_the_same_squads(self):
        m = started(3)
        orange = m.soldier_of(0, "alpha")
        for t in (1, 2):
            for s in list(m.standing(t)):
                m.kill(s, orange)
        run(m, battle.NEXT_ROUND_AFTER + 0.3, 0.0)
        self.assertEqual((m.over, m.round, m.active, m.field.w, len(m.squad)), (False, 2, [0, 1, 2], battle.CROSS, 12))


if __name__ == "__main__":
    unittest.main(verbosity=1)
