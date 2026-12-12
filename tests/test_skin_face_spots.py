"""Skin Tones: every light spot on a face is skin (the owner, 2026-12-11: "Make sure all light spots are covered on
the face!!!", "Look at the hair color first and note its shape." and "use learning to paint the right pixels!!!").

tools/skin_face_spots.py: the reviewed list FACE_SPOTS (tools/skin_face_spots_list.py) of the light face pixels
the by-eye review kept as skin; skin_masks_from_descriptions.py tones them, tools/vf1_skin_masks.py keeps them from
the eye-white and old-head rules.  The unit tests need nothing; the shipped-mask tests need VF1_VANILLA_DIR (a copy
of the vanilla game, only read) and skip without it."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
ndimage = pytest.importorskip("scipy.ndimage")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import skin_face_spots as FS  # noqa: E402
import skin_masks_from_descriptions as D  # noqa: E402

MASKS = ROOT / "patcher" / "payload" / "SkinMasks"
HEADS = ("male_heads00", "male_heads10", "female_heads00", "female_heads10", "bigheads00", "bigheads10")
# the reviewed list, per sheet: (cells, pixels)
LISTED = {"male_heads00": (121, 294), "male_heads10": (99, 215), "female_heads00": (111, 211),
          "female_heads10": (119, 213), "bigheads00": (117, 332), "bigheads10": (101, 257)}
# cells the review kept whole: no warm light pixel with toned skin on all 8 sides is left untoned on them
WHOLE = (("male_heads00", 11, 0), ("male_heads00", 12, 0), ("male_heads10", 27, 11), ("male_heads10", 1, 6),
         ("female_heads00", 5, 0), ("female_heads00", 43, 9), ("female_heads10", 30, 9), ("female_heads10", 16, 10),
         ("bigheads00", 23, 0), ("bigheads00", 16, 1), ("bigheads10", 23, 0), ("bigheads10", 1, 3))


def _size(sheet):
    return (94, 99) if sheet.startswith("bigheads") else (56, 56)


# ---- the list -------------------------------------------------------------------------------------------------------

def test_the_list_is_the_reviewed_one():
    table = FS.FACE_SPOTS["VF1"]
    for sheet, (cells, pixels) in LISTED.items():
        mine = {k: v for k, v in table.items() if k[0] == sheet}
        assert len(mine) == cells, sheet
        assert sum(len(FS.pixels(v)) for v in mine.values()) == pixels, sheet
    assert {k[0] for k in table} == set(HEADS)
    assert "VF2" not in FS.FACE_SPOTS          # VF2's heads are its own; nothing is listed for them here


def test_listed_pixels_are_in_their_cells_once():
    for (sheet, r, c), text in FS.FACE_SPOTS["VF1"].items():
        cols, rows, kind = D.LAYOUT[sheet]
        assert kind == "head" and 0 <= r < rows and 0 <= c < cols
        pts = FS.pixels(text)
        assert len(set(pts)) == len(pts), (sheet, r, c)
        h, w = _size(sheet)
        assert all(0 <= x < w and 0 <= y < h for x, y in pts), (sheet, r, c)
        assert FS.listed("VF1", sheet, r, c, (h, w)).sum() == len(pts)


def test_the_entries_read_back_as_written():
    pts = [(3, 5), (4, 5), (5, 5), (9, 5), (2, 7)]
    text = FS.text_of(pts)
    assert text == "5:3-5,9 7:2"
    assert sorted(FS.pixels(text)) == sorted(pts)
    for text in FS.FACE_SPOTS["VF1"].values():
        assert FS.text_of(FS.pixels(text)) == text


def test_the_list_never_overlaps_the_forehead_list():
    for key, text in FS.FACE_SPOTS["VF1"].items():
        sheet, r, c = key
        h, w = _size(sheet)
        assert not (FS.listed("VF1", sheet, r, c, (h, w)) & D.forehead_listed("VF1", sheet, r, c, (h, w))).any(), key


# ---- the shipped masks (the vanilla art) -----------------------------------------------------------------------------

def _load(vanilla_dir, sheet):
    art = np.array(Image.open(vanilla_dir / "Images" / f"{sheet}.png").convert("RGBA"))
    mask = np.array(Image.open(MASKS / f"{sheet}.png").convert("L"))[:art.shape[0], :art.shape[1]] > 0
    return art, mask & (art[..., 3] > 0)


def test_every_listed_pixel_is_toned_and_none_is_an_eye_white(vanilla_dir):
    for sheet in HEADS:
        art, mask = _load(vanilla_dir, sheet)
        for (s, r, c) in FS.FACE_SPOTS["VF1"]:
            if s != sheet:
                continue
            sl = D.cell(art, sheet, r, c)
            listed = FS.listed("VF1", sheet, r, c, mask[sl].shape)
            assert mask[sl][listed].all(), (sheet, r, c)
            assert not (listed & D.eye_whites(art[sl], mask[sl])).any(), (sheet, r, c)


def _warm_light_left(art, mask):
    """Untoned opaque pixels, light (OKLab L 0.6+) and warm (chroma 0.035+, hue 50-115 degrees), with toned skin on
    all 8 sides: a light spot inside the skin."""
    lab = D.oklab(art[..., :3])
    C = np.hypot(lab[..., 1], lab[..., 2])
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    sides = ndimage.convolve(mask.astype(int), np.ones((3, 3), int), mode="constant") - mask.astype(int)
    return (art[..., 3] > 0) & ~mask & (lab[..., 0] >= 0.6) & (C >= 0.035) & (hue >= 50) & (hue <= 115) & (sides == 8)


@pytest.mark.parametrize("sheet,row,col", WHOLE)
def test_no_warm_light_spot_is_left_inside_these_faces(vanilla_dir, sheet, row, col):
    art, mask = _load(vanilla_dir, sheet)
    sl = D.cell(art, sheet, row, col)
    left = _warm_light_left(art[sl], mask[sl])
    assert not left.any(), list(zip(*np.nonzero(left)))
    assert FS.listed("VF1", sheet, row, col, mask[sl].shape).any()
