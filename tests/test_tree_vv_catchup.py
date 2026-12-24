"""The Family Tree Maker caught up with the Virtual Villagers Fun Patcher's tree (main 9e709a80, 2026-12-08).

Ports of the Virtual Villagers patcher's own tests for the tree changes made since this tree was ported
(tests/test_tree_no_blank_pages.py, test_tree_children_follow_generation_move.py, test_tree_dropdown_postcommand.py
and test_scrolling_tab_wheel.py there), on made-up families:

* Pages are made of the generations someone is in, never blank; a page's own hides never move the tree's pages;
  a page's own edits follow their generation when the pages are cut anew (VV 0a94051eb, bf8928362, cc310e65e,
  c2e31b257, 2f83c8ef5).
* Children follow a family member moved to another generation; a baby on the way can be moved by hand, and its
  edits go to the child once born -- parked, never deleted, when they cannot be told to be one child's (VV
  84f580ab6, 369105061, b964c7534, 7a8691647).
* A drop-down's own postcommand still runs when its list is widened (VV afcf091c8).
* The tabs give the mouse wheel back when their window closes; the lists and pages scroll sideways (VV eefa14919,
  8503742ce, 340adfcc5).
* The Appearance changed question names the head AND the body (VV e84218465).
"""
from __future__ import annotations

import json
import subprocess
import sys
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk

import child_documents

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "patcher"
sys.path.insert(0, str(CODE))

import vf1_family_tree as ft  # noqa: E402
import vf1_genealogy as gen  # noqa: E402

FIRST = "2026-01-01 00:00"
Y = gen.UNITS_PER_YEAR
GAPPED = [1, 2, 3, 4, 5, 6, 7, 41, 42, 43, 44, 45]      # a tree whose generation numbers jump: VII, then XLI
WIDE = 44


def chain_village(numbers: list[int], wide: int = 0) -> gen.Village:
    """A line of couples, one per generation in `numbers` (each husband the son of the couple before, each
    wife married in), the generations given those numbers as the records would; the generation `wide` has 30
    more children of the couple before."""
    people: dict[int, gen.Person] = {}
    gens: dict[int, int] = {}

    def add(pid, sex, years, g, father=None, mother=None, **extra):
        people[pid] = gen.Person(pid, f"P{pid}", pid % 8, pid % 8, sex=sex, age=years * Y, alive=True,
                                 father=father, mother=mother, first_seen=FIRST, **extra)
        gens[pid] = g

    father = mother = None
    years = 5 * len(numbers) + 20
    pid = 1
    for g in numbers:
        add(pid, "Male", years, g, father, mother, **({} if father else {"arrived": True, "how": "Founder"}))
        add(pid + 1, "Female", years, g, arrived=True, how="Married in")
        if g == wide:
            for k in range(30):
                add(1000 + k, "Female" if k % 2 else "Male", max(1, years - 1), g, father, mother)
        father, mother = pid, pid + 1
        pid += 2
        years -= 5
    v = gen.Village(gen.GAME, 1, "Paging Family", people)
    for q, g in gens.items():
        people[q].generation = g
        v.base_generation[q] = g
    gen.number_people(v)
    return v


def page_generations(lay) -> set[int]:
    return {lay.village.people[q].generation for q in lay.x}


