"""vf1text.dll does no work twice for a popup drawn on every frame (the owner, 2026-12-11: "i find noticeable lag with
popups and changing screens"; the HD Remaster performance standards: process once, cache, update only when something
changes).

* The word wrapper (native/vf1text/wrap.inc WrapText): a text wrapped again unchanged makes the same draws, letter for
  letter, as the first time and as the stock game -- without being wrapped again (the stock wrapper is not entered, ICU
  is not asked again); another width, color or font is wrapped afresh.
* The translations lookup (screen.inc TranslationsModule): with Windows telling the DLL of each DLL load, vf1tr.dll is
  looked for once and then only after a load, and found at the first draw after it loads; where Windows' notice cannot
  be had (this emulator by default), it is looked for on every draw, as before. A native program proves the notice comes
  for every DLL loaded.
* The letter pages (vf1text.cpp PageFor): a font whose pages are full reuses its least recently used page, so a letter
  past the last page is kept (drawn by Windows once), not drawn again on every frame; a letter drawn again after its page
  was reused has the same pixels. Built here with one page so that the emulator fills it quickly.

tests/bench_vf1text_caches.py gives the before/after timings."""
from __future__ import annotations

import os
import subprocess

import pytest

from conftest import ROOT

import vf1_text

VCVARS = r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat"
PARAGRAPH = ("Your family is growing! A new baby has arrived, and everyone in the house wants to hold her. Keep the "
             "nursery clean and the fridge full, and the little one will grow up happy and healthy.")
JAPANESE = "\u65e5\u672c\u8a9e\u306e\u6587\u7ae0\u3067\u3059\u3002\u304a\u5143\u6c17\u3067\u3059\u304b\u3002" * 4
FRENCH = "Une tr\u00e8s longue phrase traduite qui ne tient pas sur une ligne, \u00e9crite en fran\u00e7ais. " * 3


def _toolchain():
    if os.name != "nt" or not os.path.isfile(VCVARS):
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    installer = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                             "Microsoft Visual Studio", "Installer")
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")


