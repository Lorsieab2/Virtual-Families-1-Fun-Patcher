"""Skin Tones: the automatic rules every head mask follows, ported from the Virtual Villagers patcher's skin pilot
(2026-12-03, its decide.py and oldheads.py) so the two patchers match.  Run as the last, deterministic step of
building the shipped masks, so a re-run gives the same pictures.  Only the head sheets (heads00/10, bigheads00/10)
are touched, and the rules only REMOVE skin: a pixel stays skin only if the mask already had it.

The VV pilot decides each pixel from a learned skin probability; VF has no such classifier (and none is ported), so
here the mask the owner painted (the workbench's "Skin mask.png", alpha 128 or more) stands where VV's pilot reads
"definite skin" (p >= 0.8) and "confident face" (p >= 0.9).

1. EYE WHITES (the owner: "preserve eye whites next to the pupils"; decide.py):
   * a row's SKIN PATH: hue within max(15, 3 x MAD) degrees of the median hue of that row of cells' skin, chroma at
     least 0.3 x its median, lightness at least its median;
   * a pupil or iris: L < 0.45, or chroma > 0.06 off the skin path with a hue of 180-330 degrees;
   * an eye white: a light (L > 0.70), low-chroma (C < 0.035) pixel touching a pupil or iris, not a pale pixel on the
     skin path (C > 0.02: a cheek highlight under the lashes is skin), plus one step into further such white;
   * only inside or within 2 px of the face (the cell's skin with its holes filled), and never a piece whose middle
     is in the top 30% of the head (crown hair, white on dark strands).
   Eye whites are never skin, on young and old heads.

2. OLD HEADS (the *heads10 sheets, with the *heads00 young head of the same row and turn; oldheads.py, the rule VV
   used for VV5's female_heads10, commit 2c3a86df):
   * FACE CORE: pixels within 12 (each RGB channel) of the young head and skin in the young mask (after rule 1);
     when that core is under 30% of the young face (the face itself moved), the old head's own mask is the core;
   * a pixel identical to the young head that the young mask leaves out is never skin (it keeps the young decision);
   * GROWTH from the core only into pixels within OKLab 0.035 of the cell's own face-core colours, or on the face's
     skin-material path (a and b linear in lightness, within 0.035, at most 0.15 lighter and 0.05 darker than the
     core): bald scalp is skin; grey, white and dyed hair, not the face's colour, never is;
   * LIT SHINE: up to 3 passes, a pixel with 5 or more grown neighbours, at least the core's 90th percentile of
     lightness, within OKLab 0.105 of its colours and not beside a dark pixel, is skin too;
   * everything else on the old head is not skin, but a soft edge pixel of the mask (alpha under 128) beside that
     skin keeps its share (VV keeps an edge pixel's unmixed share).

Two VF differences from VV's oldheads.py, both found on the VF art (56 px heads; VV's are drawn larger and smoother):
   * VV also requires a grown pixel to be as smooth as the face (3 x 3 lightness spread no more than the core's 25th
     percentile).  On VF1's small wrinkled foreheads that unpainted 8,000-20,000 more of the owner's skin pixels an
     old sheet (half-painted faces), and VF's mask already keeps hair out, so it is not used;
   * VV grows 8-connected; VF's eyes and brows are a band up to 8 px tall between the cheeks and the forehead, so the
     growth here reaches across up to 15% of the cell's height (8 px on a 56 px head, 14 on a big head).

VV's pilot also FILLS enclosed skin highlights and small face holes the classifier left out.  That only adds skin,
so it is not part of this removals-only step.
"""
from __future__ import annotations

from collections import deque

import numpy as np

