"""The Picture Maker's "My pictures" tab (vf1_my_pictures does the work): pick one of the game's pictures, make
yours for it -- from a picture file, from text in the game's own fonts, or from the picture shown on another tab
-- see it beside the game's, keep it, and put your pictures into a modded game folder (or the game's back).

The game folder is the one at the top of the Picture Maker. Your kept pictures live in the patcher's own
"My Pictures" folder; the game folder only changes when you press "Put my pictures in this game folder" or "Put
the game's pictures back", and only a modded copy made by this patcher.
"""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, ttk

import vf1_my_pictures as mp
import vf1_picture_image as pi
from vf1_window_text import T, W

TAB_TITLE = W("my_pictures.tab_title", "My pictures")
SOURCES = (("file", W("my_pictures.source_file", "A picture file")),
           ("text", W("my_pictures.source_text", "Text in the game's font")),
           ("tab", W("my_pictures.source_tab", "The picture on another tab")))
# The Picture Maker's other tabs (their names there: vf1_picture_maker), told apart by their place in the list.
OTHER_TABS = (("save", W("picture_maker.tab_save", "From my save")),
              ("custom", W("picture_maker.tab_custom", "Make your own")),
              ("text", W("game_text.tab", "Text")),
              ("all", W("picture_maker.tab_all", "Everything")))
WHOLE = W("my_pictures.whole", "The whole picture")


def add_tab(maker) -> "MyPicturesTab":
    tab = MyPicturesTab(maker)
    maker.my_pictures = tab
    return tab


