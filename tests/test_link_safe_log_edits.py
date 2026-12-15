"""Links on the way to a slot's logs, which the patcher's tools edit in place (the Virtual Villagers patcher's #1039,
"Never edit a log through a junction"): Rename Family's and every tool's record (vf1_history_notes, Skin Tones), the
Last Names renames in every Family History file (the Last Names window, Repair Saves & Logs' last names, cut names and
numbered names), Repair Saves & Logs' log repairs and additions, and the reconciliation report.

Path.iterdir, is_file and open go through a Windows junction, so a log reached through one is outside the save
folder: no log edit ever writes through a link, the file or any folder from the save folder down. A log edit there
is skipped (vf1_family_history.links, one Run Log line each), and the reconciliation report is refused. The logs that
are really in the save folder are edited exactly as before.

The junctions are real (mklink /J, which needs no administrator rights), made only inside the test's own tmp_path,
and point at a folder outside the save folder whose files must stay byte for byte as they were. Each is removed by
itself (os.rmdir on the link, never recursively) in a finally before tmp_path is cleaned. The tests skip when
mklink /J cannot make one. A Family History file that is itself a symbolic link needs a privilege these machines
lack, so that case is shown with vf1_long_paths.is_link answering for one file.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import vf1_family_history as fh
import vf1_history_notes as notes
import vf1_last_names as ln
import vf1_log_tools as log_tools
import vf1_long_paths as lp
import vf1_reconcile as rc
import vf1_rename_family as rf
import vf1_skin_tones as st
from vf1_window_text import E
from test_last_names import HISTORY, NOW as LN_NOW, Processes as LnProcesses, folder, key  # noqa: F401
from test_reconcile import family  # noqa: F401
from test_rename_family import NOW as RF_NOW, Processes as RfProcesses, add_history, save  # noqa: F401

pytestmark = pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows'")

OUTSIDE_LOG = b"Family: Outsider (Save 1)\r\n[2026-01-01 00:00:00] Event 1\r\n  Name: Bob\r\n    Head: 7\r\n"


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


@pytest.fixture
def outside(tmp_path):
    """A folder outside every save folder, like a Family History folder: two logs and a sentinel."""
    place = tmp_path / "Outside"
    place.mkdir()
    (place / "Family History 1.txt").write_bytes(OUTSIDE_LOG)
    (place / "Family History 2.txt").write_bytes(OUTSIDE_LOG + b"    Body: 8")       # ends in the middle of a line
    (place / "sentinel.txt").write_bytes(b"not a log")
    return place


def snapshot(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder`` (never through a link) and its bytes."""
    return {(here / name).relative_to(folder).as_posix(): (here / name).read_bytes()
            for here, _dirs, files in lp.walk(folder) for name in files}


def history(save_folder: Path, slot: int = 1) -> Path:
    return fh.history_folder(save_folder, slot)


# ------------------------------------------------------------------ the rule


def test_no_log_is_listed_through_a_junction(save, outside, junction):
    link = junction(history(save), outside)
    assert fh.files(save, 1) == [] and fh.every_file(save, 1) == [] and fh.appendable(save, 1) == []
    assert fh.links(save, 1) == [link]


def test_a_junction_higher_up_is_found_from_the_save_folder_down(save, outside, junction, tmp_path):
    slot = tmp_path / "Elsewhere"
    (slot / "Logs").mkdir(parents=True)
    os.replace(outside, slot / "Logs" / "Family History")
    link = junction(save / rf.LOGS_ROOT / "Save 1", slot)
    assert fh.links(save, 1) == [link] and fh.files(save, 1) == []
    assert fh.links(save, 2) == []                     # another slot's log is not behind it


def test_a_junction_loop_in_the_log_folder_ends(save, junction):
    (path,) = add_history(save, 1, 1)
    junction(history(save) / "Loop", history(save))
    junction(history(save) / "Family History 2.txt", history(save))     # a folder link with a log's name
    assert fh.files(save, 1) == [path] == fh.every_file(save, 1)
    assert fh.links(save, 1) == [history(save) / "Family History 2.txt"]
    assert fh.appendable(save, 1) == []


