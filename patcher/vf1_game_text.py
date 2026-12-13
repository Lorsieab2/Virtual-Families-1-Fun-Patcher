"""Picture Studio's "Text" tab (vf1_picture_maker adds it between Make your own and Everything; the Tools tab's
"Game Text..." opens Picture Studio on it, as the Virtual Villagers patcher's does; it was a window of its own, "Game
Text"): type anything, in any of Virtual Families 1's fonts, see it drawn exactly as the game draws text, and save it
as a PNG with a clear background. Laid out as the Virtual Villagers patcher's Text tab (vv_pictures_text_tab.py), as
the Virtual Families 2 port does it: Font, Align, Color with Opacity, "Outline the letters that are not the game's own
(preview only)" with its legend, a sample with accents and Clear, the name-fit line ("As a family member's name:
..."), the Background list.

* Font: the game's four fonts (what each is used for), then the ten font sheets in the game's Images folder
  that the game never draws, "(unused in the game; metrics not from the game)": their glyph boxes were
  found from the sheet (scripts/build_vf1_glyphs.py).
* Color: the game tints its white letters by ANDing every pixel with the color (vf1_game_fonts); Opacity below 255
  is drawn as the game's BlitRectWithAlpha draws it. The game draws no outline or shadow of its own.
* Characters: search by name ("e acute", "hiragana ka") or code point ("U+00E9", "e9"); every result says
  whether the font has it ("game"), the patcher made it ("patcher-made"), Windows draws it in the font's
  style ("drawn by Windows: <face>") or nothing can ("missing": the box).
* The preview is the game's own layout (vf1_game_fonts: every box, every advance), with the letters
  Render Unicode with In-Game Fonts adds; "As the stock game shows it" draws the same name's UTF-8 bytes
  as the game does without the patch; "As Use Unicode Font draws it" in the face chosen.
* Save PNG: at Picture Studio's PNG size and margin (cut to the letters with a small clear margin, or none; the
  game's size, 2x or 4x crisp, or any width and height smooth), or with "Keep the game's box" the game's own box
  (its width and lines).

The fonts come from the pictures Picture Studio reads (its copy of the game folder's font pictures and exe, in
Picture Studio Pictures); nothing is written but the PNGs the player saves.
"""
from __future__ import annotations

import contextlib
import tkinter as tk
import unicodedata
from functools import lru_cache
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

import scroll_both
import vf1_game_fonts as gf
import vf1_picture_image as pi
import vf1_text
from vf1_scrollbars import FlowRow, horizontal_bar, wrap_to_width
from vf1_window_text import T, W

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


# --------------------------------------------------------------------------- the Text tab
# Laid out as the Virtual Villagers patcher's Text tab (vv_pictures_text_tab.py), as the Virtual Families 2 port
# (vf2_text_tool.py) does it, with this tool's own: the unused-font sheets, the Use Unicode Font face, Color emoji,
# the character pane and the zoom.
TAB_TITLE = W("game_text.tab", "Text")
PREVIEW_W, PREVIEW_H = 560, 300                  # the preview, as the Virtual Villagers patcher's
DEBOUNCE_MS = 150
# VV's sample with accents (vv_pictures_text_tab.py SAMPLE), with this game's welcome
SAMPLE = W("game_text.sample", "Welcome home!\nCafé à la crème, Łódź, Ångström")
# Align (vv_pictures_text.py ALIGNMENTS). Virtual Families 1 draws centered text too: a label centered on a spot
# (the main menu's current player on x = 418, the status lines on x = 400: docs/UNICODE_TEXT.md) and an event's
# title (x - width / 2, its body draw 0x419D70: native/vf1fun/ingame_wrap.h). A centered label is measured by its
# widest line (GetWidth 0x402320) and DrawString 0x409660 starts every line at the same x, so "Centered (the
# game's ...)" draws as Left; "Center each line" is the event title's way, one line at a time. Right-aligned text was
# found nowhere in the game: offered as the Virtual Villagers and Virtual Families 2 patchers offer it.
ALIGN_LEFT, ALIGN_CENTER, ALIGN_CENTER_LINES, ALIGN_RIGHT = "left", "center", "center-lines", "right"
ALIGNMENTS = ((ALIGN_LEFT, W("game_text.align_left", "Left (the game's text draw)")),
              (ALIGN_CENTER, W("game_text.align_center", "Centered (the game's: every line starts where the widest "
                                                         "starts)")),
              (ALIGN_CENTER_LINES, W("game_text.align_center_lines", "Center each line (as the game centers an "
                                                                     "event's title)")),
              (ALIGN_RIGHT, W("game_text.align_right", "Right")))
