"""Delete Player Slot: send every file tied to one save slot to the Windows Recycle Bin.

The Virtual Villagers Fun Patcher's Delete (its src/vv_delete_slot.py; the owner, 2026-11-23: the Copy Player Slot
window's "Delete" choice sends EVERY file linked to a save slot to the Recycle Bin -- "files linked to save slots =
logs, sidecars, backups, family tree files (NOT images) etc"). Nothing is ever deleted for good: every file goes
through the Windows shell's Recycle Bin (vf1_translations.recycle: SHFileOperationW with FOF_ALLOWUNDO), so the
player can put any of it back from there. No new backup is made (the owner: the Recycle Bin is the way back).

What goes (Move Player Slot's list, patcher/vf1_move_slot.py slot_everything, so the two never disagree)
    * The slot save "Virtual Families<S>.ldw" and the game's older copies "<S+20>.ldw" / "<S+40>.ldw";
      "Slot <S>.ini" and the Children, Revive, Skin Tones, Outfits, Event Mail, Names, Last Names, Item Slots and
      Time Skip files of S, S+20 and S+40 in "Virtual Families 1 Patcher Data" (vf1_copy_slot.DATA_FOLDERS);
      everything in "Virtual Families 1 Patcher\\Save <S>" (the Family History log, the Family Tree Maker's files
      and its Backups folder).
    * In every whole-folder backup in "Backups" (a "<date> ..." folder, or a copy that stopped part-way):
      only that slot's files, found the same way inside the backup (its Long Paths folder too: a long file kept
      under a short name, vf1_save_backup.long_places, is the slot's by its own place), so every other slot of every
      backup can still be restored. And the slot's own "<date> Replaced Save <S>" folders.
    NOT recycled: pictures (.png, .jpg, .jpeg, .bmp, .gif) -- the owner: "NOT images". They stay where they are and
    the list shows them as kept.
    (The Virtual Villagers patcher also keeps the lines of its "Copies Index" files for the recycled repair copies,
    so a Recycle Bin restore finds them again. Virtual Families 1's patcher keeps no repair copies and no index, so
    there is nothing of that kind to keep here; nothing outside the slot's own files is written but the slot menu.)

Order and safety
    * Refused while the game runs. The player sees every file first (`Plan.preview`) and is asked twice; what they
      confirmed is fingerprinted (each file's size and time, the slot menu's bytes), and anything changed since
      refuses.
    * The save folder's own files go first, then each backup's, then the set-aside folders. If Windows refuses a
      batch, everything stops and the result says what went and what did not (every file checked).
    * Fast (the Virtual Villagers patcher's PR #876, the owner 2026-11-25: "almost instant"): one Recycle Bin call
      for each of those parts; a folder that holds nothing but the slot's files (no picture, no other file, no
      link), 30 or more, sent whole as one item; and the drive's "is there a Recycle Bin?" question asked once,
      while the player reads the list (vf1_translations.check_recycle_bins: a drive with none is refused, never a
      permanent delete).
    * The slot menu "Virtual Families0.ldw" is written LAST -- and also after a failure once the slot's save is
      gone -- with only the slot's in-use flag cleared, exactly what the game's own Delete Family does
      (docs/vf1-save-format.md 1.2), so the slot is never listed with no save behind it.
    * The slot's folders left empty are removed (empty folders only).
    * A file whose path is 260 characters or more (a deep save folder or backup) cannot go to the Recycle Bin:
      Windows' shell takes no longer path. It is never sent (vf1_translations.recycle also refuses one before
      anything is touched) and never holds back the rest: the other files go as usual, and it stays where it is,
      listed -- in the message (the first 25, then "...and N more", as the Virtual Villagers patcher's
      vv_copy_slot_window does) and in the Run Log (every one, by its full path). It is never deleted for good.
"""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_copy_slot as cs
import vf1_long_paths as lp
import vf1_move_slot as ms
import vf1_rename_family as rename
import vf1_save_backup as save_backup
import vf1_save_layout as layout
from vf1_window_text import T, W

