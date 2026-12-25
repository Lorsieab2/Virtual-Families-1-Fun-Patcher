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

Nobody is guessed. A person has a record when the family's part of the log gives their name, sex and head as a Birth's
child, an Arrived or a Generation record's name, a Marriage's spouse or in the backfilled Family Tree record, under
the name they have now or one a Renamed record links to it. Someone who may be the one such a record names (a namesake
of the same head, or a record of their name with another head or of their looks with another name) is listed, not
added. Founders, and those Adopt New Person brought, have Generation records, which are not added here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import vf1_genealogy as gen
import vf1_sex_changes as sexes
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


@dataclass
class _Record:
    """How one person joined, as the log says it: their name now (every Renamed record of theirs followed)."""
    name: str
    sex: str
    head: str
    body: str


def _records(part: list, changed: set[str], whole_of) -> list[_Record]:
    """Everyone a record says how they joined, by their whole name (an older log can give the short form the save
    keeps). ``changed``: the names of those whose sex changed."""
    out: list[_Record] = []

    def add(name, sub) -> None:
        if name:
            out.append(_Record(whole_of(name), *((sub.get(k) or "").strip() for k in ("Sex", "Head", "Body"))))

    def add_heir(name, sub) -> None:
        """A generation's first parent: a record of them as a child, when there is one, is the same person's."""
        head = (sub.get("Head") or "").strip()
        if not any(r.name == whole_of(name or "") and r.head == head for r in out):
            add(name, sub)

    for e in part:
        if e.kind == "Birth":
            add(e.get("Child"), e.sub("Child"))
        elif e.kind == "Arrived" and not (e.get("How") or "").startswith("Revived"):    # a revival is not how they joined
            add(e.get("Name"), e)
        elif e.kind in ("Generation", "New Generation"):
            add_heir(e.get("Name"), e)
        elif e.kind == "Marriage":
            add(e.get("Married"), e.sub("Married"))
        elif e.kind == "Family Tree":               # who it lists with a record of their own is the same person
            before = list(out)
            for label, value, sub in e.fields:
                if label == "Parent":
                    add_heir(value, sub)
                elif label in ("Parent (married in)", "Child"):
                    look = [(sub.get(k) or "").strip() for k in ("Head", "Body")]
                    if not any(r.name == whole_of(value) and [r.head, r.body] == look for r in before):
                        add(value, sub)
        elif e.kind == "Renamed" and e.get("Old name") and e.get("New name"):
            old, sex, head = whole_of(e.get("Old name")), (e.get("Sex") or "").strip(), (e.get("Head") or "").strip()
            theirs = [r for r in out if r.name == old and _same_sex(r.sex, sex, old in changed)]
            for r in [r for r in theirs if r.head == head] or theirs:   # a namesake with another head keeps the name
                r.name = whole_of(e.get("New name"))
    return out


def sex_changed(save, part: list, names, whole_of) -> set[str]:
    """Those whose sex changed: ``names`` (the Sex Changes file's) and those the log's "Appearance changed" records say,
    by their whole names, the names Renamed records gave them since, and as the save stores them."""
    said = (sexes.record_name(e.get("Name"), e.get("Old sex"), e.get("New sex")) for e in part
            if e.kind == "Appearance changed")
    out = {whole_of(n) for n in (*names, *said) if n}
    for e in part:
        if e.kind == "Renamed" and e.get("New name") and whole_of(e.get("Old name") or "") in out:
            out.add(whole_of(e.get("New name")))
    return set(names) | out | {v.name for v in save.villagers if v.name and whole_of(v.name) in out}


def _same_sex(a: str, b: str, changed: bool) -> bool:
    return changed or not a or not b or a == b


def _who(p: gen.Person, whole_of) -> Who:
    return Who(whole_of(p.name), p.sex or "", p.head, p.body)


def _seat(p: gen.Person) -> tuple[int, str]:
    m = re.fullmatch(r"g(\d+)\.(p1|p2|c)\d*", p.seat or "")
    return (int(m.group(1)), m.group(2)) if m else (0, "")


