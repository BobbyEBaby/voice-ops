"""Whisper large-v3-turbo, the squad's ears, from Hugging Face into runtime\\models (install.ps1 runs this with Voice
Ops' own Python; it fetches Kokoro itself).

    runtime\\python\\python.exe -s setup\\fetch_models.py [--check] [--seed <Callers folder>]

Pinned to the revision Voice Ops was made with, and each file checked by size. Run it again to carry on after a cut-off
download. --check only says whether it is all there (exit code 0 or 1). --seed links (or copies) the files from a
Callers install on this PC instead of downloading them.
"""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "runtime" / "models"
os.environ["HF_HOME"] = str(ROOT / "runtime" / "hf")
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ.pop("HF_HUB_OFFLINE", None)

REPO, REVISION = "openai/whisper-large-v3-turbo", "41f01f3fe87f28c78e2fbf8b568835947dd65ed9"
FOLDER = MODELS / "whisper-large-v3-turbo"
FILES = {"added_tokens.json": 34648, "config.json": 1256, "generation_config.json": 3772, "merges.txt": 493869,
         "model.safetensors": 1617824864, "normalizer.json": 52666, "preprocessor_config.json": 340,
         "special_tokens_map.json": 2186, "tokenizer.json": 2710337, "tokenizer_config.json": 282843,
         "vocab.json": 1036558}


def missing():
    return [n for n, size in FILES.items() if not ((FOLDER / n).is_file() and (FOLDER / n).stat().st_size == size)]


def seed(callers):
    """Hard links to Callers' copy (no extra disk space; a copy if it is on another drive)."""
    src = Path(callers) / "runtime" / "models" / "whisper-large-v3-turbo"
    FOLDER.mkdir(parents=True, exist_ok=True)
    for n in missing():
        s, d = src / n, FOLDER / n
        if s.is_file() and s.stat().st_size == FILES[n]:
            d.unlink(missing_ok=True)
            try:
                os.link(s, d)
            except OSError:
                shutil.copy2(s, d)


def main():
    args = sys.argv[1:]
    if "--check" in args:
        sys.exit(0 if not missing() else 1)
    if "--seed" in args:
        seed(args[args.index("--seed") + 1])
    if missing():
        from huggingface_hub import snapshot_download
        print(f"   downloading Whisper large-v3-turbo ({sum(FILES.values()) / 1e9:.1f} GB) from huggingface.co/{REPO}",
              flush=True)
        snapshot_download(REPO, revision=REVISION, allow_patterns=list(FILES), local_dir=FOLDER)
    still = missing()
    if still:
        raise SystemExit(f"   Whisper is still missing {', '.join(still)}: run the installer again.")
    print("   Whisper: in place", flush=True)


if __name__ == "__main__":
    main()
