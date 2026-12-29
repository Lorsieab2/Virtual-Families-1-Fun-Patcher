"""A Bold New Hair Color (P65) and More Events' "Hair: random" with "If: hair available" (the owner: "hairstyles can
change. same as vv").

The Virtual Villagers patcher's "The Changing Hair Color" (VVFP-ref origin/main
data/event_collection/anthology/an_rel/anrel30_changing_hair.json) gives the villager a random head through its
`appearance` effect with "head": "random" (docs/event-collection/cie-v6-binary.md section 22): any row of the game's
own sheet but the current one, every row fitting every age, the walk's roll k in 0 .. rows - 2 taken one up from the
current row on (native/vvfp_story_upgrades/story_graph.inc CG_LOOK_RANDOM, CGE_APPEARANCE), its line
"<R>'s head changes." and the log's "<name>'s look changed." with the companion's "Appearance changed" record.
Virtual Families 1 has no hair field and no dye: the head row (+0x2A60, 0-49 for each sex, every row fitting every
age) is the face and hairstyle, as Change Appearance and Clothing and Hairstyles write it.

* the event: VV's four answers, three of them giving a new hairstyle, each behind If: hair available with an outcome
  for when it is not; its hair outcomes carry F27, as VV's anrel30 (the main PC, 2026-12-15);
* the codes are the next free ones: effect 21 (after Presentation's 20), condition 6 (after presentation available);
  a player's Custom Events file never holds them;
* the change is written as Change Appearance writes a head (Original Looks told first, the Family Tree portrait,
  Last Names and the Family History log's "Appearance changed" after), the body and the head look never;
* in a process built from vf1fun.cpp (MSVC only): the new row is any allowed row but the current one; If: hair
  available is false when no other row is allowed (and the hair outcome then never comes); the line says what was
  made and the event's Family History record has it.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

import vf1_custom_events as ce
import vf1_more_events as me

NATIVE = ROOT / "native" / "vf1fun"
SOURCE = NATIVE / "vf1fun.cpp"
INC = (NATIVE / "custom_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
MORE = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
TABLE = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

VILLAGER0 = 0x5B8898 + 0x14640
VILLAGER_SIZE = 0x145FC
HEAD, BODY, SEX = 0x2A60, 0x2A64, 0x2A38
CHANGED = "{name}'s hairstyle changes."
REFUSED = "The change to {name}'s hairstyle could not be made."


def _event():
    return next(ev for ev in me.all_events() if ev.more.id == "P65")


def _has_hair(o) -> bool:
    return any(x.kind == "hair" for x in o.effects)


def _body(src: str, signature: str) -> str:
    start = src.index(signature)
    return src[start:src.index("\n}\n", start)]


# ===================================================================== always
def test_the_event_is_vvs_changing_hair_color():
    ev = _event()
    assert ev.title == "A Bold New Hair Color"
    assert (ev.more.who, ev.more.needs, ev.more.pack, ev.more.kind, ev.more.games) == \
        ("teen or adult", (), "names", "popup", ("VF1", "VF2"))
    choices = ev.pages[0].choices
    assert [c.label for c in choices] == ["Try a Vivid Dye", "Ask a Friend to Help", "Choose a Subtle Change",
                                          "Keep the Natural Color"]
    hair = ("hair", 0, ce.TARGET_PERSON)
    happy = ("happiness", 10, ce.TARGET_PERSON)
    got = [[(x.kind, x.a, x.target) for x in o.effects] for c in choices for o in c.outcomes]
    assert got == [[hair, happy], [], [hair], [], [hair], [], [], []]      # VV's A1 (with mood good), B1, C1
    assert sum(len(c.outcomes) for c in choices) <= 8                     # VF1's MeInfo: 8 outcomes an event
    # only (Name), never a pronoun, as VV's (villager)
    assert not re.search(r"(?i)\((?:he/she|his/her|him/her|himself/herself)\)", " ".join(me._event_words(ev)))


def test_the_hair_outcomes_carry_f27_as_vvs():
    """The main PC (2026-12-15): P65 is tagged F27, as VV's anrel30 (VVFP-ref origin/main
    data/event_collection/content_tags/anthology.json: F27 on the event and its hair outcomes a1, b1, c1). As the
    pack's other F27 events (the Presentation ones), the tag is the effect's (EFFECT_FILTERS "hair"): with F27 ticked
    the hair outcomes are left out and each choice's other outcome comes."""
    ev = _event()
    assert ev.content == [] and ev.tags() == {"F27"}
    assert ce.EFFECT_FILTERS["hair"] == ("F27",)
    for c in ev.pages[0].choices:
        for o in c.outcomes:
            assert ce.outcome_tags(o) == ({"F27"} if _has_hair(o) else set()), (c.label, o.result)
    kept = ce.apply_filters(ev, {"F27"}).event                             # F27 ticked: no hair outcome
    assert kept is not None and not any(_has_hair(o) for c in kept.pages[0].choices for o in c.outcomes)
    assert len(kept.pages[0].choices) == 4
    others = set(ce.FILTER_IDS) - {"F27"}
    kept = ce.apply_filters(ev, others).event                              # every other filter: all of it
    assert kept is not None and sum(_has_hair(o) for c in kept.pages[0].choices for o in c.outcomes) == 3
    row = re.search(r'^    \{ TR_N\(L"A Bold New Hair Color"\), 2, -?\d+, -?\d+, 0x[0-9A-F]+u, (0x[0-9A-F]+u), '
                    r'\{ ([^}]*) \}, .*// P65$', TABLE, re.M)
    assert row and row.group(1) == "0x00000000u"
    masks = row.group(2).split(", ")
    assert masks.count("0x04000000u") == 3 and set(masks) == {"0x04000000u", "0x00000000u"}


