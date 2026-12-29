"""Repair Saves & Logs: "Renamed" records for family members renamed with none written, recovered from the save's older
copies and its backups (patcher/vf1_retro_renames.py; the Virtual Villagers patcher's src/vv_log_retro_records.py
plan_renames). Only a rename the copies prove is added, once, marked as recorded afterwards; never a guess.

Every save, log and folder here is synthetic, built in tmp_path; no real save, game or process is touched.
"""
from __future__ import annotations

import struct
from datetime import datetime
from pathlib import Path

import pytest

import vf1_genealogy as gen
import vf1_log_tools as lt
import vf1_names
import vf1_retro_renames as retro
import vf1_save_backup as sb
import vf1_save_layout
from test_vf1_save import build_save, family_record, peep, villager_record

NOW = datetime(2026, 12, 8, 12, 0, 0)
DAY = 24 * 60 * 60


class Processes:
    def find(self, exe_name):
        return []


def save(names: dict[int, str], ages: dict[int, int] | None = None, earlier: int = 0,
         people: dict[int, dict] | None = None) -> bytes:
    """Ann (slot 0) and Bob (slot 1), and a third (slot 2) when named, by the names given (`people`: other looks);
    saved `earlier` seconds before the save now (the header's clock)."""
    ages = ages or {}
    base = {0: dict(sex=1, head=43, body=3), 1: dict(sex=0, head=12, body=19), 2: dict(sex=1, head=13, body=14)}
    base.update(people or {})
    villagers = {slot: villager_record(name=name, age=ages.get(slot, 600 + slot), **base[slot])
                 for slot, name in names.items()}
    a, b = names[0], names[1]
    data = bytearray(build_save(villagers, [family_record(peep(a, sex=1, head=43, body=3, slot=0, index=-1),
                                                          peep(b, sex=0, head=12, body=19, slot=1), [])]))
    epoch = struct.unpack_from("<q", data, 8)[0]
    struct.pack_into("<q", data, 8, epoch - earlier)
    return bytes(data)


def make_folder(root: Path, now: bytes) -> Path:
    folder = root / "Documents" / "LDW" / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    (folder / "Virtual Families1.ldw").write_bytes(now)
    return folder


def backup(folder: Path, name: str, data: bytes, number: int = 1) -> Path:
    where = folder / sb.BACKUPS_FOLDER / name
    where.mkdir(parents=True, exist_ok=True)
    path = where / f"Virtual Families{number}.ldw"
    path.write_bytes(data)
    return path


def log_path(folder: Path) -> Path:
    path = gen.slot_root(folder, 1) / "Logs" / "Family History" / "Family History 1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_log(folder: Path, records: str = "") -> Path:
    path = log_path(folder)
    path.write_bytes(("Family: Testfamily (Save 1)\r\n" + records).encode("utf-8"))
    return path


def fix_of(folder: Path):
    return next((r for r in lt.check(folder, 1).repairs if r.id == lt.RENAMED_ID), None)


def row(folder: Path):
    return next(r for r in lt.check(folder, 1).rows if r.id == lt.RENAMED_ID)


@pytest.fixture
def renamed(tmp_path):
    """Ann is "Ann Smith" now; a backup from a day before holds her as "Ann"; Bob is Bob in both."""
    folder = make_folder(tmp_path, save({0: "Ann Smith", 1: "Bob"}))
    backup(folder, "Backup 2026-12-01 10-00-00 (before last names)", save({0: "Ann", 1: "Bob"}, earlier=DAY))
    return folder


def test_a_rename_a_backup_proves_gets_one_record_marked_recorded_afterwards(renamed):
    log = write_log(renamed)
    fix = fix_of(renamed)
    assert fix is not None and fix.addition and fix.default and fix.found == 1
    assert row(renamed).text == ("Add renamed records for family members renamed between two saves with none written: "
                                 "1 decided")
    assert "1 rename(s) the save's older copies and backups prove have no record: Ann -> Ann Smith." in \
        lt.check(renamed, 1).text
    kept = {p: p.read_bytes() for p in (renamed / sb.BACKUPS_FOLDER).rglob("*.ldw")}
    save_now = (renamed / "Virtual Families1.ldw").read_bytes()
    before = log.read_bytes()
    lt.repair(renamed, 1, {lt.RENAMED_ID}, processes=Processes(), now=NOW)
    added = log.read_bytes()[len(before):].decode("utf-8")
    assert added.startswith(
        "[backfilled, no date] Renamed 1\r\n"
        "  Old name: Ann\r\n  New name: Ann Smith\r\n  Age: (unknown)\r\n  Sex: Female\r\n  Head: 43\r\n"
        "  Body: 3\r\n  Generation: 1\r\n"
        "  Note: Recorded afterwards (Ann in Backups\\Backup 2026-12-01 10-00-00 (before last names)\\Virtual "
        "Families1.ldw, saved ")
    assert ("aged 30; Ann Smith in Virtual Families1.ldw, saved " in added
            and ", aged 30: the same sex, head, body, voice and parents' looks; when the name changed is not known, "
                "so the age is unknown)\r\n\r\n[2026-12-08 12:00:00] Repaired 1\r\n" in added)
    assert log.read_bytes().startswith(before), "nothing already written is changed"
    assert (renamed / "Virtual Families1.ldw").read_bytes() == save_now, "the save is only read"
    assert all(p.read_bytes() == data for p, data in kept.items()), "a backup is only read"
    assert fix_of(renamed) is None, "running it again adds nothing"
    assert row(renamed).note == "every rename the save's older copies and backups prove has a record."


