"""Revive a Family Member (native/vf1revive/vf1revive.cpp; docs/REVIVE.md).

The sites are proved on the vanilla executable (tools/vf1_revive_sites.py); the shipped DLL is built and run under
emulation with the game's own code at every hooked site (tests/revive_scenarios.py): the snapshot at every death,
the sidecar beside each save file (written, rotated, read back, set aside when damaged, left alone when shut), the
revival (the age rule, every field, moods fresh, the Family Tree), its refusals and its all-or-nothing rollback. The
owner's decisions (2026-11-26) are each a test below."""
from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

from conftest import ROOT  # noqa: E402
import vf1_logs_sites as L  # noqa: E402
import vf1_revive_backfill as rb  # noqa: E402
import vf1_revive_sites as R  # noqa: E402
import vf1_genealogy as gen  # noqa: E402
from test_family_history import VCVARS, _env, need_toolchain, vanilla_exe  # noqa: E402

INVALID = 0xFFFFFFFF


# ===================================================================== the sites
def test_the_header_is_a_fresh_render_of_the_proved_sites():
    data = vanilla_exe().read_bytes()
    assert R.render_header(R.validate(data)) == R.HEADER.read_text()


def test_the_sites_refuse_another_executable():
    data = bytearray(vanilla_exe().read_bytes())
    data[0x81CF0] ^= 0xFF
    with pytest.raises(R.SiteError):
        R.validate(bytes(data))


def test_the_layout_matches_the_backfill():
    # The C entry table and the patcher's are the same table.
    cpp = (ROOT / "native" / "vf1revive" / "vf1revive.cpp").read_text(encoding="utf-8")
    for name, value in (("E_BIO", rb.E_BIO), ("E_VSTATE", rb.E_VSTATE), ("E_SKILLS", rb.E_SKILLS),
                        ("E_LIKES", rb.E_LIKES), ("E_PEEP", rb.E_PEEP), ("E_PARENT1", rb.E_PARENT1),
                        ("E_PARENT2", rb.E_PARENT2), ("E_WHOLE", rb.E_WHOLE), ("E_WHOLE_SIZE", rb.WHOLE_SIZE),
                        ("kEntry", rb.ENTRY), ("E_MARKS", rb.E_MARKS), ("E_ROLE", rb.E_ROLE)):
        assert f"{name} = {value}," in cpp, name
    assert "kMaxEntries = 64" in cpp and rb.MAX_ENTRIES == 64
    fields = cpp[cpp.index("enum { FIELD_NAME"):cpp.index("FIELD_COUNT }")]
    assert len([f for f in fields.split(",") if "FIELD_" in f]) == len(rb.FIELDS)


def test_vf1fun_loads_it_after_the_log_and_charges_one_price():
    cpp = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    assert cpp.index("LoadLogsCompanion();") < cpp.index('if (SettingOn(L"Revive", false))')
    family = (ROOT / "native" / "vf1fun" / "family.inc").read_text(encoding="utf-8")
    assert "static const int kRevivePrice = 25000;" in family
    assert "return gFreeCheats ? 0 : SliderPrice(kRevivePrice);" in family   # x the Prices slider


