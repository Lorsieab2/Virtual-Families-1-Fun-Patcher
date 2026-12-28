"""The Custom Stuff window (Tools tab, "Custom Stuff..."): the player's own first names, last names, and likes and
dislikes for Virtual Families, with an AI prompt and templates for making lists with any AI
(vf1_custom_stuff.py).

The Virtual Villagers Fun Patcher's window (its src/vv_custom_stuff_window.py), for one game.  Players type or paste
them (one a line) or Import a .txt file; Check shows why a name is refused; Save keeps the lists and copies the
checked ones to every patched copy of the game the patcher knows, used from the game's next start.
"""
from __future__ import annotations

from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import scroll_both
import vf1_custom_stuff as cs
from vf1_window_text import T, W

TITLE = W("custom_stuff.title", "Custom Stuff")
INTRO = W("custom_stuff.intro", "Add your own names, likes and dislikes to the game. They are additions: the game's "
          "own always stay, and each of yours is as likely as each one on the game's list. One "
          "a line; lines starting with # are notes.")
PATCH_ROW_NOTE = W("custom_stuff.patch_row", "Names: the game must be patched with \"Custom Stuff: Your Own Names\" "
                   "(on by default); your last names also need \"Family Members Have Last "
                   "Names\". Saved lists are used from the game's next start, with no "
                   "patching again. The game keeps 18 letters of a whole name: a last name "
                   "that does not fit after someone's first name is not given to them, "
                   "unless a Unicode font setting is on.")
LIKES_NOTE = W("custom_stuff.likes_note", "The game must be patched with \"Custom Stuff: Your Own Likes and "
               "Dislikes\" (on by default). Everyone new in the family (babies, spouses, "
               "adopted children) can get these as a like or as a dislike; those already "
               "there keep theirs. An effect makes one count in the game as that word of "
               "the game's own: with a like of \"racing = running\" they run. Without one "
               "it is only shown.")
AI_HELP = W("custom_stuff.ai_help", "Make a list with any AI chat: pick what you want, copy the prompt, paste it "
            "into the AI, then paste its answer into the right tab here, press Check, and "
            "Save. The prompt carries the game's own list as the style to match and the same "
            "rules Check uses. Save Template... writes a ready-to-fill .txt file for "
            "Import...")
MOST_SHOWN = 12         # refused names listed under a box


