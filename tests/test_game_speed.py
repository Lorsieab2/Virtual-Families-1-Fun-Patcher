"""Game Speed (patcher/vf1_game_speed.py).

Every test works on copies: the real-save fixtures (tests/fixtures/vf1_saves, rebuilt in tmp_path) or a copy of the
owner's saved copies (only read), with a fake process list and a fixed clock. No real save, game or process is touched.
"""
import json
import shutil
import struct
from datetime import datetime
from pathlib import Path

import pytest

import make_vf1_save_fixtures as fx
import vf1_game_speed as gs
import vf1_save as vs
import vf1_save_backup as sb
from conftest import SAVECOPIES

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "vf1_saves"
NOW = datetime(2026, 10, 25, 9, 0, 0)


class Processes:
    def __init__(self, *answers):
        self.answers = list(answers) or [[]]
        self.calls = 0

    def find(self, exe_name):
        self.calls += 1
        return self.answers[min(self.calls - 1, len(self.answers) - 1)]


def fixture(name: str) -> bytes:
    return fx.rebuild(json.loads((FIXTURES / f"{name}.json").read_text("utf-8")))


PAUSED_SAVE = "generation6_left_home"     # 24-byte header, gs 1009, clock 0 / 10
NORMAL_SAVE = "pregnant_unborn_baby"      # 24-byte header, gs 10, clock 10
LEGACY_PAUSED = "legacy_header_v3f0"      # 12-byte header, paused
LEGACY_NORMAL = "parents_died_old_age"    # 12-byte header, normal


def unix_after(data: bytes, seconds: int) -> int:
    """A wall-clock time ``seconds`` after the save was written."""
    header = vs.parse_header(data)
    return header.epoch + gs.read_state(data).saved_at + seconds


@pytest.fixture
def folder(tmp_path):
    save = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    save.mkdir(parents=True)
    (save / "Virtual Families1.ldw").write_bytes(fixture(PAUSED_SAVE))
    (save / "Virtual Families2.ldw").write_bytes(fixture(NORMAL_SAVE))
    (save / "Virtual Families21.ldw").write_bytes(fixture(PAUSED_SAVE))
    (save / "Virtual Families0.ldw").write_bytes(b"options")
    return save


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER not in p.relative_to(folder).parts}


# ------------------------------------------------------------------ reading


def test_the_fixtures_read_as_the_game_stores_them():
    assert gs.read_state(fixture(PAUSED_SAVE)).label == "Paused"
    assert gs.read_state(fixture(NORMAL_SAVE)).label == "Normal"
    assert gs.read_state(fixture(LEGACY_PAUSED)).label == "Paused"
    assert gs.read_state(fixture(LEGACY_NORMAL)).label == "Normal"
    assert gs.read_state(b"ldwg nonsense") is None


def test_other_values_are_shown_raw_and_refused(folder):
    data = bytearray(fixture(NORMAL_SAVE))
    at = gs._layout(bytes(data))
    struct.pack_into("<i", data, at.option, 5)                 # a patcher speed
    (folder / "Virtual Families3.ldw").write_bytes(bytes(data))
    info = {s.slot: s for s in gs.read_slots(folder)}
    assert info[3].label.endswith("other (speed value 5, clock speed 10)") and info[3].problem
    assert info[1].label.endswith("- Paused") and info[1].problem is None
    assert info[2].label.endswith("- Normal") and info[2].problem is None
    assert info[4].problem == "This slot has no family."
    with pytest.raises(gs.SpeedError, match="other"):
        gs.changed_bytes(bytes(data), gs.PAUSED)
    struct.pack_into("<i", data, at.option, 10)
    struct.pack_into("<i", data, at.clock, 0)                  # option 10 but a stopped clock
    assert gs.read_state(bytes(data)).kind == "other"


