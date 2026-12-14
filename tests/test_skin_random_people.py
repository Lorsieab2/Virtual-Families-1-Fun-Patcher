"""Skin Tones: random new people get a random tone, and Twins and triplets' three sliders (the owner, 2026-12-07/08;
docs/SKIN_TONES.md, "Random new people" and "Twins and triplets").

"when rolling random villagers, skin tones should be randomly picked too" -- "same for: random adoptions (all ways,
events, buying it in the cheat menu etc!!!!)" -- "and marriage propsals too" -- "twins and triplets can get either the
same skin tone, inherit from parents or random skin tone ... PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME
0-100" -- "use the same defaults as vv".

The shipped vf1skin.dll runs under emulation with the vanilla executable (tests/skin_scenarios.py): every route reaches
SpawnSpecificPeep's wrapper 0x48BC60 the way the game reaches it (each scene's own call instruction, the REAL Little
Visitor events, vf1fun's own call), and the REAL wrapper then calls the twelve-argument function (Revive's stand-in:
every candidate is "Fresh", head 40, body 41, in the first free slot, so a re-roll is the same name in the same slot).
The DLL's random numbers are its own, seeded from the clock, which the harness fixes: every run draws the same.
The log lines are the shipped vf1logs.dll's, under the Family History harness with vf1skin.dll's exports stood in for.
"""
from __future__ import annotations

import struct
import subprocess
import sys

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

from conftest import ROOT  # noqa: E402
import vf1_skin_tones as st  # noqa: E402
from test_family_history import _env, need_toolchain, vanilla_exe  # noqa: E402
from test_skin_tones import built, family, fresh_pregnancy, world  # noqa: E402,F401

sys.path.insert(0, str(ROOT / "patcher"))
import vf1_patcher as vp  # noqa: E402

INVALID = 0xFFFFFFFF
SPAWN_PEEP = 0x48BC60
SPAWN_FULL = 0x48B2E0
# Every E8 to the wrapper in the vanilla executable: the routes that make a random new person.
GAME_ROUTES = {0x4365A7: "CAdoptionScene::GeneratePeepCandidate (the Adoption certificate, Try Again)",
               0x43845F: "CDatingScene::GeneratePeepCandidate (the marriage proposal's suitor, Reject)",
               0x418812: "CEventTheLittleVisitor1::ImpactGame (adopt the child)",
               0x4188C2: "CEventTheLittleVisitor2::ImpactGame (adopt the child)",
               0x44CAE6: "CIntroPage2::Enter (the title screen's background family)"}


# ===================================================================== the pin and the routes, from the executable
def _calls_to(image: bytes, base: int, text_lo: int, text_hi: int, target: int) -> list[int]:
    out = []
    for off in range(text_lo, text_hi - 5):
        if image[off] == 0xE8 and base + off + 5 + struct.unpack_from("<i", image, off + 1)[0] == target:
            out.append(base + off)
    return out


def test_the_wrapper_is_pinned_exactly_once_and_its_callers_are_every_route():
    import pefile
    exe = vanilla_exe()
    pe = pefile.PE(str(exe))
    base = pe.OPTIONAL_HEADER.ImageBase
    image = pe.get_memory_mapped_image()
    text = next(s for s in pe.sections if s.Name.startswith(b".text"))
    header = (ROOT / "native" / "vf1skin" / "skin_spawn.h").read_text(encoding="utf-8")
    raw = header[header.index("SKIN_SPAWN_PEEP_BYTES[SKIN_SPAWN_PEEP_LEN] = {"):]
    raw = raw[raw.index("{") + 1:raw.index("};")]
    pin = bytes(int(tok, 16) for tok in __import__("re").findall(r"0x([0-9A-Fa-f]{2})\b", raw))
    assert len(pin) == 41 and pin[0x21] == 0xE8
    # the pin, its call's displacement a wildcard, matches the vanilla wrapper and nowhere else
    hits = []
    lo, hi = text.VirtualAddress, text.VirtualAddress + text.Misc_VirtualSize
    for off in range(lo, hi - len(pin)):
        if image[off] != pin[0]:
            continue
        if all(image[off + k] == pin[k] for k in range(len(pin)) if not 0x22 <= k < 0x26):
            hits.append(base + off)
    assert hits == [SPAWN_PEEP]
    assert SPAWN_PEEP + 0x26 + struct.unpack_from("<i", image, SPAWN_PEEP - base + 0x22)[0] == SPAWN_FULL
    # every caller of the wrapper is one of the routes; the twelve-argument function's own callers are the conception
    # (the first baby) and the wrapper only: babies are never random people
    assert set(_calls_to(image, base, lo, hi, SPAWN_PEEP)) == set(GAME_ROUTES)
    assert set(_calls_to(image, base, lo, hi, SPAWN_FULL)) == {0x486627, 0x48BC81}