def test_every_hair_outcome_has_an_if_and_a_fallback_in_its_choice():
    native = {eid: conds for conds, eid in re.findall(
        r'^    \{ TR_N\(L"[^"]*"\), \d, -?\d+, -?\d+, 0x[0-9A-F]+u, 0x[0-9A-F]+u, \{ [^}]* \}, \{ ([^}]*) \}, '
        r'.*// (\w\d\d)$', TABLE, re.M)}
    seen = 0
    for ev in me.all_events():
        for c in ev.pages[0].choices:
            for o in c.outcomes:
                if _has_hair(o):
                    seen += 1
                    assert o.conditions == ["hair available"], (ev.more.id, c.label)
                if o.conditions == ["hair available"]:
                    assert _has_hair(o), (ev.more.id, c.label)
            if any(_has_hair(o) for o in c.outcomes):
                assert [o for o in c.outcomes if not o.conditions and not _has_hair(o)], (ev.more.id, c.label)
    assert seen == 3
    assert native["P65"].split(", ") == ["6", "0", "6", "0", "6", "0", "0", "0"]


def test_the_codes_are_the_next_free_ones():
    codes = {k: v for k, v in me.EFFECT_CODES.items() if v < 23}     # after them: test_custom_event_new_effects.py
    assert codes.pop("sex_change") == 22 == max(codes.values()) + 1     # players' events (test_sex_change_effect.py)
    assert codes.pop("hair") == 21 == max(codes.values()) + 1
    assert len(set(me.EFFECT_CODES.values())) == len(me.EFFECT_CODES)
    conds = dict(me.CONDITIONS)
    assert conds.pop("hair available") == 6 == max(conds.values()) + 1
    assert "enum { CE_HAIR = CE_PRESENTATION + 1 };" in INC and "enum { CE_PRESENTATION = CE_WEATHER + 1 };" in INC
    assert "ME_IF_PRESENTATION, ME_IF_HAIR };" in MORE
    assert "case ME_IF_HAIR: return CeHairReady(person);" in MORE
    assert "{ 21, 0, 0, 0 }" in TABLE
    # More Events only: a player's file never holds them, and the DLL's reader still stops at them
    assert "hair" not in ce.EFFECT_CODES and "hair available" not in ce.CONDITIONS
    mine = ce.parse("Event: Mine\nVersion: 2\nText: hi\nChoice: Go\nOutcome: 1\nIf: hair available\nResult: x\n"
                    "Hair: random\nOutcome: 1\nResult: y\n", "mine.txt")
    assert mine[0].problems and mine[0].more is None
    assert "x->code != CE_PRESENTATION\n                 && x->code != CE_SEX_CHANGE)" in INC
    assert "outcome->condition != CE_IF_PRESENTATION" in INC


