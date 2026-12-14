"""Skin Tones: the recolour, exactly as the Virtual Villagers Fun Patcher makes its tones, and the tone preview.

THE RECOLOUR (the owner, 2026-11-28: VF1's skin tones look exactly like the Virtual Villagers patcher's). This is that
patcher's method (its src/vv_skin_tone_art.py shade(), recolour(), tone_scales() and oklch_to_rgb(), its
src/vv_skin_tones.py TONE_TABLE), copied number for number; vf1skin.dll does the same in C (native/vf1skin/vf1skin.cpp
MakeRow) and tests/test_skin_tone_draw.py holds the DLL's pixels to this file's, on the real sheets and masks:

  * A ROW is one row of cells of a sheet (one head's views, one outfit's frames; a big-head or portrait row holds
    two people); the DLL makes a toned copy of a whole row, but shades each PERSON in it once, on their own skin,
    with one mapping for all their frames (so nothing flickers as they walk or turn). A head's and a body's skin are spread differently, a side view or a frame can be much lighter than the
    rest of its row, and a big-head row mixes two people, so a picture shaded from its row's skin came out lighter
    or darker than the same person's body (the owner, 2026-12-06: a face must be the same tone as the body).  Of a person's skin pixels (the mask, and not fully
    transparent), the OKLab lightness of each, counted once per pixel, gives how far its skin reaches (the 2nd and
    98th percentiles).
  * THE MIDDLE (middle()): the lightness of the person's skin that takes the tone's own lightness is set so that
    their frames' toned skin, on average, is MEAN_ABOVE the tone's own lightness -- the same for every person (each
    frame counting alike, a frame of fewer than FRAME_FULL counted pixels in proportion), so a head, a
    body and a portrait come out the same tone whatever the share of lit skin or sheen in its art.  It is found by
    halving the reach ANCHOR_STEPS times; MEAN_ABOVE is where the portrait bodies' skin sat with the row's median as
    the middle (the Virtual Villagers patcher's way), so the portrait looks as it did and everything else matches it.
  * A skin pixel takes the tone's hue and chroma in OKLCh; its lightness is the tone's plus the pixel's own offset from
    the cell's middle, at SHADING strength, so the art's shading shows (tone_scales: less where the floor L_FLOOR or the
    ceiling L_CEIL is in the way, and GIVE more on the other side).  Shadows get up to SHADOW_CHROMA more chroma.
    THE SHEEN: the lit half of the person's skin (above the middle, as a share of the reach above, to the power
    SHEEN_POWER) is lifted by up to SHEEN_MAX lightness and SHEEN_CHROMA more chroma, the same on every tone.
    LIT_KEEP: a tone named there keeps only that share of how far its lit skin rises above the tone's own lightness
    (Ebony 85%), and LIT_CAP softly caps that rise at CAP * tanh(rise / CAP) (Ebony 0.12); its shadows, chroma and
    hue are unchanged.  SHADOW_TINT: a tone named there (Porcelain) moves its
    shadows' chroma and hue toward that colour's, as far as the shadow is deep (pink shadows on Porcelain).
    Outside sRGB the hue always stays; chroma gives way first, never below CHROMA_FLOOR of the tone's own, and then
    lightness moves toward the tone's.
    THE FEATURES (the owner, 2026-12-07: "make sure the facial features are apparent"; shadow_light(), the Virtual
    Villagers patcher's): below the person's middle skin every tone keeps the art's whole shading (SHADOW_SHADING)
    down to SHADOW_FLOOR, a tone with less room scaled into it, a light tone the ceiling stops FEATURE_GIVE of its
    lost lit reach deeper; the chroma floor is scaled by the toned lightness against the tone's.  The middle and the
    lit side are as before.
    THE LIPS (the owner, 2026-12-08: "Make sure the lips in porcelain are visible like the base skin tone!!! Across
    all skin tones!!!"; lip_pixels() and lip_piece(), the Virtual Villagers patcher's): on a head sheet each head's
    lips, which the mask leaves out, keep their own hue and chroma and take the features' shading, one step for each
    piece, so each piece stands off the toned cheek at least as far as on the art (on a light tone darker first, on a
    darker tone a lighter red first).
  * A SOFT-EDGED MASK (an 8-bit mask picture; the shipped masks' skin is 255, every skin pixel wholly skin): a pixel's
    share of the tone is its mask value against the sprite's own alpha (share()); a part-shared pixel is that share
    of the tone over the game's own colour (blend()), and the cell's percentiles and average count only pixels with a
    share of SOLID_SHARE or more -- the Virtual Villagers patcher's soft-edged cuts (its recolour(..., weights)).
  * THE SKIN'S SEE-THROUGH OUTLINE (mask value MASK_OUTLINE, toned since 2026-12-13) is toned like any skin pixel
    but never counted in the percentiles and average, so it leaves the rest of the skin's colour as it was.
  * Alpha and every pixel outside the mask are left exactly as they are.

THE PREVIEW (preview()): a female and a male adult standing, facing you (the actions sheet's column 14, the head
looking straight out), in each of the ten tones, drawn from the player's own game pictures at run time with the
masks the patcher ships.  Nothing of the game's art is in the patcher.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import zlib
from pathlib import Path

import vf1_picture_image as pi
import vf1_skin_tones as tones

MASKS = Path(__file__).resolve().parent / "payload" / "SkinMasks"

L_FLOOR, L_CEIL = 0.14, 0.985
GIVE, SHADING, CHROMA_FLOOR, SHADOW_CHROMA = 0.3, 0.65, 0.78, 0.22
# The sheen (the Virtual Villagers patcher, the owner, 2026-11-29): the lit half of a row's skin is lifted by up to
# sheen_gain(L), Ebony's amount on every tone, and its chroma by up to SHEEN_CHROMA.
SHEEN_MAX, SHEEN_POWER, SHEEN_CHROMA = 0.15, 0.9, 0.15
# Less light on Ebony (the Virtual Villagers patcher, the owner, 2026-12-01, chose 85%): a tone named here keeps only
# this share of how far its lit skin rises above the tone's own lightness.
LIT_KEEP = {"Ebony": 0.85}
# A soft cap on how far a tone's lit skin may rise above the tone's own lightness (the Virtual Villagers patcher's
# LIT_CAP, the owner, 2026-12-04: "Some of the ebony shading on certain sprites lightens the skin too much", then chose
# "B: medium cap" from the picture): the rise r becomes CAP * tanh(r / CAP), so small rises are almost unchanged, the
# order of light and dark is kept, and the lightest skin never reaches more than CAP above the tone.  Shadows and every
# other tone are untouched.
LIT_CAP = {"Ebony": 0.12}
# A tone whose SHADOWS take another colour's hue and chroma, more the deeper the shadow (the Virtual Villagers
# patcher's SHADOW_TINT, the owner, 2026-12-04, of Porcelain: "mske porcelain more like this but the shading can stay
# pink" -- its lit skin #fbe3d7, its shading the pink of the earlier Porcelain #f2cfcf).  Its lightness is shaded like
# every other tone's.
SHADOW_TINT = {"Porcelain": "#f2cfcf"}
PERCENTILES = (2, 50, 98)
# FACIAL FEATURES STAY CLEAR ON EVERY TONE (the Virtual Villagers patcher's, the owner, 2026-12-07: "For porcelain +
# all tones make sure the facial features are apparent. The mouths and eyes disappear"): the mouth line, lip corners,
# lash line, eye outline, nose shadow and jaw shading are skin-shade pixels darker than the person's middle skin.  At
# SHADING strength a light tone lifted them toward its own colour, and a dark tone squeezed them into the little room
# above L_FLOOR.  So below the middle skin every tone keeps the art's whole shading (SHADOW_SHADING: each pixel as far
# below the tone as it lay below the art's middle skin, in OKLab lightness), down to SHADOW_FLOOR; a tone with less
# room than that (Dark, Ebony) is squeezed into what it has, the order of light and dark kept.  The middle skin and the
# lit side are made exactly as before (SHADING, L_FLOOR), so every tone keeps its own lightness and its highlights.
SHADOW_SHADING, SHADOW_FLOOR = 1.0, 0.06
# A light tone whose lit skin the ceiling (L_CEIL) stops (Porcelain, a little Fair) cannot lift a cheek above its
# mouth as the art does, so its shadows go deeper by FEATURE_GIVE of what the lit side lost (the owner, 2026-12-07: a
# mouth as visible against the cheek as in the art).
FEATURE_GIVE = 0.6
# THE LIPS ON EVERY TONE (the Virtual Villagers patcher's lip_pixels / lip_piece, number for number, its
# fix/skin-gate-103 2f2e30d65; the owner, 2026-12-08: "Make sure the lips in porcelain are visible like the base skin
# tone!!! Across all skin tones!!!").  The lips stay out of the mask, but on a head sheet (LIP_SHEETS) each head's lips
# (lip_pixels: unmarked, opaque, red to pink -- LIP_HUES in OKLCh degrees -- at least LIP_C colorful, over the chin and
# inside the face, or on its edge within LIP_EDGE; a piece reaching below LIP_LOW of the head, or below LIP_HIGH where
# an eye lies above it) keep their own hue and chroma and take the lightness a skin pixel that far below the person's
# middle skin takes on the tone (lip_piece), one step for each 8-connected piece.  On every tone a piece stands off the
# cheek round it (the mask within LIP_RING pixels) at least LIP_MARGIN more than on the art (mean OKLab distance):
# on a light tone (toned cheek at least LIP_LIGHT_FIRST) darker first, in LIP_STEPS down to SHADOW_FLOOR, then
# lighter; on a darker tone a lighter red first (at least LIP_LIFT over the cheek), then darker.
LIP_HUES, LIP_C, LIP_LOW, LIP_STEPS = (330.0, 49.0), 0.06, 0.55, 16
LIP_EDGE, LIP_HIGH, LIP_SHARE, LIP_EYE_L, LIP_EYE_C, LIP_EYE_ROWS = 2, 0.3, 0.15, 0.75, 0.05, 4
LIP_LIGHT_FIRST, LIP_LIFT = 0.6, 0.05
# VF1's own: a tone this dark or darker (its OKLCh lightness) always tries a lighter red first, whatever its toned cheek
# (Deep brown's cheek sits on LIP_LIGHT_FIRST, so a mask's one-pixel change flipped its lips dark; #193, 2026-12-09)
LIP_DARK_TONE = 0.45
# A warm lip (hue past LIP_WARM) counts only where it stands off the cheek next to it: LIP_STAND_L darker or
# LIP_STAND_C more colorful, and at least LIP_WARM_C colorful.  A small mouth drawn inside the mask (at most LIP_PULL
# pixels, red, darker and more colorful than its cheek, low in the face, between the eyes' outer whites) is pulled out
# of it: a mouth is never skin.
LIP_WARM, LIP_WARM_C, LIP_STAND_L, LIP_STAND_C, LIP_PULL, LIP_EYE_TALL = 45.0, 0.1, 0.05, 0.03, 3, 3
# Where the head has an eye's white LIP_EYE_TALL rows tall: lips lie below its top, not within LIP_EYE_GAP rows under
# it (a glasses rim, a lower lid), and no farther out than LIP_REACH of the face's widest row past the eyes.
LIP_EYE_GAP, LIP_REACH = 1, 0.5
LIP_MARGIN = 0.03
# Lips in groups more than LIP_NEAR pixels apart are not one mouth: the biggest group is (one mouth a head).
LIP_NEAR = 3
# VF1's own: the cheek is the mask within LIP_RING pixels of a piece; a head is one cell (its frame), looked at only
# with at least HEAD_MIN wholly or mostly skin pixels; every look stays inside the cell.
LIP_RING, HEAD_MIN = 2, 15
LIP_SHEETS = frozenset({"female_heads00.png", "female_heads10.png", "male_heads00.png", "male_heads10.png",
                        "bigheads00.png", "bigheads10.png"})
# A soft-edged mask (an 8-bit mask picture, 0..255): a pixel's share of the tone, measured against the sprite's own
# alpha, is min(255, ceil(mask * 255 / alpha)); a part-shared pixel is that share of the tone over the game's own
# colour; the row's percentiles count only pixels with a share of SOLID_SHARE or more (every pixel when none has).
SOLID_SHARE = 128
# THE SKIN'S SEE-THROUGH OUTLINE (2026-12-13): a mask value of MASK_OUTLINE marks a faint edge pixel of the skin (the
# sprite draws it part see-through, so its share is 255).  It is toned but never counted in the person's percentiles
# and middle (vf1skin.cpp Counted, SkinOutline): the outline must not change the colour of the rest of the skin (the
# VF main PC, 2026-12-13).  A 1-bit mask (0 or 255) has no such pixel.
MASK_OUTLINE = 254
# THE MIDDLE (the owner, 2026-12-06: a face must come out the same tone as the body): how far above the tone's own
# lightness each person's toned skin sits on average.  Measured 2026-12-06 on both Virtual Families games' portrait
# bodies (highrez_bodies_final2), shaded the old way from their row's median: VF1 and VF2 agree within 0.006, and
# this is their mean, so the portrait body looks as it did and every head, body and pose now matches it.  The same
# numbers are in the Virtual Families 2 patcher (src/vf2_skin_art.py).
MEAN_ABOVE = {"Porcelain": -0.017, "Fair": 0.014, "Light golden": 0.018, "Light olive": 0.019, "Copper": 0.019,
              "Warm brown": 0.019, "Medium brown": 0.019, "Deep brown": 0.020, "Dark": 0.027, "Ebony": 0.019}
ANCHOR_STEPS = 24                   # middle(): the reach halved this many times (to about 1/16,000,000 of it)
# middle(): every frame of a person counts alike, but a frame with fewer than FRAME_FULL counted skin pixels counts
# in proportion (a hand at a frame's edge weighs less than a whole face).
FRAME_FULL = 10
# How many cells across each sheet of people has (vf1skin.cpp SkinColumns): a cell is one picture of one person.
COLUMNS = {"female_heads00.png": 12, "female_heads10.png": 12, "female_bodies00.png": 32, "female_actions00.png": 15,
           "female_sit00.png": 9, "male_heads00.png": 12, "male_heads10.png": 12, "male_bodies00.png": 32,
           "male_actions00.png": 15, "male_sit00.png": 9, "bigheads00.png": 6, "bigheads10.png": 6,
           "highrez_bodies_final2.png": 2, "carrying.png": 13}
# How many people's pictures sit side by side in a row of each sheet of people (vf1skin.cpp SkinPeopleAcross): a
# head row is one head's views, a body, action or sitting row one outfit's frames; a big-head row holds two people
# (three views each) and a portrait row two bodies; carrying.png's cells are each their own.  Each person is shaded
# once for all their frames, so a frame never differs from the next in how a colour is toned.
PEOPLE_ACROSS = {"female_heads00.png": 1, "female_heads10.png": 1, "female_bodies00.png": 1, "female_actions00.png": 1,
                 "female_sit00.png": 1, "male_heads00.png": 1, "male_heads10.png": 1, "male_bodies00.png": 1,
                 "male_actions00.png": 1, "male_sit00.png": 1, "bigheads00.png": 2, "bigheads10.png": 2,
                 "highrez_bodies_final2.png": 2, "carrying.png": 13}


def sheen_gain(L):
    """How much a tone of lightness L lifts its brightest skin: the same for every tone."""
    return SHEEN_MAX


# ---- colour ---------------------------------------------------------------------------------------------------------

_LINEAR = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in range(256)]


def oklch(text: str):
    """(lightness, chroma, hue in degrees) of a "#rrggbb" colour in OKLCh."""
    lin = []
    for i in (1, 3, 5):
        c = int(text[i:i + 2], 16) / 255
        lin.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = lin
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A))


# (name, hex, OKLab lightness, chroma, hue in degrees) of each tone's lit mid-skin, light to dark.
TONE_TABLE = tuple((name, text) + oklch(text) for name, text in zip(tones.TONE_NAMES, tones.TONE_COLOURS))


def lightness(r: int, g: int, b: int) -> float:
    """OKLab lightness of an 8-bit colour."""
    lr, lg, lb = _LINEAR[r], _LINEAR[g], _LINEAR[b]
    l_ = (0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb) ** (1 / 3)
    m_ = (0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb) ** (1 / 3)
    s_ = (0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb) ** (1 / 3)
    return 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_


def hue_and_chroma(r: int, g: int, b: int):
    """OKLCh (hue in degrees 0..360, chroma) of an 8-bit colour."""
    lr, lg, lb = _LINEAR[r], _LINEAR[g], _LINEAR[b]
    l_ = (0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb) ** (1 / 3)
    m_ = (0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb) ** (1 / 3)
    s_ = (0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb) ** (1 / 3)
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return math.degrees(math.atan2(bb, a)) % 360, math.hypot(a, bb)


def oklab(rgb):
    """OKLab (L, a, b) of an 8-bit colour."""
    hue, c = hue_and_chroma(*rgb)
    return lightness(*rgb), c * math.cos(math.radians(hue)), c * math.sin(math.radians(hue))


def _linear_rgb(L: float, c: float, cos_h: float, sin_h: float):
    a, b = c * cos_h, c * sin_h
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _fits(L: float, c: float, cos_h: float, sin_h: float) -> bool:
    return all(-1e-4 <= v <= 1 + 1e-4 for v in _linear_rgb(L, c, cos_h, sin_h))


def oklch_to_rgb(L: float, c: float, hue: float, floor: float, toward: float):
    """The 8-bit sRGB colour of an OKLCh colour.  Outside sRGB it keeps its hue always; it gives up chroma first, never
    below `floor`, and where even that does not fit its lightness moves toward `toward`."""
    cos_h, sin_h = math.cos(math.radians(hue)), math.sin(math.radians(hue))
    floor = min(floor, c)
    if not _fits(L, floor, cos_h, sin_h):
        lo, hi = L, toward
        for _ in range(14):
            mid = (lo + hi) / 2
            if _fits(mid, floor, cos_h, sin_h):
                hi = mid
            else:
                lo = mid
        L = hi
    if not _fits(L, c, cos_h, sin_h):
        lo, hi = floor, c
        for _ in range(14):
            mid = (lo + hi) / 2
            if _fits(L, mid, cos_h, sin_h):
                lo = mid
            else:
                hi = mid
        c = lo
    out = []
    for v in _linear_rgb(L, c, cos_h, sin_h):
        v = min(max(v, 0.0), 1.0)
        v = v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
        out.append(int(round(v * 255)))
    return tuple(out)


# ---- replace --------------------------------------------------------------------------------------------------------

def percentile(ordered, q):
    """The q-th percentile of an ordered list, between neighbours in a straight line."""
    at = (len(ordered) - 1) * q / 100
    lo = int(math.floor(at))
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (at - lo)


def tone_scales(L, down, up, floor=None, give=None):
    """How much of the art's shading below and above a row's middle skin a tone of lightness L keeps: 1, or less where
    the floor (L_FLOOR, or `floor`) or the ceiling is in the way -- and then a little more (GIVE, or `give`) on the
    other side."""
    floor = L_FLOOR if floor is None else floor
    give = GIVE if give is None else give
    s_down = max(min(1.0, (L - floor) / max(down, 1e-6)), 0.0)
    s_up = max(min(1.0, (L_CEIL - L) / max(up, 1e-6)), 0.0)
    more_up = min(1 + give * (1 - s_down), (L_CEIL - L) / max(up, 1e-6))
    more_down = min(1 + give * (1 - s_up), (L - floor) / max(down, 1e-6))
    return (more_down if s_up < 1 else s_down), (more_up if s_down < 1 else s_up)


def toned_light(offset, tone, up, s_down, s_up):
    """(lightness, sheen share) shade() gives a pixel `offset` from the middle skin, the skin reaching `up` above it,
    with tone_scales' (s_down, s_up) for the reach at SHADING strength."""
    _name, _hex, L = tone[:3]
    lit = min(max(offset / max(up, 1e-6), 0.0), 1.0) ** SHEEN_POWER
    offset = offset * SHADING
    out_L = min(max(L + (offset * s_down if offset < 0 else offset * s_up) + lit * sheen_gain(L), L_FLOOR), L_CEIL)
    if out_L > L:
        out_L = L + LIT_KEEP.get(_name, 1.0) * (out_L - L)
        if _name in LIT_CAP:
            out_L = L + LIT_CAP[_name] * math.tanh((out_L - L) / LIT_CAP[_name])
    return out_L, lit


