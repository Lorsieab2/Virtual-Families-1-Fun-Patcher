"""Number Duplicate Names in the save and the logs: family members who share a name, numbered "Soda I", "Soda II"...
in the game's save and in every log, not only on the Family Tree Maker's picture.

A port of the Virtual Villagers Fun Patcher's src/vv_number_names.py (the owner, 2026-10-07: "How about a "Number
duplicate names" button in the family tree maker and repair logs? If there are duplicate "Soda"s, name the first one
"Soda I", and the second one "Soda II" etc. Also offer to edit the save files."). Two ways in, one planner (``pending``):

  * Repair Saves & Logs' row "Number duplicate names (Soda I, Soda II...), in the game and the logs" (ticked when
    found, as the Virtual Villagers patcher's row is ticked by its numbering setting, on by default), numbered oldest
    first (in order of appearance: the owner's default);
  * the Family Tree Maker's Number duplicate names (its Faces & Text tab and Tools menu): numbered on the tree, then,
    when the player says so, in the save and the logs too, in the order the tree's "Number duplicates in this order"
    shows (vf1_log_tools.repair(..., number_order=...)).

Everyone the family tree knows is numbered, the dead too, the way the tree numbers them (vf1_genealogy.duplicate_names:
a number already carried is kept; a new namesake gets the next number never used). The renames go into the save and its
older copies, every data file (the Up to 28 Children, Revive, Skin Tones and Time Skip files re-matched to the new save),
the Family History log, the Family Tree Maker's files, the Names file (a numbered name longer than the 18 bytes a member's name
keeps is stored as its short form, the whole name in the Names file) and the Last Names file
(vf1_last_names.plan_everyone), with Repair Saves & Logs' own safety: the game closed, the save folder backed up first
("<date> Before Repair"), every file written through a temporary file and read back, every file put back if
anything fails, and one "Repaired" record in the Family History log listing each rename and what was left as it was.

A family member is told apart by their name, head, body and sex. What cannot be told apart is left as it is and
listed, never guessed (the Virtual Villagers patcher's notes):
  * two of one name who also share their looks and sex: the records cannot say which is which, so they keep their name
    (the others of that name are numbered around them);
  * someone the records name without their looks or sex: never numbered and never counted among the namesakes;
  * an older record of a name a living family member has, of someone neither living, dead nor gone: it may be that
    member before Change Appearance, so it keeps the name.
Numbered automatically (the Virtual Villagers patcher's "Number villagers who share a name automatically"; the owner,
2026-10-20: "must be ON BY DEFAULT"): the NumberNamesAutomatically setting installs vf1numbers.dll, which numbers a
baby named like a living family member at the conception, right after its last name (vf1last.dll asks it;
docs/NUMBER_NAMES.md). It keeps every number given in the save's Number Names file (``setting_path``), with the save's
own setting ("auto<TAB>on" / "auto<TAB>off", no file on) and the numbers this module gives: NUMBERS ARE NEVER GIVEN
TWICE (the owner, 2026-10-20: "a new namesake gets the next free number after the highest ever used for that name
(including dead/gone holders in the logs)"), so ``pending`` never gives a number the file keeps, and every numbering
Repair Saves & Logs makes adds to the file every number the family tree then shows (``used_after``).
Not ported: numbering namesakes of the same looks one by one by age, and taking off a number a looks or title change
gave (so no number is ever taken out of the file).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import vf1_genealogy as gen
import vf1_long_paths as lp
import vf1_names
import vf1_save_layout as layout
from vf1_window_text import E, T, W

KIND_ID = "number_names"
LABEL = W("log_tools.kind.number_names", "Number duplicate names (Soda I, Soda II...), in the game and the logs")
SEX = {"Male": 0, "Female": 1}


@dataclass
class Numbering:
    renamed: dict[tuple, str] = field(default_factory=dict)   # (whole name, head, body, sex 0/1) -> numbered name
    used: dict[str, set[int]] = field(default_factory=dict)   # every number in use once renamed (the file's too)
    lines: list[str] = field(default_factory=list)            # "Soda -> Soda I (why)", one per person renamed
    notes: list[str] = field(default_factory=list)            # who is left as they are, and why
    log_lines: list[str] = field(default_factory=list)        # lines and notes in English (the logs)
    log_notes: list[str] = field(default_factory=list)

    def note(self, shown: str, logged: str) -> None:
        """A note, in the window's words and in the logs' English."""
        self.notes.append(shown)
        self.log_notes.append(logged)


def _key(p: gen.Person) -> tuple | None:
    sex = SEX.get(p.sex or "")
    if p.head is None or p.body is None or sex is None or p.logged_look:
        return None
    return (p.name, p.head, p.body, sex)


def _status(p: gen.Person, tr=T) -> str:
    if p.alive:
        return tr("number_names.living", "living")
    if p.gone == "died":
        return tr("number_names.died", "died")
    if p.gone == "left":
        return tr("number_names.left", "no longer in the house")
    return tr("number_names.status_unknown", "status unknown")


def _sex(sex: int, tr=T) -> str:
    return tr("number_names.female", "Female") if sex else tr("number_names.male", "Male")


def numbering(village: gen.Village, order: str = "appearance", taken: set[str] = frozenset()) -> Numbering:
    """The numbered name of each family member the save and the logs can tell apart (read only). ``taken``: numbered
    names never given again (the Number Names file's, ``taken_names``)."""
    out = Numbering()
    known = village.known()
    keys = {p.id: _key(p) for p in known}
    lookless = {p.id for p in known if keys[p.id] is None}
    living_names = {p.name for p in known if p.alive}
    unsure = {p.id for p in known if p.name in living_names and not p.alive and not p.gone and p.id not in lookless}
    held: dict[tuple, list[int]] = {}
    for p in sorted(known, key=lambda q: q.id):
        if p.id not in lookless | unsure:
            held.setdefault(keys[p.id], []).append(p.id)
    alike = {k: ids for k, ids in held.items() if len(ids) > 1}
    # Namesakes with the same looks and sex take their numbers as one block, on the first of them (the Virtual
    # Villagers patcher's weight): the others of the name are numbered around them, and they keep their name.
    weight = {ids[0]: len(ids) for ids in alike.values()}
    in_block = {q for ids in alike.values() for q in ids[1:]}
    numbered = gen.duplicate_names(village, order, reserved={village.people[q].name for q in lookless} | set(taken),
                                   leave=unsure | lookless | in_block, weight=weight)
    numbered_bases = {gen.unnumbered(village.people[q].name) for q in numbered}
    for (name, head, body, sex), ids in sorted(alike.items()):
        if gen.unnumbered(name) in numbered_bases:
            for tr, into in ((T, out.notes), (E, out.log_notes)):
                into.append(tr("number_names.note_alike", "{count} family members are called {name} and look the same "
                               "({sex}, head {head}, body {body}), so the records cannot tell which is which: they "
                               "keep their name", count=len(ids), name=name, sex=_sex(sex, tr), head=head, body=body))
    for name in sorted({village.people[q].name for q in lookless} & numbered_bases):
        out.note(*(tr("number_names.note_lookless", "a record names a {name} without saying how they look, so that "
                      "record keeps the name {name}", name=name) for tr in (T, E)))
    for q in sorted(unsure, key=lambda q: keys[q]):
        name, head, body, _s = keys[q]
        if name in numbered_bases:
            out.note(*(tr("number_names.note_unsure", "an older record of {name} (head {head}, body {body}) has "
                          "looks no living {name} has; it may be one of them before Change Appearance, so it keeps "
                          "the name {name}", name=name, head=head, body=body) for tr in (T, E)))
    for pid, new in sorted(numbered.items(), key=lambda item: item[1]):
        p = village.people[pid]
        key = keys[pid]
        if key is None or key in alike:
            continue
        problem = vf1_names.name_problem(new)
        if problem:
            out.note(*(tr("number_names.note_problem", "{new}: {problem}, so {name} keeps their name", new=new,
                          problem=problem, name=p.name) for tr in (T, E)))
            continue
        out.renamed[key] = new
        for tr, into in ((T, out.lines), (E, out.log_lines)):
            into.append(tr("number_names.line", "{old} -> {new} ({sex}, head {head}, body {body}, {status})",
                           old=p.name.rstrip(" "), new=new, sex=_sex(key[3], tr), head=p.head, body=p.body,
                           status=_status(p, tr)))
    return out


def pending(folder: Path, slot: int, order: str = "appearance") -> Numbering:
    """What numbering would do now, in ``order`` (vf1_genealogy.NUMBER_ORDERS): the renames, and who would be left as
    they are and why. Reads only (the Family Tree Maker's memory is read, never updated)."""
    village = gen.load_village(Path(folder), slot=slot, remember=True, write_memory=False)
    used = read_used(folder, slot)
    out = numbering(village, order if order in gen.NUMBER_ORDERS else "appearance", taken_names(used))
    names = [p.name for p in village.known()] + list(out.renamed.values())
    out.used = used_after(used, names)
    return out


# THE SAVE'S NUMBER NAMES FILE (vf1numbers.dll, native/vf1numbers/number_names.h; the Virtual Villagers patcher's
# "Virtual Villagers <game> Number Names - Save <slot>.dat"), in the save's own folder, so Copy, Move and Delete
# Player Slot and Back Up Saves carry it with the slot's other files:
#     <save folder>\Patcher\Save <N>\Number Names.dat, or its longer place (vf1_save_layout)
#     <save folder>\Virtual Families 1 Patcher\Save <N>\Data\Number Names\
#         Virtual Families 1 Number Names - Save <N>.dat
# UTF-8: SETTING_HEADER, then "auto<TAB>on" or "auto<TAB>off" (no file, or no such line, is on), then
# "used<TAB><name without its number><TAB><n>" for every number ever used for the name.
SETTING_HEADER = "VF1 NUMBER NAMES v1"
AUTO_ON, AUTO_OFF = "on", "off"
# A new family whose earlier family's file vf1last.dll could not set aside (held open, access denied) starts a fresh
# file beside it, "<name>.new-family.dat" (the owner, 2026-12-17, "Start a fresh file"): it is the family's file while
# it is there, and the earlier family's is never read or written for the new family (docs/NUMBER_NAMES.md).
NEW_FAMILY = ".new-family.dat"


def base_path(folder: Path, slot: int) -> Path:
    """The place the slot's Number Names file's fresh files are named after (vf1_save_layout.aside_place: "Patcher\\
    Save <N>\\Number Names.dat" once the save folder uses the short names)."""
    return layout.aside_place(folder, long_place(slot))


def long_place(slot: int) -> Path:
    return Path(gen.PATCHER_FOLDER, f"Save {slot}", "Data", "Number Names",
                f"Virtual Families 1 Number Names - Save {slot}.dat")


def setting_path(folder: Path, slot: int) -> Path:
    import vf1_last_names                   # the same lookup as the Last Names file's (vf1last.cpp InUse)
    return vf1_last_names.family_fresh(base_path(folder, slot)) or layout.route(Path(folder) / long_place(slot))


def waiting_line(folder: Path, slot: int) -> str | None:
    """The plain line when the slot's new family's Number Names file could not be made yet; None: nothing waits."""
    import vf1_last_names
    return vf1_last_names.waiting_text(setting_path(folder, slot))


def link_to(folder: Path, slot: int) -> Path | None:
    """The first link (a junction or a symbolic link) on the way from the save folder down to the file, the file
    included: the file is never written through one (it would land outside the save folder). None: no link."""
    return lp.link_on_the_way(Path(folder), setting_path(folder, slot).relative_to(Path(folder)))


def read_lines(folder: Path, slot: int) -> list[str] | None:
    path = setting_path(folder, slot)       # vf1_last_names.NoteUnreadable: the family's file is not known now
    try:
        text = lp.long_path(path).read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeError):
        return None
    lines = text.splitlines()
    return lines if lines and lines[0] == SETTING_HEADER else None


