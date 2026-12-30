"""Marriage candidates: Opposite sex / Same sex / Either (owner item #11), on the Family page, kept per family.

The Virtual Villagers Fun Patcher's own couples pair with a partner of any sex (New Believers' Heathens, "same sex
yes"); here it is a choice for the marriage proposal's candidates. The Family page's three radio buttons replace the
old Enable Same-Sex Marriage box, and the choice is kept in the family's "Slot N.ini" as SameSexMarriage:

    0  Opposite sex   the game's own candidate (the default; the old box unticked)
    1  Same sex       the head's own sex (the old box ticked)
    2  Either         the same or the opposite sex, 50% each: one GetRandom(2) for each candidate

A harness DLL built from native/vf1fun/vf1fun.cpp (native/build.bat's settings, /W4 /WX) runs on the REAL vanilla
executable in Unicorn (tests/kids_emu.py):

* the dating scene's own spawn call (0x43845F) is retargeted to CandidateSpawnWrapper, and each choice gives the
  candidate's sex for either head, with every roll of the game's GetRandom for Either (and no roll otherwise);
* the choice is read from and written to the family's sidecar file by the real LoadVillageState / SaveVillageState:
  old saves' 0 and 1 read exactly as before (any other old value, which the old box read as ticked, is Same sex);
* the Family page's radio buttons set it, and each change (never a click on the choice already made) is a Cheat record
  in the Family History log: "Marriage candidates: Opposite sex -> Either".

It needs the Visual Studio 2026 toolchain and VF1_VANILLA_DIR, so it skips elsewhere."""
from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
FAMILY = (ROOT / "native" / "vf1fun" / "family.inc").read_text(encoding="utf-8")
PAGE = (ROOT / "native" / "vf1fun" / "family_page.inc").read_text(encoding="utf-8")
FEATURES = (ROOT / "native" / "vf1fun" / "features.inc").read_text(encoding="utf-8")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

DATE_CANDIDATE = 0x43845F      # CDatingScene::GeneratePeepCandidate's SpawnPeep call (the proposal, and Reject's reroll)
SPAWN_PEEP = 0x48BC60          # SpawnSpecificPeep's three-argument wrapper (__thiscall: voice, gender, age)
GET_RANDOM = 0x403650          # ldwGameState::GetRandom (cdecl: n), rand() % n
VILLAGER_MANAGER = 0x5B8898
INVALID = 0xFFFFFFFF
MALE, FEMALE = 0, 1
OPPOSITE, SAME, EITHER = 0, 1, 2
WM_COMMAND, BN_CLICKED = 0x111, 0

HARNESS = r'''
#include "@SOURCE@"
static wchar_t gTWhat[200], gTDetail[400];
static int gTCheats;
static void __cdecl T_Cheat(int, const wchar_t *what, const wchar_t *detail) {
    ++gTCheats;
    wcsncpy_s(gTWhat, 200, what, _TRUNCATE);
    wcsncpy_s(gTDetail, 400, detail, _TRUNCATE);
}
static void __cdecl T_Event(int, int, int, int) {}
extern "C" __declspec(dllexport) int __cdecl T_Install() {
    return RetargetCall(0x43845F, 0x48BC60, (void *)&CandidateSpawnWrapper) ? 1 : 0;
}
// What the DLL's own CRT startup does when Windows loads it (the emulator loads the DLL without running it): wide
// printf's "%s" is a wide string, as SaveVillageState's rows expect.
extern "C" __declspec(dllexport) void __cdecl T_CrtStartup() {
    *__local_stdio_printf_options() |= _CRT_INTERNAL_PRINTF_LEGACY_WIDE_SPECIFIERS;
}
extern "C" __declspec(dllexport) void __cdecl T_Set(int m) { gVillage.sameSex = m; }
extern "C" __declspec(dllexport) int __cdecl T_Get() { return gVillage.sameSex; }
extern "C" __declspec(dllexport) void __cdecl T_Load(int slot) { LoadVillageState(slot); }
extern "C" __declspec(dllexport) void __cdecl T_Save(int slot) { SaveVillageState(slot); }
extern "C" __declspec(dllexport) void __cdecl T_Logs(int on) {
    LogsCheat = on ? &T_Cheat : 0;
    LogsEvent = on ? &T_Event : 0;
}
extern "C" __declspec(dllexport) int __cdecl T_Cheats() { return gTCheats; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_What() { return gTWhat; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Detail() { return gTDetail; }
extern "C" __declspec(dllexport) void __cdecl T_Click(int which) {
    FamilyProc((HWND)0x77, WM_COMMAND, MAKEWPARAM(ID_FA_CAND_OPPOSITE + which, BN_CLICKED), 0);
}
'''


