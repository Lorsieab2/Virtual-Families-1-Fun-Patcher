"""My pictures (Picture Studio's "My pictures" tab): put a picture you made or chose in place of one of the
game's own pictures, in a modded game folder, the way the patcher's own picture settings do it (Custom Map/Game
Images): the game file is replaced in the modded copy and the file it replaced is kept, so it can be put back.

What a "slot" is
    Every picture file in the game folder's Images folder (Images\\DRM excepted): the house's map tiles, the
    furniture, the store, the screens, the people's sheets. The game loads each one by its name and cuts it into
    cells by its size (theGraphicsManager's image table 0x4F2D00, vf1_game_art.TABLE), so a picture put in a slot
    must be exactly the size of the picture there now: the tab fits yours to that size (stretched, fitted inside
    with clear edges, filled and cut, or centered at its own size), into the whole picture or one cell of it, and
    optionally drawn over the game's picture. A .jpg slot gets a JPEG file (encode_jpeg below; the game reads
    .jpg files with libjpeg, vf1_jpeg), always drawn over the game's picture, since a JPEG has no clear parts.

Where the pictures are kept (the patcher's own data)
    "My Pictures" beside the patcher (default_library()): one file per slot, at the slot's path
    ("My Pictures\\Images\\MapX0Y0.jpg"). Keeping a new picture for a slot moves the one kept before into
    "My Pictures\\Earlier\\<date and time>"; removing one moves it into "My Pictures\\Removed\\<date and time>".
    Nothing is ever deleted.

Installing into a modded game folder
    install() writes each kept picture over the slot's file and first copies the file it replaces into
    "Virtual Families 1 Patcher Files\\My Pictures\\Originals\\<slot>", with a record
    ("...\\My Pictures\\installed.json": slot -> the SHA-256 of what was written and of the original).
    put_back() moves each original back, but only where the slot still holds the picture that was written (a
    file changed since is left alone and kept on the record). A vanilla game folder (one without the
    patcher's folder) is refused: the tab only changes modded copies.

Patching keeps them
    The patcher's apply_manifest calls hold_for_patching() before it plans: each installed picture is "held"
    (the original goes into the slot, the picture's own bytes into its Originals copy, and the record says so),
    so the patcher sees exactly the files it wrote and its backup holds a complete state. after_patching() puts
    the held pictures back in once it has finished (or failed), over whatever the patch put there, which
    becomes the original (a slot whose size the patch changed is skipped and said so). A folder left held (a
    restored backup) is finished by the next patch, or by Put my pictures in this game folder.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import os
import re
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path

import vf1_long_paths as lp
import vf1_picture_image as pi
from vf1_window_text import E, T, W

PATCHER_FOLDER = "Virtual Families 1 Patcher Files"
IMAGES = "Images"
SKIPPED_FOLDERS = ("drm",)                       # Images\DRM: the store's DRM pages, not game art
LIBRARY_NAME = "My Pictures"
EARLIER = "Earlier"
REMOVED = "Removed"
RECORD_DIR = f"{PATCHER_FOLDER}/My Pictures"
ORIGINALS = f"{RECORD_DIR}/Originals"
RECORD = f"{RECORD_DIR}/installed.json"
SUFFIXES = (".png", ".jpg", ".jpeg")
JPEG_QUALITY = 95
FITS = (
    ("fit", W("my_pictures.fit_inside", "Fit inside (clear edges)")),
    ("stretch", W("my_pictures.fit_stretch", "Stretch to fill")),
    ("fill", W("my_pictures.fit_fill", "Fill and cut the edges")),
    ("centre", W("my_pictures.fit_centre", "Its own size, centered")),
)
# The groups of the slots list (besides the game's own categories): shown with T(slot.group).
MAP_TILES_GROUP = W("my_pictures.group_map_tiles", "The house's map tiles")
OTHER_GROUP = W("my_pictures.group_other", "Other pictures")
MAP_TILE = re.compile(r"^mapx\dy\d\.jpg$", re.IGNORECASE)


class MyPicturesError(Exception):
    """Something the player can read: why a picture cannot be kept, installed or put back."""


@dataclass(frozen=True)
class Slot:
    rel: str                     # "Images/MapX0Y0.jpg", with the game folder's own spelling
    width: int
    height: int
    group: str
    columns: int = 0             # the cells the game cuts it into (0: none known, the whole picture only)
    rows: int = 0

    @property
    def is_jpeg(self) -> bool:
        return self.rel.lower().endswith((".jpg", ".jpeg"))

    @property
    def name(self) -> str:
        return self.rel.split("/", 1)[1] if "/" in self.rel else self.rel

    def cells(self) -> list[tuple[int, int, int, int]]:
        """Each cell's (x, y, w, h), row by row; none when the game cuts no cells from it."""
        if self.columns <= 0 or (self.columns, max(1, self.rows)) == (1, 1):
            return []
        rows = max(1, self.rows)
        w, h = self.width // self.columns, self.height // rows
        if w <= 0 or h <= 0:
            return []
        return [(c * w, r * h, w, h) for r in range(rows) for c in range(self.columns)]


