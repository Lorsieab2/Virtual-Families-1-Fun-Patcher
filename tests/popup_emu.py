"""The patcher's event popup run whole in Unicorn: vf1fun.dll's own code (a harness DLL that includes vf1fun.cpp) with
the vanilla Virtual Families.exe in one address space (tests/kids_emu.py), the game's own dialog constructor, buttons,
fonts and text draws, and the sizes of the game's own pictures (VF1_VANILLA_DIR, read only).

Used by tests/test_custom_event_email.py and tests/test_custom_event_answers.py. What is stood in for:

* the picture loaders and blitters (tests/ui_emu.py's and tests/fonts_emu.py's stand-ins, used as they are): every
  picture has its file's size, nothing is drawn;
* the dialog's modal loop 0x401B10: `turns(popup)` is asked after every frame, and what it answers happens then:
  a button id (a click), ("key", scancode, repeat), None (only a frame) or "end" (the game closing the dialog);
* the portrait's height (0x486930 / 0x4869C0 ask the person's animation): `portrait` pixels.
"""
from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESP

import fonts_emu
import kids_emu
import ui_emu
import vf1_game_art as ga
from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
MONEY = 0x50C60C
VILLAGERS, STRIDE = 0x5B8898 + 0x14640, 0x145FC
SCREEN_W, SCREEN_H = 800, 600
WINDOW_GLOBAL = 0x500668
FAMILY_NAME = 0x1B12C