class NoBlankPagesTests(unittest.TestCase):
    def assert_no_blank_page(self, v, edits) -> list:
        ft.arrange(v, edits)
        spans = ft.page_spans(edits, v)
        shown = set(ft.shown_generations(edits, v))
        for k, (lo, hi) in enumerate(spans):
            lay = ft.layout(v, edits, k)
            self.assertTrue(lay.x, f"page {k + 1} ({lo}-{hi}) is blank")
            self.assertEqual(lay.pages, len(spans))
            self.assertEqual(page_generations(lay) | {lay.village.people[q].generation for q in lay.others},
                             {g for g in shown if lo <= g <= hi})
            self.assertLessEqual(len([g for g in shown if lo <= g <= hi]), edits.page_generations)
            self.assertGreater(ft.scene(lay, "Test", {}).height, 0)
        return spans

    def test_a_generation_gap_makes_no_blank_pages(self) -> None:
        v = chain_village(GAPPED, wide=WIDE)
        self.assertEqual(self.assert_no_blank_page(v, ft.Edits()), [(1, 6), (6, 44), (44, 45)])

    def test_the_same_tree_numbered_without_the_gap_gives_the_same_pages(self) -> None:
        v = chain_village(list(range(1, 13)), wide=11)
        self.assertEqual(self.assert_no_blank_page(v, ft.Edits()), [(1, 6), (6, 11), (11, 12)])

    def test_the_players_page_breaks_still_count_and_one_at_a_gap_makes_no_page(self) -> None:
        v = chain_village(GAPPED)
        self.assertEqual(self.assert_no_blank_page(v, ft.Edits(pages=[4])), [(1, 4), (4, 42), (42, 45)])
        self.assertEqual(ft.page_spans(ft.Edits(pages=[20]), v), [(1, 6), (6, 44), (44, 45)])

    def test_a_generation_the_player_hid_altogether_takes_no_page(self) -> None:
        v = chain_village([1, 2, 3, 4, 5, 6, 7])
        edits = ft.Edits()
        for p in v.people.values():
            if p.generation == 7:
                edits.entries[ft.entry_key(v, p)] = {"hidden": True}
        self.assertEqual(self.assert_no_blank_page(v, edits), [(1, 6)])

    def test_a_generation_hidden_on_one_page_only_never_moves_the_pages(self) -> None:
        v = chain_village(list(range(1, 13)))
        edits = ft.Edits()
        ft.arrange(v, edits)
        hide = {ft.entry_key(v, p): {"hidden": True} for p in v.people.values() if p.generation == 6}
        edits.page_edits = {"1": {"entries": hide}}
        tree = [(1, 6), (6, 11), (11, 12)]
        self.assertEqual(ft.page_spans(edits, v), tree)
        for k in range(3):
            lay = ft.layout(v, edits, k)
            self.assertEqual((lay.page, lay.pages), (k, 3))
            self.assertTrue(lay.x)
        self.assertNotIn(6, page_generations(ft.layout(v, edits, 0)))        # hidden on page 1 alone
        self.assertIn(6, page_generations(ft.layout(v, edits, 1)))
        self.assertEqual(ft.page_view(edits, v, 0).tree_spans, tree)
        self.assertNotIn("tree_spans", ft.page_view(edits, v, 0).to_data())

    def test_members_restored_on_a_page_bring_their_generation_back_onto_it(self) -> None:
        v = chain_village([1, 2])
        edits = ft.Edits()
        ft.arrange(v, edits)
        keys = [ft.entry_key(v, p) for p in v.people.values() if p.generation == 2]
        for k in keys:
            edits.entries[k] = {"hidden": True}
        self.assertEqual(ft.page_spans(edits, v), [(1, 1)])
        edits.page_edits = ft.clean_page_edits({"1": {"entries": {k: {"hidden": None} for k in keys}}})
        self.assertEqual(ft.page_spans(edits, v), [(1, 2)])
        self.assertIn(2, page_generations(ft.layout(v, edits, 0)))

    def test_a_page_whose_only_generation_is_restored_elsewhere_is_no_page(self) -> None:
        v = chain_village([1, 2])
        edits = ft.Edits(pages=[2])
        ft.arrange(v, edits)
        self.assertEqual(ft.page_spans(edits, v), [(1, 2), (2, 2)])
        keys = [ft.entry_key(v, p) for p in v.people.values() if p.generation == 2]
        for k in keys:
            edits.entries[k] = {"hidden": True}
        edits.page_edits = ft.clean_page_edits({"1": {"entries": {k: {"hidden": None} for k in keys}}})
        self.assertEqual(self.assert_no_blank_page(v, edits), [(1, 2)])

    def test_a_page_the_player_emptied_on_that_page_stays_so_restore_can_reach_it(self) -> None:
        v = chain_village(list(range(1, 13)))
        edits = ft.Edits()
        ft.arrange(v, edits)
        hide = {ft.entry_key(v, p): {"hidden": True} for p in v.people.values() if p.generation >= 11}
        edits.page_edits = ft.clean_page_edits({"11": {"entries": hide}})
        self.assertEqual(ft.page_spans(edits, v), [(1, 6), (6, 11), (11, 12)])
        edits.page_edits = ft.clean_page_edits({"11": {"entries": {k: {"hidden": None} for k in hide}}})
        self.assertEqual(page_generations(ft.layout(v, edits, 2)), {11, 12})

    def test_a_page_s_own_edits_follow_their_generation_when_the_pages_are_cut_anew(self) -> None:
        v = chain_village(GAPPED)
        edits = ft.Edits()
        ft.arrange(v, edits)
        someone = ft.entry_key(v, next(p for p in v.people.values() if p.generation == 41))
        edits.page_edits = ft.clean_page_edits({
            "6": {"moved": {"s1": [9, 9]}},
            "11": {"free_lines": ["a"]},
            "36": {"moved": {"s1": [1, 2], "s2": [3, 4]}, "free_lines": ["a", "b"]},
            "41": {"entries": {someone: {"hidden": True}}},
            "99": {"moved": {"s3": [5, 6]}}})
        self.assertTrue(ft.rekey_pages(edits, v))
        self.assertEqual(sorted(edits.page_edits, key=int), ["6", "44"])
        six = edits.page_edits["6"]
        self.assertEqual(six["moved"], {"s1": [9, 9], "s2": [3, 4]})         # the page's own kept
        self.assertEqual(six["free_lines"], ["a", "b"])
        self.assertEqual(six["entries"], {someone: {"hidden": True}})
        self.assertEqual(edits.page_edits["44"]["moved"], {"s3": [5, 6]})
        self.assertFalse(ft.rekey_pages(edits, v))                          # once

    def test_the_window_refuses_a_page_break_at_a_generation_of_nobody(self) -> None:
        from types import SimpleNamespace
        from unittest import mock
        import vf1_family_tree_window as gw
        v = chain_village(GAPPED)
        edits = ft.Edits()
        ft.arrange(v, edits)
        fake = SimpleNamespace(break_var=SimpleNamespace(get=lambda: "20"), village=v, edits=edits,
                               status=mock.Mock(), _saved=mock.Mock())
        gw.TreeEditor._add_page_break(fake)
        self.assertEqual(edits.pages, [])
        fake._saved.assert_not_called()
        self.assertIn("Nobody is in generation XX", fake.status.set.call_args[0][0])
        fake.break_var = SimpleNamespace(get=lambda: "42")
        gw.TreeEditor._add_page_break(fake)
        self.assertEqual(edits.pages, [42])
        fake._saved.assert_called_once()


