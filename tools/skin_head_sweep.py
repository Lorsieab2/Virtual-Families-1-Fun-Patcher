"""Tone the light pixels left inside the faces: highlights, blush, soft edges (the owner, 2026-12-04).

Ported from the Virtual Villagers patcher's scripts/skin_head_sweep.py (VF1 and VF2, the same file in both
patchers): the rules and numbers are VV's (its VV1-VV3 heads), run on every Virtual Families head sheet
(female_heads00/10, male_heads00/10, bigheads00/10).  The hair atlas (family_cells) is the share of the same-sex
head rows (heads00 and heads10 together; the bigheads apart) whose mask has skin at each pixel.  VV's own rows
(skin_mask_row_fixes.ROWS, the owner's white patches PATCHES and VV1 man 7's tan BANDS) are kept as VV_* for
reference; this game's own lists are empty until the owner rules on a Virtual Families head.

VV's text follows.

The owner, 2026-12-04: "The heads have lots of light pixels and patches that should be colored", "Heads still ahve
lots of bright pixels. Both male and esp Female", "No teeth are anywhere. The cheeks need coloring".  The rule: a
pixel inside the face outline is skin unless it is an eye (white, iris, pupil), a brow, the lips or hair, even when it
is near-white (a highlight), pink (blush) or a soft blend at the edge.

This works on the committed marks (after scripts/skin_mask_row_fixes.py), on every head row of every VV1-VV3 head
sheet, one frame at a time, and only adds skin:

  holes  an unmarked patch inside the marked face (fill_holes of the mark) is skin unless it holds a feature pixel:
         one much darker than the face (a pupil, a brow, the lips' line) or of a hue no skin has (a blue or green
         iris).  An eye's white touches its pupil, so it stays with the eye.
  edges  an unmarked pixel beside the marked face, on its outline, is skin when it is more like the skin than the
         row's hair (soft edges against the background, and the blend between skin and hair), a step at a time.
  rows   rows of the owner's own: whole bands or patches the owner named as skin (see OWNER).

Feature pixels, pixels much darker than the face and the hair are never added.  Then every skin_NN layer is made to
follow mask.png, and the manifest is pinned again.  (Here: the mask is written whole and pinned again in
masks.json.)  VV's docs/skin-tones/head-sweep.md gives the thresholds.

    python skin_head_sweep.py --images "<vanilla game>/Images" [--marks <masks folder>] [--only <sheet>[:row] ...] [--write]

Without --write it only reports.  See docs/skin-tones/vv-tools.md.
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


class R:
    """VV's skin_mask_row_fixes as this sweep reads it: ROWS, {(game, sheet): {row: ops}} (none in this game yet;
    VV's "cap" op marks an almost bald head), and CAP_DEPTH."""
    ROWS: dict = {}
    CAP_DEPTH = 4


SHEETS = tuple(s["stem"] for s in M.sheets_of() if s["kind"] == "heads")
N4 = ndimage.generate_binary_structure(2, 1)
N8 = np.ones((3, 3), bool)
DARK = 0.30          # a feature pixel is this much darker (OKLab L) than the face's middle (pupils, brows)
DARK_MAX = 0.50      # ... and under this (a face marked only on its light side has a high middle)
EDGE_STEPS = 6       # the face is grown at most this many pixels
LIPS_C, LIPS_H = 0.13, 45.0     # the lips: OKLab chroma at least this, hue under this many degrees
HAIR_RF = 0.15       # hair: where under this share of the sheet's heads have skin
HAIR_AWAY = 5        # ... and at least this many pixels from the marked skin
GRAY_C = 0.03       # gray (jewelry, an eye white's shadow): chroma under this
HAIR_RATIO = 1.0     # an edge pixel is skin when its distance to the skin is under this times its distance to hair
SOFT_RATIO = 1.3     # ... and, for a soft (part-transparent) edge pixel, under this
WHITE_L, WHITE_C = 0.94, 0.04   # an eye's white on the outline (a side view): near-white and gray
EYE_WHITE = 1        # an eye's white lies within this many pixels of its iris or pupil
PUPIL_MAX = 16       # a pupil or brow is a dark patch of at most this many pixels (dark hair is larger)
# eye_whites: near-white (L, chroma) touching a pupil (darker than EYE_DARK) or an iris (chroma at least EYE_IRIS_C)
EYE_L, EYE_C, EYE_DARK, EYE_IRIS_C = 0.80, 0.05, 0.45, 0.05
SKIN_NEAR = 0.03     # an outline pixel this close (OKLab) to the face's own skin is skin ...
HAIR_LIKE_SKIN = 0.25  # ... unless at least this share of the row's hair is that close too
LIGHT_HAIR = 0.60    # ... or the hair is light (blond, straw, gray, white: OKLab L of its middle at least this)
PINK_H = 20.0        # a pink on the outline (a flower, a ribbon) is not grown into; a blush inside the face is
PATCH_L, PATCH_C = 0.80, 0.08 # a white face patch: at least this light, under this chroma

