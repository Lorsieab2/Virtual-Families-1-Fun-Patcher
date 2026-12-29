"""Back Up Saves / Restore Saves for the Virtual Families 1 Fun Patcher.

Ported from the Virtual Villagers Fun Patcher's save backup tool (src/vv_save_backup.py).

Where the saves are
    Virtual Families saves under Documents\\LDW\\<its exe's name>. The patched
    game is "Virtual Families - Modded.exe", so its saves are in
    Documents\\LDW\\Virtual Families - Modded\\. Documents is resolved through
    the Windows Known Folder API, because it may be redirected (to OneDrive);
    a home-relative guess would name a folder the game never writes to.

What is copied
    Everything in the save folder -- the game's "Virtual Families<N>.ldw" slot
    saves, the patcher's "Virtual Families 1 Patcher Data" folder (each save's
    own data, such as the Children sidecar) and any other file kept beside
    the saves -- except the "Backups" folder itself. The copy goes into a new
    "Backups\\YYYY-MM-DD HH-MM-SS" folder inside that same save folder (the
    ones named "Backup YYYY-MM-DD HH-MM-SS" by older patchers are listed and
    restored the same way).
    An existing backup is never written into or replaced, and every copied
    file is read back and checked against the original's size and SHA-256.

Long Paths
    A file whose place in the backup would run past 259 characters (Explorer
    copies nothing that long, and Windows refuses it without long paths
    turned on: a deep save folder's slot save or logs) is kept under a short
    name, "<n> <its name, at most 30 letters>", in the backup's "Patcher Long"
    folder, and that folder's "Index.txt" names its
    place in the save folder (backup_contents, long_places). Listing,
    restoring, a failed restore's roll-back, the backup's game speed and
    details, Delete Player Slot and Repair's renames read it there and put
    it back at its own place. Ported from the Virtual Villagers Fun Patcher
    (src/vv_save_backup.py LONG_PATHS, backup_contents, long_places and
    copy_save_folder).

Pausing
    If the game that uses the folder is running, every process of it is
    suspended for the copy and always resumed afterwards, even when the copy
    fails. If any of them cannot be suspended the backup is refused rather
    than taken while the game might be writing. The game is never closed.

Game speed Paused in the backup
    Once every file is copied and verified, the backup's copy of each slot
    save "Virtual Families<1-5>.ldw" at Normal is set to Paused, exactly as
    the game's own Pause sets it (vf1_game_speed), so a restored backup never
    catches up on the real time since it was made. The live saves are never
    changed. A copy already Paused, at another speed or unreadable is kept
    byte for byte; the older autosave copies <N+20> / <N+40> are not touched.
    The pause changes the copy's bytes, and each Up to 28 Children file names
    the hash and size of the save it was written with (vf1kids takes the
    children from it only when the loaded save still has them), so each of
    the slot's Children files in the backup (N, N+20, N+40) that described
    the save before the pause is re-matched to the paused copy, exactly as
    Copy Player Slot does; one that described another save, or is damaged,
    is kept byte for byte. The Outfits files are tied to the tray and the
    inventory, not to the save's bytes, so they are copied as they are.

Restore
    A backup is restored -- the whole save folder, or one save slot -- only
    while the game is closed, and only after the current saves have been
    backed up as "<date> Before Restore". Nothing is ever replaced
    without that safety copy, and a restore that fails part-way puts every
    file back. Each slot the restore changed gets one "Backup restored"
    record at the end of its Family History log (the log as restored), so
    the log says the family went back to the backup (note_restore).

Nothing here touches Tk, so the GUI runs it on a worker thread, and the tests
drive it with a fake Documents folder and a fake process controller.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import re
import stat
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Iterator, Protocol

import vf1_long_paths as lp
import vf1_save_layout as layout
from vf1_window_text import T

# The folder the backups go into, inside each save folder.
BACKUPS_FOLDER = "Backups"

# The stock save folder / executable name of Virtual Families.
GAME_NAME = "Virtual Families"
PATCHER_SAVE_FOLDER = f"{GAME_NAME} - Modded"

HASH_CHUNK = 1024 * 1024


class BackupError(Exception):
    """A backup that could not be made, with a reason a player can read."""


class PauseRefused(BackupError):
    """The game is running and could not be paused, so nothing was copied."""


class RestoreRefused(BackupError):
    """A restore that was not started, with the reason; nothing was changed."""


# ---------------------------------------------------------------------------
# Documents and the save folders
# ---------------------------------------------------------------------------


def documents_folder() -> Path | None:
    """The Documents folder as Windows resolves it, or None if it cannot.

    SHGetKnownFolderPath(FOLDERID_Documents) follows folder redirection, so a
    Documents moved to OneDrive or a network share is found where the game
    actually saves. There is deliberately no home-relative fallback: a guessed
    folder would only make the tool report "no saves found" for a player whose
    saves are elsewhere.
    """
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        # FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
        folder_id = GUID(
            0xFDD39AD0,
            0x238F,
            0x46AF,
            (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7),
        )
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        shell32.SHGetKnownFolderPath.argtypes = [
            ctypes.POINTER(GUID),
            wintypes.DWORD,
            wintypes.HANDLE,
            ctypes.POINTER(ctypes.c_wchar_p),
        ]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ole32.CoTaskMemFree.restype = None
        result = ctypes.c_wchar_p()
        status = shell32.SHGetKnownFolderPath(
            ctypes.byref(folder_id), 0, None, ctypes.byref(result)
        )
        try:
            if status == 0 and result.value:
                return Path(result.value)
        finally:
            ole32.CoTaskMemFree(ctypes.cast(result, ctypes.c_void_p))
    except (OSError, AttributeError):
        pass
    return None


def is_patcher_save_folder(name: str) -> bool:
    """Whether ``name`` is the save folder of the game the patcher builds by default."""
    return name.casefold() == PATCHER_SAVE_FOLDER.casefold()


def find_save_folders(documents: Path | None, extra_names: tuple[str, ...] = ()) -> list[Path]:
    """Every <Documents or a picked save root>\\LDW\\Virtual Families - Modded... folder, the patcher's own first.

    The stock game's own "Virtual Families" folder is not listed: the tool
    backs up the patched game's saves. Any other folder whose name starts with
    "Virtual Families - Modded" (a copy the player made, a renamed build) is
    listed too, because a game run from such an exe saves there. ``extra_names``
    are further folder names to include when they exist (the stems of the
    executables found in the modded output folder).
    """
    import vf1_save_folder
    prefix = PATCHER_SAVE_FOLDER.casefold()
    wanted = {name.casefold() for name in extra_names if name and name.casefold() != GAME_NAME.casefold()}
    found: list[Path] = []
    # Documents' LDW, then the LDW of every save root the player picked for a copy (Custom Save Folder): the same
    # scan in each; LDW\Save Folder Backups (the older copies a switch of folders kept) is never a save folder.
    for ldw in vf1_save_folder.ldw_folders(documents):
        if not lp.long_path(ldw).is_dir():
            continue
        found.extend(
            entry
            for entry in lp.iterdir(ldw)
            if lp.long_path(entry).is_dir()
            and not vf1_save_folder.is_backup_folder(entry)
            and (entry.name.casefold().startswith(prefix) or entry.name.casefold() in wanted)
        )

    def order(path: Path) -> tuple[int, str]:
        key = path.name.casefold()
        return (0 if key == prefix else 1, key)

    return sorted(found, key=order)


def game_exe_name(save_folder: Path) -> str:
    """The exe that saves into ``save_folder``: the game names it after itself."""
    return f"{save_folder.name}.exe"


# ---------------------------------------------------------------------------
# What is copied
# ---------------------------------------------------------------------------


def files_to_back_up(save_folder: Path, links: list[Path] | None = None) -> list[Path]:
    """Every file under ``save_folder`` except those in its Backups folder.

    Paths are returned relative to the save folder, sorted. A link inside the
    save folder (a junction or a symbolic link, to a folder or a file:
    vf1_long_paths.is_link) is not entered and not listed, so a link can never
    pull an unrelated tree -- or the save folder itself -- into the copy; each
    one is added to ``links`` (when given) for the caller's log.
    """
    files: list[Path] = []

    def walk(folder: Path, relative: Path) -> None:
        for entry in sorted(lp.iterdir(folder), key=lambda item: item.name.casefold()):
            if relative == Path() and entry.name.casefold() == BACKUPS_FOLDER.casefold():
                continue
            if lp.is_link(entry):
                if links is not None:
                    links.append(entry)
            elif lp.long_path(entry).is_dir():
                walk(entry, relative / entry.name)
            elif lp.long_path(entry).is_file():
                files.append(relative / entry.name)

    walk(save_folder, Path())
    return files


# ---------------------------------------------------------------------------
# The copy
# ---------------------------------------------------------------------------


@dataclass
class CopiedFile:
    relative: Path
    size: int
    sha256: str
    times: tuple[int, int] | None = None     # the original's (access, modification) in ns, kept on the copy


@dataclass
class BackupResult:
    save_folder: Path
    backup_folder: Path
    files: list[CopiedFile] = field(default_factory=list)
    paused: int = 0          # how many game processes were paused for the copy
    resume_problems: list[str] = field(default_factory=list)
    paused_slots: list[str] = field(default_factory=list)   # slot saves whose copy was set to Paused
    # ... and each one's bytes as they were (the original's), so a failed restore puts them back
    # exactly: pausing changes the game clock too, which no speed write could undo.
    # The Children files re-matched to a paused copy are in it too, as they were.
    unpaused_bytes: dict[Path, bytes] = field(default_factory=dict)
    rematched_children: list[str] = field(default_factory=list)   # Children files matched to a paused copy
    # Slot saves whose copy was not set to Paused (another speed, or not a save Game Speed can read): kept as they were.
    not_paused: list[tuple[str, str]] = field(default_factory=list)
    links: list[Path] = field(default_factory=list)   # links in the save folder: skipped, never followed or copied

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def total_bytes(self) -> int:
        return sum(item.size for item in self.files)


def backup_folder_name(now: datetime) -> str:
    """A backup's folder name: the date and time, then the reason in one or two words, and nothing that says it is a
    backup (it is in the Backups folder). Short, because every file of the save folder is one folder deeper in it."""
    return now.strftime('%Y-%m-%d %H-%M-%S')


IN_PROGRESS = " tmp"
INCOMPLETE = " Part"
BEFORE_RESTORE = "Before Restore"
BEFORE_RENAME = "Before Rename"
BEFORE_SPEED_CHANGE = "Before Speed"   # Game Speed makes this backup before it writes the new speed
BEFORE_COPY = "Before Copy"   # Copy Player Slot makes this backup before it writes the copy
BEFORE_MOVE = "Before Move"   # Move Player Slot (Copy Player Slot's Move) makes this backup before it moves a slot
BEFORE_LAST_NAMES = "Before Names"   # the Last Names window makes this backup before it renames family members
BEFORE_SKIN_TONES = "Before Tones"   # the Skin Tones window makes this backup before it writes the new tones
BEFORE_REPAIR = "Before Repair"   # Repair Saves & Logs makes this backup before it repairs anything
BEFORE_SHORT_NAMES = "Before Tidy"   # the move to the short file names (vf1_short_names) makes this one first
DELETE_ATTEMPTS = 5
DELETE_RETRY_SECONDS = 0.5


def _backup_names(now: datetime, suffix: str) -> Iterator[str]:
    base = backup_folder_name(now)
    for attempt in range(1, 1000):
        name = base if attempt == 1 else f"{base} {attempt}"
        yield f"{name} {suffix}" if suffix else name


def _new_backup_folder(save_folder: Path, now: datetime, suffix: str = "") -> Path:
    """Create and return a new, empty "... tmp" folder.

    The backup is made under this name, which list_backups never offers, and
    is renamed to its final name only once every file has been verified -- so
    a copy that fails or is interrupted can never look like a usable backup.
    mkdir(exist_ok=False) is the claim, and a name whose final folder already
    exists is skipped, so an existing backup is never written into.
    """
    backups = save_folder / BACKUPS_FOLDER
    lp.long_path(backups).mkdir(exist_ok=True)
    for name in _backup_names(now, suffix):
        if lp.long_path(backups / name).exists():
            continue
        candidate = backups / (name + IN_PROGRESS)
        try:
            lp.long_path(candidate).mkdir()
        except FileExistsError:
            continue
        return candidate
    raise BackupError(T("save_backup.too_many", "Too many backups named {name} in {folder}.",
                        name=backup_folder_name(now), folder=backups))


def _finish_backup(staging: Path, now: datetime, suffix: str) -> Path:
    """Give a verified backup its final name: the first one still free."""
    for name in _backup_names(now, suffix):
        final = staging.with_name(name)
        if lp.long_path(final).exists():
            continue
        for attempt in range(DELETE_ATTEMPTS):
            try:
                lp.long_path(staging).rename(lp.long_path(final))
                return final
            except FileExistsError:
                break
            except PermissionError:
                # A sync or indexing program (OneDrive) can hold a folder it has just seen created.
                if attempt == DELETE_ATTEMPTS - 1:
                    raise
                time.sleep(DELETE_RETRY_SECONDS)
    raise BackupError(T("save_backup.no_free_name", "No free name for the backup in {folder}.",
                        folder=staging.parent))


def _set_aside(staging: Path, label: str) -> Path:
    """Rename a failed backup "... Part", "... Part 2" ..."""
    base = staging.name.removesuffix(IN_PROGRESS) + label
    for attempt in range(1, 100):
        target = staging.with_name(base if attempt == 1 else f"{base} {attempt}")
        if lp.long_path(target).exists():
            continue
        try:
            lp.long_path(staging).rename(lp.long_path(target))
        except OSError:
            continue
        return target
    return staging


def _hash_file(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with lp.long_path(path).open("rb") as handle:
        while True:
            chunk = handle.read(HASH_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _keep_times(path: Path, times: tuple[int, int]) -> None:
    """Give `path` the access and modification time of the file it is a copy of."""
    try:
        os.utime(lp.long_path(path), ns=times)
        kept = os.stat(lp.long_path(path)).st_mtime_ns
    except OSError as exc:
        raise BackupError(T("save_backup.time_not_kept", "The time of {file} could not be kept ({error}).",
                            file=path.name, error=exc)) from exc
    if abs(kept - times[1]) > 2_000_000_000:
        raise BackupError(T("save_backup.time_reads_back", "The time of {file} could not be kept (it reads back as "
                            "another time).", file=path.name))


def _copy_one(source: Path, destination: Path) -> CopiedFile:
    """Copy one file, never over an existing one, and verify it by size and hash."""
    lp.long_path(destination.parent).mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    original = lp.long_path(source).stat()
    with lp.long_path(source).open("rb") as reader, lp.long_path(destination).open("xb") as writer:
        while True:
            chunk = reader.read(HASH_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
            writer.write(chunk)
    expected = digest.hexdigest()
    copied_size, copied_hash = _hash_file(destination)
    if copied_size != size or copied_hash != expected:
        raise BackupError(T("save_backup.copy_no_match", "The copy of {file} does not match the original ({copied} of "
                            "{size} bytes).", file=source.name, copied=copied_size, size=size))
    # The original must still be what was read: a file that changed while it was
    # being copied would leave a backup of neither version.
    source_size, source_hash = _hash_file(source)
    if source_size != size or source_hash != expected:
        raise BackupError(T("save_backup.changed_while_copied", "{file} changed while it was being copied.",
                            file=source.name))
    times = (original.st_atime_ns, original.st_mtime_ns)
    _keep_times(destination, times)
    return CopiedFile(Path(), size, expected, times)


# A backup's long files: ported from the Virtual Villagers Fun Patcher (src/vv_save_backup.py LONG_PATHS,
# LONG_PATHS_INDEX, _long_path_name, backup_contents and long_places). A backup made before the short names has the
# second folder and index names; both are read.
LONG_PATHS = "Patcher Long"
LONG_PATHS_INDEX = "Index.txt"
OLD_LONG_PATHS, OLD_LONG_PATHS_INDEX = "Long Paths (Fun Patcher)", "Long Paths Index.txt"
_LONG_FOLDERS = ((OLD_LONG_PATHS, OLD_LONG_PATHS_INDEX), (LONG_PATHS, LONG_PATHS_INDEX))


def in_long_paths(path: Path) -> bool:
    """Whether ``path`` is a file in a backup's Long Paths folder."""
    return path.parent.name in (LONG_PATHS, OLD_LONG_PATHS)


