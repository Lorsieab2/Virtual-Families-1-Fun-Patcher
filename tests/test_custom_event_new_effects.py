"""The effects a custom event of format version 3 can have beyond the earlier ones: a like, a dislike, the age, the first
name, a hairstyle, an adopted child, a child of the couple, a collectible and a tray item.

* the patcher reads, writes and compiles them, only in an event with Version: 3;
* emulated (tests/popup_emu.py): vf1fun.dll's own code with the vanilla game's own likes, Family Tree and rename: each
  change is made once, its line says what came of it, and one that cannot be made says so and changes nothing;
* a rename goes through the call the Details screen makes, so whatever follows a rename there follows this one."""
from __future__ import annotations

import struct
import sys

import pytest

from conftest import ROOT

import vf1_custom_event_library as lib
import vf1_custom_events as ce

sys.path.insert(0, str(ROOT / "tests"))
SETTINGS = "C:\\Game\\settings.ini"
COMPILED = f"C:\\Game\\{ce.COMPILED_NAME}"
RUNNING, SNAKES = ce.like_words().index("running"), ce.like_words().index("snakes")
EFFECTS = {
    "Like: running person": ("like", RUNNING, 0, ""),
    "Dislike: snakes person": ("dislike", SNAKES, 0, ""),
    "Age: -5 person": ("age", -5, 0, ""),
    "Age: +35 person": ("age", 35, 0, ""),
    "Age: set 18 person": ("age", 18, 1, ""),
    "Rename: Maya person": ("rename", 0, 0, "Maya"),
    "Rename: Anna Maria person": ("rename", 0, 0, "Anna Maria"),
    "Rename: random person": ("rename", 0, 0, ""),
    "Hairstyle: random person": ("hairstyle", 0, 0, ""),
    "Adopt: girl 5 house": ("adopt", 5, 1, ""),
    "Adopt: any 13 house": ("adopt", 13, 2, ""),
    "Child: boy 2 house": ("child", 2, 0, ""),
    "Collectible: yes": ("give_collectible", 0, 0, ""),
    "Tray item: yes": ("give_tray_item", 0, 0, ""),
}


def one(text: str) -> ce.CustomEvent:
    [ev] = ce.parse(text, "t.txt")
    return ev


def with_effect(line: str, version: str = "Version: 3\n", title: str = "X") -> str:
    return f"Event: {title}\n{version}Text: Hello {{name}}.\n{line}\n"


# ===================================================================== the format
@pytest.mark.parametrize("line", EFFECTS)
def test_each_line_is_read_written_and_compiled(line):
    ev = one(with_effect(line))
    assert ev.ok, ev.problems
    [x] = ev.pages[0].choices[0].outcomes[0].effects
    kind, a, b, name = EFFECTS[line]
    assert (x.kind, x.a, x.b, x.target, x.name) == (kind, a, b, 0, name)
    assert lib.effect_line(x) == line and lib.describe_effect(x) != kind
    again = one(lib.write_event(ev).text)
    assert lib.shape(again) == lib.shape(ev)
    data = ce.compile_events([ev])[0].decode()
    assert data.startswith("VF1CE\t3\r\n")
    assert f"\r\nX\t{ce.EFFECT_CODES[kind]}\t{a}\t{b}\t0" + (f"\t{name}" if name else "") + "\r\n" in data


@pytest.mark.parametrize("line, why", (
    ("Like: unicorns person", "Like: write one of the game's own words, such as running or snakes, then person"),
    ("Like: running everyone", "Like: write one of the game's own words, such as running or snakes, then person"),
    ("Age: 0 person", "Age: needs years from -35 to +35 (not 0), or set and an age"),
    ("Age: 36", "Age: needs years from -35 to +35 (not 0), or set and an age"),
    ("Age: set 4 person", "Age: set needs a number of years from 5 to 75"),
    ("Age: set 76 person", "Age: set needs a number of years from 5 to 75"),
    ("Rename: person", "Rename: write the new first name or random, then person"),
    ("Rename: Abcdefghijklmnopqrs person", "Rename: the name is longer than 18 characters"),
    ("Hairstyle: blue person", "Hairstyle: write random person"),
    ("Adopt: girl 1 house", "Adopt: write girl, boy or any, then an age from 2 to 13, then house"),
    ("Child: girl 14", "Child: write girl, boy or any, then an age from 2 to 13, then house"),
    ("Collectible: 3", "Collectible: write yes"),
    ("Tray item: no", "Tray item: write yes"),
))
def test_anything_else_is_refused(line, why):
    assert one(with_effect(line)).problems == [f"line 4: {why}"]


