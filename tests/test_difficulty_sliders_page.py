"""The Difficulty Sliders page (the Virtual Villagers Fun Patcher's, src/vv_fun_patcher_gui.py _open_difficulty_sliders):
every Difficulty Slider on one page, each beside its patch's name, grayed out with a note while its patch is not
ticked, with the Easy / Normal / Hard line above them. The numbers are the rows' Settings... windows' own (the same
variable, saved at once), and a change is written to the Run Log. The page has both scroll bars, fits the screen, and
leaves no Tcl background error behind when it closes."""
import sys
import time
import tkinter as tk

import pytest

import vf1_patcher_gui as gui
import vf1_sliders as sl
from conftest import MANIFEST
from test_scroll_bars_both import scroll_problems

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")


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
def errors(tk_root, monkeypatch):
    """The Tcl background errors and the callbacks' Python errors, noted instead of printed."""
    found: list = []
    tk_root.tk.createcommand("bgerror", lambda *message: found.append(message))
    monkeypatch.setattr(tk_root, "report_callback_exception", lambda *exc: found.append(exc))
    yield found
    tk_root.tk.deletecommand("bgerror")


@pytest.fixture
def app(tk_root, tmp_path, monkeypatch, errors):
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(gui, "DIFFICULTY_SLIDER_LOG_DELAY_MS", 20)
    top = tk.Toplevel(tk_root)
    top.withdraw()
    window = gui.VF1PatcherGUI(top)
    window.manifest_var.set(str(MANIFEST))
    assert window.load_manifest_settings()
    yield window
    for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
        tk_root.tk.call("after", "cancel", pending)
    top.destroy()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def pump(root, seconds: float = 0.2) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def log_text(app) -> str:
    return app.log_text.get("1.0", "end")


def row_labels(scale) -> list[str]:
    line = scale.master.master
    return [str(w.cget("text")) for w in walk(line) if w.winfo_class() == "TLabel"]


def test_the_main_window_button_opens_the_page_once(app):
    buttons = [w for w in walk(app.root) if w.winfo_class() == "TButton"
               and str(w.cget("text")) == gui.DIFFICULTY_SLIDERS_BUTTON]
    assert len(buttons) == 1 and "difficulty_sliders" in app.help_keys
    buttons[0].invoke()
    page = app._difficulty_sliders_window
    assert page is not None and page.winfo_exists() and page.title() == "Difficulty Sliders"
    assert app.open_difficulty_sliders() is page                      # a second click brings it forward
    page.close()
    assert app._difficulty_sliders_window is None and app._difficulty_slider_rows == []


def test_the_page_lists_every_slider_with_its_patch_name(app):
    page = app.open_difficulty_sliders()
    app.root.update_idletasks()
    assert [row[0] for row in page.rows] == [s.setting_id for s in sl.SLIDERS]
    texts = [str(w.cget("text")) for w in walk(page) if w.winfo_class() == "TLabel"]
    assert gui.DIFFICULTY_SLIDERS_INTRO in texts and "Difficulty:" in texts
    for (setting_id, scale, box, _note), slider in zip(page.rows, sl.SLIDERS):
        assert app.settings[setting_id].label == slider.name            # the slider's name is its patch's name
        assert f"{slider.name}:" in row_labels(scale)
        assert box.winfo_class() == "TEntry" and scale.winfo_class() == "Scale"
    page.close()