CUSTOM = W("game_text.custom_color", "Custom color...")
# VV's backgrounds (vv_pictures_text_tab.py BACKGROUNDS), then the clear checkerboard; read by their place.
BACKGROUNDS = ((W("game_text.background_dark", "Dark"), (0x2D, 0x3B, 0x4C)),
               (W("game_text.background_light", "Light"), (0xF4, 0xF1, 0xE8)),
               (W("game_text.background_grass", "Grass green"), (0x4E, 0x7A, 0x3A)),
               (W("game_text.background_black", "Black"), (0, 0, 0)),
               (W("game_text.background_white", "White"), (255, 255, 255)),
               (W("game_text.background_checks", "Clear (checkerboard)"), None))
# "Outline the letters that are not the game's own (preview only)": VV's dotted boxes and legend
# (vv_pictures_text_tab.py MARK_COLOURS), for this game's kinds of letter (vf1_game_fonts.Glyph.kind).
MARK_COLORS = {"patcher-made": "#2a6fdb", "drawn by Windows": "#e07800", "color emoji": "#a040d0",
               "missing": "#d02020"}
LEGEND = (("patcher-made", W("game_text.legend_made", "patcher-made")),
          ("drawn by Windows", W("game_text.legend_generated", "generated")),
          ("color emoji", W("game_text.legend_emoji", "emoji")))
NOTE = W("game_text.note", "Letters the game's font has are drawn from the game's own picture, exactly where the "
         "game puts them. Anything else is made in the font's style: a patcher-made letter, or a letter from a "
         "Windows font shaded to match, emoji in full color.")
NO_FONTS = W("game_text.no_fonts", "The game's fonts were not found: click \"Find game...\".")

# The name-fit line under the text box (vv_pictures_text_tab.py _show_name_fit, as vf2_text_tool.py name_fit): how
# many bytes the text takes as a family member's name as the game stores it (vf1_text.encode), against the limit the
# game will have, from the patcher's own "Render Unicode with In-Game Fonts" and "Use Unicode Font" rows as ticked
# now (patcher/manifest.json). Either ticked: every name box's own limit, vf1_text.NAME_BOX_BYTES (a name longer
# than the save's field is kept as its short form, the whole name beside the save: vf1_names). Neither: the stock
# game's, vf1_names.MEMBER_ROOM (a family member's name: GetText(.., 0x13) keeps 18 bytes). Without the patcher's
# rows the line gives both, red past the stock game's.
UNICODE_SETTINGS = ("RenderUnicodeInGameFonts", "UseUnicodeFont")
STOCK_GAME = W("game_text.stock_game", "the stock game")
EITHER_SETTING = W("game_text.either_setting", "Render Unicode with In-Game Fonts or Use Unicode Font")


def name_limits() -> tuple[tuple[str, int], ...]:
    import vf1_names
    return ((T(STOCK_GAME), vf1_names.MEMBER_ROOM), (T(EITHER_SETTING), vf1_text.NAME_BOX_BYTES))


def name_limit(patcher) -> tuple[str, int] | None:
    """(what, bytes): the name limit the patcher window `patcher` will patch, from its "Render Unicode with In-Game
    Fonts" and "Use Unicode Font" rows as ticked now (its setting_vars; the row's own label names it); None when it
    has neither row."""
    import vf1_names
    from vf1_window_text import setting_label
    rows = getattr(patcher, "setting_vars", None) or {}
    found = False
    for setting_id in UNICODE_SETTINGS:
        var = rows.get(setting_id)
        if var is None:
            continue
        found = True
        try:
            ticked = bool(var.get())
        except (tk.TclError, ValueError):
            ticked = False
        if ticked:
            setting = (getattr(patcher, "settings", None) or {}).get(setting_id)
            return (setting_label(setting) if setting is not None else setting_id), vf1_text.NAME_BOX_BYTES
    return (T(STOCK_GAME), vf1_names.MEMBER_ROOM) if found else None


