"""Family Tree portraits show the person's skin tone (a port of the Virtual Villagers Fun Patcher's).

Each family member carries the tone the Skin Tones file keeps for them, found as vf1skin.dll finds the person it draws
(vf1_genealogy.read_skin_tones: someone in the house by villager slot, sex and stored name; anyone else by their
Family Tree place), and the tree draws their head from a copy of the head sheet toned as the game tones that row
(vf1_people_pictures.toned_row: vf1_skin_art, the recolor tests/test_skin_tone_draw.py holds to the DLL).  A head
with no tone, Default/Base Game, Skin Tones off, or a sheet that is not the game's own is drawn exactly as before.

The family is the made-up six-generation fixture save (tests/fixtures/vf1_saves).  The pixel tests need
VF1_VANILLA_DIR (only read: its two head sheets are copied); the one against the DLL also needs the 32-bit toolchain.
"""
from __future__ import annotations

import shutil
from datetime import datetime

import pytest

import test_skin_tones_tool as tst
import vf1_family_tree as ft
import vf1_genealogy as gen
import vf1_skin_tones as sk
from test_rename_family import options_bytes
from test_skin_tone_draw import art, built  # noqa: F401  (fixtures: the vanilla sheets and masks, the built DLL)

P = tst.person
TONES = [P(11, 1, "Vesta", 1, 1, 1), P(0, 0, "Bengor", 10, 10, 2), P(1, 0, "Input", 5, 5, 3),
         P(2, 0, "Dico", 15, 15, 4), P(3, 1, "Pennella", 8, 8, 5),
         # the departed, by their Family Tree place (generation, place: 0 parent 1, 1 parent 2, 2.. children)
         P(-1, 0, "Brunolo ", 7, 7, 8, head=18, body=24, gen=(5, 0), place=(1, 0)),
         P(-1, 1, "Atlas", 10, 10, 9, head=25, body=2, gen=(5, 0), place=(3, 0)),
         P(-1, 1, "Pam", 1, 1, 13, head=33, body=24, gen=(4, 0), place=(3, 0)),
         # a namesake in the wrong place and of the other sex: never Logi's
         P(-1, 1, "Logi", 4, 4, 14, head=25, body=8, gen=(5, 0), place=(6, 0)),
         P(-1, 0, "Bono", 4, 4, 15, head=25, body=33, gen=(3, 0), place=(2, 0))]
WANT = {"Vesta": 1, "Bengor": 10, "Input": 5, "Dico": 15, "Pennella": 8, "Brunolo ": 7, "Atlas": 10, "Pam": 1,
        "Logi": 0, "Bono": 0, "Tilde": 0, "Soonie": 0}


def _family(root, tones=TONES, save_hash=None):
    folder = root / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    (folder / "Virtual Families0.ldw").write_bytes(options_bytes(["Lorsieab2", "", "", "", ""]))
    save = tst.fixture(tst.SIX_GEN)
    (folder / "Virtual Families1.ldw").write_bytes(save)
    if tones is not None:
        path = sk.sidecar_path(folder, 1)
        path.parent.mkdir(parents=True)
        path.write_bytes(tst.build(save, tones, save_hash=save_hash))
    return folder


def _by_name(village):
    return {p.name: p for p in village.people.values()}


def test_each_member_carries_the_tone_the_dll_draws_them_in(tmp_path):
    people = _by_name(gen.load_village(_family(tmp_path), slot=1))
    assert {name: people[name].skin_tone for name in WANT} == WANT
    assert "skin tone: Ebony" in gen.describe_person(None, people["Bengor"])
    assert "skin tone: Default/Base Game" in gen.describe_person(None, people["Dico"])
    assert "skin tone" not in gen.describe_person(None, people["Bono"])


def test_no_file_or_another_familys_file_gives_no_tone(tmp_path):
    for k, (tones, other) in enumerate(((None, None), (TONES, 12345))):
        folder = _family(tmp_path / str(k), tones, other)
        if other is not None:           # another family's file: its generations do not match either
            path = sk.sidecar_path(folder, 1)
            path.write_bytes(tst.build(tst.fixture(tst.SIX_GEN), TONES, generations=3, save_hash=other))
        village = gen.load_village(folder, slot=1)
        assert all(p.skin_tone == 0 for p in village.people.values())


def test_the_sheet_is_the_games_own_unless_a_toned_one_is_there(tmp_path):
    people = _by_name(gen.load_village(_family(tmp_path), slot=1))
    present = {"male_heads00.png": "m", "female_heads00.png": "f", ft.toned_name(10, "male_heads00.png"): "t"}
    assert ft.sheet_name(gen.GAME, people["Bengor"], present) == ft.toned_name(10, "male_heads00.png")
    assert ft.sheet_name(gen.GAME, people["Bengor"]) == "male_heads00.png"           # no sheets given
    assert ft.sheet_name(gen.GAME, people["Vesta"], present) == "female_heads00.png"   # her toned sheet is not there
    assert ft.sheet_name(gen.GAME, people["Dico"], present) == "male_heads00.png"      # Default/Base Game
    assert ft.sheet_name(gen.GAME, people["Bono"], present) == "male_heads00.png"      # no tone kept


def _game(tmp_path, vanilla_dir, on=True):
    game = tmp_path / "game"
    (game / "Images").mkdir(parents=True)
    for name in ("male_heads00.png", "female_heads00.png"):
        shutil.copyfile(vanilla_dir / "Images" / name, game / "Images" / name)
    files = game / "Virtual Families 1 Patcher Files"
    files.mkdir()
    (files / "vf1skin.dll").write_bytes(b"stand-in")
    (files / "settings.ini").write_bytes(b"[Patches]\r\nSkinTones=%d\r\n" % (1 if on else 0))
    return game / "Images"


