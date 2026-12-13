"""Where a copy of Virtual Families saves: the player's save root, the LDW folder and the executable's stem.

The owner, 2026-12-11: "Custom Save Folder Location for each of the games or all of them.  The default location =
Documents\\LDW\\(Game Name) but I would like players to have the ability to select their own locations."  And: "all
patchers MUST use the SAME APPROACH!"  This is the Virtual Villagers Fun Patcher's src/vv_save_folder.py (its branch
laptop/custom-save-folder, 5f102974e), with this patcher's names: the player picks, per patched copy, a folder that
stands in for Documents (the "save root"); the game keeps making LDW\\<stem> inside it.  Nothing picked = Documents,
as the stock game.

The choice is one file in the patcher's files folder beside the executable, "VF1 Save Folder.txt" (the Virtual
Villagers companion, native/vvfp_save_folder/ byte for byte, built as "VF1 Save Folder.dll", reads the same format
in save_root.h and applies it in the game):

    version=1
    folder=D:\\My Saves

The stem is the executable's name up to its FIRST dot, as the game cuts it (MakePath 0x402FC0):
"Virtual Families - Modded 1.5.exe" saves in "...\\LDW\\Virtual Families - Modded 1".

A switch of folders copies everything in the folder in use to the new one, checking every file, and only then is the
choice file written (the owner, 2026-12-11).  Nothing here moves or deletes a save.
"""
from __future__ import annotations

import ctypes
import datetime
import hashlib
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from vf1_window_text import T, W

PATCHER_FILES_FOLDER = "Virtual Families 1 Patcher Files"
COMPANION = "VF1 Save Folder.dll"
CHOICE_FILE = "VF1 Save Folder.txt"
CHOICE_VERSION = 1
# The longest save root: room under MAX_PATH for "\LDW\<stem>\<the game's and the patcher's files>"
# (native/vvfp_save_folder/save_root.h SAVE_ROOT_LIMIT is the same number).
ROOT_LIMIT = 150
LDW = "LDW"
# The companion's own log beside it: written only when the save root could not be used (at the game's start, or
# during play).
LOG_FILE = "VF1 Save Folder Log.txt"
# The patcher's log of every switch of folders, beside it too.
SWITCH_LOG = "VF1 Save Folder Switch Log.txt"
BACKUPS = "Save Folder Backups"
KEEP_COPIED = "copied"          # the files being copied from the folder in use replace the target's
KEEP_EXISTING = "existing"      # the target's own files stay; those are not copied
CLOUD_NOTE = W("save_folder.cloud_note",
               "Cloud syncing (OneDrive and the like) can lock a save file for a moment while it uploads.")

# The save roots the player picked for any copy (the patcher window remembers them), so the tools that list every
# save folder (Back Up Saves, Restore Saves, Copy Player Slot ...) find saves kept there too.
_remembered_roots: list[Path] = []

_LONG_PREFIX = "\\\\?\\"
_LONG_UNC_PREFIX = "\\\\?\\UNC\\"


class SaveRootError(ValueError):
    """A save root the patcher will not use (the message says why, for the player)."""


class SwitchError(SaveRootError):
    """A switch that could not finish: the choice file must not be written, and nothing is switched."""


@dataclass(frozen=True)
class Choice:
    """A copy's choice file.  `root` None = the default (Documents); `usable` False = a file that is there but is
    not a usable choice (the game then saves in Documents, as the stock game)."""

    root: Path | None
    usable: bool = True


def long_path(path: str | os.PathLike[str]) -> Path:
    """``path`` made absolute, in the \\\\?\\ form on Windows (vf1_patcher.long_path)."""
    text = os.fspath(path)
    if sys.platform != "win32":
        return Path(os.path.abspath(text))
    if text.startswith(_LONG_PREFIX):
        return Path(text)
    text = os.path.abspath(text)
    if text.startswith("\\\\"):
        return Path(_LONG_UNC_PREFIX + text[2:])
    return Path(_LONG_PREFIX + text)