# ===================================================================== the DLL under emulation
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("revive_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_revive.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"exe": exe, "dll": out / "vf1revive.dll"}


def world(built, **kw):
    from revive_scenarios import ReviveWorld
    return ReviveWorld(built["exe"], built["dll"], **kw)


def family(built, **kw):
    """Ann (founder, 26) married to Bob (27); their children Cal (8, boy) and Dee (12, girl)."""
    w = world(built, **kw)
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    w.add_child(2, "Cal", 0, years=8, head=11, body=12)
    w.add_child(3, "Dee", 1, years=12, head=13, body=14)
    return w


def personalise(w, slot, *, voice=17, name_index=23, likes=(4, 5, 6), dislikes=(7, 8, 9), career=(-1, 0, 10, 0),
                fertility=91, wants=12, parents=(b"Joey", b"Ann", 3, 4, 7, 8)):
    """Who they are: every persistent field set to something the creator never gives."""
    e, v = w.e, w.villager(slot)
    bio = v + 0x2A34
    e.w32(bio + 8, name_index)
    e.w32(bio + 0xC, voice)
    e.write(bio + 0x34, parents[0].ljust(26, b"\0"))
    e.write(bio + 0x4E, parents[1].ljust(26, b"\0"))
    e.write(bio + 0x68, struct.pack("<4i", *parents[2:]))
    e.w32(v + 0x2B20, fertility)
    e.w32(v + 0x2B24, wants)
    e.write(v + 0x13620, struct.pack("<6i", *likes, *dislikes))
    e.write(v + 0x2B6C, struct.pack("<4i", *career))
    for i in range(6):
        e.w32(v + L.VILLAGER_STATE + 0x34 + 4 * i, 3)        # worn-out moods at death


def test_off_installs_nothing(built):
    w = world(built, setting=0)
    assert w.installed == 0 and w.status()["requested"] == 0
    assert w.changed_code() == set()


def test_on_installs_the_two_calls_and_the_two_vtable_slots(built):
    w = world(built)
    assert w.installed == 1, w.status()
    changed = w.changed_code()
    calls = (0x48E200, 0x489D8F, 0x489EAC, 0x48EB40, 0x48EB4C, 0x44123D, 0x441250, 0x439B64)
    detour = set(range(0x439E7D, 0x439E82))        # the tree row's spouse block end: a jmp to the DLL
    # Only these bytes change (a new displacement may share a byte with the old one), and each site is retargeted.
    assert changed <= {site + 1 + k for site in calls for k in range(4)} | detour and detour <= changed
    assert all(any(site + 1 + k in changed for k in range(4)) for site in calls)
    assert w.e.read(0x439E7D, 1) == b"\xE9" and w.e.read(0x439E82, 1) == b"\x00"   # the mov's last byte, never reached
    dll = w.e.dll.OPTIONAL_HEADER.ImageBase
    for slot in (R.GS_VTABLE_LOAD, R.GS_VTABLE_SAVE):
        assert w.e.r32(slot) not in (R.FUNCTIONS["GS_LOAD"], R.FUNCTIONS["GS_SAVE"])
    assert dll


def test_it_installs_with_up_to_28_childrens_entry_hook(built):
    """vf1kids.dll, loaded first, puts a jmp at ReportDeath's entry: the pin of that function used to refuse the whole
    install, so with Up to 28 Children on nobody could be revived."""
    import re
    kids = (ROOT / "native" / "vf1kids" / "vf1kids_sites.h").read_text(encoding="utf-8")
    where = {n: int(v, 16) for n, v in re.findall(r"#define (KIDS_\w+) (0x[0-9A-F]+)u", kids)}
    table = kids.split("static const KidsHook KIDS_HOOKS[] = {", 1)[1].split("};", 1)[0]
    hooks = [where[n] for n in re.findall(r"\{ (KIDS_\w+),", table)]
    pins = {va: n for _name, va, n, _note in R.PINS}
    pinned = [h for h in hooks if any(va < h + 5 and h < va + n for va, n in pins.items())]
    assert pinned == [0x481CF0] and pinned[0] in pins, "each at its pin's first byte"
    stock = []

    def before(w):
        # the companion's handler: the stock entry's first instructions, then on into the function
        steal = w.e.read(0x481CF0, 5)
        stub = w.e.fake_code(steal + b"\xE9" + b"\0" * 4)
        w.e.write(stub + 6, struct.pack("<i", 0x481CF5 - (stub + 10)))
        from unicorn import UC_HOOK_CODE
        w.e.uc.hook_add(UC_HOOK_CODE, lambda *a: stock.append(1), begin=stub, end=stub)
        w.e.write(0x481CF0, b"\xE9" + struct.pack("<i", stub - (0x481CF0 + 5)))
    w = world(built, before_install=before)
    assert w.installed == 1
    w.start_family(0, "Ann", 1, 26)
    w.add_child(2, "Cal", 0)
    w.die(2)
    assert stock and w.count() == 1 and w.revive(0)[0] >= 0

    def inside(w):                                            # a jmp to other code of the executable's is no companion's
        w.e.write(0x481CF0, b"\xE9" + struct.pack("<i", 0x401000 - (0x481CF0 + 5)))
    assert world(built, before_install=inside).installed == 0


def test_a_companion_wrapper_at_the_death_call_is_chained(built):
    seen = []

    def before(w):
        # Another companion (vf1logs.dll) retargeted the death behaviour's call first: a wrapper outside the exe.
        stub = w.e.fake_code(b"\xE9" + b"\0" * 4)
        struct_rel = (0x481CF0 - (stub + 5)) & 0xFFFFFFFF
        w.e.write(stub + 1, struct.pack("<I", struct_rel))
        from unicorn import UC_HOOK_CODE
        w.e.uc.hook_add(UC_HOOK_CODE, lambda *a: seen.append(1), begin=stub, end=stub)
        w.e.write(0x48E201, struct.pack("<i", stub - (0x48E200 + 5)))
    w = world(built, before_install=before)
    assert w.installed == 1
    w.start_family(0, "Ann", 1, 26)
    w.add_child(2, "Cal", 0)
    w.die(2)
    assert seen == [1] and w.count() == 1


# ---------------------------------------------------------------- the snapshot at every death
def test_a_death_is_snapshotted_before_the_tree_forgets_it(built):
    w = family(built)
    personalise(w, 2)
    w.die(2, cause=0)
    assert w.count() == 1
    i = w.info(0)
    assert (i["state"], i["sex"], i["died_units"], i["cause"], i["generation"], i["role"], i["exact"]) == \
           (1, 0, 160, 0, 1, 2, 1)
    assert w.name(0) == "Cal" and i["why"] == 0 and i["source"] == 1
    assert s32(w.e.r32(w.peep(2) + 0x28)) == -1             # the game's ReportDeath ran after the snapshot


def test_the_body_removal_after_the_death_takes_no_second_snapshot(built):
    w = family(built)
    w.die(2)
    w.e.write(w.villager(2) + L.VILLAGER_PRESENT, b"\x01")   # the body stays until it is removed
    w.die(2, how="body")
    assert w.count() == 1


def test_only_the_dead_are_snapshotted(built):
    w = family(built)
    # The body-removal call with someone still alive (the game never does it; the DLL refuses it anyway).
    w.e.write(w.villager(3) + L.VILLAGER_PRESENT, b"\x01")
    w.run(0x489D7F, 0x489D94, esi=w.villager(3) + L.VILLAGER_LEFT_HOME)
    # Divorce, The Talent Scout and eviction take the person away without a death: no ReportDeath, no snapshot.
    w.e.write(w.villager(1) + L.VILLAGER_PRESENT, b"\0")
    w.leave_home_at_19(2)
    assert w.count() == 0


# ---------------------------------------------------------------- the sidecar
def test_the_sidecar_is_written_with_the_save_and_names_it(built):
    w = family(built)
    w.die(2)
    assert w.save_game() == 1
    data = w.sidecar()
    side = rb.read_sidecar(data)
    assert side is not None and len(side.entries) == 1 and w.status()["lastSave"] == 1
    assert (side.save_hash, side.save_size) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))
    # SaveCurrentGame's Save(slot + 20) rotated it: the copy beside <N+20> names that save.
    copy = rb.read_sidecar(w.sidecar(w.slot + 20))
    assert copy is not None and (copy.save_hash, copy.save_size) == (gen.fnv1a64(w.save_bytes(w.slot + 20)),
                                                                     len(w.save_bytes(w.slot + 20)))
    assert rb.Snapshot(side.entries[0]).name == "Cal"


def test_a_load_reads_the_snapshots_back(built):
    w = family(built)
    w.die(2)
    w.save_game()
    assert w.forget() == 1
    assert w.count() == 1 and w.status()["lastLoad"] == 1 and w.name(0) == "Cal"


def test_a_sidecar_of_another_save_gives_only_the_dead_not_alive_now(built):
    w = family(built)
    w.die(2)
    w.die(3)
    w.save_game()
    # Another tool changed the save afterwards: the file still validates but names the save as it was.
    w.fs.write(f"{rb_save_dir()}\\Virtual Families{w.slot}.ldw", w.save_bytes() + b"!")
    w.set_villager(3, "Dee", 1, years=12, head=13, body=14)   # Dee is alive in this save
    w.forget()
    assert w.status()["lastLoad"] == 3 and [w.name(i) for i in range(w.count())] == ["Cal"]


def rb_save_dir():
    from revive_scenarios import SAVE_DIR
    return SAVE_DIR


def test_a_damaged_sidecar_is_moved_aside_never_deleted(built):
    w = family(built)
    w.die(2)
    w.save_game()
    path = f"{rb_save_dir()}\\Virtual Families 1 Patcher Data\\Revive\\Virtual Families{w.slot}.ldw.dat"
    bad = bytearray(w.fs.read(path))
    bad[100] ^= 1
    w.fs.write(path, bytes(bad))
    w.forget()
    assert w.status()["lastLoad"] in (2, 5)
    aside = w.fs.read(path.replace(".ldw.dat", ".ldw.unreadable-1.dat"))
    assert aside == bytes(bad)