def shadow_light(offset, tone, down, up):
    """FACIAL FEATURES STAY CLEAR: the lightness of skin `offset` (below 0) under the person's middle skin, the skin
    reaching `down` below and `up` above it: the art's whole shading (SHADOW_SHADING) down to SHADOW_FLOOR, a tone with
    less room scaled into it, a light tone the ceiling stops FEATURE_GIVE deeper (the Virtual Villagers patcher's
    shade(), number for number)."""
    L = tone[2]
    s_down, _s = tone_scales(L, down * SHADOW_SHADING, up * SHADING + sheen_gain(L), SHADOW_FLOOR, FEATURE_GIVE)
    return min(max(L + offset * SHADOW_SHADING * s_down, SHADOW_FLOOR), L_CEIL)


def shade(offset, tone, down, up):
    """The 8-bit colour of tone `tone` (a TONE_TABLE row) at lightness `offset` from a person's middle skin, the person's
    skin reaching `down` below and `up` above it.  Below the middle the art's whole shading is kept down to SHADOW_FLOOR
    (the facial features, shadow_light()); the middle and the lit side as before (toned_light())."""
    _name, _hex, L, c, hue = tone
    if offset < 0:
        out_L, lit = shadow_light(offset, tone, down, up), 0.0
    else:
        out_L, lit = toned_light(offset, tone, up, *tone_scales(L, down * SHADING, up * SHADING))
    offset, down = offset * SHADING, down * SHADING
    depth = min(max(-offset / max(down, 1e-6), 0.0), 1.0)
    if _name in SHADOW_TINT and depth > 0:
        _tl, tint_c, tint_h = oklch(SHADOW_TINT[_name])
        c = c + (tint_c - c) * depth
        hue = hue + ((tint_h - hue + 180) % 360 - 180) * depth
    return oklch_to_rgb(out_L, c * (1 + SHADOW_CHROMA * depth) * (1 + SHEEN_CHROMA * lit), hue,
                        CHROMA_FLOOR * c * min(1.0, out_L / L), L)