def shown(path: str | os.PathLike[str]) -> str:
    """A path as the player reads it (without the \\\\?\\ prefix)."""
    text = os.fspath(path)
    if text.startswith(_LONG_UNC_PREFIX):
        return "\\\\" + text[len(_LONG_UNC_PREFIX):]
    return text[len(_LONG_PREFIX):] if text.startswith(_LONG_PREFIX) else text


def exe_stem(exe: str | os.PathLike[str]) -> str:
    """The executable's name up to its first dot: the game's save folder name."""
    name = Path(exe).name
    return name.split(".", 1)[0]


def patcher_files_folder(exe: str | os.PathLike[str]) -> Path:
    return Path(exe).parent / PATCHER_FILES_FOLDER


def choice_path(exe: str | os.PathLike[str]) -> Path:
    return patcher_files_folder(exe) / CHOICE_FILE


def ships_companion(exe: str | os.PathLike[str]) -> bool:
    """Whether this copy was patched with the save folder companion (then a change is only the choice file)."""
    return (patcher_files_folder(exe) / COMPANION).is_file()


def parse_choice(data: bytes) -> Choice:
    """Read the file's bytes as native/vvfp_save_folder/save_root.h does."""
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return Choice(None, usable=False)
    version: int | None = None
    folder: str | None = None
    for raw in text.split("\n"):
        line = raw.rstrip("\r").lstrip(" \t")
        if not line or line.startswith(";"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            continue
        if key.casefold() == "version":
            if not value.isascii() or not value.isdigit():
                return Choice(None, usable=False)
            version = int(value)
        elif key.casefold() == "folder":
            folder = value
    if version != CHOICE_VERSION or folder is None:
        return Choice(None, usable=False)
    folder = folder.rstrip(" \t")
    if not folder:
        return Choice(None)
    try:
        return Choice(normalize_root(folder))
    except SaveRootError:
        return Choice(None, usable=False)


def normalize_root(folder: str | os.PathLike[str]) -> Path:
    """An absolute save root without trailing separators ("D:" becomes "D:\\"); SaveRootError otherwise."""
    text = str(folder).replace("/", "\\")
    while len(text) > 3 and text.endswith("\\") and not text.endswith(":\\"):
        text = text[:-1]
    if len(text) == 2 and text[1] == ":":
        text += "\\"
    drive = len(text) >= 3 and text[0].isascii() and text[0].isalpha() and text[1:3] == ":\\"
    share = text.startswith("\\\\") and len(text) >= 5 and text[2] not in "?."
    if not (drive or share):
        raise SaveRootError(T("save_folder.whole_path", "Pick a whole folder path, such as D:\\My Saves."))
    if len(text) > ROOT_LIMIT:
        raise SaveRootError(T("save_folder.path_too_long", "That folder's path is {over} characters too long (at most "
                              "{limit}).", over=len(text) - ROOT_LIMIT, limit=ROOT_LIMIT))
    bad = set('"<>|*?') | {chr(c) for c in range(32)}
    if any(ch in bad for ch in text) or ":" in text[2:]:
        raise SaveRootError(T("save_folder.bad_character",
                              "That folder's name has a character Windows does not allow in a path."))
    return Path(text)


def read_choice(exe: str | os.PathLike[str]) -> Choice:
    """The copy's choice; no file = the default."""
    try:
        data = long_path(choice_path(exe)).read_bytes()
    except FileNotFoundError:
        return Choice(None)
    except OSError:
        return Choice(None, usable=False)
    if len(data) >= 4096:
        return Choice(None, usable=False)
    return parse_choice(data)


def choice_text(root: str | os.PathLike[str] | None) -> str:
    """The file's text for `root` (None or "" = the default)."""
    value = "" if root is None or str(root).strip() == "" else str(normalize_root(str(root).strip()))
    return ("; The folder that stands in for Documents for this copy of the game: its saves are in\n"
            "; <folder>\\LDW\\<the game's name>.  Empty = Documents.  Set it in the Virtual Families 1 Fun Patcher.\n"
            f"version={CHOICE_VERSION}\nfolder={value}\n")


def write_choice(folder: str | os.PathLike[str], root: str | os.PathLike[str] | None) -> Path:
    """Write the choice file into the patcher's files folder `folder`, atomically (a temporary file, then a
    replace), so the game never reads half a file."""
    target = long_path(Path(folder) / CHOICE_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_bytes(choice_text(root).encode("utf-8"))
    os.replace(temporary, target)
    return target


def documents_folder() -> Path | None:
    """The real Documents folder, as Windows resolves it (it follows a Documents moved to OneDrive), or None.

    SHGetKnownFolderPath(FOLDERID_Documents); no home-relative guess, which would only make a tool report "no saves
    found" for a player whose saves are elsewhere."""
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        folder_id = GUID(0xFDD39AD0, 0x238F, 0x46AF,
                         (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE,
                                                 ctypes.POINTER(ctypes.c_wchar_p)]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ole32.CoTaskMemFree.restype = None
        result = ctypes.c_wchar_p()
        status = shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(result))
        try:
            if status == 0 and result.value:
                return Path(result.value)
        finally:
            ole32.CoTaskMemFree(ctypes.cast(result, ctypes.c_void_p))
    except (OSError, AttributeError):
        pass
    return None


def save_root_for(exe: str | os.PathLike[str], documents: Path | None = None) -> Path | None:
    """The folder that stands in for Documents for this copy: its chosen root, else Documents."""
    choice = read_choice(exe)
    if choice.root is not None:
        return choice.root
    return documents if documents is not None else documents_folder()


def save_folder_for(exe: str | os.PathLike[str], documents: Path | None = None) -> Path | None:
    """<save root>\\LDW\\<stem>: where this copy's game saves."""
    root = save_root_for(exe, documents)
    return None if root is None else root / LDW / exe_stem(exe)


def remember_roots(roots) -> list[Path]:
    """Set the save roots the tools also search (the patcher window's remembered list); returns them."""
    global _remembered_roots
    found: list[Path] = []
    for root in roots or ():
        try:
            path = normalize_root(str(root))
        except (SaveRootError, TypeError):
            continue
        if all(os.path.normcase(str(path)) != os.path.normcase(str(other)) for other in found):
            found.append(path)
    _remembered_roots = found
    return list(found)


def remembered_roots() -> list[Path]:
    return list(_remembered_roots)


def ldw_folders(documents: Path | None) -> list[Path]:
    """Every LDW folder a game may save in: Documents' first, then each remembered save root's."""
    folders: list[Path] = []
    seen: set[str] = set()
    for root in ([documents] if documents is not None else []) + _remembered_roots:
        folder = root / LDW
        key = os.path.normcase(str(folder))
        if key not in seen:
            seen.add(key)
            folders.append(folder)
    return folders


def folder_label(folder: Path, folders: list[Path]) -> str:
    """A save folder's name in a list; with the save root it is in when another listed folder has the same name."""
    same = [f for f in folders if f.name.casefold() == Path(folder).name.casefold()]
    return Path(folder).name if len(same) <= 1 else f"{Path(folder).name} ({Path(folder).parent.parent})"


# ---------------------------------------------------------------------------
# Checks made when the player picks a folder
# ---------------------------------------------------------------------------

def _ansi_spellable(path: Path) -> bool:
    """Whether the game's ANSI API can spell the folder: exactly in the ANSI code page, or as its 8.3 short name
    (the folder must exist for the second)."""
    text = str(path)
    if sys.platform != "win32":
        return text.isascii()
    kernel32 = ctypes.windll.kernel32

    def exact(value: str) -> bool:
        lost = ctypes.c_int(0)
        size = kernel32.WideCharToMultiByte(0, 0x400, value, -1, None, 0, None, ctypes.byref(lost))
        return size > 0 and not lost.value

    if exact(text):
        return True
    buffer = ctypes.create_unicode_buffer(260)
    n = kernel32.GetShortPathNameW(text, buffer, 260)
    return 0 < n < 260 and exact(buffer.value)


def _is_cloud_synced(path: Path) -> bool:
    text = os.path.normcase(str(path))
    for variable in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        value = os.environ.get(variable)
        if value and (text + "\\").startswith(os.path.normcase(value.rstrip("\\")) + "\\"):
            return True
    return any(part.casefold().startswith("onedrive") for part in path.parts[1:])


def last_problem(exe: str | os.PathLike[str]) -> str | None:
    """The last line of the companion's log beside it (written only when the save root could not be used: at the
    game's start, or during play), or None."""
    log = long_path(patcher_files_folder(exe) / LOG_FILE)
    try:
        lines = [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
    except OSError:
        return None
    return lines[-1] if lines else None


def check_root(root: str | os.PathLike[str], game_folders=()) -> tuple[Path, list[str]]:
    """Check a folder the player picked.  Returns the normalized root and the warnings to show; raises
    SaveRootError for a folder the patcher refuses (the message says why): one the game could not write, or one
    whose name the game's ANSI calls cannot spell with no 8.3 short name either (the owner, 2026-12-11).  A
    removable or network drive gets no warning when it is picked (if it is not connected when the game starts, the
    companion uses Documents for that session and says so once); a OneDrive folder gets the owner's one-line note.
    The folder is made when missing, the way the game would make it, and a test file is written and removed to be
    sure it can be written."""
    path = normalize_root(root)
    warnings: list[str] = []
    resolved = os.path.normcase(str(path))
    if any(part.casefold() == LDW.casefold() for part in path.parts[1:]):
        raise SaveRootError(T("save_folder.not_ldw", "Pick the folder that holds LDW, not the LDW folder or one inside "
                              "it: the game makes LDW\\<game name> inside the folder you pick."))
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "SystemRoot"):
        value = os.environ.get(variable)
        protected = os.path.normcase(value.rstrip("\\")) if value else ""
        if protected and (resolved == protected or resolved.startswith(protected + "\\")):
            raise SaveRootError(T("save_folder.not_program_files", "Pick a folder outside Program Files and Windows: "
                                  "Windows would quietly keep the saves somewhere else."))
    for folder in game_folders:
        game = os.path.normcase(str(Path(folder)))
        if resolved == game or resolved.startswith(game.rstrip("\\") + "\\"):
            raise SaveRootError(T("save_folder.not_game_folder", "Pick a folder outside the game's folder: "
                                  "reinstalling or re-patching the game could remove it."))
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SaveRootError(T("save_folder.cannot_make", "That folder cannot be made: {error}.",
                              error=exc.strerror or exc)) from exc
    probe = path / ".vf1-save-folder-check.tmp"
    try:
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as exc:
        raise SaveRootError(T("save_folder.cannot_save", "The game could not save in that folder: {error}.",
                              error=exc.strerror or exc)) from exc
    if not _ansi_spellable(path):
        raise SaveRootError(T("save_folder.not_spellable", "The game cannot use that folder's name: the game spells "
                              "folder names in your Windows language's code page, that name has letters outside it, "
                              "and the drive keeps no short (8.3) names to use instead.  Pick another folder, or "
                              "rename it."))
    if _is_cloud_synced(path):
        warnings.append(T(CLOUD_NOTE))
    if path.parent == path:
        warnings.append(T("save_folder.drive_top", "That is the top of a drive: the game's LDW folder will be made "
                          "there."))
    return path, warnings


# ---------------------------------------------------------------------------
# Switching folders: everything is copied and verified (copy, never move)
# ---------------------------------------------------------------------------

def _digest(path: Path) -> tuple[int, str]:
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
            size += len(block)
    return size, h.hexdigest()


def files_in(folder: Path) -> list[Path]:
    """Every file under `folder`, relative to it (no junction or link is entered)."""
    base = long_path(folder)
    if not base.is_dir():
        return []
    found: list[Path] = []
    for current, folders, files in os.walk(base, followlinks=False):
        folders[:] = [name for name in folders if not os.path.islink(os.path.join(current, name))]
        for name in files:
            found.append(Path(current, name).relative_to(base))
    return sorted(found)


def is_backup_folder(path: Path) -> bool:
    """Whether `path` is (or is inside) an LDW\\Save Folder Backups folder: never a live save folder."""
    parts = [part.casefold() for part in Path(path).parts]
    return any(a == LDW.casefold() and b == BACKUPS.casefold() for a, b in zip(parts, parts[1:]))


@dataclass
class SwitchPlan:
    """Moving a copy from the save folder in use to another one: what is copied, and which files of the same name
    the target already holds."""
    source: Path                # the folder in use: <root>\LDW\<stem>
    destination: Path           # the new one: <new root>\LDW\<stem>
    files: list[Path]           # every file under `source`, relative
    clashes: list[Path]         # those the target already holds, relative
    backup: Path                # <new root>\LDW\Save Folder Backups\<stem> <yyyy-mm-dd hh-mm>


@dataclass
class SwitchResult:
    copied: list[Path]
    kept: list[Path]            # the target's own files, kept (KEEP_EXISTING)
    backed_up: list[Path]       # the target's files of the same name, copied to `backup` first
    backup: Path | None


def _stamp(now) -> str:
    return now.strftime("%Y-%m-%d %H-%M")


def plan_switch(source: Path, destination: Path, now=None) -> SwitchPlan:
    """Everything in the folder in use is copied to the new one (the owner, 2026-12-11: "anything that normally goes
    in the default saves folder gets copied to the "custom" one"): the saves, the game's log, the patcher's data
    folders, every file and subfolder."""
    now = now or datetime.datetime.now()
    files = files_in(source) if long_path(source).is_dir() else []
    target = long_path(destination)
    clashes = [relative for relative in files if (target / relative).exists()]
    backups = Path(destination).parent / BACKUPS
    backup = backups / f"{Path(destination).name} {_stamp(now)}"
    n = 2
    while long_path(backup).exists():
        backup = backups / f"{Path(destination).name} {_stamp(now)} ({n})"
        n += 1
    return SwitchPlan(Path(source), Path(destination), files, clashes, backup)


def _when(path: Path) -> str:
    try:
        return datetime.datetime.fromtimestamp(long_path(path).stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    except (OSError, ValueError, OverflowError):
        return T("save_folder.date_unknown", "date unknown")


def clash_lines(plan: SwitchPlan, limit: int = 12) -> list[str]:
    """The files the target already holds, grouped by what they are (a top-level file, or a folder of files), with
    the dates of both copies where they can be read."""
    groups: dict[str, list[Path]] = {}
    for relative in plan.clashes:
        key = relative.parts[0] if len(relative.parts) > 1 else str(relative)
        groups.setdefault(key, []).append(relative)
    lines = []
    for key, members in groups.items():
        if len(members) == 1 and str(members[0]) == key:
            lines.append(T("save_folder.clash_file", "{file}: being copied {copied}, already there {there}",
                           file=key, copied=_when(plan.source / key), there=_when(plan.destination / key)))
        else:
            lines.append(T("save_folder.clash_folder", "{folder}\\ ({count} {count: one=file | other=files})",
                           folder=key, count=len(members)))
    if len(lines) > limit:
        lines = lines[:limit] + [T("save_folder.clash_more", "...and {count} more", count=len(lines) - limit)]
    return lines


def _copy_verified(source: Path, destination: Path) -> None:
    """Copy one file through a temporary file beside the destination, then replace; the copy's size and SHA-256
    must match the source's."""
    source = long_path(source)
    destination = long_path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".vf1-copy.tmp")
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()          # only ever our own half-written temporary file
    if _digest(source) != _digest(destination):
        raise OSError(f"the copy does not match the original ({destination.name})")


def switch_log(exe: str | os.PathLike[str], lines: list[str]) -> None:
    """Append to the copy's switch log in its patcher files folder (every switch, what was copied and kept)."""
    log = long_path(patcher_files_folder(exe) / SWITCH_LOG)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8", newline="\r\n") as handle:
            for line in lines:
                handle.write(f"{stamp}  {line}\n")
    except OSError:
        pass


def apply_switch(plan: SwitchPlan, keep: str = KEEP_COPIED, log=None) -> SwitchResult:
    """Copy the folder in use to the new one (the owner's "Ask each time", 2026-12-11):

    1. The target's files of the same name are first copied to `plan.backup` and verified (size and SHA-256).
    2. Every file is copied and verified; a file of the same name is replaced (KEEP_COPIED) or left as it is
       (KEEP_EXISTING).
    3. Only when everything verified may the caller write the choice file.  Any failure raises SwitchError naming
       what failed; the caller then writes nothing, so the game keeps the folder in use.

    Nothing is ever deleted: the folder in use is only read, and a replaced file's older copy is in the backup."""
    if keep not in (KEEP_COPIED, KEEP_EXISTING):
        raise ValueError(keep)
    log = log if log is not None else (lambda lines: None)
    log([f"Switch: {plan.source} -> {plan.destination}: {len(plan.files)} file(s), {len(plan.clashes)} already "
         f"there ({'replaced by the copied ones' if keep == KEEP_COPIED else 'kept'})."])
    failed: list[str] = []
    backed_up: list[Path] = []
    for relative in plan.clashes:
        try:
            _copy_verified(plan.destination / relative, plan.backup / relative)
            backed_up.append(relative)
        except OSError as exc:
            failed.append(f"{relative} (backup: {shown(str(exc.strerror or exc))})")
    if failed:
        log([f"Switch stopped: the backup of {len(failed)} file(s) failed: " + "; ".join(failed)])
        raise SwitchError(_failure(T("save_folder.while_backing_up", "backing up the files already in the new "
                                     "folder"), failed, plan))
    if backed_up:
        log([f"Backed up {len(backed_up)} file(s) of the new folder to {plan.backup}."])
    clashes = {os.path.normcase(str(p)) for p in plan.clashes}
    copied: list[Path] = []
    kept: list[Path] = []
    for relative in plan.files:
        if os.path.normcase(str(relative)) in clashes and keep == KEEP_EXISTING:
            kept.append(relative)
            continue
        try:
            _copy_verified(plan.source / relative, plan.destination / relative)
            copied.append(relative)
        except OSError as exc:
            failed.append(f"{relative} ({shown(str(exc.strerror or exc))})")
    if failed:
        log([f"Switch stopped: {len(failed)} file(s) failed to copy: " + "; ".join(failed)])
        raise SwitchError(_failure(T("save_folder.while_copying", "copying"), failed, plan))
    log([f"Copied and verified {len(copied)} file(s); kept {len(kept)} already there."])
    return SwitchResult(copied, kept, backed_up, plan.backup if backed_up else None)


def _failure(what: str, failed: list[str], plan: SwitchPlan) -> str:
    listed = "\n".join(failed[:8]) + ("\n..." if len(failed) > 8 else "")
    return (T("save_folder.switch_stopped", "The switch stopped while {what}, so the save folder was NOT changed: "
              "the game keeps using {folder}.", what=what, folder=plan.source)
            + "\n\n" + listed + "\n\n" + T("save_folder.originals_untouched", "The originals are untouched.")
            + (" " + T("save_folder.older_copies_in", "The older copies of the files already in the new folder are "
                       "in {backup}.", backup=plan.backup) if long_path(plan.backup).exists() else ""))
