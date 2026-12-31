"""Random last names, the rules' autofill and By generation in the Last Names window (patcher/vf1_tree_last_names.py
``assign``, ``generations``, ``earlier_last_names``; vf1_last_names.give_last_names with ``everyone``).

The owner (2026-12-07): "add a button to automatically give a random last name to everyone in the house and previous
generations (follows the set rules) and retroactively give the entire family tree last names too", "if i set one last
name. everyone else's autofills", "i would also like to pick last names per generation, 1-30" and "yeah, and for every
individual in that generation". Every test works on the two-generation family of test_tree_last_names (Ann the founder
and Bob, both dead; their children Cid and Dee; Cid's wife Fay; their son Gus, Hal adopted and Kit Lyons) built in
tmp_path, or on a family tree built in memory; no real save, game or process is touched.
"""
from __future__ import annotations

import pytest

import vf1_last_names as ln
import vf1_save as vs
import vf1_text
import vf1_tree_last_names as tln
from test_tree_last_names import HISTORY, folder, two_generations  # noqa: F401

P = tln.TreePerson


def by_name(tree: tln.Tree) -> dict[str, tln.TreePerson]:
    return {p.name: p for p in tree.people}


def named(tree: tln.Tree, lasts: dict[int, str]) -> dict[str, str]:
    return {tree.by_id[pid].name: last for pid, last in lasts.items()}


def built(people: list[tln.TreePerson], family: str = "Hopkins", rec: ln.Record | None = None) -> tln.Tree:
    numbers = tln.generations(people)
    for p in people:
        p.generation = numbers[p.pid]
    return tln.Tree(family, rec or ln.Record(), people)


def three_families() -> tln.Tree:
    """Ann (founder) + Bob (married in); their children Cid and Dee; Cid + Eve (married in), Dee + Fox (married in);
    Cid's son Gus, Dee's daughter Ivy; Gus + Kim (married in) and their son Jon."""
    def p(pid, name, sex, how="", father=None, mother=None, partners=(), alive=True):
        return P(pid, name, (name, pid, pid, sex), how, father, mother, False, alive, "" if alive else "died", 30,
                 partners)
    return built([
        p(1, "Ann", 1, "Founder", partners=(2,), alive=False), p(2, "Bob", 0, "Married in", partners=(1,), alive=False),
        p(3, "Cid", 0, "Born", 2, 1, (4,)), p(4, "Eve", 1, "Married in", partners=(3,)),
        p(5, "Dee", 1, "Born", 2, 1, (6,)), p(6, "Fox", 0, "Married in", partners=(5,)),
        p(7, "Gus", 0, "Born", 3, 4, (10,)), p(8, "Ivy", 1, "Born", 6, 5),
        p(9, "Jon", 0, "Born", 7, 10), p(10, "Kim", 1, "Married in", partners=(7,)),
    ])


# ---------------------------------------------------------------------------------------------- generations
def test_generation_numbers_founders_married_in_and_mixed_parents():
    tree = three_families()
    g = {p.name: p.generation for p in tree.people}
    assert g == {"Ann": 1, "Bob": 1, "Cid": 2, "Eve": 2, "Dee": 2, "Fox": 2, "Gus": 3, "Ivy": 3, "Jon": 4, "Kim": 3}
    # parents of different generations: the later (higher) one's + 1
    mixed = built([P(1, "Ann", ("Ann", 1, 1, 1), "Founder", partners=(2,)),
                   P(2, "Bob", ("Bob", 2, 2, 0), "Married in", partners=(1,)),
                   P(3, "Cid", ("Cid", 3, 3, 0), "Born", 2, 1),
                   P(4, "Dan", ("Dan", 4, 4, 0), "Born", 3, None),
                   P(5, "Eli", ("Eli", 5, 5, 0), "Born", 4, 1)])
    assert {p.name: p.generation for p in mixed.people} == {"Ann": 1, "Bob": 1, "Cid": 2, "Dan": 3, "Eli": 4}


def test_the_saved_family_is_numbered_and_its_generations_listed(folder):
    tree = tln.load(folder, 1)
    g = {p.name: p.generation for p in tree.people}
    assert g["Ann"] == g["Bob"] == 1 and g["Cid"] == g["Dee"] == g["Fay"] == 2
    assert g["Gus"] == g["Hal"] == g["Kit Lyons"] == 3
    assert [p.name for p in tree.in_generation(2)] == [p.name for p in tree.people if p.generation == 2]
    assert "generation 1" in by_name(tree)["Ann"].label() and "died at" in by_name(tree)["Ann"].label()


