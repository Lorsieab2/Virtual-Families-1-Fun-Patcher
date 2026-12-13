"""The main window's Upscaling tab scrolls with the wheel the way every other window does (scroll_both.route_wheel): the
wheel up and down, Shift + wheel sideways, and the wheel's tilt sideways. Its page is its own
(vf1_tree_editor_tools.scrollable_panel: a notebook page, not a window), with both bars always shown. Only when the tab's
page has nothing to scroll that way does the wheel go on to the main window's page.

Tk 8.6 on Windows gives the wheel's tilt (WM_MOUSEHWHEEL) as a <MouseWheel> event with Shift held and the delta
turned round (tilt right: a negative delta, as the wheel turned down), so a tilt is sent here as Tk sends it.
"""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

import pytest

import scroll_both
import test_no_overlapping_widgets as layout
import vf1_scrollbars
import vf1_tree_editor_tools as tools
from test_no_overlapping_widgets import documents, tk_root  # noqa: F401 (the overlap test's fixtures)
from test_scroll_bars_both import off_screen  # noqa: F401 (every window off the screen, unseen)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")

SHIFT = 0x0001
NOTCH = 120


def wheel(widget, notches: int) -> None:
    """The wheel turned `notches` (down: positive) over `widget`."""
    widget.event_generate("<MouseWheel>", delta=-NOTCH * notches, state=0)
    widget.update()


def shift_wheel(widget, notches: int) -> None:
    """Shift + the wheel turned `notches` (down: positive) over `widget`."""
    widget.event_generate("<MouseWheel>", delta=-NOTCH * notches, state=SHIFT)
    widget.update()


def tilt(widget, notches: int) -> None:
    """The wheel tilted `notches` (right: positive) over `widget`, as Tk on Windows gives it: Shift held, the delta of
    WM_MOUSEHWHEEL turned round."""
    widget.event_generate("<MouseWheel>", delta=-NOTCH * notches, state=SHIFT)
    widget.update()


def _panel_canvas(frame) -> tk.Canvas:
    return frame.master


def _settle(widget) -> None:
    for _ in range(3):
        widget.update_idletasks()
        widget.update()


@pytest.fixture
def page(tk_root, off_screen):  # noqa: F811
    """A window as the main window is made: its own page (window_page), a notebook, and on one tab the Upscaling
    tab's page with more in it than the window has room for both ways."""
    window = tk.Toplevel(tk_root)
    outer = vf1_scrollbars.window_page(window, padding=4)
    notebook = ttk.Notebook(outer)
    notebook.pack(fill="both", expand=True)
    tab = ttk.Frame(notebook)
    notebook.add(tab, text="Upscaling")
    frame = tools.scrollable_panel(tab, padding=8)
    label = ttk.Label(frame, text="The Upscaling tab's words")
    label.pack(anchor="w")
    ttk.Frame(frame, width=1600, height=1400).pack()
    text_box, text = scroll_both.scrolled(frame, tk.Text, width=20, height=3)
    text_box.pack(anchor="w")
    text.insert("end", "\n".join(f"line {n}" for n in range(40)))
    window.geometry("420x320")
    _settle(window)
    yield window, outer, frame, label, text
    window.destroy()


def test_the_wheel_scrolls_the_page_up_and_down(page):
    window, outer, frame, label, _text = page
    canvas = _panel_canvas(frame)
    main = outer.master
    main_view = main.yview()
    assert canvas.yview()[0] == 0.0
    wheel(label, 3)
    assert canvas.yview()[0] > 0.0
    assert main.yview() == main_view                    # the patcher's page behind it does not scroll too
    wheel(label, -3)
    assert canvas.yview()[0] == 0.0
    wheel(frame, 2)                                     # between the controls too
    assert canvas.yview()[0] > 0.0


def test_shift_and_the_wheel_scroll_it_sideways(page):
    _window, _outer, frame, label, _text = page
    canvas = _panel_canvas(frame)
    top = canvas.yview()
    shift_wheel(label, 3)
    assert canvas.xview()[0] > 0.0 and canvas.yview() == top
    shift_wheel(label, -3)
    assert canvas.xview()[0] == 0.0


def test_the_wheels_tilt_scrolls_it_sideways(page):
    _window, _outer, frame, label, _text = page
    canvas = _panel_canvas(frame)
    tilt(label, 2)                                      # right
    assert canvas.xview()[0] > 0.0
    tilt(label, -2)                                     # and back left
    assert canvas.xview()[0] == 0.0


def test_a_text_box_on_the_page_scrolls_itself_not_the_page(page):
    _window, _outer, frame, _label, text = page
    canvas = _panel_canvas(frame)
    assert text.yview()[0] == 0.0
    wheel(text, 3)
    assert text.yview()[0] > 0.0 and canvas.yview()[0] == 0.0


def test_a_page_with_nothing_to_scroll_that_way_leaves_the_wheel_to_the_window(tk_root, off_screen):  # noqa: F811
    window = tk.Toplevel(tk_root)
    try:
        outer = vf1_scrollbars.window_page(window, padding=4)
        notebook = ttk.Notebook(outer)
        notebook.pack(fill="both", expand=True)
        tab = ttk.Frame(notebook)
        notebook.add(tab, text="Upscaling")
        frame = tools.scrollable_panel(tab, padding=8)
        label = ttk.Label(frame, text="Short")
        label.pack(anchor="w")
        ttk.Frame(frame, width=300, height=500).pack()
        window.geometry("420x200")
        _settle(window)
        canvas, main = _panel_canvas(frame), outer.master
        assert canvas.yview() == (0.0, 1.0) and main.yview()[1] < 1.0   # the tab's page fits; the window's does not
        wheel(label, 3)
        assert main.yview()[0] > 0.0 and canvas.yview() == (0.0, 1.0)
    finally:
        window.destroy()


def test_the_main_windows_upscaling_tab_is_such_a_page(tk_root, tmp_path, documents, monkeypatch, off_screen):  # noqa: F811
    """The real main window: shrunk below its page's size, the wheel, Shift + wheel and the tilt over the Upscaling
    tab scroll its page."""
    app, top = layout.make_app(tk_root, tmp_path, documents, monkeypatch)
    try:
        app.sections.select(1)
        top.minsize(1, 1)
        top.geometry("420x320")
        _settle(top)
        tab = app.sections.nametowidget(app.sections.tabs()[1])
        canvas = next(w for w in tab.winfo_children() if isinstance(w, tk.Canvas))
        frame = canvas.nametowidget(canvas.itemcget(canvas.find_all()[0], "window"))
        over = next(w for w in frame.winfo_children() if w.winfo_ismapped())
        assert any(t.startswith("ScrollablePanel") for t in over.bindtags())
        main = app.sections.master.master                     # the main window's own page (window_page)
        if canvas.yview() == (0.0, 1.0):                      # the tab's page fits up and down: the window's scrolls
            wheel(over, 3)
            assert main.yview()[0] > 0.0 and canvas.yview() == (0.0, 1.0)
        else:
            view = main.yview()
            wheel(over, 3)
            assert canvas.yview()[0] > 0.0 and main.yview() == view
        shift_wheel(over, 3)
        assert canvas.xview()[0] > 0.0
        tilt(over, -3)
        assert canvas.xview()[0] == 0.0
    finally:
        layout._close(tk_root, [top])
