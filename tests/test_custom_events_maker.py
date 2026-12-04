"""The Custom Events Library (patcher/vf1_custom_events_maker.py): the form reads and writes the same text format the
patcher compiles, the examples are valid, and the window's New / New from an Example / Save / Duplicate / Delete
write the Custom Events folder as a player would by hand (Delete moves, never erases)."""
from __future__ import annotations

import tkinter as tk

import pytest

import vf1_custom_events as ce
import vf1_custom_events_maker as maker


def test_a_form_writes_the_format_and_reads_back():
    src = maker.Source(title="Zoë's Letter", kind="Email", subject="Hi 日本語", to="Grandma", sender="The Bakery",
                       enabled=False, content=["F05", "F23"], body="Text: Hello.\nChoice: Thanks\n    Money: +5\n")
    text = src.text()
    assert text.startswith("Event: Zoë's Letter\nKind: Email\nSubject: Hi 日本語\nTo: Grandma\nFrom: The Bakery\n"
                           "Enabled: no\nContent: F05, F23\nText: Hello.")
    ev = ce.parse(text, "t.txt")[0]
    assert ev.ok and ev.kind == ce.KIND_EMAIL and ev.subject == "Hi 日本語" and not ev.enabled
    assert ev.content == ["F05", "F23"] and ev.pages[0].choices[0].outcomes[0].effects[0].a == 5
    back = maker.read_source(text)
    assert back == maker.Source(**{**src.__dict__, "body": src.body.strip("\n")})   # the body as read: no last break
    # a popup writes no e-mail lines, even with words left in their boxes
    assert "Subject" not in maker.Source(title="P", subject="x", body="Text: y").text()


def test_a_file_splits_into_its_notes_and_events():
    text = "# notes\n\nEvent: A\nText: a\n    Event: indented is text\n\nEvent: B\nKind: Email\nText: b\n"
    pre, chunks = maker.split_events(text)
    assert pre == "# notes\n" and len(chunks) == 2
    assert maker.read_source(chunks[0]).body == "Text: a\n    Event: indented is text"
    assert maker.read_source(chunks[1]).kind == "Email"


def test_every_example_is_a_valid_event():
    for name, src in maker.EXAMPLES.items():
        events = ce.parse(src.text(), name)
        assert len(events) == 1 and events[0].ok, (name, events[0].problems)
    assert maker.EXAMPLES["An E-mail"].kind == "Email"
    assert len(ce.parse(maker.EXAMPLES["A Popup With Two Pages"].text(), "x")[0].pages) == 2


def test_file_names_leave_out_what_windows_refuses(tmp_path):
    assert maker.file_name_for('A: "B"/C?', tmp_path).name == "A BC.txt"
    (tmp_path / "A BC.txt").write_text("x")
    assert maker.file_name_for('A: "B"/C?', tmp_path).name == "A BC (2).txt"


@pytest.fixture()
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    r.withdraw()
    yield r
    r.destroy()


def test_the_window_makes_saves_duplicates_and_deletes(root, tmp_path, monkeypatch):
    monkeypatch.setattr(maker.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(maker.messagebox, "askyesnocancel", lambda *a, **k: False)
    lib = maker.open_library(root, tmp_path)
    assert lib.rows == []
    lib.new(maker.EXAMPLES["An E-mail"])
    assert lib.vars["kind"].get() == "Email" and str(lib.entries["subject"].cget("state")) == "normal"
    assert any("ready (an e-mail)" in line for line in lib.check())
    assert lib.save()
    path = tmp_path / "A Note From the Library.txt"
    ev = ce.load_folder(tmp_path)[0]
    assert ev.ok and ev.title == "A Note From the Library" and ev.kind == ce.KIND_EMAIL
    assert lib.listbox.get(0) == "Email: A Note From the Library"
    # an edit shows its problem at once, and saves into the same file
    lib.vars["kind"].set("Popup")
    lib._kind_changed()
    assert str(lib.entries["subject"].cget("state")) == "disabled"
    assert "Subject:, To: and From: are an e-mail's: add Kind: Email" not in lib.check()   # a popup drops them
    lib.body.insert("end", "\nMony: 5\n")
    lib._changed()
    assert any("unknown line Mony:" in line for line in lib.check())
    lib.body.delete("1.0", "end")
    lib.body.insert("1.0", "Text: Changed.\n")
    assert lib.save() and ce.load_folder(tmp_path)[0].pages[0].text == "Changed."
    assert [p.name for p in tmp_path.glob("*.txt")] == [path.name]
    # duplicate: a new file
    lib.duplicate()
    assert lib.save()
    assert sorted(p.name for p in tmp_path.glob("*.txt")) == ["A Note From the Library (copy).txt", path.name]
    # delete: moved to Deleted, never erased
    lib.delete()
    assert (tmp_path / maker.DELETED_FOLDER / "A Note From the Library (copy).txt").is_file()
    assert sorted(p.name for p in tmp_path.glob("*.txt")) == [path.name]
    lib.close()


def test_a_file_of_several_events_keeps_the_others(root, tmp_path, monkeypatch):
    monkeypatch.setattr(maker.messagebox, "askyesno", lambda *a, **k: True)
    f = tmp_path / "Mine.txt"
    f.write_text("# my notes\n\nEvent: One\nText: 1\n\nEvent: Two\nText: 2\n", encoding="utf-8")
    lib = maker.open_library(root, tmp_path)
    assert [r.title for r in lib.rows] == ["One", "Two"]
    lib._load(lib.rows[1])
    lib.vars["title"].set("Two Changed")
    assert lib.save()
    text = f.read_text(encoding="utf-8")
    assert text.startswith("# my notes\n\nEvent: One\n") and "Event: Two Changed" in text
    lib._load(lib.rows[0])
    lib.delete()
    assert "Event: One" not in f.read_text(encoding="utf-8") and "# my notes" in f.read_text(encoding="utf-8")
    assert (tmp_path / maker.DELETED_FOLDER / "One.txt").read_text(encoding="utf-8").startswith("Event: One")
    lib.close()


def test_text_boxes_have_cut_copy_paste(root, tmp_path):
    lib = maker.open_library(root, tmp_path)
    for w in (lib.body, *lib.entries.values()):
        labels = [w.edit_menu.entrycget(i, "label") for i in range(w.edit_menu.index("end") + 1)
                  if w.edit_menu.type(i) == "command"]
        assert labels == ["Cut", "Copy", "Paste", "Select All"]
    lib.close()