def test_the_games_own_older_copy_proves_it_too(tmp_path):
    folder = make_folder(tmp_path, save({0: "Ann Smith", 1: "Bob"}))
    (folder / "Virtual Families21.ldw").write_bytes(save({0: "Ann", 1: "Bob"}, earlier=600))
    write_log(folder)
    fix = fix_of(folder)
    assert fix.found == 1 and fix.lines[0].startswith("Ann -> Ann Smith (Female, head 43, body 3): Virtual "
                                                      "Families21.ldw (")


def test_a_chain_of_renames_gives_each_change_once_oldest_first(tmp_path):
    folder = make_folder(tmp_path, save({0: "Ann Rua", 1: "Bob"}))
    backup(folder, "Backup 2026-12-01 10-00-00", save({0: "Ann", 1: "Bob"}, earlier=2 * DAY))
    backup(folder, "Backup 2026-12-02 10-00-00", save({0: "Ann Moana", 1: "Bob"}, earlier=DAY))
    log = write_log(folder)
    assert [line.split(" (")[0] for line in fix_of(folder).lines] == ["Ann -> Ann Moana", "Ann Moana -> Ann Rua"]
    lt.repair(folder, 1, {lt.RENAMED_ID}, processes=Processes(), now=NOW)
    text = log.read_bytes().decode("utf-8")
    assert "Renamed 1\r\n  Old name: Ann\r\n  New name: Ann Moana\r\n" in text
    assert "Renamed 2\r\n  Old name: Ann Moana\r\n  New name: Ann Rua\r\n" in text
    assert fix_of(folder) is None


@pytest.mark.parametrize("record", [
    "[2026-12-01 11:00:00] Renamed 1\r\n  Old name: Ann\r\n  New name: Ann Smith\r\n  Age: 30\r\n\r\n",
    ("[2026-12-01 11:00:00] Last names given 1\r\n  Family member: Ann Smith\r\n    Old name: Ann\r\n"
     "    Sex: Female\r\n    Head: 43\r\n    Body: 3\r\n  How: Last Names window\r\n\r\n"),
    ("[2026-12-01 11:00:00] Repaired 1\r\n  Repair: Give last names to everyone in the family tree\r\n"
     "    Changed: Ann -> Ann Smith (the family's name)\r\n  How: Repair Saves & Logs\r\n\r\n"),
])
def test_a_rename_already_in_the_log_is_never_added_again(renamed, record):
    write_log(renamed, record)
    assert fix_of(renamed) is None


def test_the_last_names_a_repair_just_gave_count_as_written(renamed):
    write_log(renamed)
    assert lt.RENAMED_ID not in [r.id for r in lt.check(renamed, 1, {("Ann", "Ann Smith")}).repairs]
    given = lt.Repair("tree_last_names", "Give last names", ["Ann -> Ann Smith (the family's name)"])
    assert lt._given([given]) == {("Ann", "Ann Smith")}


THEN = dict(names={0: "Ann", 1: "Bob"}, earlier=DAY)
NEVER = {
    # Two who could be her now: the same sex, head, body, voice and parents' looks.
    "two now": (dict(names={0: "Ann Smith", 1: "Bob", 2: "Eve"}, people={2: dict(sex=1, head=43, body=3)}), THEN),
    # Two who could be her then.
    "two then": (dict(names={0: "Ann Smith", 1: "Bob"}),
                 dict(names={0: "Ann", 1: "Bob", 2: "Eve"}, earlier=DAY, people={2: dict(sex=1, head=43, body=3)})),
    # Another head: someone else, never a rename.
    "other looks": (dict(names={0: "Ann Smith", 1: "Bob"}),
                    dict(names={0: "Ann", 1: "Bob"}, earlier=DAY, people={0: dict(sex=1, head=7, body=3)})),
    # Younger now than then: never her.
    "younger": (dict(names={0: "Ann Smith", 1: "Bob"}, ages={0: 100}), THEN),
    # Nobody of the copy is in the save now under the same name: not the same family.
    "another family": (dict(names={0: "Ann Smith", 1: "Bob Smith"}), THEN),
    # Saved after the save now: another branch (a backup put back), never a rename.
    "saved later": (dict(names={0: "Ann Smith", 1: "Bob"}), dict(names={0: "Ann", 1: "Bob"}, earlier=-DAY)),
    # The old name is someone's now: they are another person.
    "old name taken": (dict(names={0: "Ann Smith", 1: "Bob", 2: "Ann"}), THEN),
}


