"""Give last names to everyone in the family tree (patcher/vf1_tree_last_names.py, vf1_last_names.plan_everyone) and
the registry of Check Saves & Logs' kinds (vf1_log_tools.KINDS) it is one of.

The owner (2026-12-04): "repair saves should retroactively give last names to everyone in the family tree", as the
Virtual Villagers patcher's retroactive additions. Every test works on a two-generation family built in tmp_path (the
founder and her husband, both dead; their son the heir, his wife, their son and an adopted child) with a fake process
list; no real save, game or process is touched.
"""
from __future__ import annotations

import json
import struct
from datetime import datetime

import pytest

import vf1_close_check as cc
import vf1_genealogy as gen
import vf1_last_names as ln
import vf1_log_tools as lt
import vf1_names
import vf1_revive_backfill as rb
import vf1_save as vs
import vf1_save_backup as sb
import vf1_tree_memory as tm
from test_last_names import payload_offset, put_peep, put_villager

NOW = datetime(2026, 12, 4, 12, 0, 0)


class Processes:
    def __init__(self, running=False):
        self.running = running

    def find(self, exe_name):
        return [4242] if self.running else []


def peep_index(buf, record, which, index):
    at = payload_offset(vs.GS_FAMILY_TREE) + record * vs.FAMILY_RECORD + (4 if which == 0 else 0xDC)
    struct.pack_into("<i", buf, at + 0x2C, index)


def two_generations(family="Hopkins", ann="Ann") -> bytes:
    """Generation 1: Ann (the founder) and Bob (married in), both dead; their children Cid (the heir) and Dee.
    Generation 2: Cid and Fay (married in); their son Gus and Hal (adopted: no parents in his bio); Kit Lyons (already
    has a last name)."""
    buf = bytearray(b"ldwg" + struct.pack("<IqII", 1700000000, 1700000000, vs.PAYLOAD_SIZE, 0)
                    + bytes(vs.PAYLOAD_SIZE))
    fam = payload_offset(vs.GS_FAMILY_NAME)
    buf[fam:fam + 0x1C] = family.encode().ljust(0x1C, b"\0")
    put_villager(buf, 0, "Cid", 0, 11, 12, 40, parents=(b"Bob", 7, 8, ann.encode(), 3, 4))
    put_villager(buf, 1, "Fay", 1, 15, 16, 38)
    put_villager(buf, 2, "Gus", 0, 21, 22, 8, parents=(b"Cid", 11, 12, b"Fay", 15, 16))
    put_villager(buf, 3, "Hal", 0, 23, 24, 6)
    put_villager(buf, 4, "Dee", 1, 13, 14, 36, parents=(b"Bob", 7, 8, ann.encode(), 3, 4))
    put_villager(buf, 5, "Kit Lyons", 1, 25, 26, 4, parents=(b"Cid", 11, 12, b"Fay", 15, 16))
    put_villager(buf, 6, ann, 1, 3, 4, 80, health=0)
    put_peep(buf, 0, 0, ann, 1, 3, 4, -1)
    peep_index(buf, 0, 0, -1)
    put_peep(buf, 0, 1, "Bob", 0, 7, 8, -1)
    put_peep(buf, 0, 2, "Cid", 0, 11, 12, 0)
    put_peep(buf, 0, 3, "Dee", 1, 13, 14, 4)
    put_peep(buf, 1, 0, "Cid", 0, 11, 12, 0)
    peep_index(buf, 1, 0, 0)
    put_peep(buf, 1, 1, "Fay", 1, 15, 16, 1)
    put_peep(buf, 1, 2, "Gus", 0, 21, 22, 2)
    put_peep(buf, 1, 3, "Hal", 0, 23, 24, 3)
    put_peep(buf, 1, 4, "Kit Lyons", 1, 25, 26, 5)
    for slot in range(7):                               # every value within the game's ranges
        state = payload_offset(vs.GS_VILLAGERS) + slot * vs.VILLAGER_RECORD + lt.STATE_AT
        for off, _what, low, _high in lt.RANGES:
            if struct.unpack_from("<i", buf, state + off)[0] < low:
                struct.pack_into("<i", buf, state + off, low)
    return bytes(buf)


