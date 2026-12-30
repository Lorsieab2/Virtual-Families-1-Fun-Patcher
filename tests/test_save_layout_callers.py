"""Every Python reader and writer of a save's data files asks the router (patcher/vf1_save_layout.py; the source scan
is in tests/test_save_layout.py): a file the player moved into "Virtual Families 1 Patcher\\Save <S>\\Data\\<Kind>"
is found there, a writer writes where route() says, the readers of both places see either, and Copy, Move, Delete,
Back Up and Restore carry both places.

Every test works on Copy Player Slot's save folder in tmp_path (tests/test_copy_slot.py), with one or more files
moved into the save's own folder by hand; nothing real is touched.
"""
import logging
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

import pytest

import vf1_copy_slot as cs
import vf1_delete_slot as ds
import vf1_genealogy as gen
import vf1_last_names as last_names
import vf1_log_tools as log_tools
import vf1_long_paths as lp
import vf1_move_slot as ms
import vf1_names
import vf1_people_pictures as pp
import vf1_revive_backfill as revive
import vf1_save as vs
import vf1_save_backup as sb
import vf1_save_layout as layout
import vf1_skin_tones as tones
from test_backup_long_places import at_depth
from test_copy_slot import NOW, Processes, kids_sidecar, save, tree_of  # noqa: F401 -- the shared save folder
from test_save_long_paths import no_long_paths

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


@pytest.mark.parametrize("deep", [False, pytest.param(True, marks=pytest.mark.skipif(
    sys.platform != "win32", reason="the \\\\?\\ form is Windows'"))], ids=["here", "deep"])
def test_a_backup_and_a_slot_restore_carry_both_places(save, tmp_path, monkeypatch, deep):
    """The backup's copy of a moved file is read where the backup keeps it (backup_contents): at its own place, or,
    when that place in the "... (in progress)" folder runs past 259 characters, in the Long Paths folder. "deep" makes
    that happen on every machine (a 153-character save folder, as on CI's longer temporary folder)."""
    if deep:
        save = at_depth(save, tmp_path, 153)            # the deepest whose own places the router still uses
        lp.long_path(save / "Backups" / NOW.strftime("%Y-%m-%d %H-%M-%S")).mkdir(parents=True)     # so " 2" is added
        no_long_paths(monkeypatch)
    moved = move_in(save, "Children", "Virtual Families1.ldw.dat")
    backup = sb.copy_save_folder(save, NOW).backup_folder
    relative = moved.relative_to(save)
    held = sb.backup_contents(backup)
    if deep:
        assert relative in sb.long_places(backup)                            # kept in the Long Paths folder
    data = lp.long_path(held[relative]).read_bytes()
    paused = lp.long_path(held[Path("Virtual Families1.ldw")]).read_bytes()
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


# ------------------------------------------------------------------ the second review (FP laptop 2): A to E


def test_people_pictures_read_the_moved_skin_tones(save):
    save_file = save / "Virtual Families1.ldw"
    put(older(save, "Skin Tones", "Virtual Families1.ldw.dat"), b"tones")
    moved = move_in(save, "Skin Tones", "Virtual Families1.ldw.dat")
    seen = []
    original = Path.read_bytes

    def spy(path):
        seen.append(Path(path))
        return original(path)
    try:
        Path.read_bytes = spy
        pp.skin_file(save, save_file)
    finally:
        Path.read_bytes = original
    assert moved in seen


def test_a_link_at_the_saves_own_kind_folder_is_never_used(save, tmp_path):
    """A: Save 1\\Data\\Children a junction to the shared Children folder: one file, read and re-keyed at the older
    place only, and Copy's list names it once."""
    import subprocess
    link = own(save, "Children", "x").parent
    link.parent.mkdir(parents=True, exist_ok=True)
    made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(save / layout.DATA / "Children")],
                          capture_output=True, text=True)
    if made.returncode != 0:
        pytest.skip(f"mklink /J is not available here: {made.stdout}{made.stderr}".strip())
    try:
        name = "Virtual Families1.ldw.dat"
        assert layout.places(save, "Children", name) == [older(save, "Children", name)]
        assert gen.children_sidecar_path(save, 1) == older(save, "Children", name)
        before = (save / "Virtual Families1.ldw").read_bytes()
        after = before[:-1] + bytes([before[-1] ^ 1])
        found = [path for path, _old, _new in gen.children_rekeys(save, 1, [(before, after)])]
        assert found.count(older(save, "Children", name)) == 1 and not [p for p in found if p.is_relative_to(link)]
    finally:
        os.rmdir(link)


