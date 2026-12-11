"""HD Upscaled Art: makes Virtual Families 1's 4x art with waifu2x (patcher/vf1_upscaled_art.py; the picture kit's
build). Developer PC only: waifu2x-ncnn-vulkan in a tools\\waifu2x folder or $WAIFU2X_EXE, and Pillow.

Usage: python scripts/build_vf1_upscaled_art.py <vanilla game folder> <output folder> [--upscaler module:function]
       python scripts/build_vf1_upscaled_art.py --bundle <output folder>
       python scripts/build_vf1_upscaled_art.py --skin <vanilla game folder>   (after --bundle)

The first form makes the art (an output folder from an earlier run is brought up to date: pictures whose source did
not change are kept); the second copies it losslessly smaller into patcher/payload/UpscaledArt with each file's
SHA-256 (the kit's bundle). The game folder is only read.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))

import vf1_upscaled_art  # noqa: E402
from picture_kit import upscaled_art as kit  # noqa: E402


WORKERS = 3   # the kit's bundle starts a process per core, each holding a 4x picture: too much memory here


def fits(size) -> bool:
    """Art the kit's DLL can read (upscaled_art.h ua_decode: at most 16384 a side and 64 Mi pixels); bigger art (the
    people's whole-outfit sheets) would never be used, so it is not shipped: those pictures are made from the screen."""
    w, h = size
    return w <= vf1_upscaled_art.MAX_SIDE and h <= vf1_upscaled_art.MAX_SIDE and w * h <= vf1_upscaled_art.MAX_PIXELS


def bundle(made: Path, target: Path) -> dict:
    """The kit's bundle (kit._smaller for each picture, the same listing and files), with WORKERS processes."""
    import hashlib
    import shutil
    from concurrent.futures import ProcessPoolExecutor
    listing = kit.read_listing(made)
    if not listing:
        raise OSError(f"HD Upscaled Art: no {kit.LISTING} in {made}.")
    too_big = sorted(n for n, e in listing.items() if not fits(e["upscaled"]))
    for name in too_big:
        print(f"not bundled (bigger than the kit reads): {name} {listing[name]['upscaled']}")
        del listing[name]
    if target.exists():
        shutil.rmtree(target)
    names = sorted(listing)
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(kit._smaller, [made / listing[n]["file"] for n in names], chunksize=2))
    for name, data in zip(names, results):
        entry = listing[name]
        (target / entry["file"]).parent.mkdir(parents=True, exist_ok=True)
        (target / entry["file"]).write_bytes(data)
        entry["png_sha256"] = hashlib.sha256(data).hexdigest()
        entry["png_size"] = len(data)
    kit._write(target, listing)
    return listing


def skin(game: Path) -> dict:
    """Skin Tones' data for the kit's toned art (patcher/vf1_skin_hd_data.py: hd_mask, hd_lut and hd_cells of every
    toned sheet), made from the game's sheets and the patcher's masks into the bundled art's images/ folder, beside
    each sheet's art, listed with SHA-256s in hd_skin.json. Made here once (about 3 minutes), not at every patch."""
    import hashlib
    import json
    import vf1_skin_hd_data
    import re
    files = vf1_skin_hd_data.hd_skin_files(Path(game) / "Images")
    listing = {}
    for name, data in sorted(files.items()):
        # the kit finds them by the art file's name less its last ".png" (upscaled_art.h ua_skin_file): the art of
        # "images/female_heads00.png" is "images/female_heads00.png.png", so its mask is
        # "images/hd_mask_female_heads00.png.png"; a sheet without art (too big for the kit) needs none
        found = re.match(r"^(hd_mask_|hd_lut_\d\d_|hd_cells_)(.+)(\.png|\.txt)$", name)
        sheet = found.group(2) + ".png"
        if not (vf1_upscaled_art.BUNDLED / "images" / f"{sheet}.png").is_file():
            continue
        rel = f"images/{found.group(1)}{sheet}{found.group(3)}"
        (vf1_upscaled_art.BUNDLED / rel).parent.mkdir(parents=True, exist_ok=True)
        (vf1_upscaled_art.BUNDLED / rel).write_bytes(data)
        listing[rel] = hashlib.sha256(data).hexdigest()
    (vf1_upscaled_art.BUNDLED / vf1_upscaled_art.SKIN_LISTING).write_text(
        json.dumps(listing, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return listing


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--skin":
        listing = skin(Path(sys.argv[2]))
        print(f"{len(listing)} skin data files in {vf1_upscaled_art.BUNDLED / 'images'}")
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "--bundle":
        listing = bundle(Path(sys.argv[2]), vf1_upscaled_art.BUNDLED)
        total = sum(e["png_size"] for e in listing.values())
        print(f"{len(listing)} pictures, {total / 2**20:.0f} MB in {vf1_upscaled_art.BUNDLED}")
        return 0
    upscale = None
    if len(sys.argv) == 5 and sys.argv[3] == "--upscaler":    # module:function, upscale({name: Image}, 4) -> {name: Image}
        import importlib
        module, _, function = sys.argv[4].partition(":")
        upscale = getattr(importlib.import_module(module), function)
        del sys.argv[3:]
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    listing = vf1_upscaled_art.build(Path(sys.argv[1]), Path(sys.argv[2]), lambda t: print(t, flush=True), upscale)
    print(f"{len(listing)} pictures in {sys.argv[2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
