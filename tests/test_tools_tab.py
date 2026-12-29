"""The Tools tab: Back Up Saves and Restore Saves in the window (vf1_patcher_gui.py).

Everything runs against a fake Documents folder in tmp_path with a fake process list; message boxes
are answered by the test. No real save, game or process is touched.
"""
import tkinter as tk
from datetime import datetime, timedelta

import pytest

import vf1_save_layout as layout
import vf1_patcher_gui as gui
import vf1_save_backup as sb
from save_snapshots import without_reconciliation_reports


class NoProcesses:
    def find(self, exe_name):
        return []


class Running(NoProcesses):
    def find(self, exe_name):
        return [4242]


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
def documents(tmp_path):
    docs = tmp_path / "Documents"
    save = docs / "LDW" / "Virtual Families - Modded"
    (save / layout.DATA / "Children").mkdir(parents=True)
    (save / "Virtual Families - Modded1.ldw").write_bytes(b"slot one " * 20)
    (save / "Virtual Families - Modded2.ldw").write_bytes(b"slot two " * 20)
    (save / layout.DATA / "Slot 1.ini").write_text("[Slot]\nA=1\n")
    (save / layout.DATA / "Children" / "Virtual Families - Modded1.ldw.dat").write_bytes(b"kids")
    return docs


@pytest.fixture
def save(documents):
    return documents / "LDW" / "Virtual Families - Modded"


@pytest.fixture
def app(tk_root, tmp_path, documents, monkeypatch):
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: documents)
    monkeypatch.setattr(sb, "WindowsProcesses", NoProcesses)
    top = tk.Toplevel(tk_root)
    top.withdraw()
    window = gui.VF1PatcherGUI(top)
    window._open_work_wait = lambda label: None            # no popup during tests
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


def text_of(widget):
    return [w.cget("text") for w in walk(widget) if w.winfo_class() in ("TLabel", "TButton", "TCheckbutton", "Label")]


def snapshot(folder):
    """Every file but the backups and the read-only reconciliation's reports (save_snapshots)."""
    return without_reconciliation_reports({p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
                                           if p.is_file() and "Backups" not in p.relative_to(folder).parts})


def held(backup):
    """A backup's files at their own places, as snapshot() names them (a long one -- a deep temporary folder -- is kept
    in the backup's Long Paths folder: sb.backup_contents)."""
    return without_reconciliation_reports({r.as_posix(): sb.lp.long_path(p).read_bytes()
                                           for r, p in sb.backup_contents(backup).items()})


def test_the_tools_tab_has_both_tools_each_with_a_question_mark(app):
    assert [app.sections.tab(t, "text") for t in app.sections.tabs()] == ["Patches", "Upscaling", "Tools"]
    tools = app.root.nametowidget(app.sections.tabs()[2])
    shown = text_of(tools)
    for expected in ("Back Up Saves...", "Restore Saves...", "How to Use..."):
        assert expected in shown
    assert {"back_up_saves", "restore_saves"} <= app.help_keys
    assert app.saves_found_var.get() == "Save folders found: Virtual Families - Modded"


def test_the_found_line_says_when_there_are_no_saves(app, documents, save):
    import shutil
    shutil.rmtree(save)
    app._refresh_saves_found()
    assert "No modded save folders were found" in app.saves_found_var.get()


def test_no_documents_folder_is_reported_not_guessed(app, monkeypatch):
    monkeypatch.setattr(sb, "documents_folder", lambda: None)
    app.back_up_saves()
    app.restore_saves()
    assert [kind for kind, _ in app.shown] == ["showerror", "showerror"]
    assert all("Documents folder" in args[1] for _kind, args in app.shown)


def test_back_up_saves_pre_ticks_the_patchers_folder_and_backs_it_up(app, save):
    before = snapshot(save)
    dialog = app._show_backup_chooser(app._save_folders()[1])
    (folder, var), = dialog._vf1_choices
    assert folder == save and var.get() is True
    dialog._vf1_start()
    assert not dialog.winfo_exists()
    assert snapshot(save) == before                                    # the saves themselves are untouched
    backups = sb.list_backups(save)
    assert len(backups) == 1 and backups[0].file_count == 4 and backups[0].slots == [1, 2]
    assert held(backups[0].path) == before
    assert app.status_var.get() == "Back Up Saves: 1 of 1 save folder(s) backed up."
    results = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)]
    assert results and any("Backed up 4 file(s)" in t for t in text_of(results[-1]))
    results[-1].destroy()


def test_nothing_ticked_asks_for_a_choice_and_backs_nothing_up(app, save):
    dialog = app._show_backup_chooser(app._save_folders()[1])
    dialog._vf1_choices[0][1].set(False)
    dialog._vf1_start()
    assert app.shown[-1][0] == "showinfo" and "Tick at least one" in app.shown[-1][1][1]
    assert dialog.winfo_exists() and not (save / "Backups").exists()
    dialog.destroy()


def test_back_up_without_save_folders_says_so(app, save):
    import shutil
    shutil.rmtree(save)
    app.back_up_saves()
    assert app.shown[-1][0] == "showinfo" and "No modded save folders" in app.shown[-1][1][1]


def test_restore_without_backups_says_so(app):
    app.restore_saves()
    assert app.shown[-1][0] == "showinfo" and "no backups" in app.shown[-1][1][1]


def make_backup_then_damage(save):
    original = snapshot(save)
    backup = sb.back_up_save_folder(save, NoProcesses(), datetime(2026, 10, 24, 9, 0, 0)).backup_folder
    (save / "Virtual Families - Modded1.ldw").write_bytes(b"damaged")
    (save / "Virtual Families - Modded3.ldw").write_bytes(b"made later")
    return original, backup


