"""The release gate's mask fixes: the cells the by-eye check of every head and body sheet found wrong, fixed one
listed cell at a time.  Ported from the Virtual Villagers patcher's scripts/skin_release_gate.py (its v1.35.103 gate,
2026-12-05; VF1 and VF2, the same file in both patchers).  The rules and numbers are VV's; ITEMS is this game's own
list (empty until a by-eye check of this game's sheets lists cells: VV's list names VV art).  The by-eye check itself
is skin_gate_audit.py (the numeric audit and the art / Porcelain / Ebony contact sheets).

The owner, 2026-12-05: "Check all the heads and bodies for the release".  Every head, body, action, carrying and
big Change Appearance sheet of VV1-VV5 was toned in Ebony and Porcelain and looked at beside the game art, frame
by frame.  The cells found wrong are listed in ITEMS with what each needs:

  fill   skin left untoned (a forehead under the hair, a hand, a back, a foot) is put in: an unmarked pixel
         touching the frame's skin that is close to the row's own skin colors (and nearer them than the row's
         hair or cloth), or a highlight or shading of the skin's hue; never an eye white, its rim, a brow or a
         dark feature.  On a body only a notch or gap the skin closes around grows (BODY_NEIGHBORS);
  free   as fill, for skin cut off from the mark by a strap, a collar or hair: within FREE_REACH pixels of it,
         weighed against the row's other frames only;
  bald   as fill, and a lit scalp as near the marked skin as the face's own colors (BALD_NEAR);
  chin   the chin and jaw below the marked face: the skin's hue, and its colors or colorfulness;
  cloth  cloth, hair, a necklace or a tie toned as skin is taken out: a marked pixel nearer the row's unmarked
         colors (its cloth and hair) than its skin, never the skin's dark outline;
  brows  eyebrows toned as skin are taken out: in the band above the eyes, as wide as the eyes, a marked pixel
         far from the lower face's own colors and of another hue or more colorful;
  eyes   an eye white toned as skin is taken out: a near-white pixel touching a pupil, a lash or an iris.

Only the listed frames change.  The rest of each sheet, and every sheet not listed, is left as it is.  The mask
is written whole (every marked pixel wholly skin, as skin_body_sweep.py and skin_heads_full.py leave it) and pinned
again in masks.json (skin_vf_marks.write_mask).  Without --write nothing is written: it only reports.

    python skin_release_gate.py --images "<vanilla game>/Images" [--marks <masks folder>] [--only vf1:<sheet>] [--write]

See docs/skin-tones/vv-tools.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_heads_full as V  # noqa: E402
import skin_vf_marks as M  # noqa: E402

S = M
N8 = np.ones((3, 3), bool)
TONES = 10
FILL_ROUNDS = 10
FILL_NEAR = 0.07       # OKLab: this near the row's skin, and nearer it than the rest (by FILL_RATIO), is skin
FILL_RATIO = 0.7
FREE_REACH = 3         # free: pixels this far from the mark may join
CLOTH_RATIO = 1.0      # cloth: a marked pixel nearer the rest than the skin (times this) comes out
BROW_FAR = 0.06        # brows: this far from every lower-face color, in the band above the eyes
BROW_BAND, BROW_BAND_BIG = 6, 14   # the band's height above the eyes (40x65 heads, 80x100 BigHeads)
EDGE_DARK = 0.15        # a pixel this much darker than its skin's middle is its outline, never cloth or hair
BODY_NEIGHBORS = 4      # a body pixel grows into the skin only when this many of its 8 neighbors are skin
HEAD_CLOTH_RATIO = 0.5  # hair on a head: a marked pixel this much nearer the hair than the face
REST_GAP = 0.04         # an unmarked body color this near the marked skin is skin some frame left out
BALD_NEAR = 0.05        # bald: this near the row's marked skin (the frames that show the scalp toned) is skin
CHIN_NEAR = 0.045       # a chin below the marked face this near the row's marked skin is skin
CHIN_DARK = 0.40        # the underside of a chin in shade may be this much darker than the skin's middle
CHIN_UP = 3             # the chin's search starts this many rows above the marked face's lowest row
DARK = 0.30             # never added: darker than the skin's middle by this (outlines, brows, lashes, pupils)

F, FR, C, CF, B, E, H, BA, FC = (("fill",), ("free",), ("cloth",), ("cloth", "fill"), ("brows",), ("eyes",),
                                  ("cloth",), ("fill", "bald"), ("chin",))


def _all(n):
    return tuple(range(n))


# (game, sheet): {row: {frames: ops}}  -- row is the sheet's own row (a VF row is one head or one outfit).  This
# game's list: empty until its by-eye check (skin_gate_audit.py) names cells.  VV's own list, for reference (VV art):
VV_ITEMS: dict = {
    # ---- VV1
    ("vv1", "male_heads"): {4: {(0,): F}},
    ("vv1", "female_heads"): {16: {(2, 3, 4): FR}},
    ("vv1", "vvfp_grey_female_heads"): {16: {(2, 3, 4): FR}},
    # woman 12's orange top; women 18 and 19's yellow-white necklace
    ("vv1", "female_bodies01"): {2: {(8,): C}, 8: {(0, 3, 8, 9, 11, 14): C}, 9: {(0, 3, 8, 9, 11, 14): C}},
    ("vv1", "female_bodies11"): {8: {(0, 8, 11): C}, 9: {(0, 8, 11): C}},
    ("vv1", "female_actions01"): {8: {(0, 4, 8): C}, 9: {(0, 4, 5, 8): C}},
    ("vv1", "female_bodies10"): {2: {(8,): FR}},
    # ---- VV2
    ("vv2", "female_heads"): {16: {(5,): F}, 26: {(0, 1, 2, 3, 4, 6): F}},
    ("vv2", "female_heads_old"): {26: {(0, 1, 2, 3, 4): F}, 8: {(2,): FR}},
    ("vv2", "male_heads"): {0: {(2, 5): F}, 7: {(4, 5): E}},
    ("vv2", "male_heads_old"): {7: {(3,): F}, 12: {(0, 1, 2, 3, 4): H}, 14: {(0,): F}},
    ("vv2", "female_bodies00"): {0: {(9, 14): CF}, 7: {(0,): F}},
    ("vv2", "female_bodies10"): {4: {(9, 10, 11): C}},
    ("vv2", "female_actions00"): {4: {(4, 5, 6, 7): CF}},
    ("vv2", "female_actions02"): {4: {(3, 8): FR}},
    # man 16's khaki tunic, man 18's spotted yellow shoulder cloth, man 13's orange shirt
    ("vv2", "male_bodies01"): {6: {(0, 8, 10): C}, 8: {(0, 8): C}},
    ("vv2", "male_actions01"): {6: {(3, 8): CF}, 3: {(4, 5): C}},
    # ---- VV3: the face looking up (frame 7) had its chin and jaw untoned
    ("vv3", "female_heads"): {**{r: {(7,): FC} for r in (0, 3, 5, 7)}, 28: {(3, 7): FC}, 29: {(3, 7): FC}},
    ("vv3", "female_heads_old"): {r: {(7,): FC} for r in (3, 5, 7, 19, 24, 25, 28, 29)},
    ("vv3", "male_heads"): {r: {(7,): FC} for r in (15, 16, 18, 19)},
    # row 8 is woman 18: the free fill reached her straw skirt; skin_audit_fixes_2026_12_06.py takes it back out
    ("vv3", "female_bodies01"): {2: {(2, 3, 8, 9): FR}, 8: {(0, 1, 8, 9, 12): FR}, 9: {(3, 8, 10): FR}},
    ("vv3", "female_bodies11"): {2: {(0, 8, 10): FR}, 8: {(0, 8): FR}, 9: {(0, 3): FR}},
    ("vv3", "female_bodies02"): {8: {(8, 10): FR}},
    ("vv3", "female_bodies12"): {8: {(0, 8): FR}, 7: {(2, 4): FR}, 3: {(0, 1): FR}},
    ("vv3", "female_actions01"): {2: {(4, 8, 12): FR}, 8: {(4, 8, 14, 15): FR}, 9: {(4, 10, 12): FR}},
    ("vv3", "male_actions02"): {7: {(0, 8, 9): FR}},
    # ---- VV4
    # (women 3's gold headdress strings, woman 23's flowers, man 22's orange brows and woman 20's hair lie too
    # near their skin's colors for these rules: left to the owner)
    ("vv4", "BigHeads10"): {0: {(0, 1, 2): BA}, 4: {(0, 1, 2, 3, 4, 5): F}, 5: {(0, 1, 2): F}, 6: {(0,): F}},
    ("vv4", "male_heads00"): {11: {(1, 2, 4, 5, 6): F}},
    ("vv4", "male_heads10"): {0: {(0, 1, 2, 3, 4, 6): BA}, 2: {(0, 1, 2): BA}, 11: {(1, 4, 5, 6, 7): F},
                              16: {(2, 3, 6): FR}, 17: {(0, 1, 4, 6, 7): BA}, 21: {(0, 1, 2, 3, 6, 7): BA}},
    # frames 8-15 of the row were left out until the audit of 2026-12-06 (skin_audit_fixes_2026_12_06.py)
    ("vv4", "male_bodies02"): {8: {_all(16): FR}},
    ("vv4", "male_actions02"): {9: {(0, 3, 4, 5, 6, 7, 14): FR}},
    ("vv4", "female_bodies12"): {7: {(6, 7): FR}},
    # ---- VV5
    ("vv5", "BigBodies"): {6: {(1,): FR}},
    ("vv5", "BigHeads00"): {8: {(3, 4, 5): B}, 17: {(0, 2): B}, 18: {(0, 2, 3, 5): B}, 22: {(0, 2): B},
                            23: {(0, 1, 2): B}, 24: {(0, 1, 2): B, (3, 5): H}, 28: {(3, 4, 5): B + H},
                            10: {(3,): C}},
    ("vv5", "BigHeads10"): {5: {(0, 1, 2): B}, 8: {(3, 5): B}, 13: {(0, 2): B}, 17: {(0, 2): B}, 18: {(0, 2): B},
                            22: {(0,): B}, 23: {(0, 2): B}, 24: {(2,): B, (3, 5): H}, 10: {(3,): C},
                            11: {(0, 1, 2): BA}},
    ("vv5", "male_heads10"): {11: {(1, 4, 5, 6): F}},
    ("vv5", "female_bodies01"): {0: {(0, 1, 2, 9, 10, 11, 12, 13): FR}},
    ("vv5", "female_bodies11"): {0: {(0, 1, 2, 11, 12, 13): FR}},
    ("vv5", "female_bodies00"): {4: {(13,): FR}},
    ("vv5", "female_bodies10"): {4: {(13,): FR}},
    ("vv5", "male_bodies02"): {6: {(2, 3, 5, 7): FR}},
    ("vv5", "female_bodies12"): {4: {(0, 1, 6): FR}},   # added by the audit of 2026-12-06
    ("vv5", "male_actions00"): {5: {(8, 16): FR}},
}
ITEMS: dict = {}


def stock(game, stem):
    return M.stock(stem)


def cell_of(game, stem):
    spec = M.spec_named(f"{stem}.png")
    return spec["cell"], spec["kind"] == "heads"


def _hue(lc):
    return np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))


def palettes(lc, op, m, heads, cw, fixed=()):
    """(skin, rest) of one sheet row: the skin is its marked inner pixels (a head's lower face, where no fringe
    falls), kept near their middle; the rest is its unmarked pixels two or more pixels from the mark."""
    inner = m & op & ndimage.binary_erosion(m, N8) & (lc[..., 0] >= 0.22)
    if heads:
        for x0 in range(0, m.shape[1], cw):
            yy = np.nonzero(m[:, x0:x0 + cw].any(1))[0]
            if len(yy):
                inner[:(yy[0] + yy[-1]) // 2, x0:x0 + cw] = False
    if inner.sum() < 20:
        inner = m & op & (lc[..., 0] >= 0.22)
    med = np.median(lc[inner], 0)
    near = inner & (np.sqrt(((lc - med) ** 2).sum(-1)) < 0.12)
    if near.sum() >= 20:
        inner = near
    rest = op & ~ndimage.binary_dilation(m, N8, iterations=2)
    every = m & op & (lc[..., 0] >= 0.22)
    skin_all = S.subsample(lc[every], 1200, 3)
    pal = {"core": S.subsample(lc[inner], 900, 1), "all": skin_all,
           "rest": S.subsample(lc[rest], 900, 2), "med": med, "med_all": np.median(lc[every], 0), "heads": heads}
    # what a pixel to add is weighed against: the frames being fixed are no reference (their own untoned skin
    # would count as the rest), and on a body neither is a skin color some frame left out (a limb's edge another
    # frame marks; the neighbor rule keeps a body's growth out of a cloth that near)
    grow = rest.copy()
    for col in fixed:
        grow[:, col * cw:(col + 1) * cw] = False
    if not heads:
        grow[grow] = S.dist_to(skin_all, lc[grow]) > REST_GAP
    pal["rest_grow"] = S.subsample(lc[grow], 900, 2) if grow.sum() >= 20 else pal["rest"]
    return pal


def fix_cell(lc, op, m, ops, pal, big):
    """Fix one frame (m changed in place) against its row's palettes.  Returns (pixels out, pixels in)."""
    out_n = in_n = 0
    skin, rest, med = pal["core"], pal["rest"], pal["med"]
    lum = lc[..., 0]
    chroma = np.hypot(lc[..., 1], lc[..., 2])
    eyes = V.eye_whites(lc, op, V.BIG_PUPIL_MAX if big else V.PUPIL_MAX)
    if "eyes" in ops:
        dark = op & (lum < 0.40)
        white = op & (lum >= 0.70) & (chroma < 0.06) & ndimage.binary_dilation(dark, N8, iterations=2)
        take = m & (white | eyes)
        m[take] = False
        out_n += int(take.sum())
    brow = np.zeros_like(m)
    if pal["heads"] and eyes.any():
        # the band just above the eyes, as wide as the eyes: a brow there is far from the lower face's colors
        # and of another hue or more colorful (the forehead's own shading near the hairline is only darker)
        ey, ex = np.nonzero(eyes)
        band = np.zeros_like(m)
        band[max(0, ey.min() - (BROW_BAND_BIG if big else BROW_BAND)):ey.min() + 1,
             max(0, ex.min() - 4):ex.max() + 5] = True
        sel = op & band
        if sel.any():
            c = lc[sel]
            ds = S.dist_to(skin, c)
            fh = float(np.degrees(np.arctan2(med[2], med[1])))
            hue = np.abs((_hue(c) - fh + 180) % 360 - 180)
            cc = np.hypot(c[:, 1], c[:, 2])
            brow[sel] = (ds > BROW_FAR) & ((hue > 20) | (cc > 1.5 * float(np.hypot(med[1], med[2]))))
    if "brows" in ops:
        take = m & brow
        m[take] = False
        out_n += int(take.sum())
    if "cloth" in ops:
        sel = m & op
        if sel.any():
            ds = S.dist_to(skin, lc[sel])
            dr = S.dist_to(rest, lc[sel])
            take = np.zeros_like(m)
            # a head's edge shading lies between its face and its hair: only a pixel much nearer the hair is hair
            take[sel] = dr < ds * (HEAD_CLOTH_RATIO if pal["heads"] else CLOTH_RATIO)
            # a dark outline is the skin's own edge, however near the clothes' or the hair's shadows it lies
            take &= lum >= float(med[0]) - EDGE_DARK
            m[take] = False
            if pal["heads"]:
                # a pixel the face closes all around is the face's own shading, never a hair strand
                back = take & ndimage.binary_fill_holes(m) & ~eyes
                m[back] = True
                take &= ~back
            out_n += int(take.sum())
    if {"fill", "free", "bald", "chin"} & set(ops):
        # the row's skin as it is marked, its shading and lit parts too (a frame that shows the scalp or the
        # jaw whole gives the colors another frame left out)
        skin_all, mall = pal["all"], pal["med_all"]
        fh = float(np.degrees(np.arctan2(mall[2], mall[1])))
        medC = float(np.hypot(mall[1], mall[2]))
        reach = FREE_REACH if ("free" in ops or "bald" in ops) else 1
        # an eye's rim (its lashes and lids' color) stays as the art drew it
        rim = ndimage.binary_dilation(eyes, N8, iterations=1) | brow
        below = np.zeros_like(m)
        if "chin" in ops and m.any():
            # the chin lies below the marked face, the eyes and brows well above its lowest rows (and a small
            # head's light hair there can pass for an eye white)
            below[np.nonzero(m)[0].max() - CHIN_UP:] = True
            rim &= ~below
        for _ in range(FILL_ROUNDS):
            cand = (ndimage.binary_dilation(m, N8, iterations=reach) & op & ~m & ~rim
                    & (lum >= mall[0] - np.where(below, CHIN_DARK, DARK)))
            if not cand.any():
                break
            c = lc[cand]
            ds = S.dist_to(skin_all, c)
            dr = S.dist_to(pal["rest_grow"] if "free" in ops else rest, c)
            hue = np.abs((_hue(c) - fh + 180) % 360 - 180)
            cc = np.hypot(c[:, 1], c[:, 2])
            ok = (ds <= FILL_NEAR) & (ds < dr * FILL_RATIO)
            # a highlight of the skin: its hue, lighter than its middle, nearer the skin than the rest
            ok |= (hue < 25) & (cc > medC * 0.5) & (c[:, 0] >= mall[0]) & (ds < dr)
            # its shading: its hue and colorfulness, darker, nearer the skin than the rest
            ok |= ((hue < 15) & (cc > medC * 0.6) & (cc < medC * 1.5) & (c[:, 0] > mall[0] - DARK)
                   & (ds < dr * 0.8))
            if "chin" in ops:
                # a chin and jaw below the marked face (light hair lies beside it, and brows the color of the
                # hair above): only there, the skin's own colors or colorfulness and its hue, with skin on 3 or
                # more sides
                ok = (below[cand] & ((ds <= CHIN_NEAR) | ((cc > medC * 0.7) & (cc < medC * 1.6))) & (hue < 30)
                       & (ndimage.convolve(m.astype(int), np.ones((3, 3), int), mode="constant")[cand] >= 3))
            if "bald" in ops:
                # a bald scalp: as near the marked skin as the face's own colors are, whatever its hue
                # (its own colors lie unmarked in the frames that left it out, so the rest is not asked)
                # A scalp is lit: lighter than the skin's middle, no more colorful than the skin, and not gray
                # (orange or brown hair is darker and more colorful, gray hair has no color)
                ok |= ((ds <= BALD_NEAR) & (c[:, 0] >= mall[0]) & (cc <= medC * 1.3) & (cc >= 0.04))
            else:
                ok &= hue < 50
            if not pal["heads"]:
                k = np.ones((3, 3), int)
                sk = ndimage.convolve(m.astype(int), k, mode="constant")
                outside = ndimage.convolve((~op).astype(int), k, mode="constant", cval=1)
                # the rim light on a limb's own edge: the skin's hue, lighter than its middle, on the sprite's
                # edge with skin on 3 or more sides (a cloth beside it in the same light is no nearer)
                ok |= ((hue < 25) & (cc > medC * 0.4) & (c[:, 0] >= mall[0])
                       & (outside[cand] >= 3) & (sk[cand] >= 3))
            grow = np.zeros_like(m)
            grow[cand] = ok
            if not pal["heads"]:
                # on a body only a notch or a gap the skin closes around grows (a straw or tan cloth beside the
                # skin is as near its colors, but lies outside it): 4 or more of its 8 neighbors are skin, or 2 or
                # more are and the rest of 5 lie outside the sprite (a light speck on the skin's own edge)
                grow &= (sk >= BODY_NEIGHBORS) | ((sk >= 2) & (sk + outside >= 5))
            if not grow.any():
                break
            m |= grow
            in_n += int(grow.sum())
        # a near-white highlight set in the skin (6 or more of its 8 neighbors skin), never an eye white
        around = ndimage.convolve(m.astype(int), np.ones((3, 3), int), mode="constant")
        spec = op & ~m & ~eyes & (lum >= 0.85) & (chroma < 0.05) & (around >= 6)
        m |= spec
        in_n += int(spec.sum())
    # specks a removal left apart from the body or face
    lab_, n = ndimage.label(m, N8)
    if n > 1 and {"cloth", "brows", "eyes"} & set(ops):
        sizes = np.bincount(lab_.ravel())[1:]
        for i in np.nonzero(sizes <= 2)[0]:
            m[lab_ == i + 1] = False
            out_n += int(sizes[i])
    return out_n, in_n


