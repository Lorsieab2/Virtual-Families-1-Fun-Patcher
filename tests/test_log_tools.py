"""Check Saves & Logs and Repair Saves & Logs (patcher/vf1_log_tools.py, and their place in vf1_patcher_gui.py).

Every test works on a save folder built in tmp_path from a real save's fixture (tests/fixtures/vf1_saves) with a fake
process list; no real save, game or process is touched. The repairs are checked to make the backup first, to change
only what was ticked, and to put every file back when anything fails.
"""
import json
import struct
import tkinter as tk
from datetime import datetime
from pathlib import Path

import pytest

import make_vf1_save_fixtures as fx
import vf1_save_layout as layout
import vf1_genealogy as gen
import vf1_log_tools as lt
import vf1_names
import vf1_save as vs
import vf1_save_backup as sb
from save_snapshots import wait_for_reports, without_reconciliation_reports

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "vf1_saves"
NOW = datetime(2026, 12, 3, 12, 0, 0)
LONG = "Alexandrina Montgomery"


@pytest.fixture(autouse=True)
def _repairs_only(monkeypatch):
    """These tests are about the repairs; the additions of what older records lack (Give last names to everyone in the
    family tree) are tested in tests/test_tree_last_names.py."""
    monkeypatch.setattr(lt, "KINDS", tuple(k for k in lt.KINDS if not k.addition))


class Processes:
    def __init__(self, running=False):
        self.running = running

    def find(self, exe_name):
        return [4242] if self.running else []


def fixture_save(name="generation6_left_home") -> bytes:
    return fx.rebuild(json.loads((FIXTURES / f"{name}.json").read_text("utf-8")))


def record_at(data: bytes, slot: int) -> int:
    return vs.parse_header(data).size + vs.GS_VILLAGERS - vs.GS_BASE + slot * vs.VILLAGER_RECORD


def with_value(data: bytes, slot: int, state_offset: int, value: int) -> bytes:
    out = bytearray(data)
    struct.pack_into("<i", out, record_at(data, slot) + lt.STATE_AT + state_offset, value)
    return bytes(out)


def with_name(data: bytes, slot: int, name: str) -> bytes:
    out = bytearray(data)
    at = record_at(data, slot) + 0x18
    out[at:at + 0x1C] = name.encode("ascii").ljust(0x1C, b"\0")
    return bytes(out)


def history_text(records: str) -> bytes:
    return ("Family: Lorsieab2 (Save 1)\r\n" + records).encode("utf-8")


BIRTH = ("[2026-10-24 12:34:56] Birth 1\r\n  Child: {name}\r\n    Sex: Female\r\n    Head: 26\r\n    Body: 8\r\n"
         "  Mother: Tilde\r\n    Head: 25\r\n    Body: 20\r\n  Father: (unknown)\r\n  Born as: Single birth\r\n"
         "  Generation: 6\r\n\r\n")


@pytest.fixture
def folder(tmp_path):
    save = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    save.mkdir(parents=True)
    (save / "Virtual Families1.ldw").write_bytes(fixture_save())
    return save


def history_file(folder: Path, k: int = 1) -> Path:
    path = gen.slot_root(folder, 1) / "Logs" / "Family History" / f"Family History {k}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def tree(folder: Path) -> dict[str, bytes]:
    wait_for_reports()                      # no reconciliation report half-written while the folder is read
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER not in p.relative_to(folder).parts}


def lines(result, verdict):
    return [line for line in result.text.splitlines() if line.strip().startswith(verdict)]


# ------------------------------------------------------------------ Check Saves & Logs


def test_a_clean_family_has_nothing_wrong_and_nothing_to_repair(folder):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Pennella")))
    before = tree(folder)
    result = lt.check(folder, 1)
    assert result.wrong == 0 and result.repairs == []
    assert result.summary.startswith("Save 1: nothing is confirmed wrong (")
    assert "== Virtual Families1.ldw" in result.text and "reads as a save: generation 6" in result.text
    assert "1 record(s), each whole." in result.text
    assert tree(folder) == before                                       # only read


