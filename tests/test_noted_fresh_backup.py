"""A fresh file vf1last.dll noted but could not make is kept in a backup (Codex on #331, "Preserve noted-only
fresh-file state in backups"): Back Up Saves keeps each slot's lines of vf1last.new-family.txt, a restore puts them
back, so the restored family never reads the earlier family's file. The note is written whole or not at all.

Every test works on the shared save folder fixture of Copy Player Slot (test_copy_slot) and the note of
test_new_family_note_slots: Save 2's Last Names fresh file is noted, never made.
"""
from pathlib import Path

import pytest

import vf1_last_names as ln
import vf1_save_backup as sb
import vf1_save_layout as layout
from test_copy_slot import save  # noqa: F401 -- the shared save folder fixture
from test_new_family_note_slots import OTHER, backed_up, last_fresh, note, noted_lines, restore  # noqa: F401

OLD = b"VF1 LAST NAMES v1\nused\tOldFamily\n"


def earlier_file(folder: Path) -> Path:
    """Save 2's own Last Names file: the earlier family's, which the noted fresh file keeps unread."""
    path = layout.place(folder, ln.FOLDER, "Virtual Families2.ldw.dat")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@pytest.mark.parametrize("slot", [2, None], ids=["the slot", "the whole folder"])
def test_a_noted_only_fresh_file_survives_backup_and_restore(save, note, slot):
    old = earlier_file(save)
    old.write_bytes(OLD)
    assert not last_fresh(save, 2).exists()
    assert ln.read(save, 2).used == [], "the noted fresh file keeps the earlier family's names unread"
    backed_up(save)
    # Since then the note lost Save 2's line (another restore took it away) and the file changed.
    note.write_bytes(b"".join(line + b"\r\n" for line in note.read_bytes().splitlines()
                              if str(last_fresh(save, 2)).encode() not in line))
    old.write_bytes(OLD + b"used\tLater\n")
    restore(save, slot)
    lines = noted_lines(note)
    assert str(last_fresh(save, 2)) in lines, "the backup's noted-only line is back"
    assert ln.record_path(save, 2) == last_fresh(save, 2)
    assert ln.read(save, 2).used == []
    assert old.read_bytes() == OLD, "the earlier family's file is restored, never deleted"
    assert str(OTHER) in lines


def test_the_backup_keeps_the_note_lines_out_of_its_files(save, note):
    """The lines are kept beside the backup's files, never restored into the save folder as a file."""
    result = backed_up(save)
    assert sb.NOTED_FRESH not in {p.name for p in sb.backup_contents(result.backup_folder)}
    assert (result.backup_folder / sb.NOTED_FRESH).is_file()


def test_a_failed_note_write_leaves_the_old_note_whole(save, note, monkeypatch):
    """The note is written to a temporary file beside it, then put in its place: a failure between the two leaves the
    old note as it was and no temporary file behind."""
    before = note.read_bytes()

    def broken(_a, _b):
        raise OSError("replace failed")
    monkeypatch.setattr(ln.os, "replace", broken)
    with pytest.raises(OSError):
        ln.retarget_note(save, 2)
    assert note.read_bytes() == before
    assert sorted(p.name for p in note.parent.iterdir()) == [ln.NOTE]


def drop_line(note: Path, path: Path) -> None:
    note.write_bytes(b"".join(line + b"\r\n" for line in note.read_bytes().splitlines()
                              if str(path).encode() not in line))


def test_a_note_only_difference_is_restored(save, note):
    """Codex on #331 ("Include note-only differences in restore planning"): Save 2's files match the backup, only the
    note lost its line. The restore is not "nothing to restore": it puts the line back."""
    earlier_file(save).write_bytes(OLD)
    backed_up(save)
    drop_line(note, last_fresh(save, 2))
    assert ln.read(save, 2).used == ["OldFamily"]
    plan = sb.plan_restore(save, sorted((save / "Backups").iterdir())[0], 2)
    assert plan.changes == 1 and plan.note_slots == [2] and not (plan.replace or plan.add or plan.remove)
    restore(save, 2)
    assert str(last_fresh(save, 2)) in noted_lines(note)
    assert ln.read(save, 2).used == []
    assert earlier_file(save).read_bytes() == OLD


