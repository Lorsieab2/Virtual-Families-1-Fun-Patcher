"""Picture Studio's Text tab (patcher/vf1_game_text.py; the Tools tab's "Game Text..." opens it): character
search, export, align, the name-fit line and the tab."""
import tkinter as tk
from tkinter import ttk

import pytest

import vf1_game_fonts as gf
import vf1_game_text as tool
import vf1_picture_image as pi
import vf1_text


@pytest.mark.parametrize("text,cp", [("U+00E9", 0xE9), ("u+1f600", 0x1F600), ("0x41", 0x41), ("e9", 0xE9),
                                     ("&#x263A;", 0x263A), ("U+D800", None), ("U+110000", None), ("hello", None)])
def test_code_points(text, cp):
    assert tool.parse_code_point(text) == cp


def test_search_by_name_and_code():
    found = tool.search("e acute")
    assert 0xE9 in found and 0xC9 in found
    assert tool.search("U+011F")[0] == 0x11F
    assert 0x304B in tool.search("hiragana ka")
    assert 0x1202D in tool.search("cuneiform sign an")
    assert tool.search("") == []
    assert tool.search("ñ")[0] == 0xF1


@pytest.fixture(scope="module")
def fonts(vanilla_dir):
    return gf.Fonts(vanilla_dir)


def test_every_character_says_where_its_letter_comes_from(fonts):
    f = fonts.font("SegoeUiBold18")
    assert tool.describe(f, ord("A")).endswith("(game)")
    assert tool.describe(f, 0x011F).endswith("(patcher-made)")         # ğ
    assert "(drawn by Windows: " in tool.describe(f, 0x65E5) or tool.describe(f, 0x65E5).endswith("(missing)")


def test_export_sizes(fonts, tmp_path):
    f = fonts.font("SegoeUi33")
    picture = f.render("Zoë", 0xFF102030)
    for size, scale in (("1x", 1), ("2x", 2), ("4x", 4)):
        path = tool.save_text_png(picture, tmp_path / f"{size}.png", **tool.export_options(size))
        out = pi.decode_png(path.read_bytes())
        assert (out.width, out.height) == (picture.width * scale, picture.height * scale)
    path = tool.save_text_png(picture, tmp_path / "custom.png", **tool.export_options("custom", "300", ""))
    assert pi.decode_png(path.read_bytes()).width == 300
    path = tool.save_text_png(picture, tmp_path / "trim.png", **tool.export_options("1x", trim=True))
    trimmed = pi.decode_png(path.read_bytes())
    assert trimmed.width < picture.width or trimmed.height < picture.height
    with pytest.raises(pi.PictureError):
        tool.export_options("custom", "abc")


def test_the_stock_view_draws_the_bytes(fonts):
    f = fonts.font("SegoeUiBold18")
    stock = tool.stock_picture(f, "Zoë", 0xFFFFFFFF)
    assert stock.width == sum(f.box(b)[2] - f.box(b)[0] for b in vf1_text.encode("Zoë"))   # the stored bytes


@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def studio(tk_root, vanilla_dir):
    import vf1_picture_maker as pm
    maker = pm.PictureMaker(tk_root, game_folders=[vanilla_dir])
    maker.quiet = True
    yield maker
    maker.close()


def _widgets(widget):
    for child in widget.winfo_children():
        yield child
        yield from _widgets(child)


