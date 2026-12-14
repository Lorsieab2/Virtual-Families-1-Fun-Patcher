"""Write Family Roster (patcher/vf1_family_roster.py, the owner's #40): the Virtual Villagers patcher's Village
Population roster for one Virtual Families 1 save, written on demand from the Tools tab and the Family Tree Maker.

The roster of a real six-generation save (a fixture rebuilt from tests/fixtures/vf1_saves) is pinned word for word by
tests/fixtures/family_roster/vf1_generation6_left_home.txt. Every save and file here is in tmp_path."""
from __future__ import annotations

import json
import os
import re
import tkinter as tk
from datetime import datetime
from pathlib import Path

import pytest

import make_vf1_save_fixtures as fx
import test_skin_tones_tool as tst
import vf1_family_roster as roster
import vf1_genealogy as gen
import vf1_long_paths as lp
import vf1_skin_tones as sk
from test_vf1_save import FIXTURES

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "family_roster" / "vf1_generation6_left_home.txt"
WHEN = datetime(2026, 12, 14, 9, 30, 0)
FOLDER = "Virtual Families - Modded"


def six_generations() -> bytes:
    return fx.rebuild(json.loads((FIXTURES / "generation6_left_home.json").read_text("utf-8")))


def make_save_folder(base: Path) -> Path:
    """The six-generation family in Save 1, with its Skin Tones file and a Family History log that records one
    revival (Pennella)."""
    folder = base / FOLDER
    lp.long_path(folder).mkdir(parents=True, exist_ok=True)
    data = six_generations()
    lp.long_path(folder / "Virtual Families1.ldw").write_bytes(data)
    tones = sk.sidecar_path(folder, 1)
    lp.long_path(tones.parent).mkdir(parents=True, exist_ok=True)
    lp.long_path(tones).write_bytes(tst.build(data, tst.FAMILY))
    logs = gen.slot_root(folder, 1) / "Logs" / "Family History"
    lp.long_path(logs).mkdir(parents=True, exist_ok=True)
    lp.long_path(logs / "Family History 1.txt").write_bytes(
        b"Family: Lorsieab2 (Save 1)\r\n\r\n[2026-11-01 09:30:00] Revived 1\r\n  Name: Pennella\r\n  Age: 16\r\n"
        b"  Sex: Female\r\n  Head: 26\r\n  Body: 8\r\n  Age at death: 15\r\n  How: Revive a Family Member\r\n\r\n")
    return folder


def text_of(path: Path) -> str:
    raw = lp.long_path(path).read_bytes()
    assert b"\n" not in raw.replace(b"\r\n", b""), "Windows line ends only"
    return raw.decode("utf-8").replace("\r\n", "\n")


def blocks(text: str) -> list[str]:
    return [b for b in text.split("\n\n") if b.startswith("Family member ")]


def synthetic(count: int, tribe: str = "Bigfamily") -> gen.Village:
    """A family of ``count`` living people, none related (the roster only lists them)."""
    people = {k: gen.Person(k, f"Member {k + 1}", k % 50, k % 40, sex=("Male", "Female")[k % 2], age=400 + k,
                            alive=True, birth_record=k) for k in range(count)}
    village = gen.Village(gen.GAME, 1, tribe, people)
    gen.finish(village)
    return village


# ------------------------------------------------------------------ the file
def test_the_roster_of_a_real_six_generation_save_is_the_golden_file(tmp_path):
    folder = make_save_folder(tmp_path)
    written = roster.write_roster(folder, 1, when=WHEN)
    path = folder / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family Roster" / "Family Roster.txt"
    assert written.paths == [path] and written.people == 43 and written.living == 8 and not written.removed
    assert text_of(path) == GOLDEN.read_text(encoding="utf-8")
    assert sorted(p.name for p in path.parent.iterdir()) == ["Family Roster.txt"]