def test_a_damaged_sidecar_that_cannot_be_set_aside_is_logged_and_kept(built):
    """Another program holds the damaged sidecar open (it can be read, not renamed): the set-aside fails, the DLL's
    log names the file, Windows' error and its words, and says it was kept where it is; the file is left byte for
    byte and nothing is made beside it."""
    from route_seams import aside_line, held_open
    w = family(built)
    w.die(2)
    w.save_game()
    path = f"{rb_save_dir()}\\Virtual Families 1 Patcher Data\\Revive\\Virtual Families{w.slot}.ldw.dat"
    bad = bytearray(w.fs.read(path))
    bad[100] ^= 1
    w.fs.write(path, bytes(bad))
    seams = w.route_seams()
    refused = held_open(seams, path)
    w.forget()
    aside = path.replace(".ldw.dat", ".ldw.unreadable-1.dat")
    assert w.status()["lastLoad"] == 7 and [to for _from, to in refused] == [aside]   # unrouted, beside the file
    assert seams.notes.count(aside_line(path, 32)) == 1
    assert w.fs.read(path) == bytes(bad) and w.fs.read(aside) is None


def test_a_shut_sidecar_is_left_as_it_is(built):
    w = family(built)
    w.die(2)
    w.save_game()
    path = f"{rb_save_dir()}\\Virtual Families 1 Patcher Data\\Revive\\Virtual Families{w.slot}.ldw.dat"
    before = w.fs.read(path)
    w.fs.locked.add(w.fs.key(path))
    w.forget()
    assert w.status()["lastLoad"] == 6
    w.save_game()                                  # neither read, rotated, set aside nor replaced while shut
    w.fs.locked.clear()
    assert w.fs.read(path) == before


# ---------------------------------------------------------------- one folder per save (native/common/save_route.h)
def test_after_the_move_the_sidecar_is_written_rotated_and_read_in_the_saves_own_folder(built):
    w = family(built)
    folder = w.own_folder("Revive", w.slot)
    w.die(2)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.sidecar() is None and w.sidecar(w.slot + 20) is None              # nothing in the older layout
    side = rb.read_sidecar(w.fs.read(f"{folder}\\Virtual Families{w.slot}.ldw.dat"))
    copy = rb.read_sidecar(w.fs.read(f"{folder}\\Virtual Families{w.slot + 20}.ldw.dat"))
    assert side is not None and (side.save_hash, side.save_size) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))
    assert copy is not None and copy.save_hash == gen.fnv1a64(w.save_bytes(w.slot + 20))
    assert w.forget() == 1 and w.count() == 1 and w.status()["lastLoad"] == 1 and w.name(0) == "Cal"


def test_a_sidecar_left_in_the_older_place_is_used_where_it_is(built):
    w = family(built)
    w.die(2)
    w.save_game()
    folder = w.own_folder("Revive", w.slot)                                     # moved after the save
    assert w.forget() == 1 and w.count() == 1 and w.status()["lastLoad"] == 1
    w.save_game()
    assert w.sidecar() is not None and w.fs.read(f"{folder}\\Virtual Families{w.slot}.ldw.dat") is None


def test_a_link_at_the_saves_own_data_folder_keeps_the_older_place(built):
    w = family(built)
    folder = w.own_folder("Revive", w.slot)
    seams = w.route_seams()
    data = folder.rsplit("\\", 1)[0]
    seams.link(data)
    w.die(2)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    path = f"{rb_save_dir()}\\Virtual Families 1 Patcher Data\\Revive\\Virtual Families{w.slot}.ldw.dat"
    assert w.sidecar() is not None and w.fs.read(f"{folder}\\Virtual Families{w.slot}.ldw.dat") is None
    from route_seams import link_line
    # the save's file and its older copy (the game's rotation): each written in the older place, each logged
    copy = path.replace(f"Families{w.slot}.", f"Families{w.slot + 20}.")
    assert seams.notes == [link_line(data, path), link_line(data, copy)]
    assert seams.note_logs and seams.note_logs[0].endswith(".log")


def test_a_backup_routed_to_the_older_place_gets_its_folder(built):
    """The older copy's file in the save's own Revive folder is a link, so that copy is routed to the older layout,
    whose Revive folder is not there yet: the game's rotation still takes the sidecar to it (the folder is made), and
    the save's own sidecar is never replaced before it has gone with its save."""
    w = family(built)
    folder = w.own_folder("Revive", w.slot)
    w.die(2)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    own, own_copy = (f"{folder}\\Virtual Families{n}.ldw.dat" for n in (w.slot, w.slot + 20))
    first = w.fs.read(own)
    assert first is not None and w.fs.read(own_copy) is not None
    w.route_seams().link(own_copy)
    older = f"{rb_save_dir()}\\Virtual Families 1 Patcher Data\\Revive"
    assert w.fs.key(older) not in w.fs.dirs
    from route_seams import watch_moves
    moves = watch_moves(w.e, w.fs)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    # the game's rotation: the save's own sidecar went with its save to the older copy's place (Save(slot + 20)
    # writes that copy's own sidecar again afterwards)
    assert (w.fs.key(own), w.fs.key(f"{older}\\Virtual Families{w.slot + 20}.ldw.dat"), 1) in moves
    copy = rb.read_sidecar(w.sidecar(w.slot + 20))                               # the older place
    assert copy is not None and copy.save_hash == gen.fnv1a64(w.save_bytes(w.slot + 20))
    side = rb.read_sidecar(w.fs.read(own))
    assert side is not None and side.save_hash == gen.fnv1a64(w.save_bytes())


def test_a_new_family_sets_aside_the_sidecar_in_both_layouts(built):
    """Codex (PR #319): both layouts hold a Revive sidecar (save_route.h rule 5) when a new family is saved. The
    rotation takes the one routed to with its save; the other layout's copy is set aside too (never deleted), so the
    next load never routes to it and takes the earlier family's dead as the new family's."""
    w = family(built)
    w.die(2)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    first = w.sidecar()                                                         # the older layout
    folder = w.own_folder("Revive", w.slot)
    own = f"{folder}\\Virtual Families{w.slot}.ldw.dat"
    w.fs.write(own, first)                                                      # the save's own place, written last
    w.e.w32(L.FAMILY_TREE, 0)                                                   # a new family: the tree began again
    assert w.save_game() == 1 and w.status()["lastSave"] == 2
    assert w.sidecar() is None and w.fs.read(own) is None
    assert w.fs.read(f"{rb_save_dir()}\\Virtual Families 1 Patcher Data\\Revive\\"
                     f"Virtual Families{w.slot}.ldw.unreadable-1.dat") == first, "moved aside, never deleted"
    w.e.w32(L.FAMILY_TREE, 1)                                # its first generation (the record an earlier file matches)
    assert w.forget() == 1 and w.count() == 0


