"""Scroll bars on every list (patcher/vf1_scrollbars.py, the Virtual Villagers Fun Patcher's src/vv_scrollbars.py; the
owner, 2026-11-11: "i wanted the sideways scrolling and vertical scrolling everywhere in the patcher"; 2026-12-12: both
bars on every window, always shown, grayed when nothing overflows).

A list gets a vertical and a sideways bar (scroll_both.AlwaysScrollbar), both always on screen: grayed while the list
fits its box that way, live once it is taller or wider. Every list in the patcher window's tools is made that way.
"""
import re
import tkinter as tk
from pathlib import Path

import pytest

import scroll_both
import vf1_scrollbars as bars

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.geometry("+0+0")
    yield root
    root.destroy()


def shown(widget) -> bool:
    return bool(widget.winfo_manager()) and widget.winfo_ismapped()


def scroll_bars(holder):
    return [w for w in holder.winfo_children() if isinstance(w, bars.AutoScrollbar)]


def test_both_bars_are_always_shown_grayed_while_the_list_fits_and_live_once_it_does_not(tk_root):
    window = tk.Toplevel(tk_root)
    try:
        holder, listbox = bars.scrolled_listbox(window, height=5, width=20, exportselection=False)
        holder.pack()
        assert len(scroll_bars(holder)) == 2
        assert all(isinstance(bar, scroll_both.AlwaysScrollbar) for bar in scroll_bars(holder))
        down = next(bar for bar in scroll_bars(holder) if str(bar.cget("orient")) == "vertical")
        across = next(bar for bar in scroll_bars(holder) if str(bar.cget("orient")) == "horizontal")
        for n in range(3):
            listbox.insert("end", f"Save {n + 1}: short")
        window.update()
        assert shown(down) and shown(across)                       # always on screen
        assert not down.live and not across.live                   # grayed: nothing to scroll

        for n in range(3, 12):
            listbox.insert("end", f"Save {n + 1}: short")
        window.update()
        assert down.live and not across.live                       # taller than its box

        listbox.insert("end", "Save 13: " + "a very long family name " * 6)
        window.update()
        assert down.live and across.live                           # and wider

        listbox.delete(0, "end")
        listbox.insert("end", "Save 1: short")
        window.update()
        assert shown(down) and shown(across)                       # never taken away
        assert not down.live and not across.live                   # grayed again once it fits
    finally:
        window.destroy()


def test_a_window_page_shows_both_bars_always(tk_root):
    for words, wide in (("a small page", False), ("a much wider line than the page has room for " * 3, True)):
        window = tk.Toplevel(tk_root)
        try:
            page = bars.window_page(window)
            tk.Button(page, text=words).pack()                     # a control that does not wrap
            window.update()
            window.geometry("200x120")
            window.update()
            found = [w for w in page.master.master.winfo_children() if isinstance(w, scroll_both.AlwaysScrollbar)]
            assert sorted(str(bar.cget("orient")) for bar in found) == ["horizontal", "vertical"]
            assert all(shown(bar) for bar in found)                # always on screen
            across = next(bar for bar in found if str(bar.cget("orient")) == "horizontal")
            assert across.live == wide, words                      # grayed until the page is wider
        finally:
            window.destroy()


def test_the_sideways_bar_is_shown_before_anything_is_wider(tk_root):
    window = tk.Toplevel(tk_root)
    try:
        text = tk.Text(window, width=10, height=3, wrap="none")
        text.pack()
        bar = bars.horizontal_bar(text)
        window.update()
        assert bar.shown and shown(bar) and not bar.live
    finally:
        window.destroy()


def test_open_page_window_opens_resizable_and_never_past_the_screen(tk_root):
    window = tk.Toplevel(tk_root)
    try:
        page = bars.window_page(window)
        tk.Frame(page, width=200, height=window.winfo_screenheight() * 2).pack()
        width, height = bars.open_page_window(window, page)
        assert height <= window.winfo_screenheight() - 120 and width >= 200
        assert window.resizable() == (True, True)
    finally:
        window.destroy()


def test_a_window_page_fits_whatever_unit_tk_gives_an_unset_size_in(tk_root, monkeypatch):
    """Tk 9 (Python 3.15) says a canvas nobody sized is "10c" wide, where Tk 8.6 gives pixels: every window's page
    failed on it."""
    real, errors = tk.Canvas.cget, []
    monkeypatch.setattr(tk.Canvas, "cget", lambda self, key: {"width": "10c", "height": "7c"}.get(key)
                        if key in ("width", "height") and not getattr(self, "sized", False) else real(self, key))
    configure = tk.Canvas.configure
    monkeypatch.setattr(tk.Canvas, "configure", lambda self, *a, **k: (
        setattr(self, "sized", True) if "width" in k and "height" in k else None, configure(self, *a, **k))[1])
    monkeypatch.setattr(tk_root, "report_callback_exception", lambda *args: errors.append(args))
    window = tk.Toplevel(tk_root)
    try:
        page = bars.window_page(window)
        tk.Frame(page, width=640, height=333).pack()
        window.update()
        assert not errors
        assert int(real(page.master, "width")) == page.winfo_reqwidth() >= 640
    finally:
        window.destroy()


def test_the_sideways_bar_goes_straight_under_a_gridded_list_and_refuses_a_taken_row(tk_root):
    window = tk.Toplevel(tk_root)
    try:
        text = tk.Text(window, width=10, height=3, wrap="none")
        text.grid(row=0, column=0)
        bar = bars.horizontal_bar(text)
        text.insert("end", "x" * 200)
        window.update()
        assert bar.shown and bar.grid_info()["row"] == 1
        other = tk.Text(window, width=10, height=3)
        other.grid(row=0, column=1)
        tk.Label(window, text="taken").grid(row=1, column=1)
        with pytest.raises(ValueError):
            bars.horizontal_bar(other)
    finally:
        window.destroy()


def test_every_tool_list_in_the_patcher_window_has_scroll_bars():
    source = (ROOT / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    owner = None
    plain = []
    for line in source.splitlines():
        found = re.match(r"\s+def (\w+)\(", line)
        if found:
            owner = found.group(1)
        if "tk.Listbox(" in line:
            plain.append(owner)
    assert plain == []                                  # Last Names and Skin Tones too (2026-12-12)
    for maker in ("show_how_to_use_guide", "_show_restore_window", "_show_rename_dialog", "_show_log_tool_dialog",
                  "_show_copy_dialog", "_show_speed_dialog"):
        body = source.split(f"def {maker}(", 1)[1].split("\n    def ", 1)[0]
        assert "scrolled_listbox(" in body, maker