def test_each_field_is_read_from_the_save_and_the_patchers_files(tmp_path):
    text = text_of(roster.write_roster(make_save_folder(tmp_path), 1, when=WHEN).paths[0])
    by_name = {b.split("\n")[1][len("  Name: "):]: b for b in blocks(text)}
    vesta = by_name["Vesta"]
    for line in ("  Generation: VI", "  Sex: Female", "  Alive: yes", "  Spouse: Bengor", "  Parents:",
                 "  Revived: no"):
        assert line + "\n" in vesta + "\n", (line, vesta)
    assert "  Revived: yes" in by_name["Pennella"] and "  Skin tone: Deep brown" in by_name["Pennella"]
    assert "  Left home: yes" in by_name["Input"]
    assert "  Career: Silverware Polisher, Master" in by_name["Bengor"]
    founder = by_name["Soonie"]
    assert "  Alive: no (died)" in founder and "Parents:" not in founder        # no recorded parents: no block
    assert "  Alive: no (no longer in the house)" in by_name["Franco"]


def test_the_save_and_the_other_files_are_only_read(tmp_path):
    folder = make_save_folder(tmp_path)
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    roster.write_roster(folder, 1, when=WHEN)
    after = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    assert {p: b for p, b in after.items() if p in before} == before
    assert sorted(set(after) - set(before)) == [roster.roster_path(folder, 1)]


def test_writing_again_replaces_the_roster(tmp_path):
    folder = make_save_folder(tmp_path)
    path = roster.write_roster(folder, 1, when=WHEN).paths[0]
    roster.write_roster(folder, 1, when=datetime(2026, 12, 15, 8, 0, 0))
    assert "Written: 2026-12-15 08:00:00" in text_of(path)


def test_an_empty_family_writes_the_heading_and_no_one(tmp_path):
    written = roster.write_roster(tmp_path, 2, when=WHEN, village=synthetic(0, tribe=""))
    assert text_of(written.paths[0]) == ("Virtual Families 1 Family Roster\nFamily: (no name) (Save 1)\n"
                                         "Written: 2026-12-14 09:30:00\nFamily members: 0 (0 living)\n\n")


# ------------------------------------------------------------------ 256 a file
def test_a_family_over_256_people_goes_on_in_a_second_file(tmp_path):
    written = roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    first, second = written.paths
    assert first.name == "Family Roster.txt" and second.name == "Family Roster 2.txt"
    one, two = text_of(first), text_of(second)
    assert len(blocks(one)) == 256 and len(blocks(two)) == 44
    assert "File 1 of 2: family members 1 to 256\n" in one and "File 2 of 2: family members 257 to 300\n" in two
    assert blocks(two)[0].startswith("Family member 257\n  Name: Member 257\n")
    assert "Family members: 300 (300 living)" in one and "Family members: 300 (300 living)" in two


def test_a_smaller_family_deletes_the_files_a_larger_one_left(tmp_path):
    roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    folder = roster.roster_folder(tmp_path, 1)
    (folder / "Family Roster 3.txt").write_text("stale", encoding="utf-8")
    (folder / "Notes.txt").write_text("the player's own", encoding="utf-8")
    written = roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(10))
    assert sorted(p.name for p in written.removed) == ["Family Roster 2.txt", "Family Roster 3.txt"]
    assert sorted(p.name for p in folder.iterdir()) == ["Family Roster.txt", "Notes.txt"]
    assert "File 1 of" not in text_of(written.paths[0]) and len(blocks(text_of(written.paths[0]))) == 10


# ------------------------------------------------------------------ .tmp, then replace
def test_a_failed_replace_leaves_the_old_roster_and_no_temporary_file(tmp_path, monkeypatch):
    folder = make_save_folder(tmp_path)
    path = roster.write_roster(folder, 1, when=WHEN).paths[0]
    old = lp.long_path(path).read_bytes()

    def refuse(*_args):
        raise PermissionError("the file is open in another program")
    monkeypatch.setattr(roster.os, "replace", refuse)
    with pytest.raises(PermissionError):
        roster.write_roster(folder, 1, when=datetime(2026, 12, 15, 8, 0, 0))
    assert lp.long_path(path).read_bytes() == old
    assert sorted(p.name for p in path.parent.iterdir()) == ["Family Roster.txt"]


