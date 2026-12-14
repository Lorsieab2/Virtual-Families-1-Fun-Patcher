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
        pieces where other outfits are cloth are prints; larger pieces are listed.  LONG_SOCKS: long socks are cloth and
        the thin strip of skin between them and the shorts is skin (long_socks).  SHORT_SOCKS: the pale socks under
        knee shorts are cloth, shorts to shoes (short_socks).  SOCKS: skin below white socks is a shoe.  SKIRT_CLOTH: lower-body skin that does not match the other outfits' skin there is cloth (sit sheets:
        listed instead).  FLAG_TORSO: listed, unchanged.  KEEP: the mask already matches the description.
      - Outfits the owner did not list: only tiny prints on the upper body are removed; larger pieces are listed.
  * Heads (heads00/10 and that sex's columns of bigheads00/10, young and old the same row): GROW_FACE adds skin where
    the owner named bare forehead, inside the face envelope of the other heads; GROW_SCALP adds a bald or shaved
    scalp in the top of the head.  Both grow only into the head's own skin material, never into grey, white, dark,
    or more coloured pixels (hair, eyes, brows, glasses, sticks).  The patcher's eye-white rule runs again after.
  * The carried baby (carrying.png row 0, cell 3): GROW_FACE on the face only; the swaddling stays cloth.
  * The owner's eye sweep (2026-12-04): GARMENT_SURE (tan, khaki and cream trousers beside a hand), FACE_REACH,
    the young forehead's shine and FACE_EDGES (faces filled to the hairline, highlights, cheeks and edges), and
    VF2's Holiday outfits (holiday_outfits: the clothes rules, held by the stock outfits' anatomy).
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_mask_rules as R  # noqa: E402  (the patcher's own head rules, beside this script)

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
FACE_REACH = 4          # GROW_FACE on every head: up to this many pixels past the face envelope (the hairline)
SHINE_L = 0.9           # ... and on a young head, the near-white forehead shine above the brows: at least this light
FACE_LIGHT = 0.8       # ... on a head whose forehead the owner named, light skin (this lightness) grows outside it too
LIT_FOREHEAD_C = 0.9    # a named LIT forehead: a hair-palette colour this light, at least this share of the face's
LIT_FOREHEAD_HUE = 21.0  # chroma and within this many degrees of its hue, is the forehead's skin, never hair
GARMENT_BIN = 0.025     # GARMENTS: an outfit's colours, binned by this OKLab step in L, a and b
GARMENT_CLOTH = 0.7     # ... a colour this outfit leaves untoned in at least this share of its pixels is its cloth
OWN_BIN = 0.015         # ... the outfit's own hand and neck colours, binned this finely (and one bin around)
TORSO_CORE = 0.03       # ... the torso: upper-body places almost no other outfit shows as skin ...
TORSO_AWAY = 4          # ... at least this many pixels from where 20% of the others are skin (arms, neck)
GARMENT_SURE = 0.85     # ... a colour left untoned in at least this share of the outfit's pixels is cloth even where
GARMENT_SURE_MIN = 40   # ... the other outfits' hands have its colour (at least this many pixels of it)
PANTS_TOP = 0.45        # ... the arm's palette from the top of the figure, the candidates below it
MIDRIFF_BAND = (0.3, 0.55)  # MIDRIFF: the band of the figure (from the top) where a bare belly shows
EYE_WHITE_MIN_L = 0.8     # EYE WHITES (eye_whites): near-white, at least this light ...
EYE_WHITE_MAX_C = 0.05    # ... and under this chroma, touching a pupil or iris (or such a pixel)
PUPIL_L = 0.45            # ... a pupil: a dark piece under this lightness ...
PUPIL_MAX = 16            # ... of at most this many pixels
EYE_RING_SKIN = 0.5       # ... and a pupil or iris is an eye's only when under this share of its surroundings is skin
EYE_RIM_DARK = 0.1        # ... a gray or brown iris around a pupil: this much darker than the lit face around it
EYE_WHITE_NEAR = 3        # ... a gray eye has at least this many hueless whites within 3 px of its pupil
EYE_NEAR = 6              # ... the skin within this many px of a pupil or iris sets the lightness its iris is darker than
EYE_LIT_Q = 75            # ... the lit face around it: this percentile of that skin's lightness
EYE_RIM_C = 1.25          # ... and its iris has under this many times that skin's median chroma (hair has more)
EYE_PUPIL_SPAN = 4        # ... and its pupil spans at most this many pixels each way
EYE_GRAY_WHITE = 8       # ... in a white (near-white or gray) of at least this many pixels
EYE_GRAY_L = 0.7          # ... a gray white: at least this light with no hue, joined to the eye within EYE_NEAR px
HOLIDAY_BARE_FEET = {("f", 53), ("m", 53)}  # VF2 Holiday outfits with bare feet (as seen: the pyjamas)
HOLIDAY_ANCHOR = 0.85   # a Holiday piece is kept only if it reaches where this share of the stock outfits is skin
HOLIDAY_OWN = 0.8       # ... or reaches CORE_SHARE with this share of its pixels in the outfit's own sure skin colours
HOLIDAY_SKIN_H = 30     # OKLab hue (degrees): VF skin is peach, above this; a pinker Holiday pixel is cloth (snowflakes)
HOLIDAY_SOLE_C = 0.07   # the pyjamas' bare soles are grey-pink: chroma under this, lighter than HOLIDAY_SOLE_L
HOLIDAY_SOLE_L = 0.45
HOLIDAY_MIRROR_PX = 3      # ... within this many pixels (a knee bends a little higher on one side)
HOLIDAY_MIRROR = 0.5     # a portrait piece mirroring a kept piece this much is weighed by its colour (MIRROR)
HOLIDAY_FOOT_PEACH = 0.6  # ... with at least this share of its pixels peach skin
HOLIDAY_RAISED_FOOT = 0.5  # a pyjamas' raised bare foot lies below this share of the figure (ANCHOR)
HOLIDAY_SOLE_MIN = 20   # a sole-only foot: a grey piece this big past a green cuff (snowflakes are at most 13 px)
OLD_FROM_YOUNG = ("VF1",)  # games whose old women's heads are their young heads' drawings (the face no wider)
PANTS_GAP = 5
SOCK_LEG_L = 0.66       # LONG_SOCKS: a lower leg's light pixels (the sock and the strip; shoes and shorts are darker) ...
SOCK_STRIP_PER = 50     # ... the bare strip is one pixel per this many of the figure's height (at least one) ...
SOCK_PAST = 1           # ... and a leg is walked from its shoe this many pixels past the strip (never into an arm or trim)
SHORT_SOCK_C = 0.03     # SHORT_SOCKS: a knee-shorts sock is pale (OKLab L at least SOCK_LEG_L) with at most this chroma ...
SHORT_SOCK_LOW = 0.6    # ... in the figure below this share of its height
SOCK_SHADE = 2          # ... and the sock's shaded edge, toned pixels this near the light sock (not the strip), is sock too
SOCK_SHOE_MIN = 20      # ... a shoe is a darker piece of at least this many pixels and this dark (OKLab L, median);
SOCK_SHOE_L = 0.45      # ... a smaller or lighter piece (a shading speck on the sock, or on a hand or arm) starts a leg
SOCK_LEG_TOP = 0.6      # ... only if the leg it finds stays in the figure's lowest 40% (an arm reaches higher)
SOCK_SKIN_A = 0.008     # ... the walk crosses no skin-hued pixel (OKLab a above this: a hand on the knee) except at the strip
SOCK_HAND_SHARE = 0.3   # ... a sock pixel where this share of the other outfits are skin is a hand on the knee (a leg: 0-0.2)
SOCK_FEET = 0.85        # ... and where the shoes touch the shorts, the darker body below this share of the figure is the shoes
LEG_BAND = 0.45         # BARE_LEGS: the lowest share of the figure where a dress's bare legs are grown
INNER_PRINT_MAX = 30    # INNER_PRINTS: a toned piece this small, away from the figure's edge ...
INNER_PRINT_SHARE = 0.5  # ... where under this share of the other outfits are skin, is the dress's print ...
INNER_PRINT_NECK = 0.15  # ... unless it reaches the figure's top part (the neck, seen from behind inside the collar)
LONE_SPECK_MAX = 4     # lone_specks: a toned body piece this small, alone, the colour of the cloth around it
RAISED_FOOT = 0.3       # a foot raised in a stride reaches this far up the figure (raised_feet)
FOOT_C = 0.09           # ... and a bare foot is this vivid (OKLab chroma); tan, khaki and cream cloth is duller        # PANTS_CLOTH: a removed pixel with this many of its 8 neighbours toned is inside the arm
PANTS_MARGIN = 0.0   # PANTS_CLOTH: a lower-body colour nearer the outfit's cloth than its arm skin (a tie stays skin)
GARMENT_SKIN = 0.6    # ... a colour this outfit tones in at least this share of its pixels is its skin
FOOT_PIECE = 4          # ... a foot piece this small (pixels) must touch the skin
FEET_SHARE = 0.15       # ... the feet: the lowest share of the figure
GARMENT_ROUNDS = 8      # ... repeated until a round changes nothing (at most this many rounds)
FEATURE_DARK = 0.3      # FEATURES: a head's skin pixel this much darker than its skin's median is a brow, lash or pupil
LIP_HUE = 18.0          # ... lips: at least this many degrees redder than the skin's hue ...
LIP_C = 1.4             # ... at least this many times its chroma, and darker than its median
IRIS_C = 0.06           # ... irises: blue, green or violet (hue IRIS_HUE) and at least this chroma
EYE_WHITE_L = 0.85      # ... an eye white beside a brown iris: lighter than this, chroma under RING_C
EYE_DARK = 0.12         # ... a brown iris: this much darker than the skin's median lightness, touching the white
IRIS_HUE = (180.0, 330.0)
RING_L = 0.78           # EYE_RING: the pale skin around the eyes: lighter than this, on the skin's hue (RING_HUE) ...
RING_C = 0.02           # ... with more than this chroma (the eye-white rule's PATH_WHITE_C: eye whites have less) and no
                        # more than the skin's own
RING_HUE = 15.0
RING_STEPS = 3          # ... reaching at most this many pixels from the skin
LIMB_SHARE = 0.3        # ... and the lit side where this share of the other outfits are skin, of that very colour
SHADE_HUE = 8.0         # ... the shading of an arm or hand: within this many degrees of the skin's hue ...
SHADE_RATIO = 0.02      # ... its chroma / lightness within this of the skin's (shading darkens and dulls together)
SHADE_MIN_L = 0.4       # ... and not darker than this (outlines)
LIMB_STEPS = 4          # LIMBS: growth steps along an arm or leg into the outfit's own skin colours
FINGER_SHARE = 0.02     # FINGERS: at least this share of the other outfits are skin there (one in fifty)
FINGER_NEAR = 3         # ... and within this many pixels of the skin (a crease in a sleeve far from any hand is cloth)
HOLE_MAX = 12           # HOLES: an untoned piece this small, enclosed by skin, on the skin's hue, is skin (shading)
HOLE_C_OVER = 1.6       # ... and no more than this many times the skin's chroma (a shadow is a little richer)
STRICT_HAIR_SHARE = 0.3  # RULES strict_hair heads: a toned pixel where under this share of the other heads are skin is hair
HAIR_MARGIN = 0.01     # HAIR: a toned pixel where other heads are hair, this much nearer the head's hair than its face
EDGE_ROUNDS = 2        # FACE_EDGES: rings of edge pixels taken from the skin outwards
EDGE_DE = 0.2           # ... never further than this (OKLab) from the face's inner skin (an earring, a hat)
HAIRLINE_STEPS = 2      # HAIRLINE: the finished face reaches this many pixels into a light hair edge
FILL_DE = 0.05          # FACE FILL (big heads): one of the face's own colours, this near (OKLab) its inner skin ...
FILL_HUE = 2 * GROW_HUE  # ... a blend on the skin's hue within this many degrees ...
FILL_RICH = 1.5         # ... and no richer than this times the skin's median chroma (orange or red hair never)
FILL_BLEND = 0.5        # ... a blend at a feature's edge no darker than this under the skin's median
FILL_STEP = 0.1         # ... a blend is this much darker than the skin, and its dark core this much darker again
PAIR_MIN = 6            # HAIR PAIR: a piece of hair (grey in one of a head's young and old drawings) at least this big ...
PAIR_MEN_TOP = 0.55     # ... and on a man's head only in this top share of the head (his old head grows a grey beard)
PAIR_IOU = 0.95         # ... where the young and old outlines overlap this much (intersection over union)
LEFT_HAIR = 4           # HAIR LEFTOVERS: a toned pixel with this many hair neighbours (of eight) ...
LEFT_SKIN = 2           # ... and at most this many toned neighbours (a one-pixel line; a face's corner has 3) is hair ...
LEFT_ROUNDS = 3         # ... taken this many times over, from a line's ends in
EAR_MAX = 80            # EARS (big heads): an untoned piece of skin colour beside the face this big at most ...
EAR_RING = 0.7          # ... with at least this share of the pixels around it the face or the background ...
EAR_LOW = 0.75          # ... its middle in the top EAR_LOW of the face (a strand of hair under the chin never)
MIDRIFF_DE = 0.08       # MIDRIFF: the belly's lit middle, this near (OKLab) the belly's own toned colours, joined to it
UNDER_HAIR = 3          # FACE FINISH, under the hair: hair within this many px above the pixel ...
UNDER_ROUNDS = 4        # ... reached in at most this many rounds from the face ...
UNDER_RED = 60.0        # ... this many degrees redder than the skin at most (the bangs' orange shadow) ...
UNDER_RED_MIN = 15.0    # ... and at least this many (blond hair is on the skin's own yellow hue)
GAP_STEPS = 6           # FACE FINISH, face gaps: the face reaches its own colours this many steps
FOREHEAD_STEPS = 8      # FACE FINISH, forehead: the face reaches up to the hair (and out to it at the temples) this
FOREHEAD_HUE = 60.0     # ... many steps, through anything within this many degrees of the skin's hue ...
FOREHEAD_HAIR_DE = 0.025  # ... never a pixel this near (OKLab) a colour of the hair, and nearer it than the face's
CREAM_SPECK = 2         # ... and through a hueless (cream or white) piece of at most this many pixels
BROW_TOP, BROW_BOTTOM, BROW_SIDE = 6, 2, 2   # BROWS: rows over an eye white's top (6 up to 2 up), columns past it
BROW_DARK = 0.15        # ... this much darker than the middle skin: a brow
BROW_SOFT = 0.05        # ... at least this much darker when grayer or off the skin's hue
BROW_GRAY = 0.5         # ... chroma under this share of the skin's: gray
BROW_HUE = 25.0         # ... degrees off the skin's hue: hair-coloured
BROW_WHITE_L, BROW_WHITE_C = 0.75, 0.06   # ... an eye white's own edge: light and hueless, unskinned, joined to it
SHADOW_DARK = 0.20      # HAIR SHADOW: this much darker than the face, above the eyes and joined to the hair ...
SHADOW_EYES = 0.30      # ... down to the eyes' bottom row (the temples)
# ... on the balding and receding heads, and the spiky blond strands over a big head's brow, looked at on Ebony
# 2026-12-08: {sheet: {row: frames or None for every frame}} (a bald head's own dark rim is never hair: not listed)
HAIR_SHADOW_HEADS = {"male_heads10": {13: None, 20: None, 21: None, 25: None, 27: None, 32: None, 33: None},
                     "male_heads00": {48: None}, "bigheads10": {39: (0, 1, 2)}}
LINE_HUE = (95.0, 140.0)  # FACE LINES: a yellow-green (OKLCh degrees) ...
LINE_C = 0.09           # ... at least this colorful ...
LINE_L = (0.65, 0.93)   # ... this light ...
LINE_MAX = 4            # ... in a piece of at most this many pixels ...
LINE_NEAR = 3           # ... with this many skin pixels in the 3 x 3 round one of its pixels ...
LINE_BELOW = 4          # ... from the eyes' top row to this many rows under their bottom
LINE_WHITE_L, LINE_WHITE_C = 0.85, 0.07   # ... the eye's near-white pixels round it are allowed
EDGE_ROUNDS = 2         # HAIRLINE EDGE: this many rings of the skin's shaded edge round the face ...
EDGE_SAME_DE = 0.02     # ... a pixel this near (OKLab) itself in the head's other drawing (hair turns gray there) ...
EDGE_HUE = 60.0         # ... within this many degrees of the skin's hue ...
EDGE_DARK = 0.6         # ... and no darker than this under the skin (the shaded edge runs to L 0.55 under red bangs)
HAIR_RICH = 1.6         # RICH HAIR: a toned pixel this many times the skin's chroma, joined to such untoned hair, is hair
EDGE_RICH = 1.4         # HAIRLINE EDGE and NO LIGHT SPECKS: never a pixel this many times the skin's chroma (hair)
SPECK_BACK, SPECK_ROUNDS = 4, 3  # NO LIGHT SPECKS: toned neighbours (of 8) that tone a light pixel; rounds
DARK_SPECK_L = 0.15     # NO DARK SPECKS: how much darker than the skin a toned pixel in the hair is
DARK_SPECK_BACK = 5     # NO DARK SPECKS: untoned hair neighbours (of 8) around it
DARK_SPECK_HUE = 20.0   # NO DARK SPECKS: degrees from those neighbours' hue
DARK_SPECK_ROUNDS = 4   # NO DARK SPECKS: rounds
BLEND_ROUNDS = 2        # HAIR BLEND: rings from the toned face
BIG_SPECK_BACK = 6      # NO LIGHT SPECKS on the big heads: toned neighbors (of 8); a brow's edge has fewer
BLEND_HAIR_DARK = 0.5   # HAIR BLEND: the hair whose hue it is measured from, this much darker than the skin
BLEND_HUE = 20.0        # HAIR BLEND: degrees off that hair's hue (black or gray hair has none: any hue)
BLEND_BROW_HUE = 30.0   # HAIR BLEND: a brow (brows()) this near the hair's hue stays out
BLEND_SKIN_HUE = 70.0   # HAIR BLEND: degrees from the skin's hue at most (the blend runs toward the hair's)
SPECK_EYES = 2          # ... never within this many px of an eye white, iris or pupil
EDGE_HAIR_PIECE = 40    # HAIRLINE EDGE and NO LIGHT SPECKS: hair is a piece of at least this many px the other drawing changes
EDGE_HAIR_MIN = 12     # FACE FINISH, hair edge: a dark piece this big reaching the head's outline is hair ...
EDGE_BLEND_DE = 0.06    # ... a pixel this near (OKLab) the line from the face's skin to that hair is their blend ...
BLEND_T = 0.85          # ... at most this far along it toward the hair ...
EDGE_HAIR_DARK = 0.55   # ... the hair piece's median this much darker than the face (the shadows in blond hair never)
EAR_GAP = 6             # FACE FINISH, side ears: an ear piece within this many 4-connected steps of the face ...
SIDE_EAR_MAX = 12       # ... of at most this many pixels (a small head's ear; a lock of blond hair is bigger)
FACE_HOLE_MAX = 40     # FACE_HOLES: an untoned piece of a face this small, enclosed, touching no feature, is skin
SPECK_MAX = 3           # ... a toned speck is a piece of fewer pixels than this
ISLAND_DE = 0.06        # CLOTH ISLANDS: an enclosed toned piece this close in colour to the cloth around it is cloth
SWEEP_SIDES = 6         # SWEEP: a pixel whose 8 neighbours are this many the other way follows them (twice, as in VV)
LIGHT_L = 0.80          # FOREHEAD LIGHT: an untoned pixel this light (OKLab) ...
LIGHT_WHITE_C = 0.05    # ... white or cream (chroma under this, any hue) ...
LIGHT_HUE = 40.0        # ... or within this many degrees of the skin's hue
LIGHT_RING = 0.5        # ... in a piece with at least this share of the pixels around it toned skin
LIGHT_EYE_GAP = 2       # ... never within this many px of an eye white
LIGHT_HAIR_L, LIGHT_HAIR_C, LIGHT_HAIR_MIN = 0.75, 0.03, 8   # ... nor in or beside a hueless piece this big (white hair)
LIGHT_GRAY_C = 0.03     # ... and on an old head never a hueless piece its young drawing changes (gray hair)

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
LATE_OPS = ("PANTS_CLOTH", "UPPER_CLOTH", "SHOES_CLOTH")   # applied after the owner's limb and clothes rules (pants_cloth), not per cell here
HEAD_SHEETS = ("heads00", "heads10")


def body_sheets(sex: str) -> list[str]:
    s = "male_" if sex == "m" else "female_"
    return [s + b for b in BODY_SHEETS] + ["highrez_bodies_final2"]


def head_sheets(sex: str) -> list[str]:
    s = "male_" if sex == "m" else "female_"
    return [s + h for h in HEAD_SHEETS] + ["bigheads00", "bigheads10"]


# ---- the rules: (sex, row) -> what the owner's description means.  Rows the owner did not list keep only the
# global torso rule (PRINTS at the small size).
SHORT_SOCKS_SAY = ("the owner 2026-12-06: \"the pale pink-white between the shorts and the shoes is SOCKS\"; they stay "
                   "untoned, shorts to shoes (SHORT_SOCKS)")
