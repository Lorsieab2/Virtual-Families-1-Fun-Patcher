"""Both scroll bars, always shown, on every Tk window and scrolling area.

The rule (2026-12-12): every window and dialog shows a horizontal and a vertical scroll bar,
whether or not it needs them, and its content scrolls both ways when it does not fit. A bar is
grayed (disabled) while there is nothing to scroll its way, never hidden. Windows are resizable,
with a smallest size of a third of their opening size (never under 240 x 160 pixels), so the bars
matter when a window is shrunk. The plain Windows MessageBox (Yes / No / OK) and tooltips are left
as they are.

This module has no names from any one game: the LDW patchers (Virtual Villagers, Virtual
Families, Fish and Plant Tycoon) copy it byte for byte. Only tkinter.

HOW TO USE

* A whole window:

      window = tk.Toplevel(parent)
      frame = scroll_both.scroll_window(window, padding=16)
      ttk.Label(frame, text="...").pack()          # every control goes in `frame`

  The window opens at its content's size (capped at the screen), is resizable, and scrolls both
  ways when it is smaller than its content. The mouse wheel scrolls up and down while the pointer
  is over the window, Shift + wheel sideways. Buttons that must stay in view (OK / Cancel): pack
  their row in the window with side="bottom" first, then scroll_window(window, before=row); the
  row keeps its room when the window is shrunk and comes last in the Tab order.

  A big window given its own size whose lists and pictures grow with it: scroll_window(window,
  fill=True) -- the content fills the window both ways until the window is smaller than it.

* Part of a window (a notebook page, a panel):

      area = scroll_both.ScrollFrame(parent, padding=8)
      area.pack(fill="both", expand=True)
      ttk.Label(area.inner, text="...").pack()

* A Text, Listbox, Canvas or Treeview with its own scrolling:

      holder, text = scroll_both.scrolled(parent, tk.Text, width=40, height=10, wrap="word")
      holder.pack(fill="both", expand=True)

  or, for one already built with its own bars, swap ttk.Scrollbar for AlwaysScrollbar and give
  it a horizontal one too (bars(widget, holder) grids both beside a widget alone in `holder`).

* A small question box (what tkinter.simpledialog gives): ask_string / ask_integer.

* A window built without scroll_window: always_resizable(window) gives it the sizing rule.

* Translation: the module's own words are TEXTS (English). set_text(lookup) installs a
  lookup(key, default) -> str for all of them; ask_string / ask_integer also take text=lookup.

Pages taller or wider than 32,767 pixels cannot be drawn by Windows: a page that long must be
split (tabs, a virtual list) rather than put in one ScrollFrame.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

SHIFT = 0x0001                     # the Shift bit of a Tk event's state
MIN_WIDTH, MIN_HEIGHT = 240, 160   # the smallest a resizable window may be made (or its own size, if smaller)
SCREEN_MARGIN_X, SCREEN_MARGIN_Y = 80, 160   # what a window opening at its content's size leaves of the screen
# Widgets that scroll themselves with the wheel (their class binding has run before the window's).
SELF_SCROLLING = (tk.Text, tk.Listbox, tk.Canvas, ttk.Treeview)

# ---- words shown (translatable) --------------------------------------------------------------------------

# Every string this module shows, in English. A translated patcher installs its lookup with set_text.
TEXTS = {
    "ok": "OK",
    "cancel": "Cancel",
    "whole_number": "Please type a whole number.",
    "smallest": "The smallest allowed is {minvalue}.",
    "largest": "The largest allowed is {maxvalue}.",
}
_lookup = None


def set_text(lookup) -> None:
    """Installs `lookup(key, default) -> str`, the patcher's translation of TEXTS[key] (`default`:
    its English). None goes back to English. The same shape as the picture kit's preview pane
    `text` hook."""
    global _lookup
    _lookup = lookup


def text(key: str, lookup=None) -> str:
    """TEXTS[key] translated by `lookup` (else by the one set_text installed), or the English."""
    default = TEXTS[key]
    chosen = lookup if lookup is not None else _lookup
    if chosen is None:
        return default
    try:
        found = chosen(key, default)
    except Exception:
        return default
    return found if isinstance(found, str) and found else default


# ---- bars ------------------------------------------------------------------------------------------------

def shifted(event) -> bool:
    """True when Shift is held: the wheel then scrolls sideways."""
    try:
        return bool(int(event.state) & SHIFT)
    except (AttributeError, TypeError, ValueError):
        return False


def wheel_units(event) -> int:
    """How many units one wheel event scrolls: down / right is positive."""
    delta = int(getattr(event, "delta", 0) or 0)
    if delta == 0:
        return 0
    return -1 if delta > 0 else 1


class AlwaysScrollbar(ttk.Scrollbar):
    """A scroll bar that is always on screen, grayed (disabled) while there is nothing to scroll."""

    def set(self, first, last) -> None:                         # noqa: A003 (Tk's name)
        super().set(first, last)
        try:
            needed = float(first) > 0.0 or float(last) < 1.0
            self.state(["!disabled"] if needed else ["disabled"])
        except (tk.TclError, ValueError):
            pass                                                # the window is closing

    @property
    def live(self) -> bool:
        """Whether there is something to scroll this way."""
        try:
            return not self.instate(["disabled"])
        except tk.TclError:
            return False


def bars(widget: tk.Widget, holder: tk.Widget) -> tuple[AlwaysScrollbar, AlwaysScrollbar]:
    """Both bars, always shown, for `widget` gridded alone in `holder` (row 0, column 0): the
    vertical bar to its right, the horizontal one under it. Returns (vertical, horizontal)."""
    vertical = AlwaysScrollbar(holder, orient="vertical", command=widget.yview)
    horizontal = AlwaysScrollbar(holder, orient="horizontal", command=widget.xview)
    widget.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    widget.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    holder.rowconfigure(0, weight=1)
    holder.columnconfigure(0, weight=1)
    widget.bind("<Shift-MouseWheel>", lambda event: _sideways(widget, event), add="+")
    return vertical, horizontal


def _sideways(widget, event) -> str:
    units = wheel_units(event)
    if units:
        widget.xview_scroll(units, "units")
    return "break"


def scrolled(parent, factory, **options):
    """A Text, Listbox, Canvas or Treeview made by `factory(holder, **options)` in a frame of its own
    with both bars always shown. Returns (holder, widget); the caller places the holder."""
    holder = ttk.Frame(parent)
    widget = factory(holder, **options)
    bars(widget, holder)
    return holder, widget


class ScrollFrame(ttk.Frame):
    """A frame whose `inner` frame scrolls both ways, both bars always shown.

    The inner frame fills the visible area's width when it is narrower (labels that wrap to their
    box behave as in a plain frame) and keeps its own requested width when it is wider; its height
    is its content's. Wider or taller than the visible area, the bars reach the rest.

    fill=True (a big window whose lists and pictures grow with it): the inner frame fills the
    visible area both ways, exactly as a plain frame packed to fill and expand would, while the
    area is at least the content's size; smaller, the content keeps its size and scrolls."""

    def __init__(self, master, padding=0, fill: bool = False, **options) -> None:
        super().__init__(master, **options)
        self.fill = fill
        self._pending = None                                    # the measure queued for when idle (_later)
        self._closed = False
        background = ttk.Style(self).lookup("TFrame", "background") or None
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=background)
        self.vbar = AlwaysScrollbar(self, orient="vertical", command=self.canvas.yview)
        self.hbar = AlwaysScrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.hbar.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner = ttk.Frame(self.canvas, padding=padding)
        self._item = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self._size = (0, 0)
        self.canvas.scroll_both = self                          # how the wheel finds this area
        self.inner.scroll_both = self
        self.inner.bind("<Configure>", self._fit, add="+")
        self.canvas.bind("<Configure>", self._fit, add="+")
        if fill:
            # The inner frame's size is set both ways, so a change of what its content asks for is
            # seen through the window: any widget laid out anew measures again, once, when idle.
            self.winfo_toplevel().bind("<Configure>", self._later, add="+")
        # Destroyed (alone, or with its window): the measure still queued is cancelled, or it would run as
        # a command Tk has already deleted (a Tcl background error).
        _on_destroy(self, self._destroyed)
        route_wheel(self.winfo_toplevel())

    def _later(self, _event=None) -> None:
        if self._pending is None and not self._closed:
            try:
                self._pending = self.after_idle(self._fit)
            except tk.TclError:
                pass                                            # the window is closing

    def _destroyed(self) -> None:
        self._closed = True
        pending, self._pending = self._pending, None
        _cancel(self, pending)

    def _fit(self, _event=None) -> None:
        # The width is set (fill, or keep the content's own). Without fill the height is left to
        # follow the content, so content that grows taller is told about (a <Configure> of the
        # inner frame); with fill it is set too.
        self._pending = None
        try:
            width = max(self.canvas.winfo_width(), self.inner.winfo_reqwidth())
            height = max(self.canvas.winfo_height(), self.inner.winfo_reqheight())
            if self.fill:
                if (width, height) != self._size:
                    self.canvas.itemconfigure(self._item, width=width, height=height)
            elif width != self._size[0]:
                self.canvas.itemconfigure(self._item, width=width)
            self._size = (width, height)
            self.canvas.configure(scrollregion=(0, 0, width, height))
        except tk.TclError:
            pass                                                # the window is closing

    def scroll(self, event) -> None:
        """One wheel event: up and down, or sideways with Shift."""
        units = wheel_units(event)
        if not units:
            return
        if shifted(event):
            self.canvas.xview_scroll(units, "units")
        else:
            self.canvas.yview_scroll(units, "units")

    def see(self, widget: tk.Widget) -> None:
        """Scrolls just enough that `widget` (inside the inner frame) is in view."""
        try:
            self.update_idletasks()
            left = widget.winfo_rootx() - self.inner.winfo_rootx()
            top = widget.winfo_rooty() - self.inner.winfo_rooty()
            right, bottom = left + widget.winfo_width(), top + widget.winfo_height()
            width, height = self._size
            view_left, view_top = self.canvas.canvasx(0), self.canvas.canvasy(0)
            view_right = view_left + self.canvas.winfo_width()
            view_bottom = view_top + self.canvas.winfo_height()
            # Its far edge is brought in only when the whole control fits the view; a larger one already
            # showing its left / top edge stays where it is.
            view_width, view_height = self.canvas.winfo_width(), self.canvas.winfo_height()
            if width > 0:
                if left < view_left:
                    self.canvas.xview_moveto(max(0.0, left / width))
                elif right > view_right and right - left <= view_width:
                    self.canvas.xview_moveto(max(0.0, (right - view_width) / width))
            if height > 0:
                if top < view_top:
                    self.canvas.yview_moveto(max(0.0, top / height))
                elif bottom > view_bottom and bottom - top <= view_height:
                    self.canvas.yview_moveto(max(0.0, (bottom - view_height) / height))
        except tk.TclError:
            pass


