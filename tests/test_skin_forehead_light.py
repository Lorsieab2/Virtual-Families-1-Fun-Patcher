"""Skin Tones: the light pixels on the foreheads are skin (the owner, 2026-12-10: "fix the light pixels on the
foreheads. the eye whites are already correct so the rest of the light pixels are skin").

tools/skin_masks_from_descriptions.py's FOREHEAD LIGHT pass: forehead_light() finds the light, cream or white pixels on
a forehead, a hairline gap, between the brows or on the bridge of the nose, from the anatomy (the face's skin around
them, the eye whites and the eyes' boxes, the hair); only those of the reviewed list FOREHEAD_LIGHT are toned.  The
unit tests need nothing; the pinned cells need VF1_VANILLA_DIR (a copy of the vanilla game, only read) and skip
without it."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
pytest.importorskip("scipy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import skin_masks_from_descriptions as D  # noqa: E402

MASKS = ROOT / "patcher" / "payload" / "SkinMasks"
HEADS = ("male_heads00", "male_heads10", "female_heads00", "female_heads10", "bigheads00", "bigheads10")
# the reviewed list, per sheet: (cells, pixels)
LISTED = {"male_heads00": (20, 33), "male_heads10": (33, 139), "female_heads00": (25, 35),
          "female_heads10": (25, 38), "bigheads00": (32, 108), "bigheads10": (26, 69)}
# cells whose every forehead light pixel was reviewed as skin: after the pass none is left untoned
WHOLE = (("bigheads00", 18, 0), ("bigheads00", 33, 0), ("bigheads10", 13, 1), ("male_heads10", 6, 5),
         ("male_heads10", 2, 6), ("female_heads00", 12, 2), ("female_heads10", 16, 11), ("male_heads00", 1, 2))

SKIN = (230, 190, 150, 255)
LIGHT = (255, 250, 235, 255)
WHITE = (255, 255, 255, 255)
PUPIL = (20, 15, 10, 255)
HAIR = (40, 25, 15, 255)


# ---- the list -------------------------------------------------------------------------------------------------------

def test_the_list_is_the_reviewed_one():
    table = D.FOREHEAD_LIGHT["VF1"]
    for sheet, (cells, pixels) in LISTED.items():
        mine = {k: v for k, v in table.items() if k[0] == sheet}
        assert len(mine) == cells, sheet
        assert sum(len(v.split()) for v in mine.values()) == pixels, sheet
    assert {k[0] for k in table} == set(HEADS)
    assert "VF2" not in D.FOREHEAD_LIGHT          # VF2's heads are its own; nothing is listed for them here


def test_listed_pixels_are_in_their_cells():
    for (sheet, r, c), text in D.FOREHEAD_LIGHT["VF1"].items():
        cols, rows, kind = D.LAYOUT[sheet]
        assert kind == "head" and 0 <= r < rows and 0 <= c < cols
        h, w = (94, 99) if sheet.startswith("bigheads") else (56, 56)
        m = D.forehead_listed("VF1", sheet, r, c, (h, w))
        assert m.sum() == len(text.split())


# ---- the rule, on a drawn head --------------------------------------------------------------------------------------

def _head():
    """A 56 x 56 head: hair on top, a face below it, two eyes (white with a pupil) and a mouth line."""
    a = np.zeros((56, 56, 4), np.uint8)
    a[8:50, 10:46] = SKIN
    a[8:18, 10:46] = HAIR
    for x0 in (16, 32):
        a[28:32, x0:x0 + 8] = WHITE
        a[29:31, x0 + 3:x0 + 5] = PUPIL
    return a, _skin(a)


def _skin(a):
    """The drawn head's mask: its skin colour only (a light speck drawn on it is untoned)."""
    return (a[..., 3] > 0) & (a[..., :3] == SKIN[:3]).all(-1)


def test_a_light_speck_on_the_forehead_and_one_between_the_eyes_are_found():
    a, skin = _head()
    a[22, 27] = LIGHT                                          # the forehead, above the eyes
    a[30, 28] = LIGHT                                          # the bridge of the nose, between the eyes
    skin = _skin(a)
    found = D.forehead_light(a, a, skin, skin)
    assert found[22, 27] and found[30, 28]


def test_never_an_eye_white_its_rim_the_hair_or_below_the_eyes():
    a, skin = _head()
    a[27, 19] = LIGHT                                          # the rim just above an eye white
    a[40, 27] = LIGHT                                          # the mouth's place, below the eyes
    a[14:18, 30:34] = WHITE                                    # a white streak in the hair, down to the hairline
    a[18, 31] = LIGHT                                          # a speck beside that streak, at the hairline
    skin = _skin(a)
    found = D.forehead_light(a, a, skin, skin)
    assert not found[27, 19] and not found[40, 27] and not found[18, 31]
    assert not (found & D.eye_whites(a, skin)).any()


def test_a_white_speck_that_grays_with_age_is_hair_on_an_old_head():
    young, _ = _head()
    old = young.copy()
    old[22, 27] = (250, 250, 250, 255)                         # hueless on the old head, skin-coloured on the young
    skin = _skin(old)
    assert not D.forehead_light(old, young, skin, skin, old=True)[22, 27]
    assert D.forehead_light(old, old, skin, skin, old=True)[22, 27]   # the same in both drawings: a forehead speck


# ---- the shipped masks (the vanilla art) -----------------------------------------------------------------------------

def _load(vanilla_dir, sheet):
    art = np.array(Image.open(vanilla_dir / "Images" / f"{sheet}.png").convert("RGBA"))
    mask = np.array(Image.open(MASKS / f"{sheet}.png").convert("L"))[:art.shape[0], :art.shape[1]] > 0
    return art, mask & (art[..., 3] > 0)


def test_every_listed_pixel_is_toned_and_none_is_an_eye_white(vanilla_dir):
    for sheet in HEADS:
        art, mask = _load(vanilla_dir, sheet)
        for (s, r, c), _text in D.FOREHEAD_LIGHT["VF1"].items():
            if s != sheet:
                continue
            sl = D.cell(art, sheet, r, c)
            listed = D.forehead_listed("VF1", sheet, r, c, mask[sl].shape)
            assert mask[sl][listed].all(), (sheet, r, c)
            assert not (listed & D.eye_whites(art[sl], mask[sl])).any(), (sheet, r, c)


@pytest.mark.parametrize("sheet,row,col", WHOLE)
def test_no_light_untoned_pixel_is_left_on_these_foreheads(vanilla_dir, sheet, row, col):
    """On these cells every light, cream or white pixel on the forehead, at the hairline, between the brows and on the
    bridge of the nose, outside the eye whites, is toned (the shipped mask stands for the workbench's own here)."""
    art, mask = _load(vanilla_dir, sheet)
    pair_name = sheet[:-2] + ("10" if sheet.endswith("00") else "00")
    pair = np.array(Image.open(vanilla_dir / "Images" / f"{pair_name}.png").convert("RGBA"))
    sl = D.cell(art, sheet, row, col)
    left = D.forehead_light(art[sl], pair[sl], mask[sl], mask[sl], old=sheet.endswith("10"))
    assert not left.any(), list(zip(*np.nonzero(left)))
    assert D.forehead_listed("VF1", sheet, row, col, mask[sl].shape).any()
