"""All Three Pets at Once (setting AllThreePets; native/vf1pets/vf1pets.cpp; vf1fun.dll's Cheat Upgrades pet rows).

The owner (2026-12-07), word for word: "add a mod to vf1 to allow families to have all 3 pets at once!!!! (dog cat
and turtle)", "allow us to pick them up and move them with the mouse", "in the cheats menu allow us to remove 1 or
all pets!!" and "i like how vf2's pets are handled for vf1".

Every pin of the DLL is proved on the vanilla executable. The game's own pet manager code runs for real under
emulation (SaveState 0x4342D0, LoadState 0x434310, Iterate 0x4343E0, SpawnPet 0x434780 with FindEmptySlot, the
store's three pet checks); the pet's own drawing, animation and plan code are stand-ins that record their calls. So
the save round trip with three pets is the stock game's, with and without the patch, and the DLL's hooks are driven
through the very call sites the game uses. Nothing here starts the game: the live checks are listed in the PR."""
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
from test_family_history import _env, need_toolchain, vanilla_exe  # noqa: E402

CPP = (ROOT / "native" / "vf1pets" / "vf1pets.cpp").read_text(encoding="utf-8")
FUN = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
MANIFEST = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))

MANAGER, FIRST, SIZE, SLOTS = 0x513CC0, 0x513CC0 + 0x2BE4, 0x2BD8, 30
INDEX, X, Y, SCALE, KIND, PRESENT, FLAG = 0x1BA0, 0x1BA4, 0x1BA8, 0x1BD4, 0x1BE0, 0x1BE4, 0x1BE5
PLAN_STATE = 0x1774
CAT, DOG, TURTLE = 0, 1, 2
SAVE_STATE, LOAD_STATE, ITERATE, SPAWN = 0x4342D0, 0x434310, 0x4343E0, 0x434780
PET_RESET, PET_UPDATE, PET_INIT, PET_SPRITES = 0x430F80, 0x431210, 0x431800, 0x431080
SET_FEET, FORGET_PLANS, PLAN_TO_WAIT, AGITATE = 0x431670, 0x432810, 0x434AB0, 0x431710
NEAREST, COLLISION_MAP, DRAW_PETS, GAME_STATE = 0x492E40, 0x8352E0, 0x434410, 0x423660
CURSOR_POS, GAME_WINDOW, VIEW_X, VIEW_Y = 0x4083B0, 0x500668, 0x895784, 0x895788
DROP_ASKS, DROP_EMPTIES, PRESS, UPDATE_CALL, DRAW_CALL = 0x443DBA, 0x443DDE, 0x447125, 0x4343FB, 0x44596C
OFFER_CHECK = {61: 0x449573, 62: 0x449597, 63: 0x4495BC}        # Pet Cat, Pet Dog, Pet Turtle
OFFERED, NEXT_ITEM = 0x4495DF, 0x4495E6
GS_PETS = 0xE1F0                                                  # theGameState's 30 x 0x30 pet records
DLL_PATH = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1pets.dll"
INVALID = 0xFFFFFFFF


def pet(slot):
    return FIRST + slot * SIZE


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


# ===================================================================== the pins
def _names():
    return {k: int(v, 16) for k, v in re.findall(r"(k\w+) = (0x[0-9A-Fa-f]+)", CPP)}


def _pins():
    names = _names()
    out = []
    for va, n, hexs in re.findall(r"\{ (k\w+|0x[0-9A-Fa-f]+), (\d+), \"([0-9a-f]+)\" \}", CPP):
        assert len(hexs) == 2 * int(n)
        out.append((names[va] if va in names else int(va, 16), bytes.fromhex(hexs)))
    return out


def _calls():
    names = _names()
    return [(int(site, 16), names[target]) for site, target in re.findall(r"\{ (0x[0-9A-Fa-f]+), (k\w+) \}", CPP)]


def test_every_pin_is_the_vanilla_executables():
    pe = pefile.PE(str(vanilla_exe()))
    pins = _pins()
    assert len(pins) == 22
    for va, want in pins:
        assert pe.get_data(va - 0x400000, len(want)) == want, hex(va)


