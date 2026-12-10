"""The Picture tab's live preview (picture kit v6; the owner, 2026-12-09: "make the pic a screenshot of the details
screen with a villager on it! for each individual games" / "for vf: use the details screen for vf1 and vf2 depending on
the game / separate pics for each game").

* vf1_picture_preview.preview_scene: Virtual Families 1's Details screen with one family member, 800x600, drawn from
  the game folder's own pictures (VF1_VANILLA_DIR; skipped without it), the game folder only read.
* The kit's filter_preview draws it with and without numpy (the plain-Python fallback).
* The Picture tab: the pane under the Strength slider, fed the chosen style, Strength, fit and game folder; the kit's
  test picture without a game folder.
"""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

import pytest

from conftest import MANIFEST

import vf1_patcher_gui as gui
import vf1_picture_preview as preview
from vf1_picture_kit import filter_preview


def vanilla() -> Path:
    value = os.environ.get("VF1_VANILLA_DIR")
    if not value or not (Path(value) / "Images" / "VD_BG_2.jpg").is_file():
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    return Path(value)


@pytest.fixture(scope="module")
def scene():
    folder = vanilla()
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (folder / "Images").rglob("*") if p.is_file()}
    frame, focus = preview.preview_scene(str(folder))
    after = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (folder / "Images").rglob("*") if p.is_file()}
    assert before == after                                       # the game folder is only read
    return frame, focus


def test_no_folder_no_scene(tmp_path):
    assert preview.preview_scene("") is None and preview.preview_scene(None) is None
    with pytest.raises(Exception):
        preview.preview_scene(str(tmp_path))                     # no Images folder: the pane shows its test picture


def test_the_details_screen_with_a_family_member(scene):
    frame, focus = scene
    assert (frame.width, frame.height) == (800, 600) and len(frame.data) == 800 * 600 * 4
    x, y, w, h = focus
    assert 0 <= x and 0 <= y and x + w <= 800 and y + h <= 600 and w > 40 and h > 80
    # the portrait is drawn at the point the Details screen hands the portrait drawer, (123, 194)
    assert x <= preview.PORTRAIT_AT[0] <= x + w and y <= preview.PORTRAIT_AT[1] <= y + h
    folder = vanilla()
    import vf1_game_art as ga
    background = ga.GameFiles(folder).image("VD_BG_2.jpg")
    changed = sum(frame.data[i] != background.data[i] for i in range(0, len(frame.data), 4))
    assert changed > 5000                                        # the portrait, the name, the age and the bars
    # nothing outside the background, the bars, the portrait and the text moved: the right-hand clothes shelf
    for yy in range(400, 540, 7):
        for xx in range(480, 760, 9):
            i = 4 * (yy * 800 + xx)
            assert frame.data[i:i + 3] == background.data[i:i + 3], (xx, yy)
    again, _ = preview.preview_scene(str(folder))
    assert again.data == frame.data                              # the same picture every time


@pytest.mark.parametrize("use_numpy", [True, False])
def test_the_kit_draws_it(scene, use_numpy):
    """The kit's filter at Strength 0, 50 and 100 on the scene, with numpy and in plain Python (the fallback when
    the player's Python has no numpy); Pixel-Sharp too."""
    if use_numpy and filter_preview.np is None:
        pytest.skip("no numpy here")
    frame, focus = scene
    view = (160, 120)
    shown = {}
    for style, strength in (("ai-4k", 0), ("ai-4k", 50), ("ai-4k", 100), ("pixel-sharp", 50)):
        w, h, rgb = filter_preview.preview(frame, focus, style, strength, screen=(1920, 1080), view=view,
                                           use_numpy=use_numpy)
        assert (w, h) == view and len(rgb) == w * h * 3
        shown[(style, strength)] = rgb
    assert shown[("ai-4k", 0)] != shown[("ai-4k", 100)]
    assert shown[("ai-4k", 50)] not in (shown[("ai-4k", 0)], shown[("ai-4k", 100)])
    worst = max(abs(a - b) for a, b in zip(shown[("ai-4k", 0)], shown[("pixel-sharp", 50)]))
    assert worst <= 1                                            # Strength 0 is Pixel-Sharp