def test_restore_never_replaces_without_confirming_and_backs_up_what_it_replaces(app, save, monkeypatch):
    original, backup = make_backup_then_damage(save)
    damaged = snapshot(save)
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or False)
    dialog = app._show_restore_window(app._save_folders()[1])
    assert dialog._vf1_listbox.size() == 1 and "Save 1: (no name), Save 2: (no name)" in dialog._vf1_listbox.get(0)
    dialog._vf1_restore()
    assert len(asked) == 1 and "1 file(s) will be replaced, 0 added and 1 removed" in asked[0][1]
    assert "Replace: Virtual Families - Modded1.ldw" in asked[0][1] and "Remove: Virtual Families - Modded3.ldw" in asked[0][1]
    assert snapshot(save) == damaged, "declining the confirmation changed a file"
    assert len(sb.list_backups(save)) == 1

    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    dialog._vf1_restore()
    assert snapshot(save) == original
    backups = sb.list_backups(save)
    assert [b.before_restore for b in backups] == [True, False]
    assert held(backups[0].path) == damaged                           # what the restore replaced is kept
    assert app.shown[-1][0] == "showinfo" and "Your saves from before the restore are in" in app.shown[-1][1][1]
    assert dialog._vf1_listbox.size() == 2                           # the list refreshes with the safety backup
    dialog.destroy()


def test_restoring_one_slot_from_the_window(app, save, monkeypatch):
    original, _backup = make_backup_then_damage(save)
    (save / "Virtual Families - Modded2.ldw").write_bytes(b"slot two played on")
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
    dialog = app._show_restore_window(app._save_folders()[1])
    dialog._vf1_scope.set("slot")
    assert dialog._vf1_slot_choice.get() == "Save 1: (no name)"
    dialog._vf1_restore()
    assert (save / "Virtual Families - Modded1.ldw").read_bytes() == original["Virtual Families - Modded1.ldw"]
    assert (save / "Virtual Families - Modded2.ldw").read_bytes() == b"slot two played on"
    dialog.destroy()


def test_restore_is_refused_while_the_game_is_running(app, save, monkeypatch):
    make_backup_then_damage(save)
    damaged = snapshot(save)
    monkeypatch.setattr(sb, "WindowsProcesses", Running)
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    dialog = app._show_restore_window(app._save_folders()[1])
    dialog._vf1_restore()
    assert asked == [] and app.shown[-1][0] == "showerror" and "is running" in app.shown[-1][1][1]
    assert snapshot(save) == damaged
    dialog.destroy()


def test_delete_backup_asks_first(app, save, monkeypatch):
    make_backup_then_damage(save)
    answers = iter([False, True])
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: next(answers))
    dialog = app._show_restore_window(app._save_folders()[1])
    dialog._vf1_delete()
    assert len(sb.list_backups(save)) == 1
    dialog._vf1_delete()
    assert sb.list_backups(save) == []
    dialog.destroy()


def test_a_failed_backup_is_shown_as_not_backed_up(app, save, monkeypatch):
    def refuse(*args, **kwargs):
        raise sb.PauseRefused("Virtual Families - Modded.exe (process 1) is running but could not be paused")

    monkeypatch.setattr(sb, "back_up_save_folder", refuse)
    outcomes = app._run_backups([save])
    assert outcomes[0][1] is None and "could not be paused" in outcomes[0][2]
    assert app.status_var.get() == "Back Up Saves: 0 of 1 save folder(s) backed up."
    results = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)]
    assert any("NOT backed up" in t for t in text_of(results[-1]))
    assert not (save / "Backups").exists()
    results[-1].destroy()


# ------------------------------------------------------------------ Rename Family


def real_form_saves(save):
    from test_rename_family import options_bytes, slot_bytes
    (save / "Virtual Families1.ldw").write_bytes(slot_bytes("Smith"))
    (save / "Virtual Families2.ldw").write_bytes(slot_bytes("Jones"))
    (save / "Virtual Families0.ldw").write_bytes(options_bytes(["Smith", "Jones", "", "", ""]))


def test_rename_family_is_on_the_tools_tab_with_a_question_mark(app):
    tools = app.root.nametowidget(app.sections.tabs()[2])
    assert "Rename Family..." in text_of(tools) and "rename_family" in app.help_keys


def test_rename_family_without_family_saves_says_so(app, save):
    app.rename_family()                       # the fixture's saves are not in the game's format
    assert app.shown[-1][0] == "showinfo" and "No modded family saves" in app.shown[-1][1][1]


def test_rename_family_asks_then_renames_and_reports(app, save, monkeypatch):
    import vf1_rename_family as rf
    real_form_saves(save)
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    monkeypatch.setattr(rf.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_rename_dialog(app._save_folders()[1])
    # Laid out as the Virtual Villagers patcher's Rename Tribe: a save folder, a list of families, a new name.
    assert dialog._vf1_folder_box.get() == "Virtual Families - Modded"
    assert dialog._vf1_slot_list.get(0, "end")[:2] == ("Save 1: Smith", "Save 2: Jones")
    assert dialog._vf1_slot_list.curselection() == (0,) and dialog._vf1_name_var.get() == ""
    assert dialog._vf1_counter_var.get() == f"0 / {rf.MAX_LENGTH} bytes (0 characters)"
    assert rf.MAX_LENGTH == 1200
    assert str(dialog._vf1_rename_button.cget("state")) == "disabled"
    dialog._vf1_name_var.set("Smith")
    assert "already" in dialog._vf1_problem_var.get()
    dialog._vf1_name_var.set("x" * 1201)
    assert "too long" in dialog._vf1_problem_var.get() and dialog._vf1_counter_var.get().startswith(
        f"1201 / {rf.MAX_LENGTH} bytes")
    assert str(dialog._vf1_rename_button.cget("state")) == "disabled"
    dialog._vf1_start()
    assert dialog.winfo_exists() and not asked and app.shown[-1][0] == "showerror"     # refused before asking
    dialog._vf1_choose(1)
    dialog._vf1_name_var.set("The Joneses")
    assert dialog._vf1_problem_var.get() == "" and str(dialog._vf1_rename_button.cget("state")) == "normal"
    dialog._vf1_start()
    assert len(asked) == 1 and '"Jones" (Save 2)' in asked[0][1] and "The Joneses" in asked[0][1]
    assert dialog.winfo_exists()                                    # it stays open, as Rename Tribe does
    assert {s.slot: s.name for s in rf.read_slots(save)}[2] == "The Joneses"
    assert {s.slot: s.name for s in rf.read_slots(save)}[1] == "Smith"
    assert app.status_var.get() == "Rename Family: Jones is now The Joneses."
    assert app.shown[-1][0] == "showinfo" and "Before Rename" in app.shown[-1][1][1]
    assert '"Jones" is now "The Joneses" (Save 2, Virtual Families - Modded)' in app.shown[-1][1][1]
    assert dialog._vf1_slot_list.get(1) == "Save 2: The Joneses" and dialog._vf1_name_var.get() == ""
    assert sb.list_backups(save)[0].before_rename
    dialog.destroy()


def test_declining_the_confirmation_changes_nothing(app, save, monkeypatch):
    real_form_saves(save)
    before = snapshot(save)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: False)
    dialog = app._show_rename_dialog(app._save_folders()[1])
    dialog._vf1_name_var.set("Nope")
    dialog._vf1_start()
    assert snapshot(save) == before and dialog.winfo_exists() and not (save / "Backups").exists()
    dialog.destroy()


