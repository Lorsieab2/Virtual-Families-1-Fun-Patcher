"""The always-on, read-only reconciliation (patcher/vf1_reconcile.py, vf1_reconcile_view.py; the Virtual Villagers
patcher's src/vv_reconcile.py and vv_reconcile_view.py): its one-line summary, its report and where it goes, that it
only reads, that family members of one name are told apart, and that every family picker runs it on a worker thread
that never touches Tk and leaves nothing pending when the window closes.

Every save, log and folder here is synthetic, built in tmp_path; no real save, game or process is touched.
"""
from __future__ import annotations

import hashlib
import inspect
import os
import struct
import subprocess
import sys
import textwrap
import threading
import time
import tkinter as tk
from datetime import timedelta
from pathlib import Path

import pytest

import vf1_genealogy as gen
import vf1_long_paths as lp
import vf1_reconcile as rc
import vf1_reconcile_view as view
import vf1_retro_renames as retro
import vf1_save as save_format
import child_documents
from test_vf1_save import build_save, family_record, peep, villager_record
from vf1_window_text import E

ROOT = Path(__file__).resolve().parents[1]
ANN = dict(sex=1, head=43, body=3)
BOB = dict(sex=0, head=12, body=19)


def save(kids: dict[str, dict], earlier: int = 0, tree_kids: list[str] | None = None) -> bytes:
    """Ann and Bob (the couple) and the children named (name -> looks), all at home; the Family Tree holds the couple
    and `tree_kids` (all the children when None); saved `earlier` seconds before the save now (the header's clock)."""
    villagers = {0: villager_record(name="Ann", age=600, **ANN), 1: villager_record(name="Bob", age=610, **BOB)}
    peeps = []
    for k, (name, looks) in enumerate(kids.items(), 2):
        villagers[k] = villager_record(name=name, age=40 + k, **looks)
        if tree_kids is None or name in tree_kids:
            peeps.append(peep(name, slot=k, **looks))
    data = bytearray(build_save(villagers, [family_record(peep("Ann", slot=0, index=-1, **ANN),
                                                          peep("Bob", slot=1, **BOB), peeps)]))
    epoch = struct.unpack_from("<q", data, 8)[0]
    struct.pack_into("<q", data, 8, epoch - earlier)
    return bytes(data)


def make_folder(root: Path, data: bytes) -> Path:
    folder = root / "Documents" / "LDW" / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    return folder


def saved_at(folder: Path, number: int = 1):
    return retro._saved_at(save_format.parse_save((folder / f"Virtual Families{number}.ldw").read_bytes()))


def stamp(when) -> str:
    return f"{when:%Y-%m-%d %H:%M:%S}"


def person(kind: str, n: int, when: str, label: str, name: str, sex: str, head: int, body: int) -> str:
    return (f"[{when}] {kind} {n}\r\n  {label}: {name}\r\n    Sex: {sex}\r\n    Head: {head}\r\n    Body: {body}\r\n"
            "  Generation: 1\r\n\r\n")


def flat(kind: str, n: int, when: str, name: str, sex: str, head: int, body: int, extra: str = "") -> str:
    return (f"[{when}] {kind} {n}\r\n  Name: {name}\r\n  Sex: {sex}\r\n  Head: {head}\r\n  Body: {body}\r\n{extra}"
            "  Generation: 1\r\n\r\n")


def write_log(folder: Path, records: str, k: int = 1) -> Path:
    path = gen.slot_root(folder, 1) / "Logs" / "Family History" / f"Family History {k}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("Family: Testfamily (Save 1)\r\n" + records).encode("utf-8"))
    return path


def before(folder: Path, days: int = 1) -> str:
    return stamp(saved_at(folder) - timedelta(days=days))


def state(folder: Path) -> dict:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}


@pytest.fixture
def family(tmp_path):
    """Ann, Bob and their daughter Cid, each with a record in the log."""
    folder = make_folder(tmp_path, save({"Cid": dict(sex=1, head=13, body=14)}))
    when = before(folder)
    write_log(folder, person("Marriage", 1, when, "Married", "Bob", "Male", 12, 19)
              + person("Birth", 1, when, "Child", "Cid", "Female", 13, 14))
    return folder


# ------------------------------------------------------------------ the summary and the report

def test_a_family_that_agrees_says_nothing_lost(family):
    rec = rc.reconcile(family, 1)
    assert rec.questions == [] and rec.notes == []
    assert rec.summary(E) == "Reconciliation (read-only): nothing lost, no contradiction (3 family members followed)."


