"""The Upscaling tab's live preview (picture kit v6; the owner, 2026-12-09: "make the pic a screenshot of the details
screen with a villager on it! for each individual games" / "for vf: use the details screen for vf1 and vf2 depending on
the game / separate pics for each game").

* vf1_picture_preview.preview_scene: Virtual Families 1's Details screen with one family member, 800x600, drawn from
  the game folder's own pictures (VF1_VANILLA_DIR; skipped without it), the game folder only read.
* The kit's filter_preview draws it with and without numpy (the plain-Python fallback).
* The Upscaling tab: the pane under the Strength slider, fed the chosen style, Strength, fit and game folder; the kit's
  test picture without a game folder.
* Picture kit v7: the pane's worker holds no Tk object (the GUI hands it a plain module function), and closing the
  window mid-draw without numpy leaves the process running (a separate Python).
"""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

import pytest

import child_documents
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


# ------------------------------------------------------------------ the Upscaling tab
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
    # in the game's box, after the filter's box (the slider's)
    assert pane.frame.master is scale.master.master.master.master
    texts = [w.cget("text") for w in _walk(pane.frame) if w.winfo_class() == "TLabel"]
    assert filter_preview.LABEL in texts
    # what it is fed: the style and Strength as the patch writes them, Picture size, and the game folder
    app.setting_vars[gui.SHARP_PICTURE_ID].set(True)                  # the AI 4K Filter on: the chosen style
    app.sharp_picture_style_var.set("pixel-sharp")
    app.sharp_picture_strength_var.set(35)
    app.upscaling_fit_var.set("stretch")
    assert pane.settings() == ("pixel-sharp", 35, True)
    app.sharp_picture_style_var.set("upscaled-art")                   # on hold: shown as the AI 4K Filter
    assert pane.settings()[0] == "ai-4k"
    app.setting_vars[gui.SHARP_PICTURE_ID].set(False)                 # off: the plain Pixel-Sharp picture
    assert pane.settings() == ("pixel-sharp", 35, True)
    app.upscaling_fit_var.set("off")
    assert pane.settings() == ("pixel-sharp", 35, False)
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
    assert pane._cache["folder"] == str(folder) and pane._cache["fallback"] is False
    assert (pane._cache["frame"][0].width, pane._cache["frame"][0].height) == (800, 600)


def test_the_gui_gives_the_pane_a_tk_free_scene(app):
    """Picture kit v7: the worker thread holds only the scene function, so that function must hold no Tk object
    (a plain module function, vf1_picture_preview.preview_scene)."""
    pane = app.picture_preview
    assert pane.scene is preview.preview_scene
    assert getattr(pane.scene, "__self__", None) is None and pane.scene.__closure__ is None


# Closing the patcher while the preview is drawing, without numpy (as on CI and on a player's Python without it), in
# a separate Python: with picture kit v6 the worker thread could hold the last reference to the pane's Tk objects,
# and Tcl aborts the whole process when one is freed off the main thread.
# The child's Documents are the test's own (tests/child_documents.py), as in the pytest process.
_CLOSE_MID_DRAW = r"""
import gc, sys, threading, tkinter as tk
sys.modules["numpy"] = None                          # numpy blocked: the plain-Python preview
sys.path.insert(0, sys.argv[1])
""" + child_documents.PRELUDE + r"""
import vf1_patcher_gui as gui
import vf1_picture_preview as preview
from vf1_picture_kit import filter_preview
assert filter_preview.np is None
started, release = threading.Event(), threading.Event()

def slow(folder):                                    # a Tk-free scene that is still drawing when the window closes
    started.set()
    release.wait(60)
    return None                                      # then the test picture, drawn in plain Python

preview.preview_scene = slow
gui.local_settings_path = lambda base_dir=None: __import__("pathlib").Path(sys.argv[2])
gui.guess_game_dir = lambda: ""
root = tk.Tk()
root.withdraw()
window = gui.VF1PatcherGUI(root)
pane = window.picture_preview
window.game_dir_var.set("X:/slow")
if pane._job is not None:
    pane.frame.after_cancel(pane._job)
    pane._job = None
pane.draw()
assert started.wait(60)
worker = pane._worker
held = [c.cell_contents for c in worker._target.__closure__ or ()]
assert all(h is not pane and not hasattr(h, "tk") for h in held), held   # the worker holds no pane, no Tk object
del held
root.destroy()                                       # closed mid-draw
assert pane._closed
del pane, window, root
gc.collect()
release.set()                                        # the worker finishes after the window is gone
worker.join(120)
assert not worker.is_alive()
gc.collect()
print("survived")
"""


def test_closing_mid_draw_without_numpy_survives(tmp_path):
    pytest.importorskip("tkinter")
    import subprocess
    import sys
    patcher = Path(__file__).resolve().parents[1] / "patcher"
    run = subprocess.run([sys.executable, "-c", _CLOSE_MID_DRAW, str(patcher), str(tmp_path / "local.json")],
                         capture_output=True, text=True, timeout=300, cwd=str(tmp_path))
    if "no display" in run.stderr.lower() or "couldn't connect to display" in run.stderr.lower():
        pytest.skip("no Tk display")
    assert run.returncode == 0 and run.stdout.strip().endswith("survived"), (run.returncode, run.stdout, run.stderr)


def test_without_numpy_the_plain_python_preview(app, monkeypatch):
    monkeypatch.setattr(filter_preview, "np", None)
    app.game_dir_var.set(str(vanilla()))
    pane = _drawn(app)
    assert gui.with_pip_command(filter_preview.SLOW_NOTE) in pane.note.cget("text")
    assert pane.photo.width() <= 2 * filter_preview.SLOW_VIEW[0]
    assert pane.photo.height() <= 2 * filter_preview.SLOW_VIEW[1]