def test_a_helper_file_that_is_a_link_is_never_written_through(built):
    """The sidecar's ".tmp" in the save's own Revive folder is a junction (vf1_route_helper): the sidecar is still
    written in the save's own place, its temporary file in the older place, never opened through the link, and logged
    in the Python writer's words."""
    from route_seams import helper_line, helper_link
    w = family(built)
    folder = w.own_folder("Revive", w.slot)
    seams = w.route_seams()
    own_file = f"{folder}\\Virtual Families{w.slot}.ldw.dat"
    own_tmp, created = helper_link(seams, w.fs.mkdirs, own_file)
    w.die(2)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    path = f"{rb_save_dir()}\\Virtual Families 1 Patcher Data\\Revive\\Virtual Families{w.slot}.ldw.dat"
    assert rb.read_sidecar(w.fs.read(own_file)) is not None and w.fs.read(path) is None
    assert w.fs.key(own_tmp) not in {w.fs.key(p) for p in created} and w.fs.read(path + ".tmp") is None
    assert seams.notes == [helper_line(own_tmp, path)]


def test_a_deep_save_folder_routes_the_sidecar_to_the_older_layout(built):
    """save_route.h rule 1: a save's own place is used only when its length plus 32 is under 260. In a folder this deep
    there is no room, so even after the player's move made the save's own Revive folder the router uses the older layout: the sidecar lands there, never in the save's own Revive
    folder, and round-trips (written, read back at the next load)."""
    from kids_emu import deep_folder
    w = family(built, save_dir=deep_folder(rb_save_dir()))
    own = f"{w.own_folder('Revive', w.slot)}\\Virtual Families{w.slot}.ldw.dat"
    older = f"{w.sidecar_path().rsplit(chr(92), 1)[0]}\\Virtual Families{w.slot}.ldw.dat"
    w.die(2)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.fs.read(own) is None, "written in the save's own folder although it has no room there"
    side = rb.read_sidecar(w.fs.read(older))
    assert side is not None and (side.save_hash, side.save_size) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))
    assert w.forget() == 1 and w.count() == 1 and w.status()["lastLoad"] == 1 and w.name(0) == "Cal"
    assert not w.e.too_long, w.e.too_long


def test_a_deep_save_folder_keeps_the_sidecar(built):
    """A save folder so deep (about 205 characters) that the game's save paths stay under MAX_PATH but the sidecar,
    its temporary file, its backup's and its set-aside name are past it (260): each is written, rotated with the save,
    read back and set aside by its long form (native/common/long_path.h), exactly as in a short folder. So deep a
    folder has no room for the save's own place (save_route.h rule 1), so the files are in the older layout. Before it the ANSI calls failed there (Windows' own answer,
    ERROR_FILENAME_EXCED_RANGE): no sidecar was ever written and no death was kept for a revival."""
    from kids_emu import deep_folder
    w = family(built, save_dir=deep_folder(rb_save_dir()))
    folder = w.sidecar_path().rsplit("\\", 1)[0]
    path, copy = (f"{folder}\\Virtual Families{n}.ldw.dat" for n in (w.slot, w.slot + 20))
    assert len(w.save_path(w.slot + 20)) < 260 < len(path), (len(w.save_path(w.slot + 20)), len(path))
    w.die(2)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.save_game() == 1 and w.status()["lastSave"] == 1        # the first sidecar goes with its save to N + 20
    side = rb.read_sidecar(w.fs.read(path))
    assert side is not None and (side.save_hash, side.save_size) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))
    older = rb.read_sidecar(w.fs.read(copy))
    assert older is not None and older.save_hash == gen.fnv1a64(w.save_bytes(w.slot + 20))
    assert w.forget() == 1 and w.count() == 1 and w.status()["lastLoad"] == 1 and w.name(0) == "Cal"
    bad = bytearray(w.fs.read(path))
    bad[100] ^= 1
    w.fs.write(path, bytes(bad))
    w.forget()
    assert w.status()["lastLoad"] == 5 and w.count() == 0
    assert w.fs.read(path.replace(".ldw.dat", ".ldw.unreadable-1.dat")) == bytes(bad), "moved aside, never deleted"
    assert not w.e.too_long, w.e.too_long                     # no ANSI call was ever given a path past its limit
    assert ("MoveFileExW", path + ".tmp", path) in w.e.long_calls, w.e.long_calls


def test_a_sidecar_that_cannot_be_written_is_logged_with_the_windows_error(built):
    """Nothing fails silently (the Virtual Families 2 patcher's PR #790): a Revive file that cannot be written is
    logged in vf1revive.log with its whole path, past MAX_PATH too, and Windows' own error; the save is kept."""
    from kids_emu import deep_folder
    w = family(built, save_dir=deep_folder(rb_save_dir()))
    lines = w.capture_log()
    path = w.sidecar_path()
    w.fs.locked.add(w.fs.key(path + ".tmp"))                  # another program holds its temporary file
    w.die(2)
    assert w.save_game() == 1 and w.save_bytes() is not None and w.sidecar() is None
    assert f'slot 1: the Revive file "{path}" could not be written (Windows error 32)\r\n' in lines, lines


# ---------------------------------------------------------------- reviving
def test_a_child_comes_back_as_who_they_were_at_the_age_they_died(built):
    w = family(built)
    personalise(w, 2)
    w.die(2)
    assert w.surviving() == 1
    slot, how = w.revive(0)
    assert how == 1 and slot >= 0
    v, e = w.villager(slot), w.e
    bio = v + 0x2A34
    assert e.cstr(bio + 0x10) == "Cal" and s32(e.r32(bio + 4)) == 0
    assert (s32(e.r32(bio + 0x2C)), s32(e.r32(bio + 0x30))) == (11, 12)            # head and body
    assert s32(e.r32(v + L.VILLAGER_AGE)) == 160                                     # died at 8: back at 8
    assert (s32(e.r32(bio + 8)), s32(e.r32(bio + 0xC))) == (23, 17)                  # name index, voice
    assert e.read(bio + 0x34, 4) == b"Joey" and e.read(bio + 0x4E, 3) == b"Ann"
    assert struct.unpack("<4i", e.read(bio + 0x68, 16)) == (3, 4, 7, 8)
    assert struct.unpack("<6i", e.read(v + 0x13620, 24)) == (4, 5, 6, 7, 8, 9)        # likes, dislikes
    assert (s32(e.r32(v + 0x2B20)), s32(e.r32(v + 0x2B24))) == (91, 12)               # fertility, Wants kids?
    # Moods and needs start fresh: the creator's, not the worn-out ones at death.
    from revive_scenarios import FRESH_STATS
    assert struct.unpack("<6i", e.read(v + L.VILLAGER_STATE + 0x34, 24)) == FRESH_STATS
    assert s32(e.r32(v + L.VILLAGER_HEALTH)) == 90
    # Their own Family Tree entry points at them again, and the game counts them as a surviving child.
    assert s32(e.r32(w.peep(2) + 0x28)) == slot and w.surviving() == 2
    assert w.info(0)["state"] == 2 and w.status()["revived"] == 1