def test_a_running_game_is_reported_and_nothing_changes(app, save, monkeypatch):
    import vf1_rename_family as rf
    real_form_saves(save)
    before = snapshot(save)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(rf.save_backup, "WindowsProcesses", Running)
    dialog = app._show_rename_dialog(app._save_folders()[1])
    dialog._vf1_name_var.set("Other")
    dialog._vf1_start()
    assert snapshot(save) == before
    assert app.shown[-1][0] == "showerror" and "Close the game first" in app.shown[-1][1][1]
    assert app.status_var.get() == "Rename Family: nothing was renamed."
    dialog.destroy()


def long_name_note_checks(dialog, button):
    """The Virtual Villagers patcher's note: a name past the save's 19 bytes is allowed, and what the game shows."""
    for name, noted in (("Alexandria Montgome", False), ("Alexandria Montgomer", True), ("Zo\u00eb" * 6, False),
                        ("\u6f22" * 7, True), ("x" * 1201, False), ("", False)):
        dialog._vf1_name_var.set(name)
        note = dialog._vf1_note_var.get()
        assert note.startswith("Allowed. This name is longer") is noted, name
        assert not (note and dialog._vf1_problem_var.get())
    dialog._vf1_name_var.set("Alexandria Montgomery")
    assert str(button.cget("state")) == "normal"


def test_a_name_kept_as_a_short_form_is_noted_in_both_windows(app, save):
    import vf1_names
    copy_form_saves(save)
    assert vf1_names.short_form("Alexandria Montgomery", vf1_names.FAMILY_ROOM, {}) == "Alexandria Montg..."
    dialog = app._show_rename_dialog(app._save_folders()[1])
    long_name_note_checks(dialog, dialog._vf1_rename_button)
    dialog.destroy()
    dialog = app._show_copy_dialog(app._save_folders()[1])
    long_name_note_checks(dialog, dialog._vf1_copy_button)
    dialog._vf1_mode_var.set("move")
    assert dialog._vf1_note_var.get() == "", "a moved family keeps its name"
    dialog.destroy()


# ------------------------------------------------------------------ Copy Player Slot


def copy_form_saves(save):
    """Smith in Save 1, Jones in Save 2, Saves 3 to 5 empty (their menu flags clear)."""
    import vf1_copy_slot as cs
    from test_rename_family import options_bytes, slot_bytes
    (save / "Virtual Families1.ldw").write_bytes(slot_bytes("Smith"))
    (save / "Virtual Families2.ldw").write_bytes(slot_bytes("Jones"))
    options = bytearray(options_bytes(["Smith", "Jones", "", "", ""]))
    for slot in (1, 2):
        options[cs._used_offset(bytes(options), slot)] = 1
    (save / "Virtual Families0.ldw").write_bytes(bytes(options))


def test_copy_player_slot_is_on_the_tools_tab_with_a_question_mark(app):
    tools = app.root.nametowidget(app.sections.tabs()[2])
    assert "Copy Player Slot..." in text_of(tools) and "copy_player_slot" in app.help_keys


def test_copy_player_slot_without_family_saves_says_so(app, save):
    app.copy_player_slot()
    assert app.shown[-1][0] == "showinfo" and "No modded family saves" in app.shown[-1][1][1]