def test_vf1funs_own_routes_go_through_the_wrapper():
    """vf1fun.dll's adoptions call the wrapper itself: Adopt Outside Child (the Family page's two "Spawn outside child
    in house" buttons) and the store's Adoption Services, which is Adopt Outside Child; the same-sex proposal's
    CandidateSpawnWrapper calls it too. Spawn Child (a child of the couple) calls the twelve-argument function with the
    parents' names, so its child inherits (CoupleTones)."""
    family = (ROOT / "native" / "vf1fun" / "family.inc").read_text(encoding="utf-8")
    services = (ROOT / "native" / "vf1fun" / "services.inc").read_text(encoding="utf-8")
    page = (ROOT / "native" / "vf1fun" / "family_page.inc").read_text(encoding="utf-8")
    assert "static const Spawn3Fn SpawnPeep = (Spawn3Fn)0x48BC60;" in family
    adopt = family[family.index("static const wchar_t *AdoptOutsideChild("):]
    assert "SpawnPeep(VillagerManager, 1, gender, years * 20)" in adopt[:adopt.index("\n}\n")]
    wrapper = family[family.index("static int __fastcall CandidateSpawnWrapper("):]
    # Marriage candidates (owner item #11): the gender is the family's choice, the call the same wrapper
    assert "return SpawnPeep(m, voice, CandidateGender(gender), age);" in wrapper[:wrapper.index("\n}\n")]
    spawn_child = family[family.index("static const wchar_t *SpawnChild("):]
    assert "SpawnPeepFull(VillagerManager, -1, gender" in spawn_child[:spawn_child.index("\n}\n")]
    assert "case SV_ADOPTION: return AdoptOutsideChild(" in services
    assert "AdoptOutsideChild(id == ID_FA_ADOPT_GIRL ? 1 : 0" in page


# ===================================================================== every route, under emulation
def _name(w, slot):
    return w.e.read(w.villager(slot) + 0x2A44, 25).split(b"\0", 1)[0].decode("latin-1")


def _check_new(w, slot, before):
    t = w.tone(slot)
    assert t is not None and st.is_tone(t[0]) and t[0] == t[1], t           # a tone, which is also the birth tone
    assert w.status()["newPeople"] == before + 1
    return t[0]


@pytest.mark.parametrize("route", ["adopt_candidate", "date_candidate", "intro"])
def test_each_scenes_candidate_gets_a_tone_at_once(built, route):
    w = family(built)
    w.load()
    assert w.status()["spawnHooked"] == 1
    slot = w.candidate(route)
    assert slot >= 4 and _name(w, slot) == "Fresh"
    _check_new(w, slot, 0)


@pytest.mark.parametrize("which", [1, 2])
def test_the_little_visitors_adopted_child_gets_a_tone(built, which):
    """Random Events 49 and 50, choice A: the event's own ImpactGame makes the child (its SpawnPeep call) and puts it
    in the Family Tree; the child has a tone, kept on the tree."""
    w = family(built)
    w.load()
    slot = w.little_visitor(which)
    assert slot >= 4 and _name(w, slot) == "Fresh"
    tone = _check_new(w, slot, 0)
    assert w.save_game() == 1                                          # the tree keeps them, with their tone
    import vf1_skin_tones as tones_file
    kept = {p.slot: p.tone for p in tones_file.read(w.sidecar()).people}
    assert kept[slot] == tone


