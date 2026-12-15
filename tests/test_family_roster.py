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
import vf1_tree_memory as tree_memory
from test_vf1_save import FIXTURES

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "family_roster" / "vf1_generation6_left_home.txt"
WHEN = datetime(2026, 12, 14, 9, 30, 0)
FOLDER = "Virtual Families - Modded"
SLOT = 1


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
    assert written.paths == [path] and written.people == 6 and not written.removed
    assert text_of(path) == GOLDEN.read_text(encoding="utf-8")
    assert sorted(p.name for p in path.parent.iterdir()) == ["Family Roster.txt"]


def test_the_real_save_lists_its_six_family_members_at_home_and_no_one_else(tmp_path):
    """43 family members in the records: 35 died or no longer in the house, Input and Dico alive but left home (the
    save's left-home flag), and six at home -- the six listed."""
    folder = make_save_folder(tmp_path)
    village = gen.load_village(folder, gen.GAME, 1)
    assert len(village.known()) == 43 and sorted(p.name for p in village.known() if p.left_home) == ["Dico", "Input"]
    text = text_of(roster.write_roster(folder, 1, when=WHEN).paths[0])
    names = [b.split("\n")[1][len("  Name: "):] for b in blocks(text)]
    assert sorted(names) == ["Bengor", "Fabiana", "Francone", "Pennella", "Tilde", "Vesta"]
    assert "\nFamily members at home: 6\n" in text
    for gone in ("Input", "Dico", "Soonie", "Franco", "Gregor"):
        assert f"  Name: {gone}\n" not in text, gone


def test_each_field_is_read_from_the_save_and_the_patchers_files(tmp_path):
    text = text_of(roster.write_roster(make_save_folder(tmp_path), 1, when=WHEN).paths[0])
    by_name = {b.split("\n")[1][len("  Name: "):]: b for b in blocks(text)}
    vesta = by_name["Vesta"]
    for line in ("  Generation: VI", "  Sex: Female", "  Spouse: Bengor", "  Parents:", "  Revived: no"):
        assert line + "\n" in vesta + "\n", (line, vesta)
    assert "  Revived: yes" in by_name["Pennella"] and "  Skin tone: Deep brown" in by_name["Pennella"]
    assert "  Career: Silverware Polisher, Master" in by_name["Bengor"]
    assert "Parents:" not in by_name["Bengor"]          # married in, no recorded parents: no block
    assert "Alive:" not in text and "Left home" not in text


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
                                         "Written: 2026-12-14 09:30:00\nFamily members at home: 0\n\n")


# ------------------------------------------------------------------ only the living, like Virtual Villagers
def every_kind_of_member() -> gen.Village:
    """One family member of each kind the records hold: at home (one expecting twins, one adopted, one revived), and
    gone -- died, left home for college or Boarding School (alive, the save's left-home flag), taken by The Talent
    Scout, divorced away, no longer in the house -- and two babies on the way."""
    P = gen.Person
    people = {
        0: P(0, "Athome", 10, 11, sex="Male", age=800, alive=True, birth_record=0, partner=1),
        1: P(1, "Widow", 12, 13, sex="Female", age=700, gone="died", cause="Old age", birth_record=1),
        2: P(2, "College", 14, 15, sex="Female", age=360, alive=True, left_home=True, father=0, mother=1,
             left_how="College is going to college!", birth_record=2),
        3: P(3, "Boarding", 16, 17, sex="Male", age=240, alive=True, left_home=True, father=0, mother=1,
             left_how="Boarding School", birth_record=3),
        4: P(4, "Scouted", 18, 19, sex="Female", age=300, gone="left", left_home=True, father=0, mother=1,
             event="The Talent Scout", birth_record=4),
        5: P(5, "Divorced", 20, 21, sex="Female", age=600, gone="left", divorced=True, partner=0,
             event="Divorce Spouse", birth_record=5),
        6: P(6, "Gone", 22, 23, sex="Male", age=500, gone="left", birth_record=6),
        7: P(7, "Mother", 24, 25, sex="Female", age=520, alive=True, expecting=True, partner=0, birth_record=7),
        8: P(8, "Unborn", 26, 27, sex="Male", upcoming=True, father=0, mother=7, birth_record=8),
        9: P(9, "Unborn twin", 28, 29, sex="Female", upcoming=True, father=0, mother=7, birth_record=9),
        10: P(10, "Adoptee", 30, 31, sex="Male", age=100, alive=True, adopted=True, event="The Little Visitor",
              birth_record=10),
        11: P(11, "Revived", 32, 33, sex="Female", age=420, alive=True, father=0, mother=1, birth_record=11),
    }
    village = gen.Village(gen.GAME, 1, "Everykind", people)
    gen.finish(village)
    return village


