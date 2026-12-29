"""Custom Events' "Sex change: yes" (owner item #26): the Virtual Villagers patcher's "sex_change" effect (code 22; the
VVFP repository's docs/event-collection/cie-v6-binary.md section 29) for a player's own event.

* the parser reads it for the event's person only, asks for Version: 3, and tags it F27;
* the numbers and the file version are the DLL's (custom_events.inc CE_SEX_CHANGE 22, CE_FILE_VERSION 3); an event
  without it keeps its older version, so nothing changes for the events players already have;
* no More Events event has it (owner's answer Q60: that pack changes presentation only);
* the Custom Event Library offers it and writes it back as the patcher reads it;
* in a process built from vf1fun.cpp (MSVC only): without vf1gender.dll, or with one that has not started, the change
  is not made and the line says so; with a stand-in vf1gender.dll its Change sex is called exactly once for each
  outcome shown, the line says the new sex, a file it cannot write is a refusal, and applying the outcome afterwards
  never changes it back; the loader refuses a sex change in an older version's file or with a wrong field.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import vf1_custom_event_library as lib
import vf1_custom_events as ce
import vf1_more_events as me
from test_presentation_effect import INC, VCVARS, _body, _build, one
from conftest import ROOT

EVENT = """\
Event: A New Chapter
Version: 3
Text: {name} has something to tell the family.
Choice: Listen
    Result: Everyone hugs.
    Sex change: yes
    Happiness: +10 everyone
