"""Skin Tones (native/vf1skin/vf1skin.cpp; docs/SKIN_TONES.md): who gets which tone, the file beside each save, renames,
Change Appearance and its log record, and what Revive keeps.

The shipped DLL is built and run under emulation with the game's own code at every hooked site (tests/skin_scenarios.py:
the real Impregnate for a conception, the real ChangeName for a rename, the real SaveCurrentGame for a save). The
drawing is tests/test_skin_tone_draw.py's. The owner's decisions (2026-11-26) are each a test below."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

from conftest import ROOT  # noqa: E402
import vf1_genealogy as gen  # noqa: E402
import vf1_skin_tones as st  # noqa: E402
from test_family_history import _env, need_toolchain, vanilla_exe  # noqa: E402

INVALID = 0xFFFFFFFF


# ===================================================================== always
def test_the_tables_agree():
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    tables = (ROOT / "native" / "vf1skin" / "skin_tables.h").read_text(encoding="utf-8")
    for name in st.TONE_NAMES:
        assert f'{{ "{name}",' in tables
    assert '{ "Default/Base Game",' in tables and st.DEFAULT_NAME == "Default/Base Game"
    assert "kEntry = 64, kMaxEntries = 400" in cpp and st.ENTRY == 64 and st.MAX_ENTRIES == 400
    assert '"VF1SKIN\\0"' in cpp and st.MAGIC == b"VF1SKIN\x00"
    assert 'vf1_route_sidecar(&route, save, "Skin Tones", ".dat")' in cpp and st.FOLDER == "Skin Tones"
    # the head rule on RANKS (Default/Base Game 1, Porcelain 2 .. Ebony 11; the owner, 2026-12-04)
    assert st.inherit(3, 5, 50, 1, 0) == 4 and st.inherit(3, 5, 4, 1, 6) == 6 and st.inherit(0, 9, 50, 2, 0) == 10
    assert st.inherit(1, 1, 50, 0, 0) == 15 and st.inherit(10, 10, 99, 2, 0) == 10 and st.inherit(0, 0, 99, 1, 2) == 2
    assert st.inherit(15, 15, 50, 1, 0) == 15 and st.inherit(15, 2, 50, 1, 0) == 1 and st.inherit(15, 15, 50, 2, 0) == 1
    assert st.scale() == [15, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10] and st.SCALE == 11
    assert [st.rank(t) for t in (15, 1, 10, 0, 11, 14)] == [1, 2, 11, 0, 0, 0]
    assert st.newborn(1, 1, 100, 99, 50, 1, 7) == st.tone_at(8) and st.newborn(1, 1, 0, 0, 50, 1, 7) == 1
    assert st.TONE_COLOURS[0] == "#fbe3d7"


def test_the_rules_are_the_virtual_villagers_patchers():
    """vf1_skin_tones' scale, head rule, random tone and Random inheritance against the Virtual Villagers patcher's own
    vv_skin_tones.py (VVFP_SKIN_SRC, only read), on every parent pair and roll; and the DLL's C has the same shape."""
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    assert "enum { SKIN_SCALE = SKIN_TONE_COUNT + 1 };" in cpp
    assert "return rank == 1 ? TONE_DEFAULT : rank - 1;" in cpp
    assert "if (RandomPercent && Random(100) < RandomPercent) return ToneAt((int)Random(SKIN_SCALE) + 1);" in cpp
    src = os.environ.get("VVFP_SKIN_SRC")
    if not src:
        pytest.skip("set VVFP_SKIN_SRC to the Virtual Villagers Fun Patcher's src folder")
    sys.path.insert(0, src)
    try:
        import vv_skin_tones as vv
    finally:
        sys.path.remove(src)
    assert vv.scale(1) == st.scale() and vv.GAMES_OWN_NAME == st.DEFAULT_NAME
    assert [n for n, _c in vv.TONE_COLOURS] == list(st.TONE_NAMES)
    assert [c for _n, c in vv.TONE_COLOURS] == list(st.TONE_COLOURS)
    parents = [0, 15] + list(range(1, 11))
    for f in parents:
        for m in parents:
            for r100 in (0, 4, 5, 50, 99):
                for r3 in range(3):
                    for rn in range(11):
                        assert st.inherit(f, m, r100, r3, rn) == vv.inherit(1, f, m, r100, r3, rn)
                        for pct, rr in ((0, 0), (100, 99), (50, 49), (50, 50)):
                            assert st.newborn(f, m, pct, rr, r100, r3, rn) == vv.newborn(1, f, m, pct, rr, r100, r3,
                                                                                          rn)
    for preferred in parents:
        for r100 in (0, 79, 80, 99):
            for rn in range(11):
                assert st.random_tone(preferred, r100, rn) == vv.random_tone(1, preferred, r100, rn)


def test_an_older_file_keeps_every_tone():
    """Old saves keep their tones (the owner, 2026-12-04): the numbers never changed (0 none, 1..10, 15 the game's own
    skin, now named Default/Base Game), so a file written before the scale reads back entry for entry, and a birth
    tone of 15 (Default/Base Game, born with it now) is accepted where it was refused before."""
    import struct as _s

    def file(entries):
        body = b""
        for slot, tone, birth in entries:
            body += _s.pack("<ii", slot, 0) + b"Ann".ljust(26, b"\0") + bytes([tone, birth]) + \
                _s.pack("<iiiiiiI", 3, 4, 1, 0, 0, 0, slot + 1)
        head = st.MAGIC + _s.pack("<I", 1) + st.TAG
        size = st.HEADER + len(body) + 8
        head += _s.pack("<I", size) + _s.pack("<QIiii", 1234, 5678, 1, 0, 1) + _s.pack("<I", len(entries))
        data = head + body
        return data + _s.pack("<Q", st.fnv1a64(data))

    old = [(k, t, b) for k, (t, b) in enumerate([(1, 1), (5, 3), (10, 10), (15, 7), (0, 0), (15, 0)])]
    got = st.read(file(old))
    assert got is not None and [(p.slot, p.tone, p.birth) for p in got.people] == old
    assert [st.tone_name(p.tone) for p in got.people] == ["Porcelain", "Copper", "Ebony", "Default/Base Game",
                                                          "Default/Base Game", "Default/Base Game"]
    assert st.read(file([(0, 15, 15)])).people[0].birth == 15          # new: born Default/Base Game
    assert st.read(file([(0, 3, 14)])) is None and st.read(file([(0, 3, 11)])) is None