# What every harness has: reading the popup back.
COMMON = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) void __cdecl P_Load(const wchar_t *settings) {
    wcscpy_s(SettingsPath, MAX_PATH, settings);
    swprintf(gCeWrittenFile, MAX_PATH, L"%ls.written", settings);
}
// the popup as it stands after a frame; first gives it the key pressed since the last one (scan code + 1, repeat)
static int gPSnap[128];
extern "C" __declspec(dllexport) void __cdecl P_Keys() {   // the frame's key, before it is drawn
    static unsigned char event[64];
    if (gPSnap[1]) {
        *(unsigned *)event = 0x300;                    // SDL_KEYDOWN: repeat at +13, the scan code at +16
        event[13] = (unsigned char)gPSnap[2];
        *(int *)(event + 16) = gPSnap[1] - 1;
        gPSnap[1] = 0;
        IgWheelWatch(0, event);
    }
}
extern "C" __declspec(dllexport) int *__cdecl P_Snap() {
    int *s = gPSnap + 3;
    *s++ = gIgDialog[0x48] | gIgDialog[0x42];          // closed, or fading out (0x40E3B0)
    *s++ = (int)gIg.title; *s++ = (int)gIg.shown.text;
    *s++ = gIg.shown.choices; *s++ = gIg.boxHeight; *s++ = gIg.textTop; *s++ = IgPanelTop();
    *s++ = IgPanelTop() + IgPanelHeight(); *s++ = gIg.lineCount; *s++ = gIg.visibleLines; *s++ = gIg.firstLine;
    *s++ = gIg.arrowsOn; *s++ = gIg.okOn; *s++ = gIg.email; *s++ = gIg.lineHeight; *s++ = gIg.textX;
    *s++ = gIg.textWidth; *s++ = *(int *)(gIgDialog + 0x838) != 0; *s++ = gCePlay.person;
    for (int k = 0; k < IG_MAX_CHOICES; ++k) {
        *s++ = (int)gIg.shown.labels[k]; *s++ = gIg.labelY[k] + IgPanelTop(); *s++ = gIg.artH[k];
        *s++ = gIg.labelLines[k];
    }
    return gPSnap;
}
'''


def vanilla_dir() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    game = Path(os.environ["VF1_VANILLA_DIR"])
    if not (game / "Virtual Families.exe").is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return game


def build(folder: Path, extra: str = "") -> Path:
    """The harness DLL: vf1fun.cpp, COMMON and `extra`."""
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    src, dll, script = folder / "popup.cpp", folder / "popup.dll", folder / "build.bat"
    src.write_text((COMMON + extra).replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 /LD "{src}" /Fo"{folder}\\\\" /Fe"{dll}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    done = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                          env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert done.returncode == 0, done.stdout + done.stderr
    return dll


class PopupEmu(kids_emu.Emu):
    # the stand-ins of the two other worlds, as they are (each only uses the names set up in __init__)
    _surface = ui_emu.UiEmu._surface
    grid = ui_emu.UiEmu.grid
    _by_id = ui_emu.UiEmu._by_id
    _arg = ui_emu.UiEmu._arg
    _return = ui_emu.UiEmu._return
    args = fonts_emu.FontEmu.args
    _ret = fonts_emu.FontEmu._ret
    _format = fonts_emu.FontEmu._format
    surface = fonts_emu.FontEmu.surface
    _load = fonts_emu.FontEmu._load
    _create = fonts_emu.FontEmu._create
    _map_rgba = fonts_emu.FontEmu._map_rgba

    def __init__(self, dll: Path, portrait: int = 0):
        self.game = vanilla_dir()
        super().__init__(self.game / "Virtual Families.exe", dll)
        self.u = self.uc
        self.files = ga.GameFiles(self.game)
        self.pixels = None
        self.surfaces, self.surface_of, self.grids = {}, {}, {}
        self.loaded, self.created = [], []
        self.portrait = portrait
        self.boxes, self.answers = [], []
        self.log = []
        self.frames = []
        self.files_on_disk: dict[str, bytes] = {}
        self.handles: dict[int, list] = {}
        self.settings: dict[tuple[str, str], int] = {}
        self.turns = lambda popup: "end"
        self.pushed = []
        self.waiting = False                                   # a type 1 mail on the computer
        self.holds = True                                      # it takes one more (its ten are not full)
        window, impl = self.alloc(16), self.alloc(0x100)
        self.w32(window, impl)
        self.w32(impl + 8, SCREEN_W)
        self.w32(impl + 0xC, SCREEN_H)
        for k, v in enumerate((0, 0, SCREEN_W, SCREEN_H)):
            self.w32(impl + 0x60 + 4 * k, v)
        self.w32(impl + 0x30, self._surface("screen", SCREEN_W, SCREEN_H))
        self.w32(WINDOW_GLOBAL, window)
        self.graphics = self.alloc(0x10)
        self.w32(self.graphics, self.alloc(0x10))
        self.w32(self.graphics + 4, window)
        self.strings = self.alloc(0x14)
        self.gs = self.alloc(0x1C000)
        self.empty = self.alloc(0x10)
        zero = self.fake_code(b"\x31\xC0\xC3")                 # the screen object's answers: 0
        self.w32(0x4B2244, zero)                               # the game's SDL_UpperBlit import (cdecl)
        vt = self.alloc(64 * 4)
        for k in range(64):
            self.w32(vt + 4 * k, zero)
        screen = self.alloc(0x100)
        self.w32(screen, vt)
        self.w32(0x50025C, screen)
        self.w32(0x5008B8, 0xC)                                # the backdrop's overlaps (theGame's start-up)
        self.w32(0x5008B4, 0x12)
        for address, hook in {
            0x497B14: lambda: self._return(self.alloc(max(16, self._arg(0))), 0), 0x497A33: self._ret(0, 0),
            0x40B270: self._ret(1, 0), 0x40B350: self._load, 0x4978F2: self._create, 0x4978E6: self._map_rgba,
            0x4978EC: self._ret(0, 0), 0x4978E0: self._ret(0, 0), 0x4978F8: self._ret(0, 0),
            0x497916: self._ret(0, 0), 0x404C30: self._ret(0, 0x28), 0x404BC0: self._ret(0, 0x1C),
            0x44F7C0: self._ret(self.graphics, 0), 0x44F3E0: self._by_id(True, 4), 0x44F650: self._by_id(False, 4),
            0x44F320: self._by_id(False, 4),
        }.items():
            self._hook(address, hook)
        self._hook(0x402940, self._untinted)
        self.call(0x44FC90, (), ecx=self.strings)              # the game makes its four fonts
        self._hook(0x450530, self._ret(self.strings, 0))       # theStringManager::Get
        self.seam(0x423660, lambda e: (e.gs, 0))
        self.seam(0x422740, self._money)                       # CMoney::Adjust
        self.seam(0x44C560, lambda e: (0, 4))                  # the cash sound
        self.seam(0x424500, self._push)
        self.seam(0x424030, lambda e: (1 if e.waiting else 0, 4))
        self.seam(0x486930, lambda e: self._point(e, 0, 0))    # the portrait's box: its top and its bottom
        self.seam(0x4869C0, lambda e: self._point(e, 0, e.portrait))
        self.seam(0x419D70, lambda e: (0, 0))                  # the game's own body draw: the portrait and the title
        self._real_ids()
        self._modal()
        self._windows()
        self.home(0, "Maria")
        self.write(self.gs + FAMILY_NAME, b"Miller\0")
        self.money = 10000

    # -------------------------------------------------------------- stand-ins
    def _hook(self, address, fn):
        self.uc.hook_add(UC_HOOK_CODE, lambda *_a: fn(), begin=address, end=address)

    def _money(self, e):
        self.money += struct.unpack("<f", struct.pack("<I", e.arg(0)))[0]
        return 0, 8

    @property
    def money(self) -> float:
        return struct.unpack("<f", self.read(MONEY, 4))[0]

    @money.setter
    def money(self, value: float):
        self.write(MONEY, struct.pack("<f", value))

    def _untinted(self):
        """The font's letters in a color: in white it uses the font's own picture, so no pixels are needed."""
        self.w32(self.uc.reg_read(UC_X86_REG_ESP) + 4, 0xFFFFFFFF)

    def _push(self, e):
        self.pushed.append(e.arg(0))
        self.waiting = self.holds
        return 0, 4

    @staticmethod
    def _point(e, x, y):                                        # a point returned through its hidden pointer
        at = e.arg(0)
        e.w32(at, x)
        e.w32(at + 4, y)
        return at, 4

    def _real_ids(self):
        """The string table as the game's start fills it (0x450230): entries by id, the others empty."""
        for i in range(0x66C):
            entry = 0x4F5618 + 16 * i
            self.w32(0x56E840 + 4 * self.r32(entry), entry)

    def _modal(self):
        """0x401B10 as a loop of x86: ask `turns`, do what it says (a key: before the next frame), draw a frame."""
        ask = self.fake_code(b"\xC3")
        self._hook(ask, self._ask)
        code = bytes.fromhex("56538BF157")                       # push esi, ebx; mov esi, ecx; push edi
        loop = len(code)
        code += b"\xB8" + struct.pack("<I", self.dll_export("P_Keys")) + bytes.fromhex("FFD0")
        code += bytes.fromhex("8B068BCEFF5030" "8B068BCEFF501C")   # draw: the dialog's +0x30, then its +0x1C
        code += b"\xB8" + struct.pack("<I", self.dll_export("P_Snap")) + bytes.fromhex("FFD08BF8")
        code += b"\xB8" + struct.pack("<I", ask) + bytes.fromhex("FFD0" "85C0")   # call ask; test eax, eax
        end = bytes.fromhex("5F5B5EC20800")
        click = bytes.fromhex("506A088B168BCEFF520C")           # push eax; push 8; the dialog's +0x0C
        body = bytes.fromhex("83F8FF")                         # cmp eax, -1 (only a frame)
        code += b"\x74" + bytes([len(body) + 2 + len(click) + 2]) + body
        code += b"\x74" + bytes([(loop - (len(code) + 2)) & 0xFF]) + click
        assert len(code) < 0x7E
        code += b"\xEB" + bytes([(loop - (len(code) + 2)) & 0xFF]) + end
        stub = self.fake_code(code)
        self._hook(0x401B10, lambda: self.uc.reg_write(UC_X86_REG_EIP, stub))

    SNAP = ("closed", "title", "text", "choices", "box", "text_top", "top", "bottom", "lines", "visible", "first",
            "arrows", "ok", "email", "line_height", "text_x", "text_width", "portrait", "person")

    def _snapshot(self) -> dict:
        at = self.uc.reg_read(UC_X86_REG_EDI)
        got = struct.unpack("<125i", self.read(at + 12, 500))
        snap = dict(zip(self.SNAP, got))
        for key in ("title", "text"):
            snap[key] = self.cstr(snap[key] & 0xFFFFFFFF)
        rest = got[len(self.SNAP):]
        snap["answers"] = [{"words": self.cstr(rest[4 * k] & 0xFFFFFFFF), "top": rest[4 * k + 1],
                            "height": rest[4 * k + 2], "lines": rest[4 * k + 3] or 1} for k in range(snap["choices"])]
        self.snap_at = at
        return snap

    def _ask(self):
        snap = self._snapshot()
        if snap["closed"]:
            self._return(0, 0)
            return
        self.frames.append(snap)
        turn = self.turns(snap)
        if isinstance(turn, tuple):                             # ("key", scan code, repeat)
            self.w32(self.snap_at + 4, turn[1] + 1)
            self.w32(self.snap_at + 8, turn[2])
            turn = None
        self._return(0 if turn == "end" else 0xFFFFFFFF if turn is None else turn, 0)

    def _windows(self):
        def message(e):
            self.boxes.append(e.wstr(e.arg(1)))
            return (self.answers.pop(0) if self.answers else 1), 16

        def protect(e):
            e.w32(e.arg(3), 0x20)
            return 1, 16

        def create(e):
            name = long_plain(e.wstr(e.arg(0)))
            if e.arg(1) & 0x40000000:
                self.files_on_disk[name] = b""
            elif name not in self.files_on_disk:
                self.pending_error = 2
                return 0xFFFFFFFF, 28
            self.handles[0x700 + len(self.handles)] = [name, 0]
            return 0x700 + len(self.handles) - 1, 28

        def read(e):
            name, at = self.handles[e.arg(0)]
            data = self.files_on_disk[name][at:at + e.arg(2)]
            e.write(e.arg(1), data)
            e.w32(e.arg(3), len(data))
            self.handles[e.arg(0)][1] += len(data)
            return 1, 20

        def private_int(e):
            return self.settings.get((e.wstr(e.arg(0)), e.wstr(e.arg(1))), e.arg(2)) & 0xFFFFFFFF, 16

        def counter(e):
            e.w32(e.arg(0), 12345)
            return 1, 4

        def to_wide(e):
            page, src, n, out, room = e.arg(0), e.arg(2), e.arg(3), e.arg(4), e.arg(5)
            raw = e.read(src, n) if n < 0x80000000 else e.cstr(src).encode("latin-1") + b"\0"
            wide = raw.decode("utf-8" if page == 65001 else "cp1252", "replace").encode("utf-16-le")
            if room:
                e.write(out, wide[:2 * room])
            return len(wide) // 2, 24

        def to_narrow(e):                                      # (page, flags, text, n, out, room, 0, 0)
            page, n, room = e.arg(0), e.arg(3), e.arg(5)
            wide = e.read(e.arg(2), 2 * n).decode("utf-16-le") if n < 0x80000000 else e.wstr(e.arg(2)) + "\0"
            raw = wide.encode("utf-8" if page == 65001 else "cp1252", "replace")
            if room:
                e.write(e.arg(4), raw[:room])
            return len(raw), 32

        def copy_text(e):                                      # lstrcpynA(to, from, room)
            e.write(e.arg(0), e.cstr(e.arg(1)).encode("latin-1")[:max(e.arg(2) - 1, 0)] + b"\0")
            return e.arg(0), 12

        def query_act_ctx(e):
            if e.arg(4) and e.arg(5) >= 8:
                e.write(e.arg(4), b"\0" * 8)
            return 1, 28

        def module_handle_ex(e):
            e.w32(e.arg(2), kids_emu.DLL_BASE)
            return 1, 12

        def module_file(e):
            path = "C:\\Game\\vf1fun.dll\0".encode("utf-16-le")
            e.write(e.arg(1), path)
            return len(path) // 2 - 1, 12
        self.dyn_procs.update({"QueryActCtxW": query_act_ctx, "FindActCtxSectionStringW": lambda e: (0, 20),
                               "GetModuleHandleExW": module_handle_ex})
        self.imports.update({
            "MessageBoxW": message, "VirtualProtect": protect, "GetModuleFileNameW": module_file,
            "IsBadReadPtr": lambda e: (0, 8), "GetCurrentProcess": lambda e: (0xFFFFFFFF, 0),
            "FlushInstructionCache": lambda e: (1, 12), "GetProcessHeap": lambda e: (0x5000, 0),
            "HeapAlloc": lambda e: (e.alloc(max(e.arg(2), 4)), 12), "HeapFree": lambda e: (1, 12),
            "HeapSize": lambda e: (0, 12), "HeapReAlloc": self._realloc,
            "GetLastError": lambda e: (0, 0), "GetTickCount": lambda e: (777, 0), "QueryPerformanceCounter": counter,
            "GetPrivateProfileIntW": private_int, "CreateFileW": create, "ReadFile": read,
            "GetFileSize": lambda e: (len(self.files_on_disk[self.handles[e.arg(0)][0]]), 8),
            "CloseHandle": lambda e: (1, 4), "lstrcpynA": copy_text, "MultiByteToWideChar": to_wide,
            "WideCharToMultiByte": to_narrow,
        })

    def _imp_get_module_handle(self, emu):
        name = emu.wstr(emu.arg(0)).lower() if emu.arg(0) else ""
        if name.startswith("vf1"):
            return self.modules.get(name, 0), 4                 # one of the patcher's DLLs: not loaded unless a test says so
        return super()._imp_get_module_handle(emu)

    def _imp_get_proc_address(self, emu):
        if not emu.arg(0) and emu.cstr(emu.arg(1)) not in self.dyn_procs:
            return 0, 8                                         # another DLL of the patcher's, not loaded here
        return super()._imp_get_proc_address(emu)

    def _realloc(self, e):                                     # HeapReAlloc(heap, flags, old, size)
        new = e.alloc(max(e.arg(3), 4))
        e.write(new, e.read(e.arg(2), min(e.arg(3), kids_emu.HEAP_BASE + kids_emu.HEAP_SIZE - e.arg(2))))
        return new, 16

    # -------------------------------------------------------------- the family and the popup
    def home(self, slot: int, name: str, here: bool = True, present: bool = True):
        v = VILLAGERS + slot * STRIDE
        self.write(v + 0x13574, bytes([present, 0, 0, 0, not here]))
        self.w32(v + 0x2AE0, 80)                               # health
        self.write(v + 0x2A44, name.encode("latin-1") + b"\0")

    def dll_call(self, name: str, *args) -> int:
        return self.call(self.dll_export(name), args)

    def wide(self, text: str) -> int:
        data = text.encode("utf-16-le") + b"\0\0"
        at = self.alloc(len(data))
        self.write(at, data)
        return at


def long_plain(path: str) -> str:
    return kids_emu.long_form_plain(path) if path.startswith("\\\\?\\") else path

