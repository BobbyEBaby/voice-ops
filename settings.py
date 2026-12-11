"""Where Voice Ops finds its Python and models, and its settings.

Voice Ops needs Python with PyTorch, Whisper large-v3-turbo (its ears, on the graphics card) and Kokoro (the squad's
voice for any line not recorded in voice/). setup\\install.ps1 (install-voiceops.bat) puts them all in runtime\\ inside
this folder. A PC that has Callers installed can do without: then Voice Ops uses Callers' Python and models, read from
the Callers folder and never changed (Callers updates itself from git each time it starts). Its own install, if there
is one, comes first.

Callers is looked for in your user folder, where its installer puts it. Elsewhere: set VOICEMAZE_CALLERS, or put
{"callers": "D:/Games/Callers"} in local.json next to this file. local.json may also set "bot_voice" (any Kokoro voice,
e.g. "am_michael": the recorded voice takes its character from it), "bot_speed" (Kokoro's pace) and "relay" (below).
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCAL = HERE / "local.json"
RUNTIME = HERE / "runtime"                 # Voice Ops' own install (setup\install.ps1)


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError as e:
        raise SystemExit(f"{path.name} is not valid JSON: {e}")


LOCAL_SETTINGS = _read_json(LOCAL)
CALLERS = Path(os.environ.get("VOICEMAZE_CALLERS") or LOCAL_SETTINGS.get("callers") or Path.home() / "Callers")
BOT_VOICE = LOCAL_SETTINGS.get("bot_voice", "am_michael")   # a grown man's voice, 112 Hz (tools/make_voice.py)
BOT_SPEED = float(LOCAL_SETTINGS.get("bot_speed", 1.0))

# The online match server, which runs the battle for two players who find each other by a match code (relay/, on
# Fly.io: the app voiceops-mine-relay, in iad). Set here, every copy of the game has it; "relay" in local.json (or
# VOICEOPS_RELAY) overrides it, and "" there means none: then the other player joins over this PC's own network
# instead (README: "On one network").
RELAY_DEFAULT = "wss://voiceops-mine-relay.fly.dev"
RELAY = os.environ.get("VOICEOPS_RELAY", LOCAL_SETTINGS.get("relay", RELAY_DEFAULT))

# ---- the models -------------------------------------------------------------------------------------------------------
# the files each must have, to count as there (the installer checks the same, by size)
WHISPER_FILES = ("config.json", "generation_config.json", "model.safetensors", "preprocessor_config.json",
                 "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "added_tokens.json",
                 "normalizer.json", "special_tokens_map.json")


def _callers_path(key, default):
    """A Callers path: its local.json's, if it names one (relative to the Callers folder), else its install's."""
    v = _read_json(CALLERS / "local.json").get(key) if (CALLERS / "local.json").exists() else None
    if v is None:
        return CALLERS / "runtime" / default
    p = Path(v)
    return p if p.is_absolute() else CALLERS / p


def _pick(own, theirs, ok):
    """Voice Ops' own copy if it is there, else Callers', else (to name in the error) Voice Ops' own; and whose."""
    if ok(own):
        return own, "Voice Ops"
    if ok(theirs):
        return theirs, "Callers"
    return own, None


WHISPER, WHISPER_FROM = _pick(RUNTIME / "models" / "whisper-large-v3-turbo",
                              _callers_path("whisper", "models/whisper-large-v3-turbo"),
                              lambda d: all((d / n).is_file() for n in WHISPER_FILES))
(KOKORO_MODEL, KOKORO_VOICES), KOKORO_FROM = _pick(
    (RUNTIME / "models" / "kokoro" / "kokoro-v1.0.onnx", RUNTIME / "models" / "kokoro" / "voices-v1.0.bin"),
    (_callers_path("kokoro_model", "models/kokoro/kokoro-v1.0.onnx"),
     _callers_path("kokoro_voices", "models/kokoro/voices-v1.0.bin")),
    lambda pair: all(p.is_file() for p in pair))
NOT_INSTALLED = ("Voice Ops isn't installed yet: double-click install-voiceops.bat in the Voice Ops folder (it downloads "
                 "about 5 GB), then start the game again.")

os.environ.setdefault("HF_HUB_OFFLINE", "1")     # everything is on disk already; never fetch anything mid-game
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def need(what, path, found_in):
    """Stops with a clear message if a model isn't anywhere."""
    if found_in is None:
        raise SystemExit(f"{what} was not found ({path}). {NOT_INSTALLED}")


def use_callers():
    """Makes Callers' own modules importable, for the tools that need Callers itself (tools/make_voice.py records the
    squad's lines with Callers' natural voice model). The game itself never needs this."""
    if not (CALLERS / "hearing.py").exists():
        raise SystemExit(f"Callers was not found at {CALLERS}. This tool needs it; say where it is in local.json "
                         '({"callers": "C:/path/to/Callers"}).')
    if str(CALLERS) not in sys.path:
        sys.path.append(str(CALLERS))
