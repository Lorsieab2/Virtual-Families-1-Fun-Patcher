"""Skin Tones by generation (vf1_skin_tones.tree_tones, inherited_tone, set_tones(entries=...); the Skin Tones window's
By generation section).

The owner (2026-12-07): "and allow changing skin tones in the family tree. per generation like how last names will
work". Everyone the family tree knows is listed by generation; a whole generation, or each person in it, is set (or
Random); their born children and grandchildren follow by the inheritance rule's middle; a tone set by hand is never
changed; the dead and gone are set where the skin tones file keeps them (slot -1 entries), and anyone it keeps no tone
for is grayed out with the reason. Every save is the six-generation fixture save (tests/fixtures/vf1_saves) in
tmp_path with a tones file built byte by byte; no real save, game or process is touched.
"""
from __future__ import annotations

import pytest

import vf1_patcher_gui as gui
import vf1_save_backup as sb
import vf1_skin_tones as sk
import test_skin_tones_tool as tst
from test_skin_tones_window import app, snapshot, tk_root, walk  # noqa: F401
from test_rename_family import options_bytes

# Generation 1: Soonie (female, died) and Gregor (male, died); generation 2: their son Franco (left home). The file
# keeps a tone for each, not in the house (slot -1), as the game does for the departed it has seen.
DEPARTED = [tst.person(-1, 1, "Soonie", 5, 5, 10, head=33, body=37, gen=(0, 0)),
            tst.person(-1, 0, "Gregor", 2, 2, 11, head=34, body=18, gen=(0, 0)),
            tst.person(-1, 0, "Franco", 4, 4, 12, head=32, body=20, gen=(0, 0))]


@pytest.fixture
def save(tmp_path):
    folder = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    (folder / "Virtual Families0.ldw").write_bytes(options_bytes(["Lorsieab2", "", "", "", ""]))
    data = tst.fixture(tst.SIX_GEN)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    tones = sk.sidecar_path(folder, 1)
    tones.parent.mkdir(parents=True)
    tones.write_bytes(tst.build(data, tst.FAMILY + DEPARTED))
    logs = folder / tst.LOGS
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_bytes(b"Family: Lorsieab2 (Save 1)\r\n")
    return folder


def by_name(rows):
    return {r.person.name: r for r in rows}


def test_inherited_tone_is_the_head_rules_middle():
    assert sk.inherited_tone(3, 0) == 3 and sk.inherited_tone(0, 3) == 3, "one known parent: theirs"
    assert sk.inherited_tone(0, 0) is None, "neither known: the game would draw any tone"
    assert sk.inherited_tone(1, 10) == sk.tone_at((sk.rank(1) + sk.rank(10)) // 2)
    assert sk.inherited_tone(15, 15) == 15 and sk.inherited_tone(9, 9) == 9
    for f in sk.scale():
        for m in sk.scale():
            assert sk.inherited_tone(f, m) == sk.inherit(f, m, 99, 1, 0)


def test_everyone_in_the_tree_is_listed_and_the_ones_with_no_tone_say_why(save):
    family, tree, rows = sk.tree_tones(save, 1)
    rows = by_name(rows)
    assert len(rows) == len(tree.people)
    assert rows["Soonie"].entry == 5 and rows["Soonie"].tone == 5 and not rows["Soonie"].household
    assert rows["Soonie"].person.generation == 1 and rows["Franco"].person.generation == 2
    assert rows["Bengor"].household and rows["Bengor"].entry == 0 and rows["Bengor"].problem is None
    assert rows["Vesta"].problem == sk.NO_ENTRY, "a living person the file keeps no tone for: grayed, with why"
    assert rows["Tilde"].problem == sk.NO_TONE_YET
    assert rows["Akone"].problem == sk.NO_ENTRY, "the dead the file never saw"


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


def test_a_generation_set_flows_down_and_apply_writes_the_dead_too(app, save, monkeypatch):
    dialog = app.skin_tones()
    try:
        dialog._vf1_generation_var.set("1")
        dialog._vf1_show_generation()
        names = [r.person.name for r in dialog._vf1_generation_rows()]
        assert {"Soonie", "Gregor"} <= set(names)
        dialog._vf1_generation_var.set("2")
        dialog._vf1_show_generation()
        texts = [str(w.cget("text")) for w in walk(dialog) if w.winfo_class() == "TLabel"]
        assert sk.NO_ENTRY in texts, "a grayed-out row says why (Basilia: the file keeps no tone for her)"
        dialog._vf1_generation_var.set("1")
        dialog._vf1_show_generation()
        dialog._vf1_whole_var.set("S9 Dark")
        dialog._vf1_set_generation()
        t = tone_texts(dialog)
        assert t["Soonie"] == t["Gregor"] == "S9 Dark"
        assert t["Franco"] == "S9 Dark", "their son follows by the inheritance rule"
        assert t["Bengor"] == "S3 Light golden", "another family line is not touched"
        assert is_red_bold(dialog, "Soonie")
        assert str(dialog._vf1_apply_button.cget("state")) == "normal"
        asked = []
        monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
        dialog._vf1_start()
        assert "Soonie (not in the house): S5 Copper -> S9 Dark" in asked[0][1]
        tones = sk.read(sk.sidecar_path(save, 1).read_bytes())
        assert [e.tone for e in tones.people] == [3, 0, 15, 3, 8, 9, 9, 9]
        text = (save / tst.LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
        assert text.count("] Appearance changed") == 3 and "How: Skin Tones window, By generation" in text
        assert sb.list_backups(save)[0].before_skin_tones
    finally:
        dialog.destroy()


def test_a_tone_set_by_hand_is_never_overwritten_and_each_person_has_their_own(app, save):
    dialog = app.skin_tones()
    try:
        dialog._vf1_generation_var.set("2")
        dialog._vf1_show_generation()
        dialog._vf1_generation_pick("Franco", "S1 Porcelain")          # by hand
        dialog._vf1_generation_var.set("1")
        dialog._vf1_show_generation()
        dialog._vf1_generation_pick("Soonie", "S10 Ebony")             # one person of generation 1 on her own
        t = tone_texts(dialog)
        assert t["Soonie"] == "S10 Ebony" and t["Gregor"] == "S2 Fair"
        assert t["Franco"] == "S1 Porcelain", "set by hand: autofill leaves it"
        dialog._vf1_whole_var.set("S6 Warm brown")
        dialog._vf1_set_generation()
        assert tone_texts(dialog)["Soonie"] == "S10 Ebony", "a whole-generation Set keeps a hand-set tone"
        assert tone_texts(dialog)["Gregor"] == "S6 Warm brown"
        assert tone_texts(dialog)["Franco"] == "S1 Porcelain"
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