@pytest.mark.parametrize("value,name", [(20, "Slow"), (5, "Fast"), (2, "5x"), (1, "10x")])
def test_a_time_controls_speed_is_named_in_words_and_never_offered(folder, value, name):
    """Time Controls never keeps these in a save (it saves and loads them as Normal), so none is a target."""
    data = bytearray(fixture(NORMAL_SAVE))
    at = gs._layout(bytes(data))
    struct.pack_into("<i", data, at.option, value)             # what the v0.2.0 patcher could save
    struct.pack_into("<i", data, at.clock, value)
    state = gs.read_state(bytes(data))
    assert state.time_controls and state.kind == "other"
    assert state.label == f"{name} (a Time Controls speed)"
    (folder / "Virtual Families3.ldw").write_bytes(bytes(data))
    info = {s.slot: s for s in gs.read_slots(folder)}[3]
    assert info.label.endswith(f"- {name} (a Time Controls speed)")
    assert "comes back at Normal" in info.problem
    assert name not in gs.TARGETS
    for target in gs.TARGETS:
        with pytest.raises(gs.SpeedError, match="Time Controls speed"):
            gs.changed_bytes(bytes(data), target, unix_after(bytes(data), 60))
    with pytest.raises(gs.SpeedError, match="not a speed this tool sets"):
        gs.set_speed(folder, 3, name, Processes(), NOW)
    struct.pack_into("<i", data, at.clock, 10)                 # option and clock disagree: raw, as before
    assert gs.read_state(bytes(data)).label == f"other (speed value {value}, clock speed 10)"


@pytest.mark.parametrize("value", [20, 5, 2, 1])
def test_paused_from_a_time_controls_speed_is_paused_and_unpauses_to_normal(value):
    """999 + speed with a stopped clock: the patched game loads it as 1009, so its unpause gives Normal."""
    data = bytearray(fixture(PAUSED_SAVE))
    at = gs._layout(bytes(data))
    struct.pack_into("<i", data, at.option, 999 + value)
    struct.pack_into("<i", data, at.clock + 4, value)          # the clock's previous speed
    assert gs.read_state(bytes(data)).label == "Paused"
    out = gs.read_state(gs.changed_bytes(bytes(data), gs.NORMAL_NAME, unix_after(bytes(data), 60)))
    assert (out.option, out.clock_speed, out.clock_previous) == (10, 10, 0)


def test_a_round_trip_through_every_offered_speed_comes_back_with_no_jump():
    data = fixture(NORMAL_SAVE)
    paused = gs.changed_bytes(data, gs.PAUSED)
    unix = unix_after(paused, 0)
    normal = gs.changed_bytes(paused, gs.NORMAL_NAME, unix)
    again = gs.changed_bytes(normal, gs.PAUSED)
    seconds = vs.parse_save(data).time.seconds_at_save()
    for out, label in ((paused, "Paused"), (normal, "Normal"), (again, "Paused")):
        assert gs.read_state(out).label == label
        assert vs.parse_save(out).time.seconds_at_save() == seconds
        assert gs.only_speed_fields_differ(data, out)
    assert gs.TARGETS == ("Paused", "Normal")


# ------------------------------------------------------------------ the values written


@pytest.mark.parametrize("name", [NORMAL_SAVE, LEGACY_NORMAL])
def test_pause_writes_what_the_games_pause_writes(name):
    data = fixture(name)
    before = gs.read_state(data)
    out = gs.changed_bytes(data, gs.PAUSED)
    after = gs.read_state(out)
    # SetSpeed(999) at the save instant: banks Seconds(), stamps now, previous = 10, speed stored as 0; option += 999.
    assert (after.clock_speed, after.clock_previous, after.option) == (0, 10, 1009)
    assert after.changed_at == before.saved_at == after.saved_at
    assert after.banked == before.banked + (before.saved_at - before.changed_at)
    # The game clock reads the same on both sides of the change, so nothing jumps.
    assert vs.parse_save(out).time.seconds_at_save() == vs.parse_save(data).time.seconds_at_save()
    assert gs.only_speed_fields_differ(data, out)
    changed = [i for i in range(len(data)) if data[i] != out[i]]
    at = gs._layout(data)
    assert all(at.clock <= i < at.clock + 0x14 or at.option <= i < at.option + 4 for i in changed)


@pytest.mark.parametrize("name", [PAUSED_SAVE, LEGACY_PAUSED])
def test_unpause_writes_what_the_games_unpause_writes_now(name):
    data = fixture(name)
    before = gs.read_state(data)
    unix = unix_after(data, 3 * 86400)                        # three days after the save
    out = gs.changed_bytes(data, gs.NORMAL_NAME, unix)
    after = gs.read_state(out)
    now = before.saved_at + 3 * 86400
    assert (after.clock_speed, after.clock_previous, after.option) == (10, 0, 10)
    assert after.banked == before.banked                      # a stopped clock banks nothing
    assert after.changed_at == after.saved_at == now
    save = vs.parse_save(out)
    assert save.time.seconds_at_save() == vs.parse_save(data).time.seconds_at_save()
    at = gs._layout(data)
    for k, v in enumerate(vs.parse_save(data).villagers):
        rec = at.villagers + k * vs.VILLAGER_RECORD
        banked, stamp = struct.unpack_from("<II", out, rec + gs.REC_BANKED)
        old_banked, old_stamp = struct.unpack_from("<II", data, rec + gs.REC_BANKED)
        health, = struct.unpack_from("<i", data, rec + gs.REC_HEALTH)
        touched = data[rec] and not data[rec + 1] and health > 0 and old_stamp
        assert (banked, stamp) == ((0, now) if touched else (old_banked, old_stamp)), k
    assert any(data[at.villagers + k * vs.VILLAGER_RECORD] for k in range(30))
    assert gs.only_speed_fields_differ(data, out)


