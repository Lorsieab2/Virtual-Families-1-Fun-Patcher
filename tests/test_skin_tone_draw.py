"""Skin Tones (native/vf1skin): every draw of a person, in emulation, with the real DLL on the vanilla executable.

The game's own drawing code (the house, the held baby, the portrait, the event pop-up's portrait and the Family Tree,
down to BlitRectWithAlpha 0x404C30) runs on the vanilla executable in Unicorn with the built vf1skin.dll loaded and
installed through its own VF1Skin_Startup (tests/skin_emu.py). The masks are the ones the patcher ships
(patcher/payload/SkinMasks); the sheets are the vanilla Images folder's.

Needs, or the test skips (nothing of the game or of the workbench is in the repository):
  VF1_VANILLA_DIR      a copy of the vanilla game (only read);
  VF1_SKIN_WORKBENCH   (only for the masks' freshness) the Skin Tones workbench's VF1 folder (only read): its
                       layers\\<sheet>\\Skin mask.png, fixed by tools/skin_masks_from_descriptions.py, are what the
                       shipped masks are made from (docs/skin-tones/fixing-masks-from-descriptions.md).
  VVFP_SKIN_SRC        (optional) the Virtual Villagers Fun Patcher's src folder (only read): its vv_skin_tone_art.py
                       is the recolour patcher/vf1_skin_art.py copies; the two are compared on real VF1 rows.
  VF1_SKIN_PICTURES    (optional) a folder: a toned family drawn by the game's own blitter is saved there.

The DLL's pixels are held to patcher/vf1_skin_art.py (the Virtual Villagers patcher's recolour, number for number), to
one colour level.
"""
from __future__ import annotations

import collections
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
TONE = 8                     # Deep brown
HEAD, BODY = 7, 12
SHEETS = ("male_heads00.png", "male_heads10.png", "male_bodies00.png", "male_actions00.png", "male_sit00.png",
          "female_heads00.png", "female_heads10.png", "female_bodies00.png", "female_actions00.png", "female_sit00.png",
          "bigheads00.png", "bigheads10.png", "highrez_bodies_final2.png", "carrying.png")
TOOLCHAIN = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    if not TOOLCHAIN.is_file():
        pytest.skip("needs the Visual Studio 18 32-bit toolchain")
    out = tmp_path_factory.mktemp("skin_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_skin.bat")], capture_output=True, text=True,
                       env=dict(os.environ, VF1_BUILD_DIR=str(out)))
    assert (out / "vf1skin.dll").is_file(), r.stdout + r.stderr
    return out / "vf1skin.dll"


@pytest.fixture(scope="module")
def workbench() -> Path:
    value = os.environ.get("VF1_SKIN_WORKBENCH")
    # the workbench's VF1 folder ("VVFP Skin Tones Workbench\VF1"): its layers\<sheet>\Skin mask.png are the masks
    if not value or not (Path(value) / "layers" / "male_heads00" / "Skin mask.png").is_file():
        pytest.skip("set VF1_SKIN_WORKBENCH to the Skin Tones workbench's VF1 folder")
    return Path(value)


@pytest.fixture(scope="module")
def art(vanilla_dir):
    np = pytest.importorskip("numpy")
    image = pytest.importorskip("PIL.Image")
    image.MAX_IMAGE_PIXELS = None
    import vf1_skin_masks as M

    sheets, masks = {}, {}

    def sheet(name):
        if name not in sheets:
            sheets[name] = np.array(image.open(vanilla_dir / "Images" / name).convert("RGBA"))
        return sheets[name]

    def mask(name):
        """The shipped mask of a sheet: one byte a pixel, 0 not skin .. 255 wholly skin."""
        if name not in masks:
            w, h, rows = M.read_mask_values((ROOT / "patcher" / "payload" / "SkinMasks" / name).read_bytes())
            masks[name] = np.frombuffer(b"".join(rows), np.uint8).reshape(h, w)
        return masks[name]
    return np, recolour_rows, sheet, mask


