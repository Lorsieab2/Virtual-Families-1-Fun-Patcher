"""Anatomy-first helpers for the skin masks (the owner's directive of 2026-12-03: mask first from anatomy, never
color alone).  Ported from the Virtual Villagers patcher's scripts/skin_anatomy.py (VF1 and VF2, the same file in both
patchers); every rule and number is VV's.  Only the descriptions and the sheet names are Virtual Families'
(skin_vf_marks.py): a VF head row is one head, its old head is the same row of the *heads10 sheet, and a bigheads row
holds that row's man (frames 0-2) and woman (frames 3-5), as VV's BigHeads.

  - eye_whites: a real eye is a compact, round dark pupil (or a colored iris) next to a sizable hueless white.  A
    bang tip, a lash line or a brow's dark stroke is long and thin, never round, so it is never taken for a pupil,
    and the lit forehead beside it is never taken for an eye's white.
  - hair_region: a head's hair is the region joined to the hair cap at the top of the head, grown through pixels
    nearer the cap's own colors than the face's.  The face is the marked skin from the eyes down (or the lower half
    of the mark when no eye shows).  A bald scalp is nearer the face than any hair, so it never joins.
  - holes: unmarked pixels the marked face closes all around (an eye, a mouth, a brow, a freckle, a blush dot).

  - head_text, fully_bald, balding: the owner's head descriptions (a bald or balding scalp is skin); old_head and
    lit_scalp: an old head's light top is gray hair, a young balding head's is its lit scalp.
  - row_face_chroma, gray_cap, hair_out: rule A of the audit of 2026-12-06 (the hair out, gray hair whole), shared
    by the audit and both sweeps.

Used by skin_audit_fixes_2026_12_06.py, skin_head_sweep.py and skin_hairline_sweep.py (VV's
docs/skin-tones/audit-fixes-2026-12-06.md; docs/skin-tones/vv-tools.md here).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_vf_marks as M  # noqa: E402

N8 = np.ones((3, 3), bool)
N4 = ndimage.generate_binary_structure(2, 1)
SIDE = np.array([[0, 0, 0], [1, 1, 1], [0, 0, 0]], bool)

EYE_L, EYE_C, EYE_DARK, EYE_IRIS_C = 0.80, 0.05, 0.45, 0.05   # as skin_vv45_heads_full
PUPIL_SIDE, BIG_PUPIL_SIDE = 5, 12    # a pupil is at most this many pixels tall and wide (heads, BigHeads)
PUPIL_ROUND = 2.5                     # and never longer than this many times its width (a lash or a bang tip is)
PUPIL_FILL = 0.35                     # and fills at least this share of its box (a round blob, not a stroke)
WHITE_MIN, BIG_WHITE_MIN = 2, 4       # the white beside it has at least this many pixels
WHITE_MAX, BIG_WHITE_MAX = 30, 120    # and at most this many (a white forehead patch is bigger than an eye)
EYE_ABOVE, EYE_BELOW = 0, 1           # rows an eye's white reaches above and below its pupil (heads)
EYE_ABOVE_BIG, EYE_BELOW_BIG = 2, 2   # (BigHeads)
EYE_BOX_W = 2.5                       # an eye is at most this many times its pupil's width wide
EYE_BOX_UP, EYE_BOX_UP_BIG = 1, 3     # and reaches this many rows above and below its pupil
PUPIL_MAX, BIG_PUPIL_MAX = 16, 64    # eyeish: a pupil or an iris of at most this many pixels
HAIR_SEED_FAR = 0.08                # OKLab: a cap pixel this far from every face color is hair (or a hat)
HAIR_NEAR = 0.10                      # a pixel joins the hair only this near the hair's own colors
HAIR_MARGIN = 0.01                    # and nearer them than the face's by this
HAIR_ROUNDS = 80
FACE_CORE = 0.12                      # the face's core colors lie this near its middle color
PURE_WHITE_L, PURE_WHITE_C = 0.93, 0.03   # an eye's pure white
CAP_ROWS, BIG_CAP_ROWS = 4, 8        # rows of head above the eyes a hair cap needs (heads, BigHeads)
LIT_BELOW, LIT_CHROMA, LIT_HUE = 0.02, 0.6, 25   # lit skin: L, chroma share and hue (degrees) of the face's
CAP_MIN = 2                          # rows of the head above the eyes before the top is a hair cap
SEED_NEAR = 0.04                      # a marked face pixel this near the cap's colors is hair, not a face color
BIG_WOMAN = 3                         # BigHeads: frames 0-2 are the row's man, 3-5 its woman
DESC: dict = {}                       # the owner's outfit and head descriptions, read once
GRAY_CAP_SHARE = 0.5   # gray hair: chroma under this share of the face's chroma (its 80th percentile); lit skin is above it
CAP_SPECK = 12         # marked specks this small left inside gray hair are hair
GRAY_CAP_L = 0.92      # and darker than this (a skin highlight can be nearly white)
OLD_HEAD = re.compile(r"_old$|heads10$|^vvfp_grey")   # old heads' sheets (gray hair): VF *heads10, bigheads10


def head_text(game, stem, row, col=0):
    """The owner's description of this head (docs/skin-tones/outfit-and-head-descriptions.md), lower case.  Old heads
    are their young head's number; a BigHeads row holds that number's man (frames 0-2) and woman (frames 3-5)."""
    sex = M.head_sex(stem, col)
    if sex is None:
        return ""
    if not DESC:
        DESC.update(M.read_descriptions())
    return (DESC.get((game, "heads", sex, row)) or "").lower()


def fully_bald(game, stem, row, col=0):
    """The owner's head description calls this head bald, with no hair left (not 'almost', 'mostly', 'except' or a
    buzz cut): it has no hair to take out."""
    t = head_text(game, stem, row, col)
    return "bald" in t and not re.search(r"except|almost|mostly|buzz|balding", t)


def balding(game, stem, row, col=0):
    """The owner's head description calls this head bald in any measure (balding, mostly or almost bald, bald
    except ...): its scalp is skin, and the scalp's highlight is skin too."""
    return "bald" in head_text(game, stem, row, col)


