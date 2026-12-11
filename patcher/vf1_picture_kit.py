"""Virtual Families 1's side of the picture kit (picture_kit: the Fish and Plant Tycoon Fix Patcher's src/picture_kit,
copied byte for byte into src/picture_kit; the owner, 2026-12-09: "all chats need to coordinate so they have the same
upscaling implementation, code etc!!!"). The kit is never edited here: everything Virtual Families 1's own is in
this module.

* Where the kit is: src/picture_kit in a source checkout; beside the patcher's modules in a release ("Virtual
  Families 1 Fun Patcher Files\\picture_kit", tools/package_release.py).
* Which styles the Picture tab offers (STYLES): the kit's three. Upscaled Art (kit v8, the LDW Ultimate HD Remaster;
  the owner, 2026-12-10) is shown as "HD Upscaled Art": the game's art redrawn 4x (vf1hdart.dll and the bundled art,
  vf1_upscaled_art.py), the AI 4K Filter its fallback. A style that is not offered is the AI 4K Filter (shown_style).
* HD Upscaled Art's art lossless (the default) or compressed (COMPRESSED_LABEL, the kit's HDCompressed=).
* The live preview's scene (kit v6, filter_preview's preview_scene hook) is vf1_picture_preview.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import picture_kit
except ImportError:                                   # a source checkout: the kit is in src/
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    import picture_kit

from picture_kit import filter_preview, styles  # noqa: E402,F401  (filter_preview: the Picture tab's live preview)

PictureError = picture_kit.PictureError
HD_LABEL = "HD Upscaled Art"
HD_ABOUT = ("The game's own art redrawn 4x by waifu2x and drawn into a 4x picture (LDW Ultimate HD Remaster). "
            "Pictures without such art (the people's whole-outfit sheets, toned skin, the lamps at night) and any "
            "computer that cannot draw it use the AI 4K Filter at the Strength below.")
STYLES = tuple((key, HD_LABEL, HD_ABOUT) if key == styles.UPSCALED_ART else (key, label, about)
               for key, label, about in styles.STYLES)
KEYS = tuple(s[0] for s in STYLES)
DEFAULT = styles.DEFAULT
HD_STYLE = styles.UPSCALED_ART
OWNERS_DEFAULT_STYLE = HD_STYLE   # the owner, 2026-12-10: "Owners defaults = 50% 4k filter + lossless art"
COMPRESSED_LABEL = styles.COMPRESSED_LABEL


def shown_style(style) -> str:
    """`style` when the Picture tab offers it; else the AI 4K Filter (the default)."""
    return style if style in KEYS else DEFAULT
