"""Long paths in the save tools (patcher/vf1_long_paths.py; the Virtual Villagers patcher's src/vv_long_paths.py).

A save folder deeper than MAX_PATH (260 characters) must still back up, restore, copy, move and delete a slot and make
the repair backup. Windows refuses such a path unless long paths are turned on for the whole machine; the machines
the tests run on may have them on, so `no_long_paths` stands in for one that does not: every file call handed an
ordinary path past 259 characters fails, as Windows' own does there, and only the \\\\?\\ form gets through.

Every test works in tmp_path, on Copy Player Slot's save folder fixture (built from tests/fixtures), moved deep; a
stand-in takes the Recycle Bin's place. No real save, game, process or Recycle Bin is touched.
"""
import builtins
import dataclasses
import errno
import io
import os
import sys
from datetime import datetime
from pathlib import Path

import pytest

import vf1_copy_slot as cs
import vf1_delete_slot as ds
import vf1_log_tools as lt
import vf1_long_paths as lp
import vf1_move_slot as ms
import vf1_patcher as vp
import vf1_rename_family as rf
import vf1_save_backup as sb
import vf1_save_folder as sf
from test_copy_slot import NOW, Processes, save  # noqa: F401 -- the shared save folder fixture
from vf1_window_text import T

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ form is Windows'")
PREFIX = "\\\\?\\"
LIMIT = 259                   # the longest path Windows takes without long paths turned on
ROOT1 = "Virtual Families 1 Patcher/Save 1"
L = lp.long_path


def _too_long(value) -> bool:
    if isinstance(value, int):
        return False                         # a file descriptor
    try:
        text = os.fspath(value)
    except TypeError:
        return False
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    return not text.startswith(PREFIX) and len(os.path.abspath(text)) > LIMIT


def _refused(value) -> OSError:
    """What Windows raises for an ordinary path past MAX_PATH when long paths are off: ERROR_PATH_NOT_FOUND."""
    return OSError(errno.ENOENT, "The system cannot find the path specified", os.fspath(value), 3)


def exists_as_312(path) -> bool:
    """Path.exists() as Python 3.12 has it (the tests' CI runs 3.12): os.stat, with only these errors meaning "no"."""
    try:
        os.stat(path)
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP) or \
                getattr(exc, "winerror", None) in (21, 123, 1921):
            return False
        raise
    return True


def no_long_paths(monkeypatch) -> None:
    """From here on the test runs as on a machine without long paths, whatever this machine's own setting: a file call
    handed an ordinary path past 259 characters fails as Windows' own do there, with ERROR_PATH_NOT_FOUND
    (FileNotFoundError, WinError 3), and os.path's questions and os.access answer False. The stand-in decides by the path's length
    alone; it never asks Windows."""
    def refusing(real, count=1):
        def call(*args, **kwargs):
            for value in args[:count]:
                if _too_long(value):
                    raise _refused(value)
            return real(*args, **kwargs)
        return call

    def answering_no(real):
        def call(value, *args, **kwargs):
            return False if _too_long(value) else real(value, *args, **kwargs)
        return call

    for name in ("stat", "lstat", "open", "scandir", "listdir", "mkdir", "rmdir", "unlink", "remove", "utime", "chmod"):
        monkeypatch.setattr(os, name, refusing(getattr(os, name)))
    for name in ("rename", "replace"):
        monkeypatch.setattr(os, name, refusing(getattr(os, name), 2))
    for name in ("exists", "lexists", "isfile", "isdir", "islink"):
        monkeypatch.setattr(os.path, name, answering_no(getattr(os.path, name)))
    monkeypatch.setattr(os, "access", answering_no(os.access))      # "no", as for a read-only file
    monkeypatch.setattr(io, "open", refusing(io.open))
    monkeypatch.setattr(builtins, "open", refusing(builtins.open))
    try:
        import _winapi
    except ImportError:
        return
    if hasattr(_winapi, "CopyFile2"):
        monkeypatch.setattr(_winapi, "CopyFile2", refusing(_winapi.CopyFile2, 2))


