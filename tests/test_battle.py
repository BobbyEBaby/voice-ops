"""The battle's rules (relay/battle.py), as the match server runs them: python tests\\test_battle.py"""
import math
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


TEST_GROUND = (40, 26)       # the battlefield most tests play on (smaller than the game's): the places in them are on it


def both_here(seed=1, plan=False, auto=False):
    """Both players in a match, on a battlefield (TEST_GROUND) with no cover; past the time to give orders unless plan.
    Soldiers fire and take cover by themselves only if auto (most tests try one thing at a time)."""
    m = Match(seed, size=TEST_GROUND, artillery=False)
    m.auto = auto
    m.set_present(0, True, 0.0)
    m.set_present(1, True, 0.0)
    m.new_match(0.0)
    open_field(m)
    if not plan:
        m.end_plan()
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
                         [{"kind": "move", "dir": "up", "steps": battle.MAX_STEPS, "who": ["alpha"]}])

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


def wall(match, *cells):
    for x, y in cells:
        match.field.solid[y * match.field.w + x] = 1


def next_to_cover(match, x, y):
    f = match.field
    return any(f.inside(x + battle.DX[d], y + battle.DY[d]) and f.solid[(y + battle.DY[d]) * f.w + x + battle.DX[d]]
               for d in battle.DIR_NAMES)


class TestCover(unittest.TestCase):
    # Orange's Alpha starts at (1, 12), Bravo (2, 12), Charlie (1, 13), Delta (2, 13); Blue's on the right, x 37-38
    def test_compass_ways_are_fixed(self):
        m, t = both_here(), 0.0
        x, y = at(m, 0, "alpha")
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 3, "who": ["alpha"]},
              {"kind": "move", "dir": "south", "steps": 2, "who": ["alpha"]})
        t = run(m, 3, t)
        self.assertEqual(at(m, 0, "alpha"), (x + 3, y + 2))
        self.assertEqual(battle.clean_orders([{"kind": "cover", "who": ["alpha"]}, {"kind": "move", "dir": "west"}]),
                         [{"kind": "cover", "who": ["alpha"]}, {"kind": "move", "dir": "west"}])

    def test_east_ten_then_the_cover_there_on_the_side_facing_them(self):
        m, t = both_here(), 0.0
        wall(m, (14, 12))
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 10, "who": ["alpha"]}, {"kind": "cover", "who": ["alpha"]})
        t = run(m, 5, t)
        self.assertEqual(at(m, 0, "alpha"), (13, 12))       # (11, 12), then 2 on: the wall between it and Blue

    def test_cover_toward_them_is_worth_a_few_meters(self):
        row = [(x, 11) for x in range(6, 14)]                # (10, 12) has cover, but on its north side
        m, t = both_here(), 0.0
        wall(m, *row, (14, 12))
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 9, "who": ["alpha"]}, {"kind": "cover", "who": ["alpha"]})
        t = run(m, 5, t)
        self.assertEqual(at(m, 0, "alpha"), (13, 12))       # 3 meters on, the wall between it and Blue
        m, t = both_here(), 0.0
        wall(m, *row, (17, 12))
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 9, "who": ["alpha"]}, {"kind": "cover", "who": ["alpha"]})
        t = run(m, 5, t)
        self.assertEqual(at(m, 0, "alpha"), (10, 12))       # 6 meters on is too far: it stays by the cover it has

    def test_the_way_to_cover_and_undo(self):
        m, t = both_here(), 0.0
        wall(m, *[(7, y) for y in range(9, 17)])             # a wall facing Blue
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 3, "who": ["alpha"]})   # to (4, 12)
        t = run(m, 2, t)
        order(m, 0, t, {"kind": "cover", "who": ["alpha"]})
        a = m.soldier_of(0, "alpha")
        for _ in range(40):
            t = run(m, 0.05, t)
            self.assertFalse(m.field.solid[a.y * m.field.w + a.x])
        self.assertEqual(at(m, 0, "alpha"), (6, 12))
        order(m, 0, t, {"kind": "undo", "who": ["alpha"]})
        t = run(m, 2, t)
        self.assertEqual(at(m, 0, "alpha"), (4, 12))        # back to where taking cover started

    def test_squad_take_cover_each_its_own_square(self):
        m, t = both_here(), 0.0
        wall(m, *[(5, y) for y in range(10, 16)])
        order(m, 0, t, {"kind": "cover", "who": ["alpha", "bravo", "charlie", "delta"]}, spoken=True, words=3)
        self.assertIn(m.soldier_of(0, "alpha").bubble[0], battle.LINES["ack_cover"])
        t = run(m, 4, t)
        spots = [at(m, 0, n) for n in ("alpha", "bravo", "charlie", "delta")]
        self.assertEqual(len(set(spots)), 4)
        for x, y in spots:
            self.assertEqual(x, 4)                           # behind the wall, facing Blue

    def test_no_cover_in_reach(self):
        m, t = both_here(), 0.0
        start = at(m, 0, "charlie")
        order(m, 0, t, {"kind": "cover", "who": ["charlie"]})
        t = run(m, 1, t)
        self.assertEqual(at(m, 0, "charlie"), start)
        self.assertEqual(m.soldier_of(0, "charlie").bubble[0], "No cover near here!")

    def test_on_a_real_battlefield_cover_is_always_near(self):
        for seed in range(6):
            m, t = Match(seed, artillery=False), 0.0
            m.set_present(0, True, 0.0)
            m.new_match(0.0)
            m.end_plan()
            order(m, 0, t, {"kind": "move", "dir": "east", "steps": 12, "who": ["alpha", "bravo", "charlie", "delta"]},
                  {"kind": "cover", "who": ["alpha", "bravo", "charlie", "delta"]})
            t = run(m, 12, t)
            spots = [at(m, 0, n) for n in ("alpha", "bravo", "charlie", "delta")]
            self.assertEqual(len(set(spots)), 4, seed)
            for x, y in spots:
                self.assertTrue(next_to_cover(m, x, y), (seed, x, y))

    def test_the_real_battlefield_and_a_move_right_across_it(self):
        m, t = Match(4, artillery=False), 0.0
        m.set_present(0, True, 0.0)
        m.new_match(0.0)
        m.end_plan()
        f = m.field
        self.assertEqual((f.w, f.h), (battle.MAP_W, battle.MAP_H))
        my = f.h // 2
        self.assertEqual(at(m, 0, "alpha"), (1, my - 1))                 # Orange in the middle of the left edge
        self.assertEqual(m.soldier_of(1, "delta").x, f.w - 2)          # Blue in the middle of the right
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 99, "who": ["charlie"]})
        t = run(m, 25, t)
        self.assertGreaterEqual(at(m, 0, "charlie")[0], f.w - 4)       # 60 meters east: to the far side, round the cover


