"""Copy Player Slot: copy a family's save slot into another slot (empty, or replacing a family when asked) under a
new name, in a closed game's saves.

The Fish & Plant Tycoon patcher's Copy Slot idea, built on Virtual Families 1's own save layout
(docs/vf1-save-format.md section 1, every file below listed there).

What a slot is (source S, target T; every file is copied with S's numbers changed to T's)
    The game's files, in the save folder:
      * "Virtual Families<S>.ldw", the family, and its two older autosave copies "<S+20>.ldw" and "<S+40>.ldw";
    the patcher's files in "Virtual Families 1 Patcher Data":
      * "Slot <S>.ini" (vf1fun: the bought purchases, Food Club, the price multiplier ...),
      * "Children\\Virtual Families<n>.ldw.dat" for n = S, S+20, S+40, and any "...ldw.unreadable-<k>.dat"
        (vf1kids, Up to 28 Children),
      * "Revive\\Virtual Families<n>.ldw.dat" and any "...ldw.unreadable-<k>.dat" (vf1revive, Revive a Family
        Member: the snapshots of the family's dead; the same header as a Children file, re-matched the same way),
      * "Skin Tones\\Virtual Families<n>.ldw.dat" and any "...ldw.unreadable-<k>.dat" (vf1skin, Skin Tones: each
        family member's tone; the same header as a Children file, re-matched the same way),
      * "Outfits\\Virtual Families<n>.ldw.dat" and any "...ldw.unreadable-<k>.dat" (vf1fun, each outfit's
        picture);
      * "Event Mail\\Virtual Families<n>.ldw.dat" and any "...ldw.unreadable-<k>.dat" (vf1fun event_mail.inc,
        the picked Email Events waiting on the computer, already paid for): moved and deleted with the slot, but
        never copied (a copy would be a second, unpaid set of the same e-mails; the copy's renamed save would
        not match it anyway);
      * "Time Skip\\Virtual Families<n>.ldw.dat" and any "...ldw.unreadable-<k>.dat" (vf1fun time_skip.inc,
        Choose Time Skip Amount: the time skip under way when the save was written, bound to that save's bytes,
        or an empty record when none was): moved and deleted with the slot; a file holding a time skip under way
        is never copied (the skip goes on when its save is loaded, and is paid for once, with its first step: a
        copy would be a second time skip of the same purchase, one already paid for lived again unpaid), and the
        copy's report says so (CopyResult.time_skips); an empty record and a file vf1fun set aside are copied as
        they are;
      * "Last Names\\Virtual Families<n>.ldw.dat" (vf1last / vf1_last_names, Family Members Have Last Names: the
        family's rule, each person's own rule and the last names the family has used; copied as it is), and any
        "...ldw.earlier-<k>.dat" (an earlier family's, moved aside by vf1last.dll when a new family began), and a
        "...ldw.new-family.dat" (the new family's fresh file while the earlier family's could not be moved aside);
      * "Item Slots\\Virtual Families<n>.ldw.dat" and any "...ldw.unreadable-<k>.dat" / "...ldw.earlier-<k>.dat"
        (vf1slots, Scrollable Item Slots (like the Decorate tab): the tray's list beyond the places the save holds);
    and the slot's own folder "Virtual Families 1 Patcher\\Save <S>":
      * "Logs\\Family History\\Family History <k>.txt" (vf1logs, the Family History log),
      * "Daily Changes\\Daily Changes.dat" (vf1logs, the Daily changes record's days so far; it names no slot or
        family name, so it is copied and moved as it is),
      * "Data\\Family Tree\\..." (the Family Tree Maker's .tree file and edits);
      * "Data\\Log Checks\\Virtual Families 1 Log Decisions - Save <S>.json" (vf1_answered_questions: the player's
        answers to the reconciliation's questions, by the family members they name; renamed for T).

What changes in the copy, and why each copied file still matches the copied save
    * The family name in the copied save (theGameState+0x1B12C), and in an older copy that holds the source's
      name, is the new name; nothing else in the save changes. The save holds no slot number (the saved range
      ends before theGameState+0x1B188), so the copy is the same family, at the same moment.
    * The options file "Virtual Families0.ldw" gets the target's slot-menu name (gs+0x1B192 + 0x15 x (T - 1))
      and the target's in-use flag (gs+0x1B1FB + (T - 1)) set to 1. The flag is what the slot menu goes by,
      traced in the stock exe: the menu draws a slot's name only when its flag is set (0x41BB1A .. 0x41BDBD)
      and otherwise shows it as empty, a new family sets it (0x41C1A7 ..), and deleting a family clears it and
      deletes "<N>.ldw" (0x41BF21 .., 0x423950 -> 0x4038F0). These two are the only per-slot fields of the
      options file (docs/vf1-save-format.md section 1.2 lists every field), and they are written as the game itself
      would: at every start theGameState::Load 0x4247C0 loads each "<N>.ldw" and gives a save that loads its
      family name and a set flag. No other byte of the options file changes.
    * Nothing of a slot lives outside the save folder: the exe keeps nothing per slot in the registry (its
      registry calls are ATL's COM registrar) or anywhere else, and the patcher keeps nothing per slot outside the
      files above (settings.ini, beside the DLLs, is shared).
    * The Children files are tied to their save's bytes: each names the FNV-1a 64 hash and size of the save it
      was written with, and vf1kids takes the children from it only when the loaded save still has them
      (vf1kids.cpp AfterLoad). The new name changes the save's bytes, so a Children file that described one
      of the source's saves is rewritten to describe its copy (hash, size and the file's own checksum; nothing
      else). One that described no source save is copied as it is, exactly as the source has it.
    * The Outfits files are tied to the tray and the inventory's outfit fields, not to the save's bytes or
      name (outfits.inc DecodeOutfits), and the copy keeps those fields, so they are copied as they are.
    * The Item Slots files are tied to the tray the same way (vf1slots.cpp Decode: the eight places they were
      written with), not to the save's bytes or name, so they are copied as they are.
    * "Slot <S>.ini" holds nothing about its slot or name; it is copied as it is.
    * The Family Tree Maker's files are named after their slot ("... - Save <S>.tree", "... Edits - Save
      <S>.json"), so they are renamed for T, and the tree file's own "slot" (and, for the family's current
      tree file, "family") are set to T and the new name. A picture pasted on the tree is kept in the slot and named
      by its whole path: the copy names its own copy of it. A picture from anywhere else is named as it was.
    * The Family History log is copied whole (logs are never rewritten, so old files keep their "Family: ...
      (Save S)" header); its newest file ends with one more record, in the log's own layout:
      "[YYYY-MM-DD HH:MM:SS] Family Copied <n>", "  Copied from: Save <S>", "  Old name: ...", "  New name: ...".
    * Not copied: "Save <S>\\Family Tree" (the Family Tree Maker's page and pictures, made again from the save
      each time; a copy would show the source's name and slot), "Save <S>\\Logs\\Reconciliation" (the read-only
      reconciliation's report, vf1_reconcile: written again the next time a family window shows the slot; a copy
      would name the source's slot) and "Save <S>\\Backups".

Which slots are empty (the owner, 2026-11-01: "the game sees (game name)1-5.ldw as player slots")
    * A slot is empty when "Virtual Families<T>.ldw" is not there, whatever the options file's name and in-use
      flag for it say; a slot whose save is there holds a family (and can be copied from), whatever they say.
      This is what the game itself does: at every start theGameState::Load 0x4247C0 rebuilds each slot's in-use
      flag from whether "<N>.ldw" loads (0x424891 Load(N); 0x4248B0 flag = 1 on success, 0x4248CB flag = 0 on
      failure), and the Change Player list and its New Player go by that flag (0x41BB1A .. 0x41BDBD, 0x41C1A7 ..).
      A stale name and set flag with no save are cleared by the game's next start; the copy writes the target's
      name and sets its flag, so the menu shows and loads the copy at once.

Replacing a family (the owner, 2026-11-01: "able to overwrite existing slots, with a confirmation prompt")
    * Any slot but the source may be the target. A target that holds a family is replaced only when asked
      (replace=True, after the GUI's Yes / No question names the family that will be replaced).

Safety
    * The game must be closed (the running-game check Rename Family uses): a running game saves by itself
      every 10 minutes and when it quits, and would write the options file over the copy's slot-menu entry.
    * Before anything is written the whole save folder is backed up with Back Up Saves' own copier, labelled
      "Before Copy".
    * Then everything already in the target slot (the replaced family's save, or what a family deleted in the
      game left behind: the older copies <T+20> / <T+40>, "Slot <T>.ini", the Children and Outfits files of
      T, T+20 and T+40, and the whole "Virtual Families 1 Patcher\\Save <T>" folder) is moved, never deleted,
      into "Backups\\<date> Replaced Save <T>" keeping its path, so nothing of the old family stays attached to the
      copy. No game or patcher code reads that folder (Restore Saves lists only the backups).
    * Every file is written beside itself and swapped in with os.replace, then read back. The options file is
      written last, so the slot appears in the menu only once everything else is in place. Any failure removes
      everything the copy made, moves every set-aside file back and puts the options file back as it was.
    * Nothing of the source slot or of any slot but the target is written.

Nothing here touches Tk; the GUI runs it on a worker thread, and the tests drive it against a temporary save
folder with a fake process list.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_genealogy as gen
import vf1_long_paths as lp
import vf1_names
import vf1_rename_family as rename
import vf1_text
import vf1_save as save_format
import vf1_save_backup as save_backup
import vf1_save_layout as layout
import vf1_tree_memory
from vf1_window_text import T

SLOTS = rename.SLOTS
BACKUP_LABEL = save_backup.BEFORE_COPY
OPTIONS_SLOT_USED = 0x1B1FB             # theGameState offset of slot 1's in-use flag (one byte per slot)
LOGS_ROOT = rename.LOGS_ROOT             # "Virtual Families 1 Patcher"
NOT_COPIED = ("Backups", "Family Tree")  # in Save <S>: its backups, and the tree's page and pictures
# In Save <S>: the read-only reconciliation's report folder (vf1_reconcile: "Logs\\" + REPORT_FOLDER), written again
# whenever a family window shows the slot. Neither copied nor moved.
REGENERATED = ("Logs", "Reconciliation")
REPLACED = "Replaced Save"               # Backups\<date> Replaced Save <T>: what was in the target slot
_SIDECAR = re.compile(r"^Virtual Families(\d+)\.ldw(\.unreadable-\d+)?\.dat$", re.IGNORECASE)
_NAMES = re.compile(r"^Virtual Families(\d+)\.ldw\.txt$", re.IGNORECASE)    # vf1_names: the whole names
EVENT_MAIL = "Event Mail"                # vf1fun event_mail.inc: picked e-mails waiting on the computer
TIME_SKIP = "Time Skip"                  # vf1fun time_skip.inc: the Choose Time Skip Amount skip under way
LAST_NAMES = "Last Names"                # vf1_last_names: the family's last-name rules (Virtual Families<N>.ldw.dat)
_LAST_NAMES = re.compile(r"^Virtual Families(\d+)\.ldw(\.earlier-\d+|\.new-family(?:-\d+)?)?\.dat$",   # and earlier families,
                         re.IGNORECASE)                                       # and a new family's fresh file
ITEM_SLOTS = "Item Slots"               # vf1slots: Scrollable Item Slots' list (Virtual Families<N>.ldw.dat)
_ITEM_SLOTS = re.compile(r"^Virtual Families(\d+)\.ldw(\.(?:unreadable|earlier)-\d+)?\.dat$", re.IGNORECASE)
_COPIED = re.compile(r"^\[[^\]]*\] Family Copied (\d+)\r?$", re.MULTILINE)


class CopyError(Exception):
    """A copy that was refused or failed, with a reason a player can read."""


class GameRunning(CopyError):
    """The game that uses this save folder is running."""


# ---------------------------------------------------------------------------
# Reading the slots
# ---------------------------------------------------------------------------


def _used_offset(options: bytes, slot: int) -> int | None:
    size = rename._header(options, save_format.OPTIONS_SIZE)
    if size is None:
        return None
    return size + OPTIONS_SLOT_USED - save_format.GS_SAVED_END + (slot - 1)


def slot_used(options: bytes, slot: int) -> bool | None:
    """Slot ``slot``'s in-use flag in the options file's bytes, or None if they are not an options file."""
    offset = _used_offset(options, slot)
    return None if offset is None else options[offset] != 0


@dataclass
class SlotInfo:
    slot: int
    name: str | None              # the family name in the slot's save, or None
    has_save: bool                # "Virtual Families<N>.ldw" is there
    used: bool | None             # the slot menu's in-use flag, None when the options file cannot be read
    problem: str | None = None    # why it cannot be copied FROM

    @property
    def empty(self) -> bool:
        """No "Virtual Families<N>.ldw": the game sees no family here, whatever the options file says."""
        return not self.has_save

    @property
    def label(self) -> str:
        if self.empty:
            return T("copy_slot.slot_empty", "Save {slot}: (empty)", slot=self.slot)
        if self.name is None:
            return (T("copy_slot.slot_unreadable", "Save {slot}: (in use, cannot be read)", slot=self.slot)
                    if self.has_save else T("copy_slot.slot_in_use", "Save {slot}: (in use)", slot=self.slot))
        return T("copy_slot.slot_label", "Save {slot}: {name}", slot=self.slot,
                 name=self.name or T("copy_slot.no_name", "(no name)"))


def read_slots(folder: Path) -> list[SlotInfo]:
    """Each slot: its family name, and whether it is empty."""
    try:
        options = lp.long_path(rename.options_path(folder)).read_bytes()
    except OSError:
        options = b""
    out: list[SlotInfo] = []
    for slot in SLOTS:
        path = rename.save_path(folder, slot)
        used = slot_used(options, slot) if options else None
        try:
            data = lp.long_path(path).read_bytes()
        except FileNotFoundError:
            out.append(SlotInfo(slot, None, False, used, T("copy_slot.no_family", "This slot has no family.")))
            continue
        except OSError as exc:
            out.append(SlotInfo(slot, None, True, used,
                                T("copy_slot.save_unreadable", "The save could not be read: {error}", error=exc)))
            continue
        name = rename.save_name(data)
        if name is not None:
            name = vf1_names.Book(folder).full(slot, name)      # a short form shows as the whole name
        info = SlotInfo(slot, name, True, used)
        if name is None:
            info.problem = T("copy_slot.not_a_save", "{file} is not a Virtual Families save this tool can read.",
                             file=path.name)
        elif used is None:
            info.problem = T("copy_slot.menu_unreadable", "The slot menu file {file} could not be read.",
                             file=rename.options_path(folder).name)
        out.append(info)
    return out


# ---------------------------------------------------------------------------
# Which files are a slot's
# ---------------------------------------------------------------------------


def slot_root(folder: Path, slot: int) -> Path:
    return gen.slot_root(folder, slot)


def _numbers(slot: int) -> tuple[int, int, int]:
    return slot, slot + 20, slot + 40


def _renumber(name: str, source: int, target: int) -> str:
    """A game or sidecar file name of save number n (n = S, S+20, S+40) with T's number."""
    match = re.match(r"^(Virtual Families)(\d+)(\..*)$", name, re.IGNORECASE)
    if not match:
        return name
    number = int(match.group(2))
    return f"{match.group(1)}{number - source + target}{match.group(3)}"


