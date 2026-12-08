"""The skin tools ported from the Virtual Villagers patcher (docs/skin-tones/vv-tools.md): the adapter onto this
patcher's masks (skin_vf_marks), and the release gate's audit, contact sheets, sweeps and fixes on drawn sheets.
No game art: the shipped masks are read, never written (writes go to a temporary copy)."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")
pytest.importorskip("PIL")
_REPO = Path(__file__).resolve().parents[1]
_TOOLS = _REPO / "tools" if (_REPO / "tools" / "skin_vf_marks.py").is_file() else _REPO / "runtime" / "tools"
sys.path.insert(0, str(_TOOLS))
import skin_vf_marks as M  # noqa: E402
import skin_body_sweep as B  # noqa: E402
import skin_gate_audit as GA  # noqa: E402
import skin_head_sweep as HS  # noqa: E402
import skin_heads_full as V  # noqa: E402
import skin_release_gate as G  # noqa: E402
import skin_gate_cheeks_highlights_2026_12_07 as GC  # noqa: E402

SKIN, CLOTH, BLUE = (222, 170, 130, 255), (40, 90, 170, 255), (30, 60, 220, 255)
WHITE, PUPIL = (250, 250, 250, 255), (20, 15, 10, 255)


def _masks():
    info = json.loads((M.SHIPPED / "masks.json").read_text(encoding="utf-8"))
    return [e["sheet"][:-4] for e in info["masks"]] + [e["mask"][:-4] for e in info.get("holiday_masks", [])]


def test_every_shipped_mask_round_trips_byte_for_byte():
    """The adapter reads and writes the patcher's own mask pictures: re-encoding a shipped mask gives its bytes."""
    stems = _masks()
    assert stems
    for stem in stems:
        raw = (M.SHIPPED / f"{stem}.png").read_bytes()
        assert M.mask_png(M.read_mask(stem, M.SHIPPED)) == raw, stem


def test_sheets_match_the_patcher_layout():
    specs = {s["stem"]: s for s in M.sheets_of(M.SHIPPED)}
    heads = [s for s in specs.values() if s["kind"] == "heads"]
    assert heads and all(s["cell"] in ((56, 56), (99, 94)) for s in heads)
    assert all(s["big"] == s["stem"].startswith("bigheads") for s in heads)
    for s in specs.values():
        # bigheads are 4,710 tall: 50 rows of 94 and 10 spare pixels the game never shows
        assert s["cols"] * s["cell"][0] == s["width"], s["stem"]
        assert s["rows"] * s["cell"][1] <= s["height"] < (s["rows"] + 1) * s["cell"][1], s["stem"]
    assert specs["carrying"]["kind"] == "baby"


def test_write_mask_repins_a_copy_and_never_the_shipped_folder(tmp_path):
    before = {p.name: p.read_bytes() for p in M.SHIPPED.iterdir() if p.is_file()}
    marks = tmp_path / "marks"
    shutil.copytree(M.SHIPPED, marks)
    stem = next(s["stem"] for s in M.sheets_of(marks) if s["kind"] == "heads")
    values = M.read_mask(stem, marks)
    values[:4, :4] = 255
    png = M.write_mask(stem, values, marks)
    entry = next(e for e in json.loads((marks / "masks.json").read_text(encoding="utf-8"))["masks"]
                 if e["sheet"] == f"{stem}.png")
    assert entry["mask_sha256"] == hashlib.sha256(png).hexdigest()
    assert entry["skin_pixels"] == int((values > 0).sum())
    assert np.array_equal(M.read_mask(stem, marks), values)
    assert {p.name: p.read_bytes() for p in M.SHIPPED.iterdir() if p.is_file()} == before


def test_full_marks_and_part_shares():
    alpha = np.array([[255, 128, 0, 255]], np.uint8)
    values = np.array([[100, 128, 255, 255]], np.uint8)
    # 100 of 255 is part skin; 128 on a half-clear pixel is whole skin (share 255); the clear pixel never counts
    assert M.part_shares(values, alpha) == 1
    assert M.full_marks(values > 0, alpha).tolist() == [[255, 255, 0, 255]]