A, B, C, D, E, F, G, H = 1, 2, 3, 4, 5, 6, 7, 8
N, N2 = 20, 21


def village() -> gen.Village:
    """Founders A+B (I); their son C (II) married D (I); C+D's son E (III) and a baby on the way F (III);
    E married H (II) and they have G (IV)."""
    people: dict[int, gen.Person] = {}
    gens: dict[int, int] = {}

    def add(pid, sex, years, g, father=None, mother=None, **extra):
        people[pid] = gen.Person(pid, f"P{pid}", pid, pid, sex=sex, age=years * Y, alive=True,
                                 father=father, mother=mother, first_seen=FIRST, **extra)
        gens[pid] = g

    add(A, "Male", 70, 1, arrived=True, how="Founder")
    add(B, "Female", 70, 1, arrived=True, how="Founder")
    add(C, "Male", 45, 2, A, B, birth_record=1)
    add(D, "Female", 45, 1, arrived=True, how="Married in", expecting=True)
    add(E, "Male", 25, 3, C, D, birth_record=2)
    add(H, "Female", 25, 2, arrived=True, how="Married in")
    add(G, "Female", 3, 4, E, H, birth_record=3)
    people[F] = gen.Person(F, "", None, -1, father=C, mother=D, upcoming=True)
    gens[F] = 3
    v = gen.Village(gen.GAME, 1, "Follow Family", people)
    for q, g in gens.items():
        people[q].generation = g
        v.base_generation[q] = g
    gen.number_people(v)
    return v


def key(v, pid) -> str:
    return ft.entry_key(v, v.people[pid])


def shown(v) -> dict[int, int]:
    return {q: p.generation for q, p in v.people.items()}


def parked(edits) -> bool:
    pages = [part.get("entries", {}) for part in edits.page_edits.values() if isinstance(part, dict)]
    return any(k.startswith(ft.PARKED) for e in [edits.entries, *pages] for k in e)


def with_birth(twins: int = 0, lost: bool = False) -> gen.Village:
    """The same family after D's baby on the way (F) -- or twins -- was born (N, N2), or lost."""
    out = village()
    for q in [q for q, p in out.people.items() if p.upcoming]:
        del out.people[q]
        out.base_generation.pop(q, None)
    out.people[D].expecting = False
    if lost:
        return out
    for pid in (N, N2)[:max(1, twins)]:
        out.people[pid] = gen.Person(pid, f"P{pid}", pid, pid, sex="Female", age=0, alive=True, father=C, mother=D,
                                     first_seen=FIRST, birth_record=pid, litter=7 if twins else None)
        out.people[pid].generation = out.base_generation[pid] = 3
    return out