def test_they_are_keywords_only_in_version_3():
    """An old event whose text has such a line, indented, keeps it, byte for byte."""
    old = "Event: X\nText: They wrote:\n  Age: 5\n  Child: yes\n  Like: always\n  Rename: never\n"
    ev = one(old)
    assert ev.ok and ev.pages[0].text == "They wrote: Age: 5 Child: yes Like: always Rename: never"
    assert ce.compile_events([ev])[0].startswith(b"VF1CE\t1\r\n")
    assert one(with_effect("Age: 5 person", "")).problems[0].startswith("line 3: Age: needs Version: 3 (")


def test_a_hairstyle_carries_f27_and_the_lasting_ones_ask_first():
    assert ce.outcome_tags(one(with_effect("Hairstyle: random person")).pages[0].choices[0].outcomes[0]) == {"F27"}
    asks = {line for line in EFFECTS if one(with_effect(line)).changes_family}
    assert asks == {line for line in EFFECTS if line.split(":")[0] in ("Age", "Rename", "Adopt", "Child")}
    assert not any(one(with_effect(line)).risky for line in EFFECTS)              # the compiled flag is the old question's


# ===================================================================== a stat set to 0..100 (the owner, 2026-12-30)
SETS = {"Happiness": 33, "Health": 34, "Energy": 35, "Fed": 36}


@pytest.mark.parametrize("stat", SETS)
@pytest.mark.parametrize("who, target", (("person", 0), ("everyone", 1)))
@pytest.mark.parametrize("n", (0, 1, 100))
def test_every_stat_can_be_set_to_0(stat, who, target, n):
    line = f"{stat}: set {n} {who}"
    ev = one(with_effect(line))
    assert ev.ok, ev.problems
    [x] = ev.pages[0].choices[0].outcomes[0].effects
    kills = stat == "Health" and n == 0
    assert (x.kind, x.a, x.b, x.target, x.kills) == (stat.lower() + "_set", n, 0, target, kills)
    assert ev.risky == (stat == "Health" and n < 100)
    assert ce.outcome_tags(ev.pages[0].choices[0].outcomes[0]) == ({"F01", "F03"} if kills else set())
    assert lib.effect_line(x) == line and ("dies" in lib.describe_effect(x)) == kills
    assert lib.shape(one(lib.write_event(ev).text)) == lib.shape(ev)
    data = ce.compile_events([ev])[0].decode()
    assert data.startswith("VF1CE\t3\r\n") and f"\r\nX\t{SETS[stat]}\t{n}\t0\t{target}\r\n" in data


@pytest.mark.parametrize("stat", SETS)
def test_a_set_outside_0_to_100_is_refused_and_older_versions_say_so(stat):
    why = f"line 4: {stat}: set needs a number from 0 to 100, then everyone or person"
    for wrong in ("set 101 person", "set -1 person", "set person", "set"):
        assert one(with_effect(f"{stat}: {wrong}")).problems == [why], wrong
    assert one(with_effect(f"{stat}: 0 person")).problems == [
        f"line 4: {stat}: the number must be from -100 to +100 (not 0; write set 0 to make it 0)"]
    for version in ("", "Version: 2\n"):
        [said] = one(with_effect(f"{stat}: set 0 person", version)).problems
        assert "with set needs Version: 3" in said


@pytest.mark.parametrize("ticked", ("F01", "F03"))
def test_a_death_is_kept_out_by_either_filter(ticked):
    ev = one("Event: X\nVersion: 3\nText: a\nChoice: b\nHealth: set 0 person\n")
    assert ce.apply_filters(ev, {ticked}).event is None and ce.apply_filters(ev, {"F08", "F27"}).event is not None
    assert ce.apply_filters(one("Event: X\nVersion: 3\nText: a\nChoice: b\nHealth: set 1 person\n"), {ticked}).event is not None