@pytest.mark.parametrize("line, why", [("Hair: blue", "Hair: write random"), ("Hair: random everyone",
                                                                                "Hair: write random")])
def test_a_wrong_hair_line_is_refused(line, why):
    text = me.EVENTS_TEXT.split("\nEvent: A Bold New Hair Color\n", 1)[1]
    head = "Event: A Bold New Hair Color\n" + text.replace("Hair: random", line, 1)
    ev = ce.parse(head, "x.txt", more=me.MoreSyntax)[0]
    assert any(why in p for p in ev.problems), ev.problems


def test_the_text_fits_and_every_line_can_be_translated():
    ev = _event()
    assert len(ev.title) <= 60
    assert all(len(c.label) <= 60 for c in ev.pages[0].choices)            # CE_MAX_CHOICE; the answers wrap
    strings = json.loads((ROOT / "data" / "vf1_patch_strings.json").read_text(encoding="utf-8"))
    english = {s["english"] for s in strings["strings"]} if isinstance(strings, dict) else \
        {s["english"] for s in strings}
    for words in (CHANGED, REFUSED, ev.title, ev.pages[0].text.replace("(Name)", "{name}")):
        assert words in english, words
    assert f'TR(L"{CHANGED}")' in INC and f'TR(L"{REFUSED}")' in INC


def test_the_change_is_written_as_change_appearance_writes_a_head():
    make = _body(INC, "static bool CeHairMake(int person) {")
    assert "if (!CeHairReady(person)) return false;" in make
    assert make.index("LooksPatcherChange(person);") < make.index("*Head(person) = ")
    for call in ("SyncTreeLook(person);", "LastNamesLook(person, oldHead, oldBody);",
                 'LogLook(person, oldHead, oldBody, LOG_EN("Random Event"));'):
        assert make.index("*Head(person) = ") < make.index(call), call
    assert "*Body(person) =" not in make and "HeadLook" not in make and "GetRandom" not in make   # CeRandom only
    assert "CeRandom((unsigned)choices)" in make
    # made once, before its line is written, as the presentation (CeLinesFor), and never again in CeApply
    assert "if (x.code == CE_HAIR && draw && !x.b) x.b = CeHairMake(person) ? 1 : -1;" in INC
    assert "case CE_HAIR:\n        if (!x.b) CeHairMake(person);\n        return;" in INC


