"""Custom Save Folder: a switch copies EVERY file the game and the patcher keep for a copy, and Copy Everything Here
Now copies again (the owner, 2026-12-12: "how about existing files and backups and everythng? i want that too!").

The Virtual Villagers patcher's tests/test_save_folder.py InventoryTests, PreviousRootTests and CopyNowTests
(laptop/custom-save-folder, f076ac283), with this game's places: one test per location of
vf1_save_folder.inventory, and one per rule (identical files skipped, one question, backups first, the choice file
last with previous=, nothing moved or deleted, the button). Everything runs in tmp_path; no game is started."""
import datetime
import gc
from pathlib import Path
from unittest import mock

import pytest

import vf1_save_backup
import vf1_save_folder as sf
import vf1_save_folder_window as window

GAME = "Virtual Families - Modded 1"
EXE = "Virtual Families - Modded 1.5.exe"     # the game cuts at the first dot; older builds of the patcher at the last
TWIN = "Virtual Families - Modded 1.5"
DATA = "Virtual Families 1 Patcher Data"
SAVES = "Virtual Families 1 Patcher"


@pytest.fixture(autouse=True)
def _no_remembered_roots():
    sf.remember_roots([])
    yield
    sf.remember_roots([])


def _tree(base: Path, files: dict[str, bytes]) -> None:
    for relative, data in files.items():
        path = base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _snapshot(base: Path) -> dict[str, bytes]:
    return {str(p.relative_to(base)): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()}


class Places:
    """Documents\\LDW holding the copy in use, a new save root, and the copy's executable."""

    def __init__(self, tmp_path: Path) -> None:
        self.base = tmp_path
        self.documents = tmp_path / "Documents"
        self.ldw = self.documents / "LDW"
        self.new_root = tmp_path / "D" / "My Saves"
        self.new_ldw = self.new_root / "LDW"
        self.exe = tmp_path / "Game" / EXE
        self.source = self.ldw / GAME
        self.destination = self.new_ldw / GAME

    def plan(self, **kwargs) -> sf.SwitchPlan:
        return sf.plan_switch(self.source, self.destination, exe=self.exe, **kwargs)

    def assert_copied(self, files: dict[str, bytes]) -> None:
        """Planned, copied in the same layout under the new LDW, verified, and the originals untouched."""
        _tree(self.ldw, files)
        plan = self.plan()
        wanted = {k.replace("/", "\\").casefold() for k in files}
        assert wanted <= {str(p).casefold() for p in plan.files}, (wanted, plan.files)
        sf.apply_switch(plan)
        for relative, data in files.items():
            assert (self.new_ldw / relative).read_bytes() == data, relative
            assert (self.ldw / relative).read_bytes() == data, relative


@pytest.fixture
def places(tmp_path) -> Places:
    return Places(tmp_path)


# ---------------------------------------------------------------------------
# The inventory: one test per location
# ---------------------------------------------------------------------------

def test_the_saves_their_older_generations_the_options_file_and_the_games_log(places):
    places.assert_copied({f"{GAME}/Virtual Families1.ldw": b"slot 1",
                          f"{GAME}/Virtual Families21.ldw": b"slot 1's older copy (slot + 20)",
                          f"{GAME}/Virtual Families41.ldw": b"the older generation (slot + 40)",
                          f"{GAME}/Virtual Families0.ldw": b"the slots' names and in-use flags",
                          f"{GAME}/ldwLog.txt": b"the game's log"})


def test_the_patcher_data_folder(places):
    places.assert_copied({f"{GAME}/{DATA}/Slot 1.ini": b"village state",
                          f"{GAME}/{DATA}/Children/Virtual Families1.ldw.dat": b"children",
                          f"{GAME}/{DATA}/Revive/Virtual Families1.ldw.dat": b"revive",
                          f"{GAME}/{DATA}/Skin Tones/Virtual Families1.ldw.dat": b"skin tones",
                          f"{GAME}/{DATA}/Last Names/Virtual Families1.ldw.dat": b"last names",
                          f"{GAME}/{DATA}/Names/Virtual Families1.ldw.txt": b"long names",
                          f"{GAME}/{DATA}/Item Slots/Virtual Families1.ldw.dat": b"item slots",
                          f"{GAME}/{DATA}/Time Skip/Virtual Families1.ldw.dat": b"time skip"})


