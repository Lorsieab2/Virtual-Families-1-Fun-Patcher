"""The release gate's cheeks and highlights fix (2026-12-07): blush dots and white highlights on the face are skin,
and go into the head mark.

Ported from the Virtual Villagers patcher's scripts/skin_gate_cheeks_highlights_2026_12_07.py (VF1 and VF2, the same file in both
patchers): the rules and numbers are VV's; it runs on every Virtual Families head sheet (heads00/10, bigheads00/10)
and writes the shipped mask (skin_vf_marks.write_mask).  Without --write nothing is written: it only reports.
SHEETS (the heads the owner showed) is this game's own list: empty until the owner rules on a Virtual Families
head (VV's were VV5 woman 9 and VV3 man 6).  `--scan` lists what the rules find on every row of every head sheet.

The owner, 2026-12-04: only eyes, brows, lips and hair stay untoned; cheeks and highlights are skin.  On 2026-12-07 the
owner looked at two heads in Ebony and said "Fix both":
  - VV5 women's heads00 row 9 (the red-haired girl): the pink blush dot on her cheek, frames 0-3, was left in the
    game's own pink;
  - VV3 men's heads row 6 (the red headband): the white highlight just under the headband and the white specks on his
    cheeks and chin were left white.
The marks never had them: the color rule that drew the first masks took neither a strong pink nor a hueless white.

Per head frame, against the frame's own mark:
  blush      in the side and three-quarter frames (BLUSH_FRAMES), an unmarked dot (at most BLUSH_MAX pixels, with the
             darker red it is drawn with) of a red-to-pink hue (BLUSH_HUE), colorful (BLUSH_C) and light (BLUSH_L),
             with marked skin round at least BLUSH_SKIN of it, low on the face (BLUSH_LOW) and at its front edge
             (BLUSH_EDGE from the clear round the head).  A pink dot with skin all round it (BLUSH_ENCLOSED) is a
             mouth: the same girl's front frames and her look up keep their lips;
  highlight  an unmarked near-white piece (L at least HIGH_L, chroma under HIGH_C) of at most HIGH_MAX pixels with
             marked skin round at least HIGH_SKIN of it, that is no eye: it touches no iris (blue, green or purple)
             and no eye white (skin_anatomy.eye_whites).  The red headband and the hair are never near-white.
Only the heads the owner showed, and the same heads grown old, are fixed (SHEETS); `--scan` lists what the same rules
find on every row of those sheets and the other-sex sheets (SCAN).  The owner's hand-ruled cells (as
skin_gate_eyes_2026_12_07.SKIP) are skipped.

Only mark pixels go in; nothing comes out.  The mask is written whole and pinned again in masks.json.

    python skin_gate_cheeks_highlights_2026_12_07.py --images "<vanilla game>/Images" [--marks <masks folder>] [--scan] [--write]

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
BLUSH_HUE, BLUSH_C, BLUSH_L, BLUSH_MAX = (10, 50), 0.10, 0.60, 6
BLUSH_SKIN, BLUSH_ENCLOSED = 0.5, 0.95
BLUSH_LOW, BLUSH_EDGE = 0.55, 2   # its top this far down the marked face, and this near the clear round the head
BLUSH_FRAMES = (0, 1, 2, 3)    # the side and three-quarter views, where the girl's blush sits at the cheek's edge
HIGH_L, HIGH_C, HIGH_MAX, HIGH_SKIN = 0.85, 0.06, 10, 0.35
# (game, sheet): (what is fixed, the head rows it is fixed on).  The owner showed VV5 female_heads00 row 9 (blush) and
# VV3 male_heads row 6 (highlights); the same heads grown old (female_heads10 row 9, male_heads_old row 6) are the same
# drawing.  The scan of every other row and the other-sex sheets (--scan) found nothing that is clearly the same
# thing: on the other VV5 heads the pink dot low at the face's front edge of a side view is drawn on men's heads too,
# where it is the mouth, and the other VV3 heads' white pieces are mostly eye whites and eye shading.
VV_SHEETS = {
    (5, "female_heads00"): ("blush", (9,)), (5, "female_heads10"): ("blush", (9,)),
    (3, "male_heads"): ("highlight", (6,)), (3, "male_heads_old"): ("highlight", (6,)),
}
SHEETS: dict = {}       # this game's: (game, sheet): (what, rows); none ruled yet
# --scan: every head sheet of this game, both rules
SCAN = [(M.GAME, s["stem"], what) for s in M.sheets_of() if s["kind"] == "heads" for what in ("blush", "highlight")]


def _pieces(cand, m, op, most, skin_share):
    """Each piece of `cand` (8-joined) of at most `most` pixels with marked skin round at least `skin_share` of it:
    (piece, share of marked skin round it)."""
    lab_, n = ndimage.label(cand, N8)
    for i in range(1, n + 1):
        piece = lab_ == i
        if piece.sum() > most:
            continue
        ring = ndimage.binary_dilation(piece, N8) & ~piece
        share = (ring & m).sum() / max(ring.sum(), 1)
        if share >= skin_share:
            yield piece, share


def blush(lc, op, m):
    """The blush dots of one head frame (pixels not in m)."""
    L, C, H = SA.oklch(lc)
    red = op & ~m & (C >= BLUSH_C) & (H > BLUSH_HUE[0]) & (H < BLUSH_HUE[1])
    cand = red & (L >= BLUSH_L)
    red_lab, _ = ndimage.label(red, N8)
    out = np.zeros_like(m)
    for piece, _share in _pieces(cand, m, op, BLUSH_MAX, BLUSH_SKIN):
        # the dot with the darker red it is drawn with (a mouth's lips): skin all round that is a mouth
        whole = np.isin(red_lab, np.unique(red_lab[piece]))
        if whole.sum() > BLUSH_MAX:
            continue
        ring = ndimage.binary_dilation(whole, N8) & ~whole
        if (ring & m).sum() >= BLUSH_ENCLOSED * ring.sum():
            continue
        # the girl's dot: low on the face (not makeup by the eye) and at the face's front edge
        rows = np.nonzero(m.any(1))[0]
        low = (np.nonzero(piece.any(1))[0].min() - rows.min()) / max(rows.max() - rows.min(), 1)
        edge = (ndimage.binary_dilation(piece, N8, iterations=BLUSH_EDGE) & ~op).any()
        if low >= BLUSH_LOW and edge:
            out |= piece
    return out


def highlights(lc, op, m, big):
    """The white highlights of one head frame (pixels not in m)."""
    L, C, H = SA.oklch(lc)
    cand = op & ~m & (L >= HIGH_L) & (C < HIGH_C)
    # an eye white touches its iris: the man's blue (any blue, green or purple iris, as skin_anatomy's)
    iris = op & (C >= SA.EYE_IRIS_C) & ((H <= -40) | (H >= 110)) & (L < SA.EYE_L)
    eyes = ndimage.binary_dilation(iris, N8) | SA.eye_whites(lc, op, big)
    out = np.zeros_like(m)
    for piece, _share in _pieces(cand, m, op, HIGH_MAX, HIGH_SKIN):
        if not (piece & eyes).any():
            out |= piece
    return out


def fix_sheet(game, stem, marks, what=None, rows=None):
    """The sheet's new mark and the pixels put in: `what` ("blush" or "highlight") on head `rows` (None: every row);
    by default the sheet's own SHEETS entry."""
    if what is None:
        what, rows = SHEETS[(game, stem)]
    a = E.stock(game, stem)
    op = a[..., 3] > 0
    m = (M.read_mask(stem, marks) > 0) & op
    cw, ch = E.art.spec_named(game, f"{stem}.png")["cell"]
    lc = E.S.lab(a)
    add = np.zeros_like(m)
    for y in range(0, a.shape[0] - ch + 1, ch):
        for x in range(0, a.shape[1] - cw + 1, cw):
            if (game, stem, y // ch, x // cw) in E.SKIP or (rows is not None and y // ch not in rows):
                continue
            s = (slice(y, y + ch), slice(x, x + cw))
            if not m[s].any():
                continue
            if what == "blush" and x // cw in BLUSH_FRAMES:
                add[s] |= blush(lc[s], op[s], m[s])
            if what == "highlight":
                add[s] |= highlights(lc[s], op[s], m[s], E.art.spec_named(game, stem)["big"])
    return m | add, a[..., 3], add


def cells(add, game, stem):
    """{(row, frame): pixels put in} of a sheet."""
    cw, ch = E.art.spec_named(game, f"{stem}.png")["cell"]
    out = {}
    for y, x in zip(*np.nonzero(add)):
        k = (int(y // ch), int(x // cw))
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    p.add_argument("--write", action="store_true", help="write the marks and pin them")
    p.add_argument("--scan", action="store_true", help="only list what the rules find on every row of SCAN's sheets")
    args = p.parse_args(argv)
    M.IMAGES, M.MARKS = args.images, args.marks
    if args.scan:
        for game, stem, what in SCAN:
            _new, _A, add = fix_sheet(game, stem, args.marks, what)
            print(f"{game} {stem} ({what}): {cells(add, game, stem)}")
        return
    if not SHEETS:
        print(f"{M.GAME}: no heads ruled on (SHEETS is empty); nothing to fix (--scan lists what the rules find)")
    for (game, stem), (what, _rows) in SHEETS.items():
        new, A, add = fix_sheet(game, stem, args.marks)
        print(f"{game} {stem}: {int(add.sum())} {what} pixels in", flush=True)
        for (row, frame), n in cells(add, game, stem).items():
            print(f"    row {row} frame {frame}: {n}")
        if args.write and add.any():
            M.write_mask(stem, M.full_marks(new, A), args.marks)


if __name__ == "__main__":
    main()
