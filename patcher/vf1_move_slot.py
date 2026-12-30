"""Move Player Slot: move one save slot's family, with EVERYTHING tied to that slot, into another slot of the same
save folder, and leave the slot it came from empty.

The Virtual Villagers Fun Patcher's Move (its src/vv_move_slot.py, PR #847; the owner, 2026-11-22: "transfer save
files AND BACKUPS AND LOGS AND ALL DATA FILES TIED TO A SAVE SLOT TO A DIFFERENT SLOT (CAN BE EXTRA DIALOGUES IN
COPY PLAYER SLOT)"), built on Copy Player Slot's own idea of a slot (patcher/vf1_copy_slot.py). It is the "Move"
choice of the Copy Player Slot window. The family keeps its name and every file; only the slot changes.

What moves (source S, target T; Copy Player Slot's file list, and here nothing of the slot is left behind)
    * The game's files: "Virtual Families<S>.ldw" and its two older autosave copies "<S+20>.ldw" / "<S+40>.ldw",
      renamed "<T>", "<T+20>", "<T+40>". Their bytes do not change: a save holds no slot number (vf1_copy_slot).
    * The patcher's files in "Virtual Families 1 Patcher Data": "Slot <S>.ini" (as "Slot <T>.ini"), and the
      Children, Revive, Skin Tones, Outfits, Event Mail, Names, Last Names, Item Slots and Time Skip files of S,
      S+20 and S+40 (vf1_copy_slot.DATA_FOLDERS; renumbered). None of them names its slot inside: the Children,
      Revive, Skin Tones, Event Mail and Time Skip files name the save's hash and size, which do not change (so a
      time skip under way goes on in the target); the Outfits and Item Slots files the tray; the Names files only
      the names.
    * Everything in "Virtual Families 1 Patcher\\Save <S>" -- its Family History log, the Family Tree Maker's
      files, the tree's page and pictures, and its Backups folder -- into "Save <T>", a " - Save <S>" in a file's
      name becoming " - Save <T>". Not its "Logs\\Reconciliation" (the read-only reconciliation's report,
      vf1_copy_slot.REGENERATED): once the move is done and verified, Save <S>'s old report is sent to the
      Recycle Bin (vf1_translations.recycle; never deleted for good: a path of 260 characters or more, which the
      Recycle Bin cannot take, stays where it is and is listed), and its folder too when that leaves it empty.
      Save <T>'s is written again the next time a family window shows it.
    * The slot menu "Virtual Families0.ldw": the target gets the family's name and its in-use flag; the source's
      flag is cleared, exactly what the game's own Delete Family does to it (docs/vf1-save-format.md 1.2; its name
      stays, unseen, until the game's next start rebuilds the menu from the saves).
    The whole-folder backups in "Backups" are not moved: each is a snapshot of every slot at once, and restoring
    one puts the whole folder back as it was then (the family in Save <S>).

What changes inside a moved file (the slot number, nowhere else)
    * A Family History file's first line "Family: <name> (Save <S>)" says "(Save <T>)".
    * A Family Tree Maker tree file's "slot", and, in its tree and edits files, the whole path of a picture kept in
      the slot (one pasted on the tree). A picture from anywhere else is named as it was.
    * The newest Family History file (when the slot has a Family History log) gets one record at its end, in the
      log's own layout, as Copy Player Slot writes its "Family Copied" record (the owner, 2026-11-28: Move writes
      a "Family Moved" line with the old and new slot): "[YYYY-MM-DD HH:MM:SS] Family Moved <n>",
      "  Moved from: Save <S>", "  Moved to: Save <T>", "  Family: <name>". A slot with no log gets none: the
      log is the Family History Log patch's, and the move never starts one.

Safety
    * The game must be closed (Copy Player Slot's check).
    * The whole save folder is backed up first ("Backups\\<date> Before Move").
    * The target's files -- its family when it holds one (the player said Yes to replacing it), or what a family
      deleted in the game left -- are MOVED, never deleted, into "Backups\\<date> Replaced Save <T>", keeping their paths (Copy Player Slot's own set-aside).
    * Files are moved with a rename on the same disk, never over another file; a file whose slot number changes is
      then rewritten through a temporary file, keeping its times. The slot menu is written last.
    * What the player was shown is fingerprinted; a file changed since refuses the move.
    * A file the move must rewrite (a log header, a tree file, the slot menu) that is read-only refuses the move
      before anything is moved.
    * Afterwards the moved save is read back, the source is checked empty and every moved file is read back. Any
      failure moves every file back, puts every changed byte back and returns the set-aside files.

Nothing here touches Tk; the GUI runs it on a worker thread, and the tests drive it against throwaway save folders
and a fake process list.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_copy_slot as cs
import vf1_long_paths as lp
import vf1_names
import vf1_rename_family as rename
import vf1_save as save_format
import vf1_save_backup as save_backup
import vf1_save_layout as layout
import vf1_text
import vf1_tree_memory
from vf1_window_text import T, W

TITLE = W("move_slot.title", "Move Player Slot")
BACKUP_LABEL = save_backup.BEFORE_MOVE
REPLACED = cs.REPLACED                   # Backups\<date> Replaced Save <T>
SLOTS = cs.SLOTS
LOGS_ROOT = cs.LOGS_ROOT


class MoveError(cs.CopyError):
    """A move that was refused or failed, with a reason a player can read."""


class GameRunning(MoveError):
    """The game that uses this save folder is running."""


# ---------------------------------------------------------------------------
# Every file of one slot
# ---------------------------------------------------------------------------


def walk(root: Path, links: list[Path] | None = None) -> list[Path]:
    """Every file under ``root`` (absolute), its Backups folder included. A link (a junction or a symbolic link:
    vf1_long_paths.is_link), ``root`` itself too, is never entered or listed; each is added to ``links`` when
    given."""
    out: list[Path] = []
    if lp.is_link(root):
        if links is not None:
            links.append(root)
        return out
    if not lp.long_path(root).is_dir():
        return out

    def visit(folder: Path) -> None:
        for entry in sorted(lp.iterdir(folder), key=lambda item: item.name.casefold()):
            if lp.is_link(entry):
                if links is not None:
                    links.append(entry)
                continue
            if lp.long_path(entry).is_dir():
                visit(entry)
            elif lp.long_path(entry).is_file():
                out.append(entry)

    visit(root)
    return out


def slot_everything(folder: Path, slot: int, links: list[Path] | None = None) -> list[Path]:
    """Every file tied to slot ``slot`` (relative to ``folder``): Copy Player Slot's list (vf1_copy_slot.slot_files)
    and everything in "Virtual Families 1 Patcher\\Save <slot>", its Backups folder too. Never anything in the save
    folder's own Backups, nor anything behind a link (each link met is added to ``links`` when given)."""
    folder = Path(folder)
    out = [p for p in cs.slot_files(folder, slot, links) if not cs.in_a_slot_folder(p)]
    for root in layout.slot_roots(folder, slot):
        if not cs._linked(folder, root.parent.relative_to(folder), links):
            out += [p.relative_to(folder) for p in walk(root, links)]
    return sorted(out, key=lambda p: str(p).casefold())


