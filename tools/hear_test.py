"""Checks the bot's ears on spoken commands, without a microphone: Kokoro says each command in a few voices, the audio
goes through the same turn detector and Whisper as the game's, in 100 ms packets like the page sends, and the words
are parsed. Prints what was heard, what was understood (parse_words: "Left." is understood, though a soldier only
moves when named, with a way and a number), and how long Whisper took.

    runtime\\python\\python.exe -s tools\\hear_test.py [--no-prompt]      (or Callers' Python)
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import botvoice  # noqa: E402
import commands  # noqa: E402
import ears  # noqa: E402

CASES = [
    ("Left.", "left"), ("Right.", "right"), ("Up.", "up"), ("Down.", "down"), ("Stop!", "stop"),
    ("Go left.", "left"), ("Left three.", "left3"), ("Go up two.", "up2"), ("Three steps right.", "right3"),
    ("All the way down.", "down!"), ("Left, then up.", "left up"), ("Down, then right, then up.", "down right up"),
    ("Undo.", "undo"), ("New maze.", "new"), ("Hint.", "hint"), ("Turn around.", "back"), ("Forward.", "forward"),
    ("Start over.", "restart"), ("Right four.", "right4"), ("Faster.", "faster"), ("Wait!", "stop"),
    ("North.", "up"), ("West.", "left"), ("One step down.", "down1"), ("Keep going.", "forward"),
    ("Shoot left.", "shoot-left"), ("Shoot right.", "shoot-right"), ("Shoot up.", "shoot-up"),
    ("Shoot down.", "shoot-down"), ("Shoot!", "shoot-forward"), ("Fire left.", "shoot-left"),
    ("Shoot left twice.", "shoot-left2"),
    # the squad: a name first
    ("Alpha, right three.", "alpha:right3"), ("Bravo, shoot left.", "bravo:shoot-left"), ("Charlie, up two.", "charlie:up2"),
    ("Delta, down one.", "delta:down1"), ("Squad, left four.", "squad:left4"), ("Alpha and Bravo, down two.", "alpha+bravo:down2"),
    ("Charlie, stop.", "charlie:stop"), ("Delta, shoot up twice.", "delta:shoot-up2"),
    ("Alpha right two, Bravo up one.", "alpha:right2 bravo:up1"), ("Everyone, stop!", "squad:stop"),
    ("Bravo, left five.", "bravo:left5"), ("Charlie, shoot right.", "charlie:shoot-right"),
]
VOICES = ["am_michael", "af_bella", "bf_emma", "am_adam"]
PACKET = 1600


def heard(e, det, audio16k):
    """Every turn the detector finds in this audio, written down."""
    audio = np.concatenate([np.zeros(4800, np.float32), audio16k, np.zeros(16000, np.float32)])
    out, times = [], []
    det.reset()
    for i in range(0, len(audio), PACKET):
        for kind, utt in det.feed(audio[i:i + PACKET]):
            if kind == "end":
                t0 = time.time()
                out.append(e.transcribe(utt))
                times.append(time.time() - t0)
    return out, times


def main():
    use_prompt = "--no-prompt" not in sys.argv
    t0 = time.time()
    e = ears.Ears(use_prompt=use_prompt)
    voice = botvoice.Voice()
    det = e.detector()
    print(f"loaded in {time.time() - t0:.1f}s; Whisper prompt {'on' if use_prompt else 'off'}")
    e.transcribe(np.zeros(16000, np.float32))          # the first run on the card is slow; not counted

    ok = total = 0
    times = []
    misses = []
    for voice_name in VOICES:
        for text, want in CASES:
            audio = botvoice.to16k(voice.say(text, voice_name, 1.0))
            texts, ts = heard(e, det, audio)
            times += ts
            got = " ".join(commands.describe(a) for t in texts for a in commands.parse_words(t))
            total += 1
            if got == want:
                ok += 1
            else:
                misses.append(f"  {voice_name:11} said {text!r:28} heard {texts!r} -> {got!r} (wanted {want!r})")
    print(f"\n{ok}/{total} commands understood")
    print("\n".join(misses) or "  no misses")
    if times:
        print(f"Whisper: median {1000 * float(np.median(times)):.0f} ms, slowest {1000 * max(times):.0f} ms")

    # noise and silence must never move anyone
    rng = np.random.default_rng(1)
    junk = {"silence": np.zeros(32000, np.float32),
            "hiss": (rng.standard_normal(32000) * 0.02).astype(np.float32),
            "thump": np.concatenate([np.zeros(8000), np.sin(np.arange(1600) / 4) * np.exp(-np.arange(1600) / 300),
                                     np.zeros(16000)]).astype(np.float32)}
    for name, audio in junk.items():
        texts, _ = heard(e, det, audio)
        acts = [a for t in texts for a in commands.parse_words(t)]
        print(f"{name}: heard {texts!r} -> {'MOVED ' + str(acts) if acts else 'nothing, good'}")


if __name__ == "__main__":
    main()
