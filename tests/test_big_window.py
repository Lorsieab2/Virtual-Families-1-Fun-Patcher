"""Big Game Window (1024x768) (vf1bigwindow.dll, native/vf1bigwindow): the game's window opens at 1024x768 and comes
back at 1024x768 after full screen, with Sharp Full Screen Picture (AI 4K Filter) on or off (the owner, 2026-12-05: "Wow
I like how VF1's window's so big! I want that for all games!!"; asked whether always, even with the 4K filter off:
"Always big").

* The row: on by default, a Main Patch (so Select All Patches and Owner's Defaults tick it), needs Fix Vanilla Game
  Bugs, installs vf1bigwindow.dll; its guides; vf1fun.dll's loader (after vf1fsmouse.dll).
* The DLL's source: two import entries, the same window-size code vf1sharp.dll had, and nothing without the mouse fix.
* The game (vanilla executable, static): the two SDL_SetWindowSize calls it checks are calls of that import, each
  followed by SDL_SetWindowPosition, both with the size and place the game keeps.
* The harness native/vf1bigwindow/big_window_harness.c maps the vanilla executable into its process, makes the game's
  window through the game's own imports on a private desktop nobody sees, starts vf1fsmouse.dll and this companion's
  test builds as vf1fun.dll starts them (vf1sharp.dll never loaded: the filter OFF), and runs the game's OWN event
  pump: the window is 1024x768 about the old middle, the game reads the picture's own pixel under the pointer in it,
  in full screen and after full screen (1024x768 again); without the mouse fix, with someone else's hook or with a
  changed call site nothing is installed. The game's files are never part of the repository: these use
  VF1_VANILLA_DIR's and skip without it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from conftest import MANIFEST, ROOT

import vf1_patcher as vp
import vf1_patcher_gui as gui

NATIVE = ROOT / "native" / "vf1bigwindow"
SOURCE = (NATIVE / "vf1bigwindow.c").read_text(encoding="utf-8")
CPP = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
SDL_SHA256 = "D197286029C12F95C519BB7F7E41D07C20CA134E66FD7E2B59015ED11551FABD"
ROW_ID = "BigGameWindow"


def row() -> dict:
    return next(s for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"] if s["id"] == ROW_ID)


# ===================================================================== the row, its defaults and its guides
def test_the_row_ships_the_dll_on_by_default():
    r = row()
    assert r["label"] == "Big Game Window (1024x768)"
    assert r["default"] is True and r["category"] == "main"
    assert r["requires"] == ["FixVanillaGameBugs"]           # its mouse fix maps the mouse in a bigger window
    assert r["files"] == [{"source": "vf1bigwindow.dll", "target": "Virtual Families 1 Patcher Files/vf1bigwindow.dll"}]
    assert "**Needs Fix Vanilla Game Bugs**" in r["description"]
    assert "whether Sharp Full Screen Picture (AI 4K Filter) is on or off" in r["description"]
    assert "comes back at 1024x768 after full screen" in r["description"]
    assert "(TEST)" not in r["description"]


def test_it_sits_just_before_the_filter():
    ids = [s["id"] for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"]]
    assert ids.index(ROW_ID) + 1 == ids.index("SharpPicture")


def test_default_patches_owners_defaults_and_select_all_tick_it():
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    assert settings[ROW_ID].default and not settings[ROW_ID].experimental      # Default Patches, Select All
    assert ROW_ID not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS                     # Owner's Defaults
    every = vp.resolve_enabled_settings(settings, vp.build_parser().parse_args(
        ["apply", "--output-dir", "x", "--enable-all"]))
    assert ROW_ID in every


def test_big_window_is_on_in_both_presets_whatever_the_filter():
    """The owner, 2026-12-08: "... But keep the big windows patch": this row is on in Default Patches and Owner's
    Defaults; the filter is off in Default Patches and on in Owner's Defaults (2026-12-09: "ok when you do the final
    release and any updates in place = 50% strength 4k filter")."""
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    assert not settings["SharpPicture"].default and "SharpPicture" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert settings[ROW_ID].default and ROW_ID not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert settings[ROW_ID].requires == ("FixVanillaGameBugs",)
    assert "FixVanillaGameBugs" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS


