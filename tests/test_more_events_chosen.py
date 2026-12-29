"""More Events' new name, {chosen} ((Chosen) in the draft): plan step 8, the owner's answer to Q2 ("Show a name, like
VV", relayed by the VV lead on 2026-12-14). A name event shows a first name drawn for it instead of "a new name", as
the Virtual Villagers patcher's new-name role does (VVFP-ref origin/main docs/event-collection/cie-v6-binary.md 28;
native/vvfp_story_upgrades/story_graph.inc cg_new_name, cg_stranger_name, cg_name_taken). Nobody is ever renamed:
the name is text only, never written to the save, the Names file or any other file.

- The name comes from the game's own first-name lists, the two its new-person routine names from (SetRandomName
  0x4896F0: the male list at 0x4D6FC8, the female at 0x4D73C8), read where the game keeps them, else the same lists
  built into vf1fun.dll; of the sex the event's Chosen: line says (the person's, the other, the spouse's, either).
- It is one no family member has as a first name (ignoring case), else any of the list (VV's two passes).
- It is drawn once, when the event starts (MePlay), so every line of the event shows the same name.

The source checks run everywhere; the draws build a harness DLL that includes native/vf1fun/vf1fun.cpp and run it
with the vanilla exe in one unicorn address space (tests/kids_emu.py)."""
import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "patcher"))
import translation_format as tf  # noqa: E402
import vf1_custom_events as ce  # noqa: E402
import vf1_more_events as me  # noqa: E402

