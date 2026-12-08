"""Bodies: whole skin in every tone, and the light specks left out of the marks put in.

Ported from the Virtual Villagers patcher's scripts/skin_body_sweep.py (VF1 and VF2, the same file in both
patchers): the rules and numbers are VV's, run on every Virtual Families sheet the patcher tones (skin_vf_marks).
Here every body, action, sitting, portrait and carrying sheet (and VF2's Holiday outfits, when their art is found)
gets causes 1 and 3 below, as VV2-VV5 did.  Cause 2 (VV1's row-by-row sweep) runs only on the sheets listed in
BODY_SHEETS, with this game's own SKIN_LIKE_CLOTH, TWIN and HAND: all empty until the owner rules on a Virtual
Families outfit (VV's lists are kept as VV_* for reference).

VV's text follows.

The owner, 2026-12-04, reviewing the VV1 outfits one by one (verbatim): "The hand in the actions row is uncolored",
"Small bright pixel bottom row", "Arm uncolored 3rd to last walk framw", "Some bright pixels on the arms and bottom
of feet", "R elbow uncolored in walking", "R shoulder uncolored in sitting frame", "Arm holes uncolored", "Midriff
when bending down uncolored", "Tiny light pixel when sitting down", "Midriffs on bottom row", "Light pixels bottom
row".

Two causes, as on the heads:

1. Part shares.  Some body pixels marked as skin had a tone layer's alpha below the sprite's own, so the game's
   own light color showed through as a bright speck in a dark tone.  Every marked pixel of every VV1-VV5 body,
   action and carrying sheet is now whole skin in every tone (`full_marks`).
2. Skin left out of the mark (VV1 bodies and actions).  One frame at a time, from the marked skin:
   - inside the skin (a hole of the mark): a pixel that is not dark, not an odd hue (blue, green, purple), and
     more like the row's skin than its cloth is skin;
   - the outline: an unmarked pixel beside the skin that is more like the row's skin than its cloth (OKLab), and
     within SKIN_FAR of the skin, is skin.  The cloth is the row's unmarked pixels at least CLOTH_AWAY pixels
     from the skin.  A soft (part-clear) edge needs only to be within SOFT_RATIO.
   - a light speck (at least as light as the skin's middle) with SPECK_AROUND of its 8 neighbors skin is skin;
   - islands: skin cut off from the mark by cloth (a forearm below a cuff, a midriff between top and skirt), an
     unmarked patch of the skin's own colors that touches the background or lies within ISLAND_REACH of the mark.
   Dark pixels (outlines, black bands and markings) and odd hues are never added.  Some of a row's "cloth" is
   skin left out of the mark, so the cloth palette drops the skin's own colors -- except for the outfits whose
   cloth the owner's descriptions give a skin-like, tan, yellow or white color (SKIN_LIKE_CLOTH): there the test
   keeps the whole cloth and no island is added.  Woman 5 is woman 4's sprite in a yellow-pink kimono (TWIN):
   where woman 4 has no skin is woman 5's cloth.
   Then the owner's own items that the sweep cannot reach are put in by hand: HAND, (sheet, row, frame) -> seed
   pixels in the cell; the region of the skin's hue and chroma joined to each seed is added.
3. Light specks left out of the VV2-VV5 bodies, actions and carrying sheets (`specks`): an unmarked pixel of a skin
   hue, about as light as the skin or lighter, not near-white, with SPECK_AROUND of its 8 neighbors skin, is skin.  Nothing else is grown
   there: those marks were drawn from the owner's descriptions row by row, and only the specks inside them were
   left (the audit, scripts/skin_marks_audit.py).

    python skin_body_sweep.py --images "<vanilla game>/Images" [--marks <masks folder>] [--only <sheet> ...] [--write]

Without --write it only reports.  See docs/skin-tones/vv-tools.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_vf_marks as M  # noqa: E402

S = M
N4 = ndimage.generate_binary_structure(2, 1)
N8 = np.ones((3, 3), bool)
CELL = (91, 91)                 # the sheet being swept (VV1's bodies were 40 x 65); main sets it per sheet
TONES = M.TONES
DARK, DARK_MAX = 0.30, 0.45     # dark: L under the skin's middle less DARK, and under DARK_MAX
CLOTH_AWAY = 2                  # the cloth palette: unmarked pixels at least this far from the skin
SKIN_FAR = 0.10                 # an outline pixel is no further than this (OKLab) from the skin
HOLE_NEAR = 0.07                # a hole pixel is no further than this from the skin
SOFT_RATIO = 1.3
STEPS = 12
ISLAND_NEAR = 0.04              # an island pixel has the skin's own colors (OKLab)
ISLAND_MIN = 1                  # an island of at least this many pixels
ISLAND_REACH = 6                # an island inside the outline lies within this many pixels of the marked skin
SPECK_AROUND = 6                # a light speck with this many of its 8 neighbors skin is skin
SPECK_STEPS = 3                 # VV2-VV5: rounds of the speck rule
SPECK_SHADE = 0.10              # ... for a speck no darker than the frame's skin middle less this (a thin dark
                                # line inside the skin, a tattoo or a strap's edge, stays out)
WHITE_L, WHITE_C = 0.80, 0.05   # near-white (eye whites, white cloth): never added as a speck
HUE_SLACK = 15                 # by hand: degrees beyond the marked skin's hues
HAND_CHROMA = 0.05              # by hand: at least this colorful (white and gray cloth is not skin)
# VV1 outfits whose cloth has a skin-like color, tan, yellow or white (docs/skin-tones/outfit-and-head-descriptions.md):
# there the skin is only grown by the strict skin-against-cloth test, and no island is added.
VV_SKIN_LIKE_CLOTH = {("male", 0), ("male", 5), ("male", 8), ("male", 9), ("male", 12), ("male", 13), ("male", 15),
                   ("male", 17), ("male", 18), ("male", 19), ("female", 1), ("female", 2), ("female", 5),
                   ("female", 12), ("female", 16), ("female", 17), ("female", 18), ("female", 19)}
# Outfits drawn from the same sprite as another in other colors (the descriptions: "woman 5: same as woman 4 but a
# yellow-pink kimono"): the twin's swept skin tells this outfit's cloth from its skin.
VV_TWIN = {("female", 5): 4}
VV_BODY_SHEETS = {"vv1": ("female_bodies00", "female_bodies10", "female_bodies01", "female_bodies11",
                       "female_actions00", "female_actions01", "male_bodies00", "male_bodies10",
                       "male_bodies01", "male_bodies11", "male_actions00", "male_actions01")}
# (sheet, row in the sheet, frame) -> seed pixels (y, x) in the cell, for the owner's items the sweep cannot
# reach from the marked skin.  Filled in from the review pictures.
VV_HAND: dict[tuple[str, int, int], list[tuple[int, int]]] = {
    # woman 2, "The hand in the actions row is uncolored": the hands below the white sleeves
    ("female_actions00", 2, 2): [(39, 13)],
    ("female_actions00", 2, 3): [(30, 13)],
    ("female_actions00", 2, 5): [(24, 25)],
    ("female_actions00", 2, 7): [(24, 25)],
    # man 19, actions row: the raised hands
    ("male_actions01", 9, 2): [(6, 4), (6, 37)],
    ("male_actions01", 9, 3): [(5, 35)],
}
# this game's own (game, sheet) lists, as VV's above: none yet
SKIN_LIKE_CLOTH: set = set()
TWIN: dict = {}
BODY_SHEETS: dict = {}
HAND: dict[tuple[str, int, int], list[tuple[int, int]]] = {}


def _hue_ok(lab):
    c = np.hypot(lab[..., 1], lab[..., 2])
    h = np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))
    return (c < 0.035) | ((h > -40) & (h < 110))


def sweep_frame(lc, op, full, m, skin, cloth):
    """Add the skin left out of one frame (m changed in place).  Returns pixels added."""
    if (m & full).sum() < 4:
        return 0
    lm = float(np.median(lc[m & full][:, 0]))
    lum = lc[..., 0]
    dark = op & (lum < min(lm - DARK, DARK_MAX))
    feature = (dark | (op & ~_hue_ok(lc))) & ~m
    before = m.copy()
    for _ in range(STEPS):
        grown = m.copy()
        holes = ndimage.binary_fill_holes(m) & ~m & op & ~feature
        cand = holes | (op & ~m & ~feature & ndimage.binary_dilation(m, N4))
        if cand.any():
            yy, xx = np.nonzero(cand)
            c = lc[yy, xx]
            ds = S.dist_to(skin, c)
            dc = S.dist_to(cloth, c)
            ratio = np.where(full[yy, xx], 1.0, SOFT_RATIO)
            near = np.where(holes[yy, xx], HOLE_NEAR, SKIN_FAR)
            ok = (ds < dc * ratio) & (ds <= near)
            m[yy[ok], xx[ok]] = True
        if (m == grown).all():
            break
    # a light speck inside the skin: an unmarked pixel, not dark and not an odd hue, at least as light as the
    # skin's middle, with SPECK_AROUND or more of its 8 neighbors skin
    around = ndimage.convolve(m.astype(int), np.ones((3, 3), int), mode="constant") - m
    speck = op & ~m & ~feature & (around >= SPECK_AROUND) & (lum >= lm)
    m |= speck
    return int((m & ~before).sum())


def palettes(lc_row, full_row, m_row, skin_like=False):
    """(skin, cloth, islands_ok): the row's marked skin and its cloth.  Skin left out of the mark (an arm, a hand,
    a midriff cut off by cloth) sits among the "cloth".  Unless the owner's description gives the outfit cloth
    of a skin-like color (SKIN_LIKE_CLOTH), the "cloth" pixels with the skin's own colors (within ISLAND_NEAR)
    are that skin: they leave the cloth, and skin-colored islands may be added."""
    skin = S.subsample(lc_row[m_row & full_row], 700, 1)
    near = ndimage.binary_dilation(m_row, N8, iterations=CLOTH_AWAY)
    cloth = S.subsample(lc_row[full_row & ~m_row & ~near], 700, 2)
    if not len(cloth) or skin_like:
        return skin, cloth, False
    like = S.dist_to(skin, cloth) <= ISLAND_NEAR
    return skin, cloth[~like] if (~like).any() else cloth, True


def outfit(stem, row):
    """(sex, body number) of a VV1 body or action sheet row: bodies<across><down>, actions0<down>; down 1 is
    bodies 10-19."""
    sex = "female" if stem.startswith("female") else "male"
    return sex, row + 10 * int(stem[-1])


def sweep_row(a, lc, new, row, stem=""):
    cw, ch = CELL
    ys = slice(row * ch, (row + 1) * ch)
    A = a[ys][..., 3]
    op, full, m_row, lc_row = A > 0, A == 255, new[ys], lc[ys]
    if (m_row & full).sum() < 10:
        return 0
    sex, num = outfit(stem, row)
    skin, cloth, islands_ok = palettes(lc_row, full, m_row, (sex, num) in SKIN_LIKE_CLOTH)
    twin = None
    if (sex, num) in TWIN:
        # the same sprite in other colors, one row up in the same sheet and already swept: where the twin has
        # no skin is this outfit's cloth, with no skin left out among it
        t = row - (num - TWIN[(sex, num)])
        twin = new[t * ch:(t + 1) * ch]
        away = ndimage.binary_dilation(m_row | twin, N8, iterations=CLOTH_AWAY)
        cloth = S.subsample(lc_row[full & ~away], 700, 2)
    added = 0
    for col in range(new.shape[1] // cw):
        xs = slice(col * cw, (col + 1) * cw)
        sub = m_row[:, xs]
        if islands_ok:
            added += islands(lc_row[:, xs], op[:, xs], sub, skin, cloth)
        if twin is not None:
            added += from_twin(lc_row[:, xs], op[:, xs], sub, twin[:, xs], skin, cloth)
        added += sweep_frame(lc_row[:, xs], op[:, xs], full[:, xs], sub, skin, cloth)
    return added


def from_twin(lc, op, m, twin, skin, cloth):
    """The twin's skin, where this outfit's pixel is skin by the skin-against-cloth test."""
    yy, xx = np.nonzero(twin & op & ~m)
    if not len(yy):
        return 0
    c = lc[yy, xx]
    ds, dc = S.dist_to(skin, c), S.dist_to(cloth, c)
    ok = (ds < dc) & (ds <= SKIN_FAR)
    m[yy[ok], xx[ok]] = True
    return int(ok.sum())


def islands(lc, op, m, skin, cloth):
    """Skin cut off from the marked skin by cloth (a hand below a sleeve, a midriff between top and skirt): an
    unmarked patch whose every pixel has the skin's own colors (within ISLAND_NEAR) and is nearer the skin than
    the cloth."""
    if not m.any():
        return 0
    cand = op & ~m
    yy, xx = np.nonzero(cand)
    if not len(yy):
        return 0
    c = lc[yy, xx]
    ds, dc = S.dist_to(skin, c), S.dist_to(cloth, c)
    like = np.zeros(op.shape, bool)
    like[yy, xx] = (ds <= ISLAND_NEAR) & (ds < dc)
    lab_, n = ndimage.label(like, N8)
    if not n:
        return 0
    size = np.bincount(lab_.ravel(), minlength=n + 1)
    # an island lies on the body's edge (it touches the background: a hand, a bare midriff seen from the side)
    # or beside the marked skin; a patch inside the cloth (a shaded spot on a yellow sleeve) is cloth
    edge = ndimage.binary_dilation(~op, N8, border_value=1) | ndimage.binary_dilation(m, N8, iterations=ISLAND_REACH)
    touch = np.zeros(n + 1, bool)
    touch[np.unique(lab_[edge & (lab_ > 0)])] = True
    ok = (size >= ISLAND_MIN) & touch
    ok[0] = False
    add = ok[lab_]
    m |= add
    return int(add.sum())


def skin_hued(lc, op, m, full):
    """Pixels with the skin's own hue and chroma (within HUE_SLACK degrees of the marked skin's 5th-95th
    percentile hues, chroma at least HAND_CHROMA) that are not dark."""
    sk = lc[m & full]
    if len(sk) < 10:
        return np.zeros(op.shape, bool)
    h = np.degrees(np.arctan2(sk[:, 2], sk[:, 1]))
    lo, hi = np.percentile(h, 5) - HUE_SLACK, np.percentile(h, 95) + HUE_SLACK
    lm = float(np.median(sk[:, 0]))
    hue = np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))
    c = np.hypot(lc[..., 1], lc[..., 2])
    return op & (hue >= lo) & (hue <= hi) & (c >= HAND_CHROMA) & (lc[..., 0] >= min(lm - DARK, DARK_MAX))


def hand_items(a, lc, new, stem):
    """The owner's items the sweep cannot reach: the skin-hued region (skin_hued) joined to each seed."""
    cw, ch = CELL
    added = 0
    for (sheet, row, frame), seeds in HAND.items():
        if sheet != stem:
            continue
        ys, xs = slice(row * ch, (row + 1) * ch), slice(frame * cw, (frame + 1) * cw)
        A = a[ys][..., 3]
        like = skin_hued(lc[ys], A > 0, new[ys], A == 255)[:, xs]
        skin, cloth, _ = palettes(lc[ys], A == 255, new[ys], outfit(stem, row) in SKIN_LIKE_CLOTH)
        yy, xx = np.nonzero(like)
        c = lc[ys, xs][yy, xx]
        ds = S.dist_to(skin, c)
        like[yy, xx] = (ds <= SKIN_FAR) & (ds < S.dist_to(cloth, c))
        m = new[ys, xs]
        lab_, _ = ndimage.label(like & ~m, N8)
        for y, x in seeds:
            if m[y, x]:
                continue
            if not lab_[y, x]:
                raise SystemExit(f"{sheet} row {row} frame {frame}: seed {(y, x)} is not skin-hued")
            region = lab_ == lab_[y, x]
            added += int((region & ~m).sum())
            m |= region
    return added


