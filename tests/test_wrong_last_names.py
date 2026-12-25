"""The Last Names window's checks and helpers (patcher/vf1_tree_last_names.py ``expected``, ``wrong_last_names``,
``by_the_rules``, ``guessed_last_name``, ``sorted_people``), the record's "whole" and "given" lines, and Check Saves &
Logs' wrong last names: the Virtual Villagers patcher's last-names window. Every test works on families built in memory
or in tmp_path.
"""
from __future__ import annotations

import dataclasses

import pytest

import vf1_last_names as ln
import vf1_log_tools as lt
import vf1_tree_last_names as tln
from test_random_last_names import (P, app, boxes, built, by_name, documents, files, folder, is_red_bold,  # noqa: F401
                                    save, tk_root, var, window)
from test_tree_last_names import NOW, Processes


def family(kid="Cid Hopkins", rec=None, grandkid="Gus Hopkins", dad="Bob Hopkins", mum="Ann Ali") -> tln.Tree:
    return built([P(1, mum, (mum, 1, 1, 1), "Married in", partners=(2,), alive=True, years=50),
                  P(2, dad, (dad, 2, 2, 0), "Founder", partners=(1,), years=60),
                  P(3, kid, (kid, 3, 3, 0), "Born", 2, 1, partners=(4,), years=30),
                  P(4, "Eve Qin", ("Eve Qin", 4, 4, 1), "Married in", partners=(3,)),
                  P(5, grandkid, (grandkid, 5, 5, 0), "Born", 3, 4, years=5)], rec=rec)


def now(tree) -> dict[int, str]:
    return {p.pid: tree.last_now(p) for p in tree.people}


def wrong(tree, mine=(), given=()) -> dict[str, str]:
    return {tree.by_id[pid].name: last for pid, (last, _w) in tln.wrong_last_names(tree, now(tree), mine, given).items()}


def test_a_right_family_has_nothing_wrong():
    assert wrong(family()) == {}


def test_a_wrong_name_and_the_names_that_follow_from_it():
    tree = family(kid="Cid Ali", grandkid="Gus Ali")
    assert wrong(tree) == {"Cid Ali": "Hopkins", "Gus Ali": "Hopkins"}, "Gus follows his father once he is right"
    right = {**now(tree), **{pid: last for pid, (last, _w) in tln.wrong_last_names(tree, now(tree)).items()}}
    assert tln.wrong_last_names(tree, right) == {}, "putting them right leaves none"
    assert wrong(tree, mine={3}) == {}, "a name the player gave is right, and his son has it from him"
    assert wrong(tree, given={3}) == {}
    assert tln.expected(tree, tree.by_id[3], now(tree)).mark() == "the rule gives Hopkins"


def test_a_last_name_the_rule_gives_nobody_is_wrong_too():
    tree = family(dad="Bob", kid="Cid Ali", grandkid="Gus")
    assert wrong(tree) == {"Cid Ali": ""}, "from the father, who has none: never the mother's"
    assert tln.expected(tree, tree.by_id[3], now(tree)).mark() == "the rule gives none"


def test_fifty_fifty_allows_either_parents():
    rec = ln.Record(rule="random")
    assert wrong(family(rec=rec)) == {} and wrong(family(kid="Cid Ali", grandkid="Gus Qin", rec=rec)) == {}
    tree = family(kid="Cid Wan", rec=rec, grandkid="Gus Qin")
    assert wrong(tree)["Cid Wan"] in ("Hopkins", "Ali")
    assert tln.expected(tree, tree.by_id[3], now(tree)).mark() == "the rule gives Hopkins or Ali"


def test_a_parents_own_rule_is_the_one_used_and_named():
    tree = family(rec=ln.Record(own={("Ann Ali", 1, 1, 1): "mother"}))
    assert wrong(tree) == {"Cid Hopkins": "Ali", "Gus Hopkins": "Ali"}
    assert tln.expected(tree, tree.by_id[3], now(tree)).mark() == (
        "should be Ali: a parent's own rule, From the mother, applies")
    # the parents' own rules disagree and each gives one: both are right
    both = {("Ann Ali", 1, 1, 1): "mother", ("Bob Hopkins", 2, 2, 0): "father"}
    assert wrong(family(rec=ln.Record(own=both))) == {}
    assert wrong(family(rec=ln.Record(own=both), kid="Cid Ali", grandkid="Gus Ali")) == {}


