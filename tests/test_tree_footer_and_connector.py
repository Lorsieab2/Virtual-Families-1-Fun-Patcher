"""The tree's footer is never cut off and a family's line never runs through the heading.

Two flaws seen on small made-up trees (2026-12-08), each in every game:

* The footer was one long line centered on the page; on a narrow tree it reached past the page's left edge and
  was cut off there.  It now goes onto as many lines as keep it inside the page.
* A child moved up to their parents' generation has their family's line in the gap above the first row --
  which was where the title, subtitle and Key are.  The first row now goes down by the room those lines need.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))

import vf1_family_tree as ft  # noqa: E402
import vf1_genealogy as gen  # noqa: E402

FIRST = "2026-01-01 00:00"
Y = gen.UNITS_PER_YEAR
A, B, C, D, E, F, G, H = 1, 2, 3, 4, 5, 6, 7, 8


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
    v = gen.Village(getattr(gen, "GAME", 1), 1, "Small Family", people)
    for q, g in gens.items():
        people[q].generation = g
        v.base_generation[q] = g
    gen.number_people(v)
    return v


def drawn(edits: ft.Edits | None = None, move_c_up: bool = False):
    v = village()
    edits = edits or ft.Edits()
    if move_c_up:
        edits.entries[ft.entry_key(v, v.people[C])] = {"generation": 1}
    ft.arrange(v, edits)
    lay = ft.layout(v, edits, 0)
    return lay, ft.scene(lay, "Test", {})


class FooterTests(unittest.TestCase):
    def test_a_narrow_trees_footer_stays_inside_the_page_every_word_of_it(self):
        lay, sc = drawn()
        lines = [i for i in sc.items if isinstance(i, ft.Text) and i.role == "footer"]
        self.assertGreater(len(lines), 1)                # too long for this page: wrapped
        for line in lines:
            left, _top, right, _bottom = ft._extent(line)
            self.assertGreaterEqual(left, 0, line.text)
            self.assertLessEqual(right, sc.width, line.text)
        self.assertEqual(" ".join(line.text for line in lines).split(), ft.words(lay, "footer").split())

    def test_a_footer_that_fits_is_still_one_line(self):
        edits = ft.Edits()
        edits.words["footer"] = "A short footer."
        _lay, sc = drawn(edits)
        self.assertEqual([i.text for i in sc.items if isinstance(i, ft.Text) and i.role == "footer"],
                         ["A short footer."])


class FirstRowLinesTests(unittest.TestCase):
    def heading_bottom(self, sc) -> float:
        return max(ft._extent(i)[3] for i in sc.items
                   if isinstance(i, ft.Text) and i.role in ("title", "subtitle", "key"))

    def test_a_child_moved_into_the_first_row_has_its_line_under_the_heading(self):
        _lay, sc = drawn(move_c_up=True)
        family_lines = [i for i in sc.items if isinstance(i, ft.Line) and i.piece]
        self.assertTrue(family_lines)
        top = min(py for i in family_lines for _px, py in i.points)
        self.assertGreater(top, self.heading_bottom(sc))

    def test_an_ordinary_tree_keeps_its_first_row_where_it_was(self):
        lay, _sc = drawn()
        self.assertEqual(lay.tops[min(lay.tops)], ft.TOP)


class OtherMembersHeadingTests(unittest.TestCase):
    def test_a_long_title_never_runs_into_the_other_members_heading(self):
        v = village()
        v.people[30] = gen.Person(30, "P30", 3, 3, sex="Female", age=30 * Y, alive=True, first_seen=FIRST,
                                  arrived=True, how="Married in")
        v.people[30].generation = v.base_generation[30] = 4
        edits = ft.Edits()
        ft.arrange(v, edits)
        lay = ft.layout(v, edits, 0)
        self.assertTrue(lay.others)
        sc = ft.scene(lay, "A Very Long Game Title For A Small Family Tree Picture", {})
        heading_right = max(ft._extent(i)[2] for i in sc.items
                            if isinstance(i, ft.Text) and i.role in ("title", "subtitle", "key"))
        others = [i for i in sc.items if isinstance(i, ft.Text) and i.role == "others"]
        self.assertTrue(others)
        self.assertTrue(all(ft._extent(i)[0] > heading_right for i in others))


if __name__ == "__main__":
    unittest.main()
