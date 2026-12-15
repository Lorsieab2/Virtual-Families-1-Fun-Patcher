"""The read-only reconciliation, run whenever a family picker chooses a family (vf1_reconcile; the Virtual Villagers
patcher's src/vv_reconcile_view.py).

Every family picker (Check Saves & Logs, Repair Saves & Logs, Rename Family, Last Names, Copy / Move / Delete Player
Slot, Skin Tones, Game Speed and the Family Tree Maker) calls `show` when a family is chosen: the reconciliation runs
on a worker thread, its one-line summary appears in the picker, and its report is written to the slot's own
"Virtual Families 1 Patcher\\Save <N>\\Logs\\Reconciliation" folder -- except by Copy / Move / Delete Player Slot, whose
slot's files are about to be copied, moved or deleted (`export=False`: only read). It never changes the save, a log or
a data file.

The worker never calls Tk (tests/test_workers_never_touch_tk.py): it gets plain values (a path and a slot number) and
puts its result in a queue; the window's own thread looks at the queue every POLL_MS and stops looking, its after()
cancelled, once the result is shown, another family is chosen or the window is destroyed (no Tcl background error
after a window closes).

A run that is dropped (another family chosen, no family chosen, the window closed) writes nothing: its stop flag is
looked at under the export gate right before the report is written. A worker already inside the gate when its run is
dropped finishes the write it started; one that has not reached it writes nothing. Closing a window never waits for
its worker (no lag); the worker ends on its own. Only the patcher's exit waits for any still running
(`wait_for_workers`, 10 seconds at most), so none is cut off partway through a write.
"""
from __future__ import annotations

import atexit
import queue
import struct
import threading
import time
from pathlib import Path

import vf1_long_paths as lp
import vf1_reconcile as reconcile
from vf1_window_text import E, T, W

WAITING = W("reconcile.waiting", "Reconciling this family's save, its older copies and the log (read-only)...")
POLL_MS = 150
_STATE = "_vf1_reconcile"           # the widget's running reconciliation: {"key", "after", "items", "var", "stop"}
# Every report write, and the stop check right before it, is made under this gate (vf1_reconcile's own, which
# export() also takes for the whole write): a run whose stop flag is set before it gets here writes nothing.
_EXPORT_GATE = reconcile.EXPORT_GATE
# Every worker still running (reading, or writing its report). A window's closing never waits for its worker (it
# sets the run's stop flag and cancels its look); wait_for_workers joins them all at exit and in the tests'
# teardown, so no report is cut off partway or written into a save folder after the patcher is done with it.
_WORKERS: set = set()
_WORKERS_LOCK = threading.Lock()


def slot_of(folder: Path | None, chosen) -> int | None:
    """The slot a picker's choice names when its save is there (a slot list's entry, or Delete's (slot, label)), else
    None."""
    if folder is None or chosen is None:
        return None
    slot = getattr(chosen, "slot", None)
    if slot is None and isinstance(chosen, tuple) and chosen:
        slot = chosen[0]
    if not isinstance(slot, int):
        return None
    if not lp.long_path(Path(folder) / f"{reconcile.save_format.SAVE_PREFIX}{slot}.ldw").is_file():
        return None
    return slot


# The patcher's window puts its Run Log here, on the Tk root (vf1_patcher_gui): every picker that shows a summary is
# under that root, so a report refused for a link is in the Run Log as well as on the picker's line.
RUN_LOG = "_vf1_run_log"


def _run_log(widget, line: str) -> None:
    """One line (English) in the Run Log of the window ``widget`` is under, when it has one (the window's thread)."""
    log = getattr(widget._root(), RUN_LOG, None)
    if callable(log):
        log(line + "\n")


def show(widget, var, folder: Path | None, slot: int | None, export: bool = True, on_done=None) -> None:
    """A family chosen (folder and slot) or none (either None): its summary in `var` (a Tk variable the picker shows,
    owned by `widget`), or nothing."""
    if folder is None or slot is None:
        forget(widget)
        var.set("")
        return
    watch(widget, var, Path(folder), int(slot), export=export, on_done=on_done)


