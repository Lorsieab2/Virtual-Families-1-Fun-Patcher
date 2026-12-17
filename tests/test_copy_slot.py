"""Copy Player Slot (patcher/vf1_copy_slot.py).

Every test works on a save folder built in tmp_path from the real-save fixtures (tests/fixtures/vf1_saves), or on a
copy of the owner's saved copies (only read), with a fake process list; no real save, game or process is touched.
"""
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

import pytest

import vf1_save_layout as layout
import vf1_copy_slot as cs
import vf1_family_history as fh
import vf1_genealogy as gen
import vf1_rename_family as rf
import vf1_save as vs
import vf1_save_backup as sb
from conftest import SAVECOPIES
from test_game_speed import NORMAL_SAVE, PAUSED_SAVE, fixture
from test_rename_family import options_bytes

NOW = datetime(2026, 10, 31, 14, 5, 9)
DATA = layout.DATA


class Processes:
    def __init__(self, *answers):
        self.answers = list(answers) or [[]]
        self.calls = 0

    def find(self, exe_name):
        self.calls += 1
        return self.answers[min(self.calls - 1, len(self.answers) - 1)]


def named(data: bytes, name: str) -> bytes:
    at = rf._save_name_offset(data)
    return rf._with_name(data, at, rf.FAMILY_NAME_FIELD, name)


def with_flags(options: bytes, used: list[int]) -> bytes:
    out = bytearray(options)
    for slot in cs.SLOTS:
        out[cs._used_offset(options, slot)] = 1 if slot in used else 0
    return bytes(out)


def kids_sidecar(save: bytes) -> bytes:
    child = gen.ExtraChild(9, 1, "gone", 3, 4, 20, "Zed")
    return gen.make_children_sidecar(save, 2, 0, 0, [child])


def outfits_file() -> bytes:
    return b"VF1OUTFT" + bytes(140)


@pytest.fixture
def save(tmp_path):
    folder = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    folder.mkdir(parents=True)
    smith = named(fixture(NORMAL_SAVE), "Smith")
    smith21 = named(fixture(NORMAL_SAVE), "Smith")
    older = named(fixture(PAUSED_SAVE), "Older")
    jones = named(fixture(PAUSED_SAVE), "Jones")
    (folder / "Virtual Families1.ldw").write_bytes(smith)
    (folder / "Virtual Families21.ldw").write_bytes(smith21)
    (folder / "Virtual Families41.ldw").write_bytes(older)
    (folder / "Virtual Families2.ldw").write_bytes(jones)
    (folder / "Virtual Families0.ldw").write_bytes(with_flags(options_bytes(["Smith", "Jones", "", "", ""]), [1, 2]))
    (folder / "ldwLog.txt").write_text("engine log\n")
    children = folder / DATA / "Children"
    children.mkdir(parents=True)
    (children / "Virtual Families1.ldw.dat").write_bytes(kids_sidecar(smith))
    (children / "Virtual Families21.ldw.dat").write_bytes(kids_sidecar(smith21))
    (children / "Virtual Families1.ldw.unreadable-1.dat").write_bytes(b"damaged")
    (children / "Virtual Families2.ldw.dat").write_bytes(kids_sidecar(jones))
    outfits = folder / DATA / "Outfits"
    outfits.mkdir()
    (outfits / "Virtual Families1.ldw.dat").write_bytes(outfits_file())
    (outfits / "Virtual Families2.ldw.dat").write_bytes(outfits_file() + b"2")
    (folder / DATA / "Slot 1.ini").write_text("[Village]\nMaid=1\n")
    (folder / DATA / "Slot 2.ini").write_text("[Village]\nMaid=0\n")
    root = folder / rf.LOGS_ROOT / "Save 1"
    logs = root / "Logs" / "Family History"
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_bytes(b"Family: Smith (Save 1)\r\n[2026-10-01 10:00:00] Birth 1\r\n  Child: Ann\r\n\r\n")
    (logs / "Family History 2.txt").write_bytes(b"Family: Smith (Save 1)\r\n[2026-10-02 10:00:00] Birth 2\r\n  Child: Bob\r\n\r\n")
    trees = root / "Data" / "Family Tree"
    trees.mkdir(parents=True)
    tree = {"format": "Virtual Families 1 Patcher family tree", "game": 1, "slot": 1, "family": "Smith",
            "members": {"list": [{"mid": 1, "slot": 4, "name": "Ann"}]}}
    (trees / "Virtual Families 1 Family Tree - Save 1.tree").write_text(json.dumps(tree, indent=1), encoding="utf-8")
    (trees / "Virtual Families 1 Family Tree Edits - Save 1.json").write_text('{"format": 1, "title": null}')
    (root / "Family Tree").mkdir()
    (root / "Family Tree" / "Virtual Families 1 Family Tree - Save 1.html").write_text("page")
    (root / "Backups").mkdir()
    (root / "Backups" / "old.txt").write_text("kept")
    two = folder / rf.LOGS_ROOT / "Save 2" / "Logs" / "Family History"
    two.mkdir(parents=True)
    (two / "Family History 1.txt").write_bytes(b"Family: Jones (Save 2)\r\n")
    return folder


def tree_of(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER != p.relative_to(folder).parts[0]}


def is_slot(rel: str, slot: int) -> bool:
    return vs.file_owner(rel) is not None and vs.file_owner(rel)[0] == slot or f"/Save {slot}/" in rel


# ------------------------------------------------------------------ reading


