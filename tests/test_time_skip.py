"""Choose Time Skip Amount (native/vf1fun/time_skip.inc), on the Time Controls page (setting TimeControls).

The Virtual Villagers Fun Patcher's Story / Cheat upgrade of the same name (VVFP-ref origin/main,
native/vvfp_story_upgrades/story_time_skip.inc), asked for by the owner on 2026-12-07 ("from vv: pick time warp,
time warp etc from tech screen upgrades"): 1 to 72 years, as a run of the Time Warp's own advance, one step at a
time, for the Time Warp's price once.

* always: the defaults are VV's (on and charged in Default Patches, on and free in Owner's Defaults), the wiring
  (Time Controls button, the tick, the drop on a load and on Start Over), the Time Warp is unchanged (61 units, $750),
  and both windows hold every control inside them;
* emulated (a harness DLL that includes native/vf1fun/vf1fun.cpp, run with the vanilla exe in tests/kids_emu.py, as
  tests/test_paid_services.py does): the step sizes, the one charge, the free price, the refusals (VV's paused
  refusal among them), the waits (paused, frames too far apart, the settle time, the game's own dialogs through the
  real DoModal loop, the tutorial tip), the first step made only by the tick, the money cap, the closing message,
  the stop on a load and with no one at home, and every Family History record.

The emulated part needs the vanilla game (VF1_VANILLA_DIR) and the MSVC toolchain, so it skips elsewhere."""
from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