def test_numpy_and_plain_python_agree(scene):
    if filter_preview.np is None:
        pytest.skip("no numpy here")
    frame, focus = scene
    a = filter_preview.preview(frame, focus, "ai-4k", 50, screen=(1920, 1080), view=(64, 48), use_numpy=True)
    b = filter_preview.preview(frame, focus, "ai-4k", 50, screen=(1920, 1080), view=(64, 48), use_numpy=False)
    assert a[:2] == b[:2] and max(abs(x - y) for x, y in zip(a[2], b[2])) <= 2


# ------------------------------------------------------------------ the Picture tab
@pytest.fixture
def app(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    window = gui.VF1PatcherGUI(root)
    window.manifest_var.set(str(MANIFEST))
    assert window.load_manifest_settings()
    yield window
    pane = getattr(window, "picture_preview", None)
    deadline = time.time() + 120
    while pane is not None and pane._worker is not None and pane._worker.is_alive() and time.time() < deadline:
        time.sleep(0.05)
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def _drawn(app, seconds: float = 180):
    """Let the pane draw (its worker thread and its 40 ms polls), then the photo it shows."""
    pane = app.picture_preview
    if pane._job is not None:
        pane.frame.after_cancel(pane._job)        # the widget that made it (its Tcl command is that widget's)
        pane._job = None
    pane.photo = None
    pane.draw()
    deadline = time.time() + seconds
    while (pane.photo is None or pane._worker is not None) and time.time() < deadline:
        app.root.update()
        time.sleep(0.02)
    assert pane.photo is not None, pane.note.cget("text")
    return pane


def test_the_pane_sits_under_the_strength_slider(app):
    tab = app.root.nametowidget(app.sections.tabs()[1])
    widgets = list(_walk(tab))
    scale = next(w for w in widgets if w.winfo_class() == "Scale")
    pane = app.picture_preview
    assert pane.frame in widgets and widgets.index(pane.frame) > widgets.index(scale)
    assert pane.frame.master is scale.master.master.master            # in the Style box, after the slider's box
    texts = [w.cget("text") for w in _walk(pane.frame) if w.winfo_class() == "TLabel"]
    assert filter_preview.LABEL in texts
    # what it is fed: the chosen style, Strength and fit, and the game folder
    app.sharp_picture_style_var.set("pixel-sharp")
    app.sharp_picture_strength_var.set(35)
    app.sharp_picture_fit_var.set("stretch")
    assert pane.settings() == ("pixel-sharp", 35, True)
    app.sharp_picture_style_var.set("upscaled-art")                   # on hold: shown as the AI 4K Filter
    assert pane.settings()[0] == "ai-4k"
    app.game_dir_var.set("C:/somewhere")
    assert pane.folder() == "C:/somewhere"
    assert pane._job is not None                                      # a change asks for a new picture


def test_without_a_game_folder_the_test_picture(app):
    app.game_dir_var.set("")
    pane = _drawn(app)
    assert filter_preview.FALLBACK_NOTE in pane.note.cget("text")


def test_the_game_folder_gives_the_details_screen(app):
    folder = vanilla()
    app.game_dir_var.set(str(folder))
    pane = _drawn(app)
    assert filter_preview.FALLBACK_NOTE not in pane.note.cget("text")
    assert pane._loaded[0] == str(folder) and pane._loaded[2] is False
    assert (pane._loaded[1][0].width, pane._loaded[1][0].height) == (800, 600)


def test_without_numpy_the_plain_python_preview(app, monkeypatch):
    monkeypatch.setattr(filter_preview, "np", None)
    app.game_dir_var.set(str(vanilla()))
    pane = _drawn(app)
    assert filter_preview.SLOW_NOTE in pane.note.cget("text")
    assert pane.photo.width() <= 2 * filter_preview.SLOW_VIEW[0]
    assert pane.photo.height() <= 2 * filter_preview.SLOW_VIEW[1]