def test_slots_are_read_with_their_menu_flag(save):
    slots = {s.slot: s for s in cs.read_slots(save)}
    assert slots[1].label == "Save 1: Smith" and not slots[1].empty and slots[1].problem is None
    assert slots[3].empty and slots[3].label == "Save 3: (empty)"
    options = (save / "Virtual Families0.ldw").read_bytes()
    assert cs.slot_used(options, 1) is True and cs.slot_used(options, 4) is False


def test_the_slot_file_set(save):
    files = {p.as_posix() for p in cs.slot_files(save, 1)}
    assert files == {
        "Virtual Families1.ldw", "Virtual Families21.ldw", "Virtual Families41.ldw",
        f"{DATA}/Slot 1.ini", f"{DATA}/Children/Virtual Families1.ldw.dat",
        f"{DATA}/Children/Virtual Families1.ldw.unreadable-1.dat", f"{DATA}/Children/Virtual Families21.ldw.dat",
        f"{DATA}/Outfits/Virtual Families1.ldw.dat",
        "Virtual Families 1 Patcher/Save 1/Logs/Family History/Family History 1.txt",
        "Virtual Families 1 Patcher/Save 1/Logs/Family History/Family History 2.txt",
        "Virtual Families 1 Patcher/Save 1/Data/Family Tree/Virtual Families 1 Family Tree - Save 1.tree",
        "Virtual Families 1 Patcher/Save 1/Data/Family Tree/Virtual Families 1 Family Tree Edits - Save 1.json",
        "Virtual Families 1 Patcher/Save 1/Family Tree/Virtual Families 1 Family Tree - Save 1.html",
    }


# ------------------------------------------------------------------ the copy


def test_a_full_copy_with_every_sidecar(save):
    before = tree_of(save)
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    after = tree_of(save)
    assert result.old_name == "Smith" and result.new_name == "Smith Two"
    # The save: the same bytes but the name.
    new, old = after["Virtual Families4.ldw"], before["Virtual Families1.ldw"]
    assert rf.save_name(new) == "Smith Two" and len(new) == len(old)
    assert named(new, "Smith") == old
    assert rf.save_name(after["Virtual Families24.ldw"]) == "Smith Two"
    assert after["Virtual Families44.ldw"] == before["Virtual Families41.ldw"]      # another name: copied as it is
    # The slot menu: name and in-use flag.
    menu = after["Virtual Families0.ldw"]
    assert rf.menu_name(menu, 4) == "Smith Two" and cs.slot_used(menu, 4) is True
    # Patcher data.
    assert after[f"{DATA}/Slot 4.ini"] == before[f"{DATA}/Slot 1.ini"]
    assert after[f"{DATA}/Outfits/Virtual Families4.ldw.dat"] == before[f"{DATA}/Outfits/Virtual Families1.ldw.dat"]
    assert after[f"{DATA}/Children/Virtual Families4.ldw.unreadable-1.dat"] == b"damaged"
    # Children files describe the copied saves (so vf1kids takes them as exact), and nothing else changed in them.
    for n, m in ((4, 4), (24, 24)):
        kid = gen.read_children_sidecar(after[f"{DATA}/Children/Virtual Families{n}.ldw.dat"])
        assert kid is not None
        assert kid.save_hash == gen.fnv1a64(after[f"Virtual Families{m}.ldw"]) and kid.save_size == len(new)
        src = gen.read_children_sidecar(before[f"{DATA}/Children/Virtual Families{n - 3}.ldw.dat"])
        assert (kid.generations, kid.parent_slot, kid.parent_sex, kid.children) == \
               (src.generations, src.parent_slot, src.parent_sex, src.children)
    # The family tree files, renamed for slot 4.
    trees = "Virtual Families 1 Patcher/Save 4/Data/Family Tree/"
    tree = json.loads(after[trees + "Virtual Families 1 Family Tree - Save 4.tree"])
    assert tree["slot"] == 4 and tree["family"] == "Smith Two"
    assert tree["members"]["list"][0]["slot"] == 4                                 # a villager slot: unchanged
    assert after[trees + "Virtual Families 1 Family Tree Edits - Save 4.json"] == \
        before["Virtual Families 1 Patcher/Save 1/Data/Family Tree/Virtual Families 1 Family Tree Edits - Save 1.json"]
    # The Family History, whole, with one Family Copied record at the end of the newest file.
    logs = "Virtual Families 1 Patcher/Save 4/Logs/Family History/"
    assert after[logs + "Family History 1.txt"] == before["Virtual Families 1 Patcher/Save 1/Logs/Family History/Family History 1.txt"]
    newest = after[logs + "Family History 2.txt"]
    old_newest = before["Virtual Families 1 Patcher/Save 1/Logs/Family History/Family History 2.txt"]
    assert newest.startswith(old_newest)
    assert newest[len(old_newest):] == (b"[2026-10-31 14:05:09] Family Copied 1\r\n  Copied from: Save 1\r\n"
                                        b"  Old name: Smith\r\n  New name: Smith Two\r\n\r\n")
    history = fh.read(save, 4)
    assert history.renames == [("Smith", "Smith Two")] and len(history.births) == 2
    # Not copied: the source's generated tree page and its Backups.
    assert not any("/Save 4/Family Tree/" in k or "/Save 4/Backups/" in k for k in after)
    assert "Virtual Families 1 Patcher/Save 1/Family Tree/Virtual Families 1 Family Tree - Save 1.html" in \
        {p.as_posix() for p in result.left_out}
    # Every new file is slot 4's; nothing else in the folder changed but the options file.
    for key, value in before.items():
        if key != "Virtual Families0.ldw":
            assert after[key] == value, key
    assert all(is_slot(k, 4) for k in set(after) - set(before))
    assert not list(save.rglob("*.tmp"))