def test_vf1funs_adopt_outside_child_and_adoption_services_get_a_tone(built):
    w = family(built)
    w.load()
    slot = w.spawn_peep(gender=1, years=3)
    _check_new(w, slot, 0)


def test_with_skin_tones_off_nobody_gets_a_tone(built):
    w = family(built, setting=0)
    assert w.installed == 0 and w.status()["spawnHooked"] == 0
    assert w.e.read(SPAWN_PEEP, 8) == w.exe.read(SPAWN_PEEP, 8)          # the wrapper is the game's own
    for route in ("adopt_candidate", "date_candidate", "intro"):
        slot = w.candidate(route)
        assert slot >= 0 and w.tone(slot) is None
    slot = w.spawn_peep()
    assert slot >= 0 and w.tone(slot) is None
    for which in (1, 2):
        slot = w.little_visitor(which)
        assert slot >= 0 and w.tone(slot) is None
    assert all(w.tone(s) is None for s in range(30))


@pytest.mark.parametrize("route", ["adopt_candidate", "date_candidate"])
def test_try_again_and_reject_roll_the_tone_again(built, route):
    """The scene hides its candidate and makes another: the same name ("Fresh"), sex, head and body in the same slot.
    Each one is a NEW person with a NEW roll (before, the slot's kept entry matched by name and the tone never
    changed), and the portrait (its draw asks ToneForVillager) shows it at once."""
    w = family(built)
    w.load()
    slot = w.candidate(route)
    tones = [w.tone(slot)[0]]
    for _ in range(44):
        again = w.candidate(route, previous=slot)
        assert again == slot and _name(w, slot) == "Fresh"
        tones.append(w.tone(slot)[0])
    changes = sum(1 for a, b in zip(tones, tones[1:]) if a != b)
    assert changes >= 30 and len(set(tones)) >= 9, tones              # 10 in 11 re-rolls differ, about 40 of 44
    assert w.status()["newPeople"] == 45


def test_the_portrait_asks_the_same_person_the_spawn_toned():
    """The certificate's and the proposal's portrait (0x486B60) is drawn in ToneForVillager's tone, which is the
    slot's Person -- the entry NewPerson made at the spawn -- so it shows the rolled tone straight away (the draw
    itself is tests/test_skin_tone_draw.py's)."""
    skin = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    portrait = skin[skin.index("static __declspec(naked) void PortraitHook() {"):]
    assert "call ToneForVillager" in portrait[:portrait.index("\n}\n")]
    assert "return Drawn(Person(slot));" in skin
    assert "if (slot >= 0 && Exists(slot)) return ToneForSlot(slot);" in skin   # a record in the house: its Person
    hook = skin[skin.index("static int __fastcall SpawnHook("):]
    assert "NewPerson(slot);" in hook[:hook.index("\n}\n")]


@pytest.mark.parametrize("route", ["adopt_candidate", "date_candidate"])
def test_the_typed_name_and_a_last_name_keep_the_tone(built, route):
    """Adopt (0x436845) and Marry (0x4382B7) strncpy the typed name straight into the candidate; vf1last.dll writes a
    last name. The same person: their tone stays, and it is saved under their new name."""
    w = family(built)
    w.load()
    slot = w.candidate(route)
    for _ in range(3):
        slot = w.candidate(route, previous=slot)
    rolled = w.tone(slot)
    w.type_name(slot, "Robin")
    assert w.tone(slot) == rolled
    w.type_name(slot, "Robin Hunter")
    assert w.tone(slot) == rolled
    assert w.status()["newPeople"] == 4


def test_someone_else_in_the_slot_is_not_taken_for_the_candidate(built):
    """A different person later in a rejected candidate's slot (another look) is a newcomer of their own."""
    w = family(built)
    w.load()
    slot = w.candidate("adopt_candidate")
    w.e.write(w.villager(slot) + 0x13574, b"\0")
    w.set_villager(slot, "Other", 0, years=30, head=12, body=13)
    t = w.tone(slot)
    assert t is not None and st.is_tone(t[0])
    assert w.status()["newPeople"] == 1