# ===================================================================== the game
HARNESS = r'''
static wchar_t gTLog[65536];
static void __cdecl TEvent(int, int, int, int) {}
static void __cdecl TValues(int who, const wchar_t *how, const int *was, const int *now, const wchar_t *more) {
    swprintf(gTLog + wcslen(gTLog), 4000, L"%d|%ls|%d>%d|%ls#", who, how, was[0], now[0], more);
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Log() { return gTLog; }
extern "C" __declspec(dllexport) int __cdecl T_Start() {
    LogsEvent = &TEvent;
    LogsValues = &TValues;
    LoadCustomEvents();
    gTLog[0] = 0;
    return gCustomEventCount;
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Why() { return gCeLoadWhy; }
extern "C" __declspec(dllexport) void __cdecl T_Play(int index, unsigned seed) {
    gCeSeed = seed;
    CePlay((void *)0x5000, index, 0, false, 0);
}
extern "C" __declspec(dllexport) int __cdecl T_AgeTarget(int age, int grown, int years, int set) {
    return CeAgeTarget(age, grown != 0, years, set != 0);
}
extern "C" __declspec(dllexport) int __cdecl T_Risk(int index) {
    return (CeEventRisky(gCustomEvents[index]) ? 1 : 0) | (CeEventChangesFamily(gCustomEvents[index]) ? 2 : 0);
}
extern "C" __declspec(dllexport) int *__cdecl T_State(int who) { return Stat(who, 0); }
// the events written out again, as Queue event writes them
extern "C" __declspec(dllexport) const char *__cdecl T_Again() {
    static char out[65536];
    const CeEvent *list[CE_MAX_EVENTS];
    for (int i = 0; i < gCustomEventCount; ++i) list[i] = &gCustomEvents[i];
    CeBytes b = {};
    CeSerialize(list, gCustomEventCount, b);
    memcpy(out, b.p, b.n);
    out[b.n] = 0;
    return out;
}
'''
TREE = 0x5AB908
RECORD = TREE + 0x6C8 - 0x6C4
VILLAGERS, STRIDE = 0x5B8898 + 0x14640, 0x145FC
NAME, AGE, SEX, HEAD, BODY, CONCEIVED = 0x2A44, 0x2A34, 0x2A38, 0x2A60, 0x2A64, 0x2AF8
LIKES, DISLIKES, CAREER = 0x13620, 0x1362C, 0x2B6C


@pytest.fixture(scope="module")
def dll(tmp_path_factory):
    pytest.importorskip("unicorn")
    import popup_emu
    return popup_emu.build(tmp_path_factory.mktemp("new_effects"), HARNESS)


def v(slot: int) -> int:
    return VILLAGERS + slot * STRIDE


def start(dll, *lines: str):
    import popup_emu
    e = popup_emu.PopupEmu(dll)
    parsed = ce.parse("\n".join(with_effect(line, title=f"Event {k:02}") for k, line in enumerate(lines)), "t.txt")
    assert [ev.problems for ev in parsed] == [[]] * len(lines)
    e.files_on_disk[COMPILED] = e.compiled = ce.compile_events(parsed)[0]
    e.dll_call("P_Load", e.wide(SETTINGS))
    e.home(1, "Pat")
    for slot, age in ((0, 30), (1, 8)):
        e.w32(v(slot) + AGE, age * 20 + 7)
        e.w32(v(slot) + SEX, 1)
        e.w32(v(slot) + HEAD, 3 + slot)
        e.w32(v(slot) + BODY, 5)
        e.w32(v(slot) + CAREER, 0xFFFFFFFF)
        e.w32(v(slot) + 0x13538, slot)                        # the villager's own slot number
        e.write(v(slot) + LIKES, b"\xFF" * 24)
    e.write(v(1) + 0x2A82, b"Maria\0")                        # Maria is Pat's mother, by name and looks
    e.w32(v(1) + 0x2AA4, 3)
    e.w32(v(1) + 0x2AA8, 5)
    e.w32(TREE, 1)                                            # one generation: Maria its first parent
    e.write(RECORD, b"\1")
    peep = RECORD + 4
    e.write(peep, b"Maria\0")
    e.write(peep + 0x1A, b"\1")
    e.w32(peep + 0x28, 0)
    e.w32(peep + 0x1C, 1)
    e.w32(peep + 0x20, 3)
    e.w32(RECORD + 0xDC + 0x28, 0xFFFFFFFF)
    assert e.dll_call("T_Start") == len(lines), e.wstr(e.dll_call("T_Why"))
    return e


