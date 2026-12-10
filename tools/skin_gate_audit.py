"""The release gate's audit: every head and body skin mask, by the numbers and by eye (read only).

Ported from the Virtual Villagers patcher's v1.35.103 release gate (the owner, 2026-12-05: "Check all the heads and
bodies for the release", every game, numeric and by eye; VF1 and VF2, the same file in both patchers).  Two parts:

1. The numeric audit, per sheet and cell (one villager's frame):
   a_in     untoned light pixels inside skin: unmarked, opaque, closed in by the mask (a hole of the mask, or 6+ of
            8 neighbors marked), as light as the row's skin middle less 0.05, of the skin's hue and nearer the
            row's skin colors than its cloth or hair; never an eye white or eye feature, dark, a lip or an odd hue
   a_edge   untoned light pixels on the mask's rim (touching it), skin-like as above and as light as the skin middle
   b_eye    toned eye whites (skin_anatomy.eye_whites inside skin_anatomy.eye_boxes)          [heads]
   b_brow   toned brows: marked, inside, darker than the skin middle by 0.25, in the band above the eyes  [heads]
   b_lip    toned lips: marked red, darker and pinker than the face (skin_marks_audit's rule)  [heads]
   c_bleed  toned pixels nearer the row's cloth or hair than its skin (under 0.6 times, and over 0.05 from skin)
   c_odd    toned inner pixels of a hue no skin has (blue, green, purple; chroma 0.05 or more)
   approved b_eye and c_odd pixels the owner approved as skin, counted here and not as faults (skin_vf_marks.
            approved_skin: the reviewed light forehead pixels of 2026-12-10)                  [heads]
   d_part   marked pixels that are only part skin (skin_vf_marks.part_shares: the game's light color shows through)
   VV's d_diff (a tone layer differing from mask.png) has no VF counterpart: a VF sheet has one mask, no layers.
   Writes <out>/cells.csv (one line per cell with any count) and <out>/sheets.csv (one line per sheet).

2. The contact sheets: per sheet, per villager row three strips -- the game's art, Porcelain (tone 1) and Ebony
   (tone 10), toned by the patcher's own recolor (skin_vf_marks.toned_sheet) -- 2x (3x for the small heads), on
   the game's green.  A cell the audit flagged gets a box on its Ebony strip: red for a_in, b_eye, b_brow, b_lip or
   c_odd, yellow for c_bleed of 5 or more.  Long rows (VF2's Holiday strips of 56 frames) wrap at WRAP frames.  The
   held baby (carrying.png, cell 3 of row 0) is one picture, 8x.  Files: <out>/<game>/<game>_<sheet>_rowsNN-NN.png.

VF2's Holiday outfits are in both when their art is found (skin_vf_marks.holiday_available).

    python skin_gate_audit.py --images "<vanilla game>/Images" --out <folder outside the repo> [--marks <masks>]
                              [--only <sheet> ...] [--no-pictures] [--jobs N]

Nothing in the repo is written.  See docs/skin-tones/vv-tools.md.
"""
from __future__ import annotations

import argparse
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_anatomy as SA  # noqa: E402
import skin_vf_marks as M  # noqa: E402

N8 = np.ones((3, 3), bool)
K = np.ones((3, 3), int)
COUNTS = ("a_in", "a_edge", "b_eye", "b_brow", "b_lip", "c_bleed", "c_odd", "approved")
Z = 2                    # contact sheets: 2x (3x for the 56 x 56 heads)
BG = (104, 142, 78)      # the game's green behind the art
WRAP = 16                # a row of more frames than this wraps
PORCELAIN, EBONY = 1, M.TONES


def hue(lc):
    return np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))