def shares(m, alpha):
    """vf1_skin_art.share() of every pixel: its mask value (0..255) against the sprite's own alpha."""
    import numpy as np
    m, alpha = m.astype(np.int64), alpha.astype(np.int64)
    out = np.minimum(255, (m * 255 + np.maximum(alpha, 1) - 1) // np.maximum(alpha, 1))
    return np.where((m > 0) & (alpha > 0), out, 0)


def recolour_rows(a, m, top, height, tone, name):
    """vf1_skin_art's recolour of rows top..top+height of sheet `a` (an RGBA array, the sheet called `name`) with mask
    `m` (0..255, MASK_OUTLINE the skin's outline), each person in the row shaded on their own skin: an RGBA array."""
    import numpy as np
    import vf1_skin_art as skin_art
    band = a[top:top + height].copy()
    part = shares(m[top:top + height], band[..., 3]).reshape(-1)
    flat = band.reshape(-1, 4)
    members = np.flatnonzero(part).tolist()
    weights = {i: int(part[i]) for i in members if part[i] < 255}
    outline = np.flatnonzero((m[top:top + height].reshape(-1) == skin_art.MASK_OUTLINE) & (part > 0)).tolist()
    width = band.shape[1]
    for i, rgb in skin_art.recolour_band(flat.tobytes(), members, tone, weights, width,
                                         width // skin_art.COLUMNS[name], skin_art.PEOPLE_ACROSS[name],
                                         name in skin_art.LIP_SHEETS, outline).items():
        flat[i, :3] = rgb
    return flat.reshape(band.shape)


def feathered(m):
    """A soft-edged copy of mask `m` (0..255), as a hand cut with feathered edges would be: the skin's outermost
    pixels 96, the next ring in 200, and the pixels just outside the skin 40."""
    import numpy as np
    skin = m > 0

    def grown(x):
        out = x.copy()
        out[1:] |= x[:-1]
        out[:-1] |= x[1:]
        out[:, 1:] |= x[:, :-1]
        out[:, :-1] |= x[:, 1:]
        return out
    outer = skin & grown(~skin)
    second = skin & ~outer & grown(outer)
    out = np.where(skin, 255, 0).astype(np.uint8)
    out[second] = 200
    out[outer] = 96
    out[grown(skin) & ~skin] = 40
    return out


def _emu(vanilla_dir, built, art, setting=1):
    import skin_emu

    np, _recolour, sheet, _mask = art

    def pixels(name):
        a = sheet(name)
        return a.shape[1], a.shape[0], a.tobytes()
    return skin_emu.SkinEmu(vanilla_dir, built, pixels=pixels, wanted=SHEETS + ("peep_shadow1.png",), setting=setting)


def _key(b):
    return b["x"], b["y"], b["alpha"], b["scale"], b["centre"], b["rect"][0], b["rect"][2]


def _check_row(art, was, now, tone=TONE, masks=None):
    """`now` draws a kept copy of `was`'s row with the skin in `tone`: everything not skin, and all alpha, the game's
    own; the skin vf1_skin_art's (the Virtual Villagers patcher's) recolour to one colour level. `masks`: {sheet: mask}
    in place of the shipped ones."""
    np, recolour, sheet, mask = art
    name = was["file"]
    a, m = sheet(name), (masks or {}).get(name, mask(name))
    top, bottom = was["rect"][1], was["rect"][3]
    w, h, data = now["emu"].surface_pixels(now["surface"])
    cell = h
    row = top // cell
    assert now["rect"] == (was["rect"][0], top - row * cell, was["rect"][2], bottom - row * cell)
    made = np.frombuffer(data, np.uint8).reshape(h, w, 4).astype(int)
    rows = slice(row * cell, (row + 1) * cell)
    want = recolour(a, m, row * cell, cell, tone, name).astype(int)
    skin = (m[rows] > 0) & (a[rows][..., 3] > 0)
    # a head sheet's lips (vf1_skin_art.lip_pixels, never in the mask): toned as vf1_skin_art tones them
    lips = ~skin & (want[..., :3] != a[rows][..., :3].astype(int)).any(-1)
    MATCH["lips"] += int(lips.sum())
    assert (made[~skin & ~lips] == a[rows][~skin & ~lips]).all()   # every other pixel not skin: the game's own
    assert (made[..., 3] == a[rows][..., 3]).all()        # alpha never changes
    skin = skin | lips
    if skin.any():
        off = np.abs(made[skin][:, :3] - want[skin][:, :3])
        assert off.max() <= 1, off.max()                  # the Virtual Villagers recolour, to one colour level
        MATCH["worst"] = max(MATCH["worst"], int(off.max()))
        MATCH["pixels"] += int(skin.sum())
    MATCH["rows"] += 1
    return int(skin.sum())


MATCH = {"worst": 0, "pixels": 0, "rows": 0, "lips": 0}
from vf1_skin_art import COLUMNS, PEOPLE_ACROSS  # noqa: E402  (tests/conftest.py puts patcher on the path)


def _compare(emu, art, stock, toned, sheets, tone=TONE, masks=None):
    """Every blit of `toned` is the same draw as `stock`'s; the ones from `sheets` draw a recoloured row."""
    assert len(toned) == len(stock)
    swapped = []
    for was, now in zip(stock, toned):
        assert _key(was) == _key(now)
        if was["file"] in sheets:
            assert now["surface"] in emu.made, was["file"]
            swapped.append(was["file"])
            _check_row(art, was, dict(now, emu=emu), tone, masks)
        else:
            assert now["file"] == was["file"] and now["rect"] == was["rect"]
    return swapped


# ------------------------------------------------------------------------------------------------ the pins and masks
def test_the_pins_are_the_vanilla_bytes_and_the_header_is_fresh(vanilla_dir):
    import vf1_skin_sites as S
    data = (vanilla_dir / "Virtual Families.exe").read_bytes()
    assert S.render_header(S.validate(data)) == S.HEADER.read_text()


def test_the_shipped_masks_are_shape_only_and_fresh(vanilla_dir, workbench, tmp_path):
    """Each mask is an 8-bit greyscale picture (no game pixel can be in it; tools/vf1_skin_masks.py writes 8 bits
    since 2026-12-13) holding only three levels: 0 (not skin), MASK_OUTLINE (254, the skin's see-through outline) and
    255 (skin). It is made from the workbench's mask for the vanilla sheet it names after the owner's descriptions fix
    it (steps 2 and 3 of docs/skin-tones/fixing-masks-from-descriptions.md); the held baby is the only skin of
    carrying.png."""
    pytest.importorskip("numpy")
    pytest.importorskip("PIL.Image")
    import json
    import skin_masks_from_descriptions as D
    import vf1_skin_masks as M
    fixed = tmp_path / "fixed"
    D.run("VF1", workbench, vanilla_dir / "Images", fixed)
    files = M.build(fixed, vanilla_dir / "Images")
    for name, data in files.items():
        target = M.HEADER if name == "skin_masks.h" else M.OUT / name
        assert target.read_bytes() == data, f"{name}: run tools/vf1_skin_masks.py --write"
    table = json.loads(files["masks.json"])["masks"]
    assert [t["sheet"] for t in table] == [s[0] for s in M.SHEETS]
    for t in table:
        png = (M.OUT / t["sheet"]).read_bytes()
        assert png[24:29] == bytes([8, 0, 0, 0, 0])              # 8 bits, greyscale, no interlace
        w, h, rows = M.read_mask_values(png)
        assert (w, h) == (t["width"], t["height"]) and t["skin_pixels"] > 0
        counts = collections.Counter(b"".join(rows))
        assert set(counts) <= {0, M.MASK_OUTLINE, 255}, f"{t['sheet']}: a level other than 0, 254 and 255"
        assert counts[M.MASK_OUTLINE] == t["outline_pixels"]
        assert counts[M.MASK_OUTLINE] + counts[255] == t["skin_pixels"]
        assert "part_skin_pixels" not in t                        # no part share: the shipped masks are not --soft
    w, h, rows = M.read_mask_values((M.OUT / "carrying.png").read_bytes())
    cell = w // M.CARRYING_COLUMNS
    for y, row in enumerate(rows):
        for x in range(w):
            if row[x]:
                assert y < h // 6 and M.BABY_CELL * cell <= x < (M.BABY_CELL + 1) * cell


def test_no_eye_white_is_toned(vanilla_dir):
    """The owner's rule: eye whites are never toned (the 2026-12-04 head sweep found their slightly off-white corner
    and edge pixels toned, which makes eyes look smaller in Ebony).  No shipped head mask has a pixel that
    tools/skin_masks_from_descriptions.py's eye_whites() finds: near-white and touching a pupil or an iris (or such a
    pixel).  The original masks had 3,888."""
    np = pytest.importorskip("numpy")
    Image = pytest.importorskip("PIL.Image")
    import skin_masks_from_descriptions as D
    import vf1_skin_masks as M
    found = {}
    for sheet in ("female_heads00", "female_heads10", "male_heads00", "male_heads10", "bigheads00", "bigheads10"):
        art = np.array(Image.open(vanilla_dir / "Images" / f"{sheet}.png").convert("RGBA"))
        mask = np.array(Image.open(M.OUT / f"{sheet}.png").convert("L"))[:art.shape[0], :art.shape[1]] > 0
        cols, rows, _kind = D.LAYOUT[sheet]
        n = 0
        for r in range(rows):
            for c in range(cols):
                sl = D.cell(art, sheet, r, c)
                n += int((D.eye_whites(art[sl], mask[sl]) & mask[sl]).sum())
        if n:
            found[sheet] = n
    assert not found, f"toned eye-white pixels: {found}"


# ------------------------------------------------------------------------------------------------ installing
def test_installing_opens_every_hook_and_trampoline_executable(vanilla_dir, built, art):
    import vf1_skin_sites as S
    emu = _emu(vanilla_dir, built, art)
    assert emu.install() == 1
    status = emu.status()
    assert status["requested"] == status["resolved"] == status["installed"] == 1
    opened = {a for a, _n, new in emu.protects if new == 0x40}           # PAGE_EXECUTE_READWRITE
    sites = {S.FUNCTIONS[k] for k, _p, _s in S.ENTRY_HOOKS} | {site for _p, site, _t in S.CALL_HOOKS}
    assert sites <= opened
    trampolines = [a for a, n, new in emu.protects if new == 0x40 and emu.in_dll(a)]
    assert trampolines and all(n >= 4096 and a % 4096 == 0 for a, n, new in emu.protects
                               if new == 0x40 and emu.in_dll(a))
    for site in sites:                                    # each one's protection given back after the write
        assert any(a == site and new == 0x20 for a, _n, new in emu.protects)
    # each entry is now a jmp into the DLL, each call a call into it
    for key, _pin, stolen in S.ENTRY_HOOKS:
        va = S.FUNCTIONS[key]
        code = bytes(emu.u.mem_read(va, stolen))
        assert code[0] == 0xE9 and emu.in_dll((va + 5 + int.from_bytes(code[1:5], "little", signed=True)) & 0xFFFFFFFF)
        assert code[5:] == b"\x90" * (stolen - 5)
    for _pin, site, _target in S.CALL_HOOKS:
        code = bytes(emu.u.mem_read(site, 5))
        assert code[0] == 0xE8 and emu.in_dll((site + 5 + int.from_bytes(code[1:], "little", signed=True)) & 0xFFFFFFFF)


def test_with_the_setting_off_nothing_is_written(vanilla_dir, built, art):
    emu = _emu(vanilla_dir, built, art, setting=0)
    before = bytes(emu.u.mem_read(0x401000, 0xB1000))
    assert emu.install() == 0
    assert emu.status()["requested"] == 0 and not emu.protects
    assert bytes(emu.u.mem_read(0x401000, 0xB1000)) == before


def test_a_changed_executable_installs_nothing(vanilla_dir, built, art):
    emu = _emu(vanilla_dir, built, art)
    emu.u.mem_write(0x439CCB, b"\x90")                     # one byte inside a pin
    before = bytes(emu.u.mem_read(0x401000, 0xB1000))
    assert emu.install() == 0
    assert emu.status()["resolved"] == 0 and not emu.protects
    assert bytes(emu.u.mem_read(0x401000, 0xB1000)) == before


# ------------------------------------------------------------------------------------------------ the house
def test_the_house_default_is_the_games_own_and_a_tone_recolours_head_and_body(vanilla_dir, built, art):
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Bob")
    stock = emu.draw_house()                             # before the DLL is installed: the game's own draw
    assert emu.install() == 1
    assert emu.get_tone(0)[0] in (15, *range(1, 11))       # a newcomer: a random tone of the eleven, also the birth tone
    assert emu.get_tone(0)[0] == emu.get_tone(0)[1]
    assert emu.set_tone(0, 15) == 1                       # Default: exactly the game's own draw
    plain = emu.draw_house()
    assert [(b["file"], b["rect"], _key(b)) for b in plain] == [(b["file"], b["rect"], _key(b)) for b in stock]
    assert emu.status()["swapped"] == 0 and not emu.opened
    assert emu.set_tone(0, TONE) == 1
    toned = emu.draw_house()
    assert sorted(_compare(emu, art, stock, toned, SHEETS)) == ["male_bodies00.png", "male_heads00.png"]
    status = emu.status()
    assert status["swapped"] == 2 and status["made"] == 2 and status["rows"] == 2 and status["sheets"] == 2
    # the sheet files were checked and the shipped masks read, once each
    names = sorted(Path(p).name for p in emu.opened)
    assert names == ["male_bodies00.png", "male_bodies00.png", "male_heads00.png", "male_heads00.png"]
    assert {p.split("\\")[-2] for p in emu.opened} == {"Images", "Skin Masks"}
    again = emu.draw_house()                             # the kept rows: nothing is made again
    assert [b["surface"] for b in again] == [b["surface"] for b in toned] and emu.status()["made"] == 2
    assert not emu.freed
    assert emu.get_tone(0) == (TONE, emu.get_tone(0)[1])


def test_the_dll_keeps_each_mask_at_2_bits_a_pixel_and_tones_as_the_8_bit_one(vanilla_dir, built, art):
    """PackMask: each mask the DLL reads is kept at 2 bits a pixel (a row of (width * 2 + 7) / 8 bytes; read whole at
    a byte a pixel first), and the rows it makes from it on Porcelain, Copper and Ebony are vf1_skin_art's recolour
    on the 8-bit mask, the outline and the lips with it, to one level."""
    np, _recolour, _sheet, mask = art
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=True, age=600, head=HEAD, body=BODY, pose=46)
    emu.name(0, "Pat")
    stock = emu.draw_house()
    assert emu.install() == 1
    for tone in (1, 5, 10):
        assert emu.set_tone(0, tone) == 1
        assert sorted(_compare(emu, art, stock, emu.draw_house(), SHEETS, tone)) == ["female_actions00.png",
                                                                                     "female_heads00.png"]
    for name in ("female_heads00.png", "female_actions00.png"):
        h, w = mask(name).shape
        assert (w + 1) * h in emu.allocs and (w * 2 + 7) // 8 * h in emu.allocs, name
        assert np.isin(mask(name), (0, 254, 255)).all() and (mask(name) == 254).any()