def test_vf1fun_loads_it_after_revive():
    cpp = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    assert cpp.index("LoadReviveCompanion();") < cpp.index('if (SettingOn(L"SkinTones", false))')
    assert cpp.index('if (SettingOn(L"SkinTones", false))') < cpp.index('if (SettingOn(L"RenderUnicodeInGameFonts"')


# ===================================================================== the DLL under emulation
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("skin_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_skin.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"exe": exe, "dll": out / "vf1skin.dll"}


def world(built, **kw):
    from skin_scenarios import SkinWorld
    return SkinWorld(built["exe"], built["dll"], **kw)


def family(built, **kw):
    """Ann (founder, 26) married to Bob (27); their children Cal (8, boy) and Dee (12, girl)."""
    w = world(built, **kw)
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    w.add_child(2, "Cal", 0, years=8, head=11, body=12)
    w.add_child(3, "Dee", 1, years=12, head=13, body=14)
    return w


def test_off_installs_nothing(built):
    w = world(built, setting=0)
    assert w.installed == 0 and w.status()["requested"] == 0
    assert w.changed_code() == set()
    assert w.tone(0) is None


def test_on_installs_the_hooks_and_chains_the_vtable(built):
    import vf1_skin_sites as S
    w = world(built)
    assert w.installed == 1, w.status()
    changed = w.changed_code()
    expected = set()
    for key, _pin, stolen in S.ENTRY_HOOKS:
        va = S.FUNCTIONS[key]
        expected |= {a for a in range(va, va + stolen) if w.e.read(a, 1) != w.exe.read(a, 1)}
    for _pin, site, _target in S.CALL_HOOKS:
        expected |= set(range(site + 1, site + 5))
    expected |= set(range(0x48BC60, 0x48BC68))          # the random-people hook (skin_spawn.h): a jump and 3 nops
    assert w.status()["spawnHooked"] == 1
    assert changed and changed <= expected | {S.FUNCTIONS[k] for k, _p, _s in S.ENTRY_HOOKS}
    for slot in (S.GS_VTABLE_LOAD, S.GS_VTABLE_SAVE):
        assert w.e.r32(slot) not in (S.FUNCTIONS["GS_LOAD"], S.FUNCTIONS["GS_SAVE"])


def test_a_companion_wrapper_at_the_conception_call_is_chained(built):
    """vf1fun.dll and vf1logs.dll retarget the same Impregnate call first: the DLL calls what is there."""
    import struct
    from unicorn import UC_HOOK_CODE
    seen = []

    def before(w):
        stub = w.e.fake_code(b"\xE9" + struct.pack("<i", 0))
        w.e.write(stub + 1, struct.pack("<i", 0x4864D0 - (stub + 5)))
        w.e.uc.hook_add(UC_HOOK_CODE, lambda *a: seen.append(1), begin=stub, end=stub)
        w.e.write(0x48EBB3, struct.pack("<i", stub - (0x48EBB2 + 5)))
    w = world(built, before_install=before)
    assert w.installed == 1
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    w.marry(0, 1)
    assert w.conceive(rolls=[99, 99, 0], names=["Kim"]) == 1
    assert seen and w.status()["babies"] == 1


def test_a_changed_executable_installs_nothing(built):
    def before(w):
        w.e.write(0x486B66, b"\x90")                     # inside the portrait's pin
    w = world(built, before_install=before)
    assert w.installed == 0 and w.status()["resolved"] == 0
    assert w.changed_code() == {0x486B66}


# ----------------------------------------------------------------- who gets which tone
def test_a_family_with_no_file_gets_random_tones_once_and_keeps_them(built):
    """People already in a family when the patch is installed: a random tone each on the first load (the DLL's own
    generator), which is also their birth tone; the save keeps them; the next load gives them back exactly."""
    w = family(built)
    assert w.load() == 1 and w.status()["lastLoad"] == 4
    tones = {s: w.tone(s) for s in range(4)}
    assert all(st.is_tone(t) and b == t for t, b in tones.values()), tones
    assert len({t for t, _b in tones.values()}) > 1               # random, not one tone for everybody
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    data = st.read(w.sidecar())
    assert data is not None and gen.sidecar_key(w.sidecar()) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))
    by_slot = {p.slot: p for p in data.people}
    assert {s: (by_slot[s].tone, by_slot[s].birth) for s in range(4)} == tones
    assert by_slot[0].places == ((1, 0),) and by_slot[1].places == ((1, 1),) and by_slot[2].places == ((1, 2),)
    for s in range(4):                                         # the session forgets; the file gives them back
        w.set_tone(s, 15)
    assert w.load() == 1 and w.status()["lastLoad"] == 1
    assert {s: w.tone(s) for s in range(4)} == tones


def fresh_pregnancy(w):
    """The last conception's babies gone and the family's two stock children only, so the next can come."""
    for k in range(3):
        w.e.w32(w.state + 0x1B120 + 4 * k, INVALID)
    for slot in range(4, 10):
        w.e.write(w.villager(slot) + 0x13574, b"\0")
        w.e.write(w.villager(slot) + 0x2A44, b"\0" * 25)
    w.e.w32(w.record() + 0x1B4, 2)
    w.e.w32(w.villager(0) + 0x2AF8, 0)
    w.e.w32(w.villager(0) + 0x2AFC, 0)