# ---------------------------------------------------------------------------------------------- Random last names
def test_missing_leaves_a_last_name_alone_and_everyone_replaces_it(folder):
    tree = tln.load(folder, 1)
    kit = by_name(tree)["Kit Lyons"]
    missing = tln.random_targets(tree, "missing")
    assert kit.pid not in missing and len(missing) == len(tree.people) - 1
    found = tln.assign(tree, missing, mode="random", families=True, seed=7)
    assert kit.pid not in found.lasts
    everyone = tln.random_targets(tree, "everyone")
    found = tln.assign(tree, everyone, mode="random", families=True, seed=7)
    assert kit.pid in found.lasts, "everyone: her last name is replaced too"
    assert set(found.lasts) == {p.pid for p in tree.people}, "the dead included: Ann and Bob too"


def test_each_family_shares_a_name_children_following_their_parents_new_names(folder):
    tree = tln.load(folder, 1)
    n = by_name(tree)
    found = tln.assign(tree, tln.random_targets(tree, "everyone"), mode="random", families=True, seed=11)
    last = named(tree, found.lasts)
    assert last["Ann"] in ln.POOL and last["Bob"] in ln.POOL and last["Fay"] in ln.POOL, "roots draw from the list"
    assert last["Ann"] != last["Bob"], "a name no one else has is preferred"
    assert last["Cid"] == last["Dee"] == last["Bob"], "from the father (the family's rule), his NEW name"
    assert last["Gus"] == last["Kit Lyons"] == last["Cid"]
    assert last["Hal"] == last["Cid"], "adopted: the family's last name, as a child of the couple would take"
    assert n["Ann"].pid in found.lasts and n["Bob"].pid in found.lasts


def test_children_follow_the_familys_rule_and_their_parents_own_rules(folder):
    tree = tln.load(folder, 1)
    n = by_name(tree)
    mother = tln.Tree(tree.family, ln.Record(rule="mother"), tree.people)
    last = named(mother, tln.assign(mother, tln.random_targets(mother, "everyone"), mode="random", seed=3).lasts)
    assert last["Cid"] == last["Ann"] and last["Gus"] == last["Fay"], "the family's rule: from the mother"
    own = tln.Tree(tree.family, ln.Record(own={n["Cid"].key: "father"}, rule="mother"), tree.people)
    last = named(own, tln.assign(own, tln.random_targets(own, "everyone"), mode="random", seed=3).lasts)
    assert last["Gus"] == last["Cid"], "a parent's own rule wins over the family's"
    # parents whose own rules disagree: a fair coin for the child, the same for the same seed
    coin = tln.Tree(tree.family, ln.Record(own={n["Cid"].key: "father", n["Fay"].key: "mother"}), tree.people)
    picks = set()
    for seed in range(1, 40):
        last = named(coin, tln.assign(coin, tln.random_targets(coin, "everyone"), mode="random", seed=seed).lasts)
        assert last["Gus"] in (last["Cid"], last["Fay"])
        picks.add("father" if last["Gus"] == last["Cid"] else "mother")
        again = named(coin, tln.assign(coin, tln.random_targets(coin, "everyone"), mode="random", seed=seed).lasts)
        assert again == last
    assert picks == {"father", "mother"}, "both sides of the coin come up"


def test_fully_random_per_person(folder):
    tree = tln.load(folder, 1)
    last = named(tree, tln.assign(tree, tln.random_targets(tree, "everyone"), mode="random", families=False,
                                  seed=5).lasts)
    assert all(v in ln.POOL for v in last.values()) and len(set(last.values())) == len(last), "each their own"


def test_the_same_seed_gives_the_same_names_and_reroll_others(folder):
    tree = tln.load(folder, 1)
    targets = tln.random_targets(tree, "everyone")
    one = tln.assign(tree, targets, mode="random", seed=1234).lasts
    assert tln.assign(tln.load(folder, 1), targets, mode="random", seed=1234).lasts == one
    assert tln.assign(tree, targets, mode="random", seed=4321).lasts != one
    assert len({tln.random_seed() for _ in range(5)}) > 1, "Reroll: a fresh seed"