def test_a_preferred_tone_goes_to_about_four_in_five_random_new_people(built):
    w = family(built, preferred=6)
    w.load()
    slot = w.candidate("adopt_candidate")
    got = [w.tone(slot)[0]]
    for _ in range(399):
        slot = w.candidate("adopt_candidate", previous=slot)
        got.append(w.tone(slot)[0])
    share = got.count(6) / len(got)
    assert 0.74 <= share <= 0.86, share                               # 4 in 5
    others = [t for t in got if t != 6]
    assert len(set(others)) >= 8 and all(st.is_tone(t) for t in others)   # the rest: the other ten


def test_no_preference_is_uniform_over_the_eleven(built):
    w = family(built)
    w.load()
    slot = w.candidate("date_candidate")
    got = [w.tone(slot)[0]]
    for _ in range(329):
        slot = w.candidate("date_candidate", previous=slot)
        got.append(w.tone(slot)[0])
    counts = {t: got.count(t) for t in (15, *range(1, 11))}
    assert all(15 <= c <= 45 for c in counts.values()), counts         # 30 each expected


def test_a_born_baby_still_inherits(built):
    """Random new people are made by the wrapper only; a baby (Impregnate's own twelve-argument spawn) inherits."""
    w = family(built, preferred=6)
    w.load()
    w.set_tone(0, 1)
    w.set_tone(1, 1)
    got = []
    for _ in range(20):
        fresh_pregnancy(w)
        assert w.conceive(rolls=[99, 99, 0], names=["Kit"]) == 1
        got.append(w.tone(w.e.r32(w.state + 0x1B120))[0])
    assert w.status()["newPeople"] == 0
    assert sum(1 for t in got if t in (15, 1, 2)) >= 17 and got.count(6) <= 2, got


# ===================================================================== Twins and triplets
def _births(w, trials, rolls, names):
    """`trials` multiple births: each one's babies' tones and its outcome (VF1Skin_TwinsOutcome)."""
    out = []
    for trial in range(trials):
        w.set_tone(0, st.tone_at(1 + trial % 11))
        w.set_tone(1, st.tone_at(1 + (trial * 5) % 11))
        fresh_pregnancy(w)
        assert w.conceive(rolls=rolls, names=list(names)) == 1
        babies = [s for s in (w.e.r32(w.state + 0x1B120 + 4 * k) for k in range(3)) if s != INVALID]
        assert len(babies) == len(names)
        outcomes = {w.twins_outcome(s) for s in babies}
        assert len(outcomes) == 1                                       # one outcome for the whole birth
        out.append((outcomes.pop(), [w.tone(s)[0] for s in babies]))
    return out


def test_the_sliders_weigh_each_births_outcome(built):
    w = family(built, twins=(20, 30, 50))
    s = w.status()
    assert (s["twinsSame"], s["twinsInherit"], s["twinsRandom"]) == (20, 30, 50)
    w.load()
    got = _births(w, 200, [0, 99], ["Kit", "Kat"])
    share = {k: sum(1 for o, _t in got if o == k) / len(got) for k in (1, 2, 3)}
    assert abs(share[1] - 0.2) <= 0.08 and abs(share[2] - 0.3) <= 0.08 and abs(share[3] - 0.5) <= 0.08, share
    assert all(len(set(tones)) == 1 for o, tones in got if o == 1)     # Same tone: the twin copies the first
    differ = [len(set(tones)) > 1 for o, tones in got if o == 3]
    assert sum(differ) >= 0.75 * len(differ)                            # Each random: mostly different
    assert w.status()["multiples"] == 200


def test_owners_defaults_give_each_outcome_a_third(built):
    w = family(built, twins=(100, 100, 100))
    w.load()
    got = _births(w, 150, [0, 99], ["Kit", "Kat"])
    share = {k: sum(1 for o, _t in got if o == k) / len(got) for k in (1, 2, 3)}
    assert all(abs(v - 1 / 3) <= 0.1 for v in share.values()), share


def test_triplets_roll_once_per_birth(built):
    w = family(built, twins=(0, 0, 100))
    w.load()
    got = _births(w, 20, [0, 0], ["Kit", "Kat", "Kip"])
    assert all(o == 3 for o, _t in got)
    assert sum(1 for _o, tones in got if len(set(tones)) > 1) >= 17