def test_without_fix_vanilla_game_bugs_it_is_inactive():
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    report = vp.effective_settings_report(settings, {ROW_ID})
    assert ROW_ID not in report["enabled"] and "Fix Vanilla Game Bugs" in report["inactive"][ROW_ID]
    report = vp.effective_settings_report(settings, {ROW_ID, "FixVanillaGameBugs"})
    assert ROW_ID in report["enabled"]


def test_the_guides_name_it():
    guide = json.loads((ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8"))
    lines = next(p["guide"] for p in guide["patches"] if ROW_ID in p["ids"])
    assert any("1024x768" in line for line in lines) and any("Fix Vanilla Game Bugs" in line for line in lines)
    assert any("Sharp Full Screen Picture" in line for line in lines)
    text = (ROOT / "release" / "How to Use.txt").read_text(encoding="utf-8")
    assert "Big Game Window (1024x768) (on by default)" in text
    log = (ROOT / "release" / "Transparency Log.txt").read_text(encoding="utf-8")
    assert "vf1bigwindow.dll: only while Big Game Window (1024x768) is on" in log


def test_vf1fun_starts_it_after_the_mouse_fix():
    start = 'LoadFixCompanion(L"vf1bigwindow.dll", "VF1BigWindow_Startup");'
    assert CPP.count('L"vf1bigwindow.dll"') == 1
    assert re.search(r'if \(SettingOn\(L"BigGameWindow", true\)\)\s+' + re.escape(start), CPP)
    assert CPP.index('LoadFixCompanion(L"vf1fsmouse.dll"') < CPP.index(start)
    assert CPP.index('LoadFixCompanion(L"vf1sharp.dll"') < CPP.index(start)


def test_it_shows_no_text():
    import vf1_patch_text
    assert vf1_patch_text.DLLS["vf1bigwindow"] is False
    assert vf1_patch_text.shows_text("vf1bigwindow") == []


# ===================================================================== the DLL's source
def test_it_changes_only_two_import_entries():
    for never in ("WriteProcessMemory", "VirtualAlloc", "CreateFile", "WriteFile", "OutputDebugString", "printf",
                  "MessageBox", "SetWindowsHookEx", "LoadLibrary", "SetProcessDpiAware", "GetPrivateProfile"):
        assert never not in SOURCE, never
    assert "#define BW_FRAME_W 800" in SOURCE and "#define BW_FRAME_H 600" in SOURCE
    assert "#define BW_WINDOW_W 1024" in SOURCE and "#define BW_WINDOW_H 768" in SOURCE
    assert "static const unsigned int BW_SIZE_CALLS[2] = {0x404789u, 0x409427u};" in SOURCE
    assert "version.major == 2 && version.minor == 0 && version.patch == 3 ? sdl : NULL" in SOURCE
    assert SOURCE.count("bw_set(size_slot, ") == 1 and SOURCE.count("bw_set(position_slot, ") == 1
    assert SOURCE.count("bw_set(") == 3                                          # the two and the function
    # nothing unless Fix Vanilla Game Bugs' mouse fix is already loaded and installed
    assert 'GetModuleHandleA("vf1fsmouse.dll")' in SOURCE and '"VF1FullscreenMouse_Installed"' in SOURCE
    assert "if (sdl == NULL || !bw_mouse_fix_installed()) {" in SOURCE


def test_it_is_the_window_size_code_vf1sharp_had():
    """The same size, middle and work-area rule the owner saw with the filter on (vf1sharp.dll before 2026-12-05)."""
    assert "g_grew = w == BW_FRAME_W && h == BW_FRAME_H;" in SOURCE
    assert "*x -= (BW_WINDOW_W - BW_FRAME_W) / 2;" in SOURCE and "*y -= (BW_WINDOW_H - BW_FRAME_H) / 2;" in SOURCE
    assert "info.rcWork.top + GetSystemMetrics(SM_CYCAPTION) + GetSystemMetrics(SM_CYSIZEFRAME)" in SOURCE
    assert "(window_flags(window) & (0x1u | 0x80u)) == 0" in SOURCE        # not at start in full screen or maximized


# ===================================================================== the game (vanilla executable)
def vanilla_dir() -> Path:
    value = os.environ.get("VF1_VANILLA_DIR")
    if not value or not (Path(value) / "Virtual Families.exe").is_file():
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    return Path(value)


def image():
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(vanilla_dir() / "Virtual Families.exe"))
    iat = {i.name.decode(): i.address for e in pe.DIRECTORY_ENTRY_IMPORT if e.dll.decode().upper() == "SDL2.DLL"
           for i in e.imports if i.name}
    return pe.get_memory_mapped_image(), iat


def call_slot(img: bytes, call: int) -> int:
    at = call - 0x400000
    assert img[at] == 0xE8, hex(call)
    thunk = (call + 5 + struct.unpack_from("<i", img, at + 1)[0]) & 0xFFFFFFFF
    assert img[thunk - 0x400000:thunk - 0x400000 + 2] == b"\xff\x25", hex(thunk)
    return struct.unpack_from("<I", img, thunk - 0x400000 + 2)[0]


@pytest.mark.parametrize("size_call, position_call", [(0x404789, 0x40479A), (0x409427, 0x409438)])
def test_the_game_puts_its_window_back_with_its_kept_size_and_place(size_call, position_call):
    """Leaving full screen: SDL_SetWindowSize(window, [obj+0x48], [obj+0x4C]), then SDL_SetWindowPosition(window,
    [obj+0x40], [obj+0x44]) -- the game's own 800x600 and place, which the companion turns into 1024x768 there."""
    img, iat = image()
    assert call_slot(img, size_call) == iat["SDL_SetWindowSize"]
    assert call_slot(img, position_call) == iat["SDL_SetWindowPosition"]
    # mov r1,[esi+high]; mov r2,[esi+low]; mov r3,[esi+0x38] (the SDL window); push r1; push r2; push r3
    for call, high, low in ((size_call, 0x4C, 0x48), (position_call, 0x44, 0x40)):
        args = img[call - 0x400000 - 12:call - 0x400000]
        assert (args[0], args[3], args[6]) == (0x8B, 0x8B, 0x8B), args.hex()
        assert (args[2], args[5], args[8]) == (high, low, 0x38), args.hex()
        assert all(0x50 <= b <= 0x57 for b in args[9:]), args.hex()


def test_the_window_is_800x600_resizable():
    """ldwGame's window setup: SDL_CreateWindow(..., 800, 600, resizable) at 0x408552, logical size 800x600."""
    img, iat = image()
    assert call_slot(img, 0x408552) == iat["SDL_CreateWindow"]
    assert img[0x40853C - 0x400000:0x40853E - 0x400000] == b"\x6a\x20"
    assert call_slot(img, 0x4085BD) == iat["SDL_RenderSetLogicalSize"]


# ===================================================================== a real window, the game's SDL2.dll and pump
def _env(out: Path) -> dict:
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}", VF1_BUILD_DIR=str(out))


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    game_dir = vanilla_dir()
    sdl = game_dir / "SDL2.dll"
    if not sdl.is_file() or hashlib.sha256(sdl.read_bytes()).hexdigest().upper() != SDL_SHA256:
        pytest.skip("the game's SDL2.dll (2.0.3) is not in VF1_VANILLA_DIR")
    out = tmp_path_factory.mktemp("big_window")
    for bat in ("build_bigwindow.bat", "build_fsmouse.bat"):
        r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / bat), "harness"], capture_output=True, text=True,
                           env=_env(out))
        assert r.returncode == 0, bat + "\n" + r.stdout + r.stderr       # /W4 /WX
    (out / "sdl").mkdir()
    shutil.copy2(sdl, out / "sdl" / "SDL2.dll")
    shutil.copy2(game_dir / "Virtual Families.exe", out / "game.exe")    # a copy: the vanilla folder is only read
    # the companions as the game loads them (vf1bigwindow.dll looks for vf1fsmouse.dll by that name)
    co = out / "co"
    co.mkdir()
    shutil.copy2(out / "vf1bigwindow.test.dll", co / "vf1bigwindow.dll")
    shutil.copy2(out / "vf1fsmouse.test.dll", co / "vf1fsmouse.dll")
    return out


