"""Offline HD art builder: waifu2x swin_unet "art" 2x and 4x for every picture a game loads (developer tool).

Game-agnostic: this file imports nothing of any patcher.  A game config (any module with pictures(source) ->
list of Picture, e.g. vv1_config.py; see docs/wip/hd-art-pipeline.md) lists its pictures and how each is cut:
  * "whole":  one picture, upscaled whole (tiled for big pictures);
  * "grid":   a sprite sheet of cols x rows equal cells (the engine's integer cut); every cell is upscaled on its
              own, padded only with its own edge pixels, so nothing bleeds from one cell into the next;
  * "glyphs": a bitmap font; every glyph box is upscaled on its own the same way.
The art keeps the 1x logical layout: a cell or glyph of w x h logical pixels is exactly k*w x k*h texels.  For
sheets and fonts each cell is stored with GUTTER texels of extruded edge on every side (its own edge texels
repeated, alpha included), so bilinear sampling never reads the neighbor; the listing records the exact mapping
(spec section 10).  A whole picture has no gutter (its texture is exactly k*W x k*H; clamp addressing).

THE TWO EDGE DEFECTS AND THEIR FIXES (measured on A New Home, see the samples):
  1. Dark rims.  LDW's villager art is antialiased against black ("black-matted"): a half-clear edge pixel's
     color is already multiplied by its alpha (VV1 heads: luminance 0.11 at alpha < 0.25, 0.38 solid; color /
     alpha = 0.33-0.37 against 0.40 for the solid pixel beside it).  The old method used those colors as straight
     colors, filled the clear area outward FROM them, and upscaled the color with a hard edge in it: the model
     sharpened that dark band, and the model's alpha (steeper, a little fatter) showed it at full strength, a
     thick dark outline.  Fix: the color is prepared with NO edge in it: black-matted pictures (detected per
     picture, is_black_matted) are un-matted (color / alpha), faint pixels whose color can't be trusted and clear
     pixels take the nearest solid color, and the model upscales that edge-free color; the outline comes only
     from the alpha.  Clear texels of the result keep the nearest visible color (bilinear never pulls black in).
  2. Stair-stepped outlines.  The art model keeps a binary 1x alpha's stair steps; on hard cut-out outlines
     (clear next to solid) the alpha is bicubic, steepened to about one 1x pixel, so diagonals and curves are
     smooth; elsewhere the model's alpha is used.
  3. Soft alpha.  The old cunet path lost 30-80% of faint alpha.  swin_unet keeps it within a few percent, and a
     masked back-projection holds it: the k x k block averages (premultiplied color and alpha, seen through a
     0.8 px blur) are corrected toward the source for everything except hard outlines, so faint shadows, glows
     and sparkles keep their strength and solid areas keep their color.

The model files are not in the repo: --models <folder> or $HD_ART_MODELS (scale2x.onnx, scale4x.onnx from nunif
waifu2x swin_unet/art).  Needs numpy, scipy, Pillow and onnxruntime; none of these ship with the patcher.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

PIPELINE_VERSION = "1.0"
MODEL_FILES = {2: "scale2x.onnx", 4: "scale4x.onnx"}
MODEL_NAMES = {2: "waifu2x/swin_unet/art/scale2x", 4: "waifu2x/swin_unet/art/scale4x"}
MODEL_OFFSET = 8              # the model's own context on each side (input t gives k*(t-16) out)
TILE_CORE = 192               # big pictures: input tiles of 192+16; (t-16) % 48 == 0
TILE_MARGIN = 16              # extra overlap kept out of each tile's result, so tiles join without seams
CELL_PAD = 0                  # extra edge pixels around every cell / glyph (the model already sees 8 replicated
                              # ones; replicating, not clearing, keeps a sprite cut at its cell edge -- a neck at
                              # the head/body join -- solid instead of fading it); nothing outside the cell is read
GUTTER = 2                    # extruded texels around every cell / glyph in sheet and font textures
BACKPROJECT_ROUNDS = 6
BACKPROJECT_SIGMA = 0.8       # 1x pixels: the neighborhood whose color and alpha totals are kept
OUTLINE_STEEPNESS = 2.6       # hard outlines: bicubic alpha steepened to about one 1x pixel
BATCH = 8


# ----------------------------------------------------------------------------------------------- the model

def directml_safe_model(path: Path) -> bytes:
    """The model rewritten so DirectML runs it right; both rewrites give the same numbers on the CPU.
    1. Reshape allowzero=1 -> 0: DirectML refuses allowzero, and no shape here ever holds a 0.
    2. A Pad with constant negative pads (a crop) -> Slice: DirectML computes negative pads wrongly
       (every pixel off, mean error 0.40).  After this, DirectML matches the CPU within 1.2e-6.
    Needs the onnx package (GPU runs only)."""
    import onnx
    from onnx import helper, numpy_helper
    m = onnx.load(str(path))
    known = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
    known.update({n.output[0]: numpy_helper.to_array(n.attribute[0].t) for n in m.graph.node
                  if n.op_type == "Constant" and n.attribute and n.attribute[0].name == "value"})
    nodes = []
    for n in m.graph.node:
        if n.op_type == "Reshape":
            for a in n.attribute:
                if a.name == "allowzero":
                    a.i = 0
        pads = known.get(n.input[1]) if n.op_type == "Pad" and len(n.input) >= 2 else None
        if pads is not None and (pads < 0).any():
            if (pads > 0).any():
                raise ValueError(f"{path.name}: {n.name} pads and crops at once")
            r = len(pads) // 2
            axes = [i for i in range(r) if pads[i] or pads[i + r]]
            ends = [int(pads[i + r]) if pads[i + r] else np.iinfo(np.int64).max for i in axes]
            for suffix, v in (("_s", [-int(pads[i]) for i in axes]), ("_e", ends), ("_a", axes)):
                m.graph.initializer.append(numpy_helper.from_array(np.array(v, np.int64), n.name + suffix))
            nodes.append(helper.make_node("Slice", [n.input[0], n.name + "_s", n.name + "_e", n.name + "_a"],
                                          list(n.output), name=n.name + "_crop"))
            continue
        nodes.append(n)
    del m.graph.node[:]
    m.graph.node.extend(nodes)
    return m.SerializeToString()


class Upscaler:
    """The onnx sessions, made once per scale."""

    def __init__(self, model_dir: Path, threads: int = 0, gpu: int | None = None):
        """gpu: a DirectML adapter number (needs the onnxruntime-directml package); None: the CPU.  The same
        model gives the same art either way, within float rounding (checked: see docs/wip/hd-art-pipeline.md)."""
        self.model_dir = Path(model_dir)
        self.threads = threads
        self.gpu = gpu
        self._sessions = {}

    def session(self, k: int):
        if k not in self._sessions:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            if self.threads:
                opts.intra_op_num_threads = self.threads
            providers = ["CPUExecutionProvider"]
            if self.gpu is not None:
                opts.enable_mem_pattern = False                     # DirectML needs these two
                opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                providers = [("DmlExecutionProvider", {"device_id": self.gpu}), "CPUExecutionProvider"]
            path = self.model_dir / MODEL_FILES[k]
            if not path.is_file():
                raise FileNotFoundError(f"model {MODEL_FILES[k]} is not in {self.model_dir}")
            model = str(path) if self.gpu is None else directml_safe_model(path)
            self._sessions[k] = ort.InferenceSession(model, opts, providers=providers)
        return self._sessions[k]

    def _infer(self, k: int, x):
        """Run one batch.  If the GPU runs out of memory, split the batch; a single plane that still fails runs
        on the CPU.  Every plane is independent, so the result is the same either way."""
        try:
            return self.session(k).run(None, {"x": x})[0]
        except Exception as e:  # onnxruntime raises its own RuntimeException type
            if self.gpu is None:
                raise
            if len(x) > 1:
                half = len(x) // 2
                return np.concatenate([self._infer(k, x[:half]), self._infer(k, x[half:])])
            print(f"  (GPU failed on one {x.shape[2]}x{x.shape[3]} plane, ran it on the CPU: {str(e)[:60]})", flush=True)
            if ("cpu", k) not in self._sessions:
                import onnxruntime as ort
                self._sessions[("cpu", k)] = ort.InferenceSession(str(self.model_dir / MODEL_FILES[k]),
                                                                 providers=["CPUExecutionProvider"])
            return self._sessions[("cpu", k)].run(None, {"x": x})[0]

    @staticmethod
    def _tile_size(n: int) -> int:
        t = n + 2 * MODEL_OFFSET
        while (t - 2 * MODEL_OFFSET) % 48:
            t += 1
        return t

    def run_many(self, planes: list, k: int) -> list:
        """Each (3, h, w) float32 0..1 plane made k times bigger; planes of one size are batched."""
        out = [None] * len(planes)
        by_size = {}
        for i, p in enumerate(planes):
            by_size.setdefault(p.shape, []).append(i)
        for shape, idx in by_size.items():
            _, h, w = shape
            if max(h, w) <= 2 * TILE_CORE:
                th, tw = self._tile_size(h), self._tile_size(w)
                for s in range(0, len(idx), BATCH):
                    group = idx[s:s + BATCH]
                    x = np.stack([np.pad(planes[i], ((0, 0), (MODEL_OFFSET, th - h - MODEL_OFFSET),
                                                     (MODEL_OFFSET, tw - w - MODEL_OFFSET)), mode="edge")
                                  for i in group]).astype(np.float32)
                    y = self._infer(k, x)
                    for j, i in enumerate(group):
                        out[i] = np.clip(y[j, :, :h * k, :w * k], 0, 1)
            else:
                for i in idx:
                    out[i] = self._run_tiled(planes[i], k)
        return out

    def _run_tiled(self, plane, k):
        _, h, w = plane.shape
        step = TILE_CORE - 2 * TILE_MARGIN
        ny, nx = -(-h // step), -(-w // step)
        lead = MODEL_OFFSET + TILE_MARGIN
        padded = np.pad(plane, ((0, 0), (lead, ny * step - h + lead), (lead, nx * step - w + lead)), mode="edge")
        t = TILE_CORE + 2 * MODEL_OFFSET
        res = np.zeros((3, ny * step * k, nx * step * k), np.float32)
        tiles = [(j, i) for j in range(ny) for i in range(nx)]
        for s in range(0, len(tiles), BATCH):
            group = tiles[s:s + BATCH]
            x = np.stack([padded[:, j * step:j * step + t, i * step:i * step + t] for j, i in group])
            y = self._infer(k, x.astype(np.float32))
            m = TILE_MARGIN * k
            for (j, i), tile in zip(group, y):
                res[:, j * step * k:(j + 1) * step * k, i * step * k:(i + 1) * step * k] = \
                    tile[:, m:m + step * k, m:m + step * k]
        return np.clip(res[:, :h * k, :w * k], 0, 1)


# ----------------------------------------------------------------------------------------------- one picture

def _box_down(x, k):
    h, w = x.shape[0] // k, x.shape[1] // k
    return x.reshape(h, k, w, k, -1).mean(axis=(1, 3))


def _bilinear_up(x, k):
    """(h, w, c) -> (h*k, w*k, c), pixel-center aligned, edges held."""
    h, w, c = x.shape
    def axis(n):
        f = (np.arange(n * k) + 0.5) / k - 0.5
        i0 = np.clip(np.floor(f).astype(int), 0, n - 1)
        i1 = np.clip(i0 + 1, 0, n - 1)
        t = np.clip(f - np.floor(f), 0, 1).astype(np.float32)
        t[f < 0] = 0
        t[f > n - 1] = 0
        return i0, i1, t
    y0, y1, ty = axis(h)
    x0, x1, tx = axis(w)
    top = x[y0][:, x0] * (1 - tx)[None, :, None] + x[y0][:, x1] * tx[None, :, None]
    bot = x[y1][:, x0] * (1 - tx)[None, :, None] + x[y1][:, x1] * tx[None, :, None]
    return top * (1 - ty)[:, None, None] + bot * ty[:, None, None]


def _backproject(hd, src, k, rounds, sigma=BACKPROJECT_SIGMA):
    """Correct hd (premultiplied RGBA, (H*k, W*k, 4)) until, seen through a small blur (sigma 1x pixels), its
    k x k block averages equal src.  The blur matters: forcing every single block to its 1x value would put the
    1x stair steps back into smooth upscaled outlines; matching the blurred averages keeps the amount of color
    and alpha in every small neighborhood (so faint shadows and glows keep their strength) and leaves the
    model's sharper detail alone."""
    from scipy.ndimage import gaussian_filter
    blur = (lambda x: gaussian_filter(x, (sigma, sigma, 0), mode="nearest")) if sigma else (lambda x: x)
    target = blur(src)
    # Hard cut-out outlines (clear next to solid within 3x3) are left to the model: correcting them still puts
    # the 1x stair steps back.  Everything else (solid insides, soft shadows, glows, faint sparkles) is held.
    hard = _hard_outline(src[..., 3])
    weight = gaussian_filter((~hard).astype(np.float32), 0.5, mode="nearest")[..., None]
    for _ in range(rounds):
        hd += _bilinear_up((target - blur(_box_down(hd, k))) * weight, k)
        np.clip(hd, 0, 1, out=hd)
        hd[..., :3] = np.minimum(hd[..., :3], hd[..., 3:4])
    return hd


