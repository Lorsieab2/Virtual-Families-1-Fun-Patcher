"""Before/after samples of the HD art pipeline (src/hd_art_pipeline) for Virtual Families 1 and 2: every sample drawn at
the SAME logical size, DISPLAY screen pixels per game pixel, in four columns (original sharp | original smooth | 2x art
| 4x art), on gray and on a checkerboard, plus the numbers (alpha kept, edge brightness against the smooth original,
seconds). The cells are cut and upscaled exactly as hd_art_build.build_picture does it (each cell alone, black-matted
edges decided once per sheet); a font line is laid out from the font's own glyph boxes and advances.

Usage: python scripts/hd_art_samples_vf.py --game vf1|vf2 --source <copy of the game folder> --models <onnx folder>
       --out <folder> [--threads 4] [--gpu <DirectML adapter>]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from hd_art_pipeline import hd_art_build as hb   # noqa: E402

DISPLAY = 4
TEXT = "Virtual Families: 2x & 4x!"
TINT = (32, 64, 128)                    # the game tints its white fonts by AND-ing a color (dark blue here)

# (label, picture key, cell (col, row) or None for the whole picture, crop box or None)
SAMPLES = {
    "vf1": [
        ("male head", "Images/male_heads00.png", "busiest:2", None),
        ("female head", "Images/female_heads00.png", "busiest:2", None),
        ("male body", "Images/male_bodies00.png", "busiest:1", None),
        ("female body", "Images/female_bodies00.png", "busiest:1", None),
        ("portrait (big head)", "Images/bigheads00.png", "busiest:2", None),
        ("Details body", "Images/highrez_bodies_final2.png", "busiest:1", None),
        ("pet", "Images/pet_grid.png", "busiest:1", None),
        ("furniture", "Images/bbq.png", None, None),
        ("furniture", "Images/patioSet.png", None, (60, 40, 240, 240)),
        ("background crop", "Images/MapX1Y1.jpg", None, (176, 176, 336, 296)),
        ("UI: button", "Images/btn_green.png", (0, 0), None),
        ("UI: dialog tile", "Images/GreenDlgTileGrid.png", (8, 0), None),
        ("effect: sparkle", "Images/sparklestrip.png", (4, 0), None),
        ("font line", "Images/SegoeUiBold24.png", "text", None),
        ("font line", "Images/SegoeUiBold18.png", "text", None),
    ],
    "vf2": [
        ("male head", "Images/male_heads00.png", "busiest:2", None),
        ("female head", "Images/female_heads00.png", "busiest:2", None),
        ("male body", "Images/male_bodies00.png", "busiest:1", None),
        ("female body", "Images/female_bodies00.png", "busiest:1", None),
        ("portrait (big head)", "Images/bigheads00.png", "busiest:2", None),
        ("pet", "Images/pet_grid.png", "busiest:1", None),
        ("furniture", "Images/Furniture/SofaBrownStd.png", (0, 0), None),
        ("furniture", "Images/Furniture/DoubleBedCheckeredDuvetBlue.png", (0, 0), None),
        ("background crop", "Images/MapX1Y1.jpg", None, (176, 176, 336, 296)),
        ("UI: button", "Images/btn_green.png", (0, 0), None),
        ("UI: tool tray crop", "Images/mainToolTray.png", None, (0, 0, 73, 150)),
        ("effect: sparkle", "Images/sparklestrip.png", (4, 0), None),
        ("patcher: holiday body", "vf2fp/Images/VillagerBodies/Female/Body_50/bodies/Frame00.png", None, None),
        ("font line", "Images/Segoe32Bold.png", "text", None),
        ("font line", "Images/Segoe24Bold.png", "text", None),
    ],
}


def cell(img, cols, rows, c, r):
    h, w = img.shape[0] // rows, img.shape[1] // cols
    return img[r * h:(r + 1) * h, c * w:(c + 1) * w]


def busiest(img, cols, rows, n):
    """The n cells with the most visible pixels, at least 5 rows apart."""
    scores = sorted((((cell(img, cols, rows, c, r)[..., 3] > 128).sum(), c, r)
                     for r in range(rows) for c in range(cols)), reverse=True)
    picked = []
    for _, c, r in scores:
        if all(abs(r - pr) >= 5 for _pc, pr in picked):
            picked.append((c, r))
        if len(picked) == n:
            break
    return picked


def bg(kind, h, w):
    if kind == "gray":
        return np.full((h, w, 3), 128 / 255, np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    return (0.55 + 0.3 * ((yy // 16 + xx // 16) % 2).astype(np.float32))[..., None].repeat(3, 2)


def show(rgba, size, resample):
    """Straight RGBA float -> premultiplied, resized to `size` (w, h)."""
    pm = np.dstack([rgba[..., :3] * rgba[..., 3:4], rgba[..., 3:4]]).astype(np.float32)
    if (pm.shape[1], pm.shape[0]) != size:
        pm = np.dstack([np.asarray(Image.fromarray(pm[..., i], "F").resize(size, resample)) for i in range(4)])
    return np.clip(pm, 0, 1)


def over(pm, kind):
    b = bg(kind, pm.shape[0], pm.shape[1])
    return (np.clip(pm[..., :3] + b * (1 - pm[..., 3:4]), 0, 1) * 255 + 0.5).astype(np.uint8)


def sheet(rows, kind, headers, path, title):
    gap, top, lab = 10, 46, 190
    widths = [max(t[j].shape[1] for _, t in rows) for j in range(len(headers))]
    W = lab + sum(w + gap for w in widths)
    H = top + sum(max(t.shape[0] for t in ts) + gap for _, ts in rows)
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(canvas)
    d.text((4, 4), title, fill=(0, 0, 0))
    x = lab
    for name, w in zip(headers, widths):
        d.text((x + 2, 27), name, fill=(0, 0, 0))
        x += w + gap
    y = top
    for label, tiles in rows:
        d.multiline_text((4, y + 4), label, fill=(0, 0, 0))
        x = lab
        for t, w in zip(tiles, widths):
            canvas.paste(Image.fromarray(over(t, kind)), (x, y))
            x += w + gap
        y += max(t.shape[0] for t in tiles) + gap
    canvas.save(path)


def stats(src_u8, hd, k):
    a1 = src_u8[..., 3].astype(np.float64) / 255
    ak = hd[..., 3].astype(np.float64)
    keep = ak.sum() / (k * k * a1.sum()) if a1.sum() else 1.0

    def lum_over_white(rgba):
        return (rgba[..., :3] * rgba[..., 3:4] + (1 - rgba[..., 3:4])) @ np.array([0.299, 0.587, 0.114])
    smooth = np.dstack([np.asarray(Image.fromarray((src_u8[..., i] / 255).astype(np.float32), "F").resize(
        (hd.shape[1], hd.shape[0]), Image.BILINEAR)) for i in range(4)]).astype(np.float64)
    band = (smooth[..., 3] > 0.02) & (smooth[..., 3] < 0.98)
    rim = float((lum_over_white(hd) - lum_over_white(smooth))[band].mean() * 255) if band.any() else 0.0
    h, w = a1.shape
    blocks = ak.reshape(h, k, w, k).mean(axis=(1, 3))
    soft = (a1 > 0) & (a1 < 0.5) & ~hb._hard_outline(a1.astype(np.float32))
    soft_keep = blocks[soft].sum() / a1[soft].sum() if soft.any() else 1.0
    return {"alpha_kept": round(float(keep), 3), "faint_alpha_kept": round(float(soft_keep), 3),
            "edge_luma_vs_smooth": round(rim, 1)}


def text_line(pic, atlas, meta, k):
    """The sample text laid out as the game lays it out (each glyph at the pen, the pen moving by the glyph's
    advance), at scale k: from the HD atlas (k > 1) or the original font picture (k == 1). Tinted, straight RGBA."""
    glyphs = {g["code"]: g for g in meta["glyphs"]} if meta else None
    boxes = {g[0]: g for g in pic.glyphs}
    first = pic.glyphs[0][0]
    height = max(g[4] - g[2] for g in pic.glyphs)
    codes = [ord(ch) if ord(ch) in boxes or ch == " " else first for ch in TEXT]
    width = sum((boxes[c][3] - boxes[c][1]) + pic.spacing for c in codes if c in boxes) + 1
    out = np.zeros((height * k, width * k, 4), np.float32)
    pen = 0
    for c in codes:
        if c not in boxes:
            continue
        _code, x0, y0, x1, y1 = boxes[c]
        w, h = x1 - x0, y1 - y0
        if w > 0 and h > 0:
            if k == 1:
                piece = atlas[y0:y1, x0:x1]
            else:
                tx0, ty0, tx1, ty1 = glyphs[c]["texels"]
                piece = atlas[ty0:ty1, tx0:tx1]
            piece = piece.astype(np.float32) / 255
            dst = out[0:h * k, pen * k:(pen + w) * k]
            a = piece[..., 3:4]
            dst[..., :3] = piece[..., :3] * a + dst[..., :3] * (1 - a)
            dst[..., 3:4] = a + dst[..., 3:4] * (1 - a)
        pen += w + pic.spacing
    rgb = out[..., :3] / np.maximum(out[..., 3:4], 1e-6)
    tint = np.array(TINT, np.float32) / 255
    return np.dstack([np.minimum(rgb, 1) * tint, out[..., 3:4]])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", required=True, choices=sorted(SAMPLES))
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--models", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--gpu", type=int, help="DirectML adapter number (onnxruntime-directml); default: the CPU")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    import importlib
    config = importlib.import_module(f"hd_art_pipeline.{a.game}_config")
    pics = {p.key.lower(): p for p in config.pictures(a.source)}
    up = hb.Upscaler(a.models, a.threads, a.gpu)
    rows, numbers = [], {}
    for label, key, which, crop in SAMPLES[a.game]:
        pic = pics[key.lower()]
        whole = hb.load_rgba(pic.path)
        if which == "text":
            t0 = time.perf_counter()
            res = {k: hb.build_picture(pic, k, up) for k in (2, 4)}
            secs = time.perf_counter() - t0
            one = text_line(pic, whole, None, 1)
            size = (one.shape[1] * DISPLAY, one.shape[0] * DISPLAY)
            tiles = [show(one, size, Image.NEAREST), show(one, size, Image.BILINEAR)]
            tiles += [show(text_line(pic, res[k][0], res[k][1], k), size, Image.BILINEAR) for k in (2, 4)]
            name = f"{label}\n{Path(key).name}\n\"{TEXT}\""
            rows.append((name, tiles))
            numbers[name.replace("\n", " ")] = {"seconds_both_scales_whole_font": round(secs, 1),
                                                "glyphs": len(pic.glyphs)}
            print(name.replace("\n", " "), flush=True)
            continue
        if isinstance(which, str) and which.startswith("busiest"):
            cells = busiest(whole, pic.cols, pic.rows, int(which.split(":")[1]))
        elif which is None:
            cells = [None]
        else:
            cells = [which]
        matted = hb.is_black_matted(whole)
        for cr in cells:
            src = whole if cr is None else cell(whole, pic.cols, pic.rows, *cr)
            res = {}
            for k in (2, 4):
                t0 = time.perf_counter()
                res[k] = (hb.enhance_many([src], k, up, "fixed", matted)[0], time.perf_counter() - t0)
            one = src.astype(np.float32) / 255
            if crop:
                x0, y0, x1, y1 = crop
                x1, y1 = min(x1, src.shape[1]), min(y1, src.shape[0])
            else:
                vis = np.where(src[..., 3] > 0)
                y0, y1 = max(vis[0].min() - 2, 0), min(vis[0].max() + 3, src.shape[0])
                x0, x1 = max(vis[1].min() - 2, 0), min(vis[1].max() + 3, src.shape[1])
            size = ((x1 - x0) * DISPLAY, (y1 - y0) * DISPLAY)
            tiles = [show(one[y0:y1, x0:x1], size, Image.NEAREST), show(one[y0:y1, x0:x1], size, Image.BILINEAR)]
            tiles += [show(res[k][0][y0 * k:y1 * k, x0 * k:x1 * k], size, Image.BILINEAR) for k in (2, 4)]
            where = "" if cr is None else f" cell col {cr[0]} row {cr[1]}"
            cw, ch = src.shape[1], src.shape[0]
            name = f"{label}\n{Path(key).name}\n{where.strip() or 'whole'} ({cw}x{ch})"
            rows.append((name, tiles))
            n = {f"{k}x": dict(stats(src, res[k][0], k), seconds=round(res[k][1], 2)) for k in (2, 4)}
            n["black_matted_edges_unmatted"] = bool(matted)
            numbers[name.replace("\n", " ")] = n
            print(name.replace("\n", " "), json.dumps(n), flush=True)
    hdr = ["Original 1x (sharp)", "Original 1x (smooth)", "2x art", "4x art"]
    title = (f"{'Virtual Families 1' if a.game == 'vf1' else 'Virtual Families 2'}: HD art samples, every column at "
             f"the same in-game size ({DISPLAY} screen pixels per game pixel). Pipeline {hb.PIPELINE_VERSION}, "
             f"waifu2x swin_unet art.")
    for kind in ("gray", "checker"):
        sheet(rows, kind, hdr, a.out / f"{a.game}_hd_samples_{kind}.png", title)
    (a.out / f"{a.game}_hd_samples_numbers.json").write_text(json.dumps(numbers, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