RULES = {
    "VF1": {
        "bodies": {
            ("m", 0): (("KEEP",), "brown overalls and shirt, no shoes: the bare feet are skin (the mask has them)"),
            # the eye sweep (2026-12-04): trousers and shorts toned beside the hand (not described: cloth as seen)
            ("m", 2): (("PANTS_CLOTH",), "not listed (as seen): tan pants toned beside the hand"),
            ("m", 4): (("PANTS_CLOTH", "SHOES_CLOTH", "LONG_SOCKS", "INNER_PRINTS"), "yellow shirt, khaki shorts, long cream socks (the owner 2026-12-06: \"long socks with a thin skin strip between it and the shorts\"): the socks are cloth, the strip is skin; khaki shorts toned beside the hand; brown shoes were toned (the release check)"),
            ("m", 5): (("PANTS_CLOTH", "SHOES_CLOTH", "LONG_SOCKS", "INNER_PRINTS"), "blue shirt, the same khaki shorts and long cream socks as man 4: the socks are cloth, the strip is skin; khaki shorts toned beside the hand; brown shoes were toned (the release check)"),
            ("m", 13): (("PANTS_CLOTH",), "not listed (as seen): khaki shorts toned beside the hand"),
            ("m", 15): (("PANTS_CLOTH",), "not listed (as seen): grey-tan shorts toned beside the hand"),
            ("m", 33): (("PANTS_CLOTH",), "not listed (as seen): mustard pants toned beside the hand"),
            ("m", 34): (("PANTS_CLOTH",), "not listed (as seen): brown pants toned beside the hand"),
            ("m", 37): (("PANTS_CLOTH",), "not listed (as seen): khaki pants toned beside the hand"),
            ("m", 38): (("PANTS_CLOTH",), "not listed (as seen): rust pants toned beside the hand"),
            ("m", 18): (("HANDS_NECK", "PANTS_CLOTH"), "peach-pink shirt: cloth, per the no-bare-chest rule"),
            ("m", 30): (("TORSO_CLOTH", "SOCKS", "PANTS_CLOTH"), "Hawaiian shirt, tan pants, white socks: leg, neck and arms skin; shirt prints are cloth"),
            ("m", 39): (("HANDS_NECK",), "cream long-sleeved sweater with brown lines"),
            ("m", 43): (("HANDS_NECK", "UPPER_CLOTH"), "pale yellow shirt, orange vest, long brown pants: the cream cuffs were toned by the hands (the eye sweep)"),
            ("m", 45): (("TORSO_CLOTH", "SOCKS", "PANTS_CLOTH"), "light camo shirt, cream pants, white socks: like man 30"),
            ("f", 3): (("FLAG_TORSO",), "orange-yellow sleeveless dress: arms and legs skin; the peach above the dress is not settled"),
            ("f", 10): (("FLAG_TORSO",), "orange shoulderless top (shoulders skin), green skirt: the shoulders' edge with the chest is not settled"),
            ("f", 16): (("ADD_HANDS", "PRINTS", "TORSO_CLOTH", "SKIRT_CLOTH", "LONG_SKIRT", "PANTS_CLOTH"), "red bell-sleeved top, red and tan patterned long skirt, ballet flats"),
            ("f", 17): (("SHOES_CLOTH",), "not listed (as seen): cream shoes toned (the eye sweep)"),
            ("f", 19): (("TORSO_CLOTH", "UPPER_CLOTH"), "not listed (as seen): pink shirt; its upper back, shoulders and sleeves were toned (the eye sweep)"),
            ("f", 24): (("PRINTS", "TORSO_CLOTH", "SKIRT_CLOTH"), "orange top, peach skirt (cloth), long boots"),
            ("f", 28): (("FLAG_TORSO",), "sleeveless yellow top with an orange flower, orange bracelets, orange pants"),
            ("f", 29): (("PRINTS", "SKIRT_CLOTH", "FLAG_TORSO", "PANTS_CLOTH", "UPPER_CLOTH"), "white and yellow floral dress"),
            ("f", 48): (("PRINTS", "TORSO_CLOTH", "SOCKS"), "orange shirt, yellow shorts, short socks and shoes"),
        },
        "heads": {
            ("m", 24): ("GROW_FACE", "short hair, a small bit of forehead shows (skin)"),
            ("m", 27): ("GROW_FACE", "short hair, more forehead shows than man 24"),
            ("m", 47): ("GROW_SCALP", "all bald (whole scalp is skin)"),
            ("m", 48): ("GROW_SCALP", "mohawk with shaved sides (the shaved sides are skin)"),
            ("f", 0): ("GROW_FACE", "hair pulled back into a bun; everything in front of the bun is forehead (skin)"),
            ("f", 8): ("GROW_FACE", "bun, forehead skin, pink chopsticks keep their colour"),
            ("f", 10): ("GROW_FACE", "dark hair with a red band; the lit forehead under the hair is skin, its bright "
                                     "yellow highlight included (the owner, 2026-12-04: faces are filled up to the "
                                     "hairline)"),
            ("f", 38): ("GROW_FACE", "short orange hair in a bun; below the sloping hairline is skin"),
            ("f", 47): ("GROW_FACE", "as woman 38, bright yellow blonde"),
        },
        # the release check (2026-12-05), not described (as seen): hair toned (STRICT HAIR)
        "strict_hair": {
            ("m", 24): ("COLOR", "short tan hair: streaks across the big head's hair were toned"),
        },
        "baby": ("GROW_FACE", "the carried baby: only the face (and any bare hands) is skin"),
    },
    "VF2": {
        "bodies": {
            ("m", 2): (("KEEP", "UPPER_CLOTH"),"brown T-shirt, camo cargo shorts, sandals: lower legs and feet skin (the mask has them); the shirt's back stripe was toned (the eye sweep)"),
            # the eye sweep (2026-12-04): cloth toned beside a hand, the neck or on the shoes (not described: as seen)
            ("m", 3): (("SHORT_SOCKS",), "light blue T-shirt, olive knee shorts, pale socks: " + SHORT_SOCKS_SAY),
            ("m", 5): (("PANTS_CLOTH", "SHORT_SOCKS"), "green T-shirt, tan knee shorts, pale socks: the shorts were toned; " + SHORT_SOCKS_SAY),
            ("m", 6): (("SHOES_CLOTH",), "white T-shirt, green knee shorts: the tan shoes were toned"),
            ("m", 7): (("SHOES_CLOTH",), "red T-shirt, grey knee shorts: the tan shoes were toned"),
            ("m", 9): (("UPPER_CLOTH",), "pink plaid rolled sleeves, khaki pants: the collar was toned"),
            ("m", 10): (("UPPER_CLOTH",), "orange-yellow striped T-shirt, brown pants: sleeve stripes were toned"),
            ("m", 12): (("UPPER_CLOTH", "PANTS_CLOTH"), "mustard hoodie, jeans: the hood's edges were toned"),
            ("m", 16): (("UPPER_CLOTH",), "orange T-shirt, jeans: collar and sleeve edges were toned"),
            ("m", 20): (("PANTS_CLOTH",), "navy patterned long sleeves, khakis: the khakis were toned beside the hand"),
            ("m", 21): (("PANTS_CLOTH", "INNER_PRINTS"), "red T-shirt white stripe, camo pants: the camo was toned (the full audit 2026-12-06: camo spots by the boots and where he lies, INNER_PRINTS)"),
            ("m", 27): (("UPPER_CLOTH",), "orange vest over pale yellow shirt, brown pants: the vest and collar were toned"),
            ("m", 29): (("PANTS_CLOTH",), "mustard hoodie, rust pants: the pockets were toned beside the hand"),
            ("m", 36): (("PANTS_CLOTH", "SHORT_SOCKS"), "green Hawaiian shirt, tan knee shorts, pale socks: the shorts were toned; " + SHORT_SOCKS_SAY),
            ("m", 37): (("PANTS_CLOTH", "SHORT_SOCKS"), "pale green Hawaiian shirt, tan knee shorts, pale socks: the shorts were toned; " + SHORT_SOCKS_SAY),
            ("m", 41): (("PANTS_CLOTH", "UPPER_CLOTH", "SHORT_SOCKS"), "yellow polo, khaki knee shorts, pale socks: the shorts and the collar were toned; " + SHORT_SOCKS_SAY),
            ("m", 44): (("UPPER_CLOTH",), "red/black jacket, grey pants: the collar was toned"),
            ("m", 48): (("UPPER_CLOTH", "PANTS_CLOTH", "INNER_PRINTS"), "brown/tan patterned sweater, navy pants: the sweater's pattern was toned (the full audit 2026-12-06: flecks on the sleeves, INNER_PRINTS)"),
            ("m", 24): (("KEEP", "SHORT_SOCKS"), "mustard hooded jacket, olive shorts, white socks up to the shorts: " + SHORT_SOCKS_SAY),
            ("m", 34): (("KEEP",), "white T-shirt, the blue is a collar (cloth; the mask leaves it out)"),
            ("m", 38): (("KEEP",), "white jumpsuit, open collar: some chest skin (the mask has it)"),
            ("m", 49): (("HANDS_NECK",), "white suit, teal shirt: only neck and hands are skin"),
            ("f", 42): (("PRINTS",), "yellow top with a daisy, blue pants, sandals: the belly is NOT skin; feet skin"),
            ("f", 48): ((), "leopard print strapless dress, bracelets (keep colour): shoulders and upper chest skin; the "
                        "bracelets stay cloth (no rule but the global ones; LIMBS does not grow past them)"),
            ("f", 37): (("PRINTS", "SKIRT_CLOTH", "HANDS_NECK", "PANTS_CLOTH", "BARE_LEGS", "INNER_PRINTS"), "not listed (as seen): a long-sleeved knee dress with a peach and orange print, bare lower legs; the print is cloth (the sleeves' print was toned beside the hands; SKIRT_CLOTH also took the shaded far leg; the release check found tulips toned inside the skirt: INNER_PRINTS)"),
            # the eye sweep (2026-12-04), not described (as seen)
            ("f", 2): (("PANTS_CLOTH", "UPPER_CLOTH"), "pink-striped socks and the shirt's back logo were toned"),
            ("f", 6): (("PANTS_CLOTH",), "the cream belt was toned"),
            ("f", 8): (("PANTS_CLOTH",), "khaki capris toned beside the hands"),
            ("f", 14): (("UPPER_CLOTH",), "lime dress, yellow shoulderless sleeves: shoulders and upper chest skin; the yellow sleeve was toned"),
            ("f", 20): (("PANTS_CLOTH",), "yellow-orange strapless top and skirt, boots: the skirt was toned beside the hands"),
            ("f", 21): (("PANTS_CLOTH", "MIDRIFF"), "red crop top, gold sash, ragged wrap skirt: the sash and skirt were toned and the bare midriff was not"),
            ("f", 36): (("PANTS_CLOTH",), "pink top, yellow dotted skirt: the skirt was toned"),
            ("f", 44): (("PANTS_CLOTH", "UPPER_CLOTH"), "orange shirt, yellow shorts: the shorts and the shirt's hem were toned"),
            ("f", 47): (("PANTS_CLOTH",), "white dress with brown flowers, white straps: shoulders and upper chest skin; the dress was toned"),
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
        # the release check (2026-12-05), not described (as seen): hair toned beside the face (STRICT HAIR)
        "strict_hair": {
            ("f", 25): ("SHARE", "long tan hair, goggles: the hair beside the face and down the back was toned"),
            ("f", 38): ("SHARE", "long golden curls: the curls beside the face were toned (seen from above)"),
            ("f", 41): ("SHARE", "golden bob: the hair beside the ear was toned"),
            ("f", 43): ("SHARE", "golden curls, blue clips: the curls beside the face were dotted with skin"),
            ("m", 25): ("SHARE", "brown curls: the curls over the ear and down the back were toned"),
            ("m", 38): ("SHARE", "golden helmet hair: the hair low at the back was toned"),
            ("m", 39): ("SHARE", "messy blond hair: pieces of the hair at the back and sides were toned"),
            ("m", 43): ("SHARE", "long straight blond hair: the strands beside the face were toned"),
            ("m", 45): ("SHARE", "golden curls: the fringe and side curls were dotted with skin"),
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
        ("male_heads00", 48, 0, "the light patches on the shaved side (side views), by the tan mohawk: the owner "
         "(2026-12-13): skin, tone them (the scalp's highlights, never the brows); the masks tone every one"),
        ("male_heads10", 48, 0, "as male_heads00 row 48 (old head, the bald old man's scalp highlights): toned; the "
         "one light crest-edge pixel left, column 3 (23, 16), is listed in FACE_SPOTS; the brows by the crest "
         "(column 0 at y 21, columns 8 to 10 at y 17) stay as drawn"),
    ],
}


# FOREHEAD LIGHT (the owner, 2026-12-10: "fix the light pixels on the foreheads. the eye whites are already correct so
# the rest of the light pixels are skin"): per game, (sheet, row, column): the "x:y" pixels (in the cell) of the light
# forehead, hairline, brow-gap and nose-bridge pieces forehead_light() finds that were looked at, 8x, beside the game
# art and the darkest tone, and are skin.  The pieces it finds that are not listed were held: the hair of blond,
# platinum, pale orange and gray heads (rows 38 to 46 of the old heads), back and top views, glasses, eye rims and
# lids, white-streaked hair and a headband's edge.
FOREHEAD_LIGHT = {
    "VF1": {
        ("male_heads00", 1, 1): "32:21",
        ("male_heads00", 1, 2): "20:20 21:21",
        ("male_heads00", 4, 5): "24:20",
        ("male_heads00", 5, 1): "34:21",
        ("male_heads00", 15, 5): "21:21 22:21 23:21",
        ("male_heads00", 19, 1): "33:19",
        ("male_heads00", 20, 6): "23:21 25:21",
        ("male_heads00", 20, 11): "36:28",
        ("male_heads00", 22, 0): "32:21 33:22",
        ("male_heads00", 23, 1): "32:19 33:19",
        ("male_heads00", 23, 7): "26:13 27:13",
        ("male_heads00", 23, 9): "28:12 29:12 27:13 28:13",
        ("male_heads00", 27, 5): "29:20 26:22",
        ("male_heads00", 28, 5): "21:21",
        ("male_heads00", 29, 4): "27:21",
        ("male_heads00", 32, 5): "23:21",
        ("male_heads00", 38, 6): "29:25",
        ("male_heads00", 42, 11): "36:27",
        ("male_heads00", 48, 4): "23:21 24:21",
        ("male_heads00", 48, 5): "20:16 19:17",
        ("male_heads10", 1, 1): "32:21",
        ("male_heads10", 1, 2): "20:20 21:21",
        ("male_heads10", 2, 2): "20:17 21:17 22:17 23:17 22:18 23:18 24:18",
        ("male_heads10", 2, 4): "24:18",
        ("male_heads10", 2, 5): "22:17 23:17 24:17 25:17 26:17 27:17 27:18 28:18 29:18",
        ("male_heads10", 2, 6): "20:17 21:17 22:17 23:17 24:17 21:18 22:18 23:18 24:18 25:18 26:19",
        ("male_heads10", 4, 1): "24:17 25:17 23:18 24:18 25:18 26:18 27:18 28:18 29:18 23:19 24:19 25:19 26:19 27:19 28:19 29:19 30:19 31:19 32:19 25:20",
        ("male_heads10", 4, 2): "23:18 24:18 25:18",
        ("male_heads10", 4, 3): "20:18",
        ("male_heads10", 4, 5): "24:19",
        ("male_heads10", 4, 6): "19:18 20:18 22:19 23:19",
        ("male_heads10", 4, 11): "34:24 33:25",
        ("male_heads10", 6, 1): "33:19 34:19",
        ("male_heads10", 6, 4): "29:18 30:18 31:18 32:18 26:19 27:19 32:19 33:19",
        ("male_heads10", 6, 5): "23:18 24:18 25:18 26:18 20:19 21:19 22:19 23:19 24:19 25:19 26:19 27:19 28:19 29:19",
        ("male_heads10", 6, 6): "24:18 19:19 20:19 21:19 22:19 23:19 24:19 25:19 18:20 19:20 20:20 21:20 22:20 23:20 24:20 25:20 26:20 24:21 25:21 26:21",
        ("male_heads10", 9, 4): "28:20",
        ("male_heads10", 12, 4): "31:20 32:20",
        ("male_heads10", 12, 5): "20:18 23:18 24:18 25:18 26:18 27:18 25:21 26:21 24:22 25:22 26:22 27:22",
        ("male_heads10", 14, 6): "22:23",
        ("male_heads10", 18, 5): "20:21 21:21",
        ("male_heads10", 20, 6): "25:21 28:22",
        ("male_heads10", 20, 11): "36:28",
        ("male_heads10", 21, 6): "19:15",
        ("male_heads10", 22, 1): "28:20",
        ("male_heads10", 22, 4): "29:24",
        ("male_heads10", 24, 5): "27:16",
        ("male_heads10", 27, 5): "29:20",
        ("male_heads10", 37, 5): "20:23",
        ("male_heads10", 48, 2): "25:20",
        ("male_heads10", 48, 4): "23:21 24:21",
        ("male_heads10", 48, 5): "26:19 31:21",
        ("male_heads10", 49, 4): "32:18",
        ("female_heads00", 0, 4): "29:19",
        ("female_heads00", 0, 6): "20:20",
        ("female_heads00", 0, 11): "28:29",
        ("female_heads00", 10, 2): "23:23",
        ("female_heads00", 10, 5): "28:22 29:22",
        ("female_heads00", 12, 2): "23:23",
        ("female_heads00", 12, 4): "31:22",
        ("female_heads00", 12, 6): "24:23",
        ("female_heads00", 18, 0): "37:22",
        ("female_heads00", 18, 4): "27:22",
        ("female_heads00", 18, 11): "28:28 24:29 28:29",
        ("female_heads00", 19, 1): "34:20 34:21",
        ("female_heads00", 21, 0): "38:23",
        ("female_heads00", 26, 5): "29:20",
        ("female_heads00", 26, 6): "25:21",
        ("female_heads00", 27, 4): "28:20",
        ("female_heads00", 27, 6): "20:21",
        ("female_heads00", 29, 4): "32:18",
        ("female_heads00", 30, 1): "30:21",
        ("female_heads00", 30, 5): "28:20 23:21",
        ("female_heads00", 34, 2): "21:21 22:22",
        ("female_heads00", 34, 6): "23:20 24:21",
        ("female_heads00", 38, 6): "26:20 24:21",
        ("female_heads00", 39, 7): "27:14 26:15",
        ("female_heads00", 39, 9): "26:13 27:14",
        ("female_heads10", 0, 4): "29:19",
        ("female_heads10", 0, 6): "20:20",
        ("female_heads10", 0, 11): "28:29",
        ("female_heads10", 8, 5): "20:22",
        ("female_heads10", 10, 11): "32:27",
        ("female_heads10", 16, 1): "32:19",
        ("female_heads10", 16, 2): "21:19",
        ("female_heads10", 16, 4): "32:18 32:19",
        ("female_heads10", 16, 5): "32:21",
        ("female_heads10", 16, 6): "21:19 22:19",
        ("female_heads10", 16, 11): "29:28 30:28 31:28 29:29 30:29 26:31",
        ("female_heads10", 17, 1): "34:19",
        ("female_heads10", 18, 0): "37:22",
        ("female_heads10", 18, 4): "27:22",
        ("female_heads10", 18, 11): "28:28 24:29 28:29",
        ("female_heads10", 20, 5): "30:19",
        ("female_heads10", 21, 0): "38:23",
        ("female_heads10", 25, 1): "33:20",
        ("female_heads10", 25, 5): "24:20",
        ("female_heads10", 28, 5): "28:19",
        ("female_heads10", 30, 5): "28:20 23:21",
        ("female_heads10", 32, 7): "25:16",
        ("female_heads10", 34, 1): "33:20 34:20",
        ("female_heads10", 34, 6): "23:20 24:21",
        ("female_heads10", 38, 6): "26:20 24:21",
        ("bigheads00", 1, 0): "49:38 50:38 51:38",
        ("bigheads00", 1, 1): "46:34 46:35 43:38 44:38",
        ("bigheads00", 5, 3): "54:37",
        ("bigheads00", 5, 4): "49:35 52:36 48:37",
        ("bigheads00", 9, 4): "52:36",
        ("bigheads00", 10, 4): "64:36 64:37 55:38 64:39",
        ("bigheads00", 14, 0): "53:35 53:36",
        ("bigheads00", 14, 2): "49:37",
        ("bigheads00", 17, 3): "58:31 58:32",
        ("bigheads00", 18, 0): "52:27 53:27 54:27 52:28 53:28 54:28 55:28 52:29 53:29 54:29 55:29 46:30 51:30 52:30 53:30 54:30 55:30 46:31 51:31 52:31 53:31 54:31 55:31 51:32 52:32 53:32 54:32 51:33 52:33",
        ("bigheads00", 18, 1): "49:27 50:27 51:27 50:28 51:28 52:37 53:37",
        ("bigheads00", 18, 2): "42:38 46:38",
        ("bigheads00", 21, 3): "56:37",
        ("bigheads00", 21, 4): "52:37",
        ("bigheads00", 22, 2): "37:30",
        ("bigheads00", 22, 4): "50:38 50:39 51:39 54:39 55:39 52:40",
        ("bigheads00", 22, 5): "50:35 51:35",
        ("bigheads00", 23, 0): "53:33 60:34",
        ("bigheads00", 23, 1): "44:35",
        ("bigheads00", 25, 5): "41:32",
        ("bigheads00", 26, 3): "53:34",
        ("bigheads00", 26, 5): "49:34",
        ("bigheads00", 27, 4): "55:37",
        ("bigheads00", 28, 5): "47:33 44:35 51:35 43:36 42:37",
        ("bigheads00", 29, 4): "59:32 60:32",
        ("bigheads00", 30, 3): "63:36",
        ("bigheads00", 31, 3): "47:36",
        ("bigheads00", 31, 4): "56:37",
        ("bigheads00", 33, 0): "54:33 55:33 56:33 57:33 53:34 54:34 55:34 56:34 57:34 58:34 53:35 54:35 55:35 56:35 57:35",
        ("bigheads00", 34, 3): "53:36",
        ("bigheads00", 35, 0): "60:36",
        ("bigheads00", 41, 2): "51:38 50:39 51:39 52:39",
        ("bigheads10", 0, 3): "59:32",
        ("bigheads10", 1, 0): "49:38 50:38 51:38",
        ("bigheads10", 1, 1): "46:34 46:35 43:38 44:38",
        ("bigheads10", 5, 3): "54:37",
        ("bigheads10", 5, 4): "52:36",
        ("bigheads10", 5, 5): "50:37 51:37",
        ("bigheads10", 6, 4): "54:33 50:34 54:34 54:35",
        ("bigheads10", 13, 1): "44:38 45:38 46:38 49:39 50:41",
        ("bigheads10", 17, 3): "56:29 57:29 58:29 55:30 56:30 58:31 58:32",
        ("bigheads10", 18, 1): "48:30",
        ("bigheads10", 18, 2): "42:38 46:38",
        ("bigheads10", 21, 3): "56:37",
        ("bigheads10", 21, 4): "52:37 52:38",
        ("bigheads10", 28, 5): "47:33",
        ("bigheads10", 31, 3): "47:36",
        ("bigheads10", 31, 4): "56:37",
        ("bigheads10", 32, 5): "44:34",
        ("bigheads10", 33, 0): "54:33 55:33 56:33 57:33 53:34 54:34 55:34 56:34 57:34 58:34 59:34 53:35 54:35 55:35 56:35 57:35",
        ("bigheads10", 34, 3): "53:36",
        ("bigheads10", 34, 5): "52:36 54:37",
        ("bigheads10", 37, 1): "46:26",
        ("bigheads10", 40, 0): "63:36",
        ("bigheads10", 41, 2): "51:38 50:39 51:39 52:39",
        ("bigheads10", 46, 1): "53:35 54:35",
        ("bigheads10", 46, 2): "57:31",
        ("bigheads10", 48, 5): "52:34",
    },
}

# ---- colour ---------------------------------------------------------------------------------------------------------

def oklab(rgb):
    rgb = np.asarray(rgb)
    if rgb.ndim == 3 and rgb.shape[0] * rgb.shape[1] > 1_000_000:
        # a whole sheet: in bands of rows, the same numbers with a fraction of the memory
        return np.concatenate([oklab(rgb[y:y + 256]) for y in range(0, rgb.shape[0], 256)], 0)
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
    if r is not None:
        k[r] = False
    lab = oklab(a[..., :3])
    lab[~k] = np.nan
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return np.nanmedian(lab, axis=0)


def grow_face(art, skin, allowed=None, more_ref=None, bridge=None, shine=None):
    """Add touching pixels of the head's own skin material (forehead, temples, scalp, shaved sides, highlights),
    only inside `allowed` (the face envelope, or a bald or shaved head's scalp zone), and never into dark hair, grey
    or white, or coloured things.  `more_ref`: more of this head's own skin colours (OKLab rows: its other turns), so
    a forehead seen from above grows into the colours the same head's forehead has from the front.  `bridge`: pixels
    the growth may pass through without taking them (the brows and eyes between a named forehead and the cheeks)."""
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
    if more_ref is not None and len(more_ref):
        ref = np.unique(np.round(np.concatenate([ref, more_ref]), 3), axis=0)
    hue0 = float(np.median(hue[solid]))
    c0 = float(np.median(C[solid]))
    lmax = float(np.percentile(L[solid], 98))
    hue_hi = lit_hue(lab, solid)
    cmax = float(np.percentile(C[solid], 98)) + GROW_C_OVER
    out = skin.copy()
    frontier = skin & opaque
    passed = np.zeros_like(out)
    for _ in range(GROW_STEPS):
        cand = dilate(frontier, 1) & opaque & ~out & ~passed
        if not cand.any():
            break
        ys, xs = np.nonzero(cand)
        p = lab[ys, xs]
        d = np.min(np.linalg.norm(p[:, None, :] - ref[None, :, :], axis=2), axis=1)
        dh = np.abs((hue[ys, xs] - hue0 + 180) % 360 - 180)
        dh_hi = np.abs((hue[ys, xs] - hue_hi + 180) % 360 - 180)
        same = d <= GROW_DE
        # a highlight: on the hue of the head's middle skin or of its lightest skin (faces turn yellow as they light)
        highlight = ((L[ys, xs] > lmax - 0.02) & (L[ys, xs] <= lmax + GROW_LIGHTER) & (np.minimum(dh, dh_hi) <= GROW_HUE)
                     & (C[ys, xs] >= 0.5 * c0))
        # a colour the head's skin already has is skin at any hue (a face's hue runs from its orange shadows to its
        # yellow highlights); any other must be on the skin's middle hue
        ok = ((same | highlight) & (C[ys, xs] >= GROW_MIN_C) & (L[ys, xs] >= GROW_MIN_L)
              & (C[ys, xs] <= cmax))
        if shine is not None:
            # the near-white shine of a young forehead above the brows (`shine`: never an eye white or grey hair)
            ok |= shine[ys, xs] & (C[ys, xs] < GROW_MIN_C)
        grown = np.zeros_like(out)
        grown[ys[ok], xs[ok]] = True
        out |= grown
        frontier = grown
        if bridge is not None:
            crossed = cand & bridge & ~grown
            passed |= crossed
            frontier = grown | crossed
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


def long_skirt(art, share_others):
    """A long skirt (the owner names it): the lower body (below the hip line of upper_body) down to the lowest
    FEET_SHARE of the figure, where only the feet below the hem show; the hands hanging beside it (within 3 pixels of
    the anatomy core in the top third of that span) are not skirt."""
    opaque = art[..., 3] >= 128
    zone = np.zeros(opaque.shape, bool)
    ys = np.nonzero(opaque.any(1))[0]
    if not len(ys):
        return zone
    top, bottom = ys[0], ys[-1]
    hip = int(np.argmin(upper_body(art, share_others).any(1))) if upper_body(art, share_others).any() else top
    feet = bottom - int(FEET_SHARE * (bottom - top))
    if feet <= hip:
        return zone
    zone[hip:feet] = True
    hands = dilate((share_others >= CORE_SHARE) & opaque, 3)
    hands[hip + int((feet - hip) / 3):] = False
    return zone & ~hands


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


def skin_stats(lab, skin):
    """(hue, median chroma, 98th-percentile chroma, median lightness) of a cell's skin pixels with chroma."""
    C = np.hypot(lab[..., 1], lab[..., 2])
    k = skin & (C >= GROW_MIN_C)
    if k.sum() < 6:
        k = skin
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    return (float(np.median(hue[k])), float(np.median(C[k])), float(np.percentile(C[k], 98)),
            float(np.median(lab[..., 0][k])))


def lit_hue(lab, skin):
    """The hue of a cell's lightest skin (its top tenth by lightness): a VF face runs from orange shadows to yellow
    highlights."""
    L = lab[..., 0]
    k = skin & (np.hypot(lab[..., 1], lab[..., 2]) >= GROW_MIN_C)
    if k.sum() < 6:
        k = skin
    top = k & (L >= np.percentile(L[k], 90))
    return float(np.median(np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))[top] % 360))


def hue_off(lab, hue0):
    """Each pixel's hue minus hue0, in degrees (-180..180)."""
    return (np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) - hue0 + 180) % 360 - 180


def head_features(art, toned, ref):
    """THE OWNER'S RULE (2026-12-04): "Keep eyebrows lips and eye color normal. And eye whites."  The toned pixels of
    one head cell that are features, not skin: (dark, lips, iris).  DARK: brows, lashes and pupils, much darker than
    the head's skin (an outline pixel on the head's edge, beside the background, is the skin's own edge and stays);
    LIPS: redder and richer than the skin and darker; IRIS: blue, green or violet eyes, and a brown or hazel iris
    beside an eye white.  The eye whites are the
    patcher's own eye-white rule, run again when the masks are built.  The head's skin colour is measured on `ref`
    (the workbench's own mask of that cell), so the test is the same before and after."""
    none = np.zeros(toned.shape, bool)
    op = art[..., 3] > 0
    solid = ref & (art[..., 3] >= 128)
    if solid.sum() < 20:
        return none, none, none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, c0, _cmax, l0 = skin_stats(lab, solid)
    dh = hue_off(lab, hue0)
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    edge = dilate(art[..., 3] < 128)
    dark = toned & op & (L < l0 - FEATURE_DARK) & ~edge
    lips = toned & op & (dh <= -LIP_HUE) & (C >= LIP_C * c0) & (L < l0)
    # lips are below the middle of the face; above it only a much redder pixel (a pink brow) counts: an orange
    # forehead shadow under the hair is as red as LIPS asks (VF1 woman 10's big head)
    ys_f = np.nonzero(solid.any(1))[0]
    mid = (ys_f[0] + ys_f[-1]) // 2
    lips[:mid] &= dh[:mid] <= -2 * LIP_HUE
    iris = toned & op & (C > IRIS_C) & (hue > IRIS_HUE[0]) & (hue < IRIS_HUE[1]) & ~dark & ~lips
    # a brown or hazel iris is on the skin's hue, so it is found by its place: darker than the skin, beside an eye
    # white (a near-white piece of at least 3 px inside the head, away from its edge), and the darker pixels it touches
    whites = op & (L > EYE_WHITE_L) & (C < RING_C) & ~dilate(art[..., 3] < 128, 2)
    lbl, n = components(whites)
    for k in range(1, n + 1):
        if (lbl == k).sum() < 3:
            whites[lbl == k] = False
    darker = toned & op & (L < l0 - EYE_DARK) & ~lips
    brown = darker & dilate(whites, 2)
    for _ in range(2):
        brown = brown | (dilate(brown) & darker)
    return dark, lips & ~dark, iris | (brown & ~dark)