def test_a_baby_inherits_the_parents_average_and_twins_copy_the_first(built):
    """95%: the parents' average RANK + rand(3) - 1, held to the scale (Default/Base Game 1 .. Ebony 11); 5%: any of
    the eleven. Rolled once at the conception, the babies hidden until the birth; twins and triplets copy the first
    baby. Nothing depends on sex."""
    w = family(built)
    w.load()
    near = far = 0
    for trial in range(60):
        mother, father = st.tone_at(1 + trial % 11), st.tone_at(1 + (trial * 7) % 11)
        w.set_tone(0, mother)
        w.set_tone(1, father)
        fresh_pregnancy(w)
        twins = trial % 3 == 0
        rolls = [0, 99] if twins else [99, 99, 0]          # the twin roll, or one baby
        assert w.conceive(rolls=rolls, names=["Kit", "Kat"]) == 1
        babies = [s32 for s32 in (w.e.r32(w.state + 0x1B120 + 4 * k) for k in range(3)) if s32 != INVALID]
        assert len(babies) == (2 if twins else 1)
        tones = [w.tone(s) for s in babies]
        assert all(t == tones[0] for t in tones) and tones[0][0] == tones[0][1]
        if abs(st.rank(tones[0][0]) - (st.rank(mother) + st.rank(father)) // 2) <= 1:
            near += 1
        else:
            far += 1
    assert near >= 50 and w.status()["babies"] >= 60
    del far


@pytest.mark.parametrize("heads,alike", [([5, 5], "ABB"), ([None, 5], "AAB"), ([5, None], "ABA"), ([5, 6], "ABC")])
def test_a_fraternal_baby_has_a_tone_of_its_own_and_identical_ones_share(built, heads, alike):
    """Fraternal Twins/Triplets: Same tone is for the babies that are identical; one like nobody in the birth has its
    own roll from the parents, and its Birth record says so (outcome 2, Each inherits from the parents)."""
    w = family(built)
    w.load()
    w.set_tone(0, 5)
    w.set_tone(1, 6)
    seen = set()
    for _trial in range(25):
        fresh_pregnancy(w)
        w.twin_heads = [40 if h is None else h for h in heads]        # the first one's (revive_scenarios.FRESH_HEAD)
        assert w.conceive(rolls=[0, 0], names=["Kit", "Kat", "Kim"]) == 1
        babies = [w.e.r32(w.state + 0x1B120 + 4 * k) for k in range(3)]
        assert INVALID not in babies and not w.twin_heads
        tones = [w.tone(b)[0] for b in babies]
        seen.add(len(set(tones)))
        for i in range(3):
            twin = alike.count(alike[i]) > 1
            assert w.twins_outcome(babies[i]) == (1 if twin else 2), (alike, i)
            assert all(tones[i] == tones[j] for j in range(3) if alike[j] == alike[i])
    assert max(seen) == len(set(alike)), seen                  # every baby with a roll of its own got another tone


def test_a_default_base_game_parent_is_rank_one(built):
    """Default/Base Game is a tone like the others (the owner, 2026-12-04), first on the scale: Dark (rank 10) and
    Default/Base Game (rank 1) average rank 5, so their babies are Light golden, Light olive or Copper (5% any)."""
    w = family(built)
    w.load()
    w.set_tone(0, 9)
    w.set_tone(1, 15)
    got = []
    for trial in range(12):
        fresh_pregnancy(w)
        assert w.conceive(rolls=[99, 99, 0], names=["Kit"]) == 1
        got.append(w.tone(w.e.r32(w.state + 0x1B120))[0])
    assert sum(1 for t in got if 3 <= t <= 5) >= 10, got


def test_random_inheritance_at_100_gives_babies_every_tone(built):
    """settings.ini [SkinTones] RandomInheritance 100 (Owner's Defaults): every baby gets any of the eleven, whatever
    the parents; twins still share one tone."""
    w = family(built, random=100)
    assert w.status()["randomPercent"] == 100 and w.status()["version"] == 5
    w.load()
    w.set_tone(0, 10)
    w.set_tone(1, 10)
    got = []
    for trial in range(60):
        fresh_pregnancy(w)
        assert w.conceive(rolls=[99, 99, 0], names=["Kit"]) == 1
        got.append(w.tone(w.e.r32(w.state + 0x1B120))[0])
    assert all(st.is_tone(t) for t in got) and len(set(got)) >= 8, got
    assert sum(1 for t in got if t in (9, 10)) <= 30, got          # two Ebony parents: not the head rule


@pytest.mark.parametrize("value,kept", [(0, 0), (101, 0), (40, 40), (100, 100)])
def test_the_random_inheritance_setting_is_read_and_held_to_100(built, value, kept):
    w = world(built, random=value)
    assert w.installed == 1 and w.status()["randomPercent"] == kept


def test_an_arrival_is_random_and_a_copy_of_someone_keeps_their_tone(built):
    w = family(built)
    w.load()
    w.set_tone(2, 6)
    w.set_villager(9, "Visitor", 1, years=30, head=40, body=41)       # someone new in the house
    t = w.tone(9)
    assert t is not None and st.is_tone(t[0]) and t[0] == t[1]
    # the game's copy of Cal (the death behaviour's copy, Next Generation's adult heir): the same person
    w.e.write(w.villager(12), w.e.read(w.villager(2), 0x145FC))
    w.e.w32(w.villager(12) + 0x13538, 12)
    assert w.tone(12)[0] == 6
    w.set_tone(12, 2)                                 # one person: changing the copy changes them both
    assert w.tone(2)[0] == 2


def test_next_generations_heir_keeps_the_childs_tone(built):
    """The adoption scene's own code: the hidden adult copies (0x436390), then the accept (0x4368DD..0x436907), which
    hides everybody but the heir before the heir is ever drawn."""
    w = family(built)
    w.load()
    w.tone_give(2, 6, 9)
    e, scene = w.e, w.e.alloc(0x80)
    present, slots = 0x13574, iter(range(20, 30))

    def clone_peep(emu):                                                  # ClonePeep: the bio of the copy is theirs
        k = next(slots)
        e.write(w.villager(k), e.read(emu.arg(0), 0x145FC))
        e.w32(w.villager(k) + 0x13538, k)
        return k, 4
    e.seam_live(0x48B400, clone_peep)
    e.call(0x436390, (), ecx=scene)                                       # CreateNextGenerationCandidates
    count = e.r32(scene + 0x44)
    sources = [e.r32(scene + 0x2C + 4 * k) for k in range(count)]
    heir = e.r32(scene + 0x14 + 4 * sources.index(2))
    assert heir not in (0, 1, 2, 3) and e.read(w.villager(heir) + present, 1) == b"\0"
    assert w.tone(heir) is None                                           # not in the house yet
    e.write(w.villager(heir) + present, b"\1")
    e.w32(scene + 0x48, sources.index(2))
    e.w32(scene + 8, heir)
    w.run(0x4368DD, 0x4368EB, ebp=scene, esi=w.villager(heir), ecx=0x5AB908)
    for slot in range(30):                                                # 0x4368EB..0x436910
        if slot != heir:
            e.write(w.villager(slot) + present, b"\0")
    assert w.generations() == 2 and w.tone(2) is None
    assert w.tone(heir) == (6, 9)


# ----------------------------------------------------------------- the Preferred skin tone (the owner, 2026-11-28)
def test_a_preferred_tone_goes_to_about_four_in_five_randomly_made_people_never_to_babies(built):
    """settings.ini [SkinTones] PreferredTone (the Virtual Villagers patcher's rule): 80 in 100 of the people given a
    random tone (the family on the first load, every newcomer) get it, the other 20 one of the OTHER ten tones, so
    exactly 4 in 5 have it; a baby still inherits."""
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    rule = cpp[cpp.index("static int RandomTone() {"):cpp.index("}", cpp.index("static int RandomTone() {"))]
    assert "enum { PREFERRED_IN = 80, PREFERRED_OF = 100 };" in cpp
    assert "Random(PREFERRED_OF) < PREFERRED_IN) return PreferredTone;" in rule
    assert "Random(SKIN_SCALE - 1) + 1;" in rule and "ToneAt(other >= want ? other + 1 : other)" in rule
    w = family(built, preferred=6)
    assert w.status()["preferred"] == 6
    w.load()
    people = [w.tone(s)[0] for s in range(4)]
    for slot in range(5, 30):
        w.set_villager(slot, f"Visitor{slot}", slot % 2, years=30, head=slot, body=slot)
        t = w.tone(slot)
        assert t[0] == t[1]                                       # a newcomer's tone is also their birth tone
        people.append(t[0])
    assert all(st.is_tone(t) for t in people)
    sixes = people.count(6)
    assert 0.6 * len(people) <= sixes < len(people), people     # about 4 in 5, never everybody by force
    # babies: the parents' rule only (here both parents Porcelain, rank 2: Default/Base Game, Porcelain or Fair,
    # 5% any)
    w.set_tone(0, 1)
    w.set_tone(1, 1)
    got = []
    for _trial in range(20):
        fresh_pregnancy(w)
        assert w.conceive(rolls=[99, 99, 0], names=["Kit"]) == 1
        got.append(w.tone(w.e.r32(w.state + 0x1B120))[0])
    assert sum(1 for t in got if t in (15, 1, 2)) >= 17 and got.count(6) <= 2, got


@pytest.mark.parametrize("value,kept", [(0, 0), (11, 0), (10, 10), (15, 15), (14, 0)])
def test_the_preferred_tone_setting_is_read_and_held_to_the_eleven(built, value, kept):
    w = world(built, preferred=value)
    assert w.installed == 1 and w.status()["preferred"] == kept


# ----------------------------------------------------------------- renames and the tree
def test_a_rename_keeps_the_tone(built):
    w = family(built)
    w.load()
    w.set_tone(3, 4)
    w.rename(3, "Deedee")
    assert w.tone(3) == (4, w.tone(3)[1])
    w.save_game()
    names = {p.slot: p.name for p in st.read(w.sidecar()).people}
    assert names[3] == b"Deedee"


def test_the_family_tree_draws_each_person_in_their_tone_the_dead_too(built):
    w = family(built)
    w.load()
    for slot, tone in ((0, 3), (1, 5), (2, 7), (3, 9)):
        w.set_tone(slot, tone)
    assert [w.draw_tree_person(k) for k in (0, 1, 2, 3)] == [3, 5, 7, 9]
    w.die(2)                                          # Cal dies: the tree keeps him, in his tone
    w.save_game()
    w.e.write(w.villager(2) + 0x2A44, b"\0" * 25)    # his slot is someone else's now
    w.set_villager(2, "Newbie", 1, years=0, head=1, body=1)
    assert w.draw_tree_person(2) == 7
    assert w.load() == 1                              # and after a load, from the file
    assert w.draw_tree_person(2) == 7


def test_revives_late_spouse_drawn_under_the_spouse_has_their_tone(built):
    """vf1revive.dll draws a remarried partner's late spouse with the tree's own spouse block, edi a record of its own
    (parent 2 the revived person, slot their villager slot): the same call 0x439E01, their own tone."""
    w = family(built)
    w.load()
    w.set_villager(6, "Liz", 1, years=20, head=30, body=31)
    w.set_tone(6, 2)
    extra = w.e.alloc(0x6C8)
    w.e.write(extra + 0xDC, b"Liz\0")
    w.e.write(extra + 0xDC + 0x1A, b"\1")
    for off, v in ((0x1C, 1), (0x20, 30), (0x24, 31), (0x28, 6)):
        w.e.w32(extra + 0xDC + off, v)
    assert w.draw_tree_person(1, record=extra) == 2
    w.e.write(extra + 0xDC, b"Ann\0")               # a record naming someone else than the slot holds: no tone
    assert w.draw_tree_person(1, record=extra) == 0


def test_installs_beside_revives_tree_detour(built):
    """vf1revive.dll (loaded first) puts a jmp at the spouse block's end, 0x439E7D: Skin Tones still installs."""
    def before(w):
        w.e.write(0x439E7D, b"\xE9" + (0x10000000).to_bytes(4, "little") + b"\x00")
    w = world(built, before_install=before)
    assert w.installed == 1


def test_an_earlier_generation_is_toned_on_the_first_load(built):
    w = family(built)
    w.next_generation(2, 2)                           # Cal inherits: generation 2
    assert w.generations() == 2
    w.load()
    t = [w.draw_tree_person(k, g=1) for k in (0, 1, 2, 3)]
    assert all(st.is_tone(x) for x in t)
    assert w.draw_tree_person(0, g=2) == w.draw_tree_person(2, g=1)       # the heir, the same person


def _without(data: bytes, names) -> bytes:
    """The tones file ``data`` with the entries of ``names`` taken out (the header's count and size, the checksum)."""
    import struct
    people = [p for p in st.read(data).people if p.name not in names]
    out = bytearray(data[:st.HEADER] + b"".join(st.pack_person(p) for p in people) + bytes(8))
    struct.pack_into("<I", out, 20, len(out))
    struct.pack_into("<I", out, 48, len(people))
    struct.pack_into("<Q", out, len(out) - 8, st.fnv1a64(bytes(out[:-8])))
    return bytes(out)


@pytest.mark.parametrize("tone", [7, 2, 10])
def test_by_generations_new_entries_are_found_by_the_dll(built, tone):
    """The Skin Tones window's By generation (vf1_skin_tones.tree_tones / edited(created=...)) gives a tone to people
    the file keeps none for: Cal, at home (new_slot_entry: his slot, sex, stored name, head, body), and Dee, dead (her
    Family Tree place: new_tree_entry). The REAL DLL, loading that file, draws Cal and Dee's tree place in exactly that
    tone; without the entries Cal gets a random one and Dee none. Its next save keeps both, nobody twice."""
    import struct
    from pathlib import Path
    from skin_scenarios import SKIN_DIR
    import vf1_logs_sites as L
    w = family(built)
    w.load()
    w.die(3)                                          # Dee dies; her body is taken away
    w.e.write(w.villager(3) + 0x13574, b"\0")
    w.save_game()
    path = f"{SKIN_DIR}\\Virtual Families1.ldw.dat"
    bare = _without(w.sidecar(), (b"Cal", b"Dee"))
    # What tree_places / _stored_name read from a real save, read here where the game keeps it (this harness's save
    # file is its own short form): Dee's Family Tree entry (generation 1, child 2: place 3) and Cal's stored name.
    peep = w.peep(3, g=1)
    raw = w.e.read(peep, 25)
    assert w.e.read(peep + 0x1A, 1) == b"\1"
    gender, head, body, slot = struct.unpack("<iiii", w.e.read(peep + 0x1C, 16))
    dee_places = [st.TreePlace(1, 3, raw.split(b"\0", 1)[0], gender, head, body, slot)]
    assert (dee_places[0].name, gender, head, body) == (b"Dee", 1, 13, 14)
    stored = w.e.read(w.villager(2) + L.VILLAGER_NAME, 25).split(b"\0", 1)[0]
    assert stored == b"Cal"
    cal = st.Member(2, 0, "Cal", 8, 11, 12, None)
    dee = st.Member(-1, 1, "Dee", -1, 13, 14, None)
    made, changes = st.edited(bare, st.Family(Path("."), 1), {}, None, [
        (st.new_slot_entry(2, 0, stored, 11, 12), cal, tone),
        (st.new_tree_entry(dee_places), dee, tone)])
    assert [(c.member.name, c.new, c.first) for c in changes] == [("Cal", tone, True), ("Dee", tone, True)]
    w.fs.write(path, bare)                            # the control: no entry for either
    assert w.load() == 1 and w.status()["lastLoad"] == 1
    assert w.draw_tree_person(3) == 0, "nobody held for Dee's place: drawn untoned"
    w.fs.write(path, made)
    assert w.load() == 1 and w.status()["lastLoad"] == 1, w.status()
    assert w.tone(2) == (tone, tone), "Cal: SlotPerson finds his new entry"
    assert w.draw_tree_person(2) == tone, "and his tree place through his slot"
    assert w.draw_tree_person(3) == tone, "Dee: TreePerson finds her new entry by her place"
    w.save_game()
    kept = st.read(w.sidecar()).people
    by_name = {p.name: p for p in kept}
    assert sorted(p.name for p in kept) == [b"Ann", b"Bob", b"Cal", b"Dee"], "nobody twice, nobody dropped"
    assert by_name[b"Cal"].slot == 2 and by_name[b"Cal"].places == ((1, 2),) and by_name[b"Cal"].tone == tone
    assert by_name[b"Dee"].slot == -1 and by_name[b"Dee"].places == ((1, 3),) and by_name[b"Dee"].tone == tone


# ----------------------------------------------------------------- Change Appearance and the log
def test_change_appearance_sets_resets_and_logs(built):
    w = family(built)
    w.load()
    born = w.tone(2)[1]
    other = 10 if born != 10 else 1
    assert w.set_tone(2, other) == 1 and w.tone(2) == (other, born)
    assert w.logged[-1] == (8, 2, born, other)                 # "Appearance changed": old, new
    assert w.set_tone(2, 15) == 1 and w.tone(2) == (15, born)
    assert w.logged[-1] == (8, 2, other, 15)
    assert w.reset_tone(2) == 1 and w.tone(2) == (born, born)
    assert w.logged[-1] == (8, 2, 15, born)
    n = len(w.logged)
    assert w.set_tone(2, born) == 1 and len(w.logged) == n     # no change, no record
    assert w.set_tone(2, 11) == 0 and w.set_tone(2, 0) == 0 and w.set_tone(25, 3) == 0
    assert [w.tone_name(t) for t in (1, 5, 10, 15, 0)] == ["Porcelain", "Copper", "Ebony", "Default/Base Game", "Default/Base Game"]


def test_without_the_log_a_change_still_happens(built):
    w = family(built, logs=False)
    w.load()
    assert w.set_tone(1, 6) == 1 and w.tone(1)[0] == 6 and not w.logged


# ----------------------------------------------------------------- Revive
def test_revive_keeps_the_two_bytes_and_gives_them_back(built):
    w = family(built)
    w.load()
    w.set_tone(3, 8)
    tone, birth = w.tone_of(3)
    assert tone == 8 and st.is_tone(birth)
    w.die(3)
    w.e.write(w.villager(3) + 0x13574, b"\0")
    w.set_villager(7, "Dee", 1, years=18, head=13, body=14)   # Revive brings her back in another slot
    assert w.tone_give(7, tone, birth) == 1
    assert w.tone(7) == (8, birth)
    n = len(w.logged)
    assert w.tone_give(7, 12, 0) == 0 and w.tone_give(7, 3, 11) == 0 and w.tone_give(29, 3, 3) == 0
    assert len(w.logged) == n                                  # giving back is not a change: no record
    assert w.tone_of(29) == (0, 0)


def test_revive_gets_nothing_while_skin_tones_are_off(built):
    w = family(built, setting=0)
    assert w.tone_of(0) == (0, 0) and w.tone_give(0, 3, 3) == 0


# ----------------------------------------------------------------- the file's safety
def test_the_backup_save_keeps_the_previous_file(built):
    from skin_scenarios import SKIN_DIR
    w = family(built)
    w.load()
    w.set_tone(0, 2)
    w.save_game()
    w.set_tone(0, 9)
    w.save_game()
    # SaveCurrentGame saves the slot and then slot + 20: each save file has its own file beside it, rotated with it
    for n in (1, 21, 41):
        side = st.read(w.sidecar(n))
        assert side is not None and (side.save_hash, side.save_size) == (gen.fnv1a64(w.save_bytes(n)),
                                                                         len(w.save_bytes(n)))
    assert {p.slot: p.tone for p in st.read(w.sidecar(41)).people}[0] == 2
    # the save's own file lost, the backup's names the same save: it is read
    w.fs.files.pop(w.fs.key(f"{SKIN_DIR}\\Virtual Families1.ldw.dat"))
    w.fs.files[w.fs.key(st_save(w, 1))] = w.fs.read(st_save(w, 21))
    w.set_tone(0, 4)
    assert w.load() == 1 and w.status()["lastLoad"] == 2 and w.tone(0)[0] == 9


def st_save(w, n):
    from history_scenarios import SAVE_DIR
    return f"{SAVE_DIR}\\Virtual Families{n}.ldw"


def test_a_damaged_file_is_set_aside_never_deleted(built):
    from skin_scenarios import SKIN_DIR
    w = family(built)
    w.load()
    w.save_game()
    path = f"{SKIN_DIR}\\Virtual Families1.ldw.dat"
    damaged = bytearray(w.fs.read(path))
    damaged[60] ^= 0xFF
    w.fs.write(path, bytes(damaged))
    assert w.load() == 1 and w.status()["lastLoad"] == 5
    assert w.fs.read(f"{SKIN_DIR}\\Virtual Families1.ldw.unreadable-1.dat") == bytes(damaged)
    assert all(st.is_tone(w.tone(s)[0]) for s in range(4))


def test_a_damaged_file_that_cannot_be_set_aside_is_logged_and_kept(built):
    """Another program holds the damaged file open (it can be read, not renamed): the set-aside fails, vf1skin.log
    names the file, Windows' error and its words, and says it was kept where it is; the file is left byte for byte."""
    from route_seams import aside_line, held_open
    from skin_scenarios import SKIN_DIR
    w = family(built)
    w.load()
    w.save_game()
    path = f"{SKIN_DIR}\\Virtual Families1.ldw.dat"
    damaged = bytearray(w.fs.read(path))
    damaged[60] ^= 0xFF
    w.fs.write(path, bytes(damaged))
    seams = w.route_seams()
    refused = held_open(seams, path)
    assert w.load() == 1 and w.status()["lastLoad"] == 7
    assert [to for _from, to in refused] == [f"{SKIN_DIR}\\Virtual Families1.ldw.unreadable-1.dat"]
    assert seams.notes.count(aside_line(path, 32)) == 1
    assert w.fs.read(path) == bytes(damaged) and not any(".unreadable-" in f for f in w.fs.files)


def test_a_file_another_program_holds_is_left_as_it_is(built):
    from skin_scenarios import SKIN_DIR
    w = family(built)
    w.load()
    w.save_game()
    path = f"{SKIN_DIR}\\Virtual Families1.ldw.dat"
    before = w.fs.read(path)
    w.fs.locked.add(w.fs.key(path))
    assert w.load() == 1 and w.status()["lastLoad"] == 6
    assert w.tone(0) is None                         # nobody toned while it cannot be read
    backup = w.sidecar(21)
    w.save_game()
    assert w.status()["lastSave"] == 4 and w.fs.read(path) == before and w.sidecar(21) == backup
    assert not any(".unreadable-" in f for f in w.fs.files)


# ----------------------------------------------------------------- one folder per save (native/common/save_route.h)
def test_after_the_move_the_file_is_kept_in_the_saves_own_folder(built):
    """Save 1\\Data\\Skin Tones is there: the tones are written there (and the game's rotation takes the file to the
    Virtual Families21 one there), read back from there, and nothing starts in the older layout."""
    from skin_scenarios import SKIN_DIR
    w = family(built)
    folder = w.own_folder("Skin Tones", 1)
    assert w.load() == 1
    tones = {s: w.tone(s) for s in range(4)}
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert not any(f.startswith(w.fs.key(SKIN_DIR)) for f in w.fs.files)
    mine = w.fs.read(f"{folder}\\Virtual Families1.ldw.dat")
    assert st.read(mine) is not None and gen.sidecar_key(mine) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))
    assert st.read(w.fs.read(f"{folder}\\Virtual Families21.ldw.dat")) is not None
    for s in range(4):
        w.set_tone(s, 15)
    assert w.load() == 1 and w.status()["lastLoad"] == 1 and {s: w.tone(s) for s in range(4)} == tones


