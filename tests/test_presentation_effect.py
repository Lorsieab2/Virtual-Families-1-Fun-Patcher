"""The gender presentation effect and If: presentation available (owner's answers Q60 and Q63, 2026-12-14).

The Virtual Villagers patcher's effect "presentation" (code 23; VVFP-ref origin/main docs/event-collection/
cie-v6-binary.md section 34, src/vv_player_events.py OTHER PRESENTATION <who> / OWN PRESENTATION <who>): the person
keeps the sex the game records and is drawn with the other sex's look, or their own again. "The Person They Have
Always Been changes presentation only (look and clothes); the recorded sex stays", so no More Events event
has a sex change (players' events do: tests/test_sex_change_effect.py).
Players' Custom Events have it as well as More Events (Q63).

* the parser reads Presentation: other / own and If: presentation available in a player's file and in More Events,
  and refuses a choice whose every outcome has an If:;
* the numbers are the DLL's (custom_events.inc CE_PRESENTATION 20, CE_IF_PRESENTATION 5, more_events.inc
  ME_IF_PRESENTATION 5);
* F27 "Lasting changes to a villager" drops a presentation outcome, in the patcher and for an event written in the
  game;
* vf1gender.dll is only looked up (GetModuleHandle, GetProcAddress), never loaded;
* in a process built from vf1fun.cpp (MSVC only): without vf1gender.dll the If: leaves the outcome out and the effect
  says it could not be made; with a stand-in vf1gender.dll the writer is called once with (person, 1) or (person, 0);
  the DLL's loader reads the If: the patcher wrote;
* the Custom Event Library offers it and writes it (and an If:) back as the patcher reads it;
* the in-game Write an Event window's Outcome window offers it as the Virtual Villagers patcher's event editor does
  (VVFP-ref origin/main src/vv_cie_library_window.py:123-136, :347-349 and :2775-2787: "A villager's gender
  presentation", the other sex's look or their own again; its in-game Custom Island Event editor,
  native/vvfp_story_upgrades/story_custom_ui.inc with dialog 303, offers none), and an event written there is saved
  as the patcher compiles Presentation: other / own (tests/test_vf1fun_dialogs.py runs it, MSVC only).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

import vf1_custom_event_library as lib
import vf1_custom_events as ce
import vf1_more_events as me

INC = (ROOT / "native" / "vf1fun" / "custom_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
MORE = (ROOT / "native" / "vf1fun" / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

EVENT = """\
Event: A New Look
Version: 2
Text: {name} tries clothes in another style.
Choice: Try the New Look
    Outcome: 1
    If: presentation available
    Result: It feels right.
    Presentation: other
    Happiness: +10 person
    Outcome: 1
    Result: Maybe another day.
Choice: Change Back
    Presentation: own person
