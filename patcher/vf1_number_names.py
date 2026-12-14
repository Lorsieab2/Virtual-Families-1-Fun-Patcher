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
("Backup <date> (before repair)"), every file written through a temporary file and read back, every file put back if
anything fails, and one "Repaired" record in the Family History log listing each rename and what was left as it was.

A family member is told apart by their name, head, body and sex. What cannot be told apart is left as it is and
listed, never guessed (the Virtual Villagers patcher's notes):
  * two of one name who also share their looks and sex: the records cannot say which is which, so they keep their name
    (the others of that name are numbered around them);
  * someone the records name without their looks or sex: never numbered and never counted among the namesakes;
  * an older record of a name a living family member has, of someone neither living, dead nor gone: it may be that
    member before Change Appearance, so it keeps the name.
Not ported: the Virtual Villagers patcher's "Number villagers who share a name automatically" setting and its
companion DLL that numbers a baby at its birth (a native change), its file of the numbers ever used (the numbers the
family tree knows are kept here: a new namesake gets the next one never used), numbering namesakes of the same looks
one by one by age, and taking off a number a looks or title change gave.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import vf1_genealogy as gen
import vf1_names
from vf1_window_text import E, T, W

KIND_ID = "number_names"
LABEL = W("log_tools.kind.number_names", "Number duplicate names (Soda I, Soda II...), in the game and the logs")
SEX = {"Male": 0, "Female": 1}


@dataclass
class Numbering:
    renamed: dict[tuple, str] = field(default_factory=dict)   # (whole name, head, body, sex 0/1) -> numbered name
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
    if p.head is None or p.body is None or sex is None:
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


def numbering(village: gen.Village, order: str = "appearance") -> Numbering:
    """The numbered name of each family member the save and the logs can tell apart (read only)."""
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
    numbered = gen.duplicate_names(village, order, reserved={village.people[q].name for q in lookless},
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
    return numbering(village, order if order in gen.NUMBER_ORDERS else "appearance")