class TestFindingTheWay(unittest.TestCase):
    # Orange's Alpha starts at (1, 12)
    def test_a_move_goes_round_whatever_is_in_the_way(self):
        m, t = both_here(), 0.0
        wall(m, *[(5, y) for y in range(9, 16)])             # a wall across its row, 4 meters on
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 8, "who": ["alpha"]})
        t = run(m, 8, t)
        self.assertEqual(at(m, 0, "alpha"), (9, 12))         # round the wall, on to 8 meters east
        self.assertNotIn("bonk", [e.get("n") for e in m.state_for(0)["ev"] if e["k"] == "sfx"])

    def test_sent_into_cover_it_stops_at_the_nearest_open_square(self):
        m, t = both_here(), 0.0
        wall(m, *[(x, y) for x in (9, 10) for y in (11, 12, 13)])   # a building on the square it's sent to
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 8, "who": ["alpha"]})
        t = run(m, 5, t)
        self.assertEqual(at(m, 0, "alpha"), (8, 12))

    def test_round_the_wall_then_the_cover_there(self):
        m, t = both_here(), 0.0
        wall(m, *[(5, y) for y in range(9, 16)], (11, 12))
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 8, "who": ["alpha"]}, {"kind": "cover", "who": ["alpha"]})
        t = run(m, 10, t)
        self.assertEqual(at(m, 0, "alpha"), (10, 12))        # past the wall to (9, 12), then the crate toward Blue

    def test_walled_in_it_says_so(self):
        m, t = both_here(), 0.0
        wall(m, (2, 11), (2, 12), (2, 13), (1, 11), (1, 13), (0, 11), (0, 12), (0, 13))
        m.soldier_of(0, "charlie").x, m.soldier_of(0, "bravo").x = 30, 30   # (out of its pen)
        m.state_for(0)                                        # (the events so far)
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 5, "who": ["alpha"]})
        t = run(m, 1, t)
        self.assertEqual(at(m, 0, "alpha"), (1, 12))
        self.assertIn("bonk", [e.get("n") for e in m.state_for(0)["ev"] if e["k"] == "sfx"])

    def test_a_run_still_stops_at_the_first_thing_in_the_way(self):
        m, t = both_here(), 0.0
        wall(m, *[(5, y) for y in range(9, 16)])
        order(m, 0, t, {"kind": "move", "dir": "east", "far": True, "who": ["alpha"]})
        t = run(m, 5, t)
        self.assertEqual(at(m, 0, "alpha"), (4, 12))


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
        blue = m.soldier_of(1, "alpha")
        self.assertEqual((blue.hp, blue.down), (battle.HITPOINTS - 1, False))    # a hitpoint gone
        self.assertIn({"k": "hurt", "name": "alpha", "hp": battle.HITPOINTS - 1}, m.state_for(1)["ev"])
        self.assertEqual(m.state_for(0)["sq"][0][12], battle.HITPOINTS)          # each soldier's hitpoints, sent
        order(m, 0, t, {"kind": "shoot", "dir": "right", "shots": battle.HITPOINTS - 1, "who": ["alpha"]})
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


def put(match, team, name, x, y, facing):
    s = match.soldier_of(team, name)
    s.x, s.y, s.rx, s.ry, s.facing = x, y, float(x), float(y), facing
    return s


def sent(match, team):
    """The soldiers in the state sent to team's player: (team, name)."""
    return {(row[0], row[1]) for row in match.state_for(team)["sq"]}


class TestSight(unittest.TestCase):
    # Each soldier sees a cone the way it faces (VIEW_RANGE meters, VIEW_HALF either side) and the squares round it,
    # never through cover; each player is sent only the soldiers of the other squad that theirs see
    def test_at_the_start_neither_sees_the_other(self):
        m = both_here()
        st = m.state_for(0)
        self.assertEqual({r[0] for r in st["sq"]}, {0})
        self.assertEqual(st["alive"], [4, 4])
        self.assertEqual(sent(m, 1), {(1, n) for n in ("alpha", "bravo", "charlie", "delta")})
        self.assertIn("view", m.field.msg())

    def test_in_front_seen_behind_not_close_by_always(self):
        m = both_here()
        put(m, 0, "alpha", 10, 12, "right")
        for name, y in [("bravo", 1), ("charlie", 2), ("delta", 3)]:
            put(m, 0, name, 0, y, "left")                    # out of the way, looking off the battlefield
        for name, x, y in [("bravo", 30, 2), ("charlie", 30, 3), ("delta", 30, 4)]:
            put(m, 1, name, x, y, "up")
        put(m, 1, "alpha", 18, 14, "up")                     # 8 m on, a little to the side: in its cone
        self.assertIn((1, "alpha"), sent(m, 0))
        put(m, 1, "alpha", 4, 12, "up")                      # 6 m behind it
        self.assertNotIn((1, "alpha"), sent(m, 0))
        put(m, 1, "alpha", 9, 13, "up")                      # the square next to it, behind
        self.assertIn((1, "alpha"), sent(m, 0))
        put(m, 1, "alpha", 10 + battle.VIEW_RANGE + 2, 12, "up")   # straight ahead, too far
        self.assertNotIn((1, "alpha"), sent(m, 0))
        put(m, 1, "alpha", 14, 3, "up")                      # 4 east, 9 north: outside the cone
        self.assertNotIn((1, "alpha"), sent(m, 0))

    def test_cover_blocks_sight(self):
        m = both_here()
        put(m, 0, "alpha", 10, 12, "right")
        put(m, 1, "alpha", 16, 12, "left")
        self.assertIn((1, "alpha"), sent(m, 0))
        self.assertIn((0, "alpha"), sent(m, 1))              # each sees the other
        wall(m, (13, 12))
        self.assertNotIn((1, "alpha"), sent(m, 0))
        self.assertNotIn((0, "alpha"), sent(m, 1))
        self.assertFalse(m.field.clear_line(10.5, 12.5, 16.5, 12.5))
        self.assertTrue(m.field.clear_line(10.5, 12.5, 16.5, 9.5))

    def test_the_down_and_the_round_over_are_shown(self):
        m, t = both_here(), 0.0
        put(m, 1, "alpha", 5, 2, "up")                       # well off to the side of Orange's squad, which faces east
        for name in ("bravo", "charlie", "delta"):
            m.kill(m.soldier_of(1, name), m.soldier_of(0, "alpha"))
        self.assertIn((1, "bravo"), sent(m, 0))              # down: shown where it fell
        self.assertNotIn((1, "alpha"), sent(m, 0))
        self.assertEqual(m.state_for(0)["alive"], [4, 1])
        m.kill(m.soldier_of(1, "alpha"), m.soldier_of(0, "alpha"))
        self.assertTrue(m.over)
        self.assertEqual(len(m.state_for(0)["sq"]), 8)

    def test_shots_out_of_sight_not_sent(self):
        m, t = both_here(), 0.0
        put(m, 1, "alpha", 30, 3, "down")
        order(m, 1, t, {"kind": "shoot", "dir": "down", "shots": 1, "who": ["alpha"]})
        t = run(m, 0.2, t)
        self.assertEqual(len(m.state_for(1)["bolts"]), 1)    # its own
        self.assertEqual(len(m.state_for(0)["bolts"]), 0)    # far off: not seen

    def test_watch_a_way(self):
        m, t = both_here(), 0.0
        x, y = at(m, 0, "alpha")
        order(m, 0, t, {"kind": "face", "dir": "north", "who": ["alpha"]})
        t = run(m, 0.3, t)
        a = m.soldier_of(0, "alpha")
        self.assertEqual((a.facing, at(m, 0, "alpha")), ("up", (x, y)))
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 2, "who": ["alpha"]},
              {"kind": "face", "dir": "back", "who": ["alpha"]})
        t = run(m, 2, t)
        self.assertEqual((a.facing, at(m, 0, "alpha")), ("left", (x + 2, y)))
        order(m, 0, t, {"kind": "face", "dir": "sideways", "who": ["alpha"]})    # no such way: nothing
        t = run(m, 0.3, t)
        self.assertEqual(a.facing, "left")