def test_the_other_folders_file_is_set_aside_at_a_save(built):
    """Codex (PR #319): both layouts hold the slot's file (an older patch wrote after the move). The game's rotation
    takes the one routed to with its save; the other layout's copy is set aside too (never deleted), so no later load
    routes to it and gives an earlier family's tones to a new family."""
    from skin_scenarios import SKIN_DIR
    w = family(built)
    assert w.load() == 1
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    first = w.fs.read(f"{SKIN_DIR}\\Virtual Families1.ldw.dat")                # the older layout
    folder = w.own_folder("Skin Tones", 1)
    own = f"{folder}\\Virtual Families1.ldw.dat"
    w.fs.write(own, first)                                                      # the save's own place too, written last
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.fs.read(f"{SKIN_DIR}\\Virtual Families1.ldw.dat") is None
    assert w.fs.read(f"{SKIN_DIR}\\Virtual Families1.ldw.unreadable-1.dat") == first, "moved aside, never deleted"
    mine = w.fs.read(own)
    assert st.read(mine) is not None and gen.sidecar_key(mine) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))


def test_a_link_at_the_saves_own_kind_folder_keeps_the_older_place(built):
    from skin_scenarios import SKIN_DIR
    w = family(built)
    folder = w.own_folder("Skin Tones", 1)
    seams = w.route_seams()
    seams.link(folder)
    w.load()
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.fs.read(f"{SKIN_DIR}\\Virtual Families1.ldw.dat") is not None
    assert w.fs.read(f"{folder}\\Virtual Families1.ldw.dat") is None
    from route_seams import link_line
    # the save's file and its older copy (the game's rotation): each written in the older place, each logged
    assert seams.notes == [link_line(folder, f"{SKIN_DIR}\\Virtual Families1.ldw.dat"),
                           link_line(folder, f"{SKIN_DIR}\\Virtual Families21.ldw.dat")]


