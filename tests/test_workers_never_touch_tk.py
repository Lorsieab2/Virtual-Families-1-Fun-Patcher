"""A worker thread never calls Tk. With no main loop to take a call from another thread, tkinter waits for one (a run
that never ends, as the test run that hung for a minute and then aborted), and a window freed on a worker thread makes
Tcl abort the whole patcher. The workers put what they have for the window in a queue or a box, and the window, on
the main thread, looks there. Here every call into a Tk root's interpreter made off the main thread is noted, and
there must be none. The window's look at the queue or box stops, its after() cancelled, when the window closes: an
after() left on a closed window runs a command Tk has already deleted, a Tcl background error ("invalid command
name"), which is noted too."""

from __future__ import annotations

import ast
from pathlib import Path
import sys
import threading
import time
import tkinter as tk

import pytest

import test_no_overlapping_widgets as nov
GUI = nov.gui
from test_no_overlapping_widgets import documents  # noqa: F401  (a fixture make_app needs)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")


class WatchedTk:
    """A Tk root's interpreter, wrapped: each call made from a thread other than the main one is noted in
    `off_main`, then made as usual. Widgets made afterwards copy their master's interpreter, so they are watched too."""

    def __init__(self, real) -> None:
        self._real = real
        self.off_main: list[tuple[str, str]] = []

    def __getattr__(self, name):
        value = getattr(self._real, name)
        if not callable(value):
            return value

        def call(*args, **kwargs):
            if threading.current_thread() is not threading.main_thread():
                self.off_main.append((name, threading.current_thread().name))
            return value(*args, **kwargs)
        return call


@pytest.fixture
def watched():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    root.tk = WatchedTk(root.tk)
    yield root
    root.destroy()


@pytest.fixture
def bg_errors(watched):
    """The Tcl background errors of `watched`, noted instead of printed."""
    errors: list[tuple] = []
    watched.tk.createcommand("bgerror", lambda *message: errors.append(message))
    return errors


