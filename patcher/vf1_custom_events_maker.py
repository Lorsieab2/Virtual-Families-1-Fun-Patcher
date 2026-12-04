"""The Custom Events Library: the patcher's own maker for Custom Events (the Virtual Villagers Fun Patcher's Custom
Island Event Library, for this game).

It edits the plain text files of the patcher's "Custom Events" folder (vf1_custom_events' format, which stays the
one source: a file written by hand and one written here are the same).  The window lists every event of the folder
with what the patcher will do with it; an event is edited in a form (its title, Popup or Email, an e-mail's Subject,
To and From, on or off, the content filters it touches) and a text box for the rest (its Text:, pages, choices,
outcomes and effects).  New, New from an Example, Duplicate, Delete (moved to the folder's "Deleted" folder, never
erased) and Save; every edit is checked as it is typed.  Text boxes take any Unicode text and copy and paste
(Ctrl+C / Ctrl+V and a right-click menu).
"""
from __future__ import annotations

import contextlib
import re
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import messagebox, ttk

import vf1_custom_events as ce

TITLE = "Custom Events Library"
DELETED_FOLDER = "Deleted"
HEADER_KEYS = ("event", "kind", "subject", "to", "from", "enabled", "example", "content")
_KEY = re.compile(r"^([A-Za-z][A-Za-z ]*?)\s*:\s?(.*)$")


# ---------------------------------------------------------------- the source text of one event
@dataclass
class Source:
    """One event's own lines, as a form: its head (one line each) and its body (everything from its Text: on)."""
    title: str = ""
    kind: str = "Popup"            # "Popup" or "Email"
    subject: str = ""
    to: str = ""
    sender: str = ""
    enabled: bool = True
    example: bool = False
    content: list[str] = field(default_factory=list)
    body: str = ""

    def text(self) -> str:
        """The event's lines, in the format (CRLF-free; the file is written with the OS's own line ends)."""
        lines = [f"Event: {self.title}"]
        if self.kind == "Email":
            lines.append("Kind: Email")
            for key, value in (("Subject", self.subject), ("To", self.to), ("From", self.sender)):
                if value.strip():
                    lines.append(f"{key}: {' '.join(value.split())}")
        if self.example:
            lines.append("Example: yes")
        lines.append(f"Enabled: {'yes' if self.enabled else 'no'}")
        if self.content:
            lines.append("Content: " + ", ".join(self.content))
        body = self.body.strip("\n")
        return "\n".join(lines) + ("\n" + body if body else "") + "\n"


def split_events(text: str) -> tuple[str, list[str]]:
    """A file's text: the lines before its first Event: (its notes), and each event's own lines."""
    lines = text.replace("\r\n", "\n").split("\n")
    starts = [i for i, line in enumerate(lines)
              if line[:1] not in " \t" and (m := _KEY.match(line.strip())) and m.group(1).strip().lower() == "event"]
    if not starts:
        return text, []
    pre = "\n".join(lines[:starts[0]])
    chunks = ["\n".join(lines[a:b]).rstrip("\n") + "\n" for a, b in zip(starts, starts[1:] + [len(lines)])]
    return pre, chunks


def read_source(chunk: str) -> Source:
    """One event's lines as a form: the head lines before its first other keyword, then the body as written."""
    src = Source()
    lines = chunk.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        m = _KEY.match(line.strip())
        key = m.group(1).strip().lower() if m else ""
        if not line.strip() or line.lstrip().startswith("#"):
            if i == 0:
                i += 1
                continue
            break
        if key not in HEADER_KEYS or (key == "event" and i):
            break
        value = m.group(2).strip()
        if key == "event":
            src.title = value
        elif key == "kind":
            src.kind = "Email" if ce.KINDS.get(" ".join(value.lower().split())) == ce.KIND_EMAIL else "Popup"
        elif key == "subject":
            src.subject = value
        elif key == "to":
            src.to = value
        elif key == "from":
            src.sender = value
        elif key == "enabled":
            src.enabled = ce._yes(value) is not False
        elif key == "example":
            src.example = ce._yes(value) is True
        elif key == "content":
            ids, _bad = ce.parse_filter_ids(value)
            src.content.extend(i_ for i_ in ids if i_ not in src.content)
        i += 1
    src.body = "\n".join(lines[i:]).strip("\n")
    return src


