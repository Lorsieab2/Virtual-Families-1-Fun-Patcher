"""Give last names to everyone in the family tree: Repair Saves & Logs' retroactive addition of last names.

The owner (2026-12-04): "repair saves should retroactively give last names to everyone in the family tree". This is
the Virtual Villagers patcher's retroactive additions (its src/vv_log_additions.py; Check Saves & Logs lists what
older records lack, Repair Saves & Logs shows each kind ticked or unticked, then repairs), for the Last Names a family
member is given today (vf1_last_names, vf1last.dll), given now to everyone the family tree knows, alive or dead:

    * the founder (and a founder by Adopt New Person) gets the family's name, the name typed for the family;
    * a child born into the family gets a parent's last name by the rules the Last Names window keeps: their parents'
      own rules, else the family's rule (from the father by default), with each parent's new last name;
    * an adopted child (The Little Visitor, Adopt Outside Child) gets the family's last name (adopted_last_name);
    * a married-in spouse gets a last name drawn from the list (POOL), as a new arrival does;
    * a name with more than one word already has a last name and stays as it is (so does a short form whose whole
      name is not known);
    * a name that does not fit even as a long name (the short form in the save, the whole name in the Names file),
      someone the save does not place in the family, or someone whose looks are not known, is left as they are and
      listed.

The draws ("random" rules, a married-in spouse's name) are made with a generator seeded by the family and the person,
so Check Saves & Logs and Repair Saves & Logs offer the same names every time and a repair can be checked again.
The renames go into the save and its older copies, every sidecar, the Family History log, the Family Tree Maker's
files, the Names file and the Last Names file (vf1_last_names.plan_everyone), so the logs keep matching the save.
Family Statistics is written again by its DLL from the save and the log at the next save.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from pathlib import Path

import vf1_genealogy as gen
import vf1_last_names as ln

KIND_ID = "tree_last_names"
LABEL = "Give last names to everyone in the family tree"
SEX = {"Male": 0, "Female": 1}


@dataclass
class Suggestion:
    renamed: dict[tuple, str] = field(default_factory=dict)   # (whole name, head, body, sex) -> new whole name
    lines: list[str] = field(default_factory=list)            # "Old -> New (why)", one per person renamed
    skipped: list[str] = field(default_factory=list)          # "Name: why", one per person left as they are
    kept: int = 0                                             # people who already have a last name


def _rng(family: str, key: tuple, what: str) -> random.Random:
    seed = hashlib.sha256(f"{family}\t{key}\t{what}".encode("utf-8")).digest()[:8]
    return random.Random(int.from_bytes(seed, "little"))


def suggest(folder: Path, slot: int) -> Suggestion:
    """Who in the family tree has no last name, and the one each would get. Nothing is written (the Family Tree
    Maker's memory is read, never updated)."""
    folder = Path(folder)
    # with the relatives only the Family Tree Maker remembers (an earlier spouse the save no longer holds), read only
    village = gen.load_village(folder, slot=slot, remember=True, write_memory=False)
    try:
        rec = ln.read(folder, slot)
    except ln.RecordError:
        rec = ln.Record()
    family = village.tribe.strip()
    known = list(rec.used) + ([family] if family else [])
    people = {p.id: p for p in village.known()}
    out = Suggestion()
    new_name: dict[int, str | None] = {}
    why: dict[int, str] = {}
    busy: set[int] = set()

    def key_of(p: gen.Person) -> tuple | None:
        if p.head is None or p.body is None or SEX.get(p.sex or "") is None:
            return None
        return (p.name, p.head, p.body, SEX[p.sex])

    def resolve(pid: int | None) -> str | None:
        """The person's name after the addition (their name now when they keep it); None: not known."""
        if pid is None or pid not in people:
            return None
        if pid in new_name:
            return new_name[pid]
        p = people[pid]
        if pid in busy:
            return p.name
        busy.add(pid)
        try:
            new_name[pid], why[pid] = _decide(p)
        finally:
            busy.discard(pid)
        return new_name[pid]

    def _decide(p: gen.Person) -> tuple[str | None, str]:
        key = key_of(p)
        if ln.has_last_name(p.name):
            return p.name, "kept"
        if key is None:
            return p.name, "their looks are not known (the save no longer holds them), so the logs cannot be matched"
        coin_rng = _rng(family, key, "coin")
        draw_rng = _rng(family, key, "draw")
        coin = lambda: coin_rng.random() < 0.5            # noqa: E731
        draw = lambda names: draw_rng.choice(names) if names else ""   # noqa: E731
        if p.how in ("Founder", "Adopt New Person"):
            last, reason = family, "the founder: the family's name"
        elif p.how == "Married in" and p.father is None and p.mother is None:
            fitting = [n for n in ln.POOL if ln.appended(p.name, n, True)]
            last, reason = (draw(fitting), "married in: a last name from the list") if fitting else ("", "")
        elif p.adopted:
            father, mother = resolve(p.father), resolve(p.mother)
            rule = _rule(p.father, p.mother)
            last = ln.adopted_last_name(rule, father, mother, family, known=known, coin=coin, draw=draw, used=rec.used)
            reason = "adopted: the family's last name"
        elif p.father is not None or p.mother is not None:
            father, mother = resolve(p.father), resolve(p.mother)
            rule = _rule(p.father, p.mother)
            last = ln.child_last_name(rule, father, mother, family, known=known, coin=coin, draw=draw, used=rec.used)
            reason = f"born into the family: {ln.OWN_RULES.get(rule, ln.FAMILY_RULES.get(rule, rule)).lower()}"
        else:
            return p.name, "the save does not record their family"
        if not last:
            return p.name, "no last name to give (the parent the rule names has none)"
        new = ln.appended(p.name, last, True)
        if new is None or ln.name_problem(new):
            return p.name, f"{p.name.rstrip(' ')} {last} does not fit, even as a long name"
        return new, reason

    def _rule(father: int | None, mother: int | None) -> str:
        def own(pid):
            q = people.get(pid) if pid is not None else None
            k = key_of(q) if q is not None else None
            return rec.own.get(k) if k is not None else None
        # one decision per family: the coin for disagreeing parents is the family's own draw
        coin_rng = _rng(family, (father, mother), "parents")
        return ln.decide(own(father), own(mother), rec.rule, coin=lambda: coin_rng.random() < 0.5)

    order = sorted(people.values(), key=lambda q: (q.generation, q.order_key()))
    proposals: dict[tuple, set] = {}
    for p in order:
        resolve(p.id)
    for p in order:
        new, reason = new_name.get(p.id), why.get(p.id, "")
        if reason == "kept":
            out.kept += 1
            continue
        if new == p.name or new is None:
            out.skipped.append(f"{p.name}: {reason}")
            continue
        proposals.setdefault(key_of(p), set()).add(new)
    clashes = {k for k, names in proposals.items() if len(names) > 1}
    for p in order:
        k = key_of(p)
        new = new_name.get(p.id)
        if k is None or new is None or new == p.name or why.get(p.id) == "kept":
            continue
        if k in clashes:
            if f"{p.name}: two people of this name and look" not in " ".join(out.skipped):
                out.skipped.append(f"{p.name}: two people of this name and look would get different last names, so "
                                   "they cannot be told apart in the logs")
            continue
        if k not in out.renamed:
            out.renamed[k] = new
            # shown trimmed: a stored name can end in a space ("Brunolo "), never shown as "Brunolo  -> ..."
            out.lines.append(f"{p.name.rstrip(' ')} -> {new} ({why[p.id]})")
    return out