def _long_path_name(number: int, name: str) -> str:
    """A long file's short name in a backup's Long Paths folder: "<n> <its name, at most 30 letters>"."""
    short = re.sub(r"^Virtual Families(?: 1| -) ", "", name)
    return f"{number} {short[:30].rstrip(' .')}"


def backup_contents(backup: Path, links: list[Path] | None = None) -> dict[Path, Path]:
    """Every file a backup holds: its place in the save folder -> where it is in the backup (a file kept
    under a short name in the backup's Long Paths folder, at its own place). Nothing behind a link (a junction or
    a symbolic link) is listed; each link met is added to ``links`` when given."""
    root = Path(backup)
    out = {p: root / p for p in files_to_back_up(root, links)
           if not (p.parts and p.parts[0] in (LONG_PATHS, OLD_LONG_PATHS))
           and p not in (Path(NOTED_FRESH), Path(OLD_NOTED_FRESH))}
    out.update(long_places(root, links))
    return out


# vf1last.dll's note of the fresh file each family uses (vf1_last_names.NOTE, beside the DLL, not in the save folder),
# kept in a backup for its slots (Codex on #331, "Preserve noted-only fresh-file state in backups"): one line a fresh
# file, "<slot>\t<0 Last Names, 1 Number Names>\t<its number>", so a restore puts back a fresh file noted but never
# made. Only numbers are kept: a restore never writes a path the file names. Not one of the backup's files.
NOTED_FRESH = "Patcher Fresh.txt"
OLD_NOTED_FRESH = "Noted Fresh Files (Fun Patcher).txt"      # its name in a backup made before the short names


