"""The Custom Event Library window (patcher/vf1_custom_event_library.py), ported from the Virtual Villagers Fun
Patcher's Custom Island Event Library and its tests (tests/test_cie_library_window.py there).

Every file it writes is in the test's own temporary folder, and its Recycle Bin is a stand-in that only moves the
test's own files: no real Custom Events folder, save or Recycle Bin is touched.
"""
import shutil
import tkinter as tk
from pathlib import Path

import pytest

import vf1_custom_event_library as lib
import vf1_custom_events as ce
import vf1_how_to_use as how
import vf1_patcher_gui as gui
from conftest import MANIFEST

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "release" / "Custom Events" / lib.EXAMPLE_NAME

TWO_EVENTS = (
    "# My events, written by hand.\r\n"
    "\r\n"
    "Event: The Bake Sale\r\n"
    "Text: The neighbors hold a bake sale.\r\n"
    "Choice:   Buy a pie  \r\n"
    "    Money: -5\r\n"
    "    Food: +40\r\n"
    "Choice: Walk on\r\n"
    "\r\n"
    "# a note between the events\r\n"
    "Event: The Lost Kite\r\n"
    "Enabled: no\r\n"
    "Text: A kite lands in the yard.\r\n"
    "    {name} looks up.\r\n"
    "\r\n"
    "    Whose can it be?\r\n"
    "Choice: Keep it\r\n"
    "    Outcome: 3\r\n"
    "    Happiness: +10 person\r\n"
    "    Outcome: 1\r\n"
    "    Content: F16\r\n"
    "    Result: The neighbor's boy cries.\r\n"
    "    Next: Sorry\r\n"
    "Choice: Give it back\r\n"
    "\r\n"
    "Page: Sorry\r\n"
    "Text: {name} says sorry.\r\n"
)


def library_with(tmp_path, name="My Events.txt", text=TWO_EVENTS) -> Path:
    folder = tmp_path / "Custom Events"
    folder.mkdir()
    (folder / name).write_bytes(text.encode("utf-8"))
    return folder


class Said(list):
    """Every question and message the window showed, in order."""