def _on_destroy(widget, then) -> None:
    """`then()` when `widget` itself is destroyed. A toplevel's bindings also see each of its children's
    <Destroy>, so only the widget's own counts; added to its other bindings, never in their place."""
    def destroyed(event) -> None:
        if event.widget is widget:
            then()
    try:
        widget.bind("<Destroy>", destroyed, add="+")
    except tk.TclError:
        pass                                                    # already gone


def _cancel(widget, job) -> None:
    """The after / after_idle `job` (an id, or None) cancelled; never raises."""
    if job is None:
        return
    try:
        widget.after_cancel(job)
    except tk.TclError:
        pass


def _area_under(widget):
    """The innermost scrolling area holding `widget`: a ScrollFrame, or any area that marks its canvas
    and page with a `scroll_both` attribute naming an object with .canvas and .scroll(event)."""
    while widget is not None:
        area = getattr(widget, "scroll_both", None)
        if area is not None and hasattr(area, "scroll") and hasattr(area, "canvas"):
            return area
        widget = getattr(widget, "master", None)
    return None


def _scrolls_itself(widget) -> bool:
    """A Canvas scrolls with the wheel only when something set it up to (a scroll command); a plain
    picture canvas leaves the wheel to the area around it."""
    if isinstance(widget, tk.Canvas):
        try:
            return bool(str(widget.cget("yscrollcommand")) or str(widget.cget("xscrollcommand")))
        except tk.TclError:
            return False
    return True