NATIVE = ROOT / "native" / "vf1fun"
SOURCE = NATIVE / "vf1fun.cpp"
SKIP = (NATIVE / "time_skip.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
PAGES = (NATIVE / "pages.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
FEATURES = (NATIVE / "features.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
CPP = SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

VILLAGERS = 0x5B8898 + 0x14640
STRIDE = 0x145FC
MONEY = 0x50C60C
GAME_START = 0x4E9230          # the saved start (int64 time_t)
GAME_TIME = 0x50C5D0           # CGameTime: +0x28 real base, +0x2C game offset
SPEED = 0x1B180                # theGameState's speed slot
TIP_SHOWING = 0x56B0A8 + 0x630  # CTutorialTip's "a tip is up" byte


# ===================================================================== always
def _settings() -> dict:
    return {s["id"]: s for s in json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))["settings"]}


def test_the_defaults_are_vvs():
    # VV: Choose Time Skip Amount is part of Story / Cheat Upgrades, on by default with "cost Tech Points" (charged);
    # Owner's Defaults ticks Story / Cheat Upgrades and leaves the cost row off (free). Here it is part of Time
    # Controls (on in both) and free with Free and Guaranteed Cheats (off by default, on in Owner's Defaults).
    sys.path.insert(0, str(ROOT / "patcher"))
    import vf1_patcher_gui as gui
    rows = _settings()
    assert rows["TimeControls"]["default"] is True
    assert rows["FreeAndGuaranteedCheats"]["default"] is False
    assert "TimeControls" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert "FreeAndGuaranteedCheats" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert "Choose Time Skip Amount" in rows["TimeControls"]["description"]
    assert "Time Controls' Time Warp and Choose Time Skip Amount" in rows["FreeAndGuaranteedCheats"]["description"]


def test_it_sells_at_the_time_warps_price_and_takes_1_to_72_years():
    assert "static int TimeSkipPrice() { return TimeControlsWarpPrice(); }" in SKIP
    assert "kTimeSkipMinYears = 1, kTimeSkipMaxYears = 72, kTimeSkipStepYears = 3, kTimeSkipUnitsPerYear = 20" in SKIP
    assert "static const float kTimeSkipGainPerYear = 250.f;" in SKIP


def test_the_wiring():
    assert '#include "services.inc"\n#include "time_skip.inc"\n' in CPP
    assert "case ID_TC_SKIP: TimeSkipClicked(dlg); break;" in PAGES
    assert "SetDlgItemTextW(dlg, ID_TC_SKIP, TimeSkipButtonText(s, 128));" in PAGES
    assert "    TimeSkipTick();" in FEATURES                     # every main-scene frame
    # a load drops the skip in memory before the game's own load; Start Over / a new family ends it
    assert "GameStateLoad(void *state, void *, int slot) {\n    TimeSkipBeforeLoad();" in FEATURES
    assert "GameStateInitWrapper(void *state, void *) {\n    TimeSkipDrop();" in FEATURES
    # the skip survives a quit: kept after each save of a family slot, given back after its load
    assert "        EventMailAfterLoad(state, slot);\n        TimeSkipAfterLoad(state, slot);\n" in FEATURES
    assert "        EventMailAfterSave(state, slot);\n        TimeSkipAfterSave(state, slot);\n" in FEATURES
    assert 'GetProcAddress(logs, "VF1Logs_RecordSlot")' in CPP
    # a Time Warp is refused while a skip runs: Time Controls' and the Services page's
    assert "    if (TimeSkipRefusesTimeWarp(dlg)) return;" in PAGES
    services = (NATIVE / "services.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "if (item == SV_TIME_WARP && TimeSkipRefusesTimeWarp(dlg)) return TRUE;" in services
    assert "if (item == SV_TIME_WARP && TimeSkipUnderWay())" in services


def test_the_details_upgrades_window_sells_it_and_the_story_page_does_not():
    """The owner (2026-12-11): in VF1's Details Upgrades, priced in money, not on the Story page; Time Controls keeps
    its own button."""
    details = (NATIVE / "details_upgrades.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    proc = details.split("static INT_PTR CALLBACK DuProc(", 1)[1].split("\n}\n", 1)[0]
    assert "SetDlgItemTextW(dlg, ID_DU_SKIP, TimeSkipButtonText(skip, 128));" in proc
    assert "EnableWindow(GetDlgItem(dlg, ID_DU_SKIP), DuTimeSkipOffered());" in proc
    assert "if (id == ID_DU_SKIP) {\n" in proc
    # VV (vv1_origins_icons.c: VvfpStoryChooseTimeSkip returns 1, then EndDialog): once the skip has started the
    # window closes, so the game runs; refused or cancelled, it stays open
    assert "            if (DuTimeSkipOffered() && TimeSkipClicked(dlg)) EndDialog(dlg, 0);" in proc
    assert "static bool TimeSkipClicked(HWND dlg) {" in SKIP
    clicked = SKIP.split("static bool TimeSkipClicked(HWND dlg) {", 1)[1].split("\n}\n", 1)[0]
    assert "return true;" not in clicked.replace("    MessageTitled(dlg, s, title);\n    return true;", "")
    assert clicked.rstrip().endswith("MessageTitled(dlg, s, title);\n    return true;")
    assert 'static bool DuTimeSkipOffered() { return SettingOn(L"TimeControls", true); }' in details
    template = details.split("static Template &DuTemplate()", 1)[1].split("\n}\n", 1)[0]
    assert "ID_DU_SKIP" in template
    story = (NATIVE / "story_page.inc").read_text(encoding="utf-8")
    assert "TimeSkip" not in story and "ID_ST_SKIP" not in story
    assert "case ID_TC_SKIP: TimeSkipClicked(dlg); break;" in PAGES                   # Time Controls keeps it
    # the label as the area 1 spec has it, in both games
    assert 'TR(L"Choose Time Skip Amount (%ls)...")' in SKIP and 'TR(L"Choose Time Skip Amount (free)...")' in SKIP


def test_the_time_warp_itself_is_unchanged():
    assert "static void TimeWarp() { TimeWarpBy(61, 750.f); }" in FEATURES
    assert "unsigned shift = 60u * ticks * (unsigned)speed;" in FEATURES          # 61 ticks: 3660 x speed
    assert "*(unsigned *)(time + 0x2C) += 600u * ticks;" in FEATURES              # 61 ticks: 36,600


def _items(text: str, begin: str):
    head = re.search(r'%s\), (\d+), (\d+)\);' % re.escape(begin), text)
    assert head, begin
    w, h = int(head.group(1)), int(head.group(2))
    body = text[head.end():text.index("return t;", head.end())]
    items = [tuple(int(v) for v in m.groups())
             for m in re.finditer(r"t\.Item\([A-Z]+, [^;]*?, (\d+), (\d+), (\d+), (\d+), ", body)]
    return w, h, items


@pytest.mark.parametrize("text, begin", [(PAGES, 'TR_N(L"Time Controls"'),
                                         (SKIP, 'TR_N(L"Choose Time Skip Amount"')],
                         ids=["time controls", "years box"])
def test_every_control_is_inside_its_window(text, begin):
    w, h, items = _items(text, begin)
    assert items
    for x, y, cw, ch in items:
        assert x >= 0 and y >= 0 and x + cw <= w and y + ch <= h, (x, y, cw, ch)
    rows = sorted(items, key=lambda i: (i[1], i[0]))
    for a, b in zip(rows, rows[1:]):                           # no two controls overlap
        overlap = a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
        assert not overlap, (a, b)


# ===================================================================== emulated
HARNESS = r'''
#include "@SOURCE@"
static wchar_t gTLog[32768];
static void __cdecl TRecord(const wchar_t *kind, int who, const wchar_t *lines) {
    wchar_t head[64];
    swprintf(head, 64, L"%ls|%d|", kind, who);
    wcscat_s(gTLog, head);
    wcscat_s(gTLog, lines);
    wcscat_s(gTLog, L"#");
}
static void __cdecl TRecordSlot(int slot, const wchar_t *kind, int who, const wchar_t *lines) {
    wchar_t head[64];
    swprintf(head, 64, L"slot %d: ", slot);
    wcscat_s(gTLog, head);
    TRecord(kind, who, lines);
}
static void __cdecl TEvent(int, int, int, int) {}
extern "C" __declspec(dllexport) void __cdecl T_SetFree(int on) { gFreeCheats = on != 0; }
extern "C" __declspec(dllexport) void __cdecl T_Logs(int on) {
    LogsEvent = on ? &TEvent : 0;
    LogsRecord = on ? &TRecord : 0;
    LogsRecordSlot = on ? &TRecordSlot : 0;
}
extern "C" __declspec(dllexport) void __cdecl T_BeforeLoad() { TimeSkipBeforeLoad(); }
extern "C" __declspec(dllexport) void __cdecl T_AfterLoad(void *state, int slot) { TimeSkipAfterLoad(state, slot); }
extern "C" __declspec(dllexport) void __cdecl T_AfterSave(void *state, int slot) { TimeSkipAfterSave(state, slot); }
extern "C" __declspec(dllexport) void __cdecl T_MailSave(void *state, int slot) {   // one picked e-mail waits
    gMailOn = true;
    gMailCount = 1;
    gMailNatural = false;
    gMail[0].kind = EV_MAIL_GAME;
    gMail[0].index = 1;
    gMail[0].cost = 0;
    EventMailAfterSave(state, slot);
}
extern "C" __declspec(dllexport) int __cdecl T_MailLoad(void *state, int slot) {   // the e-mails a load brings back
    gMailOn = true;
    EventMailAfterLoad(state, slot);
    return gMailCount;
}
extern "C" __declspec(dllexport) void __cdecl T_MailTick() { EventMailTick(); }
extern "C" __declspec(dllexport) void __cdecl T_MailSaveNow(void *state, int slot) { EventMailAfterSave(state, slot); }
extern "C" __declspec(dllexport) int __cdecl T_Charged() { return gTimeSkip.charged; }
extern "C" __declspec(dllexport) int __cdecl T_InSave() { return gTimeSkip.inSave; }
extern "C" __declspec(dllexport) int __cdecl T_Click() { return TimeSkipClicked((HWND)0x77) ? 1 : 0; }
extern "C" __declspec(dllexport) void __cdecl T_WarpClick() { TimeControlsWarpClicked((HWND)0x77); }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_BuyWarp() { return BuyService(SV_TIME_WARP, -1); }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Label() {
    static wchar_t s[128];
    return TimeSkipButtonText(s, 128);
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Log() { return gTLog; }
extern "C" __declspec(dllexport) int __cdecl T_StepYears(int remaining) { return TimeSkipStepYears(remaining); }
extern "C" __declspec(dllexport) int __cdecl T_Valid(int years) { return TimeSkipYearsValid(years); }
extern "C" __declspec(dllexport) int __cdecl T_Price() { return TimeSkipPrice(); }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Start(int years) { return TimeSkipStart(years); }
extern "C" __declspec(dllexport) void __cdecl T_Tick() { TimeSkipTick(); }
extern "C" __declspec(dllexport) void __cdecl T_Drop() { TimeSkipDrop(); }
extern "C" __declspec(dllexport) int __cdecl T_Active() { return gTimeSkip.active; }
extern "C" __declspec(dllexport) int __cdecl T_Remaining() { return gTimeSkip.remaining; }
extern "C" __declspec(dllexport) int __cdecl T_Done() { return gTimeSkip.done; }
static int gTSceneUpdates;
extern "C" __declspec(dllexport) void __cdecl T_SceneUpdate() { ++gTSceneUpdates; TimeSkipTick(); }
extern "C" __declspec(dllexport) int __cdecl T_SceneUpdates() { return gTSceneUpdates; }
'''


def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("timeskip")
    src = tmp_path / "time_skip_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "time_skip_harness.dll"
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


def villager(slot):
    return VILLAGERS + slot * STRIDE


def money(e):
    return struct.unpack("<f", e.read(MONEY, 4))[0]


def set_money(e, amount):
    e.write(MONEY, struct.pack("<f", float(amount)))


def _call_sites(image: bytes, base: int, text_rva: int, text_size: int, target: int) -> list[int]:
    sites = []
    for i in range(text_rva, text_rva + text_size - 5):
        if image[i] == 0xE8:
            va = base + i
            if (va + 5 + struct.unpack_from("<i", image, i + 1)[0]) & 0xFFFFFFFF == target:
                sites.append(va)
    return sites


def test_the_game_dialogs_hold_the_game_and_the_tip_marks_itself():
    """The vanilla exe: every DoModal call but the tutorial tip's passes "update the parent" 0, and the tip's showing
    byte is set before its DoModal and cleared after it; the DLL reads it only through these pins."""
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(_vanilla_exe()))
    base = pe.OPTIONAL_HEADER.ImageBase
    image = pe.get_memory_mapped_image()
    text = next(s for s in pe.sections if s.Name.startswith(b".text"))

    def at(va, n):
        return image[va - base:va - base + n]
    sites = _call_sites(image, base, text.VirtualAddress, text.Misc_VirtualSize, 0x401B10)
    assert len(sites) == 26
    assert at(0x401C63, 15) == bytes.fromhex("837E0800 7410 807E0C00 740A 8B4E08")   # the parent's update only if +0xC
    assert at(0x41B2C2, 2) == b"\x6A\x00"                       # the event chooser: update the parent 0
    assert at(0x44E736, 2) == b"\x6A\x01"                       # the tutorial tip: 1
    assert at(0x44E6A7, 7) == bytes.fromhex("C6873006000001")   # showing = 1 before its DoModal
    assert at(0x44E632, 7) == bytes.fromhex("C6873006000000")   # showing = 0 after it
    assert at(0x44E2C0, 7) == bytes.fromhex("8A8130060000C3")    # the game's reader of the byte
    assert at(0x445469, 6) == bytes.fromhex("B9A8B05600E8")      # the tip is the object at 0x56B0A8
    assert "{ 0x8A, 0x81, 0x30, 0x06, 0x00, 0x00, 0xC3 }" in SKIP
    assert "{ 0xB9, 0xA8, 0xB0, 0x56, 0x00, 0xE8 }" in SKIP
    # The other 24 sites push 0 as "update the parent": 20 as an immediate, 4 as a register the function zeroed
    # (0x41BEA6 after "xor ebx, ebx"; 0x43A88E inside "test esi, esi / jne"; 0x43EB2B and 0x43EC53, ebx 0, the
    # function's unwind state; read from the disassembly on 2026-12-08).


@pytest.fixture
def emu(harness_dll):
    exe = _vanilla_exe()
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(exe, harness_dll)
    e.log = []
    e.tick = 100000
    e.gain = 0.0                                               # what the time-flow seam pays (salaries)
    gs = e.alloc(0x1B400)
    family = e.alloc(0x200)
    e.write(family, b"\x01")
    e.gs = gs

    def log(name, pop):
        def fn(emu):
            emu.log.append((name,))
            return 0, pop
        return fn

    def money_adjust(emu):                                     # CMoney::Adjust(amount, earned)
        amount = struct.unpack("<f", struct.pack("<I", emu.arg(0)))[0]
        emu.log.append(("money", amount))
        set_money(emu, money(emu) + amount)
        return 0, 8

    def timeflow(emu):                                         # AllVillagersTimeflowUpkeep: the years lived
        emu.log.append(("timeflow", emu.rs32(GAME_TIME + 0x2C)))
        set_money(emu, money(emu) + emu.gain)
        return 0, 0

    def message(emu):
        emu.log.append(("message", emu.wstr(emu.arg(1))))
        emu.titles.append(emu.wstr(emu.arg(2)))
        emu.styles.append(emu.arg(3))
        return (emu.answers.pop(0) if emu.answers else 1), 16

    def dialog(emu):                                          # the years box: what the player typed, 0 for Cancel
        emu.log.append(("years box",))
        return emu.years, 20
    e.titles, e.styles, e.answers, e.years = [], [], [], 0

    def module_handle_ex(emu):                                # the dialog templates' module
        emu.w32(emu.arg(2), 0x30000000)
        return 1, 12
    e.dyn_procs["GetModuleHandleExW"] = module_handle_ex

    def module_file(emu):
        path = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1fun.dll\0".encode("utf-16-le")
        emu.write(emu.arg(1), path)
        return len(path) // 2 - 1, 12
    e.imports["GetModuleFileNameW"] = module_file
    e.imports["GetPrivateProfileIntW"] = lambda emu: (emu.arg(2), 16)        # every setting at its default
    e.seam(0x423660, lambda emu: (gs, 0))                     # theGameState::Get
    e.seam(0x481730, lambda emu: (family, 0))                 # CFamilyTree::GetCurrentFamily
    e.seam(0x48AC90, lambda emu: (1, 0))                      # CVillagerManager::Population
    e.seam(0x422740, money_adjust)
    e.seam(0x422830, log("interest", 0))                      # the Time Warp's game steps
    e.seam(0x489D00, timeflow)
    e.seam(0x425010, lambda emu: (0x5555, 0))
    e.seam(0x424F80, log("realtime", 0))
    e.imports.update({
        "MessageBoxW": message,
        "DialogBoxIndirectParamW": dialog,
        "GetTickCount": lambda emu: (emu.tick, 0),
        "GetLastError": lambda emu: (0, 0),
    })
    # The isolation-aware dialog wrapper (winbase.inl) asks QueryActCtxW for this DLL's activation context: it answers
    # NULL in its buffer, so the same path (GetModuleHandleExW, GetModuleFileNameW, CreateActCtxW) is taken every
    # run, not whichever one the stack's leftovers chose (tests/test_patch_text_sentinel.py).
    def query_act_ctx(emu):                                   # (flags, actctx, subinstance, class, buffer, size, &n)
        if emu.arg(4) and emu.arg(5) >= 8:
            emu.write(emu.arg(4), b"\0" * 8)
        return 1, 28
    e.dyn_procs["QueryActCtxW"] = query_act_ctx
    e.dyn_procs["FindActCtxSectionStringW"] = lambda emu: (0, 20)
    e.w32(gs + 0x1B188, 1)                                    # the family being played is save slot 1
    put(e, 0)
    e.call(e.dll_export("T_Logs"), (1,))
    return e


def put(e, slot, home=True):
    v = villager(slot)
    e.write(v + 0x13574, b"\x01\x00\x00\x00\x00" if home else b"\x01\x00\x00\x00\x01")   # present; +0x13578 home
    e.w32(v + 0x2AE0, 80)


def start(e, years):
    r = e.call(e.dll_export("T_Start"), (years,))
    return None if r == 0 else e.wstr(r)


def state(e):
    return tuple(e.call(e.dll_export(n)) for n in ("T_Active", "T_Remaining", "T_Done"))


def charges(e):
    return [x[1] for x in e.log if x[0] == "money"]


def steps(e):
    return [x for x in e.log if x[0] == "timeflow"]


def messages(e):
    return [x[1] for x in e.log if x[0] == "message"]


def records(e):
    text = e.wstr(e.call(e.dll_export("T_Log")))
    return [r.split("|", 2) for r in text.split("#") if r]


def frames(e, count, gap=200):
    for _ in range(count):
        e.tick += gap
        e.call(e.dll_export("T_Tick"))


def run_out(e, limit=400):
    for _ in range(limit):
        if not e.call(e.dll_export("T_Active")):
            return
        frames(e, 1)
    raise AssertionError("the skip never ended")


def test_the_steps_are_whole_years_three_at_most(emu):
    assert [emu.call(emu.dll_export("T_StepYears"), (n,)) for n in range(8)] == [0, 1, 2, 3, 3, 3, 3, 3]
    assert [emu.call(emu.dll_export("T_Valid"), (n,)) for n in (0, 1, 72, 73)] == [0, 1, 1, 0]


def test_the_first_step_waits_for_the_game_to_run_and_is_charged_once(emu):
    set_money(emu, 2500)
    before = struct.unpack("<q", emu.read(GAME_START, 8))[0]
    offset = emu.rs32(GAME_TIME + 0x2C)
    assert start(emu, 10) is None
    assert state(emu) == (1, 10, 0) and steps(emu) == [] and charges(emu) == []   # the button steps nothing
    frames(emu, 5)                                             # 800 ms counted (the first frame only starts it)
    assert steps(emu) == [] and charges(emu) == []
    frames(emu, 1)                                             # 1,000 ms of running: the first step, charged
    assert state(emu) == (1, 7, 3)
    assert charges(emu) == [-2000.0] and money(emu) == 500
    assert struct.unpack("<q", emu.read(GAME_START, 8))[0] == before - 60 * 60 * 10   # 60 units at normal speed
    assert emu.rs32(GAME_TIME + 0x2C) == offset + 600 * 60
    names = [x[0] for x in emu.log]
    assert names.index("timeflow") < names.index("realtime") < names.index("money")
    assert records(emu) == [["Time Skip", "-1", "Years asked for: 10\nCost: $2000\n"],      # written when it starts
                            ["Time Warp", "-1", "Cost: $2000\nAge units added: 60 (3 years)\n"
                                                "Changed by: Choose Time Skip Amount (years 1 to 3 of 10)\n"]]


def test_the_rest_follows_one_step_at_a_time_after_the_game_has_run(emu):
    set_money(emu, 2000)
    assert start(emu, 10) is None
    frames(emu, 6)
    assert len(steps(emu)) == 1
    frames(emu, 5)                                             # 800 ms of running time: not yet
    assert len(steps(emu)) == 1
    frames(emu, 1)                                             # 1,000 ms since the step
    assert len(steps(emu)) == 2 and state(emu) == (1, 4, 6)
    run_out(emu)
    assert state(emu) == (0, 0, 10) and len(steps(emu)) == 4  # 3 + 3 + 3 + 1 years
    assert charges(emu) == [-2000.0]                           # charged once
    assert messages(emu) == ["10 years have passed."] and emu.titles == ["Time Skip"]    # VV's "Time Skip" notice
    recs = records(emu)[1:]
    assert [r[2].splitlines()[1] for r in recs[:4]] == ["Age units added: 60 (3 years)"] * 3 + \
        ["Age units added: 20 (1 year)"]
    assert [r[2].splitlines()[0] for r in recs[:4]] == ["Cost: $2000", "Cost: $0", "Cost: $0", "Cost: $0"]
    assert recs[3][2].endswith("(years 10 to 10 of 10)\n")
    assert recs[4] == ["Time Skip", "-1", "Years asked for: 10\nYears lived: 10\nEnded: finished.\n"]


@pytest.mark.parametrize("years, text", [(1, "1 year has passed."), (2, "2 years have passed.")])
def test_a_short_skip_says_so(emu, years, text):
    set_money(emu, 5000)
    assert start(emu, years) is None
    run_out(emu)
    assert messages(emu) == [text] and len(steps(emu)) == 1 and emu.titles == ["Time Skip"]


def test_frames_too_far_apart_never_count(emu):
    set_money(emu, 2000)
    assert start(emu, 6) is None
    frames(emu, 50, gap=300)                                   # a menu, the store or a modal box between frames
    assert steps(emu) == [] and charges(emu) == []
    frames(emu, 6)
    assert len(steps(emu)) == 1


def test_a_paused_game_waits_and_counts_again_from_0(emu):
    set_money(emu, 2000)
    assert start(emu, 6) is None
    frames(emu, 6)
    assert len(steps(emu)) == 1
    frames(emu, 4)                                             # 600 ms counted
    emu.w32(emu.gs + SPEED, 1009)                              # paused at normal speed
    frames(emu, 50)
    assert len(steps(emu)) == 1 and state(emu) == (1, 3, 3)
    emu.w32(emu.gs + SPEED, 10)
    frames(emu, 5)                                             # 800 ms since the pause ended: not yet
    assert len(steps(emu)) == 1
    frames(emu, 1)
    assert len(steps(emu)) == 2
    assert state(emu) == (0, 0, 6)


def test_it_is_refused_while_paused_with_vvs_words(emu):
    # VV (story_time_skip.inc): "Choose Time Skip Amount is unavailable while the game is paused. No tech points have
    # been deducted." Here it costs money.
    set_money(emu, 2000)
    emu.w32(emu.gs + SPEED, 1009)
    assert start(emu, 3) == ("Choose Time Skip Amount is unavailable while the game is paused. "
                             "No money has been deducted.")
    frames(emu, 20)
    assert state(emu) == (0, 0, 0) and steps(emu) == [] and charges(emu) == [] and records(emu) == []
    assert emu.rs32(emu.gs + SPEED) == 1009                    # the pause is the player's


def test_no_step_lands_while_paused_the_first_included(emu):
    set_money(emu, 2000)
    assert start(emu, 3) is None
    emu.w32(emu.gs + SPEED, 1009)                              # paused right after the button
    frames(emu, 50)
    assert steps(emu) == [] and charges(emu) == [] and state(emu) == (1, 3, 0)
    emu.w32(emu.gs + SPEED, 10)
    frames(emu, 6)
    assert len(steps(emu)) == 1 and charges(emu) == [-2000.0] and state(emu) == (0, 0, 3)


def test_money_gone_before_the_first_step_charges_nothing(emu):
    set_money(emu, 2000)
    assert start(emu, 6) is None
    set_money(emu, 1500)                                       # spent in the store meanwhile
    frames(emu, 6)
    assert state(emu)[0] == 0 and steps(emu) == [] and charges(emu) == [] and money(emu) == 1500
    assert messages(emu) == ["Choose Time Skip Amount costs $2,000, the same as the Time Warp. Your family no longer "
                             "has enough money, so the time skip did not start. No money has been deducted."]
    assert records(emu)[1:] == [["Time Skip", "-1", "Years asked for: 6\nYears lived: 0\nEnded: stopped early. The "
                                                    "family no longer had the money for the first step, so nothing was "
                                                    "charged.\n"]]


# ---- the game's own dialogs: the real ldwDialog::DoModal 0x401B10 loop (and its update 0x401C60) with a stand-in
# dialog and a stand-in main scene whose update is the main scene's frame (T_SceneUpdate: what theGame::GameUpdate's
# tick does); the window and the input layers the loop touches are seams.
def _game_dialog_seams(e):
    window = e.alloc(0x40)
    e.seam(0x40C700, lambda emu: (0, 4))                      # ldwScene::SetActive(bool): the input layer
    e.seam(0x402140, lambda emu: (window, 0))                 # the event manager
    e.seam(0x401E50, lambda emu: (0, 4))                      # ... takes the dialog's input
    e.seam(0x4080B0, lambda emu: (window, 0))                 # the game window
    e.seam(0x40A0D0, lambda emu: (0, 0))                      # present the frame
    e.seam(0x408330, lambda emu: (0, 0))                      # the window is not closing
    e.seam(0x40C420, lambda emu: (1, 0))                      # the parent scene is active
    e.seam(0x40C460, lambda emu: (0, 0))                      # ldwScene::Update, the dialog's own


def run_game_dialog(e, update_parent, loops=20):
    """One game dialog up for `loops` frames of 200 ms (closed by its own done check, vtable +0x28)."""
    dlg, vt, scene, svt = e.alloc(0x40), e.alloc(0x40), e.alloc(0x40), e.alloc(0x40)
    stub, done = e.fake_code(b"\xC3"), e.fake_code(b"\xC3")
    seen = {"n": 0}

    def done_fn(emu):
        emu.tick += 200
        seen["n"] += 1
        return (1 if seen["n"] >= loops else 0), 0
    e.seam_live(done, done_fn)
    e.w32(vt + 0x10, e.a(0x401C60))                           # the game's own ldwDialog update
    for slot in (0x14, 0x2C):
        e.w32(vt + slot, stub)
    e.w32(vt + 0x28, done)
    e.w32(dlg, vt)
    e.w32(svt + 0x10, e.dll_export("T_SceneUpdate"))
    e.w32(scene, svt)
    before = e.call(e.dll_export("T_SceneUpdates"))
    e.call(e.a(0x401B10), (scene, update_parent), ecx=dlg)
    assert seen["n"] == loops
    return e.call(e.dll_export("T_SceneUpdates")) - before


def test_no_step_lands_while_a_game_dialog_is_up(emu):
    # E-mail and pop-up events, questions and message boxes: DoModal(scene, 0), as at 0x41B2C2 (the event chooser).
    _game_dialog_seams(emu)
    set_money(emu, 2000)
    assert start(emu, 9) is None
    frames(emu, 6)
    assert len(steps(emu)) == 1
    frames(emu, 4)                                             # 600 ms counted before the dialog
    assert run_game_dialog(emu, 0) == 0                        # 4 s up: the main scene never ran
    assert len(steps(emu)) == 1
    frames(emu, 5)                                             # 800 ms of play since it closed: not yet
    assert len(steps(emu)) == 1
    frames(emu, 1)                                             # 1 s since it closed
    assert len(steps(emu)) == 2


def test_no_step_lands_while_a_tutorial_tip_is_up(emu):
    # The tutorial tip: DoModal(scene, 1) (0x44E736), so the game runs behind it; its showing byte holds the skip.
    _game_dialog_seams(emu)
    set_money(emu, 2000)
    assert start(emu, 9) is None
    frames(emu, 6)
    assert len(steps(emu)) == 1
    emu.write(TIP_SHOWING, b"\x01")                            # 0x44E6A7
    assert run_game_dialog(emu, 1) == 20                       # the main scene ran 20 frames behind it ...
    assert len(steps(emu)) == 1                                # ... and no step landed
    emu.write(TIP_SHOWING, b"\x00")                            # 0x44E632
    frames(emu, 5)
    assert len(steps(emu)) == 1
    frames(emu, 1)
    assert len(steps(emu)) == 2


def test_without_the_tip_byte_the_game_behind_it_would_step(emu):
    _game_dialog_seams(emu)
    set_money(emu, 2000)
    assert start(emu, 9) is None
    assert run_game_dialog(emu, 1, loops=7) == 7
    assert len(steps(emu)) == 1


def test_not_enough_money_changes_nothing(emu):
    set_money(emu, 1999)
    assert start(emu, 10) == "This costs $2000, and your family has $1999."
    assert state(emu) == (0, 0, 0)
    assert charges(emu) == [] and steps(emu) == [] and records(emu) == []


def test_free_and_guaranteed_cheats_make_it_free(emu):
    emu.call(emu.dll_export("T_SetFree"), (1,))
    assert emu.call(emu.dll_export("T_Price")) == 0
    set_money(emu, 0)
    assert start(emu, 4) is None
    run_out(emu)
    assert charges(emu) == [] and len(steps(emu)) == 2
    assert records(emu)[0] == ["Time Skip", "-1", "Years asked for: 4\nCost: $0\n"]
    assert all(r[2].startswith("Cost: $0\n") for r in records(emu)[1:3])


UNDER_WAY_6 = "A time skip is already under way (6 more years to go). Keep the game running until it is done."


def test_a_bad_number_and_a_second_skip_are_refused(emu):
    set_money(emu, 9000)
    assert start(emu, 0) == "Enter a number of years from 1 to 72."
    assert start(emu, 73) == "Enter a number of years from 1 to 72."
    assert start(emu, 9) is None
    assert start(emu, 9) == "A time skip is already under way (9 more years to go). Keep the game running until it is done."
    frames(emu, 6)
    assert start(emu, 9) == UNDER_WAY_6
    assert charges(emu) == [-2000.0]


def test_no_one_at_home_is_refused_and_stops_a_skip(emu):
    put(emu, 0, home=False)
    set_money(emu, 9000)
    assert start(emu, 9) == "Nobody at home can move forward in time. No money has been deducted."
    put(emu, 0)
    assert start(emu, 9) is None
    frames(emu, 6)
    put(emu, 0, home=False)                                    # everyone left home or died
    frames(emu, 10)
    assert state(emu)[0] == 0 and len(steps(emu)) == 1 and messages(emu) == []
    assert records(emu)[-1] == ["Time Skip", "-1", "Years asked for: 9\nYears lived: 3\n"
                                                   "Ended: stopped early. No one is left at home.\n"]


def test_a_new_family_ends_it(emu):
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)
    emu.call(emu.dll_export("T_Drop"))                         # Start Over, or a new family
    frames(emu, 20)
    assert state(emu)[0] == 0 and len(steps(emu)) == 1 and messages(emu) == []
    assert records(emu)[-1][2] == ("Years asked for: 9\nYears lived: 3\n"
                                   "Ended: stopped early. A new family was started.\n")
    emu.call(emu.dll_export("T_Drop"))                         # nothing under way: nothing written
    assert len(records(emu)) == 3


def test_the_money_a_step_brings_is_capped_like_the_time_warps(emu):
    set_money(emu, 2000)
    emu.gain = 5000.0                                          # salaries far above the cap
    assert start(emu, 4) is None
    frames(emu, 6)                                             # 3 years: $750, then the $2,000 price
    assert money(emu) == 2000 + 750 - 2000
    frames(emu, 6)                                             # 1 year: $250
    assert money(emu) == 750 + 250


def test_without_the_log_nothing_is_written(emu):
    emu.call(emu.dll_export("T_Logs"), (0,))
    set_money(emu, 2000)
    assert start(emu, 2) is None
    run_out(emu)
    assert records(emu) == [] and messages(emu) == ["2 years have passed."]


# ---- the button: VV's checks in VV's order, VV's words and titles (the area 1 spec, 2026-12-11)
def test_the_buttons_label(emu):
    assert emu.wstr(emu.call(emu.dll_export("T_Label"))) == "Choose Time Skip Amount ($2,000)..."
    emu.call(emu.dll_export("T_SetFree"), (1,))
    assert emu.wstr(emu.call(emu.dll_export("T_Label"))) == "Choose Time Skip Amount (free)..."


def click(e, years=0, answers=()):
    e.years = years
    e.answers[:] = list(answers)
    return e.call(e.dll_export("T_Click"))        # 1 when the skip started (the Villager Upgrades window then closes)


def boxes(e):
    return list(zip(e.titles, messages(e)))


def purchase(kind, *lines):
    return [kind, "-1", "".join(line + "\n" for line in lines)]


def test_a_bought_skip_asks_the_years_then_the_price_then_starts(emu):
    set_money(emu, 5000)
    assert click(emu, 6, [1]) == 1                            # OK on the price question: it started
    assert [x[0] for x in emu.log if x[0] in ("years box", "message")] == ["years box", "message", "message"]
    assert boxes(emu) == [
        ("Choose Time Skip Amount", "Do you want to buy Choose Time Skip Amount (6 years) for $2,000?\r\nThe family "
                                    "moves forward 6 years, one Time Warp at a time.\r\nPress OK to confirm, or Cancel."),
        ("Choose Time Skip Amount", "The time skip of 6 years is on its way: the first Time Warp comes once the game "
                                    "has run for a moment. Keep the game running (not paused): a message will say "
                                    "when it is done.")]
    assert emu.styles[0] & 0xF == 1                            # MB_OKCANCEL, OK the default
    assert emu.styles[0] & 0x300 == 0
    assert state(emu) == (1, 6, 0) and charges(emu) == [] and steps(emu) == []    # the tick makes every step
    assert records(emu) == [["Time Skip", "-1", "Years asked for: 6\nCost: $2000\n"]]


def test_one_year_is_said_as_one_year(emu):
    set_money(emu, 5000)
    click(emu, 1, [1])
    assert messages(emu)[0].startswith("Do you want to buy Choose Time Skip Amount (1 year) for $2,000?\r\nThe family "
                                       "moves forward 1 year, one Time Warp")
    assert messages(emu)[1].startswith("The time skip of 1 year is on its way")


def test_paused_is_refused_before_anything_opens(emu):
    emu.w32(emu.gs + SPEED, 1009)
    assert click(emu, 6, [1]) == 0                            # not started: the window stays open
    assert ("years box",) not in emu.log
    assert boxes(emu) == [("Choose Time Skip Amount", "Choose Time Skip Amount is unavailable while the game is "
                                                      "paused. No money has been deducted.")]
    assert records(emu) == [purchase("Purchase refused", "Item: Choose Time Skip Amount", "Price: $2000",
                                     "Charged: nothing", "How: The game is paused.")]


def test_a_skip_under_way_is_not_right_now(emu):
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)
    click(emu, 6, [1])
    assert ("years box",) not in emu.log
    assert boxes(emu) == [("Not right now", UNDER_WAY_6)]
    assert records(emu)[-1] == purchase("Purchase refused", "Item: Choose Time Skip Amount", "Price: $2000",
                                        "Charged: nothing", "How: A time skip is already under way.")