def test_a_rewrite_never_flips_the_routers_choice(save):
    """B: both places hold the Children file and the older one is newer (routed): only it is re-keyed, so after the
    rewrite the router still reads it."""
    name = "Virtual Families21.ldw.dat"
    stale = put(own(save, "Children", name), older(save, "Children", name).read_bytes())
    os.utime(stale, (1, 1))
    assert gen.children_sidecar_path(save, 21) == older(save, "Children", name)
    before = (save / "Virtual Families21.ldw").read_bytes()
    after = before[:-1] + bytes([before[-1] ^ 1])
    found = [path for path, _old, _new in gen.children_rekeys(save, 1, [(before, after)])]
    assert older(save, "Children", name) in found and stale not in found


def test_a_one_slot_restore_of_a_backup_from_before_the_move(save):
    """C: a backup made before the Names file moved restores Save 1 alone: the older layout's Names file is slot 1's."""
    assert sb.file_slot(Path(layout.DATA, "Names", "Virtual Families1.ldw.txt")) == 1
    assert sb.file_slot(Path(layout.DATA, "Item Slots", "Virtual Families21.ldw.earlier-2.dat")) == 1
    entry = vf1_names.Book(save).store(1, "Smithington-Fortescue-Long", vf1_names.FAMILY_ROOM)[1]
    vf1_names.write(vf1_names.names_path(save, 1), [entry])
    backup = sb.copy_save_folder(save, NOW).backup_folder
    moved = move_in(save, "Names", "Virtual Families1.ldw.txt")
    sb.restore_backup(save, backup, slot=1, processes=Processes(), now=LATER)
    assert vf1_names.names_path(save, 1) == older(save, "Names", "Virtual Families1.ldw.txt")
    assert not moved.exists()


def test_a_move_keeps_an_empty_kind_folder(save):
    """D: an empty Save 1\\Data\\Revive says Save 1's Revive file starts there; after Move 1 -> 4 Save 4's does."""
    own(save, "Revive", "x", 1).parent.mkdir(parents=True)
    plan = ms.plan_move(save, 1, 4)
    ms.move_slot(save, 1, 4, processes=Processes(), now=NOW, expected=plan.signature())
    assert own(save, "Revive", "x", 4).parent.is_dir()
    assert revive.sidecar_path(save, 4) == own(save, "Revive", "Virtual Families4.ldw.dat", 4)


def test_a_copy_keeps_an_empty_kind_folder(save):
    own(save, "Revive", "x", 1).parent.mkdir(parents=True)
    cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    assert own(save, "Revive", "x", 4).parent.is_dir() and own(save, "Revive", "x", 1).parent.is_dir()


def test_a_move_renumbers_only_the_slots_own_files(save):
    """E: a stray file in Save 1\\Data\\Children (another save's number) goes along under its own name."""
    put(own(save, "Children", "Virtual Families3.ldw.dat"), b"stray")
    plan = ms.plan_move(save, 1, 4)
    ms.move_slot(save, 1, 4, processes=Processes(), now=NOW, expected=plan.signature())
    after = tree_of(save)
    assert after.get(f"{OWN}/Save 4/Data/Children/Virtual Families3.ldw.dat") == b"stray"
    assert f"{OWN}/Save 4/Data/Children/Virtual Families6.ldw.dat" not in after


def test_a_copy_reads_the_older_place_when_it_was_written_last(save):
    name = "Virtual Families1.ldw.dat"
    newer = older(save, "Outfits", name)
    stale = put(own(save, "Outfits", name), b"VF1OUTFT" + bytes(140) + b"stale")
    os.utime(stale, (1, 1))                                                  # the older place written last
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    after = tree_of(save)
    assert after[f"{layout.DATA}/Outfits/Virtual Families4.ldw.dat"] == newer.read_bytes()
    assert f"{OWN}/Save 4/Data/Outfits/Virtual Families4.ldw.dat" not in after
    assert Path(OWN, "Save 1", "Data", "Outfits", name) in result.left_out


