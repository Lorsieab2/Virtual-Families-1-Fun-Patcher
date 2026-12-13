"""Both scroll bars on every window (the owner, 2026-12-12): every window and tool window the patcher makes (the main
window's tabs too) shows a vertical and a horizontal scroll bar, always (grayed, never hidden, when nothing overflows),
its content scrolls both ways, and it can be resized. Every list, text box, table and scrolling canvas in it has both
bars too. Only the plain Windows message boxes (Yes / No / OK) and the hover tips are left as they are.

Each window is opened the way the patcher opens it (tests/test_no_overlapping_widgets.py's windows, at 100%, plus the
windows those do not reach) and checked:
* it is resizable both ways;
* it shows a vertical and a horizontal scroll_both.AlwaysScrollbar;
* every scroll bar in it is an AlwaysScrollbar, placed (never taken off the window);
* every Text (but a read-only one used as a label), Listbox and Treeview in it, and every Canvas that scrolls, moves
  a vertical and a horizontal AlwaysScrollbar (its scroll commands are followed to the bars they set).
The saves are the overlap test's fake Documents folder (tmp_path).
"""
from __future__ import annotations

import sys
import tkinter as tk
from contextlib import suppress
from types import SimpleNamespace
from tkinter import ttk
from unittest import mock

import pytest

import scroll_both
import test_no_overlapping_widgets as layout
from test_no_overlapping_widgets import documents, tk_root  # noqa: F401 (the overlap test's fixtures)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")

SCROLLING = (tk.Text, tk.Listbox, ttk.Treeview)        # always scroll; a Canvas only when it has a scroll command


def _walk(widget):
    """Every widget in the window, without the windows it opened."""
    for child in widget.winfo_children():
        if isinstance(child, (tk.Toplevel, tk.Menu)):
            continue
        yield child
        yield from _walk(child)


def _orient(bar) -> str:
    return str(bar.cget("orient"))


def _reached(widget, option: str, bars: list) -> list:
    """The AlwaysScrollbars `widget`'s scroll command (`option`) sets: it is called with a view no bar has, and the
    bars showing that view are the ones it reached. The widget's own view is given back to them after."""
    command = str(widget.cget(option))
    if not command:
        return []
    probe = ("0.123", "0.456")
    widget.tk.call(command, *probe)
    hit = [bar for bar in bars if tuple(f"{float(v):.3f}" for v in bar.get()) == probe]
    view = widget.yview() if option == "yscrollcommand" else widget.xview()
    widget.tk.call(command, *view)
    return hit


def _text_label(text) -> bool:
    """A Text that is a label: read-only, no frame and no scroll command (sized to its words, it never scrolls)."""
    return (str(text.cget("state")) == "disabled" and int(text.cget("borderwidth")) == 0
            and int(text.cget("highlightthickness")) == 0
            and not str(text.cget("yscrollcommand")) and not str(text.cget("xscrollcommand")))


def scroll_problems(window) -> list[str]:
    """What breaks the rule in one window (a Tk or a Toplevel), as readable lines."""
    window.update_idletasks()
    window.update()
    problems: list[str] = []
    name = window.title() or str(window)
    if tuple(bool(v) for v in window.resizable()) != (True, True):
        problems.append(f"{name}: not resizable both ways ({window.resizable()})")
    widgets = list(_walk(window))
    bars = [w for w in widgets if isinstance(w, (ttk.Scrollbar, tk.Scrollbar))]
    always = [w for w in bars if isinstance(w, scroll_both.AlwaysScrollbar)]
    for bar in bars:
        if not isinstance(bar, scroll_both.AlwaysScrollbar):
            problems.append(f"{name}: {bar} is a {type(bar).__name__}, not an AlwaysScrollbar")
        elif not bar.winfo_manager():
            problems.append(f"{name}: {bar} ({_orient(bar)}) is not on the window")
    for orient in ("vertical", "horizontal"):
        if not any(_orient(bar) == orient and bar.winfo_ismapped() for bar in always):
            problems.append(f"{name}: no {orient} scroll bar is shown")
    for widget in widgets:
        if isinstance(widget, tk.Canvas):
            if not (str(widget.cget("yscrollcommand")) or str(widget.cget("xscrollcommand"))):
                continue                    # a picture, not a scrolling area
        elif not isinstance(widget, SCROLLING):
            continue
        elif isinstance(widget, tk.Text) and _text_label(widget):
            continue                        # a label written with a Text (the patch rows' descriptions)
        for option, orient in (("yscrollcommand", "vertical"), ("xscrollcommand", "horizontal")):
            if not any(_orient(bar) == orient for bar in _reached(widget, option, always)):
                problems.append(f"{name}: {widget.winfo_class()} {widget} has no {orient} AlwaysScrollbar")
    return problems