def play(e, index: int = 0, seed: int = 7) -> str:
    """The one-button event: its page, then its outcome's lines."""
    e.frames.clear()
    clicks = [1, 1]
    e.turns = lambda popup: clicks.pop(0) if clicks else "end"
    e.dll_call("T_Play", index, seed)
    assert len(e.frames) == 2, e.frames
    return e.frames[1]["text"]


def three(e, slot: int, at: int) -> list[int]:
    return list(struct.unpack("<3i", e.read(v(slot) + at, 12)))


def log(e) -> str:
    return e.wstr(e.dll_call("T_Log"))


def test_the_loaded_events_are_written_back_byte_for_byte(dll):
    lines = sorted(EFFECTS)
    e = start(dll, *lines)
    assert e.cstr(e.dll_call("T_Again")).encode("latin-1") == e.compiled
    want = [2 if line.split(":")[0] in ("Age", "Rename", "Adopt", "Child") else 0 for line in lines]
    assert [e.dll_call("T_Risk", k) for k in range(len(lines))] == want


@pytest.mark.parametrize("bad", (b"X\t23\t9999\t0\t0", b"X\t25\t36\t0\t0", b"X\t25\t4\t1\t0", b"X\t26\t0\t0\t0\t",
                                 b"X\t27\t0\t0\t0", b"X\t29\t5\t3\t0", b"X\t31\t0\t0\t1", b"X\t37\t0\t0\t0", b"X\t34\t101\t0\t0",
                                 b"X\t34\t-1\t0\t0", b"X\t34\t0\t1\t0", b"X\t34\t0\t0\t2", b"X\t34\t0\t0\t0\tMaya",
                                 b"X\t25\t5\t0\t0\tMaya", b"X\t26\t0\t0\t0\t" + b"m" * 19, b"X\t21\t0\t0\t0"))
def test_a_damaged_line_is_never_used(dll, bad):
    e = start(dll, "Age: 5 person")
    e.files_on_disk[COMPILED] = e.compiled.replace(b"X\t25\t5\t0\t0", bad)
    import popup_emu
    again = popup_emu.PopupEmu(dll)
    again.files_on_disk[COMPILED] = e.files_on_disk[COMPILED]
    again.dll_call("P_Load", again.wide(SETTINGS))
    assert again.dll_call("T_Start") == 0


def test_a_like_takes_the_first_free_place_and_clears_the_dislike(dll):
    e = start(dll, "Like: running person", "Dislike: running person")
    e.write(v(0) + LIKES, struct.pack("<6i", 1, -1, 2, 4, RUNNING, -1))
    assert play(e) == "Maria now likes running."
    assert three(e, 0, LIKES) == [1, RUNNING, 2] and three(e, 0, DISLIKES) == [4, -1, -1]
    assert log(e).startswith("0|Custom Event|607>607|") and "running" in log(e)
    assert play(e, 0) == "(no effect)"                                          # they have it: nothing changes
    assert play(e, 1) == "Maria now dislikes running."                          # and the other way round
    assert three(e, 0, LIKES) == [1, -1, 2] and three(e, 0, DISLIKES) == [4, RUNNING, -1]


def test_a_like_with_no_free_place_changes_nothing(dll):
    e = start(dll, "Like: running person")
    e.write(v(0) + LIKES, struct.pack("<6i", 1, 2, 3, RUNNING, -1, -1))
    assert play(e) == "(no effect)"
    assert three(e, 0, LIKES) == [1, 2, 3] and three(e, 0, DISLIKES) == [RUNNING, -1, -1] and log(e) == ""