def _pump(root, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def _wait(root, until, seconds: float = 20.0) -> None:
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end:
        root.update()
        time.sleep(0.01)
    assert until(), "the window never got what the worker thread had for it"


class _FakeInterpreter:
    """Stands in for a Tk interpreter in the check's own test: a worker thread must never call a real one (that is
    the bug under test, and it can leave Tcl unable to start the next Tk in this process)."""

    def call(self, *args):
        return ""


def test_the_check_notes_a_worker_that_calls_tk():
    watched_tk = WatchedTk(_FakeInterpreter())
    thread = threading.Thread(target=lambda: watched_tk.call("after", 0), name="a worker calling Tk", daemon=True)
    thread.start()
    thread.join(10)
    watched_tk.call("update")                      # the main thread's own calls are not noted
    assert watched_tk.off_main == [("call", "a worker calling Tk")]


def test_the_check_notes_an_after_left_on_a_closed_window(watched, bg_errors):
    window = tk.Toplevel(watched)
    window.after(30, lambda: None)
    window.destroy()
    _pump(watched, 0.3)
    assert any("invalid command name" in " ".join(map(str, error)) for error in bg_errors)


def test_a_patching_run_hands_its_lines_and_its_end_to_the_main_thread(watched, tmp_path, documents,  # noqa: F811
                                                                       monkeypatch):
    app, top = nov.make_app(watched, tmp_path, documents, monkeypatch)
    finished: list[tuple] = []
    app._finish_worker = lambda *values: finished.append(values)
    lines = []
    app._append_log = lines.append
    args = type("Args", (), {})()
    inbox = app._worker_inbox()
    args.progress_callback = lambda message: inbox.put(("log", message + "\n"))

    def run() -> None:
        for n in range(3):
            args.progress_callback(f"step {n}")
            time.sleep(0.05)
        args.last_apply_summary = {"done": True}
    app._run_worker("Dry run", run, args=args, dry_run=True)
    _wait(watched, lambda: bool(finished))
    label, success, message, _out, _err, summary, dry_run = finished[0]
    assert (label, success, message, summary, dry_run) == ("Dry run", True, "", {"done": True}, True)
    assert [line for line in lines if line.startswith("step")] == ["step 0\n", "step 1\n", "step 2\n"]
    assert watched.tk.off_main == []
    top.destroy()


def test_a_failed_patching_run_still_ends_on_the_main_thread(watched, tmp_path, documents,  # noqa: F811
                                                            monkeypatch):
    app, top = nov.make_app(watched, tmp_path, documents, monkeypatch)
    finished: list[tuple] = []
    app._finish_worker = lambda *values: finished.append(values)

    def run() -> None:
        raise nov.gui.patcher.PatchError("the folder is not a Virtual Families folder")
    app._run_worker("Enable/Disable patches", run)
    _wait(watched, lambda: bool(finished))
    assert finished[0][1] is False and "not a Virtual Families folder" in finished[0][2]
    assert watched.tk.off_main == []
    top.destroy()


def test_the_download_list_is_read_off_the_main_thread_and_shown_on_it(watched, tmp_path, monkeypatch):
    import vf1_translations_window as tw

    def slow_read(folder, http):
        time.sleep(0.2)
        return [], ""
    monkeypatch.setattr(tw, "_read", slow_read)
    dialog = tw.DownloadDialog(watched, tmp_path, http=lambda *a, **k: None)
    waiting = dialog.status.get()
    _wait(watched, lambda: dialog.status.get() != waiting)
    assert "no translations on GitHub" in dialog.status.get()
    assert watched.tk.off_main == []
    dialog.window.destroy()


def test_a_download_dialog_closed_before_the_list_comes_is_left_alone(watched, bg_errors, tmp_path, monkeypatch):
    import vf1_translations_window as tw
    read = threading.Event()

    def slow_read(folder, http):
        read.wait(10)
        return [], ""
    monkeypatch.setattr(tw, "_read", slow_read)
    dialog = tw.DownloadDialog(watched, tmp_path, http=lambda *a, **k: None)
    dialog.window.destroy()
    read.set()
    _pump(watched, 1)
    assert watched.tk.off_main == []
    # Only the poll's own command counts here: the window's other timers (scroll_both's settle and _fit, which VV is
    # changing to cancel on close) are not worker polls.
    assert [e for e in bg_errors if "<lambda>" in " ".join(map(str, e))] == [], \
        "the closed dialog's look at the list was left pending"


def test_a_skin_tone_preview_closed_before_its_picture_comes_is_left_alone(watched, bg_errors, tmp_path, documents,  # noqa: F811
                                                                          monkeypatch):
    import vf1_skin_art
    app, top = nov.make_app(watched, tmp_path, documents, monkeypatch)
    made = threading.Event()

    def slow_preview(folder):
        made.wait(10)
        return "no picture in this test"
    monkeypatch.setattr(vf1_skin_art, "preview", slow_preview)
    monkeypatch.setattr(app, "_skin_tone_preview_folder", lambda: tmp_path)
    guide = tk.Toplevel(watched)
    app._skin_tone_preview(nov.gui.ttk.Frame(guide))
    _pump(watched, 0.15)                            # it has looked once already
    guide.destroy()
    made.set()
    _pump(watched, 0.5)
    assert watched.tk.off_main == []
    assert [e for e in bg_errors if " ".join(map(str, e)).endswith('poll"')] == [], \
        "the closed guide's look at the picture was left pending"
    top.destroy()


def test_a_window_closed_before_its_frame_buttons_are_added_is_left_alone(watched, bg_errors):
    """Every window gets Minimize and Maximize put back on its frame a moment after it opens (_window_buttons, at
    idle, 150 and 600 ms); a window closed before that cancels them."""
    window = tk.Toplevel(watched)
    window.transient(watched)
    GUI._window_buttons(type("Mapped", (), {"widget": window})())
    window.destroy()
    _pump(watched, 0.8)
    assert [e for e in bg_errors if " ".join(map(str, e)).endswith('add"')] == [], \
        "the closed window's frame-button timers were left pending"


def _thread_targets(tree: ast.AST):
    """(line, target) for every threading.Thread(target=...): a lambda, a function defined in the same function
    before it, or anything else (an attribute such as self._read, which holds the window)."""
    for scope in ast.walk(tree):
        if not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
            continue
        local = {n.name: n for n in ast.walk(scope) if isinstance(n, ast.FunctionDef) and n is not scope}
        for call in ast.walk(scope):
            if not (isinstance(call, ast.Call) and getattr(call.func, "attr", getattr(call.func, "id", "")) == "Thread"):
                continue
            for kw in call.keywords:
                if kw.arg == "target":
                    target = kw.value
                    yield call.lineno, local.get(target.id, target) if isinstance(target, ast.Name) else target


def test_no_worker_thread_holds_the_window():
    """A worker that refers to `self` holds the window: if it closes meanwhile, the worker can be the last holder
    of its Tk variables and pictures, and freeing those runs Tcl on the worker thread."""
    found = []
    for path in sorted(Path(nov.gui.__file__).parent.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for line, target in _thread_targets(tree):
            if isinstance(target, ast.Attribute) or any(isinstance(n, ast.Name) and n.id == "self"
                                                        for n in ast.walk(target)):
                found.append(f"{path.name}:{line}")
    assert not found, f"worker threads that hold the window: {sorted(set(found))}"