def part_shares(values, alpha):
    """How many marked pixels are only part skin (a part share: the game's own light skin shows through).  A sheet
    with none, and no mark changed, is left as it is."""
    return M.part_shares(values, alpha)


def specks(a, lc, new, cell):
    """VV2-VV5 bodies, actions and carrying: an unmarked pixel with SPECK_AROUND of its 8 neighbors skin, of a skin
    hue, no darker than the skin's middle less SPECK_SHADE and not near-white (an eye white, a white garment's
    highlight) is skin; SPECK_STEPS rounds, one frame at a time.  `new` is changed in place.  Returns pixels added."""
    cw, ch = cell
    A = a[..., 3]
    added = 0
    for y0 in range(0, A.shape[0] - ch + 1, ch):
        for x0 in range(0, A.shape[1] - cw + 1, cw):
            ys, xs = slice(y0, y0 + ch), slice(x0, x0 + cw)
            op, m, lcf = A[ys, xs] > 0, new[ys, xs], lc[ys, xs]
            on = m & op
            if on.sum() < 4:
                continue
            L = lcf[..., 0]
            c = np.hypot(lcf[..., 1], lcf[..., 2])
            mid = float(np.median(L[on]))
            ok = op & _hue_ok(lcf) & (L >= mid - SPECK_SHADE) & ~((L >= WHITE_L) & (c < WHITE_C))
            for _ in range(SPECK_STEPS):
                around = ndimage.convolve((m & op).astype(int), np.ones((3, 3), int), mode="constant")
                step = ok & ~m & (around >= SPECK_AROUND)
                if not step.any():
                    break
                m |= step
                added += int(step.sum())
    return added


