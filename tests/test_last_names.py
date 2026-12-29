"""Family Members Have Last Names (patcher/vf1_last_names.py): the rules, the save's Last Names file, the list, and
the Last Names window's renames in the save and in every log. Every test works on a save folder built in tmp_path
with a fake process list; no real save, game or process is touched. The DLL's own code is run in
tests/test_last_names_dll.py."""
from __future__ import annotations

import struct
from datetime import datetime
from pathlib import Path

import pytest

import vf1_save_layout as layout
import vf1_copy_slot as cs
import vf1_genealogy as gen
import vf1_last_names as ln
import vf1_names
import vf1_save as vs
import vf1_save_backup as sb
import vf1_text
from conftest import ROOT

NOW = datetime(2026, 11, 29, 12, 30, 5)


class Processes:
    def __init__(self, *answers):
        self.answers = list(answers) or [[]]
        self.calls = 0

    def find(self, exe_name):
        self.calls += 1
        return self.answers[min(self.calls - 1, len(self.answers) - 1)]


# ---------------------------------------------------------------------------------------------- the list
def test_the_list_is_the_owners_101_and_the_virtual_villagers_50():
    assert len(ln.OWNER_NAMES) == 101 and len(set(ln.OWNER_NAMES)) == 101
    assert ln.OWNER_NAMES[0] == "Humphrey" and "Calpurnica" in ln.OWNER_NAMES and "Campagnia" in ln.OWNER_NAMES
    assert len(ln.VV_NAMES) == 50 and ln.VV_NAMES[0] == "Akikai" and ln.VV_NAMES[-1] == "Wikimak"
    assert ln.POOL == ln.OWNER_NAMES + ln.VV_NAMES and len(set(ln.POOL)) == 151
    assert all(n.isascii() and " " not in n for n in ln.POOL)


def test_the_dlls_list_is_up_to_date():
    import importlib.util
    spec = importlib.util.spec_from_file_location("pool", ROOT / "scripts" / "build_vf1_last_names_pool.py")
    pool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pool)
    assert (ROOT / "native" / "vf1last" / "vf1last_pool.h").read_text(encoding="utf-8") == pool.header_text(), \
        "run python scripts/build_vf1_last_names_pool.py"


# ---------------------------------------------------------------------------------------------- the name rule
@pytest.mark.parametrize("name, known, last", [
    ("Ann", (), ""),                                   # one word: no last name
    ("Ann Hopkins", (), "Hopkins"),
    ("Bob Smith III", (), "Smith"),                    # a trailing numeral is passed over
    ("Mary Ann Smith", (), "Smith"),
    ("Ann Van Dyke", ("Van Dyke",), "Van Dyke"),       # a known last name of several words
    ("Ann Van Dyke", (), "Dyke"),
    ("Zoë 日本", (), "日本"),
    ("  Ann   Hopkins  ", (), "Hopkins"),
])
def test_the_last_name_a_name_carries(name, known, last):
    assert ln.last_of(name, known) == last


def test_a_name_with_more_than_one_word_and_a_short_form_are_kept():
    assert not ln.has_last_name("Ann") and ln.has_last_name("Mary Jane")
    assert ln.has_last_name("Bartholomew..."), "a short form whose whole name is not known"


@pytest.mark.parametrize("name, last, out", [
    ("Ann", "Hopkins", "Ann Hopkins"),
    ("Ann Hopkins", "Smith", "Ann Smith"),
    ("Bob Smith III", "Jones", "Bob Jones III"),
    ("Ann Hopkins", "", "Ann"),
    ("Ann Van Dyke", "Quinn", "Ann Van Quinn"),
])
def test_with_last_replaces_the_last_name(name, last, out):
    assert ln.with_last(name, last) == out
    assert ln.with_last("Ann Van Dyke", "Quinn", ("Van Dyke",)) == "Ann Quinn"


def test_a_last_name_is_added_only_when_the_whole_name_fits():
    assert ln.appended("Ann", "Hopkins", long_names=False) == "Ann Hopkins"
    assert ln.appended("Bartholomew", "Featherstonehaugh", long_names=False) is None      # 29 bytes > 18
    assert ln.appended("Bartholomew", "Featherstonehaugh", long_names=True) == "Bartholomew Featherstonehaugh"
    assert ln.appended("W" * 14, "Lee", long_names=False) == "W" * 14 + " Lee"            # exactly 18
    assert ln.appended("W" * 15, "Lee", long_names=False) is None
    assert ln.ROOM == 18, "what the game keeps of a name typed in its boxes (GetText(.., 0x13))"
    assert ln.appended("A" * 1190, "Featherstone", long_names=True) is None              # past the one limit
    assert ln.appended("\u65e5" * 4, "Lee", long_names=False) == "\u65e5" * 4 + " Lee"     # 12 + 4 bytes as stored
    assert ln.appended("\u65e5" * 5, "Lee", long_names=False) is None                     # 15 + 4
    assert ln.appended("Ann", "", long_names=True) is None


# ---------------------------------------------------------------------------------------------- the rules
def coin(*answers):
    seq = list(answers)
    return lambda: seq.pop(0)


def test_a_persons_own_rule_always_wins_over_the_familys():
    assert ln.decide("mother", None, "father") == "mother"
    assert ln.decide(None, "list", "village") == "list"
    assert ln.decide("random", "random", "father") == "random"


def test_parents_whose_own_rules_disagree_toss_a_coin_for_each_child():
    assert ln.decide("father", "mother", "village", coin(True)) == "father"
    assert ln.decide("father", "mother", "village", coin(False)) == "mother"


def test_without_own_rules_the_familys_and_without_one_from_the_father():
    assert ln.decide(None, None, "mother") == "mother"
    assert ln.decide(None, None, None) == "father" == ln.DEFAULT_RULE


def test_from_the_father_and_from_the_mother_never_fall_back_to_the_other_parent():
    assert ln.child_last_name("father", "Bob Hunter", "Ann Hopkins", "Hopkins") == "Hunter"
    assert ln.child_last_name("mother", "Bob Hunter", "Ann Hopkins", "Hopkins") == "Hopkins"
    assert ln.child_last_name("father", "Bob", "Ann Hopkins", "Hopkins") == "", "a known father with none: none"
    assert ln.child_last_name("mother", "Bob Hunter", "Ann", "Hopkins") == ""
    assert ln.child_last_name("father", None, "Ann Quinn", "Hopkins") == "Quinn", "an unknown father: the mother's"
    assert ln.child_last_name("mother", "Bob Hunter", None, "Hopkins") == "Hunter"


