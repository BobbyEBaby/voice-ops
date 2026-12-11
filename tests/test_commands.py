"""python -m unittest discover -s tests   (from the VoiceMaze folder)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from commands import SQUAD, called, describe, incomplete, named, parse, parse_words  # noqa: E402


def p(text):
    """Everything understood (parse_words); Moves below checks what the bot does with it (parse)."""
    return " ".join(describe(a) for a in parse_words(text))


def does(text):
    return " ".join(describe(a) for a in parse(text))


class Parse(unittest.TestCase):
    def check(self, cases):
        for text, want in cases:
            with self.subTest(text=text):
                self.assertEqual(p(text), want)

    def test_single_directions(self):
        self.check([
            ("Left.", "left"), ("Right!", "right"), ("Up.", "up"), ("Down", "down"),
            ("Go left.", "left"), ("Turn right.", "right"), ("Head north.", "up"), ("South", "down"),
            ("west", "left"), ("East.", "right"), ("Forward.", "forward"), ("Go straight.", "forward"),
            ("Backwards.", "back"), ("Turn around.", "back"), ("Go back.", "back"), ("Back up.", "back"),
            ("Keep going.", "forward"), ("Go!", "forward"), ("Continue.", "forward"),
            ("Move to the left.", "left"), ("Go to the right please.", "right"),
        ])

    def test_mishearings(self):
        self.check([("Write.", "right"), ("Lift.", "left"), ("Op.", "up"), ("Dawn.", "down"), ("Wright.", "right")])

    def test_counts(self):
        self.check([
            ("Left three.", "left3"), ("Three left.", "left3"), ("Left 3.", "left3"), ("3 steps left", "left3"),
            ("Go up two squares.", "up2"), ("Down twice.", "down2"), ("Right, 4.", "right4"),
            ("Left to.", "left2"), ("Up for.", "up4"), ("Take a step right.", "right1"), ("Step up.", "up1"),
            ("One step down.", "down1"), ("Move left a bit.", "left1"), ("Five more", "same5"),
            ("Left 100.", "left40"),
            # Whisper's comma between a direction and its number (heard in real play)
            ("Right, too.", "right2"), ("Right, to.", "right2"), ("Left, for.", "left4"), ("Up, two.", "up2"),
            ("Right, seven.", "right7"), ("Right, to the wall.", "right!"), ("Down at two.", "down2"),
            # Whisper's "one" after a direction (tools/hear_test.py): without the count the bot would run off
            ("Right ones.", "right1"), ("Right wand.", "right1"), ("Down want.", "down1"), ("Up ones.", "up1"),
            ("Go right ones.", "right1"), ("Upwind.", "up1"), ("Right, wand.", "right1"), ("Write once.", "right1"),
            ("I want to go left.", "left"), ("Do you want to go?", ""),
        ])

    def test_far(self):
        self.check([
            ("All the way left.", "left!"), ("Left all the way.", "left!"), ("Run down.", "down!"),
            ("Go up as far as you can.", "up!"), ("Right until you hit the wall.", "right!"),
            ("Dash forward", "forward!"),
        ])

    def test_sequences(self):
        self.check([
            ("Left, then up.", "left up"), ("Left then up then right.", "left up right"),
            ("Left up right.", "left up right"), ("Left, left, left.", "left left left"),
            ("Three left, two up.", "left3 up2"), ("Left and then down 2.", "left down2"),
            ("Up three and right.", "up3 right"), ("Stop, go left.", "stop left"),
            ("Left three up two.", "left3 up2"), ("Three left two up.", "left3 up2"), ("Left three up.", "left3 up"),
            ("Left and up all the way.", "left up!"),
            ("Right, then all the way down.", "right down!"),
        ])

    def test_commands(self):
        self.check([
            ("Stop!", "stop"), ("Stop stop stop!", "stop"), ("Wait.", "stop"), ("Whoa!", "stop"),
            ("Hold up.", "stop"), ("Hold on.", "stop"), ("No, no, no!", "stop"), ("Nope.", "stop"),
            ("Undo.", "undo"), ("Oops.", "undo"), ("Never mind.", "undo"),
            ("Start over.", "restart"), ("Restart.", "restart"), ("Go back to the start.", "restart"),
            ("New maze.", "new"), ("Next level.", "new"), ("Skip this one.", "new"), ("I give up.", "new"),
            ("Hint.", "hint"), ("Help!", "hint"), ("Which way?", "hint"), ("Where do I go?", "hint"),
            ("New map.", "new"), ("Next mission.", "new"), ("Where are the enemies?", "hint"),
            ("Again.", "again"), ("Do it again.", "again"), ("Speed up.", "faster"), ("Faster!", "faster"),
            ("Slow down.", "slower"), ("Hurry up.", "faster"),
        ])

    def test_not_commands(self):
        self.check([
            ("", ""), ("Thank you.", ""), ("Hello there.", ""), ("Hmm.", ""), ("All right.", ""),
            ("Okay.", ""), ("Don't go left.", ""), ("Don't go left, go right.", "right"),
            ("No, left.", "left"), ("All right, up.", "up"),
            # heard in real play, talking to someone else
            ("Give me one second here, Rob.", ""), ("Let me share the screen.", ""), ("Microphone.", ""),
            ("Now it's got some kind of janky...", ""), ("One second.", ""), ("Let me go get a coffee.", ""),
            ("So what I was saying is we should go up there later.", ""),
            ("Oh, Gary's calling me again.", ""), ("Hey, what's up?", ""), ("You're right.", ""),
            ("And then you're supposed to go to the gym with me too, remember?", ""),
            ("Can you hear the audio coming from me?", ""), ("Audio is terrible.", ""),
            ("I can't stop thinking about it.", ""), ("Can you help me with the dishes?", ""),
            ("Move south, two squares.", "down2"), ("Do it again.", "again"), ("I need a hint.", "hint"),
            ("Let's try a new maze.", "new"), ("Please undo that.", "undo"), ("Go up there.", "up"),
            ("Keep going to the end.", "forward!"), ("I'm going to go left.", "left"),
            ("Go up to.", "up2"), ("What are you up to?", ""), ("It's up to you.", ""),
            ("I don't want to just go to the flag, that's like the very important game though, right? "
             "Alright, write one.", "right1"),
            ("That's the plan, right?", ""), ("Left, right?", "left right"), ("Right?", "right"),
            # still commands
            ("Two more, please.", "same2"), ("Can you go left please?", "left"), ("Let's go!", "forward"),
            ("I think you should go left.", "left"),
        ])

    def test_shoot(self):
        self.check([
            ("Shoot right.", "shoot-right"), ("Shoot left!", "shoot-left"), ("Shoot up.", "shoot-up"),
            ("Shoot down.", "shoot-down"), ("Shoot, right!", "shoot-right"), ("Shoot! Left!", "shoot-left"),
            ("Shoot to the left.", "shoot-left"), ("Shoot north.", "shoot-up"), ("Fire up.", "shoot-up"),
            ("Blast down.", "shoot-down"), ("Shoot!", "shoot-forward"), ("Fire!", "shoot-forward"),
            ("Shoot it!", "shoot-forward"), ("Pew pew!", "shoot-forward"), ("Ready, aim, fire!", "shoot-forward"),
            ("Shoot shoot shoot!", "shoot-forward shoot-forward shoot-forward"),
            ("Shoot left twice.", "shoot-left2"), ("Shoot left three times.", "shoot-left3"),
            ("Shoot three times.", "shoot-forward3"), ("Shoot left 10 times.", "shoot-left10"),
            ("Shoot left it 10 times.", "shoot-left10"), ("Shoot left 50 times.", "shoot-left10"),
            ("Shoot again.", "shoot-same"), ("Shoot back.", "shoot-back"),
            ("Shoot left and go up.", "shoot-left up"), ("Up two, then shoot left.", "up2 shoot-left"),
            ("Go right and shoot down.", "right shoot-down"), ("I think you should shoot left.", "shoot-left"),
            ("Shoot the one on the right.", "shoot-right"),
            # Whisper's spellings, heard in tools/hear_test.py
            ("Shooter.", "shoot-forward"), ("Shoot laughter.", "shoot-left"), ("Shoot writer.", "shoot-right"),
            ("She's a writer.", ""),
            ("Don't shoot.", ""), ("Don't shoot left, shoot right.", "shoot-right"),
            # talk, not shots
            ("We should go shooting this weekend.", ""), ("The fire alarm went off again.", ""),
            ("Did you see that shot?", ""), ("Left.", "left"),
        ])

    def test_sleep(self):
        self.check([
            ("Stop listening.", "sleep"), ("Go to sleep.", "sleep"), ("Take a break.", "sleep"), ("Mute.", "sleep"),
            ("Wake up!", "wake"), ("Start listening.", "wake"), ("I'm back.", "wake"), ("Hey bot!", "wake"),
        ])


class Moves(unittest.TestCase):
    """A soldier moves only when told by name, a way and a number of squares; shots need a name too."""
    def test_only_a_name_a_way_and_a_number_moves(self):
        for text, want, short in [
            ("Alpha, right three.", "alpha:right3", False), ("Alpha right 3.", "alpha:right3", False),
            ("Bravo, three left.", "bravo:left3", False), ("Charlie, right, too.", "charlie:right2", False),
            ("Delta, write once.", "delta:right1", False), ("Alpha, left a bit.", "alpha:left1", False),
            ("Alpha, right two, up three.", "alpha:right2 alpha:up3", False),
            ("Bravo, left three, then up two.", "bravo:left3 bravo:up2", False),
            ("Alpha right three, Bravo up two.", "alpha:right3 bravo:up2", False),
            ("Alpha and Bravo, down one.", "alpha+bravo:down1", False), ("Alpha, Bravo, right two.", "alpha+bravo:right2", False),
            ("Squad, up two.", "squad:up2", False), ("Everyone, left one.", "squad:left1", False),
            ("Charlie, move south, two squares.", "charlie:down2", False),
            ("Alfa, down 2.", "alpha:down2", False), ("Charley, up one.", "charlie:up1", False),
            # no name, or no number: nothing moves
            ("Right three.", "", True), ("Three left.", "", True), ("Right left.", "", True), ("Right.", "", True),
            ("Alpha, right.", "", True), ("Alpha, right left.", "", True), ("Bravo, all the way down.", "", True),
            ("Alpha, right 3 left.", "alpha:right3", True), ("Alpha, right left 3.", "alpha:left3", True),
            ("Alpha, forward two.", "", False), ("Bravo, turn around.", "", False), ("Charlie, again.", "", False),
            ("Two more.", "", False), ("Get the top one.", "", False), ("You're right.", "", False),
            ("Hey Charlie, how are you?", "", False), ("Bravo!", "", False), ("Thank you.", "", False),
            # shots
            ("Delta, shoot left.", "delta:shoot-left", False), ("Bravo, shoot.", "bravo:shoot-forward", False),
            ("Alpha shoot left twice, Bravo shoot right.", "alpha:shoot-left2 bravo:shoot-right", False),
            ("Squad, shoot up.", "squad:shoot-up", False), ("Alpha, shoot left and go up two.", "alpha:shoot-left alpha:up2", False),
            ("Shoot left.", "", True), ("Shoot!", "", True),
            # the rest, with or without a name
            ("Stop.", "stop", False), ("Charlie, stop.", "charlie:stop", False), ("Everyone stop!", "squad:stop", False),
            ("No, no, no!", "stop", False), ("Alpha, no.", "alpha:stop", False),
            ("Undo.", "undo", False), ("Delta, undo.", "delta:undo", False), ("New map.", "new", False),
            ("Start over.", "restart", False), ("Hint.", "hint", False), ("Faster.", "faster", False),
            ("Stop listening.", "sleep", False), ("Wake up.", "wake", False),
        ]:
            with self.subTest(text=text):
                self.assertEqual(does(text), want)
                self.assertEqual(incomplete(text), short)

    def test_named(self):
        self.assertEqual(named("Bravo and Alpha, right two"), ["bravo", "alpha"])
        self.assertEqual(named("Squad, stop"), ["alpha", "bravo", "charlie", "delta"])
        self.assertEqual(named("Right two"), [])

    def test_whisper_spellings(self):
        """What Whisper wrote in tools/hear_test.py with the squad prompt."""
        for text, want in [("Alpha Rite III.", "alpha:right3"), ("Charlie Stomp", "charlie:stop"),
                           ("Charlie Stopper", "charlie:stop"), ("Charlie Stopp.", "charlie:stop"),
                           ("Charlie Shootwright,", "charlie:shoot-right"), ("Bravo left fives.", "bravo:left5"),
                           ("New Mays", "new"), ("I love fives", "")]:
            with self.subTest(text=text):
                self.assertEqual(does(text), want)

    def test_called(self):
        """A name on its own waits for the order in the next breath; an order or talk with a name in it is no call."""
        for text, want in [("Alpha.", ["alpha"]), ("Alpha?", ["alpha"]), ("Bravo and Charlie,", ["bravo", "charlie"]),
                           ("Delta, come in.", ["delta"]), ("Squad!", list(SQUAD)),
                           ("Alpha, stop.", []), ("Alpha, right.", []), ("Alpha, right three.", []),
                           ("Hey Charlie, how was your weekend?", []), ("Right three.", []), ("Hello.", [])]:
            with self.subTest(text=text):
                self.assertEqual(called(text), want)


class Meters(unittest.TestCase):
    def test_distances_in_meters(self):
        for text, want in [("Alpha, up five meters.", ["alpha:up5"]), ("Alpha, move up 5 meters.", ["alpha:up5"]),
                           ("Bravo, left 12 m.", ["bravo:left12"]), ("Bravo, left 12m.", ["bravo:left12"]),
                           ("Charlie, down twenty-five metres.", ["charlie:down25"]),
                           ("Delta, right forty meters.", ["delta:right40"]), ("Squad, up a meter.", ["squad:up1"]),
                           ("Alpha, right one meter, then up two meters.", ["alpha:right1", "alpha:up2"]),
                           ("Alpha, move five meters up.", ["alpha:up5"]), ("Alpha, up three.", ["alpha:up3"]),
                           ("Alpha, up 99 meters.", ["alpha:up40"]), ("up five meters", []),
                           ("I'll be there in twenty five minutes.", [])]:
            with self.subTest(text=text):
                self.assertEqual([describe(a) for a in parse(text)], want)


class BotLines(unittest.TestCase):
    def check_answer(self, text):
        """An answer to an order ("Roger, moving two meters.") says the order back, but heard by the microphone it moves no
        one: not alone, nor straight after a soldier's name (voicemaze.py doesn't join a name to "firing"); and it is
        taken out of what the microphone heard."""
        import botvoice
        self.assertEqual(parse(text), [])
        if "firing" not in text.lower():
            self.assertEqual(parse("Bravo, " + text), [])
        self.assertEqual(botvoice.without_bot_lines(text), "")
        self.assertEqual(botvoice.without_bot_lines(text + " Alpha, left three."), "Alpha, left three.")

    def test_bot_never_says_a_command(self):
        """The bot's lines could reach the microphone: none of them may steer it."""
        import botvoice
        for kind, lines in botvoice.LINES.items():
            for line in lines:
                with self.subTest(line=line):
                    if kind.startswith("ack_"):
                        self.check_answer(line)
                    else:
                        self.assertEqual(parse_words(line), [])

    def test_made_recordings_never_heard_as_a_command(self):
        """What Whisper heard from each recording made by tools/make_voice.py must not steer the bot either."""
        import json
        import botvoice
        manifest = botvoice.VOICE_DIR / "lines.json"
        if not manifest.exists():
            self.skipTest("no lines made")
        for kind, entries in json.loads(manifest.read_text(encoding="utf-8"))["lines"].items():
            for e in filter(None, entries):
                with self.subTest(heard=e["heard"]):
                    if kind.startswith("ack_"):
                        self.check_answer(e["heard"])
                    else:
                        self.assertEqual(parse_words(e["heard"]), [])

    def test_answers_taken_out_however_whisper_writes_them(self):
        import botvoice
        for heard, left in [("Rodger, moving 2.", ""), ("Roger moving to", ""), ("Copy that, firing.", ""),
                            ("Roger, moving 12 meters.", ""), ("Roger, moving two metres.", ""),
                            ("Roger, moving 5m.", ""),
                            ("Roger, moving three meters. Bravo, up two meters.", "Bravo, up two meters."),
                            ("Roger, moving three. Bravo, up two.", "Bravo, up two."),
                            ("Bravo, up two. Roger, firing!", "Bravo, up two."),
                            ("Charlie, fire left twice.", "Charlie, fire left twice."),
                            ("Charlie, keep moving.", "Charlie, keep moving.")]:
            with self.subTest(heard=heard):
                self.assertEqual(botvoice.without_bot_lines(heard), left)

    def test_a_changed_line_is_not_played_from_its_old_recording(self):
        import json
        import tempfile
        import botvoice
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(botvoice.made_lines(d, {"a": ["Hi!"]}), {})          # nothing made yet
            (d / "a-0.wav").write_bytes(b"RIFF")
            (d / "a-1.wav").write_bytes(b"RIFF")
            (d / "lines.json").write_text(json.dumps({"lines": {"a": [
                {"text": "Hi!", "file": "a-0.wav"}, {"text": "Old line", "file": "a-1.wav"},
                {"text": "Gone", "file": "a-2.wav"}, None]}}), encoding="utf-8")
            made = botvoice.made_lines(d, {"a": ["Hi!", "New line", "Gone", "Never made"], "b": ["Bye"]})
            self.assertEqual(made, {("a", 0): d / "a-0.wav"})


if __name__ == "__main__":
    unittest.main()
