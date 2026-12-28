"""Scroll bars for the patcher's lists and windows (the owner, 2026-11-11, for every Fun Patcher: "i wanted the
sideways scrolling and vertical scrolling everywhere in the patcher"; 2026-12-12: every window shows a horizontal and
a vertical scroll bar, always, grayed when nothing overflows).

Ported from the Virtual Villagers Fun Patcher's src/vv_scrollbars.py, and built, as that one now is, on the shared
scroll_both.py (copied byte for byte: data/scroll_both_tk_source.json). Every bar here is a scroll_both.AlwaysScrollbar:
always on screen, grayed (disabled) while there is nothing to scroll its way, never taken away. scrolled_listbox()
makes a list (the family pickers, the backups list) with a vertical and a horizontal bar. horizontal_bar() gives a
placed Text, Canvas or Listbox a horizontal bar; fill_or_keep_width() lets a scrolling page fill its canvas, or keep
its own width in a narrower one and scroll sideways to the rest; window_page() gives a whole window both bars and
open_page_window() opens it at its controls' size, resizable; Shift + the mouse wheel scrolls sideways (shifted,
scroll_sideways).

scroll_both's own words (its question boxes' OK and Cancel, its number checks) go through the window-text lookup:
SCROLL_BOTH_WORDS, installed by use_window_text() when the patcher starts.
"""
from __future__ import annotations

import contextlib
import tkinter as tk
from tkinter import ttk

import scroll_both
from scroll_both import SHIFT, AlwaysScrollbar, always_resizable, shifted  # noqa: F401 (SHIFT: used by importers)
from vf1_window_text import T, W

# scroll_both's own words (scroll_both.TEXTS: key -> English), as window lines. Its English is VV's: a line whose
# English there has changed is shown in that English until it is declared here again (scroll_both_text).
SCROLL_BOTH_WORDS = {
    "ok": W("scroll_both.ok", "OK"),
    "cancel": W("scroll_both.cancel", "Cancel"),
    "whole_number": W("scroll_both.whole_number", "Please type a whole number."),
    "smallest": W("scroll_both.smallest", "The smallest allowed is {minvalue}."),
    "largest": W("scroll_both.largest", "The largest allowed is {maxvalue}."),
}


def scroll_both_text(key: str, default: str) -> str:
    """scroll_both's lookup(key, default): its word `key` in the chosen translation, else `default` (its English)."""
    line = SCROLL_BOTH_WORDS.get(key)
    if line is None or str(line) != default:
        return default
    return T(line)


def use_window_text() -> None:
    """Has scroll_both show its own words through the window-text lookup (once, when the patcher starts)."""
    scroll_both.set_text(scroll_both_text)


class AutoScrollbar(AlwaysScrollbar):
    """A scroll bar (horizontal unless told otherwise) put on screen by `show` and kept there: grayed while there is
    nothing to scroll, never taken away (the owner, 2026-12-12). `hide` is kept for the callers' signatures and is
    not used."""

    def __init__(self, master, show, hide, orient: str = "horizontal", **options) -> None:
        super().__init__(master, orient=orient, **options)
        self._show, self._hide = show, hide
        self.shown = False

    def place_now(self) -> None:
        """Puts the bar on screen (once), grayed until there is something to scroll."""
        if self.shown:
            return
        try:
            self._show(self)
        except tk.TclError:
            return                                              # not yet placeable (or the window is closing)
        self.shown = True
        super().set(0.0, 1.0)

    def set(self, first, last) -> None:                          # noqa: A003 (Tk's name)
        if not self.shown:
            self.place_now()
        super().set(first, last)


def horizontal_bar(widget: tk.Widget) -> AutoScrollbar:
    """A horizontal scroll bar for an already placed Text, Canvas, Listbox or Treeview, put
    straight under it in the same container (pack or grid), always shown."""
    manager = widget.winfo_manager()
    if manager == "pack":
        info = widget.pack_info()
        container = info["in"]

        def show(bar) -> None:
            bar.pack(in_=container, side="bottom", fill="x", before=widget)
    elif manager == "grid":
        info = widget.grid_info()
        container = info["in"]
        row = int(info["row"]) + int(info.get("rowspan", 1))
        column, span = int(info["column"]), int(info.get("columnspan", 1))
        if container.grid_slaves(row=row, column=column):
            raise ValueError(f"grid row {row} under {widget} is taken")

        def show(bar) -> None:
            bar.grid(in_=container, row=row, column=column, columnspan=span, sticky="ew")
    else:
        raise ValueError(f"{widget} is not packed or gridded ({manager!r})")

    def hide(bar) -> None:
        bar.pack_forget() if manager == "pack" else bar.grid_remove()

    bar = AutoScrollbar(widget.master, show, hide, command=widget.xview)
    widget.configure(xscrollcommand=bar.set)
    bar.place_now()
    return bar