@dataclass
class Result:
    done: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)

    def text(self, done_word: str) -> str:
        lines = [T("my_pictures.result_done", "{count} picture(s) {done}.", count=len(self.done), done=done_word)]
        lines += [f"{rel}: {why}" for rel, why in self.skipped[:12]]
        if len(self.skipped) > 12:
            lines.append(T("my_pictures.result_more", "... and {count} more.", count=len(self.skipped) - 12))
        return "\n".join(lines)


# ------------------------------------------------------------------ paths

def default_library() -> Path:
    return Path(__file__).resolve().parent / LIBRARY_NAME


def slot_rel(value: str) -> str:
    """A slot's path, checked: Images/<...>.png or .jpg, no way out of the folder."""
    text = str(value or "").replace("\\", "/").strip().strip("/")
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if len(parts) < 2 or parts[0].lower() != IMAGES.lower() or any(p == ".." or ":" in p for p in parts):
        raise MyPicturesError(T("my_pictures.not_in_images", "{file} is not a picture in the game's Images "
                                "folder.", file=repr(value)))
    if not parts[-1].lower().endswith(SUFFIXES):
        raise MyPicturesError(T("my_pictures.not_png_jpg", "{file} is not a .png or .jpg picture.", file=repr(value)))
    if parts[1].lower() in SKIPPED_FOLDERS:
        raise MyPicturesError(T("my_pictures.not_game_picture", "{file} is not one of the game's pictures.",
                                file=repr(value)))
    return "/".join([IMAGES, *parts[1:]])


def key(rel: str) -> str:
    return rel.replace("\\", "/").casefold()


