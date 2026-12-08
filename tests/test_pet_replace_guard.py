"""Fix Vanilla Game Bugs: a new pet never empties a save's pets without asking (vf1fun.dll, InstallPetReplaceGuard).

The owner's rule: nothing may lose game data. All Three Pets at Once (vf1pets.dll) can leave a save with two or three
pets. With that patch off, the original drop of a Pet Cat / Dog / Turtle (0x443DB4) asks "Replace your current pet?"
only when pet 0 is there, then empties all thirty pets (CPetManager::Reset 0x434260): with pet 0 gone and others left
they vanished without a word. The guard asks whenever there is any pet: one pet, the game's own question; two or
more, a Yes / No window (No the default) that says all of them go.

A small harness DLL includes native/vf1fun/vf1fun.cpp and exports the installer; the vanilla drop handler then runs
for real from 0x443DB4 in unicorn (tests/kids_emu.py), with the game's question, the manager's Reset and SpawnPet as
recording stand-ins."""
import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
CPP = SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

MANAGER, FIRST, SIZE = 0x513CC0, 0x513CC0 + 0x2BE4, 0x2BD8
PRESENT, KIND = 0x1BE4, 0x1BE0
CAT, DOG, TURTLE = 0, 1, 2
DROP, CANCEL, AFTER_SPAWN = 0x443DB4, 0x442E63, 0x443DF8
QUESTION, MANAGER_RESET, SPAWN, PET_EXISTS = 0x41D1F0, 0x434260, 0x434780, 0x434720

