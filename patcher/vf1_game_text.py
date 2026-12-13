"""Game Text (Tools tab -> "Game Text..."): type anything, in any of Virtual Families 1's fonts, see it drawn
exactly as the game draws text, and save it as a transparent PNG.

* Font: the game's four fonts (what each is used for), then the ten font sheets in the game's Images folder
  that the game never draws, "(unused in the game; metrics not from the game)": their glyph boxes were
  found from the sheet (scripts/build_vf1_glyphs.py).
* Colour: the game tints its white letters by ANDing every pixel with the colour (vf1_game_fonts); a
  see-through colour (alpha below 255) is drawn as the game's BlitRectWithAlpha draws it. The game draws no
  outline or shadow of its own.
* Characters: search by name ("e acute", "hiragana ka") or code point ("U+00E9", "e9"); every result says
  whether the font has it ("game"), the patcher made it ("patcher-made"), Windows draws it in the font's
  style ("drawn by Windows: <face>") or nothing can ("missing": the box).
* The preview is the game's own layout (vf1_game_fonts: every box, every advance), with the letters
  Render Unicode with In-Game Fonts adds; "As the stock game shows it" draws the same name's UTF-8 bytes
  as the game does without the patch.
* Save PNG: transparent, at the game's size, 2x or 4x (crisp), or any width and height (smooth), with the
  game's own box (its width and lines) or trimmed to the letters.

Only the game folder's fonts are read; nothing is written but the PNGs the player saves.
"""
from __future__ import annotations

import tkinter as tk
import unicodedata
from functools import lru_cache
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

import vf1_game_fonts as gf
import vf1_picture_image as pi
import vf1_text
from vf1_scrollbars import FlowRow, window_page, wrap_to_width
from vf1_window_text import T, W

TITLE = W("game_text.title", "Game Text")
MAX_RESULTS = 400
QUICK = (
    (W("game_text.quick_accents", "Accents"), "à àáâãäåāăąǎ çćč ďđ "
                "èéêëēėęě ğ ìíîïīįı "
                "ł ñńň òóôõöøő ř śšşș "
                "ťț ùúûüūůű ýÿ źżž ßæœ"),
    (W("game_text.quick_capitals", "Capitals"), "ÀÁÂÃÄÅĀĂĄ ÇĆČ ÈÉÊËĘĚ "
                 "Ğ ÌÍÎÏİ Ł ÑŃŇ ÒÓÔÕÖØŐ "
                 "Ř ŚŠŞȘ Ț ÙÚÛÜŪŮŰ ÝŸ ŹŻŽ ÆŒ"),
    (W("game_text.quick_symbols", "Symbols"), "€£¥¢ ‘’“”«» –—…• ©®™ "
                "°±×÷ ←↑→↓ ♥♦♣♠ ★☆ ♪♫"),
    (W("game_text.quick_greek", "Greek"), "ΑΒΓΔΕΖΗΘ αβγδεζηθλμπσω"),
    (W("game_text.quick_cyrillic", "Cyrillic"), "АБВГДЕЁЖЗ абвгдеёжзя"),
    (W("game_text.quick_emoji", "Emoji"), "\U0001f600\U0001f60d\U0001f622\U0001f44d\U0001f44d\U0001f3fd ❤️ \U0001f3e0\U0001f476\U0001f382\U0001f1eb\U0001f1f7"),
)
# Read by their place in the list (refresh), never their words.
PREVIEW_BACKGROUNDS = ((W("game_text.background_checks", "Checkerboard (clear)"), None),
                       (W("game_text.background_blue", "Game blue"), (40, 60, 120)),
                       (W("game_text.background_white", "White"), (255, 255, 255)),
                       (W("game_text.background_black", "Black"), (0, 0, 0)))