def test_unpause_refuses_a_clock_before_the_save_and_a_body_that_would_be_removed():
    data = fixture(PAUSED_SAVE)
    with pytest.raises(gs.SpeedError, match="clock is earlier"):
        gs.changed_bytes(data, gs.NORMAL_NAME, unix_after(data, -1))
    bad = bytearray(data)
    at = gs._layout(data)
    rec = at.villagers + 29 * vs.VILLAGER_RECORD
    bad[rec], bad[rec + 1] = 1, 0
    struct.pack_into("<I", bad, rec + gs.REC_STAMP, gs.read_state(data).saved_at)
    struct.pack_into("<i", bad, rec + gs.REC_HEALTH, 0)
    limit = 240 * 60 * 1009                                   # (now - stamp) / 60 / 1009 reaches 240
    gs.changed_bytes(bytes(bad), gs.NORMAL_NAME, unix_after(data, limit - 1))
    with pytest.raises(gs.SpeedError, match="taken away"):
        gs.changed_bytes(bytes(bad), gs.NORMAL_NAME, unix_after(data, limit))


def test_already_there_is_refused():
    with pytest.raises(gs.SpeedError, match="already paused"):
        gs.changed_bytes(fixture(PAUSED_SAVE), gs.PAUSED)
    with pytest.raises(gs.SpeedError, match="already at Normal"):
        gs.changed_bytes(fixture(NORMAL_SAVE), gs.NORMAL_NAME)
    with pytest.raises(gs.SpeedError):
        gs.changed_bytes(fixture(NORMAL_SAVE), "Fast")


def test_seconds_wrap_like_the_games_32_bit_add():
    state = gs.SpeedState(10, 10, 0, 5, 0xFFFFFFF0, 0x20)
    assert gs.seconds_at(state, 0x20) == (0xFFFFFFF0 + 0x1B) & 0xFFFFFFFF
    assert gs.seconds_at(gs.SpeedState(10, 10, 0, 50, 7, 10), 10) == 7    # now before the change: clamped


# ------------------------------------------------------------------ the safe write


def test_set_speed_backs_up_writes_only_the_slot_save_and_reads_it_back(folder):
    before = tree(folder)
    unix = unix_after(before["Virtual Families1.ldw"], 60)
    result = gs.set_speed(folder, 1, gs.NORMAL_NAME, Processes(), NOW, unix)
    after = tree(folder)
    assert result.before == "Paused" and result.after == "Normal"
    assert {k for k in after if after[k] != before.get(k)} == {"Virtual Families1.ldw"}
    assert gs.read_state(after["Virtual Families1.ldw"]).label == "Normal"
    backups = sb.list_backups(folder)
    assert len(backups) == 1 and backups[0].before_speed_change and "(before speed change)" in backups[0].label
    assert (backups[0].path / "Virtual Families1.ldw").read_bytes() == before["Virtual Families1.ldw"]
    assert not list(folder.glob("*.speed-tmp"))
    again = gs.set_speed(folder, 2, gs.PAUSED, Processes(), NOW)
    assert again.after == "Paused" and gs.read_state((folder / "Virtual Families2.ldw").read_bytes()).kind == "paused"


def test_a_speed_change_re_matches_the_slots_time_skip_file(folder):
    """Game Speed rewrites the save, so a time skip under way (vf1fun time_skip.inc: bound to the save's hash and size)
    is re-matched to the new bytes, and goes on at the next load."""
    from test_copy_slot import time_skip_file
    skips = folder / sb.PATCHER_DATA_FOLDER / "Time Skip"
    skips.mkdir(parents=True)
    before = (folder / "Virtual Families1.ldw").read_bytes()
    (skips / "Virtual Families1.ldw.dat").write_bytes(time_skip_file(before, 30, 2, True))
    two = time_skip_file((folder / "Virtual Families2.ldw").read_bytes(), 5, 1, True)
    (skips / "Virtual Families2.ldw.dat").write_bytes(two)
    gs.set_speed(folder, 1, gs.NORMAL_NAME, Processes(), NOW, unix_after(before, 60))
    after = (folder / "Virtual Families1.ldw").read_bytes()
    assert after != before
    assert (skips / "Virtual Families1.ldw.dat").read_bytes() == time_skip_file(after, 30, 2, True)
    assert (skips / "Virtual Families2.ldw.dat").read_bytes() == two


