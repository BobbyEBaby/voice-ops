"""Makes the squad's lines in a natural, human-sounding voice, once, ahead of time: a soldier on the radio.

Kokoro (Callers' older voice) reads a few sentences in the squad's voice (bot_voice in local.json, am_michael if not
set: of the male voices tried, the most like a grown man talking, at about 112 Hz; am_onyx is deeper, 85 Hz).
Qwen3-TTS Base (Callers' newer voice model, Apache 2.0, already on disk) takes only the character of that voice (its
speaker embedding, not Kokoro's flatter delivery) and says every line in botvoice.LINES with its own rhythm and
intonation, "!" and all. The sharpest highs are taken down a little. Each line is made three times. Whisper checks that each take says the line, takes
that run long are dropped, and of the rest the one nearest the voice's usual pitch is kept, so all the lines sound
like one speaker.

    C:\\Users\\<you>\\Callers\\runtime\\python\\python.exe -s tools\\make_voice.py [--voice am_puck] [--takes 3]
                                                                                 [--missing]

Writes voice\\<kind>-<n>.wav, voice\\lines.json (which file says which line; the game plays a file only while its line
in botvoice.LINES is unchanged, and Kokoro says the rest) and voice\\sample.wav (every line, one after another, to
listen to). Takes a few minutes on the graphics card. A game already running keeps its old lines until it restarts.
--missing makes only the lines with no recording (new, or changed since), nearest the pitch of those already made, and
keeps the rest just as they are.
"""
import wave
import argparse
import difflib
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import settings  # noqa: E402

settings.use_callers()
import paths  # noqa: E402  (Callers)

os.environ.setdefault("HF_HOME", str(paths.HF_HOME))

import numpy as np  # noqa: E402

import botvoice  # noqa: E402

SR = 24000
OUT = botvoice.VOICE_DIR
REFERENCE = "Contact, east side. We're in position behind the wall, waiting on your word. Ready when you are."
LEVEL = 0.085       # RMS: about Kokoro's 0.09


