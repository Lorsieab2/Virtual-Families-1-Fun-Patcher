"""Number duplicate names in the save and the logs (patcher/vf1_number_names.py) and Restore names the Details screen
cut short (patcher/vf1_cut_names.py): Repair Saves & Logs' two renames, and the Family Tree Maker's Number duplicate
names question.

The Virtual Villagers patcher's src/vv_number_names.py and src/vv_cut_names.py, ported. Every test works on a
two-generation family built in tmp_path (the founder and her husband, both dead; their son the heir, his wife, their
son and an adopted child, the heir's sister) with a fake process list; no real save, game or process is touched.
"""
from __future__ import annotations

import json
import struct
import sys
from datetime import datetime

import pytest

import vf1_save_layout as layout
import vf1_close_check as cc
import vf1_cut_names as cn
import vf1_genealogy as gen
import vf1_log_tools as lt
import vf1_names
import vf1_number_names as nn
import vf1_save as vs
import vf1_save_backup as sb
import vf1_tree_memory as tm
from test_last_names import payload_offset, put_peep, put_villager

NOW = datetime(2026, 12, 13, 12, 0, 0)


class Processes:
    def __init__(self, running=False):
        self.running = running

    def find(self, exe_name):
        return [4242] if self.running else []


def family(cid="Cid", dee=("Dee", 1, 13, 14), family_name="Hopkins") -> bytes:
    """Generation 1: Ann (the founder) and Bob (married in), both dead; their children ``cid`` (the heir, male, head 11,
    body 12) and ``dee`` (name, sex, head, body). Generation 2: the heir and Fay (married in); their son Gus and Hal
    (adopted)."""
    buf = bytearray(b"ldwg" + struct.pack("<IqII", 1700000000, 1700000000, vs.PAYLOAD_SIZE, 0)
                    + bytes(vs.PAYLOAD_SIZE))
    fam = payload_offset(vs.GS_FAMILY_NAME)
    buf[fam:fam + 0x1C] = family_name.encode().ljust(0x1C, b"\0")
    heir = cid.encode()
    put_villager(buf, 0, cid, 0, 11, 12, 40, parents=(b"Bob", 7, 8, b"Ann", 3, 4))
    put_villager(buf, 1, "Fay", 1, 15, 16, 38)
    put_villager(buf, 2, "Gus", 0, 21, 22, 8, parents=(heir, 11, 12, b"Fay", 15, 16))
    put_villager(buf, 3, "Hal", 0, 23, 24, 6)
    put_villager(buf, 4, dee[0], dee[1], dee[2], dee[3], 36, parents=(b"Bob", 7, 8, b"Ann", 3, 4))
    put_villager(buf, 5, "Ann", 1, 3, 4, 80, health=0)
    put_peep(buf, 0, 0, "Ann", 1, 3, 4, -1)
    put_peep(buf, 0, 1, "Bob", 0, 7, 8, -1)
    put_peep(buf, 0, 2, cid, 0, 11, 12, 0)
    put_peep(buf, 0, 3, dee[0], dee[1], dee[2], dee[3], 4)
    put_peep(buf, 1, 0, cid, 0, 11, 12, 0)
    struct.pack_into("<i", buf, payload_offset(vs.GS_FAMILY_TREE) + vs.FAMILY_RECORD + 4 + 0x2C, 0)
    put_peep(buf, 1, 1, "Fay", 1, 15, 16, 1)
    put_peep(buf, 1, 2, "Gus", 0, 21, 22, 2)
    put_peep(buf, 1, 3, "Hal", 0, 23, 24, 3)
    for slot in range(6):                               # every value within the game's ranges
        state = payload_offset(vs.GS_VILLAGERS) + slot * vs.VILLAGER_RECORD + lt.STATE_AT
        for off, _what, low, _high in lt.RANGES:
            if struct.unpack_from("<i", buf, state + off)[0] < low:
                struct.pack_into("<i", buf, state + off, low)
    return bytes(buf)


def birth(n: int, child: str, sex: str, head: int, body: int) -> str:
    return (f"[2026-11-01 1{n}:00:00] Birth {n}\r\n  Child: {child}\r\n    Sex: {sex}\r\n    Head: {head}\r\n"
            f"    Body: {body}\r\n  Mother: Ann\r\n    Head: 3\r\n    Body: 4\r\n  Father: Bob\r\n    Head: 7\r\n"
            "    Body: 8\r\n  Born as: Single birth\r\n  Generation: 1\r\n\r\n")


def marriage(who: str) -> str:
    return (f"[2026-11-05 10:00:00] Marriage 1\r\n  Family member: {who}\r\n    Age: 30\r\n    Sex: Male\r\n"
            f"    Head: 11\r\n    Body: 12\r\n  Married: Fay\r\n    Age: 28\r\n    Sex: Female\r\n    Head: 15\r\n"
            f"    Body: 16\r\n  Current spouse of {who}: Fay\r\n  Generation: 2\r\n\r\n")


DEATH_ANN = ("[2026-11-06 12:00:00] Death 1\r\n  Name: Ann\r\n  Age at death: 80\r\n  Sex: Female\r\n  Head: 3\r\n"
             "  Body: 4\r\n  Family role: Parent\r\n  Generation: 1\r\n\r\n")


def make_folder(tmp_path, save: bytes, history: str, older: bytes | None = None):
    where = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    where.mkdir(parents=True)
    (where / "Virtual Families1.ldw").write_bytes(save)
    (where / "Virtual Families21.ldw").write_bytes(older if older is not None else save)
    hist = where / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History"
    hist.mkdir(parents=True)
    (hist / "Family History 1.txt").write_bytes(("Family: Hopkins (Save 1)\r\n" + history).encode("utf-8"))
    kids = where / layout.older_place("", "Children") / "Virtual Families1.ldw.dat"
    kids.parent.mkdir(parents=True)
    kids.write_bytes(gen.make_children_sidecar(save, 2, 0, 0, []))
    return where


def log_text(folder) -> str:
    path = folder / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt"
    return path.read_bytes().decode("utf-8")


def files(folder) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER not in p.relative_to(folder).parts}


# ------------------------------------------------------------------ the stock Details screen's cut