def audit_sheet(spec, a, values):
    """(cells, d_part, flag picture) of one sheet: VV's gate audit, cell by cell."""
    A = a[..., 3].astype(np.int32)
    op_all = A > 0
    mask = (values > 0) & op_all
    d_part = M.part_shares(values, A)
    lc = M.lab(a)
    hh, ww = A.shape
    cw, ch = spec["cell"]
    big = spec["big"]
    heads = spec["kind"] == "heads"
    cells = []
    flag = np.zeros(A.shape, np.uint8)   # 1 a_in, 2 a_edge, 3 b_*, 4 c_*
    sheet_core = None
    for r in range(hh // ch):
        ys = slice(r * ch, (r + 1) * ch)
        mr, opr, lcr = mask[ys], op_all[ys], lc[ys]
        full = A[ys] == 255
        if mr.sum() == 0:
            continue
        inner = mr & full & ndimage.binary_erosion(mr, N8) & (lcr[..., 0] >= 0.22)
        if inner.sum() < 15:
            inner = mr & full & (lcr[..., 0] >= 0.22)
        if inner.sum() < 8:
            core = sheet_core if sheet_core is not None else M.subsample(lcr[mr], 400, 1)
        else:
            core = M.subsample(lcr[inner], 700, 1)
            if sheet_core is None:
                sheet_core = core
        med = np.median(core, 0)
        medL = float(med[0])
        medC = float(np.hypot(med[1], med[2]))
        medH = float(np.degrees(np.arctan2(med[2], med[1])))
        restm = opr & full & ~ndimage.binary_dilation(mr, N8, iterations=2)
        rest = M.subsample(lcr[restm], 700, 2)
        for c in range(ww // cw):
            xs = slice(c * cw, (c + 1) * cw)
            op = opr[:, xs]
            m = mr[:, xs]
            if m.sum() == 0:
                continue
            l3 = lcr[:, xs]
            lum = l3[..., 0]
            chm = np.hypot(l3[..., 1], l3[..., 2])
            hu = hue(l3)
            dh = np.abs((hu - medH + 180) % 360 - 180)
            eyes = SA.eye_whites(l3, op, big) if heads else np.zeros_like(op)
            dark = op & (lum < medL - 0.25)
            da = l3[..., 1] - float(med[1])
            db = float(med[2]) - l3[..., 2]
            pinker = (da >= 0.04) & ((db >= 0.03) | (da >= 0.08))
            lips = (op & pinker & (hu < 35) & (hu > -60) & (chm >= 0.08) & (lum < medL - 0.10)) if heads \
                else np.zeros_like(op)
            odd = op & (chm >= 0.05) & ((hu <= -40) | (hu >= 110))
            gray = op & (chm < 0.02) & (lum < 0.88)
            feature = eyes | dark | lips | odd | gray | ndimage.binary_dilation(eyes, N8)
            nb = ndimage.convolve(m.astype(int), K, mode="constant")
            cand = op & ~m
            inside = (ndimage.binary_fill_holes(m) & cand) | (cand & (nb >= 6))
            near_m = cand & ndimage.binary_dilation(m, N8, iterations=2)
            ds = np.full(op.shape, 9.0)
            dr = np.full(op.shape, 9.0)
            if near_m.any():
                ds[near_m] = M.dist_to(core, l3[near_m])
                dr[near_m] = M.dist_to(rest, l3[near_m]) if len(rest) else 9.0
            notcol = chm <= 1.5 * medC + 0.02
            skinlike = ((((ds <= 0.05) & (ds < dr)) | ((dh < 25) & (chm >= 0.4 * medC) & (ds < dr))) & notcol)
            white = (lum >= 0.85) & (chm < 0.05)
            a_in = inside & ~feature & (lum >= medL - 0.05) & (skinlike | (white & (nb >= 7)))
            rim = cand & ndimage.binary_dilation(m, N8) & ~a_in & ~feature
            a_edge = rim & (lum >= medL) & (dh < 30) & (chm >= 0.3 * medC) & notcol & (ds <= 0.08) & (ds < dr)
            b_eye = (m & eyes & SA.eye_boxes(l3, op, big)) if heads else np.zeros_like(m)
            b_brow = np.zeros_like(m)
            b_lip = np.zeros_like(m)
            if heads:
                if eyes.any():
                    ey, ex = np.nonzero(eyes)
                    band = np.zeros_like(m)
                    band[max(0, ey.min() - (14 if big else 6)):ey.min(), max(0, ex.min() - 3):ex.max() + 4] = True
                    b_brow = m & band & ndimage.binary_erosion(m, N8) & (lum < medL - 0.25)
                b_lip = m & lips
            mm = m & (A[ys][:, xs] == 255)
            c_bleed = np.zeros_like(m)
            if mm.any() and len(rest):
                dsm = M.dist_to(core, l3[mm])
                drm = M.dist_to(rest, l3[mm])
                c_bleed[mm] = (drm < 0.6 * dsm) & (l3[mm][:, 0] >= medL - 0.15) & (dsm > 0.05)
            edge = m & ~ndimage.binary_erosion(m, N8)
            c_odd = m & ~edge & odd
            # the owner's approved skin (skin_vf_marks.approved_skin) is counted apart, never as a fault
            ok = (M.approved_skin(spec["stem"], r, c, m.shape) & m) if heads else np.zeros_like(m)
            approved = (b_eye | c_odd) & ok
            b_eye &= ~ok
            c_odd &= ~ok
            cells.append(dict(game=M.GAME, sheet=spec["stem"], row=r, col=c, mask_px=int(m.sum()),
                              a_in=int(a_in.sum()), a_edge=int(a_edge.sum()), b_eye=int(b_eye.sum()),
                              b_brow=int(b_brow.sum()), b_lip=int(b_lip.sum()), c_bleed=int(c_bleed.sum()),
                              c_odd=int(c_odd.sum()), approved=int(approved.sum())))
            f = flag[ys][:, xs]
            f[a_edge] = 2
            f[a_in] = 1
            f[b_eye | b_brow | b_lip] = 3
            f[c_bleed | c_odd] = 4
    return cells, d_part, flag


def box_of(cell):
    """"red", "yellow" or None: the contact sheet's box for one audited cell."""
    if cell["a_in"] + cell["b_eye"] + cell["b_brow"] + cell["b_lip"] + cell["c_odd"] > 0:
        return "red"
    return "yellow" if cell["c_bleed"] >= 5 else None


def on_bg(arr, bg=BG):
    """An RGBA picture over the game's green."""
    a = arr[..., 3:4].astype(np.float64) / 255
    rgb = arr[..., :3] * a + np.array(bg, np.float64) * (1 - a)
    return Image.fromarray(np.round(rgb).astype(np.uint8), "RGB")


def strip(arr, z):
    im = on_bg(arr)
    return im.resize((im.width * z, im.height * z), Image.NEAREST)


def row_block(stem, r, sheets, cw, ch, flags, z, first=0, count=None):
    """Three strips (art, Porcelain, Ebony) of row `r`, frames first .. first+count-1."""
    ys = slice(r * ch, (r + 1) * ch)
    count = count or sheets[0].shape[1] // cw
    xs = slice(first * cw, (first + count) * cw)
    a, po, eb = (s[ys, xs] for s in sheets)
    blk = Image.new("RGB", (a.shape[1] * z + 70, 3 * ch * z + 4), (25, 25, 25))
    d = ImageDraw.Draw(blk)
    for i, (label, s) in enumerate((("art", a), ("Porc", po), ("Ebony", eb))):
        blk.paste(strip(s, z), (70, i * ch * z + 2 * i))
        d.text((2, i * ch * z + 2 * i + 4), label, fill=(255, 255, 255))
    d.text((2, 3 * ch * z - 14), f"row {r}" + (f" f{first}" if first else ""), fill=(255, 255, 0))
    for c in range(count):
        f = flags.get((stem, r, first + c))
        if f:
            x0, y0 = 70 + c * cw * z, 2 * ch * z + 4
            d.rectangle([x0, y0, x0 + cw * z - 1, y0 + ch * z - 1],
                        outline=(255, 0, 0) if f == "red" else (255, 220, 0), width=2)
    for c in range(1, count):
        x = 70 + c * cw * z
        d.line([x, 0, x, blk.height], fill=(60, 60, 60))
    return blk


def contact_sheets(spec, sheets, flags, out):
    """Write one sheet's contact sheets; returns their paths."""
    game, stem = M.GAME, spec["stem"]
    cw, ch = spec["cell"]
    safe = stem.replace("/", "_")
    folder = out / game
    folder.mkdir(parents=True, exist_ok=True)
    if spec["kind"] == "baby":
        cx, cy = M.BABY_CELL, 0
        crop = [s[cy * ch:(cy + 1) * ch, cx * cw:(cx + 1) * cw] for s in sheets]
        pic = Image.new("RGB", (3 * cw * 8 + 40, ch * 8 + 20), (25, 25, 25))
        for i, s in enumerate(crop):
            pic.paste(strip(s, 8), (i * (cw * 8 + 20), 20))
        ImageDraw.Draw(pic).text((2, 2), f"{game} carrying (held baby): art | Porcelain | Ebony",
                                 fill=(255, 255, 255))
        p = folder / f"{game}_{safe}_baby.png"
        pic.save(p)
        return [p]
    z = 3 if (spec["kind"] == "heads" and cw < 80) else Z
    ncol = sheets[0].shape[1] // cw
    blocks, nums = [], []
    for r in range(sheets[0].shape[0] // ch):
        if not (sheets[0][r * ch:(r + 1) * ch, :, 3] > 0).any():
            continue
        for first in range(0, ncol, WRAP if ncol > WRAP else ncol):
            blocks.append(row_block(stem, r, sheets, cw, ch, flags, z, first, min(WRAP, ncol - first)
                                    if ncol > WRAP else ncol))
            nums.append(r)
    if not blocks:
        return []
    side = 2 if blocks[0].width <= 1100 else 1
    per = {1: 5, 2: 10}[side] if ch <= 65 else (6 if side == 2 else 3)
    if ch > 100:
        per = 2 * side
    paths = []
    for k in range(0, len(blocks), per):
        grp, rows = blocks[k:k + per], nums[k:k + per]
        nrow = (len(grp) + side - 1) // side
        bw, bh = max(b.width for b in grp), max(b.height for b in grp)
        pic = Image.new("RGB", (side * (bw + 12), nrow * (bh + 10) + 22), (10, 10, 10))
        ImageDraw.Draw(pic).text((4, 4), f"{game} {stem}  rows {rows[0]}-{rows[-1]}  (art / Porcelain / Ebony; "
                                         "red box = audit flag, yellow = cloth/hair-like toned)", fill=(255, 255, 255))
        for i, b in enumerate(grp):
            pic.paste(b, ((i % side) * (bw + 12), 22 + (i // side) * (bh + 10)))
        part = f"_{k // per:02d}" if len(set(nums)) < len(nums) else ""     # a wrapped row: its pictures numbered
        p = folder / f"{game}_{safe}_rows{rows[0]:02d}-{rows[-1]:02d}{part}.png"
        pic.save(p)
        paths.append(p)
    return paths


def do_sheet(job):
    images, marks, stem, out, pictures = job
    M.IMAGES, M.MARKS = images, marks
    spec = M.spec_named(stem, marks)
    a = M.stock(stem)
    values = M.read_mask(stem, marks)
    cells, d_part, _flag = audit_sheet(spec, a, values)
    paths = []
    if pictures:
        flags = {(c["sheet"], c["row"], c["col"]): box_of(c) for c in cells if box_of(c)}
        toned = M.toned_sheet(spec, a, values, (PORCELAIN, EBONY))
        paths = contact_sheets(spec, [a, toned[PORCELAIN], toned[EBONY]], flags, out)
    return stem, cells, d_part, [str(p) for p in paths]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True, help="a folder outside the repo for the csv files and pictures")
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    p.add_argument("--only", nargs="*", default=None, help="game:sheet or sheet to do (default: every sheet)")
    p.add_argument("--no-pictures", action="store_true", help="only the numeric audit")
    p.add_argument("--jobs", type=int, default=6)
    args = p.parse_args(argv)
    M.IMAGES, M.MARKS = args.images, args.marks
    if args.out.resolve().is_relative_to(M.ROOT.resolve()):
        raise SystemExit("--out must be outside the repo: the gate's pictures are made from the game's art")
    args.out.mkdir(parents=True, exist_ok=True)
    stems = [s["stem"] for s in M.all_sheets(args.marks) if M.only_wanted(args.only, s["stem"])]
    for s in M.holiday_sheets(args.marks):
        if not M.holiday_available(s["stem"]) and M.only_wanted(args.only, s["stem"]):
            print(f"{M.GAME} {s['stem']}: no art found (the Holiday art is the patcher's)", flush=True)
    jobs = [(args.images, args.marks, stem, args.out, not args.no_pictures) for stem in stems]
    allcells, sheets = [], []
    with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        for stem, cells, d_part, paths in ex.map(do_sheet, jobs):
            tot = {k: sum(c[k] for c in cells) for k in COUNTS}
            boxes = [box_of(c) for c in cells]
            sheets.append(dict(game=M.GAME, sheet=stem, **tot, d_part=d_part, red_cells=boxes.count("red"),
                               yellow_cells=boxes.count("yellow")))
            allcells.extend(c for c in cells if any(c[k] for k in COUNTS))
            print(f"{M.GAME} {stem}: " + ", ".join(f"{k} {tot[k]}" for k in COUNTS)
                  + f", d_part {d_part}, red cells {boxes.count('red')}, yellow cells {boxes.count('yellow')}",
                  flush=True)
            for path in paths:
                print(f"    {path}", flush=True)
    with open(args.out / "cells.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["game", "sheet", "row", "col", "mask_px", *COUNTS])
        w.writeheader()
        w.writerows(allcells)
    with open(args.out / "sheets.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["game", "sheet", *COUNTS, "d_part", "red_cells", "yellow_cells"])
        w.writeheader()
        w.writerows(sheets)
    print(f"{M.GAME} TOTAL: " + ", ".join(f"{k} {sum(s[k] for s in sheets)}" for k in COUNTS)
          + f", d_part {sum(s['d_part'] for s in sheets)}, red cells {sum(s['red_cells'] for s in sheets)}"
          + f", yellow cells {sum(s['yellow_cells'] for s in sheets)}", flush=True)


if __name__ == "__main__":
    main()