def oklch(lc):
    return lc[..., 0], np.hypot(lc[..., 1], lc[..., 2]), np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))


def _round_blobs(mask, side):
    lab_, n = ndimage.label(mask, N8)
    keep = np.zeros(n + 1, bool)
    for i, sl in enumerate(ndimage.find_objects(lab_), 1):
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        size = int((lab_[sl] == i).sum())
        keep[i] = (max(h, w) <= side and max(h, w) <= PUPIL_ROUND * min(h, w)
                   and size >= PUPIL_FILL * h * w)
    return keep[lab_]


def eye_whites(lc, op, big=False):
    """Eye whites (and their pupils' rims) of one head frame, by the round-pupil rule."""
    lum, chroma, hue = oklch(lc)
    side = BIG_PUPIL_SIDE if big else PUPIL_SIDE
    # the pupil and its iris together (a dark pupil inside a colored iris is one round eye)
    core = _round_blobs(op & ((lum < EYE_DARK) | ((chroma >= EYE_IRIS_C) & ((hue <= -40) | (hue >= 110))
                                                  & (lum < EYE_L))), side)
    near_white = op & (lum >= EYE_L) & (chroma < EYE_C)
    wl, n = ndimage.label(near_white, N8)
    if n == 0 or not core.any():
        return np.zeros_like(op)
    sizes = np.bincount(wl.ravel(), minlength=n + 1)
    lo, hi = (BIG_WHITE_MIN, BIG_WHITE_MAX) if big else (WHITE_MIN, WHITE_MAX)
    # an eye's white flanks its pupil on the same row (left or right); a lit patch above or below it does not
    touching = np.unique(wl[ndimage.binary_dilation(core, SIDE) & near_white])
    out = np.zeros_like(op)
    above, below = (EYE_ABOVE_BIG, EYE_BELOW_BIG) if big else (EYE_ABOVE, EYE_BELOW)
    for i in touching:
        if i == 0 or not lo <= sizes[i] <= hi:
            continue
        comp = wl == i
        # the white lies on its pupil's rows (a big eye's a little above and below them): a lit forehead or a
        # white band joined to it above is not the eye
        cr = np.nonzero((core & ndimage.binary_dilation(comp, N8)).any(1))[0]
        comp[:max(0, cr.min() - above)] = False
        comp[cr.max() + below + 1:] = False
        out |= comp
    return out