def test_the_cut_is_what_the_stock_details_screen_leaves():
    """The two names tests/test_details_names.py runs through the game's own code, and its 18-byte GetText."""
    assert cn.details_cut("Bartholomew Christopher") == "Bartholomew"
    assert cn.details_cut("Mmmmmmmmm Wwwwwwww") == "Mmmmmmm"
    assert cn.details_cut("Maximilianus Fitzgerald1") == "Maximilianus", "the box cuts it before GetText's 18 bytes"
    assert cn.details_cut("iiiiiiiiiiiiiiiiiiiiii") == "i" * 18, "a narrow name: GetText keeps 18 bytes"
    assert cn.details_cut("Ann") == "Ann" and cn.details_cut("Zo\u00eb Smith") is None
    assert cn.could_be_cut("Maximilian Fitzroy", "Maximilian Fi")
    assert not cn.could_be_cut("Chapa Wanjiko", "Chapa"), "a name shortened on purpose is not a cut"
    assert not cn.could_be_cut("Ann", "Ann")


def test_the_widths_are_the_games_own(vanilla_dir):
    import vf1_game_fonts as fonts
    exe_data = (vanilla_dir / "Virtual Families.exe").read_bytes()
    table, spacing = fonts.find_game_fonts(exe_data)["SegoeUiBold18"]
    rows = fonts.read_glyph_table(fonts._Exe(exe_data), table)
    widths = {row[0] & 0xFF: row[3] - row[1] for row in rows}
    assert spacing == 0 and {c: widths[c] for c in cn.WIDTHS} == cn.WIDTHS


# ------------------------------------------------------------------ Restore names the Details screen cut short

CUT, FULL = "Maximilian Fi", "Maximilian Fitzroy"


@pytest.fixture
def cut_folder(tmp_path):
    history = birth(1, FULL, "Male", 11, 12) + birth(2, "Dee", "Female", 13, 14) + DEATH_ANN + marriage(CUT)
    return make_folder(tmp_path, family(cid=CUT), history, older=family(cid=FULL))


def test_check_finds_the_cut_name_and_offers_it_ticked(cut_folder):
    result = lt.check(cut_folder, 1)
    fix = next(f for f in result.repairs if f.id == cn.KIND_ID)
    assert fix.default and fix.renames and not fix.addition and fix.found == 1
    assert fix.title == "Restore names the Details screen cut short"
    assert fix.lines[0].startswith(f"{CUT} -> {FULL} (Male, head 11, body 12, age 40: ")
    assert "(names the Details screen cut short)" in result.text and f"{CUT} -> {FULL}" in result.text
    asked = []
    assert cc.check_after_close(cut_folder, 0, ask=lambda t: asked.append(t) or True, tell=lambda *a, **k: None,
                                processes=Processes()) in ([(1, "ok")], [])
    assert not [t for t in asked if "cut short" in t], "renames are never asked about by the close-time check"