def prefixed(value) -> list[str]:
    """Every path or text in ``value`` (a tool's result, at any depth) in the \\\\?\\ form: as str() writes it
    ("\\\\?\\C:\\...") or as pathlib's repr() and as_posix() do ("//?/C:/...")."""
    found: list[str] = []

    def visit(item, depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(item, (str, os.PathLike)):
            text = os.fspath(item)
            if isinstance(text, str) and (PREFIX in text or "//?/" in text.replace("\\", "/")):
                found.append(text)
        elif isinstance(item, dict):
            for key, inner in item.items():
                visit(key, depth + 1)
                visit(inner, depth + 1)
        elif isinstance(item, (list, tuple, set, frozenset)):
            for inner in item:
                visit(inner, depth + 1)
        elif dataclasses.is_dataclass(item) and not isinstance(item, type):
            for field in dataclasses.fields(item):
                visit(getattr(item, field.name), depth + 1)

    visit(value)
    return found


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): L(p).read_bytes() for p in lp.rglob(folder, "*") if L(p).is_file()}


@pytest.fixture
def deep(save, tmp_path):
    """Copy Player Slot's save folder, moved so that the folder itself is past MAX_PATH: every file in it, and every
    backup, is deeper still."""
    base = tmp_path / "deep"
    while len(str(base)) < 240:
        base = base / ("a deep folder " + "d" * 36)
    target = base / "LDW" / save.name
    os.makedirs(L(target.parent))
    os.rename(L(save), L(target))
    assert len(str(target)) > 260
    return target


# ------------------------------------------------------------------ the helper


@windows_only
def test_long_path_drive_unc_already_prefixed_and_relative(tmp_path, monkeypatch):
    assert str(L("C:\\a\\b")) == "\\\\?\\C:\\a\\b"
    assert str(L("C:/a/./b/../c")) == "\\\\?\\C:\\a\\c"        # made whole first: \\?\ takes no "/" or ".."
    assert str(L("\\\\server\\share\\x")) == "\\\\?\\UNC\\server\\share\\x"
    for already in ("\\\\?\\C:\\a\\b", "\\\\?\\UNC\\server\\share\\x", "\\\\.\\pipe\\x"):
        assert str(L(already)) == already                           # as it is: already the form Windows takes
    monkeypatch.chdir(tmp_path)
    assert L("rel\\x") == Path(PREFIX + str(tmp_path / "rel" / "x"))
    assert L(Path("rel")) == L(tmp_path / "rel")
    # Every path, short or long, gets the prefix (the Virtual Villagers patcher's rule).
    assert L(tmp_path / "f") == Path(PREFIX + str(tmp_path / "f"))
    assert L("C:\\" + "x" * 300) == Path(PREFIX + "C:\\" + "x" * 300)
    assert lp.LIMIT == 259 and not lp.too_long("C:\\" + "x" * 256) and lp.too_long("C:\\" + "x" * 257)
    assert lp.too_long(L("C:\\" + "x" * 257)) and not lp.too_long(L("C:\\x"))   # measured without the prefix


@windows_only
def test_the_ordinary_form_comes_back_for_the_player():
    for path in ("C:\\a\\b", "\\\\server\\share\\x"):
        assert lp.plain_path(L(path)) == Path(path) and lp.plain_path(path) == Path(path)
    assert lp.shown_path("see \\\\?\\C:\\a and \\\\?\\UNC\\s\\h") == "see C:\\a and \\\\s\\h"
    error = FileNotFoundError(2, "gone", str(L("C:\\a\\b")))            # quotes its path as repr() does
    assert lp.shown_path(error) == str(FileNotFoundError(2, "gone", "C:\\a\\b"))
    assert lp.shown_path(Path("C:\\a")) == "C:\\a" and lp.shown_path(3) == "3"
    # One helper: the patcher's and Save Folder's are the same functions.
    assert vp.long_path is lp.long_path and vp.shown_path is lp.shown_path and sf.long_path is lp.long_path


