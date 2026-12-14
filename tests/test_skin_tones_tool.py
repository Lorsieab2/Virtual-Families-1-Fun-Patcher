"""The Tools tab's Skin Tones window's logic (patcher/vf1_skin_tones.py, its second half): the tones file vf1skin.dll
keeps beside each save, read and changed while the game is closed. Ported from the Virtual Families 2 patcher's
tests/test_vf2_skin_tones.py.

Every save here is a real save rebuilt from its fixture (tests/fixtures/vf1_saves) in a fake save folder in tmp_path;
the tones files are built here byte by byte at the offsets the DLL uses (native/vf1skin/vf1skin.cpp). No owner save is
ever opened, and no process is looked at (a fake process list).
"""
from __future__ import annotations

import json
import os
import struct
from datetime import datetime
from pathlib import Path
from unittest import mock

import pytest

import make_vf1_save_fixtures as fx
import vf1_family_history as fh
import vf1_names
import vf1_save_backup as sb
import vf1_skin_tones as sk
from test_rename_family import options_bytes

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "vf1_saves"
WHEN = datetime(2026, 11, 27, 9, 30, 5)
DATA = "Virtual Families 1 Patcher Data"
LOGS = "Virtual Families 1 Patcher/Save 1/Logs/Family History"
SIX_GEN = "generation6_left_home"     # generation 6, parent 1 Vesta (slot 11, female); Bengor (0, m), Input (1, m) ...
ONE_GEN = "parents_died_old_age"


def fixture(name: str) -> bytes:
    return fx.rebuild(json.loads((FIXTURES / f"{name}.json").read_text("utf-8")))


def fnv(data: bytes) -> int:
    value = 0xCBF29CE484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001B3) & ((1 << 64) - 1)
    return value


def person(slot, sex, name, tone, birth, who, head=1, body=2, gen=(6, 0), place=(0, 0)):
    return dict(slot=slot, sex=sex, name=name, tone=tone, birth=birth, head=head, body=body, gen=gen, place=place,
                person=who)


def build(save: bytes, people, generations=6, parent_slot=11, parent_sex=1, save_hash=None) -> bytes:
    """A tones file placed field by field at the offsets the DLL uses."""
    size = 52 + 64 * len(people) + 8
    out = bytearray(size)
    out[0:8] = b"VF1SKIN\0"
    struct.pack_into("<I", out, 8, 1)
    out[12:20] = b"VF1V101\0"
    struct.pack_into("<I", out, 20, size)
    struct.pack_into("<Q", out, 24, fnv(save) if save_hash is None else save_hash)
    struct.pack_into("<I", out, 32, len(save))
    struct.pack_into("<i", out, 36, generations)
    struct.pack_into("<i", out, 40, parent_slot)
    struct.pack_into("<i", out, 44, parent_sex)
    struct.pack_into("<I", out, 48, len(people))
    for k, p in enumerate(people):
        at = 52 + 64 * k
        struct.pack_into("<ii", out, at, p["slot"], p["sex"])
        raw = p["name"] if isinstance(p["name"], bytes) else p["name"].encode("latin-1")
        out[at + 8:at + 8 + len(raw)] = raw
        out[at + 34] = p["tone"]
        out[at + 35] = p["birth"]
        struct.pack_into("<ii", out, at + 36, p["head"], p["body"])
        struct.pack_into("<ii", out, at + 44, *p["gen"])
        struct.pack_into("<ii", out, at + 52, *p["place"])
        struct.pack_into("<I", out, at + 60, p["person"])
    struct.pack_into("<Q", out, size - 8, fnv(bytes(out[:-8])))
    return bytes(out)


def resum(data: bytes) -> bytes:
    return data[:-8] + struct.pack("<Q", fnv(data[:-8]))


def poke(data: bytes, offset: int, value: bytes) -> bytes:
    """``data`` with ``value`` at ``offset`` and the checksum made again, so only the rule being tested fails."""
    return resum(data[:offset] + value + data[offset + len(value):])


FAMILY = [person(0, 0, "Bengor", 3, 3, 1), person(1, 0, "Input", 0, 0, 2), person(2, 0, "Dico", 15, 7, 3),
          person(-1, 0, "Bengor", 3, 3, 1, gen=(0, 0)),         # a copy of Bengor: the same person number
          person(3, 1, "Pennella", 8, 0, 4)]


class NoGame:
    def find(self, exe_name):
        return []


