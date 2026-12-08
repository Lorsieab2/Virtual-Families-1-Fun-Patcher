"""Skin Tones by generation (vf1_skin_tones.tree_tones, inherited_tone, set_tones(entries=..., created=...); the Skin
Tones window's By generation section).

The owner (2026-12-07): "and allow changing skin tones in the family tree. per generation like how last names will
work"; the VF chat for the owner (2026-12-08): a whole generation means EVERYONE in it, as last names do, so someone the
skin tones file keeps no tone for yet is given an entry made exactly the way the Skin Tones DLL finds people (the living
by villager slot, sex and stored name; anyone else by their Family Tree places, sex and stored name). Their born
children and grandchildren follow by the inheritance rule's middle; a tone set by hand is never changed; anyone who
cannot be matched safely is listed with the reason. Every save is the six-generation fixture save
(tests/fixtures/vf1_saves) in tmp_path with a tones file built byte by byte; no real save, game or process is touched.
That the DLL itself finds the entries made here is test_skin_tones.py's emulated
test_by_generations_new_entries_are_found_by_the_dll.
"""
from __future__ import annotations

import dataclasses

import pytest

import vf1_patcher_gui as gui
import vf1_save
import vf1_save_backup as sb
import vf1_skin_tones as sk
import vf1_tree_last_names as tree_names
import test_skin_tones_tool as tst
from test_skin_tones_window import app, snapshot, tk_root, walk  # noqa: F401
from test_rename_family import options_bytes

# Generation 1: Soonie (female, died) and Gregor (male, died); generation 2: their son Franco (left home). The file
# keeps a tone for each, not in the house (slot -1), at their Family Tree places (generation 1: parent 1, parent 2,
# child 1), as the game does for the departed it has seen. Nobody else outside the house has a tone yet.
DEPARTED = [tst.person(-1, 1, "Soonie", 5, 5, 10, head=33, body=37, gen=(1, 0), place=(0, 0)),
            tst.person(-1, 0, "Gregor", 2, 2, 11, head=34, body=18, gen=(1, 0), place=(1, 0)),
            tst.person(-1, 0, "Franco", 4, 4, 12, head=32, body=20, gen=(1, 0), place=(2, 0))]


def make_save(tmp_path, people=None):
    folder = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded (Fixture Copy)"
    folder.mkdir(parents=True)
    (folder / "Virtual Families0.ldw").write_bytes(options_bytes(["Lorsieab2", "", "", "", ""]))
    data = tst.fixture(tst.SIX_GEN)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    tones = sk.sidecar_path(folder, 1)
    tones.parent.mkdir(parents=True)
    tones.write_bytes(tst.build(data, tst.FAMILY + DEPARTED if people is None else people))
    logs = folder / tst.LOGS
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_bytes(b"Family: Lorsieab2 (Save 1)\r\n")
    return folder


@pytest.fixture
def save(tmp_path):
    return make_save(tmp_path)


def by_name(rows):
    return {r.person.name: r for r in rows}


def dll_finds(folder, row) -> int | None:
    """The tone the Skin Tones DLL's own lookups (SlotPerson for the living at home, TreePerson for each Family Tree
    place) find for ``row``'s person in the files on disk now, or None. Every place must agree."""
    save = vf1_save.parse_save((folder / "Virtual Families1.ldw").read_bytes())
    people = sk.read(sk.sidecar_path(folder, 1).read_bytes()).people
    family = sk.read_family(folder, 1)
    living = {m.slot: (m.gender, sk._stored_name(save.villagers[m.slot])) for m in family.members}
    if row.household:
        gender, stored = living[row.member.slot]
        k = sk.slot_entry(people, row.member.slot, gender, stored)
        return None if k is None else people[k].tone
    source = row.new if row.new is not None else people[row.entry]
    places = [at for at in sk.tree_places(save) if (at.gen, at.place) in source.places]
    assert places, row.person.name
    found = {sk.tree_entry(people, at, living) for at in places}
    assert len(found) == 1, (row.person.name, found)
    k = found.pop()
    return None if k is None else people[k].tone


