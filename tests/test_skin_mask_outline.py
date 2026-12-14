"""Skin Tones: the skin's see-through outline is skin (the owner, 2026-12-13: every light skin pixel gets toned, except
eyes, brows, lips and hair).

The workbench's masks carry the art's own alpha, and the 1-bit masks shipped before kept a pixel of alpha 128 or more,
so the faint (alpha 1..254) skin-coloured edge pixels round the arms, legs, hands and faces were left untoned: light
dots round the skin on a dark tone, with HD off too (the girl's green striped dress, highrez_bodies_final2 row 8,
column 1: the arm's outer outline and its inner edge by the dress).  tools/vf1_skin_masks.py's outline_skin() adds
them, last of all, on every sheet, as MASK_OUTLINE (254) in the 8-bit masks: toned wholly, but never counted in a
person's colour (the VF main PC, 2026-12-13: the outline must not change the colour of the rest of the skin), by
patcher/vf1_skin_art.py's Band.counted and vf1skin.dll's Counted alike.  The unit tests need nothing; the
shipped-mask tests need VF1_VANILLA_DIR (a copy of the vanilla game, only read) and skip without it."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import vf1_skin_masks as M  # noqa: E402

MASKS = ROOT / "patcher" / "payload" / "SkinMasks"
SKIN, SHADE, LIGHT = (236, 190, 150), (196, 146, 104), (255, 229, 152)
GREEN, BROWN_HAIR, WHITE, LIP = (60, 120, 40), (70, 45, 25), (250, 248, 240), (200, 60, 70)


def _cell(size=24):
    """A cell with an opaque skin square in its middle (rows and columns 6..17) and nothing else."""
    art = np.zeros((size, size, 4), np.uint8)
    art[6:18, 6:18] = SKIN + (255,)
    art[6:18, 6] = SHADE + (255,)                      # some shading, so the skin has a darker side
    skin = np.zeros((size, size), bool)
    skin[6:18, 6:18] = True
    return art, skin


def test_a_faint_skin_coloured_outline_is_added_two_pixels_deep():
    art, skin = _cell()
    art[6:18, 18] = LIGHT + (49,)                      # a light, faint edge (the reported (103,66) is this colour)
    art[6:18, 19] = SHADE + (20,)                      # and a fainter outline past it
    out = M.outline_skin(art, skin, 24, 24, head=False)
    assert out[6:18, 18].all() and out[6:18, 19].all()
    assert (out & ~skin).sum() == 24 and (out | ~skin).all()        # only adds, and only those


def test_an_edge_by_the_cloth_or_of_another_hue_or_too_dark_stays_out():
    art, skin = _cell()
    art[6:18, 18:21] = GREEN + (255,)                  # a green sleeve right of the arm
    art[4, 6:18] = GREEN + (60,)                       # a faint green edge above it
    art[18, 6:18] = (40, 30, 20, 40)                   # the dark drawn outline below it
    art[6:18, 5] = (30, 30, 30, 60)                    # a hueless grey one left of it
    out = M.outline_skin(art, skin, 24, 24, head=False)
    assert (out == skin).all()


def test_the_edge_where_the_skin_meets_the_cloth_is_the_cloths():
    art, skin = _cell()
    art[6:18, 19:22] = (170, 120, 80, 255)             # tan cloth beside the arm, one faint pixel between
    art[6:18, 18] = (172, 122, 82, 90)                 # the blend, of the cloth's colour
    out = M.outline_skin(art, skin, 24, 24, head=False)
    assert not out[6:18, 18].any()


def test_on_a_head_an_eyes_white_the_lips_and_a_brow_never_join_and_hair_stays_out():
    art, skin = _cell()
    art[8, 18] = WHITE + (90,)                         # an eye's white at a profile's edge
    art[14, 18] = LIP + (90,)                          # the lips
    art[10, 18] = (120, 85, 55, 90)                    # a brow's end: far darker than the face
    art[2:6, 6:18] = BROWN_HAIR + (255,)               # hair over the head, its faint edge on the face
    art[5, 6:18] = (150, 110, 80, 70)
    for head in (True, False):
        out = M.outline_skin(art, skin, 24, 24, head=head)
        assert not out[5, 6:18].any()                  # the hair's edge, nearer the hair than the skin
    out = M.outline_skin(art, skin, 24, 24, head=True)
    assert not out[8, 18] and not out[14, 18] and not out[10, 18]
    assert (out == skin).all()


def test_it_stays_in_its_cell_and_where_it_may_be():
    art, skin = _cell()
    wide_art = np.zeros((24, 40, 4), np.uint8)         # two cells 20 wide: the skin's right edge at column 17
    wide_art[:, :24] = art
    wide_art[6:18, 18:21] = LIGHT + (49,)              # a faint run to the cell's edge and one column past it
    wide = np.zeros((24, 40), bool)
    wide[:, :24] = skin
    out = M.outline_skin(wide_art, wide, 20, 24, head=False)
    assert out[6:18, 18:20].all() and not out[:, 20:].any()
    out = M.outline_skin(wide_art, wide, 20, 24, head=False, allowed=np.zeros((24, 40), bool))
    assert (out == wide).all()


def test_the_outline_reaches_no_further_than_the_skins_colours_round_it():
    art, skin = _cell()
    art[6:18, 18:24] = LIGHT + (49,)                   # a faint run six pixels out
    out = M.outline_skin(art, skin, 24, 24, head=False)
    assert out[6:18, 18:21].all() and not out[:, 21:].any()   # OUTLINE_REACH (3) past the opaque skin


def test_the_outline_is_deterministic():
    art, skin = _cell()
    art[6:18, 18] = LIGHT + (49,)
    art[18, 6:18] = SKIN + (30,)
    a = M.outline_skin(art, skin, 24, 24, head=False)
    b = M.outline_skin(art.copy(), skin.copy(), 24, 24, head=False)
    assert (a == b).all()


# ---- the shipped masks -------------------------------------------------------------------------------------------

def _load(vanilla_dir, name):
    Image.MAX_IMAGE_PIXELS = None
    art = np.array(Image.open(vanilla_dir / "Images" / name).convert("RGBA"))
    return art, _values(name) > 0


def _values(name):
    """The shipped mask of sheet `name`, 0..255 a pixel (numpy, the sheet's shape)."""
    w, h, rows = M.read_mask_values((MASKS / name).read_bytes())
    return np.frombuffer(b"".join(rows), np.uint8).reshape(h, w)


def untoned_outline(vanilla_dir, name):
    """Each untoned skin-coloured outline pixel of the shipped mask of sheet `name` (bool, the sheet's shape)."""
    import skin_masks_from_descriptions as D
    art, mask = _load(vanilla_dir, name)
    cell_w, cell_h, head, allowed = M.outline_layout(name, mask.shape[1], mask.shape[0])
    if head:                                           # the stock eye-white pixels the reviewed list put back
        allowed = ~D.eyes_sheet(name[:-4], mask.shape)[1]
    return M.outline_candidates(art, mask, cell_w, cell_h, head, allowed)


@pytest.mark.parametrize("name", [s[0] for s in M.SHEETS])
def test_no_skin_coloured_outline_pixel_is_left_untoned(vanilla_dir, name):
    """No part see-through pixel that touches the toned skin and has the skin's colour (outline_candidates: the
    skin's hue, no darker than its darkest shading, nearer the skin's colours round it than any other's) is left out
    of a shipped mask.  The masks before 2026-12-13 left 31,404 in all after the outline's every pass
    (highrez_bodies_final2 alone 2,760)."""
    left = untoned_outline(vanilla_dir, name)
    ys, xs = np.nonzero(left)
    assert not left.any(), f"{name}: {len(ys)} untoned, e.g. {list(zip(xs.tolist(), ys.tolist()))[:10]} (x, y)"


# the girl's green striped dress, highrez_bodies_final2 row 8, column 1 (the cell starts at x 164, y 1312): the
# faint outline pixels of her arm the main PC found untoned, cell-relative (x, y)
DRESS_CELL = (164, 1312)
DRESS_OUTLINE = ([(108, 53), (109, 57), (109, 58)] + [(110, y) for y in (61, 62, 63)]
                 + [(111, y) for y in range(70, 74)] + [(110, y) for y in range(76, 80)]
                 + [(111, y) for y in range(84, 91)])
DRESS_INNER_EDGE = [(103, 65), (103, 66), (103, 67), (103, 70), (103, 71), (103, 72), (104, 74), (104, 75), (104, 76),
                    (105, 77)]


def test_the_dress_arms_faint_outline_is_in_the_mask_as_the_outline():
    values = _values("highrez_bodies_final2.png")
    x0, y0 = DRESS_CELL
    assert [values[y0 + y, x0 + x] for x, y in DRESS_OUTLINE + DRESS_INNER_EDGE] == \
        [M.MASK_OUTLINE] * len(DRESS_OUTLINE + DRESS_INNER_EDGE)
    assert not values[y0 + 66, x0 + 100] and not values[y0 + 75, x0 + 101]     # the dress stays the game's own


def test_the_dress_arms_faint_outline_is_toned(vanilla_dir):
    import vf1_skin_art as A
    art, mask = _load(vanilla_dir, "highrez_bodies_final2.png")
    x0, y0 = DRESS_CELL
    for x, y in DRESS_OUTLINE + DRESS_INNER_EDGE:
        assert 0 < art[y0 + y, x0 + x, 3] < 255, (x, y)            # see-through on the art
        assert mask[y0 + y, x0 + x], (x, y)
        assert A.share(M.MASK_OUTLINE, int(art[y0 + y, x0 + x, 3])) == 255, (x, y)   # wholly toned
    assert tuple(art[y0 + 66, x0 + 103, :3]) == (255, 229, 152)     # the two light ones the owner saw
    assert tuple(art[y0 + 75, x0 + 104, :3]) == (255, 235, 156)
    # the dress beside the arm and its straps stay the game's own
    assert not mask[y0 + 66, x0 + 100] and not mask[y0 + 75, x0 + 101]


# ---- the recolour: the outline is toned but never counted -------------------------------------------------------
# The VF main PC, 2026-12-13: adding the faint edge pixels must not change the colour of the rest of the skin.  The
# person's percentiles and middle (patcher/vf1_skin_art.py Band.counted, vf1skin.cpp Counted) leave out a pixel the
# mask marks MASK_OUTLINE, on every sheet.

def _band(faint: bool):
    """One 6 x 4 picture: 16 opaque skin pixels of four lightnesses, and with `faint` 6 dark see-through edge pixels."""
    rows = [[(236, 190, 150, 255)] * 6, [(214, 168, 128, 255)] * 6, [(250, 214, 176, 255)] * 6,
            [(140, 100, 66, 40 if faint else 0)] * 6]
    rows[0][0] = rows[0][5] = rows[1][0] = rows[1][5] = (180, 132, 94, 255)
    data = bytes(v for row in rows for px in row for v in px)
    members = [i for i in range(24) if data[4 * i + 3]]
    return data, members


@pytest.mark.parametrize("lips", (False, True))
@pytest.mark.parametrize("tone", (1, 5, 10))
def test_the_outline_is_toned_but_never_moves_the_rest_of_the_skin(tone, lips):
    import vf1_skin_art as A
    data0, members0 = _band(False)
    data1, members1 = _band(True)
    edge = sorted(set(members1) - set(members0))
    before = A.Band(data0, members0, None, 6, 6, 1, lips).toned(tone)
    after = A.Band(data1, members1, None, 6, 6, 1, lips, edge).toned(tone)
    assert len(edge) == 6
    assert all(after[i] == before[i] for i in members0)            # the rest of the skin: exactly as it was
    assert all(after[i] != tuple(data1[4 * i:4 * i + 3]) for i in edge)     # and the faint edge is toned
    counted = A.Band(data1, members1, None, 6, 6, 1, lips).toned(tone)      # counted, it would move the rest
    assert any(counted[i] != before[i] for i in members0)


def test_an_old_1_bit_mask_counts_and_tones_exactly_as_before():
    """A 1-bit mask (every mask shipped before 2026-12-13) reads as 0 and 255 and holds no outline; the same skin in an
    8-bit mask with the outline added counts exactly the same pixels (the person's reach, middle weights and frames)
    and tones them the same."""
    import vf1_skin_art as A
    data, members = _band(True)
    old_values = np.array([0 if data[4 * i + 3] in (0, 40) else 255 for i in range(24)], np.uint8).reshape(4, 6)
    new_values = old_values.copy()
    new_values[3] = M.MASK_OUTLINE
    old_png = M.mask_png([bytes(r) for r in np.packbits(old_values > 0, axis=1)], 6)
    new_png = M.mask_png([bytes(r) for r in new_values], 6, 8)
    assert old_png[24] == 1 and new_png[24] == 8
    bands = []
    for png in (old_png, new_png):
        w, h, rows = A.read_mask(png)
        sheet = A.pi.Image(w, h, bytearray(data))
        bands.append(A.band_of(sheet, rows, 0, h, 1, 1)[1])
    old, new = bands
    assert set(b"".join(A.read_mask(old_png)[2])) == {0, 255} and not old.outline
    assert new.outline == frozenset(range(18, 24))
    assert [c[1:] for c in new.cells] == [c[1:] for c in old.cells]         # lo, hi, counted, frames: identical
    for tone in range(1, 11):
        toned = new.toned(tone)
        assert {i: toned[i] for i in old.colours} == old.toned(tone)


def test_the_dll_counts_as_the_recolour_does():
    """vf1skin.cpp's Counted is Band.counted: the share, and not MASK_OUTLINE; the person's frames, colours' counts and
    middle weights all use it; a 1-bit mask's value is 0 or 255 (it holds no outline); skin_tables.h holds SkinOutline
    (tools/vf1_skin_tables.py)."""
    import re
    import vf1_skin_art as A
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    assert re.search(r"static bool Counted\(unsigned mask, unsigned part\) \{\s*"
                     r"return part >= SkinSolidShare && mask != SkinOutline;", cpp)
    tone_cells = cpp[cpp.index("static bool ToneCells("):cpp.index("static SdlSurface *MakeRow(")]
    assert tone_cells.count("Counted(m, part)") == 3 and "part >= SkinSolidShare" not in tone_cells
    assert tone_cells.count("const unsigned part = Share(m, ") == 2
    assert "return (row[x >> 3] >> (7 - (x & 7))) & 1 ? 255u : 0u;" in cpp          # a 1-bit mask: 0 or 255
    assert "if (s.depth == 8) return row[x];" in cpp                                 # the format: the bit depth
    tables = (ROOT / "native" / "vf1skin" / "skin_tables.h").read_text(encoding="utf-8")
    assert f"SkinOutline = {A.MASK_OUTLINE};" in tables and A.MASK_OUTLINE == M.MASK_OUTLINE == 254
    lips = cpp[cpp.index("static void Lips("):]
    lips = lips[:lips.index("\n}\n")]
    assert "const unsigned m = MaskValue(s, skin, x), part = m == SkinOutline ? 0 : Share(m, alpha);" in lips
    assert lips.count("Share(") == 1                                  # the outline is not skin to the lips


# ---- the lips: found, and their cheek taken, as on a mask without the outline ----------------------------------------

# (sheet, row): head rows whose outline reaches their lips' search and cheek (female_heads00 row 21 moved 11 lip pixels
# on Ebony, female_heads10 row 37 four on Porcelain and five on Ebony, before the lips left the outline out)
LIP_ROWS = (("female_heads00.png", 21), ("female_heads10.png", 37))


@pytest.mark.parametrize("tone", [1, 5, 10])
@pytest.mark.parametrize("name,row", LIP_ROWS)
def test_the_outline_never_moves_the_lips_or_the_skin_of_a_head(vanilla_dir, name, row, tone):
    """Every pixel the recolour tones on the mask without its outline (the skin and the lips) is toned exactly the
    same with it."""
    import vf1_skin_art as A
    art, _mask = _load(vanilla_dir, name)
    w, h, rows = A.read_mask((MASKS / name).read_bytes())
    nrows = next(n for sheet, _i, _p, n in M.SHEETS if sheet == name)
    ch, columns, people = h // nrows, A.COLUMNS[name], A.PEOPLE_ACROSS[name]
    assert name in A.LIP_SHEETS
    sheet = A.pi.Image(art.shape[1], art.shape[0], bytearray(np.ascontiguousarray(art).tobytes()))
    band, skin = A.band_of(sheet, rows, row * ch, ch, columns, people, lips=True)
    assert skin.outline
    keep = [i for i in skin.colours if i not in skin.outline]
    old = A.Band(band.data, keep, skin.weights, band.width, sheet.width // columns, people, True).toned(tone)
    new = skin.toned(tone)
    assert {i: new.get(i) for i in old} == old


# highrez_bodies_final2 rows 3, 8 and 20: each body's average toned colour (r, g, b) over its skin, as the masks and the
# recolour before 2026-12-13 made it (origin/main 84d1094), on Porcelain, Copper and Ebony; left body, then right
OLD_AVERAGE = {
    (3, 1): ((225.79, 202.58, 193.43), (227.42, 204.25, 194.92)),
    (3, 5): ((193.73, 125.36, 72.36), (193.28, 127.01, 76.66)),
    (3, 10): ((46.08, 29.35, 20.40), (46.31, 29.78, 21.01)),
    (8, 1): ((228.01, 204.31, 195.29), (228.78, 204.86, 195.67)),
    (8, 5): ((192.22, 126.21, 75.24), (193.60, 126.74, 75.62)),
    (8, 10): ((45.86, 29.34, 20.60), (46.02, 29.62, 20.87)),
    (20, 1): ((223.13, 201.96, 193.54), (226.52, 203.74, 194.54)),
    (20, 5): ((189.68, 127.60, 81.18), (192.29, 126.95, 77.44)),
    (20, 10): ((46.11, 29.76, 20.92), (46.32, 29.87, 21.03)),
}


@pytest.mark.parametrize("row,tone", sorted(OLD_AVERAGE))
def test_the_portrait_bodies_keep_their_old_average_colour(vanilla_dir, row, tone):
    """With the outline toned, each body's skin but the outline (every pixel the masks toned before) averages its old
    colour: the same to the pin's rounding (the main PC asked for within one level)."""
    import vf1_skin_art as A
    name = "highrez_bodies_final2.png"
    art, _mask = _load(vanilla_dir, name)
    w, h, rows = A.read_mask((MASKS / name).read_bytes())
    cell = art.shape[1] // 2
    sheet = A.pi.Image(art.shape[1], art.shape[0], bytearray(np.ascontiguousarray(art).tobytes()))
    band, skin = A.band_of(sheet, rows, row * cell, cell, 2, 2)
    toned = skin.toned(tone)
    for person, old in enumerate(OLD_AVERAGE[(row, tone)]):
        mine = [i for i in skin.colours if (i % w) // cell == person and i not in skin.outline]
        now = np.mean([toned[i] for i in mine], 0)
        assert np.abs(now - np.array(old)).max() <= 0.006, (person, tuple(np.round(now, 2)), old)


# ---- vf1skin.dll keeps a mask at 2 bits a pixel ----------------------------------------------------------------------
# The masks share the game's 32-bit address space with the HD renderer's art, so vf1skin.cpp's PackMask keeps an 8-bit
# mask of only 0, MASK_OUTLINE and 255 at 2 bits a pixel (the leftmost in the top two bits; MaskCodes: 0 not skin,
# 1 the outline, 2 skin) and MaskValue gives back the same 8-bit value; any other mask stays at 8 bits.  The files and
# vf1_skin_art keep the 8-bit meaning; these are the DLL's packing and lookup, in numpy.
CODES = (0, 254, 255, 255)


def _pack(values, w: int, h: int):
    """vf1skin.cpp PackMask: (packed rows, stride) of an 8-bit mask (`values`: h x w), or None when it holds a value
    other than 0, 254 and 255 (it stays at 8 bits)."""
    v = np.asarray(values, np.uint8).reshape(h, w)
    if not np.isin(v, (0, 254, 255)).all():
        return None
    stride = (w * 2 + 7) // 8
    codes = np.zeros((h, stride * 4), np.uint8)
    codes[:, :w] = np.where(v == 255, 2, np.where(v == 254, 1, 0))
    c = codes.reshape(h, stride, 4)
    return (c[..., 0] << 6 | c[..., 1] << 4 | c[..., 2] << 2 | c[..., 3]).astype(np.uint8), stride


def _unpack(packed, w: int):
    """vf1skin.cpp MaskValue on a packed mask, every pixel: MaskCodes[(row[x >> 2] >> (6 - 2 * (x & 3))) & 3]."""
    x = np.arange(w)
    return np.asarray(CODES, np.uint8)[(packed[:, x >> 2] >> (6 - 2 * (x & 3))) & 3]


def test_a_mask_packs_to_2_bits_and_reads_back_the_same():
    v = np.array([[255, 254, 0, 255, 0, 0, 254], [0, 0, 0, 0, 255, 255, 255]], np.uint8)   # 7 wide: a part byte
    packed, stride = _pack(v, 7, 2)
    assert stride == 2 and packed.tolist() == [[0b10010010, 0b00000100], [0, 0b10101000]]
    assert (_unpack(packed, 7) == v).all()
    assert _pack(np.array([[255, 128]], np.uint8), 2, 1) is None                  # a value between: stays 8 bits
    assert _pack(np.zeros((3, 5), np.uint8), 5, 3)[0].sum() == 0


def test_the_dll_packs_and_reads_its_masks_as_these_do():
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    assert "static const unsigned MaskCodes[4] = { 0, SkinOutline, 255, 255 };" in cpp
    assert "if (mask[i] && mask[i] != SkinOutline && mask[i] != 255) return mask;" in cpp
    assert "const unsigned code = row[x] == 255 ? 2u : row[x] == SkinOutline ? 1u : 0u;" in cpp
    assert "out[x >> 2] |= (unsigned char)(code << (6 - 2 * (x & 3)));" in cpp
    assert "const unsigned stride = (w * 2 + 7) / 8;" in cpp
    assert "if (depth == 8) result = PackMask(result, w, h, strideOut, depthOut);" in cpp
    assert "if (s.depth == 2) return MaskCodes[(row[x >> 2] >> (6 - 2 * (x & 3))) & 3];" in cpp


def test_every_shipped_mask_packs_exactly_to_a_quarter():
    """Every shipped mask holds only 0, 254 and 255, so the DLL packs it, and every pixel reads back as it is."""
    eight = packed_total = 0
    for name, *_rest in M.SHEETS:
        v = _values(name)
        h, w = v.shape
        packed, stride = _pack(v, w, h)
        assert (_unpack(packed, w) == v).all(), name
        eight += w * h
        packed_total += stride * h
    assert eight == 62_429_688 and packed_total == 15_621_232


@pytest.mark.parametrize("name", [s[0] for s in M.SHEETS])
def test_the_2_bit_mask_tones_every_row_as_the_8_bit_one(vanilla_dir, name):
    """Every row of the sheet, Porcelain, Copper and Ebony: the recolour on the packed mask's lookups is the recolour
    on the 8-bit mask, pixel for pixel."""
    import vf1_skin_art as A
    art, _mask = _load(vanilla_dir, name)
    w, h, rows = A.read_mask((MASKS / name).read_bytes())
    packed, _stride = _pack(np.frombuffer(b"".join(rows), np.uint8), w, h)
    unpacked = [bytes(r) for r in _unpack(packed, w)]
    nrows = next(n for sheet, _i, _p, n in M.SHEETS if sheet == name)
    ch, columns, people = h // nrows, A.COLUMNS[name], A.PEOPLE_ACROSS[name]
    lips = name in A.LIP_SHEETS
    sheet = A.pi.Image(art.shape[1], art.shape[0], bytearray(np.ascontiguousarray(art).tobytes()))
    for row in range(nrows):
        _b, eight = A.band_of(sheet, rows, row * ch, ch, columns, people, lips=lips)
        _b, two = A.band_of(sheet, unpacked, row * ch, ch, columns, people, lips=lips)
        for tone in (1, 5, 10):
            assert two.toned(tone) == eight.toned(tone), (name, row, tone)