@pytest.mark.parametrize("rec", [ln.Record(rule="village"), ln.Record(own={("Bob Hopkins", 2, 2, 0): "list"})])
def test_a_name_drawn_at_random_is_never_wrong(rec):
    tree = family(rec=rec, kid="Cid Wan", grandkid="Gus Wan")
    assert "Cid Wan" not in wrong(tree)


def test_a_name_that_does_not_fit_is_never_expected(monkeypatch):
    tree = family(kid="Cid")
    monkeypatch.setattr(tln.Tree, "fits", lambda self, p, last: p.pid != 3)
    assert 3 not in tln.wrong_last_names(tree, now(tree))


def test_an_adopted_child_whose_couple_is_not_recorded_is_not_judged():
    tree = built([P(1, "Ann Hopkins", ("Ann Hopkins", 1, 1, 1), "Founder"),
                  P(2, "Hal Wan", ("Hal Wan", 2, 2, 0), "Adopted", None, None, True)])
    assert wrong(tree) == {}


def test_suggest_by_the_rules_fills_the_missing_and_puts_the_wrong_right():
    tree = built([P(1, "Ann", ("Ann", 1, 1, 1), "Founder", partners=(2,)),
                  P(2, "Bob", ("Bob", 2, 2, 0), "Married in", partners=(1,)),
                  P(3, "Cid Wan", ("Cid Wan", 3, 3, 0), "Born", 2, 1),
                  P(4, "Dee", ("Dee", 4, 4, 1), "Born", 2, 1)])
    got = tln.by_the_rules(tree, now(tree)).lasts
    assert got[1] == "Hopkins" and got[2] in ln.POOL and got[3] == got[4] == got[2]
    kept = tln.by_the_rules(tree, {**now(tree), 2: "Qin"}, mine={2}).lasts
    assert 2 not in kept and kept[3] == kept[4] == "Qin"
    done = {**now(tree), **got}
    assert tln.by_the_rules(tree, done).lasts == {}, "nothing left to do"


def test_two_words_that_are_one_first_name():
    known = [ln.WHOLE + "Mary Ann"]
    assert ln.last_of("Mary Ann") == "Ann" and ln.last_of("Mary Ann", known) == ""
    assert ln.last_of("Mary Ann II", known) == "" and not ln.has_last_name("Mary Ann II", known)
    assert ln.has_last_name("Mary Ann") and ln.has_last_name("Mary Ann Qin", known)
    assert ln.with_last("Mary Ann II", "Qin", known) == "Mary Ann Qin II"
    assert ln.first_of("Mary Ann Qin", known) == "Mary Ann"


def test_the_tick_is_offered_only_for_a_word_that_may_be_part_of_the_first_name():
    tree = built([P(1, "Mary Ann", ("Mary Ann", 1, 1, 1), "Founder"), P(2, "Bob Qin", ("Bob Qin", 2, 2, 0), "Born"),
                  P(3, "Cid Hopkins", ("Cid Hopkins", 3, 3, 0)), P(4, "Dee Zork", ("Dee Zork", 4, 4, 1)),
                  P(5, "Eli Zork", ("Eli Zork", 5, 5, 0)), P(6, "Fay", ("Fay", 6, 6, 1))])
    monkey = {p.name: tln.guessed_last_name(tree, p) for p in tree.people}
    assert monkey == {"Mary Ann": "Ann", "Bob Qin": "" if "Qin" in ln.POOL else "Qin", "Cid Hopkins": "",
                      "Dee Zork": "", "Eli Zork": "", "Fay": ""}
    tree.record.whole.add("Mary Ann")
    assert tln.guessed_last_name(tree, tree.by_id[1]) == "Ann", "still offered, to tick it again"


