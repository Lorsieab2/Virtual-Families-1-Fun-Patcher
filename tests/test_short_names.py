"""The short file names in the save folder (docs/per-save-folders.md): the router's short layout on both sides, and the move (vf1_short_names).

Only made-up save folders in tmp_path are used; nothing here starts the game.
"""
from __future__ import annotations

import itertools
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from conftest import ROOT
from test_native_save_route import ROUTER, ask, harness, junction, older, own, put      # noqa: F401 (fixtures)

import vf1_last_names
import vf1_long_paths as lp
import vf1_save_backup as save_backup
import vf1_save_folder
import vf1_save_layout as layout
import vf1_short_names as short_names

DATA, SAVES, SHORT = layout.DATA, layout.SAVES, layout.SHORT
T1, T2, T3 = 1_000_000_000_000_000_000, 2_000_000_000_000_000_000, 3_000_000_000_000_000_000
NOW = datetime(2026, 12, 29, 10, 11, 12)
STAMP = "2026-12-29 10-11-12"

# (the long name, the short one): the table of docs/per-save-folders.md, for save 3.
TABLE = [
    (f"{DATA}\\Children\\Virtual Families3.ldw.dat", "Save 3\\Children.dat"),
    (f"{DATA}\\Children\\Virtual Families23.ldw.dat", "Save 3\\Children 23.dat"),
    (f"{DATA}\\Children\\Virtual Families43.ldw.dat", "Save 3\\Children 43.dat"),
    (f"{DATA}\\Revive\\Virtual Families3.ldw.dat", "Save 3\\Revive.dat"),
    (f"{DATA}\\Revive\\Virtual Families3.ldw.unreadable-1.dat", "Save 3\\Revive.unreadable-1.dat"),
    (f"{DATA}\\Skin Tones\\Virtual Families3.ldw.dat", "Save 3\\Skin Tones.dat"),
    (f"{DATA}\\Outfits\\Virtual Families3.ldw.dat", "Save 3\\Outfits.dat"),
    (f"{DATA}\\Item Slots\\Virtual Families3.ldw.dat", "Save 3\\Item Slots.dat"),
    (f"{DATA}\\Event Mail\\Virtual Families3.ldw.dat", "Save 3\\Event Mail.dat"),
    (f"{DATA}\\Time Skip\\Virtual Families3.ldw.dat", "Save 3\\Time Skip.dat"),
    (f"{DATA}\\Last Names\\Virtual Families3.ldw.dat", "Save 3\\Last Names.dat"),
    (f"{DATA}\\Last Names\\Virtual Families3.ldw.earlier-2.dat", "Save 3\\Last Names.earlier-2.dat"),
    (f"{DATA}\\Last Names\\Virtual Families3.ldw.new-family-64.dat", "Save 3\\Last Names.new-family-64.dat"),
    (f"{DATA}\\Names\\Virtual Families3.ldw.txt", "Save 3\\Names.txt"),
    (f"{DATA}\\Slot 3.ini", "Save 3\\Settings.ini"),
    (f"{DATA}\\Custom Events\\Written Events.dat", "Events\\Written.dat"),
    (f"{DATA}\\Custom Events\\Written Events.dat.before delete 9999.bak", "Events\\Written.dat.before delete 9999.bak"),
    (f"{DATA}\\Written Custom Events.dat", "Events\\Older.dat"),
    (f"{DATA}\\Revive\\Before Backfill 2026-12-02 10-11-12\\Virtual Families23.ldw.dat",
     "Backfill 2026-12-02 10-11-12\\Revive 23.dat"),
    (f"{SAVES}\\Save 3\\Logs\\Family History\\Family History 12.txt", "Save 3\\Logs\\History 12.txt"),
    (f"{SAVES}\\Save 3\\Logs\\Family Roster\\Family Roster 2.txt", "Save 3\\Logs\\Roster 2.txt"),
    (f"{SAVES}\\Save 3\\Logs\\Reconciliation\\Virtual Families 1 Reconciliation - Save 3.txt",
     "Save 3\\Logs\\Reconciliation.txt"),
    (f"{SAVES}\\Save 3\\Daily Changes\\Daily Changes.dat", "Save 3\\Daily Changes.dat"),
    (f"{SAVES}\\Save 3\\Statistics\\Family Statistics.txt", "Save 3\\Statistics.txt"),
    (f"{SAVES}\\Save 3\\Statistics\\Family Statistics.previous-family-1234567890-0.dat",
     "Save 3\\Statistics.previous-1234567890-0.dat"),
    (f"{SAVES}\\Save 3\\Statistics\\Family Statistics.unreadable-1234567890-0.dat",
     "Save 3\\Statistics.unreadable-1234567890-0.dat"),
    (f"{SAVES}\\Save 3\\Data\\Original Looks\\Original Looks - Save 3.other-1.dat", "Save 3\\Original Looks.other-1.dat"),
    (f"{SAVES}\\Save 3\\Data\\Gender Presentation\\Gender Presentation - Save 3.dat", "Save 3\\Gender.dat"),
    (f"{SAVES}\\Save 3\\Data\\Head Look\\Head Look - Save 3.dat", "Save 3\\Head Look.dat"),
    (f"{SAVES}\\Save 3\\Data\\Custom Likes\\Custom Likes - Save 3.dat", "Save 3\\Custom Likes.dat"),
    (f"{SAVES}\\Save 3\\Data\\Sex Changes\\Sex Changes - Save 3.txt", "Save 3\\Sex Changes.txt"),
    (f"{SAVES}\\Save 3\\Data\\Number Names\\Virtual Families 1 Number Names - Save 3.dat", "Save 3\\Number Names.dat"),
    (f"{SAVES}\\Save 3\\Data\\Log Checks\\Virtual Families 1 Log Decisions - Save 3.json", "Save 3\\Log Decisions.json"),
    (f"{SAVES}\\Save 3\\Data\\Family Tree\\Virtual Families 1 Family Tree Edits - Save 3.json", "Save 3\\Tree Edits.json"),
    (f"{SAVES}\\Save 3\\Data\\Family Tree\\Virtual Families 1 Family Tree - Save 3.tree", "Save 3\\Family Tree.tree"),
    (f"{SAVES}\\Save 3\\Data\\Family Tree\\Virtual Families 1 Family Tree - Save 3 (earlier family, kept "
     "2026-12-02 10-11-12).tree", "Save 3\\Old Tree 2026-12-02 10-11-12.tree"),
    (f"{SAVES}\\Save 3\\Family Tree\\Virtual Families 1 Family Tree - Save 3 - Page 12.html",
     "Save 3\\Family Tree\\Tree - Page 12.html"),
]
# What a DLL or the patcher adds to a file's name while it writes it, sets it aside or keeps a copy of it.
HELPERS = (".tmp", ".unreadable-999.dat", ".earlier-999.dat", ".new-family-64.dat")