def slot_of_relative(relative: Path, slot: int) -> bool:
    """Whether a file at ``relative`` in a save folder is slot ``slot``'s by its path alone, by slot_everything's
    rule (a backup's long file kept under a short name in its Long Paths folder, vf1_save_backup.long_places). The
    Virtual Villagers patcher's src/vv_move_slot.py slot_of_relative."""
    relative = layout.key(relative)
    parts = relative.parts
    if not parts:
        return False
    numbers = cs._numbers(slot)
    if len(parts) == 1:                                                 # Virtual Families<n>.ldw
        return parts[0].casefold() in {f"{save_format.SAVE_PREFIX}{n}.ldw".casefold() for n in numbers}
    top = parts[0].casefold()
    if top == LOGS_ROOT.casefold():                                     # Virtual Families 1 Patcher\Save <S>\...
        return len(parts) >= 3 and parts[1].casefold() == f"save {slot}"
    if not layout.is_older_layout(relative):
        return False
    if len(parts) == 2:                                                 # ...Patcher Data\Slot <S>.ini
        return parts[1].casefold() == f"slot {slot}.ini"
    sub = next((s for s in cs.DATA_FOLDERS if s.casefold() == (layout.data_kind(relative) or "").casefold()), None)
    match = cs.data_file_pattern(sub).match(parts[2]) if sub is not None else None
    return match is not None and int(match.group(1)) in numbers


# ---------------------------------------------------------------------------
# Where each file goes
# ---------------------------------------------------------------------------


def moved_relative(relative: Path, source: int, target: int) -> Path:
    """Where the slot's file ``relative`` goes in the target slot, in the layout it is in."""
    return layout.renamed(relative, lambda long: _moved_long(long, source, target))


