"""HD art for the patcher's own windows (kit 7.3; the owner, 2026-12-11: "the patcher and everything should use the
hd art if enabled!!!!"). When a game's HD art is on (2x / 4x), previews, Picture Studio, pickers and popups draw a
game picture from the HD art the patcher ships (made offline by the Virtual Villagers patcher's hd_art_pipeline;
listing.json format "vvfp-hd-art-listing" version 1), shown at the same logical size; when it is off, or a picture
has no HD art, the original picture is used.

The kit imports nothing of the patcher: `image_cls` is the patcher's RGBA image class (from_png, sub, resized).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

FORMAT = "vvfp-hd-art-listing"
VERSION = 1
LISTING = "listing.json"
SCALES = (2, 4)


class HdArt:
    """One game's HD art at one scale: a folder holding listing.json and its PNGs. Each PNG is read (and checked
    against its png_sha256) once, then kept."""

    def __init__(self, folder: Path, image_cls):
        self.folder = Path(folder)
        data = json.loads((self.folder / LISTING).read_text(encoding="utf-8"))
        if data.get("format") != FORMAT or data.get("version") != VERSION:
            raise ValueError(f"{self.folder / LISTING}: not a {FORMAT} v{VERSION} listing")
        self.scale = int(data["scale"])
        self.by_source = {p["source"]: p for p in data["pictures"]}
        self.image_cls = image_cls
        self._textures: dict[str, object] = {}

    def entry(self, source: str, source_bytes: bytes | None = None) -> dict | None:
        """The listing entry of a picture (its game name, e.g. "Images/fish1.png"), or None. With `source_bytes`,
        an entry whose source_sha256 differs (a picture a mod changed) is None: the original is used."""
        e = self.by_source.get(source)
        if e is None or (source_bytes is not None
                         and hashlib.sha256(source_bytes).hexdigest() != e["source_sha256"]):
            return None
        return e

    def texture(self, e: dict):
        img = self._textures.get(e["file"])
        if img is None:
            raw = (self.folder / e["file"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != e["png_sha256"]:
                raise OSError(f"{self.folder / e['file']}: damaged HD art (SHA-256 differs)")
            img = self._textures[e["file"]] = self.image_cls.from_png(raw)
        return img

    def picture(self, source: str, rect: tuple[int, int, int, int] | None = None,
                source_bytes: bytes | None = None):
        """The HD image (k times the size) of a logical rect of a picture (x, y, w, h; None = the whole picture),
        or None when there is no HD art for it. A rect inside one grid cell maps into that cell's texels; a rect
        across cells, or on a font, uses the cells' or glyphs' own HD texels only when it is exactly one of them."""
        e = self.entry(source, source_bytes)
        if e is None:
            return None
        k = int(e["scale"])
        lw, lh = int(e["logical_w"]), int(e["logical_h"])
        x, y, w, h = rect if rect is not None else (0, 0, lw, lh)
        tex = self.texture(e)
        kind = e.get("kind", "whole")
        cols, rows = int(e.get("cols", 1) or 1), int(e.get("rows", 1) or 1)
        if kind == "whole" or (kind == "grid" and cols == 1 and rows == 1 and not e.get("gutter")):
            return tex.sub(k * x, k * y, k * w, k * h)
        if kind == "grid":
            cw, ch, g = int(e["cell_w"]), int(e["cell_h"]), int(e.get("gutter", 0))
            if w <= 0 or h <= 0 or cw <= 0 or ch <= 0:
                return None
            c, r = x // cw, y // ch
            if c >= cols or r >= rows or (x + w) > (c + 1) * cw or (y + h) > (r + 1) * ch:
                return None                                         # crosses cells: no single HD cell
            ox, oy = c * (cw * k + 2 * g) + g, r * (ch * k + 2 * g) + g
            return tex.sub(ox + k * (x - c * cw), oy + k * (y - r * ch), k * w, k * h)
        if kind == "glyphs":
            for glyph in e.get("glyphs", ()):
                x0, y0, x1, y1 = glyph["logical"]
                if (x0, y0, x1 - x0, y1 - y0) == (x, y, w, h):
                    tx0, ty0, tx1, ty1 = glyph["texels"]
                    return tex.sub(tx0, ty0, tx1 - tx0, ty1 - ty0)
            return None
        return None


def open_hd_art(root: Path, game: str, scale: int, image_cls) -> HdArt | None:
    """The HD art of `game` at `scale` under `root` (root/<game>/<scale>x/listing.json), or None when HD art is off
    (scale 0) or not there."""
    if scale not in SCALES:
        return None
    folder = Path(root) / game / f"{scale}x"
    if not (folder / LISTING).is_file():
        return None
    return HdArt(folder, image_cls)
