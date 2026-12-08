"""Repair Saves & Logs' backfills and its checklist (patcher/vf1_log_tools.py, vf1_patcher_gui.py), ported from the
Virtual Villagers patcher's _repair_checklist, vv_missing_deaths and the revival backfill it runs inside Repair:

* Missing Death records: a family member the save's Family Tree shows dead with no Death record in the Family History
  log gets one, marked as recorded afterwards (docs/FAMILY_HISTORY.md); never guessed.
* Revive records: Check says "N who died have no Revive record"; Repair runs Add Earlier Deaths to Revive's backfill
  (vf1_revive_backfill) for this family's saves only.
* The checklist always opens; every kind is a row (disabled, with a gray note, when it has nothing to do); a long
  preview shows 8 lines, "... and N more" and Show the list...; Backups... and Game speed... rows.

Every save, log and folder here is synthetic, built in tmp_path; no real save, game or process is touched.
"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from pathlib import Path

import pytest

import vf1_genealogy as gen
import vf1_log_tools as lt
import vf1_revive_backfill as rb
import vf1_save_backup as sb
from test_vf1_save import build_save, family_record, peep, villager_record

NOW = datetime(2026, 12, 8, 12, 0, 0)


class Processes:
    def __init__(self, running=False):
        self.running = running

    def find(self, exe_name):
        return [4242] if self.running else []


def log_path(folder: Path, k: int = 1) -> Path:
    path = gen.slot_root(folder, 1) / "Logs" / "Family History" / f"Family History {k}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


BIRTH = ("[2021-01-01 10:00:00] Birth 1\r\n  Child: Dee\r\n    Sex: Female\r\n    Head: 13\r\n    Body: 14\r\n"
         "  Mother: Ann\r\n    Head: 43\r\n    Body: 3\r\n  Father: Bob\r\n    Head: 12\r\n    Body: 19\r\n"
         "  Born as: Single birth\r\n  Generation: 1\r\n\r\n")


def death(n, name, sex, head, body, role="Child"):
    return (f"[2021-04-01 06:00:00] Death {n}\r\n  Name: {name}\r\n  Age at death: 8\r\n  Sex: {sex}\r\n"
            f"  Cause of death: Old age\r\n  Head: {head}\r\n  Body: {body}\r\n  Family role: {role}\r\n"
            f"  Generation: 1\r\n\r\n")


def write_log(folder: Path, records: str) -> Path:
    path = log_path(folder)
    path.write_bytes(("Family: Testfamily (Save 1)\r\n" + records).encode("utf-8"))
    return path


def make_folder(root: Path, kids=None, villagers=None) -> Path:
    """Slot 1: Ann and Bob; Cal (child) died, his place in the Family Tree -1 and his record still in the save; Dee
    (child) alive."""
    folder = root / "Documents" / "LDW" / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    villagers = villagers or {
        0: villager_record(name="Ann", sex=1, age=600, head=43, body=3),
        1: villager_record(name="Bob", sex=0, age=620, head=12, body=19),
        2: villager_record(name="Cal", sex=0, present=0, age=163, head=11, body=12, health=0, cause=0,
                           p1="Joey", p2="Ann"),
        3: villager_record(name="Dee", sex=1, age=240, head=13, body=14),
    }
    kids = kids if kids is not None else [peep("Cal", sex=0, head=11, body=12, slot=-1),
                                          peep("Dee", sex=1, head=13, body=14, slot=3)]
    couple = (peep("Ann", sex=1, head=43, body=3, slot=0, index=-1), peep("Bob", sex=0, head=12, body=19, slot=1))
    (folder / "Virtual Families1.ldw").write_bytes(build_save(villagers, [family_record(*couple, kids)]))
    return folder


@pytest.fixture
def folder(tmp_path):
    return make_folder(tmp_path)


def row(result, kind_id):
    return next(r for r in result.rows if r.id == kind_id)


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER not in p.relative_to(folder).parts}


# ------------------------------------------------------------------ Missing Death records


def test_a_death_the_family_tree_shows_with_no_record_is_added_as_recorded_afterwards(folder):
    log = write_log(folder, BIRTH)
    result = lt.check(folder, 1)
    fix = next(r for r in result.repairs if r.id == lt.MISSING_DEATHS_ID)
    assert fix.addition and fix.default and fix.found == 1
    assert row(result, lt.MISSING_DEATHS_ID).text == ("Add death records of family members the Family Tree shows dead "
                                                      "with none written: 1 decided")
    assert "1 family member(s) the Family Tree shows dead have no Death record" in result.text
    before = log.read_bytes()
    lt.repair(folder, 1, {lt.MISSING_DEATHS_ID}, processes=Processes(), now=NOW)
    added = log.read_bytes()[len(before):].decode("utf-8")
    assert added.startswith(
        "[backfilled, no date] Death 1\r\n"
        "  Name: Cal\r\n  Sex: Male\r\n  Head: 11\r\n  Body: 12\r\n  Family role: Child\r\n  Generation: 1\r\n"
        "  Note: Recorded afterwards (from the save's Family Tree: no date, age at death or cause of death)\r\n\r\n"
        "[2026-12-08 12:00:00] Repaired 1\r\n"
        "  Repair: Death records of family members the Family Tree shows dead with none written\r\n"
        "    Changed: Cal (Male, head 11, body 12): child of generation 1 in the Family Tree, which shows them dead\r\n")
    assert log.read_bytes().startswith(before), "nothing already written is changed"
    again = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in again.repairs] and again.wrong == 0
    assert row(again, lt.MISSING_DEATHS_ID).note == "everyone the Family Tree shows dead has a Death record."


def test_a_death_record_already_written_counts_whatever_body_it_names(folder):
    """The tree keeps the look a person had when entered; their Death record has the look they died with."""
    write_log(folder, BIRTH + death(1, "Cal", "Male", 11, 30))
    result = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in result.repairs]


def test_the_numbers_go_on_from_the_logs_highest_death(folder):
    log = write_log(folder, BIRTH + death(4, "Zed", "Male", 1, 1))
    lt.repair(folder, 1, {lt.MISSING_DEATHS_ID}, processes=Processes(), now=NOW)
    assert b"[backfilled, no date] Death 5\r\n  Name: Cal\r\n" in log.read_bytes()


def test_namesakes_that_cannot_be_told_apart_are_never_guessed(tmp_path):
    kids = [peep("Cal", sex=0, head=11, body=12, slot=-1), peep("Cal", sex=0, head=11, body=9, slot=-1)]
    folder = make_folder(tmp_path, kids=kids)
    write_log(folder, BIRTH + death(1, "Cal", "Male", 11, 12))
    result = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in result.repairs]
    assert "which one has none cannot be told, so nothing is added" in result.text


def test_namesakes_told_apart_by_their_head_get_only_the_missing_record(tmp_path):
    kids = [peep("Cal", sex=0, head=11, body=12, slot=-1), peep("Cal", sex=0, head=7, body=9, slot=-1)]
    folder = make_folder(tmp_path, kids=kids)
    write_log(folder, BIRTH + death(1, "Cal", "Male", 11, 12))
    fix = next(r for r in lt.check(folder, 1).repairs if r.id == lt.MISSING_DEATHS_ID)
    assert fix.lines == ["Cal (Male, head 7, body 9): child of generation 1 in the Family Tree, which shows them dead"]


def test_only_the_dead_and_only_with_a_log(folder):
    result = lt.check(folder, 1)                                             # no log: none is started
    assert lt.MISSING_DEATHS_ID not in [r.id for r in result.repairs]
    assert row(result, lt.MISSING_DEATHS_ID).note == "there is no Family History log to add them to."
    alive = make_folder(folder.parent.parent.parent / "other", kids=[peep("Dee", sex=1, head=13, body=14, slot=3)])
    write_log(alive, BIRTH)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in lt.check(alive, 1).repairs]


def test_records_of_an_evicted_family_do_not_count(folder):
    evicted = death(1, "Cal", "Male", 11, 12) + ("[2021-05-01 06:00:00] Evict Family 1\r\n  Family members: Cal\r\n"
                                                 "  Generation: 1\r\n\r\n")
    write_log(folder, evicted + BIRTH)
    assert lt.MISSING_DEATHS_ID in [r.id for r in lt.check(folder, 1).repairs]


# ------------------------------------------------------------------ Revive records


def test_check_says_who_died_with_no_revive_record_and_repair_adds_them_for_this_family_only(folder):
    other = folder / "Virtual Families2.ldw"
    other.write_bytes((folder / "Virtual Families1.ldw").read_bytes())       # another family, also with a death
    result = lt.check(folder, 1)
    assert "1 who died have no Revive record: Cal." in result.text
    fix = next(r for r in result.repairs if r.id == lt.REVIVE_ID)
    assert fix.addition and fix.default and fix.found == 1
    assert row(result, lt.REVIVE_ID).text == "Add revive records of family members who died with none made: 1 decided"
    lt.repair(folder, 1, {lt.REVIVE_ID}, processes=Processes(), now=NOW)
    side = rb.read_sidecar(rb.sidecar_path(folder, 1).read_bytes())
    assert [rb.Snapshot(e).name for e in side.entries] == ["Cal"]
    assert not rb.sidecar_path(folder, 2).exists(), "only the family repaired"
    backup = sb.list_backups(folder)[0].path
    assert not rb.sidecar_path(backup, 1).exists(), "a backup is never changed by Repair Saves & Logs"
    again = lt.check(folder, 1)
    assert lt.REVIVE_ID not in [r.id for r in again.repairs]
    assert "everyone who died has a Revive record." in again.text


def test_death_records_and_revive_records_in_one_repair(folder):
    log = write_log(folder, BIRTH)
    done = lt.repair(folder, 1, {lt.MISSING_DEATHS_ID, lt.REVIVE_ID}, processes=Processes(), now=NOW)
    assert [r.id for r in done.done] == [lt.MISSING_DEATHS_ID, lt.REVIVE_ID]
    text = log.read_bytes().decode("utf-8")
    assert text.count("] Death ") == 1 and text.count("] Repaired 1") == 1
    assert rb.sidecar_path(folder, 1).exists()
    assert not [r for r in lt.check(folder, 1).repairs if r.addition and r.id != "tree_last_names"]


def test_a_failed_revive_write_puts_the_death_records_back_too(folder, monkeypatch):
    write_log(folder, BIRTH)
    before = files(folder)
    real = lt._write

    def flaky(path, data):
        if "Revive" in path.parts:
            raise OSError("the disk said no")
        real(path, data)

    monkeypatch.setattr(lt, "_write", flaky)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(folder, 1, {lt.MISSING_DEATHS_ID, lt.REVIVE_ID}, processes=Processes(), now=NOW)
    assert files(folder) == before


# ------------------------------------------------------------------ every kind is a row


def test_every_kind_has_a_row_with_a_note_when_it_has_nothing_to_do(tmp_path):
    folder = make_folder(tmp_path, kids=[peep("Dee", sex=1, head=13, body=14, slot=3)])
    write_log(folder, BIRTH)
    result = lt.check(folder, 1)
    assert [r.id for r in result.rows] == [k.id for k in lt.KINDS]
    assert [r.id for r in result.rows if r.fix is not None] == [r.id for r in result.repairs]
    empty = row(result, "reset_values")
    assert empty.fix is None and empty.text == "Reset values the game cannot hold: 0 found"
    assert empty.note == "every family member's values are within the game's ranges."


# ------------------------------------------------------------------ the window


@pytest.fixture
def app(tmp_path, folder, monkeypatch):
    import vf1_patcher_gui as gui
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    window = gui.VF1PatcherGUI(root)
    window._open_work_wait = lambda label: None
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    window.shown = shown
    yield window
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def open_checklist(app):
    dialog = app.repair_saves_and_logs()
    dialog._vf1_start()
    return next(w for w in walk(app.root) if hasattr(w, "_vf1_rows"))


def texts(widget):
    return [str(w.cget("text")) for w in walk(widget) if w.winfo_class() in ("TLabel", "TCheckbutton", "TButton")]


def test_the_checklist_always_opens_and_shows_every_kind(app, tmp_path):
    for p in Path(tmp_path / "Documents").rglob("Virtual Families1.ldw"):       # a family with nothing to do
        folder = p.parent
    (folder / "Virtual Families1.ldw").write_bytes(build_save(
        {0: villager_record(name="Ann Testfamily", sex=1, age=600, head=43, body=3)},
        [family_record(peep("Ann Testfamily", sex=1, head=43, body=3, slot=0, index=-1), peep(used=0), [])]))
    checklist = open_checklist(app)
    assert not any(kind == "showinfo" for kind, _a in app.shown), "no \"nothing to repair\" box"
    assert [kind_id for kind_id, _t in checklist._vf1_rows] == [k.id for k in lt.KINDS if not k.addition] + [
        k.id for k in lt.KINDS if k.addition]
    assert [kind_id for kind_id, tick in checklist._vf1_rows if not tick.instate(["disabled"])] == []
    assert checklist._vf1_ticks == []
    shown = texts(checklist)
    assert "Reset values the game cannot hold: 0 found" in shown
    assert "Reset values the game cannot hold: every family member's values are within the game's ranges." in shown
    assert "Backups…" in shown and "Game speed…" in shown
    checklist._vf1_start()
    assert app.shown[-1][0] == "showinfo" and "Tick at least one" in app.shown[-1][1][1]


def test_found_rows_are_ticked_and_repaired(app, folder):
    log = write_log(folder, BIRTH)
    checklist = open_checklist(app)
    ticked = [kind_id for kind_id, var in checklist._vf1_ticks if var.get()]
    assert ticked == [lt.MISSING_DEATHS_ID, lt.REVIVE_ID]
    shown = texts(checklist)
    assert "Add revive records of family members who died with none made: 1 decided" in shown
    checklist._vf1_start()
    assert b"[backfilled, no date] Death 1\r\n" in log.read_bytes() and rb.sidecar_path(folder, 1).exists()
    assert app.shown[-1][0] == "showinfo" and "(before repair)" in app.shown[-1][1][1]


def test_a_long_preview_shows_eight_lines_and_the_whole_list_on_request(app, folder, monkeypatch):
    long = lt.Kind("long_one", "A long one", lambda ctx: lt.Repair("long_one", "A long one",
                                                                   [f"line {n}" for n in range(1, 13)]))
    monkeypatch.setattr(lt, "KINDS", lt.KINDS + (long,))
    checklist = open_checklist(app)
    shown = texts(checklist)
    preview = next(t for t in shown if t.startswith("line 1\n"))
    assert preview.splitlines() == [f"line {n}" for n in range(1, 9)] + ["... and 4 more"]
    assert "Show the list…" in shown
    listing = checklist._vf1_lists["long_one"]()
    assert listing._vf1_text.get("1.0", "end").split() == " ".join(f"line {n}" for n in range(1, 13)).split()
    listing._vf1_close()


def test_backups_and_game_speed_open_the_existing_windows(app, folder, monkeypatch):
    import vf1_backup_details_window as bdw
    opened = []
    monkeypatch.setattr(bdw, "show_backup_details", lambda *a, **k: opened.append(a))
    checklist = open_checklist(app)
    checklist._vf1_backups()
    assert opened and opened[0][0] is checklist and opened[0][2] == folder
    speed = checklist._vf1_speed()
    assert speed.title() == "Game Speed"
    assert speed._vf1_slot_list.curselection() == (0,) and speed._vf1_slot_list.get(0).startswith("Save 1")
    speed.destroy()

def test_choose_on_the_give_last_names_row_opens_the_last_names_window_at_this_family(app, folder):
    """The Virtual Villagers patcher's "Give villagers last names" row has Choose..., which opens its last names
    window: here it opens the Last Names window, at this save folder and family."""
    checklist = open_checklist(app)
    tick = dict(checklist._vf1_rows)["tree_last_names"]
    assert "Choose…" in texts(tick.master)
    names = checklist._vf1_choose_names()
    assert names.title() == "Last Names"
    assert names._vf1_folder_var.get() == folder.name
    assert names._vf1_slot_list.curselection() == (0,) and names._vf1_slot_list.get(0).startswith("Save 1")
    names.destroy()
