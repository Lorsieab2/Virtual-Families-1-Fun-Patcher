"""More Events' replacement chance slider (the owner, 2026-12-05: "Raise the island event replacement chance to 50%,
same rules all games even vf", "In owners defaults only", "Slider, 50% in OD"): one number, 0 to 100% in steps of 5,
set in More Events' Settings... window; 30 by default (Default Patches; Select All Patches leaves it), 50 in Owner's
Defaults. The patcher writes it into settings.ini [MoreEvents] ReplacePercent; vf1fun.dll reads it at start
(native/vf1fun/more_events.inc; its roll is checked in tests/test_more_events.py)."""
from __future__ import annotations

import json
from argparse import Namespace

import pytest

from conftest import MANIFEST, ROOT

import vf1_more_events as me
import vf1_patcher as vp
import vf1_patcher_gui as gui

ROW_ID = "MoreEvents"


def test_the_chance_is_written_to_settings_ini():
    old = b"[Cheats]\r\nInterestRate=7\r\n\r\n[Patches]\r\nMoreEvents=1\r\n"
    assert vp.more_events_replace_percent(old) == 30 and vp.more_events_replace_percent(None) == 30
    assert vp.with_more_events_replace_percent(old, None) == old                 # not given: kept as it is
    new = vp.with_more_events_replace_percent(old, 50)
    assert vp.read_ini_section(new, "MoreEvents") == {"ReplacePercent": "50"}
    assert vp.more_events_replace_percent(new) == 50
    assert vp.read_ini_section(new, "Cheats") == {"InterestRate": "7"}
    assert vp.read_ini_section(new, "Patches") == {"MoreEvents": "1"}
    for percent in (0, 5, 100):
        again = vp.with_more_events_replace_percent(new, percent)
        assert vp.more_events_replace_percent(again) == percent and again.count(b"[MoreEvents]") == 1
    assert vp.more_events_replace_percent(b"[MoreEvents]\r\nReplacePercent=lots\r\n") == 30
    for bad in (-5, 101, 42, True, "50"):
        with pytest.raises(vp.PatchError):
            vp.with_more_events_replace_percent(old, bad)


def test_the_command_line_takes_it():
    parse = vp.build_parser().parse_args
    assert parse(["apply", "--output-dir", "x", "--more-events-replace-percent", "50"]).more_events_replace_percent == 50
    assert parse(["apply", "--output-dir", "x", "--more-events-replace-percent", "0%"]).more_events_replace_percent == 0
    assert parse(["apply", "--output-dir", "x"]).more_events_replace_percent is None
    for bad in ("42", "105", "-5", "half"):
        with pytest.raises(SystemExit):
            parse(["apply", "--output-dir", "x", "--more-events-replace-percent", bad])


def test_a_build_writes_the_chance_and_keeps_it(workdir, vanilla_unchanged):
    from test_engine import apply, ini
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out, enable=[ROW_ID], more_events_replace_percent=50)
    assert vp.read_ini_section(ini(out), "MoreEvents") == {"ReplacePercent": "50"}
    assert vp.read_ini_section(ini(out), "Patches")[ROW_ID] == "1"
    apply(workdir, output_dir=out, enable=[ROW_ID])                                # not given: kept as it is
    assert vp.read_ini_section(ini(out), "MoreEvents") == {"ReplacePercent": "50"}
    apply(workdir, output_dir=out, enable=[ROW_ID], more_events_replace_percent=0)
    assert vp.read_ini_section(ini(out), "MoreEvents") == {"ReplacePercent": "0"}


def test_the_gui_hands_the_chance_to_the_patcher(tmp_path):
    ns = gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path),
                                   more_events_replace_percent=50)
    assert isinstance(ns, Namespace) and ns.more_events_replace_percent == 50
    assert gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path)) \
        .more_events_replace_percent is None
    settings = tmp_path / "local.json"
    assert gui.load_more_events_replace_percent(settings) == 30                   # nothing saved: the default
    gui.save_more_events_replace_percent(50, settings)
    assert gui.load_more_events_replace_percent(settings) == 50
    assert json.loads(settings.read_text(encoding="utf-8"))["more_events_replace_percent"] == 50
    settings.write_text(json.dumps({"more_events_replace_percent": 250}), encoding="utf-8")
    assert gui.load_more_events_replace_percent(settings) == 100                  # kept within the slider
    settings.write_text(json.dumps({"more_events_replace_percent": "x"}), encoding="utf-8")
    assert gui.load_more_events_replace_percent(settings) == 30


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
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def _settings_button_rows(app) -> set[str]:
    """The rows whose head holds a Settings... button, by their check box's text."""
    rows = set()
    for widget in _walk(app.settings_inner):
        if widget.winfo_class() == "TFrame":
            kids = widget.winfo_children()
            texts = [k.cget("text") for k in kids if k.winfo_class() in ("TCheckbutton", "TButton")]
            if gui.PATCH_SETTINGS_BUTTON in texts and texts:
                rows.add(texts[0])
    return rows


