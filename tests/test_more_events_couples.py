"""More Events' couple needs and the {spouse} name (the owner's items #10 and #27, plan step 5): "single" (an adult
with no current spouse), "a same-sex spouse at home" (the spouse at home and both RECORDED sex fields equal, +0x2A38:
the sex, never the gender presentation) and the {spouse} placeholder (the spouse's whole name from the Names file, as
{name}). Every Random Event Can Happen and Pick an Event's override never skip these two needs, nor "a spouse at home"
for an event that names the spouse: a couple event never happens to someone it is not true of.

The source checks run everywhere; the casting and the names build a harness DLL that includes native/vf1fun/vf1fun.cpp
and run it with the vanilla exe in one unicorn address space (tests/kids_emu.py), the Family Tree's own
GetCurrentFamily included."""
import dataclasses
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

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
MORE = (ROOT / "native" / "vf1fun" / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
CUSTOM = (ROOT / "native" / "vf1fun" / "custom_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

VILLAGER0 = 0x5B8898 + 0x14640
VILLAGER_SIZE = 0x145FC
FAMILY_TREE = 0x5AB908

SINGLE = 1 << 10
SAME_SEX = 1 << 11
SPOUSE = 1 << 9

EVENT = """Event: Test
Id: P99
Games: VF1, VF2
Kind: Popup
Who: adult
{needs}Text: (Name) and (Spouse) take a walk.
Choice: Go
Outcome: 1
Result: They enjoy it. (no effect)
"""


def _body(src: str, signature: str) -> str:
    start = src.index(signature)
    return src[start:src.index("\n}\n", start)]


# ===================================================================== always
def test_the_new_needs_and_the_spouse_placeholder():
    assert me.NEEDS["single"] == 10 and me.NEEDS["a same-sex spouse at home"] == 11
    assert me.PLACEHOLDERS["(Spouse)"] == "{spouse}"
    assert me.with_placeholders("(Name) and (Spouse) renew their vows.") == "{name} and {spouse} renew their vows."
    # describe() has a word for every need (a missing one raises KeyError)
    for needs in ("Needs: single\n", "Needs: a same-sex spouse at home\n", "Needs: a spouse at home\n"):
        ev = me.checked(ce.parse(EVENT.format(needs=needs), "More Events", more=me.MoreSyntax))[0]
        assert ev.ok == (needs != "Needs: single\n"), ev.problems   # single names no spouse to name
        line = me.describe(ev, "VF1")
        assert "needs " in line
    words = {n: me.describe(me.checked(ce.parse(EVENT.format(needs=f"Needs: {n}\n"), "More Events",
                                                 more=me.MoreSyntax))[0], "VF1") for n in me.NEEDS
             if me.NEEDS[n] not in me.WEATHER_NEEDS}
    assert "needs no spouse (an adult)" in words["single"]
    assert "needs their same-sex spouse at home" in words["a same-sex spouse at home"]


def test_an_event_that_names_the_spouse_needs_one_at_home():
    bare = me.checked(ce.parse(EVENT.format(needs=""), "More Events", more=me.MoreSyntax))[0]
    assert not bare.ok and any("(Spouse)" in p for p in bare.problems)
    for need in ("a spouse at home", "a same-sex spouse at home"):
        ev = me.checked(ce.parse(EVENT.format(needs=f"Needs: {need}\n"), "More Events", more=me.MoreSyntax))[0]
        assert ev.ok and me.uses_spouse(ev)
    # the native table refuses one without
    with pytest.raises(AssertionError):
        me.check_spouse_needs(bare)


def test_the_need_bits_are_the_same_in_python_and_the_dll():
    enums = dict(re.findall(r"ME_NEED_(\w+) = (\d+)", MORE))
    assert {k: int(v) for k, v in enums.items()} == {
        "TV": me.NEEDS["tv"], "NIGHT": me.NEEDS["night"], "TWO": me.NEEDS["two people"],
        "CHILD": me.NEEDS["their child 5+"], "JOB": me.NEEDS["a job"], "SPOUSE": me.NEEDS["a spouse at home"],
        "SINGLE": me.NEEDS["single"], "SAME_SEX_SPOUSE": me.NEEDS["a same-sex spouse at home"]}
    # every need but the weather (Virtual Families 2's) has its bit in the DLL
    assert set(me.NEEDS.values()) - me.WEATHER_NEEDS == {int(v) for v in enums.values()}


def test_every_random_event_can_happen_never_skips_the_couple_needs():
    fits = _body(MORE, "static bool MePersonFits(")
    skip = fits.index("if (MeRelaxed()) return true;")
    for check in ("(e.needs & (1u << ME_NEED_SINGLE)) && !MeSingle(i)",
                  "(e.needs & (1u << ME_NEED_SAME_SEX_SPOUSE)) && !MeSameSexSpouseAtHome(i)",
                  "(e.needs & (1u << ME_NEED_SPOUSE)) && MeUsesSpouse(e) && MeSpouseAtHome(i) < 0"):
        assert fits.index("MeAtHome(i)") < fits.index(check) < skip, check
    # the recorded sex of both (+0x2A38), never the gender presentation
    same = _body(MORE, "static bool MeSameSexSpouseAtHome(")
    assert "*(int *)(Villager(i) + 0x2A38) == *(int *)(Villager(s) + 0x2A38)" in same
    assert "int s = MeSpouseAtHome(i);" in same
    single = _body(MORE, "static bool MeSingle(")
    assert "MeAge(i) >= 380" in single and "MeSpouseOf(i) < 0" in single
    # Pick an Event's override cannot force them: "it can not be forced safely"
    why = _body(MORE, "static void MeWhy(")
    assert "MeKeepsPersonNeeds(e)" in why
    # the {spouse} name, in More Events' own names (MeToken), as {name}: the whole name (NameW)
    token = _body(MORE, "static const wchar_t *MeToken(")
    assert 'wcsncmp(p, L"{spouse}", 8) == 0' in token
    spouse = _body(MORE, "static const wchar_t *MeSpouseName(int person) {")
    assert "NameW((const char *)(Villager(s) + 0x2A44), 0x19)" in spouse
    assert "int s = MeSpouseAtHome(person);" in spouse


def test_one_rule_for_a_spouse_at_home():
    """Needs 9 and 11 and {spouse} share one rule (the main PC's ruling; VV keeps no marriage, so it has no such need):
    the person and their current spouse at home, the spouse from any generation's couple, every record's slot
    checked with its name. "single" is an adult with no current spouse at all (at home or not)."""
    fits = _body(MORE, "static bool MePersonFits(")
    assert "MeMarriedAtHome" not in MORE
    assert "(e.needs & (1u << ME_NEED_SPOUSE)) && MeSpouseAtHome(i) < 0" in fits
    at_home = _body(MORE, "static int MeSpouseAtHome(int i) {")
    assert "int s = MeSpouseOf(i);" in at_home and "MeAtHome(i) && MeAtHome(s)" in at_home
    of = _body(MORE, "static int MeSpouseOf(int i) {")
    assert "FounderSlot()" not in of and "SpouseSlot()" not in of     # never a slot by RecordSlot alone
    assert "MeRecordedParent(r, 4), q = MeRecordedParent(r, 0xDC)" in of
    assert "for (int g = FamilyGenerations(); g >= 1; --g)" in of


def test_a_title_never_holds_a_placeholder():
    """A title is shown as it is written (native_table writes it as is): a name in it would show as "(Spouse)"."""
    for title in ("(Spouse)'s Birthday", "(Name) Wins", "Dinner for {spouse}"):
        text = EVENT.format(needs="Needs: a spouse at home\n").replace("Event: Test", f"Event: {title}")
        ev = me.checked(ce.parse(text, "More Events", more=me.MoreSyntax))[0]
        assert not ev.ok and any(p.startswith("Event: the title is shown as written") for p in ev.problems), \
            (title, ev.problems)
    assert not any(me.title_problem(ev) for ev in me.all_events())


def test_single_never_goes_with_a_spouse_need():
    """"single" and a spouse need can never both hold: such an event could never be cast."""
    for other in ("a spouse at home", "a same-sex spouse at home"):
        for needs in (f"Needs: single\nNeeds: {other}\n", f"Needs: {other}\nNeeds: single\n"):
            ev = me.checked(ce.parse(EVENT.format(needs=needs), "More Events", more=me.MoreSyntax))[0]
            assert not ev.ok and f"Needs: single can't go with Needs: {other} (nobody is both)" in ev.problems, \
                ev.problems
    assert not any(me.needs_problem(ev) for ev in me.all_events())


def test_no_mixer_line_names_the_spouse(monkeypatch):
    """A mixer has no needs, so (Spouse) in any of its lines could name nobody: the native table refuses it."""
    assert me.mixer_problems() == []
    me.mixer_table("VF1")
    monkeypatch.setattr(me, "TRIP_TITLES", me.TRIP_TITLES + (me.Line("(Name) and (Spouse) Get Away"),))
    assert me.mixer_problems() == ["(Name) and (Spouse) Get Away"]
    with pytest.raises(AssertionError):
        me.mixer_table("VF1")
    monkeypatch.undo()
    place = me.TRIP_PLACES[0]
    monkeypatch.setattr(me, "TRIP_PLACES", (dataclasses.replace(place, souvenir="mug for {spouse}"),) + me.TRIP_PLACES[1:])
    assert me.mixer_problems() == ["mug for {spouse}"]
    with pytest.raises(AssertionError):
        me.mixer_table("VF1")


def test_a_translation_keeps_the_englishs_names():
    """The DLL checks the English for {spouse} (MeUsesSpouse) but shows the translation: the translation format already
    refuses a translation that adds or drops a {...} name, so the two always name the same people."""
    english = "{name} and {spouse} take a walk."
    assert tf.check_translation(english, "{name} et {spouse} se promènent.", "fr")[0] == []
    errors = tf.check_translation(english, "{name} se promène.", "fr")[0]
    assert "missing {spouse}" in errors
    errors = tf.check_translation("{name} takes a walk.", "{name} et {spouse} se promènent.", "fr")[0]
    assert "{spouse} is not in the English" in errors


def test_a_whole_name_always_fits_where_names_are_put_in():
    named = _body(CUSTOM, "static wchar_t *CeWithName(const wchar_t *text, int person) {")
    assert "wchar_t who[CE_NAME_CAP];" in named and "wchar_t word[CE_NAME_CAP];" in named
    assert "MeToken(p, person, &used, word, CE_NAME_CAP)" in named
    assert "VF1_NAME_BOX_BYTES" in CUSTOM


# ===================================================================== emulated
HARNESS = r'''
#include "@SOURCE@"
static wchar_t gTText[4096];
static CeOutcome gTOutcome;
static CeChoice gTChoice;
static CePage gTPage;
// An event with these needs and words (no age limits), with Every Random Event Can Happen (every 1) or Pick an
// Event's override (every 2): can `person` be its person?
extern "C" __declspec(dllexport) int __cdecl T_Fits(unsigned needs, const wchar_t *text, int person, int every) {
    wcscpy_s(gTText, 4096, text);
    gTOutcome.weight = 1; gTOutcome.next = -1; gTOutcome.effectCount = 0;
    gTOutcome.result = (wchar_t *)L"Fine. (no effect)"; gTOutcome.effects = 0;
    gTChoice.label = (wchar_t *)L"Go"; gTChoice.outcomeCount = 1; gTChoice.outcomes = &gTOutcome;
    gTPage.text = gTText; gTPage.choiceCount = 1; gTPage.choices = &gTChoice;
    static MeInfo e;
    memset(&e, 0, sizeof e);
    e.title = L"Test"; e.kind = ME_POPUP; e.ageLow = -1; e.ageHigh = -1; e.needs = needs; e.page = &gTPage;
    gEveryEventOn = every == 1;
    gMeForce = every == 2;
    int fits = MePersonFits(e, person) ? 1 : 0;
    gEveryEventOn = false;
    gMeForce = false;
    return fits;
}
// More Events' names put in for `person`, as an event's words are.
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Fill(const wchar_t *text, int person) {
    static wchar_t buf[16384];
    gCeMore = true;
    wchar_t *out = CeWithName(text, person);
    gCeMore = false;
    wcscpy_s(buf, 16384, out ? out : L"(none)");
    free(out);
    return buf;
}
// The text DLL's Names file, stood in: the stored "Mia" is the short form of `whole`.
static char gTWhole[1300];
static const char *__cdecl T_FullName(const char *stored) { return strcmp(stored, "Mia") == 0 ? gTWhole : stored; }
extern "C" __declspec(dllexport) void __cdecl T_Names(const char *whole) {
    strcpy_s(gTWhole, sizeof gTWhole, whole);
    TextFullName = T_FullName;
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
    tmp_path = tmp_path_factory.mktemp("couples")
    src = tmp_path / "couples_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "couples_harness.dll"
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
    """Generation g's Family Tree record: its two parents (slot, the name the record keeps)."""
    rec = FAMILY_TREE + g * 0x6C8 - 0x6C4
    e.write(rec, b"\x01")
    for off, slot in ((0x04, parent1), (0xDC, parent2)):
        e.write(rec + off, names[slot].encode("ascii").ljust(25, b"\0"))
        e.write(rec + off + 0x1A, b"\x01")
        e.w32(rec + off + 0x28, slot & 0xFFFFFFFF)


def _tree(e, generations):
    e.w32(FAMILY_TREE, generations)


def _wide(e, text: str) -> int:
    at = e.alloc(2 * len(text) + 2)
    e.write(at, text.encode("utf-16-le") + b"\0\0")
    return at


def _fits(e, needs, person, text="{name} takes a walk.", every=0):
    return e.call(e.dll_export("T_Fits"), (needs, _wide(e, text), person, every)) & 0xFF


def _fill(e, text, person):
    return e.wstr(e.call(e.dll_export("T_Fill"), (_wide(e, text), person & 0xFFFFFFFF)))


NAMES = {0: "Ann", 1: "Mia", 2: "Bo", 3: "Cy", 4: "Gran", 5: "Nana"}


def _family(e, *, mia_sex=1):
    """Ann and Mia, the current couple (two women unless mia_sex is 0); Bo, a grown son of 25 with no spouse; Cy, a
    child of 8."""
    _villager(e, 0, "Ann", 1)
    _villager(e, 1, "Mia", mia_sex)
    _villager(e, 2, "Bo", 0, age=25 * 20)
    _villager(e, 3, "Cy", 0, age=8 * 20)
    _tree(e, 1)
    _record(e, 1, 0, 1, NAMES)


def test_a_same_sex_couple_at_home_is_cast_and_a_mixed_couple_is_not(emu):
    _family(emu)
    assert [_fits(emu, SAME_SEX, p) for p in (0, 1, 2, 3)] == [1, 1, 0, 0]
    _villager(emu, 1, "Mia", 0)                              # a man and a woman: not a same-sex couple
    assert [_fits(emu, SAME_SEX, p) for p in (0, 1)] == [0, 0]
    assert [_fits(emu, SPOUSE, p) for p in (0, 1)] == [1, 1]   # still "a spouse at home"
    _family(emu)
    _villager(emu, 1, "Mia", 1, away=True)                   # the spouse not at home
    assert _fits(emu, SAME_SEX, 0) == 0


def test_single_is_an_adult_with_no_current_spouse(emu):
    _family(emu)
    assert [_fits(emu, SINGLE, p) for p in (0, 1, 2, 3)] == [0, 0, 1, 0]   # married; married; Bo; a child
    _villager(emu, 1, "Mia", 1, present=False)               # Mia is gone: Ann is single again
    assert _fits(emu, SINGLE, 0) == 1


def test_an_earlier_generations_couple_is_still_married(emu):
    """After a Next Generation the grandparents keep their own record: never single, a couple to each other."""
    _family(emu)
    _villager(emu, 4, "Gran", 1, age=70 * 20)
    _villager(emu, 5, "Nana", 1, age=68 * 20)
    _tree(emu, 2)
    _record(emu, 1, 4, 5, NAMES)
    _record(emu, 2, 0, 1, NAMES)
    assert [_fits(emu, SINGLE, p) for p in (4, 5)] == [0, 0]
    assert [_fits(emu, SAME_SEX, p) for p in (4, 5)] == [1, 1]
    assert _fill(emu, "{name} and {spouse}", 4) == "Gran and Nana"
    _villager(emu, 5, "Zed", 0, age=3 * 20)                  # Nana's slot now holds someone else
    assert _fits(emu, SINGLE, 4) == 1 and _fits(emu, SAME_SEX, 4) == 0


def test_a_spouse_at_home_is_one_rule_in_every_generation(emu):
    """Need 9 as needs 11 and {spouse}: the grandparents' couple has a spouse at home too; a spouse away is none."""
    _family(emu)
    _villager(emu, 4, "Gran", 1, age=70 * 20)
    _villager(emu, 5, "Pop", 0, age=72 * 20)
    _tree(emu, 2)
    _record(emu, 1, 4, 5, {**NAMES, 5: "Pop"})
    _record(emu, 2, 0, 1, NAMES)
    assert [_fits(emu, SPOUSE, p) for p in (0, 1, 2, 3, 4, 5)] == [1, 1, 0, 0, 1, 1]
    assert [_fits(emu, SPOUSE, p, "{name} and {spouse}") for p in (4, 5)] == [1, 1]
    assert [_fits(emu, SINGLE, p) for p in (4, 5)] == [0, 0] and _fits(emu, SAME_SEX, 4) == 0
    assert _fill(emu, "{name} and {spouse}", 5) == "Pop and Gran"
    _villager(emu, 4, "Gran", 1, age=70 * 20, away=True)     # Gran away: Pop has no spouse at home, and is not single
    assert _fits(emu, SPOUSE, 5) == 0 and _fits(emu, SINGLE, 5) == 0
    assert _fill(emu, "{name} and {spouse}", 5) == "Pop and someone"


def test_the_current_couple_is_checked_by_name(emu):
    """A slot the current record names may hold someone else by now: that one is nobody's spouse."""
    _family(emu)
    _villager(emu, 1, "Zed", 0, age=3 * 20)                  # Mia's slot holds a baby now
    assert _fits(emu, SINGLE, 0) == 1 and _fits(emu, SPOUSE, 0) == 0 and _fits(emu, SAME_SEX, 0) == 0
    assert _fill(emu, "{name} and {spouse}", 0) == "Ann and someone"


def test_every_random_event_can_happen_and_the_override_keep_these_needs(emu):
    _family(emu)
    for every in (1, 2):
        assert _fits(emu, SINGLE, 0, every=every) == 0           # married: never "single"
        assert _fits(emu, SINGLE, 3, every=every) == 0           # a child: never "single"
        assert _fits(emu, SAME_SEX, 2, every=every) == 0
        assert _fits(emu, SAME_SEX, 0, every=every) == 1
        # "a spouse at home" is still skipped for an event that does not name the spouse, never for one that does
        assert _fits(emu, SPOUSE, 2, every=every) == 1
        assert _fits(emu, SPOUSE, 2, "{name} and {spouse}", every=every) == 0
        assert _fits(emu, SPOUSE, 0, "{name} and {spouse}", every=every) == 1
    _villager(emu, 1, "Mia", 0)
    assert _fits(emu, SAME_SEX, 0, every=1) == 0                 # a mixed couple, even with every event on


def test_the_spouse_name_is_put_in_whole(emu):
    _family(emu)
    assert _fill(emu, "{name} and {spouse} take a walk.", 0) == "Ann and Mia take a walk."
    assert _fill(emu, "{spouse} smiles at {name}.", 1) == "Ann smiles at Mia."
    assert _fill(emu, "{name} and {spouse}", 2) == "Bo and someone"   # no spouse: as {name} with nobody
    whole = "Mia " + "Alexandra-" * 110 + "Rose"                # over a thousand letters (the Names file's limit)
    assert len(whole) < 1200
    at = emu.alloc(len(whole) + 1)
    emu.write(at, whole.encode("ascii") + b"\0")
    emu.call(emu.dll_export("T_Names"), (at,))
    assert _fill(emu, "{name} and {spouse} renew their vows.", 0) == f"Ann and {whole} renew their vows."
    assert _fill(emu, "{name} and {spouse}, {his} spouse.", 1) == f"{whole} and Ann, her spouse."
