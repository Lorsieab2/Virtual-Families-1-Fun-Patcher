"""Family Members Have Last Names' DLL (native/vf1last/vf1last.cpp; docs/LAST_NAMES.md), the shipped DLL built and
run under emulation with the game's own code at every hooked call (tests/last_names_scenarios.py). Each of the
owner's rules (2026-11-28, the Virtual Villagers patcher's) is a test below."""
from __future__ import annotations

import struct
import subprocess

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

from conftest import ROOT  # noqa: E402
import vf1_last_names as ln  # noqa: E402
import vf1_logs_sites as L  # noqa: E402
from test_family_history import _env, need_toolchain, vanilla_exe  # noqa: E402

INVALID = 0xFFFFFFFF
HOW_BORN, HOW_SPOUSE, HOW_ADOPTED, HOW_FOUNDER = 1, 2, 3, 4


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("last_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_last.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"exe": exe, "dll": out / "vf1last.dll"}


def world(built, **kw):
    from last_names_scenarios import LastNamesWorld
    return LastNamesWorld(built["exe"], built["dll"], **kw)


def family(built, mother="Ann Hopkins", father="Bob Hunter", rules=None, **kw):
    """The founder (the mother, 26) married to the father (27); the try-for-a-baby step's patriarch is him."""
    w = world(built, **kw)
    w.start_family(0, mother, 1, 26)
    w.set_villager(1, father, 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    w.mother, w.father = 0, 1
    if rules is not None:
        w.write_rules(rules)
    return w


def born(w, names=("Cid",), rolls=(99, 99)):
    w.conceive(rolls=list(rolls), names=list(names))
    return [w.name(s) for s in w.spawned]


# ---------------------------------------------------------------------------------------------- install
def test_off_installs_nothing(built):
    w = world(built, setting=0)
    assert w.installed == 0 and w.changed_code() == set() and w.status()["requested"] == 0


def test_on_moves_only_the_seven_calls(built):
    w = world(built)
    assert w.installed == 1
    from last_names_scenarios import CALLS
    allowed = {site + k for site in CALLS.values() for k in range(1, 5)}
    assert w.changed_code() and w.changed_code() <= allowed


def test_another_executable_installs_nothing(built):
    def before(w):
        w.e.write(0x4365A2, b"\x90")              # the adoption candidate's mov ecx, villagers is not there
    w = world(built, before_install=before)
    assert w.installed == 0 and w.changed_code() == {0x4365A2}


def test_a_companions_wrapper_at_a_call_is_chained(built):
    def before(w):
        stub = w.e.fake_code(b"\xE9" + b"\0" * 4)                  # jmp to the stock Impregnate
        w.e.write(stub + 1, struct.pack("<i", 0x4864D0 - (stub + 5)))
        w.e.write(0x48EBB3, struct.pack("<i", stub - (0x48EBB2 + 5)))
        w.wrapper = stub
    w = world(built, before_install=before)
    assert w.installed == 1
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Hunter"], "the wrapper was called and the baby named"


# ---------------------------------------------------------------------------------------------- babies
def test_a_baby_takes_the_fathers_last_name_by_default(built):
    w = family(built)
    assert born(w) == ["Cid Hunter"]
    assert "Cid Hunter" in w.tree_names(), "its Family Tree entry too"
    assert w.status()["given"] == 1


def test_the_familys_rule_from_the_mother(built):
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tmother\n")
    assert born(w) == ["Cid Hopkins"]


def test_twins_and_triplets_each_get_one(built):
    w = family(built)
    assert born(w, names=("Cid", "Dee", "Eve"), rolls=(0, 0)) == ["Cid Hunter", "Dee Hunter", "Eve Hunter"]


def test_from_the_father_never_gives_the_mothers(built):
    w = family(built, father="Bob")
    assert born(w) == ["Cid"], "a known father with no last name gives none"
    w = family(built, mother="Ann", rules="VF1 LAST NAMES v1\nrule\tmother\n")
    assert born(w) == ["Cid"]


def test_a_father_the_game_does_not_know_leaves_the_mothers(built):
    w = family(built)
    w.e.write(w.record() + L.RECORD_PARENT2 + L.PEEP_HEAD, struct.pack("<i", 99))   # not the step's father any more
    assert born(w) == ["Cid Hopkins"]


def test_fifty_fifty_and_its_fall_back(built):
    seen = set()
    for seed in range(1, 40):
        w = family(built, rules="VF1 LAST NAMES v1\nrule\trandom\n", seed=seed)
        seen.update(born(w))
        if seen == {"Cid Hunter", "Cid Hopkins"}:
            break
    assert seen == {"Cid Hunter", "Cid Hopkins"}, "either parent's, by the DLL's own coin"
    for seed in range(1, 8):
        w = family(built, father="Bob", rules="VF1 LAST NAMES v1\nrule\trandom\n", seed=seed)
        assert born(w) == ["Cid Hopkins"], "the other parent's when the coin's has none"


def test_a_parents_own_rule_wins_over_the_familys(built):
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tfather\nperson\tAnn Hopkins\t3\t4\tF\tmother\n")
    assert born(w) == ["Cid Hopkins"]
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tmother\nperson\tBob Hunter\t7\t8\tM\tfather\n")
    assert born(w) == ["Cid Hunter"]


def test_a_name_the_player_said_is_one_first_name_has_no_last_name(built):
    """The Last Names window's "'Ray' is a last name" tick, unticked: a "whole" line in the record."""
    w = family(built, father="Billy Ray")
    assert born(w) == ["Cid Ray"], "the second word is a last name unless the player says otherwise"
    w = family(built, father="Billy Ray", rules="VF1 LAST NAMES v1\nwhole\tBilly Ray\n")
    assert born(w) == ["Cid"], "from the father, who has none"
    w = family(built, father="Billy Ray II", rules="VF1 LAST NAMES v1\nwhole\tBilly Ray\nrule\trandom\n")
    assert born(w) == ["Cid Hopkins"], "a numeral after it is passed over; 50:50 gives the mother's"
    w = family(built, father="Billy Ray Hunter", rules="VF1 LAST NAMES v1\nwhole\tBilly Ray\n")
    assert born(w) == ["Cid Hunter"], "a last name after it is his"


def test_an_own_rule_is_the_persons_by_name_head_body_and_sex(built):
    w = family(built, rules="VF1 LAST NAMES v1\nperson\tAnn Hopkins\t3\t4\tM\tmother\n")
    assert born(w) == ["Cid Hunter"], "another sex: not her line"
    w = family(built, rules="VF1 LAST NAMES v1\nperson\tAnn Hopkins\t3\t4\tF\tmother\nperson\tAnn Hopkins\t3\t4\tF\tlist\n")
    assert born(w) == ["Cid Hunter"], "her two lines of this look disagree: no own rule"


def test_an_own_rule_follows_a_look_the_game_or_the_patcher_changed_without_telling(built):
    """The Virtual Families 2 patcher's bug (its PR #631): a parent's own rule was found only by their exact look, so a
    new outfit or hairstyle (the game's own store outfits never tell vf1last.dll) or the Family Tree's older look (the
    try-for-a-baby step passes the father's look from the tree) lost it and the family's rule (from the father) won.
    Now the name and sex find it: exact look first, then their lines that agree, then the same head, then the same
    body."""
    # the mother's own rule (from the mother), then she changes her outfit and her hairstyle
    for head, body in ((3, 40), (12, 4), (12, 40)):
        w = family(built, rules="VF1 LAST NAMES v1\nrule\tfather\nperson\tAnn Hopkins\t3\t4\tF\tmother\n")
        v = w.villager(0)
        w.e.w32(v + 0x2A60, head)
        w.e.w32(v + 0x2A64, body)
        assert born(w) == ["Cid Hopkins"], (head, body)
    # the father's own rule recorded with his new look; the Family Tree (and so the try-for-a-baby step) has the old one
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tmother\nperson\tBob Hunter\t9\t30\tM\tfather\n")
    assert born(w) == ["Cid Hunter"], "his rule, though the step passed the tree's 7 / 8"
    # lines that disagree: the ones with the same head decide, else the ones with the same body, else none
    two = "VF1 LAST NAMES v1\nrule\tfather\nperson\tAnn Hopkins\t3\t9\tF\tmother\nperson\tAnn Hopkins\t5\t4\tF\tlist\n"
    assert born(family(built, rules=two)) == ["Cid Hopkins"], "neither exact: the same head (3) decides"
    two = "VF1 LAST NAMES v1\nrule\tfather\nperson\tAnn Hopkins\t8\t4\tF\tmother\nperson\tAnn Hopkins\t9\t5\tF\tlist\n"
    assert born(family(built, rules=two)) == ["Cid Hopkins"], "no line with her head: the same body (4) decides"
    two = "VF1 LAST NAMES v1\nrule\tfather\nperson\tAnn Hopkins\t8\t9\tF\tmother\nperson\tAnn Hopkins\t9\t8\tF\tlist\n"
    assert born(family(built, rules=two)) == ["Cid Hunter"], "nothing decides: no own rule, the family's"
    # someone else's line (another name, or her name with another sex) is never hers
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tfather\nperson\tAnn Hopkins\t3\t4\tM\tmother\n"
                            "person\tAnn Hopper\t3\t4\tF\tmother\n")
    assert born(w) == ["Cid Hunter"]


def test_an_own_rule_follows_a_sex_change(built):
    """Change Sex and Gender Presentation tells vf1last.dll (VvfpFamilyMemberSexChanged, game 1): the person's own
    "person" line takes the new sex, so their rule keeps applying (Codex, #145); nobody else's line changes."""
    rules = ("VF1 LAST NAMES v1\nrule\tfather\nperson\tAnn Hopkins\t3\t4\tF\tmother\n"
             "person\tAnn Hopkins\t3\t5\tF\tlist\ngiven\tAnn Hopkins\t3\t4\tF\ngiven\tAnn Hopkins\t3\t5\tF\n")
    w = family(built, rules=rules)
    told = w.e.dll_export("VvfpFamilyMemberSexChanged")
    assert w.e.call(told, (2, 0, 1, 0)) == 0, "another game: refused"
    assert w.e.call(told, (1, 0, 1, 0)) == 1
    assert w.rules_text() == rules.replace("\t3\t4\tF", "\t3\t4\tM")
    assert w.e.call(told, (1, 0, 0, 1)) == 1
    assert w.rules_text() == rules, "changed back"


def test_an_own_rule_follows_a_reset_to_original(built):
    """Reset to original (vf1origlook.dll) and Change Appearance (vf1fun.dll) tell vf1last.dll (VF1Last_LookChanged)
    after a head or body change: the person's own "person" line (the old head and body, their sex) takes the new
    ones, so their rule keeps applying; nobody else's line changes."""
    rules = ("VF1 LAST NAMES v1\nrule\tfather\nperson\tAnn Hopkins\t3\t4\tF\tmother\n"
             "person\tAnn Hopkins\t3\t5\tF\tlist\nperson\tAnn Hopkins\t3\t4\tM\tvillage\n"
             "given\tAnn Hopkins\t3\t4\tF\ngiven\tAnn Hopkins\t3\t4\tM\n")
    w = family(built, rules=rules)
    v = w.villager(0)
    w.e.w32(v + 0x2A60, 12)
    w.e.w32(v + 0x2A64, 40)
    w.e.write(w.record() + L.RECORD_PARENT1 + L.PEEP_HEAD, struct.pack("<ii", 12, 40))   # as SyncTreeLook does
    told = w.e.dll_export("VF1Last_LookChanged")
    assert w.e.call(told, (0, 3, 4)) == 1
    assert w.rules_text() == rules.replace("\t3\t4\tF", "\t12\t40\tF")
    assert born(w) == ["Cid Hopkins"], "her own rule (from the mother) still applies"
    now = w.rules_text()
    assert w.e.call(told, (0, 3, 4)) == 1 and w.rules_text() == now, "told again: no line of the old look left"
    for src in ("vf1origlook/vf1origlook.cpp", "vf1fun/family.inc"):
        assert '"VF1Last_LookChanged"' in (ROOT / "native" / src).read_text(encoding="utf-8"), src


def test_disagreeing_own_rules_toss_a_coin_for_each_child(built):
    rules = ("VF1 LAST NAMES v1\nrule\tvillage\nperson\tAnn Hopkins\t3\t4\tF\tmother\n"
             "person\tBob Hunter\t7\t8\tM\tfather\n")
    seen = set()
    for seed in range(1, 40):
        w = family(built, rules=rules, seed=seed)
        seen.update(born(w))
    assert seen == {"Cid Hunter", "Cid Hopkins"}, "never the family's rule"


def test_random_from_the_list_draws_every_name_that_fits(built):
    names = set()
    for seed in range(1, 25):
        w = family(built, rules="VF1 LAST NAMES v1\nperson\tAnn Hopkins\t3\t4\tF\tlist\n", seed=seed)
        (child,) = born(w)
        assert child.startswith("Cid ") and child[4:] in ln.POOL
        names.add(child)
    assert len(names) > 5, "a fresh draw for each child"


def test_random_from_ever_used_names(built):
    seen = set()
    for seed in range(1, 30):
        w = family(built, mother="Ann", father="Bob",
                   rules="VF1 LAST NAMES v1\nrule\tvillage\nused\tQuinn\nused\tTorres\n", seed=seed)
        seen.update(born(w))
    assert seen == {"Cid Quinn", "Cid Torres"}
    w = family(built, mother="Ann", father="Bob", rules="VF1 LAST NAMES v1\nrule\tvillage\n")
    (child,) = born(w)
    assert child[4:] in ln.POOL, "none ever used: the list"


def test_the_last_name_is_added_only_when_the_whole_name_fits(built):
    w = family(built, father="Bob Featherstoneh")             # "Cid Featherstoneh": 18 bytes, what the game keeps
    assert born(w) == ["Cid Featherstoneh"], "18 bytes: fits"
    w = family(built, father="Bob Featherstoneh")
    assert born(w, names=("Cidney",)) == ["Cidney"], "21 bytes: no room, the name is kept"
    assert w.status()["kept"] == 1 and w.rules_text() is None


def test_a_short_form_whose_whole_name_is_not_known_is_kept(built):
    w = family(built)
    w.add_child(2, "Bartholomew...", 0, years=5)
    assert w.give(2, HOW_BORN, 0, 1) == 0 and w.name(2) == "Bartholomew..."


def test_with_long_names_the_short_form_is_stored_and_the_whole_name_kept(built):
    w = family(built, father="Bob Featherstoneh", long_names=True)
    assert born(w, names=("Cidney",)) == ["Cidney Featherstoneh"]
    stored = w.stored_name(w.spawned[0])
    assert stored.endswith(b"...") and len(stored) <= 18
    assert stored.decode() in w.tree_names(), "the Family Tree keeps the same short form"


def test_each_given_name_joins_the_used_ones_and_a_foreign_file_is_never_touched(built):
    w = family(built)
    born(w)
    assert w.rules_text() == "VF1 LAST NAMES v1\nused\tHunter\n"
    born(w, names=("Dee",))
    assert w.rules_text().count("used\tHunter") == 1
    w = family(built, rules="something else\n")
    born(w)
    assert w.rules_text() == "something else\n"


def test_the_games_random_numbers_are_drawn_exactly_as_often(built):
    rules = "VF1 LAST NAMES v1\nperson\tAnn Hopkins\t3\t4\tF\tlist\n"
    on = family(built, rules=rules)
    off = family(built, rules=rules, setting=0)
    born(on)
    born(off)
    assert on.random_calls == off.random_calls


# ---------------------------------------------------------------------------------------------- the founder
def test_the_founder_takes_the_familys_name(built):
    w = world(built)
    w.set_family_name("Hopkins")
    slot = w.adoption_candidate(gender=1)
    assert w.name(slot).endswith(" Hopkins"), "the adoption screen shows it with the family's name"
    w.adopt_founder(slot)
    assert w.tree_names()[0] == w.name(slot)
    assert "used\tHopkins" in w.rules_text()


def test_a_founder_typed_as_one_word_still_takes_it_and_two_words_are_kept(built):
    w = world(built)
    w.set_family_name("Hopkins")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)
    assert w.name(0) == "Ann Hopkins" and w.tree_names()[0] == "Ann Hopkins"
    w = world(built)
    w.set_family_name("Hopkins")
    w.set_villager(0, "Mary Jane", 1, years=26)
    w.adopt_founder(0)
    assert w.name(0) == "Mary Jane"