def eye_whites(art, skin, pupil_l=PUPIL_L) -> np.ndarray:
    """THE OWNER'S RULE: eye whites are never toned (the Virtual Villagers patcher's head sweep, 2026-12-04: the
    slightly off-white corner and edge pixels of the whites were toned, which makes eyes look smaller in Ebony).  An
    eye white is near-white (OKLab lightness EYE_WHITE_MIN_L or more, chroma under EYE_WHITE_MAX_C) and touches a
    pupil or an iris, or touches such a pixel.  A pupil is a dark piece (lightness under PUPIL_L) of at most PUPIL_MAX
    pixels; an iris a blue, green or purple pixel (hue IRIS_HUE, chroma above IRIS_C).  Of one head cell's art;
    `skin` is the cell's skin.  A pale cheek highlight beside an eye is skin, never an eye white: a near-white pixel
    on the skin's own path (the patcher's eye-white rule, R.pale_skin: on the skin's hue, more chroma than
    PATH_WHITE_C) outside the eye's own box (the bounding box of a pupil or iris and the true white, chroma under
    PATH_WHITE_C, touching it) is left out.  Inside the box it stays eye white: VF's whites are cream at their corners
    and edges (OKLab L about 0.99, chroma 0.03 to 0.05, on the skin's hue), and those are never toned.  A gray or
    brown iris that was toned (a gray eye, below) is returned too, and its white is every near-white or gray
    (EYE_GRAY_L, no hue) pixel joined to it within EYE_NEAR px: the eye keeps its own colour (VF2 women 35 and 36,
    2026-12-06).  `pupil_l`: how dark a pupil is (FACE FINISH passes a lighter one for a brown pupil in a very light
    face)."""
    op = art[..., 3] > 0
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    near_white = op & (L >= EYE_WHITE_MIN_L) & (C < EYE_WHITE_MAX_C)
    dark = op & (L < pupil_l)
    lbl, n = components(dark)
    if n:
        sizes = np.bincount(lbl.ravel(), minlength=n + 1)
        pupil = dark & (sizes[lbl] <= PUPIL_MAX)
    else:
        pupil = dark
    iris = op & (C > IRIS_C) & (hue > IRIS_HUE[0]) & (hue < IRIS_HUE[1])
    # THE EYES, from the anatomy: a pupil or iris piece is an eye's only when under EYE_RING_SKIN of what surrounds it
    # is skin (an eye's pupil sits in its iris, its white and its lashes).  A nostril, a mouth corner or a freckle sits
    # in the skin, so the near-white highlight beside it is skin and keeps its tone.
    base = skin & op & ~near_white & ~(pupil | iris)
    true_gray = op & (L >= EYE_WHITE_MIN_L) & (C < R.PATH_WHITE_C)
    gray_lbl, gn = components(near_white | (op & (L >= EYE_GRAY_L) & (C < R.PATH_WHITE_C)))
    gray_sizes = np.bincount(gray_lbl.ravel(), minlength=gn + 1)
    gray_sizes[0] = 0
    centre = np.zeros(op.shape, bool)
    gray_eye = np.zeros(op.shape, bool)
    rim = np.zeros(op.shape, bool)
    lbl, n = components(pupil | iris)
    for k in range(1, n + 1):
        piece = lbl == k
        ring = dilate(piece) & ~piece & op
        if (ring & base).sum() < EYE_RING_SKIN * max(1, ring.sum()):
            centre |= piece
            continue
        # A GRAY EYE (VF2 women 35 and 36, front views, 2026-12-06): the pupil sits in a gray or brown iris that was
        # toned, so its ring looks like skin.  It is an eye's when under EYE_RING_SKIN of its ring is skin as light as
        # the face (the lit face within EYE_NEAR px less EYE_RIM_DARK) and at least EYE_WHITE_NEAR pixels within 3 px
        # are a white with no hue (a hair strand by a pale forehead has none).  Its iris is the darker pixels within
        # 2 px that are no more colourful than that face (hair is).
        near = dilate(piece, EYE_NEAR) & base
        if near.sum() < 6 or (dilate(piece, 3) & true_gray).sum() < EYE_WHITE_NEAR:
            continue
        # a pupil is round: at most EYE_PUPIL_SPAN px each way (a strand of hair over the forehead is long)
        ys, xs = np.nonzero(piece)
        if ys.max() - ys.min() >= EYE_PUPIL_SPAN or xs.max() - xs.min() >= EYE_PUPIL_SPAN:
            continue
        # and that white is an eye's white, a piece of at least EYE_GRAY_WHITE pixels (a glint on glasses is not)
        if not (gray_sizes[gray_lbl[dilate(piece, 3) & true_gray]] >= EYE_GRAY_WHITE).any():
            continue
        shade =op & ~near_white & (L < np.percentile(L[near], EYE_LIT_Q) - EYE_RIM_DARK)
        if (ring & base & ~shade).sum() < EYE_RING_SKIN * ring.sum():
            gray_eye |= piece
            # the iris keeps its own colour
            rim |= dilate(piece, 2) & shade & (C < EYE_RIM_C * np.median(C[near])) & ~(pupil | iris)
    gray_eye |= rim
    centre |= gray_eye
    # the path is measured on the skin that is not near-white, so it does not move as near-white pixels come and go
    pale = R.pale_skin(lab, skin & op & ~near_white) & near_white
    if pale.any():
        # each eye's box: a pupil or iris and the true white touching it
        true_white = near_white & ~pale
        eye = centre | (true_white & dilate(centre))
        eye |= true_white & dilate(eye)
        box = np.zeros(op.shape, bool)
        lbl, n = components(eye)
        for k in range(1, n + 1):
            ys, xs = np.nonzero(lbl == k)
            if (true_white & (lbl == k)).any():
                box[ys.min():ys.max() + 1, xs.min():xs.max() + 1] = True
        near_white &= ~(pale & ~box)
    first = near_white & dilate(centre)
    out = first | (near_white & dilate(first))
    if centre.any():
        # the rest of the white, joined within EYE_NEAR px to the pupil and the untoned iris around it (a
        # three-quarter view's gray white lies past its brown iris): gray with no hue (at least EYE_GRAY_L, chroma
        # under PATH_WHITE_C, so never a pale cheek on the skin's path, nor a cream scalp by a dark crest of hair); a
        # gray eye's white is any near-white pixel too
        hueless = op & (L >= EYE_GRAY_L) & (C < R.PATH_WHITE_C)
        # for an eye found as before, only a gray white: darker than the lit face (a hueless shine on the bridge of the
        # nose or a pale jewel is lighter, and stays as it is)
        lit = np.percentile(L[base], EYE_LIT_Q) if base.sum() >= 6 else 0.0
        for seed, white in ((centre, hueless & (L < lit)), (gray_eye, hueless | near_white)):
            reach = dilate(seed, EYE_NEAR)
            eye = seed | (dilate(seed, 2) & op & ~skin & ~white)
            while True:
                grow = white & dilate(eye) & reach & ~eye
                if not grow.any():
                    break
                eye |= grow
            out |= eye & white
        out |= rim
    return out


def eye_ring(art, skin, never):
    """THE OWNER'S FIX (2026-12-04, VF2 woman head 7): the pale skin around the eyes is skin; only the eye whites stay
    as they are.  Grows the head's skin, at most RING_STEPS pixels, into pale pixels on the skin's hue with some of its
    chroma (eye whites, grey and white hair have less; blond hair has more than the skin)."""
    op = art[..., 3] >= 128
    solid = skin & op
    if solid.sum() < 20:
        return np.zeros(skin.shape, bool)
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, c0, _cmax, _l0 = skin_stats(lab, solid)
    near_hue = np.minimum(np.abs(hue_off(lab, hue0)), np.abs(hue_off(lab, lit_hue(lab, solid))))
    pale = op & ~never & (L > RING_L) & (near_hue <= RING_HUE) & (C > RING_C) & (C <= c0 + GROW_C_OVER)
    out = skin.copy()
    for _ in range(RING_STEPS):
        grown = dilate(out) & pale & ~out
        if not grown.any():
            break
        out |= grown
    return out & ~skin


def face_holes(art, skin, features):
    """THE OWNER (2026-12-04, of a patchy face: it "reads like he has vitiligo"): every skin pixel of a face is toned,
    highlights included; only the features stay out.  An untoned piece of at most FACE_HOLE_MAX pixels enclosed by the
    face's skin and features, light enough (GROW_MIN_L) and on the skin's hue or nearly colourless (a shine), that
    touches no feature (an eye white touches its iris or pupil, teeth their lips), is skin."""
    op = art[..., 3] >= 128
    out = np.zeros(skin.shape, bool)
    if (skin & op).sum() < 20:
        return out
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, _c0, _cmax, _l0 = skin_stats(lab, skin & op)
    likes = op & (L >= GROW_MIN_L) & ((np.abs(hue_off(lab, hue0)) <= 2 * GROW_HUE) | (C < RING_C))
    hole = R.fill_holes(skin | features) & ~skin & ~features
    if not hole.any():
        return out
    near_feature = dilate(features)
    lbl, n = components(hole)
    for k in range(1, n + 1):
        piece = lbl == k
        if piece.sum() <= FACE_HOLE_MAX and not (piece & near_feature).any() and (piece & likes).sum() == piece.sum():
            out |= piece
    return out


def face_edges(art, skin, features, rounds=EDGE_ROUNDS, hairline=False):
    """THE OWNER (2026-12-04): "Heads still ahve lots of bright pixels. Both male and esp Female": a pixel inside the
    face outline is skin unless it is an eye, a brow, the lips or teeth, or hair, even when it is a near-white highlight
    or a blend at the edge; an edge pixel between the skin and the background is skin; one between the skin and the
    hair is skin when it looks more like the skin than the hair.  Round after round (EDGE_ROUNDS), an untoned pixel
    4-connected to the skin that is no feature, no eye white (a near-white pixel within 2 px of a pupil or iris) and
    no darker than FEATURE_DARK under the skin, is skin when its OKLab colour is nearer this cell's inner skin (toned
    pixels whose 4 neighbours are toned) than its hair (untoned pixels at least 3 px from the skin), or when it is
    enclosed by the face and its features (inside the outline).  Never more than EDGE_DE from the inner skin (a red
    earring, a hat).  `hairline` (HAIRLINE, the owner 2026-12-06): the comparison with the hair is dropped, so the
    skin reaches `rounds` pixels into a pale or light hair edge instead of leaving an untoned band."""
    op = art[..., 3] >= 128
    out = np.zeros(skin.shape, bool)
    solid = skin & op
    if solid.sum() < 20:
        return out
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    _h, _c, _cm, l0 = skin_stats(lab, solid)
    eye = dilate(features, 2) & (L > RING_L) & (C < GROW_MIN_C)
    blocked = features | eye | ~op | (L < l0 - FEATURE_DARK)
    if hairline:
        # the hairline only: nothing within 2 px of an eye, a brow or the lips (cream eye-white corners, a lip's pale
        # middle), and nothing the face encloses (the rules above have decided the inside of the face)
        blocked = blocked | dilate(features, 2) | R.fill_holes(solid | features)
    have = solid.copy()
    for _ in range(rounds):
        inner = have & ~dilate(~have, 1)
        hair = op & ~dilate(have, 3) & ~features
        ref_s = np.unique(np.round(lab[inner if inner.sum() >= 6 else have], 3), axis=0)
        ref_h = np.unique(np.round(lab[hair], 3), axis=0)
        inside = R.fill_holes(have | features) & ~have
        cand = dilate(have, 1) & ~have & ~blocked
        if not cand.any():
            break
        ys, xs = np.nonzero(cand)
        p = lab[ys, xs]
        ds = np.min(np.linalg.norm(p[:, None, :] - ref_s[None, :, :], axis=2), axis=1)
        dh = (np.min(np.linalg.norm(p[:, None, :] - ref_h[None, :, :], axis=2), axis=1) if len(ref_h)
              else np.full(len(p), np.inf))
        ok = (ds <= EDGE_DE) & ((ds < dh) | inside[ys, xs] | hairline)   # hairline: never inside (blocked)
        if not ok.any():
            break
        have[ys[ok], xs[ok]] = True
        out[ys[ok], xs[ok]] = True
    return out


def face_fill(art, skin, ref):
    """THE OWNER (2026-12-06, VF big heads, "splotchy and inconsistently colored at the forehead and cheeks"): the
    forehead and eyelid skin under bangs and in shadow is skin, and an edge pixel that blends the skin with a brow, a
    lash, dark hair or the background takes the tone, so no line of the game's own light skin is left at a boundary.
    One finished big-head cell: what to add.  FILL: from the skin, as far as it reaches (4-connected), every opaque
    pixel of the face's own colours (within FILL_DE of its inner skin), no darker than FEATURE_DARK under it and with
    chroma (GROW_MIN_C: grey and white never), where the face, its features and grey or black hair enclose it (a
    forehead under dark bangs; never hair beside the face, nor any pixel under blond, brown or red hair, whose colours
    can be the face's own).  BLEND: then one ring of pixels between the skin and a darker core (a brow, a lash, dark
    hair): at least FILL_STEP darker than the skin, no darker than FILL_BLEND under it, beside a core at least
    FILL_STEP darker again, grey or on the skin's hue (FILL_HUE) and no richer than FILL_RICH times its chroma (orange
    or red hair never); and one ring of the face's soft outline (alpha under 128).  Never an eye white, an iris, the
    lips, or a pale grey pixel beside an eye."""
    none = np.zeros(skin.shape, bool)
    alpha = art[..., 3]
    op = alpha >= 128
    solid = skin & op
    if solid.sum() < 20:
        return none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, c0, _cm, l0 = skin_stats(lab, solid)
    skin_like = (C < GROW_MIN_C) | ((np.abs(hue_off(lab, hue0)) <= FILL_HUE) & (C <= FILL_RICH * c0))
    reach = R.fill_holes(skin) | dilate(skin, 2)
    dark, lips, iris = head_features(art, reach & (alpha > 0), ref)
    whites = eye_whites(art, skin)
    never = lips | iris | whites | (dilate(dark | iris | whites, 2) & (L > RING_L) & (C < GROW_MIN_C))
    inner = solid & ~dilate(~solid, 1)
    refs = np.unique(np.round(lab[inner if inner.sum() >= 6 else solid], 3), axis=0)
    ds = np.full(skin.shape, np.inf)
    look = (alpha > 0) & ~skin & ~never
    ys, xs = np.nonzero(look)
    if len(ys):
        ds[ys, xs] = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - refs[None, :, :], axis=2), axis=1)
    fill = look & op & (ds <= FILL_DE) & (L >= l0 - FEATURE_DARK) & (C >= GROW_MIN_C)
    shade = op & (L < l0 - FEATURE_DARK) & (C < GROW_MIN_C)
    have = skin.copy()
    while True:
        inside = R.fill_holes(have | dark | lips | iris | whites | shade)
        step = four(have) & fill & ~have & inside
        if not step.any():
            break
        have |= step
    # one ring: a pixel between the skin and a darker core (a brow, a lash, dark hair) that is no lighter than the
    # skin less FILL_STEP and at least FILL_STEP darker than the pixel; or the face's soft outline
    core = op & ~have & ~never & (L < l0 - FEATURE_DARK)
    near_core = np.zeros(skin.shape, bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            q = np.zeros(skin.shape, bool)
            qL = np.full(skin.shape, np.inf)
            ys0, ys1 = max(dy, 0), skin.shape[0] + min(dy, 0)
            xs0, xs1 = max(dx, 0), skin.shape[1] + min(dx, 0)
            q[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx] = core[ys0:ys1, xs0:xs1]
            qL[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx] = L[ys0:ys1, xs0:xs1]
            near_core |= q & (qL <= L - FILL_STEP)
    blend = look & (L >= l0 - FILL_BLEND) & skin_like & (((L <= l0 - FILL_STEP) & near_core) | (alpha < 128))
    have |= four(have) & blend
    return have & ~skin


def four(m):
    """m grown by one pixel, 4-connected."""
    g = m.copy()
    g[1:] |= m[:-1]
    g[:-1] |= m[1:]
    g[:, 1:] |= m[:, :-1]
    g[:, :-1] |= m[:, 1:]
    return g


def hair_pair(young, old, man):
    """THE OWNER: hair is never skin (blond, light-brown, ginger and light-grey hair included; the full audit,
    2026-12-06, found whole long hair toned on VF2's big heads).  A head's young and old drawings (sheets 00 and 10,
    same row and turn) are the same drawing, outline for outline, and the old head's hair is grey: a pixel opaque in
    both that has no hue in one (chroma under GROW_MIN_C) and a colour in the other (at least twice that) is hair that
    greyed, whatever its colour, in pieces of at least PAIR_MIN pixels.  Skin keeps its hue in both, and the eyes,
    teeth and glasses are alike in both.  A man's old head also grows a grey beard and stubble over his young face, so
    on a man only the top PAIR_MEN_TOP of the head counts.  The pair is used only where the two outlines match
    (PAIR_IOU)."""
    none = np.zeros(young.shape[:2], bool)
    o0, o1 = young[..., 3] >= 128, old[..., 3] >= 128
    union = (o0 | o1).sum()
    if not union or (o0 & o1).sum() / union < PAIR_IOU:
        return none
    l0, l1 = oklab(young[..., :3]), oklab(old[..., :3])
    c0, c1 = np.hypot(l0[..., 1], l0[..., 2]), np.hypot(l1[..., 1], l1[..., 2])
    g = GROW_MIN_C
    hair = o0 & o1 & (((c1 < g) & (c0 >= 2 * g)) | ((c0 < g) & (c1 >= 2 * g)))
    if man:
        ys = np.nonzero((o0 & o1).any(1))[0]
        hair[ys[0] + int(PAIR_MEN_TOP * (ys[-1] - ys[0] + 1)):] = False
    lbl, n = components(hair)
    if n:
        sizes = np.bincount(lbl.ravel(), minlength=n + 1)
        sizes[0] = 0
        hair = sizes[lbl] >= PAIR_MIN
    return hair


def hair_leftovers(skin, hair):
    """What HAIR PAIR leaves inside the hair: a curl's thin highlight that kept its hue in both drawings stays a toned
    line through the hair, and a lock's tips stay toned specks along the fringe.  A toned pixel with at least
    LEFT_HAIR of its eight neighbours hair and at most LEFT_SKIN of them toned is hair (LEFT_ROUNDS times, so a line
    goes from its ends in); then a toned piece apart from the cell's biggest toned piece with at least half of the
    pixels around it hair is hair.  Returns the pixels taken out."""
    out = np.zeros(skin.shape, bool)
    if not hair.any() or not skin.any():
        return out
    s, h = skin.copy(), hair.copy()

    def around(m):
        p = np.pad(m, 1).astype(np.int8)
        return sum(p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx]
                   for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)

    for _round in range(LEFT_ROUNDS):
        drop = s & (around(h) >= LEFT_HAIR) & (around(s) <= LEFT_SKIN)
        if not drop.any():
            break
        s &= ~drop
        h |= drop
        out |= drop
    lbl, n = components(s)
    if n > 1:
        sizes = np.bincount(lbl.ravel(), minlength=n + 1)
        sizes[0] = 0
        big = int(sizes.argmax())
        for k in range(1, n + 1):
            if k == big:
                continue
            piece = lbl == k
            ring = dilate(piece) & ~piece
            if ring.any() and (ring & h).sum() * 2 >= ring.sum():
                out |= piece
    return out


def ears(art, skin, ref, hair):
    """THE OWNER: ears are skin (the full audit, 2026-12-06: VF1 big head 5,1 had both ears cream, VF2's old men 46,
    48 their ear edges).  An ear is drawn beside the face, between the face and the background: one big-head cell's
    untoned pieces of opaque pixels within EDGE_DE of its inner skin, no darker than FEATURE_DARK under it, with the
    skin's chroma on its hue (FILL_HUE, no richer than FILL_RICH: a gold earring never) that touch the face, are at
    most EAR_MAX pixels, hold no hair (`hair`, HAIR PAIR) and no eye, brow or lip, and have at least EAR_RING of the
    pixels around them the face or the background (hair beside the face has hair around it), their middle in the top
    EAR_LOW of the face (strands of hair under the chin are not ears)."""
    none = np.zeros(skin.shape, bool)
    alpha = art[..., 3]
    op = alpha >= 128
    solid = skin & op
    if solid.sum() < 20:
        return none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, c0, _cm, l0 = skin_stats(lab, solid)
    dark, lips, iris = head_features(art, (R.fill_holes(skin) | dilate(skin, 2)) & (alpha > 0), ref)
    feats = dark | lips | iris | eye_whites(art, skin)
    cand = (op & ~skin & ~hair & ~feats & (L >= l0 - FEATURE_DARK) & (C >= GROW_MIN_C) & (C <= FILL_RICH * c0)
            & (np.abs(hue_off(lab, hue0)) <= FILL_HUE))
    if not cand.any():
        return none
    inner = solid & ~dilate(~solid, 1)
    refs = np.unique(np.round(lab[inner if inner.sum() >= 6 else solid], 3), axis=0)
    ys, xs = np.nonzero(cand)
    ds = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - refs[None, :, :], axis=2), axis=1)
    cand[ys[ds > EDGE_DE], xs[ds > EDGE_DE]] = False
    out = none.copy()
    lbl, n = components(cand)
    touch = dilate(solid)
    face_ys = np.nonzero(solid.any(1))[0]
    ear_low = face_ys[0] + EAR_LOW * (face_ys[-1] - face_ys[0])      # ears are beside the face, never under the chin
    for k in range(1, n + 1):
        piece = lbl == k
        if piece.sum() > EAR_MAX or not (piece & touch).any() or np.nonzero(piece)[0].mean() > ear_low:
            continue
        ring = dilate(piece) & ~piece
        if ((ring & (skin | ~op)).sum()) >= EAR_RING * ring.sum():
            out |= piece
    if out.any():
        # never a pixel the features check would call a brow, lip or iris once it is toned
        out &= ~np.logical_or.reduce(head_features(art, skin | out, ref))
    return out


def face_finish(art, skin, ref, hair):
    """FACE FINISH (the owner, 2026-12-07, every VF1 and VF2 head: "For porcelain + all tones make sure the facial
    features are apparent. The mouths and eyes disappear." / "and beware of light patches in the hairline" / "fix the
    light pixels in the hairlines"; of a dark-toned man: the whole forehead band between the hairline and the brows
    left pale).  Last on every head cell, after the eye whites.  Returns (add, remove, under).  Each rule is held by where the
    pixel is on the head, never by its colour alone:

    - BROWN PUPILS (remove): an eye whose pupil is brown, not black (lighter than PUPIL_L but at least FEATURE_DARK
      darker than the face's median), as on VF1's bald man 47, had its white toned; its white is found exactly as
      eye_whites() finds a black pupil's.
    - UNDER THE HAIR (add): the strip of skin directly under the hair or bangs, down to the eyes, which HAIRLINE leaves
      alone (it keeps 2 px from every eye): an untoned pixel touching the face (UNDER_ROUNDS rounds) with hair within
      UNDER_HAIR px above it, within EDGE_DE of the face's inner skin, no darker than FEATURE_DARK under it,
      UNDER_RED_MIN to UNDER_RED degrees redder than the skin (the shadow the bangs cast is orange; blond hair is on
      the skin's own hue), with chroma and no richer than FILL_RICH times it (orange or red hair never).  Where no eye
      white is at or above it in its column, a pixel head_features calls a brown iris or a pink brow (it is darker and
      redder than the face, beside the whites) is taken too: it is returned as `under`, which the final features
      check leaves out, as it does the big heads' blended ring.
    - FOREHEAD (add; the owner, 2026-12-07: every forehead and temple pixel between the hair edge and the brows is
      skin, however light, highlight bands and cream specks included): above the eye whites, and beside them at the
      temples, the face grows FOREHEAD_STEPS steps up and out to the hair through pixels no darker than FEATURE_DARK
      under it, within FOREHEAD_HUE of its hue, no richer than FILL_RICH times it, enclosed by the face and the hair;
      a hueless one only in a speck of at most CREAM_SPECK, and never one nearer the hair's colours than the face's
      (a blond strand under the bangs).  Hair and every feature stop it (a light brow stays),
      but the shadow the bangs cast across the face, which the brown-iris and pink-brow tests see, is taken where it
      crosses the middle of the nose's bridge between the two eyes (a brow is over one eye); it is returned in `under`.
    - FACE GAPS (add): the face's own colours (within FILL_DE of its inner skin, with chroma, no darker than
      FEATURE_DARK under it) that the face, its features and dark hair enclose, reached from the face in GAP_STEPS
      steps: the skin around the eyes and between the strands of the bangs (VF1 woman 7's three-quarter view kept
      its whole upper face the game's own).  Blond hair beside the face reaches the head's outline and is never
      enclosed.
    - HAIR EDGE (add): the anti-aliased pixels where the face meets dark hair, which kept the game's own light skin
      and drew a pale rim on the darker tones: an untoned pixel touching the face and touching a dark piece of hair
      (at least FEATURE_DARK darker than the skin, at least EDGE_HAIR_MIN px, reaching the head's outline: hair, never a
      brow, a lash or a pupil inside the face; its median EDGE_HAIR_DARK under the face: the shadows inside blond or
      light-brown hair are hair texture; never rimming an eye white: a glasses' frame) whose colour lies between the two (OKLab, within EDGE_BLEND_DE of the
      line from the face's nearest inner skin colour to the hair's, BLEND_T of the way or less toward the hair).  The
      recolour shades it by its own lightness, so it stays the blend of the toned skin and the hair.
    - SIDE EARS (add): an ear drawn apart from the face (a sideburn or a glasses' arm between them): an untoned piece of
      at most SIDE_EAR_MAX px within FILL_DE of the face's inner skin and on its hue, within EAR_GAP steps of the face, on the
      head's outline (touching the background), beside the face (its middle outside the face's middle half) and in the
      top EAR_LOW of the face.
    Never an eye white, an iris, a pupil, a brow, a lash or the lips (head_features and eye_whites, as the final check
    counts them), and never a pixel of `hair` (HAIR PAIR)."""
    none = np.zeros(skin.shape, bool)
    alpha = art[..., 3]
    op = alpha >= 128
    solid = skin & op
    if solid.sum() < 20:
        return none, none, none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, c0, _cm, l0 = skin_stats(lab, solid)
    dh = hue_off(lab, hue0)
    # BROWN PUPILS
    remove = eye_whites(art, skin, max(PUPIL_L, l0 - FEATURE_DARK)) & skin
    have = skin & ~remove
    whites = eye_whites(art, have) | eye_whites(art, have, max(PUPIL_L, l0 - FEATURE_DARK))
    reach = (R.fill_holes(have) | dilate(have, 3)) & (alpha > 0)
    dark, lips, iris = head_features(art, reach, ref)
    feats = dark | lips | iris | whites
    inner = solid & ~remove & ~dilate(~(solid & ~remove), 1)
    refs = np.unique(np.round(lab[inner if inner.sum() >= 6 else solid], 3), axis=0)

    def dist_to_face(m):
        d = np.full(skin.shape, np.inf)
        ys, xs = np.nonzero(m)
        if len(ys):
            d[ys, xs] = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - refs[None, :, :], axis=2), axis=1)
        return d

    free = op & ~have & ~feats & ~hair
    # the hair: untoned opaque pixels at least 2 px from the face that are no eye white (dark hair by the face is
    # what head_features calls dark)
    hairish = op & ~have & ~whites & ~dilate(have, 1)
    add = none.copy()
    # UNDER THE HAIR
    above = np.zeros(skin.shape, bool)
    for k in range(1, UNDER_HAIR + 1):
        above[k:] |= hairish[:-k]
    # the band between the hair and the eyes: no eye white at or above it in its column.  There the brown-iris and
    # pink-brow tests of head_features (darker or redder than the face, beside an eye white) see the bangs' shadow,
    # so they do not hold it back; the pupils, lashes (dark) and whites still do
    white_above = np.maximum.accumulate(whites, axis=0)
    shadow_ok = op & ~have & ~dark & ~whites & ~hair & ~white_above & (lips | iris)
    likes = ((free | shadow_ok) & above & (L >= l0 - FEATURE_DARK) & (C >= GROW_MIN_C) & (C <= FILL_RICH * c0)
             & (dh >= -UNDER_RED) & (dh <= -UNDER_RED_MIN))
    likes &= dist_to_face(likes) <= EDGE_DE
    for _ in range(UNDER_ROUNDS):
        step = likes & dilate(have | add, 1) & ~add
        if not step.any():
            break
        add |= step
    # the dark hair: a dark piece (not a brow, lash or pupil) of EDGE_HAIR_MIN px or more reaching the head's outline
    core = op & ~have & ~feats & (L < l0 - FEATURE_DARK)
    lbl, n = components(core)
    hair_core = none.copy()
    outline = dilate(alpha < 128, 1)
    for k in range(1, n + 1):
        piece = lbl == k
        if piece.sum() >= EDGE_HAIR_MIN and (piece & outline).any():
            hair_core |= piece
    # FOREHEAD (the owner, 2026-12-07: every forehead and temple pixel between the hair edge and the brows is skin,
    # however light, highlight bands and cream specks included): above the eye whites, and beside them at the
    # temples, the face grows up and out to the hair through anything lighter than FEATURE_DARK under it, within
    # FOREHEAD_HUE of its hue and no richer than FILL_RICH times it, that the face and the hair enclose; a hueless
    # pixel only in a speck of at most CREAM_SPECK (a white streak of hair is longer).  Hair (the pair, dark hair)
    # and every feature (brows, lashes, pupils, irises, lips, whites) stop it.
    if whites.any():
        # above the whites, between the eyes and beside them, down to the eyes' lowest row
        zone = ~white_above & (np.indices(skin.shape)[0] <= np.nonzero(whites)[0].max())
        hueless = op & (C < GROW_MIN_C)
        lbl, n = components(hueless)
        big_white = none.copy()
        for k in range(1, n + 1):
            piece = lbl == k
            if piece.sum() > CREAM_SPECK:
                big_white |= piece
        # the shadow the bangs cast across the face (the brown-iris and pink-brow tests see it beside the eyes): a
        # piece of theirs crossing the middle of the nose's bridge, between the two eyes; a brow is over one eye
        lbl, n = components(whites)
        eyes = sorted(((int((lbl == k).sum()), k) for k in range(1, n + 1)), reverse=True)[:2]
        band = none.copy()
        if len(eyes) == 2:
            xa, xb = (np.nonzero((lbl == k).any(0))[0] for _n, k in eyes)
            left, right = (xa, xb) if xa.mean() < xb.mean() else (xb, xa)
            if left.max() + 1 < right.min():
                mid = (left.max() + right.min()) / 2
                bridge = np.abs(np.indices(skin.shape)[1] - mid) <= 1
                lbl, n = components((lips | iris) & zone & op & ~have & ~dark & ~whites & ~hair)
                for k in range(1, n + 1):
                    piece = lbl == k
                    if (piece & bridge).any():
                        band |= piece
        walls = have | add | feats | hair | hair_core | (op & (L < l0 - FEATURE_DARK))
        fore = (op & ~have & ~(feats & ~band) & ~hair & ~hair_core & zone & ~big_white
                & (L >= l0 - FEATURE_DARK) & (C <= FILL_RICH * c0) & ((np.abs(dh) <= FOREHEAD_HUE) | hueless)
                & R.fill_holes(walls))
        # never a strand of the hair itself: blond or light-brown hair lies within FOREHEAD_HUE of the skin and is
        # light, but its colour is the hair's (a hair colour within FOREHEAD_HAIR_DE, and nearer than the face's
        # nearest inner skin colour, OKLab; VF1 man 29's blond strands under his bangs went black on Ebony, 2026-12-08).  The hair's
        # colours are the hair's above the eyes, outside what the forehead may take: the shadow band under the bangs
        # is no hair colour, nor is anything beside or below the eyes (glasses, the cheek's own edge, an ear beside the
        # temple): only what lies over the eyes' rows and within their columns
        wy, wx = np.nonzero(whites)
        yy, xx = np.indices(skin.shape)
        over = hairish & ~fore & (yy < wy.min()) & (xx >= wx.min()) & (xx <= wx.max())
        hair_cols = np.unique(np.round(lab[over], 3), axis=0)
        if len(hair_cols) and fore.any():
            ys, xs = np.nonzero(fore)
            to_hair = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - hair_cols[None, :, :], axis=2), axis=1)
            fore[ys, xs] = (to_hair >= dist_to_face(fore)[ys, xs]) | (to_hair > FOREHEAD_HAIR_DE)
        for _ in range(FOREHEAD_STEPS):
            step = fore & dilate(have | add, 1) & ~add
            if not step.any():
                break
            add |= step
    under = add.copy()
    # FACE GAPS: the face's own colours the face reaches, around the eyes and between the strands of the bangs
    # that the face, its features and dark hair enclose (blond hair beside the face reaches the head's outline)
    walls = have | add | feats | (op & (L < l0 - FEATURE_DARK))
    gap_like = free & ~add & (C >= GROW_MIN_C) & (L >= l0 - FEATURE_DARK) & R.fill_holes(walls)
    gap_like &= dist_to_face(gap_like) <= FILL_DE
    for _ in range(GAP_STEPS):
        step = gap_like & dilate(have | add, 1) & ~add
        if not step.any():
            break
        add |= step
    # HAIR EDGE: only beside dark hair (the pale rim shows there; the shadows inside blond or light-brown hair are
    # hair texture, never a blend with the face)
    lbl, n = components(hair_core)
    dark_hair = none.copy()
    for k in range(1, n + 1):
        piece = lbl == k
        # (a piece that rims an eye white is a glasses' frame, not hair)
        if np.median(L[piece]) <= l0 - EDGE_HAIR_DARK and not (piece & dilate(whites, 1)).any():
            dark_hair |= piece
    cand = free & ~add & dilate(have | add, 1) & dilate(dark_hair, 1) & ~hair_core
    ys, xs = np.nonzero(cand)
    if len(ys):
        for y, x in zip(ys, xs):
            y0, y1, x0, x1 = max(y - 2, 0), y + 3, max(x - 2, 0), x + 3
            s_win = (have | add)[y0:y1, x0:x1] & op[y0:y1, x0:x1]
            h_win = dark_hair[y0:y1, x0:x1]
            if not s_win.any() or not h_win.any():
                continue
            p = lab[y, x]
            best = np.inf
            for s in lab[y0:y1, x0:x1][s_win]:
                for h in lab[y0:y1, x0:x1][h_win]:
                    v = h - s
                    t = float(np.dot(p - s, v) / max(np.dot(v, v), 1e-9))
                    if 0.0 < t <= BLEND_T:
                        best = min(best, float(np.linalg.norm(p - (s + t * v))))
            if best <= EDGE_BLEND_DE:
                add[y, x] = True
    # SIDE EARS
    face_ys = np.nonzero(solid.any(1))[0]
    face_xs = np.nonzero(solid.any(0))[0]
    ear_low = face_ys[0] + EAR_LOW * (face_ys[-1] - face_ys[0])
    q1 = face_xs[0] + 0.25 * (face_xs[-1] - face_xs[0])
    q3 = face_xs[0] + 0.75 * (face_xs[-1] - face_xs[0])
    ear_like = free & ~add & (C >= GROW_MIN_C) & (np.abs(dh) <= FILL_HUE)
    ear_like &= dist_to_face(ear_like) <= FILL_DE
    lbl, n = components(ear_like)
    near = dilate(have, EAR_GAP)
    for k in range(1, n + 1):
        piece = lbl == k
        ys, xs = np.nonzero(piece)
        if (piece.sum() > SIDE_EAR_MAX or not (piece & near).any() or not (piece & outline).any()
                or ys.mean() > ear_low or q1 <= xs.mean() <= q3):
            continue
        add |= piece
    if add.any():
        # never a pixel the features check would call a brow, lip or iris once it is toned (but the band under the
        # hair, which that check sees as a brown iris or a pink brow: returned on its own so the check leaves it)
        add &= ~(np.logical_or.reduce(head_features(art, have | add, ref)) & ~under) & ~whites
    return add & ~skin, remove, under & add & ~skin


