"""Links on the way to the files other than logs that the save tools rewrite in place: the saves' sidecars (Children,
Revive, Skin Tones, Time Skip ...), the Names file, the Last Names file, the Family Tree Maker's tree file and the
reconciliation's answers file (tests/test_link_safe_log_edits.py has the logs).

Each of these files belongs with the save and with the others: a sidecar names the save's hash and size, the Names file
the save's short forms, the tree file the family. A tool that wrote some and skipped one behind a link would leave
them disagreeing, so a tool that would write one through a link (a junction or a symbolic link, the file or any folder
from the save folder down: vf1_long_paths.link_in_the_way) refuses with nothing changed, before its backup: Rename
Family, Last Names, Repair Saves & Logs, Skin Tones, Game Speed, the answers file. The Family Tree Maker's memory
(vf1_tree_memory.remember) only adds to what the save shows, so a tree file behind a link is left alone with a note.
The reconciliation report refused for a link gets a Run Log line as well as the window's line.

The junctions are real (mklink /J), made only inside the test's own tmp_path, and point at a folder outside the save
folder whose files must stay byte for byte as they were. Each is removed by itself (os.rmdir on the link, never
recursively) in a finally. The tests skip when mklink /J cannot make one.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tkinter as tk
import types
from pathlib import Path

import pytest

import vf1_answered_questions as aq
import vf1_game_speed as gs
import vf1_genealogy as gen
import vf1_last_names as ln
import vf1_log_tools as lt
import vf1_long_paths as lp
import vf1_reconcile as rc
import vf1_reconcile_view as view
import vf1_rename_family as rf
import vf1_save_backup as sb
import vf1_save_layout as layout
import vf1_skin_tones as sk
import vf1_tree_memory as tm
from test_copy_slot import time_skip_file
from test_game_speed import PAUSED_SAVE, fixture as speed_fixture, unix_after
from test_reconcile import family, watched  # noqa: F401
from test_rename_family import options_bytes, slot_bytes
from test_skin_tones_tool import Folder as TonesFolder
from test_tree_last_names import NOW, Processes, folder  # noqa: F401

pytestmark = pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows'")

LINKED = "is a link (a junction or a symbolic link)"


@pytest.fixture
def junction(tmp_path):
    """make(link, target): a directory junction at ``link`` (inside tmp_path) pointing at ``target``; skips the test
    when mklink /J cannot make one. Each is removed by itself (os.rmdir on the link, never recursively) afterwards."""
    made: list[Path] = []

    def make(link: Path, target: Path) -> Path:
        assert link.is_relative_to(tmp_path) and target.is_relative_to(tmp_path)
        link.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        if result.returncode != 0 or not lp.is_link(link):
            pytest.skip(f"mklink /J is not available here: {result.stdout}{result.stderr}".strip())
        made.append(link)
        return link

    try:
        yield make
    finally:
        for link in reversed(made):
            if lp.is_link(link):
                os.rmdir(link)


def snapshot(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder`` (never through a link, never the Backups) and its bytes."""
    return {(here / name).relative_to(folder).as_posix(): (here / name).read_bytes()
            for here, dirs, files in lp.walk(folder) for name in files
            if sb.BACKUPS_FOLDER not in (here / name).relative_to(folder).parts}


def move_out(place: Path, outside: Path, junction) -> Path:
    """``place`` (a folder in the save folder) moved to ``outside`` with a sentinel, and a junction left in its stead."""
    outside.parent.mkdir(parents=True, exist_ok=True)
    if place.exists():
        shutil.move(str(place), str(outside))
    else:
        outside.mkdir(parents=True)
    (outside / "sentinel.txt").write_bytes(b"outside the save folder")
    return junction(place, outside)


# ------------------------------------------------------------------ the rule


def test_link_in_the_way_finds_a_link_from_the_root_down(tmp_path, junction):
    (tmp_path / "Outside").mkdir()
    link = junction(tmp_path / "Save" / "Data", tmp_path / "Outside")
    assert lp.link_in_the_way(tmp_path / "Save", [tmp_path / "Save" / "a.ldw", link / "b.dat"]) == link
    assert lp.link_in_the_way(tmp_path / "Save", [tmp_path / "Save" / "a.ldw", tmp_path / "Elsewhere" / "c"]) is None
    assert lp.link_in_the_way(link, [link / "b.dat"]) is None, "the root itself is the caller's"