HISTORY = (
    "Family: Hopkins (Save 1)\r\n"
    "[2026-11-01 10:00:00] Marriage 1\r\n  Family member: Ann\r\n    Age: 26\r\n    Sex: Female\r\n    Head: 3\r\n"
    "    Body: 4\r\n  Married: Bob\r\n    Age: 27\r\n    Sex: Male\r\n    Head: 7\r\n    Body: 8\r\n"
    "  Generation: 1\r\n\r\n"
    "[2026-11-01 11:00:00] Birth 1\r\n  Child: Cid\r\n    Sex: Male\r\n    Head: 11\r\n    Body: 12\r\n"
    "  Mother: Ann\r\n    Head: 3\r\n    Body: 4\r\n  Father: Bob\r\n    Head: 7\r\n    Body: 8\r\n"
    "  Born as: Single birth\r\n  Generation: 1\r\n\r\n"
    "[2026-11-02 12:00:00] Death 1\r\n  Name: Ann\r\n  Age at death: 80\r\n  Sex: Female\r\n  Head: 3\r\n  Body: 4\r\n"
    "  Family role: Grandparent\r\n  Generation: 1\r\n\r\n"
)


def revive_file(save: bytes) -> bytes:
    entry = bytearray(rb.ENTRY)
    struct.pack_into("<ii", entry, rb.E_STATE, 1, 1)
    struct.pack_into("<i", entry, rb.E_SLOT, 6)
    bio = rb.E_BIO
    struct.pack_into("<i", entry, bio + 4, 1)
    entry[bio + 0x10:bio + 0x13] = b"Ann"
    struct.pack_into("<ii", entry, bio + 0x2C, 3, 4)
    peep = rb.E_PEEP
    entry[peep:peep + 3] = b"Ann"
    struct.pack_into("<iii", entry, peep + 0x1C, 1, 3, 4)
    return rb.render_sidecar(save, 2, 0, 0, [bytes(entry)])


@pytest.fixture
def folder(tmp_path):
    where = tmp_path / "Documents" / "LDW" / "Virtual Families - Modded"
    where.mkdir(parents=True)
    save = two_generations()
    (where / "Virtual Families1.ldw").write_bytes(save)
    (where / "Virtual Families21.ldw").write_bytes(save)
    hist = where / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History"
    hist.mkdir(parents=True)
    (hist / "Family History 1.txt").write_bytes(HISTORY.encode("utf-8"))
    rev = rb.sidecar_path(where, 1)
    rev.parent.mkdir(parents=True)
    rev.write_bytes(revive_file(save))
    tree = tm.tree_file(where, 1)
    tree.parent.mkdir(parents=True)
    tree.write_text(json.dumps({"format": tm.FORMAT, "members": {"list": [
        {"mid": 1, "name": "Ann", "sex": "Female", "head": 3, "body": 4, "state": "died"}]},
        "edits": {"entries": {"Ann|3|4": {"colour": "red"}, "Fay|15|16": {"colour": "blue"}}}}), encoding="utf-8")
    return where


def last(name: str) -> str:
    return name.split(" ", 1)[1]


def test_everyone_gets_a_last_name_by_the_last_names_rules(folder):
    found = ln_suggest(folder)
    new = {k[0]: v for k, v in found.renamed.items()}
    assert new["Ann"] == "Ann Hopkins", "the founder: the family's name"
    bob = last(new["Bob"])
    assert bob in ln.POOL, "married in: a last name from the list"
    assert new["Cid"] == f"Cid {bob}" and new["Dee"] == f"Dee {bob}", "born into the family: from the father"
    assert last(new["Fay"]) in ln.POOL
    assert new["Gus"] == f"Gus {bob}", "his father's new last name"
    assert new["Hal"] == f"Hal {bob}", "adopted: the family's last name, as a child of the couple would take"
    assert "Kit Lyons" not in new and found.kept == 1, "a name with a last name stays"
    assert ln_suggest(folder).renamed == found.renamed, "the same names every time (the draws are seeded)"


def ln_suggest(folder):
    import vf1_tree_last_names as tln
    return tln.suggest(folder, 1)