def test_the_age_moves_with_a_pregnancy_and_keeps_its_floors(dll):
    e = start(dll, "Age: -5 person", "Age: -35 person", "Age: set 40 person", "Age: set 5 person")
    e.w32(v(0) + CONCEIVED, 600)
    assert play(e, 0) == "Maria is now 25 years old."
    assert (e.r32(v(0) + AGE), e.r32(v(0) + CONCEIVED)) == (507, 500)
    assert log(e) == "0|Custom Event|607>507|#"
    assert play(e, 1) == "Maria is now 18 years old." and e.r32(v(0) + AGE) == 360
    assert play(e, 1) == "Maria's age could not be changed."                    # 18 already
    assert play(e, 2) == "Maria is now 40 years old." and e.r32(v(0) + AGE) == 800
    assert play(e, 3) == "Maria is now 18 years old."                           # a grown-up is never set under 18


@pytest.mark.parametrize("age, grown, years, way, want", (
    (160, 0, -35, 0, 100), (60, 0, -1, 0, 60), (60, 0, 1, 0, 80), (45, 0, 2, 0, 85), (60, 0, 5, 1, 100),
    (160, 0, 5, 1, 100), (160, 0, 35, 0, 860), (1000, 1, 35, 0, 1500),
    (1600, 1, 5, 0, 1600), (1600, 1, 75, 1, 1500), (1600, 1, -5, 0, 1500), (370, 1, -1, 0, 360)))
def test_the_age_rule(dll, age, grown, years, way, want):
    import popup_emu
    e = popup_emu.PopupEmu(dll)
    assert e.dll_call("T_AgeTarget", age, grown, years & 0xFFFFFFFF, way) == want


def test_a_rename_is_the_details_screens_own(dll):
    """The name, the Family Tree's copy and Pat's mother's name change; the call the Details screen makes is used, so a
    DLL that took it over to follow renames is told, before the name's bytes change."""
    e = start(dll, "Rename: Maya person")
    told = []
    site, stock = 0x44BCF8, 0x481C20
    assert (site + 5 + e.r32(site + 1)) & 0xFFFFFFFF == stock
    follow = e.fake_code(b"\xE9" + struct.pack("<i", 0) + b"\x90" * 4)
    e.write(follow, b"\xE9" + struct.pack("<I", (stock - follow - 5) & 0xFFFFFFFF))
    e.w32(site + 1, (follow - site - 5) & 0xFFFFFFFF)
    e._hook(follow, lambda: told.append((e.ecx, e.arg(0), e.cstr(e.arg(1)), e.cstr(v(0) + NAME))))
    assert play(e) == "Maria is now called Maya."
    assert told == [(TREE, v(0), "Maya", "Maria")]
    assert e.cstr(v(0) + NAME) == "Maya" and e.cstr(RECORD + 4) == "Maya"
    assert e.cstr(v(1) + 0x2A82) == "Maya" and e.cstr(v(1) + NAME) == "Pat"


def test_a_rename_leaves_a_record_of_someone_else(dll):
    e = start(dll, "Rename: Maya person")
    e.w32(v(1) + 0x2AA4, 9)                                                     # another Maria was Pat's mother
    play(e)
    assert e.cstr(v(1) + 0x2A82) == "Maria" and e.cstr(v(0) + NAME) == "Maya"


def test_a_random_name_is_one_nobody_at_home_has(dll):
    e = start(dll, "Rename: random person")
    names = set()
    for seed in (3, 5000, 77777):
        play(e, 0, seed)
        names.add(e.cstr(v(0) + NAME))
    assert len(names) > 1 and not names & {"Pat", "Maria"} and all(n.isalpha() for n in names)


def _spawns(e, room: int = 3, house: bool = True):
    calls = []

    def spawn(sex, units):
        if not house:
            return 0xFFFFFFFF
        e.home(5, "Robin")
        calls.append((sex, units))
        return 5
    e.seam(0x4816E0, lambda e: (room, 0))                                       # the tree's empty places
    e.seam(0x48BC60, lambda e: (spawn(e.arg(1), e.arg(2)), 12))                 # SpawnPeep
    e.seam(0x48B2E0, lambda e: (spawn(e.arg(1), e.arg(2)), 48))                 # SpawnPeepFull
    e.seam(0x481AA0, lambda e: (calls.append("tree") or 0, 4))                  # AddOffspring
    e.seam(0x413210, lambda e: (0, 8))
    return calls