def test_each_saves_logs_statistics_data_and_family_tree(places):
    save = f"{GAME}/{SAVES}/Save 1"
    places.assert_copied({f"{save}/Logs/Family History/Family History 1.txt": b"history",
                          f"{save}/Statistics/Family Statistics.txt": b"statistics",
                          f"{save}/Statistics/Family Statistics.dat": b"whose statistics",
                          f"{save}/Data/Original Looks/Original Looks - Save 1.dat": b"looks",
                          f"{save}/Data/Gender Presentation/Gender Presentation - Save 1.dat": b"presentation",
                          f"{save}/Data/Head Look/Head Look - Save 1.dat": b"head look",
                          f"{save}/Family Tree/Family Tree.png": b"the tree's page",
                          f"{save}/Backups/Family History 1.txt": b"the log's own backup"})


def test_back_up_saves_backups_and_the_tools_replaced_folders(places):
    places.assert_copied({f"{GAME}/Backups/Backup 2026-12-01 12-00-00/Virtual Families1.ldw": b"a backup",
                          f"{GAME}/Backups/Backup 2026-12-02 08-00-00 (before repair)/{DATA}/Slot 1.ini": b"x",
                          f"{GAME}/Backups/Replaced by copy 2026-12-03 09-00-00 - Save 2 - Smith/"
                          "Virtual Families2.ldw": b"replaced"})


def test_anything_else_in_the_save_folder(places):
    places.assert_copied({f"{GAME}/a note the player kept.txt": b"note",
                          f"{GAME}/Some Folder/deeper/file.bin": b"\x00\x01"})


def test_the_folder_older_builds_named_up_to_the_last_dot(places):
    assert sf.last_dot_name(places.exe) == TWIN and sf.exe_stem(places.exe) == GAME
    places.assert_copied({f"{TWIN}/{DATA}/Slot 1.ini": b"older village state",
                          f"{TWIN}/{DATA}/Item Slots/Virtual Families1.ldw.dat": b"older item slots"})


def test_no_last_dot_folder_when_the_name_has_one_dot(places):
    places.exe = places.base / "Game" / "Virtual Families - Modded.exe"
    places.source = places.ldw / "Virtual Families - Modded"
    places.destination = places.new_ldw / "Virtual Families - Modded"
    _tree(places.ldw, {"Virtual Families - Modded/Virtual Families1.ldw": b"slot"})
    assert [str(p) for p in places.plan().files] == ["Virtual Families - Modded\\Virtual Families1.ldw"]


def test_earlier_save_folder_backups_here_in_documents_and_every_remembered_root(places):
    elsewhere = places.base / "E" / "Older Root"
    _tree(elsewhere / "LDW" / sf.BACKUPS, {f"{GAME} 2026-11-01 08-00 (2)/{GAME}/Virtual Families1.ldw": b"older"})
    # The root in use here is Documents; the copy's own earlier backups sit beside the save folder.
    places.assert_copied({f"{sf.BACKUPS}/{GAME} 2026-12-01 10-00/{GAME}/Virtual Families1.ldw": b"earlier"})
    plan = places.plan(other_roots=[places.documents, elsewhere])
    sf.apply_switch(plan)
    assert (places.new_ldw / sf.BACKUPS / f"{GAME} 2026-11-01 08-00 (2)" / GAME / "Virtual Families1.ldw"
            ).read_bytes() == b"older"
    assert (elsewhere / "LDW" / sf.BACKUPS / f"{GAME} 2026-11-01 08-00 (2)" / GAME / "Virtual Families1.ldw"
            ).read_bytes() == b"older"


def test_the_window_looks_in_documents_and_the_remembered_roots(places):
    sf.remember_roots([str(places.base / "E")])
    assert window.known_roots(places.documents) == [places.documents, places.base / "E"]
    assert window.known_roots(None) == [places.base / "E"]


