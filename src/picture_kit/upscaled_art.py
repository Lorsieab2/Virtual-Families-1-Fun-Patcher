"""Upscaled Art: every picture of a game made 4x bigger by waifu2x (2x, then 2x again), transparency kept
(waifu2x.py). Sprite sheets stay exact: 4x is a whole number, so every cell lands at 4x its place.

The owner (2026-12-08/09): the Picture tab's "Upscaled Art" style; "Bundle the upscaled art to save time. Dont bundle
the upscaler just the art itself"; "make sure every single graphic is upscaled from any source". The art is made once
on the developer's PC (build), made losslessly smaller and listed with SHA-256s (bundle), shipped in the patcher, and
copied into the patched game (install), every file checked. The game folder is only read.

The listing (upscaled_art.json): {key: entry}. key: the picture's name as the game names it, lower case, "/"
separators (e.g. "images/tank_grid.png"); entry: "file" (key + ".png"), "sha256" (the source picture), "size"
(w, h), "upscaled" (4w, 4h) and, once bundled, "png_sha256" and "png_size".
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
from pathlib import Path
from typing import Callable

from picture_kit import waifu2x

FOLDER = "Upscaled Art"             # beside the game's companion DLLs
LISTING = "upscaled_art.json"
EXTENSIONS = (".png", ".bmp", ".jpg", ".jpeg", ".gif", ".tga")   # every picture kind (the owner: "every single graphic")
BATCH = 80                          # pictures per waifu2x run (memory); each run costs ~20 s to start
FACTOR = 4


def key(name: str) -> str:
    """A picture's listing key."""
    return name.replace("\\", "/").lower()


def read_listing(folder: Path) -> dict:
    try:
        return json.loads((Path(folder) / LISTING).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def lookup(listing: dict, name: str) -> dict | None:
    """The entry for picture `name`: its own key, else "images/<file>", else the bare file name."""
    k = key(name)
    base = k.split("/")[-1]
    return listing.get(k) or listing.get(f"images/{base}") or listing.get(base)


def build(found: dict, out: Path, decode: Callable, progress: Callable[[str], None] | None = None) -> dict:
    """Makes (or brings up to date) the 4x art of `found` ({key: picture file bytes}) in `out`; `decode(name, bytes)`
    gives the patcher's RGBA picture. Pictures already there for the same source bytes are kept. Returns the
    listing."""
    say = progress or (lambda _text: None)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    listing = {k: v for k, v in read_listing(out).items() if k in found}
    todo, digests = {}, {}
    for name, data in sorted(found.items()):
        digest = hashlib.sha256(data).hexdigest()
        entry = listing.get(name)
        if entry and entry.get("sha256") == digest and (out / entry["file"]).is_file():
            continue
        try:
            todo[name] = decode(name, data)
            digests[name] = digest
        except Exception:                      # a picture this reader cannot read: the game's own is drawn
            listing.pop(name, None)
    names = list(todo)
    if names:
        say(f"Upscaled Art: redrawing {len(names)} pictures 4x with waifu2x (about 10 minutes the first time)...")
    for start in range(0, len(names), BATCH):
        chunk = {n: todo[n] for n in names[start:start + BATCH]}
        big = waifu2x.upscale_many(chunk, FACTOR)
        for name, image in big.items():
            file = name + ".png"
            (out / file).parent.mkdir(parents=True, exist_ok=True)
            (out / file).write_bytes(image.to_png())
            listing[name] = {"file": file, "sha256": digests[name], "size": [chunk[name].width, chunk[name].height],
                             "upscaled": [image.width, image.height]}
        _write(out, listing)
        say(f"Upscaled Art: {min(start + BATCH, len(names))} of {len(names)} done")
    _write(out, listing)
    return listing


def _write(folder: Path, listing: dict) -> None:
    (Path(folder) / LISTING).write_text(json.dumps(listing, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def _smaller(path: Path) -> bytes:
    """The PNG re-saved losslessly smaller (Pillow, optimize), checked pixel for pixel; else as it was."""
    from PIL import Image
    data = path.read_bytes()
    image = Image.open(io.BytesIO(data))
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    small = out.getvalue()
    if len(small) >= len(data):
        return data
    if Image.open(io.BytesIO(small)).tobytes() != image.tobytes():
        raise ValueError(f"re-saving changed {path}")
    return small


def bundle(made: Path, target: Path) -> dict:
    """Copies the art `build` made into the patcher's bundled folder `target` (replaced), each PNG made smaller
    without loss, with "png_sha256" and "png_size" added to the listing. Developer PC only (needs Pillow)."""
    from concurrent.futures import ProcessPoolExecutor
    made, target = Path(made), Path(target)
    listing = read_listing(made)
    if not listing:
        raise OSError(f"Upscaled Art: no {LISTING} in {made}.")
    if target.exists():
        shutil.rmtree(target)
    names = sorted(listing)
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(_smaller, [made / listing[n]["file"] for n in names], chunksize=4))
    for name, data in zip(names, results):
        entry = listing[name]
        (target / entry["file"]).parent.mkdir(parents=True, exist_ok=True)
        (target / entry["file"]).write_bytes(data)
        entry["png_sha256"] = hashlib.sha256(data).hexdigest()
        entry["png_size"] = len(data)
    _write(target, listing)
    return listing


def install(source: Path, target: Path) -> int:
    """Copies the bundled art in `source` to `target` (replaced), each file checked against its SHA-256. Returns
    how many pictures."""
    source, target = Path(source), Path(target)
    try:
        listing = json.loads((source / LISTING).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OSError(f"Upscaled Art: the bundled art is missing ({source}).") from exc
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for entry in listing.values():
        data = (source / entry["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["png_sha256"]:
            raise OSError(f"Upscaled Art: {entry['file']} is not the bundled file (SHA-256).")
        destination = target / entry["file"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    shutil.copyfile(source / LISTING, target / LISTING)
    return len(listing)
