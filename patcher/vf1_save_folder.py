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
choice file written (the owner, 2026-12-11).  Nothing here moves or deletes a save.  "Everything" is every file the
game and the patcher keep for the copy under the save root's LDW folder (inventory; the owner, 2026-12-12: "how about
existing files and backups and everythng? i want that too!"), and the choice file records the root used before
(previous=), so the Save Folder window's Copy Everything Here Now can copy from it again.
"""
from __future__ import annotations

import ctypes
import datetime
import hashlib
import os
import shutil
import sys
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import vf1_long_paths as lp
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
# The file at its longest (save_root.h SAVE_ROOT_FILE_CAP): a longer file is not a choice.
CHOICE_FILE_CAP = 16384
# The companion's one notice at the game's start, shown in the copy's language when the choice file carries it
# (notice_title= and notice_text=, save_root.h).  The English is the companion's own; "%s" is the folder the session
# saves in, which the companion fills in.
NOTICE_TITLE = W("save_folder.notice_title", "Save Folder")
NOTICE_TEXT = W("save_folder.notice_text", "Your chosen save folder couldn't be used; this session saves to %s.")
NOTICE_TITLE_CAP = 64       # wide characters (UTF-16 units), as the companion counts them
NOTICE_TEXT_CAP = 1024
# A drive's file times can be up to 2 seconds off (FAT and exFAT, most USB drives): not a newer save.
TIME_SLACK = 2.0
KEEP_COPIED = "copied"          # the files being copied from the folder in use replace the target's
KEEP_EXISTING = "existing"      # the target's own files stay; those are not copied
CLOUD_NOTE = W("save_folder.cloud_note",
               "Cloud syncing (OneDrive and the like) can lock a save file for a moment while it uploads.")

# The save roots the player picked for any copy (the patcher window remembers them), so the tools that list every
# save folder (Back Up Saves, Restore Saves, Copy Player Slot ...) find saves kept there too.
_remembered_roots: list[Path] = []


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
    # The save root the copy used before its last switch ("" = Documents; None = not known): where Copy Everything
    # Here Now copies from.  The companion ignores this line.
    previous: str | None = None
    notice_title: str | None = None     # the notice's words in the copy's language, when the file has usable ones
    notice_text: str | None = None


# long_path: ``path`` made absolute, in the \\\\?\\ form on Windows; shown: a path (or an error's text) as the
# player reads it, without that prefix. One helper for the patcher and every save tool (vf1_long_paths).
long_path = lp.long_path
shown = lp.shown_path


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
    return lp.long_path(patcher_files_folder(exe) / COMPANION).is_file()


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
    previous: str | None = None
    notice: dict[str, str] = {}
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
        elif key.casefold() == "previous":
            previous = value
        elif key.casefold() in ("notice_title", "notice_text"):
            notice[key.casefold()] = value
    if version != CHOICE_VERSION or folder is None:
        return Choice(None, usable=False)
    if previous is not None:
        previous = previous.rstrip(" \t")
        if previous:
            try:
                previous = str(normalize_root(previous))
            except SaveRootError:
                previous = None             # not a folder: not known
    words = {"notice_title": unescape_notice(notice.get("notice_title"), NOTICE_TITLE_CAP),
             "notice_text": unescape_notice(notice.get("notice_text"), NOTICE_TEXT_CAP)}
    folder = folder.rstrip(" \t")
    if not folder:
        return Choice(None, previous=previous, **words)
    try:
        return Choice(normalize_root(folder), previous=previous, **words)
    except SaveRootError:
        return Choice(None, usable=False)


def _wide_length(text: str) -> int:
    return len(text) + sum(ch > "\uffff" for ch in text)         # UTF-16 units; a lone surrogate counts as one


def escape_notice(text: str) -> str | None:
    """A notice line's value: a line break as "\\n", a backslash as "\\\\", nothing else escaped.  None when the
    text has another control character (a tab is a space), so the companion shows its English."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    if any(ord(ch) < 0x20 and ch != "\n" or ord(ch) == 0x7F for ch in text):
        return None
    return text.replace("\\", "\\\\").replace("\n", "\\n")


