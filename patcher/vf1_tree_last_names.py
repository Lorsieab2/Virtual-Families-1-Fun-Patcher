"""Give last names to everyone in the family tree: Repair Saves & Logs' retroactive addition of last names, and the
Last Names window's Random last names, autofill and By generation.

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

Random last names (the owner, 2026-12-07: "add a button to automatically give a random last name to everyone in the
house and previous generations (follows the set rules) and retroactively give the entire family tree last names
too"; the Virtual Villagers patcher's random_last_names): ``assign`` with ``mode="random"`` gives everyone the family
tree knows, or only those with no last name (``who``), a last name from the list, each their own
(``families=False``) or one a family shares (``families=True``: founders and married-in spouses draw from the list;
children follow their parents' NEW names by decide + child_last_name; adopted children by adopted_last_name). The
same ``seed`` always gives the same names. The Last Names window's autofill ("if i set one last name. everyone
else's autofills") is ``assign`` with ``mode="rule"`` for a person's descendants. ``generations`` numbers the
generations for the window's By generation (1 the founders; a child one below the later of their parents; a
married-in spouse beside their spouse). ``wrong_last_names`` finds the last names that are not what the rules give,
``by_the_rules`` puts everyone's right, for the window and Check Saves & Logs.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from pathlib import Path

import vf1_genealogy as gen
import vf1_last_names as ln
import vf1_text
from vf1_window_text import E, T, W

KIND_ID = "tree_last_names"
LABEL = W("tree_last_names.label", "Give last names to everyone in the family tree")
SEX = {"Male": 0, "Female": 1}
WHO = ("missing", "everyone")
MAX_GENERATION = 30
ROOTS = ("Founder", "Adopt New Person")


@dataclass
class Suggestion:
    renamed: dict[tuple, str] = field(default_factory=dict)   # (whole name, head, body, sex) -> new whole name
    lines: list[str] = field(default_factory=list)            # "Old -> New (why)", one per person renamed
    skipped: list[str] = field(default_factory=list)          # "Name: why", one per person left as they are
    kept: int = 0                                             # people who already have a last name
    # lines and skipped as the logs write them (always English; lines and skipped are in the window's words)
    log_lines: list[str] = field(default_factory=list)
    log_skipped: list[str] = field(default_factory=list)


@dataclass
class TreePerson:
    """Someone the family tree knows, alive or dead, as the Last Names window lists them."""
    pid: int
    name: str                          # their whole name now
    key: tuple | None                  # (whole name, head, body, sex 0/1); None: their looks are not known
    how: str = ""
    father: int | None = None
    mother: int | None = None
    adopted: bool = False
    alive: bool = False
    gone: str = ""
    years: int | None = None
    partners: tuple = ()               # whom they had children with, or married (the tree's partner)
    generation: int = 1
    former: tuple = ()                 # names they had before

    @property
    def root(self) -> bool:
        return self.father is None and self.mother is None

    @property
    def married_in(self) -> bool:
        return self.how == "Married in" and self.root

    def age_words(self) -> str:
        if self.years is None:
            return T("tree_last_names.age_unknown", "age unknown")
        return T("tree_last_names.died_at", "died at {years}", years=self.years) if self.gone == "died" else (
            T("tree_last_names.years_left", "{years}, left", years=self.years) if self.gone == "left"
            else str(self.years))

    def label(self) -> str:
        return T("tree_last_names.person", "{name} ({age}, generation {generation})", name=self.name.rstrip(' '),
                 age=self.age_words(), generation=self.generation)


@dataclass
class Tree:
    family: str
    record: ln.Record
    people: list[TreePerson]           # oldest generation first
    by_id: dict[int, TreePerson] = field(default_factory=dict)

    def __post_init__(self):
        self.by_id = {p.pid: p for p in self.people}

    @property
    def known(self) -> list[str]:
        return self.record.known_names(self.family)

    def last_now(self, p: TreePerson) -> str:
        return ln.last_of(p.name, self.known)

    def problem(self, p: TreePerson, tr=T) -> str | None:
        """Why this person cannot be renamed (None: they can). ``tr``: E for the logs' words."""
        if p.key is None:
            return tr("tree_last_names.looks_unknown", "their looks are not known (the save no longer holds them), so "
                      "the logs cannot be matched")
        if p.name.endswith(vf1_text.NAME_MARK):
            return tr("tree_last_names.short_form_only", "only the short form of their name is known")
        return None

    def descendants(self, pid: int) -> list[int]:
        """Their children (born or adopted), their children's children, and so on, oldest generation first."""
        found: list[int] = []
        todo = [pid]
        while todo:
            at = todo.pop(0)
            for q in self.people:
                if at in (q.father, q.mother) and q.pid not in found and q.pid != pid:
                    found.append(q.pid)
                    todo.append(q.pid)
        order = {p.pid: n for n, p in enumerate(self.people)}
        return sorted(found, key=lambda q: order[q])

    def in_generation(self, number: int) -> list[TreePerson]:
        return [p for p in self.people if p.generation == number]

    def new_name(self, p: TreePerson, last: str) -> str:
        """Their whole name with ``last`` (one with no last name now gets it after their name, before any numeral)."""
        return ln.with_last(p.name, last, self.known + ([last] if last else []))

    def fits(self, p: TreePerson, last: str) -> bool:
        new = self.new_name(p, last)
        return ln.fits(new, True) and not ln.name_problem(new)