def test_the_familys_rule_and_a_persons_own_rule_are_used(folder):
    rec = ln.Record(rule="mother", own={("Cid", 11, 12, 0): "father"})
    ln.write(folder, 1, rec)
    new = {k[0]: v for k, v in ln_suggest(folder).renamed.items()}
    assert new["Cid"] == "Cid Hopkins" and new["Dee"] == "Dee Hopkins", "from the mother, the founder"
    assert new["Gus"] == "Gus Hopkins", "Cid's own rule (from the father) wins over the family's"


def test_check_lists_it_as_an_addition_unticked_and_the_close_time_check_never_asks(folder):
    result = lt.check(folder, 1)
    fix = next(f for f in result.repairs if f.id == "tree_last_names")
    assert fix.addition and fix.default is False and fix.title == "Give last names to everyone in the family tree"
    assert any("Ann -> Ann Hopkins" in line for line in fix.lines)
    assert "Family tree (last names)" in result.text and "have no last name" in result.text
    asked = []
    assert cc.check_after_close(folder, 0, ask=lambda t: asked.append(t) or True, tell=lambda *a, **k: None,
                                processes=Processes()) == [(1, "ok")]
    assert asked == []


def test_repair_renames_everyone_in_the_save_the_logs_and_every_file(folder):
    before = (folder / "Virtual Families1.ldw").read_bytes()
    found = ln_suggest(folder)
    bob = last({k[0]: v for k, v in found.renamed.items()}["Bob"])
    done = lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == ["tree_last_names"]
    backups = sb.list_backups(folder)
    assert len(backups) == 1 and backups[0].before_repair
    assert (backups[0].path / "Virtual Families1.ldw").read_bytes() == before
    save = vs.read_save(folder / "Virtual Families1.ldw")
    assert [v.name for v in save.villagers[:7]] == [f"Cid {bob}", save.villagers[1].name, f"Gus {bob}", f"Hal {bob}",
                                                    f"Dee {bob}", "Kit Lyons", "Ann Hopkins"]
    assert save.villagers[2].parent1_name == f"Cid {bob}" and save.villagers[0].parent2_name == "Ann Hopkins"
    g1, g2 = save.family_records[:2]
    assert (g1.parent1.name, g1.parent2.name) == ("Ann Hopkins", f"Bob {bob}"), "the dead in the tree too"
    assert g2.parent1.name == f"Cid {bob}" and g2.parent2.name == save.villagers[1].name
    assert vs.read_save(folder / "Virtual Families21.ldw").family_records[0].parent1.name == "Ann Hopkins"
    log = (folder / "Virtual Families 1 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt")
    text = log.read_bytes().decode("utf-8")
    assert "  Name: Ann Hopkins\r\n" in text and f"  Father: Bob {bob}\r\n" in text and f"  Child: Cid {bob}\r\n" in text
    assert text.count("\r\n\r\n") == HISTORY.count("\r\n\r\n") + 1, "no record dropped; the repair's own added"
    repaired = text[text.index("] Repaired 1\r\n"):]
    assert "  Repair: Give last names to everyone in the family tree\r\n" in repaired
    assert "    Changed: Ann -> Ann Hopkins (" in repaired and repaired.endswith("\r\n\r\n")
    side = rb.read_sidecar(rb.sidecar_path(folder, 1).read_bytes())
    assert side is not None and side.entries[0][rb.E_BIO + 0x10:rb.E_BIO + 0x1B] == b"Ann Hopkins"
    assert side.entries[0][rb.E_PEEP:rb.E_PEEP + 11] == b"Ann Hopkins"
    tree = json.loads(tm.tree_file(folder, 1).read_text("utf-8"))
    assert tree["members"]["list"][0]["name"] == "Ann Hopkins"
    fay = save.villagers[1].name
    assert set(tree["edits"]["entries"]) == {"Ann Hopkins|3|4", f"{fay}|15|16"}
    used = ln.read(folder, 1).used
    assert "Hopkins" in used and bob in used
    assert not [f for f in lt.check(folder, 1).repairs if f.id == "tree_last_names"], "not offered again"