def run(out: Path, mode: str) -> str:
    args = [str(out / "big_window_harness.exe"), str(out / "sdl"), str(out / "game.exe"), mode,
            str(out / "co" / "vf1bigwindow.dll"), str(out / "co" / "vf1fsmouse.dll")]
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\nFAIL " not in "\n" + r.stdout
    return r.stdout


def test_the_shipped_dll_exports_and_imports(harness):
    pefile = pytest.importorskip("pefile")
    shipped = {"VF1BigWindow_Startup", "VF1BigWindow_Installed"}
    for name, exports in (("vf1bigwindow.dll", shipped),
                          ("vf1bigwindow.test.dll", shipped | {"VF1BigWindow_TestUseModule"})):
        pe = pefile.PE(str(harness / name))
        assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name} == exports, name
        assert {e.dll.decode().upper() for e in pe.DIRECTORY_ENTRY_IMPORT} <= {"KERNEL32.DLL", "USER32.DLL"}, name


def test_the_window_is_big_with_the_filter_off_and_the_mouse_exact(harness):
    text = run(harness, "fixed")
    for line in ("ok vf1fsmouse.dll (Fix Vanilla Game Bugs) installed first",
                 "ok installed with the stock SDL 2.0.3 and game, Sharp Full Screen Picture off",
                 "ok Sharp Full Screen Picture (vf1sharp.dll) is not loaded",
                 "ok A. the window opens at 1024x768: 1024x768 (client 1024x768)",
                 "ok A. about the 800x600 window's middle (400,300 -> 288,216) (288,216)",
                 "ok C. back from full screen, 1024x768 again: 1024x768 (client 1024x768)",
                 "ok C. about the 800x600 window's middle again (400,300 -> 288,216) (288,216)",
                 "ok D. full screen and back a second time, 1024x768: 1024x768 (client 1024x768)",
                 "ok E. any other size the game asks for is the game's: 900x700 (client 900x700)",
                 "ok E. and so is its place (150,120)"):
        assert line in text, line
    assert "ok B. full screen covers the screen" in text
    for where in ("A. the big window", "B. full screen", "C. back from full screen"):
        assert f"ok {where}: the game's pump received every move, press and release (27)" in text, where
        assert f"ok {where}: the game reads the picture's pixel under the pointer, exactly" in text, where
        assert f"ok {where}: a click in the window's middle is the picture's middle (" in text, where
        assert f"ok {where}: a click on the window's last pixel is the picture's last (799,599)" in text, where
        assert f"ok {where}: the pointer warp lands on the same picture pixel (game -> window -> game)" in text, where
    assert "ok A. the big window: a click in the window's middle is the picture's middle (400,300)" in text
    assert "== 28 check(s), 0 failure(s) ==" in text


@pytest.mark.parametrize("mode, line", [
    ("nomouse", "ok nothing installed without vf1fsmouse.dll (the mouse would be off)"),
    ("hooked", "ok nothing installed when SDL_SetWindowSize is someone else's hook"),
    ("refused", "ok nothing installed when the game's SDL_SetWindowSize call differs"),
])
def test_otherwise_nothing_changes(harness, mode, line):
    text = run(harness, mode)
    assert line in text
    assert "ok the game's window keeps its 800x600: 800x600 (client 800x600)" in text
    assert "ok and its place (400,300)" in text