def eyeish(lc, op, big=False):
    """A safety net under eye_whites: a hueless white with a small dark or colored blob (a pupil or an iris of at
    most PUPIL_MAX pixels, any shape) beside it on the same row.  Never toned by a rule that adds skin."""
    lum, chroma, hue = oklch(lc)
    blob = op & ((lum < EYE_DARK) | ((chroma >= EYE_IRIS_C) & ((hue <= -40) | (hue >= 110)) & (lum < EYE_L)))
    lab_, n = ndimage.label(blob, N8)
    small = np.bincount(lab_.ravel(), minlength=n + 1) <= (BIG_PUPIL_MAX if big else PUPIL_MAX)
    small[0] = False
    near_white = op & (lum >= EYE_L) & (chroma < EYE_C)
    w = near_white & ndimage.binary_dilation(small[lab_], SIDE)
    # and the white joined to that round the iris
    for _ in range(4 if big else 2):
        w |= near_white & ndimage.binary_dilation(w, N8)
    return w


def eye_boxes(lc, op, big=False):
    """Where an eye can be: around each compact, round pupil (or iris), EYE_BOX_W times its width wide and from a
    row above its top to a row below its bottom.  A white outside every box (a white patch on the forehead, wider
    than an eye and above its pupil) is never an eye's white."""
    lum, chroma, hue = oklch(lc)
    side = BIG_PUPIL_SIDE if big else PUPIL_SIDE
    core = _round_blobs(op & ((lum < EYE_DARK) | ((chroma >= EYE_IRIS_C) & ((hue <= -40) | (hue >= 110))
                                                  & (lum < EYE_L))), side)
    boxes = np.zeros_like(op)
    lab_, n = ndimage.label(core, N8)
    up = EYE_BOX_UP_BIG if big else EYE_BOX_UP
    for sl in ndimage.find_objects(lab_):
        w = sl[1].stop - sl[1].start
        half = int(np.ceil(EYE_BOX_W * max(w, 2) / 2))
        cx = (sl[1].start + sl[1].stop - 1) // 2
        boxes[max(0, sl[0].start - up):sl[0].stop + up, max(0, cx - half):cx + half + 1] = True
    return boxes


def face_colors(lc, op, m, eyes, n=400):
    """The face's marked colors: the mark from the eyes' top row down (the lower half of the mark if no eye)."""
    subsample = M.subsample
    on = m & op & (lc[..., 0] >= 0.15)
    rows = np.nonzero(on.any(1))[0]
    if not len(rows):
        return np.zeros((0, 3))
    top = np.nonzero(eyes.any(1))[0].min() if eyes.any() else (rows[0] + rows[-1]) // 2
    face = on.copy()
    face[:top] = False
    if face.sum() < 8:
        face = on
    # the face's core: inside the mark (not its shaded rim) and near the face's middle color
    core = face & ndimage.binary_erosion(m & op, N8)
    if core.sum() >= 8:
        face = core
    med = np.median(lc[face], 0)
    near = face & (np.sqrt(((lc - med) ** 2).sum(-1)) < FACE_CORE)
    if near.sum() >= 8:
        face = near
    return subsample(lc[face], n, 5)