DAILY = ("[2026-10-25 14:00:00] Daily changes 1\r\n  Name: Tilde\r\n  From: 2026-10-24 12:00:00\r\n"
         "  To: 2026-10-25 14:00:00\r\n  Game days: 2\r\n  Age: 30\r\n  Sex: Female\r\n  Head: 25\r\n  Body: 20\r\n"
         "  Health: 90 -> 80\r\n  Became sick: between 2026-10-24 12:00:00 and 2026-10-24 18:00:00\r\n"
         "  Recovered: 2026-10-25 09:10:11\r\n  Changed by: Everyday life\r\n  Generation: 6\r\n\r\n")


def test_a_daily_changes_record_is_read_and_never_flagged(folder):
    # vf1logs.dll's Daily changes record (docs/FAMILY_HISTORY.md): one more kind of record, nothing to put right
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Pennella") + DAILY))
    result = lt.check(folder, 1)
    assert result.wrong == 0 and result.repairs == []
    assert "2 record(s), each whole." in result.text
    assert "Tilde is recorded as dead" not in result.text
    import vf1_family_history as history
    e = history.entries(DAILY.replace("\r\n", "\n"))[0]
    assert (e.kind, e.number, e.get("Name"), e.get("Game days"), e.generation()) == ("Daily changes", 1, "Tilde", "2", 6)
    assert e.get("Changed by") == "Everyday life"
    h = history.parse(DAILY)
    assert [x.kind for x in h.entries] == ["Daily changes"] and not h.deaths and not h.events


def test_check_refuses_a_slot_with_no_family(folder):
    with pytest.raises(lt.LogToolError, match="has no family"):
        lt.check(folder, 2)


def test_a_save_cut_short_is_wrong_and_not_repairable(folder):
    path = folder / "Virtual Families1.ldw"
    path.write_bytes(path.read_bytes()[:5000])
    result = lt.check(folder, 1)
    assert any("is cut short" in line and "not repairable" in line for line in lines(result, "WRONG"))
    assert result.repairs == []


def test_an_older_copy_cut_short_is_only_a_note(folder):
    (folder / "Virtual Families21.ldw").write_bytes(fixture_save()[:300])
    result = lt.check(folder, 1)
    assert result.wrong == 0 and any("Virtual Families21.ldw" in line for line in result.text.splitlines())
    assert any("older copy" in line for line in lines(result, "NOTE"))


def test_values_outside_the_games_ranges_are_wrong_and_repairable(folder):
    data = with_value(with_value(fixture_save(), 0, 0x0C, 150), 3, 0x50, -7)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    result = lt.check(folder, 1)
    wrong = lines(result, "WRONG")
    assert any("Bengor: health 150" in line and "reset to 100" in line for line in wrong)
    assert any("Pennella: \"Wants kids?\" -7" in line and "reset to 1" in line for line in wrong)
    assert [r.id for r in result.repairs] == ["reset_values"]


def test_a_cut_off_record_is_wrong_and_a_missing_blank_line_a_note(folder):
    history_file(folder, 1).write_bytes(history_text(BIRTH.format(name="Pennella"))[:-30])
    history_file(folder, 2).write_bytes(history_text(BIRTH.format(name="Tilde"))[:-2])
    result = lt.check(folder, 1)
    assert any("ends in the middle of a line" in line for line in lines(result, "WRONG"))
    assert any("no blank line after it" in line for line in lines(result, "NOTE"))
    fix = next(r for r in result.repairs if r.id == "end_cut_records")
    assert len(fix.changes) == 2


def test_the_log_against_the_save(folder):
    # Pennella has a record; a Death of the living Tilde; the log one generation ahead of the save.
    death = ("[2026-10-25 08:00:00] Death 1\r\n  Name: Tilde\r\n  Age at death: 30\r\n  Sex: Female\r\n"
             "  Cause of death: Old age\r\n  Head: 25\r\n  Body: 20\r\n  Generation: 7\r\n\r\n")
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Pennella") + death))
    result = lt.check(folder, 1)
    notes = "\n".join(lines(result, "NOTE"))
    assert "Tilde is recorded as dead (Death 1) but is alive in the save" in notes
    assert "have no record in the log" in notes and "Bengor" in notes and "Pennella" not in notes.split("log")[1]
    assert "the log reaches generation 7, the save 6" in notes
    assert result.wrong == 0                     # a log is a lower bound: none of this is proof of an error


