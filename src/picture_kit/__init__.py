"""The picture kit: the upscaling code every patcher (Fish & Plant Tycoon, Virtual Villagers 1-5, Virtual Families
1-2) runs byte for byte (the owner, 2026-12-09: "all chats need to coordinate so they have the same upscaling
implementation, code etc!!!"). The Fish & Plant Tycoon Fix Patcher owns it; the other patchers copy this folder
unchanged and keep only game-specific code outside it.

  waifu2x.py       waifu2x 2x / 4x with transparency kept (Picture Studio's waifu2x sizes, the art builder)
  upscaled_art.py  the Upscaled Art art: making it, bundling it (lossless smaller PNGs) and installing it (SHA-256)
  studio.py        Picture Studio's "Upscaled Art 4x": pictures drawn from the 4x art at 4x the game's layout
  styles.py        the Upscaling tab's (was "Picture"; the owner, 2026-12-11) three styles, the AI 4K Filter's Strength (kit v5) and the "Sharp Picture.ini"
  filter_preview.py  (kit v6) the Picture tab's live preview: a CPU copy of sharp_picture.hlsl and its tkinter pane;
                   each game gives a preview_scene hook (its contract is in that file's docstring)
  hd_art.py        (kit 7.3) a game picture from the shipped HD art (listing.json v1) for the patcher's windows
  native/common/   (kit v2, beside the patcher's src) the DLL side, copied to each patcher's native/common:
                   sharp_picture.h/.hlsl (AI 4K Filter and its Strength, Pixel-Sharp, sp_read_style (Style= and
                   Strength=), sp_start_upscaled_art) and
                   upscaled_art.h/.hlsl (the Upscaled Art drawing; each game's .c gives only its hook addresses)

Rules: never edit a copy; change the owner's copy, raise KIT_VERSION, run "python -m picture_kit" (rewrites
SHA256SUMS), then copy the folder to every patcher. Each patcher's test checks the folder against SHA256SUMS.
The kit imports nothing from the patcher: pictures are the patcher's RGBA image objects (width, height, data: bytes
RGBA rows; cls(width, height[, data]); cls.from_png(bytes); .to_png(); .resized(w, h); .sub(x, y, w, h)).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

KIT_VERSION = "7.4"   # 7.4: sharp_picture.h SP_FLIP_MODEL (opt-in flip-model present; FP Fish only). 7.3: hd_art.py (HD art in the patcher's windows), the preview's "Preview size:" label
HERE = Path(__file__).resolve().parent
SUMS = "SHA256SUMS"
NATIVE = ("sharp_picture.h", "sharp_picture.hlsl", "upscaled_art.h", "upscaled_art.hlsl")    # in native/common


class PictureError(Exception):
    """A picture that cannot be drawn or read, in words for the player (each patcher's own PictureError is this)."""


def _digest(path: Path) -> str:
    """SHA-256 of a text file with CRLF read as LF (git's line-ending conversion changes nothing)."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def file_hashes() -> dict:
    """{file name: SHA-256} of every kit file (SHA256SUMS itself and caches left out), then the native files
    ("native/common/<name>", from the patcher's native/common beside its src)."""
    out = {p.name: _digest(p) for p in sorted(HERE.iterdir())
           if p.is_file() and p.name != SUMS and p.suffix in (".py", ".md")}
    native = HERE.parents[1] / "native" / "common"
    for name in NATIVE:
        out[f"native/common/{name}"] = _digest(native / name)
    return out


def sums_text() -> str:
    lines = [f"KIT_VERSION {KIT_VERSION}"] + [f"{digest}  {name}" for name, digest in file_hashes().items()]
    return "\n".join(lines) + "\n"