def file_name_for(title: str, folder: Path) -> Path:
    """A new file for an event: its title, with the characters Windows refuses in a file name left out."""
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip(" .") or "My Event"
    path = folder / f"{stem}.txt"
    n = 2
    while path.exists():
        path = folder / f"{stem} ({n}).txt"
        n += 1
    return path


# ---------------------------------------------------------------- the examples ("New from an Example")
EXAMPLES: dict[str, Source] = {
    "A Popup With Two Pages": Source(
        title="The Lemonade Stand", body=(
            "Text: {name} wants to set up a lemonade stand at the end of the driveway.\n"
            "Choice: Help with the Stand\n"
            "    Next: Customers\n"
            "Choice: Not Today\n"
            "    Result: Maybe another sunny day. (no effect)\n"
            "Page: Customers\n"
            "Text: The stand is ready. How much should a cup cost?\n"
            "Choice: 25 Cents\n"
            "    Outcome: 3\n"
            "    Result: Lots of neighbors stop by. The jar fills up.\n"
            "    Money: +20\n"
            "    Happiness: +10 person\n"
            "    Outcome: 1\n"
            "    Result: It starts to rain, and everyone goes home early. (no effect)\n"
            "Choice: One Dollar\n"
            "    Result: Only one customer, but a very happy one.\n"
            "    Money: +1\n")),
    "An E-mail": Source(
        title="A Note From the Library", kind="Email", subject="Your Library Card",
        sender="The Town Library", body=(
            "Text: Hello! Just a friendly note that the library has a new reading corner, with comfy chairs and\n"
            "    a basket of free bookmarks. Everyone in the family is welcome.\n"
            "Choice: Visit the Library\n"
            "    Result: The family spends a quiet afternoon reading.\n"
            "    Happiness: +10 everyone\n"
            "    Energy: -5 everyone\n"
            "Choice: Maybe Later\n"
            "    Result: (no effect)\n")),
    "Random Outcomes": Source(
        title="The Lucky Coin", body=(
            "Text: {name} finds a shiny old coin under the couch cushions.\n"
            "Choice: Keep It\n"
            "    Outcome: 1\n"
            "    Result: It is worth more than it looks!\n"
            "    Money: 10 to 50\n"
            "    Outcome: 1\n"
            "    Result: It is just a plain old coin, but {name} likes it anyway.\n"
            "    Happiness: +5 person\n")),
}


# ---------------------------------------------------------------- text boxes: copy and paste
def add_edit_menu(widget: tk.Widget) -> None:
    """Cut, Copy, Paste and Select All on a right-click (Ctrl+X / C / V / A work as Tk's own)."""
    menu = tk.Menu(widget, tearoff=False)
    for label, event in (("Cut", "<<Cut>>"), ("Copy", "<<Copy>>"), ("Paste", "<<Paste>>")):
        menu.add_command(label=label, command=lambda e=event: widget.event_generate(e))
    menu.add_separator()

    def select_all() -> None:
        if isinstance(widget, tk.Text):
            widget.tag_add("sel", "1.0", "end-1c")
        else:
            widget.select_range(0, "end")
    menu.add_command(label="Select All", command=select_all)

    def show(event: tk.Event) -> None:
        widget.focus_set()
        with contextlib.suppress(tk.TclError):
            menu.tk_popup(event.x_root, event.y_root)
    widget.bind("<Button-3>", show)
    widget.edit_menu = menu


# ---------------------------------------------------------------- the window
@dataclass
class Row:
    path: Path
    index: int          # the event's place in its file
    title: str


