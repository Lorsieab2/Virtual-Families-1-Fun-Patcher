"""How a family member joined, for those the Family History log has no record of (Repair Saves & Logs): Birth, Arrived
and Marriage records "recorded afterwards", beside the missing Death records (vf1_log_tools.plan_missing_deaths).

A log lacks one when the Family History Log patch was off when they were born, adopted or married in. The save says how
they joined only for some:

* the spouse of a Family Tree generation (its parent 2) married its parent 1: a Marriage record;
* a child of the newest generation still has their own record: no parents' names there is an adoption (The Little Visitor
  or Adopt Outside Child, which of the two is not kept) and the couple's names Spawn Child: an Arrived record; otherwise
  they were born, to the mother it names: a Birth record;
* anyone else (a child of an earlier generation, one whose own record is gone, a spouse the game moved into the place of
  the one they married) is listed as a note and nothing is added: the save does not say.

Nobody is guessed. A person has a record when the family's part of the log names them as a Birth's child, an Arrived or a
Generation record's name, a Marriage's spouse or in the backfilled Family Tree record, under the name they have now or one
a Renamed record links to it. Namesakes with fewer records than people are told apart by their head, or are listed; so is
someone whose head and body such a record gives under a name nobody in the Family Tree has. Founders, and those Adopt New
Person brought, have Generation records, which are not added here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import vf1_genealogy as gen
from vf1_window_text import T

BACKFILLED = "backfilled, no date"
BIRTH_NOTE = ("Recorded afterwards (from the save: the child's own record and the Family Tree; no date, father, twins or "
              "triplets)")
ARRIVED_NOTE = "Recorded afterwards (from the save: the child's own record and the Family Tree; no date or age)"
MARRIAGE_NOTE = "Recorded afterwards (from the save's Family Tree: no date, ages or earlier spouses)"
KINDS = ("Birth", "Arrived", "Marriage")


@dataclass(frozen=True)
class Who:
    name: str            # the whole name
    sex: str             # "Male" / "Female" ("" when not known)
    head: int
    body: int

    def lines(self, label: str, indent: str = "  ", sex: bool = True) -> list[str]:
        return ([f"{indent}{label}: {self.name}"] + ([f"{indent}  Sex: {self.sex}"] if sex and self.sex else [])
                + [f"{indent}  Head: {self.head}", f"{indent}  Body: {self.body}"])


@dataclass(frozen=True)
class Joined:
    kind: str                           # Birth, Arrived or Marriage
    who: Who
    generation: int
    how: str = ""                       # an Arrived record's
    mother: Who | None = None           # a Birth's; a Spawn Child's
    father: Who | None = None           # a Spawn Child's
    partner: Who | None = None          # a Marriage's

    def lines(self) -> list[str]:
        """The record's lines, as docs/FAMILY_HISTORY.md lays them out."""
        if self.kind == "Birth":
            return (self.who.lines("Child") + self.mother.lines("Mother", sex=False)
                    + ["  Father: (unknown)", f"  Generation: {self.generation}", f"  Note: {BIRTH_NOTE}"])
        if self.kind == "Marriage":
            return (self.partner.lines("Family member") + self.who.lines("Married")
                    + [f"  Generation: {self.generation}", f"  Note: {MARRIAGE_NOTE}"])
        parents = [line for label, p in (("Mother", self.mother), ("Father", self.father)) if p is not None
                   for line in p.lines(label, "    ", sex=False)]
        return ([f"  Name: {self.who.name}", f"  Sex: {self.who.sex}", f"  Head: {self.who.head}",
                 f"  Body: {self.who.body}", f"  How: {self.how}"] + (["  Parents:"] + parents if parents else [])
                + ["  Family role: Child", f"  Generation: {self.generation}", f"  Note: {ARRIVED_NOTE}"])

    def describe(self, tr=T) -> str:
        """As Repair Saves & Logs lists them (``tr`` E: as its "Repaired" record writes it)."""
        known = dict(name=self.who.name, head=self.who.head, body=self.who.body, generation=self.generation)
        if self.kind == "Birth":
            return tr("missing_joins.birth", "{name} (head {head}, body {body}): born to {mother} in generation "
                      "{generation}", mother=self.mother.name, **known)
        if self.kind == "Marriage":
            return tr("missing_joins.marriage", "{name} (head {head}, body {body}): married {partner} in generation "
                      "{generation}", partner=self.partner.name, **known)
        if self.how == "Adopted":
            return tr("missing_joins.adopted", "{name} (head {head}, body {body}): adopted in generation {generation}",
                      **known)
        return tr("missing_joins.spawned", "{name} (head {head}, body {body}): came with Spawn Child in generation "
                  "{generation}", **known)