@pytest.mark.parametrize("long, name", TABLE, ids=[t[1] for t in TABLE])
def test_the_table_both_ways(long, name):
    assert str(layout.short(long)) == f"{SHORT}\\{name}"
    assert str(layout.key(f"{SHORT}\\{name}")) == long


def test_the_docs_have_the_table():
    doc = (ROOT / "docs" / "per-save-folders.md").read_text(encoding="utf-8")
    for _long, name in TABLE:
        shown = name.split("\\")[-1].split(".")[0]
        shown = re.sub(r" \d+$|20\d\d-.*| - Page.*", "", shown).strip()
        assert shown in doc, name


def test_the_native_names_are_the_python_ones():
    rows = re.search(r"vf1_route_names\[\] = \{(.*?)\n\};", ROUTER.read_text(encoding="utf-8"), re.S).group(1)
    native = re.findall(r'\{ "([^"]+)", "([^"]+)", \'(.)\' \}', rows)
    assert [(a.replace("\\\\", "\\"), b.replace("\\\\", "\\")) for a, b, _n in native] \
        == [(a, b) for a, b, _rest in layout.SLOT_NAMES[:layout.NATIVE_SLOT_NAMES]]
    marker = re.search(r'vf1_route_marker\[\] = "([^"]+)"', ROUTER.read_text(encoding="utf-8")).group(1)
    assert marker.encode() == short_names.MARKER