def route_wheel(window: tk.Misc) -> None:
    """The wheel over `window` scrolls the innermost scrolling area under the pointer (Shift:
    sideways), unless the pointer is over a Text, Listbox, Treeview or scrolling Canvas, which
    scroll themselves. Bound once per window."""
    if getattr(window, "_scroll_both_wheel", False):
        return
    window._scroll_both_wheel = True

    def wheel(event) -> str | None:
        try:
            under = event.widget.winfo_containing(event.x_root, event.y_root)
        except (AttributeError, KeyError, tk.TclError):
            under = None
        mine = event.widget if isinstance(event.widget, tk.Misc) else None
        try:
            # another window stacked over this one at that point: the wheel came to this one, so it scrolls here
            if under is not None and under.winfo_toplevel() is not window.winfo_toplevel():
                under = mine
        except (KeyError, tk.TclError):
            under = mine
        if under is None:
            under = mine
        # Nothing to scroll here: the wheel stops at this window (a window behind it never scrolls),
        # except in the application's main window, whose own bindings may still want it.
        stop = None if isinstance(window, tk.Tk) else "break"
        if under is None:
            return stop
        area = _area_under(under)
        if area is None:
            return stop
        if isinstance(under, SELF_SCROLLING) and under is not area.canvas and _scrolls_itself(under):
            return "break"                                      # it scrolled itself
        area.scroll(event)
        return "break"

    window.bind("<MouseWheel>", wheel, add="+")
    if window.winfo_toplevel() is not window:
        return

    # Keyboard focus moving to a control out of view (Tab, Shift+Tab) brings it into view.
    def focused(event) -> None:
        widget = event.widget if isinstance(event.widget, tk.Misc) else None
        area = _area_under(getattr(widget, "master", None)) if widget is not None else None
        if area is not None and hasattr(area, "see") and widget is not getattr(area, "inner", None):
            area.see(widget)

    window.bind("<FocusIn>", focused, add="+")


