"""The Backups window (Details..., the owner, 2026-12-03): every backup of a save folder, newest first, and for the
backup chosen what each family save in it holds (patcher/vf1_backup_details.py).  Ported from the Virtual Villagers
Fun Patcher's Backups window (src/vv_backup_details_window.py).  Opened from the Tools tab's Backups... link (as the
Virtual Villagers patcher's Backups... button), from Restore Saves (Details..., for the backup chosen there) and from
Back Up Saves' results (Details..., for the backup just made).

It only reads: no save, backup, log or setting is written, so it may be open while the game runs.  The window is
resizable; the picker and buttons keep their height and the list and the details scroll on their own, so nothing is
ever cut off and the patcher's page is not made any taller.
"""
from __future__ import annotations

import contextlib
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox, ttk

import scroll_both
import vf1_backup_details as details
import vf1_save_backup
from vf1_scrollbars import window_page
from vf1_window_text import T, W

TITLE = W("backups.title", "Backups")
WIDTH, HEIGHT = 900, 640
MIN_WIDTH, MIN_HEIGHT = 600, 460
INTRO = W("backups.intro", "Every backup of the save folder, newest first (Back Up Saves' and the ones each tool makes first, such as "
         "\"(before restore)\" and \"(before rename)\"). Choose one to see, for each family save in it, the family's "
         "name, its family members, generation, money, food, game speed, the patcher logs kept with it, when it "
         "was last played and last saved, and the real hours played. A value that cannot be read says \"unknown\". "
         "This window only reads: nothing is changed.")