def test_a_write_that_fails_part_way_publishes_nothing(tmp_path, monkeypatch):
    roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    folder = roster.roster_folder(tmp_path, 1)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    real = roster._write_file
    calls = []

    def second_fails(path, text):
        calls.append(path.name)
        if len(calls) == 2:
            real(path, text[:100])                  # half a file on the disk, then the disk is full
            raise OSError(28, "There is not enough space on the disk")
        real(path, text)
    monkeypatch.setattr(roster, "_write_file", second_fails)
    with pytest.raises(OSError):
        roster.write_roster(tmp_path, 1, when=datetime(2026, 12, 15, 8, 0, 0), village=synthetic(400))
    assert [re.sub(r"\.[0-9]+-[0-9]+-[0-9]+\.tmp$", ".tmp", name) for name in calls] == \
        ["Family Roster.txt.tmp", "Family Roster 2.txt.tmp"]
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def test_an_unreadable_save_writes_nothing(tmp_path):
    (tmp_path / "Virtual Families1.ldw").write_bytes(b"broken")
    with pytest.raises(gen.GenealogyError):
        roster.write_roster(tmp_path, 1)
    assert not lp.long_path(roster.roster_folder(tmp_path, 1)).exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows' path length limit")
def test_a_save_folder_past_the_path_limit(tmp_path):
    deep = tmp_path / ("a long folder name " * 6).strip() / ("another long folder " * 6).strip()
    folder = make_save_folder(deep)
    written = roster.write_roster(folder, 1, when=WHEN)
    assert lp.too_long(written.paths[0])
    assert text_of(written.paths[0]) == GOLDEN.read_text(encoding="utf-8")
    assert "\\\\?\\" not in roster.describe(written) and str(written.paths[0]) in roster.describe(written)


def test_the_run_log_line_names_the_family_the_count_and_the_file(tmp_path):
    written = roster.write_roster(make_save_folder(tmp_path), 1, when=WHEN)
    assert roster.describe(written) == (f"Write Family Roster: Lorsieab2 (Save 1): 43 family members (8 living) "
                                        f"written to {written.paths[0]}.")
    two = roster.write_roster(tmp_path, 2, when=WHEN, village=synthetic(300))
    assert "(and 1 more files beside it)" in roster.describe(two)


# ------------------------------------------------------------------ the windows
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
def app(tk_root, tmp_path, monkeypatch):
    import vf1_patcher_gui as gui
    import vf1_save_backup as sb
    documents = tmp_path / "Documents"
    make_save_folder(documents / "LDW")
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: documents)
    top = tk.Toplevel(tk_root)
    top.withdraw()
    window = gui.VF1PatcherGUI(top)
    window._open_work_wait = lambda label: None
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    window.shown = shown
    window.save = documents / "LDW" / FOLDER
    yield window
    for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
        tk_root.tk.call("after", "cancel", pending)
    top.destroy()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def test_write_family_roster_is_on_the_tools_tab_with_a_question_mark(app):
    tools = app.root.nametowidget(app.sections.tabs()[2])
    links = [w.cget("text") for w in walk(tools) if w.winfo_class() == "TLabel"]
    assert "Write Family Roster..." in links and "family_roster" in app.help_keys