def _compile(folder, line):
    """Runs one compiler line after vcvars32.bat (from a batch file: cmd.exe takes no quotes from a list)."""
    bat = folder / "compile.bat"
    bat.write_text(f'@echo off\r\ncall "{VCVARS}" >nul || exit /b 1\r\n{line}\r\n')
    return subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True, env=_toolchain())


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    env = _toolchain()
    out = tmp_path_factory.mktemp("caches_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_text.bat")], capture_output=True, text=True,
                       env=dict(env, VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return out


@pytest.fixture(scope="module")
def one_page(tmp_path_factory):
    """vf1text.dll as shipped but with one page of letters per font, so the emulator fills it quickly."""
    _toolchain()
    out = tmp_path_factory.mktemp("one_page_build")
    src = ROOT / "native" / "vf1text" / "vf1text.cpp"
    r = _compile(out, f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX /LD /GS- /DVF1TEXT_LETTER_PAGES=1 "{src}" '
                      f'/Fo"{out}\\vf1text.obj" /Fe"{out}\\vf1text.dll" /link kernel32.lib gdi32.lib /NXCOMPAT '
                      f'/SAFESEH:NO')
    assert r.returncode == 0 and (out / "vf1text.dll").is_file(), r.stdout + r.stderr
    return out / "vf1text.dll"


def _world(dll, vanilla_dir, install=True, real_gdi=True):
    pytest.importorskip("unicorn")
    import vf1_glyph_gdi as g
    if real_gdi and not g.AVAILABLE:
        pytest.skip("needs Windows GDI")
    import text_emu
    w = text_emu.TextWorld(vanilla_dir / "Virtual Families.exe", dll, vanilla_dir, install=install, real_gdi=real_gdi)
    if install:
        assert w.installed == 1
    return w


def same_pixels(world, blits):
    """Blits with each source named by what it is and the source box's pixels: two calls (or two processes) that give
    the same are the same pixels on the screen."""
    tints = {v: k[1] for k, v in world.tints.items()}
    out = []
    for b in blits:
        info = world.surfaces.get(b[1])
        source = ("tint", tints[b[1]]) if b[1] in tints else (info or {}).get("tag", b[1])
        px = b""
        if info and b[2][2] > 0 and b[2][3] > 0:
            sx, sy, sw, sh = b[2]
            rows = [world.e.read(info["px"] + ((sy + y) * info["w"] + sx) * 4, sw * 4) for y in range(sh)]
            px = b"".join(rows)
        out.append((b[0], source) + tuple(b[2:]) + (px,))
    return out


class Counter:
    """Counts how often the emulated code reaches an address."""

    def __init__(self, world, address):
        import kids_emu as K
        self.n = 0

        def hit(uc, a, size, user):
            self.n += 1
        world.e.uc.hook_add(K.UC_HOOK_CODE, hit, begin=address, end=address)


STOCK_BODY = 0x409D76      # the stock wrapper, entered past its first instruction (names.inc WrapStock)


# --------------------------------------------------------------------------- the word wrapper
def test_an_unchanged_text_is_drawn_as_the_stock_game_without_being_wrapped_again(built, vanilla_dir):
    stock = _world(built / "vf1text.dll", vanilla_dir, install=False, real_gdi=False)
    w = _world(built / "vf1text.dll", vanilla_dir, real_gdi=False)
    entered = Counter(w, STOCK_BODY)
    data = PARAGRAPH.encode()
    for font in ("SegoeUiBold18", "SegoeUiBold24"):
        for width in (432, 300):
            r0, b0 = stock.wrap(data, width, font, x=11, y=7, limit=5_000_000)
            want = (r0, same_pixels(stock, b0))
            before = entered.n
            first = w.wrap(data, width, font, x=11, y=7, limit=5_000_000)
            assert entered.n == before + 1
            for x, y in ((11, 7), (11, 7), (40, 300)):
                r, b = w.wrap(data, width, font, x=x, y=y, limit=5_000_000)
                r0, b0 = stock.wrap(data, width, font, x=x, y=y, limit=5_000_000)
                assert (r, same_pixels(w, b)) == (r0, same_pixels(stock, b0)), (font, width, x, y)
            assert entered.n == before + 1                    # drawn again from what was kept
            assert (first[0], same_pixels(w, first[1])) == want
            m = w.wrap(data, width, font, measure=True)
            assert m == stock.wrap(data, width, font, measure=True) and m[1] == []
            assert w.wrap(data, width, font, measure=True) == m
    # a color of its own is wrapped afresh, and drawn in that color
    before = entered.n
    r, b = w.wrap(data, 432, "SegoeUiBold18", colour=0xFF3060C0, limit=5_000_000)
    r0, b0 = stock.wrap(data, 432, "SegoeUiBold18", colour=0xFF3060C0, limit=5_000_000)
    assert entered.n == before + 1 and (r, same_pixels(w, b)) == (r0, same_pixels(stock, b0))


def test_a_text_the_dll_wraps_itself_is_wrapped_once(built, vanilla_dir):
    import vf1_line_break as lb
    if lb.icu() is None:
        pytest.skip("needs Windows' icu.dll")
    fresh = _world(built / "vf1text.dll", vanilla_dir)
    w = _world(built / "vf1text.dll", vanilla_dir)
    for text in (JAPANESE, FRENCH):
        data = vf1_text.encode(text)
        for width in (300, 180):
            # what a process that never saw the text draws (its first wrap), against this one's later wraps
            r0, b0 = fresh.wrap(data, width, x=5, y=9, limit=200_000_000)
            want = (r0, same_pixels(fresh, b0))
            assert (lambda r: (r[0], same_pixels(w, r[1])))(w.wrap(data, width, x=5, y=9, limit=200_000_000)) == want
            asked = len(w.icu_calls)
            for _ in range(3):
                r, b = w.wrap(data, width, x=5, y=9, limit=200_000_000)
                assert (r, same_pixels(w, b)) == want, (text, width)
            assert w.wrap(data, width, measure=True)[0] == r0
            assert len(w.icu_calls) == asked                  # not broken into lines again
    # the cache holds 64 texts: many others in between, and the first is still drawn the same
    for k in range(80):
        w.wrap(vf1_text.encode(f"\u00c9t\u00e9 {k} " * 5), 200, limit=50_000_000)
    r, b = w.wrap(vf1_text.encode(JAPANESE), 300, x=5, y=9, limit=200_000_000)
    r0, b0 = fresh.wrap(vf1_text.encode(JAPANESE), 300, x=5, y=9, limit=200_000_000)
    assert (r, same_pixels(w, b)) == (r0, same_pixels(fresh, b0))


def test_a_text_taller_than_the_screen_is_cut_the_same_each_frame(built, vanilla_dir):
    """The wrapper's box on the screen (screen.inc WrapOnScreen, whose cut halves the text again and again): every
    frame the same lines, the same "…"."""
    fresh = _world(built / "vf1text.dll", vanilla_dir)
    w = _world(built / "vf1text.dll", vanilla_dir)
    tall = vf1_text.encode(("Une tr\u00e8s longue phrase traduite. " * 120).strip())
    r0, b0 = fresh.wrap(tall, 160, x=10, y=40, limit=900_000_000)
    want = (r0, same_pixels(fresh, b0))
    for _ in range(3):
        r, b = w.wrap(tall, 160, x=10, y=40, limit=900_000_000)
        assert (r, same_pixels(w, b)) == want


# --------------------------------------------------------------------------- the translations lookup
def _lookups(w):
    """Counts GetModuleHandleW(L"vf1tr.dll")."""
    calls = {"n": 0}
    inner = w.e.imports["GetModuleHandleW"]

    def counted(em):
        if em.arg(0) and em.wstr(em.arg(0)).lower() == "vf1tr.dll":
            calls["n"] += 1
        return inner(em)
    w.e.imports["GetModuleHandleW"] = counted
    w.e.dyn_procs["VF1Tr_Active"] = lambda emu: (1, 0)
    w.e.dyn_procs["VF1Tr_EnglishOf"] = lambda emu: (emu.arg(0), 0)
    return calls


def test_without_the_load_notice_vf1tr_is_looked_for_on_every_draw(built, vanilla_dir):
    w = _world(built / "vf1text.dll", vanilla_dir, real_gdi=False)
    calls = _lookups(w)
    for k in range(4):
        assert w.draw(b"Hello", x=790, y=10)[0][3] == (790, 10)         # stock English, no translation: as before
        assert calls["n"] == k + 1
    w.e.modules["vf1tr.dll"] = 0x6900                                     # Translations load
    blits = w.draw(b"Hello", x=790, y=10)
    assert calls["n"] == 5 and blits[-1][3][0] + blits[-1][2][2] <= 800   # found: the text is kept on the screen
    w.draw(b"Hello", x=790, y=10)
    assert calls["n"] == 5                                                # and never looked for again


def test_with_the_load_notice_vf1tr_is_looked_for_only_after_a_load(built, vanilla_dir):
    w = _world(built / "vf1text.dll", vanilla_dir, real_gdi=False)
    calls = _lookups(w)
    told = {}

    def register(em):                    # LdrRegisterDllNotification(flags, callback, context, &cookie)
        told["callback"] = em.arg(1)
        em.w32(em.arg(3), 0x4242)
        return 0, 16
    pinned = []

    def pin(em):                         # GetModuleHandleExW(flags, address, &module)
        pinned.append(em.arg(0))
        em.w32(em.arg(2), 0x10000000)
        return 1, 12
    w.e.modules["ntdll.dll"] = 0x7100
    w.e.dyn_procs["LdrRegisterDllNotification"] = register
    w.e.imports["GetModuleHandleExW"] = pin
    for _ in range(5):
        assert w.draw(b"Hello", x=790, y=10)[0][3] == (790, 10)
    assert calls["n"] == 1 and told and pinned == [0x5]     # one look; FROM_ADDRESS | PIN before the callback is given
    w.e.call(told["callback"], (2, 0, 0))                    # a DLL unloads: nothing to look for
    w.draw(b"Hello", x=790, y=10)
    assert calls["n"] == 1
    w.e.call(told["callback"], (1, 0, 0))                    # some other DLL loads: looked for once more
    w.draw(b"Hello", x=790, y=10)
    w.draw(b"Hello", x=790, y=10)
    assert calls["n"] == 2
    w.e.modules["vf1tr.dll"] = 0x6900                         # vf1tr.dll loads (the notice comes as it is mapped)
    w.e.call(told["callback"], (1, 0, 0))
    blits = w.draw(b"Hello", x=790, y=10)
    assert calls["n"] == 3 and blits[-1][3][0] + blits[-1][2][2] <= 800
    w.draw(b"Hello", x=790, y=10)
    assert calls["n"] == 3


NATIVE_NOTICE = r"""
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
typedef LONG (NTAPI *RegFn)(ULONG, void *, void *, void **);
typedef LONG (NTAPI *UnregFn)(void *);
static volatile LONG Loaded;
static void NTAPI Told(ULONG reason, const void *data, void *context) { (void)data; (void)context; if (reason == 1) Loaded = 1; }
int main(void) {
    HMODULE nt = GetModuleHandleW(L"ntdll.dll");
    RegFn reg = (RegFn)GetProcAddress(nt, "LdrRegisterDllNotification");
    UnregFn unreg = (UnregFn)GetProcAddress(nt, "LdrUnregisterDllNotification");
    void *cookie = 0;
    if (!reg || reg(0, (void *)&Told, 0, &cookie) < 0) { printf("no notice\n"); return 2; }
    static const wchar_t *names[] = { L"version.dll", L"msimg32.dll", L"winmm.dll", L"dbghelp.dll" };
    int ok = 1;
    for (int i = 0; i < 4; ++i) {
        if (GetModuleHandleW(names[i])) continue;                  /* already in: no load to tell of */
        Loaded = 0;
        HMODULE m = LoadLibraryW(names[i]);
        int seen = Loaded && GetModuleHandleW(names[i]) == m;     /* told, and findable once told */
        printf("%ls %d\n", names[i], seen);
        if (!m || !seen) ok = 0;
    }
    unreg(cookie);
    return ok ? 0 : 1;
}
"""


def test_windows_tells_of_every_dll_load(tmp_path):
    """The notice TranslationsModule relies on, in a real 32-bit process: raised for each DLL that loads, by the time
    LoadLibraryW returns, and the DLL is then found by GetModuleHandleW."""
    _toolchain()
    src = tmp_path / "notice.c"
    src.write_text(NATIVE_NOTICE)
    exe = tmp_path / "notice.exe"
    r = _compile(tmp_path, f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /W4 /WX "{src}" /Fe"{exe}" /Fo"{tmp_path}\\notice.obj"')
    assert r.returncode == 0 and exe.is_file(), r.stdout + r.stderr
    run = subprocess.run([str(exe)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert " 1" in run.stdout


# --------------------------------------------------------------------------- the letter pages
def _letters(start, n):
    return "".join(chr(cp) for cp in range(start, start + n))


def _glyph_pixels(w, blit):
    info = w.surfaces.get(blit[1])
    if info is None:                                           # the game's own letters (its tinted sheet)
        return b"game"
    sx, sy, sw, sh = blit[2]
    return b"".join(w.e.read(info["px"] + ((sy + y) * info["w"] + sx) * 4, sw * 4) for y in range(sh))


def test_a_full_font_keeps_drawing_new_letters_once(one_page, vanilla_dir):
    w = _world(one_page, vanilla_dir)
    first = _letters(0x4E00, 60)
    b = w.draw(vf1_text.encode(first), x=0, y=0)
    first_px = [_glyph_pixels(w, x) for x in b]
    first_boxes = [(x[2][2], x[2][3]) for x in b]
    page = next(x[1] for x in b if w.surfaces[x[1]]["tag"] == "created")     # the font's page (not a shipped sheet)
    # about 50 ideographs fit a band of 1024 pixels, 16 bands a page: 1,200 more fill it and go on past it
    for k in range(12):
        w.draw(vf1_text.encode(_letters(0x5000 + 100 * k, 100)), x=0, y=40)
    last = vf1_text.encode(_letters(0x5000 + 1100, 100))
    drawn = w.gdi_calls.count("TextOutW")
    again = w.draw(last, x=0, y=40)
    assert w.gdi_calls.count("TextOutW") == drawn              # kept: not drawn by Windows again on this frame
    assert all(x[1] == page or w.surfaces[x[1]]["tag"].startswith("patcher:") for x in again)   # the one page
    # the first letters were on the page that was reused: drawn again, with the same pixels and boxes
    b2 = w.draw(vf1_text.encode(first), x=0, y=0)
    assert w.gdi_calls.count("TextOutW") > drawn
    assert [(x[2][2], x[2][3]) for x in b2] == first_boxes and [x[3] for x in b2] == [x[3] for x in b]
    assert [_glyph_pixels(w, x) for x in b2] == first_px
    assert [x[2] for x in b2 if x[1] == page] != [x[2] for x in b if x[1] == page]   # made again, elsewhere on it
    drawn = w.gdi_calls.count("TextOutW")
    w.draw(vf1_text.encode(first), x=0, y=0)
    assert w.gdi_calls.count("TextOutW") == drawn


def test_shipped_pages_draw_the_same_letters_as_a_one_page_build(built, one_page, vanilla_dir):
    """Before any page is full, the reused-page rule changes nothing: the same letters at the same places."""
    a, b = _world(built / "vf1text.dll", vanilla_dir), _world(one_page, vanilla_dir)
    text = vf1_text.encode(_letters(0x4E00, 40) + " Zo\u00eb \u0645\u0631\u062d\u0628\u0627 \U0001F600")
    ba, bb = a.draw(text, x=3, y=4), b.draw(text, x=3, y=4)
    assert [(x[2], x[3], _glyph_pixels(a, x)) for x in ba] == [(x[2], x[3], _glyph_pixels(b, x)) for x in bb]
