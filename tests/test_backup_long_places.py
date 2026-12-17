"""A backup's Long Paths folder (patcher/vf1_save_backup.py LONG_PATHS, backup_contents, long_places).

Ported from the Virtual Villagers Fun Patcher (src/vv_save_backup.py copy_save_folder, backup_contents and long_places;
its tests/test_long_paths.py DeepSlotSaves): a file whose place in a backup would run past 259 characters is kept
under "<n> <its name, at most 40 letters>" in the backup's "Long Paths (Fun Patcher)" folder, its own place named in
that folder's "Long Paths Index.txt". Every reader of a backup finds it there: the list, Restore Saves (and a failed
restore's roll-back), the backup's game speed and details, Delete Player Slot and Repair's renames.

Every test runs on Copy Player Slot's save folder fixture, moved deep, as on a machine without long paths turned on
(test_save_long_paths.no_long_paths). No real save, game, process or Recycle Bin is touched.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

import pytest

import vf1_save_layout as layout
import vf1_backup_details as details
import vf1_copy_slot as cs
import vf1_delete_slot as ds
import vf1_game_speed as gs
import vf1_long_paths as lp
import vf1_move_slot as ms
import vf1_rename_family as rf
import vf1_retro_renames as rr
import vf1_save_backup as sb
from test_copy_slot import NOW, Processes, save  # noqa: F401 -- the shared save folder fixture
from test_save_long_paths import L, no_long_paths, tree

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ form is Windows'")
LATER = datetime(2026, 10, 31, 15, 0, 0)
LOG1 = Path(rf.LOGS_ROOT, "Save 1", "Logs", "Family History", "Family History 1.txt")
LOG2 = Path(rf.LOGS_ROOT, "Save 2", "Logs", "Family History", "Family History 1.txt")
BACKUP_DIR = len("\\Backups\\Backup 2026-10-31 14-05-09\\")


def at_depth(folder: Path, tmp_path: Path, length: int) -> Path:
    """The save folder moved so that its own path is ``length`` characters long."""
    base = tmp_path / "m"
    pad = length - len(str(base)) - len("\\\\LDW\\") - len(folder.name)
    if not 1 <= pad <= 200:
        pytest.skip(f"the temporary folder is {len(str(base))} characters deep")
    target = base / ("p" * pad) / "LDW" / folder.name
    os.makedirs(L(target.parent))
    os.rename(L(folder), L(target))
    assert len(str(target)) == length
    return target


@pytest.fixture
def medium(save, tmp_path):
    """150 characters deep: the slot saves fit at their own places in a backup, the logs and tree files do not -- and
    each of those fits in the Long Paths folder."""
    return at_depth(save, tmp_path, 150)


@pytest.fixture
def deep_saves(save, tmp_path):
    """210 characters deep: the slot saves themselves are too long at their places in a backup (the Virtual
    Villagers patcher's DeepSlotSaves); the save folder is still not."""
    return at_depth(save, tmp_path, 210)


def own(folder: Path) -> dict[str, bytes]:
    return {k: v for k, v in tree(folder).items() if not k.startswith("Backups/")}


def held(backup: Path) -> dict[str, bytes]:
    """A backup's files at their own places (backup_contents), as tree() names them."""
    return {relative.as_posix(): L(path).read_bytes() for relative, path in sb.backup_contents(backup).items()}


# ------------------------------------------------------------------ the backup


@windows_only
def test_a_long_file_is_kept_under_a_short_name_with_the_index(medium, monkeypatch):
    no_long_paths(monkeypatch)
    before = own(medium)
    result = sb.back_up_save_folder(medium, processes=Processes(), now=NOW)
    backup = result.backup_folder
    # Measured where the backup is made, under its "... (in progress)" name (longer than the name it ends with, so
    # every file fits at its final place too).
    staging = backup.with_name(backup.name + sb.IN_PROGRESS)
    long_ones = {Path(k) for k in before if lp.too_long(staging / k)}
    assert Path(LOG1) in long_ones and Path(LOG2) in long_ones and Path("Virtual Families1.ldw") not in long_ones
    # Every file, byte for byte, at its own place for the list and the restore (the slot saves paused, as always).
    assert result.file_count == len(before) and set(held(backup)) == set(before)
    assert all(held(backup)[k] == v for k, v in before.items() if k not in ("Virtual Families1.ldw",)
               and "Children" not in k)
    # The long ones in the Long Paths folder under "<n> <name>", the index naming each one's place; nothing in the
    # backup runs past 259 characters.
    places = sb.long_places(backup)
    assert set(places) == long_ones
    for relative, stored in places.items():
        assert stored.parent == backup / sb.LONG_PATHS
        assert stored.name == sb._long_path_name(int(stored.name.split(" ", 1)[0]), relative.name)
        assert not L(backup / relative).exists()
    index = L(backup / sb.LONG_PATHS / sb.LONG_PATHS_INDEX).read_bytes().decode("utf-8")
    assert index.endswith("\r\n") and sorted(index.splitlines()) == sorted(
        f"{stored.name}\t{relative}" for relative, stored in places.items())
    assert not any(lp.too_long(p) for p in lp.rglob(backup, "*"))
    # The list counts every file once, at its own place.
    [info] = sb.list_backups(medium)
    assert (info.file_count, info.slots) == (len(before), [1, 2])
    assert info.size == sum(len(v) for v in held(backup).values())


def test_the_short_name_drops_the_games_name_and_keeps_40_letters():
    assert sb._long_path_name(3, "Virtual Families 1 Family Tree - Save 1.tree") == "3 Family Tree - Save 1.tree"
    assert sb._long_path_name(1, "Virtual Families1.ldw") == "1 Virtual Families1.ldw"
    assert sb._long_path_name(12, "Virtual Families - x " + "y" * 60) == "12 x " + "y" * 38
    assert sb._long_path_name(2, "a" * 39 + " .txt") == "2 " + "a" * 39


@windows_only
def test_restore_puts_each_long_file_back_at_its_own_place(medium, monkeypatch):
    no_long_paths(monkeypatch)
    before = own(medium)
    backup = sb.back_up_save_folder(medium, processes=Processes(), now=NOW).backup_folder
    L(medium / LOG1).write_bytes(b"changed since")
    L(medium / LOG2).unlink()
    # One slot: only Save 1's long log comes back.
    plan = sb.plan_restore(medium, backup, slot=1)
    assert LOG1 in plan.replace and LOG2 not in plan.add and plan.sources[LOG1].parent.name == sb.LONG_PATHS
    sb.restore_backup(medium, backup, slot=1, processes=Processes(), now=LATER)
    assert L(medium / LOG1).read_bytes().startswith(before[LOG1.as_posix()])      # with its "Backup restored" note
    assert not L(medium / LOG2).exists()
    # The whole folder: Save 2's long log is put back at its own place too.
    result = sb.restore_backup(medium, backup, processes=Processes(), now=datetime(2026, 10, 31, 16, 0, 0))
    assert LOG2 in result.plan.add
    assert L(medium / LOG2).read_bytes().startswith(before[LOG2.as_posix()])     # and its "Backup restored" note
    assert not L(medium / sb.LONG_PATHS).exists()                   # never restored as a folder of its own
    # The safety backup made before it keeps the long files the same way.
    safety = result.before_restore.backup_folder
    assert LOG1 in sb.long_places(safety) and LOG2.as_posix() not in held(safety)


@windows_only
def test_a_failed_restore_puts_long_files_back_from_the_safety_backup(medium, monkeypatch):
    no_long_paths(monkeypatch)
    backup = sb.back_up_save_folder(medium, processes=Processes(), now=NOW).backup_folder
    L(medium / LOG1).write_bytes(b"changed since")
    L(medium / LOG2).write_bytes(b"changed too")
    real = sb._place
    calls = []

    def failing(source, target):
        calls.append(target)
        if len(calls) == 2:
            raise OSError("the disk is full")
        real(source, target)

    monkeypatch.setattr(sb, "_place", failing)
    with pytest.raises(sb.BackupError) as raised:
        sb.restore_backup(medium, backup, processes=Processes(), now=LATER)
    assert "Every file was put back as it was" in str(raised.value)
    assert L(medium / LOG1).read_bytes() == b"changed since" and L(medium / LOG2).read_bytes() == b"changed too"


# ------------------------------------------------------------------ the slot saves in the Long Paths folder


@windows_only
def test_a_long_slot_save_is_paused_and_read_where_it_is(deep_saves, monkeypatch):
    no_long_paths(monkeypatch)
    folder = deep_saves
    live = L(folder / "Virtual Families1.ldw").read_bytes()
    result = sb.back_up_save_folder(folder, processes=Processes(), now=NOW)
    backup = result.backup_folder
    places = sb.long_places(backup)
    stored = places[Path("Virtual Families1.ldw")]
    assert stored.parent.name == sb.LONG_PATHS and lp.too_long(backup / "Virtual Families1.ldw")
    # Paused where it is, its record that of the paused copy, its Children file re-matched where that is.
    copy = L(stored).read_bytes()
    assert sb.pause_save_bytes(copy) is None and result.paused_slots == ["Virtual Families1.ldw"]
    assert result.unpaused_bytes[Path("Virtual Families1.ldw")] == live
    record = next(c for c in result.files if c.relative == Path("Virtual Families1.ldw"))
    assert (record.size, record.sha256) == sb._hash_file(stored)
    assert "Virtual Families1.ldw.dat" in result.rematched_children
    kids = places[Path(layout.DATA, "Children", "Virtual Families1.ldw.dat")]
    import vf1_genealogy as gen
    assert gen.sidecar_key(L(kids).read_bytes()) == (gen.fnv1a64(copy), len(copy))
    assert L(folder / "Virtual Families1.ldw").read_bytes() == live                # the live save untouched
    # The list, Restore Saves' families and the details read the slot saves there.
    [info] = sb.list_backups(folder)
    assert info.slots == [1, 2]
    assert [s.name for s in rf.read_slots(backup, places)][:2] == ["Smith", "Jones"]
    read = details.read_backup(info, now=NOW.timestamp())
    assert [(s.slot, s.family, s.speed) for s in read.slots] == [(1, "Smith", gs.PAUSED), (2, "Jones", gs.PAUSED)]
    assert read.slots[0].logs == {"Family History": 2} and read.engine_log
    assert details.families(info) == {1: "Smith", 2: "Jones"}
    # The backup's game speed is set where the save is; Repair then finds it unpaused, and pauses it again.
    assert [(n, p) for n, p in gs.backup_slot_saves(backup)][:1] == [(1, stored)]
    assert [s.name for s in gs.read_backup_slots(backup)] == ["Smith", "Jones"]
    outcome = gs.set_backup_speed(folder, backup, gs.NORMAL_NAME, 1, int(NOW.timestamp()))
    assert [name for name, _old, _new in outcome.changed] == ["Virtual Families1.ldw"], outcome.skipped
    assert gs.unpaused_backup_saves(folder) == [stored]
    paused = gs.pause_saves([stored], Processes())
    assert paused.paused == [stored], paused.skipped
    copy = L(stored).read_bytes()
    assert gen.sidecar_key(L(kids).read_bytes()) == (gen.fnv1a64(copy), len(copy))


@windows_only
def test_repairs_renames_read_a_backups_long_save(deep_saves, monkeypatch):
    no_long_paths(monkeypatch)
    backup = sb.back_up_save_folder(deep_saves, processes=Processes(), now=NOW).backup_folder
    stored = sb.long_places(backup)[Path("Virtual Families1.ldw")]
    read: list[Path] = []
    real = rr._read
    monkeypatch.setattr(rr, "_read", lambda path, label, order: read.append(path) or real(path, label, order))
    rr.copies(deep_saves, 1)
    assert stored in read and backup / "Virtual Families1.ldw" not in read


# ------------------------------------------------------------------ Delete, Copy and Move Player Slot


@windows_only
def test_delete_player_slot_finds_a_backups_long_files(medium, monkeypatch):
    no_long_paths(monkeypatch)
    backup = sb.back_up_save_folder(medium, processes=Processes(), now=NOW).backup_folder
    places = sb.long_places(backup)
    plan = ds.plan_delete(medium, 1)
    group = next(g for g in plan.groups if g.root == backup)
    ones = {stored for relative, stored in places.items() if ms.slot_of_relative(relative, 1)}
    twos = {stored for relative, stored in places.items() if ms.slot_of_relative(relative, 2)}
    assert ones and twos and places[LOG1] in ones and places[LOG2] in twos
    assert ones <= set(group.files) and not twos & set(group.files + group.pictures)
    assert backup / "Virtual Families1.ldw" in group.files
    handed: list[Path] = []
    place = medium.parents[2] / "bin"

    def recycle(paths):
        for path in paths:
            handed.append(Path(path))
            os.makedirs(L(place), exist_ok=True)
            os.rename(L(path), L(place / f"{len(handed)}-{Path(path).name}"))

    result = ds.delete_slot(medium, 1, processes=Processes(), now=LATER, expected=plan.signature(), recycle=recycle)
    assert not result.not_recycled and ones <= set(handed)
    # Save 2's backup copies are still there, at their own places for a restore.
    assert set(sb.long_places(backup)) == {r for r, s in places.items() if s in twos}
    assert sb.plan_restore(medium, backup, slot=2).sources[LOG2] == places[LOG2]


def test_a_long_file_is_the_slots_by_its_own_place():
    data = Path(layout.DATA)
    for relative, slot in ((Path("Virtual Families21.ldw"), 1), (LOG2, 2), (data / "Slot 3.ini", 3),
                           (data / "Children" / "Virtual Families44.ldw.dat", 4),
                           (data / "Names" / "Virtual Families5.ldw.txt", 5),
                           (Path(rf.LOGS_ROOT, "Save 1", "Backups", "old.txt"), 1)):
        assert [s for s in cs.SLOTS if ms.slot_of_relative(relative, s)] == [slot], relative
    for relative in (Path("Virtual Families0.ldw"), Path("ldwLog.txt"), data / "Children" / "notes.txt",
                     Path(rf.LOGS_ROOT, "Save 1"), Path("Other", "Virtual Families1.ldw")):
        assert not any(ms.slot_of_relative(relative, s) for s in cs.SLOTS), relative
    # Every file slot_everything finds is the slot's by this rule too.
    assert cs.DATA_FOLDERS and all(cs.data_file_pattern(sub).match("Virtual Families1.ldw.dat") or sub == "Names"
                                   for sub in cs.DATA_FOLDERS)


@windows_only
def test_copy_and_move_back_up_long_files_under_short_names(medium, monkeypatch):
    no_long_paths(monkeypatch)
    cs.copy_slot(medium, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    [info] = [i for i in sb.list_backups(medium) if i.before_copy]
    assert LOG1 in sb.long_places(info.path) and info.file_count == len(sb.backup_contents(info.path))
    ms.move_slot(medium, 2, 5, processes=Processes(), now=LATER)
    [moved] = [i for i in sb.list_backups(medium) if i.before_move]
    places = sb.long_places(moved.path)
    assert LOG2 in places and L(places[LOG2]).read_bytes().startswith(b"Family: Jones (Save 2)\r\n")
    after = own(medium)
    assert "Virtual Families2.ldw" not in after and "Virtual Families5.ldw" in after


# ------------------------------------------------------------------ the index is only trusted for what it can be


@windows_only
def test_a_forged_index_line_is_ignored(medium, monkeypatch):
    no_long_paths(monkeypatch)
    backup = sb.back_up_save_folder(medium, processes=Processes(), now=NOW).backup_folder
    good = sb.long_places(backup)
    index = backup / sb.LONG_PATHS / sb.LONG_PATHS_INDEX
    L(backup / sb.LONG_PATHS / "99 kept.txt").write_bytes(b"forged")
    forged = ["sub/99 kept.txt\tVirtual Families3.ldw",          # a stored name with a slash
              "sub\\99 kept.txt\tVirtual Families3.ldw",
              "..\\Virtual Families1.ldw\tVirtual Families3.ldw",
              "98 missing.txt\tVirtual Families3.ldw",            # a file that is not there
              "99 kept.txt\t..\\..\\outside.txt",                 # a place outside the save folder
              "99 kept.txt\tC:\\outside.txt",
              "99 kept.txt\t\\outside.txt",
              "99 kept.txt\tBackups\\x.txt",
              "99 kept.txt\t",
              "99 kept.txt",                                      # no tab
              "\tVirtual Families3.ldw"]
    L(index).write_bytes(L(index).read_bytes() + "".join(f"{line}\r\n" for line in forged).encode("utf-8"))
    assert sb.long_places(backup) == good
    assert {p.as_posix() for p in sb.backup_contents(backup)} == set(own(medium))
    sb.restore_backup(medium, backup, processes=Processes(), now=LATER)
    assert not L(medium.parent / "outside.txt").exists() and not L(medium / "Virtual Families3.ldw").exists()


# ------------------------------------------------------------------ older backups


def test_an_older_backup_without_long_paths_lists_and_restores_as_before(save):
    """A backup made before the Long Paths folder (or of a short save folder) holds every file at its own place."""
    before = own(save)
    old = save / sb.BACKUPS_FOLDER / "Backup 2026-09-01 10-00-00"
    for relative, data in before.items():
        os.makedirs(L((old / relative).parent), exist_ok=True)
        L(old / relative).write_bytes(data)
    assert sb.long_places(old) == {}
    assert sb.backup_contents(old) == {Path(k): old / k for k in before}
    [info] = sb.list_backups(save)
    assert (info.path, info.file_count, info.slots) == (old, len(before), [1, 2])
    L(save / LOG1).write_bytes(b"changed since")
    result = sb.restore_backup(save, old, slot=1, processes=Processes(), now=NOW)
    assert LOG1 in result.plan.replace
    assert L(save / LOG1).read_bytes().startswith(before[LOG1.as_posix()])