def test_one_more_year_is_said_as_one_year(emu):
    set_money(emu, 9000)
    assert start(emu, 4) is None
    frames(emu, 6)
    click(emu, 6, [1])
    assert messages(emu) == ["A time skip is already under way (1 more year to go). Keep the game running until it "
                             "is done."]


def test_nobody_at_home_is_refused_before_the_years(emu):
    put(emu, 0, home=False)
    click(emu, 6, [1])
    assert ("years box",) not in emu.log
    assert boxes(emu) == [("Choose Time Skip Amount", "Nobody at home can move forward in time. No money has been "
                                                      "deducted.")]
    assert records(emu)[-1][2].endswith("How: Nobody at home can move forward in time.\n")


def test_cancel_on_the_years_or_the_price_charges_nothing(emu):
    set_money(emu, 5000)
    assert click(emu, 0) == 0                                  # Cancel, Esc or the X on the years box
    assert messages(emu) == []                                 # nothing said
    assert click(emu, 6, [2]) == 0                             # Cancel on the price question
    assert state(emu)[0] == 0 and charges(emu) == [] and money(emu) == 5000
    assert records(emu) == [
        purchase("Purchase cancelled", "Item: Choose Time Skip Amount", "Price: $2000", "Charged: nothing",
                 "How: The player pressed Cancel, Esc or the window's X on the years box."),
        purchase("Purchase cancelled", "Item: Choose Time Skip Amount", "Years: 6", "Price: $2000",
                 "Charged: nothing", "How: The player pressed Cancel on the price question.")]