def test_the_off_note_appears_exactly_when_the_patch_is_off(app):
    app.clear_all_settings()
    page = app.open_difficulty_sliders()
    app.root.update_idletasks()
    for setting_id, scale, box, note in page.rows:
        assert str(note.cget("text")) == gui.DIFFICULTY_SLIDER_OFF_NOTE == "(its patch is not ticked)"
        assert str(scale.cget("state")) == "disabled" and box.instate(["disabled"])
    app.setting_vars["SalaryMultiplier"].set(True)                    # ticked on the Patches tab: the note goes
    for setting_id, scale, box, note in page.rows:
        on = setting_id == "SalaryMultiplier"
        assert str(note.cget("text")) == ("" if on else gui.DIFFICULTY_SLIDER_OFF_NOTE), setting_id
        assert str(scale.cget("state")) == ("normal" if on else "disabled")
        assert box.instate(["!disabled"] if on else ["disabled"])
    app.select_owners_defaults()                                      # every slider row ticked
    assert all(str(note.cget("text")) == "" for *_rest, note in page.rows)
    assert app.load_manifest_settings()                               # the rows rebuilt: the notes still follow
    for setting_id, _scale, _box, note in page.rows:
        on = app.setting_vars[setting_id].get()
        assert str(note.cget("text")) == ("" if on else gui.DIFFICULTY_SLIDER_OFF_NOTE), setting_id
    app.setting_vars["PricesMultiplier"].set(True)
    app.setting_vars["SalaryMultiplier"].set(False)
    notes = {row[0]: str(row[3].cget("text")) for row in page.rows}
    assert notes["PricesMultiplier"] == "" and notes["SalaryMultiplier"] == gui.DIFFICULTY_SLIDER_OFF_NOTE
    page.close()


def test_a_change_saves_the_same_number_as_the_rows_window_and_is_logged(app, monkeypatch):
    app.select_owners_defaults()
    pump(app.root)                                                    # Owner's Defaults' own lines
    page = app.open_difficulty_sliders()
    window = app.open_slider_settings("PricesMultiplier")
    window_box = next(w for w in walk(window) if w.winfo_class() == "TEntry")
    window_scale = next(w for w in walk(window) if w.winfo_class() == "Scale")
    _id, scale, box, _note = page.rows[0]
    before = log_text(app)
    box.text_variable.set("-2")
    box.commit()
    assert app.slider_number("prices_multiplier") == 0.5
    assert window_box.text_variable.get() == "-2" and window_scale.position.get() == scale.position.get()
    assert gui.load_slider_settings()["prices_multiplier"] == 0.5               # saved at once, as the window saves
    pump(app.root)
    added = log_text(app)[len(before) - 1:]
    assert added.count("Difficulty Sliders: 0.1-10x Prices set to 0.5x (was 2x).") == 1
    # The row's window changes it: the page follows, saved. A drag is one line, once it settles (here: as the page
    # closes, the wait made longer than the test).
    monkeypatch.setattr(gui, "DIFFICULTY_SLIDER_LOG_DELAY_MS", 600_000)
    for position in (900, 800, sl.slider_position(sl.BY_ID["PricesMultiplier"], 3)):
        window_scale.set(position)
        app.root.update()
    assert app.slider_number("prices_multiplier") == 3 and box.text_variable.get() == "3"
    assert gui.load_slider_settings()["prices_multiplier"] == 3
    assert log_text(app)[len(before) - 1:].count("Difficulty Sliders:") == 1         # still waiting
    window.destroy()                                                  # a window closing writes it at once
    added = log_text(app)[len(before) - 1:]
    assert added.count("0.1-10x Prices set to") == 2 and "0.1-10x Prices set to 3x (was 0.5x)." in added
    # The bank's rate, in percent: written as the page closes.
    bank = page.rows[5]
    assert bank[0] == "BankInterestRate"
    bank[2].text_variable.set("5")
    bank[2].commit()
    pump(app.root)
    assert log_text(app)[len(before) - 1:].count("Difficulty Sliders:") == 2
    page.close()
    assert "Difficulty Sliders: 1-11% Bank Interest Rate set to 5% (was 1%)." in log_text(app)
    assert gui.load_slider_settings()["interest_rate_percent"] == 5


