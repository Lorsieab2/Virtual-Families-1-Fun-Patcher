"""The Picture Maker (patcher/vf1_picture_maker.py, vf1_people_pictures.py, vf1_picture_image.py).

Everywhere: a synthetic game folder (small sheets whose every cell has its own colour, a synthetic
Assets\\animpts.dat) and synthetic saves check the part selection, the life stages, the layer order, every
export size, transparency, the patched and stock looks, a save with no family, and the window.

With VF1_VANILLA_DIR (a copy of the vanilla game; only read): tests/picture_emu.py runs the game's own
drawing code in Unicorn and every draw the renderer plans must equal the game's (file, cell, place, scale,
alpha); the game's own blitter 0x404C30 draws children and ghosts over three colours and the renderer's
pixels must give exactly the same screen; and an adult's PNG must equal, pixel for pixel, the cells
composited by Pillow at the places the emulated game drew them.  The same for everything that can be carried:
every carried number under every animation, every carried picture's PNG, the game's own animation start
0x485D50, and the carried numbers read from the exe's carry steps.
"""
from __future__ import annotations

import os
import random
import struct
import sys
import tkinter as tk
from pathlib import Path

import pytest
import vf1_save_layout as layout
import vf1_people_pictures as pp
import vf1_picture_image as pi
import vf1_picture_maker as pm
import vf1_save as vs
import vf1_skin_tones as tones
from test_vf1_save import build_save, family_record, peep, villager_record

ROOT = Path(__file__).resolve().parents[1]
CELL = {}          # synthetic sheets: (cell w, cell h) per image id


# ------------------------------------------------------------------ a synthetic game folder
def _sheet(image: int, file_index: int) -> pi.Image:
    _stem, cols, rows, files = pp.IMAGES[image]
    per_file = cols // files
    cw, ch = CELL.get(image, (6, 5))
    img = pi.Image(per_file * cw, rows * ch)
    for r in range(rows):
        for c in range(per_file):
            colour = ((image * 7) % 256, (file_index * per_file + c) * 4 % 256, r * 5 % 256, 255)
            for y in range(r * ch, r * ch + ch):
                for x in range(c * cw + 1, c * cw + cw):       # column 0 of each cell is see-through
                    at = (y * img.width + x) * 4
                    img.data[at:at + 4] = bytes(colour)
    return img


def _animpts() -> bytes:
    bodies = bytearray(57 * 0xCA4)
    for pose in range(57):
        for k in range(4):
            block = pose * 0xCA4 + 4 + k * 0x328
            for row in range(50):
                struct.pack_into("<ii", bodies, block + 8 + row * 8, 2, 1)          # the neck
                struct.pack_into("<ii", bodies, block + 0x198 + row * 8, 3, 4)      # the feet
    heads = bytearray(30 * 0x328)
    for block in range(30):
        for row in range(50):
            struct.pack_into("<ii", heads, block * 0x328 + 0x198 + row * 8, -5, -1)
    return struct.pack("<I", len(bodies)) + bytes(bodies) + struct.pack("<I", len(heads)) + bytes(heads)