def _moved_long(relative: Path, source: int, target: int) -> Path:
    parts = relative.parts
    if len(parts) == 1:                                                 # Virtual Families<n>.ldw
        return Path(cs._renumber(parts[0], source, target))
    kind = layout.data_kind(relative)
    if kind is not None and not layout.is_older_layout(relative):      # ...Patcher\Save <S>\Data\<kind>\<file>
        sub = next((s for s in cs.DATA_FOLDERS if s.casefold() == kind.casefold()), None)
        match = cs.data_file_pattern(sub).match(parts[-1]) if sub is not None else None
        own = match is not None and int(match.group(1)) in cs._numbers(source)
        # only the slot's own files are renumbered: a stray one (another save's number) keeps its name
        return layout.kind_folders("", kind, target)[1] / (cs._renumber(parts[-1], source, target) if own else parts[-1])
    if parts[0].casefold() == LOGS_ROOT.casefold():                     # Virtual Families 1 Patcher\Save <S>\...
        inner = [cs._slot_name(p, source, target) for p in parts[2:]]
        return Path(LOGS_ROOT, f"Save {target}", *inner)
    if len(parts) == 2:                                                 # ...Patcher Data\Slot <S>.ini
        return Path(parts[0], re.sub(rf"^Slot {source}(?!\d)", f"Slot {target}", parts[1], flags=re.IGNORECASE))
    return Path(*parts[:-1], cs._renumber(parts[-1], source, target))  # a Children / Outfits / Names file


_HEADER = re.compile(rb"\A(Family: [^\r\n]*)\(Save (\d+)\)(\r?\n|\Z)")


def moved_history(data: bytes, source: int, target: int) -> bytes | None:
    """A Family History file whose first line is "Family: <name> (Save <S>)" with "(Save <T>)"; None: unchanged."""
    match = _HEADER.match(data)
    if not match or int(match.group(2)) != source:
        return None
    return match.group(1) + f"(Save {target})".encode("ascii") + match.group(3) + data[match.end():]


_MOVED = re.compile(r"^\[[^\]]*\] Family Moved (\d+)\r?$", re.MULTILINE)


def history_record(source: int, target: int, name: str, when: datetime, number: int) -> str:
    """The "Family Moved" record, in the Family History log's own layout (Copy Player Slot's "Family Copied")."""
    return (f"[{when.strftime('%Y-%m-%d %H:%M:%S')}] Family Moved {number}\r\n"
            f"  Moved from: Save {source}\r\n  Moved to: Save {target}\r\n  Family: {name or '(no name)'}\r\n\r\n")


def _log_number(relative: Path, source: int) -> int | None:
    """The k of the slot's own "...Patcher\\Save <S>\\Logs\\Family History\\Family History <k>.txt" (never one in
    the slot's Backups folder); None for any other file."""
    number = cs._history_number(relative)
    relative = layout.key(relative)
    parts = [p.casefold() for p in relative.parts]
    if number is None or len(parts) != 5 or parts[0] != LOGS_ROOT.casefold() or parts[1] != f"save {source}":
        return None
    return number


def with_moved_record(moves: list, source: int, target: int, name: str, when: datetime,
                      folder: Path) -> "Move | None":
    """The newest Family History file's move given the "Family Moved" record at its end (numbered on from the
    log's own Family Moved records); None when the slot has no log."""
    logs = []
    for m in moves:
        number = _log_number(m.source.relative_to(folder), source)
        if number is not None:
            logs.append((number, m))
    if not logs:
        return None
    count = 1
    for _number, m in logs:
        text = vf1_text.decode_lines(m.data if m.data is not None else m.original)
        count = max([count] + [int(k) + 1 for k in _MOVED.findall(text)])
    newest = max(logs, key=lambda item: item[0])[1]
    body = newest.data if newest.data is not None else newest.original
    prefix = b"" if not body or body.endswith(b"\n") else b"\r\n"
    newest.data = body + prefix + history_record(source, target, name, when, count).encode("utf-8")
    return newest


def moved_tree(data: bytes, source: int, target: int) -> bytes | None:
    """A Family Tree Maker tree file with its "slot" made the target; None: not one, or not the source's."""
    try:
        tree = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(tree, dict) or tree.get("format") != vf1_tree_memory.FORMAT or tree.get("slot") != source:
        return None
    return json.dumps({**tree, "slot": target}, indent=1).encode("utf-8")


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------


@dataclass
class Move:
    source: Path                   # the file now (absolute)
    target: Path                   # where it goes (absolute)
    original: bytes                # its bytes now
    data: bytes | None = None      # its new bytes; None: as they are