def is_black_matted(rgba_u8) -> bool:
    """True when the picture's half-clear edge pixels hold colors already multiplied by their alpha (antialiased
    against black): their color / alpha then matches the solid color beside them.  VV1 heads and bodies are;
    the buttons and the hut are not."""
    from scipy.ndimage import distance_transform_edt
    f = rgba_u8.astype(np.float32) / 255
    a = f[..., 3]
    band = (a >= 0.25) & (a < 0.75)
    if band.sum() < 50 or not (a >= 1).any():
        return False
    lum = f[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)
    _, (iy, ix) = distance_transform_edt(a < 1, return_indices=True)
    ratio = (lum[band] / a[band]).mean() / max(lum[iy, ix][band].mean(), 1e-3)
    return 0.7 <= ratio <= 1.3


def _fill_clear(rgb, a, thresh=0.5 / 255):
    """Clear texels take the nearest visible texel's color (so bilinear sampling never pulls in black)."""
    from scipy.ndimage import distance_transform_edt
    clear = a <= thresh
    if clear.all() or not clear.any():
        return rgb
    _, (iy, ix) = distance_transform_edt(clear, return_indices=True)
    return rgb[iy, ix]


def _hard_outline(a):
    """1x pixels on a hard cut-out outline: clear (< 0.1) and solid (> 0.9) alpha within their 3x3."""
    from scipy.ndimage import maximum_filter, minimum_filter
    return (minimum_filter(a, 3, mode="nearest") < 0.1) & (maximum_filter(a, 3, mode="nearest") > 0.9)