# A letter's kind (vf1_game_fonts.Glyph.kind), as the window shows it.
GLYPH_KINDS = {"game": W("game_text.kind_game", "game"), "patcher-made": W("game_text.kind_made", "patcher-made"),
               "drawn by Windows": W("game_text.kind_windows", "drawn by Windows"),
               "color emoji": W("game_text.kind_emoji", "color emoji"), "missing": W("game_text.kind_missing", "missing")}


def kind_words(kind: str) -> str:
    return T(GLYPH_KINDS[kind]) if kind in GLYPH_KINDS else kind


# --------------------------------------------------------------------------- characters
@lru_cache(maxsize=1)
def _all_names() -> tuple[tuple[int, str], ...]:
    out = []
    for cp in list(range(0x20, 0x30000)) + list(range(0xE0000, 0xE0080)):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        name = unicodedata.name(chr(cp), "")
        if name:
            out.append((cp, name))
    return tuple(out)


def parse_code_point(text: str) -> int | None:
    """A code point written as character tables write them, in hex: "U+00E9", "u+1f600", "0xE9", "&#xE9;", "e9"."""
    t = text.strip().upper()
    for prefix in ("U+", "0X", "\\U", "&#X"):
        if t.startswith(prefix):
            t = t[len(prefix):]
    t = t.rstrip(";")
    if not t or len(t) > 6 or any(c not in "0123456789ABCDEF" for c in t):
        return None
    cp = int(t, 16)
    if cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
        return None
    return cp


def search(query: str, limit: int = MAX_RESULTS) -> list[int]:
    """Characters whose name has every word of `query` (any order), or the code point it names, or the
    characters typed themselves."""
    query = query.strip()
    if not query:
        return []
    found: list[int] = []
    cp = parse_code_point(query)
    if cp is not None:
        found.append(cp)
    if len(query) <= 4 and not query.isascii():
        found.extend(ord(c) for c in query if ord(c) not in found)
    words = [w for w in query.upper().replace("-", " ").split() if w]
    if words:
        aliases = {"UMLAUT": "DIAERESIS", "HACEK": "CARON", "HÁČEK": "CARON"}
        words = [aliases.get(w, w) for w in words]
        for c, name in _all_names():
            parts = name.replace("-", " ").split()
            if all(any(p == w or (len(w) > 1 and p.startswith(w)) for p in parts) for w in words):
                if c not in found:
                    found.append(c)
                if len(found) >= limit:
                    break
    return found[:limit]


def describe(font: gf.GameFont, cp: int) -> str:
    ch = chr(cp)
    name = unicodedata.name(ch, "") or T("game_text.no_name", "(no name)")
    glyph = font.glyph(ch)
    kind = kind_words(glyph.kind)
    if glyph.kind in ("drawn by Windows", "color emoji"):
        kind = f"{kind}: {glyph.face}"
    shown = ch if unicodedata.category(ch)[0] not in "CZ" else " "
    return f"U+{cp:04X}  {shown}  {name.title()}  ({kind})"


# --------------------------------------------------------------------------- pictures
def checkerboard(width: int, height: int, square: int = 8) -> pi.Image:
    return pi.Image(width, height).on_checks(square=square)


def over(background, image: pi.Image) -> pi.Image:
    if background is None:
        return image.on_checks()
    out = pi.Image(image.width, image.height)
    out.data[:] = bytes((*background, 255)) * (image.width * image.height)
    out.draw(image, 0, 0)
    return out


def stock_picture(font: gf.GameFont, text: str, colour: int) -> pi.Image:
    """`text` stored as the patch stores it (a Windows-1252 letter its one byte, any other character UTF-8) and drawn
    by the stock game: one byte, one game letter."""
    lines = vf1_text.encode(text).split(b"\n")
    widths = [sum(font.game_glyph(b).width + font.spacing for b in line) - (font.spacing if line else 0)
              for line in lines]
    out = pi.Image(max(1, max(widths)), font.height * len(lines))
    for row, line in enumerate(lines):
        x = 0
        for b in line:
            g = font.game_glyph(b)
            if g.width:
                gf.paint(out, g.image, x, row * font.height, colour)
                x += g.width + font.spacing
    return out