def _keep_noted_fresh(staging: Path, save_folder: Path) -> None:
    import vf1_last_names
    noted = vf1_last_names.noted_numbers(save_folder)
    if noted:
        lp.long_path(staging / NOTED_FRESH).write_bytes(
            "".join(f"{slot}\t{kind}\t{k}\r\n" for (slot, kind), k in sorted(noted.items())).encode("utf-8"))


def noted_fresh_in(backup: Path) -> dict[tuple[int, int], int]:
    """The fresh files a backup's NOTED_FRESH names: (slot, kind) -> number. A line that is not three plain numbers in
    range is passed by, as is a file that is not there or cannot be read."""
    import vf1_last_names
    found: dict[tuple[int, int], int] = {}
    name = NOTED_FRESH if os.path.lexists(lp.long_path(Path(backup) / NOTED_FRESH)) else OLD_NOTED_FRESH
    if lp.is_link(Path(backup) / name):
        return found
    try:
        text = lp.long_path(Path(backup) / name).read_bytes().decode("utf-8", "replace")
    except OSError:
        return found
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) != 3 or not all(p.isascii() and p.isdigit() for p in parts):
            continue
        slot, kind, k = (int(p) for p in parts)
        if 1 <= slot <= 5 and kind in (0, 1) and 1 <= k <= vf1_last_names.FRESH_MOST:
            found[(slot, kind)] = max(k, found.get((slot, kind), 0))
    return found


def long_places(backup: Path, links: list[Path] | None = None) -> dict[Path, Path]:
    """Only the files a backup keeps under a short name in its Long Paths folder (its index read, the backup
    never listed): their place in the save folder -> where they are.  Every other file is at its own place.

    A line is used only when both its halves are ones copy_save_folder writes: the stored name one plain name
    in the Long Paths folder (_stored_name), and the place one inside the save folder and outside the
    patcher's own folders (_own_place).  Any other line -- a damaged or hand-edited index -- is passed by like
    a line with no tab, so a restore never writes anywhere it names.

    A Long Paths folder, or a file in it, that is a link (a junction or a symbolic link) is never read: nothing
    of the place it names is restored or deleted (each link met is added to ``links`` when given)."""
    out: dict[Path, Path] = {}
    for folder, index in _LONG_FOLDERS:
        out.update(_long_places_in(Path(backup) / folder, index, links))
    return out


def _long_places_in(folder: Path, index: str, links: list[Path] | None) -> dict[Path, Path]:
    out: dict[Path, Path] = {}
    if lp.is_link(folder):
        if links is not None and folder not in links:
            links.append(folder)
        return out
    try:
        text = lp.long_path(folder / index).read_bytes().decode("utf-8", "replace")
    except FileNotFoundError:
        return out
    for line in text.splitlines():
        stored, tab, relative = line.partition("\t")
        place = _own_place(relative)
        if not tab or place is None or not _stored_name(stored):
            continue
        at = folder / stored
        if lp.long_path(at).is_file():
            if lp.is_link(at):
                if links is not None and at not in links:
                    links.append(at)
                continue
            out[place] = at
    return out


# The patcher's own folders at the top of a save folder.  No long file's place is ever in one: files_to_back_up
# never lists the Backups folder, and only a backup has a Long Paths folder.
_OWN_FOLDERS = frozenset(name.casefold() for name in (BACKUPS_FOLDER, LONG_PATHS, OLD_LONG_PATHS))


def _own_place(place: str) -> Path | None:
    """A long file's place in the save folder as a Long Paths index line names it, or None when it is not one
    a restore may write: empty; absolute, rooted, on a drive or a network share ("C:\\...", "\\...",
    "\\\\server\\share\\..."); with a ":" (a drive, or another stream of a file) or a NUL; with an empty, "."
    or ".." part, or a part ending in a dot or a space (Windows drops those, so "Backups." is Backups); or
    in the Backups or Long Paths folder, compared without case as Windows compares names."""
    if not place or "\0" in place or ":" in place or place[0] in "\\/":
        return None
    windows = PureWindowsPath(place)
    if windows.drive or windows.root or windows.anchor:
        return None
    parts = re.split(r"[\\/]", place)
    if any(part in ("", ".", "..") or part != part.rstrip(" .") for part in parts):
        return None
    if parts[0].casefold() in _OWN_FOLDERS:
        return None
    return Path(*parts)


def _stored_name(stored: str) -> bool:
    """Is ``stored`` a name copy_save_folder gives a file in the Long Paths folder: one name in that folder,
    never a path, a drive ("D:name") or another stream of a file ("name:stream")?"""
    return bool(stored) and stored not in (".", "..") and not any(c in stored for c in "\\/:\0")


def _inside(save_folder: Path, target: Path) -> bool:
    """Does ``target`` -- its ".." parts taken out and any link or junction on its way followed -- stay inside
    ``save_folder``, and outside its Backups folder?  Compared as Windows compares paths (without case)."""
    def resolved(path: Path) -> Path:
        return Path(os.path.normcase(lp.plain_path(os.path.realpath(lp.long_path(path)))))    # any length
    try:
        folder = resolved(save_folder)
        place = resolved(target)
    except (OSError, ValueError):
        return False
    backups = folder / os.path.normcase(BACKUPS_FOLDER)
    return place != folder and place.is_relative_to(folder) and not place.is_relative_to(backups)


