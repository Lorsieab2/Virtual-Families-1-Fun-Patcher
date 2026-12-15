"""No widget on another, none cut off, every text whole: the patcher's own windows at 100%, 125% and 150%.

The owner (2026-12-08): "Make sure the buttons arent jumbled!!" (a new button once sat on top of the Time Warp row in
the Virtual Villagers patcher). Every window the patcher opens (the main window's three tabs, every Settings... window
and every Tools tab window) is opened for real, against a fake Documents folder with one family, with Tk's scaling at
96, 120 and 144 DPI (``tk scaling``: every font and every distance given in points grows with it; a window's size set
in pixels grows by as much), laid out by Tk and shown far off the screen. The main window is also checked as a short
screen gives it (the patcher is not DPI aware: to it, 1920x1080 at 150% is 1280x720) at its narrowest. In each:

* no two widgets that share a parent share a pixel (a notebook's pages are one at a time: only the shown one counts);
* no widget reaches past its parent or past its window (what a canvas scrolls excepted: it is scrolled into view);
* every label, button, check box and radio button is at least as big as its text needs (Tk's requested size).

The vf1fun.dll windows of the game itself are checked by tests/test_vf1fun_dialogs.py's "overlap" case.

With VF1_OVERLAP_SHOTS set to a folder, each window at each scaling is also saved there as a PNG (Windows draws the
window: PrintWindow), to look at by eye.
"""
from __future__ import annotations

import ctypes
import gc
import os
import re
import sys
import threading
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from tkinter import font as tkfont

import pytest

import vf1_patcher_gui as gui
import vf1_save_backup as sb
import vf1_skin_tones as sk
import test_skin_tones_tool as tst
from test_rename_family import options_bytes

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")

FOLDER = "Virtual Families - Modded"
SCALES = {100: 96 / 72, 125: 120 / 72, 150: 144 / 72}
TEXT_CLASSES = {"TLabel", "TButton", "TCheckbutton", "TRadiobutton", "TMenubutton", "Label", "Button", "Checkbutton",
                "Radiobutton"}
SCROLLING = {"Canvas", "Text"}
# The screen every window is checked on, at every scaling: 1024x768 less the taskbar, the smallest screen Windows
# runs on (and GitHub's test machines' screen). A window never opens bigger than its screen.
SCREEN = (1024, 740)
# VF1_OVERLAP_FONT=Verdana (or any family) draws every Tk font in that family: a wider font than Segoe UI shows a
# layout that only fits by luck.
WIDE_FONT = os.environ.get("VF1_OVERLAP_FONT", "")
_REAL_GEOMETRY = tk.Wm.wm_geometry


@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    scaling = root.tk.call("tk", "scaling")
    yield root
    root.tk.call("tk", "scaling", scaling)
    root.destroy()


@pytest.fixture
def documents(tmp_path):
    docs = tmp_path / "Documents"
    folder = docs / "LDW" / FOLDER
    folder.mkdir(parents=True)
    (folder / "Virtual Families0.ldw").write_bytes(options_bytes(["Lorsieab2", "", "", "", ""]))
    data = tst.fixture(tst.SIX_GEN)
    (folder / "Virtual Families1.ldw").write_bytes(data)
    tones = sk.sidecar_path(folder, 1)
    tones.parent.mkdir(parents=True)
    tones.write_bytes(tst.build(data, tst.FAMILY))
    return docs


def _off_screen(geometry: str) -> str:
    """A window's "+x+y" always far off the screen (its size kept), so nothing flashes on the player's desktop."""
    size = geometry.split("+")[0].split("-")[0]
    return f"{size}+-20000+-20000"