def twin_village() -> gen.Village:
    v = village()
    v.people[F].litter = 1
    v.people[22] = gen.Person(22, "", None, -2, father=C, mother=D, upcoming=True, litter=1)
    v.people[22].generation = v.base_generation[22] = 3
    return v


def upcoming_left(edits: ft.Edits) -> bool:
    keys = list(edits.entries) + [k for part in edits.page_edits.values() for k in part.get("entries", {})]
    return any(k.startswith(ft.UPCOMING) for k in keys)


class ChildrenFollowTests(unittest.TestCase):
    """The owner, 2026-11-25: "I moved a guy from gen 2 to gen 1. but his upcoming child I can't change"."""

    def test_tree_wide_move_takes_children_babies_and_grandchildren(self):
        v = village()
        edits = ft.Edits()
        edits.entries[key(v, C)] = {"generation": 1}
        ft.arrange(v, edits)
        got = shown(v)
        self.assertEqual((got[C], got[E], got[F], got[G]), (1, 2, 2, 3))
        self.assertEqual((got[A], got[B], got[D], got[H]), (1, 1, 1, 2))     # nobody else moves

    def test_a_child_the_player_moved_keeps_their_own(self):
        v = village()
        edits = ft.Edits()
        edits.entries[key(v, C)] = {"generation": 1}
        edits.entries[key(v, E)] = {"generation": 3}
        ft.arrange(v, edits)
        self.assertEqual((v.people[E].generation, v.people[G].generation, v.people[F].generation), (3, 4, 2))

    def test_moving_the_parent_back_restores_the_children(self):
        v = village()
        edits = ft.Edits()
        edits.entries[key(v, C)] = {"generation": 1}
        ft.arrange(v, edits)
        del edits.entries[key(v, C)]
        ft.arrange(v, edits)
        self.assertEqual(shown(v), dict(v.base_generation))

    def test_page_only_move_follows_on_that_page_only(self):
        v = village()
        edits = ft.Edits(pages=[3])                     # pages I-III and III-IV
        ft.arrange(v, edits)
        self.assertEqual(ft.page_spans(edits, v), [(1, 3), (3, 4)])
        pk = str(ft.page_key(edits, v, 0))
        edits.page_edits = {pk: {"entries": {key(v, C): {"generation": 1}}}}
        ft.arrange(v, edits)
        self.assertEqual(shown(v), dict(v.base_generation))     # the tree itself is as the records say
        first = ft.page_village(edits, v, 0)
        self.assertEqual((first.people[C].generation, first.people[E].generation, first.people[F].generation),
                         (1, 2, 2))
        self.assertEqual(first.people[G].generation, 4)  # not on this page: a page moves only within its span
        lay = ft.layout(v, edits, 0)
        self.assertEqual((lay.village.people[E].generation, lay.village.people[F].generation), (2, 2))

    def test_generation_without_own_is_where_the_parents_take_them(self):
        v = village()
        edits = ft.Edits()
        pk = str(ft.page_key(edits, v, 0))
        edits.page_edits = {pk: {"entries": {key(v, C): {"generation": 1}}}}
        ft.arrange(v, edits)
        self.assertEqual(ft.generation_without_own(edits, v, 0, v.people[E]), 2)
        self.assertEqual(ft.generation_without_own(edits, v, 0, v.people[C]), 2)
        edits.page_edits[pk]["entries"][key(v, E)] = {"generation": 3}
        page = ft.page_village(edits, v, 0)
        self.assertEqual((page.people[E].generation, page.people[G].generation), (3, 4))


