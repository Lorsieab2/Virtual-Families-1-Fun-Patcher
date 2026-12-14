"""Every Python reader and writer of a save's data files asks the router (patcher/vf1_save_layout.py; the source scan
is in tests/test_save_layout.py): a file the player moved into "Virtual Families 1 Patcher\\Save <S>\\Data\\<Kind>"
is found there, a writer writes where route() says, the readers of both places see either, and Copy, Move, Delete,
Back Up and Restore carry both places.

Every test works on Copy Player Slot's save folder in tmp_path (tests/test_copy_slot.py), with one or more files
moved into the save's own folder by hand; nothing real is touched.
"""
import os
import shutil
from datetime import datetime
from pathlib import Path

import pytest

import vf1_copy_slot as cs
import vf1_delete_slot as ds
import vf1_genealogy as gen
import vf1_last_names as last_names
import vf1_log_tools as log_tools
import vf1_move_slot as ms
import vf1_names
import vf1_people_pictures as pp
import vf1_revive_backfill as revive
import vf1_save as vs
import vf1_save_backup as sb
import vf1_save_layout as layout
import vf1_skin_tones as tones
from test_copy_slot import NOW, Processes, kids_sidecar, save, tree_of  # noqa: F401 -- the shared save folder

OWN = layout.SAVES
LATER = datetime(2026, 11, 2, 9, 0, 0)


def own(folder: Path, kind: str, name: str, slot: int = 1) -> Path:
    return folder / OWN / f"Save {slot}" / "Data" / kind / name


def older(folder: Path, kind: str, name: str) -> Path:
    return folder / layout.DATA / kind / name


def move_in(folder: Path, kind: str, name: str, slot: int = 1) -> Path:
    """What "Move Files to Save Folders" will do for one file: into the save's own folder, nothing left behind."""
    target = own(folder, kind, name, slot)
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(older(folder, kind, name), target)
    return target


