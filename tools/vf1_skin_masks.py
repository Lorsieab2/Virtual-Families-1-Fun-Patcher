#!/usr/bin/env python3
"""Skin Tones for Virtual Families 1: the shape-only mask pictures the patcher ships, and the C header that ties each
one to the game sheet it was made from.

    vf1_skin_masks.py --workbench "<Skin Tones Workbench>\\VF1" --images "<vanilla game>\\Images" [--soft] [--write]

A mask holds NO game pixel: it is an 8-bit greyscale PNG (since 2026-12-13; 1-bit black and white before), 255 where
the sheet of people has bare skin (the workbench's "layers\\<sheet>\\Skin mask.png", solid where it is skin), MASK_OUTLINE
(254) on the skin's see-through outline (below) and 0 everywhere else; vf1skin.dll and patcher/vf1_skin_art.py still
read a 1-bit mask, by its bit depth. The held baby is the only
part of carrying.png that is toned: its mask is cell 3 only, and this tool refuses a workbench mask with skin anywhere
else on that sheet.

--soft keeps a hand-cut mask's soft edges (feathered cuts, like the Virtual Villagers patcher's): the mask's alpha
becomes the mask's value (0 not skin .. 255 wholly skin; 255 where it is the art's own alpha or more, which is the
same share, and 253 for 254) wherever it has a part-painted pixel, and vf1skin.dll gives such a pixel that share of
the tone over the game's own colour (patcher/vf1_skin_art.py share()). Without it (the shipped masks, the owner,
2026-11-30) every pixel of alpha 128 or more is skin, the rest not.

Last, the head sheets follow the automatic rules of tools/skin_mask_rules.py (the Virtual Villagers patcher's, the
owner 2026-12-03): eye whites are never skin, and an old head's mask follows its young head's. They only remove skin,
and are deterministic, so the check below still compares a fresh run byte for byte.

Last of all, on every sheet, the skin's see-through outline is skin (outline_skin; the owner, 2026-12-13: every
light skin pixel gets toned, except eyes, brows, lips and hair). The workbench's mask carries the art's own alpha, so
the cut at 128 left out the faint (alpha 1..254) skin-coloured edge pixels round every arm, leg, hand and face: light
dots on a dark tone. An edge pixel that touches the skin, is on the skin's hue, no darker than its darkest shading,
and nearer to the skin's colours round it than to the cloth's, hair's, eyes' or lips' is added as MASK_OUTLINE: toned
wholly (the art draws it part see-through, so its share is 255) but never counted in a person's colour (vf1skin.dll's
Counted, vf1_skin_art.Band.counted), so the rest of the skin keeps its colour exactly (the VF main PC, 2026-12-13).
It only adds skin, and is deterministic too.

The header (native/vf1skin/skin_masks.h) gives vf1skin.dll, for each sheet: the game's image id and which of its files
(heads and big heads are grids of two files), the sheet's width and height, and the size and FNV-1a 64 of the vanilla
sheet file the mask was made from. The DLL uses a mask only when the player's sheet file is that very file (same size,
same FNV-1a 64) and the mask picture is that sheet's size; otherwise people are drawn with the game's own skin on that
sheet. SkinMasks/masks.json records the same with each file's SHA-256, for the Transparency Log and the tests.

Without --write it only checks that the committed files are what a fresh run would write.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
OUT = ROOT / "patcher" / "payload" / "SkinMasks"
HEADER = ROOT / "native" / "vf1skin" / "skin_masks.h"
GAME_TITLE = "VF1"

# (sheet file, the game's image id (theGraphicsManager's table 0x4F2D00), which file of a grid of two, rows)
SHEETS = (
    ("female_heads00.png", 0x9C, 0, 50), ("female_heads10.png", 0x9C, 1, 50),
    ("female_bodies00.png", 0x9D, 0, 50), ("female_actions00.png", 0x9E, 0, 50), ("female_sit00.png", 0x9F, 0, 50),
    ("male_heads00.png", 0xA0, 0, 50), ("male_heads10.png", 0xA0, 1, 50),
    ("male_bodies00.png", 0xA1, 0, 50), ("male_actions00.png", 0xA2, 0, 50), ("male_sit00.png", 0xA3, 0, 50),
    ("bigheads00.png", 0x04, 0, 50), ("bigheads10.png", 0x04, 1, 50),
    ("highrez_bodies_final2.png", 0x05, 0, 50),
    ("carrying.png", 0x68, 0, 6),
)
CARRYING = "carrying.png"
CARRYING_COLUMNS = 13
BABY_CELL = 3                 # carried-items draw 0x48A100: cell 3 is the held baby (pushes 3 at 0x48A159)
# THE SKIN'S SEE-THROUGH OUTLINE (outline_skin; the owner, 2026-12-13: every light skin pixel gets toned, except eyes,
# brows, lips and hair)
MASK_OUTLINE = 254            # the outline's mask value: toned, never counted (vf1_skin_art.MASK_OUTLINE)
OUTLINE_REACH = 3             # the colours an outline pixel is weighed against: opaque pixels this near, in its cell
OUTLINE_OPAQUE = 128          # ... an art alpha of this or more (an outline pixel's own colour is too faint to count)
OUTLINE_HUE = 40.0            # it is on the skin's hue: this near (OKLab degrees) the cell's opaque skin's median hue
OUTLINE_MIN_C = 0.02          # ... with at least this chroma (a hueless grey outline has no hue to match)
OUTLINE_DARKER = 0.05         # ... and no darker than the cell's opaque skin's 2nd percentile less this (the recolour's
OUTLINE_LOW_PCT = 2           # reach, so the dark drawn outline stays as it is and the reach barely moves)
OUTLINE_MIN_SKIN = 10         # a cell with fewer opaque skin pixels than this has no skin to weigh an outline by
OUTLINE_WHITE_L, OUTLINE_WHITE_C = 0.80, 0.05     # heads: a near-white pixel (an eye's white or its rim) never
OUTLINE_LIP_HUES, OUTLINE_LIP_C = (330.0, 49.0), 0.06   # heads: a red to pink one (the lips) never
OUTLINE_BROW_DARK = 0.25      # heads: one this much darker than the cell's skin middle (a brow or lash) never
OUTLINE_EYE_NEAR = 2          # heads: never an eye white (eye_whites), nor one this near a pixel the outline would
                              # make eye_whites find (the outline's skin round an eye changes what it reads as the eye)


def fnv1a64(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def png_size(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise SystemExit("not a PNG")
    return struct.unpack(">II", data[16:24])


def mask_png(rows: list[bytes], width: int, depth: int = 1) -> bytes:
    """A 1-bit (white = skin) or 8-bit (0..255, a soft-edged mask) greyscale PNG, no interlace, filter 0 on every
    row."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + r for r in rows)
    ihdr = struct.pack(">IIBBBBB", width, len(rows), depth, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def read_mask_bits(data: bytes) -> tuple[int, int, list[bytes]]:
    """(width, height, packed rows) of a mask this tool wrote (for the tests and the check)."""
    w, h = png_size(data)
    if data[24:29] != bytes([1, 0, 0, 0, 0]):
        raise SystemExit("not a 1-bit greyscale non-interlaced PNG")
    pos, idat = 8, b""
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        if kind == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = (w + 7) // 8
    rows = []
    prev = bytes(stride)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f != 0:
            raise SystemExit("this tool writes filter 0 only")
        rows.append(bytes(line))
        prev = line
    del prev
    return w, h, rows


def read_mask_values(data: bytes) -> tuple[int, int, list[bytes]]:
    """(width, height, rows of one byte a pixel, 0..255) of a 1-bit or 8-bit mask this tool wrote."""
    w, h = png_size(data)
    if data[24] == 1:
        w, h, rows = read_mask_bits(data)
        return w, h, [bytes(255 if r[x >> 3] >> (7 - (x & 7)) & 1 else 0 for x in range(w)) for r in rows]
    if data[24:29] != bytes([8, 0, 0, 0, 0]):
        raise SystemExit("not a 1-bit or 8-bit greyscale non-interlaced PNG")
    pos, idat = 8, b""
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        if data[pos + 4:pos + 8] == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    if any(raw[y * (w + 1)] for y in range(h)):
        raise SystemExit("this tool writes filter 0 only")
    return w, h, [bytes(raw[y * (w + 1) + 1:(y + 1) * (w + 1)]) for y in range(h)]


def outline_candidates(art, skin, cell_w: int, cell_h: int, head: bool, allowed=None):
    """The see-through outline pixels of the skin that are skin-coloured but not yet skin (bool, the sheet's shape):
    `art` the sheet (RGBA uint8), `skin` its mask (bool), cells cell_w x cell_h, `head` a head sheet, `allowed`
    (bool or None) where a pixel may be one at all.

    Such a pixel is part see-through on the art (alpha 1..254: the anti-aliased edge of a limb, a face or a hand),
    not skin, and touches the skin (8-connected) in its cell.  Its colour is the skin's: on the hue of the cell's
    opaque skin (within OUTLINE_HUE, at least OUTLINE_MIN_C chroma), no darker than that skin's own darkest shading
    (its OUTLINE_LOW_PCT percentile) less OUTLINE_DARKER, and nearer (OKLab) to the colour of an opaque skin pixel
    within OUTLINE_REACH than to that of any other opaque pixel there (cloth, hair, an eye, the lips: the edge where
    the skin meets them is theirs).  On a head sheet an eye's near-white, the lips' red and a brow's dark are never
    one, and neither is a pixel that would make skin_masks_from_descriptions.eye_whites() find an eye white it does
    not find on the skin alone, nor one within OUTLINE_EYE_NEAR of such a white (_off_the_eyes): eyes are never
    toned.  The tests count these on the shipped masks (none may be left)."""
    import numpy as np
    import skin_mask_rules as R
    alpha = art[..., 3]
    h, w = skin.shape
    see = (alpha > 0) & (alpha < 255) & ~skin
    if allowed is not None:
        see &= allowed
    cy, cx = np.arange(h) // cell_h, np.arange(w) // cell_w
    near = np.zeros_like(skin)                                   # touches the skin in its own cell
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy or dx:
                near |= _shifted(skin, dy, dx) & _same_cell(cy, cx, dy, dx)
    cand = see & near
    if not cand.any():
        return cand
    lab = R.to_oklab(art[..., :3])
    L = lab[..., 0]
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    solid = skin & (alpha >= OUTLINE_OPAQUE)
    other = ~skin & (alpha >= OUTLINE_OPAQUE)
    ok = np.zeros_like(cand)
    for r, c in sorted({(int(y) // cell_h, int(x) // cell_w) for y, x in zip(*np.nonzero(cand))}):
        ys, xs = slice(r * cell_h, (r + 1) * cell_h), slice(c * cell_w, (c + 1) * cell_w)
        s = solid[ys, xs]
        if s.sum() < OUTLINE_MIN_SKIN:
            continue
        hmed = float(np.median(hue[ys, xs][s]))
        low = float(np.percentile(L[ys, xs][s], OUTLINE_LOW_PCT))
        off = np.abs(hue[ys, xs] - hmed)
        gate = (np.minimum(off, 360 - off) <= OUTLINE_HUE) & (chroma[ys, xs] >= OUTLINE_MIN_C)
        gate &= L[ys, xs] >= low - OUTLINE_DARKER
        if head:
            hc, Lc = hue[ys, xs], L[ys, xs]
            gate &= ~((Lc >= OUTLINE_WHITE_L) & (chroma[ys, xs] < OUTLINE_WHITE_C))
            gate &= ~(((hc >= OUTLINE_LIP_HUES[0]) | (hc <= OUTLINE_LIP_HUES[1])) & (chroma[ys, xs] >= OUTLINE_LIP_C))
            gate &= Lc >= float(np.median(L[ys, xs][s])) - OUTLINE_BROW_DARK
        ok[ys, xs] = gate
    cand &= ok
    ys, xs = np.nonzero(cand)
    to_skin = np.full(len(ys), np.inf)
    to_other = np.full(len(ys), np.inf)
    for dy in range(-OUTLINE_REACH, OUTLINE_REACH + 1):
        for dx in range(-OUTLINE_REACH, OUTLINE_REACH + 1):
            if not (dy or dx):
                continue                                         # (its own colour is the one weighed)
            yy, xx = ys + dy, xs + dx
            inside = (yy >= 0) & (yy < h) & (xx >= 0) & (xx < w)
            yy, xx = np.where(inside, yy, 0), np.where(inside, xx, 0)
            inside &= (cy[yy] == cy[ys]) & (cx[xx] == cx[xs])
            d = np.linalg.norm(lab[yy, xx] - lab[ys, xs], axis=-1)
            to_skin = np.where(inside & solid[yy, xx], np.minimum(to_skin, d), to_skin)
            to_other = np.where(inside & other[yy, xx], np.minimum(to_other, d), to_other)
    out = np.zeros_like(cand)
    out[ys, xs] = to_skin < to_other
    if head and out.any():
        out = _off_the_eyes(art, skin, out, cell_w, cell_h)
    return out


def _off_the_eyes(art, skin, cand, cell_w: int, cell_h: int):
    """`cand` without the pixels that would make eye_whites() find, in their head cell, an eye white it does not
    find on `skin` alone (the pixel itself, or skin by an eye the added outline makes it read differently), nor any
    within OUTLINE_EYE_NEAR of one; again until adding what is left finds none."""
    import numpy as np
    import skin_masks_from_descriptions as D
    cand = cand.copy()
    for r, c in sorted({(int(y) // cell_h, int(x) // cell_w) for y, x in zip(*np.nonzero(cand))}):
        ys, xs = slice(r * cell_h, (r + 1) * cell_h), slice(c * cell_w, (c + 1) * cell_w)
        a, s, more = art[ys, xs], skin[ys, xs], cand[ys, xs].copy()
        before = D.eye_whites(a, s) & s
        while more.any():
            m = s | more
            new = D.eye_whites(a, m) & m & ~before
            if not new.any():
                break
            near = new.copy()
            for _ in range(OUTLINE_EYE_NEAR):
                grown = near.copy()
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        grown |= _shifted(near, dy, dx)
                near = grown
            drop = near & more
            more &= ~(drop if drop.any() else more)
        cand[ys, xs] = more
    return cand


def _shifted(m, dy: int, dx: int):
    """out[y, x] = m[y + dy, x + dx], one step at most each way (False from outside the picture)."""
    import numpy as np
    h, w = m.shape
    return np.pad(m, 1)[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]


def _same_cell(cy, cx, dy: int, dx: int):
    """[y, x]: (y + dy, x + dx), one step at most each way, is in the picture and in the same cell as (y, x)."""
    import numpy as np
    row = np.pad(cy, 1, constant_values=-1)[1 + dy:1 + dy + len(cy)] == cy
    col = np.pad(cx, 1, constant_values=-1)[1 + dx:1 + dx + len(cx)] == cx
    return row[:, None] & col[None, :]


def outline_layout(name: str, width: int, height: int):
    """(cell width, cell height, a head sheet?, where an outline pixel may be: None for anywhere) of sheet `name`
    (its file name, one of SHEETS) for outline_skin(): carrying.png's only skin is the held baby (cell 3)."""
    import numpy as np
    import skin_mask_rules as R
    import skin_masks_from_descriptions as D
    stem, rows = name[:-4], {s[0]: s[3] for s in SHEETS}[name]
    cell_w, cell_h = width // D.LAYOUT[stem][0], height // rows
    allowed = None
    if name == CARRYING:
        allowed = np.zeros((height, width), bool)
        allowed[0:cell_h, BABY_CELL * cell_w:(BABY_CELL + 1) * cell_w] = True
    return cell_w, cell_h, stem in R.HEAD_SHEETS, allowed


def outline_skin(art, skin, cell_w: int, cell_h: int, head: bool, allowed=None):
    """THE SKIN'S SEE-THROUGH OUTLINE (the owner, 2026-12-13: every light skin pixel gets toned, except eyes, brows,
    lips and hair): the skin (bool) with every outline_candidates() pixel added, again and again until none is left,
    so the outline is skin as far as it keeps the skin's colour.  The workbench's mask carries the art's own alpha,
    so the 1-bit cut (alpha 128 or more) left the faint skin-coloured edge pixels of every limb and face untoned:
    light dots round the skin on a dark tone."""
    skin = skin.copy()
    while True:
        more = outline_candidates(art, skin, cell_w, cell_h, head, allowed)
        if not more.any():
            return skin
        skin |= more


def build(workbench: Path, images: Path, soft: bool = False) -> dict[str, bytes]:
    import numpy as np
    from PIL import Image
    import skin_mask_rules as R
    Image.MAX_IMAGE_PIXELS = None
    files: dict[str, bytes] = {}
    table = []
    alphas, arts = {}, {}
    for name, _image, _part, _rows in SHEETS:
        sw, sh = png_size((images / name).read_bytes())
        mask = np.array(Image.open(workbench / "layers" / name[:-4] / "Skin mask.png").convert("RGBA"))
        if mask.shape[:2] != (sh, sw):
            raise SystemExit(f"{name}: the workbench mask is {mask.shape[1]} x {mask.shape[0]}, the sheet {sw} x {sh}")
        alphas[name[:-4]] = mask[..., 3].copy() if soft else np.where(mask[..., 3] >= 128, 255, 0).astype(np.uint8)
        if name[:-4] in R.HEAD_SHEETS:
            arts[name[:-4]] = np.array(Image.open(images / name).convert("RGBA"))
    # the owner's reviewed light forehead pixels (2026-12-10, skin_masks_from_descriptions.FOREHEAD_LIGHT) are skin
    # where the workbench has them, and the rules never see them: the rules' eye-white test reads a light hairline
    # pixel beside dark hair as an eye white, the old-head rule keeps only the face's own colors, and a listed pixel
    # in the old-head rule's face colors would let it grow further than it did before the list
    # so are the reviewed face light spots (2026-12-11, tools/skin_face_spots.py)
    import skin_masks_from_descriptions as D
    import skin_face_spots as FS
    listed = {stem: (D.forehead_sheet("VF1", stem, alphas[stem].shape) | FS.sheet("VF1", stem, alphas[stem].shape))
              & (alphas[stem] > 0) for stem in arts}
    painted = {stem: alphas[stem].copy() for stem in arts}
    for stem in arts:
        alphas[stem][listed[stem]] = 0
    alphas = R.apply_rules(arts, alphas)        # eye whites and old heads (tools/skin_mask_rules.py): only removes
    for stem in arts:
        alphas[stem] = np.where(listed[stem], painted[stem], alphas[stem]).astype(np.uint8)
    # BOTH EYES ALIKE, last of all (the owner, 2026-12-10: "fix this guy's eyes. the right one should be like the left.
    # same for all heads"): the reviewed list (skin_masks_from_descriptions.EYES_REVIEWED) tones each light bridge
    # pixel between the whites and puts back each chipped stock eye-white pixel, on the masks as the rules leave them
    untoned = {}
    for stem in arts:
        tone, untone = D.eyes_sheet(stem, alphas[stem].shape)
        alphas[stem][tone & (arts[stem][..., 3] > 0)] = 255
        alphas[stem][untone] = 0
        untoned[stem] = untone
    for name, image, part, rows in SHEETS:
        sheet_bytes = (images / name).read_bytes()
        sw, sh = png_size(sheet_bytes)
        stem = name[:-4]
        values = alphas[stem]
        skin = values > 0
        if name == CARRYING:
            cell = sw // CARRYING_COLUMNS
            keep = np.zeros_like(skin)
            keep[0:sh // rows, BABY_CELL * cell:(BABY_CELL + 1) * cell] = True
            if (skin & ~keep).any():
                raise SystemExit("carrying.png: the workbench mask has skin outside the held baby (cell 3)")
        # last of all, the skin's see-through outline (outline_skin): its skin-coloured faint edge pixels are skin,
        # never a stock eye-white pixel the reviewed list put back
        cell_w, cell_h, head, allowed = outline_layout(name, sw, sh)
        if stem in untoned:
            allowed = ~untoned[stem]
        art = arts[stem] if stem in arts else np.array(Image.open(images / name).convert("RGBA"))
        outline = outline_skin(art, skin, cell_w, cell_h, head, allowed) & ~skin
        values = mask_values(values, art[..., 3], outline)
        del art
        skin |= outline
        part_skin = int(((values > 0) & (values < MASK_OUTLINE)).sum())
        png = mask_png([bytes(r) for r in values], sw, 8)           # one byte a pixel
        files[name] = png
        entry = {"sheet": name, "image": image, "part": part, "width": sw, "height": sh, "rows": rows,
                 "sheet_size": len(sheet_bytes), "sheet_fnv1a64": f"{fnv1a64(sheet_bytes):016x}",
                 "sheet_sha256": hashlib.sha256(sheet_bytes).hexdigest(),
                 "mask_sha256": hashlib.sha256(png).hexdigest(), "skin_pixels": int(skin.sum()),
                 "outline_pixels": int(outline.sum())}
        if part_skin:
            entry["part_skin_pixels"] = part_skin
        table.append(entry)
    files["masks.json"] = (json.dumps({"game": GAME_TITLE, "masks": table}, indent=1) + "\n").encode()
    files["skin_masks.h"] = render_header(table).encode()
    return files


def mask_values(values, art_alpha, outline):
    """A shipped mask's values (numpy uint8) from the workbench's (0..255), the art's own alpha and the outline (bool,
    never painted): 255 where the value is at least the art's alpha (the same share of the tone), the value where it is
    less (a part share; 254 becomes 253), MASK_OUTLINE on the outline, 0 elsewhere."""
    import numpy as np
    out = np.where(values >= art_alpha, 255, values).astype(np.uint8)
    out[values == 0] = 0
    out[out == MASK_OUTLINE] = MASK_OUTLINE - 1
    out[outline & (values == 0)] = MASK_OUTLINE
    return out


def render_header(table) -> str:
    out = ["// GENERATED by tools/vf1_skin_masks.py from the Skin Tones workbench's masks and the vanilla Images. Do not",
           "// edit. Each sheet of people the DLL may tone: the game's image id, which file of a grid of two, the",
           "// sheet's size and rows, and the size and FNV-1a 64 of the vanilla file its mask was made from.",
           "#pragma once", "",
           "struct SkinSheetInfo { unsigned image, part; const wchar_t *file; int width, height, rows;",
           "                       unsigned fileSize; unsigned long long fileHash; };",
           f"enum {{ SKIN_SHEET_COUNT = {len(table)}, SKIN_BABY_CELL = {BABY_CELL}, SKIN_CARRYING_COLUMNS = "
           f"{CARRYING_COLUMNS} }};",
           "static const SkinSheetInfo SkinSheetInfos[SKIN_SHEET_COUNT] = {"]
    for t in table:
        out.append(f'    {{ 0x{t["image"]:X}u, {t["part"]}u, L"{t["sheet"]}", {t["width"]}, {t["height"]}, {t["rows"]}, '
                   f'{t["sheet_size"]}u, 0x{t["sheet_fnv1a64"].upper()}ull }},')
    out.append("};")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workbench", required=True, type=Path)
    ap.add_argument("--images", required=True, type=Path)
    ap.add_argument("--soft", action="store_true", help="keep a hand-cut mask's soft edges (an 8-bit mask)")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    files = build(args.workbench, args.images, args.soft)
    targets = {name: (HEADER if name == "skin_masks.h" else OUT / name) for name in files}
    if args.write:
        OUT.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            targets[name].write_bytes(data)
        print(f"wrote {len(files)} files")
        return 0
    stale = [str(p) for name, p in targets.items() if not p.is_file() or p.read_bytes() != files[name]]
    if stale:
        print("differs from a fresh run: " + ", ".join(stale))
        return 1
    print("the committed masks are a fresh run's")
    return 0


if __name__ == "__main__":
    sys.exit(main())