def test_an_adopted_child_takes_the_familys_last_name():
    # the owner, 2026-12-03: what a child of the current couple would take, else the family's name
    assert ln.adopted_last_name("father", "Bob Hunter", "Ann Hopkins", "Hopkins") == "Hunter"
    assert ln.adopted_last_name("mother", "Bob Hunter", "Ann Hopkins", "Hopkins") == "Hopkins"
    assert ln.adopted_last_name("father", "Bob", "Ann Hopkins", "Kent") == "Kent", "none by the rule: the family's"
    assert ln.adopted_last_name("father", None, None, " Van Dyke ") == "Van Dyke", "no couple yet: the family's, whole"
    assert ln.adopted_last_name("father", None, "Ann Quinn", "Hopkins") == "Quinn"
    assert ln.adopted_last_name("list", "Bob", "Ann", "Kent", draw=lambda names: names[0]) == ln.POOL[0]


def test_fifty_fifty_takes_the_other_parent_when_the_coins_has_none():
    assert ln.child_last_name("random", "Bob Hunter", "Ann Hopkins", "X", coin=coin(True)) == "Hunter"
    assert ln.child_last_name("random", "Bob Hunter", "Ann Hopkins", "X", coin=coin(False)) == "Hopkins"
    assert ln.child_last_name("random", "Bob", "Ann Hopkins", "X", coin=coin(True)) == "Hopkins"
    assert ln.child_last_name("random", "Bob", "Ann", "X", coin=coin(True)) == ""
    assert ln.child_last_name("random", None, "Ann Quinn", "X", coin=coin(True)) == "Quinn"


def test_random_from_the_list_and_from_ever_used_names():
    picked = []
    draw = lambda names: (picked.append(list(names)), names[-1])[1]  # noqa: E731
    assert ln.child_last_name("list", "Bob Hunter", "Ann Hopkins", "X", draw=draw) == ln.POOL[-1]
    assert picked[-1] == list(ln.POOL)
    assert ln.child_last_name("village", "Bob", "Ann", "X", draw=draw, used=["Hopkins", "Quinn", "Hopkins"]) == "Quinn"
    assert picked[-1] == ["Hopkins", "Quinn"], "every ever-used name once, each as likely"
    assert ln.child_last_name("village", "Bob", "Ann", "X", draw=draw, used=[]) == ln.POOL[-1], "none used: the list"


# ---------------------------------------------------------------------------------------------- the file
def test_the_file_reads_back_as_written(tmp_path):
    rec = ln.Record("mother", {("Ann Hopkins", 3, 4, 1): "list", ("Bob Hunter", 7, 8, 0): "village"},
                    ["Hopkins", "Hunter"], [])
    path = ln.write(tmp_path, 2, rec)
    assert path == tmp_path / "Virtual Families 1 Patcher Data" / "Last Names" / "Virtual Families2.ldw.dat"
    assert path.read_text(encoding="utf-8") == (
        "VF1 LAST NAMES v1\nrule\tmother\nperson\tAnn Hopkins\t3\t4\tF\tlist\nperson\tBob Hunter\t7\t8\tM\tvillage\n"
        "used\tHopkins\nused\tHunter\n")
    back = ln.read(tmp_path, 2)
    assert (back.rule, back.own, back.used) == (rec.rule, rec.own, rec.used)
    assert [p.name for p in path.parent.iterdir()] == [path.name], "no temporary file left"


def test_no_file_is_no_rule_so_from_the_father(tmp_path):
    rec = ln.read(tmp_path, 1)
    assert rec.rule is None and rec.family_rule == "father" and not rec.own and not rec.used


def test_used_names_only_ever_grow(tmp_path):
    ln.write(tmp_path, 1, ln.Record(None, {}, ["Hopkins"], []))
    path = ln.record_path(tmp_path, 1)
    path.write_text(path.read_text(encoding="utf-8") + "used\tQuinn\n", encoding="utf-8")   # the game added one
    ln.write(tmp_path, 1, ln.Record("random", {}, ["Hopkins", "Lee"], []))
    assert ln.read(tmp_path, 1).used == ["Hopkins", "Quinn", "Lee"]


def test_lines_it_does_not_know_are_kept_and_disagreeing_lines_give_no_own_rule(tmp_path):
    path = ln.record_path(tmp_path, 3)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"VF1 LAST NAMES v1\r\nfuture\tthing\r\nperson\tAnn\t3\t4\tF\tfather\r\n"
                     b"person\tAnn\t3\t4\tF\tmother\r\nperson\tCid\t1\t2\tM\tnonsense\r\nrule\tlist\r\n")
    rec = ln.read(tmp_path, 3)
    assert rec.own == {} and rec.rule is None, "a family rule is never 'list'; a person's two rules disagree"
    assert "future\tthing" in rec.other and "person\tCid\t1\t2\tM\tnonsense" in rec.other
    ln.write(tmp_path, 3, rec)
    assert "future\tthing\n" in path.read_text(encoding="utf-8")


def test_an_own_rule_follows_the_person_when_their_look_changes():
    """As vf1last.dll's OwnRule (the Virtual Families 2 patcher's PR #631): the exact look's line, else the lines with
    the person's name and sex that agree, else those with the same head, else those with the same body."""
    rec = ln.parse(b"VF1 LAST NAMES v1\nperson\tAnn\t3\t4\tF\tmother\nperson\tBob\t7\t8\tM\tfather\n")
    assert rec.own_rule(("Ann", 3, 4, 1)) == "mother"
    assert rec.own_rule(("Ann", 3, 40, 1)) == "mother" and rec.own_rule(("Ann", 12, 40, 1)) == "mother"
    assert rec.own_rule(("Ann", 3, 4, 0)) is None and rec.own_rule(("Ann Hopper", 3, 4, 1)) is None
    two = ln.parse(b"VF1 LAST NAMES v1\nperson\tAnn\t3\t9\tF\tmother\nperson\tAnn\t5\t4\tF\tlist\n")
    assert two.own_rule(("Ann", 3, 4, 1)) == "mother", "the same head decides"
    assert two.own_rule(("Ann", 8, 4, 1)) == "list", "else the same body"
    assert two.own_rule(("Ann", 8, 8, 1)) is None, "nothing decides"
    clash = ln.parse(b"VF1 LAST NAMES v1\nperson\tAnn\t3\t4\tF\tmother\nperson\tAnn\t3\t4\tF\tlist\n")
    assert clash.own_rule(("Ann", 3, 4, 1)) is None and clash.own_rule(("Ann", 3, 5, 1)) is None
    # "no own rule" removes every line the person is found by
    two.drop_own(("Ann", 8, 8, 1))
    assert two.own == {} and two.own_rule(("Ann", 3, 4, 1)) is None


def test_a_file_that_is_not_a_last_names_file_is_left_alone(tmp_path):
    path = ln.record_path(tmp_path, 4)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"something else\n")
    with pytest.raises(ln.RecordError):
        ln.read(tmp_path, 4)
    with pytest.raises(ln.RecordError):
        ln.write(tmp_path, 4, ln.Record("father"))
    assert path.read_bytes() == b"something else\n"


