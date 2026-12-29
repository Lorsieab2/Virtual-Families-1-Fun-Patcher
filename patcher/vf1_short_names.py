"""Move Files to Save Folders: the patcher's files in a save folder, moved to their short names (so a deep
save folder's files no longer run past Windows' path limit; docs/per-save-folders.md has the table and the rules).

    <save folder>\\Virtual Families 1 Patcher Data\\Children\\Virtual Families3.ldw.dat   ->  Patcher\\Save 3\\Children.dat
    <save folder>\\Virtual Families 1 Patcher\\Save 3\\Logs\\Family History\\Family History 1.txt
                                                                           ->  Patcher\\Save 3\\Logs\\History 1.txt

The patcher runs it when it patches a game and from "Move Files to Save Folders..." (Tools). It is the only thing that
makes a save folder's "Patcher" folder, and that folder is what turns the short names on for every reader and writer
(vf1_save_layout.in_use, native/common/save_route.h).

Nothing is ever lost:
    * It is refused (Refused, nothing changed) while the game runs, and while any installed copy that uses the save folder
      has a DLL that does not know the short names (old_dlls: the routing marker, version 2): that DLL would not find a
      moved file. Everything then stays where that DLL looks.
    * The whole save folder is backed up first ("<date> Before Tidy").
    * Every file is copied, read back and compared byte for byte, and keeps its times; only when every copy is right do
      the old ones go, each only while it still has the bytes that were copied.
    * A file kept in several places (an older patch wrote after a move): the one the game reads gets the short name; the
      others go only when the backup holds the same bytes.
    * A file whose short place is behind a link stays where it is (nothing is ever written through a link).
    * Any failure puts everything back. Stopped halfway (the computer turned off), every file is still found: each reader
      takes a file from the place that has it, and the next run goes on.
The game's own files, the Backups folder and any file that is not the patcher's are never touched.
"""
from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_long_paths as lp
import vf1_save_backup as save_backup
import vf1_save_folder as save_folders
import vf1_save_layout as layout
from vf1_window_text import T

MARKER = b"Virtual Families 1 per-save routing, version 2"       # native/common/save_route.h vf1_route_marker
# Every DLL that reads or writes a file of the patcher's in the save folder: each must have the marker.
# (vf1numbers.dll writes only the file vf1last.dll names.)
DLLS = ("vf1fun.dll", "vf1gender.dll", "vf1headlook.dll", "vf1kids.dll", "vf1last.dll", "vf1likes.dll", "vf1logs.dll",
        "vf1origlook.dll", "vf1revive.dll", "vf1skin.dll", "vf1slots.dll", "vf1stats.dll",
        "vf1text.dll")


class MoveError(Exception):
    """A move that failed, with a reason a player can read; everything was put back."""


class Refused(MoveError):
    """A move that was not started; nothing was changed."""


# ---------------------------------------------------------------------------------------------- the installed copies
def installed_copies(folders) -> list[Path]:
    """The game folders among ``folders``, and directly in one of them, that hold the patcher's files."""
    found: dict[str, Path] = {}
    for folder in folders:
        if not folder or not str(folder).strip():
            continue
        folder = Path(folder)
        try:
            inside = [p for p in lp.iterdir(folder) if lp.long_path(p).is_dir() and not lp.is_link(p)]
        except OSError:
            continue
        for place in [folder, *inside]:
            if lp.long_path(place / save_folders.PATCHER_FILES_FOLDER).is_dir():
                found.setdefault(os.path.normcase(str(place)), place)
    return list(found.values())


def copies_using(save_folder: Path, copies, documents: Path | None = None) -> list[Path]:
    """Those of the installed ``copies`` with a game that saves in ``save_folder`` (its own name, or a save folder the
    player picked for it: vf1_save_folder.save_folder_for)."""
    wanted = os.path.normcase(os.path.normpath(lp.shown_path(save_folder)))
    out = []
    for copy in copies:
        try:
            exes = [p for p in lp.iterdir(copy) if p.suffix.casefold() == ".exe"]
        except OSError:
            continue
        for exe in exes:
            if save_folders.exe_stem(exe).casefold() != Path(save_folder).name.casefold():
                continue
            try:
                place = save_folders.save_folder_for(exe, documents)
            except (save_folders.SaveRootError, OSError):
                place = None                    # its choice cannot be read: it may save here
            if place is None or os.path.normcase(os.path.normpath(lp.shown_path(place))) == wanted:
                out.append(copy)
                break
    return out