TITLE = W("delete_slot.title", "Delete Player Slot")
PICTURES = (".png", ".jpg", ".jpeg", ".bmp", ".gif")
BATCH = 1000                     # files or whole folders per Recycle Bin call
LEFT_SHOWN = 25                  # the files still there that the message names (the Virtual Villagers patcher's)
# A folder costs Windows about as much to recycle as 30 loose files (the Virtual Villagers patcher's PR #876,
# measured 2026-11-25: ~0.2 s a folder whatever it holds, ~5 ms a file), so only a folder of at least that many of
# the slot's files goes whole (the owner approved one Recycle Bin entry per such folder).
WHOLE_FOLDER_FROM = 30
# vf1_copy_slot.set_aside_folder's names, "<YYYY-MM-DD HH-MM-SS> Replaced Save <N>", and the ones made before the short
# names, "Replaced by copy|move <YYYY-MM-DD HH-MM-SS> - Save <N> - <old name>".
_STAMP = r"\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}"
_ASIDE = re.compile(rf"^(?:Replaced by (?:copy|move) {_STAMP} - Save (?P<old>[1-5]) - |"
                    rf"{_STAMP}(?: \d+)? Replaced Save (?P<new>[1-5])$)", re.IGNORECASE)


class DeleteError(cs.CopyError):
    """A delete that was refused or failed, with a reason a player can read."""


class GameRunning(DeleteError):
    """The game that uses this save folder is running."""


def is_picture(path: Path) -> bool:
    return Path(path).name.casefold().endswith(PICTURES)


@dataclass
class Group:
    """Files recycled together: the save folder's own, one backup's, or one set-aside folder's."""
    where: str                                   # "" the save folder; else "Backups\\<folder>"
    root: Path | None = None                     # the folder it was found in (never itself recycled)
    files: list[Path] = field(default_factory=list)
    pictures: list[Path] = field(default_factory=list)
    folders: list[Path] = field(default_factory=list)   # the slot's folders to remove once empty
    aside: Path | None = None                    # a whole set-aside folder


@dataclass
class Plan:
    folder: Path
    slot: int
    name: str | None                             # the family (None: its save cannot be read, or there is none)
    options_before: bytes | None
    options_after: bytes | None
    groups: list[Group] = field(default_factory=list)
    fingerprints: tuple = ()
    links: list[Path] = field(default_factory=list)   # links met: never entered, so nothing in them is deleted

    @property
    def files(self) -> list[Path]:
        return [p for g in self.groups for p in g.files]

    @property
    def pictures(self) -> list[Path]:
        return [p for g in self.groups for p in g.pictures]

    @property
    def backups(self) -> int:
        return sum(1 for g in self.groups if g.where and g.aside is None)

    @property
    def asides(self) -> int:
        return sum(1 for g in self.groups if g.aside is not None)

    def signature(self) -> tuple:
        return (tuple(sorted(str(p).casefold() for p in self.files)), self.fingerprints)

    def preview(self) -> list[str]:
        rel = lambda p: str(Path(p).relative_to(self.folder))            # noqa: E731
        lines = [T("delete_slot.preview_recycled", "Recycled:  {file}", file=rel(p)) for p in self.files]
        lines += [T("delete_slot.preview_kept", "Kept (pictures):  {file}", file=rel(p)) for p in self.pictures]
        return lines


# ---------------------------------------------------------------------------
# What goes
# ---------------------------------------------------------------------------


def _discover(root: Path, slot: int, where: str, links: list[Path] | None = None) -> Group:
    """Slot ``slot``'s files in the save folder (or the backup) ``root``; never anything behind a link (each link
    met is added to ``links`` when given)."""
    group = Group(where, root)
    found = {str(root / relative).casefold(): root / relative for relative in ms.slot_everything(root, slot, links)}
    # A backup's long file is kept under a short name in its Long Paths folder (vf1_save_backup.long_places; the
    # Virtual Villagers patcher's vv_delete_slot._discover): what it IS comes from its own place in the save folder;
    # the stored path is only where to recycle it.
    logical: dict[str, Path] = {}
    if where:
        for relative, stored in save_backup.long_places(root, links).items():
            if ms.slot_of_relative(relative, slot):
                found.setdefault(str(stored).casefold(), stored)
                logical[str(stored).casefold()] = relative
    for path in sorted(found.values(), key=lambda p: str(p).casefold()):
        (group.pictures if is_picture(logical.get(str(path).casefold(), path)) else group.files).append(path)
    group.folders = layout.slot_roots(root, slot)
    return group


