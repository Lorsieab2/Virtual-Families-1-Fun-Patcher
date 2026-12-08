"""The owner, 2026-12-08: "make sure vf follows the last name rules i set!!! it still inherits from the father even when
its set otherwise". Every route a person gets a last name in play, for every family rule and every own rule, with the
name the game's own path writes (the shipped DLL under emulation, tests/last_names_scenarios.py), and each checked
against the patcher's own rule (vf1_last_names.decide + child_last)."""
from __future__ import annotations

import pytest

from test_last_names_dll import HOW_ADOPTED, HOW_BORN, built, world  # noqa: F401
import vf1_last_names as ln  # noqa: E402
import vf1_logs_sites as L  # noqa: E402
from last_names_scenarios import ADD_OFFSPRING  # noqa: E402

HEADER = "VF1 LAST NAMES v1\n"


def couple(built, *, founder_female, rules):
    """A founder and their spouse: the woman is Ann Hopkins, the man Bob Hunter, whichever founded the family."""
    w = world(built)
    if founder_female:
        w.start_family(0, "Ann Hopkins", 1, 26)
        w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
        w.mother, w.father = 0, 1
    else:
        w.start_family(0, "Bob Hunter", 0, 27)
        w.set_villager(1, "Ann Hopkins", 1, years=26, head=7, body=8)
        w.mother, w.father = 1, 0
    assert w.marry(0, 1) == 1
    w.write_rules(HEADER + rules)
    return w


def expected(rule):
    """The names the patcher's rule allows for a child of Bob Hunter and Ann Hopkins."""
    if rule == "village":
        return {"Hunter", "Hopkins"}                   # no "used" lines: the family at home now
    return {ln.child_last(rule, "Hunter", "Hopkins", coin=lambda: c) for c in (True, False)}


def last(w, slot):
    return w.name(slot).split(" ", 1)[1] if " " in w.name(slot) else ""


@pytest.mark.parametrize("founder_female", [True, False], ids=["mother founded", "father founded"])
@pytest.mark.parametrize("rule", ["father", "mother", "random", "village"])
def test_every_route_follows_the_familys_rule(built, rule, founder_female):
    w = couple(built, founder_female=founder_female, rules=f"rule\t{rule}\n")
    want = expected(rule)
    w.conceive(rolls=[0, 0], names=["Cid", "Dee", "Eve"])      # triplets: the game's own conception
    assert len(w.spawned) == 3
    for s in w.spawned:
        assert last(w, s) in want, (rule, w.name(s))
        assert w.name(s) in w.tree_names(), "its Family Tree entry too"
    w.physiology()                                             # the delivery keeps the name
    for s in w.spawned:
        assert last(w, s) in want, ("after the delivery", rule, w.name(s))
    w.add_child(20, "Gus", 0, years=5)                         # vf1fun's Spawn Child
    assert w.give(20, HOW_BORN, 0, 1) == 1 and last(w, 20) in want, (rule, w.name(20))
    w.add_child(21, "Ida", 1, years=5)                         # vf1fun's Adopt Outside Child
    assert w.give(21, HOW_ADOPTED) == 1 and last(w, 21) in want, (rule, w.name(21))


@pytest.mark.parametrize("founder_female", [True, False], ids=["mother founded", "father founded"])
@pytest.mark.parametrize("rule", ["father", "mother"])
def test_the_little_visitor_follows_the_familys_rule(built, rule, founder_female):
    w = couple(built, founder_female=founder_female, rules=f"rule\t{rule}\n")
    w.visitor_names.append("Wren")
    assert w.pop_up(49) == [49]
    slot = next(s for s in range(30) if w.name(s).startswith("Wren"))
    assert {last(w, slot)} == expected(rule)


@pytest.mark.parametrize("who", ["father", "mother"])
@pytest.mark.parametrize("own", ["father", "mother", "random", "list", "village"])
def test_a_parents_own_rule_wins_over_the_familys(built, own, who):
    family = "mother" if own == "father" else "father"           # never the same as the own rule
    line = "person\tBob Hunter\t7\t8\tM\t" if who == "father" else "person\tAnn Hopkins\t3\t4\tF\t"
    w = couple(built, founder_female=True, rules=f"rule\t{family}\n{line}{own}\n")
    w.conceive(rolls=[99, 99], names=["Cid"])
    got = last(w, w.spawned[0])
    if own == "list":
        assert got in ln.POOL
    else:
        assert got in expected(own), (own, who, w.name(w.spawned[0]))


@pytest.mark.parametrize("heir_female", [True, False], ids=["daughter heir", "son heir"])
@pytest.mark.parametrize("rule", ["father", "mother"])
def test_the_next_generation_follows_the_rule(built, rule, heir_female):
    """The heir (who took Hopkins by the rule set for it) marries in; their babies follow the rule again."""
    w = couple(built, founder_female=True, rules="rule\tmother\n")
    w.set_villager(2, "Kit Hopkins", 1 if heir_female else 0, years=20, career=5, head=11, body=12)
    w.e.call(ADD_OFFSPRING, (w.villager(2),), ecx=L.FAMILY_TREE)         # the heir, a child of the founders
    w.next_generation(2, 0)
    assert w.generations() == 2
    w.set_villager(3, "Lee Smith", 0 if heir_female else 1, years=21, head=13, body=14)
    assert w.marry(2, 3) == 1
    w.write_rules(HEADER + f"rule\t{rule}\n")
    w.mother, w.father = (2, 3) if heir_female else (3, 2)
    w.conceive(rolls=[99, 99], names=["Mo"])
    father_last = "Smith" if heir_female else "Hopkins"
    mother_last = "Hopkins" if heir_female else "Smith"
    assert last(w, w.spawned[0]) == ln.child_last(rule, father_last, mother_last), w.name(w.spawned[0])