def test_every_hooked_call_is_the_vanilla_executables():
    pe = pefile.PE(str(vanilla_exe()))
    calls = _calls()
    assert sorted(calls) == sorted([(DROP_ASKS, 0x434720), (DROP_EMPTIES, 0x434260), (PRESS, AGITATE),
                                    (UPDATE_CALL, PET_UPDATE), (DRAW_CALL, DRAW_PETS)])
    for site, target in calls:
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
    assert at(0x4083D1, 3) == bytes.fromhex("c20400")            # GetCursorPos(window, out): ret 4
    assert "PetOfFn ForgetPlans" in CPP and "ForgetPlans(gHeld, gHeld)" in CPP


def test_the_owner_words_and_the_vf2_numbers_are_in_the_source():
    assert '"allow us to pick them up and move them with the mouse"' in CPP
    assert "kPickupMove = 15, kHangBelow = 0x14" in CPP
    assert "rand" not in re.sub(r"//.*", "", CPP)                 # never the game's random numbers


# ===================================================================== the patcher's side
def test_the_patch_row():
    rows = [s["id"] for s in MANIFEST["settings"]]
    assert rows.index("AllThreePets") == rows.index("AllChildrenCollectTogether") + 1
    row = MANIFEST["settings"][rows.index("AllThreePets")]
    assert row["label"] == "All Three Pets at Once"
    assert row["default"] is False and row["category"] == "main"
    assert row["files"] == [{"source": "vf1pets.dll", "target": "Virtual Families 1 Patcher Files/vf1pets.dll"}]
    d = row["description"]
    assert "Off by default; Select All Patches and Owner's Defaults tick it." in d
    assert "Not yet tested in a running game." in d
    assert d.endswith("**Removing pets needs Cheat Upgrades; the Family History Log writes the removals.**")
    import vf1_patcher as vp
    import vf1_patcher_gui as gui
    assert "AllThreePets" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS           # ticked by Owner's Defaults
    assert "AllThreePets" not in vp.SELECT_ALL_OFF_SETTING_IDS                # ticked by Select All Patches
    assert '"ids": ["AllThreePets"]' in (ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8")
    import vf1_game_mechanics as gm
    assert gm.PATCH_SETTINGS["AllThreePets"] == ("All Three Pets at Once", False)


def test_vf1fun_loads_it_after_the_turtle_fix_and_shows_the_pet_rows():
    start = FUN[FUN.index("VF1Fun_Startup() {"):]
    assert start.index("InstallPetTurtleOfferFix();") < start.index('if (SettingOn(L"AllThreePets", false))')
    assert 'GetProcAddress(pets, "VF1Pets_Startup")' in FUN and 'L"vf1pets.dll"' in FUN
    for name in ("VF1Pets_List", "VF1Pets_Remove", "VF1Pets_RemoveAll"):
        assert f'GetProcAddress(pets, "{name}")' in FUN
    cheats = FUN[FUN.index("static Template &CheatsTemplate() {"):]
    cheats = cheats[:cheats.index("return t;")]
    for text in ('TR_N(L"Remove This Pet")', 'TR_N(L"Remove All Pets")', "ID_PET_LIST", "ID_PET_NOW"):
        assert text in cheats
    remove = FUN[FUN.index("static void RemovePets(HWND dlg, bool all) {"):]
    remove = remove[:remove.index("\n}\n")]
    assert remove.count("ConfirmRisky(") == 2                     # asks first, No the default, both buttons
    assert 'LogCheat(-1, LOG_EN(L"Pet Cheats"), lines);' in remove


# ===================================================================== the DLL under emulation
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("pets_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_pets.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"exe": exe, "dll": out / "vf1pets.dll"}


class PetsWorld:
    """The vanilla executable and vf1pets.dll in one emulated process."""

    def __init__(self, built, setting=1, before_startup=None, fail_write=None):
        from kids_emu import Emu
        self.e = e = Emu(built["exe"], built["dll"], 0)
        self.setting = setting
        self.cursor = (300, 200)
        self.button = 0
        self.log = []                    # (what, slot, ...) of every stand-in reached
        self.draws = 0
        self.fail_write = fail_write     # the n-th code write (counted from 1) that Windows refuses
        self.writes = 0
        self.gs = e.alloc(GS_PETS + SLOTS * 0x30 + 16)
        e.w32(GAME_WINDOW, e.alloc(16))
        e.w32(VIEW_X, 100)
        e.w32(VIEW_Y, 40)
        for s in range(SLOTS):
            e.w32(pet(s) + INDEX, s)
        self.sites = {va: e.read(va, 6) for va in (DROP_ASKS, DROP_EMPTIES, PRESS, UPDATE_CALL, DRAW_CALL,
                                                    *OFFER_CHECK.values())}
        self._win32()
        self._seams()
        if before_startup:
            before_startup(self)
        self.installed = s32(e.call(e.dll_export("VF1Pets_Startup")))

    def _win32(self):
        e = self.e

        def module_name(emu):
            emu.write(emu.arg(1), (DLL_PATH + "\0").encode("utf-16-le"))
            return len(DLL_PATH), 12

        def profile_int(emu):
            assert emu.wstr(emu.arg(0)) == "Patches" and emu.wstr(emu.arg(1)) == "AllThreePets"
            assert emu.wstr(emu.arg(3)).endswith("Virtual Families 1 Patcher Files\\settings.ini")
            return self.setting, 16

        def protect(emu):
            if emu.arg(2) == 0x40:
                self.writes += 1
                if self.writes == self.fail_write:
                    return 0, 16
            emu.w32(emu.arg(3), 0x20)
            return 1, 16

        e.imports.update({"GetModuleFileNameW": module_name, "GetPrivateProfileIntW": profile_int,
                          "VirtualProtect": protect, "FlushInstructionCache": lambda emu: (1, 12),
                          "GetCurrentProcess": lambda emu: (INVALID, 0),
                          "GetSystemMetrics": lambda emu: (0, 4),
                          "GetAsyncKeyState": lambda emu: (0x8000 if self.button else 0, 4)})

    def slot_of(self, address):
        assert (address - FIRST) % SIZE == 0 and 0 <= (address - FIRST) // SIZE < SLOTS, hex(address)
        return (address - FIRST) // SIZE

    def _seams(self):
        e = self.e

        def reset(emu):                  # CPet::Reset: empty, a new random spot (the stand-in's is fixed)
            p = emu.ecx
            self.log.append(("reset", self.slot_of(p)))
            emu.write(p + PRESENT, b"\0\0")
            emu.w32(p + KIND, 0)
            emu.w32(p + X, 777)
            emu.w32(p + Y, 888)
            return 0, 0

        def init(emu):                   # CPet::Init(kind, x, y): CPet::Reset first, then present with its kind
            p = emu.ecx
            self.log.append(("init", self.slot_of(p), emu.arg(0), emu.arg(1), emu.arg(2)))
            emu.write(p + PRESENT, b"\1")
            emu.w32(p + KIND, emu.arg(0))
            return 0, 12

        def feet(emu):
            p = emu.ecx
            self.log.append(("feet", self.slot_of(p), s32(emu.arg(0)), s32(emu.arg(1))))
            emu.w32(p + X, emu.arg(0))
            emu.w32(p + Y, emu.arg(1))
            return 0, 8

        def forget(emu):
            assert emu.arg(0) == emu.ecx                      # CPet::Init's own call: the pet, twice
            self.log.append(("forget", self.slot_of(emu.ecx)))
            return 0, 4

        def wait(emu):
            self.log.append(("wait", self.slot_of(emu.ecx), emu.arg(0), emu.arg(1)))
            return 0, 8

        def nearest(emu):                # the collision map's nearest walkable spot: the floor starts at y 600
            assert emu.ecx == COLLISION_MAP and s32(emu.arg(3)) == -1 and emu.arg(4) & 0xFF == 0
            out, x, y = emu.arg(0), s32(emu.arg(1)), s32(emu.arg(2))
            self.log.append(("nearest", x, y))
            emu.write(out, struct.pack("<ii", x, max(y, 600)))
            return out, 0x14

        def cursor(emu):
            emu.write(emu.arg(0), struct.pack("<ii", *self.cursor))
            return emu.arg(0), 4

        def draw(emu):
            assert emu.ecx == MANAGER
            self.draws += 1
            return 0, 0

        def simple(what):
            def fn(emu):
                self.log.append((what, self.slot_of(emu.ecx)))
                return 0, 0
            return fn

        for va, fn in ((PET_RESET, reset), (PET_INIT, init), (SET_FEET, feet), (FORGET_PLANS, forget),
                       (PLAN_TO_WAIT, wait), (NEAREST, nearest), (CURSOR_POS, cursor), (DRAW_PETS, draw),
                       (AGITATE, simple("agitate")), (PET_UPDATE, simple("update")),
                       (PET_SPRITES, simple("sprites")), (GAME_STATE, lambda emu: (self.gs, 0))):
            e.seam(va, fn)

    # ------------------------------------------------------------------ the game
    def status(self):
        st = self.e.dll_export("VF1Pets_Status")
        names = ("magic", "version", "requested", "installed", "held", "pending", "pickups", "drops", "startles",
                 "removed", "replaced")
        return {n: self.e.r32(st + 4 * i) for i, n in enumerate(names)}

    def hook(self, site):
        return site + 5 + s32(self.e.r32(site + 1))

    def give(self, slot, kind):
        self.e.write(pet(slot) + PRESENT, b"\1")
        self.e.w32(pet(slot) + KIND, kind)

    def pets(self):
        return {s: self.e.r32(pet(s) + KIND) for s in range(SLOTS) if self.e.read(pet(s) + PRESENT, 1) != b"\0"}

    def took(self, what):
        return [entry for entry in self.log if entry[0] == what]

    def drop(self, item, answer_yes=True, x=500, y=650):
        """The drop handler from its PetExists call: (asked, the new pet's slot or None)."""
        kind = {61: CAT, 62: DOG, 63: TURTLE}[item]
        asked = self.e.call(self.hook(DROP_ASKS), (0,), ecx=MANAGER, esi=kind) & 0xFF
        if asked and not answer_yes:
            return True, None
        self.e.call(self.hook(DROP_EMPTIES), ecx=MANAGER, esi=kind)
        return bool(asked), s32(self.e.call(SPAWN, (kind, x, y), ecx=MANAGER))

    def offered(self, item):
        from unicorn import UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_EBP, UC_X86_REG_EDI, UC_X86_REG_ESI, UC_X86_REG_ESP
        e = self.e
        for reg, v in ((UC_X86_REG_EBP, 0), (UC_X86_REG_ESI, 0), (UC_X86_REG_EDI, item),
                       (UC_X86_REG_ESP, e.sp_top - 0x200)):
            e.setreg(reg, v)
        hit = []
        h = e.uc.hook_add(UC_HOOK_CODE, lambda uc, a, size, user: hit.append(a), begin=OFFERED, end=OFFERED)
        try:
            e.uc.emu_start(OFFER_CHECK[item], NEXT_ITEM, count=10_000)
        finally:
            e.uc.hook_del(h)
        return bool(hit)

    def offers(self):
        return tuple(item for item in (61, 62, 63) if self.offered(item))

    def press(self, slot, x, y):
        from unicorn.x86_const import UC_X86_REG_EBP
        self.e.setreg(UC_X86_REG_EBP, y)
        self.e.call(self.hook(PRESS), ecx=pet(slot), edi=x)

    def frame(self):
        self.e.call(self.hook(DRAW_CALL), ecx=MANAGER)

    def update_all(self):
        self.e.call(ITERATE, ecx=MANAGER)

    def save(self):
        assert self.e.call(SAVE_STATE, (0,), ecx=MANAGER) & 0xFF == 1
        return self.e.read(self.gs + GS_PETS, SLOTS * 0x30)

    def load(self, records):
        self.e.write(self.gs + GS_PETS, records)
        assert self.e.call(LOAD_STATE, (0,), ecx=MANAGER) & 0xFF == 1

    def export(self, name, *args):
        return s32(self.e.call(self.e.dll_export(name), args))


def world(built, **kw):
    return PetsWorld(built, **kw)


def record(present, kind, scale=1.0, plan=(0, 0, 0)):
    return struct.pack("<B3xIf3I", present, kind, scale, *plan) + b"\0" * (0x30 - 24)


# ------------------------------------------------------------------ install
def test_off_installs_nothing(built):
    w = world(built, setting=0)
    st = w.status()
    assert w.installed == 0 and st["magic"] == 0x50314656 and st["requested"] == 0 and st["installed"] == 0
    for va, before in w.sites.items():
        assert w.e.read(va, 6) == before, hex(va)
    w.give(0, CAT)
    assert w.export("VF1Pets_Remove", 0) == 0 and w.pets() == {0: CAT}    # the cheat does nothing either


def test_on_installs_every_hook(built):
    w = world(built)
    assert w.installed == 1 and w.status()["installed"] == 1 and w.status()["requested"] == 1
    for site, target in _calls():
        assert w.e.read(site, 1) == b"\xE8" and w.hook(site) != target
    for va in OFFER_CHECK.values():
        assert w.e.read(va, 1) == b"\xE9"
        assert w.e.read(va + 5, 1) == w.sites[va][5:6]             # only five bytes written
    assert w.export("VF1Pets_Startup") == 1                          # a second call installs nothing more


def test_a_changed_executable_installs_nothing(built):
    def changed(w):
        w.e.write(0x4495BC, b"\x90")                                 # the turtle check is not the stock game's
    w = world(built, before_startup=changed)
    assert w.installed == 0 and w.status()["requested"] == 1
    for va in (DROP_ASKS, DROP_EMPTIES, PRESS, UPDATE_CALL, DRAW_CALL, 0x449573, 0x449597):
        assert w.e.read(va, 6) == w.sites[va], hex(va)


def test_a_refused_write_puts_back_every_earlier_one(built):
    w = world(built, fail_write=4)
    assert w.installed == 0 and w.status()["installed"] == 0
    for va, before in w.sites.items():
        assert w.e.read(va, 6) == before, hex(va)


# ------------------------------------------------------------------ the save stays the stock game's
def test_the_stock_game_saves_and_loads_three_pets_without_the_patch(built):
    w = world(built, setting=0)
    w.give(0, DOG)
    w.give(1, CAT)
    w.give(2, TURTLE)
    w.e.w32(pet(1) + PLAN_STATE, 7)
    records = w.save()
    assert [records[0x30 * s] for s in range(4)] == [1, 1, 1, 0]
    assert [struct.unpack_from("<I", records, 0x30 * s + 4)[0] for s in range(3)] == [DOG, CAT, TURTLE]
    assert struct.unpack_from("<I", records, 0x30 + 0xC)[0] == 7
    for s in range(3):
        w.e.write(pet(s) + PRESENT, b"\0")
    w.load(records)
    assert w.pets() == {0: DOG, 1: CAT, 2: TURTLE}
    assert len(w.took("reset")) == SLOTS                              # LoadState empties all thirty first
    assert w.e.r32(pet(1) + PLAN_STATE) == 7
    w.update_all()                                                     # and the stock game runs all three
    assert sorted(s for what, s in w.took("update")) == [0, 1, 2]


def test_the_save_code_is_untouched_and_a_three_pet_save_round_trips_with_it(built):
    w = world(built)
    for va in (SAVE_STATE, LOAD_STATE, 0x431100, 0x431140):
        assert w.e.read(va, 16) == bytes(pefile.PE(str(built["exe"])).get_data(va - 0x400000, 16))
    for item in (62, 61, 63):
        assert w.drop(item) == (False, {62: 0, 61: 1, 63: 2}[item])
    records = w.save()
    w.load(bytes(len(records)))                                         # another family, no pets
    assert w.pets() == {}
    w.load(records)
    assert w.pets() == {0: DOG, 1: CAT, 2: TURTLE}


def test_an_old_one_pet_save_loads_as_it_was(built):
    w = world(built)
    w.load(record(1, DOG) + bytes(0x30 * (SLOTS - 1)))
    assert w.pets() == {0: DOG}
    assert w.offers() == (61, 63)                                      # the cat and the turtle can join it
    assert w.export("VF1Pets_List", 0, 0, 0) == 1


# ------------------------------------------------------------------ one of each
def test_the_stock_store_and_drop_keep_one_pet(built):
    w = world(built, setting=0)
    w.give(0, CAT)
    assert w.offers() == (62, 63)
    w.e.write(pet(0) + PRESENT, b"\0")
    w.give(1, CAT)                                                     # only pet 0 is looked at
    assert w.offers() == (61, 62, 63)


def test_the_store_offers_each_pet_the_family_lacks(built):
    w = world(built)
    assert w.offers() == (61, 62, 63)
    w.give(0, DOG)
    assert w.offers() == (61, 63)                                      # the turtle too (the stock bug never bites)
    w.give(4, TURTLE)
    assert w.offers() == (61,)
    w.give(2, CAT)
    assert w.offers() == ()
    w.e.write(pet(0) + PRESENT, b"\0")                                 # pet 0 gone: still checks every pet
    assert w.offers() == (62,)


def test_dropping_a_new_animal_adds_it_and_keeps_the_others(built):
    w = world(built)
    assert w.drop(61) == (False, 0)
    assert w.drop(62) == (False, 1)
    assert w.drop(63) == (False, 2)
    assert w.pets() == {0: CAT, 1: DOG, 2: TURTLE}
    assert w.took("reset") == [] and w.status()["replaced"] == 0


def test_dropping_an_animal_the_family_has_asks_and_replaces_only_it(built):
    w = world(built)
    for item in (61, 62, 63):
        w.drop(item)
    assert w.drop(62, answer_yes=False) == (True, None)                # No: nothing changes
    assert w.pets() == {0: CAT, 1: DOG, 2: TURTLE} and w.took("reset") == []
    assert w.drop(62) == (True, 1)                                     # Yes: the dog's slot, emptied and refilled
    assert w.took("reset") == [("reset", 1)] and w.e.r32(pet(1) + INDEX) == 1
    assert w.pets() == {0: CAT, 1: DOG, 2: TURTLE} and w.status()["replaced"] == 1


# ------------------------------------------------------------------ pick up and move, VF2's way
def test_a_click_without_moving_startles_the_pet_when_let_go(built):
    w = world(built)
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
    w = world(built)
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
    w = world(built)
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
    w = world(built)
    w.give(0, DOG)
    w.button = 1
    w.press(0, 300, 200)
    w.cursor = (300, 260)
    w.frame()
    assert w.status()["held"] == 1
    assert w.export("VF1Pets_Remove", 0) == 1
    assert w.status()["held"] == 0
    w.frame()
    assert w.took("nearest") == [] and w.status()["drops"] == 0


# ------------------------------------------------------------------ the cheat: remove one or all
def test_list_names_each_pet_by_slot_and_kind(built):
    w = world(built)
    w.give(0, CAT)
    w.give(3, TURTLE)
    w.give(5, DOG)
    slots, kinds = w.e.alloc(4 * SLOTS), w.e.alloc(4 * SLOTS)
    assert w.export("VF1Pets_List", slots, kinds, SLOTS) == 3
    assert struct.unpack("<3i", w.e.read(slots, 12)) == (0, 3, 5)
    assert struct.unpack("<3i", w.e.read(kinds, 12)) == (CAT, TURTLE, DOG)
    assert w.export("VF1Pets_List", slots, kinds, 1) == 3              # the count, never past the room given


def test_remove_one_empties_only_that_pet(built):
    w = world(built)
    w.give(0, CAT)
    w.give(1, DOG)
    w.give(2, TURTLE)
    assert w.export("VF1Pets_Remove", 1) == 1
    assert w.pets() == {0: CAT, 2: TURTLE} and w.took("reset") == [("reset", 1)]
    assert w.e.r32(pet(1) + INDEX) == 1 and w.status()["removed"] == 1
    assert w.export("VF1Pets_Remove", 1) == 0                          # nothing there now
    assert w.export("VF1Pets_Remove", 30) == 0 and w.export("VF1Pets_Remove", -1) == 0
    assert w.offers() == (62,)                                         # the store offers the dog again


def test_remove_all_empties_every_pet(built):
    w = world(built)
    for s, k in ((0, CAT), (1, DOG), (2, TURTLE)):
        w.give(s, k)
    assert w.export("VF1Pets_RemoveAll") == 3
    assert w.pets() == {} and w.status()["removed"] == 3
    assert w.export("VF1Pets_RemoveAll") == 0
    assert w.offers() == (61, 62, 63)