def test_money_is_checked_after_the_price_question(emu):
    set_money(emu, 1500)
    assert click(emu, 6, [1]) == 0
    assert ("years box",) in emu.log
    assert boxes(emu)[1:] == [("Not enough money", "This costs $2000, and your family has $1500.")]
    assert state(emu)[0] == 0 and money(emu) == 1500
    assert records(emu) == [purchase("Purchase refused", "Item: Choose Time Skip Amount", "Years: 6", "Price: $2000",
                                     "Charged: nothing", "How: The family has only $1500.")]


def test_the_invalid_entry_text_is_vvs():
    assert 'MessageTitled(dlg, TR(L"Enter a number of years from 1 to 72."), TR(L"Choose Time Skip Amount"));\n' \
        "                SetFocus(GetDlgItem(dlg, ID_TS_YEARS));\n" \
        "                SendDlgItemMessageW(dlg, ID_TS_YEARS, EM_SETSEL, 0, -1);" in SKIP
    assert "SetDlgItemInt(dlg, ID_TS_YEARS, kTimeSkipMinYears, FALSE);" in SKIP     # pre-filled with 1
    assert "EM_LIMITTEXT, 2, 0" in SKIP                                             # 2 characters


# ---- a Time Warp while a skip runs is refused and logged
def test_a_time_warp_while_a_skip_runs_is_refused(emu):
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)
    before = money(emu)
    emu.call(emu.dll_export("T_WarpClick"))                    # Time Controls' Time Warp
    assert boxes(emu) == [("Not right now", UNDER_WAY_6)]
    assert money(emu) == before and len(steps(emu)) == 1
    assert records(emu)[-1] == purchase("Purchase refused", "Item: Time Warp", "Price: $2000", "Charged: nothing",
                                        "How: A time skip is under way.")
    assert emu.wstr(emu.call(emu.dll_export("T_BuyWarp"))) == ("A time skip is under way. Keep the game running "
                                                                "until it is done.")
    assert money(emu) == before and len(steps(emu)) == 1