# rule 1 (decide.py)
PUPIL_L, PUPIL_C, PUPIL_HUE = 0.45, 0.06, (180.0, 330.0)
WHITE_L, WHITE_C, PATH_WHITE_C = 0.70, 0.035, 0.02
PATH_HUE, PATH_MAD, PATH_C = 15.0, 3.0, 0.3
FACE_REACH, TOP_SHARE = 2, 0.30
MIN_ROW_SKIN = 10              # a row of cells with fewer skin pixels has no skin path
# rule 2 (oldheads.py; JOIN_SHARE is VF's own)
CORE_RGB, GROW_DE = 12, 0.035
CORE_SHARE = 0.3               # a core under 30% of the young face: the old head's own mask is the core
JOIN_SHARE = 0.15              # VF: growth joins across the eyes and brows, up to 15% of the cell's height
LIGHTER, DARKER = 0.15, 0.05   # the material path reaches this much lighter / darker than the core
SHINE_PASSES, SHINE_NEIGHBOURS, SHINE_PERCENTILE, SHINE_DE = 3, 5, 90, 3 * GROW_DE
SHINE_DARK_L = 0.45

# head sheets: (columns, rows); and each old sheet's young sheet
HEAD_SHEETS = {"male_heads00": (12, 50), "male_heads10": (12, 50), "female_heads00": (12, 50),
               "female_heads10": (12, 50), "bigheads00": (6, 50), "bigheads10": (6, 50)}
OLD_HEADS = {"male_heads10": "male_heads00", "female_heads10": "female_heads00", "bigheads10": "bigheads00"}


def to_oklab(rgb):
    x = np.asarray(rgb, np.float64) / 255.0
    lin = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    m1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                   [0.2119034982, 0.6806995451, 0.1073969566],
                   [0.0883024619, 0.2817188376, 0.6299787005]])
    m2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                   [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]])
    return np.cbrt(lin @ m1.T) @ m2.T


# ---- scipy.ndimage's operations as the pilot used them, on numpy alone ----------------------------------------------
def dilate(m, steps=1):
    """binary_dilation with a 3 x 3 square, `steps` times; nothing comes in from outside the picture."""
    m = np.asarray(m, bool)
    for _ in range(steps):
        p = np.pad(m, 1)
        out = m.copy()
        for dy in (0, 1, 2):
            for dx in (0, 1, 2):
                out |= p[dy:dy + m.shape[0], dx:dx + m.shape[1]]
        m = out
    return m


def neighbours(m):
    """How many of each pixel's 8 neighbours are set (convolve with ones(3, 3), mode constant, less the pixel)."""
    m = np.asarray(m, np.int16)
    p = np.pad(m, 1)
    total = sum(p[dy:dy + m.shape[0], dx:dx + m.shape[1]] for dy in (0, 1, 2) for dx in (0, 1, 2))
    return total - m


def pieces(m, eight=True):
    """The connected pieces of `m` (8- or 4-connected), each a list of (y, x)."""
    m = np.asarray(m, bool)
    seen = np.zeros_like(m)
    steps = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)] if eight else \
        [(-1, 0), (0, -1), (0, 1), (1, 0)]
    h, w = m.shape
    out = []
    for y0, x0 in zip(*np.nonzero(m)):
        if seen[y0, x0]:
            continue
        seen[y0, x0] = True
        piece, todo = [], deque([(y0, x0)])
        while todo:
            y, x = todo.popleft()
            piece.append((y, x))
            for dy, dx in steps:
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    todo.append((yy, xx))
        out.append(piece)
    return out


def fill_holes(m):
    """binary_fill_holes: `m` and every part of its outside not 4-connected to the picture's edge."""
    m = np.asarray(m, bool)
    free = ~m
    outside = np.zeros_like(m)
    outside[0], outside[-1], outside[:, 0], outside[:, -1] = free[0], free[-1], free[:, 0], free[:, -1]
    while True:
        p = np.pad(outside, 1)
        grown = (outside | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]) & free
        if (grown == outside).all():
            return ~outside
        outside = grown


def cell_size(shape, cols, rows):
    """(cell width, cell height); a strip left over below or right of the cells is no cell."""
    return shape[1] // cols, shape[0] // rows