def test_every_tone_is_the_virtual_villagers_recolour(vanilla_dir, built, art, capsys):
    """The owner (2026-11-28): VF1's tones look exactly like the Virtual Villagers patcher's. All ten tones, a man in
    the house walking and a woman standing (heads, bodies, actions) and a portrait (big head, big body): every skin
    pixel of every recoloured row the DLL makes is vf1_skin_art's colour to one level."""
    MATCH.update(worst=0, pixels=0, rows=0, lips=0)
    for female, pose, draw in ((False, 0, "house"), (True, 46, "house"), (False, 0, "portrait")):
        emu = _emu(vanilla_dir, built, art)
        emu.villager(female=female, age=600, head=HEAD, body=BODY, pose=pose)
        emu.name(0, "Pat")
        drawn = emu.draw_house if draw == "house" else emu.draw_portrait
        stock = drawn()
        assert emu.install() == 1
        for tone in range(1, 11):
            assert emu.set_tone(0, tone) == 1
            assert len(_compare(emu, art, stock, drawn(), SHEETS, tone)) == 2
    with capsys.disabled():
        print(f"\nDLL vs vf1_skin_art: {MATCH['rows']} rows, {MATCH['pixels']} skin pixels ({MATCH['lips']} of them "
              f"lips), worst channel "
              f"difference {MATCH['worst']}")
    assert MATCH["rows"] == 60 and MATCH["worst"] <= 1


def test_the_dll_caps_ebonys_lit_skin_as_python_does(vanilla_dir, built, art):
    """LIT_CAP (the owner, 2026-12-04, "B: medium cap"): Ebony drawn by the DLL is vf1_skin_art's capped recolour to
    one colour level, and its lit skin is well off the uncapped recolour -- the DLL really caps (skin_tables.h
    litCap, ShadeColours)."""
    import vf1_skin_art as skin_art
    np, recolour, sheet, mask = art
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Pat")
    stock = emu.draw_house()
    assert emu.install() == 1
    assert emu.set_tone(0, 10) == 1                           # S10 Ebony
    toned = emu.draw_house()
    assert len(_compare(emu, art, stock, toned, SHEETS, 10)) == 2     # the capped recolour, to one level
    old, worst = dict(skin_art.LIT_CAP), 0
    try:
        skin_art.LIT_CAP.clear()
        for was, now in zip(stock, toned):
            if was["file"] not in SHEETS:
                continue
            a, m = sheet(was["file"]), mask(was["file"])
            w, h, data = emu.surface_pixels(now["surface"])
            row = was["rect"][1] // h
            made = np.frombuffer(data, np.uint8).reshape(h, w, 4).astype(int)
            uncapped = recolour(a, m, row * h, h, 10, was["file"]).astype(int)
            skin = (m[row * h:(row + 1) * h] > 0) & (a[row * h:(row + 1) * h][..., 3] > 0)
            worst = max(worst, int(np.abs(made[skin][:, :3] - uncapped[skin][:, :3]).max()))
    finally:
        skin_art.LIT_CAP.update(old)
    assert worst > 1, "the DLL's Ebony is the uncapped recolour"