# ---- windows ---------------------------------------------------------------------------------------------

def always_resizable(window: tk.Toplevel) -> None:
    """The window can be resized; once it has opened, its smallest size is a third of its opening
    size, never under 240 x 160 pixels (nor over its opening size)."""
    window.resizable(True, True)
    pending: dict = {}

    def settle() -> None:
        pending.pop("job", None)
        try:
            window.update_idletasks()
            width, height = window.winfo_width(), window.winfo_height()
            if width <= 1 or height <= 1:
                width, height = window.winfo_reqwidth(), window.winfo_reqheight()
            window.minsize(min(width, max(MIN_WIDTH, width // 3)), min(height, max(MIN_HEIGHT, height // 3)))
        except tk.TclError:
            pass

    try:
        pending["job"] = window.after_idle(settle)
    except tk.TclError:
        return                                                  # the window is closing
    # Closed before it was idle: the queued settle is cancelled, or it would run as a command Tk has
    # already deleted (a Tcl background error).
    _on_destroy(window, lambda: _cancel(window, pending.pop("job", None)))


def scroll_window(window: tk.Toplevel, padding=0, *, before=None, fill: bool = False) -> ttk.Frame:
    """The frame a window's controls go in: it scrolls both ways, with both bars always shown. The
    window is resizable (always_resizable), and the wheel scrolls it while the pointer is over it,
    Shift + wheel sideways.

    `before`: a row already packed in the window with side="bottom" (its buttons). It keeps its room
    when the window is shrunk (the scrolling area gives way, not the row) and comes after the
    scrolling area in the Tab order.

    The window opens at its content's size, capped at the screen. fill=True (a big window that is
    given its own size, whose lists and pictures grow with it): ScrollFrame(fill=True), and the
    window's size is left to the caller."""
    area = ScrollFrame(window, padding=padding, fill=fill)
    # Packed after the row: pack gives the row its room first, so shrinking squeezes the area.
    area.pack(fill="both", expand=True)
    if before is not None:
        try:
            before.lift(area)                                   # Tab reaches the row after the area
        except tk.TclError:
            pass
    if fill:
        always_resizable(window)
        return area.inner

    def fit(_event=None) -> None:
        try:
            width = min(area.inner.winfo_reqwidth(), window.winfo_screenwidth() - SCREEN_MARGIN_X)
            height = min(area.inner.winfo_reqheight(), window.winfo_screenheight() - SCREEN_MARGIN_Y)
            area.canvas.configure(width=width, height=height)
        except tk.TclError:
            pass

    area.inner.bind("<Configure>", fit, add="+")
    always_resizable(window)
    return area.inner


# ---- small question boxes (instead of tkinter.simpledialog) ---------------------------------------------

def _ask(parent, title: str, prompt: str, initial: str, check, lookup=None) -> object:
    window = tk.Toplevel(parent)
    window.title(title)
    if parent is not None:
        window.transient(parent)
    buttons = ttk.Frame(window, padding=(12, 0, 12, 12))
    buttons.pack(side="bottom", fill="x")
    frame = scroll_window(window, padding=12, before=buttons)
    ttk.Label(frame, text=prompt, wraplength=420, justify="left").pack(anchor="w")
    value = tk.StringVar(value=initial)
    entry = ttk.Entry(frame, textvariable=value, width=40)
    entry.pack(fill="x", pady=(8, 0))
    error = ttk.Label(frame, text="", foreground="#a00000", wraplength=420, justify="left")
    error.pack(anchor="w")
    answer: dict[str, object] = {}

    def ok(_event=None) -> None:
        result, problem = check(value.get())
        if problem:
            error.configure(text=problem)
            entry.focus_set()
            return
        answer["value"] = result
        window.destroy()

    ttk.Button(buttons, text=text("cancel", lookup), command=window.destroy).pack(side="right")
    ttk.Button(buttons, text=text("ok", lookup), command=ok).pack(side="right", padx=(0, 8))
    window.bind("<Return>", ok)
    window.bind("<Escape>", lambda _event: window.destroy())
    entry.focus_set()
    entry.select_range(0, "end")
    try:
        window.grab_set()
    except tk.TclError:
        pass
    window.wait_window()
    return answer.get("value")


def ask_string(title: str, prompt: str, *, initialvalue: str = "", parent=None, text=None) -> str | None:
    """What tkinter.simpledialog.askstring gives, in a window with both bars: the text, or None.
    `text`: a lookup(key, default) for this box's own words (else the one set_text installed)."""
    return _ask(parent, title, prompt, initialvalue or "", lambda typed: (typed, ""),  # type: ignore[return-value]
                lookup=text)


def ask_integer(title: str, prompt: str, *, initialvalue: int | None = None, minvalue: int | None = None,
                maxvalue: int | None = None, parent=None, text=None) -> int | None:
    """What tkinter.simpledialog.askinteger gives, in a window with both bars: the number, or None.
    `text`: a lookup(key, default) for this box's own words (else the one set_text installed)."""
    lookup = text
    word = globals()["text"]

    def check(typed: str):
        try:
            number = int(typed.strip())
        except ValueError:
            return None, word("whole_number", lookup)
        if minvalue is not None and number < minvalue:
            return None, word("smallest", lookup).format(minvalue=minvalue)
        if maxvalue is not None and number > maxvalue:
            return None, word("largest", lookup).format(maxvalue=maxvalue)
        return number, ""

    initial = "" if initialvalue is None else str(initialvalue)
    return _ask(parent, title, prompt, initial, check, lookup=lookup)  # type: ignore[return-value]
