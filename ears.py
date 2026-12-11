"""The squad's ears: Silero voice-activity detection finds each spoken command in the microphone's audio, and Whisper
large-v3-turbo, on the graphics card, writes it down. Tuned for commands: a short pause ends one, so a "Stop!" acts at
once, and a single short word like "up" counts. Where the models are: settings.py.
"""
import collections
import re
import threading
import warnings

import numpy as np
import torch
import transformers
from silero_vad import load_silero_vad
from transformers import WhisperForConditionalGeneration, WhisperProcessor

import settings

transformers.logging.set_verbosity_error()
warnings.filterwarnings("ignore", category=FutureWarning)

SR = 16000              # samples a second, as the page sends them
STEP = 512              # samples Silero judges at a time (32 ms)
SPEECH_P = 0.5          # Silero's score above which a step sounds like speech ...
QUIET_P = 0.35          # ... and below which it sounds quiet (in between: neither, so a turn doesn't end mid-word)
START_STEPS = 2         # speech this many steps in a row starts a turn
LEAD_IN = 10            # steps kept from just before a turn started, so its first sound isn't cut off (320 ms)
END_SILENCE = 0.4       # seconds of quiet that end a command
MIN_SPEECH = 0.12       # a turn with less speech than this was a blip, not words

# Whisper is told what it is listening to. Only a description, never a list of the words themselves: given a list, it
# can write the list back when it hears a cough, and the bot would set off.
PROMPT = "Someone giving short orders out loud to a squad of four soldiers, called by the radio alphabet."
# what Whisper writes for breath, clicks and silence
JUNK = re.compile(r"[\W_]*((thank you|thanks)( (so much|very much|for watching))?|you|bye|uh+|um+|hmm+|mm+)?[\W_]*",
                  re.I)


class Turns:
    """Finds each spoken turn in microphone audio (float32, 16 kHz, in packets of any size). feed() gives
    ("start", None) when speech begins, then ("end", audio) once it has been quiet for END_SILENCE, or ("cancel", None)
    if there was too little speech in it to be words."""

    def __init__(self, vad):
        self.vad = vad
        self.end_steps = max(1, int(END_SILENCE * SR / STEP))
        self.min_steps = max(1, int(MIN_SPEECH * SR / STEP))
        self.reset()

    def reset(self):
        self.vad.reset_states()
        self.waiting = np.zeros(0, np.float32)       # less than a step, till the next packet
        self.before = collections.deque(maxlen=LEAD_IN)
        self.turn = None                             # the steps of the turn under way; None between turns
        self.voiced = 0                              # speech steps: in a row before a turn, in all during one
        self.quiet = 0                               # quiet steps in a row, during a turn

    def feed(self, pcm):
        out = []
        audio = np.concatenate([self.waiting, np.asarray(pcm, np.float32)])
        whole = len(audio) // STEP
        for k in range(whole):
            step = audio[k * STEP:(k + 1) * STEP]
            with torch.no_grad():
                p = self.vad(torch.from_numpy(step.copy()), SR).item()
            if self.turn is None:
                self.before.append(step)
                self.voiced = self.voiced + 1 if p > SPEECH_P else 0
                if self.voiced >= START_STEPS:
                    self.turn, self.quiet = list(self.before), 0
                    out.append(("start", None))
                continue
            self.turn.append(step)
            if p > SPEECH_P:
                self.voiced += 1
            self.quiet = self.quiet + 1 if p < QUIET_P else 0
            if self.quiet >= self.end_steps:
                said = np.concatenate(self.turn)
                words = self.voiced >= self.min_steps
                self.turn, self.voiced, self.quiet = None, 0, 0
                self.before.clear()
                self.vad.reset_states()
                out.append(("end", said) if words else ("cancel", None))
        self.waiting = audio[whole * STEP:]
        return out


class Ears:
    def __init__(self, use_prompt=True):
        settings.need("Whisper (the squad's ears)", settings.WHISPER, settings.WHISPER_FROM)
        if not torch.cuda.is_available():
            raise SystemExit("PyTorch can't see an NVIDIA graphics card, which Voice Ops needs to hear you. Update the "
                             "NVIDIA driver (580 or newer) and start the game again.")
        where = str(settings.WHISPER)
        self.processor = WhisperProcessor.from_pretrained(where)
        self.model = WhisperForConditionalGeneration.from_pretrained(where, dtype=torch.float16).to("cuda").eval()
        self.vad = load_silero_vad()
        self.lock = threading.Lock()        # one turn at a time through Whisper
        self.prompt_ids = None
        if use_prompt:
            try:
                self.prompt_ids = self.processor.get_prompt_ids(PROMPT, return_tensors="pt").to("cuda")
            except Exception as e:          # an older or newer transformers without prompts: plain Whisper
                print(f"[maze] Whisper prompt not used: {e}", flush=True)

    def detector(self):
        """A turn detector for one microphone."""
        return Turns(self.vad)

    @torch.no_grad()
    def transcribe(self, audio16k):
        feats = self.processor(audio16k, sampling_rate=SR, return_tensors="pt").input_features.to("cuda", torch.float16)
        kw = {"prompt_ids": self.prompt_ids} if self.prompt_ids is not None else {}
        with self.lock:
            ids = self.model.generate(feats, language="en", task="transcribe", max_new_tokens=48, **kw)
        text = self.processor.batch_decode(ids, skip_special_tokens=True)[0].strip()
        if text.startswith(PROMPT):         # some versions of transformers hand the prompt back with the words
            text = text[len(PROMPT):].strip()
        return "" if JUNK.fullmatch(text) else text
