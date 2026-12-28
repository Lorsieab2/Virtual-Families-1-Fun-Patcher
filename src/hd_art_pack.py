"""HD art packs: HD Graphics' art inside the patcher itself, both scales, with nothing else to download or install.

A scale's art (assets/hd_art/<game>/<k>x: listing.json and its PNGs) is too big to ship as it is: 2x and 4x together are
over the 2 GiB GitHub allows a release file. A pack, "hd_art/<k>x.hdart", holds the same pictures as lossless WebP (every
pixel the same, the colors under clear pixels included), each different picture once: about two thirds of the size.

It also takes work off the player's PC. package_hd_art.install stitches and cuts the biggest sheets with Pillow, which
Python does not come with, so without Pillow HD Graphics could not be installed at all; a pack holds those sheets
already cut. install() here needs only the standard library and hdart_x64.dll or hdart_x86.dll beside this file.

    python hd_art_pack.py build <art> <pack>              (Pillow) one scale's pack
    python hd_art_pack.py verify <art> <pack>             (Pillow) every picture of it, pixel for pixel

A pack is a ZIP: listing.json (the art's own, unchanged), index.json, and "p/<n>.webp" (a picture taller than WebP
allows is in bands of MAX_SIDE rows, "p/<n>.webp" then "p/<n>.1.webp" and so on). index.json:
  {"format": "ldw-hd-art-pack", "version": 1, "listing_sha256": ...,
   "pixels": [[width, height, SHA-256 of the RGBA, row by row], ...],       n: its place here
   "pictures": [[file name, n] or [[i, j, x0, y0, x1, y1, file name, n], ...], ...]}   whole or in tiles; as the listing

install() writes what package_hd_art.install writes from the PNGs: the same index.txt and files of the same pixels (the
PNGs' bytes differ: they are written here). Shared by the Virtual Families patchers byte for byte.
"""
# The two DLLs hold the lossless WebP decoder of libwebp 1.6.0 (runtime/native/third_party/libwebp or
# native/third_party/libwebp in the repository), used under this license:
#
#   Copyright (c) 2010, Google Inc. All rights reserved.
#
#   Redistribution and use in source and binary forms, with or without
#   modification, are permitted provided that the following conditions are
#   met:
#
#     * Redistributions of source code must retain the above copyright
#       notice, this list of conditions and the following disclaimer.
#
#     * Redistributions in binary form must reproduce the above copyright
#       notice, this list of conditions and the following disclaimer in
#       the documentation and/or other materials provided with the
#       distribution.
#
#     * Neither the name of Google nor the names of its contributors may
#       be used to endorse or promote products derived from this software
#       without specific prior written permission.
#
#   THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
#   "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
#   LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
#   A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
#   HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
#   SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
#   LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
#   DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
#   THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
#   (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
#   OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import sys
import threading
import zipfile
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import package_hd_art as pha

FORMAT, VERSION = "ldw-hd-art-pack", 1
SUFFIX = ".hdart"
THREADS = 4                     # pictures unpacked at once
BIG = 32 * 2**20                # RGBA bytes: pictures over this are unpacked one at a time, to keep the memory small
PNG_LEVEL = 3
MAX_SIDE = 16383                # WebP's own limit
MAX_BANDS = 4                   # the tallest picture a pack holds, in bands of MAX_SIDE rows


class HdArtPackError(ValueError):
    pass


# ---- the decoder --------------------------------------------------------------------------------------------------------

_LIBRARY = None


def library_name() -> str:
    return "hdart_x64.dll" if struct.calcsize("P") == 8 else "hdart_x86.dll"


def decoder(folder: Path | None = None):
    """hdart_x64.dll or hdart_x86.dll, the one of this Python's size, beside this file (or in `folder`).
    HdArtPackError, with the reason in plain words, when it cannot be loaded."""
    global _LIBRARY
    if _LIBRARY is not None and folder is None:
        return _LIBRARY
    path = Path(folder or Path(__file__).resolve().parent) / library_name()
    if not path.is_file():
        raise HdArtPackError(f"{path.name} is missing from the patcher's folder. Unzip the whole download again")
    try:
        dll = ctypes.CDLL(str(path))
        dll.hdart_decode.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                                     ctypes.c_size_t]
        dll.hdart_png_rows.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t]
        dll.hdart_fnv1a32.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
        dll.hdart_fnv1a32.restype = ctypes.c_uint32
    except (OSError, AttributeError) as error:
        raise HdArtPackError(f"{path.name} cannot be loaded by this Python ({platform.machine()}): {error}") from None
    if folder is None:
        _LIBRARY = dll
    return dll


