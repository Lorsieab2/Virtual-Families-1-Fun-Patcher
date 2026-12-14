#!/usr/bin/env python3
r"""Skin Tones (VF1 and VF2, the same file in both patchers): before/after pictures, difference maps and a
containment check for a change to the shipped skin masks.

    skin_mask_previews.py --art-module <the patcher's skin art module .py> --images "<vanilla game>\Images"
        --before <folder of the shipped masks before> --after <folder of the shipped masks after>
        --changes <changes.json of skin_masks_from_descriptions.py> --out <a new folder>

The recolour is the patcher's own (VF1 patcher/vf1_skin_art.py, VF2 src/vf2_skin_art.py: Band and share), so a
preview is what the game draws.  For every sheet with a changed mask it writes:
  * "<sheet> - difference map.png": the sheet in grey, skin in both masks green, newly skin red, no longer skin blue;
  * "<sheet> - before and after.png": every changed row, six of its frames, each as the game's art and in the
    lightest (S1), middle (S5) and darkest (S10) tone, the old mask's line above the new mask's line;
and "validation.txt": per sheet, the sizes and the mask changes (added pixels only on the sprite, removed pixels only
from the old mask), and per previewed row and tone, that the recolour changed no pixel outside the new mask and no
alpha.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None

# sheet: (columns, rows)
LAYOUT = {
    "male_bodies00": (32, 50), "female_bodies00": (32, 50), "male_actions00": (15, 50), "female_actions00": (15, 50),
    "male_sit00": (9, 50), "female_sit00": (9, 50), "highrez_bodies_final2": (2, 50),
    "male_heads00": (12, 50), "male_heads10": (12, 50), "female_heads00": (12, 50), "female_heads10": (12, 50),
    "bigheads00": (6, 50), "bigheads10": (6, 50), "carrying": (13, 6),
}
TONES = (1, 5, 10)
FRAMES = 6
BG = (96, 96, 96)


def load_module(path: Path):
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mask_values(path: Path) -> np.ndarray:
    im = Image.open(path)
    a = np.array(im.convert("L"))
    return a


def cell_size(sheet: str, art: np.ndarray):
    cols, rows = LAYOUT[sheet]
    w = art.shape[1] // cols
    h = w if sheet == "carrying" else art.shape[0] // rows
    return h, w


def toned_band(mod, band: np.ndarray, values: np.ndarray, tone: int, cell: int, people: int) -> np.ndarray:
    """The patcher's recolour of one row of cells (RGBA band, mask values 0..255 of the same size; cells `cell` pixels
    across, `people` people side by side), each person shaded once for all their frames as the patcher does."""
    data = band.tobytes()
    flat_v = values.reshape(-1)
    alpha = band[..., 3].reshape(-1)
    idx = np.nonzero(flat_v)[0]
    shares = {int(i): mod.share(int(flat_v[i]), int(alpha[i])) for i in idx}
    shares = {i: s for i, s in shares.items() if s}
    outline = [i for i in shares if flat_v[i] == mod.MASK_OUTLINE]     # the skin's outline: toned, never counted
    try:
        skin = mod.Band(data, shares, band.shape[1], cell, people, outline=outline)  # VF2: {pixel: share}
        _ = skin.shares
    except (TypeError, AttributeError):
        skin = mod.Band(data, list(shares), {i: s for i, s in shares.items() if s < 255},   # VF1
                        band.shape[1], cell, people, outline=outline)
    out = band.copy().reshape(-1, 4)
    for i, rgb in skin.toned(tone).items():
        out[i, :3] = rgb
    return out.reshape(band.shape)


def on_bg(a: np.ndarray) -> np.ndarray:
    al = a[..., 3:4].astype(float) / 255
    return (a[..., :3] * al + np.array(BG) * (1 - al)).astype(np.uint8)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--art-module", required=True, type=Path)
    ap.add_argument("--images", required=True, type=Path)
    ap.add_argument("--before", required=True, type=Path)
    ap.add_argument("--after", required=True, type=Path)
    ap.add_argument("--changes", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    mod = load_module(args.art_module)
    changes = json.loads(args.changes.read_text(encoding="utf-8"))
    rows_of: dict[str, set] = {}
    for sheet, r, _c, _a, _rm in changes["changes"]:
        rows_of.setdefault(sheet, set()).add(r)
    args.out.mkdir(parents=True, exist_ok=True)
    report = [f"{changes['game']}: before/after check of the shipped skin masks", ""]
    bad = 0
    for sheet in LAYOUT:
        before_p, after_p = args.before / f"{sheet}.png", args.after / f"{sheet}.png"
        art = np.array(Image.open(args.images / f"{sheet}.png").convert("RGBA"))
        old, new = mask_values(before_p), mask_values(after_p)
        if old.shape != art.shape[:2] or new.shape != art.shape[:2]:
            report.append(f"{sheet}: SIZE MISMATCH (art {art.shape[1]}x{art.shape[0]})")
            bad += 1
            continue
        ok, nk = old > 0, new > 0
        added, removed = nk & ~ok, ok & ~nk
        softened = (old != new) & ok & nk
        if not (added.any() or removed.any() or softened.any()):
            continue
        on_sprite = int((added & (art[..., 3] == 0)).sum())
        report.append(f"{sheet}: {art.shape[1]} x {art.shape[0]}, masks the same size; {int(added.sum())} pixels "
                      f"became skin ({on_sprite} of them off the sprite, must be 0), {int(removed.sum())} stopped "
                      f"being skin, {int(softened.sum())} changed share")
        bad += on_sprite > 0
        # the difference map
        grey = on_bg(art).astype(float).mean(2, keepdims=True).repeat(3, 2) * 0.6 + 40
        for m, col in ((ok & nk, (0, 200, 0)), (added, (255, 0, 0)), (removed, (40, 90, 255))):
            grey[m] = np.array(col)
        Image.fromarray(grey.astype(np.uint8)).save(args.out / f"{sheet} - difference map.png")
        # before and after
        h, w = cell_size(sheet, art)
        cols = LAYOUT[sheet][0]
        lines, labels = [], []
        for r in sorted(rows_of.get(sheet, ())):
            band = art[r * h:(r + 1) * h]
            changed_cols = [c for c in range(cols)
                            if (added | removed | softened)[r * h:(r + 1) * h, c * w:(c + 1) * w].any()]
            pick = changed_cols if len(changed_cols) <= FRAMES else \
                [changed_cols[int(i * (len(changed_cols) - 1) / (FRAMES - 1))] for i in range(FRAMES)]
            for which, vals in (("before", old), ("after", new)):
                v = vals[r * h:(r + 1) * h]
                toned = {}
                for t in TONES:
                    tb = toned_band(mod, band, v, t, w, mod.PEOPLE_ACROSS[f"{sheet}.png"])
                    diff = (tb != band).any(2)
                    outside = int((diff & ~(v > 0)).sum())
                    alpha = int((tb[..., 3] != band[..., 3]).sum())
                    if which == "after":
                        report.append(f"    row {r} tone S{t}: {int(diff.sum())} pixels toned, {outside} outside the "
                                      f"mask (must be 0), {alpha} alpha changed (must be 0)")
                        bad += outside > 0 or alpha > 0
                    toned[t] = tb
                tiles = []
                for c in pick:
                    sl = slice(c * w, (c + 1) * w)
                    tiles += [on_bg(band[:, sl])] + [on_bg(toned[t][:, sl]) for t in TONES]
                    tiles.append(np.full((h, 3, 3), 255, np.uint8))
                lines.append(np.concatenate(tiles, 1))
                labels.append(f"row {r} {which}: frames {', '.join(map(str, pick))}; each frame: game art, S1, S5, S10")
        if lines:
            width = max(x.shape[1] for x in lines)
            scale = 3 if h < 80 else 2
            gap = 14
            img = np.full((sum(x.shape[0] + gap for x in lines), width, 3), 30, np.uint8)
            y = 0
            for x in lines:
                img[y + gap:y + gap + x.shape[0], :x.shape[1]] = x
                y += x.shape[0] + gap
            im = Image.fromarray(img).resize((img.shape[1] * scale, img.shape[0] * scale), Image.NEAREST)
            d = ImageDraw.Draw(im)
            y = 0
            for x, label in zip(lines, labels):
                d.text((4, y * scale + 2), label, fill=(255, 255, 0))
                y += x.shape[0] + gap
            im.save(args.out / f"{sheet} - before and after.png")
    report += ["", "RESULT: " + ("all checks passed" if not bad else f"{bad} FAILED")]
    (args.out / "validation.txt").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")
    print(report[-1])
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