class TestPlan(unittest.TestCase):
    def test_orders_wait_for_the_end_of_the_time_to_give_them(self):
        m, t = both_here(plan=True), 0.0
        x, y = at(m, 0, "alpha")
        self.assertEqual(m.state_for(0)["plan"], battle.PLAN_SECS)
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 3, "who": ["alpha"]},
              {"kind": "move", "dir": "south", "steps": 1, "who": ["alpha"]},
              {"kind": "shoot", "dir": "east", "shots": 1, "who": ["bravo"]})
        t = run(m, 1.1, t)                                   # (the first step of a run has no time before it)
        self.assertEqual(at(m, 0, "alpha"), (x, y))           # nobody moves or fires yet
        self.assertEqual((len(m.soldier_of(0, "alpha").queue), m.bolts), (2, []))
        self.assertEqual(m.state_for(0)["plan"], battle.PLAN_SECS - 1)
        order(m, 0, t, {"kind": "undo", "who": ["alpha"]})  # takes back the last order: the 1 south
        t = run(m, battle.PLAN_SECS - 1 + 0.1, t)
        self.assertFalse(m.planning())
        self.assertTrue(any(e.get("k") == "go" for e in m.state_for(0)["ev"]))
        self.assertEqual(len(m.bolts), 1)                    # Bravo's shot, at once
        t = run(m, 3, t)
        self.assertEqual(at(m, 0, "alpha"), (x + 3, y))

    def test_ready_starts_it_once_every_player_is(self):
        m, t = both_here(plan=True), 0.0
        order(m, 0, t, {"kind": "ready"})
        self.assertTrue(m.planning())
        order(m, 1, t, {"kind": "ready"})
        self.assertFalse(m.planning())
        m, t = Match(3, artillery=False), 0.0                                 # alone: their ready is enough
        m.set_present(0, True, t)
        m.new_match(t)
        order(m, 0, t, {"kind": "ready"})
        self.assertFalse(m.planning())

    def test_every_round_has_one(self):
        m, t = both_here(), 0.0
        m.next_round()
        self.assertTrue(m.planning())
        m.set_present(0, False, t)
        m.set_present(1, False, t)
        t = run(m, 40, t)                                    # with nobody there it waits
        self.assertTrue(m.planning())


