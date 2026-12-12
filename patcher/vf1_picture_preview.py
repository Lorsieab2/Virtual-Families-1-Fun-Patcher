"""The Upscaling tab's preview scene (the picture kit's filter_preview.py hook, preview_scene; kit v6): Virtual Families
1's Details screen with one family member, at the game's own 800x600, drawn at run time from the player's game folder
(read only; no game art ships with the patcher). The owner, 2026-12-09: "make the pic a screenshot of the details
screen with a villager on it! for each individual games"; "for vf: use the details screen for vf1 and vf2 depending on
the game / separate pics for each game".

Drawn as the game draws its Details screen (theVillagerScene 0x44B890), from its own pictures only:
  * the background VD_BG_2.jpg, whole at (0, 0) (0x44B8A5), decoded as the game's libjpeg decodes it;
  * the five bars by the game's bar painter (0x44EEA0; vf1_art_meters.painter_draws) at fixed values;
  * the family member's portrait as the Picture Studio draws it (vf1_people_pictures.portrait_plan) at the point the
    Details screen hands the portrait drawer (0x486B60): (123, 194);
  * the name, centered, in Segoe UI Bold 24 and the age in Segoe UI Bold 18 (vf1_art_fonts), where the game puts them.
The focus (what the preview opens on) is the portrait.
"""
from __future__ import annotations

from pathlib import Path

import vf1_art_fonts as fonts
import vf1_art_meters as meters
import vf1_game_art as ga
import vf1_people_pictures as people
import vf1_picture_image as pi

SIZE = (800, 600)
PORTRAIT_AT = (123, 194)                    # 0x44B890 -> 0x486B60
PERSON = people.Person(female=True, age=33 * 20, head=37, body=7)
NAME, NAME_AT = "Rosalie", (127, 234)       # centered at x, Segoe UI Bold 24
AGE, AGE_AT = "33", (144, 327)              # left, Segoe UI Bold 18
BARS = {9: 60, 10: 80, 8: 90, 11: 70, 12: 65}   # Progress, Happiness, Health, Fed, Energy: percent


def _text(files: ga.GameFiles, screen: pi.Image, font: str, text: str, x: int, y: int, centered: bool) -> None:
    layers = fonts.text_layers(files, font, text, 0, 0, fonts.WHITE)
    width = max(layer.x + (layer.rect[2] - layer.rect[0]) for layer in layers)
    screen.draw(fonts.render_text(files, layers), x - width // 2 if centered else x, y)


def details_screen(folder) -> tuple[pi.Image, tuple[int, int, int, int]]:
    """The Details screen (800x600 RGBA) and the portrait's box (x, y, w, h). Raises when the files cannot be read."""
    files = ga.GameFiles(Path(folder))
    problem = files.problem()
    if problem:
        raise pi.PictureError(problem)
    screen = files.image(meters.DETAILS_BG).copy()
    if (screen.width, screen.height) != SIZE:
        raise pi.PictureError(f"{meters.DETAILS_BG} is not {SIZE[0]}x{SIZE[1]}")
    for kind, p in BARS.items():
        for call in meters.painter_draws(kind, meters.painter_value(kind, p)):
            screen.draw(pi.game_layer(files.image(call.file), tuple(call.rect), call.scale, call.alpha), call.x,
                        call.y)
    art = people.Art(Path(folder))
    left = top = 10 ** 9
    right = bottom = -10 ** 9
    for call in people.portrait_plan(art, PERSON, 0):
        piece = people.layer(art, call)
        x, y = PORTRAIT_AT[0] + call.x, PORTRAIT_AT[1] + call.y
        screen.draw(piece, x, y)
        if piece.width and piece.height:
            left, top = min(left, x), min(top, y)
            right, bottom = max(right, x + piece.width), max(bottom, y + piece.height)
    _text(files, screen, "SegoeUiBold24", NAME, *NAME_AT, centered=True)
    _text(files, screen, "SegoeUiBold18", AGE, *AGE_AT, centered=False)
    if right <= left:
        raise pi.PictureError("the portrait drew nothing")
    return screen, (left, top, right - left, bottom - top)


def preview_scene(game_folder):
    """(frame, focus) for the Upscaling tab's preview, or None when there is no folder. Raises when the folder's
    pictures cannot be read (the pane then shows the kit's test picture)."""
    if not game_folder:
        return None
    return details_screen(game_folder)
