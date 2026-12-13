"""The Skin Tones window on the Tools tab (vf1_patcher_gui._show_skin_tones_dialog), laid out and behaving like Rename
Family's: a save folder, a family, one row per family member with a tone box, then Apply. Ported from the Virtual
Families 2 patcher's tests/test_vf2_skin_tones_window.py.

Everything runs against a fake Documents folder in tmp_path with a fake process list; message boxes are answered by
the test. No real save, game or process is touched.
"""
from __future__ import annotations

import tkinter as tk

import pytest

import vf1_patcher_gui as gui
import vf1_save_backup as sb
import vf1_skin_tones as sk
import test_skin_tones_tool as tst
from test_rename_family import options_bytes

FOLDER = "Virtual Families - Modded"


@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def save(tmp_path):
    folder = tmp_path / "Documents" / "LDW" / FOLDER
    folder.mkdir(parents=True)
    (folder / "Virtual Families0.ldw").write_bytes(options_bytes(["Lorsieab2", "", "", "", "five"]))
    data = tst.fixture(tst.SIX_GEN)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    (folder / "Virtual Families5.ldw").write_bytes(b"family five")
    tones = sk.sidecar_path(folder, 1)
    tones.parent.mkdir(parents=True)
    tones.write_bytes(tst.build(data, tst.FAMILY))
    return folder


@pytest.fixture
def app(tk_root, tmp_path, save, monkeypatch):
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    monkeypatch.setattr(sb, "WindowsProcesses", tst.NoGame)
    top = tk.Toplevel(tk_root)
    top.withdraw()
    window = gui.VF1PatcherGUI(top)
    window._run_with_wait = lambda message, work: work()
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    window.shown = shown
    yield window
    for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
        tk_root.tk.call("after", "cancel", pending)
    top.destroy()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def snapshot(folder):
    """Every file but the read-only reconciliation's report, which each family window writes on its own when a family
    is chosen (vf1_reconcile_view)."""
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and "Reconciliation" not in p.relative_to(folder).parts}


def rows(dialog):
    return {member.name: box for member, box in dialog._vf1_state["rows"]}


def test_the_link_and_its_guide_are_on_the_tools_tab_beside_translations(app):
    assert "skin_tones_window" in app.help_keys
    tools = app.root.nametowidget(app.sections.tabs()[2])
    links = [w for w in walk(tools) if w.winfo_class() == "TLabel" and str(w.cget("style")) == "Link.TLabel"]
    texts = [str(w.cget("text")) for w in links]
    at = texts.index("Skin Tones...")
    assert texts[at - 1] == "Translations..."
    # Beside Translations, as in VF2: on the same row of links (each link sits in a frame with its "?").
    assert links[at].master.master is links[texts.index("Translations...")].master.master


def test_the_window_lists_the_family_with_a_box_per_member(app):
    dialog = app.skin_tones()
    try:
        assert dialog.title() == "Skin Tones"
        assert dialog._vf1_folder_box.get() == FOLDER
        assert dialog._vf1_slot_list.get(0) == "Save 1: Lorsieab2"
        assert dialog._vf1_slot_list.curselection() == (0,)
        r = rows(dialog)
        assert r["Bengor"].get() == "S3 Light golden"
        assert r["Input"].get() == "(not set yet)"
        assert r["Dico"].get() == "Default/Base Game"
        assert list(r["Bengor"].cget("values")) == list(sk.PRESETS) + ["Reset to birth tone"]
        assert list(r["Input"].cget("values")) == list(sk.PRESETS)                # no birth tone
        assert r["Tilde"].get() == "(not set yet)", "no entry yet: a box, the entry the DLL finds is added on Apply"
        assert str(dialog._vf1_apply_button.cget("state")) == "disabled"           # nothing chosen yet
        assert dialog._vf1_problem_var.get() == ""
        dialog._vf1_pick(0, "S3 Light golden")                                     # the same tone
        assert str(dialog._vf1_apply_button.cget("state")) == "disabled"
        dialog._vf1_pick(0, "S9 Dark")
        assert str(dialog._vf1_apply_button.cget("state")) == "normal"
        dialog._vf1_choose(4)                                                      # b"family five"
        assert dialog._vf1_problem_var.get() != ""
        assert str(dialog._vf1_apply_button.cget("state")) == "disabled"
    finally:
        if dialog.winfo_exists():
            dialog.destroy()


def test_a_family_with_no_tones_yet_says_so_and_offers_nothing(app, save):
    tones = sk.sidecar_path(save, 1)
    tones.unlink()
    dialog = app.skin_tones()
    try:
        assert "no skin tones yet" in dialog._vf1_problem_var.get()
        assert dialog._vf1_state["rows"] == []
        assert str(dialog._vf1_apply_button.cget("state")) == "disabled"
        dialog._vf1_start()
        assert not tones.exists()
    finally:
        dialog.destroy()


def test_apply_backs_up_and_writes_every_changed_row(app, save, monkeypatch):
    dialog = app.skin_tones()
    dialog._vf1_pick(0, "S9 Dark")
    dialog._vf1_pick(2, "Reset to birth tone")
    dialog._vf1_pick(1, "Default/Base Game")
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    dialog._vf1_start()
    assert len(asked) == 1
    assert "Bengor: S3 Light golden -> S9 Dark" in asked[0][1]
    assert "Dico: Default/Base Game -> S7 Medium brown" in asked[0][1]
    assert "Input: (not set yet) -> Default/Base Game" in asked[0][1]
    tones = sk.read(sk.sidecar_path(save, 1).read_bytes())
    assert [e.tone for e in tones.people] == [9, 15, 7, 9, 8]
    assert sb.list_backups(save)[0].before_skin_tones
    assert app.status_var.get() == "Skin Tones: 3 skin tone(s) changed in Save 1."
    assert [kind for kind, _a in app.shown] == ["showinfo"] and "(before skin tones)" in app.shown[0][1][1]
    assert dialog.winfo_exists()                                    # it stays open, as Rename Family does
    assert rows(dialog)["Bengor"].get() == "S9 Dark"                # read again
    assert str(dialog._vf1_apply_button.cget("state")) == "disabled"
    dialog.destroy()


def test_no_changes_nothing_when_the_player_says_no(app, save, monkeypatch):
    before = snapshot(save)
    dialog = app.skin_tones()
    dialog._vf1_pick(0, "S9 Dark")
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: False)
    dialog._vf1_start()
    assert snapshot(save) == before
    dialog.destroy()


def test_a_running_game_stops_it(app, save, monkeypatch):
    before = snapshot(save)
    dialog = app.skin_tones()
    dialog._vf1_pick(0, "S9 Dark")
    monkeypatch.setattr(sb, "WindowsProcesses", tst.Running)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
    dialog._vf1_start()
    assert snapshot(save) == before
    assert [kind for kind, _a in app.shown] == ["showerror"] and "Close the game first" in app.shown[0][1][1]
    assert app.status_var.get() == "Skin Tones: nothing was changed."
    dialog.destroy()


def test_without_family_saves_it_says_so(app, save):
    for path in save.glob("Virtual Families*.ldw"):
        path.unlink()
    assert app.skin_tones() is None
    assert app.shown[-1][0] == "showinfo" and "No modded family saves" in app.shown[-1][1][1]