def test_they_come_back_in_their_own_skin_tone(built):
    # vf1skin.dll's two bytes are kept at the death and given back to the new villager.
    w = family(built)
    w.load_skin()
    personalise(w, 2)
    w.skin_tones[2] = (8, 6)                       # Deep brown, born Warm brown
    w.die(2)
    slot, _how = w.revive(0)
    assert slot >= 0 and w.skin_given == [(slot, 8, 6)]


def test_a_snapshot_without_a_tone_leaves_the_newcomers_tone(built):
    # Skin Tones off at the death (or a backfilled snapshot): nothing is given, so the new villager keeps the random
    # tone Skin Tones gives any newcomer.
    w = family(built)
    personalise(w, 2)
    w.die(2)
    w.load_skin()
    slot, _how = w.revive(0)
    assert slot >= 0 and w.skin_given == []


def test_died_at_20_or_older_comes_back_at_exactly_20_with_their_career(built):
    w = family(built)
    personalise(w, 0, career=(12, 3, 10, 2500))
    w.e.w32(w.villager(0) + L.VILLAGER_AGE, 71 * 20 + 7)                # 71 years and 7 units
    w.die(0)
    assert w.info(0)["back_units"] == 400
    slot, how = w.revive(0)
    assert slot >= 0 and s32(w.e.r32(w.villager(slot) + L.VILLAGER_AGE)) == 400
    # The career comes back with them: career, level, +8 and salary as at death (the game keeps no history).
    assert struct.unpack("<4i", w.e.read(w.villager(slot) + 0x2B6C, 16)) == (12, 3, 10, 2500)


# The owner, 2026-11-26, final: younger than 20 -> the age at death (18 and 19 included); 20 or older -> 20.
@pytest.mark.parametrize("units, back", [(17 * 20 + 19, 17 * 20 + 19), (18 * 20, 360), (19 * 20 + 19, 399),
                                         (20 * 20, 400), (20 * 20 + 1, 400), (3, 3)])
def test_the_age_rule_in_the_games_own_units(built, units, back):
    w = family(built)
    w.e.w32(w.villager(3) + L.VILLAGER_AGE, units)
    w.die(3)
    slot, _how = w.revive(0)
    assert s32(w.e.r32(w.villager(slot) + L.VILLAGER_AGE)) == back


def test_a_parent_who_died_with_children_gets_their_place_back(built):
    w = family(built)
    w.die(1)                                       # Bob, parent 2, with children: his entry stays, slot -1
    assert s32(w.e.r32(w.peep(1) + 0x28)) == -1
    slot, how = w.revive(0)
    assert how == 4 and s32(w.e.r32(w.peep(1) + 0x28)) == slot


def remarried(built):
    """Ann married Bob; Bob died before any child (the game frees his place); Ann married Eli."""
    w = world(built)
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    w.marry(0, 1)
    w.die(1)                                       # no children: the game frees the spouse's place
    assert w.e.read(w.peep(1) + 0x1A, 1) == b"\0"
    w.set_villager(4, "Eli", 0, years=30, head=9, body=10)
    w.marry(0, 4)                                  # Ann remarried
    return w


def test_a_spouse_whose_partner_remarried_takes_no_place_in_the_tree(built):
    # The owner, 2026-11-26: a family member living in the house, with NO child place: the tree's data, its child
    # count, the surviving children (heirs, Next Generation) and the vf1kids extras are all untouched.
    w = remarried(built)
    w.load_kids()
    tree_before = w.e.read(L.FAMILY_TREE, 4 + 30 * L.FAMILY_RECORD_SIZE)
    surviving = w.surviving()
    slot, how = w.revive(0)
    assert slot >= 0 and how == 7
    assert w.e.read(L.FAMILY_TREE, 4 + 30 * L.FAMILY_RECORD_SIZE) == tree_before
    assert s32(w.e.r32(w.record() + L.RECORD_CHILD_COUNT)) == 0 and w.surviving() == surviving
    assert w.kids_revived == []
    assert w.e.read(w.villager(slot) + L.VILLAGER_PRESENT, 1) == b"\x01"   # in the house


def test_the_tree_screen_draws_them_under_the_current_spouse(built):
    # The game's own row draw (0x439BA0) for the current generation: Ann, then Eli, then -- by the same spouse block,
    # one parent step lower -- Bob, with the game's own frame (image 0xC1), name and portrait. No child is drawn.
    w = remarried(built)
    slot, _how = w.revive(0)
    d = w.draw_tree_row()
    frames = [f for f in d["images"] if f["id"] == 0xC1]
    names = [t["text"] for t in d["texts"]]
    assert names == [b"Ann", b"Eli", b"Bob"] and len(frames) == 3
    step = w.scene_step()
    assert frames[2]["x"] == frames[1]["x"] and frames[2]["y"] == frames[1]["y"] + step
    eli, bob = d["texts"][1], d["texts"][2]
    assert (bob["x"], bob["y"]) == (eli["x"], eli["y"] + step) and bob["colour"] == eli["colour"] and bob["font"] == eli["font"]
    portraits = d["portraits"]
    assert [(p["sex"], p["head"], p["body"]) for p in portraits] == [(1, 3, 4), (0, 9, 10), (0, 7, 8)]
    assert portraits[2]["y"] == portraits[1]["y"] + step
    assert d["shades"] == []                       # alive: not shaded as the dead are
    assert [i for i in d["images"] if i["id"] == 0xC2] == []                # no child frame
    # The row's own state is put back: the record and the frame the rest of the row reads.
    assert d["edi_after"] == w.record()


def test_the_tree_screen_is_unchanged_without_them(built):
    w = remarried(built)
    d = w.draw_tree_row()
    assert [t["text"] for t in d["texts"]] == [b"Ann", b"Eli"] and len([f for f in d["images"] if f["id"] == 0xC1]) == 2


def test_an_earlier_generation_row_is_unchanged(built):
    w = remarried(built)
    w.revive(0)
    w.set_villager(6, "Ivy", 1, years=20, head=5, body=6)
    w.e.write(w.villager(0) + L.VILLAGER_PRESENT, b"\0")
    assert w.adopt_new_person(6) == 1              # a new generation: Bob's row is history now
    d = w.draw_tree_row(gen=0)
    assert b"Bob" not in [t["text"] for t in d["texts"]]