def test_a_contradiction_is_counted_in_the_summary(family):
    (family / "Virtual Families1.ldw").write_bytes(save({"Zed": dict(sex=1, head=13, body=14)}))
    rec = rc.reconcile(family, 1)
    assert rec.summary(E) == ("Reconciliation (read-only): 1 question(s) only you can answer -- see the report, and "
                              "answer them in Repair Saves & Logs. Nothing was changed.")


def test_the_report_goes_to_the_slots_reconciliation_folder(family):
    path = rc.export(rc.reconcile(family, 1))
    assert path == (family / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Reconciliation"
                    / "Virtual Families 1 Reconciliation - Save 1.txt")
    raw = path.read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n") > 0
    text = raw.decode("utf-8")
    assert text.startswith("Virtual Families 1 -- read-only reconciliation\r\nSave 1: Testfamily\r\nWritten ")
    for line in ("Family members followed: 3", "Sources read:",
                 "  the Family History log: 1 file(s), 2 record(s) of this family",
                 "  the Family Tree in Virtual Families1.ldw: 3 person(s) in 1 generation(s)",
                 "Every question waits for your answer in Repair Saves & Logs.",
                 "Questions (0):\r\n  (none)", "Notes (0):\r\n  (none)"):
        assert line in text, line
    assert not list(path.parent.glob("*.tmp")), "written through a temporary file moved into place"


def test_a_contradiction_in_the_report_names_who_and_where(family):
    (family / "Virtual Families1.ldw").write_bytes(save({"Zed": dict(sex=1, head=13, body=14)}))
    text = rc.export(rc.reconcile(family, 1)).read_text(encoding="utf-8")
    assert ("Questions (1):\n  1. The Family History log says Cid; the save says Zed (head 13, body 14). No record "
            "says they were renamed. Which is right?\n     Choices: Keep as is: Zed is right (I renamed them) / Cid is "
            "right (give the name back) / Don't know (leave it)") in text.replace("\r\n", "\n")


# ------------------------------------------------------------------ read-only

def test_it_only_reads_the_save_its_copies_and_every_log(family):
    (family / "Virtual Families21.ldw").write_bytes(save({"Cid": dict(sex=1, head=13, body=14)}, earlier=3600))
    before_state = state(family)
    rec = rc.reconcile(family, 1)
    assert state(family) == before_state, "reconcile() writes nothing"
    path = rc.export(rec)
    after = state(family)
    assert after.pop(path) and after == before_state, "export() writes its report and nothing else"


# ------------------------------------------------------------------ who is who

def test_two_family_members_of_one_name_are_told_apart(tmp_path):
    """Two daughters called Soda, with other looks. The one whose Death record gives her looks is gone; the other
    lives. Nothing is lost; and when the Death record names the living one's looks instead, the other is."""
    folder = make_folder(tmp_path, save({"Soda": dict(sex=1, head=7, body=8)}))
    when = before(folder)
    births = (person("Birth", 1, when, "Child", "Soda", "Female", 5, 6)
              + person("Birth", 2, when, "Child", "Soda", "Female", 7, 8))
    write_log(folder, births + flat("Death", 1, when, "Soda", "Female", 5, 6))
    rec = rc.reconcile(folder, 1)
    assert rec.questions == [], [f.text(E) for f in rec.questions]
    write_log(folder, births + flat("Death", 1, when, "Soda", "Female", 7, 8))
    rec = rc.reconcile(folder, 1)
    assert [f.qid for f in rec.questions] == ["lost|('Soda', 5, 6)|log"]
    assert rec.questions[0].text(E) == ("Soda (female, head 5, body 6) is in the Family History log but nowhere in the "
                                        "save or its Family Tree, and no Death, Left Home or Divorce record says what "
                                        "became of them: possibly lost.")


def test_someone_gone_from_an_older_copy_with_no_record_is_possibly_lost(tmp_path):
    folder = make_folder(tmp_path, save({}))
    (folder / "Virtual Families21.ldw").write_bytes(save({"Dee": dict(sex=1, head=21, body=22)}, earlier=3600))
    write_log(folder, person("Marriage", 1, before(folder), "Married", "Bob", "Male", 12, 19))
    rec = rc.reconcile(folder, 1)
    lost = [f for f in rec.questions if f.topic == "lost"]
    assert [f.qid for f in lost] == ["lost|('Dee', 21, 22)|save"]
    assert lost[0].text(E).startswith("Dee (female, head 21, body 22) is in Virtual Families21.ldw but not in Virtual "
                                      "Families1.ldw, and no Death, Left Home or Divorce record")
    write_log(folder, person("Marriage", 1, before(folder), "Married", "Bob", "Male", 12, 19)
              + flat("Left Home", 1, before(folder), "Dee", "Female", 21, 22, "  What happened: Dee is going to "
                     "college!\r\n"))
    assert rc.reconcile(folder, 1).questions == []


