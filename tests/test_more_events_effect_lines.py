"""Every event outcome lists its effect lines, the VV way (the owner, 2026-12-05: "Like VV: on every outcome").

The Virtual Villagers patcher shows every island-event outcome on a result page with one automatic line per effect,
its exact amount written out (VVFP-ref origin/main native/vvfp_story_upgrades/story_graph.inc CG_AUTO_LINES:
"<R> gains <N> health.", "The village gains <N> food."), and "(no effect)" when nothing changes. vf1fun.dll's
custom_events.inc (CeEffectLine, CeLinesFor, CeResultText) makes the same lines for a family, under the outcome's
Result text when it has one: generated, never new event text. More Events, More Events 2's mixers and Custom Events
all use it.

The source checks run everywhere; the line checks build a harness DLL that includes native/vf1fun/vf1fun.cpp and run
it with the vanilla exe in one unicorn address space (tests/kids_emu.py)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "patcher"))
import vf1_custom_events as ce  # noqa: E402
import vf1_more_events as me  # noqa: E402

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
MORE = (ROOT / "native" / "vf1fun" / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
CUSTOM = (ROOT / "native" / "vf1fun" / "custom_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

VILLAGER0 = 0x5B8898 + 0x14640
VILLAGER_SIZE = 0x145FC

CODES = me.EFFECT_CODES
HARNESS = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Line(int code, int a, int b, int target, int person) {
    static wchar_t buf[400];
    CeEffect x = { code, a, b, target };
    CeEffectLine(x, person, buf, 400);
    return buf;
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Result(const int *fx, int n, const wchar_t *result,
                                                                int person, int apply, int ends) {
    static wchar_t buf[65536];
    static CeEffect effects[16];
    for (int k = 0; k < n && k < 16; ++k) { effects[k].code = fx[4 * k]; effects[k].a = fx[4 * k + 1];
                                            effects[k].b = fx[4 * k + 2]; effects[k].target = fx[4 * k + 3]; }
    CeOutcome out = { 1, -1, n, (wchar_t *)result, effects };
    wchar_t *text = CeResultText(out, person, apply != 0, ends != 0);   // a new string, sized for all of it
    wcscpy_s(buf, 65536, text ? text : L"");
    free(text);
    return buf;
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Linef(const wchar_t *format, int n) {
    static wchar_t buf[CE_LINE_CAP];
    CeLinef(buf, CE_LINE_CAP, format, n);
    return buf;
}
extern "C" __declspec(dllexport) int __cdecl T_StatOffset() { return (int)((unsigned char *)Stat(0, STAT_HAPPINESS) - Villager(0)); }
'''


# ===================================================================== always
def _effect_only_outcomes(game="VF1"):
    for ev in me.events_for(game):
        for page in ev.pages:
            for c in page.choices:
                for o in c.outcomes:
                    if o.effects and not o.result.strip():
                        yield ev, c, o


def test_every_effect_only_outcome_gets_its_lines():
    outs = list(_effect_only_outcomes())
    assert len(outs) >= 60                                    # the Ice Cream Truck's Not Today among them
    assert any(ev.title == "The Ice Cream Truck" and c.label == "Not Today" for ev, c, _o in outs)
    handled = {"money", "food", "food_set", "happiness", "health", "energy", "fed", "sick", "cure", "promote",
               "house_mess", "weeds", "clean_house", "clean_yard", "collectible", "tray_item", "remove_sock", "group"}
    kinds = {x.kind for _ev, _c, o in outs for x in o.effects}
    assert kinds <= handled | {"weather"}, kinds - handled
    line = CUSTOM.split("static void CeEffectLine(", 1)[1].split("\n}\n", 1)[0]
    for name in ("CE_MONEY", "CE_FOOD", "CE_FOOD_SET", "CE_HAPPINESS", "CE_HEALTH", "CE_ENERGY", "CE_FED", "CE_SICK",
                 "CE_CURE", "CE_PROMOTE", "CE_HOUSE_MESS", "CE_WEEDS", "CE_CLEAN_HOUSE", "CE_CLEAN_YARD",
                 "CE_COLLECTIBLE", "CE_TRAY_ITEM", "CE_REMOVE_SOCK", "CE_GROUP"):
        assert f"case {name}" in line, name


def test_every_outcome_goes_through_the_one_result_page():
    tell = MORE.split("static bool MeTell(", 1)[1].split("\n}\n", 1)[0]
    assert "wchar_t *text = CeResultText(out, person, apply, true);" in tell and "free(text);" in tell
    answer = MORE.split("static bool MeAnswer(int pick, IgContent *next) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (!MeTell(e, out, gMePlay.person, true, p)) return false;" in answer
    assert "CeApply(" not in answer                               # made once, inside CeResultText
    play = MORE.split("static bool MePlay(int k, int person, void *scene) {", 1)[1].split("\n}\n", 1)[0]
    assert "MeTell(" not in play                  # the panel is sized for the first page only (IgRun): nothing drawn early
    custom = CUSTOM.split("static bool CeAnswer(int k, IgContent *next) {", 1)[1].split("\n}\n", 1)[0]
    assert "wchar_t *result = CeResultText(o, gCePlay.person, true, page < 0);" in custom and "CeApply(" not in custom
    assert "free(result);" in custom
    assert "static void CeHints(" not in CUSTOM
    # the mixers: their lines under their text, then the same effects made
    for name in ("MxTrip", "MxMilestone", "MxNews"):
        body = MORE.split(f"static {'int' if name == 'MxTrip' else 'bool'} {name}(int person, void *scene) {{",
                          1)[1].split("\n}\n", 1)[0]
        assert "MxWithLines(" in body and "CeApplyAll(fx" in body, name


# ===================================================================== emulated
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
    tmp_path = tmp_path_factory.mktemp("effect_lines")
    src = tmp_path / "effect_lines_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "effect_lines_harness.dll"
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
    e.imports.update({
        "QueryPerformanceCounter": lambda emu: (emu.w32(emu.arg(0), 12345) or 1, 4),
        "GetTickCount": lambda emu: (777, 0),
        # CeResultText's malloc / free (the CRT's heap)
        "HeapAlloc": lambda emu: (emu.alloc(max(emu.arg(2), 4)), 12), "HeapFree": lambda emu: (1, 12),
        "GetProcessHeap": lambda emu: (0x5000, 0),
    })
    return e


def _villager(e, i, *, present=True, away=False, career=False):
    v = VILLAGER0 + i * VILLAGER_SIZE
    e.w32(v + 0x2B6C, 3 if career else 0xFFFFFFFF)          # HasCareer: the career is not -1
    e.write(v + 0x13574, b"\x01" if present else b"\x00")
    e.w32(v + 0x2AE0, 1 if present else 0)
    e.write(v + 0x13578, b"\x01" if away else b"\x00")


def _line(e, kind, a, b=None, target=0, person=0):
    return e.wstr(e.call(e.dll_export("T_Line"), (CODES[kind], a & 0xFFFFFFFF, (a if b is None else b) & 0xFFFFFFFF,
                                                 target, person & 0xFFFFFFFF)))


def _page(e, effects, person=0, apply=False, result="", ends=True):
    fx = e.alloc(16 * len(effects) + 16)
    for k, (kind, a, b, target) in enumerate(effects):
        for j, v in enumerate((CODES[kind], a, b, target)):
            e.w32(fx + 16 * k + 4 * j, v & 0xFFFFFFFF)
    words = e.alloc(2 * len(result) + 2)
    e.write(words, result.encode("utf-16-le") + b"\0\0")
    return e.wstr(e.call(e.dll_export("T_Result"),
                         (fx, len(effects), words, person, 1 if apply else 0, 1 if ends else 0)))


def test_the_lines_in_vv_style(emu):
    _villager(emu, 0)
    _villager(emu, 1)
    assert _line(emu, "happiness", -5) == "{name} loses 5 happiness."
    assert _line(emu, "happiness", 10, target=1) == "Everyone gains 10 happiness."
    assert _line(emu, "energy", -20, target=2) == "Everyone else loses 20 energy."
    assert _line(emu, "health", 7) == "{name} gains 7 health."
    assert _line(emu, "fed", 15) == "{name}'s Fed rises by 15."
    assert _line(emu, "money", -15) == "The family loses $15."
    assert _line(emu, "money", 40) == "The family gains $40."
    assert _line(emu, "food", 30) == "The family gains 30 food."
    assert _line(emu, "food", -40) == "The family loses 40 food."
    assert _line(emu, "weeds", 1) == "1 weed grows in the yard."
    assert _line(emu, "weeds", 4) == "4 weeds grow in the yard."
    assert _line(emu, "remove_sock", 1) == "1 sock is picked up."
    assert _line(emu, "group", 1) == "Everyone watches TV."
    assert _line(emu, "group", 2) == "Everyone goes out to the yard."
    assert _line(emu, "clean_house", 0) == "The house is cleaned."
    assert _line(emu, "tray_item", 1) == "An item is put in the tray."
    assert _line(emu, "collectible", 1) == "A collectible appears in the yard."
    assert _line(emu, "sick", 6) == "{name} becomes sick."
    assert _line(emu, "weather", 1) == ""                     # no weather in Virtual Families 1


def test_a_line_only_for_who_it_reaches(emu):
    _villager(emu, 0)
    _villager(emu, 1, away=True)                               # at college: not "everyone else" at home
    assert _line(emu, "happiness", 5, target=2) == ""
    assert _page(emu, [("happiness", 5, 5, 2)]) == "(no effect)"
    assert _line(emu, "promote", 0) == ""                      # no career: nobody is promoted
    _villager(emu, 0, career=True)
    assert _line(emu, "promote", 0) == "{name} is promoted."


def test_the_page_lists_every_line_and_makes_the_effects(emu):
    off = emu.call(emu.dll_export("T_StatOffset"))
    _villager(emu, 0)
    emu.w32(VILLAGER0 + off, 50)
    text = _page(emu, [("happiness", -5, -5, 0)], apply=True)   # the Ice Cream Truck's Not Today
    assert text == "{name} loses 5 happiness."
    assert emu.r32(VILLAGER0 + off) == 45
    # a ranged amount: the panel is sized for the largest; nothing is made without apply
    assert _page(emu, [("happiness", 10, 10, 1), ("energy", -20, -20, 0)]) == \
        "Everyone gains 10 happiness.\n{name} loses 20 energy."
    assert emu.r32(VILLAGER0 + off) == 45


def test_the_lines_go_under_the_result_text_and_no_effect_stays(emu):
    _villager(emu, 0)
    assert _page(emu, [("happiness", 20, 20, 0)], result="a whistling act nobody expected") == \
        "a whistling act nobody expected\n\n{name} gains 20 happiness."
    assert _page(emu, [], result="Nothing happens. (no effect)") == "Nothing happens. (no effect)"   # never twice
    assert _page(emu, [], result="They wave.") == "They wave.\n\n(no effect)"   # a player's outcome: added
    assert _page(emu, [], result="", ends=False) == ""                       # leads on to a page: nothing added
    assert _page(emu, [("weather", 1, 1, 0)]) == "(no effect)"             # no weather in Virtual Families 1


def test_the_panel_is_sized_for_the_largest_amount(emu):
    _villager(emu, 0)
    assert _page(emu, [("money", 10, 60, 0)]) == "The family gains $60."
    assert _page(emu, [("weeds", 3, 6, 0)]) == "6 weeds grow in the yard."


def test_a_result_as_long_as_the_parser_allows_keeps_all_of_it_and_every_line(emu):
    """Codex on #166: a Result over 8,191 characters overflowed a fixed buffer (wcscpy_s: the game closes). The parser
    allows MAX_TEXT (20,000); CeResultText now makes a string the size of all of it, with every effect's line."""
    _villager(emu, 0)
    _villager(emu, 1)
    words = ("The family talks it over. " * 800)[:20000].rstrip()
    many = [("happiness", 5, 5, 0), ("health", -3, -3, 1), ("energy", 7, 7, 2), ("fed", 4, 4, 0),
            ("money", 25, 25, 0), ("food", -10, -10, 0), ("food_set", 50, 50, 0), ("house_mess", 1, 1, 0),
            ("weeds", 4, 4, 0), ("clean_house", 0, 0, 0), ("clean_yard", 0, 0, 0), ("collectible", 0, 0, 0),
            ("tray_item", 0, 0, 0), ("remove_sock", 3, 3, 0), ("happiness", -2, -2, 1), ("health", 9, 9, 0)]
    assert len(many) == 16                                   # CE_MAX_EFFECTS
    text = _page(emu, many, result=words)
    assert text.startswith(words + "\n\n")
    lines = text[len(words) + 2:].split("\n")
    assert len(lines) == 16 and lines[0] == "{name} gains 5 happiness." and lines[-1] == "{name} gains 9 health."
    assert _page(emu, [], result=words) == words + "\n\n(no effect)"


