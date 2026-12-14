#!/usr/bin/env python3
r"""Skin Tones (VF1 and VF2, the same file in both patchers): what the skin tools ported from the Virtual Villagers
patcher (VV scripts/skin_*.py) need to know about a Virtual Families game, in one place.

The VV tools read and write VV's marks (assets/skin_tones/owner_edits/<game>/<sheet>/mask.png and ten skin_NN.png
tone layers, pinned by manifest.json).  A Virtual Families patcher ships ONE mask a sheet and no tone layers (every
tone is made from the mask at draw time): VF1 patcher/payload/SkinMasks/<sheet>.png, VF2
patcher_assets/skin_masks/<sheet>.png (and Holiday/<outfit>.png), pinned by masks.json.  A mask is a 1-bit greyscale
PNG (white = skin; the masks shipped before 2026-12-13) or an 8-bit greyscale one (0 not skin .. 255 wholly skin, 254
the skin's see-through outline: toned, never counted).  So here:

  * a sheet's "mark" is its shipped mask (read_mask: 0..255 a pixel);
  * writing a mark (write_mask) writes that one picture exactly as the patcher's own mask tools do (8-bit grey;
    filter 0, zlib level 9) and pins it again in masks.json (mask_sha256,
    skin_pixels, VF1 part_skin_pixels), as VV's write_manifest pins its marks;  VF2's two GUI copies of masks.json
    (src/vf2_skin_masks.json, work/vf2_skin_masks.json) follow when the shipped folder is written;
  * "part shares" (VV: a tone layer with less alpha than the sprite) are a soft mask's part-skin pixels (1..254);
  * the recolor is the patcher's own (VF1 patcher/vf1_skin_art.py, VF2 src/vf2_skin_art.py: Band), one row of
    cells at a time, each person shaded once for all their frames, exactly as the DLL draws them.

Sheets (the masks.json "masks" entries; columns from the art module's COLUMNS): heads00/10 (12 views, 56 x 56),
bigheads00/10 (6 views: the man 0-2, the woman 3-5, 99 x 94), bodies00 (32 frames), actions00 (15), sit00 (9),
highrez_bodies_final2 (the Details bodies: man, woman) and carrying.png (only the held baby, cell 3 of row 0).  VF2's
Holiday outfits (holiday_sheets) are a strip of 56 frames of 91 x 91 (bodies 0-31, actions 32-46, sitting 47-55)
and a 164 x 164 portrait, each frame toned on its own; their art is the patcher's own
(patcher_assets/inherited_runtime_images).

Game art is never written and never committed: every tool takes the vanilla game's Images folder (--images).
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

HERE = Path(__file__).resolve().parent


def _root() -> Path:
    for p in [HERE, *HERE.parents]:
        if (p / "patcher" / "vf1_skin_art.py").is_file() or (p / "src" / "vf2_skin_art.py").is_file():
            return p
    raise SystemExit("skin_vf_marks.py: not inside a Virtual Families patcher")


ROOT = _root()
if (ROOT / "patcher" / "vf1_skin_art.py").is_file():
    GAME, TITLE = "vf1", "VF1"
    sys.path.insert(0, str(ROOT / "patcher"))
    import vf1_skin_art as ART  # noqa: E402
    SHIPPED = ROOT / "patcher" / "payload" / "SkinMasks"
    GUI_COPIES: tuple = ()
else:
    GAME, TITLE = "vf2", "VF2"
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as ART  # noqa: E402
    SHIPPED = ROOT / "patcher_assets" / "skin_masks"
    GUI_COPIES = (ROOT / "src" / "vf2_skin_masks.json", ROOT / "work" / "vf2_skin_masks.json")
HOLIDAY_ART = ROOT / "patcher_assets" / "inherited_runtime_images"
DESCRIPTIONS = ROOT / "docs" / "skin-tones" / "outfit-and-head-descriptions.md"

TONES = 10
TONE_NAMES = tuple(t[0] for t in ART.TONE_TABLE)          # Porcelain .. Ebony
PORCELAIN, EBONY = 1, TONES
BIG_WOMAN = 3            # bigheads: frames 0-2 are the row's man, 3-5 its woman
BABY_CELL = 3            # carrying.png: only cell 3 of row 0 (the held baby) is toned

IMAGES: Path = Path()    # the vanilla game's Images folder (set by each tool from --images)
MARKS: Path = SHIPPED    # the masks folder read and written (--marks)
N8 = np.ones((3, 3), bool)


# ---- sheets -----------------------------------------------------------------------------------------------------

def kind_of(stem: str) -> str:
    if stem == "carrying":
        return "baby"
    if "heads" in stem:
        return "heads"
    return "bodies"


def _info(marks: Path | None = None) -> dict:
    return json.loads(((marks or MARKS) / "masks.json").read_text(encoding="utf-8"))


def sheets_of(marks: Path | None = None) -> list[dict]:
    """Every stock sheet with a shipped mask, as VV's art.sheets_of gives them: name, stem, kind ("heads", "bodies",
    "baby"), cell (width, height), cols, rows, people (side by side in a row), big (bigheads)."""
    out = []
    for e in _info(marks)["masks"]:
        name = e["sheet"]
        stem = name[:-4]
        cols = ART.COLUMNS[name.lower()] if name.lower() in ART.COLUMNS else ART.COLUMNS[name]
        out.append({"name": name, "stem": stem, "kind": kind_of(stem), "cols": cols, "rows": e["rows"],
                    "cell": (e["width"] // cols, e["height"] // e["rows"]),
                    "people": ART.PEOPLE_ACROSS.get(name.lower(), ART.PEOPLE_ACROSS.get(name, 1)),
                    "big": stem.startswith("bigheads"), "width": e["width"], "height": e["height"]})
    return out


def spec_named(name: str, marks: Path | None = None) -> dict:
    name = name if name.endswith(".png") else f"{name}.png"
    for s in sheets_of(marks) + holiday_sheets(marks):
        if s["name"] == name:
            return s
    raise KeyError(name)


def holiday_sheets(marks: Path | None = None) -> list[dict]:
    """VF2's Holiday outfits as sheets: "Holiday/<Sex>_Body_5N" (a strip of 56 frames) and its portrait.  [] on VF1."""
    info = _info(marks)
    out = []
    for e in info.get("holiday_masks", []):
        stem = e["mask"][:-4]
        frames = e["what"] == "frames"
        size = e["height"]
        out.append({"name": e["mask"], "stem": stem, "kind": "bodies", "holiday": True,
                    "cols": e["width"] // size if frames else 1, "rows": 1, "cell": (size, size),
                    "people": e["width"] // size if frames else 1, "big": False,
                    "width": e["width"], "height": e["height"], "sex": e["sex"], "body": e["body"],
                    "what": e["what"]})
    return out