class MyPicturesTab:
    def __init__(self, maker) -> None:
        self.maker = maker
        self.window = maker.window
        self.library: Path = mp.default_library()
        self.slots: list[mp.Slot] = []
        self.slot_nodes: dict[str, mp.Slot] = {}
        self.current: pi.Image | None = None        # the game's picture in the slot picked
        self.made: pi.Image | None = None           # yours, the slot's size
        self.file_picture: pi.Image | None = None
        self.file_path = ""
        self.fonts = None
        self.fonts_for = None
        self.colour = 0xFFFFFFFF
        self._pending = None
        self.source_var = tk.StringVar(master=self.window, value="file")
        self.fit_var = tk.StringVar(master=self.window, value=T(mp.FITS[0][1]))
        self.cell_var = tk.StringVar(master=self.window, value=T(WHOLE))
        self.over_var = tk.BooleanVar(master=self.window, value=False)
        self.font_var = tk.StringVar(master=self.window)
        self.tab_var = tk.StringVar(master=self.window, value=T(OTHER_TABS[1][1]))
        self.file_var = tk.StringVar(master=self.window, value=T("my_pictures.no_file", "No picture chosen yet."))
        self.info_var = tk.StringVar(master=self.window)
        self._build(maker.notebook)

    # ---------------------------------------------------------------- layout
    def _build(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text=T(TAB_TITLE))
        self.frame = tab
        left = ttk.Frame(tab)
        left.pack(side="left", fill="both", expand=True)
        self.tree = ttk.Treeview(left, columns=("size", "yours"), show="tree headings", selectmode="browse",
                                 height=18, style="Picture.Treeview")
        self.tree.heading("#0", text=T("my_pictures.column_pictures", "The game's pictures"))
        self.tree.heading("size", text=T("my_pictures.column_size", "Size"))
        self.tree.heading("yours", text=T("my_pictures.column_yours", "Yours"))
        self.tree.column("#0", width=260)
        self.tree.column("size", width=90, stretch=False)
        self.tree.column("yours", width=110, stretch=False)
        scroll = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._slot_picked())

        right = ttk.Frame(tab)
        right.pack(side="left", fill="y")
        views = ttk.Frame(right)
        views.pack(fill="x")
        game_box = ttk.Frame(views)
        game_box.pack(side="left")
        ttk.Label(game_box, text=T("my_pictures.games_picture", "The game's picture")).pack(anchor="w", padx=10)
        self.game_preview = self.maker._preview_pane(game_box)
        self.game_preview["pane"].pack()
        yours_box = ttk.Frame(views)
        yours_box.pack(side="left")
        ttk.Label(yours_box, text=T("my_pictures.column_yours", "Yours")).pack(anchor="w", padx=10)
        self.yours_preview = self.maker._preview_pane(yours_box)
        self.yours_preview["pane"].pack()

        make = ttk.LabelFrame(right, text=T("my_pictures.make_yours", "Make yours"), padding=(10, 4))
        make.pack(fill="x", padx=10, pady=(6, 0))
        make.columnconfigure(1, weight=1)
        ttk.Label(make, text=T("my_pictures.from", "From:")).grid(row=0, column=0, sticky="w")
        sources = ttk.Frame(make)
        sources.grid(row=0, column=1, sticky="w")
        for value, label in SOURCES:
            ttk.Radiobutton(sources, text=T(label), value=value, variable=self.source_var,
                            command=self.refresh).pack(side="left", padx=(0, 8))
        files = ttk.Frame(make)
        files.grid(row=1, column=1, sticky="we", pady=(4, 0))
        ttk.Button(files, text=T("my_pictures.choose_picture", "Choose a picture..."), command=self.choose_file).pack(
            side="left")
        ttk.Label(files, textvariable=self.file_var, wraplength=420, justify="left").pack(side="left", padx=(8, 0))
        ttk.Label(make, text=T("my_pictures.text", "Text:")).grid(row=2, column=0, sticky="nw", pady=(4, 0))
        text_row = ttk.Frame(make)
        text_row.grid(row=2, column=1, sticky="we", pady=(4, 0))
        self.text_box = tk.Text(text_row, width=40, height=3, wrap="none", undo=True)
        self.text_box.pack(side="left")
        self.text_box.bind("<<Modified>>", self._text_modified)
        text_options = ttk.Frame(text_row)
        text_options.pack(side="left", padx=(8, 0), anchor="n")
        self.font_box = ttk.Combobox(text_options, textvariable=self.font_var, state="readonly", width=24)
        self.font_box.pack(anchor="w")
        self.font_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        colours = ttk.Frame(text_options)
        colours.pack(anchor="w", pady=(4, 0))
        ttk.Button(colours, text=T("my_pictures.color", "Color..."), command=self.pick_colour).pack(side="left")
        self.swatch = tk.Label(colours, width=3, background="#ffffff", relief="solid", borderwidth=1)
        self.swatch.pack(side="left", padx=(6, 0))
        ttk.Label(make, text=T("my_pictures.other_tab", "Other tab:")).grid(row=3, column=0, sticky="w", pady=(4, 0))
        # The other tab and the fit are read by their place in the list (source_picture, fit_mode), never their words.
        self.other_box = ttk.Combobox(make, textvariable=self.tab_var, values=[T(label) for _k, label in OTHER_TABS],
                                      state="readonly", width=24)
        self.other_box.grid(row=3, column=1, sticky="w", pady=(4, 0))
        self.other_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Label(make, text=T("my_pictures.fit", "Fit:")).grid(row=4, column=0, sticky="w", pady=(4, 0))
        self.fit_box = ttk.Combobox(make, textvariable=self.fit_var, values=[T(label) for _k, label in mp.FITS],
                                    state="readonly", width=30)
        self.fit_box.grid(row=4, column=1, sticky="w", pady=(4, 0))
        self.fit_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Label(make, text=T("my_pictures.into", "Into:")).grid(row=5, column=0, sticky="w", pady=(4, 0))
        self.cell_box = ttk.Combobox(make, textvariable=self.cell_var, values=[T(WHOLE)], state="readonly", width=30)
        self.cell_box.grid(row=5, column=1, sticky="w", pady=(4, 0))
        self.cell_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        self.over_check = ttk.Checkbutton(make, text=T("my_pictures.draw_over", "Draw it over the game's picture"),
                                          variable=self.over_var, command=self.refresh)
        self.over_check.grid(row=6, column=1, sticky="w", pady=(4, 0))

        buttons = ttk.Frame(right, padding=(10, 6))
        buttons.pack(fill="x")
        ttk.Button(buttons, text=T("my_pictures.keep", "Keep as my picture"), command=self.keep).pack(side="left")
        ttk.Button(buttons, text=T("my_pictures.remove", "Remove my picture"), command=self.forget).pack(
            side="left", padx=(6, 0))
        folder = ttk.Frame(right, padding=(10, 0))
        folder.pack(fill="x")
        ttk.Button(folder, text=T("my_pictures.install", "Put my pictures in this game folder"),
                   command=self.install).pack(side="left")
        ttk.Button(folder, text=T("my_pictures.put_back", "Put the game's pictures back"),
                   command=self.put_back).pack(side="left", padx=(6, 0))
        ttk.Label(right, textvariable=self.info_var, wraplength=640, justify="left",
                  font=self.maker.fonts["text"]).pack(anchor="w", padx=10, pady=(6, 0))

    def watch_tabs(self) -> None:
        """Refresh when this tab is shown: a picture made on another tab since is the one shown and kept."""
        self.maker.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._tab_changed(), add="+")

    def _tab_changed(self) -> None:
        try:
            shown = self.maker.notebook.select() == str(self.frame)
        except tk.TclError:
            return
        if shown and self.source_var.get() == "tab":
            self.refresh()

    # ---------------------------------------------------------------- the slots
    def game_folder(self) -> Path | None:
        """The game folder chosen at the top (never Picture Studio's own copy of its pictures)."""
        return self.maker.game_folder()

    def fill(self) -> None:
        """List the game folder's pictures (called when the game folder changes)."""
        self.tree.delete(*self.tree.get_children())
        self.slot_nodes = {}
        self.slots = []
        self.current = self.made = None
        folder = self.game_folder()
        if folder is None:
            self.info_var.set(T("my_pictures.choose_folder", "Choose the game folder at the top: its pictures are "
                                "listed here."))
            return
        try:
            self.slots = mp.slots(folder)
        except mp.MyPicturesError as exc:
            self.info_var.set(str(exc))
            return
        kept = mp.library_pictures(self.library)
        installed = mp.read_record(folder)
        groups: dict[str, str] = {}
        for slot in sorted(self.slots, key=lambda s: (s.group.casefold(), s.name.casefold())):
            parent = groups.get(slot.group)
            if parent is None:
                parent = groups[slot.group] = self.tree.insert("", "end", text=T(slot.group), open=False)
            node = self.tree.insert(parent, "end", text=slot.name,
                                    values=(f"{slot.width} x {slot.height}", self._yours_text(slot, kept, installed)))
            self.slot_nodes[node] = slot
        where = (T("my_pictures.modded", "a modded copy: your pictures can go in") if mp.is_modded_folder(folder)
                 else T("my_pictures.not_modded_copy", "not a modded copy: make and keep pictures here, then put them "
                        "into the modded folder"))
        self.info_var.set(T("my_pictures.listed", "{count} pictures in {folder} ({where}). Your kept pictures are in "
                            "{library}.", count=len(self.slots), folder=folder, where=where, library=self.library))

    @staticmethod
    def _yours_text(slot: mp.Slot, kept: dict, installed: dict) -> str:
        k = mp.key(slot.rel)
        if k in installed:
            return T("my_pictures.in_folder", "in this folder")
        return T("my_pictures.kept", "kept") if k in kept else ""

    def _update_row(self, slot: mp.Slot) -> None:
        kept = mp.library_pictures(self.library)
        installed = mp.read_record(self.game_folder()) if self.game_folder() else {}
        for node, s in self.slot_nodes.items():
            if s.rel == slot.rel:
                self.tree.set(node, "yours", self._yours_text(s, kept, installed))

    def selected_slot(self) -> mp.Slot | None:
        selection = self.tree.selection()
        return self.slot_nodes.get(selection[0]) if selection else None

    def select_slot(self, rel: str) -> mp.Slot | None:
        for node, slot in self.slot_nodes.items():
            if mp.key(slot.rel) == mp.key(rel):
                self.tree.see(node)
                self.tree.selection_set(node)
                self._slot_picked()
                return slot
        return None

    def _slot_picked(self) -> None:
        slot = self.selected_slot()
        if slot is None:
            return
        try:
            self.current = mp.current_picture(self.game_folder(), slot)
        except mp.MyPicturesError as exc:
            self.current = None
            self.maker._show(self.game_preview, None, str(exc))
            return
        self.maker._show(self.game_preview, self.current,
                         T("my_pictures.slot_info", "{file}, {width} x {height}.", file=slot.rel, width=slot.width,
                           height=slot.height)
                         + (" " + T("my_pictures.jpg_note", "A .jpg picture: yours is drawn over it.")
                            if slot.is_jpeg else ""))
        cells = slot.cells()
        labels = [T(WHOLE)] + [T("my_pictures.cell", "Cell {number} (column {column}, row {row}), {width} x {height}",
                                 number=n + 1, column=n % slot.columns + 1, row=n // slot.columns + 1, width=w,
                                 height=h) for n, (_x, _y, w, h) in enumerate(cells)]
        self.cell_box.configure(values=labels)
        if self.cell_box.current() < 0:                     # not one of this picture's: the whole picture
            self.cell_box.current(0)
        self.over_check.configure(state="disabled" if slot.is_jpeg else "normal")
        self.refresh()

    # ---------------------------------------------------------------- yours
    def choose_file(self, chosen: str | None = None) -> None:
        if chosen is None:
            chosen = filedialog.askopenfilename(parent=self.window, title=T("my_pictures.choose_title",
                                                                            "Choose a picture"),
                                                filetypes=[(T("my_pictures.pictures", "Pictures"), "*.png *.jpg *.jpeg"),
                                                           (T("my_pictures.all_files", "All files"), "*.*")])
        if not chosen:
            return
        try:
            self.file_picture = mp.read_picture_file(chosen)
        except mp.MyPicturesError as exc:
            self.maker._tell("warning", str(exc))
            return
        self.file_path = str(chosen)
        self.file_var.set(f"{Path(chosen).name}, {self.file_picture.width} x {self.file_picture.height}")
        self.source_var.set("file")
        self.refresh()

    def _game_fonts(self):
        folder = self.game_folder()
        if folder is None:
            return None
        if self.fonts_for != folder:
            self.fonts_for = folder
            try:
                import vf1_game_fonts as gf
                self.fonts = gf.Fonts(folder)
                names = self.fonts.names()
            except Exception as exc:               # noqa: BLE001 -- shown, never fatal
                self.fonts = None
                names = []
                self.info_var.set(T("my_pictures.fonts_not_read", "The game's fonts could not be read: {error}",
                                    error=exc))
            self.font_box.configure(values=names)
            if names and self.font_var.get() not in names:
                self.font_var.set(names[0])
        return self.fonts

    def pick_colour(self, chosen=None) -> None:
        if chosen is None:
            r, g, b = self.colour & 0xFF, (self.colour >> 8) & 0xFF, (self.colour >> 16) & 0xFF
            chosen = colorchooser.askcolor(color=f"#{r:02x}{g:02x}{b:02x}", parent=self.window)[0]
        if not chosen:
            return
        r, g, b = (int(v) for v in chosen)
        self.colour = 0xFF000000 | (b << 16) | (g << 8) | r     # the game's colour: byte 0 red, 1 green, 2 blue
        self.swatch.configure(background=f"#{r:02x}{g:02x}{b:02x}")
        self.refresh()

    def text_value(self) -> str:
        return self.text_box.get("1.0", "end-1c")

    def set_text(self, text: str) -> None:
        self.text_box.delete("1.0", "end")
        self.text_box.insert("1.0", text)
        self.source_var.set("text")
        self.refresh()

    def _text_modified(self, _event=None) -> None:
        if self.text_box.edit_modified():
            self.text_box.edit_modified(False)
            if self._pending is not None:
                self.window.after_cancel(self._pending)
            self._pending = self.window.after(400, self.refresh)

    def source_picture(self) -> pi.Image | None:
        source = self.source_var.get()
        if source == "file":
            return self.file_picture
        if source == "text":
            fonts = self._game_fonts()
            text = self.text_value()
            if fonts is None or not text.strip() or not self.font_var.get():
                return None
            return fonts.font(self.font_var.get()).render(text, self.colour)
        index = self.other_box.current()
        which = OTHER_TABS[index][0] if index >= 0 else "custom"
        return self.maker.shown.get(which)

    def fit_mode(self) -> str:
        index = self.fit_box.current()
        return mp.FITS[index][0] if index >= 0 else "fit"

    def cell_index(self) -> int | None:
        index = max(self.cell_box.current(), 0)
        return None if index == 0 else index - 1

    def refresh(self) -> None:
        self._pending = None
        slot = self.selected_slot()
        self.made = None
        if self.source_var.get() == "text":
            self._game_fonts()
        if slot is None or self.current is None:
            self.maker._show(self.yours_preview, None, T("my_pictures.pick_in_list", "Pick one of the game's pictures "
                                                         "in the list."))
            return
        made = self.source_picture()
        if made is None:
            kept = mp.library_pictures(self.library).get(mp.key(slot.rel))
            if kept is not None:
                try:
                    self.maker._show(self.yours_preview, mp.read_picture_file(kept[1]),
                                     T("my_pictures.kept_picture", "Your kept picture for this one. Make a new one "
                                       "above to change it."))
                except mp.MyPicturesError as exc:
                    self.maker._show(self.yours_preview, None, str(exc))
                return
            self.maker._show(self.yours_preview, None, {
                "file": T("my_pictures.need_file", "Choose a picture file."),
                "text": T("my_pictures.need_text", "Type the text, and pick the font and color."),
                "tab": T("my_pictures.need_tab", "Show a picture on that tab first.")}[self.source_var.get()])
            return
        self.window.configure(cursor="watch")
        self.window.update_idletasks()
        try:
            self.made = mp.make_picture(slot, self.current, made, cell=self.cell_index(), fit=self.fit_mode(),
                                        over=self.over_var.get())
        except (mp.MyPicturesError, ValueError) as exc:
            self.maker._show(self.yours_preview, None, T("my_pictures.cannot_make", "This cannot be made: {error}",
                                                         error=exc))
            return
        finally:
            self.window.configure(cursor="")
        self.maker._show(self.yours_preview, self.made, T("my_pictures.made", "{width} x {height}, the size of the "
                                                          "game's picture. Keep as my picture to use it.",
                                                          width=self.made.width, height=self.made.height))

    # ---------------------------------------------------------------- keeping and installing
    def keep(self) -> Path | None:
        slot = self.selected_slot()
        if slot is None or self.made is None:
            self.maker._tell("info", T("my_pictures.make_first", "Pick one of the game's pictures and make yours "
                                       "first."))
            return None
        try:
            path = mp.keep(self.library, slot.rel, mp.encode_for(slot.name, self.made))
        except (OSError, mp.MyPicturesError) as exc:
            self.maker._tell("warning", T("my_pictures.not_kept", "Your picture could not be kept: {error}", error=exc))
            return None
        self._update_row(slot)
        self.info_var.set(T("my_pictures.kept_at", "Kept: {path}. Press Put my pictures in this game folder to use it "
                            "in a modded game.", path=path))
        return path

    def forget(self) -> Path | None:
        slot = self.selected_slot()
        if slot is None:
            self.maker._tell("info", T("my_pictures.pick_first", "Pick one of the game's pictures first."))
            return None
        moved = mp.forget(self.library, slot.rel)
        if moved is None:
            self.maker._tell("info", T("my_pictures.none_kept", "You have no picture kept for this one."))
            return None
        self._update_row(slot)
        self.info_var.set(T("my_pictures.moved", "Your picture was moved to {path}. If it is in a game folder, Put the "
                            "game's pictures back takes it out.", path=moved))
        self.refresh()
        return moved

    def install(self) -> mp.Result | None:
        folder = self.game_folder()
        if folder is None:
            self.maker._tell("info", T("my_pictures.choose_modded", "Choose the modded game folder at the top first."))
            return None
        # A Yes/No first: this is the one thing Picture Studio writes into a game folder (owner, 2026-12-11).
        if not self.maker._ask(T("my_pictures.put_in_question", "Put your kept pictures into the game folder "
                                 "{folder}?\n\nThe game's own pictures they replace are kept, and \"Put the game's "
                                 "pictures back\" returns them.", folder=folder)):
            return None
        try:
            result = mp.install(folder, self.library)
        except (OSError, mp.MyPicturesError) as exc:
            self.maker._tell("warning", str(exc))
            return None
        self.fill()
        self.maker.copy_again()                      # Picture Studio's copy: what the folder has now
        self.maker._tell("info", result.text(T("my_pictures.put_in", "put in {folder}", folder=folder)) + "\n"
                         + T("my_pictures.next_start", "The game shows them from its next start."))
        return result

    def put_back(self) -> mp.Result | None:
        folder = self.game_folder()
        if folder is None:
            self.maker._tell("info", T("my_pictures.choose_modded", "Choose the modded game folder at the top first."))
            return None
        try:
            result = mp.put_back(folder)
        except OSError as exc:
            self.maker._tell("warning", str(exc))
            return None
        self.fill()
        self.maker.copy_again()
        self.maker._tell("info", result.text(T("my_pictures.own_put_back", "of the game's own put back")) + "\n"
                         + T("my_pictures.kept_stay", "Your kept pictures stay in {library}.", library=self.library))
        return result