def scrolled_listbox(parent, **options) -> tuple[ttk.Frame, tk.Listbox]:
    """A Listbox in a frame of its own (placed by the caller), with a vertical and a horizontal
    scroll bar, both always shown (grayed while the list fits its box that way)."""
    holder = ttk.Frame(parent)
    listbox = tk.Listbox(holder, **options)
    listbox.pack(side="left", fill="both", expand=True)

    def show(bar) -> None:
        bar.pack(side="right", fill="y", before=listbox)

    bar = AutoScrollbar(holder, show, lambda bar: bar.pack_forget(), orient="vertical",
                        command=listbox.yview)
    listbox.configure(yscrollcommand=bar.set)
    bar.place_now()
    horizontal_bar(listbox)
    return holder, listbox


def page_width(width: int, wanted: int, least: int | None = None, hard: int = 0) -> int:
    """The width a scrolling page is laid out at in a canvas `width` wide: the canvas's own width,
    unless that is narrower than the page needs. The page needs its requested width (`wanted`), or,
    with `least` (the canvas's width at the window's usual size), no more than that: a label that
    wraps to its box asks for its whole unwrapped width, yet fits the usual size, so it still wraps
    there exactly as before. It never needs less than `hard`, the right edge of its widest control
    that does not wrap (hard_width). A canvas narrower than the page needs keeps the page at that
    width, and its horizontal bar reaches the rest."""
    need = wanted if least is None else min(wanted, least)
    return max(width, need, hard)


# Controls that wrap their words, or narrow to their box as a matter of course (a typing box, a list):
# never what makes a page wider.
SOFT = (tk.Label, ttk.Label, tk.Message, tk.Text, tk.Entry, ttk.Entry, ttk.Combobox, tk.Listbox,
        ttk.Treeview, tk.Canvas, ttk.Separator, ttk.Scrollbar)


def hard_width(inner: tk.Widget) -> int:
    """How wide `inner` must be so that no control in it that does not wrap is cut off where it is
    laid out now: the furthest right edge a squeezed control, or one past the page's edge, reaches
    at its requested width (0 when none is cut off)."""
    left, edge, furthest = inner.winfo_rootx(), inner.winfo_width(), 0
    stack = list(inner.winfo_children())
    while stack:
        widget = stack.pop()
        children = widget.winfo_children()
        if children:
            stack.extend(children)
            continue
        if isinstance(widget, SOFT):
            continue
        master = widget.master
        if not widget.winfo_ismapped():
            # Packed or gridded but not shown while its row is: dropped for lack of room.
            if widget.winfo_manager() in ("pack", "grid") and master.winfo_ismapped():
                furthest = max(furthest, master.winfo_rootx() - left + master.winfo_reqwidth())
            continue
        right = widget.winfo_rootx() - left + widget.winfo_reqwidth()
        if widget.winfo_width() < widget.winfo_reqwidth() - 1 or right > edge:
            # Cut off: its whole row needs its room, not just this control.
            furthest = max(furthest, right, master.winfo_rootx() - left + master.winfo_reqwidth())
    return furthest + 8 if furthest else 0                  # the page's own padding on the right


def fill_or_keep_width(canvas: tk.Canvas, item, inner: tk.Widget, least: int | None = None) -> None:
    """A canvas window item that fills its canvas; in a canvas narrower than the frame needs
    (page_width), the frame keeps that width and the canvas scrolls sideways to it, instead of
    the frame being squeezed and its right side cut off. With `least`, the page is also checked
    once laid out: a control that does not wrap and is cut off widens it (hard_width), so holding
    the page to `least` never leaves a control out of the horizontal bar's reach."""
    state = {"canvas": None, "hard": 0, "check": None}

    def fit(_event=None) -> None:
        try:
            width = canvas.winfo_width()
            if state["canvas"] != width:                # resized: measure afresh
                state["canvas"], state["hard"] = width, 0
            wanted = page_width(width, inner.winfo_reqwidth(), least, state["hard"])
            if str(canvas.itemcget(item, "width")) != str(wanted):
                canvas.itemconfigure(item, width=wanted)
            canvas.configure(scrollregion=canvas.bbox("all"))
            if least is not None and state["check"] is None:
                state["check"] = idle_until_destroyed(canvas, check)
        except tk.TclError:
            pass                                                # the window is closing

    def check() -> None:
        state["check"] = None
        try:
            if not inner.winfo_ismapped():
                return
            inner.update_idletasks()                    # the rows inside laid out at the page's width
            # Never past the page's whole requested width: there every control has its room.
            need = min(hard_width(inner), inner.winfo_reqwidth())
        except tk.TclError:
            return
        if need > state["hard"]:
            state["hard"] = need
            fit()

    inner.bind("<Configure>", fit, add="+")
    canvas.bind("<Configure>", fit, add="+")


