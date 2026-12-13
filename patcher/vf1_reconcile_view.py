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
"""
from __future__ import annotations

import queue
import struct
import threading
from pathlib import Path

import vf1_long_paths as lp
import vf1_reconcile as reconcile
from vf1_window_text import T, W

WAITING = W("reconcile.waiting", "Reconciling this family's save, its older copies and the log (read-only)...")
POLL_MS = 150
_STATE = "_vf1_reconcile"           # the widget's running reconciliation: {"key", "after", "items", "var"}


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
    not run it twice; choosing another one while it runs drops the first result. `export` False: the report is not
    written."""
    key = (str(folder), slot, export)
    state = widget.__dict__.get(_STATE)
    if state is not None and state["key"] == key:
        return
    forget(widget)
    items: queue.SimpleQueue = queue.SimpleQueue()
    state = {"key": key, "after": None, "items": items, "var": var}
    widget.__dict__[_STATE] = state
    var.set(T(WAITING))
    where, number = Path(folder), int(slot)

    def work() -> None:                     # the worker: plain values in, the queue out, no Tk
        box: dict = {}
        try:
            rec = reconcile.reconcile(where, number)
        except (reconcile.ReconcileError, OSError, ValueError, KeyError, IndexError, struct.error) as exc:
            items.put(("error", str(exc)))
            return
        if export:
            try:
                box["path"] = reconcile.export(rec)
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
        var.set(text)
        if on_done is not None:
            on_done(rec)

    _bind_destroy(widget)
    try:
        threading.Thread(target=work, name="vf1-reconcile", daemon=True).start()
    except RuntimeError as exc:             # no thread: say so, and look at nothing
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
    """No family chosen (or the window closing): a reconciliation still running is dropped, its look cancelled."""
    state = widget.__dict__.pop(_STATE, None)
    if state is None:
        return
    after, state["after"] = state["after"], None
    if after is not None:
        try:
            widget.after_cancel(after)
        except Exception:                   # tk.TclError: the window is gone with it
            pass


def _bind_destroy(widget) -> None:
    """Once per widget: its destruction cancels the look (an after() left on a closed window is a Tcl background
    error, "invalid command name")."""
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