def test_the_row_has_a_settings_button(app):
    assert app.settings[ROW_ID].label in _settings_button_rows(app)


def test_the_settings_window_slider_and_box(app):
    assert app.more_events_replace_percent() == 30
    dialog = app.open_more_events_settings()
    assert app.open_more_events_settings() is dialog                               # a second click: the same window
    texts = [w.cget("text") for w in _walk(dialog) if w.winfo_class() == "TLabel"]
    note = gui.T(gui.MORE_EVENTS_SETTINGS_NOTE, default=me.REPLACE_PERCENT_DEFAULT,      # as the window fills it in
                 owners_default=me.REPLACE_PERCENT_OWNERS_DEFAULT)
    assert note == (f"Default {me.REPLACE_PERCENT_DEFAULT}%; Owner's Defaults "
                    f"{me.REPLACE_PERCENT_OWNERS_DEFAULT}%.")
    assert gui.MORE_EVENTS_SETTINGS_INTRO in texts and note in texts
    assert gui.MORE_EVENTS_REPLACE_LABEL + ":" in texts and "0%" in texts and "100%" in texts
    assert "more_events_replace_percent" in app.help_keys
    scale, box = dialog.scale, dialog.box
    assert (float(scale.cget("from")), float(scale.cget("to")), float(scale.cget("resolution"))) == (0, 100, 5)
    assert box.get() == "30%"
    scale.set(55)                                                                  # the track: saved at once
    dialog.update()
    assert app.more_events_replace_percent() == 55 and gui.load_more_events_replace_percent() == 55
    assert box.get() == "55%"
    box.delete(0, "end")
    box.insert(0, "42")
    dialog.commit()                                                                # a typed number: on a step
    assert app.more_events_replace_percent() == 40 and gui.load_more_events_replace_percent() == 40
    assert box.get() == "40%" and int(float(scale.get())) == 40
    box.delete(0, "end")
    box.insert(0, "lots")
    dialog.commit()                                                                # not a number: put back
    assert app.more_events_replace_percent() == 40 and box.get() == "40%"
    box.delete(0, "end")
    box.insert(0, "500")
    dialog.commit()
    assert app.more_events_replace_percent() == 100 and box.get() == "100%"
    app.select_owners_defaults()                                                   # the open window follows
    assert box.get() == "50%" and int(float(scale.get())) == 50
    dialog.close()
    assert not dialog.winfo_exists()
    app.select_default_settings()                                                  # closed: nothing follows, no error
    assert app.more_events_replace_percent() == 30


def test_owners_defaults_50_default_patches_30_select_all_leaves_it(app):
    app.select_owners_defaults()
    assert app.setting_vars[ROW_ID].get() is True
    assert app.more_events_replace_percent() == me.REPLACE_PERCENT_OWNERS_DEFAULT == 50
    assert gui.load_more_events_replace_percent() == 50
    app.select_default_settings()
    assert app.setting_vars[ROW_ID].get() is False
    assert app.more_events_replace_percent() == me.REPLACE_PERCENT_DEFAULT == 30
    assert gui.load_more_events_replace_percent() == 30
    app.select_all_settings()                                                      # ticks the row, never raises it
    assert app.setting_vars[ROW_ID].get() is True and app.more_events_replace_percent() == 30


def test_the_guides_and_the_row_say_it():
    guide = json.loads((ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8"))
    control = guide["controls"]["more_events_replace_percent"]
    assert control["title"] == "Replacement chance"
    words = " ".join(control["guide"])
    assert "0 to 100% in steps of 5" in words and "Default 30%" in words and "Owner's Defaults sets 50%" in words
    assert "never replaced" in words
    lines = next(p["guide"] for p in guide["patches"] if ROW_ID in p["ids"])
    assert any("30% chance (50% in Owner's Defaults" in line for line in lines)
    row = next(s for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"] if s["id"] == ROW_ID)
    assert "30% chance (50% in Owner's Defaults; 0 to 100% in steps of 5" in row["description"]
    assert "events you pick are never replaced" in row["description"]
    assert "30 to 50" not in row["description"]
    text = (ROOT / "release" / "How to Use.txt").read_text(encoding="utf-8")
    assert "30 to 50%" not in text and "Events you pick are never replaced." in text
    for words in (json.dumps(guide), MANIFEST.read_text(encoding="utf-8"), text):
        assert "(TEST)" not in words