@pytest.fixture
def scaled(tk_root, monkeypatch):
    """Sets Tk's scaling (and has every named font follow it); every window opens off the screen."""
    real = tk.Wm.wm_geometry
    grow = {"percent": 100}

    def geometry(self, newGeometry=None):
        if newGeometry:
            size = re.match(r"(\d+)x(\d+)", newGeometry)
            if size:                                     # a window's set size grows with the scaling, as its text does
                w, h = (int(int(n) * grow["percent"] / 100) for n in size.groups())
                newGeometry = f"{w}x{h}" + newGeometry[size.end():]
            if "+" in newGeometry or "-" in newGeometry[1:]:
                newGeometry = _off_screen(newGeometry)
        return real(self, newGeometry)
    monkeypatch.setattr(tk.Wm, "wm_geometry", geometry)
    monkeypatch.setattr(tk.Wm, "geometry", geometry)
    real_init = tk.Toplevel.__init__

    def toplevel(self, *args, **kwargs):
        real_init(self, *args, **kwargs)
        self.attributes("-alpha", 0.0)                   # never seen, even when put on a screen to be drawn
        self.maxsize(*SCREEN)
        real(self, "+-20000+-20000")
    monkeypatch.setattr(tk.Toplevel, "__init__", toplevel)
    before = tk_root.tk.call("tk", "scaling")

    def set_scale(percent: int) -> None:
        grow["percent"] = percent
        tk_root.tk.call("tk", "scaling", SCALES[percent])
        for name in tkfont.names(tk_root):
            named = tkfont.nametofont(name, root=tk_root)
            named.configure(size=named.cget("size"))     # measured again at the new scaling
            if WIDE_FONT:
                named.configure(family=WIDE_FONT)
    families = {name: tkfont.nametofont(name, root=tk_root).cget("family") for name in tkfont.names(tk_root)}
    yield set_scale
    for name, family in families.items():
        tkfont.nametofont(name, root=tk_root).configure(family=family)
    tk_root.tk.call("tk", "scaling", before)
    for name in tkfont.names(tk_root):
        named = tkfont.nametofont(name, root=tk_root)
        named.configure(size=named.cget("size"))


def make_app(tk_root, tmp_path, documents, monkeypatch):
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: documents)
    monkeypatch.setattr(sb, "WindowsProcesses", tst.NoGame)
    for name in ("showinfo", "showerror", "showwarning"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, **k: None)
    top = tk.Toplevel(tk_root)
    app = gui.VF1PatcherGUI(top)
    app._open_work_wait = lambda label: None
    app._run_with_wait = lambda message, work: work()
    app.manifest_var.set(str(Path(gui.__file__).with_name("manifest.json")))
    app.load_manifest_settings()                            # the real patch list, as the player sees it
    vanilla = os.environ.get("VF1_VANILLA_DIR", "")
    if vanilla and Path(vanilla).is_dir():
        app.game_dir_var.set(vanilla)                       # read only: the picture tools draw the game's own art
    return app, top


# ------------------------------------------------------------------ the checks
def _rect(w):
    return w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height()


def _shown(w) -> bool:
    try:
        return bool(w.winfo_ismapped()) and w.winfo_width() > 1 and w.winfo_height() > 1
    except tk.TclError:
        return False


def _name(w) -> str:
    text = ""
    try:
        text = str(w.cget("text"))[:50]
    except (tk.TclError, AttributeError):
        pass
    return f"{w.winfo_class()} {str(w)!r}" + (f" ({text!r})" if text else "")


def _scrolls(w, top) -> bool:
    """Inside a scrolling canvas or text: such rows may be scrolled out of view."""
    parent = w
    while parent is not None and parent is not top:
        if parent is not w and parent.winfo_class() in SCROLLING:
            return True
        if parent.winfo_manager() == "canvas":              # a page shown in a canvas that scrolls it
            return True
        parent = parent.master
    return False


def problems_in(top) -> list[str]:
    top.update_idletasks()
    top.update()
    found: list[str] = []
    win = _rect(top)

    def inside(a, b):
        return b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3]

    def visit(parent):
        kids = [k for k in parent.winfo_children()
                if not isinstance(k, (tk.Toplevel, tk.Menu)) and k.winfo_toplevel() is top and _shown(k)]
        if parent.winfo_class() not in SCROLLING:
            boxes = [(k, _rect(k)) for k in kids if k.winfo_manager() in ("grid", "pack", "place")]
            for i, (a, ra) in enumerate(boxes):
                for b, rb in boxes[i + 1:]:
                    if ra[0] < rb[2] and rb[0] < ra[2] and ra[1] < rb[3] and rb[1] < ra[3]:
                        found.append(f"{_name(a)} {ra} overlaps {_name(b)} {rb}")
        for k in kids:
            r = _rect(k)
            if not _scrolls(k, top) and not inside(r, win):
                found.append(f"{_name(k)} {r} is cut off by the window's edge {win}")
            elif (parent is not top and parent.winfo_class() not in SCROLLING and k.winfo_manager() != "canvas"
                  and not inside(r, _rect(parent))):
                found.append(f"{_name(k)} {r} reaches past its parent {_name(parent)} {_rect(parent)}")
            if k.winfo_class() in TEXT_CLASSES:
                if k.winfo_width() < k.winfo_reqwidth() - 1 or k.winfo_height() < k.winfo_reqheight() - 1:
                    found.append(f"{_name(k)} is {k.winfo_width()}x{k.winfo_height()}, its text needs "
                                 f"{k.winfo_reqwidth()}x{k.winfo_reqheight()}")
            visit(k)
    visit(top)
    return found