class TestOwnSense(unittest.TestCase):
    # Orange's Alpha starts at (1, 12), Bravo (2, 12), Charlie (1, 13), Delta (2, 13)
    def test_fires_at_one_that_comes_into_its_row(self):
        m, t = both_here(auto=True), 0.0
        order(m, 0, t, {"kind": "stop", "who": ["bravo", "charlie", "delta"]})
        put(m, 0, "alpha", 10, 12, "right")
        put(m, 1, "alpha", 17, 12, "up")                     # facing away: it doesn't see Orange's Alpha
        for name, y in [("bravo", 1), ("charlie", 2), ("delta", 3)]:
            put(m, 1, name, 39, y, "up")
        order(m, 1, t, {"kind": "stop", "who": ["alpha", "bravo", "charlie", "delta"]})
        t = run(m, 0.8, t)
        self.assertEqual(m.soldier_of(1, "alpha").hp, battle.HITPOINTS)     # taking aim
        t = run(m, 2.5, t)
        self.assertLess(m.soldier_of(1, "alpha").hp, battle.HITPOINTS)

    def lone_pair(self, ox, oy, ofacing, bx, by, bfacing):
        """Orange's Alpha and Blue's Alpha where given; the rest of both squads out of the way, told to hold."""
        m, t = both_here(auto=True), 0.0
        put(m, 0, "alpha", ox, oy, ofacing)
        put(m, 1, "alpha", bx, by, bfacing)
        for name, y in [("bravo", 23), ("charlie", 24), ("delta", 25)]:
            put(m, 0, name, 0, y, "left")
            put(m, 1, name, 39, y - 22, "right")
        order(m, 0, t, {"kind": "stop", "who": ["alpha", "bravo", "charlie", "delta"]})
        order(m, 1, t, {"kind": "stop", "who": ["alpha", "bravo", "charlie", "delta"]})
        return m, t

    def test_fires_at_an_angle_at_one_it_sees(self):
        m, t = self.lone_pair(10, 12, "right", 17, 9, "up")  # 7 east, 3 north: not its row or column
        t = run(m, 0.3, t)
        self.assertIs(m.soldier_of(0, "alpha").target, m.soldier_of(1, "alpha"))
        t = run(m, 4, t)
        self.assertLess(m.soldier_of(1, "alpha").hp, battle.HITPOINTS)

    def test_keeps_its_eyes_on_the_one_it_fights_and_fires_on_the_move(self):
        m, t = self.lone_pair(10, 12, "right", 17, 11, "up")
        t = run(m, 0.3, t)
        a, b = m.soldier_of(0, "alpha"), m.soldier_of(1, "alpha")
        self.assertIs(a.target, b)
        order(m, 0, t, {"kind": "move", "dir": "down", "steps": 5, "who": ["alpha"]})   # walks off, facing away
        t = run(m, 0.2, t)
        self.assertTrue(a.moving)
        self.assertFalse(m.sees(a, b.rx, b.ry))                # not in its cone now
        self.assertIn((1, "alpha"), sent(m, 0))              # but it still has eyes on it, so Orange sees it
        t = run(m, 3, t)
        self.assertEqual(at(m, 0, "alpha"), (10, 17))         # its orders carried out
        self.assertLess(b.hp, battle.HITPOINTS)              # and it fired as it went

    def test_hit_it_turns_toward_the_shot(self):
        m, t = self.lone_pair(10, 12, "left", 20, 12, "left")
        m.hit(m.soldier_of(0, "alpha"), m.soldier_of(1, "alpha"))
        self.assertEqual(m.soldier_of(0, "alpha").facing, "right")
        t = run(m, 0.1, t)
        self.assertIs(m.soldier_of(0, "alpha").target, m.soldier_of(1, "alpha"))

    def test_idle_in_the_open_it_takes_cover_unless_held(self):
        m, t = both_here(auto=True), 0.0
        wall(m, (6, 12))
        order(m, 0, t, {"kind": "stop", "who": ["bravo", "charlie", "delta"]},      # they hold where they are
              {"kind": "move", "dir": "east", "steps": 2, "who": ["alpha"]})
        t = run(m, 1.5, t)
        self.assertEqual(at(m, 0, "alpha"), (3, 12))
        t = run(m, 3, t)
        self.assertEqual(at(m, 0, "alpha"), (5, 12))         # the wall between it and Blue
        self.assertEqual([at(m, 0, n) for n in ("bravo", "charlie", "delta")], [(2, 12), (1, 13), (2, 13)])
        order(m, 0, t, {"kind": "face", "dir": "north", "who": ["alpha"]})
        order(m, 0, t, {"kind": "move", "dir": "west", "steps": 1, "who": ["alpha"]},
              {"kind": "face", "dir": "north", "who": ["alpha"]})                  # "watch north": holds there
        t = run(m, 4, t)
        self.assertEqual(at(m, 0, "alpha"), (4, 12))

    def test_hit_in_the_open_it_takes_cover_at_once(self):
        m, t = both_here(auto=True), 0.0
        wall(m, (6, 12))
        order(m, 0, t, {"kind": "stop", "who": ["alpha", "bravo", "charlie", "delta"]})
        m.hit(m.soldier_of(0, "alpha"), m.soldier_of(1, "alpha"))
        t = run(m, 2, t)
        self.assertTrue(next_to_cover(m, *at(m, 0, "alpha")))
        self.assertEqual(at(m, 0, "bravo"), (2, 12))         # not hit: still holding

    def test_a_squad_with_nobody_there_just_stands(self):
        m, t = both_here(auto=True), 0.0
        wall(m, (34, 12))
        m.set_present(1, False, t)
        t = run(m, 5, t)
        self.assertEqual(at(m, 1, "alpha"), (37, 12))


class TestPatrol(unittest.TestCase):
    """"Search and destroy": on TEST_GROUND (4 by 3 zones of PATROL_ZONE meters)."""

    def alone(self, seed=2):
        """Orange alone on the battlefield (Blue's squad off it), fighting by itself; past the time to give orders."""
        m, t = both_here(seed, auto=True), 0.0
        m.squad = [s for s in m.squad if s.team == 0]
        return m, t

    def test_it_patrols_slowly_through_the_battlefield(self):
        m, t = self.alone()
        said(m, 0)                                           # (what was said before)
        order(m, 0, t, {"kind": "patrol", "who": ["alpha"]}, words=3)     # said: it answers
        a = m.soldier_of(0, "alpha")
        t = run(m, 3, t)
        self.assertTrue(any(name == "alpha" and text in battle.LINES["ack_patrol"] for name, text in said(m, 0)))
        fastest, spots, x, y = 0, set(), a.x, a.y
        for _ in range(90):                                  # 90 seconds
            t = run(m, 1, t)
            fastest = max(fastest, abs(a.x - x) + abs(a.y - y))
            x, y = a.x, a.y
            spots.add((x, y))
        self.assertTrue(a.patrol)
        self.assertLessEqual(fastest, math.ceil(battle.SPEEDS[m.speed] * battle.PATROL_PACE) + 1)   # it walks
        self.assertGreater(len(spots), 30)
        searched = sum(1 for v in m.searched[0] if v > 0)
        self.assertGreaterEqual(searched, 9, m.searched[0])  # most of the 12 zones
        self.assertEqual(a.orders()["a"], [{"kind": "patrol"}])     # its Squad card: the patrol, not its legs

    def test_in_pairs_each_pair_its_own_way(self):
        m, t = self.alone()
        order(m, 0, t, {"kind": "patrol", "who": ["alpha", "bravo", "charlie", "delta"]})
        t = run(m, 0.2, t)
        a, b, c, d = (m.soldier_of(0, n) for n in ("alpha", "bravo", "charlie", "delta"))
        self.assertNotEqual(m.zone_of(*a.patrol_goal), m.zone_of(*c.patrol_goal))
        same, apart = [], []
        for _ in range(40):                                  # Bravo goes where Alpha goes, Delta where Charlie goes
            t = run(m, 1, t)                                 # (finishing the few meters it's on first)
            for lead, follow in ((a, b), (c, d)):
                if lead.patrol_goal and follow.patrol_goal:
                    same.append(abs(follow.patrol_goal[0] - lead.patrol_goal[0])
                                + abs(follow.patrol_goal[1] - lead.patrol_goal[1]) <= 2)
                apart.append(abs(follow.x - lead.x) + abs(follow.y - lead.y))
        self.assertGreater(sum(same) / len(same), 0.75)
        self.assertLessEqual(sorted(apart)[int(len(apart) * 0.9)], 10)   # together, nearly all the time
        order(m, 0, t, {"kind": "stop", "who": ["alpha"]})  # without Alpha, Bravo patrols on alone
        t = run(m, 20, t)
        self.assertTrue(b.patrol and b.patrol_follow is None)

    def test_its_next_order_ends_it_at_once_but_not_a_shot(self):
        m, t = self.alone()
        order(m, 0, t, {"kind": "patrol", "who": ["alpha"]})
        t = run(m, 6, t)
        a = m.soldier_of(0, "alpha")
        order(m, 0, t, {"kind": "shoot", "dir": "up", "who": ["alpha"]})
        self.assertTrue(a.patrol)
        t = run(m, 0.5, t)
        order(m, 0, t, {"kind": "move", "dir": "south", "steps": 2, "who": ["alpha"]})
        self.assertFalse(a.patrol)
        t = run(m, 1.5, t)
        (x, y), end = a.history[-1][0], a.history[-1][-1]
        self.assertEqual(end, (x, y + 2))                    # the leg it was on stopped; then its order
        self.assertNotIn("patrol", [x["kind"] for x in a.orders()["a"]])

    def test_a_move_then_the_patrol(self):
        m, t = self.alone()
        order(m, 0, t, {"kind": "move", "dir": "east", "steps": 4, "who": ["charlie"]},
              {"kind": "patrol", "who": ["charlie"]})
        c = m.soldier_of(0, "charlie")
        self.assertEqual([x["kind"] for x in c.orders()["a"]], ["move", "patrol"])
        t = run(m, 0.5, t)
        self.assertFalse(c.patrol)
        t = run(m, 1.5, t)
        self.assertTrue(c.patrol)

    def test_it_stands_to_fight_what_it_finds(self):
        m, t = both_here(auto=True), 0.0
        m.set_present(1, False, t)                           # Blue's squad just stands
        m.squad = [s for s in m.squad if s.team == 0 or s.name in ("alpha", "delta")]
        put(m, 0, "alpha", 6, 12, "right")
        put(m, 1, "alpha", 30, 2, "up")                      # out of sight, for now
        put(m, 1, "delta", 39, 25, "down")                   # far off: the round goes on after the fight
        order(m, 0, t, {"kind": "patrol", "who": ["alpha"]})
        t = run(m, 1, t)
        a, b = m.soldier_of(0, "alpha"), m.soldier_of(1, "alpha")
        put(m, 1, "alpha", a.x + 6, a.y + 1, "up")           # there it is
        t = run(m, 1.2, t)
        self.assertIs(a.target, b)
        self.assertFalse(a.moving or a.current or a.queue)   # it stands to fight
        t = run(m, 6, t)
        self.assertTrue(b.down)
        t = run(m, battle.BOT_MEMORY + 4, t)
        self.assertTrue(a.patrol)
        self.assertTrue(a.moving or a.current or a.queue or a.patrol_wait is not None)   # and patrols on