def read_auto(folder: Path, slot: int) -> bool:
    """The save's setting: True (on) unless its file says "auto<TAB>off"."""
    for line in (read_lines(folder, slot) or [])[1:]:
        parts = line.split("\t")
        if parts[0] == "auto" and len(parts) == 2 and parts[1] in (AUTO_ON, AUTO_OFF):
            return parts[1] == AUTO_ON
    return True


def read_used(folder: Path, slot: int) -> dict[str, set[int]]:
    """Every number the save's file keeps, by the name it numbers (without its number)."""
    out: dict[str, set[int]] = {}
    for line in (read_lines(folder, slot) or [])[1:]:
        parts = line.split("\t")
        if parts[0] == "used" and len(parts) == 3 and parts[1] and parts[2].isdigit() and 0 < int(parts[2]) < 4000:
            out.setdefault(parts[1], set()).add(int(parts[2]))
    return out


def taken_names(used: dict[str, set[int]]) -> set[str]:
    """The numbered names the file's numbers stand for ("Soda II"): never given again."""
    return {f"{base} {gen.roman(n)}" for base, numbers in used.items() for n in numbers}


def used_after(used: dict[str, set[int]], names) -> dict[str, set[int]]:
    """The file's numbers and every number ``names`` carry."""
    out = {base: set(numbers) for base, numbers in used.items()}
    for name in names:
        base, value = gen.unnumbered(name), gen.roman_value(name.rsplit(" ", 1)[-1])
        if base != name and value:
            out.setdefault(base, set()).add(value)
    return out


def render(on: bool, used: dict[str, set[int]]) -> bytes:
    """The file's bytes: the header, the setting and every number, sorted."""
    lines = [SETTING_HEADER, f"auto\t{AUTO_ON if on else AUTO_OFF}"]
    lines += [f"used\t{base}\t{n}" for base in sorted(used) for n in sorted(used[base])]
    return ("\n".join(lines) + "\n").encode("utf-8")


def file_after(folder: Path, slot: int, wanted: Numbering) -> tuple[Path, bytes | None, bytes | None]:
    """The file once a numbering is made: (its path, its bytes now (None: none), its bytes after (None: unchanged)).
    A file that is not this patcher's, or one behind a link (link_to), is never replaced."""
    path = setting_path(folder, slot)
    try:
        before = lp.long_path(path).read_bytes()
    except OSError:
        before = None
    if (before is not None and read_lines(folder, slot) is None) or link_to(folder, slot) is not None:
        return path, before, None
    after = render(read_auto(folder, slot), wanted.used)
    return path, before, (None if after == before else after)