def test_a_speed_change_adds_one_record_to_the_slots_log_and_never_starts_one(folder):
    """The owner (2026-12-06): "everything is important and must be logged"."""
    log = folder / "Virtual Families 1 Patcher" / "Save 2" / "Logs" / "Family History" / "Family History 1.txt"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"Family: Smith (Save 2)\r\n")
    generation = vs.parse_save(fixture(NORMAL_SAVE)).generation
    gs.set_speed(folder, 2, gs.PAUSED, Processes(), NOW)
    assert log.read_bytes().decode("utf-8") == (
        "Family: Smith (Save 2)\r\n[2026-10-25 09:00:00] Game speed changed 1\r\n  Old speed: Normal\r\n"
        "  New speed: Paused\r\n  How: Game Speed window\r\n  Backup: Backup 2026-10-25 09-00-00 (before speed change)\r\n"
        f"  Generation: {generation}\r\n\r\n")
    gs.set_speed(folder, 1, gs.NORMAL_NAME, Processes(), NOW, unix_after(fixture(PAUSED_SAVE), 60))
    assert not (folder / "Virtual Families 1 Patcher" / "Save 1").exists(), "slot 1 has no log: none is started"
    with pytest.raises(gs.SpeedError):
        gs.set_speed(folder, 2, gs.PAUSED, Processes(), NOW)                 # already paused: refused
    assert log.read_bytes().count(b"] Game speed changed ") == 1, "nothing changed, nothing logged"


def test_a_running_game_refuses_before_and_after_the_backup(folder):
    before = tree(folder)
    with pytest.raises(gs.GameRunning, match="Close the game first"):
        gs.set_speed(folder, 1, gs.NORMAL_NAME, Processes([1234]), NOW)
    assert tree(folder) == before and not (folder / sb.BACKUPS_FOLDER).exists()
    with pytest.raises(gs.GameRunning):
        gs.set_speed(folder, 1, gs.NORMAL_NAME, Processes([], [1234]), NOW)
    assert tree(folder) == before                            # backed up, then refused: nothing written


def test_a_failed_read_back_puts_the_save_back(folder, monkeypatch):
    before = tree(folder)
    real = gs.read_state
    calls = {"n": 0}

    def flaky(data):
        state = real(data)
        calls["n"] += 1
        return state if calls["n"] < 3 else None            # the read-back after writing fails

    monkeypatch.setattr(gs, "read_state", flaky)
    with pytest.raises(gs.SpeedError, match="put back as it was"):
        gs.set_speed(folder, 2, gs.PAUSED, Processes(), NOW)
    assert tree(folder) == before


def test_an_empty_or_unreadable_slot_is_refused(folder):
    with pytest.raises(gs.SpeedError, match="no family"):
        gs.set_speed(folder, 4, gs.PAUSED, Processes(), NOW)
    (folder / "Virtual Families5.ldw").write_bytes(b"ldwg" + b"\0" * 40)
    with pytest.raises(gs.SpeedError, match="not a Virtual Families save"):
        gs.set_speed(folder, 5, gs.PAUSED, Processes(), NOW)
    with pytest.raises(gs.SpeedError):
        gs.set_speed(folder, 9, gs.PAUSED, Processes(), NOW)


@pytest.mark.skipif(not (SAVECOPIES / "f5" / "Virtual Families1.ldw").is_file(), reason="no saved copies here")
def test_on_a_copy_of_real_saves_both_ways(tmp_path):
    folder = tmp_path / "Virtual Families - Modded"
    shutil.copytree(SAVECOPIES / "f5", folder)
    states = {s.slot: s.state.kind for s in gs.read_slots(folder)}
    assert states[1] == "normal" and states[2] == "paused"
    clock_before = vs.read_save(folder / "Virtual Families1.ldw").time.seconds_at_save()
    gs.set_speed(folder, 1, gs.PAUSED, Processes(), NOW)
    assert vs.read_save(folder / "Virtual Families1.ldw").time.seconds_at_save() == clock_before
    data = (folder / "Virtual Families2.ldw").read_bytes()
    gs.set_speed(folder, 2, gs.NORMAL_NAME, Processes(), NOW, unix_after(data, 3600))
    assert gs.read_state((folder / "Virtual Families2.ldw").read_bytes()).label == "Normal"


