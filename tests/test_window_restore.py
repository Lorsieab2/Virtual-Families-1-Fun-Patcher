"""Fix Vanilla Game Bugs: the picture no longer freezes when a maximized or full screen game window comes back from
being minimized (vf1winrestore.dll, native/vf1winrestore; a port of the Virtual Villagers Fun Patcher's
"VVFP Window Restore.dll").

* The game: Virtual Families 1 ships SDL 2.0.3 (the very SDL2.dll of the Virtual Villagers games, SHA-256 pinned),
  makes its window resizable and its full screen "full screen desktop", and makes the window in ldwGame's
  constructor, before theGame::Init (static, on the vanilla executable).
* SDL2.dll 2.0.3: the companion's three stock byte checks are SDL's bytes, and the harness
  native/vf1winrestore/window_restore_harness.c drives a real SDL window through the real window manager on a
  private desktop: stock, a maximized window and a full screen window made from one come back with the renderer
  hidden (the frozen picture); with the companion's test build, started once the window exists as vf1fun.dll
  starts it, every case draws again; with an SDL2.dll that differs by one byte the companion installs nothing.
  SDL2.dll is never part of the repository: these use VF1_VANILLA_DIR's and skip without it.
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

NATIVE = ROOT / "native" / "vf1winrestore"
SOURCE = (NATIVE / "vf1winrestore.c").read_text(encoding="utf-8")
CPP = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
SDL_SHA256 = "D197286029C12F95C519BB7F7E41D07C20CA134E66FD7E2B59015ED11551FABD"
CHECKS = {0xECBF9: 93, 0xEB3B0: 44, 0xBBEC1: 69}   # RVA -> length (WR_CHECKS)
CHANGED_BYTE_RVA = 0xECC19          # the MAXIMIZED event's data1 push (6A 00 -> 6A 01): harmless, but not stock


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


# ===================================================================== the row and the loader
def test_the_fix_vanilla_game_bugs_row_ships_it():
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "FixVanillaGameBugs")
    assert row["default"] is True
    assert {"source": "vf1winrestore.dll", "target": "Virtual Families 1 Patcher Files/vf1winrestore.dll"} \
        in row["files"]
    assert "no longer shows a frozen picture" in row["description"]
    assert row["description"].endswith("**Needs no other patch.**")


def test_vf1fun_starts_it_with_the_setting_on():
    block = re.search(r'if \(SettingOn\(L"FixVanillaGameBugs", true\)\) \{(.*?)\}', CPP, re.S).group(1)
    assert 'LoadFixCompanion(L"vf1winrestore.dll", "VF1WindowRestore_Startup");' in block
    assert CPP.count('L"vf1winrestore.dll"') == 1
    startup = CPP[CPP.index("void __cdecl VF1Fun_Startup() {"):]
    startup = startup[:startup.index("\n}\n")]
    assert 'SettingOn(L"FixVanillaGameBugs", true)' in startup


# ===================================================================== the DLL's source
def test_it_writes_no_code_and_only_hooks_messages():
    for never in ("WriteProcessMemory", "VirtualProtect", "VirtualAlloc", "CreateFile", "WriteFile",
                  "OutputDebugString", "printf", "MessageBox", "LoadLibrary"):
        assert never not in SOURCE, never
    assert SOURCE.count("SetWindowsHookExW(WH_CALLWNDPROC, wr_hook, NULL, GetCurrentThreadId())") == 1
    assert "version.major != 2 || version.minor != 0 || version.patch != 3" in SOURCE
    assert 'GetPropW(window, WR_SDL_PROP) == NULL' in SOURCE and '#define WR_SDL_PROP L"SDL_WindowData"' in SOURCE
    # the one message it sends: SIZE_RESTORED, only after a SIZE_MINIMIZED, before SIZE_MAXIMIZED goes on
    assert SOURCE.count("SendMessageW(") == 1
    assert "SendMessageW(window, WM_SIZE, SIZE_RESTORED, size);" in SOURCE
    assert "kind == SIZE_MAXIMIZED && g_minimized == window && !g_inside" in SOURCE


def test_the_checks_cover_the_three_places():
    assert len(c_bytes("WR_WM_SIZE")) == CHECKS[0xECBF9]
    assert len(c_bytes("WR_MAXIMIZED")) == CHECKS[0xEB3B0]
    assert len(c_bytes("WR_RENDER_WATCH")) == CHECKS[0xBBEC1]
    table = re.findall(r"\{0x([0-9A-F]+)u, \(unsigned int\)sizeof (\w+), \2\}", SOURCE)
    assert [int(a, 16) for a, _n in table] == list(CHECKS)


# ===================================================================== the game (vanilla executable)
def test_the_window_is_resizable_and_full_screen_is_full_screen_desktop():
    img, iat = image()
    create = 0x408552
    assert thunk_slot(img, call_target(img, create)) == iat["SDL_CreateWindow"]
    assert img[0x40853C - 0x400000:0x40853E - 0x400000] == b"\x6a\x20"            # push 0x20: resizable
    full = 0x40475F
    assert thunk_slot(img, call_target(img, full)) == iat["SDL_SetWindowFullscreen"]
    assert img[0x404759 - 0x400000:0x40475E - 0x400000] == b"\x68\x01\x10\x00\x00"  # push 0x1001
    assert thunk_slot(img, call_target(img, 0x40858B)) == iat["SDL_CreateRenderer"]


def test_the_window_exists_before_theGame_Init():
    """theGame's constructor 0x422AA0 calls ldwGame's 0x402BB0 (0x422AA3), which makes the window object (0x40A110,
    0x402C2E), whose set-up 0x409840 (0x40A16F) makes the SDL window and renderer (0x408460, 0x409899): all before
    theGame::Init (vtable slot 0x4B5E14), where vf1fun.dll starts the companion."""
    img, _iat = image()
    for call, target in ((0x422AA3, 0x402BB0), (0x402C2E, 0x40A110), (0x40A16F, 0x409840), (0x409899, 0x408460)):
        assert call_target(img, call) == target, hex(call)
    assert struct.unpack_from("<I", img, 0x4B5E14 - 0x400000)[0] == 0x422AE0


@pytest.mark.parametrize("rva", sorted(CHECKS))
def test_the_companions_checks_are_sdl_203s_bytes(rva):
    pefile = pytest.importorskip("pefile")
    img = pefile.PE(str(sdl2_dll())).get_memory_mapped_image()
    name = {0xECBF9: "WR_WM_SIZE", 0xEB3B0: "WR_MAXIMIZED", 0xBBEC1: "WR_RENDER_WATCH"}[rva]
    assert img[rva:rva + CHECKS[rva]] == c_bytes(name)


# ===================================================================== a real window, the game's SDL2.dll
def _env(out: Path) -> dict:
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}", VF1_BUILD_DIR=str(out))


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    pefile = pytest.importorskip("pefile")
    sdl = sdl2_dll()
    out = tmp_path_factory.mktemp("window_restore")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_winrestore.bat"), "harness"],
                       capture_output=True, text=True, env=_env(out))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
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
    return out, stock, changed


def run(harness, mode: str) -> str:
    out, stock, changed = harness
    args = [str(out / "window_restore_harness.exe"), str(changed if mode == "refused" else stock), mode]
    if mode != "stock":
        args.append(str(out / "vf1winrestore.test.dll"))
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\nFAIL " not in "\n" + r.stdout
    return r.stdout


def test_the_shipped_dll_exports_and_imports(harness):
    pefile = pytest.importorskip("pefile")
    out, _stock, _changed = harness
    for name, exports in (("vf1winrestore.dll", {"VF1WindowRestore_Startup", "VF1WindowRestore_Installed"}),
                          ("vf1winrestore.test.dll", {"VF1WindowRestore_Startup", "VF1WindowRestore_Installed",
                                                      "VF1WindowRestore_Resyncs"})):
        pe = pefile.PE(str(out / name))
        assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name} == exports, name
        assert {e.dll.decode().upper() for e in pe.DIRECTORY_ENTRY_IMPORT} <= {"USER32.DLL", "KERNEL32.DLL"}, name


def test_stock_freezes_a_maximized_window_and_full_screen_made_from_one(harness):
    text = run(harness, "stock")
    for line in ("ok B. stock: the maximized window comes back frozen",
                 "ok B. stock: still frozen after a click away and back",
                 "ok D. stock: back in full screen, frozen",
                 "ok D. stock: still frozen in full screen",
                 "ok C. back in full screen, drawing (stock SDL, both runs)"):
        assert line in text
    assert "== 18 check(s), 0 failure(s) ==" in text


def test_with_the_companion_nothing_freezes(harness):
    text = run(harness, "fixed")
    for line in ("ok companion installed with the stock SDL 2.0.3",
                 "ok B. the maximized window draws again when it comes back",
                 "ok B. SDL counts it maximized, not minimized",
                 "ok D. back in full screen, drawing",
                 "ok D. back over the whole screen (SDL put full screen back)",
                 "ok D. back again, drawing over the whole screen",
                 "ok E. back in full screen, drawing (stock SDL, both runs)",
                 "ok only B and D's two returns needed the companion"):
        assert line in text
    assert "== 22 check(s), 0 failure(s) ==" in text


def test_another_sdl2_dll_installs_nothing(harness):
    text = run(harness, "refused")
    assert "ok companion refuses a changed SDL2.dll" in text
    assert "ok D. stock: back in full screen, frozen" in text
    assert "ok the refused companion never acted" in text