def test_clicking_them_opens_the_games_own_person_window(built):
    w = remarried(built)
    slot, _how = w.revive(0)
    w.draw_tree_row()
    step = w.scene_step()
    # On Bob's frame (one parent step under Eli): the game's own person dialog, with Bob's record.
    shown = w.tree_click(w.scene_field(0x68) + 30, w.scene_field(0x6C) + 2 * step + 30)
    assert shown == [(b"Bob", 0, 7, 8, slot)]
    # On Eli's frame: the game's own click, as before.
    assert w.tree_click(w.scene_field(0x68) + 30, w.scene_field(0x6C) + step + 30) == [(b"Eli", 0, 9, 10, 4)]
    # Beside the frames: nothing.
    assert w.tree_click(w.scene_field(0x68) + 30, w.scene_field(0x6C) + 3 * step + 60) == []


def test_every_revived_former_spouse_is_drawn_and_clickable(built):
    """Ann, widowed twice, married a third time: both late husbands are back, each one parent step lower."""
    w = remarried(built)
    w.die(4)
    w.set_villager(5, "Gus", 0, years=31, head=13, body=14)
    w.marry(0, 5)
    bob, eli = w.revive(0), w.revive(1)
    assert bob[1] == eli[1] == 7
    d = w.draw_tree_row()
    step = w.scene_step()
    texts = d["texts"]
    assert [t["text"] for t in texts] == [b"Ann", b"Gus", b"Bob", b"Eli"]
    assert [t["y"] - texts[1]["y"] for t in texts[1:]] == [0, step, 2 * step]
    assert [(p["head"], p["body"]) for p in d["portraits"]] == [(3, 4), (13, 14), (7, 8), (9, 10)]
    assert d["edi_after"] == w.record()
    x, y = w.scene_field(0x68) + 30, w.scene_field(0x6C) + 30
    assert w.tree_click(x, y + step)[0][0] == b"Gus"
    assert w.tree_click(x, y + 2 * step) == [(b"Bob", 0, 7, 8, bob[0])]
    assert w.tree_click(x, y + 3 * step) == [(b"Eli", 0, 9, 10, eli[0])]
    assert w.tree_click(x, y + 4 * step + 30) == []


def test_another_person_in_their_slot_is_not_drawn_under_the_spouse(built):
    """Bob came back, then his slot became someone else's: never drawn, nor opened, as Ann's late husband."""
    w = remarried(built)
    slot, _how = w.revive(0)
    w.die(slot)
    w.set_villager(slot, "Hal", 0, years=8, head=7, body=8)
    assert [t["text"] for t in w.draw_tree_row()["texts"]] == [b"Ann", b"Eli"]
    w = remarried(built)                                      # and when nothing told of his going
    slot, _how = w.revive(0)
    w.set_villager(slot, "Hal", 0, years=8, head=17, body=18)
    assert [t["text"] for t in w.draw_tree_row()["texts"]] == [b"Ann", b"Eli"]
    step = w.scene_step()
    assert w.tree_click(w.scene_field(0x68) + 30, w.scene_field(0x6C) + 2 * step + 30) == []


def test_a_spouse_whose_place_is_still_free_comes_back_as_the_spouse(built):
    w = world(built)
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    w.marry(0, 1)
    w.die(1)
    slot, how = w.revive(0)
    assert how == 4
    p2 = w.peep(1)
    assert w.e.read(p2 + 0x1A, 1) == b"\x01" and w.e.cstr(p2) == "Bob" and s32(w.e.r32(p2 + 0x28)) == slot


def test_a_child_7_to_28_gets_their_place_back_through_up_to_28_children(built):
    w = family(built)
    w.load_kids()
    w.set_villager(5, "Fay", 1, years=6, head=15, body=16, career=INVALID)   # an extra child: not in the stock tree
    w.extra_children[5] = (1, "Fay")
    w.die(5)
    assert w.info(0)["role"] == 8
    slot, how = w.revive(0)
    assert how == 2 and w.kids_revived == [(5, 1, "Fay", slot)]


# ---------------------------------------------------------------- refusals
def test_refused_when_they_are_alive(built):
    w = family(built)
    w.die(2)
    w.set_villager(2, "Cal", 0, years=8, head=11, body=12)        # a stale snapshot: Cal is in the house
    assert w.info(0)["why"] == 3
    assert w.revive(0)[0] == -3


@pytest.mark.parametrize("parent", [0, 1])
def test_the_dead_stay_revivable_after_a_parent_of_their_generation_changes_sex(built, parent):
    # Change Sex and Gender Presentation (vf1gender.dll) writes the villager's and the current generation's own Family
    # Tree entry's sex, then tells the companions: the snapshots recording that parent at the death follow.
    w = family(built)
    w.die(2)
    old = s32(w.e.r32(w.peep(parent) + 0x1C))
    w.e.w32(w.villager(parent) + 0x2A38, 1 - old)
    w.e.w32(w.peep(parent) + 0x1C, 1 - old)
    assert s32(w.e.call(w.e.dll_export("VvfpFamilyMemberSexChanged"), (1, parent, old, 1 - old))) == 1
    assert w.info(0)["why"] == 0
    assert w.revive(0)[0] >= 0
    # another person's sex change moves nothing
    w2 = family(built)
    w2.die(3)
    assert s32(w2.e.call(w2.e.dll_export("VvfpFamilyMemberSexChanged"), (1, 2, 0, 1))) == 0


def test_refused_a_second_time(built):
    w = family(built)
    w.die(2)
    assert w.revive(0)[0] >= 0
    assert w.revive(0)[0] == -1 and w.info(0)["why"] == 1


def test_refused_for_an_earlier_generation(built):
    w = family(built)
    w.die(2)
    w.next_generation(3, 1)                        # Dee inherits the house
    assert w.info(0)["why"] == 2 and w.revive(0)[0] == -2


def test_refused_when_the_house_is_full(built):
    w = family(built)
    w.die(2)
    for s in range(30):
        if not w.e.read(w.villager(s) + L.VILLAGER_PRESENT, 1)[0]:
            w.set_villager(s, f"P{s}", s % 2, years=30)
    assert w.revive(0)[0] == -4