def test_a_time_warp_with_no_skip_is_sold_as_before(emu):
    set_money(emu, 9000)
    assert emu.call(emu.dll_export("T_BuyWarp")) == 0
    assert money(emu) == 7000 + 750 * 0 and len(steps(emu)) == 1


# ---- the skip survives a quit (VV's story_queue.inc)
SAVE_PATH = "C:\\Saves\\VF1\\Virtual Families1.ldw"
SKIP_FILE = "C:\\Saves\\VF1\\Virtual Families 1 Patcher Data\\Time Skip\\Virtual Families1.ldw.dat"
OWN_DATA = "C:\\Saves\\VF1\\Virtual Families 1 Patcher\\Save 1\\Data"    # the save's own (save_route.h)


class Files:
    """The DLL's kernel32 file calls answered from a dict (path -> bytes); nothing touches the disk."""

    def __init__(self):
        self.disk, self.dirs, self.handles, self.error, self.next = {}, set(), {}, 0, 0x100

    def install(self, e):
        def create(emu):
            path, disposition = emu.cstr(emu.arg(0)), emu.arg(4)
            if disposition == 3 and path not in self.disk:   # OPEN_EXISTING
                self.error = 2
                return 0xFFFFFFFF, 28
            if disposition == 2:                              # CREATE_ALWAYS
                self.disk[path] = b""
            self.next += 4
            self.handles[self.next] = [path, 0]
            return self.next, 28

        def read(emu):
            h, buf, n, got = emu.arg(0), emu.arg(1), emu.arg(2), emu.arg(3)
            path, pos = self.handles[h]
            data = self.disk[path][pos:pos + n]
            emu.write(buf, data)
            emu.w32(got, len(data))
            self.handles[h][1] += len(data)
            return 1, 20

        def write(emu):
            h, buf, n, done = emu.arg(0), emu.arg(1), emu.arg(2), emu.arg(3)
            self.disk[self.handles[h][0]] += emu.read(buf, n)
            emu.w32(done, n)
            return 1, 20

        def move(emu):
            a, b, flags = emu.cstr(emu.arg(0)), emu.cstr(emu.arg(1)), emu.arg(2)
            if b in self.disk and not flags & 1:
                self.error = 183
                return 0, 12
            self.disk[b] = self.disk.pop(a)
            return 1, 12

        e.imports.update({
            "CreateFileA": create, "ReadFile": read, "WriteFile": write, "CloseHandle": lambda emu: (1, 4),
            "FlushFileBuffers": lambda emu: (1, 4), "MoveFileExA": move,
            "GetFileAttributesA": lambda emu: ((0x80 if emu.cstr(emu.arg(0)) in self.disk else 0xFFFFFFFF), 4),
            "CreateDirectoryA": lambda emu: (self.dirs.add(emu.cstr(emu.arg(0))) or 1, 8),
            "DeleteFileA": lambda emu: (self.disk.pop(emu.cstr(emu.arg(0)), None) and 1 or 1, 4),
            "GetLastError": lambda emu: (self.error, 0), "Sleep": lambda emu: (0, 4),
        })


