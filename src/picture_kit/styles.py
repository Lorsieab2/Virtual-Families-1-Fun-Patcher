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


def style_or_default(style) -> str:
    return style if style in KEYS else DEFAULT


def ini_text(style, stretch: bool) -> bytes:
    """The "Sharp Picture.ini" (CRLF, UTF-8): [Sharp Picture] Style=<style> Stretch=0|1."""
    newline = "\r\n"
    return (f"; Written by the patcher for Sharp Full Screen Picture (the Picture tab).{newline}"
            f"[Sharp Picture]{newline}Style={style_or_default(style)}{newline}Stretch={1 if stretch else 0}{newline}"
            ).encode("utf-8")
