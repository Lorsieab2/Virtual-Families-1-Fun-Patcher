"""Pet Fixes (setting PetFixes, on by default; native/vf1petfix/vf1petfix.cpp).

The owner (2026-12-30), word for word: "dragging the pets in Virtual Fmilies 1 should also move the main scene/house
with it, like Virtual Families 2. and they should make sounds when clicked (use the Virtual families 2 sounds for dogs,
cats and turtles)" and "include the pet fixes in a single patch "Pet Fixes", default on in defaults and owners defaults". Then
(2026-12-31): "for vf1's pet moving with the cursor, can you make it so that it works like how villagers scroll the
screen when picked up?" and "make the pet sounds louder".

Every pin of the DLL is proved on the vanilla executable, and the DLL's hooks are driven through the call sites the game
uses, in test_all_three_pets.py's emulated game. The view's own scrolling (0x496590, 0x4965F0, 0x496630, 0x4966F0) is the game's
real code; the sound object's constructor, volume and play are stand-ins that record their calls."""
from __future__ import annotations

import json
import re
import struct
import subprocess

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

import pefile  # noqa: E402

from conftest import ROOT  # noqa: E402
from test_all_three_pets import (AGITATE, CAT, DOG, DRAW_CALL, DRAW_PETS, FILES_PATH, MANAGER, PET_UPDATE,  # noqa: E402
                                 PRESENT, PRESS, TURTLE, UPDATE_CALL, VIEW_X, VIEW_Y, PetsWorld, pet, s32)
from test_family_history import _env, need_toolchain, vanilla_exe  # noqa: E402

CPP = (ROOT / "native" / "vf1petfix" / "vf1petfix.cpp").read_text(encoding="utf-8")
FUN = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
MANIFEST = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
SCROLL_CALL, EDGE_SCROLL, STOP_SCROLL, MOVE_VIEW = 0x445601, 0x496590, 0x496630, 0x4966F0
STEER, HOUSE_RECT = 0x4965F0, 0x4FE180
SOUND_CTOR, SOUND_PLAY, SOUND_VOLUME, MASTER, SOUND_COUNT = 0x40C880, 0x40C8F0, 0x40C980, 0x569C18 + 0xF20, 0x5008AC
CATS = [f"sfx_catmeow{n}.ogg" for n in ("", "_2", "_3", "_4", "_5")]
DOGS = [f"sfx_dog{n}.ogg" for n in ("", "_2", "_3", "_4", "_5", "_6", "_7", "_8", "_9")]


# ===================================================================== the pins
def _names():
    return {k: int(v, 16) for k, v in re.findall(r"(k\w+) = (0x[0-9A-Fa-f]+)[,;]", CPP)}


def test_every_pin_and_hooked_call_is_the_vanilla_executables():
    pe, names = pefile.PE(str(vanilla_exe())), _names()
    pins = re.findall(r"\{ (k\w+|0x[0-9A-Fa-f]+), (\d+), \"([0-9a-f]+)\" \}", CPP)
    assert len(pins) == 24
    for va, n, hexs in pins:
        va = names[va] if va in names else int(va, 16)
        assert len(hexs) == 2 * int(n) and pe.get_data(va - 0x400000, int(n)).hex() == hexs, hex(va)
    calls = {int(site, 16): names[t] for site, t in re.findall(r"\{ (0x[0-9A-Fa-f]+), (k\w+) \}", CPP)}
    assert calls == {PRESS: AGITATE, UPDATE_CALL: PET_UPDATE, DRAW_CALL: DRAW_PETS, SCROLL_CALL: EDGE_SCROLL}
    for site, target in calls.items():
        call = pe.get_data(site - 0x400000, 5)
        assert call[0] == 0xE8 and site + 5 + struct.unpack("<i", call[1:])[0] == target, hex(site)


