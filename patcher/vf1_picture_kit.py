"""Virtual Families 1's side of the picture kit (picture_kit: the Fish and Plant Tycoon Fix Patcher's src/picture_kit,
copied byte for byte into src/picture_kit; the owner, 2026-12-09: "all chats need to coordinate so they have the same
upscaling implementation, code etc!!!"). The kit is never edited here: everything Virtual Families 1's own is in
this module.

* Where the kit is: src/picture_kit in a source checkout; beside the patcher's modules in a release ("Virtual
  Families 1 Fun Patcher Files\\picture_kit", tools/package_release.py).
* Which styles the Upscaling tab offers (STYLES): the kit's, less Upscaled Art. The owner put all upscaling on hold
  (2026-12-09: "hold on the upscale work until I say so"), so Upscaled Art is not offered, and a style that is not
  offered (an older "upscaled-art" choice among them) is the AI 4K Filter (shown_style).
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

from picture_kit import filter_preview, styles  # noqa: E402,F401  (filter_preview: the Upscaling tab's live preview)

PictureError = picture_kit.PictureError
STYLES = tuple(s for s in styles.STYLES if s[0] != styles.UPSCALED_ART)
KEYS = tuple(s[0] for s in STYLES)
DEFAULT = styles.DEFAULT


def shown_style(style) -> str:
    """`style` when the Upscaling tab offers it; else the AI 4K Filter (the default)."""
    return style if style in KEYS else DEFAULT