def test_names_that_do_not_fit_and_unknown_looks_are_listed_never_skipped_silently():
    long = "W" * (vf1_text.NAME_BOX_BYTES - 2)
    tree = built([P(1, long, (long, 1, 1, 1), "Founder", partners=(2,)),
                  P(2, "Bob", None, "Married in", partners=(1,)),
                  P(3, "Cid", ("Cid", 3, 3, 0), "Born", 2, 1)])
    found = tln.assign(tree, {1, 2, 3}, mode="random", seed=9)
    assert "fits" in found.unfit[1]
    assert "looks are not known" in found.unfit[2]
    assert 3 in found.unfit, "no parent with a last name: listed too"


def test_an_earlier_record_of_a_living_person_is_found_for_the_question():
    tree = built([P(1, "Ann", ("Ann", 1, 1, 1), "Founder", alive=True),
                  P(2, "Ann Quinn", ("Ann Quinn", 1, 1, 1), "Founder", alive=False, gone="died")])
    assert tln.earlier_last_names(tree) == {1: ["Quinn"]}


def test_a_married_in_spouse_draws_a_name_nobody_in_the_family_has(monkeypatch):
    """The Virtual Villagers patcher's arrivals (src/vv_last_names.py): "their own new last name ... one no living
    villager has, from the game's list"; here nobody else in the family, nor the family's own name, as vf1last.dll's
    FromPoolFresh."""
    def people(kit_last):
        return built([P(1, "Ann Ali", ("Ann Ali", 1, 1, 1), "Founder", partners=(2,)),
                      P(2, "Bob", ("Bob", 2, 2, 0), "Married in", partners=(1,)),
                      P(3, f"Kit {kit_last}", (f"Kit {kit_last}", 3, 3, 1), "Born", 2, 1)], family="Ali")
    monkeypatch.setattr(ln, "POOL", ("Ali", "Qin", "Wan"))
    for seed in range(1, 30):
        for mode in ("rule", "random"):
            tree = people("Qin")
            found = tln.assign(tree, {2}, mode=mode, seed=seed)
            assert found.lasts[2] == "Wan", (seed, mode, "never the family's name nor Kit's")
    assert all(tln.assign(people("Wan"), {2}, seed=s).lasts[2] == "Qin" for s in range(1, 30))
    # every name taken: any name that fits, as before
    both = built([P(1, "Ann Ali", ("Ann Ali", 1, 1, 1), "Founder", partners=(2,)),
                  P(2, "Bob", ("Bob", 2, 2, 0), "Married in", partners=(1,)),
                  P(3, "Kit Qin", ("Kit Qin", 3, 3, 1), "Born", 2, 1),
                  P(4, "Lu Wan", ("Lu Wan", 4, 4, 1), "Born", 2, 1)], family="Ali")
    assert {tln.assign(both, {2}, seed=s).lasts[2] for s in range(1, 40)} <= {"Ali", "Qin", "Wan"}


def test_repair_keeps_its_fill_only_default(folder):
    found = tln.suggest(folder, 1)
    assert ("Kit Lyons", 25, 26, 1) not in found.renamed and found.kept == 1
    assert {k[0]: v for k, v in found.renamed.items()}["Ann"] == "Ann Hopkins", "the founder: the family's name"


# ---------------------------------------------------------------------------------------------- Repair re-check
def four_generations(family: str) -> bytes:
    """two_generations, two more generations on: Gus (the heir) and Ivy (married in) with Jon and Lea; Jon and Mae
    (married in) with Ned. Fay and Lea have died; Ann and Bob are long dead."""
    import struct
    import vf1_log_tools as lt
    from test_last_names import payload_offset, put_peep, put_villager
    from test_tree_last_names import peep_index
    buf = bytearray(two_generations(family))
    put_villager(buf, 1, "Fay", 1, 15, 16, 70, health=0)
    put_villager(buf, 7, "Ivy", 1, 31, 32, 30)
    put_villager(buf, 8, "Jon", 0, 33, 34, 12, parents=(b"Gus", 21, 22, b"Ivy", 31, 32))
    put_villager(buf, 9, "Lea", 1, 35, 36, 9, health=0, parents=(b"Gus", 21, 22, b"Ivy", 31, 32))
    put_villager(buf, 10, "Mae", 1, 37, 38, 12)
    put_villager(buf, 11, "Ned", 0, 39, 40, 1, parents=(b"Jon", 33, 34, b"Mae", 37, 38))
    put_peep(buf, 2, 0, "Gus", 0, 21, 22, 2)
    peep_index(buf, 2, 0, 0)                            # the heir: child 0 of the record before
    put_peep(buf, 2, 1, "Ivy", 1, 31, 32, 7)
    put_peep(buf, 2, 2, "Jon", 0, 33, 34, 8)
    put_peep(buf, 2, 3, "Lea", 1, 35, 36, 9)
    put_peep(buf, 3, 0, "Jon", 0, 33, 34, 8)
    peep_index(buf, 3, 0, 0)
    put_peep(buf, 3, 1, "Mae", 1, 37, 38, 10)
    put_peep(buf, 3, 2, "Ned", 0, 39, 40, 11)
    for slot in range(12):
        state = payload_offset(vs.GS_VILLAGERS) + slot * vs.VILLAGER_RECORD + lt.STATE_AT
        for off, _what, low, _high in lt.RANGES:
            if struct.unpack_from("<i", buf, state + off)[0] < low:
                struct.pack_into("<i", buf, state + off, low)
    return bytes(buf)