def test_an_answer_about_several_lost_at_once_is_only_theirs(tmp_path):
    """Four or more lost between two copies are one question (rc.LOST_MANY); its id names who, so an answer about them
    never answers for other people lost between copies of the same names."""
    folder = make_folder(tmp_path, save({}))
    first = {n: dict(sex=1, head=20 + k, body=40 + k) for k, n in enumerate(["Dee", "Eve", "Fay", "Gus"])}
    (folder / "Virtual Families21.ldw").write_bytes(save(first, earlier=3600))
    write_log(folder, person("Marriage", 1, before(folder), "Married", "Bob", "Male", 12, 19))
    [q] = rc.reconcile(folder, 1).questions
    answer = "Keep as is (they left or died without a record)"
    assert rc.reconcile(folder, 1, answered={q.qid: answer}).questions == []
    other = {n: dict(sex=0, head=30 + k, body=50 + k) for k, n in enumerate(["Hal", "Ivo", "Jon", "Kit"])}
    (folder / "Virtual Families21.ldw").write_bytes(save(other, earlier=3600))
    rec = rc.reconcile(folder, 1, answered={q.qid: answer})
    [again] = rec.questions
    assert again.qid != q.qid and "Hal" in again.text(E) and rec.answered == []
    assert again.qid.startswith("lost-many|Virtual Families21.ldw|Virtual Families1.ldw|('Hal', 30, 50)|")


def test_several_lost_at_once_never_hide_someone_else_lost(tmp_path):
    """The question about four lost between two copies names those four; a fifth only the log knows is asked about."""
    folder = make_folder(tmp_path, save({}))
    four = {n: dict(sex=1, head=20 + k, body=40 + k) for k, n in enumerate(["Dee", "Eve", "Fay", "Gus"])}
    (folder / "Virtual Families21.ldw").write_bytes(save(four, earlier=3600))
    when = before(folder)
    write_log(folder, person("Marriage", 1, when, "Married", "Bob", "Male", 12, 19)
              + person("Birth", 1, when, "Child", "Dee", "Female", 20, 40)
              + person("Birth", 2, when, "Child", "Extra", "Female", 30, 31))
    many, extra = rc.reconcile(folder, 1).questions
    assert many.qid.startswith("lost-many|") and "Extra" not in many.text(E)
    assert extra.qid == "lost|('Extra', 30, 31)|log"


def test_a_sex_that_changed_with_no_record_is_asked(tmp_path):
    folder = make_folder(tmp_path, save({"Cid": dict(sex=0, head=13, body=14)}))
    (folder / "Virtual Families21.ldw").write_bytes(save({"Cid": dict(sex=1, head=13, body=14)}, earlier=3600))
    birth = person("Birth", 1, before(folder), "Child", "Cid", "Female", 13, 14)
    write_log(folder, birth)
    [q] = rc.reconcile(folder, 1).questions
    assert q.qid == "sex|('Cid', 13, 14)" and "is female in Virtual Families21.ldw but male in" in q.text(E)
    write_log(folder, birth + flat("Appearance changed", 1, before(folder), "Cid", "Male", 13, 14,
                                   "  Old sex: Female\r\n  New sex: Male\r\n  How: Change sex\r\n"))
    assert rc.reconcile(folder, 1).questions == [], "a record says it"


def test_a_namesake_of_the_other_sex_who_stays_is_no_sex_change(tmp_path):
    """A brother and sister alike in name and looks; she leaves home, with a record: he did not change sex."""
    folder = make_folder(tmp_path, save({"Cid": dict(sex=0, head=13, body=14)}))
    both = bytearray(save({"Cid": dict(sex=0, head=13, body=14), "Cib": dict(sex=1, head=13, body=14)}, earlier=3600))
    (folder / "Virtual Families21.ldw").write_bytes(bytes(both).replace(b"Cib\0", b"Cid\0"))
    write_log(folder, flat("Left Home", 1, before(folder), "Cid", "Female", 13, 14))
    assert rc.reconcile(folder, 1).questions == []


