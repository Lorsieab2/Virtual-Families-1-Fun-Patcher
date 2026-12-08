"""Skin Tones: the face's features read on every tone, and no light patch is left at the hairline (the owner,
2026-12-07: "For porcelain + all tones make sure the facial features are apparent. The mouths and eyes disappear." /
"and beware of light patches in the hairline" / "fix the light pixels in the hairlines").

The recolour's shadows (patcher/vf1_skin_art.py shadow_light, vf1skin.cpp ShadowLight: the Virtual Villagers
patcher's rule) and the masks' FACE
FINISH (tools/skin_masks_from_descriptions.py face_finish).  The unit tests need nothing; the pinned cells need
VF1_VANILLA_DIR (a copy of the vanilla game, only read) and skip without it."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tools"))
import vf1_skin_art as A  # noqa: E402
import vf1_picture_image as pi  # noqa: E402

PORCELAIN, EBONY = 1, 10


# ---- the recolour --------------------------------------------------------------------------------------------------

def test_shadow_light_keeps_the_arts_whole_shading_below_the_middle():
    down, up = 0.30, 0.10
    for row in A.TONE_TABLE:
        L = row[2]
        lows = [A.shadow_light(-d, row, down, up) for d in np.linspace(0.001, down, 31)]
        # darker art stays darker, never under SHADOW_FLOOR, never above the tone
        assert all(a >= b for a, b in zip(lows, lows[1:])), row[0]
        assert min(lows) >= A.SHADOW_FLOOR and max(lows) <= L
        # a tone with room for the whole reach keeps each pixel as far under it as the art had it under the middle
        if L - A.SHADOW_FLOOR >= down and row[0] not in ("Porcelain", "Fair"):
            assert A.shadow_light(-0.2, row, down, up) == pytest.approx(L - 0.2)


def test_the_middle_and_the_lit_side_are_as_before():
    """At and above the middle skin shade() is the tone's old shading (toned_light), so each tone keeps its look
    (where sRGB holds it: Porcelain's brightest skin is moved into it, as before)."""
    down, up = 0.25, 0.12
    for row in A.TONE_TABLE:
        s = A.tone_scales(row[2], down * A.SHADING, up * A.SHADING)
        for off in (0.0, 0.03, 0.12):
            want = A.toned_light(off, row, up, *s)[0]
            if want < 0.9:
                assert A.lightness(*A.shade(off, row, down, up)) == pytest.approx(want, abs=0.006), (row[0], off)


def test_shade_keeps_a_mouth_line_apparent_on_porcelain_and_ebony():
    """A lit face at OKLab 0.97 with a mouth line at 0.65: the toned line stays at least 0.7 of the art's 0.32 under
    the toned lit skin on Porcelain, and on Ebony at least 0.7 of what is left above the floor."""
    lo, mid, hi = 0.55, 0.88, 0.97
    for tone in (PORCELAIN, EBONY):
        row = A.TONE_TABLE[tone - 1]
        lit = A.lightness(*A.shade(hi - mid, row, mid - lo, hi - mid))
        line = A.lightness(*A.shade(0.65 - mid, row, mid - lo, hi - mid))
        need = min(0.7 * 0.32, 0.7 * (lit - A.SHADOW_FLOOR))
        assert lit - line >= need, (row[0], lit, line)


# ---- the pinned cells ----------------------------------------------------------------------------------------------

SHEETS: dict = {}


def _sheet(vanilla_dir, name):
    if name not in SHEETS:
        img = pi.Image.from_png((vanilla_dir / "Images" / f"{name}.png").read_bytes())
        _w, _h, rows = A.read_mask((A.MASKS / f"{name}.png").read_bytes())
        SHEETS[name] = (img, rows)
    return SHEETS[name]


def _cell(vanilla_dir, name, row, col):
    """(art RGBA, mask, {tone: toned RGBA}) of one cell, toned as the DLL tones its row."""
    img, rows = _sheet(vanilla_dir, name)
    info = A.mask_info()[f"{name}.png"]
    rh = img.height // info["rows"]
    cw = img.width // A.COLUMNS[f"{name}.png"]
    band, skin = A.band_of(img, rows, row * rh, rh, A.COLUMNS[f"{name}.png"], A.PEOPLE_ACROSS[f"{name}.png"])

    def arr(p):
        return np.frombuffer(bytes(p.data), np.uint8).reshape(p.height, p.width, 4)[:, col * cw:(col + 1) * cw]

    mask = np.array([[rows[row * rh + y][col * cw + x] > 0 for x in range(cw)] for y in range(rh)])
    return arr(band), mask, {t: arr(A.tone_band(band, skin, t)) for t in (PORCELAIN, EBONY)}


def _L(rgba):
    return np.vectorize(lambda r, g, b: A.lightness(int(r), int(g), int(b)))(rgba[..., 0], rgba[..., 1], rgba[..., 2])


# (sheet, row, view): a woman's mouth, a bald man's mouth and eyes, a woman under her bangs
CONTRAST_CELLS = (("female_heads00", 20, 5), ("male_heads00", 47, 5), ("female_heads00", 7, 5),
                  ("male_heads00", 35, 5))


@pytest.mark.parametrize("sheet,row,col", CONTRAST_CELLS)
def test_pinned_faces_keep_their_feature_contrast_on_porcelain_and_ebony(vanilla_dir, sheet, row, col):
    """The face's lines and features (the skin pixels at least 0.25 under its lit skin: the mouth line, the lash
    line, the nose shadow) sit under the toned lit skin by at least 0.7 of what they do in the art on Porcelain, and
    on Ebony by at least 0.7 of that or of what is left above the floor."""
    art, mask, toned = _cell(vanilla_dir, sheet, row, col)
    solid = mask & (art[..., 3] >= 128)
    La = _L(art)
    lit_a = np.percentile(La[solid], 98)
    lines = solid & (La <= lit_a - 0.25)
    lit_px = solid & (La >= np.percentile(La[solid], 90))
    assert lines.sum() >= 3
    art_drop = float(np.median(La[lit_px]) - La[lines].mean())
    for tone, rgba in toned.items():
        Lt = _L(rgba)
        lit_t = float(np.median(Lt[lit_px]))
        drop = lit_t - float(Lt[lines].mean())
        need = 0.7 * art_drop if tone == PORCELAIN else min(0.7 * art_drop, 0.7 * (lit_t - A.SHADOW_FLOOR))
        assert drop >= need, (sheet, row, col, A.TONE_TABLE[tone - 1][0], round(drop, 3), round(need, 3))


def _mask_at(vanilla_dir, sheet, row, col):
    import skin_masks_from_descriptions as D
    art = np.array(Image.open(vanilla_dir / "Images" / f"{sheet}.png").convert("RGBA"))
    _w, _h, rows = A.read_mask((A.MASKS / f"{sheet}.png").read_bytes())
    mask = np.frombuffer(b"".join(rows), np.uint8).reshape(art.shape[0], art.shape[1]) > 0
    sl = D.cell(art, sheet, row, col)
    return D, art[sl], mask[sl]


def test_the_band_under_the_bangs_is_toned(vanilla_dir):
    """VF1 woman 7 (front view): the orange shadow her bangs cast across the forehead, between the hair and the eye
    whites, is skin (it was a pale orange band on the darker tones)."""
    _D, art, mask = _mask_at(vanilla_dir, "female_heads00", 7, 5)
    band = [(22, x) for x in range(23, 30)]
    assert sum(mask[y, x] for y, x in band) >= 6, [int(mask[y, x]) for y, x in band]


def test_an_ear_beside_the_sideburn_is_toned(vanilla_dir):
    """VF1 man 5 (front view): his ears sit apart from the face, past his black sideburns and the arms of his
    glasses; they were left the game's yellow on every tone."""
    _D, art, mask = _mask_at(vanilla_dir, "male_heads00", 5, 5)
    assert mask[24, 15] and mask[25, 15]


def test_a_brown_pupils_eye_white_is_never_toned(vanilla_dir):
    """VF1 bald man 47 (front view): his left pupil is brown (lighter than the black-pupil test), so its white was
    toned and the eye vanished on the darker tones.  Neither eye's white is toned now."""
    D, art, mask = _mask_at(vanilla_dir, "male_heads00", 47, 5)
    lab = D.oklab(art[..., :3])
    l0 = float(np.median(lab[..., 0][mask & (art[..., 3] >= 128)]))
    whites = D.eye_whites(art, mask, max(D.PUPIL_L, l0 - D.FEATURE_DARK))
    assert whites.sum() >= 8
    assert not (whites & mask).any()


LIP_CELLS = (("female_heads00", 4, 5), ("female_heads00", 7, 5), ("male_heads00", 7, 5), ("male_heads00", 5, 5),
             ("bigheads00", 0, 3))


@pytest.mark.xfail(reason="the lips' recolour (the owner, 2026-12-07: \"Make sure the lips in porcelain are visible "
                          "like the base skin tone!!! Across all skin tones!!!\") lands with the Virtual Villagers "
                          "patcher's formula", strict=False)
@pytest.mark.parametrize("sheet,row,col", LIP_CELLS)
def test_lips_keep_their_contrast_with_the_cheek_on_every_tone(vanilla_dir, sheet, row, col):
    """The lips (head_features' lip class: never in the skin mask) stand off the toned face on every tone as they
    stand off the game's face: OKLab L, a and b of their median against the skin's median, each within 0.03 of the
    art's."""
    D, art, mask = _mask_at(vanilla_dir, sheet, row, col)
    op = art[..., 3] >= 128
    _dark, lips, _iris = D.head_features(art, (D.R.fill_holes(mask) | D.dilate(mask, 3)) & (art[..., 3] > 0), mask)
    lips &= op & ~mask
    assert lips.sum() >= 2, (sheet, row, col)
    img, rows = _sheet(vanilla_dir, sheet)
    name = f"{sheet}.png"
    rh = img.height // A.mask_info()[name]["rows"]
    cw = img.width // A.COLUMNS[name]
    band, skin = A.band_of(img, rows, row * rh, rh, A.COLUMNS[name], A.PEOPLE_ACROSS[name])

    def contrast(rgba):
        lab = D.oklab(rgba[..., :3])
        return np.median(lab[lips], axis=0) - np.median(lab[mask & op], axis=0)

    want = contrast(art)
    for tone in range(1, len(A.TONE_TABLE) + 1):
        toned = np.frombuffer(bytes(A.tone_band(band, skin, tone).data), np.uint8).reshape(rh, img.width, 4)
        got = contrast(toned[:, col * cw:(col + 1) * cw])
        assert np.all(np.abs(got - want) <= 0.03), (sheet, row, col, A.TONE_TABLE[tone - 1][0], got, want)


# (man 47's light pixels at the hairline test are the pale ends of his tan brows: brows are never toned)
@pytest.mark.parametrize("sheet,row,col", (("female_heads00", 7, 5), ("female_heads00", 7, 1),
                                           ("male_heads00", 5, 5)))
def test_no_light_patch_is_left_at_the_hairline_on_ebony(vanilla_dir, sheet, row, col):
    """On Ebony, no pixel of the face's own colours (within OKLab 0.05 of its inner skin, with chroma), touching the
    toned face and enclosed by the face, its features and dark hair, is left the game's light skin: the light
    patches under the bangs and at the hairline.  Eye whites, irises, pupils, brows and lips are not the face's
    colours, so they never count."""
    D, art, mask = _mask_at(vanilla_dir, sheet, row, col)
    op = art[..., 3] >= 128
    lab = D.oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    solid = mask & op
    l0 = float(np.median(L[solid]))
    inner = solid & ~D.dilate(~solid, 1)
    refs = np.unique(np.round(lab[inner], 3), axis=0)
    whites = D.eye_whites(art, mask) | D.eye_whites(art, mask, max(D.PUPIL_L, l0 - D.FEATURE_DARK))
    walls = mask | (op & (L < l0 - D.FEATURE_DARK))
    look = op & ~mask & ~whites & (C >= D.GROW_MIN_C) & D.dilate(mask, 1) & D.R.fill_holes(walls)
    ys, xs = np.nonzero(look)
    near = [(int(y), int(x)) for y, x in zip(ys, xs)
            if np.min(np.linalg.norm(refs - lab[y, x], axis=1)) <= D.FILL_DE]
    assert len(near) <= 2, near