def old_dlls(copy: Path) -> list[Path]:
    """The DLLs of the installed ``copy`` that do not know the short names (or cannot be read, so nobody can tell)."""
    out = []
    for name in DLLS:
        path = Path(copy) / save_folders.PATCHER_FILES_FOLDER / name
        try:
            data = lp.long_path(path).read_bytes()
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            data = b""
        if MARKER not in data:
            out.append(path)
    return out


# ---------------------------------------------------------------------------------------------- the plan
@dataclass
class Move:
    old: Path                          # where the file is (relative to the save folder)
    new: Path                          # its short name
    others: list[Path] = field(default_factory=list)      # older copies of the same file, not the one the game reads


@dataclass
class Plan:
    folder: Path
    moves: list[Move] = field(default_factory=list)
    links: list[tuple[Path, Path]] = field(default_factory=list)      # (file left where it is, the link on its way)

    @property
    def nothing(self) -> bool:
        return not self.moves


def plan(folder: Path) -> Plan:
    """What moving ``folder``'s files would do; nothing is written."""
    folder = Path(folder)
    out = Plan(folder)
    same: dict[str, list[Path]] = {}
    for relative in save_backup.files_to_back_up(folder):
        short = layout.short(relative)
        if short is not None:
            same.setdefault(str(short).casefold(), []).append(relative)
    for copies in same.values():
        long = [p for p in copies if not layout.is_short(p)]
        if not long:
            continue
        new = layout.short(long[0])
        link = layout.link_in_the_way(folder / new)
        if link is not None:
            out.links += [(p, link) for p in long]
            continue
        best = max(copies, key=lambda p: layout.copy_rank(folder, p, folder / p))
        out.moves.append(Move(best, new, [p for p in copies if p != best]))
    out.moves.sort(key=lambda m: str(m.new).casefold())
    return out


# ---------------------------------------------------------------------------------------------- the move
@dataclass
class MoveResult:
    folder: Path
    moved: list[tuple[Path, Path]] = field(default_factory=list)
    set_aside: list[Path] = field(default_factory=list)   # other copies taken away; the backup holds them
    links: list[tuple[Path, Path]] = field(default_factory=list)
    backup: Path | None = None
    turned_on: bool = False                               # the save folder uses the short names since this run

    def log_lines(self) -> list[str]:
        """The Run Log's lines (English, as the log is), one a file."""
        lines = [f"Move Files to Save Folders: {old} -> {new}" for old, new in self.moved]
        lines += [f"Move Files to Save Folders: {old} was an older copy of the same file; it is in the backup "
                  f"{self.backup.name if self.backup else ''}." for old in self.set_aside]
        lines += [f"Move Files to Save Folders: {old} was left where it is: {link} is a link (a junction or a symbolic "
                  "link) to another place, and nothing is ever written through a link." for old, link in self.links]
        return lines


def _bytes(path: Path) -> bytes:
    return lp.long_path(path).read_bytes()