def test_someone_renamed_on_record_who_then_left_is_not_lost(tmp_path):
    """Cid, renamed Zed and then Zoe on record, left home as Zoe: neither the log's Cid nor the older copy's is lost.
    A departure under the new name with other looks is somebody else's."""
    folder = make_folder(tmp_path, save({}))
    (folder / "Virtual Families21.ldw").write_bytes(save({"Cid": dict(sex=1, head=13, body=14)}, earlier=3600))
    when = before(folder)

    def renamed(n, old, new):
        return f"[{when}] Renamed {n}\r\n  Old name: {old}\r\n  New name: {new}\r\n\r\n"
    start = (person("Birth", 1, when, "Child", "Cid", "Female", 13, 14) + renamed(1, "Cid", "Zed")
             + renamed(2, "Zed", "Zoe"))
    write_log(folder, start + flat("Left Home", 1, when, "Zoe", "Female", 13, 14))
    assert rc.reconcile(folder, 1).questions == []
    write_log(folder, start + flat("Left Home", 1, when, "Zoe", "Female", 15, 16))
    assert "lost|('Cid', 13, 14)|save" in [q.qid for q in rc.reconcile(folder, 1).questions]


def test_a_rename_with_no_record_is_a_contradiction_with_the_virtual_villagers_id(family):
    (family / "Virtual Families1.ldw").write_bytes(save({"Zed": dict(sex=1, head=13, body=14)}))
    [q] = rc.reconcile(family, 1).questions
    assert (q.kind, q.topic, q.qid) == ("ask", "rename", "rename|Cid|13|14|Zed")
    assert [o(E) for o in q.options] == ["Keep as is: Zed is right (I renamed them)",
                                         "Cid is right (give the name back)"]
    write_log(family, person("Birth", 1, before(family), "Child", "Cid", "Female", 13, 14)
              + f"[{before(family)}] Renamed 1\r\n  Old name: Cid\r\n  New name: Zed\r\n\r\n")
    assert rc.reconcile(family, 1).questions == [], "a Renamed record explains it"


def test_a_family_history_file_missing_from_the_run_is_listed(family):
    write_log(family, flat("Death", 9, before(family), "Old", "Male", 1, 2), k=3)
    [q] = rc.reconcile(family, 1).questions
    assert q.qid == "missing|Family History 3.txt"
    assert "Family History 2.txt is not" in q.text(E)


def test_records_dated_after_the_save_are_listed(family):
    later = stamp(saved_at(family) + timedelta(days=1))
    write_log(family, person("Birth", 1, before(family), "Child", "Cid", "Female", 13, 14)
              + person("Birth", 2, later, "Child", "Eve", "Female", 30, 31))
    found = {f.topic: f for f in rc.reconcile(family, 1).questions}
    assert found["file"].qid == f"save-behind-logs|{later}"
    assert "older than 1 record(s) of the Family History log" in found["file"].text(E)


def test_a_kept_answer_turns_the_contradiction_into_a_note(family):
    """An answer kept for a qid (the slot's Log Decisions file, kind "reconcile", as the Virtual Villagers patcher's;
    tests/test_answered_questions.py) makes the contradiction a note; "Don't know" keeps it asked."""
    (family / "Virtual Families1.ldw").write_bytes(save({"Zed": dict(sex=1, head=13, body=14)}))
    qid = "rename|Cid|13|14|Zed"
    rec = rc.reconcile(family, 1, answered={qid: "Keep as is: Zed is right (I renamed them)"})
    assert rec.questions == [] and rec.notes[0].answer and "You answered" in rec.notes[0].text(E)
    assert rc.reconcile(family, 1, answered={qid: rc.DONT_KNOW}).questions[0].qid == qid


def test_no_family_is_an_error_and_writes_nothing(tmp_path):
    folder = tmp_path / "empty"
    folder.mkdir()
    with pytest.raises(rc.ReconcileError):
        rc.reconcile(folder, 2)
    assert not any(folder.rglob("*"))


# ------------------------------------------------------------------ the pickers