def test_every_dll_that_uses_the_router_is_checked_before_a_move():
    native = ROOT / "native"
    routed = set()
    for source in native.glob("vf1*/vf1*.cpp"):
        text = source.read_text(encoding="utf-8")
        for inner in re.findall(r'#include "\.\./([^"]+\.h)"', text) + [f"{source.parent.name}/{h}" for h in
                                                                       re.findall(r'#include "([^"/]+\.h)"', text)]:
            if (native / inner).is_file():
                text += (native / inner).read_text(encoding="utf-8")
        if "common/save_route.h" in text or "common/file_place.h" in text:
            routed.add(source.stem + ".dll")
    assert routed == set(short_names.DLLS)


# ===================================================================== the length budget
def live_names():
    names = [f"{SHORT}\\{name}" for _long, name in TABLE]
    for kind, ext in layout.KINDS.items():
        for n in ("", " 25", " 45"):
            names.append(f"{SHORT}\\Save 5\\{kind}{n}{ext}")
            names += [f"{SHORT}\\Save 5\\{kind}{n}{h}" for h in HELPERS]
    for _long, name, _rest in layout.SLOT_NAMES:
        if not name.endswith("\\"):
            names += [f"{SHORT}\\Save 5\\{name}{end}" for end in (".html", ".dat.tmp", " 4096.txt.tmp")]
    names += [f"{SHORT}\\Save 5\\Number Names{h}" for h in HELPERS]
    names += [f"{SHORT}\\Save 5\\Pictures\\{STAMP}-123456.png", f"{SHORT}\\Save 5\\Old Edits {STAMP}.json",
              f"{SHORT}\\Save 5\\Logs\\{lp.temporary_beside(Path('History 4096.txt')).name}"]
    return names


REASONS = sorted({label for name, label in vars(save_backup).items() if name.startswith("BEFORE_")})


def test_every_live_file_is_within_60_characters():
    assert max((len(n), n) for n in live_names())[0] <= 60


def test_every_file_in_a_backup_is_within_100_characters():
    assert len(REASONS) >= 9 and all("(" not in r and "Backup" not in r for r in REASONS)
    top = max(len(f"{save_backup.BACKUPS_FOLDER}\\{STAMP} 2 {reason}\\") for reason in REASONS + ["Replaced Save 5"])
    assert max(top + len(n) for n in live_names()) <= 100


# ===================================================================== both routers, every place and combination
def shorts(save: Path, relative: str) -> Path:
    return save / layout.short(relative)


PLACES = [None, T1, T2, T3]


@pytest.mark.parametrize("in_use", [False, True], ids=["not-in-use", "in-use"])
def test_a_kinds_file_native_and_python_agree(harness, tmp_path, in_use):
    """Children of save 1, in none, one, two or three places, each written first, second or last (ties included): the
    native and the Python router give the same place, which is the newest there is."""
    for i, (a, b, c) in enumerate(itertools.product(PLACES, PLACES, PLACES if in_use else [None])):
        save = tmp_path / str(i)
        (save / SHORT if in_use else save).mkdir(parents=True)
        files = [(older(save, "Children", 1), a), (own(save, "Children", 1), b),
                 (shorts(save, f"{DATA}\\Children\\Virtual Families1.ldw.dat"), c)]
        for path, when in files:
            if when:
                put(path, when)
        answer = ask(harness, save / "Virtual Families1.ldw", "Children", ".dat")
        there = [(when, k, path) for k, (path, when) in enumerate(files) if when]
        expected = max(there)[2] if there else files[2 if in_use else 0][0]
        assert answer["path"] == str(expected) == str(layout.route(files[0][0])), (a, b, c)
        assert answer["older"] == str(files[2 if in_use else 0][0])
        assert Path(answer["folder"]) == expected.parent


