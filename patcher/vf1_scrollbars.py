"""Scroll bars for the patcher's lists and windows (the owner, 2026-11-11, for every Fun Patcher: "i wanted the
sideways scrolling and vertical scrolling everywhere in the patcher").

Ported from the Virtual Villagers Fun Patcher's src/vv_scrollbars.py, unchanged. scrolled_listbox() makes a list (the
family pickers, the backups list) with a vertical and a horizontal bar, each shown only while the list is taller or
wider than its box, so a list whose lines fit looks exactly as it did before. horizontal_bar() gives a placed Text,
Canvas or Listbox a horizontal bar that shows only while needed; fill_or_keep_width() lets a scrolling page fill its
canvas, or keep its own width in a narrower one and scroll sideways to the rest; Shift + the mouse wheel scrolls
sideways (shifted, scroll_sideways).
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

SHIFT = 0x0001                                  # the Shift bit of a Tk event's state


def shifted(event) -> bool:
    """True when Shift is held: the wheel then scrolls sideways."""
    try:
        return bool(int(event.state) & SHIFT)
    except (AttributeError, TypeError, ValueError):
        return False


class AutoScrollbar(ttk.Scrollbar):
    """A scroll bar (horizontal unless told otherwise) that is on screen only while there is
    something to scroll."""

    def __init__(self, master, show, hide, orient: str = "horizontal", **options) -> None:
        super().__init__(master, orient=orient, **options)
        self._show, self._hide = show, hide
        self.shown = False

    def set(self, first, last) -> None:                          # noqa: A003 (Tk's name)
        needed = float(first) > 0.0 or float(last) < 1.0
        if needed != self.shown:
            self.shown = needed
            try:
                (self._show if needed else self._hide)(self)
            except tk.TclError:
                pass                                            # the window is closing
        super().set(first, last)


def horizontal_bar(widget: tk.Widget) -> AutoScrollbar:
    """A horizontal scroll bar for an already placed Text, Canvas, Listbox or Treeview, put
    straight under it in the same container (pack or grid). It shows only while needed."""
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
    return bar


def scrolled_listbox(parent, **options) -> tuple[ttk.Frame, tk.Listbox]:
    """A Listbox in a frame of its own (placed by the caller), with a vertical and a horizontal
    scroll bar, each shown only while the list is taller or wider than its box."""
    holder = ttk.Frame(parent)
    listbox = tk.Listbox(holder, **options)
    listbox.pack(side="left", fill="both", expand=True)

    def show(bar) -> None:
        bar.pack(side="right", fill="y", before=listbox)

    bar = AutoScrollbar(holder, show, lambda bar: bar.pack_forget(), orient="vertical",
                        command=listbox.yview)
    listbox.configure(yscrollcommand=bar.set)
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
                state["check"] = canvas.after_idle(check)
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


def scroll_sideways(widget, event) -> None:
    """Shift + wheel over a canvas (or the window's page) moves it sideways."""
    widget.xview_scroll(-1 if event.delta > 0 else 1, "units")
