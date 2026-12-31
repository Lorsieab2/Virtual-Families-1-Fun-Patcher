"""Fraternal Twins/Triplets (setting FraternalTwins, off by default, on in Owner's Defaults; native/vf1fun/family.inc and
native/shared/fraternal_twins.h, the same header as the Virtual Families 2 Fun Patcher's).

The owner (2026-12-30), word for word: "can you build an optional Fraternal Twins/Triplets patch that makes them
possible? 50% chance for twins/triplet births to be fraternal instead of identical. for all 5 games, default on in
owner's defaults only", and for triplets, "can it be possible for two babies in a triplet bundle to be identical?".

A harness DLL built from the whole of native/vf1fun/vf1fun.cpp installs its own family hooks on the REAL vanilla
executable in Unicorn (tests/kids_emu.py). The game's own code makes the babies: CVillager::Impregnate, both of the
villager manager's spawn routines, CVillager::Init and CVillager::InitTwin."""
from __future__ import annotations

import collections
import hashlib
import json
import random
import struct
import subprocess

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

from unicorn.x86_const import UC_X86_REG_ESP  # noqa: E402

from conftest import ROOT  # noqa: E402
import vf1_logs_sites as L  # noqa: E402  (history_scenarios puts tools/ on the path)
from history_scenarios import HistoryWorld, s32  # noqa: E402
from test_family_history import built as logs_built  # noqa: E402,F401
from test_marriage_candidates import SOURCE, VCVARS, _env, _vanilla_exe  # noqa: E402

SHARED = ROOT / "native" / "shared"
# the same files in both Virtual Families patchers (tests/test_b200_fraternal_twins.py there)
SHARED_SHA256 = {"fraternal_twins.h": "a45fdbe73fbe9744c7d3633a10a896e7128d4d1fa34031154187caa3cb9fc063", "baby_alike.h": "a82826926cbb09f63ff627cbf92a4d3d9667301eaeccce91695f3244f99eaf3e"}
GET_RANDOM, SPAWN_FULL, SPAWN_TWIN = 0x403650, 0x48B2E0, 0x48B350
FIRST, SECOND, THIRD = 0x486627, 0x4866EA, 0x486757
SEX, HEAD, BODY, LIKES, FERTILITY = L.VILLAGER_GENDER, 0x2A60, 0x2A64, 0x13620, 0x2B20
MALE, FEMALE = 0, 1
ARM_MALE, ARM_FEMALE, ARM_TWINS, ARM_TRIPLETS = "ARM_MALE", "ARM_FEMALE", "ARM_TWINS", "ARM_TRIPLETS"