def all_sheets(marks: Path | None = None) -> list[dict]:
    """sheets_of and, on VF2, every Holiday outfit whose art is found (holiday_available)."""
    return sheets_of(marks) + [s for s in holiday_sheets(marks) if holiday_available(s["stem"])]

_STOCK: dict = {}


def stock(stem: str) -> np.ndarray:
    """The game's own sheet (RGBA, uint8) from IMAGES; a VF2 Holiday outfit's strip or portrait from the patcher's
    own art, frames laid side by side where its mask has them."""
    key = (str(IMAGES), stem)
    if key not in _STOCK:
        if stem.startswith("Holiday/"):
            _STOCK[key] = _holiday_art(stem)
        else:
            _STOCK[key] = np.array(Image.open(IMAGES / f"{stem}.png").convert("RGBA"))
    return _STOCK[key]


def _holiday_files(stem: str) -> list:
    """[(file under Images, its pinned SHA-256)] of a Holiday sheet's pictures (masks.json holiday_frames or
    holiday_portraits)."""
    info = _info()
    spec = spec_named(f"{stem}.png")
    if spec["what"] == "portrait":
        want = f"VillagerDetailBodies/{spec['sex']}/Body_{spec['body']}/"
        pool = info.get("holiday_portraits", [])
    else:
        want = f"VillagerBodies/{spec['sex']}/Body_{spec['body']}/"
        pool = info.get("holiday_frames", [])
    return [(e["file"], e["sha256"]) for e in pool if e["file"].startswith(want)]


def holiday_source(relative: str, sha256: str) -> Path | None:
    """The picture `relative` (under Images) as the patcher pinned it: from a patched game's IMAGES, else the
    patcher's own copy; None when neither is that very file."""
    for base in (IMAGES, HOLIDAY_ART):
        path = base / relative
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
            return path
    return None


def holiday_available(stem: str) -> bool:
    files = _holiday_files(stem)
    return bool(files) and all(holiday_source(f, s) is not None for f, s in files)


def _holiday_art(stem: str) -> np.ndarray:
    spec = spec_named(f"{stem}.png")
    size = spec["height"]
    files = _holiday_files(stem)
    if spec["what"] == "portrait":
        return np.array(Image.open(holiday_source(*files[0])).convert("RGBA"))
    out = np.zeros((size, spec["width"], 4), np.uint8)
    for relative, sha in files:
        parts = relative.split("/")
        n = ART.HOLIDAY_ROLE_FIRST[parts[3].lower()] + int(parts[4][5:7])
        pic = np.array(Image.open(holiday_source(relative, sha)).convert("RGBA"))
        out[:pic.shape[0], n * size:n * size + pic.shape[1]] = pic[:size, :size]
    return out