def _records(part: list) -> list[tuple[set[str], str, str]]:
    """(names, head, body) of everyone a record says how they joined; `names` grows with each Renamed record."""
    out: list[tuple[set[str], str, str]] = []
    now: list[str] = []

    def add(name, sub) -> None:
        if name:
            out.append(({name}, (sub.get("Head") or "").strip(), (sub.get("Body") or "").strip()))
            now.append(name)

    def add_heir(name, sub) -> None:
        """A generation's first parent: a record of them as a child, when there is one, is the same person's."""
        head = (sub.get("Head") or "").strip()
        if not any(now[i] == name and out[i][1] == head for i in range(len(out))):
            add(name, sub)

    for e in part:
        if e.kind == "Birth":
            add(e.get("Child"), e.sub("Child"))
        elif e.kind == "Arrived":
            add(e.get("Name"), e)
        elif e.kind in ("Generation", "New Generation"):
            add_heir(e.get("Name"), e)
        elif e.kind == "Marriage":
            add(e.get("Married"), e.sub("Married"))
        elif e.kind == "Family Tree":
            for label, value, sub in e.fields:
                if label == "Parent":
                    add_heir(value, sub)
                elif label in ("Parent (married in)", "Child"):
                    add(value, sub)
        elif e.kind == "Renamed" and e.get("Old name") and e.get("New name"):
            for i, (names, _head, _body) in enumerate(out):
                if now[i] == e.get("Old name"):
                    names.add(e.get("New name"))
                    now[i] = e.get("New name")
    return out


def _who(p: gen.Person, whole_of) -> Who:
    return Who(whole_of(p.name), p.sex or "", p.head, p.body)


def _seat(p: gen.Person) -> tuple[int, str]:
    m = re.fullmatch(r"g(\d+)\.(p1|p2|c)\d*", p.seat or "")
    return (int(m.group(1)), m.group(2)) if m else (0, "")


def joined(save, village: gen.Village, p: gen.Person, whole_of) -> Joined | None | bool:
    """How the save says ``p`` joined: the record, False when it does not say, None when it is not one added here."""
    g, seat = _seat(p)
    if p.how == "Married in":
        rec = next((r for r in save.family_records if r.generation == g), None)
        if seat != "p2" or rec is None or not rec.parent1.used:
            return False                                # moved into the place of the one they married: who, is not kept
        head = rec.parent1
        partner = Who(whole_of(head.name), gen.SEX_WORDS.get(head.sex, ""), head.head, head.body)
        return Joined("Marriage", _who(p, whole_of), g, partner=partner)
    if seat != "c":
        return None
    if g != len(save.family_records) or p.slot is None:
        return False                                    # an earlier generation's child, or no record of their own
    v = save.villagers[p.slot]
    if p.how == "Adopted":
        return Joined("Arrived", _who(p, whole_of), g, "Adopted")
    if p.how == "Spawn Child":
        couple = {}
        for name, head, body in ((v.parent1_name, v.parent1_head, v.parent1_body),
                                 (v.parent2_name, v.parent2_head, v.parent2_body)):
            of = [q for q in (village.people.get(p.father), village.people.get(p.mother)) if q and q.name == name]
            if len(of) == 1:
                couple[of[0].sex] = Who(whole_of(name), of[0].sex, head, body)
        return Joined("Arrived", _who(p, whole_of), g, "Spawn Child", couple.get("Female"), couple.get("Male"))
    if v.parent1_name != gen.NATURAL_BIRTH_FATHER or not v.parent2_name:
        return False
    return Joined("Birth", _who(p, whole_of), g,
                  mother=Who(whole_of(v.parent2_name), "", v.parent2_head, v.parent2_body))


def plan(save, village: gen.Village, part: list, whole_of) -> tuple[list[Joined], list[str], list[str]]:
    """(the records to add, the names of those the save does not say how they joined, the names left because which of
    them has a record cannot be told). ``part``: the family's part of the log (family_part)."""
    records = _records(part)
    groups: dict[str, list[gen.Person]] = {}
    for p in village.people.values():
        if not p.upcoming and _seat(p)[0] and p.name:
            groups.setdefault(whole_of(p.name), []).append(p)
    held = {whole_of(n) for p in village.people.values() for n in (p.name, *p.former)}
    # Someone the log names under a name nobody here has: perhaps one of them, before a name changed.
    strangers = {(head, body) for names, head, body in records if not names & held}
    add, unsaid, untold = [], [], []
    for name, people in groups.items():
        names = {name} | {whole_of(n) for p in people for n in p.former}
        heads = [head for known, head, _body in records if known & names]
        if len(heads) >= len(people):
            continue
        without = [p for p in people if str(p.head) not in heads] if heads else people
        if heads and len(without) != len(people) - len(heads):
            untold.append(name)
            continue
        for p in without:
            how = joined(save, village, p, whole_of)
            if how is None:
                continue
            if (str(p.head), str(p.body)) in strangers:
                untold.append(name)
            elif how is False:
                unsaid.append(name)
            else:
                add.append(how)
    return add, unsaid, untold


def records(numbers: dict[str, int], found: list[Joined]) -> str:
    """The records added, each kind numbered on from ``numbers`` (the number its next record gets)."""
    numbers = dict(numbers)
    out = []
    for j in found:
        out.append("\r\n".join([f"[{BACKFILLED}] {j.kind} {numbers[j.kind]}", *j.lines()]) + "\r\n\r\n")
        numbers[j.kind] += 1
    return "".join(out)