def test_a_new_family_moves_the_earlier_familys_file_aside(built):
    w = world(built)
    w.set_family_name("Hopkins")
    w.write_rules("VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    assert w.rules_text() == "VF1 LAST NAMES v1\nused\tHopkins\n"
    earlier = w.fs.files[w.fs.key(w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat"))]
    assert earlier == b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n", "moved aside, never deleted"


def test_an_earlier_familys_file_that_cannot_be_set_aside_is_logged_and_kept(built):
    """Another program holds the earlier family's Last Names file open (it can be read, not renamed): the new family's
    set-aside fails, vf1last.log names the file, Windows' error and its words, and says it was kept where it is, once
    (the loop over both layouts stops at the failure); no ".earlier-<k>.dat" is made (the new family's fresh file:
    the tests below)."""
    from route_seams import earlier_aside_line, held_open
    w = world(built)
    w.set_family_name("Hopkins")
    w.write_rules("VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    seams = w.route_seams()
    refused = held_open(seams, w.file_path())
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    earlier = w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")
    assert {to for _from, to in refused} == {earlier}, "the set-aside, then tried again quietly before each read"
    assert seams.notes.count(earlier_aside_line(w.file_path(), 32)) == 1
    assert w.fs.read(earlier) is None


# ------------------------------------------------------------------ the earlier family's file could not be set aside
# The owner (2026-12-17, "Start a fresh file"): the new family never keeps using the earlier family's file. It starts a
# fresh one, "<save file>.new-family.dat" in the older layout's Last Names folder (where no wipe reaches it, as the
# ".earlier-<k>.dat" files), read and written instead while the earlier family's file is still there; the earlier
# family's file stays exactly as it was. Each later read tries the set-aside again; once it works the fresh file
# becomes the family's file.
OLD = b"VF1 LAST NAMES v1\nrule\tmother\nperson\tAnn Hopkins\t3\t4\tF\tlist\nused\tOldname\n"


def fresh_path(w):
    return w.file_path().replace(".ldw.dat", ".ldw.new-family.dat")


def fresh_line(fresh, stuck):
    return f"So the new family starts a fresh file, {fresh}: {stuck} is never read or written for the new family.\r\n"


def restarted(built, w, **kw):
    """The game closed and started again: a new process (the DLL's memory fresh) over the very same files."""
    again = world(built, **kw)
    again.fs.files.update(w.fs.files)
    again.fs.dirs |= w.fs.dirs
    return again


def held_new_family(built, error=32, **kw):
    """The earlier family's file (its rule From the mother, Ann's own rule Random from the list, the name Oldname) held
    open by another program; then a new family (Ann Hopkins, the founder of an empty Family Tree) and its husband."""
    from route_seams import held_open
    w = world(built, **kw)
    w.set_family_name("Hopkins")
    w.fs.write(w.file_path(), OLD)
    seams = w.route_seams()
    refused = held_open(seams, w.file_path(), error)
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    return w, seams, refused


@pytest.mark.parametrize("error", [32, 5], ids=["held open", "access denied"])
def test_a_new_family_whose_earlier_file_cannot_be_set_aside_starts_a_fresh_file(built, error):
    from route_seams import earlier_aside_line
    w, seams, refused = held_new_family(built, error)
    assert w.name(0) == "Ann Hopkins"
    assert born(w) == ["Cid Hunter"], "the new family's rule (the default, From the father), never the earlier one's"
    assert w.fs.read(w.file_path()) == OLD, "the earlier family's file, byte for byte"
    assert w.fs.read(fresh_path(w)) == b"VF1 LAST NAMES v1\nused\tHopkins\nused\tHunter\n"
    assert seams.notes[:2] == [earlier_aside_line(w.file_path(), error), fresh_line(fresh_path(w), w.file_path())]
    assert {to for _from, to in refused} == {w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")}
    assert len(refused) > 1, "the set-aside, then tried again (quietly) before each read"
    assert not any(".earlier-" in k for k in w.fs.files)


def test_the_new_family_never_sees_the_earlier_familys_names_or_rules(built):
    """The new family's rule (set in the Last Names window, which writes the fresh file: vf1_last_names.record_path)
    is Random from ever-used names: each draw is one of the new family's names, never the earlier family's."""
    w, _seams, _refused = held_new_family(built)
    w.fs.write(fresh_path(w), w.fs.read(fresh_path(w)) + b"rule\trandom\n")
    for slot, seed in zip(range(5, 9), (1, 2, 3, 4)):   # Spawn Child (VF1Last_Give, as vf1fun.dll asks): a draw each
        w.e.call(w.e.dll_export("VF1Last_Seed"), (seed,))
        w.set_villager(slot, f"Kid{seed}", 0, years=1)
        assert w.give(slot, HOW_BORN, 1, 0) == 1
        last = w.name(slot).split()[-1]
        assert last in ("Hopkins", "Hunter"), last
    assert w.fs.read(w.file_path()) == OLD


def test_after_a_restart_the_new_familys_fresh_file_is_still_the_one_read(built):
    from route_seams import held_open
    first, _seams, _refused = held_new_family(built)
    born(first)
    w = restarted(built, first)
    seams = w.route_seams()
    held_open(seams, w.file_path())                     # still held by the other program
    w.set_family_name("Hopkins")
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w, names=("Dot",)) == ["Dot Hunter"]
    assert w.fs.read(w.file_path()) == OLD, "the earlier family's file, byte for byte"
    assert w.fs.read(fresh_path(w)) == b"VF1 LAST NAMES v1\nused\tHopkins\nused\tHunter\n"
    from route_seams import earlier_aside_line
    assert seams.notes == [earlier_aside_line(w.file_path(), 32)], "said once in the new session, then quietly"


def test_once_the_earlier_file_can_move_the_fresh_file_becomes_the_familys(built):
    first, _seams, _refused = held_new_family(built)
    w = restarted(built, first)                         # the other program let go of it
    seams = w.route_seams()
    w.set_family_name("Hopkins")
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Hunter"]
    earlier = w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")
    assert w.fs.read(earlier) == OLD, "set aside at last, never changed"
    assert w.rules_text() == "VF1 LAST NAMES v1\nused\tHopkins\nused\tHunter\n" and w.fs.read(fresh_path(w)) is None
    assert seams.notes == [f"The earlier family's file {w.file_path()} was set aside as {earlier} at last.\r\n",
                           f"The new family's file {fresh_path(w)} is now {w.file_path()}.\r\n"]


def test_a_new_family_while_a_fresh_file_is_used_sets_that_one_aside_too(built):
    """The family that used the fresh file is an earlier family too: its file is set aside (".earlier-<k>.dat"), and
    the next family starts a fresh file of its own while the first file is still held. The number climbs only while
    the note cannot be changed (Codex on #335): here no note can be written, nor is any there, so it is number 1
    again."""
    w, seams, _refused = held_new_family(built)
    used = w.fs.read(fresh_path(w))
    w.e.w32(L.FAMILY_TREE, 0)                           # Start Over: the Family Tree is empty again
    w.set_family_name("Ortiz")
    w.set_villager(3, "Eve", 1, years=26)
    w.adopt_founder(3)
    earlier = w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")
    assert w.fs.read(earlier) == used
    assert w.fs.read(fresh_path(w)) == b"VF1 LAST NAMES v1\nused\tOrtiz\n"
    assert w.fs.read(numbered_fresh(w, 2)) is None
    assert w.fs.read(w.file_path()) == OLD
    assert (f"A new family began while the family before it still used its fresh file {fresh_path(w)}; that file "
            f"was set aside as {earlier}.\r\n") in seams.notes


def numbered_fresh(w, k):
    return w.file_path().replace(".ldw.dat", f".ldw.new-family-{k}.dat")


def second_family_with_both_held(built):
    """held_new_family, then another program holds the fresh file open too, and the player starts over again: Eve
    Ortiz founds a new family (an empty Family Tree)."""
    from route_seams import held_open
    w, seams, _refused = held_new_family(built)
    first = w.fs.read(fresh_path(w))
    held_open(seams, fresh_path(w))
    w.e.w32(L.FAMILY_TREE, 0)                           # Start Over: the Family Tree is empty again
    w.set_family_name("Ortiz")
    w.set_villager(0, "Eve", 1, years=26)
    w.adopt_founder(0)
    return w, seams, first


def test_a_new_family_never_takes_a_held_fresh_file_of_the_family_before(built):
    """The review of #331 (1a): the earlier family's file and the family before's fresh file both held open. The
    newest family starts the next numbered fresh file, never the family before's: it is born under its own rule (the
    default, From the father), never the family before's names, and both held files stay byte for byte."""
    w, seams, first = second_family_with_both_held(built)
    second = numbered_fresh(w, 2)
    assert w.fs.read(second) == b"VF1 LAST NAMES v1\nused\tOrtiz\n"
    assert w.fs.read(fresh_path(w)) == first and w.fs.read(w.file_path()) == OLD
    assert fresh_line(second, w.file_path()) in seams.notes
    w.fs.write(fresh_path(w), first + b"rule\tmother\n")    # were the family before's file read, its rule would show
    first = w.fs.read(fresh_path(w))
    w.set_villager(1, "Gus Lane", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Lane"]
    assert w.fs.read(second) == b"VF1 LAST NAMES v1\nused\tOrtiz\nused\tLane\n"
    assert w.fs.read(fresh_path(w)) == first and w.fs.read(w.file_path()) == OLD


def test_after_a_restart_the_newest_fresh_file_is_the_one_read(built):
    from route_seams import held_open
    first_world, _seams, first = second_family_with_both_held(built)
    w = restarted(built, first_world)
    seams = w.route_seams()
    held_open(seams, w.file_path())
    held_open(seams, fresh_path(w))
    w.set_family_name("Ortiz")
    w.start_family(0, "Eve Ortiz", 1, 26)
    w.set_villager(1, "Gus Lane", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Lane"]
    assert w.fs.read(numbered_fresh(w, 2)) == b"VF1 LAST NAMES v1\nused\tOrtiz\nused\tLane\n"
    assert w.fs.read(fresh_path(w)) == first and w.fs.read(w.file_path()) == OLD


def test_a_family_before_whose_fresh_file_can_move_now_is_never_the_new_familys(built):
    """The review of #331 (1b): the earlier family's file can move now, the family before's fresh file cannot. The
    new family's own file is a fresh one too (the family before's fresh file would be read instead of the family's
    file otherwise), and the family before's fresh file never takes the family file's place."""
    from route_seams import held_open
    w, seams, _refused = held_new_family(built)
    first = w.fs.read(fresh_path(w))
    w2 = restarted(built, w)                            # the other program let go of the earlier family's file...
    seams = w2.route_seams()
    held_open(seams, fresh_path(w2))                    # ...and holds the family before's fresh file now
    w2.set_family_name("Ortiz")
    w2.set_villager(0, "Eve", 1, years=26)
    w2.adopt_founder(0)
    assert w2.fs.read(w2.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")) == OLD
    assert w2.fs.read(fresh_path(w2)) == first, "never moved into the family file's place, never written"
    assert w2.fs.read(numbered_fresh(w2, 2)) == b"VF1 LAST NAMES v1\nused\tOrtiz\n"
    w2.set_villager(1, "Gus Lane", 0, years=27, head=7, body=8)
    assert w2.marry(0, 1) == 1
    assert born(w2) == ["Cid Lane"]
    assert w2.fs.read(fresh_path(w2)) == first and w2.rules_text() is None


MARKS = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1last.new-family.txt"


def unmakeable_new_family(built):
    """The review of #331 (2): the earlier family's file cannot be set aside, and its folder denies every new file (the
    fresh file and its temporary file cannot be made either)."""
    from route_seams import held_open
    w = world(built)
    w.set_family_name("Hopkins")
    w.fs.write(w.file_path(), OLD)
    seams = w.route_seams()
    held_open(seams, w.file_path(), 5)
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])               # the folder vf1last.dll is in
    folder = w.fs.key(w.file_path().rsplit("\\", 1)[0])
    previous = w.e.imports["CreateFileA"]

    def create(e):
        path = w.fs.key(e.cstr(e.arg(0)))
        if path.startswith(folder + "\\") and path != w.fs.key(w.file_path()) and e.arg(4) != 3:
            seams.set_error(5)
            return 0xFFFFFFFF, 28
        return previous(e)
    w.e.imports["CreateFileA"] = create
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    return w, seams


def test_a_fresh_file_that_cannot_be_made_is_noted_so_a_restart_never_reads_the_earlier_file(built):
    w, seams = unmakeable_new_family(built)
    assert w.fs.read(fresh_path(w)) is None and w.fs.read(w.file_path()) == OLD
    assert w.fs.read(MARKS) == (fresh_path(w) + "\r\n").encode()
    assert any(n.startswith(f"The new family's fresh file {fresh_path(w)} could not be made (Windows error 5") and
               "also after a restart (noted in vf1last.new-family.txt beside vf1last.dll)" in n for n in seams.notes)
    again = restarted(built, w)                         # the folder lets new files be made again; the file still held
    from route_seams import held_open
    held_open(again.route_seams(), again.file_path(), 5)
    again.set_family_name("Hopkins")
    again.start_family(0, "Ann Hopkins", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    assert born(again) == ["Cid Hunter"], "the new family's rule, never the earlier family's (From the mother)"
    assert again.fs.read(again.file_path()) == OLD
    assert again.fs.read(fresh_path(again)) == b"VF1 LAST NAMES v1\nused\tHunter\n"


def test_once_the_noted_family_takes_its_file_the_note_is_cleared(built):
    w, _seams = unmakeable_new_family(built)
    again = restarted(built, w)                         # the other program let go: the earlier file moves at last
    seams = again.route_seams()
    again.set_family_name("Hopkins")
    again.start_family(0, "Ann Hopkins", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    assert born(again) == ["Cid Hunter"]
    earlier = again.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")
    assert again.fs.read(earlier) == OLD
    assert again.fs.read(MARKS) == b""
    assert again.rules_text() == "VF1 LAST NAMES v1\nused\tHunter\n", "the new family's own file, from nothing"
    assert seams.notes == [f"The earlier family's file {again.file_path()} was set aside as {earlier} at last.\r\n"]


def test_a_note_that_cannot_be_taken_out_keeps_the_fresh_file(built):
    """The earlier family's file moves at last, but the note beside the DLL cannot be changed: the family keeps its
    fresh file (made now), so no later session takes the family's own file for an earlier family's."""
    w, _seams = unmakeable_new_family(built)
    again = restarted(built, w)
    seams = again.route_seams()
    previous = again.e.imports["CreateFileW"]

    def create(e):                                      # the note is read-only: it reads, it is never written
        if again.fs.key(e.wstr(e.arg(0))) == again.fs.key(MARKS) and e.arg(4) != 3:
            seams.set_error(5)
            return 0xFFFFFFFF, 28
        return previous(e)
    again.e.imports["CreateFileW"] = create
    refuse_moves_onto(again, seams, MARKS, 5)           # nor is anything moved over a read-only file
    again.set_family_name("Hopkins")
    again.start_family(0, "Ann Hopkins", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    assert born(again) == ["Cid Hunter"]
    assert again.fs.read(fresh_path(again)) == b"VF1 LAST NAMES v1\nused\tHunter\n" and again.rules_text() is None
    assert any(n.startswith("The note that the new family's file is ") for n in seams.notes)
    third = restarted(built, again)                     # the note can be changed again: the fresh file takes its place
    third.route_seams()
    third.set_family_name("Hopkins")
    third.start_family(0, "Ann Hopkins", 1, 26)
    third.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert third.marry(0, 1) == 1
    assert born(third, names=("Dot",)) == ["Dot Hunter"]
    assert third.rules_text() == "VF1 LAST NAMES v1\nused\tHunter\n" and third.fs.read(MARKS) == b""
    assert third.fs.read(third.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")) == OLD
    assert third.fs.read(third.file_path().replace(".ldw.dat", ".ldw.earlier-2.dat")) is None


# ------------------------------------------------------------------------- the note is replaced whole, never in place
# The review of #331 (an FP review; Codex, comment 4981133438): the note was rewritten in place (emptied, then
# written), so a crash or a full disk between the two left it empty, and a restart read the earlier family's file
# again. It is written to "vf1last.new-family.txt.tmp" beside it, flushed, then moved over it: the old note stays
# whole until the new one is.
MARKS_TEMP = MARKS + ".tmp"


def refuse_moves_onto(w, seams, path, error):
    """From now on nothing is moved over `path` (MoveFileExA/W): Windows' `error`, nothing changes."""
    for name, text in (("MoveFileExA", "cstr"), ("MoveFileExW", "wstr")):
        previous = w.e.imports[name]

        def move(e, previous=previous, text=text):
            if w.fs.key(getattr(e, text)(e.arg(1))) == w.fs.key(path):
                seams.set_error(error)
                return 0, 12
            return previous(e)
        w.e.imports[name] = move


def deny_new_files(w, seams, folder):
    """From now on `folder` denies every new file (CreateFileA but to open one that is there): access denied."""
    folder = w.fs.key(folder)
    previous = w.e.imports["CreateFileA"]

    def create(e):
        path = w.fs.key(e.cstr(e.arg(0)))
        if path.startswith(folder + "\\") and path != w.fs.key(w.file_path()) and e.arg(4) != 3:
            seams.set_error(5)
            return 0xFFFFFFFF, 28
        return previous(e)
    w.e.imports["CreateFileA"] = create


def break_note_writes(w, seams, keys, kept, error=21):
    """From now on a write to the note's own file, or its temporary file (`keys`), stops after `kept` bytes with
    `error` (ERROR_NOT_READY: its drive gone midway): what that, a full disk or a crash midway leaves."""
    keys = {w.fs.key(k) for k in keys}
    previous = w.e.imports["WriteFile"]

    def write(e):
        st = w.fs.handles.get(e.arg(0))
        if st is not None and st["key"] in keys:
            part = e.read(e.arg(1), min(e.arg(2), kept))
            st["data"] += part
            st["write"] = True
            if e.arg(3):
                e.w32(e.arg(3), len(part))
            seams.set_error(error)
            return 0, 20
        return previous(e)
    w.e.imports["WriteFile"] = write


@pytest.mark.parametrize("how", ["write stops partway", "temporary file cannot be renamed"])
def test_a_note_that_cannot_be_replaced_is_kept_whole_and_a_restart_still_reads_the_fresh_file(built, how):
    """The fresh file could not be made, so only the note keeps it (unmakeable_new_family). The next session rewrites
    the note while the fresh file still cannot be made, and that rewrite fails: a write that stops partway (a full disk,
    a crash), or a note nothing can be moved over (and whose own file takes no write). The note is left exactly as it
    was, no temporary file is left beside it, and a restart still reads the new family's fresh file."""
    from route_seams import held_open
    first, _seams = unmakeable_new_family(built)
    noted = first.fs.read(MARKS)
    assert noted == (fresh_path(first) + "\r\n").encode()
    w = restarted(built, first)                         # the earlier file still held, the folder still denies new files
    seams = w.route_seams()
    held_open(seams, w.file_path(), 5)
    deny_new_files(w, seams, w.file_path().rsplit("\\", 1)[0])
    if how == "write stops partway":
        break_note_writes(w, seams, (MARKS, MARKS_TEMP), kept=10)
    else:
        break_note_writes(w, seams, (MARKS,), kept=0)
        refuse_moves_onto(w, seams, MARKS, 5)
    w.set_family_name("Hopkins")
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Hunter"], "the new family's rule (the fresh file, this session's), never the earlier one's"
    assert w.fs.read(MARKS) == noted, "the note exactly as it was"
    assert w.fs.read(MARKS_TEMP) is None, "its temporary file removed"
    assert w.fs.read(w.file_path()) == OLD and w.fs.read(fresh_path(w)) is None
    assert any(n.startswith(f"The new family's fresh file {fresh_path(w)} could not be made (Windows error 5") and
               "also after a restart (noted in vf1last.new-family.txt beside vf1last.dll)" in n for n in seams.notes), \
        "the note still keeps it: said so, never that a restart would read the earlier file"
    again = restarted(built, w)                         # the folder lets new files be made again; the file still held
    held_open(again.route_seams(), again.file_path(), 5)
    again.set_family_name("Hopkins")
    again.start_family(0, "Ann Hopkins", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    assert born(again, names=("Dot",)) == ["Dot Hunter"], "the new family's rule, never the earlier family's"
    assert again.fs.read(again.file_path()) == OLD
    assert again.fs.read(fresh_path(again)) == b"VF1 LAST NAMES v1\nused\tHunter\n"


def test_the_note_is_written_through_its_temporary_file(built):
    """Every write of the note goes to "vf1last.new-family.txt.tmp", flushed, then moved over the note (replacing it,
    written through): the note itself is never opened for writing."""
    w = world(built)
    opened = []
    previous = w.e.imports["CreateFileW"]

    def create(e):
        opened.append((w.fs.key(e.wstr(e.arg(0))), e.arg(4)))
        return previous(e)
    w.e.imports["CreateFileW"] = create
    moves = []
    previous_move = w.e.imports["MoveFileExW"]

    def move(e):
        moves.append((w.fs.key(e.wstr(e.arg(0))), w.fs.key(e.wstr(e.arg(1))), e.arg(2)))
        return previous_move(e)
    w.e.imports["MoveFileExW"] = move
    from route_seams import held_open
    w.set_family_name("Hopkins")
    w.fs.write(w.file_path(), OLD)
    seams = w.route_seams()
    held_open(seams, w.file_path(), 5)
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])
    deny_new_files(w, seams, w.file_path().rsplit("\\", 1)[0])
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)
    assert w.fs.read(MARKS) == (fresh_path(w) + "\r\n").encode() and w.fs.read(MARKS_TEMP) is None
    assert (w.fs.key(MARKS), 2) not in opened, "the note itself never emptied (CREATE_ALWAYS)"
    assert (w.fs.key(MARKS_TEMP), 1) in opened, "CREATE_NEW: never over a file or a link there"
    assert not [o for o in opened if o[0] == w.fs.key(MARKS_TEMP) and o[1] != 1]
    assert (w.fs.key(MARKS_TEMP), w.fs.key(MARKS), 1 | 8) in moves   # MOVEFILE_REPLACE_EXISTING | WRITE_THROUGH


@pytest.mark.parametrize("error", [5, 32], ids=["access denied", "held open"])
def test_a_temporary_file_that_cannot_be_removed_is_never_written_through(built, error):
    """Codex on #334 (comment 4983505837): a "vf1last.new-family.txt.tmp" already there (a link whose target could
    be written) that cannot be removed: the note is not written at all. The temporary file (or what it points at)
    stays byte for byte, the note stays as it was (here: never made), and it is said plainly."""
    from route_seams import held_open
    w = world(built)
    w.set_family_name("Hopkins")
    w.fs.write(w.file_path(), OLD)
    seams = w.route_seams()
    held_open(seams, w.file_path(), 5)
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])
    w.fs.write(MARKS_TEMP, b"SOMEONE ELSE'S FILE")
    deny_new_files(w, seams, w.file_path().rsplit("\\", 1)[0])
    previous = w.e.imports["DeleteFileW"]

    def delete(e):
        if w.fs.key(e.wstr(e.arg(0))) == w.fs.key(MARKS_TEMP):
            seams.set_error(error)
            return 0, 4
        return previous(e)
    w.e.imports["DeleteFileW"] = delete
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)
    assert w.fs.read(MARKS_TEMP) == b"SOMEONE ELSE'S FILE"
    assert w.fs.read(MARKS) is None and w.fs.read(w.file_path()) == OLD
    assert any("nothing else could be written to keep that after a restart (vf1last.new-family.txt beside "
               f"vf1last.dll: Windows error {error}" in n for n in seams.notes), seams.notes


def refuse_note_reads(w, seams, error):
    """Opening the note beside the DLL fails with Windows' `error` (32: another program holds it; 5: access denied)
    while the returned set holds "on"; `discard("on")` lets it be read again."""
    state = {"on"}
    previous = w.e.imports["CreateFileW"]

    def create(e):
        if "on" in state and w.fs.key(e.wstr(e.arg(0))) == w.fs.key(MARKS):
            seams.set_error(error)
            return 0xFFFFFFFF, 28
        return previous(e)
    w.e.imports["CreateFileW"] = create
    return state


def unreadable_note_line(error):
    from route_seams import ASIDE_WORDS
    return (f"vf1last.new-family.txt beside vf1last.dll could not be read (Windows error {error}: {ASIDE_WORDS[error]}), "
            "so no family's Last Names or Number Names file is read or written until it can be: an earlier family's "
            "file is never taken for a new family's.\r\n")


@pytest.mark.parametrize("error", [32, 5], ids=["held open", "access denied"])
def test_a_note_that_cannot_be_read_never_lets_the_earlier_familys_file_be_read(built, error):
    """Codex on #331 (comment 4983060220): the fresh file was noted only (it could not be made); after a restart the
    note cannot be read (another program holds it, or access is denied). A note that is not there is no note, but one
    that cannot be read is never taken for an empty one: no family file is read or written (the new family's own rule,
    the default, From the father; never the earlier family's From the mother), said once in vf1last.log, and the
    earlier family's file stays byte for byte. Once the note can be read again (the same session) it is: the earlier
    family's file is set aside and the new family's file starts from nothing."""
    first, _seams = unmakeable_new_family(built)
    other = b"C:\\Other Saves\\Virtual Families3.ldw.new-family-2.dat\r\n"   # another slot's line: never dropped
    first.fs.write(MARKS, first.fs.read(MARKS) + other)
    noted = first.fs.read(MARKS)
    w = restarted(built, first)                         # the other program let go of the earlier family's file
    seams = w.route_seams()
    locked = refuse_note_reads(w, seams, error)         # held open from the start of the session
    w.set_family_name("Hopkins")
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Hunter"], "never the earlier family's rule (From the mother)"
    assert w.fs.read(w.file_path()) == OLD, "the earlier family's file, never read for the new family nor written"
    assert w.fs.read(MARKS) == noted, "never rewritten from a note it could not read"
    assert w.fs.read(MARKS_TEMP) is None
    assert seams.notes.count(unreadable_note_line(error)) == 1, seams.notes
    locked.discard("on")                                # the note can be read again: a later call reads it
    assert born(w, names=("Dot",)) == ["Dot Hunter"]
    earlier = w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")
    assert w.fs.read(earlier) == OLD
    assert w.rules_text() == "VF1 LAST NAMES v1\nused\tHunter\n", "the new family's own file, from nothing"
    assert w.fs.read(MARKS) == other, "this family's line taken out; the other slot's kept"


def test_a_new_family_while_the_note_cannot_be_read_never_rewrites_it(built):
    """The independent review of #331 (issuecomment-7853630993): the note held open from the start of the session,
    and a new family starts (its earlier family's file held too, so it starts a fresh file, which would be noted). The
    note is never rewritten from the empty copy of a note it could not read: every other slot's line survives."""
    from route_seams import held_open
    first, _seams = unmakeable_new_family(built)
    other = b"C:\\Other Saves\\Virtual Families3.ldw.new-family-2.dat\r\n"
    first.fs.write(MARKS, first.fs.read(MARKS) + other)
    noted = first.fs.read(MARKS)
    w = restarted(built, first)
    seams = w.route_seams()
    held_open(seams, w.file_path(), 5)
    refuse_note_reads(w, seams, 32)
    w.set_family_name("Ortiz")
    w.set_villager(0, "Eve", 1, years=26)
    w.adopt_founder(0)                                  # an empty Family Tree: a new family
    assert w.fs.read(MARKS) == noted and w.fs.read(MARKS_TEMP) is None
    assert w.fs.read(w.file_path()) == OLD
    assert seams.notes.count(unreadable_note_line(32)) == 1, seams.notes


FAMILY_BEFORE = b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n"


def new_family_under_a_locked_note(built):
    """The independent review of #334 (issuecomment-7872613248): the family before used its fresh file number 2, noted
    beside the DLL. The note is held open from the start of the session when a new family begins: the family before's
    fresh file is set aside, but its note line cannot be taken out. Then the game closes before the note is read."""
    w = world(built)
    w.set_family_name("Hopkins")
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])
    stale = numbered_fresh(w, 2)
    w.fs.write(stale, FAMILY_BEFORE)
    w.fs.write(MARKS, (stale + "\r\n").encode())
    seams = w.route_seams()
    refuse_note_reads(w, seams, 32)
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # an empty Family Tree: a new family
    return w, seams


def test_a_new_family_while_the_note_cannot_be_read_takes_a_number_above_its_lines(built):
    """The new family's fresh file is numbered above every one a family before used (the noted one there, 2): never 1,
    which the stale note line (2) would outrank after a restart. It is the highest number looked for, 64 (the
    independent review of #335, issuecomment-7873493170): no line of the note can name one above it."""
    w, _seams = new_family_under_a_locked_note(built)
    assert w.fs.read(w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")) == FAMILY_BEFORE
    assert w.fs.read(numbered_fresh(w, 64)) == b"VF1 LAST NAMES v1\nused\tHopkins\n"
    assert w.fs.read(fresh_path(w)) is None and w.fs.read(numbered_fresh(w, 2)) is None
    assert w.fs.read(numbered_fresh(w, 3)) is None
    assert w.fs.read(MARKS) == (numbered_fresh(w, 2) + "\r\n").encode(), "never rewritten from a note it could not read"


def test_after_a_restart_the_new_familys_fresh_file_outranks_a_stale_note_line(built):
    """The game closed before the note could be read: after a restart the note (still naming the family before's
    number 2) is read, and the new family keeps its own fresh file, its rule and its used names. It takes the family
    file's place; it is never set aside as an earlier family's."""
    first, _seams = new_family_under_a_locked_note(built)
    own = [p for p in (fresh_path(first), numbered_fresh(first, 3), numbered_fresh(first, 64))
           if first.fs.read(p) is not None]
    assert len(own) == 1, own                           # the new family's fresh file (whatever its number)
    first.fs.write(own[0], first.fs.read(own[0]) + b"rule\tmother\n")   # the new family's rule, set in the window
    w = restarted(built, first)
    seams = w.route_seams()
    w.set_family_name("Hopkins")
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Hopkins"], "the new family's own rule (From the mother), kept"
    assert w.rules_text() == "VF1 LAST NAMES v1\nused\tHopkins\nrule\tmother\n"
    assert w.fs.read(w.file_path().replace(".ldw.dat", ".ldw.earlier-2.dat")) is None, "never set aside"
    assert w.fs.read(w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")) == FAMILY_BEFORE
    assert w.fs.read(MARKS) == b""
    assert f"The new family's file {own[0]} is now {w.file_path()}.\r\n" in seams.notes


def test_a_note_unreadable_all_session_never_lets_an_earlier_line_outrank_the_new_familys_file(built):
    """The independent review of #335 (issuecomment-7873493170): an earlier family's fresh file number 3 was never made,
    so it is only a line in the note. The note cannot be read for the whole session: from its start, through the new
    family's start, until the game closes. Nothing a family before used is there, so the new family would have taken
    number 1, and after a restart the noted 3 outranked it: its own file set aside as an earlier family's, its rule and
    used names lost. It takes 64, the highest number looked for, which no line of the note can be above."""
    w = world(built)
    w.set_family_name("Hopkins")
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])
    stale = numbered_fresh(w, 3)                        # noted only: never made
    w.fs.write(MARKS, (stale + "\r\n").encode())
    seams = w.route_seams()
    refuse_note_reads(w, seams, 32)                     # from the session's start until the game closes
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # an empty Family Tree: a new family
    own = numbered_fresh(w, 64)
    assert w.fs.read(own) == b"VF1 LAST NAMES v1\nused\tHopkins\n"
    assert w.fs.read(fresh_path(w)) is None and w.fs.read(stale) is None
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Hunter"]
    assert w.fs.read(MARKS) == (stale + "\r\n").encode(), "never rewritten from a note it could not read"
    assert w.fs.read(own) == b"VF1 LAST NAMES v1\nused\tHopkins\nused\tHunter\n"
    w.fs.write(own, w.fs.read(own) + b"rule\tmother\n")  # the new family's rule, set in the window
    again = restarted(built, w)                         # the game closed; the note can be read now
    seams = again.route_seams()
    again.set_family_name("Hopkins")
    again.start_family(0, "Ann Hopkins", 1, 26)
    again.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert again.marry(0, 1) == 1
    assert born(again, names=("Dot",)) == ["Dot Hopkins"], "the new family's own rule (From the mother), kept"
    assert again.rules_text() == "VF1 LAST NAMES v1\nused\tHopkins\nused\tHunter\nrule\tmother\n"
    assert again.fs.read(again.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")) is None, "never set aside"
    assert again.fs.read(MARKS) == b""
    assert f"The new family's file {own} is now {again.file_path()}.\r\n" in seams.notes


def refused_line(top):
    return (f"The new family's fresh file would need a number above 64, the most looked for ({top} is still there or "
            "noted), so it starts none: until the game is closed none of its family's files of this kind is read or "
            f"written, and after a restart {top} could be read for it.\r\n")


def test_a_new_family_never_takes_a_number_above_64(built):
    """The independent review of #335 (issuecomment-7873493170): the note cannot be read and fresh file number 64 is
    there already (a family before's, held open: it cannot be set aside), so the new family cannot take 64. Number 65
    is never looked for (a restart would never find it), so none is started, said plainly; the family before's file is
    never read or written for the new family, also once the note can be read again."""
    from route_seams import held_open
    w = world(built)
    w.set_family_name("Hopkins")
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])
    top = numbered_fresh(w, 64)
    w.fs.write(top, FAMILY_BEFORE)
    w.fs.write(MARKS, (top + "\r\n").encode())
    seams = w.route_seams()
    held_open(seams, top, 32)
    locked = refuse_note_reads(w, seams, 32)
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # an empty Family Tree: a new family
    assert w.fs.read(numbered_fresh(w, 65)) is None, "never a number nothing looks for"
    assert not any(".new-family-65" in k for k in w.fs.files)
    assert w.fs.read(top) == FAMILY_BEFORE and w.fs.read(MARKS) == (top + "\r\n").encode()
    assert refused_line(top) in seams.notes, seams.notes
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Hunter"], "never the family before's rule (From the mother)"
    locked.discard("on")                                # the note can be read again: still never the family before's
    assert born(w, names=("Dot",)) == ["Dot Hunter"]
    assert w.fs.read(top) == FAMILY_BEFORE
    assert w.fs.read(MARKS) == (top + "\r\n").encode()