class Running(NoGame):
    def find(self, exe_name):
        return [4242]


class Folder:
    def __init__(self, root: Path):
        self.folder = root / "Virtual Families - Modded"
        self.folder.mkdir(parents=True)
        (self.folder / "Virtual Families0.ldw").write_bytes(options_bytes(["Lorsieab2", "", "", "", ""]))
        self.save = fixture(SIX_GEN)
        (self.folder / "Virtual Families1.ldw").write_bytes(self.save)
        (self.folder / "Virtual Families21.ldw").write_bytes(fixture(ONE_GEN))
        self.tones = self.put_tones(1, build(self.save, FAMILY))

    def put_tones(self, number: int, data: bytes) -> Path:
        path = sk.sidecar_path(self.folder, number)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def put(self, relative: str, data: bytes) -> Path:
        path = self.folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def snapshot(self) -> dict:
        return {p.relative_to(self.folder): p.read_bytes() for p in self.folder.rglob("*")
                if p.is_file() and p.relative_to(self.folder).parts[0] != sb.BACKUPS_FOLDER}

    def set(self, wanted, processes=None):
        return sk.set_tones(self.folder, 1, wanted, processes=processes or NoGame(), now=WHEN)

    def chosen(self):
        family = sk.read_family(self.folder, 1)
        return family.path, family.problem


@pytest.fixture
def f(tmp_path):
    return Folder(tmp_path)


# ---------------------------------------------------------------------------------------------- the file


def test_the_file_is_where_the_dll_keeps_it(f):
    assert sk.sidecar_path(f.folder, 21) == f.folder / DATA / "Skin Tones" / "Virtual Families21.ldw.dat"
    assert sb.file_slot(Path(f"{DATA}/Skin Tones/Virtual Families23.ldw.dat")) == 3


def test_a_hand_built_file_reads_as_the_dll_reads_it():
    save = fixture(SIX_GEN)
    data = build(save, FAMILY, generations=7, parent_slot=4, parent_sex=0)
    assert len(data) == 52 + 64 * 5 + 8
    tones = sk.read(data)
    assert (tones.save_hash, tones.save_size, tones.generations, tones.parent_slot, tones.parent_sex) == (
        fnv(save), len(save), 7, 4, 0)
    b = tones.people[0]
    assert (b.slot, b.sex, b.name, b.tone, b.birth, b.head, b.body, b.places, b.person) == (
        0, 0, b"Bengor", 3, 3, 1, 2, ((6, 0),), 1)
    assert sk.describes(tones, save)
    assert sk.read(build(save, [person(0, 1, b"A" * 25, 1, 1, 1)])).people[0].name == b"A" * 25


def test_every_rule_refuses_a_bad_file():
    good = build(fixture(SIX_GEN), FAMILY)
    e = 52                                       # the first entry
    bad = {
        "magic": poke(good, 0, b"VF1SKIX\0"),
        "version": poke(good, 8, struct.pack("<I", 2)),
        "tag": poke(good, 12, b"VF1V102\0"),
        "size field": poke(good, 20, struct.pack("<I", len(good) + 1)),
        "a byte more": resum(good[:-8] + b"\0" + good[-8:]),
        "count": poke(good, 48, struct.pack("<I", 6)),
        "count over 400": poke(good, 48, struct.pack("<I", 401)),
        "checksum": good[:-1] + bytes([good[-1] ^ 1]),
        "short": good[:52],
        "slot -2": poke(good, e, struct.pack("<i", -2)),
        "slot 30": poke(good, e, struct.pack("<i", 30)),
        "sex 2": poke(good, e + 4, struct.pack("<i", 2)),
        "name[25]": poke(good, e + 8 + 25, b"x"),
        "tone 11": poke(good, e + 34, bytes([11])),
        "tone 14": poke(good, e + 34, bytes([14])),
        "tone 16": poke(good, e + 34, bytes([16])),
        "birth 11": poke(good, e + 35, bytes([11])),
        "gen 31": poke(good, e + 44, struct.pack("<i", 31)),
        "gen -1": poke(good, e + 48, struct.pack("<i", -1)),
        "place 8": poke(good, e + 52, struct.pack("<i", 8)),
        "place -1": poke(good, e + 56, struct.pack("<i", -1)),
    }
    for rule, data in bad.items():
        assert sk.read(data) is None, rule
    for ok in (poke(good, e + 34, bytes([0])), poke(good, e + 34, bytes([15])), poke(good, e + 35, bytes([10])),
               poke(good, e, struct.pack("<i", -1)), poke(good, e + 44, struct.pack("<i", 30))):
        assert sk.read(ok) is not None