def _edge_free_color(f, matted):
    """Straight color with no outline in it: black-matted pixels un-matted (color / alpha) where alpha >= 0.25;
    pixels whose color can't be trusted (matted and alpha < 0.25, or alpha <= 0.02) and clear ones take the
    nearest trusted color."""
    from scipy.ndimage import distance_transform_edt
    rgb, a = f[..., :3], f[..., 3]
    if matted:
        rgb = np.where((a >= 0.25)[..., None], np.clip(rgb / np.maximum(a, 1e-6)[..., None], 0, 1), rgb)
        good = a >= 0.25
    else:
        good = a > 0.02
    if not good.any():
        good = a > 0
    if not good.any() or good.all():
        return rgb
    _, (iy, ix) = distance_transform_edt(~good, return_indices=True)
    return np.where(good[..., None], rgb, rgb[iy, ix])


def _outline_alpha(a, model_alpha, k):
    """The model's alpha, except on hard outlines: bicubic, steepened to about one 1x pixel (no stair steps)."""
    from scipy.ndimage import gaussian_filter
    hard = _hard_outline(a)
    if not hard.any():
        return model_alpha
    h, w = a.shape
    bc = np.asarray(Image.fromarray(a.astype(np.float32), "F").resize((w * k, h * k), Image.BICUBIC))
    steep = np.clip((bc - 0.5) * OUTLINE_STEEPNESS + 0.5, 0, 1)
    zone = _bilinear_up(gaussian_filter(hard.astype(np.float32), 0.7)[..., None], k)[..., 0]
    zone = np.clip(zone * 1.5, 0, 1)
    return zone * steep + (1 - zone) * model_alpha