@dataclass
class Plan:
    folder: Path
    source: int
    target: int
    name: str                                   # the family (its whole name)
    stored: str                                 # as the save and the slot menu keep it
    options_before: bytes
    options_after: bytes
    moves: list[Move] = field(default_factory=list)
    removals: list[Path] = field(default_factory=list)          # the target's files (relative), set aside
    overwritten: str | None = None                              # the family replaced ("" unreadable; None none)
    fingerprints: tuple = ()
    moved_record: Path | None = None                            # the log file given the Family Moved record
    left_out: list[Path] = field(default_factory=list)          # not moved (relative): the reconciliation report,
                                                                # sent to the Recycle Bin after the move
    links: list[Path] = field(default_factory=list)             # links met: never entered, moved or moved through

    def signature(self) -> tuple:
        """What the player was shown: every move and every file set aside, and what each of them and the slot
        menu WERE (a path-only list would miss a file changed in place while the question was open)."""
        return (tuple(sorted((str(m.source).casefold(), str(m.target).casefold()) for m in self.moves)),
                tuple(sorted(str(p).casefold() for p in self.removals)),
                self.fingerprints)

    def preview(self) -> list[str]:
        """Every change, one line each: "<from>  ->  <to>"."""
        rel = lambda p: str(Path(p).relative_to(self.folder))            # noqa: E731
        lines = []
        for m in self.moves:
            if self.moved_record is not None and m.target == self.moved_record:
                lines.append(T("move_slot.preview_record",
                               "{source}  ->  {target} (slot updated inside, and a Family Moved record added at its "
                               "end)",
                               source=rel(m.source), target=rel(m.target)))
            elif m.data is not None:
                lines.append(T("move_slot.preview_updated", "{source}  ->  {target} (slot updated inside)",
                               source=rel(m.source), target=rel(m.target)))
            else:
                lines.append(T("move_slot.preview_moved", "{source}  ->  {target}", source=rel(m.source),
                               target=rel(m.target)))
        for relative in self.left_out:
            lines.append(T("move_slot.preview_recycled", "{file}  ->  the Recycle Bin (the old reconciliation report; "
                           "Save {target}'s is written again)", file=relative, target=self.target))
        lines.append(T("move_slot.preview_menu", "{file} (the slot menu: Save {target} gets {name}, Save {source} is "
                       "empty)", file=rename.options_path(self.folder).name, target=self.target, name=self.name,
                       source=self.source))
        return lines


def _fingerprint(path: Path, data: bytes | None = None) -> tuple:
    try:
        info = lp.long_path(path).stat()
    except OSError:
        return (str(path).casefold(), None)
    digest = hashlib.sha256(data).hexdigest() if data is not None else ""
    return (str(path).casefold(), info.st_size, info.st_mtime_ns, digest)


def _read_only(path: Path) -> bool:
    """``path`` is marked read-only (Windows' Read-only box), so it can be renamed but not rewritten."""
    try:
        return not os.access(lp.long_path(path), os.W_OK)      # past MAX_PATH too, where Windows' answer is "no"
    except OSError:
        return False


def _refuse_read_only(plan: Plan, options_file: Path) -> None:
    """Every file the move must rewrite (a log header, a tree file, the slot menu) can be written, checked before
    anything moves: a read-only one would stop the move half way (the end-to-end check, 2026-11-26)."""
    rewrite = [m.source for m in plan.moves if m.data is not None] + [options_file]
    locked = [p for p in rewrite if _read_only(p)]
    if locked:
        shown = "; ".join(str(p.relative_to(plan.folder)) for p in locked[:8])
        more = T("move_slot.and_more", " and {count} more", count=len(locked) - 8) if len(locked) > 8 else ""
        raise MoveError(T("move_slot.read_only", "These files are read-only, and the move must write the slot number "
                          "inside them: {files}. Clear Read-only in each file's Properties (right-click it in File "
                          "Explorer) and try again. Nothing was moved.", files=shown + more))


def _refuse_if_running(folder: Path, processes) -> None:
    try:
        exe, running = cs.running_exe(folder, processes)
    except cs.CopyError as exc:
        raise MoveError(str(exc)) from exc
    if running:
        raise GameRunning(T(
            "move_slot.running",
            "{exe} is running. Close the game first (quit it normally from its menu): it saves by itself "
            "every 10 minutes and when it quits, which would write over the moved family's place in the slot menu. "
            "Nothing was changed.", exe=exe))


