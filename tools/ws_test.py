"""Talks to a running Voice Maze the way the page does: streams spoken commands (made by Kokoro) over the websocket as
100 ms microphone packets, in real time, and prints what the game heard and how long after the speech ended.

    runtime\\python\\python.exe -s tools\\ws_test.py      (with voicemaze.py running; or Callers' Python)
"""
import asyncio
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import aiohttp  # noqa: E402
import numpy as np  # noqa: E402

import botvoice  # noqa: E402

URL = "ws://127.0.0.1:8330/ws"
SAYINGS = ["Alpha, left three, then up two.", "Stop!", "Right three.", "Bravo, shoot left.", "Hello there, how are you?",
           "Squad, right two."]


async def main():
    voice = botvoice.Voice()
    clips = [(text, botvoice.to16k(voice.say(text, "am_michael", 1.0))) for text in SAYINGS]
    async with aiohttp.ClientSession() as http, http.ws_connect(URL) as ws:
        while True:
            m = await ws.receive_json(timeout=120)
            if m["type"] == "ready":
                break
        print("connected; the game is ready")
        events = asyncio.Queue()

        async def reader():
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    await events.put((time.time(), msg.json()))
        task = asyncio.create_task(reader())

        failures = 0
        for text, audio in clips:
            audio = np.concatenate([np.zeros(3200, np.float32), audio, np.zeros(12800, np.float32)])
            pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
            speech_end = None
            for i in range(0, len(pcm), 1600):
                await ws.send_bytes(pcm[i:i + 1600].tobytes())
                if speech_end is None and i + 1600 >= 3200 + len(audio) - 12800:
                    speech_end = time.time()
                await asyncio.sleep(0.1)          # real time, as a microphone would
            seen = []
            heard = None
            deadline = time.time() + 5
            while time.time() < deadline and heard is None:
                try:
                    t, m = await asyncio.wait_for(events.get(), 0.5)
                except asyncio.TimeoutError:
                    continue
                seen.append(m["type"])
                if m["type"] in ("heard", "idle"):
                    heard = (t, m)
            if heard and heard[1]["type"] == "heard":
                t, m = heard
                acts = " ".join(a["kind"] if a["kind"] != "move" else
                                f"{a['dir']}{a['steps'] or ''}{'!' if a['far'] else ''}" for a in m["actions"])
                print(f"said {text!r:30} heard {m['text']!r:30} -> {acts or ('(needs a name or a number)' if m.get('incomplete') else '(no command)'):16} "
                      f"{1000 * (t - speech_end):.0f} ms after speech ended (events {seen})")
            else:
                failures += 1
                print(f"said {text!r:30} -> nothing came back (events {seen})")
        task.cancel()
        print("\nall sayings answered" if not failures else f"\n{failures} sayings got no answer")


if __name__ == "__main__":
    asyncio.run(main())