DAILY = "Daily Changes/Daily Changes.dat"      # vf1logs.dll's Daily changes days (docs/FAMILY_HISTORY.md)


def test_the_daily_changes_file_goes_with_the_copy(save):
    """The Daily Changes file (the family members' days so far, and a time skip under way) is the family's, as the
    copied save is: copied byte for byte (it names no slot and no family name), so the copy goes on from the same
    day as the source."""
    kept = save / rf.LOGS_ROOT / "Save 1" / DAILY
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"VFD1" + bytes(range(200)))
    assert f"Virtual Families 1 Patcher/Save 1/{DAILY}" in {p.as_posix() for p in cs.slot_files(save, 1)}
    cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    after = tree_of(save)
    assert after[f"Virtual Families 1 Patcher/Save 4/{DAILY}"] == kept.read_bytes()
    assert after[f"Virtual Families 1 Patcher/Save 1/{DAILY}"] == kept.read_bytes()


def test_the_options_file_changes_only_the_targets_name_and_flag(save):
    before = (save / "Virtual Families0.ldw").read_bytes()
    cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    after = (save / "Virtual Families0.ldw").read_bytes()
    changed = [i for i in range(len(before)) if before[i] != after[i]]
    name_at = rf._menu_name_offset(before, 4)
    allowed = set(range(name_at, name_at + rf.OPTIONS_NAME_STRIDE)) | {cs._used_offset(before, 4)}
    assert changed and set(changed) <= allowed
    for slot in (1, 2, 3, 5):
        assert rf.menu_name(after, slot) == rf.menu_name(before, slot)
        assert cs.slot_used(after, slot) == cs.slot_used(before, slot)


def test_the_options_file_agrees_with_the_games_own_rebuild_at_start(save):
    """theGameState::Load 0x4247C0 loads each "<N>.ldw" at every start: a save that loads gives the slot its family
    name and a set in-use flag, one that does not clears the flag. The copied options file must already say what the
    game will rebuild, so the copy looks the same before and after the next start."""
    cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    options = (save / "Virtual Families0.ldw").read_bytes()
    for slot in cs.SLOTS:
        path = rf.save_path(save, slot)
        loads = path.is_file() and rf.save_name(path.read_bytes()) is not None
        assert cs.slot_used(options, slot) is loads, slot
        if loads:
            assert rf.menu_name(options, slot) == rf.save_name(path.read_bytes()), slot
    # The only per-slot fields of the 0x88-byte options block are the five names and the five flags.
    size = rf._header(options, vs.OPTIONS_SIZE)
    per_slot = {rf._menu_name_offset(options, s) + k for s in cs.SLOTS for k in range(rf.OPTIONS_NAME_STRIDE)}
    per_slot |= {cs._used_offset(options, s) for s in cs.SLOTS}
    assert per_slot == set(range(size + 0x0A, size + 0x0A + 5 * 0x15)) | set(range(size + 0x73, size + 0x78))


def test_the_backup_is_made_first(save, monkeypatch):
    seen = []
    real = sb.copy_save_folder

    def spy(folder, now=None, suffix=""):
        seen.append(((folder / "Virtual Families4.ldw").exists(), suffix))
        return real(folder, now, suffix)

    monkeypatch.setattr(cs.save_backup, "copy_save_folder", spy)
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    assert seen == [(False, "(before copy)")]
    backups = sb.list_backups(save)
    assert len(backups) == 1 and backups[0].before_copy and backups[0].label.endswith("(before copy)")
    assert result.backup.backup_folder == backups[0].path
    assert not (backups[0].path / "Virtual Families4.ldw").exists()


def test_a_used_target_is_refused_unless_replacing_and_nothing_changes(save):
    before = tree_of(save)
    with pytest.raises(cs.CopyError, match="Save 2 holds a family"):
        cs.copy_slot(save, 1, 2, "Smith Two", processes=Processes(), now=NOW)
    # A save the menu calls empty still holds a family (the game sets its flag at the next start).
    (save / "Virtual Families5.ldw").write_bytes(b"x")
    with pytest.raises(cs.CopyError, match="Save 5 holds a family"):
        cs.copy_slot(save, 1, 5, "Smith Two", processes=Processes(), now=NOW)
    (save / "Virtual Families5.ldw").unlink()
    assert tree_of(save) == before and not (save / "Backups").exists()


def test_a_stale_menu_entry_without_a_save_is_an_empty_target(save):
    """Fish Tycoon, 2026-11-01: a slot with a stale name and in-use flag but no save was not offered. The game itself
    clears that flag at its next start (theGameState::Load 0x4248CB), so it is empty and the copy may go there."""
    options = rf._with_name((save / "Virtual Families0.ldw").read_bytes(),
                            rf._menu_name_offset((save / "Virtual Families0.ldw").read_bytes(), 4),
                            rf.OPTIONS_NAME_STRIDE, "Ghost")
    (save / "Virtual Families0.ldw").write_bytes(with_flags(options, [1, 2, 4]))
    slots = {s.slot: s for s in cs.read_slots(save)}
    assert slots[4].used is True and slots[4].empty and slots[4].label == "Save 4: (empty)"
    before = tree_of(save)
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    assert not result.replaced and result.set_aside == [] and result.aside_folder is None
    menu = (save / "Virtual Families0.ldw").read_bytes()
    assert rf.menu_name(menu, 4) == "Smith Two" and cs.slot_used(menu, 4) is True
    after = tree_of(save)
    for key, value in before.items():
        if key != "Virtual Families0.ldw":
            assert after[key] == value, key