def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


def _env():
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")


# ============================================================================ the source
def test_the_three_choices_replace_the_old_box():
    """Three radio buttons, in one group, in the Marriage box where Enable Same-Sex Marriage was; the Reroll box after
    them starts a group of its own, so the arrow keys stay among the three."""
    assert "Enable Same-Sex Marriage" not in PAGE and "ID_FA_SAMESEX" not in PAGE
    for words in ('TR_N(L"Marriage candidates:")', 'ID_FA_CAND_OPPOSITE, TR_N(L"Opposite sex")',
                  'ID_FA_CAND_SAME, TR_N(L"Same sex")', 'ID_FA_CAND_EITHER, TR_N(L"Either")'):
        assert words in PAGE, words
    assert "radio | WS_GROUP | WS_TABSTOP, 96, 36, 62, 12, ID_FA_CAND_OPPOSITE" in PAGE
    assert "check | WS_GROUP, 14, 50, 260, 12, ID_FA_REROLL" in PAGE
    assert "ID_FA_CAND_OPPOSITE, ID_FA_CAND_SAME, ID_FA_CAND_EITHER, ID_FA_REROLL" in PAGE      # one range, in order
    refresh = PAGE[PAGE.index("static void RefreshFamily("):]
    assert ("CheckRadioButton(dlg, ID_FA_CAND_OPPOSITE, ID_FA_CAND_EITHER, ID_FA_CAND_OPPOSITE + "
            "SavedCandidates(gVillage.sameSex));") in refresh[:refresh.index("\n}\n")]


def test_the_choice_is_the_old_key_and_its_writer_is_unchanged():
    """SameSexMarriage keeps its name and its one writer row; only the values it may hold grew (0, 1, 2)."""
    assert '{ L"SameSexMarriage", (unsigned)gVillage.sameSex }' in FEATURES
    assert ('v.sameSex = SavedCandidates(GetPrivateProfileIntW(L"Village", L"SameSexMarriage", 0, path));'
            in FEATURES)
    assert "enum { CANDIDATES_OPPOSITE = 0, CANDIDATES_SAME = 1, CANDIDATES_EITHER = 2 };" in FEATURES


def test_a_same_sex_couple_has_private_time_with_same_sex_or_either():
    """Private Adult Romantic Time: a same-sex couple cannot conceive whatever the choice, and is treated as such while
    the choice is Same sex or Either (any value but Opposite sex), as with the old box ticked."""
    private = FAMILY[FAMILY.index("static bool PrivateCoupleNow()"):]
    assert "if (sameSex) return gVillage.sameSex != 0;" in private[:private.index("\n}\n")]


# ============================================================================ the real code
@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp = tmp_path_factory.mktemp("candidates")
    src = tmp / "candidates_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp / "candidates_harness.dll"
    script = tmp / "build.bat"
    script.write_text("@echo off\r\n"
                      f'call "{VCVARS}" >nul || exit /b 1\r\n'
                      f'cl /nologo /O2 /MT /EHsc /W4 /WX /LD "{src}" /Fo"{tmp}\\\\" /Fe"{dll}" '
                      "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
                      encoding="ascii")
    r = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=_env())
    assert r.returncode == 0, r.stdout + r.stderr
    return dll