# Sent by a row or label that has just reflowed to a new width (and may now be taller or shorter), so the window's
# page (window_page) measures itself again: a frame's requested size changing sends no event of its own.
REFLOWED = "<<Reflowed>>"


def reflowed(widget: tk.Widget) -> None:
    """Tell the window's page that `widget` has reflowed."""
    try:
        widget.event_generate(REFLOWED, when="tail")
    except tk.TclError:
        pass                                                    # the window is closing


def window_page(window: tk.Misc, padding=0, give=None) -> ttk.Frame:
    """The frame a whole window's controls go in, filling the window. While the window is big enough the page is laid
    out in it exactly as a frame gridded in it would be; when the window is smaller than the page needs (a small
    screen, a big Windows text size, a wider font) the page keeps the room it needs and scrolls instead of squeezing
    its controls: up and down with a vertical bar, sideways (only for a control that cannot wrap) with a horizontal
    one, both always shown, grayed while the page fits that way (the owner, 2026-12-12). `give()`, when given, is how
    many pixels of the page's requested height may be given up before it scrolls (a list or text area that is happy
    smaller). open_page_window(window, page) opens the window at the size its controls need, resizable."""
    holder = ttk.Frame(window)
    holder.grid(row=0, column=0, sticky="nsew")
    window.rowconfigure(0, weight=1)
    window.columnconfigure(0, weight=1)
    holder.rowconfigure(0, weight=1)
    holder.columnconfigure(0, weight=1)
    canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0,
                       background=ttk.Style(window).lookup("TFrame", "background"))
    canvas.grid(row=0, column=0, sticky="nsew")
    bar = AutoScrollbar(holder, lambda b: b.grid(row=0, column=1, sticky="ns"), lambda b: b.grid_remove(),
                        orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    bar.place_now()
    horizontal_bar(canvas)
    page = ttk.Frame(canvas, padding=padding)
    item = canvas.create_window((0, 0), window=page, anchor="nw")

    def fit(_event=None) -> None:
        try:
            # The window asks for the page's whole size, as a frame gridded in it would.
            want = (page.winfo_reqwidth(), page.winfo_reqheight())
            # winfo_fpixels: until it is set, Tk 9 (Python 3.15) gives the size as "10c", not in pixels
            if tuple(round(canvas.winfo_fpixels(canvas.cget(side))) for side in ("width", "height")) != want:
                canvas.configure(width=want[0], height=want[1])
            height = canvas.winfo_height()
            need = want[1] - max(0, int(give()) if give else 0)
            tall = max(height, need)
            if str(canvas.itemcget(item, "height")) != str(tall):
                canvas.itemconfigure(item, height=tall)
            canvas.configure(scrollregion=(0, 0, max(canvas.winfo_width(), page.winfo_width()), tall))
        except tk.TclError:
            pass                                                # the window is closing

    def wheel(event) -> None:
        if isinstance(getattr(event, "widget", None), (tk.Text, tk.Listbox, tk.Canvas)):
            return                                              # a list or text area scrolls itself
        if shifted(event):
            scroll_sideways(canvas, event)
        elif bar.live:                                          # only while the page is taller than the window
            canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    fill_or_keep_width(canvas, item, page, least=1)
    canvas.bind("<Configure>", fit, add="+")
    page.bind("<Configure>", fit, add="+")
    window.bind(REFLOWED, lambda _e: idle_until_destroyed(page, fit), add="+")
    window.bind("<MouseWheel>", wheel, add="+")
    return page


def open_page_window(window, page=None, margin: tuple[int, int] = (80, 120)) -> tuple[int, int]:
    """Opens a window whose controls are in its window_page `page` at the size they need, never past the screen less
    `margin` (the taskbar and the title bar): there the page scrolls. The window is resizable both ways, its smallest
    size a third of the opening size (scroll_both.always_resizable). The window's size is returned."""
    window.update_idletasks()
    wanted_w, wanted_h = window.winfo_reqwidth(), window.winfo_reqheight()
    size_w = min(wanted_w, window.winfo_screenwidth() - margin[0])
    size_h = min(wanted_h, window.winfo_screenheight() - margin[1])
    if (size_w, size_h) != (wanted_w, wanted_h):
        window.geometry(f"{size_w}x{size_h}")
    always_resizable(window)
    return size_w, size_h


def wrap_to_width(label: tk.Widget, least: int = 120, start: int = 300, within: tk.Widget | None = None,
                  less: int = 0):
    """A label (or a ttk check box or radio button) whose lines wrap to the width it is given, in any font, never
    past its box's edge. Pack it with fill="x" or grid it sticky="ew". Until it is laid out it asks for `start`
    pixels (unless it already wraps at a width of its own), so its whole unwrapped line never widens its window.
    With `within`, it wraps to that box's width less `less` pixels instead (for a label kept at its own size beside
    something else, such as a "?" right after it)."""
    try:
        label.cget("wraplength")

        def wrap(width: int) -> None:
            if str(label.cget("wraplength")) != str(width):
                label.configure(wraplength=width)
                reflowed(label)
    except tk.TclError:
        # ttk check boxes and radio buttons wrap through their style: each gets a style of its own.
        style = f"Wrap{id(label)}.{label.winfo_class()}"
        label.configure(style=style)

        def wrap(width: int) -> None:
            # Less the box or circle in front of the words.
            if str(ttk.Style(label).lookup(style, "wraplength")) != str(max(60, width - 24)):
                ttk.Style(label).configure(style, wraplength=max(60, width - 24))
                reflowed(label)
    try:
        if not str(label.cget("wraplength")).strip() or str(label.cget("wraplength")) in ("0", "-1"):
            wrap(start)
    except tk.TclError:
        wrap(start)
    (within or label).bind("<Configure>", lambda event: wrap(max(least, event.width - 4 - less)), add="+")
    return label


def idle_until_destroyed(widget: tk.Misc, func, ms: int | None = None) -> str | None:
    """``widget.after_idle(func)`` (``widget.after(ms, func)`` with `ms`), cancelled if `widget` is destroyed first.

    A call left queued on a destroyed widget runs a command Tk has already deleted: a Tcl background error ("invalid
    command name ...") for each, as the patcher's window left when it was closed right after its patch list was built
    (tests/test_idle_callbacks_on_close.py). Each widget keeps its queued calls and cancels them on its own <Destroy>,
    as _window_buttons does for a window's (#243). Returns the call's id, or None when the widget is already gone."""
    jobs = widget.__dict__.get("_vf1_idle_jobs")
    if jobs is None:
        jobs = widget._vf1_idle_jobs = set()

        def destroyed(event) -> None:
            if event.widget is not widget:
                return                                          # one of its widgets, not this one
            while jobs:
                with contextlib.suppress(tk.TclError):
                    widget.after_cancel(jobs.pop())
        with contextlib.suppress(tk.TclError):
            widget.bind("<Destroy>", destroyed, add="+")
    job: list[str] = []

    def run() -> None:
        if job:
            jobs.discard(job[0])
        func()
    try:
        job.append(widget.after_idle(run) if ms is None else widget.after(ms, run))
    except tk.TclError:
        return None                                             # the window is closing
    jobs.add(job[0])
    return job[0]


class FlowRow(ttk.Frame):
    """A row of controls that wraps onto as many lines as it needs when it is narrower than they are, as words in a
    paragraph do. It asks for the width of all of them on one line; given less, it reflows. Put it in its box with
    fill="x" (pack) or sticky="ew" (grid) so it is given the box's width. Make each control a child of the row and
    add it with add()."""

    def __init__(self, master, gap: int = 6, line_gap: int = 6, **options) -> None:
        super().__init__(master, **options)
        self._items: list[tuple[tk.Widget, int]] = []
        self._gap, self._line_gap = gap, line_gap
        self._laid = None
        self._pending: str | None = None
        self.bind("<Configure>", lambda event: self._layout(event.width), add="+")

    def add(self, widget: tk.Widget, gap: int | None = None) -> tk.Widget:
        self._items.append((widget, self._gap if gap is None else gap))
        self._laid = None
        if self._pending is None:                               # one layout for any number of controls added at once
            self._pending = idle_until_destroyed(self, self._idle_layout)
        return widget

    def _idle_layout(self) -> None:
        self._pending = None
        try:
            width = self.winfo_width()
        except tk.TclError:
            return                                              # the window is closing
        self._layout(width)

    def _layout(self, width: int) -> None:
        try:
            one_line = sum(w.winfo_reqwidth() + (g if i else 0) for i, (w, g) in enumerate(self._items))
            room = width if width > 1 else one_line
            if self._laid == (room, one_line):
                return
            self._laid = (room, one_line)
            x = y = line = 0
            for widget, gap in self._items:
                w, h = widget.winfo_reqwidth(), widget.winfo_reqheight()
                if x and x + gap + w > room:
                    x, y, line = 0, y + line + self._line_gap, 0
                elif x:
                    x += gap
                widget.place(x=x, y=y)
                x, line = x + w, max(line, h)
            self.configure(width=one_line, height=y + line)
            reflowed(self)
        except tk.TclError:
            pass                                                # the window is closing


def scroll_sideways(widget, event) -> None:
    """Shift + wheel over a canvas (or the window's page) moves it sideways."""
    widget.xview_scroll(-1 if event.delta > 0 else 1, "units")