def test_vf1_skin_art_is_the_virtual_villagers_patchers_own_recolour(vanilla_dir, art, capsys):
    """patcher/vf1_skin_art.py against the Virtual Villagers patcher's own vv_skin_tone_art.py (VVFP_SKIN_SRC, only
    read) on real rows of VF1 sheets and masks: the same numbers, and every skin pixel is VV's shade() of its offset
    from its person's middle, with VV's reach (its 2nd and 98th percentiles of the person's skin in the row) and VV's
    soft-edge blend. Only where the middle sits differs from VV (VV: the row's median; here middle(), so a face is the
    body's tone); a row of one person is VV's row."""
    src = os.environ.get("VVFP_SKIN_SRC")
    if not src or not (Path(src) / "vv_skin_tone_art.py").is_file():
        pytest.skip("set VVFP_SKIN_SRC to the Virtual Villagers Fun Patcher's src folder")
    sys.path.insert(0, src)
    import vv_skin_tone_art as vv
    import vv_skin_tones as vvt
    import vf1_skin_art as mine
    np, recolour, sheet, mask = art
    for a, b in zip(mine.TONE_TABLE, vvt.TONE_TABLE):
        assert a[:2] == b[:2] and all(abs(x - y) < 1e-9 for x, y in zip(a[2:], b[2:]))
    for name in ("L_FLOOR", "L_CEIL", "GIVE", "SHADING", "CHROMA_FLOOR", "SHADOW_CHROMA", "SHEEN_MAX", "SHEEN_POWER",
                 "SHEEN_CHROMA", "LIT_KEEP", "LIT_CAP"):
        assert getattr(mine, name) == getattr(vv, name), name
    for row_mine, row_vv in zip(mine.TONE_TABLE, vvt.TONE_TABLE):
        for k in range(101):
            for down, up in ((0.2, 0.18), (0.05, 0.3), (0.3, 0.04)):
                assert mine.shade(-0.25 + k * 0.005, row_mine, down, up) == \
                    vv.shade(-0.25 + k * 0.005, row_vv, down, up), row_mine[0]
    worst = 0
    for name, row in (("male_heads00.png", HEAD), ("female_actions00.png", BODY), ("bigheads10.png", HEAD),
                      ("highrez_bodies_final2.png", BODY), ("carrying.png", 0)):
        a, m = sheet(name), mask(name)
        h, w = a.shape[:2]
        cell = h // (6 if name == "carrying.png" else 50)
        cw, pw = w // COLUMNS[name], w // PEOPLE_ACROSS[name]
        soft = feathered(m)
        for values, tones_ in ((m, range(1, 11)), (soft, (1, 5, 10))):    # the shipped mask, and a soft-edged one
            rows = {tone: recolour(a, values, row * cell, cell, tone, name) for tone in tones_}
            for x0 in range(0, w, pw):
                band = a[row * cell:(row + 1) * cell, x0:x0 + pw]
                bv = values[row * cell:(row + 1) * cell, x0:x0 + pw].reshape(-1)
                alpha = band[..., 3].reshape(-1)
                px = [tuple(int(v) for v in p) for p in band.reshape(-1, 4)]
                weights = {}
                for i in np.flatnonzero(bv).tolist():
                    if alpha[i] > 0:
                        weights[i] = min(255, (int(bv[i]) * 255 + int(alpha[i]) - 1) // int(alpha[i]))
                if not weights:
                    continue
                skin = mine.Band(band.tobytes(), list(weights), {i: s for i, s in weights.items() if s < 255},
                                 band.shape[1], cw)
                (_pixels, lo, hi, counted, frames), = skin.cells
                # a small mouth drawn inside the mask is pulled out of it (lip_pixels, LIP_PULL): a lip, not skin
                pulled = {i for _p, piece, _r, _c in mine.Band(band.tobytes(), list(weights),
                                                               {i: s for i, s in weights.items() if s < 255},
                                                               band.shape[1], cw, lips=name in mine.LIP_SHEETS).mouths
                          for i, _rgb in piece if i in weights}
                solid = [i for i, s in weights.items() if s >= 128] or list(weights)
                ordered = sorted(vv.lightness(*px[i][:3]) for i in solid)
                assert (lo, hi) == (vv._percentile(ordered, 2), vv._percentile(ordered, 98))      # VV's reach
                for tone in tones_:
                    mid = mine.middle(counted, lo, hi, mine.TONE_TABLE[tone - 1], frames)
                    assert lo <= mid <= hi
                    got = rows[tone][:, x0:x0 + pw].reshape(-1, 4)
                    for i, part in weights.items():
                        if i in pulled:
                            continue
                        want = vv.shade(vv.lightness(*px[i][:3]) - mid, vvt.TONE_TABLE[tone - 1], mid - lo, hi - mid)
                        if part < 255:
                            want = tuple(int(round((t * part + o * (255 - part)) / 255))
                                         for t, o in zip(want, px[i][:3]))
                        worst = max(worst, max(abs(int(got[i][k]) - want[k]) for k in range(3)))
                    PROOF["pixel_tones"] += len(weights)
    with capsys.disabled():
        print(f"\nvf1_skin_art vs VV's shade from each person's middle: {PROOF['pixel_tones']} pixel-tones, worst "
              f"difference {worst}")
    assert worst == 0


def test_a_face_is_the_same_tone_as_the_body():
    """The owner (2026-12-06, Rosella Fischer's portrait): a face must come out the same tone as the body, and a
    villager must not flicker as they walk or turn. Each person is shaded once for all their frames, the middle set so
    that the frames' toned skin averages MEAN_ABOVE above the tone's lightness, every frame counting alike: two people
    side by side, one mostly lit and one mostly shaded, now average the same (the row's median shaded the lit one
    lighter); two frames of one person tone every colour the same and average the target together; and the DLL's
    table carries the same numbers."""
    import vf1_skin_art as A

    def ramp(skew):            # 100 skin pixels from shadow to highlight, most of them lit (skew < 1) or shaded
        return [tuple(round(a + (b - a) * (k / 99) ** skew) for a, b in zip((150, 110, 90), (232, 198, 168)))
                for k in range(100)]
    data = b"".join(bytes(c) + b"\xff" for c in ramp(0.5) + ramp(2.0))
    width, cell = 200, 100
    members = range(200)

    def averages(toned):
        light = [A.lightness(*toned[i]) for i in members]
        return sum(light[:cell]) / cell, sum(light[cell:]) / cell
    for k, row in enumerate(A.TONE_TABLE, 1):
        target = row[2] + A.MEAN_ABOVE[row[0]]
        first, second = averages(A.recolour_band(data, members, k, None, width, cell, 2))     # two people
        # (0.012: below the middle every tone keeps the art's whole shading -- facial features stay clear, the owner
        # 2026-12-07 -- so a mostly shaded person averages a little darker on the light tones, Light golden 0.010;
        # the middle itself is placed exactly as before)
        assert first == pytest.approx(second, abs=0.012), row[0]
        one = A.recolour_band(data, members, k, None, width, cell, 1)                           # one person, 2 frames
        assert one[0] == one[cell] and one[cell - 1] == one[2 * cell - 1]        # a colour is the same in every frame
        if k >= 4:             # the lighter tones' lit skin gives a little lightness to stay in sRGB (oklch_to_rgb)
            # the middle sets the skin, shaded as middle() reckons it (the shadows at SHADING, as before the
            # features rule), at MEAN_ABOVE above the tone
            with pytest.MonkeyPatch.context() as mp:
                mp.setattr(A, "shadow_light", lambda off, tone, down, up: A.toned_light(
                    off, tone, up, *A.tone_scales(tone[2], down * A.SHADING, up * A.SHADING))[0])
                lit_one, shaded_one = averages(A.recolour_band(data, members, k, None, width, cell, 2))
                both = sum(averages(A.recolour_band(data, members, k, None, width, cell, 1))) / 2
            assert lit_one == pytest.approx(target, abs=0.003), row[0]
            assert shaded_one == pytest.approx(target, abs=0.003), row[0]
            assert both == pytest.approx(target, abs=0.003), row[0]
    old_first, old_second = averages(A.recolour_band(data, members, 7))      # one middle for both
    assert old_first - old_second > 0.05
    tables = (ROOT / "native" / "vf1skin" / "skin_tables.h").read_text(encoding="utf-8")
    for name, *_ in A.TONE_TABLE:
        line = next(x for x in tables.splitlines() if x.startswith(f'    {{ "{name}",'))
        assert line.rstrip(" },").split(",")[-1].strip() == repr(float(A.MEAN_ABOVE[name])), name
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    table = cpp[cpp.index("SkinColumns[SKIN_SHEET_COUNT] = {"):]
    table = table[:table.index("};")]
    import re
    found = re.findall(r'L"([^"]+)", (\d+), (\d+)', table)
    assert {f: (int(c), int(p)) for f, c, p in found} == {k: (v, A.PEOPLE_ACROSS[k]) for k, v in A.COLUMNS.items()}
    assert all(v % A.PEOPLE_ACROSS[k] == 0 and v // A.PEOPLE_ACROSS[k] <= 32 for k, v in A.COLUMNS.items())
    header = (ROOT / "native" / "vf1skin" / "skin_masks.h").read_text(encoding="utf-8")
    assert [f for f, _c, _p in found] == re.findall(r'\{ 0x[0-9A-F]+u, \du, L"([^"]+)"', header)   # skin_masks.h's order
    assert "mid = Middle(W, SkinTones[tone], lo, hi, frames);" in cpp      # W: the thread's own working tables
    lips = re.findall(r'L"([^"]+)", \d+, \d+, (true|false)', table)          # the head sheets whose lips are toned
    assert {f for f, on in lips if on == "true"} == set(A.LIP_SHEETS) and len(lips) == len(found)


PROOF = {"pixel_tones": 0}


def test_a_soft_edged_mask_gives_part_of_the_tone():
    """VV's test_a_soft_edged_cut_gives_part_of_the_tone, for VF1: a mask pixel of 128 on a solid sprite pixel gets
    128/255 of the tone over the game's own colour; a wholly painted one is wholly toned; the row's shading is measured
    on its wholly or mostly painted pixels only. A 1-bit mask (every value 255) is wholly toned, as before."""
    import vf1_skin_art as art
    assert art.share(255, 255) == 255 and art.share(128, 255) == 128 and art.share(0, 255) == 0
    assert art.share(40, 40) == 255             # the sprite's own faint outline stays wholly toned
    assert art.share(255, 1) == 255 and art.share(20, 0) == 0
    colours = [(200, 150, 120), (180, 130, 100), (160, 110, 90), (230, 190, 160), (90, 60, 40)]
    data = b"".join(bytes(c) + b"\xff" for c in colours)
    whole = art.recolour_band(data, range(5), 10)
    half = art.recolour_band(data, range(5), 10, {1: 128})
    assert {i: half[i] for i in (0, 2, 3)} == {i: whole[i] for i in (0, 2, 3)}
    assert half[1] == tuple(int(round((t * 128 + o * 127) / 255)) for t, o in zip(whole[1], colours[1]))
    assert half[1] != whole[1]
    # the row's percentiles count only shares of 128 or more: a faint edge pixel does not move the shading
    faint = art.recolour_band(data, range(5), 10, {4: 127})
    alone = art.recolour_band(data, range(4), 10)
    assert {i: faint[i] for i in range(4)} == alone
    # a row of nothing but faint pixels: every pixel counts
    assert art.recolour_band(data, range(5), 10, {i: 50 for i in range(5)})


def test_a_soft_edged_mask_in_the_dll(vanilla_dir, built, art):
    """vf1skin.dll reads an 8-bit (soft-edged) mask picture and gives each pixel its share of the tone, as
    vf1_skin_art does: a soft edge is never made wholly skin."""
    import skin_emu
    import vf1_skin_masks as M
    np, _recolour, sheet, mask = art
    soft = {name: feathered(mask(name)) for name in ("male_heads00.png", "male_bodies00.png")}
    emu = _emu(vanilla_dir, built, art)
    for name, values in soft.items():
        png = M.mask_png([bytes(r) for r in values], values.shape[1], 8)
        assert png[24] == 8
        emu.files_override[skin_emu.FOLDER + "Skin Masks\\" + name] = png
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Bob")
    stock = emu.draw_house()
    assert emu.install() == 1
    MATCH.update(worst=0, pixels=0, rows=0, lips=0)
    for tone in (1, 6, 10):
        assert emu.set_tone(0, tone) == 1
        assert sorted(_compare(emu, art, stock, emu.draw_house(), SHEETS, tone, soft)) == \
            ["male_bodies00.png", "male_heads00.png"]
    assert MATCH["worst"] == 0 and MATCH["rows"] == 6
    # the soft edge is part toned: not the game's own colour and not the wholly toned one
    a = sheet("male_heads00.png")
    cell = a.shape[0] // 50
    top = HEAD * cell
    edge = (soft["male_heads00.png"][top:top + cell] == 96) & (a[top:top + cell][..., 3] == 255)
    part = _recolour(a, soft["male_heads00.png"], top, cell, 10, "male_heads00.png")
    whole = _recolour(a, np.where(mask("male_heads00.png") > 0, 255, 0).astype(np.uint8), top, cell, 10,
                      "male_heads00.png")
    differs = (part[edge][:, :3] != whole[edge][:, :3]).any(axis=1) & \
        (part[edge][:, :3] != a[top:top + cell][edge][:, :3]).any(axis=1)
    assert edge.any() and differs.mean() > 0.9


def test_the_preview_shows_ten_tones_on_a_woman_and_a_man_from_the_game_folder(vanilla_dir):
    """The "?" picture: drawn at run time from the game folder's own pictures with the shipped masks (no game art is
    in the patcher), the woman above the man, S1..S10 left to right, each column lighter than the next."""
    import vf1_picture_image as pi
    import vf1_skin_art
    picture = vf1_skin_art.preview(vanilla_dir)
    assert picture.width > picture.height > 100
    cell = (picture.width + vf1_skin_art.PREVIEW_GAP) // 10

    def skin_light(k, top):
        piece = picture.sub(k * cell, top, cell - vf1_skin_art.PREVIEW_GAP, picture.height // 2 - 4)
        values = [vf1_skin_art.lightness(*piece.data[i:i + 3]) for i in range(0, len(piece.data), 4)
                  if piece.data[i + 3] == 255]
        return sum(values) / len(values)
    for top in (0, picture.height // 2):
        lights = [skin_light(k, top) for k in range(10)]
        assert lights == sorted(lights, reverse=True), lights
    with pytest.raises(pi.PictureError):
        vf1_skin_art.preview(vanilla_dir / "Images")              # not a game folder


def test_an_old_villager_uses_the_older_heads(vanilla_dir, built, art):
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=1000, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Bob")
    stock = emu.draw_house()
    assert emu.install() == 1 and emu.set_tone(0, 3) == 1
    assert sorted(_compare(emu, art, stock, emu.draw_house(), SHEETS, 3)) == ["male_bodies00.png", "male_heads10.png"]


@pytest.mark.parametrize("pose,sheet", [(46, "male_actions00.png"), (50, "male_sit00.png")])
def test_actions_and_sitting(vanilla_dir, built, art, pose, sheet):
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=pose)
    emu.name(0, "Bob")
    stock = emu.draw_house()
    assert emu.install() == 1 and emu.set_tone(0, 10) == 1
    swapped = _compare(emu, art, stock, emu.draw_house(), SHEETS, 10)
    assert sheet in swapped and "male_heads00.png" in swapped


def test_a_sheet_file_that_is_not_the_vanilla_one_is_drawn_as_the_game_draws_it(vanilla_dir, built, art):
    import skin_emu
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Bob")
    stock = emu.draw_house()
    data = bytearray((vanilla_dir / "Images" / "male_bodies00.png").read_bytes())
    data[-20] ^= 1                                          # a modded sheet: the mask no longer fits it
    emu.files_override[skin_emu.GAME + "Images\\male_bodies00.png"] = bytes(data)
    emu.files_override[skin_emu.FOLDER + "Skin Masks\\male_heads00.png"] = b"not a picture"
    assert emu.install() == 1 and emu.set_tone(0, TONE) == 1
    toned = emu.draw_house()
    assert [(b["file"], b["rect"]) for b in toned] == [(b["file"], b["rect"]) for b in stock]
    assert emu.status()["refused"] == 2 and emu.status()["swapped"] == 0


def test_a_child_through_the_games_own_blitter(vanilla_dir, built, art):
    """A child is drawn scaled, by the game's own pixel loop: the tone must come out of it."""
    np, _recolour, sheet, mask = art
    emu = _emu(vanilla_dir, built, art)
    assert emu.install() == 1
    emu.villager(female=False, age=200, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Cid")
    fx, fy = emu.feet()
    size, origin = 160, (fx - 80, fy - 130)
    emu.set_tone(0, 15)
    plain = emu.draw_house()
    stock = np.frombuffer(emu.picture((104, 142, 78), plain, size, size, origin), np.uint8).reshape(size, size, 3)
    emu.set_tone(0, TONE)
    toned = emu.draw_house()
    made = np.frombuffer(emu.picture((104, 142, 78), toned, size, size, origin), np.uint8).reshape(size, size, 3)
    changed = (stock != made).any(-1)
    assert 150 < changed.sum() < 2500                       # the face, neck, arms and hands; not the clothes
    # Deep brown is clearly darker than the game's own skin. Measured with VV's final look (#69442a and the sheen,
    # 2026-11-30): red mean 162.8 -> 103.2, a drop of 59.6 (the old colour dropped a little more). 40 leaves a third of
    # that as margin, while a recolour that missed the scaled child (a drop near 0) still fails.
    assert made[changed].mean(0)[0] < stock[changed].mean(0)[0] - 40
    r, g, b = made[changed].astype(int).mean(0)
    assert r > g > b


# ------------------------------------------------------------------------------------------------ the held baby
def _expecting(emu, babies, mother_tone=15, carrier_female=True):
    """The mother (villager 0) carrying one bundle per baby, each baby's record hidden in villager 1, 2, 3 (present 0)
    and reserved in theGameState +0x1B120/24/28; `babies` their tones (15 Default/Base Game). The draws before and
    after the DLL is installed."""
    import picture_emu as pe
    import skin_emu
    emu.villager(female=carrier_female, age=600, head=HEAD, body=BODY, pose=0, babies=len(babies))
    emu.name(0, "Ann")
    slots = [1 + k for k in range(len(babies))]
    for slot, name in zip(slots, ("Bea", "Cy", "Dot")):
        emu.w32(pe.VILLAGER0 + slot * 0x145FC + 0x2A38, slot % 2)
        emu.name(slot, name)
    state = emu.alloc(0x1C000)
    for k in range(3):
        emu.w32(state + 0x1B120 + 4 * k, slots[k] if k < len(slots) else -1)
    emu.w32(skin_emu.GAME_STATE_INSTANCE, state)
    stock = emu.draw_house()
    assert emu.install() == 1 and emu.set_tone(0, mother_tone) == 1
    for slot, tone in zip(slots, babies):
        assert emu.set_tone(slot, tone) == 1
    return stock, emu.draw_house()


def _bundles(emu, art, stock, toned, babies):
    """Each bundle (carrying.png cell 3, in the order the game draws them) is its own baby's tone: a recoloured row in
    that tone, or the game's own pixels for a Default/Base Game baby. Every other draw is the same as the game's."""
    assert len(toned) == len(stock)
    bundles = []
    for was, now in zip(stock, toned):
        assert _key(was) == _key(now)
        if was["file"] != "carrying.png":
            continue
        tone = babies[len(bundles)]
        if 1 <= tone <= 10:
            assert now["surface"] in emu.made
            _check_row(art, was, dict(now, emu=emu), tone)
        else:
            assert now["surface"] not in emu.made and now["file"] == was["file"] and now["rect"] == was["rect"]
        bundles.append(tone)
    assert bundles == list(babies)                         # one bundle per baby, in the reserved slots' order


@pytest.mark.parametrize("babies", [(9,), (15,), (1,), (10,), (9, 9), (15, 10), (1, 15), (1, 5, 10), (10, 15, 1),
                                    (15, 15, 3)], ids=lambda b: "-".join(map(str, b)))
def test_each_held_baby_is_drawn_in_its_own_tone(vanilla_dir, built, art, babies):
    """The owner, 2026-12-08: "make sure all the babies have the appropriate skin color too" -- "everyone gets whatever
    skin tone they're set to". The carried-items draw 0x48A100 draws one bundle per baby (0x2AFC: 1, 2 or 3); bundle k
    is the baby in reserved slot k and is drawn in that baby's tone, never the first baby's nor the mother's: twins and
    triplets of different tones (Each inherits, Each random) each in theirs, and a Default/Base Game baby the game's
    own skin, beside a toned one too."""
    emu = _emu(vanilla_dir, built, art)
    stock, toned = _expecting(emu, babies)
    _bundles(emu, art, stock, toned, babies)


def test_the_bundle_never_takes_the_mothers_tone(vanilla_dir, built, art):
    """A Default/Base Game baby carried by an Ebony mother keeps the game's own skin; her own rows are hers."""
    emu = _emu(vanilla_dir, built, art)
    stock, toned = _expecting(emu, (15,), mother_tone=10)
    _bundles(emu, art, stock, toned, (15,))
    assert any(b["surface"] in emu.made for b in toned if b["file"] != "carrying.png")      # she is toned


def test_whoever_carries_the_babies_draws_them_in_their_tones(vanilla_dir, built, art):
    """Nothing depends on sex: the draw and the tones are the same whoever is expecting."""
    emu = _emu(vanilla_dir, built, art)
    stock, toned = _expecting(emu, (3, 8), carrier_female=False)
    _bundles(emu, art, stock, toned, (3, 8))


def test_nothing_else_of_carrying_is_toned(vanilla_dir, built, art):
    """A carried thing that is not a baby (a cell of carrying.png other than 3) is never touched, whatever the tone of
    the one who carries it."""
    import skin_emu
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=True, age=600, head=HEAD, body=BODY, pose=0, carried=5)
    emu.name(0, "Ann")
    emu.w32(skin_emu.GAME_STATE_INSTANCE, 0)
    assert emu.install() == 1 and emu.set_tone(0, 10) == 1
    toned = emu.draw_house()
    assert any(b["file"] == "carrying.png" for b in toned)
    assert all(not (b["file"] == "carrying.png" and b["surface"] in emu.made) for b in toned)


# ------------------------------------------------------------------------------------------------ the portraits
def test_the_portrait_big_head_and_big_body(vanilla_dir, built, art):
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Bob")
    stock = emu.draw_portrait()
    assert emu.install() == 1 and emu.set_tone(0, 5) == 1
    swapped = _compare(emu, art, stock, emu.draw_portrait(), SHEETS, 5)
    assert "bigheads00.png" in swapped and "highrez_bodies_final2.png" in swapped


@pytest.mark.parametrize("site, age, loaded", [(0x4365A7, 520, False), (0x43845F, 520, False),
                                                (0x43845F, 520, True), (0x43845F, 960, False),
                                                (0x44CAE6, 520, False)],
                         ids=["adoption", "proposal", "proposal-pictures-loaded", "proposal-older", "title-screen"])
def test_a_random_new_persons_first_portrait_is_already_toned(vanilla_dir, built, art, site, age, loaded):
    """The owner (2026-12-11): "loading skin tones on villagers should be instant in all cases: ... Marriage proposals,
    Adoption screens for adults". The Adoption certificate's candidate (0x4365A7) and the proposal's suitor (0x43845F)
    are made through each scene's own call of SpawnSpecificPeep's wrapper (the DLL's hook gives the tone); the portrait's
    big head and big body rows are made right then, so the scene's FIRST draw of them is already in their tone and
    only copies kept rows (nothing is made in the frame) -- also when the portrait pictures were not loaded yet
    this session (the hook loads them with the game's own GetImageGrid, as the draw would)."""
    import skin_emu
    from unicorn import UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP

    np, _recolour, sheet, _mask = art

    def pixels(name):
        a = sheet(name)
        return a.shape[1], a.shape[0], a.tobytes()
    emu = skin_emu.SkinEmu(vanilla_dir, built, pixels=pixels, wanted=SHEETS + ("peep_shadow1.png",), preferred=TONE)
    emu.villager(female=False, age=age, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Fresh")
    stock = emu.draw_portrait()                          # the game's own draw of the person the scene will make
    if not loaded:
        for image in (4, 5):                             # a new session: the portrait pictures not loaded yet
            emu.grids.pop(image, None)
            for entry in emu.entries.get(image, ()):
                emu.w32(entry + 0x2C, 0)
    emu.villager(female=False, age=600, head=3, body=4, pose=0)
    emu.name(0, "Earlier")
    assert emu.install() == 1

    def spawn(e):                                        # the twelve-argument SpawnSpecificPeep: CVillager::Init
        e.villager(female=False, age=age, head=HEAD, body=BODY, pose=0)
        e.name(0, "Fresh")
        e._ret_value(0, 0x30)(e)                         # slot 0, ret 30h
    emu._code_hooks[0x48B2E0] = spawn
    emu.u.hook_add(UC_HOOK_CODE, emu._code, begin=0x48B2E0, end=0x48B2E0)
    from picture_emu import MANAGER, STACK
    esp = STACK - 0x1000
    for a in (age, 0, 0xFFFFFFFF):                       # SpawnPeep(-1, gender, age), pushed right to left
        esp -= 4
        emu.u.mem_write(esp, a.to_bytes(4, "little"))
    emu.u.reg_write(UC_X86_REG_ESP, esp)
    emu.u.reg_write(UC_X86_REG_ECX, MANAGER)
    emu._fldcw()
    emu.u.emu_start(site, site + 5, count=4_000_000_000)   # the scene's own call instruction
    tone = emu.get_tone(0)[0]
    assert 1 <= tone <= 10, tone                         # a tone (the Preferred skin tone, at this fixed clock)
    made = emu.status()["made"]
    if site == 0x44CAE6:                                 # the title screen's background family: never in a portrait,
        assert made == 0 and not emu.r32(emu.entries[4].copy().pop() + 0x2C)    # nothing made or loaded for them
        return
    assert made == 2                                     # the big head's and the big body's rows, at the roll
    first = emu.draw_portrait()                          # the scene's first frame
    assert emu.status()["made"] == made                  # nothing made in the frame: only kept rows copied
    swapped = _compare(emu, art, stock, first, SHEETS, tone)
    assert sorted(swapped) == sorted([("bigheads10.png" if age >= 900 else "bigheads00.png"),
                                      "highrez_bodies_final2.png"])


def test_the_event_popups_portrait(vanilla_dir, built, art):
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=True, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Ann")
    stock = emu.draw_event_portrait()
    assert emu.install() == 1 and emu.set_tone(0, 2) == 1
    swapped = _compare(emu, art, stock, emu.draw_event_portrait(), SHEETS, 2)
    assert "female_heads00.png" in swapped and set(swapped) <= {"female_heads00.png", "female_bodies00.png",
                                                                 "female_actions00.png"}


def _tone_picture(emu, name, row, cell, tone, rgba, width=None):
    """VF1Skin_TonePicture on row `row` of `rgba` (an RGBA sheet), handed over as GDI+'s 32-bit ARGB lines: (the
    DLL's answer, the row's pixels after it as RGBA)."""
    import numpy as np
    band = rgba[row * cell:(row + 1) * cell]
    width = band.shape[1] if width is None else width
    bgra = band[..., [2, 1, 0, 3]].copy()
    text = emu.alloc(2 * (len(name) + 1))
    emu.u.mem_write(text, name.encode("utf-16-le") + b"\0\0")
    buf = emu.alloc(bgra.nbytes)
    emu.u.mem_write(buf, bgra.tobytes())
    r = emu.call(emu.exports["VF1Skin_TonePicture"], (text, row, cell, tone, buf, width), max_ins=4_000_000_000)
    out = np.frombuffer(bytes(emu.u.mem_read(buf, bgra.nbytes)), np.uint8).reshape(bgra.shape)
    return r, out[..., [2, 1, 0, 3]].astype(int)


@pytest.mark.parametrize("name,row,cell,tone", [("bigheads00.png", HEAD, 94, 8), ("bigheads10.png", 3, 94, 2),
                                                ("highrez_bodies_final2.png", BODY, 164, 5)])
def test_change_appearances_preview_is_toned_as_the_game_draws_the_row(vanilla_dir, built, art, name, row, cell, tone):
    """vf1fun's Change Appearance picker hands a row it read from the game's picture to VF1Skin_TonePicture: the skin
    comes back in vf1_skin_art's recolour (as every draw of the game's), everything else and all alpha untouched."""
    np, recolour, sheet, mask = art
    emu = _emu(vanilla_dir, built, art)
    a, m = sheet(name), mask(name)
    assert _tone_picture(emu, name, row, cell, tone, a)[0] == 0          # skin tones not installed yet: nothing
    assert emu.install() == 1
    r, made = _tone_picture(emu, name, row, cell, tone, a)
    assert r == 1
    rows = slice(row * cell, (row + 1) * cell)
    want = recolour(a, m, row * cell, cell, tone, name).astype(int)
    skin = (m[rows] > 0) & (a[rows][..., 3] > 0)
    assert skin.any()
    lips = ~skin & (want[..., :3] != a[rows][..., :3].astype(int)).any(-1)      # a head sheet's lips, toned too
    assert (made[~skin & ~lips] == a[rows][~skin & ~lips]).all() and (made[..., 3] == a[rows][..., 3]).all()
    skin = skin | lips
    assert np.abs(made[skin][:, :3] - want[skin][:, :3]).max() <= 1
    assert (made[skin][:, :3] != a[rows][skin][:, :3]).any()
    # never toned: the game's own skin (15), no tone, another picture, the wrong width, a row past the end
    for bad in ((name, row, cell, 15, None), (name, row, cell, 0, None), ("speech_bubble.png", row, cell, tone, None),
                (name, row, cell, tone, a.shape[1] - 1)):
        n, rw, c, t, w = bad
        r, out = _tone_picture(emu, n, rw, c, t, a, w)
        assert r == 0 and (out == a[rw * c:(rw + 1) * c]).all(), bad
    text = emu.alloc(2 * (len(name) + 1))
    emu.u.mem_write(text, name.encode("utf-16-le") + b"\0\0")
    buf = emu.alloc(4 * a.shape[1] * cell)
    assert emu.call(emu.exports["VF1Skin_TonePicture"], (text, a.shape[0] // cell, cell, tone, buf, a.shape[1]),
                    max_ins=50_000_000) == 0                                 # a row past the sheet's end


def test_change_appearances_preview_shows_the_same_lips_as_the_game(vanilla_dir, built, art):
    """The lips (vf1_skin_art.lip_pixels, never in the mask) in Change Appearance's preview (VF1Skin_TonePicture) are
    the very pixels the game draws for that big head in that tone: the whole row the same, lips and all."""
    np, _recolour, sheet, mask = art
    lips = 0
    for female, name, tone in ((False, "Bob", 1), (True, "Ann", 7), (False, "Bob", 10)):
        emu = _emu(vanilla_dir, built, art)
        emu.villager(female=female, age=600, head=HEAD, body=BODY, pose=0)
        emu.name(0, name)
        stock = emu.draw_portrait()
        assert emu.install() == 1 and emu.set_tone(0, tone) == 1
        drawn = emu.draw_portrait()
        heads = [(was, now) for was, now in zip(stock, drawn) if was["file"].startswith("bigheads")]
        assert heads
        for was, now in heads:
            fname = was["file"]
            a = sheet(fname)
            w, h, data = emu.surface_pixels(now["surface"])
            game = np.frombuffer(data, np.uint8).reshape(h, w, 4).astype(int)
            row = was["rect"][1] // h
            r, preview = _tone_picture(emu, fname, row, h, tone, a)
            assert r == 1
            assert (preview == game).all(), (fname, row, tone)
            m = mask(fname)[row * h:(row + 1) * h] > 0
            lips += int((~m & (game[..., :3] != a[row * h:(row + 1) * h][..., :3]).any(-1)).sum())
    assert lips > 0                     # the preview's lips are toned, as the game's


def _tree(emu, people):
    """Generation 1 of the Family Tree: `people` (place, name, sex, head, body, slot)."""
    import skin_emu
    tree = skin_emu.TREE
    emu.w32(tree, 1)
    record = tree + 1 * 0x6C8 - 0x6C4
    emu.u.mem_write(record, b"\x01")
    children = 0
    for place, name, sex, head, body, slot in people:
        peep = record + (4 if place == 0 else 0xDC if place == 1 else 0x1B8 + (place - 2) * 0xD8)
        emu.u.mem_write(peep, name.encode() + b"\0")
        emu.u.mem_write(peep + 0x1A, b"\x01")
        for off, v in ((0x1C, sex), (0x20, head), (0x24, body), (0x28, slot)):
            emu.w32(peep + off, v)
        children = max(children, place - 1)
    emu.w32(record + 0x1B4, children)
    return record


def test_the_family_tree_parents_and_children(vanilla_dir, built, art):
    import picture_emu as pe
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Bob")
    v1 = pe.VILLAGER0 + 0x145FC
    emu.u.mem_write(v1, bytes(emu.u.mem_read(pe.VILLAGER0, 0x145FC)))
    emu.w32(v1 + 0x2A38, 1)
    emu.name(1, "Ann")
    v2 = pe.VILLAGER0 + 2 * 0x145FC
    emu.u.mem_write(v2, bytes(emu.u.mem_read(pe.VILLAGER0, 0x145FC)))
    emu.name(2, "Cid")
    record = _tree(emu, [(0, "Bob", 0, HEAD, BODY, 0), (1, "Ann", 1, HEAD, BODY, 1), (2, "Cid", 0, HEAD, BODY, 2)])
    sites = ((0x439CC6, record + 4), (0x439E01, record + 0xDC), (0x439FA0, record + 0x1B8))
    stock = [emu.draw_tree_person(site, record, peep) for site, peep in sites]
    assert emu.install() == 1
    for slot, tone in ((0, 4), (1, 7), (2, 10)):
        assert emu.set_tone(slot, tone) == 1
    for (site, peep), was, tone in zip(sites, stock, (4, 7, 10)):
        swapped = _compare(emu, art, was, emu.draw_tree_person(site, record, peep), SHEETS, tone)
        assert swapped, hex(site)


def test_a_draw_with_no_person_noted_is_never_touched(vanilla_dir, built, art):
    """After every hooked draw the tone noted is back to none: a blit of a sheet of people from anywhere else (the
    Picture Maker's catalogue does it in the game too) is the game's own."""
    import struct
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Bob")
    assert emu.install() == 1 and emu.set_tone(0, TONE) == 1
    emu.draw_house()
    made = emu.status()["made"]
    emu.blits = []
    grid = emu.grid(0xA1)
    surface = emu.r32(emu.r32(grid + 4))
    one = struct.unpack("<I", struct.pack("<f", 1.0))[0]
    emu.call(0x404C30, (surface, 10, 10, 0, 91 * BODY, 91, 91 * (BODY + 1), one, one, 0), ecx=emu.impl)
    assert emu.blits[0]["surface"] == surface and emu.status()["made"] == made


# ------------------------------------------------------------------------------------------------ the pictures
def test_a_toned_family_picture(vanilla_dir, built, art, tmp_path):
    """A family of five in five tones, each next to the game's own, drawn by the game's own blitter. Saved to
    VF1_SKIN_PICTURES when it is set."""
    np, _recolour, sheet, mask = art
    image = pytest.importorskip("PIL.Image")
    emu = _emu(vanilla_dir, built, art)
    assert emu.install() == 1
    people = [(False, 700, 7, 12, 3), (True, 650, 21, 30, 8), (True, 300, 4, 2, 5), (False, 200, 33, 18, 10),
              (True, 90, 15, 40, 1)]
    columns = []
    for female, age, head, body, tone in people:
        emu.villager(female=female, age=age, head=head, body=body, pose=0)
        emu.name(0, "Pat")
        fx, fy = emu.feet()
        size, origin = 120, (fx - 60, fy - 110)
        pair = []
        for t in (15, tone):
            emu.set_tone(0, t)
            blits = emu.draw_house(0.999)        # see-through by a hair: the game's own pixel loop draws it
            pair.append(np.frombuffer(emu.picture((104, 142, 78), blits, size, size, origin), np.uint8)
                        .reshape(size, size, 3))
        assert (pair[0] != pair[1]).any()
        columns.append(np.concatenate(pair, 0))
    picture = np.concatenate(columns, 1)
    out = os.environ.get("VF1_SKIN_PICTURES")
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        image.fromarray(picture).resize((picture.shape[1] * 3, picture.shape[0] * 3), image.NEAREST).save(
            Path(out) / "vf1_toned_family_house.png")