def test_the_game_functions_it_calls_take_what_it_passes():
    """The conventions the DLL's typedefs rely on, read from the vanilla code (a wrong count unbalances the stack)."""
    pe = pefile.PE(str(vanilla_exe()))

    def at(va, n):
        return pe.get_data(va - 0x400000, n)
    assert at(0x4316B3, 3) == bytes.fromhex("c20800")            # SetFeetPos(x, y): ret 8
    assert at(0x434918, 3) == bytes.fromhex("c20400")            # ForgetPlans' tail (0x434840): ret 4, the pet
    assert at(0x431810, 13) == bytes.fromhex("568bcec686e41b000001e8f10f")[:13]   # Init: push esi; mov ecx, esi
    assert at(0x4318C8, 8) == bytes.fromhex("508bcee8e0310000")  # Init: PlanToWait(rand(5) + 1, 2)
    assert at(0x496602, 3) == bytes.fromhex("c20800")            # the steering (x, y): ret 8
    assert at(0x4965E4, 3) == bytes.fromhex("c20800")            # EdgeScroll(x, y): ret 8
    assert at(0x40C8E2, 3) == bytes.fromhex("c20400")            # ldwSoundFx(file): ret 4
    assert at(0x40C87C, 3) == bytes.fromhex("c20400")            # Play(loop): ret 4
    assert at(0x4083D1, 3) == bytes.fromhex("c20400")            # GetCursorPos(window, out): ret 4
    assert "PetOfFn ForgetPlans" in CPP and "ForgetPlans(gHeld, gHeld)" in CPP


def test_the_vf2_numbers_and_never_the_games_random_numbers():
    assert "kPickupMove = 15, kHangBelow = 0x14" in CPP
    assert "rand" not in re.sub(r"//.*", "", CPP)
    assert re.findall(r'"(sfx_\w+\.ogg)"', CPP) == CATS + DOGS + ["sfx_lizard.ogg"]