def test_a_log_that_is_itself_a_link_is_left_out_and_gets_no_record(save, monkeypatch):
    first, second, third = add_history(save, 1, 1, 2, 3)
    before = {p: p.read_bytes() for p in (first, second, third)}
    real = lp.is_link
    monkeypatch.setattr(lp, "is_link", lambda path: Path(path) == third or real(path))
    assert fh.files(save, 1) == [first, second] == fh.every_file(save, 1)
    assert fh.links(save, 1) == [third] and fh.appendable(save, 1) == []
    assert notes.append(save, 1, "Repaired", ["  How: test"], RF_NOW) is None
    assert rf.newest_history(save, 1) is None
    assert {p: p.read_bytes() for p in before} == before


def test_the_logs_really_in_the_save_folder_are_edited_as_before(save):
    (path,) = add_history(save, 1, 1)
    assert fh.links(save, 1) == [] and fh.appendable(save, 1) == [path]
    assert notes.append(save, 1, "Repaired", ["  How: test"], RF_NOW) == path
    assert path.read_bytes().endswith(b"[2026-10-24 12:30:05] Repaired 1\r\n  How: test\r\n\r\n")


# ------------------------------------------------------------------ the tools


def test_rename_family_adds_no_record_through_a_junction(save, outside, junction):
    before = snapshot(outside)
    junction(history(save), outside)
    result = rf.rename_family(save, 1, "Brand New", RfProcesses(), RF_NOW)
    assert result.notes == []
    assert rf.save_name((save / "Virtual Families1.ldw").read_bytes()) == "Brand New", "the rename itself is done"
    assert snapshot(outside) == before


def test_last_names_never_rename_in_a_log_through_a_junction(folder, outside, junction):
    (outside / "Family History 1.txt").write_bytes(HISTORY.encode("utf-8"))
    (outside / "Family History 2.txt").unlink()
    log = history(folder) / "Family History 1.txt"
    log.unlink()
    history(folder).rmdir()
    before = snapshot(outside)
    junction(history(folder), outside)
    result = ln.give_last_names(folder, 1, {key("Ann", 3, 4, 1): "Ann Hopkins"}, processes=LnProcesses(), now=LN_NOW)
    assert set(result.renamed.values()) == {"Ann Hopkins"}
    assert not [p for p in result.changed if p.is_relative_to(history(folder))]
    assert snapshot(outside) == before, "neither renamed nor given a Last names given record"


def test_the_tools_records_are_never_added_through_a_junction(save, outside, junction):
    before = snapshot(outside)
    junction(history(save), outside)
    assert notes.append(save, 1, "Game speed changed", ["  How: Game Speed window"], RF_NOW) is None
    change = st.Change(member=None, old=1, new=2)        # never written, so never read
    assert st.log_changes(save, 1, [change], 1, RF_NOW) is None
    assert snapshot(outside) == before


def test_repair_plans_no_change_to_a_log_through_a_junction(save, outside, junction):
    before = snapshot(outside)
    junction(history(save), outside)
    checked = log_tools.check(save, 1)
    planned = [c.path for r in checked.repairs for c in r.changes]
    assert not [p for p in planned if p.is_relative_to(history(save))], planned
    assert snapshot(outside) == before


def test_check_says_a_log_folder_that_is_a_link_is_unchecked_not_missing(save, outside, junction):
    """A Family History folder that is itself a junction is still refused (never followed, as a link below it would
    be), and Check Saves & Logs gives the player that reason, not "there is no Family History log"."""
    before = snapshot(outside)
    link = junction(history(save), outside)
    checked = log_tools.check(save, 1)
    assert "there is no Family History log" not in checked.text
    lines = [(f, v, t) for f, v, t in _report_lines(checked) if "reached through a link" in t]
    assert lines == [(log_tools._rel(save, link), "UNCHECKED", lines[0][2])], checked.text
    notes_ = {row.id: row.note for row in checked.rows}
    for kind in (log_tools.MISSING_DEATHS_ID, log_tools.RENAMED_ID, log_tools.LOST_ID):
        assert "reached through a link" in notes_[kind], (kind, notes_[kind])
        assert "there is no Family History log" not in notes_[kind]
    import vf1_cut_names
    assert "reached through a link" in notes_[vf1_cut_names.KIND_ID], notes_[vf1_cut_names.KIND_ID]
    assert snapshot(outside) == before


def test_check_names_a_log_file_that_is_a_link_and_checks_the_rest(save, monkeypatch):
    first, second = add_history(save, 1, 1, 2)
    real = lp.is_link
    monkeypatch.setattr(lp, "is_link", lambda path: Path(path) == second or real(path))
    checked = log_tools.check(save, 1)
    assert (log_tools._rel(save, second), "UNCHECKED") in [(f, v) for f, v, t in _report_lines(checked)
                                                          if "reached through a link" in t], checked.text
    assert "there is no Family History log" not in checked.text