def test_a_line_longer_than_its_buffer_is_cut_never_written_past(emu):
    """A translated effect line is cut at CE_LINE_CAP (_snwprintf_s with _TRUNCATE), never an overflow."""
    fmt = emu.alloc(2 * 3002)
    emu.write(fmt, ("x" * 2990 + " %d").encode("utf-16-le") + b"\0\0")
    got = emu.wstr(emu.call(emu.dll_export("T_Linef"), (fmt, 7)))
    assert got == "x" * 1023


# ===================================================================== Custom Events' sex change and gender presentation
# The owner, 2026-12-13 (item 26): made by vf1gender.dll, found as the Looks area finds it (GetModuleHandleW, then
# GetProcAddress). A stand-in for it here answers VF1Gender_Now / _Presentation and records each change asked for.
@pytest.fixture
def gender(emu):
    state = {"loaded": True, "sex": {0: 0, 1: 1}, "on": {0: 0, 1: 0}, "changed": [], "set": []}
    default = emu.imports["GetModuleHandleW"]

    def module(e):
        if e.arg(0) and e.wstr(e.arg(0)).lower() == "vf1gender.dll":
            return (0x6F000000 if state["loaded"] else 0), 4
        return default(e)

    def now(e):
        slot = e.arg(0)
        e.w32(e.arg(1), state["sex"][slot])
        e.w32(e.arg(2), 3)
        e.w32(e.arg(3), 4)
        return 1, 0

    def change(e):
        state["changed"].append(e.arg(0))
        state["sex"][e.arg(0)] ^= 1
        return 1, 0

    def set_on(e):
        state["set"].append((e.arg(0), e.arg(1)))
        state["on"][e.arg(0)] = e.arg(1)
        return 1, 0

    emu.imports["GetModuleHandleW"] = module
    emu.dyn_procs.update({"VF1Gender_Now": now, "VF1Gender_ChangeSex": change,
                          "VF1Gender_Presentation": lambda e: (state["on"][e.arg(0)], 0),
                          "VF1Gender_SetPresentation": set_on})
    return state