def test_inherited_tone_is_the_head_rules_middle():
    assert sk.inherited_tone(3, 0) == 3 and sk.inherited_tone(0, 3) == 3, "one known parent: theirs"
    assert sk.inherited_tone(0, 0) is None, "neither known: the game would draw any tone"
    assert sk.inherited_tone(1, 10) == sk.tone_at((sk.rank(1) + sk.rank(10)) // 2)
    assert sk.inherited_tone(15, 15) == 15 and sk.inherited_tone(9, 9) == 9
    for f in sk.scale():
        for m in sk.scale():
            assert sk.inherited_tone(f, m) == sk.inherit(f, m, 99, 1, 0)


def test_everyone_is_listed_with_their_entry_or_the_one_the_dll_would_find(save):
    family, tree, rows = sk.tree_tones(save, 1)
    named = by_name(rows)
    assert len(rows) == len(tree.people)
    assert named["Soonie"].entry == 5 and named["Soonie"].tone == 5 and not named["Soonie"].household
    assert named["Soonie"].person.generation == 1 and named["Franco"].person.generation == 2
    assert named["Bengor"].household and named["Bengor"].entry == 0 and named["Bengor"].problem is None
    assert all(row.problem is None for row in rows), [(r.person.name, r.problem) for r in rows if r.problem]
    tilde = named["Tilde"]                      # at home, no tone yet: her villager slot, sex and stored name
    assert tilde.household and tilde.creatable and tilde.member.tone == sk.NONE
    assert (tilde.new.slot, tilde.new.sex, tilde.new.name, tilde.new.places) == (4, 1, b"Tilde", ())
    akone = named["Akone"]                      # dead, no tone yet: slot -1 and his Family Tree place
    assert akone.creatable and not akone.household
    assert (akone.new.slot, akone.new.sex, akone.new.name, akone.new.places) == (-1, 0, b"Akone", ((3, 1),))
    assert (akone.new.head, akone.new.body) == (1, 32)
    marcetto = named["Marcetto"]                # an heir: both places
    assert marcetto.new.places == ((1, 6), (2, 0))


def test_someone_at_home_whose_looks_changed_is_found_by_their_slot(save):
    """Vesta's body changed after the tree noted her (the tree keeps 22, the house 47): her Family Tree place names her
    villager slot, 11, where the DLL finds her (TreePerson's first step); she is given a slot entry, never a second,
    slot -1 one."""
    vesta = by_name(sk.tree_tones(save, 1)[2])["Vesta"]
    assert vesta.household and vesta.member.slot == 11 and vesta.problem is None
    assert (vesta.new.slot, vesta.new.name, vesta.new.body, vesta.new.places) == (11, b"Vesta", 47, ())


def test_anyone_who_cannot_be_matched_safely_says_why(tmp_path, monkeypatch):
    # Marcetto's two places held by two different people in the file: they cannot be told apart.
    split = tst.FAMILY + DEPARTED + [
        tst.person(-1, 0, "Marcetto", 6, 6, 20, head=17, body=43, gen=(1, 0), place=(6, 0)),
        tst.person(-1, 0, "Marcetto", 9, 9, 21, head=17, body=43, gen=(2, 0), place=(0, 0))]
    folder = make_save(tmp_path, split)
    rows = by_name(sk.tree_tones(folder, 1)[2])
    assert rows["Marcetto"].problem == sk.TWO_ENTRIES and not rows["Marcetto"].creatable
    # Someone only the patcher's own records remember: the game never looks them up.
    real = sk.tree_places
    monkeypatch.setattr(sk, "tree_places", lambda save: [at for at in real(save) if at.name != b"Akone"])
    rows = by_name(sk.tree_tones(folder, 1)[2])
    assert rows["Akone"].problem == sk.NOT_IN_TREE and rows["Akone"].new is None


def test_no_tones_file_grays_everyone_out(save):
    sk.sidecar_path(save, 1).unlink()
    _family, _tree, rows = sk.tree_tones(save, 1)
    assert rows and all(row.problem and row.member is None for row in rows)


def test_set_tones_sets_the_departed_by_entry_and_logs_it(save):
    family, _tree, rows = sk.tree_tones(save, 1)
    soonie = by_name(rows)["Soonie"]
    result = sk.set_tones(save, 1, {}, processes=tst.NoGame(), entries={soonie.entry: (soonie.member, 9)},
                          how="Skin Tones window, By generation")
    assert [c.new for c in result.changes] == [9]
    assert sk.read(sk.sidecar_path(save, 1).read_bytes()).people[5].tone == 9
    text = (save / tst.LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
    assert "  Name: Soonie\r\n" in text and "  New skin tone: Dark\r\n" in text
    assert "  How: Skin Tones window, By generation\r\n" in text
    assert sb.list_backups(save)[0].before_skin_tones


def test_created_entries_are_found_by_the_dlls_own_lookups(save):
    _family, _tree, rows = sk.tree_tones(save, 1)
    named = by_name(rows)
    picks = [(named["Akone"], 9), (named["Tilde"], 2), (named["Marcetto"], 15), (named["Vesta"], 7)]
    before_bytes = sk.sidecar_path(save, 1).read_bytes()
    before = sk.read(before_bytes)
    result = sk.set_tones(save, 1, {}, processes=tst.NoGame(), how="Skin Tones window, By generation",
                          created=[(row.new, row.member, tone) for row, tone in picks])
    assert [(c.member.name, c.old, c.new) for c in result.changes] == [
        ("Akone", sk.NONE, 9), ("Tilde", sk.NONE, 2), ("Marcetto", sk.NONE, 15), ("Vesta", sk.NONE, 7)]
    after_bytes = sk.sidecar_path(save, 1).read_bytes()
    after = sk.read(after_bytes)
    n = len(before.people)
    assert after.people[:n] == before.people, "every entry there before is left as it was"
    assert after_bytes[sk.HEADER:sk.HEADER + n * sk.ENTRY] == before_bytes[sk.HEADER:sk.HEADER + n * sk.ENTRY]
    added = after.people[n:]
    assert [(e.tone, e.birth) for e in added] == [(9, 9), (2, 2), (15, 15), (7, 7)], "first given: the birth tone too"
    assert [e.person for e in added] == [13, 14, 15, 16], "each new person has their own number, after the last one"
    assert (after.save_hash, after.save_size) == (before.save_hash, before.save_size), "the save is not changed"
    for row, tone in picks:
        assert dll_finds(save, row) == tone, row.person.name
    assert after_bytes[sk.HEADER + n * sk.ENTRY:-8] == b"".join(sk.pack_person(p) for p in added)
    text = (save / tst.LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
    assert "  Name: Akone\r\n" in text and "  Old skin tone: (none)\r\n" in text, "a first tone: as vf1logs logs it"
    # the same people again: the file has an entry for them now, so nothing is added twice
    with pytest.raises(sk.SkinToneError, match="since the window was opened"):
        sk.set_tones(save, 1, {}, processes=tst.NoGame(), created=[(picks[0][0].new, picks[0][0].member, 3)])
    with pytest.raises(sk.SkinToneError, match="since the window was opened"):
        sk.set_tones(save, 1, {}, processes=tst.NoGame(), created=[(picks[1][0].new, picks[1][0].member, 3)])
    assert sk.sidecar_path(save, 1).read_bytes() == after_bytes


def test_a_full_file_adds_nobody(tmp_path):
    filler = [tst.person(-1, 0, f"Filler{k}", 3, 3, 100 + k, gen=(0, 0)) for k in range(sk.MAX_ENTRIES - 8)]
    folder = make_save(tmp_path, tst.FAMILY + DEPARTED + filler)
    family, _tree, rows = sk.tree_tones(folder, 1)
    assert len(family.tones.people) == sk.MAX_ENTRIES
    row = by_name(rows)["Akone"]
    with pytest.raises(sk.SkinToneError, match="full"):
        sk.edited(family.data, family, {}, None, [(row.new, row.member, 4)])


def test_the_window_alone_still_logs_as_before(save):
    result = sk.set_tones(save, 1, {0: 8}, processes=tst.NoGame())
    assert [c.new for c in result.changes] == [8]
    text = (save / tst.LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
    assert "  Age: 41\r\n" in text and "  How: Skin Tones window\r\n" in text and "(none)" not in text


def tone_texts(dialog):
    state = dialog._vf1_state
    return {r.person.name: state["vars"][r.person.pid].get() for r in state["tree_rows"] if r.person.pid in state["vars"]}


def is_red_bold(dialog, name):
    state = dialog._vf1_state
    pid = next(r.person.pid for r in state["tree_rows"] if r.person.name == name)
    labels = list(state["labels"].get(pid, []))
    row = next(r for r in state["tree_rows"] if r.person.pid == pid)
    if row.household and ("slot", row.member.slot) in state["labels"]:
        labels.append(state["labels"][("slot", row.member.slot)])
    return bool(labels) and all(str(w.cget("font")) == str(dialog._vf1_bold_font)
                                and str(w.cget("foreground")) == "#c00000" for w in labels)


def test_a_generation_set_covers_everyone_flows_down_and_apply_writes_them_all(app, save, monkeypatch):
    dialog = app.skin_tones()
    try:
        dialog._vf1_generation_var.set("2")
        dialog._vf1_show_generation()
        two = dialog._vf1_generation_rows()
        assert {"Franco", "Basilia", "Marcetto", "Katiana"} <= {r.person.name for r in two}
        assert tone_texts(dialog)["Basilia"] == sk.NOT_SET_LABEL, "no tone kept yet: shown as not set"
        dialog._vf1_whole_var.set("S9 Dark")
        dialog._vf1_set_generation()
        t = tone_texts(dialog)
        assert all(t[r.person.name] == "S9 Dark" for r in two), "everyone in the generation, kept tone or not"
        state = dialog._vf1_state
        marcetto, katiana = by_name(two)["Marcetto"].person.pid, by_name(two)["Katiana"].person.pid
        kids = [r for r in state["tree_rows"] if {r.person.father, r.person.mother} == {marcetto, katiana}
                and not r.person.adopted]
        assert {"Lilette", "Pennania", "Comet"} <= {k.person.name for k in kids}
        assert all(t[k.person.name] == "S9 Dark" for k in kids), "their children follow, with a tone kept or not"
        assert t["Akone"] == sk.NOT_SET_LABEL, "a married-in spouse is not touched"
        assert t["Vesta"] == "S9 Dark", "down the line to the house: Vesta, her father unknown"
        son = sk.tone_label(sk.inherited_tone(3, 9))
        assert t["Bengor"] == "S3 Light golden", "another family line is not touched"
        assert t["Soonie"] == "S5 Copper", "another generation is not touched"
        born = [r for r in state["tree_rows"] if r.household and r.person.generation == 7 and not r.person.adopted]
        assert {"Dico", "Tilde"} <= {r.person.name for r in born}
        assert [(r.person.name, t[r.person.name]) for r in born if t[r.person.name] != son] == [], \
            "and Vesta's children with Bengor, from his S3 and her S9"
        assert is_red_bold(dialog, "Marcetto") and is_red_bold(dialog, "Basilia") and is_red_bold(dialog, "Tilde")
        rows = {m.name: box for m, box in state["rows"]}
        assert rows["Vesta"] is not None and rows["Vesta"].get() == "S9 Dark", "at home with no tone yet: a box too"
        assert rows["Tilde"].get() == son
        assert str(dialog._vf1_apply_button.cget("state")) == "normal"
        asked = []
        monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
        shown = {row.person.pid: tone_texts(dialog)[row.person.name] for row in state["tree_rows"] if not row.problem}
        changed = [row for row in state["tree_rows"] if not row.problem
                   and sk.choice_value(shown[row.person.pid], sk.NONE) not in (None, row.member.tone)]
        dialog._vf1_start()
        assert "Franco (not in the house): S4 Light olive -> S9 Dark" in asked[0][1]
        assert "Basilia (not in the house, no tone kept yet): S9 Dark" in asked[0][1]
        assert f"Tilde (no tone kept yet): {son}" in asked[0][1]
        assert "Vesta (no tone kept yet): S9 Dark" in asked[0][1]
        assert f"Dico: Default/Base Game -> {son}" in asked[0][1]
        for row in changed:
            assert dll_finds(save, row) == sk.choice_value(shown[row.person.pid], sk.NONE), row.person.name
        text = (save / tst.LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
        assert text.count("] Appearance changed") == len(changed) and "How: Skin Tones window, By generation" in text
        assert sb.list_backups(save)[0].before_skin_tones
    finally:
        dialog.destroy()


def test_a_tone_set_by_hand_is_never_overwritten_and_each_person_has_their_own(app, save):
    dialog = app.skin_tones()
    try:
        dialog._vf1_generation_var.set("2")
        dialog._vf1_show_generation()
        dialog._vf1_generation_pick("Franco", "S1 Porcelain")          # by hand
        dialog._vf1_generation_pick("Basilia", "S3 Light golden")      # by hand, no tone kept yet
        dialog._vf1_generation_var.set("1")
        dialog._vf1_show_generation()
        dialog._vf1_generation_pick("Soonie", "S10 Ebony")             # one person of generation 1 on her own
        t = tone_texts(dialog)
        assert t["Soonie"] == "S10 Ebony" and t["Gregor"] == "S2 Fair"
        assert t["Franco"] == "S1 Porcelain" and t["Basilia"] == "S3 Light golden", "set by hand: autofill leaves it"
        assert t["Metro"] == sk.tone_label(sk.inherited_tone(2, 10)), "a brother the file keeps no tone for follows"
        dialog._vf1_whole_var.set("S6 Warm brown")
        dialog._vf1_set_generation()
        assert tone_texts(dialog)["Soonie"] == "S10 Ebony", "a whole-generation Set keeps a hand-set tone"
        assert tone_texts(dialog)["Gregor"] == "S6 Warm brown"
        assert tone_texts(dialog)["Franco"] == "S1 Porcelain" and tone_texts(dialog)["Basilia"] == "S3 Light golden"
        row = next(r for r in dialog._vf1_generation_rows() if r.person.name == "Gregor")
        dialog._vf1_random_one(row)
        assert tone_texts(dialog)["Gregor"] != "S6 Warm brown"
    finally:
        dialog.destroy()


def test_autofill_reaches_the_household(app, save):
    """Bengor's children (generation 7, in the house) follow a tone picked for him in By generation; the household
    list shows the same box."""
    dialog = app.skin_tones()
    try:
        dialog._vf1_generation_var.set("6")
        dialog._vf1_show_generation()
        dialog._vf1_generation_pick("Bengor", "S9 Dark")
        rows = {m.name: box for m, box in dialog._vf1_state["rows"]}
        assert rows["Bengor"].get() == "S9 Dark"
        assert rows["Dico"].get() == "S9 Dark" and rows["Pennella"].get() == "S9 Dark", "his children follow"
        assert rows["Tilde"].get() == "S9 Dark", "and a child with no tone yet"
        assert is_red_bold(dialog, "Dico")
    finally:
        dialog.destroy()


def test_close_writes_nothing(app, save):
    before = snapshot(save)
    dialog = app.skin_tones()
    dialog._vf1_generation_var.set("1")
    dialog._vf1_show_generation()
    dialog._vf1_random_generation()
    dialog.destroy()
    assert snapshot(save) == before


def adopt_francone(monkeypatch):
    """Francone (generation 7, at home) made an adopted child: the fixture save has none."""
    real_load = tree_names.load

    def adopted_load(folder, slot):
        tree = real_load(folder, slot)
        for p in tree.people:
            if p.name == "Francone":
                p.adopted = True
        return tree

    monkeypatch.setattr(tree_names, "load", adopted_load)


def test_every_generation_set_reaches_everyone_in_it_and_the_dll_finds_them_all(app, save, monkeypatch):
    """The owner's requirement: a whole-generation Set reaches EVERYONE in that generation. Each of the fixture's
    generations is Set to its own tone; afterwards every person the family tree knows, generation by generation, has an
    entry in the file with that tone, and the DLL's own lookups find it: the dead and gone (Soonie, Franco, Akone), the
    married-in spouses (Gregor, Katiana, Akone, Bingur, Brunolo, Bengor), an heir with two Family Tree places (Marcetto),
    the living with no tone yet (Vesta, Tilde), the twins (Tilde and Fabiana) and an adopted child (Francone, made
    adopted here: the fixture has none)."""
    adopt_francone(monkeypatch)
    _family, tree, rows = sk.tree_tones(save, 1)
    named = by_name(rows)
    assert all(r.problem is None for r in rows), [(r.person.name, r.problem) for r in rows if r.problem]
    kinds = {
        "dead": [r for r in rows if not r.person.alive],
        "married in": [r for r in rows if r.person.married_in],
        "adopted": [r for r in rows if r.person.adopted],
        "no tone yet": [r for r in rows if r.entry is None],
        "at home": [r for r in rows if r.household],
    }
    assert all(kinds.values()), {k: len(v) for k, v in kinds.items()}
    tilde, fabiana = named["Tilde"].person, named["Fabiana"].person
    assert (tilde.father, tilde.mother, tilde.years) == (fabiana.father, fabiana.mother, fabiana.years), "twins"
    assert named["Francone"].person.adopted and named["Francone"].household
    generations = sorted({r.person.generation for r in rows})
    assert generations == list(range(1, 8))
    tone_for = {n: sk.scale()[n % len(sk.scale())] for n in generations}
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *a, **k: None)
    dialog = app.skin_tones()
    try:
        for n in generations:
            dialog._vf1_generation_var.set(str(n))
            dialog._vf1_show_generation()
            dialog._vf1_whole_var.set(sk.tone_label(tone_for[n]))
            dialog._vf1_set_generation()
            t = tone_texts(dialog)
            assert {r.person.name: t[r.person.name] for r in dialog._vf1_generation_rows()} == {
                r.person.name: sk.tone_label(tone_for[n]) for r in rows if r.person.generation == n}, n
        dialog._vf1_start()
        assert asked, "Apply asked for the changes"
    finally:
        dialog.destroy()
    _family, _tree, after = sk.tree_tones(save, 1)
    assert len(after) == len(rows) == len(tree.people)
    for row in after:
        want = tone_for[row.person.generation]
        assert row.problem is None and row.entry is not None, row.person.name
        assert row.tone == want, (row.person.name, row.tone, want)
        assert dll_finds(save, row) == want, row.person.name
    people = sk.read(sk.sidecar_path(save, 1).read_bytes()).people
    numbers = [people[r.entry].person or -1 - r.entry for r in after]
    assert len(set(numbers)) == len(numbers), "everyone is their own person in the file, nobody twice"


def test_a_generation_set_reaches_an_adopted_child_but_autofill_does_not(app, save, monkeypatch):
    """An adopted child is in the generation: Set reaches them. The inheritance rule passes only to born children, so
    their adoptive parents' tone does not flow to them."""
    adopt_francone(monkeypatch)
    dialog = app.skin_tones()
    try:
        before = tone_texts(dialog)["Francone"]
        dialog._vf1_generation_var.set("6")
        dialog._vf1_show_generation()
        dialog._vf1_whole_var.set("S10 Ebony")
        dialog._vf1_set_generation()
        t = tone_texts(dialog)
        assert t["Dico"] == sk.tone_label(sk.inherited_tone(10, 10)), "a born child follows"
        assert t["Francone"] == before, "an adopted child does not inherit"
        dialog._vf1_generation_var.set("7")
        dialog._vf1_show_generation()
        dialog._vf1_whole_var.set("S2 Fair")
        dialog._vf1_set_generation()
        t = tone_texts(dialog)
        assert t["Francone"] == "S2 Fair" and t["Tilde"] == "S2 Fair" and t["Fabiana"] == "S2 Fair", \
            "the adopted child and both twins are in generation 7"
    finally:
        dialog.destroy()


def test_pack_person_is_the_inverse_of_read():
    """An entry packed field by field reads back as itself, exactly as the test builder lays one out."""
    p = sk.Person(-1, 1, b"Akone", 9, 9, 1, 32, ((3, 1), (4, 0)), 77)
    built = tst.build(b"x", [tst.person(-1, 1, "Akone", 9, 9, 77, head=1, body=32, gen=(3, 4), place=(1, 0))])
    assert built[sk.HEADER:sk.HEADER + sk.ENTRY] == sk.pack_person(p)
    assert sk.read(built).people == [p]
    assert sk.pack_person(dataclasses.replace(p, places=())) [44:60] == bytes(16), "no places: zeros"