def fake_state(e, save_path=SAVE_PATH):
    """theGameState with a vtable whose +0xC (the slot's save path) answers `save_path` (SAVE_PATH)."""
    text = e.alloc(len(save_path) + 64)
    e.write(text, save_path.encode() + b"\0")
    code = e.fake_code(b"\xB8" + struct.pack("<I", text) + b"\xC2\x04\x00")   # mov eax, text; ret 4
    vtable = e.alloc(0x40)
    e.w32(vtable + 0xC, code)
    st = e.alloc(0x10)
    e.w32(st, vtable)
    return st


@pytest.fixture
def disk(emu):
    files = Files()
    files.install(emu)
    # the per-save router's questions (native/common/save_route.h) over the same files: a folder made, or one a file
    # is in, is there
    from route_seams import RouteSeams

    def kind_of(path):
        if path in files.disk:
            return "file"
        inside = path + "\\"
        if any(d == path or d.startswith(inside) for d in files.dirs) or any(f.startswith(inside) for f in files.disk):
            return "dir"
        return None
    files.route = RouteSeams(emu, kind_of, lambda code: setattr(files, "error", code),
                             size=lambda path: len(files.disk[path]))
    files.disk[SAVE_PATH] = b"the save the game wrote" * 10
    emu.state = fake_state(emu)
    return files


def fnv(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def skip_file(save: bytes, total, done, left, charged) -> bytes:
    out = bytearray(b"VF1TSKIP" + struct.pack("<II", 1, 56) + struct.pack("<QiiIiII", fnv(save), total, done,
                                                                         len(save), left, charged, 0))
    return bytes(out + struct.pack("<Q", fnv(bytes(out))))


def save(e):
    e.call(e.dll_export("T_AfterSave"), (e.state, 1))


def load(e, slot=1):
    e.call(e.dll_export("T_BeforeLoad"))
    e.call(e.dll_export("T_AfterLoad"), (e.state, slot))


def test_a_saved_skip_goes_on_after_a_quit_with_no_new_charge(emu, disk):
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)                                             # 3 of 9 years, $2,000 charged
    save(emu)
    blob = disk.disk[SKIP_FILE]
    assert blob == skip_file(disk.disk[SAVE_PATH], 9, 3, 6, 1)
    assert set(disk.disk) == {SAVE_PATH, SKIP_FILE}            # the .tmp was swapped in (MoveFileEx)
    assert "C:\\Saves\\VF1\\Virtual Families 1 Patcher Data\\Time Skip" in disk.dirs
    assert disk.disk[SAVE_PATH] == b"the save the game wrote" * 10   # the save is never written
    frames(emu, 6)                                             # 6 of 9 lived, then the game is quit unsaved
    before = len(records(emu))
    load(emu)
    assert state(emu) == (1, 6, 3) and emu.call(emu.dll_export("T_Charged")) == 1
    assert len(records(emu)) == before                         # the log is shut during a load ...
    run_out(emu)
    assert charges(emu) == [-2000.0]                           # never charged again
    assert messages(emu) == ["9 years have passed."]
    assert not any("stopped early" in r[2] for r in records(emu))
    # ... so the skip it brought back is told at the next frame, once (review: a resumed skip left no record)
    resumed = [r for r in records(emu) if "Resumed:" in r[2]]
    assert resumed == [["slot 1: Time Skip", "-1", "Years asked for: 9\nYears lived: 3\nResumed: the time skip resumed "
                                                   "from the save at year 4 of 9. It was paid for before the save, so "
                                                   "nothing more is charged.\n"]]
    assert records(emu).index(resumed[0]) == before