class TestBots(unittest.TestCase):
    def alone_with_bots(self, seed=5, auto=True):
        m, t = Match(seed, artillery=False), 0.0
        m.auto = auto
        m.set_present(0, True, t)
        m.new_match(t)
        order(m, 0, t, {"kind": "bots", "on": True})
        self.assertEqual(m.bots, [False, True])
        order(m, 0, t, {"kind": "ready"})
        return m, t

    def test_they_wander(self):
        m, t = self.alone_with_bots()
        start = {s.name: (s.x, s.y) for s in m.standing(1)}
        t = run(m, 8, t)
        moved = [s for s in m.standing(1) if (s.x, s.y) != start[s.name]]
        self.assertGreaterEqual(len(moved), 3)
        t = run(m, 30, t)
        self.assertTrue(any(s.x < 30 for s in m.standing(1)))  # roaming the battlefield, not just round their zone

    def test_they_fire_at_the_first_they_see_once_aimed(self):
        m, t = self.alone_with_bots(auto=False)              # Orange's soldiers don't fire back
        open_field(m)
        for s in m.standing(1):
            s.queue, s.current, s.moving = [], None, False
        put(m, 1, "alpha", 20, 12, "left")
        for name, y in [("bravo", 1), ("charlie", 2), ("delta", 3)]:
            put(m, 1, name, 39, y, "up")
            m.soldier_of(1, name).bot_wait = 999
        put(m, 0, "alpha", 12, 12, "right")                  # in Blue Alpha's row, 8 m off, in its sight
        for name, y in [("bravo", 24), ("charlie", 25), ("delta", 23)]:
            put(m, 0, name, 0, y, "left")
        t = run(m, 0.3, t)
        self.assertEqual(m.bolts, [])                         # taking aim
        t = run(m, 4, t)
        self.assertTrue(m.soldier_of(0, "alpha").down)        # all its hitpoints

    def test_one_seen_off_their_line_they_close_in_on(self):
        m, t = self.alone_with_bots(auto=False)
        open_field(m)
        for s in m.standing(1):
            s.queue, s.current, s.moving = [], None, False
        put(m, 1, "alpha", 20, 12, "left")
        for name, y in [("bravo", 1), ("charlie", 2), ("delta", 3)]:
            put(m, 1, name, 39, y, "up")
            m.soldier_of(1, name).bot_wait = 999
        put(m, 0, "alpha", 14, 10, "up")                     # 6 m west, 2 north: seen, not in its row or column
        for name, y in [("bravo", 24), ("charlie", 25), ("delta", 23)]:
            put(m, 0, name, 0, y, "left")
        t = run(m, 6, t)
        self.assertTrue(m.soldier_of(0, "alpha").down)

    def test_off_when_the_other_player_comes(self):
        m, t = self.alone_with_bots()
        m.set_present(1, True, t)
        self.assertEqual(m.bots, [False, False])
        m, t = both_here(), 0.0
        order(m, 0, t, {"kind": "bots", "on": True})          # not while they're here
        self.assertEqual(m.bots, [False, False])


def guns(seed=1, plan=False, arrive=0):
    """Both players in a match, each squad with its artillery piece, on TEST_GROUND with no cover. The artillery is
    there from the start (arrive: seconds into the round before it comes, as in a real match)."""
    m = Match(seed, size=TEST_GROUND, art_arrive=arrive)
    m.auto = False
    m.set_present(0, True, 0.0)
    m.set_present(1, True, 0.0)
    m.new_match(0.0)
    open_field(m)
    if not plan:
        m.end_plan()
    return m


def shell(*legs, who=("artillery",)):
    return {"kind": "shell", "legs": [{"dir": d, "steps": n} for d, n in legs], "who": list(who)}


