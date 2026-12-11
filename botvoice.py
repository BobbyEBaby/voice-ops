"""The bot's voice: a few short lines, each made once and kept.

The lines are made ahead of time in a natural voice by tools/make_voice.py (Qwen3-TTS, Callers' newer voice model),
into voice/. A line with no file there (never made, or changed since) is said by Kokoro (Voice, below) instead, made
when the game starts.

No line contains a word the game would take as a command (left, up, stop, back, go, again, one, new map, roll ...),
nor one that sounds like one ("whoa" is stop): the page keeps listening while the bot talks, so that nothing the
player says then is lost, and the microphone may hear the bot. What it hears of the bot is taken out
(without_bot_lines), and could not steer it anyway. The answers to orders ("Roger, moving two meters.", "Copy, firing!") are
the exception: they say the order back, but never with a name or a way, so heard back they move nobody; and they are
taken out by their shape as well, however Whisper writes them ("Rodger, moving 2.").
"""
import io
import json
import re
import sys
import threading
import wave
from pathlib import Path

import numpy as np

import settings

VOICE_DIR = Path(__file__).resolve().parent / "voice"
SR = 24000                  # Kokoro's samples a second

# The squad's lines are part of the battle: the match server shows them in the soldiers' speech bubbles, and picks
# which one a soldier says (relay/battle.py). Here they are made in the squad's voice and played.
sys.path.insert(0, str(Path(__file__).resolve().parent / "relay"))
from battle import LINES  # noqa: E402


def made_lines(folder=VOICE_DIR, lines=None):
    """{(kind, i): wav path} for each line tools/make_voice.py made whose text is still the same in LINES."""
    lines = LINES if lines is None else lines
    try:
        made = json.loads((folder / "lines.json").read_text(encoding="utf-8")).get("lines", {})
    except (OSError, ValueError):
        return {}
    out = {}
    for kind, texts in lines.items():
        entries = made.get(kind) or []
        for i, text in enumerate(texts):
            e = entries[i] if i < len(entries) else None
            if e and e.get("text") == text and (folder / e.get("file", "")).is_file():
                out[(kind, i)] = folder / e["file"]
    return out


def _phrase(text):
    """A pattern for a line said with any punctuation (or none) between its words."""
    words = re.findall(r"[a-z']+", text.lower())
    return r"\b" + r"[\W_]+".join(re.escape(w) for w in words) + r"\b[.!?,;:]*" if words else None


def bot_speech(folder=VOICE_DIR):
    """Everything the bot says, as Whisper may write it: each line, and what Whisper heard from its recording."""
    texts = {t for lines in LINES.values() for t in lines}
    try:
        made = json.loads((folder / "lines.json").read_text(encoding="utf-8")).get("lines", {})
        texts |= {e["heard"] for entries in made.values() for e in entries if e and e.get("heard")}
    except (OSError, ValueError):
        pass
    patterns = sorted({p for p in map(_phrase, texts) if p}, key=len, reverse=True)   # longest first
    return re.compile("|".join([_answer_pattern()] + patterns), re.I)


def _answer_pattern():
    """An answer to an order as Whisper may write it (battle.LINES "ack_..."): "Roger, moving two meters.", "Rodger, moving
    2", "Copy that, firing!", "Wilco." A player has no reason to say "roger" or "copy" to the squad."""
    import commands
    nums = sorted(set(commands.NUMBERS) | set(commands.SOUNDALIKE) | commands.ONE_SOUNDALIKE, key=len, reverse=True)
    number = r"(?:\d+|" + "|".join(nums) + r")(?:[\W_]*(?:meters?|metres?|m))?\b"      # "two meters", "5m"
    return (r"\b(?:roger|rodger|copy|copied|wilco)(?:[\W_]+that)?\b[.!?,;:]*"
            r"(?:[\W_]*(?:moving[\W_]+out|moving|firing|holding|taking[\W_]+cover|on[\W_]+my[\W_]+way|"
            r"beginning[\W_]+(?:the[\W_]+|a[\W_]+)?sweep)\b[.!?,;:]*"
            r"(?:[\W_]*" + number + r"[.!?,;:]*)?)?")


_BOT_SPEECH = None


def without_bot_lines(text):
    """What the microphone heard, minus anything the bot itself said ("Got him! Left one." -> "Left one."). Only ever
    takes out the bot's lines, and none has a command in it, so nothing said to steer the bot is lost."""
    global _BOT_SPEECH
    if _BOT_SPEECH is None:
        _BOT_SPEECH = bot_speech()
    return re.sub(r"^[\s.,!?;:]+", "", re.sub(r"\s+", " ", _BOT_SPEECH.sub(" ", text))).strip()


class Voice:
    """Kokoro (Apache 2.0, on the processor). A voice is one of Kokoro's ("am_michael") or a mix of two
    ("am_michael+am_onyx:0.3": 30% of the second)."""

    def __init__(self):
        settings.need("Kokoro (the squad's stand-in voice)", settings.KOKORO_MODEL, settings.KOKORO_FROM)
        from kokoro_onnx import Kokoro
        self.kokoro = Kokoro(str(settings.KOKORO_MODEL), str(settings.KOKORO_VOICES))

    def _style(self, voice):
        if "+" not in voice:
            return voice
        a, rest = voice.split("+", 1)
        b, w = (rest.split(":") + ["0.5"])[:2]
        return self.kokoro.get_voice_style(a) * (1 - float(w)) + self.kokoro.get_voice_style(b) * float(w)

    def say(self, text, voice="am_michael", speed=1.0):
        """The text spoken: float32 audio, SR samples a second."""
        text = re.sub(r"\s+", " ", re.sub(r"[\"“”*_#`]", "", text)).strip()
        if not text:
            return np.zeros(0, np.float32)
        lang = "en-gb" if voice[:1] == "b" else "en-us"
        samples, _ = self.kokoro.create(text, voice=self._style(voice), speed=speed, lang=lang)
        return np.asarray(samples, np.float32)


def to16k(audio):
    """Kokoro's 24 kHz to the 16 kHz Whisper hears (for the tests, which speak commands to it)."""
    return np.interp(np.arange(0, len(audio), SR / 16000), np.arange(len(audio)), audio).astype(np.float32)


class BotVoice:
    def __init__(self):
        self.speech = Voice()
        self.made = made_lines()
        self.cache = {}
        self.lock = threading.Lock()        # one line at a time through Kokoro
        # changes whenever the lines do, so the page never plays a line it fetched before they were remade
        stamp = (VOICE_DIR / "lines.json").stat().st_mtime_ns if self.made else 0
        self.version = f"{len(self.made)}-{stamp}"

    def wav(self, key, i):
        """The line as a WAV file (24 kHz mono), or None if there is no such line."""
        lines = LINES.get(key)
        if not lines or not 0 <= i < len(lines):
            return None
        with self.lock:
            if (key, i) not in self.cache:
                if (key, i) in self.made:
                    self.cache[(key, i)] = self.made[(key, i)].read_bytes()
                else:
                    audio = self.speech.say(lines[i], settings.BOT_VOICE, settings.BOT_SPEED)
                    self.cache[(key, i)] = to_wav(audio, SR)
            return self.cache[(key, i)]

    def make_all(self):
        for key, lines in LINES.items():
            for i in range(len(lines)):
                self.wav(key, i)


def to_wav(audio, sr):
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return buf.getvalue()