def copy_save_folder(save_folder: Path, now: datetime | None = None, suffix: str = "") -> BackupResult:
    """Copy the save folder into a new Backups\\<date> folder inside it.

    On any failure the partial backup is renamed "... Part" (never
    deleted, and never left looking like a good backup) and BackupError is
    raised.
    """
    if not lp.long_path(save_folder).is_dir():
        raise BackupError(T("save_backup.no_folder", "The save folder does not exist: {folder}", folder=save_folder))
    links: list[Path] = []
    relatives = files_to_back_up(save_folder, links)
    if not relatives:
        raise BackupError(T("save_backup.nothing", "There is nothing to back up in {folder}.", folder=save_folder))
    when = now or datetime.now()
    staging = _new_backup_folder(save_folder, when, suffix)
    result = BackupResult(save_folder, staging, links=links)
    try:
        long_names: list[tuple[str, Path]] = []
        stored_at: dict[Path, Path] = {}     # each file's place in the backup (backup_contents)
        for relative in relatives:
            target = staging / relative
            if lp.too_long(target):
                # A file whose place in the backup would run past 259 characters (a deep save folder): kept under a
                # short name in the backup's Long Paths folder, its place named in that folder's index, and
                # restored to its own place.
                stored = _long_path_name(len(long_names) + 1, relative.name)
                long_names.append((stored, relative))
                target = staging / LONG_PATHS / stored
            copied = _copy_one(save_folder / relative, target)
            copied.relative = relative
            stored_at[relative] = target
            result.files.append(copied)
        if long_names:
            lp.long_path(staging / LONG_PATHS / LONG_PATHS_INDEX).write_bytes(
                "".join(f"{stored}\t{relative}\r\n" for stored, relative in long_names).encode("utf-8"))
        # Every file is copied and verified; now the copy of each family save is set to Paused (the live
        # save folder is never written), where it is: a slot save of a save folder deep enough is in the Long
        # Paths folder too.
        paused_saves: list[tuple[Path, bytes, bytes]] = []
        for copied in result.files:
            if not is_slot_save(copied.relative):
                continue
            place = stored_at[copied.relative]
            original = lp.long_path(place).read_bytes()
            try:
                paused = pause_save_bytes(original)
            except NotPaused as exc:
                result.not_paused.append((copied.relative.name, str(exc)))
                continue
            if paused is None:
                continue                 # already paused
            _write_save(place, paused, original)
            copied.size, copied.sha256 = _hash_file(place)
            result.paused_slots.append(copied.relative.name)
            result.unpaused_bytes[copied.relative] = original
            if copied.times is not None:
                _keep_times(place, copied.times)   # the pause rewrote it
            paused_saves.append((copied.relative, original, paused))
        _rematch_children(staging, result, paused_saves, stored_at)
        _keep_noted_fresh(staging, save_folder)
        result.backup_folder = _finish_backup(staging, when, suffix)
    except (OSError, BackupError) as exc:
        where = _set_aside(staging, INCOMPLETE)
        reason = exc if isinstance(exc, BackupError) else f"{type(exc).__name__}: {exc}"
        raise BackupError(T("save_backup.not_completed", "The backup could not be completed ({error}). The partial "
                            "copy was kept as {place} and is NOT a usable backup.", error=reason,
                            place=where)) from exc
    return result


# ---------------------------------------------------------------------------
# The backup's family saves are set to Paused
# ---------------------------------------------------------------------------
#
# Ported from the Virtual Villagers Fun Patcher (src/vv_save_backup.py, copy_save_folder and
# pause_save_copy): a paused family does not age or catch up while the game is closed, so the backup's
# copy of each slot save is set to Paused. Restoring an old backup then never fast-forwards the family
# through the real time since it was saved. Only the copy changes, never the live save. The pause is
# Game Speed's own (vf1_game_speed.changed_bytes), which writes exactly what the game's Pause writes.
# Only a family at Normal is paused; a save already Paused, at any other speed, or not a save Game Speed
# can read is left byte for byte as it is.


def _rematch_children(staging: Path, result: BackupResult, paused_saves: list[tuple[Path, bytes, bytes]],
                      stored_at: dict[Path, Path] | None = None) -> None:
    """Each Children file in the backup that described a save before its pause, re-matched to the paused copy
    (where it is: a long one in the backup's Long Paths folder, ``stored_at``)."""
    import vf1_genealogy as gen             # imported here, like vf1_game_speed

    by_path = {copied.relative: copied for copied in result.files}
    places = dict(stored_at or {})
    own = {stored: relative for relative, stored in places.items()}
    for relative, original, paused in paused_saves:
        match = re.fullmatch(r"(.*\D)(\d+)\.ldw", relative.name, re.IGNORECASE)
        if match is None:
            continue
        for path, old, new in gen.children_rekeys(staging, int(match.group(2)), [(original, paused)], match.group(1),
                                                  places, result.save_folder):
            sidecar = own.get(path) or path.relative_to(staging)
            _write_save(path, new, old)
            if gen.sidecar_key(lp.long_path(path).read_bytes()) != (gen.fnv1a64(paused), len(paused)):
                raise BackupError(T("save_backup.children_no_match", "The backup's {file} did not match the paused "
                                    "copy of {save}.", file=path.name, save=relative.name))
            result.unpaused_bytes[sidecar] = old
            result.rematched_children.append(sidecar.name)
            copied = by_path.get(sidecar)
            if copied is not None:
                copied.size, copied.sha256 = _hash_file(path)
                if copied.times is not None:
                    _keep_times(path, copied.times)


class NotPaused(BackupError):
    """A slot save whose backup copy is left as it is, with the reason a player can read."""


def is_slot_save(relative: Path) -> bool:
    """A slot's own save, "Virtual Families<1-5>.ldw", at the top of the save folder (the game's older
    autosave copies <N+20> / <N+40> and the options file <0> are not)."""
    match = re.fullmatch(r"(.*\D)(\d+)\.ldw", relative.name, re.IGNORECASE)
    return relative.parent == Path() and match is not None and 1 <= int(match.group(2)) <= 5


def pause_save_bytes(data: bytes) -> bytes | None:
    """The save set to Paused exactly as the game's own Pause leaves it, or None when it already is.
    NotPaused when it is not a save Game Speed can read, or is at a speed other than Normal."""
    import vf1_game_speed as game_speed     # imported here: vf1_game_speed imports this module

    state = game_speed.read_state(data)
    if state is None:
        raise NotPaused(T("save_backup.speed_unreadable", "not a Virtual Families save whose speed can be read"))
    if state.kind == "paused":
        return None
    if state.kind != "normal":
        raise NotPaused(T("save_backup.not_normal", "its speed is {speed}; only a family at Normal is paused",
                          speed=state.label))
    try:
        paused = game_speed.changed_bytes(data, game_speed.PAUSED)
    except game_speed.SpeedError as exc:
        raise NotPaused(str(exc)) from exc
    after = game_speed.read_state(paused)
    if after is None or after.kind != "paused" or not game_speed.only_speed_fields_differ(data, paused):
        raise BackupError(T("save_backup.not_paused_back", "The paused copy of a family save did not read back as "
                            "Paused."))
    return paused


def _swap_in(path: Path, data: bytes) -> None:
    """``data`` swapped in through a temporary file of its own, a new name created exclusively."""
    temporary = lp.temporary_beside(path)
    try:
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lp.long_path(temporary), lp.long_path(path))
    finally:
        if lp.long_path(temporary).exists():
            lp.long_path(temporary).unlink()


def _write_save(path: Path, data: bytes, original: bytes) -> None:
    """Swap ``data`` in and read it back. If it does not read back as written, the original is put back
    the same way before the error is raised: a save is never left changed and reported unchanged."""
    _swap_in(path, data)
    try:
        ok = lp.long_path(path).read_bytes() == data
    except OSError:
        ok = False
    if ok:
        return
    try:
        _swap_in(path, original)
        back = lp.long_path(path).read_bytes() == original
    except OSError:
        back = False
    if not back:
        raise BackupError(T("save_backup.not_read_back_not_put_back", "{file} did not read back as written, and "
                            "could not be put back as it was: restore it from a backup.", file=path.name))
    raise BackupError(T("save_backup.not_read_back_put_back", "{file} did not read back as written; it was put back as "
                        "it was.", file=path.name))


# ---------------------------------------------------------------------------
# Pausing the game
# ---------------------------------------------------------------------------


class ProcessController(Protocol):
    def find(self, exe_name: str) -> list[int]: ...
    def suspend(self, pid: int, exe_name: str) -> object: ...
    def resume(self, handle: object) -> None: ...