@windows_only
def test_an_8_3_short_name_works_in_every_form(tmp_path):
    """A folder named by its 8.3 short name (as a CI runner's C:\\Users\\RUNNER~1): prefixed, back, shown, read."""
    import ctypes
    folder = tmp_path / "a folder with a long name"
    folder.mkdir()
    (folder / "file.txt").write_text("x")
    buffer = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetShortPathNameW(str(folder), buffer, 1024) or buffer.value == str(folder):
        pytest.skip("this drive makes no 8.3 names")
    short = Path(buffer.value)
    assert "~" in short.name and L(short) == Path(PREFIX + str(short)) and lp.plain_path(L(short)) == short
    assert lp.plain_path(L(short).as_posix()) == short and lp.shown_path(repr(L(short))) == repr(short)
    assert (L(short) / "file.txt").read_text() == "x"
    assert lp.resolve(short) == folder.resolve() and lp.resolve(L(short)) == folder.resolve()


def test_listings_give_ordinary_paths_under_the_folder_as_given(tmp_path, monkeypatch):
    (tmp_path / "f" / "sub").mkdir(parents=True)
    (tmp_path / "f" / "a.txt").write_text("a")
    (tmp_path / "f" / "sub" / "b.txt").write_text("b")
    monkeypatch.chdir(tmp_path)
    assert sorted(lp.iterdir("f")) == [Path("f/a.txt"), Path("f/sub")]
    assert list(lp.glob(Path("f"), "*.txt")) == [Path("f/a.txt")]
    assert sorted(lp.rglob("f", "*.txt")) == [Path("f/a.txt"), Path("f/sub/b.txt")]
    assert lp.resolve("f") == (tmp_path / "f").resolve()
    with pytest.raises(OSError):
        lp.iterdir(tmp_path / "missing")          # at once, as Path.iterdir


@windows_only
def test_the_stand_in_refuses_what_windows_refuses(deep, monkeypatch):
    no_long_paths(monkeypatch)
    save = deep / "Virtual Families1.ldw"
    with pytest.raises(FileNotFoundError) as refused:
        save.read_bytes()
    assert refused.value.winerror == 3 and refused.value.errno == errno.ENOENT
    assert not save.exists() and not deep.is_dir() and not save.is_file()
    assert not exists_as_312(save) and not exists_as_312(deep)          # Python 3.12's rule says "no" too
    assert exists_as_312(L(save)) and exists_as_312(L(deep))
    assert L(save).read_bytes() and L(deep).is_dir()


# ------------------------------------------------------------------ the save tools in a deep folder


@windows_only
def test_back_up_restore_and_delete_a_backup_past_max_path(deep, monkeypatch):
    no_long_paths(monkeypatch)
    before = tree(deep)
    result = sb.back_up_save_folder(deep, processes=Processes(), now=NOW)
    backup = result.backup_folder
    assert backup == deep / sb.BACKUPS_FOLDER / "Backup 2026-10-31 14-05-09"      # the ordinary form, as before
    # Every file's place in the backup is past 259 characters: each is kept under a short name in its Long Paths
    # folder (the Virtual Villagers patcher's rule; tests/test_backup_long_places.py), at its own place for the list
    # and the restore.
    contents = sb.backup_contents(backup)
    assert result.file_count == len(before) and {p.as_posix() for p in contents} == set(before)
    assert {path.parent.name for path in contents.values()} == {sb.LONG_PATHS}
    assert result.paused_slots == ["Virtual Families1.ldw"]
    assert [info.path for info in sb.list_backups(deep)] == [backup]
    # Restore one slot: the save changed since is put back from the backup.
    L(deep / "Virtual Families2.ldw").write_bytes(b"changed since")
    restored = sb.restore_backup(deep, backup, slot=2, processes=Processes(), now=datetime(2026, 10, 31, 15, 0, 0))
    assert restored.plan.replace == [Path("Virtual Families2.ldw")]
    assert L(deep / "Virtual Families2.ldw").read_bytes() == before["Virtual Families2.ldw"]
    safety = restored.before_restore.backup_folder
    assert L(sb.backup_contents(safety)[Path("Virtual Families2.ldw")]).read_bytes() == b"changed since"
    assert PREFIX not in str(safety)
    sb.delete_backup(deep, backup)
    assert not L(backup).exists() and [info.path for info in sb.list_backups(deep)] == [safety]