def test_after_the_move_the_skip_is_kept_in_the_saves_own_folder(emu, disk):
    """Save 1\\Data\\Time Skip is there (the player's move made it): the file is written there and read back."""
    disk.dirs.add(OWN_DATA + "\\Time Skip")
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)
    save(emu)
    own = OWN_DATA + "\\Time Skip\\Virtual Families1.ldw.dat"
    assert disk.disk[own] == skip_file(disk.disk[SAVE_PATH], 9, 3, 6, 1) and SKIP_FILE not in disk.disk
    assert not any("Patcher Data" in d for d in disk.dirs)
    frames(emu, 6)
    load(emu)
    assert state(emu) == (1, 6, 3) and emu.call(emu.dll_export("T_Charged")) == 1


def test_a_link_on_the_way_keeps_the_skip_in_the_older_place(emu, disk):
    disk.dirs.add(OWN_DATA + "\\Time Skip")
    disk.route.link(OWN_DATA)
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)
    save(emu)
    assert SKIP_FILE in disk.disk and OWN_DATA + "\\Time Skip\\Virtual Families1.ldw.dat" not in disk.disk
    from route_seams import link_line
    assert disk.route.notes == [link_line(OWN_DATA, SKIP_FILE)]


def test_a_helper_file_that_is_a_link_is_never_written_through(emu, disk):
    """The skip file's ".tmp" in the save's own Time Skip folder is a junction (vf1_route_helper): the file is still
    written in the save's own place, its temporary file in the older place, never opened through the link, and
    vf1fun's log says so in the Python writer's words."""
    from route_seams import helper_line, helper_link
    disk.dirs.add(OWN_DATA + "\\Time Skip")
    own_file = OWN_DATA + "\\Time Skip\\Virtual Families1.ldw.dat"
    own_tmp, created = helper_link(disk.route, disk.dirs.add, own_file)
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)
    save(emu)
    assert own_file in disk.disk and SKIP_FILE not in disk.disk
    assert own_tmp not in created and SKIP_FILE + ".tmp" not in disk.disk
    assert disk.route.notes == [helper_line(own_tmp, SKIP_FILE)]


def test_an_event_mail_helper_file_that_is_a_link_is_never_written_through(emu, disk):
    """The same for event_mail.inc's file in the save's own Event Mail folder."""
    from route_seams import helper_line, helper_link
    disk.dirs.add(OWN_DATA + "\\Event Mail")
    older = "C:\\Saves\\VF1\\Virtual Families 1 Patcher Data\\Event Mail\\Virtual Families1.ldw.dat"
    own_file = OWN_DATA + "\\Event Mail\\Virtual Families1.ldw.dat"
    own_tmp, created = helper_link(disk.route, disk.dirs.add, own_file)
    emu.call(emu.dll_export("T_MailSave"), (emu.state, 1))
    assert disk.disk[own_file][:8] == b"VF1EMAIL" and older not in disk.disk
    assert own_tmp not in created and older + ".tmp" not in disk.disk
    assert disk.route.notes == [helper_line(own_tmp, older)]


@pytest.mark.parametrize("moved", [False, True], ids=["older-layout", "saves-own-folder"])
def test_the_event_mail_file_goes_where_the_router_says(emu, disk, moved):
    """event_mail.inc asks the same router: the older layout until Save 1\\Data\\Event Mail is there."""
    if moved:
        disk.dirs.add(OWN_DATA + "\\Event Mail")
    emu.call(emu.dll_export("T_MailSave"), (emu.state, 1))
    older = "C:\\Saves\\VF1\\Virtual Families 1 Patcher Data\\Event Mail\\Virtual Families1.ldw.dat"
    own = OWN_DATA + "\\Event Mail\\Virtual Families1.ldw.dat"
    written, other = (own, older) if moved else (older, own)
    assert disk.disk[written][:8] == b"VF1EMAIL" and other not in disk.disk
    assert struct.unpack_from("<Q", disk.disk[written], 16)[0] == fnv(disk.disk[SAVE_PATH])


def _deep_save(emu, disk):
    """A save folder of about 205 characters (kids_emu.deep_folder): the save's own path still fits MAX_PATH, the
    patcher's files beside it ("...\\Virtual Families 1 Patcher Data\\<Kind>\\<save>.dat") are past it. The game's
    save is there, and theGameState names it. (that folder, the save's path)"""
    import kids_emu
    folder = kids_emu.deep_folder("C:\\Saves", 205)
    save_path = folder + "\\Virtual Families1.ldw"
    assert len(save_path) < 260
    disk.disk[save_path] = b"the deep save the game wrote" * 10
    emu.state = fake_state(emu, save_path)
    return folder, save_path


def test_a_deep_save_folder_keeps_the_skip(emu, disk):
    """The skip file in a deep save folder (past MAX_PATH): written by its long form (native/common/long_path.h), the
    skip goes on after a load with no new charge, and another family's file is kept aside there; no ANSI file call is
    ever given a path past its limit."""
    folder, save_path = _deep_save(emu, disk)
    skip = folder + "\\Virtual Families 1 Patcher Data\\Time Skip\\Virtual Families1.ldw.dat"
    assert len(skip) > 260
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)                                             # 3 of 9 years, $2,000 charged
    save(emu)
    assert disk.disk[skip] == skip_file(disk.disk[save_path], 9, 3, 6, 1)
    assert set(disk.disk) == {SAVE_PATH, save_path, skip}      # the .tmp was swapped in (MoveFileEx)
    frames(emu, 6)
    load(emu)
    assert state(emu) == (1, 6, 3) and emu.call(emu.dll_export("T_Charged")) == 1
    other = skip_file(b"an older save" * 10, 9, 3, 6, 1)
    disk.disk[skip] = other
    load(emu)
    assert skip not in disk.disk and disk.disk[skip[:-4] + ".unreadable-1.dat"] == other   # kept aside
    assert not emu.too_long, emu.too_long
    assert {"CreateFileW", "MoveFileExW"} <= {call[0] for call in emu.long_calls}


def test_a_deep_save_folder_keeps_the_event_mail(emu, disk):
    """The Event Mail file in a deep save folder (past MAX_PATH, its folder past CreateDirectoryA's limit too): written
    by its long form, its e-mail comes back at the next load, and a damaged file is kept aside there; no ANSI file call
    is ever given a path past its limit."""
    folder, save_path = _deep_save(emu, disk)
    mail = folder + "\\Virtual Families 1 Patcher Data\\Event Mail\\Virtual Families1.ldw.dat"
    assert len(mail) > 260
    emu.call(emu.dll_export("T_MailSave"), (emu.state, 1))
    assert disk.disk[mail][:8] == b"VF1EMAIL"
    assert struct.unpack_from("<Q", disk.disk[mail], 16)[0] == fnv(disk.disk[save_path])
    assert set(disk.disk) == {SAVE_PATH, save_path, mail}
    emu.seam(0x424030, lambda e: (0, 4))                       # the computer's e-mails: none of the game's own waits
    emu.seam(0x424500, lambda e: (0, 4))                       # ... and the picked one goes back on it
    assert emu.call(emu.dll_export("T_MailLoad"), (emu.state, 1)) == 1
    disk.disk[mail] = b"not an e-mail file"
    assert emu.call(emu.dll_export("T_MailLoad"), (emu.state, 1)) == 0
    assert mail not in disk.disk and disk.disk[mail[:-4] + ".unreadable-1.dat"] == b"not an e-mail file"
    assert not emu.too_long, emu.too_long
    assert {"CreateDirectoryW", "CreateFileW", "MoveFileExW"} <= {call[0] for call in emu.long_calls}


