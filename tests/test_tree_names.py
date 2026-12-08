"""The Family Tree screen's last names on a second line (native/vf1fun/tree_names.inc).

Owner, 2026-12-08: "Can you put the last names on a new line below the last name in family trees?" (below the first
name). Proved by running the REAL vanilla executable's own call instructions in Unicorn (tests/names_emu.py) with a
harness DLL built from native/vf1fun/vf1fun.cpp: the first parent's DrawString call 0x439C74, the second parent's
0x439DB3 and each child's centred draw 0x439F49, retargeted by InstallTreeNames, draw the first word on one line and
the rest of the name on the next, each line with the game's own draw and font, whole (never "..."); the two lines sit
one half line above and below where the one line was. A name with no last name is drawn on one line as before. The
screen's own layout (rows 80 apart, frames 74 high) comes from tests/test_name_fit.py's tree fixture, run again here.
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
WHITE = 0xFFFFFFFF
SITES = {"parent1": (0x439C74, "left"), "parent2": (0x439DB3, "left"), "child": (0x439F49, "centre")}
FONT = "SegoeUiBold18"
HEIGHT = 18

HARNESS = r'''
#include "@SOURCE@"
static const char *__cdecl Whole(const char *s) {
    static const char whole[] = "Maximiliana Theodora-Wilhelmina Fitzgerald";
    return s && s[0] == '~' ? whole : s;
}
static int __stdcall HooksIn() { return 1; }
extern "C" __declspec(dllexport) void __cdecl T_Unicode(int on) {
    TextFullName = on ? &Whole : 0;
    TextActive = on ? &HooksIn : 0;
}
extern "C" __declspec(dllexport) void __cdecl T_Install() { InstallTreeNames(); }
'''


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("tree_names")
    src = tmp_path / "tree_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "tree_harness.dll"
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


def world(dll, vanilla_dir, install=True, unicode=False):
    import names_emu
    w = names_emu.NamesWorld(vanilla_dir / "Virtual Families.exe", dll, vanilla_dir, install=False)
    e = w.e
    e.imports.update({"GetCurrentProcess": lambda em: (0xFFFFFFFF, 0),
                      "FlushInstructionCache": lambda em: (1, 12)})
    e.call(e.dll_export("T_Unicode"), (1 if unicode else 0,))
    if install:
        e.call(e.dll_export("T_Install"))
    return w


@pytest.fixture(scope="module")
def patched(harness_dll, vanilla_dir):
    w = world(harness_dll, vanilla_dir)
    assert w.e.r32(w.e.dll_export("VF1Fun_TreeNames")) == 3
    return w


@pytest.fixture(scope="module")
def stock(harness_dll, vanilla_dir):
    return world(harness_dll, vanilla_dir, install=False)


def draw_at(w, site, text, x, y):
    """The game's own call instruction at `site` (push order: text, x, y, colour, font) on a game window."""
    e = w.e
    holder = e.alloc(8)
    e.w32(holder, w.window)
    base = w.frame()
    w.blits = []
    w.run_window(site, site + 5, {K.UC_X86_REG_ECX: holder}, esp=base,
                 stack={base: w.cstr(text), base + 4: x & 0xFFFFFFFF, base + 8: y, base + 12: WHITE,
                        base + 16: w.fonts[FONT]})
    return list(w.blits)


def line(w, text, x, y, kind):
    if kind == "centre":
        x = x - w.width(text, FONT) // 2                # 0x409D46..0x409D4D: cdq / sub / sar
    return w.draw(text, FONT, x=x, y=y)


def test_the_font_is_18_pixels_high(patched):
    assert patched.e.call(0x4023F0, (0,), ecx=patched.fonts[FONT]) == HEIGHT


@pytest.mark.parametrize("who", SITES)
@pytest.mark.parametrize("name,first,last", [
    (b"Papiri Smith", b"Papiri", b"Smith"),
    (b"Zest Carrera-Valiant", b"Zest", b"Carrera-Valiant"),          # hyphenated: stays together
    (b"Ann van der Berg", b"Ann", b"van der Berg"),                  # several words: stay together on line 2
    (b"Bartholomew  Christopherson", b"Bartholomew", b"Christopherson"),
])
def test_the_last_name_is_drawn_on_the_line_below(patched, who, name, first, last):
    w = patched
    site, kind = SITES[who]
    x, y = (147, 181) if kind == "left" else (361, 197)
    blits = draw_at(w, site, name, x, y)
    top = y - HEIGHT // 2
    assert blits == line(w, first, x, top, kind) + line(w, last, x, top + HEIGHT, kind)
    assert not any(b[2] == g[2] for b in blits for g in w.draw(b"\x85", FONT)), "never an ellipsis"


