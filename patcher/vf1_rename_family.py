"""Rename Family: change a family's name inside a closed game's saves.

Ported from the Virtual Villagers Fun Patcher's Rename Tribe (src/vv_tribe_rename.py).

Where the name lives (docs/vf1-save-format.md; every field below is marked VERIFIED there and was checked
against the owner's real saves, copies only: the five slot-menu names in the options file equal the
slots' own family names)
    * The slot save "Virtual Families<N>.ldw" holds the family name at theGameState+0x1B12C, a 0x1C-byte
      field with a NUL-terminated string (typed in the new-family dialog, 20 characters at most).
    * The game keeps older generations of each slot, "Virtual Families<N+20>.ldw" and "<N+40>.ldw" (its
      save writer rotates a slot to N+20 before every save). The game never loads them back, but they
      are the same family, so one still holding the old name is renamed too; one holding anything else
      is left alone.
    * The shared options file "Virtual Families0.ldw" keeps the five slot-menu names at
      theGameState+0x1B192 + 0x15 x (slot - 1), 0x15 bytes each, so the slot menu shows the new name.
    Only the name bytes change and the rest of the field is zeroed. There is no checksum; the loader
    checks the "ldwg" magic and the payload size.

The limit
    Traced in the vanilla exe (docs/vf1-save-format.md, "The family-name entry rule"): the entry box lets
    you type 20 characters (0x41C67A, 0x40DB03) and the OK handler stores them with GetText(buffer, 0x14)
    (0x41C72B), which strncpy's 20 bytes and forces buffer[19] = 0 (0x40D740): at most 19 characters are
    ever stored, so 19 bytes is the limit, exactly what the game itself can make. The stock game never
    stores anything but printable ASCII: SDL_TEXTINPUT text longer than one byte is dropped (0x4049BB) and the
    box refuses keys from 0x80 (0x40DB0F, the key is a signed char). With Render Unicode with In-Game Fonts
    any character is stored, as UTF-8 (patcher/vf1_text.py), so here too: printable ASCII is one byte, any
    other character 2 to 4, and the 19 bytes are counted, never a character cut in two. Control characters
    are refused. Spaces are kept as typed. A name that breaks the rule is refused, never truncated. The
    stock game (or the patch off) shows such a name as other Latin letters, and stores it back unchanged.
    One limit for every name box (docs/UNICODE_TEXT.md): the tool takes up to vf1_text.NAME_BOX_BYTES
    (1,200 bytes, no separate character cap), as the game's own boxes do with either Unicode setting on. A name longer than the 19 bytes
    is stored in the save and the slot menu as its short form (vf1_names.short_form), and the whole name goes in
    the slot's Names file, written first and put back if the rename fails.

Safety
    * The game must be closed: a running game rewrites its saves by itself every 10 minutes and when it
      quits, which would put the old name straight back. Nothing here ever closes or pauses a game.
    * Before anything is written the whole save folder is backed up with Back Up Saves' own copier,
      labelled "(before rename)".
    * Every file is written beside itself and swapped in with os.replace, then read back. Any failure puts
      every file already changed back exactly as it was.

The Family History log (the Family History Log patch)
    The log belongs to a slot, not to a name, and a new log file opens with the family's name as the game
    holds it, so every file made from now on says "Family: <new name> (Save N)". Old files are never
    rewritten (they keep their history and their header). One record is added to the slot's newest Family
    History file, in the log's own layout: "[YYYY-MM-DD HH:MM:SS] Family Renamed <n>", "  Old name: <old>",
    "  New name: <new>", numbered after every earlier rename in the slot's files. The slot settings are addressed
    by slot and never by name, so a rename leaves them exactly as they are.

The Children files (Up to 28 Children)
    Each names the FNV-1a 64 hash and size of the save it was written with, and vf1kids takes the children from
    it only when the loaded save still has them (vf1kids.cpp AfterLoad; otherwise it keeps only the extra
    children still at home). The new name changes the saves' bytes, so each of the slot's Children files
    (N, N+20, N+40) that described one of the renamed saves BEFORE the rename is re-matched to it, exactly as
    Copy Player Slot does (vf1_genealogy.rekey_children_sidecar: the new hash and size and the file's own
    checksum, nothing else), written the same safe way and read back. One that described none of them, or is
    damaged, is left as it is. The Outfits files are tied to the tray and inventory, not to the save's bytes
    (outfits.inc DecodeOutfits), so a rename leaves them alone.

Nothing here touches Tk; the GUI runs it on a worker thread, and the tests drive it against a temporary
copy of a save folder with a fake process list.
"""
from __future__ import annotations