ONE_PLACE = [long for long, name in TABLE if name in (
    "Save 3\\Settings.ini", "Events\\Written.dat", "Events\\Older.dat", "Save 3\\Logs\\History 12.txt",
    "Save 3\\Daily Changes.dat", "Save 3\\Statistics.txt", "Save 3\\Original Looks.other-1.dat", "Save 3\\Gender.dat",
    "Save 3\\Head Look.dat", "Save 3\\Custom Likes.dat", "Save 3\\Sex Changes.txt", "Save 3\\Number Names.dat")]


@pytest.mark.parametrize("long", ONE_PLACE)
def test_a_file_with_one_long_place_native_and_python_agree(harness, tmp_path, long):
    for i, (use, a, c) in enumerate(itertools.product([False, True], PLACES, PLACES)):
        if c and not use:
            continue
        save = tmp_path / str(i)
        (save / SHORT if use else save).mkdir(parents=True)
        for path, when in ((save / long, a), (shorts(save, long), c)):
            if when:
                put(path, when)
        r = subprocess.run([str(harness), "file", str(save / long)], capture_output=True)
        assert r.returncode == 0, r
        path = r.stdout.decode("mbcs").splitlines()[1]
        expected = save / long if not use or (a and (not c or a > c)) else shorts(save, long)
        assert path == str(expected) == str(layout.route(save / long)), (use, a, c)


@pytest.mark.parametrize("linked", [(), ("Save 3",), ("Save 3", "Logs")])
def test_a_link_on_the_way_to_the_short_place(harness, tmp_path, junction, linked):
    save = tmp_path / "save"
    link = junction(save.joinpath(SHORT, *linked), tmp_path / "Outside")
    for long in (f"{SAVES}\\Save 3\\Logs\\Family History\\Family History 1.txt", ):
        r = subprocess.run([str(harness), "file", str(save / long)], capture_output=True)
        lines = r.stdout.decode("mbcs").splitlines()
        assert lines[1] == str(save / long) == str(layout.route(save / long)) and lines[7] == (str(link) if linked else "")
    if len(linked) < 2:
        answer = ask(harness, save / "Virtual Families3.ldw", "Children", ".dat")
        assert answer["path"] == str(older(save, "Children", 3)) == str(layout.route(older(save, "Children", 3)))
        assert answer["link"] == (str(link) if linked else "")
        line = layout.log_written(older(save, "Children", 3))      # "Patcher" itself a link: short names are not in use
        assert line is None if not linked else line.startswith(
            f"A link (a junction or a symbolic link) was found at {link.relative_to(save)}, so ")
    assert not any((tmp_path / "Outside").iterdir())


def test_what_a_wipe_leaves_alone(harness):
    def keeps(name):
        return subprocess.run([str(harness), "keeps", name], capture_output=True, text=True).stdout.strip() == "1"
    for kind, ext in layout.KINDS.items():
        assert keeps(kind + ext) and keeps(f"{kind} 21{ext}") and keeps(f"{kind}.unreadable-1.dat"), kind
    assert keeps("Settings.ini") and keeps("Last Names.earlier-1.dat") and keeps("last names.dat")
    for name in ("Statistics.dat", "Daily Changes.dat", "Family Tree.tree", "Number Names.dat", "Gender.dat",
                 "Names of mine.txt", "Tree Edits.json"):
        assert not keeps(name), name


# ===================================================================== the move
class Closed:
    """No game runs. ``on_find`` is called at each look."""

    def __init__(self, running=(), on_find=None):
        self.running, self.on_find = running, on_find

    def find(self, _exe):
        if self.on_find:
            self.on_find()
        return list(self.running)


def everything(folder: Path) -> dict[str, tuple[bytes, int]]:
    """Every file below `folder` but the backups: its bytes and its time."""
    out = {}
    for top, _dirs, files in lp.walk(folder):
        for name in files:
            path = Path(top) / name
            relative = lp.shown_path(path)[len(str(folder)) + 1:]
            if not relative.startswith(save_backup.BACKUPS_FOLDER):
                info = lp.long_path(path).stat()
                out[relative] = (lp.long_path(path).read_bytes(), info.st_mtime_ns)
    return out