def test_nothing_of_another_copy_or_game_and_nothing_beside_the_exe_or_the_patcher(places):
    _tree(places.ldw, {f"{GAME}/Virtual Families1.ldw": b"ours",
                       "Virtual Families/Virtual Families1.ldw": b"the unpatched game's",
                       "Virtual Families - Modded 2/Virtual Families1.ldw": b"another copy",
                       f"{sf.BACKUPS}/Virtual Families - Modded 2 2026-12-01 10-00/x.ldw": b"another copy's",
                       f"{sf.BACKUPS}/{GAME} notes/x.txt": b"not a backup name"})
    _tree(places.exe.parent, {f"{sf.PATCHER_FILES_FOLDER}/{sf.CHOICE_FILE}": b"stays",
                              f"{sf.PATCHER_FILES_FOLDER}/settings.ini": b"stays",
                              f"{sf.PATCHER_FILES_FOLDER}/My Pictures/installed.json": b"stays"})
    _tree(places.base / "Patcher", {"My Pictures/Images/MapX0Y0.jpg": b"stays",
                                    "Custom Events/Mine.txt": b"stays",
                                    "Picture Studio Pictures/a.png": b"stays"})
    _tree(places.documents, {"Pictures/a picture the player saved.png": b"stays"})
    assert [str(p) for p in places.plan().files] == [f"{GAME}\\Virtual Families1.ldw"]


def test_a_file_found_twice_is_copied_once_from_the_ldw_in_use(places):
    name = f"{sf.BACKUPS}/{GAME} 2026-12-01 10-00/{GAME}/Virtual Families1.ldw"
    elsewhere = places.base / "E"
    _tree(places.ldw, {name: b"from the folder in use"})
    _tree(elsewhere / "LDW", {name: b"from elsewhere"})
    plan = places.plan(other_roots=[elsewhere])
    assert len(plan.files) == 1
    sf.apply_switch(plan)
    assert (places.new_ldw / name).read_bytes() == b"from the folder in use"


# ---------------------------------------------------------------------------
# The rules
# ---------------------------------------------------------------------------

def test_identical_files_already_there_are_neither_asked_about_nor_copied(places):
    files = {f"{GAME}/Virtual Families1.ldw": b"slot 1", f"{GAME}/ldwLog.txt": b"log",
             f"{TWIN}/{DATA}/Slot 1.ini": b"older"}
    places.assert_copied(files)
    again = places.plan()
    assert (again.files, again.clashes) == ([], [])
    assert len(again.same) == 3
    lines: list[str] = []
    result = sf.apply_switch(again, log=lines.extend)
    assert (result.copied, len(result.same), result.backup) == ([], 3, None)
    assert not (places.new_ldw / sf.BACKUPS).exists()
    assert "3 already there and identical" in lines[0]


def test_a_different_file_in_any_location_is_in_the_one_question(places):
    _tree(places.ldw, {f"{TWIN}/{DATA}/Slot 1.ini": b"ours", f"{GAME}/Backups/Backup 1/Virtual Families1.ldw": b"o",
                       f"{GAME}/Virtual Families1.ldw": b"ours", f"{GAME}/ldwLog.txt": b"same"})
    _tree(places.new_ldw, {f"{TWIN}/{DATA}/Slot 1.ini": b"theirs", f"{GAME}/Backups/Backup 1/Virtual Families1.ldw":
                           b"t", f"{GAME}/Virtual Families1.ldw": b"theirs", f"{GAME}/ldwLog.txt": b"same"})
    plan = places.plan()
    assert len(plan.clashes) == 3 and [str(p) for p in plan.same] == [f"{GAME}\\ldwLog.txt"]
    lines = sf.clash_lines(plan)
    assert sorted(line.split(":")[0] for line in lines) == sorted([f"{TWIN}\\ (1 file)", "Backups\\ (1 file)",
                                                                   "Virtual Families1.ldw"])


