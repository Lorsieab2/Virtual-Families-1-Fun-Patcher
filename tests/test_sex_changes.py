"""One family member across a sex change (patcher/vf1_sex_changes.py, the Virtual Villagers patcher's
src/vv_sex_changes.py): the slot's Sex Changes file (vf1gender.dll) and the Family History log's "Appearance changed"
Old sex / New sex lines name the people whose sex changed, and the Family Tree Maker's readers (vf1_genealogy,
vf1_family_history) take each of them for the same person whichever sex a record shows. Records written before the
change keep the old sex; nothing here writes."""
from __future__ import annotations

import vf1_family_history as fh
import vf1_genealogy as gen
import vf1_save
import vf1_sex_changes as sexes
from test_family_tree import by_name, snapshot
from test_family_tree_memory import ANN, DAN, HISTORY, history_folder, p_ann, rec
from test_vf1_save import build_save, family_record, peep, villager_record


def sex_changes_file(folder, slot=1, text=b"M\tF\tCal\r\n"):
    path = sexes.path(folder, slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text)
    return path


def test_the_file_is_where_vf1gender_writes_it_and_reads_as_vv_reads_it(tmp_path):
    assert sexes.path(tmp_path, 3) == (tmp_path / "Virtual Families 1 Patcher" / "Save 3" / "Data" / "Sex Changes"
                                       / "Sex Changes - Save 3.txt")
    cpp = (gen.Path(__file__).resolve().parents[1] / "native" / "vf1gender" / "vf1gender.cpp").read_text(encoding="utf-8")
    assert 'DataPath(gStore.slot, "Sex Changes", ".txt", path, sizeof(path))' in cpp
    assert "t.C(from ? 'F' : 'M').C('\\t').C(to ? 'F' : 'M').C('\\t').Bytes(name.b, name.n).S(\"\\r\\n\");" in cpp
    sex_changes_file(tmp_path, 1, b"M\tF\tCal\r\nF\tM\tAnn\r\nbroken line\r\nM\tM\tSame\r\nMale\tF\tLong\r\nF\tM\t\r\n")
    assert sexes.read(tmp_path, 1) == [sexes.SexChange("M", "F", "Cal"), sexes.SexChange("F", "M", "Ann")]
    assert sexes.read(tmp_path, 2) == []                               # no file: no changes
    assert sexes.changed_names(tmp_path, 1, extra=("Kim", "")) == {"Cal", "Ann", "Kim"}
    assert sexes.changed_names(None, None) == set()
    # a name in the save's own text: UTF-8 when it is (a Unicode setting), else the game's single bytes
    assert sexes.parse("F\tM\tZoë\r\n".encode("utf-8"))[0].name == "Zoë"


def test_the_one_rule():
    same = sexes.same_villager_sex
    assert same("Cal", "Male", "Male") and same("Cal", "Male", "M") and same("Cal", 0, "Male")
    assert same("Cal", None, "Female") and same("Cal", "", "Female")   # a side that does not say agrees
    assert not same("Cal", "Male", "Female") and not same("Cal", 0, 1)
    assert same("Cal", "Male", "Female", {"Cal"}) and same("Cal", 0, 1, {"Cal"})
    assert same(("Old name", "Cal"), "Male", "Female", {"Cal"}) and not same(("A", "B"), "Male", "Female", {"Cal"})
    assert sexes.letter(True) is None and sexes.letter(2) is None and sexes.letter("female") == "F"


def test_the_logs_old_sex_and_new_sex_lines_and_gender_presentation_lines_are_read():
    text = "".join([
        rec("2026-12-01 10:00:00", "Appearance changed 1", "  Name: Cal", "  Old head: 4", "  Old body: 4",
            "  New head: 4", "  New body: 4", "  Old sex: Male", "  New sex: Female", "  How: Change sex",
            "  Generation: 1"),
        rec("2026-12-01 10:05:00", "Appearance changed 2", "  Name: Ann", "  Old head: 1", "  Old body: 1",
            "  New head: 1", "  New body: 1", "  Old sex: Female", "  New sex: Female",
            "  Old gender presentation: Own look", "  New gender presentation: Other sex's look",
            "  How: Gender presentation on", "  Generation: 1"),
    ])
    h = fh.parse(text)
    assert h.sex_changed == {"Cal"}                                     # Ann's sex did not change
    assert h.presentations == [("Ann", "Own look", "Other sex's look", 1)]
    assert sexes.history_names(h.entries) == {"Cal"}
    assert sexes.is_sex_line("  Old sex: Male") and not sexes.is_sex_line("  Sex: Male")


