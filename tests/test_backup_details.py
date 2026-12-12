"""Backups... Details (patcher/vf1_backup_details.py, patcher/vf1_backup_details_window.py): what each family save
in a backup holds, read-only, as the Virtual Villagers Fun Patcher's Backups window shows it.

The saves are the committed real-save fixtures (tests/fixtures/vf1_saves, rebuilt by tools/make_vf1_save_fixtures.py)
copied into a temporary Documents\\LDW folder's Backups; no real save is read or committed.
"""
from __future__ import annotations

import json
import os
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path

import pytest

import make_vf1_save_fixtures as fx
import vf1_backup_details as bd
import vf1_names
import vf1_rename_family
import vf1_save as vs
import vf1_save_backup as sb

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "vf1_saves"


def fixture(name: str) -> bytes:
    return fx.rebuild(json.loads((FIXTURES / f"{name}.json").read_text("utf-8")))


def snapshot(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {str(p.relative_to(folder)): (p.read_bytes() if p.is_file() else b"", p.stat().st_mtime_ns)
            for p in sorted(folder.rglob("*"))}


@pytest.fixture
def save_folder(tmp_path):
    folder = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    return folder


def make_backup(save_folder: Path, stamp: str, slots: dict[int, bytes], label: str = "") -> Path:
    folder = save_folder / sb.BACKUPS_FOLDER / (f"Backup {stamp}" + (f" {label}" if label else ""))
    folder.mkdir(parents=True)
    for slot, data in slots.items():
        (folder / f"{vs.SAVE_PREFIX}{slot}.ldw").write_bytes(data)
    return folder


def test_a_backup_shows_what_the_save_reader_reads(save_folder):
    data = fixture("generation6_left_home")
    backup = make_backup(save_folder, "2026-11-01 10-00-00", {2: data})
    logs = backup / "Virtual Families 1 Patcher" / "Save 2" / "Logs" / "Family History"
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_text("log\n", encoding="utf-8")
    (logs / "Family History 2.txt").write_text("log\n", encoding="utf-8")
    [info] = sb.list_backups(save_folder)
    got = bd.read_backup(info)
    [slot] = got.slots
    save = vs.parse_save(data)
    people = save.household()
    assert slot.slot == 2 and slot.notes == []
    assert slot.family == save.family_name and slot.family
    assert slot.generation == save.generation == 6
    assert slot.at_home == sum(1 for v in people if not v.dead and not v.left_home)
    assert slot.left_home == sum(1 for v in people if not v.dead and v.left_home) > 0
    assert slot.money == int(save.money) and slot.food == save.food
    assert slot.game_seconds == save.time.seconds_at_save()
    assert slot.last_played == float(save.header.epoch + save.time.saved_at)
    assert slot.saved == pytest.approx((backup / "Virtual Families2.ldw").stat().st_mtime)
    assert slot.logs == {"Family History": 2}
    text = "\n".join(bd.backup_lines(got))
    assert f"Save 2: {save.family_name}" in text
    assert f"Family members: {slot.living:,} living ({slot.at_home:,} at home, {slot.left_home:,} left home)" in text
    assert f"Money: ${int(save.money):,}" in text
    assert "Generation: 6" in text
    assert "Patcher logs: Family History (2 files)" in text
    assert "(the save file's own time)" in text and "None" not in text
    assert "Save slots held: 2" in text


def test_babies_on_the_way_are_counted_apart(save_folder):
    data = fixture("pregnant_unborn_baby")
    make_backup(save_folder, "2026-11-01 10-00-00", {1: data})
    [slot] = bd.read_backup(sb.list_backups(save_folder)[0]).slots
    unborn = [s for s in vs.parse_save(data).pending_babies if 0 <= s < vs.VILLAGER_SLOTS]
    assert unborn and slot.babies == len(unborn)
    assert f"{len(unborn)} bab{'ies' if len(unborn) != 1 else 'y'} on the way" in bd.members_words(slot)


def test_a_long_family_name_is_shown_whole_from_the_backups_names_file(save_folder):
    data = bytearray(fixture("generation6_left_home"))
    whole = "The Very Long Family Name Of Many Generations"
    book = vf1_names.Book(save_folder)
    short, entry = book.store(1, whole, 19)
    assert entry is not None and short != whole
    at = vs.parse_header(bytes(data)).size + vs.GS_FAMILY_NAME - vs.GS_BASE
    raw = short.encode("utf-8")
    data[at:at + 0x1C] = raw + b"\0" * (0x1C - len(raw))
    backup = make_backup(save_folder, "2026-11-01 10-00-00", {1: bytes(data)})
    names = vf1_names.names_path(backup, 1)
    names.parent.mkdir(parents=True)
    names.write_bytes(vf1_names.render([entry]))
    [slot] = bd.read_backup(sb.list_backups(save_folder)[0]).slots
    assert slot.family == whole
    assert f"Save 1: {whole}" in bd.backup_lines(bd.read_backup(sb.list_backups(save_folder)[0]))


def test_an_unreadable_save_shows_unknown_and_the_rest_of_the_backup(save_folder):
    make_backup(save_folder, "2026-11-01 10-00-00", {1: fixture("parents_died_old_age"), 3: b"ldwg" + b"\0" * 64})
    got = bd.read_backup(sb.list_backups(save_folder)[0])
    assert [s.slot for s in got.slots] == [1, 3]
    good, bad = got.slots
    assert good.family and good.notes == []
    for value in (bad.family, bad.money, bad.food, bad.living, bad.generation, bad.last_played, bad.speed):
        assert value is None
    assert bad.saved is not None                  # the file's own time is still known
    text = "\n".join(bd.slot_lines(bad))
    assert "Save 3: unknown" in text and "is not a Virtual Families save this tool can read" in text
    for words in ("Family members: unknown", "Money: unknown", "Food: unknown", "Game speed: unknown",
                  "Last played: unknown", "Generation: unknown"):
        assert words in text
    assert "None" not in text


def test_a_missing_save_says_it_could_not_be_read():
    got = bd.read_slot(Path("Z:/no/such/folder/anywhere"), 4)
    assert got.saved is None and got.notes and got.notes[0].startswith("The save could not be read")
    assert "Save 4: unknown" in bd.slot_lines(got)


def test_a_slot_with_only_an_older_copy_is_not_shown_as_a_family_save(save_folder):
    # The game's older copy of slot 2 (Virtual Families22.ldw) without slot 2's own save: Restore Saves lists the
    # slot, but Details shows only the saves the backup itself holds (as the Virtual Families 2 patcher does).
    backup = make_backup(save_folder, "2026-11-01 10-00-00", {1: fixture("parents_died_old_age")})
    (backup / f"{vs.SAVE_PREFIX}22.ldw").write_bytes(fixture("parents_died_old_age"))
    [info] = sb.list_backups(save_folder)
    assert 2 in info.slots
    assert [s.slot for s in bd.read_backup(info).slots] == [1]


def test_an_impossible_time_is_unknown():
    now = time.time()
    assert bd._plausible(12, now) is None
    assert bd._plausible(now + 20 * 365 * 86400, now) is None
    assert bd._plausible(now - 3600, now) == pytest.approx(now - 3600)


def test_the_backup_label_and_summary():
    info = sb.BackupInfo(Path("x"), datetime(2026, 12, 3, 14, 3, 9), True, 3, 2048, [])
    assert bd.backup_label(info) == "3 December 2026, 2:03:09 PM (before restore)"
    assert bd.summary(info).startswith("3 December 2026, 2:03:09 PM (before restore)   no family saves   3 files")


@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


def old_backup(save_folder: Path) -> Path:
    """A backup with family saves, a save that cannot be read, the options file and a log, all a month old."""
    backup = make_backup(save_folder, "2026-11-01 10-00-00",
                         {1: fixture("generation6_left_home"), 2: fixture("pregnant_unborn_baby"), 4: b"junk"})
    (backup / "Virtual Families0.ldw").write_bytes(b"options")
    logs = backup / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History"
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_text("log\n", encoding="utf-8")
    old = time.time() - 30 * 86400
    for path in backup.rglob("*"):
        os.utime(path, (old, old))
    return backup


def test_reading_details_never_changes_a_backup(save_folder):
    """The backup's bytes and modified times are the same after Details read it."""
    old_backup(save_folder)
    before = snapshot(save_folder)
    for info in sb.list_backups(save_folder):
        assert len(bd.read_backup(info).slots) == 3
        bd.backup_lines(bd.read_backup(info))
        bd.summary(info)
    assert snapshot(save_folder) == before


def test_the_details_window_never_changes_a_backup(tk_root, save_folder):
    import vf1_backup_details_window as w
    backup = old_backup(save_folder)
    before = snapshot(save_folder)
    window = w.show_backup_details(tk_root, [save_folder], save_folder, backup)
    window.withdraw()
    window.backups_select()
    assert "Save 4: unknown" in window.backups_text.get("1.0", "end")
    window.backups_refresh()
    window.backups_close()
    assert snapshot(save_folder) == before


def test_the_window_lists_backups_newest_first_and_shows_the_one_asked_for(tk_root, save_folder):
    import vf1_backup_details_window as w
    older = make_backup(save_folder, "2026-11-01 10-00-00", {1: fixture("generation6_left_home")})
    make_backup(save_folder, "2026-11-02 10-00-00", {2: fixture("pregnant_unborn_baby")}, "(before restore)")
    window = w.show_backup_details(tk_root, [save_folder], save_folder, older)
    window.withdraw()
    try:
        assert window.backups_list.size() == 2
        assert window.backups_list.get(0).startswith("2 November 2026, 10:00:00 AM (before restore)")
        assert window.backups_list.curselection() == (1,)
        shown = window.backups_text.get("1.0", "end")
        assert "Backup: 1 November 2026, 10:00:00 AM" in shown and "Save 1: " in shown
        assert "Family members:" in shown and "Money: $" in shown
        window.backups_list.selection_clear(0, "end")
        window.backups_list.selection_set(0)
        window.backups_select()
        assert "Save 2: " in window.backups_text.get("1.0", "end")
        assert int(window.minsize()[1]) >= w.MIN_HEIGHT
    finally:
        window.backups_close()


def test_a_folder_with_no_backups_says_so(tk_root, save_folder):
    import vf1_backup_details_window as w
    window = w.show_backup_details(tk_root, [save_folder])
    window.withdraw()
    try:
        assert window.backups_list.size() == 0
        assert "has no backups yet" in window.backups_text.get("1.0", "end")
    finally:
        window.backups_close()


def test_the_window_only_reads():
    source = (ROOT / "patcher" / "vf1_backup_details_window.py").read_text(encoding="utf-8")
    reader = (ROOT / "patcher" / "vf1_backup_details.py").read_text(encoding="utf-8")
    for code in (source, reader):
        for writes in ("write_bytes", "write_text", ".unlink(", "rename(", "replace(", "mkdir(", "shutil",
                       "open("):
            assert writes not in code, writes
    assert vf1_rename_family.menu_name  # the slot menu name comes from the tool that writes it


def test_restore_saves_and_back_up_saves_open_details():
    gui = (ROOT / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    assert 'ttk.Button(buttons, text=T("gui.details_link", "Details..."), command=show_details)' in gui
    assert "vf1_backup_details_window.show_backup_details(dialog, folders, item[0], item[1].path)" in gui
    assert 'self._link(frame, T("gui.details_link", "Details..."),' in gui


def test_details_in_restore_saves_and_back_up_saves_open_the_backup(tk_root, tmp_path, save_folder, monkeypatch):
    import vf1_backup_details_window as w
    import vf1_patcher_gui as gui

    documents = tmp_path / "Documents"
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: documents)
    (save_folder / "Virtual Families1.ldw").write_bytes(fixture("generation6_left_home"))
    older = make_backup(save_folder, "2026-11-01 10-00-00", {1: fixture("generation6_left_home")})
    make_backup(save_folder, "2026-11-02 10-00-00", {2: fixture("pregnant_unborn_baby")})
    opened = []
    real = w.show_backup_details
    monkeypatch.setattr(w, "show_backup_details", lambda *a, **k: opened.append(real(*a, **k)) or opened[-1])
    top = tk.Toplevel(tk_root)
    top.withdraw()
    try:
        app = gui.VF1PatcherGUI(top)
        dialog = app._show_restore_window(app._save_folders()[1])
        dialog.withdraw()
        dialog._vf1_listbox.selection_clear(0, "end")
        dialog._vf1_listbox.selection_set(1)
        dialog._vf1_details()
        window = opened[-1]
        window.withdraw()
        assert window.backups_list.curselection() == (1,)
        assert "Backup: 1 November 2026, 10:00:00 AM" in window.backups_text.get("1.0", "end")
        window.backups_close()
        assert dialog.grab_current() in (None, dialog)       # the Restore Saves window holds the patcher again
        later = app._backup_details(dialog, save_folder, older)
        later.withdraw()
        assert "Save 1: " in later.backups_text.get("1.0", "end")
        later.backups_close()
        dialog.destroy()
    finally:
        for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
            tk_root.tk.call("after", "cancel", pending)
        top.destroy()


# ------------------------------------------------------------------ Real hours played (VV's Real Hours Played)


def test_real_hours_played_run_from_family_began_to_last_played(save_folder):
    """The Virtual Villagers patcher's Real Hours Played (real time since the village was founded, time the game was
    closed included), as it stood when the save was written: whole hours from the save's start stamp to its own time."""
    data = fixture("generation6_left_home")
    make_backup(save_folder, "2026-11-01 10-00-00", {2: data})
    [slot] = bd.read_backup(sb.list_backups(save_folder)[0]).slots
    save = vs.parse_save(data)
    assert slot.began is not None and slot.last_played is not None
    assert slot.hours_played == (save.time.saved_at - save.stats.village_started) // 3600 == 43_896
    lines = bd.slot_lines(slot)
    assert "  Real hours played: 43,896 (real time since the family began, to when the save was written)" in lines
    assert lines.index("  Real hours played: 43,896 (real time since the family began, to when the save was "
                       "written)") == next(n for n, line in enumerate(lines) if line.startswith("  Last saved:")) + 1


def test_real_hours_played_under_an_hour_are_zero(save_folder):
    make_backup(save_folder, "2026-11-01 10-00-00", {1: fixture("pregnant_unborn_baby")})
    [slot] = bd.read_backup(sb.list_backups(save_folder)[0]).slots
    assert slot.hours_played == 0
    assert any(line.startswith("  Real hours played: 0 ") for line in bd.slot_lines(slot))


def test_real_hours_played_are_left_out_when_the_start_is_unknown(save_folder, monkeypatch):
    make_backup(save_folder, "2026-11-01 10-00-00", {1: fixture("generation6_left_home")})
    monkeypatch.setattr(vs.GameStats, "village_started", property(lambda self: 0))      # no start stamp
    [slot] = bd.read_backup(sb.list_backups(save_folder)[0]).slots
    assert slot.began is None and slot.last_played is not None and slot.hours_played is None
    assert not any("Real hours played" in line for line in bd.slot_lines(slot))


def test_real_hours_played_are_left_out_when_a_time_is_unknown(save_folder):
    """Nothing is shown (never a guess) when the save cannot be read or either time is unknown."""
    make_backup(save_folder, "2026-11-01 10-00-00", {3: b"ldwg" + b"\0" * 64})
    [bad] = bd.read_backup(sb.list_backups(save_folder)[0]).slots
    assert bad.hours_played is None
    assert not any("Real hours played" in line for line in bd.slot_lines(bad))


# ------------------------------------------------------------------ Backups... on the Tools tab


def test_backups_on_the_tools_tab_opens_the_window_at_the_first_folder_and_newest_backup(tk_root, tmp_path,
                                                                                         save_folder, monkeypatch):
    """The Virtual Villagers patcher's Backups... button: vv_backup_details_window.show_backup_details(app, None)."""
    import vf1_patcher_gui as gui

    documents = tmp_path / "Documents"
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: documents)
    (save_folder / "Virtual Families1.ldw").write_bytes(fixture("generation6_left_home"))
    make_backup(save_folder, "2026-11-01 10-00-00", {1: fixture("generation6_left_home")})
    make_backup(save_folder, "2026-11-02 10-00-00", {2: fixture("pregnant_unborn_baby")})
    before = snapshot(save_folder)
    top = tk.Toplevel(tk_root)
    top.withdraw()
    try:
        app = gui.VF1PatcherGUI(top)
        assert "backups" in app.help_keys
        window = app.backups()
        window.withdraw()
        assert window.title() == "Backups"
        assert window.backups_folder.get() == str(save_folder)
        assert window.backups_list.size() == 2 and window.backups_list.curselection() == (0,)
        assert "Backup: 2 November 2026, 10:00:00 AM" in window.backups_text.get("1.0", "end")
        window.backups_close()
        assert snapshot(save_folder) == before                      # it only reads
    finally:
        for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
            tk_root.tk.call("after", "cancel", pending)
        top.destroy()


def test_backups_with_no_save_folder_says_so(tk_root, tmp_path, monkeypatch):
    import vf1_patcher_gui as gui

    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Empty Documents")
    top = tk.Toplevel(tk_root)
    top.withdraw()
    try:
        window = gui.VF1PatcherGUI(top).backups()
        window.withdraw()
        assert window.backups_list.size() == 0
        assert "No save folder of this game was found" in window.backups_text.get("1.0", "end")
        window.backups_close()
    finally:
        for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
            tk_root.tk.call("after", "cancel", pending)
        top.destroy()