class WindowsProcesses:
    """Find, suspend and resume game processes with the Windows API."""

    PROCESS_SUSPEND_RESUME = 0x0800
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    TH32CS_SNAPPROCESS = 0x00000002
    ERROR_NO_MORE_FILES = 18

    def __init__(self) -> None:
        from ctypes import wintypes

        self._wintypes = wintypes
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._ntdll = ctypes.WinDLL("ntdll")
        k = self._kernel32
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL
        k.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        k.QueryFullProcessImageNameW.restype = wintypes.BOOL
        for name in ("NtSuspendProcess", "NtResumeProcess"):
            function = getattr(self._ntdll, name)
            function.argtypes = [wintypes.HANDLE]
            function.restype = ctypes.c_long

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        self._entry_type = PROCESSENTRY32W
        k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32FirstW.restype = wintypes.BOOL
        k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32NextW.restype = wintypes.BOOL

    def find(self, exe_name: str) -> list[int]:
        k = self._kernel32
        snapshot = k.CreateToolhelp32Snapshot(self.TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == self._wintypes.HANDLE(-1).value:
            raise BackupError(T("save_backup.no_process_list", "Could not list the running programs to check whether "
                                "the game is running (error {error}).", error=ctypes.get_last_error()))
        pids: list[int] = []
        try:
            entry = self._entry_type()
            entry.dwSize = ctypes.sizeof(entry)
            more = k.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                if entry.szExeFile.casefold() == exe_name.casefold():
                    pids.append(int(entry.th32ProcessID))
                more = k.Process32NextW(snapshot, ctypes.byref(entry))
            # FALSE means either "no more processes" or a failure; only the first is a complete list.
            error = ctypes.get_last_error()
            if error != self.ERROR_NO_MORE_FILES:
                raise BackupError(T("save_backup.process_list_cut", "Could not read the whole list of running programs "
                                    "to check whether the game is running (error {error}).", error=error))
        finally:
            k.CloseHandle(snapshot)
        return pids

    def suspend(self, pid: int, exe_name: str) -> object:
        k = self._kernel32
        handle = k.OpenProcess(
            self.PROCESS_SUSPEND_RESUME | self.PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        if not handle:
            error = ctypes.get_last_error()
            reason = (T("save_backup.access_denied", "access was denied") if error == 5
                      else T("save_backup.windows_error", "Windows error {error}", error=error))
            raise PauseRefused(T("save_backup.not_paused_reason", "{exe} (process {pid}) is running but could not be "
                                 "paused: {reason}.", exe=exe_name, pid=pid, reason=reason))
        try:
            # The process list was taken a moment ago; make sure this id still belongs to the game.
            buffer = ctypes.create_unicode_buffer(32768)
            length = self._wintypes.DWORD(len(buffer))
            if not k.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)):
                raise PauseRefused(T("save_backup.not_checked_before_pause", "{exe} (process {pid}) could not be "
                                     "checked before pausing (Windows error {error}).", exe=exe_name, pid=pid,
                                     error=ctypes.get_last_error()))
            if Path(buffer.value).name.casefold() != exe_name.casefold():
                raise PauseRefused(T("save_backup.no_longer", "Process {pid} is no longer {exe}; try the backup again.",
                                     pid=pid, exe=exe_name))
            status = self._ntdll.NtSuspendProcess(handle)
            if status != 0:
                raise PauseRefused(T("save_backup.not_paused_status", "{exe} (process {pid}) is running but could not "
                                     "be paused (status {status}).", exe=exe_name, pid=pid,
                                     status=f"0x{status & 0xFFFFFFFF:08X}"))
        except BaseException:
            k.CloseHandle(handle)
            raise
        return handle

    def resume(self, handle: object) -> None:
        try:
            status = self._ntdll.NtResumeProcess(handle)
            if status != 0:
                raise BackupError(T("save_backup.not_resumed", "The game could not be resumed (status {status}). "
                                    "Close it from Task Manager if it stays frozen.",
                                    status=f"0x{status & 0xFFFFFFFF:08X}"))
        finally:
            self._kernel32.CloseHandle(handle)


@dataclass
class Pause:
    count: int = 0                                   # processes paused
    problems: list[str] = field(default_factory=list)  # resumes that failed


@contextmanager
def paused_game(exe_name: str, processes: ProcessController) -> Iterator[Pause]:
    """Suspend every running process of ``exe_name``; always resume them.

    If any process cannot be paused, the ones already paused are resumed and
    PauseRefused is raised before the caller copies anything. Every paused
    process is resumed even if another's resume fails; a failed resume is
    recorded in ``Pause.problems`` (or noted on the error already on its way
    out), so a backup that succeeded is still reported as made.
    """
    pause = Pause()
    paused: list[object] = []
    failure: BaseException | None = None
    try:
        for pid in processes.find(exe_name):
            paused.append(processes.suspend(pid, exe_name))
        pause.count = len(paused)
        yield pause
    except BaseException as exc:
        failure = exc
        raise
    finally:
        errors: list[str] = []
        for handle in reversed(paused):
            try:
                processes.resume(handle)
            except Exception as exc:  # resume the rest before reporting
                errors.append(str(exc))
        if errors:
            if failure is not None:
                note = T("save_backup.resume_note", "The game could not be resumed: {errors}", errors="; ".join(errors))
                if hasattr(failure, "add_note"):      # Python 3.11 and newer
                    failure.add_note(note)
                else:
                    failure.args = (*failure.args, note)
            else:
                pause.problems.extend(errors)


def back_up_save_folder(
    save_folder: Path,
    processes: ProcessController | None = None,
    now: datetime | None = None,
) -> BackupResult:
    """Pause the game that uses ``save_folder`` (if running), copy, resume."""
    controller = processes if processes is not None else WindowsProcesses()
    with paused_game(game_exe_name(save_folder), controller) as pause:
        result = copy_save_folder(save_folder, now)
    result.paused = pause.count
    result.resume_problems = list(pause.problems)
    return result


def running_game_count(save_folder: Path, processes: ProcessController | None = None) -> int:
    """How many processes of the game that saves here are running (0 if none or unknown)."""
    try:
        controller = processes if processes is not None else WindowsProcesses()
        return len(controller.find(game_exe_name(save_folder)))
    except (OSError, BackupError, AttributeError):
        return 0


def describe_size(size: int) -> str:
    if size < 1024:
        return T("save_backup.size_bytes", "{size} bytes", size=str(size))
    if size < 1024 * 1024:
        return T("save_backup.size_kb", "{size} KB", size=f"{size / 1024:.1f}")
    return T("save_backup.size_mb", "{size} MB", size=f"{size / (1024 * 1024):.1f}")


# ---------------------------------------------------------------------------
# Listing backups
# ---------------------------------------------------------------------------

REASONS = (BEFORE_RESTORE, BEFORE_RENAME, BEFORE_SPEED_CHANGE, BEFORE_COPY, BEFORE_MOVE, BEFORE_LAST_NAMES,
           BEFORE_SKIN_TONES, BEFORE_REPAIR, BEFORE_SHORT_NAMES)
_BACKUP_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2})(?: (\d+))?(?: (" + "|".join(REASONS) + r"))?$")
# The names of the backups made before the short names, and the reason each says; they stay as they are.
_OLD_REASONS = {"(before restore)": BEFORE_RESTORE, "(before rename)": BEFORE_RENAME,
                "(before speed change)": BEFORE_SPEED_CHANGE, "(before copy)": BEFORE_COPY, "(before move)": BEFORE_MOVE,
                "(before last names)": BEFORE_LAST_NAMES, "(before skin tones)": BEFORE_SKIN_TONES,
                "(before repair)": BEFORE_REPAIR}
_OLD_BACKUP_NAME = re.compile(
    r"^Backup (\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2})(?: \((\d+)\))?(?: (\(before restore\)|\(before rename\)|\(before speed change\)|\(before copy\)|\(before move\)|\(before last names\)|\(before skin tones\)|\(before repair\)))?$"
)
# "Virtual Families3.ldw" (the slot save), its sidecar "...3.ldw.dat" and "...3.ldw.unreadable-K.dat".
# Files N+20 and N+40 are the game's two older autosave copies of slot N, so they belong to
# slot N; 0 is the shared options file (never rotated: the game rotates only n > 0); 20 and 40 are never written, so they name no slot.
_SLOT_LDW = re.compile(r"^(?:.*\D)?(\d+)\.ldw(?:\.dat|\.txt|\.(?:unreadable|earlier)-\d+\.dat|\.new-family(?:-\d+)?\.dat)?$",
                       re.IGNORECASE)
# The patcher's per-save files: "Slot 3.ini", "Slot 3 Achievements.ini" ...
_SLOT_NAMED = re.compile(r"^Slot (\d+)\b.*$", re.IGNORECASE)
ENGINE_LOG = "ldwLog.txt"
PATCHER_SLOT_ROOT = "Virtual Families 1 Patcher"   # its "Save <N>" folders hold each slot's logs and trees
SHARED = "shared"       # the options file (Virtual Families0.ldw): not any one slot


