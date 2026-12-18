"""Number Duplicate Names Automatically (the NumberNamesAutomatically setting; docs/NUMBER_NAMES.md): vf1numbers.dll
numbers a baby named like a living family member at the conception ("Cid Hunter" is born "Cid Hunter II"), a port of
the Virtual Villagers Fun Patcher's "VVFP Number Names.dll" (native/vvfp_number_names; its
tests/test_auto_number_names.py).

* The DLL's numbering and its file (native/vf1numbers/number_names.h), built and run natively through
  native/vf1numbers/numbers_harness.cpp, which includes the shipped source.
* vf1last.dll's side, the REAL vf1last.dll on the REAL vanilla executable in Unicorn (tests/last_names_scenarios.py):
  it loads vf1numbers.dll only while the setting is on, asks it right after a baby's last name with the baby's whole
  name and everyone living at home, writes the number into the baby's name and its Family Tree record, and tells the
  DLL the number it gave. vf1numbers.dll's three functions are stood in for there (NumbersStandIn).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT  # noqa: E402

VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
SRC = ROOT / "native" / "vf1numbers"
HARNESS_CHECKS = 45
NUMBERS_FILE = ("Virtual Families 1 Patcher\\Save 1\\Data\\Number Names\\"
                "Virtual Families 1 Number Names - Save 1.dat")


# ===================================================================== always
def test_manifest_row():
    m = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in m["settings"] if s["id"] == "NumberNamesAutomatically")
    assert row["label"] == "Number Duplicate Names Automatically" and row["category"] == "main"
    assert row["default"] is False and row["requires"] == ["LastNames"]
    assert row["files"] == [{"source": "vf1numbers.dll", "target": "Virtual Families 1 Patcher Files/vf1numbers.dll"}]
    assert "Virtual Families 1 Patcher\\Save N\\Data\\Number Names" in row["description"]
    assert "Off by default; Select All Patches and Owner's Defaults tick it." in row["description"]
    assert "On by default" not in row["description"]
    ids = [s["id"] for s in m["settings"]]
    assert ids.index("NumberNamesAutomatically") == ids.index("LastNames") + 1


def test_off_by_default_on_in_owners_defaults_and_select_all():
    """The owner, 2026-12-17 ("Off by default"): Number Duplicate Names Automatically is off in Default Patches;
    Owner's Defaults still ticks it, and Select All Patches ticks it (a Main Patch, not Experimental)."""
    import vf1_patcher as vp
    import vf1_patcher_gui as gui
    import argparse
    settings = vp.manifest_settings(json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8")))
    assert settings["NumberNamesAutomatically"].default is False
    assert "NumberNamesAutomatically" not in vp.resolve_enabled_settings(settings, argparse.Namespace())
    assert "NumberNamesAutomatically" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS      # Owner's Defaults ticks it
    assert "NumberNamesAutomatically" in vp.select_all_selection(settings)


def test_the_new_dll_holds_no_game_address():
    for name in ("vf1numbers.cpp", "number_names.h"):
        text = (SRC / name).read_text(encoding="utf-8")
        assert not re.search(r"0x4[0-9A-Fa-f]{5}\b|0x5[0-9A-Fa-f]{5}\b", text), name


def test_vf1last_asks_it_only_while_the_setting_is_on_and_right_after_the_last_name():
    cpp = (ROOT / "native" / "vf1last" / "vf1last.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert 'GetPrivateProfileIntW(L"Patches", L"NumberNamesAutomatically", 0, path) != 1) return;' in cpp
    assert 'L"vf1numbers.dll"' in cpp
    for export in ("VF1Numbers_Next", "VF1Numbers_Numeral", "VF1Numbers_Given"):
        assert f'GetProcAddress(numbers, "{export}")' in cpp
    born = cpp[cpp.index("static bool GiveBorn("):]
    born = born[:born.index("\n}\n")]
    assert born.index("GiveBornLast(") < born.index("NumberBorn(child, inTree);")
    number = cpp[cpp.index("static void NumberBorn("):cpp.index("static bool GiveBorn(")]
    assert "CurrentPeep" not in number, "a child 7..28 is numbered too (PutName: ChangeName, which vf1kids follows)"
    assert number.index("PutName(child, stored, inTree);") < number.index("NumbersGiven(")


def test_the_file_is_the_patchers():
    import vf1_number_names as nn
    source = (SRC / "vf1numbers.cpp").read_text(encoding="utf-8")
    assert f'#define NN_HEADER "{nn.SETTING_HEADER}"' in source
    last = (ROOT / "native" / "vf1last" / "vf1last.cpp").read_text(encoding="utf-8")
    assert '"\\\\Data\\\\Number Names\\\\Virtual Families 1 Number Names - Save "' in last
    assert nn.setting_path(Path("F"), 1) == Path("F") / NUMBERS_FILE.replace("\\", os.sep)


def test_the_header_is_the_vf2_patchers_word_for_word_but_its_name():
    text = (SRC / "number_names.h").read_text(encoding="utf-8")
    assert "runtime/native/b200numbers/b200numbers.cpp" in text and "#error" in text


# ===================================================================== native harness
@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("vf1numbers-build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_numbers.bat"), "harness"],
                       capture_output=True, text=True, env=dict(os.environ, VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"dll": out / "vf1numbers.dll", "exe": out / "numbers_harness.exe"}


def test_the_shipped_dll_exports_its_entry_points(harness):
    data = harness["dll"].read_bytes()
    for name in (b"VF1Numbers_Next", b"VF1Numbers_Numeral", b"VF1Numbers_Given", b"VF1Numbers_Status"):
        assert name in data


def test_every_harness_check_passes(harness, tmp_path):
    r = subprocess.run([str(harness["exe"]), str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("  ok   ") == HARNESS_CHECKS and "FAIL" not in r.stdout, r.stdout
    assert r.stdout.strip().endswith(f"{HARNESS_CHECKS} checks, 0 failed")


# ===================================================================== vf1last.dll in Unicorn
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("pefile")
    pytest.importorskip("unicorn")
    from test_family_history import _env, need_toolchain, vanilla_exe
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("last_numbers_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_last.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr
    return {"exe": exe, "dll": out / "vf1last.dll"}


def family(built, numbers, mother="Ann Hopkins", father="Bob Hunter", **kw):
    from last_names_scenarios import LastNamesWorld
    w = LastNamesWorld(built["exe"], built["dll"], numbers=numbers, **kw)
    w.start_family(0, mother, 1, 26)
    w.set_villager(1, father, 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    return w


def stand_in(**kw):
    from last_names_scenarios import NumbersStandIn
    return NumbersStandIn(**kw)


def born(w, names=("Cid",), rolls=(99, 99)):
    w.conceive(rolls=list(rolls), names=list(names))
    return [w.name(s) for s in w.spawned]


def test_off_loads_nothing_and_numbers_nothing(built):
    w = family(built, None)
    w.add_child(2, "Cid Hunter", 0)
    assert born(w) == ["Cid Hunter"]
    assert w.loaded == [] and w.status()["numbered"] == 0


def test_a_baby_named_like_a_living_family_member_takes_the_next_number(built):
    numbers = stand_in()
    w = family(built, numbers)
    assert [p for p in w.loaded if p.lower().endswith("\\vf1numbers.dll")], w.loaded
    w.add_child(2, "Cid Hunter", 0)
    assert born(w) == ["Cid Hunter II"]
    assert "Cid Hunter II" in w.tree_names() and "Cid Hunter" in w.tree_names(), "the older Cid keeps the name"
    asked = [c for c in numbers.calls if c[0] == "next"][-1]
    assert asked[1].endswith("\\" + NUMBERS_FILE) and asked[2] == "Cid Hunter", "after the last name"
    assert sorted(asked[3]) == ["Ann Hopkins", "Bob Hunter", "Cid Hunter"], "everyone living at home but the baby"
    assert numbers.calls[-1] == ("given", asked[1], "Cid Hunter", 2)
    assert w.status()["numbered"] == 1


def test_a_name_no_one_else_has_is_kept(built):
    numbers = stand_in()
    w = family(built, numbers)
    w.add_child(2, "Dee Hunter", 1)
    assert born(w) == ["Cid Hunter"]
    assert not [c for c in numbers.calls if c[0] == "given"]


def test_a_number_the_file_keeps_is_never_given_again(built):
    numbers = stand_in(used={"Cid Hunter": {1, 2}})
    w = family(built, numbers)
    assert born(w) == ["Cid Hunter III"], "a dead Cid Hunter II's number"


def test_twins_are_each_asked(built):
    numbers = stand_in()
    w = family(built, numbers)
    w.add_child(2, "Cid Hunter", 0)
    assert born(w, names=("Cid", "Dee"), rolls=(0, 99)) == ["Cid Hunter II", "Dee Hunter"]


def test_twins_named_alike_are_numbered_though_neither_is_delivered_yet(built):
    """Impregnate spawns every baby at the conception not present (+0x13574 = 0, its slot in gs+0x1B120..28); the
    delivery makes it present (docs/vf1-save-format.md). The conception's hook numbers them after Impregnate, so the
    second of twins named like the first is a namesake all the same; a slot that is merely not present (a stale name
    there) is still none."""
    from last_names_scenarios import L
    numbers = stand_in()
    w = family(built, numbers)
    w.set_villager(29, "Cid Hunter", 0, present=0)      # not in the game: never a namesake
    assert born(w, names=("Cid", "Cid"), rolls=(0, 99)) == ["Cid Hunter", "Cid Hunter II"]
    assert [w.e.read(w.villager(s) + L.VILLAGER_PRESENT, 1)[0] for s in w.spawned] == [0, 0], "not delivered yet"
    assert [c for c in numbers.calls if c[0] == "given"] == [("given", numbers.calls[-1][1], "Cid Hunter", 2)]
    assert w.status()["numbered"] == 1


def test_a_numbered_name_with_no_room_is_kept(built):
    numbers = stand_in()
    w = family(built, numbers, father="Bob Huntington")
    w.add_child(2, "Cidalia Huntington", 1)
    assert born(w, names=("Cidalia",)) == ["Cidalia Huntington"], "21 bytes: past the game's 18"
    assert not [c for c in numbers.calls if c[0] == "given"]


def test_with_long_names_the_numbered_name_is_kept_whole(built):
    numbers = stand_in()
    w = family(built, numbers, father="Bob Huntington", long_names=True)
    w.add_child(2, "Cidalia Huntington", 1)
    assert born(w, names=("Cidalia",)) == ["Cidalia Huntington II"]
    assert len(w.stored_name(w.spawned[0])) <= 18, "the save keeps the short form"


@pytest.mark.parametrize("numbering", ["on", "off"])
def test_a_new_family_moves_the_earlier_familys_number_names_file_aside_with_numbering_on_or_off(built, numbering):
    """A new family (here the founder of an empty Family Tree) starts with no Number Names file, whether or not
    Number Duplicate Names Automatically is on now: with it off the earlier family's used numbers and its per-save
    "auto" setting would wait there for the day it is turned on again. Moved aside, never deleted."""
    from last_names_scenarios import SAVE_DIR, LastNamesWorld
    w = LastNamesWorld(built["exe"], built["dll"], numbers=stand_in() if numbering == "on" else None)
    path = SAVE_DIR + "\\" + NUMBERS_FILE
    old = b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid Hunter\t2\n"
    w.fs.mkdirs(path.rsplit("\\", 1)[0])
    w.fs.write(path, old)
    w.set_family_name("Hopkins")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    assert w.fs.key(path) not in w.fs.files
    assert w.fs.files[w.fs.key(path[:-len(".dat")] + ".earlier-1.dat")] == old, "moved aside, never deleted"


def test_a_number_names_file_that_cannot_be_set_aside_gives_the_new_family_a_fresh_one(built):
    """The owner (2026-12-17, "Start a fresh file"), as for the Last Names file: the earlier family's Number Names file
    held open by another program stays exactly as it was, the new family's numbers go to a fresh file beside it,
    "<name>.new-family.dat", and after a restart that fresh file is still the one vf1numbers.dll is given."""
    from last_names_scenarios import SAVE_DIR, LastNamesWorld
    from route_seams import earlier_aside_line, held_open
    numbers = stand_in()
    w = LastNamesWorld(built["exe"], built["dll"], numbers=numbers)
    path = SAVE_DIR + "\\" + NUMBERS_FILE
    fresh = path[:-len(".dat")] + ".new-family.dat"
    old = b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid Hunter\t2\n"
    w.fs.write(path, old)
    held_open(w.route_seams(), path)
    w.set_family_name("Hopkins")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    assert w.fs.read(path) == old and w.fs.read(fresh) == b"VF1 NUMBER NAMES v1\n"
    notes = w.route_seams().notes
    assert earlier_aside_line(path, 32) in notes
    assert (f"So the new family starts a fresh file, {fresh}: {path} is never read or written for the new family.\r\n"
            in notes)
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    born(w)
    assert numbers.calls and {c[1].lower() for c in numbers.calls} == {fresh.lower()}

    numbers = stand_in()                                # the game closed and started again, the file still held
    again = LastNamesWorld(built["exe"], built["dll"], numbers=numbers)
    again.fs.files.update(w.fs.files)
    again.fs.dirs |= w.fs.dirs
    held_open(again.route_seams(), path)
    again.set_family_name("Hopkins")
    again.start_family(0, "Ann Hopkins", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    born(again)
    assert numbers.calls and {c[1].lower() for c in numbers.calls} == {fresh.lower()}
    assert again.fs.read(path) == old


def test_a_number_names_fresh_file_only_noted_is_still_the_one_given_after_a_restart(built):
    """The earlier family's Number Names file held open, and its fresh file cannot be made either (the save's folder
    denies it): the note beside vf1last.dll alone keeps it. After a restart (the file still held, the fresh file can be
    made now) vf1numbers.dll is given that fresh file, never the earlier family's, which stays byte for byte."""
    from last_names_scenarios import SAVE_DIR, LastNamesWorld
    from route_seams import held_open
    marks = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1last.new-family.txt"
    numbers = stand_in()
    w = LastNamesWorld(built["exe"], built["dll"], numbers=numbers)
    path = SAVE_DIR + "\\" + NUMBERS_FILE
    fresh = path[:-len(".dat")] + ".new-family.dat"
    old = b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid Hunter\t2\n"
    w.fs.write(path, old)
    seams = w.route_seams()
    held_open(seams, path)
    w.fs.mkdirs(marks.rsplit("\\", 1)[0])               # the folder vf1last.dll is in
    previous = w.e.imports["CreateFileA"]

    def create(e):                                      # the fresh file (and its temporary file) cannot be made
        if w.fs.key(e.cstr(e.arg(0))).startswith(w.fs.key(fresh)) and e.arg(4) != 3:
            seams.set_error(5)
            return 0xFFFFFFFF, 28
        return previous(e)
    w.e.imports["CreateFileA"] = create
    w.set_family_name("Hopkins")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    assert w.fs.read(fresh) is None and w.fs.read(path) == old
    assert w.fs.read(marks) == (fresh + "\r\n").encode(), "noted only"

    numbers = stand_in()                                # the game closed and started again, the file still held
    again = LastNamesWorld(built["exe"], built["dll"], numbers=numbers)
    again.fs.files.update(w.fs.files)
    again.fs.dirs |= w.fs.dirs
    held_open(again.route_seams(), path)
    again.set_family_name("Hopkins")
    again.start_family(0, "Ann Hopkins", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    born(again)
    assert numbers.calls and {c[1].lower() for c in numbers.calls} == {fresh.lower()}
    assert again.fs.read(path) == old and again.fs.read(fresh) == b"VF1 NUMBER NAMES v1\n"


def test_a_number_names_note_that_cannot_be_read_never_gives_the_earlier_familys_file(built):
    """Codex on #331 (comment 4983060220), for Number Names: the fresh file only noted; after a restart the note is
    held open by another program. vf1numbers.dll is never given the earlier family's file (no file at all, so only the
    living namesakes count), and that file stays byte for byte; once the note can be read, the fresh file is given."""
    from last_names_scenarios import SAVE_DIR, LastNamesWorld
    from route_seams import held_open
    marks = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1last.new-family.txt"
    w = LastNamesWorld(built["exe"], built["dll"], numbers=stand_in())
    path = SAVE_DIR + "\\" + NUMBERS_FILE
    fresh = path[:-len(".dat")] + ".new-family.dat"
    old = b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid Hunter\t2\n"
    w.fs.write(path, old)
    seams = w.route_seams()
    held_open(seams, path)
    w.fs.mkdirs(marks.rsplit("\\", 1)[0])
    previous = w.e.imports["CreateFileA"]

    def create(e):                                      # the fresh file (and its temporary file) cannot be made
        if w.fs.key(e.cstr(e.arg(0))).startswith(w.fs.key(fresh)) and e.arg(4) != 3:
            seams.set_error(5)
            return 0xFFFFFFFF, 28
        return previous(e)
    w.e.imports["CreateFileA"] = create
    w.set_family_name("Hopkins")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)
    assert w.fs.read(marks) == (fresh + "\r\n").encode(), "noted only"

    numbers = stand_in(used={"Cid Hunter": {2}})        # the earlier family's numbers, were its file given
    again = LastNamesWorld(built["exe"], built["dll"], numbers=numbers)
    again.fs.files.update(w.fs.files)
    again.fs.dirs |= w.fs.dirs
    seams = again.route_seams()
    held_open(seams, path)
    locked = {"on"}
    previous_w = again.e.imports["CreateFileW"]

    def create_w(e):
        if "on" in locked and again.fs.key(e.wstr(e.arg(0))) == again.fs.key(marks):
            seams.set_error(32)
            return 0xFFFFFFFF, 28
        return previous_w(e)
    again.e.imports["CreateFileW"] = create_w
    again.set_family_name("Hopkins")
    again.start_family(0, "Ann Hopkins", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    born(again)
    nexts = [c for c in numbers.calls if c[0] == "next"]
    assert nexts and all(c[1] is None for c in nexts), "no file given while the note cannot be read"
    assert again.fs.read(path) == old
    locked.discard("on")
    numbers.calls.clear()
    born(again, names=("Dot",))
    assert numbers.calls and {(c[1] or "").lower() for c in numbers.calls} == {fresh.lower()}
    assert again.fs.read(path) == old


def test_a_new_family_never_takes_a_held_number_names_fresh_file_of_the_family_before(built):
    """The review of #331 (1): the earlier family's Number Names file and the family before's fresh file both held
    open. The newest family starts "<name>.new-family-2.dat", and vf1numbers.dll is given that one, also after a
    restart; both held files stay byte for byte."""
    import last_names_scenarios as LS
    from last_names_scenarios import SAVE_DIR, LastNamesWorld
    from route_seams import held_open
    numbers = stand_in()
    w = LastNamesWorld(built["exe"], built["dll"], numbers=numbers)
    path = SAVE_DIR + "\\" + NUMBERS_FILE
    fresh = path[:-len(".dat")] + ".new-family.dat"
    second = path[:-len(".dat")] + ".new-family-2.dat"
    old = b"VF1 NUMBER NAMES v1\nauto\toff\nused\tCid Hunter\t2\n"
    w.fs.write(path, old)
    seams = w.route_seams()
    held_open(seams, path)
    w.set_family_name("Hopkins")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # a new family: the fresh file
    before = b"VF1 NUMBER NAMES v1\nused\tCid Hunter\t3\n"
    w.fs.write(fresh, before)                           # the family before's numbers
    held_open(seams, fresh)
    w.e.w32(LS.L.FAMILY_TREE, 0)                        # Start Over: the Family Tree is empty again
    w.set_family_name("Ortiz")
    w.set_villager(0, "Eve", 1, years=26)
    w.adopt_founder(0)
    assert w.fs.read(second) == b"VF1 NUMBER NAMES v1\n"
    assert w.fs.read(fresh) == before and w.fs.read(path) == old
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    numbers.calls.clear()
    born(w)
    assert numbers.calls and {c[1].lower() for c in numbers.calls} == {second.lower()}

    numbers = stand_in()                                # the game closed and started again, both still held
    again = LastNamesWorld(built["exe"], built["dll"], numbers=numbers)
    again.fs.files.update(w.fs.files)
    again.fs.dirs |= w.fs.dirs
    seams = again.route_seams()
    held_open(seams, path)
    held_open(seams, fresh)
    again.set_family_name("Ortiz")
    again.start_family(0, "Eve Ortiz", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    born(again)
    assert numbers.calls and {c[1].lower() for c in numbers.calls} == {second.lower()}
    assert again.fs.read(path) == old and again.fs.read(fresh) == before


def test_without_the_dll_nothing_is_numbered(built):
    w = family(built, stand_in(loads=False))
    w.add_child(2, "Cid Hunter", 0)
    assert born(w) == ["Cid Hunter"]


def test_a_seventh_child_is_numbered_too_and_the_tree_is_left_alone(built):
    """A child 7 to 28 (Up to 28 Children) has no record of their own (vf1kids.dll keeps them; here the game's
    AddOffspring records nothing, as its stock code does past six): the number goes through the game's
    CFamilyTree::ChangeName, as their last name does, which finds no record for them and returns before its pass over
    the previous generation (matched by name alone), so no namesake's record is renamed (the main PC, 2026-12-13)."""
    from last_names_scenarios import ADD_OFFSPRING, L
    from unicorn import UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_ESP
    numbers = stand_in()
    w = family(built, numbers)
    full = [False]                                      # True: AddOffspring records nothing (returns 1, ret 4)

    def add_offspring(uc, address, size, user):
        if full[0]:
            w.e._return_from_seam(1, 4)
    # added before the game's code first runs there (unicorn keeps the code it has translated)
    w.e.uc.hook_add(UC_HOOK_CODE, add_offspring, begin=ADD_OFFSPRING, end=ADD_OFFSPRING)
    renames = []                                        # every CFamilyTree::ChangeName (0x481C20): its new name
    w.e.uc.hook_add(UC_HOOK_CODE, lambda uc, a, s, u: renames.append(w.e.cstr(w.e.r32(w.e.reg(UC_X86_REG_ESP) + 8))),
                    begin=0x481C20, end=0x481C20)
    w.add_child(2, "Cid Hunter", 0)
    full[0] = True
    rec = w.record()
    before = bytes(w.e.read(rec, L.FAMILY_RECORD_SIZE))
    assert born(w) == ["Cid Hunter II"]
    assert bytes(w.e.read(rec, L.FAMILY_RECORD_SIZE)) == before, "the family tree's record is unchanged"
    assert w.tree_names() == ["Ann Hopkins", "Bob Hunter", "Cid Hunter"]
    assert w.status()["numbered"] == 1
    assert renames == ["Cid Hunter", "Cid Hunter II"], "the last name, then the number, through ChangeName"