def _twins_family(tmp_path):
    """HISTORY's family, where Cal (born a boy: the Birth record says "Sex: Male") is a woman now: Change sex wrote
    the current generation's own entry and the villager record."""
    kids = [peep("Cal", sex=1, head=4, body=4, slot=2), peep("Cia", sex=1, head=6, body=6, slot=-1),
            peep("Kim", sex=1, head=7, body=7, slot=5), peep("Lou", head=8, body=8, slot=6)]
    (tmp_path / "Virtual Families1.ldw").write_bytes(build_save(
        {0: villager_record(**ANN), 3: villager_record(**DAN),
         2: villager_record(name="Cal", sex=1, age=100, head=4, body=4, p1="Joey", p2="Ann"),
         5: villager_record(name="Kim", sex=1, age=60, head=7, body=7),
         6: villager_record(name="Lou", sex=0, age=80, head=8, body=8)},
        [family_record(p_ann(), peep("Dan", head=3, body=3, slot=3), kids)]))


def test_without_a_record_of_the_change_the_birth_record_finds_nobody(tmp_path):
    history_folder(tmp_path)
    _twins_family(tmp_path)
    v = gen.load_village(tmp_path, gen.GAME, 1)
    cal, cia = by_name(v, "Cal"), by_name(v, "Cia")
    assert cal.sex == "Female" and cal.litter is None and cia.litter is not None


def test_the_sex_changes_file_keeps_a_twin_whose_sex_changed_the_same_person(tmp_path):
    history_folder(tmp_path)
    _twins_family(tmp_path)
    sex_changes_file(tmp_path)
    before = snapshot(tmp_path)
    v = gen.load_village(tmp_path, gen.GAME, 1)
    assert snapshot(tmp_path) == before                                 # only read
    cal, cia, bob = by_name(v, "Cal"), by_name(v, "Cia"), by_name(v, "Bob")
    assert cal.sex == "Female"                                          # the sex the save keeps now
    assert cal.litter is not None and cal.litter == cia.litter and cal.father == bob.id
    assert fh.SOURCE in cal.sources


def test_the_logs_own_change_record_is_enough(tmp_path):
    history_folder(tmp_path, HISTORY + rec(
        "2026-10-21 09:00:00", "Appearance changed 1", "  Name: Cal", "  Old head: 4", "  Old body: 4", "  New head: 4",
        "  New body: 4", "  Old sex: Male", "  New sex: Female", "  How: Change sex", "  Generation: 1"))
    _twins_family(tmp_path)
    v = gen.load_village(tmp_path, gen.GAME, 1)
    assert by_name(v, "Cal").litter == by_name(v, "Cia").litter is not None


def test_a_dead_members_own_record_is_found_across_a_sex_change(tmp_path):
    """The Family Tree keeps the old sex (an earlier generation's entry); the villager record the new one."""
    data = build_save({4: villager_record(name="Max", sex=1, age=900, head=9, body=9, health=0, cause=3)},
                      [family_record(p_ann(), peep("Dan", head=3, body=3, slot=3),
                                     [peep("Max", sex=0, head=9, body=9, slot=-1)])])
    save = vf1_save.parse_save(data)
    entry = save.family_records[0].children[0]
    assert gen._dead_record(save, entry) is None                        # another sex: not them, without the rule
    dead = gen._dead_record(save, entry, {"Max"})
    assert dead is not None and dead.slot == 4
    assert gen._dead_record(save, entry, {"Someone else"}) is None
