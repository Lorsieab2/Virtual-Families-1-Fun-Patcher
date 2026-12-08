"""The release gate's eye fix (2026-12-07): every head's whole eye comes out of the skin mark.

Ported from the Virtual Villagers patcher's scripts/skin_gate_eyes_2026_12_07.py (VF1 and VF2, the same file in both
patchers): the rules and numbers are VV's; it runs on every Virtual Families head sheet (heads00/10, bigheads00/10)
and writes the shipped mask (skin_vf_marks.write_mask).  Without --write nothing is written: it only reports.

The owner, 2026-12-05: "Check all the heads and bodies for the release".  The numeric audit of every VV1-VV5 head
sheet found eyes toned as skin: a brown iris and the gray shading of an eye white were marked, so in Ebony an eye
read as a white ring or crescent round a dark blob.  The rule (VV's docs/skin-tones/tone-rules-2026-12-04.md) keeps
eyes, brows, lips and hair untoned.  skin_anatomy.eye_whites needs the white to touch the pupil itself; a brown
iris often lies between them, so those eyes were missed.

Per head frame, per compact round pupil (skin_anatomy's own pupil rule):
  - its iris: the pixels round it (IRIS_R, IRIS_R_BIG) darker than the face by IRIS_DARK, or blue, green or purple;
  - the eye sits in the face: at least RING_SHARE of the ring round the iris is marked skin or near-white
    (a dark spot in hair or on cloth is no eye);
  - its white: a near-white piece of an eye white's size touching the iris on the pupil's own rows, and within
    WHITE_REACH (WHITE_REACH_BIG) pixels of it; a pupil with no white beside it is no eye;
  - BigHeads only: one round of the white's hueless gray shading (chroma under PALE_C and half the face's, L at
    least PALE_L);
  - what that closes round, near the pupil.
Lit cream skin next to an eye is skin (owner, 2026-12-04) and stays.  The cells the owner ruled on by hand
(skin_audit_fixes_2026_12_06.CELL_EDITS 'tone') are skipped.

Only mark pixels come out; nothing is added.  The mask is written whole and pinned again in masks.json.

    python skin_gate_eyes_2026_12_07.py --images "<vanilla game>/Images" [--marks <masks folder>] [--write]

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
import skin_vf_marks as M  # noqa: E402

S = M
N8 = np.ones((3, 3), bool)
TONES = 10
IRIS_R, IRIS_R_BIG = 1, 2
IRIS_DARK = 0.20
WHITE_REACH, WHITE_REACH_BIG = 2, 4
RING_SHARE = 0.6
PALE_C, PALE_L = 0.03, 0.55
# the owner's hand-ruled cells, (game, sheet, row, frame): none in this game yet (VV's: VV2 man 5's white forehead
# patch is skin, (2, "male_heads", 5, 4) and (2, "male_heads", 5, 5))
SKIP: set = set()


class _Art:
    """VV's art.spec_named / art.sheets_of on this game's sheets (the game argument is ignored)."""

    @staticmethod
    def spec_named(game, name):
        return M.spec_named(name)

    @staticmethod
    def sheets_of(game=None):
        return M.sheets_of()


art = _Art()


def eye_zone(lc, op, big, m):
    """The whole eye (pupil, iris, white, the white's shading) of one head frame."""
    L, C, H = SA.oklch(lc)
    side = SA.BIG_PUPIL_SIDE if big else SA.PUPIL_SIDE
    colorful = (C >= SA.EYE_IRIS_C) & ((H <= -40) | (H >= 110))
    core = SA._round_blobs(op & ((L < SA.EYE_DARK) | (colorful & (L < SA.EYE_L))), side)
    zone = np.zeros_like(op)
    if not core.any():
        return zone
    face = m & op & (L >= 0.3)
    medL = float(np.median(L[face])) if face.any() else 0.8
    medC = float(np.median(C[face])) if face.any() else 0.06
    near_white = op & (L >= SA.EYE_L) & (C < SA.EYE_C)
    wl, nw = ndimage.label(near_white, N8)
    wsize = np.bincount(wl.ravel(), minlength=nw + 1)
    lo, hi = (SA.BIG_WHITE_MIN, SA.BIG_WHITE_MAX) if big else (SA.WHITE_MIN, SA.WHITE_MAX)
    pale = op & (C < min(PALE_C, 0.5 * medC)) & (L >= PALE_L)
    irisish = op & ((L < medL - IRIS_DARK) | colorful) & ~near_white
    up = SA.EYE_BOX_UP_BIG if big else SA.EYE_BOX_UP
    iris_r = IRIS_R_BIG if big else IRIS_R
    reach = WHITE_REACH_BIG if big else WHITE_REACH
    lab_, _ = ndimage.label(core, N8)
    for i, sl in enumerate(ndimage.find_objects(lab_), 1):
        pup = lab_ == i
        iris = pup.copy()
        for _ in range(iris_r):
            iris |= ndimage.binary_dilation(iris, N8) & irisish
        ring = ndimage.binary_dilation(iris, N8, iterations=reach) & ~ndimage.binary_dilation(iris, N8)
        if ring.sum() and ((m | near_white) & ring).sum() < RING_SHARE * ring.sum():
            continue
        rows = np.nonzero(iris.any(1))[0]
        r0, r1 = rows.min(), rows.max()
        touch = ndimage.binary_dilation(iris, SA.SIDE) & near_white
        touch[:r0] = False
        touch[r1 + 1:] = False
        ids = [j for j in np.unique(wl[touch]) if j and lo <= wsize[j] <= hi]
        if not ids:
            continue
        w = sl[1].stop - sl[1].start
        cols = np.nonzero(iris.any(0))[0]
        half = int(np.ceil(SA.EYE_BOX_W * max(w, cols.max() - cols.min() + 1, 2) / 2))
        cx = (cols.min() + cols.max()) // 2
        box = np.zeros_like(op)
        box[max(0, r0 - up):r1 + up + 1, max(0, cx - half):cx + half + 1] = True
        e = (iris | (np.isin(wl, ids) & ndimage.binary_dilation(iris, N8, iterations=reach))) & box
        if big:
            e |= ndimage.binary_dilation(e, N8) & pale & box
        k = 2 if big else 1
        closed = ndimage.binary_closing(np.pad(e, k + 1), N8, iterations=k)[k + 1:-(k + 1), k + 1:-(k + 1)]
        closed = ndimage.binary_fill_holes(closed | e) & box & op
        zone |= e | (closed & ndimage.binary_dilation(pup, N8, iterations=iris_r + 1))
    return zone


def stock(game, stem):
    return M.stock(stem)


def fix_sheet(game, stem, marks):
    """The sheet's new mark and the pixels taken out."""
    a = stock(game, stem)
    op = a[..., 3] > 0
    m = (M.read_mask(stem, marks) > 0) & op
    cw, ch = art.spec_named(game, f"{stem}.png")["cell"]
    lc = S.lab(a)
    take = np.zeros_like(m)
    for y in range(0, a.shape[0] - ch + 1, ch):
        for x in range(0, a.shape[1] - cw + 1, cw):
            if (game, stem, y // ch, x // cw) in SKIP:
                continue
            s = (slice(y, y + ch), slice(x, x + cw))
            take[s] = eye_zone(lc[s], op[s], art.spec_named(game, stem)["big"], m[s]) & m[s]
    return m & ~take, a[..., 3], take


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    p.add_argument("--write", action="store_true", help="write the marks and pin them")
    args = p.parse_args(argv)
    M.IMAGES, M.MARKS = args.images, args.marks
    for spec in art.sheets_of():
        if spec["kind"] != "heads":
            continue
        stem = spec["stem"]
        new, A, take = fix_sheet(M.GAME, stem, args.marks)
        print(f"{M.GAME} {stem}: {int(take.sum())} eye pixels out", flush=True)
        if args.write and take.any():
            M.write_mask(stem, M.full_marks(new, A), args.marks)


if __name__ == "__main__":
    main()