# ------------------------------------------------------------------ the tools refuse


def test_rename_family_never_writes_the_names_file_through_a_link(tmp_path, junction):
    save = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    save.mkdir(parents=True)
    (save / "Virtual Families1.ldw").write_bytes(slot_bytes("Smith"))
    (save / "Virtual Families0.ldw").write_bytes(options_bytes(["Smith", "", "", "", ""]))
    move_out(layout.older_place(save, "Names"), tmp_path / "Outside", junction)
    before, outside = snapshot(save), snapshot(tmp_path / "Outside")
    with pytest.raises(rf.RenameError, match=re.escape(LINKED)):
        rf.rename_family(save, 1, "A Family Name Longer Than Nineteen", Processes(), NOW)
    assert snapshot(save) == before and snapshot(tmp_path / "Outside") == outside
    assert sb.list_backups(save) == [], "refused before the backup"


def test_last_names_never_write_the_last_names_file_through_a_link(folder, tmp_path, junction):  # noqa: F811
    move_out(layout.older_place(folder, ln.FOLDER), tmp_path / "Outside", junction)
    before, outside = snapshot(folder), snapshot(tmp_path / "Outside")
    one = next(m for m in ln.family_members(folder, 1) if " " not in m.name)
    with pytest.raises(ln.LastNamesError, match=re.escape(LINKED)):
        ln.give_last_names(folder, 1, {one.key: f"{one.name} Hopkins"}, processes=Processes(), now=NOW)
    with pytest.raises(ln.LastNamesError, match=re.escape(LINKED)):
        ln.give_last_names(folder, 1, {}, rule="mother", processes=Processes(), now=NOW)     # the rules alone
    assert snapshot(folder) == before and snapshot(tmp_path / "Outside") == outside


def test_repair_never_rewrites_the_tree_file_through_a_link(folder, tmp_path, junction):  # noqa: F811
    move_out(tm.tree_file(folder, 1).parent, tmp_path / "Outside", junction)
    before, outside = snapshot(folder), snapshot(tmp_path / "Outside")
    with pytest.raises(lt.LogToolError, match=re.escape(LINKED)):
        lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert snapshot(folder) == before and snapshot(tmp_path / "Outside") == outside
    assert sb.list_backups(folder) == [], "refused before the backup"


def test_skin_tones_never_write_their_file_through_a_link(tmp_path, junction):
    f = TonesFolder(tmp_path)
    move_out(f.tones.parent, tmp_path / "Outside", junction)
    before, outside = snapshot(f.folder), snapshot(tmp_path / "Outside")
    with pytest.raises(sk.SkinToneError, match=re.escape(LINKED)):
        f.set({0: 5})
    assert snapshot(f.folder) == before and snapshot(tmp_path / "Outside") == outside


def test_game_speed_never_rematches_a_sidecar_through_a_link(tmp_path, junction):
    save = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    save.mkdir(parents=True)
    data = speed_fixture(PAUSED_SAVE)
    (save / "Virtual Families1.ldw").write_bytes(data)
    skips = tmp_path / "Outside"
    move_out(layout.older_place(save, "Time Skip"), skips, junction)
    (skips / "Virtual Families1.ldw.dat").write_bytes(time_skip_file(data, 30, 2, True))
    before, outside = snapshot(save), snapshot(skips)
    with pytest.raises(gs.SpeedError, match=re.escape(LINKED)):
        gs.set_speed(save, 1, gs.NORMAL_NAME, Processes(), NOW, unix_after(data, 60))
    assert snapshot(save) == before and snapshot(skips) == outside


def test_the_answers_are_never_written_through_a_link(tmp_path, junction):
    save = tmp_path / "Save"
    save.mkdir()
    move_out(aq.path(save, 1).parent, tmp_path / "Outside", junction)
    outside = snapshot(tmp_path / "Outside")
    asked = [aq.Question("q1", "Which?", ["A", "B"], "Which?", ["A", "B"])]
    with pytest.raises(OSError, match=re.escape(LINKED)):
        aq.keep(save, 1, "Smith", asked, {"q1": "A"}, now=NOW)
    assert snapshot(tmp_path / "Outside") == outside


def test_the_tools_still_write_with_no_link(tmp_path):
    save = tmp_path / "Save"
    save.mkdir()
    asked = [aq.Question("q1", "Which?", ["A", "B"], "Which?", ["A", "B"])]
    assert aq.keep(save, 1, "Smith", asked, {"q1": "A"}, now=NOW) and aq.path(save, 1).is_file()