class World:
    """The real exe and the harness DLL; the game's SpawnPeep and GetRandom are seams that note what they were asked."""

    def __init__(self, dll):
        pytest.importorskip("pefile")
        pytest.importorskip("unicorn")
        import kids_emu
        e = self.e = kids_emu.Emu(_vanilla_exe(), dll)
        self.spawned: list[tuple[int, int, int]] = []     # (voice, gender, age) of each SpawnPeep
        self.rolls: list[int] = []                         # the n of each GetRandom(n)
        self.roll_answers: list[int] = []                  # what the next GetRandom calls answer
        self.ini: dict[str, int] = {}                      # [Village] keys GetPrivateProfileIntW answers
        self.sections: list[tuple[str, str, str]] = []     # (section, text, path) of each WritePrivateProfileSectionW
        self.checked = -1                                  # the control id IsDlgButtonChecked says is checked

        def spawn(emu):
            self.spawned.append((emu.arg(0), emu.arg(1), emu.arg(2)))
            return 9, 12

        def rand(emu):
            self.rolls.append(emu.arg(0))
            return self.roll_answers.pop(0), 0

        def path(emu):                                     # SHGetSpecialFolderPathW(hwnd, out, csidl, create)
            emu.write(emu.arg(1), "C:\\Docs".encode("utf-16-le") + b"\0\0")
            return 1, 16

        def module_name(emu):                              # GetModuleFileNameW(module, out, size)
            text = "C:\\Game\\Virtual Families.exe"
            emu.write(emu.arg(1), text.encode("utf-16-le") + b"\0\0")
            return len(text), 12

        def profile_int(emu):                              # GetPrivateProfileIntW(section, key, default, path)
            key = emu.wstr(emu.arg(1))
            return self.ini.get(key, emu.arg(2)), 16

        def write_section(emu):                            # WritePrivateProfileSectionW(section, text, path)
            at, lines = emu.arg(1), []
            while True:
                line = emu.wstr(at)
                if not line:
                    break
                lines.append(line)
                at += 2 * (len(line) + 1)
            self.sections.append((emu.wstr(emu.arg(0)), "\n".join(lines), emu.wstr(emu.arg(2))))
            return 1, 12

        def virtual_protect(emu):
            if emu.arg(3):
                emu.w32(emu.arg(3), 0x40)
            return 1, 16

        def lstrcpy(emu):                                  # lstrcpyW(out, text)
            emu.write(emu.arg(0), emu.wstr(emu.arg(1)).encode("utf-16-le") + b"\0\0")
            return emu.arg(0), 8

        e.seam(SPAWN_PEEP, spawn)
        e.seam(GET_RANDOM, rand)
        e.imports.update({
            "SHGetSpecialFolderPathW": path, "GetModuleFileNameW": module_name, "CreateDirectoryW": lambda emu: (1, 8),
            "lstrlenW": lambda emu: (len(emu.wstr(emu.arg(0))), 4), "lstrcpyW": lstrcpy,
            "GetPrivateProfileIntW": profile_int, "WritePrivateProfileSectionW": write_section,
            "VirtualProtect": virtual_protect, "FlushInstructionCache": lambda emu: (1, 12),
            "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
            "GetDlgItemTextW": lambda emu: (0, 16),
            "GetFileAttributesExA": lambda emu: (0, 12),       # no Patcher folder: the names before the short ones
            "GetLastError": lambda emu: (2, 0),                # ERROR_FILE_NOT_FOUND
            "CreateDirectoryA": lambda emu: (1, 8),
            "IsDlgButtonChecked": lambda emu: (1 if emu.arg(1) == self.checked else 0, 8),
        })

    def export(self, name, *args):
        return self.e.call(self.e.dll_export(name), args)

    def candidate(self, head_sex: int, rolls=()) -> int:
        """The dating scene's own call at 0x43845F, as it makes it: SpawnPeep(-1, the opposite of the head's sex, age)
        on the villager manager. The candidate's sex SpawnPeep was asked for."""
        self.roll_answers = list(rolls)
        target = (DATE_CANDIDATE + 5 + struct.unpack("<i", self.e.read(DATE_CANDIDATE + 1, 4))[0]) & 0xFFFFFFFF
        before = len(self.spawned)
        assert self.e.call(target, (INVALID, 1 - head_sex, 26 * 20), ecx=VILLAGER_MANAGER) == 9
        assert len(self.spawned) == before + 1 and not self.roll_answers
        voice, gender, age = self.spawned[-1]
        assert voice == INVALID and age == 26 * 20                  # only the sex is the patcher's
        return gender


@pytest.fixture
def world(harness_dll):
    w = World(harness_dll)
    w.export("T_CrtStartup")
    assert w.export("T_Install") == 1
    return w


def test_the_proposals_spawn_call_reaches_the_wrapper(world):
    target = (DATE_CANDIDATE + 5 + struct.unpack("<i", world.e.read(DATE_CANDIDATE + 1, 4))[0]) & 0xFFFFFFFF
    assert target != SPAWN_PEEP and world.e.dll.OPTIONAL_HEADER.ImageBase <= target


@pytest.mark.parametrize("head", [MALE, FEMALE])
def test_opposite_sex_is_the_games_own_candidate(world, head):
    world.export("T_Set", OPPOSITE)
    assert world.candidate(head) == 1 - head
    assert world.rolls == []                                       # no roll: the game's own odds are untouched


