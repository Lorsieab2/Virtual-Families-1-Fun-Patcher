"""Scroll bars on every list (patcher/vf1_scrollbars.py, the Virtual Villagers Fun Patcher's src/vv_scrollbars.py; the
owner, 2026-11-11: "i wanted the sideways scrolling and vertical scrolling everywhere in the patcher").

A list gets a vertical and a sideways bar, each on screen only while the list is taller or wider than its box. Every
list in the patcher window's tools is made that way, except the windows another chat owns (Last Names, Skin Tones).
"""
import re
import tkinter as tk
from pathlib import Path

import pytest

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
    return bool(widget.winfo_manager())


def scroll_bars(holder):
    return [w for w in holder.winfo_children() if isinstance(w, bars.AutoScrollbar)]


def test_a_list_that_fits_shows_no_bar_and_one_that_does_not_shows_each_one(tk_root):
    window = tk.Toplevel(tk_root)
    try:
        holder, listbox = bars.scrolled_listbox(window, height=5, width=20, exportselection=False)
        holder.pack()
        assert len(scroll_bars(holder)) == 2
        down = next(bar for bar in scroll_bars(holder) if str(bar.cget("orient")) == "vertical")
        across = next(bar for bar in scroll_bars(holder) if str(bar.cget("orient")) == "horizontal")
        for n in range(3):
            listbox.insert("end", f"Save {n + 1}: short")
        window.update()
        assert not shown(down) and not shown(across)

        for n in range(3, 12):
            listbox.insert("end", f"Save {n + 1}: short")
        window.update()
        assert shown(down) and not shown(across)                  # taller than its box

        listbox.insert("end", "Save 13: " + "a very long family name " * 6)
        window.update()
        assert shown(down) and shown(across)                       # and wider

        listbox.delete(0, "end")
        listbox.insert("end", "Save 1: short")
        window.update()
        assert not shown(down) and not shown(across)               # gone again once it fits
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


# The list makers in the patcher window that belong to another chat's windows (Last Names, Skin Tones): left as
# they are.
NOT_OURS = ("_show_last_names_dialog", "_show_skin_tones_dialog")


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
    assert sorted(plain) == sorted(NOT_OURS)
    for maker in ("show_how_to_use_guide", "_show_restore_window", "_show_rename_dialog", "_show_log_tool_dialog",
                  "_show_copy_dialog", "_show_speed_dialog"):
        body = source.split(f"def {maker}(", 1)[1].split("\n    def ", 1)[0]
        assert "scrolled_listbox(" in body, maker