def test_the_dialog_writes_the_chosen_familys_roster_and_logs_it(app):
    dialog = app.write_family_roster()
    try:
        texts = [w.cget("text") for w in walk(dialog) if w.winfo_class() in ("TButton", "TLabel")]
        assert "Write Family Roster" in texts and "Close" in texts
        assert dialog._vf1_slot_list.get(0).startswith("Save 1: Lorsieab2")
        assert str(dialog._vf1_go_button.cget("state")) == "normal"
        dialog._vf1_start()
        path = roster.roster_path(app.save, 1)
        assert lp.long_path(path).is_file() and len(blocks(text_of(path))) == 43
        log = app.log_text.get("1.0", "end")
        assert f"Write Family Roster: Lorsieab2 (Save 1): 43 family members (8 living) written to {path}." in log
        assert app.shown[-1][0] == "showinfo" and str(path) in app.shown[-1][1][1]
        assert "Write Family Roster" in app.status_var.get()
    finally:
        dialog.destroy()


def test_a_failed_write_is_shown_and_logged_and_leaves_nothing(app, monkeypatch):
    def refuse(*_args):
        raise PermissionError("the file is open in another program")
    monkeypatch.setattr(roster.os, "replace", refuse)
    dialog = app.write_family_roster()
    try:
        dialog._vf1_start()
        assert app.shown[-1][0] == "showerror" and "another program" in app.shown[-1][1][1]
        assert "ERROR: Write Family Roster" in app.log_text.get("1.0", "end")
        assert not any(lp.long_path(roster.roster_folder(app.save, 1)).iterdir())
    finally:
        dialog.destroy()


def test_no_family_saves_are_reported(app):
    import shutil
    shutil.rmtree(lp.long_path(app.save))
    assert app.write_family_roster() is None
    assert app.shown[-1][0] == "showinfo" and "No modded family saves" in app.shown[-1][1][1]


def test_the_family_tree_makers_tools_menu_writes_the_roster(tk_root, tmp_path, monkeypatch):
    import vf1_family_tree as ft
    import vf1_family_tree_window as w
    from test_family_tree import FakeApp
    shown = []
    monkeypatch.setattr(w.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    folder = make_save_folder(tmp_path)
    village = gen.load_village(folder, gen.GAME, 1)
    fake = FakeApp(tk_root)
    logged = []
    fake._append_log = logged.append
    ed = w.TreeEditor(fake, folder, gen.GAME, 1, gen.GAME_TITLE, None, village, ft.Edits())
    try:
        ed.withdraw()
        menu = ed.nametowidget(ed.cget("menu"))
        names = [menu.entrycget(k, "label") for k in range(menu.index("end") + 1)]
        tools = ed.nametowidget(menu.entrycget(names.index("Tools"), "menu"))
        labels = {tools.entrycget(k, "label"): k for k in range(tools.index("end") + 1) if tools.type(k) == "command"}
        assert "Write Family Roster" in labels
        tools.invoke(labels["Write Family Roster"])
        path = roster.roster_path(folder, 1)
        assert len(blocks(text_of(path))) == 43
        assert logged and logged[0].startswith("Write Family Roster: Lorsieab2 (Save 1): 43 family members")
        assert "Family Roster" in ed.status.get() and str(path) in shown[-1][1]
    finally:
        ed.destroy()


def test_rosters_written_at_once_are_whole_and_leave_no_temporary_file(tmp_path):
    """Four writes of one save's roster (two files each) released together by a barrier, many rounds: no error, both
    files whole, and no temporary file left."""
    import threading
    village = synthetic(300)
    for round_ in range(15):
        folder = tmp_path / f"Round {round_}"
        barrier, errors = threading.Barrier(4), []

        def write() -> None:
            try:
                barrier.wait()
                roster.write_roster(folder, 1, when=WHEN, village=village)
            except BaseException as exc:            # noqa: BLE001 (any error fails the test, below)
                errors.append(exc)

        threads = [threading.Thread(target=write) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert errors == []
        target = roster.roster_folder(folder, 1)
        assert sorted(p.name for p in target.iterdir()) == ["Family Roster 2.txt", "Family Roster.txt"]
        assert len(blocks(text_of(target / "Family Roster.txt"))) == 256
        assert len(blocks(text_of(target / "Family Roster 2.txt"))) == 44