def test_a_save_without_a_menu_entry_is_a_source(save):
    options = (save / "Virtual Families0.ldw").read_bytes()
    (save / "Virtual Families0.ldw").write_bytes(with_flags(options, [1]))      # Jones's flag clear, its save there
    slots = {s.slot: s for s in cs.read_slots(save)}
    assert slots[2].used is False and not slots[2].empty
    assert slots[2].name == "Jones" and slots[2].problem is None and slots[2].label == "Save 2: Jones"
    cs.copy_slot(save, 2, 3, "Jones Two", processes=Processes(), now=NOW)
    assert rf.save_name((save / "Virtual Families3.ldw").read_bytes()) == "Jones Two"


@pytest.mark.parametrize("source,target,name,words", [
    (1, 1, "A", "another slot"), (3, 4, "A", "has no family"), (1, 4, "x" * 1201, "too long"), (1, 6, "A", "1 to 5"),
])
def test_other_refusals(save, source, target, name, words):
    before = tree_of(save)
    with pytest.raises(cs.CopyError, match=words):
        cs.copy_slot(save, source, target, name, processes=Processes(), now=NOW)
    assert tree_of(save) == before and not (save / "Backups").exists()


def test_a_running_game_is_refused(save):
    before = tree_of(save)
    with pytest.raises(cs.GameRunning, match="Close the game first"):
        cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes([4242]), now=NOW)
    assert tree_of(save) == before and not (save / "Backups").exists()
    # Started while the backup was made: refused before anything is written.
    with pytest.raises(cs.GameRunning):
        cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes([], [4242]), now=NOW)
    assert tree_of(save) == before and sb.list_backups(save)[0].before_copy


def test_every_write_goes_through_a_temporary_file(save, monkeypatch):
    replaced = []
    real = os.replace

    def spy(src, dst):
        if sb.BACKUPS_FOLDER not in Path(dst).parts:          # the backup's own Paused copies are its business
            replaced.append((Path(src).name, Path(dst).name))
        return real(src, dst)

    monkeypatch.setattr(cs.os, "replace", spy)
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    assert len(replaced) == len(result.written)
    for temp, final in replaced:
        assert temp.startswith(final + ".copy-") and temp.endswith(".tmp")
    assert replaced[-1][1] == "Virtual Families0.ldw"                 # the slot menu is written last


@pytest.mark.parametrize("fail_at", [1, 5, 9, 13])
def test_a_failure_part_way_leaves_no_half_copied_slot(save, monkeypatch, fail_at):
    before = tree_of(save)
    calls = {"n": 0}
    real = os.replace

    def flaky(src, dst):
        if sb.BACKUPS_FOLDER in Path(dst).parts:
            return real(src, dst)
        calls["n"] += 1
        if calls["n"] == fail_at:
            raise OSError("disk full")
        return real(src, dst)

    monkeypatch.setattr(cs.os, "replace", flaky)
    with pytest.raises(cs.CopyError, match="everything was put back"):
        cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    assert tree_of(save) == before
    assert not (save / rf.LOGS_ROOT / "Save 4").exists()
    assert not list(save.rglob("*.tmp"))


def deleted_family_leftovers(save: Path) -> dict[str, bytes]:
    """What the game's Delete leaves in slot 4: it clears the flag and removes only "<N>.ldw"."""
    stale = save / rf.LOGS_ROOT / "Save 4" / "Logs" / "Family History"
    stale.mkdir(parents=True)
    files = {
        "Virtual Families24.ldw": named(fixture(PAUSED_SAVE), "Gone"),
        f"{DATA}/Slot 4.ini": b"[Village]\nMaid=1\nLuckyRock=1\n",
        f"{DATA}/Children/Virtual Families44.ldw.dat": b"stale",
        f"{DATA}/Outfits/Virtual Families4.ldw.unreadable-2.dat": b"stale outfit",
        "Virtual Families 1 Patcher/Save 4/Logs/Family History/Family History 3.txt": b"Family: Gone (Save 4)\r\n",
        "Virtual Families 1 Patcher/Save 4/Backups/mine.txt": b"kept",
    }
    for rel, data in files.items():
        (save / rel).parent.mkdir(parents=True, exist_ok=True)
        (save / rel).write_bytes(data)
    return files


ASIDE = "Backups/Replaced by copy 2026-10-31 14-05-09 - Save {n} - {name}"