def test_a_backup_routed_to_the_older_place_gets_its_folder(built):
    """The older copy's file in the save's own Skin Tones folder is a link, so that copy is routed to the older layout,
    whose Skin Tones folder is not there yet: the game's rotation still takes the file to it (the folder is made), and
    the save's own file is never replaced before it has gone with its save."""
    from skin_scenarios import SKIN_DIR
    w = family(built)
    folder = w.own_folder("Skin Tones", 1)
    assert w.load() == 1
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    own, own_copy = f"{folder}\\Virtual Families1.ldw.dat", f"{folder}\\Virtual Families21.ldw.dat"
    first = w.fs.read(own)
    assert first is not None and w.fs.read(own_copy) is not None
    w.route_seams().link(own_copy)
    assert w.fs.key(SKIN_DIR) not in w.fs.dirs
    from route_seams import watch_moves
    moves = watch_moves(w.e, w.fs)
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    # the game's rotation: the save's own file went with its save to the older copy's place (Save(21) writes that
    # copy's own file again afterwards)
    assert (w.fs.key(own), w.fs.key(f"{SKIN_DIR}\\Virtual Families21.ldw.dat"), 1) in moves
    assert st.read(w.fs.read(f"{SKIN_DIR}\\Virtual Families21.ldw.dat")) is not None   # the older place
    mine = w.fs.read(own)
    assert st.read(mine) is not None and gen.sidecar_key(mine) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))