def test_the_text_tab(studio, tmp_path):
    """Picture Studio's Text tab, laid out as the Virtual Villagers patcher's (vv_pictures_text_tab.py), with this
    tool's unused-font sheets, Use Unicode Font face, Color emoji, character pane and zoom."""
    import vf1_picture_maker as pm
    tab = studio.text_tab
    notebook = studio.notebook
    assert [notebook.tab(t, "text") for t in notebook.tabs()] == ["From my save", "Make your own", "Text",
                                                                   "Everything", "My pictures"]
    assert tab.fonts_from == studio.source.folder == pm.people_copy()            # the fonts come from the copy
    labels = list(tab.font_box.cget("values"))
    assert len(labels) == 4 + len(gf.UNUSED_FONTS)
    assert all("unused in the game" in label for label in labels[4:])
    assert tab.text_value() == tool.SAMPLE and "Café" in tab.text_value()
    assert list(tab.align_box.cget("values")) == [
        "Left (the game's text draw)", "Centered (the game's: every line starts where the widest starts)",
        "Center each line (as the game centers an event's title)", "Right"]
    assert list(tab.background_box.cget("values")) == ["Dark", "Light", "Grass green", "Black", "White",
                                                       "Clear (checkerboard)"]
    assert tab.background_var.get() == "Dark"
    colors = list(tab.color_box.cget("values"))
    assert colors[:2] == ["White (the font as it is)", "Black"] and colors[-1] == "Custom color..."
    texts = {str(w.cget("text")) for w in _widgets(tab.frame) if isinstance(w, (ttk.Button, ttk.Checkbutton,
                                                                                 ttk.Label, ttk.LabelFrame))}
    assert {"Font:", "Align:", "Color:", "Opacity:", "Background:", "Zoom:", "Clear", "Save PNG...",
            "Outline the letters that are not the game's own (preview only)", "patcher-made", "generated", "emoji",
            "As the stock game shows it (without the patch)", "As Use Unicode Font draws it, with:",
            "Keep the game's box (its width and lines, not cut to the letters)", "Characters", "Search",
            "Insert"} <= texts
    assert tab.text.cget("wrap") == "none" and tab.text.cget("yscrollcommand") and tab.text.cget("xscrollcommand")
    assert tab.result_list.cget("yscrollcommand") and tab.result_list.cget("xscrollcommand")
    # Clear, then the text drawn, its letters outlined
    tab.set_text("")
    assert tab.text_value() == "" and tab.image is not None
    tab.set_text("François İlkay\n¡Hola!")
    assert "characters" in tab.info_var.get() and "patcher-made" in tab.info_var.get()
    assert any(kind == "patcher-made" for *_xy, kind in tab.boxes)
    assert tab.canvas.find_withtag("mark")
    tab.mark_var.set(False)
    tab._show()
    assert not tab.canvas.find_withtag("mark")
    # the character pane
    tab.search_var.set("o diaeresis")
    tab.do_search()
    assert tab.results and tab.results[0] in (0xF6, 0xD6)
    tab.result_list.selection_set(0)
    tab.insert_selected()
    assert tab.text_value().count(chr(tab.results[0])) >= 1
    # Color, Custom color... and Opacity
    tab.color_box.current(1)
    tab._color_picked()
    assert tab.color() == 0xFF000000
    tab.color_box.current(len(colors) - 1)
    tab._color_picked(chosen=(255, 0, 0))
    assert tab.color() & 0xFFFFFF == 0x0000FF and tab.swatch.cget("background") == "#ff0000"
    tab.opacity_var.set("128")
    assert tab.color() >> 24 == 128
    tab.opacity_var.set("255")
    # Save PNG: Picture Studio's size and small clear margin, or the game's box
    tab.color_box.current(0)
    tab._color_picked()
    studio.size_var.set("2x")
    image = tab.picture()
    out = pi.decode_png(tab.save(str(tmp_path / "text.png")).read_bytes())
    assert (out.width, out.height) == (2 * image.cropped(pi.MARGIN).width, 2 * image.cropped(pi.MARGIN).height)
    studio.margin_var.set(False)
    out = pi.decode_png(tab.save(str(tmp_path / "bare.png")).read_bytes())
    assert out.width == 2 * image.cropped(0).width
    tab.keep_box_var.set(True)
    out = pi.decode_png(tab.save(str(tmp_path / "box.png")).read_bytes())
    assert (out.width, out.height) == (2 * image.width, 2 * image.height)
    tab.set_text("   ")
    assert tab.save(str(tmp_path / "none.png")) is None
    assert studio.last_message == "Type some text first (and find the game, so it can be drawn)."
    # the stock view, the unused fonts
    tab.set_text("Zoë")
    tab.stock_var.set(True)
    tab.refresh()
    assert tab.picture().width != 0
    tab.unicode_var.set(True)
    tab._exclusive(tab.unicode_var, tab.stock_var)
    assert not tab.stock_var.get()
    tab.unicode_var.set(False)
    tab.font_box.current(len(labels) - 1)
    tab._font_changed()
    assert tab.current_font().name == gf.UNUSED_FONTS[-1]


def test_align(fonts):
    f = fonts.font("SegoeUiBold18")
    text = "i\nWWWW"
    left, boxes = tool.render_placed(f, text, 0xFFFFFFFF)
    assert left == f.render(text, 0xFFFFFFFF)                                    # exactly the game's draw
    assert tool.render_placed(f, text, 0xFFFFFFFF, tool.ALIGN_CENTER)[0] == left  # the game's centered
    first = boxes[0][0]
    center = tool.render_placed(f, text, 0xFFFFFFFF, tool.ALIGN_CENTER_LINES)[1]
    right = tool.render_placed(f, text, 0xFFFFFFFF, tool.ALIGN_RIGHT)[1]
    widest, narrow = f.width("WWWW"), f.width("i")
    assert center[0][0] == widest // 2 - narrow // 2 and right[0][0] == widest - narrow and first == 0
    assert center[1][0] == right[1][0] == 0                                      # the widest line stays put


class _Setting:
    def __init__(self, setting_id, label):
        self.id, self.label = setting_id, label