def test_a_deleted_familys_leftovers_are_set_aside_not_deleted(save):
    files = deleted_family_leftovers(save)
    before = tree_of(save)
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    after = tree_of(save)
    aside = save / ASIDE.format(n=4, name="(no name)")
    assert result.aside_folder == aside and not result.replaced
    for rel, data in files.items():
        assert (aside / rel).read_bytes() == data, rel                 # moved, keeping its path, never deleted
        stored = sb.backup_contents(result.backup.backup_folder)[Path(rel)]       # a long one in its Long Paths
        assert sb.lp.long_path(stored).read_bytes() == data, rel                  # and in the backup
    # Nothing of the deleted family stays attached to the copy.
    assert f"{DATA}/Children/Virtual Families44.ldw.dat" not in after
    assert f"{DATA}/Outfits/Virtual Families4.ldw.unreadable-2.dat" not in after
    assert not any(k.startswith("Virtual Families 1 Patcher/Save 4/") and "Family History 3" in k for k in after)
    assert not (save / rf.LOGS_ROOT / "Save 4" / "Backups").exists()
    assert rf.save_name(after["Virtual Families24.ldw"]) == "Smith Two"
    assert after[f"{DATA}/Slot 4.ini"] == after[f"{DATA}/Slot 1.ini"]
    assert {p.as_posix() for p in result.set_aside} == {
        "Virtual Families24.ldw", f"{DATA}/Slot 4.ini", f"{DATA}/Children/Virtual Families44.ldw.dat",
        f"{DATA}/Outfits/Virtual Families4.ldw.unreadable-2.dat", "Virtual Families 1 Patcher/Save 4"}
    # Every other slot's files are unchanged.
    for key, value in before.items():
        if not is_slot(key, 4) and key != "Virtual Families0.ldw":
            assert after[key] == value, key
    # No reader takes the set-aside folder: it is not a backup, not a slot, not a save.
    assert len(sb.list_backups(save)) == 1 and sb.list_backups(save)[0].before_copy
    assert not any("Replaced by copy" in str(p) for s in cs.SLOTS for p in cs.slot_files(save, s))
    assert not any("Replaced by copy" in str(p) for p in sb.files_to_back_up(save))


def test_a_failure_moves_the_set_aside_files_back(save, monkeypatch):
    deleted_family_leftovers(save)
    before = tree_of(save)
    real = cs._write_atomically

    def fail_on_options(path, data):
        if path.name == "Virtual Families0.ldw":
            raise OSError("locked")
        return real(path, data)

    monkeypatch.setattr(cs, "_write_atomically", fail_on_options)
    with pytest.raises(cs.CopyError, match="everything was put back"):
        cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    assert tree_of(save) == before
    assert not list((save / sb.BACKUPS_FOLDER).glob("Replaced by copy*"))


# ------------------------------------------------------------------ replacing a family


def test_replacing_a_family_sets_its_files_aside_and_copies(save, monkeypatch):
    jones = {rel: data for rel, data in tree_of(save).items() if is_slot(rel, 2)}
    assert "Virtual Families2.ldw" in jones and f"{DATA}/Children/Virtual Families2.ldw.dat" in jones
    before = tree_of(save)
    seen = []
    real = sb.copy_save_folder

    def spy(folder, now=None, suffix=""):
        seen.append(rf.save_name((folder / "Virtual Families2.ldw").read_bytes()))
        return real(folder, now, suffix)

    monkeypatch.setattr(cs.save_backup, "copy_save_folder", spy)
    result = cs.copy_slot(save, 1, 2, "Smith Two", processes=Processes(), now=NOW, replace=True)
    assert seen == ["Jones"]                                          # the backup was made first, with Jones in it
    assert result.replaced and result.replaced_name == "Jones"
    aside = save / ASIDE.format(n=2, name="Jones")
    assert result.aside_folder == aside
    for rel, data in jones.items():
        assert (aside / rel).read_bytes() == data, rel                 # set aside, never deleted
        stored = sb.backup_contents(result.backup.backup_folder)[Path(rel)]       # a long one in its Long Paths
        assert sb.lp.long_path(stored).read_bytes() == data, rel
    after = tree_of(save)
    assert rf.save_name(after["Virtual Families2.ldw"]) == "Smith Two"
    menu = after["Virtual Families0.ldw"]
    assert rf.menu_name(menu, 2) == "Smith Two" and cs.slot_used(menu, 2) is True
    # No sidecar or log of Jones stays attached to the copy: slot 2 now holds exactly the copy of slot 1.
    assert after[f"{DATA}/Outfits/Virtual Families2.ldw.dat"] == before[f"{DATA}/Outfits/Virtual Families1.ldw.dat"]
    assert after[f"{DATA}/Slot 2.ini"] == before[f"{DATA}/Slot 1.ini"]
    kid = gen.read_children_sidecar(after[f"{DATA}/Children/Virtual Families2.ldw.dat"])
    assert kid.save_hash == gen.fnv1a64(after["Virtual Families2.ldw"])
    history = after["Virtual Families 1 Patcher/Save 2/Logs/Family History/Family History 1.txt"]
    assert history.startswith(b"Family: Smith (Save 1)")
    assert {k for k in after if is_slot(k, 2)} == \
        {p.as_posix() for p in result.written if p.as_posix() != "Virtual Families0.ldw"}
    # Every other slot, and the source, are unchanged.
    for key, value in before.items():
        if not is_slot(key, 2) and key != "Virtual Families0.ldw":
            assert after[key] == value, key
    for slot in (1, 3, 4, 5):
        assert rf.menu_name(menu, slot) == rf.menu_name(before["Virtual Families0.ldw"], slot)
        assert cs.slot_used(menu, slot) == cs.slot_used(before["Virtual Families0.ldw"], slot)


def test_a_failed_replace_puts_the_family_back(save, monkeypatch):
    before = tree_of(save)
    real = cs._write_atomically

    def fail_on_options(path, data):
        if path.name == "Virtual Families0.ldw":
            raise OSError("locked")
        return real(path, data)

    monkeypatch.setattr(cs, "_write_atomically", fail_on_options)
    with pytest.raises(cs.CopyError, match="everything was put back"):
        cs.copy_slot(save, 1, 2, "Smith Two", processes=Processes(), now=NOW, replace=True)
    assert tree_of(save) == before
    assert not list((save / sb.BACKUPS_FOLDER).glob("Replaced by copy*"))


