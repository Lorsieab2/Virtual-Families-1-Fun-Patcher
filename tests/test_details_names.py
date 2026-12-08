"""Full Names on the Details Screen (setting FullNamesOnDetailsScreen, on by default; native/vf1fun/details_names.inc).

The Details screen (theVillagerScene) shows the member's name in an editable box. Proved here by running the REAL
vanilla executable's own code in Unicorn (tests/names_emu.py) with a harness DLL built from native/vf1fun/vf1fun.cpp:

* the box is made by the screen's own instructions 0x44A683..0x44A6EE (the constructor call 0x44A69E, the colours,
  SetEditable(1, 0x12) from 0x44A6DE and the caret 0x44A6E9), filled by the screen's own open 0x44BC56..0x44BC7D
  (SetText 0x44BC78 from the member's +0x2A44), drawn by the box's own Draw 0x40D140 in SegoeUiBold18, and read back
  by the screen's own closes 0x44BCD2..0x44BD13 (another member is picked) and 0x44BDCF..0x44BE10 (Done): GetText,
  FamilyTree::ChangeName (recorded) and the strncpy into the member;
* the stock game (nothing installed) cuts the name for good just by showing it: the draw deletes bytes from the end
  of the box's own text until it fits the 105-pixel box, and GetText(local, 0x13) keeps 18 bytes;
* with the patch and neither Unicode setting: the box is 177 pixels wide, a name that fits is centered in it as
  before, and a wider one is drawn whole from the box's left edge, running past its right edge, never with "..."
  (owner, 2026-12-07: "put the whole name in the details screen. i dont care if it overflows visually"); its text is
  never cut, and an unchanged name is never written back; a changed one is stored as before;
* with a Unicode text DLL installed (vf1text.dll / vf1font.dll keep and fit the whole name themselves, proved by
  tests/test_name_limit.py), only the box is made wider: nothing else of the game is touched.
"""
import json
import os
import re
import struct
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
CPP = SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
INC = (ROOT / "native" / "vf1fun" / "details_names.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
MANIFEST = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

MAKE_BOX = 0x44A69E
FILLS = (0x44BC78, 0x44BD68)
KEEPS = (0x44BCE1, 0x44BDDE)
DRAW = 0x40D140
DRAW_STOCK = bytes.fromhex("83ec34568bf1")
NAME = 0x2A44
CLOSES = [(0x44BCD2, 0x44BD13), (0x44BDCF, 0x44BE10)]   # another member picked, Done

HARNESS = r'''
#include "@SOURCE@"
static const char *__cdecl SameName(const char *s) { return s; }
static int __stdcall HooksIn() { return 1; }
// on = 1: a Unicode text DLL is installed (vf1text.dll / vf1font.dll)
extern "C" __declspec(dllexport) void __cdecl T_Unicode(int on) {
    TextFullName = on ? &SameName : 0;
    TextActive = on ? &HooksIn : 0;
}
extern "C" __declspec(dllexport) void __cdecl T_Install() { InstallDetailsNames(); }
'''


# ===================================================================== always
def test_the_setting_is_on_by_default_and_documented():
    row = next(s for s in MANIFEST["settings"] if s["id"] == "FullNamesOnDetailsScreen")
    assert row["default"] is True and row["label"] == "Full Names on the Details Screen"
    for words in ("Details screen", "18", "Render Unicode with In-Game Fonts", "Use Unicode Font"):
        assert words in row["description"], words


def test_owners_defaults_tick_it():
    import vf1_patcher_gui as gui
    assert "FullNamesOnDetailsScreen" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS


def test_it_is_installed_only_by_its_setting_after_the_text_dlls():
    start = CPP[CPP.index("VF1Fun_Startup() {"):]
    assert CPP.count("InstallDetailsNames();") == 1
    assert re.search(r'if \(SettingOn\(L"FullNamesOnDetailsScreen", true\)\)[^\n]*\n\s+InstallDetailsNames\(\);', start)
    assert start.index('LoadTextCompanion(L"vf1font.dll")') < start.index("InstallDetailsNames();")
    assert start.index("InstallDetailsNames();") < start.index("LoadTranslationsCompanion();")


def test_every_site_is_checked_before_anything_is_written():
    body = re.search(r"static void InstallDetailsNames\(\) \{(.*?)\n\}", INC, re.S).group(1)
    assert body.index("RedirectCall(kDetailsMakeBoxCall") < body.index("UnicodeTextOn()")
    assert body.index("bool stock =") < body.index("InstallJump(kTextBoxDraw")
    assert body.index("InstallJump(kTextBoxDraw") < body.index("RedirectCall(kDetailsFillCalls")


# ===================================================================== the vanilla executable
def _image(vanilla_dir):
    import pefile
    img = pefile.PE(str(vanilla_dir / "Virtual Families.exe")).get_memory_mapped_image()
    return lambda va, n: bytes(img[va - 0x400000:va - 0x400000 + n])


def test_vanilla_sites(vanilla_dir):
    at = _image(vanilla_dir)

    def target(site):
        assert at(site, 1) == b"\xE8"
        return site + 5 + struct.unpack("<i", at(site + 1, 4))[0]
    assert target(MAKE_BOX) == 0x40DBC0
    assert all(target(s) == 0x40D700 for s in FILLS)
    assert all(target(s) == 0x40D740 for s in KEEPS)
    assert at(DRAW, 6) == DRAW_STOCK
    # GetText(local, 0x13), then the copy is skipped when the local is empty (cmp byte [esp+8], 0; je)
    for site in KEEPS:
        assert at(site - 0x0F if site == KEEPS[1] else site - 0x09, 2) == b"\x6a\x13"
        assert at(site + 5, 7)[:5] == bytes.fromhex("807c240800")
    assert at(0x44A6DA, 4) == bytes.fromhex("6a126a01")   # SetEditable(1, 0x12)
    assert at(0x4B726C, 22) == b" " * 21 + b"\0"            # the box is made for 21 spaces


# ===================================================================== emulated
@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("details_names")
    src = tmp_path / "details_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "details_harness.dll"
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


class Details:
    """The game's Details screen box, made, filled, drawn and read back by the game's own code."""

    def __init__(self, dll: Path, vanilla_dir: Path, install: bool, unicode: bool = False):
        import kids_emu as K
        import names_emu
        self.K = K
        w = self.w = names_emu.NamesWorld(vanilla_dir / "Virtual Families.exe", dll, vanilla_dir, install=False)
        e = self.e = w.e
        e.imports.update({"GetCurrentProcess": lambda em: (0xFFFFFFFF, 0),
                          "FlushInstructionCache": lambda em: (1, 12)})
        w.set_slot(2)
        e.call(e.dll_export("T_Unicode"), (1 if unicode else 0,))
        if install:
            e.call(e.dll_export("T_Install"))
        self.state = e.r32(e.dll_export("VF1Fun_DetailsNames"))
        self.villager = None
        e.seam(0x423660, lambda em: (w.gs, 0))
        e.seam(0x489900, lambda em: (self.villager, 4))
        e.seam(0x40C4B0, lambda em: (0, 4))                 # the scene's AddControl: nothing to keep here
        # the screen, made by its own instructions from the box's allocation to the caret (0x44A66C..0x44A6EE)
        self.scene = e.alloc(0x200)
        e.w32(self.scene + 4, e.alloc(0x40))               # its impl: the screen's rectangle at (0, 0) (0x40C430)
        base = w.frame()
        w.run_window(0x44A66C, 0x44A6EE, {K.UC_X86_REG_ESI: self.scene, K.UC_X86_REG_EBX: 0}, esp=base)
        self.ctl = e.r32(self.scene + 0x128)
        self.impl = e.r32(self.ctl + 0x10)
        e.write(self.impl + 0x2C, b"\x01")                  # shown

    def rect(self) -> tuple[int, int]:
        return self.e.rs32(self.impl + 8), self.e.rs32(self.impl + 0x10)

    def member(self, name: bytes) -> int:
        v = self.e.alloc(0x2C00, fill=0xCC)
        self.e.write(v + NAME, name + b"\0" * (0x19 - len(name)))
        self.villager = v
        return v

    def open(self):
        self.w.run_window(0x44BC56, 0x44BC7D, {self.K.UC_X86_REG_ESI: self.scene}, esp=self.w.frame())

    def close(self, start: int, stop: int) -> int:
        regs = {self.K.UC_X86_REG_ESI: self.scene, self.K.UC_X86_REG_EAX: self.villager}
        if start == 0x44BDCF:
            regs[self.K.UC_X86_REG_ECX] = 0
        base = self.w.frame()
        self.w.run_window(start, stop, regs, esp=base)
        return base

    def text(self) -> bytes:
        return self.e.read(self.e.r32(self.impl + 0x30), 0x80).split(b"\0", 1)[0]

    def caret(self, on: bool):
        self.e.write(self.impl + 0x25, b"\x01" if on else b"\x00")

    def drawn(self) -> list:
        """The glyphs the box's own Draw blits (their source rectangles), in order. The caret's blink is off (+0x26):
        its line (0x4081D0) is not text."""
        self.e.write(self.impl + 0x26, b"\x00")
        return [b[2] for b in self.w.draw_box(self.impl)]

    def glyphs(self, text: bytes) -> list:
        return [b[2] for b in self.w.draw(text)]

    def drawn_at(self) -> tuple[list, list]:
        """The glyphs the box's own Draw blits with their x on the screen, and the x of each caret line it draws (blink
        on: +0x26)."""
        if not hasattr(self, "carets"):
            from unicorn import UC_HOOK_CODE
            self.carets = []
            # Draw's caret: at 0x40D303 edi is its x (the text's x + its width); the caret itself is then skipped
            # (on to 0x40D330), as its glyph or line is not text.
            at = self.e.a(0x40D303)

            def caret(uc, address, size, user):
                self.carets.append(self.e.reg(self.K.UC_X86_REG_EDI))
                uc.reg_write(self.K.UC_X86_REG_EIP, self.e.a(0x40D330))
            self.e.uc.hook_add(UC_HOOK_CODE, caret, begin=at, end=at)
        self.carets.clear()
        self.e.write(self.impl + 0x26, b"\x01")
        placed = [(b[2], b[3][0]) for b in self.w.draw_box(self.impl)]
        return placed, list(self.carets)

    def placed(self, text: bytes, x: int) -> list:
        return [(b[2], b[3][0]) for b in self.w.draw(text, x=x)]

    def width(self, text: bytes) -> int:
        return self.w.width(text) if text else 0


@pytest.fixture
def stock(harness_dll, vanilla_dir):
    return Details(harness_dll, vanilla_dir, install=False)


@pytest.fixture
def patched(harness_dll, vanilla_dir):
    d = Details(harness_dll, vanilla_dir, install=True)
    assert d.state == 2
    return d


LONG = b"Bartholomew Christopher"          # 23 bytes: Spawn Child / Adopt Outside Child store up to 24
FULL = b"Maximilianus Fitzgerald1"         # 24 bytes, the field's full size
WIDE = b"Mmmmmmmmm Wwwwwwww"               # 18 bytes, wider than the stock box


def test_the_stock_box_is_105_pixels_centred_on_128(stock):
    assert stock.rect() == (76, 181)
    assert stock.e.r32(stock.impl + 0x40) == 1           # centred
    assert stock.e.r32(stock.impl + 0x28) == 21          # SetEditable(1, 18) on a box holding 21 spaces


@pytest.mark.parametrize("name,kept", [(LONG, b"Bartholomew"), (WIDE, b"Mmmmmmm")])
def test_the_stock_game_cuts_a_name_by_showing_it(stock, name, kept):
    d = stock
    d.member(name)
    d.open()
    assert d.text() == name
    d.drawn()
    assert d.text() == kept, "the stock draw deletes bytes from the end of the box's own text"
    d.close(*CLOSES[1])
    assert d.w.change_names == [kept]
    assert d.e.read(d.villager + NAME, len(kept) + 1) == kept + b"\0"


def test_the_stock_game_cuts_a_long_name_to_18_bytes_even_when_it_fits(stock):
    d = stock
    d.e.w32(d.impl + 8, 0)
    d.e.w32(d.impl + 0x10, 400)                            # a box wide enough: only GetText cuts
    d.member(FULL)
    d.open()
    d.drawn()
    d.close(*CLOSES[0])
    assert d.w.change_names == [FULL[:18]]


def test_the_box_is_as_wide_as_the_name_plate(patched):
    assert patched.rect() == (40, 217)


@pytest.mark.parametrize("close", CLOSES)
@pytest.mark.parametrize("name", [LONG, FULL, WIDE, b"Zo\xeb", b"Ann"])
def test_showing_a_member_never_changes_the_name(patched, name, close):
    d = patched
    v = d.member(name)
    before = d.e.read(v, 0x2C00)
    d.open()
    assert d.text() == name
    for caret in (True, False, True):
        d.caret(caret)
        d.drawn()
        assert d.text() == name, "drawing never cuts the box's text"
    base = d.close(*close)
    assert d.e.read(base + 8, 0x13) == b"\0" * 0x13, "GetText gives the game nothing to copy"
    assert d.w.change_names == [], "FamilyTree::ChangeName is not called"
    assert d.e.read(v, 0x2C00) == before, "the member's record is unchanged, byte for byte"
    assert d.w.guards_intact()


@pytest.mark.parametrize("name", [b"Bartholomew Smith", b"Maximilian Fitzroy", b"Mmmmmm Wwwww"])
def test_a_name_the_stock_box_cut_is_drawn_whole(patched, name):
    d = patched
    assert 105 < d.width(name) <= 177
    d.member(name)
    d.open()
    for caret in (True, False):
        d.caret(caret)
        assert d.drawn() == d.glyphs(name)
    assert d.text() == name


ELLIPSIS = b"\x85"                          # the Windows-1252 "..." the old fit drew


@pytest.mark.parametrize("name", [LONG, FULL, WIDE, b"W" * 24, b"Bartholomew          Lee"])
def test_a_name_wider_than_the_box_is_drawn_whole_from_its_left_edge(patched, name):
    """Owner, 2026-12-07: "put the whole name in the details screen. i dont care if it overflows visually"."""
    d = patched
    assert d.width(name) > 177
    assert d.glyphs(ELLIPSIS), "the game's font has the Windows-1252 ellipsis, so its absence below means something"
    d.member(name)
    d.open()
    left = d.rect()[0]
    for caret in (True, False):                            # caret or not: the same whole name
        d.caret(caret)
        assert d.drawn() == d.glyphs(name), "every character, none dropped"
        placed, _ = d.drawn_at()
        assert placed == d.placed(name, left), "from the box's left edge, running past its right edge"
        assert d.glyphs(ELLIPSIS)[0] not in [g for g, _ in placed], "no ellipsis"
    assert d.text() == name, "the box's own text is never cut"


def test_a_name_that_fits_is_still_centered(patched):
    d = patched
    name = b"Bartholomew Smith"
    d.member(name)
    d.open()
    left, right = d.rect()
    placed, _ = d.drawn_at()
    x = (right - d.width(name) - left) // 2 + left
    assert placed == d.placed(name, x)


def test_a_name_being_typed_is_drawn_whole_with_the_caret_at_its_end(patched):
    d = patched
    d.member(b"Ann")
    d.open()
    d.caret(True)
    typed = b"Ann" + b"W" * 15
    for ch in typed[3:]:
        d.w.press(d.impl, ch)
    assert d.text() == typed and d.width(typed) > 177
    left = d.rect()[0]
    placed, carets = d.drawn_at()
    assert placed == d.placed(typed, left), "the whole name, its start included"
    assert carets and carets[0] == left + d.width(typed), "the caret follows the last character"
    assert d.text() == typed


def test_typing_stops_at_the_18_bytes_the_game_keeps(patched):
    d = patched
    d.member(b"Ann")
    d.open()
    d.caret(True)
    for ch in b"abcdefghijklmnopqrstuvwxyz":
        d.w.press(d.impl, ch)
    assert d.text() == b"Annabcdefghijklmno"
    d.close(*CLOSES[1])
    assert d.w.change_names == [b"Annabcdefghijklmno"]


@pytest.mark.parametrize("close", CLOSES)
def test_a_changed_name_is_stored_as_before(patched, close):
    d = patched
    v = d.member(LONG)
    d.open()
    d.caret(True)
    for _ in range(6):
        d.w.press(d.impl, 8)                               # Backspace x 6: "Bartholomew Chris"
    d.w.press(d.impl, ord("y"))
    assert d.text() == b"Bartholomew Chrisy"
    d.drawn()
    d.close(*close)
    assert d.w.change_names == [b"Bartholomew Chrisy"]
    assert d.e.read(v + NAME, 0x19) == b"Bartholomew Chrisy" + b"\0" * 7


@pytest.mark.parametrize("close", CLOSES)
def test_a_long_name_typed_saved_and_reopened_is_drawn_whole(patched, close):
    """Live v1.13: "Pennella wwwwwwwww" typed and saved, then the screen reopened, must not show only its end. It is
    drawn whole from the box's left edge, reopened or typed into again."""
    d = patched
    v = d.member(b"Pennella")
    d.open()
    d.caret(True)
    for ch in b" wwwwwwwww":
        d.w.press(d.impl, ch)
    name = b"Pennella wwwwwwwww"
    assert d.text() == name and d.width(name) > 177
    d.drawn()
    d.close(*close)
    assert d.e.read(v + NAME, 0x19) == name + b"\0" * 7
    d.open()                                               # reopened (or stepped to): the stored name again
    d.caret(True)
    left = d.rect()[0]
    assert d.drawn_at()[0] == d.placed(name, left)
    d.w.press(d.impl, 8)                                   # Backspace: typed into again, still whole
    assert d.drawn_at()[0] == d.placed(name[:-1], left)


def test_another_member_is_kept_too(patched):
    d = patched
    first = d.member(LONG)
    d.open()
    d.drawn()
    d.close(*CLOSES[0])
    second = d.member(FULL)
    d.open()                                               # the screen fills the box with the next member's name
    d.drawn()
    d.close(*CLOSES[1])
    assert d.w.change_names == []
    assert d.e.read(first + NAME, len(LONG) + 1) == LONG + b"\0"
    assert d.e.read(second + NAME, len(FULL) + 1) == FULL + b"\0"


def test_with_a_unicode_text_dll_only_the_box_is_wider(harness_dll, vanilla_dir):
    d = Details(harness_dll, vanilla_dir, install=True, unicode=True)
    assert d.state == 1
    assert d.rect() == (40, 217)
    assert d.e.read(DRAW, 6) == DRAW_STOCK
    for site, stock in ((FILLS[0], 0x40D700), (FILLS[1], 0x40D700), (KEEPS[0], 0x40D740), (KEEPS[1], 0x40D740)):
        assert site + 5 + struct.unpack("<i", d.e.read(site + 1, 4))[0] == stock


def test_another_build_installs_nothing(harness_dll, vanilla_dir):
    import kids_emu as K
    import names_emu
    w = names_emu.NamesWorld(vanilla_dir / "Virtual Families.exe", harness_dll, vanilla_dir, install=False)
    e = w.e
    e.imports.update({"GetCurrentProcess": lambda em: (0xFFFFFFFF, 0), "FlushInstructionCache": lambda em: (1, 12)})
    e.write(MAKE_BOX + 1, struct.pack("<i", 0x40DBD0 - (MAKE_BOX + 5)))
    e.call(e.dll_export("T_Unicode"), (0,))
    e.call(e.dll_export("T_Install"))
    assert e.r32(e.dll_export("VF1Fun_DetailsNames")) == 0
    assert e.read(DRAW, 6) == DRAW_STOCK
    assert all(s + 5 + struct.unpack("<i", e.read(s + 1, 4))[0] == 0x40D700 for s in FILLS)
    del K


def test_a_taken_draw_leaves_only_the_wider_box(harness_dll, vanilla_dir):
    import names_emu
    w = names_emu.NamesWorld(vanilla_dir / "Virtual Families.exe", harness_dll, vanilla_dir, install=False)
    e = w.e
    e.imports.update({"GetCurrentProcess": lambda em: (0xFFFFFFFF, 0), "FlushInstructionCache": lambda em: (1, 12)})
    taken = b"\xE9\x00\x00\x00\x00\x90"
    e.write(DRAW, taken)
    e.call(e.dll_export("T_Unicode"), (0,))
    e.call(e.dll_export("T_Install"))
    assert e.r32(e.dll_export("VF1Fun_DetailsNames")) == 1
    assert e.read(DRAW, 6) == taken
    assert all(s + 5 + struct.unpack("<i", e.read(s + 1, 4))[0] == 0x40D740 for s in KEEPS)
