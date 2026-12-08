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
  the price once. Change Appearance's OK charges once only when the head, body or head look changed; Cancel (the
  window closed) writes nothing; a skin tone change alone is free. Both windows' templates hold every control inside
  them;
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
    assert "**The skin tone row needs Skin Tones; Reset to original needs Original Looks.**" in desc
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
    for words in ("Do you want to buy %ls for %ls?\\nPress OK to confirm, or Cancel.", "Press ESC to exit this menu.",
                  "Warning: This will change the family member's head genetics.", "%ls completed.",
                  "Not enough money.", "No changes were needed. No money has been charged."):
        assert words in inc, words
    assert re.findall(r'TR_N\(L"(Grant Youth|Grant Running|Set Age to 18|Change Appearance)"\), TR_N\(L"[^"]+"\), (\d+) \}', inc) == \
        [("Grant Youth", "50000"), ("Grant Running", "40000"), ("Set Age to 18", "50000"), ("Change Appearance", "5000")]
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
static void Reset() { gCharged = gCharges = gAsks = gHeadSets = gWritten = gToneSets = 0; gLastText[0] = 0; }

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
    gDuHeadSet = HeadSetStub; gDuLookWritten = WrittenStub; gDuToneSet = ToneSetStub;
    gFreeCheats = false;
    unsigned char *v = NewRecord(700);
    *(int *)(v + 0x2A60) = 4; *(int *)(v + 0x2A64) = 7;
    DuPick p = {};
    p.who.v = v; p.who.slot = -1; p.who.living = true;
    p.head = p.head0 = 4; p.body = p.body0 = 7; p.look = p.look0 = DU_LOOK_AUTO; p.toneOffered = true; p.tone = p.tone0 = 3;
    // nothing changed: nothing charged or written
    Reset(); gMoney = 10000;
    CHECK(DuPickCommit(p) == DU_NO_CHANGE && gCharges == 0 && gWritten == 0 && gHeadSets == 0 && gToneSets == 0, "unchanged");
    // only the skin tone: free
    p.tone = 5; Reset();
    CHECK(DuPickCommit(p) == DU_DONE && gCharges == 0 && gToneSets == 1 && gWritten == 0, "tone only");
    p.tone = p.tone0 = 5;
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
        { "Villager Upgrades", DuTemplate, false }, { "Change Appearance", DuPickTemplate, true } };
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

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "";
    if (!strcmp(mode, "rules")) return Rules();
    if (!strcmp(mode, "buy")) return Buy();
    if (!strcmp(mode, "pick")) return Pick();
    if (!strcmp(mode, "layout")) return Layout();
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
        f'cl /nologo /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp_path}\\\\" /Fe"{exe}" '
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


@SKIP_WITHOUT_TOOLCHAIN
def test_change_appearance_charges_once_only_when_something_changed(harness_exe):
    assert "pick: ok" in _run(harness_exe, "pick")


@SKIP_WITHOUT_TOOLCHAIN
def test_both_windows_hold_every_control_inside_them(harness_exe):
    out = _run(harness_exe, "layout")
    assert "Villager Upgrades: 15 controls" in out and "Change Appearance: 24 controls" in out


@SKIP_WITHOUT_TOOLCHAIN
def test_head_look_builds_with_w4_wx(tmp_path):
    env = dict(_vs_env(), VF1_BUILD_DIR=str(tmp_path))
    build = subprocess.run(["cmd", "/c", str(NATIVE / "build_headlook.bat")], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    assert (tmp_path / "vf1headlook.dll").is_file()