def test_the_source_can_never_be_replaced(save):
    before = tree_of(save)
    with pytest.raises(cs.CopyError, match="another slot"):
        cs.copy_slot(save, 1, 1, "Smith Two", processes=Processes(), now=NOW, replace=True)
    assert tree_of(save) == before and not (save / "Backups").exists()


def test_the_family_copied_record_is_numbered_after_earlier_ones(save):
    cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    cs.copy_slot(save, 4, 5, "Smith Three", processes=Processes(), now=NOW)
    text = (save / rf.LOGS_ROOT / "Save 5" / "Logs" / "Family History" / "Family History 2.txt").read_bytes()
    assert b"Family Copied 1\r\n  Copied from: Save 1" in text and b"Family Copied 2\r\n  Copied from: Save 4" in text
    assert fh.read(save, 5).renames == [("Smith", "Smith Two"), ("Smith Two", "Smith Three")]


def test_a_slot_with_no_patcher_files_copies_just_the_save(save):
    cs.copy_slot(save, 2, 3, "Jones Two", processes=Processes(), now=NOW)
    after = tree_of(save)
    assert rf.save_name(after["Virtual Families3.ldw"]) == "Jones Two"
    assert "Virtual Families23.ldw" not in after
    kid = gen.read_children_sidecar(after[f"{DATA}/Children/Virtual Families3.ldw.dat"])
    assert kid.save_hash == gen.fnv1a64(after["Virtual Families3.ldw"])
    assert {s.slot: s.name for s in rf.read_slots(save)}[3] == "Jones Two"


# ------------------------------------------------------------------ the owner's real saves (copies)


def _parsed(data: bytes) -> dict:
    """Everything the save parser reads, except the family name."""
    save = vs.parse_save(data)
    out = {k: getattr(save, k) for k in save.__dataclass_fields__ if k not in ("family_name", "payload")}
    return out


@pytest.mark.skipif(not (SAVECOPIES / "f5" / "Virtual Families0.ldw").is_file(), reason="no saved copies here")
def test_a_real_save_copies_and_parses_the_same_but_the_name(tmp_path):
    folder = tmp_path / "Virtual Families - Modded"
    shutil.copytree(SAVECOPIES / "f5", folder)
    # Free slot 5 as the game's own Delete does: its flag cleared and "Virtual Families5.ldw" removed.
    options = (folder / "Virtual Families0.ldw").read_bytes()
    out = bytearray(options)
    out[cs._used_offset(options, 5)] = 0
    (folder / "Virtual Families0.ldw").write_bytes(bytes(out))
    (folder / "Virtual Families5.ldw").unlink()
    source = (folder / "Virtual Families1.ldw").read_bytes()
    old = rf.save_name(source)
    cs.copy_slot(folder, 1, 5, "Copied Family", processes=Processes(), now=NOW)
    copy = (folder / "Virtual Families5.ldw").read_bytes()
    assert vs.parse_save(copy).family_name == "Copied Family" and vs.parse_save(source).family_name == old
    assert _parsed(copy) == _parsed(source)
    assert named(copy, old) == source
    menu = (folder / "Virtual Families0.ldw").read_bytes()
    assert rf.menu_name(menu, 5) == "Copied Family" and cs.slot_used(menu, 5) is True
    assert (folder / "Virtual Families1.ldw").read_bytes() == source


# ------------------------------------------------------------------ one character limit for every name box
def test_a_long_new_name_and_the_names_file_go_with_the_copy(save):
    import vf1_names
    vf1_names.write(vf1_names.names_path(save, 1), [vf1_names.Entry("Annabella Rosa...", 18, "Annabella Rosalind " * 10)])
    name = "Smith Two, the Second Branch of the Smith Family Tree"
    result = cs.copy_slot(save, 1, 4, name, processes=Processes(), now=NOW)
    stored = vf1_names.short_form(name, 19, {"Annabella Rosa...": "Annabella Rosalind " * 10})
    copied = (save / "Virtual Families4.ldw").read_bytes()
    assert rf.save_name(copied) == stored and len(stored.encode()) <= 19
    assert rf.menu_name((save / "Virtual Families0.ldw").read_bytes(), 4) == stored
    entries = vf1_names.read_slot(save, 4)
    assert vf1_names.Entry("Annabella Rosa...", 18, "Annabella Rosalind " * 10) in entries   # the members' names
    assert vf1_names.Entry(stored, 19, name) in entries
    assert vf1_names.read_slot(save, 1) == [vf1_names.Entry("Annabella Rosa...", 18, "Annabella Rosalind " * 10)]
    assert {s.slot: s.name for s in cs.read_slots(save)}[4] == name
    assert result.new_name == name
    assert "Names/Virtual Families1.ldw.txt" in {p.as_posix().split("Data/", 1)[-1] for p in cs.slot_files(save, 1)}


def test_a_long_name_copied_from_a_slot_without_a_names_file(save):
    import vf1_names
    name = "x" * 40
    cs.copy_slot(save, 1, 4, name, processes=Processes(), now=NOW)
    stored = rf.save_name((save / "Virtual Families4.ldw").read_bytes())
    assert vf1_names.read_slot(save, 4) == [vf1_names.Entry(stored, 19, name)]
    assert not vf1_names.names_path(save, 1).exists()


