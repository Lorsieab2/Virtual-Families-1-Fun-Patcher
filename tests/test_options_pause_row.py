"""The Settings popup's Pause Game row at a Time Controls speed (native/vf1fun/features.inc, InstallOptionsPauseRow).

The owner (2026-12-07, Virtual Families 2): "why is the pause button blank when i change time controls". Virtual
Families 1 has the same bug: the Settings popup's Draw 0x41D9C0 draws the Pause Game Yes/No boxes only for the stock
speeds (theGameState +0x1B180: 999 and up ticks Yes, exactly 10 ticks No, 0x41DB55..0x41DBE1), so at a Time Controls
speed (20, 5, 2, 1) neither box is drawn. Proved by running the REAL vanilla executable's own row in Unicorn
(tests/names_emu.py) and a harness DLL built from native/vf1fun/vf1fun.cpp:
* the stock row draws no box at 5 and both boxes at 10 and at 999 + 5;
* the DLL's Draw wrapper hands the stock Draw normal speed (10) while a Time Controls speed runs, so No is ticked
  (the game is not paused), and puts the real speed back right after;
* clicking No (the stock handler sets SetSpeed(10) and the field to 10) at a Time Controls speed, running or paused,
  goes back to that speed; Yes and the stock speeds are left to the game.
"""
import os
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

import kids_emu as K  # noqa: E402

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
SPEED = 0x1B180

HARNESS = r'''
#include "@SOURCE@"
static int gSeen = -1, gClick = 0;
static void __fastcall FakeDraw(void *dialog) { gSeen = *OptionsSpeedField(dialog); }
static bool __fastcall FakeMouse(void *dialog, void *, int, int, int) {
    gSeen = *OptionsSpeedField(dialog);
    if (gClick == 1) *OptionsSpeedField(dialog) += 999;                         // Yes
    if (gClick == 2) { SetSpeed(GameTime, 10); *OptionsSpeedField(dialog) = 10; }   // No (0x41E236)
    return true;
}
extern "C" __declspec(dllexport) void __cdecl T_Fakes() {
    OriginalOptionsDraw = (OptionsDrawFn)(void *)&FakeDraw;
    OriginalOptionsMouse = (OptionsMouseFn)(void *)&FakeMouse;
}
extern "C" __declspec(dllexport) int __cdecl T_Draw(void *dialog) { OptionsDraw(dialog); return gSeen; }
extern "C" __declspec(dllexport) int __cdecl T_Mouse(void *dialog, int click) {
    gClick = click;
    OptionsMouse(dialog, 0, 0, 0, 0);
    return gSeen;
}
extern "C" __declspec(dllexport) void __cdecl T_Install() { InstallOptionsPauseRow(); }
'''


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("pause_row")
    src = tmp_path / "pause_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "pause_harness.dll"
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


class World:
    def __init__(self, dll, vanilla_dir):
        import names_emu
        self.w = w = names_emu.NamesWorld(vanilla_dir / "Virtual Families.exe", dll, vanilla_dir, install=False)
        self.e = e = w.e
        e.imports.update({"GetCurrentProcess": lambda em: (0xFFFFFFFF, 0),
                          "FlushInstructionCache": lambda em: (1, 12)})
        self.images, self.speeds = [], []
        e.seam(0x4098C0, lambda em: (self.images.append(em.arg(0)), (0, 12))[1])    # the row's picture draws
        e.seam(0x422450, lambda em: (self.speeds.append(em.arg(0)), (0, 4))[1])     # CGameTime::SetSpeed
        self.state = e.alloc(SPEED + 0x200)
        self.dialog = e.alloc(0x200)
        e.w32(self.dialog + 0x70, self.state)

    def speed(self, value=None):
        if value is not None:
            self.e.w32(self.state + SPEED, value)
        return self.e.r32(self.state + SPEED)

    def stock_row(self) -> int:
        """The stock Pause Game row (0x41DB55 .. 0x41DBE1) on this dialog: how many boxes it draws."""
        self.images.clear()
        self.w.run_window(0x41DB55, 0x41DBE1, {K.UC_X86_REG_ESI: self.dialog}, esp=self.w.frame())
        return len(self.images)


@pytest.fixture
def world(harness_dll, vanilla_dir):
    w = World(harness_dll, vanilla_dir)
    w.e.call(w.e.dll_export("T_Fakes"))
    return w


@pytest.mark.parametrize("speed,boxes", [(10, 2), (999 + 10, 2), (999 + 5, 2), (5, 0), (2, 0), (1, 0), (20, 0)])
def test_the_stock_row_draws_the_boxes_only_at_stock_speeds(world, speed, boxes):
    world.speed(speed)
    assert world.stock_row() == boxes


@pytest.mark.parametrize("speed", [20, 5, 2, 1])
def test_the_draw_sees_normal_speed_at_a_time_controls_speed(world, speed):
    world.speed(speed)
    assert world.e.call(world.e.dll_export("T_Draw"), (world.dialog,)) == 10
    assert world.speed() == speed, "the real speed is put back"
    world.speed(10)
    assert world.stock_row() == 2, "what the stock row draws at 10: both boxes, No ticked"


@pytest.mark.parametrize("speed", [10, 999 + 10, 999 + 5])
def test_the_stock_speeds_are_drawn_as_they_are(world, speed):
    world.speed(speed)
    assert world.e.call(world.e.dll_export("T_Draw"), (world.dialog,)) == speed
    assert world.speed() == speed


@pytest.mark.parametrize("before,after", [(5, 5), (999 + 5, 5), (1, 1), (999 + 20, 20), (10, 10), (999 + 10, 10)])
def test_no_resumes_the_time_controls_speed(world, before, after):
    world.speed(before)
    world.e.call(world.e.dll_export("T_Mouse"), (world.dialog, 2))
    assert world.speed() == after
    assert world.speeds[-1] == after


def test_yes_pauses_as_the_game_does(world):
    world.speed(5)
    world.e.call(world.e.dll_export("T_Mouse"), (world.dialog, 1))
    assert world.speed() == 999 + 5 and world.speeds == []


def test_it_is_installed_on_the_stock_executable(harness_dll, vanilla_dir):
    w = World(harness_dll, vanilla_dir)
    w.e.call(w.e.dll_export("T_Install"))
    assert w.e.r32(0x4B5BF4) != 0x41D9C0 and w.e.r32(0x4B5BC8) != 0x41DF90