# The owner's own rows (2026-12-04).  "Fix the white patxh head 5 vv2": VV2 man 5's white forehead patch is skin,
# and so is man 15's white patch over the eye; both lie above the eyes, which start a row below the patch's last
# row (read off the art, every frame): {(game, sheet, row): last row of the patch in the cell}.
# VV1 man 7's tan arm bands (bodies, actions and their pairs, row 7): tan is OKLab L at least BAND_L, chroma at
# least BAND_C and hue between BAND_H (his rope belt is yellower, about 96 degrees).
# Black, gray or white hair (its middle chroma under GRAY_HAIR: no color of its own): an outline pixel with at
# least SKIN_C_SHARE of the skin's chroma and a skin hue (the face's own hues, HUE_PAD degrees wider) is skin.
GRAY_HAIR, SKIN_C_SHARE, HUE_PAD = 0.035, 0.7, 10.0
VV_BANDS = {("vv1", "male_bodies00", 7), ("vv1", "male_bodies10", 7), ("vv1", "male_actions00", 7)}
BAND_L, BAND_C, BAND_H, BAND_STEPS = 0.55, 0.05, (40.0, 90.0), 2
VV_PATCHES = {("vv2", "male_heads", 5): 20, ("vv2", "male_heads_old", 5): 20,
              ("vv2", "male_heads", 15): 21, ("vv2", "male_heads_old", 15): 21}
# this game's own, as VV's above: none yet
BANDS: set = set()
PATCHES: dict = {}
_CELLS: dict = {}


def family(stem):
    """The head sheets whose rows make one atlas: the same sex's heads00 and heads10, or both bigheads sheets."""
    if stem.startswith("bigheads"):
        return tuple(s for s in SHEETS if s.startswith("bigheads"))
    sex = stem.split("_")[0]
    return tuple(s for s in SHEETS if s.startswith(f"{sex}_heads"))


def family_cells(game, stem):
    """({(sheet, row): (mask rows, opaque rows)}, atlas): VV's skin_masks_from_descriptions.family_cells on this
    game's heads: per pixel of a row, the share of the family's rows whose mask has skin there."""
    fam = family(stem)
    key = (str(M.IMAGES), str(M.MARKS), fam)
    if key not in _CELLS:
        cells, stack = {}, []
        for s in fam:
            A = S.stock(s)[..., 3].astype(np.int32)
            m = S.share_of(M.read_mask(s), A) > 0
            ch = M.spec_named(s)["cell"][1]
            for r in range(m.shape[0] // ch):
                rm, ra = m[r * ch:(r + 1) * ch], A[r * ch:(r + 1) * ch] > 0
                cells[(s, r)] = (rm, ra)
                stack.append(rm)
        _CELLS[key] = (cells, np.mean(np.array(stack, float), 0))
    return _CELLS[key]


def _hue_ok(lab):
    """Skin hues: red through yellow (blush and highlights included); grays and near-whites pass too."""
    a, b = lab[..., 1], lab[..., 2]
    c = np.hypot(a, b)
    h = np.degrees(np.arctan2(b, a))
    return (c < 0.035) | ((h > -40) & (h < 110))


def eye_whites(lc, op):
    """An eye's white, never skin: near-white (L at least EYE_L, chroma under EYE_C) touching a pupil or an iris
    (a dark patch of at most PUPIL_MAX pixels, L under EYE_DARK, or a blue, green or purple pixel), and the
    near-white touching those.  The owner, 2026-12-04: eye whites are never toned.  (This stays the broad rule that
    protects the VV1-VV3 marks; the round-pupil rule of the audit of 2026-12-06, skin_anatomy.eye_whites, decides
    only where a forehead patch may be toned.)"""
    lum = lc[..., 0]
    chroma = np.hypot(lc[..., 1], lc[..., 2])
    hue = np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))
    dark = op & (lum < EYE_DARK)
    lab_, n = ndimage.label(dark, N8)
    small = np.bincount(lab_.ravel(), minlength=n + 1) <= PUPIL_MAX
    small[0] = False
    iris = op & (chroma >= EYE_IRIS_C) & ((hue <= -40) | (hue >= 110))
    core = small[lab_] | iris
    near_white = op & (lum >= EYE_L) & (chroma < EYE_C)
    w = near_white & ndimage.binary_dilation(core, N8)
    return w | (near_white & ndimage.binary_dilation(w, N8))