def test_different_files_are_backed_up_first_in_the_ldw_layout(places):
    now = datetime.datetime(2026, 12, 12, 9, 5)
    _tree(places.ldw, {f"{GAME}/Virtual Families1.ldw": b"in use", f"{TWIN}/{DATA}/Slot 1.ini": b"in use"})
    _tree(places.new_ldw, {f"{GAME}/Virtual Families1.ldw": b"already there",
                           f"{TWIN}/{DATA}/Slot 1.ini": b"already there"})
    for keep, expected in ((sf.KEEP_EXISTING, b"already there"), (sf.KEEP_COPIED, b"in use")):
        plan = places.plan(now=now)
        result = sf.apply_switch(plan, keep)
        assert result.backup == plan.backup and plan.backup.parent == places.new_ldw / sf.BACKUPS
        assert (plan.backup / GAME / "Virtual Families1.ldw").read_bytes() == b"already there"
        assert (plan.backup / TWIN / DATA / "Slot 1.ini").read_bytes() == b"already there"
        assert (places.new_ldw / GAME / "Virtual Families1.ldw").read_bytes() == expected
    # A second backup in the same minute gets its own folder.
    assert sorted(p.name for p in (places.new_ldw / sf.BACKUPS).iterdir()) == [f"{GAME} 2026-12-12 09-05",
                                                                                f"{GAME} 2026-12-12 09-05 (2)"]


def test_the_new_backup_never_takes_the_name_of_one_being_copied(places):
    now = datetime.datetime(2026, 12, 11, 9, 5)
    _tree(places.ldw, {f"{sf.BACKUPS}/{GAME} 2026-12-11 09-05/{GAME}/Virtual Families1.ldw": b"earlier",
                       f"{GAME}/Virtual Families1.ldw": b"in use"})
    _tree(places.destination, {"Virtual Families1.ldw": b"already there"})
    plan = places.plan(now=now)
    assert plan.backup.name == f"{GAME} 2026-12-11 09-05 (2)"
    sf.apply_switch(plan)
    assert (plan.backup / GAME / "Virtual Families1.ldw").read_bytes() == b"already there"
    assert (places.new_ldw / sf.BACKUPS / f"{GAME} 2026-12-11 09-05" / GAME / "Virtual Families1.ldw"
            ).read_bytes() == b"earlier"


def test_a_failed_copy_from_another_root_stops_and_moves_nothing(places, monkeypatch):
    elsewhere = places.base / "E"
    _tree(places.ldw, {f"{GAME}/Virtual Families1.ldw": b"in use"})
    _tree(elsewhere / "LDW", {f"{sf.BACKUPS}/{GAME} 2026-12-01 10-00/x.ldw": b"older"})
    before = _snapshot(places.base)
    real = sf._copy_verified

    def fail_on_backups(source, destination):
        if sf.BACKUPS in Path(source).parts:
            raise OSError("disk full")
        real(source, destination)

    monkeypatch.setattr(sf, "_copy_verified", fail_on_backups)
    with pytest.raises(sf.SwitchError) as caught:
        sf.apply_switch(places.plan(other_roots=[elsewhere]))
    assert "NOT changed" in str(caught.value)
    after = _snapshot(places.base)
    assert {k: v for k, v in after.items() if k in before} == before      # nothing moved, deleted or changed


# ---------------------------------------------------------------------------
# previous= in the choice file
# ---------------------------------------------------------------------------

def test_previous_round_trips_and_the_default_has_none(tmp_path):
    folder = tmp_path / sf.PATCHER_FILES_FOLDER
    exe = tmp_path / "Virtual Families - Modded.exe"
    sf.write_choice(folder, tmp_path / "New", previous=str(tmp_path / "Old"))
    assert sf.read_choice(exe).previous == str(tmp_path / "Old")
    assert sf.read_choice(exe).root == tmp_path / "New"
    sf.write_choice(folder, None, previous="")
    assert sf.read_choice(exe) == sf.Choice(None, previous="")
    sf.write_choice(folder, None)
    assert sf.read_choice(exe) == sf.Choice(None)
    assert "previous" not in sf.choice_text(None)


def test_a_previous_line_that_is_not_a_folder_is_not_known():
    choice = sf.parse_choice(b"version=1\nfolder=\nprevious=relative\\path\n")
    assert choice.usable and choice.previous is None