def export_options(size: str, width: str = "", height: str = "", trim: bool = False) -> dict:
    options: dict = {"margin": 0}
    if size == "custom":
        def number(text: str) -> int:
            text = str(text or "").strip()
            if not text:
                return 0
            if not text.isdigit() or int(text) <= 0:
                raise pi.PictureError(T("game_text.whole_number", "A width or height is a whole number of pixels, "
                                        "1 or more."))
            return int(text)
        options["size"] = (number(width), number(height))
    else:
        options["scale"] = dict(pi.SIZES).get(size, 1)
    options["trim"] = trim
    return options


def save_text_png(image: pi.Image, path, *, trim: bool = False, **options) -> Path:
    """The picture as a PNG: the game's own box (width x lines) or, trimmed, just the letters."""
    if not trim:
        # export() crops to the drawn pixels; keep the game's box by drawing one see-through-safe frame
        path = Path(path)
        out = image
        if "size" in options and options["size"] is not None:
            w, h = options["size"]
            if w <= 0:
                w = max(1, round(out.width * h / out.height))
            if h <= 0:
                h = max(1, round(out.height * w / out.width))
            if w > pi.MAX_SIDE or h > pi.MAX_SIDE:
                raise pi.PictureError(T("game_text.too_big", "A picture can be at most {pixels} pixels wide or high.",
                                        pixels=pi.MAX_SIDE))
            out = out.resized(w, h)
        else:
            scale = int(options.get("scale", 1))
            if scale < 1 or out.width * scale > pi.MAX_SIDE or out.height * scale > pi.MAX_SIDE:
                raise pi.PictureError(T("game_text.too_big", "A picture can be at most {pixels} pixels wide or high.",
                                        pixels=pi.MAX_SIDE))
            out = out.scaled(scale)
        import os
        import uuid
        temp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            temp.write_bytes(out.to_png())
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()
        return path
    return pi.save_png(image, path, **{k: v for k, v in options.items() if k in ("scale", "size", "margin")})


# --------------------------------------------------------------------------- the window
_open_window = None


def _still_open(window: tk.Misc) -> bool:
    """Whether the window from last time is still open: not when it was closed, nor when the Tk it belonged to was
    destroyed with it still open (winfo_exists itself then raises TclError)."""
    try:
        return bool(window.winfo_exists())
    except tk.TclError:
        return False


def open_window(parent: tk.Misc, *, game_folders=(), hold=None, show_help=None) -> "GameTextWindow":
    global _open_window
    if _open_window is not None and _still_open(_open_window.window):
        _open_window.window.deiconify()
        _open_window.window.lift()
        return _open_window
    _open_window = GameTextWindow(parent, game_folders=game_folders, hold=hold, show_help=show_help)
    return _open_window