def problem() -> str:
    """Why this PC cannot unpack a pack, or ""."""
    try:
        decoder()
    except HdArtPackError as error:
        return str(error)
    return ""


# ---- reading ------------------------------------------------------------------------------------------------------------

def read_pack(z: zipfile.ZipFile) -> tuple[dict, dict]:
    """(the art's listing, index.json) of an open pack, checked: HdArtPackError when it is not one or anything in it
    is not as it should be (every name safe, every picture there)."""
    try:
        raw = z.read("listing.json")
        index = json.loads(z.read("index.json").decode("utf-8"))
        listing = json.loads(raw.decode("utf-8"))
        if index["format"] != FORMAT or index["version"] != VERSION or listing["format"] != pha.FORMAT:
            raise ValueError("not an HD art pack this patcher can read")
        if hashlib.sha256(raw).hexdigest() != index["listing_sha256"]:
            raise ValueError("its listing.json is not the one it was made from")
        if len(index["pictures"]) != len(listing["pictures"]):
            raise ValueError("its listing.json and index.json do not agree")
        for entry, files in zip(listing["pictures"], index["pictures"]):
            pha.check_names(entry)
            for file in files_of(files):
                name, n = file[-2:]
                pha.plain_name(name)
                w, h, _sha = index["pixels"][n]
                if n < 0 or not 0 < w <= MAX_SIDE or not 0 < h <= MAX_BANDS * MAX_SIDE:
                    raise ValueError(f"{name}: no such picture")
        parts = {name for n, row in enumerate(index["pixels"]) for name, _top, _h in bands(n, row[1])}
        if parts | {"listing.json", "index.json"} != set(z.namelist()):
            raise ValueError("pictures are missing from it")
    except (KeyError, IndexError, TypeError, ValueError, zipfile.BadZipFile, zlib.error) as error:
        raise HdArtPackError(f"{Path(z.filename or 'pack').name}: {error}. Unzip the whole download again") from None
    return listing, index


def files_of(files: list) -> list:
    """A picture's files as [..., file name, n] rows: its tiles, or the one row of a whole picture."""
    return files if files and isinstance(files[0], list) else [files]


def bands(n: int, h: int) -> list[tuple[str, int, int]]:
    """Picture n's members, for its height: [(name, first row, rows), ...]; one, unless it is over MAX_SIDE."""
    return [(f"p/{n}.{top // MAX_SIDE}.webp" if top else f"p/{n}.webp", top, min(MAX_SIDE, h - top))
            for top in range(0, h, MAX_SIDE)]


def rgba(dll, data: list[bytes], w: int, h: int, sha256: str):
    """A picture's checked RGBA, from its members. ValueError when it is damaged."""
    pixels = ctypes.create_string_buffer(w * h * 4)
    for part, (_name, top, rows) in zip(data, bands(0, h)):
        if not dll.hdart_decode(part, len(part), w, rows, ctypes.byref(pixels, top * w * 4), rows * w * 4):
            raise ValueError("damaged")
    if hashlib.sha256(pixels).hexdigest() != sha256:
        raise ValueError("damaged")
    return pixels


def png(dll, pixels, w: int, h: int) -> list[bytes]:
    """An RGBA picture as a PNG file, in pieces."""
    rows = ctypes.create_string_buffer((w * 4 + 1) * h)
    if not dll.hdart_png_rows(pixels, w, h, rows, len(rows)):
        raise ValueError("damaged")

    def chunk(kind: bytes, data: bytes) -> list[bytes]:
        return [struct.pack(">I", len(data)) + kind, data, struct.pack(">I", zlib.crc32(data, zlib.crc32(kind)))]
    return [b"\x89PNG\r\n\x1a\n", *chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)),
            *chunk(b"IDAT", zlib.compress(rows, PNG_LEVEL)), *chunk(b"IEND", b"")]


# ---- install ------------------------------------------------------------------------------------------------------------

def listing_of(pack: Path) -> dict:
    """The art's listing in a pack (checked, as read_pack)."""
    with zipfile.ZipFile(pack) as z:
        return read_pack(z)[0]


