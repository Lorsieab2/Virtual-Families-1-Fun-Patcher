"""Links in save folders (patcher/vf1_long_paths.py: is_link, walk, rglob, copy_tree, remove_tree): a directory
junction, or a symbolic link where one can be made, is never entered, read, copied, moved or deleted through by any
save tool -- Back Up Saves, Restore Saves, Delete Backup, Copy, Move and Delete Player Slot, Save Folder's copy,
Repair Saves & Logs' backup and readers, the repair backfills, the picture and game-folder walks and the patcher's
own output folder -- and a junction that points at its own parent never makes a walk loop.

Every junction here is made with `mklink /J` inside the test's own tmp_path and points at a folder OUTSIDE the save
folder holding a sentinel file (and an empty folder, which a walk that went in would remove as "left empty"). Every
junction is removed with os.rmdir on the link itself (never recursively) before tmp_path is cleaned, so a cleanup can
never delete what one points at. The tests skip when `mklink /J` is not available (not Windows).
"""
from __future__ import annotations

import ctypes
import os
import shutil
import stat
import subprocess
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

import vf1_copy_slot as cs
import vf1_backup_details as bd
import vf1_delete_slot as ds
import vf1_game_art as ga
import vf1_long_paths as lp
import vf1_move_slot as ms
import vf1_patcher as vp
import vf1_rename_family as rf
import vf1_retro_renames as rr
import vf1_revive_backfill as rb
import vf1_save_backup as sb
import vf1_save_folder as sf
from test_copy_slot import NOW, Processes, save  # noqa: F401 -- the shared save folder fixture
from test_delete_slot import Bin

pytestmark = pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows'")

LATER = datetime(2026, 11, 1, 9, 0, 0)
SAVE1 = Path(rf.LOGS_ROOT) / "Save 1"


def _remove_links(root: Path) -> None:
    """Every link under ``root`` removed as a link (os.rmdir / os.unlink on the link itself, never recursively)."""
    links: list[Path] = []
    for _folder, _dirs, _files in lp.walk(root, links):
        pass
    for link in links:
        lp.unlink_link(link)


@pytest.fixture
def junction(tmp_path):
    """make(link, target): a directory junction at ``link`` pointing at ``target`` (skips the test when mklink /J
    cannot make one). Every junction left under tmp_path is removed as a link afterwards."""
    def make(link: Path, target: Path) -> Path:
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True,
                                text=True)
        if result.returncode != 0 or not lp.is_link(link):
            pytest.skip(f"mklink /J is not available here: {result.stdout}{result.stderr}".strip())
        return link

    yield make
    _remove_links(tmp_path)


@pytest.fixture
def outside(tmp_path):
    """A folder outside every save folder: a sentinel file and an empty folder."""
    place = tmp_path / "outside"
    (place / "empty").mkdir(parents=True)
    (place / "sentinel.txt").write_bytes(b"not a save file")
    (place / "Family History 1.txt").write_bytes(b"Family: Outsider (Save 1)\r\n")
    return place


def contents(folder: Path) -> dict[str, bytes | None]:
    """Every file (its bytes) and folder (None) under ``folder``, never through a link."""
    out: dict[str, bytes | None] = {}
    for here, dirs, files in lp.walk(folder):
        for name in dirs:
            out[(here / name).relative_to(folder).as_posix()] = None
        for name in files:
            out[(here / name).relative_to(folder).as_posix()] = (here / name).read_bytes()
    return out


