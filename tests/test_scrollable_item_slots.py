"""Scrollable Item Slots (like the Decorate tab) (setting ScrollableItemSlots; native/vf1slots/vf1slots.cpp).

The owner (2026-12-04), word for word: "Add a scrollable items list (the item slots on the left) that acts like the
vf2 decorate tab!!! For both vf1 and 2", "should have the same amount of slots as the decorate tab. Items are
remembered in a dll" and "use dlls and outside files unless necessary!!!".

Every pin of the DLL is proved on the vanilla executable; the shipped DLL is built and run under emulation with the
game's own tray code (AddItem 0x4973E0 and Reset 0x497580 run for real; the drawing, the hint text and the save's
own read and write are stand-ins): the list fills past the eight places, the store's two questions see it, the
wheel and the drag scroll it, and the sidecar beside the save is written, read back, set aside when it describes
another state of the save, and moved aside when damaged. The slot tools carry the file."""
from __future__ import annotations

import json
import re
import struct
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

import pefile  # noqa: E402

from conftest import ROOT  # noqa: E402
from test_family_history import _env, need_toolchain, vanilla_exe  # noqa: E402

CPP = (ROOT / "native" / "vf1slots" / "vf1slots.cpp").read_text(encoding="utf-8")
MANIFEST = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))

TRAY = 0x8958E8
PLACE_HEIGHT, LEFT, TOP, RIGHT, BOTTOM, IN_HAND, DRAGGING, USING = 0x88, 0x8C, 0x90, 0x94, 0x98, 0xA0, 0xA4, 0xA5
FIRST_FREE, IS_SLOT_AVAILABLE, ITEM_IN_TRAY, ADD_ITEM = 0x497330, 0x497350, 0x497130, 0x4973E0
DRAW, MOUSE_DOWN, MOUSE_UP, RESET, UPDATE_HINT = 0x496F80, 0x497680, 0x497740, 0x497580, 0x497360
CURSOR_POS, GAME_WINDOW = 0x4083B0, 0x500668
GS_VTABLE, GS_LOAD, GS_SAVE = 0x4B5E50, 0x424A50, 0x423790
SAVE_DIR = "C:\\Users\\Tester\\Documents\\LDW\\VF1 Slots Test"
DLL_PATH = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1slots.dll"
SIDECAR = SAVE_DIR + "\\Virtual Families 1 Patcher Data\\Item Slots\\Virtual Families{n}.ldw{rest}.dat"
# the save's own place (native/common/save_route.h), once the player's move made Save <S>\Data\Item Slots
OWN_FOLDER = SAVE_DIR + "\\Virtual Families 1 Patcher\\Save {n}\\Data\\Item Slots"
FILE_SIZE = 6252
SDL = 0x6C000000
INVALID = 0xFFFFFFFF


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


# ===================================================================== the pins
def _pins():
    pins = re.findall(r"\{ (k\w+|0x[0-9A-Fa-f]+), (\d+), \"([0-9a-f]+)\" \}", CPP)
    names = dict(re.findall(r"(k\w+) = (0x[0-9A-Fa-f]+)", CPP))
    out = []
    for va, n, hexs in pins:
        address = int(names[va] if va in names else va, 16)
        assert len(hexs) == 2 * int(n)
        out.append((address, bytes.fromhex(hexs)))
    return out


def _calls():
    names = dict(re.findall(r"(k\w+) = (0x[0-9A-Fa-f]+)", CPP))
    found = re.findall(r"\{ (0x[0-9A-Fa-f]+), (k\w+) \}", CPP)
    return [(int(site, 16), int(names[target], 16)) for site, target in found]


def test_every_pin_is_the_vanilla_executables():
    pe = pefile.PE(str(vanilla_exe()))
    pins = _pins()
    assert len(pins) == 11
    for va, want in pins:
        assert pe.get_data(va - 0x400000, len(want)) == want, hex(va)


def test_every_hooked_call_is_the_vanilla_executables():
    pe = pefile.PE(str(vanilla_exe()))
    calls = _calls()
    assert sorted(calls) == sorted([(0x440B24, DRAW), (0x448EDC, DRAW), (0x446341, MOUSE_DOWN),
                                    (0x449F30, MOUSE_DOWN), (0x445A36, MOUSE_UP), (0x449F07, MOUSE_UP),
                                    (0x4241C9, RESET)])
    for site, target in calls:
        call = pe.get_data(site - 0x400000, 5)
        assert call[0] == 0xE8 and site + 5 + struct.unpack("<i", call[1:])[0] == target, hex(site)
    # The theGameState vtable's Load and Save slots (0x4B5E68 / 0x4B5E6C) and its save-path slot.
    rva = GS_VTABLE - 0x400000
    assert pe.get_dword_at_rva(rva + 0x18) == GS_LOAD and pe.get_dword_at_rva(rva + 0x1C) == GS_SAVE


