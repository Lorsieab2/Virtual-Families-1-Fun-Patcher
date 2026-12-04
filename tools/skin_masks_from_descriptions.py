#!/usr/bin/env python3
r"""Skin Tones for Virtual Families 1 and 2: fix the workbench's skin masks from the owner's outfit and head
descriptions (docs/skin-tones/outfit-and-head-descriptions.md), the same file in both VF patchers.

    skin_masks_from_descriptions.py --game VF1 --workbench "<the workbench's VF1 folder>"
        --images "<vanilla game>\Images" --out "<a new folder>"

Reads, never writes: the workbench's layers\<sheet>\Skin mask.png (white; its ALPHA is the skin) and the game's
sheets.  Writes a fixed copy of each mask, in the same form, to <out>\layers\<sheet>\Skin mask.png (every other
layer file is copied as it is), so the patcher's own mask tool (VF1 tools/vf1_skin_masks.py, VF2
runtime/tools/vf2_skin_masks_from_workbench.py) builds the shipped masks from <out> exactly as it does from the
workbench.  Also writes <out>\changes.json (every changed cell) and <out>\review list.txt (pixels left alone for
the owner to decide).

THE RULES (docs/skin-tones/fixing-masks-from-descriptions.md has them in plain words; RULES below maps each outfit or
head the owner described to them):
  * Bodies (bodies00, actions00, sit00 and that sex's column of highrez_bodies_final2): an outfit is a row; a pose
    is a column, and every outfit has the same body in the same pose.  ANATOMY: at each pixel of a pose, the share of
    the OTHER outfits whose mask is skin there.  Hands and the neck are skin in nearly all of them; the torso is
    cloth in nearly all of them (the owner: no one in VF is bare-chested).
      - HANDS_NECK: the upper body's skin is only the hands and the neck (anatomy core grown into this outfit's own
        skin colours); sleeves and shirt stop being skin.  ADD_HANDS: the same, only adding, for a mask that missed
        the hands.
      - TORSO_CLOTH: upper-body pixels almost never skin in other outfits are cloth.  PRINTS: small skin-coloured
        pieces where other outfits are cloth are prints; larger pieces are listed.  SOCKS: skin below white socks is
        a shoe.  SKIRT_CLOTH: lower-body skin that does not match the other outfits' skin there is cloth (sit sheets:
        listed instead).  FLAG_TORSO: listed, unchanged.  KEEP: the mask already matches the description.
      - Outfits the owner did not list: only tiny prints on the upper body are removed; larger pieces are listed.
  * Heads (heads00/10 and that sex's columns of bigheads00/10, young and old the same row): GROW_FACE adds skin where
    the owner named bare forehead, inside the face envelope of the other heads; GROW_SCALP adds a bald or shaved
    scalp in the top of the head.  Both grow only into the head's own skin material, never into grey, white, dark,
    or more coloured pixels (hair, eyes, brows, glasses, sticks).  The patcher's eye-white rule runs again after.
  * The carried baby (carrying.png row 0, cell 3): GROW_FACE on the face only; the swaddling stays cloth.
  Every change is only ADD or REMOVE of whole pixels; a pixel left alone keeps its mask value exactly (soft edges
  too).  Nothing outside the sheets' own opaque pixels is ever added.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import warnings
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

ANCHOR_DE = 0.08        # a hand seed: within this OKLab distance of the other outfits' skin at that very spot
NECK_SHARE = 0.2        # HANDS_NECK keeps the mask's own skin in the top fifth of the figure (the neck) ...
NECK_KEEP = 0.3         # ... where at least this share of the other outfits is skin
ADD_HANDS_HAS = 0.3     # ADD_HANDS only where the mask has under this share of the hands and neck
HAND_STEPS = 8          # HANDS_NECK: growth steps from the hand seeds
CORE_SHARE = 0.6        # hands and neck: skin in at least this share of the other outfits
RARE_SHARE = 0.12       # the torso and other always-cloth places: skin in under this share of the other outfits
PRINT_MAX = 12          # a rare-place piece of skin this small (pixels) is a print, larger ones are listed
PRINT_MAX_LISTED = 400  # on an outfit whose cloth the owner described, pieces up to this size are prints
TORSO_SHARE = 0.08      # TORSO_CLOTH: an upper-body pixel skin in under this share of the other outfits is cloth
RARE_PART = 0.8         # a piece is a rare-place piece when this share of it is in rare places
GROW_DE = 0.035         # GROW_FACE: OKLab distance to a skin colour of the head at about the same lightness
GROW_LIGHTER = 0.14     # ... a highlight may be this much lighter than the head's skin, on the same hue
GROW_HUE = 14.0         # ... within this many degrees of the head's skin hue
GROW_MIN_C = 0.035      # ... and at least this chroma (grey and white hair, eye whites never)
GROW_C_OVER = 0.01      # ... and no more chroma than the head's own skin (+ this): brows, orange and blond hair never
GROW_MIN_L = 0.5        # ... and never darker than this (dark hair, brows, pupils)
GROW_STEPS = 12         # ... reaching at most this many pixels from the skin it starts from
SCALP_SHARE = 0.6       # GROW_SCALP: only in the top 60% of the head
ENVELOPE = 0.3          # GROW_FACE: only where at least this share of the other heads (same sheet, same turn) is skin
GARMENT_BIN = 0.025     # GARMENTS: an outfit's colours, binned by this OKLab step in L, a and b
GARMENT_CLOTH = 0.7     # ... a colour this outfit leaves untoned in at least this share of its pixels is its cloth
OWN_BIN = 0.015         # ... the outfit's own hand and neck colours, binned this finely (and one bin around)
TORSO_CORE = 0.03       # ... the torso: upper-body places almost no other outfit shows as skin ...
TORSO_AWAY = 4          # ... at least this many pixels from where 20% of the others are skin (arms, neck)
GARMENT_SKIN = 0.6      # ... a colour this outfit tones in at least this share of its pixels is its skin
FEET_SHARE = 0.15       # ... the feet: the lowest share of the figure
GARMENT_ROUNDS = 8      # ... repeated until a round changes nothing (at most this many rounds)

# sheet: (columns, rows, kind); kind "body" (pose columns), "head", "baby"
LAYOUT = {
    "male_bodies00": (32, 50, "body"), "female_bodies00": (32, 50, "body"),
    "male_actions00": (15, 50, "body"), "female_actions00": (15, 50, "body"),
    "male_sit00": (9, 50, "body"), "female_sit00": (9, 50, "body"),
    "highrez_bodies_final2": (2, 50, "body"),
    "male_heads00": (12, 50, "head"), "male_heads10": (12, 50, "head"),
    "female_heads00": (12, 50, "head"), "female_heads10": (12, 50, "head"),
    "bigheads00": (6, 50, "head"), "bigheads10": (6, 50, "head"),
    "carrying": (13, 6, "baby"),       # square cells: VF1's sheet is 6 rows, VF2's 7 (cell() uses the width)
}


def sheet_columns(sheet: str, sex: str) -> list[int]:
    """The columns of `sheet` that draw `sex` ("m" or "f")."""
    cols = LAYOUT[sheet][0]
    if sheet.startswith(("male_", "female_")):
        return list(range(cols)) if sheet.startswith(sex == "m" and "male_" or "female_") else []
    if sheet == "highrez_bodies_final2":
        return [0] if sex == "m" else [1]
    if sheet.startswith("bigheads"):
        return [0, 1, 2] if sex == "m" else [3, 4, 5]
    return []


BODY_SHEETS = ("bodies00", "actions00", "sit00")
HEAD_SHEETS = ("heads00", "heads10")


def body_sheets(sex: str) -> list[str]:
    s = "male_" if sex == "m" else "female_"
    return [s + b for b in BODY_SHEETS] + ["highrez_bodies_final2"]


def head_sheets(sex: str) -> list[str]:
    s = "male_" if sex == "m" else "female_"
    return [s + h for h in HEAD_SHEETS] + ["bigheads00", "bigheads10"]


# ---- the rules: (sex, row) -> what the owner's description means.  Rows the owner did not list keep only the
# global torso rule (PRINTS at the small size).
RULES = {
    "VF1": {
        "bodies": {
            ("m", 0): (("KEEP",), "brown overalls and shirt, no shoes: the bare feet are skin (the mask has them)"),
            ("m", 18): (("HANDS_NECK",), "peach-pink shirt: cloth, per the no-bare-chest rule"),
            ("m", 30): (("TORSO_CLOTH", "SOCKS"), "Hawaiian shirt, tan pants, white socks: leg, neck and arms skin; shirt prints are cloth"),
            ("m", 39): (("HANDS_NECK",), "cream long-sleeved sweater with brown lines"),
            ("m", 43): (("HANDS_NECK",), "pale yellow shirt, orange vest, long brown pants"),
            ("m", 45): (("TORSO_CLOTH", "SOCKS"), "light camo shirt, cream pants, white socks: like man 30"),
            ("f", 3): (("FLAG_TORSO",), "orange-yellow sleeveless dress: arms and legs skin; the peach above the dress is not settled"),
            ("f", 10): (("FLAG_TORSO",), "orange shoulderless top (shoulders skin), green skirt: the shoulders' edge with the chest is not settled"),
            ("f", 16): (("ADD_HANDS", "PRINTS", "TORSO_CLOTH", "SKIRT_CLOTH"), "red bell-sleeved top, red and tan patterned long skirt, ballet flats"),
            ("f", 24): (("PRINTS", "TORSO_CLOTH", "SKIRT_CLOTH"), "orange top, peach skirt (cloth), long boots"),
            ("f", 28): (("FLAG_TORSO",), "sleeveless yellow top with an orange flower, orange bracelets, orange pants"),
            ("f", 29): (("PRINTS", "SKIRT_CLOTH", "FLAG_TORSO"), "white and yellow floral dress"),
            ("f", 48): (("PRINTS", "TORSO_CLOTH", "SOCKS"), "orange shirt, yellow shorts, short socks and shoes"),
        },
        "heads": {
            ("m", 24): ("GROW_FACE", "short hair, a small bit of forehead shows (skin)"),
            ("m", 27): ("GROW_FACE", "short hair, more forehead shows than man 24"),
            ("m", 47): ("GROW_SCALP", "all bald (whole scalp is skin)"),
            ("m", 48): ("GROW_SCALP", "mohawk with shaved sides (the shaved sides are skin)"),
            ("f", 0): ("GROW_FACE", "hair pulled back into a bun; everything in front of the bun is forehead (skin)"),
            ("f", 8): ("GROW_FACE", "bun, forehead skin, pink chopsticks keep their colour"),
            ("f", 38): ("GROW_FACE", "short orange hair in a bun; below the sloping hairline is skin"),
            ("f", 47): ("GROW_FACE", "as woman 38, bright yellow blonde"),
        },
        "baby": ("GROW_FACE", "the carried baby: only the face (and any bare hands) is skin"),
    },
    "VF2": {
        "bodies": {
            ("m", 2): (("KEEP",), "brown T-shirt, camo cargo shorts, sandals: lower legs and feet skin (the mask has them)"),
            ("m", 24): (("KEEP",), "mustard hooded jacket, olive shorts, white socks: lower legs skin (the mask has them)"),
            ("m", 34): (("KEEP",), "white T-shirt, the blue is a collar (cloth; the mask leaves it out)"),
            ("m", 38): (("KEEP",), "white jumpsuit, open collar: some chest skin (the mask has it)"),
            ("m", 49): (("HANDS_NECK",), "white suit, teal shirt: only neck and hands are skin"),
            ("f", 42): (("PRINTS",), "yellow top with a daisy, blue pants, sandals: the belly is NOT skin; feet skin"),
            ("f", 37): (("PRINTS", "SKIRT_CLOTH", "FLAG_TORSO"), "not listed (as seen): a dress with a peach and orange print; the print is cloth"),
        },
        "heads": {
            ("m", 42): ("KEEP", "short spikes: continuous hair, no scalp skin between them"),
            ("m", 46): ("GROW_SCALP", "bald, whole scalp skin"),
            ("m", 47): ("GROW_SCALP", "bald with glasses, whole scalp skin"),
            ("m", 48): ("GROW_FACE", "mohawk, shaved sides skin (the mask has the sides; the tan spikes are hair, so only the face envelope grows)"),
            ("f", 0): ("KEEP", "black bun; forehead skin in front of the bun, close to the eyebrows (the mask has it)"),
            ("f", 8): ("KEEP", "bun with red sticks: bun only, forehead skin (the mask has it)"),
            ("f", 17): ("KEEP", "bun with green sticks: bun only, forehead skin (the mask has it)"),
            ("f", 26): ("KEEP", "messy bun like woman 0 (forehead skin; the mask has it, and the fringe strands are hair), red earrings keep their colour"),
        },
        "baby": ("GROW_FACE", "the carried baby: only the face (and any bare hands) is skin"),
    },
}


# Seen while checking the results, not decided by any rule above: listed for the owner, left as they are.
NOTES = {
    "VF1": [
        ("male_bodies00", 18, 0, "the yellow-lit hands: in some frames a few pixels of a hand reaching far from the "
         "usual place stay unpainted; left as they are"),
        ("carrying", 0, 3, "the baby's pale yellow left cheek is not in the mask (too pale to tell from the swaddling's "
         "edge); left as it is"),
    ],
    "VF2": [
        ("male_heads00", 48, 0, "the light patches on the shaved side (side views) are outside the face envelope and "
         "touch the tan mohawk; left as they are"),
        ("male_heads10", 48, 0, "as male_heads00 row 48 (old head)"),
    ],
}


# ---- colour ---------------------------------------------------------------------------------------------------------

def oklab(rgb):
    x = np.asarray(rgb, np.float64) / 255.0
    lin = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    m1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                   [0.2119034982, 0.6806995451, 0.1073969566],
                   [0.0883024619, 0.2817188376, 0.6299787005]])
    m2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                   [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]])
    return np.cbrt(lin @ m1.T) @ m2.T


def components(mask: np.ndarray):
    """8-connected pieces of a boolean cell: a label array and the count."""
    lab = np.zeros(mask.shape, np.int32)
    n = 0
    h, w = mask.shape
    for y0, x0 in zip(*np.nonzero(mask)):
        if lab[y0, x0]:
            continue
        n += 1
        lab[y0, x0] = n
        q = deque([(y0, x0)])
        while q:
            y, x = q.popleft()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        q.append((yy, xx))
    return lab, n


def dilate(m: np.ndarray, steps: int = 1) -> np.ndarray:
    out = m.copy()
    for _ in range(steps):
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g
    return out


# ---- the operations (each on one cell: art RGBA, skin boolean; returns the new skin boolean) -----------------------

def hands_neck(art, skin, share_others, other_lab=None):
    """Skin is only the hands and neck: the anatomy core, seeded only where this outfit's colour is near the other
    outfits' skin at that very spot (ANCHOR_DE), grown pixel by pixel into touching pixels of nearly the same colour
    (GROW_DE from a neighbour already in), never more than 3 pixels outside the core; and the mask's
    own skin at the neck (the top NECK_SHARE of the figure, where other outfits are skin too) is kept."""
    opaque = art[..., 3] >= 128
    core = (share_others >= CORE_SHARE) & opaque
    lab = oklab(art[..., :3])
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    seeds = core & (chroma >= GROW_MIN_C) & (lab[..., 0] > 0.35)
    if other_lab is not None:
        seeds &= np.linalg.norm(lab - other_lab, axis=2) <= ANCHOR_DE
    ys = np.nonzero(opaque.any(1))[0]
    neck = np.zeros(opaque.shape, bool)
    if len(ys):
        neck[: ys[0] + int(NECK_SHARE * (ys[-1] - ys[0])) + 1] = True
    kept = skin & neck & (share_others >= NECK_KEEP)
    if not seeds.any():
        return kept, core
    out = seeds.copy()
    near = dilate(core, 3) & opaque
    h, w = out.shape
    for _ in range(HAND_STEPS):
        cand = dilate(out, 1) & near & ~out
        if not cand.any():
            break
        grown = np.zeros_like(out)
        for y, x in zip(*np.nonzero(cand)):
            y0, y1, x0, x1 = max(y - 1, 0), min(y + 2, h), max(x - 1, 0), min(x + 2, w)
            nb = out[y0:y1, x0:x1]
            if nb.any() and np.min(np.linalg.norm(lab[y0:y1, x0:x1][nb] - lab[y, x], axis=1)) <= GROW_DE:
                grown[y, x] = True
        if not grown.any():
            break
        out |= grown
    return out | kept, core


def other_skin_colour(art_sheet, skin_sheet, sheet, c, r):
    """Per pixel of pose column c: the median OKLab colour of the OTHER outfits that are skin there (NaN where
    none)."""
    cols, rows, _ = LAYOUT[sheet]
    h, w = art_sheet.shape[0] // rows, art_sheet.shape[1] // cols
    a = art_sheet[:rows * h, c * w:(c + 1) * w].reshape(rows, h, w, 4)
    k = skin_sheet[:rows * h, c * w:(c + 1) * w].reshape(rows, h, w).copy()
    k[r] = False
    lab = oklab(a[..., :3])
    lab[~k] = np.nan
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return np.nanmedian(lab, axis=0)


def grow_face(art, skin, allowed=None):
    """Add touching pixels of the head's own skin material (forehead, temples, scalp, shaved sides, highlights),
    only inside `allowed` (the face envelope, or a bald or shaved head's scalp zone), and never into dark hair, grey
    or white, or coloured things."""
    opaque = art[..., 3] >= 128
    if allowed is not None:
        opaque = opaque & (allowed | skin)
    if not skin.any():
        return skin
    lab = oklab(art[..., :3])
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    C = np.hypot(a, b)
    hue = np.degrees(np.arctan2(b, a))
    solid = skin & opaque & (C >= GROW_MIN_C)
    if solid.sum() < 6:
        return skin
    ref = lab[solid]
    hue0 = float(np.median(hue[solid]))
    c0 = float(np.median(C[solid]))
    lmax = float(np.percentile(L[solid], 98))
    cmax = float(np.percentile(C[solid], 98)) + GROW_C_OVER
    out = skin.copy()
    frontier = skin & opaque
    for _ in range(GROW_STEPS):
        cand = dilate(frontier, 1) & opaque & ~out
        if not cand.any():
            break
        ys, xs = np.nonzero(cand)
        p = lab[ys, xs]
        d = np.min(np.linalg.norm(p[:, None, :] - ref[None, :, :], axis=2), axis=1)
        dh = np.abs((hue[ys, xs] - hue0 + 180) % 360 - 180)
        same = d <= GROW_DE
        highlight = ((L[ys, xs] > lmax - 0.02) & (L[ys, xs] <= lmax + GROW_LIGHTER) & (dh <= GROW_HUE)
                     & (C[ys, xs] >= 0.5 * c0))
        ok = (same | highlight) & (C[ys, xs] >= GROW_MIN_C) & (dh <= 2 * GROW_HUE) & (L[ys, xs] >= GROW_MIN_L) & (C[ys, xs] <= cmax)
        grown = np.zeros_like(out)
        grown[ys[ok], xs[ok]] = True
        out |= grown
        frontier = grown
    return out


def scalp_zone(art):
    """A bald or shaved head's scalp: the top SCALP_SHARE of the head (never the lower face, where an old head's beard
    or stubble is facial hair)."""
    opaque = art[..., 3] >= 128
    ys = np.nonzero(opaque.any(1))[0]
    zone = np.zeros(opaque.shape, bool)
    if len(ys):
        zone[: ys[0] + int(SCALP_SHARE * (ys[-1] - ys[0])) + 1] = True
    return zone


def prints(skin, share_others, max_size, zone=None):
    """(skin without small rare-place pieces, list of larger rare-place pieces left as they are (size)); only pieces
    wholly inside `zone` when given."""
    rare = share_others < RARE_SHARE
    if zone is not None:
        rare = rare & zone
    lab, n = components(skin)
    out = skin.copy()
    left = []
    for k in range(1, n + 1):
        piece = lab == k
        size = int(piece.sum())
        if (piece & rare).sum() < RARE_PART * size:
            continue
        if size <= max_size:
            out &= ~piece
        else:
            left.append(size)
    return out, left


def torso_pieces(skin, share_others, upper):
    """Skin pixels in rare places of the upper body (where the other outfits are almost never skin): the count."""
    return int((skin & (share_others < RARE_SHARE) & upper).sum())


def upper_body(art, share_others):
    """The upper body of a pose: the rows above the hands' middle (the anatomy core below the top fifth of the
    figure: the hands hang at the hips)."""
    opaque = art[..., 3] >= 128
    ys = np.nonzero(opaque.any(1))[0]
    upper = np.zeros(opaque.shape, bool)
    if not len(ys):
        return upper
    top, bottom = ys[0], ys[-1]
    core = (share_others >= CORE_SHARE) & opaque
    cy = np.nonzero(core)[0]
    cy = cy[cy > top + 0.2 * (bottom - top)]
    hip = int(np.median(cy)) if len(cy) else int(top + 0.45 * (bottom - top))
    upper[:hip] = True
    return upper


def torso_cloth(skin, share_others, upper):
    """An outfit whose torso the owner described as cloth: every upper-body skin pixel where the other outfits are
    (almost) never skin is cloth."""
    return skin & ~(upper & (share_others < TORSO_SHARE))


def skirt_cloth(art, skin, upper, other_lab):
    """A patterned or skin-coloured skirt: lower-body skin stays only where its colour is near the other outfits' skin
    at that very spot (a leg showing through); the rest is the skirt's cloth."""
    d = np.linalg.norm(oklab(art[..., :3]) - other_lab, axis=2)
    near = d <= ANCHOR_DE        # NaN (no other outfit is skin there) compares False
    return skin & (upper | near)