def test_each_inherits_rolls_the_head_rule_for_each_baby(built):
    w = family(built, twins=(0, 100, 0))
    w.load()
    w.set_tone(0, 10)
    w.set_tone(1, 10)
    tones = []
    for _ in range(40):
        fresh_pregnancy(w)
        assert w.conceive(rolls=[0, 99], names=["Kit", "Kat"]) == 1
        babies = [s for s in (w.e.r32(w.state + 0x1B120 + 4 * k) for k in range(3)) if s != INVALID]
        assert {w.twins_outcome(s) for s in babies} == {2}
        tones.append([w.tone(s)[0] for s in babies])
    flat = [t for pair in tones for t in pair]
    assert sum(1 for t in flat if t in (9, 10)) >= 0.85 * len(flat)   # two Ebony parents: Dark or Ebony, 5% any
    assert any(a != b for a, b in tones)                               # each its own roll


@pytest.mark.parametrize("twins,outcome", [((0, 0, 100), 3), ((0, 100, 0), 2), ((100, 0, 0), 1)])
def test_the_outcome_outlives_a_save_and_load_until_the_birth(built, twins, outcome):
    """The owner's rule, everything is logged: twins conceived in an earlier session still have their outcome for the
    Birth record. The file keeps it in the top bits of each unborn baby's birth byte; the tone itself is unchanged."""
    w = family(built, twins=twins)
    w.load()
    fresh_pregnancy(w)
    assert w.conceive(rolls=[0, 99], names=["Kit", "Kat"]) == 1
    babies = [s for s in (w.e.r32(w.state + 0x1B120 + 4 * k) for k in range(3)) if s != INVALID]
    tones = [w.tone(s) for s in babies]
    assert w.save_game() == 1
    raw = w.sidecar()
    people = st.read(raw)
    assert people is not None                                          # the tools still read the file
    count = struct.unpack_from("<I", raw, 48)[0]
    bits = {}
    for i in range(count):
        e = raw[st.HEADER + i * st.ENTRY:st.HEADER + (i + 1) * st.ENTRY]
        bits[struct.unpack_from("<i", e, 0)[0]] = e[35] >> 4
    assert [bits[s] for s in babies] == [outcome] * len(babies)
    assert all(v == 0 for s, v in bits.items() if s not in babies)     # nobody else carries any
    by_slot = {p.slot: p for p in people.people}
    assert [(by_slot[s].tone, by_slot[s].birth) for s in babies] == [t for t in tones]
    # a later session: the load starts from nothing in memory (ClearEntries), only the file
    assert w.load() == 1
    assert [w.twins_outcome(s) for s in babies] == [outcome] * len(babies)
    assert [w.tone(s) for s in babies] == tones                        # the birth tone is the tone, not the bits
    # born: the next file no longer carries the outcome (the Birth record has named it)
    for s in babies:
        w.e.write(w.villager(s) + 0x13574, b"\x01")
    assert w.save_game() == 1
    raw = w.sidecar()
    count = struct.unpack_from("<I", raw, 48)[0]
    assert all(raw[st.HEADER + i * st.ENTRY + 35] >> 4 == 0 for i in range(count))


def test_the_file_refuses_an_outcome_that_is_not_one_of_the_three(built):
    w = family(built, twins=(0, 0, 100))
    w.load()
    w.set_tone(3, 4)
    assert w.save_game() == 1
    raw = bytearray(w.sidecar())
    raw[st.HEADER + 35] |= 4 << 4
    raw[-8:] = struct.pack("<Q", st.fnv1a64(bytes(raw[:-8])))
    assert st.read(bytes(raw)) is None


def test_all_three_at_zero_is_same_tone(built):
    w = family(built, twins=(0, 0, 0))
    w.load()
    got = _births(w, 20, [0, 99], ["Kit", "Kat"])
    assert all(o == 1 and len(set(tones)) == 1 for o, tones in got)