def test_only_the_living_at_home_are_listed_like_the_virtual_villagers_roster(tmp_path):
    """The owner (#40): "Only the living, like VV". The Virtual Villagers roster writes a villager only when
    living_villager passes (native/population_export/population_export.c:983-988, used at 1731): a live record of the
    village, not a look-alike, health above 0. So the roster lists the family members living at home; the dead, those
    who left home or the house, and the babies not yet born stay in the logs and the family tree."""
    written = roster.write_roster(tmp_path, 1, when=WHEN, village=every_kind_of_member())
    text = text_of(written.paths[0])
    names = [b.split("\n")[1][len("  Name: "):] for b in blocks(text)]
    assert sorted(names) == ["Adoptee", "Athome", "Mother", "Revived"]
    assert written.people == 4 and "\nFamily members at home: 4\n" in text
    for gone in ("Widow", "College", "Boarding", "Scouted", "Divorced", "Gone", "Unborn", "Unborn twin"):
        assert f"  Name: {gone}\n" not in text, gone
    for word in ("Alive:", "Cause of death", "Left home", "(at death)"):
        assert word not in text, word
    by_name = {b.split("\n")[1][len("  Name: "):]: b for b in blocks(text)}
    # The departed are still named where a living member's own block names them, as Virtual Villagers' Parents.
    assert "  Spouse: Widow\n" in by_name["Athome"] and "    Mother: Widow\n" in by_name["Revived"]
    assert "  Expecting: yes\n  Babies on the way: 2\n" in by_name["Mother"]
    assert roster.describe(written).startswith("Write Family Roster: Everykind (Save 1): 4 family members at home ")


# ------------------------------------------------------------------ 256 a file
def test_a_family_over_256_people_goes_on_in_a_second_file(tmp_path):
    written = roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    first, second = written.paths
    assert first.name == "Family Roster.txt" and second.name == "Family Roster 2.txt"
    one, two = text_of(first), text_of(second)
    assert len(blocks(one)) == 256 and len(blocks(two)) == 44
    assert "File 1 of 2: family members 1 to 256\n" in one and "File 2 of 2: family members 257 to 300\n" in two
    assert blocks(two)[0].startswith("Family member 257\n  Name: Member 257\n")
    assert "Family members at home: 300\n" in one and "Family members at home: 300\n" in two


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


def test_a_replace_that_fails_part_way_puts_the_earlier_files_back(tmp_path, monkeypatch):
    """File 2 open in another program: file 1, already replaced, gets its old text back."""
    roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    folder = roster.roster_folder(tmp_path, 1)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    real = os.replace
    replaced = []

    def second_locked(source, destination):
        replaced.append(os.path.basename(destination))
        if len(replaced) == 2:
            raise PermissionError(13, "The file is open in another program")
        return real(source, destination)
    monkeypatch.setattr(roster.os, "replace", second_locked)
    with pytest.raises(PermissionError):
        roster.write_roster(tmp_path, 1, when=datetime(2026, 12, 15, 8, 0, 0), village=synthetic(400))
    monkeypatch.undo()
    assert replaced[:2] == ["Family Roster.txt", "Family Roster 2.txt"]
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def test_a_first_roster_that_fails_part_way_leaves_no_file(tmp_path, monkeypatch):
    real = os.replace
    replaced = []

    def second_locked(source, destination):
        replaced.append(os.path.basename(destination))
        if len(replaced) == 2:
            raise PermissionError(13, "The file is open in another program")
        return real(source, destination)
    monkeypatch.setattr(roster.os, "replace", second_locked)
    with pytest.raises(PermissionError):
        roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    monkeypatch.undo()
    assert list(roster.roster_folder(tmp_path, 1).iterdir()) == []


def test_a_spouse_only_the_family_tree_remembers_is_named_but_never_listed(tmp_path):
    """A childless spouse who died and whose record a new spouse took: the Family Tree Maker's tree file remembers
    them, so the living partner's block names them as the tree does; the dead are still not listed, and the tree
    file is only read."""
    folder = make_save_folder(tmp_path)
    village = gen.load_village(folder, gen.GAME, SLOT, remember=True)      # the tree opened once: its file
    people = village.people
    g = next(g for g in sorted(village.couples, reverse=True) if roster.at_home(people[village.couples[g][0]]))
    head = people[village.couples[g][0]]
    path = tree_memory.tree_file(folder, SLOT)
    data = tree_memory.read_tree_file(path)
    members = data["members"]
    seen = members["list"][0]["first_seen"]
    members["list"].append({
        "mid": members["next"], "seat": f"g{g}.p2#1", "displaced": True, "state": "died", "name": "Bob",
        "head": 3, "body": 4, "sex": "Male" if head.sex == "Female" else "Female", "first_seen": seen,
        "last_seen": seen, "left": "Died (the game takes a parent who dies with no children out of its Family Tree).",
        "left_seen": seen})
    members["next"] += 1
    tree_memory.write_tree_file(path, data)
    kept = lp.long_path(path).read_bytes()
    text = text_of(roster.write_roster(folder, SLOT, when=WHEN).paths[0])
    block = next(b for b in blocks(text) if f"\n  Name: {head.name}\n" in b + "\n")
    assert "  Spouse: Bob\n" in block + "\n", block
    assert "  Name: Bob\n" not in text
    assert lp.long_path(path).read_bytes() == kept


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
    assert roster.describe(written) == (f"Write Family Roster: Lorsieab2 (Save 1): 6 family members at home "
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
        assert lp.long_path(path).is_file() and len(blocks(text_of(path))) == 6
        log = app.log_text.get("1.0", "end")
        assert f"Write Family Roster: Lorsieab2 (Save 1): 6 family members at home written to {path}." in log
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
        assert len(blocks(text_of(path))) == 6
        assert logged and logged[0].startswith("Write Family Roster: Lorsieab2 (Save 1): 6 family members at home")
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