def test_the_file_belongs_to_its_slot_and_copy_player_slot_carries_it(tmp_path):
    rel = Path(layout.DATA) / "Last Names" / "Virtual Families3.ldw.dat"
    assert vs.file_owner(rel) == (3, "last names file")
    assert vs.file_owner(Path(layout.DATA) / "Last Names" / "Virtual Families23.ldw.dat") == (3, "last names file")
    ln.write(tmp_path, 3, ln.Record("mother"))
    (tmp_path / "Virtual Families3.ldw").write_bytes(b"x")
    assert rel in cs.slot_files(tmp_path, 3)
    import vf1_move_slot as ms
    assert rel in ms.slot_everything(tmp_path, 3), "Move and Delete Player Slot take it with the slot"
    assert cs._renumber(rel.name, 3, 5) == "Virtual Families5.ldw.dat"
    earlier = Path(layout.DATA) / "Last Names" / "Virtual Families3.ldw.earlier-1.dat"
    (tmp_path / earlier).write_bytes(b"VF1 LAST NAMES v1\n")
    assert earlier in cs.slot_files(tmp_path, 3), "an earlier family's file goes with the slot too"
    assert vs.file_owner(earlier) == (3, "earlier family's last names file")
    assert sb.file_slot(rel) == 3, "Back Up Saves and Restore Saves take it with the slot"
    fresh = Path(layout.DATA) / "Last Names" / "Virtual Families3.ldw.new-family.dat"
    (tmp_path / fresh).write_bytes(b"VF1 LAST NAMES v1\n")
    assert fresh in cs.slot_files(tmp_path, 3), "a new family's fresh file goes with the slot too"
    assert fresh in ms.slot_everything(tmp_path, 3)
    assert cs._renumber(fresh.name, 3, 5) == "Virtual Families5.ldw.new-family.dat"
    assert vs.file_owner(fresh) == (3, "new family's last names file")
    assert sb.file_slot(fresh) == 3