"""


# ===================================================================== the format
def test_it_is_read_for_the_events_person():
    ev = one(EVENT)
    assert ev.ok, ev.problems
    assert [(x.kind, x.a, x.b, x.target) for x in ev.pages[0].choices[0].outcomes[0].effects] == \
        [("sex_change", 0, 0, 0), ("happiness", 10, 0, 1)]
    data, report = ce.compile_events([ev])
    assert report == ["t.txt: A New Chapter: ready (asks 'at your own risk' when you pick it)"]     # a change for good
    assert data.decode().startswith("VF1CE\t3\r\n") and "\r\nX\t22\t0\t0\t0\r\n" in data.decode()


@pytest.mark.parametrize("value", ["everyone", "no", "female", "yes everyone"])
def test_anything_but_yes_is_refused(value):
    assert one(f"Event: X\nVersion: 3\nText: y\nSex change: {value}\n").problems == \
        ["line 4: Sex change: write yes (it is for the event's person)"]


@pytest.mark.parametrize("version", ["", "Version: 1\n", "Version: 2\n"])
def test_an_event_with_it_says_version_3(version):
    line = 3 + bool(version)
    assert one(f"Event: X\n{version}Text: y\nSex change: yes\n").problems == [
        f"line {line}: Sex change: needs Version: 3 (older patchers then leave it out instead of misreading it)"]


@pytest.mark.parametrize("version", ["", "Version: 1\n", "Version: 2\n"])
def test_an_older_events_indented_line_stays_text(version):
    """"  Sex change: ..." in a text or a result, written before there was such an effect."""
    ev = one(f"Event: X\n{version}Text: The vet's list:\n  Sex change: no longer offered\n"
             "Choice: Go\n    Result: She reads:\n    Sex change: yes\n    Money: +5\n")
    assert ev.ok, ev.problems
    assert ev.pages[0].text == "The vet's list: Sex change: no longer offered"
    outcome = ev.pages[0].choices[0].outcomes[0]
    assert outcome.result == "She reads: Sex change: yes" and [x.kind for x in outcome.effects] == ["money"]


def test_other_events_keep_their_version():
    plain = one("Event: X\nText: y\nMoney: +5\n")
    dressed = one("Event: X\nVersion: 2\nText: y\nPresentation: other\n")
    assert [ce.needed_version(e) for e in (plain, dressed, one(EVENT))] == [1, 2, 3]
    assert ce.compile_events([plain])[0].startswith(b"VF1CE\t1\r\n")
    assert ce.compile_events([dressed, plain])[0].startswith(b"VF1CE\t2\r\n")
    assert ce.compile_events([one(EVENT), dressed])[0].startswith(b"VF1CE\t3\r\n")


def test_f27_keeps_it_out():
    ev = one(EVENT)
    assert ce.outcome_tags(ev.pages[0].choices[0].outcomes[0]) == {"F27"}
    data, report = ce.compile_events([ev], {"F27"})
    assert data == b"VF1CE\t1\r\n" and report == [
        "t.txt: A New Chapter: kept out by your content filters F27 (every outcome of a choice)"]


def test_the_numbers_agree_with_the_dll_and_no_pack_event_has_it():
    assert ce.EFFECT_CODES["sex_change"] == 22 and me.MORE_CODES["hair"] == 21 and ce.EVENT_VERSION == 3
    assert "enum { CE_SEX_CHANGE = CE_HAIR + 1 };" in INC
    more = (ROOT / "native" / "vf1fun" / "more_events_data.inc")
    source = (ROOT / "patcher" / "vf1_more_events.py").read_text(encoding="utf-8")
    assert "Sex change:" not in source
    if more.is_file():
        assert "{ 22, 0, 0, 0 }" not in more.read_text(encoding="utf-8")


# ===================================================================== the Custom Event Library
def test_the_library_offers_it_and_writes_it_back():
    assert lib.effect_line(lib.new_effect("sex_change")) == "Sex change: yes"
    assert lib.describe_effect(lib.new_effect("sex_change")) == \
        "The event's family member's sex changes (a pregnancy goes on)"
    text = lib.write_event(one(EVENT)).text
    assert text.startswith("Event: A New Chapter\nVersion: 3\n") and "    Sex change: yes\n" in text
    assert one(text).ok


# ===================================================================== the in-game window
def test_the_in_game_editor_offers_it_and_a_filter_names_it():
    assert "CeComboAdd(dlg, ID_WO_KIND, CeKindName(CE_SEX_CHANGE), CE_SEX_CHANGE);" in \
        _body("static INT_PTR CALLBACK CeOutcomeProc(")
    for function in ("static void CeDescribe(const CeEvent &ev, CeBuf &b) {", "static wchar_t *CeNotOfferedNote() {",
                     "static bool CeBuy(HWND owner, int index, int who) {"):
        assert "CE_SEX_CHANGE)" in _body(function), function


# ===================================================================== in a process built from vf1fun.cpp
STAND_IN = r'''
#include <windows.h>
static int gCalls, gSex;
static bool Has(const char *name) { return GetEnvironmentVariableA(name, 0, 0) != 0; }
// person 0 is at home; the real DLL answers 0 / -1 until its Startup succeeded, and 0 when its file cannot be written
extern "C" __declspec(dllexport) int __cdecl VF1Gender_Now(int slot, int *sex, int *head, int *body) {
    if (slot != 0 || Has("STAND_IN_NOT_STARTED")) return 0;
    *sex = gSex; *head = 1; *body = 1;
    return 1;
}
extern "C" __declspec(dllexport) int __cdecl VF1Gender_ChangeSex(int slot) {
    ++gCalls;
    if (slot != 0) return -1;
    if (Has("STAND_IN_CANNOT_WRITE")) return 0;
    gSex = 1 - gSex;
    return 1;
}
extern "C" __declspec(dllexport) int __cdecl T_State(int *sex) { *sex = gSex; return gCalls; }
'''

HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    char b[8192]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
typedef int (__cdecl *StateFn)(int *);
static HMODULE gStand;
static void State() {
    int sex = -1, n = gStand ? ((StateFn)GetProcAddress(gStand, "T_State"))(&sex) : 0;
    printf("|%d|%d\n", n, sex);
}
// An outcome as CeAnswer shows it: its lines (which make the change), then CeApplyAll on the same effects.
static void Show(int person) {
    CeEffect fx[1] = { { CE_SEX_CHANGE, 0, 0, 0 } };
    wchar_t text[CE_LINES_CAP];
    CeLinesFor(fx, 1, person, false, text, CE_LINES_CAP);   // the panel's size: nothing made
    printf("sized|"); Put(text); State();
    CeLinesFor(fx, 1, person, true, text, CE_LINES_CAP);
    CeApplyAll(fx, 1, person);
    printf("shown|"); Put(text); State();
}
int wmain(int argc, wchar_t **argv) {
    _setmode(_fileno(stdout), _O_BINARY);
    gStand = argc > 2 ? LoadLibraryW(argv[2]) : 0;
    wcscpy_s(SettingsPath, MAX_PATH, argv[1]);
    swprintf(gCeWrittenFile, MAX_PATH, L"%ls.no written events", argv[1]);
    LoadCustomEvents();
    printf("events|%d|", gCustomEventCount); Put(gCeLoadWhy); printf("\n");
    if (gCustomEventCount) {
        const CeEvent *list[1] = { &gCustomEvents[0] };
        printf("version|%d\n", CeNeededVersion(list, 1));
        gCustomEvents[0].written = true;
        printf("kept out|%d", CeKeptOut(gCustomEvents[0]) ? 1 : 0);
        gContentFilters |= 1u << 26;
        printf("|%d\n", CeKeptOut(gCustomEvents[0]) ? 1 : 0);
    }
    Show(0);
    Show(0);
    Show(-1);
    return 0;
}
'''


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat)")
    tmp = tmp_path_factory.mktemp("sex_change")
    exe = _build(tmp, "sexchange", HARNESS.replace("@SOURCE@", (ROOT / "native" / "vf1fun" / "vf1fun.cpp").as_posix()),
                 False)
    stand = tmp / "stand-in"
    stand.mkdir()
    return exe, _build(stand, "vf1gender", STAND_IN, True), tmp


def _run(built, *extra, data: bytes | None = None, **env) -> list[str]:
    exe, _dll, tmp = built
    (tmp / ce.COMPILED_NAME).write_bytes(ce.compile_events([one(EVENT)])[0] if data is None else data)
    run = subprocess.run([str(exe), str(tmp / "settings.ini"), *map(str, extra)], capture_output=True, timeout=60,
                         env=dict(os.environ, **env))
    assert run.returncode == 0, run.stderr
    return run.stdout.decode("utf-8").splitlines()


REFUSED = "The change to {name}'s sex could not be made."


def test_with_the_gender_dll_the_sex_is_changed_once_for_each_outcome(built):
    assert _run(built, built[1]) == [
        "events|1|", "version|3", "kept out|0|1",
        "sized|{name} is now female.|0|0", "shown|{name} is now female.|1|1",
        "sized|{name} is now male.|1|1", "shown|{name} is now male.|2|0",
        f"sized|{REFUSED}|2|0", f"shown|{REFUSED}|2|0"]


def test_without_the_gender_dll_nothing_is_changed_and_the_line_says_so(built):
    assert _run(built)[3:] == [f"sized|{REFUSED}|0|-1", f"shown|{REFUSED}|0|-1"] * 3


def test_a_gender_dll_that_did_not_start_changes_nothing(built):
    assert _run(built, built[1], STAND_IN_NOT_STARTED="1")[3:] == [f"sized|{REFUSED}|0|0", f"shown|{REFUSED}|0|0"] * 3


def test_a_file_that_cannot_be_written_is_a_refusal_tried_once(built):
    assert _run(built, built[1], STAND_IN_CANNOT_WRITE="1")[3:7] == [
        "sized|{name} is now female.|0|0", f"shown|{REFUSED}|1|0",
        "sized|{name} is now female.|1|0", f"shown|{REFUSED}|2|0"]


@pytest.mark.parametrize("old, new", [("VF1CE\t3", "VF1CE\t2"), ("X\t22\t0\t0\t0", "X\t22\t1\t0\t0"),
                                      ("X\t22\t0\t0\t0", "X\t22\t0\t1\t0"), ("X\t22\t0\t0\t0", "X\t22\t0\t0\t1"),
                                      ("X\t22\t", "X\t21\t")],
                         ids=["older version", "a", "b", "everyone", "a hairstyle"])
def test_the_loader_refuses_a_wrong_line(built, old, new):
    text = ce.compile_events([one(EVENT)])[0].decode()
    assert text.count(old) == 1
    first = _run(built, data=text.replace(old, new).encode())[0]
    assert first.startswith("events|0|") and len(first) > len("events|0|")