def test_a_move_onto_a_slot_with_a_stale_file_in_the_other_place(save):
    """Save 4's own folder holds a stale Children file: the move sets it aside, and Save 4 reads the moved one."""
    put(own(save, "Children", "Virtual Families4.ldw.dat", 4), b"stale")
    moved = older(save, "Children", "Virtual Families1.ldw.dat").read_bytes()
    plan = ms.plan_move(save, 1, 4)
    ms.move_slot(save, 1, 4, processes=Processes(), now=NOW, expected=plan.signature())
    assert gen.children_sidecar_path(save, 4).read_bytes() == moved


def test_a_restore_puts_back_the_times_of_both_places(save):
    """G: both places hold the file, the older one routed (written last). After the backup the other copy is written
    again with the same bytes (newer now, so routed); restoring the slot gives it back its time, so the router reads
    what it read when the backup was made."""
    name = "Virtual Families21.ldw.dat"
    other = put(own(save, "Children", name), b"the other copy")
    os.utime(other, (1_000_000_000, 1_000_000_000))
    assert gen.children_sidecar_path(save, 21) == older(save, "Children", name)
    backup = sb.copy_save_folder(save, NOW).backup_folder
    other.write_bytes(b"the other copy")                                     # the same bytes, written now
    assert gen.children_sidecar_path(save, 21) == other
    (save / "Virtual Families1.ldw").write_bytes(b"changed")                 # something for the restore to put back
    plan = sb.plan_restore(save, backup, slot=1)
    assert other.relative_to(save) in plan.replace                         # the same bytes, the backup's time
    sb.restore_backup(save, backup, slot=1, processes=Processes(), now=LATER)
    assert gen.children_sidecar_path(save, 21) == older(save, "Children", name)


def restored_as_backed_up(folder: Path) -> Path:
    """A backup, restored once: the save folder then holds exactly its bytes (the backup pauses the family in its own
    copy), so a plan against it counts only what changes afterwards. The Family History logs go first (a restore adds
    its note to a slot's log)."""
    for log in list((folder / OWN).rglob("Family History *.txt")):
        log.unlink()
    backup = sb.copy_save_folder(folder, NOW).backup_folder
    sb.restore_backup(folder, backup, processes=Processes(), now=LATER)
    assert sb.plan_restore(folder, backup).changes == 0
    return backup


@pytest.mark.parametrize("slot", [1, None])
def test_a_restore_with_no_other_change_still_puts_back_the_routers_choice(save, slot):
    """Codex (#314): both places hold the Names file, the older one routed (written last). After the backup the other
    copy is written again with the same bytes and nothing else changes: the restore is not "nothing to restore" (the
    plan's count is what Restore Saves asks about), it replaces that copy with the backup's (the same bytes, the
    backup's time), and the router reads what it read when the backup was made."""
    name = "Virtual Families1.ldw.txt"
    entry = vf1_names.Book(save).store(1, "Smithington-Fortescue-Long", vf1_names.FAMILY_ROOM)[1]
    vf1_names.write(vf1_names.names_path(save, 1), [entry])
    other = put(own(save, "Names", name), older(save, "Names", name).read_bytes())
    os.utime(other, (1_000_000_000, 1_000_000_000))
    assert vf1_names.names_path(save, 1) == older(save, "Names", name)
    backup = restored_as_backed_up(save)
    other.write_bytes(other.read_bytes())                                    # the same bytes, written now
    assert vf1_names.names_path(save, 1) == other
    plan = sb.plan_restore(save, backup, slot=slot)
    assert plan.changes == 1 and plan.replace == [other.relative_to(save)]
    result = sb.restore_backup(save, backup, slot=slot, processes=Processes(), now=LATER)
    assert result.before_restore is not None
    assert vf1_names.names_path(save, 1) == older(save, "Names", name)


def test_a_copy_written_again_that_keeps_the_routers_choice_is_nothing_to_restore(save):
    """The routed copy written again with the same bytes (still the one written last): the router reads what it read
    when the backup was made, so there is nothing to restore."""
    name = "Virtual Families21.ldw.dat"
    other = put(own(save, "Children", name), b"the other copy")
    os.utime(other, (1_000_000_000, 1_000_000_000))
    routed = older(save, "Children", name)
    backup = restored_as_backed_up(save)
    routed.write_bytes(routed.read_bytes())
    assert gen.children_sidecar_path(save, 21) == routed
    assert sb.plan_restore(save, backup, slot=1).changes == 0