def sweep_row(game, stem, row, new, skip=()):
    """Add the skin left out of one head row of `new` (changed in place).  Returns pixels added."""
    a = S.stock(stem)
    A = a[..., 3]
    L = S.lab(a)
    cw, ch = M.spec_named(stem)["cell"]
    ys = slice(row * ch, (row + 1) * ch)
    big = M.spec_named(stem)["big"]
    # the row's face chroma and eye line from its front frame (the gray cap's, as skin_audit_fixes measures it)
    face_c = SA.row_face_chroma(L, A, new, cw, ch, row * ch, big)
    m_row, lc_row, op_row = new[ys], L[ys], A[ys] > 0
    full = A[ys] == 255
    # an eye's white is never skin, even where an older mark had it
    eyes_row = eye_whites(lc_row, op_row)
    removed = int((m_row & eyes_row).sum())
    m_row &= ~eyes_row
    skin_px = m_row & full
    if skin_px.sum() < 10:
        return 0
    skin = S.subsample(lc_row[skin_px], 700, 1)
    # the hair: unmarked, away from the face, where hardly any head of the sheet has skin (the anatomy atlas)
    _, rf = family_cells(game, stem)
    rf_row = np.tile(rf, (1, new.shape[1] // cw)) if rf.shape[1] == cw else rf
    near = ndimage.binary_dilation(m_row, N8, iterations=HAIR_AWAY)
    hair_px = full & ~m_row & ~near & (rf_row < HAIR_RF)
    hair = S.subsample(lc_row[hair_px], 700, 2)
    ops = R.ROWS.get((game, stem), {}).get(row, ())
    cap = "cap" in ops
    # Skin left unmarked on a back or side view can sit where hardly any head has skin, and so look like hair.
    # When only a few of those "hair" pixels have the face's own colors, they are that skin: they leave the hair
    # and a pixel of the face's own color is skin.  When many do, the hair itself has the skin's colors (blond,
    # straw, a buzz cut), and color alone cannot tell them apart.
    hair_near = S.dist_to(skin, hair) <= SKIN_NEAR
    hair_like_skin = cap or (len(hair) and (hair_near.mean() >= HAIR_LIKE_SKIN
                                            or float(np.median(hair[:, 0])) >= LIGHT_HAIR))
    if not hair_like_skin and len(hair):
        hair = hair[~hair_near] if (~hair_near).any() else hair
    hair_row = hair_like_skin
    skin_ch = np.hypot(skin[:, 1], skin[:, 2])
    skin_hh = np.degrees(np.arctan2(skin[:, 2], skin[:, 1]))
    skin_c = float(np.median(skin_ch))
    skin_h = (float(np.percentile(skin_hh, 5)) - HUE_PAD, float(np.percentile(skin_hh, 95)) + HUE_PAD)
    gray_hair = bool(len(hair)) and float(np.median(np.hypot(hair[:, 1], hair[:, 2]))) < GRAY_HAIR
    patch = PATCHES.get((game, stem, row))
    added = 0
    for col in range(new.shape[1] // cw):
        if col in skip:
            continue
        xs = slice(col * cw, (col + 1) * cw)
        m, lc, op, fl = m_row[:, xs], lc_row[:, xs], op_row[:, xs], full[:, xs]
        if (m & fl).sum() < 6:
            continue
        lm = float(np.median(lc[m & fl][:, 0]))
        lum = lc[..., 0]
        chroma = np.hypot(lc[..., 1], lc[..., 2])
        hue = np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))
        dark = op & (lum < min(lm - DARK, DARK_MAX))
        odd = op & ~_hue_ok(lc)
        # the lips: a strong red, darker than the face (blush is paler and softer, and is skin)
        lips = op & (chroma >= LIPS_C) & (hue < LIPS_H) & (lum < lm)
        # gray: an earring, a bead, the shadow of an eye's white (a skin highlight is lighter)
        gray = op & (chroma < GRAY_C) & (lum < WHITE_L)
        # an eye's white: near-white and gray, beside the eye's iris or pupil (dark, or a color no skin has); a
        # near-white pixel further off is a highlight on a pale face, and is skin
        lab_, n = ndimage.label(dark, N8)
        small = np.bincount(lab_.ravel(), minlength=n + 1) <= PUPIL_MAX
        small[0] = False
        core = small[lab_] | odd | lips
        white = op & (lum >= WHITE_L) & (chroma < WHITE_C) & ndimage.binary_dilation(core, N8, iterations=EYE_WHITE)
        feature = (dark | odd | lips | gray | white | eyes_row[:, xs]) & ~m
        pink = op & (chroma >= GRAY_C) & (hue < PINK_H)
        before = m.copy()
        if cap:
            # an almost bald head: its short hair (the top rows of the head, see skin_mask_row_fixes) stays hair
            top = int(np.nonzero(op.any(1))[0].min())
            feature[:top + R.CAP_DEPTH + 1] |= op[:top + R.CAP_DEPTH + 1] & ~m[:top + R.CAP_DEPTH + 1]
        if patch is not None:
            # the owner's white face patch: the near-white above the eyes that joins the face
            pale = op & ~m & ~eyes_row[:, xs] & (lum >= PATCH_L) & (chroma < PATCH_C)
            pale[patch + 1:] = False
            while True:
                step = pale & ~m & ndimage.binary_dilation(m, N8)
                if not step.any():
                    break
                m |= step
            feature &= ~m
        for _ in range(EDGE_STEPS):
            grown = m.copy()
            # inside the face: every pixel that is not an eye, a brow, the lips or hair is skin
            holes = ndimage.binary_fill_holes(m) & ~m & op
            m |= holes & ~feature
            # a lone highlight: a near-white speck inside the face that touches no other part of an eye
            lab_, n = ndimage.label(holes & white, N8)
            if n:
                eye = dark | gray | odd
                touch = np.unique(lab_[ndimage.binary_dilation(eye & holes, N8) & (lab_ > 0)])
                lone = np.ones(n + 1, bool)
                lone[touch] = False
                lone[0] = False
                m |= lone[lab_]
            # the outline: a pixel beside the face that is more like its skin than the hair
            ring = op & ~m & ~feature & ~pink & ndimage.binary_dilation(m, N4)
            if ring.any():
                yy, xx = np.nonzero(ring)
                c = lc[yy, xx]
                ds, dr = S.dist_to(skin, c), S.dist_to(hair, c)
                ratio = np.where(fl[yy, xx], HAIR_RATIO, SOFT_RATIO)
                ok = (ds < dr * ratio) | ((ds <= SKIN_NEAR) & (not hair_row))
                if gray_hair:
                    # gray or white hair has hardly any color: a skin-colored (shaded) pixel beside it is skin
                    hh = hue[yy, xx]
                    ok |= (chroma[yy, xx] >= skin_c * SKIN_C_SHARE) & (hh >= skin_h[0]) & (hh <= skin_h[1])
                m[yy[ok], xx[ok]] = True
            # the lower outline against the background (jaw, chin, cheek): skin, when it touches only the face,
            # the background and other such outline pixels (a hair strand there touches more hair)
            rows_m = np.nonzero(m.any(1))[0]
            mid = int(rows_m.mean()) if len(rows_m) else 0
            bg = ~op
            edge = (op & ~m & ~lips & ~white & ~gray & ~pink & ~odd & ~core & ndimage.binary_dilation(m, N4)
                    & ndimage.binary_dilation(bg, N8, border_value=1))
            edge[:mid] = False
            if edge.any():
                other = op & ~m & ~edge
                ok = edge & ~ndimage.binary_dilation(other, N8)
                m |= ok
            if (m == grown).all():
                break
        # hair is never skin, however light: skin_audit_fixes' rule A itself (skin_anatomy.hair_out, the audit of
        # 2026-12-06), so a rerun here never undoes its fixes: the region joined to the hair cap comes out but for
        # the ring touching the face; gray hair joined to the top of the head comes out whole (the gray cap, by the
        # row's front-frame face), but for a young balding head's lit scalp (skin_anatomy.lit_scalp); a head the
        # owner calls bald has no hair to take out; the eyes are the round-pupil ones (skin_anatomy.eye_whites) or,
        # in a frame with none, any white beside a pupil (skin_anatomy.eyeish)
        seen = SA.eye_whites(lc, op, big) | SA.eyeish(lc, op, big)
        SA.hair_out(lc, op, m, seen, None, face_c, SA.fully_bald(game, stem, row, col),
                    SA.lit_scalp(game, stem, row, col))
        m &= ~eyes_row[:, xs]
        added += int((m & ~before).sum())
    if removed:
        print(f"{game} {stem} row {row}: {removed} eye-white pixels out", flush=True)
    return added


def tan_bands(game, stem, row, new):
    """The owner's VV1 man 7 (2026-12-04): "Body 7 is correct looking, the tan bands are skin. The black ones are
    the markings".  The tan bands' own highlights and edges left out are put in: an unmarked tan pixel beside the
    marked skin, a step at a time.  The black bands and the gold rope belt (a yellower hue) stay out."""
    a = S.stock(stem)
    cw, ch = M.spec_named(stem)["cell"]
    ys = slice(row * ch, (row + 1) * ch)
    lc = S.lab(a[ys])
    m = new[ys]
    chroma = np.hypot(lc[..., 1], lc[..., 2])
    hue = np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))
    tan = (a[ys][..., 3] > 0) & (lc[..., 0] >= BAND_L) & (chroma >= BAND_C) & (hue > BAND_H[0]) & (hue < BAND_H[1])
    before = m.copy()
    for _ in range(BAND_STEPS):
        step = tan & ~m & ndimage.binary_dilation(m, N8)
        if not step.any():
            break
        m |= step
    return int((m & ~before).sum())