def name_fit(text: str, limit: tuple[str, int] | None = None) -> tuple[str, bool]:
    """(line, too long): the name-fit line, in the Virtual Villagers patcher's words, for `limit` (name_limit's
    (what, bytes)), and whether the text cannot be a family member's name there (or is more than one line). Without a
    limit: both name_limits(), too long past the stock game's."""
    used = len(vf1_text.encode(text))
    lines = "\n" in text
    head = T("game_text.name_head", "As a family member's name: {count} bytes as the game stores it",
             count=f"{used:,}")
    if limit is not None:
        what, most = limit
        fit = (T("game_text.one_line", "a name is one line") if lines else T("game_text.fits", "fits")
               if used <= most else T("game_text.too_long", "too long"))
        return T("game_text.name_fit", "{head} ({what} holds {most}); {fit}.", head=head, what=what,
                 most=f"{most:,}", fit=fit), used > most or lines
    limits = name_limits()
    over = [f"{label} ({most:,})" for label, most in limits if used > most]
    fits = [f"{label} ({most:,})" for label, most in limits if used <= most]
    if lines:
        fit = T("game_text.one_line", "a name is one line")
    elif not over:
        fit = T("game_text.fits_all", "fits {limits}", limits=T("game_text.and", " and ").join(fits))
    else:
        fit = T("game_text.too_long_for", "too long for {limits}", limits=", ".join(over))
        if fits:
            fit += "; " + T("game_text.fits_all", "fits {limits}", limits=T("game_text.and", " and ").join(fits))
    return T("game_text.name_fit_both", "{head}; {fit}.", head=head, fit=fit), used > limits[0][1] or lines


def render_placed(font: gf.GameFont, text: str, colour: int, align: str = ALIGN_LEFT) -> tuple[pi.Image, list]:
    """(picture, boxes): the text as the game draws it (GameFont.render: DrawString's layout), its lines placed by
    `align` (left and the game's centered: exactly that picture); `boxes` is (x, y, width, height, kind) of every
    letter drawn, for the preview's outlines."""
    if align not in (ALIGN_CENTER_LINES, ALIGN_RIGHT):
        image = font.render(text, colour)
        boxes = [(x, y, g.width, font.height, g.kind) for g, x, y in font.layout(text)]
        return image, boxes
    lines = text.split("\n")
    widths = [font.width(line) for line in lines]
    widest = max(widths + [1])
    image = pi.Image(widest, font.height * len(lines))
    boxes = []
    for k, line in enumerate(lines):
        x = widest // 2 - widths[k] // 2 if align == ALIGN_CENTER_LINES else widest - widths[k]
        for g, gx, gy in font.layout(line, x, k * font.height):
            gf.paint(image, g.image, gx, gy, colour, keep_colours=g.colour)
            boxes.append((gx, gy, g.width, font.height, g.kind))
    return image, boxes


def add_tab(maker, notebook: ttk.Notebook) -> "TextTab":
    """Add the Text tab to Picture Studio's notebook (vf1_picture_maker builds it between Make your own and
    Everything)."""
    tab = TextTab(maker, notebook)
    maker.text_tab = tab
    return tab