def generations(people: list[TreePerson]) -> dict[int, int]:
    """pid -> generation (1 the founders: no recorded parents). A child is one below the LATER (higher) of their
    parents' generations; a married-in spouse (no recorded parents) takes their spouse's generation; anyone still
    unplaced is generation 1."""
    by_id = {p.pid: p for p in people}
    out: dict[int, int] = {}
    while len(out) < len(people):
        moved = False
        for p in people:
            if p.pid in out:
                continue
            parents = [q for q in (p.father, p.mother) if q is not None and q in by_id]
            if parents:
                if all(q in out for q in parents):
                    out[p.pid] = 1 + max(out[q] for q in parents)
                    moved = True
                continue
            placed = [out[q] for q in p.partners if q in out]
            if p.how in ROOTS or not [q for q in p.partners if q in by_id]:
                out[p.pid] = 1
                moved = True
            elif placed:
                out[p.pid] = max(placed)
                moved = True
        if not moved:
            # spouses waiting for each other (neither recorded as the founder), or a loop in the records:
            # the first one left starts at generation 1 and the rest follow from them
            first = next(p for p in people if p.pid not in out)
            out[first.pid] = 1
    return out


def load(folder: Path, slot: int) -> Tree:
    """Everyone the family tree knows (the Family Tree Maker's memory is read, never updated), oldest generation first,
    with the family's name and the Last Names file."""
    folder = Path(folder)
    village = gen.load_village(folder, slot=slot, remember=True, write_memory=False)
    try:
        rec = ln.read(folder, slot)
    except ln.RecordError:
        rec = ln.Record()
    known = village.known()
    ids = {p.id for p in known}
    partners: dict[int, set] = {p.id: set() for p in known}
    for p in known:
        if p.father in ids and p.mother in ids:
            partners[p.father].add(p.mother)
            partners[p.mother].add(p.father)
        if p.partner in ids:
            partners[p.id].add(p.partner)
            partners[p.partner].add(p.id)
    people = []
    for p in sorted(known, key=lambda q: (q.generation, q.order_key())):
        key = None
        if p.head is not None and p.body is not None and SEX.get(p.sex or "") is not None and not p.logged_look:
            # someone at home by the look they have now, as the Last Names file and vf1last.dll know them
            key = (p.name, *(p.house_look if p.alive and p.house_look else (p.head, p.body)), SEX[p.sex])
        people.append(TreePerson(
            p.id, p.name, key, p.how, p.father if p.father in ids else None, p.mother if p.mother in ids else None,
            p.adopted, p.alive, p.gone, p.years, tuple(sorted(partners[p.id])), 1, tuple(p.former)))
    numbers = generations(people)
    for p in people:
        p.generation = numbers[p.pid]
    order = {p.pid: n for n, p in enumerate(people)}
    people.sort(key=lambda q: (q.generation, order[q.pid]))
    return Tree(village.tribe.strip(), rec, people)