def test_the_record_keeps_whole_and_given_lines_and_older_files_read_as_before():
    rec = ln.Record("mother", used=["Ali"], other=["future\tline"], whole={"Mary Ann"}, given={("Cid Wan", 3, -4, 0)})
    data = ln.render(rec)
    assert b"whole\tMary Ann\n" in data and b"given\tCid Wan\t3\t-4\tM\n" in data
    assert ln.parse(data) == rec
    assert ln.parse(b"VF1 LAST NAMES v1\nwhole\tMary\ngiven\tCid\t3\n").other == ["whole\tMary", "given\tCid\t3"]


def test_a_last_name_the_player_gave_stays_theirs_when_their_look_changes():
    """Codex, on this change: a "given" line holds the look its person had; the game's own outfits tell nobody."""
    tree = family("Cid Wan", rec=ln.Record("father", given={("Cid Wan", 3, 40, 0)}))      # another outfit
    assert tln.given_people(tree) == {3}
    keys = [("Cid Wan", 3, 3, 0), ("Cid Wan", 9, 9, 0), ("Cid Wan", 9, 9, 1), ("Dee", 1, 1, 1)]
    for line, whose in ((("Cid Wan", 3, 3, 0), keys[0]), (("Cid Wan", 3, 40, 0), keys[0]),
                        (("Cid Wan", 40, 9, 0), keys[1]), (("Cid Wan", 9, 40, 1), keys[2])):
        assert ln.Record(given={line}).given_of(keys) == {whose}, line
    assert ln.Record(given={("Cid Wan", 5, 5, 0), ("Eve", 1, 1, 1)}).given_of(keys) == set(), "which one is not known"
    both = ln.Record(given={("Cid Wan", 9, 9, 0), ("Cid Wan", 5, 5, 0)})
    assert both.given_of(keys[:2]) == set(keys[:2]), "one is his exact line, so the other's is his namesake's"


def test_a_numeral_stays_after_a_last_name_given_to_a_two_word_first_name():
    tree = built([P(1, "Mary Ann II", ("Mary Ann II", 1, 1, 1), "Founder"), P(2, "Bob II", ("Bob II", 2, 2, 0)),
                  P(3, "Cid", ("Cid", 3, 3, 0))], rec=ln.Record(whole={"Mary Ann"}))
    assert [tree.new_name(p, "Qin") for p in tree.people] == ["Mary Ann Qin II", "Bob Qin II", "Cid Qin"]
    assert tree.new_name(tree.by_id[3], "") == "Cid"


def test_the_orders():
    people = [P(1, "Zed Ali", ("Zed Ali", 1, 1, 0), "Founder", years=20), P(2, "ann IX", None, "Born", 1, years=70),
              P(3, "Ann II", None, "Born", 1), P(4, "Ann Bo", None, "Adopted", adopted=True, years=70)]

    def order(sort):
        return [p.pid for p in tln.sorted_people(people, sort)]
    assert order("tree") == [1, 2, 3, 4]
    assert order("name") == [3, 2, 4, 1], "II before IX, a last name after them, Z last"
    assert order("arrived") == [1, 4, 2, 3]
    assert order("age") == [2, 4, 1, 3], "the oldest first; an unknown age last"


# ---------------------------------------------------------------------------------------------- the files
def lines_of(report, status="NOTE"):
    return [f"{x}" for x in getattr(report, "items", getattr(report, "lines", [])) if status in f"{x}"]


def give(where, names, **kw):
    return ln.give_last_names(where, 1, names, processes=Processes(), now=NOW, everyone=True, **kw)


