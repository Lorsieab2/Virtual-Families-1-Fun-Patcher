"""The Unicode Font and Game Text windows remember the one that is open, so a second click shows it again. When the Tk
that window belonged to was destroyed with the window still open (each window test makes its own Tk root), asking
that old window whether it exists raises TclError; the next window must open anyway, on the new root."""

from __future__ import annotations

import sys
import tkinter as tk

import pytest

import vf1_game_text
import vf1_unicode_font

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")


def _root() -> tk.Tk:
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    return root


@pytest.mark.parametrize("module", [vf1_unicode_font, vf1_game_text], ids=["Unicode Font", "Game Text"])
def test_the_window_opens_again_after_its_old_tk_was_destroyed(module, monkeypatch):
    monkeypatch.setattr(module, "_open_window", None)
    first_root = _root()
    first = module.open_window(first_root)
    first_root.destroy()                        # the window was never closed
    second_root = _root()
    try:
        second = module.open_window(second_root)
        assert second is not first and second.window.winfo_exists()
        assert str(second.window.winfo_toplevel().master) == str(second_root)
        second.close()
        assert module._open_window is None
    finally:
        second_root.destroy()
