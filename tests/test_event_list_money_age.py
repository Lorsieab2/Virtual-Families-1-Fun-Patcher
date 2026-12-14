"""Three fixes from the 2026-12-03 live test of v1.12 PREVIEW, proved by running the vanilla game's own code (and
vf1fun.dll's) in unicorn (tests/kids_emu.py), before and after:

* THE GAME'S EVENT LIST IS BUILT LAZILY. CIslandEvents::Get (0x41B170) runs the constructor 0x419EE0, which allocates
  the 71 Random Events and fills mEventList (0x502090), only on its first call, and keeps the object at 0x502040.
  Nothing calls it before the first Random Event is drawn, so in a fresh session the list was all zeros: Pick an Event
  listed only the 38 More Events, and the Content Filters and Every Random Event Can Happen were not applied to the
  first draw. vf1fun.dll now calls the game's own Get first (events.inc IslandEventListReady).
* "SET MONEY" WAS INEXACT AT A LARGE BALANCE. Money is a float (CMoney +0 at 0x50C60C); the Set button did
  MoneyAdjust(target - money), and at $4,000,000,000 the difference itself is rounded (a float's step there is 256):
  "Set money to 123456" gave $123,392. It now writes the amount with the game's own CMoney::Set (0x422640).
* WITH CLAMP MAX MONEY AND FOOD INSTALLED, A TYPED AMOUNT ABOVE THE MAXIMUM IS SET TO THE MAXIMUM and says so (the
  owner, 2026-12-04); without it, it is refused as before. Custom Events' money and food never pass the maximum or
  wrap with it.
* "SET AGE TO 18" ASKS, naming the person and the change (the owner, 2026-12-03).

A small harness DLL that includes native/vf1fun/vf1fun.cpp (native/build.bat's settings) exports the pieces; the
vanilla exe (VF1_VANILLA_DIR) and that DLL share one unicorn address space. The source checks run everywhere; the
rest needs the vanilla game and the MSVC toolchain, and skips without them."""
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
CPP = SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
EVENTS = (ROOT / "native" / "vf1fun" / "events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
CUSTOM = (ROOT / "native" / "vf1fun" / "custom_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

EVENT_LIST, EVENTS_INSTANCE, EVENTS_GET, OPERATOR_NEW = 0x502090, 0x502040, 0x41B170, 0x497B14
MONEY, MONEY_ADJUST, MONEY_SET = 0x50C60C, 0x422740, 0x422640
VILLAGERS, STRIDE = 0x5B8898 + 0x14640, 0x145FC
LB_ADDSTRING, LB_SETCURSEL, LB_GETCURSEL, LB_GETITEMDATA, LB_SETITEMDATA = 0x180, 0x186, 0x188, 0x199, 0x19A
WM_INITDIALOG, IDYES, IDNO = 0x110, 6, 7

HARNESS = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) int __cdecl T_Ready() { return IslandEventListReady(); }
extern "C" __declspec(dllexport) int __cdecl T_Filters(unsigned bits) {
    gContentFilters = bits; ApplyStockContentFilters(); return gStockFiltersApplied; }
extern "C" __declspec(dllexport) unsigned __cdecl T_Filtered(int i) { return (unsigned)gFilteredEvents[i]; }
extern "C" __declspec(dllexport) int __cdecl T_Every() {
    gEveryEventOn = true; ApplyEveryEventCanHappen(); return gEveryEventDone; }
extern "C" __declspec(dllexport) unsigned __cdecl T_SpamVtable() { return (unsigned)gSpamFunnyVtable; }
extern "C" __declspec(dllexport) int __cdecl T_EveryApplied() { return gEveryEventApplied; }
extern "C" __declspec(dllexport) int __cdecl T_Need4() { return PickNeedOf(4).kind; }
extern "C" __declspec(dllexport) int __cdecl T_PnUnsafe() { return PN_UNSAFE; }
extern "C" __declspec(dllexport) int __cdecl T_PnOverride() { return PN_OVERRIDE; }
extern "C" __declspec(dllexport) void __cdecl T_PickInit() { PickEventProc((HWND)0x77, WM_INITDIALOG, 0, 0); }
extern "C" __declspec(dllexport) void __cdecl T_Cheat(int id) { CheatsProc((HWND)0x77, WM_COMMAND, id, 0); }
extern "C" __declspec(dllexport) int __cdecl T_IdSet() { return ID_SET; }
extern "C" __declspec(dllexport) int __cdecl T_IdMax() { return ID_ADDMAX; }
extern "C" __declspec(dllexport) int __cdecl T_IdZero() { return ID_MONEY0; }
extern "C" __declspec(dllexport) void __cdecl T_Villager(int id) { VillagerCheatsProc((HWND)0x77, WM_COMMAND, id, 0); }
extern "C" __declspec(dllexport) int __cdecl T_IdAge18() { return ID_VC_AGE18; }
extern "C" __declspec(dllexport) void __cdecl T_Clamp(int on) { gClampResources = on != 0; }
extern "C" __declspec(dllexport) int __cdecl T_IdFoodSet() { return ID_FOOD_SET; }
extern "C" __declspec(dllexport) void __cdecl T_Ce(int code, int amount) {
    gCeSeed = 1; CeEffect x = { code, amount, amount, 0 }; CeApply(x, -1); }
'''


def f32(v):
    return struct.unpack("<f", struct.pack("<f", v))[0]


# ===================================================================== always
def test_every_reader_of_the_event_list_builds_it_first():
    ready = re.search(r"static bool IslandEventListReady\(\) \{(.*?)\n\}", EVENTS, re.S).group(1)
    assert "IslandEventsGet();" in ready and "*IslandEventsInstance != 0" in ready
    assert "(void *const *)0x502040" in EVENTS
    init = EVENTS.split("case WM_INITDIALOG: {", 1)[1].split("for (int i = 1; i <= kIslandEventCount", 1)[0]
    assert "IslandEventListReady();" in init                                  # Pick an Event's list
    every = EVENTS.split("static void ApplyEveryEventCanHappen() {", 1)[1].split("\n}\n", 1)[0]
    assert every.index("IslandEventListReady()") < every.index("IslandEventList[SpamFunnyIndex]")
    filters = CUSTOM.split("static void ApplyStockContentFilters() {", 1)[1].split("\n}\n", 1)[0]
    assert filters.index("IslandEventListReady()") < filters.index("IslandEventList[i]")
    fire = EVENTS.split("static void FirePickedEvent(", 1)[1].split("\n}\n", 1)[0]
    assert fire.index("IslandEventListReady()") < fire.index("IslandEventList[index]")


def test_the_wrong_comment_is_gone():
    assert "CRT initializer 0x419EE0" not in CUSTOM and "before theGame::Init" not in CUSTOM
    assert "builds at start" not in EVENTS


def test_set_money_writes_the_amount_with_the_games_own_set():
    assert "static const MoneySetFn MoneySet = (MoneySetFn)0x422640;" in CPP
    body = CPP.split("static INT_PTR CALLBACK CheatsProc(", 1)[1].split("static Template &CheatsTemplate()", 1)[0]
    assert "- CurrentMoney()" not in body                                    # never a difference at a large balance
    assert "SetMoneyTo(target);" in body and "SetMoneyTo(id == ID_ADDMAX ? kMaxMoney : 0.f);" in body
    assert "double target = _wtof(s);" in body


def test_set_age_to_18_asks_with_the_name_and_the_change():
    assert 'TR(L"Set %.40ls\'s age to 18? This changes their age from %d to 18.")' in CPP


# ===================================================================== the vanilla exe
def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


def test_vanilla_builds_the_list_only_in_get_and_set_is_a_plain_store():
    pefile = pytest.importorskip("pefile")
    img = pefile.PE(str(_vanilla_exe())).get_memory_mapped_image()
    at = lambda va, n: bytes(img[va - 0x400000:va - 0x400000 + n])  # noqa: E731
    # Get: if (!instance) instance = new (8) CIslandEvents  (the constructor 0x419EE0)
    assert at(0x41B191, 7) == bytes.fromhex("a14020500085c0")
    assert at(0x41B1B6, 5) == b"\xE8" + struct.pack("<i", 0x419EE0 - 0x41B1BB)
    assert at(0x41B1BB, 5) == bytes.fromhex("a340205000")
    assert at(MONEY_SET, 9) == bytes.fromhex("d9442404d919c20400")     # fld [esp+4]; fstp [ecx]; ret 4
    assert at(MONEY_ADJUST, 9) == bytes.fromhex("578bf9d907d8442408")  # push edi; mov edi, ecx; fld [edi]; fadd


# ===================================================================== emulated
@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("livefix")
    src = tmp_path / "livefix_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "livefix_harness.dll"
    script = tmp_path / "build_harness.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W3 /LD "{src}" /Fo"{tmp_path}\\\\" /Fe"{dll}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) \
        / "Microsoft Visual Studio" / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    return dll


@pytest.fixture
def emu(harness_dll):
    exe = _vanilla_exe()
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(exe, harness_dll)
    # the game's seams: operator new, the string manager, the game state and the cash sound; the event list's
    # constructor, Get, every event's GetTitle and e-mail flag, CMoney::Set and CMoney::Adjust are the game's own code
    e.news = 0
    e.sounds = 0
    e.rows = []                        # (text, item data) of the dialog's list
    e.sel = -1
    e.boxes = []
    e.box_types = []                   # each MessageBoxW's uType
    e.edit = ""
    gs = e.alloc(0x1B400)
    title = e.alloc(0x40)
    e.write(title, b"An Event\0")

    def new(emu):
        emu.news += 1
        return emu.alloc(emu.arg(0) or 1), 0

    def sound(emu):
        emu.sounds += 1
        return 0, 4
    e.seam(OPERATOR_NEW, new)
    e.seam(0x450530, lambda emu: (0x1234, 0))                 # theStringManager::Get
    e.seam(0x44FD90, lambda emu: (title, 4))                  # ::GetString: one title for every id
    e.seam(0x423660, lambda emu: (gs, 0))                     # theGameState::Get
    e.seam(0x44C560, sound)                                   # the cash sound
    # Pick an Event asks each event's own CanFire (events.inc PickProbe): the C runtime's _getptd (rand's seed), the
    # game clock and the current family, as the game has them
    ptd = e.alloc(0x100)
    family = e.alloc(0x200)
    e.write(family, b"\x01")
    e.seam(0x49D9E5, lambda emu: (ptd, 0))
    e.seam(0x422320, lambda emu: (0, 0))
    e.seam(0x481730, lambda emu: (family, 0))

    def send(emu):
        msg, wp, lp = emu.arg(1), emu.arg(2), emu.arg(3)
        if msg == LB_ADDSTRING:
            emu.rows.append([emu.wstr(lp), 0])
            return len(emu.rows) - 1, 16
        if msg == LB_SETITEMDATA:
            if 0 <= wp < len(emu.rows):
                emu.rows[wp][1] = lp
            return 0, 16
        if msg == LB_GETCURSEL:
            return emu.sel & 0xFFFFFFFF, 16
        if msg == LB_GETITEMDATA:
            return (emu.rows[wp][1] if 0 <= wp < len(emu.rows) else -1) & 0xFFFFFFFF, 16
        return 0, 16

    def message(emu):
        emu.boxes.append(emu.wstr(emu.arg(1)))
        emu.box_types.append(emu.arg(3))
        return emu.messagebox_answer, 16

    def get_text(emu):
        text = (emu.edit + "\0").encode("utf-16-le")
        emu.write(emu.arg(2), text)
        return len(emu.edit), 16
    # The isolation-aware dialog wrapper (winbase.inl) asks QueryActCtxW for this DLL's activation context: it answers
    # NULL in its buffer, so the same path (GetModuleHandleExW, GetModuleFileNameW, CreateActCtxW) is taken every
    # run, not whichever one the stack's leftovers chose (tests/test_patch_text_sentinel.py).
    def query_act_ctx(emu):                                   # (flags, actctx, subinstance, class, buffer, size, &n)
        if emu.arg(4) and emu.arg(5) >= 8:
            emu.write(emu.arg(4), b"\0" * 8)
        return 1, 28
    e.dyn_procs["QueryActCtxW"] = query_act_ctx

    def module_handle_ex(emu):
        emu.w32(emu.arg(2), 0x30000000)
        return 1, 12
    e.dyn_procs["GetModuleHandleExW"] = module_handle_ex

    def module_file(emu):
        path = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1fun.dll\0".encode("utf-16-le")
        emu.write(emu.arg(1), path)
        return len(path) // 2 - 1, 12
    e.dyn_procs["FindActCtxSectionStringW"] = lambda emu: (0, 20)
    e.imports.update({
        "GetModuleFileNameW": module_file,
        "GetDlgItem": lambda emu: (0x1000 + emu.arg(1), 8),
        "SendMessageW": send,
        "MessageBoxW": message,
        "GetDlgItemTextW": get_text,
        "GetLastError": lambda emu: (0, 0),
        "EnableWindow": lambda emu: (0, 8),
        "CheckDlgButton": lambda emu: (1, 12),
        "InvalidateRect": lambda emu: (1, 12),
    })
    return e


def event_list(e):
    return [e.r32(EVENT_LIST + 4 * i) for i in range(72)]


def money(e):
    return struct.unpack("<f", e.read(MONEY, 4))[0]


def set_money(e, amount):
    e.write(MONEY, struct.pack("<f", float(amount)))


# ---- the event list
def test_a_fresh_session_has_no_event_list_until_get(emu):
    """The bug: before the game's first Random Event, the list Pick an Event reads is all zeros."""
    assert emu.r32(EVENTS_INSTANCE) == 0 and event_list(emu) == [0] * 72
    instance = emu.call(EVENTS_GET)                               # the game's own Get: it builds the list
    assert instance and emu.r32(EVENTS_INSTANCE) == instance
    assert all(event_list(emu)[1:72]) and emu.news == 72          # the object and its 71 events
    assert emu.call(EVENTS_GET) == instance and emu.news == 72    # built once


def test_pick_an_event_lists_all_71_game_events_in_a_fresh_session(emu):
    assert event_list(emu) == [0] * 72
    emu.call(emu.dll_export("T_PickInit"))
    assert len(emu.rows) == 71                                    # More Events off: the game's own 71, all of them
    assert [data for _, data in emu.rows] == list(range(1, 72))
    assert all(text for text, _ in emu.rows)                      # each with its label
    instance = emu.r32(EVENTS_INSTANCE)
    rows = len(emu.rows)
    emu.call(emu.dll_export("T_PickInit"))                        # a second opening: the same list, not rebuilt
    assert emu.r32(EVENTS_INSTANCE) == instance and len(emu.rows) == 2 * rows and emu.news == 72


def test_the_content_filters_hold_from_the_first_draw(emu):
    assert event_list(emu) == [0] * 72
    bit21 = 1 << 20                                               # F21: The Earthquake (event 37)
    assert emu.call(emu.dll_export("T_Filters"), (bit21,)) == 1   # applied at once, not on a later frame
    events = event_list(emu)
    assert events[37] == 0 and emu.call(emu.dll_export("T_Filtered"), (37,)) != 0
    assert all(events[i] for i in range(1, 72) if i != 37)
    instance = emu.r32(EVENTS_INSTANCE)
    assert emu.call(EVENTS_GET) == instance and event_list(emu)[37] == 0   # the game's next Get keeps them out


def test_every_event_can_happen_holds_from_the_first_draw(emu):
    assert event_list(emu) == [0] * 72
    assert emu.call(emu.dll_export("T_Every")) == 1
    spam = event_list(emu)[4]
    assert spam and emu.r32(spam) == emu.call(emu.dll_export("T_SpamVtable"))
    assert emu.call(emu.dll_export("T_EveryApplied")) == 1
    assert emu.call(emu.dll_export("T_Need4")) == emu.call(emu.dll_export("T_PnOverride"))   # a spam e-mail now


def test_a_refused_swap_leaves_event_4_one_the_override_can_never_force(emu):
    # review: gEveryEventDone was set before the checks, so a refused swap still made #4 a spam e-mail the override
    # could force, with the game's own CanFire `xor al, al; ret` still in place
    assert emu.call(emu.dll_export("T_Ready")) == 1
    spam = event_list(emu)[4]
    emu.w32(spam, 0x4B4754)                                       # a vtable this DLL does not know
    assert emu.call(emu.dll_export("T_Every")) == 1               # tried, once ...
    assert emu.call(emu.dll_export("T_EveryApplied")) == 0        # ... and refused
    assert emu.r32(spam) == 0x4B4754                              # the event left as it was
    assert emu.call(emu.dll_export("T_Need4")) == emu.call(emu.dll_export("T_PnUnsafe"))


# ---- Set money
def test_the_old_difference_lost_64_dollars_at_4_billion(emu):
    """The bug, in the game's own CMoney::Adjust: the float difference 123456 - 4e9 is already rounded."""
    set_money(emu, 4_000_000_000)
    delta = struct.unpack("<I", struct.pack("<f", f32(123456.0) - f32(4e9)))[0]
    emu.call(MONEY_ADJUST, (delta, 0), ecx=MONEY)
    assert money(emu) == 123392.0


@pytest.mark.parametrize("start", [4_000_000_000, 3_999_999_744, 2_147_483_648, 16_777_216, 123_392, 0])
@pytest.mark.parametrize("typed, stored", [("123456", 123456.0), ("0", 0.0), ("1", 1.0), ("16777216", 16777216.0),
                                           ("4000000000", 4e9), ("999999", 999999.0)])
def test_set_money_gives_the_typed_amount_from_any_balance(emu, start, typed, stored):
    set_money(emu, start)
    emu.edit = typed
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdSet")),))
    assert money(emu) == stored and emu.boxes == []


def test_set_money_above_a_floats_exact_range_is_the_nearest_float(emu):
    set_money(emu, 4_000_000_000)
    emu.edit = "123456789"
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdSet")),))
    assert money(emu) == f32(123456789.0)                         # what the game can hold: 123,456,792


def test_set_money_refuses_out_of_range_and_changes_nothing(emu):
    set_money(emu, 5000)
    for typed in ("-1", "4000000001"):
        emu.edit = typed
        emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdSet")),))
        assert money(emu) == 5000.0
    assert len(emu.boxes) == 2 and all("0 to 4,000,000,000" in b for b in emu.boxes)


def test_max_and_no_money_are_exact(emu):
    set_money(emu, 123456)
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdMax")),))
    assert money(emu) == 4e9
    emu.messagebox_answer = IDYES
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdZero")),))
    assert money(emu) == 0.0


# ---- Set Age to 18
def put(e, slot, name, units):
    v = VILLAGERS + slot * STRIDE
    e.write(v + 0x13574, b"\x01")
    e.w32(v + 0x2AE0, 80)
    e.write(v + 0x2A44, name + b"\0")
    e.w32(v + 0x2A34, units)
    return v


def pick(e, slot):
    e.rows = [["Everyone", 0xFFFFFFFF], ["someone", slot]]
    e.sel = 1


@pytest.mark.parametrize("years, units", [(41, 41 * 20 + 7), (6, 6 * 20), (18, 360), (70, 70 * 20 + 19)])
def test_set_age_to_18_asks_every_time_and_no_changes_nothing(emu, years, units):
    v = put(emu, 3, b"Bengor", units)
    pick(emu, 3)
    emu.messagebox_answer = IDNO
    emu.call(emu.dll_export("T_Villager"), (emu.call(emu.dll_export("T_IdAge18")),))
    assert emu.boxes == [f"Set Bengor's age to 18? This changes their age from {years} to 18."]
    assert emu.r32(v + 0x2A34) == units                           # No: nothing changes
    pick(emu, 3)
    emu.messagebox_answer = IDYES
    emu.call(emu.dll_export("T_Villager"), (emu.call(emu.dll_export("T_IdAge18")),))
    assert len(emu.boxes) == 2 and emu.r32(v + 0x2A34) == 360    # Yes: 18 years


def test_set_age_to_18_defaults_to_no(emu):
    """Live v1.13: its question defaulted to Yes, so Enter set the age; every other risky confirm (Change sex, health
    0, Owned Upgrades) defaults to No. Yes / No (MB_YESNO 4), No the default (MB_DEFBUTTON2 0x100)."""
    put(emu, 3, b"Bengor", 41 * 20)
    pick(emu, 3)
    emu.messagebox_answer = IDNO
    emu.call(emu.dll_export("T_Villager"), (emu.call(emu.dll_export("T_IdAge18")),))
    assert len(emu.box_types) == 1
    assert emu.box_types[0] & 0xF == 4 and emu.box_types[0] & 0xF00 == 0x100


def test_set_age_to_18_uses_the_no_default_question():
    body = CPP.split("static bool ConfirmVillagerCheat(HWND dlg, int id) {", 1)[1].split("\n}\n", 1)[0]
    age = body.split("if (id == ID_VC_AGE18) {", 1)[1].split("\n    }\n", 1)[0]
    assert "return ConfirmRisky(dlg, text);" in age
    risky = CPP.split("static bool ConfirmRisky(HWND owner, const wchar_t *text) {", 1)[1].split("\n}\n", 1)[0]
    assert "MB_YESNO" in risky and "MB_DEFBUTTON2" in risky


def test_set_age_to_18_with_no_one_picked_asks_nothing_and_changes_no_one(emu):
    v = put(emu, 3, b"Bengor", 41 * 20)
    emu.rows = [["Everyone", 0xFFFFFFFF]]
    emu.sel = 0
    emu.messagebox_answer = IDYES
    emu.call(emu.dll_export("T_Villager"), (emu.call(emu.dll_export("T_IdAge18")),))
    assert len(emu.boxes) == 1 and "Pick one villager" in emu.boxes[0]
    assert emu.r32(v + 0x2A34) == 41 * 20


# ---- Clamp Max Money and Food: typed amounts above the maximum
FOOD = 0x50C550


def food(e):
    return e.rs32(FOOD)


def set_food(e, n):
    e.w32(FOOD, n & 0xFFFFFFFF)


def test_the_typed_amounts_clamp_only_with_the_patch():
    assert "bool capped = target > kMaxMoney && ClampResourcesOn();" in CPP
    assert "bool capped = target > kMaxFood && ClampResourcesOn();" in CPP
    assert 'TR_N(L"Your money was set to the maximum, $4,000,000,000 (capped at the maximum).")' in CPP
    assert 'TR_N(L"Your food was set to the maximum, 2,147,483,647 (capped at the maximum).")' in CPP


@pytest.mark.parametrize("typed", ["9999999999", "4000000001", "1e30"])
def test_set_money_above_the_maximum_is_the_maximum_with_the_patch(emu, typed):
    emu.call(emu.dll_export("T_Clamp"), (1,))
    set_money(emu, 5000)
    emu.edit = typed
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdSet")),))
    assert money(emu) == 4_000_000_000.0                         # exactly: 4e9 is a float
    assert emu.boxes == ["Your money was set to the maximum, $4,000,000,000 (capped at the maximum)."]


@pytest.mark.parametrize("typed", ["2147483648", "99999999999", "999999999999999999"])   # past int64 the CRT sets errno: not emulated
def test_set_food_above_the_maximum_is_the_maximum_with_the_patch(emu, typed):
    emu.call(emu.dll_export("T_Clamp"), (1,))
    set_food(emu, 50)
    emu.edit = typed
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdFoodSet")),))
    assert food(emu) == 2_147_483_647
    assert emu.boxes == ["Your food was set to the maximum, 2,147,483,647 (capped at the maximum)."]


def test_without_the_patch_an_amount_above_the_maximum_is_refused(emu):
    emu.call(emu.dll_export("T_Clamp"), (0,))
    set_money(emu, 5000)
    set_food(emu, 50)
    emu.edit = "9999999999"
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdSet")),))
    emu.edit = "2147483648"
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdFoodSet")),))
    assert money(emu) == 5000.0 and food(emu) == 50
    assert emu.boxes == ["Enter an amount from 0 to 4,000,000,000.", "Enter an amount of food from 0 to 2,147,483,647."]


def test_the_maximum_itself_and_below_never_show_the_note(emu):
    emu.call(emu.dll_export("T_Clamp"), (1,))
    emu.edit = "4000000000"
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdSet")),))
    emu.edit = "2147483647"
    emu.call(emu.dll_export("T_Cheat"), (emu.call(emu.dll_export("T_IdFoodSet")),))
    assert money(emu) == 4e9 and food(emu) == 2_147_483_647 and emu.boxes == []


def test_custom_events_money_and_food_stop_at_the_maximum_with_the_patch(emu):
    emu.call(emu.dll_export("T_Clamp"), (1,))
    set_money(emu, 3_999_999_744)
    emu.call(emu.dll_export("T_Ce"), (1, 1_000_000))               # CE_MONEY +1,000,000
    assert money(emu) == 4e9
    set_food(emu, 2_147_400_000)
    emu.call(emu.dll_export("T_Ce"), (2, 100_000))                 # CE_FOOD +100,000
    assert food(emu) == 2_147_483_647


def test_custom_events_food_still_wraps_without_the_patch(emu):
    """Today's behaviour, kept without the patch: CFoodStore::Adjust only keeps food from going below 0."""
    emu.call(emu.dll_export("T_Clamp"), (0,))
    set_food(emu, 2_147_400_000)
    emu.call(emu.dll_export("T_Ce"), (2, 100_000))
    assert food(emu) < 0
    set_money(emu, 3_999_999_744)
    emu.call(emu.dll_export("T_Ce"), (1, 1_000_000))
    assert money(emu) > 4e9