def test_the_presets_and_their_stored_values():
    assert sk.PRESETS == ("Default/Base Game", "S1 Porcelain", "S2 Fair", "S3 Light golden", "S4 Light olive", "S5 Copper",
                          "S6 Warm brown", "S7 Medium brown", "S8 Deep brown", "S9 Dark", "S10 Ebony")
    assert sk.choice_value("Default/Base Game", 0) == 15
    for k in range(1, 11):
        assert sk.choice_value(sk.PRESETS[k], 0) == k
    assert sk.choice_value(sk.RESET_LABEL, 6) == 6
    assert sk.choice_value(sk.RESET_LABEL, 0) is None
    assert sk.choice_value(sk.NOT_SET_LABEL, 4) is None
    assert [sk.tone_name(t) for t in (0, 1, 10, 15)] == ["Default/Base Game", "Porcelain", "Ebony", "Default/Base Game"]
    assert [sk.tone_label(t) for t in (0, 3, 15)] == ["(not set yet)", "S3 Light golden", "Default/Base Game"]
    with_birth = sk.Member(0, 0, "Bengor", 41, 29, 26, 0, tone=3, birth=3)
    no_birth = sk.Member(1, 0, "Input", 19, 26, 40, 1, tone=0, birth=0)
    assert sk.choices(with_birth) == list(sk.PRESETS) + ["Reset to birth tone"]
    assert sk.choices(no_birth) == list(sk.PRESETS)
    assert sk.PRESETS[0] == "Default/Base Game" and "Game's own" not in " ".join(sk.PRESETS)   # the scale's first


# ---------------------------------------------------------------------------------------------- the chosen file


def test_the_saves_own_file_comes_first(f):
    f.put_tones(21, build(f.save, FAMILY[:1]))
    assert f.chosen() == (f.tones, None)


def test_then_the_previous_file_that_describes_the_save(f):
    f.put_tones(1, build(f.save, FAMILY, save_hash=1))          # an older save's
    older = f.put_tones(21, build(f.save, FAMILY[:2]))
    assert f.chosen() == (older, None)


def test_then_the_own_file_of_the_same_family(f):
    f.put_tones(1, build(f.save, FAMILY, save_hash=1))
    f.put_tones(21, build(f.save, FAMILY, save_hash=2))
    assert f.chosen() == (f.tones, None)


@pytest.mark.parametrize("gens, pslot, psex", [(5, 11, 1), (6, 3, 1), (6, 11, 0)])
def test_another_family_means_no_tones_yet(f, gens, pslot, psex):
    f.put_tones(1, build(f.save, FAMILY, gens, pslot, psex, save_hash=1))
    path, problem = f.chosen()
    assert path is None and "no skin tones yet" in problem and "Play it once" in problem


def test_no_file_means_no_tones_yet_and_nothing_is_made(f):
    f.tones.unlink()
    assert "no skin tones yet" in f.chosen()[1]
    assert not sk.sidecar_path(f.folder, 1).exists()


def test_a_damaged_file_is_named_and_nothing_changes(f):
    f.tones.write_bytes(f.tones.read_bytes()[:-1] + b"\0")
    before = f.snapshot()
    path, problem = f.chosen()
    assert path is None and "damaged" in problem
    with pytest.raises(sk.SkinToneError, match="damaged"):
        f.set({0: 5})
    assert f.snapshot() == before
    assert sb.list_backups(f.folder) == []


# ---------------------------------------------------------------------------------------------- the members


def test_household_members_with_an_entry_are_editable_the_rest_are_not(f):
    family = sk.read_family(f.folder, 1)
    assert family.problem is None and family.generations == 6
    shown = {m.name: (m.editable, m.shown_tone) for m in family.members}
    assert shown["Bengor"] == (True, "S3 Light golden")
    assert shown["Input"] == (True, "(not set yet)")
    assert shown["Dico"] == (True, "Default/Base Game")
    assert shown["Pennella"] == (True, "S8 Deep brown")
    for name in ("Tilde", "Fabiana", "Francone", "Vesta"):
        assert shown[name] == (False, "(no tone yet: play this family once)")
    b = family.members[0]
    assert (b.slot, b.gender, b.age_years, b.head, b.body) == (0, 0, 41, 29, 26)