class BabyOnTheWayTests(unittest.TestCase):
    """The owner, 2026-11-25: "Let me move the baby by hand" -- and the choice is kept when the baby is born."""

    def edit(self, v, pid, page=True, **fields) -> ft.Edits:
        return self.add(ft.Edits(), v, pid, page, **fields)

    def add(self, edits, v, pid, page=True, **fields) -> ft.Edits:
        entry = {**fields, ft.BORN_AFTER: ft.born_after(v, v.people[pid])}     # as the window keeps it
        if page:
            pk = str(ft.page_key(edits, v, 0))
            edits.page_edits.setdefault(pk, {}).setdefault("entries", {})[key(v, pid)] = entry
        else:
            edits.entries[key(v, pid)] = entry
        return edits

    def test_moving_a_baby_on_the_way_sticks(self):
        v = village()
        self.assertEqual(ft.born_after(v, v.people[F]), 1)          # D has had one child (E) so far
        self.assertEqual(ft.generation_without_own(ft.Edits(), v, 0, v.people[F]), 3)
        edits = self.edit(v, F, generation=2)
        ft.arrange(v, edits)
        self.assertEqual(ft.page_village(edits, v, 0).people[F].generation, 2)

    def test_the_born_child_keeps_the_generation(self):
        for page in (True, False):
            v = village()
            edits = self.edit(v, F, page=page, generation=2, shape="star", lines=["On the way"])
            edits = ft.Edits.from_data(json.loads(json.dumps(edits.to_data())))    # kept in the tree's file
            self.assertTrue(upcoming_left(edits))
            born = with_birth()
            self.assertTrue(ft.carry_born_babies(edits, born))
            ft.arrange(born, edits)
            self.assertEqual(ft.page_village(edits, born, 0).people[N].generation, 2, page)
            entries = ft.page_view(edits, born, 0).entries
            self.assertEqual(entries[key(born, N)].get("shape"), "star")
            self.assertNotIn("lines", entries[key(born, N)])           # words for the baby on the way stay behind
            self.assertFalse(upcoming_left(edits))
            self.assertFalse(ft.carry_born_babies(edits, born))          # once

    def test_the_born_childs_own_edit_wins(self):
        v = village()
        edits = self.edit(v, F, generation=2)
        born = with_birth()
        pk = str(ft.page_key(edits, born, 0))
        edits.page_edits[pk]["entries"][key(born, N)] = {"generation": 4}
        ft.carry_born_babies(edits, born)
        self.assertEqual(edits.page_edits[pk]["entries"][key(born, N)]["generation"], 4)

    def test_still_on_the_way_is_left(self):
        v = village()
        edits = self.edit(v, F, generation=2)
        self.assertFalse(ft.carry_born_babies(edits, v))
        self.assertTrue(upcoming_left(edits))

    def test_a_lost_baby_is_parked_never_deleted(self):
        v = village()
        edits = self.edit(v, F, generation=2)
        self.assertTrue(ft.carry_born_babies(edits, with_birth(lost=True)))
        self.assertFalse(upcoming_left(edits))
        self.assertTrue(parked(edits))

    def test_twins_given_the_same_both_keep_it(self):
        v = twin_village()
        edits = self.edit(v, F, generation=2)
        self.add(edits, v, 22, generation=2)
        born = with_birth(twins=2)
        ft.carry_born_babies(edits, born)
        ft.arrange(born, edits)
        page = ft.page_village(edits, born, 0)
        self.assertEqual((page.people[N].generation, page.people[N2].generation), (2, 2))

    def test_twins_given_different_edits_are_never_guessed(self):
        for other in ({"generation": 1}, {}):            # different, or one twin given nothing
            v = twin_village()
            edits = self.edit(v, F, generation=2)
            if other:
                self.add(edits, v, 22, **other)
            born = with_birth(twins=2)
            self.assertTrue(ft.carry_born_babies(edits, born))
            ft.arrange(born, edits)
            page = ft.page_village(edits, born, 0)
            self.assertEqual((page.people[N].generation, page.people[N2].generation), (3, 3))
            self.assertFalse(upcoming_left(edits))
            self.assertTrue(parked(edits))              # kept in the file, applied to nobody

    def test_a_child_born_before_the_edit_is_not_this_baby(self):
        v = village()
        edits = ft.Edits()
        pk = str(ft.page_key(edits, v, 0))
        # Made when D already had two children (E and N): N is no birth since, so nothing goes to N.
        edits.page_edits = {pk: {"entries": {key(v, F): {"generation": 2, ft.BORN_AFTER: 2}}}}
        born = with_birth()
        ft.carry_born_babies(edits, born)
        ft.arrange(born, edits)
        self.assertEqual(ft.page_village(edits, born, 0).people[N].generation, 3)
        self.assertTrue(parked(edits))

    def test_an_adopted_child_is_no_birth_of_hers(self):
        v = village()
        edits = self.edit(v, F, generation=2)
        born = with_birth()
        born.people[N].adopted = True
        ft.carry_born_babies(edits, born)
        ft.arrange(born, edits)
        self.assertEqual(ft.page_village(edits, born, 0).people[N].generation, 3)

    def test_children_follow_a_moved_baby_once_born(self):
        v = village()
        edits = self.edit(v, C, generation=1)            # the father moved: the baby on the way follows
        ft.arrange(v, edits)
        self.assertEqual(ft.page_village(edits, v, 0).people[F].generation, 2)
        born = with_birth()
        ft.carry_born_babies(edits, born)
        ft.arrange(born, edits)
        self.assertEqual(ft.page_village(edits, born, 0).people[N].generation, 2)