def _slot_name(name: str, source: int, target: int) -> str:
    """A file name in Save <S> that names its slot ("... - Save 3.tree") with T's number."""
    return re.sub(rf"(?<=- Save ){source}(?!\d)", str(target), name)


def regenerated(inner: Path) -> bool:
    """A file inside "Save <S>" (``inner``: relative to it) that a family window writes again: the reconciliation
    report (REGENERATED)."""
    parts = tuple(p.casefold() for p in Path(inner).parts)
    return len(parts) > len(REGENERATED) and parts[:len(REGENERATED)] == tuple(p.casefold() for p in REGENERATED)


# The patcher's data folders whose files are each a save's (named after it: Virtual Families<N>.ldw...).
DATA_FOLDERS = ("Children", "Revive", "Skin Tones", "Outfits", EVENT_MAIL, vf1_names.FOLDER, LAST_NAMES, ITEM_SLOTS,
                TIME_SKIP)


def data_file_pattern(sub: str) -> re.Pattern:
    """The names a save's files have in the data folder ``sub`` (one of DATA_FOLDERS), the save's number first."""
    return (_NAMES if sub == vf1_names.FOLDER else _LAST_NAMES if sub == LAST_NAMES
            else _ITEM_SLOTS if sub == ITEM_SLOTS else _SIDECAR)