def test_a_helper_file_that_is_a_link_is_never_written_through(built):
    """The file's ".tmp" in the save's own Skin Tones folder is a junction (vf1_route_helper): the file is still
    written in the save's own place, its temporary file in the older place, never opened through the link, and logged
    in the Python writer's words."""
    from route_seams import helper_line, helper_link
    from skin_scenarios import SKIN_DIR
    w = family(built)
    folder = w.own_folder("Skin Tones", 1)
    seams = w.route_seams()
    own_tmp, created = helper_link(seams, w.fs.mkdirs, f"{folder}\\Virtual Families1.ldw.dat")
    w.load()
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.fs.read(f"{folder}\\Virtual Families1.ldw.dat") is not None
    assert w.fs.read(f"{SKIN_DIR}\\Virtual Families1.ldw.dat") is None
    assert w.fs.key(own_tmp) not in {w.fs.key(p) for p in created}
    assert w.fs.read(f"{SKIN_DIR}\\Virtual Families1.ldw.dat.tmp") is None
    assert seams.notes == [helper_line(own_tmp, f"{SKIN_DIR}\\Virtual Families1.ldw.dat")]


def test_another_familys_file_is_not_used(built):
    w = family(built)
    w.load()
    w.save_game()
    other = st.read(w.sidecar())
    w.reset_tree()
    w.start_family(5, "Zed", 0, 40)
    w.fs.files[w.fs.key(st_save(w, 1))] = b"another save"
    assert w.load() == 1 and w.status()["lastLoad"] == 4      # foreign and another family: random tones afresh
    assert other is not None