def install(pack: Path, game: Path, dest: Path, extra_sources: dict | None = None, only: set | None = None) -> dict:
    """package_hd_art.install from a pack: one scale's art for the game in `game` into `dest`, removed first. `only`:
    just the pictures with these source keys, the others neither installed nor named as left out."""
    pack, game, dest = Path(pack), Path(game), Path(dest)
    dll = decoder()
    extra_sources = extra_sources or {}
    with zipfile.ZipFile(pack) as z:
        listing, index = read_pack(z)
        if dest.is_dir():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        chosen, names, skipped = [], set(), []
        wanted: dict[int, list[Path]] = {}
        for e, files in zip(listing["pictures"], index["pictures"]):
            key = e["source"]
            if only is not None and key not in only:
                continue
            name = key.rsplit("/", 1)[-1].lower()
            source = Path(extra_sources[key]) if key in extra_sources else game.joinpath(*key.split("/"))
            data = source.read_bytes() if name not in names and source.is_file() else None
            if data is None or hashlib.sha256(data).hexdigest() != e["source_sha256"]:
                skipped.append(key)
                continue
            names.add(name)
            chosen.append((e, name, files, dll.hdart_fnv1a32(data, len(data))))
            for *_, file, n in files_of(files):
                wanted.setdefault(n, []).append(pha._inside(dest, file))
        reading, big = threading.Lock(), threading.Lock()

        def write(n: int) -> None:
            w, h, sha256 = index["pixels"][n]
            with big if w * h * 4 > BIG else threading.Lock():
                with reading:
                    data = [z.read(name) for name, _top, _rows in bands(n, h)]
                first, *others = wanted[n]
                with open(first, "wb") as out:
                    out.writelines(png(dll, rgba(dll, data, w, h, sha256), w, h))
                for other in others:
                    shutil.copyfile(first, other)

        def attempt(n: int) -> int | None:
            try:
                write(n)
            except (ValueError, zipfile.BadZipFile, zlib.error):
                for path in wanted[n]:
                    path.unlink(missing_ok=True)
                return n
            return None

        with ThreadPoolExecutor(min(THREADS, os.cpu_count() or 1)) as pool:
            bad = {n for n in pool.map(attempt, sorted(wanted)) if n is not None}
    lines, damaged, used, gpu = [], [], 0, 0
    for e, name, files, checksum in chosen:
        rows = files_of(files)
        if any(row[-1] in bad for row in rows):
            for row in rows:
                pha._inside(dest, row[-2]).unlink(missing_ok=True)
            damaged.append(f"{pack.name}: {pha.whole_name(e)} is damaged. Unzip the whole download again")
            skipped.append(e["source"])
            continue
        used += 1
        gpu += e["texture_w"] * e["texture_h"] * 4
        tiles = rows is files
        lines.append("\t".join(str(v) for v in (
            "P", name, "*" if tiles else files[0], pha.KINDS[e["kind"]], e["logical_w"], e["logical_h"],
            e["texture_w"], e["texture_h"], e.get("cell_w", e["logical_w"]), e.get("cell_h", e["logical_h"]),
            e.get("cols", 1), e.get("rows", 1), e.get("gutter", 0), f"{checksum:08X}")))
        for g in e.get("glyphs", []):
            lines.append("\t".join(str(v) for v in ("G", *g["logical"], *g["texels"][:2])))
        if tiles:
            lines += ["\t".join(str(v) for v in ("T", *row[:-1])) for row in rows]
    with zipfile.ZipFile(pack) as z:
        pha._inside(dest, "listing.json").write_bytes(z.read("listing.json"))
    pha._inside(dest, "index.txt").write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    return {"scale": int(listing["scale"]), "pictures": used, "left_out": skipped, "damaged": damaged, "derived": 0,
            "derived_made": 0, "gpu_mb_all_resident": round(gpu / 2**20, 1)}


# ---- the release's own check ----------------------------------------------------------------------------------------

LIBRARIES = ("hdart_x64.dll", "hdart_x86.dll")
_PACK = re.compile(r"^hd_art/(\d+)x\.hdart$")