def time_skip_under_way(data: bytes) -> tuple[int, int, bool] | None:
    """(years asked for, years done, its price paid) of a Time Skip file that holds a time skip under way; None for
    an empty record (years asked for 0: no skip was under way at the save) and for a file vf1fun would find damaged.
    A skip saved before its first step is not yet paid for (time_skip.inc charges it with that step).

    Read as time_skip.inc TimeSkipDecode reads it (vf1_genealogy.time_skip_key: the years asked for at +24, done at
    +28, charged at +40). Which save it is bound to does not matter here: one under way is never copied."""
    import struct
    if gen.time_skip_key(data) is None:
        return None
    total, done = struct.unpack_from("<ii", data, 24)
    if total == 0:
        return None
    return total, done, struct.unpack_from("<I", data, 40)[0] == 1



def _linked(folder: Path, relative: Path, links: list[Path] | None) -> bool:
    """Whether a link (a junction or a symbolic link: vf1_long_paths.is_link) is on the way from ``folder`` to
    ``folder / relative`` (that path included); the link is added to ``links`` (once) when given."""
    link = lp.link_on_the_way(folder, relative)
    if link is not None and links is not None and link not in links:
        links.append(link)
    return link is not None


def slot_files(folder: Path, slot: int, links: list[Path] | None = None) -> list[Path]:
    """Every file of ``slot`` in ``folder`` (relative paths): the game's three, the patcher's data files, and
    everything in Save <slot> but its Backups folder. A link (a junction or a symbolic link) is never entered or
    listed: nothing in the place it names is a file of the slot. Each one met is added to ``links`` when given."""
    out: list[Path] = []
    for number in _numbers(slot):
        name = f"{save_format.SAVE_PREFIX}{number}.ldw"
        if not _linked(folder, Path(name), links) and lp.long_path(folder / name).is_file():
            out.append(Path(name))
    ini = layout.older_place("", "", f"Slot {slot}.ini")       # never moves (vf1_save_layout)
    if not _linked(folder, ini, links) and lp.long_path(folder / ini).is_file():
        out.append(ini)
    for sub in DATA_FOLDERS:
        # in both longer places (vf1_save_layout): the older layout's folder and the slot's own "Save <S>\Data\<kind>"
        for place in layout.kind_folders("", sub, slot)[:2]:          # the short layout's are listed below
            where = folder / place
            if _linked(folder, place, links):
                continue
            try:
                entries = sorted(lp.iterdir(where), key=lambda p: p.name.casefold())
            except OSError:
                entries = []
            for entry in entries:
                match = data_file_pattern(sub).match(entry.name)
                if match and int(match.group(1)) in _numbers(slot) and not _linked(where, Path(entry.name), links) \
                        and lp.long_path(entry).is_file():
                    out.append(place / entry.name)
    for root in layout.slot_roots(folder, slot):
        if not _linked(folder, root.relative_to(folder), links) and lp.long_path(root).is_dir():
            # every file there but its Backups folder (and the data files listed above)
            for relative in save_backup.files_to_back_up(root, links):
                inside = root.relative_to(folder) / relative
                if layout.is_short(inside) or layout.data_kind(inside) is None:
                    out.append(inside)
    return out


