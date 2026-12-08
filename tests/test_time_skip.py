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
    assert 'TR(L"Choose Time Skip Amount: 1-72 years (%s)")' in PAGES
    assert "    TimeSkipTick();" in FEATURES                     # every main-scene frame
    # dropped on a load and on Start Over / a new family, before the game's own
    assert "GameStateLoad(void *state, void *, int slot) {\n    TimeSkipDrop();" in FEATURES
    assert "GameStateInitWrapper(void *state, void *) {\n    TimeSkipDrop();" in FEATURES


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
                                         (SKIP, 'TR_N(L"Choose Time Skip Amount"')])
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
static void __cdecl TEvent(int, int, int, int) {}
extern "C" __declspec(dllexport) void __cdecl T_SetFree(int on) { gFreeCheats = on != 0; }
extern "C" __declspec(dllexport) void __cdecl T_Logs(int on) {
    LogsEvent = on ? &TEvent : 0;
    LogsRecord = on ? &TRecord : 0;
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
        return 1, 16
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
        "GetTickCount": lambda emu: (emu.tick, 0),
        "GetLastError": lambda emu: (0, 0),
    })
    e.dyn_procs["QueryActCtxW"] = lambda emu: (1, 28)
    e.dyn_procs["FindActCtxSectionStringW"] = lambda emu: (0, 20)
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
    assert records(emu) == [["Time Warp", "-1", "Cost: $2000\nAge units added: 60 (3 years)\n"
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
    assert messages(emu) == ["Time Skip: 10 years have passed."]
    recs = records(emu)
    assert [r[2].splitlines()[1] for r in recs[:4]] == ["Age units added: 60 (3 years)"] * 3 + \
        ["Age units added: 20 (1 year)"]
    assert [r[2].splitlines()[0] for r in recs[:4]] == ["Cost: $2000", "Cost: $0", "Cost: $0", "Cost: $0"]
    assert recs[3][2].endswith("(years 10 to 10 of 10)\n")
    assert recs[4] == ["Time Skip", "-1", "Years asked for: 10\nYears lived: 10\nEnded: finished\n"]


@pytest.mark.parametrize("years, text", [(1, "Time Skip: 1 year has passed."), (2, "Time Skip: 2 years have passed.")])
def test_a_short_skip_says_so(emu, years, text):
    set_money(emu, 5000)
    assert start(emu, years) is None
    run_out(emu)
    assert messages(emu) == [text] and len(steps(emu)) == 1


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
    assert messages(emu) == ["Choose Time Skip Amount costs $2000, the same as the Time Warp. Your family no longer "
                             "has enough money, so the time skip did not start. Nothing was charged."]
    assert records(emu) == [["Time Skip", "-1", "Years asked for: 6\nYears lived: 0\nEnded: stopped before the "
                                                "first step: not enough money, nothing was charged\n"]]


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
    assert start(emu, 10) == "You don't have enough money for that."
    assert state(emu) == (0, 0, 0)
    assert charges(emu) == [] and steps(emu) == [] and records(emu) == []


def test_free_and_guaranteed_cheats_make_it_free(emu):
    emu.call(emu.dll_export("T_SetFree"), (1,))
    assert emu.call(emu.dll_export("T_Price")) == 0
    set_money(emu, 0)
    assert start(emu, 4) is None
    run_out(emu)
    assert charges(emu) == [] and len(steps(emu)) == 2
    assert all(r[2].startswith("Cost: $0\n") for r in records(emu)[:2])


def test_a_bad_number_and_a_second_skip_are_refused(emu):
    set_money(emu, 9000)
    assert start(emu, 0) == "Enter a number of years from 1 to 72."
    assert start(emu, 73) == "Enter a number of years from 1 to 72."
    assert start(emu, 9) is None
    assert start(emu, 9) == "A time skip is already under way. Keep the game running until it is done."
    frames(emu, 6)
    assert start(emu, 9) == "A time skip is already under way. Keep the game running until it is done."
    assert charges(emu) == [-2000.0]


def test_no_one_at_home_is_refused_and_stops_a_skip(emu):
    put(emu, 0, home=False)
    set_money(emu, 9000)
    assert start(emu, 9) == "There is no one at home to move forward in time."
    put(emu, 0)
    assert start(emu, 9) is None
    frames(emu, 6)
    put(emu, 0, home=False)                                    # everyone left home or died
    frames(emu, 10)
    assert state(emu)[0] == 0 and len(steps(emu)) == 1 and messages(emu) == []
    assert records(emu)[-1] == ["Time Skip", "-1", "Years asked for: 9\nYears lived: 3\n"
                                                   "Ended: stopped early: no one is left at home\n"]


def test_a_load_or_a_new_family_drops_the_rest(emu):
    set_money(emu, 9000)
    assert start(emu, 9) is None
    frames(emu, 6)
    emu.call(emu.dll_export("T_Drop"))
    frames(emu, 20)
    assert state(emu)[0] == 0 and len(steps(emu)) == 1 and messages(emu) == []
    assert records(emu)[-1][2] == ("Years asked for: 9\nYears lived: 3\n"
                                   "Ended: stopped early: another save was loaded or a new family started\n")
    emu.call(emu.dll_export("T_Drop"))                         # nothing under way: nothing written
    assert len(records(emu)) == 2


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
    assert records(emu) == [] and messages(emu) == ["Time Skip: 2 years have passed."]