def test_the_defaults_are_same_tone_and_a_single_baby_has_no_outcome(built):
    w = family(built)                                                  # nothing written: 100 / 0 / 0
    s = w.status()
    assert (s["twinsSame"], s["twinsInherit"], s["twinsRandom"]) == (100, 0, 0)
    w.load()
    got = _births(w, 10, [0, 99], ["Kit", "Kat"])
    assert all(o == 1 and len(set(tones)) == 1 for o, tones in got)
    fresh_pregnancy(w)
    assert w.conceive(rolls=[99, 99, 0], names=["Kit"]) == 1
    assert w.twins_outcome(w.e.r32(w.state + 0x1B120)) == 0


@pytest.mark.parametrize("written,kept", [((5, 200, 40), (5, 0, 40)), ((101, -1, 100), (100, 0, 100)),
                                          ((0, 0, 0), (0, 0, 0))])
def test_the_sliders_are_read_and_held_to_100(built, written, kept):
    w = world(built, twins=written)
    s = w.status()
    assert w.installed == 1 and (s["twinsSame"], s["twinsInherit"], s["twinsRandom"]) == kept


# ===================================================================== the patcher's settings.ini
def test_settings_ini_round_trip_and_checks():
    data = vp.with_skin_tone_preference(b"", 0, 50, (100, 100, 100))
    assert vp.read_ini_section(data, "SkinTones") == {"PreferredTone": "0", "RandomInheritance": "50",
                                                      "TwinsSame": "100", "TwinsInherit": "100", "TwinsRandom": "100"}
    assert vp.skin_tone_twins(data) == (100, 100, 100)
    assert vp.skin_tone_twins(None) == vp.SKIN_TONE_TWINS_DEFAULT == (100, 0, 0)
    assert vp.SKIN_TONE_TWINS_OWNERS_DEFAULT == (100, 100, 100)
    assert vp.skin_tone_twins(vp.with_skin_tone_preference(b"", None, None, (0, 35, 5))) == (0, 35, 5)
    kept = vp.with_skin_tone_preference(data, 4, None, None)
    assert vp.skin_tone_twins(kept) == (100, 100, 100)                 # None: kept as it is
    for bad in ((101, 0, 0), (0, -5, 0), (0, 0)):
        with pytest.raises(vp.PatchError):
            vp.with_skin_tone_preference(b"", None, None, bad)
    assert vp.skin_tone_twins(b"[SkinTones]\r\nTwinsSame=x\r\nTwinsInherit=300\r\nTwinsRandom=20\r\n") == (100, 0, 20)


# ===================================================================== the Family History log's lines
@pytest.fixture(scope="module")
def logs_built(tmp_path_factory):
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("logs_build_random_people")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_logs.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"exe": exe, "dll": out / "vf1logs.dll"}


def _logs_world(logs_built, tones, twins=None):
    """The Family History harness with vf1skin.dll's two exports stood in for: VF1Skin_Get (slot -> tone) and
    VF1Skin_TwinsOutcome (slot -> outcome)."""
    from history_scenarios import HistoryWorld

    def skin(w):
        w.e.modules["vf1skin.dll"] = 0x6C000000

        def get(emu):
            slot, tone, birth = emu.arg(0), emu.arg(1), emu.arg(2)
            slot = slot - (1 << 32) if slot & 0x80000000 else slot
            if slot not in tones:
                return 0, 0
            emu.w32(tone, tones[slot])
            emu.w32(birth, tones[slot])
            return 1, 0
        w.e.dyn_procs["VF1Skin_Get"] = get
        w.e.dyn_procs["VF1Skin_TwinsOutcome"] = lambda emu: ((twins or {}).get(emu.arg(0), 0), 0)
    w = HistoryWorld(logs_built["exe"], logs_built["dll"], before_install=skin)
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    return w


def _record(w, heading):
    hits = [r for r in w.records() if r.split("\n", 1)[0].split("] ", 1)[1] == heading]
    assert len(hits) == 1, (heading, w.headings())
    return hits[0]


def test_the_marriage_record_names_the_spouses_tone(logs_built):
    w = _logs_world(logs_built, {0: 3, 1: 8})
    assert w.marry(0, 1) == 1
    assert "  Married: Bob\n    Age: 27\n    Sex: Male\n    Head: 7\n    Body: 8\n    Skin tone: Deep brown\n" in \
        _record(w, "Marriage 1")