HARNESS = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) void __cdecl T_Install(int cheats) {      // as VF1Fun_Startup
    if (cheats) InstallFamilyHooks();
    if (SettingOn(L"FraternalTwins", false)) InstallFraternalTwins(cheats != 0);
}
extern "C" __declspec(dllexport) void __cdecl T_Arm(int male, int female, int twins, int triplets) {
    gVillage.armed = (male ? ARM_MALE : 0) | (female ? ARM_FEMALE : 0) | (twins ? ARM_TWINS : 0) |
                     (triplets ? ARM_TRIPLETS : 0);
}
static int gScript[8], gAt;
static int __cdecl T_Next(int n) { return gScript[gAt++] % n; }
extern "C" __declspec(dllexport) int __cdecl T_Roll(int babies, int a, int b, int c) {
    int alike[3];
    gScript[0] = a; gScript[1] = b; gScript[2] = c; gAt = 0;
    FtRoll(babies, T_Next, alike);
    return (alike[0] + 1) | (alike[1] + 1) << 4 | (alike[2] + 1) << 8 | gAt << 12;
}
'''


# ===================================================================== the setting and the source
def test_the_shared_headers_are_the_same_files_as_the_other_patchers():
    for name, sha in SHARED_SHA256.items():
        assert hashlib.sha256((SHARED / name).read_bytes()).hexdigest() == sha, name
        assert f"native/shared/{name} -text" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


def test_the_setting_is_off_by_default_and_ticked_by_owners_defaults_only():
    import vf1_patcher as vp
    import vf1_patcher_gui as gui
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "FraternalTwins")
    assert row["label"] == "Fraternal Twins/Triplets" and row["default"] is False and row["category"] == "main"
    assert not row.get("files") and "FraternalTwins" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert "FraternalTwins" in vp.SELECT_ALL_OFF_SETTING_IDS
    assert "FraternalTwins" not in vp.select_all_selection(vp.manifest_settings(manifest))
    startup = SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert """    if (SettingOn(L"FraternalTwins", false))
        InstallFraternalTwins(SettingOn(L"CheatUpgrades", true));
""" in startup                                              # its own step, not part of Cheat Upgrades'


# ===================================================================== the real code
@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    exe = _vanilla_exe()
    tmp = tmp_path_factory.mktemp("fraternal")
    src, dll, script = tmp / "fraternal_harness.cpp", tmp / "fraternal_harness.dll", tmp / "build.bat"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    script.write_text("@echo off\r\n"
                      f'call "{VCVARS}" >nul || exit /b 1\r\n'
                      f'cl /nologo /O2 /MT /EHsc /W4 /WX /LD "{src}" /Fo"{tmp}\\\\" /Fe"{dll}" '
                      "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
                      encoding="ascii")
    r = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=_env())
    assert r.returncode == 0, r.stdout + r.stderr
    return exe, dll


class TwinsWorld(HistoryWorld):
    """The vanilla game with the harness DLL's family hooks. Every roll is random but the ones the patch makes itself
    (called from the DLL), which come from `ft` when it holds any."""

    def __init__(self, exe, dll, on=1, seed=1, cheats=1):
        self.on, self.rng, self.ft, self.asked = on, random.Random(seed), [], []
        super().__init__(exe, dll, install=False)
        self.e.call(self.e.dll_export("T_Install"), (cheats,))
        self.start_family(0, "Ann", FEMALE, 26)
        self.set_villager(1, "Bob", MALE, years=27, head=7, body=8)
        assert self.marry(0, 1) == 1
        for s in (0, 1):
            self.e.w32(self.villager(s) + FERTILITY, 0)

    def _win32(self):
        super()._win32()
        ini = self.e.imports["GetPrivateProfileIntW"]

        def profile_int(emu):
            return (self.on, 16) if emu.wstr(emu.arg(1)) == "FraternalTwins" else ini(emu)
        self.e.imports["GetPrivateProfileIntW"] = profile_int
        self.e.imports["SHGetSpecialFolderPathW"] = lambda emu: (emu.write(emu.arg(1), b"C\0:\0\\\0D\0\0\0"), (1, 16))[1]
        self.e.imports["CreateDirectoryW"] = lambda emu: (1, 8)

    def _seams(self):
        plain = self.e.seam_live

        def seam(addr, fn):
            if addr in (SPAWN_FULL, SPAWN_TWIN):            # the game's own
                return None
            return plain(addr, self.random if addr == GET_RANDOM else fn)
        self.e.seam_live = seam
        try:
            super()._seams()
        finally:
            self.e.seam_live = plain
        ptd = self.e.alloc(0x100)                           # the C library's per-thread data: its first locale
        self.e.w32(ptd + 0x68, self.e.r32(0x4FFA18))
        self.e.w32(ptd + 0x6C, self.e.r32(0x4FFBF8))
        plain(0x49D9E5, lambda emu: (ptd, 0))

    def random(self, emu):
        n = emu.arg(0)
        if emu.r32(emu.reg(UC_X86_REG_ESP)) >= 0x10000000:   # asked by the DLL
            self.asked.append(n)
            if self.ft:
                return self.ft.pop(0), 0
        return self.rng.randrange(max(n, 1)), 0

    def conceive(self, triplets=False, male=0, female=0, ft=()):
        self.ft, self.asked = list(ft), []
        self.e.call(self.e.dll_export("T_Arm"), (male, female, int(not triplets), int(triplets)))
        self.run(0x48EB99, 0x48EBB7, ebx=self.villager(1), edi=self.villager(0))
        return [s for s in (s32(self.e.r32(self.state + L.GAME_STATE_RESERVED_BABY + 4 * k)) for k in range(3))
                if s != -1]

    def person(self, slot):
        v = self.villager(slot)
        return (self.e.r32(v + SEX), self.e.r32(v + HEAD), self.e.r32(v + BODY), self.e.read(v + LIKES, 24))

    def called(self, site):
        return (site + 5 + struct.unpack("<i", self.e.read(site + 1, 4))[0]) & 0xFFFFFFFF


@pytest.fixture
def world(harness_dll):
    return lambda **kw: TwinsWorld(*harness_dll, **kw)


def groups(people):
    """Which babies are alike: "AAB" and so on."""
    seen = []
    return "".join("ABC"[seen.index(p) if p in seen else (seen.append(p), len(seen) - 1)[1]] for p in people)


def test_off_the_copies_are_the_games_own(world):
    w = world(on=0)
    assert w.called(SECOND) == w.called(THIRD) == SPAWN_TWIN
    babies = w.conceive(triplets=True)
    assert len(babies) == 3 and groups([w.person(b) for b in babies]) == "AAA" and w.asked == []


def test_it_works_without_cheat_upgrades(world):
    """No armed twins or triplets then: the game's own rolls, tried until twins and triplets have come."""
    got = collections.Counter()
    for seed in range(12):
        w = world(seed=seed, cheats=0)
        for s in (0, 1):
            w.e.w32(w.villager(s) + FERTILITY, 85 + 60)                       # the game's own: fertile parents have more
        babies = w.conceive(triplets=True)
        if len(babies) > 1:
            assert w.asked[0] == 2
        got[groups([w.person(b) for b in babies])] += 1
    assert got["AAA"] and got["ABC"], got


@pytest.mark.parametrize("ft,want", [((1,), "AA"), ((0,), "AB")])
def test_twins(world, ft, want):
    for seed in range(6):
        w = world(seed=seed)
        babies = w.conceive(ft=ft)
        assert len(babies) == 2 and w.asked == [2] and groups([w.person(b) for b in babies]) == want


@pytest.mark.parametrize("ft,want", [((1,), "AAA"), ((0, 1), "ABC"), ((0, 0, 0), "ABB"), ((0, 0, 1), "ABA"),
                                     ((0, 0, 2), "AAB")])
def test_triplets(world, ft, want):
    for seed in range(6):
        w = world(seed=seed)
        babies = w.conceive(triplets=True, ft=ft)
        assert len(babies) == 3 and w.asked == [2, 2, 3][:len(ft)]
        assert groups([w.person(b) for b in babies]) == want


def test_a_fraternal_baby_is_the_parents_baby_with_a_name_of_its_own(world):
    sexes = collections.Counter()
    for seed in range(40):
        w = world(seed=seed)
        a, b = w.conceive(ft=(0,))
        assert {w.person(s)[1] for s in (a, b)} <= set(range(50)) and {w.person(s)[2] for s in (a, b)} <= set(range(50))
        for s in (a, b):
            v = w.villager(s)
            assert w.e.r32(v + L.VILLAGER_AGE) == 0x28 and w.e.read(v + L.VILLAGER_PRESENT, 1) == b"\0"
            assert w.e.cstr(v + L.VILLAGER_NAME)
        sexes[w.person(b)[0]] += 1
    assert set(sexes) == {MALE, FEMALE} and min(sexes.values()) >= 8, sexes


@pytest.mark.parametrize("male,female", [(1, 0), (0, 1)])
def test_the_next_babies_one_shot_holds_for_every_baby(world, male, female):
    for seed in range(8):
        w = world(seed=seed)
        babies = w.conceive(triplets=True, male=male, female=female, ft=(0, 1))
        assert len(babies) == 3 and {w.person(b)[0] for b in babies} == {FEMALE if female else MALE}


def test_the_next_birth_rolls_again(world):
    w = world()
    first = w.conceive(ft=(0,))
    w.physiology()
    assert all(w.e.read(w.villager(b) + L.VILLAGER_PRESENT, 1) == b"\1" for b in first)
    second = w.conceive(ft=(1,))
    assert not set(first) & set(second) and w.asked == [2] and groups([w.person(b) for b in second]) == "AA"


def test_the_odds(world):
    """Every answer the rolls can give, counted: twins 1 in 2 alike; triplets 2 in 4 all alike, 1 in 4 two alike (each
    baby the odd one out once in 12), 1 in 4 all different."""
    w = world()
    roll = w.e.dll_export("T_Roll")
    names = {(0, 0): "all alike", (-1, -1): "all different", (-1, 1): "first", (-1, 0): "second", (0, -1): "third"}
    for babies, want in ((2, {"alike": 6, "different": 6}),
                         (3, {"all alike": 6, "all different": 3, "first": 1, "second": 1, "third": 1})):
        got = collections.Counter()
        for a in range(2):
            for b in range(2):
                for c in range(3):
                    r = w.e.call(roll, (babies, a, b, c))
                    second, third = (r >> 4 & 15) - 1, (r >> 8 & 15) - 1
                    got[("alike" if second == 0 else "different") if babies == 2 else names[second, third]] += 1
        assert got == want


# ===================================================================== the Birth record
class _Logs(HistoryWorld):
    pass


@pytest.mark.parametrize("sexes,heads,want", [
    ((0, 0, 0), (3, 3, 3), [None, None, None]),
    ((0, 1, 0), (3, 3, 9), ["Fraternal to Dee and Eve", "Fraternal to Cid and Eve", "Fraternal to Cid and Dee"]),
    ((1, 1, 0), (3, 3, 3), ["Identical to Dee; fraternal to Eve", "Identical to Cid; fraternal to Eve",
                            "Fraternal to Cid and Dee"])])
def test_the_birth_record_says_who_is_identical(logs_built, sexes, heads, want):  # noqa: F811
    w = _Logs(logs_built["exe"], logs_built["dll"])
    w.start_family(0, "Ann", FEMALE, 26)
    w.set_villager(1, "Bob", MALE, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    w.conceive(rolls=[0, 0], names=["Cid", "Dee", "Eve"])
    for slot, sex, head in zip(w.spawned, sexes, heads):
        w.e.w32(w.villager(slot) + SEX, sex)
        w.e.w32(w.villager(slot) + HEAD, head)
    w.physiology()
    births = [r for r in w.records() if "] Birth " in r.split("\n", 1)[0]]
    assert len(births) == 3
    for record, line in zip(births, want):
        assert "  Born as: Triplet\n" in record
        assert (f"  Born as: Triplet\n  Birth type: {line}\n" in record) if line else "Birth type" not in record