def test_a_damaged_sidecar_is_wrong_and_a_stale_one_a_note(folder):
    data = (folder / "Virtual Families1.ldw").read_bytes()
    kids = folder / layout.older_place("", "Children") / "Virtual Families1.ldw.dat"
    kids.parent.mkdir(parents=True)
    kids.write_bytes(gen.make_children_sidecar(data[:-1] + b"\x01", 6, 0, 0, []))      # another version of the save
    revive = folder / layout.older_place("", "Revive") / "Virtual Families1.ldw.dat"
    revive.parent.mkdir(parents=True)
    revive.write_bytes(b"VF1REVV\0 not a revive file")
    result = lt.check(folder, 1)
    assert any("Revive file is damaged" in line for line in lines(result, "WRONG"))
    assert any("describes another version" in line for line in lines(result, "NOTE"))
    fix = next(r for r in result.repairs if r.id == "set_aside")
    assert [c.moved_to.name for c in fix.changes] == ["Virtual Families1.ldw.unreadable-1.dat"]


def test_a_short_form_the_names_file_lost_is_proved_by_the_log(folder):
    short = vf1_names.short_form(LONG, vf1_names.MEMBER_ROOM, {})
    assert short == "Alexandrina Mon..."
    (folder / "Virtual Families1.ldw").write_bytes(with_name(fixture_save(), 3, short))
    history_file(folder).write_bytes(history_text(BIRTH.format(name=LONG)))
    result = lt.check(folder, 1)
    assert any(f"the Family History log names \"{LONG}\"" in line for line in lines(result, "NOTE"))
    assert [r.id for r in result.repairs] == ["restore_whole_names"]


def test_a_short_form_the_log_cannot_prove_is_left_alone():
    assert lt.short_form_of(LONG, "Alexandrina Mon...", vf1_names.MEMBER_ROOM)
    assert lt.short_form_of("Alexandrina Monroeville", "Alexandrina Mon...", vf1_names.MEMBER_ROOM)
    assert not lt.short_form_of("Alexandra", "Alexandrina Mon...", vf1_names.MEMBER_ROOM)
    assert not lt.short_form_of("Short", "Short", vf1_names.MEMBER_ROOM)
    assert lt.short_form_of(LONG, "Alexandrina Mo2...", vf1_names.MEMBER_ROOM)


def test_two_whole_names_for_one_short_form_are_not_guessed(folder):
    short = vf1_names.short_form(LONG, vf1_names.MEMBER_ROOM, {})
    (folder / "Virtual Families1.ldw").write_bytes(with_name(fixture_save(), 3, short))
    history_file(folder).write_bytes(history_text(BIRTH.format(name=LONG) + BIRTH.format(name="Alexandrina Monroeville")
                                                  .replace("Birth 1", "Birth 2")))
    result = lt.check(folder, 1)
    assert result.repairs == [] and any("so it is left as it is" in line for line in lines(result, "NOTE"))


def test_a_file_that_is_not_a_last_names_file_is_wrong_and_not_repairable(folder):
    path = folder / layout.DATA / "Last Names" / "Virtual Families1.ldw.dat"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"garbage\n")
    result = lt.check(folder, 1)
    assert any("is not a Last Names file" in line and "not repairable" in line for line in lines(result, "WRONG"))
    assert result.repairs == []


def test_statistics_and_the_game_log(folder):
    stats = gen.slot_root(folder, 1) / "Statistics" / "Family Statistics.dat"
    stats.parent.mkdir(parents=True)
    stats.write_bytes(b"VF FAMILY STATISTICS v0\n")
    (folder / "ldwLog.txt").write_bytes(b"line\r\n\0\0\0")
    result = lt.check(folder, 1)
    notes = "\n".join(lines(result, "NOTE"))
    assert "is not a Family Statistics state file" in notes and "3 NUL byte(s)" in notes


