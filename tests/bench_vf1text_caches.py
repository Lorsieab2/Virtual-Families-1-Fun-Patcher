"""Before/after timings for vf1text.dll's popup caches (tests/test_vf1text_caches.py proves the output the same).

    python tests/bench_vf1text_caches.py <old source root> <new source root> <work folder>

Each source root is a checkout of the repository (the old one: the commit before the caches). Both are built here
(vf1text.dll as shipped, and with one page of letters per font so that the emulator fills it quickly; the old source's
page count is changed in a copy for that), then the same calls are timed in the same emulator (VF1_VANILLA_DIR):
microseconds of the emulated call, the mean of N after one warm-up call. The translations lookup is timed natively
(a 32-bit program: GetModuleHandleW of a DLL that is not loaded, against the flag the load notice raises)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "patcher"))

VCVARS = r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat"
PARAGRAPH = ("Your family is growing! A new baby has arrived, and everyone in the house wants to hold her. Keep the "
             "nursery clean and the fridge full, and the little one will grow up happy and healthy.")
JAPANESE = "\u65e5\u672c\u8a9e\u306e\u6587\u7ae0\u3067\u3059\u3002\u304a\u5143\u6c17\u3067\u3059\u304b\u3002" * 4
FRENCH = "Une tr\u00e8s longue phrase traduite qui ne tient pas sur une ligne, \u00e9crite en fran\u00e7ais. " * 3


def env():
    installer = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                             "Microsoft Visual Studio", "Installer")
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")


def compile_line(folder: Path, line: str):
    bat = folder / "compile.bat"
    bat.write_text(f'@echo off\r\ncall "{VCVARS}" >nul || exit /b 1\r\n{line}\r\n')
    r = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True, env=env())
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)


def build(src: Path, out: Path, defines: str = "") -> Path:
    out.mkdir(parents=True, exist_ok=True)
    cpp = src / "native" / "vf1text" / "vf1text.cpp"
    compile_line(out, f'cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS- {defines} "{cpp}" /Fo"{out}\\vf1text.obj" '
                      f'/Fe"{out}\\vf1text.dll" /link kernel32.lib gdi32.lib /NXCOMPAT /SAFESEH:NO')
    return out / "vf1text.dll"


def one_page_copy(src: Path, work: Path) -> Path:
    """The old source with its 16 pages of letters made 1 (it has no setting for it)."""
    copy = work / "old-one-page" / "native" / "vf1text"
    if copy.exists():
        shutil.rmtree(copy)
    shutil.copytree(src / "native" / "vf1text", copy)
    for name, old, new in (("vf1text.cpp", "Sheet pages[16];", "Sheet pages[1];"),
                           ("glyph_gdi.inc", "if (f->pageCount >= 16) return 0;", "if (f->pageCount >= 1) return 0;")):
        p = copy / name
        text = p.read_text(encoding="utf-8")
        if old in text:
            p.write_text(text.replace(old, new), encoding="utf-8")
    return copy.parent.parent


def timed(fn, n: int) -> float:
    fn()
    t = time.perf_counter()
    for _ in range(n):
        fn()
    return (time.perf_counter() - t) / n * 1e6


def world(dll: Path, vanilla: Path):
    import text_emu
    w = text_emu.TextWorld(vanilla / "Virtual Families.exe", dll, vanilla, install=True, real_gdi=True)
    assert w.installed == 1
    return w


def emulated(dll: Path, one_page: Path, vanilla: Path) -> dict:
    import vf1_text
    w = world(dll, vanilla)
    out = {}
    out["wrap, stock English paragraph (draw)"] = timed(lambda: w.wrap(PARAGRAPH.encode(), 432, limit=50_000_000), 20)
    out["wrap, stock English paragraph (measure)"] = timed(
        lambda: w.wrap(PARAGRAPH.encode(), 432, measure=True, limit=50_000_000), 20)
    out["wrap, Japanese (draw)"] = timed(lambda: w.wrap(vf1_text.encode(JAPANESE), 300, limit=200_000_000), 10)
    out["wrap, French (draw)"] = timed(lambda: w.wrap(vf1_text.encode(FRENCH), 300, limit=200_000_000), 10)
    tall = vf1_text.encode(("Une tr\u00e8s longue phrase traduite. " * 120).strip())
    out["wrap, taller than the screen (draw)"] = timed(lambda: w.wrap(tall, 160, limit=900_000_000), 3)
    p = world(one_page, vanilla)
    for k in range(13):
        p.draw(vf1_text.encode("".join(chr(c) for c in range(0x5000 + 100 * k, 0x5000 + 100 * (k + 1)))))
    last = vf1_text.encode("".join(chr(c) for c in range(0x5000 + 1200, 0x5000 + 1300)))
    out["draw 100 letters past a full page"] = timed(lambda: p.draw(last), 5)
    return out


NATIVE = r"""
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
typedef LONG (NTAPI *RegFn)(ULONG, void *, void *, void **);
static volatile LONG Flag = 0;
static void NTAPI Told(ULONG reason, const void *d, void *c) { (void)d; (void)c; if (reason == 1) Flag = 1; }
int main(void) {
    const int n = 2000000;
    LARGE_INTEGER f, a, b;
    QueryPerformanceFrequency(&f);
    volatile UINT_PTR sink = 0;
    QueryPerformanceCounter(&a);
    for (int i = 0; i < n; ++i) sink += (UINT_PTR)GetModuleHandleW(L"vf1tr.dll");
    QueryPerformanceCounter(&b);
    double before = (double)(b.QuadPart - a.QuadPart) * 1e6 / (double)f.QuadPart / n;
    RegFn reg = (RegFn)GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "LdrRegisterDllNotification");
    void *cookie = 0;
    reg(0, (void *)&Told, 0, &cookie);
    QueryPerformanceCounter(&a);
    for (int i = 0; i < n; ++i) if (InterlockedExchange(&Flag, 0)) sink += (UINT_PTR)GetModuleHandleW(L"vf1tr.dll");
    QueryPerformanceCounter(&b);
    double after = (double)(b.QuadPart - a.QuadPart) * 1e6 / (double)f.QuadPart / n;
    printf("%.4f %.4f\n", before, after);
    return 0;
}
"""


def native(work: Path) -> tuple[float, float]:
    src = work / "lookup.c"
    src.write_text(NATIVE)
    exe = work / "lookup.exe"
    compile_line(work, f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 "{src}" /Fe"{exe}" /Fo"{work}\\lookup.obj"')
    before, after = subprocess.run([str(exe)], capture_output=True, text=True).stdout.split()
    return float(before), float(after)


def main():
    old_src, new_src, work = (Path(a) for a in sys.argv[1:4])
    vanilla = Path(os.environ["VF1_VANILLA_DIR"])
    old = build(old_src, work / "old")
    new = build(new_src, work / "new")
    old1 = build(one_page_copy(old_src, work), work / "old1")
    new1 = build(new_src, work / "new1", "/DVF1TEXT_LETTER_PAGES=1")
    a = emulated(old, old1, vanilla)
    b = emulated(new, new1, vanilla)
    print(f"{'call (emulated, us per call)':45} {'before':>12} {'after':>12} {'x faster':>9}")
    for k in a:
        print(f"{k:45} {a[k]:12.0f} {b[k]:12.0f} {a[k] / b[k]:9.1f}")
    before, after = native(work)
    print(f"{'translations lookup per draw (native, us)':45} {before:12.4f} {after:12.4f} {before / after:9.1f}")


if __name__ == "__main__":
    main()