def _rng(family: str, key: tuple, what: str) -> random.Random:
    seed = hashlib.sha256(f"{family}\t{key}\t{what}".encode("utf-8")).digest()[:8]
    return random.Random(int.from_bytes(seed, "little"))


def random_seed() -> int:
    """A fresh seed for Random last names (Reroll)."""
    return random.SystemRandom().randrange(1, 1_000_000)


@dataclass
class Assigned:
    lasts: dict[int, str] = field(default_factory=dict)       # pid -> the last name given (changed or not)
    why: dict[int, str] = field(default_factory=dict)         # pid -> why that one
    unfit: dict[int, str] = field(default_factory=dict)       # pid -> why none could be given


def assign(tree: Tree, targets, *, boxes: dict[int, str] | None = None, mode: str = "rule", families: bool = True,
           seed: int | None = None, tr=T) -> Assigned:
    """The last names of the people ``targets`` (pids) get, everyone else keeping the last name in their box
    (``boxes``: pid -> last name, "" none; default the one their name carries). Nothing is written.

    ``mode="rule"`` (Repair Saves & Logs, the window's autofill): a founder gets the family's name; a married-in
    spouse a name drawn from the list; a child their parents' (new) last name by ``decide`` + ``child_last``; an
    adopted child ``adopted_last``. ``mode="random"`` (Random last names): with ``families`` the same, except that a
    founder (anyone with no recorded parents) draws from the list too, a name no one else has preferred; without, every
    target draws their own. The draws are seeded by ``seed`` (None: by the family alone, Repair's fixed draws).
    ``tr``: the words of why and unfit (E: as the logs write them)."""
    targets = set(targets)
    boxes = dict(boxes) if boxes is not None else {p.pid: tree.last_now(p) for p in tree.people}
    for p in tree.people:
        boxes.setdefault(p.pid, tree.last_now(p))
    base = tree.family if seed is None else f"{seed}\t{tree.family}"
    rec = tree.record
    out = Assigned()
    busy: set[int] = set()
    taken = {boxes[p.pid] for p in tree.people if p.pid not in targets} - {""}

    def drawn(p: TreePerson, what: str = "draw") -> str:
        options = [n for n in ln.pool() if tree.fits(p, n)]
        if not options:
            return ""
        rng = _rng(base, p.key, what)
        if mode != "rule":
            options = [n for n in options if n != boxes[p.pid]] or options
        # as vf1last.dll's FromPoolFresh (the Virtual Villagers patcher's arrivals): a name nobody else in the family
        # carries, nor the family's own name, while the list has one
        pick = rng.choice([n for n in options if n not in taken and n != tree.family] or options)
        taken.add(pick)
        return pick

    def own(pid: int | None) -> str | None:
        q = tree.by_id.get(pid) if pid is not None else None
        return rec.own_rule(q.key) if q is not None and q.key is not None else None

    def last_of_parent(pid: int | None) -> str | None:
        if pid is None or pid not in tree.by_id:
            return None
        return resolve(pid)

    def resolve(pid: int) -> str:
        if pid not in targets or pid in busy:
            return boxes[pid]
        if pid in out.lasts or pid in out.unfit:
            return out.lasts.get(pid, boxes[pid])
        p = tree.by_id[pid]
        busy.add(pid)
        try:
            last, why = decide(p)
        finally:
            busy.discard(pid)
        if not last:
            out.unfit[pid] = why
            return boxes[pid]
        if not tree.fits(p, last):
            out.unfit[pid] = tr("tree_last_names.does_not_fit", "{name} {last} does not fit, even as a long name",
                                name=p.name.rstrip(' '), last=last)
            return boxes[pid]
        out.lasts[pid], out.why[pid] = last, why
        return last

    def decide(p: TreePerson) -> tuple[str, str]:
        problem = tree.problem(p, tr)
        if problem:
            return "", problem
        if mode == "random" and not families:
            last = drawn(p)
            return last, (tr("tree_last_names.why_random", "a random last name from the list") if last else
                          tr("tree_last_names.none_fits", "no last name from the list fits, even as a long name"))
        coin_rng = _rng(base, p.key, "coin")
        draw_rng = _rng(base, p.key, "draw")
        coin = lambda: coin_rng.random() < 0.5            # noqa: E731
        draw = lambda names: draw_rng.choice(names) if names else ""   # noqa: E731
        if mode == "rule" and p.how in ROOTS:
            if not tree.family:
                return "", tr("tree_last_names.no_family_name", "the family has no name to give its founder")
            return tree.family, tr("tree_last_names.why_founder", "the founder: the family's name")
        if p.root and not p.adopted and (mode == "random" or p.married_in):
            last = drawn(p)
            if not last:
                return "", tr("tree_last_names.none_fits", "no last name from the list fits, even as a long name")
            return last, (tr("tree_last_names.why_married_in", "married in: a last name from the list") if p.married_in
                          else tr("tree_last_names.why_random_family", "a random last name from the list for the "
                                  "family"))
        father, mother = last_of_parent(p.father), last_of_parent(p.mother)
        rule_rng = _rng(base, (p.father, p.mother), "parents")
        rule = ln.decide(own(p.father), own(p.mother), rec.rule, coin=lambda: rule_rng.random() < 0.5)
        if p.adopted:
            last = ln.adopted_last(rule, father, mother, tree.family, coin=coin, draw=draw, used=rec.used)
            return last, (tr("tree_last_names.why_adopted", "adopted: the family's last name") if last
                          else tr("tree_last_names.adopted_no_name", "adopted, and the family has no name"))
        if p.root:
            return "", tr("tree_last_names.no_family_recorded", "the save does not record their family")
        last = ln.child_last(rule, father, mother, coin=coin, draw=draw, used=rec.used)
        if not last:
            return "", tr("tree_last_names.parent_has_none", "no last name to give (the parent the rule names has none)")
        return last, tr("tree_last_names.why_born", "born into the family: {rule}",
                        rule=tr(ln.OWN_RULES.get(rule, ln.FAMILY_RULES.get(rule, rule))).lower())

    for p in tree.people:
        if p.pid in targets:
            resolve(p.pid)
    return out