# ------------------------------------------------------------------ Repair Saves & Logs


def test_repair_is_refused_while_the_game_runs(folder):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Pennella"))[:-30])
    before = tree(folder)
    with pytest.raises(lt.GameRunning, match="Quit the game first"):
        lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(running=True), now=NOW)
    assert tree(folder) == before and not (folder / sb.BACKUPS_FOLDER).exists()


def test_repair_backs_up_first_and_does_only_what_was_ticked(folder, monkeypatch):
    data = with_value(fixture_save(), 0, 0x0C, 150)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    log = history_file(folder)
    cut = history_text(BIRTH.format(name="Pennella"))[:-30]
    log.write_bytes(cut)
    seen = {}
    real = sb.copy_save_folder

    def spy(*args, **kwargs):
        seen["at backup"] = log.read_bytes()
        return real(*args, **kwargs)

    monkeypatch.setattr(sb, "copy_save_folder", spy)
    result = lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(), now=NOW)
    assert seen["at backup"] == cut                                     # the backup was made before the write
    ended, record = log.read_bytes().split(b"\r\n\r\n", 1)              # the line ended, nothing else changed
    assert ended + b"\r\n\r\n" == cut + b"\r\n\r\n"
    assert record.startswith(b"[2026-12-03 12:00:00] Repaired 1\r\n"), "then the repair's own record"
    assert (folder / "Virtual Families1.ldw").read_bytes() == data      # not ticked: left as it is
    backups = sb.list_backups(folder)
    assert len(backups) == 1 and backups[0].before_repair and backups[0].label.endswith("(before repair)")
    copy = sb.backup_contents(backups[0].path)[log.relative_to(folder)]     # a long one in its Long Paths folder
    assert sb.lp.long_path(copy).read_bytes() == cut
    assert [r.id for r in result.done] == ["end_cut_records"]
    assert "(before repair)" in lt.describe(result)
    assert [r.id for r in lt.check(folder, 1).repairs] == ["reset_values"]


def test_reset_values_clamps_and_rematches_the_sidecars(folder):
    data = with_value(with_value(fixture_save(), 0, 0x0C, 150), 4, 0x3C, -900)
    path = folder / "Virtual Families1.ldw"
    path.write_bytes(data)
    kids = folder / layout.older_place("", "Children") / "Virtual Families1.ldw.dat"
    kids.parent.mkdir(parents=True)
    kids.write_bytes(gen.make_children_sidecar(data, 6, 0, 0, []))
    lt.repair(folder, 1, {"reset_values"}, processes=Processes(), now=NOW)
    fixed = path.read_bytes()
    changed = [i for i in range(len(data)) if data[i] != fixed[i]]
    health = record_at(data, 0) + lt.STATE_AT + 0x0C
    trend = record_at(data, 4) + lt.STATE_AT + 0x3C
    assert set(changed) <= set(range(health, health + 4)) | set(range(trend, trend + 4))
    save = vs.parse_save(fixed)
    assert save.villagers[0].health == 100 and save.villagers[4].stats[2] == -500
    assert gen.sidecar_key(kids.read_bytes()) == (gen.fnv1a64(fixed), len(fixed))
    assert lt.check(folder, 1).wrong == 0


def test_reset_values_re_matches_a_time_skip_under_way(folder):
    """Repair's reset rewrites the save, so its Time Skip file is re-matched to the new bytes with the Children files
    (vf1_genealogy.children_rekeys): the skip under way goes on at the next load."""
    from test_copy_slot import time_skip_file
    data = with_value(fixture_save(), 0, 0x0C, 150)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    skip = folder / "Virtual Families 1 Patcher Data" / "Time Skip" / "Virtual Families1.ldw.dat"
    skip.parent.mkdir(parents=True)
    skip.write_bytes(time_skip_file(data, 12, 3, True))
    lt.repair(folder, 1, {"reset_values"}, processes=Processes(), now=NOW)
    fixed = (folder / "Virtual Families1.ldw").read_bytes()
    assert fixed != data and skip.read_bytes() == time_skip_file(fixed, 12, 3, True)