def _set_aside_groups(folder: Path, slot: int, links: list[Path] | None = None) -> list[Group]:
    """The slot's own "<date> Replaced Save <S>" folders (older: "Replaced by copy/move <date> - Save <S> - ...") in Backups (never a link, nor anything
    in one: each link met is added to ``links`` when given)."""
    backups = folder / save_backup.BACKUPS_FOLDER
    out: list[Group] = []
    if cs._linked(folder, Path(save_backup.BACKUPS_FOLDER), links) or not lp.long_path(backups).is_dir():
        return out
    for entry in sorted(lp.iterdir(backups), key=lambda p: p.name.casefold()):
        match = _ASIDE.match(entry.name)
        if not match or int(match["old"] or match["new"]) != slot:
            continue
        if cs._linked(backups, Path(entry.name), links) or not lp.long_path(entry).is_dir():
            continue
        group = Group(f"{save_backup.BACKUPS_FOLDER}\\{entry.name}", backups, aside=entry)
        for path in ms.walk(entry, links):
            (group.pictures if is_picture(path) else group.files).append(path)
        out.append(group)
    return out


def _snapshots(folder: Path, links: list[Path] | None = None) -> list[Path]:
    """Every whole-folder copy in Backups (a backup, or a copy that stopped part-way): never a set-aside folder,
    never a link (each one met is added to ``links`` when given)."""
    backups = folder / save_backup.BACKUPS_FOLDER
    if cs._linked(folder, Path(save_backup.BACKUPS_FOLDER), links) or not lp.long_path(backups).is_dir():
        return []
    return [entry for entry in sorted(lp.iterdir(backups), key=lambda p: p.name.casefold())
            if not entry.name.casefold().startswith("replaced by ") and not _ASIDE.match(entry.name)
            and not cs._linked(backups, Path(entry.name), links) and lp.long_path(entry).is_dir()]


NO_SAVE = W("delete_slot.no_save", "(no save -- leftover files)")
UNREADABLE = W("delete_slot.unreadable", "(unreadable save)")


def deletable_slots(folder: Path) -> list[tuple[int, str]]:
    """Every slot Delete can be used on -- any slot with a file plan_delete finds (its save, its leftovers, its files
    in a backup, a set-aside folder of it), not only a slot with a readable save -- with its label: "Save 2: <family>",
    "Save 2: (no save -- leftover files)", "Save 2: (unreadable save)"."""
    out: list[tuple[int, str]] = []
    for slot in cs.SLOTS:
        try:
            plan = plan_delete(folder, slot)
        except (DeleteError, OSError):
            continue
        if plan.name is not None:
            what = plan.name or T("delete_slot.no_name", "(no name)")
        elif lp.long_path(rename.save_path(Path(folder), slot)).is_file():
            what = T(UNREADABLE)
        else:
            what = T(NO_SAVE)
        out.append((slot, T("delete_slot.slot_label", "Save {slot}: {name}", slot=slot, name=what)))
    return out