def plan_move(folder: Path, source: int, target: int, when: datetime | None = None) -> Plan:
    """Everything the move would do, worked out and checked before anything is written. Raises MoveError (nothing
    changed) on a refusal. ``when`` dates the Family Moved record (now when not given)."""
    folder = Path(folder)
    when = when or datetime.now()
    if source not in SLOTS or target not in SLOTS:
        raise MoveError(T("move_slot.only_slots", "There are only save slots 1 to 5."))
    if source == target:
        raise MoveError(T("move_slot.another_slot", "Choose another slot to move to."))
    save = rename.save_path(folder, source)
    try:
        data = lp.long_path(save).read_bytes()
    except FileNotFoundError as exc:
        raise MoveError(T("move_slot.no_family_in", "Save {slot} has no family ({file} is missing).", slot=source,
                          file=save.name)) from exc
    except OSError as exc:
        raise MoveError(T("move_slot.could_not_read", "Could not read {file}: {error}", file=save.name,
                          error=exc)) from exc
    stored = rename.save_name(data)
    if stored is None:
        raise MoveError(T("move_slot.not_a_save", "{file} is not a Virtual Families save this tool can read.",
                          file=save.name))
    book = vf1_names.Book(folder)
    name = book.full(source, stored)
    destination = rename.save_path(folder, target)
    if os.path.lexists(lp.long_path(destination)) and not lp.long_path(destination).is_file():
        raise MoveError(T("move_slot.not_a_file", "{file} is not a file, so nothing can be moved into Save {slot}.",
                          file=destination.name, slot=target))
    overwritten = None
    if lp.long_path(destination).is_file():
        try:
            old = rename.save_name(lp.long_path(destination).read_bytes())
        except OSError as exc:
            raise MoveError(T("move_slot.could_not_read", "Could not read {file}: {error}", file=destination.name,
                              error=exc)) from exc
        overwritten = book.full(target, old) if old is not None else ""
    options_file = rename.options_path(folder)
    try:
        options = lp.long_path(options_file).read_bytes()
    except OSError as exc:
        raise MoveError(T("move_slot.menu_could_not_read", "Could not read the slot menu {file}: {error}",
                          file=options_file.name, error=exc)) from exc
    menu_at = rename._menu_name_offset(options, target)
    used_to, used_from = cs._used_offset(options, target), cs._used_offset(options, source)
    if menu_at is None or used_to is None or used_from is None or rename.menu_name(options, target) is None:
        raise MoveError(T("move_slot.menu_not_readable", "The slot menu file {file} is not one this tool can read.",
                          file=options_file.name))
    after = bytearray(rename._with_name(options, menu_at, rename.OPTIONS_NAME_STRIDE, stored))
    after[used_to], after[used_from] = 1, 0

    plan = Plan(folder, source, target, name, stored, options, bytes(after), overwritten=overwritten)
    try:
        everything = slot_everything(folder, source, plan.links)
        plan.removals = cs.leftovers(folder, target, plan.links)
    except OSError as exc:
        raise MoveError(T("move_slot.could_not_list", "Could not list the save folder: {error}", error=exc)) from exc
    root_s = cs.slot_root(folder, source).relative_to(folder)
    for relative in everything:
        long = layout.key(relative)
        if long.parts[:len(root_s.parts)] == root_s.parts and cs.regenerated(Path(*long.parts[len(root_s.parts):])):
            plan.left_out.append(relative)                  # the reconciliation report: never moved, recycled
            continue
        path = folder / relative
        try:
            raw = lp.long_path(path).read_bytes()
        except OSError as exc:
            raise MoveError(T("move_slot.could_not_read", "Could not read {file}: {error}", file=relative,
                              error=exc)) from exc
        move = Move(path, folder / moved_relative(relative, source, target), raw)
        if cs._history_number(relative) is not None:
            move.data = moved_history(raw, source, target)
        elif relative.suffix.lower() == ".tree" and long.parts[0].casefold() == LOGS_ROOT.casefold():
            move.data = moved_tree(raw, source, target)
        plan.moves.append(move)
    places = {}
    for m in plan.moves:                                    # a picture may be named by its longer place too
        for place in (m.source, folder / layout.key(m.source.relative_to(folder))):
            places[cs.place_key(place)] = str(m.target)
    for m in plan.moves:
        if cs.is_tree_data(m.source.relative_to(folder)):
            m.data = cs.relocated_pictures(m.data if m.data is not None else m.original, places) or m.data
    newest_log = with_moved_record(plan.moves, source, target, name, when, folder)
    plan.moved_record = newest_log.target if newest_log is not None else None
    # Nothing set aside, nor moved into, through a link (a "Save <T>" that is a link is set aside whole, as the link).
    cs.refuse_links_in_the_way(folder, plan.removals, error=MoveError)
    cs.refuse_links_in_the_way(folder, [m.target.relative_to(folder) for m in plan.moves], plan.removals,
                               error=MoveError)

    # Every place a file goes must be free once the target's files are set aside.
    removing = {str(folder / p).casefold() for p in plan.removals}
    roots_t = [root for root in (str(r).casefold() for r in layout.slot_roots(folder, target)) if root in removing]

    def set_aside(place: Path) -> bool:
        key = str(place).casefold()
        return key in removing or any(key.startswith(root + os.sep) for root in roots_t)

    taken = [m.target for m in plan.moves if os.path.lexists(lp.long_path(m.target)) and not set_aside(m.target)]
    if taken:
        shown = "; ".join(str(p.relative_to(folder)) for p in taken[:8])
        more = T("move_slot.and_more", " and {count} more", count=len(taken) - 8) if len(taken) > 8 else ""
        raise MoveError(T("move_slot.taken", "These files the move would make are already there and are not Save "
                          "{slot}'s: {files}. Nothing is ever written over, so nothing was moved.", slot=target,
                          files=shown + more))
    places = [str(m.target).casefold() for m in plan.moves]
    if len(places) != len(set(places)):
        raise MoveError(T("move_slot.same_place", "Two of the slot's files would go to the same place, so nothing was "
                          "moved."))
    _refuse_read_only(plan, options_file)
    removed_files = []
    for relative in plan.removals:
        place = folder / relative
        removed_files += walk(place) if lp.long_path(place).is_dir() else [place]
    plan.fingerprints = tuple(sorted(
        [_fingerprint(m.source, m.original) for m in plan.moves]
        + [_fingerprint(p) for p in removed_files]
        + [_fingerprint(options_file, options)],
        key=lambda f: f[0]))
    return plan