HARNESS = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) int __cdecl T_InstallPetGuard() { return InstallPetReplaceGuard() ? 1 : 0; }
'''


def pet(slot):
    return FIRST + slot * SIZE


# ===================================================================== always
def test_the_guard_is_part_of_fix_vanilla_game_bugs_and_never_with_vf1pets():
    start = CPP[CPP.index("VF1Fun_Startup() {"):]
    assert 'if (SettingOn(L"FixVanillaGameBugs", true) && !PetsList)\n        InstallPetReplaceGuard();' in start
    assert start.index("LoadPetsCompanion();") < start.index("InstallPetReplaceGuard();")
    body = CPP[CPP.index("static bool InstallPetReplaceGuard() {"):]
    body = body[:body.index("\n}\n")]
    assert "RedirectCall(0x443DBA, 0x434720, (void *)&GuardAnyPet)" in body
    assert "RedirectCall(0x443DC9, 0x41D1F0, (void *)&GuardReplaceQuestion)" in body
    assert "WriteCode(0x443DBA, before, 5);" in body                     # both, or neither
    m = json_manifest_fix()
    assert "never empties the family's pets without asking" in m


def json_manifest_fix():
    import json
    rows = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))["settings"]
    return next(r for r in rows if r["id"] == "FixVanillaGameBugs")["description"]


# ===================================================================== emulated
def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("pet_guard")
    src = tmp_path / "pet_guard_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "pet_guard_harness.dll"
    script = tmp_path / "build_harness.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W3 /LD "{src}" /Fo"{tmp_path}\\\\" /Fe"{dll}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) \
        / "Microsoft Visual Studio" / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    return dll


class Drop:
    """The vanilla exe and the harness: the drop handler from 0x443DB4, with or without the guard."""

    def __init__(self, harness_dll, guard=True):
        pytest.importorskip("unicorn")
        import kids_emu
        self.e = e = kids_emu.Emu(_vanilla_exe(), harness_dll)
        self.questions = []          # the game's own question (owner, text, a, b)
        self.game_answer = 0         # its answer: 0 goes on, 1 keeps
        self.emptied = 0
        self.spawned = []

        def protect(emu):
            emu.w32(emu.arg(3), 0x20)
            return 1, 16
        e.imports.update({"VirtualProtect": protect, "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
                          "FlushInstructionCache": lambda emu: (1, 12)})

        def question(emu):
            self.questions.append(tuple(emu.arg(i) for i in range(4)))
            return self.game_answer, 0                                      # cdecl: the caller pops

        def reset(emu):                                                     # empties all thirty, as the game's
            assert emu.ecx == MANAGER
            self.emptied += 1
            for s in range(30):
                emu.write(pet(s) + PRESENT, b"\0")
            return 0, 0

        def spawn(emu):
            self.spawned.append(emu.arg(0))
            return 0, 12
        e.seam(QUESTION, question)
        e.seam(MANAGER_RESET, reset)
        e.seam(SPAWN, spawn)
        self.installed = e.call(e.dll_export("T_InstallPetGuard")) if guard else 0

    def give(self, slot, kind):
        self.e.write(pet(slot) + PRESENT, b"\1")
        self.e.w32(pet(slot) + KIND, kind)

    def pets(self):
        return {s: self.e.r32(pet(s) + KIND) for s in range(30) if self.e.read(pet(s) + PRESENT, 1) != b"\0"}

    def drop(self, kind, window_yes=False):
        """One drop of a pet item; True when it went on (the pets emptied and the new one made)."""
        from unicorn import UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_EBX, UC_X86_REG_EDI, UC_X86_REG_ESI, UC_X86_REG_ESP
        e = self.e
        e.messagebox_answer = 6 if window_yes else 7                       # IDYES / IDNO
        e.calls.clear()
        for reg, v in ((UC_X86_REG_EBX, 0), (UC_X86_REG_ESI, kind), (UC_X86_REG_EDI, 0x1234),
                       (UC_X86_REG_ESP, e.sp_top - 0x400)):
            e.setreg(reg, v)
        stopped = []
        h = e.uc.hook_add(UC_HOOK_CODE, lambda uc, a, size, user: (stopped.append(a), uc.emu_stop()),
                          begin=CANCEL, end=CANCEL)
        try:
            e.uc.emu_start(DROP, AFTER_SPAWN, count=100_000)
        finally:
            e.uc.hook_del(h)
        return not stopped

    def windows(self):
        return [c for c in self.e.calls if c[0] == "MessageBoxW"]


def test_it_installs(harness_dll):
    d = Drop(harness_dll)
    assert d.installed == 1
    assert d.e.read(0x443DBA, 1) == b"\xE8" and d.e.read(0x443DC9, 1) == b"\xE8"


def test_three_pets_are_asked_about_and_no_keeps_all_three(harness_dll):
    d = Drop(harness_dll)
    for s, k in ((0, CAT), (1, DOG), (2, TURTLE)):
        d.give(s, k)
    assert d.drop(DOG, window_yes=False) is False
    assert d.pets() == {0: CAT, 1: DOG, 2: TURTLE} and d.emptied == 0 and d.spawned == []
    (_, text, title), = d.windows()
    assert "Your family has 3 pets (Cat, Dog and Turtle)" in text and "ALL of them" in text
    assert d.questions == []                                            # the window, not "your current pet"
    assert d.drop(DOG, window_yes=True) is True                         # Yes: the original game's own replace
    assert d.emptied == 1 and d.spawned == [DOG]


def test_pet_0_empty_with_others_left_is_asked(harness_dll):
    d = Drop(harness_dll)
    d.give(1, DOG)
    d.give(2, TURTLE)
    assert d.drop(CAT) is False
    assert d.pets() == {1: DOG, 2: TURTLE} and d.emptied == 0
    assert "Your family has 2 pets (Dog and Turtle)" in d.windows()[0][1]


def test_one_pet_away_from_pet_0_gets_the_games_own_question(harness_dll):
    d = Drop(harness_dll)
    d.give(4, TURTLE)
    d.game_answer = 1                                                    # the game's No
    assert d.drop(CAT) is False and d.pets() == {4: TURTLE}
    assert len(d.questions) == 1 and d.questions[0][1:] == (0x10, 0, 1) and d.windows() == []


def test_a_one_pet_save_behaves_as_the_original_game(harness_dll):
    for guard in (True, False):
        d = Drop(harness_dll, guard=guard)
        d.give(0, DOG)
        d.game_answer = 1
        assert d.drop(CAT) is False and d.pets() == {0: DOG}
        d.game_answer = 0
        assert d.drop(CAT) is True and d.emptied == 1 and d.spawned == [CAT]
        assert [q[1:] for q in d.questions] == [(0x10, 0, 1)] * 2 and d.windows() == []
        d2 = Drop(harness_dll, guard=guard)                              # no pet: no question at all
        assert d2.drop(TURTLE) is True and d2.questions == [] and d2.windows() == []


def test_without_the_guard_the_original_game_empties_them_silently(harness_dll):
    """The bug itself, on the vanilla code: pet 0 empty, two pets left, no question, both gone."""
    d = Drop(harness_dll, guard=False)
    d.give(1, DOG)
    d.give(2, TURTLE)
    assert d.drop(CAT) is True
    assert d.questions == [] and d.windows() == [] and d.emptied == 1


def test_the_guard_never_chains_onto_vf1pets(harness_dll):
    import struct
    d = Drop(harness_dll, guard=False)
    other = d.e.alloc(16)                                               # vf1pets.dll's hook already there
    d.e.write(0x443DBA, b"\xE8" + struct.pack("<i", other - (0x443DBA + 5)))
    assert d.e.call(d.e.dll_export("T_InstallPetGuard")) == 0
    assert d.e.read(0x443DC9, 5)[1:] == struct.pack("<i", QUESTION - (0x443DC9 + 5))
    assert re.search(r"static int __cdecl GuardReplaceQuestion", CPP)