def test_repair_restores_the_whole_name_everywhere_backed_up_and_logged(cut_folder):
    before = (cut_folder / "Virtual Families1.ldw").read_bytes()
    done = lt.repair(cut_folder, 1, {cn.KIND_ID}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [cn.KIND_ID]
    backups = sb.list_backups(cut_folder)
    assert len(backups) == 1 and backups[0].label.endswith("(before repair)")
    assert (backups[0].path / "Virtual Families1.ldw").read_bytes() == before
    save = vs.read_save(cut_folder / "Virtual Families1.ldw")
    assert save.villagers[0].name == FULL and save.villagers[2].parent1_name == FULL
    assert save.family_records[0].children[0].name == FULL and save.family_records[1].parent1.name == FULL
    after = (cut_folder / "Virtual Families1.ldw").read_bytes()
    kids = (cut_folder / layout.older_place("", "Children") / "Virtual Families1.ldw.dat").read_bytes()
    assert gen.sidecar_key(kids) == (gen.fnv1a64(after), len(after)), "the Children file re-matched to the save"
    text = log_text(cut_folder)
    assert f"  Family member: {FULL}\r\n" in text and f"  Current spouse of {FULL}: Fay\r\n" in text
    assert CUT + "\r\n" not in text.split("] Repaired 1")[0], "every record carrying the cut name"
    repaired = text[text.index("] Repaired 1\r\n"):]
    assert "  Repair: Restore names the Details screen cut short\r\n" in repaired
    assert f"    Changed: {CUT} -> {FULL} (Male, head 11, body 12" in repaired
    assert "  Backup: Backup 2026-12-13 12-00-00 (before repair)\r\n" in repaired
    again = lt.check(cut_folder, 1)
    assert not [f for f in again.repairs if f.id in (cn.KIND_ID, "logged_renames")], "nothing offered again"
    assert f"{CUT} -> {FULL}" in lt.describe(done)


def test_a_long_whole_name_goes_in_the_names_file(tmp_path):
    full, cut = "Bartholomew Christopher", "Bartholomew"
    folder = make_folder(tmp_path, family(cid=cut), birth(1, full, "Male", 11, 12))
    lt.repair(folder, 1, {cn.KIND_ID}, processes=Processes(), now=NOW)
    raw = vs.read_save(folder / "Virtual Families1.ldw", whole_names=False)
    assert raw.villagers[0].name.endswith(vf1_names.MARK) and len(raw.villagers[0].name.encode()) <= 18
    assert vs.read_save(folder / "Virtual Families1.ldw").villagers[0].name == full
    assert full in [e.full for e in vf1_names.read_slot(folder, 1)]


@pytest.mark.parametrize("history,why", [
    (birth(1, "Maximilian Fitzroy", "Female", 11, 12), "another sex"),
    (birth(1, "Maximilian Fitzroy", "Male", 11, 99), "other looks"),
    (birth(1, "Maximilian Fitzroy", "Male", 11, 12) + "[2026-11-02 10:00:00] Death 1\r\n  Name: Maximilian Fitzroy\r\n"
     "  Age at death: 3\r\n  Sex: Male\r\n  Head: 11\r\n  Body: 12\r\n  Generation: 1\r\n\r\n", "dead"),
    ("[2026-11-02 10:00:00] Start Over 1\r\n  Generation: 1\r\n\r\n", "another family's records"),
])
def test_what_does_not_agree_is_never_matched(tmp_path, history, why):
    if why == "another family's records":
        history = birth(1, FULL, "Male", 11, 12) + history
    folder = make_folder(tmp_path, family(cid=CUT), history)
    assert cn.find(folder, 1).cuts == [], why


def test_a_name_shortened_on_purpose_is_never_restored(tmp_path):
    """"Maximilian" is not what the stock screen leaves of "Maximilian Fitzroy" ("Maximilian Fi"): the player typed it."""
    folder = make_folder(tmp_path, family(cid="Maximilian"), birth(1, FULL, "Male", 11, 12))
    assert cn.find(folder, 1).cuts == []


def test_a_revived_whole_name_is_matched(tmp_path):
    history = (birth(1, FULL, "Male", 11, 12) + f"[2026-11-02 10:00:00] Death 1\r\n  Name: {FULL}\r\n  Sex: Male\r\n"
               "  Head: 11\r\n  Body: 12\r\n\r\n" + f"[2026-11-03 10:00:00] Revived 1\r\n  Name: {FULL}\r\n"
               "  Age: 18\r\n  Sex: Male\r\n  Head: 11\r\n  Body: 12\r\n\r\n")
    assert [c.full for c in cn.find(make_folder(tmp_path, family(cid=CUT), history), 1).cuts] == [FULL]


def test_two_whole_names_decide_nothing(tmp_path):
    history = birth(1, FULL, "Male", 11, 12) + birth(2, "Maximilian Fiddle", "Male", 11, 12)
    found = cn.find(make_folder(tmp_path, family(cid=CUT), history), 1)
    assert found.cuts == [] and "could be Maximilian Fiddle / Maximilian Fitzroy" in found.notes[0]


def named_as_father(who: str) -> str:
    """Gus's Birth record: ``who`` only as his father, whose sex no line gives."""
    return (f"[2026-11-06 10:00:00] Birth 9\r\n  Child: Gus\r\n    Sex: Male\r\n    Head: 21\r\n    Body: 22\r\n"
            f"  Mother: Fay\r\n    Head: 15\r\n    Body: 16\r\n  Father: {who}\r\n    Head: 11\r\n    Body: 12\r\n"
            "  Born as: Single birth\r\n  Generation: 2\r\n\r\n")


def test_a_whole_name_logged_without_a_sex_fits_one_living_member_only(tmp_path):
    """A brother and sister of one cut name, head and body: a whole name the log gives no sex for is given to neither;
    with its sex logged it is that one's."""
    both = family(cid=CUT, dee=(CUT, 1, 11, 12))
    found = cn.find(make_folder(tmp_path / "a", both, named_as_father(FULL)), 1)
    assert found.cuts == [] and found.log_notes[0].startswith(f"2 living family members are called {CUT} ")
    found = cn.find(make_folder(tmp_path / "b", both, named_as_father(FULL) + birth(1, FULL, "Female", 11, 12)), 1)
    assert [(c.member.sex, c.full) for c in found.cuts] == [(1, FULL)]
    found = cn.find(make_folder(tmp_path / "c", family(cid=CUT), named_as_father(FULL)), 1)
    assert [(c.member.sex, c.full) for c in found.cuts] == [(0, FULL)]


def test_refused_while_the_game_runs_and_nothing_changes(cut_folder):
    before = files(cut_folder)
    with pytest.raises(lt.GameRunning):
        lt.repair(cut_folder, 1, {cn.KIND_ID}, processes=Processes(running=True), now=NOW)
    assert files(cut_folder) == before and not (cut_folder / sb.BACKUPS_FOLDER).exists()


def test_a_failed_write_puts_every_file_back(cut_folder, monkeypatch):
    before = files(cut_folder)
    real = lt._write
    calls = []

    def failing(path, data):
        calls.append(path)
        if len(calls) == 3:
            raise OSError("disk full")
        return real(path, data)

    monkeypatch.setattr(lt, "_write", failing)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(cut_folder, 1, {cn.KIND_ID}, processes=Processes(), now=NOW)
    assert files(cut_folder) == before


# ------------------------------------------------------------------ Number duplicate names


@pytest.fixture
def twins(tmp_path):
    """Two of the heir's generation called Cid: the heir (male, head 11, body 12) and his sister (female, 13, 14)."""
    history = birth(1, "Cid", "Male", 11, 12) + birth(2, "Cid", "Female", 13, 14) + DEATH_ANN + marriage("Cid")
    return make_folder(tmp_path, family(dee=("Cid", 1, 13, 14)), history)


def test_check_offers_the_numbering_ticked_and_the_close_time_check_never_asks(twins):
    result = lt.check(twins, 1)
    fix = next(f for f in result.repairs if f.id == nn.KIND_ID)
    assert fix.default and fix.renames and fix.found == 2
    assert fix.title == "Number duplicate names (Soda I, Soda II...), in the game and the logs"
    assert [line.split(" (")[0] for line in fix.lines[:2]] == ["Cid -> Cid I", "Cid -> Cid II"]
    assert "Family tree (duplicate names)" in result.text
    asked = []
    cc.check_after_close(twins, 0, ask=lambda t: asked.append(t) or True, tell=lambda *a, **k: None,
                         processes=Processes())
    assert not [t for t in asked if "Cid I" in t]


def test_repair_numbers_them_in_the_save_the_logs_and_every_file(twins):
    tree = tm.tree_file(twins, 1)
    gen.load_village(twins, slot=1, remember=True)            # the Family Tree Maker's memory of the family
    edits = json.loads(tree.read_text("utf-8"))
    edits["edits"] = {"entries": {"Cid|11|12": {"colour": "red"}, "Cid|13|14": {"colour": "blue"}}}
    tree.write_text(json.dumps(edits), encoding="utf-8")
    done = lt.repair(twins, 1, {nn.KIND_ID}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [nn.KIND_ID]
    save = vs.read_save(twins / "Virtual Families1.ldw")
    assert (save.villagers[0].name, save.villagers[4].name) == ("Cid I", "Cid II")
    assert save.villagers[2].parent1_name == "Cid I", "his son's father"
    assert [c.name for c in save.family_records[0].children[:2]] == ["Cid I", "Cid II"]
    assert vs.read_save(twins / "Virtual Families21.ldw").villagers[4].name == "Cid II", "the older copy too"
    after = (twins / "Virtual Families1.ldw").read_bytes()
    kids = (twins / layout.older_place("", "Children") / "Virtual Families1.ldw.dat").read_bytes()
    assert gen.sidecar_key(kids) == (gen.fnv1a64(after), len(after))
    text = log_text(twins)
    assert "  Child: Cid I\r\n" in text and "  Child: Cid II\r\n" in text and "  Family member: Cid I\r\n" in text
    repaired = text[text.index("] Repaired 1\r\n"):]
    assert "  Repair: Number duplicate names (Soda I, Soda II...), in the game and the logs\r\n" in repaired
    assert "    Changed: Cid -> Cid I (Male, head 11, body 12, living)\r\n" in repaired
    assert "    Changed: Cid -> Cid II (Female, head 13, body 14, living)\r\n" in repaired
    assert set(json.loads(tree.read_text("utf-8"))["edits"]["entries"]) == {"Cid I|11|12", "Cid II|13|14"}
    again = lt.check(twins, 1)
    assert not [f for f in again.repairs if f.id in (nn.KIND_ID, "logged_renames")], "nothing offered again"


# ---------------------------------------------------------------- the save's Number Names file (vf1numbers.dll's)
def test_the_file_reads_as_the_dll_writes_it(tmp_path):
    path = nn.setting_path(tmp_path, 1)
    assert path == tmp_path / "Virtual Families 1 Patcher" / "Save 1" / "Data" / "Number Names" / \
        "Virtual Families 1 Number Names - Save 1.dat"
    assert nn.read_auto(tmp_path, 1) is True and nn.read_used(tmp_path, 1) == {}, "no file: on, nothing used"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"VF1 NUMBER NAMES v1\nauto\ton\nused\tCid\t2\nused\tZo\xc3\xab\t3\nused\tCid\tx\n")
    assert nn.read_auto(tmp_path, 1) is True and nn.read_used(tmp_path, 1) == {"Cid": {2}, "Zo\u00eb": {3}}
    path.write_bytes(b"\xef\xbb\xbfVF1 NUMBER NAMES v1\r\nauto\toff\r\n")
    assert nn.read_auto(tmp_path, 1) is False, "a BOM and CRLF are read, as the DLL reads them"
    path.write_bytes(b"VF2 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n")
    assert nn.read_auto(tmp_path, 1) is True and nn.read_used(tmp_path, 1) == {}, "not this patcher's file"
    assert nn.render(False, {"Cid": {3, 2}}) == b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\nused\tCid\t3\n"


def test_while_the_earlier_familys_file_waits_the_new_familys_fresh_file_is_the_one(tmp_path):
    """The owner (2026-12-17, "Start a fresh file"): when vf1last.dll could not set the earlier family's Number Names
    file aside, the new family's numbers and setting are in "<name>.new-family.dat" beside it; the patcher reads it."""
    old = nn.setting_path(tmp_path, 1)
    old.parent.mkdir(parents=True)
    old.write_bytes(b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n")
    fresh = old.with_name("Virtual Families 1 Number Names - Save 1" + nn.NEW_FAMILY)
    fresh.write_bytes(b"VF1 NUMBER NAMES v1\n")
    assert nn.setting_path(tmp_path, 1) == fresh
    assert nn.read_auto(tmp_path, 1) is True and nn.read_used(tmp_path, 1) == {}
    second = old.with_name("Virtual Families 1 Number Names - Save 1.new-family-2.dat")
    second.write_bytes(b"VF1 NUMBER NAMES v1\nauto\toff\n")
    assert nn.setting_path(tmp_path, 1) == second, "the newest fresh file (the review of #331)"
    second.unlink()
    fresh.unlink()
    assert nn.setting_path(tmp_path, 1) == old


def test_a_noted_number_names_fresh_file_that_could_not_be_made_shows_nothing_of_the_earlier_family(tmp_path):
    """vf1last.dll could not make the new family's Number Names fresh file and noted it beside itself: the patcher
    reads the note, so the earlier family's setting (off) and numbers are never shown as the new family's; a plain
    line says why."""
    import vf1_last_names as ln
    from test_last_names import noted
    old = nn.setting_path(tmp_path, 1)
    old.parent.mkdir(parents=True)
    old.write_bytes(b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n")
    fresh = old.with_name("Virtual Families 1 Number Names - Save 1.new-family.dat")
    assert nn.waiting_line(tmp_path, 1) is None
    try:
        ln.remember_dll_folders([noted(tmp_path, fresh)])
        assert nn.setting_path(tmp_path, 1) == fresh
        assert nn.read_auto(tmp_path, 1) is True and nn.read_used(tmp_path, 1) == {}
        line = nn.waiting_line(tmp_path, 1)
        assert line and "kept aside" in line and "could not be made yet" in line
    finally:
        ln.remember_dll_folders([])
    assert old.read_bytes() == b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n"


def test_a_number_the_file_keeps_is_never_given_again(twins):
    path = nn.setting_path(twins, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"VF1 NUMBER NAMES v1\nauto\ton\nused\tCid\t2\n")    # a Cid II who died, given at a birth
    wanted = nn.pending(twins, 1)
    assert sorted(wanted.renamed.values()) == ["Cid I", "Cid III"]
    assert wanted.used == {"Cid": {1, 2, 3}}


def test_the_repair_keeps_every_number_in_the_file(twins):
    path = nn.setting_path(twins, 1)
    assert not path.exists()
    lt.repair(twins, 1, {nn.KIND_ID}, processes=Processes(), now=NOW)
    assert path.read_bytes() == b"VF1 NUMBER NAMES v1\nauto\ton\nused\tCid\t1\nused\tCid\t2\n"
    path.write_bytes(b"VF1 NUMBER NAMES v1\nauto\toff\nused\tSoda\t4\n")
    assert nn.read_used(twins, 1) == {"Soda": {4}}
    assert nn.file_after(twins, 1, nn.pending(twins, 1))[2] == \
        b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t1\nused\tCid\t2\nused\tSoda\t4\n", "the setting kept"


def test_a_file_that_is_not_ours_is_never_replaced(twins):
    path = nn.setting_path(twins, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"something else\n")
    fix = next(f for f in lt.check(twins, 1).repairs if f.id == nn.KIND_ID)
    assert path not in [c.path for c in fix.changes]
    lt.repair(twins, 1, {nn.KIND_ID}, processes=Processes(), now=NOW)
    assert path.read_bytes() == b"something else\n"


def test_the_order_is_the_one_asked_for(twins):
    wanted = nn.pending(twins, 1, "youngest")
    assert {k[3]: v for k, v in wanted.renamed.items()} == {1: "Cid I", 0: "Cid II"}
    lt.repair(twins, 1, {nn.KIND_ID}, processes=Processes(), now=NOW, number_order="youngest")
    save = vs.read_save(twins / "Virtual Families1.ldw")
    assert (save.villagers[0].name, save.villagers[4].name) == ("Cid II", "Cid I")


def test_namesakes_of_the_same_looks_keep_their_name_and_are_listed(tmp_path):
    """Two called Cid with the same head, body and sex cannot be told apart in the records: left, never guessed."""
    folder = make_folder(tmp_path, family(dee=("Cid", 0, 11, 12)), birth(1, "Cid", "Male", 11, 12))
    wanted = nn.pending(folder, 1)
    assert wanted.renamed == {}
    assert any("2 family members are called Cid and look the same" in note for note in wanted.notes)
    result = lt.check(folder, 1)
    assert not [f for f in result.repairs if f.id == nn.KIND_ID] and "left as it is: 2 family members" in result.text


def test_a_brother_and_sister_alike_are_numbered_each_by_their_sex(tmp_path):
    """Two Cids of one head and body, a man and a woman: each line with a sex follows its own Cid, and what names a
    Cid without one (a father's line, "Current spouse of Cid", a child's father in the save) is left as it is."""
    history = birth(1, "Cid", "Male", 11, 12) + birth(2, "Cid", "Female", 11, 12) + marriage("Cid") \
        + named_as_father("Cid")
    folder = make_folder(tmp_path, family(dee=("Cid", 1, 11, 12)), history)
    lt.repair(folder, 1, {nn.KIND_ID}, processes=Processes(), now=NOW)
    save = vs.read_save(folder / "Virtual Families1.ldw")
    man, woman = save.villagers[0].name, save.villagers[4].name
    assert {man, woman} == {"Cid I", "Cid II"}
    text = log_text(folder)
    assert f"  Child: {man}\r\n    Sex: Male\r\n" in text and f"  Child: {woman}\r\n    Sex: Female\r\n" in text
    assert f"  Family member: {man}\r\n    Age: 30\r\n    Sex: Male\r\n" in text
    assert "  Current spouse of Cid: Fay\r\n" in text and "  Father: Cid\r\n" in text
    assert save.villagers[2].parent1_name == "Cid"


def test_the_cut_names_are_restored_first_and_the_numbering_planned_again(tmp_path):
    """The heir's name was cut to "Maximilian Fi" and his sister is called that too: restoring his whole name leaves
    nobody to number, so only the restore is written and logged."""
    history = birth(1, FULL, "Male", 11, 12) + birth(2, CUT, "Female", 13, 14)
    folder = make_folder(tmp_path, family(cid=CUT, dee=(CUT, 1, 13, 14)), history)
    result = lt.check(folder, 1)
    assert {f.id for f in result.repairs} >= {cn.KIND_ID, nn.KIND_ID}
    done = lt.repair(folder, 1, {cn.KIND_ID, nn.KIND_ID}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [cn.KIND_ID]
    save = vs.read_save(folder / "Virtual Families1.ldw")
    assert (save.villagers[0].name, save.villagers[4].name) == (FULL, CUT)
    text = log_text(folder)
    assert "Number duplicate names" not in text.split("] Repaired 1")[1]


# ------------------------------------------------------------------ the windows


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


@pytest.fixture
def tk_root():
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


class FakeApp:
    def __init__(self, root):
        self.root = root
        self.tree_style = None
        self.tree_window = {}
        self.logged = []

    def _run_with_wait(self, label, func):
        return func()

    def _save_settings(self):
        pass

    def _append_log(self, text):
        self.logged.append(text)


def tree_editor(tk_root, folder, order="appearance"):
    import vf1_family_tree as ft
    import vf1_family_tree_window as w
    village = gen.load_village(folder, gen.GAME, 1, remember=True)
    app = FakeApp(tk_root)
    edits = ft.Edits()
    edits.number_order = order
    editor = w.TreeEditor(app, folder, gen.GAME, 1, gen.GAME_TITLE, None, village, edits)
    editor.withdraw()
    return editor, app


@pytest.mark.parametrize("answer", [False, True])
def test_the_tree_asks_before_numbering_the_save_and_cancel_changes_nothing(tk_root, twins, monkeypatch, answer):
    import vf1_family_tree_window as w
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    asked, shown = [], []
    monkeypatch.setattr(w.messagebox, "askokcancel", lambda title, text, **k: asked.append(text) or answer)
    monkeypatch.setattr(w.messagebox, "showinfo", lambda title, text, **k: shown.append(text))
    monkeypatch.setattr(w.messagebox, "showerror", lambda title, text, **k: shown.append("ERROR " + text))
    editor, app = tree_editor(tk_root, twins, "youngest")
    try:
        before = files(twins)
        editor._number_names()
        assert editor.edits.number_names, "numbered on the tree either way"
        assert len(asked) == 1 and "Also number them in the game's save and logs?" in asked[0]
        assert "by age now, youngest first" in asked[0]
        if not answer:
            assert {k: v for k, v in files(twins).items() if not k.endswith(".json") and "Family Tree" not in k} == {
                k: v for k, v in before.items() if not k.endswith(".json") and "Family Tree" not in k}
            assert not (twins / sb.BACKUPS_FOLDER).exists() and shown == [] and app.logged == []
            return
        save = vs.read_save(twins / "Virtual Families1.ldw")
        assert (save.villagers[0].name, save.villagers[4].name) == ("Cid II", "Cid I"), "the tree's order"
        assert sb.list_backups(twins)[0].label.endswith("(before repair)")
        assert shown and shown[-1].startswith("2 family members numbered in the save and the logs")
        assert app.logged and "Number Duplicate Names (Family Tree Maker)" in app.logged[0] and "Cid -> Cid I" in \
            app.logged[0]
        assert "] Repaired 1\r\n" in log_text(twins)
        assert {p.name for p in editor.village.known() if p.alive} >= {"Cid I", "Cid II"}
    finally:
        editor.destroy()


def test_the_tree_sends_the_player_to_repair_first_while_a_cut_name_is_in_the_save(tk_root, tmp_path, monkeypatch):
    import vf1_family_tree_window as w
    history = birth(1, FULL, "Male", 11, 12) + birth(2, CUT, "Female", 13, 14)
    folder = make_folder(tmp_path, family(cid=CUT, dee=(CUT, 1, 13, 14)), history)
    shown = []
    monkeypatch.setattr(w.messagebox, "askokcancel", lambda *a, **k: True)
    monkeypatch.setattr(w.messagebox, "showinfo", lambda title, text, **k: shown.append(text))
    editor, app = tree_editor(tk_root, folder)
    try:
        before = files(folder)
        editor._number_names()
        assert shown and "Restore them first with Repair Saves & Logs" in shown[0]
        assert (folder / "Virtual Families1.ldw").read_bytes() == before["Virtual Families1.ldw"]
    finally:
        editor.destroy()


def test_the_checklist_shows_both_rows_and_the_run_log_gets_every_change(tk_root, tmp_path, monkeypatch):
    import vf1_patcher_gui as gui
    history = birth(1, "Cid", "Male", 11, 12) + birth(2, "Cid", "Female", 13, 14)
    folder = make_folder(tmp_path, family(dee=("Cid", 1, 13, 14)), history)
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    app = gui.VF1PatcherGUI(tk_root)
    app._open_work_wait = lambda label: None
    dialog = app.repair_saves_and_logs()
    dialog._vf1_start()
    checklist = next(w for w in walk(tk_root) if hasattr(w, "_vf1_ticks"))
    ticks = dict((fix_id, var.get()) for fix_id, var in checklist._vf1_ticks)
    assert ticks.get(nn.KIND_ID) is True
    texts = [str(w.cget("text")) for w in walk(checklist) if w.winfo_class() in ("TLabel", "TCheckbutton")]
    assert any(t.startswith("Number duplicate names (Soda I, Soda II...), in the game and the logs: 2 found")
               for t in texts)
    assert any(t.startswith("Restore names the Details screen cut short: no name in the save") for t in texts)
    for fix_id, var in checklist._vf1_ticks:
        var.set(fix_id == nn.KIND_ID)
    checklist._vf1_start()
    assert shown[-1][0] == "showinfo" and "Cid -> Cid I" in shown[-1][1][1]
    run_log = app.log_text.get("1.0", "end")
    assert "Repair Saves & Logs: Save 1" in run_log and "Cid -> Cid II" in run_log and "(before repair)" in run_log


# ---------------------------------------------------------------- the save's automatic numbering setting (Repair)
def test_the_auto_tick_follows_the_virtual_villagers_rule():
    import vf1_patcher_gui as gui
    assert gui.auto_number_tick(True, True, False, False) == (True, True), "on with names: ticked by the setting"
    assert gui.auto_number_tick(True, True, True, False) == (True, False), "a tick the player made stays theirs"
    assert gui.auto_number_tick(False, True, True, True) == (False, False), "off: the setting's tick taken back"
    assert gui.auto_number_tick(False, True, True, False) == (True, False), "off: the player's tick stays"
    assert gui.auto_number_tick(True, False, False, False) == (False, False), "nothing to number"


def test_the_setting_is_kept_with_the_numbers_and_refused_while_the_game_runs(twins):
    path = nn.setting_path(twins, 1)
    assert lt.save_number_auto(twins, 1, True, processes=Processes()) is False, "no file is on: nothing to write"
    assert not path.exists()
    assert lt.save_number_auto(twins, 1, False, processes=Processes()) is True
    assert path.read_bytes() == b"VF1 NUMBER NAMES v1\nauto\toff\n" and nn.read_auto(twins, 1) is False
    path.write_bytes(b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n")
    with pytest.raises(lt.GameRunning):
        lt.save_number_auto(twins, 1, True, processes=Processes(running=True))
    assert lt.save_number_auto(twins, 1, True, processes=Processes()) is True
    assert path.read_bytes() == b"VF1 NUMBER NAMES v1\nauto\ton\nused\tCid\t2\n", "the numbers kept"
    path.write_bytes(b"something else\n")
    with pytest.raises(lt.LogToolError, match="not this patcher's file"):
        lt.save_number_auto(twins, 1, False, processes=Processes())
    assert path.read_bytes() == b"something else\n"


@pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ form is Windows'")
def test_the_file_is_read_past_max_path_as_the_other_save_tools_read_theirs(tmp_path, monkeypatch):
    """A save folder whose Number Names file lies past MAX_PATH (260 characters), on a machine without long paths
    (tests/test_save_long_paths.py no_long_paths): the file is read in the long-path form (vf1_long_paths), as the
    repair writer and the other save tools read theirs, so its "off" stays off, its numbers count, the numbering's
    repair knows the bytes it replaces and the setting can be changed (Codex on the Virtual Families 2 patcher's
    #732)."""
    from test_save_long_paths import no_long_paths
    import vf1_long_paths as lp
    folder = tmp_path / ("d" * max(1, 200 - len(str(tmp_path)) - 1))
    path = nn.setting_path(folder, 1)
    assert not lp.too_long(folder) and lp.too_long(path)
    lp.long_path(path.parent).mkdir(parents=True)
    data = b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\n"
    lp.long_path(path).write_bytes(data)
    no_long_paths(monkeypatch)
    assert nn.read_auto(folder, 1) is False and nn.read_used(folder, 1) == {"Cid": {2}}
    assert nn.file_after(folder, 1, nn.Numbering(used={"Cid": {2, 3}})) == (
        path, data, b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid\t2\nused\tCid\t3\n")
    assert lt.save_number_auto(folder, 1, True, processes=Processes()) is True
    assert lp.long_path(path).read_bytes() == b"VF1 NUMBER NAMES v1\nauto\ton\nused\tCid\t2\n"


def test_a_repair_of_the_setting_alone_backs_the_save_folder_up_first(twins):
    # The Virtual Villagers patcher's Repair backs the save folder up whatever is ticked (approve_repair).
    with pytest.raises(lt.GameRunning):
        lt.back_up(twins, processes=Processes(running=True))
    done = lt.back_up(twins, processes=Processes())
    assert done.backup_folder.is_dir() and any(done.backup_folder.rglob("*.*"))


class StartsDuringBackup(Processes):
    """The game is not running when Repair starts, and is started while the backup is made."""
    def __init__(self):
        super().__init__()
        self.calls = 0

    def find(self, exe_name):
        self.calls += 1
        return [4242] if self.calls > 1 else []


@pytest.fixture
def numbered(tmp_path):
    """A family with a numbered name in the save (Dee II), no Number Names file and nobody to number."""
    history = birth(1, "Cid", "Male", 11, 12) + birth(2, "Dee II", "Female", 13, 14) + DEATH_ANN + marriage("Cid")
    return make_folder(tmp_path, family(dee=("Dee II", 1, 13, 14)), history)


def test_every_repair_keeps_every_number_in_use_after_the_backup(numbered):
    # As the Virtual Villagers patcher's Repair (record_used when the numbering does not run): a number a family member
    # carries is kept in the save's Number Names file, so vf1numbers.dll never gives it again, even once they are gone.
    path = nn.setting_path(numbered, 1)
    assert not path.exists()
    lt.back_up(numbered, processes=Processes(), slot=1)
    assert path.read_bytes() == b"VF1 NUMBER NAMES v1\nauto\ton\nused\tDee\t2\n"
    path.write_bytes(b"VF1 NUMBER NAMES v1\nauto\toff\nused\tSoda\t4\n")
    lt.back_up(numbered, processes=Processes(), slot=1, now=NOW)
    assert path.read_bytes() == b"VF1 NUMBER NAMES v1\nauto\toff\nused\tDee\t2\nused\tSoda\t4\n", "the setting kept"
    path.write_bytes(b"something else\n")
    lt.back_up(numbered, processes=Processes(), slot=1, now=datetime(2026, 12, 13, 12, 5, 0))
    assert path.read_bytes() == b"something else\n", "a file that is not the patcher's is never replaced"


def test_a_repair_of_another_kind_keeps_every_number_in_use_too(tmp_path):
    history = birth(1, FULL, "Male", 11, 12) + birth(2, "Dee II", "Female", 13, 14) + DEATH_ANN + marriage(CUT)
    folder = make_folder(tmp_path, family(cid=CUT, dee=("Dee II", 1, 13, 14)), history,
                         older=family(cid=FULL, dee=("Dee II", 1, 13, 14)))
    done = lt.repair(folder, 1, {cn.KIND_ID}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [cn.KIND_ID]
    assert nn.setting_path(folder, 1).read_bytes() == b"VF1 NUMBER NAMES v1\nauto\ton\nused\tDee\t2\n"


def test_a_game_started_during_the_backup_stops_the_repair_with_the_backup_kept(numbered):
    # As the Virtual Villagers patcher's approve_repair: the game checked again once the backup is made, before any
    # change (the numbers, the setting or the answers).
    with pytest.raises(lt.GameRunning):
        lt.back_up(numbered, processes=StartsDuringBackup(), slot=1, now=NOW)
    assert len(sb.list_backups(numbered)) == 1, "the backup is kept"
    assert not nn.setting_path(numbered, 1).exists(), "nothing changed"


def test_a_ticked_repair_with_nothing_left_to_do_changes_nothing_and_says_so(numbered):
    before = files(numbered)
    with pytest.raises(lt.NothingToRepair):
        lt.repair(numbered, 1, {nn.KIND_ID}, processes=Processes(), now=NOW)
    assert issubclass(lt.NothingToRepair, lt.LogToolError)
    assert files(numbered) == before and sb.list_backups(numbered) == []


def test_a_ticked_repair_that_turns_out_empty_still_backs_up_and_keeps_the_setting(tk_root, tmp_path, monkeypatch):
    # The Virtual Villagers patcher's Repair has no such refusal: it backs up and keeps the setting all the same.
    import vf1_patcher_gui as gui
    history = birth(1, "Cid", "Male", 11, 12) + birth(2, "Cid", "Female", 13, 14)
    folder = make_folder(tmp_path, family(dee=("Cid", 1, 13, 14)), history)
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    app = gui.VF1PatcherGUI(tk_root)
    app._open_work_wait = lambda label: None
    dialog = app.repair_saves_and_logs()
    dialog._vf1_start()
    checklist = next(w for w in walk(tk_root) if hasattr(w, "_vf1_ticks"))
    checklist._vf1_number_auto.set(False)
    for fix_id, var in checklist._vf1_ticks:
        var.set(fix_id == nn.KIND_ID)
    # Before Repair is pressed, the duplicate is gone (renamed in the game): the ticked numbering has nothing to do.
    (folder / "Virtual Families1.ldw").write_bytes(family(dee=("Dee", 1, 13, 14)))
    checklist._vf1_start()
    kind, (_title, report) = shown[-1]
    assert kind == "showinfo", shown[-1]
    assert report.startswith("Number family members who share a name automatically: off.\nBackup: "), report
    assert len(sb.list_backups(folder)) == 1 and sb.list_backups(folder)[0].label.endswith("(before repair)")
    assert nn.read_auto(folder, 1) is False


def test_the_checklist_holds_the_numbering_while_automatic_and_keeps_the_setting(tk_root, tmp_path, monkeypatch):
    import vf1_patcher_gui as gui
    history = birth(1, "Cid", "Male", 11, 12) + birth(2, "Cid", "Female", 13, 14)
    folder = make_folder(tmp_path, family(dee=("Cid", 1, 13, 14)), history)
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    app = gui.VF1PatcherGUI(tk_root)
    app._open_work_wait = lambda label: None
    dialog = app.repair_saves_and_logs()
    dialog._vf1_start()
    checklist = next(w for w in walk(tk_root) if hasattr(w, "_vf1_ticks"))
    rows = dict(checklist._vf1_rows)
    ticks = dict(checklist._vf1_ticks)
    assert str(rows["number_names_auto"].cget("text")).startswith("Number family members who share a name "
                                                                    "automatically")
    assert checklist._vf1_number_auto.get() is True, "no file: on"
    assert ticks[nn.KIND_ID].get() is True and rows[nn.KIND_ID].instate(["disabled"]), "held ticked while on"
    checklist._vf1_number_auto.set(False)
    assert not rows[nn.KIND_ID].instate(["disabled"]) and ticks[nn.KIND_ID].get() is True, "the default tick stays"
    ticks[nn.KIND_ID].set(False)
    for fix_id, var in checklist._vf1_ticks:
        var.set(False)
    before = {p for p in folder.rglob("*") if p.is_file()}
    checklist._vf1_start()                      # only the setting changed: a Repair as VV's, backed up first
    kind, (title, report) = shown[-1]
    assert kind == "showinfo" and title == "Repair Saves & Logs"
    assert report.startswith("Number family members who share a name automatically: off.\nBackup: "), report
    backups = [p for p in folder.rglob("*") if p.is_file() and p not in before and "Backups" in p.parts]
    assert backups, "the save folder was backed up first"
    assert nn.read_auto(folder, 1) is False and nn.setting_path(folder, 1).read_bytes() == \
        b"VF1 NUMBER NAMES v1\nauto\toff\n"
    assert "Number family members who share a name automatically: off." in app.log_text.get("1.0", "end")


# ---------------------------------------------------------------- a link in the way, a setting not kept, read again
def junction(link, target) -> None:
    """A directory junction (mklink /J) at ``link`` naming ``target``; skips the test where none can be made."""
    import subprocess
    made = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if made.returncode != 0:
        pytest.skip("mklink /J is not available here: " + made.stdout + made.stderr)


def test_the_setting_is_never_written_through_a_link(twins, tmp_path):
    # As every other writer of the save folder: a junction on the way would put the file outside the save.
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    data = nn.setting_path(twins, 1).parent
    data.parent.mkdir(parents=True)
    junction(data, elsewhere)
    with pytest.raises(lt.LogToolError, match="is a link"):
        lt.save_number_auto(twins, 1, False, processes=Processes())
    assert list(elsewhere.iterdir()) == [], "nothing written where the link points"
    fix = next(f for f in lt.check(twins, 1).repairs if f.id == nn.KIND_ID)
    assert nn.setting_path(twins, 1) not in [c.path for c in fix.changes], "nor by the numbering"


def test_the_numbers_in_use_are_never_written_through_a_link(tmp_path):
    # Codex on #305: every Repair keeps the numbers in use (_used_change), and a junction on the way would put the file
    # (or replace one, never backed up) outside the save: a Repair with nothing ticked, and one of another kind.
    history = birth(1, FULL, "Male", 11, 12) + birth(2, "Dee II", "Female", 13, 14) + DEATH_ANN + marriage(CUT)
    folder = make_folder(tmp_path / "save", family(cid=CUT, dee=("Dee II", 1, 13, 14)), history,
                         older=family(cid=FULL, dee=("Dee II", 1, 13, 14)))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    data = nn.setting_path(folder, 1).parent
    data.parent.mkdir(parents=True, exist_ok=True)
    junction(data, elsewhere)
    lt.back_up(folder, processes=Processes(), slot=1, now=NOW)
    assert list(elsewhere.iterdir()) == [], "nothing written where the link points"
    done = lt.repair(folder, 1, {cn.KIND_ID}, processes=Processes(), now=datetime(2026, 12, 13, 12, 5, 0))
    assert [f.id for f in done.done] == [cn.KIND_ID]
    assert list(elsewhere.iterdir()) == [], "nor by a repair of another kind"
    (elsewhere / nn.setting_path(folder, 1).name).write_bytes(b"VF1 NUMBER NAMES v1\nauto\ton\n")
    lt.back_up(folder, processes=Processes(), slot=1, now=datetime(2026, 12, 13, 12, 10, 0))
    assert (elsewhere / nn.setting_path(folder, 1).name).read_bytes() == b"VF1 NUMBER NAMES v1\nauto\ton\n", \
        "a file where the link points is never replaced"


def checklist_for(tk_root, tmp_path, monkeypatch, folder):
    import vf1_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    app = gui.VF1PatcherGUI(tk_root)
    app._open_work_wait = lambda label: None
    app.repair_saves_and_logs()._vf1_start()
    checklist = next(w for w in walk(tk_root) if hasattr(w, "_vf1_ticks"))
    for _fix_id, var in checklist._vf1_ticks:
        var.set(False)
    return app, checklist, shown


def test_a_setting_not_kept_is_said_in_the_summary_and_the_run_log(tk_root, tmp_path, monkeypatch):
    history = birth(1, "Cid", "Male", 11, 12) + birth(2, "Cid", "Female", 13, 14)
    folder = make_folder(tmp_path, family(dee=("Cid", 1, 13, 14)), history)
    app, checklist, shown = checklist_for(tk_root, tmp_path, monkeypatch, folder)
    checklist._vf1_number_auto.set(False)

    def refused(*args, **kwargs):
        raise lt.LogToolError("the disk is full")

    monkeypatch.setattr(lt, "save_number_auto", refused)
    checklist._vf1_start()
    not_kept = "The numbering setting was not kept. the disk is full"
    assert shown[-1][0] == "showinfo" and not_kept in shown[-1][1][1], shown
    assert not_kept in app.log_text.get("1.0", "end")
    assert nn.read_auto(folder, 1) is True


def test_the_setting_is_read_again_at_each_repair(tk_root, tmp_path, monkeypatch):
    # The setting kept meanwhile (another Repair, or the Family Tree Maker's): this Repair has no change to report.
    history = birth(1, "Cid", "Male", 11, 12) + birth(2, "Cid", "Female", 13, 14)
    folder = make_folder(tmp_path, family(dee=("Cid", 1, 13, 14)), history)
    app, checklist, shown = checklist_for(tk_root, tmp_path, monkeypatch, folder)
    checklist._vf1_number_auto.set(False)
    lt.save_number_auto(folder, 1, False, processes=Processes())
    checklist._vf1_start()
    assert not any("automatically: off." in str(args) for _kind, args in shown), shown
    assert "automatically: off." not in app.log_text.get("1.0", "end")