def test_a_repair_adds_one_repaired_record_listing_each_value_reset(folder):
    """The owner (2026-12-06): "everything is important and must be logged". One record per repair run."""
    data = with_value(with_value(fixture_save(), 0, 0x0C, 150), 4, 0x3C, -900)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    log = history_file(folder)
    log.write_bytes(history_text(BIRTH.format(name="Pennella")))
    save = vs.read_save(folder / "Virtual Families1.ldw")
    who0, who4 = save.villagers[0].name, save.villagers[4].name
    lt.repair(folder, 1, {"reset_values"}, processes=Processes(), now=NOW)
    added = log.read_bytes()[len(history_text(BIRTH.format(name="Pennella"))):].decode("utf-8")
    assert added == (
        "[2026-12-03 12:00:00] Repaired 1\r\n"
        "  Repair: Reset values the game cannot hold\r\n"
        f"    Changed: {who0}: health 150, which the game keeps within its range; reset to 100\r\n"
        f"    Changed: {who4}: happiness trend -900, which the game keeps within its range; reset to -500\r\n"
        "  How: Repair Saves & Logs\r\n"
        "  Backup: Backup 2026-12-03 12-00-00 (before repair)\r\n"
        "  Generation: 6\r\n\r\n")
    assert lt.check(folder, 1).wrong == 0, "the record itself is whole"
    with pytest.raises(lt.LogToolError, match="nothing to repair"):
        lt.repair(folder, 1, {"reset_values"}, processes=Processes(), now=NOW)
    assert log.read_bytes().count(b"] Repaired ") == 1, "nothing changed, nothing logged"


def test_a_repair_numbers_its_record_after_the_earlier_ones_and_never_starts_a_log(folder):
    data = with_value(fixture_save(), 0, 0x0C, 150)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    lt.repair(folder, 1, {"reset_values"}, processes=Processes(), now=NOW)
    assert not gen.slot_root(folder, 1).exists(), "no log: none is started"
    (folder / "Virtual Families1.ldw").write_bytes(data)
    history_file(folder, 1).write_bytes(history_text("[2026-12-01 09:00:00] Repaired 4\r\n  How: x\r\n\r\n"))
    history_file(folder, 2).write_bytes(history_text(BIRTH.format(name="Pennella")))
    lt.repair(folder, 1, {"reset_values"}, processes=Processes(), now=NOW)
    assert b"[2026-12-03 12:00:00] Repaired 5\r\n" in history_file(folder, 2).read_bytes()
    assert b"Repaired 5" not in history_file(folder, 1).read_bytes(), "only the newest file is added to"


def test_set_aside_never_deletes(folder):
    revive = folder / layout.older_place("", "Revive") / "Virtual Families1.ldw.dat"
    revive.parent.mkdir(parents=True)
    revive.write_bytes(b"VF1REVV\0 not a revive file")
    lt.repair(folder, 1, {"set_aside"}, processes=Processes(), now=NOW)
    assert not revive.exists()
    assert (revive.parent / "Virtual Families1.ldw.unreadable-1.dat").read_bytes() == b"VF1REVV\0 not a revive file"


def test_restore_whole_names_only_adds_lines(folder):
    short = vf1_names.short_form(LONG, vf1_names.MEMBER_ROOM, {})
    (folder / "Virtual Families1.ldw").write_bytes(with_name(fixture_save(), 3, short))
    history_file(folder).write_bytes(history_text(BIRTH.format(name=LONG)))
    names = vf1_names.names_path(folder, 1)
    names.parent.mkdir(parents=True)
    other = vf1_names.Entry("Bartholomew Fit...", 18, "Bartholomew Fitzgerald")
    old = vf1_names.render([other]) + b"cut short line\n"
    names.write_bytes(old)
    lt.repair(folder, 1, {"restore_whole_names"}, processes=Processes(), now=NOW)
    now = names.read_bytes()
    assert now.startswith(old)                                         # nothing in the file changed
    assert vf1_names.Book(folder).full(1, short) == LONG
    assert lt.check(folder, 1).repairs == []


