"""Scroll bars for the patcher's lists (the owner, 2026-11-11, for every Fun Patcher: "i wanted the sideways scrolling
and vertical scrolling everywhere in the patcher").

Ported from the Virtual Villagers Fun Patcher's src/vv_scrollbars.py (AutoScrollbar, horizontal_bar and
scrolled_listbox, unchanged). scrolled_listbox() makes a list (the family pickers, the backups list) with a vertical
and a horizontal bar, each shown only while the list is taller or wider than its box, so a list whose lines fit looks
exactly as it did before.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk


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
