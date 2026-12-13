"""Extended-length paths (the \\\\?\\ form) for every file operation of the patcher and its save tools.

Ported from the Virtual Villagers Fun Patcher (src/vv_long_paths.py; its patcher_files.long_path). Windows refuses a
path of 260 characters or more (MAX_PATH) unless long paths are turned on for the whole machine (LongPathsEnabled),
which most players' machines do not. The patcher's own folders can pass it (an unzip folder deep under
OneDrive\\Desktop, a backup's "files\\..." copy), and so can a save folder: a save root picked deep (Save Folder), a
slot's logs under "Virtual Families 1 Patcher\\Save <N>", and every file of a Back Up Saves backup, one
"Backups\\Backup <date> (...)" folder deeper than the file it copies.

Every read, write, listing, copy, move and delete goes through long_path: Windows' extended-length form
("\\\\?\\C:\\...", "\\\\?\\UNC\\server\\share\\..." for a network path), which every file API takes at any length
whatever the setting. Only the file-system call gets it: a path shown to the player, written into a log or kept in a
result stays in its ordinary form (shown_path, plain_path), and iterdir / glob / rglob / resolve hand back ordinary
paths. Off Windows long_path is just the absolute path.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterator

LONG_PREFIX = "\\\\?\\"
LONG_UNC_PREFIX = "\\\\?\\UNC\\"


def long_path(path: "str | os.PathLike[str]") -> Path:
    """``path`` made absolute, in the \\\\?\\ form on Windows (\\\\?\\UNC\\ for a network path). Idempotent;
    elsewhere just absolute. For the file-system call only, never a path shown or logged."""
    text = os.fspath(path)
    if sys.platform != "win32":
        return Path(os.path.abspath(text))
    if text.startswith(LONG_PREFIX):
        return Path(text)
    text = os.path.abspath(text)
    if text.startswith("\\\\"):
        return Path(LONG_UNC_PREFIX + text[2:])
    return Path(LONG_PREFIX + text)


def plain_path(path: "str | os.PathLike[str]") -> Path:
    """``path`` without long_path's prefix: the form shown to the player and written into the logs."""
    text = os.fspath(path)
    if text.startswith(LONG_UNC_PREFIX):
        return Path("\\\\" + text[len(LONG_UNC_PREFIX):])
    if text.startswith(LONG_PREFIX):
        return Path(text[len(LONG_PREFIX):])
    return Path(text)


def shown_path(value: object) -> str:
    """``value`` (a path, an error, or any text holding paths) as text without the \\\\?\\ prefix long_path adds.

    Also the prefix as repr() writes it, with its backslashes doubled, as an OSError's message quotes its path."""
    text = os.fspath(value) if isinstance(value, (str, os.PathLike)) else str(value)
    for prefix, plain in ((LONG_UNC_PREFIX.replace("\\", "\\\\"), "\\\\\\\\"), (LONG_PREFIX.replace("\\", "\\\\"), ""),
                          (LONG_UNC_PREFIX, "\\\\"), (LONG_PREFIX, "")):
        text = text.replace(prefix, plain)
    return text


def resolve(path: "str | os.PathLike[str]") -> Path:
    """Path(path).resolve() that also works past MAX_PATH, in the ordinary form."""
    return plain_path(long_path(path).resolve())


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


def rglob(folder: "str | os.PathLike[str]", pattern: str) -> Iterator[Path]:
    """Path(folder).rglob(pattern) at any length, each match as an ordinary path under ``folder`` as given."""
    base = Path(folder)
    root = long_path(folder)
    return iter([base / found.relative_to(root) for found in root.rglob(pattern)])
