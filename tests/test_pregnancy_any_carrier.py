"""Owner items #8 and #9, step 0: a pregnancy for any couple, and a man who carries the baby (docs/PREGNANCY_ANY_CARRIER.md).

Research and tests only: nothing here changes the game or the patcher. The vanilla executable (VF1_VANILLA_DIR, only
read) is mapped into unicorn ALONE, with no patcher DLL, and the game's own code runs:

* CVillager::Impregnate 0x4864D0 (whole), reached from the try-for-a-baby step's own call (0x48EB99..0x48EBB7) with
  the carrier in edi and the partner in ebx, exactly as the step passes the mother and the father;
* the delivery block of the physiology pass (0x48C073..0x48C307), entered through theGameState's realtime update
  (0x424F8E..0x424F98) with the pass's own frame (tests/history_scenarios.py's stand-in for the pass's loop);
* the REAL GetMatriarch 0x489950 / GetPatriarch 0x4899C0 (they return null for a missing sex), AddOffspring, and
  FindEmptySlot 0x489C70.

The stand-ins are tests/history_scenarios.py's (SpawnPeepFull, the rolls, the clock, the gender chooser ...), on
tests/kids_emu.py's Emu with no DLL mapped.

The last tests (one pregnancy per house) run Revive a Family Member's DLL, built with MSVC, the way
tests/test_revive.py does: with Revive, a revived wife could become pregnant while another woman in the house was
already expecting, and the first baby never arrived. The DLL's choice of the step's mother now gives no mother while
anybody living in the house is expecting. The same rule without Revive (switched off after a revival) runs vf1fun.dll's
call at the step's pregnancy roll (0x48EB8C), in a harness DLL that includes vf1fun.cpp: while anybody living in the
house is expecting, the step takes its own no-mother exit.
"""
from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

import pefile  # noqa: E402
from unicorn import (UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_FETCH_UNMAPPED, UC_HOOK_MEM_READ,  # noqa: E402
                     UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE_UNMAPPED, UC_MODE_32, Uc)
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EIP  # noqa: E402

from conftest import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vf1_logs_sites as L  # noqa: E402
import kids_emu  # noqa: E402
from history_scenarios import HistoryWorld, s32  # noqa: E402

IMPREGNATE = (0x4864D0, 0x4867A4)            # CVillager::Impregnate, its own instructions
DELIVERY = (0x48C073, 0x48C307)              # the physiology pass's delivery block
GET_MATRIARCH = (0x489950, 0x4899B1)
GET_PATRIARCH = (0x4899C0, 0x489A21)
FIND_EMPTY_SLOT, MANAGER = 0x489C70, L.VILLAGER_MANAGER
ADD_OFFSPRING_SEX_READ = 0x481AF9             # AddOffspring: the new child's sex into its tree entry
FERTILITY = 0x2B20                           # CVillagerState +0x4C: the stock twin bonus reads it
MALE, FEMALE = 0, 1


class VanillaEmu(kids_emu.Emu):
    """tests/kids_emu.py's Emu with the vanilla executable alone: no DLL is mapped and no byte of the game changes."""

    def __init__(self, exe_path):
        self.delta, self.base = 0, kids_emu.LINK_BASE
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.heap_next = kids_emu.HEAP_BASE
        self.calls, self.seams, self.thunks, self.imports, self.dyn_procs, self.modules = [], {}, {}, {}, {}, {}
        self.exe, self.dll = pefile.PE(str(exe_path)), None
        self._map_image(self.exe, self.base, 0)
        self.uc.mem_map(kids_emu.HEAP_BASE, kids_emu.HEAP_SIZE)
        self.uc.mem_map(kids_emu.STACK_BASE, kids_emu.STACK_SIZE)
        self.uc.mem_map(kids_emu.TEB_BASE, kids_emu.PAGE)
        self.uc.mem_map(kids_emu.THUNK_BASE, 0x2000)
        self.uc.mem_write(kids_emu.THUNK_BASE, b"\xC3" * 0x2000)
        self._set_fs(kids_emu.TEB_BASE)
        self.uc.mem_write(kids_emu.TEB_BASE, struct.pack("<I", 0xFFFFFFFF))
        self.uc.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED | UC_HOOK_MEM_FETCH_UNMAPPED,
                         self._unmapped)
        self.uc.hook_add(UC_HOOK_CODE, self._thunk_hook, begin=kids_emu.THUNK_BASE, end=kids_emu.THUNK_BASE + 0x1FFF)
        self.sp_top = kids_emu.STACK_BASE + kids_emu.STACK_SIZE - 0x1000