def _dilate8(m: np.ndarray) -> np.ndarray:
    out = dilate(m, 1)
    out[1:, 1:] |= m[:-1, :-1]
    out[1:, :-1] |= m[:-1, 1:]
    out[:-1, 1:] |= m[1:, :-1]
    out[:-1, :-1] |= m[1:, 1:]
    return out


def hair_shadow(art, skin):
    """HAIR SHADOW (the Virtual Villagers patcher's scalp pass, scripts/skin_gate_scalp_2026_12_08.py; Ebony review
    2026-12-08: dark slivers at a receding hairline went black): the skin pixels of one head cell that are the hair's
    own shadow.  The face's middle is the median lightness of the skin from the eye whites' top row to 8 rows under
    their bottom row; a skin pixel above the eyes' top row SHADOW_DARK or more darker than it, or down to their bottom
    row (the temples) SHADOW_EYES darker, joined to the hair (unskinned opaque pixels, never within 3 of an eye white)
    directly or through other such pixels, is hair.  Only on the heads HAIR_SHADOW_HEADS names."""
    op = art[..., 3] >= 200
    m = skin & (art[..., 3] > 0)
    none = np.zeros(skin.shape, bool)
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    eyes = eye_whites(art, skin)
    if not eyes.any():
        eyes = op & ~_dilate8(~op) & ~m & (L >= 0.8) & (C < 0.05)
    if not eyes.any() or m.sum() < 15:
        return none
    rows = np.nonzero(eyes.any(1))[0]
    band = none.copy()
    band[rows.min():rows.max() + 8] = True
    v = L[m & band & ~eyes]
    mid = float(np.median(v)) if v.size else float(np.median(L[m]))
    yy = np.indices(skin.shape)[0]
    dark = m & (((L <= mid - SHADOW_DARK) & (yy < rows.min())) | ((L <= mid - SHADOW_EYES) & (yy <= rows.max())))
    near_eyes = eyes
    for _ in range(3):
        near_eyes = _dilate8(near_eyes)
    hair = op & ~m & ~near_eyes
    take = none.copy()
    while True:
        new = dark & ~take & _dilate8(hair | take)
        if not new.any():
            return take
        take |= new