@contextmanager
def held(path: Path):
    """``path`` held open with no sharing: anything that reads, writes, moves or deletes it fails meanwhile."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                     ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel32.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)   # GENERIC_READ, no share
    assert handle not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()
    try:
        yield
    finally:
        kernel32.CloseHandle(handle)


@pytest.fixture
def linked(save, outside, junction):
    """The shared save folder with three junctions: "Linked" in the save folder and "Logs\\Linked" in Save 1 (both
    to ``outside``), and "Data\\Loop" in Save 1 pointing at its own parent folder."""
    junction(save / "Linked", outside)
    junction(save / SAVE1 / "Logs" / "Linked", outside)
    junction(save / SAVE1 / "Data" / "Loop", save / SAVE1 / "Data")
    return save


def links_in(save: Path) -> set[str]:
    return {"Linked", f"{SAVE1.as_posix()}/Logs/Linked", f"{SAVE1.as_posix()}/Data/Loop"}


def relative(save: Path, paths) -> set[str]:
    return {Path(p).relative_to(save).as_posix() for p in paths}


def no_outside_file(paths) -> bool:
    names = {"sentinel.txt", "empty"}
    return not any(Path(p).name in names or "Linked" in Path(p).parts for p in paths)


# ------------------------------------------------------------------ is_link and the walks


def test_is_link_on_a_file_a_folder_and_a_junction(tmp_path, outside, junction):
    link = junction(tmp_path / "link", outside)
    assert not lp.is_link(outside / "sentinel.txt") and not lp.is_link(outside) and lp.is_link(link)
    assert not lp.is_link(tmp_path / "not there")
    assert not os.path.islink(link) and not link.is_symlink()      # what the old checks missed
    assert lp.is_link(lp.long_path(link)) and lp.is_link(str(link))
    with os.scandir(tmp_path) as scan:
        assert {e.name: lp.is_link(e) for e in scan} == {"link": True, "outside": False}
    lp.unlink_link(link)                                        # only the link goes
    assert not os.path.lexists(link) and (outside / "sentinel.txt").read_bytes() == b"not a save file"


def test_is_link_on_symbolic_links(tmp_path, outside):
    try:
        os.symlink(outside, tmp_path / "folder link", target_is_directory=True)
        os.symlink(outside / "sentinel.txt", tmp_path / "file link")
    except OSError as exc:
        pytest.skip(f"symbolic links need Developer Mode or an administrator here: {exc}")
    try:
        assert lp.is_link(tmp_path / "folder link") and lp.is_link(tmp_path / "file link")
        assert not lp.is_link(outside) and not lp.is_link(outside / "sentinel.txt")
        found: list[Path] = []
        files = {f.as_posix() for f in lp.files_under(tmp_path, found)}
        assert files == {"outside/sentinel.txt", "outside/Family History 1.txt"}
        assert relative(tmp_path, found) == {"folder link", "file link"}
    finally:
        lp.unlink_link(tmp_path / "folder link")
        lp.unlink_link(tmp_path / "file link")
    assert (outside / "sentinel.txt").read_bytes() == b"not a save file"


# Ported from the Virtual Villagers patcher's tests/test_junction_safe_links.py (IsLinkTests: a long junction, a cloud
# placeholder and a stat without Windows' fields), so a change to the name-surrogate rule is caught here too.
ONEDRIVE_TAG = 0x9000701A          # IO_REPARSE_TAG_CLOUD_7: a OneDrive placeholder, not a name surrogate
_real_lstat = os.lstat


def placeholder_lstat(tag: int, marked: str):
    """os.lstat as Windows reports a reparse point with ``tag`` for every path whose text contains ``marked``."""
    def fake(path, *args, **kwargs):
        found = _real_lstat(path, *args, **kwargs)
        if marked not in os.fspath(path):
            return found
        return SimpleNamespace(st_mode=found.st_mode, st_size=found.st_size, st_mtime=found.st_mtime,
                               st_file_attributes=getattr(found, "st_file_attributes", 0)
                               | lp.FILE_ATTRIBUTE_REPARSE_POINT, st_reparse_tag=tag)
    return fake


def test_is_link_sees_a_junction_past_max_path(tmp_path, outside):
    deep = tmp_path / ("d" * 120) / ("e" * 120)
    lp.long_path(deep).mkdir(parents=True)
    link = deep / ("junction " + "j" * 40)
    assert lp.too_long(link)
    made = subprocess.run(["cmd", "/c", "mklink", "/J", str(lp.long_path(link)), str(outside)], capture_output=True,
                          text=True)
    if made.returncode != 0:
        pytest.skip(f"mklink /J does not take a long path here: {made.stdout}{made.stderr}".strip())
    try:
        assert lp.is_link(link) and lp.is_link(str(link)) and lp.is_link(lp.long_path(link))
    finally:
        os.rmdir(lp.long_path(link))                 # the link itself, never what it points at
    assert (outside / "sentinel.txt").read_bytes() == b"not a save file"


def test_a_cloud_placeholder_is_not_a_link(outside, monkeypatch):
    with monkeypatch.context() as patched:
        patched.setattr(os, "lstat", placeholder_lstat(ONEDRIVE_TAG, "outside"))
        assert not lp.is_link(outside) and not lp.is_link(outside / "sentinel.txt")
    # The same stand-in with the name-surrogate bit is a link: the stand-in is what is read.
    with monkeypatch.context() as patched:
        patched.setattr(os, "lstat", placeholder_lstat(ONEDRIVE_TAG | lp.NAME_SURROGATE_BIT, "outside"))
        assert lp.is_link(outside) and lp.is_link(outside / "sentinel.txt")


def test_without_windows_fields_is_link_is_islinks_answer(tmp_path, monkeypatch):
    plain = SimpleNamespace(st_mode=stat.S_IFDIR | 0o755)
    symlink = SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
    monkeypatch.setattr(os, "lstat", lambda *args, **kwargs: plain)
    assert not lp.is_link(tmp_path)
    monkeypatch.setattr(os, "lstat", lambda *args, **kwargs: symlink)
    assert lp.is_link(tmp_path)


def test_a_walk_never_enters_a_link_and_a_loop_ends(linked, outside):
    before = contents(outside)
    found: list[Path] = []
    folders = [here for here, _dirs, _files in lp.walk(linked, found)]
    assert len(folders) < 50                                    # the loop is never walked into
    assert relative(linked, found) == links_in(linked)
    assert no_outside_file(folders) and all(not lp.is_link(f) for f in folders)
    files = lp.files_under(linked)
    assert no_outside_file(files) and "Virtual Families1.ldw" in {f.as_posix() for f in files}
    matched = list(lp.rglob(linked, "*"))
    assert no_outside_file(matched) and len(matched) < 200
    assert not any(p.name == "Loop" for p in lp.rglob(linked, "Loop"))
    assert contents(outside) == before


def test_copy_tree_copies_a_link_as_nothing(linked, outside, tmp_path):
    before = contents(outside)
    found: list[Path] = []
    with held(outside / "sentinel.txt"):
        lp.copy_tree(linked, tmp_path / "copy", found)
    assert relative(linked, found) == links_in(linked)
    copied = contents(tmp_path / "copy")
    assert not any("Linked" in name or "Loop" in name for name in copied)
    assert copied["Virtual Families1.ldw"] == (linked / "Virtual Families1.ldw").read_bytes()
    assert contents(outside) == before


def test_remove_tree_removes_only_the_links(linked, outside, junction, tmp_path):
    before = contents(outside)
    found: list[Path] = []
    lp.remove_tree(linked, found)
    assert not os.path.lexists(linked) and relative(linked, found) == links_in(linked)
    assert contents(outside) == before
    link = junction(tmp_path / "top", outside)                   # the folder named is itself a link
    lp.remove_tree(link)
    assert not os.path.lexists(link) and contents(outside) == before


# ------------------------------------------------------------------ Back Up Saves, Restore Saves, Delete Backup


def test_a_backup_skips_every_link(linked, outside):
    before = contents(outside)
    with held(outside / "sentinel.txt"):
        result = sb.copy_save_folder(linked, NOW)
    assert relative(linked, result.links) == links_in(linked)
    backed_up = contents(result.backup_folder)
    assert not any("Linked" in name or "Loop" in name for name in backed_up)
    assert relative(linked, [linked / f.relative for f in result.files]) <= set(contents(linked))
    assert sb.list_backups(linked)[0].file_count == len(result.files)
    assert contents(outside) == before


def test_a_restore_never_writes_or_removes_through_a_link(save, outside, junction):
    backup = sb.copy_save_folder(save, NOW).backup_folder
    save2 = save / rf.LOGS_ROOT / "Save 2"
    shutil.rmtree(save2)
    junction(save2, outside)                         # Save 2's folder is a link now; the backup has its files
    junction(backup / "Linked", outside)             # and the backup holds a link
    before = contents(outside)
    with held(outside / "sentinel.txt"):
        # Save 2's files would be written through the link: the whole-folder restore is refused, nothing changed
        with pytest.raises(sb.RestoreRefused, match="a link"):
            sb.plan_restore(save, backup)
        with pytest.raises(sb.RestoreRefused, match="a link"):
            sb.restore_backup(save, backup, processes=Processes(), now=LATER)
        assert lp.is_link(save2)
        # Save 1 writes nothing near the link: restored, the backup's own link skipped
        plan = sb.plan_restore(save, backup, slot=1)
        assert f"{sb.BACKUPS_FOLDER}/{backup.name}/Linked" in relative(save, plan.links)
        assert not any("Linked" in p.parts for p in plan.add + plan.replace + plan.remove)
        sb.restore_backup(save, backup, slot=1, processes=Processes(), now=LATER)
    assert contents(outside) == before


def test_delete_backup_removes_a_link_in_it_as_the_link(save, outside, junction):
    backup = sb.copy_save_folder(save, NOW).backup_folder
    junction(backup / "Linked", outside)
    junction(backup / rf.LOGS_ROOT / "Save 1" / "Linked", outside)
    before = contents(outside)
    sb.delete_backup(save, backup)
    assert not os.path.lexists(backup) and sb.list_backups(save) == []
    assert contents(outside) == before


def test_a_linked_long_paths_folder_is_never_read(save, outside, junction, tmp_path):
    """A backup's Long Paths folder (vf1_save_backup.long_places) that is a link: its index and files are never
    read, so no restore puts them back and no delete sends them to the Recycle Bin."""
    stored = tmp_path / "stored"
    stored.mkdir()
    (stored / "1 Virtual Families1.ldw").write_bytes(b"not this save")
    (stored / sb.LONG_PATHS_INDEX).write_bytes(b"1 Virtual Families1.ldw\tVirtual Families1.ldw\r\n")
    backup = sb.copy_save_folder(save, NOW).backup_folder
    junction(backup / sb.LONG_PATHS, stored)
    before = contents(stored)
    links: list[Path] = []
    assert sb.long_places(backup, links) == {} and links == [backup / sb.LONG_PATHS]
    assert not any(sb.LONG_PATHS in p.parts for p in sb.backup_contents(backup).values())
    plan = sb.plan_restore(save, backup)
    assert relative(save, plan.links) >= {f"{sb.BACKUPS_FOLDER}/{backup.name}/{sb.LONG_PATHS}"}
    assert not any(sb.LONG_PATHS in p.parts for p in plan.sources.values())
    deleting = ds.plan_delete(save, 1)
    assert not any(sb.LONG_PATHS in p.parts for p in deleting.files + deleting.pictures)
    assert contents(stored) == before


# ------------------------------------------------------------------ Copy, Move and Delete Player Slot


def test_copy_slot_never_copies_through_a_link(linked, outside):
    before = contents(outside)
    with held(outside / "sentinel.txt"):
        result = cs.copy_slot(linked, 1, 3, "Copied", processes=Processes(), now=NOW)
    assert relative(linked, result.links) == links_in(linked)
    save3 = linked / rf.LOGS_ROOT / "Save 3"
    assert not any("Linked" in name or "Loop" in name for name in contents(save3))
    assert no_outside_file(result.written)
    assert contents(outside) == before


def test_copy_into_a_slot_whose_folder_is_a_link_sets_the_link_aside(save, outside, junction):
    save3 = save / rf.LOGS_ROOT / "Save 3"
    junction(save3, outside)
    before = contents(outside)
    result = cs.copy_slot(save, 1, 3, "Copied", processes=Processes(), now=NOW)
    assert relative(save, result.links) >= {f"{rf.LOGS_ROOT}/Save 3"}
    assert save3.is_dir() and not lp.is_link(save3)                  # a real folder now
    assert lp.is_link(result.aside_folder / rf.LOGS_ROOT / "Save 3")   # the link itself moved aside
    assert contents(outside) == before


def test_nothing_is_written_or_set_aside_through_a_link(save, outside, junction):
    junction(save / rf.LOGS_ROOT / "Save 3", outside)
    inside = Path(rf.LOGS_ROOT) / "Save 3" / "Logs" / "x.txt"
    with pytest.raises(cs.CopyError, match="is a link"):
        cs.refuse_links_in_the_way(save, [inside])
    cs.refuse_links_in_the_way(save, [inside], set_aside=[Path(rf.LOGS_ROOT) / "Save 3"])   # moved aside first
    cs.refuse_links_in_the_way(save, [inside], set_aside=[Path(rf.LOGS_ROOT)])              # inside one moved aside
    with pytest.raises(ms.MoveError, match="is a link"):
        cs.refuse_links_in_the_way(save, [inside / "deeper"], error=ms.MoveError)


def test_move_slot_never_moves_or_empties_through_a_link(linked, outside):
    before = contents(outside)
    with held(outside / "sentinel.txt"):
        result = ms.move_slot(linked, 1, 3, processes=Processes(), now=NOW, recycle=Bin(linked))
    assert relative(linked, result.links) == links_in(linked)
    assert lp.is_link(linked / SAVE1 / "Logs" / "Linked")             # never moved: still where it was
    assert no_outside_file(m for pair in result.moved for m in pair)
    assert contents(outside) == before                               # its empty folder too


def test_delete_slot_never_deletes_through_a_link(linked, outside, junction):
    backup = sb.copy_save_folder(linked, NOW).backup_folder
    junction(backup / rf.LOGS_ROOT / "Save 1" / "Linked", outside)
    junction(linked / sb.BACKUPS_FOLDER / "Backup 2026-10-30 10-00-00", outside)
    before = contents(outside)
    plan = ds.plan_delete(linked, 1)
    assert no_outside_file(plan.files + plan.pictures)
    with held(outside / "sentinel.txt"):
        result = ds.delete_slot(linked, 1, processes=Processes(), now=NOW, recycle=Bin(linked))
    # (a deep temp folder can leave a backup's file of 260 characters or more where it is: never a failed send)
    assert result.problem is None or "260 characters" in result.problem
    assert no_outside_file(result.recycled + result.not_recycled)
    assert relative(linked, result.links) >= {f"{SAVE1.as_posix()}/Logs/Linked", f"{SAVE1.as_posix()}/Data/Loop",
                                              f"{sb.BACKUPS_FOLDER}/Backup 2026-10-30 10-00-00"}
    assert lp.is_link(linked / SAVE1 / "Logs" / "Linked")
    assert contents(outside) == before                               # its empty folder too


# ------------------------------------------------------------------ Save Folder, the readers, the backfills


def test_save_folder_copy_never_copies_through_a_link(linked, outside, tmp_path):
    before = contents(outside)
    ldw = linked.parent
    junction_free = [rel for rel, _path in sf.inventory(ldw, linked.name)]
    assert no_outside_file(junction_free)
    plan = sf.plan_switch(linked, tmp_path / "New Root" / "LDW" / linked.name)
    assert relative(ldw, plan.links) == {f"{linked.name}/{name}" for name in links_in(linked)}
    lines: list[str] = []
    with held(outside / "sentinel.txt"):
        sf.apply_switch(plan, log=lines.extend)
    assert sum("is a link" in line for line in lines) == 3
    copied = contents(tmp_path / "New Root")
    assert not any("Linked" in name or "Loop" in name for name in copied)
    assert contents(outside) == before


def test_the_readers_and_backfills_never_read_through_a_link(save, outside, junction):
    backup = sb.copy_save_folder(save, NOW).backup_folder
    linked_backup = junction(save / sb.BACKUPS_FOLDER / "Backup 2026-10-30 10-00-00", outside)
    logs = save / SAVE1 / "Logs"
    junction(logs / "Linked", outside)
    assert "Linked" not in bd.logs_in(save, 1) and bd.logs_in(save, 1)
    assert linked_backup not in rb.sibling_folders(save) and backup in rb.sibling_folders(save)
    assert linked_backup not in rr._backups(save) and backup in rr._backups(save)


def test_game_folder_walks_never_loop(tmp_path, outside, junction):
    images = tmp_path / "game" / "Images"
    (images / "people").mkdir(parents=True)
    (images / "people" / "a.png").write_bytes(b"png")
    junction(images / "people" / "Loop", images)
    junction(images / "Linked", outside)
    assert set(ga.GameFiles(tmp_path / "game").names()) == {"people/a.png"}


def test_the_output_folder_refresh_removes_a_link_as_the_link(tmp_path, outside, junction):
    before = contents(outside)
    output = tmp_path / "Modded"
    (output / "Data").mkdir(parents=True)
    junction(output / "Data" / "Linked", outside)
    link = junction(output / "Linked", outside)
    vp.remove_output_entry(link)
    vp.remove_output_entry(output / "Data")
    assert not os.path.lexists(link) and not os.path.lexists(output / "Data")
    assert contents(outside) == before
    junction(output / "Linked", outside)
    assert vp.existing_output_files(output) == []


def test_each_skipped_link_gets_a_run_log_line():
    import vf1_patcher_gui
    written: list[str] = []
    fake = type("Window", (), {"_append_log": lambda self, text: written.append(text)})()
    vf1_patcher_gui.VF1PatcherGUI._log_links(fake, "Copy Player Slot", [Path("\\\\?\\C:\\Saves\\Linked")])
    assert written == ["Copy Player Slot: skipped C:\\Saves\\Linked: it is a link (a junction or a symbolic link) to "
                       "another place, which is never followed, copied, moved or deleted through.\n"]