import os
import unicodedata
import uuid
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_family_history as family_history
import vf1_genealogy as gen
import vf1_long_paths as lp
import vf1_save_layout as layout
import vf1_names
import vf1_save as save_format
import vf1_save_backup as save_backup
import vf1_text
from vf1_window_text import T

SLOTS = (1, 2, 3, 4, 5)
BACKUP_LABEL = save_backup.BEFORE_RENAME
# The most bytes the tool accepts: the one name limit (vf1_text.NAME_BOX_BYTES). The save's field keeps 19 bytes;
# a longer name is stored there as its short form, the whole name in the slot's Names file (vf1_names).
MAX_LENGTH = vf1_text.NAME_BOX_BYTES
FIELD_BYTES = vf1_names.FAMILY_ROOM
FAMILY_NAME_FIELD = 0x1C                 # bytes reserved at theGameState+0x1B12C
OPTIONS_FIRST_NAME = 0x1B192             # theGameState offset of slot 1's menu name
OPTIONS_NAME_STRIDE = 0x15               # bytes per slot-menu name
GENERATIONS = (20, 40)                   # slot N's older copies: file numbers N+20 and N+40
LOGS_ROOT = "Virtual Families 1 Patcher"
HISTORY_FOLDER = "Family History"
_HISTORY_FILE = re.compile(r"^Family History (\d+)\.txt$", re.IGNORECASE)
PRINTABLE = frozenset(chr(code) for code in range(0x20, 0x7F))


def printable(ch: str) -> bool:
    """A character a name may hold: anything but control characters, unpaired surrogates and NUL."""
    if ch in PRINTABLE:
        return True
    cat = unicodedata.category(ch)
    return cat not in ("Cc", "Cs", "Zl", "Zp") and ord(ch) != 0xFEFF


def room_used(name: str) -> int:
    """How many bytes ``name`` takes as stored (the one name limit counts these)."""
    return len(vf1_text.encode(name))


def room_text(name: str) -> str:
    """The name box's counter: "7 / 1200 bytes (7 characters)", saying when the save keeps a short form."""
    text = T("rename_family.room", "{used} / {most} bytes ({chars} characters)", used=room_used(name), most=MAX_LENGTH,
             chars=vf1_text.char_count(name))
    if len(vf1_text.encode(name)) > FIELD_BYTES:
        text += T("rename_family.room_short_form",
                  " (the save keeps a short form; the whole name is in its Names file)")
    return text


def long_name_note(name: str) -> str:
    """The note under the name box when the save keeps a short form of ``name`` (the Virtual Villagers patcher's
    LONG_NAME_NOTE), else ""."""
    if room_used(name) <= FIELD_BYTES:
        return ""
    return T("rename_family.long_name_note",
             "Allowed. This name is longer than the game keeps in its save, so the save keeps a short form of it. The game "
             "shows the whole name only with \"Render Unicode with In-Game Fonts\" or \"Use Unicode Font\" patched in; "
             "otherwise it shows the short form (for example \"Alexandria Montg...\").")


class RenameError(Exception):
    """A rename that was refused or failed, with a reason a player can read."""


class GameRunning(RenameError):
    """The game that uses this save folder is running."""


def save_path(folder: Path, number: int) -> Path:
    return folder / f"{save_format.SAVE_PREFIX}{number}.ldw"


def options_path(folder: Path) -> Path:
    return save_path(folder, 0)


# ---------------------------------------------------------------------------
# The name rule
# ---------------------------------------------------------------------------


def name_problem(name: str) -> str | None:
    """Why ``name`` cannot be a family name, or None if it can."""
    if not name:
        return T("rename_family.type_a_name", "Type a name.")
    bad = sorted({ch for ch in name if not printable(ch)})
    if bad:
        shown = " ".join(repr(ch) for ch in bad)
        return T("rename_family.bad_characters", "Virtual Families cannot use these characters in a name: {chars}.",
                 chars=shown)
    if room_used(name) > MAX_LENGTH:
        return vf1_names.name_problem(name)
    if not name.strip(" "):
        return T("rename_family.only_spaces", "A name cannot be only spaces.")
    return None


# ---------------------------------------------------------------------------
# Reading the saves
# ---------------------------------------------------------------------------