def test_a_note_only_difference_names_the_file_whose_line_differs(save, note):
    """The confirmation names the right file: the Last Names file's line, the Number Names file's, or both."""
    import vf1_number_names as nn
    from vf1_patcher_gui import restore_note_line
    numbers = ln._fresh_name(nn.base_path(save, 2), 1)
    note.write_bytes(note.read_bytes() + str(numbers).encode() + b"\r\n")
    earlier_file(save).write_bytes(OLD)
    backed_up(save)
    backup = sorted((save / "Backups").iterdir())[0]
    full = note.read_bytes()
    for dropped, kinds, words in (([numbers], [1], "which Number Names file Save 2's family uses"),
                                  ([last_fresh(save, 2)], [0], "which Last Names file Save 2's family uses"),
                                  ([numbers, last_fresh(save, 2)], [0, 1],
                                   "which Last Names and Number Names files Save 2's family uses")):
        note.write_bytes(full)
        for path in dropped:
            drop_line(note, path)
        plan = sb.plan_restore(save, backup, 2)
        assert plan.note_slots == [2] and plan.note_kinds == {2: kinds}, dropped
        assert words in restore_note_line(2, plan.note_kinds[2])


def test_a_whole_folder_restore_syncs_a_slot_whose_files_match(save, note):
    """Only Save 1's files changed; Save 2's note line, lost since the backup, comes back too."""
    earlier_file(save).write_bytes(OLD)
    backed_up(save)
    drop_line(note, last_fresh(save, 2))
    last_fresh(save, 1).write_bytes(b"VF1 LAST NAMES v1\nused\tChanged\n")
    restore(save, None)
    assert str(last_fresh(save, 2)) in noted_lines(note)
    assert ln.read(save, 2).used == []
    assert ln.read(save, 1).used == ["Smith"]


def test_a_restore_with_nothing_different_changes_nothing(save, note):
    """Save 2's files and note lines match the backup (a whole-folder restore of this fixture always has files to
    change: the backup's family saves are Paused)."""
    earlier_file(save).write_bytes(OLD)
    backed_up(save)
    before = note.read_bytes()
    backup = sorted((save / "Backups").iterdir())[0]
    plan = sb.plan_restore(save, backup, 2)
    assert plan.changes == 0 and plan.note_slots == []
    result = restore(save, 2)
    assert result.before_restore is None and note.read_bytes() == before
    assert len(list((save / "Backups").iterdir())) == 1

def test_the_note_is_read_in_the_windows_ansi_code_page(tmp_path, monkeypatch):
    """Codex on #331 ("Decode note paths using the Windows ANSI code page"): vf1last.dll writes the note's paths in
    the ANSI code page (CP_ACP). On a Cyrillic system (code page 1251) a save folder named in Cyrillic is noted in
    1251 bytes, and the noted fresh file must still be found."""
    monkeypatch.setattr(ln, "NOTE_CODEC", "cp1251", raising=False)
    folder = tmp_path / "Сохранения" / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    dll = tmp_path / "Game"
    dll.mkdir()
    fresh = ln._fresh_name(ln.fresh_base(folder, 2), 1)
    (dll / ln.NOTE).write_bytes(str(fresh).encode("cp1251") + b"\r\n")
    ln.remember_dll_folders([dll])
    try:
        assert ln.noted_numbers(folder, [2]) == {(2, 0): 1}
        assert ln.record_path(folder, 2) == fresh
        ln.sync_note(folder, [2], {(2, 0): 1})
        assert (dll / ln.NOTE).read_bytes() == str(fresh).encode("cp1251") + b"\r\n", "written back as it was read"
        ln.retarget_note(folder, 3, 2)
        assert (dll / ln.NOTE).read_bytes().decode("cp1251").splitlines() == [str(fresh), str(ln._fresh_name(
            ln.fresh_base(folder, 3), 1))]
    finally:
        ln.remember_dll_folders([])

