"""The Picture tab: how a game's picture looks when Sharp Full Screen Picture is on and the window is bigger than the
game (the owner, 2026-12-08: three styles in every patcher), and the "Sharp Picture.ini" each patcher writes beside
its Sharp Picture DLL for it."""
from __future__ import annotations

AI_4K, PIXEL_SHARP, UPSCALED_ART = "ai-4k", "pixel-sharp", "upscaled-art"

STYLES = (                          # (ini value, label, what it does)
    (AI_4K, "AI 4K Filter", "The game's picture redrawn sharp and smooth by the AI 4K Filter as you play (the default)."),
    (PIXEL_SHARP, "Pixel-Sharp", "Each game pixel a crisp square block, only the seams softened: the original art, "
                                 "big."),
    (UPSCALED_ART, "Upscaled Art", "The game's art redrawn 4x by waifu2x and drawn into a 4x picture (falls back "
                                   "to the AI 4K Filter where the art is not available)."),
)
KEYS = tuple(s[0] for s in STYLES)
DEFAULT = AI_4K
TAB_INTRO = ("How each game's picture looks when Sharp Full Screen Picture is ticked and the window is bigger "
             "than the game. Patch again after a change.")
INI_NAME = "Sharp Picture.ini"
# The AI 4K Filter's Strength (kit v5; the owner, 2026-12-09): 0 = Pixel-Sharp, 100 = the full filter (the AI 4K
# Filter before v5, unchanged), the default 50 (the owner's pick: "50%"). "Strength=" in the ini, steps of 5;
# missing, bad, off the steps or out of range -> 50 (sharp_picture.h reads it the same way). The shader:
# lerp(pixel_sharp, ai4k, Strength / 100), in fit_columns.
STRENGTH_MIN, STRENGTH_MAX, STRENGTH_STEP, STRENGTH_DEFAULT = 0, 100, 5, 50
STRENGTH_LABEL = "Strength: lower keeps the original pixel art; higher is smoother (more AI look)"
# Upscaled Art's art as lossless (the default) or compressed DXT (kit v8; the owner, 2026-12-10: "Both: a setting",
# "Use that approach for all games and chats"): "HDCompressed=0|1" in the ini; off by default and in Owner's Defaults.
COMPRESSED_LABEL = "Compressed art (for weak computers)"


def style_or_default(style) -> str:
    return style if style in KEYS else DEFAULT


def strength_or_default(value) -> int:
    """A Strength as the ini holds it: a whole number 0..100 in steps of 5 (an int or its digits); else 50."""
    if isinstance(value, bool):
        return STRENGTH_DEFAULT
    if isinstance(value, str):
        value = value.strip()
        if not value.isascii() or not value.isdigit() or len(value) > 3:
            return STRENGTH_DEFAULT
        value = int(value)
    if not isinstance(value, int) or not STRENGTH_MIN <= value <= STRENGTH_MAX or value % STRENGTH_STEP:
        return STRENGTH_DEFAULT
    return value


def ini_text(style, stretch: bool, strength=STRENGTH_DEFAULT, compressed: bool = False) -> bytes:
    """The "Sharp Picture.ini" (CRLF, UTF-8): [Sharp Picture] Style=<style> Stretch=0|1 Strength=0..100
    HDCompressed=0|1."""
    newline = "\r\n"
    return (f"; Written by the patcher for Sharp Full Screen Picture (the Picture tab).{newline}"
            f"[Sharp Picture]{newline}Style={style_or_default(style)}{newline}Stretch={1 if stretch else 0}{newline}"
            f"Strength={strength_or_default(strength)}{newline}"
            f"HDCompressed={1 if compressed is True else 0}{newline}").encode("utf-8")