def _face(size=56):
    """A drawn head cell: a skin oval, two eyes (a white with a dark pupil), a blue bead on the cheek."""
    cell = np.zeros((size, size, 4), np.uint8)
    yy, xx = np.mgrid[0:size, 0:size]
    face = ((yy - size / 2) / (size * 0.4)) ** 2 + ((xx - size / 2) / (size * 0.33)) ** 2 <= 1
    cell[face] = SKIN
    for x0 in (17, 32):
        cell[24:28, x0:x0 + 6] = WHITE
        cell[25:27, x0 + 2:x0 + 4] = PUPIL
    return cell, face


def test_heads_full_takes_the_eye_whites_out():
    cell, face = _face()
    eyes = V.eye_whites(M.lab(cell), cell[..., 3] > 0)
    assert eyes[24:28, 17:23].sum() >= 16 and not eyes[40:44, 26:30].any()


def test_gate_audit_flags_a_hole_and_an_odd_hue():
    cell, face = _face()
    cell[38:40, 30:32] = BLUE                     # a blue bead, marked as skin: c_odd
    values = np.where(face, 255, 0).astype(np.uint8)
    values[24:28, 17:39] = 0                      # the eyes are out
    values[33:35, 22:24] = 0                      # a hole of skin left untoned: a_in
    spec = {"stem": "drawn", "kind": "heads", "cell": (56, 56), "big": False}
    cells, d_part, _flag = GA.audit_sheet(spec, cell, values)
    (c,) = cells
    assert c["a_in"] >= 4 and c["c_odd"] >= 1 and d_part == 0
    assert GA.box_of(c) == "red"
    assert GA.box_of(dict(c, a_in=0, b_eye=0, b_brow=0, b_lip=0, c_odd=0, c_bleed=5)) == "yellow"


def test_contact_sheet_draws_the_red_box_on_the_ebony_strip(tmp_path):
    cell, face = _face()
    art = np.concatenate([cell, cell], 1)
    spec = {"stem": "drawn", "kind": "heads", "cell": (56, 56), "big": False}
    (path,) = GA.contact_sheets(spec, [art, art, art], {("drawn", 0, 1): "red"}, tmp_path)
    from PIL import Image
    pic = np.array(Image.open(path).convert("RGB"))
    z = 3
    y = 22 + 2 * 56 * z + 4                       # the Ebony strip's top edge, frame 1's box
    x = 70 + 56 * z
    assert tuple(pic[y, x + 10]) == (255, 0, 0)
    assert tuple(pic[y, 70 + 10]) != (255, 0, 0)  # frame 0 has no box
    assert path.parent == tmp_path / M.GAME


def test_body_specks_fill_a_light_speck_inside_the_skin():
    a = np.zeros((20, 20, 4), np.uint8)
    a[2:18, 2:18] = SKIN
    a[9, 9] = (240, 200, 165, 255)               # a lighter speck, left out of the mask
    new = np.zeros((20, 20), bool)
    new[2:18, 2:18] = True
    new[9, 9] = False
    assert B.specks(a, M.lab(a), new, (20, 20)) == 1 and new[9, 9]


def test_vv_only_lists_are_empty_here():
    """VV's owner-ruled cells and rows are kept for reference only: none apply to a Virtual Families sheet."""
    assert G.ITEMS == {} and GC.SHEETS == {} and B.BODY_SHEETS == {} and B.HAND == {}
    assert HS.PATCHES == {} and HS.BANDS == set() and HS.R.ROWS == {}
    assert G.VV_ITEMS and B.VV_BODY_SHEETS and HS.VV_PATCHES


def test_head_families_pair_young_and_old_heads():
    for stem in HS.SHEETS:
        fam = HS.family(stem)
        assert stem in fam and len(fam) == 2, (stem, fam)