# ---------------------------------------------------------------------------------- the last names the rules give
# The Virtual Villagers patcher's wrong last names (its expected_last_names, wrong_last_name, wrong_last_name_mark), for
# the Last Names window's marks, its Fix wrong last names and Check Saves & Logs, which all read them here.

@dataclass(frozen=True)
class Expected:
    """The last names the rules allow a child: ``names`` ("" none; two under 50:50, or when the parents' own rules
    disagree), and the parent's own rule that decided it ("" the family's rule)."""
    names: tuple[str, ...]
    own_rule: str = ""

    def words(self, tr=T) -> str:
        none = tr("tree_last_names.none", "none")
        return tr("gui.or", " or ").join(n or none for n in self.names)

    def mark(self, tr=T) -> str:
        """The window's mark beside a wrong last name."""
        if self.own_rule:
            return tr("tree_last_names.should_be_own_rule", "should be {names}: a parent's own rule, {rule}, applies",
                      names=self.words(tr), rule=tr(ln.OWN_RULES[self.own_rule]))
        return tr("tree_last_names.rule_gives", "the rule gives {names}", names=self.words(tr))


def expected(tree: Tree, p: TreePerson, boxes: dict[int, str]) -> Expected | None:
    """What the rules give ``p`` from the last names of their parents in ``boxes``. None when they decide nothing: a
    founder, a spouse or an adopted child whose couple is not recorded, a rule that draws a name at random, or someone
    who cannot be renamed. A name that does not fit is never given: "" (none) then."""
    father = tree.by_id.get(p.father) if p.father is not None else None
    mother = tree.by_id.get(p.mother) if p.mother is not None else None
    if (father is None and mother is None) or tree.problem(p):
        return None
    fl = boxes.get(father.pid, tree.last_now(father)) if father is not None else None
    ml = boxes.get(mother.pid, tree.last_now(mother)) if mother is not None else None
    rec = tree.record
    fr = rec.own_rule(father.key) if father is not None and father.key is not None else None
    mr = rec.own_rule(mother.key) if mother is not None and mother.key is not None else None
    rules = (fr, mr) if fr and mr and fr != mr else (ln.decide(fr, mr, rec.rule),)
    found: list[str] = []
    for rule in rules:
        if rule not in ("father", "mother", "random"):
            return None                                       # drawn at random: any last name can be right
        coins = (True, False) if rule == "random" else (True,)
        found += [ln.child_last(rule, fl, ml, coin=lambda coin=coin: coin) for coin in coins]
    if p.adopted:
        found = [n or tree.family for n in found]
    names = tuple(dict.fromkeys(n if not n or tree.fits(p, n) else "" for n in found))
    own = next((r for r in (fr, mr) if r and r != rec.family_rule), "")
    return Expected(names, own)