"""


def one(text: str, more=None) -> ce.CustomEvent:
    events = ce.parse(text, "t.txt", more=more)
    assert len(events) == 1
    return events[0]


# ===================================================================== the format
@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
def test_the_effect_and_the_condition_are_read_in_both_lists(more):
    ev = one(EVENT, more)
    assert ev.ok, ev.problems
    first, plain = ev.pages[0].choices[0].outcomes
    assert first.conditions == ["presentation available"] and plain.conditions == []
    assert [(x.kind, x.a, x.b, x.target) for x in first.effects] == [("presentation", 1, 0, 0), ("happiness", 10, 0, 0)]
    back = ev.pages[0].choices[1].outcomes[0]
    assert [(x.kind, x.a) for x in back.effects] == [("presentation", 0)]
    # on / off are the same words; "person" is the only one it can happen to
    assert one("Event: X\nVersion: 2\nText: y\nPresentation: on\n", more).pages[0].choices[0].outcomes[0].effects[0].a == 1
    assert one("Event: X\nVersion: 2\nText: y\nPresentation: off\n", more).pages[0].choices[0].outcomes[0].effects[0].a == 0


@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
@pytest.mark.parametrize("line, why", [
    ("Presentation: sideways", "Presentation: write other or own (the event's person)"),
    ("Presentation: other everyone", "Presentation: write other or own (the event's person)"),
    ("Presentation:", "Presentation: write other or own (the event's person)"),
])
def test_a_wrong_presentation_line_is_refused(more, line, why):
    ev = one(f"Event: X\nVersion: 2\nText: y\n{line}\n", more)
    assert ev.problems == [f"line 4: {why}"]


def test_a_player_file_has_only_the_presentation_condition():
    ev = one("Event: X\nVersion: 2\nText: y\nChoice: A\n    Outcome: 1\n    If: at most 5 weeds\n    Outcome: 1\n")
    assert ev.problems == ["line 6: If: write presentation available"]
    ev = one("Event: X\nVersion: 2\nText: y\nChoice: A\n    Outcome: 1\n    If: presentation available\n"
             "    If: presentation available\n    Outcome: 1\n")
    assert ev.problems == ["line 7: this outcome already has an If:"]


@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
def test_a_choice_needs_an_outcome_for_when_the_condition_fails(more):
    ev = one("Event: X\nVersion: 2\nText: y\nChoice: Try\n    If: presentation available\n    Presentation: other\n", more)
    assert ev.problems == ["line 4: a choice with an If: outcome needs another outcome with no If: (it comes when "
                           "the If: is not true)"]


def test_the_compiled_line_carries_the_condition_only_when_there_is_one():
    data, report = ce.compile_events([one(EVENT)])
    lines = data.decode("utf-8").split("\r\n")
    assert report == ["t.txt: A New Look: ready"]
    assert "O\t1\t-1\t2\tIt feels right.\t5" in lines and "X\t20\t1\t0\t0" in lines
    assert "O\t1\t-1\t0\tMaybe another day." in lines                        # no If: no field (the old lines)
    assert "X\t20\t0\t0\t0" in lines


# ===================================================================== the numbers are the DLL's
def test_the_numbers_agree_with_the_dll():
    assert ce.EFFECT_CODES["presentation"] == me.EFFECT_CODES["presentation"] == 20
    assert "enum { CE_COLLECTIBLE = CE_CLEAN_YARD + 1, CE_TRAY_ITEM, CE_REMOVE_SOCK, CE_GROUP, CE_WEATHER };" in INC
    assert me.MORE_CODES["weather"] == 19
    assert "enum { CE_PRESENTATION = CE_WEATHER + 1 };" in INC
    assert ce.CONDITIONS == {"presentation available": 5} and me.CONDITIONS["presentation available"] == 5
    assert "enum { CE_IF_PRESENTATION = 5 };" in INC
    assert "enum { ME_IF_FEW_WEEDS = 1, ME_IF_MANY_WEEDS, ME_IF_TIDY, ME_IF_UNTIDY, ME_IF_PRESENTATION, ME_IF_HAIR };" in MORE
    assert list(me.CONDITIONS.values()) == [1, 2, 3, 4, 5, 6]   # 6: hair available (More Events only)
    assert "case ME_IF_PRESENTATION: return CePresentationReady(person);" in MORE
    # the native table writes the If: number (an event with one, as the packs' events will be)
    ev = one(EVENT, me.MoreSyntax)
    assert [me.CONDITIONS[o.conditions[0]] if o.conditions else 0 for c in ev.pages[0].choices for o in c.outcomes] \
        == [5, 0, 0]


def test_the_gender_dll_is_only_looked_up_never_loaded():
    helpers = INC.split("// ---- the gender presentation (CE_PRESENTATION)", 1)[1].split("\n// One effect on one", 1)[0]
    assert 'HMODULE m = GetModuleHandleW(L"vf1gender.dll");' in helpers
    assert "GetProcAddress(m, name)" in helpers and "LoadLibrary" not in helpers
    assert 'CeGenderProc("VF1Gender_SetPresentation")' in helpers
    assert "return SetPresentationLogged(person, on ? 1 : 0) == 1;" in helpers       # the Looks area's own call
    assert "LoadLibrary" not in INC
    # the effect's line says what was made (CeLinesFor makes it first, once)
    assert "if (x.code == CE_PRESENTATION && draw && !x.b) x.b = CePresentationMake(person, x.a) ? 1 : -1;" in INC
    assert "if (!x.b) CePresentationMake(person, x.a);" in INC


def test_the_effect_lines_words():
    line = INC.split("static void CeEffectLine(", 1)[1].split("\n}\n", 1)[0]
    case = line.split("case CE_PRESENTATION:", 1)[1]
    for words in ("The change to {name}'s style could not be made.", "{name} now dresses in the other style.",
                  "{name} is back to their own style."):
        assert f'TR(L"{words}")' in case


# ===================================================================== F27
def test_f27_drops_a_presentation_outcome():
    ev = one(EVENT)
    assert ce.outcome_tags(ev.pages[0].choices[0].outcomes[0]) == {"F27"}
    assert ce.filters_mask({"F27"}) == 1 << 26
    assert "static const unsigned kCeLastingFilter = 1u << 26;" in INC
    kept = ce.apply_filters(ev, {"F27"})
    assert kept.event is None and kept.every_outcome     # Change Back has only its presentation outcome
    ev = one(EVENT.split("Choice: Change Back")[0])
    out = ce.apply_filters(ev, {"F27"}).event
    assert [o.result for o in out.pages[0].choices[0].outcomes] == ["Maybe another day."]
    data, report = ce.compile_events([ev], {"F27"})
    assert "X\t20" not in data.decode() and report == ["t.txt: A New Look: ready"]
    # More Events: the outcome's filters in the native table
    ev = one(EVENT, me.MoreSyntax)
    assert ce.filters_mask(ce.outcome_tags(ev.pages[0].choices[0].outcomes[0])) == 1 << 26
    # an event written in the game: refused while F27 is ticked, and kept out when it is ticked after
    valid = INC.split("static bool CeEffectValid(", 1)[1].split("\n}\n", 1)[0]
    assert "case CE_PRESENTATION:\n        if (filters & kCeLastingFilter) {" in valid
    kept_out = INC.split("static unsigned CeKeptOutBy(const CeEvent &ev) {", 1)[1].split("\n}\n", 1)[0]
    assert "(gContentFilters & kCeLastingFilter) && CeEventHas(ev, CE_PRESENTATION)" in kept_out


# ===================================================================== the Custom Event Library
def test_the_library_offers_it_and_writes_it_back():
    assert "presentation" in lib.EFFECT_ORDER and set(lib.EFFECT_ORDER) == set(ce.EFFECT_CODES)
    assert lib.effect_line(lib.new_effect("presentation")) == "Presentation: other"
    assert lib.effect_line(ce.Effect("presentation", 0)) == "Presentation: own"
    assert lib.describe_effect(ce.Effect("presentation", 1)) == "The event's family member dresses in the other style"
    ev = one(EVENT)
    text = lib.write_event(ev).text
    assert "    If: presentation available\n" in text and "    Presentation: own\n" in text
    again = one(text)
    assert again.ok and [(o.conditions, [(x.kind, x.a) for x in o.effects]) for o in again.pages[0].choices[0].outcomes] \
        == [(["presentation available"], [("presentation", 1), ("happiness", 10)]), ([], [])]


# ===================================================================== the in-game Write an Event window
DIALOGS = (ROOT / "tests" / "test_vf1fun_dialogs.py").read_text(encoding="utf-8").replace("\r\n", "\n")


def _body(name: str) -> str:
    return INC.split(name, 1)[1].split("\n}\n", 1)[0]


def _joined(code: str) -> str:
    """C source with its string literals' line continuations joined ("..." L"..." becomes one literal)."""
    return re.sub(r'"\s*\n\s*L"', "", code)