MAIL_FILE = "C:\\Saves\\VF1\\Virtual Families 1 Patcher Data\\Event Mail\\Virtual Families1.ldw.dat"
KNOWN, UNKNOWN = (1, 1, 2000), (1, 999, 700)


def mail_file(save: bytes, items) -> bytes:
    """The Event Mail file event_mail.inc writes (EvMailEncode)."""
    out = b"VF1EMAIL" + struct.pack("<II", 1, 36 + 12 * len(items) + 8) + struct.pack("<Q", fnv(save))
    out += struct.pack("<III", 0, len(items), len(save)) + b"".join(struct.pack("<iii", *item) for item in items)
    return out + struct.pack("<Q", fnv(out))


@pytest.mark.parametrize("other, gives", [(True, 2700), (False, 700)], ids=["another-saves-file", "unknown-entry"])
def test_an_email_refund_waits_for_the_family_in_play_and_a_save_that_holds_it(emu, disk, other, gives):
    """The game loads slots 1-5 at startup to read their names, then the current one. The first load used to set the
    file aside (or write it without the unknown entry) and give the money back in memory only, so the next load lost
    the money and the e-mails. Now the money comes once the family is in play, and the file goes only at a save."""
    emu.seam(0x424030, lambda e: (0, 4))
    emu.seam(0x424500, lambda e: (0, 4))
    mail_load = lambda: emu.call(emu.dll_export("T_MailLoad"), (emu.state, 1))
    mail_save = lambda: emu.call(emu.dll_export("T_MailSaveNow"), (emu.state, 1))
    data = mail_file(b"an older save" if other else disk.disk[SAVE_PATH], [KNOWN, UNKNOWN])
    disk.disk[MAIL_FILE] = data
    before = dict(disk.disk)
    set_money(emu, 5000)
    for _ in range(2):                                         # the startup scan, then the family itself
        assert mail_load() == (0 if other else 1)
        assert money(emu) == 5000 and disk.disk == before
    mail_save()                                                # a save before the first frame does not hold the money
    assert disk.disk == before
    emu.call(emu.dll_export("T_MailTick"))
    emu.call(emu.dll_export("T_MailTick"))
    assert money(emu) == 5000 + gives and disk.disk == before
    set_money(emu, 5000)                                       # closed without a save: the balance is the save's,
    mail_load()                                                # and the money comes again
    emu.call(emu.dll_export("T_MailTick"))
    assert money(emu) == 5000 + gives
    disk.disk[SAVE_PATH] = b"the save with the money"
    mail_save()
    if other:
        assert MAIL_FILE not in disk.disk and disk.disk[MAIL_FILE[:-4] + ".unreadable-1.dat"] == data
    else:
        assert disk.disk[MAIL_FILE] == mail_file(disk.disk[SAVE_PATH], [KNOWN])
    mail_load()
    emu.call(emu.dll_export("T_MailTick"))
    assert money(emu) == 5000 + gives                          # never twice


def test_an_email_file_that_cannot_be_moved_gives_nothing_back(emu, disk):
    """It would be paid again at every load: it is kept as it is, and nothing is given back."""
    disk.disk[MAIL_FILE] = data = mail_file(b"an older save", [KNOWN])
    create = emu.imports["CreateFileA"]
    emu.imports["CreateFileA"] = lambda e: (0xFFFFFFFF, 28) if e.arg(1) == 0x10000 else create(e)   # DELETE refused
    set_money(emu, 5000)
    emu.call(emu.dll_export("T_MailLoad"), (emu.state, 1))
    emu.call(emu.dll_export("T_MailTick"))
    emu.call(emu.dll_export("T_MailSaveNow"), (emu.state, 1))
    assert money(emu) == 5000 and disk.disk[MAIL_FILE] == data


def test_a_skip_saved_before_its_first_step_charges_once_then(emu, disk):
    set_money(emu, 9000)
    assert start(emu, 4) is None
    save(emu)
    assert disk.disk[SKIP_FILE] == skip_file(disk.disk[SAVE_PATH], 4, 0, 4, 0)
    load(emu)
    assert state(emu) == (1, 4, 0) and emu.call(emu.dll_export("T_Charged")) == 0
    run_out(emu)
    assert charges(emu) == [-2000.0]
    assert [r[2] for r in records(emu) if "Resumed:" in r[2]] == [
        "Years asked for: 4\nYears lived: 0\nResumed: the time skip resumed from the save at year 1 of 4. Its price is "
        "charged with its first step.\n"]


def test_another_family_in_the_slot_ends_it_with_a_record(emu, disk):
    disk.disk[SKIP_FILE] = skip_file(b"an older save" * 10, 9, 3, 6, 1)
    load(emu)
    assert state(emu)[0] == 0
    assert SKIP_FILE not in disk.disk                          # kept aside, never deleted
    assert disk.disk[SKIP_FILE[:-4] + ".unreadable-1.dat"] == skip_file(b"an older save" * 10, 9, 3, 6, 1)
    assert records(emu) == []                                  # the log is shut during a load ...
    frames(emu, 1)                                             # ... so it is written at the next frame
    assert records(emu) == [["slot 1: Time Skip", "-1", "Years asked for: 9\nYears lived: 3\nEnded: stopped early. "
                                                        "Another family or another version of this save was "
                                                        "loaded.\n"]]
    frames(emu, 5)
    assert len(records(emu)) == 1                              # once


def test_a_skip_never_saved_ends_when_a_save_is_loaded(emu, disk):
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)
    load(emu)
    assert state(emu)[0] == 0
    frames(emu, 1)
    assert records(emu)[-1] == ["slot 1: Time Skip", "-1", "Years asked for: 9\nYears lived: 3\nEnded: stopped "
                                                           "early. A save was loaded before it was done.\n"]


def test_a_save_with_no_skip_says_so(emu, disk):
    set_money(emu, 9000)
    assert start(emu, 3) is None
    save(emu)
    run_out(emu)
    save(emu)                                                  # done: the file now holds no skip
    assert disk.disk[SKIP_FILE] == skip_file(disk.disk[SAVE_PATH], 0, 0, 0, 0)
    load(emu)
    assert state(emu)[0] == 0


def test_no_file_is_made_for_a_family_that_never_skipped(emu, disk):
    save(emu)
    assert set(disk.disk) == {SAVE_PATH}


@pytest.mark.parametrize("damage", ["checksum", "short", "done without charge", "left too many"])
def test_a_damaged_file_is_kept_aside_and_never_used(emu, disk, damage):
    blob = bytearray(skip_file(disk.disk[SAVE_PATH], 9, 3, 6, 1))
    if damage == "checksum":
        blob[30] ^= 1
    elif damage == "short":
        blob = blob[:40]
    else:
        body = bytearray(skip_file(disk.disk[SAVE_PATH], 9, 3, 6, 0) if damage == "done without charge"
                         else skip_file(disk.disk[SAVE_PATH], 9, 3, 7, 1))
        blob = body
    disk.disk[SKIP_FILE] = bytes(blob)
    load(emu)
    assert state(emu)[0] == 0
    assert SKIP_FILE not in disk.disk and disk.disk[SKIP_FILE[:-4] + ".unreadable-1.dat"] == bytes(blob)
    frames(emu, 1)
    assert records(emu) == []

