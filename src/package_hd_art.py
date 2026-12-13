"""Packages and installs the HD art pipeline's art for the HD renderer (VV's native/vvfp_sharp_picture/hd_art.h).

Shared by every LDW patcher: this file imports nothing patcher-specific, so another patcher copies it byte for byte.
The standard library is enough to install; numpy and Pillow are needed only to make the BC3 copies (`make_bc3`), and
Pillow to install a split picture.

A picture of 95 MB or more even after lossless oxipng is split for GitHub's file size limit (docs/wip/hd-art-pipeline.md,
"Pictures over 95 MB"): its listing entry has, instead of "file" and "png_sha256", "parts" -- [{"file", "y", "height",
"png_sha256"}, ...], horizontal bands top to bottom, each under 90 MB -- and "rgba_sha256", the SHA-256 of the whole
picture's raw RGBA (row-major).  Each part is checked, the parts stitched and the whole checked again (size and
rgba_sha256); then it is a picture like any other (BC3 when big, installed whole as "<source key's name>.png").  A part
missing or not matching is refused like any damaged file: the game keeps its own art for that picture.

The art in a patcher's repository: <art>/listing.json (format "vvfp-hd-art-listing") and the PNGs it lists, nothing
else (docs/wip/hd-art-pipeline.md, "Repo layout").  Two steps:

    python package_hd_art.py bc3 <art>
        (build time) the BC3 (DXT5) copies of the big environment pictures -- whole pictures of 512x512 or more at
        1x: backgrounds, maps, help pages -- into <art>/bc3/<file without .png>.dds, a quarter of the GPU memory, so
        a 32-bit game keeps room at 4x.  Each .dds records the png_sha256 of the PNG it was made from (in the
        header's reserved bytes); one already made from the same PNG is kept.  Faces, sprite sheets and fonts stay
        lossless PNGs.

    python package_hd_art.py install <art> <game folder> <destination>
        (patch time) into <destination> (the patcher's "HD Art\\<k>x" beside the renderer's DLL): listing.json, each
        picture whose game file is the one the art was made from (its SHA-256 equals the listing's source_sha256),
        as its checked .dds (big pictures, when made) or its checked PNG (png_sha256), and index.txt for the DLL.
        A picture the game does not have, or has changed (a mod), is left out: the game keeps its own art for it.
        Files already in <destination> are removed first.

index.txt, one tab-separated line a picture:
    P  name  file  kind  logical_w  logical_h  texture_w  texture_h  cell_w  cell_h  cols  rows  gutter  fnv
and, for glyph sheets, one line a glyph after it:  G  x0  y0  x1  y1  tx  ty; for a sheet installed as tile files
("Tile files" below; its file is then "*"), one line a tile:  T  i  j  x0  y0  x1  y1  file.
name: the picture's file name in lower case; kind 0 whole, 1 grid, 2 glyphs; fnv: FNV-1a 32 of the game's file as it
was at patch time (8 hex digits), which the DLL checks again when the game loads it, so a picture changed after the
patch also keeps its own art.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

FORMAT = "vvfp-hd-art-listing"
KINDS = {"whole": 0, "grid": 1, "glyphs": 2}
BC3_MIN_LOGICAL = 512
BC3_FOLDER = "bc3"
MAX_TEXTURE = 16384     # D3D11's largest texture side; the renderer checks the card's own limit at load


def fnv1a32(data: bytes) -> int:
    h = 2166136261
    for b in data:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_listing(art: Path) -> dict:
    listing = json.loads((Path(art) / "listing.json").read_text(encoding="utf-8"))
    if listing.get("format") != FORMAT or not isinstance(listing.get("pictures"), list):
        raise ValueError(f"{art}: not an HD art listing")
    return listing


def picture_sha256(entry: dict) -> str:
    """What a .dds records of the picture it was made from: png_sha256, or for a split picture its rgba_sha256."""
    return entry["rgba_sha256"] if "parts" in entry else entry["png_sha256"]


def whole_name(entry: dict) -> str:
    """The picture's file name as installed: its "file", or for a split picture (which has none) its source key's,
    the pipeline's usual name ("Images/bg.png" -> "Images__bg.png.png")."""
    return entry.get("file") or entry["source"].replace("/", "__") + ".png"