def test_fresh_numbers_never_climb_while_the_note_can_be_changed(built):
    """Codex on #335: while the earlier family's file stays held, family after family starts over. Each family before's
    fresh file is set aside and the note can be changed, so each new family takes number 1 again: the number never
    climbs past what the DLL and the patcher look for."""
    from route_seams import held_open
    w = world(built)
    w.set_family_name("Hopkins")
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])
    w.fs.write(w.file_path(), OLD)
    seams = w.route_seams()
    held_open(seams, w.file_path(), 5)
    for name in ("Ortiz", "Lane", "Quinn", "Reyes"):
        w.e.w32(L.FAMILY_TREE, 0)                       # Start Over: the Family Tree is empty again
        w.set_family_name(name)
        w.set_villager(0, "Eve", 1, years=26)
        w.adopt_founder(0)
        assert w.fs.read(fresh_path(w)) == f"VF1 LAST NAMES v1\nused\t{name}\n".encode()
        assert w.fs.read(MARKS) == (fresh_path(w) + "\r\n").encode()
    assert not any(".new-family-" in k for k in w.fs.files)
    assert w.fs.read(w.file_path()) == OLD


def test_a_fresh_file_in_use_is_noted_at_the_first_good_read(built):
    """The note could not be read when the new family began while its earlier family's file was held: once the note
    can be read (the same session), the new family's fresh file is noted, the stale line taken out."""
    from route_seams import held_open
    w = world(built)
    w.set_family_name("Hopkins")
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])
    w.fs.write(w.file_path(), OLD)
    stale = numbered_fresh(w, 2)
    w.fs.write(MARKS, (stale + "\r\n").encode())       # a family before's line: its fresh file was never made
    seams = w.route_seams()
    held_open(seams, w.file_path(), 5)
    locked = refuse_note_reads(w, seams, 32)
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)
    assert w.fs.read(MARKS) == (stale + "\r\n").encode()
    locked.discard("on")
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    assert born(w) == ["Cid Hunter"]
    own = numbered_fresh(w, 64)                         # the note could not be read when it began: number 64
    assert w.fs.read(MARKS) == (own + "\r\n").encode()
    assert w.fs.read(own) == b"VF1 LAST NAMES v1\nused\tHopkins\nused\tHunter\n"
    assert w.fs.read(fresh_path(w)) is None
    assert w.fs.read(w.file_path()) == OLD