class Bin:
    """The Recycle Bin stand-in: every path must be in the test's folder; each is moved into a "bin" folder."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.bin = folder.parent / "bin"
        self.bin.mkdir(exist_ok=True)
        self.calls = []

    def __call__(self, paths) -> None:
        self.calls.append([Path(p) for p in paths])
        for p in paths:
            assert Path(p).resolve().parent == self.folder.resolve()
            shutil.move(str(p), str(self.bin / Path(p).name))


# ------------------------------------------------------------------ the event and its file


def test_the_example_and_a_new_event_pass_every_check():
    assert lib.check_event(lib.new_event()) == []
    assert lib.check_event(lib.example_event(EXAMPLE.parent)) == []


def test_every_shipped_example_reads_back_as_the_same_event():
    for path in sorted((ROOT / "release" / "Custom Events").glob("*.txt")):
        for ev in ce.parse(lib.read_file(path).text, path.name):
            ev = lib.complete(ev)
            back = ce.parse(lib.write_event(ev).text)
            assert len(back) == 1 and back[0].problems == []
            assert lib.shape(lib.complete(back[0])) == lib.shape(ev), path.name


def test_a_file_saved_without_a_change_is_byte_for_byte_the_same(tmp_path):
    folder = library_with(tmp_path)
    shutil.copy(EXAMPLE, folder / EXAMPLE.name)
    for path in sorted(folder.glob("*.txt")):
        before = path.read_bytes()
        for index in range(len(ce.parse(lib.read_file(path).text))):
            ev, source = lib.read_event(folder, path.name, index)
            lib.save_in_file(folder, ev, source)
            assert path.read_bytes() == before, (path.name, index)


def test_an_edited_event_is_written_alone_and_the_rest_of_its_file_stays(tmp_path):
    folder = library_with(tmp_path)
    path = folder / "My Events.txt"
    ev, source = lib.read_event(folder, path.name, 0)
    ev.pages[0].choices[0].outcomes[0].effects[0].a = ev.pages[0].choices[0].outcomes[0].effects[0].b = -7
    lib.save_in_file(folder, ev, source)
    after = path.read_bytes().decode("utf-8")
    head, tail = TWO_EVENTS.split("Event: The Bake Sale")[0], TWO_EVENTS[TWO_EVENTS.index("\r\n\r\n# a note"):]
    assert after.startswith(head) and after.endswith(tail)             # the notes and the other event, as they were
    assert "    Money: -7\r\n" in after and "\n" not in after.replace("\r\n", "")   # the file's own line ends
    events = ce.parse(after)
    assert [e.title for e in events] == ["The Bake Sale", "The Lost Kite"] and not any(e.problems for e in events)
    assert events[0].pages[0].choices[0].outcomes[0].effects[0].a == -7
    assert not list(folder.glob(".tmp-*"))                              # written through a temporary file


def test_a_file_changed_outside_is_never_overwritten(tmp_path):
    folder = library_with(tmp_path)
    path = folder / "My Events.txt"
    ev, source = lib.read_event(folder, path.name, 1)
    path.write_bytes(path.read_bytes().replace(b"A kite lands", b"A red kite lands"))
    changed = path.read_bytes()
    ev.title = "Another title"
    with pytest.raises(lib.ChangedOutside):
        lib.save_in_file(folder, ev, source)
    with pytest.raises(lib.ChangedOutside):
        lib.delete_from_file(folder, source, Bin(folder))
    assert path.read_bytes() == changed


def test_save_as_adds_to_the_end_or_makes_a_new_file(tmp_path):
    folder = library_with(tmp_path)
    ev = lib.new_event("A Brand New Event")
    source = lib.add_to_file(folder, ev, "New.txt")
    assert source.index == 0 and (folder / "New.txt").read_text(encoding="utf-8").startswith("Event: A Brand New")
    before = (folder / "My Events.txt").read_bytes()
    source = lib.add_to_file(folder, ev, "My Events.txt")
    after = (folder / "My Events.txt").read_bytes()
    assert source.index == 2 and after.startswith(before)
    assert [e.title for e in ce.parse(after.decode("utf-8"))] == ["The Bake Sale", "The Lost Kite",
                                                                  "A Brand New Event"]


def test_delete_sends_the_file_to_the_recycle_bin(tmp_path):
    folder = library_with(tmp_path)
    recycle = Bin(folder)
    original = (folder / "My Events.txt").read_bytes()
    _ev, source = lib.read_event(folder, "My Events.txt", 0)
    gone, kept = lib.delete_from_file(folder, source, recycle)
    assert gone is False and kept.read_bytes() == original             # the file had another event; a backup kept
    assert (recycle.bin / "My Events.txt").read_bytes() == original    # the Recycle Bin keeps it as it was
    rest = (folder / "My Events.txt").read_bytes().decode("utf-8")
    assert [e.title for e in ce.parse(rest)] == ["The Lost Kite"] and rest.startswith("# My events")
    assert "\r\n\r\n\r\n" not in rest
    _ev, source = lib.read_event(folder, "My Events.txt", 0)
    (recycle.bin / "My Events.txt").unlink()
    assert lib.delete_from_file(folder, source, recycle)[0] is True    # its last event: the file goes whole
    assert not (folder / "My Events.txt").exists() and (recycle.bin / "My Events.txt").exists()


def test_a_failed_recycle_changes_nothing(tmp_path):
    folder = library_with(tmp_path)
    before = (folder / "My Events.txt").read_bytes()
    _ev, source = lib.read_event(folder, "My Events.txt", 0)

    def refused(_paths):
        raise OSError("Windows could not move the files to the Recycle Bin (error 0x78).")

    with pytest.raises(OSError):
        lib.delete_from_file(folder, source, refused)
    assert (folder / "My Events.txt").read_bytes() == before
    assert not list(folder.glob(".tmp-*"))                              # the other events' temporary file is gone


def test_the_other_events_are_written_before_the_file_goes_to_the_recycle_bin(tmp_path, monkeypatch):
    folder = library_with(tmp_path)
    before = (folder / "My Events.txt").read_bytes()
    _ev, source = lib.read_event(folder, "My Events.txt", 0)
    recycle = Bin(folder)
    real_fdopen = lib.os.fdopen

    class FullDisk:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.handle.close()
            return False

        def write(self, _data):
            raise OSError("There is not enough space on the disk.")

    writes = []

    def full_disk(fd, mode="r", *args, **kwargs):              # the backup is written; then the disk is full
        writes.append(fd)
        handle = real_fdopen(fd, mode, *args, **kwargs)
        return handle if len(writes) == 1 else FullDisk(handle)

    monkeypatch.setattr(lib.os, "fdopen", full_disk)
    with pytest.raises(OSError):
        lib.delete_from_file(folder, source, recycle)
    assert len(writes) == 2                                            # it got as far as the other events' write
    assert (folder / "My Events.txt").read_bytes() == before            # left in place, as the player is told
    assert not (recycle.bin / "My Events.txt").exists()                 # and never sent to the Recycle Bin
    assert not list(folder.glob(".tmp-*"))


def test_a_failed_move_after_the_recycle_bin_says_what_happened(tmp_path, monkeypatch):
    folder = library_with(tmp_path)
    _ev, source = lib.read_event(folder, "My Events.txt", 0)
    bin_ = Bin(folder)

    def refused(_src, _dst):
        raise OSError("Access is denied.")

    def recycle(paths):                                                 # the file goes to the bin, then moves fail
        bin_(paths)
        monkeypatch.setattr(lib.os, "replace", refused)

    with pytest.raises(lib.PartlyDeleted) as caught:
        lib.delete_from_file(folder, source, recycle)
    monkeypatch.undo()
    assert (bin_.bin / "My Events.txt").exists() and not (folder / "My Events.txt").exists()
    assert "went to the Recycle Bin" in str(caught.value)              # never "left in place"
    temps = list(folder.glob(".tmp-*.tmp"))
    assert len(temps) == 1 and temps[0].name in str(caught.value)      # the other events are kept, and named
    assert [e.title for e in ce.parse(temps[0].read_bytes().decode("utf-8"))] == ["The Lost Kite"]


def test_a_leftover_temporary_file_is_never_read_as_events(tmp_path, monkeypatch):
    folder = library_with(tmp_path)

    def crash(_src, _dst):
        raise OSError("the power went out")

    monkeypatch.setattr(lib.os, "replace", crash)
    with pytest.raises(OSError):
        lib.write_atomic(folder / "New.txt", b"Event: Half Written\r\n")
    monkeypatch.undo()
    (folder / ".tmp-left.tmp").write_bytes(b"Event: Half Written\r\n")  # one a crash left behind
    assert "Half Written" not in [e.title for e in lib.library_events(folder)]


def test_the_library_lists_every_event_of_every_file(tmp_path):
    folder = library_with(tmp_path)
    (folder / "Broken.txt").write_text("Event: Broken\nMoney: lots\n", encoding="utf-8")
    words = [e.words() for e in lib.library_events(folder)]
    assert words == ["Broken  (Broken.txt)  - 2 problem(s)", "The Bake Sale  (My Events.txt)",
                     "The Lost Kite  (My Events.txt)  - off"]
    assert lib.library_events(None) == [] and lib.library_events(tmp_path / "nowhere") == []


def test_a_paragraph_that_starts_like_a_keyword_is_a_problem_and_long_text_wraps_safely():
    ev = lib.new_event()
    ev.pages[0].text = "First words.\n\nMoney: is what we need."
    problems = lib.check_event(ev)
    assert [p.plain(ev) for p in problems] == [
        "The first page: a paragraph starts with \"Money:\", which the file would read as a keyword line. Reword "
        "the start of that paragraph."]
    ev.pages[0].text = ("word " * 30 + "Money: 5 " + "word " * 30).strip()
    assert lib.check_event(ev) == []
    written = lib.write_event(ev).text
    assert all(len(line) <= lib.WRAP + 10 for line in written.splitlines())
    assert not any(line.strip().startswith("Money:") for line in written.splitlines())
    assert ce.parse(written)[0].pages[0].text == ev.pages[0].text


def test_an_outcome_with_its_own_filters_or_weight_keeps_its_outcome_line():
    ev = lib.new_event()
    ev.pages[0].choices = [ce.Choice("Go", [ce.Outcome(content=["F16"])])]
    assert "    Outcome: 1\n    Content: F16\n" in lib.write_event(ev).text
    back = ce.parse(lib.write_event(ev).text)[0]
    assert back.content == [] and back.pages[0].choices[0].outcomes[0].content == ["F16"]
    ev.pages[0].choices[0].outcomes[0].content = []
    ev.pages[0].choices[0].outcomes[0].weight = 5
    assert "    Outcome: 5\n" in lib.write_event(ev).text


def test_the_game_checks_find_each_problem_and_name_its_part():
    ev = lib.new_event()
    ev.title = "x" * (ce.MAX_TITLE + 1)
    ev.pages[0].choices = [ce.Choice("Go", [ce.Outcome(next="Nowhere", effects=[ce.Effect("money", 0, 0)])])]
    ev.pages.append(ce.Page("Unseen", text="Never shown.", choices=[ce.Choice("", [ce.Outcome()])]))
    plain = [p.plain(ev) for p in lib.check_event(ev)]
    assert f"The title is longer than {ce.MAX_TITLE} characters." in plain
    assert "The first page, button \"Go\", outcome 1: Money: 0 changes nothing." in plain
    ev.pages[0].choices[0].outcomes[0].effects = []
    plain = [p.plain(ev) for p in lib.check_event(ev)]
    assert "The first page, button \"Go\", outcome 1: Next: there is no page called Nowhere." in plain
    ev.pages[0].choices[0].outcomes[0].next = "Unseen"
    ev.title = "Fine"
    assert lib.check_event(ev) == []
    ev.pages[1].choices[0].outcomes[0].next = "Unseen"                        # a loop
    plain = [p.plain(ev) for p in lib.check_event(ev)]
    assert plain == ["A loop of pages: Unseen > Unseen."]


def test_rename_and_delete_follow_every_link():
    ev = lib.new_event()
    ev.pages[0].choices = [ce.Choice("A", [ce.Outcome(next="Two")]), ce.Choice("B", [ce.Outcome(next="two")])]
    ev.pages.append(ce.Page("Two", text="Second.", choices=[ce.Choice("", [ce.Outcome()])]))
    lib.rename_page(ev, 1, "Second")
    assert [c.outcomes[0].next for c in ev.pages[0].choices] == ["Second", "Second"]
    assert lib.page_name_problem(ev, "second", 0) == "There is already a page called second."
    assert lib.page_name_problem(ev, "start", 1) == "Only the first page is called start."
    assert lib.page_name_problem(ev, "", 1) == "A page needs a name."
    lib.delete_page(ev, 1)
    assert [c.outcomes[0].next for c in ev.pages[0].choices] == ["", ""] and lib.check_event(ev) == []


def test_plain_words_for_changes():
    words = {k: lib.describe_effect(lib.new_effect(k)) for k in lib.EFFECT_ORDER}
    assert words["money"] == "Gain $50" and words["food"] == "Gain 100 food"
    assert words["happiness"] == "Happiness +10 for the event's family member"
    assert lib.describe_effect(ce.Effect("money", -20, 5)) == "Money changes by -$20 to $5, at random"
    assert lib.describe_effect(ce.Effect("cure", target=ce.TARGET_EVERYONE)) == "Cure everyone"
    assert set(lib.EFFECT_ORDER) == set(ce.EFFECT_CODES)                   # every change the game can make, no more
    for kind in lib.EFFECT_ORDER:                                          # each written as the game reads it
        ev = lib.new_event()
        ev.pages[0].choices[0].outcomes[0].effects = [lib.new_effect(kind)]
        assert lib.check_event(ev) == [], kind
        assert not lib.new_effect(kind).risky, kind
    assert lib.risk_words(ce.Effect("health", -5)) and lib.risk_words(ce.Effect("food_set", 0))
    assert lib.risk_words(ce.Effect("health", 5)) == ""


def test_the_chances_of_every_outcome():
    ev = lib.complete(ce.parse(TWO_EVENTS.replace("\r\n", "\n"))[1])
    assert lib.chances_text(ev).splitlines() == [
        "The first page",
        "  Button \"Keep it\"",
        "       75%  Happiness +10 for the event's family member",
        "       25%  a popup, then page Sorry",
        "  Button \"Give it back\"",
        "      100%  nothing happens",
        "",
        "Page Sorry",
        "  The OK button",
        "      100%  nothing happens"]


def test_file_names_from_titles():
    assert lib.file_stem("The Bake Sale!") == "The Bake Sale"
    assert lib.file_stem("???") == "Custom Event"
    assert len(lib.file_stem("x" * 100)) == 64
    assert lib.file_stem("José's Café Night") == "José s Café Night"     # accented letters are kept
    assert lib.file_stem('A<b>:c"d/e\\f|g?h*i') == "A b c d e f g h i"     # nothing Windows refuses
    assert lib.file_stem("The End...") == "The End"                     # no trailing dot
    assert lib.file_stem("con") == "con Event" and lib.file_stem("COM1") == "COM1 Event"


# ------------------------------------------------------------------ the window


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
def dialogs(monkeypatch):
    said = Said()
    answers = {"yes": True, "yes_no_cancel": False}
    monkeypatch.setattr(lib, "ASK_YES_NO", lambda title, words, **_k: said.append(words) or answers["yes"])
    monkeypatch.setattr(lib, "ASK_YES_NO_CANCEL",
                        lambda title, words, **_k: said.append(words) or answers["yes_no_cancel"])
    monkeypatch.setattr(lib, "SHOW_INFO", lambda title, words, **_k: said.append(words))
    monkeypatch.setattr(lib, "SHOW_ERROR", lambda title, words, **_k: said.append(words))
    said.answers = answers
    return said


@pytest.fixture
def window(tk_root, tmp_path, dialogs, monkeypatch):
    folder = library_with(tmp_path)
    monkeypatch.setattr(lib, "RECYCLE", Bin(folder))
    w = lib.open_library(tk_root, folder)
    w.withdraw()
    yield w
    if w.winfo_exists():
        w.library.dirty = False
        w.library.close()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def test_opens_resizable_with_its_tabs_and_closes(window):
    library = window.library
    assert window.title().startswith(lib.TITLE)
    assert window.resizable() == (True, True) and window.minsize() == (lib.MIN_WIDTH, lib.MIN_HEIGHT)
    assert [library.tabs.tab(t, "text") for t in library.tabs.tabs()] == ["Event", "Text", "Next", "Changes",
                                                                          "Check"]
    assert list(library.buttons) == ["New", "Open", "Save", "Save As...", "Duplicate", "Delete...", "Import...",
                                     "Export...", "New from the Example Event"]
    assert library.scrolling_label.cget("text") == f"Popups scroll in {lib.GAME_NAME}: only the text limits count"
    library.close()
    assert not window.winfo_exists()


def test_every_list_scrolls_both_ways(window):
    window.library.open_selected()
    lists = [w for w in walk(window) if w.winfo_class() in ("Listbox", "Treeview")]
    assert len(lists) == 5                         # the tree, the outcomes, the changes and both filter lists
    for widget in lists:
        assert str(widget.cget("yscrollcommand")) and str(widget.cget("xscrollcommand")), widget


def test_open_edit_save_and_the_status(window, dialogs):
    library = window.library
    assert [e.title for e in library.library] == ["The Bake Sale", "The Lost Kite"]
    library.event_box.current(1)
    library.open_selected()
    assert library.ev.title == "The Lost Kite" and not library.dirty
    assert "off: the patcher leaves it out" in library.status.cget("text")
    library.enabled_var.set(True)
    library._enabled_changed()
    library.refresh_now()
    assert library.dirty and "changed, not saved" in library.status.cget("text")
    assert library.save() is not None and not library.dirty
    text = (library.folder / "My Events.txt").read_bytes().decode("utf-8")
    assert "Enabled: yes" in text and text.startswith(TWO_EVENTS[:TWO_EVENTS.index("Event: The Lost Kite")])
    assert "the patcher puts it in the game" in library.status.cget("text")


def test_open_opens_the_event_chosen_even_when_saving_first_moves_the_list(window, dialogs):
    """Yes to "Save them before..." may add a file that sorts first: the event chosen still opens, not the one now at
    its place in the list."""
    library = window.library
    library.new()
    dialogs.answers["yes_no_cancel"] = True
    save_as = library.save_as
    library.save_as = lambda: save_as("A")
    library.event_box.current(1)
    library.open_selected()
    assert [e.file for e in library.library] == ["A.txt", "My Events.txt", "My Events.txt"]
    assert library.ev.title == "The Lost Kite"


def test_a_weight_edited_changes_the_chances(window):
    library = window.library
    library.event_box.current(1)
    library.open_selected()
    library.select_part((0, 0, 1))
    library.weight_var.set("9")
    library.refresh_now()
    assert "       75%  a popup, then page Sorry" in library.chances_shown()
    assert library.chance_label.cget("text") == "Chance: 75%"
    library.weight_var.set("x")                       # not a number: kept as it was
    assert library.ev.pages[0].choices[0].outcomes[1].weight == 9


def test_a_problem_leads_to_its_part(window):
    library = window.library
    library.select_part((0,))
    library.add_part()                                # a button on the first page
    assert library.part == (0, 0)
    library.select_part((0, 0, 0))
    library.add_effect("money")
    library.ev.pages[0].choices[0].outcomes[0].effects[0].a = 0
    library.ev.pages[0].choices[0].outcomes[0].effects[0].b = 0
    library.refresh_now()
    assert library.problem_lines() == ["The first page, button \"A new button\", outcome 1: Money: 0 changes "
                                       "nothing."]
    library.select_part((0,))
    assert library.jump_to_problem(0) == (0, 0, 0)
    assert library.tabs.tab(library.tabs.select(), "text") == "Text"
    assert str(library.status.cget("foreground")) == lib.RED


def test_add_a_part_after_an_outcome_makes_a_new_page(window):
    library = window.library
    library.select_part((0, 0, 0))                    # the first page's OK button's outcome
    library.add_part()
    assert [p.name for p in library.ev.pages] == ["start", "Page 2"] and library.part == (1,)
    assert library.ev.pages[0].choices[0].outcomes[0].next == "Page 2"
    assert library.problems == []
    library.name_var.set("The End")
    library.rename_part()
    assert library.ev.pages[0].choices[0].outcomes[0].next == "The End"
    library.delete_part()
    assert len(library.ev.pages) == 1 and library.ev.pages[0].choices[0].outcomes[0].next == ""


def test_changes_are_edited_on_their_form(window):
    library = window.library
    library.select_part((0, 0, 0))
    library.add_effect("health")
    form = [w for w in walk(library.effect_form) if w.winfo_class() == "TEntry"]
    form[0].delete(0, "end")
    form[0].insert(0, "-20")
    assert library.ev.pages[0].choices[0].outcomes[0].effects[0].a == -20
    assert "At your own risk" in library.effect_warning.cget("text")
    library.add_effect("cure")
    library.move_effect(-1)
    assert [x.kind for x in library.ev.pages[0].choices[0].outcomes[0].effects] == ["cure", "health"]
    library.remove_effect()
    assert [x.kind for x in library.ev.pages[0].choices[0].outcomes[0].effects] == ["health"]


def test_new_save_as_and_delete_go_through_the_recycle_bin(window, dialogs, monkeypatch):
    library = window.library
    library.new_from_example()
    assert library.ev.title == "Example Event" and library.ev.enabled and not library.ev.example
    monkeypatch.setattr(lib, "ASK_STRING", lambda *_a, **_k: "My Example")
    assert library.save() is not None
    assert (library.folder / "My Example.txt").is_file()
    assert any(e.file == "My Example.txt" for e in library.library)
    dialogs.answers["yes"] = False
    library.delete()
    assert (library.folder / "My Example.txt").is_file()             # No: nothing deleted
    dialogs.answers["yes"] = True
    library.delete()
    assert not (library.folder / "My Example.txt").exists()
    assert (library.folder.parent / "bin" / "My Example.txt").is_file()
    assert library.source is None and library.dirty
    assert dialogs[-1].startswith("Delete \"Example Event\"? Its file My Example.txt goes to the Recycle Bin.")


def test_unsaved_changes_are_asked_about_on_close(window, dialogs):
    library = window.library
    library.title_var.set("Changed")
    dialogs.answers["yes_no_cancel"] = None                      # Cancel (or Esc): the window stays
    library.close()
    assert window.winfo_exists() and library.dirty
    assert dialogs[-1] == ("\"Changed\" has changes that are not saved. Save them before closing?\n\nYes saves "
                           "them, No leaves them, Cancel goes back to the event.")
    dialogs.answers["yes_no_cancel"] = False                     # No: left, not written, and logged
    before = sorted(p.name for p in library.folder.iterdir())
    library.close()
    assert not window.winfo_exists()
    assert sorted(p.name for p in library.folder.iterdir()) == sorted(before + [lib.LOG_FOLDER])
    assert lib.log_path(library.folder).read_bytes().decode("utf-8").endswith(
        "  Left the changes to \"Changed\" not saved\r\n")


def test_yes_saves_before_leaving_and_a_save_not_made_stays(window, dialogs, monkeypatch):
    library = window.library
    library.event_box.current(0)
    library.open_selected()
    library.title_var.set("The Bigger Bake Sale")
    dialogs.answers["yes_no_cancel"] = True                      # Yes: saved, then the new event
    library.new()
    assert library.source is None and library.ev.title == "A New Event"
    assert [e.title for e in lib.library_events(library.folder)] == ["The Bigger Bake Sale", "The Lost Kite"]
    monkeypatch.setattr(lib, "ASK_STRING", lambda *_a, **_k: None)   # Yes, then Cancel on its file name: stays
    library.title_var.set("Not kept")
    library.close()
    assert window.winfo_exists() and library.dirty and library.ev.title == "Not kept"


def test_how_an_event_comes_is_picked_and_saved(window, dialogs):
    library = window.library
    library.event_box.current(0)
    library.open_selected()
    states = lambda: [str(entry.cget("state")) for entry in library.email_entries]   # noqa: E731
    assert library.kind_var.get() == "popup" and states() == ["disabled"] * 2 and not library.dirty
    library.kind_var.set("email")
    library._header_changed()
    library.subject_var.set("Cakes!")
    library.from_var.set("The school")
    assert states() == ["normal"] * 2 and library.dirty
    library.save()
    text = (library.folder / "My Events.txt").read_text(encoding="utf-8")
    assert "Version: 3\nKind: email\nSubject: Cakes!\nFrom: The school\n" in text and text.count("Version: 3") == 1
    # a popup again: no e-mail lines, the words still in the boxes for the next time
    library.kind_var.set("popup")
    library._header_changed()
    assert states() == ["disabled"] * 2 and library.subject_var.get() == "Cakes!"
    assert library.ev.subject == library.ev.sender == "" and lib.check_event(library.ev) == []
    library.kind_var.set("email")
    library._header_changed()
    assert (library.ev.subject, library.ev.sender) == ("Cakes!", "The school")
    library.subject_var.set("s" * 61)
    assert any("60" in p.words for p in lib.check_event(library.ev))
    library.new()
    assert library.kind_var.get() == "popup" and library.subject_var.get() == ""


def test_a_page_takes_seven_buttons_and_says_the_picture_may_go(window, dialogs, monkeypatch):
    library = window.library
    library.new()
    notes = lambda: [w.cget("text") for w in library.fit_frame.winfo_children()      # noqa: E731
                     if w.winfo_class() == "TLabel" and w.cget("text") == "Many answers may hide the picture."]
    while len(library.ev.pages[0].choices) < 4 or not library.ev.pages[0].choices[0].label:
        library.select_part((0,))
        library.add_button()
    library.select_part((0,))
    assert notes() == []
    while len(library.ev.pages[0].choices) < ce.MAX_CHOICES:
        library.select_part((0,))
        library.add_button()
    library.select_part((0,))
    assert len(notes()) == 1 and lib.check_event(library.ev) == [] and not dialogs
    assert "Version: 3" in lib.write_event(library.ev).text
    library.add_button()                                              # the eighth: refused
    assert len(library.ev.pages[0].choices) == 7 and dialogs == ["A page has at most 7 buttons."]


def test_save_keeps_a_backup_and_every_change_is_logged(window, dialogs, monkeypatch):
    library = window.library
    path = library.folder / "My Events.txt"
    original = path.read_bytes()
    library.event_box.current(1)
    library.open_selected()
    assert not (library.folder / lib.BACKUP_FOLDER).exists()      # nothing is written until Save
    library.enabled_var.set(True)
    library._enabled_changed()
    library.save()
    [backup] = (library.folder / lib.BACKUP_FOLDER).glob("My Events.txt *.bak")
    assert backup.read_bytes() == original and path.read_bytes() != original
    monkeypatch.setattr(lib, "ASK_STRING", lambda *_a, **_k: "Another")
    library.duplicate()
    library.save()
    assert not list((library.folder / lib.BACKUP_FOLDER).glob("Another.txt*"))   # a new file: nothing to keep
    library.delete()
    [deleted] = (library.folder / lib.BACKUP_FOLDER).glob("Another.txt *.bak")
    log = lib.log_path(library.folder).read_bytes().decode("utf-8").splitlines()
    assert [line[21:] for line in log] == [
        f"Saved in My Events.txt: \"The Lost Kite\" (the file as it was: Library Backups\\{backup.name}); "
        "0 problem(s)",
        "Saved in Another.txt: \"The Lost Kite copy\"; 0 problem(s)",
        f"Deleted \"The Lost Kite copy\": Another.txt went to the Recycle Bin (the file as it was: Library "
        f"Backups\\{deleted.name})"]
    assert lib.re.fullmatch(r"My Events\.txt \d{4}-\d\d-\d\d \d\d-\d\d-\d\d\.bak", backup.name)
    assert all(lib.re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  ", line) for line in log)
    # The patcher reads only the folder's own .txt files: the backups and the log are never events.
    assert [e.title for e in ce.load_folder(library.folder)] == ["The Bake Sale", "The Lost Kite"]


def test_a_backup_is_the_file_as_it_was_before_each_write(tmp_path):
    folder = library_with(tmp_path)
    path = folder / "My Events.txt"
    first = path.read_bytes()
    ev, source = lib.read_event(folder, path.name, 0)
    ev.title = "One"
    source = lib.save_in_file(folder, ev, source)
    assert source.backup.read_bytes() == first
    second = path.read_bytes()
    ev.title = "Two"
    newer = lib.save_in_file(folder, ev, source).backup
    assert newer != source.backup and newer.read_bytes() == second     # a backup of its own,
    assert source.backup.read_bytes() == first                         # and the older one is kept
    assert not list((folder / lib.BACKUP_FOLDER).glob(".tmp-*"))


def test_a_backup_never_writes_over_another(tmp_path):
    folder = library_with(tmp_path)
    path = folder / "My Events.txt"
    when = lib.datetime.datetime(2026, 12, 12, 9, 30, 0)
    first = lib.backup_path(path, when)
    first.parent.mkdir(parents=True)
    first.write_bytes(b"older")
    second = lib.backup_path(path, when)                               # the same second: a numbered name
    assert first.name == "My Events.txt 2026-12-12 09-30-00.bak"
    assert second.name == "My Events.txt 2026-12-12 09-30-00 (2).bak" and first.read_bytes() == b"older"


UNREAD = ("Event: Typo test\r\nEnabled: yes\r\nText: Hello there.\r\nChoice: Go\r\n    Mony: 50\r\n"
          "    Money: 10\r\nChoice: Stay\r\n    Outcome: 0\r\n    Happiness: +5 person\r\n")


def test_lines_the_editor_cannot_read_are_never_lost(tmp_path):
    folder = tmp_path / "Custom Events"
    folder.mkdir()
    path = folder / "t.txt"
    path.write_bytes(UNREAD.encode("utf-8"))
    ev, source = lib.read_event(folder, "t.txt", 0)
    assert ev.problems                                                 # what the patcher found stays on the event,
    checked = [p.words for p in lib.check_event(ev)]
    assert any("Mony" in w and "Save" in w for w in checked)           # and the Check tab names it
    ev.title = "Typo test 2"
    with pytest.raises(lib.UnreadLines):                               # Save would drop "Mony: 50": refused
        lib.save_in_file(folder, ev, source)
    assert path.read_bytes() == UNREAD.encode("utf-8")
    assert not (folder / lib.BACKUP_FOLDER).exists()
    kept = lib.add_to_file(folder, ev, "New.txt")                      # Save As keeps the changes as a new event
    assert kept.index == 0 and path.read_bytes() == UNREAD.encode("utf-8")
    ev2, source2 = lib.read_event(folder, "t.txt", 0)                  # unchanged, it saves byte for byte
    lib.save_in_file(folder, ev2, source2)
    assert path.read_bytes() == UNREAD.encode("utf-8")


def test_the_window_fits_any_screen_and_its_buttons_never_run_off():
    assert lib.window_size(1920, 1080) == (lib.WIDTH, lib.HEIGHT, (lib.MIN_WIDTH, lib.MIN_HEIGHT))
    width, height, least = lib.window_size(800, 600)
    assert width <= 800 - 80 and height <= 600 - 120 and least == (width, height)


def test_the_buttons_carry_on_in_a_second_row_when_narrow(window):
    library = window.library
    library._flow_buttons(lib.WIDTH)
    assert library.button_rows == 1
    library._flow_buttons(300)
    assert library.button_rows > 1
    assert all(b.winfo_manager() == "pack" for b in library.buttons.values())


def test_help_scrolls_and_says_what_is_left_out(window):
    help_window = window.library.show_help()
    text = window.library.help_box.get("1.0", "end")
    assert help_window.winfo_exists() and window.library.help_box.cget("yscrollcommand")
    for words in ("send someone away", "puzzle", "skills, titles or faith", "Roles tab", "Lists tab",
                  f"at most {ce.MAX_EVENTS} events", "Library Backups", "Nothing is written until you click Save"):
        assert words in text, words
    assert window.library.show_help() is help_window                       # one at a time
    help_window.destroy()


def test_past_the_200_events_the_patcher_uses_is_said():
    entries = [lib.Entry("a.txt", i, f"E{i}", 0, True) for i in range(ce.MAX_EVENTS + 1)]
    assert not lib.beyond_the_limit(entries, "a.txt", ce.MAX_EVENTS - 1)
    assert lib.beyond_the_limit(entries, "a.txt", ce.MAX_EVENTS)
    entries[0].enabled = False                                           # an event that is off does not count
    assert not lib.beyond_the_limit(entries, "a.txt", ce.MAX_EVENTS)


def test_import_and_export_share_an_event_as_a_file(window, tmp_path, monkeypatch):
    library = window.library
    out = tmp_path / "shared.txt"
    library.event_box.current(1)
    library.open_selected()
    monkeypatch.setattr(lib, "ASK_SAVE", lambda **_k: str(out))
    assert library.export_event() == out
    library.new()
    monkeypatch.setattr(lib, "ASK_OPEN", lambda **_k: str(out))
    library.import_event()
    assert library.ev.title == "The Lost Kite" and library.source is None and library.dirty
    assert lib.shape(library.ev) == lib.shape(lib.read_event(library.folder, "My Events.txt", 1)[0])


def test_the_window_shows_no_code_labels(window):
    words = " ".join(str(w.cget("text")) for w in walk(window) if w.winfo_class() in ("TLabel", "TButton",
                                                                                     "TCheckbutton"))
    for code in ("food_set", "house_mess", "clean_yard", "TARGET", "kind", ".py"):
        assert code not in words


# ------------------------------------------------------------------ where the patcher opens it


@pytest.fixture
def app(tk_root, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    folder = library_with(tmp_path)
    monkeypatch.setattr(ce, "default_folder", lambda patcher_dir=None: folder)
    top = tk.Toplevel(tk_root)
    top.withdraw()
    window = gui.VF1PatcherGUI(top)
    yield window
    for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
        tk_root.tk.call("after", "cancel", pending)
    top.destroy()


def test_a_button_in_custom_events_settings_and_a_tools_link_each_with_its_guide(app, dialogs):
    assert "custom_event_library" in app.help_keys                       # the Tools tab's link
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    settings = app.open_custom_events_window()
    buttons = [w for w in walk(settings) if w.winfo_class() == "TButton"]
    texts = [b.cget("text") for b in buttons]
    at = texts.index(gui.CUSTOM_EVENT_LIBRARY_BUTTON)
    assert texts[at + 1] == "?"
    buttons[at].invoke()
    library = app._custom_event_library
    assert library.winfo_exists() and library.title().startswith(lib.TITLE)
    assert app.custom_event_library() is library                          # one window at a time
    library.library.close()
    assert not library.winfo_exists()
    settings.destroy()
    guide = how.guide("custom_event_library")
    assert how.control_title("custom_event_library") == "Custom Event Library"
    assert "Recycle Bin" in " ".join(guide.lines) and "{name}" in " ".join(guide.lines)


# ------------------------------------------------------------------ the same module in both games

# The Virtual Families 1 and 2 patchers have one Custom Event Library: patcher/vf1_custom_event_library.py here and
# src/vf2_custom_event_library.py there are the same file but for the game's number (vf1_/vf2_, "Virtual Families
# 1"/"2"), hashed with the number taken out. For now they differ in one way: here every window line goes through the
# window-text lookup (vf1_window_text's W/T/E), which the Virtual Families 2 patcher does not have yet. So this
# repository pins its own hash (TWIN_SHA256) and records the hash it last matched there (VF2_LAST_SYNCED_SHA256, the
# pin of tests/test_custom_event_library.py in the Virtual Families 2 patcher, which has this same test). A change to
# the library there changes that pin: port the change here, then update both values. When the Virtual Families 2
# patcher gets its window-text lookup and the same converted library, the two hashes are one again.
TWIN_SHA256 = "546c72c78a46247660899b38b2dd98fc7a3a9f0d7dafd08dce44bc39c13136b4"
VF2_LAST_SYNCED_SHA256 = "e071e2f0551002e9ee453aaa86f57185bbd94f5b13c5e90388053b74ef5659a9"


def twin_text(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = lib.re.sub(r"\bvf[12]_", "vfN_", text)
    return lib.re.sub(r"Virtual Families [12]\b", "Virtual Families N", text)


def test_the_library_is_the_same_module_in_both_games():
    import hashlib
    text = Path(lib.__file__).read_bytes().decode("utf-8")
    assert hashlib.sha256(twin_text(text).encode("utf-8")).hexdigest() == TWIN_SHA256