class Library:
    """The Custom Events Library window (a Toplevel of the patcher)."""

    def __init__(self, master: tk.Misc, folder: Path, ticked=lambda: set(), notes=lambda: False) -> None:
        self.folder = folder
        self.ticked, self.notes = ticked, notes
        self.rows: list[Row] = []
        self.current: Row | None = None
        self.dirty = False
        self.win = tk.Toplevel(master)
        self.win.title(TITLE)
        self.win.geometry("1040x700")
        self.win.minsize(820, 520)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self.refresh()

    # ---- layout
    def _build(self) -> None:
        top = ttk.Frame(self.win, padding=(10, 8))
        top.pack(fill="x")
        ttk.Label(top, text=f"Your events, in {self.folder}", wraplength=980, justify="left").pack(anchor="w")
        bar = ttk.Frame(top)
        bar.pack(fill="x", pady=(6, 0))
        ttk.Button(bar, text="New", command=self.new).pack(side="left")
        example = ttk.Menubutton(bar, text="New from an Example")
        menu = tk.Menu(example, tearoff=False)
        for name in EXAMPLES:
            menu.add_command(label=name, command=lambda n=name: self.new(EXAMPLES[n]))
        example["menu"] = menu
        example.pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Duplicate", command=self.duplicate).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Delete", command=self.delete).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Save", command=self.save).pack(side="left", padx=(18, 0))
        ttk.Button(bar, text="Close", command=self.close).pack(side="right")

        panes = ttk.PanedWindow(self.win, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        left = ttk.Frame(panes)
        self.listbox = tk.Listbox(left, width=34, exportselection=False)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(left, command=self.listbox.yview)
        sb.pack(side="right", fill="y")
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.bind("<<ListboxSelect>>", lambda _e: self._picked())
        panes.add(left, weight=1)

        form = ttk.Frame(panes, padding=(10, 0, 0, 0))
        panes.add(form, weight=3)
        grid = ttk.Frame(form)
        grid.pack(fill="x")
        self.vars = {k: tk.StringVar(master=self.win) for k in ("title", "kind", "subject", "to", "from", "content")}
        self.enabled = tk.BooleanVar(master=self.win, value=True)
        self.entries: dict[str, ttk.Entry] = {}
        rows = (("title", "Title"), ("kind", "Kind"), ("subject", "Subject"), ("to", "To"), ("from", "From"),
                ("content", "Content filters"))
        for r, (key, label) in enumerate(rows):
            ttk.Label(grid, text=label + ":").grid(row=r, column=0, sticky="w", pady=2)
            if key == "kind":
                w = ttk.Combobox(grid, textvariable=self.vars[key], values=("Popup", "Email"), state="readonly",
                                 width=12)
                w.bind("<<ComboboxSelected>>", lambda _e: self._kind_changed())
                w.grid(row=r, column=1, sticky="w", pady=2)
            else:
                w = ttk.Entry(grid, textvariable=self.vars[key], width=70)
                w.grid(row=r, column=1, sticky="we", pady=2)
                add_edit_menu(w)
                self.entries[key] = w
            self.vars[key].trace_add("write", lambda *_a: self._changed())
        self.kind_box = grid.grid_slaves(row=1, column=1)[0]
        grid.columnconfigure(1, weight=1)
        ttk.Label(grid, text="(an e-mail: left blank, To is the family and From is Your Neighbors; the filters are "
                             "F01 to F28, as the Content Filters window lists them)",
                  wraplength=640, justify="left").grid(row=len(rows), column=1, sticky="w")
        ttk.Checkbutton(grid, text="On (the game lists it)", variable=self.enabled,
                        command=self._changed).grid(row=len(rows) + 1, column=1, sticky="w", pady=(2, 6))
        ttk.Label(form, text="The event (Text:, Choice:, Outcome:, Result:, Page:, Next: and the effects, as the "
                             "example file explains):").pack(anchor="w")
        box = ttk.Frame(form)
        box.pack(fill="both", expand=True)
        self.body = tk.Text(box, wrap="word", undo=True, height=16)
        self.body.pack(side="left", fill="both", expand=True)
        bsb = ttk.Scrollbar(box, command=self.body.yview)
        bsb.pack(side="right", fill="y")
        self.body.configure(yscrollcommand=bsb.set)
        add_edit_menu(self.body)
        self.body.bind("<<Modified>>", self._body_modified)
        ttk.Label(form, text="Check:").pack(anchor="w", pady=(6, 0))
        self.check_box = tk.Text(form, height=6, wrap="word", state="disabled")
        self.check_box.pack(fill="x")

    # ---- the list
    def refresh(self, select: tuple[Path, int] | None = None) -> None:
        self.rows = []
        self.listbox.delete(0, "end")
        files = sorted(self.folder.glob("*.txt"), key=lambda p: p.name.lower()) if self.folder.is_dir() else []
        for path in files:
            try:
                _pre, chunks = split_events(path.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeDecodeError):
                continue
            for i, chunk in enumerate(chunks):
                src = read_source(chunk)
                self.rows.append(Row(path, i, src.title))
                kind = "Email" if src.kind == "Email" else "Popup"
                self.listbox.insert("end", f"{kind}: {src.title or '(no title)'}" + ("" if src.enabled else " (off)"))
        if select:
            for k, row in enumerate(self.rows):
                if (row.path, row.index) == select:
                    self.listbox.selection_set(k)
                    self.listbox.see(k)
                    self._load(row)
                    return
        if self.rows and self.current is None:
            self.listbox.selection_set(0)
            self._load(self.rows[0])

    def _picked(self) -> None:
        sel = self.listbox.curselection()
        if not sel:
            return
        row = self.rows[sel[0]]
        if self.current and (row.path, row.index) == (self.current.path, self.current.index):
            return
        if not self._settle():
            return
        self._load(row)

    def _settle(self) -> bool:
        """Before leaving an edited event: save it, leave it, or stay (Cancel)."""
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel(TITLE, "Save the changes to this event first?", parent=self.win)
        if answer is None:
            return False
        if answer:
            return self.save()
        self.dirty = False
        return True

    # ---- the form
    def _set(self, src: Source) -> None:
        self._loading = True
        self.vars["title"].set(src.title)
        self.vars["kind"].set(src.kind)
        self.vars["subject"].set(src.subject)
        self.vars["to"].set(src.to)
        self.vars["from"].set(src.sender)
        self.vars["content"].set(", ".join(src.content))
        self.enabled.set(src.enabled)
        self.example_flag = src.example
        self.body.delete("1.0", "end")
        self.body.insert("1.0", src.body)
        self.body.edit_modified(False)
        self._loading = False
        self._kind_changed()
        self.dirty = False
        self.check()

    def source(self) -> Source:
        ids, _bad = ce.parse_filter_ids(self.vars["content"].get())
        return Source(self.vars["title"].get().strip(), self.vars["kind"].get() or "Popup",
                      self.vars["subject"].get().strip(), self.vars["to"].get().strip(),
                      self.vars["from"].get().strip(), self.enabled.get(), getattr(self, "example_flag", False),
                      ids, self.body.get("1.0", "end-1c"))

    def _load(self, row: Row) -> None:
        self.current = row
        try:
            _pre, chunks = split_events(row.path.read_text(encoding="utf-8-sig"))
            self._set(read_source(chunks[row.index]))
        except (OSError, UnicodeDecodeError, IndexError):
            self._set(Source())

    def _kind_changed(self) -> None:
        email = self.vars["kind"].get() == "Email"
        for key in ("subject", "to", "from"):
            self.entries[key].configure(state="normal" if email else "disabled")
        self._changed()

    def _body_modified(self, _event=None) -> None:
        if self.body.edit_modified():
            self.body.edit_modified(False)
            self._changed()

    def _changed(self) -> None:
        if getattr(self, "_loading", False):
            return
        self.dirty = True
        self.check()

    def check(self) -> list[str]:
        """The event as the patcher reads it: its problems, or what the game will do with it."""
        src = self.source()
        events = ce.parse(src.text(), self.current.path.name if self.current else "new")
        lines: list[str] = []
        _ids, bad = ce.parse_filter_ids(self.vars["content"].get())
        if bad:
            lines.append("Content filters: unknown " + ", ".join(bad) + " (F01 to F28)")
        if not events:
            lines.append("The event needs a title.")
        for ev in events:
            if ev.problems:
                lines.extend(ev.problems)
            else:
                _data, report = ce.compile_events([ev], set(self.ticked()), bool(self.notes()))
                lines.extend(r.split(": ", 2)[-1] for r in report)
        self.check_box.configure(state="normal")
        self.check_box.delete("1.0", "end")
        self.check_box.insert("1.0", "\n".join(lines))
        self.check_box.configure(state="disabled")
        return lines

    # ---- the buttons
    def new(self, example: Source | None = None) -> None:
        if not self._settle():
            return
        src = Source(**{**example.__dict__, "content": list(example.content)}) if example else \
            Source(title="My Event", body="Text: Write what happens here. {name} is the event's person.\n")
        self.current = None
        self.listbox.selection_clear(0, "end")
        self._set(src)
        self.dirty = True

    def duplicate(self) -> None:
        if not self._settle():
            return
        src = self.source()
        src.title = (src.title + " (copy)")[:ce.MAX_TITLE]
        self.current = None
        self.listbox.selection_clear(0, "end")
        self._set(src)
        self.dirty = True

    def save(self) -> bool:
        src = self.source()
        if not src.title:
            messagebox.showerror(TITLE, "The event needs a title.", parent=self.win)
            return False
        self.folder.mkdir(parents=True, exist_ok=True)
        if self.current is None:
            path, index = file_name_for(src.title, self.folder), 0
            pre, chunks = "", []
        else:
            path, index = self.current.path, self.current.index
            pre, chunks = split_events(path.read_text(encoding="utf-8-sig")) if path.exists() else ("", [])
        chunks = list(chunks)
        if index < len(chunks):
            chunks[index] = src.text()
        else:
            index = len(chunks)
            chunks.append(src.text())
        text = (pre.rstrip("\n") + "\n\n" if pre.strip() else "") + "\n".join(chunks)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
        self.dirty = False
        self.current = Row(path, index, src.title)
        self.refresh(select=(path, index))
        return True

    def delete(self) -> None:
        """The event's file goes to the folder's "Deleted" folder (a file holding other events keeps them)."""
        if self.current is None:
            self.dirty = False
            self.refresh()
            return
        row = self.current
        if not messagebox.askyesno(TITLE, f"Delete \"{row.title}\"? It is moved to the \"{DELETED_FOLDER}\" folder "
                                          "inside the Custom Events folder, so you can get it back.", parent=self.win):
            return
        pre, chunks = split_events(row.path.read_text(encoding="utf-8-sig"))
        bin_ = self.folder / DELETED_FOLDER
        bin_.mkdir(exist_ok=True)
        rest = [c for i, c in enumerate(chunks) if i != row.index]
        if rest:                       # the event alone goes; the file keeps its notes and other events
            file_name_for(row.title, bin_).write_text(chunks[row.index], encoding="utf-8")
            row.path.write_text((pre.rstrip("\n") + "\n\n" if pre.strip() else "") + "\n".join(rest), encoding="utf-8")
        else:                          # the file held only this event: the whole file moves
            row.path.replace(file_name_for(row.path.stem, bin_))
        self.current = None
        self.dirty = False
        self.refresh()

    def close(self) -> None:
        if self._settle():
            self.win.destroy()


def open_library(master: tk.Misc, folder: Path, ticked=lambda: set(), notes=lambda: False) -> Library:
    return Library(master, folder, ticked, notes)