def test_a_note_held_for_long_never_makes_each_lookup_wait(built):
    """The independent review of #334 (nit): while the note is held open, a lookup waited about 80 ms (four tries
    20 ms apart) on the game's thread, every lookup, so births hitched. After one failed series of tries, every lookup
    for the next 10 seconds tries once without waiting; then a whole series again. A note let go is read at once."""
    first, _seams = unmakeable_new_family(built)
    w = restarted(built, first)
    seams = w.route_seams()
    locked = refuse_note_reads(w, seams, 32)
    sleeps, clock = [], {"now": 5000}
    w.e.imports["Sleep"] = lambda e: (sleeps.append(e.arg(0)), 0)[1:] + (4,)
    w.e.imports["GetTickCount"] = lambda e: (clock["now"], 0)
    w.set_family_name("Hopkins")
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    for name in ("Cid", "Dot", "Eve"):
        clock["now"] += 1000
        born(w, names=(name,))
    assert sleeps == [20] * 4, "one series, then one quick try a lookup"
    clock["now"] += 10000
    born(w, names=("Fay",))
    assert sleeps == [20] * 8, "a whole series again once the rest is over"
    locked.discard("on")
    born(w, names=("Gus",))
    assert sleeps == [20] * 8, "read at the first try"
    assert w.rules_text() == "VF1 LAST NAMES v1\nused\tHunter\n"
    assert seams.notes.count(unreadable_note_line(32)) == 1, seams.notes