def enhance_many(cells: list, k: int, up: Upscaler, method: str = "fixed", matted: bool | None = None) -> list:
    """Each straight RGBA uint8 (h, w, 4) cell made k times bigger: straight RGBA float32 0..1 (h*k, w*k, 4).
    Cells are padded with their own edge pixels only (never a neighbor's) and cropped back.
    method: "fixed" (this pipeline), "straight" (the old method, only for the before/after samples).
    matted: the picture is black-matted (is_black_matted of the WHOLE picture; None: decided from these cells)."""
    if matted is None:
        matted = method != "straight" and all(is_black_matted(c) for c in cells)
    planes, metas = [], []
    for c in cells:
        f = c.astype(np.float32) / 255
        opaque = bool((c[..., 3] == 255).all())
        if CELL_PAD:
            f = np.pad(f, ((CELL_PAD, CELL_PAD), (CELL_PAD, CELL_PAD), (0, 0)), mode="edge")
        if opaque:
            planes.append(f[..., :3].transpose(2, 0, 1))
        else:
            if method == "straight":
                rgb = _fill_transparent_ref(f[..., :3], f[..., 3])
            else:
                rgb = _edge_free_color(f, matted)
                f = np.dstack([rgb * f[..., 3:4], f[..., 3:4]])     # from here: the premultiplied target
            planes.append(rgb.transpose(2, 0, 1))
            planes.append(np.repeat(f[..., 3:4].transpose(2, 0, 1), 3, axis=0))
        metas.append((opaque, f))
    outs = up.run_many(planes, k)
    res, j = [], 0
    p = CELL_PAD * k
    for (opaque, f), c in zip(metas, cells):
        h, w = c.shape[:2]
        if opaque:
            rgb = outs[j].transpose(1, 2, 0); j += 1
            hd = np.dstack([rgb, np.ones(rgb.shape[:2], np.float32)])
            if method != "straight":
                src = np.dstack([f[..., :3], np.ones(f.shape[:2], np.float32)])
                hd = _backproject(hd, src, k, BACKPROJECT_ROUNDS)
            res.append(hd[p:p + h * k, p:p + w * k].copy())
            continue
        rgb = outs[j].transpose(1, 2, 0); a = outs[j + 1].mean(axis=0); j += 2
        if method == "straight":
            hd = np.dstack([rgb, a])
        else:
            a = _outline_alpha(f[..., 3], a, k)[..., None]
            pm = _backproject(np.dstack([rgb * a, a]), f, k, BACKPROJECT_ROUNDS)
            a = pm[..., 3:4]
            rgb = np.where(a > 0.5 / 255, pm[..., :3] / np.maximum(a, 1e-6), 0)
            rgb = _fill_clear(np.clip(rgb, 0, 1), a[..., 0])
            hd = np.dstack([rgb, a])
        res.append(hd[p:p + h * k, p:p + w * k].copy())
    return res