class SetGenerationTests(unittest.TestCase):
    """Codex, VV #869: the order family members are selected in never matters; a page's None is carried."""

    def editor(self, v, edits, selected, g):
        import vf1_family_tree_window as gw

        class Fake:
            _set_generation = gw.TreeEditor._set_generation
            _set_entry = gw.TreeEditor._set_entry
            _set_entry_key = gw.TreeEditor._set_entry_key
            _entry = gw.TreeEditor._entry
            _entry_by_key = gw.TreeEditor._entry_by_key
            _pkey = gw.TreeEditor._pkey

            def bell(self):
                raise AssertionError("refused")

            def _saved(self):
                pass

        f = Fake()
        f.village, f.edits, f.page, f.selected = v, edits, 0, list(selected)
        f.gen_choice = type("Var", (), {"get": lambda _s: str(g)})()
        return f

    def test_the_order_members_are_selected_in_never_matters(self):
        for order in ([E, C], [C, E]):
            v = village()
            edits = ft.Edits()
            pk = str(ft.page_key(edits, v, 0))
            edits.page_edits = {pk: {"entries": {key(v, C): {"generation": 1}}}}    # C II -> I; E follows to II
            ft.arrange(v, edits)
            self.editor(v, edits, order, 2)._set_generation()                    # both to II
            ft.arrange(v, edits)
            page = ft.page_village(edits, v, 0)
            self.assertEqual((page.people[C].generation, page.people[E].generation), (2, 2), order)

    def test_a_baby_on_the_way_can_be_moved_by_hand(self):
        v = village()
        edits = ft.Edits()
        ft.arrange(v, edits)
        self.editor(v, edits, [F], 2)._set_generation()
        pk = str(ft.page_key(edits, v, 0))
        entry = edits.page_edits[pk]["entries"][key(v, F)]
        self.assertEqual((entry["generation"], entry[ft.BORN_AFTER]), (2, 1))

    def test_a_pages_none_over_the_trees_baby_edit_is_carried(self):
        v = village()
        edits = ft.Edits()
        edits.entries[key(v, F)] = {"generation": 2, ft.BORN_AFTER: ft.born_after(v, v.people[F])}
        pk = str(ft.page_key(edits, v, 0))
        edits.page_edits = {pk: {"entries": {key(v, F): {"generation": None}}}}  # this page: the records' III
        ft.arrange(v, edits)
        self.assertEqual(ft.page_village(edits, v, 0).people[F].generation, 3)
        born = with_birth()
        ft.carry_born_babies(edits, born)
        ft.arrange(born, edits)
        self.assertEqual(born.people[N].generation, 2)                           # the tree's
        self.assertEqual(ft.page_village(edits, born, 0).people[N].generation, 3)   # the page's own, kept


def test_the_appearance_question_names_head_and_body():
    import vf1_family_tree_window as gw
    assert gw.look_choice("New", (22, 3)) == "New look (head 22, body 3)"
    assert gw.look_choice("Old", [22, 5]) == "Old look (head 22, body 5)"


