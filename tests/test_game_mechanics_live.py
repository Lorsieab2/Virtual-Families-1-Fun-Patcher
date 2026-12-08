"""Game Mechanics: live countdowns, Refresh, Auto-refresh, the "last written / game is running" line and Browse...
(ported from the Virtual Villagers Fun Patcher's src/vv_game_mechanics_window.py).

Saves are synthetic (tests/fixtures/vf1_saves rebuilt into a temporary save folder); nothing real is read or written.
"""
from __future__ import annotations

import json
import os
import struct

import pytest

import vf1_game_mechanics as gm
import vf1_game_mechanics_family as fam
import vf1_save
from test_game_mechanics_family import fixture, put, record_at
from test_tools_tab import NoProcesses, Running, app, documents, save, snapshot, tk_root  # noqa: F401 -- fixtures


# ---------------------------------------------------------------------------
# The due-time math
# ---------------------------------------------------------------------------


def test_the_timer_and_auto_refresh_constants_match_the_virtual_villagers_window():
    assert gm.TICK_MS == 1000
    assert gm.AUTO_REFRESH_SECONDS == 30
    assert gm.AUTO_REFRESH == "Auto-refresh every 30 seconds"
    assert gm.DUE_NOW == "due now (refresh to see the new state)"


@pytest.mark.parametrize("left, words", [
    (0.4, "in 1 s"), (1, "in 1 s"), (9, "in 9 s"), (59.2, "in 1 min 00 s"), (723, "in 12 min 03 s"),
    (7500, "in 2 h 05 min 00 s"), (3 * 86_400 + 4 * 3600 + 5 * 60 + 6, "in 3 d 4 h 05 min 06 s"),
    (0, gm.DUE_NOW), (-5, gm.DUE_NOW)])
def test_a_countdown_rounds_up_to_the_whole_second_and_is_due_at_zero(left, words):
    assert gm.countdown(1_000_000 + left, 1_000_000) == words


def test_the_countdowns_words_after_a_date():
    assert gm.countdown_span(110, 100) == " (in 10 s)"
    assert gm.countdown_span(100, 100) == ", " + gm.DUE_NOW


def test_each_countdown_goes_right_after_its_own_date():
    first, second = 1_800_000_000, 1_800_003_600
    fact = gm.Fact(gm.FAMILY, f"Grains until {gm.moment(first)}, Meats until {gm.moment(second)}.", gm.VERIFIED_C,
                   due=(first, second))
    text, spans = gm.live_text(fact, first - 65)
    assert text == (f"Grains until {gm.moment(first)} (in 1 min 05 s), Meats until {gm.moment(second)} "
                    f"(in 1 h 01 min 05 s).")
    assert [text[s.column:s.column + s.length] for s in spans] == [" (in 1 min 05 s)", " (in 1 h 01 min 05 s)"]
    assert [s.due for s in spans] == [first, second]


def test_a_moment_the_words_do_not_name_is_added_at_the_end():
    due = 1_800_000_000
    text, spans = gm.live_text(gm.Fact(gm.FAMILY, "Something happens", gm.VERIFIED_C, due=(due,)), due - 9)
    assert text == f"Something happens. Due: {gm.moment(due)} (in 9 s)."
    assert text[spans[0].column:spans[0].column + spans[0].length] == " (in 9 s)"


def test_a_fact_with_no_due_reads_as_before():
    fact = gm.Fact(gm.FAMILY, "Plain words.", gm.VERIFIED_C)
    assert fact.due == () and gm.live_text(fact, 0) == ("Plain words.", [])
    assert gm.line(fact) == f"{gm.BULLET}{gm.VERIFIED_C}  Plain words."


def test_the_rules_have_no_countdowns():
    """Only the save's own real-time stamps count down: no rule line carries a due."""
    assert all(f.due == () for f in gm.facts())


def _sick_family(tmp_path, left_home: bool = False):
    """A synthetic save: Rosella with two symptoms (one over, one running), Kikino with Grains and Meats running and
    Dairy over."""
    data = bytearray(fixture("pregnant_unborn_baby"))
    s = vf1_save.parse_save(bytes(data))
    rosella, kikino = record_at(bytes(data), 0), record_at(bytes(data), 1)
    saved = s.time.saved_at
    data[rosella + 0x104 + 0] = 1                                   # hiccups, already over
    struct.pack_into("<I", data, rosella + 0x10C + 0, saved - 60)
    data[rosella + 0x104 + 2] = 1                                   # an upset stomach, 2 hours to go
    struct.pack_into("<I", data, rosella + 0x10C + 8, saved + 7200)
    for k in range(4):
        data[kikino + 0x12C + k] = int(k in (0, 1, 2))
    struct.pack_into("<4I", data, kikino + 0x130, saved + 3600, saved - 10, saved + 50, saved - 10)
    path = put(tmp_path / "save", bytes(data))
    return path, s, saved