def test_while_the_earlier_familys_file_waits_the_new_familys_fresh_file_is_read_and_written(tmp_path):
    """The owner (2026-12-17, "Start a fresh file"): when vf1last.dll could not set the earlier family's file aside,
    the new family's file is "<save file>.new-family.dat" in the older layout's Last Names folder, whatever the
    router says; the Last Names window reads and writes it, and the earlier family's file is never touched."""
    old = ln.record_path(tmp_path, 2)
    old.parent.mkdir(parents=True)
    old.write_bytes(b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    fresh = layout.older_place(tmp_path, ln.FOLDER, "Virtual Families2.ldw" + ln.NEW_FAMILY)
    fresh.write_bytes(b"VF1 LAST NAMES v1\nused\tHopkins\n")
    assert ln.record_path(tmp_path, 2) == fresh
    rec = ln.read(tmp_path, 2)
    assert rec.rule is None and rec.used == ["Hopkins"]
    ln.write(tmp_path, 2, ln.Record("random", {}, ["Hunter"], []))
    assert fresh.read_bytes() == b"VF1 LAST NAMES v1\nrule\trandom\nused\tHopkins\nused\tHunter\n"
    assert old.read_bytes() == b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n"
    # the same name as the DLL's, and the same most it looks for
    cpp = (ROOT / "native" / "vf1last" / "vf1last.cpp").read_text(encoding="utf-8")
    assert f'"{ln.NEW_FAMILY[:-len(".dat")]}"' in cpp
    assert f"static const unsigned FreshMost = {ln.FRESH_MOST};" in cpp


def noted(tmp_path, *fresh: Path) -> Path:
    """vf1last.dll's note beside it (vf1last.new-family.txt): the fresh file each family uses, as the DLL writes it."""
    dll = tmp_path / "Game" / "Virtual Families 1 Patcher Files"
    dll.mkdir(parents=True, exist_ok=True)
    (dll / ln.NOTE).write_bytes(b"".join(str(f).encode("mbcs") + b"\r\n" for f in fresh))
    return dll


@pytest.fixture
def dll_folders():
    yield ln.remember_dll_folders
    ln.remember_dll_folders([])


def test_a_noted_fresh_file_that_could_not_be_made_shows_nothing_of_the_earlier_family(tmp_path, dll_folders):
    """The coordinator, after the review of #331: vf1last.dll could not make the new family's fresh file (its folder
    denies new files) and noted it beside itself. The patcher reads that note: it never shows the earlier family's
    file as the new family's. It shows nothing (no rule, no used names), with a plain line why."""
    old = ln.record_path(tmp_path, 2)
    old.parent.mkdir(parents=True)
    old.write_bytes(b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    fresh = layout.older_place(tmp_path, ln.FOLDER, "Virtual Families2.ldw.new-family.dat")
    assert ln.waiting_line(tmp_path, 2) is None
    dll_folders([noted(tmp_path, fresh)])
    assert ln.record_path(tmp_path, 2) == fresh
    rec = ln.read(tmp_path, 2)
    assert rec.rule is None and rec.used == []
    line = ln.waiting_line(tmp_path, 2)
    assert line and "kept aside" in line and "could not be made yet" in line and str(fresh) in line
    assert old.read_bytes() == b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n"
    # another save's note never counts for this one; once the fresh file is there, it is the family's (no line)
    dll_folders([noted(tmp_path, layout.older_place(tmp_path, ln.FOLDER, "Virtual Families3.ldw.new-family.dat"))])
    assert ln.record_path(tmp_path, 2) == old and ln.waiting_line(tmp_path, 2) is None
    dll_folders([noted(tmp_path, fresh)])
    fresh.write_bytes(b"VF1 LAST NAMES v1\nused\tHopkins\n")
    assert ln.record_path(tmp_path, 2) == fresh and ln.waiting_line(tmp_path, 2) is None
    assert ln.read(tmp_path, 2).used == ["Hopkins"]


def test_the_note_or_the_newest_fresh_file_whichever_is_newer(tmp_path, dll_folders):
    old = ln.record_path(tmp_path, 2)
    old.parent.mkdir(parents=True)
    old.write_bytes(b"VF1 LAST NAMES v1\nrule\tmother\n")
    first = layout.older_place(tmp_path, ln.FOLDER, "Virtual Families2.ldw.new-family.dat")
    first.write_bytes(b"VF1 LAST NAMES v1\nused\tHopkins\n")
    second = first.with_name("Virtual Families2.ldw.new-family-2.dat")
    dll_folders([noted(tmp_path, second)])              # the second family's could not be made
    assert ln.record_path(tmp_path, 2) == second and ln.read(tmp_path, 2).used == []
    second.write_bytes(b"VF1 LAST NAMES v1\nused\tOrtiz\n")
    third = first.with_name("Virtual Families2.ldw.new-family-3.dat")
    third.write_bytes(b"VF1 LAST NAMES v1\nused\tLane\n")
    assert ln.record_path(tmp_path, 2) == third, "a note older than the newest fresh file there"


def test_the_window_shows_the_line_and_the_patcher_remembers_the_dll_folder():
    gui = (ROOT / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    assert "last_names.waiting_line(where, info.slot)" in gui
    assert "vf1_number_names.waiting_line(folder, info.slot)" in gui
    assert "last_names.remember_dll_folders(" in gui
    assert f'"{ln.NOTE}"' not in gui and (ROOT / "native" / "vf1last" / "vf1last.cpp").read_text(
        encoding="utf-8").count(f'L"{ln.NOTE}"') == 1


def test_the_newest_fresh_file_is_the_familys(tmp_path):
    """The review of #331: a new family that began while the family before still used a fresh file it could not set
    aside has the next numbered one, "<save file>.new-family-<k>.dat"; the newest there is the family's (vf1last.cpp
    NewestFresh), never an older family's. Each goes with its slot too."""
    old = ln.record_path(tmp_path, 2)
    old.parent.mkdir(parents=True)
    old.write_bytes(b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    first = layout.older_place(tmp_path, ln.FOLDER, "Virtual Families2.ldw.new-family.dat")
    first.write_bytes(b"VF1 LAST NAMES v1\nrule\tfather\nused\tHopkins\n")
    second = layout.older_place(tmp_path, ln.FOLDER, "Virtual Families2.ldw.new-family-2.dat")
    second.write_bytes(b"VF1 LAST NAMES v1\nused\tOrtiz\n")
    assert ln.record_path(tmp_path, 2) == second
    assert ln.read(tmp_path, 2).used == ["Ortiz"]
    third = second.with_name("Virtual Families2.ldw.new-family-12.dat")
    third.write_bytes(b"VF1 LAST NAMES v1\n")
    assert ln.record_path(tmp_path, 2) == third
    rel = Path(layout.DATA) / "Last Names" / third.name
    assert rel in cs.slot_files(tmp_path, 2) and sb.file_slot(rel) == 2
    assert cs._renumber(third.name, 2, 4) == "Virtual Families4.ldw.new-family-12.dat"
    assert vs.file_owner(rel) == (2, "new family's last names file")


# ---------------------------------------------------------------------------------------------- a save to rename
HEADER = 24


def payload_offset(gs: int) -> int:
    return HEADER + gs - vs.GS_BASE


def put_villager(buf, slot, name, sex, head, body, years, *, present=1, health=90, parents=(b"", 0, 0, b"", 0, 0),
                 pending=(b"", 0, 0)):
    at = payload_offset(vs.GS_VILLAGERS) + slot * vs.VILLAGER_RECORD
    buf[at] = present
    bio = at + 8
    struct.pack_into("<ii", buf, bio, years * 20, sex)
    buf[bio + 0x10:bio + 0x2C] = vf1_text.encode(name).ljust(0x1C, b"\0")
    struct.pack_into("<ii", buf, bio + 0x2C, head, body)
    buf[bio + 0x34:bio + 0x4E] = parents[0].ljust(0x1A, b"\0")
    buf[bio + 0x4E:bio + 0x68] = parents[3].ljust(0x1A, b"\0")
    struct.pack_into("<4i", buf, bio + 0x68, parents[1], parents[2], parents[4], parents[5])
    buf[bio + 0x7C:bio + 0x98] = pending[0].ljust(0x1C, b"\0")
    struct.pack_into("<ii", buf, bio + 0x98, pending[2], pending[1])
    struct.pack_into("<ii", buf, at + 0xA8 + 0xC, health, -1)


def put_peep(buf, record, which, name, sex, head, body, slot):
    at = payload_offset(vs.GS_FAMILY_TREE) + record * vs.FAMILY_RECORD
    buf[at] = 1
    peep = at + (4 if which == 0 else 0xDC if which == 1 else 0x1B8 + (which - 2) * vs.PEEP_RECORD)
    buf[peep:peep + 0x1A] = vf1_text.encode(name).ljust(0x1A, b"\0")
    buf[peep + 0x1A] = 1
    struct.pack_into("<iiii", buf, peep + 0x1C, sex, head, body, slot)
    if which >= 2:
        struct.pack_into("<i", buf, at + 0x1B4, max(struct.unpack_from("<i", buf, at + 0x1B4)[0], which - 1))


def family_save(family="Hopkins") -> bytearray:
    """Ann Hopkins (founder, 30) married to Bob (31); their children Cid (8) and Dee (6, Dee's mother pregnant by Bob is
    not modelled); a dead Eve (Ann's mother, generation 1 has her)."""
    buf = bytearray(b"ldwg" + struct.pack("<IqII", 1700000000, 1700000000, vs.PAYLOAD_SIZE, 0)
                    + bytes(vs.PAYLOAD_SIZE))
    fam = payload_offset(vs.GS_FAMILY_NAME)
    buf[fam:fam + 0x1C] = family.encode().ljust(0x1C, b"\0")
    put_villager(buf, 0, "Ann", 1, 3, 4, 30, pending=(b"Bob", 7, 8))
    put_villager(buf, 1, "Bob", 0, 7, 8, 31)
    put_villager(buf, 2, "Cid", 0, 11, 12, 8, parents=(b"Bob", 7, 8, b"Ann", 3, 4))
    put_villager(buf, 3, "Dee", 1, 13, 14, 6, parents=(b"Joey", 7, 8, b"Ann", 3, 4))
    put_villager(buf, 4, "Eve", 1, 3, 4, 70, health=0)
    put_peep(buf, 0, 0, "Ann", 1, 3, 4, 0)
    put_peep(buf, 0, 1, "Bob", 0, 7, 8, 1)
    put_peep(buf, 0, 2, "Cid", 0, 11, 12, 2)
    put_peep(buf, 0, 3, "Dee", 1, 13, 14, 3)
    return buf


HISTORY = (
    "Family: Hopkins (Save 1)\r\n"
    "[2026-11-01 10:00:00] Marriage 1\r\n  Family member: Ann\r\n    Age: 26\r\n    Sex: Female\r\n    Head: 3\r\n"
    "    Body: 4\r\n  Married: Bob\r\n    Age: 27\r\n    Sex: Male\r\n    Head: 7\r\n    Body: 8\r\n"
    "  Current spouse of Ann: Bob\r\n  Generation: 1\r\n\r\n"
    "[2026-11-01 11:00:00] Birth 1\r\n  Child: Cid\r\n    Sex: Male\r\n    Head: 11\r\n    Body: 12\r\n"
    "  Mother: Ann\r\n    Head: 3\r\n    Body: 4\r\n  Father: Bob\r\n    Head: 7\r\n    Body: 8\r\n"
    "  Born as: Single birth\r\n  Generation: 1\r\n\r\n"
    "[2026-11-01 12:00:00] Death 1\r\n  Name: Bob\r\n  Age at death: 80\r\n  Sex: Male\r\n  Head: 9\r\n  Body: 9\r\n"
    "  Family role: Grandparent\r\n  Generation: 1\r\n\r\n"
)


@pytest.fixture
def folder(tmp_path):
    where = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    where.mkdir(parents=True)
    (where / "Virtual Families1.ldw").write_bytes(bytes(family_save()))
    (where / "Virtual Families21.ldw").write_bytes(bytes(family_save()))
    hist = where / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History"
    hist.mkdir(parents=True)
    (hist / "Family History 1.txt").write_bytes(HISTORY.encode("utf-8"))
    return where


def key(name, head, body, sex):
    return (name, head, body, sex)


def test_the_living_family_members_are_listed_oldest_first(folder):
    people = ln.family_members(folder, 1)
    assert [(m.name, m.years) for m in people] == [("Bob", 31), ("Ann", 30), ("Cid", 8), ("Dee", 6)], "Eve is dead"
    assert ln.family_name(folder, 1) == "Hopkins"


def test_a_rename_reaches_every_field_that_names_the_person(folder):
    data = (folder / "Virtual Families1.ldw").read_bytes()
    out, n = ln.rename_save(data, {key("Bob", 7, 8, 0): "Bob Hunter"}, lambda s: s)
    save = vs.parse_save(out)
    assert save.villagers[1].name == "Bob Hunter"
    assert save.villagers[2].parent1_name == "Bob Hunter", "his son's father"
    assert save.villagers[3].parent1_name == "Joey", "the game's natural-birth 'Joey' is nobody"
    assert save.villagers[0].pending_father_name == "Bob Hunter", "the father of the baby she carries"
    assert save.family_records[0].parent2.name == "Bob Hunter"
    assert save.family_records[0].parent1.name == "Ann" and save.villagers[0].name == "Ann"
    assert n == 4
    differ = [i for i in range(len(data)) if data[i] != out[i]]
    assert len(differ) <= 4 * len(" Hunter"), "nothing else changes"


def test_a_long_name_never_takes_a_name_already_stored(folder):
    """"Bartholomew Chr..." typed as a name fits its field, so no Names file line tells of it: a long name's short form
    is another one, or both would show as the long name."""
    typed, long = "Bartholomew Chr...", "Bartholomew Christopher"
    assert vf1_names.short_form(long, vf1_names.MEMBER_ROOM, {}) == typed
    path = folder / "Virtual Families1.ldw"
    before = path.read_bytes()
    named, _n = ln.rename_save(before, {key("Bob", 7, 8, 0): typed}, lambda s: s)
    # only an older copy of the save has it: loading that copy must still show the name typed
    (folder / "Virtual Families41.ldw").write_bytes(named)
    assert typed in vf1_names.names_as_stored(folder)
    work = ln.plan(folder, 1, {key("Ann", 3, 4, 1): long})
    assert [(e.full, e.short) for e in work.names] == [(long, "Bartholomew Ch2...")]
    # both given at once
    (folder / "Virtual Families41.ldw").unlink()
    work = ln.plan(folder, 1, {key("Bob", 7, 8, 0): typed, key("Ann", 3, 4, 1): long})
    assert [(e.full, e.short) for e in work.names] == [(long, "Bartholomew Ch2...")]
    assert vf1_names.Book(folder).store(1, typed, vf1_names.MEMBER_ROOM) == (typed, None)


def test_a_namesake_with_other_looks_keeps_their_name(folder):
    data = (folder / "Virtual Families1.ldw").read_bytes()
    out, _n = ln.rename_save(data, {key("Bob", 7, 9, 0): "Bob Hunter"}, lambda s: s)
    assert out == data


def test_the_logs_follow_the_person_by_name_and_looks(folder):
    text = HISTORY
    out = ln.rename_log(text, {key("Bob", 7, 8, 0): "Bob Hunter"}, lambda s: s, {})
    assert "  Married: Bob Hunter\r\n" in out and "  Father: Bob Hunter\r\n" in out
    assert "  Name: Bob\r\n" in out, "the dead grandfather Bob (other looks) keeps his name"
    assert "  Current spouse of Ann: Bob\r\n" in out, "a line without looks: only a name nobody else has"
    out = ln.rename_log(text, {key("Ann", 3, 4, 1): "Ann Hopkins"}, lambda s: s, {"Ann": "Ann Hopkins"})
    assert "  Family member: Ann Hopkins\r\n" in out and "  Mother: Ann Hopkins\r\n" in out
    assert "  Current spouse of Ann Hopkins: Bob\r\n" in out
    assert out.startswith("Family: Hopkins (Save 1)\r\n")


def test_giving_last_names_renames_the_living_in_the_save_and_every_log(folder):
    before = (folder / "Virtual Families1.ldw").read_bytes()
    result = ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins", key("Cid", 11, 12, 0): "Cid Hopkins"},
                                rule="mother", own={key("Ann", 3, 4, 1): "list"}, processes=Processes(), now=NOW)
    save = vs.read_save(folder / "Virtual Families1.ldw")
    assert [v.name for v in save.villagers[:5]] == ["Ann Hopkins", "Bob", "Cid Hopkins", "Dee", "Eve"]
    assert save.villagers[3].parent2_name == "Ann Hopkins"
    assert [p.name for p in [save.family_records[0].parent1, *save.family_records[0].children]] == \
        ["Ann Hopkins", "Cid Hopkins", "Dee"]
    assert vs.read_save(folder / "Virtual Families21.ldw").villagers[0].name == "Ann Hopkins", "the older copy too"
    log = (folder / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt")
    text = log.read_bytes().decode("utf-8")
    assert "  Child: Cid Hopkins\r\n" in text and "  Mother: Ann Hopkins\r\n" in text
    rec = ln.read(folder, 1)
    assert rec.rule == "mother" and rec.own == {key("Ann Hopkins", 3, 4, 1): "list"}, "her own rule follows her"
    assert "Hopkins" in rec.used
    backups = sb.list_backups(folder)
    assert len(backups) == 1 and backups[0].before_last_names and "(before last names)" in backups[0].label
    assert (backups[0].path / "Virtual Families1.ldw").read_bytes() == before
    assert set(result.renamed.values()) == {"Ann Hopkins", "Cid Hopkins"}


def test_giving_last_names_adds_one_record_saying_who_got_which_name(folder):
    """The owner (2026-12-06): "everything is important and must be logged". One record per use of the window."""
    log = folder / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt"
    ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins", key("Cid", 11, 12, 0): "Cid Hopkins"},
                       rule="mother", own={key("Ann", 3, 4, 1): "list"}, processes=Processes(), now=NOW)
    text = log.read_bytes().decode("utf-8")
    generation = vs.read_save(folder / "Virtual Families1.ldw").generation
    assert text.endswith(
        "  Family role: Grandparent\r\n  Generation: 1\r\n\r\n"
        "[2026-11-29 12:30:05] Last names given 1\r\n"
        "  Family member: Ann Hopkins\r\n    Old name: Ann\r\n    Old own rule: Use the family's rule\r\n"
        "    New own rule: Random from the list\r\n    Age: 30\r\n    Sex: Female\r\n    Head: 3\r\n    Body: 4\r\n"
        "  Family member: Cid Hopkins\r\n    Old name: Cid\r\n    Age: 8\r\n    Sex: Male\r\n    Head: 11\r\n"
        "    Body: 12\r\n"
        "  Old family rule: From the father\r\n  New family rule: From the mother\r\n"
        f"  How: Last Names window\r\n  Generation: {generation}\r\n\r\n")
    # A later rename follows the person into this record too (it names them with their looks).
    ln.give_last_names(folder, 1, {key("Ann Hopkins", 3, 4, 1): "Ann Lyons"}, processes=Processes(), now=NOW)
    text = log.read_bytes().decode("utf-8")
    assert "  Family member: Ann Lyons\r\n    Old name: Ann\r\n" in text
    assert text.endswith("[2026-11-29 12:30:05] Last names given 2\r\n  Family member: Ann Lyons\r\n"
                         "    Old name: Ann Hopkins\r\n    Age: 30\r\n    Sex: Female\r\n    Head: 3\r\n    Body: 4\r\n"
                         f"  How: Last Names window\r\n  Generation: {generation}\r\n\r\n")


def test_a_rule_change_alone_is_logged_and_nothing_changed_is_not(folder):
    log = folder / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt"
    before = log.read_bytes()
    ln.give_last_names(folder, 1, {}, rule="random", own={key("Bob", 7, 8, 0): "village"}, processes=Processes(),
                       now=NOW)
    added = log.read_bytes()[len(before):].decode("utf-8")
    assert added.startswith("[2026-11-29 12:30:05] Last name rules changed 1\r\n  Family member: Bob\r\n"
                            "    Old own rule: Use the family's rule\r\n    New own rule: Random from ever-used names\r\n"
                            "    Age: 31\r\n    Sex: Male\r\n    Head: 7\r\n    Body: 8\r\n"
                            "  Old family rule: From the father\r\n  New family rule: 50:50\r\n"
                            "  How: Last Names window\r\n")
    now = log.read_bytes()
    ln.give_last_names(folder, 1, {}, rule="random", own={key("Bob", 7, 8, 0): "village"}, processes=Processes(),
                       now=NOW)
    assert log.read_bytes() == now, "the same rules again: nothing changed, nothing logged"


def test_no_log_is_started_by_the_last_names_window(folder):
    hist = folder / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History"
    (hist / "Family History 1.txt").unlink()
    ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins"}, processes=Processes(), now=NOW)
    assert list(hist.iterdir()) == []


def test_only_rules_need_no_backup_and_change_no_save(folder):
    before = (folder / "Virtual Families1.ldw").read_bytes()
    ln.give_last_names(folder, 1, {}, rule="random", own={key("Bob", 7, 8, 0): "village"}, processes=Processes(),
                       now=NOW)
    assert (folder / "Virtual Families1.ldw").read_bytes() == before and not sb.list_backups(folder)
    rec = ln.read(folder, 1)
    assert rec.rule == "random" and rec.own == {key("Bob", 7, 8, 0): "village"}
    ln.give_last_names(folder, 1, {}, own={key("Bob", 7, 8, 0): ""}, processes=Processes(), now=NOW)
    assert ln.read(folder, 1).own == {}, "Use the family's rule takes the line away"


def test_a_long_name_keeps_its_short_form_in_the_save_and_the_whole_name_in_the_names_file(folder):
    whole = "Bob Featherstonehaughs"
    ln.give_last_names(folder, 1, {key("Bob", 7, 8, 0): whole}, processes=Processes(), now=NOW)
    raw = vs.read_save(folder / "Virtual Families1.ldw", whole_names=False)
    assert raw.villagers[1].name.endswith("...") and len(vf1_text.encode(raw.villagers[1].name)) <= ln.ROOM
    assert vs.read_save(folder / "Virtual Families1.ldw").villagers[1].name == whole
    assert vf1_names.read_slot(folder, 1)[0].full == whole


def test_the_up_to_28_children_and_skin_tones_files_follow_and_are_re_matched(folder):
    save = (folder / "Virtual Families1.ldw").read_bytes()
    kids = gen.make_children_sidecar(save, 1, 0, 1, [gen.ExtraChild(5, 0, "alive", 21, 22, 40, "Gus")])
    side = folder / layout.older_place("", "Children")
    side.mkdir(parents=True, exist_ok=True)
    (side / "Virtual Families1.ldw.dat").write_bytes(kids)
    buf = bytearray(family_save())
    put_villager(buf, 5, "Gus", 0, 21, 22, 2)
    (folder / "Virtual Families1.ldw").write_bytes(bytes(buf))
    kids = gen.make_children_sidecar(bytes(buf), 1, 0, 1, [gen.ExtraChild(5, 0, "alive", 21, 22, 40, "Gus")])
    (side / "Virtual Families1.ldw.dat").write_bytes(kids)
    ln.give_last_names(folder, 1, {key("Gus", 21, 22, 0): "Gus Hopkins"}, processes=Processes(), now=NOW)
    after = (folder / "Virtual Families1.ldw").read_bytes()
    back = gen.read_children_sidecar((side / "Virtual Families1.ldw.dat").read_bytes())
    assert back.children[0].name == "Gus Hopkins" and (back.save_hash, back.save_size) == (gen.fnv1a64(after), len(after))


def test_a_time_skip_under_way_is_re_matched_to_the_named_save(folder):
    """Giving last names rewrites the save, so its Time Skip files (vf1fun time_skip.inc: bound to the save's hash and
    size) are re-matched to the new bytes: the skip under way goes on at the next load."""
    from test_copy_slot import time_skip_file
    skips = folder / "Virtual Families 1 Patcher Data" / "Time Skip"
    skips.mkdir(parents=True)
    save, older = (folder / "Virtual Families1.ldw").read_bytes(), (folder / "Virtual Families21.ldw").read_bytes()
    (skips / "Virtual Families1.ldw.dat").write_bytes(time_skip_file(save, 20, 6, True))
    (skips / "Virtual Families21.ldw.dat").write_bytes(time_skip_file(older, 8))
    ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins"}, processes=Processes(), now=NOW)
    after, older_after = (folder / "Virtual Families1.ldw").read_bytes(), (folder / "Virtual Families21.ldw").read_bytes()
    assert after != save
    assert (skips / "Virtual Families1.ldw.dat").read_bytes() == time_skip_file(after, 20, 6, True)
    assert (skips / "Virtual Families21.ldw.dat").read_bytes() == time_skip_file(older_after, 8)



def event_mail_file(save: bytes, mails: int = 2) -> bytes:
    """An Event Mail file vf1fun would read for ``save`` (event_mail.inc EvMailDecode: "VF1EMAIL", version 1, the
    file's size, the save's FNV-1a 64 at +16, the count at +28, the save's size at +32, 12 bytes an e-mail, the
    checksum of every byte before it)."""
    import struct
    out = bytearray(gen.EVENT_MAIL_HEAD + mails * gen.EVENT_MAIL_ENTRY + 8)
    out[:8] = gen.EVENT_MAIL_MAGIC
    struct.pack_into("<II", out, 8, 1, len(out))
    struct.pack_into("<Q", out, 16, gen.fnv1a64(save))
    struct.pack_into("<II", out, 28, mails, len(save))
    for k in range(mails):
        struct.pack_into("<iii", out, gen.EVENT_MAIL_HEAD + k * gen.EVENT_MAIL_ENTRY, 40 + k, k, 7)
    struct.pack_into("<Q", out, len(out) - 8, gen.fnv1a64(bytes(out[:-8])))
    assert gen.event_mail_key(bytes(out)) == (gen.fnv1a64(save), len(save))
    return bytes(out)


def test_the_picked_e_mails_are_re_matched_to_the_named_save(folder):
    """Giving last names rewrites the save, so its Event Mail files (vf1fun event_mail.inc: bound to the save's hash
    and size) are re-matched to the new bytes: the picked e-mails still wait on the computer at the next load."""
    mail = folder / "Virtual Families 1 Patcher Data" / "Event Mail"
    mail.mkdir(parents=True)
    save, older = (folder / "Virtual Families1.ldw").read_bytes(), (folder / "Virtual Families21.ldw").read_bytes()
    (mail / "Virtual Families1.ldw.dat").write_bytes(event_mail_file(save))
    (mail / "Virtual Families21.ldw.dat").write_bytes(event_mail_file(older, 1))
    ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins"}, processes=Processes(), now=NOW)
    after, older_after = (folder / "Virtual Families1.ldw").read_bytes(), (folder / "Virtual Families21.ldw").read_bytes()
    assert after != save
    assert (mail / "Virtual Families1.ldw.dat").read_bytes() == event_mail_file(after)
    assert (mail / "Virtual Families21.ldw.dat").read_bytes() == event_mail_file(older_after, 1)


def test_refused_while_the_game_runs(folder):
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    with pytest.raises(ln.LastNamesError, match="running"):
        ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins"}, processes=Processes(["x"]), now=NOW)
    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before


def test_a_rules_file_that_cannot_be_written_puts_every_file_back(folder, monkeypatch):
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    real = ln.write

    def refused(*args, **kwargs):
        raise PermissionError("read-only")
    monkeypatch.setattr(ln, "write", refused)
    with pytest.raises(ln.LastNamesError, match="put back"):
        ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins"}, own={key("Ann", 3, 4, 1): "list"},
                           processes=Processes(), now=NOW)
    monkeypatch.setattr(ln, "write", real)
    after = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file() and sb.BACKUPS_FOLDER not in p.parts}
    assert after == before, "the save, the older copy and the log are as they were"


def test_a_family_name_of_several_words_is_one_last_name(folder):
    data = bytearray((folder / "Virtual Families1.ldw").read_bytes())
    fam = payload_offset(vs.GS_FAMILY_NAME)
    data[fam:fam + 0x1C] = b"Van Dyke".ljust(0x1C, b"\0")
    (folder / "Virtual Families1.ldw").write_bytes(bytes(data))
    ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Van Dyke"}, processes=Processes(), now=NOW)
    assert "Van Dyke" in ln.read(folder, 1).used and "Dyke" not in ln.read(folder, 1).used


def test_only_the_living_can_be_renamed(folder):
    with pytest.raises(ln.LastNamesError, match="not a living member"):
        ln.give_last_names(folder, 1, {key("Eve", 3, 4, 1): "Eve Hopkins"}, processes=Processes(), now=NOW)


def test_nothing_to_do_is_said(folder):
    with pytest.raises(ln.NothingToDo):
        ln.plan(folder, 1, {key("Ann", 3, 4, 1): "Ann"})


def test_a_failure_part_way_puts_every_file_back(folder, monkeypatch):
    import vf1_rename_family as rf
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    real = rf._write_atomically
    calls = []

    def failing(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("disk full")
        real(path, data)
    monkeypatch.setattr(rf, "_write_atomically", failing)
    with pytest.raises(ln.LastNamesError, match="put back"):
        ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins"}, processes=Processes(), now=NOW)
    after = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file() and sb.BACKUPS_FOLDER not in p.parts}
    assert after == {p: b for p, b in before.items()}


# ---------------------------------------------------------------------------------------------- the companion's loader
def test_vf1fun_loads_it_after_up_to_28_children_and_before_the_log():
    cpp = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    start = cpp[cpp.index("extern \"C\" __declspec(dllexport) void __cdecl VF1Fun_Startup()"):]
    assert start.index("LoadKidsCompanion();") < start.index("LoadLastNamesCompanion();") < \
        start.index("LoadLogsCompanion();") < start.index("LoadReviveCompanion();") < start.index("LoadSkinCompanion();")
    assert 'SettingOn(L"LastNames", false)' in start
    family = (ROOT / "native" / "vf1fun" / "family.inc").read_text(encoding="utf-8")
    spawn = family[family.index("static const wchar_t *SpawnChild("):family.index("static const wchar_t *AdoptOutsideChild(")]
    assert spawn.index("AddOffspring(") < spawn.index("GiveLastName(slot, LAST_BORN, a, b);") < spawn.index("LogFamilyEvent(")
    adopt = family[family.index("static const wchar_t *AdoptOutsideChild("):]
    assert adopt.index("AddOffspring(") < adopt.index("GiveLastName(slot, LAST_ADOPTED);") < adopt.index("LogFamilyEvent(")
    wedding = family[family.index("static void SameGenderWedding("):]
    assert wedding.index("GiveLastName(candidate, LAST_SPOUSE);") < wedding.index("UpdateParents(FamilyTree, a, b);")


def test_the_manifest_row_installs_the_dll_and_names_its_dependencies():
    import json
    m = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in m["settings"] if s["id"] == "LastNames")
    assert row["label"] == "Family Members Have Last Names" and row["default"] is True and row["category"] == "main"
    assert row["files"] == [{"source": "vf1last.dll", "target": "Virtual Families 1 Patcher Files/vf1last.dll"}]
    assert "**Needs no other patch" in row["description"]