@dataclass
class BackupInfo:
    path: Path
    when: datetime
    before_restore: bool
    file_count: int
    size: int
    slots: list[int]     # the save slots whose own save file is in the backup
    before_rename: bool = False
    before_speed_change: bool = False
    before_copy: bool = False
    before_move: bool = False
    before_last_names: bool = False
    before_skin_tones: bool = False
    before_repair: bool = False
    before_short_names: bool = False

    @property
    def label(self) -> str:
        """As the windows list it: when it was made, and why (the folder name's "(before ...)", in the window's
        words)."""
        when = self.when.strftime("%Y-%m-%d %H:%M:%S")
        if self.before_restore:
            return T("save_backup.label_before_restore", "{when} (before restore)", when=when)
        if self.before_rename:
            return T("save_backup.label_before_rename", "{when} (before rename)", when=when)
        if self.before_speed_change:
            return T("save_backup.label_before_speed_change", "{when} (before speed change)", when=when)
        if self.before_copy:
            return T("save_backup.label_before_copy", "{when} (before copy)", when=when)
        if self.before_move:
            return T("save_backup.label_before_move", "{when} (before move)", when=when)
        if self.before_last_names:
            return T("save_backup.label_before_last_names", "{when} (before last names)", when=when)
        if self.before_skin_tones:
            return T("save_backup.label_before_skin_tones", "{when} (before skin tones)", when=when)
        if self.before_repair:
            return T("save_backup.label_before_repair", "{when} (before repair)", when=when)
        if self.before_short_names:
            return T("save_backup.label_before_short_names", "{when} (before moving files)", when=when)
        return when


def _parse_backup_name(name: str) -> tuple[datetime, int, str] | None:
    """(when, sequence, label) -- the label "", BEFORE_RESTORE, BEFORE_RENAME, BEFORE_SPEED_CHANGE, BEFORE_COPY or
    BEFORE_MOVE."""
    match = _BACKUP_NAME.match(name) or _OLD_BACKUP_NAME.match(name)
    if not match:
        return None
    try:
        when = datetime.strptime(match.group(1), "%Y-%m-%d %H-%M-%S")
    except ValueError:
        return None
    label = match.group(3) or ""
    return when, int(match.group(2) or 1), _OLD_REASONS.get(label, label)


def file_slot(relative: Path) -> int | str:
    """The save slot a file belongs to, "engine log", or "unknown" (a file that names no slot). A data file is its
    save's by its name in either place (vf1_save_layout): the Names file's ".ldw.txt" and an earlier family's
    ".earlier-<k>.dat" too, so a one-slot restore takes them with the slot."""
    relative = layout.key(relative)                 # by its long name, whatever layout it is in
    name = relative.name
    if name.casefold() == ENGINE_LOG.casefold():
        return "engine log"
    match = _SLOT_LDW.match(name)
    if match:
        number = int(match.group(1))
        if number == 0:
            return SHARED
        return number % 20 if number <= 45 and 1 <= number % 20 <= 5 else "unknown"
    # The patcher's own folder for a slot, "Virtual Families 1 Patcher\\Save 3\\..." (its logs and the Family Tree
    # Maker's files): slot 3's, so a one-slot restore restores it with the slot's save.
    parts = relative.parts
    if len(parts) >= 3 and parts[0].casefold() == PATCHER_SLOT_ROOT.casefold():
        folder = re.fullmatch(r"Save (\d+)", parts[1], re.IGNORECASE)
        if folder and 1 <= int(folder.group(1)) <= 5:
            return int(folder.group(1))
    match = _SLOT_NAMED.match(name)
    if match:
        return int(match.group(1))
    # A per-save folder: ".../Slot 3/..."
    for part in relative.parts[:-1]:
        folder = _SLOT_NAMED.match(part)
        if folder:
            return int(folder.group(1))
    return "unknown"


def slots_in(folder: Path, contents: dict[Path, Path] | None = None) -> list[int]:
    """The slots whose own "Virtual Families<N>.ldw" save is directly in ``folder`` (or, given a backup's
    ``contents``, at the top of its save folder: a long one kept in its Long Paths folder too, backup_contents)."""
    slots: set[int] = set()
    if contents is not None:
        for relative in contents:
            match = re.fullmatch(r"(?:.*\D)?(\d+)\.ldw", relative.name, re.IGNORECASE)
            if match and len(relative.parts) == 1:
                owner = file_slot(relative)
                if isinstance(owner, int):
                    slots.add(owner)
        return sorted(slots)
    try:
        for entry in lp.iterdir(folder):
            match = re.fullmatch(r"(?:.*\D)?(\d+)\.ldw", entry.name, re.IGNORECASE)
            if match and lp.long_path(entry).is_file():
                owner = file_slot(Path(entry.name))
                if isinstance(owner, int):
                    slots.add(owner)
    except OSError:
        pass
    return sorted(slots)


def list_backups(save_folder: Path) -> list[BackupInfo]:
    """The usable backups in ``save_folder``\\Backups, newest first.

    Only folders this tool names ("<date>", "<date> 2", "<date> Before Restore",
    and the older "Backup <date> (before restore)") are listed; a copy that
    stopped part-way ("... Part") is not a usable backup and is never offered.
    """
    backups = save_folder / BACKUPS_FOLDER
    found: list[tuple[datetime, int, BackupInfo]] = []
    if not lp.long_path(backups).is_dir():
        return []
    for entry in lp.iterdir(backups):
        parsed = _parse_backup_name(entry.name)
        if parsed is None or not lp.long_path(entry).is_dir() or lp.is_link(entry):
            continue
        when, sequence, label = parsed
        contents = backup_contents(entry)       # a long file kept under a short name: at its own place
        files = list(contents)
        size = sum(lp.long_path(path).stat().st_size for path in contents.values())
        found.append((when, sequence, BackupInfo(
            entry, when, label == BEFORE_RESTORE, len(files), size, slots_in(entry, contents),
            label == BEFORE_RENAME, label == BEFORE_SPEED_CHANGE, label == BEFORE_COPY, label == BEFORE_MOVE,
            label == BEFORE_LAST_NAMES, label == BEFORE_SKIN_TONES, label == BEFORE_REPAIR,
            label == BEFORE_SHORT_NAMES)))
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [info for _when, _sequence, info in found]


# ---------------------------------------------------------------------------
# Restore
# ---------------------------------------------------------------------------


@dataclass
class RestorePlan:
    save_folder: Path
    backup: Path
    slot: int | None                      # None: the whole save folder
    replace: list[Path] = field(default_factory=list)   # in both; backup's copy wins
    add: list[Path] = field(default_factory=list)       # only in the backup
    remove: list[Path] = field(default_factory=list)    # only in the save folder now
    unchanged: list[Path] = field(default_factory=list)
    sources: dict[Path, Path] = field(default_factory=dict)   # each file's place in the backup (backup_contents)
    # Links in the backup or the save folder (never followed), and a link in the save folder in the way of a file of
    # the backup (the restore is refused: the file would be written into the place the link names).
    links: list[Path] = field(default_factory=list)
    # Slots no file of the plan changes whose lines of vf1last.dll's note differ from the backup's (NOTED_FRESH): the
    # restore sets them as the backup has them (Codex on #331, "Include note-only differences in restore planning").
    note_slots: list[int] = field(default_factory=list)
    # Which lines of each of those slots differ: 0 its Last Names file's, 1 its Number Names file's (the window names
    # the right one).
    note_kinds: dict[int, list[int]] = field(default_factory=dict)

    @property
    def changes(self) -> int:
        return len(self.replace) + len(self.add) + len(self.remove) + len(self.note_slots)


def _same_file(a: Path, b: Path) -> bool:
    try:
        return _hash_file(a) == _hash_file(b)
    except OSError:
        return False


def _require_backup_of(save_folder: Path, backup: Path) -> None:
    """A backup must be a folder this tool made, directly inside Backups."""
    backups = lp.resolve(save_folder / BACKUPS_FOLDER)
    if (
        lp.resolve(backup).parent != backups
        or _parse_backup_name(backup.name) is None
        or not lp.long_path(backup).is_dir()
        or lp.is_link(backup)
    ):
        raise RestoreRefused(T("save_backup.not_a_backup", "{folder} is not one of this save folder's backups.",
                               folder=backup))


