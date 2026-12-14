"""Packages and installs the HD art pipeline's art for the HD renderer (VV's native/vvfp_sharp_picture/hd_art.h).

Shared by every LDW patcher: this file imports nothing patcher-specific, so another patcher copies it byte for byte.
The standard library is enough to install; numpy and Pillow are needed only to make the BC3 copies (`make_bc3`), and
Pillow to install a split picture, tile files or a derived picture ("Derived pictures" below).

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

An HD art pack may come from someone else, so every name the listing gives a file is checked before anything is
read or written (check_names): each source key a relative "/" path of plain names, and each "file", each part's
"file", each installed name and each .dds's name one plain file name.  A listing with any other name is refused whole
(ValueError), and every file written goes through _inside: a plain name, resolving directly in its folder.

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
    """The art's listing.json; ValueError when it is not one, or when any name in it is not safe (check_names)."""
    listing = json.loads((Path(art) / "listing.json").read_text(encoding="utf-8"))
    if listing.get("format") != FORMAT or not isinstance(listing.get("pictures"), list):
        raise ValueError(f"{art}: not an HD art listing")
    for i, e in enumerate(listing["pictures"]):
        try:
            check_names(e)
        except ValueError as error:
            raise ValueError(f"{art}: listing refused, picture {i}: {error}") from None
    return listing


def picture_sha256(entry: dict) -> str:
    """What a .dds records of the picture it was made from: png_sha256, or for a split picture its rgba_sha256."""
    return entry["rgba_sha256"] if "parts" in entry else entry["png_sha256"]


def whole_name(entry: dict) -> str:
    """The picture's file name as installed: its "file", or for a split picture (which has none) its source key's,
    the pipeline's usual name ("Images/bg.png" -> "Images__bg.png.png")."""
    return entry.get("file") or entry["source"].replace("/", "__") + ".png"


# ---- names from the listing ---------------------------------------------------------------------------------------------

_DEVICES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {f"{d}{i}" for d in ("COM", "LPT") for i in range(10)}


def plain_name(name) -> str:
    """`name` when it is one plain file name that Windows keeps as it is: printable ASCII (as index.txt is); no "/",
    "\\", drive, stream or wildcard character; no ".."; not "."; no leading or trailing space, no trailing dot; not a
    device name (CON, NUL, COM1 ...), with or without an extension.  Otherwise raises ValueError."""
    if (not isinstance(name, str) or name in ("", ".") or ".." in name or not name.isascii() or not name.isprintable()
            or any(c in name for c in '<>:"/\\|?*') or name != name.strip(" ") or name.endswith(".")
            or name.split(".")[0].rstrip(" ").upper() in _DEVICES):
        raise ValueError(f"not a plain file name: {name!r}")
    return name


def check_names(entry: dict) -> None:
    """Raises ValueError unless every name the entry gives a file is safe: its source key a relative "/" path of plain
    names ("Images/bg.png"), and its "file", each part's "file", its installed name (whole_name) and its .dds's name
    (bc3_name) plain names."""
    if not isinstance(entry, dict) or not isinstance(entry.get("source"), str):
        raise ValueError("no source key")
    for step in entry["source"].split("/"):
        try:
            plain_name(step)
        except ValueError:
            raise ValueError(f"not a relative path of plain names: source {entry['source']!r}") from None
    if "parts" in entry:
        if not isinstance(entry["parts"], list) or not all(isinstance(p, dict) for p in entry["parts"]):
            raise ValueError(f"source {entry['source']!r}: parts are not a list of parts")
        names = [p.get("file") for p in entry["parts"]]
    else:
        names = [entry.get("file")]
    for name in names:
        plain_name(name)
    plain_name(whole_name(entry))
    plain_name(Path(bc3_name(entry)).name)


def _inside(folder: Path, name: str) -> Path:
    """`folder` / `name`, checked before a file is written there: a plain name (plain_name) that resolves to a file
    directly in `folder` (on Windows compared without regard to case).  Otherwise raises ValueError."""
    root = Path(folder).resolve()
    path = root / plain_name(name)
    if path.resolve().parent != root:
        raise ValueError(f"{path}: not a file directly in {root}")
    return path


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
        dds = _inside(art / BC3_FOLDER, Path(bc3_name(e)).name)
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
                whole.crop((cx[i], cy[j], cx[i + 1], cy[j + 1])).save(_inside(dest, name), compress_level=1)
                tiles.append((i, j, cx[i], cy[j], cx[i + 1], cy[j + 1], name))
        return tiles
    except MemoryError:
        for leftover in dest.glob(f"{Path(file).stem}.tile*.png"):
            leftover.unlink()
        return []
    finally:
        Image.MAX_IMAGE_PIXELS = limit


