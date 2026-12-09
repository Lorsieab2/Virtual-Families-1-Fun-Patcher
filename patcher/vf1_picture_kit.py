"""Virtual Families 1's side of the picture kit (picture_kit: the Fish and Plant Tycoon Fix Patcher's src/picture_kit,
copied byte for byte into src/picture_kit; the owner, 2026-12-09: "all chats need to coordinate so they have the same
upscaling implementation, code etc!!!"). The kit is never edited here: everything Virtual Families 1's own is in
this module.

* Where the kit is: src/picture_kit in a source checkout; beside the patcher's modules in a release ("Virtual
  Families 1 Fun Patcher Files\\picture_kit", tools/package_release.py).
* Where the bundled 4x art is (upscaled_art_folder): "vf1_upscaled_art" beside the patcher's modules in a release,
  assets\\vf1_upscaled_art in a source checkout (the Upscaled Art art set; its listing is the kit's upscaled_art.json).
  Picture Studio offers "Upscaled Art 4x" only while it is there.
* Art names (art_name): Picture Studio names a picture as the game folder does (its own path under Images, lower
  case) or "patcher:<path>" for a picture the patcher ships; the art's listing keys the latter "payload/<path under
  patcher\\payload>".
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import picture_kit
except ImportError:                                   # a source checkout: the kit is in src/
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    import picture_kit

from picture_kit import styles, studio, upscaled_art, waifu2x  # noqa: E402,F401

PictureError = picture_kit.PictureError
HERE = Path(__file__).resolve().parent
PAYLOAD = HERE / "payload"
ART_NAME = "vf1_upscaled_art"
# The people's sprite sheets are far too big to read whole at 4x (male_bodies00.png: 11648 x 18200): the kit's
# studio.MAX_PIXELS enlarges their cells smoothly instead.


def upscaled_art_folder() -> Path | None:
    """The bundled 4x art's folder, or None when this patcher has none."""
    for folder in (HERE / ART_NAME, HERE.parent / "assets" / ART_NAME):
        if (folder / upscaled_art.LISTING).is_file():
            return folder
    return None


def art_name(name: str) -> str:
    """The art listing's name of a picture Picture Studio draws."""
    if name.startswith("patcher:"):
        path = Path(name[len("patcher:"):])
        try:
            return "payload/" + path.resolve().relative_to(PAYLOAD.resolve()).as_posix()
        except ValueError:
            return path.name
    if name.startswith("root:"):
        return name[len("root:"):]
    name = name.replace("\\", "/")
    return name if name.lower().startswith("images/") else "images/" + name