def test_the_reconciliation_report_is_left_out_of_a_copy(save):
    """Save <S>\\Logs\\Reconciliation (vf1_reconcile's report) is written again when a family window shows a slot; a
    copy would name the source's slot, so it is left out and listed."""
    import vf1_reconcile
    assert cs.REGENERATED == ("Logs", vf1_reconcile.REPORT_FOLDER)
    report = save / rf.LOGS_ROOT / "Save 1" / "Logs" / "Reconciliation" / "Virtual Families 1 Reconciliation - Save 1.txt"
    report.parent.mkdir(parents=True)
    report.write_bytes(b"Save 1: Smith\r\n")
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    assert not (save / rf.LOGS_ROOT / "Save 4" / "Logs" / "Reconciliation").exists()
    assert report.relative_to(save) in result.left_out
    assert report.read_bytes() == b"Save 1: Smith\r\n"                  # the source's is only read
    assert (save / rf.LOGS_ROOT / "Save 4" / "Logs" / "Family History" / "Family History 1.txt").is_file()


# ------------------------------------------------------------------ Choose Time Skip Amount's files

TIME_SKIP = f"{DATA}/Time Skip"


def time_skip_file(save: bytes, total: int = 0, done: int = 0, charged: bool = False) -> bytes:
    """A Time Skip file as vf1fun's time_skip.inc writes it (TimeSkipEncode): 56 bytes, "VF1TSKIP", version 1, its
    size, the save's FNV-1a 64 (+16) and size (+32), the years asked for (+24; 0: no skip under way), the years done
    (+28), the years left (+36), charged (+40), and the FNV-1a 64 of every byte before it."""
    import struct
    out = bytearray(56)
    out[:8] = b"VF1TSKIP"
    struct.pack_into("<IIQII", out, 8, 1, 56, gen.fnv1a64(save), total, done)
    struct.pack_into("<III", out, 32, len(save), total - done, 1 if charged else 0)
    struct.pack_into("<Q", out, 48, gen.fnv1a64(bytes(out[:48])))
    return bytes(out)


def put_time_skips(folder: Path) -> dict[str, bytes]:
    """Save 1's Time Skip files: its save's (a skip under way, 6 of 20 years lived, paid), one keyed to its older
    save 21 (a skip saved before its first step) and one to 41 (no skip under way: an empty record), and one vf1fun
    set aside; and one a deleted family left in Save 4."""
    files = {
        "Virtual Families1.ldw.dat": time_skip_file((folder / "Virtual Families1.ldw").read_bytes(), 20, 6, True),
        "Virtual Families21.ldw.dat": time_skip_file((folder / "Virtual Families21.ldw").read_bytes(), 9),
        "Virtual Families41.ldw.dat": time_skip_file((folder / "Virtual Families41.ldw").read_bytes()),
        "Virtual Families1.ldw.unreadable-1.dat": b"set aside",
        "Virtual Families4.ldw.dat": time_skip_file(b"a deleted family's save", 3),
    }
    (folder / TIME_SKIP).mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder / TIME_SKIP / name).write_bytes(data)
    return {f"{TIME_SKIP}/{name}": data for name, data in files.items()}


def test_time_skip_files_are_the_slots():
    for n, role in ((3, "save"), (23, "backup 1"), (43, "backup 2")):
        assert vs.file_owner(f"{TIME_SKIP}/Virtual Families{n}.ldw.dat") == (3, f"time skip file ({role})")
    assert vs.file_owner(f"{TIME_SKIP}/Virtual Families3.ldw.unreadable-2.dat") == (3, "unreadable time skip file (save)")
    assert vs.file_owner(f"{TIME_SKIP}/Virtual Families0.ldw.dat") is None
    assert vs.file_owner(f"{TIME_SKIP}/notes.txt") is None


def test_a_time_skip_file_says_whether_a_skip_is_under_way():
    save = b"a save"
    assert cs.time_skip_under_way(time_skip_file(save, 20, 6, True)) == (20, 6, True)
    assert cs.time_skip_under_way(time_skip_file(save, 9)) == (9, 0, False)       # saved before its first step
    assert cs.time_skip_under_way(time_skip_file(save)) is None                    # an empty record: none
    damaged = bytearray(time_skip_file(save, 20, 6, True))
    damaged[30] ^= 1
    assert cs.time_skip_under_way(bytes(damaged)) is None                          # the checksum fails
    assert cs.time_skip_under_way(time_skip_file(save, 20, 6, False)) is None      # years done but never charged
    assert cs.time_skip_under_way(time_skip_file(save, 73)) is None                # past the 72 years
    assert cs.time_skip_under_way(time_skip_file(save, 20, 6, True)[:-1]) is None


def test_the_time_skip_files_are_in_the_slot_file_set(save):
    put_time_skips(save)
    files = {p.as_posix() for p in cs.slot_files(save, 1)}
    assert {f"{TIME_SKIP}/Virtual Families{n}.ldw.dat" for n in (1, 21, 41)} <= files
    assert f"{TIME_SKIP}/Virtual Families1.ldw.unreadable-1.dat" in files
    assert f"{TIME_SKIP}/Virtual Families4.ldw.dat" not in files
    assert {p.as_posix() for p in cs.leftovers(save, 4)} >= {f"{TIME_SKIP}/Virtual Families4.ldw.dat"}