def _c_string(data: bytes, offset: int, width: int) -> str | None:
    """The NUL-terminated string in the field (read by the patcher's one rule, vf1_text), or None when it has
    no NUL or holds control characters."""
    raw = data[offset:offset + width]
    end = raw.find(b"\0")
    if end < 0:
        return None
    text = raw[:end]
    if any(byte < 0x20 or byte == 0x7F for byte in text):
        return None
    name = vf1_text.decode(text)
    if not all(printable(ch) for ch in name):
        return None
    return name


def _header(data: bytes, payload: int) -> int | None:
    """The header size when ``data`` is a file of ``payload`` bytes of game state, else None."""
    try:
        header = save_format.parse_header(data)
    except save_format.SaveFormatError:
        return None
    if header.payload_size != payload or len(data) != header.size + payload:
        return None
    return header.size


def _save_name_offset(data: bytes) -> int | None:
    size = _header(data, save_format.PAYLOAD_SIZE)
    if size is None:
        return None
    return size + save_format.GS_FAMILY_NAME - save_format.GS_BASE


def _menu_name_offset(data: bytes, slot: int) -> int | None:
    size = _header(data, save_format.OPTIONS_SIZE)
    if size is None:
        return None
    return size + OPTIONS_FIRST_NAME - save_format.GS_SAVED_END + OPTIONS_NAME_STRIDE * (slot - 1)


def save_name(data: bytes) -> str | None:
    """The family name in a slot save's bytes, or None if they are not a save."""
    offset = _save_name_offset(data)
    return None if offset is None else _c_string(data, offset, FAMILY_NAME_FIELD)


def menu_name(data: bytes, slot: int) -> str | None:
    """Slot ``slot``'s name in the options file's bytes, or None."""
    offset = _menu_name_offset(data, slot)
    return None if offset is None else _c_string(data, offset, OPTIONS_NAME_STRIDE)


@dataclass
class SlotInfo:
    slot: int
    name: str | None            # the name in the slot's save, or None
    problem: str | None = None  # why it cannot be renamed, if it cannot

    @property
    def label(self) -> str:
        if self.name is None:
            return T("rename_family.slot_empty", "Save {slot}: (empty)", slot=self.slot)
        return T("rename_family.slot_label", "Save {slot}: {name}", slot=self.slot,
                 name=self.name or T("rename_family.no_name", "(no name)"))


def read_slots(folder: Path, places: dict[Path, Path] | None = None) -> list[SlotInfo]:
    """Each slot's family name, from its save. ``places``: where a file is when it is not at its own place in
    ``folder`` (a backup's long file kept under a short name in its Long Paths folder,
    vf1_save_backup.long_places)."""
    places = places or {}
    try:
        options = lp.long_path(places.get(options_path(Path()), options_path(folder))).read_bytes()
    except OSError:
        options = b""
    options_ok = bool(options) and menu_name(options, 1) is not None
    book = vf1_names.Book(folder)
    slots: list[SlotInfo] = []
    for slot in SLOTS:
        path = save_path(folder, slot)
        try:
            data = lp.long_path(places.get(save_path(Path(), slot), path)).read_bytes()
        except FileNotFoundError:
            slots.append(SlotInfo(slot, None, T("rename_family.no_family", "This slot has no family.")))
            continue
        except OSError as exc:
            slots.append(SlotInfo(slot, None, T("rename_family.save_unreadable", "The save could not be read: {error}",
                                                error=exc)))
            continue
        name = save_name(data)
        if name is not None:
            name = book.full(slot, name)          # a short form is shown as the whole name (vf1_names)
        info = SlotInfo(slot, name)
        if name is None:
            info.problem = T("rename_family.not_a_save", "{file} is not a Virtual Families save this tool can read.",
                             file=path.name)
        elif not options_ok:
            info.problem = T("rename_family.menu_unreadable", "The slot menu file {file} could not be read.",
                             file=options_path(folder).name)
        slots.append(info)
    return slots


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _with_name(data: bytes, offset: int, width: int, name: str) -> bytes:
    """``data`` with the field at ``offset`` holding ``name``, NUL-padded."""
    encoded = vf1_text.encode(name)
    if len(encoded) + 1 > width:
        raise RenameError(T("rename_family.does_not_fit", "{name} does not fit a {width}-byte name field.",
                            name=repr(name), width=width))
    return data[:offset] + encoded + b"\0" * (width - len(encoded)) + data[offset + width:]