def fix_sheet(game, stem, rows, marks):
    a = stock(game, stem)
    A = a[..., 3]
    new = M.read_mask(stem, marks) > 0
    lc = S.lab(a)
    (cw, ch), heads = cell_of(game, stem)
    big = M.spec_named(stem)["big"]
    report = []
    for row, frames in sorted(rows.items()):
        ys = slice(row * ch, (row + 1) * ch)
        pal = palettes(lc[ys], A[ys] == 255, new[ys], heads, cw, sorted({c for cs in frames for c in cs}))
        for cols, ops in frames.items():
            for col in cols:
                xs = slice(col * cw, (col + 1) * cw)
                o, i = fix_cell(lc[ys, xs], A[ys, xs] > 0, new[ys, xs], ops, pal, big)
                report.append((row, col, "+".join(ops), o, i))
    return new, A, report


def full_marks(new, alpha):
    """The whole mask (VV: mask.png and every tone layer whole)."""
    return M.full_marks(new, alpha)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    p.add_argument("--only", nargs="*", default=None, help="game:sheet to do (default: every listed sheet)")
    p.add_argument("--write", action="store_true", help="write the marks and pin them")
    args = p.parse_args(argv)
    M.IMAGES, M.MARKS = args.images, args.marks
    if not ITEMS:
        print(f"{M.GAME}: no cells listed (ITEMS is empty); nothing to fix", flush=True)
    for (game, stem), rows in ITEMS.items():
        if not M.only_wanted(args.only, stem):
            continue
        new, A, report = fix_sheet(game, stem, rows, args.marks)
        for row, col, ops, o, i in report:
            print(f"{game} {stem} row {row} frame {col} {ops}: {o} out, {i} in", flush=True)
        if args.write:
            M.write_mask(stem, full_marks(new, A), args.marks)


if __name__ == "__main__":
    main()