def stitch_parts(art: Path, entry: dict):
    """(Pillow) A split picture: each part checked (png_sha256), the parts stacked top to bottom at their "y", then
    the whole checked against texture_w x texture_h and rgba_sha256 (raw RGBA, row-major).  Raises ValueError with
    the reason on any mismatch."""
    from PIL import Image
    w, h = entry["texture_w"], entry["texture_h"]
    whole = Image.new("RGBA", (w, h))
    y = 0
    for part in sorted(entry["parts"], key=lambda p: p["y"]):
        path = Path(art) / part["file"]
        if not path.is_file():
            raise ValueError(f"{path}: part missing")
        if _sha256(path) != part["png_sha256"]:
            raise ValueError(f"{path}: damaged part (png_sha256 does not match the listing)")
        with Image.open(path) as im:
            piece = im.convert("RGBA")
        if part["y"] != y or piece.size != (w, part["height"]):
            raise ValueError(f"{path}: part is {piece.size[0]}x{piece.size[1]} at y {part['y']}, "
                             f"the listing has {w}x{part['height']} at y {y}")
        whole.paste(piece, (0, y))
        y += part["height"]
    if y != h:
        raise ValueError(f"{whole_name(entry)}: the parts are {y} rows high, the picture is {h}")
    if hashlib.sha256(whole.tobytes()).hexdigest() != entry["rgba_sha256"]:
        raise ValueError(f"{whole_name(entry)}: the stitched parts are not the listing's picture (rgba_sha256)")
    return whole


def uses_bc3(entry: dict) -> bool:
    return (entry["kind"] == "whole" and entry["logical_w"] >= BC3_MIN_LOGICAL and entry["logical_h"] >= BC3_MIN_LOGICAL
            and entry["texture_w"] % 4 == 0 and entry["texture_h"] % 4 == 0)


def bc3_name(entry: dict) -> str:
    """The .dds of a picture, relative to the art folder: bc3/<file without .png>.dds."""
    return f"{BC3_FOLDER}/{Path(whole_name(entry)).stem}.dds"


# ---- BC3 (build time; numpy) ------------------------------------------------------------------------------------------

def _to565(c):
    import numpy as np
    c = np.clip(np.rint(c), 0, 255).astype(np.uint32)
    return ((c[..., 0] >> 3) << 11) | ((c[..., 1] >> 2) << 5) | (c[..., 2] >> 3)


def _from565(v):
    import numpy as np
    r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], axis=-1).astype(np.float32)


def bc3_blocks(rgba) -> bytes:
    """BC3 (DXT5) of an RGBA image whose sides are multiples of 4: bounding-box endpoints inset by 1/16 of the range,
    each texel the nearest of the four colors and of the eight alphas."""
    import numpy as np
    h, w, _ = rgba.shape
    blocks = rgba.reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4).astype(np.float32)
    out = np.empty((blocks.shape[0], 16), np.uint8)
    share = np.array([0, 7, 1, 2, 3, 4, 5, 6], np.float32)     # alpha code -> a1's share, in sevenths (a0 > a1)
    for start in range(0, blocks.shape[0], 65536):
        b = blocks[start:start + 65536]
        n = b.shape[0]
        a = b[..., 3]
        a0, a1 = a.max(1), a.min(1)
        levels = np.floor((a0[:, None] * (7 - share) + a1[:, None] * share) / 7 + 0.5)
        aidx = np.abs(a[:, :, None] - levels[:, None, :]).argmin(2).astype(np.uint64)
        aidx[a0 == a1] = 0
        abits = np.zeros(n, np.uint64)
        for i in range(16):
            abits |= aidx[:, i] << np.uint64(3 * i)
        rgb = b[..., :3]
        hi, lo = rgb.max(1), rgb.min(1)
        inset = (hi - lo) / 16
        c0, c1 = _to565(hi - inset), _to565(lo + inset)
        p0, p1 = _from565(c0), _from565(c1)
        palette = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], axis=1)
        cidx = ((rgb[:, :, None, :] - palette[:, None, :, :]) ** 2).sum(3).argmin(2).astype(np.uint32)
        cbits = np.zeros(n, np.uint32)
        for i in range(16):
            cbits |= cidx[:, i] << np.uint32(2 * i)
        block = out[start:start + n]
        block[:, 0] = a0.astype(np.uint8)
        block[:, 1] = a1.astype(np.uint8)
        for i in range(6):
            block[:, 2 + i] = ((abits >> np.uint64(8 * i)) & np.uint64(255)).astype(np.uint8)
        block[:, 8] = c0 & 255
        block[:, 9] = c0 >> 8
        block[:, 10] = c1 & 255
        block[:, 11] = c1 >> 8
        for i in range(4):
            block[:, 12 + i] = (cbits >> np.uint32(8 * i)) & 255
    return out.tobytes()