def _fill_transparent_ref(rgb, a, iters=24):
    """The earlier method's fill (tools/hd-eval heads_hd_display.py), kept only for the "before" samples."""
    rgb = rgb.copy()
    known = a > 0.02
    for _ in range(iters):
        if known.all():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(known.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                kk = np.roll(np.roll(known, dy, 0), dx, 1)
                acc += np.roll(np.roll(rgb, dy, 0), dx, 1) * kk[..., None]
                cnt += kk
        new = (~known) & (cnt > 0)
        rgb[new] = acc[new] / cnt[new][:, None]
        known |= new
    return rgb


def to_u8(rgba):
    return np.clip(rgba * 255 + 0.5, 0, 255).astype(np.uint8)


# ----------------------------------------------------------------------------------------------- layouts

@dataclass
class Picture:
    key: str                      # the game's relative name, e.g. "Images/male_heads.png"
    path: Path                    # the source file (a copy; never the game's folder)
    kind: str = "whole"           # whole | grid | glyphs
    cols: int = 1
    rows: int = 1
    glyphs: list = field(default_factory=list)    # [(code, x0, y0, x1, y1)] for kind == "glyphs"
    spacing: int = 0
    note: str = ""

    def layout_digest(self) -> str:
        body = json.dumps([self.kind, self.cols, self.rows, self.glyphs, GUTTER, CELL_PAD], separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()[:16]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_rgba(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGBA"))


def _extrude(hd, g):
    return np.pad(hd, ((g, g), (g, g), (0, 0)), mode="edge") if g else hd


def build_picture(pic: Picture, k: int, up: Upscaler, method: str = "fixed"):
    """(texture uint8 RGBA, metadata dict) for one picture at scale k."""
    src = load_rgba(pic.path)
    H, W = src.shape[:2]
    matted = method != "straight" and is_black_matted(src)
    meta = {"logical_w": W, "logical_h": H, "kind": pic.kind, "edge_unmatted": bool(matted)}
    if pic.kind == "whole" or (pic.kind == "grid" and pic.cols == 1 and pic.rows == 1):
        hd = enhance_many([src], k, up, method, matted)[0]
        meta.update(texture_w=W * k, texture_h=H * k, gutter=0, cell_w=W, cell_h=H, cols=1, rows=1,
                    mapping="texel = logical * k")
        return to_u8(hd), meta
    g = GUTTER
    if pic.kind == "grid":
        cw, ch = W // pic.cols, H // pic.rows      # the engine's cut (0x409F90): integer division
        if W % pic.cols or H % pic.rows:
            meta["unused_remainder"] = [W % pic.cols, H % pic.rows]     # right/bottom pixels never drawn
        cells = [src[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw] for r in range(pic.rows) for c in range(pic.cols)]
        hds = enhance_many(cells, k, up, method, matted)
        sw, sh = cw * k + 2 * g, ch * k + 2 * g
        tex = np.zeros((pic.rows * sh, pic.cols * sw, 4), np.uint8)
        for n, hd in enumerate(hds):
            r, c = divmod(n, pic.cols)
            tex[r * sh:(r + 1) * sh, c * sw:(c + 1) * sw] = _extrude(to_u8(hd), g)
        meta.update(texture_w=tex.shape[1], texture_h=tex.shape[0], gutter=g, cell_w=cw, cell_h=ch,
                    cols=pic.cols, rows=pic.rows,
                    mapping="cell (c, r) logical rect (c*cell_w, r*cell_h, cell_w, cell_h) -> texels "
                            "(c*(cell_w*k+2*gutter)+gutter, r*(cell_h*k+2*gutter)+gutter, cell_w*k, cell_h*k); "
                            "a sub-rect (x, y) inside the cell maps to (x*k, y*k) from that origin")
        return tex, meta
    # glyphs: each box alone, packed in the original rows (shelves) with gutters
    boxes = [(code, x0, y0, x1, y1) for code, x0, y0, x1, y1 in pic.glyphs if x1 > x0 and y1 > y0]
    cells = [src[y0:y1, x0:x1] for _, x0, y0, x1, y1 in boxes]
    hds = enhance_many(cells, k, up, method, matted)
    shelves = {}
    for b, hd in zip(boxes, hds):
        shelves.setdefault(b[2], []).append((b, hd))
    placed, y, width = [], 0, 0
    for y0 in sorted(shelves):
        x, tall = 0, 0
        for b, hd in shelves[y0]:
            placed.append((b, hd, x + g, y + g))
            x += hd.shape[1] + 2 * g
            tall = max(tall, hd.shape[0] + 2 * g)
        width = max(width, x)
        y += tall
    tex = np.zeros((y, width, 4), np.uint8)
    table = []
    for (code, x0, y0, x1, y1), hd, tx, ty in placed:
        e = _extrude(to_u8(hd), g)
        tex[ty - g:ty - g + e.shape[0], tx - g:tx - g + e.shape[1]] = e
        table.append({"code": code, "logical": [x0, y0, x1, y1], "texels": [tx, ty, tx + (x1 - x0) * k,
                      ty + (y1 - y0) * k], "advance": (x1 - x0) + pic.spacing})
    meta.update(texture_w=width, texture_h=y, gutter=g, spacing=pic.spacing, glyphs=table,
                mapping="glyph logical box -> its 'texels' box (k times its size, gutter around it); "
                        "advance and line layout stay logical")
    return tex, meta


# ----------------------------------------------------------------------------------------------- cache + listing

def cache_key(src_sha: str, k: int, pic: Picture) -> str:
    return _sha(f"{src_sha}|{MODEL_NAMES[k]}|{k}|{PIPELINE_VERSION}|{pic.layout_digest()}".encode())[:32]


def build_game(game: str, pictures: list, scales: list, up: Upscaler, out_dir: Path, cache_dir: Path,
               log=print) -> dict:
    """Make (or reuse from the cache) every picture at every scale; write out_dir/<game>/<k>x/ and its listing."""
    summary = {}
    for k in scales:
        dest = out_dir / game / f"{k}x"
        dest.mkdir(parents=True, exist_ok=True)
        entries, made, reused, secs = [], 0, 0, 0.0
        for pic in pictures:
            data = pic.path.read_bytes()
            src_sha = _sha(data)
            key = cache_key(src_sha, k, pic)
            cpng, cjson = cache_dir / f"{key}.png", cache_dir / f"{key}.json"
            meta = None
            if cpng.is_file() and cjson.is_file():
                meta = json.loads(cjson.read_text(encoding="utf-8"))
                if _sha(cpng.read_bytes()) != meta.get("png_sha256"):
                    meta = None
            if meta is None:
                t = time.perf_counter()
                tex, meta = build_picture(pic, k, up)
                buf = io.BytesIO()
                Image.fromarray(tex, "RGBA").save(buf, "PNG", optimize=False, compress_level=6)
                png = buf.getvalue()
                meta.update(seconds=round(time.perf_counter() - t, 2), png_sha256=_sha(png))
                cache_dir.mkdir(parents=True, exist_ok=True)
                cpng.write_bytes(png)
                cjson.write_text(json.dumps(meta), encoding="utf-8")
                made += 1
                secs += meta["seconds"]
                log(f"  {k}x {pic.key}: {meta['texture_w']}x{meta['texture_h']} in {meta['seconds']} s")
            else:
                reused += 1
            target = dest / (pic.key.replace("/", "__") + ".png")
            if not target.is_file() or _sha(target.read_bytes()) != meta["png_sha256"]:
                shutil.copyfile(cpng, target)
            entry = {"file": target.name, "source": pic.key, "source_sha256": src_sha, "scale": k,
                     "model": MODEL_NAMES[k], "pipeline_version": PIPELINE_VERSION, "cache_key": key}
            entry.update({kk: v for kk, v in meta.items() if kk != "seconds"})
            if pic.note:
                entry["note"] = pic.note
            entries.append(entry)
        listing = {"format": "vvfp-hd-art-listing", "version": 1, "game": game, "scale": k,
                   "model": MODEL_NAMES[k], "pipeline_version": PIPELINE_VERSION, "pictures": entries}
        (dest / "listing.json").write_text(json.dumps(listing, indent=1), encoding="utf-8")
        summary[k] = {"made": made, "reused": reused, "seconds": round(secs, 1), "pictures": len(entries)}
        log(f"{game} {k}x: {made} made, {reused} reused from the cache, {secs:.0f} s")
    return summary


ENVIRONMENT_MIN_TEXELS = 512 * 512     # at 1x: big pictures (backgrounds, island tiles) are BC3 candidates


def summarize(out_dir: Path, game: str, scales) -> dict:
    """Sizes on disk, texels, and GPU memory if everything were resident: lossless RGBA8, and with BC3/DXT5
    (1 byte per texel, 4x4 blocks) for big environment pictures only (faces, edges and fonts stay lossless)."""
    res = {}
    for k in scales:
        listing = json.loads((out_dir / game / f"{k}x" / "listing.json").read_text(encoding="utf-8"))
        disk = texels = lossless = mixed = env = 0
        for e in listing["pictures"]:
            f = out_dir / game / f"{k}x" / e["file"]
            disk += f.stat().st_size
            tw, th = e["texture_w"], e["texture_h"]
            n = tw * th
            texels += n
            lossless += 4 * n
            big = e["kind"] == "whole" and e["logical_w"] * e["logical_h"] >= ENVIRONMENT_MIN_TEXELS
            if big:
                env += 1
                mixed += (-(-tw // 4) * 4) * (-(-th // 4) * 4)
            else:
                mixed += 4 * n
        res[k] = {"pictures": len(listing["pictures"]), "disk_mb": round(disk / 2**20, 1),
                  "megatexels": round(texels / 1e6, 1), "gpu_lossless_mb": round(lossless / 2**20, 1),
                  "gpu_bc3_environment_mb": round(mixed / 2**20, 1), "bc3_pictures": env}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game", required=True,
                    help="a short game name; its config is the module --config, default "
                         "hd_art_pipeline.<game>_config")
    ap.add_argument("--config", help="the config module (anything importable with a pictures(source) function)")
    ap.add_argument("--source", required=True, type=Path, help="a COPY of the game's folder (has Images/)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--cache", type=Path, help="default: <out>/cache")
    ap.add_argument("--models", type=Path, default=os.environ.get("HD_ART_MODELS"))
    ap.add_argument("--scales", type=int, nargs="+", default=[2, 4])
    ap.add_argument("--only", nargs="*", help="picture keys to build (default: all)")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--gpu", type=int, help="DirectML adapter number (onnxruntime-directml); default: the CPU")
    a = ap.parse_args(argv)
    if not a.models:
        ap.error("--models or HD_ART_MODELS is needed")
    import importlib
    config = importlib.import_module(a.config or f"hd_art_pipeline.{a.game}_config")
    pics = config.pictures(a.source)
    if a.only:
        pics = [p for p in pics if p.key in a.only or Path(p.key).name in a.only]
    up = Upscaler(a.models, a.threads, a.gpu)
    build_game(a.game, pics, a.scales, up, a.out, a.cache or a.out / "cache")
    if not a.only:
        print(json.dumps(summarize(a.out, a.game, a.scales), indent=1))


if __name__ == "__main__":
    sys.exit(main())
