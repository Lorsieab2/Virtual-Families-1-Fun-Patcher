"""FACE SPOTS: the reviewed list of the light spots on the faces that are skin (the owner, 2026-12-11: "Make sure all
light spots are covered on the face!!!", "Look at the hair color first and note its shape" and "use learning to
paint the right pixels!!!"; earlier, 2026-12-10: "the eye whites are already correct so the rest of the light pixels
are skin").

On a toned head every light pixel of the face is skin.  Only the eye whites and irises, the pupils, the brows and
lashes, the lips, and real hair (and glasses or ornaments) stay the game's own color.  The forehead pass
(skin_masks_from_descriptions.FOREHEAD_LIGHT) left the orange-tan strips at the temples, sideburns and hairline, the
cream rims beside the eyes and the yellow or orange dots along the jaw and cheek outline light on Ebony: the mask
builder's grow rule refuses a pixel more colorful than the head's base skin, as possible orange or blond hair, even on
a head whose hair is black, brown, gray or white.

tools/skin_face_spots_propose.py found them, hair first, then with a small learned classifier
(tools/skin_pixel_classifier.py), and every proposed cell was looked at, zoomed, on Ebony before and after; a cell
with any doubtful proposal was left out whole.  The list below is what that review kept: per game, (sheet,
row, column): "y:x0-x1,x2 ..." in the cell (row y, the columns x0 to x1 and x2).  skin_masks_from_descriptions.py
tones them last of the head passes, and tools/vf1_skin_masks.py keeps them from the eye-white and old-head rules, as
it does the forehead list.
"""
from __future__ import annotations

import numpy as np

from skin_face_spots_list import FACE_SPOTS  # noqa: F401  (the reviewed list: what the by-eye review kept)


def pixels(text: str):
    """[(x, y), ...] of a list entry "y:x0-x1,x2 ..."."""
    out = []
    for run in text.split():
        y, xs = run.split(":")
        for part in xs.split(","):
            if "-" in part:
                a, b = part.split("-")
                out.extend((x, int(y)) for x in range(int(a), int(b) + 1))
            else:
                out.append((int(part), int(y)))
    return out


def text_of(points) -> str:
    """The list entry of [(x, y), ...]: rows top to bottom, runs of columns joined."""
    rows: dict[int, list[int]] = {}
    for x, y in points:
        rows.setdefault(int(y), []).append(int(x))
    out = []
    for y in sorted(rows):
        xs = sorted(set(rows[y]))
        parts, start, prev = [], xs[0], xs[0]
        for x in xs[1:] + [None]:
            if x is not None and x == prev + 1:
                prev = x
                continue
            parts.append(f"{start}-{prev}" if prev > start else f"{start}")
            if x is not None:
                start = prev = x
        out.append(f"{y}:{','.join(parts)}")
    return " ".join(out)


def listed(game: str, sheet: str, r: int, c: int, shape) -> np.ndarray:
    """The listed pixels of one head cell (bool, `shape`: the cell's height, width)."""
    out = np.zeros(shape[:2], bool)
    for x, y in pixels(FACE_SPOTS.get(game, {}).get((sheet, r, c), "")):
        out[y, x] = True
    return out


def sheet(game: str, name: str, shape) -> np.ndarray:
    """The listed pixels of a whole head sheet (bool, `shape`: the sheet's height, width)."""
    import skin_masks_from_descriptions as D
    out = np.zeros(shape[:2], bool)
    for (s, r, c) in FACE_SPOTS.get(game, {}):
        if s == name:
            sl = D.cell(out, name, r, c)
            out[sl] |= listed(game, name, r, c, out[sl].shape)
    return out