def test_the_name_fit_line(tk_root):
    """As a family member's name: the bytes as the game stores it against the limit of the Unicode rows ticked in
    the patcher (vf1_text.NAME_BOX_BYTES), or the stock game's name box (vf1_names.MEMBER_ROOM)."""
    import vf1_names

    class Patcher:
        setting_vars = {"RenderUnicodeInGameFonts": tk.BooleanVar(master=tk_root, value=False),
                        "UseUnicodeFont": tk.BooleanVar(master=tk_root, value=False)}
        settings = {"RenderUnicodeInGameFonts": _Setting("RenderUnicodeInGameFonts",
                                                         "Render Unicode with In-Game Fonts"),
                    "UseUnicodeFont": _Setting("UseUnicodeFont", "Use Unicode Font (overrides in-game fonts)")}
    patcher = Patcher()
    assert vf1_names.MEMBER_ROOM == 18 and vf1_text.NAME_BOX_BYTES == 1200
    assert tool.name_limit(patcher) == ("the stock game", 18)
    assert tool.name_fit("Zoë", ("the stock game", 18)) == (
        "As a family member's name: 3 bytes as the game stores it (the stock game holds 18); fits.", False)
    long = "Bartholomew Christopher"
    assert tool.name_fit(long, ("the stock game", 18)) == (
        "As a family member's name: 23 bytes as the game stores it (the stock game holds 18); too long.", True)
    patcher.setting_vars["UseUnicodeFont"].set(True)
    assert tool.name_limit(patcher) == ("Use Unicode Font (overrides in-game fonts)", 1200)
    patcher.setting_vars["UseUnicodeFont"].set(False)
    patcher.setting_vars["RenderUnicodeInGameFonts"].set(True)
    limit = tool.name_limit(patcher)
    assert limit == ("Render Unicode with In-Game Fonts", 1200)
    assert tool.name_fit(long, limit) == ("As a family member's name: 23 bytes as the game stores it (Render "
                                          "Unicode with In-Game Fonts holds 1,200); fits.", False)
    assert tool.name_fit("A\nB", limit)[1]                                        # a name is one line
    assert tool.name_limit(object()) is None                                      # no rows: both limits
    assert tool.name_fit(long) == ("As a family member's name: 23 bytes as the game stores it; too long for the "
                                   "stock game (18); fits Render Unicode with In-Game Fonts or Use Unicode Font "
                                   "(1,200).", True)
    assert tool.name_fit("Zoë") == ("As a family member's name: 3 bytes as the game stores it; fits the stock game "
                                    "(18) and Render Unicode with In-Game Fonts or Use Unicode Font (1,200).", False)


def test_the_name_fit_line_follows_the_patcher(studio, tk_root):
    class Patcher:
        setting_vars = {"RenderUnicodeInGameFonts": tk.BooleanVar(master=tk_root, value=False),
                        "UseUnicodeFont": tk.BooleanVar(master=tk_root, value=False)}
        settings = {"RenderUnicodeInGameFonts": _Setting("RenderUnicodeInGameFonts",
                                                         "Render Unicode with In-Game Fonts")}
    tab = studio.text_tab
    tab.set_text("Bartholomew Christopher")
    assert "fits Render Unicode" in str(tab.name_label.cget("text"))              # no patcher: both limits
    patcher = Patcher()
    tab.follow_patcher(patcher)
    assert "(the stock game holds 18); too long." in str(tab.name_label.cget("text"))
    assert str(tab.name_label.cget("foreground")) == "#a01010"
    patcher.setting_vars["RenderUnicodeInGameFonts"].set(True)                    # updated when it is ticked
    assert "(Render Unicode with In-Game Fonts holds 1,200); fits." in str(tab.name_label.cget("text"))
    assert str(tab.name_label.cget("foreground")) == ""
    patcher.setting_vars["RenderUnicodeInGameFonts"].set(False)
    patcher.setting_vars["UseUnicodeFont"].set(True)
    assert "(UseUnicodeFont holds 1,200)" in str(tab.name_label.cget("text"))
    tab.close()
    patcher.setting_vars["UseUnicodeFont"].set(False)                             # no longer watched once closed
    assert "(UseUnicodeFont holds 1,200)" in str(tab.name_label.cget("text"))


def test_game_text_opens_picture_studio_on_the_text_tab(tk_root, tmp_path, monkeypatch):
    import vf1_patcher_gui as gui
    import vf1_save_backup as sb
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    top = tk.Toplevel(tk_root)
    top.withdraw()
    app = gui.VF1PatcherGUI(top)
    maker = app.game_text()
    try:
        assert maker.window.title() == "Picture Studio"
        assert maker.notebook.select() == str(maker.text_tab.frame)
        assert maker.text_tab.patcher is app
        assert app.game_text() is maker                                          # one Picture Studio
        if "RenderUnicodeInGameFonts" in app.setting_vars:
            app.setting_vars["RenderUnicodeInGameFonts"].set(True)
            assert "holds 1,200" in str(maker.text_tab.name_label.cget("text"))
    finally:
        maker.close()
        top.destroy()