@pytest.fixture(scope="module")
def game(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("game") / "Virtual Families"
    (folder / "Images").mkdir(parents=True)
    (folder / "Assets").mkdir()
    (folder / "Assets" / "animpts.dat").write_bytes(_animpts())
    for image in pp.IMAGES:
        for k, name in enumerate(pp.image_files(image)):
            (folder / "Images" / name).write_bytes(_sheet(image, k).to_png())
    return folder


@pytest.fixture
def art(game) -> pp.Art:
    return pp.Art(game)


ADULT = pp.Person(female=True, age=600, head=7, body=9)


# ------------------------------------------------------------------ part selection
def test_part_selection(art):
    plan = pp.house_plan(art, ADULT, pp.HouseView(pose=pp.STANDING_POSE))
    by = {d.what: d for d in plan}
    assert by["body"].file == "female_actions00.png" and by["body"].rect == (14 * 6, 9 * 5, 15 * 6, 10 * 5)
    assert by["head"].file == "female_heads00.png" and by["head"].rect == (5 * 6, 7 * 5, 6 * 6, 8 * 5)
    male = pp.house_plan(art, pp.Person(False, 600, 3, 4), pp.HouseView(pose=2, direction=3, head_turn=0))
    body = next(d for d in male if d.what == "body")
    assert body.file == "male_bodies00.png" and body.rect[0] == (2 + 8 * 3) * 6      # step + 8 x direction
    sit = next(d for d in pp.house_plan(art, ADULT, pp.HouseView(pose=50)) if d.what == "body")
    assert sit.file == "female_sit00.png" and sit.rect[0] == 3 * 6
    old = next(d for d in pp.house_plan(art, pp.Person(True, 900, 7, 9), pp.HouseView()) if d.what == "head")
    assert old.file == "female_heads10.png" and old.rect[0] == 5 * 6          # column 5 + 12: the 10 file
    portrait = {d.what: d for d in pp.portrait_plan(art, ADULT, expression=2)}
    assert portrait["body"].file == "highrez_bodies_final2.png" and portrait["body"].rect[0] == 6   # female: column 1
    assert portrait["head"].file == "bigheads00.png" and portrait["head"].rect[0] == (3 + 2) * 6
    old_portrait = {d.what: d for d in pp.portrait_plan(art, pp.Person(False, 950, 1, 1), expression=4)}
    assert old_portrait["head"].file == "bigheads10.png" and old_portrait["head"].rect[0] == 1 * 6
    (outfit,) = pp.outfit_plan(art, False, 33)
    assert outfit.file == "male_actions00.png" and outfit.rect == (14 * 6, 33 * 5, 15 * 6, 34 * 5)
    assert outfit.scale == pi.f32(0.7)
    carried = [d for d in pp.house_plan(art, ADULT, pp.HouseView(carried=pp.CARRYING_CELLS + 8)) if d.what == "carried"]
    assert carried[0].file == "collectables_small.png" and carried[0].rect == (2 * 6, 1 * 5, 3 * 6, 2 * 5)


def test_every_choice_draws(art):
    for pose, _label in pp.pose_choices():
        for direction in range(4):
            assert pp.render(art, {"view": "house", "female": True, "age": 300, "pose": pose, "direction": direction})
    for turn in range(pp.HEAD_TURNS):
        assert pp.render(art, {"view": "house", "female": False, "age": 900, "head_turn": turn})
    for value, _label in pp.carried_choices():
        assert pp.render(art, {"view": "house", "female": True, "age": 600, "carried": value})
    with pytest.raises(pi.PictureError):
        pp.render(art, {"view": "house", "female": True, "head": 50})


# ------------------------------------------------------------------ life stages
def test_life_stage_by_age():
    assert [pp.stage_name(y * 20) for y in (0, 1, 3, 4, 12, 13, 17, 18, 44, 45, 90)] == [
        "Baby", "Toddler", "Toddler", "Child", "Child", "Teen", "Teen", "Adult", "Adult", "Elder", "Elder"]
    assert pp.body_scale(0) == 0.5 and pp.head_scale(0) == pi.f32(0.8)
    assert pp.body_scale(280) == pp.head_scale(280) == 1.0                   # full size from 14
    assert pi.percent_scale(pp.body_scale(279)) == (89, pi.f32(0.89))        # 279 / 700 + 0.5, cut to a percent
    assert pi.percent_scale(pp.head_scale(279)) == (99, pi.f32(0.99))
    sizes = [pi.percent_scale(pp.body_scale(age))[0] for age in range(0, 280, 20)]
    assert sizes == sorted(sizes) and sizes[0] == 50                        # smaller each year younger
    ages = [a for a, _label in pp.age_choices()]
    assert ages[:14] == [y * 20 for y in range(14)] and ages[-1] == pp.OLD_FROM


def test_children_are_drawn_smaller(art):
    child = pp.render(art, {"view": "house", "female": True, "age": 0, "shadow": False})
    adult = pp.render(art, {"view": "house", "female": True, "age": 600, "shadow": False})
    assert child.bbox() is not None and child.width < adult.width and child.height < adult.height


# ------------------------------------------------------------------ layer order
def test_layer_order(art):
    behind = pp.house_plan(art, pp.Person(True, 600, 1, 1, babies=2), pp.HouseView(direction=0, carried=5))
    assert [d.what for d in behind] == ["shadow", "baby on the way", "baby on the way", "carried", "body", "head"]
    front = pp.house_plan(art, pp.Person(True, 600, 1, 1, babies=1), pp.HouseView(direction=1, carried=5))
    assert [d.what for d in front] == ["shadow", "body", "head", "baby on the way", "carried"]
    ghost = pp.house_plan(art, ADULT, pp.HouseView(ghost=True))
    assert [d.what for d in ghost] == ["body", "head"] and {d.alpha for d in ghost} == {pi.f32(0.75)}
    assert [d.what for d in pp.portrait_plan(art, ADULT)] == ["body", "head"]
    # the head is drawn over the body: where both are, the head's colour shows
    picture = pp.render_plan(art, [d for d in pp.house_plan(art, ADULT, pp.HouseView(shadow=False))])
    head_colour = (0x9C * 7 % 256, 5 * 4, 7 * 5, 255)
    assert head_colour in {picture.pixel(x, y) for x in range(picture.width) for y in range(picture.height)}


# ------------------------------------------------------------------ everything that can be carried
NEVER_SHOWN = {pp.UNSHOWN_BUNDLE, 12, 21, 24, 32, 33, 43, 45, 78 + 48, 78 + 63, *range(78 + 67, 78 + 72)}


def test_every_carried_picture_is_offered():
    """All 78 cells of carrying.png and all 72 of collectables_small.png, each once, each named, the ones the game
    never shows marked so (with the reason) and listed after the ones it shows."""
    things = pp.carried_things()
    assert len(things) == 150 and len({t.value for t in things}) == 150
    assert sorted((t.file, t.cell) for t in things) == sorted(
        [("carrying.png", k) for k in range(78)] + [("collectables_small.png", k) for k in range(72)])
    assert {t.value for t in things if not t.shown} == NEVER_SHOWN
    for t in things:
        assert t.name and t.kind and (t.shown or t.why)
        assert ("(never shown in the game)" in t.label()) == (not t.shown)
        assert t.value == pp.UNSHOWN_BUNDLE or t.value == (t.cell if t.file == "carrying.png" else 78 + t.cell)
        assert ("Position not from the game" in t.note()) == (t.value == pp.UNSHOWN_BUNDLE)
        assert all(a in pp.ACTION_CAPTIONS for a in t.actions)
        assert t.shown == bool(t.actions) or t.value == 78 + 48          # the blue sock has an action, vanishes
    choices = pp.carried_choices()
    assert choices[0] == (-1, "Nothing") and len(choices) == 151
    shown = [v for v, label in choices[1:] if "never shown" not in label]
    assert choices[1:len(shown) + 1] == [(v, l) for v, l in choices[1:] if "never shown" not in l]   # shown first
    assert len(pp.CARRYING_NAMES) == 78 and len(set(pp.CARRYING_NAMES)) == 78
    assert sorted(c for cells in pp.CARRYING_KINDS.values() for c in cells) == list(range(78))


def test_carried_action_captions_are_the_games():
    import vf1_game_mechanics as gm
    captions = {k: c.strip() for k, c, _outs in gm.ACTION_LIST}
    for action, caption in pp.ACTION_CAPTIONS.items():
        if action not in (91, 92):                     # the drops on the TV remote and the shed door
            assert captions[action] == caption, action
    assert {91, 92} <= {a for acts in pp.CARRIED_BY.values() for a in acts}
    assert set(pp.CARRIED_BY) | set(pp.CARRYING_UNUSED) | {pp.BUNDLE} == set(range(78))
    assert not set(pp.CARRIED_BY) & set(pp.CARRYING_UNUSED)


def test_animations(art):
    choices = pp.animation_choices()
    assert len(choices) == 25 and len(pp.ANIMATION_EXAMPLES) == 24 and choices[0][0] == pp.NO_ANIMATION
    for k, label in choices[1:]:
        assert ("px lower" in label) == (k in pp.CARRY_LOWER)
        assert ("never played" in label) == (k in pp.UNPLAYED_ANIMATIONS)
    base = pp.HouseView(pose=3, direction=1, carried=5)
    assert pp.view_pose(base) == (3, 1)
    assert pp.view_pose(pp.HouseView(pose=3, direction=1, animation=23)) == (55, 2)
    assert pp.view_pose(pp.HouseView(pose=3, direction=1, animation=0)) == (2, 1)       # keeps the walking direction
    assert pp.view_pose(pp.HouseView(pose=50, direction=2, animation=4)) == (50, 2)     # keeps both
    person = pp.Person(True, 600, 1, 1, babies=3)

    def spots(animation):
        return [(d.what, d.x, d.y) for d in pp.house_plan(art, person, pp.HouseView(carried=5, animation=animation))
                if d.what != "body" and d.what != "head" and d.what != "shadow"]
    plain = spots(pp.NO_ANIMATION)
    for animation, lower in pp.CARRY_LOWER.items():
        pose = pp.ANIMATIONS[animation][0]
        body_lower = 20 if pose in pp.LOWERED_POSES else 0
        assert spots(animation) == [(w, x, y + lower + body_lower) for w, x, y in plain], animation
    shadows = [d.what for d in pp.house_plan(art, person, pp.HouseView(animation=pp.NO_SHADOW_ANIMATION))]
    assert "shadow" not in shadows
    bundle = [d for d in pp.house_plan(art, ADULT, pp.HouseView(carried=pp.UNSHOWN_BUNDLE))
              if d.what.startswith("carried")]
    one_baby = [d for d in pp.house_plan(art, pp.Person(True, 600, 7, 9, babies=1), pp.HouseView())
                if d.what == "baby on the way"]
    assert [(d.file, d.rect, d.x, d.y) for d in bundle] == [(d.file, d.rect, d.x, d.y) for d in one_baby]
    for value, _label in pp.carried_choices():
        assert pp.render(art, {"view": "house", "female": True, "age": 600, "carried": value, "animation": 23})


# ------------------------------------------------------------------ sizes and transparency
@pytest.mark.parametrize("size, expect", [("1x", 1), ("2x", 2), ("4x", 4)])
def test_every_scale_gives_its_size(art, size, expect):
    image = pp.render(art, {"view": "house", "female": True, "age": 600})
    cropped = image.cropped(pi.MARGIN)
    out = pi.export(image, **pm.export_options(size))
    assert (out.width, out.height) == (cropped.width * expect, cropped.height * expect)
    bare = pi.export(image, **pm.export_options(size, margin=False))
    box = image.bbox()
    assert (bare.width, bare.height) == ((box[2] - box[0]) * expect, (box[3] - box[1]) * expect)


def test_a_custom_size(art):
    image = pp.render(art, {"view": "portrait", "female": False, "age": 600})
    cropped = image.cropped(pi.MARGIN)
    assert (lambda o: (o.width, o.height))(pi.export(image, **pm.export_options("custom", "300", "200"))) == (300, 200)
    wide = pi.export(image, **pm.export_options("custom", "150", ""))
    assert wide.width == 150 and wide.height == max(1, round(cropped.height * 150 / cropped.width))
    tall = pi.export(image, **pm.export_options("custom", "", "90"))
    assert tall.height == 90
    for bad in (("x", ""), ("0", "")):
        with pytest.raises(pi.PictureError):
            pm.export_options("custom", *bad)
    with pytest.raises(pi.PictureError):
        pi.export(image, **pm.export_options("custom", "", ""))
    with pytest.raises(pi.PictureError):
        pi.export(image, **pm.export_options("custom", str(pi.MAX_SIDE + 1), ""))


def test_transparency(art, tmp_path):
    path = pi.save_png(pp.render(art, {"view": "house", "female": True, "age": 600}), tmp_path / "a.png")
    data = path.read_bytes()
    assert data[:8] == pi.PNG_MAGIC and data[24:26] == bytes([8, 6])       # 8-bit RGBA
    image = pi.decode_png(data)
    corners = [image.pixel(x, y) for x in (0, image.width - 1) for y in (0, image.height - 1)]
    assert all(c[3] == 0 for c in corners)
    assert any(image.data[3::4]) and 0 in image.data[3::4]
    shown = image.on_checks()
    assert all(shown.data[3::4][k] == 255 for k in range(0, shown.width * shown.height, 97))


def test_the_ghost_is_see_through(art):
    for draw in pp.house_plan(art, ADULT, pp.HouseView(ghost=True)):
        layer = pp.layer(art, draw)
        assert set(layer.data[3::4]) == {0, (255 * 191 + 0x7F) >> 8}        # alpha 0.75: 191 of 255, then (a A + 127) >> 8
    ghost = pp.render(art, {"view": "house", "female": True, "age": 600, "ghost": True})
    assert 0 < max(ghost.data[3::4]) < 255                                  # head over body: still see-through


def test_png_round_trip_and_over_rule():
    rng = random.Random(3)
    image = pi.Image(17, 9, bytes(rng.randrange(256) for _ in range(17 * 9 * 4)))
    assert pi.decode_png(image.to_png()) == image
    canvas = pi.Image(2, 1, bytes([10, 20, 30, 255, 0, 0, 0, 0]))
    canvas.draw(pi.Image(2, 1, bytes([200, 100, 0, 128, 7, 8, 9, 64])), 0, 0)
    assert canvas.pixel(1, 0) == (7, 8, 9, 64)                              # onto nothing: itself
    assert canvas.pixel(0, 0)[3] == 255 and 10 < canvas.pixel(0, 0)[0] < 200


# ------------------------------------------------------------------ patched and stock looks
def test_patched_and_stock_looks(game, tmp_path):
    folder = tmp_path / "patched game"
    import shutil
    shutil.copytree(game, folder)
    stock = (folder / "Images" / "carrying.png").read_bytes()
    originals = folder / pp.ORIGINALS / "Images"
    originals.mkdir(parents=True)
    (originals / "carrying.png").write_bytes(stock)                        # the patcher's backup of the stock one
    patched = pi.Image(13 * 6, 6 * 5)
    patched.data[:] = bytes([1, 2, 3, 255]) * (13 * 6 * 6 * 5)
    (folder / "Images" / "carrying.png").write_bytes(patched.to_png())     # what Custom Map/Game Images installs
    spec = {"view": "house", "female": True, "age": 600, "shadow": False, "carried": 0, "direction": 1}
    looks = {look: pp.render(pp.Art(folder, look), spec) for look in ("game", "stock", "patched")}
    plain = pp.render(pp.Art(game), spec)
    assert looks["stock"] == plain                                          # the backup: the stock picture
    assert looks["game"] != plain and (1, 2, 3, 255) in {looks["game"].pixel(x, y)
                                                         for x in range(looks["game"].width)
                                                         for y in range(looks["game"].height)}
    assert pp.Art(folder).patched_files() == ["carrying.png"] and pp.Art(game).patched_files() == []
    # the patcher's own picture (payload, shipped with the patcher) is used for the patched look
    payload = tmp_path / "payload"
    (payload / "CustomImages").mkdir(parents=True)
    (payload / "CustomImages" / "carrying.png").write_bytes(patched.to_png())
    assert pp.render(pp.Art(game, "patched", payload=payload), spec) == looks["game"]
    assert (ROOT / "patcher" / "payload" / "CustomImages" / "carrying.png").is_file()
    assert pp.Art(game, "patched").path("carrying.png") == ROOT / "patcher" / "payload" / "CustomImages" / "carrying.png"


# ------------------------------------------------------------------ saves
def _save(folder: Path, slot: int, villagers: dict, tray=(), inventory=None, **gs) -> Path:
    data = bytearray(build_save(villagers, [], family="Picture", **gs))
    head = 24

    def put(gs: int, value: int):
        struct.pack_into("<i", data, head + gs - vs.GS_BASE, value)
    for place, (item, uses) in enumerate(tray):
        put(vs.GS_TOOL_TRAY + place * 8, item)
        put(vs.GS_TOOL_TRAY + place * 8 + 4, uses)
    for field, value in (inventory or {}).items():
        put(vs.GS_INVENTORY + field, value)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"Virtual Families{slot}.ldw"
    path.write_bytes(bytes(data))
    return path


def _sidecar(folder: Path, save: Path, pictures: list[int]):
    payload = vs.read_save(save).payload
    gs = lambda o: struct.unpack_from("<i", payload, o - vs.GS_BASE)[0]
    body = b"VF1OUTFT" + struct.pack("<I", 1) + b"VF1V101\0" + struct.pack("<I", 148)
    body += b"".join(struct.pack("<ii", gs(vs.GS_TOOL_TRAY + k * 8), gs(vs.GS_TOOL_TRAY + k * 8 + 4)) for k in range(8))
    body += b"".join(struct.pack("<i", gs(vs.GS_INVENTORY + f)) for f in (0x108, 0x10C, 0x110, 0x114, 0x118))
    body += struct.pack("<8i", *pictures)
    h = 0xCBF29CE484222325
    for b in body:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    out = folder / layout.DATA / "Outfits" / f"{save.name}.dat"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(body + struct.pack("<Q", h))


def test_the_family_in_a_save(art, tmp_path):
    folder = tmp_path / "Virtual Families - Modded"
    _save(folder, 2, {
        0: villager_record(name="Mama", sex=1, age=640, head=4, body=6, preg=630, babies=2),
        1: villager_record(name="Papa", sex=0, age=950, head=8, body=10),
        2: villager_record(name="Tot", sex=1, age=45, head=2, body=1),
        3: villager_record(name="Away", sex=0, age=400, left=1),
        4: villager_record(name="Gran", sex=1, age=1300, health=0),
        5: villager_record(name="Gone", present=0, age=300),
        6: villager_record(name="Unborn", sex=1, age=0),
    }, pending=(6, -1, -1), tray=[(64, 1), (65, 1), (12, 3)], inventory={0x108: 3, 0x10C: 4, 0x110: 21, 0x114: 22})
    assert [(s.slot, s.family) for s in pp.save_slots(folder)] == [(2, "Picture")]
    things = pp.saved_things(folder, 2)
    labels = [t.item.label for t in things]
    assert labels[:5] == ["Gran (female, elder, 65 years) (deceased)", "Papa (male, elder, 47 years)",
                          "Mama (female, adult, 32 years)", "Tot (female, toddler, 2 years)",
                          "Away (male, adult, 20 years)"]
    assert [t.item.location for t in things[:5]] == ["The family"] * 4 + ["Left home"]
    mama = things[2]
    assert mama.person == pp.Person(True, 640, 4, 6, babies=2) and "expecting twins" in mama.item.detail
    assert things[0].dead and things[0].person.babies == 0
    outfits = [(t.item.id, t.outfit) for t in things if t.outfit]
    # the stock game: every outfit in the tray shows the last one bought of its kind
    assert outfits == [("store:male", (False, 3)), ("store:female", (True, 4)), ("tray:0", (False, 21)),
                       ("tray:1", (True, 22))]
    for thing in things:
        spec = {"view": "outfit", "female": thing.outfit[0], "picture": thing.outfit[1]} if thing.outfit else \
            {"view": "house", "female": thing.person.female, "age": thing.person.age, "head": thing.person.head,
             "body": thing.person.body, "babies": thing.person.babies, "ghost": thing.dead}
        assert pp.render(art, spec).bbox() is not None


def test_the_outfit_fix_keeps_each_outfits_own_picture(tmp_path):
    folder = tmp_path / "saves"
    save = _save(folder, 1, {0: villager_record(name="A", sex=1, age=500)}, tray=[(64, 1), (64, 1), (65, 1)],
                 inventory={0x110: 21, 0x114: 22})
    _sidecar(folder, save, [5, 6, -1, -1, -1, -1, -1, -1])
    tray = {t.item.id: t.outfit for t in pp.saved_things(folder, 1) if t.item.id.startswith("tray")}
    assert tray == {"tray:0": (False, 5), "tray:1": (False, 6), "tray:2": (True, 22)}   # the patched look
    # a sidecar for another state of the save is not used: the stock look
    _save(folder, 1, {0: villager_record(name="A", sex=1, age=500)}, tray=[(64, 1), (64, 2), (65, 1)],
          inventory={0x110: 21, 0x114: 22})
    tray = {t.item.id: t.outfit for t in pp.saved_things(folder, 1) if t.item.id.startswith("tray")}
    assert tray == {"tray:0": (False, 21), "tray:1": (False, 21), "tray:2": (True, 22)}


def test_a_save_with_no_family(tmp_path, tk_root, game):
    folder = tmp_path / "empty"
    _save(folder, 1, {})
    assert [t for t in pp.saved_things(folder, 1) if t.person is not None] == []   # only the store's outfits
    maker = pm.PictureMaker(tk_root, save_folders=[folder], game_folders=[game])
    try:
        maker.quiet = True
        assert maker.current_slot().slot == 1
        assert "no family members" in maker.save_preview["info"].cget("text")
        assert maker.save_png("save") is None and maker.last_message == "Pick a picture first."
    finally:
        maker.close()


# ------------------------------------------------------------------ the window
@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


def test_the_window(tk_root, game, tmp_path):
    folder = tmp_path / "saves"
    _save(folder, 3, {0: villager_record(name="Ann", sex=1, age=500, head=3, body=4),
                      1: villager_record(name="Bo", sex=0, age=100, head=5, body=6)}, tray=[(64, 1)],
          inventory={0x110: 8})
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    maker = pm.open_window(tk_root, save_folders=[folder], game_folders=[game])
    try:
        maker.quiet = True
        assert pm.open_window(tk_root) is maker
        assert [maker.notebook.tab(t, "text") for t in maker.notebook.tabs()] == [
            "From my save", "Make your own", "Text", "Everything", "My pictures"]
        assert "Pictures from" in maker.status_var.get()
        assert maker.selected_thing() is None and "save" not in maker.shown            # nothing picked first
        _pick_first(maker)
        assert maker.selected_thing().item.label.startswith("Ann") and maker.shown["save"].bbox()
        out = maker.save_png("save", str(tmp_path / "ann.png"))
        assert out.is_file() and pi.decode_png(out.read_bytes()).width == maker.shown["save"].cropped().width
        maker.size_var.set("2x")
        target = maker.save_all(str(tmp_path / "all"))
        assert sorted(p.name for p in target.iterdir()) == ["Ann (female, adult, 25 years).png",
                                                            "Bo (male, child, 5 years).png"]
        maker.set_custom(view="portrait", female=False, age=900, head=10, body=11)
        assert str(maker.custom_boxes["pose"]["box"].cget("state")) == "disabled"
        assert maker.shown["custom"].bbox() and "Hair and face 10" in maker.picture_name("custom")
        maker.set_custom(view="outfit", body=12)
        assert maker.shown["custom"].height == 3                    # a 5-pixel cell at 70%
        maker.size_var.set("custom")
        maker.width_var.set("abc")
        assert maker.save_png("custom", str(tmp_path / "x.png")) is None and "whole number" in maker.last_message
    finally:
        maker.close()
    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before     # saves only read


def test_carrying_in_both_tabs(tk_root, game, tmp_path):
    folder = tmp_path / "saves"
    _save(folder, 1, {0: villager_record(name="Ann", sex=1, age=500, head=3, body=4)})
    maker = pm.PictureMaker(tk_root, save_folders=[folder], game_folders=[game])
    try:
        maker.quiet = True
        boxes = maker.saved_boxes
        assert "carried" in boxes and "animation" in boxes
        _pick_first(maker)
        plain = maker.shown["save"]
        boxes["carried"]["box"].current([c[0] for c in boxes["carried"]["choices"]].index(48))
        boxes["animation"]["box"].current([c[0] for c in boxes["animation"]["choices"]].index(23))
        maker._show_saved()
        info = maker.save_preview["info"].cget("text")
        assert "Newspaper" in info and "Reading the newspaper" in info and "20 pixels lower" in info
        assert maker.shown["save"] != plain and "carrying Newspaper" in maker.picture_name("save")
        assert str(boxes["pose"]["box"].cget("state")) == "disabled"            # the animation's own pose
        out = maker.save_png("save", str(tmp_path / "ann.png"))
        assert out.is_file()
        maker.set_custom(view="house", carried=pp.UNSHOWN_BUNDLE, animation=pp.NO_ANIMATION)
        info = maker.custom_preview["info"].cget("text")
        assert info.startswith(pm.CHECK) and "never shown" in info.lower() and "Position not from the game" in info
        assert str(maker.custom_boxes["pose"]["box"].cget("state")) == "readonly"
        maker.set_custom(carried=78 + 70, animation=0)                           # an empty cell; a walking animation
        assert "blank" in maker.custom_preview["info"].cget("text")
        assert str(maker.custom_boxes["direction"]["box"].cget("state")) == "readonly"    # a random walking direction
        maker.set_custom(carried=-1, animation=4)
        assert pm.CHECK in maker.custom_preview["info"].cget("text") and maker.shown["custom"].bbox()
        for value, _label in pp.carried_choices():
            maker.set_custom(carried=value, animation=23)
            assert maker.shown["custom"].bbox()
    finally:
        maker.close()


# ------------------------------------------------------------------ the random event picture, the house screen's, the tree
def test_the_event_and_house_screen_pictures(art):
    adult, child, old = (pp.Person(True, 600, 7, 9), pp.Person(False, 100, 3, 4), pp.Person(True, 950, 7, 9))
    turned = pp.event_plan(art, adult, facing_you=False)
    facing = pp.event_plan(art, adult, facing_you=True)
    assert [d.what for d in turned] == ["shadow", "body", "head"] == [d.what for d in facing]
    cw, _ch = CELL.get(0x9C, (6, 5))
    assert turned[2].rect[0] == pp.EVENT_TURNED * cw and facing[2].rect[0] == pp.EVENT_FACING * cw
    assert pp.event_plan(art, old, True)[2].file == "female_heads10.png"           # the older look from 45
    assert turned[1].rect == pp.cell(art, 0x9E, 14, 9)[1]                          # standing, facing you
    # the house screen's picture: 75%, the head at the head scale alone; a small child at full size
    assert pp.event_scale(600, True) == pi.f32(0.75) and pp.event_scale(600, False) == 1.0
    assert facing[1].scale == pi.f32(0.75) and facing[2].scale == 1.0
    assert pp.event_scale(209, True) == 1.0 and pp.event_scale(210, True) == pi.f32(0.75)
    assert pp.event_plan(art, child, True)[1].scale == pi.percent_scale(pp.body_scale(100))[1]


def test_the_family_tree_pictures(art):
    parent = pp.tree_plan(art, ADULT, child=False)
    child = pp.tree_plan(art, ADULT, child=True)
    assert {d.scale for d in parent} == {1.0} and {d.scale for d in child} == {pi.f32(0.6)}
    assert len(pp.tree_clips(False)) == 13 and len(pp.tree_clips(True)) == 8
    assert pp.tree_clips(False)[0] == pp.TREE_PARENT_RECT and pp.tree_clips(True)[0] == pp.TREE_CHILD_RECT
    # the rows above and below narrow by the insets: rounded corners
    widths = [r - l for l, _t, r, _b in pp.tree_clips(False)[1::2]]
    assert widths == sorted(widths, reverse=True) and widths[-1] == 62 - 2 * sum(pp.TREE_PARENT_INSETS)
    # the tree keeps no age: the same picture at any age
    assert pp.tree_plan(art, pp.Person(True, 0, 7, 9), False) == parent
    assert pp.tree_plan(art, pp.Person(True, 1500, 7, 9), False) == parent
    assert {d.file for d in parent} == {"highrez_bodies_final2.png", "bigheads00.png"}


def test_a_clipped_draw_is_cut_as_the_game_cuts_it():
    d = pi.Draw("body", "x.png", (10, 20, 30, 40), -5, -5, 1.0)
    assert pp.clip_draw(d, 100, (0, 0, 100, 100)) == pi.Draw("body", "x.png", (15, 25, 30, 40), 0, 0, 1.0)
    assert pp.clip_draw(d, 100, (-50, -50, 10, 10)) == pi.Draw("body", "x.png", (10, 20, 25, 35), -5, -5, 1.0)
    assert pp.clip_draw(d, 100, (16, 0, 20, 10)) is None               # ends left of the clip
    assert pp.clip_draw(d, 100, (15, 0, 20, 10)).rect == (30, 25, 30, 35)   # ends at its edge: an empty draw (jl)
    assert pp.clip_draw(d, 100, (-50, 15, 50, 20)) == pi.Draw("body", "x.png", (10, 40, 30, 40), -5, 15, 1.0)
    s = pi.Draw("head", "x.png", (0, 0, 20, 20), -6, -6, pi.f32(0.6))   # 12 x 12 drawn
    assert pp.clip_draw(s, 60, (0, 0, 3, 3)).rect == (10, 10, 15, 15)   # trunc(6 / 0.6 + 0.5), trunc(3 / 0.6 + 0.5)
    assert pp.clip_draw(s, 60, (7, 0, 9, 9)) is None


def test_every_view_draws(art):
    for view, _label in pp.VIEWS:
        spec = dict(pm.CUSTOM_DEFAULTS, view=view, picture=0)
        assert pp.render(art, spec).bbox(), view
        assert view in pm.USES


def test_the_skin_tone_choices():
    names = ["Default/Base Game", "Porcelain", "Fair", "Light golden", "Light olive", "Copper", "Warm brown", "Medium brown",
             "Deep brown", "Dark", "Ebony"]
    assert [label for _v, label in pp.tone_choices()] == names
    assert pp.tone_choices(saved=True)[0] == (pp.TONE_SAVED, "As the Skin Tones file has it")
    assert pp.baby_tone_choices()[0] == (pp.TONE_SAME, "Same as the skin tone")
    assert pp.baby_tone_choices(saved=True)[0] == (pp.TONE_SAVED, "As the game draws them")
    fields = {k: (label, choices) for k, label, choices in pm.custom_fields()}
    assert fields["tone"][0] == "Skin tone" and fields["baby_tone"][0] == "Baby's skin tone"
    assert pp.spec_tones({"tone": 4}) == (4, 4) and pp.spec_tones({"tone": 4, "baby_tone": 0}) == (4, 0)
    assert pp.spec_tones({"view": "outfit", "tone": 4}) == (0, 0)          # the store's outfit is never toned
    assert pp.spec_tones({"tone": 15}) == (0, 0)                           # Default/Base Game as the Skin Tones file keeps it


def test_a_sheet_that_is_not_the_games_own_is_not_toned(art):
    """Skin Tones tones only the very sheet its mask was made from: the synthetic sheets are drawn as they are."""
    spec = dict(pm.CUSTOM_DEFAULTS, tone=5, babies=2)
    assert pp.render(art, spec) == pp.render(art, dict(spec, tone=0))
    assert "female_bodies00.png" not in pm.tone_note(art, spec) and "female_actions00.png" in pm.tone_note(art, spec)
    assert pm.tone_note(art, dict(spec, tone=0, baby_tone=0)) == ""


def _tones_file(folder: Path, save: Path, people: list[tuple]) -> None:
    """A Skin Tones file (vf1_skin_tones.read's layout): people are (slot, sex, name, tone, head, body, places)."""
    body = bytearray()
    for slot, sex, name, tone, head, body_row, places in people:
        e = bytearray(tones.ENTRY)
        struct.pack_into("<ii", e, 0, slot, sex)
        e[8:8 + len(name)] = name.encode("latin-1")
        e[34], e[35] = tone, min(tone, tones.TONE_COUNT)
        (g0, p0), (g1, p1) = (list(places) + [(0, 0), (0, 0)])[:2]
        struct.pack_into("<iiiiiiI", e, 36, head, body_row, g0, g1, p0, p1, len(body) // tones.ENTRY)
        body += e
    size = tones.HEADER + len(body) + 8
    head = tones.MAGIC + struct.pack("<I", 1) + tones.TAG + struct.pack("<I", size)
    head += struct.pack("<QIiiiI", 0, 0, 2, 0, 1, len(people))
    data = bytes(head + body)
    out = folder / layout.older_place("", "Skin Tones") / f"{save.name}.dat"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data + struct.pack("<Q", tones.fnv1a64(data)))


def _family_save(folder: Path) -> Path:
    """Grandma and Grandpa (generation 1, only in the tree), their son Papa, who married Mama (generation 2, in the
    house), Mama expecting (the baby in slot 6), and their daughter Tot."""
    gen1 = family_record(peep("Grandpa", sex=0, head=20, body=21), peep("Grandma", sex=1, head=22, body=23),
                         [peep("Papa", sex=0, head=8, body=10, slot=1)])
    gen2 = family_record(peep("Papa", sex=0, head=8, body=10, slot=1), peep("Mama", sex=1, head=4, body=6, slot=0),
                         [peep("Tot", sex=1, head=2, body=1, slot=2)])
    data = build_save({0: villager_record(name="Mama", sex=1, age=640, head=4, body=6, preg=630, babies=1),
                       1: villager_record(name="Papa", sex=0, age=700, head=8, body=10),
                       2: villager_record(name="Tot", sex=1, age=45, head=2, body=1),
                       6: villager_record(name="Bean", sex=0, age=0)}, [gen1, gen2], family="Picture",
                      pending=(6, -1, -1))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "Virtual Families1.ldw"
    path.write_bytes(data)
    return path


def test_the_family_tree_and_skin_tones_from_a_save(tmp_path):
    folder = tmp_path / "saves"
    save = _family_save(folder)
    things = {t.item.label.split(" (")[0]: t for t in pp.saved_things(folder, 1) if t.person is not None}
    assert set(things) == {"Mama", "Papa", "Tot", "Grandpa", "Grandma"}
    assert things["Papa"].views == ("house", "portrait", "event", "selected", "tree_child", "tree_parent")
    assert things["Tot"].views[-1] == "tree_child" and "tree_parent" not in things["Tot"].views
    assert things["Grandma"].views == ("tree_parent",) and things["Grandma"].item.location == pp.TREE_ONLY
    assert things["Grandma"].tree_look("tree_parent") == pp.Person(True, 360, 22, 23)
    assert all(t.tone == 0 for t in things.values())                       # no Skin Tones file: the game's own
    _tones_file(folder, save, [(0, 1, "Mama", 3, 4, 6, [(2, 1)]), (6, 0, "Bean", 9, 0, 0, []),
                               (-1, 1, "Grandma", 7, 22, 23, [(1, 1)]), (2, 1, "Tot", 15, 2, 1, [(2, 2)]),
                               (1, 0, "Somebody else", 5, 8, 10, [])])
    things = {t.item.label.split(" (")[0]: t for t in pp.saved_things(folder, 1) if t.person is not None}
    assert (things["Mama"].tone, things["Mama"].baby_tone) == (3, 9) and "skin tone Light golden" in \
        things["Mama"].item.detail
    assert things["Grandma"].tone == 7 and things["Tot"].tone == 0          # 15: Default/Base Game
    assert things["Papa"].tone == 0                                         # the entry is not his (another name)
    # someone only in the tree whose entry keeps another place: the DLL's heir rule (TreePerson), the same person a
    # generation over in the other kind of place, with the same head and body; a different head is someone else
    _tones_file(folder, save, [(-1, 0, "Grandpa", 6, 20, 21, [(2, 2)])])
    assert {t.item.label.split(" (")[0]: t.tone for t in pp.saved_things(folder, 1)}["Grandpa"] == 6
    _tones_file(folder, save, [(-1, 0, "Grandpa", 6, 20, 99, [(2, 2)])])
    assert {t.item.label.split(" (")[0]: t.tone for t in pp.saved_things(folder, 1)}["Grandpa"] == 0
    _tones_file(folder, save, [(-1, 0, "Grandpa", 6, 20, 21, [(1, 0)])])
    assert {t.item.label.split(" (")[0]: t.tone for t in pp.saved_things(folder, 1)}["Grandpa"] == 6
    (folder / layout.older_place("", "Skin Tones") / f"{save.name}.dat").write_bytes(b"VF1SKIN\0 broken")
    assert {t.tone for t in pp.saved_things(folder, 1)} == {0}             # a file the DLL sets aside: none


@pytest.mark.parametrize("kept,want", [((9, 2, 10), (9, 2, 10)), ((15, 10, 1), (0, 10, 1)), ((4, 4, 15), (4, 4, 0))])
def test_twins_and_triplets_from_a_save_each_in_their_own_tone(tmp_path, art, monkeypatch, kept, want):
    """vf1skin.dll draws bundle k in reserved baby k's tone (BabyTone): From my save does the same, a Default/Base
    Game baby (15) the game's own beside toned ones (the owner, 2026-12-08: "everyone gets whatever skin tone they're
    set to")."""
    folder = tmp_path / "saves"
    gen1 = family_record(peep("Papa", sex=0, head=8, body=10, slot=1), peep("Mama", sex=1, head=4, body=6, slot=0), [])
    folder.mkdir(parents=True)
    save = folder / "Virtual Families1.ldw"
    save.write_bytes(build_save({0: villager_record(name="Mama", sex=1, age=640, head=4, body=6, preg=630, babies=3),
                                 1: villager_record(name="Papa", sex=0, age=700, head=8, body=10),
                                 6: villager_record(name="Bean", sex=0, age=0),
                                 7: villager_record(name="Pea", sex=1, age=0),
                                 8: villager_record(name="Pod", sex=0, age=0)}, [gen1], family="Picture",
                                pending=(6, 7, 8)))
    _tones_file(folder, save, [(0, 1, "Mama", 3, 4, 6, [(1, 1)]), (6, 0, "Bean", kept[0], 0, 0, []),
                               (7, 1, "Pea", kept[1], 0, 0, []), (8, 0, "Pod", kept[2], 0, 0, [])])
    mama = next(t for t in pp.saved_things(folder, 1) if t.item.label.startswith("Mama"))
    assert mama.baby_tones == want and mama.baby_tone == want[0]
    maker = pm.PictureMaker.__new__(pm.PictureMaker)
    maker._value = lambda b: b
    maker.saved_boxes = {k: dict(pm.CUSTOM_DEFAULTS, baby_tone=pp.TONE_SAVED, tone=pp.TONE_SAVED)[k]
                         for k in pm.SAVED_FIELDS}
    spec = maker.saved_spec(mama)
    assert spec["baby_tone"] == want and spec["babies"] == 3
    plan = pp.plan_for(art, spec)
    bundles = [c for c in plan if c.what == "baby on the way"]
    assert len(bundles) == 3
    drawn = []
    real_layer = pp.layer

    def layer(a, call, tone=pp.GAMES_OWN):
        drawn.append((call.what, tone))
        return real_layer(a, call, tone)
    monkeypatch.setattr(pp, "layer", layer)
    pp.render_plan(art, plan, 3, spec["baby_tone"])
    assert [t for what, t in drawn if what == "baby on the way"] == list(want)     # bundle k: baby k's tone
    assert all(t == 3 for what, t in drawn if not what.startswith(("baby", "carried")))   # Mama: hers
    drawn.clear()
    pp.render_plan(art, plan, 3, 7)                                                # Make your own: one for all
    assert [t for what, t in drawn if what == "baby on the way"] == [7, 7, 7]


def test_each_tree_view_keeps_its_own_entrys_look(tmp_path, art):
    """A child of one generation who is a parent of the next, in another outfit in each entry: "as a child" draws
    the child entry's outfit and "as a parent" the parent entry's."""
    folder = tmp_path / "saves"
    gen1 = family_record(peep("Gramps", sex=0, head=20, body=21), peep("Gran", sex=1, head=22, body=23),
                         [peep("Papa", sex=0, head=8, body=10, slot=1)])
    gen2 = family_record(peep("Papa", sex=0, head=8, body=20, slot=1), peep("Mama", sex=1, head=4, body=6, slot=0), [])
    folder.mkdir(parents=True)
    (folder / "Virtual Families1.ldw").write_bytes(build_save(
        {0: villager_record(name="Mama", sex=1, age=640, head=4, body=6),
         1: villager_record(name="Papa", sex=0, age=700, head=8, body=20)}, [gen1, gen2], family="Picture"))
    papa = next(t for t in pp.saved_things(folder, 1) if t.item.label.startswith("Papa"))
    assert papa.tree_look("tree_child").body == 10 and papa.tree_look("tree_parent").body == 20
    maker = pm.PictureMaker.__new__(pm.PictureMaker)
    maker.saved_boxes = {}
    specs = {}
    for view in pp.TREE_VIEWS:
        spec = dict(pm.CUSTOM_DEFAULTS, view=view)
        maker._value = lambda b: b                  # the boxes' values are the spec itself
        maker.saved_boxes = {k: spec[k] for k in pm.SAVED_FIELDS}
        specs[view] = maker.saved_spec(papa)
    assert specs["tree_child"]["body"] == 10 and specs["tree_parent"]["body"] == 20
    assert pp.render(art, specs["tree_child"]) != pp.render(art, specs["tree_parent"])


def test_only_linked_tree_entries_are_one_person(tmp_path):
    """Two ancestors with the same name, sex and pictures in generations 1 and 3 are two people (each with their
    own kept tone); a child of generation 1 who is a parent of generation 2 with the same pictures is one."""
    folder = tmp_path / "saves"
    ann = dict(sex=1, head=5, body=5)
    gen1 = family_record(peep("Ann", **ann), peep("Bob", sex=0, head=6, body=6), [peep("Cid", sex=0, head=7, body=7)])
    gen2 = family_record(peep("Cid", sex=0, head=7, body=7), peep("Dee", sex=1, head=8, body=8), [])
    gen3 = family_record(peep("Ann", **ann), peep("Eli", sex=0, head=9, body=9), [])
    gen4 = family_record(peep("Mama", sex=1, head=4, body=6, slot=0), peep("Fin", sex=0, head=3, body=3), [])
    folder.mkdir(parents=True)
    save = folder / "Virtual Families1.ldw"
    save.write_bytes(build_save({0: villager_record(name="Mama", sex=1, age=640, head=4, body=6)},
                                [gen1, gen2, gen3, gen4], family="Picture"))
    _tones_file(folder, save, [(-1, 1, "Ann", 3, 5, 5, [(1, 0)]), (-1, 1, "Ann", 8, 5, 5, [(3, 0)])])
    things = [t for t in pp.saved_things(folder, 1) if t.item.location == pp.TREE_ONLY]
    anns = [(t.item.label, t.tone, t.places) for t in things if t.item.label.startswith("Ann")]
    assert anns == [("Ann (female, generation 1)", 3, ((1, 0),)), ("Ann (female, generation 3)", 8, ((3, 0),))]
    cid = [t for t in things if t.item.label.startswith("Cid")]
    assert len(cid) == 1 and cid[0].places == ((1, 2), (2, 0)) and cid[0].views == ("tree_child", "tree_parent")


def test_the_window_draws_every_way_and_tone(tk_root, game, tmp_path):
    folder = tmp_path / "saves"
    save = _family_save(folder)
    _tones_file(folder, save, [(0, 1, "Mama", 3, 4, 6, [(2, 1)]), (6, 0, "Bean", 9, 0, 0, [])])
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    maker = pm.PictureMaker(tk_root, save_folders=[folder], game_folders=[game])
    try:
        maker.quiet = True
        nodes = {t.item.label.split(" (")[0]: n for n, t in maker.thing_nodes.items()}
        maker.save_tree.selection_set(nodes["Mama"])
        maker._picked_saved()
        spec = maker.saved_spec(maker.selected_thing())
        assert (spec["tone"], spec["baby_tone"]) == (3, (9,))               # as the Skin Tones file has it
        assert "Light golden" in maker.picture_name("save")
        views = maker.saved_boxes["view"]
        every = [v for v, _label in pp.VIEWS]
        assert [c[0] for c in views["choices"]] == every            # every view, always (owner 2026-12-07)
        for k in range(len(views["choices"])):
            views["box"].current(k)
            maker._show_saved()
            assert maker.shown["save"].bbox(), views["choices"][k]
        maker.set_saved(view="tree_parent")
        assert pm.TREE_NOTE in maker.save_preview["info"].cget("text")
        maker.save_tree.selection_set(nodes["Grandma"])
        maker._picked_saved()
        assert [c[0] for c in views["choices"]] == every and maker.shown["save"].bbox()
        assert str(maker.saved_boxes["pose"]["box"].cget("state")) == "disabled"
        assert "Pose" in maker.saved_greys.cget("text") and "only the house draws it" in maker.saved_greys.cget("text")
        target = maker.save_all(str(tmp_path / "out"))
        assert sorted(p.name for p in target.iterdir()) == ["Grandma (female, generation 1).png",
                                                            "Grandpa (male, generation 1).png"]
        for view, _label in pp.VIEWS:
            maker.set_custom(view=view, tone=6)
            assert maker.shown["custom"].bbox(), view
            boxes = maker.custom_boxes
            assert str(boxes["tone"]["box"].cget("state")) == ("disabled" if view == "outfit" else "readonly")
            assert str(boxes["baby_tone"]["box"].cget("state")) == ("readonly" if view == "house" else "disabled")
            assert str(boxes["age"]["box"].cget("state")) == ("disabled" if view in pp.TREE_VIEWS + ("outfit",) else "readonly")
        maker.set_custom(view="tree_child", tone=0)
        assert "Family tree, as a child" in maker.picture_name("custom")
    finally:
        maker.close()
    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before     # saves only read


def _person_spec(view: str, female: bool, age: int, **more) -> dict:
    return dict(pm.CUSTOM_DEFAULTS, view=view, female=female, age=age, head=7, body=9, picture=9, **more)


def test_every_pose_renders_for_every_age(art):
    """Owner 2026-12-07: every posing, always. Every view and every house pose draws for both sexes at every age
    Make your own offers (the game draws every age from the same sheets), each non-empty and at the age's size."""
    ages = [a for a, _label in pp.age_choices()]
    poses = [p for p, _label in pp.pose_choices()]
    assert sorted(poses) == list(range(8)) + list(range(32, 56))          # every house pose the sheets have
    for female in (True, False):
        heights = {}
        for age in ages:
            for view in pp.PERSON_VIEWS:
                image = pp.render(art, _person_spec(view, female, age))
                assert image.bbox() is not None, (view, female, age)
            for pose in poses:
                for direction in (range(4) if pose < 8 else (0,)):
                    spec = _person_spec("house", female, age, pose=pose, direction=direction)
                    assert pp.render(art, spec).bbox() is not None, (female, age, pose, direction)
            for expression in range(pp.EXPRESSIONS):
                assert pp.render(art, _person_spec("portrait", female, age, expression=expression)).bbox()
            plan = pp.plan_for(art, _person_spec("house", female, age))
            body = next(d for d in plan if d.what == "body")
            assert body.scale == pp.pi.percent_scale(pp.body_scale(age))[1], age
            heights[age] = pp.render(art, _person_spec("house", female, age, shadow=False)).height
        young = [heights[a] for a in ages if a < pp.CHILD_UNTIL]
        assert young == sorted(young) and young[0] < young[-1]               # each year younger a little smaller
        assert len({heights[a] for a in ages if a >= pp.CHILD_UNTIL}) == 1   # full size from 14
        assert pp.render(art, _person_spec("outfit", female, 0)).bbox()


def test_from_my_save_offers_every_view_for_everyone(tk_root, game, tmp_path):
    """Every view for every family member and everyone only in the tree, never hidden; a way the game never draws
    them in this save is marked and drawn from what the save has; a grayed-out choice says why."""
    folder = tmp_path / "saves"
    _family_save(folder)
    things = {t.item.label.split(" (")[0]: t for t in pp.saved_things(folder, 1) if t.person is not None}
    assert pp.saved_view_note(things["Papa"], "tree_parent") == ""
    assert "as a parent in this save" in pp.saved_view_note(things["Tot"], "tree_parent")
    assert "drawn as an adult" in pp.saved_view_note(things["Grandma"], "house")
    assert "tree entry" in pp.saved_view_note(things["Grandma"], "tree_child")
    maker = pm.PictureMaker(tk_root, save_folders=[folder], game_folders=[game])
    try:
        maker.quiet = True
        nodes = {t.item.label.split(" (")[0]: n for n, t in maker.thing_nodes.items()}
        for name in ("Mama", "Papa", "Tot", "Grandma", "Grandpa"):
            maker.save_tree.selection_set(nodes[name])
            maker._picked_saved()
            labels = list(maker.saved_boxes["view"]["box"].cget("values"))
            assert len(labels) == len(pp.VIEWS), name
            thing = maker.selected_thing()
            for view, _label in pp.VIEWS:
                maker.set_saved(view=view)
                assert maker.shown["save"].bbox(), (name, view)
                spec = maker.saved_spec(thing)
                assert spec["view"] == view                                    # never a silent fall-back
                marked = labels[[v for v, _l in pp.VIEWS].index(view)].endswith(pp.NOT_THEIRS_MARK)
                assert marked == bool(pp.saved_view_note(thing, view)), (name, view)
                greys = maker.saved_greys.cget("text")
                for key, entry in maker.saved_boxes.items():
                    if str(entry["box"].cget("state")) == "disabled":
                        assert dict((k, lab) for k, lab, _c in pm.custom_fields())[key] in greys, (name, view, key)
        maker.save_tree.selection_set(nodes["Grandma"])
        maker.set_saved(view="house")
        assert "drawn as an adult" in maker.save_preview["info"].cget("text")
        maker.set_saved(view="outfit")
        assert "Outfit" in maker.picture_name("save")
        for view, _label in pp.VIEWS:                                         # Make your own: reasons too
            maker.set_custom(view=view)
            greys = maker.custom_greys.cget("text")
            for key, entry in maker.custom_boxes.items():
                if str(entry["box"].cget("state")) == "disabled":
                    assert dict((k, lab) for k, lab, _c in pm.custom_fields())[key] in greys, (view, key)
        maker.set_custom(view="house", animation=1)
        assert "the animation sets it" in maker.custom_greys.cget("text")
    finally:
        maker.close()


# ------------------------------------------------------------------ "Save the whole family..."
# The Virtual Villagers patcher's "Save all in this group..." and "Save the whole village..." (vv_picture_studio.py
# save_group, save_village and _save_many, :677-740), step for step, with its folder and file names.
def _pick_first(maker) -> None:
    """Click the first family member in From my save's list (nothing is picked when a save is opened)."""
    first = next(node for node, t in maker.thing_nodes.items() if t.person is not None)
    maker.save_tree.selection_set(first)
    maker._picked_saved()


def _widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _widgets(child)


def _button(maker, text: str):
    return next(w for w in _widgets(maker.window) if w.winfo_class() == "TButton" and w.cget("text") == text)


def _saving_window(tk_root, monkeypatch, folders, game, chosen=""):
    """The window with its message boxes and folder dialog kept: (kind, title, text) for each message, the title of
    each folder dialog asked; the dialog answers `chosen` ("": Cancel)."""
    said, asked = [], []
    monkeypatch.setattr(pm.messagebox, "showinfo", lambda title, text, **_k: said.append(("info", title, text)))
    monkeypatch.setattr(pm.messagebox, "showwarning", lambda title, text, **_k: said.append(("warning", title, text)))
    monkeypatch.setattr(pm.filedialog, "askdirectory", lambda **k: asked.append(k.get("title")) or chosen)
    return pm.PictureMaker(tk_root, save_folders=folders, game_folders=[game]), said, asked


def test_the_three_save_buttons_are_one_row(tk_root, game, monkeypatch):
    """As the Virtual Villagers patcher's (vv_picture_studio.py:510-513): side by side, in this order."""
    maker, _said, _asked = _saving_window(tk_root, monkeypatch, [], game)
    try:
        row = _button(maker, "Save the whole family...").master.pack_slaves()
        assert [b.cget("text") for b in row] == ["Save PNG...", "Save all in this group...", "Save the whole family..."]
        assert [b.pack_info()["side"] for b in row] == ["left", "left", "left"]
    finally:
        maker.close()


def test_the_whole_family_with_nobody_listed_a_bad_size_and_cancel(tk_root, game, tmp_path, monkeypatch):
    maker, said, asked = _saving_window(tk_root, monkeypatch, [], game)
    try:
        maker.size_var.set("custom")
        maker.width_var.set("x")                   # a bad size too: nobody listed is said first, as VV does
        _button(maker, "Save the whole family...").invoke()
        assert said == [("info", "Picture Studio", "Pick a save with family members in it first.")] and asked == []
    finally:
        maker.close()
    folder = tmp_path / "saves"
    _family_save(folder)
    maker, said, asked = _saving_window(tk_root, monkeypatch, [folder], game)
    try:
        before = sorted(tmp_path.rglob("*"))
        maker.size_var.set("custom")
        maker.width_var.set("x")
        assert maker.things and maker.save_family() is None
        assert said == [("warning", "Picture Studio", "A width or height is a whole number of pixels, 1 or more.")]
        assert asked == []                                       # no folder asked for
        said.clear()
        maker.size_var.set("1x")
        assert maker.save_family() is None                       # Cancel: nothing said, nothing written
        assert asked == ["Save the pictures in..."] and said == []
        assert sorted(tmp_path.rglob("*")) == before
    finally:
        maker.close()


def test_the_whole_family_saves_every_picture(tk_root, game, tmp_path, monkeypatch):
    folder, out = tmp_path / "saves", tmp_path / "out"
    _family_save(folder)
    out.mkdir()
    maker, said, asked = _saving_window(tk_root, monkeypatch, [folder], game, chosen=str(out))
    try:
        groups = {t.item.location for t in maker.things}
        assert groups == {"The family", "Only in the family tree", "Store and tool tray"}
        target = maker.save_family()
        assert asked == ["Save the pictures in..."] and target == out / "Picture - Virtual Families"
        assert sorted(p.name for p in target.iterdir()) == sorted(groups)          # a folder for each group
        for group in groups:                                                      # every picture, "<row label>.png"
            assert sorted(p.name for p in (target / group).iterdir()) == sorted(
                pi.safe_file_name(t.english or t.item.label) + ".png" for t in maker.things if t.item.location == group)
        assert said == [("info", "Picture Studio", f"{len(maker.things)} picture(s) saved in {target}.")]
        mama = next(t for t in maker.things if t.item.label.startswith("Mama"))       # drawn with the choices shown
        assert pi.decode_png((target / "The family" / f"{pi.safe_file_name(mama.item.label)}.png").read_bytes()) == \
            pi.export(maker.render_thing(mama), **maker.export_choice())

        said.clear()                                                              # the folder is taken: " (2)"
        again = maker.save_family()
        assert again == out / "Picture - Virtual Families (2)" and len(list(again.rglob("*.png"))) == len(maker.things)

        said.clear()                                                    # a picture that fails: named, the rest saved
        drawn = maker.render_thing

        def render(thing):
            if thing is mama:
                raise pi.PictureError("it cannot be drawn")
            return drawn(thing)
        maker.render_thing = render
        third = maker.save_family()
        assert third.name == "Picture - Virtual Families (3)"
        assert said == [("info", "Picture Studio", f"{len(maker.things) - 1} picture(s) saved in {third}.\n"
                                                   f"Not saved:\n{mama.item.label}: it cannot be drawn")]
        maker.render_thing = drawn

        said.clear()                                                              # a folder that cannot be made
        blocker = tmp_path / "a file"
        blocker.write_bytes(b"")
        assert maker.save_family(str(blocker)) is None
        assert len(said) == 1 and said[0][:2] == ("warning", "Picture Studio")
        assert said[0][2].startswith("The folder could not be made: ")
    finally:
        maker.close()


def test_a_group_folder_that_cannot_be_made_is_not_saved_and_the_rest_carry_on(tk_root, game, tmp_path, monkeypatch):
    """The Virtual Families patchers' own rule (kept by the owner, 2026-12-11): a "Not saved" line for each of its
    pictures, never a stop."""
    folder, out = tmp_path / "saves", tmp_path / "out"
    _family_save(folder)
    out.mkdir()
    maker, said, _asked = _saving_window(tk_root, monkeypatch, [folder], game, chosen=str(out))
    try:
        made = maker._new_folder

        def new_folder(where, name):
            if name == "Only in the family tree":
                raise OSError("no room")
            return made(where, name)
        maker._new_folder = new_folder
        target = maker.save_family()
        tree = [t for t in maker.things if t.item.location == "Only in the family tree"]
        assert tree and sorted(p.name for p in target.iterdir()) == ["Store and tool tray", "The family"]
        assert said == [("info", "Picture Studio", f"{len(maker.things) - len(tree)} picture(s) saved in {target}.\n"
                         "Not saved:\n" + "\n".join(f"{t.item.label}: no room" for t in tree))]
    finally:
        maker.close()


def test_save_all_in_this_group_uses_the_virtual_villagers_names(tk_root, game, tmp_path, monkeypatch):
    """Nothing picked: VV's sentence. The folder "<family> - <group>" (" (2)" when taken) and each picture
    "<row label>.png", as VV's save_group."""
    folder, out = tmp_path / "saves", tmp_path / "out"
    _family_save(folder)
    out.mkdir()
    maker, said, asked = _saving_window(tk_root, monkeypatch, [folder], game, chosen=str(out))
    try:
        maker.save_tree.selection_set(())
        assert maker.save_all() is None and asked == []
        assert said == [("info", "Picture Studio", "Pick a group in the list (or anyone in it) first.")]
        said.clear()
        group = maker.save_tree.get_children()[0]                     # a group's own row: everyone in it
        maker.save_tree.selection_set(group)
        home = [t for t in maker.things if t.item.location == "The family"]
        target = maker.save_all()
        assert asked == ["Save the pictures in..."] and target == out / "Picture - The family"
        assert sorted(p.name for p in target.iterdir()) == sorted(f"{t.item.label}.png" for t in home)
        assert said == [("info", "Picture Studio", f"{len(home)} picture(s) saved in {target}.")]
        maker.save_tree.selection_set(maker.save_tree.get_children(group)[0])    # anyone in it: the same group
        assert maker.save_all() == out / "Picture - The family (2)"
    finally:
        maker.close()


def test_the_patcher_stays_usable_while_it_is_open(tk_root, tmp_path, monkeypatch):
    """Not held, as the Virtual Villagers patcher's Picture Studio (owner, 2026-12-11): opening it from the Tools tab
    takes no hold and no grab; a patch run's "Please wait" window still takes its own, over Picture Studio too."""
    import vf1_patcher_gui as gui
    import vf1_save_backup as sb
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    top = tk.Toplevel(tk_root)
    top.withdraw()
    app = gui.VF1PatcherGUI(top)
    held = []
    monkeypatch.setattr(app, "_hold", lambda *args, **kwargs: held.append(args))
    maker = app.picture_maker()
    try:
        maker.window.update()
        assert held == [] and tk_root.grab_current() is None
        assert getattr(maker.window, "_vf_disabled", None) is None and not top.wm_attributes("-disabled")
        wait = gui.WaitWindow(app.root, "Please wait", "A patch run.")
        try:                                                    # the run holds Picture Studio as the rest
            assert (maker.window.wm_attributes("-disabled") if sys.platform == "win32"
                    else tk_root.grab_current() is wait)
        finally:
            wait.close()
        assert not maker.window.wm_attributes("-disabled")
    finally:
        maker.close()
        top.destroy()


def test_the_tools_tab_opens_it():
    source = (ROOT / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    assert '(T("gui.link.picture_studio", "Picture Studio..."), self.picture_maker, "picture_maker")' in source       # the link and its "?"


# ------------------------------------------------------------------ against the game itself
@pytest.fixture(scope="module")
def vanilla() -> Path:
    value = os.environ.get("VF1_VANILLA_DIR")
    if not value or not (Path(value) / "Virtual Families.exe").is_file():
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    # Unicorn's memory set-up raises access violations it handles itself; pytest's faulthandler would print
    # each one as "Windows fatal exception" (a vectored handler sees them first), so it is off meanwhile.
    import faulthandler
    was_on = faulthandler.is_enabled()
    faulthandler.disable()
    yield Path(value).resolve()
    if was_on:
        faulthandler.enable()


def _game_house(emu, female, age, head, body, pose, direction, head_turn, ghost, carried, babies, animation=0):
    emu.villager(female=female, age=age, head=head, body=body, pose=pose, direction=direction, head_turn=head_turn,
                 ghost=ghost, carried=carried, babies=babies, animation=animation)
    fx, fy = emu.feet()
    return [(b["file"], b["rect"], b["x"] - fx, b["y"] - fy, b["scale"], b["alpha"]) for b in emu.draw_house(1.0)], (fx, fy)


def _mine(plan):
    return [(d.file, d.rect, d.x, d.y, pi.f32(d.scale), pi.f32(d.alpha)) for d in plan]


def test_image_table_matches_the_game(vanilla):
    """theGraphicsManager's image table 0x4F2D00 (0x30 bytes an entry: id, file, columns, rows, the name's
    number format, files across) names every picture as the renderer and the emulator use them."""
    import pefile
    import picture_emu
    image = pefile.PE(str(vanilla / "Virtual Families.exe"), fast_load=True).get_memory_mapped_image()
    table = {struct.unpack_from("<I", image, a - 0x400000)[0]: a - 0x400000 for a in range(0x4F2D00, 0x4F5520, 0x30)}
    for image_id, (stem, cols, rows, files) in pp.IMAGES.items():
        name_at, t_cols, t_rows, fmt, across = struct.unpack_from("<5I", image, table[image_id] + 4)
        name = bytes(image[name_at - 0x400000:image.index(b"\0", name_at - 0x400000)]).decode()
        assert name == stem, image_id
        assert (max(1, t_cols), max(1, t_rows), across if fmt else 1) == (cols, rows, files), image_id
        assert picture_emu.IMAGES[image_id][0] == stem
        assert (max(1, picture_emu.IMAGES[image_id][1]), max(1, picture_emu.IMAGES[image_id][2]),
                picture_emu.IMAGES[image_id][3]) == (cols, rows, files)


def test_every_draw_matches_the_game(vanilla):
    import picture_emu
    art = pp.Art(vanilla)
    rng = random.Random(11)
    cases = [(bool(age % 2), age, age % 50, age * 7 % 50, 46, age % 4, 5, False, -1, 0) for age in range(0, 1200, 2)]
    cases += [(rng.random() < 0.5, rng.randrange(1200), rng.randrange(50), rng.randrange(50), rng.randrange(56),
               rng.randrange(4), rng.randrange(12), rng.random() < 0.2,
               rng.choice([-1, 3] + list(range(150))), rng.randrange(4)) for _ in range(700)]
    for precision in (53, 64):          # the x87's precision changes nothing
        emu = picture_emu.Emu(vanilla, precision=precision)
        for case in cases if precision == 53 else cases[::10]:
            female, age, head, body, pose, direction, turn, ghost, carried, babies = case
            got, _feet = _game_house(emu, *case)
            plan = pp.house_plan(art, pp.Person(female, age, head, body, babies),
                                 pp.HouseView(pose, direction, turn, True, ghost, carried))
            assert got == _mine(plan), case
        for age in range(0, 1000, 37 if precision == 53 else 111):
            emu.villager(female=bool(age % 2), age=age, head=age % 50, body=age * 3 % 50, pose=0)
            got = [(b["file"], b["rect"], b["x"] - 2000, b["y"] - 2000, b["scale"], b["alpha"])
                   for b in emu.draw_portrait(2000, 2000, age % 5)]
            assert got == _mine(pp.portrait_plan(art, pp.Person(bool(age % 2), age, age % 50, age * 3 % 50), age % 5))


def test_every_carried_thing_matches_the_game(vanilla):
    """Every carried number the game can hold (nothing, 0-149; the bundle's own picture is the Babies on the way
    choice) under every animation (none and the 24, each with the pose and direction it puts in place), at a
    child's and an adult's size, alive and as a ghost, with and without babies on the way: the game's
    CVillagerManager 0x48B4D0 run in Unicorn draws exactly what the renderer plans."""
    import picture_emu
    art = pp.Art(vanilla)
    emu = picture_emu.Emu(vanilla)
    rng = random.Random(23)
    values = [-1] + [t.value for t in pp.carried_things() if t.value != pp.UNSHOWN_BUNDLE]
    assert len(values) == 150
    checked = 0
    for value in values:
        for animation in [pp.NO_ANIMATION] + list(range(len(pp.ANIMATIONS))):
            female, age = rng.random() < 0.5, rng.choice([0, 120, 279, 600, 950])
            head, body, turn = rng.randrange(50), rng.randrange(50), rng.randrange(12)
            view = pp.HouseView(rng.choice([46, rng.randrange(8), rng.randrange(32, 56)]), rng.randrange(4), turn,
                                True, rng.random() < 0.15, value, animation)
            babies = rng.choice([0, 0, 1, 2, 3])
            pose, direction = pp.view_pose(view)
            got, _feet = _game_house(emu, female, age, head, body, pose, direction, turn, view.ghost, value, babies,
                                     animation)
            plan = pp.house_plan(art, pp.Person(female, age, head, body, babies), view)
            assert got == _mine(plan), (value, animation, female, age, view)
            checked += 1
    assert checked == 150 * 25


def test_animations_put_the_pose_in_place_as_the_game(vanilla):
    """CVillager 0x485D50 (start an animation, with no direction or head turn of its own: -1, -1) run in Unicorn
    for all 24: the animation number, pose and direction it leaves are view_pose's."""
    import picture_emu
    emu = picture_emu.Emu(vanilla)
    for animation in range(len(pp.ANIMATIONS)):
        for pose, direction in ((46, 1), (5, 3), (50, 0), (2, 2)):
            v = emu.villager(female=True, age=600, head=1, body=1, pose=pose, direction=direction, animation=99)
            # GetRandom stands in for the walk: rand(4) picks the walking direction (0x451350, table 0x4D6A64)
            emu._code_hooks[0x403650] = emu._ret_value(direction, 0)
            try:
                emu.call(0x485D50, (animation, 0xFFFFFFFF, 0xFFFFFFFF), ecx=v)
            finally:
                del emu._code_hooks[0x403650]
            got = (emu.r32(v + 0x13588), emu.r32(v + 0x13560), emu.r32(v + 0x13580))
            want = pp.view_pose(pp.HouseView(pose=pose, direction=direction, animation=animation))
            if animation == 4:                        # no pose of its own: the game leaves -1 (never played)
                assert got == (4, -1, want[1]) and want[0] == pose
            else:
                assert got == (animation, *want), (animation, pose, direction)


def test_the_carried_numbers_are_the_games(vanilla):
    """Read from the exe: every carry step (0x48CE70) and every start of a carry (0x486A10) takes its number from
    a push of a constant, a rand(n) + c, the grocery picker 0x47C1F0, or what was dropped on (0x413420); together
    they cover exactly the carrying.png pictures the catalog says the game shows."""
    import pefile
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
    image = bytes(pefile.PE(str(vanilla / "Virtual Families.exe"), fast_load=True).get_memory_mapped_image())
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    text, at = [], 0x401000
    while at < 0x4B1B59:                               # capstone stops at a byte it cannot read: step over it
        before = len(text)
        for ins in md.disasm(image[at - 0x400000:0xB1B59], at):
            text.append(ins)
            at = ins.address + ins.size
        if len(text) == before:
            at += 1
    groceries = {int(i.op_str.split(", ")[1], 0) for i in md.disasm(image[0x7C1F0:0x7C37D], 0x47C1F0)
                 if i.mnemonic == "mov" and i.op_str.startswith("esi, 0x") or i.op_str in ("esi, 8", "esi, 9")}
    found, unread = set(groceries), []
    for k, ins in enumerate(text):
        if ins.mnemonic != "call" or ins.op_str not in ("0x48ce70", "0x486a10"):
            continue
        j = k - 1
        while text[j].mnemonic not in ("push", "call") or (text[j].mnemonic == "call" and text[j].op_str == "0x403650"):
            j -= 1
        push = text[j]
        if push.mnemonic == "call":                     # the push sits before a jump into this call
            unread.append(ins.address)
            continue
        arg = push.op_str
        if arg.lstrip("-").startswith("0x") or arg.lstrip("-").isdigit():
            found.add(int(arg, 0))
            continue
        before = text[j - 4:j]
        if [b.mnemonic for b in before] == ["push", "call", "add", "add"] and before[1].op_str == "0x403650":
            n, c = int(before[0].op_str, 0), int(before[3].op_str.split(", ")[1], 0)
            found |= set(range(c, c + n))
        elif any(b.mnemonic == "call" and b.op_str == "0x47c1f0" for b in text[j - 3:j]):
            pass                                          # the groceries, read above
        else:
            unread.append(ins.address)
    # the push before a jump (0x455C00 -> 0x455EC9: push 0x16 at 0x455BFC); the dropped-on numbers
    assert struct.unpack_from("<B", image, 0x55BFD)[0] == 0x16
    found.add(0x16)
    found |= {0x32, 0x33}                                 # 0x442B1D / 0x442AD1: the TV remote, the shed door
    assert image[0x42B1D:0x42B22] == b"\xB8\x32\x00\x00\x00" and image[0x42AD1:0x42AD6] == b"\xB8\x33\x00\x00\x00"
    carrying = {v for v in found if 0 <= v < 78}
    assert carrying - {pp.BUNDLE} == set(pp.CARRIED_BY), sorted(carrying ^ set(pp.CARRIED_BY))
    # The rest pass a number on from a register: the drop (0x41359B), the pick-ups of a collectible or mess
    # (behaviours 0x34..0x38 and 0x132: 0x4E..0x90), the jump into 0x455EC9 (above), and the plan's own step.
    assert set(unread) == READ_ELSEWHERE, sorted(hex(a) for a in set(unread) ^ READ_ELSEWHERE)
    # a number above 0x90 is refused (0x4135C5 cmp ebp, 0x90; ja); a cobweb is always 0x8C (0x414ED4)
    assert image[0x135C5:0x135CB] == b"\x81\xFD\x90\x00\x00\x00" and image[0x135CB] == 0x77
    assert image[0x14ED4:0x14EDA] == b"\xC7\x07\x8C\x00\x00\x00"
    # the animation table 0x4FBE90 (id, pose, direction) and the lowering 0x48A105..0x48A138
    table = [struct.unpack_from("<3i", image, 0xFBE90 + 12 * k) for k in range(24)]
    assert [t[0] for t in table] == list(range(24)) and [t[1:] for t in table] == list(pp.ANIMATIONS)
    lowered = {}
    for ins in md.disasm(image[0x8A10B:0x8A13D], 0x48A10B):
        if ins.mnemonic == "cmp":
            pending = int(ins.op_str.split(", ")[1], 0)
            lowered[pending] = 10
    lowered[0x17] = 20                                    # the last compare: jne past the +0x14
    assert lowered == pp.CARRY_LOWER
    assert image[0x8A131:0x8A136] == b"\x83\x44\x24\x14\x14" and image[0x8A138:0x8A13D] == b"\x83\x44\x24\x14\x0A"


READ_ELSEWHERE = {0x41359B, 0x455EC9, 0x45E43C, 0x45E567, 0x45E65C, 0x45E77C, 0x45E859, 0x479957, 0x4799EB,
                  0x48C528, 0x48E465}


def test_the_store_and_tray_outfits_match_the_game(vanilla):
    """The store's and the tool tray's outfit draw 0x496A10, run on the vanilla game for both kinds of every
    outfit item (the store's 18 / 19 and the tray's 64 / 65) and every picture."""
    import picture_emu
    emu = picture_emu.Emu(vanilla)
    art = pp.Art(vanilla)
    inventory = 0x8957A0
    for item, field, female in ((64, 0x110, False), (65, 0x114, True), (18, 0x108, False), (19, 0x10C, True)):
        for picture in range(50):
            emu.w32(inventory + field, picture)
            emu.blits = []
            emu.call(0x496A10, (500, 400, item, 0, 0, 0), ecx=inventory)
            got = [(b["file"], b["rect"], b["x"] - 500, b["y"] - 400, b["scale"], b["alpha"]) for b in emu.blits]
            assert got == _mine(pp.outfit_plan(art, female, picture)), (item, picture)


@pytest.fixture(scope="module")
def pillow():
    return pytest.importorskip("PIL.Image")


def test_children_and_ghosts_match_the_games_blitter(vanilla, pillow):
    """The game's 0x404C30 draws them over three screen colours; the renderer's layers, blended by the
    game's rule (c a + d (255 - a) + 127) >> 8, must give the same screen to the last pixel."""
    import picture_emu
    sheets = {}

    def pixels(name):
        if name not in sheets:
            im = pillow.open(vanilla / "Images" / name).convert("RGBA")
            sheets[name] = (im.width, im.height, im.tobytes())
        return sheets[name]
    emu = picture_emu.Emu(vanilla, pixels=pixels)
    art = pp.Art(vanilla)
    cases = [(True, 0, 1, 2, 46, False), (False, 37, 20, 30, 3, False), (True, 140, 44, 12, 40, False),
             (False, 279, 49, 49, 50, False), (True, 600, 17, 33, 46, True), (False, 100, 9, 9, 12, True),
             ]
    scenes = []
    for female, age, head, body, pose, ghost in cases:
        _got, (fx, fy) = _game_house(emu, female, age, head, body, pose, 1, 5, ghost, -1, 0)
        plan = pp.house_plan(art, pp.Person(female, age, head, body), pp.HouseView(pose, 1, 5, True, ghost))
        scenes.append(((female, age, pose, ghost), emu.draw_house(1.0), plan, fx, fy))
    for female, picture in ((False, 3), (True, 41)):                # the store's outfits, at 70%
        emu.w32(0x8957A0 + (0x10C if female else 0x108), picture)
        emu.blits = []
        emu.call(0x496A10, (2000, 2000, 19 if female else 18, 0, 0, 0), ecx=0x8957A0)
        scenes.append((("outfit", female, picture), list(emu.blits), pp.outfit_plan(art, female, picture), 2000, 2000))
    for what, blits, plan, fx, fy in scenes:
        origin, size = (fx - 120, fy - 180), 240
        for colour in ((0, 0, 0), (255, 255, 255), (40, 160, 90)):
            game = emu.blit_onto(colour, blits, size, size, origin)
            screen = bytearray(bytes(colour) * (size * size))
            for d in plan:
                piece, touched = pi.game_layer_and_touched(art.image(d.file), d.rect, d.scale, d.alpha)
                for j in range(piece.height):
                    for i in range(piece.width):
                        k = j * piece.width + i
                        if touched[k]:
                            r, g, b, a = piece.data[k * 4:k * 4 + 4]
                            at = ((d.y + fy - origin[1] + j) * size + d.x + fx - origin[0] + i) * 3
                            for c, v in enumerate((r, g, b)):
                                screen[at + c] = (v * a + screen[at + c] * (255 - a) + 0x7F) >> 8
            assert bytes(screen) == game, (what, colour)


def test_every_carried_png_matches_a_pillow_composite(vanilla, pillow):
    """Every carried picture, on an adult standing and lying (animation 24, drawn 20 pixels lower) and with babies
    on the way: the cells the emulated game drew, cut and composited by Pillow at its places (all at scale 1 and
    alpha 1: SDL's own alpha blit), equal the Picture Maker's picture to the last pixel."""
    import picture_emu
    emu = picture_emu.Emu(vanilla)
    art = pp.Art(vanilla)
    sheets = {}

    def sheet(name):
        if name not in sheets:
            sheets[name] = pillow.open(vanilla / "Images" / name).convert("RGBA")
        return sheets[name]
    values = [t.value for t in pp.carried_things() if t.value != pp.UNSHOWN_BUNDLE]
    for k, value in enumerate(values):
        animation = (pp.NO_ANIMATION, 23)[k % 2]
        babies = k % 4
        view = pp.HouseView(46, k % 4, 5, True, False, value, animation)
        pose, direction = pp.view_pose(view)
        got, _feet = _game_house(emu, True, 600, k % 50, (k * 3) % 50, pose, direction, 5, False, value, babies,
                                 animation)
        assert all(g[4] == 1.0 and g[5] == 1.0 for g in got)
        left, top = min(g[2] for g in got), min(g[3] for g in got)
        right = max(g[2] + g[1][2] - g[1][0] for g in got)
        bottom = max(g[3] + g[1][3] - g[1][1] for g in got)
        reference = pillow.new("RGBA", (right - left, bottom - top), (0, 0, 0, 0))
        for file, rect, x, y, _scale, _alpha in got:
            layer = pillow.new("RGBA", reference.size, (0, 0, 0, 0))
            layer.paste(sheet(file).crop(rect), (x - left, y - top))
            reference = pillow.alpha_composite(reference, layer)
        mine = pp.render_plan(art, pp.house_plan(art, pp.Person(True, 600, k % 50, (k * 3) % 50, babies), view))
        box = reference.getbbox()
        assert mine.cropped(0).to_png() == pi.Image(box[2] - box[0], box[3] - box[1],
                                                    reference.crop(box).tobytes()).to_png(), value


def test_an_adults_png_matches_a_pillow_composite(vanilla, pillow, tmp_path):
    """An adult in the house and a portrait: the cells, cut and composited by Pillow at the places the emulated
    game drew them (scale 1 and alpha 1 is SDL's own alpha blit of the cell), equal the saved PNG exactly."""
    import picture_emu
    emu = picture_emu.Emu(vanilla)
    art = pp.Art(vanilla)
    for kind, female, age, head, body, extra in (("house", True, 600, 3, 7, 46), ("house", False, 950, 30, 30, 21),
                                                  ("portrait", True, 500, 11, 12, 1)):
        if kind == "house":
            got, _feet = _game_house(emu, female, age, head, body, extra, 1, 5, False, -1, 0)
            spec = {"view": "house", "female": female, "age": age, "head": head, "body": body, "pose": extra,
                    "direction": 1}
        else:
            emu.villager(female=female, age=age, head=head, body=body, pose=0)
            got = [(b["file"], b["rect"], b["x"] - 2000, b["y"] - 2000, b["scale"], b["alpha"])
                   for b in emu.draw_portrait(2000, 2000, extra)]
            spec = {"view": "portrait", "female": female, "age": age, "head": head, "body": body, "expression": extra}
        assert all(g[4] == 1.0 and g[5] == 1.0 for g in got)
        left = min(g[2] for g in got)
        top = min(g[3] for g in got)
        right = max(g[2] + g[1][2] - g[1][0] for g in got)
        bottom = max(g[3] + g[1][3] - g[1][1] for g in got)
        reference = pillow.new("RGBA", (right - left, bottom - top), (0, 0, 0, 0))
        for file, rect, x, y, _scale, _alpha in got:
            cell = pillow.open(vanilla / "Images" / file).convert("RGBA").crop(rect)
            layer = pillow.new("RGBA", reference.size, (0, 0, 0, 0))
            layer.paste(cell, (x - left, y - top))
            reference = pillow.alpha_composite(reference, layer)
        box = reference.getbbox()
        m = pi.MARGIN
        expected = pillow.new("RGBA", (box[2] - box[0] + 2 * m, box[3] - box[1] + 2 * m), (0, 0, 0, 0))
        expected.paste(reference.crop(box), (m, m))
        path = pi.save_png(pp.render(art, spec), tmp_path / f"{kind}.png")
        saved = pillow.open(path)
        assert saved.mode == "RGBA" and saved.size == expected.size
        assert saved.tobytes() == expected.tobytes(), (kind, female, age)


def _f32_bits(value: float) -> int:
    return struct.unpack("<I", struct.pack("<f", value))[0]


def _relative(blits, x, y):
    return [(b["file"], b["rect"], b["x"] - x, b["y"] - y, pi.f32(b["scale"]), pi.f32(b["alpha"])) for b in blits]


def _plan(plan, dx=0, dy=0):
    return [(d.file, d.rect, d.x + dx, d.y + dy, pi.f32(d.scale), pi.f32(d.alpha)) for d in plan]


def test_the_event_and_house_screen_pictures_match_the_game(vanilla):
    """0x486D20 run in Unicorn as the random event dialog calls it (0x419DB5: scale 1, head turned) and as the house
    screen does for the selected family member (0x440B12: its scale, head facing you): every draw the same."""
    import picture_emu
    emu = picture_emu.Emu(vanilla)
    art = pp.Art(vanilla)
    rnd = random.Random(5)
    for female in (True, False):
        for age in (0, 10, 60, 150, 209, 210, 279, 280, 600, 899, 900, 1300):
            head, body = rnd.randrange(50), rnd.randrange(50)
            for facing in (False, True):
                emu.villager(female=female, age=age, head=head, body=body, pose=46)
                emu.blits = []
                emu.call(0x486D20, (2000, 2000, 0, _f32_bits(pp.event_scale(age, facing)), int(facing)),
                         ecx=picture_emu.VILLAGER0)
                mine = pp.event_plan(art, pp.Person(female, age, head, body), facing)
                assert _relative(emu.blits, 2000, 2000) == _plan(mine), (female, age, head, body, facing)


def _tree_row(emu, record: bytes, x: int, y: int) -> list[dict]:
    """The family tree's family row 0x439BA0 run for one record; the names' text draws and the frames stood in."""
    import picture_emu
    rec = emu.alloc(len(record))
    emu.u.mem_write(rec, record)
    holder = emu.alloc(16)
    emu.w32(holder, emu.alloc(16))
    for address, hook in ((0x481700, emu._ret_value(rec, 4)), (0x450530, emu._ret_value(holder, 0)),
                          (0x409CC0, emu._ret_value(0, 0x14)), (0x409D20, emu._ret_value(0, 0x14)),
                          (0x44F960, emu._ret_value(0, 0x14))):
        if address not in emu._code_hooks:
            emu.u.hook_add(picture_emu.UC_HOOK_CODE, emu._code, begin=address, end=address)
        emu._code_hooks[address] = hook
    scene = emu.alloc(0x200)
    for k, v in enumerate((0, 0, picture_emu.SCREEN, picture_emu.SCREEN)):
        emu.w32(scene + 8 + 4 * k, v)
    emu.blits = []
    emu.call(0x439BA0, (x, y, 1), ecx=scene)
    return list(emu.blits)


def test_the_family_tree_pictures_match_the_game(vanilla):
    """The family row 0x439BA0 run in Unicorn on a record (the game's tree entry, from tests/test_vf1_save.py):
    the first parent and the children at their places, each cut to its frame's rounded window, the same draws as
    the renderer's; then 0x439790 and 0x439930 themselves for every sex, many heads and bodies."""
    import picture_emu
    emu = picture_emu.Emu(vanilla)
    art = pp.Art(vanilla)
    record = family_record(peep("Ann", sex=1, head=7, body=9, slot=0), peep("Bo", sex=0, head=3, body=40, slot=1),
                           [peep("Cy", sex=1, head=49, body=0, slot=2)])
    got = _relative(_tree_row(emu, record, 1000, 1000), 1000, 1000)
    want = _plan(pp.tree_plan(art, pp.Person(True, 0, 7, 9), False), 0x37, 0x3C)       # 0x439C79..: the place
    assert got[:len(want)] == want
    child = _plan(pp.tree_plan(art, pp.Person(True, 0, 49, 0), True), 0x20, 0x22)       # 0x439F4E..
    assert got[-len(child):] == child
    scene = emu.alloc(0x200)
    for k, v in enumerate((0, 0, picture_emu.SCREEN, picture_emu.SCREEN)):
        emu.w32(scene + 8 + 4 * k, v)
    rect = emu.alloc(16)
    for is_child in (False, True):
        for k, v in enumerate(pp.TREE_CHILD_RECT if is_child else pp.TREE_PARENT_RECT):
            emu.w32(rect + 4 * k, 2000 + v)
        for female in (True, False):
            for head in range(0, 50, 7):
                for body in range(0, 50, 6):
                    emu.blits = []
                    emu.call(0x439930 if is_child else 0x439790,
                             (rect, 2000, 2000, int(female), head, body, _f32_bits(0.6 if is_child else 1.0)),
                             ecx=scene)
                    mine = pp.tree_plan(art, pp.Person(female, 0, head, body), is_child)
                    assert _relative(emu.blits, 2000, 2000) == _plan(mine), (is_child, female, head, body)


def test_a_tree_child_and_a_small_event_picture_match_the_games_blitter(vanilla, pillow):
    """The family tree's children (60%, each strip of the rounded window a cut draw) and a small child's random event
    picture, blitted by the game's own 0x404C30 over three colours, equal the renderer's layers to the last pixel."""
    import picture_emu
    sheets = {}

    def pixels(name):
        if name not in sheets:
            im = pillow.open(vanilla / "Images" / name).convert("RGBA")
            sheets[name] = (im.width, im.height, im.tobytes())
        return sheets[name]
    emu = picture_emu.Emu(vanilla, pixels=pixels)
    art = pp.Art(vanilla)
    scene = emu.alloc(0x200)
    for k, v in enumerate((0, 0, picture_emu.SCREEN, picture_emu.SCREEN)):
        emu.w32(scene + 8 + 4 * k, v)
    rect = emu.alloc(16)
    for k, v in enumerate(pp.TREE_CHILD_RECT):
        emu.w32(rect + 4 * k, 2000 + v)
    emu.villager(female=False, age=100, head=12, body=13, pose=46)
    emu.blits = []                     # first: the tree's draws leave the window's clip at their last row
    emu.call(0x486D20, (2000, 2000, 0, _f32_bits(1.0), 0), ecx=picture_emu.VILLAGER0)
    scenes = [(list(emu.blits), pp.event_plan(art, pp.Person(False, 100, 12, 13), False))]
    for female, head, body in ((True, 7, 9), (False, 30, 44)):
        emu.blits = []
        emu.call(0x439930, (rect, 2000, 2000, int(female), head, body, _f32_bits(0.6)), ecx=scene)
        scenes.append((list(emu.blits), pp.tree_plan(art, pp.Person(female, 0, head, body), True)))
    for blits, plan in scenes:
        origin, size = (2000 - 100, 2000 - 120), 200
        for colour in ((0, 0, 0), (255, 255, 255), (40, 160, 90)):
            game = emu.blit_onto(colour, blits, size, size, origin)
            screen = bytearray(bytes(colour) * (size * size))
            for d in plan:
                piece, touched = pi.game_layer_and_touched(art.image(d.file), d.rect, d.scale, d.alpha)
                for j in range(piece.height):
                    for i in range(piece.width):
                        k = j * piece.width + i
                        if touched[k]:
                            r, g, b, a = piece.data[k * 4:k * 4 + 4]
                            at = ((d.y + 2000 - origin[1] + j) * size + d.x + 2000 - origin[0] + i) * 3
                            for c, v in enumerate((r, g, b)):
                                screen[at + c] = (v * a + screen[at + c] * (255 - a) + 0x7F) >> 8
            assert bytes(screen) == game, colour


def test_toned_pictures_are_the_skin_tones_recolour(vanilla):
    """A toned picture is the Skin Tones patch's own recolour: the Skin Tones preview (vf1_skin_art.preview, which
    tests/test_skin_tone_draw.py holds to vf1skin.dll pixel for pixel) is made again, pixel for pixel, from the
    Picture Studio's pictures in each tone; every toned cell is cut from vf1_skin_art.toned_band's copy of its row of
    cells; untoned parts (the shadow, what is carried) are the game's own."""
    import vf1_skin_art as skin
    art = pp.Art(vanilla)
    rows = []
    for female, head, body in skin.PREVIEW_PEOPLE:
        spec = {"view": "house", "female": female, "age": skin.PREVIEW_AGE, "head": head, "body": body,
                "pose": pp.STANDING_POSE, "head_turn": pp.FRONT_HEAD, "shadow": False}
        rows.append([pp.render(art, dict(spec, tone=t)).cropped(1) for t in range(1, tones.TONE_COUNT + 1)])
    cell_w = max(p.width for row in rows for p in row)
    cell_h = max(p.height for row in rows for p in row)
    gap = skin.PREVIEW_GAP
    made = pi.Image(tones.TONE_COUNT * (cell_w + gap) - gap, len(rows) * (cell_h + gap) - gap)
    for r, row in enumerate(rows):
        for k, p in enumerate(row):
            made.draw(p, k * (cell_w + gap) + (cell_w - p.width) // 2, r * (cell_h + gap) + (cell_h - p.height))
    assert made == skin.preview(vanilla)
    # every view's toned cells, from toned_band; the store's outfit and the shadow never toned
    for view, _label in pp.VIEWS:
        spec = dict(pm.CUSTOM_DEFAULTS, view=view, head=11, body=17, age=500, babies=2, tone=10, baby_tone=4,
                    picture=17)
        plan = pp.plan_for(art, spec)
        assert pm.tone_note(art, spec) == ""
        toned = pp.render(art, spec)
        if view == "outfit":
            assert toned == pp.render(art, dict(spec, tone=0))
            continue
        assert toned != pp.render(art, dict(spec, tone=0)), view
        for call in plan:
            x0, y0, x1, y1 = call.rect
            if x1 <= x0 or y1 <= y0:
                continue
            tone = 4 if pp.baby_draw(call) else 10
            mask = pp.skin_mask(art, call.file)
            if mask is None:
                assert pp.layer(art, call, tone) == pi.game_layer(art.image(call.file), call.rect, call.scale)
                continue
            ch = art.size(call.file)[1] // pp._SHEET_ROWS[call.file.casefold()]
            top = y0 // ch * ch
            band = skin.toned_band(art.image(call.file), mask, top, ch, tone, skin.COLUMNS[call.file],
                                   skin.PEOPLE_ACROSS[call.file], call.file in skin.LIP_SHEETS)
            assert pp.layer(art, call, tone) == pi.game_layer(band, (x0, y0 - top, x1, y1 - top), call.scale), view
    held = pp.render(art, dict(pm.CUSTOM_DEFAULTS, babies=1, tone=0, baby_tone=7))
    assert held != pp.render(art, dict(pm.CUSTOM_DEFAULTS, babies=1, tone=0, baby_tone=0))   # the held baby alone


# ------------------------------------------------------------------ "Picture Studio Pictures"
# The Virtual Villagers patcher's copy of the game's pictures (vv_picture_image.py picture_source, build_cache and
# CacheSource; vv_picture_studio.py find_game, :748-775): copied once from the game folder (only read), checked
# against its manifest, read from the copy; "Find game..." refuses a folder that is not the game's and copies again.
def _game_copy(game: Path, tmp_path: Path) -> Path:
    import shutil
    folder = tmp_path / "Virtual Families"
    shutil.copytree(game, folder)
    return folder


def test_the_pictures_are_copied_once_and_read_from_the_copy(tk_root, game, tmp_path):
    from conftest import snapshot
    before = snapshot(game)
    maker = pm.PictureMaker(tk_root, game_folders=[game])
    try:
        maker.quiet = True
        copy = pm.people_copy()
        assert maker.source == pm.Source(copy, str(game)) and maker.art().folder == copy
        assert copy.parent == pi.cache_root() and copy.name == "Virtual Families"
        manifest = __import__("json").loads((copy / pi.MANIFEST).read_text(encoding="utf-8"))
        assert manifest["built_from"] == str(game)
        assert set(manifest["files"]) == {f"Images/{n}" for n in pp.required_files()} | {"Assets/animpts.dat"}
        for name, entry in manifest["files"].items():
            data = (game / name).read_bytes()
            assert (copy / name).read_bytes() == data and entry["size"] == len(data)
            assert entry["sha256"] == __import__("hashlib").sha256(data).hexdigest().upper()
        assert "copied into Picture Studio Pictures" in maker.status_var.get() and str(game) in maker.status_var.get()
    finally:
        maker.close()
    assert snapshot(game) == before                                          # the game folder is only read
    stamp = (copy / pi.MANIFEST).stat().st_mtime_ns
    again = pm.PictureMaker(tk_root, game_folders=[game])                     # copied once: used as it is
    try:
        assert again.source.folder == copy and (copy / pi.MANIFEST).stat().st_mtime_ns == stamp
    finally:
        again.close()
    (copy / "Images" / "carrying.png").write_bytes(b"changed")           # a changed file: copied again
    assert not pi.PictureCopy(copy, pm.people_required()).ok
    third = pm.PictureMaker(tk_root, game_folders=[game])
    try:
        assert third.source.folder == copy and pi.PictureCopy(copy, pm.people_required()).ok
        assert (copy / "Images" / "carrying.png").read_bytes() == (game / "Images" / "carrying.png").read_bytes()
    finally:
        third.close()


def test_no_game_folder_uses_the_copy_or_says_find_game(tk_root, game):
    maker = pm.PictureMaker(tk_root)
    try:
        assert maker.source == pm.Source(None) and maker.status_var.get() == pm.NONE_FOUND
    finally:
        maker.close()
    pm.PictureMaker(tk_root, game_folders=[game]).close()                    # a copy is made
    later = pm.PictureMaker(tk_root)
    try:
        assert later.source.folder == pm.people_copy() and later.art().problem() == ""
        assert str(game) in later.status_var.get()
    finally:
        later.close()


def test_find_game_refuses_a_wrong_folder_and_copies_again(tk_root, game, tmp_path, monkeypatch):
    said, asked = [], []
    monkeypatch.setattr(pm.messagebox, "showwarning", lambda title, text, **_k: said.append((title, text)))
    monkeypatch.setattr(pm.filedialog, "askdirectory", lambda **k: asked.append(k.get("title")) or "")
    folder = _game_copy(game, tmp_path)
    maker = pm.PictureMaker(tk_root)
    try:
        assert _button(maker, "Find game...") is maker.find_button
        maker.find_button.invoke()                                            # Cancel: nothing
        assert asked == ["Choose your Virtual Families game folder"] and said == [] and maker.source.folder is None
        wrong = tmp_path / "not the game"
        (wrong / "Images").mkdir(parents=True)
        result = maker.find_game(str(wrong))
        assert said == [("Picture Studio", f"{wrong} is not a Virtual Families game folder: its Images folder does "
                                           "not have every picture the game draws family members with.")]
        assert result == said[0][1] and not pm.people_copy().exists()         # nothing copied
        said.clear()
        assert maker.find_game(str(folder / "Images")) == "" and said == []  # its Images folder: the game folder
        assert maker.game_folder() == folder and maker.source == pm.Source(pm.people_copy(), str(folder))
        drawn = maker.art().image("carrying.png")
        changed = pi.Image(drawn.width, drawn.height)
        changed.data[:] = bytes((9, 8, 7, 255)) * (drawn.width * drawn.height)
        (folder / "Images" / "carrying.png").write_bytes(changed.to_png())
        maker.find_game(str(folder))                                          # copied again, and read again
        assert maker.art().image("carrying.png") == changed
        assert (pm.people_copy() / "Images" / "carrying.png").read_bytes() ==             (folder / "Images" / "carrying.png").read_bytes()
    finally:
        maker.close()


def test_a_copy_that_fails_is_said_and_the_game_folder_is_read(tk_root, game, monkeypatch):
    said = []
    monkeypatch.setattr(pm.messagebox, "showwarning", lambda title, text, **_k: said.append(text))

    def fail(*_args, **_kwargs):
        raise pi.CopyFailed(pi.cache_root(), error=OSError("the disk is full"))
    monkeypatch.setattr(pi, "build_copy", fail)
    maker = pm.PictureMaker(tk_root)
    try:
        assert maker.find_game(str(game)) == said[0]
        assert said == [f"The pictures could not be copied: The picture cache could not be written in "
                        f"{pi.cache_root()} (the disk is full). They are read from the game folder while this "
                        "window is open."]
        assert maker.source == pm.Source(game, "", said[0]) and maker.art().folder == game
        assert maker.art().problem() == "" and said[0] in maker.status_var.get()
    finally:
        maker.close()


def test_the_everything_tab_has_its_own_copy_of_every_picture(tk_root, game):
    maker = pm.PictureMaker(tk_root, game_folders=[game])
    try:
        maker.quiet = True
        maker.ensure_catalogue()
        copy = pm.everything_copy()
        assert maker.everything_source == pm.Source(copy, str(game)) and maker.catalogue_files.folder == copy
        assert copy == pi.cache_root() / "Everything" / "Virtual Families"
        wanted = set(pm.everything_files(game)) | set(pm.people_required())   # icon.bmp, lsmap.dat: not here
        assert sorted(p.relative_to(copy).as_posix() for p in copy.rglob("*") if p.is_file()
                      and p.name != pi.MANIFEST) == sorted(n for n in wanted if (game / n).is_file())
        assert len(pm.everything_files(game)) == len(list((game / "Images").iterdir())) + 2
    finally:
        maker.close()


def test_my_pictures_copy_again(tk_root, game, tmp_path):
    """My pictures writes into the game folder (never the copy); the copy is then made again from it."""
    folder = _game_copy(game, tmp_path)
    maker = pm.PictureMaker(tk_root, game_folders=[folder])
    try:
        maker.quiet = True
        assert maker.my_pictures.game_folder() == folder                     # the real game folder
        before = maker.art().image("carrying.png")
        changed = pi.Image(before.width, before.height)
        changed.data[:] = bytes((1, 200, 3, 255)) * (before.width * before.height)
        (folder / "Images" / "carrying.png").write_bytes(changed.to_png())
        assert maker.art().image("carrying.png") == before               # the copy, as it was
        maker.copy_again()
        assert maker.art().image("carrying.png") == changed
    finally:
        maker.close()




def test_the_copy_is_swapped_in_even_while_a_virus_scanner_holds_a_file(game, monkeypatch):
    """Windows refuses to move a folder for a moment while a scanner has a file in it open: tried again."""
    real, refused = os.replace, []

    def replace(a, b):
        if len(refused) < 2:
            refused.append(a)
            raise PermissionError(5, "Access is denied")
        real(a, b)
    monkeypatch.setattr(pi.os, "replace", replace)
    monkeypatch.setattr(pi.time, "sleep", lambda _s: None)
    pi.build_copy(game, pm.people_files(game), pm.people_copy(), pm.people_required())
    assert len(refused) == 2 and pi.PictureCopy(pm.people_copy(), pm.people_required()).ok


# ------------------------------------------------------------------ the window's shape (the Virtual Villagers patcher's)
def test_the_window_shape_top_row_png_box_and_help(tk_root, game, tmp_path, monkeypatch):
    folder = tmp_path / "saves"
    _save(folder, 3, {0: villager_record(name="Ann", sex=1, age=500, head=3, body=4)})
    maker = pm.PictureMaker(tk_root, save_folders=[folder], game_folders=[game])
    try:
        maker.quiet = True
        maker.window.update_idletasks()
        screen_w, screen_h = maker.window.winfo_screenwidth(), maker.window.winfo_screenheight()
        width, height = min(1220, screen_w - 60), min(820, screen_h - 110)
        assert maker.window.geometry().startswith(f"{width}x{height}")
        assert maker.window.minsize() == (min(780, width), min(520, height))
        # one top row: Save folder, Family, Game folder with Find game..., "?"
        row = maker.find_button.master.master
        assert row is maker.folder_box.master.master is maker.slot_box.master.master
        words = [w.cget("text") for w in _widgets(row) if w.winfo_class() in ("TLabel", "TButton")]
        assert words == ["Save folder:", "Choose...", "Family:", "Game folder:", "Find game...", "?"]
        assert list(maker.slot_box.cget("values")) == ["Save 3: Picture"]
        # the PNG pictures box
        box = next(w for w in _widgets(maker.window) if w.winfo_class() == "TLabelframe"
                   and w.cget("text") == "PNG pictures")
        texts = [w.cget("text") for w in _widgets(box) if w.winfo_class() in ("TLabel", "TRadiobutton",
                                                                                "TCheckbutton")]
        assert texts == ["Size:", "Game size", "2x", "4x", "Custom:", "x", "px", "Small clear margin"]
        # From my save: nothing picked first, VV's words; a horizontal scroll bar; a 300-pixel preview
        assert maker.selected_thing() is None
        assert maker.save_preview["info"].cget("text") == "Click someone to see them as the game draws them."
        assert str(maker.save_hbar.cget("orient")) == "horizontal"
        assert pm.PREVIEW == 300 and int(maker.save_preview["canvas"].cget("width")) == 300
        # VV's sentence when someone cannot be drawn
        _pick_first(maker)
        monkeypatch.setattr(maker, "render_thing", lambda _t: (_ for _ in ()).throw(pi.PictureError("no art")))
        maker._show_saved()
        label = maker.selected_thing().item.label
        assert maker.save_preview["info"].cget("text") == f"{label}: this cannot be drawn (no art)."
        # the help window: the title, a read-only text with a scroll bar, Close; Esc closes it
        help_window = maker.show_help()
        try:
            assert help_window.title().startswith("How to use: ")
            text = help_window.help_text
            assert str(text.cget("state")) == "disabled" and text.cget("yscrollcommand")
            assert text.get("1.0", "end").strip()
            assert help_window.bind("<Escape>")                                      # Esc closes it
            close = next(w for w in _widgets(help_window) if w.winfo_class() == "TButton" and w.cget("text") == "Close")
            close.invoke()
            assert not help_window.winfo_exists()
        finally:
            if help_window.winfo_exists():
                help_window.destroy()
    finally:
        maker.close()


def test_another_save_clears_the_last_ones_picture(tk_root, game, tmp_path, monkeypatch):
    """A folder with no family, or one whose list has nobody picked yet: no picture, and Save PNG... saves none."""
    folder, empty = tmp_path / "saves", tmp_path / "empty"
    _family_save(folder)
    empty.mkdir()
    maker, said, _asked = _saving_window(tk_root, monkeypatch, [folder], game)
    try:
        for other in (empty, folder):
            maker.choose_save_folder(str(folder))
            _pick_first(maker)
            assert maker.shown["save"] and maker.save_preview["canvas"].find_all()
            maker.choose_save_folder(str(other))
            assert "save" not in maker.shown and not maker.save_preview["canvas"].find_all()
            said.clear()
            assert maker.save_png("save", str(tmp_path / "x.png")) is None
            assert said == [("info", "Picture Studio", "Pick a picture first.")]
        assert not (tmp_path / "x.png").exists()
    finally:
        maker.close()


def test_a_long_folder_name_keeps_its_number(tmp_path, monkeypatch):
    """The number is added after a long name is cut to 80, so a taken name always leads to a new one."""
    made = [pm.PictureMaker._new_folder(tmp_path, "N" * 100)]
    monkeypatch.setattr(pm.pi, "safe_file_name", _at_most(pm.pi.safe_file_name, 50))     # a loop fails, never hangs
    made += [pm.PictureMaker._new_folder(tmp_path, "N" * 100) for _ in range(2)]
    assert [p.name for p in made] == ["N" * 80, "N" * 76 + " (2)", "N" * 76 + " (3)"]
    assert pm.PictureMaker._new_folder(tmp_path, "Picture").name == "Picture"
    assert pm.PictureMaker._new_folder(tmp_path, "Picture").name == "Picture (2)"


def _at_most(function, calls):
    left = [calls]

    def limited(*args, **kwargs):
        left[0] -= 1
        assert left[0] >= 0, "called again and again"
        return function(*args, **kwargs)
    return limited