def test_slot_sex_and_name_must_all_match(f):
    f.put_tones(1, build(f.save, [person(0, 1, "Bengor", 3, 3, 1), person(1, 0, "Inpu", 3, 3, 2),
                                  person(4, 0, "Dico", 3, 3, 3)]))
    assert not any(m.editable for m in sk.read_family(f.folder, 1).members)


def test_whole_names_are_shown(f):
    with mock.patch.object(vf1_names.Book, "full", lambda self, slot, stored: stored + " the Whole"):
        family = sk.read_family(f.folder, 1)
    assert family.members[0].name == "Bengor the Whole"


# ---------------------------------------------------------------------------------------------- setting tones


def test_one_person_changes_every_entry_of_theirs_and_only_the_tone_and_checksum(f):
    before = f.tones.read_bytes()
    result = f.set({0: 5})
    after = f.tones.read_bytes()
    assert len(after) == len(before)
    changed = {k for k in range(len(before)) if before[k] != after[k]}
    assert changed - set(range(len(before) - 8, len(before))) == {52 + 34, 52 + 3 * 64 + 34}   # Bengor and his copy
    tones = sk.read(after)
    assert [e.tone for e in tones.people] == [5, 0, 15, 5, 8]
    assert [e.birth for e in tones.people] == [3, 0, 7, 3, 0]
    assert after[24:36] == before[24:36]                                # the save's hash and size stay
    assert (f.folder / "Virtual Families1.ldw").read_bytes() == f.save   # the save is not changed
    assert [(c.member.name, c.old, c.new) for c in result.changes] == [("Bengor", 3, 5)]
    assert result.path == f.tones


def test_reset_to_birth_tone(f):
    family = sk.read_family(f.folder, 1)
    dico = next(m for m in family.members if m.name == "Dico")
    assert sk.RESET_LABEL in sk.choices(dico)
    f.set({dico.slot: sk.choice_value(sk.RESET_LABEL, dico.birth)})
    assert sk.read(f.tones.read_bytes()).people[2].tone == 7


def test_only_the_chosen_file_is_edited(f):
    f.put_tones(1, build(f.save, FAMILY, save_hash=1))
    own = f.tones.read_bytes()
    older = f.put_tones(21, build(f.save, FAMILY))
    result = f.set({1: 2})
    assert result.path == older
    assert f.tones.read_bytes() == own
    assert sk.read(older.read_bytes()).people[1].tone == 2


def test_nothing_to_change_no_tone_yet_and_no_tone_are_refused(f):
    before = f.snapshot()
    with pytest.raises(sk.SkinToneError, match="Nothing to change"):
        f.set({0: 3})
    with pytest.raises(sk.SkinToneError, match="no skin tone yet"):
        f.set({4: 3})                                                   # Tilde: no entry
    with pytest.raises(sk.SkinToneError, match="not a skin tone"):
        f.set({0: 11})
    with pytest.raises(sk.SkinToneError, match="no family slot"):
        sk.set_tones(f.folder, 6, {0: 5}, processes=NoGame(), now=WHEN)
    assert f.snapshot() == before
    assert sb.list_backups(f.folder) == []


def test_a_running_game_is_refused_and_nothing_changes(f):
    before = f.snapshot()
    with pytest.raises(sk.GameRunning, match="Close the game first"):
        f.set({0: 5}, processes=Running())
    assert f.snapshot() == before
    assert sb.list_backups(f.folder) == []


def test_a_game_started_during_the_backup_is_refused(f):
    class StartsLater(NoGame):
        calls = 0

        def find(self, exe_name):
            StartsLater.calls += 1
            return [] if StartsLater.calls == 1 else [4242]

    original = f.tones.read_bytes()
    with pytest.raises(sk.GameRunning):
        f.set({0: 5}, processes=StartsLater())
    assert f.tones.read_bytes() == original


