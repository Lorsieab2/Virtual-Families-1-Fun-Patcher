"""vf1last.dll's note of the fresh file each family uses (vf1last.new-family.txt beside the DLL) follows the slot
tools (Codex on #331, "Clear persistent fresh-file marks when replacing a slot"): Copy, Move and Delete Player Slot
drop the target's (or the deleted slot's) lines, and a copy or a move carries the source's lines to the target with
its fresh files, so an incoming family's own file is never taken for an earlier family's and set aside.

Every test works on the shared save folder fixture of Copy Player Slot, with a fake process list.
"""
from pathlib import Path

import pytest

import vf1_copy_slot as cs
import vf1_delete_slot as ds
import vf1_last_names as ln
import vf1_move_slot as ms
import vf1_number_names as nn
import vf1_save_layout as layout
import vf1_text
from test_copy_slot import NOW, Processes, save  # noqa: F401 -- the shared save folder fixture
from test_delete_slot import Bin


def last_fresh(folder: Path, slot: int, k: int = 1) -> Path:
    base = layout.older_place(folder, ln.FOLDER, f"Virtual Families{slot}.ldw.dat")
    return ln._fresh_name(base, k)


def numbers_fresh(folder: Path, slot: int, k: int = 1) -> Path:
    base = (folder / "Virtual Families 1 Patcher" / f"Save {slot}" / "Data" / "Number Names"
            / f"Virtual Families 1 Number Names - Save {slot}.dat")
    return ln._fresh_name(base, k)


OTHER = Path(r"D:\Elsewhere\LDW\Virtual Families\Virtual Families 1 Patcher Data\Last Names"
             r"\Virtual Families2.ldw.new-family.dat")


@pytest.fixture
def note(save, tmp_path):
    """The note with Save 1's Last Names fresh file (there) and Number Names fresh file 2 (not made), Save 2's Last
    Names fresh file (noted only) and another save folder's line."""
    dll = tmp_path / "Game" / "Virtual Families 1 Patcher Files"
    dll.mkdir(parents=True)
    one = last_fresh(save, 1)
    one.parent.mkdir(parents=True, exist_ok=True)
    one.write_bytes(b"VF1 LAST NAMES v1\nused\tSmith\n")
    lines = [one, numbers_fresh(save, 1, 2), last_fresh(save, 2), OTHER]
    (dll / ln.NOTE).write_bytes(b"".join(vf1_text.encode(str(p)) + b"\r\n" for p in lines))
    ln.remember_dll_folders([dll])
    yield dll / ln.NOTE
    ln.remember_dll_folders([])


def noted_lines(path: Path) -> list[str]:
    return [line for line in vf1_text.decode(path.read_bytes()).splitlines() if line]


def test_replacing_a_slot_drops_its_line_and_carries_the_sources(save, note):
    cs.copy_slot(save, 1, 2, "Smith Two", processes=Processes(), now=NOW, replace=True)
    lines = noted_lines(note)
    assert str(last_fresh(save, 2)) in lines and last_fresh(save, 2).read_bytes() == last_fresh(save, 1).read_bytes()
    assert str(numbers_fresh(save, 2, 2)) in lines, "the source's noted fresh file, never made, follows too"
    assert str(last_fresh(save, 1)) in lines and str(numbers_fresh(save, 1, 2)) in lines, "a copy keeps the source's"
    assert str(OTHER) in lines and len(lines) == 5
    assert ln.record_path(save, 2) == last_fresh(save, 2) and nn.setting_path(save, 2) == numbers_fresh(save, 2, 2)


def test_copying_into_an_empty_slot_carries_the_sources_lines(save, note):
    cs.copy_slot(save, 1, 3, "Smith Three", processes=Processes(), now=NOW)
    lines = noted_lines(note)
    assert str(last_fresh(save, 3)) in lines and str(numbers_fresh(save, 3, 2)) in lines
    assert str(last_fresh(save, 2)) in lines, "another slot's line stays"


def test_moving_a_slot_carries_its_lines_and_drops_the_targets(save, note):
    ms.move_slot(save, 1, 2, processes=Processes(), now=NOW)
    lines = noted_lines(note)
    assert sorted(lines) == sorted([str(last_fresh(save, 2)), str(numbers_fresh(save, 2, 2)), str(OTHER)])
    assert last_fresh(save, 2).read_bytes() == b"VF1 LAST NAMES v1\nused\tSmith\n"