class TestArtillery(unittest.TestCase):
    def test_each_squad_has_one_at_the_back_of_its_landing_zone(self):
        m = Match(2, art_arrive=0)
        for team in (0, 1):
            a = m.soldier_of(team, "artillery")
            x0, y0, x1, y1 = m.field.lzs[team]
            self.assertTrue(a.art and x0 <= a.x <= x1 and y0 <= a.y <= y1, (team, a.x, a.y))
            self.assertFalse(m.field.solid[a.y * m.field.w + a.x])
            self.assertEqual(len(m.standing(team)), 5)
            self.assertFalse(any((s.x, s.y) == (a.x, a.y) for s in m.squad if s is not a))
        self.assertEqual(m.soldier_of(0, "artillery").x, 0)              # behind its squad, at the map's edge
        self.assertEqual(m.soldier_of(1, "artillery").x, m.field.w - 1)

    def test_it_moves_one_square_whatever_it_is_told_and_not_with_the_squad(self):
        m, t = guns(), 0.0
        x, y = at(m, 0, "artillery")
        order(m, 0, t, {"kind": "move", "dir": "down", "steps": 6, "who": ["artillery"]})
        t = run(m, 6, t)
        self.assertEqual(at(m, 0, "artillery"), (x, y + 1))
        order(m, 0, t, {"kind": "move", "dir": "south", "far": True, "who": ["artillery"]})
        t = run(m, 6, t)
        self.assertEqual(at(m, 0, "artillery"), (x, y + 2))
        order(m, 0, t, {"kind": "move", "dir": "right", "steps": 3, "who": list(battle.NAMES)})     # "Squad, ..."
        t = run(m, 4, t)
        self.assertEqual(at(m, 0, "artillery"), (x, y + 2))
        self.assertEqual(at(m, 0, "alpha")[0], 1 + 3)

    def test_it_is_slower_than_a_soldier(self):
        m, t = guns(), 0.0
        order(m, 0, t, {"kind": "move", "dir": "down", "steps": 1, "who": ["artillery"]},
              {"kind": "move", "dir": "down", "steps": 1, "who": ["charlie"]})
        t = run(m, 0.5, t)
        self.assertFalse(m.soldier_of(0, "charlie").moving)
        self.assertTrue(m.soldier_of(0, "artillery").moving)

    def test_a_fire_mission_six_seconds_then_five_shells_six_seconds_apart(self):
        m, t = guns(), 0.0
        a = m.soldier_of(0, "artillery")                                   # at (0, 13)
        landed = []
        land = m.land_shell
        m.land_shell = lambda s: (landed.append(round(m.now, 2)), land(s))
        order(m, 0, t, shell(("east", 20), ("north", 10)))
        self.assertEqual((a.mission["tx"], a.mission["ty"], a.mission["left"]), (20, 3, battle.ART_ROUNDS))
        self.assertEqual(m.state_for(0)["sq"][4][13][1:4], [5, 20, 3])      # its own player gets the target
        row = next(r for r in m.state_for(1)["sq"] if r[0] == 0 and r[1] == "artillery") if any(
            r[0] == 0 and r[1] == "artillery" for r in m.state_for(1)["sq"]) else None
        self.assertTrue(row is None or row[13][2:] == [-1, -1])            # the other never does
        t = run(m, 5.9, t)
        self.assertEqual((m.shells, a.mission["left"]), ([], 5))
        t = run(m, 0.2, t)
        self.assertEqual((len(m.shells), a.mission["left"]), (1, 4))
        self.assertIn("thump", [e.get("n") for e in m.state_for(1)["ev"] if e["k"] == "sfx"])
        t = run(m, 12, t)
        self.assertEqual(a.mission["left"], 2)
        t = run(m, 12, t)
        self.assertIsNone(a.mission)                                       # the fifth is away: the mission is over
        t = run(m, 4, t)
        self.assertEqual(len(landed), battle.ART_ROUNDS)
        gaps = [round(b - c, 1) for b, c in zip(landed[1:], landed)]
        self.assertEqual(gaps, [battle.ART_DELAY] * 4)
        ev = m.state_for(1)["ev"]
        self.assertIn({"k": "blast", "x": 20.5, "y": 3.5}, ev)
        self.assertIn("boom", [e.get("n") for e in ev if e["k"] == "sfx"])

    def test_a_shell_hits_its_square_and_the_four_beside_it(self):
        m, t = guns(), 0.0
        on = put(m, 1, "bravo", 20, 8, "left")
        beside = put(m, 1, "charlie", 21, 8, "left")                       # right of it
        above = put(m, 1, "delta", 20, 7, "left")
        corner = put(m, 1, "alpha", 21, 9, "left")                         # not the corners
        mine = put(m, 0, "alpha", 20, 9, "right")                          # below it, but its own squad: never hurt
        order(m, 0, t, shell(("right", 20), ("up", 5)))
        t = run(m, 6 + 2.5, t)
        self.assertTrue(on.down)                                           # on its square: out
        full = battle.HITPOINTS
        self.assertEqual((beside.hp, above.hp, corner.hp, mine.hp), (full - 1, full - 1, full, full))
        self.assertFalse(m.over)

    def test_a_way_with_no_number_is_a_square_that_way_at_random(self):
        seen = set()
        for seed in range(12):
            m = guns(seed)
            a = m.soldier_of(0, "artillery")                               # at (0, 13)
            order(m, 0, 0.0, shell(("east", 0)))
            self.assertEqual(a.mission["ty"], 13)
            self.assertTrue(2 <= a.mission["tx"] <= 39, a.mission)
            seen.add(a.mission["tx"])
        self.assertGreater(len(seen), 4)
        m = guns()
        a = m.soldier_of(0, "artillery")
        order(m, 0, 0.0, shell(("north", 0)))
        self.assertTrue(a.mission["tx"] == 0 and 0 <= a.mission["ty"] <= 11, a.mission)
        m = guns()
        a = m.soldier_of(0, "artillery")
        order(m, 0, 0.0, shell(("west", 0)))                               # the edge of the battlefield: nowhere to go
        self.assertIsNone(a.mission)
        order(m, 0, 0.0, shell(("east", 12), ("south", 0)))                # one leg said, one left to chance
        self.assertTrue(a.mission["tx"] == 12 and 15 <= a.mission["ty"] <= 25, a.mission)

    def test_one_way_is_enough_and_the_target_stays_on_the_battlefield(self):
        m, t = guns(), 0.0
        a = m.soldier_of(0, "artillery")
        order(m, 0, t, shell(("east", 15)))
        self.assertEqual((a.mission["tx"], a.mission["ty"]), (15, 13))
        m = guns()
        a = m.soldier_of(0, "artillery")
        order(m, 0, t, shell())                                            # no way at all: no mission
        self.assertIsNone(a.mission)
        order(m, 0, t, shell(("east", 30), ("east", 30), ("south", 30)))
        self.assertEqual((a.mission["tx"], a.mission["ty"]), (39, 25))
        self.assertEqual(m.state_for(0)["sq"][4][13][2:4], [39, 25])

    def test_it_takes_no_order_in_the_middle_of_a_fire_mission(self):
        for nxt in ({"kind": "stop", "who": ["artillery"]}, {"kind": "stop"}, {"kind": "undo", "who": ["artillery"]},
                    {"kind": "move", "dir": "down", "steps": 1, "who": ["artillery"]}, shell(("east", 10)),
                    {"kind": "sleep"}):
            m, t = guns(), 0.0
            a = m.soldier_of(0, "artillery")
            order(m, 0, t, shell(("east", 20)))
            t = run(m, 3, t)                                               # still loading its first: committed already
            m.state_for(0)
            order(m, 0, t, nxt, spoken=True, words=2)
            self.assertEqual((a.mission["tx"], a.mission["left"], a.queue), (20, 5, []), nxt)
            if nxt.get("who") == ["artillery"]:
                self.assertIn(("artillery", a.bubble[0]), said(m, 0))
                self.assertIn(a.bubble[0], battle.LINES["art_busy"])
            t = run(m, 4, t)
            self.assertEqual((a.mission["left"], at(m, 0, "artillery")), (4, (0, 13)), nxt)
            t = run(m, 25, t)                                              # its fifth shell away: orders again
            self.assertIsNone(a.mission)
            order(m, 0, t, {"kind": "wake"}, {"kind": "move", "dir": "down", "steps": 1, "who": ["artillery"]})
            t = run(m, 3, t)
            self.assertEqual(at(m, 0, "artillery"), (0, 14))
        m, t = guns(), 0.0                                                 # the rest of the squad still takes orders
        a = m.soldier_of(0, "artillery")
        order(m, 0, t, shell(("east", 20)))
        order(m, 0, t, {"kind": "move", "dir": "right", "steps": 2, "who": ["alpha", "artillery"]})
        t = run(m, 2, t)
        self.assertEqual((at(m, 0, "alpha")[0], at(m, 0, "artillery"), a.mission["tx"]), (3, (0, 13), 20))

    def test_its_orders_can_be_changed_during_the_time_to_give_orders(self):
        m, t = guns(plan=True), 0.0
        a = m.soldier_of(0, "artillery")
        order(m, 0, t, shell(("east", 20)))
        order(m, 0, t, shell(("east", 10)))
        self.assertEqual(a.mission["tx"], 10)
        order(m, 0, t, {"kind": "stop", "who": ["artillery"]})
        self.assertIsNone(a.mission)
        order(m, 0, t, shell(("east", 20)))
        order(m, 0, t, {"kind": "move", "dir": "down", "steps": 1, "who": ["artillery"]})
        self.assertIsNone(a.mission)
        order(m, 0, t, shell(("east", 7)))                                 # a move, then a target: it moves, then fires
        m.end_plan()
        t = run(m, 3, t)
        self.assertEqual((at(m, 0, "artillery"), a.mission["tx"], a.mission["left"]), ((0, 14), 7, 5))

    def test_nothing_loads_during_the_time_to_give_orders(self):
        m, t = guns(plan=True), 0.0
        a = m.soldier_of(0, "artillery")
        order(m, 0, t, shell(("east", 20)))
        t = run(m, battle.PLAN_SECS - 1, t)
        self.assertEqual((a.mission["left"], a.mission["wait"], m.shells), (5, battle.ART_DELAY, []))
        m.end_plan()
        t = run(m, 6.1, t)
        self.assertEqual(a.mission["left"], 4)

    def test_it_answers_and_asks_for_orders_after_thirty_seconds_idle(self):
        m, t = guns(), 0.0
        m.state_for(0)
        t = run(m, 29, t)
        self.assertEqual(said(m, 0), [])
        t = run(m, 1.5, t)
        lines = said(m, 0)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0][0], "artillery")
        self.assertIn(lines[0][1], ["Artillery waiting for orders, sir.", "Artillery waiting for coordinates."])
        self.assertEqual([n for n, _ in said(m, 1)].count("artillery"), 1)   # the other player's asks them, the same
        t = run(m, 30.5, t)
        self.assertEqual(len(said(m, 0)), 1)                               # and again every thirty seconds
        order(m, 0, t, shell(("east", 20)), spoken=True, words=4)
        t = run(m, 2, t)
        self.assertIn(said(m, 0)[0][1], battle.LINES["ack_fire"])
        t = run(m, 29, t)                                                  # busy with its mission: it doesn't ask
        self.assertEqual(said(m, 0), [])
        t = run(m, 34, t)                                                  # ... until thirty seconds after its last shell
        self.assertEqual(len(said(m, 0)), 1)

    def test_it_can_be_taken_out_like_a_soldier_and_counts_for_its_squad(self):
        m, t = guns(), 0.0
        a = put(m, 1, "artillery", 10, 13, "left")
        order(m, 0, t, {"kind": "shoot", "dir": "right", "shots": 3, "who": ["charlie"]})    # charlie is at (1, 13)
        t = run(m, 4, t)
        self.assertTrue(a.down)
        self.assertEqual(m.state_for(0)["alive"], [5, 4])
        for name in battle.NAMES:                                          # its soldiers gone, a squad fights on with it
            m.kill(m.soldier_of(0, name), m.soldier_of(1, "alpha"))
        self.assertFalse(m.over)
        m.kill(m.soldier_of(0, "artillery"), m.soldier_of(1, "alpha"))
        self.assertTrue(m.over)
        self.assertEqual(m.winner, 1)

    def test_it_has_no_rifle_and_takes_no_cover(self):
        m, t = guns(), 0.0
        a = m.soldier_of(0, "artillery")
        order(m, 0, t, {"kind": "shoot", "dir": "right", "shots": 2, "who": ["artillery"]},
              {"kind": "cover", "who": ["artillery"]}, {"kind": "patrol", "who": ["artillery"]})
        t = run(m, 3, t)
        self.assertEqual((m.bolts, a.patrol, (a.x, a.y)), ([], False, (0, 13)))

    def test_a_bot_squad_shells_what_it_sees(self):
        m = Match(5, size=TEST_GROUND, art_arrive=0)
        m.set_present(0, True, 0.0)
        m.obey(0, {"actions": [{"kind": "bots", "on": True}]}, 0.0)
        open_field(m)
        m.end_plan()
        self.assertTrue(m.bots[1])
        t = run(m, 40, 0.0)
        gun = m.soldier_of(1, "artillery")
        self.assertTrue(gun.mission or m.over or any(e["k"] == "blast" for e in m.state_for(0)["ev"]))