def with_siblings(tree: Tree, boxes: dict[int, str], fixed) -> dict[int, str]:
    """pid -> last name for the brothers and sisters (the same two parents) of the people ``fixed``, whose last name the
    player gave, except those in ``fixed`` themselves: a couple's children share the name the player gives one of them
    (the Virtual Villagers patcher's with_siblings; the first one's, where the player gave two)."""
    fixed = set(fixed)
    named: dict[tuple, str] = {}
    for p in tree.people:
        if p.pid in fixed and not p.root and boxes.get(p.pid):
            named.setdefault((p.father, p.mother), boxes[p.pid])
    return {p.pid: named[p.father, p.mother] for p in tree.people
            if p.pid not in fixed and not p.root and (p.father, p.mother) in named and not tree.problem(p)
            and tree.fits(p, named[p.father, p.mother])}


def every_generation(tree: Tree, boxes: dict[int, str], mine=(), given=(), sources=(), held=()) -> Assigned:
    """The rules for the whole family tree, living and dead, oldest generation first (the Virtual Villagers patcher's
    by_rule: a box set, or a rule changed, and everyone the player did not name follows). A child's last name comes from
    their parents' NEW ones, so every generation is connected to the one before; one the rules already allow stays, and
    one is removed when the rules give none. ``mine``: the boxes set in this visit, never changed. ``given``: names the
    player gave earlier, kept, except the descendants of ``sources`` (the boxes just set), who follow. ``held``: rows
    left as they are, though the player did not name them."""
    now = {p.pid: boxes.get(p.pid, tree.last_now(p)) for p in tree.people}
    follow = {pid for source in sources for pid in tree.descendants(source)}
    kept = set(mine) | (set(given) - follow)
    earlier = with_siblings(tree, now, kept)
    kin = with_siblings(tree, now, mine)
    kin.update(with_siblings(tree, now, sources))           # the box just set comes before the others
    kept |= set(held)
    out = Assigned()
    for p in tree.people:
        if p.pid in kept:
            continue
        have = now[p.pid]
        want = expected(tree, p, now)
        last = have
        if want is not None and p.pid in kin:
            last = kin[p.pid]
        elif want is not None:
            if have and (have in want.names or have == earlier.get(p.pid)):
                continue
            names = [n for n in (earlier.get(p.pid),) if n] or [n for n in want.names if n] or [""]
            last = names[0] if len(names) == 1 else _rng(tree.family, p.key, "coin").choice(names)
        if not last and p.pid in follow:
            found = assign(tree, [p.pid], boxes=now)            # says who cannot be given the name the rules give
            out.unfit.update(found.unfit)
            if want is None:
                last = found.lasts.get(p.pid, "")
        if last != have:
            now[p.pid] = out.lasts[p.pid] = last
    return out


def wrong_last_names(tree: Tree, boxes: dict[int, str], mine=(), given=()) -> dict[int, tuple[str, Expected]]:
    """pid -> (the last name the rules give, what they allow) for everyone whose last name in ``boxes`` is another,
    oldest generation first: a child is measured against its parents' names once those are put right, so putting every
    one of these right leaves none. ``mine`` and ``given``: people whose last name the player gave, never wrong."""
    right = dict(boxes)
    kin = with_siblings(tree, right, set(mine) | set(given))
    out: dict[int, tuple[str, Expected]] = {}
    for p in tree.people:
        if p.pid in mine or p.pid in given:
            continue
        want = expected(tree, p, right)
        also = kin.get(p.pid)                       # a brother's or sister's the player gave is right as well
        have = right.get(p.pid, tree.last_now(p))
        if want is None or have in want.names or (also and have == also):
            continue
        if also:
            want = Expected((also,))
        pick = want.names[0] if len(want.names) == 1 else _rng(tree.family, p.key, "coin").choice(want.names)
        out[p.pid] = (pick, want)
        right[p.pid] = pick
    return out