def _under(root: Path, rel: str) -> Path:
    return Path(root).joinpath(*rel.split("/"))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _stamp() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H-%M-%S")


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".writing")
    with open(temp, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    if path.exists():
        try:
            os.chmod(path, 0o666)
        except OSError:
            pass
    os.replace(temp, path)


def _move_aside(path: Path, folder: Path) -> Path:
    """Move `path` to `folder` keeping its name (a number added if taken); never deletes."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / path.name
    n = 2
    while target.exists():
        target = folder / f"{path.stem} ({n}){path.suffix}"
        n += 1
    shutil.move(str(path), str(target))
    return target


# ------------------------------------------------------------------ picture files

def picture_kind(data: bytes) -> str | None:
    if data[:8] == pi.PNG_MAGIC:
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    return None


def picture_size(data: bytes, tr=T) -> tuple[int, int]:
    """(width, height) from the file's header (PNG IHDR, JPEG SOFn). The error's words in the window's language
    (tr=T), or in English for the patcher's log (tr=E, _return_held)."""
    kind = picture_kind(data)
    if kind == "png":
        if len(data) < 24 or data[12:16] != b"IHDR":
            raise MyPicturesError(tr("my_pictures.png_damaged", "The PNG file is damaged."))
        return struct.unpack(">II", data[16:24])
    if kind == "jpeg":
        pos = 2
        while pos + 4 <= len(data):
            if data[pos] != 0xFF:
                pos += 1
                continue
            marker = data[pos + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
                pos += 1 if marker == 0xFF else 2
                continue
            length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
                return width, height
            pos += 2 + length
        raise MyPicturesError(tr("my_pictures.jpeg_damaged", "The JPEG file is damaged."))
    raise MyPicturesError(tr("my_pictures.png_or_jpeg", "Only PNG and JPEG pictures can be used."))


def read_picture(data: bytes) -> pi.Image:
    kind = picture_kind(data)
    try:
        if kind == "png":
            return pi.decode_png(data)
        if kind == "jpeg":
            import vf1_jpeg
            return vf1_jpeg.decode(data)
    except pi.PictureError as exc:
        raise MyPicturesError(str(exc)) from None
    raise MyPicturesError(T("my_pictures.png_or_jpeg", "Only PNG and JPEG pictures can be used."))


def read_picture_file(path) -> pi.Image:
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise MyPicturesError(T("my_pictures.not_read", "The picture could not be read: {error}", error=exc)) from None
    return read_picture(data)


def encode_for(slot_name: str, image: pi.Image) -> bytes:
    """The file for a slot: PNG for .png, JPEG (opaque) for .jpg."""
    if slot_name.lower().endswith((".jpg", ".jpeg")):
        return encode_jpeg(image)
    return pi.encode_png(image)


# ------------------------------------------------------------------ a baseline JPEG writer

_LUMA = (16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
         14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
         49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99)
_CHROMA = (17, 18, 24, 47, 99, 99, 99, 99, 18, 21, 26, 66, 99, 99, 99, 99, 24, 26, 56, 99, 99, 99, 99, 99,
           47, 66, 99, 99, 99, 99, 99, 99) + (99,) * 32
# zigzag index -> natural (row-major) index
_ZIGZAG = (0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6,
           7, 14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31,
           39, 46, 53, 60, 61, 54, 47, 55, 62, 63)
_DCT = [[(math.sqrt(0.125) if u == 0 else 0.5) * math.cos((2 * x + 1) * u * math.pi / 16) for x in range(8)]
        for u in range(8)]


def _quant(base, quality: int) -> list[int]:
    quality = max(1, min(100, int(quality)))
    scale = 5000 // quality if quality < 50 else 200 - quality * 2
    return [max(1, min(255, (q * scale + 50) // 100)) for q in base]


def _fdct(block: list[float]) -> list[float]:
    rows = []
    for y in range(8):
        r = block[y * 8:y * 8 + 8]
        rows.append([sum(c * v for c, v in zip(_DCT[u], r)) for u in range(8)])
    out = [0.0] * 64
    for u in range(8):
        column = [rows[y][u] for y in range(8)]
        for v in range(8):
            out[v * 8 + u] = sum(c * w for c, w in zip(_DCT[v], column))
    return out


def _bits_size(value: int) -> int:
    return abs(value).bit_length()


def _extra(value: int, size: int) -> int:
    return value if value >= 0 else value + (1 << size) - 1


def _optimal_table(counts: dict[int, int]) -> tuple[list[int], list[int]]:
    """(BITS[1..16], HUFFVAL) for the symbols' counts: ITU T.81 Annex K.2, as libjpeg's jpeg_gen_optimal_table."""
    freq = [0] * 257
    for symbol, n in counts.items():
        freq[symbol] = n
    freq[256] = 1                                  # the reserved code, so no code is all ones
    codesize = [0] * 257
    others = [-1] * 257
    while True:
        c1 = c2 = -1
        v1 = v2 = None
        for i in range(257):
            if freq[i] and (v1 is None or freq[i] <= v1):
                v1, c1 = freq[i], i
        for i in range(257):
            if freq[i] and i != c1 and (v2 is None or freq[i] <= v2):
                v2, c2 = freq[i], i
        if c2 < 0:
            break
        freq[c1] += freq[c2]
        freq[c2] = 0
        codesize[c1] += 1
        while others[c1] >= 0:
            c1 = others[c1]
            codesize[c1] += 1
        others[c1] = c2
        codesize[c2] += 1
        while others[c2] >= 0:
            c2 = others[c2]
            codesize[c2] += 1
    bits = [0] * 33
    for i in range(257):
        if codesize[i]:
            bits[codesize[i]] += 1
    for i in range(32, 16, -1):
        while bits[i] > 0:
            j = i - 2
            while bits[j] == 0:
                j -= 1
            bits[i] -= 2
            bits[i - 1] += 1
            bits[j + 1] += 2
            bits[j] -= 1
    i = 16
    while bits[i] == 0:
        i -= 1
    bits[i] -= 1                                   # take the reserved code away
    values = [s for length in range(1, 33) for s in range(256) if codesize[s] == length]
    return bits[1:17], values


def _codes(bits: list[int], values: list[int]) -> dict[int, tuple[int, int]]:
    out, code, k = {}, 0, 0
    for length in range(1, 17):
        for _ in range(bits[length - 1]):
            out[values[k]] = (code, length)
            code += 1
            k += 1
        code <<= 1
    return out


class _BitWriter:
    def __init__(self) -> None:
        self.out = bytearray()
        self.acc = 0
        self.n = 0

    def put(self, code: int, length: int) -> None:
        self.acc = (self.acc << length) | (code & ((1 << length) - 1))
        self.n += length
        while self.n >= 8:
            self.n -= 8
            byte = (self.acc >> self.n) & 0xFF
            self.out.append(byte)
            if byte == 0xFF:
                self.out.append(0)
        self.acc &= (1 << self.n) - 1

    def flush(self) -> bytes:
        if self.n:
            self.put((1 << (8 - self.n)) - 1, 8 - self.n)
        return bytes(self.out)


def encode_jpeg(image: pi.Image, quality: int = JPEG_QUALITY) -> bytes:
    """A baseline JPEG (JFIF, 4:4:4, Huffman tables made for the picture) of `image`'s colors; alpha is
    ignored (draw the picture over an opaque one first)."""
    w, h = image.width, image.height
    if w < 1 or h < 1 or w > 65535 or h > 65535:
        raise MyPicturesError(T("my_pictures.jpeg_size", "A JPEG picture is 1 to 65535 pixels each way."))
    tables = (_quant(_LUMA, quality), _quant(_CHROMA, quality))
    data = image.data
    planes = ([0.0] * (w * h), [0.0] * (w * h), [0.0] * (w * h))
    for i in range(w * h):
        r, g, b = data[i * 4], data[i * 4 + 1], data[i * 4 + 2]
        planes[0][i] = 0.299 * r + 0.587 * g + 0.114 * b - 128
        planes[1][i] = -0.168736 * r - 0.331264 * g + 0.5 * b
        planes[2][i] = 0.5 * r - 0.418688 * g - 0.081312 * b
    bw, bh = -(-w // 8), -(-h // 8)
    symbols = []                                 # per block, per component: [(dc size, extra), [(ac sym, size, extra)]]
    last = [0, 0, 0]
    for by in range(bh):
        for bx in range(bw):
            for comp in range(3):
                plane, q = planes[comp], tables[0 if comp == 0 else 1]
                block = [plane[min(h - 1, by * 8 + y) * w + min(w - 1, bx * 8 + x)] for y in range(8) for x in range(8)]
                coeffs = _fdct(block)
                zz = [int(round(coeffs[_ZIGZAG[k]] / q[_ZIGZAG[k]])) for k in range(64)]
                diff = zz[0] - last[comp]
                last[comp] = zz[0]
                size = _bits_size(diff)
                ac, run = [], 0
                for k in range(1, 64):
                    v = zz[k]
                    if v == 0:
                        run += 1
                        continue
                    while run > 15:
                        ac.append((0xF0, 0, 0))
                        run -= 16
                    s = _bits_size(v)
                    ac.append(((run << 4) | s, s, _extra(v, s)))
                    run = 0
                if run:
                    ac.append((0x00, 0, 0))
                symbols.append((comp, size, _extra(diff, size), ac))
    counts = [dict(), dict(), dict(), dict()]      # DC luma, DC chroma, AC luma, AC chroma
    for comp, size, _x, ac in symbols:
        t = 0 if comp == 0 else 1
        counts[t][size] = counts[t].get(size, 0) + 1
        for sym, _s, _e in ac:
            counts[2 + t][sym] = counts[2 + t].get(sym, 0) + 1
    huff = [_optimal_table(c) for c in counts]
    codes = [_codes(*t) for t in huff]
    writer = _BitWriter()
    for comp, size, extra, ac in symbols:
        t = 0 if comp == 0 else 1
        writer.put(*codes[t][size])
        if size:
            writer.put(extra, size)
        for sym, s, e in ac:
            writer.put(*codes[2 + t][sym])
            if s:
                writer.put(e, s)
    scan = writer.flush()

    def segment(marker: int, body: bytes) -> bytes:
        return bytes((0xFF, marker)) + struct.pack(">H", len(body) + 2) + body

    out = bytearray(b"\xff\xd8")
    out += segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    for n, table in enumerate(tables):
        out += segment(0xDB, bytes([n]) + bytes(table[_ZIGZAG[k]] for k in range(64)))
    out += segment(0xC0, struct.pack(">BHHB", 8, h, w, 3) + bytes((1, 0x11, 0, 2, 0x11, 1, 3, 0x11, 1)))
    for cls_id, n in ((0x00, 0), (0x01, 1), (0x10, 2), (0x11, 3)):
        bits, values = huff[n]
        out += segment(0xC4, bytes([cls_id]) + bytes(bits) + bytes(values))
    out += segment(0xDA, bytes((3, 1, 0x00, 2, 0x11, 3, 0x11, 0, 63, 0)))
    out += scan
    out += b"\xff\xd9"
    return bytes(out)


# ------------------------------------------------------------------ making the picture for a slot

def fit_picture(source: pi.Image, width: int, height: int, mode: str = "fit") -> pi.Image:
    """`source` made `width` x `height`: stretched, fitted inside (clear edges), filled (cut edges) or centered."""
    if source.width < 1 or source.height < 1:
        raise MyPicturesError(T("my_pictures.empty", "The picture is empty."))
    out = pi.Image(width, height)
    if mode == "stretch":
        return _scale(source, width, height)
    if mode == "centre":
        out.draw(source, (width - source.width) // 2, (height - source.height) // 2)
        return out
    ratio = (min if mode == "fit" else max)(width / source.width, height / source.height)
    w, h = max(1, round(source.width * ratio)), max(1, round(source.height * ratio))
    out.draw(_scale(source, w, h), (width - w) // 2, (height - h) // 2)
    return out


def _scale(source: pi.Image, width: int, height: int) -> pi.Image:
    if (width, height) == (source.width, source.height):
        return source.copy()
    if width % source.width == 0 and width // source.width == height / source.height:
        return source.scaled(width // source.width)          # a whole step up stays crisp
    return source.resized(width, height)


def make_picture(slot: Slot, current: pi.Image, made: pi.Image, *, cell: int | None = None, fit: str = "fit",
                 over: bool = False) -> pi.Image:
    """The picture to put in `slot`: `made` fitted into the whole picture or one cell, on a clear picture or
    over `current` (the slot's picture now; always over it for a .jpg slot). The size is the slot's."""
    if (current.width, current.height) != (slot.width, slot.height):
        raise MyPicturesError(T("my_pictures.size_changed", "The game's picture is not the size this slot was listed "
                                "at; choose the slot again."))
    cells = slot.cells()
    if cell is None:
        rect = (0, 0, slot.width, slot.height)
    elif 0 <= cell < len(cells):
        rect = cells[cell]
    else:
        raise MyPicturesError(T("my_pictures.no_cell", "There is no such cell in this picture."))
    x, y, w, h = rect
    fitted = fit_picture(made, w, h, fit)
    over = over or slot.is_jpeg
    if over:
        out = current.copy()
    elif cell is None:
        out = pi.Image(slot.width, slot.height)
    else:
        out = current.copy()
        clear = bytes(w * 4)
        for yy in range(y, y + h):
            at = (yy * slot.width + x) * 4
            out.data[at:at + w * 4] = clear
    out.draw(fitted, x, y)
    if slot.is_jpeg:
        for i in range(3, len(out.data), 4):
            out.data[i] = 255
    return out


# ------------------------------------------------------------------ the slots of a game folder

def _grids() -> dict[str, tuple[int, int, str]]:
    """lower-case file name -> (columns, rows, category) from the game's image table."""
    out: dict[str, tuple[int, int, str]] = {}
    try:
        import vf1_game_art as ga
        try:
            import vf1_art_sheets as sheets
            category = sheets.CATEGORY
        except Exception:                          # noqa: BLE001 -- the groups are only a convenience
            category = {}
        for image_id, (name, columns, rows, across) in ga.TABLE.items():
            if "." not in name:
                continue
            cols = columns if across == 1 else 0
            out[name.lower()] = (cols, rows if cols else 0, category.get(image_id, ""))
    except Exception:                              # noqa: BLE001
        pass
    return out


def slots(game_dir) -> list[Slot]:
    """Every picture file of the game folder's Images (not Images\\DRM), with its size, cells and group."""
    images = Path(game_dir) / IMAGES
    if not images.is_dir():
        raise MyPicturesError(T("my_pictures.no_images", "{folder} has no Images folder: choose the game folder.",
                                folder=game_dir))
    grids = _grids()
    out = []
    for path in sorted(lp.rglob(images, "*"), key=lambda p: str(p).casefold()):      # never into a link
        if not path.is_file() or path.suffix.lower() not in SUFFIXES:
            continue
        parts = path.relative_to(images).parts
        if len(parts) > 1 and parts[0].lower() in SKIPPED_FOLDERS:
            continue
        rel = "/".join((IMAGES, *parts))
        try:
            with open(path, "rb") as handle:
                head = handle.read(65536)
            width, height = picture_size(head)
        except (OSError, MyPicturesError, struct.error):
            continue
        columns, rows, group = grids.get(path.name.lower(), (0, 0, ""))
        if MAP_TILE.match(path.name):
            group = MAP_TILES_GROUP
        if len(parts) > 1:
            group = group or parts[0]
        out.append(Slot(rel, width, height, group or OTHER_GROUP, columns, rows))
    return out


def slot_for(game_dir, rel: str) -> Slot:
    wanted = key(slot_rel(rel))
    for slot in slots(game_dir):
        if key(slot.rel) == wanted:
            return slot
    raise MyPicturesError(T("my_pictures.no_such_file", "The game folder has no {file}.", file=rel))


def current_picture(game_dir, slot: Slot) -> pi.Image:
    """The picture in the slot now; where one of mine is installed, the game's original under it."""
    record = read_record(game_dir).get(key(slot.rel))
    path = _under(Path(game_dir), slot.rel)
    if record is not None and not record.get("held"):
        original = _under(Path(game_dir), f"{ORIGINALS}/{slot.rel}")
        if original.is_file():
            path = original
    return read_picture_file(path)


# ------------------------------------------------------------------ the library (the patcher's own data)

def library_pictures(library) -> dict[str, tuple[str, Path]]:
    """key -> (slot path, file) of every picture kept in the library."""
    root = Path(library) / IMAGES
    out: dict[str, tuple[str, Path]] = {}
    if not root.is_dir():
        return out
    for path in lp.rglob(root, "*"):                                                   # never into a link
        if path.is_file() and path.suffix.lower() in SUFFIXES and not path.name.endswith(".writing"):
            rel = "/".join((IMAGES, *path.relative_to(root).parts))
            try:
                rel = slot_rel(rel)
            except MyPicturesError:
                continue
            out[key(rel)] = (rel, path)
    return out


def keep(library, rel: str, data: bytes) -> Path:
    """Keep `data` as my picture for slot `rel` (one kept before goes into Earlier)."""
    rel = slot_rel(rel)
    kind = picture_kind(data)
    want = "jpeg" if rel.lower().endswith((".jpg", ".jpeg")) else "png"
    if kind != want:
        raise MyPicturesError(T("my_pictures.needs_kind", "{file} needs a {kind} file.", file=rel,
                                kind="JPEG" if want == "jpeg" else "PNG"))
    library = Path(library)
    old = library_pictures(library).get(key(rel))
    if old is not None:
        _move_aside(old[1], _under(library / EARLIER / _stamp(), rel).parent)
    path = _under(library, rel)
    _atomic_write(path, data)
    return path


def forget(library, rel: str) -> Path | None:
    """My picture for `rel` moved into Removed (never deleted); None when there is none."""
    library = Path(library)
    old = library_pictures(library).get(key(slot_rel(rel)))
    if old is None:
        return None
    return _move_aside(old[1], _under(library / REMOVED / _stamp(), old[0]).parent)


# ------------------------------------------------------------------ installing into a modded game folder


def is_modded_folder(game_dir) -> bool:
    return (Path(game_dir) / PATCHER_FOLDER).is_dir()


def read_record(game_dir) -> dict[str, dict]:
    path = _under(Path(game_dir), RECORD)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key(str(row.get("slot", ""))): row for row in data.get("installed", []) if isinstance(row, dict)
            and row.get("slot")}


def _write_record(game_dir, record: dict[str, dict]) -> None:
    rows = sorted(record.values(), key=lambda r: key(r["slot"]))
    body = {"about": "Pictures Picture Studio's My pictures tab put in this game folder. Each original is in "
                     "Originals and goes back with Put the game's pictures back. While the patcher patches the "
                     "folder a picture is \"held\": the original is in the slot and the picture in Originals.",
            "installed": rows}
    _atomic_write(_under(Path(game_dir), RECORD), (json.dumps(body, indent=2) + "\n").encode("utf-8"))


def installed_slots(game_dir) -> list[str]:
    return [row["slot"] for row in read_record(game_dir).values()]


def record_paths(game_dir, rels) -> list[str]:
    """The files of the folder that say where my pictures are: the record and each slot's Originals copy (for a
    backup that must put them back as they were)."""
    out = [RECORD] if rels else []
    for rel in rels:
        out += [rel, f"{ORIGINALS}/{rel}"]
    return [p for p in out if _under(Path(game_dir), p).is_file()]


SWAPPING = ".swapping"


def _swap(target: Path, store: Path, into_target: bytes, into_store: bytes) -> None:
    """Exchange two files so that neither is ever lost: the new Originals copy is written beside the old one
    first, then the slot, and only then does the new copy take the old one's place. If the slot cannot be
    written (a locked file), nothing has changed but the side file, which is taken away again; a stop between
    the steps is finished by _finish_swaps."""
    side = store.with_name(store.name + SWAPPING)
    _atomic_write(side, into_store)
    try:
        _atomic_write(target, into_target)
    except OSError:
        try:
            side.unlink()
        except OSError:
            pass
        raise
    os.replace(side, store)


def _finish_swaps(game_dir: Path) -> None:
    """A swap that stopped half way: if the slot was written its side file becomes the Originals copy, else the
    side file is only a copy of what is still in the slot and goes."""
    root = _under(game_dir, ORIGINALS)
    if not root.is_dir():
        return
    for side in lp.rglob(root, "*" + SWAPPING):                # never into a link: nothing there is replaced or deleted
        store = side.with_name(side.name[:-len(SWAPPING)])
        rel = "/".join(store.relative_to(root).parts)
        target = _under(game_dir, rel)
        try:
            if store.is_file() and target.is_file() and target.read_bytes() == store.read_bytes():
                os.replace(side, store)            # the slot got the old copy: finish the exchange
            elif target.is_file() and target.read_bytes() == side.read_bytes():
                side.unlink()                      # the slot was never written: the side file is a copy
        except OSError:
            continue


def _settle(game_dir: Path, record: dict[str, dict]) -> None:
    """Make each row say what its files say, after a stop between a swap and the record's write: a row that
    says held whose picture is already back in the slot is not held, and one that says installed whose slot
    and copy are already exchanged is held."""
    for row in record.values():
        target, store = _under(game_dir, row["slot"]), _under(game_dir, f"{ORIGINALS}/{row['slot']}")
        try:
            if not target.is_file() or not store.is_file():
                continue
            in_slot, in_store = _sha(target.read_bytes()), _sha(store.read_bytes())
        except OSError:
            continue
        if row.get("held") and in_slot == row.get("sha256") and in_store != row.get("sha256"):
            row.pop("held", None)
            row["original_sha256"] = in_store
        elif not row.get("held") and in_store == row.get("sha256") and in_slot != row.get("sha256"):
            row["held"] = True


def _return_held(game_dir: Path, record: dict[str, dict], keys, result: Result) -> None:
    """Held pictures back into their slots: the slot's file now (the patcher's) becomes the original."""
    for k in keys:
        row = record.get(k)
        if row is None or not row.get("held"):
            continue
        rel = row["slot"]
        target, store = _under(game_dir, rel), _under(game_dir, f"{ORIGINALS}/{rel}")
        try:
            if not store.is_file():
                result.skipped.append((rel, "your picture is missing from the patcher's folder"))
                del record[k]
                continue
            if not target.is_file():
                result.skipped.append((rel, "this game folder has no such picture any more; yours is kept in "
                                            f"{ORIGINALS}"))
                continue
            picture, now = store.read_bytes(), target.read_bytes()
            if picture_size(picture, E) != picture_size(now, E):        # the log's words stay English
                result.skipped.append((rel, "the patch changed the size of the game's picture there; yours is kept "
                                            f"in {ORIGINALS}: make it again"))
                continue
            _swap(target, store, picture, now)
        except (OSError, MyPicturesError) as exc:
            result.skipped.append((rel, str(exc)))
            continue
        record[k] = {"slot": rel, "sha256": _sha(picture), "original_sha256": _sha(now)}
        result.done.append(rel)


def install(game_dir, library, rels=None) -> Result:
    """Put my kept pictures (all, or the slots `rels`) into the modded game folder."""
    game_dir = Path(game_dir)
    result = Result()
    if not is_modded_folder(game_dir):
        raise MyPicturesError(T("my_pictures.not_modded", "{folder} is not a modded game folder made by this patcher "
                                "(it has no {patcher_folder} folder). Your pictures only go into a modded copy.",
                                folder=game_dir, patcher_folder=PATCHER_FOLDER))
    kept = library_pictures(library)
    wanted = list(kept) if rels is None else [key(r) for r in rels]
    _finish_swaps(game_dir)
    record = read_record(game_dir)
    _settle(game_dir, record)
    _return_held(game_dir, record, [k for k in wanted if k in record], Result())   # a held one goes back first
    for k in wanted:
        if k not in kept:
            result.skipped.append((k, T("my_pictures.no_longer_kept", "you no longer have a picture kept for it")))
            continue
        rel, source = kept[k]
        target = _under(game_dir, rel)
        if not target.is_file():
            result.skipped.append((rel, T("my_pictures.no_such_picture", "this game folder has no such picture")))
            continue
        try:
            data = source.read_bytes()
            now = target.read_bytes()
            if k in record:
                original_path = _under(game_dir, f"{ORIGINALS}/{record[k]['slot']}")
                if record[k].get("held") or _sha(now) != record[k].get("sha256") or not original_path.is_file():
                    result.skipped.append((rel, T("my_pictures.changed_put_back", "the game's picture there was "
                                                  "changed since yours went in; put it back first")))
                    continue
                original = original_path.read_bytes()
            elif _under(game_dir, f"{ORIGINALS}/{rel}").is_file():
                # A copy with no record: an earlier install whose record could not be written. The copy is the
                # game's original (only an install writes it, and putting back moves it away): keep it.
                original = _under(game_dir, f"{ORIGINALS}/{rel}").read_bytes()
            else:
                original = now
            if picture_size(data) != picture_size(original):
                width, height = picture_size(original)
                result.skipped.append((rel, T("my_pictures.wrong_size", "yours is not the size of the game's picture "
                                              "there ({width} x {height}); make it again", width=width,
                                              height=height)))
                continue
            if k not in record and not _under(game_dir, f"{ORIGINALS}/{rel}").is_file():
                _atomic_write(_under(game_dir, f"{ORIGINALS}/{rel}"), original)
            if now != data:
                _atomic_write(target, data)
        except (OSError, MyPicturesError) as exc:
            result.skipped.append((rel, str(exc)))
            continue
        record[k] = {"slot": rel, "sha256": _sha(data), "original_sha256": _sha(original)}
        result.done.append(rel)
    _write_record(game_dir, record)
    return result


def put_back(game_dir, rels=None) -> Result:
    """Put the game's own pictures back where mine are installed (all, or the slots `rels`)."""
    game_dir = Path(game_dir)
    result = Result()
    _finish_swaps(game_dir)
    record = read_record(game_dir)
    if not record:
        return result
    _settle(game_dir, record)
    wanted = list(record) if rels is None else [key(r) for r in rels]
    for k in wanted:
        row = record.get(k)
        if row is None:
            continue
        rel = row["slot"]
        target = _under(game_dir, rel)
        original = _under(game_dir, f"{ORIGINALS}/{rel}")
        try:
            if not original.is_file():
                result.skipped.append((rel, T("my_pictures.original_missing", "the game's original is missing")))
                del record[k]
                continue
            if row.get("held"):
                # The game's picture is already in the slot; my picture's copy is moved aside, never deleted.
                _move_aside(original, _under(game_dir, f"{RECORD_DIR}/Taken out/{_stamp()}/{rel}").parent)
                del record[k]
                result.done.append(rel)
                continue
            if target.is_file() and _sha(target.read_bytes()) != row.get("sha256"):
                result.skipped.append((rel, T("my_pictures.changed_left", "the picture there was changed since "
                                              "yours went in, so it is left as it is")))
                continue
            if target.exists():
                try:
                    os.chmod(target, 0o666)
                except OSError:
                    pass
            os.replace(original, target)
        except OSError as exc:
            result.skipped.append((rel, str(exc)))
            continue
        del record[k]
        result.done.append(rel)
    _write_record(game_dir, record)
    return result


# ------------------------------------------------------------------ patching keeps them

def hold_for_patching(output_dir, dry_run: bool = False) -> dict[str, bytes]:
    """Before the patcher looks at a modded folder: each of my pictures is "held" -- the original goes into the
    slot and my picture (the very bytes installed, not the library's) into its Originals copy, and the record
    says so -- so the patcher sees exactly the files it wrote, and a backup made now holds a complete state.
    Returns {slot: the held picture's bytes} (none in a dry run, which changes nothing): a rebuild that clears
    the folder still gets them back."""
    if output_dir is None or dry_run or not Path(output_dir).is_dir():
        return {}
    game_dir = Path(output_dir)
    _finish_swaps(game_dir)
    record = read_record(game_dir)
    _settle(game_dir, record)
    held: dict[str, bytes] = {}
    for k, row in sorted(record.items()):
        rel = row["slot"]
        store = _under(game_dir, f"{ORIGINALS}/{rel}")
        if row.get("held"):
            try:                                   # held by a run that did not finish (or a restored backup)
                held[rel] = store.read_bytes()
            except OSError:
                pass
            continue
        target, store = _under(game_dir, rel), _under(game_dir, f"{ORIGINALS}/{rel}")
        try:
            if not target.is_file() or not store.is_file():
                continue
            now = target.read_bytes()
            if _sha(now) != row.get("sha256"):
                continue                           # changed by someone else since: left alone
            _swap(target, store, store.read_bytes(), now)
        except OSError:
            continue
        row["held"] = True
        _write_record(game_dir, record)
        held[rel] = now
    return held


def after_patching(output_dir, held, library=None) -> Result:
    """After patching (or a failed patch): the held pictures (hold_for_patching's {slot: bytes}, or a list of
    slots) go back into the same slots, over whatever the patch put there, which becomes the original. A slot
    whose record a rebuild cleared is installed again from the held bytes. `library` is not used: the bytes
    installed were held."""
    result = Result()
    if not held or output_dir is None or not Path(output_dir).is_dir():
        return result
    game_dir = Path(output_dir)
    _finish_swaps(game_dir)
    record = read_record(game_dir)
    _settle(game_dir, record)
    data = held if isinstance(held, dict) else {}
    for rel, picture in data.items():
        k = key(rel)
        if k in record:
            continue
        store = _under(game_dir, f"{ORIGINALS}/{rel}")
        if not _under(game_dir, rel).is_file():
            continue
        try:
            _atomic_write(store, picture)          # the rebuild cleared it: held again, then returned below
        except OSError as exc:
            result.skipped.append((rel, str(exc)))
            continue
        record[k] = {"slot": rel, "sha256": _sha(picture), "original_sha256": "", "held": True}
    _return_held(game_dir, record, [key(r) for r in held], result)
    _write_record(game_dir, record)
    return result