class PregnancyWorld(HistoryWorld):
    """The vanilla game alone: the Family History harness's game state, villagers and stand-ins, with the game's own
    GetMatriarch / GetPatriarch, and a watch on every read of a villager's sex (+0x2A38)."""

    def __init__(self, exe):                 # not HistoryWorld's: that one maps a DLL
        self.e = VanillaEmu(exe)
        self.exe = L.Exe(Path(exe).read_bytes())
        self.rolls, self.spawned = [], []
        self.loads, self.restarts, self.saves = [], [], []
        self.game_seconds = 4321
        self.mother, self.father = None, None
        self.code_before = self._code()
        self._game_state()
        self._villagers()
        self._seams()
        self._watch_sex()

    def _seams(self):
        e = self.e
        plain = e.seam_live
        e.seam_live = lambda addr, fn: None if addr in (GET_MATRIARCH[0], GET_PATRIARCH[0]) else plain(addr, fn)
        try:
            super()._seams()
        finally:
            e.seam_live = plain

    def _watch_sex(self):
        first = self.villager(0)
        self.sex_reads = []                      # (eip, slot) of every read that touches +0x2A38..+0x2A3B

        def on_read(uc, access, address, size, value, user):
            off = (address - first) % L.VILLAGER_STRIDE
            if off <= L.VILLAGER_GENDER + 3 and off + size > L.VILLAGER_GENDER:
                self.sex_reads.append((uc.reg_read(UC_X86_REG_EIP), (address - first) // L.VILLAGER_STRIDE))
        self.e.uc.hook_add(UC_HOOK_MEM_READ, on_read, begin=first, end=first + 30 * L.VILLAGER_STRIDE - 1)

    # ------------------------------------------------------------------ the game's own code
    def couple(self, a, sex_a, b, sex_b):
        """Slot 0 starts the family, slot 1 marries in (the REAL StartFamilyTree and UpdateParents)."""
        self.start_family(0, a, sex_a, 26)
        self.set_villager(1, b, sex_b, years=27, head=7, body=8)
        assert self.marry(0, 1) == 1

    def carry(self, carrier, partner, rolls=(99, 99), names=("Cid",)):
        """The try-for-a-baby step's own Impregnate call (0x48EB99..0x48EBB7): ecx = edi = the carrier, the partner's
        head and body from ebx, the constant name "Joey". Returns Impregnate's answer (al)."""
        self.rolls, self.baby_names, self.spawned = list(rolls), list(names), []
        for s in (carrier, partner):
            self.e.w32(self.villager(s) + FERTILITY, 0)          # no twin bonus
        self.run(0x48EB99, 0x48EBB7, ebx=self.villager(partner), edi=self.villager(carrier))
        return self.e.reg(UC_X86_REG_EAX) & 0xFF

    def reserved(self):
        return tuple(s32(self.e.r32(self.state + L.GAME_STATE_RESERVED_BABY + 4 * k)) for k in range(3))

    def conceived_at(self, slot):
        return s32(self.e.r32(self.villager(slot) + L.VILLAGER_PREGNANT))

    def carried(self, slot):
        return s32(self.e.r32(self.villager(slot) + L.VILLAGER_CARRIED))

    def present(self, slot):
        return self.e.read(self.villager(slot) + L.VILLAGER_PRESENT, 1)[0]

    def children(self):
        rec = L.FAMILY_TREE + L.FAMILY_RECORD_SIZE - L.FAMILY_RECORD_BASE
        n = s32(self.e.r32(rec + L.RECORD_CHILD_COUNT))
        return [s32(self.e.r32(rec + L.RECORD_CHILDREN + k * L.PEEP_RECORD_SIZE + L.PEEP_SLOT)) for k in range(n)]

    def find_empty_slot(self):
        return s32(self.e.call(FIND_EMPTY_SLOT, (), ecx=MANAGER))


def inside(eip, span):
    return span[0] <= eip < span[1]


@pytest.fixture(scope="module")
def exe(vanilla_dir):
    return vanilla_dir / "Virtual Families.exe"


COUPLES = {
    # name: (slot 0, slot 1, the carrier's slot)
    "a man carries a woman's baby": (("Bob", MALE), ("Ann", FEMALE), 0),
    "two men": (("Bob", MALE), ("Dan", MALE), 1),
    "two women": (("Ann", FEMALE), ("Eve", FEMALE), 1),
}


@pytest.mark.parametrize("case", list(COUPLES))
def test_any_carrier_conceives_and_delivers(exe, case):
    """Impregnate answers 1 for any carrier: their pregnancy field is the age they conceived at, one baby carried,
    the baby's place reserved (slot, -1, -1) and the baby hidden in it (present 0) and in the Family Tree. The real
    delivery then shows the baby and clears the pregnancy and the reserved places."""
    (a, sa), (b, sb), carrier = COUPLES[case]
    w = PregnancyWorld(exe)
    w.couple(a, sa, b, sb)
    partner = 1 - carrier
    age = s32(w.e.r32(w.villager(carrier) + L.VILLAGER_STATE + 8))
    assert w.carry(carrier, partner) == 1
    assert w.conceived_at(carrier) == age != 0 and w.carried(carrier) == 1
    assert w.conceived_at(partner) == 0
    baby = w.reserved()[0]
    assert baby not in (0, 1, -1) and w.reserved() == (baby, -1, -1)
    assert w.present(baby) == 0, "the baby waits hidden in its reserved place"
    assert w.children() == [baby]
    assert s32(w.e.r32(w.villager(carrier) + L.VILLAGER_FATHER_HEAD)) == (7 if partner == 1 else 3), "the partner's head"
    w.physiology(age_on=5)
    assert w.present(baby) == 0 and w.conceived_at(carrier) == age, "not due yet: nothing delivered"
    w.physiology()                                            # the REAL delivery block
    assert w.present(baby) == 1, "the delivery shows the baby"
    assert w.conceived_at(carrier) == 0 and w.carried(carrier) == 0 and w.reserved() == (-1, -1, -1)
    assert w.children() == [baby] and w.changed_code() == set()


@pytest.mark.parametrize("case", list(COUPLES))
def test_impregnate_and_the_delivery_never_read_a_sex(exe, case):
    """No instruction of Impregnate (0x4864D0..0x4867A4) or of the delivery block (0x48C073..0x48C307) reads any
    villager's sex (+0x2A38). The other sex reads while they run are inside GetMatriarch / GetPatriarch (they choose a
    woman / a man and answer null when there is none; both callers null-check the answer) and AddOffspring's copy of
    the BABY's own sex into its Family Tree entry (0x481AF9); never the carrier's or the partner's outside the two
    accessors."""
    (a, sa), (b, sb), carrier = COUPLES[case]
    w = PregnancyWorld(exe)
    w.couple(a, sa, b, sb)
    w.sex_reads.clear()
    assert w.carry(carrier, 1 - carrier) == 1
    w.physiology()
    assert w.present(w.children()[0]) == 1
    assert [r for r in w.sex_reads if inside(r[0], IMPREGNATE) or inside(r[0], DELIVERY)] == []
    baby = w.children()[0]
    others = [(hex(eip), slot) for eip, slot in w.sex_reads
              if not inside(eip, GET_MATRIARCH) and not inside(eip, GET_PATRIARCH)]
    assert others == [(hex(ADD_OFFSPRING_SEX_READ), baby)], others
    assert any(inside(eip, GET_MATRIARCH) for eip, _slot in w.sex_reads), "the watch sees the accessors' reads"


def test_the_accessors_answer_null_for_a_missing_sex(exe):
    """Two men: GetMatriarch is null; two women: GetPatriarch is null (the game's own functions). Impregnate and the
    delivery still complete (the test above): each checks the answer before reading through it."""
    w = PregnancyWorld(exe)
    w.couple("Bob", MALE, "Dan", MALE)
    assert w.e.call(GET_MATRIARCH[0], (), ecx=MANAGER) == 0
    assert w.e.call(GET_PATRIARCH[0], (), ecx=MANAGER) == w.villager(0)
    w = PregnancyWorld(exe)
    w.couple("Ann", FEMALE, "Eve", FEMALE)
    assert w.e.call(GET_PATRIARCH[0], (), ecx=MANAGER) == 0
    assert w.e.call(GET_MATRIARCH[0], (), ecx=MANAGER) == w.villager(0)


def test_a_second_pregnancy_in_the_house_hides_the_first_baby_for_good(exe):
    """TODAY'S GAME BEHAVIOR (the corruption a later guard must prevent): theGameState keeps ONE list of reserved baby
    places (+0x1B120/24/28), and Impregnate overwrites it without looking (0x486633..0x48663F). Ann conceives, then
    Bob conceives while she is still expecting: the list holds only Bob's baby. Ann's delivery, first in the pass,
    shows BOB's baby; Bob's delivery finds the list empty; Ann's own baby stays hidden for good, still a child in the
    Family Tree, and FindEmptySlot hands its place to the next newcomer."""
    w = PregnancyWorld(exe)
    w.couple("Ann", FEMALE, "Bob", MALE)
    assert w.carry(0, 1, names=("Cid",)) == 1
    anns = w.reserved()[0]
    assert w.reserved() == (anns, -1, -1) and w.present(anns) == 0
    assert w.carry(1, 0, names=("Dee",)) == 1                # a second pregnancy while Ann is expecting
    bobs = w.reserved()[0]
    assert bobs != anns and w.reserved() == (bobs, -1, -1), "the second Impregnate overwrote the list"
    assert w.children() == [anns, bobs]
    w.physiology()                                            # both due: the pass delivers slot 0 (Ann), then slot 1
    assert w.conceived_at(0) == 0 and w.conceived_at(1) == 0 and w.reserved() == (-1, -1, -1)
    assert w.present(bobs) == 1
    assert w.present(anns) == 0, "Ann's baby is never shown"
    assert anns in w.children(), "... yet it is still a child of the family"
    assert w.find_empty_slot() == anns, "... and its place is handed out again"


# ===================================================================== one pregnancy per house, with Revive
@pytest.fixture(scope="module")
def revive_built(tmp_path_factory, exe):
    from test_family_history import _env, need_toolchain
    need_toolchain()
    out = tmp_path_factory.mktemp("revive_build_0809")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_revive.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr
    return {"exe": exe, "dll": out / "vf1revive.dll"}


def revived_wife_house(built, conceive=True):
    """Bob (the founder) married Cat; Cat died before any child (the game frees her place); Bob married Ann, who
    conceived (the game's own choice of mother: the only woman) unless `conceive` is False. Cat is then revived (Revive
    a Family Member: a spouse whose partner remarried comes back as a family member) in a place before Ann's. Returns
    (world, Cat's slot, the place reserved for Ann's baby or -1)."""
    from revive_scenarios import ReviveWorld
    w = ReviveWorld(built["exe"], built["dll"])
    w.start_family(0, "Bob", MALE, 27)
    w.set_villager(1, "Cat", FEMALE, years=26, head=5, body=6)
    assert w.marry(0, 1) == 1
    w.die(1)
    w.set_villager(4, "Ann", FEMALE, years=25, head=3, body=4)
    assert w.marry(0, 4) == 1
    anns = -1
    if conceive:
        assert w.try_for_a_baby(4) == (4, 0, True)
        anns = s32(w.e.r32(w.state + L.GAME_STATE_RESERVED_BABY))
        assert anns >= 0 and w.e.read(w.villager(anns) + L.VILLAGER_PRESENT, 1) == b"\0"
    cat, how = w.revive(0)
    assert how == 7 and 0 <= cat < 4, (cat, how)
    return w, cat, anns


def pregnancy(w, slot):
    return s32(w.e.r32(w.villager(slot) + L.VILLAGER_PREGNANT)), s32(w.e.r32(w.villager(slot) + L.VILLAGER_CARRIED))


def reserved(w):
    return tuple(s32(w.e.r32(w.state + L.GAME_STATE_RESERVED_BABY + 4 * k)) for k in range(3))


def test_the_step_gets_no_mother_while_someone_in_the_house_is_expecting(revive_built):
    """With Cat back and Ann expecting, the try-for-a-baby step's mother (0x48EB40, Revive's choice) is null: the step
    takes its own no-mother exit (0x48EB5D -> 0x48EE5A) and never reaches Impregnate (0x48EBB2). Before the fix the
    mother was Cat (the first woman at home with a career or revived grown-up), with no check of the house; the stock
    checks before the step look at the couple only (the drop pairing's 0x441079: the dropped villager not expecting;
    the embrace reply's 0x4871FD / 0x487205: the two of them)."""
    w, cat, _anns = revived_wife_house(revive_built)
    plan = w.e.alloc(0x80)
    w.e.uc.ctl_remove_cache(0x48EB33, 0x48EBB8)               # translated before the stop at 0x48EBB2 was hooked
    assert w.run_to(0x48EB33, (0x48EBB2, 0x48EE5A), ebx=plan, ebp=w.villager(cat)) == 0x48EE5A
    assert pregnancy(w, 4)[0] != 0, "Ann is expecting"


def test_no_second_pregnancy_while_someone_in_the_house_is_expecting(revive_built):
    """The revived late wife is not made pregnant while the current wife is expecting: the step gives up, Cat's
    pregnancy field stays 0 and the reserved list still holds Ann's baby (before the fix Impregnate ran for Cat and
    overwrote it: test_a_second_pregnancy_in_the_house_hides_the_first_baby_for_good)."""
    w, cat, anns = revived_wife_house(revive_built)
    assert w.try_for_a_baby(cat) is None
    assert pregnancy(w, cat)[0] == 0, "a second woman conceived while Ann expects"
    assert s32(w.e.r32(w.state + L.GAME_STATE_RESERVED_BABY)) == anns, "Ann's baby lost its reserved place"


def test_the_expecting_wife_is_left_untouched(revive_built):
    """Ann's pregnancy, her baby's reserved place and her delivery are as before the try: the delivery shows HER baby,
    the villager Impregnate made for her (unchanged by the try), and clears the list."""
    w, cat, anns = revived_wife_house(revive_built)
    before, babys = pregnancy(w, 4), w.e.read(w.villager(anns) + L.VILLAGER_AGE, 0xA0)
    assert w.try_for_a_baby(cat) is None
    assert pregnancy(w, 4) == before and before[0] != 0 and before[1] == 1
    assert reserved(w) == (anns, -1, -1)
    assert w.e.read(w.villager(anns) + L.VILLAGER_PRESENT, 1) == b"\0"
    assert w.e.read(w.villager(anns) + L.VILLAGER_AGE, 0xA0) == babys, "her baby, as Impregnate made it (its bio)"
    assert w.e.cstr(w.villager(anns) + L.VILLAGER_AGE + 0x4E) == "Ann", "her baby: its mother is Ann"
    w.physiology()                                             # the game's own delivery block
    assert w.e.read(w.villager(anns) + L.VILLAGER_PRESENT, 1) == b"\1", "Ann's baby is born"
    assert pregnancy(w, 4) == (0, 0) and reserved(w) == (-1, -1, -1)
    assert pregnancy(w, cat) == (0, 0)


def test_with_nobody_expecting_the_revived_wife_can_still_conceive(revive_built):
    """Revive's revive-pregnancy rule is unchanged when nobody is expecting (docs/REVIVE.md): Cat, revived and first in
    slot order, is the step's mother and conceives with Bob."""
    w, cat, _anns = revived_wife_house(revive_built, conceive=False)
    assert w.try_for_a_baby(cat) == (cat, 0, True)
    baby = reserved(w)[0]
    assert baby >= 0 and reserved(w) == (baby, -1, -1) and pregnancy(w, 4) == (0, 0)


def test_after_the_delivery_the_house_can_have_a_baby_again(revive_built):
    """The guard lasts only while someone is expecting: once Ann's baby is born, Cat can conceive."""
    w, cat, anns = revived_wife_house(revive_built)
    assert w.try_for_a_baby(cat) is None
    w.physiology()
    assert w.e.read(w.villager(anns) + L.VILLAGER_PRESENT, 1) == b"\1"
    assert w.try_for_a_baby(cat) == (cat, 0, True)


def test_a_mother_who_died_expecting_does_not_stop_the_house_for_good(revive_built):
    """A mother who dies expecting keeps her pregnancy field and the reserved list (only the delivery, which runs for
    the living, clears them): her babies are lost, in the game as before. Only the living count, so the house can have a
    baby again, as in the game; a guard on the list alone would stop every later baby in the house."""
    w, cat, anns = revived_wife_house(revive_built)
    w.die(4)
    assert pregnancy(w, 4)[0] != 0 and reserved(w) == (anns, -1, -1)
    assert w.try_for_a_baby(cat) == (cat, 0, True)


# ===================================================================== one pregnancy per house, without Revive
# vf1fun.dll's call at the step's pregnancy roll (0x48EB8C), installed whatever the settings, run in a harness DLL that
# includes vf1fun.cpp. vf1revive.dll is not loaded (Revive switched off after a revival): the save already has the
# revived wife, a grown woman at home with a career, in a place before the expecting wife's. Each test runs with
# Allow Older Pregnancies or Cheat Upgrades on (the roll is ChanceWrapper) and with both off (the stock roll).
FUN_HARNESS = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) void __cdecl T_InstallChanceHook(int cheats) { InstallChanceHook(cheats != 0); }
extern "C" __declspec(dllexport) void __cdecl T_ArmForce() { gFreeCheats = true; gVillage.armed = ARM_FORCE; }
'''
CHANCE_CALL, CHANCE_RETURN, FAILED_ROLL, STEP_EXIT = 0x48EB8C, 0x48EB91, 0x48EC55, 0x48EE5A
CHANCE_OF_PREGNANCY, ROLL_RANDOM_CALL = 0x48FC10, 0x48FCAC    # the stock roll and its one GetRandom call
IMPREGNATED, FAILED_ROLL_DONE = 0x48EBB7, 0x48EC9C             # after Impregnate; after the failed roll's changes
MOOD, MOOD_2 = 0x2AD4 + 0x3C, 0x2AD4 + 0x38      # what the failed roll lowers (0x48F9F0 -50, 0x48F990 -3)
COOLDOWN = 0x1B150                                 # gameState: the failed roll's "too soon" time (0x48EC70)
SETTINGS = pytest.mark.parametrize("cheats", [True, False], ids=["older pregnancies or cheats on", "both off"])


def test_the_step_and_its_exit_are_as_vf1fun_expects(exe):
    """The vanilla bytes the guard relies on: the roll's call with its three arguments, the no-mother jumps to the exit,
    and the exit itself (the bytes vf1fun.dll checks before it uses it)."""
    raw = pefile.PE(str(exe)).get_memory_mapped_image()
    at = lambda va, n: bytes(raw[va - 0x400000:va - 0x400000 + n])  # noqa: E731
    # test ebx, ebx; je exit; test edi, edi; je exit (no father, no mother)
    assert at(0x48EB53, 0x10) == bytes.fromhex("85db" "0f84ff020000" "85ff" "0f84f7020000")
    # push eax; push ecx; lea esi, [edi+0x2AD4]; push edx; mov ecx, esi; call ChanceOfPregnancy; test al, al; je failed
    assert at(0x48EB81, 0x18) == bytes.fromhex("50" "51" "8db7d42a0000" "52" "8bce" "e87f100000" "84c0" "0f84bc000000")
    assert CHANCE_CALL + 5 + struct.unpack("<i", at(CHANCE_CALL + 1, 4))[0] == 0x48FC10
    assert 0x48EB93 + 6 + struct.unpack("<i", at(0x48EB95, 4))[0] == FAILED_ROLL
    assert 0x48EB55 + 6 + struct.unpack("<i", at(0x48EB57, 4))[0] == STEP_EXIT
    assert 0x48EB5D + 6 + struct.unpack("<i", at(0x48EB5F, 4))[0] == STEP_EXIT
    assert at(STEP_EXIT, 6) == bytes.fromhex("5f" "5e" "8b4c2428")   # pop edi; pop esi; mov ecx, [esp+0x28]
    fam = (ROOT / "native" / "vf1fun" / "family.inc").read_text(encoding="utf-8")
    assert "{ 0x5F, 0x5E, 0x8B, 0x4C, 0x24, 0x28 }" in fam and "push 0x48EE5A" in fam


@pytest.fixture(scope="module")
def fun_built(tmp_path_factory, exe):
    from test_family_history import VCVARS, _env, need_toolchain
    need_toolchain()
    out = tmp_path_factory.mktemp("fun_chance_build")
    src = out / "fun_chance_harness.cpp"
    src.write_text(FUN_HARNESS.replace("@SOURCE@", (ROOT / "native" / "vf1fun" / "vf1fun.cpp").as_posix()),
                   encoding="utf-8")
    dll = out / "fun_chance_harness.dll"
    bat = out / "build.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /EHsc /W4 /WX /LD "{src}" /Fo"{out}\\\\" /Fe"{dll}" '
                   "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
                   encoding="ascii")
    r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True, env=_env())
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX, as native/build.bat
    return {"exe": exe, "dll": dll}


def fun_house(built, conceive=True, cheats=True, install=True, stock_roll=False):
    """Revive switched off: vf1revive.dll is not loaded; vf1fun.dll's call at 0x48EB8C is in place unless `install` is
    False (`cheats`: Allow Older Pregnancies or Cheat Upgrades on). Bob (the founder) married Ann, who conceived (the
    game's own choice of mother: the only woman) unless `conceive` is False. Cat, revived in an earlier session, is a
    grown woman at home with a career in a place before Ann's: the game's mother (GetMatriarch, the first such woman in
    slot order). `stock_roll`: the game's own ChanceOfPregnancy runs (its GetRandom is the world's rolls) instead of the
    stand-in that says yes. Returns (world, Cat's slot, the place reserved for Ann's baby or -1)."""
    from revive_scenarios import ReviveWorld

    class World(ReviveWorld):
        def _seams(self):
            plain = self.e.seam_live
            if stock_roll:
                self.e.seam_live = lambda addr, fn: None if addr == CHANCE_OF_PREGNANCY else plain(addr, fn)
            try:
                super()._seams()
            finally:
                self.e.seam_live = plain
    w = World(built["exe"], built["dll"], install=False)
    assert CHANCE_RETURN + s32(w.e.r32(CHANCE_CALL + 1)) == CHANCE_OF_PREGNANCY
    if install:
        w.e.call(w.e.dll_export("T_InstallChanceHook"), (int(cheats),))
        assert w.e.read(CHANCE_CALL, 1) == b"\xe8"
        assert CHANCE_RETURN + s32(w.e.r32(CHANCE_CALL + 1)) != CHANCE_OF_PREGNANCY, "vf1fun.dll's call"
    w.e.uc.ctl_remove_cache(0x48EB33, 0x48EBC0)
    w.start_family(0, "Bob", MALE, 27)
    w.set_villager(4, "Ann", FEMALE, years=25, head=3, body=4)
    assert w.marry(0, 4) == 1
    anns = -1
    if conceive:
        assert w.try_for_a_baby(4) == (4, 0, True)
        anns = reserved(w)[0]
        assert anns >= 0 and w.e.read(w.villager(anns) + L.VILLAGER_PRESENT, 1) == b"\0"
    cat = next(s for s in (1, 2, 3) if s != anns)
    w.set_villager(cat, "Cat", FEMALE, years=26, head=5, body=6, career=5)
    return w, cat, anns


def test_the_chance_hook_is_installed_whatever_the_settings():
    cpp = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    fam = (ROOT / "native" / "vf1fun" / "family.inc").read_text(encoding="utf-8")
    assert 'InstallChanceHook(gOlderPregnancies || SettingOn(L"CheatUpgrades", true));' in cpp
    assert cpp.count("InstallChanceHook(") == 1
    body = fam[fam.index("static void InstallChanceHook(bool cheats) {"):]
    body = body[:body.index("\n}")]
    assert "if (cheats) gChanceRoll = (void *)&ChanceWrapper;" in body
    assert "RetargetCall(0x48EB8C, 0x48FC10, (void *)&ChanceStep);" in body
    assert "    if (cheats)\n        RetargetCall(0x4412CA, 0x4036D0, (void *)&PairingSeconds);" \
        in body.replace("\r\n", "\n")
    assert "static void *gChanceRoll = (void *)0x48FC10;" in fam and "jmp dword ptr [gChanceRoll]" in fam


@SETTINGS
def test_without_revive_the_step_takes_its_no_mother_exit_while_someone_is_expecting(fun_built, cheats):
    """With Ann expecting, the step's roll (vf1fun.dll's call) takes the step's own no-mother exit: no roll, no
    Impregnate, and not the failed roll's path (its cooldown and the couple's mood). Before the guard the roll ran and
    Cat went on to Impregnate."""
    w, cat, _anns = fun_house(fun_built, cheats=cheats)
    moods = [(w.e.r32(w.villager(s) + MOOD), w.e.r32(w.villager(s) + MOOD_2)) for s in (0, cat)]
    cooldown = w.e.r32(w.state + COOLDOWN)
    plan = w.e.alloc(0x80)
    w.e.uc.ctl_remove_cache(0x48EB33, 0x48EE60)
    assert w.run_to(0x48EB33, (CHANCE_RETURN, FAILED_ROLL, 0x48EBB2, STEP_EXIT), ebx=plan,
                    ebp=w.villager(cat)) == STEP_EXIT
    assert [(w.e.r32(w.villager(s) + MOOD), w.e.r32(w.villager(s) + MOOD_2)) for s in (0, cat)] == moods
    assert w.e.r32(w.state + COOLDOWN) == cooldown


@SETTINGS
def test_without_revive_no_second_pregnancy_and_the_expecting_wifes_baby_is_born(fun_built, cheats):
    """Revive switched off after a revival: Cat does not conceive while Ann is expecting (before the guard she did, and
    Ann's baby never arrived). Ann's pregnancy, her baby's reserved place and her baby are untouched, and the delivery
    shows HER baby."""
    w, cat, anns = fun_house(fun_built, cheats=cheats)
    before, babys = pregnancy(w, 4), w.e.read(w.villager(anns) + L.VILLAGER_AGE, 0xA0)
    assert w.try_for_a_baby(cat) is None
    assert pregnancy(w, cat) == (0, 0)
    assert pregnancy(w, 4) == before and before[0] != 0 and before[1] == 1
    assert reserved(w) == (anns, -1, -1)
    assert w.e.read(w.villager(anns) + L.VILLAGER_AGE, 0xA0) == babys, "her baby, as Impregnate made it (its bio)"
    assert w.e.cstr(w.villager(anns) + L.VILLAGER_AGE + 0x4E) == "Ann", "her baby: its mother is Ann"
    w.physiology()                                             # the game's own delivery block
    assert w.e.read(w.villager(anns) + L.VILLAGER_PRESENT, 1) == b"\1", "Ann's baby is born"
    assert pregnancy(w, 4) == (0, 0) and reserved(w) == (-1, -1, -1)
    assert pregnancy(w, cat) == (0, 0)


@SETTINGS
def test_without_revive_with_nobody_expecting_nothing_changes(fun_built, cheats):
    """Nobody expecting: the roll runs as before, and Cat (the game's mother) conceives with Bob."""
    w, cat, _anns = fun_house(fun_built, conceive=False, cheats=cheats)
    assert w.try_for_a_baby(cat) == (cat, 0, True)
    baby = reserved(w)[0]
    assert baby >= 0 and reserved(w) == (baby, -1, -1) and pregnancy(w, 4) == (0, 0)


@SETTINGS
def test_without_revive_after_the_delivery_the_house_can_have_a_baby_again(fun_built, cheats):
    w, cat, anns = fun_house(fun_built, cheats=cheats)
    assert w.try_for_a_baby(cat) is None
    w.physiology()
    assert w.e.read(w.villager(anns) + L.VILLAGER_PRESENT, 1) == b"\1"
    assert w.try_for_a_baby(cat) == (cat, 0, True)


@SETTINGS
def test_without_revive_a_mother_who_died_expecting_does_not_stop_the_house_for_good(fun_built, cheats):
    """Only the living count, as with Revive: Ann died expecting (her pregnancy field and the list stay, as in the
    game); Cat can conceive."""
    w, cat, anns = fun_house(fun_built, cheats=cheats)
    w.die(4)
    assert pregnancy(w, 4)[0] != 0 and reserved(w) == (anns, -1, -1)
    assert w.try_for_a_baby(cat) == (cat, 0, True)


def stock_step(w, cat, chance_roll):
    """The step for Cat with the game's own roll, GetRandom answering `chance_roll` (then 99, 99: a single baby).
    Returns what it did: where it stopped, al, the roll's call (its return address, ecx and three arguments), GetRandom's
    range, the rolls left, and every byte of the villagers and of theGameState."""
    from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP
    e = w.e
    seen = {"roll": [], "random": []}

    def at_roll(uc, address, size, user):
        esp = e.reg(UC_X86_REG_ESP)
        seen["roll"].append((e.r32(esp), e.reg(UC_X86_REG_ECX), e.r32(esp + 4), e.r32(esp + 8), e.r32(esp + 12)))

    def at_random(uc, address, size, user):
        seen["random"].append(e.r32(e.reg(UC_X86_REG_ESP)))
    hooks = [e.uc.hook_add(UC_HOOK_CODE, at_roll, begin=CHANCE_OF_PREGNANCY, end=CHANCE_OF_PREGNANCY),
             e.uc.hook_add(UC_HOOK_CODE, at_random, begin=ROLL_RANDOM_CALL, end=ROLL_RANDOM_CALL)]
    for s in range(30):
        e.w32(w.villager(s) + FERTILITY, 0)
    w.rolls, w.baby_names, w.spawned = [chance_roll, 99, 99], ["Newt"], []
    plan = e.alloc(0x80)
    e.uc.ctl_remove_cache(0x48EB33, 0x48EE60)
    e.uc.ctl_remove_cache(CHANCE_OF_PREGNANCY, ROLL_RANDOM_CALL + 5)
    try:
        stop = w.run_to(0x48EB33, (IMPREGNATED, FAILED_ROLL_DONE, STEP_EXIT), ebx=plan, ebp=w.villager(cat))
    finally:
        for h in hooks:
            e.uc.hook_del(h)
    return {"stop": stop, "al": e.reg(UC_X86_REG_EAX) & 0xFF, "roll": seen["roll"], "random": seen["random"],
            "rolls left": list(w.rolls), "villagers": e.read(w.villager(0), 30 * L.VILLAGER_STRIDE),
            "game state": e.read(w.state, 0x1B900)}


@pytest.mark.parametrize("force", [False, True], ids=["", "force shot armed"])
@pytest.mark.parametrize("chance_roll", [0, 99])
def test_both_settings_off_and_nobody_expecting_the_step_is_the_stock_step(fun_built, chance_roll, force):
    """Allow Older Pregnancies and Cheat Upgrades both off, nobody expecting: vf1fun.dll's call hands over to the game's
    own ChanceOfPregnancy with the same return address, ecx and arguments, and the step does exactly what the exe with
    no hook does for the same random values (0: Cat conceives; 99: the failed roll, its cooldown and mood). A Force
    Successful Pregnancy shot armed from settings.ini changes nothing while both are off."""
    stock_w, stock_cat, _ = fun_house(fun_built, conceive=False, install=False, stock_roll=True)
    stock = stock_step(stock_w, stock_cat, chance_roll)
    hooked_w, hooked_cat, _ = fun_house(fun_built, conceive=False, cheats=False, stock_roll=True)
    if force:
        hooked_w.e.call(hooked_w.e.dll_export("T_ArmForce"), ())
    hooked = stock_step(hooked_w, hooked_cat, chance_roll)
    assert stock_cat == hooked_cat
    assert stock["stop"] == (IMPREGNATED if chance_roll == 0 else FAILED_ROLL_DONE)
    assert len(stock["roll"]) == 1 and stock["roll"][0][0] == CHANCE_RETURN and stock["random"] == [100]
    for key in ("stop", "al", "roll", "random", "rolls left"):
        assert hooked[key] == stock[key], key
    assert hooked["villagers"] == stock["villagers"]
    assert hooked["game state"] == stock["game state"]