class GameTextWindow:
    def __init__(self, parent: tk.Misc, *, game_folders=(), hold=None, show_help=None) -> None:
        from vf1_tree_editor_tools import tool_fonts
        self.window = tk.Toplevel(parent)
        self.window.title(T(TITLE))
        self.tk_fonts = tool_fonts(self.window)
        sw, sh = self.window.winfo_screenwidth(), self.window.winfo_screenheight()
        width, height = min(1120, sw - 60), min(800, sh - 110)
        self.window.geometry(f"{width}x{height}")
        self.window.minsize(min(640, width), min(420, height))
        self.window.bind("<Escape>", lambda _e: self.close())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.show_help = show_help
        self.game_folders = [Path(f) for f in game_folders if f]
        self.game_var = tk.StringVar(master=self.window)
        self.font_var = tk.StringVar(master=self.window)
        self.colour_var = tk.StringVar(master=self.window)
        self.alpha_var = tk.StringVar(master=self.window, value="255")
        self.background_var = tk.StringVar(master=self.window, value=T(PREVIEW_BACKGROUNDS[0][0]))
        self.zoom_var = tk.StringVar(master=self.window, value="2x")
        self.stock_var = tk.BooleanVar(master=self.window, value=False)
        self.unicode_var = tk.BooleanVar(master=self.window, value=False)
        self.unicode_face_var = tk.StringVar(master=self.window, value="Segoe UI")
        self.colour_emoji_var = tk.BooleanVar(master=self.window, value=True)
        self._overrides: dict = {}
        self.size_var = tk.StringVar(master=self.window, value="1x")
        self.width_var = tk.StringVar(master=self.window)
        self.height_var = tk.StringVar(master=self.window)
        self.trim_var = tk.BooleanVar(master=self.window, value=False)
        self.search_var = tk.StringVar(master=self.window)
        self.status_var = tk.StringVar(master=self.window)
        self.info_var = tk.StringVar(master=self.window)
        self.fonts: gf.Fonts | None = None
        self.font_names: list[str] = []
        self.colour = 0xFFFFFFFF
        self.results: list[int] = []
        self.quiet = False
        self.last_message = ""
        self._pending = None
        self._photo = None
        self._build()
        self._fill_games()
        if hold is not None:
            hold(self.window)

    # ---------------------------------------------------------------- layout
    def _build(self) -> None:
        # Every row sizes to its words in any font and wraps when the window is narrow; the whole page scrolls only
        # when the window is smaller than it can shrink to (the preview and the character list give way first).
        outer = window_page(self.window, padding=12,
                            give=lambda: self.canvas.winfo_reqheight() - 80)
        top = ttk.Frame(outer)
        top.pack(fill="x")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text=T("game_text.game_folder", "Game folder:")).grid(row=0, column=0, sticky="w")
        self.game_box = ttk.Combobox(top, textvariable=self.game_var, width=20)
        self.game_box.grid(row=0, column=1, sticky="ew", padx=4)
        self.game_box.bind("<<ComboboxSelected>>", lambda _e: self._game_changed())
        self.game_box.bind("<Return>", lambda _e: self._game_changed())
        ttk.Button(top, text=T("game_text.choose", "Choose..."), command=self.choose_game).grid(row=0, column=2,
                                                                                            sticky="w")
        ttk.Button(top, text="?", width=2, command=self._help).grid(row=0, column=3, sticky="e", padx=(12, 0))
        ttk.Label(top, text=T("game_text.font", "Font:")).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.font_box = ttk.Combobox(top, textvariable=self.font_var, state="readonly", width=20)
        self.font_box.grid(row=1, column=1, sticky="ew", padx=4, pady=(6, 0))
        self.font_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Label(top, text=T("game_text.color", "Color:")).grid(row=2, column=0, sticky="nw", pady=(6, 0))
        colours = FlowRow(top)
        colours.grid(row=2, column=1, columnspan=3, sticky="ew", padx=4, pady=(6, 0))
        self.colour_box = colours.add(ttk.Combobox(colours, textvariable=self.colour_var, state="readonly", width=34))
        self.colour_box.bind("<<ComboboxSelected>>", lambda _e: self._colour_chosen())
        colours.add(ttk.Button(colours, text=T("game_text.pick_color", "Pick a color..."), command=self.pick_colour))
        alpha = colours.add(ttk.Frame(colours), gap=10)
        ttk.Label(alpha, text=T("game_text.alpha", "Solid (255) to see-through (1):")).pack(side="left")
        spin = ttk.Spinbox(alpha, from_=1, to=255, textvariable=self.alpha_var, width=5, command=self.refresh)
        spin.pack(side="left", padx=4)
        spin.bind("<KeyRelease>", lambda _e: self.refresh_soon())

        bottom = ttk.Frame(outer)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(bottom, text=T("game_text.close", "Close"), command=self.close).pack(side="right")
        wrap_to_width(ttk.Label(bottom, textvariable=self.status_var, foreground="#245a9a", justify="left")).pack(
            side="left", fill="x", expand=True)

        middle = ttk.Panedwindow(outer, orient="horizontal")
        middle.pack(fill="both", expand=True, pady=(8, 0))
        left = ttk.Frame(middle)
        right = ttk.Frame(middle)
        middle.add(left, weight=3)
        middle.add(right, weight=2)

        ttk.Label(left, text=T("game_text.your_text", "Your text (Enter starts a new line):")).pack(anchor="w")
        self.text = tk.Text(left, height=5, wrap="word", undo=True, font=("Segoe UI", 12))
        self.text.pack(fill="x")
        self.text.insert("1.0", T("game_text.sample", "Hello, Zoë!"))
        self.text.bind("<<Modified>>", self._text_modified)
        view = FlowRow(left)
        view.pack(fill="x", pady=(6, 0))
        preview = view.add(ttk.Frame(view))
        ttk.Label(preview, text=T("game_text.preview_on", "Preview on:")).pack(side="left")
        self.background_box = ttk.Combobox(preview, textvariable=self.background_var, state="readonly", width=20,
                                           values=[T(b[0]) for b in PREVIEW_BACKGROUNDS])
        self.background_box.pack(side="left", padx=4)
        self.background_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        zoom = view.add(ttk.Frame(view), gap=8)
        ttk.Label(zoom, text=T("game_text.zoom", "Zoom:")).pack(side="left")
        for z in ("1x", "2x", "4x"):
            ttk.Radiobutton(zoom, text=z, value=z, variable=self.zoom_var, command=self.refresh).pack(side="left")
        # Check boxes with long words are on lines of their own, wrapping in a narrow pane.
        wrap_to_width(ttk.Checkbutton(left, text=T("game_text.as_stock", "As the stock game shows it (without the "
                                                   "patch)"),
                                      variable=self.stock_var, command=self.refresh)).pack(fill="x", pady=(4, 0))
        override = FlowRow(left)
        override.pack(fill="x", pady=(4, 0))
        override.add(ttk.Checkbutton(override, text=T("game_text.as_unicode_font", "As Use Unicode Font draws it, "
                                                      "with:"), variable=self.unicode_var, command=self.refresh))
        faces = override.add(ttk.Combobox(override, textvariable=self.unicode_face_var, width=24,
                                          values=self._faces()), gap=4)
        faces.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        faces.bind("<Return>", lambda _e: self.refresh())
        # On a line of its own: beside the font box it ran past the window's edge.
        wrap_to_width(ttk.Checkbutton(left, text=T("game_text.color_emoji", "Color emoji (Segoe UI Emoji; off: black "
                                                   "and white, as with ColourEmoji=0)"),
                                      variable=self.colour_emoji_var, command=self._colour_emoji_changed)).pack(
            fill="x", pady=(4, 0))
        saving = ttk.LabelFrame(left, text=T("game_text.saving", "Saving"), padding=(10, 4))
        saving.pack(side="bottom", fill="x", pady=(6, 0))
        sizes = FlowRow(saving)
        sizes.pack(fill="x")
        sizes.add(ttk.Label(sizes, text=T("game_text.png_size", "PNG size:")))
        for label, value in ((T("game_text.game_size", "Game size"), "1x"), ("2x", "2x"), ("4x", "4x"),
                             (T("game_text.custom_size", "Custom:"), "custom")):
            sizes.add(ttk.Radiobutton(sizes, text=label, value=value, variable=self.size_var), gap=4)
        custom = sizes.add(ttk.Frame(sizes), gap=2)
        ttk.Entry(custom, textvariable=self.width_var, width=6).pack(side="left")
        ttk.Label(custom, text="x").pack(side="left", padx=2)
        ttk.Entry(custom, textvariable=self.height_var, width=6).pack(side="left")
        ttk.Label(custom, text=T("game_text.px", "px")).pack(side="left", padx=(2, 0))
        sizes.add(ttk.Checkbutton(sizes, text=T("game_text.trim", "Trim to the letters"), variable=self.trim_var),
                  gap=12)
        sizes.add(ttk.Button(sizes, text=T("game_text.save_png", "Save PNG..."), command=self.save_png), gap=12)
        wrap_to_width(ttk.Label(left, textvariable=self.info_var, justify="left")).pack(
            side="bottom", fill="x", pady=(4, 0))
        holder = ttk.Frame(left)
        holder.pack(fill="both", expand=True, pady=(6, 0))
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(holder, background="#ffffff", highlightthickness=1, highlightbackground="#c0c0c0")
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys = ttk.Scrollbar(holder, orient="vertical", command=self.canvas.yview)
        xs = ttk.Scrollbar(holder, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")

        wrap_to_width(ttk.Label(right, justify="left",
                                text=T("game_text.search_hint", "Accents and any character (search by name or by "
                                       "code, e.g. \"e acute\" or U+00E9):"))).pack(anchor="w", fill="x")
        row = ttk.Frame(right)
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text=T("game_text.search", "Search"), command=self.do_search).pack(side="right", padx=(4, 0))
        entry = ttk.Entry(row, textvariable=self.search_var, width=10)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _e: self.do_search())
        # Each button as wide as its name; they wrap onto a second line in a narrow pane.
        quick = FlowRow(right, gap=2, line_gap=2)
        quick.pack(fill="x", pady=(4, 0))
        for label, chars in QUICK:
            quick.add(ttk.Button(quick, text=T(label), width=0, command=lambda c=chars: self.show_chars(c)))
        made = wrap_to_width(ttk.Label(right, justify="left",
                                       text=T("game_text.made_hint", "(patcher-made) letters are made by the patcher "
                                              "in the font's own style, and the game shows them too when Render "
                                              "Unicode with In-Game Fonts is on.")))
        made.pack(side="bottom", anchor="w", fill="x", pady=(4, 0))
        ttk.Button(right, text=T("game_text.insert", "Insert"), command=self.insert_selected).pack(
            side="bottom", anchor="e", pady=(4, 0))
        box = ttk.Frame(right)
        box.pack(fill="both", expand=True, pady=(4, 0))
        self.result_list = tk.Listbox(box, font=("Segoe UI", 11), activestyle="dotbox")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.result_list.yview)
        self.result_list.configure(yscrollcommand=sb.set)
        self.result_list.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.result_list.bind("<Double-Button-1>", lambda _e: self.insert_selected())
        self.result_list.bind("<Return>", lambda _e: self.insert_selected())

    # ---------------------------------------------------------------- game folder and fonts
    def _fill_games(self) -> None:
        values = [str(g) for g in self.game_folders if (g / gf.EXE_NAME).is_file()]
        self.game_box.configure(values=values)
        if values and not self.game_var.get():
            self.game_var.set(values[0])
        self._game_changed()

    def choose_game(self) -> None:
        folder = filedialog.askdirectory(parent=self.window, title=T("game_text.choose_folder_title",
                                                                     "Choose the Virtual Families game folder"))
        if folder:
            self.game_var.set(folder)
            self._game_changed()

    def _game_changed(self) -> None:
        text = self.game_var.get().strip()
        self.fonts = None
        self.font_names = []
        if not text:
            self.status_var.set(T("game_text.choose_folder", "Choose the game folder (the one with Virtual "
                                  "Families.exe)."))
            self.font_box.configure(values=[])
            return
        try:
            self.fonts = gf.Fonts(Path(text))
            self.font_names = self.fonts.names()
        except (gf.FontError, OSError) as exc:
            self.status_var.set(str(exc))
            self.font_box.configure(values=[])
            return
        labels = []
        for name in self.font_names:
            try:
                labels.append(self.fonts.font(name).label)
            except gf.FontError:
                labels.append(name)
        self.font_box.configure(values=labels)
        self.font_var.set(labels[0] if labels else "")
        presets = [(T("game_text.preset_white", "White (the font as it is)"), 0xFFFFFFFF),
                   (T("game_text.preset_black", "Black"), 0xFF000000)]
        try:
            presets.append((T("game_text.preset_button", "The game's button text"),
                            self.fonts.button_colour() | 0xFF000000))
        except Exception:
            pass
        self.colour_presets = presets
        self.colour_box.configure(values=[p[0] for p in presets])
        self.colour_var.set(presets[0][0])
        self.colour = presets[0][1]
        self.status_var.set(T("game_text.font_count", "{count} fonts.", count=len(self.font_names)))
        self.refresh()

    def current_font(self) -> gf.GameFont | None:
        if not self.fonts or not self.font_names:
            return None
        index = max(self.font_box.current(), 0)            # the font picked, by its place in the list
        font = self.fonts.font(self.font_names[index])
        if self.unicode_var.get() and font.style is not None:
            face = self.unicode_face_var.get().strip() or "Segoe UI"
            key = (font.name, face)
            if key not in self._overrides:
                self._overrides[key] = font.with_unicode_font(face)
            return self._overrides[key]
        return font

    @staticmethod
    def _faces() -> list[str]:
        try:
            import vf1_unicode_font
            return vf1_unicode_font.installed_faces()
        except Exception:
            return ["Segoe UI"]

    def _colour_emoji_changed(self) -> None:
        """Colour emoji on or off for every font the preview has made (the pictures are made again)."""
        on = bool(self.colour_emoji_var.get())
        fonts = list(self.fonts._fonts.values()) if self.fonts else []
        for f in fonts + list(self._overrides.values()):
            f.colour_emoji = on
            f._made.clear()
        self.refresh()

    # ---------------------------------------------------------------- colour
    def _colour_chosen(self) -> None:
        presets = getattr(self, "colour_presets", [])
        index = self.colour_box.current()                  # the preset picked, by its place in the list
        if 0 <= index < len(presets):
            self.colour = presets[index][1]
        self.refresh()

    def pick_colour(self) -> None:
        r, g, b = self.colour & 0xFF, (self.colour >> 8) & 0xFF, (self.colour >> 16) & 0xFF
        chosen = colorchooser.askcolor(color=f"#{r:02x}{g:02x}{b:02x}", parent=self.window,
                                       title=T("game_text.text_color", "Text color"))
        if chosen and chosen[0]:
            r, g, b = (int(v) for v in chosen[0])
            self.colour = 0xFF000000 | r | g << 8 | b << 16
            self.colour_var.set(f"#{r:02X}{g:02X}{b:02X}")
            self.refresh()

    def effective_colour(self) -> int:
        try:
            alpha = max(1, min(255, int(self.alpha_var.get())))
        except ValueError:
            alpha = 255
        return (self.colour & 0xFFFFFF) | alpha << 24

    # ---------------------------------------------------------------- text and preview
    def text_value(self) -> str:
        return self.text.get("1.0", "end-1c")

    def _text_modified(self, _event=None) -> None:
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.refresh_soon()

    def refresh_soon(self) -> None:
        if self._pending is not None:
            self.window.after_cancel(self._pending)
        self._pending = self.window.after(150, self.refresh)

    def picture(self) -> pi.Image | None:
        font = self.current_font()
        if font is None:
            return None
        text = self.text_value()
        if self.stock_var.get():
            return stock_picture(font, text, self.effective_colour())
        return font.render(text, self.effective_colour())

    def refresh(self) -> None:
        self._pending = None
        font = self.current_font()
        self.canvas.delete("all")
        if font is None:
            self.info_var.set("")
            return
        image = self.picture()
        index = self.background_box.current()
        background = PREVIEW_BACKGROUNDS[index][1] if index >= 0 else None
        shown = over(background, image).scaled(int(self.zoom_var.get()[0]))
        self._photo = tk.PhotoImage(master=self.window, data=__import__("base64").b64encode(shown.to_png()))
        self.canvas.create_image(4, 4, image=self._photo, anchor="nw")
        self.canvas.configure(scrollregion=(0, 0, shown.width + 8, shown.height + 8))
        text = self.text_value()
        kinds: dict[str, int] = {}
        for letter in font.letters(text):
            if letter == "\n":
                continue
            kind = font.glyph(letter).kind
            kinds[kind] = kinds.get(kind, 0) + 1
        parts = [T("game_text.info_size", "{width} x {height} pixels at game size", width=image.width,
                   height=image.height),
                 T("game_text.info_characters", "{count} characters", count=vf1_text.char_count(text)),
                 T("game_text.info_bytes", "{count} bytes in a save", count=len(vf1_text.encode(text)))]
        made = ", ".join(f"{n} {kind_words(k)}" for k, n in kinds.items() if k != "game")
        if made:
            parts.append(T("game_text.info_letters", "letters: {kinds}", kinds=made))
        if kinds.get("missing"):
            parts.append(T("game_text.info_box", "a box is a letter no font on this computer has"))
        self.info_var.set("; ".join(parts) + ".")

    # ---------------------------------------------------------------- characters
    def do_search(self) -> None:
        self.show_results(search(self.search_var.get()))

    def show_chars(self, chars: str) -> None:
        cps = []
        for c in chars:
            if c != " " and ord(c) not in cps:
                cps.append(ord(c))
        self.show_results(cps)

    def show_results(self, cps: list[int]) -> None:
        self.results = cps
        self.result_list.delete(0, "end")
        font = self.current_font()
        for cp in cps:
            self.result_list.insert("end", describe(font, cp) if font else f"U+{cp:04X} {chr(cp)}")
        if not cps:
            self.result_list.insert("end", T("game_text.nothing_found", "Nothing found."))

    def insert_selected(self) -> None:
        picked = self.result_list.curselection()
        if not picked or picked[0] >= len(self.results):
            return
        self.insert_text(chr(self.results[picked[0]]))

    def insert_text(self, text: str) -> None:
        self.text.insert("insert", text)
        self.text.focus_set()
        self.refresh_soon()

    # ---------------------------------------------------------------- saving
    def save_png(self, path: str | None = None) -> Path | None:
        image = self.picture()
        if image is None:
            self._message("error", T("game_text.folder_first", "Choose the game folder first."))
            return None
        try:
            options = export_options(self.size_var.get(), self.width_var.get(), self.height_var.get(),
                                     self.trim_var.get())
        except pi.PictureError as exc:
            self._message("error", str(exc))
            return None
        if path is None:
            stem = pi.safe_file_name(self.text_value().split("\n", 1)[0] or "Game text", 40)
            path = filedialog.asksaveasfilename(parent=self.window, title=T("game_text.save_title", "Save PNG"),
                                                defaultextension=".png", initialfile=f"{stem}.png",
                                                filetypes=[(T("game_text.png_picture", "PNG picture"), "*.png")])
            if not path:
                return None
        try:
            saved = save_text_png(image, path, **options)
        except (pi.PictureError, OSError) as exc:
            self._message("error", str(exc))
            return None
        self.status_var.set(T("game_text.saved", "Saved {path}", path=saved))
        return saved

    def _message(self, kind: str, text: str) -> None:
        self.last_message = text
        if self.quiet:
            return
        (messagebox.showerror if kind == "error" else messagebox.showinfo)(T(TITLE), text, parent=self.window)

    def _help(self) -> None:
        if self.show_help is not None:
            self.show_help()

    def close(self) -> None:
        global _open_window
        if _open_window is self:
            _open_window = None
        if _still_open(self.window):
            self.window.destroy()