def test_a_time_skip_under_way_is_left_out_of_a_copy_and_listed(save):
    """A time skip under way was paid for once (time_skip.inc: charged with its first step) and goes on when its save
    is loaded: a copy that carried it would be a second, unpaid time skip, so Copy leaves it out, as it leaves the
    paid-for Event Mail out, and lists it for its report. A file with no skip under way, and one vf1fun set aside,
    are copied as they are, as the other sidecars; a deleted family's file in the target is set aside."""
    files = put_time_skips(save)
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    left = {f"{TIME_SKIP}/Virtual Families1.ldw.dat", f"{TIME_SKIP}/Virtual Families21.ldw.dat"}
    assert {(t.path.as_posix(), t.years, t.done, t.paid) for t in result.time_skips} == {
        (f"{TIME_SKIP}/Virtual Families1.ldw.dat", 20, 6, True),
        (f"{TIME_SKIP}/Virtual Families21.ldw.dat", 9, 0, False)}
    assert left <= {p.as_posix() for p in result.left_out}
    after = tree_of(save)
    assert f"{TIME_SKIP}/Virtual Families4.ldw.dat" not in after and f"{TIME_SKIP}/Virtual Families24.ldw.dat" not in after
    assert after[f"{TIME_SKIP}/Virtual Families44.ldw.dat"] == files[f"{TIME_SKIP}/Virtual Families41.ldw.dat"]
    assert after[f"{TIME_SKIP}/Virtual Families4.ldw.unreadable-1.dat"] == b"set aside"
    for key, data in files.items():                                         # the source's are only read
        if "Families4." not in key:
            assert after[key] == data, key
    aside = result.aside_folder / TIME_SKIP / "Virtual Families4.ldw.dat"
    assert aside.read_bytes() == files[f"{TIME_SKIP}/Virtual Families4.ldw.dat"]


def test_a_copy_with_no_time_skip_under_way_lists_none(save):
    result = cs.copy_slot(save, 1, 4, "Smith Two", processes=Processes(), now=NOW)
    assert result.time_skips == []


def _resummed(data: bytearray) -> bytes:
    import struct
    struct.pack_into("<Q", data, 48, gen.fnv1a64(bytes(data[:48])))
    return bytes(data)


def test_a_time_skip_file_names_its_save_and_follows_a_tool_that_rewrites_it():
    """vf1fun loads a Time Skip file only for the save it names (time_skip.inc TimeSkipDecode: its FNV-1a 64 at +16 and
    size at +32, as an Event Mail file), so a tool that rewrites the save (Rename, Game Speed, Repair, Last Names)
    re-matches it to the new bytes (vf1_genealogy.sidecar_key / rekey_children_sidecar): the skip under way goes on."""
    import struct
    before, after = b"the save before" * 40, b"the save after it" * 41
    for total, done, charged in ((20, 6, True), (9, 0, False), (72, 71, True), (0, 0, False)):
        data = time_skip_file(before, total, done, charged)
        assert gen.sidecar_key(data) == (gen.fnv1a64(before), len(before))
        rekeyed = gen.rekey_children_sidecar(data, [(b"another save", b"x"), (before, after)])
        assert rekeyed == time_skip_file(after, total, done, charged)
        assert cs.time_skip_under_way(rekeyed) == cs.time_skip_under_way(data)
    under_way = time_skip_file(before, 20, 6, True)
    assert gen.rekey_children_sidecar(under_way, [(b"another save", after)]) is None      # not its save
    assert gen.rekey_children_sidecar(under_way, [(before, before)]) is None              # its save did not change
    damaged = bytearray(under_way)
    damaged[30] ^= 1                                                                      # the checksum fails
    odd = bytearray(under_way)
    struct.pack_into("<i", odd, 28, 7)                                                    # done + left != asked for
    charged_empty = bytearray(time_skip_file(before))
    struct.pack_into("<I", charged_empty, 40, 1)                                          # an empty record, charged
    unpaid = bytearray(time_skip_file(before, 20, 0, False))
    struct.pack_into("<ii", unpaid, 28, 6, 14)                                            # a year done, not charged
    too_long = bytearray(time_skip_file(before, 72, 0, True))
    struct.pack_into("<ii", too_long, 24, 73, 0)
    struct.pack_into("<i", too_long, 36, 73)                                              # 73 years: none asked so
    for bad in (bytes(damaged), _resummed(odd), _resummed(charged_empty), _resummed(unpaid), _resummed(too_long),
                under_way[:-1], b"VF1TSKIP" + under_way[8:12] + b"\x39" + under_way[13:]):
        assert gen.sidecar_key(bad) is None and gen.rekey_children_sidecar(bad, [(before, after)]) is None


def test_the_tools_find_the_slots_time_skip_files_to_re_match(tmp_path):
    """vf1_genealogy.children_rekeys, which Rename, Game Speed, Repair and a backup's pause use: the slot's Time Skip
    files (N, N+20, N+40) that named the rewritten save, and nothing of another slot or a file set aside."""
    folder = tmp_path / "saves"
    skips = folder / TIME_SKIP
    skips.mkdir(parents=True)
    before, after = b"slot one before" * 30, b"slot one after" * 31
    (skips / "Virtual Families1.ldw.dat").write_bytes(time_skip_file(before, 20, 6, True))
    (skips / "Virtual Families21.ldw.dat").write_bytes(time_skip_file(before))
    (skips / "Virtual Families41.ldw.dat").write_bytes(time_skip_file(b"an older save", 5))
    (skips / "Virtual Families2.ldw.dat").write_bytes(time_skip_file(before, 3))
    (skips / "Virtual Families1.ldw.unreadable-1.dat").write_bytes(time_skip_file(before, 3))
    found = {path.name: (old, new) for path, old, new in gen.children_rekeys(folder, 1, [(before, after)])}
    assert set(found) == {"Virtual Families1.ldw.dat", "Virtual Families21.ldw.dat"}
    assert found["Virtual Families1.ldw.dat"][1] == time_skip_file(after, 20, 6, True)
    assert found["Virtual Families21.ldw.dat"][1] == time_skip_file(after)