def test_a_long_name_goes_in_the_names_file_as_the_save_keeps_its_short_form(tmp_path):
    where = tmp_path / "LDW" / "Virtual Families - Modded"
    where.mkdir(parents=True)
    (where / "Virtual Families1.ldw").write_bytes(two_generations("Featherstonehaughs"))
    lt.repair(where, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    raw = vs.read_save(where / "Virtual Families1.ldw", whole_names=False)
    assert raw.family_records[0].parent1.name.endswith("...")
    assert vs.read_save(where / "Virtual Families1.ldw").family_records[0].parent1.name == "Ann Featherstonehaughs"
    assert "Ann Featherstonehaughs" in [e.full for e in vf1_names.read_slot(where, 1)]


def test_a_stored_name_ending_in_a_space_gets_one_space(tmp_path):
    """Live v1.13: the repair list showed "Brunolo  -> Brunolo  Milano": the stored first name ends in a space and the
    last name was appended without trimming it. Both the line shown and the name written have one space."""
    where = tmp_path / "LDW" / "Virtual Families - Modded"
    where.mkdir(parents=True)
    (where / "Virtual Families1.ldw").write_bytes(two_generations("Milano", ann="Brunolo "))
    found = ln_suggest(where)
    new = {k[0]: v for k, v in found.renamed.items()}
    assert new["Brunolo "] == "Brunolo Milano", "the key keeps the stored name; the new name has one space"
    line = next(x for x in found.lines if x.startswith("Brunolo"))
    assert line.startswith("Brunolo -> Brunolo Milano (")
    assert not [x for x in found.lines if "  " in x], found.lines
    fix = next(f for f in lt.check(where, 1).repairs if f.id == "tree_last_names")
    assert any(x.startswith("Brunolo -> Brunolo Milano (") for x in fix.lines)
    assert not [x for x in fix.lines if "  " in x]
    lt.repair(where, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    save = vs.read_save(where / "Virtual Families1.ldw")
    assert save.family_records[0].parent1.name == "Brunolo Milano"
    assert save.villagers[6].name == "Brunolo Milano" and save.villagers[0].parent2_name == "Brunolo Milano"
    assert not [v.name for v in save.villagers[:7] if "  " in v.name or v.name.endswith(" ")]


def test_appended_trims_the_stored_names_trailing_space():
    assert ln.appended("Brunolo ", "Milano", long_names=False) == "Brunolo Milano"
    assert ln.appended("Brunolo   ", " Milano ", long_names=True) == "Brunolo Milano"
    assert ln.appended("W" * 14 + " ", "Lee", long_names=False) == "W" * 14 + " Lee", "the trimmed name fits 18"
    assert ln.appended("Ann ", " ", long_names=True) is None


def test_refused_while_the_game_runs_and_nothing_changes(folder):
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    with pytest.raises(lt.GameRunning):
        lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(running=True), now=NOW)
    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before


def test_a_repair_and_the_addition_together_change_one_save_in_turn(folder):
    data = bytearray((folder / "Virtual Families1.ldw").read_bytes())
    at = payload_offset(vs.GS_VILLAGERS) + 2 * vs.VILLAGER_RECORD + lt.STATE_AT
    struct.pack_into("<i", data, at + 0xC, 150)                     # Gus's health over 100
    (folder / "Virtual Families1.ldw").write_bytes(bytes(data))
    rb.sidecar_path(folder, 1).unlink()
    done = lt.repair(folder, 1, {"reset_values", "tree_last_names"}, processes=Processes(), now=NOW)
    assert {f.id for f in done.done} == {"reset_values", "tree_last_names"}
    save = vs.read_save(folder / "Virtual Families1.ldw")
    assert save.villagers[0].name.startswith("Cid ") and lt.out_of_range(
        (folder / "Virtual Families1.ldw").read_bytes()) == []


def remembered_spouse(folder):
    """The Family Tree Maker's real memory of the family (written by opening the tree), plus Eve: Cid's first wife,
    whom the save no longer holds (she died childless), so only the tree file remembers her."""
    path = tm.tree_file(folder, 1)
    path.unlink()
    gen.load_village(folder, slot=1, remember=True)
    data = json.loads(path.read_text("utf-8"))
    members = data["members"]
    fay = next(m for m in members["list"] if m["name"] == "Fay")
    eve = dict(fay, mid=members["next"], name="Eve", head=31, body=32, state="died", displaced=True,
               seat=fay["seat"].split(".")[0] + ".p2#1", left="Died (the game takes a parent who dies with no children "
                                                            "out of its Family Tree).", left_seen=fay["last_seen"])
    members["next"] += 1
    members["list"].append(eve)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def test_a_relative_only_the_tree_remembers_gets_a_last_name_and_the_tree_stays_this_familys(folder):
    path = remembered_spouse(folder)
    before = path.read_bytes()
    found = ln_suggest(folder)
    new = {k[0]: v for k, v in found.renamed.items()}
    assert last(new["Eve"]) in ln.POOL, "a remembered spouse: married in, a last name from the list"
    assert path.read_bytes() == before, "Check only reads the tree file"
    assert next(f for f in lt.check(folder, 1).repairs if f.id == "tree_last_names")
    assert path.read_bytes() == before
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    village = gen.load_village(folder, slot=1, remember=True)
    assert not list(path.parent.glob("*earlier family*")), "the renamed save is still this tree's family"
    names = {p.name for p in village.people.values()}
    assert new["Eve"] in names and new["Ann"] in names and "Eve" not in names
    assert not [f for f in lt.check(folder, 1).repairs if f.id == "tree_last_names"], "not offered again"


def test_the_looks_files_follow_the_renames_when_that_module_is_there(folder, monkeypatch):
    """vf1_looks_files.carry_renames (Original Looks, PR #145) gets the save before and after; its changes are written
    with the save."""
    import sys
    import types
    looks = folder / "looks.dat"
    looks.write_bytes(b"old")
    seen = []

    def carry_renames(where, slot, before, after, *departed):
        seen.append((where, slot, before, after))
        return [(looks, b"old", b"new")]
    monkeypatch.setitem(sys.modules, "vf1_looks_files", types.SimpleNamespace(carry_renames=carry_renames))
    before = (folder / "Virtual Families1.ldw").read_bytes()
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert looks.read_bytes() == b"new"
    assert seen[-1][:3] == (folder, 1, before) and seen[-1][3] == (folder / "Virtual Families1.ldw").read_bytes()


def test_the_real_looks_files_follow_the_renames(folder):
    """The real vf1_looks_files (Original Looks and Gender Presentation, PR #145): the founder key and each renamed
    person's entry take the new stored name; a person not renamed keeps theirs. The dead renamed in the tree (slot -1
    entries) follow too: by their kept look, or, with none kept, when they are the file's one slot -1 entry of that
    name; another look stays."""
    import vf1_looks_files as lf
    hx = lambda s: s.encode().hex().upper()                                  # noqa: E731
    for kind, magic in lf.KINDS:
        p = lf.path(folder, 1, kind)
        p.parent.mkdir(parents=True)
        p.write_bytes(f"{magic}\r\nGame: VF1\r\nFounder: {hx('Ann')}\r\nFounder look: 1 3 4\r\n"
                      f"P 0 {hx('Cid')} 0 11 12 L 0 11 12\r\nP 5 {hx('Kit Lyons')} 1 25 26\r\n"
                      f"P -1 {hx('Bob')} 0 7 8 L 0 7 8\r\nP -1 {hx('Bob')} 0 9 9 L 0 9 9\r\n"
                      f"P -1 {hx('Ann')} 1 3 4\r\n".encode("ascii"))
    bob = last({k[0]: v for k, v in ln_suggest(folder).renamed.items()}["Bob"])
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    for kind, magic in lf.KINDS:
        text = lf.path(folder, 1, kind).read_bytes().decode("ascii")
        assert f"Founder: {hx('Ann Hopkins')}\r\nFounder look: 1 3 4\r\n" in text
        assert f"P 0 {hx('Cid ' + bob)} 0 11 12 L 0 11 12\r\n" in text and f"P 5 {hx('Kit Lyons')} 1 25 26\r\n" in text
        assert f"P -1 {hx('Bob ' + bob)} 0 7 8 L 0 7 8\r\nP -1 {hx('Bob')} 0 9 9 L 0 9 9\r\n" in text
        assert f"P -1 {hx('Ann Hopkins')} 1 3 4\r\n" in text


def test_a_departed_entry_with_no_look_and_a_namesake_is_left(tmp_path):
    """Two slot -1 entries of one name with no look kept cannot be told apart: neither is renamed."""
    import vf1_looks_files as lf
    hx = lambda s: s.encode().hex().upper()                                  # noqa: E731
    text = (f"VFP ORIGINAL LOOKS 1\r\nGame: VF1\r\nFounder: {hx('Ann')}\r\nFounder look: 1 3 4\r\n"
            f"P -1 {hx('Bob')} 0 7 8\r\nP -1 {hx('Bob')} 0 9 9\r\n").encode("ascii")
    departed = {("Bob", 7, 8, 0): b"Bob Lee"}
    assert lf.rename_file(text, "VFP ORIGINAL LOOKS 1", {}, None, departed) == text
    one = text.replace(f"P -1 {hx('Bob')} 0 9 9\r\n".encode(), b"")
    assert lf.rename_file(one, "VFP ORIGINAL LOOKS 1", {}, None, departed) == one.replace(
        hx("Bob").encode() + b" 0 7 8", hx("Bob Lee").encode() + b" 0 7 8")


def test_kinds_are_a_registry_a_new_kind_drops_in(folder, monkeypatch):
    assert [k.id for k in lt.KINDS] == ["reset_values", "end_cut_records", "restore_whole_names", "set_aside",
                                        "lost_babies", "logged_renames", "missing_joins", "missing_deaths", "revive_records",
                                        "cut_names", "tree_last_names", "number_names"]
    assert [k.id for k in lt.KINDS if k.renames] == ["cut_names", "number_names"]
    assert [k.id for k in lt.KINDS if k.addition] == ["lost_babies", "logged_renames", "missing_joins", "missing_deaths",
                                                      "revive_records", "tree_last_names"]
    extra = lt.Kind("say_hello", "Say hello", lambda ctx: (ctx.report.add("Hello", "NOTE", "hello."),
                                                            lt.Repair("say_hello", "Say hello"))[1],
                    default=False, addition=True)
    monkeypatch.setattr(lt, "KINDS", lt.KINDS + (extra,))
    result = lt.check(folder, 1)
    hello = next(f for f in result.repairs if f.id == "say_hello")
    assert hello.addition and not hello.default and "== Hello" in result.text


def test_the_checklist_shows_the_addition_unticked_under_its_heading(folder, tmp_path, monkeypatch):
    import tkinter as tk
    import vf1_patcher_gui as gui
    from test_log_tools import walk
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    try:
        app = gui.VF1PatcherGUI(root)
        app._open_work_wait = lambda label: None
        dialog = app.repair_saves_and_logs()
        dialog._vf1_start()
        checklist = next(w for w in walk(root) if hasattr(w, "_vf1_ticks"))
        # The family has no Birth, Marriage, Death or Revive records either: those kinds are ticked when found.
        assert [(fix_id, var.get()) for fix_id, var in checklist._vf1_ticks] == [
            ("missing_joins", True), ("missing_deaths", True), ("revive_records", True), ("tree_last_names", False)]
        texts = [str(w.cget("text")) for w in walk(checklist) if w.winfo_class() in ("TLabel", "TCheckbutton")]
        assert "Add what older records lack:" in texts
        assert any(t.startswith("Give last names to everyone in the family tree: 7 found") for t in texts)
        for fix_id, var in checklist._vf1_ticks:
            var.set(fix_id == "tree_last_names")
        checklist._vf1_start()
        assert shown[-1][0] == "showinfo" and "(before repair)" in shown[-1][1][1]
        assert vs.read_save(folder / "Virtual Families1.ldw").family_records[0].parent1.name == "Ann Hopkins"
    finally:
        for pending in root.tk.splitlist(root.tk.call("after", "info")):
            root.tk.call("after", "cancel", pending)
        root.destroy()
