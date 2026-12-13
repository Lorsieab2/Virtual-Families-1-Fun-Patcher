"""Relationships: how every family member on the tree is related to the one selected, for the Family Tree
Maker's Family Member Info tab.  A port of the Virtual Villagers Fun Patcher's Relationships dropdown
(src/vv_relationships.py, v1.35.85): the same words, the same groups and the same order.

Only what the tree's own records prove -- nothing is ever guessed:

* A family member's parents are the tree's (`Person.father` / `Person.mother`: the couple of their generation's
  record in the save's Family Tree, or the parents the Family History log names at the birth).  Virtual
  Families 1 has no default father: a parent no record names is no parent, and links nobody.
* The identity is the tree's own: one Person per family member (two living members of one name and look are
  two), each named as the tree shows them (Number Duplicate Names' numeral too).
* Partners are the two parents of a child (a baby on the way included) and, as Virtual Families has marriage,
  the two parents of one generation's record in the save's Family Tree and a spouse the Family History log
  names (`Person.partner`): listed once as "Partners".

Blood relationships are worked out from each family member's ancestors (a breadth-first walk up the recorded
parents, kept for every family member once per tree load): two family members are related through a common ancestor
by a line up from each that leaves the ancestor by a different child and never meets the other below it
(where lines would meet is a common ancestor of both descending from both children: the relationship is
then the one through that nearer ancestor), the nearest such pair of lines through each common ancestor.
So a first cousin is never also a second cousin through the grandparents' parents.  Whenever each of one
family member's two parents is a sibling of one of the other's two parents, they are double first cousins --
even when they also share those parents: a brother and sister's children are siblings AND double first
cousins (the owner, 2026-10-28: the strict genealogical reading), but their grandchildren by one son are
siblings only (both lines meet again at that son).  In a close-knit
family, though, two family members can be related along several lines (a half-brother who is also a
half-first cousin).  A direct ancestor counts at every distance a line gives (a grandfather who is also a
great-grandfather), and is also related by the lines that do not go through them (a mother who had her
child by her own father is also the child's half-sister).  With d the generations from the selected
family member up to the common ancestor and e from the relative up to it:

    d = 0 or e = 0       a descendant or an ancestor (child, grandchild..., parent, grandparent...)
    d = e = 1            a sibling: a full sibling shares both parents, a half-sibling one; babies of one
                         birth are twins or triplets (the tree's `litter`: the Family History log's births, and
                         the babies of one pregnancy on the way; vf1_family_history.apply)
    e = 1, d >= 2        an aunt or uncle (a sibling of a parent, grandparent...)
    d = 1, e >= 2        a niece or nephew
    d, e >= 2            a cousin of degree min(d, e) - 1, removed |d - e| times

Conventions (one style everywhere):

* Greats: "Grandmother", "Great-grandmother", "Great-great-grandmother", then "3× great-grandmother" from
  three greats on.  Aunts, uncles, nieces and nephews take the same greats with "great-", never "grand-":
  a "Great-aunt" is a grandparent's sister (some say "grand-aunt"), a "Great-niece" a sibling's grandchild.
* "Half-" goes in front of the whole term wherever the link goes through only one of a couple:
  "Half-sister", "Half-aunt", "Half-great-uncle", "Half-first cousin once removed".
* Cousins: "First cousin", "Second cousin once removed", "Third cousin twice removed", "First cousin
  3 times removed"; "Double first cousin" when each of one's two parents is a sibling of one of the other's
  two parents (two siblings' children by another pair of siblings) -- also when they share those parents
  too: a brother and sister's children are listed as siblings and as double first cousins.
* Terms are gendered by the relative's sex (Mother/Father, Aunt/Uncle, Niece/Nephew, Sister/Brother,
  Daughter-in-law/Son-in-law...); neutral where the language is (Cousin, Partner) or the records give no sex
  (Parent, Sibling, Aunt or uncle...).
* In-laws (through a partner): a partner's parents (mother-/father-in-law), a
  partner's siblings and a sibling's partners (sister-/brother-in-law), a child's partners (daughter-/son-in-law).
* Step-relations: a parent's other partner (step-mother/step-father), that partner's children by someone
  else who share no parent with the family member (step-sisters/step-brothers), and -- the same link seen from
  the other side -- a partner's children by someone else (step-daughters/step-sons).

Everyone is listed: living, dead and no longer in the house (the last two marked), but not a baby on the
way (not born yet).  A family member can hold several relationships to one person and is listed under each.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import vf1_genealogy as gen
from vf1_window_text import E, T


@dataclass(frozen=True)
class Relation:
    group: str          # the dropdown's group, plural, in English: "First cousins once removed" (the group's key)
    order: tuple        # where the group sits in the dropdown
    term: str           # what the relative is to the family member, gendered, in English: "Great-aunt"
    pid: int
    # how the words are made again in the window's language (shown_words): (the words function, its arguments)
    recipe: tuple = field(default=(), compare=False, repr=False)


# ---------------------------------------------------------------------------
# The words
# ---------------------------------------------------------------------------
# Each words function gives (the group, the term): a window's words (tr=T), or English (tr=E: the relationships'
# own keys, as Relation keeps them).  Greats: count is how many ("Great-great-grandmother" is 2).

_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")


def ordinal(n: int, tr=T) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    if not 1 <= n <= len(_ORDINALS):
        return tr("relationships.ordinal_number", "{nth}", nth=f"{n}{suffix}", count=n)
    return tr("relationships.ordinal", "{count: =1=first | =2=second | =3=third | =4=fourth | =5=fifth | =6=sixth | "
              "=7=seventh | =8=eighth | =9=ninth | other=tenth}", count=n)


def removed_words(n: int) -> str:
    return "" if n == 0 else " " + {1: "once", 2: "twice"}.get(n, f"{n} times") + " removed"


def greats(n: int) -> str:
    """"", "great-", "great-great-", then "3× great-" from three greats on."""
    return "" if n <= 0 else "great-" * n if n <= 2 else f"{n}× great-"


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _by_sex(p: gen.Person, female: str, male: str, neutral: str) -> str:
    return {"Female": female, "Male": male}.get(p.sex or "", neutral)


def _half(term: str, half: bool) -> str:
    return "Half-" + term[:1].lower() + term[1:] if half else term


def ancestor_words(n: int, p: gen.Person, tr=T) -> tuple[str, str]:
    """(the group, the term) for an ancestor n generations up."""
    if n == 1:
        return tr("relationships.parents", "Parents"), _by_sex(p, tr("relationships.mother", "Mother"),
                                                               tr("relationships.father", "Father"),
                                                               tr("relationships.parent", "Parent"))
    k = max(0, n - 2)
    return (tr("relationships.grandparents", "{count: =0=Grandparents | =1=Great-grandparents | "
               "=2=Great-great-grandparents | other={count}× great-grandparents}", count=k),
            _by_sex(p, tr("relationships.grandmother", "{count: =0=Grandmother | =1=Great-grandmother | "
                          "=2=Great-great-grandmother | other={count}× great-grandmother}", count=k),
                    tr("relationships.grandfather", "{count: =0=Grandfather | =1=Great-grandfather | "
                       "=2=Great-great-grandfather | other={count}× great-grandfather}", count=k),
                    tr("relationships.grandparent", "{count: =0=Grandparent | =1=Great-grandparent | "
                       "=2=Great-great-grandparent | other={count}× great-grandparent}", count=k)))


def descendant_words(n: int, p: gen.Person, tr=T) -> tuple[str, str]:
    if n == 1:
        return tr("relationships.children", "Children"), _by_sex(p, tr("relationships.daughter", "Daughter"),
                                                                 tr("relationships.son", "Son"),
                                                                 tr("relationships.child", "Child"))
    k = max(0, n - 2)
    return (tr("relationships.grandchildren", "{count: =0=Grandchildren | =1=Great-grandchildren | "
               "=2=Great-great-grandchildren | other={count}× great-grandchildren}", count=k),
            _by_sex(p, tr("relationships.granddaughter", "{count: =0=Granddaughter | =1=Great-granddaughter | "
                          "=2=Great-great-granddaughter | other={count}× great-granddaughter}", count=k),
                    tr("relationships.grandson", "{count: =0=Grandson | =1=Great-grandson | "
                       "=2=Great-great-grandson | other={count}× great-grandson}", count=k),
                    tr("relationships.grandchild", "{count: =0=Grandchild | =1=Great-grandchild | "
                       "=2=Great-great-grandchild | other={count}× great-grandchild}", count=k)))


def aunt_words(n: int, p: gen.Person, half: bool, tr=T) -> tuple[str, str]:
    """A sibling of an ancestor n generations up (n = 2: a parent's sibling)."""
    k = max(0, n - 2)
    if half:
        return (tr("relationships.half_aunts", "{count: =0=Half-aunts and half-uncles | "
                   "=1=Half-great-aunts and half-great-uncles | =2=Half-great-great-aunts and half-great-great-uncles | "
                   "other=Half-{count}× great-aunts and half-{count}× great-uncles}", count=k),
                _by_sex(p, tr("relationships.half_aunt", "{count: =0=Half-aunt | =1=Half-great-aunt | "
                              "=2=Half-great-great-aunt | other=Half-{count}× great-aunt}", count=k),
                        tr("relationships.half_uncle", "{count: =0=Half-uncle | =1=Half-great-uncle | "
                           "=2=Half-great-great-uncle | other=Half-{count}× great-uncle}", count=k),
                        tr("relationships.half_aunt_or_uncle", "{count: =0=Half-aunt or uncle | "
                           "=1=Half-great-aunt or uncle | =2=Half-great-great-aunt or uncle | "
                           "other=Half-{count}× great-aunt or uncle}", count=k)))
    return (tr("relationships.aunts", "{count: =0=Aunts and uncles | =1=Great-aunts and great-uncles | "
               "=2=Great-great-aunts and great-great-uncles | other={count}× great-aunts and {count}× great-uncles}",
               count=k),
            _by_sex(p, tr("relationships.aunt", "{count: =0=Aunt | =1=Great-aunt | =2=Great-great-aunt | "
                          "other={count}× great-aunt}", count=k),
                    tr("relationships.uncle", "{count: =0=Uncle | =1=Great-uncle | =2=Great-great-uncle | "
                       "other={count}× great-uncle}", count=k),
                    tr("relationships.aunt_or_uncle", "{count: =0=Aunt or uncle | =1=Great-aunt or uncle | "
                       "=2=Great-great-aunt or uncle | other={count}× great-aunt or uncle}", count=k)))


def niece_words(n: int, p: gen.Person, half: bool, tr=T) -> tuple[str, str]:
    """A descendant, n generations down, of a sibling (n = 2: a sibling's child)."""
    k = max(0, n - 2)
    if half:
        return (tr("relationships.half_nieces", "{count: =0=Half-nieces and half-nephews | "
                   "=1=Half-great-nieces and half-great-nephews | "
                   "=2=Half-great-great-nieces and half-great-great-nephews | "
                   "other=Half-{count}× great-nieces and half-{count}× great-nephews}", count=k),
                _by_sex(p, tr("relationships.half_niece", "{count: =0=Half-niece | =1=Half-great-niece | "
                              "=2=Half-great-great-niece | other=Half-{count}× great-niece}", count=k),
                        tr("relationships.half_nephew", "{count: =0=Half-nephew | =1=Half-great-nephew | "
                           "=2=Half-great-great-nephew | other=Half-{count}× great-nephew}", count=k),
                        tr("relationships.half_niece_or_nephew", "{count: =0=Half-niece or nephew | "
                           "=1=Half-great-niece or nephew | =2=Half-great-great-niece or nephew | "
                           "other=Half-{count}× great-niece or nephew}", count=k)))
    return (tr("relationships.nieces", "{count: =0=Nieces and nephews | =1=Great-nieces and great-nephews | "
               "=2=Great-great-nieces and great-great-nephews | "
               "other={count}× great-nieces and {count}× great-nephews}", count=k),
            _by_sex(p, tr("relationships.niece", "{count: =0=Niece | =1=Great-niece | =2=Great-great-niece | "
                          "other={count}× great-niece}", count=k),
                    tr("relationships.nephew", "{count: =0=Nephew | =1=Great-nephew | =2=Great-great-nephew | "
                       "other={count}× great-nephew}", count=k),
                    tr("relationships.niece_or_nephew", "{count: =0=Niece or nephew | =1=Great-niece or nephew | "
                       "=2=Great-great-niece or nephew | other={count}× great-niece or nephew}", count=k)))


def cousin_words(degree: int, removed: int, half: bool, double: bool, tr=T) -> tuple[str, str]:
    nth = ordinal(degree, tr)
    if double:
        group = tr("relationships.double_cousins", "{count: =0=Double {nth} cousins | "
                   "=1=Double {nth} cousins once removed | =2=Double {nth} cousins twice removed | "
                   "other=Double {nth} cousins {count} times removed}", count=removed, nth=nth)
        term = tr("relationships.double_cousin", "{count: =0=Double {nth} cousin | "
                  "=1=Double {nth} cousin once removed | =2=Double {nth} cousin twice removed | "
                  "other=Double {nth} cousin {count} times removed}", count=removed, nth=nth)
    elif half:
        group = tr("relationships.half_cousins", "{count: =0=Half-{nth} cousins | "
                   "=1=Half-{nth} cousins once removed | =2=Half-{nth} cousins twice removed | "
                   "other=Half-{nth} cousins {count} times removed}", count=removed, nth=nth)
        term = tr("relationships.half_cousin", "{count: =0=Half-{nth} cousin | "
                  "=1=Half-{nth} cousin once removed | =2=Half-{nth} cousin twice removed | "
                  "other=Half-{nth} cousin {count} times removed}", count=removed, nth=nth)
    else:
        group = tr("relationships.cousins", "{count: =0={nth} cousins | =1={nth} cousins once removed | "
                   "=2={nth} cousins twice removed | other={nth} cousins {count} times removed}",
                   count=removed, nth=nth)
        term = tr("relationships.cousin", "{count: =0={nth} cousin | =1={nth} cousin once removed | "
                  "=2={nth} cousin twice removed | other={nth} cousin {count} times removed}", count=removed, nth=nth)
    return _cap(group), _cap(term)


def sibling_words(p: gen.Person, half: bool, birth: int, tr=T) -> tuple[str, str]:
    """birth: how many were born together (0: not one birth)."""
    if birth == 2:
        return tr("relationships.twins", "Twins"), _by_sex(p, tr("relationships.twin_sister", "Twin sister"),
                                                           tr("relationships.twin_brother", "Twin brother"),
                                                           tr("relationships.twin", "Twin"))
    if birth == 3:
        return tr("relationships.triplets", "Triplets"), _by_sex(p, tr("relationships.triplet_sister", "Triplet sister"),
                                                                 tr("relationships.triplet_brother", "Triplet brother"),
                                                                 tr("relationships.triplet", "Triplet"))
    if birth:
        return tr("relationships.born_together", "Born together"), _by_sex(
            p, tr("relationships.multiple_birth_sister", "Multiple-birth sister"),
            tr("relationships.multiple_birth_brother", "Multiple-birth brother"),
            tr("relationships.multiple_birth_sibling", "Multiple-birth sibling"))
    if half:
        return tr("relationships.half_siblings", "Half-siblings"), _by_sex(
            p, tr("relationships.half_sister", "Half-sister"), tr("relationships.half_brother", "Half-brother"),
            tr("relationships.half_sibling", "Half-sibling"))
    return tr("relationships.full_siblings", "Full siblings"), _by_sex(
        p, tr("relationships.sister", "Sister"), tr("relationships.brother", "Brother"),
        tr("relationships.sibling", "Sibling"))


def partner_words(tr=T) -> tuple[str, str]:
    return tr("relationships.partners", "Partners"), tr("relationships.partner", "Partner")


def parent_in_law_words(p: gen.Person, tr=T) -> tuple[str, str]:
    return tr("relationships.parents_in_law", "Parents-in-law"), _by_sex(
        p, tr("relationships.mother_in_law", "Mother-in-law"), tr("relationships.father_in_law", "Father-in-law"),
        tr("relationships.parent_in_law", "Parent-in-law"))


def sibling_in_law_words(p: gen.Person, tr=T) -> tuple[str, str]:
    return tr("relationships.siblings_in_law", "Siblings-in-law"), _by_sex(
        p, tr("relationships.sister_in_law", "Sister-in-law"), tr("relationships.brother_in_law", "Brother-in-law"),
        tr("relationships.sibling_in_law", "Sibling-in-law"))


def child_in_law_words(p: gen.Person, tr=T) -> tuple[str, str]:
    return tr("relationships.children_in_law", "Children-in-law"), _by_sex(
        p, tr("relationships.daughter_in_law", "Daughter-in-law"), tr("relationships.son_in_law", "Son-in-law"),
        tr("relationships.child_in_law", "Child-in-law"))


def step_parent_words(p: gen.Person, tr=T) -> tuple[str, str]:
    return tr("relationships.step_parents", "Step-parents"), _by_sex(
        p, tr("relationships.step_mother", "Step-mother"), tr("relationships.step_father", "Step-father"),
        tr("relationships.step_parent", "Step-parent"))


def step_sibling_words(p: gen.Person, tr=T) -> tuple[str, str]:
    return tr("relationships.step_siblings", "Step-siblings"), _by_sex(
        p, tr("relationships.step_sister", "Step-sister"), tr("relationships.step_brother", "Step-brother"),
        tr("relationships.step_sibling", "Step-sibling"))


def step_child_words(p: gen.Person, tr=T) -> tuple[str, str]:
    return tr("relationships.step_children", "Step-children"), _by_sex(
        p, tr("relationships.step_daughter", "Step-daughter"), tr("relationships.step_son", "Step-son"),
        tr("relationships.step_child", "Step-child"))


_ENGLISH: dict = {}         # (words function, its arguments with each person as their sex) -> its English


def english_words(make, args: tuple) -> tuple[str, str]:
    """make(*args, tr=E), worked out once: the words depend on a person only by their sex."""
    key = (make, tuple(a.sex or "" if isinstance(a, gen.Person) else a for a in args))
    words = _ENGLISH.get(key)
    if words is None:
        words = _ENGLISH[key] = make(*args, tr=E)
    return words


def shown_words(r: Relation) -> tuple[str, str]:
    """(the group, the term) of a relationship in the window's language; its English without a recipe."""
    if not r.recipe:
        return r.group, r.term
    make, args = r.recipe
    return make(*args, tr=T)


def status_words(p: gen.Person, tr=T) -> str:
    """As the Family Member Info tab marks them: "(deceased)" or "(no longer in the house)"; "" for the living."""
    return gen.status_words(p, tr)


# ---------------------------------------------------------------------------
# The relationships
# ---------------------------------------------------------------------------

def is_nobody(game: int, p: gen.Person) -> bool:
    """A default father or "Unknown" in Virtual Villagers: Virtual Families 1 has none (a parent no record names
    is simply not there), so nobody is left out."""
    return bool(getattr(p, "placeholder", False))


class Relationships:
    """Every family member's relationships, worked out once per tree load (relations_for) and per member on
    first asking.  Fine for a big family of many generations:
    each family member's ancestors (with every distance a recorded line gives) are kept once, and one member's
    relationships to everyone are set intersections of those."""

    def __init__(self, village: gen.Village) -> None:
        self.village = village
        people = self.people = village.people
        game = village.game
        self.nobody = {pid for pid, p in people.items() if is_nobody(game, p)}
        self.parents: dict[int, list[int]] = {}
        self.children: dict[int, list[int]] = {pid: [] for pid in people}
        self.partners: dict[int, set[int]] = {pid: set() for pid in people}
        for pid, p in people.items():
            mine = [q for q in (p.father, p.mother) if q is not None and q in people and q not in self.nobody
                    and q != pid]
            self.parents[pid] = list(dict.fromkeys(mine))
            for q in self.parents[pid]:
                self.children[q].append(pid)
            if len(self.parents[pid]) == 2:
                a, b = self.parents[pid]
                self.partners[a].add(b)
                self.partners[b].add(a)
        # Virtual Families has marriage: a generation's couple in the save's Family Tree, and a spouse the Family
        # History log names, are partners with or without a child.
        couples = [list(c) for c in (getattr(village, "couples", None) or {}).values()]
        couples += [[pid, p.partner] for pid, p in people.items() if getattr(p, "partner", None) is not None]
        for couple in couples:
            ids = [q for q in dict.fromkeys(couple) if q in people and q not in self.nobody and not people[q].upcoming]
            if len(ids) == 2:
                a, b = ids
                self.partners[a].add(b)
                self.partners[b].add(a)
        self.births: dict[int, int] = {}
        for p in people.values():
            if p.litter is not None and not p.upcoming:
                self.births[p.litter] = self.births.get(p.litter, 0) + 1
        self.up = self._ancestors()
        self.near = {pid: {a: min(ds) for a, ds in anc.items()} for pid, anc in self.up.items()}
        self.down: dict[int, set[int]] = {pid: set() for pid in people}    # descendants, themselves too
        for pid, anc in self.up.items():
            for a in anc:
                self.down[a].add(pid)
        self.below_both: dict[tuple[int, int], set[int]] = {}
        self.memo: dict[int, list[Relation]] = {}

    def _ancestors(self) -> dict[int, dict[int, frozenset]]:
        """Each family member's ancestors -> every number of generations up a recorded line reaches them,
        themselves at 0.  Walked parents first without recursion (a long line is many generations); a
        loop in damaged records is cut where it closes rather than followed."""
        up: dict[int, dict[int, frozenset]] = {}
        state: dict[int, int] = {}              # 1: being walked, 2: done
        for start in self.people:
            if start in up:
                continue
            stack = [(start, False)]
            while stack:
                pid, ready = stack.pop()
                if ready:
                    mine: dict[int, set] = {pid: {0}}
                    for parent in self.parents[pid]:
                        if state.get(parent) != 2:
                            continue                    # a loop: never a link
                        for anc, ds in up[parent].items():
                            if anc == pid:
                                continue
                            mine.setdefault(anc, set()).update(d + 1 for d in ds)
                    up[pid] = {a: frozenset(ds) for a, ds in mine.items()}
                    state[pid] = 2
                    continue
                if state.get(pid):
                    continue
                state[pid] = 1
                stack.append((pid, True))
                for parent in self.parents[pid]:
                    if not state.get(parent):
                        stack.append((parent, False))
        return up

    # -- one family member -----------------------------------------------------

    def of(self, pid: int) -> list[Relation]:
        """Every relationship each family member on the tree has to `pid`, in dropdown order."""
        if pid not in self.memo:
            self.memo[pid] = [] if pid in self.nobody or pid not in self.people else self._work_out(pid)
        return self.memo[pid]

    def groups(self, pid: int) -> list[tuple[str, list[Relation]]]:
        """(group, its relations) in dropdown order; empty groups are never listed."""
        out: dict[str, list[Relation]] = {}
        for r in self.of(pid):
            out.setdefault(r.group, []).append(r)
        return list(out.items())

    def _work_out(self, x: int) -> list[Relation]:
        people = self.people
        found: list[Relation] = []
        seen: set[tuple[str, int]] = set()

        def add(make, args: tuple, order: tuple, y: int) -> None:
            """y's relationship, its English (the group is its key) made by make(*args, tr=E)."""
            group, term = english_words(make, args)
            if (group, y) not in seen:
                seen.add((group, y))
                found.append(Relation(group, order, term, y, (make, args)))

        up_x = self.up[x]
        x_keys = up_x.keys()
        for y, py in people.items():
            if y == x or py.upcoming or y in self.nobody:
                continue
            up_y = self.up[y]
            if x_keys.isdisjoint(up_y.keys()):
                continue
            buckets: dict[tuple[int, int], set[int]] = {}
            ux, uy = self.near[x], self.near[y]
            if y in up_x:                       # y is x's ancestor, at every distance a line gives
                for d in up_x[y]:
                    buckets[(d, 0)] = {y}
                ux = self._avoiding(x, y)       # and related besides, by lines that do not go through y
            elif x in up_y:
                for e in up_y[x]:
                    buckets[(0, e)] = {x}
                uy = self._avoiding(y, x)
            common = ux.keys() & uy.keys()
            for a in common:
                for d, e in self._through(a, ux, uy, common):
                    buckets.setdefault((d, e), set()).add(a)
            for (d, e), via in buckets.items():
                self._blood(x, y, py, d, e, via, add)

        # Partners, in-laws and steps: through the game's partners (a child together).
        p_x = self.partners[x]
        for y in p_x:
            add(partner_words, (), (0,), y)
        siblings = self._siblings(x)
        for q in p_x:
            for y in self.parents[q]:
                if y != x:
                    add(parent_in_law_words, (people[y],), (7, 0), y)
            for y in self._siblings(q):
                if y != x:
                    add(sibling_in_law_words, (people[y],), (7, 1), y)
        for s in siblings:
            for y in self.partners[s]:
                if y != x:
                    add(sibling_in_law_words, (people[y],), (7, 1), y)
        for c in self.children[x]:
            for y in self.partners[c]:
                if y != x:
                    add(child_in_law_words, (people[y],), (7, 2), y)
        mine = set(self.parents[x])
        steps = {y for parent in mine for y in self.partners[parent] if y not in mine and y != x}
        for y in steps:
            add(step_parent_words, (people[y],), (8, 0), y)
            for c in self.children[y]:
                if c != x and not people[c].upcoming and not (set(self.parents[c]) & mine):
                    add(step_sibling_words, (people[c],), (8, 1), c)
        for q in p_x:
            for c in self.children[q]:
                if c != x and x not in self.parents[c] and not people[c].upcoming:
                    add(step_child_words, (people[c],), (8, 2), c)

        def place(r: Relation) -> tuple:
            p = people[r.pid]
            return (r.order, r.group, p.number if p.number is not None else 1 << 30, p.name, r.pid)
        return sorted(found, key=place)

    def _through(self, a: int, ux: dict, uy: dict, common) -> set[tuple[int, int]]:
        """The (d, e) the recorded lines prove through the common ancestor `a`: a line up from x and one up
        from y that leave `a` by two different children and never meet below `a` -- where they would meet is
        a common ancestor descending from both children (_meet).  Two children who are both ancestors of
        both still count when no such meeting point exists: a brother and sister's children are double
        first cousins as well as siblings (the owner, 2026-10-28: the strict genealogical reading).  The
        nearest such pair of lines is the relationship through `a` (fewest generations all told, then the
        more even): further lines through the same ancestor only go round a close-knit family -- in a
        village with one father of all, everyone would be everyone's half-aunt, half-great-aunt...  A first
        cousin is never also a second cousin through the grandparents' parents."""
        kids = self.children[a]
        xs = sorted((ux[c] + 1, c) for c in kids if c in ux)
        ys = sorted((uy[c] + 1, c) for c in kids if c in uy)
        best = None
        for d, cx in xs:
            for e, cy in ys:
                if cx != cy and not (cx in common and cy in common and self._meet(cx, cy, common)):
                    if best is None or (d + e, max(d, e)) < (sum(best), max(best)):
                        best = (d, e)
                    break                       # ys is nearest first: the rest are further for this cx
        return {best} if best else set()

    def _meet(self, cx: int, cy: int, common) -> bool:
        """Whether an ancestor of both family members descends from both cx and cy: every line through cx and cy
        then meets again there, and the relationship is the one through that nearer ancestor."""
        key = (cx, cy) if cx < cy else (cy, cx)
        both = self.below_both.get(key)
        if both is None:
            both = self.below_both[key] = self.down[cx] & self.down[cy]
        return not both.isdisjoint(common)

    def _avoiding(self, start: int, avoid: int) -> dict[int, int]:
        """start's ancestors (themselves at 0) and the nearest distance to each by the lines that do not go
        through `avoid`: breadth first."""
        out = {start: 0}
        frontier = [start]
        depth = 0
        while frontier:
            depth += 1
            nxt = []
            for pid in frontier:
                for parent in self.parents[pid]:
                    if parent != avoid and parent not in out:
                        out[parent] = depth
                        nxt.append(parent)
            frontier = nxt
        return out

    def _sibling_in_law(self, p: gen.Person, tr=T) -> tuple[str, str]:
        return sibling_in_law_words(p, tr)

    def _siblings(self, x: int) -> set[int]:
        """Everyone sharing a recorded parent with x (full or half), born or not yet: a sibling's partner is
        known from a conception too, but the sibling must be born."""
        return {c for parent in self.parents[x] for c in self.children[parent]
                if c != x and not self.people[c].upcoming}

    def _full(self, x: int, y: int, d: int, e: int, via: set[int]) -> bool:
        """Related through a couple, not one of them: two of `via` are both parents of the child on x's line
        (d - 1 generations above x; x itself for a sibling or niece) and of the child on y's line."""
        up_x, up_y = self.up[x], self.up[y]
        for a in via:
            for b in self.partners[a] & via:
                both = set(self.children[a]) & set(self.children[b])
                if any(d - 1 in up_x.get(c, ()) for c in both) and any(e - 1 in up_y.get(c, ()) for c in both):
                    return True
        return False

    def _lines(self, pid: int, depth: int, via: set[int]) -> int:
        """How many of pid's parents lead up to one of `via` in `depth` generations."""
        return sum(1 for parent in self.parents[pid]
                   if any(depth in self.up[parent].get(a, ()) for a in via))

    def _blood(self, x: int, y: int, py: gen.Person, d: int, e: int, via: set[int], add) -> None:
        if e == 0:
            add(ancestor_words, (d, py), (1, d), y)
            return
        if d == 0:
            add(descendant_words, (e, py), (2, e), y)
            return
        half = not self._full(x, y, d, e, via)
        if d == 1 and e == 1:
            px = self.people[x]
            together = px.litter is not None and px.litter == py.litter and not px.upcoming
            birth = self.births.get(px.litter, 0) if together else 0
            add(sibling_words, (py, half, birth), (3, 0 if birth else 2 if half else 1), y)
        elif e == 1:
            add(aunt_words, (d, py, half), (4, d, half), y)
        elif d == 1:
            add(niece_words, (e, py, half), (5, e, half), y)
        else:
            double = self._lines(x, d - 1, via) == 2 and self._lines(y, e - 1, via) == 2
            degree, removed = min(d, e) - 1, abs(d - e)
            add(cousin_words, (degree, removed, half and not double, double),
                (6, degree, removed, 0 if double else 2 if half else 1), y)


_CACHE: list = [None, None, None]       # (village, its signature, Relationships)


def _signature(village: gen.Village) -> int:
    return hash(tuple((pid, p.father, p.mother, p.sex, p.litter, p.upcoming, p.partner, p.name)
                      for pid, p in village.people.items())
                + tuple((g, tuple(c)) for g, c in sorted((village.couples or {}).items())))


def relations_for(village: gen.Village) -> Relationships:
    """The family's Relationships, worked out once per tree load (Update from the save gives the editor
    a new Village, and any change to who is whose parent is a new signature)."""
    sig = _signature(village)
    if _CACHE[0] is not village or _CACHE[1] != sig:
        _CACHE[:] = [village, sig, Relationships(village)]
    return _CACHE[2]


# ---------------------------------------------------------------------------
# The Family Member Info tab's section
# ---------------------------------------------------------------------------

def group_label(group: str, members: list) -> str:
    """The dropdown's words for a group (its words as the window shows them: shown_words)."""
    return T("relationships.group_label", "{group} ({count})", group=group, count=len(members))


def rows(village: gen.Village, names: dict, group: list[Relation]) -> list[list[tuple]]:
    """The listed family members of one group as Family Member Info runs: the name (coloured by sex, a link to
    select them), what they are, and dead or departed marked."""
    import vf1_member_info as vi
    out = []
    for r in group:
        p = village.people[r.pid]
        line = [("    ", "plain", None), (vi.shown_name(names, p), vi._sex_style(p), r.pid),
                (T("relationships.row_term", " - {term}", term=shown_words(r)[1]), "plain", None)]
        status = status_words(p)
        if status:
            line.append((" " + status, "note", None))
        out.append(line)
    return out


def add_section(tab, village: gen.Village, pid: int, names: dict) -> None:
    """Put the Relationships heading, its dropdown and the chosen group's family members at the end of the
    Family Member Info tab's text (tab: vf1_member_info.VillagerInfoTab, its text still editable)."""
    import tkinter as tk
    from tkinter import ttk
    text = tab.text
    old = getattr(tab, "rel_combo", None)
    if old is not None:
        try:
            old.destroy()
        except tk.TclError:
            pass
    tab.rel_combo = None
    text.insert("end", "\n")
    text.insert("end", T("relationships.heading", "Relationships"), ("heading",))
    text.insert("end", "\n")
    groups = relations_for(village).groups(pid)
    if not groups:
        text.insert("end", "    " + T("relationships.none_recorded", "None recorded") + "\n", ("note",))
        return
    labels = [group_label(shown_words(members[0])[0], members) for _g, members in groups]
    keep = getattr(tab, "rel_group", None)
    index = next((k for k, (g, _m) in enumerate(groups) if g == keep), 0)
    combo = ttk.Combobox(text, state="readonly", values=labels, width=34, font=("Segoe UI", 10))
    combo.current(index)
    tab.rel_combo = combo
    tab.rel_groups = groups
    text.window_create("end", window=combo, padx=4)
    text.insert("end", "\n")
    text.mark_set("relationships", "end-1c")
    text.mark_gravity("relationships", "left")

    def scroll(event):          # the wheel scrolls the tab, never changes the chosen group
        text.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"
    combo.bind("<MouseWheel>", scroll)
    combo.bind("<<ComboboxSelected>>", lambda _e: _show_group(tab, village, names, combo.current()))
    _list_group(tab, village, names, index)


def _show_group(tab, village: gen.Village, names: dict, index: int) -> None:
    text = tab.text
    text.configure(state="normal")
    text.delete("relationships", "end")
    _list_group(tab, village, names, index)
    text.configure(state="disabled")


def _list_group(tab, village: gen.Village, names: dict, index: int) -> None:
    text = tab.text
    group, members = tab.rel_groups[index]
    tab.rel_group = group
    for line in rows(village, names, members):
        for words, style, pid in line:
            tags = style.split("+")
            if pid is not None:
                tag = f"go{len(tab.links)}"
                tab.links[tag] = pid
                text.tag_bind(tag, "<Button-1>", lambda _e, q=pid: tab._go(q))
                tags += ["link", tag]
            text.insert("end", words, tuple(tags))
        text.insert("end", "\n")
