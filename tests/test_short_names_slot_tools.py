"""Copy, Move and Delete Player Slot, Rename Family and Repair Saves & Logs do the same in a save folder that uses the
short file names (docs/per-save-folders.md) as in one that does not: each tool runs in both, and every file ends with
the same bytes at its own place there.

Every test works on Copy Player Slot's own fixture in tmp_path with a fake process list and a stand-in Recycle Bin.
"""
import shutil
from datetime import datetime
from pathlib import Path

import pytest

import vf1_copy_slot as cs
import vf1_delete_slot as ds
import vf1_log_tools as lt
import vf1_move_slot as ms
import vf1_rename_family as rf
import vf1_save_backup as sb
import vf1_save_layout as layout
import vf1_short_names as short_names
from test_copy_slot import NOW, Processes, save  # noqa: F401 -- the shared save folder fixture
from test_delete_slot import Bin


def everything(folder: Path) -> dict[str, bytes]:
    """Every file, its own set-aside folders' too, by its long name; never a backup's."""
    out = {}
    for path in folder.rglob("*"):
        relative = path.relative_to(folder)
        if not path.is_file() or (relative.parts[0] == "Backups" and "Replaced Save" not in relative.parts[1]):
            continue
        top = Path(*relative.parts[:2]) if relative.parts[0] == "Backups" else Path()
        out[str(top / layout.key(relative.relative_to(top)))] = path.read_bytes()
    return out


@pytest.fixture
def pair(save, tmp_path, monkeypatch):  # noqa: F811
    """The save folder, and a copy of it with the short names."""
    monkeypatch.setattr(ds, "too_long_for_the_recycle_bin", lambda path: False)     # the test folder's own length
    other = tmp_path / "Short" / "LDW" / save.name
    shutil.copytree(save, other)
    result = short_names.move(other, processes=Processes(), now=datetime(2026, 1, 1))
    assert result.moved and layout.in_use(other)
    shutil.rmtree(result.backup)
    assert everything(other) == everything(save)
    return save, other


def only_short(folder: Path) -> None:
    """Nothing is left at, or written to, a place with a long name."""
    assert not (folder / layout.DATA).exists() or not any(p.is_file() for p in (folder / layout.DATA).rglob("*"))
    left = [p for p in (folder / layout.SAVES).rglob("*") if p.is_file()]
    assert not left


@pytest.mark.parametrize("target, replace", [(4, False), (2, True)])
def test_a_copy(pair, target, replace):
    for folder in pair:
        cs.copy_slot(folder, 1, target, "Copied", Processes(), NOW, replace=replace)
    assert everything(pair[0]) == everything(pair[1])
    only_short(pair[1])
    assert (pair[1] / layout.SHORT / f"Save {target}" / "Logs" / "History 1.txt").is_file()


@pytest.mark.parametrize("target", [4, 2])
def test_a_move(pair, target):
    for folder in pair:
        ms.move_slot(folder, 1, target, Processes(), NOW)
    assert everything(pair[0]) == everything(pair[1])
    only_short(pair[1])
    assert not (pair[1] / layout.SHORT / "Save 1").exists()
    assert (pair[1] / layout.SHORT / f"Save {target}" / "Logs" / "History 1.txt").is_file()


def test_a_delete(pair):
    for folder in pair:
        sb.copy_save_folder(folder, NOW)
        ds.delete_slot(folder, 1, Processes(), NOW, recycle=Bin(folder))
    assert everything(pair[0]) == everything(pair[1])
    assert layout.in_use(pair[1]) and not (pair[1] / layout.SHORT / "Save 1").exists()
    backups = [next((folder / "Backups").iterdir()) for folder in pair]
    assert everything(backups[0]) == everything(backups[1])          # the slot's files in the backup went too


def test_deleting_every_slot_keeps_the_short_names_on(pair):
    folder = pair[1]
    for slot in (1, 2):
        ds.delete_slot(folder, slot, Processes(), NOW, recycle=Bin(folder))
    assert layout.in_use(folder)


def test_a_rename(pair):
    for folder in pair:
        rf.rename_family(folder, 1, "Renamed", Processes(), NOW)
    assert everything(pair[0]) == everything(pair[1])
    only_short(pair[1])


def test_a_check_says_the_same(pair):
    results = [lt.check(folder, 1) for folder in pair]
    assert results[0].counts == results[1].counts and results[0].counts
    assert [r.id for r in results[0].repairs] == [r.id for r in results[1].repairs]


def test_a_restore_into_each(pair):
    before = [everything(folder) for folder in pair]
    for folder in pair:
        backup = sb.copy_save_folder(folder, NOW).backup_folder
        cs.copy_slot(folder, 1, 2, "Copied", Processes(), datetime(2026, 1, 2), replace=True)
        sb.restore_backup(folder, backup, processes=Processes(), now=datetime(2026, 1, 3))
    after = [{k: v for k, v in everything(folder).items() if not k.startswith("Backups")} for folder in pair]
    assert after[0].keys() == after[1].keys() == before[0].keys()
    only_short(pair[1])