def test_symptoms_and_food_groups_count_down_to_the_saves_own_real_time_stamps(tmp_path):
    path, s, saved = _sick_family(tmp_path)
    facts = fam.facts(path)
    epoch = s.header.epoch
    sick = next(f for f in facts if f.text.startswith("Sick with hiccups"))
    assert sick.due == (float(epoch + saved + 7200),)              # the running symptom only, not the one over
    food = next(f for f in facts if f"Meats until {fam.when(s, saved + 50)}" in f.text)
    assert food.due == (float(epoch + saved + 3600), float(epoch + saved + 50))     # Grains and Meats, not Dairy
    text, spans = gm.live_text(food, epoch + saved)
    assert f"Grains until {fam.when(s, saved + 3600)} (in 1 h 00 min 00 s)" in text
    assert f"Meats until {fam.when(s, saved + 50)} (in 50 s)" in text
    assert f"Dairy until {fam.when(s, saved - 10)} (already over)" in text
    assert len(spans) == 2
    # Nothing else in the group counts down: ages, a pregnancy and careers run on the age clock, not a due moment.
    assert all(f is sick or f.text.startswith("Food groups when the family was saved") for f in facts if f.due)


def test_someone_who_left_home_gets_no_countdown(tmp_path):
    path, _s, _saved = _sick_family(tmp_path)
    data = bytearray(path.read_bytes())
    data[record_at(bytes(data), 0) + 1] = 1                         # Rosella has left home
    facts = fam.facts(put(tmp_path / "left", bytes(data)))
    assert any(f.text.startswith("Sick with hiccups") for f in facts)
    assert not any(f.due for f in facts if f.text.startswith("Sick with"))


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------


class Clock:
    def __init__(self, now: float):
        self.now = now

    def __call__(self) -> float:
        return self.now


def _open(app, monkeypatch, now):
    clock = Clock(now)
    monkeypatch.setattr(gm, "clock", clock)
    window = app.game_mechanics()
    app.root.update_idletasks()
    return window, clock


def test_auto_refresh_is_off_by_default_and_the_buttons_are_there(app, save, tmp_path, monkeypatch):
    put(save, fixture("generation6_left_home"), 1)
    window, _clock = _open(app, monkeypatch, 1_800_000_000)
    assert window.mechanics_auto.get() is False
    labels = [w.cget("text") for w in _walk(window) if w.winfo_class() in ("TButton", "TCheckbutton")]
    for label in ("Refresh", gm.AUTO_REFRESH, "Browse...", "Close"):
        assert label in labels
    assert "tick" in window.mechanics_jobs                          # the one timer is running
    window.mechanics_close()


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def test_the_window_ticks_the_countdowns_in_place_and_reads_nothing(app, save, tmp_path, monkeypatch):
    path, s, saved = _sick_family(tmp_path)
    put(save, path.read_bytes(), 1)
    before = snapshot(save)
    epoch = s.header.epoch
    window, clock = _open(app, monkeypatch, epoch + saved + 3590)
    page = window.text.get("1.0", "end")
    assert f"Grains until {fam.when(s, saved + 3600)} (in 10 s)" in page
    assert f"Meats until {fam.when(s, saved + 50)}, {gm.DUE_NOW}" in page
    assert f"an upset stomach (its time ends {fam.when(s, saved + 7200)} (in 1 h 00 min 10 s), real time)" in page
    reads = []
    monkeypatch.setattr(fam, "facts", lambda p: reads.append(p) or [])
    clock.now += 5
    window.mechanics_tick()
    page = window.text.get("1.0", "end")
    assert f"Grains until {fam.when(s, saved + 3600)} (in 5 s)" in page
    assert f"(in 1 h 00 min 05 s), real time)" in page
    clock.now += 5
    window.mechanics_tick()
    assert f"Grains until {fam.when(s, saved + 3600)}, {gm.DUE_NOW}" in window.text.get("1.0", "end")
    assert reads == []                                              # a tick reads no file
    assert str(window.text.cget("state")) == "disabled"
    assert snapshot(save) == before
    window.mechanics_close()


def test_auto_refresh_reads_again_every_30_seconds_only_when_ticked(app, save, tmp_path, monkeypatch):
    put(save, fixture("generation6_left_home"), 1)
    window, clock = _open(app, monkeypatch, 1_800_000_000)
    reads = []
    real = fam.facts
    monkeypatch.setattr(fam, "facts", lambda p: reads.append(p) or real(p))
    clock.now += gm.AUTO_REFRESH_SECONDS + 1
    window.mechanics_tick()
    assert reads == []                                              # off by default: nothing read again
    window.mechanics_auto.set(True)
    window.mechanics_auto_button.invoke()                           # ticking it starts a full 30 seconds
    window.mechanics_auto.set(True)
    clock.now += gm.AUTO_REFRESH_SECONDS - 1
    window.mechanics_tick()
    assert reads == []
    clock.now += 1
    window.mechanics_tick()
    assert len(reads) == 1
    window.mechanics_close()