def test_check_saves_and_logs_lists_the_wrong_last_names(folder):
    assert tln.check_wrong(folder, 1) == [], "no Last Names file: the family does not use last names"
    n = {p.name: p.key for p in tln.load(folder, 1).people}
    give(folder, {n["Bob"]: "Bob Qin", n["Cid"]: "Cid Wan", n["Dee"]: "Dee Qin", n["Gus"]: "Gus Wan"}, rule="father")
    found = dict(tln.check_wrong(folder, 1))
    assert "Cid Wan" in found and "Dee Qin" not in found and found["Cid Wan"].names == ("Qin",)
    assert "Gus Wan" in found, "his father's right name is Qin"
    text = lt.check(folder, 1).text
    assert "last name(s) are not what the rules give" in text and "Cid Wan (the rule gives Qin)" in text
    # the player gave it: right, and it follows a later rename
    keys = {p.name: p.key for p in tln.load(folder, 1).people}
    give(folder, {}, given={keys["Cid Wan"]})
    assert "Cid Wan" not in dict(tln.check_wrong(folder, 1)) and "Gus Wan" not in dict(tln.check_wrong(folder, 1))
    give(folder, {keys["Cid Wan"]: "Cid Zork"})
    assert ("Cid Zork", *keys["Cid Wan"][1:]) in ln.read(folder, 1).given


# ---------------------------------------------------------------------------------------------- the window
def pid(dialog, name):
    return next(p.pid for p, *_ in dialog._vf1_rows["rows"] if p.name == name)


def label(dialog, name):
    return dialog._vf1_rows["labels"][pid(dialog, name)]


def test_the_window_highlights_marks_and_fixes(window):
    import vf1_patcher_gui as gui
    assert str(label(window, "Ann").cget("background")) == gui.NO_LAST_NAME_BACKGROUND, "no last name yet"
    assert str(label(window, "Kit Lyons").cget("background")) != gui.NO_LAST_NAME_BACKGROUND
    # Kit has a last name her father's rule does not give (he has none); Hal, adopted, lacks the family's
    assert "the rule gives none" in window._vf1_rows["marks"][pid(window, "Kit Lyons")].get()
    assert window._vf1_wrong_var.get().startswith("2 last name(s)")
    assert "the rule gives Hopkins" in window._vf1_rows["marks"][pid(window, "Hal")].get()
    var(window, "Bob").set("Qin")
    assert boxes(window)["Kit Lyons"] == "Qin", "the rules fill her box in"
    assert window._vf1_wrong_var.get() == "" and str(window._vf1_fix_button.cget("state")) == "disabled"
    assert str(label(window, "Bob").cget("background")) != gui.NO_LAST_NAME_BACKGROUND
    var(window, "Cid").set("Wan")
    assert window._vf1_rows["marks"][pid(window, "Cid")].get() == "", "typed: the player's own"


def test_fix_wrong_last_names_leaves_the_players_own(window):
    before = files(window._save)
    window._vf1_fix_wrong()
    assert boxes(window)["Kit Lyons"] == "" and is_red_bold(window, "Kit Lyons")
    assert window._vf1_wrong_var.get() == ""
    assert files(window._save) == before, "nothing is written until Save"


def test_none_for_all_and_suggest(window):
    window._vf1_suggest()
    got = boxes(window)
    assert got["Ann"] == "Hopkins" and got["Cid"] == got["Bob"] and all(got.values())
    window._vf1_none_for_all()
    assert not any(boxes(window).values()) and window._vf1_wrong_var.get() == ""


def test_sort_by_moves_the_rows_and_is_remembered(window, app):
    state = window._vf1_rows
    var(window, "Fay").set("Wan")

    def shown():
        rows = sorted((int(state["labels"][p.pid].grid_info()["row"]), p.name) for p, *_ in state["rows"])
        for p, *_ in state["rows"]:
            assert len({w.grid_info()["row"] for w in state["widgets"][p.pid]}) == 1, "a row moves whole"
        return [name for _r, name in rows]
    first = shown()
    window._vf1_sort_var.set("Alphabetical (first name, then last name)")
    assert shown() == sorted(first) and boxes(window)["Fay"] == "Wan"
    window.destroy()
    again = app._show_last_names_dialog(app._save_folders()[1])
    assert again._vf1_sort_var.get().startswith("Alphabetical")
    again.destroy()