def trim(a):
    """Cuts the silence at both ends, keeping 30 ms before the first sound and 120 ms after the last."""
    hop = SR // 100
    n = len(a) // hop
    if n < 3:
        return a
    e = np.sqrt(np.mean(a[:n * hop].reshape(n, hop) ** 2, axis=1))
    loud = np.flatnonzero(e > max(0.004, float(e.max()) * 0.05))
    if not len(loud):
        return a
    a = a[max(0, (loud[0] - 3) * hop):min(len(a), (loud[-1] + 13) * hop)].copy()
    fade = np.linspace(0, 1, hop // 2, dtype=np.float32)
    a[:len(fade)] *= fade
    a[-len(fade):] *= fade[::-1]
    return a


def soften(a):
    """Takes the edge off: everything above about 4 kHz (sibilance, hiss) 4 dB down, the rest as it was."""
    from scipy.signal import butter, sosfiltfilt
    low = sosfiltfilt(butter(2, 4000, fs=SR, output="sos"), a).astype(np.float32)
    return low + 0.6 * (a - low)


def level(a):
    rms = float(np.sqrt(np.mean(a ** 2))) or 1.0
    return (a * min(LEVEL / rms, 0.97 / (float(np.abs(a).max()) or 1.0))).astype(np.float32)


def spoken(text):
    """What the model is given: the line as it is ("Incoming!" said sharply, a question with its "?")."""
    return text


def words(text):
    """Lower case, letters only, a run of one letter as one ("Wheee" and Whisper's "We" are then close)."""
    w = [re.sub(r"(.)\1+", r"\1", w) for w in re.findall(r"[a-z']+", text.lower())]
    return " ".join(x for x in w if x != "z")


def says(heard, text):
    """Whisper heard (near enough) the line. "Zzz" is not counted: Whisper leaves it out."""
    return difflib.SequenceMatcher(None, words(heard), words(text)).ratio() >= 0.6


def longest(text):
    """Seconds a take of this line may run: longer means the model held a sound or paused oddly."""
    return 1.2 + 0.12 * len(text)


def pitch(a):
    """Median pitch, in semitones above 100 Hz, or None when too little of it is voiced."""
    import librosa
    f0, voiced, _ = librosa.pyin(a, fmin=60, fmax=500, sr=SR, frame_length=1024)
    f = f0[voiced & ~np.isnan(f0)]
    return float(12 * np.log2(np.median(f) / 100)) if len(f) >= 5 else None


def read_wav(path):
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


def main():
    ap = argparse.ArgumentParser(description="Makes the bot's lines in a natural voice.")
    ap.add_argument("--voice", default=settings.BOT_VOICE, help="the Kokoro voice whose character it takes")
    ap.add_argument("--takes", type=int, default=3, help="takes of each line to choose from")
    ap.add_argument("--missing", action="store_true",
                    help="make only the lines with no recording yet (new or changed), and keep the others as they are")
    args = ap.parse_args()

    import torch
    from faster_qwen3_tts import FasterQwen3TTS

    import ears
    import speech  # Callers

    t0 = time.time()
    OUT.mkdir(exist_ok=True)
    ref_path = OUT / "reference.wav"
    ref_path.write_bytes(botvoice.to_wav(speech.Speech().say(REFERENCE, args.voice, 1.0), SR))
    tts = FasterQwen3TTS.from_pretrained(str(paths.VOICE_MODEL))
    whisper = ears.Ears(use_prompt=False)
    print(f"models loaded in {time.time() - t0:.0f}s", flush=True)

    def take(text, seed):
        torch.manual_seed(seed)
        wavs, sr = tts.generate_voice_clone(text=spoken(text), language="English", ref_audio=str(ref_path),
                                            ref_text=REFERENCE, xvec_only=True, append_silence=False,
                                            max_new_tokens=int(longest(text) * 12) + 12)
        a = np.asarray(wavs[0], dtype=np.float32)
        if sr != SR:
            import librosa
            a = librosa.resample(a, orig_sr=sr, target_sr=SR)
        a = level(soften(trim(a)))
        heard = whisper.transcribe(speech.to16k(a))
        ok = says(heard, text) and len(a) / SR <= longest(text)
        return {"audio": a, "seed": seed, "heard": heard, "ok": ok, "pitch": pitch(a) if ok else None}

    have = botvoice.made_lines() if args.missing else {}       # (kind, i): its recording, kept as it is
    try:
        before = json.loads((OUT / "lines.json").read_text(encoding="utf-8")).get("lines", {})
    except (OSError, ValueError):
        before = {}
    takes, n = {}, 0
    for kind, lines in botvoice.LINES.items():
        for i, text in enumerate(lines):
            n += 1
            seed = 1000 * n                 # each line its own seeds, the same whichever lines are made
            if (kind, i) in have:
                continue
            got = [take(text, seed + k) for k in range(args.takes)]
            while not any(t["ok"] for t in got) and len(got) < 3 * args.takes:
                got.append(take(text, seed + len(got)))
            takes[(kind, i)] = got
            good = [t for t in got if t["ok"]]
            print(f"{kind}-{i}: {text!r}: {len(good)} of {len(got)} takes good"
                  + ("" if good else f" (heard {[t['heard'] for t in got]})"), flush=True)

    # the voice's usual pitch: the recordings kept, if any (new lines are to sound like them), else all the good takes
    kept_pitch = [p for p in (pitch(read_wav(f)) for f in have.values()) if p is not None]
    pitches = kept_pitch or [t["pitch"] for got in takes.values() for t in got if t["ok"] and t["pitch"] is not None]
    usual = float(np.median(pitches)) if pitches else 0.0
    manifest = {"made": time.strftime("%Y-%m-%d %H:%M"), "voice": args.voice, "model": Path(paths.VOICE_MODEL).name,
                "lines": {}}
    sample, kept, chosen = [], set(), []
    for kind, lines in botvoice.LINES.items():
        for i in range(len(lines)):
            if (kind, i) in have:            # kept: its entry and file as they were
                f = have[(kind, i)]
                kept.add(f.name)
                manifest["lines"].setdefault(kind, []).append(before[kind][i])
                sample += [read_wav(f), np.zeros(int(SR * 0.45), np.float32)]
                continue
            got = takes[(kind, i)]
            good = [t for t in got if t["ok"]]
            entry = None
            if good:
                best = min(good, key=lambda t: abs(t["pitch"] - usual) if t["pitch"] is not None else 99)
                if best["pitch"] is not None:
                    chosen.append(100 * 2 ** (best["pitch"] / 12))
                name = f"{kind}-{i}.wav"
                (OUT / name).write_bytes(botvoice.to_wav(best["audio"], SR))
                kept.add(name)
                entry = {"text": botvoice.LINES[kind][i], "file": name, "seed": best["seed"], "heard": best["heard"]}
                sample += [best["audio"], np.zeros(int(SR * 0.45), np.float32)]
            manifest["lines"].setdefault(kind, []).append(entry)
    for old in OUT.glob("*-*.wav"):
        if old.name not in kept:
            old.unlink()
    (OUT / "lines.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    if sample:
        (OUT / "sample.wav").write_bytes(botvoice.to_wav(np.concatenate(sample), SR))
    if chosen:
        lo, mid, hi = np.percentile(chosen, [10, 50, 90])
        print(f"pitch of the lines kept: {mid:.0f} Hz, most between {lo:.0f} and {hi:.0f} Hz", flush=True)
    total = sum(len(v) for v in botvoice.LINES.values())
    print(f"{len(kept) - len(have)} lines made, {len(have)} kept: {len(kept)} of {total} recorded, in "
          f"{time.time() - t0:.0f}s; listen to {OUT / 'sample.wav'}", flush=True)


if __name__ == "__main__":
    main()
