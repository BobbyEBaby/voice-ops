"""A copy of Voice Ops for the other player: VoiceOps.zip, next to this folder.

    python tools\\make_copy.py

The game, with the online match server's address that settings.py gives, and its installer: on their PC they unzip it
and double-click install-voiceops.bat, which downloads what it needs (about 5 GB: Python, PyTorch, Whisper, Kokoro)
into its runtime\\ folder. They don't need Callers. Left out: this PC's runtime\\ (its own install, if any, and the
game window's profile), logs, certificate and local.json.
"""
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import settings  # noqa: E402

SKIP_DIRS = {"runtime", "logs", "cert", "__pycache__", ".git", ".claude"}
SKIP_FILES = {"local.json"}


def main():
    out = HERE.parent / "VoiceOps.zip"
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(HERE.rglob("*")):
            rel = p.relative_to(HERE)
            if p.is_dir() or rel.parts[0] in SKIP_DIRS or set(rel.parts) & SKIP_DIRS or p.name in SKIP_FILES:
                continue
            z.write(p, Path("VoiceMaze") / rel)
            n += 1
    print(f"{out} ({n} files, {out.stat().st_size / 1e6:.1f} MB)")
    print(f"online server: {settings.RELAY_DEFAULT or '(none set in settings.py: they can only join on your network)'}")
    if settings.RELAY != settings.RELAY_DEFAULT:
        print(f"note: this PC uses {settings.RELAY} (local.json or VOICEOPS_RELAY), which the copy does not have")


if __name__ == "__main__":
    main()