def test_a_missing_note_is_no_note(built):
    """No note beside the DLL (never written, or removed): nothing is noted, nothing is said, and the family's own
    file is read as always."""
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tmother\n")
    seams = w.route_seams()
    assert w.fs.read(MARKS) is None
    assert born(w) == ["Cid Hopkins"]
    assert not any("vf1last.new-family.txt" in n for n in seams.notes)


def test_nothing_that_can_be_written_is_said_plainly(built):
    """Neither the fresh file nor the note beside the DLL can be made: vf1last.log says plainly that after a restart
    the earlier family's file would be read again."""
    from route_seams import held_open
    w = world(built)
    w.fs.locked.add(w.fs.key(MARKS))
    w.set_family_name("Hopkins")
    w.fs.write(w.file_path(), OLD)
    seams = w.route_seams()
    held_open(seams, w.file_path(), 5)
    w.fs.mkdirs(MARKS.rsplit("\\", 1)[0])               # the folder vf1last.dll is in
    folder = w.fs.key(w.file_path().rsplit("\\", 1)[0])
    previous = w.e.imports["CreateFileA"]

    def create(e):
        path = w.fs.key(e.cstr(e.arg(0)))
        if path.startswith(folder + "\\") and path != w.fs.key(w.file_path()) and e.arg(4) != 3:
            seams.set_error(5)
            return 0xFFFFFFFF, 28
        return previous(e)
    w.e.imports["CreateFileA"] = create
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)
    assert any("nothing else could be written to keep that after a restart" in n and
               "after a restart it would be read again." in n for n in seams.notes)
    assert w.fs.read(w.file_path()) == OLD