def _copy(source: Path, target: Path, made: list[Path]) -> None:
    """``target`` made (or replaced) with ``source``'s bytes and times, through a temporary file, and read back."""
    data = _bytes(source)
    kept = lp.long_path(source).stat()
    _make_folder(target.parent, made)
    temp = lp.temporary_beside(target)
    try:
        with open(lp.long_path(temp), "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.utime(lp.long_path(temp), ns=(kept.st_atime_ns, kept.st_mtime_ns))
        os.replace(lp.long_path(temp), lp.long_path(target))
    finally:
        lp.long_path(temp).unlink(missing_ok=True)
    if _bytes(target) != data or _bytes(source) != data:
        raise OSError(T("short_names.not_read_back", "{file} did not read back as copied", file=target))


def _make_folder(folder: Path, made: list[Path]) -> None:
    missing = []
    while not lp.long_path(folder).is_dir():
        missing.append(folder)
        folder = folder.parent
    for place in reversed(missing):
        lp.long_path(place).mkdir()
        made.append(place)


def _delete(path: Path) -> None:
    try:
        lp.long_path(path).unlink()
    except PermissionError:
        if not lp.long_path(path).exists() or os.access(lp.long_path(path), os.W_OK):
            raise                                           # held by another program, not read-only
        os.chmod(lp.long_path(path), stat.S_IWRITE | stat.S_IREAD)
        lp.long_path(path).unlink()


def _remove_empty(root: Path) -> None:
    if lp.is_link(root) or not lp.long_path(root).is_dir():
        return
    for place in sorted((d for d, _dirs, _files in lp.walk(root)), key=lambda d: -len(d.parts)):
        try:
            lp.long_path(place).rmdir()                     # only an empty one goes
        except OSError:
            pass


def _refuse_running(folder: Path, processes) -> None:
    exe = save_backup.game_exe_name(folder)
    try:
        running = processes.find(exe)
    except (OSError, save_backup.BackupError) as exc:
        raise Refused(T("short_names.not_checked", "Could not check whether {exe} is running, so nothing was moved "
                        "({error}).", exe=exe, error=exc)) from exc
    if running:
        raise Refused(T("short_names.running", "{exe} is running. Quit the game first: it has these files in use. "
                        "Nothing was moved.", exe=exe))


def refuse_old_copies(folder: Path, copies, documents: Path | None = None) -> None:
    """Refused when an installed copy that saves in ``folder`` has a DLL that does not know the short names."""
    for copy in copies_using(folder, copies, documents):
        old = old_dlls(copy)
        if old:
            raise Refused(T("short_names.old_copy", "The game in {copy} uses this save folder too, and it was patched "
                            "before the short file names ({files}), so it would not find the moved files. Patch it "
                            "again with this patcher, then move the files. Nothing was moved.", copy=lp.shown_path(copy),
                            files=", ".join(p.name for p in old)))


def move(folder: Path, copies=(), processes=None, now: datetime | None = None,
         documents: Path | None = None) -> MoveResult:
    """Move every file of the patcher's in save folder ``folder`` to its short name, and have the save folder use the
    short names from now on. ``copies``: the installed game folders the patcher knows (installed_copies)."""
    import vf1_last_names
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    _refuse_running(folder, controller)
    refuse_old_copies(folder, copies, documents)
    top = folder / layout.SHORT
    if os.path.lexists(lp.long_path(top)) and not layout.in_use(folder):
        raise Refused(T("short_names.in_the_way", "{place} is a file or a link, not a folder of the patcher's. Move it "
                        "away, then try again. Nothing was moved.", place=lp.shown_path(top)))
    result = MoveResult(folder)
    made: list[Path] = []
    backup = None
    if plan(folder).nothing:
        todo = plan(folder)
    else:
        try:
            backup = save_backup.copy_save_folder(folder, now, suffix=save_backup.BEFORE_SHORT_NAMES)
            result.backup = backup.backup_folder
        except save_backup.BackupError as exc:
            raise Refused(T("short_names.backup_failed", "The backup before moving failed, so nothing was moved. "
                            "{error}", error=exc)) from exc
        _refuse_running(folder, controller)                 # the backup took a moment
        todo = plan(folder)
    result.links = todo.links
    stored = save_backup.backup_contents(result.backup) if result.backup else {}
    rematched = backup.unpaused_bytes if backup else {}       # a Children file the backup matched to its Paused save
    copied: list[tuple[Move, bytes | None, tuple[int, int] | None]] = []     # a move, what its short place held
    gone: list[tuple[Path, Path, bytes, tuple[int, int]]] = []               # deleted: where, from what, bytes, times
    notes: list = []
    try:
        if not layout.in_use(folder):
            _make_folder(top, made)
            result.turned_on = True
        for m in todo.moves:
            if m.old == m.new:
                continue
            before = None
            times = None
            if lp.long_path(folder / m.new).is_file():
                before = _bytes(folder / m.new)
                info = lp.long_path(folder / m.new).stat()
                times = (info.st_atime_ns, info.st_mtime_ns)
                _in_the_backup(stored, rematched, m.new, before)
            copied.append((m, before, times))
            _copy(folder / m.old, folder / m.new, made)
        # vf1last.dll's note names a new family's fresh file by its whole path: the short one from now on.
        notes = vf1_last_names.shorten_note(folder)
        for m in todo.moves:
            for old in ([m.old] if m.old != m.new else []) + [p for p in m.others if p != m.new]:
                data = _bytes(folder / old)
                if old == m.old:
                    if data != _bytes(folder / m.new):
                        raise OSError(T("short_names.changed", "{file} changed while the files were being moved",
                                        file=old))
                else:
                    _in_the_backup(stored, rematched, old, data)
                info = lp.long_path(folder / old).stat()
                gone.append((old, m.new, data, (info.st_atime_ns, info.st_mtime_ns)))
                _delete(folder / old)
                if old == m.old:
                    result.moved.append((old, m.new))
                else:
                    result.set_aside.append(old)
            if m.old == m.new:
                continue
            if m.new in m.others:
                result.set_aside.append(m.new)
    except (OSError, MoveError) as exc:
        problems = vf1_last_names.restore_notes(notes) + _undo(folder, copied, gone, made)
        if problems:
            raise MoveError(T("short_names.not_put_back", "The files could not be moved ({error}), and these could not "
                              "be put back: {files}. They are all in the backup {backup}.", error=exc,
                              files="; ".join(problems), backup=result.backup)) from exc
        raise MoveError(T("short_names.put_back", "The files could not be moved ({error}). Every file was put back as "
                          "it was. If another program has a file open, close it and try again.", error=exc)) from exc
    for old_top in layout.long_folders():
        _remove_empty(folder / old_top)
    return result


def _in_the_backup(stored: dict[Path, Path], rematched: dict[Path, bytes], relative: Path, data: bytes) -> None:
    """A copy that is about to go or be replaced is in the backup, byte for byte (or as the backup matched it to its
    Paused copy of the save); else the move stops."""
    kept = stored.get(relative)
    if kept is None or data not in (_bytes(kept), rematched.get(relative)):
        raise OSError(T("short_names.not_in_backup", "{file} is not in the backup as it is now", file=relative))


def _undo(folder: Path, copied, gone, made: list[Path]) -> list[str]:
    """Every deleted file written back, then every short copy taken away (or put back as it was), then the folders."""
    problems: list[str] = []
    for old, _new, data, times in reversed(gone):
        path = folder / old
        try:
            if not lp.long_path(path).is_file():
                _write_back(path, data, times)
        except OSError as exc:
            problems.append(f"{old}: {exc}")
    if problems:
        return problems                                     # the short copies stay: they are what is left of the files
    for m, before, times in reversed(copied):
        path = folder / m.new
        try:
            if before is not None:
                _write_back(path, before, times)
            else:
                lp.long_path(path).unlink(missing_ok=True)
        except OSError as exc:
            problems.append(f"{m.new}: {exc}")
    for place in reversed(made):
        try:
            lp.long_path(place).rmdir()
        except OSError:
            pass
    return problems


def _write_back(path: Path, data: bytes, times: tuple[int, int]) -> None:
    lp.long_path(path.parent).mkdir(parents=True, exist_ok=True)
    lp.long_path(path).write_bytes(data)
    os.utime(lp.long_path(path), ns=times)
    if _bytes(path) != data:
        raise OSError(T("short_names.not_read_back", "{file} did not read back as copied", file=path))


def start_short(folder: Path) -> bool:
    """A save folder with nothing in it yet (or not there): the short names from the start. Called when a game is
    patched, after refuse_old_copies. True when it was turned on."""
    folder = Path(folder)
    if os.path.lexists(lp.long_path(folder / layout.SHORT)) or lp.link_in_the_way(folder.parent, [folder]) is not None:
        return False
    lp.long_path(folder / layout.SHORT).mkdir(parents=True)
    return True


def when_patching(folder: Path, copies, processes=None, documents: Path | None = None) -> MoveResult:
    """The move the patcher makes for a game it has just patched: its save folder ``folder`` uses the short names from
    now on (a new one from its first save)."""
    if not lp.long_path(Path(folder)).is_dir():
        refuse_old_copies(folder, copies, documents)
        return MoveResult(Path(folder), turned_on=start_short(folder))
    return move(folder, copies, processes, documents=documents)
