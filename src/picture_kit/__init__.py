"""The picture kit: the upscaling code every patcher (Fish & Plant Tycoon, Virtual Villagers 1-5, Virtual Families
1-2) runs byte for byte (the owner, 2026-12-09: "all chats need to coordinate so they have the same upscaling
implementation, code etc!!!"). The Fish & Plant Tycoon Fix Patcher owns it; the other patchers copy this folder
unchanged and keep only game-specific code outside it.

  waifu2x.py       waifu2x 2x / 4x with transparency kept (Picture Studio's waifu2x sizes, the art builder)
  upscaled_art.py  the Upscaled Art art: making it, bundling it (lossless smaller PNGs) and installing it (SHA-256)
  studio.py        Picture Studio's "Upscaled Art 4x": pictures drawn from the 4x art at 4x the game's layout
  styles.py        the Picture tab's three styles and the "Sharp Picture.ini" text

Rules: never edit a copy; change the owner's copy, raise KIT_VERSION, run "python -m picture_kit" (rewrites
SHA256SUMS), then copy the folder to every patcher. Each patcher's test checks the folder against SHA256SUMS.
The kit imports nothing from the patcher: pictures are the patcher's RGBA image objects (width, height, data: bytes
RGBA rows; cls(width, height[, data]); cls.from_png(bytes); .to_png(); .resized(w, h); .sub(x, y, w, h)).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

KIT_VERSION = 1
HERE = Path(__file__).resolve().parent
SUMS = "SHA256SUMS"


class PictureError(Exception):
    """A picture that cannot be drawn or read, in words for the player (each patcher's own PictureError is this)."""


def file_hashes() -> dict:
    """{file name: SHA-256} of every kit file (SHA256SUMS itself and caches left out)."""
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(HERE.iterdir())
            if p.is_file() and p.name != SUMS and p.suffix in (".py", ".md")}


def sums_text() -> str:
    lines = [f"KIT_VERSION {KIT_VERSION}"] + [f"{digest}  {name}" for name, digest in file_hashes().items()]
    return "\n".join(lines) + "\n"