# ---- derived pictures (patch time; Pillow) ------------------------------------------------------------------------------
# A picture the patcher makes in the game from a listed one, pixel for pixel at 1x (a skin tone's copy of a head or body
# sheet: the owner, 2026-12-11, "make every resized/toned form once and cache it"), gets HD art made from the listed
# picture's HD art the same way: each texel takes the change its 1x pixel took.  Where the 1x pixel is unchanged (eyes,
# brows, lips, hair, clothes, anything outside the tone's mask) the texel is the HD art's own, byte for byte; where it
# changed, the texel is the changed 1x color plus the HD art's own detail there (the texel less the 1x pixel it
# grew from), scaled by how much the change darkened or lightened that pixel.  So every rule the 1x change followed
# holds at HD.  Made once and cached (DERIVE_VERSION and the hashes of the HD art and both 1x pictures name the file);
# nothing is done per frame.

DERIVE_VERSION = 2              # 2: the texels on the edge of the change judged by their own color
DERIVE_SCALE = (0.2, 3.0)       # the HD detail's scale: the changed pixel's luma over the original's, held to this
DERIVE_DETAIL = 40.0            # the HD detail (a texel less its smooth 1x color) held to this, a channel: more is not
#                                 shading but other art (a highlight where the 1x pixel is a lip), which is not carried


def _padded(big, g: int):
    """`big` with a gutter of `g` texels on each side, its edge texels repeated."""
    from PIL import Image
    if g <= 0:
        return big
    w, h = big.size
    out = Image.new(big.mode, (w + 2 * g, h + 2 * g))
    out.paste(big, (g, g))
    out.paste(big.crop((0, 0, w, 1)).resize((w, g)), (g, 0))
    out.paste(big.crop((0, h - 1, w, h)).resize((w, g)), (g, h + g))
    out.paste(out.crop((g, 0, g + 1, h + 2 * g)).resize((g, h + 2 * g)), (0, 0))
    out.paste(out.crop((w + g - 1, 0, w + g, h + 2 * g)).resize((g, h + 2 * g)), (w + g, 0))
    return out


def spread(picture, entry: dict, k: int, smooth: bool = False):
    """A 1x picture (Pillow, logical_w x logical_h) laid out as the entry's HD texture: each cell (or the whole) made
    k times as big by repeating its pixels (smooth: bilinear, each pixel weighted by its alpha, so pixels of alpha 0
    lend nothing), at its place with its gutters (edge texels repeated).  None when the picture or the entry does not
    fit that layout."""
    from PIL import Image
    how = Image.BILINEAR if smooth else Image.NEAREST
    g = int(entry.get("gutter", 0))
    if picture.size != (entry["logical_w"], entry["logical_h"]) or entry["kind"] not in ("grid", "whole"):
        return None
    if entry["kind"] == "whole":
        cw, ch, cols, rows = entry["logical_w"], entry["logical_h"], 1, 1
    else:
        cw, ch, cols, rows = entry["cell_w"], entry["cell_h"], entry["cols"], entry["rows"]
    sx, sy = cw * k + 2 * g, ch * k + 2 * g
    if (sx * cols, sy * rows) != (entry["texture_w"], entry["texture_h"]):
        return None
    out = Image.new("RGBA", (entry["texture_w"], entry["texture_h"]))
    for r in range(rows):
        for c in range(cols):
            cell = picture.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)).resize((cw * k, ch * k), how)
            out.paste(_padded(cell, g), (c * sx, r * sy))
    return out