def test_the_tree_draws_each_head_toned_as_the_game_tones_its_row(tmp_path, vanilla_dir):
    import vf1_people_pictures as pp
    import vf1_picture_image as pi
    folder = _family(tmp_path)
    images = _game(tmp_path, vanilla_dir)
    village = gen.load_village(folder, slot=1)
    present = ft.sheets_present(gen.GAME, images, village)
    toned = {name for name in present if name.startswith("vf1skin_")}
    assert toned == {ft.toned_name(t, "female_heads00.png") for t in (1, 8, 10)} | \
        {ft.toned_name(t, "male_heads00.png") for t in (5, 7, 10)}
    art = pp.Art(images.parent, "game")
    people = _by_name(village)
    for name in ("Bengor", "Vesta", "Atlas", "Brunolo "):
        p = people[name]
        own = ft.sheet_name(gen.GAME, p)
        sheet = ft.sheet_name(gen.GAME, p, present)
        assert sheet == ft.toned_name(p.skin_tone, own)
        made, source = pi.decode_png(present[sheet].read_bytes()), art.image(own)
        band = pp.toned_row(art, own, p.head * ft.HEAD_H, ft.HEAD_H, p.skin_tone)
        x0 = ft.HEAD_FRAME * ft.HEAD_W
        face = made.sub(x0, p.head * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H)
        assert face == band.sub(x0, 0, ft.HEAD_W, ft.HEAD_H)                     # the game's toned row
        assert face != source.sub(x0, p.head * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H)  # and not the untoned face
        assert face.data[3::4] == source.sub(x0, p.head * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H).data[3::4]
        assert ft.head_boxes(present[sheet]) == ft.head_boxes(present[own])     # placed exactly as before
    # every other row's face is the game's own
    sheet = present[ft.toned_name(10, "male_heads00.png")]
    made, source = pi.decode_png(sheet.read_bytes()), art.image("male_heads00.png")
    x0 = ft.HEAD_FRAME * ft.HEAD_W
    for row in range(source.height // ft.HEAD_H):
        if row != people["Bengor"].head:
            assert made.sub(x0, row * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H) == \
                source.sub(x0, row * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H)


def test_skin_tones_off_or_a_changed_sheet_draws_every_head_as_before(tmp_path, vanilla_dir):
    village = gen.load_village(_family(tmp_path), slot=1)
    images = _game(tmp_path / "off", vanilla_dir, on=False)
    assert set(ft.sheets_present(gen.GAME, images, village)) == {"male_heads00.png", "female_heads00.png"}
    images = _game(tmp_path / "changed", vanilla_dir)
    (images / "male_heads00.png").write_bytes((images / "male_heads00.png").read_bytes() + b"\0")
    names = set(ft.sheets_present(gen.GAME, images, village))
    assert not any(n.endswith("_male_heads00.png") for n in names)        # the changed sheet: as the game draws it
    assert ft.toned_name(1, "female_heads00.png") in names


class _FrozenClock(datetime):
    """The title's date and time (vf1_family_tree.title_counts reads datetime.now()) held at one minute, so two
    renders made a moment apart cannot differ there."""
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 8, 12, 0, 0, tzinfo=tz)


def test_a_family_with_no_tones_draws_the_same_tree_as_before(tmp_path, vanilla_dir, monkeypatch):
    monkeypatch.setattr(ft, "datetime", _FrozenClock)
    folder = _family(tmp_path, tones=None)
    images = _game(tmp_path, vanilla_dir)
    village, edits, lay = ft.build(folder, gen.GAME, 1)
    present = ft.sheets_present(gen.GAME, images, village, edits)
    assert present == ft.sheets_present(gen.GAME, images)
    svg = ft.to_svg(ft.scene(lay, gen.GAME_TITLE, present, images), present)
    assert "2026-12-08 12:00" in svg                # the title's time is the frozen one
    assert svg == ft.to_svg(ft.scene(lay, gen.GAME_TITLE, ft.sheets_present(gen.GAME, images), images),
                            ft.sheets_present(gen.GAME, images))


def test_the_tree_change_appearance_and_the_game_agree(tmp_path, vanilla_dir, built, art):
    """The same person's head row: the tree's toned face, and VF1Skin_TonePicture (Change Appearance's preview and,
    through ToneCells, the game's own draw) on that row, to one color level."""
    from test_skin_tone_draw import _emu, _tone_picture
    import vf1_picture_image as pi
    np, _recolour, sheet, _mask = art
    village = gen.load_village(_family(tmp_path), slot=1)
    present = ft.sheets_present(gen.GAME, _game(tmp_path, vanilla_dir), village)
    emu = _emu(vanilla_dir, built, art)
    assert emu.install() == 1
    for name in ("Bengor", "Vesta", "Pennella"):
        p = _by_name(village)[name]
        own = ft.sheet_name(gen.GAME, p)
        r, row = _tone_picture(emu, own, p.head, ft.HEAD_H, p.skin_tone, sheet(own))
        assert r == 1
        made = pi.decode_png(present[ft.sheet_name(gen.GAME, p, present)].read_bytes())
        x0 = ft.HEAD_FRAME * ft.HEAD_W
        face = np.frombuffer(bytes(made.sub(x0, p.head * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H).data),
                             np.uint8).reshape(ft.HEAD_H, ft.HEAD_W, 4).astype(int)
        game = row[:, x0:x0 + ft.HEAD_W]
        assert (face[..., 3] == game[..., 3]).all()
        assert np.abs(face[..., :3] - game[..., :3])[game[..., 3] > 0].max() <= 1
