"""Picture Studio's "Upscaled Art 4x" (the owner, 2026-12-09: "make sure picture studio can have the upscaled art
too"): while `with upscaled_art(folder):` is on, the patcher's drawing code draws every picture 4x, each cell cut
from the bundled 4x art (art4) and placed at 4x its place, so the picture keeps the game's layout exactly. A picture
with no 4x art (or not exactly 4x) is enlarged smoothly (.resized), never in square blocks. Text, shading and blends
over a whole screen are drawn at the game's size inside `suspended()` and then enlarged smoothly.

The export size: SIZE_KEY / SIZE_LABEL beside the patcher's other sizes; the margin is drawn 4x too."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from picture_kit import upscaled_art as ua

UPSCALE = ua.FACTOR
MAX_PIXELS = 16_000_000             # 4x art bigger than this (e.g. Virtual Families' people sheets) is never decoded
                                    # whole: its cells are enlarged smoothly instead (memory: pure Python RGBA)
SIZE_KEY = "art4"
SIZE_LABEL = "Upscaled Art 4x"
SIZE_HELP = ("Upscaled Art 4x (drawn from the game art the patcher ships redrawn 4x, as the Picture tab's Upscaled "
             "Art shows the game)")
_state: dict | None = None          # {"folder", "listing", "images"} while on


@contextmanager
def upscaled_art(folder):
    """with upscaled_art(<the patcher's bundled art folder>): ... -- drawing below is 4x with the 4x art."""
    global _state
    before = _state
    _state = {"folder": Path(folder), "listing": ua.read_listing(Path(folder)), "images": {}}
    try:
        yield
    finally:
        _state = before


@contextmanager
def suspended():
    """Game-size drawing inside an upscaled_art block (to enlarge the whole result afterwards)."""
    global _state
    before, _state = _state, None
    try:
        yield
    finally:
        _state = before


def upscaling() -> int:
    """4 while upscaled_art is on, else 1."""
    return UPSCALE if _state is not None else 1


def art4(name: str, small):
    """The 4x version of game picture `name` (whose game-size picture is `small`): the bundled art when it is
    exactly 4x, else `small` enlarged smoothly."""
    state = _state
    k = ua.key(name)
    cached = state["images"].get(k)
    if cached is not None:
        return cached
    big = None
    entry = ua.lookup(state["listing"], name)
    if entry is not None and entry.get("upscaled", [0, 0])[0] * entry.get("upscaled", [0, 0])[1] > MAX_PIXELS:
        entry = None
    if entry is not None:
        try:
            big = type(small).from_png((state["folder"] / entry["file"]).read_bytes())
        except Exception:
            big = None
    if big is None or (big.width, big.height) != (small.width * UPSCALE, small.height * UPSCALE):
        big = small.resized(small.width * UPSCALE, small.height * UPSCALE)
    state["images"][k] = big
    return big


def cut4(name: str, sheet, rect: tuple):
    """The 4x picture of `rect` (left, top, right, bottom in game pixels) of sheet `name` (a sheet whose 4x art is
    over MAX_PIXELS: just that cell, enlarged smoothly)."""
    left, top, right, bottom = rect
    entry = ua.lookup(_state["listing"], name)
    if entry is not None and entry.get("upscaled", [0, 0])[0] * entry.get("upscaled", [0, 0])[1] > MAX_PIXELS:
        return enlarged(sheet.sub(left, top, right - left, bottom - top))
    return art4(name, sheet).sub(left * UPSCALE, top * UPSCALE, (right - left) * UPSCALE, (bottom - top) * UPSCALE)


def enlarged(image):
    """A whole game-size picture made 4x, smoothly."""
    return image.resized(image.width * UPSCALE, image.height * UPSCALE)