def socks(art, skin):
    """Feet below white socks are shoes: a piece of skin lying lower than the white sock pixels it touches is
    removed."""
    lab = oklab(art[..., :3])
    C = np.hypot(lab[..., 1], lab[..., 2])
    h = skin.shape[0]
    white = (art[..., 3] >= 128) & (lab[..., 0] > 0.78) & (C < 0.04)
    white[: h // 2] = False
    lbl, n = components(skin)
    out = skin.copy()
    removed = 0
    for k in range(1, n + 1):
        piece = lbl == k
        touch = dilate(piece, 2) & white
        if not touch.any():
            continue
        if np.nonzero(piece)[0].mean() > np.nonzero(touch)[0].mean():
            out &= ~piece
            removed += int(piece.sum())
    return out


def colour_bins(lab, step):
    """Each pixel's OKLab colour as one bin number (`step` in L, a and b), and the bins per axis."""
    n = int(round(0.8 / step)) + 1
    q = lambda v, lo: np.clip(np.round((v - lo) / step), 0, n - 1).astype(np.int64)
    return (q(lab[..., 0], 0.0) * n + q(lab[..., 1], -0.4)) * n + q(lab[..., 2], -0.4), n


def grow_bins(present: np.ndarray, n: int) -> np.ndarray:
    """A set of colour bins (boolean, n**3) and every bin next to one (one step in L, a or b, or diagonally)."""
    g = present.reshape(n, n, n)
    out = g.copy()
    for dz in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                out |= np.roll(np.roll(np.roll(g, dz, 0), dy, 1), dx, 2)
    return out.reshape(-1)


def consistency(sheets, new_skin, soft_on, rounds=None):
    """THE OWNER'S RULES (2026-12-03), on every outfit row of every body sheet (bodies, actions, sit, highrez), after
    the description rules, round after round until a round changes nothing.  An outfit's OWN SKIN colours are the
    colours it tones at its anatomy hands and neck (other outfits >= CORE_SHARE skin there), over all its frames.
      * Clothes are never toned, and no torso is ever skin:
          - TORSO: a toned pixel of the upper body where almost no other outfit is skin (< TORSO_CORE) and at least
            TORSO_AWAY pixels from where a fifth of them are (so never an arm or the neck);
          - GARMENT: a toned pixel whose colour this outfit leaves untoned in most of its pixels over all its frames
            (>= GARMENT_CLOTH), that is not one of its own skin colours, and that is far from the other outfits' skin
            at that very spot (> ANCHOR_DE; where no other outfit is skin there, nothing tells, so it is left).
      * Bare hands and feet are toned in every frame of every animation (an untoned pixel, never in the torso,
        whose colour is one of the outfit's own skin colours and is toned in most of the outfit's pixels,
        >= GARMENT_SKIN):
          - HANDS: within 3 pixels of the anatomy hands and neck, and near the other outfits' skin there;
          - FEET: in the lowest FEET_SHARE of the figure (bare feet and sandals; shoes and socks are not the
            outfit's skin colours).
    "Toned" is any pixel the tone reaches: solid skin and VF2's soft edge (alpha 1..127).  A soft edge left without
    skin beside it once its skin was removed goes too.  Returns {(sheet, r, c): [torso, garment, hands, feet]}."""
    rounds = GARMENT_ROUNDS if rounds is None else rounds
    changed: dict = {}
    labs, coarse, fine = {}, {}, {}
    for sex in ("m", "f"):
        for sheet in body_sheets(sex):
            if sheet not in labs:
                labs[sheet] = oklab(sheets[sheet][0][..., :3]).astype(np.float32)
                coarse[sheet], nc = colour_bins(labs[sheet], GARMENT_BIN)
                fine[sheet], nf = colour_bins(labs[sheet], OWN_BIN)

    def columns(sex):
        """(sheet, c, others(r), strip of OKLab, strip of the original skin) for every pose of that sex."""
        for sheet in body_sheets(sex):
            art, _mask, skin = sheets[sheet]
            cols, rows, _ = LAYOUT[sheet]
            h, w = art.shape[0] // rows, art.shape[1] // cols
            for c in sheet_columns(sheet, sex):
                s, o = share_of_others(skin, art, sheet, c)
                tot_s, tot_o = s.sum(0), o.sum(0)
                yield (sheet, c, lambda r, s=s, o=o, ts=tot_s, to=tot_o: (ts - s[r]) / np.maximum(to - o[r], 1),
                       labs[sheet][:rows * h, c * w:(c + 1) * w].reshape(rows, h, w, 3),
                       skin[:rows * h, c * w:(c + 1) * w].reshape(rows, h, w))

    for _round in range(rounds):
        found = 0
        for sex in ("m", "f"):
            stats: dict = {}
            own: dict = {}
            for sheet, c, others_of, _strip, _k in columns(sex):
                art = sheets[sheet][0]
                toned = new_skin[sheet] | soft_on[sheet]
                for r in range(LAYOUT[sheet][1]):
                    sl = cell(art, sheet, r, c)
                    op = art[sl][..., 3] >= 128
                    st = stats.setdefault(r, np.zeros((2, nc ** 3), np.int64))
                    st[0] += np.bincount(coarse[sheet][sl][op & toned[sl]], minlength=nc ** 3)
                    st[1] += np.bincount(coarse[sheet][sl][op & ~toned[sl]], minlength=nc ** 3)
                    core = op & toned[sl] & (others_of(r) >= CORE_SHARE)
                    ob = own.setdefault(r, np.zeros(nf ** 3, bool))
                    ob[fine[sheet][sl][core]] = True
            frac = {r: st[0] / np.maximum(st[0] + st[1], 1) for r, st in stats.items()}   # toned share per colour
            own = {r: grow_bins(v, nf) for r, v in own.items()}
            for sheet, c, others_of, strip, kstrip in columns(sex):
                art = sheets[sheet][0]

                def near_others(r, m, lab):
                    """(pixels of m within ANCHOR_DE of the median of the OTHER outfits' skin there, pixels of m
                    where any other outfit is skin)."""
                    ys, xs = np.nonzero(m)
                    v = strip[:, ys, xs].copy()
                    k = kstrip[:, ys, xs].copy()
                    k[r] = False
                    v[~k] = np.nan
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        med = np.nanmedian(v, axis=0)
                    near, known = np.zeros_like(m), np.zeros_like(m)
                    near[ys, xs] = np.linalg.norm(lab[ys, xs] - med, axis=1) <= ANCHOR_DE
                    known[ys, xs] = k.any(0)
                    return near, known

                for r in range(LAYOUT[sheet][1]):
                    sl = cell(art, sheet, r, c)
                    a = art[sl]
                    op = a[..., 3] >= 128
                    if not op.any():
                        continue
                    lab = labs[sheet][sl]
                    f = frac[r][coarse[sheet][sl]]
                    ownskin = own[r][fine[sheet][sl]]
                    others = others_of(r)
                    toned = (new_skin[sheet][sl] | soft_on[sheet][sl]) & (a[..., 3] > 0)
                    zone = upper_body(a, others) & (others < TORSO_CORE) & ~dilate(others >= 0.2, TORSO_AWAY)
                    # removals: torso and garments
                    torso = toned & zone
                    cand = toned & ~torso & (1 - f >= GARMENT_CLOTH) & ~ownskin
                    garment = np.zeros_like(cand)
                    if cand.any():
                        near, known = near_others(r, cand, lab)
                        garment = cand & known & ~near
                    # additions: bare hands and feet
                    chroma = np.hypot(lab[..., 1], lab[..., 2])
                    skinlike = op & ~toned & ~zone & ownskin & (f >= GARMENT_SKIN) & (chroma >= GROW_MIN_C)
                    hz = skinlike & dilate((others >= CORE_SHARE) & op, 3)
                    hands = hz & near_others(r, hz, lab)[0] if hz.any() else np.zeros_like(hz)
                    ys = np.nonzero(op.any(1))[0]
                    fz = np.zeros_like(op)
                    fz[ys[-1] - int(FEET_SHARE * (ys[-1] - ys[0])):] = True
                    feet = skinlike & fz & ~hands
                    off = torso | garment
                    on = hands | feet
                    if off.any() or on.any():
                        new_skin[sheet][sl] = (new_skin[sheet][sl] & ~off) | on
                        soft_on[sheet][sl] &= ~(off | on)
                        t = changed.setdefault((sheet, r, c), [0, 0, 0, 0])
                        for i, m in enumerate((torso, garment, hands, feet)):
                            t[i] += int(m.sum())
                        found += int(off.sum() + on.sum())
        if not found:
            break
    # a soft edge whose skin was removed (by any rule) and has no skin beside it any more
    for sheet, (art, _mask, skin) in sheets.items():
        gone = skin & ~new_skin[sheet]
        if gone.any():
            halo = soft_on[sheet] & dilate(gone, 2) & ~dilate(new_skin[sheet], 1)
            soft_on[sheet] &= ~halo
    return changed


def consistency_check(sheets, new_skin, soft_on) -> list[int]:
    """The same tests, one round, on the final masks, changing nothing: [torso, garment, hands, feet] pixels still
    wrong (all must be 0)."""
    left = consistency(sheets, {s: v.copy() for s, v in new_skin.items()},
                       {s: v.copy() for s, v in soft_on.items()}, rounds=1)
    return [sum(v[i] for v in left.values()) for i in range(4)]


# ---- the run --------------------------------------------------------------------------------------------------------

def load(workbench: Path, images: Path, sheet: str):
    art = np.array(Image.open(images / f"{sheet}.png").convert("RGBA"))
    mpath = workbench / "layers" / sheet / "Skin mask.png"
    mask = np.array(Image.open(mpath).convert("RGBA"))
    if mask.shape[:2] != art.shape[:2]:
        raise SystemExit(f"{sheet}: the mask is not the sheet's size")
    return art, mask


def cell(a, sheet, r, c):
    cols, rows, _ = LAYOUT[sheet]
    h, w = a.shape[0] // rows, a.shape[1] // cols
    if sheet == "carrying":           # square cells; VF1's sheet is 6 rows, VF2's 7
        h = w
    return (slice(r * h, (r + 1) * h), slice(c * w, (c + 1) * w))


def share_of_others(skin_sheet, art, sheet, c):
    """Per pixel of pose column c: the share of the other outfits' masks that are skin (and how many are opaque)."""
    cols, rows, _ = LAYOUT[sheet]
    h, w = skin_sheet.shape[0] // rows, skin_sheet.shape[1] // cols
    s = skin_sheet[:rows * h, c * w:(c + 1) * w].reshape(rows, h, w).astype(np.int32)
    o = (art[:rows * h, c * w:(c + 1) * w, 3] >= 128).reshape(rows, h, w).astype(np.int32)
    return s, o


def run(game: str, workbench: Path, images: Path, out: Path) -> dict:
    rules = RULES[game]
    record = {"game": game, "changes": [], "review": []}
    sheets = {}
    for sheet in LAYOUT:
        art, mask = load(workbench, images, sheet)
        sheets[sheet] = (art, mask, mask[..., 3] >= 128)
    new_skin = {s: v[2].copy() for s, v in sheets.items()}

    def review(sheet, r, c, text):
        record["review"].append((sheet, r, c, text))

    # bodies
    for sex in ("m", "f"):
        for sheet in body_sheets(sex):
            art, _mask, skin = sheets[sheet]
            cols, rows, _ = LAYOUT[sheet]
            for c in sheet_columns(sheet, sex):
                s, o = share_of_others(skin, art, sheet, c)
                tot_s, tot_o = s.sum(0), o.sum(0)
                for r in range(rows):
                    others = (tot_s - s[r]) / np.maximum(tot_o - o[r], 1)
                    sl = cell(art, sheet, r, c)
                    a, k = art[sl], skin[sl]
                    ops = rules["bodies"].get((sex, r), ((), ""))[0]
                    upper = upper_body(a, others)
                    nk = k
                    if "HANDS_NECK" in ops or "ADD_HANDS" in ops:
                        olab = other_skin_colour(art, skin, sheet, c, r)
                    if "HANDS_NECK" in ops:
                        nk = (hands_neck(a, nk, others, olab)[0] & upper) | (nk & ~upper)
                    if "SKIRT_CLOTH" in ops:
                        olab = other_skin_colour(art, skin, sheet, c, r)
                        if "sit" in sheet:
                            # seen from above, a lap is not below the hands, and arms and legs vary too much from
                            # outfit to outfit to tell from the skirt: left as it is, listed
                            d = np.linalg.norm(oklab(a[..., :3]) - olab, axis=2)
                            n = int((nk & ~(d <= ANCHOR_DE)).sum())
                            if n:
                                review(sheet, r, c, f"{n} skin pixels on the skirt or lap that do not match the "
                                       "other outfits' skin (seen from above, not decided); left as they are")
                        else:
                            nk = skirt_cloth(a, nk, upper, olab)
                    if "ADD_HANDS" in ops:
                        core = (others >= CORE_SHARE) & (a[..., 3] >= 128)
                        if (nk & core).sum() < ADD_HANDS_HAS * max(core.sum(), 1):
                            nk = nk | hands_neck(a, nk, others, olab)[0]
                    if "TORSO_CLOTH" in ops:
                        nk = torso_cloth(nk, others, upper)
                    if "PRINTS" in ops:
                        nk, left = prints(nk, others, PRINT_MAX_LISTED, None if sex == "f" else upper)
                        for size in left:
                            review(sheet, r, c, f"a {size}-pixel piece of skin where other outfits are cloth; "
                                   "left as it is")
                    if "SOCKS" in ops:
                        nk = socks(a, nk)
                    if "FLAG_TORSO" in ops:
                        n = torso_pieces(nk, others, upper)
                        if n:
                            review(sheet, r, c, f"{n} skin pixels on the upper body above the top or at the "
                                   "shoulders (not settled by the description); left as they are")
                    if not ops:
                        nk, left = prints(nk, others, PRINT_MAX, upper)
                        for size in left:
                            if size > PRINT_MAX_LISTED:
                                continue
                            review(sheet, r, c, f"a {size}-pixel piece of upper-body skin where other outfits are "
                                   "cloth (an outfit the owner did not list); left as it is")
                    nk = nk & (a[..., 3] > 0)
                    new_skin[sheet][sl] = nk
    # heads (young and old, the same row)
    for sex in ("m", "f"):
        for sheet in head_sheets(sex):
            art, _mask, skin = sheets[sheet]
            for c in sheet_columns(sheet, sex):
                s_, o_ = share_of_others(skin, art, sheet, c)
                tot_s, tot_o = s_.sum(0), o_.sum(0)
                for (rsex, r), (rule, _text) in rules["heads"].items():
                    if rsex != sex or rule not in ("GROW_FACE", "GROW_SCALP"):
                        continue
                    sl = cell(art, sheet, r, c)
                    envelope = (tot_s - s_[r]) / np.maximum(tot_o - o_[r], 1) >= ENVELOPE
                    if rule == "GROW_SCALP":
                        envelope = scalp_zone(art[sl])
                    new_skin[sheet][sl] = grow_face(art[sl], skin[sl], envelope)
    # the carried baby
    art, _mask, skin = sheets["carrying"]
    sl = cell(art, "carrying", 0, 3)
    new_skin["carrying"][sl] = grow_face(art[sl], skin[sl])

    # the owner's rule: clothes are never toned, no torso is ever skin (every outfit, every frame)
    soft_on = {s: (v[1][..., 3] > 0) & (v[1][..., 3] < 128) for s, v in sheets.items()}
    soft_before = {s: v.copy() for s, v in soft_on.items()}
    fixed_up = consistency(sheets, new_skin, soft_on)
    left = consistency_check(sheets, new_skin, soft_on)
    names = ("torso", "garment", "hands", "feet")
    record["consistency"] = {
        **{f"{n} pixels {'removed' if i < 2 else 'added'}": sum(v[i] for v in fixed_up.values())
           for i, n in enumerate(names)},
        "soft edge pixels removed": int(sum((soft_before[s] & ~soft_on[s] & ~new_skin[s]).sum() for s in sheets)),
        "cells": [(s, r, c, *v) for (s, r, c), v in sorted(fixed_up.items())],
        "left after (all must be 0)": dict(zip(names, left))}
    # the body findings listed for review, counted again on the final masks (the owner's rule removed some)
    body_review = [e for e in record["review"] if LAYOUT[e[0]][2] == "body"]
    record["review"] = [e for e in record["review"] if LAYOUT[e[0]][2] != "body"]
    for sheet, r, c in sorted({(s, r, c) for s, r, c, _t in body_review}):
        art, _mask, skin = sheets[sheet]
        s, o = share_of_others(skin, art, sheet, c)
        others = (s.sum(0) - s[r]) / np.maximum(o.sum(0) - o[r], 1)
        sl = cell(art, sheet, r, c)
        a, nk = art[sl], new_skin[sheet][sl]
        texts = {t for s_, r_, c_, t in body_review if (s_, r_, c_) == (sheet, r, c)}
        if any("upper" in t or "where other outfits are cloth" in t for t in texts):
            n = int((nk & upper_body(a, others) & (others < RARE_SHARE)).sum())
            if n:
                review(sheet, r, c, f"{n} skin pixels on the upper body where few other outfits are skin (shoulders, "
                       "arms or a neckline the description does not settle; the torso itself is cloth); left as "
                       "they are")
        if any("lap" in t for t in texts):
            d = np.linalg.norm(oklab(a[..., :3]) - other_skin_colour(art, skin, sheet, c, r), axis=2)
            n = int((nk & ~(d <= ANCHOR_DE)).sum())
            if n:
                review(sheet, r, c, f"{n} skin pixels on the skirt or lap that do not match the other outfits' skin "
                       "(seen from above, not decided); left as they are")

    # every other layer (VF2's Holiday outfits) and the workbench's locked game art the patchers' mask tools read: as
    # they are
    for folder in sorted((workbench / "layers").iterdir()):
        if not folder.is_dir():
            continue
        target = out / "layers" / folder.name
        for name in ("Skin mask.png", "Game art (locked).png"):
            if (folder / name).is_file() and (folder.name not in sheets or name != "Skin mask.png"):
                target.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(folder / name, target / name)
    # write
    for sheet, (art, mask, skin) in sheets.items():
        target = out / "layers" / sheet
        target.mkdir(parents=True, exist_ok=True)
        ns = new_skin[sheet]
        added, removed = ns & ~skin, skin & ~ns
        soft_off = soft_before[sheet] & ~soft_on[sheet] & ~ns
        if not added.any() and not removed.any() and not soft_off.any():
            shutil.copyfile(workbench / "layers" / sheet / "Skin mask.png", target / "Skin mask.png")
            continue
        fixed = mask.copy()
        fixed[added] = (255, 255, 255, 255)
        fixed[removed | soft_off, 3] = 0
        removed = removed | soft_off
        # a removed pixel's soft neighbours outside the old solid skin stay as they were (alpha < 128 is not skin)
        Image.fromarray(fixed).save(target / "Skin mask.png")
        cols, rows, _ = LAYOUT[sheet]
        h, w = art.shape[0] // rows, art.shape[1] // cols
        if sheet == "carrying":
            h = w
            rows = art.shape[0] // h
        for r in range(rows):
            for c in range(cols):
                sl = (slice(r * h, (r + 1) * h), slice(c * w, (c + 1) * w))
                na, nr = int(added[sl].sum()), int(removed[sl].sum())
                if na or nr:
                    record["changes"].append((sheet, r, c, na, nr))
    for note in NOTES.get(game, []):
        record["review"].append(note)
    return record


def write_review(rec: dict, path: Path) -> None:
    """The review list in plain words: one line per sheet, row and kind of finding, with its frames (columns) and how
    many pixels in all."""
    import re
    groups: dict = {}
    for sheet, r, c, text in rec["review"]:
        m = re.match(r"(?:a )?(\d+)(-pixel piece of| skin pixels)(.*)", text)
        kind, n = (m.group(2) + m.group(3), int(m.group(1))) if m else (text, 0)
        g = groups.setdefault((sheet, r, kind), [set(), 0])
        g[0].add(c)
        g[1] += n
    lines = [f"{rec['game']} skin masks: pixels left as they are for the owner to decide",
             "(sheet, row = outfit or head number, frames = columns counted from 0; nothing listed here was changed)",
             ""]
    for (sheet, r, kind), (cols, n) in sorted(groups.items()):
        frames = ", ".join(map(str, sorted(cols)))
        if kind.startswith("-pixel piece of"):
            text = f"{n} pixels in all: pieces of{kind[len('-pixel piece of'):]}"
        elif kind.startswith(" skin pixels"):
            text = f"{n} skin pixels in all{kind[len(' skin pixels'):]}"
        else:
            text = kind
        lines.append(f"{sheet} row {r}, frames {frames}: {text}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", required=True, choices=sorted(RULES))
    ap.add_argument("--workbench", required=True, type=Path, help="the workbench's game folder (holds layers\\)")
    ap.add_argument("--images", required=True, type=Path, help="the vanilla game's Images folder")
    ap.add_argument("--out", required=True, type=Path, help="a new folder for the fixed layers\\<sheet>\\Skin mask.png")
    args = ap.parse_args(argv)
    if args.out.resolve() == args.workbench.resolve():
        raise SystemExit("--out must be a new folder, never the workbench")
    rec = run(args.game, args.workbench, args.images, args.out)
    (args.out / "changes.json").write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8", newline="\n")
    write_review(rec, args.out / "review list.txt")
    g = rec["consistency"]
    left = g["left after (all must be 0)"]
    print(f"{len(rec['changes'])} cells changed, {len(rec['review'])} left for review; the owner's clothes, hands and "
          f"feet rules: {g['torso pixels removed']} torso and {g['garment pixels removed']} garment pixels no longer "
          f"toned, {g['hands pixels added']} hand and {g['feet pixels added']} foot pixels toned, "
          f"{g['soft edge pixels removed']} soft edge pixels removed; left: {left} (all must be 0)")
    if any(left.values()):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