def plan_delete(folder: Path, slot: int) -> Plan:
    folder = Path(folder)
    if slot not in cs.SLOTS:
        raise DeleteError(T("delete_slot.only_slots", "There are only save slots 1 to 5."))
    save = rename.save_path(folder, slot)
    name = None
    if lp.long_path(save).is_file():
        try:
            stored = rename.save_name(lp.long_path(save).read_bytes())
        except OSError as exc:
            raise DeleteError(T("delete_slot.could_not_read", "Could not read {file}: {error}", file=save.name,
                                error=exc)) from exc
        if stored is not None:
            import vf1_names
            name = vf1_names.Book(folder).full(slot, stored)
    options_file = rename.options_path(folder)
    before = after = None
    if lp.long_path(options_file).is_file():
        before = lp.long_path(options_file).read_bytes()
        used = cs._used_offset(before, slot)
        if used is None:
            raise DeleteError(T("delete_slot.menu_not_readable", "The slot menu file {file} is not one this tool can "
                                "read.", file=options_file.name))
        changed = bytearray(before)
        changed[used] = 0
        after = bytes(changed)
    plan = Plan(folder, slot, name, before, after)
    try:
        plan.groups.append(_discover(folder, slot, "", plan.links))
        for snapshot in _snapshots(folder, plan.links):
            group = _discover(snapshot, slot, f"{save_backup.BACKUPS_FOLDER}\\{snapshot.name}", plan.links)
            if group.files or group.pictures:
                plan.groups.append(group)
        plan.groups += _set_aside_groups(folder, slot, plan.links)
    except OSError as exc:
        raise DeleteError(T("delete_slot.could_not_list", "Could not list the save folder: {error}",
                            error=exc)) from exc
    if not plan.files:                       # nothing at all, or only pictures (which always stay)
        raise DeleteError(T("delete_slot.no_files", "Save {slot} has no files to delete.", slot=slot))
    prints = []
    for path in plan.files + plan.pictures:
        try:
            info = lp.long_path(path).stat()
            prints.append((str(path).casefold(), info.st_size, info.st_mtime_ns))
        except OSError:
            prints.append((str(path).casefold(), None))
    prints.append(("slot menu", hashlib.sha256(before).hexdigest() if before is not None else None))
    plan.fingerprints = tuple(sorted(prints, key=lambda f: f[0]))
    return plan


# ---------------------------------------------------------------------------
# The delete
# ---------------------------------------------------------------------------


@dataclass
class DeleteResult:
    folder: Path
    slot: int
    name: str | None
    recycled: list[Path] = field(default_factory=list)
    not_recycled: list[Path] = field(default_factory=list)
    pictures: list[Path] = field(default_factory=list)
    backups_touched: int = 0
    asides: list[Path] = field(default_factory=list)
    problem: str | None = None                   # why it stopped (None: everything went)
    notes: list[str] = field(default_factory=list)
    links: list[Path] = field(default_factory=list)   # links met: left as they are, nothing in them deleted



def too_long_for_the_recycle_bin(path: Path) -> bool:
    """Windows' shell takes no path of 260 characters or more (no \\\\?\\ form), so such a file is left where it
    is: never sent, and never deleted for good."""
    return lp.too_long(path)

def left_text(result: DeleteResult) -> str:
    """The files still in place, by their place in the save folder, one to a line: the first LEFT_SHOWN, then
    "...and N more" (the Virtual Villagers patcher's src/vv_copy_slot_window.py, its partly-deleted message)."""
    lines = [f"  {p.relative_to(result.folder)}" for p in result.not_recycled[:LEFT_SHOWN]]
    if len(result.not_recycled) > LEFT_SHOWN:
        lines.append(T("gui.and_more_indented", "  ...and {count} more", count=len(result.not_recycled) - LEFT_SHOWN))
    return "\n".join(lines)


def run_log_text(result: DeleteResult) -> str:
    """The Run Log's lines for a delete that stopped: why, and every file still in place by its full path."""
    head = T("delete_slot.run_log_partly", "Delete Player Slot: Save {slot} was only partly deleted. {problem} "
             "{recycled} file(s) are in the Recycle Bin; {left} are still here:", slot=result.slot,
             problem=result.problem, recycled=len(result.recycled), left=len(result.not_recycled))
    return "\n".join([head] + [f"  {lp.shown_path(p)}" for p in result.not_recycled]) + "\n"


def _refuse_if_running(folder: Path, processes) -> None:
    try:
        exe, running = cs.running_exe(folder, processes)
    except cs.CopyError as exc:
        raise DeleteError(str(exc)) from exc
    if running:
        raise GameRunning(T(
            "delete_slot.running",
            "{exe} is running. Close the game first (quit it normally from its menu): it saves by itself "
            "every 10 minutes and when it quits, which would write the slot's files again. Nothing was changed.",
            exe=exe))