# ---------------------------------------------------------------------------------------------- the window
from test_tools_tab import NoProcesses, app, documents, save, text_of, tk_root  # noqa: E402,F401


def test_the_last_names_window_is_on_the_tools_tab_with_a_question_mark(app):
    tools = app.root.nametowidget(app.sections.tabs()[2])
    assert "Last Names..." in text_of(tools) and "last_names" in app.help_keys


def test_the_window_sets_the_rules_and_renames_after_asking(app, save, monkeypatch):
    import vf1_patcher_gui as gui
    from test_rename_family import options_bytes
    (save / "Virtual Families1.ldw").write_bytes(bytes(family_save()))
    (save / "Virtual Families0.ldw").write_bytes(options_bytes(["Hopkins", "", "", "", ""]))
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    monkeypatch.setattr(ln.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_last_names_dialog(app._save_folders()[1])
    assert dialog._vf1_rule_var.get() == "From the father", "no file yet: the default"
    rows = dialog._vf1_rows["rows"]
    assert [m.name for m, *_ in rows] == ["Ann", "Bob", "Cid", "Dee"], "everyone in the tree, by generation"
    texts = text_of(dialog)
    assert "Bob (31, generation 1)" in texts and "Dee (6, generation 2)" in texts
    dialog._vf1_rule_var.set("50:50")
    member, last_var, own_var, _known = rows[0]
    own_var.set("Random from the list")
    dialog._vf1_start()
    assert not asked and ln.read(save, 1).rule == "random" and ln.read(save, 1).own == {member.key: "list"}
    assert dialog._vf1_rule_var.get() == "50:50", "read back after the save"
    member, last_var, own_var, _known = dialog._vf1_rows["rows"][0]       # the rows are made again
    assert own_var.get() == "Random from the list"
    last_var.set("Hopkins")
    assert dialog._vf1_problem_var.get() == "" and str(dialog._vf1_save_button.cget("state")) == "normal"
    dialog._vf1_start()
    assert len(asked) == 1 and "Ann -> Ann Hopkins" in asked[0][1]
    assert vs.read_save(save / "Virtual Families1.ldw").villagers[0].name == "Ann Hopkins"
    assert ln.read(save, 1).own == {("Ann Hopkins", 3, 4, 1): "list"}
    assert app.shown[-1][0] == "showinfo" and "Backup:" in app.shown[-1][1][1]
    assert [m.name for m, *_ in dialog._vf1_rows["rows"]][0] == "Ann Hopkins", "the window shows the new name"
    dialog._vf1_rows["rows"][0][1].set("X" * 1300)
    assert "too long" in dialog._vf1_problem_var.get() and str(dialog._vf1_save_button.cget("state")) == "disabled"
    dialog.destroy()


def test_the_window_never_shows_the_earlier_familys_file_while_the_fresh_one_waits(app, save, tmp_path):
    """vf1last.dll noted a fresh file it could not make: the window shows nothing of the earlier family's file (its
    rule From the mother, its own rules) and says why in plain words."""
    from test_rename_family import options_bytes
    (save / "Virtual Families1.ldw").write_bytes(bytes(family_save()))
    (save / "Virtual Families0.ldw").write_bytes(options_bytes(["Hopkins", "", "", "", ""]))
    old = ln.record_path(save, 1)
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    fresh = layout.older_place(save, ln.FOLDER, "Virtual Families1.ldw.new-family.dat")
    try:
        ln.remember_dll_folders([noted(tmp_path, fresh)])
        dialog = app._show_last_names_dialog(app._save_folders()[1])
        assert dialog._vf1_rule_var.get() == "From the father", "the new family's (none yet), never the earlier one's"
        assert "kept aside" in dialog._vf1_waiting_var.get() and any("kept aside" in s for s in text_of(dialog))
        dialog.destroy()
    finally:
        ln.remember_dll_folders([])
    assert old.read_bytes() == b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n"

def test_a_rename_carries_the_original_looks_and_gender_presentation_files(folder):
    """vf1origlook / vf1gender key each person by villager slot and stored name, the file by the founder's name: a
    rename keeps both (Codex, #145)."""
    data = folder / "Virtual Families 1 Patcher" / "Save 1" / "Data"
    files = {}
    for kind, magic, rows in (("Original Looks", "VFP ORIGINAL LOOKS 1", ["P 0 416E6E 1 3 4", "P 1 426F62 0 7 8",
                                                                          "P -1 416E6E 1 9 9"]),
                              ("Gender Presentation", "VFP GENDER PRESENTATION 1", ["P 0 416E6E 1 0"])):
        p = data / kind / f"{kind} - Save 1.dat"
        p.parent.mkdir(parents=True)
        p.write_bytes(("\r\n".join([magic, "Game: VF1", "Founder: 416E6E", *rows]) + "\r\n").encode("ascii"))
        files[kind] = p
    ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins"}, processes=Processes(), now=NOW)
    new = "Ann Hopkins".encode("ascii").hex().upper()
    assert files["Original Looks"].read_bytes().decode("ascii") == (
        f"VFP ORIGINAL LOOKS 1\r\nGame: VF1\r\nFounder: {new}\r\nP 0 {new} 1 3 4\r\nP 1 426F62 0 7 8\r\n"
        "P -1 416E6E 1 9 9\r\n"), "her entry and the founder key follow her; Bob and a dead namesake stay"
    assert files["Gender Presentation"].read_bytes().decode("ascii") == (
        f"VFP GENDER PRESENTATION 1\r\nGame: VF1\r\nFounder: {new}\r\nP 0 {new} 1 0\r\n")


def test_the_window_says_so_and_changes_nothing_while_the_note_cannot_be_read(app, save, tmp_path, monkeypatch):
    """Codex on #331 ("Refuse family-file lookups when the note is unreadable"): the note beside vf1last.dll is held by
    another program. The window shows why in an error box, shows nothing of the earlier family's file, and Save
    changes nothing."""
    from test_rename_family import options_bytes
    (save / "Virtual Families1.ldw").write_bytes(bytes(family_save()))
    (save / "Virtual Families0.ldw").write_bytes(options_bytes(["Hopkins", "", "", "", ""]))
    old = ln.record_path(save, 1)
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    fresh = layout.older_place(save, ln.FOLDER, "Virtual Families1.ldw.new-family.dat")
    real = Path.read_bytes

    def locked(self):
        if self.name == ln.NOTE:
            raise PermissionError(13, "The process cannot access the file because it is being used by another "
                                      "process", str(self))
        return real(self)
    try:
        ln.remember_dll_folders([noted(tmp_path, fresh)])
        monkeypatch.setattr(Path, "read_bytes", locked)
        dialog = app._show_last_names_dialog(app._save_folders()[1])
        errors = [args for kind, args in app.shown if kind == "showerror"]
        assert errors and ln.NOTE in errors[-1][1] and "try again" in errors[-1][1]
        assert dialog._vf1_rule_var.get() != "From the mother", "never the earlier family's rule"
        dialog._vf1_start()
        dialog.destroy()
    finally:
        monkeypatch.undo()
        ln.remember_dll_folders([])
    assert old.read_bytes() == b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n"