def test_the_folder_is_backed_up_first(f):
    original = f.tones.read_bytes()
    seen = []
    real = sb.copy_save_folder

    def copy(folder, when, suffix=""):
        seen.append(f.tones.read_bytes())
        return real(folder, when, suffix=suffix)

    with mock.patch.object(sb, "copy_save_folder", copy):
        result = f.set({0: 5})
    assert seen == [original]                                           # the file was not yet changed
    backups = sb.list_backups(f.folder)
    assert len(backups) == 1 and backups[0].before_skin_tones
    assert backups[0].path.name.endswith("(before skin tones)") and backups[0].label.endswith("(before skin tones)")
    stored = sb.backup_contents(result.backup.backup_folder)[Path(DATA, "Skin Tones", f.tones.name)]
    assert sb.lp.long_path(stored).read_bytes() == original                 # a long one in its Long Paths folder


def test_a_file_changed_during_the_backup_is_left_as_the_other_program_wrote_it(f):
    real = sb.copy_save_folder
    theirs = bytearray(f.tones.read_bytes())
    theirs[-9] ^= 1                                                     # someone else's newer file

    def copy(folder, when, suffix=""):
        result = real(folder, when, suffix=suffix)
        f.tones.write_bytes(bytes(theirs))
        return result

    with mock.patch.object(sb, "copy_save_folder", copy):
        with pytest.raises(sk.SkinToneError, match="nothing was changed"):
            f.set({0: 5})
    assert f.tones.read_bytes() == bytes(theirs)                        # never overwritten with ours


def test_a_failed_write_leaves_the_file_as_it_was(f):
    before = f.snapshot()
    real = os.replace

    def full(source, target):          # only the tones file's swap fails (the backup uses os.replace too)
        if Path(target).parent.name == "Skin Tones":
            raise OSError("disk full")
        real(source, target)

    with mock.patch.object(sk.os, "replace", full):
        with pytest.raises(sk.SkinToneError, match="put back"):
            f.set({0: 5})
    assert f.snapshot() == before                                       # no temp file left either


def test_a_file_that_does_not_read_back_is_put_back(f):
    original = f.tones.read_bytes()
    real = sk._write_atomically

    def spoiled(path, data):
        real(path, data)
        if data != original:
            path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))

    with mock.patch.object(sk, "_write_atomically", spoiled):
        with pytest.raises(sk.SkinToneError, match="put back"):
            f.set({0: 5})
    assert f.tones.read_bytes() == original


def test_a_temp_file_then_replace(f):
    calls = []
    real = os.replace

    def spy(source, target):
        if Path(target).parent.name == "Skin Tones":
            calls.append((Path(source).name, Path(target).name))
        real(source, target)

    with mock.patch.object(sk.os, "replace", spy):
        f.set({0: 5})
    assert len(calls) == 1
    assert calls[0][1] == "Virtual Families1.ldw.dat"
    assert calls[0][0].startswith("Virtual Families1.ldw.dat.skin-") and calls[0][0].endswith(".tmp")


# ---------------------------------------------------------------------------------------------- the log


def test_the_record_is_exact(f):
    log = f.put(f"{LOGS}/Family History 1.txt", b"Family: Lorsieab2 (Save 1)\r\n")
    result = f.set({0: 5})
    assert result.notes == [log]
    assert log.read_bytes() == (
        b"Family: Lorsieab2 (Save 1)\r\n"
        b"[2026-11-27 09:30:05] Appearance changed 1\r\n"
        b"  Name: Bengor\r\n"
        b"  Age: 41\r\n"
        b"  Sex: Male\r\n"
        b"  Head: 29\r\n"
        b"  Body: 26\r\n"
        b"  Old skin tone: Light golden\r\n"
        b"  New skin tone: Copper\r\n"
        b"  How: Skin Tones window\r\n"
        b"  Generation: 6\r\n"
        b"\r\n")


def test_no_log_no_record(f):
    result = f.set({0: 5})
    assert result.notes == []
    assert not (f.folder / "Virtual Families 1 Patcher").exists()      # no log is ever started