@pytest.mark.parametrize("who", SITES)
@pytest.mark.parametrize("name", [b"Zest", b"Carrera", b"Bob "])
def test_a_name_without_a_last_name_is_one_line_as_before(patched, stock, who, name):
    site, kind = SITES[who]
    x, y = (147, 181) if kind == "left" else (361, 197)
    def placed(blits):                                  # each world has its own font surface: compare the rest
        return [(b[2], b[3]) for b in blits]
    assert placed(draw_at(patched, site, name, x, y)) == placed(draw_at(stock, site, name, x, y))


def test_a_wide_name_is_drawn_whole(patched):
    """Wider than a child's 94-pixel frame: both lines whole, past the frame."""
    w = patched
    name = b"Maximilianus Fitzgerald-Wolfe"
    blits = draw_at(w, 0x439F49, name, 361, 197)
    assert blits == line(w, b"Maximilianus", 361, 188, "centre") + line(w, b"Fitzgerald-Wolfe", 361, 206, "centre")
    assert w.width(b"Fitzgerald-Wolfe", FONT) > 94


def test_a_short_form_is_split_from_its_whole_name(harness_dll, vanilla_dir):
    w = world(harness_dll, vanilla_dir, unicode=True)
    blits = draw_at(w, 0x439F49, b"~short", 361, 197)
    assert blits == line(w, b"Maximiliana", 361, 188, "centre") + \
        line(w, b"Theodora-Wilhelmina Fitzgerald", 361, 206, "centre")


def test_the_second_line_stays_above_the_next_row():
    """Children's frames are 74 high and their rows 80 apart (test_the_screen_layout_numbers): a child's name is
    drawn 53 below its frame's top, so its second line ends at the next row's frame top, not over it."""
    frame_top, row_pitch, name_y = 144, 80, 197
    second_bottom = name_y - HEIGHT // 2 + 2 * HEIGHT
    assert second_bottom <= frame_top + row_pitch


def test_the_screen_layout_numbers(vanilla_dir):
    """The numbers used above, from the game's own Family Tree draw with one family of six children."""
    import struct
    import ui_emu
    from unicorn import UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_ESP
    e = ui_emu.UiEmu(vanilla_dir)
    texts = []

    def record():
        esp = e.u.reg_read(UC_X86_REG_ESP)
        ra, text, x, y = struct.unpack("<IIii", e.u.mem_read(esp, 16))
        texts.append((ra, bytes(e.u.mem_read(text, 40)).split(b"\0")[0], x, y))
        e._return(0, 0x14)
    for addr in (0x409CC0, 0x409D20):
        e.hooks[addr] = record
    e.u.hook_add(UC_HOOK_CODE, e._code, begin=0x409CC0, end=0x409CC0)
    for addr in (0x439790, 0x439930):
        e.hooks[addr] = e._text(0x1C)
        e.u.hook_add(UC_HOOK_CODE, e._code, begin=addr, end=addr)
    screen = e.alloc(0x200)
    e.run(0x438AB5, 0x438BFE, regs={"esi": screen, "edi": screen + 0x68, "ebx": 0, "ecx": e.mgr})
    db = 0x5AB908
    e.w32(db, 1)
    rec = db + 4
    e.u.mem_write(rec, bytes(0x6C8))
    e.w8(rec, 1)
    e.u.mem_write(rec + 4, b"P1\0")
    e.w32(rec + 0x2C, 5)
    e.w8(rec + 0xF6, 1)
    e.u.mem_write(rec + 0xDC, b"P2\0")
    e.w32(rec + 0x104, 6)
    e.w32(rec + 0x1B4, 6)
    for k in range(6):
        e.u.mem_write(rec + 0x1B8 + k * 0xD8, b"C%d\0" % k)
        e.w32(rec + k * 0xD8 + 0x1E0, 7 + k)
    e.take()
    e.call(0x43A1B0, (), ecx=screen)
    frames = [d for d in e.take() if d.get("file") == "familytree_childframe.png" and d["kind"] == "blit"]
    names = {t[1]: t for t in texts}
    assert (names[b"P1"][2:], names[b"P2"][2:]) == ((147, 181), (147, 251))
    assert sorted({f["y"] for f in frames}) == [144, 224]
    assert {f["rect"][3] for f in frames} == {74}
    assert names[b"C0"][2:] == (361, 197) and names[b"C4"][3] == 277