def by_the_rules(tree: Tree, boxes: dict[int, str], mine=()) -> Assigned:
    """Suggest by the rules: everyone with no last name gets the one the rules give, and every wrong one is put right
    (a child's from its parents' new names, so generation after generation). ``mine``: boxes the player set, kept."""
    now = dict(boxes)
    kin = with_siblings(tree, now, mine)
    out = Assigned()
    for p in tree.people:
        if p.pid in mine:
            continue
        have = now.get(p.pid, tree.last_now(p))
        want = expected(tree, p, now)
        if want is not None and p.pid in kin:
            want = Expected((kin[p.pid],))
        if want is not None and (have in want.names if have else want.names == ("",)):
            continue
        if want is not None:
            last = want.names[0] if len(want.names) == 1 else _rng(tree.family, p.key, "coin").choice(want.names)
            now[p.pid] = out.lasts[p.pid] = last
        elif not have:
            found = assign(tree, [p.pid], boxes=now)
            if p.pid in found.lasts:
                now[p.pid] = out.lasts[p.pid] = found.lasts[p.pid]
            else:
                out.unfit.update(found.unfit)
    return out


def given_people(tree: Tree) -> set[int]:
    """The pids whose last name the player gave (the record's "given" lines)."""
    given = tree.record.given_of(p.key for p in tree.people if p.key is not None)
    return {p.pid for p in tree.people if p.key in given}


def check_wrong(folder: Path, slot: int) -> list[tuple[str, Expected]]:
    """Check Saves & Logs: (whole name, what the rules allow) of everyone whose last name is not the one the rules give.
    Nothing without a Last Names file: that family does not use last names."""
    if not ln.lp.long_path(ln.record_path(Path(folder), slot)).is_file():
        return []
    tree = load(folder, slot)
    boxes = {p.pid: tree.last_now(p) for p in tree.people}
    # with no rule kept yet only names that carry a last name are checked (the Virtual Villagers patcher's)
    skip = given_people(tree) | ({pid for pid, last in boxes.items() if not last} if tree.record.rule is None else set())
    return [(tree.by_id[pid].name.rstrip(" "), want)
            for pid, (_right, want) in wrong_last_names(tree, boxes, skip).items()]


def guessed_last_name(tree: Tree, p: TreePerson) -> str:
    """The second word of a name when it may be part of the first name ("Mary Ann"), "" when it is surely a last name
    (one of the list, the family's own, or one somebody else carries): the window then asks with a tick."""
    if tree.problem(p):
        return ""
    plain = [n for n in tree.known if not n.startswith(ln.WHOLE)]
    last = ln.last_of(p.name, plain)
    if not last:
        return ""
    if ln.one_first_name(p.name, tree.known):
        return last
    if last in ln.pool() or last == tree.family or any(q is not p and tree.last_now(q) == last for q in tree.people):
        return ""
    return last


# The Last Names window's Sort by (the Virtual Villagers patcher's): the rows move, nothing else changes.
SORTS = {
    "tree": W("tree_last_names.sort_tree", "As in the family tree"),
    "name": W("tree_last_names.sort_name", "Alphabetical (first name, then last name)"),
    "arrived": W("tree_last_names.sort_arrived", "Arrived at top"),
    "age": W("tree_last_names.sort_age", "Age (oldest to youngest)"),
}
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _name_key(name: str) -> tuple:
    """First name, then the rest, then a Roman numeral by its value ("Ann II" before "Ann IX")."""
    words = ln.words(name)
    number = 0
    if len(words) > 1 and ln.NUMERAL.match(words[-1]):
        values = [_ROMAN[c] for c in words.pop()]
        number = sum(-v if v < max(values[n + 1:], default=0) else v for n, v in enumerate(values))
    folded = [w.casefold() for w in words] or [""]
    return folded[0], folded[1:], number, name