class TextTab:
    """Picture Studio's "Text" tab (the Tools tab's "Game Text..." opens Picture Studio on it)."""

    def __init__(self, maker, notebook: ttk.Notebook) -> None:
        self.maker = maker
        self.window = v = maker.window
        self.frame = ttk.Frame(notebook, padding=6)
        notebook.add(self.frame, text=T(TAB_TITLE))
        self.font_var = tk.StringVar(master=v)
        self.align_var = tk.StringVar(master=v, value=T(ALIGNMENTS[0][1]))
        self.color_var = tk.StringVar(master=v)
        self.opacity_var = tk.StringVar(master=v, value="255")
        self.background_var = tk.StringVar(master=v, value=T(BACKGROUNDS[0][0]))
        self.zoom_var = tk.StringVar(master=v, value="2x")
        self.mark_var = tk.BooleanVar(master=v, value=True)
        self.stock_var = tk.BooleanVar(master=v, value=False)
        self.unicode_var = tk.BooleanVar(master=v, value=False)
        self.unicode_face_var = tk.StringVar(master=v, value="Segoe UI")
        self.color_emoji_var = tk.BooleanVar(master=v, value=True)
        self.keep_box_var = tk.BooleanVar(master=v, value=False)
        self.search_var = tk.StringVar(master=v)
        self.info_var = tk.StringVar(master=v)
        self.fonts: gf.Fonts | None = None
        self.fonts_from: Path | None | bool = False   # the folder the fonts were read from (False: not yet)
        self.font_names: list[str] = []
        self.problem = ""
        self.color_presets: list[tuple[str, int]] = []
        self.custom_color = 0xFFFFFFFF
        self.image: pi.Image | None = None           # the picture shown, at the game's size, clear
        self.boxes: list = []
        self.results: list[int] = []
        self._overrides: dict = {}
        self._pending = None
        self._photo = None
        self.patcher = None                           # the patcher window whose Unicode rows set the name limit
        self._traces: list = []
        self._build()
        self.text.insert("1.0", T(SAMPLE))
        self.text.edit_modified(False)
        self.load_fonts()

    # ---------------------------------------------------------------- layout
    def _build(self) -> None:
        f = self.frame
        right = ttk.Frame(f, padding=(10, 0, 0, 0))
        right.pack(side="right", fill="y")             # first, so the left side gives way when the window is small
        left = ttk.Frame(f)
        left.pack(side="left", fill="both", expand=True)

        rows = ttk.Frame(left)
        rows.pack(fill="x")
        rows.columnconfigure(1, weight=1)
        ttk.Label(rows, text=T("game_text.font", "Font:")).grid(row=0, column=0, sticky="w")
        self.font_box = ttk.Combobox(rows, textvariable=self.font_var, state="readonly", width=44)
        self.font_box.grid(row=0, column=1, sticky="w", padx=4)
        self.font_box.bind("<<ComboboxSelected>>", lambda _e: self._font_changed())
        ttk.Label(rows, text=T("game_text.align", "Align:")).grid(row=1, column=0, sticky="w", pady=(6, 0))
        labels = [T(label) for _k, label in ALIGNMENTS]
        self.align_box = ttk.Combobox(rows, textvariable=self.align_var, state="readonly", values=labels,
                                      width=max(len(label) for label in labels) + 2)
        self.align_box.grid(row=1, column=1, sticky="w", padx=4, pady=(6, 0))
        self.align_box.bind("<<ComboboxSelected>>", lambda _e: self.schedule())
        ttk.Label(rows, text=T("game_text.color", "Color:")).grid(row=2, column=0, sticky="nw", pady=(6, 0))
        colors = FlowRow(rows)
        colors.grid(row=2, column=1, sticky="ew", padx=4, pady=(6, 0))
        self.color_box = colors.add(ttk.Combobox(colors, textvariable=self.color_var, state="readonly", width=30))
        self.color_box.bind("<<ComboboxSelected>>", lambda _e: self._color_picked())
        self.swatch = colors.add(tk.Label(colors, width=3, relief="solid", borderwidth=1, background="#ffffff"))
        opacity = colors.add(ttk.Frame(colors), gap=10)
        ttk.Label(opacity, text=T("game_text.opacity", "Opacity:")).pack(side="left")
        spin = ttk.Spinbox(opacity, from_=1, to=255, width=4, textvariable=self.opacity_var, command=self.schedule)
        spin.pack(side="left", padx=(4, 0))
        spin.bind("<KeyRelease>", lambda _e: self.schedule())

        wrap_to_width(ttk.Checkbutton(left, text=T("game_text.outline", "Outline the letters that are not the game's "
                                                   "own (preview only)"), variable=self.mark_var,
                                      command=self._show)).pack(fill="x", pady=(6, 0))
        wrap_to_width(ttk.Checkbutton(left, text=T("game_text.as_stock", "As the stock game shows it (without the "
                                                   "patch)"), variable=self.stock_var,
                                      command=lambda: self._exclusive(self.stock_var, self.unicode_var))).pack(
            fill="x", pady=(2, 0))
        override = FlowRow(left)
        override.pack(fill="x", pady=(2, 0))
        override.add(ttk.Checkbutton(override, text=T("game_text.as_unicode_font", "As Use Unicode Font draws it, "
                                                      "with:"), variable=self.unicode_var,
                                     command=lambda: self._exclusive(self.unicode_var, self.stock_var)))
        faces = override.add(ttk.Combobox(override, textvariable=self.unicode_face_var, width=24,
                                          values=self._faces()), gap=4)
        faces.bind("<<ComboboxSelected>>", lambda _e: self._font_changed())
        faces.bind("<Return>", lambda _e: self._font_changed())
        wrap_to_width(ttk.Checkbutton(left, text=T("game_text.color_emoji", "Color emoji (Segoe UI Emoji; off: black "
                                                   "and white, as with ColourEmoji=0)"),
                                      variable=self.color_emoji_var, command=self._color_emoji_changed)).pack(
            fill="x", pady=(2, 0))

        box = ttk.Frame(left)
        box.pack(fill="x", pady=(8, 0))
        self.text = tk.Text(box, height=5, width=60, wrap="none", undo=True, font=("Segoe UI", 11))
        bar = scroll_both.AlwaysScrollbar(box, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="x", expand=True)
        self.text_hbar = horizontal_bar(self.text)    # its lines do not wrap
        self.text.bind("<<Modified>>", self._modified)
        buttons = ttk.Frame(left)
        buttons.pack(fill="x", pady=(6, 0))
        ttk.Button(buttons, text=T("game_text.clear", "Clear"), command=lambda: self.set_text("")).pack(side="left")
        self.name_label = wrap_to_width(ttk.Label(left, text="", justify="left"))
        self.name_label.pack(fill="x", pady=(6, 0))
        wrap_to_width(ttk.Label(left, text=T(NOTE), justify="left", foreground="#555555")).pack(fill="x",
                                                                                               pady=(4, 0))
        self._build_characters(left)

        top = FlowRow(right)
        top.pack(fill="x")
        background = top.add(ttk.Frame(top))
        ttk.Label(background, text=T("game_text.background", "Background:")).pack(side="left")
        names = [T(name) for name, _c in BACKGROUNDS]
        self.background_box = ttk.Combobox(background, textvariable=self.background_var, state="readonly",
                                           values=names, width=max(len(n) for n in names) + 2)
        self.background_box.pack(side="left", padx=(4, 0))
        self.background_box.bind("<<ComboboxSelected>>", lambda _e: self._show())
        zoom = top.add(ttk.Frame(top), gap=12)
        ttk.Label(zoom, text=T("game_text.zoom", "Zoom:")).pack(side="left")
        for z in ("1x", "2x", "4x"):
            ttk.Radiobutton(zoom, text=z, value=z, variable=self.zoom_var, command=self._show).pack(side="left",
                                                                                                   padx=(4, 0))
        holder = ttk.Frame(right)
        holder.pack(fill="both", expand=True, pady=(6, 0))
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(holder, width=PREVIEW_W, height=PREVIEW_H, highlightthickness=1,
                                highlightbackground="#c0c0c0", background="#2d3b4c")
        ys = scroll_both.AlwaysScrollbar(holder, orient="vertical", command=self.canvas.yview)
        xs = scroll_both.AlwaysScrollbar(holder, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self.info = wrap_to_width(ttk.Label(right, textvariable=self.info_var, justify="left"), within=holder)
        self.info.pack(fill="x", pady=(6, 0))
        legend = ttk.Frame(right)
        legend.pack(anchor="w", pady=(2, 0))
        for kind, label in LEGEND:
            tk.Label(legend, text="  ", background=MARK_COLORS[kind]).pack(side="left")
            ttk.Label(legend, text=T(label)).pack(side="left", padx=(3, 10))
        wrap_to_width(ttk.Checkbutton(right, text=T("game_text.keep_box", "Keep the game's box (its width and lines, "
                                                    "not cut to the letters)"), variable=self.keep_box_var),
                      within=holder).pack(fill="x", pady=(8, 0))
        ttk.Button(right, text=T("game_text.save_png", "Save PNG..."), command=self.save).pack(anchor="w",
                                                                                               pady=(6, 0))

    def _build_characters(self, parent) -> None:
        """The character pane: accents and any character, by name or code, each saying where its letter comes
        from."""
        pane = ttk.LabelFrame(parent, text=T("game_text.characters", "Characters"), padding=(8, 4))
        pane.pack(fill="both", expand=True, pady=(8, 0))
        wrap_to_width(ttk.Label(pane, justify="left",
                                text=T("game_text.search_hint", "Accents and any character (search by name or by "
                                       "code, e.g. \"e acute\" or U+00E9):"))).pack(anchor="w", fill="x")
        row = ttk.Frame(pane)
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text=T("game_text.search", "Search"), command=self.do_search).pack(side="right", padx=(4, 0))
        entry = ttk.Entry(row, textvariable=self.search_var, width=10)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _e: self.do_search())
        quick = FlowRow(pane, gap=2, line_gap=2)
        quick.pack(fill="x", pady=(4, 0))
        for label, chars in QUICK:
            quick.add(ttk.Button(quick, text=T(label), width=0, command=lambda c=chars: self.show_chars(c)))
        made = wrap_to_width(ttk.Label(pane, justify="left",
                                       text=T("game_text.made_hint", "(patcher-made) letters are made by the patcher "
                                              "in the font's own style, and the game shows them too when Render "
                                              "Unicode with In-Game Fonts is on.")))
        made.pack(side="bottom", anchor="w", fill="x", pady=(4, 0))
        ttk.Button(pane, text=T("game_text.insert", "Insert"), command=self.insert_selected).pack(
            side="bottom", anchor="e", pady=(4, 0))
        box = ttk.Frame(pane)
        box.pack(fill="both", expand=True, pady=(4, 0))
        self.result_list = tk.Listbox(box, font=("Segoe UI", 11), activestyle="dotbox", height=6)
        sb = scroll_both.AlwaysScrollbar(box, orient="vertical", command=self.result_list.yview)
        self.result_list.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.result_list.pack(side="left", fill="both", expand=True)
        horizontal_bar(self.result_list)
        self.result_list.bind("<Double-Button-1>", lambda _e: self.insert_selected())
        self.result_list.bind("<Return>", lambda _e: self.insert_selected())

    # ---------------------------------------------------------------- the patcher's Unicode rows
    def follow_patcher(self, patcher) -> None:
        """Take the name limit from the patcher window's "Render Unicode with In-Game Fonts" and "Use Unicode Font"
        rows (name_limit), and say it again whenever either is ticked or unticked."""
        self.patcher = patcher
        self._show_name_fit()

    def _watch_rows(self) -> None:
        rows = getattr(self.patcher, "setting_vars", None) or {}
        watched = [var for var, _name in self._traces]
        for setting_id in UNICODE_SETTINGS:
            var = rows.get(setting_id)
            if var is not None and not any(var is w for w in watched):
                with contextlib.suppress(tk.TclError, AttributeError):
                    self._traces.append((var, var.trace_add("write", lambda *_a: self._show_name_fit())))

    def shown(self) -> None:
        """The tab was brought to the front: the patcher's rows may have changed."""
        self._show_name_fit()

    def close(self) -> None:
        for var, name in self._traces:
            with contextlib.suppress(tk.TclError):
                var.trace_remove("write", name)
        self._traces = []
        if self._pending is not None:
            with contextlib.suppress(tk.TclError):
                self.window.after_cancel(self._pending)
            self._pending = None

    # ---------------------------------------------------------------- the fonts: from the pictures Picture Studio reads
    def load_fonts(self, again: bool = False) -> None:
        """The game's fonts (and the unused sheets), from the folder Picture Studio's pictures come from (its copy in
        Picture Studio Pictures holds the font pictures and the game's exe, whose glyph tables they need); `again`
        after the copy was made again."""
        folder = self.maker.source.folder
        if folder == self.fonts_from and not again:
            return
        self.fonts_from = folder
        self.fonts, self.font_names, self._overrides, self.problem = None, [], {}, ""
        if folder is not None:
            try:
                self.fonts = gf.Fonts(Path(folder))
                self.font_names = self.fonts.names()
            except (gf.FontError, OSError) as exc:
                self.fonts, self.font_names = None, []
                self.problem = T("game_text.fonts_not_read", "The fonts could not be read ({error}).", error=exc)
        labels = []
        for name in self.font_names:
            try:
                labels.append(self.fonts.font(name).label)
            except (gf.FontError, OSError, pi.PictureError):
                labels.append(name)
        self.font_box.configure(values=labels)
        self.font_var.set(labels[0] if labels else "")
        presets = [(T("game_text.preset_white", "White (the font as it is)"), 0xFFFFFFFF),
                   (T("game_text.preset_black", "Black"), 0xFF000000)]
        if self.fonts is not None:
            with contextlib.suppress(Exception):
                presets.append((T("game_text.preset_button", "The game's button text"),
                                self.fonts.button_colour() | 0xFF000000))
        self.color_presets = presets
        self.color_box.configure(values=[p[0] for p in presets] + [T(CUSTOM)])
        if self.color_var.get() not in self.color_box.cget("values"):
            self.color_var.set(presets[0][0])
        self._font_changed()

    def font_name(self) -> str | None:
        index = self.font_box.current()                # the font picked, by its place in the list
        if not self.font_names:
            return None
        return self.font_names[index] if 0 <= index < len(self.font_names) else self.font_names[0]

    def current_font(self) -> gf.GameFont | None:
        """The chosen font; with "As Use Unicode Font draws it" ticked, that font as Use Unicode Font draws it in the
        chosen face (GameFont.with_unicode_font)."""
        name = self.font_name()
        if self.fonts is None or name is None:
            return None
        try:
            font = self.fonts.font(name)
        except (gf.FontError, OSError, pi.PictureError) as exc:
            self.problem = str(exc)
            return None
        font.colour_emoji = bool(self.color_emoji_var.get())
        if self.unicode_var.get() and font.style is not None:
            face = self.unicode_face_var.get().strip() or "Segoe UI"
            key = (font.name, face)
            if key not in self._overrides:
                self._overrides[key] = font.with_unicode_font(face)
            self._overrides[key].colour_emoji = font.colour_emoji
            return self._overrides[key]
        return font

    @staticmethod
    def _faces() -> list[str]:
        try:
            import vf1_unicode_font
            return vf1_unicode_font.installed_faces()
        except Exception:
            return ["Segoe UI"]

    def _exclusive(self, ticked: tk.BooleanVar, other: tk.BooleanVar) -> None:
        """The two "as the game draws it" views exclude each other (as the Virtual Villagers patcher's)."""
        if ticked.get():
            other.set(False)
        self._font_changed()

    def _font_changed(self) -> None:
        if self.results:
            self.show_results(self.results)
        self.refresh()

    def _color_emoji_changed(self) -> None:
        """Color emoji on or off for every font the preview has made (the pictures are made again)."""
        on = bool(self.color_emoji_var.get())
        fonts = list(self.fonts._fonts.values()) if self.fonts else []
        for font in fonts + list(self._overrides.values()):
            font.colour_emoji = on
            font._made.clear()
        self.refresh()

    # ---------------------------------------------------------------- color and opacity
    def color(self) -> int:
        """The color chosen (0xAABBGGRR as the game's), its alpha the opacity: 1 (see-through) to 255 (solid), drawn
        as the game's BlitRectWithAlpha draws it."""
        index = self.color_box.current()
        rgb = self.color_presets[index][1] if 0 <= index < len(self.color_presets) else self.custom_color
        return (rgb & 0xFFFFFF) | self.opacity() << 24

    def opacity(self) -> int:
        try:
            return max(1, min(255, int(self.opacity_var.get())))
        except ValueError:
            return 255

    def _color_picked(self, chosen=None) -> None:
        if self.color_box.current() == len(self.color_presets):          # Custom color...
            if chosen is None:
                c = self.custom_color
                with contextlib.suppress(tk.TclError):
                    picked = colorchooser.askcolor(color="#%02x%02x%02x" % (c & 0xFF, c >> 8 & 0xFF, c >> 16 & 0xFF),
                                                   parent=self.window, title=T("game_text.text_color", "Text color"))
                    chosen = picked[0] if picked else None
            if chosen:
                r, g, b = (int(round(v)) for v in tuple(chosen)[:3])
                self.custom_color = 0xFF000000 | r | g << 8 | b << 16
        c = self.color()
        self.swatch.configure(background="#%02x%02x%02x" % (c & 0xFF, c >> 8 & 0xFF, c >> 16 & 0xFF))
        self.refresh()

    def align(self) -> str:
        index = self.align_box.current()                # by its place in the list
        return ALIGNMENTS[index][0] if 0 <= index < len(ALIGNMENTS) else ALIGN_LEFT

    # ---------------------------------------------------------------- the text
    def text_value(self) -> str:
        return self.text.get("1.0", "end-1c")

    def set_text(self, value: str) -> None:
        self.text.delete("1.0", "end")
        self.text.insert("1.0", value)
        self.refresh()

    def insert_text(self, value: str) -> None:
        self.text.insert("insert", value)
        with contextlib.suppress(tk.TclError):
            self.text.focus_set()
        self.schedule()

    def _modified(self, _event=None) -> None:
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.schedule()

    def schedule(self) -> None:
        """Redraw a moment after the last change (typing stays smooth)."""
        if self._pending is not None:
            with contextlib.suppress(tk.TclError):
                self.window.after_cancel(self._pending)
        with contextlib.suppress(tk.TclError):
            self._pending = self.window.after(DEBOUNCE_MS, self.refresh)

    def _show_name_fit(self) -> None:
        limit = None
        if self.patcher is not None:
            self._watch_rows()
            limit = name_limit(self.patcher)
        line, too_long = name_fit(self.text_value(), limit)
        self.name_label.configure(text=line, foreground="#a01010" if too_long else "")

    # ---------------------------------------------------------------- drawing
    def picture(self) -> pi.Image | None:
        font = self.current_font()
        if font is None:
            return None
        if self.stock_var.get():
            return stock_picture(font, self.text_value(), self.color())
        return render_placed(font, self.text_value(), self.color(), self.align())[0]

    def refresh(self) -> None:
        """Draw the text again and say what it holds."""
        self._pending = None
        self._show_name_fit()
        text = self.text_value()
        font = self.current_font()
        self.image, self.boxes = None, []
        if font is None:
            self.info_var.set(self.problem or T(NO_FONTS))
        else:
            try:
                if self.stock_var.get():
                    self.image = stock_picture(font, text, self.color())
                else:
                    self.image, self.boxes = render_placed(font, text, self.color(), self.align())
            except (OSError, pi.PictureError, ValueError, gf.FontError) as exc:
                self.info_var.set(T("picture_maker.cannot_draw", "This cannot be drawn: {error}", error=exc))
            else:
                self.info_var.set(self._summary(font, text))
        if self.image is None:
            self.maker.shown.pop("text", None)
        else:
            self.maker.shown["text"] = self.image
        self._show()

    def _summary(self, font: gf.GameFont, text: str) -> str:
        kinds: dict[str, int] = {}
        for letter in font.letters(text):
            if letter == "\n":
                continue
            kind = font.glyph(letter).kind
            kinds[kind] = kinds.get(kind, 0) + 1
        parts = [T("game_text.info_size", "{width} x {height} pixels at game size", width=self.image.width,
                   height=self.image.height),
                 T("game_text.info_characters", "{count} characters", count=vf1_text.char_count(text)),
                 T("game_text.info_bytes", "{count} bytes in a save", count=len(vf1_text.encode(text)))]
        made = ", ".join(f"{n} {kind_words(k)}" for k, n in kinds.items() if k != "game")
        if made:
            parts.append(T("game_text.info_letters", "letters: {kinds}", kinds=made))
        if kinds.get("missing"):
            parts.append(T("game_text.info_box", "a box is a letter no font on this computer has"))
        return "; ".join(parts) + "."

    def _show(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        index = self.background_box.current()
        background = BACKGROUNDS[index][1] if 0 <= index < len(BACKGROUNDS) else BACKGROUNDS[0][1]
        canvas.configure(background="#%02x%02x%02x" % background if background else "#ffffff")
        if self.image is None:
            canvas.configure(scrollregion=(0, 0, 1, 1))
            return
        zoom = int(self.zoom_var.get()[0])
        shown = over(background, self.image).scaled(zoom)
        pad = 4
        self._photo = shown.photo(tk, self.window)
        canvas.create_image(pad, pad, image=self._photo, anchor="nw")
        if self.mark_var.get():
            for x, y, w, h, kind in self.boxes:
                color = MARK_COLORS.get(kind)
                if color:
                    canvas.create_rectangle(pad + x * zoom, pad + y * zoom, pad + (x + w) * zoom - 1,
                                            pad + (y + h) * zoom - 1, outline=color, dash=(2, 2), tags="mark")
        canvas.configure(scrollregion=(0, 0, shown.width + 2 * pad, shown.height + 2 * pad))

    # ---------------------------------------------------------------- the character pane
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

    # ---------------------------------------------------------------- saving: Picture Studio's size and margin
    def picture_name(self) -> str:
        """The suggested PNG name, as the Virtual Villagers patcher's Text tab names it: the first line of the text
        (40 characters at most), or "text"."""
        first = next((line.strip() for line in self.text_value().splitlines() if line.strip()), "")
        return pi.safe_file_name(first[:40] or "text")

    def save(self, path: str | None = None) -> Path | None:
        """"Save PNG...": the text shown, at Picture Studio's PNG size with its small clear margin, cut to the
        letters (as the Virtual Villagers patcher's Text tab saves), or with "Keep the game's box" its whole box."""
        self.refresh()                                  # what is saved is always the text and choices shown now
        if self.image is None or not self.text_value().strip():
            self.maker._tell("info", T("game_text.type_first", "Type some text first (and find the game, so it can "
                                       "be drawn)."))
            return None
        try:
            options = self.maker.export_choice()
        except pi.PictureError as exc:
            self.maker._tell("warning", str(exc))
            return None
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.window, title=T("game_text.save_title", "Save PNG"),
                                                defaultextension=".png", initialfile=self.picture_name() + ".png",
                                                filetypes=[(T("game_text.png_picture", "PNG picture"), "*.png")])
        if not path:
            return None
        try:
            if self.keep_box_var.get():
                return save_text_png(self.image, path, trim=False,
                                     **{k: v for k, v in options.items() if k in ("scale", "size")})
            return pi.save_png(self.image, path, **options)
        except (OSError, pi.PictureError) as exc:
            self.maker._tell("warning", T("picture_maker.not_saved_one", "The picture could not be saved: {error}",
                                          error=exc))
            return None