def watch(widget, var, folder: Path, slot: int, export: bool = True, on_done=None) -> None:
    """Reconcile (folder, slot) in the background and show the summary in `var`. Choosing the same family again does
    not run it twice; choosing another one while it runs drops the first result, and its report is not written.
    `export` False: the report is not written."""
    key = (str(folder), slot, export)
    state = widget.__dict__.get(_STATE)
    if state is not None and state["key"] == key:
        return
    forget(widget)
    items: queue.SimpleQueue = queue.SimpleQueue()
    # "stop": set when this run is dropped (another family chosen, none chosen, the window closed).
    state = {"key": key, "after": None, "items": items, "var": var, "stop": threading.Event()}
    stop = state["stop"]
    widget.__dict__[_STATE] = state
    var.set(T(WAITING))
    where, number = Path(folder), int(slot)

    def work() -> None:                     # the worker; once done, it leaves the workers to wait for
        try:
            run()
        finally:
            with _WORKERS_LOCK:
                _WORKERS.discard(threading.current_thread())

    def run() -> None:                      # plain values in, the queue out, no Tk
        box: dict = {}
        try:
            rec = reconcile.reconcile(where, number)
        except (reconcile.ReconcileError, OSError, ValueError, KeyError, IndexError, struct.error) as exc:
            items.put(("error", str(exc)))
            return
        if export:
            with _EXPORT_GATE:
                if stop.is_set():           # the family was dropped or the window closed: nothing is written
                    return
                try:
                    box["path"] = reconcile.export(rec)
                except reconcile.LinkRefused as exc:
                    box["export_error"], box["link"] = str(exc), exc.link
                except OSError as exc:
                    box["export_error"] = str(exc)
        box["result"] = rec
        items.put(("done", box))

    def poll() -> None:                     # the window's own thread
        state["after"] = None
        if widget.__dict__.get(_STATE) is not state:
            return                          # another family was chosen meanwhile
        try:
            kind, value = items.get_nowait()
        except queue.Empty:
            _look(widget, state, poll)
            return
        widget.__dict__.pop(_STATE, None)
        if kind == "error":
            var.set(T("reconcile.could_not_run", "Reconciliation: could not run ({error}). Nothing was changed.",
                      error=lp.shown_path(value)))
            return
        rec = value["result"]
        text = rec.summary(T)
        if "path" in value:
            try:
                shown = lp.plain_path(value["path"]).relative_to(lp.plain_path(where))
            except ValueError:
                shown = lp.plain_path(value["path"]).name
            text += T("reconcile.report_at", " Report: {path}.", path=shown)
        elif "export_error" in value:
            text += T("reconcile.report_not_written", " (The report could not be written: {error}.)",
                      error=lp.shown_path(value["export_error"]))
            if "link" in value:
                _run_log(widget, E("reconcile.log_link_refused", "Reconciliation: the report of Save {slot} was not "
                                   "written: {link} is a link (a junction or a symbolic link) to another place, and "
                                   "nothing is ever written through a link.", slot=number,
                                   link=lp.shown_path(value["link"])))
        var.set(text)
        if on_done is not None:
            on_done(rec)

    _bind_destroy(widget)
    worker = threading.Thread(target=work, name="vf1-reconcile", daemon=True)
    with _WORKERS_LOCK:
        _WORKERS.add(worker)
    try:
        worker.start()
    except RuntimeError as exc:             # no thread: say so, and look at nothing
        with _WORKERS_LOCK:
            _WORKERS.discard(worker)
        widget.__dict__.pop(_STATE, None)
        var.set(T("reconcile.could_not_run", "Reconciliation: could not run ({error}). Nothing was changed.",
                  error=exc))
        return
    _look(widget, state, poll)


def _look(widget, state: dict, poll) -> None:
    try:
        state["after"] = widget.after(POLL_MS, poll)
    except Exception:                       # the widget is already gone (tk.TclError): nobody to show it to
        widget.__dict__.pop(_STATE, None)


def forget(widget) -> None:
    """No family chosen, or the window closed: a reconciliation still running is dropped (its stop flag set) and
    its look cancelled. It is not waited for (no lag): it writes no report, unless it is already writing one, which it
    finishes on its own."""
    state = widget.__dict__.pop(_STATE, None)
    if state is None:
        return
    state["stop"].set()                     # looked at under _EXPORT_GATE by the worker; never waited for here
    after, state["after"] = state["after"], None
    if after is not None:
        try:
            widget.after_cancel(after)
        except Exception:                   # tk.TclError: the window is gone with it
            pass


def _bind_destroy(widget) -> None:
    """Once per widget: its destruction drops the run and cancels the look (an after() left on a closed window is a
    Tcl background error, "invalid command name"); it never waits for the worker."""
    if widget.__dict__.get("_vf1_reconcile_bound"):
        return
    widget.__dict__["_vf1_reconcile_bound"] = True

    def destroyed(event) -> None:
        if event.widget is widget:
            forget(widget)
    widget.bind("<Destroy>", destroyed, add="+")


def running(widget) -> bool:
    """A reconciliation is still being looked for (the tests)."""
    return widget.__dict__.get(_STATE) is not None


def wait_for_workers(timeout: float = 10.0) -> bool:
    """Every reconciliation still running, waited for (`timeout` seconds at most in all): True when none is left.
    At exit and in the tests' teardown (only there: a window's closing never waits), so no report is cut off partway
    or written into a save folder after the patcher is done with it (a daemon thread is otherwise stopped wherever it
    is when the patcher exits)."""
    deadline = time.monotonic() + timeout
    while True:
        with _WORKERS_LOCK:
            left = [worker for worker in _WORKERS if worker.is_alive()]
        if not left:
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        left[0].join(remaining)


atexit.register(wait_for_workers)