# ------------------------------------------------------------------------------------------------------ rule 1
def skin_path(lab, skin):
    """The lit side of the skin's own hue path (bool, `lab`'s shape): within PATH_HUE degrees (or PATH_MAD times the
    skin's hue spread) of the median hue of the `skin` pixels, at least PATH_C of their median chroma and at least
    their median lightness.  Nothing when `skin` has fewer than MIN_ROW_SKIN pixels."""
    if skin.sum() < MIN_ROW_SKIN:
        return np.zeros(skin.shape, bool)
    L = lab[..., 0]
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    hmed = np.median(hue[skin])
    hmad = np.median(np.abs(hue[skin] - hmed))
    cmed, lmed = np.median(chroma[skin]), np.median(L[skin])
    return (np.abs(hue - hmed) <= max(PATH_HUE, PATH_MAD * hmad)) & (chroma >= PATH_C * cmed) & (L >= lmed)


def pale_skin(lab, skin, on_path=None):
    """A near-white pixel that is skin, never an eye white: on the skin's path (skin_path) with more chroma than
    PATH_WHITE_C (a pale cheek highlight under an eye; an eye white has less).  Every eye-white rule leaves these
    out (this one and the description tool's)."""
    if on_path is None:
        on_path = skin_path(lab, skin)
    return on_path & (np.hypot(lab[..., 1], lab[..., 2]) > PATH_WHITE_C)