# ---------------------------------------------------------------------------
# The move
# ---------------------------------------------------------------------------


@dataclass
class MoveResult:
    folder: Path
    source: int
    target: int
    name: str
    backup: save_backup.BackupResult
    moved: list[tuple[Path, Path]] = field(default_factory=list)
    updated: list[Path] = field(default_factory=list)            # moved files whose content names the target now
    removed: list[Path] = field(default_factory=list)            # the target's files, set aside (relative)
    set_aside: Path | None = None
    overwritten: str | None = None
    left_out: list[Path] = field(default_factory=list)           # not moved (relative): the reconciliation report
    recycled: list[Path] = field(default_factory=list)           # of left_out: sent to the Recycle Bin (absolute)
    not_recycled: list[Path] = field(default_factory=list)       # of left_out: still in Save <S> (absolute)
    recycle_problem: str | None = None                           # why not_recycled are still there
    links: list[Path] = field(default_factory=list)              # links met (the backup's too): skipped, never followed


@dataclass
class _Done:
    made: list[Path] = field(default_factory=list)               # folders the move made
    aside_made: list[Path] = field(default_factory=list)         # folders made in the set-aside folder
    aside: list[tuple[Path, Path]] = field(default_factory=list)  # (relative, where it was set aside)
    moved: list = field(default_factory=list)                    # [Move, rewritten?]
    removed_dirs: list[Path] = field(default_factory=list)       # the source's folders left empty, removed
    options: bool = False
    notes: list = field(default_factory=list)                    # vf1last's notes changed, as they were


def _rewrite(path: Path, data: bytes, times: tuple[int, int]) -> None:
    """``path``'s content replaced through a temporary file beside it (read back), its times kept."""
    cs._write_atomically(path, data)
    os.utime(lp.long_path(path), ns=times)


def _move_one(move: Move, done: _Done, fail: bool = False) -> None:
    info = lp.long_path(move.source).stat()
    times = (info.st_atime_ns, info.st_mtime_ns)
    cs._make_folders(move.target, done.made)
    os.rename(lp.long_path(move.source), lp.long_path(move.target))            # never over anything: FileExistsError on Windows
    done.moved.append([move, False])
    if fail:
        raise MoveError("stopped for the test")
    if move.data is not None:
        done.moved[-1][1] = True
        _rewrite(move.target, move.data, times)
    if lp.long_path(move.target).read_bytes() != (move.data if move.data is not None else move.original):
        raise MoveError(T("move_slot.not_read_back", "{file} did not read back after the move.",
                          file=move.target.name))


def _remove_empty_folders(plan: Plan, done: _Done) -> None:
    """The source's own "Save <S>" folders, emptied by the move, removed (deepest first)."""
    folders = [dirpath for root in layout.slot_roots(plan.folder, plan.source)
               if lp.long_path(root).is_dir() and not lp.is_link(root)
               for dirpath, _dirs, _files in lp.walk(root)]       # never into a link
    for sub in sorted(folders, key=lambda p: -len(p.parts)):
        try:
            if not any(lp.iterdir(sub)):
                lp.long_path(sub).rmdir()
                done.removed_dirs.append(sub)
        except OSError:
            pass


