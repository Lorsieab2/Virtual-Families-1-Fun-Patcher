"""The Upscaling tab's words go through the window-text lookup (vf1_window_text), the picture kit's among them.

The kit (src/picture_kit) is copied byte for byte, so its words are not wrapped there: the tab declares each of them
with W, in the same English, and shows them through T (the styles' lines and the Strength label) or the preview pane's
text= hook (filter_preview.TEXTS). These tests keep those copies equal to the kit's, and show that a translation
reaches the tab.
"""
import tkinter as tk

import pytest

import vf1_patcher_gui as gui
import vf1_picture_kit as picture_kit
import vf1_window_text as wt
from vf1_picture_kit import filter_preview
from vf1_picture_kit import styles as picture_styles


def test_the_style_words_are_the_kits():
    for value, label, about in picture_kit.STYLES:
        assert value in gui.UPSCALING_STYLE_WORDS, value
        name, line = gui.UPSCALING_STYLE_WORDS[value]
        assert (str(name), str(line)) == (label, about), value
    assert set(gui.UPSCALING_STYLE_WORDS) == {value for value, _label, _about in picture_kit.STYLES}


def test_the_strength_label_is_the_kits():
    assert str(gui.UPSCALING_STRENGTH_LABEL) == picture_styles.STRENGTH_LABEL


def test_every_preview_word_is_the_kits():
    """Every string the pane shows, but "1x" and "2x" (numbers, the same in every language)."""
    assert set(gui.UPSCALING_PREVIEW_WORDS) == set(filter_preview.TEXTS) - {"zoom_1x", "zoom_2x"}
    for key, words in gui.UPSCALING_PREVIEW_WORDS.items():
        assert str(words) == filter_preview.TEXTS[key], key


def test_the_numpy_note_names_the_python_the_patcher_runs_on():
    """Not a bare "pip", which may be missing or another Python's (this PC's `py -m pip` was)."""
    note = filter_preview.SLOW_NOTE
    assert "pip install numpy" in note
    assert gui.with_pip_command(note, r"C:\Py\pythonw.exe") == note.replace("pip", r"C:\Py\python.exe -m pip", 1)
    assert r'& "C:\My Py\python.exe" -m pip install numpy' in gui.with_pip_command(note, r"C:\My Py\python.exe")
    assert gui.with_pip_command("Preview") == "Preview"


def test_the_preview_text_hook():
    wt.use({})
    for key, english in filter_preview.TEXTS.items():
        assert gui.upscaling_preview_text(key, english) == gui.with_pip_command(english), key
    label, error = gui.UPSCALING_PREVIEW_WORDS["label"], gui.UPSCALING_PREVIEW_WORDS["error"]
    wt.use({wt.key_of(label.name, label): "Vorschau", wt.key_of(error.name, error): "Fehler: {error}"}, "de")
    try:
        assert gui.upscaling_preview_text("label", filter_preview.LABEL) == "Vorschau"
        assert gui.upscaling_preview_text("error", filter_preview.ERROR_NOTE) == "Fehler: {error}"
        assert gui.upscaling_preview_text("zoom_2x", "2x") == "2x"
    finally:
        wt.use({})


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    r.withdraw()
    yield r
    r.destroy()


def test_a_translation_reaches_the_tab(root, monkeypatch):
    """The tab built with a translation shows it: its intro, Picture size's choices and a style's line."""
    sharp = gui.UPSCALING_STYLE_WORDS[picture_styles.PIXEL_SHARP]
    shown_as = {gui.UPSCALING_TAB_INTRO: "INTRO", gui.UPSCALING_FIT_STRETCH: "STRETCH", sharp[0]: "PIXEL",
                sharp[1]: "SHARP"}
    wt.use({wt.key_of(text.name, text): words for text, words in shown_as.items()}, "xx")
    try:
        assert wt.T(gui.UPSCALING_TAB_INTRO) == "INTRO"
        assert wt.T(gui.UPSCALING_FIT_STRETCH) == "STRETCH"
        frame = tk.Frame(root)
        holder = type("Holder", (), {})()
        holder.sharp_picture_style_var = tk.StringVar(master=root)
        holder._save_sharp_picture_style = lambda: None
        gui.VF1PatcherGUI._picture_style_choices(holder, frame)
        shown = [w.cget("text") for w in frame.winfo_children()]
        assert "PIXEL: SHARP" in shown, shown
    finally:
        wt.use({})