def test_a_failed_read_back_takes_the_new_villager_away_and_changes_nothing(built):
    w = family(built)
    w.die(2)
    w.spawn_age_override = 999                     # the creator gives the wrong age
    tree_before = w.e.read(w.record(), L.FAMILY_RECORD_SIZE)
    slot, _how = w.revive(0)
    assert slot == -7
    assert w.e.read(w.record(), L.FAMILY_RECORD_SIZE) == tree_before
    # The new villager (named Cal by the write-back) was taken away again: nobody alive is called Cal.
    assert [s for s in range(30) if w.e.read(w.villager(s) + L.VILLAGER_PRESENT, 1)[0]
            and s32(w.e.r32(w.villager(s) + L.VILLAGER_HEALTH)) > 0
            and w.e.cstr(w.villager(s) + L.VILLAGER_NAME) in ("Fresh", "Cal")] == []
    assert w.info(0)["state"] == 1                 # still dead, still revivable


@pytest.mark.parametrize("mark", [0, 3])          # unknown (an older file), "unknown -> 20" (the backfill now)
def test_an_unknown_age_at_death_comes_back_at_20(built, mark):
    w = family(built)
    w.die(2)
    w.save_game()
    path = f"{rb_save_dir()}\\Virtual Families 1 Patcher Data\\Revive\\Virtual Families{w.slot}.ldw.dat"
    side = rb.read_sidecar(w.fs.read(path))
    raw = bytearray(side.entries[0])
    at = 2 * rb.FIELDS.index("age at death")
    bits = (struct.unpack_from("<Q", raw, rb.E_MARKS)[0] & ~(3 << at)) | (mark << at)
    struct.pack_into("<Q", raw, rb.E_MARKS, bits)
    w.fs.write(path, rb.render_sidecar(w.save_bytes(), side.generations, side.parent_slot, side.parent_sex, [bytes(raw)]))
    w.forget()
    i = w.info(0)
    assert (i["why"], i["back_units"], i["age_known"]) == (0, 400, 0)   # Cal died at 8, but that is not known
    # The Revive page's line (vf1fun family_page.inc): "died at ?", and "back at 20", never "back at ?" (live bug).
    assert page_ages(page_harness_emu(), i) == ("?", "20")
    slot, _how = w.revive(0)
    assert slot >= 0 and s32(w.e.r32(w.villager(slot) + L.VILLAGER_AGE)) == 400