def test_the_presets_on_the_page(app):
    page = app.open_difficulty_sliders()
    buttons = {str(w.cget("text")): w for w in walk(page) if w.winfo_class() == "TButton"}
    assert {"Easy", "Normal", "Hard", "?", "Close"} <= set(buttons)
    buttons["Hard"].invoke()
    assert {s.setting_id for s in sl.SLIDERS if app.setting_vars[s.setting_id].get()} == sl.preset_ticks("Hard")
    assert app.slider_values() == {s.key: sl.preset_numbers("Hard")[s.setting_id] for s in sl.SLIDERS}
    for (setting_id, _scale, box, note), slider in zip(page.rows, sl.SLIDERS):
        assert box.text_variable.get() == sl.value_label(slider, sl.preset_numbers("Hard")[setting_id])
        off = setting_id not in sl.preset_ticks("Hard")
        assert str(note.cget("text")) == (gui.DIFFICULTY_SLIDER_OFF_NOTE if off else ""), setting_id
    buttons["Normal"].invoke()
    assert all(str(note.cget("text")) == gui.DIFFICULTY_SLIDER_OFF_NOTE for *_rest, note in page.rows)
    pump(app.root)
    lines = [line for line in log_text(app).splitlines() if line.startswith("Difficulty Sliders:")]
    assert lines[0].startswith("Difficulty Sliders: the Hard level set 0.1-10x Prices to 2x (was 1x), ")
    assert lines[1].startswith("Difficulty Sliders: the Normal level set 0.1-10x Prices to 1x (was 2x), ")
    assert len(lines) == 2                                            # one line a level, none twice
    # The presets' line stays on the Patches tab too.
    texts = [str(w.cget("text")) for w in walk(app.settings_inner) if w.winfo_class() in ("TButton", "TLabel")]
    assert "Difficulty:" in texts and {"Easy", "Normal", "Hard"} <= set(texts)
    page.close()


def test_the_page_has_both_scroll_bars_and_fits_the_screen(app):
    app.root.geometry("+-20000+-20000")             # shown (a page of a hidden window is hidden too), off the screen
    app.root.deiconify()
    page = app.open_difficulty_sliders()
    page.attributes("-alpha", 0.0)
    page.update_idletasks()
    assert scroll_problems(page) == []
    page.update()
    assert page.winfo_width() <= page.winfo_screenwidth() and page.winfo_height() <= page.winfo_screenheight()
    page.close()


def test_no_tcl_error_is_left_after_closing(app, errors, tk_root):
    page = app.open_difficulty_sliders()
    page.rows[0][2].text_variable.set("4")
    page.rows[0][2].commit()                                          # a Run Log line is waiting
    page.destroy()
    pump(tk_root, 0.3)
    assert errors == []
    assert "0.1-10x Prices set to 4x" in log_text(app)
    assert app._difficulty_sliders_window is None
    app.slider_vars["prices_multiplier"].set(2)                       # logged with the page closed too
    pump(tk_root, 0.2)
    assert errors == [] and "0.1-10x Prices set to 2x (was 4x)." in log_text(app)
    # The patcher closed with the page open and a line waiting.
    page = app.open_difficulty_sliders()
    page.rows[1][2].text_variable.set("3")
    page.rows[1][2].commit()
    app.root.destroy()
    pump(tk_root, 0.3)
    assert errors == []


# ===================================================================== the rows' Settings... windows and the Run Log
def test_a_rows_window_is_grayed_with_the_note_while_its_patch_is_off(app):
    """The main PC, 2026-12-13: a row's Settings... window grays its slider and box, with the page's note, while its
    patch is not ticked, following the ticks and Load Manifest Settings."""
    app.clear_all_settings()
    window = app.open_slider_settings("SalaryMultiplier")
    _id, scale, box, note = window.slider_row
    assert str(note.cget("text")) == gui.DIFFICULTY_SLIDER_OFF_NOTE
    assert str(scale.cget("state")) == "disabled" and box.instate(["disabled"])
    app.setting_vars["SalaryMultiplier"].set(True)
    assert str(note.cget("text")) == "" and str(scale.cget("state")) == "normal" and box.instate(["!disabled"])
    app.setting_vars["SalaryMultiplier"].set(False)
    assert str(note.cget("text")) == gui.DIFFICULTY_SLIDER_OFF_NOTE and box.instate(["disabled"])
    app.select_owners_defaults()
    assert str(note.cget("text")) == ""
    assert app.load_manifest_settings()                               # the rows rebuilt: the window still follows
    on = app.setting_vars["SalaryMultiplier"].get()
    assert str(note.cget("text")) == ("" if on else gui.DIFFICULTY_SLIDER_OFF_NOTE)
    app.setting_vars["SalaryMultiplier"].set(not on)
    assert str(note.cget("text")) == (gui.DIFFICULTY_SLIDER_OFF_NOTE if on else "")
    window.destroy()
    assert all(row[1].winfo_exists() for row in app._difficulty_slider_rows)