def test_a_written_event_kept_out_says_which_filter_keeps_it_out():
    """As Codex found in the Virtual Families 2 patcher (#765, "Report F27 in the shared event-filter refusal
    messages"): a written event the Content Filters keep out only for its gender presentation (F27) was described,
    listed under "Not offered:", refused and logged as sickness ("It can make someone sick ... (F08)", "untick F08"),
    and a draft refused for F27 was logged as F08. Each now names the filter that keeps it out (CeKeptOutBy): F08,
    F27 or both."""
    by = _body("static unsigned CeKeptOutBy(const CeEvent &ev) {")
    assert "(gContentFilters & kCeSickFilter) && CeEventSickens(ev)" in by
    assert "(gContentFilters & kCeLastingFilter) && CeEventHas(ev, CE_PRESENTATION)" in by
    assert "return CeKeptOutBy(ev) != 0;" in _body("static bool CeKeptOut(const CeEvent &ev) {")
    lasting = "change a gender presentation"
    describe = _joined(_body("static void CeDescribe(const CeEvent &ev, CeBuf &b) {"))
    assert "kept & kCeSickFilter" in describe and "kept & kCeLastingFilter" in describe
    assert f'TR(L"It can {lasting}, which your Content Filters keep out (F27), so it is not played.")' in describe
    note = _joined(_body("static wchar_t *CeNotOfferedNote() {"))
    assert f'TR(L"%.80ls: it can {lasting}, which your Content Filters keep out (F27).")' in note
    buy = _joined(_body("static bool CeBuy(HWND owner, int index, int who) {"))
    assert "CeKeptOutBy(ev)" in buy
    for words in (f'This event can {lasting}, and your Content Filters keep lasting changes to a family member out '
                  '(F27). Edit the event to take the change out, or untick F27 in the patcher.',
                  'Your Content Filters keep lasting changes to a family member out (F27).',
                  'Your Content Filters keep serious illness and lasting changes to a family member out (F08, F27).'):
        assert words in buy, words
    queue = _joined(_body("static int CeQueueDraft(HWND dlg) {"))
    assert "CeDraftProblem(title, text, d, gContentFilters & kCeLastingFilter)" in queue
    assert 'LOG_EN(L"Your Content Filters keep lasting changes to a family member out (F27).")' in queue
    assert 'LOG_EN(L"Your Content Filters keep serious illness out (F08).")' in queue