def show_backup_details(parent, folders: list[Path], save_folder: Path | None = None,
                        backup: Path | None = None) -> tk.Toplevel | None:
    """The window over ``folders`` (the save folders found), at ``save_folder`` (else the first) and ``backup`` (a
    backup folder in it; else the newest).  Read-only."""
    folders = [Path(f) for f in folders]
    if save_folder is not None and all(f != Path(save_folder) for f in folders):
        folders.insert(0, Path(save_folder))

    window = tk.Toplevel(parent)
    window.title(T(TITLE))
    window.transient(parent)
    width = min(WIDTH, max(MIN_WIDTH, window.winfo_screenwidth() - 80))
    height = min(HEIGHT, max(MIN_HEIGHT, window.winfo_screenheight() - 120))
    window.geometry(f"{width}x{height}")
    window.minsize(MIN_WIDTH, MIN_HEIGHT)
    window.resizable(True, True)
    text_font = tkfont.nametofont("TkTextFont")
    bold = tkfont.Font(window, font=text_font)
    bold.configure(weight="bold")
    heading = tkfont.Font(window, font=text_font)
    heading.configure(weight="bold", size=text_font.cget("size") + 2 if text_font.cget("size") > 0
                      else text_font.cget("size") - 2)

    # The window's page, both scroll bars always shown (the owner, 2026-12-12); the list and the details have theirs.
    outer = window_page(window, padding=12)
    top = ttk.Frame(outer)
    intro = ttk.Label(top, text=T(INTRO), wraplength=width - 60, justify="left")
    intro.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
    top.bind("<Configure>", lambda event: intro.configure(wraplength=max(200, event.width - 8)))
    folder_var = tk.StringVar(master=window)
    ttk.Label(top, text=T("backups.save_folder", "Save folder:")).grid(row=1, column=0, sticky="w", padx=(0, 8))
    folder_box = ttk.Combobox(top, textvariable=folder_var, state="readonly", width=48)
    folder_box.grid(row=1, column=1, sticky="we", pady=2)
    top.columnconfigure(1, weight=1)

    buttons = ttk.Frame(outer)
    # The list and the details share the height in a paned window, each with a minimum of its own; the sash moves
    # the split (as the Virtual Villagers patcher's window does).
    line = max(12, text_font.metrics("linespace"))
    paned = tk.PanedWindow(outer, orient="vertical", sashwidth=6, sashrelief="flat", borderwidth=0,
                           background=ttk.Style(window).lookup("TFrame", "background") or None)
    list_pane = ttk.Frame(paned)
    ttk.Label(list_pane, text=T("backups.list_heading", "Backups (newest first):"), font=bold).pack(anchor="w", pady=(8, 2))
    list_row = ttk.Frame(list_pane)
    list_row.pack(fill="both", expand=True)
    list_bars = ttk.Frame(list_row)
    listbox = tk.Listbox(list_row, height=5, exportselection=False)
    list_bar = scroll_both.AlwaysScrollbar(list_row, orient="vertical", command=listbox.yview)
    # a long line scrolls sideways
    list_side = scroll_both.AlwaysScrollbar(list_bars, orient="horizontal", command=listbox.xview)
    listbox.configure(yscrollcommand=list_bar.set, xscrollcommand=list_side.set)
    list_bars.pack(side="bottom", fill="x")
    list_side.pack(fill="x")
    list_bar.pack(side="right", fill="y")
    listbox.pack(side="left", fill="both", expand=True)
    body = ttk.Frame(paned)
    text = tk.Text(body, wrap="word", height=8, relief="flat", padx=8, pady=6, font=text_font)
    scroll_both.bars(text, body)                    # both bars, always shown
    text.tag_configure("heading", font=heading)
    text.tag_configure("slot", font=bold)
    paned.add(list_pane, minsize=bold.metrics("linespace") + 10 + 4 * line, stretch="always")
    paned.add(body, minsize=7 * line, stretch="always")
    # Packed in this order, the buttons and then the list and details get their room first; the intro and the
    # picker above them take what is left.
    buttons.pack(side="bottom", fill="x", pady=(8, 0))
    paned.pack(side="bottom", fill="both", expand=True)
    top.pack(side="top", fill="x")

    state: dict = {"folders": folders, "backups": [], "read": {}, "want": Path(backup) if backup else None,
                   "folder": Path(save_folder) if save_folder else None}
    window.backups_state = state            # for the tests
    window.backups_list = listbox
    window.backups_text = text
    window.backups_folder = folder_box

    def show(lines: list) -> None:
        """Each line: a plain line, or (its look, the line) as details.backup_rows gives them (the look, not the
        words, picks the tag, so a translation cannot change it)."""
        text.configure(state="normal")
        text.delete("1.0", "end")
        for one in lines:
            look, words = one if isinstance(one, tuple) else (details.PLAIN, one)
            text.insert("end", words + "\n", look or ())
        text.configure(state="disabled")

    def load_folders() -> None:
        wanted = state.pop("folder", None)
        folder_box.configure(values=[str(f) for f in state["folders"]])
        if state["folders"]:
            index = next((n for n, f in enumerate(state["folders"]) if f == wanted), 0)
            folder_box.current(index)
        else:
            folder_var.set("")
        load_backups()

    def load_backups(_event=None) -> None:
        listbox.delete(0, "end")
        state["backups"] = []
        index = folder_box.current()
        if index < 0 or not state["folders"]:
            show([T("backups.no_folder", "No save folder of this game was found in Documents\\LDW.")])
            return
        try:
            found = vf1_save_backup.list_backups(state["folders"][index])
        except OSError as exc:
            show([T("backups.not_listed", "The backups could not be listed ({error}).",
                    error=exc.strerror or exc)])
            return
        state["backups"] = found
        for info in found:
            try:
                listbox.insert("end", details.summary(info))
            except OSError:
                listbox.insert("end", details.backup_label(info))
        if not found:
            show([T("backups.none_yet", "This save folder has no backups yet. Use Back Up Saves to make one.")])
            return
        wanted = state.pop("want", None)
        chosen = next((n for n, info in enumerate(found) if wanted is not None and Path(info.path) == wanted), 0)
        listbox.selection_clear(0, "end")
        listbox.selection_set(chosen)
        listbox.see(chosen)
        selected()

    def selected(_event=None) -> None:
        chosen = listbox.curselection()
        if not chosen or chosen[0] >= len(state["backups"]):
            return
        info = state["backups"][chosen[0]]
        key = str(info.path)
        if key not in state["read"]:
            window.configure(cursor="watch")
            window.update_idletasks()
            try:
                state["read"][key] = details.backup_rows(details.read_backup(info))
            except Exception as exc:  # noqa: BLE001 -- say what could not be read; never close the window
                state["read"][key] = details.backup_head_rows(info) + [
                    "", T("backups.backup_not_read", "This backup could not be read ({error}).", error=exc)]
            finally:
                window.configure(cursor="")
        show(state["read"][key])

    def refresh() -> None:
        chosen = listbox.curselection()
        if chosen and chosen[0] < len(state["backups"]):
            state["want"] = Path(state["backups"][chosen[0]].path)
        state["read"].clear()
        index = folder_box.current()
        if index >= 0 and state["folders"]:
            state["folder"] = state["folders"][index]
        load_folders()

    # The window that opened this one held the patcher (the Windows way); it holds it again when this one closes.
    held_by = window.grab_current()

    def close() -> None:
        window.destroy()
        if held_by is not None:
            with contextlib.suppress(tk.TclError):
                if held_by.winfo_exists():
                    held_by.grab_set()

    folder_box.bind("<<ComboboxSelected>>", load_backups)
    listbox.bind("<<ListboxSelect>>", selected)
    ttk.Button(buttons, text=T("backups.refresh", "Refresh"), command=refresh).pack(side="left")
    ttk.Button(buttons, text=T("backups.close", "Close"), command=close).pack(side="right")
    window.backups_refresh = refresh
    window.backups_select = selected
    window.backups_close = close
    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Escape>", lambda _event: close())
    try:
        load_folders()
    except Exception as exc:  # noqa: BLE001 -- never leave a half-built window behind
        window.destroy()
        messagebox.showerror(T(TITLE), T("backups.not_read", "The backups could not be read ({error}).", error=exc),
                             parent=parent)
        return None
    window.update_idletasks()
    # The smallest size shows everything at the fonts in use (large system fonts make it larger), up to the screen.
    window.minsize(MIN_WIDTH, max(MIN_HEIGHT, min(outer.winfo_reqheight(), window.winfo_screenheight() - 80)))
    with contextlib.suppress(tk.TclError):
        window.grab_set()                   # the patcher's Windows-way hold (vf1_patcher_gui._hold)
    listbox.focus_set()
    return window