@pytest.mark.parametrize("family", ["Hopkins", "Featherstonehaughs"])
def test_repair_then_the_check_finds_nothing_in_a_many_generation_family(tmp_path, family):
    """The owner's VF2 report (2026-12-07): Repair Saves & Logs' "Give last names to everyone in the family tree"
    failed with "After repairing, the check still finds: ...". In Virtual Families 1 the check and the repair share one
    definition (vf1_tree_last_names.suggest, read back through vf1_log_tools.check): four generations, married-in
    spouses, the dead, a relative only the Family Tree Maker remembers, long names in the Names file: after the
    repair, nobody is offered again."""
    import json
    import vf1_genealogy as gen
    import vf1_log_tools as lt
    import vf1_tree_memory as tm
    from test_tree_last_names import Processes, NOW
    where = tmp_path / "LDW" / "Virtual Families - Modded"
    where.mkdir(parents=True)
    save = four_generations(family)
    (where / "Virtual Families1.ldw").write_bytes(save)
    (where / "Virtual Families21.ldw").write_bytes(save)
    hist = where / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History"
    hist.mkdir(parents=True)
    (hist / "Family History 1.txt").write_bytes(HISTORY.encode("utf-8"))
    gen.load_village(where, slot=1, remember=True)            # the Family Tree Maker's memory of the family
    path = tm.tree_file(where, 1)
    data = json.loads(path.read_text("utf-8"))
    members = data["members"]
    fay = next(m for m in members["list"] if m["name"] == "Fay")
    members["list"].append(dict(fay, mid=members["next"], name="Eve", head=51, body=52, state="died", displaced=True,
                                seat=fay["seat"].split(".")[0] + ".p2#1", left_seen=fay["last_seen"]))
    members["next"] += 1
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    found = tln.suggest(where, 1)
    names = {k[0] for k in found.renamed}
    assert {"Ann", "Bob", "Fay", "Lea", "Ivy", "Mae", "Ned", "Eve"} <= names, (names, found.skipped)
    done = lt.repair(where, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == ["tree_last_names"]
    assert not [f for f in lt.check(where, 1).repairs if f.id == "tree_last_names"], "nothing offered again"
    again = tln.suggest(where, 1)
    assert again.renamed == {} and again.kept == len(tln.load(where, 1).people)


def test_a_living_only_rename_updates_the_family_tree_makers_files(folder):
    """The Last Names window's living-only rename (vf1_last_names.plan, not plan_everyone) changes the Family Tree
    Maker's tree and edits files too: its memory holds the living as well as the dead, so they never disagree."""
    import json
    import vf1_genealogy as gen
    import vf1_tree_memory as tm
    from test_tree_last_names import NOW, Processes
    path = tm.tree_file(folder, 1)
    path.unlink()
    gen.load_village(folder, slot=1, remember=True)            # the real memory: every member, living and dead
    data = json.loads(path.read_text("utf-8"))
    assert any(m["name"] == "Fay" for m in data["members"]["list"])
    data["edits"] = {"entries": {"Fay|15|16": {"colour": "blue"}}}
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    edits = path.parent / "Virtual Families 1 Family Tree Edits - Save 1.json"
    edits.write_text(json.dumps({"entries": {"Fay|15|16": {"x": 1}}}), encoding="utf-8")
    ln.give_last_names(folder, 1, {("Fay", 15, 16, 1): "Fay Quinn"}, processes=Processes(), now=NOW)
    after = json.loads(path.read_text("utf-8"))
    names = [m["name"] for m in after["members"]["list"]]
    assert "Fay Quinn" in names and "Fay" not in names
    assert set(after["edits"]["entries"]) == {"Fay Quinn|15|16"}
    assert set(json.loads(edits.read_text("utf-8"))["entries"]) == {"Fay Quinn|15|16"}
    village = gen.load_village(folder, slot=1, remember=True)
    assert not list(path.parent.glob("*earlier family*")), "still this family's tree"
    assert "Fay Quinn" in {p.name for p in village.people.values()} and "Fay" not in {
        p.name for p in village.people.values()}


# ---------------------------------------------------------------------------------------------- the window
from test_tools_tab import NoProcesses, app, documents, save, tk_root  # noqa: E402,F401


@pytest.fixture
def window(app, save, monkeypatch):
    import vf1_patcher_gui as gui
    from test_rename_family import options_bytes
    (save / "Virtual Families1.ldw").write_bytes(two_generations())
    (save / "Virtual Families0.ldw").write_bytes(options_bytes(["Hopkins", "", "", "", ""]))
    hist = save / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History"
    hist.mkdir(parents=True)
    (hist / "Family History 1.txt").write_bytes(HISTORY.encode("utf-8"))
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    monkeypatch.setattr(gui.messagebox, "askokcancel", lambda *a, **k: asked.append(a) or True)
    monkeypatch.setattr(ln.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_last_names_dialog(app._save_folders()[1])
    dialog._asked = asked
    dialog._save = save
    yield dialog
    if dialog.winfo_exists():
        dialog.destroy()


def boxes(dialog) -> dict[str, str]:
    state = dialog._vf1_rows
    return {p.name: state["vars"][p.pid].get() for p, *_ in state["rows"]}


def var(dialog, name):
    state = dialog._vf1_rows
    return next(state["vars"][p.pid] for p, *_ in state["rows"] if p.name == name)


def is_red_bold(dialog, name) -> bool:
    state = dialog._vf1_rows
    pid = next(p.pid for p, *_ in state["rows"] if p.name == name)
    label = state["labels"][pid]
    return str(label.cget("font")) == str(dialog._vf1_bold_font) and str(label.cget("foreground")) == "#c00000"


def files(where):
    return {p: p.read_bytes() for p in where.rglob("*") if p.is_file()}


def test_setting_one_name_autofills_the_descendants_and_keeps_typed_boxes(window):
    assert [p.name for p, *_ in window._vf1_rows["rows"]][:2] == ["Ann", "Bob"], "the dead are listed"
    var(window, "Gus").set("Wilde")                     # typed by hand first
    var(window, "Bob").set("Quinn")
    b = boxes(window)
    assert b["Cid"] == b["Dee"] == "Quinn", "his children, by the family's rule (from the father)"
    assert b["Gus"] == "Wilde", "a box typed by hand is never overwritten"
    assert b["Hal"] == b["Kit Lyons"] == "Wilde", "Gus's brother and sister share his (Virtual Villagers' with_siblings)"
    assert b["Fay"] == "" and b["Ann"] == "", "a spouse is not derived from the one set"
    assert is_red_bold(window, "Cid") and is_red_bold(window, "Bob") and not is_red_bold(window, "Fay")


def test_cancel_and_close_write_nothing(window):
    before = files(window._save)
    sub = window._vf1_random()
    sub._vf1_who.set("everyone")
    assert any(v for v in boxes(window).values())
    sub._vf1_cancel()
    assert boxes(window)["Kit Lyons"] == "Lyons" and boxes(window)["Ann"] == "", "the boxes are put back"
    var(window, "Bob").set("Quinn")
    window.destroy()
    assert files(window._save) == before


def test_random_last_names_preview_reroll_and_save_with_one_record(window):
    save = window._save
    sub = window._vf1_random()
    sub._vf1_families.set("family")
    sub._vf1_seed.set("77")
    first = boxes(window)
    assert first["Ann"] and first["Bob"] and first["Cid"] == first["Bob"] and first["Kit Lyons"] == "Lyons"
    assert is_red_bold(window, "Ann") and "people get a new last name" in sub._vf1_summary.get()
    sub._vf1_seed.set("78")
    assert boxes(window) != first, "another seed, other names"
    sub._vf1_seed.set("77")
    assert boxes(window) == first, "the same seed, the same names"
    sub._vf1_reroll()
    sub._vf1_seed.set("77")
    sub._vf1_use()
    var(window, "Dee").set("Wilde")                     # still editable before Save
    assert boxes(window)["Dee"] == boxes(window)["Cid"] == "Wilde", "her brother shares hers"
    window._vf1_start()
    data = vs.read_save(save / "Virtual Families1.ldw")
    g1 = data.family_records[0]
    assert g1.parent1.name == f"Ann {first['Ann']}" and g1.parent2.name == f"Bob {first['Bob']}", "the dead renamed"
    assert data.villagers[4].name == "Dee Wilde" and data.villagers[0].name == "Cid Wilde"
    log = (save / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt")
    text = log.read_bytes().decode("utf-8")
    assert text.count("] Last names given") == 1 and "  How: Random last names (Last Names window)" in text
    assert f"  Name: Ann {first['Ann']}\r\n" in text, "the log keeps matching the save"
    assert window._vf1_rows["rows"][0][0].name == f"Ann {first['Ann']}"
    backups = list((save / "Backups").iterdir())
    assert len(backups) == 1 and backups[0].name.endswith("Before Names")


def test_by_generation_sets_a_generation_and_the_next_ones_follow(window):
    var(window, "Kit Lyons").set("Beck")                # typed by hand
    window._vf1_generation_var.set("2")
    window._vf1_show_generation()
    listed = [p.name for p, _button in window._vf1_generation_rows["rows"]]
    assert sorted(listed) == ["Cid", "Dee", "Fay"]
    window._vf1_whole_var.set("Sterling")
    window._vf1_set_generation()
    b = boxes(window)
    assert b["Cid"] == b["Dee"] == b["Fay"] == "Sterling"
    assert b["Gus"] == b["Hal"] == "Beck", "Kit's brothers share hers"
    assert b["Kit Lyons"] == "Beck", "a box typed by hand is kept"
    assert b["Ann"] == b["Bob"] == "", "earlier generations are not touched"
    assert is_red_bold(window, "Gus")
    window._vf1_random_generation()
    b2 = boxes(window)
    assert b2["Cid"] == b2["Dee"] == b2["Fay"] in ln.POOL and b2["Gus"] == "Beck"


def test_by_generation_the_generations_after_it_follow(window):
    window._vf1_generation_var.set("2")
    window._vf1_whole_var.set("Sterling")
    window._vf1_set_generation()
    b = boxes(window)
    assert b["Gus"] == b["Hal"] == b["Kit Lyons"] == "Sterling", "generation 3 follows by the rules"


def test_by_generation_each_sibling_their_own_name_and_their_children_follow(app, save, monkeypatch):
    """Generation 2, two brothers and sisters set apart: each one's children follow their own parent."""
    import vf1_patcher_gui as gui
    from test_rename_family import options_bytes
    (save / "Virtual Families1.ldw").write_bytes(two_generations())
    (save / "Virtual Families0.ldw").write_bytes(options_bytes(["Hopkins", "", "", "", ""]))
    tree = three_families()
    monkeypatch.setattr(tln, "load", lambda where, slot: tree)
    monkeypatch.setattr(ln, "family_members", lambda where, slot: [])     # the tree in memory only
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
    dialog = app._show_last_names_dialog(app._save_folders()[1])
    try:
        dialog._vf1_generation_var.set("2")
        dialog._vf1_show_generation()
        rows = {p.name: p for p, _b in dialog._vf1_generation_rows["rows"]}
        assert sorted(rows) == ["Cid", "Dee", "Eve", "Fox"]
        var(dialog, "Cid").set("Beck")
        var(dialog, "Dee").set("Wilde")
        b = boxes(dialog)
        assert b["Gus"] == "Beck" and b["Jon"] == "Beck", "Cid's son and grandson follow Cid"
        assert b["Ivy"] == "", "Dee's daughter follows her father Fox (the family's rule), who has none yet"
        var(dialog, "Fox").set("Wilde")
        assert boxes(dialog)["Ivy"] == "Wilde"
        dialog._vf1_random_one(rows["Eve"])
        assert boxes(dialog)["Eve"] in ln.POOL and boxes(dialog)["Gus"] == "Beck", "Gus follows his father"
        assert boxes(dialog)["Ann"] == "" and boxes(dialog)["Bob"] == ""
    finally:
        dialog.destroy()
