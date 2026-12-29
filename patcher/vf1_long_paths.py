"""Extended-length paths (the \\\\?\\ form) for every file operation of the patcher and its save tools.

Ported from the Virtual Villagers Fun Patcher (src/vv_long_paths.py; its patcher_files.long_path). Windows refuses a
path of 260 characters or more (MAX_PATH) unless long paths are turned on for the whole machine (LongPathsEnabled),
which most players' machines do not. The patcher's own folders can pass it (an unzip folder
deep under the OneDrive Desktop, a backup's "files\\..." copy), and so can a save folder: a save root picked deep
(Save Folder), a slot's logs under "Virtual Families 1 Patcher\\Save <N>", and every file of a Back Up Saves
backup, one "Backups\\Backup <date> (...)" folder deeper than the file it copies.

Every read, write, listing, copy, move and delete goes through long_path: Windows' extended-length form
("\\\\?\\C:\\...", "\\\\?\\UNC\\server\\share\\..." for a network path), which every file API takes at any length
whatever the setting. Only the file-system call gets it: a path shown to the player, written into a log or kept in a
result stays in its ordinary form (shown_path, plain_path), and iterdir / glob / rglob / resolve hand back ordinary
paths. Every path gets the prefix, whatever its length (the Virtual Villagers patcher's rule, src/patcher_files.py
long_path). Off Windows long_path is the path itself.

Links (is_link, walk, copy_tree, remove_tree): a junction or a symbolic link inside a save folder, a backup or any
other folder the patcher walks is never entered, copied, moved or deleted through: it can point anywhere (outside the
save folder, at another drive, at its own parent, making a loop). os.path.islink and Path.is_symlink do not see a
directory junction on Windows, and os.walk, Path.rglob and shutil.copytree all walk into one, so every walk of the
patcher goes through these instead (the Fish and Plant Tycoon Fix Patcher's rule, its commit 287c1ee).
"""
from __future__ import annotations

import fnmatch
import os
import shutil
import stat
import uuid
from pathlib import Path
from typing import Callable, Iterable, Iterator

LIMIT = 259                       # the longest path Windows takes without long paths turned on
LONG_PREFIX = "\\\\?\\"
LONG_UNC_PREFIX = "\\\\?\\UNC\\"


def long_path(path: "str | os.PathLike[str]") -> Path:
    """``path`` as Windows opens it at any length: made absolute, with the \\\\?\\ prefix (\\\\?\\UNC\\ for a
    network path). Unchanged when already prefixed (or a \\\\.\\ device path), and off Windows. For the
    file-system call only, never a path shown or logged."""
    if os.name != "nt":
        return Path(path)
    text = os.fspath(path)
    if text.startswith(LONG_PREFIX) or text.startswith("\\\\.\\"):
        return Path(text)
    text = os.path.abspath(text)
    if text.startswith("\\\\"):
        return Path(LONG_UNC_PREFIX + text[2:])
    return Path(LONG_PREFIX + text)


def plain_path(path: "str | os.PathLike[str]") -> Path:
    """``path`` without long_path's prefix: the form shown to the player and written into the logs."""
    text = os.fspath(path)
    if text.startswith("//?/"):                  # the form pathlib's repr() and as_posix() show
        text = text.replace("/", "\\")
    if text.startswith(LONG_UNC_PREFIX):
        return Path("\\\\" + text[len(LONG_UNC_PREFIX):])
    if text.startswith(LONG_PREFIX):
        return Path(text[len(LONG_PREFIX):])
    return Path(text)


def too_long(path: "str | os.PathLike[str]") -> bool:
    """Would Windows refuse ``path`` (its absolute form) without long paths turned on?"""
    return len(os.path.abspath(os.fspath(plain_path(path)))) > LIMIT


def shown_path(value: object) -> str:
    """``value`` (a path, an error, or any text holding paths) as text without the \\\\?\\ prefix long_path adds.

    Also the prefix as repr() writes it, with its backslashes doubled, as an OSError's message quotes its path, and
    pathlib's own "//?/" form (a Path's repr() and as_posix())."""
    text = os.fspath(value) if isinstance(value, (str, os.PathLike)) else str(value)
    for prefix, plain in ((LONG_UNC_PREFIX.replace("\\", "\\\\"), "\\\\\\\\"), (LONG_PREFIX.replace("\\", "\\\\"), ""),
                          (LONG_UNC_PREFIX, "\\\\"), (LONG_PREFIX, ""), ("//?/UNC/", "//"), ("//?/", "")):
        text = text.replace(prefix, plain)
    return text


def resolve(path: "str | os.PathLike[str]") -> Path:
    """Path(path).resolve() that also works past MAX_PATH, in the ordinary form."""
    return plain_path(long_path(path).resolve())


FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
NAME_SURROGATE_BIT = 0x20000000     # a reparse tag naming another place: a symbolic link, a junction (mount point)