def test_a_quiet_retry_that_sets_aside_one_of_two_copies_is_said(built):
    """The review of #331 (minor): both layouts hold the earlier family's file; on a quiet retry the first moves, the
    second cannot. The one that moved is said."""
    from route_seams import held_open
    w = world(built)
    w.set_family_name("Hopkins")
    own = own_file(w)
    w.fs.write(own, OLD)
    w.fs.write(w.file_path(), b"VF1 LAST NAMES v1\nrule\tfather\nused\tOlder\n")
    seams = w.route_seams()
    held_open(seams, own)                               # both held at the new family: neither moves
    held_open(seams, w.file_path())
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)
    w2 = restarted(built, w)
    seams2 = w2.route_seams()
    held_open(seams2, own)                              # now the older one moves, the own one is still held
    w2.set_family_name("Hopkins")
    w2.start_family(0, "Ann Hopkins", 1, 26)
    w2.set_villager(1, "Bob Hunter", 0, years=27, head=7, body=8)
    assert w2.marry(0, 1) == 1
    born(w2)
    earlier = w2.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat")
    assert w2.fs.read(earlier) == b"VF1 LAST NAMES v1\nrule\tfather\nused\tOlder\n" and w2.fs.read(own) == OLD
    assert f"The earlier family's file {w2.file_path()} was set aside as {earlier} at last.\r\n" in seams2.notes