def test_restore_whole_names_keeps_an_older_names_files_own_format(folder):
    """A Names file with the older header ("VF1 Names 1", records without a CRC) gets records it can read back."""
    short = vf1_names.short_form(LONG, vf1_names.MEMBER_ROOM, {})
    (folder / "Virtual Families1.ldw").write_bytes(with_name(fixture_save(), 3, short))
    history_file(folder).write_bytes(history_text(BIRTH.format(name=LONG)))
    names = vf1_names.names_path(folder, 1)
    names.parent.mkdir(parents=True)
    old = f"{vf1_names.HEADER_V1}\nBartholomew Fit...\t18\tBartholomew Fitzgerald\n".encode("utf-8")
    names.write_bytes(old)
    assert [r.id for r in lt.check(folder, 1).repairs] == ["restore_whole_names"]
    lt.repair(folder, 1, {"restore_whole_names"}, processes=Processes(), now=NOW)
    assert names.read_bytes() == old + f"{short}\t{vf1_names.MEMBER_ROOM}\t{LONG}\n".encode("utf-8")
    assert vf1_names.Book(folder).full(1, short) == LONG
    assert lt.check(folder, 1).repairs == []


def test_an_empty_save_is_reported_not_a_crash(folder):
    (folder / "Virtual Families1.ldw").write_bytes(b"")
    result = lt.check(folder, 1)
    assert any("is empty (0 bytes)" in line for line in lines(result, "WRONG"))
    assert "== Virtual Families1.ldw" in result.text


def test_a_failed_backup_changes_nothing(folder, monkeypatch):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Pennella"))[:-30])
    before = tree(folder)

    def broken(*args, **kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    with pytest.raises(lt.LogToolError, match="backup before repairing failed"):
        lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(), now=NOW)
    assert tree(folder) == before


def test_a_failure_part_way_puts_every_file_back(folder, monkeypatch):
    first, second = history_file(folder, 1), history_file(folder, 2)
    first.write_bytes(history_text(BIRTH.format(name="Pennella"))[:-30])
    second.write_bytes(history_text(BIRTH.format(name="Tilde"))[:-30])
    before = tree(folder)
    real = lt._write
    calls = []

    def flaky(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("the disk said no")
        real(path, data)

    monkeypatch.setattr(lt, "_write", flaky)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(), now=NOW)
    assert tree(folder) == before
    assert sb.list_backups(folder)                                       # the backup is kept


def test_nothing_to_repair_is_said(folder):
    with pytest.raises(lt.LogToolError, match="nothing to repair"):
        lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(), now=NOW)
    assert not (folder / sb.BACKUPS_FOLDER).exists()


# ------------------------------------------------------------------ the window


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
def app(tk_root, tmp_path, folder, monkeypatch):
    import vf1_patcher_gui as gui
    documents = tmp_path / "Documents"
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: documents)
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    top = tk.Toplevel(tk_root)
    top.withdraw()
    window = gui.VF1PatcherGUI(top)
    window._open_work_wait = lambda label: None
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


def test_both_tools_are_on_the_tools_tab_with_a_question_mark(app):
    tools = app.root.nametowidget(app.sections.tabs()[2])
    texts = [w.cget("text") for w in walk(tools) if w.winfo_class() in ("TLabel", "TButton")]
    assert "Check Saves & Logs..." in texts and "Repair Saves & Logs..." in texts
    assert {"check_logs", "repair_logs"} <= app.help_keys


