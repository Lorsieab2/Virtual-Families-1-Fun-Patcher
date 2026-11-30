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

TAB_TITLE = "My pictures"
SOURCES = (("file", "A picture file"), ("text", "Text in the game's font"), ("tab", "The picture on another tab"))
OTHER_TABS = (("save", "From my save"), ("custom", "Make your own"), ("all", "Every picture"))
WHOLE = "The whole picture"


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
        self.fit_var = tk.StringVar(master=self.window, value=mp.FITS[0][1])
        self.cell_var = tk.StringVar(master=self.window, value=WHOLE)
        self.over_var = tk.BooleanVar(master=self.window, value=False)
        self.font_var = tk.StringVar(master=self.window)
        self.tab_var = tk.StringVar(master=self.window, value=OTHER_TABS[1][1])
        self.file_var = tk.StringVar(master=self.window, value="No picture chosen yet.")
        self.info_var = tk.StringVar(master=self.window)
        self._build(maker.notebook)

    # ---------------------------------------------------------------- layout
    def _build(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text=TAB_TITLE)
        self.frame = tab
        left = ttk.Frame(tab)
        left.pack(side="left", fill="both", expand=True)
        self.tree = ttk.Treeview(left, columns=("size", "yours"), show="tree headings", selectmode="browse",
                                 height=18, style="Picture.Treeview")
        self.tree.heading("#0", text="The game's pictures")
        self.tree.heading("size", text="Size")
        self.tree.heading("yours", text="Yours")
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
        ttk.Label(game_box, text="The game's picture").pack(anchor="w", padx=10)
        self.game_preview = self.maker._preview_pane(game_box)
        self.game_preview["pane"].pack()
        yours_box = ttk.Frame(views)
        yours_box.pack(side="left")
        ttk.Label(yours_box, text="Yours").pack(anchor="w", padx=10)
        self.yours_preview = self.maker._preview_pane(yours_box)
        self.yours_preview["pane"].pack()

        make = ttk.LabelFrame(right, text="Make yours", padding=(10, 4))
        make.pack(fill="x", padx=10, pady=(6, 0))
        make.columnconfigure(1, weight=1)
        ttk.Label(make, text="From:").grid(row=0, column=0, sticky="w")
        sources = ttk.Frame(make)
        sources.grid(row=0, column=1, sticky="w")
        for value, label in SOURCES:
            ttk.Radiobutton(sources, text=label, value=value, variable=self.source_var,
                            command=self.refresh).pack(side="left", padx=(0, 8))
        files = ttk.Frame(make)
        files.grid(row=1, column=1, sticky="we", pady=(4, 0))
        ttk.Button(files, text="Choose a picture...", command=self.choose_file).pack(side="left")
        ttk.Label(files, textvariable=self.file_var, wraplength=420, justify="left").pack(side="left", padx=(8, 0))
        ttk.Label(make, text="Text:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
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
        ttk.Button(colours, text="Colour...", command=self.pick_colour).pack(side="left")
        self.swatch = tk.Label(colours, width=3, background="#ffffff", relief="solid", borderwidth=1)
        self.swatch.pack(side="left", padx=(6, 0))
        ttk.Label(make, text="Other tab:").grid(row=3, column=0, sticky="w", pady=(4, 0))
        other = ttk.Combobox(make, textvariable=self.tab_var, values=[label for _k, label in OTHER_TABS],
                             state="readonly", width=24)
        other.grid(row=3, column=1, sticky="w", pady=(4, 0))
        other.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Label(make, text="Fit:").grid(row=4, column=0, sticky="w", pady=(4, 0))
        fit = ttk.Combobox(make, textvariable=self.fit_var, values=[label for _k, label in mp.FITS],
                           state="readonly", width=30)
        fit.grid(row=4, column=1, sticky="w", pady=(4, 0))
        fit.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Label(make, text="Into:").grid(row=5, column=0, sticky="w", pady=(4, 0))
        self.cell_box = ttk.Combobox(make, textvariable=self.cell_var, values=[WHOLE], state="readonly", width=30)
        self.cell_box.grid(row=5, column=1, sticky="w", pady=(4, 0))
        self.cell_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        self.over_check = ttk.Checkbutton(make, text="Draw it over the game's picture", variable=self.over_var,
                                          command=self.refresh)
        self.over_check.grid(row=6, column=1, sticky="w", pady=(4, 0))

        buttons = ttk.Frame(right, padding=(10, 6))
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Keep as my picture", command=self.keep).pack(side="left")
        ttk.Button(buttons, text="Remove my picture", command=self.forget).pack(side="left", padx=(6, 0))
        folder = ttk.Frame(right, padding=(10, 0))
        folder.pack(fill="x")
        ttk.Button(folder, text="Put my pictures in this game folder", command=self.install).pack(side="left")
        ttk.Button(folder, text="Put the game's pictures back", command=self.put_back).pack(side="left",
                                                                                           padx=(6, 0))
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
        return self.maker.game_folder()

    def fill(self) -> None:
        """List the game folder's pictures (called when the game folder changes)."""
        self.tree.delete(*self.tree.get_children())
        self.slot_nodes = {}
        self.slots = []
        self.current = self.made = None
        folder = self.game_folder()
        if folder is None:
            self.info_var.set("Choose the game folder at the top: its pictures are listed here.")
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
                parent = groups[slot.group] = self.tree.insert("", "end", text=slot.group, open=False)
            node = self.tree.insert(parent, "end", text=slot.name,
                                    values=(f"{slot.width} x {slot.height}", self._yours_text(slot, kept, installed)))
            self.slot_nodes[node] = slot
        where = ("a modded copy: your pictures can go in" if mp.is_modded_folder(folder)
                 else "not a modded copy: make and keep pictures here, then put them into the modded folder")
        self.info_var.set(f"{len(self.slots)} pictures in {folder} ({where}). Your kept pictures are in "
                          f"{self.library}.")

    @staticmethod
    def _yours_text(slot: mp.Slot, kept: dict, installed: dict) -> str:
        k = mp.key(slot.rel)
        if k in installed:
            return "in this folder"
        return "kept" if k in kept else ""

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
        self.maker._show(self.game_preview, self.current, f"{slot.rel}, {slot.width} x {slot.height}."
                         + (" A .jpg picture: yours is drawn over it." if slot.is_jpeg else ""))
        cells = slot.cells()
        labels = [WHOLE] + [f"Cell {n + 1} (column {n % slot.columns + 1}, row {n // slot.columns + 1}), "
                            f"{w} x {h}" for n, (_x, _y, w, h) in enumerate(cells)]
        self.cell_box.configure(values=labels)
        if self.cell_var.get() not in labels:
            self.cell_var.set(WHOLE)
        self.over_check.configure(state="disabled" if slot.is_jpeg else "normal")
        self.refresh()

    # ---------------------------------------------------------------- yours
    def choose_file(self, chosen: str | None = None) -> None:
        if chosen is None:
            chosen = filedialog.askopenfilename(parent=self.window, title="Choose a picture",
                                                filetypes=[("Pictures", "*.png *.jpg *.jpeg"), ("All files", "*.*")])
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
                self.info_var.set(f"The game's fonts could not be read: {exc}")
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
        which = dict((label, k) for k, label in OTHER_TABS).get(self.tab_var.get(), "custom")
        return self.maker.shown.get(which)

    def fit_mode(self) -> str:
        return dict((label, k) for k, label in mp.FITS).get(self.fit_var.get(), "fit")

    def cell_index(self) -> int | None:
        values = list(self.cell_box.cget("values"))
        index = values.index(self.cell_var.get()) if self.cell_var.get() in values else 0
        return None if index == 0 else index - 1

    def refresh(self) -> None:
        self._pending = None
        slot = self.selected_slot()
        self.made = None
        if self.source_var.get() == "text":
            self._game_fonts()
        if slot is None or self.current is None:
            self.maker._show(self.yours_preview, None, "Pick one of the game's pictures in the list.")
            return
        made = self.source_picture()
        if made is None:
            kept = mp.library_pictures(self.library).get(mp.key(slot.rel))
            if kept is not None:
                try:
                    self.maker._show(self.yours_preview, mp.read_picture_file(kept[1]),
                                     "Your kept picture for this one. Make a new one above to change it.")
                except mp.MyPicturesError as exc:
                    self.maker._show(self.yours_preview, None, str(exc))
                return
            self.maker._show(self.yours_preview, None, {
                "file": "Choose a picture file.",
                "text": "Type the text, and pick the font and colour.",
                "tab": "Show a picture on that tab first."}[self.source_var.get()])
            return
        self.window.configure(cursor="watch")
        self.window.update_idletasks()
        try:
            self.made = mp.make_picture(slot, self.current, made, cell=self.cell_index(), fit=self.fit_mode(),
                                        over=self.over_var.get())
        except (mp.MyPicturesError, ValueError) as exc:
            self.maker._show(self.yours_preview, None, f"This cannot be made: {exc}")
            return
        finally:
            self.window.configure(cursor="")
        self.maker._show(self.yours_preview, self.made, f"{self.made.width} x {self.made.height}, the size of the "
                                                        "game's picture. Keep as my picture to use it.")

    # ---------------------------------------------------------------- keeping and installing
    def keep(self) -> Path | None:
        slot = self.selected_slot()
        if slot is None or self.made is None:
            self.maker._tell("info", "Pick one of the game's pictures and make yours first.")
            return None
        try:
            path = mp.keep(self.library, slot.rel, mp.encode_for(slot.name, self.made))
        except (OSError, mp.MyPicturesError) as exc:
            self.maker._tell("warning", f"Your picture could not be kept: {exc}")
            return None
        self._update_row(slot)
        self.info_var.set(f"Kept: {path}. Press Put my pictures in this game folder to use it in a modded game.")
        return path

    def forget(self) -> Path | None:
        slot = self.selected_slot()
        if slot is None:
            self.maker._tell("info", "Pick one of the game's pictures first.")
            return None
        moved = mp.forget(self.library, slot.rel)
        if moved is None:
            self.maker._tell("info", "You have no picture kept for this one.")
            return None
        self._update_row(slot)
        self.info_var.set(f"Your picture was moved to {moved}. If it is in a game folder, Put the game's "
                          "pictures back takes it out.")
        self.refresh()
        return moved

    def install(self) -> mp.Result | None:
        folder = self.game_folder()
        if folder is None:
            self.maker._tell("info", "Choose the modded game folder at the top first.")
            return None
        try:
            result = mp.install(folder, self.library)
        except (OSError, mp.MyPicturesError) as exc:
            self.maker._tell("warning", str(exc))
            return None
        self.fill()
        self.maker._tell("info", result.text("put in " + str(folder)) + "\nThe game shows them from its next start.")
        return result

    def put_back(self) -> mp.Result | None:
        folder = self.game_folder()
        if folder is None:
            self.maker._tell("info", "Choose the modded game folder at the top first.")
            return None
        try:
            result = mp.put_back(folder)
        except OSError as exc:
            self.maker._tell("warning", str(exc))
            return None
        self.fill()
        self.maker._tell("info", result.text("of the game's own put back") + "\nYour kept pictures stay in "
                         f"{self.library}.")
        return result