def write(path: Path, data: bytes, when: int = T1) -> None:
    lp.long_path(path.parent).mkdir(parents=True, exist_ok=True)
    lp.long_path(path).write_bytes(data)
    os.utime(lp.long_path(path), ns=(when, when))


@pytest.fixture
def save(tmp_path):
    folder = tmp_path / "LDW" / "Virtual Families - Modded"
    write(folder / "Virtual Families0.ldw", b"options")
    write(folder / "Virtual Families3.ldw", b"the save")
    for k, (long, _name) in enumerate(TABLE):
        if "Children" not in long:                       # a Children file is matched to its save: a real one below
            write(folder / long, f"{k} {long}".encode())
    write(folder / DATA / "A file of mine.txt", b"mine")
    return folder


def test_the_move(save):
    before = everything(save)
    result = short_names.move(save, processes=Closed(), now=NOW)
    after = everything(save)
    assert after == {("Virtual Families0.ldw" if k == "Virtual Families0.ldw" else str(layout.short(k) or k)): v
                     for k, v in before.items()}
    assert result.turned_on and layout.in_use(save) and len(result.moved) == len(before) - 2
    assert f"{SHORT}\\Other\\A file of mine.txt" in after
    assert not (save / DATA).exists() and not (save / SAVES).exists()
    assert result.backup.name == f"{STAMP} Before Tidy"
    assert len(result.log_lines()) == len(result.moved) and any("Logs\\History 12.txt" in s for s in result.log_lines())
    # a second run: nothing to do, no second backup
    again = short_names.move(save, processes=Closed(), now=NOW)
    assert not again.moved and again.backup is None and everything(save) == after


def test_the_move_from_the_saves_own_folders_and_two_places(save):
    """One file in both long places and at the short name with other bytes: the one the game reads (written last) gets
    the short name; the others go, and the backup holds every one."""
    name = f"{DATA}\\Outfits\\Virtual Families3.ldw.dat"
    write(save / name, b"older", T1)
    write(own(save, "Outfits", 3), b"newest", T3)
    write(shorts(save, name), b"other bytes", T2)
    result = short_names.move(save, processes=Closed(), now=NOW)
    assert shorts(save, name).read_bytes() == b"newest"
    assert not (save / name).exists() and not own(save, "Outfits", 3).exists()
    assert {str(p) for p in result.set_aside} == {name, str(layout.short(name))}
    kept = save_backup.backup_contents(result.backup)
    assert {lp.long_path(kept[k]).read_bytes() for k in kept if k.name.startswith(("Virtual Families3.ldw.dat", "Outfits"))
            and "Outfits" in str(k)} == {b"older", b"newest", b"other bytes"}


def test_the_short_one_written_last_stays(save):
    name = f"{DATA}\\Slot 3.ini"
    write(shorts(save, name), b"newer settings", T3)
    result = short_names.move(save, processes=Closed(), now=NOW)
    assert shorts(save, name).read_bytes() == b"newer settings" and not (save / name).exists()
    assert Path(name) in result.set_aside


def test_a_running_game_or_an_old_dll_moves_nothing(save, tmp_path):
    before = everything(save)
    with pytest.raises(short_names.Refused, match="is running"):
        short_names.move(save, processes=Closed(running=[1]))
    started = []
    with pytest.raises(short_names.Refused, match="is running"):         # started while the backup was made
        controller = Closed(on_find=lambda: started.append(1) or setattr(controller, "running", [1] * (len(started) > 1)))
        short_names.move(save, processes=controller, now=NOW)
    assert everything(save) == before and not layout.in_use(save)


def installed(place: Path, *, marker: bool, dlls=("vf1fun.dll", "vf1logs.dll")) -> Path:
    files = place / vf1_save_folder.PATCHER_FILES_FOLDER
    files.mkdir(parents=True)
    (place / "Virtual Families - Modded.exe").write_bytes(b"MZ")
    for name in dlls:
        (files / name).write_bytes(b"\0" * 64 + (short_names.MARKER if marker else
                                                  b"Virtual Families 1 per-save routing, version 1") + b"\0")
    return place