# ----------------------------------------------------------------- a deep save folder (native/common/long_path.h)
def test_a_deep_save_folder_routes_the_tones_file_to_the_older_layout(built):
    """save_route.h rule 1: a save's own place is used only when its length plus 32 is under 260. In a folder this deep
    there is no room, so the router uses the older layout: the tones file lands there, never in the save's own Skin
    Tones folder, and round-trips (written, its tones given back at the next load)."""
    from history_scenarios import SAVE_DIR
    from kids_emu import deep_folder
    w = family(built, save_dir=deep_folder(SAVE_DIR))
    own_dir = f"{w.save_dir}\\Virtual Families 1 Patcher\\Save 1\\Data\\Skin Tones"   # the player's move made it
    w.fs.mkdirs(own_dir)
    own = f"{own_dir}\\Virtual Families1.ldw.dat"
    older = f"{w.sidecar_path(1, 'Skin Tones').rsplit(chr(92), 1)[0]}\\Virtual Families1.ldw.dat"
    assert w.load() == 1
    tones = {s: w.tone(s) for s in range(4)}
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.fs.read(own) is None, "written in the save's own folder although it has no room there"
    mine = w.fs.read(older)
    assert st.read(mine) is not None and gen.sidecar_key(mine) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))
    for s in range(4):
        w.set_tone(s, 15)
    assert w.load() == 1 and w.status()["lastLoad"] == 1 and {s: w.tone(s) for s in range(4)} == tones
    assert not w.e.too_long, w.e.too_long