def put(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# ------------------------------------------------------------------ the readers of one file


@pytest.mark.parametrize("kind, name, read", [
    ("Children", "Virtual Families1.ldw.dat", lambda f: gen.children_sidecar_path(f, 1)),
    ("Names", "Virtual Families1.ldw.txt", lambda f: vf1_names.names_path(f, 1)),
    ("Last Names", "Virtual Families1.ldw.dat", lambda f: last_names.record_path(f, 1)),
    ("Skin Tones", "Virtual Families21.ldw.dat", lambda f: tones.sidecar_path(f, 21)),
    ("Revive", "Virtual Families41.ldw.dat", lambda f: revive.sidecar_path(f, 41)),
])
def test_each_reader_finds_a_file_only_in_the_saves_own_folder(save, kind, name, read):
    assert read(save) == older(save, kind, name)                        # the default: the older layout
    put(older(save, kind, name), b"x")
    moved = move_in(save, kind, name)
    assert read(save) == moved


def test_the_names_and_last_names_readers_read_the_moved_file(save):
    whole = "Smithington-Fortescue-Long"
    stored, entry = vf1_names.Book(save).store(1, whole, vf1_names.FAMILY_ROOM)
    vf1_names.write(vf1_names.names_path(save, 1), [entry])
    move_in(save, "Names", "Virtual Families1.ldw.txt")
    assert vf1_names.Book(save).full(1, stored) == whole
    rec = last_names.Record()
    rec.rule = "mother"
    last_names.write(save, 1, rec)
    move_in(save, "Last Names", "Virtual Families1.ldw.dat")
    assert last_names.read(save, 1).rule == "mother"


def test_people_pictures_read_the_moved_outfits_and_skin_tones(save):
    save_file = save / "Virtual Families1.ldw"
    move_in(save, "Outfits", "Virtual Families1.ldw.dat")
    seen = []
    original = Path.read_bytes

    def spy(path):
        seen.append(Path(path))
        return original(path)
    try:
        Path.read_bytes = spy
        pp.outfit_sidecar(save, save_file, save_file.read_bytes())
        pp.skin_file(save, save_file)
    finally:
        Path.read_bytes = original
    assert own(save, "Outfits", "Virtual Families1.ldw.dat") in seen


def test_file_owner_knows_a_moved_file_but_not_one_in_another_saves_folder():
    moved = Path(OWN, "Save 3", "Data", "Children", "Virtual Families23.ldw.dat")
    assert vs.file_owner(moved) == (3, "children sidecar (backup 1)")
    assert vs.file_owner(Path(OWN, "Save 3", "Data", "Names", "Virtual Families3.ldw.txt")) == (3, "names file")
    assert vs.file_owner(Path(OWN, "Save 2", "Data", "Children", "Virtual Families3.ldw.dat")) is None
    assert vs.file_owner(Path(layout.DATA, "Item Slots", "Virtual Families3.ldw.earlier-2.dat")) == \
        (3, "earlier item slots file (save)")


# ------------------------------------------------------------------ the writers


def test_a_writer_writes_where_route_says(save):
    path = vf1_names.names_path(save, 3)
    vf1_names.write(path, [vf1_names.Book(save).store(3, "Aaaaaaaaaaaaaaaaaaaaaaaaa", 19)[1]])
    assert older(save, "Names", "Virtual Families3.ldw.txt").is_file()       # the default: the older layout
    own(save, "Names", "x", 4).parent.mkdir(parents=True)                    # the kind moved for Save 4
    book = vf1_names.Book(save)
    book.add(4, book.store(4, "Bbbbbbbbbbbbbbbbbbbbbbbbb", 19)[1])
    book.write_slot(4)
    assert own(save, "Names", "Virtual Families4.ldw.txt", 4).is_file()
    assert not older(save, "Names", "Virtual Families4.ldw.txt").exists()
    rec = last_names.Record()
    own(save, "Last Names", "x", 5).parent.mkdir(parents=True)
    written = last_names.write(save, 5, rec)
    assert written == own(save, "Last Names", "Virtual Families5.ldw.dat", 5) and written.is_file()
    assert not list(save.rglob("*.tmp"))


# ------------------------------------------------------------------ the readers of both places


def test_slot_files_and_the_rekeys_see_both_places(save):
    move_in(save, "Children", "Virtual Families21.ldw.dat")
    moved = Path(OWN, "Save 1", "Data", "Children", "Virtual Families21.ldw.dat")
    files = cs.slot_files(save, 1)
    assert moved in files and Path(layout.DATA, "Children", "Virtual Families1.ldw.dat") in files
    assert files.count(moved) == 1                                           # once, not also as a Save 1 file
    before = (save / "Virtual Families21.ldw").read_bytes()
    after = before[:-1] + bytes([before[-1] ^ 1])
    found = [path for path, _old, _new in gen.children_rekeys(save, 1, [(before, after)])]
    assert save / moved in found


def test_the_checks_read_a_moved_sidecar_and_its_set_aside_files(save):
    move_in(save, "Children", "Virtual Families1.ldw.dat")
    move_in(save, "Children", "Virtual Families1.ldw.unreadable-1.dat")
    report = log_tools.Report()
    saves = {n: (save / f"Virtual Families{n}.ldw").read_bytes() for n in (1, 21, 41)}
    log_tools._check_sidecars(report, save, 1, saves)
    lines = "\n".join(f"{file} {text}" for file, _verdict, text in report.lines)
    assert "Save 1\\Data\\Children\\Virtual Families1.ldw.dat" in lines
    assert "Virtual Families1.ldw.unreadable-1.dat" in lines


# ------------------------------------------------------------------ Copy, Move, Delete, Back Up, Restore


def test_a_copy_carries_a_moved_file_under_the_targets_numbers(save):
    move_in(save, "Children", "Virtual Families1.ldw.dat")
    move_in(save, "Outfits", "Virtual Families1.ldw.dat")
    cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    after = tree_of(save)
    kids = f"{OWN}/Save 4/Data/Children/Virtual Families4.ldw.dat"
    side = gen.read_children_sidecar(after[kids])
    assert side.save_hash == gen.fnv1a64(after["Virtual Families4.ldw"])     # matched to the copy
    assert f"{OWN}/Save 4/Data/Outfits/Virtual Families4.ldw.dat" in after
    assert not any(k.startswith(f"{OWN}/Save 4/") and "Families1.ldw" in k for k in after)   # never the source's names
    assert f"{layout.DATA}/Children/Virtual Families24.ldw.dat" in after      # the one left in the older layout
    assert gen.children_sidecar_path(save, 4) == save / kids


def test_a_copy_reads_only_the_routed_one_of_two_places(save):
    stale = older(save, "Outfits", "Virtual Families1.ldw.dat")
    shutil.copy2(stale, put(own(save, "Outfits", "Virtual Families1.ldw.dat"), b""))
    own(save, "Outfits", "Virtual Families1.ldw.dat").write_bytes(b"VF1OUTFT" + bytes(140) + b"new")
    os.utime(stale, (1, 1))                                                  # written first: the new place wins
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    after = tree_of(save)
    assert after[f"{OWN}/Save 4/Data/Outfits/Virtual Families4.ldw.dat"].endswith(b"new")
    assert f"{layout.DATA}/Outfits/Virtual Families4.ldw.dat" not in after
    assert Path(layout.DATA, "Outfits", "Virtual Families1.ldw.dat") in result.left_out


def test_a_move_renumbers_a_moved_file_into_the_targets_own_folder(save):
    move_in(save, "Children", "Virtual Families21.ldw.dat")
    plan = ms.plan_move(save, 1, 4)
    ms.move_slot(save, 1, 4, processes=Processes(), now=NOW, expected=plan.signature())
    after = tree_of(save)
    assert f"{OWN}/Save 4/Data/Children/Virtual Families24.ldw.dat" in after
    assert f"{layout.DATA}/Children/Virtual Families4.ldw.dat" in after
    assert not any("Families21.ldw" in k or "Families1.ldw" in k for k in after)


def test_a_delete_takes_both_places(save):
    stale = put(own(save, "Children", "Virtual Families1.ldw.dat"), b"stale")
    plan = ds.plan_delete(save, 1)
    files = {p for g in plan.groups for p in g.files}
    assert stale in files and older(save, "Children", "Virtual Families1.ldw.dat") in files


def test_a_backup_and_a_slot_restore_carry_both_places(save):
    moved = move_in(save, "Children", "Virtual Families1.ldw.dat")
    backup = sb.copy_save_folder(save, NOW).backup_folder
    relative = moved.relative_to(save)
    data = (backup / relative).read_bytes()
    paused = (backup / "Virtual Families1.ldw").read_bytes()
    assert gen.sidecar_key(data) == (gen.fnv1a64(paused), len(paused))      # re-matched to the backup's paused save
    assert sb.file_slot(relative) == 1
    # after the backup, an older patch wrote the file in the older layout again; the restore puts the slot back as it
    # was: the moved file, and no copy in the older layout the router would pick instead
    moved.unlink()
    put(older(save, "Children", "Virtual Families1.ldw.dat"), b"written later")
    plan = sb.plan_restore(save, backup, slot=1)
    assert relative in plan.add and Path(layout.DATA, "Children", "Virtual Families1.ldw.dat") in plan.remove
    sb.restore_backup(save, backup, slot=1, processes=Processes(), now=LATER)
    assert gen.children_sidecar_path(save, 1) == moved and moved.read_bytes() == data
