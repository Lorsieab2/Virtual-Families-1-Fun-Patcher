"""HD Upscaled Art (LDW Ultimate HD Remaster): every picture of Virtual Families 1 (and every picture the patcher puts in
the game's Images folder) made 4x bigger by waifu2x, shipped as art and drawn by vf1hdart.dll in a 3200x2400 picture
(the picture kit, src/picture_kit/upscaled_art.py and native/common/upscaled_art.h).

The art is made once on the developer's PC (scripts/build_vf1_upscaled_art.py, waifu2x) and bundled losslessly smaller
(scripts/bundle_vf1_upscaled_art.py) into patcher/payload/UpscaledArt with upscaled_art.json listing each file's
SHA-256. Patching copies it to "Virtual Families 1 Patcher Files\\Upscaled Art", each file checked (install). The game
folder is only read.

Keys are the game's picture names as the loader is given them, lower case: "images/<file>" (the kit also looks up the
bare file name). A picture the patcher replaces (Custom Map Images, Glowing Collectables) is upscaled from the
patcher's picture, the one the game loads with those patches on (their default); with them off the game's own picture
is drawn and vf1hdart.dll finds its art does not fit, so that picture is made from the screen (never wrong).
"""
from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Callable

import vf1_picture_kit  # noqa: F401  (puts the kit on the path in a source checkout)
from picture_kit import upscaled_art as kit
from picture_kit.upscaled_art import EXTENSIONS, FOLDER, LISTING  # noqa: F401  (the kit's)

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "patcher" / "payload"
BUNDLED = ROOT / "assets" / "virtual_families_upscaled_art"   # the FP layout: assets/<game>_upscaled_art
DLL = "vf1hdart.dll"
REPLACING_SETTINGS = ("CustomMapImages", "GlowingCollectables")
MAX_SIDE, MAX_PIXELS = 16384, 64 << 20   # the art upscaled_art.h's ua_decode reads (bigger is never used)
SKIN_LISTING = "hd_skin.json"   # Skin Tones' hd_mask/hd_lut/hd_cells files beside the art (vf1_skin_hd_data.py)


def sources(game: Path) -> dict[str, bytes]:
    """{key: picture bytes}: the game's Images folder, then the pictures the patcher puts there (they win)."""
    out: dict[str, bytes] = {}
    images = Path(game) / "Images"
    for path in sorted(images.rglob("*")):
        if path.is_file() and path.suffix.lower() in EXTENSIONS:
            out[kit.key("images/" + path.relative_to(images).as_posix())] = path.read_bytes()
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    for setting in manifest["settings"]:
        if setting["id"] not in REPLACING_SETTINGS:
            continue
        for entry in setting.get("files", []):
            target = kit.key(entry["target"])
            if target.startswith("images/") and target.endswith(EXTENSIONS):
                out[target] = (PAYLOAD / entry["source"]).read_bytes()
    return out


def decode(name: str, data: bytes):
    """Any picture as the patcher's RGBA image (developer PC only: Pillow reads JPEG, GIF and BMP)."""
    from PIL import Image as PilImage
    from vf1_picture_image import Image
    with PilImage.open(io.BytesIO(data)) as picture:
        rgba = picture.convert("RGBA")
        return Image(rgba.width, rgba.height, bytearray(rgba.tobytes()))


def build(game: Path, out: Path, progress: Callable[[str], None] | None = None,
          upscale: Callable[[dict, int], dict] | None = None) -> dict:
    """Makes (or brings up to date) the 4x art in `out`; returns the listing. `upscale({name: Image}, factor) ->
    {name: Image}` is the upscaler, the one swappable part (the owner, 2026-12-11, may choose another model): the
    kit's waifu2x.upscale_many when not given."""
    if upscale is None:
        return kit.build(sources(game), out, decode, progress)
    import types
    stock = kit.waifu2x
    kit.waifu2x = types.SimpleNamespace(upscale_many=upscale)   # kit.build's only call into its upscaler
    try:
        return kit.build(sources(game), out, decode, progress)
    finally:
        kit.waifu2x = stock


def bundled_listing() -> dict:
    return kit.read_listing(BUNDLED)


def install_writes(source: Path = BUNDLED) -> dict[str, bytes]:
    """{path under the Patcher Files folder: bytes} of the bundled art ("Upscaled Art/<file>" and its listing), each
    file checked against its SHA-256 (the kit's install rule, as writes for the patch run)."""
    listing = kit.read_listing(source)
    if not listing:
        raise OSError(f"HD Upscaled Art: the bundled art is missing ({source}).")
    import hashlib
    out: dict[str, bytes] = {}
    for entry in listing.values():
        data = (Path(source) / entry["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["png_sha256"]:
            raise OSError(f"HD Upscaled Art: {entry['file']} is not the bundled file (SHA-256).")
        out[f"{FOLDER}/{entry['file']}"] = data
    out[f"{FOLDER}/{LISTING}"] = (Path(source) / LISTING).read_bytes()
    out.update(skin_writes(source))
    return out


def skin_writes(source: Path = BUNDLED) -> dict[str, bytes]:
    """{path under the Patcher Files folder: bytes} of Skin Tones' data for the toned art (hd_skin.json's files,
    beside each sheet's art, each checked against its SHA-256); none when the bundle holds none."""
    path = Path(source) / SKIN_LISTING
    if not path.is_file():
        return {}
    import hashlib
    out: dict[str, bytes] = {}
    for rel, sha in json.loads(path.read_text(encoding="utf-8")).items():
        data = (Path(source) / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise OSError(f"HD Upscaled Art: {rel} is not the bundled file (SHA-256).")
        out[f"{FOLDER}/{rel}"] = data
    out[f"{FOLDER}/{SKIN_LISTING}"] = path.read_bytes()
    return out