# ---------------------------------------------------------------- the Revive page's ages (vf1fun.dll)
# vf1fun's ReviveAgeTexts, the two ages of a Revive page line, run in a harness DLL that includes vf1fun.cpp, fed the
# VF1Revive_Info vf1revive.dll gives. Before the fix the page showed "back at ?" whenever the age at death was
# unknown, though vf1revive brings them back at 20 (the owner's rule: unknown -> 20).
PAGE_HARNESS = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) void __cdecl T_ReviveAgeTexts(const int *info, wchar_t *died, wchar_t *back) {
    ReviveAgeTexts(info, died, back, 24);
}
'''
_page_dll = {}


def page_harness_emu():
    import kids_emu
    if "dll" not in _page_dll:
        need_toolchain()
        out = Path(os.environ.get("TEMP", ".")) / f"vf1_revive_page_{os.getpid()}"
        out.mkdir(exist_ok=True)
        src = out / "revive_page_harness.cpp"
        src.write_text(PAGE_HARNESS.replace("@SOURCE@", (ROOT / "native" / "vf1fun" / "vf1fun.cpp").as_posix()),
                       encoding="utf-8")
        dll = out / "revive_page_harness.dll"
        bat = out / "build.bat"
        bat.write_text("@echo off\r\n"
                       f'call "{VCVARS}" >nul || exit /b 1\r\n'
                       f'cl /nologo /O2 /MT /EHsc /W3 /LD "{src}" /Fo"{out}\\\\" /Fe"{dll}" '
                       "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
                       encoding="ascii")
        r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True, env=_env())
        assert r.returncode == 0, r.stdout + r.stderr
        _page_dll["dll"] = dll
    return kids_emu.Emu(vanilla_exe(), _page_dll["dll"])


def page_ages(e, info):
    keys = ("state", "why", "sex", "died_units", "cause", "generation", "role", "exact", "back_units", "source",
            "age_known")
    raw = e.alloc(4 * 11)
    e.write(raw, struct.pack("<11i", *(info[k] for k in keys)))
    died, back = e.alloc(48), e.alloc(48)
    e.call(e.dll_export("T_ReviveAgeTexts"), (raw, died, back))
    return e.wstr(died), e.wstr(back)


@pytest.mark.parametrize("years, expected", [(8, ("8", "8")), (19, ("19", "19")), (20, ("20", "20")),
                                             (31, ("31", "20"))])
def test_the_revive_page_shows_the_age_they_come_back_at(built, years, expected):
    w = family(built)
    w.e.w32(w.villager(2) + L.VILLAGER_AGE, years * 20)
    w.die(2)
    i = w.info(0)
    assert i["age_known"] == 1 and i["died_units"] == years * 20
    assert page_ages(page_harness_emu(), i) == expected
    slot, _how = w.revive(0)
    assert s32(w.e.r32(w.villager(slot) + L.VILLAGER_AGE)) == int(expected[1]) * 20


def test_the_revive_page_line_uses_the_age_texts():
    page = (ROOT / "native" / "vf1fun" / "family_page.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    line = page[page.index("static void ReviveLine("):]
    line = line[:line.index("\n}\n")]
    assert "ReviveAgeTexts(info, died, back, 24);" in line
    assert '"?"' not in line and "info[10]" not in line          # "?" for the age at death only, in ReviveAgeTexts


# ---------------------------------------------------------------- a revived spouse is a grown-up at 19
def test_the_at_19_call_is_hooked_only_with_the_setting(built):
    stock = (0x48F080 - (0x489EAC + 5)) & 0xFFFFFFFF
    assert world(built).e.r32(0x489EAD) != stock                          # retargeted to the DLL
    assert world(built, setting=0).e.r32(0x489EAD) == stock


def test_a_revived_spouse_with_no_career_is_not_sent_to_college_at_19(built):
    # The owner, 2026-11-26: treated as an adult. The game's own ageing code from the age test at 0x489E96: with no
    # career a 19-year-old is sent away; for the revived spouse HasCareer at 0x489EAC answers "yes" (this call only).
    w = family(built)
    w.e.write(w.villager(1) + 0x2B6C, struct.pack("<4i", -1, 0, 10, 0))    # Bob never had a career
    w.die(1)                                       # Bob, the spouse, dies with children: his place waits
    slot, how = w.revive(0)
    assert how == 4 and w.e.r32(w.villager(slot) + 0x2B6C) == INVALID     # no career
    assert w.at_19(slot) == "stays"
    assert w.e.read(w.villager(slot) + L.VILLAGER_LEFT_HOME, 1) == b"\0"
    assert w.e.r32(w.villager(slot) + 0x2B6C) == INVALID                  # still no career: nothing else changes
    assert s32(w.e.r32(w.villager(slot) + L.VILLAGER_AGE)) >= 380


def test_a_revived_spouse_given_another_name_is_still_grown_up(built):
    """A new name in the Details screen, a load, a new look, then another name: the same person all along."""
    w = world(built)
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8, career=INVALID)
    w.marry(0, 1)
    w.die(1)
    w.set_villager(4, "Eli", 0, years=30, head=9, body=10)
    w.marry(0, 4)
    slot, how = w.revive(0)
    assert how == 7 and w.at_19(slot) == "stays"
    name = w.villager(slot) + L.VILLAGER_NAME
    w.e.write(name, b"Robert\0")
    assert w.at_19(slot) == "stays"
    assert [t["text"] for t in w.draw_tree_row()["texts"]] == [b"Ann", b"Eli", b"Robert"]
    w.e.write(name, b"Bobby\0")
    w.save_game()
    w.forget()
    w.e.w32(w.villager(slot) + L.VILLAGER_HEAD, 21)           # Change Appearance
    assert w.at_19(slot) == "stays"
    w.e.write(name, b"Rob\0")
    assert w.at_19(slot) == "stays"


def test_a_revived_18_year_old_with_no_career_follows_the_games_own_rules(built):
    # The owner, final: died at 18 -> back at 18, and the game's own at-19 college exit applies to them, spouse or not.
    w = family(built)
    w.e.write(w.villager(1) + 0x2B6C, struct.pack("<4i", -1, 0, 10, 0))
    w.e.w32(w.villager(1) + L.VILLAGER_AGE, 18 * 20 + 5)
    w.die(1)
    slot, how = w.revive(0)
    assert how == 4 and s32(w.e.r32(w.villager(slot) + L.VILLAGER_AGE)) == 18 * 20 + 5
    assert w.at_19(slot) == "leaves"
    assert w.try_for_a_baby(0) is None             # no career, not 20: no father by the game's own rule


def test_a_child_with_no_career_still_goes_to_college_at_19(built):
    w = family(built)
    assert w.at_19(3) == "leaves"                  # Dee, never revived: the game's own rule
    w.die(2)
    slot, how = w.revive(0)                        # Cal, a revived CHILD: the game's own rule too
    assert how == 1 and w.at_19(slot) == "leaves"


def test_the_grown_up_rule_survives_a_save_and_load(built):
    w = family(built)
    w.e.write(w.villager(1) + 0x2B6C, struct.pack("<4i", -1, 0, 10, 0))
    w.die(1)
    slot, _how = w.revive(0)
    w.save_game()
    w.forget()
    assert w.info(0)["state"] == 2 and w.at_19(slot) == "stays"


def s32(v):
    return struct.unpack("<i", struct.pack("<I", v & 0xFFFFFFFF))[0]


def test_a_backfilled_snapshot_is_read_and_revived_with_its_unknown_fields_fresh(built):
    # The patcher's backfill writes the same file: a child the Family Tree and the log remember (no record left).
    w = family(built)
    w.die(2)
    w.save_game()
    tree = lambda which: w.e.read(w.peep(which), rb.PEEP_SIZE)  # noqa: E731
    d = rb.Dead("Cal", 0, 11, 12, 1, 2, tree(2), tree(0), tree(1), age_years=8, cause=0)
    entry = rb.build_entry(d, None, rb.SOURCE_TREE, False, "Cal")
    path = rf"{rb_save_dir()}\Virtual Families 1 Patcher Data\Revive\Virtual Families{w.slot}.ldw.dat"
    w.fs.write(path, rb.render_sidecar(w.save_bytes(), 1, 0, 1, [entry]))
    w.forget()
    i = w.info(0)
    assert (i["source"], i["exact"], i["age_known"], i["why"], i["back_units"]) == (rb.SOURCE_TREE, 0, 1, 0, 160)
    slot, how = w.revive(0)
    assert how == 1 and slot >= 0
    v = w.villager(slot)
    from revive_scenarios import FRESH_VOICE, FRESH_FERTILITY
    assert w.e.cstr(v + L.VILLAGER_NAME) == "Cal" and s32(w.e.r32(v + L.VILLAGER_HEAD)) == 11
    assert s32(w.e.r32(v + 0x2A34 + 0xC)) == FRESH_VOICE and s32(w.e.r32(v + 0x2B20)) == FRESH_FERTILITY
    assert s32(w.e.r32(v + L.VILLAGER_AGE)) == 160


# ---------------------------------------------------------------- a revived spouse can have babies
def no_career(w, slot):
    w.e.write(w.villager(slot) + 0x2B6C, struct.pack("<4i", -1, 0, 10, 0))


def test_a_revived_father_with_no_career_can_father_a_baby(built):
    # The owner, 2026-11-26: the game's own try-for-a-baby step chooses the parents with GetMatriarch / GetPatriarch
    # (a career needed); for a revived spouse with none it counts them as having one.
    w = family(built)
    no_career(w, 1)
    w.die(1)                                       # Bob, the father, dies with children; Ann has a career
    assert w.try_for_a_baby(0) is None             # nobody with a career is a father: the game gives up
    slot, how = w.revive(0)
    assert how == 4
    mother, father, pregnant = w.try_for_a_baby(0)
    assert (mother, father, pregnant) == (0, slot, True)


def test_a_revived_mother_with_no_career_can_have_a_baby(built):
    w = family(built)
    no_career(w, 0)
    w.die(0)                                       # Ann, the mother (the founder), dies with children
    slot, how = w.revive(0)
    assert how == 3
    mother, father, pregnant = w.try_for_a_baby(slot)
    assert (mother, father, pregnant) == (slot, 1, True)


def test_a_revived_child_with_no_career_is_still_no_parent(built):
    w = family(built)
    w.e.write(w.villager(1) + L.VILLAGER_PRESENT, b"\0")  # Bob is away (not dead): Ann has no man with a career
    w.die(2)                                       # Cal, a child, then revived: no career, no baby
    slot, how = w.revive(0)
    assert how == 1
    w.e.w32(w.villager(slot) + L.VILLAGER_AGE, 400)
    assert w.try_for_a_baby(0) is None             # the game's own rule for him


def test_a_drop_on_the_spouse_counts_the_revived_spouse_as_having_a_career(built):
    w = family(built)
    no_career(w, 1)
    w.die(1)
    slot, _how = w.revive(0)
    assert w.drop_on_spouse_careers(0, slot) == "both"
    assert w.drop_on_spouse_careers(0, 3) == "no"  # Dee, a child with no career: the game's own answer


def test_with_no_revived_grown_up_the_games_own_choice_stands(built):
    w = family(built)
    mother, father, pregnant = w.try_for_a_baby(0)
    assert (mother, father, pregnant) == (0, 1, True)