def in_a_slot_folder(relative: Path) -> bool:
    """Whether ``relative`` (to a save folder) is in one of the folders that hold a "Save <N>" each: they go with the
    slot whole."""
    return relative.parts[0].casefold() in (LOGS_ROOT.casefold(), layout.SHORT.casefold())


def _own_place(relative: Path) -> Path:
    """The one name a slot's file is known by, in whichever layouts it is (vf1_save_layout.key; a kind's file: its older
    layout's)."""
    kind = layout.data_kind(relative)
    long = layout.key(relative)
    return long if kind is None else layout.older_place("", kind, long.name)


def _not_routed(folder: Path, relative: Path, files: list[Path]) -> bool:
    """Whether file ``relative`` is also listed in another of its places (``files``) and is not the one the router reads
    (vf1_save_layout.route): a copy reads and carries only the one the game uses."""
    own = _own_place(relative)
    if not any(f != relative and str(_own_place(f)).casefold() == str(own).casefold() for f in files):
        return False
    return str(layout.route(Path(folder) / own)).casefold() != str(Path(folder) / relative).casefold()


def leftovers(folder: Path, slot: int, links: list[Path] | None = None) -> list[Path]:
    """Everything already in ``slot`` (relative paths), which the copy moves aside before it writes: the game's
    "<N>.ldw" / "<N+20>.ldw" / "<N+40>.ldw", "Slot <N>.ini", the Children and Outfits files of those numbers, and
    the whole "Patcher\\Save <N>" and "Virtual Families 1 Patcher\\Save <N>" folders (their Backups included, kept with
    them; a "Save <N>" that is itself a link moves aside as the link, never the place it names)."""
    out = [path for path in slot_files(folder, slot, links) if not in_a_slot_folder(path)]
    out += [root.relative_to(folder) for root in layout.slot_roots(folder, slot) if os.path.lexists(lp.long_path(root))]
    return out


def refuse_links_in_the_way(folder: Path, relatives, set_aside=(), error: type[Exception] | None = None) -> None:
    """Refuse (``error``, CopyError by default; nothing changed) when a file a tool would write, move or set aside at
    ``folder / relative`` lies behind a link (a junction or a symbolic link): it would land in, or be taken from, the
    place the link names. A link that is one of ``set_aside``, or inside one (moved aside with it, as the link), is
    not in the way of what is written after it."""
    aside = [[part.casefold() for part in Path(p).parts] for p in set_aside]
    for relative in relatives:
        link = lp.link_on_the_way(folder, Path(relative).parent)
        parts = [part.casefold() for part in link.relative_to(folder).parts] if link is not None else []
        if link is not None and not any(parts[:len(place)] == place for place in aside):
            raise (error or CopyError)(T(
                "copy_slot.link_in_the_way", "{link} is a link (a junction or a symbolic link) to another place. "
                "Nothing is ever written, moved or deleted through a link, so nothing was changed.", link=link))


def set_aside_folder(folder: Path, when: datetime, slot: int) -> Path:
    """A new "Backups\\<date> Replaced Save <N>" folder name (not made yet); Move Player Slot's too."""
    stamp = when.strftime('%Y-%m-%d %H-%M-%S')
    base = f"{stamp} {REPLACED} {slot}"
    backups = folder / save_backup.BACKUPS_FOLDER
    for attempt in range(1, 1000):
        candidate = backups / (base if attempt == 1 else f"{stamp} {attempt} {REPLACED} {slot}")
        if not lp.long_path(candidate).exists():
            return candidate
    raise CopyError(T("copy_slot.too_many", "Too many folders named {name} in {folder}.", name=base, folder=backups))


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------


@dataclass
class Write:
    path: Path                    # where, in the save folder
    data: bytes
    original: bytes | None        # what was there (None: nothing)
    what: str = ""


@dataclass
class LeftTimeSkip:
    path: Path                    # the Time Skip file left out of the copy (relative to the save folder)
    years: int                    # the years asked for
    done: int                     # the years lived so far
    paid: bool                    # its price was charged (with its first step)