def full_marks(new, alpha):
    return M.full_marks(new, alpha)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    global CELL
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    p.add_argument("--only", nargs="*", default=None, help="game:sheet or sheet to do (default: every body sheet)")
    p.add_argument("--write", action="store_true", help="write the marks and pin them")
    args = p.parse_args(argv)
    M.IMAGES, M.MARKS = args.images, args.marks
    game = M.GAME
    for spec in M.all_sheets(args.marks):
        stem = spec["stem"]
        if spec["kind"] == "heads" or not M.only_wanted(args.only, stem):
            continue
        a = M.stock(stem)
        values = M.read_mask(stem, args.marks)
        new = values > 0
        old = new.copy()
        if stem in BODY_SHEETS.get(game, ()):
            CELL = spec["cell"]
            lc = S.lab(a)
            for row in range(a.shape[0] // CELL[1]):
                n = sweep_row(a, lc, new, row, stem)
                if n:
                    print(f"{game} {stem} row {row}: {n} in", flush=True)
            n = hand_items(a, lc, new, stem)
            if n:
                print(f"{game} {stem} by hand: {n} in", flush=True)
        else:
            n = specks(a, S.lab(a), new, spec["cell"])
            if n:
                print(f"{game} {stem} specks: {n} in", flush=True)
        parts = part_shares(values, a[..., 3])
        if parts:
            print(f"{game} {stem}: {parts} marked pixels were part shares", flush=True)
        if not parts and not (new != old).any():
            print(f"{game} {stem}: nothing to do", flush=True)
        if args.write and (parts or (new != old).any()):
            M.write_mask(stem, full_marks(new, a[..., 3]), args.marks)


if __name__ == "__main__":
    main()