def _write_atomically(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` through a temporary file, then verify."""
    temporary = path.with_name(f"{path.name}.rename-{uuid.uuid4().hex[:12]}.tmp")   # a leftover never blocks the next one
    try:
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lp.long_path(temporary), lp.long_path(path))
    except BaseException:
        try:
            lp.long_path(temporary).unlink()
        except OSError:
            pass
        raise
    if lp.long_path(path).read_bytes() != data:
        raise RenameError(T("rename_family.not_read_back", "{file} did not read back as written.", file=path.name))
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf1_save_layout)


@dataclass
class FileChange:
    path: Path
    original: bytes
    updated: bytes


@dataclass
class LogNote:
    path: Path
    original_size: int
    text: bytes


@dataclass
class RenameResult:
    folder: Path
    slot: int
    old_name: str
    new_name: str
    backup: save_backup.BackupResult
    changed: list[Path] = field(default_factory=list)
    notes: list[Path] = field(default_factory=list)
    rematched: list[Path] = field(default_factory=list)     # Children files re-matched to the renamed saves


def _refuse_if_running(folder: Path, processes: save_backup.ProcessController) -> None:
    exe = save_backup.game_exe_name(folder)
    try:
        running = processes.find(exe)
    except (OSError, save_backup.BackupError) as exc:
        raise RenameError(T("rename_family.not_checked",
                            "Could not check whether {exe} is running, so nothing was changed ({error}).",
                            exe=exe, error=exc)) from exc
    if running:
        raise GameRunning(T(
            "rename_family.running",
            "{exe} is running. Close the game first (quit it normally from its menu): it saves by itself "
            "every 10 minutes and when it quits, which would put the old name back. Nothing was changed.", exe=exe))


@dataclass
class NamesChange:
    """The slot's Names file with the new name's line (vf1_names); original None when there was no file."""
    path: Path
    original: bytes | None
    updated: bytes


def stored_name(folder: Path, slot: int, new_name: str) -> tuple[str, NamesChange | None]:
    """What the save's 19-byte field stores for ``new_name`` (itself, or its short form), and the Names file change
    that keeps the whole name (None when none is needed)."""
    book = vf1_names.Book(folder)
    stored, entry = book.store(slot, new_name, FIELD_BYTES)
    if entry is None:
        return stored, None
    path = vf1_names.names_path(folder, slot)
    try:
        original = lp.long_path(path).read_bytes()
    except FileNotFoundError:
        original = None
    except OSError as exc:
        raise RenameError(T("rename_family.could_not_read", "Could not read {file}: {error}", file=path.name,
                            error=exc)) from exc
    book.add(slot, entry)
    return stored, NamesChange(path, original, vf1_names.render(book.slots[slot]))


def plan_save_changes(folder: Path, slot: int, new_name: str) -> tuple[str, list[FileChange]]:
    """The old name (whole), and the new bytes of every save file that holds it: each gets ``new_name`` as the save
    stores it (stored_name)."""
    save = save_path(folder, slot)
    try:
        data = lp.long_path(save).read_bytes()
    except FileNotFoundError as exc:
        raise RenameError(T("rename_family.no_family_in", "Save {slot} has no family ({file} is missing).", slot=slot,
                            file=save.name)) from exc
    except OSError as exc:
        raise RenameError(T("rename_family.could_not_read", "Could not read {file}: {error}", file=save.name,
                            error=exc)) from exc
    old = save_name(data)
    offset = _save_name_offset(data)
    if old is None or offset is None:
        raise RenameError(T("rename_family.not_a_save", "{file} is not a Virtual Families save this tool can read.",
                            file=save.name))
    old_stored = old
    old = vf1_names.Book(folder).full(slot, old)
    if old == new_name:
        raise RenameError(T("rename_family.already_called", "Save {slot} is already called {name}.", slot=slot,
                            name=new_name))
    stored, _ = stored_name(folder, slot, new_name)
    options = options_path(folder)
    try:
        menu = lp.long_path(options).read_bytes()
    except OSError as exc:
        raise RenameError(T("rename_family.menu_could_not_read", "Could not read the slot menu file {file}: {error}",
                            file=options.name, error=exc)) from exc
    menu_offset = _menu_name_offset(menu, slot)
    if menu_offset is None or menu_name(menu, slot) is None:
        raise RenameError(T("rename_family.menu_not_readable",
                            "The slot menu file {file} is not one this tool can read.", file=options.name))
    changes = [FileChange(save, data, _with_name(data, offset, FAMILY_NAME_FIELD, stored))]
    for step in GENERATIONS:
        path = save_path(folder, slot + step)
        try:
            older = lp.long_path(path).read_bytes()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise RenameError(T("rename_family.could_not_read", "Could not read {file}: {error}", file=path.name,
                                error=exc)) from exc
        older_offset = _save_name_offset(older)
        if older_offset is None or save_name(older) != old_stored:
            continue        # another family, or not a save: left alone
        changes.append(FileChange(path, older, _with_name(older, older_offset, FAMILY_NAME_FIELD, stored)))
    changes.append(FileChange(options, menu, _with_name(menu, menu_offset, OPTIONS_NAME_STRIDE, stored)))
    return old, changes


def plan_children_changes(folder: Path, slot: int, changes: list[FileChange]) -> list[FileChange]:
    """The slot's Children files that described a save before ``changes``, re-matched to it after."""
    options = options_path(folder)
    saves = [(change.original, change.updated) for change in changes if change.path != options]
    return [FileChange(path, old, new) for path, old, new in gen.children_rekeys(folder, slot, saves)]


def children_match(path: Path, save: bytes) -> bool:
    """True when the Children (or Revive) file at ``path`` validates and names ``save``'s hash and size (what vf1kids
    and vf1revive check)."""
    try:
        return gen.sidecar_key(lp.long_path(path).read_bytes()) == (gen.fnv1a64(save), len(save))
    except OSError:
        return False


def history_folder(folder: Path, slot: int) -> Path:
    return folder / LOGS_ROOT / f"Save {slot}" / "Logs" / HISTORY_FOLDER


def newest_history(folder: Path, slot: int) -> Path | None:
    """The slot's newest Family History file, or None when it has none, or when the log has a link on its way (a
    junction or a symbolic link: vf1_family_history.links), so the record is never written through one."""
    if family_history.links(folder, slot):
        return None
    best: tuple[int, Path] | None = None
    for entry in family_history.every_file(folder, slot):
        match = _HISTORY_FILE.match(entry.name)
        if match and (best is None or int(match.group(1)) > best[0]):
            best = (int(match.group(1)), entry)
    return None if best is None else best[1]


_RENAMED = re.compile(r"^\[[^\]]*\] Family Renamed (\d+)\r?$", re.MULTILINE)


def history_record(old: str, new: str, when: datetime, number: int) -> str:
    """The record the Family History log's own layout gives a rename (vf1logs.dll writes the others)."""
    return (f"[{when.strftime('%Y-%m-%d %H:%M:%S')}] Family Renamed {number}\r\n"
            f"  Old name: {old or '(no name)'}\r\n  New name: {new}\r\n\r\n")


def plan_log_notes(folder: Path, slot: int, old: str, new: str, when: datetime) -> list[LogNote]:
    """The record to add to the slot's newest Family History (none when the slot has no history file)."""
    path = newest_history(folder, slot)
    if path is None:
        return []
    number = 1
    try:
        for entry in family_history.every_file(folder, slot):
            if _HISTORY_FILE.match(entry.name):
                text = vf1_text.decode_lines(lp.long_path(entry).read_bytes())
                number = max([number] + [int(n) + 1 for n in _RENAMED.findall(text)])
        data = lp.long_path(path).read_bytes()
    except OSError as exc:
        raise RenameError(T("rename_family.log_could_not_read", "Could not read the log {file}: {error}",
                            file=path.name, error=exc)) from exc
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    return [LogNote(path, len(data), prefix + history_record(old, new, when, number).encode("utf-8"))]


def _restore(changes: list[FileChange], notes: list[LogNote]) -> list[str]:
    """Put every changed file back; the reasons any could not be."""
    problems: list[str] = []
    for change in reversed(changes):
        try:
            if lp.long_path(change.path).read_bytes() != change.original:
                _write_atomically(change.path, change.original)
        except (OSError, RenameError) as exc:
            problems.append(f"{change.path.name}: {exc}")
    for note in reversed(notes):
        try:
            if lp.long_path(note.path).stat().st_size != note.original_size:
                with lp.long_path(note.path).open("r+b") as handle:
                    handle.truncate(note.original_size)
        except OSError as exc:
            problems.append(f"{note.path.name}: {exc}")
    return problems


def rename_family(
    folder: Path,
    slot: int,
    new_name: str,
    processes: save_backup.ProcessController | None = None,
    now: datetime | None = None,
) -> RenameResult:
    """Rename the family in ``slot`` of ``folder`` to ``new_name``.

    Refused (RenameError, nothing changed) when the name breaks the rule, the game is running, or the
    saves cannot be read. Otherwise the folder is backed up first, every file is replaced atomically and
    read back, and any failure restores every file already changed.
    """
    if slot not in SLOTS:
        raise RenameError(T("rename_family.no_slot", "There is no save slot {slot}.", slot=slot))
    problem = name_problem(new_name)
    if problem is not None:
        raise RenameError(problem)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    _refuse_if_running(folder, controller)
    old, changes = plan_save_changes(folder, slot, new_name)
    stored, names = stored_name(folder, slot, new_name)
    children = plan_children_changes(folder, slot, changes)
    changes = changes[:-1] + children + changes[-1:]        # the options file stays last
    notes = plan_log_notes(folder, slot, old, new_name, when)
    link = lp.link_in_the_way(folder, [c.path for c in changes] + ([names.path] if names is not None else []))
    if link is not None:
        raise RenameError(save_backup.link_refusal(link))
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise RenameError(T("rename_family.backup_failed", "The backup before renaming failed, so nothing was changed. "
                            "{error}", error=exc)) from exc
    # The backup took a moment; the game may have been started meanwhile.
    _refuse_if_running(folder, controller)
    done: list[FileChange] = []
    appended: list[LogNote] = []
    names_written = False
    try:
        if names is not None:                       # the whole name first: a short form never stands alone
            current = lp.long_path(names.path).read_bytes() if lp.long_path(names.path).exists() else None
            if current != names.original:
                raise RenameError(T("rename_family.changed_meanwhile", "{file} changed while it was being renamed.",
                                    file=names.path.name))
            lp.long_path(names.path.parent).mkdir(parents=True, exist_ok=True)
            names_written = True
            _write_atomically(names.path, names.updated)
        for change in changes:
            if lp.long_path(change.path).read_bytes() != change.original:
                raise RenameError(T("rename_family.changed_meanwhile", "{file} changed while it was being renamed.",
                                    file=change.path.name))
            done.append(change)
            _write_atomically(change.path, change.updated)
        for note in notes:
            appended.append(note)
            with lp.long_path(note.path).open("ab") as handle:
                if handle.tell() != note.original_size:
                    raise RenameError(T("rename_family.changed_meanwhile", "{file} changed while it was being renamed.",
                                        file=note.path.name))
                handle.write(note.text)
                handle.flush()
                os.fsync(handle.fileno())
            with lp.long_path(note.path).open("rb") as handle:
                handle.seek(note.original_size)
                if handle.read() != note.text:
                    raise RenameError(T("rename_family.not_read_back", "{file} did not read back as written.",
                                        file=note.path.name))
        # Read every file back through the same readers the listing uses.
        options = options_path(folder)
        for change in changes:
            data = lp.long_path(change.path).read_bytes()
            if change in children:
                if data != change.updated or not any(
                        children_match(change.path, other.updated) for other in changes if other not in children):
                    raise RenameError(T("rename_family.no_match", "{file} does not match the renamed save.",
                                        file=change.path.name))
                continue
            holds = (menu_name(data, slot) if change.path == options else save_name(data)) == stored
            if not holds:
                raise RenameError(T("rename_family.no_new_name", "{file} does not hold the new name.",
                                    file=change.path.name))
        if vf1_names.Book(folder).full(slot, stored) != new_name:
            raise RenameError(T("rename_family.names_no_new_name", "The slot's Names file does not hold the new name."))
    except (OSError, RenameError) as exc:
        problems = _restore(done, appended)
        if names_written:
            try:
                if names.original is None:
                    lp.long_path(names.path).unlink(missing_ok=True)
                else:
                    _write_atomically(names.path, names.original)
            except (OSError, RenameError) as undo:
                problems.append(f"{names.path.name}: {undo}")
        if problems:
            raise RenameError(T(
                "rename_family.failed_not_put_back",
                "The rename failed ({error}) and these files could not be put back: {files}. Your backup is in "
                "{backup}.", error=exc, files="; ".join(problems), backup=backup.backup_folder)) from exc
        raise RenameError(T(
            "rename_family.failed_put_back",
            "The rename failed ({error}); every file was put back as it was. A backup is in {backup}.", error=exc,
            backup=backup.backup_folder)) from exc
    return RenameResult(folder, slot, old, new_name, backup,
                        [change.path for change in changes if change not in children] + ([names.path] if names else []),
                        [note.path for note in notes],
                        [change.path for change in children])