def test_the_sex_change_line_says_the_new_sex_and_the_change_is_made_once(emu, gender):
    _villager(emu, 0)
    _villager(emu, 1)
    assert _line(emu, "sex_change", 0) == "{name} is now female."
    assert _line(emu, "sex_change", 0, person=1) == "{name} is now male."
    assert gender["changed"] == []                               # a line never makes it
    assert _page(emu, [("sex_change", 0, 0, 0)], apply=True) == "{name} is now female."
    assert gender["changed"] == [0]
    assert _page(emu, [("sex_change", 0, 0, 0)]) == "{name} is now male."   # the panel's size: nothing made
    assert gender["changed"] == [0]


def test_the_presentation_line_comes_only_when_it_changes(emu, gender):
    _villager(emu, 0)
    assert _line(emu, "presentation", 0) == ""                   # already their own look
    assert _line(emu, "presentation", 1) == "{name}'s gender presentation changes."
    assert _page(emu, [("presentation", 1, 0, 0)], apply=True) == "{name}'s gender presentation changes."
    assert gender["set"] == [(0, 1)]
    assert _page(emu, [("presentation", 1, 0, 0)], apply=True) == "(no effect)"    # already so: nothing asked
    assert gender["set"] == [(0, 1)]
    assert _page(emu, [("presentation", 0, 0, 0)], apply=True) == "{name}'s gender presentation changes."
    assert gender["set"] == [(0, 1), (0, 0)]


def test_without_change_sex_and_gender_presentation_nothing_is_made(emu, gender):
    gender["loaded"] = False
    _villager(emu, 0)
    assert _line(emu, "sex_change", 0) == "" and _line(emu, "presentation", 1) == ""
    assert _page(emu, [("sex_change", 0, 0, 0), ("presentation", 1, 0, 0)], apply=True) == "(no effect)"
    assert gender["changed"] == [] and gender["set"] == []


def test_nobody_at_home_gets_no_sex_change(emu, gender):
    _villager(emu, 0, present=False)
    assert _line(emu, "sex_change", 0) == ""
    assert _page(emu, [("sex_change", 0, 0, 0)], apply=True, person=0) == "(no effect)"
    assert _page(emu, [("sex_change", 0, 0, 0)], apply=True, person=-1) == "(no effect)"
    assert gender["changed"] == []