def unescape_notice(value: str | None, cap: int) -> str | None:
    """A notice line's text as the companion reads it (save_root.h save_root_notice), or None when it would show its
    English: missing, empty, another escape, a control character, or longer than `cap`."""
    if not value:
        return None
    out: list[str] = []
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "\\":
            if i + 1 >= len(value) or value[i + 1] not in "n\\":
                return None
            out.append("\n" if value[i + 1] == "n" else "\\")
            i += 2
            continue
        if ord(ch) < 0x20 or ord(ch) == 0x7F:
            return None
        out.append(ch)
        i += 1
    text = "".join(out)
    return text if _wide_length(text) <= cap else None


def notice_for(game_folder: str | os.PathLike[str]) -> tuple[str | None, str | None]:
    """The notice's title and words in the copy's in-game language (its own Translation.txt), each None when it is
    English, has no translation, or would not fit (the companion then shows its English)."""
    import vf1_translations as translations
    from vf1_window_text import key_of
    import translation_format as tfmt
    copy = long_path(Path(game_folder) / translations.DLL_FOLDERS["vf1"] / translations.COPY_NAME)
    try:
        if copy.stat().st_size > translations.MAX_FILE:
            return None, None
        words = tfmt.parse_bytes(copy.read_bytes(), "vf1").translations()
    except (OSError, ValueError):
        return None, None

    def fitted(english: str, cap: int) -> str | None:
        text = words.get(key_of(english.name, str(english)))
        if not text or text == english or escape_notice(text) is None:
            return None
        return text if _wide_length(text) <= cap else None

    return fitted(NOTICE_TITLE, NOTICE_TITLE_CAP), fitted(NOTICE_TEXT, NOTICE_TEXT_CAP)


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
    if len(data) >= CHOICE_FILE_CAP:
        return Choice(None, usable=False)
    return parse_choice(data)


def choice_text(root: str | os.PathLike[str] | None, previous: str | os.PathLike[str] | None = None,
                notice: tuple[str | None, str | None] = (None, None)) -> str:
    """The file's text for `root` (None or "" = the default).  `previous`: the save root used before this one
    ("" = Documents), when known; the companion ignores that line (save_root.h ignores every key it does not know)."""
    value = "" if root is None or str(root).strip() == "" else str(normalize_root(str(root).strip()))
    text = ("; The folder that stands in for Documents for this copy of the game: its saves are in\n"
            "; <folder>\\LDW\\<the game's name>.  Empty = Documents.  Set it in the Virtual Families 1 Fun Patcher.\n"
            f"version={CHOICE_VERSION}\nfolder={value}\n")
    if previous is not None:
        text += f"previous={'' if not str(previous).strip() else str(normalize_root(str(previous).strip()))}\n"
    for key, words, cap in (("notice_title", notice[0], NOTICE_TITLE_CAP),
                            ("notice_text", notice[1], NOTICE_TEXT_CAP)):
        line = escape_notice(words) if words else None
        if line is not None and unescape_notice(line, cap) is not None:
            text += f"{key}={line}\n"
    return text


