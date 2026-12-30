"""The Difficulty Sliders (patcher/vf1_sliders.py, native/vf1fun/sliders.inc): eleven rows, each off for players and ticked
by Owner's Defaults, each with a 0.1x-10x number (the bank's rate 1% to 11%) in its own Settings window.

Always: the rows, their numbers, the defaults and the Owner's Defaults values, clamping and rounding, the command line,
settings.ini [Sliders], the window, and the DLL source (every site checked first, GetRandom never called more often).
With the vanilla game (VF1_VANILLA_DIR) and the MSVC toolchain: a harness DLL that includes native/vf1fun/vf1fun.cpp
is mapped beside the vanilla exe in unicorn (tests/kids_emu.py) and the game's own code is run at every changed site,
before and after, with GetRandom counted."""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
import tkinter as tk
from pathlib import Path

import pytest

import vf1_patcher as vp
import vf1_patcher_gui as gui
import vf1_sliders as sl
import vf1_how_to_use as how
from conftest import MANIFEST, ROOT

NATIVE = ROOT / "native"
SOURCE = NATIVE / "vf1fun" / "vf1fun.cpp"
INC = (NATIVE / "vf1fun" / "sliders.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
FEATURES = (NATIVE / "vf1fun" / "features.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
PAGES = (NATIVE / "vf1fun" / "pages.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
CPP = SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
ROWS = {s["id"]: s for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"]}
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

# The owner's numbers (2026-11-29): Prices 2x, Sickness 2x, Food eaten 2x, Career progress 1x, Salary 0.5x, Interest
# 1%, Food gained 1x, Age timer 1x, Practice success 1x. 2026-12-03: Event and Collectible Frequency split in two, as
# the Virtual Villagers patcher's More Frequent Island Events (4x in Owner's Defaults) and Collectible and Mushroom
# Frequency (1x): Event Frequency 4x, Collectible Frequency 1x.
OWNERS = {"PricesMultiplier": 2, "SicknessMultiplier": 2, "FoodEatenMultiplier": 2, "CareerProgressMultiplier": 1,
          "SalaryMultiplier": 0.5, "BankInterestRate": 1, "FoodGainMultiplier": 1, "AgeSpeedMultiplier": 1,
          "PracticeSuccessMultiplier": 1, "EventFrequencyMultiplier": 4, "CollectibleFrequencyMultiplier": 1}
KEYS = {"PricesMultiplier": ("prices_multiplier", "Prices"), "SicknessMultiplier": ("sickness_multiplier", "Sickness"),
        "FoodEatenMultiplier": ("food_eaten_multiplier", "FoodEaten"),
        "CareerProgressMultiplier": ("career_progress_multiplier", "CareerProgress"),
        "SalaryMultiplier": ("salary_multiplier", "Salary"),
        "BankInterestRate": ("interest_rate_percent", "BankInterestRate"),
        "FoodGainMultiplier": ("food_gain_multiplier", "FoodGain"),
        "AgeSpeedMultiplier": ("age_speed_multiplier", "AgeSpeed"),
        "PracticeSuccessMultiplier": ("skill_success_multiplier", "PracticeSuccess"),
        "EventFrequencyMultiplier": ("event_frequency_multiplier", "EventFrequency"),
        "CollectibleFrequencyMultiplier": ("collectible_frequency_multiplier", "CollectibleFrequency")}


# ===================================================================== the rows and the numbers
def test_eleven_rows_off_for_players_in_their_own_section():
    rows = [r for r in ROWS.values() if r.get("category") == "sliders"]
    assert [r["id"] for r in rows] == list(OWNERS) == [s.setting_id for s in sl.SLIDERS]
    for row in rows:
        assert row["default"] is False and "requires" not in row and row["description"]
        assert row["label"] == sl.BY_ID[row["id"]].name
        assert row["description"].endswith(f"Owner's Defaults: {sl.plain_label(sl.BY_ID[row['id']], OWNERS[row['id']])}.") \
            or row["description"].endswith("Owner's Defaults: 1x (the normal game).")
    assert ("sliders", "Difficulty Sliders", "#1f4e9e") in gui.SETTING_CATEGORIES
    assert [c[0] for c in gui.SETTING_CATEGORIES].index("sliders") < [c[0] for c in gui.SETTING_CATEGORIES].index(
        "experimental")


def test_the_keys_and_the_owners_numbers_are_pinned():
    assert {s.setting_id: (s.key, s.ini_key) for s in sl.SLIDERS} == KEYS
    assert {s.setting_id: s.owners_default for s in sl.SLIDERS} == OWNERS
    for s in sl.SLIDERS:
        assert s.owners_default in s.range
        assert s.default == (10 if s.percent else 1)
    assert [s.setting_id for s in sl.SLIDERS if s.percent] == ["BankInterestRate"]


def test_the_range_is_tenths_from_a_tenth_to_ten():
    r = sl.MULTIPLIER_RANGE
    assert (r[0], r[-1], len(r)) == (0.1, 10, 100)
    assert list(r)[:3] == [0.1, 0.2, 0.3] and list(r)[9] == 1 and list(r)[-1] == 10
    assert 0.5 in r and 2 in r and 0.05 not in r and 0 not in r and 10.1 not in r and 0.25 not in r
    assert (r.clamp(0), r.clamp(-3), r.clamp(500), r.clamp(0.25), r.clamp(1.04), r.clamp(float("inf"))) == \
        (0.1, 0.1, 10, 0.2, 1, 10)
    assert r.clamp(True) is None and r.clamp("2") is None and r.clamp(float("nan")) is None
    i = sl.INTEREST_RANGE
    assert list(i) == list(range(1, 12)) and (i.clamp(0), i.clamp(12), i.clamp(4.4), i.clamp(4.6)) == (1, 11, 4, 5)
    assert 1.5 not in i and 11 in i and 0 not in i


def test_numbers_are_written_as_the_dll_reads_them():
    assert [sl.multiplier_text(v) for v in (2, 0.5, 10, 0.1, 1.5, 2.0)] == ["2", "0.5", "10", "0.1", "1.5", "2"]
    with pytest.raises(ValueError):
        sl.multiplier_text(0.25)
    assert [sl.parse_multiplier(t) for t in ("2", "2x", " .5 ", "1,5", "10%", "x", "", "1.", "-2", "1e3")] == \
        [2, 2, 0.5, 1.5, 10, None, None, 1, -2, None]


def test_the_label_reads_minus_ten_to_ten_as_in_the_villagers_patcher():
    s = sl.BY_ID["SalaryMultiplier"]
    assert [sl.value_label(s, v) for v in (0.1, 0.5, 1, 2, 10, 0.3)] == ["-10", "-2", "1", "2", "10", "-3.3"]
    assert [sl.typed_value(s, t) for t in ("-2", "-10", "0.5", "2x", "-1", "0", "-0.5", "50", "-50", "x")] == \
        [0.5, 0.1, 0.5, 2, 1, 1, 1, 10, 0.1, None]
    assert sl.typed_value(s, sl.value_label(s, 0.3)) == 0.3        # every tenth reads back as itself
    for v in sl.MULTIPLIER_RANGE:
        assert sl.typed_value(s, sl.value_label(s, v)) == v
    bank = sl.BY_ID["BankInterestRate"]
    assert [sl.value_label(bank, v) for v in (1, 10, 11)] == ["1%", "10%", "11%"]
    assert [sl.typed_value(bank, t) for t in ("1", "5%", "0", "-3", "40", "4.6")] == [1, 5, 1, 1, 11, 5]


def test_the_track_is_logarithmic_with_one_in_the_middle():
    s = sl.BY_ID["PricesMultiplier"]
    assert sl.slider_position(s, 1) == sl.SLIDER_STEPS // 2
    assert (sl.slider_position(s, 0.1), sl.slider_position(s, 10)) == (0, sl.SLIDER_STEPS)
    for v in sl.MULTIPLIER_RANGE:
        assert sl.slider_value(s, sl.slider_position(s, v)) == v
    bank = sl.BY_ID["BankInterestRate"]
    assert sl.track_ends(bank) == (1, 11) and sl.slider_value(bank, 7.4) == 7 and sl.slider_position(bank, 3) == 3


# ===================================================================== settings.ini and the command line
def test_settings_ini_gets_a_sliders_section_and_keeps_everything_else():
    old = b"[Cheats]\r\nInterestRate=5\r\n[Sliders]\r\nPrices=3\r\nMine=1\r\n[Patches]\r\nX=1\r\n"
    out = vp.render_patcher_settings_ini(old, {"X": 0}, sl.ini_values({"prices_multiplier": 2, "salary_multiplier": 0.5}))
    text = out.decode("latin-1")
    assert "[Cheats]\r\nInterestRate=5" in text and "X=0" in text and "Mine=1" in text
    section = vp.read_ini_section(out, "Sliders")
    assert section["Prices"] == "2" and section["Salary"] == "0.5" and section["BankInterestRate"] == "10"
    assert {k for k in section if k != "Mine"} == {s.ini_key for s in sl.SLIDERS}
    fresh = vp.render_patcher_settings_ini(None, {"X": 1}, sl.ini_values({})).decode("latin-1")
    assert fresh.index("[Patches]") < fresh.index("[Sliders]") and vp.SLIDERS_COMMENT in fresh
    assert all(f"{s.ini_key}={'10' if s.percent else '1'}" in fresh for s in sl.SLIDERS)


def test_a_run_keeps_the_folders_numbers_unless_given_and_refuses_out_of_range():
    old = b"[Sliders]\r\nPrices=3\r\nSalary=junk\r\nBankInterestRate=40\r\n"
    chosen = vp.slider_choices(argparse.Namespace(sickness_multiplier=0.5), old)
    assert chosen["prices_multiplier"] == 3 and chosen["sickness_multiplier"] == 0.5
    assert chosen["salary_multiplier"] == 1 and chosen["interest_rate_percent"] == 11     # junk: 1x; 40%: 11%
    with pytest.raises(vp.PatchError, match="0.1-10x Prices: the number must be from 0.1 to 10"):
        vp.slider_choices(argparse.Namespace(prices_multiplier=11), None)
    with pytest.raises(vp.PatchError, match="whole percents"):
        vp.slider_choices(argparse.Namespace(interest_rate_percent=1.5), None)


def test_the_command_line_takes_each_slider():
    parser = vp.build_parser()
    args = parser.parse_args(["apply", "--output-dir", "x", "--prices-multiplier", "2", "--salary-multiplier", "0.5",
                              "--interest-rate-percent", "1", "--age-speed-multiplier", "10"])
    assert (args.prices_multiplier, args.salary_multiplier, args.interest_rate_percent, args.age_speed_multiplier) == \
        (2, 0.5, 1, 10)
    assert args.sickness_multiplier is None
    for bad in (["--prices-multiplier", "0.05"], ["--prices-multiplier", "11"], ["--interest-rate-percent", "12"],
                ["--interest-rate-percent", "2.5"], ["--food-gain-multiplier", "lots"]):
        with pytest.raises(SystemExit):
            parser.parse_args(["apply", "--output-dir", "x", *bad])


def test_apply_writes_the_numbers_and_logs_the_ticked_ones(workdir, vanilla_unchanged, tmp_path):
    out = tmp_path / "modded"
    ns = argparse.Namespace(game_dir=str(vanilla_unchanged), output_dir=str(out), output_parent_dir=None,
                            manifest=str(workdir / "patcher" / "manifest.json"), backup_dir=None, log=None,
                            dry_run=False, enable=["PricesMultiplier", "SalaryMultiplier"], disable=None,
                            enable_all=False, disable_all=True, exe_name=None, dll=None, exe=None,
                            progress_callback=lambda message: None, prices_multiplier=2, salary_multiplier=0.5)
    assert vp.apply_manifest(ns) == 0
    assert ns.last_apply_summary["difficulty_sliders"] == {"PricesMultiplier": 2, "SalaryMultiplier": 0.5}
    ini = (out / vp.SETTINGS_REL).read_bytes()
    assert vp.read_ini_section(ini, "Patches")["PricesMultiplier"] == "1"
    section = vp.read_ini_section(ini, "Sliders")
    assert (section["Prices"], section["Salary"], section["Sickness"]) == ("2", "0.5", "1")
    # A reconfigure that names no slider keeps the folder's numbers.
    again = argparse.Namespace(**{**vars(ns), "game_dir": None, "prices_multiplier": None, "salary_multiplier": None,
                                  "enable": ["PricesMultiplier"]})
    assert vp.apply_manifest(again) == 0
    section = vp.read_ini_section((out / vp.SETTINGS_REL).read_bytes(), "Sliders")
    assert (section["Prices"], section["Salary"]) == ("2", "0.5")
    assert again.last_apply_summary["difficulty_sliders"] == {"PricesMultiplier": 2}


def test_the_transparency_log_names_the_section_and_the_owners_numbers():
    text = vp.transparency_log_text(json.loads(MANIFEST.read_text(encoding="utf-8")))
    assert "Section [Sliders]" in text and "Prices=, Sickness=" in text
    assert "0.1-10x Prices 2x; 0.1-10x Sickness Speed 2x; 0.1-10x Food Eaten 2x" in text
    assert "0.1-10x Salary Payouts 0.5x; 1-11% Bank Interest Rate 1%" in text


# ===================================================================== the guides
def test_every_slider_has_a_guide_and_owners_defaults_has_the_owners_words():
    for s in sl.SLIDERS:
        lines = how.guide_lines()[how.patch_key(s.setting_id)]
        assert len(lines) >= 3 and any("Owner's Defaults" in line for line in lines)
    guide = how.guide("owners_defaults")
    assert guide.warning == ("This setting modifies the game to be generally harder, more expanded and different from "
                             "the vanilla games. AKA: the preferred way the patcher creator likes to play. Not "
                             "recommended for new players!")
    assert guide.lines[0] == ("Get ready to backup saves and double-collect collectibles a lot. I hope you have a "
                              "good understanding of the game's mechanics. You will need them to survive. -Lorsieab2, "
                              "the Creator of the Patcher")
    assert how.guide("select_all").warning == ""


# ===================================================================== the window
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
def app(tk_root, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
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


def test_each_slider_row_has_a_settings_button_beside_its_question_mark(app):
    rows = {}
    for box in walk(app.settings_inner):
        if box.winfo_class() == "TCheckbutton":
            rows[box.cget("text")] = [w.cget("text") for w in box.master.winfo_children() if w.winfo_class() == "TButton"]
    for s in sl.SLIDERS:
        assert rows[s.name] == ["?", "Settings..."]
    assert rows["Flea Market"] == ["?"]


def test_the_presets(app):
    app.select_default_settings()
    assert not any(app.setting_vars[s.setting_id].get() for s in sl.SLIDERS)
    app.select_owners_defaults()
    assert all(app.setting_vars[s.setting_id].get() for s in sl.SLIDERS)
    assert app.slider_values() == {s.key: OWNERS[s.setting_id] for s in sl.SLIDERS}
    assert gui.load_slider_settings() == app.slider_values()                          # saved
    app.clear_all_settings()
    assert app.slider_values()["prices_multiplier"] == 2                              # Deselect All: numbers stay
    args = gui.build_apply_namespace(game_dir="C:/VF", manifest=str(MANIFEST), settings=app.settings,
                                     selected_settings={"PricesMultiplier"}, slider_values=app.slider_values())
    assert args.prices_multiplier == 2 and args.salary_multiplier == 0.5 and args.interest_rate_percent == 1


def test_the_difficulty_presets_data():
    """Easy / Normal / Hard (the owner, 2026-12-03; the numbers approved, the same as the Virtual Families 2
    patcher's): every preset gives all eleven sliders a number in range; Normal is the normal game."""
    assert sl.PRESET_NAMES == ("Easy", "Normal", "Hard")
    for name in sl.PRESET_NAMES:
        numbers = sl.preset_numbers(name)
        assert set(numbers) == set(sl.BY_ID)
        for setting_id, value in numbers.items():
            assert value in sl.BY_ID[setting_id].range, (name, setting_id)
    assert sl.preset_numbers("Normal") == {s.setting_id: s.default for s in sl.SLIDERS}
    assert sl.preset_ticks("Normal") == set()
    assert sl.preset_ticks("Easy") == sl.preset_ticks("Hard") == set(sl.BY_ID) - {
        "AgeSpeedMultiplier", "EventFrequencyMultiplier", "CollectibleFrequencyMultiplier"}
    for name in sl.PRESET_NAMES:          # the owner, 2026-12-03: both new sliders at 1x, unticked, in every level
        numbers = sl.preset_numbers(name)
        assert numbers["EventFrequencyMultiplier"] == numbers["CollectibleFrequencyMultiplier"] == 1, name
    assert sl.preset_numbers("Easy")["PricesMultiplier"] == 0.5 and sl.preset_numbers("Hard")["PricesMultiplier"] == 2
    assert sl.preset_numbers("Easy")["BankInterestRate"] == 11 and sl.preset_numbers("Hard")["BankInterestRate"] == 5


def test_the_difficulty_preset_buttons(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    texts = [str(w.cget("text")) for w in _walk(app.settings_inner) if w.winfo_class() in ("TButton", "TLabel")]
    assert "Difficulty:" in texts and {"Easy", "Normal", "Hard"} <= set(texts)
    assert "difficulty_presets" in app.help_keys
    app.setting_vars["CheatUpgrades"].set(True)
    app.select_difficulty_preset("Hard")
    assert {s.setting_id for s in sl.SLIDERS if app.setting_vars[s.setting_id].get()} == sl.preset_ticks("Hard")
    assert app.slider_values() == {s.key: sl.preset_numbers("Hard")[s.setting_id] for s in sl.SLIDERS}
    assert gui.load_slider_settings() == app.slider_values()                          # saved at once
    assert app.setting_vars["CheatUpgrades"].get()                                    # other rows untouched
    assert not app.setting_vars[sl.NEVER_FAILS_ID].get()
    app.select_difficulty_preset("Easy")
    assert app.slider_values()["salary_multiplier"] == 2 and app.slider_values()["interest_rate_percent"] == 11
    app.select_difficulty_preset("Normal")
    assert not any(app.setting_vars[s.setting_id].get() for s in sl.SLIDERS)
    assert app.slider_values() == {s.key: s.default for s in sl.SLIDERS}
    app.select_owners_defaults()                                                      # separate, unchanged
    assert app.slider_values() == {s.key: OWNERS[s.setting_id] for s in sl.SLIDERS}


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def test_the_settings_window_box_and_track(app):
    # A row's window is grayed while its patch is not ticked (tests/test_difficulty_sliders_page.py): ticked here.
    app.setting_vars["SalaryMultiplier"].set(True)
    app.setting_vars["BankInterestRate"].set(True)
    window = app.open_slider_settings("SalaryMultiplier")
    app.root.update_idletasks()
    assert window.title() == "0.1-10x Salary Payouts - Settings"
    assert app.open_slider_settings("SalaryMultiplier") is window
    texts = [w.cget("text") for w in walk(window) if w.winfo_class() == "TLabel"]
    assert gui.SLIDER_SETTINGS_INTRO in texts and "-10" in texts and "10" in texts
    box = next(w for w in walk(window) if w.winfo_class() == "TEntry")
    scale = next(w for w in walk(window) if w.winfo_class() == "Scale")
    assert box.text_variable.get() == "1" and scale.position.get() == sl.SLIDER_STEPS // 2
    for typed, number, shown in (("-2", 0.5, "-2"), ("0.25", 0.2, "-5"), ("99", 10, "10"), ("hello", 10, "10")):
        box.text_variable.set(typed)
        box.commit()
        assert app.slider_number("salary_multiplier") == number and box.text_variable.get() == shown
    assert scale.position.get() == sl.SLIDER_STEPS
    scale.set(0)
    app.root.update()
    assert app.slider_number("salary_multiplier") == 0.1 and box.text_variable.get() == "-10"
    assert gui.load_slider_settings()["salary_multiplier"] == 0.1
    window.destroy()
    bank = app.open_slider_settings("BankInterestRate")
    app.root.update_idletasks()
    box = next(w for w in walk(bank) if w.winfo_class() == "TEntry")
    assert box.text_variable.get() == "10%"
    box.text_variable.set("1")
    box.commit()
    assert app.slider_number("interest_rate_percent") == 1 and box.text_variable.get() == "1%"
    assert gui.INTEREST_SETTINGS_INTRO in [w.cget("text") for w in walk(bank) if w.winfo_class() == "TLabel"]
    bank.destroy()


def test_a_saved_number_out_of_range_is_kept_in_range(tmp_path):
    path = tmp_path / "local.json"
    path.write_text(json.dumps({"difficulty_sliders": {"prices_multiplier": 50, "salary_multiplier": "x",
                                                       "interest_rate_percent": 0}}))
    saved = gui.load_slider_settings(path)
    assert saved["prices_multiplier"] == 10 and saved["salary_multiplier"] == 1 and saved["interest_rate_percent"] == 1


# ===================================================================== Event and Collectible Frequency, split in two
def test_event_and_collectible_frequency_are_two_sliders_named_as_the_owner_asked():
    """The owner, 2026-12-03: "0.1-10x Event Frequency" (Random Events, e-mail and pop-up) and "0.1-10x Collectible
    Frequency" (collectibles), each its own row, Settings... window and settings.ini number."""
    event, collectible = sl.BY_ID["EventFrequencyMultiplier"], sl.BY_ID["CollectibleFrequencyMultiplier"]
    assert (event.name, collectible.name) == ("0.1-10x Event Frequency", "0.1-10x Collectible Frequency")
    assert "Random Events" in event.meaning and "collectible" not in event.meaning
    assert "collectibles" in collectible.meaning and "Random Events" not in collectible.meaning
    assert [s.setting_id for s in sl.SLIDERS][-2:] == ["EventFrequencyMultiplier", "CollectibleFrequencyMultiplier"]
    assert len(sl.SLIDERS) == 11 and not any("Event and Collectible" in s.name for s in sl.SLIDERS)
    assert ROWS["EventFrequencyMultiplier"]["label"] == event.name
    assert ROWS["CollectibleFrequencyMultiplier"]["label"] == collectible.name
    assert ROWS["CollectibleFrequencyMultiplier"]["category"] == "sliders"


def test_owners_defaults_ticks_event_frequency_at_four_and_collectible_frequency_at_one(app):
    """As the Virtual Villagers patcher's Owner's Defaults: More Frequent Island Events ticked at 4x, Collectible and
    Mushroom Frequency at 1x."""
    assert (sl.EVENT_FREQUENCY.owners_default, sl.COLLECTIBLE_FREQUENCY.owners_default) == (4, 1)
    app.select_default_settings()
    app.select_owners_defaults()
    assert app.setting_vars["EventFrequencyMultiplier"].get() and app.setting_vars["CollectibleFrequencyMultiplier"].get()
    assert app.slider_number("event_frequency_multiplier") == 4
    assert app.slider_number("collectible_frequency_multiplier") == 1
    assert ROWS["EventFrequencyMultiplier"]["description"].endswith("Owner's Defaults: 4x.")
    assert ROWS["CollectibleFrequencyMultiplier"]["description"].endswith("Owner's Defaults: 1x.")


@pytest.mark.parametrize("name", sl.PRESET_NAMES)
def test_every_difficulty_level_leaves_both_frequencies_at_one_and_unticked(app, name):
    app.select_owners_defaults()                       # both ticked, Event Frequency at 4x
    app.select_difficulty_preset(name)
    for setting_id in ("EventFrequencyMultiplier", "CollectibleFrequencyMultiplier"):
        assert not app.setting_vars[setting_id].get(), (name, setting_id)
        assert app.slider_number(sl.BY_ID[setting_id].key) == 1, (name, setting_id)


def test_a_saved_settings_file_from_before_the_split_keeps_its_number_for_both(tmp_path):
    """A local settings file written before the split has only event_frequency_multiplier: both new sliders take it,
    so nothing changes for that player. A file that has both keeps each its own."""
    path = tmp_path / "local.json"
    path.write_text(json.dumps({"difficulty_sliders": {"prices_multiplier": 2, "event_frequency_multiplier": 3.5}}))
    saved = gui.load_slider_settings(path)
    assert saved["event_frequency_multiplier"] == 3.5 and saved["collectible_frequency_multiplier"] == 3.5
    gui.save_slider_settings(saved, path)                                       # saved again: both keys now
    assert json.loads(path.read_text())["difficulty_sliders"]["collectible_frequency_multiplier"] == 3.5
    path.write_text(json.dumps({"difficulty_sliders": {"event_frequency_multiplier": 3.5,
                                                       "collectible_frequency_multiplier": 0.5}}))
    saved = gui.load_slider_settings(path)
    assert saved["event_frequency_multiplier"] == 3.5 and saved["collectible_frequency_multiplier"] == 0.5
    path.write_text(json.dumps({"difficulty_sliders": {"prices_multiplier": 2}}))
    assert gui.load_slider_settings(path)["collectible_frequency_multiplier"] == 1
    path.write_text(json.dumps({"difficulty_sliders": {"event_frequency_multiplier": 50}}))  # kept in range
    assert gui.load_slider_settings(path)["collectible_frequency_multiplier"] == 10


def test_a_settings_ini_from_before_the_split_keeps_its_number_for_both():
    """A modded folder's settings.ini [Sliders] with only EventFrequency= (any case): a run that names no slider
    writes that number for CollectibleFrequency= too."""
    old = b"[Patches]\r\nEventFrequencyMultiplier=1\r\n[Sliders]\r\nPrices=2\r\neventfrequency=2.5\r\n"
    assert sl.read_ini_values(vp.read_ini_section(old, "Sliders"))["collectible_frequency_multiplier"] == 2.5
    chosen = vp.slider_choices(argparse.Namespace(), old)
    assert chosen["event_frequency_multiplier"] == chosen["collectible_frequency_multiplier"] == 2.5
    assert sl.ini_values(chosen)["CollectibleFrequency"] == "2.5"
    both = b"[Sliders]\r\nEventFrequency=2.5\r\nCollectibleFrequency=0.3\r\n"
    assert vp.slider_choices(argparse.Namespace(), both)["collectible_frequency_multiplier"] == 0.3
    given = vp.slider_choices(argparse.Namespace(collectible_frequency_multiplier=0.2), old)
    assert given["collectible_frequency_multiplier"] == 0.2 and given["event_frequency_multiplier"] == 2.5


def test_the_command_line_takes_each_frequency_on_its_own():
    args = vp.build_parser().parse_args(["apply", "--output-dir", "x", "--event-frequency-multiplier", "4",
                                         "--collectible-frequency-multiplier", "0.5"])
    assert (args.event_frequency_multiplier, args.collectible_frequency_multiplier) == (4, 0.5)


def test_the_dll_reads_a_settings_ini_from_before_the_split_as_before():
    """vf1fun.dll with an old settings.ini (no CollectibleFrequencyMultiplier line in [Patches]): collectibles keep
    the old single slider's row and number, as they did; with the line, Collectible Frequency's own."""
    body = INC[INC.index("static unsigned CollectibleTenths() {"):INC.index("// The numbers, from settings.ini")]
    assert 'GetPrivateProfileStringW(L"Patches", L"CollectibleFrequencyMultiplier", L"?", s, 8, SettingsPath);' in body
    assert "if (s[0] == L'?' && s[1] == 0) return SliderTenths(L\"EventFrequencyMultiplier\", L\"EventFrequency\");" \
        in body
    assert 'return SliderTenths(L"CollectibleFrequencyMultiplier", L"CollectibleFrequency");' in body
    assert "gSliderCollectibles = CollectibleTenths();" in INC
    roll = INC[INC.index("static int __cdecl SliderCollectibleRoll"):]
    assert roll.splitlines()[0].endswith("{ return SliderRollLow(GetRandom(n), gSliderCollectibles); }")
    install = INC[INC.index("static void InstallSliderSites() {"):]
    events = install[install.index("if (gSliderEvents != kSliderOne"):install.index("if (gSliderCollectibles")]
    assert "WriteEventWaits(gSliderEvents)" in events and "SliderCollectibleRoll" not in events
    assert "gSliderEvents" not in install[install.index("if (gSliderCollectibles"):]


# ===================================================================== the DLL source
SITES = ("0x490796", "0x48BE28", "0x48BE85", "0x48E7C7", "0x446E70", "0x419C8A", "0x48BDD4", "0x48F657", "0x48F060",
         "0x489E91", "0x48F600", "0x414DF9", "0x424362", "0x44530F", "0x445341", "0x445062")


def code_only(text: str) -> str:
    """C or C++ source without its comments."""
    return re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))


def test_no_other_patcher_dll_writes_the_sliders_sites():
    for path in NATIVE.rglob("*"):
        if path.is_file() and path.suffix in (".c", ".cpp", ".h", ".inc") and path.name != "sliders.inc":
            text = code_only(path.read_text(encoding="utf-8", errors="replace")).upper()
            for site in SITES:
                assert site.upper() not in text, (path, site)


def test_the_game_rand_is_called_only_where_the_game_called_it():
    # GetRandom appears only inside the three reshaped rolls, once each; the fractions use SliderNext.
    code = code_only(INC)
    assert re.findall(r"GetRandom\([^)]*\)", code) == ["GetRandom(n)"] * 3
    assert not re.search(r"\brand\s*\(|srand", code)
    assert code.count("SliderNext()") == 3          # its definition, SliderScale and SliderRollLow


def test_every_site_is_checked_before_anything_is_written():
    body = INC[INC.index("static bool SliderRetarget("):INC.index("// The Random Event timer")]
    check, write = body.split("for (int i = 0; i < n; ++i) {")
    assert "if (!SliderCallHolds(calls[i], replacement)) return false;" in check and "WriteCode" not in check
    assert "if (gSliderEvents != kSliderOne && EventWaitsHold())\n        WriteEventWaits(gSliderEvents);" in INC
    assert "SliderRetarget(c, 1, (void *)&SliderCollectibleRoll);" in INC
    assert "InstallJump(0x48F600, progress, 6, (void *)&SliderProgressDetour)" in INC


def test_one_x_installs_nothing_and_the_numbers_are_read_only_for_ticked_rows():
    install = INC[INC.index("static void InstallSliderSites() {"):]
    assert install.count("!= kSliderOne") == 9
    assert 'if (!SettingOn(row, false)) return kSliderOne;' in INC
    assert 'if (SettingOn(L"BankInterestRate", false))' in INC
    for s in sl.SLIDERS:
        if not s.percent:
            assert f'SliderTenths(L"{s.setting_id}", L"{s.ini_key}")' in INC, s
    assert "InstallDifficultySliders();      // sliders.inc" in CPP
    assert CPP.index("InstallDifficultySliders();") < CPP.index("    ApplyEffectiveInterest();\n")


def test_the_cheat_food_buttons_and_every_upgrades_menu_price_go_through_the_sliders():
    # The owner: "preexisting in-game cheats should stack with the patch sliders of course!" -- the + 100 and
    # + 10,000 food buttons give x Food Gained (as the Virtual Families 2 patcher's); No Food, Max and Set food to stay
    # what they say (they set an amount; they are not a food source).
    assert "AddFoodSaturating(SliderFoodGain(id == ID_FOOD100 ? 100 : 10000));" in CPP
    assert "FoodAdjust(Food, (id == ID_FOODMAX ? kMaxFood : 0) - *Food);" in CPP
    assert "AddFoodSaturating((int)(target - *Food));" in CPP
    # Every price the player pays in the Upgrades menu, after the menu's own rules (Free and Guaranteed Cheats, the
    # career level): x the Prices slider, rounded, never below $1; a free item stays free (SliderPrice(0) is 0).
    assert "static int RollTheDiceCost() { return gFreeCheats ? 0 : SliderPrice(RollTheDicePrice); }" in CPP
    assert "int price = SliderPrice(Item(id)->price);" in CPP                     # the Flea Market's Buy
    assert 'GameTextW(name, 120) : L"?", SliderPrice(r->price));' in CPP           # and its list
    events = (NATIVE / "vf1fun" / "events.inc").read_text(encoding="utf-8")
    family = (NATIVE / "vf1fun" / "family.inc").read_text(encoding="utf-8")
    services = (NATIVE / "vf1fun" / "services.inc").read_text(encoding="utf-8")
    assert "static int PickAnEventCost() { return gFreeCheats ? 0 : SliderPrice(PickAnEventPrice); }" in events
    assert "static int RevivePrice() { return gFreeCheats ? 0 : SliderPrice(kRevivePrice); }" in family
    assert "static int PurchasePrice(const Purchase &p) { return SliderPrice(p.price); }" in PAGES
    assert "return gFreeCheats ? 0 : SliderPrice(price);" in services
    # Nothing in the menu charges a price that skipped those: every charge is one of these functions' numbers.
    charges = []
    for path in [SOURCE] + sorted((NATIVE / "vf1fun").glob("*.inc")):
        for line in code_only(path.read_text(encoding="utf-8")).splitlines():
            if "MoneyAdjust(Money, (float)-" in line:
                charges.append(line.strip())
    assert sorted(charges) == sorted([
        "MoneyAdjust(Money, (float)-cost, false);",               # Pick an Event (cost = PickAnEventCost())
        "if (price) MoneyAdjust(Money, (float)-price, false);",  # Bring Back to Life (RevivePrice())
        "MoneyAdjust(Money, (float)-PurchasePrice(p), false);",  # Special Upgrades
        "if (price) MoneyAdjust(Money, (float)-price, false);",  # Services (ServicePrice())
        "MoneyAdjust(Money, (float)-price, false);",              # the Flea Market's Buy
        "MoneyAdjust(Money, (float)-price, false);",              # an e-mail custom event, bought
        "MoneyAdjust(Money, (float)-cost, false);",               # Roll the Dice (cost = RollTheDiceCost())
        "MoneyAdjust(Money, (float)-cost, false);",               # Custom Events (cost = CustomEventCost())
        "MoneyAdjust(Money, (float)-cost, false);",               # More Events picked (cost = PickAnEventCost())
        "static void DuChargeGame(int price) { if (price) MoneyAdjust(Money, (float)-price, false); }",  # DuPrice()
        "if (cost) MoneyAdjust(Money, (float)-cost, false);",    # Choose Time Skip Amount (TimeSkipPrice())
    ]), charges
    assert "static int TimeSkipPrice() { return TimeControlsWarpPrice(); }" in \
        (NATIVE / "vf1fun" / "time_skip.inc").read_text(encoding="utf-8")       # the Time Warp's ServicePrice()
    assert "static int DuPrice(int row) { return gFreeCheats ? 0 : SliderPrice(kDuRows[row].cost); }" in \
        (NATIVE / "vf1fun" / "details_upgrades.inc").read_text(encoding="utf-8")


def test_the_sliders_stack_on_the_cheats_and_items():
    assert "return SliderPrice(SaturatedPrice(price));" in FEATURES
    assert "return SliderPrice(SaturatedPrice(*(int *)(0x4EF620" in FEATURES
    assert "AddFoodSaturating(SliderFoodGain(kFoodClubDelivery));" in FEATURES
    assert "*Food += SliderFoodGain(60);" in FEATURES
    assert "gCheatInterestPercent >= 0 ? gCheatInterestPercent" in FEATURES
    assert "gVillage.bankRate ? gVillage.bankRate : SliderInterestBase()" in FEATURES
    assert "static int BankRate() { return gVillage.bankRate ? gVillage.bankRate : SliderInterestBase(); }" in PAGES


# ---------------------------------------------------------------- the DLL's arithmetic, modelled
def xorshift(x):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    return x


class Model:
    """sliders.inc's SliderScale and SliderRollLow, in Python."""

    def __init__(self, seed=0x9E3779B9):
        self.seed = seed

    def next(self):
        self.seed = xorshift(self.seed)
        return self.seed

    def scale(self, x, t):
        product = x * t
        whole = product // 10
        if self.next() % 10 < product % 10:
            whole += 1
        return min(whole, 0x7FFFFFFF)

    def roll_low(self, r, t):
        return (r * 10 + self.next() % 10) // t


def test_the_roll_is_exactly_n_times_the_chance():
    """Over every roll r of GetRandom(M) and every u of 0..9, the reshaped roll is below T exactly T x t times in 10M:
    t/10 times the game's chance (always, once that reaches it)."""
    for m, threshold in ((1000, 10), (1000, 25), (160, 90), (6600, 3), (3300, 3)):
        for t in (1, 5, 10, 20, 37, 100):
            hits = sum(1 for r in range(m) for u in range(10) if (r * 10 + u) // t < threshold)
            assert hits == min(threshold * t, 10 * m), (m, threshold, t)


def test_the_scale_is_n_times_on_average():
    for x in (1, 3, 60, 150, 250, 500):
        for t in (1, 3, 5, 10, 15, 20, 100):
            outs = [x * t // 10 + (1 if u < (x * t) % 10 else 0) for u in range(10)]
            assert sum(outs) == x * t                                   # exactly x * t / 10 over the ten u
            assert min(outs) >= 0


def test_prices_round_to_the_dollar_and_never_below_one():
    def price(p, t):
        return p if p <= 0 or t == 10 else max(1, (p * t + 5) // 10)
    assert [price(p, 20) for p in (1, 5, 160, 5000)] == [2, 10, 320, 10000]
    assert [price(p, 1) for p in (1, 4, 5, 160)] == [1, 1, 1, 16]
    assert [price(p, 5) for p in (1, 3, 45)] == [1, 2, 23]
    body = INC[INC.index("static int SliderPrice(int price) {"):INC.index("// The family's rate")]
    assert "(unsigned long long)price * gSliderPrices + 5u) / 10u" in body and "if (r < 1) r = 1;" in body


def test_event_waits_are_divided_and_never_below_one_second():
    def wait(stock, t):
        return max(1, (stock * 10 + t // 2) // t)
    assert [wait(3600, t) for t in (1, 5, 10, 20, 30, 100)] == [36000, 7200, 3600, 1800, 1200, 360]
    assert [wait(900, t) for t in (1, 10, 20, 100)] == [9000, 900, 450, 90]
    assert "(stock * 10u + tenths / 2u) / tenths" in INC and "return wait < 1u ? 1u : wait;" in INC


# ===================================================================== emulated: the vanilla game and the harness DLL
HARNESS = r'''
#include "@SOURCE@"
static unsigned *const kSl[] = { &gSliderPrices, &gSliderSickness, &gSliderFoodEaten, &gSliderCareerProgress,
                                 &gSliderSalary, &gSliderFoodGain, &gSliderAgeSpeed, &gSliderPractice, &gSliderEvents,
                                 &gSliderCollectibles };
extern "C" __declspec(dllexport) void __cdecl T_Set(int which, unsigned tenths) { *kSl[which] = tenths; }
extern "C" __declspec(dllexport) void __cdecl T_SetInterest(int rate) { gSliderInterest = rate; }
extern "C" __declspec(dllexport) void __cdecl T_Seed(unsigned seed) { gSliderSeed = seed; }
extern "C" __declspec(dllexport) unsigned __cdecl T_SeedNow() { return gSliderSeed; }
extern "C" __declspec(dllexport) void __cdecl T_Install() { InstallSliderSites(); }
extern "C" __declspec(dllexport) unsigned __cdecl T_Scale(unsigned x, unsigned t) { return SliderScale(x, t); }
extern "C" __declspec(dllexport) int __cdecl T_RollLow(int r, unsigned t) { return SliderRollLow(r, t); }
extern "C" __declspec(dllexport) unsigned __cdecl T_Tenths(const wchar_t *text) { return SliderParseTenths(text, 10); }
extern "C" __declspec(dllexport) int __cdecl T_ItemPrice(int item) { return ItemPrice(0, 0, item); }
extern "C" __declspec(dllexport) int __cdecl T_TechPrice(int tech, int level) { return TechPrice(0, 0, tech, level); }
extern "C" __declspec(dllexport) void __cdecl T_Village(int mult, int health, int club, int rate) {
    gVillage.priceMultiplier = mult; gVillage.healthPlan = health; gVillage.foodClub = club; gVillage.bankRate = rate; }
extern "C" __declspec(dllexport) void __cdecl T_Cheat(int percent) { gCheatInterestPercent = (float)percent; }
extern "C" __declspec(dllexport) int __cdecl T_Percent() { ApplyEffectiveInterest(); return (int)(gInterestPercent * 10.f + 0.5f); }
extern "C" __declspec(dllexport) int __cdecl T_Buy() { BuyBrokerage(); return BankRate() * 100 + (PurchaseOwned(kPurchases[0]) ? 1 : 0); }
extern "C" __declspec(dllexport) void __cdecl T_Deliver() { FoodClubDeliver(); }
extern "C" __declspec(dllexport) void __cdecl T_TopUp() { FoodClubTopUp(); }
extern "C" __declspec(dllexport) unsigned __cdecl T_Detour() { return (unsigned)&SliderProgressDetour; }
extern "C" __declspec(dllexport) void __cdecl T_Free(int on) { gFreeCheats = on != 0; }
extern "C" __declspec(dllexport) void __cdecl T_NeverFails(int on) { gPracticeNeverFails = on != 0; }
// Every price the Upgrades menu charges: 0 Roll the Dice, 1 Pick an Event, 2 Bring Back to Life, 3..8 the six Special
// Upgrades, 9.. the Services (family-wide: who -1).
extern "C" __declspec(dllexport) int __cdecl T_UpgradePrice(int which) {
    if (which == 0) return RollTheDiceCost();
    if (which == 1) return PickAnEventCost();
    if (which == 2) return RevivePrice();
    if (which < 9) return PurchasePrice(kPurchases[which - 3]);
    return ServicePrice(which - 9, -1);
}
// The Cheat Upgrades page's food buttons: 0 + 100, 1 + 10,000, 2 Max.
extern "C" __declspec(dllexport) void __cdecl T_CheatButton(int which) {
    static const int ids[] = { ID_FOOD100, ID_FOOD10K, ID_FOODMAX };
    CheatsProc((HWND)0x77, WM_COMMAND, ids[which], 0);
}
'''
FOOD, MONEY = 0x50C550, 0x50C60C
STOCK = {  # every changed site, as the vanilla game has it
    0x490796: "e8b52ef7ff", 0x48BE28: "e88363f9ff", 0x48BE85: "e82663f9ff", 0x48E7C7: "e8e439f9ff",
    0x446E70: "e83bb3fdff", 0x419C8A: "e921850000", 0x48BDD4: "e86769f9ff", 0x48F657: "e8e430f9ff",
    0x48F060: "e8eb45f7ff", 0x489E91: "e85af9ffff", 0x48F600: "0fafc3014608", 0x414DF9: "e852e8feff",
    0x424361: "0584030000", 0x44530E: "05100e0000", 0x445340: "05100e0000", 0x44505C: "81804cb10100100e0000",
}
ORDER = ["prices", "sickness", "food_eaten", "career", "salary", "food_gain", "age", "practice", "events",
         "collectibles"]


def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


def test_the_vanilla_game_holds_every_site():
    pefile = pytest.importorskip("pefile")
    img = pefile.PE(str(_vanilla_exe())).get_memory_mapped_image()
    for va, code in STOCK.items():
        assert img[va - 0x400000:va - 0x400000 + len(code) // 2].hex() == code, hex(va)


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    _vanilla_exe()
    tmp_path = tmp_path_factory.mktemp("sliders")
    src = tmp_path / "sliders_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "sliders_harness.dll"
    script = tmp_path / "build_harness.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W3 /LD "{src}" /Fo"{tmp_path}\\\\" /Fe"{dll}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) \
        / "Microsoft Visual Studio" / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    return dll


@pytest.fixture
def emu(harness_dll):
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(_vanilla_exe(), harness_dll)

    def virtual_protect(emu):
        emu.w32(emu.arg(3), 0x20)
        return 1, 16
    e.imports.update({"VirtualProtect": virtual_protect, "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
                      "FlushInstructionCache": lambda emu: (1, 12)})
    e.rolls = []            # every GetRandom(n) the game makes, and the r it gets
    e.next_roll = 0

    def roll(emu):
        n = emu.arg(0)
        emu.rolls.append(n)
        return emu.next_roll % n if n else 0, 0
    e.seam(0x403650, roll)
    e.gs = e.alloc(0x1B400)
    e.seam(0x423660, lambda emu: (emu.gs, 0))           # theGameState::Get
    e.seam(0x44C560, lambda emu: (0, 4))                # CMoney::Adjust's achievement check
    e.export = lambda name, *args: e.call(e.dll_export(name), args)
    return e


def set_sliders(e, **values):
    for name, tenths in values.items():
        e.export("T_Set", ORDER.index(name), tenths)


def run_between(e, start, end, **regs):
    """Run the game's own code from `start` until it reaches `end` (a stretch of one function)."""
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI, UC_X86_REG_ESI, \
        UC_X86_REG_ESP, UC_X86_REG_EBP
    names = {"eax": UC_X86_REG_EAX, "ebx": UC_X86_REG_EBX, "ecx": UC_X86_REG_ECX, "edi": UC_X86_REG_EDI,
             "esi": UC_X86_REG_ESI, "ebp": UC_X86_REG_EBP}
    e.setreg(UC_X86_REG_ESP, e.sp_top - 0x100)
    for name, v in regs.items():
        e.setreg(names[name], v)
    e.uc.emu_start(start, end)
    return e.reg(UC_X86_REG_EAX)


def float_at(e, addr):
    return struct.unpack("<f", e.read(addr, 4))[0]


def test_at_one_x_nothing_is_written(emu):
    emu.export("T_Install")
    for va, code in STOCK.items():
        assert emu.read(va, len(code) // 2).hex() == code, hex(va)


def test_every_slider_points_its_sites_at_the_dll(emu):
    set_sliders(emu, sickness=20, food_eaten=20, career=20, salary=5, food_gain=20, age=20, practice=20, events=20,
                collectibles=20)
    emu.export("T_Install")
    for va, code in STOCK.items():
        if va in (0x424361, 0x44530E, 0x445340, 0x44505C, 0x48F600):
            continue
        now = emu.read(va, 5)
        assert now[0] == int(code[:2], 16), hex(va)
        assert (va + 5 + struct.unpack("<i", now[1:])[0]) & 0xFFFFFFFF >= kids_emu_dll_base(), hex(va)
    assert emu.read(0x48F600, 1) == b"\xE9"
    assert 0x48F605 + struct.unpack("<i", emu.read(0x48F601, 4))[0] == emu.export("T_Detour")
    assert [emu.r32(a) for a in (0x424362, 0x44530F, 0x445341, 0x445062)] == [450, 1800, 1800, 1800]


def kids_emu_dll_base():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    return kids_emu.DLL_BASE


def test_a_slider_whose_sites_were_changed_installs_nothing(emu):
    emu.write(0x48BE85, b"\xE8\x00\x00\x00\x00")         # another program owns one of Food Eaten's three sites
    emu.write(0x445062, struct.pack("<I", 1234))          # ... and one of the event waits
    set_sliders(emu, food_eaten=20, events=20, collectibles=20)
    emu.export("T_Install")
    assert emu.read(0x48BE28, 5).hex() == STOCK[0x48BE28] and emu.read(0x48E7C7, 5).hex() == STOCK[0x48E7C7]
    assert emu.r32(0x44530F) == 3600 and emu.r32(0x424362) == 900      # Event Frequency: none of its waits
    assert emu.read(0x414DF9, 5).hex() != STOCK[0x414DF9]              # Collectible Frequency has its own site


def test_a_changed_collectible_site_leaves_the_event_waits_to_their_slider(emu):
    emu.write(0x414DF9, b"\xE8\x00\x00\x00\x00")         # another program owns the collectible roll
    set_sliders(emu, events=20, collectibles=20)
    emu.export("T_Install")
    assert emu.read(0x414DF9, 5) == b"\xE8\x00\x00\x00\x00"
    assert [emu.r32(a) for a in (0x424362, 0x44530F, 0x445341, 0x445062)] == [450, 1800, 1800, 1800]


# The owner, 2026-12-03: "Event and Collectible Frequency" is two sliders. Each timer follows its own slider only.
@pytest.mark.parametrize("events, collectibles", [(20, 10), (10, 20), (40, 10), (5, 30)])
def test_each_timer_is_scaled_by_its_own_slider(emu, events, collectibles):
    set_sliders(emu, events=events, collectibles=collectibles)
    emu.export("T_Install")
    waits = [emu.r32(a) for a in (0x424362, 0x44530F, 0x445341, 0x445062)]
    stock = [900, 3600, 3600, 3600]
    assert waits == [max(1, (s * 10 + events // 2) // events) for s in stock]
    roll_site = emu.read(0x414DF9, 5).hex()
    if collectibles == 10:
        assert roll_site == STOCK[0x414DF9]                                  # 1x: the game's own roll
        return
    assert roll_site != STOCK[0x414DF9]
    emu.export("T_Seed", 3)
    model = Model(3)
    for r in (0, 1, 2, 3, 5, 14, 6599):
        emu.rolls.clear()
        emu.next_roll = r
        got = run_between(emu, 0x414DF4, 0x414E01)
        assert emu.rolls == [6600] and got == model.roll_low(r, collectibles), r


def test_the_dll_numbers_are_the_models(emu):
    emu.export("T_Seed", 12345)
    model = Model(12345)
    for x, t in ((3, 5), (3, 15), (60, 1), (500, 37), (1, 1), (0x7FFFFFFF, 100)):
        assert emu.export("T_Scale", x, t) == model.scale(x, t)
    for r, t in ((0, 20), (5, 20), (9, 5), (89, 20), (159, 1), (2, 100)):
        assert emu.export("T_RollLow", r, t) == model.roll_low(r, t)
    texts = {"2": 20, "0.5": 5, "10": 100, "0.1": 1, "0": 1, "50": 100, "": 10, "x": 10, " 1.5": 15, "1.55": 15}
    for text, tenths in texts.items():
        p = emu.alloc(64)
        emu.write(p, (text + "\0").encode("utf-16-le"))
        assert emu.export("T_Tenths", p) == tenths, text


@pytest.mark.parametrize("tenths", [5, 10, 20])
def test_the_work_roll_calls_getrandom_once_and_passes_n_times_as_often(emu, tenths):
    set_sliders(emu, practice=tenths)
    emu.export("T_Install")
    villager = emu.alloc(0x2C00)
    emu.w32(villager + 0x2B70, 0)                         # a Beginner: rand(160) < 90
    emu.export("T_Seed", 99)
    model = Model(99)
    passed = 0
    for r in range(160):
        emu.rolls.clear()
        emu.next_roll = r
        ok = emu.call(0x48F050, (villager,), ecx=villager + 0x2B6C) & 0xFF
        assert emu.rolls == [160]                          # once, as the game does
        want = r < 90 if tenths == 10 else model.roll_low(r, tenths) < 90
        assert bool(ok) == want, r
        passed += ok
    if tenths == 10:
        assert passed == 90


@pytest.mark.parametrize("tenths", [1, 10, 20])
def test_learning_skills_never_fails_passes_every_work_roll_and_wins_over_the_slider(emu, tenths):
    """Learning Skills Never Fails (the owner, 2026-12-03): every work session succeeds at every level, whatever the
    Skill/Career Practice Success slider says; the game's rand is still called once per roll."""
    set_sliders(emu, practice=tenths)
    emu.export("T_NeverFails", 1)
    emu.export("T_Install")
    villager = emu.alloc(0x2C00)
    for level in (0, 3):
        emu.w32(villager + 0x2B70, level)
        for r in range(160):
            emu.rolls.clear()
            emu.next_roll = r
            ok = emu.call(0x48F050, (villager,), ecx=villager + 0x2B6C) & 0xFF
            assert emu.rolls == [160]
            assert ok, (level, r)


def test_learning_skills_never_fails_is_its_own_row_ticked_only_by_select_all(app):
    """As the Virtual Villagers Fun Patcher's Learning Skills Never Fails: off by default and in Owner's Defaults;
    Select All ticks it (it is not in VV's SELECT_ALL_OFF_FUN_PATCH_IDS; the owner, 2026-12-08: "use the same
    defaults as vv")."""
    row = ROWS[sl.NEVER_FAILS_ID]
    assert row["label"] == "Learning Skills Never Fails" and row["default"] is False
    assert row.get("category") == "optional" and "requires" not in row
    assert 'gPracticeNeverFails = SettingOn(L"LearningSkillsNeverFails", false);' in INC
    assert "if (gSliderPractice != kSliderOne || gPracticeNeverFails) {" in INC
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    app.select_all_settings()
    assert app.setting_vars[sl.NEVER_FAILS_ID].get()
    app.select_owners_defaults()
    assert not app.setting_vars[sl.NEVER_FAILS_ID].get()
    app.select_default_settings()
    assert not app.setting_vars[sl.NEVER_FAILS_ID].get()
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    every = vp.resolve_enabled_settings(settings, argparse.Namespace(enable_all=True, disable_all=False, enable=None,
                                                                     disable=None))
    assert sl.NEVER_FAILS_ID in every and "TimeControls" in every


def test_select_all_ticks_sickness_and_food_eaten_and_leaves_every_number(app):
    """As the Virtual Villagers Fun Patcher's Select All, which ticks its 0.1-10x Sickness and Hungrier Villagers
    (0.1-10x Meals) and no other slider row, and changes no slider number."""
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    app.select_owners_defaults()                                  # every number at the owner's
    app.clear_all_settings()
    app.select_all_settings()
    ticked = {s.setting_id for s in sl.SLIDERS if app.setting_vars[s.setting_id].get()}
    assert ticked == {"SicknessMultiplier", "FoodEatenMultiplier"}
    assert app.slider_values() == {s.key: OWNERS[s.setting_id] for s in sl.SLIDERS}     # unchanged


def test_default_patches_sets_every_slider_number_back_to_the_normal_game(app):
    """As the Virtual Villagers Fun Patcher's Default Patches (every difficulty slider to 1x) and the Virtual Families
    2 patcher's: 1x, the bank at the game's own 10%."""
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    app.select_owners_defaults()
    assert app.slider_values()["prices_multiplier"] == 2
    app.select_default_settings()
    assert app.slider_values() == {s.key: (10 if s.percent else 1) for s in sl.SLIDERS}
    assert gui.load_slider_settings() == app.slider_values()                          # saved
    assert not any(app.setting_vars[s.setting_id].get() for s in sl.SLIDERS)


def test_the_sickness_roll_is_reshaped_in_place(emu):
    set_sliders(emu, sickness=20)
    emu.export("T_Install")
    emu.export("T_Seed", 7)
    model = Model(7)
    for r in (0, 9, 10, 19, 20, 999):
        emu.rolls.clear()
        emu.next_roll = r
        got = run_between(emu, 0x490791, 0x4907A0, esi=10)
        assert emu.rolls == [1000] and got == model.roll_low(r, 20)
    # 2x: a roll of 19 now falls ill (19 x 10 + u < 200), 20 does not
    assert Model(1).roll_low(19, 20) < 10 and Model(1).roll_low(20, 20) >= 10


def test_the_collectible_roll_stacks_on_the_lucky_rock(emu):
    set_sliders(emu, collectibles=20)
    emu.export("T_Install")
    emu.write(0x414DF5, struct.pack("<I", 3300))          # the Lucky Rock's push, as ApplyLuckyRock writes it
    emu.export("T_Seed", 5)
    model = Model(5)
    for r in (0, 2, 3, 5, 6):
        emu.rolls.clear()
        emu.next_roll = r
        got = run_between(emu, 0x414DF4, 0x414E01)
        assert emu.rolls == [3300] and got == model.roll_low(r, 20)


def test_food_eaten_and_food_gained_at_the_games_sites(emu):
    set_sliders(emu, food_eaten=20, food_gain=5)
    emu.export("T_Install")
    emu.w32(FOOD, 100)
    run_between(emu, 0x48BE21, 0x48BE2D)                  # a hungry family member eats: push -3; call Adjust
    assert emu.r32(FOOD) == 94
    run_between(emu, 0x48BE7E, 0x48BE8A)                  # the waste at 1,000+ food
    assert emu.r32(FOOD) == 88
    run_between(emu, 0x48E7B8, 0x48E7CC, ebx=6)           # a meal plan: half of 6
    assert emu.r32(FOOD) == 82
    emu.w32(FOOD, 2)
    run_between(emu, 0x48BE21, 0x48BE2D)                  # never below 0 (the game's own floor)
    assert emu.r32(FOOD) == 0
    emu.w32(FOOD, 0)
    run_between(emu, 0x446E6A, 0x446E75, edi=250)         # organics in the kitchen at 0.5x
    assert emu.r32(FOOD) == 125                           # 250 x 0.5: whole, so exactly
    emu.call(0x419C7D, (0,))                              # the School Fund-raiser's +100 (a tail jump)
    assert emu.r32(FOOD) == 175
    assert emu.rolls == []                                # no GetRandom anywhere


def test_the_food_club_is_multiplied_on_top(emu):
    set_sliders(emu, food_gain=20)
    emu.seam(0x48A680, lambda e: (0, 8))                  # UpdateNutritionAllVillagers
    emu.w32(FOOD, 10)
    emu.export("T_Deliver")
    assert emu.r32(FOOD) == 1010
    emu.export("T_TopUp")
    assert emu.r32(FOOD) == 1130


def test_salaries_are_multiplied_after_the_game_computes_them(emu):
    set_sliders(emu, salary=5)
    emu.export("T_Install")
    emu.seam(0x413210, lambda e: (0, 8))                  # the money achievements
    emu.write(MONEY, struct.pack("<f", 100.0))
    villager_state = emu.alloc(0x20000) + 0x10000
    emu.w32(villager_state - 0x10A00, 48)                 # salary 48: 48 x 3 / 24 = $6 every 3 units
    run_between(emu, 0x48BDAA, 0x48BDD9, esi=villager_state)
    assert float_at(emu, MONEY) == pytest.approx(103.0)   # $3 at 0.5x
    assert emu.rolls == []


def test_career_progress_and_paid_work_through_advance_career(emu):
    set_sliders(emu, career=20, salary=20)
    emu.export("T_Install")
    emu.export("T_Seed", 11)
    skills, villager = emu.alloc(0x40), emu.alloc(0x14000)
    emu.write(skills, struct.pack("<iiii", 3, 0, 0, 1000))   # career 3, Beginner, progress 0, salary $1,000
    emu.seam(0x48F080, lambda e: (1, 0))                     # CareerType: room 1
    emu.seam(0x422970, lambda e: (1, 4))                     # the career room's level: 1
    emu.seam(0x44E9B0, lambda e: (0, 16))                    # the floating "earned" text
    emu.seam(0x413210, lambda e: (0, 8))                     # the money achievements
    emu.write(MONEY, struct.pack("<f", 0.0))
    emu.call(0x48F590, (villager, 1, 0), ecx=skills)         # a paid success
    assert emu.r32(skills + 8) == 2 * 20 * 7                 # (20 / 1) x 7 x room 1, at 2x
    assert float_at(emu, MONEY) == pytest.approx(1000 * 3 * 0.01 * 2)
    assert emu.rolls == []


def test_age_units_are_multiplied_and_the_time_used_stays_the_games(emu):
    set_sliders(emu, age=30)
    emu.export("T_Install")
    age = emu.alloc(16)
    emu.w32(age, 400)
    run_between(emu, 0x489E8C, 0x489E96, eax=2, edi=age)     # mov ecx, edi; mov ebx, eax; push ebx; call AddAge
    from unicorn.x86_const import UC_X86_REG_EBX
    assert emu.r32(age) == 406 and emu.reg(UC_X86_REG_EBX) == 2  # the bank's remainder still counts 2 units


def test_prices_after_every_discount_and_cheat(emu):
    item = 20                                                # a medicine
    base = emu.r32(0x4FE19C + item * 32)
    emu.export("T_Village", 1, 0, 0, 0)
    assert emu.export("T_ItemPrice", item) == base           # 1x: the game's price
    set_sliders(emu, prices=20)
    assert emu.export("T_ItemPrice", item) == base * 2
    emu.export("T_Village", 5, 1, 0, 0)                      # Health Plan (a quarter) and the 5x Store Cheat
    assert emu.export("T_ItemPrice", item) == (base // 4) * 5 * 2
    set_sliders(emu, prices=1)
    emu.export("T_Village", 1, 1, 0, 0)
    assert emu.export("T_ItemPrice", item) == max(1, ((base // 4) * 1 + 5) // 10)
    tech = emu.r32(0x4EF620 + 4 * (0 * 3 + 2))
    set_sliders(emu, prices=20)
    emu.export("T_Village", 1, 0, 0, 0)
    assert emu.export("T_TechPrice", 0, 2) == tech * 2


def test_the_bank_rate_stacks_with_the_brokerage_and_the_cheat(emu):
    emu.export("T_Village", 1, 0, 0, 0)
    assert emu.export("T_Percent") == 100                    # the game's 10%
    emu.export("T_SetInterest", 1)
    assert emu.export("T_Percent") == 10                     # Owner's Defaults: 1%
    assert [emu.export("T_Buy") for _ in range(6)] == [300, 500, 700, 900, 1101, 100]   # +2% each, to 11%, then 1%
    emu.export("T_Village", 1, 0, 0, 11)                     # a family that bought it keeps its rate
    assert emu.export("T_Percent") == 110
    emu.export("T_Cheat", 5)                                 # the Cheat Upgrades rate wins while set
    assert emu.export("T_Percent") == 50


# The Upgrades menu's own prices (the Virtual Families 2 patcher's): Roll the Dice, Pick an Event, Bring Back to Life,
# the six Special Upgrades, the eight Services (Advanced Career Training is not sold to nobody: -1).
UPGRADE_PRICES = [2000, 2000, 25000, 10000, 10000, 10000, 77777, 1000, 1000, 2000, 4000, 1500, 2500, 1750, 1000, -1, 1200]


def test_every_upgrades_menu_price_is_multiplied_rounded_and_never_below_a_dollar(emu):
    emu.export("T_Free", 0)
    prices = lambda: [(emu.export("T_UpgradePrice", i) ^ 0x80000000) - 0x80000000   # signed  # noqa: E731
                      for i in range(len(UPGRADE_PRICES))]
    assert prices() == UPGRADE_PRICES                                        # 1x: the menu's own prices
    set_sliders(emu, prices=20)
    assert prices() == [p * 2 if p > 0 else p for p in UPGRADE_PRICES]
    set_sliders(emu, prices=5)
    assert emu.export("T_UpgradePrice", 6) == 38889                          # the Lucky Rock: 38,888.5, a half up
    set_sliders(emu, prices=1)
    assert prices() == [max(1, (p + 5) // 10) if p > 0 else p for p in UPGRADE_PRICES]
    set_sliders(emu, prices=13)
    assert emu.export("T_UpgradePrice", 13) == 2275                          # Psychotherapy $1,750 x 1.3
    emu.export("T_Free", 1)                                                  # Free and Guaranteed Cheats: free stays free
    set_sliders(emu, prices=100)                                             # (the Special Upgrades are never free)
    assert prices() == [0] * 3 + [p * 10 for p in UPGRADE_PRICES[3:9]] + [0] * 6 + [-1, 0]
    emu.export("T_Free", 0)
    assert emu.rolls == []


def test_the_cheat_food_buttons_give_food_gained_times_their_amount(emu):
    for tenths, add100, add10k in ((10, 100, 10000), (20, 200, 20000), (5, 50, 5000), (15, 150, 15000),
                                   (1, 10, 1000), (100, 1000, 100000)):
        set_sliders(emu, food_gain=tenths)
        emu.w32(FOOD, 7)
        emu.export("T_CheatButton", 0)
        assert emu.r32(FOOD) == 7 + add100, tenths
        emu.export("T_CheatButton", 1)
        assert emu.r32(FOOD) == 7 + add100 + add10k, tenths
    set_sliders(emu, food_gain=20)
    emu.w32(FOOD, 2_147_483_000)
    emu.export("T_CheatButton", 1)                                           # still stops at the maximum
    assert emu.r32(FOOD) == 2_147_483_647
    emu.w32(FOOD, 7)
    emu.export("T_CheatButton", 2)                                           # Max sets the maximum, at any slider
    assert emu.r32(FOOD) == 2_147_483_647
    set_sliders(emu, food_gain=10)
    assert emu.rolls == []                                                   # the game's GetRandom is never drawn
