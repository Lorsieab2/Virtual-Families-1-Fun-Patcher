"""The release gate's lips and brows fix (2026-12-07): toned lips and brows come out of every head mark.

Ported from the Virtual Villagers patcher's scripts/skin_gate_lips_brows_2026_12_07.py (VF1 and VF2, the same file in both
patchers): the rules and numbers are VV's; it runs on every Virtual Families head sheet (heads00/10, bigheads00/10)
and writes the shipped mask (skin_vf_marks.write_mask).  Without --write nothing is written: it only reports.

The owner, 2026-12-05: "Check all the heads and bodies for the release".  Eyes, brows, lips and hair stay untoned
(the tone rules of 2026-12-04).  The gate's numeric audit found lips toned as skin on many heads (a BigHeads man's
pink mouth went dark brown in Ebony) and brows toned on some BigHeads (VV5 rows 3, 16, 24).

Per head frame, against the frame's own skin middle (the median OKLab color of its marked, solid skin):
  lips   a marked pixel pinker than the skin (a up by LIP_A, b down by LIP_B, or a up by twice LIP_A), red to pink
         (hue LIP_HUE), colorful (chroma at least LIP_C) and darker than the skin by LIP_DARK, below the eye
         whites and between their outer edges (LIP_SIDE more); then the lip's own pinker pixels joined to it
         (one round, darker by LIP_DARK_JOIN).  A frame with no eye white found is left alone;
  brows  a marked pixel inside the mark, darker than the skin by BROW_DARK, in the band above the eye whites
         (BROW_BAND rows, as wide as the eyes and 3 pixels more); then the brow's dark pixels joined to it (one
         round, darker by BROW_DARK_JOIN);
  paint  a marked pixel of a hue no skin has (green, blue or purple face paint: "Face paint, beads, headbands,
         eyes keep their colour", outfit-and-head-descriptions.md).
A cheek's blush is lighter than LIP_DARK and stays skin; a highlight is never dark and stays skin.  The owner's
hand-ruled cells (as skin_gate_eyes_2026_12_07.SKIP) are skipped.

Only mark pixels come out; nothing is added.  The mask is written whole and pinned again in masks.json.

    python skin_gate_lips_brows_2026_12_07.py --images "<vanilla game>/Images" [--marks <masks folder>] [--write]

See docs/skin-tones/vv-tools.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_anatomy as SA  # noqa: E402
import skin_gate_eyes_2026_12_07 as E  # noqa: E402
M = E.M

N8 = np.ones((3, 3), bool)
LIP_A, LIP_B, LIP_C = 0.04, 0.03, 0.08
LIP_HUE = (-60, 35)
LIP_DARK, LIP_DARK_JOIN = 0.10, 0.05
LIP_SIDE = 2            # the mouth lies between the eyes' outer edges (and this many pixels more); a blush outside
BROW_DARK, BROW_DARK_JOIN = 0.25, 0.15
BROW_BAND, BROW_BAND_BIG = 6, 14
PAINT_C, PAINT_HUE = 0.05, (-40, 110)   # a hue no skin has (as the head sweep's "odd hue")


def lips_and_brows(lc, op, big, m, solid):
    """The toned lips and brows of one head frame (pixels of m)."""
    face = m & solid & (lc[..., 0] >= 0.22)
    inner = face & ndimage.binary_erosion(m, N8)
    pick = inner if inner.sum() >= 15 else face
    out = np.zeros_like(m)
    if pick.sum() < 8:
        return paint(lc, m)
    med = np.median(lc[pick], 0)
    L = lc[..., 0]
    C = np.hypot(lc[..., 1], lc[..., 2])
    H = np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))
    da = lc[..., 1] - med[1]
    db = med[2] - lc[..., 2]
    pinker = (da >= LIP_A) & ((db >= LIP_B) | (da >= 2 * LIP_A)) & (H > LIP_HUE[0]) & (H < LIP_HUE[1])
    ew = SA.eye_whites(lc, op, big)
    if not ew.any():                       # a brown iris between the pupil and the white: the eye fix's own eyes
        ew = E.eye_zone(lc, op, big, m)
    if not ew.any():                       # no eyes found: nothing to measure the face by
        return paint(lc, m)
    ey, ex = np.nonzero(ew)
    below = np.zeros_like(m)               # the mouth: under the eyes, between their outer edges
    below[ey.max() + 2:, max(0, ex.min() - LIP_SIDE):ex.max() + LIP_SIDE + 1] = True
    lips = m & pinker & (C >= LIP_C) & (L < med[0] - LIP_DARK) & below
    if lips.any():
        lips |= ndimage.binary_dilation(lips, N8) & m & pinker & (L < med[0] - LIP_DARK_JOIN) & below
    out |= lips
    band = np.zeros_like(m)
    band[max(0, ey.min() - (BROW_BAND_BIG if big else BROW_BAND)):ey.min(), max(0, ex.min() - 3):ex.max() + 4] = True
    brows = m & band & ndimage.binary_erosion(m, N8) & (L < med[0] - BROW_DARK)
    if brows.any():
        brows |= ndimage.binary_dilation(brows, N8) & m & band & (L < med[0] - BROW_DARK_JOIN)
    return out | brows | paint(lc, m)


def paint(lc, m):
    """Face paint (and anything else) of a hue no skin has, toned as skin: green, blue or purple."""
    C = np.hypot(lc[..., 1], lc[..., 2])
    H = np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))
    return m & (C >= PAINT_C) & ((H <= PAINT_HUE[0]) | (H >= PAINT_HUE[1]))


def fix_sheet(game, stem, marks):
    a = E.stock(game, stem)
    op = a[..., 3] > 0
    solid = a[..., 3] == 255
    m = (M.read_mask(stem, marks) > 0) & op
    cw, ch = E.art.spec_named(game, f"{stem}.png")["cell"]
    lc = E.S.lab(a)
    take = np.zeros_like(m)
    for y in range(0, a.shape[0] - ch + 1, ch):
        for x in range(0, a.shape[1] - cw + 1, cw):
            if (game, stem, y // ch, x // cw) in E.SKIP:
                continue
            s = (slice(y, y + ch), slice(x, x + cw))
            take[s] = lips_and_brows(lc[s], op[s], E.art.spec_named(game, stem)["big"], m[s], solid[s])
    return m & ~take, a[..., 3], take


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    p.add_argument("--write", action="store_true", help="write the marks and pin them")
    args = p.parse_args(argv)
    M.IMAGES, M.MARKS = args.images, args.marks
    for spec in E.art.sheets_of():
        if spec["kind"] != "heads":
            continue
        stem = spec["stem"]
        new, A, take = fix_sheet(M.GAME, stem, args.marks)
        print(f"{M.GAME} {stem}: {int(take.sum())} lip and brow pixels out", flush=True)
        if args.write and take.any():
            M.write_mask(stem, M.full_marks(new, A), args.marks)


if __name__ == "__main__":
    main()