# ===================================================================== the patcher's side
def test_the_patch_row():
    import vf1_game_mechanics as gm
    import vf1_patcher as vp
    import vf1_patcher_gui as gui
    rows = {s["id"]: s for s in MANIFEST["settings"]}
    row = rows["PetFixes"]
    assert (row["label"], row["default"], row["category"]) == ("Pet Fixes", True, "main")
    assert "PetFixes" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS and "PetFixes" not in vp.SELECT_ALL_OFF_SETTING_IDS
    assert gm.PATCH_SETTINGS["PetFixes"] == ("Pet Fixes", True)
    assert '"ids": ["PetFixes"]' in (ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8")
    files = {f["target"]: f["source"] for f in row["files"]}
    top = "Virtual Families 1 Patcher Files/"
    assert files.pop(top + "vf1petfix.dll") == "vf1petfix.dll"
    assert files == {f"{top}Pet Sounds/{n}": f"PetSounds/{n}" for n in CATS + DOGS + ["sfx_lizard.ogg"]}


def test_vf1fun_loads_it_with_or_without_the_three_pets():
    start = FUN[FUN.index("VF1Fun_Startup() {"):]
    assert 'if (SettingOn(L"PetFixes", true))' in start
    assert start.count('LoadFixCompanion(L"vf1petfix.dll", "VF1PetFix_Startup");') == 1


# ===================================================================== the DLL under emulation
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("petfix_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_petfix.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"exe": exe, "vf1petfix.dll": out / "vf1petfix.dll"}


class FixWorld(PetsWorld):
    DLL, SETTING, NAME = "vf1petfix.dll", "PetFixes", "VF1PetFix"
    STATUS = ("magic", "version", "requested", "installed", "held", "pending", "pickups", "drops", "startles",
              "scrolls", "sounds", "sound")

    def __init__(self, built, missing=(), broken=(), **kw):
        self.missing, self.broken = set(missing), set(broken)
        super().__init__(built, **kw)

    def _win32(self):
        super()._win32()

        def attributes(emu):
            path = emu.wstr(emu.arg(0))
            assert path.startswith(FILES_PATH + "Pet Sounds\\"), path
            return (0xFFFFFFFF if path.rsplit("\\", 1)[1] in self.missing else 0x20), 4
        self.e.imports.update({"GetFileAttributesW": attributes, "GetTickCount": lambda emu: (123456, 0)})

    def _seams(self):
        super()._seams()
        e = self.e
        e.w32(MASTER, struct.unpack("<I", struct.pack("<f", 0.25))[0])
        e.w32(SOUND_COUNT, 7)
        self.sounds = {}

        def ctor(emu):
            name = emu.read(emu.arg(0), 120).split(b"\0")[0].decode("ascii")
            impl = emu.alloc(16)
            emu.w32(impl, 0 if name.rsplit("\\", 1)[1] in self.broken else 0x1234)
            emu.w32(emu.ecx, impl)
            emu.w32(SOUND_COUNT, emu.r32(SOUND_COUNT) + 1)
            self.sounds[emu.ecx] = name
            self.log.append(("load", name))
            return emu.ecx, 4

        def volume(emu):
            self.log.append(("volume", self.sounds[emu.ecx], struct.unpack("<f", struct.pack("<I", emu.arg(0)))[0]))
            return 0, 4

        def play(emu):
            self.log.append(("play", self.sounds[emu.ecx], emu.arg(0) & 0xFF))
            return 0, 4
        for va, fn in ((SOUND_CTOR, ctor), (SOUND_VOLUME, volume), (SOUND_PLAY, play)):
            e.seam(va, fn)

    def click(self, slot):
        self.button = 1
        self.cursor = (300, 200)
        self.press(slot, 300, 200)
        self.button = 0
        self.frame()

    def pick_up(self, slot, at):
        self.button = 1
        self.press(slot, 300, 200)
        self.cursor = at
        self.frame()

    def tick(self, picked_person=None):
        """One update of the house, in the game's order: the pets, the selected person's scroll, the view itself."""
        self.update_all()
        if picked_person:
            self.e.call(self.hook(SCROLL_CALL), picked_person, ecx=VIEW_X)
        self.e.call(MOVE_VIEW, ecx=VIEW_X)
        self.frame()

    def view(self):
        return s32(self.e.r32(VIEW_X)), s32(self.e.r32(VIEW_Y))


def fixes(built, **kw):
    return FixWorld(built, **kw)


HOOKS = (PRESS, UPDATE_CALL, DRAW_CALL, SCROLL_CALL)


def test_off_installs_nothing(built):
    w = fixes(built, setting=0)
    assert w.installed == 0 and w.status()["installed"] == 0 and w.writes == 0
    assert w.hook(SCROLL_CALL) == EDGE_SCROLL and w.hook(PRESS) == AGITATE


def test_on_installs_every_hook_and_a_refused_write_puts_all_back(built):
    w = fixes(built)
    assert w.installed == 1 and w.status()["magic"] == 0x51314656
    stock = {PRESS: AGITATE, UPDATE_CALL: PET_UPDATE, DRAW_CALL: DRAW_PETS, SCROLL_CALL: EDGE_SCROLL}
    assert all(w.hook(s) != stock[s] for s in HOOKS)
    for n in range(1, 5):
        w = fixes(built, fail_write=n)
        assert w.installed == 0 and all(w.hook(s) == stock[s] for s in HOOKS), n


def test_a_changed_executable_installs_nothing(built):
    w = fixes(built, before_startup=lambda w: w.e.write(EDGE_SCROLL + 9, b"\x90"))
    assert w.installed == 0 and w.writes == 0


def test_a_click_without_moving_startles_the_pet_when_let_go(built):
    w = fixes(built)
    w.give(0, CAT)
    w.button = 1
    w.cursor = (300, 200)
    w.press(0, 300, 200)
    assert w.took("agitate") == [] and w.status()["pending"] == 1
    w.cursor = (310, 210)                                               # 10 pixels: still a click
    w.frame()
    assert w.status()["held"] == 0 and w.took("agitate") == []
    w.button = 0
    w.frame()
    assert w.took("agitate") == [("agitate", 0)] and w.status()["startles"] == 1
    assert w.status()["pending"] == 0 and w.took("forget") == [] and w.took("feet") == []
    assert w.draws == 2                                                 # the game drew its pets each frame


def test_moving_fifteen_pixels_picks_it_up_and_it_hangs_from_the_mouse(built):
    w = fixes(built)
    w.give(0, CAT)
    w.give(1, DOG)
    w.button = 1
    w.press(1, 300, 200)
    w.cursor = (300, 215)
    w.frame()
    st = w.status()
    assert st["held"] == 2 and st["pickups"] == 1 and st["pending"] == 0
    assert w.took("forget") == [("forget", 1)]
    assert w.took("feet") == [("feet", 1, 300 + 100, 215 + 40 + 0x14)]  # world = screen + view; 20 px below
    w.cursor = (420, 330)
    w.frame()
    assert w.took("feet")[-1] == ("feet", 1, 520, 390)
    w.update_all()                                                      # the held pet stays still
    assert [s for what, s in w.took("update")] == [0]
    assert w.took("agitate") == []


def test_letting_go_puts_it_on_the_nearest_walkable_spot(built):
    w = fixes(built)
    w.give(2, TURTLE)
    w.button = 1
    w.press(2, 300, 200)
    w.cursor = (330, 200)
    w.frame()
    w.button = 0
    w.frame()
    st = w.status()
    assert st["held"] == 0 and st["drops"] == 1
    assert w.took("nearest") == [("nearest", 430, 260)]
    assert w.took("feet")[-1] == ("feet", 2, 430, 600)                 # snapped to the floor
    assert w.took("wait") == [("wait", 2, 3, 2)]
    w.update_all()
    assert [s for what, s in w.took("update")] == [2]                  # and it goes about its business


def test_a_pet_removed_while_held_is_let_go(built):
    w = fixes(built)
    w.give(0, DOG)
    w.button = 1
    w.press(0, 300, 200)
    w.cursor = (300, 260)
    w.frame()
    assert w.status()["held"] == 1
    w.e.write(pet(0) + PRESENT, b"\0")                                 # as Cheat Upgrades' Remove This Pet leaves it
    w.frame()
    assert w.status()["held"] == 0
    assert w.took("nearest") == [] and w.status()["drops"] == 0


# ------------------------------------------------------------------ the house moves along
def by_the_game(at):
    """The speed the game gives the view for a person in the hand at this pointer (0x445F72..0x446018)."""
    x, y = max(20, min(780, at[0])), max(20, min(561 - 60, at[1]))
    return int((x - 400) / 20), int((y - 280) / 20)


def test_the_steering_is_the_games_own_for_a_person_in_the_hand():
    """The numbers, read from the vanilla mouse-move code of theMainScene."""
    pe = pefile.PE(str(vanilla_exe()))

    def at(va, hexs):
        assert pe.get_data(va - 0x400000, len(hexs) // 2).hex() == hexs, hex(va)
    at(0x445F72, "83c0143bc8")                                          # left + 20
    at(0x445F7E, "83c0ec")                                              # right - 20
    at(0x445F8A, "83c014")                                              # top + 20
    at(0x445F94, "83c0c4")                                              # bottom - 60
    at(0x445FE0, "803d8c57890000753a")                                  # not while the game takes the view somewhere
    at(0x445FE9, "8d8b70feffffb867666666f7e9c1fa03")                    # (x - 400) / 20
    at(0x446000, "8d97e8feffffb867666666f7eac1fa03")                    # (y - 280) / 20
    call = pe.get_data(0x44601E - 0x400000, 5)
    assert call[0] == 0xE8 and 0x446023 + struct.unpack("<i", call[1:])[0] == STEER
    assert struct.unpack("<4i", pe.get_data(HOUSE_RECT - 0x400000, 16)) == (0, 0, 800, 561)
    assert "kInside = 0x14, kInsideBottom = 0x3C" in CPP
    assert "kMiddleX = 0x190, kMiddleY = 0x118, kPixelsPerStep = 20" in CPP


@pytest.mark.parametrize("at", [(790, 200), (5, 200), (400, 550), (400, 5), (790, 5), (500, 280), (300, 340), (0, 599)])
def test_a_held_pet_steers_the_house_as_a_held_person_does(built, at):
    w = fixes(built)
    w.e.w32(VIEW_X, 600)
    w.e.w32(VIEW_Y, 700)
    w.give(0, DOG)
    w.pick_up(0, at)
    dx, dy = by_the_game(at)
    for n in range(1, 6):
        w.tick()
        assert w.view() == (600 + dx * n, 700 + dy * n)
    x, y = max(20, min(780, at[0])), max(20, min(501, at[1]))           # kept inside the picture, as a held person is
    assert w.took("feet")[-1] == ("feet", 0, x + w.view()[0], y + w.view()[1] + 0x14)   # still in the hand
    w.button = 0
    w.frame()                                                           # let go: the house stands still
    view = w.view()
    w.tick()
    assert w.view() == view


def test_the_view_stands_still_in_the_middle_and_stops_at_the_ends_of_the_house(built):
    w = fixes(built)
    w.give(0, CAT)
    w.pick_up(0, (405, 290))
    for _ in range(5):
        w.tick()
    assert w.view() == (100, 40)
    w.cursor = (799, 599)
    for _ in range(200):
        w.tick()
    assert w.view() == (0x4E0, 0x5CF)
    w.cursor = (0, 0)
    for _ in range(200):
        w.tick()
    assert w.view() == (0, 0)


def test_the_view_moves_while_the_game_is_paused_too(built):
    """Paused, the game updates no pets but still draws the house and moves the view, as with a held person."""
    w = fixes(built)
    w.give(0, CAT)
    w.pick_up(0, (780, 280))
    x = w.view()[0]
    for _ in range(4):
        w.e.call(MOVE_VIEW, ecx=VIEW_X)
        w.frame()
    assert w.view() == (x + 4 * 19, 40)


def test_the_game_taking_the_view_somewhere_is_left_alone(built):
    w = fixes(built)
    w.give(0, CAT)
    w.pick_up(0, (400, 280))
    w.e.w32(VIEW_X + 0xC, 700)                                          # CWorldView's own move to a place (0x496610)
    w.e.w32(VIEW_X + 0x10, 40)
    w.e.write(VIEW_X + 8, b"\1")
    w.cursor = (20, 280)
    w.tick()
    assert w.view()[0] > 100 and w.e.r32(VIEW_X + 0xC) == 700


def test_the_selected_person_moves_the_view_only_with_no_pet_in_the_hand(built):
    w = fixes(built)
    w.give(0, CAT)
    w.tick(picked_person=(100 + 790, 40 + 200))                         # the game's own scroll, untouched
    assert w.view() == (101, 40)
    w.pick_up(0, (400, 330))
    x, y = w.view()
    w.tick(picked_person=(x + 790, 240))                                # the person is at the edge: the pet decides
    w.tick(picked_person=(x + 790, 240))
    assert w.view() == (x, y + 4)


def test_nothing_scrolls_without_a_pet_in_the_hand(built):
    w = fixes(built)
    w.give(0, CAT)
    w.cursor = (799, 599)
    for _ in range(5):
        w.tick()
    assert w.view() == (100, 40) and w.status()["scrolls"] == 0


# ------------------------------------------------------------------ the sounds
@pytest.mark.parametrize("kind, names", [(CAT, CATS), (DOG, DOGS), (TURTLE, ["sfx_lizard.ogg"])])
def test_a_click_plays_one_of_the_animals_sounds(built, kind, names):
    w = fixes(built)
    w.give(3, kind)
    for _ in range(120):
        w.click(3)
    plays = w.took("play")
    assert len(plays) == 120 == w.status()["sounds"] and len(w.took("agitate")) == 120
    assert {p[1].rsplit("\\", 1)[1] for p in plays} == set(names)       # every one of them, and no other animal's
    assert all(p[1].startswith("..\\Virtual Families 1 Patcher Files\\Pet Sounds\\") and p[2] == 0 for p in plays)
    assert len(w.took("load")) == len(names)                            # each file is read once
    assert {v[2] for v in w.took("volume")} == {0.25}                   # the game's sound volume
    assert w.e.r32(SOUND_COUNT) == 7                                    # the game still closes fmod itself


def test_a_drag_makes_no_click_sound(built):
    w = fixes(built)
    w.give(0, DOG)
    w.pick_up(0, (300, 260))
    w.button = 0
    w.frame()
    assert w.status()["drops"] == 1 and w.took("play") == [] and w.took("agitate") == []


@pytest.mark.parametrize("how", ["missing", "broken"])
def test_a_sound_that_does_not_load_is_silent_and_the_pet_still_reacts(built, how):
    w = fixes(built, **{how: ["sfx_lizard.ogg"]})
    w.give(0, TURTLE)
    w.click(0)
    w.click(0)
    assert w.took("play") == [] and w.status()["startles"] == 2 and w.status()["sounds"] == 0
    assert len(w.took("load")) == (1 if how == "broken" else 0)


def test_the_sounds_are_as_loud_as_the_games_own():
    """tools/louder_pet_sounds.py made them; as Virtual Families 2 has them, a meow is 12 dB quieter than these."""
    sf = pytest.importorskip("soundfile")
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import louder_pet_sounds as loud
    assert loud.NAMES == CATS + DOGS + ["sfx_lizard.ogg"]
    for name in loud.NAMES:
        x, rate = sf.read(ROOT / "patcher" / "payload" / "PetSounds" / name, always_2d=True)
        assert rate == 44100 and x.shape[1] == 2 and abs(x).max() < 1.0, name          # nothing clips
        assert loud.loudest(x, rate) > (-16 if name == "sfx_lizard.ogg" else -9.5), name   # the lizard: a short tick