def test_the_outcome_window_offers_the_presentation_as_vvs_editor_does():
    init = _body("static INT_PTR CALLBACK CeOutcomeProc(")
    assert "CeComboAdd(dlg, ID_WO_KIND, CeKindName(CE_PRESENTATION), CE_PRESENTATION);" in init
    # the choice box is the sickness's or the style's, as the effect picked (VV: the other sex's look or their own)
    fill = _body("static void CeFillChoice(HWND dlg, int code) {")
    assert fill.index('TR(L"The other style"), 1') < fill.index('TR(L"Their own style"), 0')
    assert 'TR(L"Allergies"), 6' in fill and 'TR(L"An upset stomach"), 2' in fill
    show = _body("static void CeShowKind(HWND dlg) {")
    assert "code == CE_SICK || code == CE_PRESENTATION" in show and "CeFillChoice(dlg, code);" in show
    assert 'code == CE_PRESENTATION ? TR(L"Style:")' in show and ': TR(L"Sickness:")' in show
    assert 'ID_WO_CHOICE_LABEL, TR_N(L"Sickness:")' in _body("static Template &CeOutcomeTemplate() {")
    assert "if (code == CE_PRESENTATION) x.a = choice;" in _body("static bool CeEffectFromBoxes(")
    hint = _joined(_body("static const wchar_t *CeKindHint(int code) {").split("case CE_PRESENTATION:", 1)[1])
    assert "(gContentFilters & kCeLastingFilter)" in hint
    for words in ("The event's person dresses in the other sex's style, or in their own again; the recorded sex "
                  "stays. It needs Change Sex and Gender Presentation: without it the change is not made.",
                  "Your Content Filters keep out lasting changes to a family member (F27), so an event written here "
                  "can't change a gender presentation."):
        assert f'TR(L"{words}")' in hint, words


def test_an_event_written_in_the_game_has_the_presentation_lines_the_patcher_compiles():
    written = DIALOGS.split('WRITTEN_TEXT = """\\\n', 1)[1].split('"""', 1)[0].replace("\\\\", "\\")
    assert "    Presentation: other\n    Presentation: own\n" in written
    events = ce.parse(written, "w.txt")
    assert [e.problems for e in events] == [[], [], []]
    lines = ce.compile_events(events)[0].decode("utf-8").split("\r\n")
    assert "X\t20\t1\t0\t0" in lines and "X\t20\t0\t0\t0" in lines
    # the harness writes the same two effects through the Outcome window's boxes, and checks their refusals
    assert 'Fx(CE_PRESENTATION, L"", L"", 0, 1), Fx(CE_PRESENTATION, L"", L"", 0, 0)' in DIALOGS
    for row in ('{ CE_PRESENTATION, L"", L"", 0, 1, 0, true }', '{ CE_PRESENTATION, L"", L"", 0, 0, 0, true }',
                '{ CE_PRESENTATION, L"", L"", 0, 2, 0, false }',
                '{ CE_PRESENTATION, L"", L"", 0, 1, 1u << 26, false }'):
        assert row in DIALOGS, row
    # its hints fit the Outcome window (RuntimeFit), with F27 ticked too
    assert "for (int code = CE_MONEY; code <= CE_PRESENTATION; ++code)" in DIALOGS
    assert "gContentFilters |= kCeLastingFilter;" in DIALOGS