# ---- the marks (the shipped masks) -----------------------------------------------------------------------------

def read_mask(stem: str, marks: Path | None = None) -> np.ndarray:
    """A shipped mask as 0..255 a pixel (1-bit masks: 0 or 255)."""
    w, h, rows = ART.read_mask(((marks or MARKS) / f"{stem}.png").read_bytes())
    data = b"".join(rows) if isinstance(rows, list) else bytes(rows)
    return np.frombuffer(data, np.uint8).reshape(h, w).copy()


def mask_png(values: np.ndarray) -> bytes:
    """The patcher's own mask picture of `values` (0..255): 8-bit grey (since 2026-12-13; 254 is the skin's outline),
    no interlace, filter 0 on every row, zlib level 9 (VF1 tools/vf1_skin_masks.py, VF2
    runtime/tools/vf2_skin_masks_from_workbench.py)."""
    values = np.asarray(values, np.uint8)
    h, w = values.shape
    rows, depth = [bytes(r) for r in values], 8

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + r for r in rows)
    ihdr = struct.pack(">IIBBBBB", w, h, depth, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def write_mask(stem: str, values: np.ndarray, marks: Path | None = None) -> bytes:
    """Write one mask and pin it again in masks.json (and VF2's GUI copies, for the shipped folder).  Returns the
    PNG.  The caller only writes when asked (--write)."""
    marks = marks or MARKS
    png = mask_png(values)
    (marks / f"{stem}.png").write_bytes(png)
    info = _info(marks)
    entry = next(e for e in info["masks"] + info.get("holiday_masks", [])
                 if e.get("sheet", e.get("mask")) == f"{stem}.png")
    entry["mask_sha256"] = hashlib.sha256(png).hexdigest()
    entry["skin_pixels"] = int((np.asarray(values) > 0).sum())
    part = int(((np.asarray(values) > 0) & (np.asarray(values) < ART.MASK_OUTLINE)).sum())
    if GAME == "vf1":
        if part:
            entry["part_skin_pixels"] = part
        else:
            entry.pop("part_skin_pixels", None)
        entry["outline_pixels"] = int((np.asarray(values) == ART.MASK_OUTLINE).sum())
    text = json.dumps(info, indent=1) + "\n"
    (marks / "masks.json").write_text(text, encoding="utf-8", newline="\n")
    if marks.resolve() == SHIPPED.resolve():
        for copy in GUI_COPIES:
            copy.write_text(text, encoding="utf-8", newline="\n")
    return png


def full_marks(new: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """VV's full_marks for a VF mask: every marked pixel of the sprite is whole skin (255), nothing else."""
    return np.where(np.asarray(new, bool) & (np.asarray(alpha) > 0), 255, 0).astype(np.uint8)


def part_shares(values: np.ndarray, alpha: np.ndarray) -> int:
    """VV's part shares on a VF mask: marked pixels of the sprite whose share (share_of, the art module's
    min(255, ceil(mask * 255 / alpha))) is under whole skin, so the game's own light color shows through."""
    return int(((values > 0) & (alpha > 0) & (share_of(values, alpha) < 255)).sum())


# ---- color -----------------------------------------------------------------------------------------------------

_OK1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                 [0.0883024619, 0.2817188376, 0.6299787005]])
_OK2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                 [0.0259040371, 0.7827717662, -0.8086757660]])


def to_oklab(rgb):
    c = np.asarray(rgb, float) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return np.cbrt(lin @ _OK1.T) @ _OK2.T


def lab(a):
    return to_oklab(np.asarray(a)[..., :3].astype(np.float64))


def oklch(lc):
    return lc[..., 0], np.hypot(lc[..., 1], lc[..., 2]), np.degrees(np.arctan2(lc[..., 2], lc[..., 1]))