def full_marks(game, stem, new):
    """A head sheet's whole mask: every skin pixel is whole skin.  A part share (a soft weight from older marks)
    lets the game's own light color through, and that is the bright speck the owner saw."""
    return M.full_marks(new, S.stock(stem)[..., 3])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    p.add_argument("--only", nargs="*", default=None,
                   help="[game:]sheet[:row] to do (default: every head row)")
    p.add_argument("--write", action="store_true", help="write the marks and pin them")
    args = p.parse_args(argv)
    M.IMAGES, M.MARKS = args.images, args.marks
    game = M.GAME
    # VV's "game:sheet[:row]", or "sheet[:row]"
    want = None
    if args.only is not None:
        want = [w if w[0] == game else [game] + w for w in (o.split(":") for o in args.only)]
    for stem in SHEETS:
        if want is not None and not any(w[:2] == [game, stem] for w in want):
            continue
        a = S.stock(stem)
        ch = M.spec_named(stem)["cell"][1]
        rows = range(a.shape[0] // ch)
        if want is not None:
            rows = [r for r in rows if any(w[:2] == [game, stem] and (len(w) == 2 or int(w[2]) == r)
                                           for w in want)]
        if not rows:
            continue
        values = M.read_mask(stem, args.marks)
        new = S.share_of(values, a[..., 3].astype(np.int32)) > 0
        before = new.copy()
        total = 0
        for row in rows:
            n = sweep_row(game, stem, row, new)
            total += n
            if n:
                print(f"{game} {stem} row {row}: {n} in", flush=True)
        print(f"{game} {stem}: {total} pixels in, {int((before & ~new).sum())} eye-white pixels out", flush=True)
        if args.write:
            whole = full_marks(game, stem, new)
            # only the rows asked for change; every other row of the sheet stays as it was
            out = values.copy()
            for row in rows:
                out[row * ch:(row + 1) * ch] = whole[row * ch:(row + 1) * ch]
            M.write_mask(stem, out, args.marks)
    for bgame, stem, row in sorted(BANDS):
        if bgame != game or (want is not None and not any(w[:2] == [game, stem] for w in want)):
            continue
        a = S.stock(stem)
        values = M.read_mask(stem, args.marks)
        new = S.share_of(values, a[..., 3].astype(np.int32)) > 0
        before = new.copy()
        print(f"{game} {stem} row {row} tan bands: {tan_bands(game, stem, row, new)} in", flush=True)
        if args.write:
            # only the pixels put in change (whole skin); every other pixel of the body sheet stays as it was
            add = new & ~before & (a[..., 3] > 0)
            out = values.copy()
            out[add] = 255
            M.write_mask(stem, out, args.marks)


if __name__ == "__main__":
    main()