def test_a_copy_with_older_dlls_that_shares_the_save_folder(save, tmp_path):
    """Two installed copies use this save folder and one was patched before the short names: nothing moves, and the
    reason names that copy. A copy that saves elsewhere never matters."""
    documents = save.parent.parent
    new = installed(tmp_path / "Games" / "New", marker=True)
    old = installed(tmp_path / "Games" / "Old", marker=False)
    other = installed(tmp_path / "Games" / "Other", marker=False)
    (other / "Virtual Families - Modded.exe").rename(other / "Another Game.exe")
    copies = short_names.installed_copies([str(new), str(tmp_path / "Games"), ""])
    assert set(copies) == {new, old, other}
    assert set(short_names.copies_using(save, copies, documents)) == {new, old}
    before = everything(save)
    with pytest.raises(short_names.Refused, match="Old uses this save folder too"):
        short_names.move(save, copies, Closed(), NOW, documents)
    assert everything(save) == before and not layout.in_use(save) and not (save / "Backups").exists()
    for dll in (old / vf1_save_folder.PATCHER_FILES_FOLDER).iterdir():
        dll.write_bytes(short_names.MARKER)
    assert short_names.move(save, copies, Closed(), NOW, documents).moved


def test_an_older_dll_that_wrote_after_the_move(save):
    """An older copy the patcher does not know wrote the longer place again: what it wrote last is what is read (and
    written) until the next move brings it over."""
    short_names.move(save, processes=Closed(), now=NOW)
    long = save / DATA / "Skin Tones" / "Virtual Families3.ldw.dat"
    write(long, b"written by an older DLL", T3)
    assert layout.route(long) == long
    result = short_names.move(save, processes=Closed(), now=datetime(2026, 12, 29, 11, 0, 0))
    assert shorts(save, f"{DATA}\\Skin Tones\\Virtual Families3.ldw.dat").read_bytes() == b"written by an older DLL"
    assert layout.route(long) == shorts(save, f"{DATA}\\Skin Tones\\Virtual Families3.ldw.dat") and not long.exists()
    assert len(result.moved) == 1


def test_a_locked_file_puts_everything_back(save):
    before = everything(save)
    locked = save / SAVES / "Save 3" / "Statistics" / "Family Statistics.txt"
    with open(locked, "rb"):                              # Python's open shares reading and writing, never deleting
        with pytest.raises(short_names.MoveError, match="Every file was put back"):
            short_names.move(save, processes=Closed(), now=NOW)
    assert everything(save) == before and not (save / SHORT).exists()
    assert short_names.move(save, processes=Closed(), now=NOW).moved


@pytest.mark.parametrize("at", ["a copy", "a deletion"])
def test_stopped_halfway_every_file_is_still_found(save, monkeypatch, at):
    """The computer turned off (nothing is put back): every file is read with its own bytes, and the next run ends the
    move."""
    before = everything(save)

    class PowerCut(BaseException):
        pass

    count = itertools.count()
    real = short_names._copy if at == "a copy" else short_names._delete

    def cut(*args):
        if next(count) == 7:
            raise PowerCut
        return real(*args)

    monkeypatch.setattr(short_names, "_copy" if at == "a copy" else "_delete", cut)
    with pytest.raises(PowerCut):
        short_names.move(save, processes=Closed(), now=NOW)
    monkeypatch.undo()
    for relative, (data, _when) in before.items():
        assert layout.route(save / relative).read_bytes() == data, relative
    short_names.move(save, processes=Closed(), now=datetime(2026, 12, 29, 12, 0, 0))
    assert everything(save) == {str(layout.short(k) or k): v for k, v in before.items()}


def test_a_link_on_the_way_leaves_those_files(save, junction, tmp_path):
    outside = tmp_path / "Outside"
    junction(save / SHORT / "Save 3", outside)
    result = short_names.move(save, processes=Closed(), now=NOW)
    assert not any(outside.iterdir())
    assert (save / DATA / "Slot 3.ini").is_file() and (save / SHORT / "Events" / "Written.dat").is_file()
    assert result.links and any("is a link" in line for line in result.log_lines())
    assert layout.route(save / DATA / "Slot 3.ini") == save / DATA / "Slot 3.ini"