def bc3_decode(data: bytes, w: int, h: int):
    """The RGBA a BC3 decoder makes of `data` (for the packager's own check)."""
    import numpy as np
    blk = np.frombuffer(data, np.uint8).reshape(-1, 16)
    a0, a1 = blk[:, 0].astype(np.float32), blk[:, 1].astype(np.float32)
    share = np.array([0, 7, 1, 2, 3, 4, 5, 6], np.float32)
    levels = np.floor((a0[:, None] * (7 - share) + a1[:, None] * share) / 7 + 0.5)
    abits = np.zeros(len(blk), np.uint64)
    for i in range(6):
        abits |= blk[:, 2 + i].astype(np.uint64) << np.uint64(8 * i)
    aidx = np.stack([(abits >> np.uint64(3 * i)) & np.uint64(7) for i in range(16)], 1).astype(np.intp)
    alpha = np.take_along_axis(levels, aidx, 1)
    c0 = blk[:, 8].astype(np.uint32) | (blk[:, 9].astype(np.uint32) << 8)
    c1 = blk[:, 10].astype(np.uint32) | (blk[:, 11].astype(np.uint32) << 8)
    p0, p1 = _from565(c0), _from565(c1)
    palette = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], axis=1)
    cbits = (blk[:, 12].astype(np.uint32) | (blk[:, 13].astype(np.uint32) << 8) |
             (blk[:, 14].astype(np.uint32) << 16) | (blk[:, 15].astype(np.uint32) << 24))
    cidx = np.stack([(cbits >> np.uint32(2 * i)) & 3 for i in range(16)], 1).astype(np.intp)
    rgb = np.take_along_axis(palette, cidx[:, :, None].repeat(3, 2), 1)
    px = np.concatenate([rgb, alpha[:, :, None]], 2)
    return px.reshape(h // 4, w // 4, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 4)


def dds_png_sha256(dds: Path) -> str | None:
    """The png_sha256 a packager-made .dds records (header bytes 32-63), or None."""
    try:
        with open(dds, "rb") as f:
            head = f.read(128)
    except OSError:
        return None
    if len(head) < 128 or head[:4] != b"DDS " or head[84:88] != b"DXT5":
        return None
    return head[32:64].hex()


def write_dds(png, dds: Path, png_sha256: str) -> float:
    """The picture (a PNG's path, or a Pillow image) as a BC3 .dds recording `png_sha256`; returns the mean absolute
    error per channel (0-255)."""
    import numpy as np
    from PIL import Image
    rgba = np.asarray(png.convert("RGBA") if isinstance(png, Image.Image) else Image.open(png).convert("RGBA"))
    h, w, _ = rgba.shape
    data = bc3_blocks(rgba)
    header = struct.pack("<4s7I", b"DDS ", 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000, h, w, len(data), 0, 0)
    header += bytes.fromhex(png_sha256) + bytes(12)   # dwReserved1[11]: the PNG it was made from
    header += struct.pack("<2I4s5I", 32, 0x4, b"DXT5", 0, 0, 0, 0, 0)
    header += struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    assert len(header) == 128
    dds.parent.mkdir(parents=True, exist_ok=True)
    temp = dds.with_suffix(".dds.tmp")
    temp.write_bytes(header + data)
    temp.replace(dds)
    return float(np.abs(bc3_decode(data, w, h) - rgba.astype(np.float32)).mean())


def too_big(listing: dict) -> list[str]:
    """The pictures whose texture is wider or taller than MAX_TEXTURE (D3D11's limit; many cards' D3D9 limit too).
    The renderer draws such a picture from tiles of at most 8,192 cut on its cells' and glyphs' edges (a whole picture
    cannot be cut: it keeps its original art, as does a sheet with a cell bigger than a tile)."""
    return [f"{e['source']}: {e['texture_w']}x{e['texture_h']}" for e in listing["pictures"]
            if e["texture_w"] > MAX_TEXTURE or e["texture_h"] > MAX_TEXTURE]


def make_bc3(art: Path) -> dict:
    """(Build time) the .dds of every big picture, made again only when its PNG changed.  Warns (stderr) about any
    texture over MAX_TEXTURE px."""
    art = Path(art)
    listing = read_listing(art)
    for big in too_big(listing):
        print(f"WARNING: {art}: {big} is over {MAX_TEXTURE} px; the renderer draws it from tiles cut on its cells' "
              f"edges (a whole picture, or one cell bigger than a tile, keeps its original art), and a 32-bit game "
              f"needs the room to decode it at once. Check it in the HD Graphics Log.", file=sys.stderr)
    made = kept = 0
    worst = 0.0
    for e in listing["pictures"]:
        if not uses_bc3(e):
            continue
        dds = art / bc3_name(e)
        if dds_png_sha256(dds) == picture_sha256(e):
            kept += 1
            continue
        if "parts" in e:
            png = stitch_parts(art, e)
        else:
            png = art / e["file"]
            if _sha256(png) != e["png_sha256"]:
                raise ValueError(f"{png}: not the listing's picture (png_sha256)")
        worst = max(worst, write_dds(png, dds, picture_sha256(e)))
        made += 1
    return {"made": made, "kept": kept, "worst_mean_error": round(worst, 2)}


def shipped_files(art: Path) -> list[Path]:
    """The files a build ships of one art folder: listing.json, every PNG (each part of a split picture) and each big
    picture's .dds."""
    art = Path(art)
    listing = read_listing(art)
    pngs = []
    for e in listing["pictures"]:
        pngs += [art / p["file"] for p in e["parts"]] if "parts" in e else [art / e["file"]]
    return ([art / "listing.json"] + pngs
            + [art / bc3_name(e) for e in listing["pictures"] if uses_bc3(e)])


# ---- tile files (patch time; Pillow) ------------------------------------------------------------------------------------
# A sheet too big to decode whole in a 32-bit game -- one that tiles at the renderer's TILE_CAP, or whose RGBA is over
# DECODE_LIMIT bytes -- is installed as tile files of at most PATCH_TILE texels a side, cut on its cells' and glyphs'
# edges by the renderer's own rule (hd_math.h, hd_tile_cuts; the boxes as hd_art.h's hd_art_boxes).  The renderer
# decodes one tile file at a time.  A whole picture (one box) is never cut: it installs as one file.

TILE_CAP = 8192                 # the renderer's largest tile (HD_TILE_CAP)
PATCH_TILE = 4096               # the tile files' largest side: at most 64 MB to decode, and any D3D9 card takes it
DECODE_LIMIT = 128 * 2**20      # RGBA bytes over which a picture is installed as tiles
TILES_MAX = 64                  # tiles a side (HD_TILES_MAX)


def needs_tile_files(entry: dict) -> bool:
    w, h = entry["texture_w"], entry["texture_h"]
    return entry["kind"] != "whole" and (w > TILE_CAP or h > TILE_CAP or w * h * 4 > DECODE_LIMIT)


def tile_cuts(total: int, maxt: int, boxes: list[tuple[int, int]], cap: int = TILES_MAX) -> list[int]:
    """hd_tile_cuts: the cuts of one axis [0, total) into tiles of at most `maxt`, never inside a box (lo, hi); a cut
    as far along as it can go.  [] when it cannot be done."""
    cuts, start = [0], 0
    while start < total:
        c = min(start + maxt, total)
        moved = True
        while moved and c > start:
            moved = False
            for lo, hi in boxes:
                if lo < c < hi:
                    c, moved = lo, True
        if c <= start or len(cuts) - 1 >= cap:
            return []
        cuts.append(c)
        start = c
    return cuts


def tile_boxes(entry: dict, axis: int, k: int) -> list[tuple[int, int]]:
    """hd_art_boxes: the boxes of one axis (0 x, 1 y) no cut may go through, in texels -- each cell with its gutters,
    each glyph with its gutters, or the whole picture."""
    g = int(entry.get("gutter", 0))
    if entry["kind"] == "grid":
        stride = (entry["cell_h"] if axis else entry["cell_w"]) * k + 2 * g
        return [(i * stride, (i + 1) * stride) for i in range(entry["rows"] if axis else entry["cols"])]
    if entry["kind"] == "glyphs" and entry.get("glyphs"):
        out = []
        for glyph in entry["glyphs"]:
            x0, y0, x1, y1 = glyph["logical"]
            t0 = glyph["texels"][axis]
            out.append((t0 - g, t0 + ((y1 - y0) if axis else (x1 - x0)) * k + g))
        return out
    return [(0, entry["texture_h"] if axis else entry["texture_w"])]


def write_tile_files(picture, entry: dict, dest: Path, file: str, k: int) -> list[tuple]:
    """The picture (a PNG's path, or a Pillow image) cut into tile files in `dest` ("<file stem>.tile<j>_<i>.png"):
    [(i, j, x0, y0, x1, y1, tile file), ...] row by row, or [] when it cannot be cut (installed whole instead)."""
    from PIL import Image
    cx = tile_cuts(entry["texture_w"], PATCH_TILE, tile_boxes(entry, 0, k))
    cy = tile_cuts(entry["texture_h"], PATCH_TILE, tile_boxes(entry, 1, k))
    if not cx or not cy or (len(cx) == 2 and len(cy) == 2):
        return []
    limit, Image.MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS, None   # the listing's own, checked picture
    try:
        whole = picture if isinstance(picture, Image.Image) else Image.open(picture)
        whole = whole.convert("RGBA") if whole.mode != "RGBA" else whole
        if whole.size != (entry["texture_w"], entry["texture_h"]):
            return []
        tiles = []
        stem = Path(file).stem
        for j in range(len(cy) - 1):
            for i in range(len(cx) - 1):
                name = f"{stem}.tile{j:02d}_{i:02d}.png"
                whole.crop((cx[i], cy[j], cx[i + 1], cy[j + 1])).save(dest / name, compress_level=1)
                tiles.append((i, j, cx[i], cy[j], cx[i + 1], cy[j + 1], name))
        return tiles
    except MemoryError:
        for leftover in dest.glob(f"{Path(file).stem}.tile*.png"):
            leftover.unlink()
        return []
    finally:
        Image.MAX_IMAGE_PIXELS = limit


# ---- install (patch time; standard library, Pillow for split pictures and tile files) ---------------------------------

def install(art: Path, game: Path, dest: Path, extra_sources: dict | None = None) -> dict:
    """Installs one scale's art for the game in `game` into `dest` (see the module's text).  `extra_sources`: the
    patcher's own pictures (listing keys outside the game, e.g. "vvfp/<name>") -> their files."""
    art, game, dest = Path(art), Path(game), Path(dest)
    listing = read_listing(art)
    extra_sources = extra_sources or {}
    if dest.is_dir():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    lines, names, used, skipped, damaged, gpu = [], set(), 0, [], [], 0
    for e in listing["pictures"]:
        key = e["source"]
        name = key.rsplit("/", 1)[-1].lower()
        source = Path(extra_sources[key]) if key in extra_sources else game.joinpath(*key.split("/"))
        if name in names or not source.is_file() or _sha256(source) != e["source_sha256"]:
            skipped.append(key)
            continue
        file, tiles = None, []
        if uses_bc3(e) and dds_png_sha256(art / bc3_name(e)) == picture_sha256(e):
            file = Path(bc3_name(e)).name
            shutil.copyfile(art / bc3_name(e), dest / file)
            gpu += e["texture_w"] * e["texture_h"]
        elif "parts" in e:   # split for GitHub's file size limit: checked, stitched and installed whole (or tiles)
            try:
                whole = stitch_parts(art, e)
            except ValueError as error:
                damaged.append(str(error))
            else:
                file = whole_name(e)
                tiles = write_tile_files(whole, e, dest, file, int(listing["scale"])) if needs_tile_files(e) else []
                if not tiles:
                    whole.save(dest / file)
                gpu += e["texture_w"] * e["texture_h"] * 4
        elif (art / e["file"]).is_file() and _sha256(art / e["file"]) == e["png_sha256"]:
            file = e["file"]
            tiles = write_tile_files(art / file, e, dest, file, int(listing["scale"])) if needs_tile_files(e) else []
            if not tiles:
                shutil.copyfile(art / file, dest / file)
            gpu += e["texture_w"] * e["texture_h"] * 4
        else:
            damaged.append(f"{art / e['file']}: missing or damaged (png_sha256 does not match the listing)")
        if file is None:
            skipped.append(key)
            continue
        names.add(name)
        used += 1
        lines.append("\t".join(str(v) for v in (
            "P", name, "*" if tiles else file, KINDS[e["kind"]], e["logical_w"], e["logical_h"], e["texture_w"],
            e["texture_h"], e.get("cell_w", e["logical_w"]), e.get("cell_h", e["logical_h"]), e.get("cols", 1),
            e.get("rows", 1), e.get("gutter", 0), f"{fnv1a32(source.read_bytes()):08X}")))
        for g in e.get("glyphs", []):
            x0, y0, x1, y1 = g["logical"]
            tx, ty = g["texels"][:2]
            lines.append("\t".join(str(v) for v in ("G", x0, y0, x1, y1, tx, ty)))
        for i, j, x0, y0, x1, y1, tile in tiles:
            lines.append("\t".join(str(v) for v in ("T", i, j, x0, y0, x1, y1, tile)))
    shutil.copyfile(art / "listing.json", dest / "listing.json")
    (dest / "index.txt").write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    return {"scale": int(listing["scale"]), "pictures": used, "left_out": skipped, "damaged": damaged,
            "gpu_mb_all_resident": round(gpu / 2**20, 1)}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "bc3":
        print(json.dumps(make_bc3(Path(sys.argv[2]))))
    elif len(sys.argv) == 5 and sys.argv[1] == "install":
        print(json.dumps(install(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))))
    else:
        raise SystemExit(__doc__)