def test_the_companion_ignores_the_previous_line():
    """The patcher records the save root used before a switch (previous=); the companion (the Virtual Villagers
    patcher's save_root.h, byte for byte) reads only version= and folder= and ignores every other key."""
    header = (Path(__file__).resolve().parents[1] / "native" / "vvfp_save_folder" / "save_root.h").read_text(
        encoding="utf-8")
    assert "Any other key is for a later version of this file and is ignored." in header
    assert "previous" not in header
    assert "\nprevious=D:\\Old\n" in sf.choice_text("E:\\New", previous="D:\\Old")


# ---------------------------------------------------------------------------
# The window: a switch, and Copy Everything Here Now
# ---------------------------------------------------------------------------

class Copy:
    """A patched copy whose game saves in Documents, with the window's dialogs and process checks stubbed."""

    def __init__(self, tmp_path: Path, monkeypatch) -> None:
        self.exe = tmp_path / "Game" / EXE
        (self.exe.parent / sf.PATCHER_FILES_FOLDER).mkdir(parents=True)
        self.exe.write_bytes(b"MZ")
        (self.exe.parent / sf.PATCHER_FILES_FOLDER / sf.COMPANION).write_bytes(b"MZ")
        self.documents = tmp_path / "Documents"
        self.old = self.documents / "LDW" / GAME
        _tree(self.old, {"Virtual Families1.ldw": b"in use", f"{DATA}/Slot 1.ini": b"state"})
        _tree(self.documents / "LDW", {f"{TWIN}/{DATA}/Slot 1.ini": b"older"})
        self.root = tmp_path / "Picked"
        self.new = self.root / "LDW" / GAME
        self.choice_file = self.exe.parent / sf.PATCHER_FILES_FOLDER / sf.CHOICE_FILE
        self.info = mock.Mock()
        self.error = mock.Mock()
        monkeypatch.setattr(sf, "documents_folder", lambda: self.documents)
        monkeypatch.setattr(window, "game_running", lambda exe: False)
        monkeypatch.setattr(vf1_save_backup, "running_game_count", lambda folder, processes=None: 0)
        monkeypatch.setattr(window.messagebox, "showinfo", self.info)
        monkeypatch.setattr(window.messagebox, "showerror", self.error)
        monkeypatch.setattr(window.messagebox, "askokcancel", lambda *a, **k: True)
        monkeypatch.setattr(window.messagebox, "askyesnocancel",
                            mock.Mock(side_effect=AssertionError("an unexpected question")))

    def log(self) -> str:
        return (self.exe.parent / sf.PATCHER_FILES_FOLDER / sf.SWITCH_LOG).read_text(encoding="utf-8")


@pytest.fixture
def copy(tmp_path, monkeypatch) -> Copy:
    return Copy(tmp_path, monkeypatch)


def test_a_switch_copies_everything_and_writes_the_choice_last_with_previous(copy, monkeypatch):
    events: list[str] = []
    real_copy, real_write = sf._copy_verified, sf.write_choice
    monkeypatch.setattr(sf, "_copy_verified", lambda s, d: (events.append("copy"), real_copy(s, d))[1])
    monkeypatch.setattr(sf, "write_choice", lambda *a, **k: (events.append("choice"), real_write(*a, **k))[1])
    before = _snapshot(copy.documents)
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert events == ["copy"] * 3 + ["choice"]
    assert (copy.new / "Virtual Families1.ldw").read_bytes() == b"in use"
    assert (copy.root / "LDW" / TWIN / DATA / "Slot 1.ini").read_bytes() == b"older"
    assert _snapshot(copy.documents) == before                        # copied, never moved or deleted
    assert sf.read_choice(copy.exe) == sf.Choice(copy.root, previous="")
    assert "previous=\n" in copy.choice_file.read_text(encoding="utf-8")
    assert "Copied and verified 3 file(s)" in copy.log()
    assert "Copied and checked 3 files" in copy.info.call_args.args[1]
    # And back to Documents: previous= is now the picked root.
    assert window.change(None, copy.exe, None, lambda root: None)
    assert sf.read_choice(copy.exe) == sf.Choice(None, previous=str(copy.root))


