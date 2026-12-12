"""Virtual Families 1: which pictures the game loads and how each is cut, for the HD art pipeline (hd_art_build.py).

Everything comes from the tables the patcher already reads from the vanilla Virtual Families.exe 1.01.00, so there
is one source of truth:

* patcher/vf1_game_art.py TABLE: theGraphicsManager's image table 0x4F2D00 (file, columns, rows, files across).
  An entry with no columns is one whole picture; rows 0 is a strip of `columns` cells; the heads and big heads are
  two files across, <stem>00.png and <stem>10.png, each holding columns / 2 of the cells (0x40AEA0).
  ldwImageGrid cuts a cell as the file's width / columns by its height / rows (0x40AE68 / 0x40AE77), integer
  division, which is the pipeline's cut; tests/test_game_art.py runs GetCellRect 0x40AD40 in Unicorn for every cell.
  Cells: heads 56 x 56, big heads 99 x 94 (10 bottom rows never drawn), bodies, actions and sitting 91 x 91,
  Details bodies 164 x 164, pets 60 x 60.
* patcher/vf1_art_fonts.py: the four fonts the exe loads (SegoeUi33, SegoeUiBold17, SegoeUiBold18, SegoeUiBold24),
  their glyph tables and spacing 0.
* patcher/vf1_art_sheets.py: the files the table does not name (the map tiles MapX%dY%d.jpg, 0x495C60, and
  splash_bg.jpg, 0x448A30) and the patcher's own pictures (PATCHER_SETS).

Left out, each never loaded (the evidence is in vf1_art_sheets.OTHER_FILES / vf1_art_fonts): help1-4.jpg,
credits.jpg, hut_states.png and collection_photo-glass.png (no string in the exe names them), the DRM folder (the
copy-protection web page's art), the 15 font pictures the exe has no name for, and icon.bmp (drawn by Windows).
Table entries whose file the game does not have (overview_bg.jpg, ...) cannot be drawn and are skipped.
"""
from __future__ import annotations

import sys
from pathlib import Path

from hd_art_pipeline.hd_art_build import Picture

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "patcher") not in sys.path:
    sys.path.insert(0, str(ROOT / "patcher"))

PREFIX = "vf1fp"                       # the patcher's own pictures
MAP_TILES = tuple(f"MapX{x}Y{y}.jpg" for y in range(4) for x in range(4))
NAMED_ELSEWHERE = ("splash_bg.jpg",)    # loaded by name, not through the image table (0x448A30)


def _images(source: Path) -> Path:
    return source / "Images" if (source / "Images").is_dir() else source


def _find(images: Path, name: str) -> Path | None:
    """The file as Windows finds it (ignoring case)."""
    path = images / name
    if path.is_file():
        return path
    low = name.lower()
    for p in images.iterdir():
        if p.name.lower() == low and p.is_file():
            return p
    return None


def layout_table() -> dict:
    """{file name in Images (lower case): (file name, kind, cols, rows, note)} for every picture the image table
    names."""
    import vf1_game_art as ga
    t = {}
    for image, (name, cols, rows, files) in ga.TABLE.items():
        if image == 0:
            continue
        for n in ga.table_files(image):
            if cols == 0:
                entry = (n, "whole", 1, 1, f"image {image:#04x}")
            else:
                per_file = cols // files if files > 1 else cols
                note = f"image {image:#04x}" + (f", one of {files} files across" if files > 1 else "")
                entry = (n, "grid", per_file, rows if rows else 1, note)
            old = t.get(n.lower())
            if old is not None and old[1:4] != entry[1:4]:
                raise ValueError(f"{n} is cut two ways: {old} and {entry}")
            t.setdefault(n.lower(), entry)
    return t


def _fonts() -> list:
    import vf1_art_fonts as fonts
    out = []
    for font in fonts.FONTS.values():
        boxes = [(code, l, t, r, b) for code, (l, t, r, b) in fonts.glyph_table(font)]
        out.append((font.file, boxes, fonts.SPACING))
    return out


def _glyph_file(png: Path) -> list:
    """The patcher-made letters' boxes from <font>.txt (vf1_game_fonts.parse_glyph_file's format): (code, x0, y0,
    x1, y1). A letter of several code points is keyed by its code points in hex joined by "+"."""
    txt = png.with_suffix(".txt")
    height = None
    boxes = []
    for line in txt.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        if parts[0] == "height":
            height = int(parts[1])
        elif parts[0] == "g" and len(parts) >= 5:
            codes = parts[1].split("+")
            code = int(codes[0], 16) if len(codes) == 1 else "+".join(c.upper() for c in codes)
            x, y, w = int(parts[2]), int(parts[3]), int(parts[4])
            boxes.append((code, x, y, x + w, y + height))
    if height is None:
        raise ValueError(f"{txt.name} has no height")
    return boxes


def pictures(source: Path) -> list:
    """Every picture Virtual Families 1 loads, from `source` (a copy of the game's folder, or its Images folder),
    and every picture the patcher adds."""
    import vf1_game_art as ga
    import vf1_art_sheets as sheets
    images = _images(source)
    out = []
    table = layout_table()
    for low, (name, kind, cols, rows, note) in sorted(table.items()):
        path = _find(images, name)
        if path is None:
            continue                        # named by the table, not in the game: the game cannot draw it
        out.append(Picture(key=f"Images/{path.name}", path=path, kind=kind, cols=cols, rows=rows, note=note))
    for name in MAP_TILES:
        path = _find(images, name)
        if path is None:
            raise FileNotFoundError(f"{name} is not in {images}")
        out.append(Picture(key=f"Images/{path.name}", path=path, kind="whole", note="map tile (0x495C60)"))
    for name in NAMED_ELSEWHERE:
        path = _find(images, name)
        if path is not None:
            out.append(Picture(key=f"Images/{path.name}", path=path, kind="whole", note="splash (0x448A30)"))
    for file, boxes, spacing in _fonts():
        path = _find(images, file)
        if path is None:
            raise FileNotFoundError(f"{file} is not in {images}")
        out.append(Picture(key=f"Images/{path.name}", path=path, kind="glyphs", glyphs=boxes, spacing=spacing,
                           note="bitmap font"))
    # the patcher's own pictures, each cut as the game cuts the picture it replaces
    for folder, _title, _why in sheets.PATCHER_SETS:
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
            if path.suffix.lower() not in (".png", ".jpg"):
                continue
            key = f"{PREFIX}/{folder.name}/{path.name}"
            if folder.name == "UnicodeText":
                out.append(Picture(key=key, path=path, kind="glyphs", glyphs=_glyph_file(path), spacing=0,
                                   note="patcher-made letters (Render Unicode with In-Game Fonts)"))
                continue
            entry = table.get(path.name.lower())
            if entry is not None:
                out.append(Picture(key=key, path=path, kind=entry[1], cols=entry[2], rows=entry[3],
                                   note=f"patcher art, replaces Images/{entry[0]}"))
            else:
                note = "patcher art, replaces a map tile" if path.name in MAP_TILES else "patcher art"
                out.append(Picture(key=key, path=path, kind="whole", note=note))
    return out


def unused(source: Path) -> list:
    """Picture files in Images/ that are not listed (never loaded by the game)."""
    images = _images(source)
    used = {p.path.resolve() for p in pictures(source) if not p.key.startswith(PREFIX)}
    return sorted(str(p.relative_to(images)).replace("\\", "/") for p in images.rglob("*")
                  if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".gif", ".bmp") and p.resolve() not in used)