def _remove_empty(folders: list[Path]) -> None:
    for root in folders:
        if not lp.long_path(root).is_dir() or lp.is_link(root):
            continue
        # Never into a link: a folder holding one is not empty, so it (and the link) stays.
        for dirpath in sorted((d for d, _dirs, _files in lp.walk(root)), key=lambda d: -len(str(d))):
            try:
                os.rmdir(lp.long_path(dirpath))                        # only an empty folder: anything left in it stays
            except OSError:
                pass


def _shell(paths: list[Path]) -> None:
    import vf1_translations
    vf1_translations.recycle(paths)


def warm_recycle_bin(folder: Path) -> None:
    """Have Windows' "is there a Recycle Bin on this drive?" answered while the player reads the list (it adds up
    the whole Recycle Bin, which can take a second or more), so the delete itself does not wait for it."""
    import vf1_translations
    vf1_translations.prepare_recycle_bin(folder)


def _holds_no_file(folder: Path) -> bool:
    """An empty folder (or only empty folders in it), no link anywhere."""
    with os.scandir(lp.long_path(folder)) as scan:
        for entry in scan:
            if lp.is_link(entry) or not entry.is_dir(follow_symlinks=False) or not _holds_no_file(folder / entry.name):
                return False
    return True


def _recycle_items(root: Path | None, files: list[Path]) -> list[tuple[Path, list[Path]]]:
    """What to hand Windows for ``files`` (all under ``root``), each with the files it holds: a folder below
    ``root`` that holds nothing but those files -- at any depth: no other file, no picture, no link -- and at least
    WHOLE_FOLDER_FROM of them goes whole, as ONE item; every other file goes by itself. The same files either way,
    and the result is still checked file by file. ``root`` itself (the save folder, a backup, the Backups folder)
    is never sent (the Virtual Villagers patcher's _recycle_items, PR #876)."""
    if root is None:
        return [(p, [p]) for p in files]
    prefix = str(root).rstrip("\\/") + os.sep
    folded_prefix = prefix.casefold()
    listed = {str(p).casefold() for p in files}
    parts_of: list[list[str] | None] = []
    ancestors: dict[str, int] = {}                # each folder holding listed files: how many, at any depth
    for path in files:
        text = str(path)
        if not text.casefold().startswith(folded_prefix):
            parts_of.append(None)
            continue
        parts = text[len(prefix):].split(os.sep)
        parts_of.append(parts)
        for depth in range(1, len(parts)):
            key = (prefix + os.sep.join(parts[:depth])).casefold()
            ancestors[key] = ancestors.get(key, 0) + 1
    whole: dict[str, bool] = {}

    def is_whole(folder: str) -> bool:
        key = folder.casefold()
        if key in whole:
            return whole[key]
        ok = True
        try:
            with os.scandir(lp.long_path(folder)) as scan:
                entries = list(scan)
        except OSError:
            entries, ok = [], False
        for entry in entries:                    # every entry, so each folder inside is judged too
            here = folder + os.sep + entry.name
            try:
                if lp.is_link(entry):
                    ok = False
                elif entry.is_dir(follow_symlinks=False):
                    if here.casefold() in ancestors:
                        ok = is_whole(here) and ok
                    elif not _holds_no_file(Path(here)):
                        ok = False
                elif here.casefold() not in listed:
                    ok = False
            except OSError:
                ok = False
        whole[key] = ok
        return ok

    items: dict[str, tuple[Path, list[Path]]] = {}
    for path, parts in zip(files, parts_of):
        place = path
        for depth in range(1, len(parts or ())):
            folder = prefix + os.sep.join(parts[:depth])
            # the "Patcher" folder itself always stays: the save folder uses the short names while it is there
            if depth == 1 and layout.is_short(parts[0]):
                continue
            if ancestors[folder.casefold()] >= WHOLE_FOLDER_FROM and is_whole(folder):
                place = Path(folder)
                break
        items.setdefault(str(place).casefold(), (place, []))[1].append(path)
    return list(items.values())


