"""HD Upscaled Art: makes Virtual Families 1's 4x art with waifu2x (patcher/vf1_upscaled_art.py; the picture kit's
build). Developer PC only: waifu2x-ncnn-vulkan in a tools\\waifu2x folder or $WAIFU2X_EXE, and Pillow.

Usage: python scripts/build_vf1_upscaled_art.py <vanilla game folder> <output folder>
       python scripts/build_vf1_upscaled_art.py --bundle <output folder>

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


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--bundle":
        listing = kit.bundle(Path(sys.argv[2]), vf1_upscaled_art.BUNDLED)
        total = sum(e["png_size"] for e in listing.values())
        print(f"{len(listing)} pictures, {total / 2**20:.0f} MB in {vf1_upscaled_art.BUNDLED}")
        return 0
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    listing = vf1_upscaled_art.build(Path(sys.argv[1]), Path(sys.argv[2]), lambda t: print(t, flush=True))
    print(f"{len(listing)} pictures in {sys.argv[2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