def lock_note(monkeypatch, when=lambda: True):
    """The note beside the DLL is there but cannot be read (another program holds it: a sharing violation) while
    ``when()`` is true."""
    real = Path.read_bytes

    def read_bytes(self):
        if self.name == ln.NOTE and when():
            raise PermissionError(13, "The process cannot access the file because it is being used by another "
                                      "process", str(self))
        return real(self)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)


def test_a_restore_fails_and_puts_everything_back_when_the_note_cannot_be_read(save, note, monkeypatch):
    """Codex on #331 ("Fail the restore when an existing note cannot be read"): the note is locked once the safety
    backup is made. The restore fails, says so, and every file and the note are as they were."""
    backed_up(save)
    last_fresh(save, 1).write_bytes(b"VF1 LAST NAMES v1\nused\tChanged\n")
    before = note.read_bytes()
    backups = save / "Backups"
    lock_note(monkeypatch, lambda: any("(before restore)" in p.name and not p.name.endswith(sb.IN_PROGRESS)
                                       for p in backups.iterdir()))
    with pytest.raises(sb.BackupError) as failed:
        restore(save, 1)
    assert "put back" in str(failed.value) and ln.NOTE in str(failed.value)
    monkeypatch.undo()
    assert last_fresh(save, 1).read_bytes() == b"VF1 LAST NAMES v1\nused\tChanged\n"
    assert note.read_bytes() == before


def test_planning_a_restore_refuses_when_the_note_cannot_be_read(save, note, monkeypatch):
    earlier_file(save).write_bytes(OLD)
    backed_up(save)
    backup = sorted((save / "Backups").iterdir())[0]
    before = note.read_bytes()
    lock_note(monkeypatch)
    with pytest.raises(sb.RestoreRefused) as refused:
        sb.plan_restore(save, backup, 2)
    assert ln.NOTE in str(refused.value) and "try again" in str(refused.value)
    monkeypatch.undo()
    assert note.read_bytes() == before and len(list((save / "Backups").iterdir())) == 1


def test_a_backup_fails_when_the_note_cannot_be_read(save, note, monkeypatch):
    lock_note(monkeypatch)
    with pytest.raises(sb.BackupError) as failed:
        backed_up(save)
    assert ln.NOTE in str(failed.value) and "NOT a usable backup" in str(failed.value)
    monkeypatch.undo()
    assert sb.list_backups(save) == []


def test_a_slot_tool_fails_when_the_note_cannot_be_read(save, note, monkeypatch):
    lock_note(monkeypatch)
    with pytest.raises(OSError):
        ln.retarget_note(save, 2, 1)

def test_a_locked_note_stops_every_family_file_lookup(save, note, monkeypatch):
    """Codex on #331 ("Refuse family-file lookups when the note is unreadable"): Save 2's Last Names fresh file and
    Save 1's Number Names fresh file 2 are noted, never made. While the note cannot be read, nothing falls back to the
    earlier family's file: reading and writing stop, and that file stays byte for byte."""
    import vf1_number_names as nn
    old = earlier_file(save)
    old.write_bytes(OLD)
    numbers = nn.base_path(save, 1)
    numbers.parent.mkdir(parents=True, exist_ok=True)
    numbers.write_bytes(b"VF1 NUMBER NAMES v1\nauto\toff\n")
    lock_note(monkeypatch)
    for lookup in (lambda: ln.record_path(save, 2), lambda: ln.read(save, 2), lambda: ln.waiting_line(save, 2),
                   lambda: ln.write(save, 2, ln.Record("father")), lambda: nn.setting_path(save, 1),
                   lambda: nn.read_auto(save, 1), lambda: nn.waiting_line(save, 1)):
        with pytest.raises(ln.NoteUnreadable):
            lookup()
    monkeypatch.undo()
    assert old.read_bytes() == OLD and numbers.read_bytes() == b"VF1 NUMBER NAMES v1\nauto\toff\n"