def release_files(art_root: Path, packs: Path) -> dict[str, Path]:
    """What a release ships from `packs` (<k>x.hdart and the two decoders, built beforehand) for the art in
    `art_root` (<k>x folders): {place beside the patcher: file}. HdArtPackError when a scale has no pack, or its pack
    was made from another listing.json."""
    found = {name: Path(packs) / name for name in LIBRARIES}
    for listing in sorted(Path(art_root).glob("*x/listing.json")):
        pack = Path(packs) / (listing.parent.name + SUFFIX)
        found[f"hd_art/{pack.name}"] = pack
    for path in found.values():
        if not path.is_file():
            raise HdArtPackError(f"{path}: missing (hd_art_pack.py build, build_hdart.bat)")
    for listing in sorted(Path(art_root).glob("*x/listing.json")):
        with zipfile.ZipFile(found[f"hd_art/{listing.parent.name}{SUFFIX}"]) as z:
            read_pack(z)
            if z.read("listing.json") != listing.read_bytes():
                raise HdArtPackError(f"{listing.parent.name}{SUFFIX}: made from another listing.json; build it again")
    return found


def check_release(patcher_zip: Path, prefix: str) -> dict[int, dict]:
    """The packs in a finished patcher zip (under `prefix`), read from the zip itself: {scale: {"inside": pictures,
    "zips": []}}, {} when it has none. HdArtPackError when one is damaged or not `<k>x`'s own, when the same scale is
    there as loose files too, or when a decoder is missing."""
    found = {}
    with zipfile.ZipFile(patcher_zip) as z:
        names = set(z.namelist())
        for name in sorted(names):
            match = _PACK.match(name[len(prefix):]) if name.startswith(prefix) else None
            if not match:
                continue
            scale = int(match.group(1))
            with z.open(name) as member, zipfile.ZipFile(member) as pack:
                listing, index = read_pack(pack)
                bad = pack.testzip()
            if bad or int(listing["scale"]) != scale:
                raise HdArtPackError(f"{name}: {bad + ' is damaged' if bad else 'holds another scale'}")
            if any(other.startswith(f"{prefix}hd_art/{scale}x/") for other in names):
                raise HdArtPackError(f"{name}: {scale}x is in the zip as loose files too")
            found[scale] = {"inside": len(index["pictures"]), "zips": []}
        missing = [name for name in LIBRARIES if prefix + name not in names]
        if found and missing:
            raise HdArtPackError(f"no {' or '.join(missing)} to unpack the HD art with")
    return found


# ---- build and verify (Pillow) ------------------------------------------------------------------------------------------

