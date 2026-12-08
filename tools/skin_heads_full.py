"""Heads: every skin pixel whole skin, and no eye white toned.

Ported from the Virtual Villagers patcher's scripts/skin_vv45_heads_full.py (its VV4/VV5 heads, 2026-12-04; VF1 and
VF2, the same file in both patchers), on every Virtual Families head sheet (female_heads00/10, male_heads00/10,
bigheads00/10).  The owner, 2026-12-04: "Heads still ahve lots of bright pixels. Both male and esp Female".  VV's main
cause was a part share: a head pixel marked as skin with less than the whole tone, so the game's own light color
showed through.  On a VF mask that is a soft (8-bit) mask's part-skin pixel (1..254); here every pixel the mask marks
on a head sheet becomes whole skin (255).

Eye whites are never toned (the owner, 2026-12-04): an eye's white is a near-white pixel (L at least EYE_L, chroma
under EYE_C, OKLab) touching a pupil (a dark patch, L under EYE_DARK, of at most a pupil's size: PUPIL_MAX pixels on
the 56 x 56 heads, BIG_PUPIL_MAX on the 99 x 94 bigheads) or an iris (chroma at least EYE_IRIS_C, blue, green or
purple), and the near-white touching those.  Such a pixel is taken out of the mask.

Nothing is added to a mask: only the shares change, and eye whites come out.  Without --write it only reports.

    python skin_heads_full.py --images "<vanilla game>/Images" [--marks <masks folder>] [--write]

See docs/skin-tones/vv-tools.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_vf_marks as M  # noqa: E402

TONES = M.TONES
N8 = np.ones((3, 3), bool)
EYE_L, EYE_C, EYE_DARK, EYE_IRIS_C = 0.80, 0.05, 0.45, 0.05
PUPIL_MAX, BIG_PUPIL_MAX = 16, 64


def stock(images, game, stem):
    M.IMAGES = images
    return M.stock(stem)


def eye_whites(lc, op, pupil_max=PUPIL_MAX):
    lum = lc[..., 0]
    chroma = np.hypot(lc[..., 1], lc[..., 2])
    hue = np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))
    dark = op & (lum < EYE_DARK)
    lab_, n = ndimage.label(dark, N8)
    small = np.bincount(lab_.ravel(), minlength=n + 1) <= pupil_max
    small[0] = False
    iris = op & (chroma >= EYE_IRIS_C) & ((hue <= -40) | (hue >= 110))
    core = small[lab_] | iris
    near_white = op & (lum >= EYE_L) & (chroma < EYE_C)
    w = near_white & ndimage.binary_dilation(core, N8)
    return w | (near_white & ndimage.binary_dilation(w, N8))


def full_marks(skin, alpha):
    return M.full_marks(skin, alpha)


def fix_sheet(images, marks_root, game, stem):
    """(the whole mask, report) of one head sheet."""
    a = stock(images, game, stem)
    A = a[..., 3]
    values = M.read_mask(stem, marks_root)
    mask = values > 0
    big = M.spec_named(stem, marks_root)["big"]
    eyes = eye_whites(M.lab(a), A > 0, BIG_PUPIL_MAX if big else PUPIL_MAX)
    skin = mask & (A > 0) & ~eyes
    report = {"skin": int(skin.sum()), "eye whites out": int((mask & eyes).sum()),
              "part shares made whole": int((skin & (values < 255)).sum())}
    return full_marks(skin, A), report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    p.add_argument("--write", action="store_true", help="write the marks and pin them")
    args = p.parse_args(argv)
    M.MARKS = args.marks
    for spec in M.sheets_of(args.marks):
        if spec["kind"] != "heads":
            continue
        marks, report = fix_sheet(args.images, args.marks, M.GAME, spec["stem"])
        print(M.GAME, spec["stem"], report, flush=True)
        if args.write:
            M.write_mask(spec["stem"], marks, args.marks)


if __name__ == "__main__":
    main()