def _roll_back(plan: Plan, done: _Done) -> list[str]:
    problems: list[str] = []
    options_file = rename.options_path(plan.folder)
    if done.options:
        try:
            if lp.long_path(options_file).read_bytes() != plan.options_before:
                cs._write_atomically(options_file, plan.options_before)
        except (OSError, cs.CopyError) as exc:
            problems.append(f"{options_file.name}: {exc}")
    for folder in reversed(done.removed_dirs):
        try:
            lp.long_path(folder).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            problems.append(f"{folder}: {exc}")
    for move, rewritten in reversed(done.moved):
        # A file whose rewrite failed (read-only) still holds its original bytes: it is only renamed back. A rewrite
        # that cannot be undone never stops the rename, so the file is always back in its own place.
        try:
            if rewritten and lp.long_path(move.target).read_bytes() != move.original:
                info = lp.long_path(move.target).stat()
                _rewrite(move.target, move.original, (info.st_atime_ns, info.st_mtime_ns))
        except (OSError, cs.CopyError) as exc:
            problems.append(T("move_slot.problem_now", "{file} (now {place}): {error}", file=move.source.name,
                              place=move.target, error=exc))
        try:
            lp.long_path(move.source.parent).mkdir(parents=True, exist_ok=True)
            os.rename(lp.long_path(move.target), lp.long_path(move.source))
        except OSError as exc:
            problems.append(T("move_slot.problem_now", "{file} (now {place}): {error}", file=move.source.name,
                              place=move.target, error=exc))
    cs._remove_folders(done.made)                  # a new "Save <T>" first, so the old one can move back
    for relative, aside in reversed(done.aside):
        place = plan.folder / relative
        try:
            if lp.long_path(place).is_dir() and not lp.is_link(place) and not any(lp.iterdir(place)):
                lp.long_path(place).rmdir()                      # an empty folder left in its way never blocks it (WinError 183)
            os.rename(lp.long_path(aside), lp.long_path(place))
        except OSError as exc:
            problems.append(T("move_slot.not_moved_back", "{file} (it is in {place}): {error}", file=relative,
                              place=aside, error=exc))
    cs._remove_folders(done.aside_made)
    return problems


def verify(plan: Plan) -> None:
    """The source left empty, the moved save the family that was moved, every file read back, and the slot menu
    read back."""
    folder = plan.folder
    if os.path.lexists(lp.long_path(rename.save_path(folder, plan.source))):
        raise MoveError(T("move_slot.still_a_save", "Save {slot} still has a save after the move.", slot=plan.source))
    moved = rename.save_path(folder, plan.target)
    data = lp.long_path(moved).read_bytes()
    original = next(m.original for m in plan.moves if m.target == moved)
    if data != original:
        raise MoveError(T("move_slot.not_the_family", "The moved save is not the family that was moved."))
    save_format.parse_save(data)
    if vf1_names.Book(folder).full(plan.target, rename.save_name(data) or "") != plan.name:
        raise MoveError(T("move_slot.not_the_name", "The moved save does not read back with the name {name}.",
                          name=plan.name))
    for m in plan.moves:
        if os.path.lexists(lp.long_path(m.source)):
            raise MoveError(T("move_slot.still_there", "{file} is still in Save {slot}.", file=m.source.name,
                              slot=plan.source))
        if lp.long_path(m.target).read_bytes() != (m.data if m.data is not None else m.original):
            raise MoveError(T("move_slot.not_read_back", "{file} did not read back after the move.",
                              file=m.target.name))
    menu = lp.long_path(rename.options_path(folder)).read_bytes()
    if menu != plan.options_after or cs.slot_used(menu, plan.target) is not True \
            or cs.slot_used(menu, plan.source) is not False:
        raise MoveError(T("move_slot.menu_not_read_back", "The slot menu does not read back as written."))