def face_lines(art, skin):
    """FACE LINES (the Virtual Villagers patcher's face-line pass, scripts/skin_gate_face_lines_2026_12_08.py; Ebony
    review 2026-12-08: crow's feet left as bright yellow flecks): the unskinned pixels of one head cell that are
    wrinkle lines drawn on the skin.  A line is a yellow-green piece (LINE_HUE, at least LINE_C, at most LINE_MAX
    pixels, 8-connected) from the eye whites' top row to LINE_BELOW rows under their bottom, LINE_L light, with
    LINE_NEAR or more skin pixels round one of its pixels and none of it beside an eye's white; and round it nothing
    but skin, the eyes' whites (LINE_WHITE_L, LINE_WHITE_C) and the head's see-through edge, at least two of it skin."""
    alpha = art[..., 3]
    op = alpha >= 200
    m = skin & (alpha > 0)
    none = np.zeros(skin.shape, bool)
    eyes = eye_whites(art, skin)
    if not eyes.any() or m.sum() < 15:
        return none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    H = np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))
    rows = np.nonzero(eyes.any(1))[0]
    yy = np.indices(skin.shape)[0]
    white = eyes | ((L >= LINE_WHITE_L) & (C < LINE_WHITE_C) & op)
    pad = np.pad(m.astype(int), 1)
    near = sum(pad[1 + dy:pad.shape[0] - 1 + dy, 1 + dx:pad.shape[1] - 1 + dx]
               for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    green = op & ~m & (H >= LINE_HUE[0]) & (H <= LINE_HUE[1]) & (C >= LINE_C)
    light = (L >= LINE_L[0]) & (L <= LINE_L[1])
    seed = green & light & ~_dilate8(white & ~m) & (near >= LINE_NEAR) \
        & (yy >= rows.min()) & (yy <= rows.max() + LINE_BELOW)
    lbl, n = components(green)
    out = none.copy()
    for k in range(1, n + 1):
        piece = lbl == k
        if piece.sum() > LINE_MAX or not (piece & seed).any():
            continue
        p = piece & light & ~eyes
        ring = _dilate8(p) & ~p
        if p.any() and not (ring & ~(m | white | (alpha < 128))).any() and (ring & m).sum() >= 2:
            out |= p
    return out


def rich_hair(art, skin):
    """RICH HAIR (the owner, 2026-12-08, every game: no hair toned as skin, no dark patches in light hair): a toned
    pixel above the eye whites' top row at least HAIR_RICH times as colourful (OKLab chroma) as the face's median skin,
    joined (8 ways, through other such pixels) to an untoned one as colourful, is the hair (blond, golden and orange
    hair is far richer than the skin, which the big heads' swept bangs and spiky blond hair cross)."""
    none = np.zeros(skin.shape, bool)
    op = art[..., 3] >= 128
    solid = skin & op
    if solid.sum() < 20:
        return none
    whites = eye_whites(art, skin)
    if not whites.any():
        return none
    lab = oklab(art[..., :3])
    C = np.hypot(lab[..., 1], lab[..., 2])
    rich = op & (C >= HAIR_RICH * float(np.median(C[solid])))
    rich[int(np.nonzero(whites.any(1))[0].min()):] = False
    hair = rich & ~skin
    take = none.copy()
    while True:
        new = rich & skin & ~take & _dilate8(hair | take)
        if not new.any():
            return take
        take |= new


def _brow_out(art, pair, skin, look):
    """The pixels of `look` that stay out as brows: what brows() calls a brow (the toned `skin` with `look` added),
    unless the pixel touches the hair (_changes) and lies BROW_HUE degrees or more off the hair beside it (within 2
    px), as the light-tan edge of a forehead under red bangs does.  A brow beside the hair is the hair's colour."""
    b = brows(art, skin | look) & look
    if not b.any():
        return b
    ch = _changes(art, pair)
    lab = oklab(art[..., :3])
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    out = b.copy()
    for y, x in zip(*np.nonzero(b & _dilate8(ch))):
        win = ch[max(0, y - 2):y + 3, max(0, x - 2):x + 3]
        hh = hue[max(0, y - 2):y + 3, max(0, x - 2):x + 3][win]
        if abs((float(hue[y, x]) - float(np.median(hh)) + 180) % 360 - 180) >= BROW_HUE:
            out[y, x] = False
    return out


def eye_rims(art, skin, ref):
    """EYE RIMS (#204's review, 2026-12-08: VF1 eye whites with a light rim on Ebony): an untoned opaque pixel
    touching an eye white (8 ways) and the toned skin, that is no eye white itself, on the skin's hue (GROW_MIN_C,
    within EDGE_HUE degrees) and no more than EYE_DARK darker than the skin (a darker one beside a white is a brown
    iris or a lash), never the lips or an iris, is the pale skin round the eye: toned, so the eye keeps the art's
    white-on-skin edge and no light ring."""
    none = np.zeros(skin.shape, bool)
    op = art[..., 3] >= 128
    solid = skin & op
    if solid.sum() < 20:
        return none
    whites = eye_whites(art, skin)
    if not whites.any():
        return none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, _c0, _cm, l0 = skin_stats(lab, solid)
    _dark, lips, iris = head_features(art, art[..., 3] > 0, ref)
    return (op & ~skin & ~whites & ~lips & ~iris & _dilate8(whites) & _dilate8(solid) & (C >= GROW_MIN_C)
            & (np.abs(hue_off(lab, hue0)) <= EDGE_HUE) & (L >= l0 - EYE_DARK))


def _changes(art, pair, piece=EDGE_HAIR_PIECE):
    """The opaque pixels a head's other drawing changes (EDGE_SAME_DE or more, OKLab): its hair, which turns gray."""
    o = (art[..., 3] >= 128) & (pair[..., 3] >= 128)
    ch = o & (np.linalg.norm(oklab(art[..., :3]) - oklab(pair[..., :3]), axis=-1) > EDGE_SAME_DE)
    lbl, n = components(ch)
    if not n:
        return ch
    sizes = np.bincount(lbl.ravel(), minlength=n + 1)
    sizes[0] = 0
    return sizes[lbl] >= piece     # a brow grays too, but it is a small piece of its own


def _eye_zone(art, whites, ref):
    """The eyes as HAIRLINE EDGE and NO LIGHT SPECKS keep away from them: the eye whites, and from the whites' top row
    down everything within SPECK_EYES of a white, an iris or a lash or pupil beside them.  Above the whites' top row
    only the whites themselves: low bangs touch the eyes, and their lash line is darker than FEATURE_DARK under the
    skin (never looked at), their brows are left out by brows()."""
    dark, _lips, iris = head_features(art, art[..., 3] > 0, ref)
    eyes = dilate(whites | iris | (dark & dilate(whites | iris, 1)), SPECK_EYES)
    eyes[:int(np.nonzero(whites.any(1))[0].min())] = False
    return eyes | whites


def hairline_edge(art, pair, skin, ref, hair):
    """HAIRLINE EDGE (the owner's rule: foreheads are toned right up to the hair, no light patches; the VF chat,
    2026-12-08: a tan arc along Pam's hairline and down her temples, light specks along r20's hairline and at r5's ears
    on Ebony).  A head's young and old drawings (`art` and `pair`, the same cell of the 00 and 10 sheets) are one
    drawing, and only the hair turns gray (hair_pair): a pixel the same in both (within EDGE_SAME_DE, OKLab) is never
    hair.  EDGE_ROUNDS rings: an untoned opaque pixel the same in both drawings, touching the face (8 ways), down to
    the eyes' bottom row, no darker than EDGE_DARK under the skin, with a hue (GROW_MIN_C) within EDGE_HUE degrees of
    the skin's (the shaded skin edge runs orange toward the hair; a pink bow, a red glasses frame never), touching the
    hair (a piece of at least EDGE_HAIR_PIECE px the other drawing changes; a brow grays too, but alone and small) or
    the see-through (an ear's edge), never the lips, `hair` (HAIR PAIR) or the eyes (_eye_zone), is the shaded edge of
    the skin the game draws against the hair: toned.  A brow, a lid or a wrinkle inside the face touches neither.  Used
    only where the two outlines match (PAIR_IOU)."""
    none = np.zeros(skin.shape, bool)
    alpha = art[..., 3]
    op = alpha >= 128
    solid = skin & op
    o1 = pair[..., 3] >= 128
    union = (op | o1).sum()
    if solid.sum() < 20 or not union or (op & o1).sum() / union < PAIR_IOU:
        return none
    whites = eye_whites(art, skin)
    if not whites.any():
        return none
    lab, lab1 = oklab(art[..., :3]), oklab(pair[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, _c0, _cm, l0 = skin_stats(lab, solid)
    _dark, lips, _iris = head_features(art, alpha > 0, ref)
    look = (op & o1 & ~skin & ~hair & ~lips & ~_eye_zone(art, whites, ref)
            & (np.linalg.norm(lab - lab1, axis=-1) <= EDGE_SAME_DE) & (L >= l0 - EDGE_DARK)
            & (C >= GROW_MIN_C) & (C <= EDGE_RICH * float(np.median(C[solid])))
            & (np.abs(hue_off(lab, hue0)) <= EDGE_HUE))
    # the edge lies between the face and the hair (a pixel the other drawing changes) or the see-through: a brow, a
    # lid or a wrinkle drawn inside the face never does
    look &= _dilate8(_changes(art, pair) | (alpha < 128))
    look &= ~_brow_out(art, pair, skin, look)
    look[int(np.nonzero(whites.any(1))[0].max()) + 1:] = False
    have = solid.copy()
    for _ in range(EDGE_ROUNDS):
        step = look & _dilate8(have) & ~have
        if not step.any():
            break
        have |= step
    return have & ~solid


def light_specks(art, pair, now, gone, ref):
    """NO LIGHT SPECKS (VF2's rule; the VF chat, 2026-12-08: light pixels at Vesta's part and along the hairlines on
    Ebony).  Of `gone` (the pixels to look at: what the brows and hair-shadow passes took out, and the untoned pixels
    no darker than FEATURE_DARK under the skin that are not hair), one sitting in the skin (SPECK_BACK or more of its
    8 neighbours toned), down to the eyes' bottom row and never within SPECK_EYES of an eye white, iris or pupil, is
    toned, SPECK_ROUNDS times over; a brow's or a strand's own pixels, among their own, stay out."""
    none = np.zeros(now.shape, bool)
    whites = eye_whites(art, now)
    if not whites.any():
        return none
    bottom = int(np.nonzero(whites.any(1))[0].max())
    look = gone & ~now & (art[..., 3] >= 128) & ~_eye_zone(art, whites, ref)
    lab = oklab(art[..., :3])
    C = np.hypot(lab[..., 1], lab[..., 2])
    look &= C <= EDGE_RICH * float(np.median(C[now & (art[..., 3] >= 128)]))     # never rich hair (RICH HAIR)
    look &= ~_brow_out(art, pair, now, look)
    look &= ~_changes(art, pair, piece=1)      # a strand's own pixel (it turns gray) is hair
    look[bottom + 1:] = False
    have = now.copy()
    out = none.copy()
    for _ in range(SPECK_ROUNDS):
        cnt = sum(np.pad(have, 1)[1 + dy:1 + dy + have.shape[0], 1 + dx:1 + dx + have.shape[1]].astype(int)
                  for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
        back = look & ~have & (cnt >= SPECK_BACK)
        if not back.any():
            break
        have |= back
        out |= back
    return out


def _neighbours(m):
    """How many of each pixel's 8 neighbours are in `m`."""
    p = np.pad(m, 1).astype(int)
    h, w = m.shape
    return sum(p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)


def _hair_hue(lab, hair):
    """Each pixel's hue as the mean of its `hair` neighbours' (a, b), how many there are, and that mean's chroma."""
    h, w = hair.shape
    a = np.pad(np.where(hair, lab[..., 1], 0.0), 1)
    b = np.pad(np.where(hair, lab[..., 2], 0.0), 1)
    sa = sum(a[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
    sb = sum(b[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
    n = _neighbours(hair)
    return np.degrees(np.arctan2(sb, sa)) % 360, n, np.hypot(sa, sb) / np.maximum(n, 1)


def _off(h1, h2):
    return np.abs((h1 - h2 + 180) % 360 - 180)


def dark_specks(art, toned):
    """NO DARK SPECKS (the VF chat, 2026-12-09: black blotches in Vesta's bangs and part on Ebony; VV's hair-band
    removal): above the eye whites' top row, a toned pixel DARK_SPECK_L or more darker than the skin, sitting in the
    hair (DARK_SPECK_BACK or more of its 8 neighbours untoned hair, that much darker than the skin too) and on the
    hair's own hue (within DARK_SPECK_HUE degrees of those neighbours'), is a hair pixel: no longer toned,
    DARK_SPECK_ROUNDS times over, so a small group inside the hair comes out from its edge in."""
    none = np.zeros(toned.shape, bool)
    op = art[..., 3] >= 128
    solid = toned & op
    if solid.sum() < 20:
        return none
    whites = eye_whites(art, toned)
    if not whites.any():
        return none
    lab = oklab(art[..., :3])
    L = lab[..., 0]
    H = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    l0 = skin_stats(lab, solid)[3]
    dark = op & (L <= l0 - DARK_SPECK_L)
    dark[int(np.nonzero(whites.any(1))[0].min()):] = False
    have = solid.copy()
    out = none.copy()
    for _ in range(DARK_SPECK_ROUNDS):
        hair = dark & ~have
        hh, n, _hc = _hair_hue(lab, hair)
        take = have & dark & (n >= DARK_SPECK_BACK) & (_off(H, hh) <= DARK_SPECK_HUE)
        if not take.any():
            break
        have &= ~take
        out |= take
    return out


def hair_blend(art, toned, ref, taken=None):
    """HAIR BLEND (the VF chat, 2026-12-09: the tan pixels left on Pam's hairline arc on Ebony): above the eye whites'
    top row, an untoned opaque pixel touching the toned face (within BLEND_ROUNDS rings) and the hair (an untoned pixel
    BLEND_HAIR_DARK or more darker than the skin), less dark than that hair but within EDGE_DARK of the skin, within
    BLEND_SKIN_HUE of the skin's hue and BLEND_HUE or more off its hair neighbours' hue (any hue beside black or gray
    hair), no richer than EDGE_RICH of the skin, is the game's blend of the two colors: toned.  A strand is the hair's
    own hue and stays out, and so does a brow (brows(), or `taken`: what the brows pass took) within BLEND_BROW_HUE of
    the hair's hue (Atlas's tan brow under his bangs) -- the brows pass also takes a hairline blend off the hair's hue
    (Pam's arc, r20's hairline), and that is toned; the iris check is not used, as it misfires on bangs above the eyes and no iris lies
    above the whites' top row."""
    none = np.zeros(toned.shape, bool)
    op = art[..., 3] >= 128
    solid = toned & op
    if solid.sum() < 20:
        return none
    whites = eye_whites(art, toned)
    if not whites.any():
        return none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    H = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    hue0, _c0, _cm, l0 = skin_stats(lab, solid)
    _dark, lips, _iris = head_features(art, art[..., 3] > 0, ref)
    hair = op & ~toned & (L <= l0 - BLEND_HAIR_DARK)
    hh, n, hc = _hair_hue(lab, hair)
    look = (op & ~toned & ~hair & ~lips & ~_eye_zone(art, whites, ref) & (n >= 1)
            & (L > l0 - EDGE_DARK) & (C >= GROW_MIN_C) & (C <= EDGE_RICH * float(np.median(C[solid])))
            & (np.abs(hue_off(lab, hue0)) <= BLEND_SKIN_HUE) & ((_off(H, hh) >= BLEND_HUE) | (hc < GROW_MIN_C)))
    look[int(np.nonzero(whites.any(1))[0].min()):] = False
    have = solid.copy()
    for _ in range(BLEND_ROUNDS):
        step = look & _dilate8(have) & ~have
        if not step.any():
            break
        have |= step
    out = have & ~solid
    brow = brows(art, toned | out) | (taken if taken is not None else none)
    return out & ~(brow & (_off(H, hh) < BLEND_BROW_HUE) & (hc >= GROW_MIN_C))


def big_specks(art, toned, ref):
    """NO LIGHT SPECKS on the big heads, the whole face (#207's audit, 2026-12-09: light orange specks on the Details
    portrait on Ebony at the hairline, over the lips and at the neck): an untoned opaque pixel with BIG_SPECK_BACK or more
    of its 8 neighbors toned, on the skin's hue (GROW_MIN_C, within EDGE_HUE degrees), no richer than EDGE_RICH of the
    skin and no darker than FEATURE_DARK under it, never the lips, an eye white or the eyes (_eye_zone, from the whites'
    top row down), is toned, SPECK_ROUNDS times over.  A brow or a line drawn on the face is wider than a speck and has
    fewer toned neighbors: it stays.  The brows come out after it too (brows())."""
    none = np.zeros(toned.shape, bool)
    op = art[..., 3] >= 128
    solid = toned & op
    if solid.sum() < 20:
        return none
    whites = eye_whites(art, toned)
    if not whites.any():
        return none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, _c0, _cm, l0 = skin_stats(lab, solid)
    _dark, lips, _iris = head_features(art, art[..., 3] > 0, ref)
    look = (op & ~toned & ~lips & ~whites & ~_eye_zone(art, whites, ref) & (L >= l0 - FEATURE_DARK)
            & (C >= GROW_MIN_C) & (C <= EDGE_RICH * float(np.median(C[solid])))
            & (np.abs(hue_off(lab, hue0)) <= EDGE_HUE))
    have = solid.copy()
    for _ in range(SPECK_ROUNDS):
        back = look & ~have & (_neighbours(have) >= BIG_SPECK_BACK)
        if not back.any():
            break
        have |= back
    return have & ~solid


def forehead_light(art, pair, toned, ref, old=False):
    """FOREHEAD LIGHT (the owner, 2026-12-10: "fix the light pixels on the foreheads. the eye whites are already correct
    so the rest of the light pixels are skin").  The candidates of one head cell, from the anatomy: untoned opaque
    pixels at least LIGHT_L light and white or cream (chroma under LIGHT_WHITE_C) or on the skin's hue (LIGHT_HUE),
    in 8-joined pieces that
      - sit in the face: at least LIGHT_RING of the pixels around the piece are toned skin, and none is see-through;
      - are a forehead, a hairline gap, the place between the brows or the bridge of the nose: above the eye whites'
        top row, or between two eye whites on the same rows, and never in an eye's box (skin_anatomy.eye_boxes);
      - are no eye: never an eye white, never within LIGHT_EYE_GAP px of one, never touching an iris or the dark
        pixels beside a white or an iris (pupils and lashes), never beside the lips;
      - are no white or gray hair: never in or beside a hueless piece (LIGHT_HAIR_L, LIGHT_HAIR_C) of LIGHT_HAIR_MIN
        px or more, and on an old head (`old`) never a hueless piece (LIGHT_GRAY_C) its young drawing (`pair`)
        changes.
    The rule only finds candidates: hair of the same light colour (blond, platinum, pale orange) and an ornament can
    pass it, so only the pixels of the reviewed list FOREHEAD_LIGHT that it finds are toned (forehead_listed)."""
    none = np.zeros(toned.shape, bool)
    op = art[..., 3] >= 128
    solid = toned & op
    if solid.sum() < 20:
        return none
    whites = eye_whites(art, toned)
    if not whites.any():
        return none
    import skin_anatomy as SA        # the release-gate tools' eye boxes, beside this script
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0 = skin_stats(lab, solid)[0]
    light = op & ~toned & ~whites & (L >= LIGHT_L) & ((C < LIGHT_WHITE_C) | (np.abs(hue_off(lab, hue0)) <= LIGHT_HUE))
    if not light.any():
        return none
    dark, lips, iris = head_features(art, art[..., 3] > 0, ref)
    eye = whites | iris | (dark & dilate(whites | iris, 1))
    near_eye = dilate(whites, LIGHT_EYE_GAP)
    boxes = SA.eye_boxes(lab, art[..., 3] > 0, art.shape[0] > 80)
    rows = np.nonzero(whites.any(1))[0]
    top, bottom = int(rows.min()), int(rows.max())
    hueless = op & ~toned & ~whites & (L >= LIGHT_HAIR_L) & (C < LIGHT_HAIR_C)
    hl, hn = components(hueless)
    hsize = np.bincount(hl.ravel(), minlength=hn + 1)
    hsize[0] = 0
    same = (pair[..., 3] >= 128) & (np.linalg.norm(lab - oklab(pair[..., :3]), axis=-1) <= EDGE_SAME_DE)
    wl, wn = components(whites)
    xs_all = np.arange(art.shape[1])[None, :]
    out = none.copy()
    lbl, n = components(light)
    for k in range(1, n + 1):
        piece = lbl == k
        ring = dilate(piece) & ~piece
        ys, xs = np.nonzero(piece)
        if ys.min() > bottom or (ring & eye).any() or (dilate(piece) & lips).any() or (ring & ~op).any():
            continue
        if (piece & near_eye).any() or (piece & boxes).any():
            continue
        if (ring & solid).sum() < LIGHT_RING * ring.sum():
            continue
        if (hsize[hl[dilate(piece)]] >= LIGHT_HAIR_MIN).any():
            continue
        band = slice(ys.min(), ys.max() + 1)
        between = wn >= 2 and ((wl > 0) & (xs_all < xs.min()))[band].any() and ((wl > 0) & (xs_all > xs.max()))[band].any()
        if ys.min() >= top and not between:
            continue
        if old and float(C[piece].mean()) < LIGHT_GRAY_C and float(same[piece].mean()) < 1:
            continue
        out |= piece
    return out


def forehead_listed(game, sheet, r, c, shape):
    """The pixels FOREHEAD_LIGHT lists for one head cell of a game ("x:y" pairs, in the cell)."""
    out = np.zeros(shape, bool)
    for pair in FOREHEAD_LIGHT.get(game, {}).get((sheet, r, c), "").split():
        x, y = pair.split(":")
        out[int(y), int(x)] = True
    return out


def forehead_sheet(game, sheet, shape):
    """The pixels FOREHEAD_LIGHT lists on a whole head sheet of a game (bool, `shape`: the sheet's height, width)."""
    out = np.zeros(shape[:2], bool)
    if sheet not in LAYOUT:
        return out
    for (s, r, c) in FOREHEAD_LIGHT.get(game, {}):
        if s == sheet:
            sl = cell(out, sheet, r, c)
            out[sl] |= forehead_listed(game, sheet, r, c, out[sl].shape)
    return out


# BOTH EYES ALIKE (the owner, 2026-12-10: "fix this guy's eyes. the right one should be like the left. same for all
# heads" / "i mean the right eye is not a neat circle like the left one. and the smeared eye too."): the reviewed list,
# per head cell, of the light bridge pixels toned and the stock eye-white pixels untoned (skin_eyes_reviewed_2026_12_10.
# json, beside this script; "row:column" in the cell).  tools/vf1_skin_masks.py applies it last, after the rules.
EYES_FILE = Path(__file__).resolve().with_name("skin_eyes_reviewed_2026_12_10.json")


def _eyes_reviewed(path=EYES_FILE):
    """{(sheet, row, column): (tone, untone)}: each a list of (y, x) in the cell."""
    out = {}
    if not path.is_file():
        return out
    for key, v in json.loads(path.read_text(encoding="utf-8"))["cells"].items():
        sheet, r, c = key.split()
        out[(sheet, int(r), int(c))] = tuple([tuple(int(n) for n in yx.split(":")) for yx in v[k].split()]
                                             for k in ("tone", "untone"))
    return out


EYES_REVIEWED = _eyes_reviewed()


def eyes_listed(sheet, r, c, shape):
    """The reviewed eye pixels of one head cell: (tone, untone) as boolean pictures of `shape` (the cell's)."""
    planes = [np.zeros(shape[:2], bool), np.zeros(shape[:2], bool)]
    for plane, pts in zip(planes, EYES_REVIEWED.get((sheet, r, c), ((), ()))):
        for y, x in pts:
            plane[y, x] = True
    return tuple(planes)


def eyes_sheet(sheet, shape):
    """The reviewed eye pixels on a whole head sheet: (tone, untone), boolean, `shape` the sheet's (height, width)."""
    tone, untone = np.zeros(shape[:2], bool), np.zeros(shape[:2], bool)
    if sheet not in LAYOUT:
        return tone, untone
    for (s, r, c) in EYES_REVIEWED:
        if s == sheet:
            sl = cell(tone, sheet, r, c)
            t, u = eyes_listed(sheet, r, c, tone[sl].shape)
            tone[sl] |= t
            untone[sl] |= u
    return tone, untone


def brows(art, skin):
    """BROWS (the Virtual Villagers patcher's brows pass, scripts/skin_gate_brows_2026_12_08.py; the owner's rule:
    brows are never skin): the skin pixels of one head cell that are brows.  The band: BROW_TOP to BROW_BOTTOM rows
    over an eye white's top row, across its columns and BROW_SIDE more on either side.  Brow-coloured: BROW_DARK or
    more darker (OKLab) than the cell's median skin, or BROW_SOFT darker and grayer (chroma under BROW_GRAY of the
    skin's) or BROW_HUE degrees or more off the skin's hue (hair-coloured).  A piece of those (8-connected) touching
    an eye white -- the white grown through the light hueless unskinned pixels joined to it (BROW_WHITE_L,
    BROW_WHITE_C) -- is the lash line, an eye feature the contrast rule keeps toned: it stays."""
    op = art[..., 3] > 0
    m = skin & op
    none = np.zeros(skin.shape, bool)
    if m.sum() < 15:
        return none
    eyes = eye_whites(art, skin)
    if not eyes.any():
        return none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    H = np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))
    mid, mid_c = np.median(L[m]), np.median(C[m])
    mid_h = np.degrees(np.arctan2(np.median(lab[..., 2][m]), np.median(lab[..., 1][m]))) % 360
    off = np.abs((H - mid_h + 180) % 360 - 180)
    coloured = (L <= mid - BROW_DARK) | ((L <= mid - BROW_SOFT) & ((C < BROW_GRAY * mid_c) | (off >= BROW_HUE)))
    band = none.copy()
    lbl, n = components(eyes)
    for k in range(1, n + 1):
        ys, xs = np.nonzero(lbl == k)
        y0 = ys.min()
        band[max(0, y0 - BROW_TOP):max(0, y0 - BROW_BOTTOM + 1),
             max(0, xs.min() - BROW_SIDE):xs.max() + BROW_SIDE + 1] = True
    cand = m & band & coloured
    pieces, n = components(cand)
    if not n:
        return none
    # the whole white (eye_whites can stop a row short of its edge): the light unskinned pixels joined to it
    joinable = eyes | (op & ~m & (L >= BROW_WHITE_L) & (C < BROW_WHITE_C))
    jl, _jn = components(joinable)
    whole = np.isin(jl, np.unique(jl[eyes]))
    lash = np.unique(pieces[_dilate8(whole)])
    return cand & ~np.isin(pieces, lash[lash > 0])


def limbs_and_holes(art, skin, never, bands, other_lab, ends=None, others=None):
    """THE OWNER'S RULE (2026-12-04): "account for hands connected to arms and wrists. and legs and feet. if i didn't
    specify any bracelets or anklets assume theyre connected."  One body cell: (limbs, holes) to add.
    LIMBS: the cell's skin grows, at most LIMB_STEPS pixels, into touching pixels of its own skin colours (within
    GROW_DE of one of them, on its hue, never richer than its skin: so never an orange or yellow cloth) and only where
    the other outfits show skin of about that colour at that very spot in that pose (`other_lab`, within ANCHOR_DE:
    the anatomy, so a skin-coloured skirt or shorts never), or, on the lit side of an arm or leg, of the very colour
    (ANCHOR_DE / 2) of the skin at least LIMB_SHARE of the other outfits show there, or its shading there (the skin's
    hue within SHADE_HUE, chroma falling with lightness as the skin's does, SHADE_RATIO); on an outfit with bracelets or
    anklets (`bands`) it does not grow.  At the hands and feet (`ends`: within 3 pixels of the anatomy hands, and the lowest FEET_SHARE of the
    figure) it also takes, at most 2 pixels out, a lighter shine of the skin (lighter than its median, on its hue,
    with at least half its chroma and no more than its richest), as on a sandalled foot.  FINGERS: a piece of at
    least 2 pixels apart from the skin (fingers showing under a folded arm) is skin when every pixel of it is one of
    the cell's skin colours (within GROW_DE), on its hue, no richer than its skin, and matches the skin other outfits
    show at that very spot (ANCHOR_DE) where at least FINGER_SHARE of them are skin (`others`).  HOLES: an untoned
    piece of at most HOLE_MAX pixels enclosed by the skin, on its hue, is its shading.  Never in `never` (the
    torso)."""
    none = np.zeros(skin.shape, bool)
    op = art[..., 3] >= 128
    solid = skin & op
    if solid.sum() < 6:
        return none, none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    hue0, _c0, cmax, _l0 = skin_stats(lab, solid)
    dh = np.abs(hue_off(lab, hue0))
    free = op & ~never & (dh <= 2 * GROW_HUE) & (C >= GROW_MIN_C) & (L >= GROW_MIN_L)
    limbs = none.copy()
    with np.errstate(invalid="ignore"):
        d_other = np.linalg.norm(lab - other_lab, axis=2)
        anchored = d_other <= ANCHOR_DE    # NaN (no other outfit is skin): False
        # the lit side of an arm or leg is richer than the cell's toned skin: it is taken where it is the very colour
        # (half the anchor distance) of the skin a good share of the other outfits show there
        matches = (d_other <= ANCHOR_DE / 2) & (others >= LIMB_SHARE) if others is not None else np.zeros_like(skin)
    # ... and its shading: the skin's own hue, darker, its chroma falling with its lightness as the skin's does
    if others is not None:
        ratio = _c0 / max(_l0, 1e-6)
        matches = matches | ((dh <= SHADE_HUE) & (np.abs(C / np.maximum(L, 1e-6) - ratio) <= SHADE_RATIO)
                             & (L >= SHADE_MIN_L) & (others >= LIMB_SHARE))
    if not bands:
        ref = np.unique(np.round(lab[solid & (C >= GROW_MIN_C)], 3), axis=0)
        out = skin.copy()
        for _ in range(LIMB_STEPS):
            cand = dilate(out) & free & ~out & ((anchored & (C <= cmax + GROW_C_OVER)) | matches)
            if not cand.any() or not len(ref):
                break
            ys, xs = np.nonzero(cand)
            d = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - ref[None, :, :], axis=2), axis=1)
            ok = (d <= GROW_DE) | matches[ys, xs]
            if not ok.any():
                break
            out[ys[ok], xs[ok]] = True
        if ends is not None:
            shine = (free & ends & (L >= _l0) & (C >= 0.5 * _c0) & (C <= cmax + GROW_C_OVER))
            for _ in range(2):
                grown = dilate(out) & shine & ~out
                if not grown.any():
                    break
                out |= grown
        if others is not None and len(ref):
            cand = free & anchored & ~out & (C <= cmax + GROW_C_OVER) & (others >= FINGER_SHARE)
            if cand.any():
                ys, xs = np.nonzero(cand)
                d = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - ref[None, :, :], axis=2), axis=1)
                cand[ys[d > GROW_DE], xs[d > GROW_DE]] = False
                lbl, n = components(cand)
                near = dilate(out, FINGER_NEAR)
                for k in range(1, n + 1):
                    piece = lbl == k
                    if piece.sum() >= 2 and (piece & near).any():
                        out |= piece
        limbs = out & ~skin
    have = skin | limbs
    holes = none.copy()
    hole = R.fill_holes(have) & ~have
    if hole.any():
        lbl, n = components(hole)
        for k in range(1, n + 1):
            piece = lbl == k
            if piece.sum() <= HOLE_MAX and (piece & free & (C <= HOLE_C_OVER * (cmax + GROW_C_OVER))).sum() == piece.sum():
                holes |= piece
    return limbs, holes


def sweep(art, skin, never, keep):
    """As VV's sheets do (skin_tone_sheets.py): a free pixel whose 8 neighbours are at least SWEEP_SIDES the other way
    follows them, twice.  A toned speck on cloth goes (never in `keep`, the hands and neck every outfit shows); an
    untoned speck in skin comes on only when it is on the skin's hue and no richer than its shading (never in
    `never`).  Returns (skin, removed, added)."""
    op = art[..., 3] >= 128
    out = skin.copy()
    if (skin & op).sum() < 6:
        return out, np.zeros_like(skin), np.zeros_like(skin)
    lab = oklab(art[..., :3])
    C = np.hypot(lab[..., 1], lab[..., 2])
    hue0, _c0, cmax, _l0 = skin_stats(lab, skin & op)
    likes = op & ~never & (np.abs(hue_off(lab, hue0)) <= 2 * GROW_HUE) & (C >= GROW_MIN_C) & (C <= HOLE_C_OVER * (cmax + GROW_C_OVER))
    for _ in range(2):
        on = np.pad(out & op, 1)
        off = np.pad(~out & op, 1)
        n_on = sum(np.roll(np.roll(on, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)[1:-1, 1:-1]
        n_off = sum(np.roll(np.roll(off, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)[1:-1, 1:-1]
        lbl, n = components(out & op)
        size = np.bincount(lbl.ravel(), minlength=n + 1)[lbl]
        gone = out & op & (n_off >= SWEEP_SIDES) & ~keep & (size < SPECK_MAX)    # a thin finger is no speck
        come = ~out & likes & (n_on >= SWEEP_SIDES)
        if not gone.any() and not come.any():
            break
        out = (out & ~gone) | come
    return out, skin & ~out, out & ~skin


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


def cloth_islands(art, skin, others):
    """THE OWNER'S CHECK (2026-12-04, "Check all masks for problems"): a toned piece of at least 3 px that touches no
    anatomy hand or neck (CORE_SHARE) and does not reach the feet (FEET_SHARE), is enclosed by untoned pixels (at least 90% of the 2 px ring around it) and has
    the colour of that ring (OKLab ISLAND_DE between their medians) is a patch of the garment around it, not skin: a
    khaki knee inside khaki trousers, a print piece of a sweater or a dress."""
    op = art[..., 3] >= 128
    out = np.zeros(skin.shape, bool)
    toned = skin & op
    if not toned.any():
        return out
    lab = oklab(art[..., :3])
    core = dilate(others >= CORE_SHARE, 1)
    ys = np.nonzero(op.any(1))[0]
    feet = np.zeros(op.shape, bool)
    feet[ys[-1] - int(FEET_SHARE * (ys[-1] - ys[0])):] = True   # the feet are the hands-and-feet rule's
    lbl, n = components(toned)
    for k in range(1, n + 1):
        piece = lbl == k
        if piece.sum() < 3 or (piece & (core | feet)).any():
            continue
        ring = dilate(piece, 2) & ~piece & op
        un = ring & ~skin
        if not ring.any() or un.sum() < 0.9 * ring.sum():
            continue
        if np.linalg.norm(np.median(lab[piece], 0) - np.median(lab[un], 0)) <= ISLAND_DE:
            out |= piece
    return out


def consistency(sheets, new_skin, soft_on, rounds=None, long_rows=(), never_add=None, exempt=None, keep=None):
    """THE OWNER'S RULES (2026-12-03), on every outfit row of every body sheet (bodies, actions, sit, highrez), after
    the description rules, round after round until a round changes nothing.  An outfit's OWN SKIN colours are the
    colours it tones at its anatomy hands and neck (other outfits >= CORE_SHARE skin there), over all its frames,
    that it tones in at least 1 - GARMENT_CLOTH of its pixels.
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
            outfit's skin colours), in pieces of at least FOOT_PIECE pixels or touching the skin.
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
                    own.setdefault(r, []).append((fine[sheet][sl][core], coarse[sheet][sl][core]))
            frac = {r: st[0] / np.maximum(st[0] + st[1], 1) for r, st in stats.items()}   # toned share per colour
            counts = {r: st[0] + st[1] for r, st in stats.items()}                       # pixels per colour
            for r, parts in own.items():
                # a hand or neck colour the outfit leaves untoned almost everywhere (shorts behind a hand) is not
                # its skin
                ob = np.zeros(nf ** 3, bool)
                for fb, cb in parts:
                    ob[fb[frac[r][cb] >= 1 - GARMENT_CLOTH]] = True
                own[r] = grow_bins(ob, nf)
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
                    if (sex, r) in long_rows:
                        zone |= long_skirt(a, others)       # a long skirt is cloth like the torso
                    if exempt is not None:
                        zone &= ~exempt[sheet][sl]          # a bare midriff (MIDRIFF) is not the chest
                    # removals: torso and garments
                    torso = toned & zone
                    cand = toned & ~torso & (1 - f >= GARMENT_CLOTH) & ~ownskin
                    garment = np.zeros_like(cand)
                    if cand.any():
                        near, known = near_others(r, cand, lab)
                        # THE OWNER (2026-12-04): "Why in the heck are the tan clothes still colored?"  Where a hand
                        # swings over tan, khaki or cream trousers, the other outfits' hands there have the trousers'
                        # colour, so "near" cannot tell.  A colour this outfit leaves untoned almost everywhere
                        # (GARMENT_SURE, in at least GARMENT_SURE_MIN of its pixels) is its cloth even there.
                        sure = (1 - f >= GARMENT_SURE) & (counts[r][coarse[sheet][sl]] >= GARMENT_SURE_MIN)
                        garment = cand & ((known & ~near) | sure)
                    # additions: bare hands and feet
                    chroma = np.hypot(lab[..., 1], lab[..., 2])
                    skinlike = op & ~toned & ~zone & ownskin & (f >= GARMENT_SKIN) & (chroma >= GROW_MIN_C)
                    hz = skinlike & dilate((others >= CORE_SHARE) & op, 3)
                    hands = hz & near_others(r, hz, lab)[0] if hz.any() else np.zeros_like(hz)
                    ys = np.nonzero(op.any(1))[0]
                    fz = np.zeros_like(op)
                    fz[ys[-1] - int(FEET_SHARE * (ys[-1] - ys[0])):] = True
                    feet = skinlike & fz & ~hands
                    if feet.any():
                        # a foot is a piece: specks on a shoe that only happen to match are not (SWEEP)
                        lbl, n = components(feet)
                        touch = dilate(toned & op)
                        for k in range(1, n + 1):
                            piece = lbl == k
                            if piece.sum() < FOOT_PIECE and not (piece & touch).any():
                                feet &= ~piece
                    off = torso | garment
                    if keep is not None:
                        off &= ~keep[sheet][sl]             # the long socks' strip (LONG_SOCKS) is skin
                    if never_add is not None:
                        # what PANTS_CLOTH / UPPER_CLOTH took out (the outfit's own cloth) never comes back
                        hands &= ~never_add[sheet][sl]
                        feet &= ~never_add[sheet][sl]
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


def consistency_check(sheets, new_skin, soft_on, long_rows=(), never_add=None, exempt=None, keep=None) -> list[int]:
    """The same tests, one round, on the final masks, changing nothing: [torso, garment, hands, feet] pixels still
    wrong (all must be 0)."""
    left = consistency(sheets, {s: v.copy() for s, v in new_skin.items()},
                       {s: v.copy() for s, v in soft_on.items()}, rounds=1, long_rows=long_rows, never_add=never_add, exempt=exempt, keep=keep)
    return [sum(v[i] for v in left.values()) for i in range(4)]


def audit_cell(art, toned, ref, kind, others, olab=None, head_ref=None):
    """THE OWNER'S CHECK (2026-12-04: "Check all masks for problems, uncolored arms hands feet etc"), on one finished
    cell: (missed, hair) pixels.  MISSED: an untoned pixel touching the skin or enclosed by it whose colour is one of
    the cell's own toned skin colours (within GROW_DE), light and coloured enough (GROW_MIN_L, GROW_MIN_C), and not a
    feature; on a body only where the other outfits show skin of that colour there (ANCHOR_DE: so never a
    skin-coloured cloth) and never in the torso; on a head only inside the face envelope.  HAIR: a toned head pixel
    where under RARE_SHARE of the other heads are skin, of no colour this head's skin has in any turn (`head_ref`)."""
    op = art[..., 3] >= 128
    solid = toned & op
    none = np.zeros(toned.shape, bool)
    if solid.sum() < 6:
        return none, none
    lab = oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    cand = op & ~toned & (dilate(solid) | R.fill_holes(solid)) & (L >= GROW_MIN_L) & (C >= GROW_MIN_C)
    hair = none
    if kind == "head":
        cand &= others >= ENVELOPE
        cand &= ~np.logical_or.reduce(head_features(art, cand, ref))
        hair = solid & (others < RARE_SHARE)
        if hair.any() and head_ref is not None and len(head_ref):
            ys, xs = np.nonzero(hair)
            d = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - head_ref[None, :, :], axis=2), axis=1)
            hair[ys[d <= GROW_DE], xs[d <= GROW_DE]] = False
    else:
        with np.errstate(invalid="ignore"):
            cand &= np.linalg.norm(lab - olab, axis=2) <= ANCHOR_DE
        cand &= ~(upper_body(art, others) & (others < TORSO_CORE) & ~dilate(others >= 0.2, TORSO_AWAY))
    if not cand.any():
        return none, hair
    ref_c = np.unique(np.round(lab[solid & (C >= GROW_MIN_C)], 3), axis=0)
    if not len(ref_c):
        return none, hair
    ys, xs = np.nonzero(cand)
    d = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - ref_c[None, :, :], axis=2), axis=1)
    missed = none.copy()
    missed[ys[d <= GROW_DE], xs[d <= GROW_DE]] = True
    return missed, hair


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
                    if "LONG_SKIRT" in ops:
                        nk = nk & ~long_skirt(a, others)
                    if "FLAG_TORSO" in ops:
                        n = torso_pieces(nk, others, upper)
                        if n:
                            review(sheet, r, c, f"{n} skin pixels on the upper body above the top or at the "
                                   "shoulders (not settled by the description); left as they are")
                    if not [o for o in ops if o not in LATE_OPS]:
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

    soft_on = {s: (v[1][..., 3] > 0) & (v[1][..., 3] < 128) for s, v in sheets.items()}
    soft_before = {s: v.copy() for s, v in soft_on.items()}

    def each_cell(kind):
        """(sex, sheet, r, c, others, cell slice) of every cell of that kind, with the other rows' skin share."""
        for sex in ("m", "f"):
            for sheet in (body_sheets(sex) if kind == "body" else head_sheets(sex)):
                art, _mask, skin = sheets[sheet]
                for c in sheet_columns(sheet, sex):
                    s_, o_ = share_of_others(new_skin[sheet], art, sheet, c)
                    tot_s, tot_o = s_.sum(0), o_.sum(0)
                    for r in range(LAYOUT[sheet][1]):
                        yield sex, sheet, r, c, (tot_s - s_[r]) / np.maximum(tot_o - o_[r], 1), cell(art, sheet, r, c)

    def torso_zone(a, others, sex=None, r=None):
        """The torso (never skin), and on an outfit with a long skirt the skirt below the hands."""
        up = upper_body(a, others)
        z = up & (others < TORSO_CORE) & ~dilate(others >= 0.2, TORSO_AWAY)
        ops = rules["bodies"].get((sex, r), ((), ""))[0]
        if "TORSO_CLOTH" in ops:
            # the owner named this torso cloth: nothing grows where under a fifth of the others show skin, away from
            # the arms and neck (a skin-coloured waistband or print is the garment's)
            z = z | (up & (others < 0.2) & ~dilate(others >= 0.2, 2))
        if "LONG_SKIRT" in ops:
            z = z | long_skirt(a, others)
        return z

    # the owner's rules for faces: brows, lips, eye colour and eye whites stay as they are; the pale skin around the
    # eyes is skin
    feats = {"dark (brows, lashes, pupils)": 0, "lips": 0, "irises": 0, "eye ring and face holes added": 0}
    head_ref: dict = {}
    for sex, sheet, r, c, _others, sl in each_cell("head"):
        a = sheets[sheet][0][sl]
        if (sheet, sex, r) not in head_ref:
            # this head's own skin colours in every turn (the workbench mask, without its features)
            parts = []
            for c2 in sheet_columns(sheet, sex):
                sl2 = cell(sheets[sheet][0], sheet, r, c2)
                a2, k2 = sheets[sheet][0][sl2], sheets[sheet][2][sl2] & (sheets[sheet][0][sl2][..., 3] >= 128)
                k2 = k2 & ~np.logical_or.reduce(head_features(a2, k2, k2))
                lab2 = oklab(a2[..., :3])
                parts.append(lab2[k2 & (np.hypot(lab2[..., 1], lab2[..., 2]) >= GROW_MIN_C)])
            head_ref[(sheet, sex, r)] = np.unique(np.round(np.concatenate(parts), 3), axis=0)
        s_, o_ = share_of_others(sheets[sheet][2], sheets[sheet][0], sheet, c)
        envelope = (s_.sum(0) - s_[r]) / np.maximum(o_.sum(0) - o_[r], 1) >= ENVELOPE
        op_h = a[..., 3] >= 128
        if op_h.any() and not (new_skin[sheet][sl] & op_h).any() and len(head_ref[(sheet, sex, r)]):
            # a turn the workbench mask left empty (the eye sweep: top-down turns with the whole face untoned): its
            # seed is where at least CORE_SHARE of the other heads are skin, in this head's own skin colours; the
            # face growth below fills the rest
            core_h = op_h & ((s_.sum(0) - s_[r]) / np.maximum(o_.sum(0) - o_[r], 1) >= CORE_SHARE)
            if core_h.any():
                lab_s = oklab(a[..., :3])
                ys, xs = np.nonzero(core_h)
                d = np.min(np.linalg.norm(lab_s[ys, xs][:, None, :] - head_ref[(sheet, sex, r)][None, :, :], axis=2),
                           axis=1)
                seed = np.zeros(core_h.shape, bool)
                seed[ys[d <= GROW_DE], xs[d <= GROW_DE]] = True
                new_skin[sheet][sl] |= seed
                feats.setdefault("empty turns seeded", 0)
                feats["empty turns seeded"] += 1
        head_rule = rules["heads"].get((sex, r), ("", ""))
        named_forehead = head_rule[0] == "GROW_FACE" and "forehead" in head_rule[1]
        if named_forehead:
            # a forehead the owner named: where this head's face sits higher than the others' (its brow and the lit
            # skin around its eye where most heads have hair), its light skin grows too
            envelope = envelope | (oklab(a[..., :3])[..., 0] >= FACE_LIGHT)
        if (sheet, sex, r, "pal") not in head_ref and not head_rule[0] == "GROW_SCALP":
            # THE OWNER: hair is never skin (tan, straw, blond and grey included; the eye sweep found old pale-blond
            # and tan hair toned).  This head's own palettes over all its turns: its FACE is what it tones where at
            # least CORE_SHARE of the other heads are skin; its HAIR what it leaves untoned where under RARE_SHARE are,
            # 3 px or more from its skin.
            face_p, hair_p = [], []
            for c2 in sheet_columns(sheet, sex):
                sl2 = cell(sheets[sheet][0], sheet, r, c2)
                a2 = sheets[sheet][0][sl2]
                s2, o2 = share_of_others(sheets[sheet][2], sheets[sheet][0], sheet, c2)
                sh2 = (s2.sum(0) - s2[r]) / np.maximum(o2.sum(0) - o2[r], 1)
                op2 = a2[..., 3] >= 128
                lab2 = oklab(a2[..., :3])
                # an old head's hair may be toned over its whole face's sides: its face is only its deepest core,
                # with the young head's face (same row and turn)
                deep = 0.85 if sheet.endswith("10") else CORE_SHARE
                face_p.append(lab2[op2 & new_skin[sheet][sl2] & (sh2 >= deep)])
                # the hair's own mass: 3 px or more from the skin (a thin untoned forehead strip is not hair)
                hair_p.append(lab2[op2 & ~new_skin[sheet][sl2] & (sh2 < RARE_SHARE) & ~dilate(new_skin[sheet][sl2], 3)])
                if sheet.endswith("10"):
                    young = sheet[:-2] + "00"
                    a3 = sheets[young][0][sl2]
                    s3, o3 = share_of_others(sheets[young][2], sheets[young][0], young, c2)
                    sh3 = (s3.sum(0) - s3[r]) / np.maximum(o3.sum(0) - o3[r], 1)
                    face_p.append(oklab(a3[..., :3])[(a3[..., 3] >= 128) & new_skin[young][sl2] & (sh3 >= CORE_SHARE)])
            face_p, hair_p = (np.unique(np.round(np.concatenate(p), 3), axis=0) for p in (face_p, hair_p))
            if named_forehead and "lit forehead" in head_rule[1] and len(face_p) and len(hair_p):
                # a LIT forehead the owner named (VF1 woman 10): it lay untoned where the other heads have hair, so
                # its bright yellow skin is in this head's hair palette, and every hair test took it back out.  Her
                # hair palette leaves out light colours on her face's hue and at least as vivid as her face
                fh = np.degrees(np.arctan2(face_p[:, 2], face_p[:, 1]))
                fc = np.hypot(face_p[:, 1], face_p[:, 2])
                hh = np.degrees(np.arctan2(hair_p[:, 2], hair_p[:, 1]))
                hc = np.hypot(hair_p[:, 1], hair_p[:, 2])
                lit = ((hair_p[:, 0] >= FACE_LIGHT) & (hc >= LIT_FOREHEAD_C * float(np.median(fc)))
                       & (np.abs((hh - float(np.median(fh)) + 180) % 360 - 180) <= LIT_FOREHEAD_HUE))
                hair_p = hair_p[~lit]
            head_ref[(sheet, sex, r, "pal")] = (face_p, hair_p)
        if (sheet, sex, r, "pal") in head_ref:
            face_p, hair_p = head_ref[(sheet, sex, r, "pal")]
            shr = (s_.sum(0) - s_[r]) / np.maximum(o_.sum(0) - o_[r], 1)
            cand = new_skin[sheet][sl] & (a[..., 3] >= 128) & (shr < RARE_SHARE)
            if cand.any() and len(face_p) and len(hair_p):
                lab_h = oklab(a[..., :3])
                ys, xs = np.nonzero(cand)
                p = lab_h[ys, xs]
                df = np.min(np.linalg.norm(p[:, None, :] - face_p[None, :, :], axis=2), axis=1)
                dh_ = np.min(np.linalg.norm(p[:, None, :] - hair_p[None, :, :], axis=2), axis=1)
                hairy = dh_ + HAIR_MARGIN < df
                if hairy.any():
                    gone = np.zeros(cand.shape, bool)
                    gone[ys[hairy], xs[hairy]] = True
                    new_skin[sheet][sl] &= ~gone
                    soft_on[sheet][sl] &= ~gone
                    feats.setdefault("hair no longer toned", 0)
                    feats["hair no longer toned"] += int(gone.sum())
        dark, lips, iris = head_features(a, new_skin[sheet][sl] | soft_on[sheet][sl], sheets[sheet][2][sl])
        off = dark | lips | iris
        ring = eye_ring(a, new_skin[sheet][sl] & ~off, off)
        # every skin pixel of a face, highlights and shadows: GROW_FACE on every head, inside the face envelope
        bridge = None
        if named_forehead:
            # the growth crosses the brows and eyes (never taking them) to reach the forehead above them
            lab_a = oklab(a[..., :3])
            bridge = dilate(off | ((lab_a[..., 0] > EYE_WHITE_L) & (np.hypot(lab_a[..., 1], lab_a[..., 2]) < RING_C)), 2)
        # THE OWNER (2026-12-04): "Theres heads where the skin isnt totaly colored in esp close to the hairline"; faces
        # are filled up to the hairline.  On every head the growth reaches FACE_REACH pixels past the envelope (a
        # hairline sits a little higher or lower on each head), crosses the brows and eyes without taking them, and on
        # a young head takes the near-white shine of a forehead above the brows (never on an old head: grey and white
        # hair).  Hair stays out by its colour: dark, richer than the skin, or grey off the forehead.
        lab_a = oklab(a[..., :3])
        if bridge is None:
            bridge = dilate(off | ((lab_a[..., 0] > EYE_WHITE_L) & (np.hypot(lab_a[..., 1], lab_a[..., 2]) < RING_C)), 2)
        reach = dilate(envelope, FACE_REACH) & ~off
        shine = np.zeros(off.shape, bool)
        if not sheet.endswith("10") and off.any():
            top = int(np.nonzero(off.any(1))[0].min())
            shine[:top] = True
            shine &= (lab_a[..., 0] >= SHINE_L) & ~dilate(off, 1)
        ring |= grow_face(a, (new_skin[sheet][sl] & ~off) | ring, reach,
                          head_ref[(sheet, sex, r)], bridge, shine) & ~new_skin[sheet][sl]
        ring |= face_holes(a, (new_skin[sheet][sl] & ~off) | ring, off)
        ring |= face_edges(a, (new_skin[sheet][sl] & ~off) | ring, off)
        ring &= ~np.logical_or.reduce(head_features(a, ring, sheets[sheet][2][sl]))   # never a feature
        if ring.any() and (sheet, sex, r, "pal") in head_ref:
            # the owner: an edge pixel between skin and hair is toned only if it looks more like skin than hair; the
            # growth never takes a pixel nearer this head's own hair than its face (VF1 man 24's tan fringe)
            face_p, hair_p = head_ref[(sheet, sex, r, "pal")]
            if len(face_p) and len(hair_p):
                lab_r = oklab(a[..., :3])
                ys, xs = np.nonzero(ring)
                p = lab_r[ys, xs]
                df = np.min(np.linalg.norm(p[:, None, :] - face_p[None, :, :], axis=2), axis=1)
                dh_ = np.min(np.linalg.norm(p[:, None, :] - hair_p[None, :, :], axis=2), axis=1)
                hairy = dh_ + HAIR_MARGIN < df
                ring[ys[hairy], xs[hairy]] = False
                feats.setdefault("hair the face growth left out", 0)
                feats["hair the face growth left out"] += int(hairy.sum())
        new_skin[sheet][sl] = (new_skin[sheet][sl] & ~off) | ring
        soft_on[sheet][sl] &= ~(off | ring)
        for k, m in zip(feats, (dark, lips, iris, ring)):
            feats[k] += int(m.sum())
    if game in OLD_FROM_YOUNG:
        # THE OWNER: hair is never skin, grey and pale blond included.  An old woman's head is her young head's drawing
        # (same row and turn) with greyer hair, so her face is the young face: what the old head tones outside the
        # young face (filled, and one pixel wider) is its pale hair, which the face growth above cannot tell from
        # skin.  Old men are not bound: their scalps recede (old man 46), so their skin reaches past the young hairline.
        n_old = 0
        for sex_o, sheet, r, c, _others, sl in each_cell("head"):
            young = sheet[:-2] + "00"
            if sex_o != "f" or not sheet.endswith("10") or young not in sheets:
                continue
            face = dilate(R.fill_holes(new_skin[young][sl] | soft_on[young][sl]), 1)
            if not face.any():
                continue
            gone = (new_skin[sheet][sl] | soft_on[sheet][sl]) & ~face
            new_skin[sheet][sl] &= ~gone
            soft_on[sheet][sl] &= ~gone
            n_old += int(gone.sum())
        feats["old hair outside the young face"] = n_old
    # every skin pixel of a head is whole skin (the Virtual Villagers patcher's full_marks, 2026-12-04): a part share
    # (a soft workbench edge, as low as 16 of 255) lets the game's own light colour through in VF2, and VF1's 1-bit
    # build drops it, so either way it shows as a bright speck on the face.  The face rules above have already taken
    # the features and the hair out of the soft pixels.
    whole = 0
    for s in sheets:
        if LAYOUT[s][2] != "head":
            continue
        promote = soft_on[s] & ~new_skin[s] & (sheets[s][0][..., 3] > 0)
        new_skin[s] |= promote
        soft_on[s][:] = False
        whole += int(promote.sum())
    feats["soft face pixels made whole"] = whole
    # FACE EDGES once more on the finished heads: a lit forehead patch under the hair (VF1 woman 10's big head) is
    # reached only once the face around it is whole.  The hair filter and, for VF1's old women, the young face hold.
    n_late = 0
    for sex_o, sheet, r, c, _others, sl in each_cell("head"):
        a = sheets[sheet][0][sl]
        off = np.logical_or.reduce(head_features(a, new_skin[sheet][sl], sheets[sheet][2][sl]))
        late = face_edges(a, new_skin[sheet][sl] & ~off, off) & ~new_skin[sheet][sl]
        late &= ~np.logical_or.reduce(head_features(a, late, sheets[sheet][2][sl]))
        pal = head_ref.get((sheet, sex_o, r, "pal"))
        # a head whose forehead the owner named: its lit forehead lay untoned where other heads have hair, so its
        # colours are in this head's hair palette; here the hair palette leaves out the colours within GROW_DE of the
        # head's own face colours (a light-brown fringe is not that near and is still held back)
        late_rule = rules["heads"].get((sex_o, r), ("", ""))
        named = late_rule[0] == "GROW_FACE" and "forehead" in late_rule[1]
        if late.any() and pal is not None and len(pal[0]) and len(pal[1]):
            hair_p = pal[1]
            if named:
                d_fh = np.min(np.linalg.norm(hair_p[:, None, :] - pal[0][None, :, :], axis=2), axis=1)
                hair_p = hair_p[d_fh >= GROW_DE]
            ys, xs = np.nonzero(late)
            p = oklab(a[..., :3])[ys, xs]
            df = np.min(np.linalg.norm(p[:, None, :] - pal[0][None, :, :], axis=2), axis=1)
            dh_ = (np.min(np.linalg.norm(p[:, None, :] - hair_p[None, :, :], axis=2), axis=1) if len(hair_p)
                   else np.full(len(p), np.inf))
            late[ys[dh_ + HAIR_MARGIN < df], xs[dh_ + HAIR_MARGIN < df]] = False
        if game in OLD_FROM_YOUNG and sex_o == "f" and sheet.endswith("10"):
            late &= dilate(R.fill_holes(new_skin[sheet[:-2] + "00"][sl]), 1)
        new_skin[sheet][sl] |= late
        n_late += int(late.sum())
    feats["face edges reached last"] = n_late
    # STRICT HAIR (RULES "strict_hair"; the release check, 2026-12-05): hair toned beside the face, where the other
    # heads' cheeks and ears are skin, so the hair tests above (only where under RARE_SHARE of the others are skin)
    # never looked there.  On a named head a toned pixel where under STRICT_HAIR_SHARE of the other heads (same turn)
    # are skin is hair: SHARE heads (VF2's tan, golden and blond hair, whose colours are their face highlights', so
    # colour cannot part them; their faces are drawn to the same outline as every other head) take every such pixel,
    # COLOR heads (VF1 man 24, whose big heads are drawn to their own outlines) only those nearer the head's own hair
    # than its face.  Big heads are drawn to their own outlines in both games, so on them a SHARE head is a COLOR head.
    n_strict = 0
    for sex_o, sheet, r, c, others, sl in each_cell("head"):
        mode = rules.get("strict_hair", {}).get((sex_o, r), ("", ""))[0]
        if not mode:
            continue
        hairy = new_skin[sheet][sl] & (sheets[sheet][0][sl][..., 3] >= 128) & (others < STRICT_HAIR_SHARE)
        pal = head_ref.get((sheet, sex_o, r, "pal"))
        if (mode == "COLOR" or sheet.startswith("bigheads")) and hairy.any():
            if pal is None or not len(pal[0]) or not len(pal[1]):
                continue
            ys, xs = np.nonzero(hairy)
            p = oklab(sheets[sheet][0][sl][..., :3])[ys, xs]
            df = np.min(np.linalg.norm(p[:, None, :] - pal[0][None, :, :], axis=2), axis=1)
            dh_ = np.min(np.linalg.norm(p[:, None, :] - pal[1][None, :, :], axis=2), axis=1)
            far = ~(dh_ + HAIR_MARGIN < df)
            hairy[ys[far], xs[far]] = False
        new_skin[sheet][sl] &= ~hairy
        n_strict += int(hairy.sum())
    feats["hair taken out on STRICT HAIR heads"] = n_strict
    # HAIRLINE, last of all on the heads.  THE OWNER (2026-12-06, every head mask in VF1 and VF2): "its better to go
    # up to the hairline and paint instead of trying to avoid it."  The face reaches the hairline: a pixel or two of
    # the hair's edge toned is better than an untoned pale band at the forehead, temples, sideburns, ears, nape or a
    # scalp under thin hair.  FACE_EDGES without the hair comparison, HAIRLINE_STEPS rounds from the finished skin;
    # the eyes (whites too), brows and lips stay out (features of the skin and of the pixels it could reach), and so
    # does dark hair (darker than FEATURE_DARK under the skin) and anything further than EDGE_DE from the skin.
    n_line = 0
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        a = sheets[sheet][0][sl]
        skin = new_skin[sheet][sl]
        reach = skin | (dilate(skin, HAIRLINE_STEPS) & (a[..., 3] >= 128))
        off = np.logical_or.reduce(head_features(a, reach, sheets[sheet][2][sl])) | eye_whites(a, skin)
        # from the face, never from a stray toned speck in the hair (a hair highlight beside it is hair)
        seed = skin & ~off
        lbl, n = components(seed)
        if n:
            sizes = np.bincount(lbl.ravel(), minlength=n + 1)
            sizes[0] = 0
            seed = sizes[lbl] >= FACE_HOLE_MAX
        line = face_edges(a, seed, off, HAIRLINE_STEPS, hairline=True) & ~skin & ~off
        new_skin[sheet][sl] |= line
        n_line += int(line.sum())
    feats["hairline pixels toned"] = n_line
    # FACE FILL on the big heads (face_fill; the owner 2026-12-06): the forehead and eyelids under dark bangs and in
    # shadow, and the blended ring at the brows, lashes, dark hair and the soft outline.  VF1's old women keep to the
    # young face.
    n_fill = 0
    filled = {s: np.zeros(new_skin[s].shape, bool) for s in new_skin}
    for sex_o, sheet, r, c, _others, sl in each_cell("head"):
        if not sheet.startswith("bigheads"):
            continue
        add = face_fill(sheets[sheet][0][sl], new_skin[sheet][sl], sheets[sheet][2][sl])
        if game in OLD_FROM_YOUNG and sex_o == "f" and sheet.endswith("10"):
            add &= dilate(R.fill_holes(new_skin[sheet[:-2] + "00"][sl]), 1)
        new_skin[sheet][sl] |= add
        filled[sheet][sl] |= add
        n_fill += int(add.sum())
    feats["big-head forehead, shade and blend pixels toned"] = n_fill
    # HAIR PAIR (hair_pair; the full audit 2026-12-06): hair is found from the head's own young and old drawings and
    # taken out of both, on every head sheet pair
    n_pair = n_left = 0
    pair_hair: dict = {}
    for base in ("male_heads", "female_heads", "bigheads"):
        young, old = base + "00", base + "10"
        if young not in sheets or old not in sheets:
            continue
        cols, rows = LAYOUT[young][:2]
        for r in range(rows):
            for c in range(cols):
                sl = cell(sheets[young][0], young, r, c)
                man = base == "male_heads" or (base == "bigheads" and c < cols // 2)
                h = hair_pair(sheets[young][0][sl], sheets[old][0][sl], man)
                if not h.any():
                    continue
                for s in (young, old):
                    n_pair += int((new_skin[s][sl] & h).sum())
                    new_skin[s][sl] &= ~h
                    left = hair_leftovers(new_skin[s][sl], h)
                    n_left += int(left.sum())
                    new_skin[s][sl] &= ~left
                    h = h | left
                pair_hair[(base, r, c)] = h
    feats["hair of the young and old drawings taken out"] = n_pair
    feats["toned lines and specks left inside the hair taken out"] = n_left
    # EARS on the big heads (ears; the full audit 2026-12-06)
    n_ear = 0
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        if not sheet.startswith("bigheads"):
            continue
        h = pair_hair.get(("bigheads", r, c), np.zeros(new_skin[sheet][sl].shape, bool))
        add = ears(sheets[sheet][0][sl], new_skin[sheet][sl], sheets[sheet][2][sl], h)
        new_skin[sheet][sl] |= add
        n_ear += int(add.sum())
    feats["ear pixels toned"] = n_ear
    # eye whites are never toned, last of all (eye_whites), on every cell as the shipped masks have it.  The pale-cheek
    # test measures the skin's path on the cell's skin, and the patcher's own rules (R.apply_rules, run when the masks
    # are built) still take an old head's hair out, which moves that path a little; so each round looks at the skin
    # both as it is here and as the patcher will leave it, and the pass repeats until it takes nothing more.
    heads = [s for s in sheets if LAYOUT[s][2] == "head"]

    def strip_whites() -> int:
        n_white = 0
        for _round in range(8):
            n_round = 0
            built = R.apply_rules({s: sheets[s][0] for s in heads},
                                  {s: np.where(new_skin[s], 255, 0).astype(np.uint8) for s in heads})
            for sheet in heads:
                art_s = sheets[sheet][0]
                cols, rows = LAYOUT[sheet][:2]
                for r in range(rows):
                    for c in range(cols):
                        sl = cell(art_s, sheet, r, c)
                        a, skin = art_s[sl], new_skin[sheet][sl]
                        w = (eye_whites(a, skin) | eye_whites(a, built[sheet][sl] >= 128)) & skin
                        new_skin[sheet][sl] &= ~w
                        n_round += int(w.sum())
            n_white += n_round
            if not n_round:
                break
        return n_white

    feats["eye-white pixels no longer toned"] = strip_whites()
    # FACE FINISH (face_finish; the owner 2026-12-07): brown pupils' whites, the band under the hair, the face's gaps,
    # the blended hair edge and the ears beside the face, last of all on the heads.  VF1's old women keep to the
    # young face.
    n_fin_add = n_fin_rem = n_under = 0
    under_hair = {s: np.zeros(new_skin[s].shape, bool) for s in new_skin}
    for sex_o, sheet, r, c, _others, sl in each_cell("head"):
        h = pair_hair.get((sheet[:-2], r, c), np.zeros(new_skin[sheet][sl].shape, bool))
        add, rem, under = face_finish(sheets[sheet][0][sl], new_skin[sheet][sl], sheets[sheet][2][sl], h)
        if game in OLD_FROM_YOUNG and sex_o == "f" and sheet.endswith("10"):
            add &= dilate(R.fill_holes(new_skin[sheet[:-2] + "00"][sl]), 1)
            under &= add
        new_skin[sheet][sl] = (new_skin[sheet][sl] | add) & ~rem
        under_hair[sheet][sl] |= under
        n_fin_add += int(add.sum())
        n_fin_rem += int(rem.sum())
        n_under += int(under.sum())
    feats["face finish pixels toned"] = n_fin_add
    feats["face finish eye-white pixels no longer toned"] = n_fin_rem
    feats["of them, the band under the hair toned on purpose"] = n_under
    # the skin face finish adds beside an eye can make more of it an eye white: those are never toned either
    feats["eye-white pixels no longer toned after the face finish"] = strip_whites()
    record["features"] = feats
    # the owner's rule for arms and legs: hands join the arms, feet the legs, unless bracelets or anklets were named
    limb_counts = {"limb pixels added": 0, "hole pixels added": 0}
    olabs: dict = {}
    for sex, sheet, r, c, others, sl in each_cell("body"):
        a = sheets[sheet][0][sl]
        bands = any(w in rules["bodies"].get((sex, r), ((), ""))[1] for w in ("bracelet", "anklet"))
        if (sheet, c) not in olabs:
            # every outfit's skin in this pose (a candidate pixel is never this outfit's own skin, so its own row
            # adds nothing there)
            olabs[(sheet, c)] = other_skin_colour(sheets[sheet][0], new_skin[sheet], sheet, c, None)
        op = a[..., 3] >= 128
        ends = dilate((others >= CORE_SHARE) & op, 3)
        ys = np.nonzero(op.any(1))[0]
        if len(ys):
            ends[ys[-1] - int(FEET_SHARE * (ys[-1] - ys[0])):] = True
        limbs, holes = limbs_and_holes(a, new_skin[sheet][sl], torso_zone(a, others, sex, r), bands, olabs[(sheet, c)],
                                       ends, others)
        new_skin[sheet][sl] |= limbs | holes
        soft_on[sheet][sl] &= ~(limbs | holes)
        limb_counts["limb pixels added"] += int(limbs.sum())
        limb_counts["hole pixels added"] += int(holes.sum())
    record["limbs"] = limb_counts

    # the owner's rule: clothes are never toned, no torso is ever skin (every outfit, every frame)
    long_rows = {k for k, (ops, _t) in rules["bodies"].items() if "LONG_SKIRT" in ops}
    belly = midriff(sheets, new_skin, soft_on,
                    {k for k, (ops, _t) in rules["bodies"].items() if "MIDRIFF" in ops})
    record["midriff pixels added"] = int(sum(v.sum() for v in belly.values()))
    fixed_up = consistency(sheets, new_skin, soft_on, long_rows=long_rows, exempt=belly)
    # stray pixels on the clothes are swept, as in VV
    swept = {"specks removed": 0, "specks added": 0}
    for _sex, sheet, r, c, others, sl in each_cell("body"):
        a = sheets[sheet][0][sl]
        ns, gone, come = sweep(a, new_skin[sheet][sl], torso_zone(a, others, _sex, r), others >= CORE_SHARE)
        new_skin[sheet][sl] = ns
        soft_on[sheet][sl] &= ~come
        swept["specks removed"] += int(gone.sum())
        swept["specks added"] += int(come.sum())
    record["sweep"] = swept
    # garment patches inside the clothes (before the last clothes, hands and feet round, which has the final word)
    islands, island_cells = 0, []
    for _sex, sheet, r, c, others, sl in each_cell("body"):
        gone = cloth_islands(sheets[sheet][0][sl], new_skin[sheet][sl], others)
        if gone.any():
            new_skin[sheet][sl] &= ~gone
            soft_on[sheet][sl] &= ~gone
            islands += int(gone.sum())
            island_cells.append([sheet, r, c, int(gone.sum())])
    record["cloth islands removed"] = islands
    record["cloth islands"] = island_cells
    for s in sheets:
        # the bare midriffs RULES names (MIDRIFF) are skin: the sweep and the cloth islands,
        # which judge by the other outfits (cloth there), never take them out
        new_skin[s] |= belly[s]
        soft_on[s] &= ~belly[s]
    pants_rows = {k for k, (ops, _t) in rules["bodies"].items() if "PANTS_CLOTH" in ops}
    upper_rows = {k for k, (ops, _t) in rules["bodies"].items() if "UPPER_CLOTH" in ops}
    shoes_rows = {k for k, (ops, _t) in rules["bodies"].items() if "SHOES_CLOTH" in ops}
    pants_rows |= shoes_rows
    pants: dict = {}
    never_add = {s: np.zeros(v[2].shape, bool) for s, v in sheets.items()}

    def cloth_passes():
        n = 0
        for rows_, mode in ((pants_rows, False), (upper_rows, True)):
            before = {s: new_skin[s].copy() for s in sheets}
            for k, v in pants_cloth(sheets, new_skin, soft_on, rows_, mode, shoes_rows).items():
                pants[k] = pants.get(k, 0) + v
                n += v
            for s in sheets:
                never_add[s] |= before[s] & ~new_skin[s]
        return n

    cloth_passes()
    fixed_after = consistency(sheets, new_skin, soft_on, long_rows=long_rows, never_add=never_add, exempt=belly)
    for _ in range(GARMENT_ROUNDS):
        if not cloth_passes():
            break
        for k, v in consistency(sheets, new_skin, soft_on, long_rows=long_rows, never_add=never_add, exempt=belly).items():
            t = fixed_after.setdefault(k, [0, 0, 0, 0])
            for i in range(4):
                t[i] += v[i]
    record["pants cloth removed"] = sum(pants.values())
    record["raised feet joined"] = raised_feet(sheets, new_skin, soft_on, pants_rows - shoes_rows)
    record["bare legs joined"] = bare_legs(sheets, new_skin, soft_on,
                                           {k for k, (ops, _t) in rules["bodies"].items() if "BARE_LEGS" in ops})
    record["inner print pixels removed"] = inner_prints(
        sheets, new_skin, soft_on, {k for k, (ops, _t) in rules["bodies"].items() if "INNER_PRINTS" in ops})
    record["lone cloth specks removed"] = lone_specks(sheets, new_skin, soft_on)
    # the long socks (LONG_SOCKS) are cloth and the strip above them is skin; the socks never come back as feet
    s_add, s_rem, socks_px, strips = long_socks(sheets, new_skin, soft_on,
                                        {k for k, (ops, _t) in rules["bodies"].items() if "LONG_SOCKS" in ops})
    record["long socks"] = {"strip pixels toned": s_add, "sock pixels no longer toned": s_rem}
    for s in sheets:
        never_add[s] |= socks_px[s]
    # the knee shorts' socks (SHORT_SOCKS) are cloth from the shorts to the shoes, with no strip
    s_rem, socks_px = short_socks(sheets, new_skin, soft_on,
                                  {k for k, (ops, _t) in rules["bodies"].items() if "SHORT_SOCKS" in ops})
    record["short socks"] = {"sock pixels no longer toned": s_rem}
    for s in sheets:
        never_add[s] |= socks_px[s]
    # the joined feet change the other outfits' share at those spots: one more round of the tests settles them
    for k, v in consistency(sheets, new_skin, soft_on, long_rows=long_rows, never_add=never_add, exempt=belly,
                            keep=strips).items():
        t = fixed_after.setdefault(k, [0, 0, 0, 0])
        for i in range(4):
            t[i] += v[i]
    for k, v in fixed_after.items():
        t = fixed_up.setdefault(k, [0, 0, 0, 0])
        for i in range(4):
            t[i] += v[i]
    left = consistency_check(sheets, new_skin, soft_on, long_rows, never_add, belly, strips)
    names = ("torso", "garment", "hands", "feet")
    record["consistency"] = {
        **{f"{n} pixels {'removed' if i < 2 else 'added'}": sum(v[i] for v in fixed_up.values())
           for i, n in enumerate(names)},
        "soft edge pixels removed": int(sum((soft_before[s] & ~soft_on[s] & ~new_skin[s]).sum() for s in sheets)),
        "cells": [(s, r, c, *v) for (s, r, c), v in sorted(fixed_up.items())],
        "left after (all must be 0)": dict(zip(names, left))}
    # BROWS (the Virtual Villagers patcher's brows pass, 2026-12-08): a brow is never skin; the lash line touching an
    # eye white stays, and so does what the forehead rule took
    n_brows = 0
    pre_brows = {s: new_skin[s] | soft_on[s] for s in new_skin if LAYOUT[s][2] == "head"}   # for NO LIGHT SPECKS
    brow_taken = {s: np.zeros_like(new_skin[s]) for s in pre_brows}     # a brow stays out, whatever comes after
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        take = brows(sheets[sheet][0][sl], new_skin[sheet][sl] | soft_on[sheet][sl]) & ~under_hair[sheet][sl]
        if take.any():
            new_skin[sheet][sl] &= ~take
            soft_on[sheet][sl] &= ~take
            n_brows += int(take.sum())
            brow_taken[sheet][sl] |= take
    record["features"]["brow pixels no longer toned"] = n_brows
    # HAIR SHADOW (out, on the listed heads) and FACE LINES (in, every head): the Virtual Villagers patcher's Ebony
    # passes, 2026-12-08
    n_shadow = n_lines = 0
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        art_c = sheets[sheet][0][sl]
        frames = HAIR_SHADOW_HEADS.get(sheet, {})
        if r in frames and (frames[r] is None or c in frames[r]):
            take = hair_shadow(art_c, new_skin[sheet][sl] | soft_on[sheet][sl])
            new_skin[sheet][sl] &= ~take
            soft_on[sheet][sl] &= ~take
            n_shadow += int(take.sum())
        toned = new_skin[sheet][sl] | soft_on[sheet][sl]
        put = face_lines(art_c, toned)
        if put.any():
            # a face line is never a feature (a dark lash or iris pixel stays untoned)
            ring = filled[sheet][sl] | under_hair[sheet][sl]
            put &= ~np.logical_or.reduce(head_features(art_c, (toned | put) & ~ring, sheets[sheet][2][sl]))
        new_skin[sheet][sl] |= put
        n_lines += int(put.sum())
    record["features"]["hair-shadow pixels no longer toned"] = n_shadow
    record["features"]["face-line pixels toned"] = n_lines
    # what the brows, hair-shadow and face-line passes changed can make more of an eye an eye white: never toned
    record["features"]["eye-white pixels no longer toned after the brows"] = strip_whites()
    # HAIRLINE EDGE and NO LIGHT SPECKS (the owner's rule: foreheads toned right up to the hair, no light patches; the
    # VF chat, 2026-12-08), last of the head passes: toned on purpose, so counted with FACE FILL's ring (`filled`)
    n_edge = n_specks = n_rich = 0
    edge_added = {s: np.zeros_like(new_skin[s]) for s in pre_brows}
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        # RICH HAIR first: blond and golden hair toned as skin comes out (never the band under the hair, toned on
        # purpose)
        take = rich_hair(sheets[sheet][0][sl], new_skin[sheet][sl] | soft_on[sheet][sl]) & ~under_hair[sheet][sl]
        new_skin[sheet][sl] &= ~take
        soft_on[sheet][sl] &= ~take
        n_rich += int(take.sum())
    record["features"]["rich hair pixels no longer toned"] = n_rich
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        pair = sheet[:-2] + ("10" if sheet.endswith("00") else "00")
        if pair not in sheets:
            continue
        a, p, ref = sheets[sheet][0][sl], sheets[pair][0][sl], sheets[sheet][2][sl]
        now = new_skin[sheet][sl] | soft_on[sheet][sl]
        solid = now & (a[..., 3] >= 128)
        if solid.sum() < 20:
            continue
        hair = pair_hair.get((sheet[:-2], r, c), np.zeros(now.shape, bool))
        hair = hair | brow_taken[sheet][sl]
        e = hairline_edge(a, p, now, ref, hair)
        now = now | e
        lab = oklab(a[..., :3])
        l0 = skin_stats(lab, solid)[3]
        gone = (pre_brows[sheet][sl] & ~now) | ((lab[..., 0] >= l0 - FEATURE_DARK) & _dilate8(_changes(a, p)))
        gone &= ~hair       # never the hair, nor what the brows pass took
        k = light_specks(a, p, now, gone, ref)
        e |= eye_rims(a, now | k, ref) & ~hair
        add = e | k
        # the brows pass once more: a brow is never skin, and what was added must not make one (brows())
        for _ in range(10):
            b = brows(a, new_skin[sheet][sl] | soft_on[sheet][sl] | add) & ~under_hair[sheet][sl]
            if not b.any():
                break
            add &= ~b
            new_skin[sheet][sl] &= ~b
            soft_on[sheet][sl] &= ~b
        e &= add
        k &= add
        new_skin[sheet][sl] |= add
        filled[sheet][sl] |= add
        edge_added[sheet][sl] |= add
        n_edge += int(e.sum())
        n_specks += int(k.sum())
    record["features"]["hairline edge pixels toned"] = n_edge
    record["features"]["light specks at the hairline and brows toned"] = n_specks
    record["features"]["eye-white pixels no longer toned after the hairline edge"] = strip_whites()
    # the whites taken out move the brows' band (brows() is measured over them): a brow the added pixels make there
    # comes out too, as many times as it takes
    n_late = 0
    for _round in range(4):
        n_round = 0
        for _sex, sheet, r, c, _others, sl in each_cell("head"):
            b = brows(sheets[sheet][0][sl], new_skin[sheet][sl] | soft_on[sheet][sl]) & edge_added[sheet][sl]
            new_skin[sheet][sl] &= ~b
            soft_on[sheet][sl] &= ~b
            n_round += int(b.sum())
        n_late += n_round
        if not n_round:
            break
        strip_whites()
    record["features"]["brow pixels the hairline edge made, no longer toned"] = n_late
    # NO DARK SPECKS (out) and HAIR BLEND (in): the VF chat, 2026-12-09, Vesta's bangs and Pam's hairline on Ebony;
    # last, so no later pass undoes them; the blend is toned on purpose (`filled`)
    n_dark = n_blend = n_big = 0
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        a, ref = sheets[sheet][0][sl], sheets[sheet][2][sl]
        out_ = dark_specks(a, new_skin[sheet][sl] | soft_on[sheet][sl])
        new_skin[sheet][sl] &= ~out_
        soft_on[sheet][sl] &= ~out_
        put = hair_blend(a, new_skin[sheet][sl] | soft_on[sheet][sl], ref, brow_taken[sheet][sl])
        new_skin[sheet][sl] |= put
        filled[sheet][sl] |= put
        n_dark += int(out_.sum())
        n_blend += int(put.sum())
        if sheet.startswith("bigheads"):
            put = big_specks(a, new_skin[sheet][sl] | soft_on[sheet][sl], ref)
            # a brow is never skin: what the specks would make one stays out
            put &= ~brows(a, new_skin[sheet][sl] | soft_on[sheet][sl] | put)
            new_skin[sheet][sl] |= put
            filled[sheet][sl] |= put
            n_big += int(put.sum())
    record["features"]["dark specks in the hair no longer toned"] = n_dark
    record["features"]["hair-blend pixels at the hairline toned"] = n_blend
    record["features"]["light specks on the big heads toned"] = n_big
    record["features"]["eye-white pixels no longer toned after the hair blend"] = strip_whites()
    # FOREHEAD LIGHT (the owner, 2026-12-10): the reviewed light pixels on the foreheads, hairlines, between the brows
    # and on the bridge of the nose are skin; last of the head passes, toned on purpose (`filled`)
    n_light = n_unfound = 0
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        listed = forehead_listed(game, sheet, r, c, new_skin[sheet][sl].shape)
        if not listed.any():
            continue
        pair = sheet[:-2] + ("10" if sheet.endswith("00") else "00")
        toned = new_skin[sheet][sl]           # whole skin only: a soft edge share is no skin in the shipped mask
        found = forehead_light(sheets[sheet][0][sl], sheets[pair][0][sl], toned, sheets[sheet][2][sl],
                               old=sheet.endswith("10"))
        put = listed & found
        n_unfound += int((listed & ~found & ~toned).sum())
        new_skin[sheet][sl] |= put
        soft_on[sheet][sl] &= ~put
        filled[sheet][sl] |= put
        n_light += int(put.sum())
    record["features"]["forehead light pixels toned (reviewed)"] = n_light
    record["features"]["forehead light pixels listed but not found"] = n_unfound
    record["features"]["eye-white pixels no longer toned after the forehead light"] = strip_whites()
    # FACE SPOTS (the owner, 2026-12-11: "Make sure all light spots are covered on the face!!!"): every other light
    # spot of a face, reviewed by eye on Ebony (tools/skin_face_spots.py), is skin; after the last eye-white strip, so
    # nothing undoes it, and toned on purpose (`filled`)
    import skin_face_spots as FS
    n_spots = n_spots_off = 0
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        listed = FS.listed(game, sheet, r, c, new_skin[sheet][sl].shape)
        if not listed.any():
            continue
        # a soft pixel of the art (its edge, alpha under 128) is listed too: the outline dots sit on the sprite's edge
        put = listed & (sheets[sheet][0][sl][..., 3] > 0) & ~new_skin[sheet][sl]
        n_spots_off += int((listed & (sheets[sheet][0][sl][..., 3] == 0)).sum())
        new_skin[sheet][sl] |= put
        soft_on[sheet][sl] &= ~put
        filled[sheet][sl] |= put
        n_spots += int(put.sum())
    record["features"]["face light spots toned (reviewed)"] = n_spots
    record["features"]["face light spots listed off the sprite"] = n_spots_off
    # the big heads' blended ring (FACE FILL) is toned on purpose (the owner 2026-12-06: no light outline at the brows
    # and lashes): it is counted on its own, and every other feature pixel must be untoned; so is the band under the
    # hair (FACE FINISH, the owner 2026-12-07), which the brown-iris and pink-brow tests see beside the eyes
    feats_left = feats_blend = 0
    for _sex, sheet, r, c, _others, sl in each_cell("head"):
        toned = new_skin[sheet][sl] | soft_on[sheet][sl]
        art, ref = sheets[sheet][0][sl], sheets[sheet][2][sl]
        ring = filled[sheet][sl] | under_hair[sheet][sl]
        feats_blend += int((np.logical_or.reduce(head_features(art, toned, ref)) & filled[sheet][sl]).sum())
        # without the ring, so a brown iris's search does not walk through it into the eyelid
        feats_left += int(np.logical_or.reduce(head_features(art, toned & ~ring, ref)).sum())
    record["features"]["big-head blend pixels toned on purpose"] = feats_blend
    record["features"]["left after (must be 0)"] = feats_left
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

    # the owner's check of every sheet and frame: what is left for the owner to see (listed, not changed)
    aud = {"untoned skin-coloured pixels touching skin (bodies)": 0, "untoned skin-coloured pixels touching skin "
           "(faces)": 0, "toned head pixels where other heads are hair or background": 0}
    olabs = {}
    for sex, sheet, r, c, others, sl in list(each_cell("head")) + list(each_cell("body")):
        kind = LAYOUT[sheet][2]
        olab = None
        if kind == "body":
            if (sheet, c) not in olabs:
                olabs[(sheet, c)] = other_skin_colour(sheets[sheet][0], new_skin[sheet], sheet, c, None)
            olab = olabs[(sheet, c)]
        missed, hair = audit_cell(sheets[sheet][0][sl], new_skin[sheet][sl], sheets[sheet][2][sl], kind, others,
                                  olab, head_ref.get((sheet, sex, r)))
        n, h = int(missed.sum()), int(hair.sum())
        if kind == "body":
            aud["untoned skin-coloured pixels touching skin (bodies)"] += n
        else:
            aud["untoned skin-coloured pixels touching skin (faces)"] += n
        aud["toned head pixels where other heads are hair or background"] += h
        if n >= 10:
            review(sheet, r, c, f"{n} skin pixels: untoned skin-coloured pixels touching the skin (the owner's check; "
                   "not settled by the rules); left as they are")
        if h >= 10:
            review(sheet, r, c, f"{h} skin pixels: toned where other heads are hair or background (the owner's "
                   "check); left as they are")
    record["audit"] = aud

    # VF2's Holiday outfits: the same clothes rules, held by the stock outfits' anatomy in the matching pose
    holiday_written = holiday_outfits(workbench, sheets, new_skin, out, record)
    # every other layer and the workbench's locked game art the patchers' mask tools read: as they are
    for folder in sorted((workbench / "layers").iterdir()):
        if not folder.is_dir():
            continue
        target = out / "layers" / folder.name
        for name in ("Skin mask.png", "Game art (locked).png"):
            if (folder / name).is_file() and (folder.name not in sheets or name != "Skin mask.png") \
                    and not (name == "Skin mask.png" and folder.name in holiday_written):
                target.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(folder / name, target / name)
    # write
    for sheet, (art, mask, skin) in sheets.items():
        target = out / "layers" / sheet
        target.mkdir(parents=True, exist_ok=True)
        ns = new_skin[sheet]
        added, removed = ns & ~skin, skin & ~ns
        soft_off = soft_before[sheet] & ~soft_on[sheet] & ~ns
        # a head's skin is whole skin (above): a solid pixel with a part share is written whole too
        part = ns & (mask[..., 3] < 255) if LAYOUT[sheet][2] == "head" else np.zeros(ns.shape, bool)
        if not added.any() and not removed.any() and not soft_off.any() and not part.any():
            shutil.copyfile(workbench / "layers" / sheet / "Skin mask.png", target / "Skin mask.png")
            continue
        fixed = mask.copy()
        fixed[added | part] = (255, 255, 255, 255)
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


def pants_cloth(sheets, new_skin, soft_on, rows_with, upper_mode=False, shoes=frozenset()) -> dict:
    """THE OWNER (2026-12-04): "Why in the heck are the tan clothes still colored?"  On the outfits RULES names with
    PANTS_CLOTH (tan, khaki, cream or patterned trousers, shorts and skirts the eye sweep found toned beside a hand,
    and shoes), a toned pixel below the hip line is the garment's when its colour is nearer the outfit's lower-body
    cloth than its own arm skin (PANTS_MARGIN).  Both palettes are this outfit's own, over all its frames, held by
    the anatomy: the ARM skin is what it tones above the waist where at least CORE_SHARE of the other outfits are
    skin (arms, hands, neck; a looser share lets a sitting lap's cloth in); the CLOTH is what it leaves untoned below the hip line where under RARE_SHARE of them
    are.  So a bare knee or calf (nearer the arms) stays, and a trouser's shading beside the hand goes.
    UPPER_CLOTH (`upper_mode`: collars, hoods, vests and sleeves toned beside the neck or arm): the same on the upper
    body, where the outfit's skin is only what it tones at the anatomy hands and neck (CORE_SHARE) and its cloth what
    it leaves untoned on the upper body where under RARE_SHARE of the others are skin; never the core itself.  Returns
    {(sheet, r, c): pixels removed}."""
    removed: dict = {}
    for sex, r in sorted(rows_with):
        arm, cloth, cells = [], [], []
        for sheet in body_sheets(sex):
            art = sheets[sheet][0]
            for c in sheet_columns(sheet, sex):
                s_, o_ = share_of_others(new_skin[sheet], art, sheet, c)
                others = (s_.sum(0) - s_[r]) / np.maximum(o_.sum(0) - o_[r], 1)
                sl = cell(art, sheet, r, c)
                a = art[sl]
                op = a[..., 3] >= 128
                if not op.any():
                    continue
                up = upper_body(a, others)
                lab = oklab(a[..., :3])
                toned = new_skin[sheet][sl] & op
                if upper_mode:
                    arm.append(lab[toned & (others >= CORE_SHARE)])
                    cloth.append(lab[op & ~toned & up & (others < RARE_SHARE)])
                    cells.append((sheet, c, sl, ~up | (others >= CORE_SHARE), lab))
                else:
                    # the waist: PANTS_TOP of the way down the figure (a hand hangs below it, over the trousers, so
                    # the hip line of upper_body would let the trousers beside the hand into the arm's palette)
                    ys_ = np.nonzero(op.any(1))[0]
                    top = np.zeros(op.shape, bool)
                    top[: ys_[0] + int(PANTS_TOP * (ys_[-1] - ys_[0]))] = True
                    arm.append(lab[toned & top & (others >= CORE_SHARE)])
                    cloth.append(lab[op & ~toned & ~top & (others < RARE_SHARE)])
                    # the feet (the lowest FEET_SHARE of the figure) are never the trousers': a bare foot stays
                    # skin, unless RULES names the outfit's shoes (SHOES_CLOTH)
                    keep_out = top.copy()
                    if (sex, r) not in shoes:
                        keep_out[ys_[-1] - int(FEET_SHARE * (ys_[-1] - ys_[0])):] = True
                    cells.append((sheet, c, sl, keep_out, lab))
        arm_p = np.unique(np.round(np.concatenate(arm), 3), axis=0) if arm else np.zeros((0, 3))
        cloth_p = np.unique(np.round(np.concatenate(cloth), 3), axis=0) if cloth else np.zeros((0, 3))
        if not len(arm_p) or not len(cloth_p):
            continue
        for sheet, c, sl, up, lab in cells:
            k = (new_skin[sheet][sl] | soft_on[sheet][sl]) & ~up
            if not k.any():
                continue
            ys, xs = np.nonzero(k)
            p = lab[ys, xs]
            da = np.min(np.linalg.norm(p[:, None, :] - arm_p[None, :, :], axis=2), axis=1)
            dc = np.min(np.linalg.norm(p[:, None, :] - cloth_p[None, :, :], axis=2), axis=1)
            off = dc + PANTS_MARGIN < da
            if off.any():
                gone = np.zeros(k.shape, bool)
                gone[ys[off], xs[off]] = True
                # a thin gap inside the arm (a pale arm over cream shorts) is the arm's: a pixel with at least
                # PANTS_GAP of its 8 neighbours still toned comes back, until none does; a blotch beside the hand
                # touches the hand on one side only and stays out
                keep = (new_skin[sheet][sl] | soft_on[sheet][sl]) & ~gone
                while True:
                    p8 = np.pad(keep, 1)
                    nb = sum(p8[1 + dy:p8.shape[0] - 1 + dy, 1 + dx:p8.shape[1] - 1 + dx].astype(np.int8)
                             for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
                    back = gone & (nb >= PANTS_GAP)
                    if not back.any():
                        break
                    gone &= ~back
                    keep |= back
                if not gone.any():
                    continue
                new_skin[sheet][sl] &= ~gone
                soft_on[sheet][sl] &= ~gone
                removed[(sheet, r, c)] = removed.get((sheet, r, c), 0) + int(gone.sum())
    return removed


def raised_feet(sheets, new_skin, soft_on, rows_with) -> int:
    """Feet join legs (the owner's rule), after the tan-clothes passes on the PANTS_CLOTH outfits whose shoes are not
    named: a foot raised in a stride reaches above the feet zone (the lowest FEET_SHARE of the figure), where the
    trousers' passes may have taken its lit top (VF1 man 2's front foot).  From the toned pixels of the feet zone, an
    untoned pixel in the lowest RAISED_FOOT of the figure that touches them and is within GROW_DE of their own colours
    (in this cell) is the foot's, until none is; trousers are far from a bare foot's colour.  Returns pixels added."""
    added = 0
    for sex, r in sorted(rows_with):
        for sheet in body_sheets(sex):
            art = sheets[sheet][0]
            for c in sheet_columns(sheet, sex):
                sl = cell(art, sheet, r, c)
                a = art[sl]
                op = a[..., 3] >= 128
                if not op.any():
                    continue
                ys = np.nonzero(op.any(1))[0]
                fz = np.zeros(op.shape, bool)
                fz[ys[-1] - int(FEET_SHARE * (ys[-1] - ys[0])):] = True
                band = np.zeros(op.shape, bool)
                band[ys[-1] - int(RAISED_FOOT * (ys[-1] - ys[0])):] = True
                grown = new_skin[sheet][sl] & op & fz
                if not grown.any():
                    continue
                lab = oklab(a[..., :3])
                vivid = np.hypot(lab[..., 1], lab[..., 2]) >= FOOT_C
                if not (grown & vivid).any():
                    continue
                pal = np.unique(np.round(lab[grown & vivid], 3), axis=0)
                cand = op & band & vivid & ~new_skin[sheet][sl]
                if not cand.any():
                    continue
                cy, cx = np.nonzero(cand)
                near = np.zeros(op.shape, bool)
                near[cy, cx] = np.min(np.linalg.norm(lab[cy, cx][:, None, :] - pal[None, :, :], axis=2), axis=1) < GROW_DE
                new = np.zeros(op.shape, bool)
                while True:
                    back = near & dilate(grown) & ~grown
                    if not back.any():
                        break
                    grown |= back
                    new |= back
                if new.any():
                    new_skin[sheet][sl] |= new
                    soft_on[sheet][sl] &= ~new
                    added += int(new.sum())
    return added


def long_socks(sheets, new_skin, soft_on, rows_with) -> tuple[int, int, dict, dict]:
    """THE OWNER (2026-12-06, VF1 man 4, the yellow shirt, and man 5, the same shorts): "Yellow-shirt is wearing long
    socks with a thin skin strip between it and the shorts".  The long socks are clothing and are never toned; the
    thin strip of bare skin between the shorts' hem and the sock's top is skin, in every frame and turn.  Found by
    position, not colour (the strip and the cream sock are nearly one colour): each lower leg is the light pixels
    (OKLab L at least SOCK_LEG_L; its shaded edge, SOCK_SHADE, is the sock's too) that a shoe in the figure's lower
    half (a separate darker piece) reaches walking up the leg until SOCK_PAST pixels past the strip.  The strip is
    the leg's pixels next to the body (the largest darker piece: the shorts, shirt and belt), one pixel deep per
    SOCK_STRIP_PER of the figure's height (at least one: one on the small sprites, two on the portrait), and on its
    sock (a light trim up the shorts' side is no strip); the rest of the leg is the sock.  Returns (strip pixels toned, sock pixels no longer toned, the socks per sheet: never toned
    again, the strips (and a hand resting on the knee) per sheet: never taken out again; the sock's cream is cloth almost everywhere, so the GARMENT test would)."""
    added = removed = 0
    socks_out = {s: np.zeros(v[2].shape, bool) for s, v in sheets.items()}
    strips_out = {s: np.zeros(v[2].shape, bool) for s, v in sheets.items()}
    for sex, r in sorted(rows_with):
        for sheet in body_sheets(sex):
            if sheet not in sheets:
                continue
            art = sheets[sheet][0]
            for c in sheet_columns(sheet, sex):
                sl = cell(art, sheet, r, c)
                leg, dist, k = sock_legs(art[sl])
                if not leg.any():
                    continue
                sock = leg & (dist > k)
                # the strip sits on its sock (a light trim up the shorts' side is reached, but is no strip)
                strip = leg & (dist <= k) & dilate(sock, k + 1)
                leg = strip | sock
                # the shaded side of the sock (darker than SOCK_LEG_L) where the mask has it, in the sock's own hue (the
                # edge of a hand resting beside it is skin-hued)
                sockhue = oklab(art[sl][..., :3])[..., 1] <= SOCK_SKIN_A
                sock |= new_skin[sheet][sl] & dilate(sock, SOCK_SHADE) & ~dilate(strip, 1) & ~strip & sockhue
                # a hand resting on the knee is where nearly every other outfit is skin (a leg is not): it stays
                skin = sheets[sheet][2]
                rows = LAYOUT[sheet][1]
                hand = np.zeros(sock.shape, bool)
                if rows > 1:
                    share = sum(skin[cell(art, sheet, r2, c)].astype(float) for r2 in range(rows) if r2 != r) / (rows - 1)
                    sock &= share < SOCK_HAND_SHARE
                    # and the hand stays toned: with the socks untoned, the GARMENT test would read its light
                    # cream-coloured pixels as the sock's cloth
                    hand = new_skin[sheet][sl] & (share >= SOCK_HAND_SHARE) & dilate(leg, 4)
                added += int((strip & ~new_skin[sheet][sl]).sum())
                removed += int((sock & (new_skin[sheet][sl] | soft_on[sheet][sl])).sum())
                new_skin[sheet][sl] = (new_skin[sheet][sl] & ~sock) | strip
                soft_on[sheet][sl] &= ~(strip | (dilate(sock) & ~dilate(strip)))
                socks_out[sheet][sl] |= sock
                strips_out[sheet][sl] |= strip | hand
    return added, removed, socks_out, strips_out


def short_socks(sheets, new_skin, soft_on, rows_with) -> tuple[int, dict]:
    """THE OWNER (2026-12-06, VF2's knee shorts, men 3, 5, 24, 36, 37 and 41, every sheet): "the pale pink-white
    between the shorts and the shoes is SOCKS".  They stay untoned.  A sock is the figure's pale pixels (OKLab L at
    least SOCK_LEG_L, chroma at most SHORT_SOCK_C: the shorts and the skin have colour) below SHORT_SOCK_LOW of its
    height.  The shipped masks already leave them out; this keeps every later step (the halos, the feet, the
    consistency rounds) from toning them.  A bent knee's warm skin between the shorts and the sock is not pale and
    keeps its own mask.  Returns (sock pixels no longer toned, the socks per sheet: never toned again)."""
    removed = 0
    socks_out = {s: np.zeros(v[2].shape, bool) for s, v in sheets.items()}
    for sex, r in sorted(rows_with):
        for sheet in body_sheets(sex):
            if sheet not in sheets:
                continue
            art = sheets[sheet][0]
            for c in sheet_columns(sheet, sex):
                sl = cell(art, sheet, r, c)
                a = art[sl]
                op = a[..., 3] >= 128
                fy = np.nonzero(op.any(1))[0]
                if not len(fy):
                    continue
                lab = oklab(a[..., :3])
                sock = op & (lab[..., 0] >= SOCK_LEG_L) & (np.hypot(lab[..., 1], lab[..., 2]) <= SHORT_SOCK_C)
                sock[:fy[0] + int(SHORT_SOCK_LOW * (fy[-1] - fy[0] + 1))] = False
                removed += int((sock & (new_skin[sheet][sl] | soft_on[sheet][sl])).sum())
                new_skin[sheet][sl] &= ~sock
                soft_on[sheet][sl] &= ~sock
                socks_out[sheet][sl] |= sock
    return removed, socks_out


def sock_legs(a):
    """LONG_SOCKS: (leg, distance from the body inside the leg, strip width) of one body cell."""
    op = a[..., 3] >= 128
    none = np.zeros(op.shape, bool)
    if not op.any():
        return none, np.full(op.shape, 99), 0
    lab = oklab(a[..., :3])
    L = lab[..., 0]
    light = op & (L >= SOCK_LEG_L)
    sockish = lab[..., 1] <= SOCK_SKIN_A
    rest = op & ~light
    lbl, n = components(rest)
    if not n:
        return none, np.full(op.shape, 99), 0
    sizes = np.bincount(lbl.ravel(), minlength=n + 1)
    sizes[0] = 0
    big = int(np.argmax(sizes))
    # the body is the largest darker piece, and any other big piece as light as it (shorts cut in two by a hand)
    body = lbl == big
    for j in range(1, n + 1):
        if j != big and sizes[j] >= SOCK_SHOE_MIN and np.median(L[lbl == j]) > SOCK_SHOE_L:
            body |= lbl == j
    fy = np.nonzero(op.any(1))[0]
    k = max(1, int(round((fy[-1] - fy[0]) / SOCK_STRIP_PER)))
    mid = (fy[0] + fy[-1]) / 2
    top = fy[0] + SOCK_LEG_TOP * (fy[-1] - fy[0])

    def walk(body, shoes):
        leg = none.copy()
        walkable = light & (sockish | dilate(body, k + 1))
        for shoe, speck in shoes:
            cur = dilate(shoe) & walkable & ~leg
            seen = cur.copy()
            d, d0 = 1, None
            while cur.any() and d < 80:
                if d0 is None and (dilate(cur) & body).any():
                    d0 = d
                if d0 is not None and d >= d0 + k + SOCK_PAST:
                    break
                cur = dilate(cur) & walkable & ~seen
                seen |= cur
                d += 1
            if d0 is not None and not (speck and np.nonzero(seen.any(1))[0][0] < top):
                leg |= seen
        return leg

    shoes = []
    for j in range(1, n + 1):
        shoe = lbl == j
        if not (body & shoe).any() and np.nonzero(shoe.any(1))[0].mean() >= mid:
            shoes.append((shoe, shoe.sum() < SOCK_SHOE_MIN or np.median(L[shoe]) > SOCK_SHOE_L))
    leg = walk(body, shoes)
    if not leg.any():
        # sitting, the feet are raised: a shoe (not a speck) in the upper half too
        leg = walk(body, [((lbl == j), False) for j in range(1, n + 1) if not (body & (lbl == j)).any() and sizes[j] >= SOCK_SHOE_MIN
                          and np.median(L[lbl == j]) <= SOCK_SHOE_L])
    if not leg.any():
        # the shoes touch the shorts (one darker piece): the body's lowest part (SOCK_FEET) is the shoes
        low = np.zeros(op.shape, bool)
        low[fy[0] + int(round(SOCK_FEET * (fy[-1] - fy[0]))):] = True
        if (body & low).any():
            body = body & ~low
            leg = walk(body, [((lbl == big) & low, False)])
    dist = np.full(op.shape, 99)
    cur = leg & dilate(body)
    d = 1
    while cur.any() and d <= k:
        dist[cur] = d
        cur = dilate(cur) & leg & (dist == 99)
        d += 1
    return leg, dist, k

def bare_legs(sheets, new_skin, soft_on, rows_with) -> int:
    """Legs below a dress are skin (the owner: feet join legs; RULES: BARE_LEGS, VF2 woman 37, whose SKIRT_CLOTH also
    took the shaded far leg, since most other outfits wear trousers there).  In the lowest LEG_BAND of the figure, an
    untoned pixel touching the toned leg (the toned pieces there that reach the lowest RAISED_FOOT; a hand over the
    skirt is not one) and within GROW_DE of the leg's own colours (this cell's toned pixels there,
    chroma GROW_MIN_C or more) is the leg's, until none is.  The dress's dark hem is far from a leg's colour, and its
    print sits inside the dress, so neither is reached.  Returns pixels added."""
    added = 0
    for sex, r in sorted(rows_with):
        for sheet in body_sheets(sex):
            art = sheets[sheet][0]
            for c in sheet_columns(sheet, sex):
                sl = cell(art, sheet, r, c)
                a = art[sl]
                op = a[..., 3] >= 128
                if not op.any():
                    continue
                ys = np.nonzero(op.any(1))[0]
                band = np.zeros(op.shape, bool)
                band[ys[-1] - int(LEG_BAND * (ys[-1] - ys[0])):] = True
                lab = oklab(a[..., :3])
                # the leg: toned pieces of the band that reach the lowest RAISED_FOOT of the figure (a hand hanging
                # over the skirt is in the band too, and never seeds)
                low = np.zeros(op.shape, bool)
                low[ys[-1] - int(RAISED_FOOT * (ys[-1] - ys[0])):] = True
                lbl, _n = components(new_skin[sheet][sl] & op & band)
                legs = np.unique(lbl[(lbl > 0) & low])
                grown = np.isin(lbl, legs[legs > 0])
                seeds = grown & (np.hypot(lab[..., 1], lab[..., 2]) >= GROW_MIN_C)
                if not seeds.any():
                    continue
                pal = np.unique(np.round(lab[seeds], 3), axis=0)
                cand = op & band & ~new_skin[sheet][sl]
                if not cand.any():
                    continue
                cy, cx = np.nonzero(cand)
                near = np.zeros(op.shape, bool)
                near[cy, cx] = np.min(np.linalg.norm(lab[cy, cx][:, None, :] - pal[None, :, :], axis=2), axis=1) < GROW_DE
                new = np.zeros(op.shape, bool)
                while True:
                    back = near & dilate(grown) & ~grown
                    if not back.any():
                        break
                    grown |= back
                    new |= back
                if new.any():
                    new_skin[sheet][sl] |= new
                    soft_on[sheet][sl] &= ~new
                    added += int(new.sum())
    return added


def inner_prints(sheets, new_skin, soft_on, rows_with) -> int:
    """A dress whose print is cloth (RULES: INNER_PRINTS, VF2 woman 37: peach tulips on a grey-blue dress, toned in
    pieces where her hands swing): a toned piece that never reaches the figure's edge, of at most INNER_PRINT_MAX px,
    where under INNER_PRINT_SHARE of the other outfits (same sheet and frame) are skin, is cloth; a piece reaching the figure's top INNER_PRINT_NECK is the neck (seen from behind, inside the collar) and
    stays.  Her hands over the skirt are where nearly all the others' hands are (87% and more), her legs reach the edge below the hem.  Returns
    pixels removed."""
    removed = 0
    for sex, r in sorted(rows_with):
        for sheet in body_sheets(sex):
            art = sheets[sheet][0]
            _cols, rows, _k = LAYOUT[sheet]
            for c in sheet_columns(sheet, sex):
                sl = cell(art, sheet, r, c)
                a = art[sl]
                op = a[..., 3] >= 128
                k = new_skin[sheet][sl] & op
                if not k.any():
                    continue
                share = np.zeros(k.shape)
                for r2 in range(rows):
                    if r2 != r:
                        share += new_skin[sheet][cell(art, sheet, r2, c)]
                share /= max(rows - 1, 1)
                edge = dilate(~op, 1)
                fy = np.nonzero(op.any(1))[0]
                neck = np.zeros(k.shape, bool)
                neck[:fy[0] + int(round(INNER_PRINT_NECK * (fy[-1] - fy[0]))) + 1] = True
                lbl, n = components(k)
                for i in range(1, n + 1):
                    p = lbl == i
                    if (p.sum() <= INNER_PRINT_MAX and not (p & edge).any() and not (p & neck).any()
                            and share[p].mean() < INNER_PRINT_SHARE):
                        new_skin[sheet][sl] &= ~p
                        soft_on[sheet][sl] &= ~p
                        removed += int(p.sum())
    return removed


def lone_specks(sheets, new_skin, soft_on) -> int:
    """Clothes are never toned (the owner): a toned speck (pixels within 1 px of each other) of at most LONE_SPECK_MAX
    pixels on a body, with no other toned pixel within 2 px, is cloth when its colour is nearer the untoned pixels around it (2 px) than this cell's own skin
    (VF2 man 36's shorts hem above the sock).  A lone bit of bare skin differs from the cloth around it and stays.
    Returns pixels removed."""
    removed = 0
    for sex in ("m", "f"):
        for sheet in body_sheets(sex):
            art = sheets[sheet][0]
            _cols, rows, _k = LAYOUT[sheet]
            for c in sheet_columns(sheet, sex):
                for r in range(rows):
                    sl = cell(art, sheet, r, c)
                    a = art[sl]
                    op = a[..., 3] >= 128
                    k = new_skin[sheet][sl] & op
                    if not k.any():
                        continue
                    # a speck: toned pixels within 1 px of each other (a print dot drawn in two touching blobs)
                    lbl, n = components(dilate(k, 1))
                    lbl = np.where(k, lbl, 0)
                    sizes = np.bincount(lbl.ravel(), minlength=n + 1)
                    small = [i for i in range(1, n + 1) if 0 < sizes[i] <= LONE_SPECK_MAX]
                    if not small:
                        continue
                    lab = None
                    for i in small:
                        p = lbl == i
                        if (dilate(p, 2) & k & ~p).any():
                            continue
                        rest = k & ~p
                        if rest.sum() < 6:
                            continue
                        if lab is None:
                            lab = oklab(a[..., :3])
                        ring = dilate(p, 2) & ~p & op & ~new_skin[sheet][sl]
                        inner = rest & ~dilate(~rest, 1)
                        skin_p = lab[inner if inner.sum() >= 6 else rest]
                        if not ring.any():
                            continue
                        q = lab[p]
                        dc = np.min(np.linalg.norm(q[:, None, :] - lab[ring][None, :, :], axis=2), axis=1).mean()
                        ds = np.min(np.linalg.norm(q[:, None, :] - skin_p[None, :, :], axis=2), axis=1).mean()
                        if dc < ds:
                            new_skin[sheet][sl] &= ~p
                            soft_on[sheet][sl] &= ~p
                            removed += int(p.sum())
    return removed


def midriff(sheets, new_skin, soft_on, rows_with) -> dict:
    """A bare midriff (RULES: MIDRIFF; VF2 woman 21, a red crop top over a sash and wrap skirt, found by the eye sweep:
    her belly was untoned while her sash was toned).  Not the chest: the band from MIDRIFF_BAND[0] to [1] of the way
    down the figure, where under a fifth of the other outfits are skin (the torso, so never an arm), untoned pixels
    within GROW_DE of the outfit's own arm skin (toned where at least LIMB_SHARE of the others are skin, in the top
    PANTS_TOP of the figure), in pieces of at least FOOT_PIECE pixels.  Returns {sheet: boolean pixels added}."""
    added = {s: np.zeros(v[2].shape, bool) for s, v in sheets.items()}
    for sex, r in sorted(rows_with):
        arm, cells, band_of = [], [], {}
        for sheet in body_sheets(sex):
            art = sheets[sheet][0]
            for c in sheet_columns(sheet, sex):
                s_, o_ = share_of_others(new_skin[sheet], art, sheet, c)
                others = (s_.sum(0) - s_[r]) / np.maximum(o_.sum(0) - o_[r], 1)
                sl = cell(art, sheet, r, c)
                a = art[sl]
                op = a[..., 3] >= 128
                ys_ = np.nonzero(op.any(1))[0]
                if not len(ys_):
                    continue
                lab = oklab(a[..., :3])
                span = ys_[-1] - ys_[0]
                top = np.zeros(op.shape, bool)
                top[: ys_[0] + int(PANTS_TOP * span)] = True
                band = np.zeros(op.shape, bool)
                band[ys_[0] + int(MIDRIFF_BAND[0] * span): ys_[0] + int(MIDRIFF_BAND[1] * span)] = True
                arm.append(lab[new_skin[sheet][sl] & op & top & (others >= LIMB_SHARE)])
                cells.append((sheet, sl, op & band & (others < 0.2) & ~new_skin[sheet][sl], lab))
                band_of[sheet, sl[0].start, sl[1].start] = op & band
        ref = np.unique(np.round(np.concatenate(arm), 3), axis=0) if arm else np.zeros((0, 3))
        if not len(ref):
            continue
        for sheet, sl, cand, lab in cells:
            if not cand.any():
                continue
            ys, xs = np.nonzero(cand)
            d = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - ref[None, :, :], axis=2), axis=1)
            m = np.zeros(cand.shape, bool)
            m[ys[d <= GROW_DE], xs[d <= GROW_DE]] = True
            lbl, n = components(m)
            for k in range(1, n + 1):
                if (lbl == k).sum() < FOOT_PIECE:
                    m[lbl == k] = False
            # the belly's lit middle (the full audit, 2026-12-06: a pale patch of VF2 woman 21's belly stayed
            # untoned) is lighter than any arm skin: from the belly's toned skin in the band, the band's untoned
            # pixels within MIDRIFF_DE of the belly's own toned colours, on its hue (GROW_HUE) and no richer than it
            # (the gold sash and the red top never)
            belly = (m | new_skin[sheet][sl]) & band_of[sheet, sl[0].start, sl[1].start]
            if belly.sum() >= FOOT_PIECE:
                hue0, _c0, cmax, _l0 = skin_stats(lab, belly)
                own = np.unique(np.round(lab[belly], 3), axis=0)
                d2 = np.min(np.linalg.norm(lab[ys, xs][:, None, :] - own[None, :, :], axis=2), axis=1)
                lit = np.zeros(cand.shape, bool)
                lit[ys[d2 <= MIDRIFF_DE], xs[d2 <= MIDRIFF_DE]] = True
                chroma = np.hypot(lab[..., 1], lab[..., 2])
                lit &= (np.abs(hue_off(lab, hue0)) <= GROW_HUE) & (chroma <= cmax)
                grown = belly.copy()
                while True:
                    step = dilate(grown) & lit & ~grown
                    if not step.any():
                        break
                    grown |= step
                m |= grown & cand
            new_skin[sheet][sl] |= m
            soft_on[sheet][sl] &= ~m
            added[sheet][sl] |= m
    return added


def holiday_frame_pose(i: int, sex: str) -> tuple[str, int]:
    """A Holiday outfit's frame i (masks.json "holiday_frames" order): its stock sheet and pose column."""
    s = "male_" if sex == "m" else "female_"
    if i < 32:
        return s + "bodies00", i
    if i < 47:
        return s + "actions00", i - 32
    return s + "sit00", i - 47


def holiday_outfits(workbench: Path, sheets, new_skin, out: Path, record) -> set:
    """VF2's Holiday outfits (layers Holiday_<sex>_body5N, 56 frames side by side, and _portrait), checked against the
    owner's eye sweep (2026-12-04: the elf stockings' white stripes, the pyjamas' snowflakes and the pilgrim dress were
    toned).  The outfit was never described, so as seen: no torso is ever skin and clothes are never toned.  Each frame
    is held by the anatomy of the stock outfits in the same pose (the finished stock masks: bodies00, actions00,
    sit00, and highrez_bodies_final2 for the portrait); no Holiday pixel decides another's place.
      * TORSO, as for the stock outfits;
      * GARMENT: a toned pixel of a colour the outfit leaves untoned in at least GARMENT_CLOTH of its pixels (all its
        frames and portrait), not one of its own hand and neck colours, and either far from the stock outfits' skin at
        that spot or left untoned in GARMENT_SURE of its pixels;
      * WHITE: a toned grey or white pixel (chroma under GROW_MIN_C, lighter than RING_L) away from the anatomy hands
        and neck is cloth: VF skin is never colourless;
      * then the SWEEP of specks;
      * ANCHOR: every Holiday outfit covers all but the hands and neck (where HOLIDAY_ANCHOR of the stock outfits are
        skin; the pyjamas, HOLIDAY_BARE_FEET, also show bare feet: the lowest FEET_SHARE of the figure), so a toned
        piece reaching neither is cloth;
      * PINK: a toned pixel pinker than VF skin (OKLab hue under HOLIDAY_SKIN_H) is cloth;
      * BARE FEET: the pyjamas' grey-pink soles join the toned foot they belong to (grown inside the lowest
        RAISED_FOOT of the figure through skin-hued or grey pixels; the red cloth and green cuffs stop it).
    Adds skin only at those soles.  Returns the layer names written."""
    written: set = set()
    layers = workbench / "layers"
    for sex, word in (("m", "male"), ("f", "female")):
        for num in range(50, 60):
            name = f"Holiday_{word}_body{num}"
            if not (layers / name / "Skin mask.png").is_file():
                continue
            parts = []   # (layer, art, mask RGBA, [(slice, sheet, column)])
            for layer, portrait in ((name, False), (name + "_portrait", True)):
                if not (layers / layer / "Skin mask.png").is_file():
                    continue
                art = np.array(Image.open(layers / layer / "Game art (locked).png").convert("RGBA"))
                mask = np.array(Image.open(layers / layer / "Skin mask.png").convert("RGBA"))
                if portrait:
                    cells = [((slice(0, art.shape[0]), slice(0, art.shape[1])), "highrez_bodies_final2",
                              0 if sex == "m" else 1)]
                else:
                    h = art.shape[0]
                    cells = [((slice(0, h), slice(i * h, (i + 1) * h)),) + holiday_frame_pose(i, sex)
                             for i in range(art.shape[1] // h)]
                parts.append((layer, art, mask, cells))
            # the stock anatomy per pose: the other outfits' share and skin colour
            anat = {}
            for _layer, art, _mask, cells in parts:
                for sl, sheet, c in cells:
                    if (sheet, c) in anat:
                        continue
                    s_, o_ = share_of_others(new_skin[sheet], sheets[sheet][0], sheet, c)
                    anat[(sheet, c)] = (s_.sum(0) / np.maximum(o_.sum(0), 1),
                                        other_skin_colour(sheets[sheet][0], new_skin[sheet], sheet, c, None))
            skins = {layer: mask[..., 3] >= 128 for layer, _a, mask, _c in parts}
            labs = {layer: oklab(art[..., :3]) for layer, art, _m, _c in parts}
            for _round in range(2):
                n = int(round(0.8 / GARMENT_BIN)) + 1
                st = np.zeros((2, n ** 3), np.int64)
                ownb = np.zeros(n ** 3, bool)
                for layer, art, _mask, cells in parts:
                    bins, _n = colour_bins(labs[layer], GARMENT_BIN)
                    op = art[..., 3] >= 128
                    st[0] += np.bincount(bins[op & skins[layer]], minlength=n ** 3)
                    st[1] += np.bincount(bins[op & ~skins[layer]], minlength=n ** 3)
                frac = st[0] / np.maximum(st[0] + st[1], 1)
                count = st[0] + st[1]
                for layer, art, _mask, cells in parts:
                    bins, _n = colour_bins(labs[layer], GARMENT_BIN)
                    for sl, sheet, c in cells:
                        share, _olab = anat[(sheet, c)]
                        if share.shape != skins[layer][sl].shape:
                            continue
                        core = (art[sl][..., 3] >= 128) & skins[layer][sl] & (share >= CORE_SHARE)
                        ownb[bins[sl][core][frac[bins[sl][core]] >= 1 - GARMENT_CLOTH]] = True
                own = grow_bins(ownb, n)
                for layer, art, _mask, cells in parts:
                    bins, _n = colour_bins(labs[layer], GARMENT_BIN)
                    for sl, sheet, c in cells:
                        share, olab = anat[(sheet, c)]
                        a, k, lab = art[sl], skins[layer][sl], labs[layer][sl]
                        if share.shape != k.shape or not k.any():
                            continue
                        op = a[..., 3] >= 128
                        f = frac[bins[sl]]
                        zone = upper_body(a, share) & (share < TORSO_CORE) & ~dilate(share >= 0.2, TORSO_AWAY)
                        with np.errstate(invalid="ignore"):
                            d = np.linalg.norm(lab - olab, axis=2)
                        near, known = d <= ANCHOR_DE, ~np.isnan(d)
                        sure = (1 - f >= GARMENT_SURE) & (count[bins[sl]] >= GARMENT_SURE_MIN)
                        garment = k & op & (1 - f >= GARMENT_CLOTH) & ~own[bins[sl]] & ((known & ~near) | sure)
                        C = np.hypot(lab[..., 1], lab[..., 2])
                        white = k & op & (C < GROW_MIN_C) & (lab[..., 0] > RING_L) & ~dilate(share >= HOLIDAY_ANCHOR, 1)
                        nk = k & ~(zone | garment | white)
                        nk, _gone, _come = sweep(a, nk, zone | ~nk, share >= CORE_SHARE)
                        skins[layer][sl] = nk & k
            # every Holiday outfit covers all but the hands and neck (and the pyjamas' bare feet, HOLIDAY_BARE_FEET):
            # a toned piece that reaches neither the anatomy hands and neck (CORE_SHARE of the stock outfits in the
            # pose are skin there) nor those feet is a stocking stripe, a snowflake or a dress patch
            # the hands and neck are skin in nearly every stock outfit; bare shins only in most of the women's (0.7
            # where they sit), so a piece is sure at HOLIDAY_ANCHOR.  A piece reaching only CORE_SHARE (a hand where
            # the stock women lie with bare legs) is kept when it is this outfit's own skin: at least HOLIDAY_OWN of
            # its pixels within GROW_DE of the sure pieces' colours (a stocking stripe or a snowflake is not).
            plan = []
            own = []
            for layer, art, _mask, cells in parts:
                lab_l = labs[layer]
                for sl, sheet, c in cells:
                    share, _olab = anat[(sheet, c)]
                    k = skins[layer][sl]
                    if share.shape != k.shape or not k.any():
                        continue
                    sure = share >= HOLIDAY_ANCHOR
                    if (sex, num) in HOLIDAY_BARE_FEET:
                        ys = np.nonzero((art[sl][..., 3] >= 128).any(1))[0]
                        sure = sure.copy()
                        sure[ys[-1] - int(FEET_SHARE * (ys[-1] - ys[0])):] = True
                    lbl, n = components(k)
                    keep = np.zeros(n + 1, bool)
                    keep[np.unique(lbl[k & sure])] = True
                    keep[0] = False
                    if (sex, num) in HOLIDAY_BARE_FEET:
                        # a raised bare foot (the back foot mid-stride, man 53's frames 8, 9 and 24; the full audit
                        # 2026-12-06): a toned piece below HOLIDAY_RAISED_FOOT of the figure on its edge whose pixels
                        # are at least HOLIDAY_FOOT_PEACH peach skin.  A snowflake sits inside the red and is pink or white
                        a_ = art[sl]
                        lab_s = lab_l[sl]
                        C_ = np.hypot(lab_s[..., 1], lab_s[..., 2])
                        H_ = np.degrees(np.arctan2(lab_s[..., 2], lab_s[..., 1]))
                        peach = (H_ >= HOLIDAY_SKIN_H + 10) & (H_ <= 90) & (C_ >= GROW_MIN_C + 0.025)
                        bg = dilate(a_[..., 3] < 128, 1)
                        half = ys[0] + int(HOLIDAY_RAISED_FOOT * (ys[-1] - ys[0]))
                        for i in range(1, n + 1):
                            p = lbl == i
                            if (not keep[i] and np.nonzero(p.any(1))[0][0] >= half and (p & bg).any()
                                    and peach[p].mean() >= HOLIDAY_FOOT_PEACH):
                                keep[i] = True
                    maybe = np.zeros(n + 1, bool)
                    maybe[np.unique(lbl[k & (share >= CORE_SHARE)])] = True
                    maybe[0] = False
                    own.append(lab_l[sl][keep[lbl]])
                    plan.append((layer, sl, lbl, keep, maybe & ~keep))
            own_p = np.unique(np.round(np.concatenate(own), 3), axis=0) if own else np.zeros((0, 3))
            for layer, sl, lbl, keep, maybe in plan:
                if len(own_p):
                    lab_c = labs[layer][sl]
                    for i in np.nonzero(maybe)[0]:
                        p = lab_c[lbl == i]
                        d = np.min(np.linalg.norm(p[:, None, :] - own_p[None, :, :], axis=2), axis=1)
                        if (d < GROW_DE).mean() >= HOLIDAY_OWN:
                            keep[i] = True
                if layer.endswith("_portrait") and len(own_p):
                    # MIRROR (the full audit 2026-12-06: woman 50's portrait had one knee toned, the other not): the
                    # portrait stands facing us, so a piece lying where the other side's kept piece mirrors (at least
                    # HOLIDAY_MIRROR of it, within HOLIDAY_MIRROR_PX) is kept too when it is this outfit's own skin
                    # colour (HOLIDAY_OWN of its pixels within GROW_DE of the sure pieces' colours)
                    art_p = next(a_ for l_, a_, _m, _c in parts if l_ == layer)
                    xs_ = np.nonzero((art_p[sl][..., 3] >= 128).any(0))[0]
                    kept_ = dilate(keep[lbl], HOLIDAY_MIRROR_PX)
                    lab_c = labs[layer][sl]
                    for i in range(1, len(keep)):
                        if keep[i]:
                            continue
                        py, px = np.nonzero(lbl == i)
                        mx = xs_[0] + xs_[-1] - px
                        ok = (mx >= 0) & (mx < lbl.shape[1])
                        if not ok.any() or kept_[py[ok], mx[ok]].sum() < HOLIDAY_MIRROR * len(px):
                            continue
                        d = np.min(np.linalg.norm(lab_c[py, px][:, None, :] - own_p[None, :, :], axis=2), axis=1)
                        if (d < GROW_DE).mean() >= HOLIDAY_OWN:
                            keep[i] = True
                skins[layer][sl] = keep[lbl]
            # PINK: VF skin is peach (OKLab hue HOLIDAY_SKIN_H and up); a toned pixel pinker than that is a snowflake or
            # a stripe blended into the red cloth.  BARE FEET (HOLIDAY_BARE_FEET): the soles are grey-pink and were
            # never toned, so each foot is grown from its toned skin through skin-hued or grey pixels; the red cloth
            # and the green cuffs stop it, so a snowflake (always inside the red) is never reached.
            for layer, art, _mask, cells in parts:
                lab_l = labs[layer]
                C = np.hypot(lab_l[..., 1], lab_l[..., 2])
                H = np.degrees(np.arctan2(lab_l[..., 2], lab_l[..., 1]))
                op = art[..., 3] >= 128
                skins[layer] &= ~(op & (H < HOLIDAY_SKIN_H))
                # what is left of a snowflake: a toned piece with under 3 skin-coloured pixels (peach, some chroma)
                skin_px = op & (H >= HOLIDAY_SKIN_H + 10) & (C >= GROW_MIN_C + 0.025)
                for sl, _sheet, _c in cells:
                    lbl, n = components(skins[layer][sl])
                    if n:
                        good = np.bincount(lbl[skin_px[sl] & (lbl > 0)], minlength=n + 1) >= 3
                        good[0] = False
                        skins[layer][sl] = good[lbl]
                if (sex, num) not in HOLIDAY_BARE_FEET:
                    continue
                footable = op & (lab_l[..., 0] > HOLIDAY_SOLE_L) & (
                    (C < HOLIDAY_SOLE_C) | ((H >= HOLIDAY_SKIN_H + 10) & (H <= 90)))
                green = op & (H > 100) & (H < 170) & (C > 0.04)
                for sl, _sheet, _c in cells:
                    k, f_ = skins[layer][sl], footable[sl]
                    ys = np.nonzero(op[sl].any(1))[0]
                    if not len(ys):
                        continue
                    low = np.zeros_like(k)
                    low[ys[-1] - int(RAISED_FOOT * (ys[-1] - ys[0])):] = True
                    lbl, n = components(k | f_)
                    feet = set(np.unique(lbl[k & low & f_]).tolist())
                    # a foot showing only its sole: a grey piece of HOLIDAY_SOLE_MIN px or more past a green cuff, on
                    # the figure's edge (a snowflake is smaller, inside the red, and never touches a cuff)
                    pl, pn = components(f_ & ~k)
                    cuff, bg = dilate(green[sl], 1), dilate(~op[sl], 1)
                    soles = np.zeros_like(k)
                    for i in range(1, pn + 1):
                        p = pl == i
                        if (p.sum() >= HOLIDAY_SOLE_MIN and (p & low).any() and (p & cuff).any()
                                and (p & bg).any()):
                            soles |= p
                        # a whole bare foot never toned, anywhere on the figure (lying down, the upper foot is not in
                        # the lowest part: man 53's frame 55): a piece on the figure's edge with HOLIDAY_SOLE_MIN or
                        # more peach skin pixels.  The pyjamas cover all but the hands, neck and feet, and the prints
                        # are pink, white or grey, never that much peach
                        elif (p & bg).any() and int((p & skin_px[sl]).sum()) >= HOLIDAY_SOLE_MIN:
                            soles |= p
                    feet.discard(0)
                    grown = (np.isin(lbl, sorted(feet)) & f_ & low) | soles
                    skins[layer][sl] = k | grown
            for layer, art, mask, cells in parts:
                before = mask[..., 3] >= 128
                removed = before & ~skins[layer]
                added = ~before & skins[layer]
                if not (removed.any() or added.any()):
                    continue
                fixed = mask.copy()
                fixed[added] = (255, 0, 255, 255)
                fixed[removed, 3] = 0
                soft = (mask[..., 3] > 0) & (mask[..., 3] < 128) & dilate(removed, 2) & ~dilate(skins[layer], 1)
                fixed[soft, 3] = 0
                target = out / "layers" / layer
                target.mkdir(parents=True, exist_ok=True)
                Image.fromarray(fixed).save(target / "Skin mask.png")
                written.add(layer)
                for i, (sl, _sheet, _c) in enumerate(cells):
                    nr = int((removed | soft | added)[sl].sum())
                    if nr:
                        record["changes"].append((layer, 0, i, 0, nr))
    return written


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
    print(f"faces: {rec['features']}; arms and legs: {rec['limbs']}; sweep: {rec['sweep']}; cloth islands removed: "
          f"{rec['cloth islands removed']}; the owner's check: "
          f"{rec['audit']}")
    if any(left.values()) or rec["features"]["left after (must be 0)"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
