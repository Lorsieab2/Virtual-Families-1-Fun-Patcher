"""The Translations window (Tools tab): choose the game's language, make a translation in a built-in
editor, add one you were sent (button or drag and drop), export it, and share it on GitHub.

The work is in vf1_translations.py (files, the choice, sharing), translation_format.py (the format) and
vf1_translation_strings.py (the game's lines); the game side is vf1tr.dll. Ported from the Fish and Plant
Tycoon Fix Patcher (src/translations_window.py). Nothing here asks for, stores or sends an email address:
the credit name is typed by the player each time, never filled in from anywhere.
"""

from __future__ import annotations

import contextlib
import ctypes
from ctypes import wintypes
from pathlib import Path
import re
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

import threading

import translation_format as tfmt
import vf1_translation_strings as tstr
import scroll_both
from vf1_scrollbars import AlwaysScrollbar, FlowRow, scrolled_listbox, window_page, wrap_to_width
import vf1_translations as tr
import vf1_translations_github as ghub
import vf1_screen_edge as se
import vf1_window_text
from vf1_window_text import E, T, W

TITLE = W("translations.title", "Translations")
GAME = "vf1"
GAMES = tfmt.GAME_TITLES
# tfmt.ENGLISH_ORIGINAL, as the window shows it (with T)
ENGLISH = W("translations.english_original", "English (original)")
OTHER_LANGUAGE = W("translations.other_language", "Other language...")
AUTOSAVE_MS = 800
# The window's opening size; it opens taller by its list's horizontal bar (always shown since 2026-12-12).
WIDTH, HEIGHT = 760, 620
SCREEN_MARGIN = 120             # what the opening size leaves of the screen's height (the taskbar and the title bar)

# The guide's last line, filled with the share words, the address and translation_format's email message.
HELP_SHARE = W("translations.help_share", "{invite} {how} You need a free GitHub account ({url}). {email_message}")
HELP = (
    TITLE,
    [
        W("translations.help_play", "Play Virtual Families in another language, or make a translation yourself. Patch the game with the "
        "\"Translations\" setting on (it is on by default), then choose the language here: it applies from the "
        "next game start, without patching again. \"English (original)\" changes nothing."),
        W("translations.help_make", "Make a translation: choose a language and press Make a translation... The patcher writes a file with "
        "every English line of the game, and opens it in the built-in editor: "
        "the English on the left, your translation on the right, search, \"show untranslated only\", how much "
        "is done, and a preview in the game's own font that warns when a line is too long. Placeholders such "
        "as %d and {name} must stay; the editor shows them in color and says when one is missing. It "
        "saves by itself. The file is plain UTF-8 text, so Notepad or a spreadsheet (as tab-separated text) "
        "work too."),
        W("translations.help_people", "People: in a line the game fills with a name, {he/she} is the person's sex; write it in your "
        "language, e.g. {il/elle}, or {name: m=prêt | f=prête}. Numbers: {award: one=pièce | other=pièces} "
        "(the game shows its other form). docs/translations.md explains everything."),
        W("translations.help_add", "Add translation file... (or drag a .txt file onto this window) checks a file you were sent and adds "
        "it to the list."),
        W("translations.help_list", "The list takes several at once: click one, Ctrl+click to add or remove one, Shift+click for a range, "
        "Ctrl+A or Select All for everything. Selecting never changes the game's language: that is only "
        "\"Language in the game\" at the top."),
        W("translations.help_download", "Download from GitHub... lists the translations in the public translations folder on the patcher's "
        "GitHub page (language, credit, when it last changed, and \"Update available\" when yours differs): "
        "select one or more and press Download. No account is needed and nothing about you is sent. Only files "
        "the GitHub page's own check recorded as scanned clean (VirusTotal) are listed, and any other file is "
        "refused; the Run Log names each file left out and why."),
        W("translations.help_export", "Export... saves a copy of each selected translation (one file each). Delete... moves the selected "
        "files to the Windows Recycle Bin, after one Yes/No (No does nothing), so you can restore them from "
        "there. \"English (original)\" is part of the game and is never deleted. A translation that came with "
        "the patcher comes back with the next patcher update, and any translation on GitHub can be downloaded "
        "again with Download from GitHub.... Deleting the language the game uses puts the "
        "game back in English from its next start, as choosing English does."),
        W("translations.help_template", "The template has every text the patches add too: the Upgrades menu and its pages, their messages, the "
        "captions under a villager. The Family History log file stays in English. Any Unicode letter can be used."),
        W("translations.help_update", "After a patcher update, new lines appear untranslated in the editor and your translation keeps "
        "working; a line whose English changed shows the new English until you translate it again."),
        E(HELP_SHARE, invite=tr.SHARE_INVITE, how=tr.SHARE_HOW, url=tr.SIGNUP_URL, email_message=tfmt.EMAIL_MESSAGE),
    ],
)


def _one_line(text: str) -> str:
    return text.replace("\n", " ⏎ ").replace("\t", " ")


# --------------------------------------------------------------------------- drag and drop


class FileDrop:
    """Windows drag and drop of files onto a Tk window (WM_DROPFILES): DragAcceptFiles on its frame,
    its window procedure subclassed through ctypes; each dropped path goes to `handler`, the same one
    the Add button uses. On any failure the window simply has the button only (`active` is False)."""

    WM_DROPFILES = 0x0233
    GWLP_WNDPROC = -4

    def __init__(self, window: tk.Misc, handler) -> None:
        self.window = window
        self.handler = handler
        self.active = False
        self._old = None
        self._proc = None
        try:
            self._install()
        except Exception:
            self.active = False

    def _install(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        self.window.update_idletasks()
        hwnd = int(self.window.wm_frame(), 16)
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.SetWindowLongPtrW.restype = ctypes.c_void_p
        user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        user32.CallWindowProcW.restype = LRESULT
        user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                           wintypes.LPARAM]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        shell32.DragFinish.argtypes = [ctypes.c_void_p]
        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]

        def proc(h, message, wparam, lparam):
            if message == self.WM_DROPFILES:
                paths = []
                try:
                    count = shell32.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                    for index in range(count):
                        size = shell32.DragQueryFileW(wparam, index, None, 0) + 1
                        buffer = ctypes.create_unicode_buffer(size)
                        shell32.DragQueryFileW(wparam, index, buffer, size)
                        paths.append(buffer.value)
                finally:
                    shell32.DragFinish(wparam)
                if paths:
                    self.window.after(0, lambda: self.handler([Path(p) for p in paths]))
                return 0
            return user32.CallWindowProcW(self._old, h, message, wparam, lparam)

        self._proc = WNDPROC(proc)
        self._user32, self._hwnd = user32, hwnd
        old = user32.SetWindowLongPtrW(hwnd, self.GWLP_WNDPROC, ctypes.cast(self._proc, ctypes.c_void_p))
        if not old:
            raise OSError("SetWindowLongPtrW failed")
        self._old = old
        # A patcher run as administrator still takes drops from Explorer.
        try:
            user32.ChangeWindowMessageFilterEx(hwnd, self.WM_DROPFILES, 1, None)
            user32.ChangeWindowMessageFilterEx(hwnd, 0x004A, 1, None)
            user32.ChangeWindowMessageFilterEx(hwnd, 0x0049, 1, None)
        except Exception:
            pass
        shell32.DragAcceptFiles(hwnd, True)
        self.active = True

    def remove(self) -> None:
        if self.active and self._old:
            try:
                self._user32.SetWindowLongPtrW(self._hwnd, self.GWLP_WNDPROC, self._old)
            except Exception:
                pass
        self.active = False


# --------------------------------------------------------------------------- the window