def delete_slot(folder: Path, slot: int, processes=None, now: datetime | None = None, expected: tuple | None = None,
                recycle=None) -> DeleteResult:
    """Send slot ``slot``'s files to the Recycle Bin (see the module's notes). ``recycle`` replaces the Windows call
    in tests (a list of paths; raises OSError when they cannot all go)."""
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    send = recycle or _shell
    _refuse_if_running(folder, controller)
    plan = plan_delete(folder, slot)
    if expected is not None and plan.signature() != expected:
        raise DeleteError(T("delete_slot.changed_after_confirm", "The files of Save {slot} changed after you "
                            "confirmed, so nothing was deleted. Try again to see the list as it is now.", slot=slot))
    result = DeleteResult(folder, slot, plan.name, pictures=plan.pictures, links=list(plan.links))
    long_left: list[Path] = []
    for group in plan.groups:
        try:
            # A file the Recycle Bin cannot take (a path of 260 characters or more) is left where it is; it never
            # stops its neighbors from going (the main PC, on C8).
            long_left += [p for p in group.files if too_long_for_the_recycle_bin(p)]
            # One call per part, whole folders.
            items = _recycle_items(group.root, [p for p in group.files if not too_long_for_the_recycle_bin(p)])
            for start in range(0, len(items), BATCH):
                batch = items[start:start + BATCH]
                send([place for place, _held in batch])
                held = [p for _place, files in batch for p in files]
                left = [p for p in held if os.path.lexists(lp.long_path(p))]           # every file checked afterwards
                if left:
                    raise OSError(T("delete_slot.still_there", "{count} file(s) were still there afterwards",
                                    count=len(left)))
                result.recycled += held
            if group.aside is not None:
                _remove_empty([group.aside])
                result.asides.append(group.aside)
            _remove_empty(group.folders)
            if group.where and group.aside is None:
                result.backups_touched += 1
        except (OSError, cs.CopyError) as exc:
            result.recycled = [p for p in plan.files if not os.path.lexists(lp.long_path(p))]
            result.not_recycled = [p for p in plan.files if os.path.lexists(lp.long_path(p))]
            result.problem = T("delete_slot.stopped", "Windows could not send every file to the Recycle Bin ({error}), "
                               "so the delete stopped in {where}.", error=exc,
                               where=group.where or T("delete_slot.the_save_folder", "the save folder"))
            break
    else:
        if long_left:
            result.not_recycled = [p for p in long_left if os.path.lexists(lp.long_path(p))]
            result.problem = T("delete_slot.too_long_left", "{count} file(s) have a path of 260 characters or more, "
                               "which the Recycle Bin cannot take, so they were left where they are.",
                               count=len(result.not_recycled))
    # The slot menu last -- and whenever the slot's save is gone, so it is never listed with no save.
    options_file = rename.options_path(folder)
    if plan.options_after is not None and not os.path.lexists(lp.long_path(rename.save_path(folder, slot))):
        try:
            if lp.long_path(options_file).read_bytes() == plan.options_before:
                cs._write_atomically(options_file, plan.options_after)
        except (OSError, cs.CopyError) as exc:
            result.notes.append(T("delete_slot.menu_not_updated", "The slot menu could not be updated ({error}); the "
                                  "game rebuilds it when it starts.", error=exc))
    # vf1last.dll's note of the fresh file the deleted family used: its lines go (Codex on #331), so a family started
    # in the slot later never has its own file taken for an earlier family's
    if not os.path.lexists(lp.long_path(rename.save_path(folder, slot))):
        import vf1_last_names
        try:
            vf1_last_names.retarget_note(folder, slot)
        except OSError as exc:
            result.notes.append(T("delete_slot.note_not_updated", "The note of new families' files beside "
                                  "vf1last.dll could not be updated ({error}); a family started in Save {slot} later "
                                  "could find its own Last Names file set aside.", error=exc, slot=slot))
    return result