# ------------------------------------------------------------------ the game speed in backups (ported from VV)


def old_backup(folder: Path, name: str = "Backup 2026-01-02 03-04-05") -> Path:
    """A backup made before the patcher paused its backups: Save 1 Paused, Save 2 at Normal, with a Children file
    that names Save 2's bytes, and the older autosave copy (never touched)."""
    import vf1_genealogy as gen
    backup = folder / sb.BACKUPS_FOLDER / name
    backup.mkdir(parents=True)
    (backup / "Virtual Families1.ldw").write_bytes(fixture(PAUSED_SAVE))
    normal = fixture(NORMAL_SAVE)
    (backup / "Virtual Families2.ldw").write_bytes(normal)
    (backup / "Virtual Families22.ldw").write_bytes(normal)
    (backup / "Virtual Families0.ldw").write_bytes(b"options")
    kids = backup / sb.PATCHER_DATA_FOLDER / "Children" / "Virtual Families2.ldw.dat"
    kids.parent.mkdir(parents=True)
    kids.write_bytes(gen.make_children_sidecar(normal, 2, 0, 0, [gen.ExtraChild(9, 1, "gone", 3, 4, 20, "Zed")]))
    return backup


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_a_backups_save_is_set_to_paused_and_only_that_copy_and_its_children_file_change(folder):
    import vf1_genealogy as gen
    backup = old_backup(folder)
    live = tree(folder)
    before = files(backup)
    mtime = (backup / "Virtual Families2.ldw").stat().st_mtime_ns
    done = gs.set_backup_speed(folder, backup, gs.PAUSED, 2)
    assert done.changed == [("Virtual Families2.ldw", "Normal", "Paused")] and not done.skipped
    after = files(backup)
    changed = {k for k in after if after[k] != before[k]}
    kids = f"{sb.PATCHER_DATA_FOLDER}/Children/Virtual Families2.ldw.dat"
    assert changed == {"Virtual Families2.ldw", kids}
    assert gs.read_state(after["Virtual Families2.ldw"]).label == "Paused"
    assert after["Virtual Families2.ldw"] == sb.pause_save_bytes(before["Virtual Families2.ldw"])
    new = after["Virtual Families2.ldw"]
    assert gen.sidecar_key(after[kids]) == (gen.fnv1a64(new), len(new))
    assert gen.read_children_sidecar(after[kids]).children == gen.read_children_sidecar(before[kids]).children
    assert (backup / "Virtual Families2.ldw").stat().st_mtime_ns == mtime          # its file time kept
    assert tree(folder) == live                                                    # the live saves never change


def test_a_backups_time_skip_follows_its_save_set_to_paused(folder):
    """Set Backup Speed rewrites a backup's save, so the backup's Time Skip file for it is re-matched too (a restored
    time skip under way goes on)."""
    from test_copy_slot import time_skip_file
    backup = old_backup(folder)
    skip = backup / sb.PATCHER_DATA_FOLDER / "Time Skip" / "Virtual Families2.ldw.dat"
    skip.parent.mkdir(parents=True)
    skip.write_bytes(time_skip_file((backup / "Virtual Families2.ldw").read_bytes(), 15, 4, True))
    gs.set_backup_speed(folder, backup, gs.PAUSED, 2)
    assert skip.read_bytes() == time_skip_file((backup / "Virtual Families2.ldw").read_bytes(), 15, 4, True)
    assert not [p for p in backup.rglob("*") if p.name.endswith("tmp")]


def test_a_backups_save_is_set_to_normal_as_the_games_unpause_and_every_save_when_no_slot_is_named(folder):
    backup = old_backup(folder)
    unix = unix_after(fixture(PAUSED_SAVE), 60)
    done = gs.set_backup_speed(folder, backup, gs.NORMAL_NAME, None, unix)
    assert done.changed == [("Virtual Families1.ldw", "Paused", "Normal")]
    assert done.already == ["Virtual Families2.ldw"]
    data = (backup / "Virtual Families1.ldw").read_bytes()
    assert data == gs.changed_bytes(fixture(PAUSED_SAVE), gs.NORMAL_NAME, unix)
    assert (backup / "Virtual Families22.ldw").read_bytes() == fixture(NORMAL_SAVE)      # older copies never touched