# ------------------------------------------------------------------ a link on the way: the writer's log line
# The main PC's rule (2026-12-15): a writer that asks the router, with a link on the way to the save's own place
# (Save 3\Data\<Kind>, Save 3\Data or Save 3), writes the older place, never through the link, and logs one line
# saying so (vf1_save_layout.log_written, at each routed write: the Names file, rename_family's and Repair's file
# changes, Skin Tones, the Revive backfill, the Last Names file); none without a link. The Run Log shows the line.


def write_names(folder: Path) -> None:
    book = vf1_names.Book(folder)
    book.add(3, book.store(3, "Aaaaaaaaaaaaaaaaaaaaaaaaa", vf1_names.FAMILY_ROOM)[1])
    book.write_slot(3)


WRITERS = [
    ("Names", "Virtual Families3.ldw.txt", write_names),
    ("Children", "Virtual Families3.ldw.dat",
     lambda f: __import__("vf1_rename_family")._write_atomically(gen.children_sidecar_path(f, 3), b"data")),
    ("Item Slots", "Virtual Families3.ldw.dat",
     lambda f: log_tools._write(layout.place(f, "Item Slots", "Virtual Families3.ldw.dat"), b"data")),
    ("Skin Tones", "Virtual Families3.ldw.dat", lambda f: tones._write_atomically(tones.sidecar_path(f, 3), b"data")),
    ("Revive", "Virtual Families3.ldw.dat", lambda f: revive._replace(revive.sidecar_path(f, 3), b"data")),
    ("Last Names", "Virtual Families3.ldw.dat", lambda f: last_names.write(f, 3, last_names.Record())),
]


@pytest.fixture
def link_at(save, tmp_path):
    """link_at(kind, levels): a junction at Save 3 (levels 0), Save 3\\Data (1) or Save 3\\Data\\<kind> (2), to a
    folder outside where the kind's folder is made ("the kind was moved" behind the link); (link, outside). Each is
    removed by itself (never recursively) afterwards."""
    import subprocess
    made: list[Path] = []

    def make(kind: str, levels: int) -> tuple[Path, Path]:
        outside = tmp_path / f"Outside {kind} {levels}"
        link = save / OWN / "Save 3"
        for part in ("Data", kind)[:levels]:
            link = link / part
        link.parent.mkdir(parents=True, exist_ok=True)
        outside.mkdir(parents=True)
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True, text=True)
        if result.returncode != 0:
            pytest.skip(f"mklink /J is not available here: {result.stdout}{result.stderr}".strip())
        made.append(link)
        (outside / Path(*("Data", kind)[levels:])).mkdir(parents=True, exist_ok=True)
        return link, outside

    try:
        yield make
    finally:
        for link in reversed(made):
            if os.path.isdir(link):
                os.rmdir(link)


def link_line(folder: Path, link: Path, written: Path) -> str:
    return ("A link (a junction or a symbolic link) was found at " + str(link.relative_to(folder)) + ", so "
            + written.name + " was written in the older place, " + str(written.parent.relative_to(folder))
            + ", instead.")


def files(folder: Path) -> list[Path]:
    return [p for p in folder.rglob("*") if p.is_file()]


@pytest.mark.parametrize("levels", [2, 1, 0])
def test_a_link_at_the_saves_own_folder_data_or_kind_folder_is_logged_by_the_writer(save, link_at, levels, caplog):
    link, outside = link_at("Names", levels)
    with caplog.at_level(logging.WARNING, logger=layout.LOG.name):
        write_names(save)
    written = older(save, "Names", "Virtual Families3.ldw.txt")
    assert written.is_file() and files(outside) == []                       # never through the link
    assert caplog.messages == [link_line(save, link, written)]


@pytest.mark.parametrize("kind, name, write", WRITERS, ids=[w[0] for w in WRITERS])
def test_every_routed_writer_logs_the_older_place_it_wrote(save, link_at, kind, name, write, caplog):
    link, outside = link_at(kind, 2)
    written = older(save, kind, name)
    written.parent.mkdir(parents=True, exist_ok=True)                        # Skin Tones only writes over a file
    with caplog.at_level(logging.WARNING, logger=layout.LOG.name):
        write(save)
    assert written.is_file() and files(outside) == []
    assert caplog.messages == [link_line(save, link, written)]