def test_the_tree_maker_never_saves_or_deletes_the_tree_through_a_link(folder, tmp_path, junction,  # noqa: F811
                                                                         monkeypatch):
    import vf1_family_tree_window as ftw
    move_out(tm.tree_file(folder, 1).parent, tmp_path / "Outside", junction)
    outside = snapshot(tmp_path / "Outside")
    shown: list[str] = []
    monkeypatch.setattr(ftw.messagebox, "showerror", lambda title, text, **kw: shown.append(text))
    me = types.SimpleNamespace(folder=folder, slot=1, game=1, _sure=lambda question: True,
                               _tree_file=lambda: tm.tree_file(folder, 1))
    me._link_refused = lambda paths: ftw.TreeEditor._link_refused(me, paths)
    assert ftw.TreeEditor._save_tree(me) is False
    ftw.TreeEditor._delete_tree(me)
    assert len(shown) == 2 and all(LINKED in text for text in shown), shown
    assert snapshot(tmp_path / "Outside") == outside


def test_the_tree_maker_makes_no_folder_through_a_link_higher_up(folder, tmp_path, junction,  # noqa: F811
                                                                 monkeypatch):
    """A link above the tree's folder (the save's Data folder), the tree's folder not made yet: Save and Delete
    refuse before any folder is made, so nothing appears in the place the link names."""
    import vf1_family_tree_window as ftw
    data = tm.tree_file(folder, 1).parent.parent
    shutil.rmtree(data)                                # no tree yet (the fixture's own folder: no link in it)
    move_out(data, tmp_path / "Outside", junction)
    before = sorted(p.relative_to(tmp_path / "Outside").as_posix() for p in (tmp_path / "Outside").rglob("*"))
    assert before == ["sentinel.txt"]
    shown: list[str] = []
    monkeypatch.setattr(ftw.messagebox, "showerror", lambda title, text, **kw: shown.append(text))
    me = types.SimpleNamespace(folder=folder, slot=1, game=1, _sure=lambda question: True)
    me._trees_folder = lambda: ftw.TreeEditor._trees_folder(me)
    me._tree_file = lambda: ftw.TreeEditor._tree_file(me)
    me._link_refused = lambda paths: ftw.TreeEditor._link_refused(me, paths)
    assert ftw.TreeEditor._save_tree(me) is False
    ftw.TreeEditor._delete_tree(me)
    assert len(shown) == 2 and all(LINKED in text for text in shown), shown
    after = sorted(p.relative_to(tmp_path / "Outside").as_posix() for p in (tmp_path / "Outside").rglob("*"))
    assert after == before, "no folder made through the link"


# ------------------------------------------------------------------ skipped with a word


def test_the_tree_memory_behind_a_link_is_neither_read_nor_written(folder, tmp_path, junction):  # noqa: F811
    move_out(tm.tree_file(folder, 1).parent, tmp_path / "Outside", junction)
    outside = snapshot(tmp_path / "Outside")
    village = gen.load_village(folder, slot=1, remember=True)
    assert any(LINKED in note for note in village.notes), village.notes
    assert snapshot(tmp_path / "Outside") == outside


@pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")
def test_a_report_refused_for_a_link_gets_a_run_log_line(watched, family, tmp_path, junction):  # noqa: F811
    from test_workers_never_touch_tk import _wait
    link = move_out(gen.slot_root(family, 1) / "Logs" / rc.REPORT_FOLDER, tmp_path / "Outside", junction)
    outside = snapshot(tmp_path / "Outside")
    logged: list[str] = []
    watched._vf1_run_log = logged.append
    window = tk.Toplevel(watched)
    var = tk.StringVar(window)
    view.show(window, var, family, 1)
    _wait(watched, lambda: var.get().startswith("Reconciliation (read-only)"))
    assert "The report could not be written" in var.get()
    assert logged == [f"Reconciliation: the report of Save 1 was not written: {lp.shown_path(link)} is a link (a "
                      "junction or a symbolic link) to another place, and nothing is ever written through a link.\n"]
    assert snapshot(tmp_path / "Outside") == outside
    window.destroy()


def test_the_patcher_window_hands_the_view_its_run_log():
    source = (Path(__file__).resolve().parents[1] / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    assert "self.root._vf1_run_log = self._append_log" in source
