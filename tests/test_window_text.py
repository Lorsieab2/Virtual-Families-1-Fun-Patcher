"""The patcher's own windows are translatable (patcher/vf1_window_text.py): every word they show passes through one
lookup, every such line is in the Translations template, and with no translation the English is unchanged."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import translation_format as tfmt
import vf1_translation_strings as vts
import vf1_window_strings as tool
import vf1_window_text as wt

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def english():
    wt.use({})
    yield
    wt.use({})


def write_translation(path: Path, translations: dict[str, str], code: str = "fr") -> Path:
    entries = vts.window_entries()
    tf = tfmt.new_file("vf1", entries, "Test", code)
    for row in tf.rows:
        if row.key in translations:
            row.translation = translations[row.key]
    path.write_bytes(tfmt.to_bytes(tf))
    return path


# --------------------------------------------------------------------------- the lookup
def test_with_no_translation_every_line_is_its_english_byte_for_byte():
    line = wt.W("test.line", "Save folder:")
    assert line == "Save folder:" and type(wt.T(line)) is str and wt.T(line) == "Save folder:"
    assert wt.T("test.inline", "Refresh") == "Refresh"
    assert wt.T("test.values", "The backups could not be listed ({error}).", error="Access denied") == \
        "The backups could not be listed (Access denied)."
    assert wt.E("test.values", "{n} left", n=3) == "3 left"


def test_a_plural_choice_gives_the_english_words_for_every_count():
    for n, words in ((0, "0 files"), (1, "1 file"), (2, "2 files"), (21, "21 files")):
        assert wt.T("test.files", "{count} {count: one=file | other=files}", count=n) == words


def test_a_translated_line_is_shown_and_a_changed_english_falls_back():
    wt.use({wt.key_of("test.refresh", "Refresh"): "Actualiser"}, "fr")
    assert wt.T("test.refresh", "Refresh") == "Actualiser"
    assert wt.T(wt.W("test.refresh", "Refresh")) == "Actualiser"
    assert wt.T("test.refresh", "Refresh now") == "Refresh now"         # its English changed: English
    assert wt.T("test.other", "Refresh") == "Refresh"                   # another line with the same words
    assert wt.E("test.refresh", "Refresh") == "Refresh"                 # the logs' words stay English


def test_values_and_choices_are_filled_in_the_translation():
    wt.use({wt.key_of("test.files", "{count} {count: one=file | other=files}"):
            "{count} {count: one=fichier | other=fichiers}"}, "fr")
    assert wt.T("test.files", "{count} {count: one=file | other=files}", count=1) == "1 fichier"
    assert wt.T("test.files", "{count} {count: one=file | other=files}", count=0) == "0 fichier"   # French: 0 is one
    assert wt.T("test.files", "{count} {count: one=file | other=files}", count=5) == "5 fichiers"


def test_a_long_line_is_translated_a_part_at_a_time_and_joins_back_whole():
    sentences = [f"Sentence number {n} says a good deal about the patch it belongs to, and then some more." for n in
                 range(20)]
    english = " ".join(sentences)
    assert len(english.encode("utf-8")) > wt.MAX_ENGLISH
    parts = wt.part_names("test.long", english)
    assert len(parts) > 1 and all(len(p[1].encode("utf-8")) <= wt.MAX_ENGLISH for p in parts)
    assert "".join(text + space for _n, text, space in parts) == english
    assert wt.T("test.long", english) == english
    wt.use({wt.key_of(parts[0][0], parts[0][1]): "TRANSLATED."})
    assert wt.T("test.long", english) == "TRANSLATED." + parts[0][2] + english[len(parts[0][1] + parts[0][2]):]


def test_one_long_sentence_is_cut_at_its_commas():
    english = ", ".join(f"item {n} of a very long list" for n in range(40)) + "."
    parts = wt.parts_of(english)
    assert len(parts) > 1 and "".join(a + b for a, b in parts) == english
    assert all(len(a.encode("utf-8")) <= wt.MAX_ENGLISH for a, _b in parts)


def test_the_chosen_translation_file_is_read(tmp_path):
    key = wt.key_of("backups.refresh", "Refresh")
    write_translation(tmp_path / "fr.tsv", {key: "Actualiser"})
    wt.load_chosen({"vf1": "fr.tsv"}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Actualiser"
    wt.load_chosen({"vf1": ""}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Refresh"
    wt.load_chosen({"vf1": "gone.tsv"}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Refresh"
    (tmp_path / "bad.tsv").write_bytes(b"\xff\xfe not a translation")
    wt.load_chosen({"vf1": "bad.tsv"}, tmp_path)
    assert wt.T("backups.refresh", "Refresh") == "Refresh"


# --------------------------------------------------------------------------- every line in the template
def test_the_window_lines_file_is_what_the_source_gives():
    """data/vf1_window_strings.json is written by tools/vf1_window_strings.py from every W/T call and the manifest."""
    assert tool.render(tool.collect()) == tool.OUT.read_text(encoding="utf-8"), \
        "data/vf1_window_strings.json is out of date: run python tools/vf1_window_strings.py"


def test_every_window_line_is_in_the_translations_template_after_the_patches_lines():
    rows = tool.collect()
    entries = vts.window_entries()
    assert [e.key for e in entries] == [wt.key_of(r["name"], r["english"]) for r in rows]
    for entry in entries:
        assert entry.is_format is False and vts.is_format_key(entry.key) is False
        assert int(1.6 * len(entry.english.encode("utf-8"))) <= entry.max_length <= wt.ROOM_MAX
        assert "the patcher's own window" in entry.notes
    names = {r["name"] for r in rows}
    assert {"backups.title", "backups.refresh"} <= names
    assert {f"setting.{s['id']}.label" for s in json.loads((ROOT / "patcher" / "manifest.json").read_text(
        encoding="utf-8"))["settings"]} <= names, "every patch's name"

def test_the_patches_lines_come_before_the_windows_lines(vanilla_dir):
    """vf1tr.dll keeps the first "patch/" line of an English: a window line with the same English as a line the game
    shows never takes its place."""
    exe = (vanilla_dir / "Virtual Families.exe").read_bytes()
    template = vts.entries_for(exe)
    windows = vts.window_entries()
    assert template[-len(windows):] == windows
    assert template[-len(windows) - len(vts.patch_entries()):-len(windows)] == vts.patch_entries()


def test_a_new_translation_has_every_window_line_and_reads_back(tmp_path):
    entries = vts.window_entries()
    tf = tfmt.new_file("vf1", vts.patch_entries() + entries, "Français", "fr")
    data = tfmt.to_bytes(tf)
    again = tfmt.parse_bytes(data, "vf1")
    keys = {r.key for r in again.rows}
    assert {e.key for e in entries} <= keys
    assert not again.errors


def test_no_window_line_is_handed_to_a_window_without_the_lookup():
    """Every title, label, button, menu, message box and status line in the window modules passes through T (a
    module constant in words is declared with W); see tools/vf1_window_strings.py bypasses_in."""
    found = tool.bypasses()
    assert not found, "words shown without vf1_window_text.T:\n" + "\n".join(found[:80]) + (
        f"\n... and {len(found) - 80} more" if len(found) > 80 else "")


def test_every_name_left_for_later_and_every_module_listed_is_there():
    """LATER and NOT_WINDOW_WORDS name things that exist: a renamed or removed one is taken off, never kept as a
    blanket exception."""
    import ast
    for listing in (tool.LATER, tool.NOT_WINDOW_WORDS):
        for file_name, names in listing.items():
            assert file_name in wt.WINDOW_MODULES, file_name
            tree = ast.parse((ROOT / "patcher" / file_name).read_text(encoding="utf-8-sig"))
            defined = {t.id for node in tree.body if isinstance(node, (ast.Assign, ast.AnnAssign))
                       for t in (node.targets if isinstance(node, ast.Assign) else [node.target])
                       if isinstance(t, ast.Name)}
            defined |= {f.name for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
            assert not set(names) - defined, (file_name, sorted(set(names) - defined))
    for file_name in wt.WINDOW_MODULES:
        assert (ROOT / "patcher" / file_name).is_file(), file_name


def test_the_bypass_check_catches_each_kind_of_sink():
    source = '''
import tkinter as tk
from tkinter import messagebox, ttk
NOTE = "A sentence in a constant."
GOOD = W("x.good", "Fine.")
def f(window, status_var, n):
    window.title("Raw title")
    ttk.Label(window, text="Raw label")
    ttk.Label(window, text=f"{n} raw items")
    messagebox.showinfo("Raw", "Raw message", parent=window)
    status_var.set("Raw status")
    ttk.Label(window, text=T("x.ok", "Translated"))
    ttk.Label(window, text=T(GOOD))
    ttk.Label(window, text=f"{n}")
    ttk.Label(window, text="...")
'''
    found = "\n".join(tool.bypasses_in(source, "example.py"))
    for words in ("A sentence in a constant.", "Raw title", "Raw label", " raw items", "'Raw'", "Raw message",
                  "Raw status"):
        assert words in found, words
    for words in ("Translated", "Fine.", "'...'"):
        assert words not in found, words


def test_the_tool_refuses_an_f_string_and_a_name_used_with_two_englishes():
    with pytest.raises(tool.WindowTextError, match="f-string"):
        tool.calls_in('T("x.a", f"{n} items", n=n)', "example.py")
    with pytest.raises(tool.WindowTextError, match="written out"):
        tool.calls_in('T(name, "Words")', "example.py")


def test_the_tool_check_mode_passes():
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "vf1_window_strings.py"), "--check"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