@pytest.mark.parametrize("what", ["a file", "a link"])
def test_something_else_named_patcher(save, junction, tmp_path, what):
    if what == "a file":
        write(save / SHORT, b"mine")
    else:
        junction(save / SHORT, tmp_path / "Outside")
    before = everything(save)
    with pytest.raises(short_names.Refused, match="is a file or a link"):
        short_names.move(save, processes=Closed(), now=NOW)
    assert everything(save) == before


def test_vf1lasts_note_names_the_short_file(save, tmp_path):
    """vf1last.dll's note of a new family's fresh file (its whole path) follows the file; every other line stays."""
    dlls = tmp_path / "Game" / vf1_save_folder.PATCHER_FILES_FOLDER
    dlls.mkdir(parents=True)
    fresh = save / DATA / "Last Names" / "Virtual Families3.ldw.new-family-64.dat"
    elsewhere = "C:\\Other\\Virtual Families 1 Patcher Data\\Last Names\\Virtual Families3.ldw.new-family.dat"
    (dlls / vf1_last_names.NOTE).write_bytes(f"{elsewhere}\r\n{fresh}\r\n".encode("mbcs"))
    vf1_last_names.remember_dll_folders([dlls])
    try:
        short_names.move(save, processes=Closed(), now=NOW)
    finally:
        vf1_last_names.remember_dll_folders([])
    assert (dlls / vf1_last_names.NOTE).read_bytes().decode("mbcs").split("\r\n") \
        == [elsewhere, str(save / SHORT / "Save 3" / "Last Names.new-family-64.dat"), ""]


def test_a_backup_from_before_is_restored_into_the_short_names(save):
    """A backup with the long names (an old name of its own too) is listed, and restoring it writes the short names."""
    before = everything(save)
    old = save_backup.copy_save_folder(save, NOW, suffix=save_backup.BEFORE_COPY).backup_folder
    old = old.rename(old.with_name(f"Backup {STAMP} (before copy)"))
    short_names.move(save, processes=Closed(), now=datetime(2026, 12, 29, 12, 0, 0))
    write(save / SHORT / "Save 3" / "Settings.ini", b"changed since", T3)
    assert old in [b.path for b in save_backup.list_backups(save)]
    save_backup.restore_backup(save, old, processes=Closed())
    after = everything(save)
    assert {k: v[0] for k, v in after.items()} == {str(layout.short(k) or k): v[0] for k, v in before.items()}


def test_a_new_save_folder_starts_with_the_short_names(tmp_path):
    (tmp_path / "Documents").mkdir()
    folder = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    result = short_names.when_patching(folder, [], Closed(), tmp_path / "Documents")
    assert result.turned_on and layout.in_use(folder) and not result.moved
    assert not short_names.when_patching(folder, [], Closed(), tmp_path / "Documents").turned_on


def test_a_deep_save_folder_whose_old_names_passed_260(harness, tmp_path):
    """"Path too long" errors: the old names pass Windows' limit in a deep save folder, the short ones,
    their helpers and a backup's do not; the move works there."""
    deep = tmp_path
    while len(str(deep)) < 150:
        deep = deep / ("d" * 20)
    save = deep / "x"
    long = f"{SAVES}\\Save 3\\Data\\Family Tree\\Virtual Families 1 Family Tree Edits - Save 3.json"
    write(save / "Virtual Families3.ldw", b"the save")
    write(save / long, b"edits")
    backup = f"{save_backup.BACKUPS_FOLDER}\\Backup {STAMP} (before speed change)\\{long}"
    assert len(str(save / long)) > 230 and len(str(save / backup)) > 260
    result = short_names.move(save, processes=Closed(), now=NOW)
    assert shorts(save, long).read_bytes() == b"edits"
    short = shorts(save, long)
    assert len(str(short)) < 260 and len(str(result.backup / layout.short(long))) < 260
    assert max(len(str(save / n)) for n in live_names()) < 260