@pytest.mark.parametrize("kind, name, write", WRITERS, ids=[w[0] for w in WRITERS])
def test_no_line_without_a_link(save, kind, name, write, caplog):
    with caplog.at_level(logging.WARNING, logger=layout.LOG.name):
        older(save, kind, name).parent.mkdir(parents=True, exist_ok=True)
        write(save)
        assert older(save, kind, name).is_file()
        older(save, kind, name).unlink()
        own(save, kind, "x", 3).parent.mkdir(parents=True, exist_ok=True)     # the kind moved for Save 3
        write(save)
        assert own(save, kind, name, 3).is_file()
    assert caplog.messages == []


def test_the_run_log_shows_the_line(save, link_at):
    import vf1_patcher_gui as gui

    class Text:
        def __init__(self):
            self.text = ""

        def insert(self, _where, text):
            self.text += text

        def configure(self, **_options):
            pass

        def see(self, _where):
            pass

    window = type("Window", (), {"_append_log": gui.VF1PatcherGUI._append_log})()
    window.log_text = Text()
    gui.show_router_lines(window)
    try:
        link, _outside = link_at("Names", 2)
        write_names(save)
    finally:
        gui.stop_router_lines(window)
    assert window.log_text.text == link_line(save, link, older(save, "Names", "Virtual Families3.ldw.txt")) + "\n"


class RunLog:
    """A window's Run Log as _append_log sees it (insert, configure, see)."""

    def __init__(self):
        self.text = ""

    def insert(self, _where, text):
        self.text += text

    def configure(self, **_options):
        pass

    def see(self, _where):
        pass


def run_log_window():
    import vf1_patcher_gui as gui
    window = type("Window", (), {"_append_log": gui.VF1PatcherGUI._append_log})()
    window.log_text = RunLog()
    return window


def warn_on_a_thread(text: str) -> None:
    """A router line logged off the main thread (a tool behind "Please wait"): it waits for the next Run Log line."""
    import threading
    thread = threading.Thread(target=layout.LOG.warning, args=(text,))
    thread.start()
    thread.join()


def test_a_line_left_for_an_earlier_window_is_not_shown_in_the_next():
    # the handler is never taken off by a window that is simply replaced: a line still waiting for the first window
    # (another run's, another test's) must not open the next window's Run Log
    import vf1_patcher_gui as gui
    first, second = run_log_window(), run_log_window()
    gui.show_router_lines(first)
    try:
        warn_on_a_thread("the first window's line")
        gui.show_router_lines(second)
        second._append_log("the second window's own line\n")
    finally:
        gui.stop_router_lines(second)
    assert second.log_text.text == "the second window's own line\n"
    assert first.log_text.text == ""


def test_a_closed_run_log_lets_go_of_the_router():
    # the Run Log built by _build_log_section takes the handler off when it is destroyed: a later line (a later
    # test's, or after the window closed) neither waits for it nor reaches it
    tk = pytest.importorskip("tkinter")
    import vf1_patcher_gui as gui
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    try:
        root.withdraw()
        window = type("Window", (), {"_append_log": gui.VF1PatcherGUI._append_log})()
        gui.VF1PatcherGUI._build_log_section(window, root)
        assert gui.ROUTER_LINES.window is window and gui.ROUTER_LINES in layout.LOG.handlers
        warn_on_a_thread("a line nobody showed")
        window.log_text.destroy()
        assert gui.ROUTER_LINES.window is None
        assert gui.ROUTER_LINES not in layout.LOG.handlers
        assert gui.ROUTER_LINES.take() == ""
    finally:
        gui.stop_router_lines(window)
        root.destroy()


def test_another_windows_close_leaves_the_router_alone():
    import vf1_patcher_gui as gui
    first, second = run_log_window(), run_log_window()
    gui.show_router_lines(first)
    gui.show_router_lines(second)
    try:
        gui.stop_router_lines(first)                    # the first window closes after the second was built
        assert gui.ROUTER_LINES.window is second and gui.ROUTER_LINES in layout.LOG.handlers
    finally:
        gui.stop_router_lines(second)
    assert gui.ROUTER_LINES not in layout.LOG.handlers