@pytest.mark.parametrize("line, words, sex", (
    ("Adopt: girl 5 house", "Robin is adopted into the family.", 1),
    ("Adopt: boy 5 house", "Robin is adopted into the family.", 0),
    ("Child: girl 5 house", "Robin, a child of the couple, joins the family.", 1)))
def test_a_child_joins_once(dll, line, words, sex):
    e = start(dll, line)
    calls = _spawns(e)
    assert play(e) == words
    assert calls == [(sex, 100), "tree"]


@pytest.mark.parametrize("room, house", ((0, True), (3, False)))
def test_no_child_when_the_family_or_the_house_is_full(dll, room, house):
    e = start(dll, "Adopt: any 5 house")
    calls = _spawns(e, room, house)
    assert play(e) == "No child could join the family (it may be full)."
    assert calls == []


def test_the_hairstyle_the_collectible_and_the_tray_item_are_more_events_own(dll):
    e = start(dll, "Hairstyle: random person", "Collectible: yes", "Tray item: yes")
    made = []
    e.seam(0x414A20, lambda e: (made.append("collectible") or 0, 16))
    assert play(e, 0) == "Maria's hairstyle changes." and e.r32(v(0) + HEAD) != 3
    assert play(e, 1) == "A collectible appears in the yard." and made == ["collectible"]
    e.seam(0x4968E0, lambda e: (3, 4))                                          # an item's uses
    e.seam(0x4973E0, lambda e: (made.append((0x14 <= e.arg(0) < 0x1A, e.arg(1))) or 1, 8))   # into the tray
    assert play(e, 2) == "An item is put in the tray." and made == ["collectible", (True, 3)]


HEALTH, CAUSE, HAPPINESS, ENERGY, HUNGER = 0xC, 0x10, 0x38, 0x34, 0x40


def test_the_stats_are_set_and_a_health_of_0_is_the_games_own_death(dll):
    """The game's own SetHealth(0, -1) runs (its code, in the emulator): last, so the other effects still reach them; the
    event goes on, and nothing after it brings them back."""
    e = start(dll, "Happiness: set 0 person", "Energy: set 0 everyone", "Fed: set 0 person", "Health: set 40 person",
              "Health: set 0 person\nHappiness: +5 person\nHealth: +20 person", "Health: set 0 everyone")
    state = _state(e)
    for slot in (0, 1):
        for at, n in ((HAPPINESS, 50), (ENERGY, 60), (HUNGER, 30), (HEALTH, 80)):
            e.w32(state(slot) + at, n)
    def stat(slot, at):
        return e.r32(state(slot) + at)
    assert play(e, 0) == "Maria's happiness is now 0." and [stat(s, HAPPINESS) for s in (0, 1)] == [0, 50]
    assert play(e, 1) == "Everyone's energy is now 0." and [stat(s, ENERGY) for s in (0, 1)] == [0, 0]
    assert play(e, 2) == "Maria's Fed is now 0." and [stat(s, HUNGER) for s in (0, 1)] == [100, 30]
    assert play(e, 3) == "Maria's health is now 40." and [stat(s, HEALTH) for s in (0, 1)] == [40, 80]
    assert play(e, 4) == "Maria dies.\nMaria gains 5 happiness.\nMaria gains 20 health."
    assert [stat(s, HEALTH) for s in (0, 1)] == [0, 80] and stat(0, CAUSE) == 0xFFFFFFFF and stat(0, HAPPINESS) == 5
    e.w32(state(0) + HEALTH, 80)
    assert play(e, 5) == "Everyone dies." and [stat(s, HEALTH) for s in (0, 1)] == [0, 0]
    assert [e.dll_call("T_Risk", k) for k in range(6)] == [0, 0, 0, 1, 1, 1]


def _state(e):
    """slot -> the address of a villager's state (Stat's base): the harness asks the DLL."""
    return lambda slot: e.dll_call("T_State", slot)