def test_a_switch_with_identical_files_there_asks_nothing(copy):
    _tree(copy.new, {"Virtual Families1.ldw": b"in use"})
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert not (copy.root / "LDW" / sf.BACKUPS).exists()
    assert "1 file was already there, identical." in copy.info.call_args.args[1]


def test_a_switch_asks_once_backs_up_first_and_cancel_switches_nothing(copy, monkeypatch):
    _tree(copy.new, {"Virtual Families1.ldw": b"already there", f"{DATA}/Slot 1.ini": b"theirs"})
    asked = mock.Mock(return_value=None)
    monkeypatch.setattr(window.messagebox, "askyesnocancel", asked)
    assert not window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert asked.call_count == 1 and "Cancel: switch nothing." in asked.call_args.args[1]
    assert not copy.choice_file.exists()
    assert not (copy.root / "LDW" / TWIN).exists()
    asked.return_value = True
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert asked.call_count == 2
    backups = list((copy.root / "LDW" / sf.BACKUPS).iterdir())
    assert len(backups) == 1
    assert (backups[0] / GAME / "Virtual Families1.ldw").read_bytes() == b"already there"
    assert (copy.new / "Virtual Families1.ldw").read_bytes() == b"in use"


def test_a_failed_switch_writes_no_choice(copy, monkeypatch):
    def fail(_source, _destination):
        raise OSError("disk full")

    monkeypatch.setattr(sf, "_copy_verified", fail)
    assert not window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert not copy.choice_file.exists()
    assert "NOT changed" in copy.error.call_args.args[1]


@pytest.fixture
def switched(copy) -> Copy:
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)
    copy.choice = copy.choice_file.read_bytes()
    return copy


def test_copy_now_copies_files_made_in_the_old_folder_later_and_switches_nothing(switched):
    _tree(switched.old, {"Virtual Families2.ldw": b"made later",
                         f"{SAVES}/Save 2/Logs/Family History/Family History 1.txt": b"later"})
    before = _snapshot(switched.documents)
    assert window.copy_now(None, switched.exe)
    assert (switched.new / "Virtual Families2.ldw").read_bytes() == b"made later"
    assert (switched.new / SAVES / "Save 2" / "Logs" / "Family History" / "Family History 1.txt").read_bytes() == b"later"
    assert switched.choice_file.read_bytes() == switched.choice      # the choice file is not touched
    assert _snapshot(switched.documents) == before                    # nothing moved or deleted
    assert "Copied and checked 2 files" in switched.info.call_args.args[1]
    assert "3 files were already here, identical." in switched.info.call_args.args[1]
    assert "Copy Everything Here Now: Copied and verified 2 file(s)" in switched.log()


def test_copy_now_a_second_time_finds_everything_already_here(switched):
    assert not window.copy_now(None, switched.exe)
    assert "already here" in switched.info.call_args.args[1]
    assert "nothing new (3 file(s) already here, identical)" in switched.log()


def test_copy_now_asks_once_and_cancel_copies_nothing(switched, monkeypatch):
    (switched.old / "Virtual Families1.ldw").write_bytes(b"played on in the old folder")
    _tree(switched.old, {"Virtual Families3.ldw": b"new"})
    asked = mock.Mock(return_value=None)
    monkeypatch.setattr(window.messagebox, "askyesnocancel", asked)
    assert not window.copy_now(None, switched.exe)
    assert asked.call_count == 1 and "Cancel: copy nothing." in asked.call_args.args[1]
    assert not (switched.new / "Virtual Families3.ldw").exists()
    assert "cancelled" in switched.log()
    asked.return_value = False                                         # keep the ones already here
    assert window.copy_now(None, switched.exe)
    assert (switched.new / "Virtual Families1.ldw").read_bytes() == b"in use"
    assert (switched.new / "Virtual Families3.ldw").read_bytes() == b"new"
    backups = list((switched.root / "LDW" / sf.BACKUPS).iterdir())
    assert (backups[0] / GAME / "Virtual Families1.ldw").read_bytes() == b"in use"
    assert (switched.old / "Virtual Families1.ldw").read_bytes() == b"played on in the old folder"