def test_a_deep_save_folder_keeps_the_tones_file(built):
    """A save folder so deep (about 205 characters) that the game's save paths stay under MAX_PATH but the tones
    file, its temporary file, its backup's and its set-aside name are past it (260): each is written, rotated with the
    save, read back and set aside by its long form (native/common/long_path.h), exactly as in a short folder. So deep
    a folder has no room for the save's own place (save_route.h rule 1), so the files are in the older layout. Before it the ANSI calls failed there (Windows' own answer,
    ERROR_FILENAME_EXCED_RANGE): no tones file was written and every tone was rolled again at the next load."""
    from history_scenarios import SAVE_DIR
    from kids_emu import deep_folder
    w = family(built, save_dir=deep_folder(SAVE_DIR))
    folder = w.sidecar_path(1, "Skin Tones").rsplit("\\", 1)[0]
    path, copy = (f"{folder}\\Virtual Families{n}.ldw.dat" for n in (1, 21))
    assert len(w.save_path(21)) < 260 < len(path), (len(w.save_path(21)), len(path))
    assert w.load() == 1
    tones = {s: w.tone(s) for s in range(4)}
    assert w.save_game() == 1 and w.status()["lastSave"] == 1
    assert w.save_game() == 1 and w.status()["lastSave"] == 1            # the first file goes with its save to 21
    mine = w.fs.read(path)
    assert st.read(mine) is not None and gen.sidecar_key(mine) == (gen.fnv1a64(w.save_bytes()), len(w.save_bytes()))
    older = w.fs.read(copy)
    assert st.read(older) is not None and gen.sidecar_key(older) == (gen.fnv1a64(w.save_bytes(21)),
                                                                     len(w.save_bytes(21)))
    for s in range(4):                                                     # the session forgets; the file gives back
        w.set_tone(s, 15)
    assert w.load() == 1 and w.status()["lastLoad"] == 1 and {s: w.tone(s) for s in range(4)} == tones
    damaged = bytearray(mine)
    damaged[60] ^= 0xFF
    w.fs.write(path, bytes(damaged))
    assert w.load() == 1 and w.status()["lastLoad"] == 5
    assert w.fs.read(path.replace(".ldw.dat", ".ldw.unreadable-1.dat")) == bytes(damaged), "set aside, never deleted"
    assert not w.e.too_long, w.e.too_long                     # no ANSI call was ever given a path past its limit
    assert ("MoveFileExW", path + ".tmp", path) in w.e.long_calls, w.e.long_calls


def test_a_tones_file_that_cannot_be_written_is_logged_with_the_windows_error(built):
    """Nothing fails silently: a tones file that cannot be written is logged in vf1skin.log with its whole path, past
    MAX_PATH too, and Windows' own error; the save is kept."""
    from history_scenarios import SAVE_DIR
    from kids_emu import deep_folder
    w = family(built, save_dir=deep_folder(SAVE_DIR))
    lines = w.capture_log("vf1skin.log")
    path = w.sidecar_path(1, "Skin Tones")
    w.fs.locked.add(w.fs.key(path + ".tmp"))                  # another program holds its temporary file
    assert w.load() == 1 and w.save_game() == 1 and w.save_bytes() is not None and w.sidecar() is None
    assert f'slot 1: the skin tones\' file "{path}" could not be written (Windows error 32)\r\n' in lines, lines


def test_every_tone_path_reads_the_newest_shipped_masks():
    """The owner (2026-12-04): "Use the newest masks for everything even picture studio". The DLL reads only "Skin
    Masks\\<sheet>" beside itself (the installed payload/SkinMasks); the preview, Picture Studio and the Picture Maker
    read payload/SkinMasks through vf1_skin_art (MASKS, read_mask). No patcher module reads a workbench or an older
    painted layer: only tools/vf1_skin_masks.py, which makes the masks, does."""
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    assert 'Append(path, MAX_PATH, Folder, L"Skin Masks\\\\", info.file);' in cpp
    import vf1_skin_art as art
    assert art.MASKS == ROOT / "patcher" / "payload" / "SkinMasks"
    for path in sorted((ROOT / "patcher").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "Skin Tones Workbench" not in text and "SKIN_WORKBENCH" not in text and "Skin mask.png" not in text,             path.name
        if path.name != "vf1_skin_art.py":
            assert "SkinMasks" not in text and "read_mask(" not in text.replace("skin.read_mask(", ""), path.name


def test_the_birth_record_names_the_babys_skin_tone():
    """The Virtual Villagers patcher's Birth record line "Skin tone: <tone>" (its BIRTH_LINE): vf1logs.dll asks
    vf1skin.dll (already loaded by vf1fun when Skin Tones is on; never loaded by vf1logs) for the newborn's tone,
    rolled at the conception, and writes it under the child's Body line; nothing when Skin Tones is not in the game."""
    logs = (ROOT / "native" / "vf1logs" / "vf1logs.cpp").read_text(encoding="utf-8")
    assert 'GetModuleHandleW(L"vf1skin.dll")' in logs and '"VF1Skin_Get"' in logs and 'LoadLibraryW(L"vf1skin' not in logs
    body = logs[logs.index("static void OnBirths(int mother) {"):]
    assert body.index('.S("    Body: ").I(c.body).NL();') < body.index(
        'if (int tone = BabySkinTone(born[i])) Field(t, "    ", "Skin tone", SkinToneName(tone));') < body.index(
        't.S("  Mother: ")')
    assert '"Default/Base Game"' in logs and "Game's own" not in logs