def share_of(alpha_mark, sprite_a):
    """A mark against the sprite's own alpha: the share of the pixel that is skin, 0..255 (the art module's share)."""
    s = np.zeros(alpha_mark.shape, np.int32)
    on = (alpha_mark > 0) & (sprite_a > 0)
    s[on] = np.minimum(255, (alpha_mark[on].astype(np.int32) * 255 + sprite_a[on] - 1) // sprite_a[on])
    return s


def dist_to(samples, cand):
    """Each candidate's OKLab distance to the nearest sample."""
    if len(samples) == 0 or len(cand) == 0:
        return np.full(len(cand), np.inf)
    out = np.empty(len(cand))
    for i in range(0, len(cand), 2048):
        d = ((cand[i:i + 2048, None, :] - samples[None, :, :]) ** 2).sum(-1)
        out[i:i + 2048] = np.sqrt(d.min(1))
    return out


def subsample(x, n=600, seed=0):
    if len(x) > n:
        return x[np.random.default_rng(seed).choice(len(x), n, replace=False)]
    return x


# ---- the recolor (the patcher's own) ---------------------------------------------------------------------------

def toned_row(band: np.ndarray, values: np.ndarray, tones, cell: int = 0, people: int = 1) -> dict:
    """{tone: RGBA copy of `band` (one row of cells) with its skin toned as the DLL tones it}; values: the row's mask
    0..255."""
    h, w = values.shape
    a = np.ascontiguousarray(band, np.uint8)
    s = share_of(values, a[..., 3].astype(np.int32)).ravel()
    idx = np.flatnonzero(s)
    data = a.tobytes()
    outline = [int(i) for i in np.flatnonzero(values.ravel() == ART.MASK_OUTLINE)]   # toned, never counted
    if GAME == "vf1":
        skin = ART.Band(data, [int(i) for i in idx], {int(i): int(s[i]) for i in idx if s[i] < 255}, w, cell, people,
                        outline=outline)
    else:
        skin = ART.Band(data, {int(i): int(s[i]) for i in idx}, w, cell, people, outline=outline)
    out = {}
    for t in tones:
        o = a.copy().reshape(-1, 4)
        for i, rgb in skin.toned(t).items():
            o[i, :3] = rgb
        out[t] = o.reshape(h, w, 4)
    return out


def toned_sheet(spec: dict, art: np.ndarray, values: np.ndarray, tones) -> dict:
    """{tone: the whole sheet toned}, row by row; carrying.png: only the held baby."""
    cw, ch = spec["cell"]
    out = {t: art.copy() for t in tones}
    for r in range(spec["rows"]):
        ys = slice(r * ch, (r + 1) * ch)
        v = values[ys].copy()
        if spec["kind"] == "baby":
            if r != 0:
                continue
            keep = np.zeros_like(v)
            keep[:, BABY_CELL * cw:(BABY_CELL + 1) * cw] = v[:, BABY_CELL * cw:(BABY_CELL + 1) * cw]
            v = keep
        if not v.any():
            continue
        done = toned_row(art[ys], v, tones, cw, spec["people"])
        for t in tones:
            out[t][ys] = done[t]
    return out


# ---- the owner's descriptions (docs/skin-tones/outfit-and-head-descriptions.md) ---------------------------------

ENTRY = re.compile(r"^-\s*(man|woman)\s+(\d+):\s*(.*)$")
SECTION = re.compile(r"^##\s+(V[VF]\d)\s+(outfits|heads)")


def read_descriptions(path=DESCRIPTIONS):
    """{(game, 'outfits'|'heads', sex, number): text}, as VV's skin_masks_from_descriptions.read_descriptions."""
    out = {}
    game = kind = None
    if not Path(path).is_file():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        s = SECTION.match(line)
        if s:
            game, kind = s.group(1).lower(), s.group(2)
            continue
        if line.startswith("## "):
            game = kind = None
            continue
        e = ENTRY.match(line.strip())
        if e and game:
            sex = "male" if e.group(1) == "man" else "female"
            out[(game, kind, sex, int(e.group(2)))] = e.group(3)
    return out


def head_sex(stem: str, col: int = 0):
    if stem.startswith("female"):
        return "female"
    if stem.startswith("male"):
        return "male"
    if stem.startswith("bigheads"):
        return "male" if col < BIG_WOMAN else "female"
    return None


def approved_skin(stem: str, row: int, col: int, shape) -> np.ndarray:
    """The pixels of one cell the owner approved as skin that the audits' eye-white and odd-hue tests can flag: the
    reviewed light forehead pixels (the owner, 2026-12-10: "fix the light pixels on the foreheads. the eye whites are
    already correct so the rest of the light pixels are skin"; skin_masks_from_descriptions.FOREHEAD_LIGHT), the
    reviewed light bridge pixels toned between the eyes (the owner, 2026-12-10: "fix this guy's eyes. the right one
    should be like the left. same for all heads"; skin_masks_from_descriptions.EYES_REVIEWED) and the reviewed face
    light spots (the owner, 2026-12-11: "Make sure all light spots are covered on the face!!!";
    skin_face_spots.FACE_SPOTS).  The audits count them as owner-approved exceptions, not as faults."""
    import skin_masks_from_descriptions as D
    import skin_face_spots as FS
    ok = D.forehead_listed(TITLE, stem, row, col, shape) | FS.listed(TITLE, stem, row, col, shape)
    if TITLE == "VF1":
        ok = ok | D.eyes_listed(stem, row, col, shape)[0]
    return ok


def only_wanted(only, stem):
    """--only names "<game>:<sheet>" (VV's form) or just "<sheet>"."""
    return only is None or f"{GAME}:{stem}" in only or stem in only