def test_set_backup_speed_refuses_a_folder_that_is_not_one_of_its_backups_and_a_missing_slot(folder, tmp_path):
    backup = old_backup(folder)
    stranger = tmp_path / "elsewhere" / "Backup 2026-01-02 03-04-05"
    shutil.copytree(backup, stranger)
    before = files(stranger)
    with pytest.raises(sb.BackupError, match="not one of the backups"):
        gs.set_backup_speed(folder, stranger, gs.PAUSED)
    assert files(stranger) == before
    with pytest.raises(sb.BackupError, match="holds no save for Save 4"):
        gs.set_backup_speed(folder, backup, gs.PAUSED, 4)
    with pytest.raises(gs.SpeedError):
        gs.set_backup_speed(folder, backup, "Fast")


def test_a_save_that_cannot_be_changed_is_listed_and_left_as_it_is(folder):
    backup = old_backup(folder)
    (backup / "Virtual Families3.ldw").write_bytes(b"ldwg" + b"\0" * 40)
    before = files(backup)
    done = gs.set_backup_speed(folder, backup, gs.NORMAL_NAME, 3)
    assert done.skipped == [("Virtual Families3.ldw", "not a save whose speed can be read")]
    unix = unix_after(fixture(PAUSED_SAVE), -10)            # this PC's clock before the save: refused
    done = gs.set_backup_speed(folder, backup, gs.NORMAL_NAME, 1, unix)
    assert done.skipped and "clock is earlier" in done.skipped[0][1]
    assert files(backup) == before


def test_a_failed_write_in_a_backup_puts_everything_back(folder, monkeypatch):
    backup = old_backup(folder)
    before = files(backup)
    real = sb._write_save
    calls = {"n": 0}

    def failing(path, data, original):
        calls["n"] += 1
        if calls["n"] == 2:                                 # the Children file's write fails
            raise sb.BackupError("disk full")
        return real(path, data, original)

    monkeypatch.setattr(sb, "_write_save", failing)
    done = gs.set_backup_speed(folder, backup, gs.PAUSED, 2)
    assert not done.changed and "put back exactly as it was" in done.skipped[0][1]
    assert files(backup) == before


def test_unpaused_backup_saves_finds_only_backups_saves_at_normal(folder):
    old_backup(folder)
    sb.copy_save_folder(folder, NOW)                        # a new backup: its saves are paused already
    found = gs.unpaused_backup_saves(folder)
    assert [p.name for p in found] == ["Virtual Families2.ldw"]
    assert found[0].parent.name == "Backup 2026-01-02 03-04-05"


def test_pause_saves_pauses_backups_saves_and_never_a_live_save(folder, tmp_path):
    backup = old_backup(folder)
    live = tree(folder)
    loose = tmp_path / "Virtual Families2.ldw"
    loose.write_bytes(fixture(NORMAL_SAVE))
    picked = [backup / "Virtual Families2.ldw", backup / "Virtual Families1.ldw", folder / "Virtual Families2.ldw",
              loose, backup / "Virtual Families22.ldw"]
    done = gs.pause_saves(picked, Processes())
    assert done.paused == [backup / "Virtual Families2.ldw"] and done.already == [backup / "Virtual Families1.ldw"]
    assert [p for p, _why in done.skipped] == [folder / "Virtual Families2.ldw", loose, backup / "Virtual Families22.ldw"]
    assert tree(folder) == live and loose.read_bytes() == fixture(NORMAL_SAVE)
    assert gs.read_state((backup / "Virtual Families2.ldw").read_bytes()).label == "Paused"
    assert gs.unpaused_backup_saves(folder) == []


def test_pause_saves_leaves_a_save_whose_game_is_running(folder):
    backup = old_backup(folder)
    before = files(backup)
    done = gs.pause_saves([backup / "Virtual Families2.ldw"], Processes([1234]))
    assert done.skipped and "is running" in done.skipped[0][1] and files(backup) == before


def test_read_backup_slots_names_each_save_and_its_speed(folder):
    backup = old_backup(folder)
    labels = [s.label for s in gs.read_backup_slots(backup)]
    assert len(labels) == 2 and labels[0].startswith("Save 1: ") and labels[0].endswith("- Paused")
    assert labels[1].startswith("Save 2: ") and labels[1].endswith("- Normal")
