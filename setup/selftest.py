"""A check of Voice Ops' own install (install.ps1 runs it last): every package loads, PyTorch runs on the graphics card,
the models are in runtime\\models, and the squad hears a command: Kokoro says "Alpha, right three", and it goes
through the turn detector and Whisper into an order, as at the microphone. About 20 seconds.

    runtime\\python\\python.exe -s setup\\selftest.py
"""
import importlib
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
bad = []


def check(what, ok, detail=""):
    print(f"   {'ok  ' if ok else 'FAIL'} {what}{(': ' + detail) if detail else ''}", flush=True)
    if not ok:
        bad.append(what)
    return ok


def main():
    for mod in ("numpy", "aiohttp", "torch", "transformers", "silero_vad", "kokoro_onnx", "onnxruntime"):
        try:
            importlib.import_module(mod)
            check(f"package {mod}", True)
        except Exception as e:
            check(f"package {mod}", False, f"{type(e).__name__}: {e}")
    if bad:
        return

    import torch
    if check("PyTorch sees the graphics card", torch.cuda.is_available(),
             torch.cuda.get_device_name(0) if torch.cuda.is_available() else "no NVIDIA card it can use"):
        try:                                # an old card is seen, but PyTorch has nothing that runs on it
            x = torch.ones(256, device="cuda")
            check("PyTorch runs on it", float((x * 2).sum()) == 512.0)
        except Exception as e:
            check("PyTorch runs on it", False, f"{type(e).__name__}: {str(e)[:160]}")

    import settings
    check("Whisper in runtime\\models", settings.WHISPER_FROM == "Voice Ops", str(settings.WHISPER))
    check("Kokoro in runtime\\models", settings.KOKORO_FROM == "Voice Ops", str(settings.KOKORO_MODEL))
    if bad:
        return

    import numpy as np

    import botvoice
    import commands
    import ears
    t0 = time.time()
    e = ears.Ears()
    voice = botvoice.Voice()
    audio = botvoice.to16k(voice.say("Alpha, right three.", "am_michael", 1.0))
    audio = np.concatenate([np.zeros(4800, np.float32), audio, np.zeros(16000, np.float32)])
    det, heard = e.detector(), []
    for i in range(0, len(audio), 1600):            # 100 ms packets, as the page sends them
        for kind, said in det.feed(audio[i:i + 1600]):
            if kind == "end":
                heard.append(e.transcribe(said))
    got = " ".join(commands.describe(a) for t in heard for a in commands.parse(t))
    check("the squad hears \"Alpha, right three\"", got == "alpha:right3",
          f"heard {heard!r} -> {got or 'no order'} ({time.time() - t0:.0f} s)")


main()
print()
if bad:
    print(f"   Self-test: {len(bad)} problem(s): {', '.join(bad)}")
    sys.exit(1)
print("   Self-test: all good.")
