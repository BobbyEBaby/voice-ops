"""Gives Voice Ops' own Python the packages it needs from a Callers install on this PC, instead of downloading them
(install.ps1 -SeedFrom). Run it with Callers' Python:

    <Callers>\\runtime\\python\\python.exe -s setup\\seed_packages.py <Voice Ops>\\runtime\\python\\Lib\\site-packages
                                                                      [--pip-only]

For each package in setup\\requirements-torch.txt and setup\\requirements.txt, which must be installed there at the
pinned version, the files its install record (RECORD) lists are hard-linked into the target: no extra disk space on
the same drive (copied if not). Scripts outside site-packages are left out; the game runs none of them. --pip-only
does the same for pip alone (whatever version Callers has), which get-pip.py would otherwise download.
"""
import os
import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

SETUP = Path(__file__).resolve().parent


def pinned():
    out = []
    for name in ("requirements-torch.txt", "requirements.txt"):
        for line in (SETUP / name).read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*([A-Za-z0-9_.\-]+)==(\S+)", line)
            if m:
                out.append((m.group(1), m.group(2)))
    return out


def main():
    target = Path(sys.argv[1]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    wanted = [("pip", metadata.version("pip"))] if "--pip-only" in sys.argv else pinned()
    wrong, files = [], 0
    for name, version in wanted:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            wrong.append(f"{name} (not installed)")
            continue
        if dist.version != version:
            wrong.append(f"{name} {dist.version} (Voice Ops wants {version})")
            continue
        for f in dist.files or []:
            if f.parts and f.parts[0] == "..":
                continue
            src, dst = Path(f.locate()), target / f
            if not src.is_file() or dst.exists():
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)
            files += 1
    if wrong:
        raise SystemExit("   Callers' Python doesn't have these at the right version: " + "; ".join(wrong))
    print(f"   {', '.join(n for n, _ in wanted) if len(wanted) == 1 else f'{len(wanted)} packages'} from Callers "
          f"({files} files linked)", flush=True)


if __name__ == "__main__":
    main()