@pytest.mark.parametrize("head", [MALE, FEMALE])
def test_same_sex_is_always_the_heads_own_sex(world, head):
    world.export("T_Set", SAME)
    for _ in range(3):
        assert world.candidate(head) == head
    assert world.rolls == []


@pytest.mark.parametrize("head", [MALE, FEMALE])
def test_either_rolls_once_for_each_candidate_half_and_half(world, head):
    """GetRandom(2) is rand() % 2: of the 32,768 rand() values, 16,384 give 0 (the same sex) and 16,384 give 1 (the
    opposite sex), so 50% each. A new candidate (Reject with Allow Reroll calls the same GeneratePeepCandidate, so
    the same call) rolls again."""
    world.export("T_Set", EITHER)
    assert world.candidate(head, rolls=[0]) == head
    assert world.candidate(head, rolls=[1]) == 1 - head
    assert world.candidate(head, rolls=[1]) == 1 - head
    assert world.candidate(head, rolls=[0]) == head
    assert world.rolls == [2, 2, 2, 2]
    outcomes = {v: sum(1 for r in range(32768) if r % 2 == v) for v in (0, 1)}
    assert outcomes == {0: 16384, 1: 16384}


@pytest.mark.parametrize("saved, read", [(None, OPPOSITE), (0, OPPOSITE), (1, SAME), (2, EITHER),
                                         (3, SAME), (-1, SAME), (7, SAME)])
def test_the_saved_choice_reads_as_before_and_either_is_new(world, saved, read):
    """The family's Slot N.ini: no key (a new family, or a save from before) is Opposite sex; 0 and 1 are the old box
    unticked and ticked; 2 is Either; any other value, which the old box read as ticked, is Same sex."""
    if saved is not None:
        world.ini["SameSexMarriage"] = saved & 0xFFFFFFFF
    world.export("T_Load", 1)
    assert world.export("T_Get") == read
    world.export("T_Save", 1)
    section, text, path = world.sections[-1]
    assert section == "Village" and path.endswith("\\Virtual Families 1 Patcher Data\\Slot 1.ini")
    assert f"SameSexMarriage={read}" in text.split("\n")


@pytest.mark.parametrize("choice", [OPPOSITE, SAME, EITHER])
def test_each_choice_is_saved_and_loaded_again(world, choice):
    world.export("T_Set", choice)
    world.export("T_Save", 2)
    text = world.sections[-1][1]
    assert f"SameSexMarriage={choice}" in text.split("\n")
    world.ini["SameSexMarriage"] = choice
    world.export("T_Set", 99)
    world.export("T_Load", 2)
    assert world.export("T_Get") == choice


def test_each_change_on_the_family_page_is_logged(world):
    world.export("T_Logs", 1)
    world.export("T_Set", OPPOSITE)
    words = ("Opposite sex", "Same sex", "Either")
    steps = [EITHER, SAME, OPPOSITE, SAME, EITHER]
    before = OPPOSITE
    for n, choice in enumerate(steps, 1):
        world.checked = 701 + choice                               # ID_FA_CAND_OPPOSITE + choice
        world.export("T_Click", choice)
        assert world.export("T_Get") == choice
        assert world.export("T_Cheats") == n
        assert world.e.wstr(world.export("T_What")) == "Family: Marriage, Babies and Children"
        assert world.e.wstr(world.export("T_Detail")) == f"Marriage candidates: {words[before]} -> {words[choice]}\n"
        before = choice
    # a click on the choice already made changes nothing and writes nothing
    world.export("T_Click", EITHER)
    assert world.export("T_Get") == EITHER and world.export("T_Cheats") == len(steps)
    # a button Windows reports as not checked (BN_CLICKED without the check) is not a choice
    world.checked = -1
    world.export("T_Click", OPPOSITE)
    assert world.export("T_Get") == EITHER and world.export("T_Cheats") == len(steps)


def test_without_the_family_history_log_the_choice_still_changes(world):
    world.export("T_Logs", 0)
    world.export("T_Set", OPPOSITE)
    world.checked = 701 + SAME
    world.export("T_Click", SAME)
    assert world.export("T_Get") == SAME and world.export("T_Cheats") == 0


def test_the_page_ids_start_where_the_old_box_was():
    """ID_FA_CAND_OPPOSITE is 701 (the test above clicks 701 + choice): the old box's id, first after the status."""
    assert "enum { ID_FA_STATUS = 700, ID_FA_CAND_OPPOSITE, ID_FA_CAND_SAME, ID_FA_CAND_EITHER," in PAGE