class TestArtilleryArrives(unittest.TestCase):
    """The artillery comes onto the battlefield ART_ARRIVE seconds into the round, fires a mission of its own on the
    middle of the battlefield, and only then takes orders."""

    def test_it_is_not_there_until_fifteen_seconds_after_go(self):
        m = guns(plan=True, arrive=battle.ART_ARRIVE)
        a, foe = m.soldier_of(0, "artillery"), m.soldier_of(1, "artillery")
        self.assertTrue(a.away and foe.away)
        t = run(m, battle.PLAN_SECS + 1, 0.0)                    # the time to give orders doesn't count
        self.assertFalse(m.planning())
        self.assertTrue(a.away)
        t = run(m, battle.ART_ARRIVE - 2, t)
        self.assertTrue(a.away and foe.away and not a.mission)
        t = run(m, 1.5, t)
        self.assertFalse(a.away or foe.away)

    def test_its_first_mission_is_its_own_near_the_middle_then_it_waits_for_orders(self):
        for seed in range(1, 7):
            m = guns(seed, arrive=battle.ART_ARRIVE)
            a = m.soldier_of(0, "artillery")
            t = run(m, battle.ART_ARRIVE + 0.2, 0.0)
            ms = a.mission
            self.assertTrue(ms and ms["left"] == battle.ART_ROUNDS, seed)
            f = m.field
            self.assertLessEqual(abs(ms["tx"] - f.w // 2), battle.ART_OPENING, seed)
            self.assertLessEqual(abs(ms["ty"] - f.h // 2), battle.ART_OPENING, seed)
            m.state_for(0)
            blasts = 0
            for _ in range(battle.ART_ROUNDS):
                t = run(m, battle.ART_DELAY, t)
                blasts += sum(e["k"] == "blast" for e in m.state_for(0)["ev"])
            t = run(m, 4, t)
            blasts += sum(e["k"] == "blast" for e in m.state_for(0)["ev"])
            self.assertEqual(blasts, 2 * battle.ART_ROUNDS, seed)     # both squads' guns: each fires its five
            self.assertIsNone(a.mission, seed)
            order(m, 0, t, shell(("east", 5)))                   # now it takes orders
            self.assertTrue(a.mission, seed)

    def test_it_says_it_has_come_and_later_asks_for_orders(self):
        m = guns(arrive=battle.ART_ARRIVE)
        t = run(m, battle.ART_ARRIVE + 0.2, 0.0)
        heard = [line for name, line in said(m, 0) if name == "artillery"]
        self.assertTrue(heard and heard[0] in battle.LINES["art_here"], heard)
        t = run(m, battle.ART_DELAY * battle.ART_ROUNDS + battle.ART_IDLE + 1, t)
        heard = [line for name, line in said(m, 0) if name == "artillery"]
        self.assertTrue(any(s in battle.LINES["art_idle"] for s in heard), heard)

    def test_it_takes_no_order_before_it_has_come_nor_during_its_first_mission(self):
        m = guns(plan=True, arrive=battle.ART_ARRIVE)
        a = m.soldier_of(0, "artillery")
        spot = (a.x, a.y)
        order(m, 0, 0.0, shell(("east", 20)), {"kind": "move", "dir": "east", "steps": 1, "who": ["artillery"]}, words=4)
        self.assertTrue(not a.mission and not a.queue)           # in the time to give orders: it isn't there
        self.assertIn(a.bubble[0], battle.LINES["art_away"])
        t = run(m, battle.PLAN_SECS + 5, 0.0)
        order(m, 0, t, shell(("east", 20)))
        self.assertTrue(not a.mission and not a.queue and a.away)
        t = run(m, battle.ART_ARRIVE, t)                         # it has come and is on its own mission
        own = dict(a.mission)
        order(m, 0, t, shell(("east", 3)), {"kind": "stop", "who": ["artillery"]})
        self.assertEqual((a.mission["tx"], a.mission["ty"]), (own["tx"], own["ty"]))
        self.assertEqual((a.x, a.y), spot)

    def test_till_it_comes_it_is_not_seen_or_hit_and_its_squad_is_not_beaten(self):
        m = guns(arrive=battle.ART_ARRIVE)
        a, foe = m.soldier_of(0, "artillery"), m.soldier_of(1, "artillery")
        mine = m.state_for(0)["sq"]
        own = next(row for row in mine if row[0] == 0 and row[1] == "artillery")
        self.assertTrue(0 < own[13][4] <= battle.ART_ARRIVE * 1000)          # its own player is told when it comes
        self.assertFalse(any(row[0] == 1 and row[1] == "artillery" for row in mine))
        self.assertEqual(m.state_for(0)["alive"], [5, 5])
        put(m, 1, "alpha", a.x + 3, a.y, "left")                 # one of theirs right beside it, looking at it
        self.assertFalse(m.in_sight(1, a))
        order(m, 1, 0.0, {"kind": "shoot", "dir": "left", "shots": 3, "who": ["alpha"]})
        t = run(m, 3, 0.0)
        self.assertEqual(a.hp, battle.HITPOINTS)
        for name in ("alpha", "bravo", "charlie", "delta"):      # its four soldiers out before it has come
            m.kill(m.soldier_of(0, name), m.soldier_of(1, "alpha"))
        self.assertFalse(m.over)
        t = run(m, battle.ART_ARRIVE, t)
        self.assertFalse(a.away)
        self.assertTrue(m.in_sight(1, a))
        self.assertTrue(foe.mission)

    def test_a_match_with_none_to_wait_for_has_it_there_from_the_start(self):
        m = guns(arrive=0)
        a = m.soldier_of(0, "artillery")
        self.assertFalse(a.away)
        self.assertEqual(m.state_for(0)["sq"][4][13], [0, 0, -1, -1, 0])
        run(m, 20, 0.0)
        self.assertIsNone(a.mission)                             # and no mission of its own


if __name__ == "__main__":
    unittest.main(verbosity=1)