def test_the_capacity_is_the_decorate_tabs():
    assert "static const unsigned kCapacity = 512;" in CPP      # VF2 AddToStorage: cmp [esi+1004h], 200h
    assert "Items are remembered in a" in CPP and "use dlls and outside files unless necessary!!!" in CPP


# ===================================================================== the patcher's side
def test_the_patch_row():
    row = next(s for s in MANIFEST["settings"] if s["id"] == "ScrollableItemSlots")
    assert row["label"] == "Scrollable Item Slots (like the Decorate tab)"
    assert row["default"] is True and row["category"] == "optional"
    assert row["files"] == [{"source": "vf1slots.dll", "target": "Virtual Families 1 Patcher Files/vf1slots.dll"}]
    assert "512" in row["description"] and "original game" in row["description"]
    import vf1_patcher_gui as gui
    assert "ScrollableItemSlots" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS      # on in Owner's Defaults
    assert '"ids": ["ScrollableItemSlots"]' in (ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8")
    import vf1_game_mechanics as gm
    assert gm.PATCH_SETTINGS["ScrollableItemSlots"] == ("Scrollable Item Slots (like the Decorate tab)", True)


def test_vf1fun_loads_it_after_the_outfit_pictures_and_lends_them():
    cpp = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    start = cpp[cpp.index("VF1Fun_Startup() {"):]
    assert start.index("InstallOutfitPictureFix();") < start.index('if (SettingOn(L"ScrollableItemSlots", false))')
    assert start.index("InstallFeatureHooks();") < start.index("LoadSlotsCompanion();")   # its Load/Save wrap ours
    inc = (ROOT / "native" / "vf1fun" / "outfits.inc").read_text(encoding="utf-8")
    assert 'GetProcAddress(slots, "VF1Slots_Startup")' in inc and "link(&SlotsPictureOf, &SlotsSetPicture)" in inc


def test_the_save_folder_and_the_slot_tools_know_the_file(tmp_path):
    import vf1_copy_slot as cs
    import vf1_save as vs
    assert vs.file_owner(r"Virtual Families 1 Patcher Data\Item Slots\Virtual Families3.ldw.dat") == \
        (3, "item slots file (" + vs.slot_of_save_number(3)[1] + ")")
    assert vs.file_owner(r"Virtual Families 1 Patcher Data\Item Slots\Virtual Families3.ldw.earlier-2.dat")[0] == 3
    assert vs.file_owner(r"Virtual Families 1 Patcher Data\Item Slots\Virtual Families3.ldw.unreadable-1.dat")[0] == 3
    assert vs.file_owner(r"Virtual Families 1 Patcher Data\Item Slots\notes.txt") is None
    (tmp_path / "Virtual Families3.ldw").write_bytes(b"save")
    folder = tmp_path / "Virtual Families 1 Patcher Data" / "Item Slots"
    folder.mkdir(parents=True)
    for name in ("Virtual Families3.ldw.dat", "Virtual Families3.ldw.earlier-1.dat",
                 "Virtual Families3.ldw.unreadable-1.dat", "Virtual Families4.ldw.dat", "other.dat"):
        (folder / name).write_bytes(b"x")
    files = {p.as_posix() for p in cs.slot_files(tmp_path, 3)}
    base = "Virtual Families 1 Patcher Data/Item Slots/"
    assert {base + "Virtual Families3.ldw.dat", base + "Virtual Families3.ldw.earlier-1.dat",
            base + "Virtual Families3.ldw.unreadable-1.dat"} <= files
    assert base + "Virtual Families4.ldw.dat" not in files and base + "other.dat" not in files
    assert cs._renumber("Virtual Families3.ldw.earlier-1.dat", 3, 5) == "Virtual Families5.ldw.earlier-1.dat"


# ===================================================================== the DLL under emulation
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("slots_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_slots.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"exe": exe, "dll": out / "vf1slots.dll"}


class SlotsWorld:
    """The vanilla executable and vf1slots.dll in one emulated process."""

    def __init__(self, built, setting=1, sdl=True):
        from history_scenarios import FileSystem
        from kids_emu import Emu
        self.e = e = Emu(built["exe"], built["dll"], 0)
        self.fs = FileSystem()
        self.fs.bind(e)
        self.fs.mkdirs(SAVE_DIR)
        self.setting = setting
        self.cursor = (20, 100)
        self.button = 1
        self.watch = None
        self.saves = {}                       # slot -> the eight places the stock save holds (64 bytes)
        self.draws = self.downs = self.ups = 0
        self.state = e.alloc(16)
        e.w32(self.state, GS_VTABLE)
        self.window = e.alloc(16)
        e.w32(GAME_WINDOW, self.window)
        for at, v in ((PLACE_HEIGHT, 60), (LEFT, -3 & 0xFFFFFFFF), (TOP, 28), (RIGHT, 57), (BOTTOM, 508),
                      (IN_HAND, INVALID)):
            e.w32(TRAY + at, v)
        self.code_before = e.read(FIRST_FREE, 0x30)
        self._win32(sdl)
        self._seams()
        self.installed = s32(e.call(e.dll_export("VF1Slots_Startup"), ()))

    def _win32(self, sdl):
        e = self.e

        def module_name(emu):
            text = (DLL_PATH + "\0").encode("utf-16-le")
            emu.write(emu.arg(1), text)
            return len(DLL_PATH), 12

        def profile_int(emu):
            assert emu.wstr(emu.arg(0)) == "Patches" and emu.wstr(emu.arg(1)) == "ScrollableItemSlots"
            assert emu.wstr(emu.arg(3)).endswith("Virtual Families 1 Patcher Files\\settings.ini")
            return (emu.arg(2) if self.setting is None else self.setting), 16

        def protect(emu):
            emu.w32(emu.arg(3), 0x20)
            return 1, 16

        def add_watch(emu):
            self.watch = emu.arg(0)
            return 0, 0

        e.imports.update({"GetModuleFileNameW": module_name, "GetPrivateProfileIntW": profile_int,
                          "VirtualProtect": protect, "FlushInstructionCache": lambda emu: (1, 12),
                          "GetCurrentProcess": lambda emu: (INVALID, 0),
                          # the left button, from Windows (never SDL: only vf1fsmouse.dll asks SDL for the mouse)
                          "GetSystemMetrics": lambda emu: (0, 4),
                          "GetAsyncKeyState": lambda emu: (0x8000 if self.button & 1 else 0, 4)})
        e.sdl_module = SDL if sdl else 0
        e.dyn_procs.update({"SDL_AddEventWatch": add_watch})

    def _seams(self):
        e = self.e

        def path(emu):
            p = e.alloc(260)
            e.write(p, f"{SAVE_DIR}\\Virtual Families{emu.arg(0)}.ldw\0".encode("latin-1"))
            return p, 4

        def load(emu):
            slot = emu.arg(0)
            if slot not in self.saves:
                return 0, 4
            e.write(TRAY, self.saves[slot])
            return 1, 4

        def save(emu):
            self.saves[emu.arg(0)] = e.read(TRAY, 64)
            return 1, 4

        def cursor(emu):
            e.write(emu.arg(0), struct.pack("<ii", *self.cursor))
            return emu.arg(0), 4

        def count(name):
            def fn(emu):
                setattr(self, name, getattr(self, name) + 1)
                return 0, (0 if name == "draws" else 8)
            return fn

        e.seam(e.r32(GS_VTABLE + 0xC), path)
        e.seam(GS_LOAD, load)
        e.seam(GS_SAVE, save)
        e.seam(CURSOR_POS, cursor)
        e.seam(UPDATE_HINT, lambda emu: (0, 4))
        e.seam(DRAW, count("draws"))
        e.seam(MOUSE_DOWN, count("downs"))
        e.seam(MOUSE_UP, count("ups"))

    # ------------------------------------------------------------------ the game
    def status(self):
        st = self.e.dll_export("VF1Slots_Status")
        names = ("magic", "version", "requested", "installed", "offset", "window", "hidden", "lastLoad",
                 "lastSave", "scrolls")
        return {n: self.e.r32(st + 4 * i) for i, n in enumerate(names)}

    def hook(self, site):
        return site + 5 + s32(self.e.r32(site + 1))

    def tray(self):
        return [struct.unpack_from("<ii", self.e.read(TRAY + 8 * k, 8)) for k in range(8)]

    def new_family(self):
        self.e.call(self.hook(0x4241C9), ecx=TRAY)

    def add(self, item, uses=1):
        return self.e.call(ADD_ITEM, (item, uses), ecx=TRAY) & 0xFF

    def available(self):
        return self.e.call(IS_SLOT_AVAILABLE, ecx=TRAY) & 0xFF

    def has(self, item):
        return self.e.call(ITEM_IN_TRAY, (item,), ecx=TRAY) & 0xFF

    def frame(self):
        self.e.call(self.hook(0x440B24), ecx=TRAY)

    def wheel(self, notches):
        event = self.e.alloc(32)
        self.e.write(event, struct.pack("<8i", 0x403, 0, 1, 0, 0, notches, 0, 0))
        self.e.call(self.watch, (0, event))

    def press(self, x, y):
        self.e.call(self.hook(0x446341), (x, y), ecx=TRAY)

    def release(self, x, y):
        self.e.call(self.hook(0x445A36), (x, y), ecx=TRAY)

    def save_game(self, slot=1):
        return self.e.call(self.e.r32(GS_VTABLE + 0x1C), (slot,), ecx=self.state) & 0xFF

    def load_game(self, slot=1):
        return self.e.call(self.e.r32(GS_VTABLE + 0x18), (slot,), ecx=self.state) & 0xFF

    def sidecar(self, slot=1, rest=""):
        return self.fs.read(SIDECAR.format(n=slot, rest=rest))

    def route_seams(self):
        """The per-save router's link and log questions (tests/route_seams.py), bound after every other import."""
        from route_seams import over_history_files
        return over_history_files(self.e, self.fs, DLL_PATH)


def world(built, **kw):
    return SlotsWorld(built, **kw)


def test_off_installs_nothing(built):
    w = world(built, setting=0)
    assert w.installed == 0 and w.status()["requested"] == 0 and w.status()["installed"] == 0
    assert w.e.read(FIRST_FREE, 0x30) == w.code_before
    assert w.e.r32(GS_VTABLE + 0x18) == GS_LOAD and w.hook(0x440B24) == DRAW
    assert w.watch is None


def test_on_installs_every_hook(built):
    w = world(built)
    st = w.status()
    assert w.installed == 1 and st["magic"] == 0x53314656 and st["installed"] == 1
    for va in (FIRST_FREE, IS_SLOT_AVAILABLE, ITEM_IN_TRAY):
        assert w.e.read(va, 1) == b"\xE9"
    for site, target in _calls():
        assert w.hook(site) != target
    assert w.e.r32(GS_VTABLE + 0x18) != GS_LOAD and w.e.r32(GS_VTABLE + 0x1C) != GS_SAVE
    assert w.watch                                   # the wheel, through SDL's own event watch


def test_a_new_family_keeps_the_games_own_eight_places(built):
    w = world(built)
    w.new_family()
    assert w.tray()[:3] == [(2, -1), (1, -1), (4, 1)]
    st = w.status()
    assert st["window"] == 6 and st["offset"] == 0 and st["hidden"] == 0


def test_the_list_fills_past_the_eight_places_and_scrolls_to_each_new_item(built):
    w = world(built)
    w.new_family()
    items = list(range(20, 40))                         # twenty things bought, the Ball (4) already there
    for item in items:
        assert w.available() == 1
        assert w.add(item) == 1
        assert item in [p[0] for p in w.tray()]         # the new item shows
    st = w.status()
    assert st["hidden"] == 21 - 6 and st["scrolls"] >= 15
    assert w.tray()[0] == (2, -1) and w.tray()[1] == (1, -1)       # the gloves never move
    for item in [4, *items]:
        assert w.has(item) == 1                         # the store's "already in the tray" sees the whole list
    assert w.has(0x30) == 0


def test_the_list_holds_512_and_then_the_tray_is_full(built):
    w = world(built)
    w.new_family()
    for n in range(511):                                # 512 with the Ball
        assert w.add(20 + n % 40) == 1, n
    assert w.status()["hidden"] == 512 - 6
    assert w.available() == 0
    assert w.add(25) == 0                               # the game's own refusal, as with eight full places


def test_nothing_scrolls_while_an_item_is_in_the_hand(built):
    w = world(built)
    w.new_family()
    for item in range(20, 26):
        w.add(item)
    assert w.available() == 1
    before = w.status()["offset"]
    assert before == 1                                  # the seventh thing scrolled the window one place
    w.e.w32(TRAY + IN_HAND, 3)
    assert w.available() == 0 and w.add(30) == 0
    w.cursor = (20, 200)
    w.wheel(1)
    w.frame()
    assert w.status()["offset"] == before
    w.e.w32(TRAY + IN_HAND, INVALID)
    assert w.add(30) == 1


def test_the_wheel_over_the_tray_scrolls_one_place_per_notch(built):
    w = world(built)
    w.new_family()
    for item in range(20, 30):
        w.add(item)
    end = w.status()["offset"]
    assert end > 0
    w.cursor = (20, 200)
    w.wheel(1)                                          # away from you: the earlier places
    w.frame()
    assert w.status()["offset"] == end - 1 and w.draws == 1
    w.wheel(5)
    w.frame()
    assert w.status()["offset"] == 0
    w.cursor = (300, 200)                               # not over the tray: nothing
    w.wheel(-2)
    w.frame()
    assert w.status()["offset"] == 0
    w.cursor = (20, 200)
    w.wheel(-50)                                        # never past one empty place after the last item
    w.frame()
    st = w.status()
    assert st["offset"] == 11 - 6 + 1 and [p[0] for p in w.tray()].count(0) == 1


def test_dragging_on_an_empty_place_scrolls_and_a_click_on_an_item_is_the_games(built):
    w = world(built)
    w.new_family()
    for item in range(20, 30):
        w.add(item)
    w.cursor = (20, 200)
    w.wheel(-50)
    w.frame()
    end = w.status()["offset"]
    empty = [p[0] for p in w.tray()].index(0)
    y = 28 + empty * 60 + 30
    w.press(20, y)
    assert w.downs == 1                                 # the game's own press still runs
    w.cursor = (20, y + 60)                             # dragged down one place: the earlier places
    w.frame()
    assert w.status()["offset"] == end - 1
    w.cursor = (20, y + 190)
    w.frame()
    assert w.status()["offset"] == end - 3
    w.release(20, y + 190)
    assert w.ups == 1
    w.cursor = (20, y - 400)                            # released: the mouse moving does nothing
    w.frame()
    assert w.status()["offset"] == end - 3
    w.cursor = (20, 28 + 2 * 60 + 30)
    w.press(20, 28 + 2 * 60 + 30)                       # on an item: no drag
    w.cursor = (20, 400)
    w.frame()
    assert w.status()["offset"] == end - 3


def test_the_list_is_kept_beside_the_save_and_the_save_stays_the_games(built):
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    shown = w.tray()
    assert w.save_game(1) == 1
    assert w.status()["lastSave"] == 1
    data = w.sidecar(1)
    assert data is not None and len(data) == FILE_SIZE and data[:8] == b"VF1SLOTS" and data[12:19] == b"VF1V101"
    assert w.saves[1] == w.e.read(TRAY, 64)             # the save holds the eight places shown, nothing more
    hidden = w.status()["hidden"]
    w.new_family()                                      # the game starts over, then loads the family again
    assert w.status()["hidden"] == 0
    assert w.load_game(1) == 1
    st = w.status()
    assert st["lastLoad"] == 1 and st["hidden"] == hidden and w.tray() == shown
    for item in range(20, 34):
        assert w.has(item) == 1


def test_nothing_is_written_when_nothing_is_outside_the_eight(built):
    w = world(built)
    w.new_family()
    w.add(20)
    assert w.save_game(2) == 1
    assert w.status()["lastSave"] == 2 and w.sidecar(2) is None


def test_a_save_changed_in_the_original_game_sets_the_file_aside(built):
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    first = w.sidecar(1)
    # Played in the unpatched game: the tray changed, the file did not.
    w.saves[1] = struct.pack("<16i", 2, -1, 1, -1, 4, 1, 50, 1, 0, 0, 0, 0, 0, 0, 0, 0)
    w.new_family()
    w.load_game(1)
    st = w.status()
    assert st["lastLoad"] == 3 and st["hidden"] == 0 and w.has(25) == 0
    assert w.sidecar(1) == first                        # kept as it is until the next save
    w.add(51)
    w.save_game(1)
    assert w.status()["lastSave"] == 2                  # nothing outside the eight: no new file ...
    # ... and the earlier one is set aside, never deleted: left in place it could match a later save of the same
    # eight places and bring the other list back (Codex, PR #144)
    assert w.sidecar(1) is None and w.sidecar(1, ".earlier-1") == first
    for item in range(60, 66):
        w.add(item)
    w.save_game(1)
    assert w.status()["lastSave"] == 1
    assert w.sidecar(1, ".earlier-1") == first and w.sidecar(1) not in (None, first)


def test_a_start_over_sets_the_earlier_familys_file_aside_without_hidden_items(built):
    """Codex (PR #144): a new family in an occupied slot with nothing beyond the eight places still moves the earlier
    family's file aside, so a later save of the same eight places can never bring that family's list back."""
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    first = w.sidecar(1)
    w.new_family()                                      # start over in the same slot
    w.save_game(1)
    assert w.status()["lastSave"] == 2
    assert w.sidecar(1) is None and w.sidecar(1, ".earlier-1") == first
    w.new_family()
    w.load_game(1)
    assert w.status()["hidden"] == 0 and w.has(25) == 0


def test_an_earlier_familys_file_that_cannot_be_set_aside_is_logged_and_kept(built):
    """Another program holds the earlier family's file open (it can be read, not renamed): the start over's set-aside
    fails, vf1slots.log names the file, Windows' error and its words, and says it was kept where it is (once); the file
    is left byte for byte, nothing is made beside it, and no list is written over it."""
    from route_seams import earlier_aside_line, held_open
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    first = w.sidecar(1)
    path = SIDECAR.format(n=1, rest="")
    seams = w.route_seams()
    refused = held_open(seams, path)
    w.new_family()                                      # start over in the same slot
    for item in range(40, 50):
        w.add(item)
    w.save_game(1)
    assert w.status()["lastSave"] == 4
    assert [to for _from, to in refused] == [SIDECAR.format(n=1, rest=".earlier-1")]
    assert seams.notes.count(earlier_aside_line(path, 32)) == 1
    assert w.sidecar(1) == first and w.sidecar(1, ".earlier-1") is None


def test_after_the_move_the_list_is_kept_in_the_saves_own_folder(built):
    w = world(built)
    folder = OWN_FOLDER.format(n=1)
    w.fs.mkdirs(folder)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    shown = w.tray()
    assert w.save_game(1) == 1 and w.status()["lastSave"] == 1
    data = w.fs.read(folder + "\\Virtual Families1.ldw.dat")
    assert data is not None and data[:8] == b"VF1SLOTS" and w.sidecar(1) is None
    assert not any("patcher data" in d for d in w.fs.dirs)
    w.new_family()
    assert w.load_game(1) == 1 and w.status()["lastLoad"] == 1 and w.tray() == shown and w.has(30) == 1


def test_an_earlier_familys_file_is_set_aside_in_the_older_layout_after_the_move(built):
    """An earlier family's ".earlier-<k>.dat" never moves (docs/per-save-folders.md section 3): a start over sets the
    file aside in the older layout's folder (made for it), out of the save's own folder that a wipe empties."""
    w = world(built)
    folder = OWN_FOLDER.format(n=1)
    w.fs.mkdirs(folder)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    first = w.fs.read(folder + "\\Virtual Families1.ldw.dat")
    w.new_family()                                      # start over in the same slot
    w.save_game(1)
    assert w.status()["lastSave"] == 2
    assert w.sidecar(1, ".earlier-1") == first
    assert w.fs.under(folder) == []


def test_a_start_over_sets_aside_the_file_in_both_layouts(built):
    """Codex (PR #319): both layouts hold an Item Slots file (save_route.h rule 5) and the new family has nothing beyond
    the eight places: each copy is set aside (routed again after each), so the next load routes to neither and never
    brings the earlier family's hidden items back."""
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    first = w.sidecar(1)
    folder = OWN_FOLDER.format(n=1)
    w.fs.mkdirs(folder)
    own = folder + "\\Virtual Families1.ldw.dat"
    w.fs.write(own, first)                              # the same list in the save's own place too, written last
    w.new_family()                                      # start over in the same slot
    w.save_game(1)
    assert w.status()["lastSave"] == 2
    assert w.sidecar(1) is None and w.fs.read(own) is None
    assert w.sidecar(1, ".earlier-1") == first and w.sidecar(1, ".earlier-2") == first, "both moved aside, never deleted"
    w.new_family()
    w.load_game(1)
    assert w.status()["hidden"] == 0 and w.has(25) == 0


def test_a_link_at_the_saves_own_folder_keeps_the_older_place(built):
    w = world(built)
    folder = OWN_FOLDER.format(n=1)
    w.fs.mkdirs(folder)
    seams = w.route_seams()
    link = SAVE_DIR + "\\Virtual Families 1 Patcher\\Save 1"
    seams.link(link)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    assert w.save_game(1) == 1 and w.status()["lastSave"] == 1
    assert w.sidecar(1) is not None and w.fs.under(folder) == []
    from route_seams import link_line
    assert seams.notes == [link_line(link, SIDECAR.format(n=1, rest=""))]


def test_a_helper_file_that_is_a_link_is_never_written_through(built):
    """The list's ".tmp" in the save's own Item Slots folder is a junction (vf1_route_helper): the list is still
    written in the save's own place, its temporary file in the older place, never opened through the link, and
    logged in the Python writer's words."""
    from route_seams import helper_line, helper_link
    w = world(built)
    folder = OWN_FOLDER.format(n=1)
    w.fs.mkdirs(folder)
    seams = w.route_seams()
    own_file = folder + "\\Virtual Families1.ldw.dat"
    own_tmp, created = helper_link(seams, w.fs.mkdirs, own_file)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    assert w.save_game(1) == 1 and w.status()["lastSave"] == 1
    older = SIDECAR.format(n=1, rest="")
    assert w.fs.read(own_file) is not None and w.fs.read(older) is None
    assert w.fs.key(own_tmp) not in {w.fs.key(p) for p in created} and w.fs.read(older + ".tmp") is None
    assert seams.notes == [helper_line(own_tmp, older)]


def test_a_damaged_file_is_moved_aside(built):
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    damaged = bytearray(w.sidecar(1))
    damaged[200] ^= 0xFF
    w.fs.write(SIDECAR.format(n=1, rest=""), bytes(damaged))
    w.new_family()
    w.load_game(1)
    assert w.status()["lastLoad"] == 4 and w.status()["hidden"] == 0
    assert w.sidecar(1) is None and w.sidecar(1, ".unreadable-1") == bytes(damaged)


def test_a_damaged_file_that_cannot_be_moved_aside_is_logged_and_kept(built):
    """Another program holds the damaged file open (it can be read, not renamed): the set-aside fails, vf1slots.log
    names the file, Windows' error and its words, and says it was kept where it is; the file is left byte for byte and
    the next save does not replace it."""
    from route_seams import aside_line, held_open
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    damaged = bytearray(w.sidecar(1))
    damaged[200] ^= 0xFF
    path = SIDECAR.format(n=1, rest="")
    w.fs.write(path, bytes(damaged))
    seams = w.route_seams()
    refused = held_open(seams, path)
    w.new_family()
    w.load_game(1)
    assert w.status()["lastLoad"] == 5
    assert [to for _from, to in refused] == [SIDECAR.format(n=1, rest=".unreadable-1")]
    assert seams.notes.count(aside_line(path, 32)) == 1
    assert w.sidecar(1) == bytes(damaged) and w.sidecar(1, ".unreadable-1") is None
    w.save_game(1)
    assert w.status()["lastSave"] == 4 and w.sidecar(1) == bytes(damaged)


def test_a_file_another_program_holds_is_never_replaced(built):
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    w.fs.locked.add(w.fs.key(SIDECAR.format(n=1, rest="")))
    w.new_family()
    w.load_game(1)
    assert w.status()["lastLoad"] == 5
    for item in range(40, 50):
        w.add(item)
    w.save_game(1)
    assert w.status()["lastSave"] == 4


def test_a_start_over_after_an_unreadable_file_writes_a_new_one(built):
    """Review (PR #144): a file that could not be read at load marks its slot shut; a start over is another family,
    so its first save sets the old file aside (.earlier-<k>, never deleted) and writes its own list, or the items
    beyond the eight would be lost at quit."""
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    first = w.sidecar(1)
    key = w.fs.key(SIDECAR.format(n=1, rest=""))
    w.fs.locked.add(key)
    w.new_family()
    w.load_game(1)
    assert w.status()["lastLoad"] == 5                  # there, but another program held it
    w.fs.locked.discard(key)                            # that program let it go
    w.new_family()                                      # start over in the same slot
    for item in range(40, 52):
        w.add(item)
    w.save_game(1)
    assert w.status()["lastSave"] == 1
    assert w.sidecar(1, ".earlier-1") == first
    assert w.sidecar(1) not in (None, first)
    w.new_family()
    w.load_game(1)
    assert w.status()["lastLoad"] == 1 and w.has(45) == 1


def test_a_start_over_never_replaces_a_file_still_held(built):
    w = world(built)
    w.new_family()
    for item in range(20, 34):
        w.add(item)
    w.save_game(1)
    first = w.sidecar(1)
    w.fs.locked.add(w.fs.key(SIDECAR.format(n=1, rest="")))
    seams = w.route_seams()                             # vf1slots.log: the set-aside that fails is logged
    w.new_family()
    w.load_game(1)
    w.new_family()                                      # start over while the file is still held
    for item in range(40, 52):
        w.add(item)
    w.save_game(1)
    assert w.status()["lastSave"] == 4
    assert w.sidecar(1, ".earlier-1") is None
    held = f"The earlier family's file {SIDECAR.format(n=1, rest='')} could not be set aside (Windows error "
    lines = [line for line in seams.notes if line.startswith(held)]
    assert len(lines) == 1 and lines[0].endswith("), so it was kept where it is.\r\n")
    w.fs.locked.clear()
    assert w.sidecar(1) == first


def test_a_deep_save_folder_keeps_the_list(built, monkeypatch):
    """A save folder so deep (about 205 characters) that the game's save path stays under MAX_PATH but the Item Slots
    file, its temporary file and its set-aside names are past it (260), in the older layout and in the save's own
    folder: each is written, read back and set aside (".unreadable-<k>", ".earlier-<k>", both layouts) by its long
    form (native/common/long_path.h), exactly as in a short folder (the very tests above, run in the deep folder).
    Before it the ANSI calls failed there (ERROR_FILENAME_EXCED_RANGE): the items past the eight places were never
    kept and were lost at the next load."""
    import sys
    from kids_emu import deep_folder
    me = sys.modules[__name__]
    deep = deep_folder(SAVE_DIR)
    monkeypatch.setattr(me, "SAVE_DIR", deep)
    monkeypatch.setattr(me, "SIDECAR", deep + "\\Virtual Families 1 Patcher Data\\Item Slots\\Virtual Families{n}.ldw"
                                              "{rest}.dat")
    monkeypatch.setattr(me, "OWN_FOLDER", deep + "\\Virtual Families 1 Patcher\\Save {n}\\Data\\Item Slots")
    made = []

    def deep_world(built, **kw):
        w = SlotsWorld(built, **kw)
        made.append(w)
        return w
    monkeypatch.setattr(me, "world", deep_world)
    for test in (test_the_list_is_kept_beside_the_save_and_the_save_stays_the_games, test_a_damaged_file_is_moved_aside,
                 test_a_start_over_sets_the_earlier_familys_file_aside_without_hidden_items):
        # (the save's own place past MAX_PATH is never routed to, so the own-folder tests have no deep twin:
        # save_route.h rule 1 keeps the older place, as the Python router does)
        made.clear()
        test(built)
        assert len(made) == 1, test.__name__
        w = made[0]
        assert len(deep + "\\Virtual Families1.ldw") < 260 < len(SIDECAR.format(n=1, rest="")), test.__name__
        assert not w.e.too_long, (test.__name__, w.e.too_long)   # no ANSI call was ever given a path past its limit
        moved = [c for c in w.e.long_calls if c[0] == "MoveFileExW"]
        assert moved and all(len(c[1]) >= 248 for c in moved), (test.__name__, moved)


def test_without_sdl_the_drag_still_works(built):
    w = world(built, sdl=False)
    assert w.installed == 1 and w.watch is None


def test_every_entry_keeps_ecx_and_edx_as_the_games_callers_expect(built):
    # AddItem (0x4973E0) uses ecx right after GetAvailableSlot returns: the stock function never writes it.
    from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_EDX
    w = world(built)
    w.new_family()
    for item in range(20, 30):
        w.add(item)
    for va, args in ((FIRST_FREE, ()), (IS_SLOT_AVAILABLE, ()), (ITEM_IN_TRAY, (25,))):
        w.e.call(va, args, ecx=TRAY, edx=0x12345678)
        assert w.e.reg(UC_X86_REG_ECX) == TRAY and w.e.reg(UC_X86_REG_EDX) == 0x12345678, hex(va)
    for site, args in ((0x440B24, ()), (0x446341, (20, 100)), (0x445A36, (20, 100)), (0x4241C9, ())):
        w.e.call(w.hook(site), args, ecx=TRAY, edx=0x12345678)
        assert w.e.reg(UC_X86_REG_ECX) == TRAY and w.e.reg(UC_X86_REG_EDX) == 0x12345678, hex(site)


def test_each_outfit_keeps_its_picture_through_the_list(built):
    # vf1fun.dll's outfits.inc lends its two functions (VF1Slots_LinkOutfits); here they are stand-ins over a dict.
    w = world(built)
    e = w.e
    pictures = {}                                       # tray place -> picture, as outfits.inc keeps them

    def picture_of(emu):
        place = s32(emu.arg(0))
        return pictures.get(place, -1) & 0xFFFFFFFF, 0

    def set_picture(emu):
        pictures[s32(emu.arg(0))] = s32(emu.arg(1))
        return 0, 0
    of, put = e.fake_code(b"\xC3"), e.fake_code(b"\xC3")
    e.seam_live(of, picture_of)
    e.seam_live(put, set_picture)
    e.call(e.dll_export("VF1Slots_LinkOutfits"), (of, put))
    w.new_family()
    w.add(0x40)                                         # a Male Outfit, bought with picture 7
    place = [p[0] for p in w.tray()].index(0x40)
    pictures[place] = 7
    for item in range(20, 40):
        w.add(item)                                     # it scrolls out of sight
    assert 0x40 not in [p[0] for p in w.tray()] and w.has(0x12) == 1
    w.cursor = (20, 200)
    w.wheel(50)
    w.frame()                                           # and back
    place = [p[0] for p in w.tray()].index(0x40)
    assert pictures[place] == 7
    w.wheel(-50)
    w.frame()                                           # out of sight again when the game is saved
    assert 0x40 not in [p[0] for p in w.tray()]
    w.save_game(1)
    w.new_family()
    pictures.clear()
    w.load_game(1)
    assert w.status()["lastLoad"] == 1
    w.wheel(50)
    w.frame()                                           # its picture came back from the Item Slots file
    assert pictures[[p[0] for p in w.tray()].index(0x40)] == 7