def _report_lines(checked) -> list[tuple[str, str, str]]:
    """(file, verdict, text) of each report line, from the rendered report's tagged lines."""
    out, current = [], None
    for line, tag in checked.tagged:
        if tag == "file":
            current = line[3:]
        elif tag:
            out.append((current, tag, line))
    return out


def test_repair_adds_no_record_to_a_log_with_a_link_on_its_way(save, monkeypatch):
    first, second = add_history(save, 1, 1, 2)
    ctx = type("Context", (), {"folder": save, "slot": 1, "notes": {}})()
    assert log_tools._log_behind_a_link(ctx, log_tools.MISSING_DEATHS_ID) is False and ctx.notes == {}
    real = lp.is_link
    monkeypatch.setattr(lp, "is_link", lambda path: Path(path) == second or real(path))
    assert log_tools._log_behind_a_link(ctx, log_tools.MISSING_DEATHS_ID) is True
    assert "never edited through a link" in ctx.notes[log_tools.MISSING_DEATHS_ID]


def test_the_reconciliation_report_is_never_written_through_a_junction(family, outside, junction):
    before = snapshot(outside)
    link = junction(family / rf.LOGS_ROOT / "Save 1" / "Logs" / rc.REPORT_FOLDER, outside)
    with pytest.raises(OSError, match="is a link"):
        rc.export(rc.reconcile(family, 1))
    assert snapshot(outside) == before
    os.rmdir(link)
    assert rc.export(rc.reconcile(family, 1)).is_file(), "with no link it is written as before"


def test_a_single_linked_log_file_is_named_as_skipped_not_the_whole_log(save, monkeypatch):
    import vf1_patcher_gui
    first, second, third = add_history(save, 1, 1, 2, 3)
    real = lp.is_link
    monkeypatch.setattr(lp, "is_link", lambda path: Path(path) == second or real(path))
    written: list[str] = []
    fake = type("Window", (), {"_append_log": lambda self, text: written.append(text)})()
    vf1_patcher_gui.VF1PatcherGUI._log_history_links(fake, "Last Names", save, [1])
    assert written == [f"Last Names: Family History 2.txt of Save 1 was skipped: {second} is a link (a junction or a "
                       "symbolic link) to another place, and a log is never edited through a link. The log's other "
                       "files were handled; a new record is never added while one of its files is a link (it would "
                       "be numbered without the records behind the link).\n"]


def test_a_log_after_linked_logs_is_read_and_not_called_lost(family, outside, junction):
    """Family History 1 and 2 are links (left out), 3 is a real file: 3 is read, so it is no file after a gap."""
    base = fh.history_folder(family, 1)
    third = base / "Family History 3.txt"
    os.replace(base / "Family History 1.txt", third)
    junction(base / "Family History 1.txt", outside)
    junction(base / "Family History 2.txt", outside)
    assert fh.files(family, 1) == [third]
    assert not [q.qid for q in rc.reconcile(family, 1).questions if q.qid.startswith("missing|")]


def test_a_gap_after_linked_logs_names_the_number_really_missing(family, outside, junction):
    """Links 1 and 2, real files 3 and 5: Family History 4 is the one missing, and only 5 is never read."""
    base = fh.history_folder(family, 1)
    os.replace(base / "Family History 1.txt", base / "Family History 3.txt")
    (base / "Family History 5.txt").write_bytes(b"Family: Testfamily (Save 1)\r\n")
    junction(base / "Family History 1.txt", outside)
    junction(base / "Family History 2.txt", outside)
    [q] = [q for q in rc.reconcile(family, 1).questions if q.qid.startswith("missing|")]
    assert q.qid == "missing|Family History 5.txt"
    assert "Family History 4.txt is not" in q.text(E)


def test_each_skipped_log_gets_a_run_log_line(save, outside, junction):
    import vf1_patcher_gui
    link = junction(history(save), outside)
    written: list[str] = []
    fake = type("Window", (), {"_append_log": lambda self, text: written.append(text)})()
    vf1_patcher_gui.VF1PatcherGUI._log_history_links(fake, "Rename Family", save, [1, 2])
    assert written == [f"Rename Family: the Family History log of Save 1 was not edited: {link} is a link (a junction "
                       "or a symbolic link) to another place, and a log is never edited through a link.\n"]