def test_a_rows_window_change_is_logged_with_the_page_closed_one_line_a_drag(app, monkeypatch):
    app.setting_vars["PricesMultiplier"].set(True)
    pump(app.root)
    assert app._difficulty_sliders_window is None
    window = app.open_slider_settings("PricesMultiplier")
    scale = window.slider_row[1]
    before = log_text(app)
    monkeypatch.setattr(gui, "DIFFICULTY_SLIDER_LOG_DELAY_MS", 600_000)   # the wait outlasts the drag
    for position in (900, 800, 700, sl.slider_position(sl.BY_ID["PricesMultiplier"], 3)):
        scale.set(position)
        app.root.update()
    assert app.slider_number("prices_multiplier") == 3
    assert log_text(app) == before                                    # nothing yet: the number is still moving
    pending = app.root.tk.splitlist(app.root.tk.call("after", "info"))
    assert app._slider_log_job in pending                             # one wait, started again by each move
    app.log_slider_changes()                                          # what the wait runs once the number settles
    added = log_text(app)[len(before) - 1:]
    assert added.count("Difficulty Sliders:") == 1 and "0.1-10x Prices set to 3x (was 1x)." in added
    window.box_text = window.slider_row[2].text_variable
    window.box_text.set("5")
    window.slider_row[2].commit()
    window.destroy()                                                  # the line is written as the window closes
    assert "Difficulty Sliders: 0.1-10x Prices set to 5x (was 3x)." in log_text(app)


def test_a_level_is_logged_with_the_page_closed(app):
    assert app._difficulty_sliders_window is None
    buttons = {str(w.cget("text")): w for w in walk(app.settings_inner) if w.winfo_class() == "TButton"}
    buttons["Easy"].invoke()                                          # the Patches tab's Difficulty line
    pump(app.root)
    lines = [line for line in log_text(app).splitlines() if line.startswith("Difficulty Sliders:")]
    assert len(lines) == 1
    assert lines[0].startswith("Difficulty Sliders: the Easy level set 0.1-10x Prices to 0.5x (was 1x), ")
    assert "1-11% Bank Interest Rate to 11% (was 10%)" in lines[0] and "Age Timer" not in lines[0]
    app.select_difficulty_preset("Easy")                              # again: nothing changes
    lines = [line for line in log_text(app).splitlines() if line.startswith("Difficulty Sliders:")]
    assert lines[1:] == ["Difficulty Sliders: the Easy level left every slider as it was."]
    app.select_owners_defaults()                                      # Owner's Defaults: a line a slider
    pump(app.root)
    assert "Difficulty Sliders: 0.1-10x Prices set to 2x (was 0.5x)." in log_text(app)


def test_a_line_waiting_is_written_when_the_patcher_closes(app, errors, tk_root, monkeypatch):
    written: list[str] = []
    real = app._append_log
    monkeypatch.setattr(app, "_append_log", lambda text: (written.append(text), real(text)))
    monkeypatch.setattr(app, "_save_current_paths", lambda: None)
    monkeypatch.setattr(gui, "DIFFICULTY_SLIDER_LOG_DELAY_MS", 600_000)
    # The window's own first layout passes run first (closed before them, the patcher leaves idle work of its rows
    # and button rows behind, as on main: not the sliders').
    pump(tk_root, 0.5)
    app.slider_vars["salary_multiplier"].set(2)
    assert written == []
    app._on_close()                                                   # the patcher's close button
    assert written == ["Difficulty Sliders: 0.1-10x Salary Payouts set to 2x (was 1x).\n"]
    pump(tk_root, 0.3)
    assert errors == []