def _filled(pictures: list, have, rings: int) -> list:
    """Each of `pictures` (same size, 1x) as RGBA: its pixels where `have` (L, 0 / 255) is set, and the pixels within
    `rings` of them given the mean color of their neighbors already set (ring by ring); alpha 255 there, 0 elsewhere."""
    from PIL import Image, ImageChops, ImageFilter
    w, h = have.size
    have = have.point(lambda v: 255 if v else 0)
    set_ = bytearray(have.tobytes())
    data = [list(p.convert("RGB").getdata()) for p in pictures]
    for _ in range(rings):
        ring = ImageChops.subtract(have.filter(ImageFilter.MaxFilter(3)), have).tobytes()
        new = [i for i, v in enumerate(ring) if v]
        if not new:
            break
        colors = []
        for i in new:
            x, y = i % w, i // w
            near = [j for j in (i - w - 1, i - w, i - w + 1, i - 1, i + 1, i + w - 1, i + w, i + w + 1)
                    if 0 <= j < w * h and abs(j % w - x) <= 1 and abs(j // w - y) <= 1 and set_[j]]
            colors.append([tuple(sum(c[j][n] for j in near) // len(near) for n in range(3)) for c in data])
        for i, row in zip(new, colors):
            for c, color in zip(data, row):
                c[i] = color
            set_[i] = 255
        have = Image.frombytes("L", (w, h), bytes(set_))
    out = []
    for c in data:
        picture = Image.new("RGB", (w, h))
        picture.putdata(c)
        out.append(Image.merge("RGBA", picture.split() + (have,)))
    return out


RIM_CHROMA = (0.15, 0.10)       # a kept rim pixel is the skin's soft edge when its g/r and b/r are this near theirs


def _skin_rim(base, mask1):
    """The kept pixels on the outline of the change -- touching a changed pixel and a clear one (alpha 0) -- whose
    chroma (g / r, b / r) is within RIM_CHROMA of the mean of their changed neighbors': the skin's own shaded, soft
    edge (a chin's rim), which the 1x change left as it was.  An L picture (255 there)."""
    from PIL import Image, ImageChops, ImageFilter
    w, h = base.size
    changed = mask1.tobytes()
    beside = ImageChops.subtract(mask1.filter(ImageFilter.MaxFilter(3)), mask1).tobytes()
    px = list(base.getdata())
    out = bytearray(w * h)
    tg, tb = RIM_CHROMA
    for i in (i for i, v in enumerate(beside) if v):
        if px[i][3] == 0 or px[i][0] == 0:
            continue
        x, y = i % w, i // w
        ring = [j for j in (i - w - 1, i - w, i - w + 1, i - 1, i + 1, i + w - 1, i + w, i + w + 1)
                if 0 <= j < w * h and abs(j % w - x) <= 1 and abs(j // w - y) <= 1]
        skin = [j for j in ring if changed[j] and px[j][0]]
        if not skin or (len(ring) == 8 and not any(px[j][3] == 0 for j in ring)):
            continue
        g = sum(px[j][1] / px[j][0] for j in skin) / len(skin)
        b = sum(px[j][2] / px[j][0] for j in skin) / len(skin)
        if abs(px[i][1] / px[i][0] - g) <= tg and abs(px[i][2] / px[i][0] - b) <= tb:
            out[i] = 255
    return Image.frombytes("L", (w, h), bytes(out))


def derive(hd, base, changed, entry: dict, k: int):
    """The HD art of `changed` (a 1x picture made from `base` pixel for pixel) from `base`'s HD art `hd` (all Pillow
    RGBA).  None when they do not fit the entry's layout.

    Which texels change: away from the edge of the changed pixels, a texel changes when its 1x pixel did.  On that
    edge (the texels of the pixels next to it, on either side) the HD art's shapes are not the 1x pixels' squares, so
    each texel is judged by its own color: it changes when it is nearer the 1x colors of the changed pixels around it
    than those of the unchanged, visible ones around it (skin that the HD art drew past the 1x pixels -- a chin's
    rounded rim, the skin round an eye -- is toned; an eye's white, a lip or hair drawn into a changed pixel is not).
    Every other texel is the HD art's own, byte for byte."""
    from PIL import Image, ImageChops, ImageFilter, ImageMath
    if base.size != changed.size or hd.size != (entry["texture_w"], entry["texture_h"]):
        return None
    diff = ImageChops.difference(base, changed).split()
    mask1 = ImageChops.lighter(ImageChops.lighter(diff[0], diff[1]), ImageChops.lighter(diff[2], diff[3]))
    mask1 = mask1.point(lambda v: 255 if v else 0)
    # the change at HD: the changed pixels and the skin's soft rim the 1x change left (it takes its neighbors' change)
    tone1 = ImageChops.lighter(mask1, _skin_rim(base, mask1))
    near = spread(Image.merge("RGBA", [tone1] * 4), entry, k)
    if near is None:
        return None
    edge1 = ImageChops.subtract(tone1.filter(ImageFilter.MaxFilter(3)), tone1.filter(ImageFilter.MinFilter(3)))
    other1 = ImageChops.subtract(base.getchannel("A").point(lambda v: 255 if v else 0), tone1)
    # the changed pixels' colors (and the unchanged visible pixels' colors), carried 2 pixels past their edge, spread
    # smooth (a pixel without one lends nothing): the change follows the HD art's smooth shapes
    fb, fd = _filled([base, changed], mask1, 2)
    (fo,) = _filled([base], other1, 2)
    b = spread(fb, entry, k, smooth=True)
    d = spread(fd, entry, k, smooth=True)
    o = spread(fo, entry, k, smooth=True)
    edge = spread(Image.merge("RGBA", [edge1] * 4), entry, k).getchannel("R")
    hf = [c.convert("F") for c in hd.split()]
    bf = [c.convert("F") for c in b.split()]
    of = [c.convert("F") for c in o.split()]
    to_skin = ImageMath.lambda_eval(
        lambda a: (a["hr"] - a["br"]) * (a["hr"] - a["br"]) + (a["hg"] - a["bg"]) * (a["hg"] - a["bg"]) +
        (a["hb"] - a["bb"]) * (a["hb"] - a["bb"]), hr=hf[0], hg=hf[1], hb=hf[2], br=bf[0], bg=bf[1], bb=bf[2])
    to_other = ImageMath.lambda_eval(
        lambda a: (a["hr"] - a["or"]) * (a["hr"] - a["or"]) + (a["hg"] - a["og"]) * (a["hg"] - a["og"]) +
        (a["hb"] - a["ob"]) * (a["hb"] - a["ob"]), hr=hf[0], hg=hf[1], hb=hf[2], **{"or": of[0]}, og=of[1], ob=of[2])
    judged = ImageMath.lambda_eval(
        lambda a: (a["ha"] > 0) * (a["ba"] > 0) * ((a["oa"] <= 0) + (a["ds"] <= a["do"]) > 0),
        ha=hf[3], ba=bf[3], oa=of[3], ds=to_skin, do=to_other)
    mask = ImageMath.lambda_eval(lambda a: ((a["e"] > 0) * a["j"] + (a["e"] <= 0) * (a["n"] > 0)) * 255,
                                 e=edge.convert("F"), j=judged, n=near.getchannel("R").convert("F")).convert("L")
    # a texel judged against all but at most one of its 8 neighbors is a speck, not a shape: on the edge, it takes
    # theirs (a lone 1x pixel's whole block -- 2 x 2 texels and more -- is kept)
    around = mask.filter(ImageFilter.Kernel((3, 3), [1, 1, 1, 1, 0, 1, 1, 1, 1], scale=8))
    flipped = ImageMath.lambda_eval(
        lambda a: ((a["m"] > 0) * (a["n"] > 32) + (a["m"] <= 0) * (a["n"] >= 223)) * 255,
        m=mask.convert("F"), n=around.convert("F")).convert("L")
    mask = Image.composite(flipped, mask, edge)
    lo, hi = DERIVE_SCALE
    s = ImageMath.lambda_eval(lambda a: a["min"](a["max"](a["d"] / a["max"](a["b"], 1.0), lo), hi),
                              b=b.convert("L").convert("F"), d=d.convert("L").convert("F"))
    bands = []
    for hc, bc, dc in zip(hd.split()[:3], b.split()[:3], d.split()[:3]):
        v = ImageMath.lambda_eval(
            lambda a: a["d"] + a["min"](a["max"](a["h"] - a["b"], -DERIVE_DETAIL), DERIVE_DETAIL) * a["s"],
            h=hc.convert("F"),
                                  b=bc.convert("F"), d=dc.convert("F"), s=s)
        bands.append(v.point(lambda x: x + 0.5).convert("L"))   # F to L holds 0..255 (rounded)
    toned = Image.merge("RGBA", bands + [hd.getchannel("A")])
    return Image.composite(toned, hd, mask)


def _derived_hd(art: Path, e: dict, base_source: Path, changed: Path, cache: Path, k: int, made: list):
    """The cached HD art of a derived picture (made into `cache` when not there yet), or None."""
    from PIL import Image
    key = hashlib.sha256(f"{DERIVE_VERSION}|{k}|{picture_sha256(e)}|{_sha256(base_source)}|{_sha256(changed)}"
                         .encode("ascii")).hexdigest()[:32]
    path = cache / f"{key}.png"
    if path.is_file():
        return path
    limit, Image.MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS, None
    try:
        hd = stitch_parts(art, e) if "parts" in e else Image.open(art / e["file"]).convert("RGBA")
        with Image.open(base_source) as b, Image.open(changed) as d:
            out = derive(hd, b.convert("RGBA"), d.convert("RGBA"), e, k)
    except (OSError, ValueError, MemoryError):
        return None
    finally:
        Image.MAX_IMAGE_PIXELS = limit
    if out is None:
        return None
    cache.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    out.save(temp, format="PNG", compress_level=3)
    temp.replace(path)
    made.append(path.name)
    return path


# ---- install (patch time; standard library, Pillow for split pictures, tile files and derived pictures) --------------

def install(art: Path, game: Path, dest: Path, extra_sources: dict | None = None, derived: dict | None = None,
            cache: Path | None = None) -> dict:
    """Installs one scale's art for the game in `game` into `dest` (see the module's text).  `extra_sources`: the
    patcher's own pictures (listing keys outside the game, e.g. "vvfp/<name>") -> their files.  `derived`: pictures
    the patcher made in the game from listed ones ("Images/<name>" -> (the listed picture's key, the made file)), whose
    HD art is made from that picture's ("Derived pictures" above) and kept in `cache` (outside `dest`; a file no
    longer used is removed)."""
    art, game, dest = Path(art), Path(game), Path(dest)
    listing = read_listing(art)
    extra_sources = extra_sources or {}
    for key in derived or {}:   # the patcher's own names, checked as the listing's are before anything is written
        try:
            plain_name(key.replace("/", "__") + ".png")
        except ValueError as error:
            raise ValueError(f"derived picture {key!r}: {error}") from None
    if dest.is_dir():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    k = int(listing["scale"])
    installed = {}     # listing key -> (entry, its 1x source)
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
            shutil.copyfile(art / bc3_name(e), _inside(dest, file))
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
                    whole.save(_inside(dest, file))
                gpu += e["texture_w"] * e["texture_h"] * 4
        elif (art / e["file"]).is_file() and _sha256(art / e["file"]) == e["png_sha256"]:
            file = e["file"]
            tiles = write_tile_files(art / file, e, dest, file, int(listing["scale"])) if needs_tile_files(e) else []
            if not tiles:
                shutil.copyfile(art / file, _inside(dest, file))
            gpu += e["texture_w"] * e["texture_h"] * 4
        else:
            damaged.append(f"{art / e['file']}: missing or damaged (png_sha256 does not match the listing)")
        if file is None:
            skipped.append(key)
            continue
        names.add(name)
        used += 1
        installed[key] = (e, source)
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
    derived_used, derived_made, kept = 0, [], set()
    for key, (base_key, changed) in sorted((derived or {}).items()):
        name = key.rsplit("/", 1)[-1].lower()
        changed = Path(changed)
        if base_key not in installed or name in names or not changed.is_file() or cache is None:
            skipped.append(key)
            continue
        e, base_source = installed[base_key]
        if e["kind"] not in ("grid", "whole") or uses_bc3(e):
            skipped.append(key)
            continue
        made_file = _derived_hd(art, e, base_source, changed, Path(cache), k, derived_made)
        if made_file is None:
            skipped.append(key)
            continue
        kept.add(made_file.name)
        file = key.replace("/", "__") + ".png"
        tiles = write_tile_files(made_file, e, dest, file, k) if needs_tile_files(e) else []
        if not tiles:
            shutil.copyfile(made_file, _inside(dest, file))
        names.add(name)
        derived_used += 1
        gpu += e["texture_w"] * e["texture_h"] * 4
        lines.append("\t".join(str(v) for v in (
            "P", name, "*" if tiles else file, KINDS[e["kind"]], e["logical_w"], e["logical_h"], e["texture_w"],
            e["texture_h"], e.get("cell_w", e["logical_w"]), e.get("cell_h", e["logical_h"]), e.get("cols", 1),
            e.get("rows", 1), e.get("gutter", 0), f"{fnv1a32(changed.read_bytes()):08X}")))
        for i, j, x0, y0, x1, y1, tile in tiles:
            lines.append("\t".join(str(v) for v in ("T", i, j, x0, y0, x1, y1, tile)))
    if cache is not None and Path(cache).is_dir():
        for old in Path(cache).glob("*.png"):
            if old.name not in kept:
                old.unlink()
    shutil.copyfile(art / "listing.json", _inside(dest, "listing.json"))
    _inside(dest, "index.txt").write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    return {"scale": k, "pictures": used, "left_out": skipped, "damaged": damaged,
            "derived": derived_used, "derived_made": len(derived_made), "gpu_mb_all_resident": round(gpu / 2**20, 1)}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "bc3":
        print(json.dumps(make_bc3(Path(sys.argv[2]))))
    elif len(sys.argv) == 5 and sys.argv[1] == "install":
        print(json.dumps(install(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))))
    else:
        raise SystemExit(__doc__)