def plan_restore(save_folder: Path, backup: Path, slot: int | None = None) -> RestorePlan:
    """Work out exactly which files a restore replaces, adds and removes.

    Whole folder: the save folder becomes the backup -- every file in it is
    restored and every other file (outside Backups) is removed.

    One slot: only files that belong to that slot on both sides are touched.
    It is refused (RestoreRefused, nothing changed) when a file that names no
    slot differs between the backup and the save folder, because restoring the
    slot with or without it would leave the other saves inconsistent.
    """
    _require_backup_of(save_folder, backup)
    plan = RestorePlan(save_folder, backup, slot)
    # a long file kept under a short name: at its own place; every file where this save folder keeps it now
    contents = in_layout_of(save_folder, backup_contents(backup, plan.links))
    in_backup = set(contents)
    in_folder = set(files_to_back_up(save_folder, plan.links))
    plan.sources = contents
    for relative in sorted(in_backup | in_folder, key=lambda p: str(p).casefold()):
        here = relative in in_folder
        there = relative in in_backup
        if slot is not None:
            owner = file_slot(relative)
            if owner in ("engine log", SHARED):
                continue
            if owner != slot:
                if owner == "unknown" and not (
                    here and there and _same_file(save_folder / relative, contents[relative])
                ):
                    raise RestoreRefused(T("save_backup.whole_folder_only", "Only the whole save folder can be "
                                           "restored from this backup: {file} is a file that does not say which save "
                                           "it belongs to, and it is different in the backup.", file=relative))
                continue
        if here and there:
            if _same_file(save_folder / relative, contents[relative]):
                plan.unchanged.append(relative)
            else:
                plan.replace.append(relative)
        elif there:
            plan.add.append(relative)
        else:
            plan.remove.append(relative)
    _replace_for_the_router(plan)
    if slot is not None and not any(file_slot(p) == slot for p in in_backup):
        raise RestoreRefused(T("save_backup.nothing_for_slot", "This backup holds nothing for Save {slot}.",
                               slot=slot))
    # No file is written through a link (a junction or a symbolic link) in the save folder: it would land in the
    # place the link names.
    for relative in plan.replace + plan.add:
        link = lp.link_on_the_way(save_folder, relative)
        if link is not None:
            if link not in plan.links:
                plan.links.append(link)
            raise RestoreRefused(T("save_backup.link_in_the_way", "This backup cannot be restored: {file} would be "
                                   "written through {link}, a link (a junction or a symbolic link) to another "
                                   "place. Nothing was changed.", file=relative, link=link))
    # Every file the restore writes or removes stays inside the save folder and out of its Backups, wherever
    # its place came from (the Long Paths index's places are checked in long_places): checked before any write.
    for relative in plan.replace + plan.add + plan.remove:
        if not _inside(save_folder, save_folder / relative):
            raise RestoreRefused(T("save_backup.not_inside", "This backup cannot be restored: {file} is not a place "
                                   "inside {folder}. Nothing was changed.", file=relative, folder=save_folder.name))
    # A slot whose files all match the backup can still differ in the note of the fresh file its family uses: such a
    # slot is a change too (its files match, so the note is checked against them as they are now).
    import vf1_last_names
    held = noted_fresh_in(backup)
    by_files = _slots_by_files(plan)
    for each in ([slot] if slot is not None else range(1, 6)):
        if each in by_files:
            continue
        try:
            kinds = [kind for kind in (0, 1)
                     if vf1_last_names.sync_note(save_folder, [each], held, write=False, kinds=(kind,))]
        except vf1_last_names.NoteUnreadable as exc:
            raise RestoreRefused(T("save_backup.note_unreadable", "This backup cannot be restored right now: {error} "
                                   "Nothing was changed.", error=exc)) from exc
        if kinds:
            plan.note_slots.append(each)
            plan.note_kinds[each] = kinds
    return plan


def in_layout_of(save_folder: Path, contents: dict[Path, Path]) -> dict[Path, Path]:
    """A backup's ``contents`` with every file of the patcher's at the place ``save_folder`` uses now
    (vf1_save_layout.layout_place): a backup made before the short names is restored into them, and one made with them
    into the longer places while an older DLL still shares the save folder. Once the short names are used, a file the
    backup holds in several places goes back from the one the game read then (the one written last; a tie: the later
    layout's; never one the length rule left unread); the others stay in the backup. Before that, both longer places are
    kept as the backup has them."""
    used = layout.in_use(save_folder)
    same: dict[str, list[tuple[Path, Path, Path]]] = {}
    for relative, stored in contents.items():
        place = layout.layout_place(save_folder, relative) if used or layout.is_short(relative) else relative
        same.setdefault(str(place).casefold(), []).append((place, relative, stored))
    out: dict[Path, Path] = {}
    for copies in same.values():
        place, _relative, stored = max(copies, key=lambda c: layout.copy_rank(save_folder, c[1], c[2])) if len(copies) > 1 else copies[0]
        out[place] = stored
    return out


def _replace_for_the_router(plan: RestorePlan) -> None:
    """A file of a kind that moves (vf1_save_layout) that the backup holds in both of its places: the router reads the
    one written last (route; a tie: the save's own). The restore gives each copy it writes the backup's time (_place),
    but a copy it would leave unchanged keeps its live time, which may be newer than the backup's (written again with
    the same bytes), and the router would then read a different copy from the one it read when the backup was made.
    Such a copy (one whose time is not the backup's) is replaced from the backup (the same bytes, the backup's time),
    so the router chooses as it did then, also when no file's bytes changed (the plan counts it: a restore is never
    "nothing to restore" while the router would read another copy)."""
    unchanged = {relative: relative for relative in plan.unchanged}     # its name as the save folder spells it
    restored = set(unchanged) | set(plan.replace) | set(plan.add)

    def written(relative: Path, live: bool) -> int:
        source = plan.save_folder / relative if live else plan.sources.get(relative, plan.backup / relative)
        return os.stat(lp.long_path(source)).st_mtime_ns

    for relative in list(plan.sources):
        kind = layout.data_kind(relative)
        if kind is None or not layout.is_older_layout(relative) or not re.fullmatch(
                r"Virtual Families\d+\.ldw" + re.escape(layout.KINDS[kind]), relative.name, re.IGNORECASE):
            continue                       # each save file's pair once, from its older place (a helper file follows)
        pair = layout.relative_places(kind, relative.name)[:2]       # with the short names, a file has one place
        if len(pair) < 2 or not all(p in restored for p in pair) or not any(p in unchanged for p in pair):
            continue
        older, own = pair
        then = written(older, False) > written(own, False)
        if (written(older, older in unchanged) > written(own, own in unchanged)) == then:
            continue
        for copy in pair:
            if copy in unchanged and written(copy, True) != written(copy, False):
                plan.unchanged.remove(unchanged[copy])
                plan.replace.append(unchanged[copy])
    plan.replace.sort(key=lambda p: str(p).casefold())


def _place(source: Path, target: Path) -> None:
    """Replace ``target`` with a verified copy of ``source``, atomically.

    The copy is written beside the target, checked against the source by size
    and SHA-256, and only then moved over the target with os.replace, so the
    target is at every moment either its old file or the new one.
    """
    lp.long_path(target.parent).mkdir(parents=True, exist_ok=True)
    expected = _hash_file(source)
    while True:
        temp = lp.temporary_beside(target)
        try:
            writer = lp.long_path(temp).open("xb")     # a name nothing else holds
        except FileExistsError:
            continue
        break
    try:
        with lp.long_path(source).open("rb") as reader, writer:
            while True:
                chunk = reader.read(HASH_CHUNK)
                if not chunk:
                    break
                writer.write(chunk)
        if _hash_file(temp) != expected:
            raise BackupError(T("save_backup.restored_copy_no_match", "The restored copy of {file} did not match the "
                                "backup.", file=target.name))
        kept = lp.long_path(source).stat()
        _keep_times(temp, (kept.st_atime_ns, kept.st_mtime_ns))
        os.replace(lp.long_path(temp), lp.long_path(target))
    finally:
        if lp.long_path(temp).exists():
            lp.long_path(temp).unlink()
    if _hash_file(target) != expected:
        raise BackupError(T("save_backup.restored_no_match", "{file} did not match the backup after it was restored.",
                            file=target.name))


@dataclass
class RestoreResult:
    plan: RestorePlan
    before_restore: BackupResult | None


def _game_running(save_folder: Path, processes: ProcessController) -> int:
    return len(processes.find(game_exe_name(save_folder)))