def _pieces(art: Path, entry: dict, k: int) -> list[tuple]:
    """The files package_hd_art.install would write for a picture: [(tile row or (), file name, Pillow image), ...]."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    if pha.uses_bc3(entry) and (art / pha.bc3_name(entry)).is_file():
        raise HdArtPackError(f"{pha.bc3_name(entry)}: a pack holds no BC3 copies")
    if "parts" in entry:
        whole = pha.stitch_parts(art, entry)
    else:
        if pha._sha256(art / entry["file"]) != entry["png_sha256"]:
            raise HdArtPackError(f"{entry['file']}: png_sha256 does not match the listing")
        with Image.open(art / entry["file"]) as im:
            whole = im.convert("RGBA")
    name = pha.whole_name(entry)
    if pha.needs_tile_files(entry):
        cx = pha.tile_cuts(entry["texture_w"], pha.PATCH_TILE, pha.tile_boxes(entry, 0, k))
        cy = pha.tile_cuts(entry["texture_h"], pha.PATCH_TILE, pha.tile_boxes(entry, 1, k))
        if cx and cy and (len(cx) > 2 or len(cy) > 2) and whole.size == (entry["texture_w"], entry["texture_h"]):
            return [((i, j, cx[i], cy[j], cx[i + 1], cy[j + 1]), f"{Path(name).stem}.tile{j:02d}_{i:02d}.png",
                     whole.crop((cx[i], cy[j], cx[i + 1], cy[j + 1])))
                    for j in range(len(cy) - 1) for i in range(len(cx) - 1)]
    return [((), name, whole)]


def _packed(job: tuple) -> tuple[list, dict]:
    """One picture for build(): (its index.json row with keys for places, {key: [WebP, ...]}).
    A key is (w, h, the RGBA's SHA-256): the same bytes in another shape are another picture."""
    import io
    art, entry, k = job
    rows, made = [], {}
    pieces = _pieces(Path(art), entry, k)
    for tile, name, im in pieces:
        if im.size[0] > MAX_SIDE or im.size[1] > MAX_BANDS * MAX_SIDE:
            raise HdArtPackError(f"{name}: {im.size[0]}x{im.size[1]} is too big for a pack")
        key = (*im.size, hashlib.sha256(im.tobytes()).hexdigest())
        if key not in made:
            data = []
            for _name, top, height in bands(0, im.size[1]):
                out = io.BytesIO()
                im.crop((0, top, im.size[0], top + height)).save(out, "WEBP", lossless=True, exact=True, quality=75,
                                                                 method=4)
                data.append(out.getvalue())
            made[key] = data
        rows.append([*tile, name, key])
    return (rows if pieces[0][0] else rows[0]), made


def build(art: Path, pack: Path, workers: int = 6) -> dict:
    art, pack = Path(art), Path(pack)
    listing = pha.read_listing(art)
    jobs = [(str(art), e, int(listing["scale"])) for e in listing["pictures"]]
    pictures, pixels, place = [], [], {}
    pack.parent.mkdir(parents=True, exist_ok=True)
    unfinished = pack.with_name(pack.name + ".part")
    raw = (art / "listing.json").read_bytes()

    def member(name: str, compression: int = zipfile.ZIP_STORED) -> zipfile.ZipInfo:
        info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))        # the same art makes the same pack
        info.compress_type = compression
        return info
    with zipfile.ZipFile(unfinished, "w", allowZip64=True) as z, ProcessPoolExecutor(workers) as pool:
        for rows, made in pool.map(_packed, jobs, chunksize=4):
            for key, data in made.items():
                if key not in place:
                    place[key] = len(pixels)
                    for (name, _top, _rows), part in zip(bands(len(pixels), key[1]), data):
                        z.writestr(member(name), part)
                    pixels.append(key)
            for row in files_of(rows):
                row[-1] = place[row[-1]]
            pictures.append(rows)
        index = {"format": FORMAT, "version": VERSION, "listing_sha256": hashlib.sha256(raw).hexdigest(),
                 "pixels": pixels, "pictures": pictures}
        z.writestr(member("listing.json", zipfile.ZIP_DEFLATED), raw)
        z.writestr(member("index.json", zipfile.ZIP_DEFLATED), json.dumps(index, separators=(",", ":")))
    os.replace(unfinished, pack)
    return {"pictures": len(pictures), "different": len(pixels), "size": pack.stat().st_size}


def _verified(job: tuple) -> int:
    art, entry, k, pack, rows, pixels = job
    dll, count = decoder(os.environ.get("HDART_DLL_DIR")), 0
    pieces = _pieces(Path(art), entry, k)
    rows = files_of(rows)
    if [[*tile, name] for tile, name, _im in pieces] != [row[:-1] for row in rows]:
        raise HdArtPackError(f"{pha.whole_name(entry)}: not the art's files")
    with zipfile.ZipFile(pack) as z:
        for (_tile, name, im), (*_, n) in zip(pieces, rows):
            w, h, sha256 = pixels[n]
            data = [z.read(part) for part, _top, _rows in bands(n, h)]
            if (w, h) != im.size or rgba(dll, data, w, h, sha256).raw != im.tobytes():
                raise HdArtPackError(f"{name}: not the art's pixels")
            count += 1
    return count


def verify(art: Path, pack: Path, workers: int = 6) -> dict:
    """Every picture of `pack`, decoded as install() decodes it, against the art's own PNG."""
    raw = (Path(art) / "listing.json").read_bytes()
    with zipfile.ZipFile(pack) as z:
        listing, index = read_pack(z)
        if z.read("listing.json") != raw:
            raise HdArtPackError(f"{Path(pack).name}: made from another listing.json")
    jobs = [(str(art), e, int(listing["scale"]), str(pack), rows, index["pixels"])
            for e, rows in zip(listing["pictures"], index["pictures"])]
    with ProcessPoolExecutor(workers) as pool:
        return {"pictures": len(jobs), "files": sum(pool.map(_verified, jobs, chunksize=4))}


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] in ("build", "verify"):
        print(json.dumps((build if sys.argv[1] == "build" else verify)(Path(sys.argv[2]), Path(sys.argv[3]))))
    else:
        raise SystemExit(__doc__)