# ===================================================================== the windows the overlap test does not open
def _parent(app):
    """A window for a dialog to belong to (it is not one of the windows checked)."""
    parent = tk.Toplevel(app.root)
    parent.not_checked = True
    return parent


def _no_wait():
    """A dialog that waits for its answer (wait_window) is checked while open: the wait returns at once."""
    return mock.patch.object(tk.Misc, "wait_window", lambda self, window=None: None)


def _wait_window(app):
    import vf1_patcher_gui as gui
    return gui.WaitWindow(app.root, "Please wait", "Please wait...", modal=False)


def _how_to_use(app):
    return app._show_how_to_use("dry_run")


def _confirm_copy(app):
    return app._copy_prompt(_parent(app), "Copy the family in Save 1 over Save 2?")


def _confirm_preview(app):
    lines = [f"Save {n}: a family with a fairly long name moves to another slot number {n}" for n in range(40)]
    return app._preview_prompt(_parent(app), "Move Player Slot", "These changes will be made:", lines,
                               "Move them?")


def _log_report(app):
    info = SimpleNamespace(name=None, slot=1)
    result = SimpleNamespace(summary="2 WRONG, 1 NOTE",
                             tagged=[("== a file", "file"), ("OK    one line", ""), ("WRONG another line", "WRONG")] * 40)
    return app._show_log_report(_parent(app), layout._folders(app)[0], info, result)


def _repair_list(app):
    return app._repair_list_dialog(_parent(app), "Renamed records", [f"A record number {n}" for n in range(80)])


def _apply_complete(app):
    app._show_apply_success({"game_dir": "C:/Games/Virtual Families", "output_dir": "C:/Games/Modded",
                             "modded_save_dir": "C:/Saves", "log_path": "C:/Games/Modded/patch log.txt"})


def _close_check(app):
    import vf1_close_check
    window, *_rest = vf1_close_check.build_prompt(app.root, "The logs of the family have problems.\n" * 12)
    return window


def _event_library(app):
    import vf1_custom_event_library as lib
    folder = app.tmp / "Custom Events"
    folder.mkdir(exist_ok=True)
    return lib.open_library(app.root, folder)


def _event_library_help(app):
    _event_library(app).library.show_help()


def _picture_studio_help(app):
    return app.picture_maker().show_help()


def _translations_guide(app):
    return app.translations().show_guide()


def _download(app):
    import vf1_translations_window as tw
    import vf1_translations_github as ghub

    def offline(*_args, **_kwargs):
        raise ghub.GitHubError("Could not reach GitHub.")
    return tw.DownloadDialog(app.root, app.tmp, http=offline, background=False)


def _credit(app):
    import vf1_translations_window as tw
    with mock.patch.object(tw.CreditDialog, "test_answer", lambda dialog: None):
        return tw.CreditDialog(app.root)


def _choose_font(app):
    import vf1_tree_editor_tools as tools
    with _no_wait():
        tools.choose_font(app.root, ["Arial", "Segoe UI", "Times New Roman"] * 10, "Arial")


def _ask_string(app):
    with _no_wait():
        scroll_both.ask_string("Rename mark", "The mark's new name:", initialvalue="Favorite", parent=app.root)


def _tree_editor(app):
    import test_family_tree as tree_tests
    import vf1_family_tree as ft
    import vf1_family_tree_window as w
    import vf1_genealogy as gen
    folder = app.tmp / "tree"
    folder.mkdir(exist_ok=True)
    (folder / "Virtual Families1.ldw").write_bytes(tree_tests.two_generations())
    images = tree_tests.fake_images(folder / "game" / "Images")
    village = gen.load_village(folder, gen.GAME, 1)
    return w.TreeEditor(tree_tests.FakeApp(app.root), folder, gen.GAME, 1, gen.GAME_TITLE, images, village,
                        ft.Edits())


def _tree_controls(app):
    _tree_editor(app)._help()


def _save_folder(app):
    import vf1_save_folder_window
    return vf1_save_folder_window.open_save_folder(app.root)