class WidenPopdownTests(unittest.TestCase):
    """The owner, 2026-11-25 (Python 3.14): every drop-down printed "'_tkinter.Tcl_Obj' object is not
    callable" from _widen_popdown, and the list was never widened."""

    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"no display for Tk: {exc}")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.root.destroy()

    def test_the_boxs_own_command_runs_whatever_type_cget_returns(self) -> None:
        import vf1_family_tree_window as gw
        ran = []
        combo = ttk.Combobox(self.root, values=["a short one", "a much, much longer choice than the box"],
                             postcommand=lambda: ran.append(1))
        name = str(combo.cget("postcommand"))

        class TclObjLike:                           # not a str, not callable, its string the Tcl command's name
            def __str__(self) -> str:
                return name

        for before in (combo.cget("postcommand"), TclObjLike()):
            gw.TreeEditor._widen_popdown(combo, before)()
        self.assertEqual(ran, [1, 1])
        self.assertTrue(combo.cget("style").startswith("List"))

    def test_no_command_of_its_own_and_a_python_callable(self) -> None:
        import vf1_family_tree_window as gw
        ran = []
        combo = ttk.Combobox(self.root, values=["x"])
        gw.TreeEditor._widen_popdown(combo, combo.cget("postcommand"))()
        gw.TreeEditor._widen_popdown(combo, lambda: ran.append(1))()
        self.assertEqual(ran, [1])


NO_TK = 3
# The child's Documents are the test's own (tests/child_documents.py).
WHEEL_CHILD = child_documents.PRELUDE + r"""
import sys, tkinter
from tkinter import ttk
sys.path.insert(0, sys.argv[1])
import vf1_tree_editor_tools as tools
try:
    root = tkinter.Tk()
except tkinter.TclError as exc:
    print(exc, file=sys.stderr)
    sys.exit(3)
errors = []
root.report_callback_exception = lambda kind, value, tb: errors.append(f"{kind.__name__}: {value}")
patcher_scrolled = []
root.bind_all("<MouseWheel>", lambda event: patcher_scrolled.append(event.delta))
patcher = root.tk.call("bind", "all", "<MouseWheel>")

def page():
    window = tkinter.Toplevel(root)
    book = ttk.Notebook(window)
    book.pack(fill="both", expand=True)
    tab = tools.ScrollingTab(book, "Tab")
    for n in range(100):
        ttk.Label(tab, text=f"row {n}").pack(anchor="w")
    window.update()
    return window, tab.master

window, canvas = page()
canvas.event_generate("<Enter>", when="now")
taken = root.tk.call("bind", "all", "<MouseWheel>") != patcher
canvas.event_generate("<Leave>", when="now")
print("taken", taken, "back_after_leave", root.tk.call("bind", "all", "<MouseWheel>") == patcher)
canvas.event_generate("<Enter>", when="now")
canvas.event_generate("<Enter>", when="now")
canvas.event_generate("<Leave>", when="now")
print("back_after_double_enter", root.tk.call("bind", "all", "<MouseWheel>") == patcher)
canvas.event_generate("<Enter>", when="now")
window.destroy()
root.update()
print("back_after_close", root.tk.call("bind", "all", "<MouseWheel>") == patcher)
root.event_generate("<MouseWheel>", delta=-120, when="now")
root.update()
print("patcher_scrolled", len(patcher_scrolled), "errors", len(errors))
for e in errors:
    print("ERROR", e)
root.destroy()
"""


def test_the_tabs_give_the_wheel_back_on_leave_and_when_the_window_closes():
    import pytest
    done = subprocess.run([sys.executable, "-c", WHEEL_CHILD, str(CODE)], capture_output=True, text=True, timeout=120)
    if done.returncode == NO_TK:
        pytest.skip("no Tk display: " + done.stderr.strip())
    assert done.returncode == 0, done.stderr
    lines = done.stdout.split("\n")
    assert "taken True back_after_leave True" in lines, done.stdout
    assert "back_after_double_enter True" in lines, done.stdout
    assert "back_after_close True" in lines, done.stdout
    assert "patcher_scrolled 1 errors 0" in lines, done.stdout


def test_the_tree_lists_and_pages_scroll_sideways():
    """Every list in the Family Tree Maker has its scroll bars, the pages and windows scroll sideways (Shift +
    wheel), and the controls window's box scrolls both ways (VV 8503742ce, 340adfcc5)."""
    window = (CODE / "vf1_family_tree_window.py").read_text(encoding="utf-8")
    tools = (CODE / "vf1_tree_editor_tools.py").read_text(encoding="utf-8")
    assert "tk.Listbox(" not in window
    assert window.count("scrolled_listbox(") == 3
    assert "horizontal_bar(box)" in window and "horizontal_bar(canvas)" in window
    assert "fill_or_keep_width(canvas, window, self, least=self.LEAST)" in tools
    assert "return scroll_both.scroll_window(window, padding=padding, before=before)" in tools   # both bars, always
    assert "horizontal_bar(text)" in tools
