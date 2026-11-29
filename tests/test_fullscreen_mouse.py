"""Fix Vanilla Game Bugs: the mouse works in full screen and in a game window bigger than the game's picture
(vf1fsmouse.dll, native/vf1fsmouse; a port of the Virtual Villagers Fun Patcher's "VVFP Fullscreen Mouse.dll").

* The game: its event pump (0x4047B0) reads SDL_GetMouseState, through the game's import, on every move, left press
  and release (0x404A10, 0x404A3F, 0x404A67) and hands those numbers on as its own; the picture is stretched with
  SDL_RenderSetLogicalSize; the game makes one renderer, in ldwGame's constructor (static, on the vanilla
  executable).
* SDL2.dll 2.0.3 (the game's own file, SHA-256 pinned): the companion's checks are SDL's bytes; and the harness
  native/vf1fsmouse/fullscreen_mouse_harness.c maps the vanilla executable into its process, runs the game's OWN
  event pump as machine code with the real SDL2.dll driving a real window on a private desktop, and compares what
  the game receives with the picture's pixel under the pointer: stock, the game reads window pixels whenever the
  window is bigger than its picture (a 1.5x window, a wide window with bars, full screen); with the companion's test
  build, started once the window and renderer exist as vf1fun.dll starts it, it reads the picture's pixel exactly
  every time, and the warp's reverse conversion lands on the same pixel; with an SDL2.dll that differs by one byte
  the companion installs nothing.  The game's files are never part of the repository: these use VF1_VANILLA_DIR's
  and skip without it.
* The row, vf1fun.dll's loader and the DLL itself.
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

from conftest import ROOT

NATIVE = ROOT / "native" / "vf1fsmouse"
SOURCE = (NATIVE / "vf1fsmouse.c").read_text(encoding="utf-8")
CPP = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
SDL_SHA256 = "D197286029C12F95C519BB7F7E41D07C20CA134E66FD7E2B59015ED11551FABD"
CHECKS = {0xBBF0B: 88, 0xBBF6E: 15}   # RVA -> length (FM_WATCH, FM_WATCH_Y)
CHANGED_BYTE_RVA = 0xBBF23            # cmp dword ptr [edx+0xC4], 0 -> 1: the same while a logical size is set
PUMP, SITES, MANAGER, WARP = 0x4047B0, (0x404A10, 0x404A3F, 0x404A67), 0x402140, 0x4046CE


def vanilla_dir() -> Path:
    value = os.environ.get("VF1_VANILLA_DIR")
    if not value or not (Path(value) / "Virtual Families.exe").is_file():
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    return Path(value)


def sdl2_dll() -> Path:
    path = vanilla_dir() / "SDL2.dll"
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest().upper() != SDL_SHA256:
        pytest.skip("the game's SDL2.dll (2.0.3) is not in VF1_VANILLA_DIR")
    return path


def c_bytes(name: str) -> bytes:
    body = SOURCE[SOURCE.index(f"static const unsigned char {name}[] = {{"):]
    body = body[body.index("{") + 1:body.index("};")]
    return bytes(int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{2})", body))


def image():
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(vanilla_dir() / "Virtual Families.exe"))
    iat = {i.name.decode(): i.address for e in pe.DIRECTORY_ENTRY_IMPORT if e.dll.decode().upper() == "SDL2.DLL"
           for i in e.imports if i.name}
    return pe.get_memory_mapped_image(), iat


def call_target(img: bytes, call: int) -> int:
    at = call - 0x400000
    assert img[at] == 0xE8, hex(call)
    return (call + 5 + struct.unpack_from("<i", img, at + 1)[0]) & 0xFFFFFFFF


def thunk_slot(img: bytes, thunk: int) -> int:
    at = thunk - 0x400000
    assert img[at:at + 2] == b"\xff\x25", hex(thunk)
    return struct.unpack_from("<I", img, at + 2)[0]


def calls_of(img: bytes, name_slot: int) -> list[int]:
    """Every `call <thunk>` whose thunk is `jmp [slot]`, in .text."""
    thunks = {m.start() + 0x400000 for m in re.finditer(re.escape(b"\xff\x25" + struct.pack("<I", name_slot)), img)}
    out = []
    for at in range(0x1000, 0xB2000 - 5):
        if img[at] == 0xE8 and ((at + 0x400000 + 5 + struct.unpack_from("<i", img, at + 1)[0]) & 0xFFFFFFFF) in thunks:
            out.append(at + 0x400000)
    return out


# ===================================================================== the row and the loader
def test_the_fix_vanilla_game_bugs_row_ships_it():
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "FixVanillaGameBugs")
    assert {"source": "vf1fsmouse.dll", "target": "Virtual Families 1 Patcher Files/vf1fsmouse.dll"} in row["files"]
    assert "The mouse now works in full screen" in row["description"]
    guide = json.loads((ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8"))
    lines = next(p["guide"] for p in guide["patches"] if "FixVanillaGameBugs" in p["ids"])
    assert any("the mouse clicks exactly where the pointer is" in line for line in lines)


def test_vf1fun_starts_it_with_the_setting_on():
    block = re.search(r'if \(SettingOn\(L"FixVanillaGameBugs", true\)\) \{(.*?)\}', CPP, re.S).group(1)
    assert 'LoadFixCompanion(L"vf1fsmouse.dll", "VF1FullscreenMouse_Startup");' in block
    assert CPP.count('L"vf1fsmouse.dll"') == 1
    # nothing of vf1fun.dll (or any other companion) asks SDL for the mouse: nothing is converted twice
    for folder in (ROOT / "native").iterdir():
        if folder.is_dir() and folder.name != "vf1fsmouse":
            for f in folder.glob("*.*"):
                if f.suffix in (".c", ".cpp", ".inc", ".h"):
                    text = f.read_text(encoding="utf-8", errors="replace")
                    assert "SDL_GetMouseState" not in text and "SDL_WarpMouseInWindow" not in text, f


# ===================================================================== the DLL's source
def test_it_changes_only_two_import_entries():
    for never in ("WriteProcessMemory", "VirtualAlloc", "CreateFile", "WriteFile", "OutputDebugString",
                  "printf", "MessageBox", "SetWindowsHookEx", "LoadLibrary"):
        assert never not in SOURCE, never
    assert SOURCE.count("VirtualProtect(") == 2
    assert re.findall(r'fm_import\(module, "(\w+)"\)', SOURCE) == ["SDL_GetMouseState", "SDL_WarpMouseInWindow"]
    assert SOURCE.count("fm_set(") == 3   # the definition and two calls
    assert "version.major != 2 || version.minor != 0 || version.patch != 3" in SOURCE
    assert "static const unsigned int FM_PUMP_CALLS[3] = {0x404A10, 0x404A3F, 0x404A67};" in SOURCE


def test_the_conversion_is_sdls_own():
    for define in ("#define FM_LOGICAL_W 0xC4", "#define FM_VIEWPORT_X 0xD4", "#define FM_VIEWPORT_Y 0xD8",
                   "#define FM_SCALE_X 0x114", "#define FM_SCALE_Y 0x118", "#define FM_WATCH_RVA 0xBBF0Bu",
                   "#define FM_WATCH_Y_RVA 0xBBF6Eu"):
        assert define in SOURCE
    assert len(c_bytes("FM_WATCH")) == CHECKS[0xBBF0B]
    assert len(c_bytes("FM_WATCH_Y")) == CHECKS[0xBBF6E]


# ===================================================================== the game (vanilla executable)
def test_the_pump_reads_sdl_getmousestate_through_the_import():
    img, iat = image()
    for site in SITES:
        assert thunk_slot(img, call_target(img, site)) == iat["SDL_GetMouseState"]
        after = img[site - 0x400000 + 5:site - 0x400000 + 0x20]
        assert b"\x83\xc4\x08" in after                                      # add esp, 8: the numbers go on
        assert PUMP < site < PUMP + 0x300
    assert thunk_slot(img, call_target(img, WARP)) == iat["SDL_WarpMouseInWindow"]
    assert img[MANAGER - 0x400000:MANAGER - 0x400000 + 2] == b"\x6a\xff"   # push -1 (the harness replaces it)
    body = img[PUMP - 0x400000:PUMP - 0x400000 + 0x400]
    assert body[:6] == bytes.fromhex("558BEC83E4F8")                       # push ebp; mov ebp, esp; and esp, -8
    assert b"\x2d\x00\x04\x00\x00" in body                                   # sub eax, 0x400: SDL_MOUSEMOTION
    # the pump's three calls are three of the game's eight; the others are its own (the frame routine's, the
    # full screen toggle's, ...) and get the picture's pixels too, as the pump does
    assert len(calls_of(img, iat["SDL_GetMouseState"])) == 8
    assert calls_of(img, iat["SDL_WarpMouseInWindow"]) == [WARP]


def test_the_window_has_a_logical_size_and_one_renderer():
    img, iat = image()
    assert calls_of(img, iat["SDL_RenderSetLogicalSize"]) == [0x4085BD]
    assert calls_of(img, iat["SDL_CreateRenderer"]) == [0x40858B]
    assert calls_of(img, iat["SDL_CreateWindow"]) == [0x408552]


@pytest.mark.parametrize("rva", sorted(CHECKS))
def test_the_companions_checks_are_sdl_203s_bytes(rva):
    pefile = pytest.importorskip("pefile")
    img = pefile.PE(str(sdl2_dll())).get_memory_mapped_image()
    assert img[rva:rva + CHECKS[rva]] == c_bytes("FM_WATCH" if rva == 0xBBF0B else "FM_WATCH_Y")
    assert img[CHANGED_BYTE_RVA - 6:CHANGED_BYTE_RVA + 1] == b"\x83\xba\xc4\x00\x00\x00\x00"


# ===================================================================== the game's pump, a real window
def _env(out: Path) -> dict:
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}", VF1_BUILD_DIR=str(out))


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    pefile = pytest.importorskip("pefile")
    sdl = sdl2_dll()
    out = tmp_path_factory.mktemp("fullscreen_mouse")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_fsmouse.bat"), "harness"],
                       capture_output=True, text=True, env=_env(out))
    assert r.returncode == 0, r.stdout + r.stderr
    stock = out / "sdl"
    stock.mkdir()
    shutil.copy2(sdl, stock / "SDL2.dll")
    changed = out / "sdl_changed"
    changed.mkdir()
    data = bytearray(sdl.read_bytes())
    offset = pefile.PE(data=bytes(data), fast_load=True).get_offset_from_rva(CHANGED_BYTE_RVA)
    assert data[offset] == 0
    data[offset] = 1
    (changed / "SDL2.dll").write_bytes(bytes(data))
    game = out / "game.exe"                      # a copy: the vanilla folder is only read
    shutil.copy2(vanilla_dir() / "Virtual Families.exe", game)
    return out, stock, changed, game


def run(harness, mode: str) -> str:
    out, stock, changed, game = harness
    args = [str(out / "fullscreen_mouse_harness.exe"), str(changed if mode == "refused" else stock), str(game), mode]
    if mode != "stock":
        args.append(str(out / "vf1fsmouse.test.dll"))
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\nFAIL " not in "\n" + r.stdout
    return r.stdout


STATES = ("A. a window of the picture's own size", "B. a window 1.5 times the picture",
          "C. a wide window (black bars at the sides)", "D. full screen (the game's own full screen, 0x1001)",
          "E. back to a window of the picture's own size")


def test_the_shipped_dll_exports_and_imports(harness):
    pefile = pytest.importorskip("pefile")
    out = harness[0]
    for name, exports in (("vf1fsmouse.dll", {"VF1FullscreenMouse_Startup", "VF1FullscreenMouse_Installed"}),
                          ("vf1fsmouse.test.dll", {"VF1FullscreenMouse_Startup", "VF1FullscreenMouse_Installed",
                                                   "VF1FullscreenMouse_TestUseModule",
                                                   "VF1FullscreenMouse_TestConvert"})):
        pe = pefile.PE(str(out / name))
        assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name} == exports, name
        assert {e.dll.decode().upper() for e in pe.DIRECTORY_ENTRY_IMPORT} <= {"KERNEL32.DLL"}, name


def test_stock_the_game_reads_window_pixels(harness):
    text = run(harness, "stock")
    for state in (STATES[0], STATES[4]):
        assert f"ok {state}: stock, a window of the picture's own size is right" in text
    for state in STATES[1:4]:
        assert re.search(re.escape(f"ok {state}: stock, the game reads window pixels, off by up to ")
                         + r"[1-9]\d* picture pixels", text), state
    assert "== 11 check(s), 0 failure(s) ==" in text


def test_with_the_companion_the_game_reads_the_pictures_pixel(harness):
    text = run(harness, "fixed")
    assert "ok companion installed with the stock SDL 2.0.3 and game" in text
    for state in STATES:
        assert f"ok {state}: the game's pump received every move, press and release (27)" in text
        assert f"ok {state}: the game reads the picture's pixel under the pointer, exactly" in text
        assert f"ok {state}: the pointer warp lands on the same picture pixel (game -> window -> game)" in text
    assert "== 16 check(s), 0 failure(s) ==" in text


def test_another_sdl2_dll_installs_nothing(harness):
    text = run(harness, "refused")
    assert "ok companion refuses a changed SDL2.dll" in text
    assert "ok D. full screen (the game's own full screen, 0x1001): stock, the game reads window pixels" in text
    assert "== 11 check(s), 0 failure(s) ==" in text