@pytest.mark.parametrize("label", sorted(NEVER))
def test_never_a_guess(tmp_path, label):
    now, then = NEVER[label]
    folder = make_folder(tmp_path, save(**now))
    backup(folder, "Backup 2026-12-01 10-00-00", save(**then))
    write_log(folder)
    assert fix_of(folder) is None


def test_an_old_name_a_later_record_names_is_someone_elses(renamed):
    """After the save now was made the log still names an "Ann": that is another person, so the rename is left."""
    write_log(renamed, "[2099-01-01 10:00:00] Arrived 1\r\n  Name: Ann\r\n  Age at arrival: 3\r\n  Sex: Female\r\n"
                       "  Head: 5\r\n  Body: 6\r\n  How: Adopted (Adopt Outside Child)\r\n  Generation: 1\r\n\r\n")
    assert fix_of(renamed) is None


def test_a_short_form_with_no_whole_name_is_never_compared(tmp_path):
    folder = make_folder(tmp_path, save({0: "Annabelle Smi...", 1: "Bob"}))
    backup(folder, "Backup 2026-12-01 10-00-00", save({0: "Annabelle", 1: "Bob"}, earlier=DAY))
    write_log(folder)
    assert fix_of(folder) is None


@pytest.mark.parametrize("save_too", (False, True))
def test_a_backups_names_file_in_its_long_paths_folder_is_read(tmp_path, save_too):
    """A deep backup keeps a long file under a short name in its Long Paths folder: its Names file is found there, so
    a short form in its save is still the whole name (whether or not its save went there as well)."""
    whole, short = "Annabelle Longlastname", "Annabelle Longl..."
    folder = make_folder(tmp_path, save({0: "Ann Smith", 1: "Bob"}))
    path = backup(folder, "Backup 2026-12-01 10-00-00", save({0: short, 1: "Bob"}, earlier=DAY))
    write_log(folder)
    assert fix_of(folder) is None, "a short form with no whole name is never compared"
    long = path.parent / sb.LONG_PATHS
    long.mkdir()
    names = vf1_save_layout.older_place("", vf1_names.FOLDER, vf1_names.file_name(1))
    (long / "1 names.txt").write_bytes(vf1_names.render([vf1_names.Entry(short, vf1_names.MEMBER_ROOM, whole)]))
    index = f"1 names.txt\t{names}\r\n"
    if save_too:
        path.rename(long / "2 save.ldw")
        index += f"2 save.ldw\t{path.name}\r\n"
    (long / sb.LONG_PATHS_INDEX).write_text(index, encoding="utf-8", newline="")
    assert [(c.before.name, c.after.name) for c in retro.find(folder, 1, [])[0]] == [(whole, "Ann Smith")]
    assert fix_of(folder) is not None


def test_no_log_means_no_records(renamed):
    result = lt.check(renamed, 1)
    assert lt.RENAMED_ID not in [r.id for r in result.repairs]
    assert row(renamed).note == "there is no Family History log to add them to."


def test_with_last_names_given_in_the_same_repair(tmp_path):
    """The Renamed records are planned before the last names (the names as they were), and the last names the repair
    gives are never taken for a rename with no record: their "Repaired" record says them."""
    from test_tree_last_names import HISTORY, two_generations
    folder = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    now = two_generations()
    (folder / "Virtual Families1.ldw").write_bytes(now)
    then = bytearray(now.replace(b"Kit Lyons", b"Kit\0\0\0\0\0\0"))
    struct.pack_into("<q", then, 8, struct.unpack_from("<q", then, 8)[0] - DAY)
    backup(folder, "Backup 2026-12-01 10-00-00", bytes(then))
    log = log_path(folder)
    log.write_bytes(HISTORY.encode("utf-8"))
    assert [c.split(" (")[0] for c in fix_of(folder).lines] == ["Kit -> Kit Lyons"]
    done = lt.repair(folder, 1, {lt.RENAMED_ID, "tree_last_names"}, processes=Processes(), now=NOW)
    assert [r.id for r in done.done] == [lt.RENAMED_ID, "tree_last_names"]
    text = log.read_bytes().decode("utf-8")
    assert "  Old name: Kit\r\n  New name: Kit Lyons\r\n" in text and "    Changed: Cid -> Cid " in text
    assert fix_of(folder) is None
    # The game saves again: the backup made before the repair is older than the save now, and holds the names before
    # the last names; the "Repaired" record says each one, so none is a rename with no record.
    later = bytearray((folder / "Virtual Families1.ldw").read_bytes())
    struct.pack_into("<q", later, 8, struct.unpack_from("<q", later, 8)[0] + DAY)
    (folder / "Virtual Families1.ldw").write_bytes(bytes(later))
    assert fix_of(folder) is None


def test_the_records_follow_the_other_additions_in_one_repair(renamed):
    log = write_log(renamed)
    folder = renamed
    done = lt.repair(folder, 1, {lt.RENAMED_ID, lt.REVIVE_ID, lt.MISSING_DEATHS_ID}, processes=Processes(), now=NOW)
    assert [r.id for r in done.done] == [lt.RENAMED_ID]
    assert log.read_bytes().decode("utf-8").count("] Renamed ") == 1