@dataclass
class CopyPlan:
    folder: Path
    source: int
    target: int
    old_name: str
    new_name: str
    writes: list[Write] = field(default_factory=list)            # the copy's files
    set_aside: list[Path] = field(default_factory=list)          # what is in the target now, moved aside first
    aside_folder: Path | None = None                              # Backups\<date> Replaced Save <T>
    replaced_name: str | None = None                              # the family the copy replaces (None: none, or unreadable)
    target_save: bytes | None = None                              # the target's save as read (None: empty slot)
    options: Write | None = None                                   # written last
    left_out: list[Path] = field(default_factory=list)            # the source's files not copied (and why: above)
    time_skips: list[LeftTimeSkip] = field(default_factory=list)  # of left_out: a time skip under way (the report)
    links: list[Path] = field(default_factory=list)               # links met: never entered, copied or moved through


def _rebind_children(data: bytes, sources: dict[int, bytes], targets: dict[int, bytes]) -> tuple[bytes, bool]:
    """A Children file made to describe the copy of the source save it described; unchanged if it described none."""
    rekeyed = gen.rekey_children_sidecar(data, [(source, targets[number]) for number, source in sources.items()])
    return (data, False) if rekeyed is None else (rekeyed, True)


def place_key(path) -> str:
    """A file's place, however its path is spelled (upper and lower case, slashes)."""
    return os.path.normcase(os.path.normpath(str(path)))


def is_tree_data(relative: Path) -> bool:
    """One of the Family Tree Maker's own files in a slot ("Save <N>\\Data\\Family Tree": the tree file, its edits)."""
    relative = layout.key(relative)
    return ([p.casefold() for p in relative.parts[2:-1]] == ["data", vf1_tree_memory.TREE_FOLDER.casefold()]
            and relative.parts[0].casefold() == LOGS_ROOT.casefold() and relative.suffix.lower() in (".tree", ".json"))