EXTRA = {
    "Please wait": _wait_window,
    "How to use (one control)": _how_to_use,
    "Copy prompt": _confirm_copy,
    "Move preview prompt": _confirm_preview,
    "Check Saves and Logs report": _log_report,
    "Repair Saves and Logs list": _repair_list,
    "Enable/Disable complete": _apply_complete,
    "Check logs prompt": _close_check,
    "Custom Event Library": _event_library,
    "Custom Event Library Help": _event_library_help,
    "Picture Studio help": _picture_studio_help,
    "Translations guide": _translations_guide,
    "Download from GitHub": _download,
    "Credit name": _credit,
    "Choose a font": _choose_font,
    "Question box": _ask_string,
    "Family Tree Maker editor": _tree_editor,
    "Family Tree Maker controls": _tree_controls,
    "Save Folder": _save_folder,
}
WINDOWS = {**{title: (lambda app, opens=opens: opens(app)) for title, opens in layout.WINDOWS.items()}, **EXTRA}


@pytest.fixture
def off_screen(monkeypatch):
    """Every window opens far off the screen and unseen, on the overlap test's screen (its `scaled` at 100%, without
    measuring the fonts again)."""
    real = tk.Wm.wm_geometry

    def geometry(self, newGeometry=None):
        if newGeometry and ("+" in newGeometry or "-" in newGeometry[1:]):
            newGeometry = layout._off_screen(newGeometry)
        return real(self, newGeometry)
    monkeypatch.setattr(tk.Wm, "wm_geometry", geometry)
    monkeypatch.setattr(tk.Wm, "geometry", geometry)
    real_init = tk.Toplevel.__init__

    def toplevel(self, *args, **kwargs):
        real_init(self, *args, **kwargs)
        self.attributes("-alpha", 0.0)
        self.maxsize(*layout.SCREEN)
        real(self, "+-20000+-20000")
    monkeypatch.setattr(tk.Toplevel, "__init__", toplevel)


@pytest.fixture
def app_window(tk_root, tmp_path, documents, monkeypatch, off_screen):  # noqa: F811 (the overlap test's fixtures)
    app, top = layout.make_app(tk_root, tmp_path, documents, monkeypatch)
    app.tmp = tmp_path
    opened: list = []
    yield app, top, opened
    layout._close(tk_root, opened + [top])


def test_the_main_window_has_both_scroll_bars_on_every_tab(app_window):
    app, top, _opened = app_window
    problems = []
    for index, tab in enumerate(("Patches", "Upscaling", "Tools")):
        app.sections.select(index)
        problems += [f"{tab} tab: {line}" for line in scroll_problems(top)]
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("title", sorted(WINDOWS))
def test_every_window_has_both_scroll_bars_always_and_is_resizable(title, tk_root, app_window):  # noqa: F811
    app, top, opened = app_window
    before = layout._toplevels(tk_root)
    WINDOWS[title](app)
    tk_root.update_idletasks()
    opened += [w for w in layout._toplevels(tk_root) - before if w is not top]
    windows = [w for w in opened if not getattr(w, "not_checked", False)]
    assert windows, f"{title} opened no window"
    problems = []
    for window in sorted(windows, key=str):
        with suppress(tk.TclError):
            problems += scroll_problems(window)
    assert not problems, "\n".join(problems)


# ===================================================================== the check itself
def test_the_check_finds_a_plain_bar_a_missing_bar_and_a_fixed_window(tk_root):  # noqa: F811
    """The check itself fails a window that breaks the rule (a check that cannot fail is not a check)."""
    window = tk.Toplevel(tk_root)
    try:
        window.resizable(False, False)
        text = tk.Text(window, height=5)
        bar = ttk.Scrollbar(window, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack()
        found = "\n".join(scroll_problems(window))
        assert "not resizable" in found
        assert "not an AlwaysScrollbar" in found
        assert "no horizontal scroll bar is shown" in found
        assert "has no vertical AlwaysScrollbar" in found and "has no horizontal AlwaysScrollbar" in found
    finally:
        window.destroy()


def test_a_window_built_with_the_helpers_passes(tk_root):  # noqa: F811
    window = tk.Toplevel(tk_root)
    try:
        frame = scroll_both.scroll_window(window, padding=8)
        holder, _text = scroll_both.scrolled(frame, tk.Text, width=30, height=5)
        holder.pack(fill="both", expand=True)
        assert scroll_problems(window) == []
    finally:
        window.destroy()