def test_is_a_last_name_tick_and_save(window, monkeypatch):
    assert pid(window, "Kit Lyons") not in window._vf1_rows["ticks"], "a last name of the list: no question"
    monkeypatch.setattr(ln, "POOL", tuple(n for n in ln.POOL if n != "Lyons"))
    window._vf1_choose(0)
    state = window._vf1_rows
    kit = pid(window, "Kit Lyons")
    tick = state["ticks"][kit]
    assert tick.get() is True
    tick.set(False)
    window._vf1_one_name(state["tree"].by_id[kit], tick)
    assert boxes(window)["Kit Lyons"] == "" and not is_red_bold(window, "Kit Lyons"), "no rename: her name as it is"
    assert "none" not in state["marks"][kit].get()
    var(window, "Fay").set("Wan")
    window._vf1_start()
    rec = ln.read(window._save, 1)
    assert rec.whole == {"Kit Lyons"} and {key[0] for key in rec.given} == {"Fay Wan"}
    assert window._vf1_rows["ticks"][pid(window, "Kit Lyons")].get() is False
    log = "".join(p.read_text("utf-8") for p in window._save.rglob("Family History*.txt"))
    assert "One first name: Kit Lyons" in log


def test_the_tick_reads_a_namesake_with_a_numeral_the_same_way(window, monkeypatch):
    """Codex, on this change: "Fay Zork II" kept the box of the name as it was read before, so Save renamed her."""
    before = window._vf1_rows["tree"]
    kit, fay = pid(window, "Kit Lyons"), pid(window, "Fay")
    monkeypatch.setattr(ln, "POOL", tuple(n for n in ln.POOL if n != "Lyons"))
    people = [dataclasses.replace(p, name="Kit Lyons II") if p.pid == fay else p for p in before.people]
    window._vf1_rows["tree"] = tree = dataclasses.replace(before, people=people)
    var(window, "Fay").set("Lyons")
    tick = window._vf1_rows["ticks"].setdefault(kit, tln_tick(window))
    tick.set(False)
    window._vf1_one_name(tree.by_id[kit], tick)
    var_of = {p.pid: v for p, v, *_ in window._vf1_rows["rows"]}
    assert var_of[kit].get() == "" and var_of[fay].get() == "", "both are one first name now"


def tln_tick(window):
    import tkinter as tk
    return tk.BooleanVar(window, value=True)


def test_names_the_player_gave_are_still_theirs_when_the_window_opens_again(window):
    var(window, "Fay").set("Wan")
    window._vf1_start()
    window._vf1_choose(0)
    assert pid(window, "Fay Wan") in window._vf1_rows["given"]


def test_a_given_line_kept_with_an_older_look_follows_a_rename():
    """Codex, on this change: a rename looked the line up by its old look, so the name given was "wrong" after it."""
    keys = {("Cid Wan", 3, 3, 0), ("Cid Wan", 9, 9, 0), ("Dee", 1, 1, 1)}
    given = {("Cid Wan", 3, 40, 0), ("Dee", 1, 1, 1), ("Gone", 5, 5, 0)}
    got = ln.carry_given(given, {("Cid Wan", 3, 3, 0): "Cid Wan II"}, lambda: keys)
    assert got == {("Cid Wan II", 3, 3, 0), ("Dee", 1, 1, 1), ("Gone", 5, 5, 0)}
    assert ln.carry_given(given, {("Cid Wan", 9, 9, 0): "Cid Wan II"}, lambda: keys) == given, "his namesake's rename"
    assert ln.carry_given(given, {}, lambda: 1 / 0) == given, "nobody renamed: the tree is not read"


def test_a_rename_on_disk_finds_the_line_of_an_older_look(folder):
    who = next(m for m in ln.family_members(folder, 1) if " " not in m.name)
    name, head, body, sex = who.key
    ln.write(folder, 1, ln.Record("father", given={(name, head, body + 1, sex)}))
    ln.give_last_names(folder, 1, {who.key: f"{name} Wan"}, processes=Processes(), now=NOW)
    assert ln.read(folder, 1).given == {(f"{name} Wan", head, body, sex)}