def test_several_changes_are_numbered_after_every_earlier_one_in_the_newest_file(f):
    first = f.put(f"{LOGS}/Family History 1.txt",
                  b"Family: Lorsieab2 (Save 1)\r\n[2026-11-01 10:00:00] Appearance changed 2\r\n  Name: X\r\n\r\n")
    newest = f.put(f"{LOGS}/Family History 2.txt", b"Family: Lorsieab2 (Save 1)\r\n[x] Birth 1")
    old_first = first.read_bytes()
    f.set({0: 15, 1: 10, 2: 1})
    assert first.read_bytes() == old_first
    text = newest.read_bytes().decode("utf-8")
    assert text.startswith("Family: Lorsieab2 (Save 1)\r\n[x] Birth 1\r\n[2026-11-27 09:30:05] "
                           "Appearance changed 3\r\n  Name: Bengor\r\n")
    assert "Appearance changed 4\r\n  Name: Input\r\n" in text
    assert "  Old skin tone: Default/Base Game\r\n  New skin tone: Ebony\r\n" in text          # 0 -> 10
    assert "Appearance changed 5\r\n  Name: Dico\r\n" in text
    assert "  Old skin tone: Default/Base Game\r\n  New skin tone: Porcelain\r\n" in text      # 15 -> 1
    assert "  Old skin tone: Light golden\r\n  New skin tone: Default/Base Game\r\n" in text
    assert text.count("Appearance changed") == 3
    history = fh.read(f.folder, 1)
    assert history.appearances == [
        ("X", "", "", "", 0), ("Bengor", "Male", "Light golden", "Default/Base Game", 6),
        ("Input", "Male", "Default/Base Game", "Ebony", 6), ("Dico", "Male", "Default/Base Game", "Porcelain", 6)]


def test_a_log_that_cannot_be_written_leaves_the_change_done(f):
    f.put(f"{LOGS}/Family History 1.txt", b"Family: Lorsieab2 (Save 1)\r\n")
    with mock.patch.object(sk, "log_changes", side_effect=OSError("locked")):
        result = f.set({0: 5})
    assert result.notes == []
    assert sk.read(f.tones.read_bytes()).people[0].tone == 5


def test_each_member_shows_the_parents_the_save_and_the_log_name(f):
    """The Skin Tones window shows each member's parents as vf1_genealogy merges the save and the Family History log;
    a parent no record names is not shown (never guessed)."""
    family = sk.read_family(f.folder, 1)
    by_name = {m.name: m for m in family.members}
    assert (by_name["Input"].mother, by_name["Input"].father) == ("Vesta", "Bengor"), "the save's Family Tree"
    assert by_name["Input"].parents_text == "mother Vesta, father Bengor"
    assert by_name["Vesta"].parents_text == "mother Lucila, father Brunolo", "a stored trailing space is not shown"
    assert (by_name["Bengor"].mother, by_name["Bengor"].father, by_name["Bengor"].parents_text) == (None, None, "")
    # The log names another father for Input (Vesta's earlier husband, whom the save no longer holds).
    f.put(f"{LOGS}/Family History 1.txt", (
        "Family: Lorsieab2 (Save 1)\r\n"
        "[2026-11-01 10:00:00] Marriage 1\r\n  Family member: Vesta\r\n    Sex: Female\r\n    Head: 24\r\n"
        "    Body: 47\r\n  Married: Rollo\r\n    Sex: Male\r\n    Head: 1\r\n    Body: 1\r\n  Generation: 6\r\n\r\n"
        "[2026-11-02 10:00:00] Birth 1\r\n  Child: Input\r\n    Sex: Male\r\n    Head: 26\r\n    Body: 40\r\n"
        "  Mother: Vesta\r\n  Father: Rollo\r\n  Born as: Single birth\r\n  Generation: 6\r\n\r\n").encode("utf-8"))
    by_name = {m.name: m for m in sk.read_family(f.folder, 1).members}
    assert by_name["Input"].parents_text == "mother Vesta, father Rollo", "the log's Birth record"
    assert by_name["Dico"].parents_text == "mother Vesta, father Bengor"


def test_appearance_changed_is_a_known_record():
    text = ("Family: A (Save 1)\r\n[2026-11-27 09:30:05] Appearance changed 1\r\n  Name: Bengor\r\n  Age: 41\r\n"
            "  Sex: Male\r\n  Head: 29\r\n  Body: 26\r\n  Old skin tone: Light golden\r\n"
            "  New skin tone: Copper\r\n  How: Skin Tones window\r\n  Generation: 6\r\n\r\n"
            "[2026-11-27 09:31:00] Death 1\r\n  Name: Bengor\r\n  Sex: Male\r\n  Generation: 6\r\n\r\n")
    h = fh.parse(text)
    assert [(e.kind, e.number) for e in h.entries] == [("Appearance changed", 1), ("Death", 1)]
    assert h.appearances == [("Bengor", "Male", "Light golden", "Copper", 6)]
    assert h.entries[0].get("How") == "Skin Tones window"
    assert len(h.deaths) == 1                                           # the records after it are read as before