def write_choice(folder: str | os.PathLike[str], root: str | os.PathLike[str] | None,
                 previous: str | os.PathLike[str] | None = None,
                 notice: tuple[str | None, str | None] = (None, None)) -> Path:
    """Write the choice file into the patcher's files folder `folder`, atomically (a temporary file, then a
    replace), so the game never reads half a file."""
    target = long_path(Path(folder) / CHOICE_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_bytes(choice_text(root, previous, notice).encode("utf-8"))
    os.replace(temporary, target)
    return target


def refresh_notice(game_folder: str | os.PathLike[str]) -> None:
    """After the copy's language changed (vf1_translations.write_choice): its choice file's notice in the new
    language, the folder unchanged.  No file, one that is not a usable choice, or one that says it already: left as
    it is."""
    target = long_path(Path(game_folder) / PATCHER_FILES_FOLDER / CHOICE_FILE)
    try:
        data = target.read_bytes()
    except OSError:
        return
    choice = parse_choice(data) if len(data) < CHOICE_FILE_CAP else Choice(None, usable=False)
    notice = notice_for(game_folder)
    if not choice.usable or notice == (choice.notice_title, choice.notice_text):
        return
    try:
        write_choice(Path(game_folder) / PATCHER_FILES_FOLDER, choice.root, choice.previous, notice)
    except OSError:
        pass        # the notice stays in the language it was; the folder is the same either way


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
        lp.long_path(path).mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SaveRootError(T("save_folder.cannot_make", "That folder cannot be made: {error}.",
                              error=exc.strerror or exc)) from exc
    probe = path / ".vf1-save-folder-check.tmp"
    try:
        lp.long_path(probe).write_bytes(b"")
        lp.long_path(probe).unlink()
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
    with open(lp.long_path(path), "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
            size += len(block)
    return size, h.hexdigest()


def _same_content(one: Path, other: Path) -> bool:
    """Whether two files hold the same bytes, before anything is copied. One that cannot be read (locked by another
    program, or not allowed) raises SwitchError naming it, so the player is told what stopped the switch."""
    digests = []
    for path in (one, other):
        try:
            digests.append(_digest(path))
        except OSError as exc:
            path = lp.plain_path(path)
            raise SwitchError(T("save_folder.unreadable", "{folder} could not be read ({reason}), so nothing was "
                            "copied or switched.", folder=path, reason=exc.strerror or exc)) from exc
    return digests[0] == digests[1]


def files_in(folder: Path, links: list[Path] | None = None) -> list[Path]:
    """Every file under `folder`, relative to it. No link (a junction or a symbolic link, to a folder or a file:
    vf1_long_paths.is_link) is entered or listed; each one met is added to `links` when given. A folder
    inside that cannot be read raises SwitchError: a switch that silently left its files out would report success
    without them."""
    if not long_path(folder).is_dir():
        return []
    return sorted(lp.files_under(folder, links, _unreadable))


def _unreadable(folder: Path, exc: OSError) -> None:
    raise SwitchError(T("save_folder.unreadable", "{folder} could not be read ({reason}), so nothing was "
                            "copied or switched.", folder=folder, reason=exc.strerror or exc)) from exc


def _times(folder: Path) -> dict[str, tuple[Path, os.stat_result]]:
    found = {}
    for relative in files_in(folder):
        try:
            found[os.path.normcase(str(relative))] = (relative, long_path(folder / relative).stat())
        except OSError:
            continue
    return found


class NewerSaves(NamedTuple):
    files: tuple[Path, ...]     # what Documents holds newer than the folder in use, relative, newest first
    newest: str                 # the date of the newest of them, "yyyy-mm-dd hh:mm"
    mixed: bool                 # the folder in use holds newer files too, so neither folder has the newest of all


def newer_fallback_saves(in_use: Path, documents_folder: Path) -> NewerSaves | None:
    r"""When the chosen save root could not be used, the companion lets the game save in Documents for that session
    (its log says so): a switch from the folder in use would leave those saves behind and copy older ones.  Compared
    file by file, so one family played later in the folder in use hides nothing: a file counts when it is newer than
    (and different from) its namesake there, or has none there and was written after that folder was made (an older
    one was removed there since).  None when nothing counts.  `in_use` and `documents_folder` are <root>\LDW\<stem>."""
    if os.path.normcase(str(in_use)) == os.path.normcase(str(documents_folder)):
        return None
    here, there = _times(in_use), _times(documents_folder)
    made = None
    if here:
        info = long_path(in_use).stat()
        made = min(getattr(info, "st_birthtime", info.st_ctime), max(s.st_mtime for _r, s in here.values()))
    newer: list[tuple[float, Path]] = []
    mixed = False
    for key, (relative, info) in there.items():
        if key not in here:
            if made is None or info.st_mtime > made + TIME_SLACK:
                newer.append((info.st_mtime, relative))
            continue
        used, current = here[key]
        if abs(info.st_mtime - current.st_mtime) <= TIME_SLACK:
            continue
        if info.st_size == current.st_size and _same_content(documents_folder / relative, in_use / used):
            continue
        if info.st_mtime > current.st_mtime:
            newer.append((info.st_mtime, relative))
        else:
            mixed = True
    if not newer:
        return None
    newer.sort(key=lambda item: (-item[0], str(item[1])))
    return NewerSaves(tuple(relative for _when, relative in newer),
                      datetime.datetime.fromtimestamp(newer[0][0]).strftime("%Y-%m-%d %H:%M"), mixed)


def is_backup_folder(path: Path) -> bool:
    """Whether `path` is (or is inside) an LDW\\Save Folder Backups folder: never a live save folder."""
    parts = [part.casefold() for part in Path(path).parts]
    return any(a == LDW.casefold() and b == BACKUPS.casefold() for a, b in zip(parts, parts[1:]))


def backup_name_pattern(stem: str) -> re.Pattern[str]:
    """The names a switch gives this game's Save Folder Backups: "<stem> <yyyy-mm-dd hh-mm>", " (n)" when taken."""
    return re.compile(re.escape(stem) + r" \d{4}-\d{2}-\d{2} \d{2}-\d{2}(?: \(\d+\))?", re.IGNORECASE)


def last_dot_name(exe: str | os.PathLike[str]) -> str:
    """The executable's name up to its LAST dot: the folder this patcher used before it cut at the first dot like
    the game (vf1fun.dll's Patcher Data folder and the patcher's save_dir_for_exe, until the Custom Save Folder
    change): "Virtual Families - Modded 1.5.exe" wrote into "LDW\\Virtual Families - Modded 1.5"."""
    return Path(exe).stem


def inventory(ldw: Path, stem: str, exe: str | os.PathLike[str] | None = None,
              other_ldws=(), links: list[Path] | None = None) -> list[tuple[Path, Path]]:
    """Everything the game and the patcher keep for one copy under a save root's LDW folder, as (path relative to
    LDW, the file) (the Virtual Villagers patcher's vv_save_folder.inventory, with this game's places):

    * LDW\\<stem>: the save folder with everything in it -- the slots Virtual Families<N>.ldw and their older
      generations <N + 20> and <N + 40>, Virtual Families0.ldw, the game's ldwLog.txt, the patcher's
      "Virtual Families 1 Patcher Data" (Slot <N>.ini and the Children, Revive, Skin Tones, Outfits, Names, Last
      Names, Item Slots and Time Skip files), "Virtual Families 1 Patcher\\Save <N>" (the Family History logs, the
      Family Statistics, each save's Data files, the Family Tree's page and pictures, its own Backups), Back Up
      Saves' "Backups" (every "Backup <date>" and the tools' "Replaced by ..." folders), and anything else in it;
    * LDW\\<the exe's name up to its last dot>, when that is another folder (older builds cut there);
    * LDW\\Save Folder Backups\\<stem> <date time>: the backups earlier switches made, from this LDW and from
      `other_ldws` (Documents' and every remembered root's), each name once, the LDW in use first.

    Nothing outside LDW depends on the save root: the patcher files folder beside the executable (the choice file,
    the logs, settings.ini, Translation), "My Pictures" and the Custom Events folder beside the patcher, and the
    pictures the player saved wherever they picked stay in use as they are.

    A link inside (a junction or a symbolic link) is never followed: nothing in the place it names is listed; each
    one met is added to `links` when given."""
    ldw = Path(ldw)
    folders = [stem]
    if exe is not None:
        twin = last_dot_name(exe)
        if twin and twin.casefold() != stem.casefold():
            folders.append(twin)
    found: list[tuple[Path, Path]] = []
    seen: set[str] = set()

    def add(relative: Path, path: Path) -> None:
        key = os.path.normcase(str(relative))
        if key not in seen:
            seen.add(key)
            found.append((relative, path))

    for folder in folders:
        for relative in files_in(ldw / folder, links):
            add(Path(folder) / relative, ldw / folder / relative)
    pattern = backup_name_pattern(stem)
    roots: list[Path] = []
    for candidate in (ldw, *[Path(p) for p in other_ldws]):
        if os.path.normcase(str(candidate)) not in {os.path.normcase(str(r)) for r in roots}:
            roots.append(candidate)
    for root in roots:
        backups = long_path(root / BACKUPS)
        if lp.is_link(backups):
            if links is not None:
                links.append(root / BACKUPS)
            continue
        try:
            names = sorted(entry.name for entry in backups.iterdir() if entry.is_dir() and not lp.is_link(entry))
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            if root is not ldw:
                continue        # another root's older backups (a drive not connected now): not the folder in use
            _unreadable(root / BACKUPS, exc)
        for name in names:
            if pattern.fullmatch(name):
                for relative in files_in(root / BACKUPS / name, links):
                    add(Path(BACKUPS) / name / relative, root / BACKUPS / name / relative)
    return found


@dataclass
class SwitchPlan:
    """Moving a copy from the save root in use to another one: every file the game and the patcher keep for it
    (inventory), and which of them the target already holds.  Every path in `files`, `clashes` and `same` is
    relative to the new LDW folder (`destination.parent`), in the same layout as under the old one."""
    source: Path                # the folder in use: <root>\LDW\<stem>
    destination: Path           # the new one: <new root>\LDW\<stem>
    files: list[Path]           # what is copied (or, for a clash kept, left)
    clashes: list[Path]         # the target already holds a different file of that name
    backup: Path                # <new root>\LDW\Save Folder Backups\<stem> <yyyy-mm-dd hh-mm>
    origins: dict[str, Path] = field(default_factory=dict)     # normcase(relative) -> the file copied
    same: list[Path] = field(default_factory=list)              # the target already holds an identical copy
    switching: bool = True      # False: Copy Everything Here Now (the save folder stays as it is)
    links: list[Path] = field(default_factory=list)             # links met: never followed, nothing in them copied

    def origin(self, relative: Path) -> Path:
        return self.origins[os.path.normcase(str(relative))]

    @property
    def target(self) -> Path:
        return self.destination.parent


@dataclass
class SwitchResult:
    copied: list[Path]
    kept: list[Path]            # the target's own files, kept (KEEP_EXISTING)
    backed_up: list[Path]       # the target's files of the same name, copied to `backup` first
    backup: Path | None
    same: list[Path] = field(default_factory=list)   # already there, identical: nothing to do


def _stamp(now) -> str:
    return now.strftime("%Y-%m-%d %H-%M")


def plan_switch(source: Path, destination: Path, now=None, exe: str | os.PathLike[str] | None = None,
                other_roots=()) -> SwitchPlan:
    """Everything the copy keeps is copied to the new save root (the owner, 2026-12-11: "anything that normally goes
    in the default saves folder gets copied to the "custom" one", and 2026-12-12: "how about existing files and
    backups and everythng? i want that too!"): see inventory.  `source` and `destination` are <root>\\LDW\\<stem>;
    `exe` names the copy (for the last-dot folder); `other_roots`: more save roots (Documents, the remembered ones)
    whose Save Folder Backups of this game come too.  A file the target already holds, identical, is left as it is."""
    now = now or datetime.datetime.now()
    source, destination = Path(source), Path(destination)
    stem = destination.name
    links: list[Path] = []
    found = inventory(source.parent, stem, exe, [Path(r) / LDW for r in other_roots], links)
    target = destination.parent
    files: list[Path] = []
    clashes: list[Path] = []
    same: list[Path] = []
    origins: dict[str, Path] = {}
    for relative, path in found:
        origins[os.path.normcase(str(relative))] = path
        there = long_path(target / relative)
        if not there.exists():
            files.append(relative)
        elif there.is_file() and _same_content(path, there):
            same.append(relative)
        else:
            files.append(relative)
            clashes.append(relative)
    planned = {os.path.normcase(relative.parts[1]) for relative in files
               if len(relative.parts) > 2 and relative.parts[0] == BACKUPS}
    backups = target / BACKUPS
    backup = backups / f"{stem} {_stamp(now)}"
    n = 2
    while long_path(backup).exists() or os.path.normcase(backup.name) in planned:
        backup = backups / f"{stem} {_stamp(now)} ({n})"
        n += 1
    return SwitchPlan(source, destination, files, clashes, backup, origins, same, links=links)


def _when(path: Path) -> str:
    try:
        return datetime.datetime.fromtimestamp(long_path(path).stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    except (OSError, ValueError, OverflowError):
        return T("save_folder.date_unknown", "date unknown")


def clash_lines(plan: SwitchPlan, limit: int = 12) -> list[str]:
    """The files the target already holds that differ, grouped by what they are (a file of the save folder, or a
    folder of files: one of the save folder's, the last-dot folder, Save Folder Backups), with the dates of both
    copies where they can be read."""
    stem = plan.destination.name.casefold()
    groups: dict[str, list[Path]] = {}
    for relative in plan.clashes:
        parts = relative.parts[1:] if relative.parts[0].casefold() == stem else relative.parts
        key = parts[0] if len(parts) > 1 else str(Path(*parts))
        groups.setdefault(key, []).append(relative)
    lines = []
    for key, members in groups.items():
        shown_parts = members[0].parts[1:] if members[0].parts[0].casefold() == stem else members[0].parts
        if len(members) == 1 and str(Path(*shown_parts)) == key:
            lines.append(T("save_folder.clash_file", "{file}: being copied {copied}, already there {there}",
                           file=key, copied=_when(plan.origin(members[0])), there=_when(plan.target / members[0])))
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
    """Copy everything the plan lists to the new save root's LDW folder, in the same layout (the owner's "Ask each
    time", 2026-12-11); files already there and identical (`plan.same`) are left as they are:

    1. The target's different files of the same name are first copied to `plan.backup`, in their layout under LDW,
       and verified (size and SHA-256).
    2. Every file is copied and verified; a file of the same name is replaced (KEEP_COPIED) or left as it is
       (KEEP_EXISTING).
    3. Only when everything verified may the caller write the choice file.  Any failure raises SwitchError naming
       what failed; the caller then writes nothing, so the game keeps the folder in use.

    Nothing is ever deleted: the folder in use is only read, and a replaced file's older copy is in the backup."""
    if keep not in (KEEP_COPIED, KEEP_EXISTING):
        raise ValueError(keep)
    log = log if log is not None else (lambda lines: None)
    log([f"Copy: {plan.source.parent} -> {plan.target}: {len(plan.files)} file(s) to copy, {len(plan.same)} "
         f"already there and identical, {len(plan.clashes)} already there and different "
         f"({'replaced by the copied ones' if keep == KEEP_COPIED else 'kept'})."])
    if plan.links:
        log([f"Skipped {link}: it is a link (a junction or a symbolic link) to another place, which is never "
             "followed or copied." for link in plan.links])
    failed: list[str] = []
    backed_up: list[Path] = []
    for relative in plan.clashes:
        try:
            _copy_verified(plan.target / relative, plan.backup / relative)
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
            _copy_verified(plan.origin(relative), plan.target / relative)
            copied.append(relative)
        except OSError as exc:
            failed.append(f"{relative} ({shown(str(exc.strerror or exc))})")
    if failed:
        log([f"Switch stopped: {len(failed)} file(s) failed to copy: " + "; ".join(failed)])
        raise SwitchError(_failure(T("save_folder.while_copying", "copying"), failed, plan))
    log([f"Copied and verified {len(copied)} file(s); kept {len(kept)} already there; {len(plan.same)} were "
         "already there and identical."])
    return SwitchResult(copied, kept, backed_up, plan.backup if backed_up else None, list(plan.same))


def _failure(what: str, failed: list[str], plan: SwitchPlan) -> str:
    listed = "\n".join(failed[:8]) + ("\n..." if len(failed) > 8 else "")
    stopped = (T("save_folder.switch_stopped", "The switch stopped while {what}, so the save folder was NOT changed: "
                 "the game keeps using {folder}.", what=what, folder=plan.source) if plan.switching else
               T("save_folder.copy_stopped", "The copy stopped while {what}, so it is not complete; the game still "
                 "uses {folder}.", what=what, folder=plan.destination))
    return (stopped
            + "\n\n" + listed + "\n\n" + T("save_folder.originals_untouched", "The originals are untouched.")
            + (" " + T("save_folder.older_copies_in", "The older copies of the files already in the new folder are "
                       "in {backup}.", backup=plan.backup) if long_path(plan.backup).exists() else ""))