def move_slot(
    folder: Path,
    source: int,
    target: int,
    processes: save_backup.ProcessController | None = None,
    now: datetime | None = None,
    expected: tuple | None = None,
    _fail_after: int | None = None,
    recycle=None,
) -> MoveResult:
    """Move the family in ``source`` and everything tied to that slot into ``target``.

    Refused (MoveError, nothing changed) when the game is running, the source cannot be read, or a place a file
    would go is taken by something that is not the target's. Otherwise the folder is backed up first, the target's
    files are set aside, and every file is moved; on any failure everything is put back. ``expected`` is the plan
    the player was shown (Plan.signature): a different plan now refuses the move. ``_fail_after`` (tests only) makes
    the move fail after that many files. ``recycle`` replaces the Recycle Bin call in tests (a list of paths; raises
    OSError when they cannot all go)."""
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    _refuse_if_running(folder, controller)
    plan = plan_move(folder, source, target, when)
    if expected is not None and plan.signature() != expected:
        raise MoveError(T("move_slot.changed_after_confirm", "The files of Save {source} or Save {target} changed "
                          "after you confirmed, so nothing was moved. Try again to see the list as it is now.",
                          source=source, target=target))
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise MoveError(T("move_slot.backup_failed", "The backup before moving failed, so nothing was moved. {error}",
                          error=exc)) from exc
    _refuse_if_running(folder, controller)        # the backup took a moment
    done = _Done()
    aside = None
    try:
        if plan.removals:
            aside = cs.set_aside_folder(folder, when, target)
            if lp.long_path(aside).exists():
                raise MoveError(T("move_slot.already_there", "{name} is already there; try again in a moment.",
                                  name=aside.name))
            for relative in plan.removals:
                place = aside / relative
                cs._make_folders(place, done.aside_made)
                os.rename(lp.long_path(folder / relative), lp.long_path(place))
                done.aside.append((relative, place))
        for count, move in enumerate(plan.moves):
            _move_one(move, done, fail=_fail_after is not None and count >= _fail_after)
        _refuse_if_running(folder, controller)
        options_file = rename.options_path(folder)
        if lp.long_path(options_file).read_bytes() != plan.options_before:
            raise MoveError(T("move_slot.changed_meanwhile", "{file} changed while the slot was being moved.",
                              file=options_file.name))
        done.options = True
        cs._write_atomically(options_file, plan.options_after)
        for marker in cs.kind_markers(folder, source, target):     # an empty Save <S>\Data\<kind> says where its
            cs._make_folders(marker / "-", done.made)              # file starts: Save <T>'s says the same
        _remove_empty_folders(plan, done)
        # vf1last.dll's note: the target's old lines go, the moved family's follow it (Codex on #331)
        import vf1_last_names
        done.notes = vf1_last_names.retarget_note(folder, target, source, keep_source=False)
        verify(plan)
    except Exception as exc:  # noqa: BLE001 -- every failure is rolled back
        import vf1_last_names
        problems = vf1_last_names.restore_notes(done.notes) + _roll_back(plan, done)
        if problems:
            raise MoveError(T(
                "move_slot.failed_not_put_back",
                "The move failed ({error}) and these could not be put back: {files}. Your backup is in {backup}.",
                error=exc, files="; ".join(problems), backup=backup.backup_folder)) from exc
        raise MoveError(T(
            "move_slot.failed_put_back",
            "The move failed ({error}); every file was put back and Save {source} and Save {target} are as they "
            "were. A backup is in {backup}.", error=exc, source=source, target=target,
            backup=backup.backup_folder)) from exc
    recycled, not_recycled, problem = _recycle_old_report(plan, recycle or _shell)
    return MoveResult(folder, source, target, plan.name, backup,
                      [(m.source, m.target) for m in plan.moves], [m.target for m in plan.moves if m.data is not None],
                      list(plan.removals), aside, plan.overwritten, list(plan.left_out), recycled, not_recycled,
                      problem, cs._merged_links(plan.links, backup.links))


def _shell(paths: list[Path]) -> None:
    import vf1_translations
    vf1_translations.recycle(paths)


def too_long_for_the_recycle_bin(path: Path) -> bool:
    """Windows' shell takes no path of 260 characters or more (vf1_delete_slot's own rule): such a file stays."""
    return lp.too_long(path)


def _recycle_old_report(plan: Plan, send) -> tuple[list[Path], list[Path], str | None]:
    """Save <S>'s old reconciliation report (plan.left_out), sent to the Recycle Bin once the move is done: never
    deleted for good. A path the Recycle Bin cannot take (260 characters or more) stays, as Delete Player Slot
    leaves one; so does everything when Windows refuses. Then the folders it leaves empty go. (recycled, still
    there, why)."""
    files = [plan.folder / r for r in plan.left_out if os.path.lexists(lp.long_path(plan.folder / r))]
    sendable = [p for p in files if not too_long_for_the_recycle_bin(p)]
    problem = None
    if len(sendable) < len(files):
        problem = T("move_slot.report_too_long", "a path of 260 characters or more, which the Recycle Bin cannot "
                    "take")
    if sendable:
        try:
            send(sendable)
        except OSError as exc:
            problem = lp.shown_path(exc)
    recycled = [p for p in files if not os.path.lexists(lp.long_path(p))]
    left = [p for p in files if os.path.lexists(lp.long_path(p))]
    if left and problem is None:
        problem = T("move_slot.report_still_there", "still there afterwards")
    _remove_empty_folders(plan, _Done())
    return recycled, left, problem