def hair_region(lc, op, m, eyes, face=None):
    """The hair joined to the cap at the top of one head frame (never an eye; empty for a bald head)."""
    dist_to, subsample = M.dist_to, M.subsample
    if face is None:
        face = face_colors(lc, op, m, eyes)
    region = np.zeros_like(op)
    if len(face) < 8:
        return region
    # lit skin is never hair: as light as the face's middle or lighter, of its color (a bald or balding scalp's
    # highlight, a lit forehead); blond, golden and red hair is darker than the lit face, gray hair has no color
    lum, chroma, hue = oklch(lc)
    fL = float(np.median(face[:, 0]))
    fC = float(np.median(np.hypot(face[:, 1], face[:, 2])))
    fH = float(np.degrees(np.arctan2(np.median(face[:, 2]), np.median(face[:, 1]))))
    lit = ((lum >= fL - LIT_BELOW) & (chroma >= LIT_CHROMA * fC)
           & (np.abs((hue - fH + 180) % 360 - 180) <= LIT_HUE))
    ys = np.nonzero(op.any(1))[0]
    if not len(ys):
        return region
    limit = np.nonzero(eyes.any(1))[0].min() if eyes.any() else (ys[0] + ys[-1]) // 2
    pure = op & (lc[..., 0] >= PURE_WHITE_L) & (np.hypot(lc[..., 1], lc[..., 2]) < PURE_WHITE_C)
    if not eyes.any() and pure[:limit].any():
        limit = int(np.nonzero(pure.any(1))[0].min())   # no eye found: an eye's pure white marks where they are
    if limit - ys[0] < (BIG_CAP_ROWS if op.shape[0] > 80 else CAP_ROWS):
        return region          # no cap above the eyes: a face looking up, or a head with no hair on top
    seeds = np.zeros_like(op)
    for x in np.nonzero(op.any(0))[0]:
        col = np.nonzero(op[:, x])[0]
        top = col[0]
        if top < limit - CAP_MIN:   # a cap above the eyes (a face looking up has none)
            seeds[top:min(top + 2, limit), x] = op[top:min(top + 2, limit), x]
    seeds &= ~eyes
    if seeds.any():
        far = dist_to(face, lc[seeds]) > HAIR_SEED_FAR
        seeds[seeds] = far
    if seeds.sum() < 3:
        return region
    # what the hair is weighed against: every marked face pixel from the eyes down (its shaded rim too), but for
    # those of the cap's own colors (hair a sweep marked beside the face)
    below = m & op & (lc[..., 0] >= 0.15)
    below[:limit] = False
    if below.any():
        whole = lc[below]
        cap = lc[seeds]
        own = cap[cap[:, 0] >= 0.25]        # the hair's own colors, not the dark drawn outline
        whole = whole[dist_to(subsample(own if len(own) >= 3 else cap, 300, 7), whole) > SEED_NEAR]
        face = np.concatenate([face, subsample(whole, 600, 8)])
    region = seeds & ~lit
    # never through an eye's pure white (an eye the eye rules missed): white or gray hair is never this white
    pure_white = (lc[..., 0] >= PURE_WHITE_L) & (np.hypot(lc[..., 1], lc[..., 2]) < PURE_WHITE_C)
    for _ in range(HAIR_ROUNDS):
        cand = ndimage.binary_dilation(region, N4) & op & ~region & ~eyes & ~pure_white & ~lit
        if not cand.any():
            break
        hair = subsample(lc[region], 300, 6)
        dh = dist_to(hair, lc[cand])
        df = dist_to(face, lc[cand])
        join = (dh < HAIR_NEAR) & (dh + HAIR_MARGIN < df)
        if not join.any():
            break
        grow = np.zeros_like(op)
        grow[cand] = join
        region |= grow
    return region


def holes(m, op):
    return ndimage.binary_fill_holes(m & op) & ~m & op


def old_head(stem):
    """An old head's sheet (VV: VV1's gray heads, *_old, *heads10, BigHeads10; VF: *heads10, bigheads10): its hair
    is gray."""
    return bool(OLD_HEAD.search(stem))