class TranslationsWindow:
    def __init__(self, master, game: str | None, folders: dict[str, list], folder: Path | None = None,
                 choices_path: Path | None = None, log=None) -> None:
        self.master = master
        self.log = log                              # the patcher's Run Log (text), or None
        self.folders = {g: [str(f) for f in v if f] for g, v in folders.items()}
        self.folder = folder or tr.TRANSLATIONS_DIR
        self.choices_path = choices_path
        self.entries_cache: dict[str, list[tfmt.Entry]] = {}
        self.items: list[tr.Installed] = []
        self.editors: list[TranslationEditor] = []

        win = self.window = tk.Toplevel(master)
        win.title(T(TITLE))
        win.geometry(f"{WIDTH}x{HEIGHT}")
        win.minsize(640, 520)
        # The page scrolls only when the window is smaller than it can shrink to (the list gives way first).
        frame = window_page(win, padding=12, give=lambda: self.listbox.winfo_reqheight() - 40)

        row = ttk.Frame(frame)
        row.pack(fill="x")
        self.game_var = tk.StringVar(master=win, value=GAMES[GAME])
        ttk.Label(row, text=T("translations.game_heading", "Virtual Families 1"),
                  font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(row, text="?", width=2, command=self.show_guide).pack(side="right")

        group = ttk.LabelFrame(frame, text=T("translations.language_in_game", "Language in the game"), padding=10)
        group.pack(fill="x", pady=(10, 0))
        self.language_var = tk.StringVar(master=win, value=T(ENGLISH))
        self.language_box = ttk.Combobox(group, textvariable=self.language_var, state="readonly", width=48)
        self.language_box.pack(anchor="w")
        self.language_box.bind("<<ComboboxSelected>>", lambda _e: self.choose())
        self.choice_status = tk.StringVar(master=win, value="")
        wrap_to_width(ttk.Label(group, textvariable=self.choice_status, foreground="#245a9a", justify="left")).pack(
            anchor="w", fill="x", pady=(4, 0))

        group = ttk.LabelFrame(frame, text=T("translations.make_group", "Make a translation"), padding=10)
        group.pack(fill="x", pady=(10, 0))
        # The languages' own names (never translated), then "Other language..." (told apart by its place, make).
        names = [name for name, _code in tr.LANGUAGES] + [T(OTHER_LANGUAGE)]
        self.new_language = tk.StringVar(master=win, value=names[0])
        self.new_language_box = ttk.Combobox(group, textvariable=self.new_language, values=names, state="readonly",
                                             width=28)
        self.new_language_box.pack(side="left")
        ttk.Button(group, text=T("translations.make", "Make a translation..."), command=self.make).pack(
            side="left", padx=(8, 0))

        # The list is the part that gives way when the window is short: it is packed last, and what sits under it
        # (and under its box: Share and Close) is packed first from the bottom up. Packed in reading order, the
        # buttons under the list were squeezed to slivers instead.
        list_group = group = ttk.LabelFrame(frame, text=T("translations.in_patcher", "Translations in the patcher"),
                                            padding=10)
        # Several at once: click, Ctrl+click, Shift+click (Tk's "extended" mode), Ctrl+A and Select All.
        # Selecting here never changes the game's language; that is only the box above.
        # Both scroll bars, always shown (the owner, 2026-12-12).
        list_box, self.listbox = scrolled_listbox(group, height=7, activestyle="none", selectmode="extended",
                                                  exportselection=False)
        self.listbox.bind("<Double-Button-1>", lambda _e: self.edit())
        for sequence in ("<Control-a>", "<Control-A>", "<<SelectAll>>"):
            self.listbox.bind(sequence, self._select_all_key)
            win.bind(sequence, self._select_all_key)
        under_list = ttk.Frame(group)
        under_list.pack(side="bottom", fill="x")
        list_box.pack(fill="both", expand=True)
        # The list's horizontal bar, always shown (the owner, 2026-12-12), would take its height from the list's rows:
        # the window opens that much taller, so the list shows as many rows as before, never past the screen.
        across = max((bar.winfo_reqheight() for bar in list_box.winfo_children()
                      if isinstance(bar, AlwaysScrollbar) and str(bar.cget("orient")) == "horizontal"), default=0)
        room = win.winfo_screenheight() - SCREEN_MARGIN
        win.geometry(f"{WIDTH}x{HEIGHT + max(0, min(across, room - HEIGHT))}")
        group = under_list
        wrap_to_width(ttk.Label(group, justify="left", foreground="#666666",
                                text=T("translations.list_hint", "Click to select; Ctrl+click or Shift+click to "
                                       "select more; Ctrl+A or Select All for everything. The language the game uses "
                                       "is chosen above, under \"Language in the game\".")
                                )).pack(anchor="w", fill="x", pady=(4, 0))
        # Rows of buttons that wrap onto another line when the window is narrow.
        buttons = FlowRow(group, gap=8)
        buttons.pack(fill="x", pady=(6, 0))
        for text, command in ((T("translations.add_file", "Add translation file..."), self.add_dialog),
                              (T("translations.edit", "Edit..."), self.edit),
                              (T("translations.check", "Check"), self.check),
                              (T("translations.export", "Export..."), self.export),
                              (T("translations.open_folder", "Open folder"), self.open_folder)):
            buttons.add(ttk.Button(buttons, text=text, command=command))
        buttons = FlowRow(group, gap=8)
        buttons.pack(fill="x", pady=(6, 0))
        for text, command in ((T("translations.select_all", "Select All"), self.select_all),
                              (T("translations.delete", "Delete..."), self.delete),
                              (T("translations.download", "Download from GitHub..."), self.download)):
            buttons.add(ttk.Button(buttons, text=text, command=command))
        self.drop_hint = tk.StringVar(master=win, value="")
        wrap_to_width(ttk.Label(group, textvariable=self.drop_hint, foreground="#666666", justify="left")).pack(
            anchor="w", fill="x", pady=(4, 0))

        close = ttk.Button(frame, text=T("translations.close", "Close"), command=self.close)
        close.pack(side="bottom", anchor="e", pady=(10, 0))
        group = ttk.LabelFrame(frame, text=T("translations.share_group", "Share"), padding=10)
        group.pack(side="bottom", fill="x", pady=(10, 0))
        wrap_to_width(ttk.Label(group, text=T(tr.SHARE_INVITE), justify="left")).pack(anchor="w", fill="x")
        wrap_to_width(ttk.Label(group, text=T(tr.SHARE_HOW), justify="left")).pack(anchor="w", fill="x", pady=(2, 6))
        share_row = ttk.Frame(group)
        share_row.pack(anchor="w")
        ttk.Button(share_row, text=T("translations.share", "Share on GitHub..."), command=self.share).pack(side="left")
        ttk.Button(share_row, text="?", width=2, command=self.show_guide).pack(side="left", padx=(4, 0))

        list_group.pack(fill="both", expand=True, pady=(10, 0))
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda _e: self.close())

        self.drop = FileDrop(win, self.add_files)
        self.drop_hint.set(T("translations.drop_hint", "Or drag a translation file (.txt) onto this window.")
                           if self.drop.active else "")
        self.refresh()

    # ---------------------------------------------------------------- state
    @property
    def game(self) -> str:
        return GAME

    def refresh(self) -> None:
        game = self.game
        self.items = tr.installed(game, self.folder)
        labels = [T(ENGLISH)] + [T("translations.choice_from_github", "{label}  (from GitHub)", label=i.label)
                                 if i.shipped else i.label for i in self.items]
        self.language_box.configure(values=labels)
        chosen = tr.chosen_path(game, tr.load_choices(self.choices_path), self.folder)
        index = next((n + 1 for n, i in enumerate(self.items) if chosen and i.path.resolve() == chosen.resolve()), 0)
        self.language_var.set(labels[index])
        self.listbox.delete(0, "end")
        self.listbox.insert("end", T("translations.english_row", "{english}   (part of the game)",
                                     english=T(ENGLISH)))
        for item in self.items:
            self.listbox.insert("end", self.row_text(item))
        copies = tr.game_copies(game, self.game_folders(game))
        if copies:
            self.choice_status.set(T("translations.applies_next_start", "Applies from the next game start ({count} "
                                     "copy/copies of {game} with the Translations setting).", count=len(copies),
                                     game=GAMES[game]))
        else:
            self.choice_status.set(T("translations.no_modded_copy", "No modded copy of {game} with the Translations "
                                     "setting was found: patch the game with it on, then choose the language here.",
                                     game=GAMES[game]))

    @staticmethod
    def row_text(item: tr.Installed) -> str:
        """A translation's row in the list (and in Delete...'s question)."""
        if item.shipped:
            return T("translations.row_from_github", "{label}   [{file}]   (from GitHub)", label=item.label,
                     file=item.path.name)
        return T("translations.row", "{label}   [{file}]", label=item.label, file=item.path.name)

    def game_folders(self, game: str) -> list[str]:
        return self.folders.get(game, [])

    def selected_items(self) -> list[tr.Installed]:
        """The selected translations, in list order (row 0 is "English (original)", not a file)."""
        return [self.items[n - 1] for n in self.listbox.curselection() if 0 < n <= len(self.items)]

    def english_selected(self) -> bool:
        return 0 in self.listbox.curselection()

    def selected(self) -> tr.Installed | None:
        """The one translation Edit, Check and Share work on: the only one selected, or the only one there is."""
        items = self.selected_items()
        if len(items) == 1:
            return items[0]
        if not self.listbox.curselection() and len(self.items) == 1:
            return self.items[0]
        return None

    def select_all(self) -> None:
        self.listbox.selection_set(0, "end")

    def _select_all_key(self, _event=None) -> str:
        self.select_all()
        return "break"

    # ---------------------------------------------------------------- choosing
    def choose(self) -> list[Path]:
        game = self.game
        index = max(self.language_box.current(), 0)        # the row picked (0: English), never its words
        path = self.items[index - 1].path if index > 0 else None
        written = tr.apply_choice(game, path, self.game_folders(game), self.choices_path, self.folder)
        # windows opened from now on are in the chosen language
        vf1_window_text.reload(tr.load_choices(self.choices_path), self.folder)
        language = self.items[index - 1].language if index > 0 else T(ENGLISH)
        if written:
            self.choice_status.set(T("translations.chosen_written", "{game} will be in {language} from its next "
                                     "start ({count} copy/copies updated). No patching needed.", game=GAMES[game],
                                     language=language, count=len(written)))
        else:
            self.choice_status.set(T("translations.chosen_remembered", "Remembered: {language}. No copy of {game} "
                                     "with the Translations setting was found yet; the next patch uses it.",
                                     language=language, game=GAMES[game]))
        return written

    # ---------------------------------------------------------------- the English lines
    def entries(self, game: str, ask: bool = True) -> list[tfmt.Entry] | None:
        if game in self.entries_cache:
            return self.entries_cache[game]
        candidates = list(self.game_folders(game))
        exe = tstr.find_vanilla_exe(candidates)
        if exe is None and ask:
            messagebox.showinfo(T(TITLE), T("translations.choose_original", "Choose your original (unpatched) "
                                            "{game} folder: the patcher reads the game's English lines from it (it "
                                            "never changes it).", game=GAMES[game]), parent=self.window)
            folder = filedialog.askdirectory(parent=self.window, title=T("translations.original_folder",
                                                                         "The original {game} folder",
                                                                         game=GAMES[game]))
            if folder:
                exe = tstr.find_vanilla_exe([folder])
                if exe is None:
                    messagebox.showerror(T(TITLE), T("translations.no_exe", "That folder has no {file}.",
                                                     file=tstr.EXE_NAMES[0]), parent=self.window)
        if exe is None:
            return None
        self.entries_cache[game] = tstr.entries_for(exe.read_bytes())
        return self.entries_cache[game]

    # ---------------------------------------------------------------- making and editing
    def make(self) -> Path | None:
        game = self.game
        name = self.new_language.get()
        code = dict(tr.LANGUAGES).get(name, "")
        if self.new_language_box.current() == len(tr.LANGUAGES):         # the last row: Other language...
            name = (scroll_both.ask_string(T(TITLE), T("translations.own_name", "The language's own name (as its "
                                                     "speakers write it):"), parent=self.window) or "").strip()
            if not name:
                return None
            code = (scroll_both.ask_string(T(TITLE), T("translations.code", "Its language code (e.g. fr, tr, ja, "
                                                     "zh-Hans); leave empty if you do not know it:"),
                                           parent=self.window) or "").strip()
        if tfmt.contains_email(name) or tfmt.contains_email(code):
            messagebox.showerror(T(TITLE), tfmt.EMAIL_MESSAGE, parent=self.window)
            return None
        entries = self.entries(game)
        if entries is None:
            return None
        path = self.folder / tfmt.file_name(GAMES[game], name)
        if not path.exists():
            self.folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(tfmt.to_bytes(tfmt.new_file(game, entries, name, code or "und")))
        self.refresh()
        self.open_editor(path)
        return path

    def edit(self) -> None:
        item = self.selected()
        if item is None:
            messagebox.showinfo(T(TITLE), T("translations.choose_one", "Choose one translation in the list first."),
                                parent=self.window)
            return
        if item.shipped and not messagebox.askyesno(
                T(TITLE), T("translations.edit_copy", "This translation came with the patcher. Edit a copy of it as "
                            "your own?"), parent=self.window):
            return
        path = item.path
        if item.shipped:
            # Never the shipped file's bare name (fr.tsv): the copy is the player's own, listed with theirs.
            path = tr.own_copy_path(item, self.folder)
            if not path.exists():
                self.folder.mkdir(parents=True, exist_ok=True)
                path.write_bytes(item.path.read_bytes())
            self.refresh()
        self.open_editor(path)

    def open_editor(self, path: Path) -> TranslationEditor:
        """The editor for this file: one at a time, as each saves the whole file (two would undo each other's work)."""
        game = self.game
        self.editors = [e for e in self.editors if e.window.winfo_exists()]
        for editor in self.editors:
            if editor.path.resolve() == Path(path).resolve() and not editor.file.fatal:
                editor.window.deiconify()
                editor.window.lift()
                editor.window.focus_set()
                return editor
        editor = TranslationEditor(self.window, game, path, self.entries(game, ask=False),
                                   self.game_folders(game), on_save=self._saved)
        self.editors.append(editor)
        return editor

    def _saved(self, path: Path) -> None:
        """A file the game uses was edited: its copies in the game folders follow."""
        game = self.game
        chosen = tr.chosen_path(game, tr.load_choices(self.choices_path), self.folder)
        if chosen is not None and chosen.resolve() == path.resolve():
            info = tr.read_info(path, game)
            for copy in tr.game_copies(game, self.game_folders(game)):
                tr.write_choice(copy, game, path, info.language if info else "")
            # the chosen translation changed: windows opened from now on show its new words
            vf1_window_text.reload(tr.load_choices(self.choices_path), self.folder)

    # ---------------------------------------------------------------- adding, checking, exporting
    def add_dialog(self) -> None:
        names = filedialog.askopenfilenames(parent=self.window, title=T("translations.add_title",
                                                                        "Add translation file"),
                                            filetypes=((T("translations.file_type", "Translation files"), "*.txt"),
                                                       (T("translations.all_files", "All files"), "*.*")))
        if names:
            self.add_files([Path(n) for n in names])

    def add_files(self, paths: list[Path]) -> list[Path]:
        """Check each file and add it (the Add button and drag and drop both come here)."""
        added: list[Path] = []
        messages: list[str] = []
        for path in paths:
            game = self._game_of(path)
            if game is None:
                messages.append(T("translations.not_a_translation", "{file}: not a translation for Virtual "
                                  "Families (format 1).", file=path.name))
                continue
            try:
                target, report = tr.install_file(path, game, self.entries(game, ask=False), self.folder)
            except tr.TranslationProblem as exc:
                messages.append(f"{path.name}: {exc}")
                continue
            added.append(target)
            messages.append(T("translations.added", "{file}: added for {game} as {target}.\n{report}",
                              file=path.name, game=GAMES[game], target=target.name, report=report.summary()))
        if paths:
            self.refresh()
            messagebox.showinfo(T(TITLE), "\n\n".join(messages)[:6000], parent=self.window)
        return added

    @staticmethod
    def _game_of(path: Path) -> str | None:
        try:
            data = path.read_bytes() if path.stat().st_size <= tr.MAX_FILE else b""
        except OSError:
            return None
        parsed = tfmt.parse_bytes(data)
        title = parsed.game.strip()
        return next((g for g, t in GAMES.items() if t == title), None)

    def check(self) -> str:
        item = self.selected()
        if item is None:
            messagebox.showinfo(T(TITLE), T("translations.choose_one", "Choose one translation in the list first."),
                                parent=self.window)
            return ""
        parsed = tfmt.parse_bytes(item.path.read_bytes(), self.game)
        summary = tfmt.validate(parsed, self.entries(self.game, ask=False)).summary()
        summary += self.screen_report(parsed)
        messagebox.showinfo(T(TITLE), summary[:6000], parent=self.window)
        return summary

    def screen_report(self, parsed) -> str:
        """The lines wider than the screen in a game font, measured with the game's own letters, the patcher-made
        ones and the ones Windows draws (vf1_screen_edge.too_wide); "" without an original game folder."""
        import vf1_game_fonts as gf
        exe = tstr.find_vanilla_exe(list(self.game_folders(self.game)))
        if exe is None:
            return ""
        try:
            fonts = gf.Fonts(exe.parent)
        except Exception:
            return ""
        wide = []
        for row in parsed.rows:
            if row.translation:
                text = tfmt.evaluate(row.translation, sexes={"name": "f", "name2": "m"})
                for _line, width, name in se.too_wide(fonts, text):
                    wide.append(T("translations.wide_line", "{key}: {width} pixels in {font}", key=row.key,
                                  width=width, font=name))
        if not wide:
            return ""
        return ("\n\n" + T("translations.too_wide", "{count} line(s) are wider than the game's screen ({screen} "
                           "pixels); the game moves each to the screen's edge or cuts it with \"…\" (Wrap to fit in "
                           "Edit... breaks them):", count=len(wide), screen=se.SCREEN_W)
                + "\n" + "\n".join(wide[:30]))

    def export(self) -> list[Path]:
        """Export...: a copy of each selected translation, one file each. One selected: saved where and as
        the player says; several: into a folder the player chooses, each under its own name."""
        items = self.selected_items()
        if not items and not self.listbox.curselection() and len(self.items) == 1:
            items = list(self.items)
        if not items:
            messagebox.showinfo(T(TITLE), T("translations.choose_export", "Choose the translations to export in "
                                            "the list first (\"English (original)\" is part of the game, not a "
                                            "file)."), parent=self.window)
            return []
        if len(items) == 1:
            name = filedialog.asksaveasfilename(parent=self.window, title=T("translations.export_title",
                                                                            "Export translation"),
                                                initialfile=items[0].path.name, defaultextension=".txt",
                                                filetypes=((T("translations.file_type", "Translation files"),
                                                            "*.txt"),))
            return [tr.export_file(items[0].path, Path(name))] if name else []
        folder = filedialog.askdirectory(parent=self.window, title=T("translations.export_to",
                                                                     "Export {count} translations to",
                                                                     count=len(items)))
        if not folder:
            return []
        targets: list[Path] = []
        for item in items:
            target = Path(folder) / item.path.name
            number = 2
            while target in targets:                # a shipped file and the player's copy share a name
                target = Path(folder) / f"{item.path.stem} ({number}){item.path.suffix}"
                number += 1
            targets.append(target)
        existing = [t for t in targets if t.exists()]
        if existing and not messagebox.askyesno(
                T(TITLE), T("translations.already_there", "These files are already there:\n\n{files}\n\nReplace "
                            "them? (No skips them.)", files="\n".join(t.name for t in existing)), default="no",
                parent=self.window):
            pairs = [(i, t) for i, t in zip(items, targets) if t not in existing]
        else:
            pairs = list(zip(items, targets))
        written: list[Path] = []
        problems: list[str] = []
        for item, target in pairs:
            try:
                written.append(tr.export_file(item.path, target))
            except OSError as exc:
                problems.append(f"{item.path.name}: {exc.strerror or exc}")
        message = T("translations.exported", "Exported {count} translation(s) to {folder}.", count=len(written),
                    folder=folder)
        if problems:
            message += "\n\n" + T("translations.not_exported", "Not exported:") + "\n" + "\n".join(problems)
        messagebox.showinfo(T(TITLE), message, parent=self.window)
        return written

    # ---------------------------------------------------------------- deleting
    def delete_prompt(self, items: list[tr.Installed], english: bool, chosen: Path | None) -> str:
        """The one Yes/No question Delete... asks: every file, and what happens."""
        lines = [T("translations.delete_question", "Delete {count: one=this translation | other=these {count} "
                   "translations}? The files go to the Windows Recycle Bin, so you can restore them from there.",
                   count=len(items)), ""]
        for item in items:
            lines.append("    " + self.row_text(item))
        notes: list[str] = []
        if any(item.shipped for item in items):
            notes.append(T("translations.comes_back", "A translation that came with the patcher comes back with the "
                           "next patcher update."))
        notes.append(T("translations.download_again", "Any translation on the patcher's GitHub page can also be "
                       "downloaded again with Download from GitHub...."))
        active = next((i for i in items if chosen is not None and i.path.resolve() == chosen.resolve()), None)
        if active is not None:
            notes.append(T("translations.deleting_chosen", "{language} is the language in the game now: the game "
                           "goes back to {english} from its next start.", language=active.label, english=T(ENGLISH)))
        if english:
            notes.append(T("translations.english_skipped", "{english} is part of the game and cannot be deleted: it "
                           "is skipped.", english=T(ENGLISH)))
        return "\n".join(lines + ([""] + notes if notes else []))

    def delete(self) -> list[Path]:
        """Delete...: the selected translations to the Recycle Bin after one Yes/No (No by default; No does
        nothing). English (original) is skipped. When the Recycle Bin fails, nothing is deleted. Deleting the
        language the game uses chooses English, exactly as choosing it in the box does."""
        items = self.selected_items()
        english = self.english_selected()
        if not items:
            messagebox.showinfo(T(TITLE), T("translations.english_not_deleted", "{english} is part of the game and "
                                            "cannot be deleted.", english=T(ENGLISH)) if english else
                                T("translations.choose_delete", "Choose the translations to delete in the list "
                                  "first."), parent=self.window)
            return []
        game = self.game
        chosen = tr.chosen_path(game, tr.load_choices(self.choices_path), self.folder)
        if not messagebox.askyesno(T("translations.delete_title", "Delete translations"),
                                   self.delete_prompt(items, english, chosen), default="no",
                                   icon="warning", parent=self.window):
            return []
        paths = [item.path for item in items]
        try:
            tr.recycle(paths)
        except OSError as exc:
            messagebox.showerror(T(TITLE), T("translations.nothing_deleted", "Nothing was deleted: {error}",
                                             error=exc), parent=self.window)
            self.refresh()
            return []
        gone = {p.resolve() for p in paths}
        for editor in [e for e in self.editors if e.path.resolve() in gone]:
            editor.discard()                        # an open editor must not save the file back
            self.editors.remove(editor)
        self.refresh()
        if chosen is not None and chosen.resolve() in gone:
            self.language_box.current(0)            # English (original)
            self.choose()
        return paths

    def download(self) -> "DownloadDialog":
        """Download from GitHub...: the public translations folder's files, to pick and install."""
        return DownloadDialog(self.window, self.folder, on_installed=self.refresh, log=self.log)

    def open_folder(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.Popen(["explorer", str(self.folder)])
        except OSError:
            pass

    # ---------------------------------------------------------------- sharing
    def share(self) -> str | None:
        """Share on GitHub...: the owner's Yes/No first (No does nothing), the credit name typed by the
        player, then the file exported, shown in its folder, and GitHub's form opened."""
        if not messagebox.askyesno(T("translations.share_title", "Share on GitHub"), tr.SHARE_CONFIRMATION,
                                   default="no", icon="warning", parent=self.window):
            return None
        item = self.selected()
        if item is None:
            messagebox.showinfo(T(TITLE), T("translations.choose_share", "Choose your translation in the list first, "
                                            "then press Share on GitHub... again."), parent=self.window)
            return None
        name = CreditDialog(self.window).result
        if name is None:
            return None
        try:
            name = tr.check_credit_name(name)
        except tr.TranslationProblem as exc:
            messagebox.showerror(T(TITLE), str(exc), parent=self.window)
            return None
        game = self.game
        parsed = tfmt.parse_bytes(item.path.read_bytes(), game)
        report = tfmt.validate(parsed, self.entries(game, ask=False))
        if not report.usable:
            messagebox.showerror(T(TITLE), T("translations.cannot_share", "This file cannot be shared:\n\n{report}",
                                             report=report.summary()[:4000]), parent=self.window)
            return None
        shared = self.folder / "Shared"
        shared.mkdir(parents=True, exist_ok=True)
        target = shared / item.path.name
        tr.export_file(item.path, target)
        tr.set_credit(target, name)
        url = tr.issue_url(game, item.language or item.path.stem.split(" - ", 1)[-1], report.coverage)
        self._show_in_folder(target)
        webbrowser.open(url)
        messagebox.showinfo(T(TITLE), T("translations.shared", "{file} is ready in its folder (now open). On the "
                                        "GitHub page that opened, drag the file into the form and press Submit.",
                                        file=target.name), parent=self.window)
        return url

    @staticmethod
    def _show_in_folder(path: Path) -> None:
        try:
            subprocess.Popen(["explorer", "/select,", str(path)])
        except OSError:
            pass

    # ---------------------------------------------------------------- the rest
    def show_guide(self) -> tk.Toplevel:
        window = tk.Toplevel(self.window)
        window.title(T("translations.guide_title", "How to use: Translations"))
        frame = scroll_both.scroll_window(window, padding=16)  # both bars, resizable (the owner, 2026-12-12)
        ttk.Label(frame, text=T(HELP[0]), font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        # every line as it is (its {he/she} and {name: ...} are examples, never filled), the last with the share words
        lines = [T(line) for line in HELP[1][:-1]]
        lines.append(T(HELP_SHARE, invite=T(tr.SHARE_INVITE), how=T(tr.SHARE_HOW), url=tr.SIGNUP_URL,
                       email_message=tfmt.EMAIL_MESSAGE))
        for line in lines:
            ttk.Label(frame, text=line, wraplength=520, justify="left").pack(anchor="w", pady=(0, 6))
        link = tk.Label(frame, text=T("translations.create_account", "Create a GitHub account: {url}",
                                      url=tr.SIGNUP_URL), foreground="#0057c2", cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda _e: webbrowser.open(tr.SIGNUP_URL))
        ttk.Button(frame, text=T("translations.close", "Close"), command=window.destroy).pack(anchor="e", pady=(8, 0))
        return window

    def close(self) -> None:
        for editor in self.editors:
            editor.save()
        self.drop.remove()
        self.window.destroy()


def _read(folder: Path, http) -> tuple[list, str, list]:
    """The translations on GitHub, "" (or [] and what went wrong) and the files left out as not scanned clean
    (name, reason). Called on a worker thread: no Tk here."""
    hidden: list = []
    try:
        return ghub.list_remote(folder, http, hidden=hidden), "", hidden
    except ghub.GitHubError as exc:
        return [], str(exc), hidden


class DownloadDialog:
    """Download from GitHub...: the translations in the patcher's GitHub repository's public translations/ folder
    (vf1_translations_github): language, credit, last change and status; several at once (click, Ctrl+click,
    Shift+click, Select All); Download checks each as data before it is installed. Only files the repository's
    workflow recorded as scanned clean are listed (as in the Virtual Villagers patcher); each file left out, with
    the reason, goes to `log` (the patcher's Run Log), as does each refused download. The list is read in the background; `http` is the
    downloader (tests pass a stand-in) and `background` False reads it at once."""

    COLUMNS = (("language", W("translations.column_language", "Language"), 200),
               ("credit", W("translations.column_credit", "Credit"), 150),
               ("changed", W("translations.column_changed", "Last changed"), 100),
               ("status", W("translations.column_status", "Status"), 130))

    def __init__(self, master, folder: Path, on_installed=None, http=None, background: bool = True,
                 log=None) -> None:
        self.folder = folder
        self.on_installed = on_installed
        self.http = http or ghub.fetch
        self.log = log
        self._logged: set[str] = set()
        self.remotes: list[ghub.Remote] = []
        win = self.window = tk.Toplevel(master)
        win.title(T("translations.download_title", "Download from GitHub"))
        win.geometry("660x420")
        # The window's page, both scroll bars always shown, and resizable (the owner, 2026-12-12); the list has its own.
        frame = window_page(win, padding=12)
        scroll_both.always_resizable(win)
        ttk.Label(frame, text=T("translations.download_intro", "Translations in the public translations folder on "
                                "the patcher's GitHub page. Select one or more (Ctrl+click, Shift+click) and press "
                                "Download. No account is needed and nothing about you is sent."),
                  wraplength=620).pack(anchor="w")
        # Asks for a few rows: the list fills what the window has left, so the buttons under it stay in view.
        holder, self.tree = scroll_both.scrolled(frame, ttk.Treeview, columns=[c for c, _t, _w in self.COLUMNS],
                                                 show="headings", selectmode="extended", height=6)
        for column, title, width in self.COLUMNS:
            self.tree.heading(column, text=T(title))
            self.tree.column(column, width=width, anchor="w")
        holder.pack(fill="both", expand=True, pady=(8, 0))
        self.status = tk.StringVar(master=win, value=T("translations.reading_list", "Reading the list from GitHub..."))
        ttk.Label(frame, textvariable=self.status, wraplength=620, foreground="#245a9a").pack(anchor="w", pady=(6, 0))
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text=T("translations.select_all", "Select All"), command=self.select_all).pack(side="left")
        self.download_button = ttk.Button(row, text=T("translations.download_button", "Download"),
                                          command=self.download)
        self.download_button.pack(side="left", padx=(8, 0))
        ttk.Button(row, text=T("translations.close", "Close"), command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda _e: win.destroy())
        if background:
            # The worker thread never touches Tk and holds nothing of the window: with no main loop to take a Tk
            # call it would wait for one, and a window freed on it makes Tcl abort the patcher. It leaves the list
            # in `box`, which the window looks at (_show_when_read).
            box: list = []
            folder, http = self.folder, self.http
            threading.Thread(target=lambda: box.append(_read(folder, http)), daemon=True).start()
            self._poll_job = self.window.after(self.POLL_MS, lambda: self._show_when_read(box))
            self.window.bind("<Destroy>", self._stop_polling, add="+")
        else:
            self.show(*self._read())

    POLL_MS = 100

    def _read(self) -> tuple[list, str, list]:
        return _read(self.folder, self.http)

    def _show_when_read(self, box: list) -> None:
        """On the main thread: the list shown once the worker has read it (nothing if the dialog was closed)."""
        self._poll_job = None
        try:
            if not self.window.winfo_exists():
                return
            if box:
                self.show(*box[0])
            else:
                self._poll_job = self.window.after(self.POLL_MS, lambda: self._show_when_read(box))
        except tk.TclError:
            pass                                    # the dialog was closed meanwhile

    def _stop_polling(self, event=None) -> None:
        """The dialog closed while the list was being read: its next look is cancelled. An after() left on a closed
        window runs a command Tk has already deleted: a Tcl background error ("invalid command name")."""
        if event is not None and event.widget is not self.window:
            return                                  # one of its widgets, not the dialog
        job, self._poll_job = self.__dict__.get("_poll_job"), None
        if job is not None:
            with contextlib.suppress(tk.TclError):
                self.window.after_cancel(job)

    def _log(self, line: str) -> None:
        """A line in the patcher's Run Log, once per dialog."""
        if self.log is not None and line not in self._logged:
            self._logged.add(line)
            self.log(line + "\n")

    def show(self, remotes: list, problem: str = "", hidden=()) -> None:
        self.remotes = list(remotes)
        for name, why in hidden:                    # not listed (not recorded as scanned clean): the Run Log says why
            self._log(T("translations.log_not_offered", "Download from GitHub: {file} is not offered: {problem}",
                        file=name, problem=why))
        self.tree.delete(*self.tree.get_children())
        for n, (remote, label) in enumerate(zip(self.remotes, ghub.labels(self.remotes))):
            status = remote.problem and T("translations.remote_problem", "Cannot be used: {problem}",
                                          problem=remote.problem) or T(remote.status)
            self.tree.insert("", "end", iid=str(n), values=(label, remote.translator, remote.changed or "?", status))
        if problem:
            self.status.set(problem)
            self._log(T("translations.log_nothing_offered", "Download from GitHub: nothing is offered: {problem}",
                        problem=problem))
        elif not self.remotes:
            self.status.set(T("translations.none_on_github", "There are no translations on GitHub yet."))
        else:
            updates = sum(1 for r in self.remotes if r.status == ghub.UPDATE)
            if updates:
                self.status.set(T("translations.on_github_updates", "{count} translation(s) on GitHub, {updates} with "
                                  "an update.", count=len(self.remotes), updates=updates))
            else:
                self.status.set(T("translations.on_github", "{count} translation(s) on GitHub.",
                                  count=len(self.remotes)))

    def select_all(self) -> None:
        self.tree.selection_set(self.tree.get_children())

    def selected(self) -> list:
        return [self.remotes[int(iid)] for iid in self.tree.selection()]

    def download(self) -> list:
        chosen = [r for r in self.selected() if not r.problem]
        if not chosen:
            self.status.set(T("translations.select_to_download", "Select the translations to download first."))
            return []
        results = ghub.install(chosen, self.folder, self.http)
        done = [r for r, path, _p in results if path is not None]
        failed = [f"{r.name}: {p}" for r, path, p in results if path is None]
        for r, path, p in results:
            if path is None:
                self._log(T("translations.log_refused", "Download from GitHub: {file} was not downloaded: {problem}",
                            file=r.name, problem=p))
        self.show(self.remotes)
        message = T("translations.downloaded", "Downloaded {count} translation(s); choose one under \"Language in "
                    "the game\".", count=len(done))
        if failed:
            message += " " + T("translations.not_downloaded", "Not downloaded: {files}", files="; ".join(failed))
        self.status.set(message)
        if done and self.on_installed is not None:
            self.on_installed()
        return done


class CreditDialog:
    """The credit name: typed by the player, required, never filled in (not from git, Windows,
    GitHub or a save). result is the typed text, or None when cancelled."""

    test_answer = None          # tests only: a function that types into the dialog instead of the player

    def __init__(self, master) -> None:
        self.result: str | None = None
        win = self.window = tk.Toplevel(master)
        win.title(T("translations.credit_title", "Credit name"))
        win.transient(master)
        frame = scroll_both.scroll_window(win, padding=14)     # both bars, resizable (the owner, 2026-12-12)
        ttk.Label(frame, text=T("translations.credit_label", "Credit name (required):"),
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.var = tk.StringVar(master=win, value="")
        self.entry = ttk.Entry(frame, textvariable=self.var, width=40)
        self.entry.pack(anchor="w", pady=(4, 4))
        ttk.Label(frame, text=T(tr.CREDIT_HINT_LINE, email_message=tfmt.EMAIL_MESSAGE), wraplength=420,
                  foreground="#a33").pack(anchor="w")
        self.error = tk.StringVar(master=win, value="")
        ttk.Label(frame, textvariable=self.error, foreground="#c00", wraplength=420).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(anchor="e", pady=(8, 0))
        ttk.Button(row, text=T("translations.ok", "OK"), command=self.ok).pack(side="left")
        ttk.Button(row, text=T("translations.cancel", "Cancel"), command=win.destroy).pack(side="left", padx=(8, 0))
        win.bind("<Return>", lambda _e: self.ok())
        win.bind("<Escape>", lambda _e: win.destroy())
        self.entry.focus_set()
        if CreditDialog.test_answer is not None:
            CreditDialog.test_answer(self)
        else:
            win.grab_set()
            master.wait_window(win)

    def ok(self) -> None:
        try:
            self.result = tr.check_credit_name(self.var.get())
        except tr.TranslationProblem as exc:
            self.error.set(str(exc))
            return
        self.window.destroy()


# --------------------------------------------------------------------------- the editor

PLACEHOLDER_RE = re.compile(tfmt.CONVERSION_RE.pattern + r"|\{[^{}]*\}")
PREVIEW_COLOUR = 0xFFFFFFFF


class TranslationEditor:
    STATUS = {"new": W("translations.status_new", "untranslated"), "done": W("translations.status_done", "translated"),
              "error": W("translations.status_error", "check it"),
              "changed": W("translations.status_changed", "English changed"),
              "old": W("translations.status_old", "not in this version")}

    def __init__(self, master, game: str, path: Path, entries: list[tfmt.Entry] | None, folders: list[str],
                 on_save=None) -> None:
        self.game, self.path, self.on_save = game, Path(path), on_save
        self.entries = {e.key: e for e in (entries or [])}
        self.dirty = False
        self._after = None
        self.fonts = None
        self.game_fonts = None
        self.font_folder = None
        self.file = tfmt.parse_bytes(self.path.read_bytes(), game)
        # Each line as it is in the file: what stays there while the line typed holds an email address (save).
        self.on_disk = {id(row): row.translation for row in self.file.rows
                        if not tfmt.contains_email(row.translation)}
        self.update_note = ""
        if entries and not self.file.fatal:
            report = tfmt.update_to_inventory(self.file, entries)
            if report.added or report.changed:
                self.update_note = T("translations.update_note", "{added} new line(s) and {changed} with changed "
                                     "English since this file was made are marked untranslated.",
                                     added=len(report.added), changed=len(report.changed))
                self.dirty = True
        self.bases = {tfmt.base_key(k) for k in self.entries}
        self.font_candidates = folders

        win = self.window = tk.Toplevel(master)
        win.title(T("translations.editor_title", "Translation editor - {file}", file=self.path.name))
        win.geometry("1100x780")
        win.minsize(820, 560)
        # The window's page, both scroll bars always shown (the owner, 2026-12-12); the table and boxes have theirs.
        frame = window_page(win, padding=8)
        if self.file.fatal:
            ttk.Label(frame, text=T("translations.cannot_edit", "This file cannot be edited here: {problem}",
                                    problem=self.file.fatal), foreground="#c00", wraplength=900).pack(anchor="w")
            return

        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Label(top, text=T("translations.search", "Search:")).pack(side="left")
        self.search = tk.StringVar(master=win, value="")
        entry = ttk.Entry(top, textvariable=self.search, width=30)
        entry.pack(side="left", padx=(4, 12))
        self.search.trace_add("write", lambda *_a: self.fill())
        self.untranslated_only = tk.BooleanVar(master=win, value=False)
        ttk.Checkbutton(top, text=T("translations.untranslated_only", "Show untranslated only"),
                        variable=self.untranslated_only,
                        command=self.fill).pack(side="left")
        self.progress = tk.StringVar(master=win, value="")
        ttk.Label(top, textvariable=self.progress, font=("Segoe UI", 10, "bold")).pack(side="right")
        if self.update_note:
            ttk.Label(frame, text=self.update_note, foreground="#245a9a").pack(anchor="w")

        panes = ttk.PanedWindow(frame, orient="vertical")
        panes.pack(fill="both", expand=True, pady=(6, 0))
        table = ttk.Frame(panes)
        self.tree = ttk.Treeview(table, columns=("status", "english", "translation"), show="headings",
                                 selectmode="browse")
        for column, text, width in (("status", T("translations.column_status", "Status"), 120),
                                    ("english", T("translations.column_english", "English"), 440),
                                    ("translation", T("translations.column_translation", "Translation"), 440)):
            self.tree.heading(column, text=text)
            self.tree.column(column, width=width, stretch=column != "status")
        scroll_both.bars(self.tree, table)              # both bars, always shown
        self.tree.tag_configure("error", foreground="#c00")
        self.tree.tag_configure("changed", foreground="#a60")
        self.tree.tag_configure("old", foreground="#888")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.show_row())
        panes.add(table, weight=3)

        edit = ttk.Frame(panes)
        self.notes = tk.StringVar(master=win, value="")
        ttk.Label(edit, textvariable=self.notes, foreground="#555", wraplength=1000).pack(anchor="w")
        ttk.Label(edit, text=T("translations.english_label", "English:")).pack(anchor="w")
        holder, self.english_text = scroll_both.scrolled(edit, tk.Text, height=4, wrap="word", background="#f3f3f3")
        holder.pack(fill="x")
        ttk.Label(edit, text=T("translations.translation_label", "Translation:")).pack(anchor="w", pady=(4, 0))
        holder, self.translation_text = scroll_both.scrolled(edit, tk.Text, height=5, wrap="word", undo=True)
        holder.pack(fill="x")
        for widget in (self.english_text, self.translation_text):
            widget.tag_configure("placeholder", foreground="#0057c2", background="#e6efff")
        self.translation_text.bind("<KeyRelease>", lambda _e: self.changed())
        self.translation_text.bind("<<Paste>>", lambda _e: self.window.after(1, self.changed))
        tools = ttk.Frame(edit)
        tools.pack(fill="x", pady=(4, 0))
        ttk.Button(tools, text=T("translations.copy_english", "Copy English"), command=self.copy_english).pack(
            side="left")
        self.wrap_button = ttk.Button(tools, text=T("translations.wrap_to_fit", "Wrap to fit"),
                                      command=self.wrap_to_fit, state="disabled")
        self.wrap_button.pack(side="left", padx=(8, 0))
        self.insert_row = ttk.Frame(tools)
        self.insert_row.pack(side="left", padx=(12, 0))
        self.message = tk.StringVar(master=win, value="")
        self.message_label = ttk.Label(edit, textvariable=self.message, wraplength=1000)
        self.message_label.pack(anchor="w", pady=(4, 0))
        self.preview_note = tk.StringVar(master=win, value="")
        ttk.Label(edit, textvariable=self.preview_note, foreground="#555").pack(anchor="w")
        self.preview = tk.Label(edit, background="#18284a")
        self.preview.pack(anchor="w", pady=(2, 0))
        panes.add(edit, weight=2)

        bottom = ttk.Frame(frame)
        bottom.pack(fill="x", pady=(6, 0))
        self.saved = tk.StringVar(master=win, value=T("translations.saved_automatically", "Saved automatically."))
        ttk.Label(bottom, textvariable=self.saved, foreground="#555").pack(side="left")
        ttk.Button(bottom, text=T("translations.close", "Close"), command=self.close).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", self.close)

        self.current: tfmt.Row | None = None
        self.fill()
        if self.dirty:
            self.save()

    # ---------------------------------------------------------------- rows
    def status(self, row: tfmt.Row) -> str:
        if self.entries and row.key not in self.entries:
            return "changed" if tfmt.base_key(row.key) in self.bases else "old"
        if not row.translation:
            return "new"
        entry = self.entries.get(row.key)
        is_format = entry.is_format if entry else tfmt.format_of(row.key)
        errors, _w = tfmt.check_translation(row.english, row.translation, self.file.code, is_format=is_format)
        if errors or (entry and entry.max_length and tfmt.too_long(row.translation, entry.max_length, entry.wide,
                                                                    entry.english, entry.is_format)) \
                or (entry and entry.items and tfmt.items_problem(entry.english, row.translation)):
            return "error"
        return "done"

    def fill(self) -> None:
        if not hasattr(self, "tree"):
            return
        query = self.search.get().casefold()
        self.tree.delete(*self.tree.get_children())
        self.visible: dict[str, tfmt.Row] = {}
        for n, row in enumerate(self.file.rows):
            status = self.status(row)
            if self.untranslated_only.get() and status not in ("new", "error"):
                continue
            if query and query not in row.english.casefold() and query not in row.translation.casefold() \
                    and query not in row.key.casefold():
                continue
            iid = f"r{n}"
            self.visible[iid] = row
            self.tree.insert("", "end", iid=iid, values=(T(self.STATUS[status]), _one_line(row.english),
                                                         _one_line(row.translation)), tags=(status,))
        self.update_progress()

    def update_progress(self) -> None:
        rows = [r for r in self.file.rows if not self.entries or r.key in self.entries]
        done = sum(1 for r in rows if self.status(r) == "done")
        percent = 100.0 * done / len(rows) if rows else 0.0
        self.progress.set(T("translations.progress", "{done} of {total} lines translated ({percent}%)", done=done,
                            total=len(rows), percent=f"{percent:.0f}"))

    def show_row(self) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        self.current = self.visible.get(selection[0])
        if self.current is None:
            return
        row = self.current
        entry = self.entries.get(row.key)
        notes = row.notes or (entry.notes if entry else "")
        self.notes.set(f"{row.key}   {notes}")
        for widget, text in ((self.english_text, row.english), (self.translation_text, row.translation)):
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", text)
            self._mark(widget)
        self.english_text.configure(state="disabled")
        for child in self.insert_row.winfo_children():
            child.destroy()
        template = tfmt.parse_template(row.english)
        entry = self.entries.get(row.key)
        template.conversions = list(tfmt.english_source(
            row.english, entry.is_format if entry else tfmt.format_of(row.key)).conversions)
        tokens = [c.text for c in template.conversions] + ["{" + v + "}" for v in sorted(template.variables)]
        for token in tokens:
            ttk.Button(self.insert_row, text=T("translations.insert_token", "Insert {token}", token=token),
                       command=lambda t=token: self.insert(t)).pack(side="left", padx=(0, 4))
        if template.variables or template.selects:
            ttk.Button(self.insert_row, text=T("translations.insert_il_elle", "Insert {il/elle}"),
                       command=lambda: self.insert("{il/elle}")).pack(side="left", padx=(0, 4))
            ttk.Button(self.insert_row, text=T("translations.insert_person", "Insert a person choice"),
                       command=lambda: self.insert("{name: m=... | f=...}")).pack(side="left", padx=(0, 4))
        numbers = [n for n, c in enumerate(template.conversions, 1) if c.is_number]
        if numbers:
            snippet = f"{{%{numbers[0]}: one=... | other=...}}"
            ttk.Button(self.insert_row, text=T("translations.insert_number", "Insert a number choice"),
                       command=lambda s=snippet: self.insert(s)).pack(side="left", padx=(0, 4))
        self.validate()
        self.schedule_preview()

    def _mark(self, widget: tk.Text) -> None:
        widget.tag_remove("placeholder", "1.0", "end")
        text = widget.get("1.0", "end-1c")
        row = getattr(self, "current", None)
        source = None
        if row is not None:
            entry = self.entries.get(row.key)
            source = tfmt.english_source(row.english, entry.is_format if entry else tfmt.format_of(row.key))
        for match in PLACEHOLDER_RE.finditer(text):
            # a '%' is a placeholder only when it is one of the English's own ("50 % de" is plain text)
            if match.group(0).startswith("%") and source is not None and source.token_at(text, match.start()) is None:
                continue
            widget.tag_add("placeholder", f"1.0+{match.start()}c", f"1.0+{match.end()}c")

    def insert(self, token: str) -> None:
        self.translation_text.insert("insert", token)
        self.changed()

    def wrap_to_fit(self) -> None:
        """Breaks every line of the translation that is wider than the screen in a game font (vf1_screen_edge)."""
        if self.current is None or self.game_font() is None:
            return
        text = self.translation_text.get("1.0", "end-1c")
        fitted = se.wrap_to_fit(self.game_fonts, text)
        if fitted != text:
            self.translation_text.delete("1.0", "end")
            self.translation_text.insert("1.0", fitted)
            self.changed()

    def copy_english(self) -> None:
        if self.current is None:
            return
        self.translation_text.delete("1.0", "end")
        self.translation_text.insert("1.0", self.current.english)
        self.changed()

    def changed(self) -> None:
        if self.current is None:
            return
        text = self.translation_text.get("1.0", "end-1c")
        if text == self.current.translation:
            return
        self.current.translation = text
        self._mark(self.translation_text)
        status = self.status(self.current)
        iid = next((i for i, r in self.visible.items() if r is self.current), None)
        if iid is not None:
            self.tree.item(iid, values=(T(self.STATUS[status]), _one_line(self.current.english), _one_line(text)),
                           tags=(status,))
        self.validate()
        self.update_progress()
        self.dirty = True
        self.saved.set(T("translations.unsaved", "Unsaved changes..."))
        if self._after is not None:
            self.window.after_cancel(self._after)
        self._after = self.window.after(AUTOSAVE_MS, self.save)
        self.schedule_preview()

    def validate(self) -> list[str]:
        row = self.current
        if row is None:
            return []
        entry = self.entries.get(row.key)
        is_format = entry.is_format if entry else tfmt.format_of(row.key)
        errors, warnings = tfmt.check_translation(row.english, row.translation, self.file.code, is_format=is_format)
        if row.translation and entry and entry.max_length and tfmt.too_long(row.translation, entry.max_length, entry.wide,
                                                                            entry.english, entry.is_format):
            errors.append(tfmt.too_long_message(entry.max_length))
        if row.translation and entry and entry.items and tfmt.items_problem(entry.english, row.translation):
            errors.append(tfmt.ITEMS_MESSAGE)
        if tfmt.contains_email(row.translation):
            errors.append(tfmt.EMAIL_MESSAGE)
        if any(ord(c) > 0xFF and c not in "€‚ƒ„…†‡ˆ‰Š‹Œ"
               "Ž‘’“”•–—˜™š›œžŸ"
               for c in row.translation):
            warnings.append(T("translations.outside_latin1", "some letters are outside Latin-1: the game shows them "
                              "with the patcher's Unicode font setting on, and as ? without it"))
        if errors:
            self.message.set(T("translations.shows_english", "This line will show English: {problems}",
                               problems="; ".join(errors)))
            self.message_label.configure(foreground="#c00")
        elif warnings:
            self.message.set(T("translations.note", "Note: {notes}", notes="; ".join(warnings)))
            self.message_label.configure(foreground="#a60")
        else:
            self.message.set(T("translations.line_ok", "OK") if row.translation else
                             T("translations.not_translated_yet", "Not translated yet (the game shows the English)."))
            self.message_label.configure(foreground="#2a7a2a")
        return errors

    # ---------------------------------------------------------------- the preview
    def schedule_preview(self) -> None:
        self.window.after(150, self.render_preview)

    def render_preview(self) -> None:
        row = self.current
        if row is None or not self.window.winfo_exists():
            return
        try:
            font = self.game_font()
            if font is None:
                self.preview_note.set(T("translations.no_fonts", "Preview: no original Virtual Families folder with "
                                        "its fonts was found."))
                return
            sample = {"name": "Zoë", "name2": "Tom"}
            text = tfmt.evaluate(row.translation or row.english, sexes={"name": "f", "name2": "m"})
            for var, value in sample.items():
                text = text.replace("{" + var + "}", value)
            image = font.render(text, PREVIEW_COLOUR)
            english = font.render(tfmt.evaluate(row.english), PREVIEW_COLOUR)
            self._photo = image.photo(tk, self.window, max_side=1000)
            self.preview.configure(image=self._photo)
            note = T("translations.preview_in", "Preview in the game's {font} (as said by Zoë)", font=font.name)
            if row.translation and image.width > english.width * 1.2 + 8:
                note += " -- " + T("translations.preview_wider", "wider than the English ({width} vs {english_width} "
                                   "pixels): it may not fit its space.", width=image.width,
                                   english_width=english.width)
            wide = se.too_wide(self.game_fonts, text) if row.translation else []
            if wide:
                _line, width, name = max(wide, key=lambda w: w[1])
                note += " -- " + T("translations.preview_too_wide", "a line is {width} pixels wide in the game's "
                                   "{font}; the screen is {screen}: the game moves it to the screen's edge or cuts it "
                                   "with \"…\". Wrap to fit breaks it into lines.", width=width, font=name,
                                   screen=se.SCREEN_W)
            self.wrap_button.configure(state="normal" if wide else "disabled")
            self.preview_note.set(note)
        except Exception as exc:  # the preview never stops the editor
            self.preview_note.set(T("translations.preview_unavailable", "Preview unavailable ({error}).",
                                    error=exc.__class__.__name__))

    def game_font(self):
        """The game's own SegoeUiBold18 (vf1_game_fonts, the in-game font of most text), from an original game
        folder the patcher knows; None when there is none."""
        if self.fonts is None:
            self.fonts = []
            import vf1_game_fonts as gf
            for folder in self.font_candidates:
                try:
                    if folder and (Path(folder) / gf.EXE_NAME).is_file():
                        self.game_fonts = gf.Fonts(Path(folder))
                        self.fonts = [self.game_fonts.font("SegoeUiBold18")]
                        break
                except Exception:
                    continue
        return self.fonts[0] if self.fonts else None

    # ---------------------------------------------------------------- saving
    def file_bytes(self) -> bytes:
        """The file as it is saved: a line that holds an email address goes in as it was before (never the address),
        and stays as typed in the editor."""
        typed = [(row, row.translation) for row in self.file.rows if tfmt.contains_email(row.translation)]
        try:
            for row, _text in typed:
                row.translation = self.on_disk.get(id(row), "")
            return tfmt.to_bytes(self.file)
        finally:
            for row, text in typed:
                row.translation = text

    def save(self) -> None:
        if self.file.fatal or not self.dirty:
            return
        self._after = None
        try:
            self.path.write_bytes(self.file_bytes())
            held = 0
            for row in self.file.rows:
                if tfmt.contains_email(row.translation):
                    held += 1
                else:
                    self.on_disk[id(row)] = row.translation
            self.dirty = held > 0
            if hasattr(self, "saved"):
                self.saved.set(T("translations.saved_but_email", "Saved {file}, but not {count} line(s) with an email "
                                 "address.", file=self.path.name, count=held) if held else
                               T("translations.saved_file", "Saved {file}.", file=self.path.name))
            if self.on_save:
                self.on_save(self.path)
        except OSError as exc:
            if hasattr(self, "saved"):
                self.saved.set(T("translations.not_saved", "Could not save: {error}", error=exc.strerror or exc))

    def close(self) -> None:
        self.save()
        if any(tfmt.contains_email(row.translation) for row in self.file.rows) and not messagebox.askokcancel(
                T(TITLE), T("translations.close_with_email", "A line with an email address was not saved.\n\n"
                            "{email_message}\n\nClose without saving that line?", email_message=tfmt.EMAIL_MESSAGE),
                default="cancel", parent=self.window):
            return
        self.window.destroy()

    def discard(self) -> None:
        """Its file was deleted: close without saving (saving would bring the file back)."""
        self.dirty = False
        if self._after is not None:
            try:
                self.window.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        if self.window.winfo_exists():
            self.window.destroy()


def open_window(master, folders: list, log=None) -> TranslationsWindow:
    """The window, for the game folders the patcher knows (the original and the modded copies). `log` writes a
    line in the patcher's Run Log (Download from GitHub... says there why a file is not offered or was refused)."""
    return TranslationsWindow(master, GAME, {GAME: list(folders)}, log=log)