@windows_only
def test_copy_and_move_a_slot_past_max_path(deep, monkeypatch):
    no_long_paths(monkeypatch)
    before = tree(deep)
    result = cs.copy_slot(deep, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    after = tree(deep)
    assert rf.save_name(after["Virtual Families4.ldw"]) == "Smith Two"
    assert cs.slot_used(after["Virtual Families0.ldw"], 4) is True
    logs = "Virtual Families 1 Patcher/Save 4/Logs/Family History/"
    assert after[logs + "Family History 1.txt"] == before[f"{ROOT1}/Logs/Family History/Family History 1.txt"]
    assert any(info.before_copy for info in sb.list_backups(deep))
    assert PREFIX not in repr(result)
    moved = ms.move_slot(deep, 2, 5, processes=Processes(), now=datetime(2026, 10, 31, 15, 0, 0))
    after = tree(deep)
    assert "Virtual Families2.ldw" not in after and rf.save_name(after["Virtual Families5.ldw"]) == "Jones"
    assert any(info.before_move for info in sb.list_backups(deep))
    assert PREFIX not in repr(moved)


@windows_only
def test_delete_a_slot_past_max_path(deep, monkeypatch):
    no_long_paths(monkeypatch)
    handed: list[Path] = []
    place = deep.parents[1] / "bin"

    def recycle(paths):
        """The Recycle Bin stand-in: it is handed the ordinary paths and moves each away."""
        for path in paths:
            assert PREFIX not in str(path) and L(path).exists()
            handed.append(Path(path))
            os.makedirs(L(place), exist_ok=True)
            os.rename(L(path), L(place / f"{len(handed)}-{Path(path).name}"))

    plan = ds.plan_delete(deep, 1)
    assert plan.name == "Smith" and plan.files
    menu = L(deep / "Virtual Families0.ldw").read_bytes()
    result = ds.delete_slot(deep, 1, processes=Processes(), now=NOW, expected=plan.signature(), recycle=recycle)
    # Every file here is past MAX_PATH, which the Recycle Bin cannot take: none is handed to it, every one stays
    # (never deleted for good), and the slot menu is left as it is, since the save is still there.
    assert handed == [] and result.recycled == [] and sorted(result.not_recycled) == sorted(plan.files)
    assert L(deep / "Virtual Families1.ldw").is_file() and L(deep / "Virtual Families0.ldw").read_bytes() == menu


@windows_only
def test_the_recycle_bin_refuses_a_path_it_cannot_take_and_touches_nothing(deep):
    import vf1_translations as tr
    save1 = deep / "Virtual Families1.ldw"

    def shell(_op):
        raise AssertionError("Windows' shell is never handed a path it cannot take")

    with pytest.raises(OSError) as raised:
        tr.recycle([save1], operation=shell)
    assert str(raised.value) == T("translations.recycle_too_long", "The Recycle Bin cannot take a path of 260 "
                                  "characters or more, so nothing was moved: {names}", names=save1.name)
    assert L(save1).is_file()


@windows_only
def test_a_file_the_recycle_bin_cannot_take_is_left_listed_and_logged(deep, monkeypatch):
    """Delete Player Slot as the Virtual Villagers patcher's: the file stays, never deleted for good; the message
    names the first 25 and "...and N more", the Run Log every one by its full path."""
    import vf1_translations as tr
    for n in range(30):                                                  # more than the message names
        path = deep / ROOT1 / "Logs" / "More" / f"note {n:02}.txt"
        os.makedirs(L(path.parent), exist_ok=True)
        L(path).write_bytes(b"kept")
    no_long_paths(monkeypatch)

    def shell(_op):
        raise AssertionError("Windows' shell is never handed a path it cannot take")

    plan = ds.plan_delete(deep, 1)
    before = tree(deep)
    result = ds.delete_slot(deep, 1, processes=Processes(), now=NOW, expected=plan.signature(),
                            recycle=lambda paths: tr.recycle(paths, operation=shell))
    assert result.recycled == [] and sorted(result.not_recycled) == sorted(plan.files) and len(plan.files) > 25
    assert result.problem == T("delete_slot.too_long_left", "{count} file(s) have a path of 260 characters or "
                               "more, which the Recycle Bin cannot take, so they were left where they are.",
                               count=len(plan.files))
    assert tree(deep) == before                                          # nothing moved, nothing deleted
    shown = ds.left_text(result).splitlines()
    assert shown[:25] == [f"  {p.relative_to(deep)}" for p in result.not_recycled[:25]]
    assert shown[25:] == [T("gui.and_more_indented", "  ...and {count} more", count=len(plan.files) - 25)]
    logged = ds.run_log_text(result)
    assert logged.startswith(T("delete_slot.run_log_partly", "Delete Player Slot: Save {slot} was only partly "
                               "deleted. {problem} {recycled} file(s) are in the Recycle Bin; {left} are still here:",
                               slot=1, problem=result.problem, recycled=0, left=len(plan.files)))
    assert all(f"\n  {p}\n" in logged for p in plan.files) and PREFIX not in logged
    gui = (Path(__file__).resolve().parents[1] / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    assert "self._append_log(delete_slot.run_log_text(result))" in gui and "delete_slot.left_text(result)" in gui


@windows_only
def test_a_long_file_never_holds_back_its_short_neighbors(save, monkeypatch):
    """A slot whose files are partly 260 characters or more: the short ones go to the Recycle Bin as usual (through
    the real recycle call, with a stand-in for Windows' shell), and only the long ones stay, listed and logged."""
    import ctypes
    import vf1_translations as tr
    folder = save
    nest = folder / ROOT1 / "Logs"
    while len(str(nest)) < 230:
        nest = nest / ("deep " + "d" * 30)
    long_files = [nest / f"a long note {n:02} {'x' * 24}.txt" for n in range(30)]
    for path in long_files:
        os.makedirs(L(path.parent), exist_ok=True)
        L(path).write_bytes(b"kept")
    assert all(lp.too_long(path) for path in long_files)
    no_long_paths(monkeypatch)
    handed: list[Path] = []
    place = folder.parent / "bin"

    def shell(reference):
        """SHFileOperationW's stand-in: moves every path of pFrom (double-NUL ended) into a temp "bin"."""
        at = reference._obj.pFrom
        while name := ctypes.wstring_at(at):
            at += (len(name) + 1) * ctypes.sizeof(ctypes.c_wchar)
            handed.append(Path(name))
            os.makedirs(L(place), exist_ok=True)
            os.rename(L(name), L(place / f"{len(handed)}-{Path(name).name}"))
        return 0

    plan = ds.plan_delete(folder, 1)
    short_files = [path for path in plan.files if not lp.too_long(path)]
    assert short_files and set(long_files) <= set(plan.files)
    result = ds.delete_slot(folder, 1, processes=Processes(), now=NOW, expected=plan.signature(),
                            recycle=lambda paths: tr.recycle(paths, operation=shell))
    assert handed and not any(lp.too_long(path) for path in handed)          # Windows is never handed a long one
    assert sorted(result.recycled) == sorted(short_files) and not any(L(path).exists() for path in short_files)
    assert sorted(result.not_recycled) == sorted(long_files)
    assert all(L(path).read_bytes() == b"kept" for path in long_files)       # left, never deleted for good
    assert result.problem == T("delete_slot.too_long_left", "{count} file(s) have a path of 260 characters or "
                               "more, which the Recycle Bin cannot take, so they were left where they are.",
                               count=30)
    shown = ds.left_text(result).splitlines()
    assert len(shown) == 26 and shown[-1].endswith("...and 5 more")
    logged = ds.run_log_text(result)
    assert all(f"\n  {path}\n" in logged for path in long_files) and PREFIX not in logged


def test_the_message_names_25_files_then_how_many_more(tmp_path):
    for count, more in ((25, None), (26, 1), (40, 15)):
        result = ds.DeleteResult(tmp_path, 1, "Smith", not_recycled=[tmp_path / f"file {n}" for n in range(count)])
        lines = ds.left_text(result).splitlines()
        assert lines[:25] == [f"  file {n}" for n in range(min(count, 25))]
        assert lines[25:] == ([] if more is None else [T("gui.and_more_indented", "  ...and {count} more", count=more)])


@windows_only
def test_the_repair_backup_past_max_path(deep, monkeypatch):
    from test_log_tools import Processes as Closed, fixture_save, with_value
    monkeypatch.setattr(lt, "KINDS", tuple(k for k in lt.KINDS if not k.addition))
    data = with_value(fixture_save(), 0, 0x0C, 150)           # a health past its range: Reset values repairs it
    L(deep / "Virtual Families1.ldw").write_bytes(data)
    no_long_paths(monkeypatch)
    assert "reset_values" in {r.id for r in lt.check(deep, 1).repairs}
    result = lt.repair(deep, 1, {"reset_values"}, processes=Closed(), now=NOW)
    assert [r.id for r in result.done] == ["reset_values"]
    assert L(deep / "Virtual Families1.ldw").read_bytes() != data
    backups = sb.list_backups(deep)
    assert len(backups) == 1 and backups[0].before_repair
    assert L(sb.backup_contents(backups[0].path)[Path("Virtual Families1.ldw")]).is_file()
    assert PREFIX not in str(backups[0].path)
    assert "reset_values" not in {r.id for r in lt.check(deep, 1).repairs}


@windows_only
@pytest.mark.parametrize("where", ["save", "deep"])
def test_no_returned_path_is_in_the_prefixed_form(where, request, monkeypatch):
    """Copy, move, back up and restore: every path they return or keep is the ordinary one, short folder or deep."""
    folder = request.getfixturevalue(where)
    no_long_paths(monkeypatch)
    at = [datetime(2026, 10, 31, 15, n, 0) for n in range(5)]
    backup = sb.back_up_save_folder(folder, processes=Processes(), now=at[0])
    results = [backup, sb.list_backups(folder),
               cs.copy_slot(folder, 1, 4, "Smith Two", processes=Processes(), now=at[1]),
               ms.move_slot(folder, 2, 5, processes=Processes(), now=at[2])]
    L(folder / "Virtual Families1.ldw").write_bytes(b"changed since")
    results += [sb.restore_backup(folder, backup.backup_folder, slot=1, processes=Processes(), now=at[3]),
                sb.list_backups(folder), ds.plan_delete(folder, 4), list(lp.iterdir(folder)),
                list(lp.rglob(folder, "*.ldw")), lp.resolve(folder)]
    assert prefixed(results) == []
    assert prefixed([Path(PREFIX + "C:\\a"), {"k": "//?/C:/a"}]) == [PREFIX + "C:\\a", "//?/C:/a"]   # it does look


# ------------------------------------------------------------------ short paths: as before


def test_short_paths_read_and_show_as_before(save, monkeypatch):
    no_long_paths(monkeypatch)                     # never bites a short path
    result = sb.back_up_save_folder(save, processes=Processes(), now=NOW)
    assert result.backup_folder == save / sb.BACKUPS_FOLDER / "Backup 2026-10-31 14-05-09"
    assert [info.path for info in sb.list_backups(save)] == [result.backup_folder]
    assert sorted(lp.iterdir(save)) == sorted(save.iterdir())
    assert cs.slot_files(save, 1) and all(not p.is_absolute() for p in cs.slot_files(save, 1))
    missing = save.parent / "Not There"
    with pytest.raises(sb.BackupError) as raised:
        sb.copy_save_folder(missing)
    assert str(raised.value) == f"The save folder does not exist: {missing}"
    # An error quoting a path in its \\?\ form reads in the ordinary form in every window line.
    error = FileNotFoundError(2, "The system cannot find the file specified", str(L(missing)))
    line = T("test.long_paths_error", "It failed ({error}).", error=error)
    assert line == f"It failed ({FileNotFoundError(2, 'The system cannot find the file specified', str(missing))})."