# ===================================================================== emulated
HARNESS = r'''
#include "@SOURCE@"
static int gTLog[7], gTLogCalls;
static char gTLogHow[64];
static void __cdecl T_LogLook(int who, int oh, int ob, int nh, int nb, int os, int ns, const char *how) {
    gTLog[0] = who; gTLog[1] = oh; gTLog[2] = ob; gTLog[3] = nh; gTLog[4] = nb; gTLog[5] = os; gTLog[6] = ns;
    strncpy_s(gTLogHow, 64, how ? how : "", _TRUNCATE);
    ++gTLogCalls;
}
static void __cdecl T_LogsEvent(int, int, int, int) {}
extern "C" __declspec(dllexport) void __cdecl T_HookLog() { LogsLook = T_LogLook; LogsEvent = (LogsEventFn)T_LogsEvent; }
extern "C" __declspec(dllexport) const int *__cdecl T_LogArgs() { return gTLog; }
extern "C" __declspec(dllexport) int __cdecl T_LogCalls() { return gTLogCalls; }
extern "C" __declspec(dllexport) const char *__cdecl T_LogHow() { return gTLogHow; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_LogEffects() { return gCeLogEffects; }
extern "C" __declspec(dllexport) int __cdecl T_Choices(int rows, int now) { return CeHairChoices(rows, now); }
extern "C" __declspec(dllexport) int __cdecl T_Row(int now, int roll) { return CeHairRow(now, roll); }
extern "C" __declspec(dllexport) int __cdecl T_Ready(int person) { return CeHairReady(person) ? 1 : 0; }
extern "C" __declspec(dllexport) int __cdecl T_Condition(int code, int person) { return MeCondition(code, person) ? 1 : 0; }
extern "C" __declspec(dllexport) int __cdecl T_Roll(const wchar_t *title, int choice, int person) {
    for (int k = 0; k < ME_COUNT; ++k)
        if (wcscmp(gMoreEvents[k].title, title) == 0) return MeRollOutcome(gMoreEvents[k], choice, person);
    return -2;
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Line(int code, int a, int b, int person) {
    static wchar_t buf[400];
    CeEffect x = { code, a, b, 0 };
    CeEffectLine(x, person, buf, 400);
    return buf;
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Result(const int *fx, int n, int person, int apply) {
    static wchar_t buf[8192];
    static CeEffect effects[16];
    for (int k = 0; k < n && k < 16; ++k) { effects[k].code = fx[4 * k]; effects[k].a = fx[4 * k + 1];
                                            effects[k].b = fx[4 * k + 2]; effects[k].target = fx[4 * k + 3]; }
    CeOutcome out = { 1, -1, n, (wchar_t *)L"", effects };
    CeLogBegin();
    wchar_t *text = CeResultText(out, person, apply != 0, true);
    wcscpy_s(buf, 8192, text ? text : L"");
    free(text);
    return buf;
}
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
    tmp_path = tmp_path_factory.mktemp("hair")
    src = tmp_path / "hair_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "hair_harness.dll"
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
        "HeapAlloc": lambda emu: (emu.alloc(max(emu.arg(2), 4)), 12), "HeapFree": lambda emu: (1, 12),
        "GetProcessHeap": lambda emu: (0x5000, 0),
    })
    # Original Looks and Last Names, stood in: each call recorded with the head the person has then
    e.told = []
    default = e.imports["GetModuleHandleW"]

    def handle(emu):
        if emu.arg(0) and emu.wstr(emu.arg(0)).lower() in ("vf1origlook.dll", "vf1last.dll"):
            return 0x6E000000, 4
        return default(emu)

    e.imports["GetModuleHandleW"] = handle
    head = lambda emu, slot: emu.r32(VILLAGER0 + slot * VILLAGER_SIZE + HEAD)  # noqa: E731
    e.dyn_procs.update({
        "VF1OrigLook_PatcherChange": lambda emu: (e.told.append(("origlook", emu.arg(0), head(emu, emu.arg(0))))
                                                  or 0, 0),
        "VF1Last_LookChanged": lambda emu: (e.told.append(("last", emu.arg(0), emu.arg(1), emu.arg(2),
                                                           head(emu, emu.arg(0)))) or 1, 0),
    })
    return e


def _villager(e, i, *, present=True, head=7, body=3, sex=1):
    v = VILLAGER0 + i * VILLAGER_SIZE
    e.write(v + 0x13574, b"\x01" if present else b"\x00")
    e.w32(v + 0x2AE0, 1 if present else 0)                    # health: a living family member
    e.w32(v + HEAD, head)
    e.w32(v + BODY, body)
    e.w32(v + SEX, sex)
    return v


def _wide(e, s):
    at = e.alloc(2 * len(s) + 2)
    e.write(at, s.encode("utf-16-le") + b"\0\0")
    return at


def _page(e, effects, person=0, apply=False):
    fx = e.alloc(16 * len(effects) + 16)
    for k, (kind, a, b, target) in enumerate(effects):
        for j, v in enumerate((me.EFFECT_CODES[kind], a, b, target)):
            e.w32(fx + 16 * k + 4 * j, v & 0xFFFFFFFF)
    return e.wstr(e.call(e.dll_export("T_Result"), (fx, len(effects), person & 0xFFFFFFFF, 1 if apply else 0)))


def test_the_new_row_is_any_allowed_row_but_the_current_one(emu):
    """VV: "random" is any row but the villager's current one, the roll k in 0 .. rows - 2 taken one up from the
    current row on (story_graph.inc CGE_APPEARANCE); VF1's rows are 0-49 for each sex, every row for every age."""
    call = lambda name, *a: emu.call(emu.dll_export(name), tuple(x & 0xFFFFFFFF for x in a))  # noqa: E731
    for now in (0, 7, 48, 49):
        n = call("T_Choices", 50, now)
        assert n == 49
        rows = [call("T_Row", now, k) for k in range(n)]
        assert sorted(rows) == [r for r in range(50) if r != now]          # each allowed row once, never the current
    assert call("T_Choices", 50, 60) == 50 and call("T_Row", 60, 49) == 49   # a row outside the sheet: any row


def test_if_hair_available_is_false_when_no_other_style_is_allowed(emu):
    call = lambda name, *a: emu.call(emu.dll_export(name), tuple(x & 0xFFFFFFFF for x in a))  # noqa: E731
    assert call("T_Choices", 1, 0) == 0 and call("T_Choices", 0, 0) == 0  # no row but the current one: none
    _villager(emu, 0)
    _villager(emu, 1, present=False)
    assert call("T_Ready", 0) == 1
    assert call("T_Ready", 1) == 0 and call("T_Ready", -1) == 0 and call("T_Ready", 30) == 0
    assert call("T_Condition", 6, 0) == 1 and call("T_Condition", 6, 1) == 0 and call("T_Condition", 6, -1) == 0


def test_the_hair_outcome_never_comes_when_it_is_not_available(emu):
    _villager(emu, 0)
    _villager(emu, 1, present=False)
    title = _wide(emu, "A Bold New Hair Color")
    for choice in (0, 1, 2):
        gone = {emu.call(emu.dll_export("T_Roll"), (title, choice, 1)) for _ in range(40)}
        assert gone == {1}, choice                                         # only the outcome for when it cannot
        here = {emu.call(emu.dll_export("T_Roll"), (title, choice, 0)) for _ in range(40)}
        assert here == {0, 1}, choice


def test_the_lines(emu):
    _villager(emu, 0)
    _villager(emu, 1, present=False)
    line = lambda b, person=0: emu.wstr(emu.call(emu.dll_export("T_Line"),  # noqa: E731
                                                 (me.EFFECT_CODES["hair"], 0, b & 0xFFFFFFFF, person & 0xFFFFFFFF)))
    assert line(1) == CHANGED
    assert line(-1) == REFUSED
    assert line(0) == CHANGED                                               # the panel's size: as it can be made
    assert line(0, person=1) == REFUSED


def test_the_effect_changes_only_the_hairstyle_once_and_logs_it(emu):
    emu.call(emu.dll_export("T_HookLog"))
    v = _villager(emu, 0, head=7, body=3, sex=1)
    assert _page(emu, [("hair", 0, 0, 0)]) == CHANGED                      # the panel's size: nothing made
    assert emu.r32(v + HEAD) == 7 and emu.call(emu.dll_export("T_LogCalls")) == 0 and emu.told == []
    seen = set()
    for k in range(12):
        before = emu.r32(v + HEAD)
        text = _page(emu, [("hair", 0, 0, 0), ("happiness", 10, 10, 0)], apply=True)
        assert text == CHANGED + "\n{name} gains 10 happiness."
        after = emu.r32(v + HEAD)
        assert after != before and 0 <= after < 50 and emu.r32(v + BODY) == 3 and emu.r32(v + SEX) == 1
        seen.add(after)
        # the Family History log: the event's line, and Change Appearance's "Appearance changed" record
        assert emu.call(emu.dll_export("T_LogCalls")) == k + 1                # made once
        args = [emu.rs32(emu.call(emu.dll_export("T_LogArgs")) + 4 * i) for i in range(7)]
        assert args == [0, before, 3, after, 3, 1, 1]
        assert emu.cstr(emu.call(emu.dll_export("T_LogHow"))) == "Random Event"
        assert "'s hairstyle changes.\n" in emu.wstr(emu.call(emu.dll_export("T_LogEffects")))
        # Original Looks is told before the write, Last Names after it, each once
        assert emu.told == [("origlook", 0, before), ("last", 0, before, 3, after)]
        emu.told.clear()
    assert len(seen) > 3                                                   # drawn, not one fixed row


def test_nothing_is_written_for_someone_not_at_home(emu):
    emu.call(emu.dll_export("T_HookLog"))
    v = _villager(emu, 1, present=False, head=9)
    assert _page(emu, [("hair", 0, 0, 0)], person=1, apply=True) == REFUSED
    assert emu.r32(v + HEAD) == 9 and emu.call(emu.dll_export("T_LogCalls")) == 0 and emu.told == []