def _stat_is_link(info: os.stat_result) -> bool:
    attributes = getattr(info, "st_file_attributes", None)
    if attributes is None:                       # off Windows: only a symbolic link names another place
        return stat.S_ISLNK(info.st_mode)
    return bool(attributes & FILE_ATTRIBUTE_REPARSE_POINT) and bool(getattr(info, "st_reparse_tag", 0)
                                                                     & NAME_SURROGATE_BIT)


def temporary_beside(path: "str | os.PathLike[str]") -> Path:
    """A new short name for a temporary file in ``path``'s folder ("~<8 hex digits>.tmp", 13 characters whatever the
    file's own name is): the longest path a tool makes is then never a temporary file's."""
    return Path(path).with_name(f"~{uuid.uuid4().hex[:8]}.tmp")


def is_link(path: "str | os.PathLike[str] | os.DirEntry[str]") -> bool:
    """Whether ``path`` is a link to another place: a symbolic link (to a file or a folder) or a directory junction.

    On Windows a path is a link when its own attributes (os.lstat, never following it) have
    FILE_ATTRIBUTE_REPARSE_POINT (0x400) and its reparse tag has the name-surrogate bit (0x20000000): symbolic links
    (IO_REPARSE_TAG_SYMLINK) and junctions (IO_REPARSE_TAG_MOUNT_POINT) both, while a OneDrive placeholder, a
    deduplicated file or any other reparse point that stands for its own data is not one. os.path.islink and
    Path.is_symlink miss a junction; os.path.isjunction (Python 3.12+) misses a symbolic link; this rule covers both
    on every Python since 3.8. Off Windows it is os.path.islink. An os.DirEntry from os.scandir is answered from its
    own data. A path that does not exist (or cannot be read) is not a link."""
    try:
        if isinstance(path, os.DirEntry):
            return _stat_is_link(path.stat(follow_symlinks=False))
        if os.name != "nt":
            return os.path.islink(path)
        return _stat_is_link(os.lstat(long_path(path)))
    except (OSError, ValueError):
        return False


def unlink_link(path: "str | os.PathLike[str]") -> None:
    """Remove the link ``path`` itself, never anything in the place it names: a link to a folder (a junction, a
    folder's symbolic link) with os.rmdir, any other with os.unlink. Raises OSError as they do."""
    target = long_path(path)
    attributes = getattr(os.lstat(target), "st_file_attributes", 0)
    if attributes & FILE_ATTRIBUTE_DIRECTORY:
        os.rmdir(target)
    else:
        os.unlink(target)


def _note(links: "list[Path] | None", path: "str | os.PathLike[str]") -> None:
    if links is not None:
        links.append(plain_path(path))


def walk(root: "str | os.PathLike[str]", links: "list[Path] | None" = None,
         onerror: "Callable[[Path, OSError], None] | None" = None) -> Iterator[tuple[Path, list[str], list[str]]]:
    """os.walk(root) (top-down) at any length that never enters a link: (folder, its folders' names, its files'
    names), each folder an ordinary path under ``root`` as given. A link inside (a junction, a symbolic link to a
    folder or a file) is in neither list: it is skipped, its path added to ``links`` (when given) for the caller's
    log, so nothing it names is ever listed, read, copied or deleted, and a link to its own parent cannot loop.
    ``root`` itself is listed as the caller names it (a save folder the player keeps on another drive through a
    junction is still theirs); a caller that must not enter a linked root checks is_link first. As os.walk, the
    caller may remove names from the folders' list to skip them, and a folder that cannot be listed is skipped
    (`onerror`, when given, is told of it first: it may raise)."""
    base = Path(root)
    pending = [base]
    while pending:
        folder = pending.pop()
        try:
            with os.scandir(long_path(folder)) as scan:
                entries = list(scan)
        except OSError as exc:
            if onerror is not None:
                onerror(folder, exc)
            continue
        folders: list[str] = []
        files: list[str] = []
        for entry in entries:
            if is_link(entry):
                _note(links, folder / entry.name)
                continue
            try:
                is_folder = entry.is_dir(follow_symlinks=False)
            except OSError:
                is_folder = False
            (folders if is_folder else files).append(entry.name)
        yield folder, folders, files
        pending.extend(folder / name for name in reversed(folders))


def files_under(root: "str | os.PathLike[str]", links: "list[Path] | None" = None,
                onerror: "Callable[[Path, OSError], None] | None" = None) -> list[Path]:
    """Every file under ``root`` (walk: no link is entered or listed), relative to it, in walk's order."""
    base = Path(root)
    return [folder.relative_to(base) / name for folder, _folders, files in walk(base, links, onerror)
            for name in files]


def skip_links(links: "list[Path] | None" = None) -> Callable[[str, list[str]], set[str]]:
    """An ``ignore`` for shutil.copytree that leaves out every link (each added to ``links``): the copy holds nothing
    for it, never the files it names. copytree(symlinks=True) is not enough: it copies a junction's contents."""
    def ignore(folder: str, names: list[str]) -> set[str]:
        out = set()
        for name in names:
            if is_link(os.path.join(folder, name)):
                _note(links, os.path.join(folder, name))
                out.add(name)
        return out
    return ignore


