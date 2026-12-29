"""The Family Tree screen's last names on a second line (native/vf1fun/tree_names.inc).

Owner, 2026-12-08: "Can you put the last names on a new line below the last name in family trees?" (below the first
name). Proved by running the REAL vanilla executable's own call instructions in Unicorn (tests/names_emu.py) with a
harness DLL built from native/vf1fun/vf1fun.cpp: the first parent's DrawString call 0x439C74, the second parent's
0x439DB3 and each child's centred draw 0x439F49, retargeted by InstallTreeNames, draw the first word on one line and
the rest of the name on the next, each line with the game's own draw and font, whole (never "..."). A name with no last
name is drawn on one line as before. Owner, 2026-12-28 ("vf1 visual bugs"): the portraits hid the children's first
names; a child's two lines are now below the portrait, on a plate drawn 7 pixels taller (the frame draw 0x439F16 and a
dead child's shade 0x43A01D, in slices under the window's clip rectangle). The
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
extern "C" __declspec(dllexport) void __cdecl T_InstallMoney() { InstallMoneyBox(); }
'''


def build_harness(tmp_path, name):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    src = tmp_path / f"{name}_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / f"{name}_harness.dll"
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


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    return build_harness(tmp_path_factory.mktemp("tree_names"), "tree")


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
    assert w.e.r32(w.e.dll_export("VF1Fun_TreeNames")) == 5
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
    top, step = (y - 7, 14) if kind == "left" else (y - 4, 13)
    assert blits == line(w, first, x, top, kind) + line(w, last, x, top + step, kind)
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
    assert blits == line(w, b"Maximilianus", 361, 193, "centre") + line(w, b"Fitzgerald-Wolfe", 361, 206, "centre")
    assert w.width(b"Fitzgerald-Wolfe", FONT) > 94


def test_a_short_form_is_split_from_its_whole_name(harness_dll, vanilla_dir):
    w = world(harness_dll, vanilla_dir, unicode=True)
    blits = draw_at(w, 0x439F49, b"~short", 361, 197)
    assert blits == line(w, b"Maximiliana", 361, 193, "centre") + \
        line(w, b"Theodora-Wilhelmina Fitzgerald", 361, 206, "centre")


# ---- the child's plate: the frame picture is 74 high, its plate's edges at rows 51..52 and 71..72, the rows 80 apart
FRAME_ROWS, ROW_PITCH, PORTRAIT_LAST_ROW, NAME_ROW = 74, 80, 46, 53
VIEW = (34, 141, 740, 560)


def test_a_child_s_two_lines_are_between_the_portrait_and_the_next_row():
    first, second = NAME_ROW - 4, NAME_ROW - 4 + 13
    assert first > PORTRAIT_LAST_ROW and second + HEIGHT <= ROW_PITCH


def frames(w, child, name, y):
    """The game's own two calls for one child: its frame (0x439F16) and a dead child's shade (0x43A01D)."""
    e, made, clip = w.e, [], [VIEW]
    kinds = {0x44F960: ("frame", 5), 0x409A80: ("shade", 6)}

    def seam(target, kind, count):
        def drawn(em):
            made.append((kind, em.ecx, tuple(em.arg(i) for i in range(count)), clip[0]))
            return 0, 4 * count
        e.seam(target, drawn)
    for target, (kind, count) in kinds.items():
        seam(target, kind, count)

    def set_clip(em):
        clip[0] = tuple(em.arg(i) - (em.arg(i) >> 31 << 32) for i in range(4))
        return 0, 16
    e.seam(0x408410, set_clip)
    scene, record = e.alloc(0x40), e.alloc(0x800)
    for i, v in enumerate(VIEW):
        e.w32(scene + 8 + 4 * i, v)
    e.write(record + 0x1B8 + child * 0xD8, name.ljust(25, b"\0"))
    base = w.frame()
    x = 314
    w.run_window(0x439F16, 0x439F1B, {K.UC_X86_REG_ECX: 0x7777, K.UC_X86_REG_ESI: scene, K.UC_X86_REG_EDI: record},
                 esp=base, stack={base: 0xC2, base + 4: x, base + 8: y, base + 12: 0x3F800000, base + 16: 100,
                                  base + 0x6C: child})
    assert e.reg(K.UC_X86_REG_ESP) == base + 20 and clip[0] == VIEW
    w.run_window(0x43A01D, 0x43A022, {K.UC_X86_REG_ECX: 0x5555}, esp=base,
                 stack={base: 0x8888, base + 4: x, base + 8: y, base + 12: 0x80808080, base + 16: 0x3E99999A,
                        base + 20: 0x3F800000})
    assert e.reg(K.UC_X86_REG_ESP) == base + 24 and clip[0] == VIEW, "the screen's own clip rectangle is back"
    return made


def rows_of(made, kind, y):
    shown = {}
    for what, _this, args, clip in made:
        if what == kind:
            assert args[1] == 314 and (clip[0], clip[2]) == (VIEW[0], VIEW[2])
            for row in range(FRAME_ROWS):
                at = args[2] + row
                if clip[1] <= at < clip[3]:
                    assert at not in shown, "no row is drawn twice (the plate is half clear)"
                    shown[at] = row
    return {at - y: row for at, row in shown.items()}


@pytest.fixture()
def fresh(harness_dll, vanilla_dir):
    return world(harness_dll, vanilla_dir)


@pytest.mark.parametrize("child", [0, 5])
def test_a_child_with_a_last_name_has_a_taller_plate(fresh, child):
    made = frames(fresh, child, b"Margania Jegging", 230)
    for kind in ("frame", "shade"):
        rows = rows_of(made, kind, 230)
        assert sorted(rows) == list(range(FRAME_ROWS + 7)), "no gap"
        assert [rows[i] for i in range(69)] == list(range(69))
        assert all(66 <= rows[i] <= 69 for i in range(69, 76)), "the plate's plain inside, again"
        assert [rows[i] for i in range(76, 81)] == list(range(69, 74)), "then its lower edge"
    assert all(m[1] == 0x7777 and m[2][0] == 0xC2 and m[2][3:] == (0x3F800000, 100)
               for m in made if m[0] == "frame")
    assert all(m[1] == 0x5555 and m[2][0] == 0x8888 and m[2][3:] == (0x80808080, 0x3E99999A, 0x3F800000)
               for m in made if m[0] == "shade")


def test_a_child_without_a_last_name_has_the_stock_plate(fresh):
    assert frames(fresh, 2, b"Popy", 230) == [
        ("frame", 0x7777, (0xC2, 314, 230, 0x3F800000, 100), VIEW),
        ("shade", 0x5555, (0x8888, 314, 230, 0x80808080, 0x3E99999A, 0x3F800000), VIEW)]


@pytest.mark.parametrize("y", [VIEW[1] - 72, VIEW[3] - 72])     # scrolled half out at the top and at the bottom
def test_the_taller_plate_stays_inside_the_screen_s_view(fresh, y):
    rows = rows_of(frames(fresh, 1, b"Franco Richards", y), "frame", y)
    assert sorted(rows) == [r for r in range(81) if VIEW[1] <= y + r < VIEW[3]]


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