NATIVE = ROOT / "native" / "vf1fun"
SOURCE = NATIVE / "vf1fun.cpp"
MORE = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
CUSTOM = (NATIVE / "custom_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

VILLAGER0 = 0x5B8898 + 0x14640
VILLAGER_SIZE = 0x145FC
FAMILY_TREE = 0x5AB908
IG_TEXT_BYTES, IG_LABEL_BYTES = 262144, 512           # ingame_popup.inc: the popup's text and each answer

# The name events (the plan's P41, P46, P47, P48, P49, P54, P60, P62 and P63, by their real Ids) and the sex of the
# list each one's new name comes from: VV's own for the five it casts the same way (anrel09, anrel17 and anrel31
# "same"; anrel16 and anrel15 "other"), the spouse's for the spouse's own new name (VV anrel19: "same" as the partner
# who chooses it), and either for a coworker or a teacher the game does not know (VV anrel28 and anchd21 cast
# villagers there). The plan's P49 (here P48, Coming Out After All These Years) has nobody choosing a name.
CHOSEN_EVENTS = {
    "P41": "same sex",           # The Name That Fits
    "P46": "same sex",           # A New Name at Last
    "P47": "either sex",         # A New Name at Work: the coworker's
    "P49": "either sex",         # Why Does Someone Have a New Name?: the teacher's
    "P50": "the spouse's sex",   # The Couple and the New Name: the spouse's
    "P60": "other sex",          # A New Beginning at Seventeen
    "P62": "other sex",          # The Person They Have Always Been
    "P64": "same sex",           # New to the Family, New Name
}

EVENT = """Event: Test
Id: P99
Games: VF1, VF2
Kind: Popup
Who: adult
{lines}Text: {text}
Choice: Go
Outcome: 1
Result: Fine. (no effect)
"""


def _parse(text: str, lines: str = "") -> ce.CustomEvent:
    return me.checked(ce.parse(EVENT.format(lines=lines, text=text), "More Events", more=me.MoreSyntax))[0]


def _body(src: str, signature: str) -> str:
    start = src.index(signature)
    return src[start:src.index("\n}\n", start)]


# ===================================================================== always
def test_the_chosen_placeholder_and_its_line():
    assert me.PLACEHOLDERS["(Chosen)"] == "{chosen}"
    assert me.CHOSEN == {"same sex": 1, "other sex": 2, "the spouse's sex": 3, "either sex": 4}
    for value, code in me.CHOSEN.items():
        spouse = "Needs: a spouse at home\n" if code == 3 else ""
        ev = _parse("(Name) goes by (Chosen) now.", f"Chosen: {value}\n{spouse}")
        assert ev.ok and ev.more.chosen == value, ev.problems
    bad = _parse("(Name) goes by (Chosen) now.", "Chosen: robots\n")
    assert any("Chosen: write same sex, other sex, the spouse's sex or either sex" in p for p in bad.problems)
    own = ce.parse("Event: A\nText: x\nChosen: same sex\n", "t.txt")      # a player's own file never reads Chosen:
    assert own[0].more is None and any("unknown line Chosen:" in p for p in own[0].problems)


def test_an_event_that_shows_a_new_name_says_whose_sex_it_is():
    bare = _parse("(Name) goes by (Chosen) now.")
    assert not bare.ok and any("(Chosen) needs a Chosen: line" in p for p in bare.problems), bare.problems
    unused = _parse("(Name) goes by a new name now.", "Chosen: same sex\n")
    assert not unused.ok and any("Chosen: but no (Chosen)" in p for p in unused.problems), unused.problems
    lonely = _parse("(Name) goes by (Chosen) now.", "Chosen: the spouse's sex\n")
    assert not lonely.ok and any("Chosen: the spouse's sex needs Needs: a spouse at home" in p
                                 for p in lonely.problems), lonely.problems
    for need in me.SPOUSE_NEEDS:
        assert _parse("(Spouse) goes by (Chosen) now.", f"Chosen: the spouse's sex\nNeeds: {need}\n").ok
    with pytest.raises(AssertionError):                     # the native table refuses one
        me.check_chosen(bare)


def test_a_title_and_a_mixer_line_never_hold_the_new_name(monkeypatch):
    for title in ("(Chosen)'s Day", "Hello, {chosen}"):
        text = EVENT.format(lines="Chosen: same sex\n", text="(Name) is (Chosen).").replace("Event: Test",
                                                                                          f"Event: {title}")
        ev = me.checked(ce.parse(text, "More Events", more=me.MoreSyntax))[0]
        assert not ev.ok and any(p.startswith("Event: the title is shown as written") for p in ev.problems), title
    assert me.mixer_problems() == []
    monkeypatch.setattr(me, "TRIP_TITLES", me.TRIP_TITLES + (me.Line("(Chosen) Gets Away"),))
    assert me.mixer_problems() == ["(Chosen) Gets Away"]
    with pytest.raises(AssertionError):
        me.mixer_table("VF1")
    monkeypatch.undo()
    place = me.TRIP_PLACES[0]
    monkeypatch.setattr(me, "TRIP_PLACES", (dataclasses.replace(place, souvenir="mug for {chosen}"),)
                        + me.TRIP_PLACES[1:])
    assert me.mixer_problems() == ["mug for {chosen}"]


def test_unknown_names_are_still_refused():
    """A {...} or (...) name the DLL does not fill would show as written: refused in an event, never in the table."""
    for word in ("{chosenname}", "{newname}", "{Chosen}", "{CHOSEN}"):
        ev = _parse(f"(Name) goes by {word} now.")
        assert not ev.ok and any(f"{word} is not a name the game fills" in p for p in ev.problems), (word, ev.problems)
    assert not any(me.token_problem(ev) for ev in me.all_events())
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    tokens = set(re.findall(r"\{[A-Za-z]+\}", inc))
    assert "{chosen}" in tokens and "(Chosen)" not in inc
    assert tokens <= set(me.PLACEHOLDERS.values()) | {"{DESTINATION}", "{SOUVENIR}"}


def test_a_mis_cased_placeholder_is_refused():
    """The FP review of {chosen} (its Virtual Families 2 finding 4, the same here): "(chosen)" or "(CHOSEN)" passed the
    checks and showed as written. A "(...)" that is a placeholder but for its letters' case is refused; the real
    ones, both cases of the pronouns among them, pass."""
    for word, right in (("(chosen)", "(Chosen)"), ("(CHOSEN)", "(Chosen)"), ("(name)", "(Name)"),
                        ("(SPOUSE)", "(Spouse)"), ("(HE/SHE)", "(he/she)"), ("(His/her)", "(his/her)")):
        ev = _parse(f"(Name) goes by {word} now.")
        assert not ev.ok and any(f"{word} is written in the wrong case" in p and right in p
                                 for p in ev.problems), (word, ev.problems)
    for word in ("(he/she)", "(He/She)", "(his/her)", "(His/Her)", "(Family)"):
        assert _parse(f"(Name) says {word} now.").ok, word
    assert _parse("(Name) waves (a little) at the neighbors.").ok          # words in brackets are no placeholder
    assert not any(me.token_problem(ev) for ev in me.all_events())


def test_an_unknown_sex_is_male_as_vvs():
    """The FP review (VF1 finding 1, VF2 finding 2): VV's cg_new_name starts female_of at 0, so a sex it cannot know
    (nobody cast yet, as Pick an Event's description; no spouse at home) is male: same sex draws a man's name, other
    sex a woman's, the spouse's sex a man's. Only either sex tosses a coin."""
    draw = _body(MORE, "static void MeDrawChosen(const MeInfo &e, int person) {")
    assert "const int sex = whose >= 0 && MeFemale(whose) ? 1 : 0;" in draw
    assert ("const int female = e.chosen == ME_CHOSEN_OTHER ? 1 - sex : e.chosen == ME_CHOSEN_EITHER ? "
            "(int)CeRandom(2) : sex;") in draw
    assert draw.count("CeRandom(2)") == 1


def test_with_last_names_the_new_name_gets_a_last_name_as_vvs():
    """The FP review (VF2 finding 1; the main PC: match VV in both games): with Family Members Have Last Names on
    (vf1last.dll started: LastGive), the drawn name gets a last name as VV's cg_new_name gives one
    (story_graph.inc 3550-3590; anrel09, anrel10 and anrel19 use "last_name": "same"): same and other sex the
    person's own, the spouse's sex the spouse's own, either sex (someone the family does not know) any of Last Names'
    own list (VV's "random"). With it off, the first name only; text only, never written."""
    draw = _body(MORE, "static void MeDrawChosen(const MeInfo &e, int person) {")
    assert "if (!gMeChosen[0] || !LastGive) return;" in draw
    assert "if (e.chosen == ME_CHOSEN_EITHER) MePoolLastName(last, ME_LAST_ROOM);" in draw
    assert "else if (whose >= 0) MeOwnLastName(whose, last, ME_LAST_ROOM);" in draw
    own = _body(MORE, "static const wchar_t *MeOwnLastName(int person, wchar_t *buf, int cap) {")
    assert 'MeCompanion(L"vf1last.dll", "VF1Last_LastOf")' in own and "wcsncpy_s(buf, cap, " in own
    pool = _body(MORE, "static void MePoolLastName(wchar_t *buf, int cap) {")
    assert "VF1LastPool[CeRandom(VF1_LAST_POOL_COUNT)]" in pool
    assert '#include "../vf1last/vf1last_pool.h"' in MORE
    # {family} still reads the person's own last name the same way
    assert "MeOwnLastName(person, buf, cap)" in _body(MORE, "static const wchar_t *MeFamily(int person, wchar_t *buf, "
                                                             "int cap) {")
    assert "wchar_t gMeChosen[ME_CHOSEN_ROOM + 1 + ME_LAST_ROOM];" in MORE
    assert "enum { ME_LAST_ROOM = 64 };" in MORE            # VF1Last_LastOf's 64 bytes, its NUL counted
    for body in (draw, own, pool):
        for writer in ("WriteFile", "ChangeName", "StoreName", "WritePrivateProfile", "0x2A44) =", "fopen"):
            assert writer not in body, writer


def test_the_new_name_fits_the_first_word_the_family_check_reads():
    """The FP review's guard (VF2 finding 3): MeNameTaken compares a list name with the first word of each family
    member's name; the stored field (+0x2A44, 25 bytes) holds a list name and its space whole, so no name is cut
    short there."""
    taken = _body(MORE, "static bool MeNameTaken(const char *name, int n) {")
    assert "NameW((const char *)(Villager(i) + 0x2A44), 0x19)" in taken
    assert me.chosen_room() + 1 <= 0x19


def test_the_names_list_is_read_safely():
    """The FP review (VF1 finding 2): the game's lists are read where the game keeps them inside __try, as VV copies
    them (story_graph.inc 3316-3325); a fault gives the built-in lists."""
    lists = _body(MORE, "static const char *MeNamesList(int female) {")
    assert "__try {" in lists and "} __except (EXCEPTION_EXECUTE_HANDLER) {" in lists
    assert "ok = false;" in lists.split("__except", 1)[1] and "return ok ? list : kMeNames[female ? 1 : 0];" in lists


def test_a_translation_keeps_the_new_name():
    english = "{name} goes by {chosen} now."
    assert tf.check_translation(english, "{name} s'appelle {chosen} maintenant.", "fr")[0] == []
    assert "missing {chosen}" in tf.check_translation(english, "{name} change de nom.", "fr")[0]
    assert "{chosen} is not in the English" in tf.check_translation("{name} goes by a new name.",
                                                                    "{name} s'appelle {chosen}.", "fr")[0]


def test_the_name_events_show_the_new_name():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {i: ev.more.chosen for i, ev in by_id.items() if ev.more.chosen} == CHOSEN_EVENTS
    for i, ev in by_id.items():
        assert me.uses_chosen(ev) == (i in CHOSEN_EVENTS), i
    for i in CHOSEN_EVENTS:
        ev = by_id[i]
        page = ev.pages[0]
        assert "(Chosen)" in page.text or any("(Chosen)" in o.result for c in page.choices for o in c.outcomes), i
        assert "(Chosen)" not in ev.title and not any("(Chosen)" in c.label for c in page.choices), i
        assert ev.more.pack == "names", i
    # nobody is renamed: no effect of these events touches a name
    kinds = {x.kind for i in CHOSEN_EVENTS for c in by_id[i].pages[0].choices for o in c.outcomes for x in o.effects}
    assert kinds <= {"happiness", "presentation"}, kinds
    # "a new name" stays only where no name is chosen there and then (a parent's child, a great-grandparent's name)
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    rows = re.findall(r"^    \{ TR_N\(L\"([^\"]*)\"\), .*, ([0-4]), gMeP\d+, [01], 0x[0-9A-F]+u \},\s+// ([EP]\d\d)$", inc, re.M)
    assert {i: int(c) for _t, c, i in rows if int(c)} == {i: me.CHOSEN[s] for i, s in CHOSEN_EVENTS.items()}
    assert len(rows) == len(me.events_for("VF1"))


def test_the_spouse_rule_keeps_the_spouse_need():
    """An event whose new name follows the spouse's sex needs the spouse at home, and Every Random Event Can Happen and
    Pick an Event's override never skip it (MeUsesSpouse says so for it: MeKeepsPersonNeeds, MePersonFits)."""
    uses = _body(MORE, "static bool MeUsesSpouse(const MeInfo &e) {")
    assert "if (e.chosen == ME_CHOSEN_SPOUSE) return true;" in uses
    assert uses.index("e.chosen == ME_CHOSEN_SPOUSE") < uses.index("const CePage *pg = e.page;")


def test_the_draw_is_vvs_and_never_writes_a_name():
    """VV's draw (story_graph.inc cg_new_name 3535-3551, cg_stranger_name 3379-3416, cg_name_taken 3352-3376): the
    sex first, then a name no family member has as a first name (ignoring case), else any of the list; drawn once
    in MePlay, before the first page is composed, and forgotten when the event ends."""
    draw = _body(MORE, "static void MeDrawChosen(const MeInfo &e, int person) {")
    assert "MeChosenFrom(MeNamesList(female));" in draw
    for rule in ("ME_CHOSEN_OTHER", "ME_CHOSEN_SPOUSE", "ME_CHOSEN_EITHER", "MeSpouseAtHome(person)", "CeRandom(2)"):
        assert rule in draw, rule
    pick = _body(MORE, "static void MeChosenFrom(const char *list) {")
    assert "for (int pass = 0; pass < 2; ++pass)" in pick and "MeNameTaken(" in pick and "CeRandom(" in pick
    taken = _body(MORE, "static bool MeNameTaken(const char *name, int n) {")
    assert "VillagerPresent(i)" in taken and "NameW(" in taken
    lists = _body(MORE, "static const char *MeNamesList(int female) {")
    assert "0x4D73C8" in lists and "0x4D6FC8" in lists and "kMeNames[female ? 1 : 0]" in lists
    play = _body(MORE, "static bool MePlay(int k, int person, void *scene) {")
    assert play.count("MeDrawChosen(") == 1
    assert play.index("MeDrawChosen(e, person);") < play.index("MeAsk(e, person, p);")
    assert play.index("IgRun(") < play.index("gMeChosen[0] = 0;")
    for fn in ("static bool MeAnswer(int pick, IgContent *next) {", "static bool MeTell(",
               "static void MeAsk(const MeInfo &e, int person, CePopup &p) {"):
        assert "MeDrawChosen(" not in _body(MORE, fn), fn
    token = _body(MORE, "static const wchar_t *MeToken(")
    assert 'wcsncmp(p, L"{chosen}", 8) == 0' in token and "gMeChosen" in token
    # text only: the draw writes nothing but gMeChosen
    for body in (draw, pick, taken, lists):
        for writer in ("WriteFile", "ChangeName", "StoreName", "WritePrivateProfile", "0x2A44) =", "strcpy", "fopen"):
            assert writer not in body, writer
    assert "wchar_t gMeChosen[ME_CHOSEN_ROOM + 1 + ME_LAST_ROOM];" in MORE


def test_the_lists_are_the_games_own():
    male, female = me.FIRST_NAMES
    assert len(male) == len(female) == 153 and male[0] == "Ajax" and female[0] == "Ada"
    assert all(re.fullmatch(r"[A-Za-z]+", n) for n in male + female)
    assert me.chosen_room() == max(len(n) for n in male + female) == 9      # Capadocia
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert f'"{",".join(male)},"' in inc and f'"{",".join(female)},"' in inc
    assert "enum { ME_CHOSEN_ROOM = 9 };" in inc
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to compare with the game's own lists")
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"), fast_load=True)
    for va, names in zip(me.FIRST_NAMES_VA, me.FIRST_NAMES):
        data = pe.get_data(va - pe.OPTIONAL_HEADER.ImageBase, 2048).split(b"\0", 1)[0].decode("ascii")
        assert data == ",".join(names) + ",", hex(va)


def test_the_worst_case_fits_the_popup():
    """Every line with the new name in it, each name at its longest (a whole name of the Names file's 1,200 bytes for
    (Name) and (Spouse), the longest list name and a whole last name for (Chosen)), fits the popup's text and answers
    (ingame_popup.inc IG_TEXT_BYTES, IG_LABEL_BYTES), and CeWithName gives each {...} room for it."""
    whole = "W" * 1200
    chosen = "W" * me.chosen_room() + " " + "W" * 63                 # ME_LAST_ROOM 64, its NUL counted
    worst = {"{name}": whole, "{spouse}": whole, "{family}": whole, "{chosen}": chosen,
             "{he}": "she", "{He}": "She", "{his}": "her", "{His}": "Her", "{him}": "her", "{Him}": "Her",
             "{himself}": "herself"}

    def filled(text: str) -> bytes:
        text = me.with_placeholders(text)
        for token, word in worst.items():
            text = text.replace(token, word)
        return text.replace("\n", "\r\n").encode("utf-8")
    for ev in me.events_for("VF1"):
        if not me.uses_chosen(ev):
            continue
        page = ev.pages[0]
        assert len(filled(page.text)) < IG_TEXT_BYTES, ev.more.id
        for c in page.choices:
            assert len(filled(c.label)) < IG_LABEL_BYTES, (ev.more.id, c.label)
            for o in c.outcomes:
                assert len(filled(o.result)) + 4096 < IG_TEXT_BYTES, (ev.more.id, o.result)
    named = _body(CUSTOM, "static wchar_t *CeWithName(const wchar_t *text, int person) {")
    assert "size_t each = gCeMore ? CE_NAME_CAP : w > 128 ? w : 128;" in named
    assert len(chosen) < 1200 + 8                            # CE_NAME_CAP: VF1_NAME_BOX_BYTES + 8


def test_game_mechanics_says_whose_sex_the_new_name_has():
    by_id = {ev.more.id: ev for ev in me.events_for("VF1")}
    words = {"same sex": "a new name of the person's sex", "other sex": "a new name of the other sex",
             "the spouse's sex": "a new name of the spouse's sex", "either sex": "a new name of either sex"}
    for i, sex in CHOSEN_EVENTS.items():
        assert f"shows {words[sex]} (from the game's own first names; nobody is renamed)" in me.describe(by_id[i]), i
    assert "new name" not in me.describe(by_id["P40"])


# ===================================================================== emulated
HARNESS = r'''
#include "@SOURCE@"
// {chosen} as MePlay draws it (MeDrawChosen) for a sex rule and a person
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Draw(int chosen, int person) {
    static MeInfo e;
    memset(&e, 0, sizeof e);
    e.chosen = chosen;
    MeDrawChosen(e, person);
    return gMeChosen;
}
// a draw from one list (VV's two passes: nobody's first name, else any)
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_From(const char *list) {
    MeChosenFrom(list);
    return gMeChosen;
}
extern "C" __declspec(dllexport) const char *__cdecl T_List(int female) { return MeNamesList(female); }
// Family Members Have Last Names on (vf1last.dll started: LastGive set) or off
static int __cdecl T_LastGiveStub(int, int, int, int) { return 0; }
extern "C" __declspec(dllexport) void __cdecl T_LastNames(int on) { LastGive = on ? T_LastGiveStub : 0; }
extern "C" __declspec(dllexport) int __cdecl T_Count() { return ME_COUNT; }
// Event k as MePlay shows it: the one draw, its page (MeAsk: text and answers) and every outcome's result (MeTell),
// each line after a '|'
static wchar_t gTOut[65536];
static void T_Add(const wchar_t *s) { wcscat_s(gTOut, 65536, L"|"); wcscat_s(gTOut, 65536, s ? s : L""); }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Event(int k, int person) {
    const MeInfo &e = gMoreEvents[k];
    gTOut[0] = 0;
    gCeMore = true;
    MeDrawChosen(e, person);
    CePopup p;
    MeAsk(e, person, p);
    T_Add(p.text);
    for (int c = 0; c < 4 && p.labels[c]; ++c) T_Add(p.labels[c]);
    CeComposeFree(p);
    for (int c = 0; c < e.page->choiceCount; ++c)
        for (int o = 0; o < e.page->choices[c].outcomeCount; ++o)
            if (MeTell(e, e.page->choices[c].outcomes[o], person, false, p)) { T_Add(p.text); CeComposeFree(p); }
    gCeMore = false;
    gMeChosen[0] = 0;
    return gTOut;
}
// More Events' names put in for `person` (CeWithName), the new name as last drawn
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Fill(const wchar_t *text, int person) {
    static wchar_t buf[4096];
    gCeMore = true;
    wchar_t *out = CeWithName(text, person);
    gCeMore = false;
    wcscpy_s(buf, 4096, out ? out : L"(none)");
    free(out);
    return buf;
}
// Pick an Event's description of event k (no one is cast yet)
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Describe(int k) {
    static wchar_t out[4096];
    MeDescribe(k, out, 4096);
    return out;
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
    tmp_path = tmp_path_factory.mktemp("chosen")
    src = tmp_path / "chosen_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "chosen_harness.dll"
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
    seed = iter(range(1, 1_000_000))
    e.imports.update({
        "QueryPerformanceCounter": lambda emu: (emu.w32(emu.arg(0), next(seed)) or 1, 4),
        "GetTickCount": lambda emu: (777, 0),
        "HeapAlloc": lambda emu: (emu.alloc(max(emu.arg(2), 4)), 12), "HeapFree": lambda emu: (1, 12),
        "GetProcessHeap": lambda emu: (0x5000, 0),
        "GetPrivateProfileIntW": lambda emu: (emu.arg(2), 16),     # Content Notes off: its default
    })
    e.seam(0x423660, lambda emu: (0, 0))                   # GameStateGet: no family name, so {family} is the name
    return e


def _villager(e, i, name, sex, *, age=600, present=True, away=False):
    v = VILLAGER0 + i * VILLAGER_SIZE
    e.write(v + 0x2A44, name.encode("ascii").ljust(25, b"\0"))
    e.w32(v + 0x2A38, sex)                                  # the recorded sex: 1 female, 0 male
    e.w32(v + 0x2A34, age)                                  # 20 age units a year
    e.w32(v + 0x2B6C, 0xFFFFFFFF)
    e.write(v + 0x13574, b"\x01" if present else b"\x00")
    e.w32(v + 0x2AE0, 1 if present else 0)
    e.write(v + 0x13578, b"\x01" if away else b"\x00")


def _record(e, g, parent1, parent2, names):
    rec = FAMILY_TREE + g * 0x6C8 - 0x6C4
    e.write(rec, b"\x01")
    for off, slot in ((0x04, parent1), (0xDC, parent2)):
        e.write(rec + off, names[slot].encode("ascii").ljust(25, b"\0"))
        e.write(rec + off + 0x1A, b"\x01")
        e.w32(rec + off + 0x28, slot & 0xFFFFFFFF)


def _family(e):
    """Ann (a woman) and Max (a man), the current couple; Luna, a girl of 8, at home; Zoe, a teen away at college."""
    _villager(e, 0, "Ann", 1)
    _villager(e, 1, "Max", 0)
    _villager(e, 2, "LUNA Lee", 1, age=8 * 20)
    _villager(e, 3, "zoe", 1, age=18 * 20, away=True)
    e.w32(FAMILY_TREE, 1)
    _record(e, 1, 0, 1, {0: "Ann", 1: "Max"})


def _wide(e, text: str) -> int:
    at = e.alloc(2 * len(text) + 2)
    e.write(at, text.encode("utf-16-le") + b"\0\0")
    return at


def _draw(e, chosen, person) -> str:
    return e.wstr(e.call(e.dll_export("T_Draw"), (chosen, person & 0xFFFFFFFF)))


def test_the_draw_reads_the_games_own_lists(emu):
    male, female = me.FIRST_NAMES
    assert emu.call(emu.dll_export("T_List"), (0,)) == me.FIRST_NAMES_VA[0]
    assert emu.call(emu.dll_export("T_List"), (1,)) == me.FIRST_NAMES_VA[1]
    # a list the game holds differently is what the draw reads; one that is not letters and commas is not
    emu.write(me.FIRST_NAMES_VA[1], b"Nell,\0")
    assert {_draw(emu, 4, -1) for _ in range(12)} <= {"Nell"} | set(male)
    emu.write(me.FIRST_NAMES_VA[1], b"Ne ll,\0")
    assert emu.call(emu.dll_export("T_List"), (1,)) != me.FIRST_NAMES_VA[1]
    assert emu.cstr(emu.call(emu.dll_export("T_List"), (1,))) == ",".join(female) + ","


def test_the_sex_rule(emu):
    _family(emu)
    male, female = set(me.FIRST_NAMES[0]), set(me.FIRST_NAMES[1])
    only_male, only_female = male - female, female - male
    for _ in range(16):
        assert _draw(emu, 1, 0) in female and _draw(emu, 1, 1) in male          # the person's own sex
        assert _draw(emu, 2, 0) in male and _draw(emu, 2, 1) in female          # the other one
        assert _draw(emu, 3, 0) in male and _draw(emu, 3, 1) in female          # the spouse's (Max's, Ann's)
    either = {_draw(emu, 4, 0) for _ in range(40)}
    assert either & only_male and either & only_female                         # either: both lists come


def test_an_unknown_sex_draws_as_a_mans(emu):
    """Nobody cast (Pick an Event's description) or no spouse at home: male, as VV's female_of = 0."""
    _family(emu)
    male, female = set(me.FIRST_NAMES[0]), set(me.FIRST_NAMES[1])
    _villager(emu, 2, "LUNA Lee", 1, age=8 * 20)
    for _ in range(16):
        assert _draw(emu, 1, -1) in male and _draw(emu, 2, -1) in female and _draw(emu, 3, -1) in male
        assert _draw(emu, 3, 2) in male                                       # Luna has no spouse


def test_with_last_names_the_new_name_has_a_last_name(emu):
    """Last Names on: the person's own last name (same and other sex), the spouse's (the spouse's sex), one of Last
    Names' list (either sex); off: the first name only."""
    _family(emu)
    _villager(emu, 1, "Max Fox", 0)
    _record(emu, 1, 0, 1, {0: "Ann", 1: "Max Fox"})
    emu.modules["vf1last.dll"] = 0x6C000000

    def last_of(e):                                             # VF1Last_LastOf: the word after the first
        whole = e.cstr(e.arg(0))
        last = whole.split(" ", 1)[1] if " " in whole else ""
        e.write(e.arg(1), last.encode("ascii") + b"\0")
        return len(last), 0
    emu.dyn_procs["VF1Last_LastOf"] = last_of
    pool = re.findall(r'"([^"]+)"', (ROOT / "native" / "vf1last" / "vf1last_pool.h").read_text(encoding="utf-8")
                      .split("VF1LastPool[VF1_LAST_POOL_COUNT] = {", 1)[1])
    male, female = set(me.FIRST_NAMES[0]), set(me.FIRST_NAMES[1])
    emu.call(emu.dll_export("T_LastNames"), (1,))
    for _ in range(8):
        first, last = _draw(emu, 1, 2).split(" ")                             # Luna Lee's sex, her last name
        assert first in female and last == "Lee"
        first, last = _draw(emu, 2, 2).split(" ")
        assert first in male and last == "Lee"
        first, last = _draw(emu, 3, 0).split(" ")                             # Ann's spouse, Max Fox
        assert first in male and last == "Fox"
        assert " " not in _draw(emu, 1, 0)                                    # Ann has no last name: none
        first, last = _draw(emu, 4, 2).split(" ")
        assert first in male | female and last in pool
    emu.call(emu.dll_export("T_LastNames"), (0,))
    for _ in range(8):
        assert " " not in _draw(emu, 1, 2) and " " not in _draw(emu, 4, 2)


def test_the_name_differs_from_every_family_members(emu):
    _family(emu)
    lst = emu.alloc(64)
    emu.write(lst, b"Ann,Luna,Zoe,Max,Nell,\0")              # Luna by "LUNA Lee"'s first word; Zoe away at college
    assert {emu.wstr(emu.call(emu.dll_export("T_From"), (lst,))) for _ in range(20)} == {"Nell"}
    emu.write(lst, b"Ann,Luna,Zoe,Max,\0")                    # every one taken: any of the list (VV's second pass)
    assert {emu.wstr(emu.call(emu.dll_export("T_From"), (lst,))) for _ in range(30)} <= {"Ann", "Luna", "Zoe", "Max"}
    _villager(emu, 3, "zoe", 1, age=18 * 20, present=False)  # Zoe is gone: her name is free again
    emu.write(lst, b"Ann,Luna,Zoe,Max,\0")
    assert {emu.wstr(emu.call(emu.dll_export("T_From"), (lst,))) for _ in range(20)} == {"Zoe"}
    # the real lists: never a family member's first name
    for k in range(40):
        name = _draw(emu, 1, 2)
        assert name.lower() not in {"ann", "luna", "zoe", "max"}, name


def test_the_same_name_is_on_every_line_of_the_event(emu):
    _family(emu)
    events = me.events_for("VF1")
    assert emu.call(emu.dll_export("T_Count")) == len(events)
    for k, ev in enumerate(events):
        if not me.uses_chosen(ev):
            continue
        person = 1 if ev.more.who != "teen 17+" else 3
        if ev.more.who == "teen 17+":
            _villager(emu, 3, "Zoe", 1, age=17 * 20)
        for _ in range(3):
            lines = emu.wstr(emu.call(emu.dll_export("T_Event"), (k, person))).split("|")[1:]
            texts = [me.with_placeholders(ev.pages[0].text)] + [me.with_placeholders(c.label)
                                                                 for c in ev.pages[0].choices if c.label] + \
                    [me.with_placeholders(o.result) for c in ev.pages[0].choices for o in c.outcomes]
            assert len(lines) == len(texts), ev.more.id
            names = set()
            for english, shown in zip(texts, lines):
                assert "{" not in shown, (ev.more.id, shown)
                if "{chosen}" not in english:
                    continue
                pattern = re.escape(english.replace("\n", "\r\n")).replace(re.escape("{chosen}"), "([A-Za-z]+)")
                for token in set(me.PLACEHOLDERS.values()) - {"{chosen}"}:
                    pattern = pattern.replace(re.escape(token), ".+?")
                m = re.match(pattern, shown, re.S)
                assert m, (ev.more.id, english, shown)
                names.update(m.groups())
            assert len(names) == 1, (ev.more.id, names)          # one draw: the same name on every line
            name = names.pop()
            assert name.lower() not in {"ann", "max", "luna", "zoe"}
            male, female = me.FIRST_NAMES
            want = {"same sex": female if person == 3 else male, "other sex": male if person == 3 else female,
                    "the spouse's sex": female, "either sex": male + female}[ev.more.chosen]
            assert name in want, (ev.more.id, name)


def test_pick_an_events_description_shows_a_name_not_a_placeholder(emu):
    _family(emu)
    events = me.events_for("VF1")
    k = next(k for k, ev in enumerate(events) if ev.more.id == "P41")
    words = emu.wstr(emu.call(emu.dll_export("T_Describe"), (k,)))
    assert "{" not in words and "someone has been thinking about a new name, " in words
    name = words.split("a new name, ", 1)[1].split(",", 1)[0]
    assert name in me.FIRST_NAMES[0] + me.FIRST_NAMES[1]


def test_the_worst_case_name_fits_the_popups_text(emu):
    """The longest list name, put in by the real CeWithName, comes out whole in a line of the event."""
    _family(emu)
    longest = max(me.FIRST_NAMES[0] + me.FIRST_NAMES[1], key=len)
    lst = emu.alloc(32)
    emu.write(lst, longest.encode("ascii") + b",\0")
    assert emu.wstr(emu.call(emu.dll_export("T_From"), (lst,))) == longest
    shown = emu.wstr(emu.call(emu.dll_export("T_Fill"), (_wide(emu, "{name} goes by {chosen}, says {chosen}."), 0)))
    assert shown == f"Ann goes by {longest}, says {longest}."