def test_copy_player_slot_asks_then_copies_and_reports(app, save, monkeypatch):
    import vf1_copy_slot as cs
    import vf1_rename_family as rf
    copy_form_saves(save)
    asked = []
    monkeypatch.setattr(app, "_ask_copy", lambda parent, text: asked.append(text) or True)
    monkeypatch.setattr(cs.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_copy_dialog(app._save_folders()[1])
    assert dialog._vf1_folder_box.get() == "Virtual Families - Modded"
    assert dialog._vf1_source_list.get(0, "end") == ("Save 1: Smith", "Save 2: Jones")
    assert dialog._vf1_target_list.get(0, "end") == ("Save 1: Smith", "Save 2: Jones", "Save 3: (empty)",
                                                     "Save 4: (empty)", "Save 5: (empty)")
    assert dialog._vf1_target_list.curselection() == (2,)            # the first empty slot
    assert dialog._vf1_counter_var.get() == f"0 / {rf.MAX_LENGTH} bytes (0 characters)"
    assert str(dialog._vf1_copy_button.cget("state")) == "disabled"
    dialog._vf1_name_var.set("x" * 1201)
    assert "too long" in dialog._vf1_problem_var.get() and str(dialog._vf1_copy_button.cget("state")) == "disabled"
    dialog._vf1_choose(1, 3)
    dialog._vf1_name_var.set("Jones Two")
    assert dialog._vf1_problem_var.get() == "" and str(dialog._vf1_copy_button.cget("state")) == "normal"
    dialog._vf1_start()
    assert asked == [gui.copy_prompt_text("Jones", 2, 4, "Jones Two", save)]
    assert dialog.winfo_exists()
    names = {s.slot: s.name for s in cs.read_slots(save)}
    assert names[4] == "Jones Two" and names[2] == "Jones" and names[1] == "Smith"
    assert app.status_var.get() == "Copy Player Slot: Jones was copied to Save 4 as Jones Two."
    assert app.shown[-1][0] == "showinfo" and "Before Copy" in app.shown[-1][1][1]
    assert dialog._vf1_source_list.get(0, "end")[-1] == "Save 4: Jones Two"
    assert dialog._vf1_target_list.get(0, "end")[3] == "Save 4: Jones Two"
    assert sb.list_backups(save)[0].before_copy
    dialog.destroy()


def test_copy_player_slot_says_a_time_skip_under_way_was_not_copied(app, save, monkeypatch):
    """Copy leaves a time skip under way out (paid for once; the copy would be a second, unpaid one) and says so in
    its message and in the Run Log."""
    import vf1_copy_slot as cs
    from test_copy_slot import time_skip_file
    copy_form_saves(save)
    skips = save / layout.DATA / "Time Skip"
    skips.mkdir()
    (skips / "Virtual Families2.ldw.dat").write_bytes(time_skip_file((save / "Virtual Families2.ldw").read_bytes(),
                                                                     20, 6, True))
    monkeypatch.setattr(app, "_ask_copy", lambda parent, text: True)
    monkeypatch.setattr(cs.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_copy_dialog(app._save_folders()[1])
    dialog._vf1_choose(1, 3)
    dialog._vf1_name_var.set("Jones Two")
    dialog._vf1_start()
    assert not (skips / "Virtual Families4.ldw.dat").exists()
    message = app.shown[-1][1][1]
    assert app.shown[-1][0] == "showinfo" and (
        "Not copied: the time skip under way in Save 2 (years lived: 6 of 20). It goes on in Save 2; Save 4 starts "
        "with no time skip, so it is never lived or paid for twice.") in message
    log = app.log_text.get("1.0", "end")
    assert ("Copy Player Slot: Save 2's time skip under way (years lived: 6 of 20; price paid: yes) was left out of "
            "the copy: Virtual Families 1 Patcher Data\\Time Skip\\Virtual Families2.ldw.dat.") in log
    dialog.destroy()


def test_copy_player_slot_offers_stale_menu_entries_as_empty(app, save):
    """A slot whose menu flag and name are left set but whose save is gone is empty (the game clears the flag at its
    next start), so it is offered and chosen first."""
    import vf1_copy_slot as cs
    copy_form_saves(save)
    options = bytearray((save / "Virtual Families0.ldw").read_bytes())
    for slot in (3, 4, 5):
        options[cs._used_offset(bytes(options), slot)] = 1
    (save / "Virtual Families0.ldw").write_bytes(bytes(options))
    dialog = app._show_copy_dialog(app._save_folders()[1])
    assert dialog._vf1_target_list.get(0, "end")[2:] == ("Save 3: (empty)", "Save 4: (empty)", "Save 5: (empty)")
    assert dialog._vf1_target_list.curselection() == (2,)
    dialog._vf1_name_var.set("Other")
    assert dialog._vf1_problem_var.get() == "" and str(dialog._vf1_copy_button.cget("state")) == "normal"
    dialog.destroy()


def test_copy_player_slot_refuses_the_source_as_target(app, save):
    copy_form_saves(save)
    dialog = app._show_copy_dialog(app._save_folders()[1])
    dialog._vf1_choose(0, 0)
    dialog._vf1_name_var.set("Other")
    assert "cannot be copied onto itself" in dialog._vf1_problem_var.get()
    assert str(dialog._vf1_copy_button.cget("state")) == "disabled"
    dialog.destroy()


def test_copy_player_slot_replaces_a_family_only_after_yes(app, save, monkeypatch):
    import vf1_copy_slot as cs
    copy_form_saves(save)
    before = snapshot(save)
    asked = []
    answer = {"yes": False}
    monkeypatch.setattr(app, "_ask_copy", lambda parent, text: asked.append(text) or answer["yes"])
    monkeypatch.setattr(cs.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_copy_dialog(app._save_folders()[1])
    dialog._vf1_choose(0, 1)                                          # Smith into Save 2, which holds Jones
    dialog._vf1_name_var.set("Smith Two")
    assert dialog._vf1_problem_var.get() == "" and str(dialog._vf1_copy_button.cget("state")) == "normal"
    dialog._vf1_start()                                               # No
    expected = gui.copy_prompt_text("Smith", 1, 2, "Smith Two", save, True, "Jones")
    assert asked == [expected]
    assert expected.startswith("Save 2 holds the Jones family. It will be replaced by a copy of Smith (Save 1), "
                               "named Smith Two.")
    assert snapshot(save) == before and not (save / "Backups").exists()
    answer["yes"] = True
    dialog._vf1_start()
    names = {s.slot: s.name for s in cs.read_slots(save)}
    assert names == {1: "Smith", 2: "Smith Two", 3: None, 4: None, 5: None}
    aside = list((save / "Backups").glob("* Replaced Save 2"))
    assert len(aside) == 1 and (aside[0] / "Virtual Families2.ldw").is_file()
    assert sb.list_backups(save)[0].before_copy and len(sb.list_backups(save)) == 1
    assert app.shown[-1][0] == "showinfo" and "Jones's files were moved into" in app.shown[-1][1][1]
    dialog.destroy()


def test_the_copy_prompt_names_everything_and_no_is_the_default(app, save):
    text = gui.copy_prompt_text("Smith", 1, 4, "Smith Two", save)
    assert text == (f"Save 4 is empty. It will get a copy of Smith (Save 1), named Smith Two. The whole save folder "
                    f"({save}) is backed up first. Copy it?")
    assert gui.copy_prompt_text("Smith", 1, 2, "Smith Two", save, True, "Jones") == (
        f"Save 2 holds the Jones family. It will be replaced by a copy of Smith (Save 1), named Smith Two. The whole "
        f"save folder ({save}) is backed up first, and Jones's files are kept in Backups\\<date> Replaced Save 2. "
        "Replace it?")
    host = tk.Toplevel(app.root)              # a shown window, as the Copy Player Slot window is
    host.update()
    for key in ("<Return>", "<Escape>"):
        prompt = app._copy_prompt(host, text)
        prompt.update()
        assert prompt._vf1_text == text and str(prompt._vf1_no.cget("default")) == "active"
        prompt._vf1_no.focus_force()          # a key goes to the window with the focus
        prompt.update()
        assert prompt.focus_get() is prompt._vf1_no
        prompt._vf1_no.event_generate(key)
        prompt.update()
        assert prompt._vf1_answer == {"yes": False} and not prompt.winfo_exists()
    prompt = app._copy_prompt(host, text)
    prompt._vf1_yes.invoke()
    assert prompt._vf1_answer == {"yes": True}
    host.destroy()


def test_copy_player_slot_declined_or_running_changes_nothing(app, save, monkeypatch):
    import vf1_copy_slot as cs
    copy_form_saves(save)
    before = snapshot(save)
    asked = []

    host = tk.Toplevel(app.root)              # shown, so the prompt can take the focus (the tests' window is hidden)
    host.update()

    def say_no(parent, text):                 # the real prompt, answered with Return (No, the default)
        prompt = app._copy_prompt(host, text)
        asked.append(prompt._vf1_text)
        prompt._vf1_no.focus_force()
        prompt.update()
        prompt._vf1_no.event_generate("<Return>")
        prompt.update()
        assert not prompt.winfo_exists()      # Return closed it
        return prompt._vf1_answer["yes"]

    monkeypatch.setattr(app, "_ask_copy", say_no)
    dialog = app._show_copy_dialog(app._save_folders()[1])
    dialog._vf1_name_var.set("Nope")
    dialog._vf1_start()
    assert asked == [gui.copy_prompt_text("Smith", 1, 3, "Nope", save)]
    assert snapshot(save) == before and not (save / "Backups").exists() and dialog.winfo_exists()
    monkeypatch.setattr(app, "_ask_copy", lambda parent, text: True)
    monkeypatch.setattr(cs.save_backup, "WindowsProcesses", Running)
    dialog._vf1_start()
    assert snapshot(save) == before and not (save / "Backups").exists()
    assert app.shown[-1][0] == "showerror" and "Close the game first" in app.shown[-1][1][1]
    assert app.status_var.get() == "Copy Player Slot: nothing was copied."
    dialog.destroy()
    host.destroy()


# ------------------------------------------------------------------ Copy Player Slot: Move and Delete


def test_move_asks_to_replace_then_shows_every_file_and_moves_only_after_both_yes(app, save, monkeypatch):
    import vf1_copy_slot as cs
    import vf1_move_slot as ms
    copy_form_saves(save)
    before = snapshot(save)
    asked, previews = [], []
    answers = {"slot": False, "preview": False}
    monkeypatch.setattr(app, "_ask_slot", lambda parent, title, text: asked.append((title, text)) or answers["slot"])
    monkeypatch.setattr(app, "_ask_preview", lambda parent, title, message, lines, question:
                        previews.append((title, message, lines, question)) or answers["preview"])
    monkeypatch.setattr(cs.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_copy_dialog(app._save_folders()[1])
    dialog._vf1_mode_var.set("move")
    assert str(dialog._vf1_copy_button.cget("text")) == "Move"
    assert dialog._vf1_counter_var.get() == "(the family keeps its name)"
    dialog._vf1_choose(0, 1)                                          # Smith into Save 2, which holds Jones
    assert dialog._vf1_problem_var.get() == "" and str(dialog._vf1_copy_button.cget("state")) == "normal"
    dialog._vf1_start()                                               # No to replacing Jones
    assert asked == [("Move Player Slot", gui.move_replace_text(save, "Smith", 1, 2, "Jones"))]
    assert asked[0][1].startswith("Save 2 holds the Jones family. It will be replaced by Smith, moved from Save 1 "
                                  "with all its files.")
    assert previews == [] and snapshot(save) == before and not (save / "Backups").exists()
    answers["slot"] = True
    dialog._vf1_start()                                               # Yes, then No to the list
    title, message, lines, question = previews[-1]
    assert title == "Move Player Slot" and question == "Move it?"
    assert message.startswith("Smith will move from Save 1 to Save 2, keeping its name,")
    assert "Virtual Families1.ldw  ->  Virtual Families2.ldw" in lines
    assert any(line.startswith("Kept in Backups\\<date> Replaced Save 2:  Virtual Families2.ldw") for line in lines)
    assert snapshot(save) == before and not (save / "Backups").exists()
    assert app.status_var.get() == "Move Player Slot: nothing was moved."
    answers["preview"] = True
    dialog._vf1_start()
    slots = {s.slot: s for s in cs.read_slots(save)}
    assert slots[1].empty and slots[2].name == "Smith"
    assert len(list((save / "Backups").glob(f"* {ms.REPLACED} 2"))) == 1
    assert sb.list_backups(save)[0].before_move
    assert app.status_var.get() == "Move Player Slot: Smith moved from Save 1 to Save 2."
    assert app.shown[-1][0] == "showinfo" and "Save 1 is empty" in app.shown[-1][1][1]
    dialog.destroy()


def test_move_into_an_empty_slot_has_one_question_over_the_list(app, save, monkeypatch):
    import vf1_copy_slot as cs
    copy_form_saves(save)
    asked, previews = [], []
    monkeypatch.setattr(app, "_ask_slot", lambda parent, title, text: asked.append(text) or True)
    monkeypatch.setattr(app, "_ask_preview", lambda parent, title, message, lines, question:
                        previews.append(lines) or True)
    monkeypatch.setattr(cs.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_copy_dialog(app._save_folders()[1])
    dialog._vf1_mode_var.set("move")
    dialog._vf1_choose(1, 4)                                          # Jones into Save 5
    dialog._vf1_start()
    assert asked == [] and len(previews) == 1
    assert {s.slot: s.name for s in cs.read_slots(save)} == {1: "Smith", 2: None, 3: None, 4: None, 5: "Jones"}
    dialog.destroy()


def test_a_move_recycles_the_old_reconciliation_report_and_says_so_in_the_run_log(app, save, monkeypatch):
    import vf1_copy_slot as cs
    import vf1_move_slot as ms
    from test_delete_slot import Bin
    copy_form_saves(save)
    report = (save / "Virtual Families 1 Patcher" / "Save 2" / "Logs" / "Reconciliation"
              / "Virtual Families 1 Reconciliation - Save 2.txt")
    report.parent.mkdir(parents=True)
    report.write_bytes(b"Save 2: Jones\r\n")
    bin_ = Bin(save)
    monkeypatch.setattr(ms, "_shell", bin_)
    monkeypatch.setattr(ms, "too_long_for_the_recycle_bin", lambda path: False)
    monkeypatch.setattr(app, "_ask_preview", lambda parent, title, message, lines, question: True)
    monkeypatch.setattr(cs.save_backup, "WindowsProcesses", NoProcesses)
    dialog = app._show_copy_dialog(app._save_folders()[1])
    dialog._vf1_mode_var.set("move")
    dialog._vf1_choose(1, 4)                                          # Jones into Save 5
    dialog._vf1_start()
    assert bin_.files == [report] and not report.exists()
    log = app.log_text.get("1.0", "end")
    assert ("Move Player Slot: Save 2's old reconciliation report (1 file(s) in Logs\\Reconciliation) was sent to the "
            "Recycle Bin, not moved; Save 5's is written again the next time a family window shows it.") in log
    dialog.destroy()


def test_delete_shows_every_file_then_asks_again_and_recycles_only_after_both_yes(app, save, monkeypatch):
    import vf1_copy_slot as cs
    import vf1_delete_slot as ds
    copy_form_saves(save)
    (save / "Virtual Families - Modded1.ldw").unlink()                # the fixture's other files are not slots
    (save / "Virtual Families - Modded2.ldw").unlink()
    tree = save / "Virtual Families 1 Patcher" / "Save 2" / "Family Tree"
    tree.mkdir(parents=True)
    (tree / "Virtual Families 1 Family Tree - Save 2.png").write_bytes(b"\x89PNG")
    (tree / "Virtual Families 1 Family Tree - Save 2.txt").write_bytes(b"report")
    before = snapshot(save)
    recycled = []

    def fake_bin(paths):                                              # never the real Recycle Bin
        for path in paths:
            assert path.resolve().is_relative_to(save.resolve())
            recycled.append(path)
            path.unlink()

    monkeypatch.setattr(ds, "_shell", fake_bin)
    warmed = []
    monkeypatch.setattr(ds, "warm_recycle_bin", warmed.append)      # the drive question, asked during the list
    monkeypatch.setattr(cs.save_backup, "WindowsProcesses", NoProcesses)
    asked, previews = [], []
    answers = {"slot": False, "preview": False}
    monkeypatch.setattr(app, "_ask_slot", lambda parent, title, text: asked.append((title, text)) or answers["slot"])
    monkeypatch.setattr(app, "_ask_preview", lambda parent, title, message, lines, question:
                        previews.append((title, message, lines, question)) or answers["preview"])
    dialog = app._show_copy_dialog(app._save_folders()[1])
    dialog._vf1_mode_var.set("delete")
    assert str(dialog._vf1_copy_button.cget("text")) == "Delete"
    assert dialog._vf1_source_list.get(0, "end") == ("Save 1: Smith", "Save 2: Jones")
    assert str(dialog._vf1_target_list.cget("state")) == "disabled"
    dialog._vf1_source_list.selection_clear(0, "end")
    dialog._vf1_source_list.selection_set(1)
    dialog._vf1_start()                                               # No to the list
    title, message, lines, question = previews[-1]
    assert title == "Delete Player Slot" and question == "Delete it?"
    assert message.startswith("Every file of Save 2 (Jones) goes to the Recycle Bin:")
    assert "No new backup is made" in message and "1 picture(s) kept" in message
    assert "Recycled:  Virtual Families2.ldw" in lines
    assert any(line.startswith("Kept (pictures):  ") for line in lines)
    assert asked == [] and snapshot(save) == before and not recycled
    assert warmed == [save]
    answers["preview"] = True
    dialog._vf1_start()                                               # Yes to the list, No to the second question
    assert asked[-1] == ("Delete Player Slot", "Delete Jones from Save 2? Its 2 file(s), in this save folder and in "
                                               "its backups, go to the Recycle Bin. Delete it?")
    assert snapshot(save) == before and not recycled
    assert app.status_var.get() == "Delete Player Slot: nothing was deleted."
    answers["slot"] = True
    dialog._vf1_start()                                               # Yes to both
    assert {p.name for p in recycled} == {"Virtual Families2.ldw", "Virtual Families 1 Family Tree - Save 2.txt"}
    assert (tree / "Virtual Families 1 Family Tree - Save 2.png").is_file()
    slots = {s.slot: s for s in cs.read_slots(save)}
    assert slots[2].empty and slots[1].name == "Smith" and not (save / "Backups").exists()
    assert app.status_var.get() == "Delete Player Slot: Save 2 sent to the Recycle Bin."
    assert dialog._vf1_source_list.get(0, "end") == ("Save 1: Smith",)
    dialog.destroy()


def test_the_preview_prompt_says_no_by_default(app, save):
    host = tk.Toplevel(app.root)
    host.update()
    for key in ("<Return>", "<Escape>"):
        prompt = app._preview_prompt(host, "Move Player Slot", "Move?", ["a  ->  b"], "Move it?")
        prompt.update()
        assert str(prompt._vf1_no.cget("default")) == "active" and prompt._vf1_lines == ["a  ->  b"]
        prompt._vf1_no.focus_force()
        prompt.update()
        prompt._vf1_no.event_generate(key)
        prompt.update()
        assert prompt._vf1_answer == {"yes": False} and not prompt.winfo_exists()
    prompt = app._preview_prompt(host, "Delete Player Slot", "Delete?", [], "Delete it?")
    prompt._vf1_yes.invoke()
    assert prompt._vf1_answer == {"yes": True}
    host.destroy()


# ------------------------------------------------------------------ Game Speed


def speed_saves(save):
    from test_game_speed import NORMAL_SAVE, PAUSED_SAVE, fixture
    (save / "Virtual Families1.ldw").write_bytes(fixture(PAUSED_SAVE))
    (save / "Virtual Families2.ldw").write_bytes(fixture(NORMAL_SAVE))


def test_game_speed_is_on_the_tools_tab_with_a_question_mark(app):
    tools = app.root.nametowidget(app.sections.tabs()[2])
    assert "Game Speed..." in text_of(tools) and "game_speed" in app.help_keys


def test_game_speed_without_family_saves_says_so(app, save):
    app.game_speed()
    assert app.shown[-1][0] == "showinfo" and "No modded family saves" in app.shown[-1][1][1]


def test_game_speed_shows_each_speed_asks_then_sets_it(app, save, monkeypatch):
    import vf1_game_speed as gsp
    speed_saves(save)
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    dialog = app._show_speed_dialog(app._save_folders()[1])
    labels = dialog._vf1_slot_list.get(0, "end")
    assert labels[0].startswith("Save 1: ") and labels[0].endswith("- Paused")
    assert labels[1].startswith("Save 2: ") and labels[1].endswith("- Normal")
    assert dialog._vf1_slot_list.curselection() == (0,) and dialog._vf1_target_var.get() == "Normal"
    dialog._vf1_target_var.set("Paused")
    assert "already" in dialog._vf1_problem_var.get() and str(dialog._vf1_set_button.cget("state")) == "disabled"
    dialog._vf1_start()
    assert dialog.winfo_exists() and not asked                       # refused before asking
    dialog._vf1_choose(1)
    assert dialog._vf1_target_var.get() == "Paused" and dialog._vf1_problem_var.get() == ""
    dialog._vf1_start()
    assert len(asked) == 1 and "(Save 2)" in asked[0][1] and "from Normal to Paused" in asked[0][1]
    assert {s.slot: s.state.label for s in gsp.read_slots(save) if s.state}[2] == "Paused"
    assert app.status_var.get() == "Game Speed: Save 2 is now Paused."
    assert app.shown[-1][0] == "showinfo" and "Before Speed" in app.shown[-1][1][1]
    assert dialog.winfo_exists() and dialog._vf1_slot_list.get(1).endswith("- Paused")
    assert sb.list_backups(save)[0].before_speed_change
    dialog.destroy()


def test_the_tool_windows_lists_have_scroll_bars(app, save):
    """The owner, 2026-11-11: scroll bars everywhere (the Virtual Villagers patcher's scrolled_listbox)."""
    import vf1_scrollbars as bars
    speed_saves(save)
    sb.back_up_save_folder(save, NoProcesses(), datetime(2026, 10, 24, 9, 0, 0))
    folders = app._save_folders()[1]
    windows = [app._show_restore_window(folders), app._show_speed_dialog(folders), app._show_rename_dialog(folders),
               app._show_log_tool_dialog(folders, repair=False), app._show_copy_dialog(folders),
               app.show_how_to_use_guide()]
    try:
        for window in windows:
            lists = [w for w in walk(window) if isinstance(w, tk.Listbox)]
            assert lists, window.title()
            for listbox in lists:
                orients = sorted(str(w.cget("orient")) for w in listbox.master.winfo_children()
                                 if isinstance(w, bars.AutoScrollbar))
                assert orients == ["horizontal", "vertical"], window.title()
    finally:
        for window in windows:
            window.destroy()


def test_game_speed_with_the_game_running_changes_nothing(app, save, monkeypatch):
    speed_saves(save)
    before = snapshot(save)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(sb, "WindowsProcesses", Running)
    dialog = app._show_speed_dialog(app._save_folders()[1])
    dialog._vf1_start()
    assert snapshot(save) == before
    assert app.shown[-1][0] == "showerror" and "Close the game first" in app.shown[-1][1][1]
    assert app.status_var.get() == "Game Speed: nothing was changed."
    dialog.destroy()


def test_setting_normal_warns_that_the_game_catches_up_the_time_until_next_played(app, save, monkeypatch):
    speed_saves(save)
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or False)
    dialog = app._show_speed_dialog(app._save_folders()[1])
    dialog._vf1_start()                                     # Save 1 is Paused: Normal is offered
    assert "catch up the time from now" in asked[0][1]
    dialog._vf1_choose(1)
    dialog._vf1_start()                                     # Save 2 to Paused: no warning
    assert "catch up" not in asked[1][1]
    dialog.destroy()


def test_game_speed_sets_the_speed_in_a_backup_and_pauses_old_backups(app, save, monkeypatch):
    from test_game_speed import old_backup
    import vf1_game_speed as gsp
    speed_saves(save)
    backup = old_backup(save)
    live = snapshot(save)
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    dialog = app._show_speed_dialog(app._save_folders()[1])
    assert "Set the speed in a backup…" in text_of(dialog) and "Choose saves…" in text_of(dialog)
    assert str(dialog._vf1_backup_speed_button.cget("state")) == "normal"
    assert dialog._vf1_pause_backups_var.get()
    assert dialog._vf1_pause_backups_box.cget("text").startswith("Set the game speed to Paused in 1 backed-up save(s)")
    assert dialog._vf1_pick_label.cget("text") == "Set other saves to Paused: none chosen"
    # Set the speed in a backup…: Save 1 of the old backup to Normal.
    dialog._vf1_backup_speed_button.invoke()
    window = next(w for w in app.root.winfo_children() + dialog.winfo_children()
                  if isinstance(w, tk.Toplevel) and hasattr(w, "_vf1_apply"))
    assert window._vf1_backup_labels[0].startswith("1. 2026-01-02 03:04:05 (Save 1, Save 2)")
    assert list(window._vf1_save_box.cget("values"))[0].endswith("- Paused")
    window._vf1_speed_var.set("Normal")
    window._vf1_apply()
    assert "Save 1 in backup 2026-01-02 03:04:05 to Normal" in asked[-1][1] and "catch up" in asked[-1][1]
    assert app.shown[-1][0] == "showinfo" and "Virtual Families1.ldw: Normal (was Paused)" in app.shown[-1][1][1]
    assert "Your own saves were not changed." in app.shown[-1][1][1]
    assert gsp.read_state((backup / "Virtual Families1.ldw").read_bytes()).label == "Normal"
    window._vf1_close()
    # Closing it looks again: both of the old backup's saves are at Normal now. Choose saves… adds a live save,
    # which is listed and left as it is.
    assert dialog._vf1_pause_backups_box.cget("text").startswith("Set the game speed to Paused in 2 backed-up save(s)")
    picked = [str(save / "Virtual Families2.ldw")]
    monkeypatch.setattr(gui.filedialog, "askopenfilenames", lambda **k: picked)
    dialog._vf1_pick_saves()
    assert dialog._vf1_pick_label.cget("text") == "Set other saves to Paused: 1 chosen"
    dialog._vf1_pause_now()
    assert "Set the game speed to Paused in 3 save(s)?" in asked[-1][1] and "Only the backups' copies" in asked[-1][1]
    text = app.shown[-1][1][1]
    assert text.startswith("Game speed set to Paused in 2 save(s)") and "Virtual Families2.ldw (not a family's save" in text
    assert snapshot(save) == live
    assert gsp.unpaused_backup_saves(save) == [] and not dialog._vf1_pause_backups_var.get()
    assert dialog._vf1_pick_label.cget("text") == "Set other saves to Paused: none chosen"
    dialog.destroy()


def test_the_backup_speed_button_is_off_without_backups(app, save):
    speed_saves(save)
    dialog = app._show_speed_dialog(app._save_folders()[1])
    assert str(dialog._vf1_backup_speed_button.cget("state")) == "disabled"
    assert not dialog._vf1_pause_backups_var.get() and str(dialog._vf1_pause_button.cget("state")) == "disabled"
    assert app._backup_speed_dialog(dialog, save) is None
    dialog.destroy()


# ------------------------------------------------------------------ Family Tree Maker


def test_the_family_tree_maker_is_on_the_tools_tab_with_a_question_mark(app):
    tools = app.root.nametowidget(app.sections.tabs()[2])
    assert "Family Tree Maker..." in text_of(tools) and "family_tree" in app.help_keys


def test_the_tools_tab_is_laid_out_as_the_virtual_villagers_patchers(app):
    """One box for the game: the save folders found, then the save tools in a row and the family and game tools in
    the next, each link with its "?"; no Refresh link (the line is read again whenever the tab is shown)."""
    tools = app.root.nametowidget(app.sections.tabs()[2])
    links = [w.cget("text") for w in walk(tools) if w.winfo_class() == "TLabel" and str(w.cget("style")) == "Link.TLabel"]
    # Add Earlier Deaths to Revive... and Unicode Font... moved down a row: their rows ran past the box's edge.
    assert links == ["Back Up Saves...", "Restore Saves...", "Copy Player Slot...", "Rename Family...", "Game Speed...",
                     "Family Tree Maker...", "Last Names...", "Game Mechanics...", "Picture Studio...", "Game Text...",
                     "Translations...", "Skin Tones...", "Unicode Font...", "Custom Event Library...",
                     "Backups...", "Check Saves & Logs...", "Repair Saves & Logs...",
                     "Add Earlier Deaths to Revive...", "Save Folder...", "Write Family Roster...", "Custom Stuff...",
                     "Move Files to Save Folders...", "How to Use..."]
    assert "Refresh" not in text_of(tools)
    boxes = [w.cget("text") for w in walk(tools) if w.winfo_class() == "TLabelframe"]
    assert boxes == [gui.TOOLS_GAME_TITLE, "How to Use"]


# ------------------------------------------------------------------ How to Use... and Add Earlier Deaths to Revive


def test_move_files_to_save_folders_moves_the_ticked_folders(app, save):
    """The patcher's files get their short names, backed up first; the finished window says how many."""
    # the kids file is this fixture's stand-in, no real one
    before = snapshot(save)
    dialog = app.move_files()
    assert "move_files" in app.help_keys and [f for f, _var in dialog._vf1_choices] == [save]
    dialog._vf1_choices[0][1].set(False)
    dialog._vf1_start()
    assert "Tick at least one" in app.shown[-1][1][1] and snapshot(save) == before
    dialog._vf1_choices[0][1].set(True)
    dialog._vf1_start()
    assert (save / layout.SHORT / "Save 1" / "Settings.ini").read_text() == "[Slot]\nA=1\n"
    assert not (save / layout.DATA / "Slot 1.ini").exists()
    backup, = sb.list_backups(save)
    assert backup.before_short_names and backup.label.endswith("(before moving files)")
    results = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    (folder, text, good), = results._vf1_outcomes
    assert folder == save and good and "moved to short names" in text and backup.path.name in text
    results.destroy()


def test_move_files_with_the_game_running_moves_nothing(app, save, monkeypatch):
    before = snapshot(save)
    monkeypatch.setattr(sb, "WindowsProcesses", Running)
    outcomes = app._run_move_files([save])
    assert snapshot(save) == before and not outcomes[0][2] and "is running" in outcomes[0][1]


def test_patching_moves_the_files_and_the_finished_window_says_so(app, save, monkeypatch):
    summary = {"modded_save_dir": str(save)}
    app._move_files_after_patch(summary)
    assert layout.in_use(save) and "moved to short names" in summary["save_files_note"]
    app._move_files_after_patch(summary)
    assert summary["save_files_note"] == "Every file has its short name already."


def test_how_to_use_lists_every_topic_and_shows_the_one_chosen(app):
    import vf1_how_to_use as how
    window = app.show_how_to_use_guide()
    listed = window._vf1_topics.get(0, "end")
    for key in how.keys():
        assert "  " + how.control_title(key) in listed
    assert "-- Tools --" in listed and "-- Patching --" in listed
    assert "  Skin Tones window" in listed                         # skin_tones_window
    assert "Getting started" in window._vf1_page.get("1.0", "end")
    assert app.show_how_to_use_guide() is window                 # one window
    window.destroy()


def test_add_earlier_deaths_to_revive_picks_folders_records_and_reads_the_saves_only(app, save):
    import vf1_revive_backfill as rb
    from test_revive_backfill import couple
    from test_vf1_save import build_save, family_record, peep, villager_record
    villagers = {
        0: villager_record(name="Ann", sex=1, age=600, head=43, body=3),
        1: villager_record(name="Bob", sex=0, age=620, head=12, body=19),
        2: villager_record(name="Cal", sex=0, present=0, age=163, head=11, body=12, health=0, cause=0,
                           p1="Joey", p2="Ann", fertility=91, wants=12),
    }
    kids = [peep("Cal", sex=0, head=11, body=12, slot=-1)]
    (save / "Virtual Families1.ldw").write_bytes(build_save(villagers, [family_record(*couple(), kids)]))
    before = (save / "Virtual Families1.ldw").read_bytes()
    assert "revive_backfill" in app.help_keys
    dialog = app.revive_backfill()
    assert dialog.title() == "Add Earlier Deaths to Revive"
    assert {f.name: v.get() for f, v in dialog._vf1_choices} == {"Virtual Families - Modded": True}
    dialog._vf1_start()
    assert (save / "Virtual Families1.ldw").read_bytes() == before
    side = rb.read_sidecar(rb.sidecar_path(save, 1).read_bytes())
    assert [rb.Snapshot(e).name for e in side.entries] == ["Cal"]
    assert app.status_var.get() == "Add Earlier Deaths to Revive: 1 save folder(s) read."
    results = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)
               and w.title() == "Add Earlier Deaths to Revive"]
    shown = "\n".join(text_of(results[-1]))
    assert "Virtual Families1.ldw: recorded" in shown and "    Cal: returns at " in shown
    for w in results:
        w.destroy()


def test_add_earlier_deaths_to_revive_needs_a_ticked_folder(app):
    dialog = app.revive_backfill()
    for _folder, var in dialog._vf1_choices:
        var.set(False)
    dialog._vf1_start()
    assert app.shown[-1][1][1] == "Tick at least one save folder."
    dialog.destroy()
