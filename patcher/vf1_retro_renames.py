"""Repair Saves & Logs: "Renamed" records for family members renamed with none written, recovered from the save's
older copies and its backups (the Virtual Villagers patcher's src/vv_log_retro_records.py plan_renames).

The owner (2026-12-06): "everything is important and must be logged for everything in all vv and vf games" and
"retroactively fill old logs when you can too". A rename made before anything wrote a record of it (the Last Names
window and Repair Saves & Logs' last names before 2026-12-06) is in no log, but the game's own older copies of the save
("Virtual Families<N+20>.ldw", "<N+40>") and the patcher's Backups ("Backups\\Backup ...", each with its own three)
still hold the person under the name they had then.

What proves a rename (never a guess): a family member of an older copy of this family's save, and one of the save
now, with the same sex, head, body, voice and parents' looks (the identity the Revive backfill reads as exact:
vf1_revive_backfill), no younger now than then, under two different whole names (vf1_names), when
    * nobody else in that copy, and nobody else in the save now, has that identity (two who could be them: skipped);
    * the old name is nobody's in the save now and the new name nobody's in that copy;
    * the copy and the save share at least one family member under the same name (the same family: a copy of a family
      before Start Over, or of another family, shares nobody);
    * the copy was saved before the save now (a copy saved later is another branch: a backup put back);
    * neither name is a short form whose whole name is not known;
    * no dated record written after the newer copy names anyone by the old name (that is someone else's name then).
Each family member's names in every copy that proves who they are (the same name, or a rename as above), oldest copy
first, give each change of name once: one "Renamed" record per change, in Virtual Families 2's layout (its Details box
rename: Old name, New name, Age, Sex, Head, Body, Generation), headed "[backfilled, no date]", the age "(unknown)" and
a Note saying it was recorded afterwards and from which two copies. A change already in the log is never added again:
a "Renamed" record, a "Last names given" record's "Old name", or a "Repaired" record's "Changed: <old> -> <new>" line
(Repair Saves & Logs' last names) naming the same old and new name.

NEVER: a save, copy or backup is only read; the record is appended to the end of the slot's newest Family History file
through Repair Saves & Logs' own writer (the folder backed up first; undone if anything fails); a log is never started;
running it again adds nothing (the records it added are the ones it looks for).
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import vf1_family_history as family_history
import vf1_long_paths as lp
import vf1_names
import vf1_save as save_format
import vf1_save_backup as save_backup
import vf1_text
from vf1_window_text import T

RENAMED_ID = "logged_renames"
RENAMED_LABEL = "Renamed records for family members renamed between two saves with none written"
RENAMED = "Renamed"
BACKFILLED = "backfilled, no date"
SAME = "the same sex, head, body, voice and parents' looks"


@dataclass
class Copy:
    """One save of this family: the save now, one of its older copies, or one in a backup."""
    path: Path
    label: str                      # where it is, as the record names it
    when: datetime                  # when it was saved (the save's own clock, the computer's time)
    order: int                      # live folder first, then the backups by name (ties of `when`)
    save: object
    data: bytes
    root: Path | None = None        # the folder it belongs to, whose Names files give its whole names: the save
                                    # folder, or the backup (its save may be in the backup's Long Paths folder)
    stored: dict | None = None      # a backup's long files' places (vf1_save_backup.long_places); None: no backup


@dataclass(frozen=True)
class Seen:
    """One family member in one copy."""
    name: str                       # the whole name ("" when a short form's whole name is not known)
    sex: int
    head: int
    body: int
    identity: tuple
    age_units: int
    copy: int                       # index of the Copy

    @property
    def years(self) -> int:
        return self.age_units // save_format.AGE_UNITS_PER_YEAR


@dataclass
class Change:
    """One change of name the copies prove: `before` in the newest copy that has the old name, `after` in the oldest
    copy that has the new one; `now`: who they are in the save now (`after` itself for the latest change; for an
    earlier one of successive names, Ann then Beth then Clara, Clara: whom a give-back renames, Codex on #307)."""
    before: Seen
    after: Seen
    now: Seen | None = None


def identity(v) -> tuple:
    """Who a family member is, whatever they are called: sex, head, body, voice and their parents' looks."""
    return (v.sex, v.head, v.body, v.voice, v.parent1_head, v.parent1_body, v.parent2_head, v.parent2_body)


def _saved_at(save) -> datetime:
    return save.header.real_time(save.time.saved_at).astimezone().replace(tzinfo=None)


def _read(path: Path, label: str, order: int, root: Path, stored: dict | None = None) -> Copy | None:
    try:
        data = lp.long_path(path).read_bytes()
        save = save_format.parse_save(data)
    except (OSError, save_format.SaveFormatError, struct.error, ValueError, IndexError):
        return None
    return Copy(path, label, _saved_at(save), order, save, data, root, stored)


def _backups(folder: Path) -> list[Path]:
    backups = Path(folder) / "Backups"
    try:
        # never a link (a junction or a symbolic link): nothing in the place it names is read
        return (sorted(b for b in lp.iterdir(backups) if lp.long_path(b).is_dir() and not lp.is_link(b))
                if lp.long_path(backups).is_dir() and not lp.is_link(backups) else [])
    except OSError:
        return []


def copies(folder: Path, slot: int, backups: bool = True) -> tuple[Copy | None, list[Copy]]:
    """The save now and every older copy of it (the live folder's two, then each backup's three), each file once
    (a copy with the same bytes as one before it is left out), only those saved before the save now.
    `backups`: False leaves the patcher's Backups out (the read-only reconciliation reads only the save and
    the logs, as the Virtual Villagers patcher's does)."""
    folder = Path(folder)
    prefix = save_format.SAVE_PREFIX
    now = _read(folder / f"{prefix}{slot}.ldw", f"{prefix}{slot}.ldw", 0, folder)
    if now is None:
        return None, []
    found: list[Copy] = []
    seen = {now.data}
    order = 1
    places = [(folder, "", (slot + 20, slot + 40))]
    if backups:
        places += [(b, f"Backups\\{b.name}\\", (slot, slot + 20, slot + 40)) for b in _backups(folder)]
    for where, label, numbers in places:
        # A backup's long save is kept under a short name in its Long Paths folder (vf1_save_backup.long_places).
        try:
            stored = save_backup.long_places(where) if label else {}
        except OSError:
            stored = {}
        for number in numbers:
            name = f"{prefix}{number}.ldw"
            c = _read(stored.get(Path(name), where / name), f"{label}{name}", order, where,
                      stored if label else None)
            order += 1
            if c is None or c.data in seen:
                continue
            seen.add(c.data)
            if c.when < now.when:
                found.append(c)
    return now, found


def people(copy: Copy, index: int, book: vf1_names.Book, slot: int) -> list[Seen]:
    """The family members a copy holds (present: at home, left home, or dead and not yet taken away)."""
    out = []
    for v in copy.save.villagers:
        if not v.present or not v.name:
            continue
        whole = book.full(slot, v.name)
        if whole.endswith(vf1_names.MARK):
            whole = ""                          # a short form with no whole name: never compared
        out.append(Seen(whole, v.sex, v.head, v.body, identity(v), v.age_units, index))
    return out


def _unique(items: list[tuple[int, Seen]], key) -> dict:
    """key -> (position, person) for each key exactly one of `items` has."""
    groups: dict = {}
    for i, s in items:
        groups.setdefault(key(s), []).append((i, s))
    return {k: v[0] for k, v in groups.items() if len(v) == 1}


def match(old: list[Seen], new: list[Seen]) -> dict[int, Seen]:
    """For each family member of `new` (by position), who they are in `old`: under the same name (the same identity,
    else the only one of that name and sex, no younger now), or renamed as the module says. Nobody when the two share
    no one by name (not the same family)."""
    out: dict[int, Seen] = {}
    used: set[int] = set()
    for key in (lambda s: (s.name, s.identity), lambda s: (s.name, s.sex)):
        before = _unique([(i, s) for i, s in enumerate(old) if i not in used and s.name], key)
        after = _unique([(i, t) for i, t in enumerate(new) if i not in out and t.name], key)
        for k, (i, t) in after.items():
            if k in before and before[k][1].age_units <= t.age_units:
                out[i] = before[k][1]
                used.add(before[k][0])
    if not out:
        return {}
    names_old = {s.name for s in old}
    names_new = {t.name for t in new}
    for i, t in enumerate(new):
        if i in out:
            continue
        olds = [(j, s) for j, s in enumerate(old) if s.identity == t.identity]
        if len(olds) != 1 or sum(1 for u in new if u.identity == t.identity) != 1 or olds[0][0] in used:
            continue                            # two who could be them, or already someone else: never a guess
        s = olds[0][1]
        if (not s.name or not t.name or s.name == t.name or s.name in names_new or t.name in names_old
                or s.age_units > t.age_units):
            continue
        out[i] = s
    return out


_CHANGED = re.compile(r"^ +Changed: (.+?) -> (.+?)(?: \([^()]*\))?\r?$", re.MULTILINE)


def given(lines) -> set[tuple[str, str]]:
    """(old, new) of each "<old> -> <new> (why)" line: Repair Saves & Logs' last names (vf1_tree_last_names), as its
    "Repaired" record's "Changed:" lines say them."""
    return {(m.group(1).strip(), m.group(2).strip()) for line in lines
            if (m := _CHANGED.match(f"    Changed: {line}"))}


def logged(entries: list, texts: list[str]) -> set[tuple[str, str]]:
    """(old name, new name) of every rename the log already holds: its Renamed records, the "Old name" of a Last names
    given record, and each "Changed: <old> -> <new>" line of a Repaired record (`texts`: the log's files)."""
    out: set[tuple[str, str]] = set()
    for e in entries:
        if e.kind == RENAMED:
            out.add((e.get("Old name", ""), e.get("New name", "")))
        elif e.kind == "Last names given":
            for _label, value, sub in e.fields:
                if "Old name" in sub:
                    out.add((sub["Old name"], value))
    for text in texts:
        out |= {(m.group(1).strip(), m.group(2).strip()) for m in _CHANGED.finditer(text)}
    return out


def written(done: set[tuple[str, str]]):
    """written(old, new): a record already says `old` became `new`, or a name `new` later became (a record renamed
    afterwards to the newest name says the old one became that)."""
    def written(old: str, new: str) -> bool:
        later, todo = {new}, [new]
        while todo:
            name = todo.pop()
            for a, b in done:
                if a == name and b not in later:
                    later.add(b)
                    todo.append(b)
        return any((old, name) in done for name in later)
    return written


def _named_after(entries: list):
    """named_after(name, moment): a dated record after `moment` names someone `name` (once the rename is proven, an
    old name in a later record is someone else's: the rename is left as it is)."""
    dated = []
    for e in entries:
        try:
            when = datetime.strptime(e.when, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        values = set()
        for _label, value, sub in e.fields:
            values.add(value)
            values.update(sub.values())
        dated.append((when, values))
    return lambda name, moment: any(when > moment and name in values for when, values in dated)


def find(folder: Path, slot: int, entries: list,
         also_logged=frozenset(), backups: bool = True) -> tuple[list[Change], list[Copy]]:
    """Every change of name the copies prove that the log does not hold yet (reads only), oldest first, and the copies
    (the save now last). `also_logged`: (old, new) renames to take as written (Repair Saves & Logs' own last names,
    whose record follows the repairs). `backups`: False leaves the patcher's Backups out (see `copies`)."""
    now, older = copies(folder, slot, backups)
    if now is None or not older:
        return [], []
    all_copies = older + [now]
    index_now = len(all_copies) - 1
    books = {Path(folder): vf1_names.Book(Path(folder))}
    seen_by_copy = []
    for k, c in enumerate(all_copies):
        where = c.root
        if where not in books:
            books[where] = vf1_names.Book(where, c.stored, Path(folder))
        book = books[where]
        seen_by_copy.append(people(c, k, book, slot))
    current = seen_by_copy[index_now]
    timelines: dict[int, list[Seen]] = {i: [t] for i, t in enumerate(current)}
    for k in range(index_now):
        for i, s in match(seen_by_copy[k], current).items():
            timelines[i].append(s)
    texts = [vf1_text.decode_lines(lp.long_path(p).read_bytes()) for p in family_history.files(Path(folder), slot)]
    done = logged(entries, texts) | set(also_logged)
    is_written = written(done)
    named_after = _named_after(entries)
    out: list[Change] = []
    for i, line in timelines.items():
        line.sort(key=lambda s: (all_copies[s.copy].when, all_copies[s.copy].order))
        for a, b in zip(line, line[1:]):        # a: the newest copy with the old name; b: the oldest with the new
            if a.name == b.name:
                continue
            if is_written(a.name, b.name) or named_after(a.name, all_copies[b.copy].when):
                continue
            done.add((a.name, b.name))
            out.append(Change(a, b, current[i]))
    out.sort(key=lambda c: (all_copies[c.after.copy].when, all_copies[c.after.copy].order, c.after.name))
    return out, all_copies


def _when(c: Copy) -> str:
    return f"{c.when:%Y-%m-%d %H:%M:%S}"


def record_lines(change: Change, all_copies: list[Copy]) -> list[str]:
    """The record's lines (after its heading), as Virtual Families 2's "Renamed" record, recorded afterwards."""
    s, t = change.before, change.after
    a, b = all_copies[s.copy], all_copies[t.copy]
    lines = [f"  Old name: {s.name}", f"  New name: {t.name}", "  Age: (unknown)",
             f"  Sex: {'Female' if t.sex == 1 else 'Male'}", f"  Head: {t.head}", f"  Body: {t.body}"]
    if a.save.generation == b.save.generation and b.save.generation:
        lines.append(f"  Generation: {b.save.generation}")
    lines.append(f"  Note: Recorded afterwards ({s.name} in {a.label}, saved {_when(a)}, aged {s.years}; {t.name} in "
                 f"{b.label}, saved {_when(b)}, aged {t.years}: {SAME}; when the name changed is not known, so the "
                 "age is unknown)")
    return lines


def describe(change: Change, all_copies: list[Copy], tr=T) -> str:
    """One rename, as Repair Saves & Logs lists it (and its "Repaired" record writes it: ``tr`` E)."""
    s, t = change.before, change.after
    sex = tr("retro_renames.female", "Female") if t.sex == 1 else tr("retro_renames.male", "Male")
    return tr("retro_renames.describe", "{old} -> {new} ({sex}, head {head}, body {body}): {before} ({before_when}) and "
              "{after} ({after_when})", old=s.name, new=t.name, sex=sex, head=t.head, body=t.body,
              before=all_copies[s.copy].label, before_when=_when(all_copies[s.copy]),
              after=all_copies[t.copy].label, after_when=_when(all_copies[t.copy]))


def records(first_number: int, found: list[Change], all_copies: list[Copy]) -> str:
    """The records added, numbered on from the log's highest Renamed record."""
    out = []
    for k, change in enumerate(found):
        body = "".join(f"{line}\r\n" for line in record_lines(change, all_copies))
        out.append(f"[{BACKFILLED}] {RENAMED} {first_number + k}\r\n{body}\r\n")
    return "".join(out)
