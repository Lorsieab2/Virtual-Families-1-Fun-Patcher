"""Fix Vanilla Game Bugs: "Drag {him/her} to the computer to read message!" is shown with its placeholder.

Clicking the computer with nobody under the mouse shows eString_DropPeepForEmail (id 0x3CD) through the hint line's
setter 0x44E8C0 (ecx 0x56B6F0), which copies the string as it is. vf1fun.dll sends that one call (0x447100) through
DropHintShow, which fills each "{a/b}" with the man's word or the woman's: the family member selected before the
click (kept by a detour at 0x4470C8, before the click clears it at 0x4470CE), else the one family member at home;
with no one to name, "him/her" without its braces. A translation's "{le/la}" is filled the same way. No exe byte
changes: the DLL writes the call and the jump in memory, after checking the stock bytes.

The source and vanilla-byte checks run everywhere they can; the emulated ones run the game's own code at 0x4470C5 and
0x4470F4 with the DLL in one unicorn address space (tests/kids_emu.py), the setter replaced by a seam that copies the
stock string (the game's string table is not loaded in the emulator)."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
CPP = SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

HINT = 0x56B6F0
STOCK = b"Drag {him/her} to the computer to read message!"
VILLAGER0 = 0x5B8898 + 0x14640
VILLAGER_SIZE = 0x145FC

HARNESS = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) void __cdecl T_Install() { InstallDropHintFix(); }
extern "C" __declspec(dllexport) int __cdecl T_Person() { return gDropHintPerson; }
'''


def _function(name):
    m = re.search(r"static void %s\(\) \{.*?\n\}\n" % name, CPP, re.S)
    assert m, name + " is missing from vf1fun.cpp"
    return m.group(0)


# ===================================================================== always
def test_the_fix_is_part_of_fix_vanilla_game_bugs_and_checks_the_stock_bytes():
    block = re.search(r'if \(SettingOn\(L"FixVanillaGameBugs", true\)\) \{(.*?)\}', CPP, re.S).group(1)
    assert "InstallDropHintFix();" in block and CPP.count("InstallDropHintFix();") == 1
    body = _function("InstallDropHintFix")
    assert "0x8B, 0x88, 0x08, 0xB3, 0x01, 0x00" in body             # mov ecx, [eax + 0x1B308]
    assert "if (!BytesAre(0x4470F6, call, sizeof call)) return;" in body
    assert "RedirectCall(0x447100, 0x44E8C0, (void *)&DropHintShow)" in body
    assert "InstallJump(0x4470C8, stock, sizeof stock, (void *)&DropHintPersonDetour);" in body


# ===================================================================== the vanilla exe
def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


@pytest.fixture(scope="module")
def image():
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(_vanilla_exe()))
    img = pe.get_memory_mapped_image()
    return lambda va, n: bytes(img[va - 0x400000:va - 0x400000 + n])


def test_the_stock_string_and_the_one_call_that_shows_it(image):
    # the string table's entry 0x3CD (0x4F5618, 16 bytes each): its text is the placeholder, as shipped
    entry = image(0x4F5618 + 0x3CD * 16, 16)
    text = int.from_bytes(entry[8:12], "little")
    assert int.from_bytes(entry[:4], "little") == 0x3CD
    assert image(text, len(STOCK) + 1) == STOCK + b"\0"
    # mov eax, [ebx+0x14]; mov ecx, [eax+0x1B308]; mov [eax+0x1B30C], ecx (the click clears the selection)
    assert image(0x4470C5, 15) == bytes.fromhex("8b4314" "8b8808b30100" "89880cb30100")
    # push -1; push 0x3CD; mov ecx, 0x56B6F0; call 0x44E8C0
    site = image(0x4470F4, 17)
    assert site[:2] == b"\x6a\xff" and site[2:7] == bytes.fromhex("68cd030000") and site[7:12] == bytes.fromhex("b9f0b65600")
    assert site[12] == 0xE8 and 0x447105 + int.from_bytes(site[13:17], "little", signed=True) == 0x44E8C0


# ===================================================================== emulated
@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("drop_hint")
    src = tmp_path / "drop_hint_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "drop_hint_harness.dll"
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


@pytest.fixture
def emu(harness_dll):
    exe = _vanilla_exe()
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(exe, harness_dll)
    e.protects = []

    def virtual_protect(emu):
        if emu.arg(2) == 0x40:
            emu.protects.append((emu.arg(0), emu.arg(1)))
        emu.w32(emu.arg(3), 0x20)
        return 1, 16
    e.imports.update({
        "VirtualProtect": virtual_protect,
        "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
        "FlushInstructionCache": lambda emu: (1, 12),
    })
    e.hint_text = STOCK

    def setter(emu):                      # 0x44E8C0 (thiscall, ret 8): the string copied as it is
        assert emu.arg(0) == 0x3CD and emu.arg(1) == 0xFFFFFFFF
        emu.write(emu.ecx, emu.hint_text + b"\0")
        return None, 8
    e.seam_live(0x44E8C0, setter)
    return e


def _villager(e, i, *, present=True, female=False, away=False):
    v = VILLAGER0 + i * VILLAGER_SIZE
    e.write(v + 0x13574, b"\x01" if present else b"\x00")
    e.w32(v + 0x2AE0, 1 if present else 0)
    e.write(v + 0x13578, b"\x01" if away else b"\x00")
    e.w32(v + 0x2A38, 1 if female else 0)


def _click_computer(e, selected):
    """The game's own code: the click on the computer (0x4470C5..0x4470D4), then its hint (0x4470F4..0x447105)."""
    from unicorn.x86_const import UC_X86_REG_EBX, UC_X86_REG_ESP
    state = e.alloc(0x1B310)
    e.w32(state + 0x1B308, 0xFFFFFFFF)               # nobody under the mouse
    e.w32(state + 0x1B30C, selected & 0xFFFFFFFF)    # the family member selected before the click
    scene = e.alloc(0x100)
    e.w32(scene + 0x14, state)
    e.setreg(UC_X86_REG_EBX, scene)
    e.setreg(UC_X86_REG_ESP, e.sp_top - 0x200)
    e.uc.emu_start(0x4470C5, 0x4470D4, count=100)
    assert e.r32(state + 0x1B30C) == 0xFFFFFFFF      # the click still clears the selection, as the game does
    e.uc.emu_start(0x4470F4, 0x447105, count=10_000)
    return e.cstr(HINT)


