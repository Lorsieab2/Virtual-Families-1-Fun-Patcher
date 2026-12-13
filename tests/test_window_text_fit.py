"""Every patcher window still fits, whole, in a translation about 1.6 times as long as the English.

A test translation of every window line (vf1_translation_strings.window_entries) is made: each line is its English
followed by more of its English, so it is at least 1.6 times as long in UTF-8, between the marks « and ». It goes
through the real file format and the real lookup (vf1_window_text.read_file / use). Then every window the patcher opens
is opened as tests/test_no_overlapping_widgets.py opens them, at 100% and 150%, and:

* no widget is on another, cut off by the window's edge or smaller than its text needs (problems_in, the same check);
* every word on a label, button, check box, radio button, tab, menu button or window title came through the lookup (it
  shows the marks), but for the family's own names and values from the test family's save, which are data, and the
  tabs in DEFERRED_TABS and windows in DEFERRED_WINDOWS (the Upscaling tab and the How to Use guide, until their
  words go through the lookup).

Text must fit on screen and is never cut: a window that needs more room for a long translation wraps or scrolls.
"""
from __future__ import annotations

import math
import re
import sys
import tkinter as tk

import pytest

import translation_format as tfmt
import vf1_translation_strings as vts
import vf1_window_text as wt
import test_no_overlapping_widgets as nov
import vf1_patcher_gui as gui
import vf1_window_strings as tool

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")

OPEN, CLOSE = "«", "»"
RATIO = 1.6
SCALES = (100, 150)
LABELLED = {"TLabel", "TButton", "TCheckbutton", "TRadiobutton", "TMenubutton", "Label", "Button", "Checkbutton",
            "Radiobutton", "TLabelframe", "Labelframe"}
# Words on screen that are data, not the patcher's: the test family's names and the values filled into sentences. A
# lone "?" (the help buttons) is a sign, the same in every language, not a word.
DATA = re.compile(r"^[\s\d.,:;%$()+\-/#x×?]*$")
# Words not yet through the lookup, while tools/vf1_window_strings.py lists their code as LATER: the Upscaling tab and
# the How to Use guide window (their own pull request brings them in; taking PICTURE_TAB_TITLE or
# show_how_to_use_guide out of LATER turns this check back on for them). They are still checked for fit.
_LATER = tool.LATER.get("vf1_patcher_gui.py", ())
DEFERRED_TABS = {gui.PICTURE_TAB_TITLE} if "PICTURE_TAB_TITLE" in _LATER else set()
DEFERRED_WINDOWS = {"How to Use"} if "show_how_to_use_guide" in _LATER else set()
tk_root = nov.tk_root
documents = nov.documents
scaled = nov.scaled


def longer(english: str) -> str:
    """The English, then as much of it again as makes the whole at least RATIO times as long (UTF-8), between marks.
    The added words carry no braces, so the line keeps exactly the English's placeholders and choices. Their runs of
    spaces are one space each (column-aligned help text has long runs), so cutting them never ends in spaces that the
    trim would take back below the ratio."""
    extra = " ".join(re.sub(r"\{[^{}]*\}", "", english).replace("{", "").replace("}", "").split())
    extra = extra or "words"
    need = math.ceil(RATIO * len(english.encode("utf-8"))) - len(english.encode("utf-8"))
    pad = ""
    while len(pad.encode("utf-8")) <= need:
        pad += (" " if pad else "") + extra
    return OPEN + english + " " + pad[:max(need, 1) + 1].rstrip() + CLOSE


@pytest.fixture(scope="module")
def long_words(tmp_path_factory):
    entries = vts.window_entries()
    tf = tfmt.new_file("vf1", entries, "Long test", "en")
    for row in tf.rows:
        row.translation = longer(row.english)
    path = tmp_path_factory.mktemp("translation") / "Virtual Families - Long test (TEST).txt"
    path.write_bytes(tfmt.to_bytes(tf))
    words, code = wt.read_file(path)
    return words, entries


@pytest.fixture
def long_translation(long_words):
    words, _entries = long_words
    wt.use(words, "en")
    yield words
    wt.use({})


def test_the_long_translation_is_whole_and_long_enough(long_words):
    """Every window line is in it, none refused by the format's checks, each at least 1.6 times its English."""
    words, entries = long_words
    missing = [e.key for e in entries if e.key not in words]
    assert not missing, f"{len(missing)} lines refused, e.g. {missing[:5]}"
    for entry in entries:
        assert len(words[entry.key].encode("utf-8")) >= RATIO * len(entry.english.encode("utf-8"))
        assert len(words[entry.key].encode("utf-8")) <= entry.max_length


def unmarked(top) -> list[str]:
    found = []
    deferred = set()

    def visit(widget):
        for child in widget.winfo_children():
            if isinstance(child, tk.Menu) or str(child) in deferred:
                continue
            if child.winfo_class() in LABELLED and nov._shown(child):
                text = str(child.cget("text"))
                if text and not DATA.match(text) and OPEN not in text:
                    found.append(f"{nov._name(child)}: {text[:80]!r}")
            elif child.winfo_class() == "TNotebook":
                for tab in child.tabs():
                    text = child.tab(tab, "text")
                    if text in DEFERRED_TABS:
                        deferred.add(str(tab))
                    elif text and OPEN not in text:
                        found.append(f"tab {text!r}")
            visit(child)
    visit(top)
    title = top.title()
    if title and OPEN not in title:
        found.append(f"window title {title!r}")
    return found


def _family_words(app) -> set[str]:
    """The test family's own names, which may stand alone on a label (a family member's row), and the test save
    folder's name (a check box per save folder)."""
    import test_skin_tones_tool as tst
    return {str(n) for n in getattr(tst, "NAMES", ())} | {nov.FOLDER}


def _problems(tk_root, top, title, percent, family, words_checked=True) -> list[str]:
    problems = nov._check(tk_root, top, title, percent)
    if words_checked:
        problems += [f"{title} at {percent}%: not translated: {u}" for u in unmarked(top)
                     if not any(name and name in u for name in family)]
    return problems


@pytest.mark.parametrize("percent", SCALES)
def test_the_main_window_fits_a_long_translation(percent, long_translation, tk_root, tmp_path, documents, monkeypatch,
                                                  scaled):
    scaled(percent)
    app, top = nov.make_app(tk_root, tmp_path, documents, monkeypatch)
    try:
        problems = []
        for index in range(len(app.sections.tabs())):
            app.sections.select(index)
            problems += _problems(tk_root, top, f"Main window, tab {index + 1}", percent, _family_words(app))
        assert not problems, "\n".join(problems)
    finally:
        nov._close(tk_root, [top])


@pytest.mark.parametrize("percent", SCALES)
@pytest.mark.parametrize("title", sorted(nov.WINDOWS))
def test_every_window_fits_a_long_translation(title, percent, long_translation, tk_root, tmp_path, documents,
                                              monkeypatch, scaled):
    scaled(percent)
    app, top = nov.make_app(tk_root, tmp_path, documents, monkeypatch)
    opened = []
    try:
        before = nov._toplevels(tk_root)
        nov.WINDOWS[title](app)
        tk_root.update_idletasks()
        opened = [w for w in nov._toplevels(tk_root) - before if w is not top]
        assert opened, f"{title} opened no window"
        problems = []
        for k, window in enumerate(sorted(opened, key=str)):
            problems += _problems(tk_root, window, title if k == 0 else f"{title} {k + 1}", percent,
                                  _family_words(app), words_checked=title not in DEFERRED_WINDOWS)
        assert not problems, "\n".join(problems)
    finally:
        nov._close(tk_root, opened + [top])