def relocated_pictures(data: bytes, places: dict[str, str]) -> bytes | None:
    """A Family Tree Maker file whose pictures (a pasted one is kept in the slot, "Data\\Family Tree\\Pictures", and
    named by its whole path) go to their new places (``places``: place_key -> the new path); None when it names none of
    them. Any other picture, and everything else, stays as it is."""
    try:
        text = data.decode("utf-8")
        tree = json.loads(text)
    except (UnicodeDecodeError, ValueError):
        return None
    changed = False

    def visit(value) -> None:
        nonlocal changed
        for key, item in list(value.items() if isinstance(value, dict) else enumerate(value)):
            if isinstance(item, (dict, list)):
                visit(item)
            elif key in ("picture", "background_image") and isinstance(item, str) and place_key(item) in places:
                value[key], changed = places[place_key(item)], True
    if isinstance(tree, (dict, list)):
        visit(tree)
    if not changed:
        return None
    # laid out as the file was: the edits file's own layout (vf1_family_tree.Edits.save), else the tree file's
    if text.startswith('{\n  "') or text.startswith('{\r\n  "'):
        return (json.dumps(tree, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return json.dumps(tree, indent=1).encode("utf-8")


def _rewrite_tree(data: bytes, name: str, source: int, target: int, new_name: str) -> bytes:
    """A Family Tree Maker tree file for the target: its "slot", and for the current one its "family"."""
    try:
        tree = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return data
    if not isinstance(tree, dict) or tree.get("format") != vf1_tree_memory.FORMAT:
        return data
    if tree.get("slot") == source:
        tree["slot"] = target
    if name == f"Virtual Families 1 Family Tree - Save {source}.tree" and "family" in tree:
        tree["family"] = new_name
    return json.dumps(tree, indent=1).encode("utf-8")


def history_record(source: int, old: str, new: str, when: datetime, number: int) -> str:
    return (f"[{when.strftime('%Y-%m-%d %H:%M:%S')}] Family Copied {number}\r\n"
            f"  Copied from: Save {source}\r\n  Old name: {old or '(no name)'}\r\n  New name: {new}\r\n\r\n")


def _history_number(path: Path) -> int | None:
    path = layout.key(path)
    match = re.match(r"^Family History (\d+)\.txt$", path.name, re.IGNORECASE)
    if match and len(path.parts) >= 3 and [p.casefold() for p in path.parts[-3:-1]] == ["logs", "family history"]:
        return int(match.group(1))
    return None


def _read(path: Path) -> bytes:
    try:
        return lp.long_path(path).read_bytes()
    except OSError as exc:
        raise CopyError(T("copy_slot.could_not_read", "Could not read {file}: {error}", file=path.name,
                          error=exc)) from exc


def plan_copy(folder: Path, source: int, target: int, new_name: str, when: datetime,
              replace: bool = False) -> CopyPlan:
    """Every file the copy writes, and everything in the target it moves aside. A target that holds a family is
    refused unless ``replace``. Raises CopyError (nothing changed) on a refusal."""
    if source not in SLOTS or target not in SLOTS:
        raise CopyError(T("copy_slot.only_slots", "There are only save slots 1 to 5."))
    if source == target:
        raise CopyError(T("copy_slot.another_slot", "Choose another slot to copy into."))
    problem = rename.name_problem(new_name)
    if problem is not None:
        raise CopyError(problem)
    save = rename.save_path(folder, source)
    try:
        data = lp.long_path(save).read_bytes()
    except FileNotFoundError as exc:
        raise CopyError(T("copy_slot.no_family_in", "Save {slot} has no family ({file} is missing).", slot=source,
                          file=save.name)) from exc
    except OSError as exc:
        raise CopyError(T("copy_slot.could_not_read", "Could not read {file}: {error}", file=save.name,
                          error=exc)) from exc
    old_stored = rename.save_name(data)
    if old_stored is None:
        raise CopyError(T("copy_slot.not_a_save", "{file} is not a Virtual Families save this tool can read.",
                          file=save.name))
    # One character limit for every name box: the save keeps the short form of a longer name, the whole name is
    # in the slot's Names file (vf1_names), which the copy carries with one more line for the new name.
    book = vf1_names.Book(folder)
    old = book.full(source, old_stored)
    stored, entry = book.store(target, new_name, vf1_names.FAMILY_ROOM)
    target_names = [e for e in book.slots[source]]
    if entry is not None or (stored != new_name and all(e.short != stored for e in target_names)):
        target_names = [e for e in target_names if e.short != stored] + [
            entry or vf1_names.Entry(stored, vf1_names.FAMILY_ROOM, new_name)]
    options_file = rename.options_path(folder)
    options = _read(options_file)
    menu_at = rename._menu_name_offset(options, target)
    used_at = _used_offset(options, target)
    if menu_at is None or used_at is None or rename.menu_name(options, target) is None:
        raise CopyError(T("copy_slot.menu_not_readable", "The slot menu file {file} is not one this tool can read.",
                          file=options_file.name))
    # The game's own test: a slot holds a family when its "<N>.ldw" is there; the options file's flag and name
    # for it are only what the menu showed at the last start (module docstring).
    target_file = rename.save_path(folder, target)
    target_save = _read(target_file) if lp.long_path(target_file).exists() else None
    if target_save is not None and not replace:
        raise CopyError(T("copy_slot.holds_a_family", "Save {slot} holds a family. Copy Player Slot replaces a family "
                          "only when you answer Yes to replacing it; nothing was changed.", slot=target))

    plan = CopyPlan(folder, source, target, old, new_name)
    plan.target_save = target_save
    if target_save is not None:
        plan.replaced_name = rename.save_name(target_save)
        if plan.replaced_name is not None:
            plan.replaced_name = book.full(target, plan.replaced_name)
    plan.set_aside = leftovers(folder, target, plan.links)
    if plan.set_aside:
        plan.aside_folder = set_aside_folder(folder, when, target)
    # The game's files: the name in each that holds the source's.
    sources: dict[int, bytes] = {}
    targets: dict[int, bytes] = {}
    for number in _numbers(source):
        path = folder / f"{save_format.SAVE_PREFIX}{number}.ldw"
        if not lp.long_path(path).is_file():
            continue
        raw = data if number == source else _read(path)
        copy = raw
        at = rename._save_name_offset(raw)
        if at is not None and rename.save_name(raw) == old_stored:
            copy = rename._with_name(raw, at, rename.FAMILY_NAME_FIELD, stored)
        sources[number], targets[number] = raw, copy
    places: dict[str, str] = {}                       # each file's place -> the copy's (relocated_pictures)
    trees: list[int] = []                             # the Family Tree Maker's files, by their index in writes
    newest_history: tuple[int, int] | None = None     # (file number, index in writes)
    copied_numbers: list[int] = []
    files = slot_files(folder, source, plan.links)
    for relative in files:
        long = layout.key(relative)             # its long name: every rule below is by it
        parts = long.parts
        kind = layout.data_kind(relative)       # a data file, in the older layout's folder, Save <S>\Data or the short one
        if _not_routed(folder, relative, files):
            plan.left_out.append(relative)                          # the other place's copy: never the one read
            continue
        if len(parts) == 1:
            dest = long.with_name(_renumber(long.name, source, target))
        elif kind is not None and kind.casefold() == EVENT_MAIL.casefold():
            plan.left_out.append(relative)                          # paid-for e-mails: never doubled by a copy
            continue
        elif kind is not None and kind.casefold() == TIME_SKIP.casefold() \
                and (skip := time_skip_under_way(_read(folder / relative))) is not None:
            plan.left_out.append(relative)                          # a paid-for time skip: never doubled by a copy
            plan.time_skips.append(LeftTimeSkip(relative, *skip))
            continue
        elif kind is not None:                                      # a Children / Outfits / Names ... file
            # where the source's is: the older layout's folder, or Save <T>\Data\<kind> for one in Save <S>\Data
            renamed = _renumber(long.name, source, target)
            dest = long.with_name(renamed) if layout.is_older_layout(long) \
                else layout.kind_folders("", kind, target)[1] / renamed
        elif parts[0].casefold() == LOGS_ROOT.casefold():
            inner = Path(*parts[2:])
            if inner.parts and inner.parts[0].casefold() in (p.casefold() for p in NOT_COPIED) and len(inner.parts) > 1:
                plan.left_out.append(relative)
                continue
            if regenerated(inner):
                plan.left_out.append(relative)                      # the reconciliation report: written again
                continue
            renamed = Path(*[_slot_name(p, source, target) for p in inner.parts])
            dest = Path(LOGS_ROOT) / f"Save {target}" / renamed
        elif len(parts) == 2 and layout.is_older_layout(long):      # Virtual Families 1 Patcher Data\Slot <S>.ini
            dest = long.with_name(re.sub(rf"^Slot {source}(?!\d)", f"Slot {target}", long.name, flags=re.IGNORECASE))
        else:                                                       # nothing else is listed
            dest = long.with_name(_renumber(long.name, source, target))
        if layout.is_short(relative):
            dest = layout.short(dest) or dest
        raw = data if relative == Path(save.name) else _read(folder / relative)
        what = "copied"
        if len(parts) == 1:                                           # a game file
            number = int(re.search(r"(\d+)\.ldw$", relative.name).group(1))
            body = targets.get(number, raw)
            what = "renamed" if body != raw else "copied"
        elif kind in (gen.CHILDREN_KIND, gen.REVIVE_KIND, gen.SKIN_KIND):
            body, rebound = _rebind_children(raw, sources, targets)
            what = "matched to the copy" if rebound else "copied"
        elif kind == vf1_names.FOLDER:
            body = vf1_names.render(target_names) if int(_NAMES.match(long.name).group(1)) == source else raw
            what = "copied, with the new name" if body != raw else "copied"
        elif relative.suffix.lower() == ".tree":
            body = _rewrite_tree(raw, long.name, source, target, new_name)
            what = "renamed" if body != raw else "copied"
        else:
            body = raw
        plan.writes.append(Write(dest, body, None, what))
        places[place_key(folder / relative)] = places[place_key(folder / long)] = str(folder / dest)
        if is_tree_data(relative):
            trees.append(len(plan.writes) - 1)
        number = _history_number(relative)
        if number is not None:
            copied_numbers.append(len(plan.writes) - 1)
            if newest_history is None or number > newest_history[0]:
                newest_history = (number, len(plan.writes) - 1)
    for index in trees:
        plan.writes[index].data = relocated_pictures(plan.writes[index].data, places) or plan.writes[index].data
    if newest_history is not None:
        count = 1
        for index in copied_numbers:
            text = vf1_text.decode_lines(plan.writes[index].data)
            count = max([count] + [int(n) + 1 for n in _COPIED.findall(text)])
        newest = plan.writes[newest_history[1]]
        prefix = b"" if not newest.data or newest.data.endswith(b"\n") else b"\r\n"
        newest.data += prefix + history_record(source, old, new_name, when, count).encode("utf-8")
        newest.what = "copied, with a Family Copied record"

    names_name = vf1_names.file_name(target).casefold()
    if target_names and not any(layout.data_kind(w.path) == vf1_names.FOLDER and layout.key(w.path).name.casefold() == names_name
                                for w in plan.writes):     # the source had no Names file: a new one
        plan.writes.append(Write(layout.layout_place(folder, layout.older_place(
            "", vf1_names.FOLDER, vf1_names.file_name(target))),
                                 vf1_names.render(target_names), None, "the whole names"))
    menu = rename._with_name(options, menu_at, rename.OPTIONS_NAME_STRIDE, stored)
    menu = menu[:used_at] + b"\x01" + menu[used_at + 1:]
    plan.options = Write(Path(options_file.name), menu, options, "slot menu")
    refuse_links_in_the_way(folder, plan.set_aside)
    refuse_links_in_the_way(folder, [w.path for w in plan.writes], plan.set_aside)
    return plan


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _write_atomically(path: Path, data: bytes) -> None:
    """Replace (or make) ``path`` with ``data`` through a temporary file beside it, then verify."""
    temporary = lp.temporary_beside(path)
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
        raise CopyError(T("copy_slot.not_read_back", "{file} did not read back as written.", file=path.name))


@dataclass
class CopyResult:
    folder: Path
    source: int
    target: int
    old_name: str
    new_name: str
    backup: save_backup.BackupResult
    written: list[Path] = field(default_factory=list)
    set_aside: list[Path] = field(default_factory=list)       # what was in the target (relative to the save folder)
    aside_folder: Path | None = None                           # where it went: Backups\<date> Replaced Save <T>
    replaced: bool = False                                     # the target held a family
    replaced_name: str | None = None
    left_out: list[Path] = field(default_factory=list)
    time_skips: list[LeftTimeSkip] = field(default_factory=list)   # of left_out: a time skip under way
    links: list[Path] = field(default_factory=list)            # links met (the backup's too): skipped, never followed


def running_exe(folder: Path, processes: save_backup.ProcessController) -> tuple[str, bool]:
    """(the game's exe, whether it is running); CopyError (nothing changed) when that cannot be told. Move and Delete
    Player Slot say "running" in their own words (vf1_move_slot, vf1_delete_slot)."""
    exe = save_backup.game_exe_name(folder)
    try:
        running = processes.find(exe)
    except (OSError, save_backup.BackupError) as exc:
        raise CopyError(T("copy_slot.not_checked",
                          "Could not check whether {exe} is running, so nothing was changed ({error}).",
                          exe=exe, error=exc)) from exc
    return exe, bool(running)


def _refuse_if_running(folder: Path, processes: save_backup.ProcessController) -> None:
    exe, running = running_exe(folder, processes)
    if running:
        raise GameRunning(T(
            "copy_slot.running",
            "{exe} is running. Close the game first (quit it normally from its menu): it saves by itself "
            "every 10 minutes and when it quits, which would write over the copy's place in the slot menu. "
            "Nothing was changed.", exe=exe))


def _remove_folders(made: list[Path]) -> None:
    for directory in sorted(made, key=lambda p: len(p.parts), reverse=True):
        try:
            lp.long_path(directory).rmdir()
        except OSError:
            pass


def _undo(folder: Path, done: list[Write], made: list[Path], moved: list[tuple[Path, Path]],
          aside_made: list[Path]) -> list[str]:
    """Remove every file the copy wrote (the options file put back), move every set-aside file back, and remove
    the folders the copy made; the ones that could not be."""
    problems: list[str] = []
    for write in reversed(done):
        path = folder / write.path
        try:
            if write.original is None:
                if lp.long_path(path).exists():
                    lp.long_path(path).unlink()
            elif not lp.long_path(path).exists() or lp.long_path(path).read_bytes() != write.original:
                _write_atomically(path, write.original)
        except (OSError, CopyError) as exc:
            problems.append(f"{write.path}: {exc}")
    _remove_folders(made)                       # a new "Save <T>" first, so the old one can move back
    for relative, aside in reversed(moved):
        try:
            os.rename(lp.long_path(aside), lp.long_path(folder / relative))
        except OSError as exc:
            problems.append(T("copy_slot.not_moved_back", "{file} (it is in {place}): {error}", file=relative,
                              place=aside, error=exc))
    _remove_folders(aside_made)
    return problems


def kind_markers(folder: Path, source: int, target: int) -> list[Path]:
    """Save <target>'s "Data\\<kind>" folder for each kind whose Save <source> folder is there (vf1_save_layout: a
    folder that exists, even empty, is where the kind's next file starts), for Copy and Move to make, so the target's
    files start where the source's do. Never one behind a link (vf1_save_layout.link_in_the_way)."""
    out = []
    for kind in layout.KINDS:
        here, there = layout.kind_folders(folder, kind, source)[1], layout.kind_folders(folder, kind, target)[1]
        if lp.long_path(here).is_dir() and layout.link_in_the_way(here) is None \
                and layout.link_in_the_way(there) is None:
            out.append(there)
    return out


def _make_folders(path: Path, made: list[Path]) -> None:
    missing: list[Path] = []
    parent = path.parent
    while not lp.long_path(parent).exists():
        missing.append(parent)
        parent = parent.parent
    for directory in reversed(missing):
        lp.long_path(directory).mkdir()
        made.append(directory)


def _target_as_planned(plan: CopyPlan) -> None:
    """The target holds what the plan read: the same save (or none), and the same files to move aside."""
    path = rename.save_path(plan.folder, plan.target)
    now = lp.long_path(path).read_bytes() if lp.long_path(path).exists() else None
    if now != plan.target_save:
        raise CopyError(T("copy_slot.save_changed", "Save {slot} changed while the copy was being made.",
                          slot=plan.target))
    if {str(p).casefold() for p in leftovers(plan.folder, plan.target)} != {str(p).casefold() for p in plan.set_aside}:
        raise CopyError(T("copy_slot.files_changed", "The files of Save {slot} changed while the copy was being made.",
                          slot=plan.target))


def copy_slot(
    folder: Path,
    source: int,
    target: int,
    new_name: str,
    processes: save_backup.ProcessController | None = None,
    now: datetime | None = None,
    replace: bool = False,
) -> CopyResult:
    """Copy save slot ``source`` of ``folder`` into slot ``target`` as ``new_name``.

    A target that holds a family is replaced only with ``replace`` (the GUI asks first). Refused (CopyError,
    nothing changed) when the name breaks the rule, the game is running, the target holds a family and
    ``replace`` is not set, or the saves cannot be read. Otherwise the folder is backed up first, everything in the
    target is moved into Backups\\<date> Replaced Save <T>, every file is written through a
    temporary file and read back, the options file last, and any failure puts everything back.
    """
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    _refuse_if_running(folder, controller)
    plan = plan_copy(folder, source, target, new_name, when, replace=replace)
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise CopyError(T("copy_slot.backup_failed", "The backup before copying failed, so nothing was changed. "
                          "{error}", error=exc)) from exc
    # The backup took a moment; the game may have been started meanwhile.
    _refuse_if_running(folder, controller)
    done: list[Write] = []
    made: list[Path] = []
    moved: list[tuple[Path, Path]] = []
    aside_made: list[Path] = []
    notes: list[tuple[Path, bytes]] = []
    try:
        _target_as_planned(plan)
        if plan.aside_folder is not None:
            if lp.long_path(plan.aside_folder).exists():
                raise CopyError(T("copy_slot.already_there", "{name} is already there; try again in a moment.",
                                  name=plan.aside_folder.name))
            for relative in plan.set_aside:
                aside = plan.aside_folder / relative
                _make_folders(aside, aside_made)
                os.rename(lp.long_path(folder / relative), lp.long_path(aside))
                moved.append((relative, aside))
        for write in plan.writes:
            path = folder / write.path
            if lp.long_path(path).exists():
                raise CopyError(T("copy_slot.changed_meanwhile", "{file} changed while the copy was being made.",
                                  file=write.path))
            _make_folders(path, made)
            done.append(write)
            _write_atomically(path, write.data)
        _refuse_if_running(folder, controller)
        options = plan.options
        assert options is not None
        if lp.long_path(folder / options.path).read_bytes() != options.original:
            raise CopyError(T("copy_slot.changed_meanwhile", "{file} changed while the copy was being made.",
                              file=options.path))
        done.append(options)
        _write_atomically(folder / options.path, options.data)
        for marker in kind_markers(folder, source, target):        # an empty Save <S>\Data\<kind> says where its
            _make_folders(marker / "-", made)                      # file starts: Save <T>'s says the same
        # vf1last.dll's note of the fresh file each family uses: the replaced family's lines go, the copied
        # family's follow its fresh files (Codex on #331)
        import vf1_last_names
        notes = vf1_last_names.retarget_note(folder, target, source)
        # Read the copy back through the same readers the slot list uses.
        menu = lp.long_path(folder / options.path).read_bytes()
        copied = lp.long_path(rename.save_path(folder, target)).read_bytes()
        book = vf1_names.Book(folder)
        if book.full(target, rename.save_name(copied) or "") != new_name \
                or book.full(target, rename.menu_name(menu, target) or "") != new_name \
                or slot_used(menu, target) is not True:
            raise CopyError(T("copy_slot.no_new_name", "Save {slot} does not hold the new name.", slot=target))
        save_format.parse_save(copied)
        for write in plan.writes:
            if lp.long_path(folder / write.path).read_bytes() != write.data:
                raise CopyError(T("copy_slot.not_read_back", "{file} did not read back as written.", file=write.path))
    except (OSError, CopyError, save_format.SaveFormatError) as exc:
        import vf1_last_names
        problems = vf1_last_names.restore_notes(notes) + _undo(folder, done, made, moved, aside_made)
        if problems:
            raise CopyError(T(
                "copy_slot.failed_not_put_back",
                "The copy failed ({error}) and these files could not be put back: {files}. Your backup is in "
                "{backup}.", error=exc, files="; ".join(problems), backup=backup.backup_folder)) from exc
        raise CopyError(T(
            "copy_slot.failed_put_back",
            "The copy failed ({error}); everything was put back as it was. A backup is in {backup}.", error=exc,
            backup=backup.backup_folder)) from exc
    return CopyResult(folder, source, target, plan.old_name, new_name, backup,
                      [w.path for w in plan.writes] + [plan.options.path], list(plan.set_aside), plan.aside_folder,
                      plan.target_save is not None, plan.replaced_name, plan.left_out, plan.time_skips,
                      _merged_links(plan.links, backup.links))


def _merged_links(*lists: list[Path]) -> list[Path]:
    """Every link once (by its path, without case), in the order met."""
    seen: set[str] = set()
    out: list[Path] = []
    for path in (p for links in lists for p in links):
        if str(path).casefold() not in seen:
            seen.add(str(path).casefold())
            out.append(Path(path))
    return out