def eye_whites(art, alpha, cols, rows):
    """Every eye-white pixel of a head sheet (bool, the sheet's size); `alpha` is its mask (skin: 128 or more)."""
    cw, ch = cell_size(alpha.shape, cols, rows)
    op = art[..., 3] > 0
    skin = op & (alpha >= 128)
    lab = to_oklab(art[..., :3])
    L = lab[..., 0]
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    on_path = np.zeros(op.shape, bool)
    for r in range(rows):
        sl = slice(r * ch, (r + 1) * ch)
        on_path[sl] = skin_path(lab[sl], skin[sl])
    pupil = op & ((L < PUPIL_L) | ((chroma > PUPIL_C) & ~on_path & (hue > PUPIL_HUE[0]) & (hue < PUPIL_HUE[1])))
    whiteish = op & (chroma < WHITE_C) & (L > WHITE_L) & ~pale_skin(lab, skin, on_path)
    white = whiteish & dilate(pupil)
    white |= whiteish & dilate(white)
    face = np.zeros(op.shape, bool)
    for r in range(rows):
        for c in range(cols):
            ys, xs = slice(r * ch, (r + 1) * ch), slice(c * cw, (c + 1) * cw)
            face[ys, xs] = fill_holes(skin[ys, xs])
    white &= dilate(face, FACE_REACH)
    for piece in pieces(white):
        ys, xs = np.array(piece).T
        cy, cx = (ys.min() + ys.max() + 1) / 2, (xs.min() + xs.max() + 1) / 2
        r0, c0 = int(cy // ch) * ch, int(cx // cw) * cw
        filled = np.nonzero(op[r0:r0 + ch, c0:c0 + cw].any(1))[0]
        if len(filled) and (cy - r0 - filled.min()) < TOP_SHARE * (filled.max() - filled.min() + 1):
            white[ys, xs] = False
    return white


# ------------------------------------------------------------------------------------------------------ rule 2
def old_head_cell(young, young_alpha, old, old_alpha, old_white):
    """The old head cell's skin (bool) by rule 2; old_white: its eye whites."""
    oa, ya = old[..., 3] > 0, young[..., 3] > 0
    young_skin = young_alpha >= 128
    same = oa & ya & (np.abs(old[..., :3].astype(int) - young[..., :3].astype(int)).max(-1) <= CORE_RGB)
    core = same & young_skin
    allowed = oa & ~(same & ~young_skin)
    if core.sum() < CORE_SHARE * max(young_skin.sum(), 1):
        core = oa & (old_alpha >= 128)
    core &= ~old_white
    if core.sum() < 3:
        return np.zeros(oa.shape, bool)
    lab = to_oklab(old[..., :3])
    Lc = lab[..., 0]
    ref = lab[core]
    hi = np.percentile(ref[:, 0], SHINE_PERCENTILE)
    uniq = np.unique(np.round(ref, 3), axis=0)
    # each distinct colour of the cell once (the same numbers as pixel by pixel, far fewer of them)
    colours, back = np.unique(old[..., :3].reshape(-1, 3), axis=0, return_inverse=True)
    flat = to_oklab(colours)
    dmin = np.full(flat.shape[0], 9.0)
    for i in range(0, len(uniq), 256):
        dmin = np.minimum(dmin, np.linalg.norm(flat[:, None, :] - uniq[None, i:i + 256, :], axis=-1).min(1))
    dmin = dmin[back.reshape(-1)].reshape(Lc.shape)
    lr = ref[:, 0]
    fit = np.vstack([lr, np.ones_like(lr)]).T
    ka = np.linalg.lstsq(fit, ref[:, 1], rcond=None)[0]
    kb = np.linalg.lstsq(fit, ref[:, 2], rcond=None)[0]
    on_mat = ((np.hypot(lab[..., 1] - (ka[0] * Lc + ka[1]), lab[..., 2] - (kb[0] * Lc + kb[1])) <= GROW_DE)
              & (Lc <= lr.max() + LIGHTER) & (Lc >= lr.min() - DARKER))
    near = ((dmin <= GROW_DE) | on_mat) & allowed & ~old_white
    grown = core.copy()
    gap = max(1, int(round(JOIN_SHARE * old.shape[0])))
    while True:
        more = dilate(grown, gap) & near & ~grown
        if not more.any():
            break
        grown |= more
    neardark = dilate(oa & ~grown & (Lc < SHINE_DARK_L))
    for _ in range(SHINE_PASSES):
        add = (oa & ~grown & (neighbours(grown) >= SHINE_NEIGHBOURS) & (Lc >= hi) & ~neardark & ~old_white & allowed
               & (dmin <= SHINE_DE))
        if not add.any():
            break
        grown |= add
    return grown


def old_head(young_art, young_alpha, old_art, old_alpha, old_white, cols, rows):
    """The old head sheet's skin (bool) by rule 2; a strip below or right of the cells (no head) counts as skin."""
    cw, ch = cell_size(old_alpha.shape, cols, rows)
    out = np.ones(old_alpha.shape, bool)
    for r in range(rows):
        for c in range(cols):
            ys, xs = slice(r * ch, (r + 1) * ch), slice(c * cw, (c + 1) * cw)
            out[ys, xs] = old_head_cell(young_art[ys, xs], young_alpha[ys, xs], old_art[ys, xs], old_alpha[ys, xs],
                                        old_white[ys, xs])
    return out


# ------------------------------------------------------------------------------------------------------ both
def apply_rules(arts: dict, alphas: dict, layout: dict | None = None) -> dict:
    """{sheet stem: mask alpha (uint8)} with both rules applied to the head sheets; other sheets as given.  arts and
    alphas are keyed by the sheet's stem ("male_heads10"); arts are RGBA uint8 of the sheet's size.  layout
    ({stem: (columns, rows)}, the tests' small sheets) defaults to HEAD_SHEETS.  Only ever removes skin."""
    layout = HEAD_SHEETS if layout is None else layout
    out = dict(alphas)
    for stem, (cols, rows) in layout.items():
        if stem in OLD_HEADS or stem not in alphas:
            continue
        a = alphas[stem].copy()
        a[eye_whites(arts[stem], a, cols, rows)] = 0
        out[stem] = a
    for stem, young in OLD_HEADS.items():
        if stem not in alphas or young not in alphas or stem not in layout:
            continue
        cols, rows = layout[stem]
        white = eye_whites(arts[stem], alphas[stem], cols, rows)
        skin = old_head(arts[young], out[young], arts[stem], alphas[stem], white, cols, rows)
        # a soft edge pixel (alpha under 128) beside the rule's skin keeps its share, as VV's edges keep theirs
        soft = (alphas[stem] > 0) & (alphas[stem] < 128) & dilate(skin)
        out[stem] = np.where((skin | soft) & ~white, alphas[stem], 0).astype(np.uint8)
    return out