def restore_backup(
    save_folder: Path,
    backup: Path,
    slot: int | None = None,
    processes: ProcessController | None = None,
    now: datetime | None = None,
) -> RestoreResult:
    """Restore ``backup`` (all of it, or one slot) into ``save_folder``.

    Refused while the game is running. First backs the current state up as
    "<date> Before Restore", then applies the plan file by file. On
    any failure every file already changed is put back from that before-
    restore backup, and the error says whether that succeeded.
    """
    controller = processes if processes is not None else WindowsProcesses()
    if _game_running(save_folder, controller):
        raise RestoreRefused(T("save_backup.restore_running", "{exe} is running. Quit the game from its own menu "
                               "first: a running game writes its village over the restored save the next time it "
                               "saves (by itself every 10 minutes, or when it quits). Nothing was changed.",
                               exe=game_exe_name(save_folder)))
    plan = plan_restore(save_folder, backup, slot)
    if plan.changes == 0:
        return RestoreResult(plan, None)
    before = None
    if files_to_back_up(save_folder):
        before = copy_save_folder(save_folder, now, suffix=BEFORE_RESTORE)
    # The game could have been started while the safety backup was made.
    if _game_running(save_folder, controller):
        raise RestoreRefused(T("save_backup.started_during_restore", "{exe} was started during the restore, so it "
                               "was stopped before anything was changed. Your current saves are also in {place}.",
                               exe=game_exe_name(save_folder),
                               place=before.backup_folder if before else T("save_backup.the_save_folder",
                                                                           "the save folder")))
    done: list[Path] = []
    notes: list = []
    started = T("save_backup.started_restore_again", "{exe} was started during the restore. Quit it from its own menu "
                "and restore again.", exe=game_exe_name(save_folder))
    try:
        for relative in plan.replace + plan.add:
            if _game_running(save_folder, controller):
                raise BackupError(started)
            done.append(relative)
            _place(plan.sources.get(relative, backup / relative), save_folder / relative)
        for relative in plan.remove:
            if _game_running(save_folder, controller):
                raise BackupError(started)
            done.append(relative)
            lp.long_path(save_folder / relative).unlink()
        # vf1last.dll's note of the fresh file each family uses matches the restored files (Codex on #331)
        import vf1_last_names
        notes = vf1_last_names.sync_note(save_folder, restored_slots(plan), noted_fresh_in(backup))
    except (OSError, BackupError) as exc:
        import vf1_last_names
        problems = vf1_last_names.restore_notes(notes) + _roll_back(save_folder, before, done)
        if problems:
            raise BackupError(T("save_backup.restore_failed_not_put_back", "The restore failed ({error}) and some "
                                "files could not be put back: {files}. Your saves as they were before the restore are "
                                "in {place}.", error=exc, files=", ".join(problems),
                                place=before.backup_folder if before else T("save_backup.no_files",
                                                                            "(no files)"))) from exc
        raise BackupError(T("save_backup.restore_failed_put_back", "The restore failed ({error}). Every file was put "
                            "back as it was; nothing changed.", error=exc)) from exc
    note_restore(plan, before, now or datetime.now())
    return RestoreResult(plan, before)


RESTORED = "Backup restored"


def link_refusal(link: Path) -> str:
    """A tool's words for refusing to write through ``link`` (vf1_long_paths.link_in_the_way). The save's files belong
    together (a sidecar names the save's hash and size, the Names file its short forms), so a tool that would write
    one of them through a link changes none of them: one skipped would leave the others disagreeing with it."""
    return T("save_backup.link_refusal", "{link} is a link (a junction or a symbolic link) to another place. Nothing "
             "is ever written through a link, so nothing was changed.", link=lp.shown_path(link))


def restored_slots(plan: RestorePlan) -> list[int]:
    """The slots a restore changed: the one restored, or each slot (1 to 5) a file of a whole-folder restore names or
    whose note lines it sets (plan.note_slots)."""
    return [plan.slot] if plan.slot is not None else sorted(set(_slots_by_files(plan)) | set(plan.note_slots))


def _slots_by_files(plan: RestorePlan) -> list[int]:
    """Each slot (1 to 5) a file the plan replaces, adds or removes belongs to (a one-slot plan: that slot, when any)."""
    changed = plan.replace + plan.add + plan.remove
    if plan.slot is not None:
        return [plan.slot] if changed else []
    return sorted({owner for owner in (file_slot(p) for p in changed) if isinstance(owner, int) and 1 <= owner <= 5})


def note_restore(plan: RestorePlan, before: BackupResult | None, when: datetime) -> list[Path]:
    """One "Backup restored" record in the Family History log of each slot the restore changed (the owner, 2026-12-06:
    "everything is important and must be logged"), at the end of the log as it is after the restore (the backup's own,
    when the backup holds one), so the log says the family went back. A slot with no log gets none (no log is ever
    started); a log that cannot be written is left as it is. Returns the files written."""
    import vf1_history_notes as notes
    written: list[Path] = []
    for slot in restored_slots(plan):
        lines = [f"  Restored from: {plan.backup.name}",
                 f"  Restored: {f'Save {slot}' if plan.slot is not None else 'the whole save folder'}"]
        if before is not None:
            lines.append(f"  The saves before the restore: {before.backup_folder.name}")
        lines.append("  How: Restore Saves")
        try:
            path = notes.append(plan.save_folder, slot, RESTORED, lines, when,
                                notes.save_generation(plan.save_folder, slot))
        except OSError:
            continue
        if path is not None:
            written.append(path)
    return written


def _roll_back(save_folder: Path, before: BackupResult | None, done: list[Path]) -> list[str]:
    problems: list[str] = []
    try:
        stored = backup_contents(before.backup_folder) if before else {}
    except OSError:
        stored = {}
    for relative in reversed(done):
        target = save_folder / relative
        original = stored.get(relative, before.backup_folder / relative) if before else None
        try:
            if original is not None and lp.long_path(original).is_file():
                # The before-restore backup's family saves are Paused; such a save goes back byte for byte
                # as it was, from the bytes kept when it was copied.
                if relative in before.unpaused_bytes:
                    _write_save(target, before.unpaused_bytes[relative],
                                lp.long_path(target).read_bytes() if lp.long_path(target).exists() else b"")
                    kept = lp.long_path(original).stat()
                    _keep_times(target, (kept.st_atime_ns, kept.st_mtime_ns))
                else:
                    _place(original, target)
            elif lp.long_path(target).exists():
                lp.long_path(target).unlink()
        except (OSError, BackupError):
            problems.append(str(relative))
    return problems


DELETING = " Delete"


def _clear_read_only(path: str) -> None:
    """Clear the read-only attribute, which OneDrive and Explorer set on folders."""
    try:
        os.chmod(lp.long_path(path), stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass


def delete_backup(save_folder: Path, backup: Path) -> None:
    """Delete one backup folder, which must be one of this save folder's backups.

    The folder is first renamed "... Delete", which takes it off the list
    in one step, so a delete that is interrupted part-way never leaves a
    half-emptied folder that still looks like a usable backup.
    """
    _require_backup_of(save_folder, backup)
    doomed = backup.with_name(backup.name + DELETING)
    try:
        lp.long_path(backup).rename(lp.long_path(doomed))
    except OSError as exc:
        raise BackupError(T("save_backup.not_deleted", "The backup could not be deleted ({error}); nothing was "
                            "deleted. If another program has it open, close that and try again.", error=exc)) from exc

    def retry_writable(function, path, _error):
        _clear_read_only(path)
        parent = os.path.dirname(path)
        if parent:
            _clear_read_only(parent)
        function(path)

    last: OSError | None = None
    for _attempt in range(DELETE_ATTEMPTS):
        try:
            # A link inside goes as a link (never anything in the place it names: vf1_long_paths.remove_tree).
            lp.remove_tree(doomed, onexc=retry_writable)
            return
        except FileNotFoundError:
            return
        except OSError as exc:
            last = exc
            time.sleep(DELETE_RETRY_SECONDS)
    raise BackupError(T("save_backup.not_removed", "The backup was taken off the list but its folder could not be "
                        "removed completely ({error}). You can delete {folder} yourself; it is no longer a usable "
                        "backup.", error=last, folder=doomed))