def test_check_shows_the_report(app, folder):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Pennella"))[:-30])
    dialog = app.check_saves_and_logs()
    assert dialog._vf1_slot_list.get(0) == "Save 1: Lorsieab2" and dialog._vf1_slot_list.curselection() == (0,)
    assert str(dialog._vf1_go_button.cget("text")) == "Check"
    before = tree(folder)
    dialog._vf1_start()
    report = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)]
    text = next(w._vf1_text for w in walk(app.root) if hasattr(w, "_vf1_text"))
    assert "ends in the middle of a line" in text.get("1.0", "end")
    assert app.status_var.get().startswith("Check Saves & Logs: Lorsieab2: Save 1: 1 confirmed wrong")
    assert tree(folder) == before and report
    dialog.destroy()


def test_repair_ticks_repairs_and_reports(app, folder):
    log = history_file(folder)
    cut = history_text(BIRTH.format(name="Pennella"))[:-30]
    log.write_bytes(cut)
    dialog = app.repair_saves_and_logs()
    assert str(dialog._vf1_go_button.cget("text")) == "Repair Saves & Logs..."
    dialog._vf1_start()
    checklist = next(w for w in walk(app.root) if hasattr(w, "_vf1_ticks"))
    assert [fix_id for fix_id, var in checklist._vf1_ticks if var.get()] == ["end_cut_records"]
    checklist._vf1_start()
    assert log.read_bytes().startswith(cut + b"\r\n\r\n[") and b"] Repaired 1\r\n" in log.read_bytes()
    assert app.shown[-1][0] == "showinfo" and "(before repair)" in app.shown[-1][1][1]
    assert app.status_var.get() == "Repair Saves & Logs: Lorsieab2: 1 repair(s) done."
    dialog.destroy()


def test_a_save_this_tool_cannot_read_can_still_be_checked(app, folder):
    """Check Saves & Logs offers any family with a save file: one cut short is chosen and reported, not hidden."""
    save = folder / "Virtual Families1.ldw"
    save.write_bytes(save.read_bytes()[:100])
    dialog = app.check_saves_and_logs()
    assert dialog is not None and dialog._vf1_slot_list.curselection() == (0,)
    assert str(dialog._vf1_go_button.cget("state")) == "normal"
    dialog._vf1_start()
    text = next(w._vf1_text for w in walk(app.root) if hasattr(w, "_vf1_text"))
    assert "WRONG" in text.get("1.0", "end")
    assert app.status_var.get().startswith("Check Saves & Logs: Save 1: ")
    dialog.destroy()


def test_repair_with_nothing_to_do_still_opens_the_checklist(app, folder):
    """As the Virtual Villagers patcher's: the checklist always opens (it holds Backups... and Game speed... too), each
    kind a disabled row with its gray note; Repair with nothing ticked backs the save folder up and says where,
    as the Virtual Villagers patcher's Repair (it always runs), and changes nothing else."""
    dialog = app.repair_saves_and_logs()
    dialog._vf1_start()
    checklist = next(w for w in walk(app.root) if hasattr(w, "_vf1_ticks"))
    assert checklist._vf1_ticks == [] and app.shown == []
    assert app.status_var.get() == "Repair Saves & Logs: Lorsieab2: nothing to repair."
    before = tree(folder)
    checklist._vf1_start()
    assert app.shown[-1][0] == "showinfo" and app.shown[-1][1][1].startswith("Backup: ")
    assert len(sb.list_backups(folder)) == 1 and sb.list_backups(folder)[0].before_repair
    assert tree(folder) == before                                     # the backup alone
    assert app.status_var.get() == "Repair Saves & Logs: Lorsieab2: 0 repair(s) done."
    dialog.destroy()


def test_repair_refuses_a_running_game(app, folder, monkeypatch):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Pennella"))[:-30])
    before = tree(folder)
    monkeypatch.setattr(sb, "WindowsProcesses", lambda: Processes(running=True))
    dialog = app.repair_saves_and_logs()
    dialog._vf1_start()
    assert app.shown[-1][0] == "showerror" and "Quit the game first" in app.shown[-1][1][1]
    # Nothing changed but the read-only reconciliation's report, which the picker writes on its own (save_snapshots)
    assert without_reconciliation_reports(tree(folder)) == before
    dialog.destroy()