# ------------------------------------------------------------------ screenshots (VF1_OVERLAP_SHOTS)
class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


def save_shot(top, path: Path) -> None:
    from PIL import Image
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    for f in (user32.GetDC, user32.ReleaseDC, user32.PrintWindow, user32.GetWindowRect, gdi32.CreateCompatibleDC,
              gdi32.CreateDIBSection, gdi32.SelectObject, gdi32.DeleteObject, gdi32.DeleteDC):
        f.restype = ctypes.c_void_p if f in (user32.GetDC, gdi32.CreateCompatibleDC, gdi32.CreateDIBSection,
                                             gdi32.SelectObject) else ctypes.c_int
    user32.GetDC.argtypes = [ctypes.c_void_p]
    user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
    gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
    gdi32.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
                                       ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_uint32]
    gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
    gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
    hwnd = int(top.wm_frame(), 16)
    rect = (ctypes.c_long * 4)()
    user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.GetWindowRect(hwnd, rect)
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    info = _BITMAPINFOHEADER(ctypes.sizeof(_BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    bitmap = gdi32.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
    old = gdi32.SelectObject(dc, bitmap)
    user32.PrintWindow(hwnd, dc, 2)                         # PW_RENDERFULLCONTENT
    data = ctypes.string_at(bits, w * h * 4)
    Image.frombuffer("RGBA", (w, h), data, "raw", "BGRA", 0, 1).convert("RGB").save(path)
    gdi32.SelectObject(dc, old)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)


# ------------------------------------------------------------------ the windows
def _folders(app):
    return app._save_folders()[1]


WINDOWS = {
    "Patch Selection Settings": lambda app: app.open_patch_selection_settings(),
    "Content Filters Settings": lambda app: app.open_content_filter_settings(),
    "More Events Settings": lambda app: app.open_more_events_settings(),
    "Custom Events Settings": lambda app: app.open_custom_events_window(),
    "Skin Tones Settings": lambda app: app.open_skin_tone_settings(),
    "Salary Multiplier Settings": lambda app: app.open_slider_settings("SalaryMultiplier"),
    "Bank Interest Rate Settings": lambda app: app.open_slider_settings("BankInterestRate"),
    "Difficulty Sliders": lambda app: app.open_difficulty_sliders(),
    "How to Use": lambda app: app.show_how_to_use_guide(),
    "Back Up Saves": lambda app: app._show_backup_chooser(_folders(app)),
    "Restore Saves": lambda app: app._show_restore_window(_folders(app)),
    "Copy Player Slot": lambda app: app._show_copy_dialog(_folders(app)),
    "Rename Family": lambda app: app._show_rename_dialog(_folders(app)),
    "Game Speed": lambda app: app._show_speed_dialog(_folders(app)),
    "Add Earlier Deaths to Revive": lambda app: app.revive_backfill(),
    "Check Saves and Logs": lambda app: app._show_log_tool_dialog(_folders(app), False),
    "Repair Saves and Logs": lambda app: app._show_log_tool_dialog(_folders(app), True),
    "Backups": lambda app: app.backups(),
    "Skin Tones": lambda app: app.skin_tones(),
    "Last Names": lambda app: app._show_last_names_dialog(_folders(app)),
    "Family Tree Maker": lambda app: app.open_family_tree(),
    "Game Mechanics": lambda app: app.game_mechanics(),
    "Picture Studio": lambda app: app.picture_maker(),
    "Game Text": lambda app: app.game_text(),
    "Unicode Font": lambda app: app.unicode_font(),
    "Translations": lambda app: app.translations(),
    "Write Family Roster": lambda app: app._show_roster_dialog(_folders(app)),
}


def _toplevels(root) -> set:
    out = set()

    def walk(w):
        for k in w.winfo_children():
            if isinstance(k, tk.Toplevel):
                out.add(k)
            walk(k)
    walk(root)
    return out


def _check(tk_root, top, title: str, percent: int) -> list[str]:
    with_shot = os.environ.get("VF1_OVERLAP_SHOTS")
    top.deiconify()
    problems = [f"{title} at {percent}%: {p}" for p in problems_in(top)]
    if with_shot:
        folder = Path(with_shot)
        folder.mkdir(parents=True, exist_ok=True)
        # Tk paints only what is on a screen: the window (fully transparent from the start) is put on it, drawn, saved
        _REAL_GEOMETRY(top, "+0+0")
        for _ in range(10):
            top.update()
            top.after(30)
        top.update()
        save_shot(top, folder / f"{title.replace(' ', '_')}_{percent}.png")
    return problems


def _close(tk_root, windows) -> None:
    for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
        tk_root.tk.call("after", "cancel", pending)
    for w in windows:
        try:
            w.grab_release()
            w.destroy()
        except tk.TclError:
            pass
    # The picture preview draws in a worker thread. If Python's garbage collector ran on that thread while the closed
    # window's Tk objects were still waiting to be freed, Tcl would abort the whole run (exit code 3). Let any worker
    # finish, then free them here, on the main thread.
    for t in threading.enumerate():
        if t is not threading.main_thread() and t.daemon and t.is_alive():
            t.join(timeout=60)
    gc.collect()


@pytest.mark.parametrize("percent", sorted(SCALES))
def test_the_main_window_has_no_widget_on_another_at(percent, tk_root, tmp_path, documents, monkeypatch, scaled):
    scaled(percent)
    app, top = make_app(tk_root, tmp_path, documents, monkeypatch)
    try:
        problems = []
        for index, tab in enumerate(("Patches", "Upscaling", "Tools")):
            app.sections.select(index)
            problems += _check(tk_root, top, f"Main window, {tab} tab", percent)
        assert not problems, "\n".join(problems)
    finally:
        _close(tk_root, [top])


def test_the_check_catches_a_jumbled_window(tk_root, scaled):
    """The check itself: a window with two buttons on one spot, a label squeezed below its words, and a button past
    the window's edge is reported for each, at every scaling."""
    for percent in sorted(SCALES):
        scaled(percent)
        top = tk.Toplevel(tk_root)
        try:
            top.geometry("200x80")
            ttk.Button(top, text="Time Warp").grid(row=0, column=0)
            ttk.Button(top, text="Revive Buried/Disappeared Villagers...").grid(row=0, column=0)
            frame = ttk.Frame(top, width=60, height=20)
            frame.grid(row=1, column=0, sticky="w")
            frame.grid_propagate(False)
            ttk.Label(frame, text="A label much wider than its box").grid(row=0, column=0)
            ttk.Button(top, text="Close").place(relx=0.9, rely=0.5)
            problems = "\n".join(problems_in(top))
            assert "('Time Warp')" in problems and "overlaps" in problems, problems
            assert "('A label much wider than its box')" in problems, problems
            assert "('Close')" in problems and "cut off by the window's edge" in problems, problems
        finally:
            top.destroy()

def test_the_main_window_on_a_short_screen_has_no_widget_on_another(tk_root, tmp_path, documents, monkeypatch, scaled):
    """The patcher is not DPI aware: Windows draws it larger itself, and to the patcher a 1920x1080 screen at 150% is
    1280x720 (less the taskbar). The main window is then shorter than it asks for, and must still give way cleanly."""
    scaled(100)
    app, top = make_app(tk_root, tmp_path, documents, monkeypatch)
    try:
        top.geometry(f"{top.minsize()[0]}x660")              # the narrowest the window may be made, and short
        problems = []
        for index, tab in enumerate(("Patches", "Upscaling", "Tools")):
            app.sections.select(index)
            problems += _check(tk_root, top, f"Main window on a short screen, {tab} tab", 100)
        assert not problems, "\n".join(problems)
    finally:
        _close(tk_root, [top])

@pytest.mark.parametrize("percent", sorted(SCALES))
@pytest.mark.parametrize("title", sorted(WINDOWS))
def test_no_widget_on_another_at(title, percent, tk_root, tmp_path, documents, monkeypatch, scaled):
    scaled(percent)
    app, top = make_app(tk_root, tmp_path, documents, monkeypatch)
    opened = []
    try:
        before = _toplevels(tk_root)
        WINDOWS[title](app)
        tk_root.update_idletasks()
        opened = [w for w in _toplevels(tk_root) - before if w is not top]
        assert opened, f"{title} opened no window"
        problems = []
        for k, window in enumerate(sorted(opened, key=str)):
            problems += _check(tk_root, window, title if k == 0 else f"{title} {k + 1}", percent)
        assert not problems, "\n".join(problems)
    finally:
        _close(tk_root, opened + [top])