def sorted_people(people: list[TreePerson], sort: str) -> list[TreePerson]:
    """The people in the order ``sort`` (a key of SORTS) shows them; ties keep the family tree's order. Arrived: those
    with no recorded parents (founders, spouses) and adopted children first. Age: the oldest first, unknown last."""
    if sort == "name":
        return sorted(people, key=lambda p: _name_key(p.name))
    if sort == "arrived":
        return sorted(people, key=lambda p: not (p.root or p.adopted))
    if sort == "age":
        return sorted(people, key=lambda p: (p.years is None, -(p.years or 0), _name_key(p.name)))
    return list(people)


def random_targets(tree: Tree, who: str, boxes: dict[int, str] | None = None) -> set[int]:
    """Random last names' "Who": everyone ("everyone") or only those whose box has no last name ("missing")."""
    boxes = boxes or {}
    return {p.pid for p in tree.people
            if who == "everyone" or not boxes.get(p.pid, tree.last_now(p)).strip()}


def earlier_last_names(tree: Tree) -> dict[int, list[str]]:
    """pid -> the last names an earlier record gives a living person with no last name now (their former names, or a
    dead or departed record of their first name and looks): the contradiction rule, the player is asked, never
    overridden (the Virtual Villagers patcher's random_conflicts)."""
    out: dict[int, list[str]] = {}
    for p in tree.people:
        if not p.alive or p.key is None or tree.last_now(p):
            continue
        first = ln.first_of(p.name, tree.known)
        names = {ln.last_of(f, tree.known) for f in p.former}
        for q in tree.people:
            if q is p or q.alive or q.key is None or q.key[1:3] != p.key[1:3]:
                continue
            if ln.first_of(q.name, tree.known) == first:
                names.add(ln.last_of(q.name, tree.known))
        names.discard("")
        if names:
            out[p.pid] = sorted(names)
    return out


def suggest(folder: Path, slot: int, who: str = "missing", seed: int | None = None, mode: str = "rule",
            families: bool = True) -> Suggestion:
    """Who in the family tree has no last name (``who="everyone"``: everyone, replacing theirs), and the one each
    would get. Nothing is written (the Family Tree Maker's memory is read, never updated). Its lines and skipped are in
    the window's words, log_lines and log_skipped in the logs' (the same draws: they are seeded)."""
    tree = load(folder, slot)
    out = _suggest(tree, who, seed, mode, families, E)
    shown = _suggest(tree, who, seed, mode, families, T)
    out.log_lines, out.log_skipped = out.lines, out.skipped
    out.lines, out.skipped = shown.lines, shown.skipped
    return out


def _suggest(tree: Tree, who: str, seed: int | None, mode: str, families: bool, tr) -> Suggestion:
    out = Suggestion()
    if who == "everyone":
        targets = {p.pid for p in tree.people}
    else:
        targets = {p.pid for p in tree.people if not ln.has_last_name(p.name, tree.known)}
    out.kept = len(tree.people) - len(targets)
    found = assign(tree, targets, mode=mode, families=families, seed=seed, tr=tr)
    proposals: dict[tuple, set] = {}
    for p in tree.people:
        if p.pid not in targets:
            continue
        if p.pid in found.unfit:
            out.skipped.append(tr("tree_last_names.skipped", "{name}: {why}", name=p.name, why=found.unfit[p.pid]))
            continue
        new = tree.new_name(p, found.lasts[p.pid])
        if new != p.name:
            proposals.setdefault(p.key, set()).add(new)
    clashes = {k for k, names in proposals.items() if len(names) > 1}
    told: set[str] = set()                     # the names whose clash is listed already
    for p in tree.people:
        if p.pid not in found.lasts:
            continue
        new = tree.new_name(p, found.lasts[p.pid])
        if new == p.name:
            continue
        if p.key in clashes:
            if p.name not in told:
                told.add(p.name)
                out.skipped.append(tr("tree_last_names.two_alike", "{name}: two people of this name and look would get "
                                      "different last names, so they cannot be told apart in the logs", name=p.name))
            continue
        if p.key not in out.renamed:
            out.renamed[p.key] = new
            # shown trimmed: a stored name can end in a space ("Brunolo "), never shown as "Brunolo  -> ..."
            out.lines.append(tr("tree_last_names.renamed", "{name} -> {new} ({why})", name=p.name.rstrip(' '), new=new,
                                why=found.why[p.pid]))
    return out