def copy_tree(source: "str | os.PathLike[str]", destination: "str | os.PathLike[str]",
              links: "list[Path] | None" = None, ignore=None, **options) -> None:
    """shutil.copytree(source, destination) at any length that copies every link as nothing (skip_links); ``ignore``
    (copytree's) still applies. ``source`` itself is copied as the caller names it (as walk)."""
    drop = skip_links(links)

    def both(folder: str, names: list[str]) -> set[str]:
        return drop(folder, names) | set(ignore(folder, names) if ignore is not None else ())

    shutil.copytree(long_path(source), long_path(destination), ignore=both, **options)


def remove_tree(path: "str | os.PathLike[str]", links: "list[Path] | None" = None, onexc=None,
                ignore_errors: bool = False) -> None:
    """shutil.rmtree(path) at any length that never deletes through a link: a link inside is removed itself
    (unlink_link: only the link, never anything in the place it names) and added to ``links``; ``path`` itself a link
    is only unlinked. ``onexc(function, path, error)`` as shutil.rmtree's (Python 3.12+): called for each failure
    (it may clear a read-only attribute and call ``function(path)`` again), else the failure is raised;
    ``ignore_errors``: every failure is ignored (shutil.rmtree's)."""
    def failed(function, where: str, error: OSError) -> None:
        if ignore_errors:
            return
        if onexc is None:
            raise error
        onexc(function, where, error)

    top = long_path(path)
    if is_link(top):
        _note(links, path)
        try:
            unlink_link(top)
        except OSError as error:
            failed(unlink_link, os.fspath(top), error)
        return

    def clear(folder: str) -> None:
        try:
            with os.scandir(folder) as scan:
                entries = list(scan)
        except OSError as error:
            failed(os.scandir, folder, error)
            return
        for entry in entries:
            if is_link(entry):
                _note(links, entry.path)
                function = unlink_link
            else:
                try:
                    is_folder = entry.is_dir(follow_symlinks=False)
                except OSError:
                    is_folder = False
                if is_folder:
                    clear(entry.path)
                function = os.rmdir if is_folder else os.unlink
            try:
                function(entry.path)
            except FileNotFoundError:
                pass
            except OSError as error:
                failed(function, entry.path, error)

    clear(os.fspath(top))
    try:
        os.rmdir(top)
    except FileNotFoundError:
        pass
    except OSError as error:
        failed(os.rmdir, os.fspath(top), error)


def link_on_the_way(root: "str | os.PathLike[str]", relative: "str | os.PathLike[str]") -> Path | None:
    """The first link (is_link) among the folders from ``root`` down to ``root / relative`` (that path itself
    included), as an ordinary path; None when there is none. A file written there would land in the place a link
    names, outside ``root``."""
    current = Path(root)
    for part in Path(relative).parts:
        current = current / part
        if is_link(current):
            return current
    return None


def link_in_the_way(root: "str | os.PathLike[str]", paths: "Iterable[str | os.PathLike[str]]") -> Path | None:
    """The first link (link_on_the_way) on the way from ``root`` down to any of ``paths`` (each file itself
    included); None when there is none. A path outside ``root`` is not looked at, and ``root`` itself is the caller's.
    A tool that rewrites several files bound to one save looks before it writes any: one written through a link
    would land outside ``root``, and one skipped would leave the others disagreeing with it."""
    base = Path(root)
    for path in paths:
        try:
            relative = Path(path).relative_to(base)
        except ValueError:
            continue
        link = link_on_the_way(base, relative)
        if link is not None:
            return link
    return None


def iterdir(folder: "str | os.PathLike[str]") -> Iterator[Path]:
    """Path(folder).iterdir() at any length: each entry as an ordinary path under ``folder`` as given. The folder is
    listed at once, so a folder that cannot be listed raises its OSError here."""
    base = Path(folder)
    return iter([base / entry.name for entry in long_path(folder).iterdir()])


def glob(folder: "str | os.PathLike[str]", pattern: str) -> Iterator[Path]:
    """Path(folder).glob(pattern) at any length, each match as an ordinary path under ``folder`` as given."""
    base = Path(folder)
    root = long_path(folder)
    return iter([base / found.relative_to(root) for found in root.glob(pattern)])


def rglob(folder: "str | os.PathLike[str]", pattern: str, links: "list[Path] | None" = None) -> Iterator[Path]:
    """Path(folder).rglob(pattern) at any length (``pattern`` matched against each name, without case on Windows),
    each match as an ordinary path under ``folder`` as given, that never enters a link (walk): no link, nor anything
    in the place it names, is listed; each is added to ``links`` when given."""
    found: list[Path] = []
    for here, folders, files in walk(folder, links):
        found.extend(here / name for name in folders + files if fnmatch.fnmatch(name, pattern))
    return iter(found)