def test_arrival_records_name_the_tone(logs_built):
    w = _logs_world(logs_built, {0: 3, 1: 8, 5: 15, 6: 2})
    w.marry(0, 1)
    w.mother, w.father = 0, 1
    w.set_villager(5, "Lil", 1, years=5, career=-1)
    w.event(4, 5)                                                      # Adopt Outside Child / Adoption Services
    w.set_villager(6, "Max", 0, years=7, career=-1)
    w.event(3, 6, 0, 1)                                                # Spawn Child
    assert "  Name: Lil\n  Age at arrival: 5\n  Sex: Female\n  Head: 3\n  Body: 4\n  Skin tone: Default/Base Game\n" \
        "  How: Adopted (Adopt Outside Child)\n" in _record(w, "Arrived 1")
    assert "  Skin tone: Fair\n  How: Spawn Child\n" in _record(w, "Arrived 2")


def test_the_little_visitors_arrival_names_the_tone(logs_built):
    w = _logs_world(logs_built, {0: 3, 1: 8, **{s: 6 for s in range(2, 30)}})
    w.marry(0, 1)
    w.mother, w.father = 0, 1
    w.visitor_names.append("Wren")
    assert w.pop_up(49) == [49]
    assert "  Skin tone: Warm brown\n  How: Adopted (Popup Event: The Little Visitor)\n" in _record(w, "Arrived 1")


def test_a_founders_generation_record_names_the_tone():
    """OnGeneration: a founder and Adopt New Person are someone new (their Skin tone line); an heir is not."""
    logs = (ROOT / "native" / "vf1logs" / "vf1logs.cpp").read_text(encoding="utf-8")
    gen = logs[logs.index("static void OnGeneration("):]
    gen = gen[:gen.index("\n}\n")]
    assert gen.index('Self(t, p, "Age");') < gen.index('if (before == 0 || peep < 0) SkinLine(t, "  ", p.slot);') < \
        gen.index('Field(t, "  ", "How", how);')


def test_without_skin_tones_no_line(logs_built):
    w = _logs_world(logs_built, {})
    w.marry(0, 1)
    assert "Skin tone" not in _record(w, "Marriage 1")


@pytest.mark.parametrize("outcome,words", [(1, "Same tone"), (2, "Each inherits from the parents"),
                                           (3, "Each random")])
def test_the_birth_record_names_the_twins_outcome(logs_built, outcome, words):
    w = _logs_world(logs_built, {}, twins={s: outcome for s in range(30)})
    w.marry(0, 1)
    w.mother, w.father = 0, 1
    w.conceive(rolls=[0, 99], names=["Cid", "Dee"])
    w.physiology()
    for k in (1, 2):
        assert f"  Born as: Twin\n  Twins and triplets skin tone: {words}\n  Generation: 1" in _record(w, f"Birth {k}")


def test_a_single_birth_has_no_twins_line(logs_built):
    w = _logs_world(logs_built, {}, twins={s: 1 for s in range(30)})
    w.marry(0, 1)
    w.mother, w.father = 0, 1
    w.conceive(rolls=[99, 99], names=["Cid"])
    w.physiology()
    assert "Twins and triplets" not in _record(w, "Birth 1")


def test_asking_the_tone_never_writes_a_first_seen_record_over_the_one_being_built():
    """SkinLine asks vf1skin.dll inside a record; vf1skin.dll's Newcomer may then tell the log of a first tone
    (EV_FIRST_TONE): ignored while asking, so the record being built (one static buffer) is never written over."""
    logs = (ROOT / "native" / "vf1logs" / "vf1logs.cpp").read_text(encoding="utf-8")
    event = logs[logs.index("extern \"C\" __declspec(dllexport) void __cdecl VF1Logs_Event("):]
    assert event.index("if (kind == EV_FIRST_TONE && gAskingSkin) return;") < event.index("t.Init(Body")
    skin = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    new_person = skin[skin.index("static void NewPerson(int slot) {"):]
    assert "VF1Logs_Event" not in new_person[:new_person.index("\n}\n")]     # the arrival record names it