# ---------------------------------------------------------------------------------------------- one folder per save
def own_file(w):
    """The Last Names file in its save's own folder (native/common/save_route.h), that folder made as a move makes it."""
    return w.own_folder("Last Names", w.slot) + f"\\Virtual Families{w.slot}.ldw.dat"


def test_after_the_move_the_file_is_read_and_written_in_the_saves_own_folder(built):
    w = family(built)
    own = own_file(w)
    w.fs.write(own, b"VF1 LAST NAMES v1\nrule\tmother\n")
    assert born(w) == ["Cid Hopkins"]                    # the moved file's rule: from the mother
    assert w.fs.read(own) == b"VF1 LAST NAMES v1\nrule\tmother\nused\tHopkins\n"
    assert w.rules_text() is None and not any("patcher data" in d for d in w.fs.dirs)


def test_a_new_family_sets_a_moved_file_aside_in_the_older_layout(built):
    """An earlier family's file never moves (docs/per-save-folders.md section 3): it goes to the older layout's
    folder, out of the save's own folder that a wipe empties; the new family's file starts in the save's own."""
    w = world(built)
    w.set_family_name("Hopkins")
    own = own_file(w)
    w.fs.write(own, b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    earlier = w.fs.read(w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat"))
    assert earlier == b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n", "moved aside, never deleted"
    assert w.fs.read(own) == b"VF1 LAST NAMES v1\nused\tHopkins\n" and w.rules_text() is None


def test_a_new_family_sets_aside_the_file_in_both_layouts(built):
    """Both layouts hold a Last Names file (section 5 rule 5): a new family sets each aside, so no read after it routes
    to the one left and carries the earlier family's rules and used names into the new family."""
    w = world(built)
    w.set_family_name("Hopkins")
    own = own_file(w)
    w.fs.write(w.file_path(), b"VF1 LAST NAMES v1\nrule\tfather\nused\tOlder\n")
    w.fs.write(own, b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    earlier = {w.fs.read(w.file_path().replace(".ldw.dat", f".ldw.earlier-{k}.dat")) for k in (1, 2)}
    assert earlier == {b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n",
                       b"VF1 LAST NAMES v1\nrule\tfather\nused\tOlder\n"}, "both moved aside, never deleted"
    assert w.fs.read(own) == b"VF1 LAST NAMES v1\nused\tHopkins\n" and w.rules_text() is None


def test_a_link_at_the_saves_own_folder_keeps_the_older_place(built):
    w = family(built)
    own = own_file(w)
    seams = w.route_seams()
    link = own.rsplit("\\", 3)[0]                       # ...\\Virtual Families 1 Patcher\\Save <S>
    seams.link(link)
    born(w)
    assert w.rules_text() == "VF1 LAST NAMES v1\nused\tHunter\n" and w.fs.read(own) is None
    from route_seams import link_line
    assert seams.notes == [link_line(link, w.file_path())]


def test_a_helper_file_that_is_a_link_is_never_written_through(built):
    """The file's ".tmp" in the save's own Last Names folder is a junction (vf1_route_helper): the file is still
    written in the save's own place, its temporary file in the older place, never opened through the link, and
    logged in the Python writer's words."""
    from route_seams import helper_line, helper_link
    w = family(built)
    own = own_file(w)
    seams = w.route_seams()
    own_tmp, created = helper_link(seams, w.fs.mkdirs, own)
    born(w)
    assert w.fs.read(own) == b"VF1 LAST NAMES v1\nused\tHunter\n" and w.rules_text() is None
    assert w.fs.key(own_tmp) not in {w.fs.key(p) for p in created} and w.fs.read(w.file_path() + ".tmp") is None
    assert seams.notes == [helper_line(own_tmp, w.file_path())]


def test_adopt_new_person_keeps_the_familys_file(built):
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tmother\n")
    w.set_villager(5, "Ola", 1, years=26)
    w.adopt_founder(5)                                  # the tree has a generation: not a new family
    assert w.rules_text().startswith("VF1 LAST NAMES v1\nrule\tmother\n")
    assert not any(".earlier-" in k for k in w.fs.files)


def test_a_family_name_of_several_words_is_passed_on_whole(built):
    w = world(built)
    w.set_family_name("Van Dyke")
    slot = w.adoption_candidate(gender=0)
    assert w.name(slot).endswith(" Van Dyke")
    w.adopt_founder(slot)
    assert w.rules_text().endswith("used\tVan Dyke\n") and "used\tDyke" not in w.rules_text()
    assert w.last_of(w.name(slot)) == "Van Dyke"
    w.set_villager(1, "Ann Quinn", 1, years=26, head=3, body=4)
    assert w.marry(1, slot) == 1
    w.mother, w.father = 1, slot
    assert born(w) == ["Cid Van Dyke"], "the father's whole family name"


def test_a_family_without_a_name_gives_none(built):
    w = world(built)
    w.set_family_name("")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)
    assert w.name(0) == "Ann"


# ---------------------------------------------------------------------------------------------- spouses and arrivals
def test_a_married_in_spouse_arrives_with_a_random_name_from_the_list(built):
    w = world(built)
    w.start_family(0, "Ann Hopkins", 1, 26)
    slot = w.dating_candidate(gender=0)
    name = w.name(slot)
    assert name.split(" ", 1)[1] in ln.POOL
    assert w.rules_text() is None, "a candidate who is not chosen never joins the used names"
    w.set_villager(slot, name, 0, years=27, head=7, body=8)
    w.marry_button(0, slot)
    assert w.tree_names()[1] == name and f"used\t{name.split(' ', 1)[1]}" in w.rules_text()


def test_a_spouse_arrives_with_a_name_nobody_at_home_has(built):
    """The Virtual Villagers patcher's arrivals (src/vv_last_names.py): "one no living villager has, from the game's
    list"; nor the family's own name. A 14-byte first name leaves room for only Ali, Qin and Wan (18 bytes)."""
    first = "Christophersen"
    assert {n for n in ln.POOL if len(first) + 1 + len(n) <= ln.ROOM} == {"Ali", "Qin", "Wan"}
    for seed in range(1, 12):
        w = world(built, seed=seed)
        w.start_family(0, "Ann Qin", 1, 26)
        w.set_family_name("Ali")
        w.set_villager(5, first, 0, years=27, head=7, body=8)
        assert w.give(5, HOW_SPOUSE) == 1 and w.name(5) == f"{first} Wan", (seed, w.name(5))
    w = world(built, seed=3)
    w.start_family(0, "Ann Qin", 1, 26)
    w.set_family_name("Ali")
    w.set_villager(2, "Lu Wan", 1, years=20)
    w.set_villager(5, first, 0, years=27, head=7, body=8)
    assert w.give(5, HOW_SPOUSE) == 1 and w.name(5)[len(first) + 1:] in ("Ali", "Qin", "Wan"), "all taken: any"


def test_a_spouse_typed_as_one_word_gets_a_random_one_at_the_wedding(built):
    w = world(built)
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    w.marry_button(0, 1)
    assert w.name(1).startswith("Bob ") and w.name(1)[4:] in ln.POOL and w.tree_names()[1] == w.name(1)


def test_a_name_ending_in_a_space_gets_its_last_name_after_one_space(built):
    """Live v1.13 ("Brunolo  Milano" in the repair list): a stored name can end in a space; the last name goes after
    ONE space, and the fit is measured without the trailing space."""
    w = world(built)
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Bob ", 0, years=27, head=7, body=8)
    w.marry_button(0, 1)
    assert w.name(1).startswith("Bob ") and w.name(1)[4:] in ln.POOL and "  " not in w.name(1)
    w = family(built)
    assert born(w, names=("Cid ",)) == ["Cid Hunter"]
    w = family(built, father="Bob Featherstoneh")
    assert born(w, names=("Cid ",)) == ["Cid Featherstoneh"], "18 bytes once the trailing space is trimmed: fits"


# The owner, 2026-12-03: an adopted child takes the family's last name, as a baby of the current couple would.
def test_the_little_visitor_takes_the_familys_last_name(built):
    w = family(built)
    w.visitor_names.append("Wren")
    assert w.pop_up(49) == [49]
    slot = next(s for s in range(30) if w.name(s).startswith("Wren"))
    assert w.name(slot) == "Wren Hunter" and w.name(slot) in w.tree_names(), "the father's, the family's rule"
    assert w.status()["lastHow"] == HOW_ADOPTED


def test_an_adopted_child_follows_the_familys_rule(built):
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tmother\n")
    w.visitor_names.append("Wren")
    assert w.pop_up(49) == [49]
    slot = next(s for s in range(30) if w.name(s).startswith("Wren"))
    assert w.name(slot) == "Wren Hopkins"


def test_an_adopted_child_whose_rule_gives_none_takes_the_familys_name(built):
    w = family(built, father="Bob")                     # From the father, and the father has no last name
    w.set_family_name("Kent")
    w.add_child(3, "Ida", 1, years=5)
    assert w.give(3, HOW_ADOPTED) == 1 and w.name(3) == "Ida Kent" and "Ida Kent" in w.tree_names()


def _two_women(built, rules=None):
    w = world(built)
    w.start_family(0, "Ann Hopkins", 1, 26)
    w.set_villager(1, "Cy Ray", 1, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    if rules is not None:
        w.write_rules(rules)
    return w


def test_a_same_sex_couples_adopted_child_uses_both_parents(built):
    # Codex review of VF2 #573: both parents count, in the tree's order (the second woman stands as the father),
    # and each one's own rule is found by their own sex
    w = _two_women(built)
    w.visitor_names.append("Wren")
    assert w.pop_up(49) == [49]
    slot = next(s for s in range(30) if w.name(s).startswith("Wren"))
    assert w.name(slot) == "Wren Ray", "From the father: the second woman"
    w = _two_women(built, rules="VF1 LAST NAMES v1\nperson\tCy Ray\t7\t8\tF\tmother\n")
    w.add_child(3, "Ida", 1, years=5)
    assert w.give(3, HOW_ADOPTED) == 1 and w.name(3) == "Ida Hopkins", "her own rule, by her own sex"


def test_spawn_child_of_a_same_sex_couple_uses_both_parents(built):
    w = _two_women(built)
    w.add_child(2, "Gus", 0, years=5)
    assert w.give(2, HOW_BORN, 0, 1) == 1 and w.name(2) == "Gus Ray"
    w = _two_women(built, rules="VF1 LAST NAMES v1\nperson\tCy Ray\t7\t8\tF\tmother\n")
    w.add_child(2, "Gus", 0, years=5)
    assert w.give(2, HOW_BORN, 0, 1) == 1 and w.name(2) == "Gus Hopkins"


def test_vf1funs_own_people(built):
    w = family(built)
    w.add_child(2, "Gus", 0, years=5)
    assert w.give(2, HOW_BORN, 0, 1) == 1 and w.name(2) == "Gus Hunter" and "Gus Hunter" in w.tree_names()
    w.add_child(3, "Ida", 1, years=5)
    assert w.give(3, HOW_ADOPTED) == 1 and w.name(3) == "Ida Hunter", "Adopt Outside Child: the family's last name"
    w.set_villager(4, "Jo", 1, years=27)
    assert w.give(4, HOW_SPOUSE) == 1 and w.name(4)[3:] in ln.POOL
    w.set_villager(5, "Kim Lee", 1, years=27)
    assert w.give(5, HOW_SPOUSE) == 0 and w.name(5) == "Kim Lee", "a name with a last name is kept"


def test_a_deep_save_folder_reads_writes_and_sets_aside_by_the_long_form(built, monkeypatch):
    """A save folder so deep (about 205 characters) that the game's save path stays under MAX_PATH but the Last Names
    file, its temporary file, its set-aside name and the Number Names file are past it (260): each is read, written
    and set aside by its long form (native/common/long_path.h), exactly as in a short folder. (The Last Names file is
    in the older layout there: the save's own place does not fit MAX_PATH, the router's rule 1; the Number Names file
    has its one place, the save's own folder.) Before it the ANSI calls failed there (Windows' own answer,
    ERROR_FILENAME_EXCED_RANGE): the family's rules were never read, no used name was ever written, and a new family
    inherited the earlier one's."""
    import history_scenarios
    from kids_emu import deep_folder
    monkeypatch.setattr(history_scenarios, "SAVE_DIR", deep_folder(history_scenarios.SAVE_DIR))
    save = f"{history_scenarios.SAVE_DIR}\\Virtual Families1.ldw"

    # the older layout: the family's rule read, the used name written (through its .tmp, moved over the file)
    w = family(built, rules="VF1 LAST NAMES v1\nrule\tmother\n")
    assert len(save) < 260 < len(w.file_path()), (len(save), len(w.file_path()))
    assert born(w) == ["Cid Hopkins"], "the deep file's rule is read: from the mother"
    assert w.rules_text() == "VF1 LAST NAMES v1\nrule\tmother\nused\tHopkins\n"
    assert not w.e.too_long, w.e.too_long                 # no ANSI call was ever given a path past its limit
    assert any(c[0] == "MoveFileExW" and c[2].lower() == w.file_path().lower() for c in w.e.long_calls), w.e.long_calls

    # a new family: the earlier family's Last Names file and its Number Names file set aside, never deleted
    w = world(built)
    w.set_family_name("Hopkins")
    numbers = f"{w.root()}\\Data\\Number Names\\Virtual Families 1 Number Names - Save 1.dat"
    assert len(numbers) > 260
    w.fs.write(w.file_path(), b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n")
    w.fs.mkdirs(numbers.rsplit("\\", 1)[0])
    w.fs.write(numbers, b"numbers of the earlier family\n")
    w.set_villager(0, "Ann", 1, years=26)
    w.adopt_founder(0)                                  # the Family Tree was empty: a new family
    earlier = w.fs.read(w.file_path().replace(".ldw.dat", ".ldw.earlier-1.dat"))
    assert earlier == b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n", "moved aside, never deleted"
    assert w.rules_text() == "VF1 LAST NAMES v1\nused\tHopkins\n"
    assert w.fs.read(numbers.replace(".dat", ".earlier-1.dat")) == b"numbers of the earlier family\n"
    assert w.fs.read(numbers) is None
    assert not w.e.too_long, w.e.too_long


def test_nothing_is_given_while_the_patch_is_off(built):
    w = family(built, setting=0)
    assert born(w) == ["Cid"]
    w.add_child(2, "Gus", 0, years=5)
    assert w.give(2, HOW_BORN, 0, 1) == 0 and w.name(2) == "Gus"


# ---------------------------------------------------------------------------------------------- the same rules as the patcher
@pytest.mark.parametrize("name", ["Ann", "Ann Hopkins", "Bob Smith III", "Mary Ann Smith", "Ann Van Dyke",
                                  "Zoë 日本", "Al  Lee"])
def test_the_last_name_rule_is_the_patchers(built, name):
    w = world(built)
    assert w.last_of(name) == ln.last_of(name)


def test_a_known_last_name_of_several_words(built):
    w = world(built)
    w.write_rules("VF1 LAST NAMES v1\nused\tVan Dyke\n")
    assert w.last_of("Ann Van Dyke") == "Van Dyke" == ln.last_of("Ann Van Dyke", ["Van Dyke"])


def test_the_dlls_list_is_the_patchers(built):
    w = world(built)
    count = w.e.call(w.e.dll_export("VF1Last_PoolCount"), ())
    names = [w.e.cstr(w.e.call(w.e.dll_export("VF1Last_PoolName"), (i,))) for i in range(count)]
    assert tuple(names) == ln.POOL