def _mother_now(village: gen.Village, child: gen.Person, name: str, renames, whole_of) -> str | None:
    """The name to write for the mother the child's own record calls ``name`` (hers at the birth). The Family Tree's
    parent may be a later spouse, so she is that parent only when she has the name, or a Renamed record gives her the one
    she has now. A name nobody has now is written as it is (an earlier spouse). None: who she is cannot be told."""
    parent = village.people.get(child.mother)
    parent_name = whole_of(parent.name) if parent is not None else None
    now = name
    for old, new, sex in renames:
        if old == now and sex != "Male":
            now = new
    if now != name:
        return now if now == parent_name else None
    others = [q for q in village.people.values() if whole_of(q.name) == name and q is not parent]
    return name if name == parent_name or not others else None


def joined(save, village: gen.Village, p: gen.Person, whole_of, renames=()) -> Joined | None | bool:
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
    mother = _mother_now(village, p, whole_of(v.parent2_name), renames, whole_of)
    if mother is None:
        return False
    return Joined("Birth", _who(p, whole_of), g,
                  mother=Who(mother, "", v.parent2_head, v.parent2_body))


def plan(save, village: gen.Village, part: list, whole_of, changed=()) -> tuple[list[Joined], list[str], list[str]]:
    """(the records to add, the names of those the save does not say how they joined, the names left because which of
    them has a record cannot be told). ``part``: the family's part of the log (family_part); ``changed``: the names of
    those whose sex changed.

    A record is someone's when it gives their name, their sex and their head. A record of their name and sex with a head
    nobody of that name has may be theirs, from before their look changed, or that of someone the save no longer holds
    (an earlier spouse of the same name): nothing is added then, and they are listed."""
    changed = {whole_of(n) for n in changed}
    records = _records(part, changed, whole_of)
    renames = [(whole_of(e.get("Old name") or ""), whole_of(e.get("New name") or ""), (e.get("Sex") or "").strip())
               for e in part if e.kind == "Renamed"]
    people = [p for p in village.people.values() if not p.upcoming and _seat(p)[0] and p.name]
    now = {whole_of(p.name) for p in people}
    names = {p.id: {whole_of(p.name)} | ({whole_of(n) for n in p.former} - now) for p in people}   # a name held now is
    held = set().union(*names.values()) if names else set()                                        # its holder's
    # Someone the log names under a name nobody here has: perhaps one of them, before a name changed.
    strangers = {(r.head, r.body) for r in records if r.name not in held}

    def named(r: _Record, p: gen.Person) -> bool:
        return r.name in names[p.id] and _same_sex(r.sex, p.sex or "", bool(names[p.id] & changed))

    theirs = {p.id: [i for i, r in enumerate(records) if named(r, p) and r.head == str(p.head)] for p in people}
    matched = {i for found in theirs.values() for i in found}
    add, unsaid, untold = [], [], []
    for p in people:
        name = whole_of(p.name)
        if theirs[p.id]:
            alike = [q for q in people if set(theirs[q.id]) & set(theirs[p.id])]
            if len(alike) > len(set().union(*(theirs[q.id] for q in alike))):
                untold.append(name)                     # namesakes with one head and fewer records than people
            continue
        how = joined(save, village, p, whole_of, renames)
        if how is None:
            continue
        maybe = any(named(r, p) for i, r in enumerate(records) if i not in matched)
        if maybe or (str(p.head), str(p.body)) in strangers:
            untold.append(name)
        elif how is False:
            unsaid.append(name)
        else:
            add.append(how)
    return add, unsaid, list(dict.fromkeys(untold))


def records(numbers: dict[str, int], found: list[Joined]) -> str:
    """The records added, each kind numbered on from ``numbers`` (the number its next record gets)."""
    numbers = dict(numbers)
    out = []
    for j in found:
        out.append("\r\n".join([f"[{BACKFILLED}] {j.kind} {numbers[j.kind]}", *j.lines()]) + "\r\n\r\n")
        numbers[j.kind] += 1
    return "".join(out)