def test_copy_now_from_a_choice_made_before_previous_was_recorded_uses_documents(switched):
    sf.write_choice(switched.exe.parent / sf.PATCHER_FILES_FOLDER, switched.root)
    _tree(switched.old, {"Virtual Families4.ldw": b"later"})
    assert window.copy_now(None, switched.exe)
    assert (switched.new / "Virtual Families4.ldw").read_bytes() == b"later"


def test_copy_now_with_no_earlier_folder_has_nothing_to_copy(switched):
    sf.write_choice(switched.exe.parent / sf.PATCHER_FILES_FOLDER, None)
    assert not window.copy_now(None, switched.exe)
    assert "No earlier save folder" in switched.info.call_args.args[1]


def test_copy_now_refuses_while_the_game_runs(switched, monkeypatch):
    _tree(switched.old, {"Virtual Families2.ldw": b"made later"})
    monkeypatch.setattr(window, "game_running", lambda exe: True)
    assert not window.copy_now(None, switched.exe)
    assert not (switched.new / "Virtual Families2.ldw").exists()
    assert "Close the game first" in switched.error.call_args.args[1]


def test_copy_now_refuses_an_unreadable_choice(switched):
    switched.choice_file.write_bytes(b"version=9\nfolder=\n")
    assert not window.copy_now(None, switched.exe)
    assert "cannot be read" in switched.error.call_args.args[1]


@pytest.fixture(scope="module")
def tk_root():
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


def _buttons(widget) -> list:
    found = []
    for child in widget.winfo_children():
        if child.winfo_class() == "TButton":
            found.append(child)
        found.extend(_buttons(child))
    return found


def test_the_window_has_the_button_and_it_runs_copy_now_for_the_copy(tk_root, tmp_path, monkeypatch):
    exe = tmp_path / "Game" / EXE
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    monkeypatch.setattr(sf, "documents_folder", lambda: tmp_path / "Documents")
    calls = []
    monkeypatch.setattr(window, "copy_now", lambda app, path: calls.append(path) or False)
    dialog = window.open_save_folder(tk_root, exe)
    button = None
    try:
        dialog.update_idletasks()
        button = next(b for b in _buttons(dialog) if b.cget("text") == window.COPY_NOW)
        button.invoke()
        assert calls == [exe]
        # The text fits: the whole label shows, and the row of buttons fits a 1024-pixel-wide screen.
        assert button.winfo_reqwidth() >= tk_root.tk.call("font", "measure", "TkDefaultFont", window.COPY_NOW)
        assert button.master.winfo_reqwidth() <= 1024 - 32
    finally:
        dialog.destroy()
        dialog.__dict__.pop("_vf1_exe_var", None)       # let its StringVar go while Tk is still running
        del dialog, button
        gc.collect()


def test_the_new_lines_are_in_the_translation_template():
    """The button, the question's Cancel, the results and the intro go through the window-text lookup
    (vf1_window_text); each is a row of the template, data/vf1_window_strings.json."""
    import json
    rows = json.loads((Path(__file__).resolve().parents[1] / "data" / "vf1_window_strings.json")
                      .read_text(encoding="utf-8"))["strings"]
    names = {row["name"]: row["english"] for row in rows}
    assert names["save_folder.copy_now"] == window.COPY_NOW == "Copy Everything Here Now"
    for name in ("save_folder.copy_now_cancel", "save_folder.copy_now_copied", "save_folder.copy_now_nothing_new",
                 "save_folder.copy_now_no_earlier", "save_folder.copy_now_close_game", "save_folder.copy_stopped",
                 "save_folder.copied_everything", "save_folder.same_there", "save_folder.same_here"):
        assert name in names, name
    # The intro is long, so the template holds it in parts (vf1_window_text.part_names).
    assert any("Copy Everything Here Now copies again" in english for name, english in names.items()
               if name.startswith("save_folder.intro"))