def share(mask_value: int, alpha: int) -> int:
    """How much of the tone a pixel gets, 0..255: its mask value against the sprite's own alpha (a mask carries the
    sprite's faint outline, which stays wholly toned)."""
    if mask_value <= 0 or alpha <= 0:
        return 0
    return min(255, (mask_value * 255 + alpha - 1) // alpha)


def blend(toned, original, part: int):
    """`part`/255 of the toned colour over the game's own."""
    return tuple(int(round((t * part + o * (255 - part)) / 255)) for t, o in zip(toned, original))


def middle(counted, lo: float, hi: float, tone, frames: int) -> float:
    """THE MIDDLE: the lightness, from `lo` to `hi`, at which a person's skin takes tone `tone`'s (a TONE_TABLE row)
    own lightness, so that their frames' toned skin averages MEAN_ABOVE above it, every frame counting alike.
    `counted`: (lightness, weight) of each of the person's colours, darkest first (equal ones in the order of
    r + 256 g + 65536 b), a colour's weight being the sum over its counted pixels of 1 / max(the counted pixels of
    the pixel's frame, FRAME_FULL); `frames`: the sum over the frames of min(counted pixels, FRAME_FULL).  The reach is halved ANCHOR_STEPS times: the toned
    skin is darker the higher the middle (vf1skin.cpp Middle, step for step)."""
    L = tone[2]
    target = L + MEAN_ABOVE[tone[0]]
    pixels = frames / FRAME_FULL
    a, b = lo, hi
    for _ in range(ANCHOR_STEPS):
        mid = (a + b) / 2
        up = hi - mid
        s_down, s_up = tone_scales(L, (mid - lo) * SHADING, up * SHADING)
        total = 0.0
        for light, n in counted:
            total += n * toned_light(light - mid, tone, up, s_down, s_up)[0]
        if total / pixels > target:
            a = mid
        else:
            b = mid
    return (a + b) / 2


def median(values):
    """The middle one of `values`, or the mean of the middle two."""
    values = sorted(values)
    n = len(values)
    return values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2


def pieces(pixels, width: int) -> list[list[int]]:
    """`pixels` (pixel numbers of a band `width` wide) split into 8-connected pieces, each sorted, in the order of
    their first pixel (the Virtual Villagers patcher's _pieces; VF1 orders them so a tie is always settled alike)."""
    pool, out = set(pixels), []
    for start in sorted(pool):
        if start not in pool:
            continue
        pool.discard(start)
        piece, todo = [start], [start]
        while todo:
            i = todo.pop()
            y, x = divmod(i, width)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    j = (y + dy) * width + x + dx
                    if (dy or dx) and 0 <= x + dx < width and j in pool:
                        pool.discard(j)
                        piece.append(j)
                        todo.append(j)
        out.append(sorted(piece))
    return out


def groups(pixels, width: int, near: int) -> list[list[int]]:
    """`pixels` split into groups: two pixels at most `near` apart across and down are in the same group (the Virtual
    Villagers patcher's _groups), each sorted, in the order of their first pixel."""
    pool, out = set(pixels), []
    for start in sorted(pool):
        if start not in pool:
            continue
        pool.discard(start)
        group, todo = [start], [start]
        while todo:
            y, x = divmod(todo.pop(), width)
            for j in [j for j in pool if abs(j // width - y) <= near and abs(j % width - x) <= near]:
                pool.discard(j)
                group.append(j)
                todo.append(j)
        out.append(sorted(group))
    return out


def lip_pixels(data: bytes, width: int, height: int, x0: int, x1: int, head, marked) -> list[int]:
    """THE LIPS of one head (the Virtual Villagers patcher's lip_pixels, number for number; `head`: its skin pixel
    numbers, one cell's, columns x0..x1 of a band `width` wide and `height` high; `marked`: every skin pixel of the
    band; `data` the band's RGBA): unmarked, opaque, red to pink (LIP_HUES) and colorful (LIP_C), over the chin (skin
    below them in their column) and inside the face (skin left and right in their row) -- or, in a head with none of
    those (a profile), on the face's edge within LIP_EDGE.  A piece of them (8-connected) is the lips if it reaches below
    LIP_LOW of the head's height, or below LIP_HIGH where an eye lies above it.  A warm one (hue past LIP_WARM) must
    stand off its cheek; a piece over an eye is a brow, one that runs on into a wide red is hair, one beside a tall eye
    white is its outline (or a glasses rim), one far out past the eyes is hair; and a small mouth drawn inside the mask
    is pulled out of it (LIP_PULL).  Every look stays inside the cell."""
    def at(i):
        return data[4 * i:4 * i + 4]

    def inside_cell(y, x):
        return 0 <= y < height and x0 <= x < x1

    def red(i):
        hue, c = hue_and_chroma(*at(i)[:3])
        return at(i)[3] != 0 and c >= LIP_C and (hue >= LIP_HUES[0] or hue <= LIP_HUES[1])

    def warm(i):
        hue = hue_and_chroma(*at(i)[:3])[0]
        return LIP_WARM < hue < LIP_HUES[0]

    def chroma(i):
        return hue_and_chroma(*at(i)[:3])[1]

    def light(i):
        return lightness(*at(i)[:3])

    rows: dict[int, list[int]] = {}
    lowest: dict[int, int] = {}
    for i in head:
        y, x = divmod(i, width)
        rows.setdefault(y, []).append(x)
        lowest[x] = max(lowest.get(x, y), y)
    top, bottom = min(rows), max(rows)
    span = {y: (min(xs), max(xs)) for y, xs in sorted(rows.items())}
    own = set(head)

    def stands_off(i, both=False):
        # against the cheek next to it (the head's skin within two pixels): darker or more colorful (both: and)
        y, x = divmod(i, width)
        ring = [(y + dy) * width + x + dx for dy in range(-2, 3) for dx in range(-2, 3)
                if (dy or dx) and inside_cell(y + dy, x + dx) and (y + dy) * width + x + dx in own]
        if not ring:
            return False
        dark = light(i) <= median([light(j) for j in ring]) - LIP_STAND_L
        rich = chroma(i) >= median([chroma(j) for j in ring]) + LIP_STAND_C
        return (dark and rich) if both else (dark or rich)

    inside, edge = set(), set()
    for y, (lo, hi) in span.items():
        for x in range(max(x0, lo - LIP_EDGE), min(x1, hi + LIP_EDGE + 1)):
            i = y * width + x
            if i in marked or at(i)[3] == 0 or lowest.get(x, -1) <= y or not red(i):
                continue
            if warm(i) and (chroma(i) < LIP_WARM_C or not stands_off(i)):
                continue
            (inside if lo < x < hi else edge).add(i)

    def eye_white(y, x):
        j = y * width + x
        return (inside_cell(y, x) and j not in marked and at(j)[3] and lowest.get(x, -1) > y
                and light(j) >= LIP_EYE_L and chroma(j) < LIP_EYE_C)

    def over_an_eye(piece):
        # a brow (or a pink brow mark) sits over an eye: an unmarked white just below it, inside the face
        for i in piece:
            y, x = divmod(i, width)
            for k in range(1, LIP_EYE_ROWS + 1):
                for d in (-1, 0, 1):
                    if eye_white(y + k, x + d):
                        return True
        return False

    def alone(piece):
        # a mouth is a small red piece; one that runs on into a wide red (hair) is not
        seen, todo = set(piece), list(piece)
        while todo:
            y, x = divmod(todo.pop(), width)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    j = (y + dy) * width + x + dx
                    if (dy or dx) and inside_cell(y + dy, x + dx) and j not in seen and j not in marked and red(j):
                        seen.add(j)
                        todo.append(j)
                        if len(seen) > LIP_SHARE * len(head):
                            return False
        return True

    # the eyes: unmarked whites inside the face
    eyes = [y * width + x for y, (lo, hi) in span.items() for x in range(lo + 1, hi) if eye_white(y, x)]
    tall = []
    for piece in pieces(eyes, width):
        ys = [i // width for i in piece]
        if max(ys) - min(ys) + 1 >= LIP_EYE_TALL:
            tall.append((min(ys), max(ys), min(i % width for i in piece), max(i % width for i in piece)))
    tall_white = {i for i in eyes if any(t0 <= i // width <= t1 and a0 <= i % width <= a1 for t0, t1, a0, a1 in tall)}
    reach = LIP_REACH * max(hi - lo + 1 for lo, hi in span.values())

    def by_an_eye(piece, low):
        if not tall:
            return False
        # an eye's outline: beside a tall white (LIP_EDGE columns), not reaching below it
        if any(low <= ey1 and any(a0 - LIP_EDGE <= i % width <= a1 + LIP_EDGE for i in piece)
               for _t, ey1, a0, a1 in tall):
            return True
        # a glasses rim (or a lower lid) right under an eye's white
        if any(i - k * width + d in tall_white for i in piece for k in range(1, LIP_EYE_GAP + 1) for d in (-1, 0, 1)):
            return True
        # under the eyes, no farther out than LIP_REACH of the face's width past them
        ea, eb = min(t[2] for t in tall), max(t[3] for t in tall)
        return low <= min(t[0] for t in tall) or not any(ea - reach <= i % width <= eb + reach for i in piece)

    found: set = set()
    for pool in (inside, edge):
        out, high = [], []
        found_pieces = pieces(pool, width)
        lowest_piece = max((max(i // width for i in piece) for piece in found_pieces), default=None)
        for piece in found_pieces:
            low = max(i // width for i in piece)
            if over_an_eye(piece) or not alone(piece) or by_an_eye(piece, low):
                continue
            if pool is inside and low >= top + LIP_LOW * (bottom - top):
                out += piece
            elif (pool is inside or low == lowest_piece) and low >= top + LIP_HIGH * (bottom - top):
                high.append(piece)
        out = out + [i for piece in high for i in piece]       # high in the face: a face looking up
        if out:
            # and the mouth's corner where it runs on past the face's edge; VF1's own: only in the mouth's rows
            # (LIP_NEAR more either way), as the face's edge runs on up to the hair (the big heads' hairline, #193's
            # renders, 2026-12-09), and that is never the mouth
            m_top, m_low = min(i // width for i in out), max(i // width for i in out)
            for piece in pieces(inside | edge, width):
                if not set(piece).isdisjoint(out):
                    out = set(out) | {i for i in set(piece) & edge
                                      if m_top - LIP_NEAR <= i // width <= m_low + LIP_NEAR}
            # one mouth: where the lips found lie in groups more than LIP_NEAR apart (an eye's outline, a collar), the
            # group with the most pixels (then the lowest, then the first) is the mouth
            found = set(max(groups(out, width, LIP_NEAR),
                            key=lambda g: (len(g), max(i // width for i in g), -min(g))))
            break
    # a small mouth drawn inside the mask: below the eyes, between their outer whites, in the lower face
    if eyes:
        ey1 = max(i // width for i in eyes)
        ea, eb = min(i % width for i in eyes), max(i % width for i in eyes)
        pull = {i for i in own if ey1 < i // width and ea <= i % width <= eb and lowest[i % width] > i // width
                and i // width >= top + LIP_LOW * (bottom - top) and red(i) and not warm(i) and stands_off(i, True)}
        near = {(i // width + dy) * width + i % width + dx for i in found for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                if (dy or dx) and 0 <= i % width + dx < width}
        small = [p for p in pieces(pull, width) if len(p) <= LIP_PULL]
        if found:
            found |= {i for p in small if not set(p).isdisjoint(near) for i in p}
        elif small:
            # the one nearest the eyes' middle, the lowest of those
            mid = (ea + eb) / 2
            found = set(min(small, key=lambda p: (min(abs(i % width - mid) for i in p), -max(i // width for i in p))))
    return sorted(found)


def lip_steps(shaded: float, top: float, cheek_L: float, gap: float = 0.0, tone_L: float = 1.0) -> list[float]:
    """The lightnesses a lip tries, in order.  On a light tone (the toned cheek at least LIP_LIGHT_FIRST): its shaded
    one, then darker in LIP_STEPS down to SHADOW_FLOOR, then lighter in 2 x LIP_STEPS up to `top`.  On a darker tone
    lighter first -- from its shaded one, but at least the art's lip-to-cheek lightness gap (and LIP_LIFT) over the
    toned cheek, up to `top` in 2 x LIP_STEPS -- and only then darker (the Virtual Villagers patcher's _lip_steps).
    VF1's own: a tone (`tone_L`, its OKLCh lightness) darker than LIP_DARK_TONE is always a darker tone here."""
    darker = [shaded + (SHADOW_FLOOR - shaded) * k / LIP_STEPS for k in range(LIP_STEPS + 1)] \
        if shaded > SHADOW_FLOOR else [shaded]
    if cheek_L >= LIP_LIGHT_FIRST and tone_L >= LIP_DARK_TONE:
        out = darker
        if top > shaded:
            out += [shaded + (top - shaded) * k / (2 * LIP_STEPS) for k in range(1, 2 * LIP_STEPS + 1)]
        return out
    start = min(max(shaded, cheek_L + max(LIP_LIFT, gap)), top)
    lighter = [start + (top - start) * k / (2 * LIP_STEPS) for k in range(2 * LIP_STEPS + 1)]
    return lighter + darker


def lip_piece(rgbs, centre: float, cheek, toned, tone, down: float, up: float) -> list:
    """The 8-bit colours of one piece of lips (8-connected), as one (the Virtual Villagers patcher's lip_piece): its
    middle pixel (the median lightness) walks lip_steps() from its own shaded lightness (`centre` the person's middle
    skin, `down` and `up` their reach, as shade()'s); at each step every pixel keeps its own hue and chroma and its own
    lightness offset from the middle one on the art, and the first step at which the piece's mean OKLab distance from
    the toned cheek (`toned`) reaches the art's from its cheek (`cheek`) and LIP_MARGIN more wins (else the
    farthest)."""
    labs = [oklab(rgb) for rgb in rgbs]
    lch = [hue_and_chroma(*rgb) for rgb in rgbs]
    ref_L = sorted(lab[0] for lab in labs)[len(labs) // 2]
    target = sum(math.dist(lab, cheek) for lab in labs) / len(labs)
    gap = abs(ref_L - cheek[0])
    shaded = lightness(*shade(ref_L - centre, tone, down, up))
    top = min(toned[0] + max(gap, target * (1 + LIP_MARGIN)) + ref_L - min(lab[0] for lab in labs), L_CEIL)
    best, best_d = None, -1.0
    for out_L in lip_steps(shaded, top, toned[0], gap, tone[2]):
        made = []
        for lab, (hue, c) in zip(labs, lch):
            L = min(max(out_L + lab[0] - ref_L, 0.0), L_CEIL)
            made.append(oklch_to_rgb(L, c, hue, 0.0, L))
        d = sum(math.dist(oklab(m), toned) for m in made) / len(made)
        if d >= target * (1 + LIP_MARGIN):
            return made
        if d > best_d:
            best, best_d = made, d
    return best


class Band:
    """One picture's skin, or each person's of a row of cells (`width`: the row's width in pixels, `cell`: a cell's,
    `people`: people side by side): each skin pixel's colour, each colour's lightness, and each person's reach (the 2nd and 98th percentiles, every wholly or
    mostly skin pixel counted) and the pixels of each colour that set its middle (middle()). `weights`: {pixel: share
    1..254} for the part-skin pixels of a soft-edged mask; a member not listed is wholly skin.  `lips` (a head sheet,
    LIP_SHEETS): each cell's lips (lip_pixels) are toned too, piece by piece (lip_piece), with the cheek round each.
    `outline`: the members whose mask value is MASK_OUTLINE (toned, never counted, and not skin to the lips: they are
    found, and their cheek taken, as on a mask without the outline)."""

    def __init__(self, data: bytes, members, weights=None, width: int = 0, cell: int = 0, people: int = 1,
                 lips: bool = False, outline=()) -> None:
        self.colours = {i: bytes(data[4 * i:4 * i + 3]) for i in members}
        self.weights = dict(weights or {})
        self.outline = frozenset(outline)
        self.light = {rgb: lightness(*rgb) for rgb in set(self.colours.values())}
        part = width // max(people, 1) if width else 0
        groups: dict[int, list] = {}
        for i in sorted(self.colours):  # each person's pixels row by row, left to right, as MakeRow walks them
            groups.setdefault((i % width) // part if part else 0, []).append(i)
        self.cells = []                  # (pixels, lo, hi, counted, frames) of each person with skin
        for pixels in groups.values():
            solid = [i for i in pixels if self.counted(i)] or pixels
            ordered = sorted(self.light[self.colours[i]] for i in solid)
            per_frame: dict[int, int] = {}
            for i in solid:
                f = (i % width) // cell if width and cell else 0
                per_frame[f] = per_frame.get(f, 0) + 1
            weight: dict[bytes, float] = {}
            for i in solid:          # every frame counts alike: a pixel weighs 1 / its frame's counted pixels
                f = (i % width) // cell if width and cell else 0
                weight[self.colours[i]] = weight.get(self.colours[i], 0.0) + 1.0 / max(per_frame[f], FRAME_FULL)
            counted = [(self.light[rgb], w) for rgb, w in
                       sorted(weight.items(),
                              key=lambda kv: (self.light[kv[0]], kv[0][0] | kv[0][1] << 8 | kv[0][2] << 16))]
            self.cells.append((pixels, percentile(ordered, PERCENTILES[0]), percentile(ordered, PERCENTILES[2]),
                               counted, sum(min(n, FRAME_FULL) for n in per_frame.values())))
        # the lips of each cell of a head sheet, piece by piece: (person, the piece's pixels and their colours, the
        # cheek round it, its OKLab median on the art)
        self.mouths = []
        if lips and width and cell:
            height = len(data) // 4 // width
            marked = set(self.colours) - self.outline
            for person, (pixels, *_rest) in enumerate(self.cells):
                skin = [i for i in pixels if i not in self.outline]
                solid_set = {i for i in skin if self.weights.get(i, 255) >= SOLID_SHARE} or set(skin)
                heads: dict[int, list[int]] = {}
                for i in skin:
                    heads.setdefault((i % width) // cell, []).append(i)
                for f, head in sorted(heads.items()):
                    if sum(1 for i in head if i in solid_set) < HEAD_MIN:
                        continue
                    x0, x1 = f * cell, min((f + 1) * cell, width)
                    mouth = lip_pixels(data, width, height, x0, x1, head, marked)
                    gone = set(mouth)
                    for piece in pieces(mouth, width):
                        ring = set()
                        for i in piece:
                            y, x = divmod(i, width)
                            for yy in range(max(y - LIP_RING, 0), min(y + LIP_RING + 1, height)):
                                for xx in range(max(x - LIP_RING, x0), min(x + LIP_RING + 1, x1)):
                                    j = yy * width + xx
                                    if j in marked and j not in gone:
                                        ring.add(j)
                        if not ring:
                            continue
                        art = [oklab(self.colours[j]) for j in ring]
                        cheek = tuple(median([v[k] for v in art]) for k in range(3))
                        self.mouths.append((person, [(i, bytes(data[4 * i:4 * i + 3])) for i in piece], sorted(ring),
                                            cheek))

    def counted(self, i: int) -> bool:
        """Pixel i counts in its person's percentiles and middle (vf1skin.cpp Counted): wholly or mostly skin
        (SOLID_SHARE), and not the skin's outline (MASK_OUTLINE)."""
        return self.weights.get(i, 255) >= SOLID_SHARE and i not in self.outline

    def toned(self, tone: int) -> dict:
        """{pixel number: (r, g, b)} of every skin pixel in tone `tone` (1..10)."""
        row = TONE_TABLE[tone - 1]
        out = {}
        middles = []
        for pixels, lo, hi, counted, frames in self.cells:
            mid = middle(counted, lo, hi, row, frames)
            middles.append((mid, lo, hi))
            made = {}
            for i in pixels:
                rgb = self.colours[i]
                if rgb not in made:
                    made[rgb] = shade(self.light[rgb] - mid, row, mid - lo, hi - mid)
                part = self.weights.get(i, 255)
                out[i] = made[rgb] if part >= 255 else blend(made[rgb], rgb, part)
        for person, piece, ring, cheek in self.mouths:      # the lips, after the cheek round them is toned
            mid, lo, hi = middles[person]
            done = [oklab(out[j]) for j in ring]
            toned = tuple(median([v[k] for v in done]) for k in range(3))
            for (i, _rgb), made in zip(piece, lip_piece([rgb for _i, rgb in piece], mid, cheek, toned, row, mid - lo,
                                                        hi - mid)):
                out[i] = made
        return out


def recolour_band(data: bytes, members, tone: int, weights=None, width: int = 0, cell: int = 0,
                  people: int = 1, lips: bool = False, outline=()) -> dict:
    """{pixel number: (r, g, b)} for the skin pixels `members` (pixel numbers into RGBA `data`, one picture, or a row
    of cells `width` pixels wide with cells `cell` pixels wide and `people` people side by side) in tone `tone`
    (1..10), as vf1skin.dll tones them (`weights`, `lips`, `outline`: as Band's; with `lips` a head's lip pixels
    too)."""
    return Band(data, members, weights, width, cell, people, lips, outline).toned(tone)


# ---- the masks the patcher ships -------------------------------------------------------------------------------------

_BITS_TO_BYTES = [bytes(255 if v >> (7 - k) & 1 else 0 for k in range(8)) for v in range(256)]


def read_mask(data: bytes) -> tuple[int, int, list[bytes]]:
    """(width, height, rows: one byte a pixel, 0 not skin .. 255 wholly skin, MASK_OUTLINE the skin's outline) of a
    shipped mask picture: an 8-bit greyscale one (since 2026-12-13) or a 1-bit black and white one (every skin pixel
    255, no outline); the format is the PNG's bit depth."""
    if data[:8] != pi.PNG_MAGIC or data[12:16] != b"IHDR":
        raise pi.PictureError("a skin mask is not a PNG picture")
    w, h = struct.unpack(">II", data[16:24])
    depth = data[24]
    if depth not in (1, 8) or data[25:29] != bytes([0, 0, 0, 0]):
        raise pi.PictureError("a skin mask is not a greyscale picture the patcher made")
    pos, idat = 8, b""
    while pos + 8 <= len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        if data[pos + 4:pos + 8] == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = (w * depth + 7) // 8
    if len(raw) != h * (stride + 1) or any(raw[y * (stride + 1)] for y in range(h)):
        raise pi.PictureError("a skin mask is not one the patcher made")
    rows = [bytes(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)]) for y in range(h)]
    if depth == 1:
        rows = [b"".join(_BITS_TO_BYTES[v] for v in r)[:w] for r in rows]
    return w, h, rows


def mask_info() -> dict[str, dict]:
    """masks.json: each sheet's size and the SHA-256 of the vanilla file its mask was made from."""
    data = json.loads((MASKS / "masks.json").read_text(encoding="utf-8"))
    return {m["sheet"]: m for m in data["masks"]}


def band_of(sheet: pi.Image, mask_rows: list[bytes], top: int, height: int, columns: int, people: int,
            left: int = 0, width: int | None = None, lips: bool = False) -> tuple[pi.Image, Band]:
    """Rows top..top+height of `sheet` (one row of cells; `columns` cells across the sheet, COLUMNS) and their skin,
    each of its `people` people (PEOPLE_ACROSS) shaded on their own skin; or only its columns left..left+width, a
    whole person's cells (then `people` is 1).  `lips`: a head sheet's (LIP_SHEETS), its lips toned too."""
    w = sheet.width - left if width is None else width
    band = sheet.sub(left, top, w, height)
    members, weights, outline = [], {}, []
    for y in range(height):
        values = mask_rows[top + y]
        for x in range(w):
            if values[left + x]:
                i = y * w + x
                part = share(values[left + x], band.data[4 * i + 3])
                if part:
                    members.append(i)
                    if part < 255:
                        weights[i] = part
                    if values[left + x] == MASK_OUTLINE:
                        outline.append(i)
    return band, Band(band.data, members, weights, w, sheet.width // columns, people, lips, outline)


def tone_band(band: pi.Image, skin: Band, tone: int) -> pi.Image:
    """A copy of `band` with its skin in `tone`, everything else (and all alpha) as it is."""
    out = band.copy()
    for i, rgb in skin.toned(tone).items():
        out.data[4 * i:4 * i + 3] = bytes(rgb)
    return out


def toned_band(sheet: pi.Image, mask_rows: list[bytes], top: int, height: int, tone: int, columns: int,
               people: int, lips: bool = False) -> pi.Image:
    """Rows top..top+height of `sheet` (one row of cells, `columns` cells across, `people` people side by side) with
    the skin in `tone` (and with `lips`, a head sheet's, its lips), everything else as it is: vf1skin.dll's copy of
    that row."""
    return tone_band(*band_of(sheet, mask_rows, top, height, columns, people, lips=lips), tone)


# ---- the preview ----------------------------------------------------------------------------------------------------

PREVIEW_PEOPLE = ((True, 7, 12), (False, 7, 12))     # (female, head picture, outfit picture): a woman, then a man
PREVIEW_AGE = 600                                   # 30 years: a grown-up, drawn at full size
PREVIEW_GAP = 6


class PreviewError(pi.PictureError):
    """The preview cannot be drawn, in words for the player."""


def preview(folder: Path) -> pi.Image:
    """A woman (top row) and a man (bottom row), standing and facing you as in Change Appearance's picture, in tones
    S1..S10 from left to right, drawn from the game folder's own pictures with the shipped masks."""
    import vf1_people_pictures as pp
    art = pp.Art(folder, "game")
    problem = art.problem()
    if problem:
        raise PreviewError(problem)
    info = mask_info()
    masks: dict[str, list[bytes]] = {}

    def mask(name: str) -> list[bytes]:
        if name not in masks:
            entry = info.get(name)
            path = art.path(name)
            if entry is None or path is None:
                raise PreviewError(f"Images\\{name} has no skin mask.")
            if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sheet_sha256"]:
                raise PreviewError(f"Images\\{name} is not the game's own picture, so Skin Tones draws it as it is "
                                   "and there is no preview.")
            w, h, rows = read_mask((MASKS / name).read_bytes())
            if (w, h) != (entry["width"], entry["height"]):
                raise PreviewError(f"The skin mask for Images\\{name} does not fit it.")
            masks[name] = rows
        return masks[name]

    pictures: list[list[pi.Image]] = []
    for female, head, body in PREVIEW_PEOPLE:
        person = pp.Person(female=female, age=PREVIEW_AGE, head=head, body=body)
        view = pp.HouseView(pose=pp.STANDING_POSE, head_turn=pp.FRONT_HEAD, shadow=False)
        plan = pp.house_plan(art, person, view)
        # each person is shaded on their own skin (all their frames), as in the game: only that person is needed
        bands = []
        for call in plan:
            sheet = art.image(call.file)
            person = sheet.width // PEOPLE_ACROSS[call.file]
            left = call.rect[0] // person * person
            bands.append((left, *band_of(sheet, mask(call.file), call.rect[1], call.rect[3] - call.rect[1],
                                         COLUMNS[call.file], 1, left, min(person, sheet.width - left),
                                         call.file in LIP_SHEETS)))
        row_pictures = []
        for tone in range(1, tones.TONE_COUNT + 1):
            drawn = []
            for call, (cut, band, skin) in zip(plan, bands):
                x0, y0, x1, y1 = call.rect
                drawn.append((call, pi.game_layer(tone_band(band, skin, tone), (x0 - cut, 0, x1 - cut, y1 - y0),
                                                  call.scale, call.alpha)))
            left = min(c.x for c, _p in drawn)
            top = min(c.y for c, _p in drawn)
            right = max(c.x + p.width for c, p in drawn)
            bottom = max(c.y + p.height for c, p in drawn)
            canvas = pi.Image(right - left, bottom - top)
            for call, piece in drawn:
                canvas.draw(piece, call.x - left, call.y - top)
            row_pictures.append(canvas.cropped(1))
        pictures.append(row_pictures)
    cell_w = max(p.width for row in pictures for p in row)
    cell_h = max(p.height for row in pictures for p in row)
    out = pi.Image(tones.TONE_COUNT * (cell_w + PREVIEW_GAP) - PREVIEW_GAP,
                   len(pictures) * (cell_h + PREVIEW_GAP) - PREVIEW_GAP)
    for r, row in enumerate(pictures):
        for k, p in enumerate(row):
            out.draw(p, k * (cell_w + PREVIEW_GAP) + (cell_w - p.width) // 2,
                     r * (cell_h + PREVIEW_GAP) + (cell_h - p.height))
    return out