# ===================================================================== the review (2026-12-14)
# 1. If: presentation available is the effect's own readiness: vf1gender.dll installed AND started (its Startup
#    succeeded) and the event's person known to it -- VF1Gender_Presentation(person) >= 0, which is -1 until Startup
#    has installed its draws (vf1gender.cpp gInstalled), as VV's VvfpGenderPresentationInstalled (gender_presentation.h).
def test_the_condition_is_the_effects_own_readiness_for_the_events_person():
    ready = _body("static bool CePresentationReady(int person) {")
    assert 'CeGenderProc("VF1Gender_Presentation")' in ready and "now(person) >= 0" in ready
    assert "person >= 0" in ready
    holds = _body("static bool CeConditionHolds(int condition, int person) {")
    assert "CePresentationReady(person)" in holds and "CePresentationAvailable" not in holds
    roll = _body("static int CeRollOutcome(const CeChoice &c, int person) {")
    assert roll.count("CeConditionHolds(c.outcomes[o].condition, person)") == 2
    assert "CeRollOutcome(c, gCePlay.person)" in INC
    more = MORE.split("static bool MeCondition(int code, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert "case ME_IF_PRESENTATION: return CePresentationReady(person);" in more
    assert MORE.count("MeCondition(e.conditions[first + o], person)") == 2
    assert "MeRollOutcome(e, pick, gMePlay.person)" in MORE
    line = _body("static void CeEffectLine(").split("case CE_PRESENTATION:", 1)[1].split("return;", 1)[0]
    assert "!CePresentationReady(person)" in line and "CePresentationAvailable" not in line
    # VV's own check is the installed export (gender_presentation.h vvfp_gp_find); the export alone is never enough
    assert "static bool CePresentationAvailable()" not in INC


# 2. A ticked filter can leave a choice only outcomes with an If:: the event is then kept out, as when a choice loses
#    every outcome (when the If: is not true, nothing could come).
FALLBACK = """\
Event: Fallback Dropped
Version: 2
Text: y
Choice: Try
    Outcome: 1
    If: presentation available
    Presentation: other
    Outcome: 1
    Sick: allergies person
"""


def test_a_filter_that_drops_the_fallback_keeps_the_event_out():
    ev = one(FALLBACK)
    assert ev.ok, ev.problems
    kept = ce.apply_filters(ev, {"F08"})
    assert kept.event is None and kept.every_outcome and kept.filters == ("F08",)
    assert kept.reason == "content filters F08 (every outcome of a choice that has no If:)"
    data, report = ce.compile_events([ev], {"F08"})
    assert report == ["t.txt: Fallback Dropped: kept out by your content filters F08 (every outcome of a choice)"]
    assert data.decode() == "VF1CE\t1\r\n"
    assert ce.apply_filters(ev, {"F02"}).event is not None                  # a filter it does not touch


def test_an_answer_with_no_outcome_left_shows_no_effect_and_logs_it():
    answer = _body("static bool CeAnswer(int k, IgContent *next) {")
    assert "if (rolled < 0) return false;" not in answer
    assert "const CeOutcome &o = rolled >= 0 ? c.outcomes[rolled] : kCeNoOutcome;" in answer
    assert 'CeLogEffect(LOG_EN(L"No outcome of this answer could come."), gCePlay.person);' in answer
    assert "static const CeOutcome kCeNoOutcome = { 1, -1, 0, (wchar_t *)L\"\", 0, 0 };" in INC
    more = MORE.split("static bool MeAnswer(int pick, IgContent *next) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (o < 0) return false;" not in more
    assert "const CeOutcome &out = o >= 0 ? e.page->choices[pick].outcomes[o] : kCeNoOutcome;" in more
    assert 'CeLogEffect(LOG_EN(L"No outcome of this answer could come."), gMePlay.person);' in more


# 3. The library tells an If: outcome apart, and says when it can come.
def test_the_library_shows_and_compares_the_if():
    ev = one(EVENT)
    first, plain = ev.pages[0].choices[0].outcomes
    assert lib._outcome_shape(first) != lib._outcome_shape(ce.Outcome(**{**first.__dict__, "conditions": []}))
    assert lib.outcome_summary(first).endswith(", only when the gender presentation can be made")
    assert "only when" not in lib.outcome_summary(plain)
    c = ev.pages[0].choices[0]
    assert lib.chance(c, 0) == lib.chance(c, 1) == 50.0
    assert lib.chance(c, 0, available=False) == 0.0 and lib.chance(c, 1, available=False) == 100.0
    text = lib.chances_text(ev)
    assert ", only when the gender presentation can be made" in text
    assert ", 100% when the gender presentation cannot be made" in text


# 4. The player is never shown a change that was not made. The Virtual Villagers patcher makes each effect when the
#    page that tells of it is built, after the click (story_graph.inc:8442-8450, "the page says what has just
#    happened"), and says "could not be made" for one it could not make (:5680-5690, :7887-7899). Here the same: the
#    outcome is drawn after the click (CeAnswer), the change is made, and only then is its line written, from what was
#    made (b 1 made, -1 refused), into the same popup and the Family History.
def test_the_change_is_made_before_its_line_is_written():
    lines = _body("static void CeLinesFor(")
    assert lines.index("x.b = CePresentationMake(person, x.a) ? 1 : -1;") < \
        lines.index("CeEffectLine(x, person, line, CE_LINE_CAP);") < lines.index("CeLogEffect(english, person);")
    answer = _body("static bool CeAnswer(int k, IgContent *next) {")
    assert answer.index("CeRollOutcome(c, gCePlay.person)") < \
        answer.index("CeResultText(o, gCePlay.person, true, page < 0)") < answer.index("CePageContent(ev, result")


# 5. Versions. VV's .cieg has a header version (cie-v6-binary.md section 1, story_graph.inc cg_load refuses a version
#    it does not know) and its text a Version: line (vv_player_events.py TOP_KEYS). An event that uses Presentation:
#    or If: is version 2: its file says "Version: 2" (a line every released patcher refuses as unknown, so it never
#    reads the event in part), and its compiled lines "VF1CE 2" (which every released vf1fun.dll refuses whole).
NEWER = "This event file was written by a newer patcher; update to use it."


@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
def test_a_newer_version_is_refused_with_the_plain_message(more):
    assert one("Event: X\nVersion: 4\nText: y\n", more).problems == [f"line 2: {NEWER}"]
    assert one("Event: X\nVersion: 3\nText: y\n", more).ok
    assert one("Event: X\nVersion: 2\nText: y\n", more).ok and one("Event: X\nVersion: 1\nText: y\n", more).ok
    assert one("Event: X\nVersion: two\nText: y\n", more).problems == ["line 2: Version: write 1, 2 or 3"]
    assert one("Event: X\n    Version: 2\nText: y\n", more).problems == \
        ["line 2: Version: write it at the start of its line"]


@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
@pytest.mark.parametrize("version", ["²", "①", "٢", "２"], ids=["superscript", "circled", "arabic-indic", "fullwidth"])
def test_a_version_in_other_digits_is_a_problem_and_the_next_event_is_still_read(more, version):
    # "²".isdigit() is True but int("²") raises (Codex on #313): only 0-9 are a version, and the next event is read
    events = ce.parse(f"Event: X\nVersion: {version}\nText: y\nEvent: Z\nVersion: 2\nText: w\n", "t.txt", more=more)
    assert [e.title for e in events] == ["X", "Z"]
    assert events[0].problems == ["line 2: Version: write 1, 2 or 3"]
    assert events[1].ok and events[1].version == 2


def test_a_player_event_with_the_new_lines_says_version_2():
    why = ("line 1: an event with Presentation: or If: starts with Version: 2 (older patchers then leave it out "
           "instead of misreading it)")
    assert one("Event: X\nText: y\nPresentation: other\n").problems == [why]
    assert one("Event: X\nText: y\nChoice: A\n    Outcome: 1\n    If: presentation available\n    Outcome: 1\n") \
        .problems == [why]
    assert one("Event: X\nText: y\nPresentation: other\n", me.MoreSyntax).ok        # More Events ship with the DLL


def test_the_compiled_header_is_the_lowest_version_that_holds_the_file():
    plain = ce.compile_events([one("Event: X\nText: y\nMoney: +5\n")])[0].decode()
    assert plain.startswith("VF1CE\t1\r\n")
    newer = ce.compile_events([one("Event: X\nText: y\nMoney: +5\n"), one(EVENT)])[0].decode()
    assert newer.startswith("VF1CE\t2\r\n")
    assert ce.FORMAT_LINE == "VF1CE\t1" and ce.FORMAT_LINE_2 == "VF1CE\t2"


def test_the_library_writes_version_2_when_it_is_needed():
    text = lib.write_event(one(EVENT)).text
    assert text.startswith("Event: A New Look\nVersion: 2\n")
    assert "Version:" not in lib.write_event(one("Event: X\nText: y\nMoney: +5\n")).text


def test_the_dll_reads_versions_1_to_3_and_refuses_a_newer_one_plainly():
    reader = INC.split("static void CeLoadFile(const wchar_t *path, int limit, bool written) {", 1)[1].split("\n}\n", 1)[0]
    assert 'version = n == 2 && len[0] == 5 && strncmp(field[0], "VF1CE", 5) == 0 ? atoi(field[1]) : 0;' in reader
    assert "if (version > CE_FILE_VERSION) {" in reader and "CeLoadNewer(path);" in reader
    assert "enum { CE_FILE_VERSION = 3 };" in INC
    newer = _joined(_body("static void CeLoadNewer(const wchar_t *path) {"))
    assert f'TR(L"{NEWER}")' in newer
    # a version 1 file never has the version 2 lines
    assert "(n == 6 && (version < 2 || outcome->condition != CE_IF_PRESENTATION))" in reader
    assert "(x->code == CE_PRESENTATION && version < 2)" in reader
    # the written events' file says the version its events need
    assert "const int version = CeNeededVersion(list, count);" in INC and "CeBytesInt(b, version);" in INC

# ===================================================================== in a process built from vf1fun.cpp
STAND_IN = r'''
#include <windows.h>
static int gCalls, gSlot = -1, gOn = -1, gNow;
extern "C" __declspec(dllexport) int __cdecl VF1Gender_SetPresentation(int slot, int on) {
    ++gCalls; gSlot = slot; gOn = on; gNow = on; return 1;
}
// STAND_IN_NOT_STARTED: loaded, its exports there, but its Startup failed (vf1gender.cpp: -1 until gInstalled)
extern "C" __declspec(dllexport) int __cdecl VF1Gender_Presentation(int slot) {
    if (GetEnvironmentVariableA("STAND_IN_NOT_STARTED", 0, 0)) return -1;
    return slot == 0 ? gNow : -1;
}
extern "C" __declspec(dllexport) int __cdecl VF1Gender_Now(int, int *, int *, int *) { return 0; }
extern "C" __declspec(dllexport) int __cdecl T_Calls(int *slot, int *on) { *slot = gSlot; *on = gOn; return gCalls; }
'''

HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    char b[8192]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
typedef int (__cdecl *CallsFn)(int *, int *);
static void Calls(HMODULE stand) {
    int slot = -1, on = -1, n = stand ? ((CallsFn)GetProcAddress(stand, "T_Calls"))(&slot, &on) : 0;
    printf("calls|%d|%d|%d\n", n, slot, on);
}
static void Show(int on, int person) {
    CeEffect fx[1] = { { CE_PRESENTATION, on, 0, 0 } };
    CeOutcome o = { 1, -1, 1, (wchar_t *)L"", fx, 0 };
    wchar_t *text = CeResultText(o, person, true, true);
    printf("text|"); Put(text ? text : L""); printf("\n");
    free(text);
}
int wmain(int argc, wchar_t **argv) {
    _setmode(_fileno(stdout), _O_BINARY);
    HMODULE stand = argc > 2 ? LoadLibraryW(argv[2]) : 0;   // the test's stand-in vf1gender.dll, or none
    printf("loaded|%d\n", stand ? 1 : 0);
    printf("available|%d|%d|%d\n", CePresentationReady(0) ? 1 : 0, CeConditionHolds(CE_IF_PRESENTATION, 0) ? 1 : 0,
           MeCondition(ME_IF_PRESENTATION, 0) ? 1 : 0);
    // the DLL's loader reads what the patcher compiled
    wcscpy_s(SettingsPath, MAX_PATH, argv[1]);
    swprintf(gCeWrittenFile, MAX_PATH, L"%ls.no written events", argv[1]);
    LoadCustomEvents();
    printf("events|%d\n", gCustomEventCount);
    if (!gCustomEventCount) {
        printf("why|"); Put(gCeLoadWhy); printf("\n");
        return 0;
    }
    const CeChoice &c = gCustomEvents[0].pages[0].choices[0];
    for (int o = 0; o < c.outcomeCount; ++o) {
        printf("outcome|%d|%d", c.outcomes[o].weight, c.outcomes[o].condition);
        for (int k = 0; k < c.outcomes[o].effectCount; ++k)
            printf("|%d:%d", c.outcomes[o].effects[k].code, c.outcomes[o].effects[k].a);
        printf("\n");
    }
    int first = 0;
    for (int k = 0; k < 400; ++k) if (CeRollOutcome(c, 0) == 0) ++first;
    printf("rolled first|%d of 400\n", first);
    Show(1, 0);
    Calls(stand);
    Show(0, 0);
    Calls(stand);
    Show(1, -1);                    // nobody: never made
    Calls(stand);
    // F27 keeps a written event with a presentation out
    gCustomEvents[0].written = true;
    printf("kept out|%d", CeKeptOut(gCustomEvents[0]) ? 1 : 0);
    gContentFilters |= 1u << 26;
    printf("|%d\n", CeKeptOut(gCustomEvents[0]) ? 1 : 0);
    return 0;
}
'''


def _build(tmp_path: Path, name: str, source: str, dll: bool) -> Path:
    src = tmp_path / f"{name}.cpp"
    src.write_text(source, encoding="utf-8")
    out = tmp_path / (name + (".dll" if dll else ".exe"))
    script = tmp_path / f"build_{name}.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 {"/LD " if dll else ""}"{src}" /Fo"{tmp_path}\\\\" /Fe"{out}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert build.returncode == 0, build.stdout + build.stderr
    return out


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat)")
    tmp = tmp_path_factory.mktemp("presentation")
    exe = _build(tmp, "presentation", HARNESS.replace("@SOURCE@", (ROOT / "native" / "vf1fun" / "vf1fun.cpp")
                                                       .as_posix()), False)
    stand = tmp / "stand-in"
    stand.mkdir()
    dll = _build(stand, "vf1gender", STAND_IN, True)
    data, _ = ce.compile_events([one(EVENT.replace("Outcome: 1\n    If:", "Outcome: 1000\n    If:"))])
    (tmp / ce.COMPILED_NAME).write_bytes(data)
    return exe, dll, tmp / "settings.ini"


def _run(built, *extra) -> list[str]:
    exe, _dll, settings = built
    run = subprocess.run([str(exe), str(settings), *map(str, extra)], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    return run.stdout.decode("utf-8").splitlines()


def test_without_the_gender_dll_the_outcome_is_left_out_and_the_change_is_not_made(built):
    out = _run(built)
    assert out[:2] == ["loaded|0", "available|0|0|0"]
    assert out[2:5] == ["events|1", "outcome|1000|5|20:1|4:10", "outcome|1|0"]     # the loader read the If:
    assert out[5] == "rolled first|0 of 400"                                       # never drawn: the other comes
    assert out[6:] == ["text|The change to {name}'s style could not be made.", "calls|0|-1|-1",
                       "text|The change to {name}'s style could not be made.", "calls|0|-1|-1",
                       "text|The change to {name}'s style could not be made.", "calls|0|-1|-1",
                       "kept out|0|1"]


def test_with_the_gender_dll_its_writer_is_called_once_for_each_change(built):
    out = _run(built, built[1])
    assert out[:2] == ["loaded|1", "available|1|1|1"]
    assert out[2:5] == ["events|1", "outcome|1000|5|20:1|4:10", "outcome|1|0"]
    assert 390 <= int(re.match(r"rolled first\|(\d+) of 400", out[5]).group(1)) <= 400   # 1000 to 1
    assert out[6:] == ["text|{name} now dresses in the other style.", "calls|1|0|1",
                       "text|{name} is back to their own style.", "calls|2|0|0",
                       "text|The change to {name}'s style could not be made.", "calls|2|0|0",
                       "kept out|0|1"]

def test_loaded_but_not_started_is_not_available(built, monkeypatch):
    # the review (2026-12-14): vf1gender.dll is loaded and exports its writer, but its Startup failed
    monkeypatch.setenv("STAND_IN_NOT_STARTED", "1")
    out = _run(built, built[1])
    assert out[:2] == ["loaded|1", "available|0|0|0"]
    assert out[5] == "rolled first|0 of 400"                                       # the other outcome comes
    assert out[6:] == ["text|The change to {name}'s style could not be made.", "calls|0|-1|-1",
                       "text|The change to {name}'s style could not be made.", "calls|0|-1|-1",
                       "text|The change to {name}'s style could not be made.", "calls|0|-1|-1",
                       "kept out|0|1"]


def test_a_newer_compiled_file_is_refused_with_the_plain_message(built, tmp_path):
    (tmp_path / ce.COMPILED_NAME).write_bytes(b"VF1CE\t4\r\nE\tX\t0\t1\r\nP\ty\t0\r\n")
    exe, _dll, _settings = built
    run = subprocess.run([str(exe), str(tmp_path / "settings.ini")], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    assert run.stdout.decode("utf-8").splitlines()[2:] == [
        "events|0", "why|Custom Events.dat: This event file was written by a newer patcher; update to use it."]