def test_stock_game_shows_the_placeholder(emu):
    assert _click_computer(emu, 2) == STOCK.decode()


def test_the_fix_is_written_in_memory_after_checking_the_stock_bytes(emu):
    emu.call(emu.dll_export("T_Install"))
    assert emu.read(0x447100, 1) == b"\xE8" and emu.read(0x4470C8, 1) == b"\xE9"
    assert emu.read(0x4470CD, 1) == b"\x90"
    assert sorted(a for a, _n in emu.protects) == [0x4470C8, 0x447100]
    emu.call(emu.dll_export("T_Install"))            # a second Startup: nothing written again
    assert len(emu.protects) == 2


def test_the_selected_family_member_names_the_hint(emu):
    emu.call(emu.dll_export("T_Install"))
    _villager(emu, 0, female=False)
    _villager(emu, 1, female=True)
    assert _click_computer(emu, 1) == "Drag her to the computer to read message!"
    assert emu.call(emu.dll_export("T_Person")) == 1
    assert _click_computer(emu, 0) == "Drag him to the computer to read message!"


def test_with_no_one_selected_the_one_at_home_or_no_braces(emu):
    emu.call(emu.dll_export("T_Install"))
    _villager(emu, 0, female=True)
    _villager(emu, 1, female=False, away=True)        # at college: not at home
    assert _click_computer(emu, -1) == "Drag her to the computer to read message!"
    assert _click_computer(emu, 1) == "Drag her to the computer to read message!"   # selected but away
    _villager(emu, 2, female=False)
    assert _click_computer(emu, -1) == "Drag him/her to the computer to read message!"


def test_a_translation_is_filled_the_same_way_and_other_braces_are_kept(emu):
    emu.call(emu.dll_export("T_Install"))
    _villager(emu, 0, female=True)
    emu.hint_text = "Faites-{le/la} glisser jusqu\u2019\u00e0 l\u2019ordinateur, {name} !".encode("cp1252")
    assert emu.read(HINT, 1)                           # mapped
    _click_computer(emu, 0)
    assert emu.read(HINT, 60).split(b"\0")[0] == \
        "Faites-la glisser jusqu\u2019\u00e0 l\u2019ordinateur, {name} !".encode("cp1252")
