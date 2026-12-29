"""The Details screen's Upgrades button (setting DetailsUpgrades; native/vf1fun/details_upgrades.inc) and Head Look
(vf1headlook.dll). Nothing here starts the game.

* the patch row: on in Default Patches and Owner's Defaults (as the Virtual Villagers patcher's Origins-exclusive
  row), its file, its dependencies in bold;
* with the vanilla game (VF1_VANILLA_DIR): vf1headlook_sites.h's three pins are the vanilla exe's bytes, the only
  three compares of the age with 900 units, and none overlaps a vf1gender splice;
* a harness built with MSVC includes native/vf1fun/vf1fun.cpp and runs the rows' rules on a stand-in villager record:
  Grant Youth's floors (5, and 18 for a grown-up; never older), Set Age to 18, the pregnancy's start moved with the
  age, Grant Running (the like into a free place, the dislike removed, full likes), and the buy flow with the
  question, the money and the charge stood in for: Cancel and not enough money change and charge nothing, OK charges
  the price once. Change Appearance asks VV's price question before its window opens (Cancel opens nothing and is
  logged); its OK charges once only when the head, body or head look changed; Cancel (the window closed) writes
  nothing; a skin tone change alone is free. The head look's Random (Young or Old), Reset to birth tone (through
  VF1Skin_Get only) and VV's "Original look not known" words. Both windows' templates hold every control inside them;
* vf1headlook.dll builds with /W4 /WX.

It needs the Visual Studio 2026 toolchain (vcvars32.bat) for the native parts, so those skip elsewhere."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tests"))

from test_family_history import VCVARS, vanilla_exe  # noqa: E402
from test_looks import _file_offset, _pins as _gender_pins  # noqa: E402

NATIVE = ROOT / "native"
INC = NATIVE / "vf1fun" / "details_upgrades.inc"
SITES = NATIVE / "vf1headlook" / "vf1headlook_sites.h"
HEADLOOK = NATIVE / "vf1headlook" / "vf1headlook.cpp"

SKIP_WITHOUT_TOOLCHAIN = pytest.mark.skipif(
    os.name != "nt" or not VCVARS.is_file(), reason="needs the MSVC toolchain (vcvars32.bat) on Windows")


# ===================================================================== the patcher side
def _row() -> dict:
    rows = {s["id"]: s for s in json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))["settings"]}
    return rows["DetailsUpgrades"]


def test_the_row_is_on_in_both_defaults_like_vvs():
    row = _row()
    assert row["label"] == "Upgrades Button on the Details Screen"
    assert row["default"] is True and row["category"] == "main"
    assert row["files"] == [{"source": "vf1headlook.dll", "target": "Virtual Families 1 Patcher Files/vf1headlook.dll"}]
    desc = row["description"]
    assert ("**The skin tone row needs Skin Tones; Reset to original needs Original Looks; Change sex... and Gender "
            "presentation need Change Sex and Gender Presentation; Choose Time Skip Amount needs Time Controls.**") in desc
    assert "and Choose Time Skip Amount moves the whole family forward 1 to 72 years" in desc
    assert "Grant Running to All Family Members ($1,000,000" in desc and "All Family Members are Exactly 18 ($1,000,000)" in desc
    for words in ("Grant Youth ($50,000", "Grant Running ($40,000", "Set Age to 18 ($50,000", "Change Appearance ($5,000",
                  "Cancel changes nothing", "Family History log", "Prices slider", "Free and Guaranteed Cheats"):
        assert words in desc, words
    import vf1_patcher_gui as gui
    assert "DetailsUpgrades" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS


def test_vf1fun_installs_the_button_and_loads_head_look():
    fun = (NATIVE / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    assert '#include "details_upgrades.inc"' in fun
    at = fun.index('SettingOn(L"DetailsUpgrades", true)')
    assert "InstallDetailsUpgrades();" in fun[at:at + 300] and "LoadHeadLookCompanion();" in fun[at:at + 300]
    inc = INC.read_text(encoding="utf-8")
    assert 'LoadLooksCompanion(L"vf1headlook.dll", "VF1HeadLook_Startup")' in inc
    # the Details screen's vtable: its Activate and HandleMessage slots, both or neither
    assert "(unsigned *)0x4B7288" in inc and "DetailsActivateSlot = 9" in inc
    assert "HookVtableSlot(DetailsVtable + StoreHandleMessageSlot" in inc
    # VV1's words and prices
    assert "BuyQuestionText(text, 600, Tr(kDuRows[row].name), cost);" in inc       # VV's question, CR LF (vf1fun.cpp)
    for words in ("Press ESC to exit this menu.",
                  "Warning: This will change the family member's head genetics.", "%ls completed.",
                  "Not enough money.", "No changes were needed. No money has been deducted."):
        assert words in inc, words
    assert re.findall(r'TR_N\(L"([^"]+)"\), TR_N\(L"[^"]+"\), (\d+),\s+DU_ICON_\w+ \}', inc) == \
        [("Grant Youth", "50000"), ("Grant Running", "40000"), ("Set Age to 18", "50000"), ("Change Appearance", "5000"),
         ("Grant Running to All Family Members", "1000000"), ("All Family Members are Exactly 18", "1000000"),
         ("Change Appearance for All", "450000")]
    # every upgrade is logged, with its price
    assert inc.count("DuLog(") >= 4 and 'LOG_EN(L"Cost: $%d\\n")' in inc
    for bad in ("(TEST)", "C:\\\\", "OutputDebugString"):
        assert bad not in inc


def test_head_look_is_a_looks_file_and_the_transparency_log_names_it():
    import vf1_looks_files as lf
    assert ("Head Look", "VFP HEAD LOOK 1") in lf.KINDS
    src = HEADLOOK.read_text(encoding="utf-8")
    assert 'static Store gStore = { "Head Look", "VFP HEAD LOOK 1", 1 };' in src
    log = (ROOT / "release" / "Transparency Log.txt").read_text(encoding="utf-8")
    assert "vf1headlook.dll" in log and "Head Look - Save <N>.dat" in log
    bat = (NATIVE / "build_headlook.bat").read_text(encoding="utf-8")
    assert "vf1headlook\\vf1headlook.cpp" in bat and "/W4 /WX" in bat


# ===================================================================== the sites
def _head_pins() -> list[tuple[str, int, bytes, int]]:
    text = SITES.read_text(encoding="utf-8")
    arrays = {m.group(1): bytes(int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", m.group(2)))
              for m in re.finditer(r"static const unsigned char (\w+)\[\] = \{([^}]*)\};", text)}
    out = []
    for m in re.finditer(r'\{ "(\w+)", 0x([0-9A-F]+)u, (\d+)u, (\w+), (\d+)u \}', text):
        name, va, n, arr, splice = m.groups()
        assert len(arrays[arr]) == int(n), name
        out.append((name, int(va, 16), arrays[arr], int(splice)))
    return out


def test_the_three_splices_are_the_age_compares_and_the_stubs_use_their_registers():
    pins = _head_pins()
    assert [p[0] for p in pins] == ["dv_age", "portrait_age", "event_age"]
    for name, va, data, splice in pins:
        assert splice == 10 and data[:2] in (b"\x81\xBE", b"\x81\xBB")      # cmp dword [esi/ebx+disp32], imm32
        assert data[2:10] == b"\x34\x2A\x00\x00\x84\x03\x00\x00", name      # +2A34h (the age), 384h
    # what follows each compare leaves the flags for the setl / jl
    assert pins[0][2][10:] == b"\x89\x7C\x24\x24\x0F\x9C" and pins[2][2][10:] == b"\x89\x6C\x24\x10\x0F\x9C"
    assert pins[1][2][10:] == b"\x5D\x7C\x10"
    src = HEADLOOK.read_text(encoding="utf-8")
    for start, end, push in (("void StubDrawVillager()", "void StubPortrait()", "push esi"),
                             ("void StubPortrait()", "void StubEvent()", "push ebx"),
                             ("void StubEvent()", "static bool HeadPinsMatch()", "push esi")):
        assert push in src[src.index(start):src.index(end)]
    assert src.count("cmp gDrawn, HEADLOOK_OLD_UNITS") == 3


def test_every_head_pin_is_the_vanilla_exes_and_clear_of_gender_presentation():
    exe = vanilla_exe().read_bytes()
    for name, va, data, _ in _head_pins():
        at = _file_offset(exe, va)
        assert exe[at:at + len(data)] == data, name
    # the only three compares of the age with 900 units in the executable
    assert len(re.findall(re.escape(b"\x34\x2A\x00\x00\x84\x03\x00\x00"), exe)) == 3
    for name, va, data, _ in _head_pins():
        for gname, gva, _, off, length in _gender_pins():
            assert va + 10 <= gva + off or gva + off + length <= va, (name, gname)


# ===================================================================== the rules, in a harness
HARNESS = r'''
#include "@SOURCE@"

static int gFail;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); ++gFail; } } while (0)

static float gMoney;
static int gCharged, gCharges, gAsks, gAnswer, gHeadSets, gWritten, gToneSets;
static wchar_t gLastText[600];
static float MoneyStub() { return gMoney; }
static void ChargeStub(int price) { gCharged += price; ++gCharges; gMoney -= (float)price; }
static int AskStub(HWND, const wchar_t *text, UINT flags) {
    wcscpy_s(gLastText, 600, text);
    ++gAsks;
    return (flags & 0xF) == MB_OKCANCEL ? gAnswer : IDOK;
}
static int gHeadSetResult = 1;
static int HeadSetStub(int, int) { ++gHeadSets; return gHeadSetResult; }
static void WrittenStub(int, int, int) { ++gWritten; }
static int ToneSetStub(int, int) { ++gToneSets; return 1; }
static int gPresentSets, gPresentResult = 1, gPresentOn = -1;
static int PresentSetStub(int, int on) { ++gPresentSets; gPresentOn = on; return gPresentResult; }
static int gBirth, gDialogs;
static int __cdecl SkinGetStub(int, int *tone, int *birth) { *tone = 1; *birth = gBirth; return 1; }
static INT_PTR DialogStub(HWND) { ++gDialogs; return IDCANCEL; }
static void Reset() {
    gCharged = gCharges = gAsks = gHeadSets = gWritten = gToneSets = gPresentSets = gDialogs = 0; gPresentOn = -1;
    gLastText[0] = 0;
}

static unsigned char *NewRecord(int age) {
    unsigned char *v = (unsigned char *)calloc(1, 0x145FC);
    *(int *)(v + 0x2A34) = age;
    for (int s = 0; s < 3; ++s) { ((int *)(v + 0x13620))[s] = -1; ((int *)(v + 0x1362C))[s] = -1; }
    return v;
}

static int Rules() {
    // Grant Youth: 35 years (700 units) younger; floors 5 (100) and, for a grown-up, 18 (360); never older
    CHECK(DuYouthTarget(1500, true) == 800, "1500 grown");
    CHECK(DuYouthTarget(1000, true) == 360, "1000 grown: %d", DuYouthTarget(1000, true));
    CHECK(DuYouthTarget(1000, false) == 300, "1000 child");
    CHECK(DuYouthTarget(800, false) == 100, "800 child: %d", DuYouthTarget(800, false));
    CHECK(DuYouthTarget(360, true) == 360 && DuYouthTarget(380, true) == 360, "grown at 18");
    CHECK(DuYouthTarget(90, false) == 90 && DuYouthTarget(100, false) == 100, "a child under 5 is never aged up");
    unsigned char *v = NewRecord(1000);
    DuWho who = { v, 0, true, true };
    CHECK(DuPreflight(DU_YOUTH, who, 29, 29) == DU_GO, "youth 1000");
    *(int *)(v + 0x2A34) = 360;
    CHECK(DuPreflight(DU_YOUTH, who, 29, 29) == DU_NO_CHANGE, "youth at 18 grown");
    CHECK(DuPreflight(DU_AGE18, who, 29, 29) == DU_NO_CHANGE, "age 18 at 18");
    DuWho dead = { v, 0, false, true };
    CHECK(DuPreflight(DU_AGE18, dead, 29, 29) == DU_NOT_LIVING, "dead");
    DuWho nobody = { 0, -1, false, false };
    CHECK(DuPreflight(DU_YOUTH, nobody, 29, 29) == DU_NOT_LIVING, "nobody");
    // the age is moved: a pregnancy's start moves with it, never below 1
    *(int *)(v + 0x2A34) = 1000; *(int *)(v + 0x2AF8) = 900;
    DuApply(DU_AGE18, who, 29, 29);
    CHECK(*(int *)(v + 0x2A34) == 360 && *(int *)(v + 0x2AF8) == 260, "age 18: %d, conceived %d",
          *(int *)(v + 0x2A34), *(int *)(v + 0x2AF8));
    *(int *)(v + 0x2A34) = 1000; *(int *)(v + 0x2AF8) = 100;
    DuApply(DU_YOUTH, who, 29, 29);
    CHECK(*(int *)(v + 0x2A34) == 360 && *(int *)(v + 0x2AF8) == 1, "youth clamp: conceived %d", *(int *)(v + 0x2AF8));
    *(int *)(v + 0x2A34) = 1000; *(int *)(v + 0x2AF8) = 0;
    DuApply(DU_YOUTH, who, 29, 29);
    CHECK(*(int *)(v + 0x2AF8) == 0, "not pregnant stays not pregnant");
    // Grant Running: the like into a free place, the dislike removed
    int *likes = (int *)(v + 0x13620), *dislikes = (int *)(v + 0x1362C);
    likes[0] = 3; dislikes[1] = 29;
    CHECK(DuPreflight(DU_RUNNING, who, 29, 29) == DU_GO, "running go");
    DuApply(DU_RUNNING, who, 29, 29);
    CHECK(likes[0] == 3 && likes[1] == 29 && likes[2] == -1 && dislikes[1] == -1, "running applied");
    CHECK(DuPreflight(DU_RUNNING, who, 29, 29) == DU_NO_CHANGE, "already likes running");
    likes[1] = 4; likes[2] = 5; dislikes[0] = 29;
    CHECK(DuPreflight(DU_RUNNING, who, 29, 29) == DU_NO_SLOT_DISLIKE_REMOVED, "full, dislike");
    dislikes[0] = -1;
    CHECK(DuPreflight(DU_RUNNING, who, 29, 29) == DU_NO_SLOT, "full");
    CHECK(DuPreflight(DU_RUNNING, who, -1, -1) == DU_NO_SLOT, "the game has no running");
    free(v);
    printf("rules: ok\n");
    return gFail ? 1 : 0;
}

static int Buy() {
    gDuMoneyNow = MoneyStub; gDuCharge = ChargeStub; gDuAsk = AskStub;
    gFreeCheats = false;
    unsigned char *v = NewRecord(1000);
    DuWho who = { v, -1, true, true };   // slot -1: nothing is logged in the harness
    // Cancel: nothing written, nothing charged
    Reset(); gMoney = 100000; gAnswer = IDCANCEL;
    CHECK(DuBuyRowWith(0, DU_AGE18, who, 29, 29) == DU_ASKED_NO, "cancel status");
    CHECK(*(int *)(v + 0x2A34) == 1000 && gCharges == 0 && gAsks == 1, "cancel changed something");
    CHECK(wcsstr(gLastText, L"Do you want to buy Set Age to 18 for $50,000?") != 0, "question: %ls", gLastText);
    // not enough money: nothing written, nothing charged
    Reset(); gMoney = 49999; gAnswer = IDOK;
    CHECK(DuBuyRowWith(0, DU_AGE18, who, 29, 29) == DU_POOR, "poor status");
    CHECK(*(int *)(v + 0x2A34) == 1000 && gCharges == 0 && wcscmp(gLastText, L"Not enough money.") == 0, "poor");
    // OK: written, charged once
    Reset(); gMoney = 60000;
    CHECK(DuBuyRowWith(0, DU_AGE18, who, 29, 29) == DU_DONE, "ok status");
    CHECK(*(int *)(v + 0x2A34) == 360 && gCharges == 1 && gCharged == 50000, "ok: age %d, charged %d", *(int *)(v + 0x2A34), gCharged);
    CHECK(wcscmp(gLastText, L"Set Age to 18 completed.") == 0, "done text: %ls", gLastText);
    // nothing to change: no question, no charge
    Reset();
    CHECK(DuBuyRowWith(0, DU_AGE18, who, 29, 29) == DU_NO_CHANGE && gCharges == 0 && gAsks == 1, "no change");
    CHECK(DuBuyRowWith(0, DU_YOUTH, who, 29, 29) == DU_NO_CHANGE && gCharges == 0, "youth at 18");
    // Grant Running for $40,000
    Reset(); gMoney = 40000;
    CHECK(DuBuyRowWith(0, DU_RUNNING, who, 29, 29) == DU_DONE && gCharged == 40000 && ((int *)(v + 0x13620))[0] == 29,
          "running bought");
    // full likes with the dislike: the dislike removed free
    int *likes = (int *)(v + 0x13620), *dislikes = (int *)(v + 0x1362C);
    likes[0] = 1; likes[1] = 2; likes[2] = 3; dislikes[2] = 29;
    Reset(); gMoney = 100000;
    CHECK(DuBuyRowWith(0, DU_RUNNING, who, 29, 29) == DU_NO_SLOT_DISLIKE_REMOVED && dislikes[2] == -1 && gCharges == 0,
          "dislike removed free");
    // Free and Guaranteed Cheats: free, and the price shows $0
    gFreeCheats = true;
    Reset(); gMoney = 0; *(int *)(v + 0x2A34) = 1500;
    CHECK(DuBuyRowWith(0, DU_YOUTH, who, 29, 29) == DU_DONE && *(int *)(v + 0x2A34) == 800 && gCharged == 0, "free youth");
    gFreeCheats = false;
    // money words
    wchar_t m[48];
    DuMoney(m, 48, 5000); CHECK(!wcscmp(m, L"$5,000"), "%ls", m);
    DuMoney(m, 48, 1234567); CHECK(!wcscmp(m, L"$1,234,567"), "%ls", m);
    DuMoney(m, 48, 0); CHECK(!wcscmp(m, L"$0"), "%ls", m);
    free(v);
    printf("buy: ok\n");
    return gFail ? 1 : 0;
}

static int Pick() {
    gDuMoneyNow = MoneyStub; gDuCharge = ChargeStub; gDuAsk = AskStub;
    gDuHeadSet = HeadSetStub; gDuLookWritten = WrittenStub; gDuToneSet = ToneSetStub; gDuPresentSet = PresentSetStub;
    gFreeCheats = false;
    unsigned char *v = NewRecord(700);
    *(int *)(v + 0x2A60) = 4; *(int *)(v + 0x2A64) = 7;
    DuPick p = {};
    p.who.v = v; p.who.slot = -1; p.who.living = true;
    p.head = p.head0 = 4; p.body = p.body0 = 7; p.look = p.look0 = DU_LOOK_AUTO; p.toneOffered = true; p.tone = p.tone0 = 3;
    p.genderOffered = true; p.present = p.present0 = 0;
    // nothing changed: nothing charged or written
    Reset(); gMoney = 10000;
    CHECK(DuPickCommit(p) == DU_NO_CHANGE && gCharges == 0 && gWritten == 0 && gHeadSets == 0 && gToneSets == 0 &&
          gPresentSets == 0, "unchanged");
    // only the skin tone: free
    p.tone = 5; Reset();
    CHECK(DuPickCommit(p) == DU_DONE && gCharges == 0 && gToneSets == 1 && gWritten == 0, "tone only");
    p.tone = p.tone0 = 5;
    // the drawn sex: the kept one, or the other with Gender presentation
    p.sex = 1; CHECK(DuDrawnFemale(p), "a woman"); p.present = 1; CHECK(!DuDrawnFemale(p), "a woman shown as a man");
    p.sex = 0; CHECK(DuDrawnFemale(p), "a man shown as a woman"); p.present = 0; CHECK(!DuDrawnFemale(p), "a man");
    // only Gender presentation: kept (and logged by looks_page.inc) on OK, free
    p.present = 1; Reset(); gMoney = 0;
    CHECK(DuPickCommit(p) == DU_DONE && gCharges == 0 && gPresentSets == 1 && gPresentOn == 1 && gWritten == 0,
          "presentation only: %d sets, %d charges", gPresentSets, gCharges);
    p.present0 = 1;
    // refused by vf1gender.dll: nothing of it changed
    p.present = 0; gPresentResult = 0; Reset();
    CHECK(DuPickCommit(p) == DU_NO_CHANGE && p.present == 1 && gCharges == 0, "presentation refused");
    gPresentResult = 1;
    // not offered (the row off): never written
    p.genderOffered = false; p.present = 0; Reset();
    CHECK(DuPickCommit(p) == DU_NO_CHANGE && gPresentSets == 0, "presentation not offered");
    p.genderOffered = true; p.present = p.present0 = 0;
    // head and body: written and charged once
    p.head = 9; p.body = 2; Reset(); gMoney = 10000;
    CHECK(DuPickCommit(p) == DU_DONE && gCharges == 1 && gCharged == 5000 && gWritten == 1, "looks: %d charges", gCharges);
    CHECK(*(int *)(v + 0x2A60) == 9 && *(int *)(v + 0x2A64) == 2, "head/body not written");
    p.head0 = 9; p.body0 = 2;
    // the head look alone is charged (VV1), kept by Head Look; the record is not written
    p.look = DU_LOOK_OLD; Reset(); gMoney = 10000;
    CHECK(DuPickCommit(p) == DU_DONE && gCharges == 1 && gHeadSets == 1 && gWritten == 0, "head look");
    p.look0 = DU_LOOK_OLD;
    // the head look could not be kept: nothing charged
    p.look = DU_LOOK_YOUNG; gHeadSetResult = 0; Reset();
    CHECK(DuPickCommit(p) == DU_NO_CHANGE && gCharges == 0, "head look not kept: %d charges", gCharges);
    gHeadSetResult = 1;
    // not enough money: nothing written
    p.look = DU_LOOK_OLD; p.head = 1; Reset(); gMoney = 4999;
    CHECK(DuPickCommit(p) == DU_POOR && gCharges == 0 && gWritten == 0 && *(int *)(v + 0x2A60) == 9, "poor");
    // the head genetics warning: Cancel keeps the head, OK once a window
    DuPick w = p; w.head = w.head0 = 9; w.headWarned = false;
    Reset(); gAnswer = IDCANCEL;
    CHECK(!DuHeadWarn(0, w, 3) && !w.headWarned && gAsks == 1, "warning cancel");
    CHECK(wcscmp(gLastText, L"Warning: This will change the family member's head genetics.") == 0, "%ls", gLastText);
    gAnswer = IDOK; Reset();
    CHECK(DuHeadWarn(0, w, 3) && w.headWarned && DuHeadWarn(0, w, 4) && gAsks == 1, "warning once");
    // a dead family member: nothing
    p.who.living = false; Reset(); gMoney = 10000;
    CHECK(DuPickCommit(p) == DU_NOT_LIVING && gCharges == 0, "dead");
    p.who.living = true;
    // the head look's Random (VV's): Young or Old, the other one from either; from Auto the roll picks
    CHECK(DuRandomLook(DU_LOOK_YOUNG, 0) == DU_LOOK_OLD && DuRandomLook(DU_LOOK_YOUNG, 1) == DU_LOOK_OLD, "young");
    CHECK(DuRandomLook(DU_LOOK_OLD, 0) == DU_LOOK_YOUNG && DuRandomLook(DU_LOOK_OLD, 1) == DU_LOOK_YOUNG, "old");
    CHECK(DuRandomLook(DU_LOOK_AUTO, 0) == DU_LOOK_YOUNG && DuRandomLook(DU_LOOK_AUTO, 1) == DU_LOOK_OLD, "auto");
    // Reset to birth tone: through VF1Skin_Get only; the choice changes, nothing is written before OK
    SkinGet = SkinGetStub;
    p.head = p.head0; p.body = p.body0; p.look = p.look0; p.present = p.present0;   // only the tone changes
    p.toneOffered = true; p.tone = p.tone0 = 5; gBirth = 8; Reset();
    CHECK(DuBirthTone(-1) == 8 && DuResetToBirthTone(p) && p.tone == 8 && gToneSets == 0, "birth tone: %d", p.tone);
    CHECK(!DuResetToBirthTone(p) && p.tone == 8, "already the birth tone");
    Reset(); gMoney = 0;
    CHECK(DuPickCommit(p) == DU_DONE && gToneSets == 1 && gCharges == 0, "birth tone kept on OK, free");
    p.tone = p.tone0 = 8;
    gBirth = 0;
    CHECK(DuBirthTone(-1) == 0 && !DuResetToBirthTone(p) && p.tone == 8, "no birth tone kept: left as is");
    gBirth = 3; p.toneOffered = false;
    CHECK(!DuResetToBirthTone(p) && p.tone == 8, "Skin Tones not offered");
    SkinGet = 0;
    CHECK(DuBirthTone(-1) == 0, "Skin Tones not in the game");
    // Reset to original with no original look kept: VV's words, nothing changed
    du_pick::gPick = p; du_pick::gPick.head = 9; Reset();
    du_pick::Proc(0, WM_COMMAND, du_pick::ID_RESET, 0);
    CHECK(wcscmp(gLastText, L"Original look not known. Nothing was changed.") == 0 && du_pick::gPick.head == 9,
          "unknown original: %ls", gLastText);
    free(v);
    printf("pick: ok\n");
    return gFail ? 1 : 0;
}

static int Walk(Template &t, DLGTEMPLATE *d, bool *ok, bool *cancel) {
    const WORD *w = (const WORD *)t.Get();
    int n = sizeof(DLGTEMPLATE) / 2 + 2;
    while (w[n++]) {}
    n++;
    while (w[n++]) {}
    int k = 0;
    while (n < t.Size()) {
        if (n % 2) ++n;
        const DLGITEMTEMPLATE *it = (const DLGITEMTEMPLATE *)(w + n);
        n += sizeof(DLGITEMTEMPLATE) / 2 + 2;
        while (w[n++]) {}
        n++;
        if (it->id == IDOK) *ok = true;
        if (it->id == IDCANCEL) *cancel = true;
        CHECK(it->x >= 0 && it->y >= 0 && it->x + it->cx <= d->cx && it->y + it->cy <= d->cy,
              "control id %d at %d,%d %dx%d outside %dx%d", (short)it->id, it->x, it->y, it->cx, it->cy, d->cx, d->cy);
        ++k;
    }
    return k;
}

static BOOL CALLBACK CountChild(HWND, LPARAM p) { ++*(int *)p; return TRUE; }
static INT_PTR CALLBACK Stand(HWND, UINT msg, WPARAM, LPARAM) { return msg == WM_INITDIALOG; }

static int Layout() {
    struct { const char *name; Template &(*get)(); bool needOk; } pages[] = {
        { "Villager Upgrades", DuTemplate, false }, { "Change Appearance", DuPickTemplate, true },
        { "Change Appearance for All", DuAllTemplate, true } };
    for (auto &p : pages) {
        Template &t = p.get();
        DLGTEMPLATE *d = t.Get();
        bool ok = false, cancel = false;
        int found = Walk(t, d, &ok, &cancel);
        printf("%s: %d controls, %dx%d\n", p.name, found, d->cx, d->cy);
        CHECK(t.Dropped() == 0 && found == d->cdit, "%s: %d controls, says %d", p.name, found, d->cdit);
        CHECK(cancel && (ok || !p.needOk), "%s: OK / Cancel", p.name);
        HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), d, 0, Stand, 0);
        CHECK(dlg != 0, "%s: not made", p.name);
        if (!dlg) continue;
        int children = 0;
        EnumChildWindows(dlg, CountChild, (LPARAM)&children);
        CHECK(children == found, "%s: Windows made %d of %d", p.name, children, found);
        DestroyWindow(dlg);
    }
    return gFail ? 1 : 0;
}

// DuCompose on the animation table in `file` (the game's memory from 0x570408; "-": none), for each line of stdin
// "female age old head body": "game bodyCol bodyRow bodyX bodyY bodyPct headCol headRow headX headY headPct".
static int Compose(const char *file) {
    unsigned char *anim = 0;
    if (strcmp(file, "-")) {
        FILE *f = fopen(file, "rb");
        if (!f) return 3;
        anim = (unsigned char *)calloc(1, 0x40000);
        fread(anim, 1, 0x40000, f);
        fclose(f);
    }
    int female, age, old, head, body;
    while (scanf("%d %d %d %d %d", &female, &age, &old, &head, &body) == 5) {
        DuPortrait p = DuCompose(anim, female != 0, age, old != 0, head, body);
        printf("%d %d %d %d %d %d %d %d %d %d %d\n", p.fromGame ? 1 : 0, p.body.col, p.body.row, p.body.x, p.body.y,
               p.body.pct, p.head.col, p.head.row, p.head.x, p.head.y, p.head.pct);
    }
    return 0;
}

// The purchases that did not happen are in the Family History log ("Purchase cancelled" / "Purchase refused", the
// owner's "everything is logged"), for the family member (who) the window is for.
static wchar_t gRecords[8192];
static void __cdecl RecordStub(const wchar_t *kind, int who, const wchar_t *lines) {
    wchar_t head[96];
    swprintf(head, 96, L"%ls|%d|", kind, who);
    wcscat_s(gRecords, head);
    wcscat_s(gRecords, lines);
    wcscat_s(gRecords, L"#");
}
static void __cdecl EventStub(int, int, int, int) {}
// OK on the price question, but while it was open the villager turned 18 (the second check refuses it)
static unsigned char *gTurns18;
static int TurnsEighteenAsk(HWND, const wchar_t *, UINT flags) {
    if ((flags & 0xF) == MB_OKCANCEL) *(int *)(gTurns18 + 0x2A34) = 360;
    return IDOK;
}
static int Log() {
    gDuMoneyNow = MoneyStub; gDuCharge = ChargeStub; gDuAsk = AskStub;
    LogsEvent = &EventStub;
    LogsRecord = &RecordStub;
    gFreeCheats = false;
    unsigned char *v = NewRecord(1000);
    DuWho who = { v, 2, true, true };
    Reset(); gMoney = 100000; gAnswer = IDCANCEL;
    CHECK(DuBuyRowWith(0, DU_AGE18, who, 29, 29) == DU_ASKED_NO, "cancel");
    Reset(); gMoney = 49999; gAnswer = IDOK;
    CHECK(DuBuyRowWith(0, DU_AGE18, who, 29, 29) == DU_POOR, "poor");
    DuPick p = {};
    p.who = who;
    p.head = 9; p.head0 = 4; p.body = p.body0 = 7;
    Reset(); gMoney = 10;
    CHECK(DuPickCommit(p) == DU_POOR && gCharges == 0, "pick poor");
    du_pick::gPick = p;
    du_pick::Proc(0, WM_COMMAND, IDCANCEL, 0);           // Cancel (or Esc) on Change Appearance
    du_pick::Proc(0, WM_CLOSE, 0, 0);                    // its X
    Reset(); gMoney = 100000; gTurns18 = v; gDuAsk = TurnsEighteenAsk;
    CHECK(DuBuyRowWith(0, DU_AGE18, who, 29, 29) == DU_NO_CHANGE && gCharges == 0, "changed under the question");
    gDuAsk = AskStub;
    // Change Appearance: VV's price question before its window. Cancel opens nothing and is logged; OK opens it and
    // charges nothing yet (the window's OK does)
    gDuPickDialog = DialogStub;
    *(int *)(v + 0x2A60) = 4; *(int *)(v + 0x2A64) = 7;
    Reset(); gMoney = 100000; gAnswer = IDCANCEL;
    DuShowPicker(0, who);
    CHECK(gDialogs == 0 && gAsks == 1 && gCharges == 0, "picker cancel: %d windows", gDialogs);
    CHECK(wcscmp(gLastText, L"Do you want to buy Change Appearance for $5,000?\r\nPress OK to confirm, or Cancel.") == 0,
          "picker question: %ls", gLastText);
    Reset(); gAnswer = IDOK;
    DuShowPicker(0, who);
    CHECK(gDialogs == 1 && gAsks == 1 && gCharges == 0, "picker ok: %d windows", gDialogs);
    DuWho gone = who; gone.living = false;
    Reset();
    DuShowPicker(0, gone);
    CHECK(gDialogs == 0 && gAsks == 1 && wcsstr(gLastText, L"No valid living family member") != 0,
          "not living: no question, no window: %ls", gLastText);
    const wchar_t *want =
        L"Purchase cancelled|2|Item: Set Age to 18\nPrice: $50000\nCharged: nothing\nHow: Cancel on the price question\n#"
        L"Purchase refused|2|Item: Set Age to 18\nPrice: $50000\nCharged: nothing\nHow: not enough money ($49999)\n#"
        L"Purchase refused|2|Item: Change Appearance\nPrice: $5000\nCharged: nothing\nHow: not enough money ($10)\n#"
        L"Purchase cancelled|2|Item: Change Appearance\nPrice: $5000\nCharged: nothing\nHow: Cancel (or Esc)\n#"
        L"Purchase cancelled|2|Item: Change Appearance\nPrice: $5000\nCharged: nothing\nHow: the window's X\n#"
        L"Purchase refused|2|Item: Set Age to 18\nPrice: $50000\nCharged: nothing\nHow: after OK it had nothing left "
        L"to change\n#"
        L"Purchase cancelled|2|Item: Change Appearance\nPrice: $5000\nCharged: nothing\nHow: Cancel on the price "
        L"question\n#";
    CHECK(wcscmp(gRecords, want) == 0, "records:\n%ls", gRecords);
    LogsEvent = 0;
    LogsRecord = 0;
    free(v);
    printf("log: ok\n");
    return gFail ? 1 : 0;
}

// The whole family's rows (VV2's Running to All and Age to All): four family members in slots 0, 3, 7 and 29.
static unsigned char *gFamily[30];
static unsigned char *FamilyStub(int i) { return i >= 0 && i < 30 ? gFamily[i] : 0; }
static int *L(unsigned char *v) { return (int *)(v + 0x13620); }
static int *D(unsigned char *v) { return (int *)(v + 0x1362C); }
static int AgeOf(unsigned char *v) { return *(int *)(v + 0x2A34); }
static int All() {
    gDuMoneyNow = MoneyStub; gDuCharge = ChargeStub; gDuAsk = AskStub; gDuFamilyMember = FamilyStub;
    LogsEvent = &EventStub;
    LogsRecord = &RecordStub;
    gRecords[0] = 0;
    gFreeCheats = false;
    unsigned char *a = NewRecord(1000), *b = NewRecord(360), *c = NewRecord(100), *d = NewRecord(600);
    gFamily[0] = a; gFamily[3] = b; gFamily[7] = c;
    gFamily[29] = d;                                       // the last of the game's 30 places: Up to 28 Children's 28th child
    L(a)[0] = 29;                                          // likes running already
    L(b)[0] = 1; L(b)[1] = 2; L(b)[2] = 3; D(b)[1] = 29;   // full likes, a Running dislike
    L(c)[0] = 4;                                           // a free place
    D(d)[2] = 29;                                          // a free place and a Running dislike
    // Cancel on VV's price question: nothing written or charged, logged for no one
    Reset(); gMoney = 2000000; gAnswer = IDCANCEL;
    CHECK(DuBuyAllWith(0, DU_RUNNING_ALL, 29, 29) == DU_ASKED_NO && gCharges == 0 && L(c)[1] == -1 && D(b)[1] == 29,
          "running cancel");
    CHECK(wcscmp(gLastText, L"Do you want to buy Grant Running to All Family Members for $1,000,000?\r\nPress OK to "
                            L"confirm, or Cancel.") == 0, "question: %ls", gLastText);
    // not enough money
    Reset(); gMoney = 999999; gAnswer = IDOK;
    CHECK(DuBuyAllWith(0, DU_RUNNING_ALL, 29, 29) == DU_POOR && gCharges == 0 && D(d)[2] == 29 &&
          wcscmp(gLastText, L"Not enough money.") == 0, "running poor: %ls", gLastText);
    const wchar_t *want =
        L"Purchase cancelled|-1|Item: Grant Running to All Family Members\nPrice: $1000000\nCharged: nothing\n"
        L"How: Cancel on the price question\n#"
        L"Purchase refused|-1|Item: Grant Running to All Family Members\nPrice: $1000000\nCharged: nothing\n"
        L"How: not enough money ($999999)\n#";
    CHECK(wcscmp(gRecords, want) == 0, "records:\n%ls", gRecords);
    LogsEvent = 0;                                         // the change's own records need the game (LogSnapOf)
    LogsRecord = 0;
    // OK: VV2's pass, one charge, VV2's words
    Reset(); gMoney = 1000000;
    CHECK(DuBuyAllWith(0, DU_RUNNING_ALL, 29, 29) == DU_DONE && gCharges == 1 && gCharged == 1000000, "running ok");
    CHECK(L(a)[0] == 29 && L(a)[1] == -1, "a: already liked running");
    CHECK(L(b)[0] == 1 && L(b)[1] == 2 && L(b)[2] == 3 && D(b)[1] == -1, "b: full, the dislike removed");
    CHECK(L(c)[0] == 4 && L(c)[1] == 29, "c: running in the free place");
    CHECK(L(d)[0] == 29 && D(d)[2] == -1, "d: running, the dislike removed");
    CHECK(wcscmp(gLastText, L"Granted Running to 2 family members.\r\n\r\nRemoved a Running dislike from 2 family "
                            L"members.\r\n\r\nSkipped 1 family member: already like Running.\r\n\r\nSkipped 1 "
                            L"family member: already have 3 likes.") == 0, "running done: %ls", gLastText);
    // nothing left to change: said without asking, nothing charged
    Reset();
    CHECK(DuBuyAllWith(0, DU_RUNNING_ALL, 29, 29) == DU_NO_CHANGE && gAsks == 1 && gCharges == 0 &&
          wcscmp(gLastText, L"Everyone already likes running, or has full Likes slots. No money has been deducted.") == 0,
          "running no change: %ls", gLastText);
    // a Running dislike alone is a change, and is paid for (VV2)
    D(a)[0] = 29; Reset(); gMoney = 1000000;
    CHECK(DuBuyAllWith(0, DU_RUNNING_ALL, 29, 29) == DU_DONE && D(a)[0] == -1 && gCharged == 1000000, "dislike only");
    CHECK(wcscmp(gLastText, L"Granted Running to 0 family members.\r\n\r\nRemoved a Running dislike from 1 family "
                            L"member.\r\n\r\nSkipped 3 family members: already like Running.\r\n\r\nSkipped 1 "
                            L"family member: already have 3 likes.") == 0, "dislike only: %ls", gLastText);
    // the game has no running: nothing
    Reset();
    CHECK(DuBuyAllWith(0, DU_RUNNING_ALL, -1, -1) == DU_NO_CHANGE && gCharges == 0, "no running");
    // All Family Members are Exactly 18: the age moved, a pregnancy's age at conception with it
    *(int *)(a + 0x2AF8) = 900;
    Reset(); gMoney = 1500000;
    CHECK(DuBuyAllWith(0, DU_AGE18_ALL, 29, 29) == DU_DONE && gCharges == 1 && gCharged == 1000000, "age ok");
    CHECK(AgeOf(a) == 360 && AgeOf(b) == 360 && AgeOf(c) == 360 && AgeOf(d) == 360 && *(int *)(a + 0x2AF8) == 260,
          "ages %d %d %d %d, conceived %d", AgeOf(a), AgeOf(b), AgeOf(c), AgeOf(d), *(int *)(a + 0x2AF8));
    CHECK(wcscmp(gLastText, L"Set 3 family members to Age 18.\r\n\r\nSkipped 1 family member: already exactly 18.")
          == 0, "age done: %ls", gLastText);
    Reset();
    CHECK(DuBuyAllWith(0, DU_AGE18_ALL, 29, 29) == DU_NO_CHANGE && gCharges == 0 &&
          wcscmp(gLastText, L"Everyone is already exactly 18. No money has been deducted.") == 0, "age no change");
    // Free and Guaranteed Cheats: free
    gFreeCheats = true; *(int *)(c + 0x2A34) = 200; Reset(); gMoney = 0;
    CHECK(DuBuyAllWith(0, DU_AGE18_ALL, 29, 29) == DU_DONE && AgeOf(c) == 360 && gCharged == 0, "free");
    gFreeCheats = false;
    // nobody living: nothing
    for (int i = 0; i < 30; ++i) gFamily[i] = 0;
    Reset();
    CHECK(DuBuyAllWith(0, DU_AGE18_ALL, 29, 29) == DU_NO_CHANGE && gCharges == 0, "nobody");
    // the purchase's own record
    DuAll n = { 2, 2, 1, 1, 3 };
    wchar_t lines[400];
    DuAllLogText(lines, 400, DU_RUNNING_ALL, 1000000, n, 1500000, 500000);
    CHECK(wcscmp(lines, L"Bought: Grant Running to All Family Members for $1000000\nFamily members changed: 3\n"
                        L"Running granted: 2\nRunning dislikes removed: 2\nMoney: $1500000 -> $500000\n") == 0,
          "record: %ls", lines);
    DuAll m = { 3, 0, 1, 0, 3 };
    DuAllLogText(lines, 400, DU_AGE18_ALL, 0, m, 10, 10);
    CHECK(wcscmp(lines, L"Bought: All Family Members are Exactly 18 for $0\nFamily members changed: 3\n"
                        L"Money: $10 -> $10\n") == 0, "age record: %ls", lines);
    gDuFamilyMember = DuFamilyMemberGame;
    free(a); free(b); free(c); free(d);
    printf("all: ok\n");
    return gFail ? 1 : 0;
}

// ---- Change Appearance for All: stand-ins for the other DLLs and the dice
static int gLooks[30], gOrigHead[30] = { -1 }, gOrigBody[30], gTones[30], gRolls, gAllWritten, gLookFail = -1;
static char gHows[600];
static unsigned RollStub(unsigned n) { return (unsigned)(gRolls++) % n; }
static int LookGetStub(int slot) { return gLooks[slot]; }
static int AllHeadSetStub(int slot, int look) {
    ++gHeadSets;
    if (slot == gLookFail) return 0;
    gLooks[slot] = look;
    return 1;
}
static bool OriginalStub(int slot, int *head, int *body) {
    if (gOrigHead[slot] < 0) return false;
    *head = gOrigHead[slot]; *body = gOrigBody[slot];
    return true;
}
static bool FemaleStub(int, const unsigned char *v) { return *(const int *)(v + 0x2A38) == 1; }
static void AllWrittenStub(int slot, int, int, const char *how) {
    ++gAllWritten;
    char line[200];
    sprintf_s(line, 200, "%d:%s#", slot, how);
    strcat_s(gHows, line);
}
static int __cdecl AllSkinGetStub(int slot, int *tone, int *birth) { *tone = gTones[slot]; *birth = 9; return 1; }
static int AllToneSetStub(int slot, int tone) { ++gToneSets; gTones[slot] = tone; return 1; }
static void __cdecl CheatStub(int who, const wchar_t *what, const wchar_t *detail) {
    wchar_t head[160];
    swprintf(head, 160, L"Cheat|%d|%ls|", who, what);
    wcscat_s(gRecords, head);
    wcscat_s(gRecords, detail);
    wcscat_s(gRecords, L"#");
}
static int H(unsigned char *v) { return *(int *)(v + 0x2A60); }
static int B(unsigned char *v) { return *(int *)(v + 0x2A64); }

static int Every() {
    gDuMoneyNow = MoneyStub; gDuCharge = ChargeStub; gDuAsk = AskStub; gDuFamilyMember = FamilyStub;
    gDuHeadSet = AllHeadSetStub; gDuToneSet = AllToneSetStub; gDuAllRoll = RollStub; gDuAllLookGet = LookGetStub;
    gDuAllOriginal = OriginalStub; gDuAllFemale = FemaleStub; gDuAllLookWritten = AllWrittenStub;
    SkinGet = AllSkinGetStub;
    LogsEvent = &EventStub; LogsRecord = &RecordStub; LogsCheat = &CheatStub;
    gFreeCheats = false;
    for (int i = 0; i < 30; ++i) { gFamily[i] = 0; gOrigHead[i] = -1; gLooks[i] = DU_LOOK_AUTO; gTones[i] = 2; }
    unsigned char *man = NewRecord(600), *woman = NewRecord(600), *boy = NewRecord(100);
    *(int *)(woman + 0x2A38) = 1;
    gFamily[0] = man; gFamily[4] = woman; gFamily[29] = boy;   // 29: Up to 28 Children's 28th child
    auto looks = [&](int mh, int mb, int wh, int wb, int bh, int bb) {
        *(int *)(man + 0x2A60) = mh; *(int *)(man + 0x2A64) = mb;
        *(int *)(woman + 0x2A60) = wh; *(int *)(woman + 0x2A64) = wb;
        *(int *)(boy + 0x2A60) = bh; *(int *)(boy + 0x2A64) = bb;
    };
    auto fresh = [&]() {
        DuAllPick p = {};
        p.body[0] = p.body[1] = p.head[0] = p.head[1] = DU_ALL_NONE;
        p.look[0] = p.look[1] = DU_ALL_NONE;
        p.lookOffered = p.toneOffered = true;
        return p;
    };
    auto start = [&]() { Reset(); gRecords[0] = 0; gHows[0] = 0; gAllWritten = 0; gRolls = 0; gAnswer = IDOK; };
    CHECK(DuPrice(DU_LOOKS_ALL) == 450000, "the price: %d", DuPrice(DU_LOOKS_ALL));
    // nothing chosen: VV2's words, nothing paid
    looks(5, 6, 7, 8, 5, 9); start(); gMoney = 1000000;
    DuAllPick p = fresh();
    CHECK(DuAllCommit(0, p) == DU_NO_CHANGE && gCharges == 0 &&
          wcscmp(gLastText, L"No appearance options were selected. No money has been deducted.") == 0, "nothing: %ls",
          gLastText);
    // the men's head already that one: no one changes, nothing paid
    p.head[0] = 5; start();
    CHECK(DuAllCommit(0, p) == DU_NO_CHANGE && gCharges == 0 && gAllWritten == 0 &&
          wcscmp(gLastText, L"No family members matched the selected appearance options. No money has been deducted.")
          == 0, "no match: %ls", gLastText);
    // the men's head 11: VV2's head genetics warning, then both men (the boy too), one charge, one record each
    p.head[0] = 11; start();
    CHECK(DuAllCommit(0, p) == DU_DONE && H(man) == 11 && H(boy) == 11 && H(woman) == 7 && B(man) == 6, "men's head");
    CHECK(gCharges == 1 && gCharged == 450000 && gAllWritten == 2 && gAsks == 2, "charged %d, %d written, %d asks",
          gCharged, gAllWritten, gAsks);
    CHECK(strcmp(gHows, "0:Change Appearance for All#29:Change Appearance for All#") == 0, "hows: %s", gHows);
    CHECK(wcscmp(gLastText, L"Change Appearance for All applied to 2 family members.") == 0, "%ls", gLastText);
    CHECK(wcsstr(gRecords, L"Cheat|-1|Change Appearance for All|Bought: Change Appearance for All for $450000\n"
                           L"Family members changed: 2\nMoney: $1000000 -> $550000\n#") != 0, "purchase: %ls", gRecords);
    // the warning's Cancel: nothing written or paid (the window stays open)
    looks(5, 6, 7, 8, 5, 9); start(); gAnswer = IDCANCEL; gMoney = 1000000;
    CHECK(DuAllCommit(0, p) == DU_ASKED_NO && H(man) == 5 && gCharges == 0 && gAllWritten == 0, "warning cancel");
    CHECK(wcsstr(gLastText, L"Warning: This will change the head genetics of every family member of the selected sex")
          == gLastText, "%ls", gLastText);
    // not enough money: nothing written, a "Purchase refused" record (the window stays open)
    start(); gMoney = 449999;
    CHECK(DuAllCommit(0, p) == DU_POOR && H(man) == 5 && gCharges == 0 && wcscmp(gLastText, L"Not enough money.") == 0,
          "poor: %ls", gLastText);
    CHECK(wcsstr(gRecords, L"Purchase refused|-1|Item: Change Appearance for All\nPrice: $450000") != 0, "%ls", gRecords);
    // a skin tone alone: free, Skin Tones' own records, no purchase
    p = fresh(); p.tone = 6; start(); gMoney = 0;
    CHECK(DuAllCommit(0, p) == DU_DONE && gCharges == 0 && gToneSets == 3 && gTones[4] == 6 && gAllWritten == 0,
          "tone only: %d charges, %d tones", gCharges, gToneSets);
    CHECK(wcsstr(gRecords, L"Bought") == 0, "no purchase record: %ls", gRecords);
    // the family-wide heads, by hair color (each one's sex): every head is one of that color's
    for (int c = 0; c < DU_HAIRS; ++c) {
        p = fresh(); p.headMode = DU_ALL_HEADS_HAIR + c; looks(49, 1, 49, 1, 49, 1); start(); gMoney = 1000000;
        DuAllCommit(0, p);
        unsigned char *who[3] = { man, woman, boy };
        for (int k = 0; k < 3; ++k) {
            int s = k == 1 ? 1 : 0, head = H(who[k]);
            bool in = false;
            for (int j = 0; j < kDuHairN[s][c]; ++j) in = in || kDuHair[s][c][j] == head;
            CHECK(in || head == 49, "color %d: %d's head %d", c, k, head);
        }
    }
    // every head is in exactly one group of each sex
    for (int s = 0; s < 2; ++s)
        for (int head = 0; head < 50; ++head) {
            int found = 0;
            for (int c = 0; c < DU_HAIRS; ++c)
                for (int j = 0; j < kDuHairN[s][c]; ++j) found += kDuHair[s][c][j] == head;
            CHECK(found == 1, "sex %d head %d in %d groups", s, head, found);
        }
    // Random bodies: the dice, one roll each; a cycler the mode replaced is not used
    p = fresh(); p.bodyMode = 1; looks(5, 40, 7, 40, 5, 40); start(); gMoney = 1000000;
    CHECK(DuAllCommit(0, p) == DU_DONE && B(man) == 0 && B(woman) == 1 && B(boy) == 2 && gAsks == 1, "random bodies");
    // the head look (Head Look's file): the women Old; one record for the woman, a Cheat record (no head or body change)
    p = fresh(); p.look[1] = DU_LOOK_OLD; start(); gMoney = 1000000;
    CHECK(DuAllCommit(0, p) == DU_DONE && gLooks[4] == DU_LOOK_OLD && gLooks[0] == DU_LOOK_AUTO && gHeadSets == 1 &&
          gCharges == 1, "women old");
    CHECK(wcsstr(gRecords, L"Cheat|4|Change Appearance for All|Head look: Auto -> Old\n#") != 0, "%ls", gRecords);
    // a head look that cannot be kept: the ones written put back, nothing else changed or paid
    p = fresh(); p.look[0] = DU_LOOK_YOUNG; p.body[0] = 3; gLookFail = 29; looks(5, 6, 7, 8, 5, 9); start();
    CHECK(DuAllCommit(0, p) == DU_NO_CHANGE && gLooks[0] == DU_LOOK_AUTO && B(man) == 6 && gCharges == 0, "look fails");
    gLookFail = -1;
    // Reset to original: the original head and body, the Auto head look, the birth tone; the unknown keep theirs
    gOrigHead[0] = 20; gOrigBody[0] = 21; gLooks[0] = DU_LOOK_OLD;
    p = fresh(); p.reset = true; looks(5, 6, 7, 8, 5, 9); start(); gMoney = 1000000;
    CHECK(DuAllCommit(0, p) == DU_DONE && H(man) == 20 && B(man) == 21 && gLooks[0] == DU_LOOK_AUTO && gTones[0] == 9 &&
          H(woman) == 7 && H(boy) == 5, "reset");
    CHECK(strcmp(gHows, "0:Change Appearance for All; Head look: Old -> Auto#") == 0, "hows: %s", gHows);
    // without Head Look or Skin Tones, their rows change nothing
    p = fresh(); p.look[0] = DU_LOOK_OLD; p.tone = 4; p.lookOffered = p.toneOffered = false; start();
    CHECK(DuAllCommit(0, p) == DU_NO_CHANGE && gHeadSets == 0 && gToneSets == 0, "not offered");
    // Free and Guaranteed Cheats: free
    gFreeCheats = true; p = fresh(); p.head[1] = 30; start(); gMoney = 0;
    CHECK(DuAllCommit(0, p) == DU_DONE && H(woman) == 30 && gCharged == 0, "free");
    gFreeCheats = false;
    // the row asks VV's price question first; Cancel there opens nothing and is logged
    gDuAllDialog = DialogStub; start(); gAnswer = IDCANCEL;
    DuShowAllPicker(0);
    CHECK(gDialogs == 0 && wcscmp(gLastText, L"Do you want to buy Change Appearance for All for $450,000?\r\nPress OK "
                                             L"to confirm, or Cancel.") == 0, "question: %ls", gLastText);
    start(); gAnswer = IDOK;
    DuShowAllPicker(0);
    CHECK(gDialogs == 1 && gCharges == 0, "opened");
    LogsEvent = 0; LogsRecord = 0; LogsCheat = 0; SkinGet = 0;
    gDuFamilyMember = DuFamilyMemberGame;
    for (int i = 0; i < 30; ++i) gFamily[i] = 0;
    free(man); free(woman); free(boy);
    printf("every: ok\n");
    return gFail ? 1 : 0;
}

// Head by hair color: every head of each sex in exactly one group; a press another head when the group has one.
static int Hair() {
    for (int s = 0; s < 2; ++s) {
        int seen[50] = {};
        for (int c = 0; c < DU_HAIRS; ++c) {
            CHECK(kDuHairN[s][c] >= 1 && kDuHairN[s][c] <= DU_HAIR_MAX, "sex %d color %d: %d heads", s, c, kDuHairN[s][c]);
            for (int k = 0; k < kDuHairN[s][c]; ++k) {
                int row = kDuHair[s][c][k];
                CHECK(row >= 0 && row < 50, "sex %d color %d: head %d", s, c, row);
                if (row >= 0 && row < 50) ++seen[row];
            }
        }
        for (int row = 0; row < 50; ++row) CHECK(seen[row] == 1, "sex %d head %d in %d groups", s, row, seen[row]);
    }
    CHECK(DuHairHead(false, DU_HAIR_BLACK, 7, 0, 5) == 0, "black: %d", DuHairHead(false, DU_HAIR_BLACK, 7, 0, 5));
    CHECK(DuHairHead(false, DU_HAIR_BLACK, 0, 0, 1) == 1, "the head now: once more");
    CHECK(DuHairHead(true, DU_HAIR_RED, 5, 3, 0) == 35, "red: %d", DuHairHead(true, DU_HAIR_RED, 5, 3, 0));
    CHECK(DuHairHead(true, DU_HAIR_OTHER, 3, 0, 2) == 48, "other: %d", DuHairHead(true, DU_HAIR_OTHER, 3, 0, 2));
    CHECK(DuHairHead(false, 9, 7, 0, 0) == 7 && DuHairHead(false, -1, 7, 0, 0) == 7, "no such color: unchanged");
    printf("hair: ok\n");
    return gFail ? 1 : 0;
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "";
    if (!strcmp(mode, "every")) return Every();
    if (!strcmp(mode, "hair")) return Hair();
    if (!strcmp(mode, "log")) return Log();
    if (!strcmp(mode, "all")) return All();
    if (!strcmp(mode, "rules")) return Rules();
    if (!strcmp(mode, "buy")) return Buy();
    if (!strcmp(mode, "pick")) return Pick();
    if (!strcmp(mode, "layout")) return Layout();
    if (!strcmp(mode, "compose") && argc > 2) return Compose(argv[2]);
    return 2;
}
'''


def _vs_env() -> dict:
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")


@pytest.fixture(scope="module")
def harness_exe(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("details_upgrades")
    src = tmp_path / "du_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", (NATIVE / "vf1fun" / "vf1fun.cpp").as_posix()), encoding="utf-8")
    exe = tmp_path / "du_harness.exe"
    script = tmp_path / "build_harness.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp_path}\\\\" /Fe"{exe}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
        encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=_vs_env())
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


def _run(exe, mode):
    run = subprocess.run([str(exe), mode], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    return run.stdout


@SKIP_WITHOUT_TOOLCHAIN
def test_grant_youth_set_age_and_grant_running_rules(harness_exe):
    assert "rules: ok" in _run(harness_exe, "rules")


@SKIP_WITHOUT_TOOLCHAIN
def test_buying_charges_only_on_ok_with_the_money(harness_exe):
    assert "buy: ok" in _run(harness_exe, "buy")


def test_every_window_that_draws_a_sheet_starts_gdi_plus():
    """Change Appearance for All drew its first outfit with GDI+ not started, and the game closed at once (seen in the
    running game): the one loader of the sheets starts it, whichever window asks first."""
    source = (ROOT / "native" / "vf1fun" / "details_upgrades.inc").read_text(encoding="utf-8")
    loader = source[source.index("static Bitmap *Sheet(int k) {"):]
    loader = loader[:loader.index("\n}")]
    assert loader.index("appearance::Start();") < loader.index("new Bitmap(path)")


@SKIP_WITHOUT_TOOLCHAIN
def test_a_villager_upgrade_called_off_or_too_dear_is_logged(harness_exe):
    """Cancel on the price question, not enough money, and Change Appearance's Cancel and X: each one Family History
    record (the owner's "everything is logged"), nothing charged."""
    assert "log: ok" in _run(harness_exe, "log")


@SKIP_WITHOUT_TOOLCHAIN
def test_the_whole_familys_rows_are_vvs_running_and_age_to_all(harness_exe):
    """The owner (2026-12-13): VV's "Grant Running to All" and "Everyone Exactly 18", $1,000,000 each. VV2's passes
    (ApplyVV2RunningToAll, ApplyVV2AgeToAll) over every living family member: a Running dislike always removed, the
    like into a free place unless liked already or the likes are full; the age moved to exactly 18. Paid once, only on
    OK and only when someone changed (a dislike alone counts, as VV2); VV2's result words; Cancel and not enough money
    logged for no one."""
    assert "all: ok" in _run(harness_exe, "all")


@SKIP_WITHOUT_TOOLCHAIN
def test_change_appearance_for_all_is_vv2s_window_paid_once_when_someone_changed(harness_exe):
    """The owner (2026-12-13): VV2's "Change Appearance for All" (dialog 214, without masks), $450,000, through the
    existing looks writers only: VV's price question first; OK plans every living family member's look (Reset to
    original, the cyclers, the family-wide Heads by hair color or Random, Random bodies, the head look, the skin tone),
    then VV2's head genetics warning, then pays once and only when someone's head, body or head look changed (a skin
    tone alone is free); one record for each family member changed and one for the purchase; a head look that cannot be
    kept puts the others back and nothing is paid."""
    assert "every: ok" in _run(harness_exe, "every")


@SKIP_WITHOUT_TOOLCHAIN
def test_head_by_hair_color_picks_a_head_of_that_color(harness_exe):
    """The owner (2026-12-13): VV's Head by hair colour buttons in Change Appearance. Every head of each sex is in
    exactly one of VV's five groups (Black, Brown, Red / Ginger, Blonde, Other); a press picks one of the group, once
    more when that is the head now (VV's vvfp_ax_pick_from)."""
    assert "hair: ok" in _run(harness_exe, "hair")


def test_head_by_hair_color_has_vvs_buttons():
    inc = INC.read_text(encoding="utf-8")
    assert "ID_HAIR_BLACK = 3510, ID_HAIR_BROWN, ID_HAIR_RED, ID_HAIR_BLONDE, ID_HAIR_OTHER, ID_TONE_RESET = 3515," in inc
    t = inc[inc.index("static Template &DuPickTemplate()"):]
    t = t[:t.index("return t;")]
    for words in ("Head by hair color:", "Black", "Brown", "Red / Ginger", "Blonde", "Other"):
        assert f'TR_N(L"{words}")' in t, words
    proc = inc[inc.index("static INT_PTR CALLBACK Proc("):]
    assert "DuHairHead(DuDrawnFemale(gPick), id - ID_HAIR_BLACK, gPick.head," in proc
    assert 'colour:"' not in t                              # American spelling in what the player reads


@SKIP_WITHOUT_TOOLCHAIN
def test_change_appearance_charges_once_only_when_something_changed(harness_exe):
    assert "pick: ok" in _run(harness_exe, "pick")


@SKIP_WITHOUT_TOOLCHAIN
def test_both_windows_hold_every_control_inside_them(harness_exe):
    out = _run(harness_exe, "layout")
    assert "Villager Upgrades: 40 controls" in out and "Change Appearance: 31 controls" in out
    assert "Change Appearance for All: 49 controls" in out


def test_change_appearance_has_vvs_sex_and_presentation_controls():
    """VV's Change sex... (3506, done at once: not by OK, Cancel or Undo changes) and Gender presentation checkbox
    (3507, previewed, kept free on OK) beside the skin tone list, both hidden when vf1gender.dll is not loaded."""
    inc = INC.read_text(encoding="utf-8")
    looks = (NATIVE / "vf1fun" / "looks_page.inc").read_text(encoding="utf-8")
    assert "ID_CHANGE_SEX = 3506, ID_PRESENT, ID_TONE_LABEL, ID_TONE" in inc
    assert 'TR_N(L"Change sex...")' in inc and 'TR_N(L"Gender presentation: use the other sex\'s look")' in inc
    assert "SexQuestion(gPick.who.slot, true, text)" in inc
    assert "It is done at once, not by OK or Cancel, and Undo changes does not undo it. Press " in looks
    assert "static int (*gDuPresentSet)(int slot, int on) = SetPresentationLogged;" in inc
    assert 'LOG_EN("Gender presentation on")' in looks
    hide = inc[inc.index("if (!gPick.genderOffered)"):]
    assert "ShowWindow(GetDlgItem(dlg, ID_CHANGE_SEX), SW_HIDE)" in hide[:300]
    assert "ShowWindow(GetDlgItem(dlg, ID_PRESENT), SW_HIDE)" in hide[:300]
    undo = inc[inc.index("case ID_UNDO:"):]
    undo = undo[:undo.index("break;")]
    assert "gPick.present = gPick.present0;" in undo and "gPick.sex" not in undo
    # the preview: one picture, toned through vf1skin.dll's own recolour
    assert 'LooksProc(L"vf1skin.dll", "VF1Skin_TonePicture")' in inc
    assert "ID_HEAD_BOX" not in inc and "ID_BODY_BOX" not in inc



def test_change_appearance_has_vvs_price_question_random_look_and_birth_tone():
    """VV's price question before the window (VV1 detail row 4: ShowOriginsPermanentChangeConfirm), the head look's
    Random (3505, VVFP_AX_RANDOM_LOOK) grayed with the head look, Reset to birth tone (3515) beside the skin tone list,
    hidden with it, grayed when no birth tone is kept, read through vf1skin.dll's VF1Skin_Get only, and VV's
    "Original look not known. Nothing was changed." for Reset to original."""
    inc = INC.read_text(encoding="utf-8")
    assert "ID_RANDOM_LOOK = 3505" in inc and "ID_TONE_RESET = 3515" in inc
    assert 'ID_RANDOM_LOOK, TR_N(L"Random"))' in inc and 'ID_TONE_RESET, TR_N(L"Reset to birth tone"))' in inc
    show = inc[inc.index("static void DuShowPicker("):]
    show = show[:show.index("\n}\n")]
    assert show.index("DuPriceQuestion(owner, DU_LOOKS, who.slot)") < show.index("gDuPickDialog(owner)")
    assert "if (row == DU_LOOKS) DuShowPicker(dlg, gDuWho);" in inc
    init = inc[inc.index("case WM_INITDIALOG: {\n        appearance::Start();"):]
    init = init[:init.index("return TRUE;")]
    assert "EnableWindow(GetDlgItem(dlg, ID_RANDOM_LOOK), gPick.lookOffered);" in init
    assert "ShowWindow(GetDlgItem(dlg, ID_TONE_RESET), SW_HIDE);" in init
    assert "EnableWindow(GetDlgItem(dlg, ID_TONE_RESET), DuBirthTone(gPick.who.slot) != 0);" in init
    assert 'TR(L"Original look not known. Nothing was changed.")' in inc
    assert "Original Looks has not kept" not in inc
    # the birth tone comes from VF1Skin_Get; nothing in the window writes Skin Tones before OK
    birth = inc[inc.index("static int DuBirthTone("):inc.index("static bool DuResetToBirthTone(")]
    assert "SkinGet(slot, &tone, &birth)" in birth and "SkinSet" not in birth

# ===================================================================== the preview against the game's own portrait
CASES = [(f, age, head, body) for f in (0, 1) for age in (0, 60, 100, 199, 200, 279, 280, 600, 899, 900, 1400)
         for head, body in ((7, 12), (0, 0), (33, 41), (49, 49), (21, 3))]


@SKIP_WITHOUT_TOOLCHAIN
def test_the_preview_puts_head_on_body_as_the_details_portrait_does(harness_exe, vanilla_dir, tmp_path):
    """DuCompose, fed the animation table the game loads (Assets\\animpts.dat, put in place by the game's own loader in
    tests/picture_emu.py), places, sizes and picks every cell exactly as CVillager's portrait draw 0x486B60 does in
    emulation: every sex, child and grown-up ages either side of 280 and 900 units, and several heads and bodies."""
    import picture_emu as pe
    emu = pe.Emu(vanilla_dir)
    dump = tmp_path / "anim.bin"
    dump.write_bytes(bytes(emu.u.mem_read(pe.ANIM, 0x40000)))
    lines = []
    for f, age, head, body in CASES:
        lines.append(f"{f} {age} {1 if age >= 900 else 0} {head} {body}")
    run = subprocess.run([str(harness_exe), "compose", str(dump)], input="\n".join(lines) + "\n",
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    got = [list(map(int, line.split())) for line in run.stdout.split("\n") if line.strip()]
    assert len(got) == len(CASES)
    for (f, age, head, body), g in zip(CASES, got):
        emu.villager(female=bool(f), age=age, head=head, body=body, pose=0)
        emu.blits = []
        emu.w32(0x4FC0C0, 0)
        emu._code_hooks[0x403650] = emu._ret_value(999, 0)        # no blink this time
        try:
            emu.call(0x486B60, (2000, 2000), ecx=pe.VILLAGER0, max_ins=400_000_000)
        finally:
            del emu._code_hooks[0x403650]
        drawn_body, drawn_head = emu.blits
        game, bcol, brow, bx, by, bpct, hcol, hrow, hx, hy, hpct = g
        case = (f, age, head, body)
        assert game == 1, case
        assert drawn_body["file"] == "highrez_bodies_final2.png", case
        assert drawn_body["rect"] == (bcol * 164, brow * 164, bcol * 164 + 164, brow * 164 + 164), case
        assert (drawn_body["x"], drawn_body["y"]) == (2000 + bx, 2000 + by), (case, drawn_body, g)
        assert abs(drawn_body["scale"] - bpct / 100) < 1e-6, case
        assert drawn_head["file"] == ("bigheads10.png" if hcol >= 6 else "bigheads00.png"), case
        assert drawn_head["rect"] == ((hcol % 6) * 99, hrow * 94, (hcol % 6) * 99 + 99, hrow * 94 + 94), case
        assert (drawn_head["x"], drawn_head["y"]) == (2000 + hx, 2000 + hy), (case, drawn_head, g)
        assert abs(drawn_head["scale"] - hpct / 100) < 1e-6, case


@SKIP_WITHOUT_TOOLCHAIN
def test_without_the_games_table_the_preview_uses_the_usual_layout(harness_exe):
    run = subprocess.run([str(harness_exe), "compose", "-"], input="0 600 0 7 12\n1 100 1 7 12\n",
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    man, girl = [list(map(int, line.split())) for line in run.stdout.split("\n") if line.strip()]
    assert man == [0, 0, 12, -85, -140, 100, 0, 7, -50, -153, 100]
    assert girl[0] == 0 and girl[1] == 1 and girl[6] == 3 + 6 and girl[5] == 64 and girl[10] == 87


@SKIP_WITHOUT_TOOLCHAIN
def test_head_look_builds_with_w4_wx(tmp_path):
    env = dict(_vs_env(), VF1_BUILD_DIR=str(tmp_path))
    build = subprocess.run(["cmd", "/c", str(NATIVE / "build_headlook.bat")], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    assert (tmp_path / "vf1headlook.dll").is_file()


def test_a_row_that_would_change_nothing_stays_clickable_with_vvs_words():
    """The owner (2026-12-13, upgrade-menu batch A #18): rows that would change nothing stay clickable, as VV's
    (data/upgrade_menu_parity_contract.json: VV2's and VV4's Details rows "remain visible and clickable; checkmarks are
    informational and no-op outcomes remain action-specific"). No Buy button is ever grayed; a click on a row that would
    change nothing says so in VV's words (vv4_origins_icons.c: "This villager is already full of youth. No tech points
    have been deducted.", with money for tech points and family member for villager) and charges nothing. Only the time
    skip, when it cannot run, is grayed (VV: unavailable rows are disabled)."""
    src = INC.read_text(encoding="utf-8").replace("\r\n", "\n")
    proc = src.split("static INT_PTR CALLBACK DuProc(", 1)[1].split("\n}\n", 1)[0]
    template = src.split("static Template &DuTemplate() {", 1)[1].split("\n}\n", 1)[0]
    assert re.findall(r"EnableWindow\(GetDlgItem\(dlg, (\w+)\)", proc) == ["ID_DU_SKIP"]
    assert "WS_DISABLED" not in template
    # only VV's checkmark badge is shown or hidden, never a row or its button
    assert re.findall(r"ShowWindow\(GetDlgItem\(dlg, (\w+)", proc) == ["ID_DU_CHECK"] and proc.count("ShowWindow") == 1
    assert "t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, y + 1, 55, 18, ID_DU_BUY + row, TR_N(L\"Buy\"));" in template
    for words in ("This family member is already full of youth. No money has been deducted.",
                  "This family member already likes Running. No money has been deducted.",
                  "The appearance is unchanged. No money has been deducted.",
                  "No changes were needed. No money has been deducted."):
        assert f'TR(L"{words}")' in src