def test_refresh_reads_the_families_again_and_keeps_the_chosen_one(app, save, monkeypatch):
    first = put(save, fixture("generation6_left_home"), 1)
    put(save, fixture("pregnant_unborn_baby"), 2)
    window, _clock = _open(app, monkeypatch, 1_800_000_000)
    window.family_box.current(1)
    window.family_box.event_generate("<<ComboboxSelected>>")
    window.update()
    first.unlink()                                                  # the test's own temporary copy
    window.mechanics_refresh()
    assert list(window.family_box.cget("values")) == [f"Save 2: Testificate!!! ({save.name})"]
    assert "Rosella: Female, 27 years" in window.text.get("1.0", "end")
    window.mechanics_close()


def test_the_line_says_when_the_save_was_written_and_when_the_game_is_running(app, save, monkeypatch):
    path = put(save, fixture("generation6_left_home"), 1)
    os.utime(path, (1_800_000_000, 1_800_000_000))
    window, _clock = _open(app, monkeypatch, 1_800_000_100)
    assert window.mechanics_status.cget("text") == f"The save was last written {gm.moment(1_800_000_000)}."
    window.mechanics_close()
    app._game_mechanics_window = None
    import vf1_save_backup as sb
    monkeypatch.setattr(sb, "WindowsProcesses", Running)
    window, _clock = _open(app, monkeypatch, 1_800_000_100)
    words = window.mechanics_status.cget("text")
    assert words.startswith(f"The game is running: values are from the last save at {gm.moment(1_800_000_000)}.")
    assert "every 10 real-life minutes by its autosave" in words and gm.INDEX in words
    assert str(window.mechanics_status.cget("foreground")) == gm.NOTE_RED
    window.mechanics_close()


def test_game_running_looks_for_the_folders_game_and_the_chosen_exe(tmp_path):
    class Only:
        def __init__(self, name):
            self.name = name

        def find(self, exe_name):
            return [1] if exe_name == self.name.casefold() else []

    folder = tmp_path / "Virtual Families - Modded"
    assert gm.game_running(folder, None, Only("virtual families - modded.exe"))
    assert not gm.game_running(folder, None, Only("Other.exe"))
    assert gm.game_running(folder, tmp_path / "Other.exe", Only("Other.exe"))
    assert not gm.game_running(folder, None, NoProcesses())
    assert gm.save_status(None, False) == ""


def test_browse_keeps_the_exe_for_the_save_folder_in_the_patchers_settings(app, save, tmp_path, monkeypatch):
    put(save, fixture("generation6_left_home"), 1)
    before = snapshot(save)
    exe = tmp_path / "Games" / "VF1 Modded.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ")
    asked = []
    monkeypatch.setattr(gm, "ask_exe", lambda parent, folder, current: asked.append((folder, current)) or str(exe))
    window, _clock = _open(app, monkeypatch, 1_800_000_000)
    window.mechanics_browse_exe()
    assert asked == [(save, None)]
    settings = json.loads((tmp_path / "local.json").read_text(encoding="utf-8"))
    assert settings[gm.SETTINGS_KEY] == {str(save): str(exe)}
    window.mechanics_close()
    app._game_mechanics_window = None
    window, _clock = _open(app, monkeypatch, 1_800_000_000)       # remembered next time
    window.mechanics_browse_exe()
    assert asked[-1] == (save, exe)
    assert snapshot(save) == before                                 # the save is never written
    window.mechanics_close()


def test_browse_refuses_a_file_that_is_not_a_program(app, save, tmp_path, monkeypatch):
    put(save, fixture("generation6_left_home"), 1)
    note = tmp_path / "notes.txt"
    note.write_text("x")
    monkeypatch.setattr(gm, "ask_exe", lambda parent, folder, current: str(note))
    window, _clock = _open(app, monkeypatch, 1_800_000_000)
    window.mechanics_browse_exe()
    assert app.shown and app.shown[-1][0] == "showerror"
    assert "is not a program (.exe). Nothing was changed." in app.shown[-1][1][1]
    assert not (tmp_path / "local.json").exists() or gm.SETTINGS_KEY not in json.loads(
        (tmp_path / "local.json").read_text(encoding="utf-8"))
    window.mechanics_close()


def test_closing_cancels_the_timer(app, save, monkeypatch):
    put(save, fixture("generation6_left_home"), 1)
    window, _clock = _open(app, monkeypatch, 1_800_000_000)
    path = str(window)
    window.mechanics_close()
    assert window.mechanics_jobs == {} and window.mechanics_live["closed"] is True
    pending = [app.root.tk.call("after", "info", job) for job in app.root.tk.splitlist(app.root.tk.call("after", "info"))]
    assert not any(path in " ".join(map(str, app.root.tk.splitlist(script))) for script in pending)


def test_destroying_the_window_also_cancels_the_timer(app, save, monkeypatch):
    put(save, fixture("generation6_left_home"), 1)
    window, _clock = _open(app, monkeypatch, 1_800_000_000)
    window.destroy()
    assert window.mechanics_jobs == {} and window.mechanics_live["closed"] is True