def test_every_family_picker_shows_it():
    gui = (ROOT / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    # Rename Family, Check / Repair Saves & Logs, Last Names, Copy / Move / Delete, Skin Tones, Game Speed
    assert gui.count("reconcile_view.show(") == 6
    assert gui.count("export=False") >= 1                   # Copy / Move / Delete only read
    tree = (ROOT / "patcher" / "vf1_family_tree_window.py").read_text(encoding="utf-8")
    assert tree.count("reconcile_view.show(") == 1           # the Family Tree Maker's picker (pick_village)


win = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")


@pytest.fixture
def watched():
    from test_workers_never_touch_tk import WatchedTk
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    root.tk = WatchedTk(root.tk)
    errors: list = []
    root.tk.createcommand("bgerror", lambda *message: errors.append(message))
    root.bg_errors = errors
    yield root
    root.destroy()


@win
def test_the_worker_never_touches_tk_and_the_summary_comes(watched, family):
    from test_workers_never_touch_tk import _wait
    window = tk.Toplevel(watched)
    var = tk.StringVar(window)
    view.show(window, var, family, view.slot_of(family, (1, "Save 1")))
    assert var.get() == view.T(view.WAITING)
    _wait(watched, lambda: var.get().startswith("Reconciliation (read-only)"))
    assert var.get() == ("Reconciliation (read-only): nothing lost, no contradiction (3 family members followed). "
                         "Report: Virtual Families 1 Patcher\\Save 1\\Logs\\Reconciliation\\Virtual Families 1 "
                         "Reconciliation - Save 1.txt.")
    assert watched.tk.off_main == []
    assert not view.running(window)
    window.destroy()


@win
def test_only_reading_pickers_write_no_report(watched, family):
    from test_workers_never_touch_tk import _wait
    window = tk.Toplevel(watched)
    var = tk.StringVar(window)
    view.show(window, var, family, 1, export=False)
    _wait(watched, lambda: var.get().startswith("Reconciliation (read-only)"))
    assert "Report:" not in var.get()
    assert not rc.report_path(family, 1).exists()
    window.destroy()


@win
def test_a_picker_closed_before_the_summary_comes_is_left_alone(watched, family, monkeypatch):
    from test_workers_never_touch_tk import _pump
    go = threading.Event()
    real = rc.reconcile

    def slow(folder, slot, answered=None):
        go.wait(10)
        return real(folder, slot, answered)
    monkeypatch.setattr(rc, "reconcile", slow)
    window = tk.Toplevel(watched)
    var = tk.StringVar(window)
    view.show(window, var, family, 1)
    _pump(watched, 0.4)                     # it has looked at least twice
    backstop = threading.Timer(2.0, go.set)     # (were the closing to wait for its worker, not for long)
    backstop.start()
    started = time.monotonic()
    window.destroy()                        # the worker is still reading
    assert time.monotonic() - started < 0.5, "closing the picker waited for its worker"
    backstop.cancel()
    go.set()                                # the read ends after the window has gone
    assert view.wait_for_workers(10)
    _pump(watched, 0.6)
    assert watched.tk.off_main == []
    assert watched.bg_errors == [], "the closed picker's look at the queue was left pending"
    assert not rc.report_path(family, 1).exists(), "a closed picker's worker wrote its report afterwards"


@win
def test_choosing_no_family_clears_the_line_and_stops_looking(watched, family):
    window = tk.Toplevel(watched)
    var = tk.StringVar(window)
    view.show(window, var, family, 1)
    view.show(window, var, None, None)
    assert var.get() == "" and not view.running(window)
    window.destroy()


@win
def test_the_check_picker_shows_the_line_and_fits(tmp_path, monkeypatch):
    """Check Saves & Logs' picker with a family: the line comes, wraps within the window, and nothing overlaps
    (tests/test_no_overlapping_widgets.py checks every picker at 100%, 125% and 150%)."""
    import test_no_overlapping_widgets as nov
    from test_workers_never_touch_tk import _wait
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    documents = tmp_path / "Documents"
    folder = make_folder(tmp_path, save({"Cid": dict(sex=1, head=13, body=14)}))
    try:
        app, top = nov.make_app(root, tmp_path, documents, monkeypatch)
        monkeypatch.setattr(app, "_save_folders", lambda: (documents, [folder]))
        dialog = app._show_log_tool_dialog([folder], False)
        _wait(root, lambda: "Reconciliation (read-only)" in _label_texts(dialog))
        dialog.deiconify()
        root.update()
        assert not nov.problems_in(dialog)
        dialog.destroy()
        top.destroy()
    finally:
        root.destroy()


def _label_texts(top) -> str:
    out = []

    def walk(w):
        for k in w.winfo_children():
            if k.winfo_class() == "TLabel":
                out.append(str(k.cget("text")) + " " + str(k.tk.globalgetvar(str(k.cget("textvariable")))
                                                          if str(k.cget("textvariable")) else ""))
            walk(k)
    walk(top)
    return "\n".join(out)


# ------------------------------------------------------------------ never the patcher's Backups

def test_a_rename_only_a_backup_proves_is_not_used(tmp_path):
    """The reconciliation reads the save and the logs, as the Virtual Villagers patcher's does: a rename that only a
    whole-folder backup proves is not reported (Repair Saves & Logs' own retro_renames.find still finds it)."""
    from test_retro_renames import write_log as retro_log
    folder = _renamed(tmp_path)
    retro_log(folder)
    assert [(c.before.name, c.after.name) for c in retro.find(folder, 1, [])[0]] == [("Ann", "Ann Smith")]
    assert retro.find(folder, 1, [], backups=False) == ([], [])
    rec = rc.reconcile(folder, 1)
    assert not any(f.topic == "rename" for f in rec.findings), [f.text(E) for f in rec.findings]
    assert not any("Backups" in s(E) for s in rec.sources)


def _renamed(tmp_path):
    import test_retro_renames as tr
    folder = tr.make_folder(tmp_path, tr.save({0: "Ann Smith", 1: "Bob"}))
    tr.backup(folder, "Backup 2026-12-01 10-00-00 (before last names)", tr.save({0: "Ann", 1: "Bob"}, earlier=tr.DAY))
    return folder


# ------------------------------------------------------------------ past MAX_PATH

def _deep(tmp_path: Path, folder: Path) -> Path:
    """``folder`` moved so that it is past MAX_PATH (test_save_long_paths' deep fixture)."""
    base = tmp_path / "deep"
    while len(str(base)) < 240:
        base = base / ("a deep folder " + "d" * 36)
    target = base / "LDW" / folder.name
    os.makedirs(lp.long_path(target.parent))
    os.rename(lp.long_path(folder), lp.long_path(target))
    assert len(str(target)) > 260
    return target


@win
def test_a_report_past_max_path_is_written_and_read_and_shown_plain(watched, family, tmp_path, monkeypatch):
    """On a machine without long paths: the save, the log and the report past 259 characters are read and written
    (lp.long_path), and the result and the summary show the ordinary path."""
    from test_save_long_paths import PREFIX, no_long_paths
    from test_workers_never_touch_tk import _wait
    deep = _deep(tmp_path, family)
    no_long_paths(monkeypatch)
    rec = rc.reconcile(deep, 1)
    assert rec.questions == [] and rec.followed == 3
    path = rc.export(rec)
    assert len(str(path)) > 259 and PREFIX not in str(path) and path == rc.report_path(deep, 1)
    assert lp.long_path(path).read_bytes().decode("utf-8").startswith("Virtual Families 1 -- read-only reconciliation")
    window = tk.Toplevel(watched)
    var = tk.StringVar(window)
    view.show(window, var, deep, view.slot_of(deep, (1, "Save 1")))
    _wait(watched, lambda: var.get().startswith("Reconciliation (read-only)"))
    assert var.get().endswith(" Report: Virtual Families 1 Patcher\\Save 1\\Logs\\Reconciliation\\Virtual Families "
                              "1 Reconciliation - Save 1.txt.")
    assert PREFIX not in var.get() and "//?/" not in var.get()
    window.destroy()


# The worker and the window's closing (owner's rule: nothing is written into a save folder once the patcher is done
# with it; Check writes the report, so a test's folder was sometimes removed while a late report was being made,
# "[WinError 145] The directory is not empty: ...\\Logs\\Reconciliation").

class _Window:
    """Just enough of a Tk window for the view (after, after_cancel, bind), with no Tk: the worker's timing alone."""

    def __init__(self):
        self.calls = []

    def after(self, ms, callback):
        self.calls.append(callback)
        return len(self.calls)

    def after_cancel(self, job):
        pass

    def bind(self, *args, **kwargs):
        pass


class _Var:
    def __init__(self):
        self.value = ""

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


def test_a_dropped_family_never_has_its_report_written_afterwards(family, monkeypatch):
    go = threading.Event()
    real = rc.reconcile

    def slow(folder, slot, answered=None):
        go.wait(10)
        return real(folder, slot, answered)
    monkeypatch.setattr(rc, "reconcile", slow)
    window = _Window()
    view.watch(window, _Var(), family, 1)
    view.forget(window)                     # another family chosen, or no family: it does not wait
    go.set()
    assert view.wait_for_workers(10)
    assert not rc.report_path(family, 1).exists()


@win
def test_closing_while_the_report_is_written_returns_at_once(watched, family, monkeypatch):
    from test_workers_never_touch_tk import _pump
    writing, finish, finished = threading.Event(), threading.Event(), []
    real = rc.export

    def slow_export(rec):
        writing.set()
        finish.wait(10)
        path = real(rec)
        finished.append(path)
        return path
    monkeypatch.setattr(rc, "export", slow_export)
    window = tk.Toplevel(watched)
    view.show(window, tk.StringVar(window), family, 1)
    assert writing.wait(10)                 # the worker is inside the export gate, writing the report
    backstop = threading.Timer(2.0, finish.set)     # (were the closing to wait for the write, not for long)
    backstop.start()
    started = time.monotonic()
    window.destroy()
    assert time.monotonic() - started < 0.5, "closing the picker waited for its report to be written"
    backstop.cancel()
    finish.set()
    assert view.wait_for_workers(10)
    assert finished and finished[0].exists(), "the write already started was not finished"
    _pump(watched, 0.4)
    assert watched.tk.off_main == []
    assert watched.bg_errors == []


@win
def test_a_run_closed_on_its_way_to_the_export_gate_writes_nothing(watched, family, monkeypatch):
    from test_workers_never_touch_tk import _pump
    writing, finish, read, exports = threading.Event(), threading.Event(), threading.Event(), []
    real_reconcile, real_export = rc.reconcile, rc.export

    def reconcile(folder, slot, answered=None):
        rec = real_reconcile(folder, slot, answered)
        if exports:                         # the second picker's run: read, and on its way to the gate
            read.set()
        return rec

    def export(rec):
        exports.append(rec)
        if len(exports) == 1:               # the first picker's report: the gate held while it is written
            writing.set()
            finish.wait(10)
        return real_export(rec)
    monkeypatch.setattr(rc, "reconcile", reconcile)
    monkeypatch.setattr(rc, "export", export)
    first, second = tk.Toplevel(watched), tk.Toplevel(watched)
    view.show(first, tk.StringVar(first), family, 1)
    assert writing.wait(10)
    view.show(second, tk.StringVar(second), family, 1)
    assert read.wait(10)
    time.sleep(0.1)                         # the second run waits at the gate (or is about to)
    backstop = threading.Timer(2.0, finish.set)
    backstop.start()
    started = time.monotonic()
    second.destroy()
    assert time.monotonic() - started < 0.5, "closing the picker waited for its worker"
    backstop.cancel()
    finish.set()                            # the first report is written and the gate opens
    assert view.wait_for_workers(10)
    assert len(exports) == 1, "a run whose picker closed wrote its report afterwards"
    first.destroy()
    _pump(watched, 0.4)
    assert watched.tk.off_main == []
    assert watched.bg_errors == []


# The child's Documents are the test's own (tests/child_documents.py).
_EXIT_SCRIPT = child_documents.PRELUDE + textwrap.dedent("""
    import sys
    import time
    from pathlib import Path

    sys.path.insert(0, sys.argv[1])
    import vf1_reconcile_view as view

    class Window:
        def after(self, ms, callback):
            return 1

        def after_cancel(self, job):
            pass

        def bind(self, *args, **kwargs):
            pass

    class Var:
        def set(self, value):
            pass

    def reconcile(folder, slot, answered=None):
        time.sleep(0.5)
        return "read"

    def export(rec):
        marker = Path(sys.argv[2])
        marker.write_text(rec, encoding="utf-8")
        return marker

    view.reconcile.reconcile, view.reconcile.export = reconcile, export
    view.watch(Window(), Var(), Path(sys.argv[2]).parent, 1)
    # The patcher exits here, its worker still reading.
""")


def test_the_patchers_exit_waits_for_a_running_worker(tmp_path):
    assert inspect.signature(view.wait_for_workers).parameters["timeout"].default == 10.0, \
        "the patcher's exit waits 10 seconds at most"
    marker = tmp_path / "written.txt"
    done = subprocess.run([sys.executable, "-c", _EXIT_SCRIPT, str(ROOT / "patcher"), str(marker)],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert marker.is_file() and marker.read_text(encoding="utf-8") == "read", \
        "the patcher exited without waiting for its worker"


def test_wait_for_workers_waits_for_every_worker(family, monkeypatch):
    go = threading.Event()
    real = rc.reconcile

    def slow(folder, slot, answered=None):
        go.wait(10)
        return real(folder, slot, answered)
    monkeypatch.setattr(rc, "reconcile", slow)
    window = _Window()
    view.watch(window, _Var(), family, 1)
    assert not view.wait_for_workers(0.2)   # still reading
    go.set()
    assert view.wait_for_workers(10)
    assert rc.report_path(family, 1).exists()   # nobody dropped it: its report is written, then it is done


# Writing the report: every write has its own temporary file in the report's folder, and the write and its move into
# place are made under one gate (two writes of one report once used one ".tmp" name: one's move took the file from
# under the other, FileNotFoundError, or the other still had it open, PermissionError).

def _leftovers(folder: Path) -> list:
    return sorted(p.name for p in rc.report_path(folder, 1).parent.glob("*.tmp"))


def test_writes_of_one_report_at_once_never_clash(family):
    rec = rc.reconcile(family, 1)
    expected = rc.export(rec).read_bytes()  # one write alone
    for _round in range(40):
        barrier, errors = threading.Barrier(4), []

        def write() -> None:
            barrier.wait(10)
            try:
                rc.export(rec)
            except Exception as exc:        # noqa: BLE001 -- any of them is the failure looked for
                errors.append(exc)
        threads = [threading.Thread(target=write) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        assert errors == []
        report = rc.report_path(family, 1).read_bytes()
        assert report.splitlines()[3:] == expected.splitlines()[3:], "the report is whole"   # past its time
        assert _leftovers(family) == []


def test_a_failed_write_removes_its_own_temporary_file_only(family, monkeypatch):
    rec = rc.reconcile(family, 1)
    folder = rc.report_path(family, 1).parent
    folder.mkdir(parents=True)
    others = [folder / (rc.report_path(family, 1).name + ".1-2-3.tmp"), folder / "someone else's.tmp"]
    for other in others:
        other.write_bytes(b"not this write's")

    def fail(*_args):
        raise PermissionError("in use")
    monkeypatch.setattr(rc.os, "replace", fail)
    with pytest.raises(PermissionError):
        rc.export(rec)
    monkeypatch.undo()
    assert _leftovers(family) == sorted(p.name for p in others), "only its own temporary file is removed"
    assert all(other.read_bytes() == b"not this write's" for other in others)
    assert not rc.report_path(family, 1).exists()


def test_the_write_and_its_move_into_place_are_made_under_the_gate(family, monkeypatch):
    assert view._EXPORT_GATE is rc.EXPORT_GATE, "the pickers' stop check and the write share one gate"
    rec = rc.reconcile(family, 1)
    seen = []
    real_replace = rc.os.replace

    def free() -> bool:                     # the gate, tried from another thread
        box = []

        def attempt() -> None:
            box.append(rc.EXPORT_GATE.acquire(blocking=False))
            if box[0]:
                rc.EXPORT_GATE.release()
        thread = threading.Thread(target=attempt)
        thread.start()
        thread.join(10)
        return box[0]

    def replace(source, target):
        seen.append((Path(source).name, Path(source).exists(), free()))
        return real_replace(source, target)
    monkeypatch.setattr(rc.os, "replace", replace)
    rc.export(rec)
    rc.export(rec)
    monkeypatch.undo()
    assert len(seen) == 2 and all(written and not gate_free for _name, written, gate_free in seen)
    assert seen[0][0] != seen[1][0], "each write has its own temporary file"
    assert all(name.startswith(rc.report_path(family, 1).name + ".") and name.endswith(".tmp") for name, *_ in seen)
    assert free(), "the gate is let go once the report is in place"


def test_a_save_folders_snapshot_waits_for_a_report_being_made(family, monkeypatch):
    from test_log_tools import tree
    go = threading.Event()
    real = rc.reconcile

    def slow(folder, slot, answered=None):
        go.wait(10)
        return real(folder, slot, answered)
    monkeypatch.setattr(rc, "reconcile", slow)
    view.watch(_Window(), _Var(), family, 1)
    threading.Timer(0.3, go.set).start()
    snapshot = tree(family)                 # no report's temporary file read while it is written or moved
    name = rc.report_path(family, 1).relative_to(family).as_posix()
    assert name in snapshot and not [key for key in snapshot if key.endswith(".tmp")]