def test_deleting_a_slot_drops_its_lines(save, note):
    plan = ds.plan_delete(save, 1)
    ds.delete_slot(save, 1, processes=Processes(), now=NOW, expected=plan.signature(), recycle=Bin(save))
    assert noted_lines(note) == [str(last_fresh(save, 2)), str(OTHER)]


def test_a_failed_copy_puts_the_note_back(save, note, monkeypatch):
    before = note.read_bytes()
    whole = cs.save_format.parse_save
    def broken(data):                                   # the read-back, after the note was changed, fails
        if note.read_bytes() == before:                 # the plan's own look at the names in use
            return whole(data)
        raise cs.save_format.SaveFormatError("read back failed")
    monkeypatch.setattr(cs.save_format, "parse_save", broken)
    with pytest.raises(cs.CopyError):
        cs.copy_slot(save, 1, 2, "Smith Two", processes=Processes(), now=NOW, replace=True)
    assert note.read_bytes() == before


def restore(save, slot, minutes=5):
    import vf1_save_backup as sb
    from datetime import timedelta
    backups = sorted((save / "Backups").iterdir())
    return sb.restore_backup(save, backups[0], slot, Processes(), NOW + timedelta(minutes=minutes))


def backed_up(save, minutes=1):
    import vf1_save_backup as sb
    from datetime import timedelta
    return sb.copy_save_folder(save, NOW + timedelta(minutes=minutes))


@pytest.mark.parametrize("slot", [1, None], ids=["the slot", "the whole folder"])
def test_a_restore_that_brings_a_fresh_file_back_notes_it(save, note, slot):
    """Codex on #331 ("Synchronize fresh-file marks when restoring a backup"): the backup holds Save 1's fresh file;
    since then a later family's fresh file (Number Names 2, never made) was noted. After the restore the note names
    the fresh files the restore brought back, so the restored family's file is the one read."""
    backed_up(save)
    later = last_fresh(save, 1, 2)                     # a later family's, noted, never made
    note.write_bytes(note.read_bytes().replace(vf1_text.encode(str(last_fresh(save, 1))), vf1_text.encode(str(later))))
    last_fresh(save, 1).unlink()                       # the later family's tools moved it aside
    restore(save, slot)
    lines = noted_lines(note)
    assert str(last_fresh(save, 1)) in lines and str(later) not in lines
    assert ln.record_path(save, 1) == last_fresh(save, 1)
    assert ln.read(save, 1).used == ["Smith"]
    assert str(last_fresh(save, 2)) in lines and str(OTHER) in lines, "another slot's lines stay"


def test_a_restore_from_before_any_fresh_file_drops_the_slots_lines(save, note):
    """The backup is from before the new family's fresh files: the restored family's own file is the one read, so the
    slot's lines go (a line left would hide it behind a fresh file of a family that is gone). Before them the note
    named none of Save 1's (a backup keeps the noted lines: test_noted_fresh_backup)."""
    noted = note.read_bytes()
    last_fresh(save, 1).unlink()
    note.write_bytes(b"".join(line + b"\r\n" for line in noted.splitlines()
                              if not any(vf1_text.encode(str(p)) == line
                                         for p in (last_fresh(save, 1), numbers_fresh(save, 1, 2)))))
    backed_up(save)
    note.write_bytes(noted)
    last_fresh(save, 1).write_bytes(b"VF1 LAST NAMES v1\nused\tNewer\n")
    restore(save, 1)
    lines = noted_lines(note)
    assert not last_fresh(save, 1).exists()
    assert str(last_fresh(save, 1)) not in lines and str(numbers_fresh(save, 1, 2)) not in lines
    assert ln.record_path(save, 1) == layout.place(save, ln.FOLDER, "Virtual Families1.ldw.dat")
    assert str(last_fresh(save, 2)) in lines and str(OTHER) in lines


def test_the_note_is_read_as_the_dll_writes_it():
    """The DLL writes its paths in Windows' ANSI code page (CP_ACP); the patcher reads and writes the note in the same
    code page (Codex on #331, "Decode note paths using the Windows ANSI code page"), never as the game's name text."""
    src = (Path(ln.__file__)).read_text(encoding="utf-8")
    assert ln.NOTE_CODEC == "mbcs" and "_note_decode(raw)" in src and "vf1_text.decode(raw)" not in src