class CustomStuffWindow:
    def __init__(self, master, folders=(), root: Path | None = None):
        self.folders = folders
        self.root = root
        self.saved: dict[str, str] = {}
        self.unreadable: set[str] = set()
        top = self.top = tk.Toplevel(master)
        top.title(T(TITLE))
        try:
            top.transient(master)
        except tk.TclError:
            pass
        # The buttons and what they say first, so they keep their room when the window is small.
        foot = ttk.Frame(top, padding=(14, 0, 14, 12))
        foot.pack(side="bottom", fill="x")
        self.status_var = tk.StringVar(master=top)
        ttk.Label(foot, textvariable=self.status_var, wraplength=640, justify="left", foreground="#245a9a").pack(
            anchor="w")
        buttons = ttk.Frame(foot)
        buttons.pack(anchor="e", pady=(8, 0))
        ttk.Button(buttons, text=T("custom_stuff.save", "Save"), command=self.save).pack(side="left")
        ttk.Button(buttons, text=T("custom_stuff.close", "Close"), command=self.close).pack(side="left", padx=(8, 0))
        frame = scroll_both.scroll_window(top, padding=14, fill=True, before=foot)
        ttk.Label(frame, text=T(INTRO), wraplength=640, justify="left").grid(row=0, column=0, sticky="w")
        ttk.Label(frame, text=T(PATCH_ROW_NOTE), wraplength=640, justify="left", foreground="#555555").grid(
            row=1, column=0, sticky="w", pady=(4, 6))
        self.notebook = ttk.Notebook(frame)
        self.notebook.grid(row=2, column=0, sticky="nsew")
        self.editors: dict[str, tk.Text] = {}
        self.problems: dict[str, tk.StringVar] = {}
        names = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(names, text=T("custom_stuff.tab.first", "First Names"))
        self._list_editor(names, "male", T("custom_stuff.box.male", "Male first names"), 0)
        self._list_editor(names, "female", T("custom_stuff.box.female", "Female first names"), 1)
        last = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(last, text=T("custom_stuff.tab.last", "Last Names"))
        self._list_editor(last, "last", T("custom_stuff.box.last", "Last names"), 0)
        likes = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(likes, text=T("custom_stuff.tab.likes", "Likes and Dislikes"))
        self._list_editor(likes, "likes", T("custom_stuff.box.likes", "Likes and dislikes (each can be either)"), 0)
        self._effect_row(likes)
        self._ai_tab()
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda _event: self.close())
        top.custom_stuff = self
        self.load()
        # Opens at the size of what it holds (its two scroll bars included), never larger than the screen.
        top.update_idletasks()
        width = max(frame.winfo_reqwidth(), foot.winfo_reqwidth()) + 24
        height = frame.winfo_reqheight() + foot.winfo_reqheight() + 120       # room for what Check finds
        top.geometry(f"{min(width, top.winfo_screenwidth() - scroll_both.SCREEN_MARGIN_X)}x"
                     f"{min(height, top.winfo_screenheight() - scroll_both.SCREEN_MARGIN_Y)}")

    # ---- building ----------------------------------------------------------------------------------------

    def _list_editor(self, tab: ttk.Frame, kind: str, title: str, column: int) -> None:
        box = ttk.LabelFrame(tab, text=title, padding=6)
        box.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))
        holder, text = scroll_both.scrolled(box, tk.Text, width=30, height=14, undo=True, wrap="none")
        holder.pack(fill="both", expand=True)
        self.editors[kind] = text
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text=T("custom_stuff.import", "Import..."), command=lambda: self.import_file(kind)).pack(
            side="left")
        ttk.Button(row, text=T("custom_stuff.export", "Export..."), command=lambda: self.export_file(kind)).pack(
            side="left", padx=(6, 0))
        ttk.Button(row, text=T("custom_stuff.check", "Check"), command=lambda: self.check(kind)).pack(
            side="left", padx=(6, 0))
        var = tk.StringVar(master=self.top)
        ttk.Label(box, textvariable=var, wraplength=290, justify="left", foreground="#555555").pack(
            fill="x", pady=(4, 0))
        self.problems[kind] = var
        tab.columnconfigure(column, weight=1)
        tab.rowconfigure(0, weight=1)

    def _effect_row(self, tab: ttk.Frame) -> None:
        """Picks an effect for the lines the cursor or the selection is on, written as the list keeps it."""
        self.no_effect = T("custom_stuff.effect_none", "Nothing (only shown)")
        row = ttk.Frame(tab)
        row.grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Label(row, text=T("custom_stuff.effect", "Effect of the selected line:")).pack(side="left")
        self.effect_box = ttk.Combobox(row, state="readonly", width=28, values=[self.no_effect, *cs.effect_words()])
        self.effect_box.current(0)
        self.effect_box.pack(side="left", padx=(6, 0))
        self.effect_box.bind("<<ComboboxSelected>>", lambda _event: self.set_effect())
        text = self.editors["likes"]
        for event in ("<KeyRelease>", "<ButtonRelease-1>"):
            text.bind(event, lambda _event: self.show_effect(), add="+")
        ttk.Label(tab, text=T(LIKES_NOTE), wraplength=620, justify="left", foreground="#555555").grid(
            row=2, column=0, sticky="w", pady=(6, 0))

    def _effect_lines(self) -> range:
        text = self.editors["likes"]
        first, last = text.tag_ranges("sel") or (text.index("insert"), text.index("insert"))
        first, last = (str(at).split(".") for at in (first, last))
        end = int(last[0]) - (last[1] == "0" and int(last[0]) > int(first[0]))       # a selection up to a line's start
        return range(int(first[0]), end + 1)

    def show_effect(self) -> None:
        line = self._effect_lines()[0]
        effect = cs.split_like(self.editors["likes"].get(f"{line}.0", f"{line}.end"))[1]
        self.effect_box.set(effect if effect in cs.effect_words() else self.no_effect)

    def set_effect(self) -> None:
        text, chosen = self.editors["likes"], self.effect_box.get()
        if "likes" in self.unreadable:
            return
        for line in self._effect_lines():
            entry = text.get(f"{line}.0", f"{line}.end")
            word = cs.split_like(entry)[0]
            if word and not word.startswith("#"):
                new = cs.join_like(word, "" if chosen == self.no_effect else chosen)
                if new != entry:
                    text.replace(f"{line}.0", f"{line}.end", new)

    def _ai_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(tab, text=T("custom_stuff.tab.ai", "AI Help"))
        ttk.Label(tab, wraplength=620, justify="left", text=T(AI_HELP)).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(tab, text=T("custom_stuff.ai_make", "Make:")).grid(row=1, column=0, sticky="w", pady=(8, 2))
        self.kind_labels = [cs.kind_label(kind) for kind in cs.KINDS]
        self.ai_kind = ttk.Combobox(tab, state="readonly", width=24, values=self.kind_labels)
        self.ai_kind.current(0)
        self.ai_kind.grid(row=1, column=1, sticky="w", pady=(8, 2))
        self.ai_kind.bind("<<ComboboxSelected>>", lambda _event: self.refresh_prompt())
        ttk.Label(tab, text=T("custom_stuff.ai_count", "How many:")).grid(row=1, column=2, sticky="e", padx=(12, 4),
                                                                       pady=(8, 2))
        self.ai_count = tk.StringVar(master=self.top, value="40")
        count = ttk.Spinbox(tab, from_=5, to=200, increment=5, textvariable=self.ai_count, width=6,
                            command=self.refresh_prompt)
        count.grid(row=1, column=3, sticky="w", pady=(8, 2))
        count.bind("<KeyRelease>", lambda _event: self.refresh_prompt())
        holder, self.prompt_text = scroll_both.scrolled(tab, tk.Text, width=80, height=12, wrap="word")
        holder.grid(row=2, column=0, columnspan=4, sticky="nsew", pady=(6, 0))
        row = ttk.Frame(tab)
        row.grid(row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        ttk.Button(row, text=T("custom_stuff.copy_prompt", "Copy Prompt"), command=self.copy_prompt).pack(side="left")
        ttk.Button(row, text=T("custom_stuff.save_prompt", "Save Prompt..."), command=self.save_prompt).pack(
            side="left", padx=(6, 0))
        ttk.Button(row, text=T("custom_stuff.save_template", "Save Template..."), command=self.save_template).pack(
            side="left", padx=(6, 0))
        tab.columnconfigure(3, weight=1)
        tab.rowconfigure(2, weight=1)

    # ---- the lists ---------------------------------------------------------------------------------------

    def text_of(self, kind: str) -> str:
        return self.editors[kind].get("1.0", "end-1c")

    def load(self) -> None:
        problems = []
        folders = self.folders() if callable(self.folders) else self.folders
        cs.adopt_names(cs.patched_copies(folders), self.root)     # a newly unzipped patcher: the lists the game has
        for kind, widget in self.editors.items():
            try:
                text = cs.read_library(kind, self.root)
            except OSError as exc:              # there, but not readable now: never saved over
                text = ""
                self.unreadable.add(kind)
                problems.append(T("custom_stuff.unreadable", "Your {what} could not be read, so they are left as they "
                                  "are: {error}", what=cs.kind_label(kind), error=exc))
            widget.insert("1.0", text)
            widget.edit_reset()
            if kind in self.unreadable:
                widget.configure(state="disabled")
            self.saved[kind] = self.text_of(kind)
        self.status_var.set("\n".join(problems))
        self.refresh_prompt()

    def dirty(self) -> bool:
        return any(self.text_of(kind) != self.saved[kind] for kind in self.editors)

    def check(self, kind: str) -> list[cs.Checked]:
        checked = cs.check_entries(kind, self.text_of(kind))
        refused = [c for c in checked if not c.ok]
        lines = [T("custom_stuff.kept", "{count} kept.", count=len(checked) - len(refused))]
        if refused:
            lines.append(T("custom_stuff.refused", "{count} refused:", count=len(refused)))
        noted = [c for c in checked if c.note]
        for c in refused[:MOST_SHOWN] + noted[:4]:
            lines.append(T("custom_stuff.line", "Line {line}: \"{name}\" {why}.", line=c.line,
                           name=c.text if len(c.text) <= 40 else c.text[:40] + "...", why=c.problem or c.note))
        if len(refused) > MOST_SHOWN:
            lines.append(T("custom_stuff.more", "... and {count} more.", count=len(refused) - MOST_SHOWN))
        self.problems[kind].set("\n".join(lines))
        return checked

    # ---- files -------------------------------------------------------------------------------------------

    def _types(self) -> list[tuple[str, str]]:
        return [(T("custom_stuff.text_files", "Text files"), "*.txt")]

    def import_file(self, kind: str) -> None:
        if kind in self.unreadable:
            return
        path = filedialog.askopenfilename(
            parent=self.top, title=T("custom_stuff.import_title", "Import {what}", what=cs.kind_label(kind)),
            filetypes=[*self._types(), (T("custom_stuff.all_files", "All files"), "*.*")])
        if not path:
            return
        try:
            data = cs.read_text(Path(path)).replace("\r\n", "\n")
        except OSError as exc:
            messagebox.showerror(T(TITLE), T("custom_stuff.import_failed", "Could not read {path}:\n{error}", path=path,
                                             error=exc), parent=self.top)
            return
        widget = self.editors[kind]
        current = self.text_of(kind)
        widget.insert("end-1c", ("\n" if current and not current.endswith("\n") else "") + data)
        self.check(kind)
        self.status_var.set(T("custom_stuff.imported", "Imported {file}: press Save to keep it.", file=Path(path).name))

    def _write(self, path: str, text: str, done: str) -> None:
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as exc:
            messagebox.showerror(T(TITLE), T("custom_stuff.write_failed", "Could not write {path}:\n{error}", path=path,
                                             error=exc), parent=self.top)
            return
        self.status_var.set(done)

    def export_file(self, kind: str) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.top, title=T("custom_stuff.export_title", "Export {what}", what=cs.kind_label(kind)),
            defaultextension=".txt", initialfile=cs.FILE_NAMES[kind], filetypes=self._types())
        if path:
            self._write(path, self.text_of(kind).rstrip("\n") + "\n",
                        T("custom_stuff.exported", "Exported to {path}.", path=path))

    def save(self) -> bool:
        for kind in self.editors:
            if kind in self.unreadable:
                continue
            text = self.text_of(kind)
            try:
                if text or cs.library_path(kind, self.root).exists():
                    cs.write_library(kind, text, self.root)
            except OSError as exc:
                messagebox.showerror(T(TITLE), T("custom_stuff.save_failed", "Could not save your {what}:\n{error}",
                                                 what=cs.kind_label(kind), error=exc), parent=self.top)
                return False
            self.saved[kind] = text
            self.check(kind)
        folders = self.folders() if callable(self.folders) else self.folders
        copied, failed = [], []
        for folder in cs.patched_copies(folders):
            try:
                if cs.apply_library(folder, self.root) is not None:
                    copied.append(str(folder))
            except OSError as exc:
                failed.append(T("custom_stuff.copy_failed", "Could not copy them to {folder}: {error}", folder=folder,
                                error=exc))
        lines = [T("custom_stuff.saved", "Saved.")]
        if copied:
            lines.append(T("custom_stuff.copied", "Copied to {folders}: used from the game's next start.",
                           folders="; ".join(copied)))
        elif not failed:
            lines.append(T("custom_stuff.no_copy", "No patched copy with a \"Custom Stuff\" patch was found "
                           "yet: patching the game copies them."))
        self.status_var.set("\n".join(lines + failed))
        return True

    def close(self) -> None:
        if self.dirty():
            answer = messagebox.askyesnocancel(T(TITLE), T("custom_stuff.ask_save", "Save your changes before "
                                                           "closing?"), parent=self.top)
            if answer is None or (answer and not self.save()):
                return
        self.top.destroy()

    # ---- AI help -----------------------------------------------------------------------------------------

    def _ai_choice(self) -> str:
        return cs.KINDS[max(0, self.ai_kind.current())]

    def refresh_prompt(self) -> None:
        try:
            count = max(1, min(200, int(self.ai_count.get())))
        except ValueError:
            count = 40
        self.prompt_text.delete("1.0", "end")
        self.prompt_text.insert("1.0", cs.ai_prompt(self._ai_choice(), count))

    def copy_prompt(self) -> None:
        self.top.clipboard_clear()
        self.top.clipboard_append(self.prompt_text.get("1.0", "end-1c"))
        self.status_var.set(T("custom_stuff.prompt_copied", "The prompt is copied: paste it into your AI chat."))

    def save_prompt(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.top, title=T("custom_stuff.save_prompt_title", "Save the prompt"), defaultextension=".txt",
            initialfile="Custom Stuff - AI Prompt.txt", filetypes=self._types())
        if path:
            self._write(path, self.prompt_text.get("1.0", "end-1c") + "\n",
                        T("custom_stuff.prompt_saved", "Saved the prompt to {path}.", path=path))

    def save_template(self) -> None:
        kind = self._ai_choice()
        path = filedialog.asksaveasfilename(
            parent=self.top, title=T("custom_stuff.save_template_title", "Save the template"), defaultextension=".txt",
            initialfile="Template - " + cs.FILE_NAMES[kind], filetypes=self._types())
        if path:
            self._write(path, cs.template_text(kind),
                        T("custom_stuff.template_saved", "Saved the template to {path}.", path=path))


def open_custom_stuff(master, folders=(), root: Path | None = None) -> tk.Toplevel:
    """The Custom Stuff window. ``folders`` (a list, or a function that gives one, asked at each Save) are the game
    folders the patcher knows."""
    return CustomStuffWindow(master, folders, root).top