def lit_scalp(game, stem, row, col=0):
    """A young balding head (bald in some measure, not fully): the light top of its gray cap is its lit scalp, skin.
    An old head's light top is gray hair: gray hair is hair, never skin (the review of 2026-12-07)."""
    return balding(game, stem, row, col) and not fully_bald(game, stem, row, col) and not old_head(stem)


def row_face_chroma(lc, A, m, cw, ch, y, big):
    """The face's chroma (its 80th percentile) for one head row (one person), from its front frame: the frame with
    the most eye white found, and that frame's top eye row.  A side or back view has no two eyes; it is the same
    head, so it uses its front frame's face and eye line.  Returns (chroma, eye top) or None."""
    best, chroma, top = 0, None, None
    for x in range(0, A.shape[1] - cw + 1, cw):
        ys, xs = slice(y, y + ch), slice(x, x + cw)
        op = A[ys, xs] > 0
        eyes = eye_whites(lc[ys, xs], op, big)
        n = int(eyes.sum())
        if n > best:
            face = face_colors(lc[ys, xs], op, m[ys, xs] & op, eyes)
            if len(face) >= 8:
                best, chroma = n, float(np.percentile(np.hypot(face[:, 1], face[:, 2]), 80))
                top = int(np.nonzero(eyes.any(1))[0].min())
    return (chroma, top) if chroma else None


def gray_cap(lc, op, m, face_c, eye_top, lit=False):
    """Gray or gray-blond hair: the pixels joined to the top of the head through colorless pixels (chroma under
    GRAY_CAP_SHARE of the face's), lighter than the drawn outline and darker than a skin highlight.  Only above the
    eye line (eye_top, from the row's front frame): below it, shaded skin is as colorless as gray hair.  With lit
    (a young balding head, lit_scalp), what is as light as the marked skin's middle or lighter is its lit scalp and
    stays out of the cap."""
    lum, chroma, _ = oklch(lc)
    low = op & (chroma < GRAY_CAP_SHARE * face_c) & (lum >= 0.3) & (lum < GRAY_CAP_L)
    low[eye_top:] = False
    top = np.zeros_like(op)
    for x in np.nonzero(op.any(0))[0]:
        t = np.nonzero(op[:, x])[0][0]
        top[t:t + 3, x] = True
    lab_, _ = ndimage.label(low, N4)
    keep = np.unique(lab_[top & low])
    keep = keep[keep > 0]
    cap = np.isin(lab_, keep) if len(keep) else np.zeros_like(op)
    if lit and (m & op).any():
        cap &= lum < float(np.median(lum[m & op]))
    return cap


def hair_out(lc, op, m, seen, face=None, face_c=None, bald=False, lit=False):
    """Rule A of the audit of 2026-12-06 on one head frame (m changed in place): the hair joined to the cap comes
    out but for the ring touching the face; gray or gray-blond hair (gray_cap) comes out whole, and marked specks
    left inside it.  A head the owner calls bald (fully_bald) has no hair to take out.  Used by the audit and by
    both sweeps, so a rerun of a sweep never puts back what the audit took out.  Returns (pixels taken out, the
    hair, the ring of hair kept)."""
    if bald:
        return 0, np.zeros_like(op), np.zeros_like(op)
    hair = hair_region(lc, op, m, seen, face)
    n = 0
    ring = np.zeros_like(op)
    inhair = m & hair
    if inhair.any():
        ring = hair & ndimage.binary_dilation(m & ~hair, N8)
        gone = inhair & ~ring
        m &= ~gone
        n = int(gone.sum())
    if face_c:
        cap = gray_cap(lc, op, m, *face_c, lit=lit)
        gone = m & cap
        if gone.any():
            m &= ~gone
            hair = hair | cap
            n += int(gone.sum())
            il, k = ndimage.label(m & op, N8)
            for i in range(1, k + 1):
                comp = il == i
                if comp.sum() > CAP_SPECK:
                    continue
                border = ndimage.binary_dilation(comp, N8) & ~comp
                if (border & cap).sum() >= 0.6 * border.sum():
                    m &= ~comp
                    n += int(comp.sum())
    return n, hair, ring & m
