#!/usr/bin/env python3
"""Tkinter GUI for the Virtual Families 1 Fun Patcher.

Ported from the Virtual Families 2 Restoration/Addition Patcher's window
(offline_vf2_patcher_gui.py): the same Patch Input, Patch Settings, Run Log
and action sections, the same buttons and wording, around vf1_patcher's
apply/restore commands.
"""

from __future__ import annotations

import contextlib
import ctypes
import io
import json
import logging
import math
import os
import queue
import re
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from argparse import Namespace
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vf1_how_to_use as how_to_use  # noqa: E402
import vf1_long_paths as lp  # noqa: E402
import vf1_patcher as patcher  # noqa: E402
import vf1_rename_family as rename_family  # noqa: E402
import vf1_last_names as last_names  # noqa: E402
import vf1_copy_slot as copy_slot  # noqa: E402
import vf1_delete_slot as delete_slot  # noqa: E402
import vf1_family_roster as family_roster  # noqa: E402
import vf1_move_slot as move_slot  # noqa: E402
import vf1_game_mechanics as game_mechanics  # noqa: E402
import vf1_game_speed as game_speed  # noqa: E402
import vf1_log_tools as log_tools  # noqa: E402
import vf1_answered_questions as answered_questions  # noqa: E402
import vf1_reconcile  # noqa: E402
import vf1_reconcile_view as reconcile_view  # noqa: E402
import vf1_save_backup as save_backup  # noqa: E402
import vf1_save_layout  # noqa: E402
import vf1_family_history as family_history  # noqa: E402
import vf1_skin_tones as skin_tones  # noqa: E402
import vf1_picture_image as pi  # noqa: E402
import vf1_sliders as sliders  # noqa: E402
import vf1_custom_events as custom_events  # noqa: E402
import vf1_more_events as more_events  # noqa: E402
import vf1_picture_kit as picture_kit  # noqa: E402
import vf1_picture_preview as picture_preview  # noqa: E402
from vf1_picture_kit import filter_preview  # noqa: E402
from vf1_picture_kit import styles as picture_styles  # noqa: E402
import scroll_both  # noqa: E402
import vf1_scrollbars  # noqa: E402
from vf1_scrollbars import (FlowRow, idle_until_destroyed, open_page_window, scrolled_listbox, window_page,  # noqa: E402
                            wrap_to_width)
from vf1_tree_editor_tools import scrollable_frame, scrollable_panel  # noqa: E402
import vf1_window_text  # noqa: E402
from vf1_window_text import E, T, Text, W, setting_description, setting_label  # noqa: E402

APP_DISPLAY_NAME = W("gui.app_name", "Virtual Families 1 Fun Patcher")
# The Tools tab's box: the game its tools work on (the Virtual Villagers patcher's box names its game).
TOOLS_GAME_TITLE = W("gui.tools_game_title", "Virtual Families")
# The Tools tab tool that records family members who died before Revive was on (the same name in the Virtual
# Families 2 patcher; the owner, 2026-12-02: "rename to make it clearer").
REVIVE_EARLIER_TITLE = W("gui.revive_earlier_title", "Add Earlier Deaths to Revive")
# vf1_short_names: the short file names in the save folder.
MOVE_FILES_TITLE = W("short_names.title", "Move Files to Save Folders")
# Repair Saves & Logs' checklist (the Virtual Villagers patcher's): the gray of its notes, and the lines a row shows
# before "... and N more" and Show the list...
GRAY_NOTE = "#555555"
PREVIEW_LINES = 8
PATCHER_RELEASES_URL = "https://github.com/Lorsieab2/Virtual-Families-1-Patcher/"
PATCHER_ICON_PNG = "patcher_icon.png"
PATCHER_ICON_ICO = "patcher_icon.ico"
LOCAL_SETTINGS_FILE = "patcher_local_settings.json"
PROJECT_CREATOR_MESSAGE = W(
    "gui.project_creator_message",
    'Created by Lorsieab2. This is a passion project dedicated to improving the '
    '"Virtual Families" experience!\n'
    'No copyright infringement intended! Please support the original game creators! :)'
)
SAVE_COMPATIBILITY_NOTE = W("gui.save_compatibility_note", "Vanilla Virtual Families saves are compatible with the modded version!")
AI_DISCLOSURE = W(
    "gui.ai_disclosure",
    "Created with Claude AI (Claude Code). Applies a transparent JSON patch manifest to a vanilla "
    "Virtual Families install or an existing modded output folder."
)
SETTING_CATEGORIES = [
    ("main", W("gui.category_main", "Main Patches"), "#00802b"),
    ("optional", W("gui.category_optional", "Optional Patches"), "#000000"),
    (sliders.CATEGORY, W("gui.category_sliders", "Difficulty Sliders"), "#1f4e9e"),
    (patcher.EXPERIMENTAL_CATEGORY, W("gui.category_experimental", "Experimental"), "#b30000"),
]
# A Difficulty Slider row's Settings window (the Virtual Villagers Fun Patcher's per-patch Settings windows, the owner
# 2026-11-19: "the patches should be the focus, any auxiliary settings go in separate button-hidden menus next to the
# respective patches"): its button beside the row's "?", and the words in the window.
PATCH_SETTINGS_BUTTON = W("gui.patch_settings_button", "Settings...")
PATCH_ROW_BUTTON_STYLE = "PatchRow.TButton"
SLIDER_SETTINGS_INTRO = W(
    "gui.slider_settings_intro",
    "The slider reads -10 to 10: 10 is 10 times, -10 a tenth, -2 half, and 1, in the middle, the normal game. Drag "
    "it or type a number in the box (0.5 and -2 both mean half). It is used only while this patch is ticked. Click "
    "Enable/Disable Patches again after changing it.")
INTEREST_SETTINGS_INTRO = W(
    "gui.interest_settings_intro",
    "The family's bank interest rate, 1% to 11% a game day; 10% is the normal game. Drag the slider or type a number "
    "in the box. It is used only while this patch is ticked. Click Enable/Disable Patches again after changing it.")
# The Difficulty Sliders page (the Virtual Villagers Fun Patcher's, the owner 2026-11-18: every slider on one page, the
# patch's name beside each; src/vv_fun_patcher_gui.py DIFFICULTY_SLIDERS_*, _open_difficulty_sliders). The rows and
# their Settings... windows stay; the page shows the same numbers.
DIFFICULTY_SLIDERS_TITLE = W("gui.difficulty_sliders_title", "Difficulty Sliders")
DIFFICULTY_SLIDERS_BUTTON = W("gui.difficulty_sliders_button", "Difficulty Sliders...")
DIFFICULTY_SLIDERS_INTRO = W(
    "gui.difficulty_sliders_intro",
    "Every Difficulty Slider on one page, each beside its patch's name. Each reads -10 to 10: 10 is 10 times, -10 a "
    "tenth, -2 half, and 1, in the middle, the normal game. The bank's rate is 1% to 11%; 10% is the normal game. A "
    "slider is used only while its patch is ticked on the Patches tab. Click Enable/Disable Patches again after "
    "changing a slider.")
DIFFICULTY_SLIDER_OFF_NOTE = W("gui.difficulty_slider_off_note", "(its patch is not ticked)")
# Every change of a Difficulty Slider's number is written to the Run Log (in English, as every log line; the main PC,
# 2026-12-13): from the page, a row's Settings... window, Owner's Defaults or Default Patches, once the number has
# stayed the same this long (a drag of the slider is one line), and at once when any of those windows closes or the
# patcher closes. Easy / Normal / Hard write one line naming the level and the sliders it changed.
DIFFICULTY_SLIDER_LOG = W("gui.difficulty_slider_log", "Difficulty Sliders: {name} set to {number} (was {was}).")
DIFFICULTY_PRESET_LOG = W("gui.difficulty_preset_log", "Difficulty Sliders: the {preset} level set {changes}.")
DIFFICULTY_PRESET_CHANGE = W("gui.difficulty_preset_change", "{name} to {number} (was {was})")
DIFFICULTY_PRESET_UNCHANGED_LOG = W("gui.difficulty_preset_unchanged_log",
                                    "Difficulty Sliders: the {preset} level left every slider as it was.")
DIFFICULTY_SLIDER_LOG_DELAY_MS = 800
CONTENT_FILTERS_INTRO = W(
    "gui.content_filters_intro",
    "Tick the kinds of content to keep out. A game event whose own words touch a ticked filter no longer happens "
    "(the ones it keeps out are named beside it). A custom event that touches one is left out, and a random outcome "
    "that alone touches one is dropped. Used only while the Content Filters patch is ticked. Click Enable/Disable "
    "Patches again after changing them.")
CUSTOM_EVENTS_INTRO = W(
    "gui.custom_events_intro",
    "Write your own events in plain text files (.txt) in this folder: {folder}\n\nThe example file there (off) "
    "shows how. Every time you click Enable/Disable Patches the patcher checks each file and puts the events it "
    "accepts in the game: Upgrades button, Custom Events. Below is what it will do with each one.\n\nYou can also "
    "write events in the game: Upgrades button, Custom Events, Queue event. Those are saved beside your saves "
    "(not in this folder), so patching again keeps them; they have one page each (pages that branch are written "
    "here).")
# The Virtual Villagers patcher's Custom Island Event Library (vf1_custom_event_library): in Custom Events' Settings
# window and on the Tools tab, each with its "?".
CUSTOM_EVENT_LIBRARY_BUTTON = W("gui.custom_event_library_button", "Custom Event Library...")
# The owner (2026-12-04, for both Virtual Families patchers, as the Virtual Villagers Fun Patcher): every patch row with
# a Settings... button starts its description with a red bold line saying what its settings do. The window adds it
# (setting_description_text) and draws that bold part (the description's first) in red. Skin Tones' line is the
# owner's own words (2026-12-04).
SETTINGS_IMPORTANT_COLOR = "#c00000"
SETTINGS_IMPORTANT_TEXT = W("gui.settings_important_text",
                            "IMPORTANT: Before patching, please check Settings beside this patch's name to {ending}.")
SETTINGS_IMPORTANT_ENDINGS = {
    "PricesMultiplier": W("gui.important_ending.PricesMultiplier",
             "set how much everything in the stores and the Upgrades menu costs"),
    "SicknessMultiplier": W("gui.important_ending.SicknessMultiplier",
             "set how often family members fall ill"),
    "FoodEatenMultiplier": W("gui.important_ending.FoodEatenMultiplier",
             "set how much food each meal takes"),
    "CareerProgressMultiplier": W("gui.important_ending.CareerProgressMultiplier",
             "set how fast careers progress"),
    "SalaryMultiplier": W("gui.important_ending.SalaryMultiplier",
             "set how much every salary pays"),
    "BankInterestRate": W("gui.important_ending.BankInterestRate",
             "set the bank's interest rate"),
    "FoodGainMultiplier": W("gui.important_ending.FoodGainMultiplier",
             "set how much food each food source gives"),
    "AgeSpeedMultiplier": W("gui.important_ending.AgeSpeedMultiplier",
             "set how fast family members age"),
    "PracticeSuccessMultiplier": W("gui.important_ending.PracticeSuccessMultiplier",
             "set how often skill and career practice succeeds"),
    "EventFrequencyMultiplier": W("gui.important_ending.EventFrequencyMultiplier",
             "choose how often Random Events come"),
    "CollectibleFrequencyMultiplier": W("gui.important_ending.CollectibleFrequencyMultiplier",
             "choose how often yard collectibles come"),
    "ContentFilters": W("gui.important_ending.ContentFilters",
             "choose which kinds of content to keep out"),
    "CustomEvents": W("gui.important_ending.CustomEvents",
             "see which of your own events go in the game"),
    "SkinTones": W("gui.important_ending.SkinTones",
             "configure how skin tones work in-game"),
    "MoreEvents": W("gui.important_ending.MoreEvents",
             "choose how often its events replace the game's own"),
}


# The red warning on the rows that make an event happen when the player says so (the Virtual Villagers Fun Patcher's
# ISLAND_EVENT_ADVISORY_PICK, shown once Pick an Event had its Override; adapted: Virtual Families has no island-event
# safeguards, so it says what the Override and Custom Events skip). Drawn bold and red at the end of the row's
# description, as a bold part starting with "Warning:".
SETTINGS_WARNING_PREFIX = "Warning:"
EVENT_PICK_WARNING = W(
    "gui.event_pick_warning",
    "Warning: Pick an Event's Override and Custom Events skip the game's own rules for when an event can happen. A "
    "picked or custom event can happen when the game would not run it: it may not make story sense, and its effects "
    "happen as the event says.")
EVENT_PICK_WARNING_ROWS = ("PickAnEvent", "CustomEvents")


def auto_number_tick(auto: bool, found: bool, ticked: bool, forced: bool) -> tuple[bool, bool]:
    """Repair Saves & Logs' "Number duplicate names" row under "Number family members who share a name
    automatically" (the Virtual Villagers patcher's auto_number_tick): (ticked, forced) after the setting changes. With
    the setting on and names to number, the row is ticked, and remembered as ticked by the setting unless the player had
    ticked it already; with the setting off, a tick the setting made is taken back and a tick the player made stays."""
    if auto and found:
        return True, forced or not ticked
    if forced:
        return False, False
    return ticked, False


def restore_note_line(slot: int, kinds) -> str:
    """Restore Saves' line for a slot whose files match the backup but whose lines of vf1last.dll's note do not: names
    the file whose line differs (``kinds``: 0 the Last Names file, 1 the Number Names file; RestorePlan.note_kinds)."""
    if 0 in kinds and 1 in kinds:
        return T("gui.restore_note_line_both", "Set as in the backup: which Last Names and Number Names files Save "
                 "{slot}'s family uses (vf1last.new-family.txt)", slot=slot)
    if 1 in kinds:
        return T("gui.restore_note_line_numbers", "Set as in the backup: which Number Names file Save {slot}'s family "
                 "uses (vf1last.new-family.txt)", slot=slot)
    return T("gui.restore_note_line", "Set as in the backup: which Last Names file Save {slot}'s family "
             "uses (vf1last.new-family.txt)", slot=slot)


def settings_warning_line(setting_id: str) -> str:
    """The bold red warning at the end of a row's description ("" for any other row)."""
    return f"**{T(EVENT_PICK_WARNING)}**" if setting_id in EVENT_PICK_WARNING_ROWS else ""


def settings_important_line(setting_id: str) -> str:
    """The bold IMPORTANT line at the start of a Settings... row's description ("" for any other row)."""
    ending = SETTINGS_IMPORTANT_ENDINGS.get(setting_id)
    if not ending:
        return ""
    return f"**{T(SETTINGS_IMPORTANT_TEXT, ending=T(ending) if isinstance(ending, Text) else ending)}**"


# Shown under the Experimental heading. Experimental settings default off and Select All Patches leaves them off.
# The same words as patcher.EXPERIMENTAL_WARNING (tests/test_gui.py checks that they stay the same).
EXPERIMENTAL_WARNING = W("gui.experimental_warning",
                         "Experimental: not yet tested in a running game. Back up your saves before using it.")

# The settings the Owner's Defaults button leaves OFF, by exact id. The owner (2026-11-01): "I usually enable
# everything except the 28-child patch" -- every other setting is ticked, the cheats included.
# Content Filters stays off there too: the Virtual Villagers Fun Patcher's filters are off everywhere.
# Learning Skills Never Fails stays off there too, as in the Virtual Villagers Fun Patcher (the owner, 2026-12-03).
# Sharp Full Screen Picture (AI 4K Filter) is ticked there, with the AI 4K Filter style and black bars (the owner,
# 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter"; it was off there
# since 2026-12-08); Default Patches leaves it off. Big Game Window stays on in both.
# Random Events Scale With Money stays off there too: VF uses VV's defaults, and the Virtual Villagers Fun Patcher's
# Island Events Scale With Stored Food and Tech Points is off in its Owner's Defaults (the main PC, 2026-12-15, Q55).
OWNERS_DEFAULT_OFF_SETTING_IDS = frozenset({"UpTo28Children", "UseUnicodeFont", "ContentFilters",
                                            sliders.NEVER_FAILS_ID, "EventsScaleWithMoney"})
# Of two settings that cannot be on together, the one Owner's Defaults ticks (the owner, 2026-11-01, changing #55:
# Render Unicode with In-Game Fonts on, Use Unicode Font off).
OWNERS_DEFAULT_PREFERRED_IDS = frozenset({"RenderUnicodeInGameFonts"})
SETTING_CATEGORY_LOOKUP = {key: (label, color) for key, label, color in SETTING_CATEGORIES}
# Skin Tones' settings (the owner, 2026-11-28 and 2026-12-04), used only while the patch is ticked. They are in the
# patch's own Settings... window, as the Virtual Families 2 patcher's are and as the Difficulty Sliders', Content Filters'
# and Custom Events' are (the Virtual Villagers patcher's rule: a patch's options sit behind a button on its row), with
# a "?". The Preferred skin tone lists the eleven tones in the scale's order: Default/Base Game first, then light to dark.
SKIN_TONES_ID = "SkinTones"
SKIN_TONE_PREFERENCES = (
    W("gui.skin_preference.none", "No preference"), W("gui.skin_preference.default", "Default/Base Game"),
    W("gui.skin_preference.s1", "S1 Porcelain"), W("gui.skin_preference.s2", "S2 Fair"),
    W("gui.skin_preference.s3", "S3 Light golden"), W("gui.skin_preference.s4", "S4 Light olive"),
    W("gui.skin_preference.s5", "S5 Copper"), W("gui.skin_preference.s6", "S6 Warm brown"),
    W("gui.skin_preference.s7", "S7 Medium brown"), W("gui.skin_preference.s8", "S8 Deep brown"),
    W("gui.skin_preference.s9", "S9 Dark"), W("gui.skin_preference.s10", "S10 Ebony"))
SKIN_TONE_PREFERENCE_VALUES = patcher.SKIN_TONE_VALUES      # the stored number of each choice above
# Random inheritance (the owner, 2026-12-04, as in the Virtual Villagers patcher): a tick and a "Chance of random skin
# tone" slider, 1 to 100. Players' defaults: No preference, off; Owner's Defaults: No preference, on at 50 ("maybe for owners defaults there should be a 50:50 random:head inheritance chance."; first at 100: "my entire
# village to roughly be equal across all skin tones including default").
SKIN_TONE_RANDOM_LABEL = W("gui.skin_random_label", "Random inheritance")
SKIN_TONE_RANDOM_CHANCE_LABEL = W("gui.skin_random_chance_label", "Chance of random skin tone:")
SKIN_TONE_RANDOM_START = 20             # the slider's number when the tick is first turned on (VV's and VF2's 20)
SKIN_TONE_OWNERS_RANDOM = 50 
SKIN_TONE_SETTINGS_INTRO = W("gui.skin_settings_intro",
                            "Preferred skin tone: with one of the eleven tones chosen (Default/Base Game is the game's "
                            "own skin), about 4 in 5 of the people the game makes at random (founders, adoptions by "
                            "every route, Adoption and proposal candidates, each Try Again or Reject too, your family "
                            "the first time) get it, and the rest one of "
                            "the other ten. With No preference every tone is as likely. Babies take their tone from "
                            "their parents, like their heads.")
SKIN_TONE_RANDOM_INTRO = W("gui.skin_random_intro",
                          "Random inheritance: instead of taking their tone from their parents, this share of babies get "
                          "a random skin tone, any of the eleven, Default/Base Game included.")
SKIN_TONE_SETTINGS_NOTE = W("gui.skin_settings_note",
                           "No preference, Random inheritance off and twins and triplets 100 / 0 / 0 are the normal "
                           "choices (Default Patches); Owner's Defaults turns Random inheritance on at 50 and sets twins "
                           "and triplets to 100 / 100 / 100. They are used only while Skin Tones is ticked, "
                           "and saved in the modded folder when you click Enable/Disable Patches. Changing someone's "
                           "skin tone in the game is always free. The \"?\" shows the ten tones on a woman and a man, "
                           "made from your own game's pictures.")
# Twins and triplets (the owner, 2026-12-08: "twins and triplets can get either the same skin tone, inherit from parents
# or random skin tone!!! (PUT A SETTING IN SKIN TONE SETTINGS!!!!!!!!) FOR OWNERS DEFAULTS EQUAL CHANCE OF ALL 3
# OUTCOMES"; "OH AND PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME!!!!! 0-100"; "use the same defaults as
# vv"): three sliders, 0..100 in steps of 5, each with its live share of the three; all three 0 is Same tone.
SKIN_TONE_TWINS_LABELS = (W("gui.skin_twins.same", "Same tone"),
                          W("gui.skin_twins.inherit", "Each inherits from the parents"),
                          W("gui.skin_twins.random", "Each random"))
SKIN_TONE_TWINS_INTRO = W("gui.skin_twins_intro",
                         "Twins and triplets: each multiple birth picks one of these for all its babies, with the chance "
                         "shown beside each slider. Same tone: the others copy the first baby's tone. Each inherits from "
                         "the parents: each baby takes its own tone from the parents. Each random: each baby gets any of "
                         "the eleven tones.")
SKIN_TONE_TWINS_ZERO_NOTE = W("gui.skin_twins_zero_note", "All three are 0, so twins and triplets get the same tone.")
SKIN_TONE_TWINS_STEP = 5
# The "?" guides that show the ten tones on a woman and a man, made from the player's own game pictures.
SKIN_PREVIEW_HELP_KEYS = frozenset({"patch:SkinTones", "skin_tone_preference"})


def clean_path_text(value: str | None) -> str:
    return (value or "").strip().strip('"')


def optional_path(value: str | None) -> str | None:
    text = clean_path_text(value)
    return text or None


def required_path(value: str | None, label: str) -> str:
    text = clean_path_text(value)
    if not text:
        raise patcher.PatchError(f"{label} is required.")
    return text


def local_settings_path(base_dir: Path | None = None) -> Path:
    # The \\?\ form: the patcher's folder may sit deep enough that this file's path passes MAX_PATH.
    root = base_dir or patcher.long_path(Path(__file__).resolve().parent)
    return root / LOCAL_SETTINGS_FILE


def load_saved_paths(settings_path: Path | None = None) -> dict[str, str]:
    path = settings_path or local_settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    saved: dict[str, str] = {}
    for key in ("vanilla_game_dir", "modded_output_parent_dir", "modded_output_dir"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            saved[key] = value.strip()
    return saved


def _load_settings_file(path: Path) -> dict:
    """The whole local settings file (every key), or {}."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def load_tree_settings(settings_path: Path | None = None) -> dict:
    """The Family Tree Maker's remembered look and window ("family_tree": {"style", "window"})."""
    tree = _load_settings_file(settings_path or local_settings_path()).get("family_tree")
    return tree if isinstance(tree, dict) else {}


def save_tree_settings(style: dict | None, window: dict | None, settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data["family_tree"] = {"style": style or {}, "window": window or {}}
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def load_save_roots(settings_path: Path | None = None) -> list[str]:
    """The save roots the player picked for any copy (the Save Folder window, vf1_save_folder), so the save tools
    find saves kept there too ("save_roots", as the Virtual Villagers patcher's settings)."""
    roots = _load_settings_file(settings_path or local_settings_path()).get("save_roots")
    return [r for r in roots if isinstance(r, str) and r.strip()] if isinstance(roots, list) else []


def save_save_roots(roots: list[str], settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data["save_roots"] = list(roots)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def save_saved_paths(
    *,
    vanilla_game_dir: str | None = None,
    modded_output_parent_dir: str | None = None,
    modded_output_dir: str | None = None,
    settings_path: Path | None = None,
) -> None:
    path = settings_path or local_settings_path()
    data = {**_load_settings_file(path), **load_saved_paths(path)}
    vanilla = clean_path_text(vanilla_game_dir)
    parent = clean_path_text(modded_output_parent_dir)
    output = clean_path_text(modded_output_dir)
    if vanilla:
        data["vanilla_game_dir"] = vanilla
    if parent:
        data["modded_output_parent_dir"] = parent
    if output:
        data["modded_output_dir"] = output
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def guess_game_dir() -> str:
    """The usual install folders, for a first run with nothing saved."""
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            for name in ("Virtual Families", r"Last Day of Work\Virtual Families"):
                candidate = Path(base) / name
                if (candidate / patcher.VANILLA_EXE).is_file():
                    return str(candidate)
    return ""


def markup_segments(text: str) -> list[tuple[str, bool]]:
    """Return (text, bold) spans for a tiny **bold** markup subset."""
    spans: list[tuple[str, bool]] = []
    pos = 0
    bold = False
    for match in re.finditer(r"\*\*", text):
        if match.start() > pos:
            spans.append((text[pos:match.start()], bold))
        bold = not bold
        pos = match.end()
    if pos < len(text):
        spans.append((text[pos:], bold))
    return spans


def categorized_settings(
    settings: dict[str, patcher.PatchSetting],
) -> list[tuple[str, str, str, list[patcher.PatchSetting]]]:
    grouped: dict[str, list[patcher.PatchSetting]] = {key: [] for key, _label, _color in SETTING_CATEGORIES}
    grouped["other"] = []
    for setting in settings.values():
        category = (setting.category or "main").lower()
        if category not in grouped:
            category = "other"
        grouped[category].append(setting)
    rows: list[tuple[str, str, str, list[patcher.PatchSetting]]] = []
    for key, label, color in SETTING_CATEGORIES:
        if grouped[key]:
            rows.append((key, label, color, grouped[key]))
    if grouped["other"]:
        rows.append(("other", W("gui.category_other", "Other Patches"), "#000000", grouped["other"]))
    return rows


def patch_name_matches(label: str, term: str) -> bool:
    """The patch searches (the main window's and Patch Selection Settings'), as the Virtual Villagers Fun Patcher's
    per-game search: the patch's NAME holds the typed text, any case (its owner: "name only" -- never the
    description). An empty box matches every patch."""
    term = (term or "").strip().casefold()
    return not term or term in (label or "").casefold()


def setting_ids_for_category(settings: dict[str, patcher.PatchSetting], category: str) -> list[str]:
    normalized = category.lower()
    return [setting.id for setting in settings.values() if (setting.category or "main").lower() == normalized]


def manifest_version_label(manifest: dict[str, object]) -> str:
    value = manifest.get("version")
    return value.strip() if isinstance(value, str) and value.strip() else ""


def setting_description_text(setting: patcher.PatchSetting, settings: dict[str, patcher.PatchSetting],
                             prerequisites: frozenset[str]) -> str:
    """The grey line under a checkbox: a Settings... row's IMPORTANT line, then id, default, description, then the
    bold dependency note."""
    state = T("gui.default_on", "default on") if setting.default else T("gui.default_off", "default off")
    details = (f"{setting.id} - {state} - {setting_description(setting)}" if setting.description
               else f"{setting.id} - {state}")
    important = settings_important_line(setting.id)
    warning = settings_warning_line(setting.id)
    return (important + " " if important else "") + details + patcher.requires_note(prerequisites, settings) + \
        patcher.excludes_note(setting, settings) + (" " + warning if warning else "")


def estimate_wrapped_lines(text: str, pixel_width: int, measure_text: object) -> int:
    width = max(1, int(pixel_width))
    lines = 0
    for paragraph in text.splitlines() or [""]:
        if not paragraph:
            lines += 1
            continue
        line_width = 0
        tokens = re.findall(r"\S+\s*", paragraph)
        if not tokens:
            lines += 1
            continue
        for token in tokens:
            token_width = max(1, int(measure_text(token)))
            stripped_width = max(1, int(measure_text(token.strip() or token)))
            if line_width and line_width + token_width > width:
                lines += 1
                line_width = stripped_width
            else:
                line_width += token_width
            if line_width > width:
                extra_lines = max(0, math.ceil(line_width / width) - 1)
                lines += extra_lines
                line_width = line_width - (extra_lines * width)
        lines += 1
    return max(1, lines)


def load_slider_settings(settings_path: Path | None = None) -> dict[str, int | float]:
    """The Difficulty Sliders' numbers the local settings file keeps ("difficulty_sliders": {key: number}), each kept
    within its slider's range; a missing or unreadable one is its default (1x, 10%). A file from before Event and
    Collectible Frequency was split in two (the owner, 2026-12-03) has only event_frequency_multiplier: Collectible
    Frequency takes that number too, so nothing changes for that player."""
    saved = _load_settings_file(settings_path or local_settings_path()).get("difficulty_sliders")
    saved = saved if isinstance(saved, dict) else {}
    saved = sliders.collectible_migrated(saved, sliders.EVENT_FREQUENCY.key, sliders.COLLECTIBLE_FREQUENCY.key)
    return {s.key: sliders.saved_value(s, saved.get(s.key)) for s in sliders.SLIDERS}


def save_slider_settings(values: dict[str, int | float], settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data["difficulty_sliders"] = {s.key: sliders.saved_value(s, values.get(s.key)) for s in sliders.SLIDERS}
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def load_content_filter_settings(settings_path: Path | None = None) -> set[str]:
    """The Content Filters the local settings file keeps ("content_filters": ["F03", ...]); unknown ids are dropped."""
    saved = _load_settings_file(settings_path or local_settings_path()).get("content_filters")
    return {f for f in saved if f in custom_events.FILTERS} if isinstance(saved, list) else set()


def save_content_filter_settings(ticked: set[str], settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data["content_filters"] = [f for f in custom_events.FILTER_IDS if f in ticked]
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# Sharp Full Screen Picture (AI 4K Filter) (the Virtual Villagers Fun Patcher's, off in Default Patches, on in Owner's
# Defaults and Select All Patches): its switch is on the Upscaling tab, not the Patches tab (the owner, 2026-12-11: every
# picture setting on the Upscaling tab, and only there). The switch is still this patch's tick, so the presets, the
# prerequisites and the command line keep working.
SHARP_PICTURE_ID = "SharpPicture"


def load_game_mechanics_exes(settings_path: Path | None = None) -> dict[str, str]:
    """Game Mechanics' Browse... choices ("game_mechanics_exes": {save folder: the game's exe}), or {}."""
    saved = _load_settings_file(settings_path or local_settings_path()).get(game_mechanics.SETTINGS_KEY)
    if not isinstance(saved, dict):
        return {}
    return {k: v for k, v in saved.items() if isinstance(k, str) and isinstance(v, str) and v}


def save_game_mechanics_exes(exes: dict[str, str], settings_path: Path | None = None) -> None:
    """Keep Game Mechanics' Browse... choices in the local settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data[game_mechanics.SETTINGS_KEY] = {str(k): str(v) for k, v in exes.items()}
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# The Upscaling tab (the owner, 2026-12-08: "I'd like options: Pixel-sharp / the 4k filter (rename to AI 4k filter) /
# the graphics replacement"; "how about putting the upscale stuff in a new patcher tab?"; 2026-12-11: every picture
# setting there and only there, as the Virtual Villagers Fun Patcher's Upscaling tab): Picture size (Off or Stretch to
# Screen), the AI 4K Filter's switch (Sharp Full Screen Picture's tick), its style (the picture kit's STYLES: AI 4K
# Filter and Pixel-Sharp; Upscaled Art is on hold, the owner, 2026-12-09) and Strength, a place for HD art, and the
# live preview. Kept in the local settings file and written into "Sharp Picture.ini" when you patch.
PICTURE_TAB_TITLE = W("gui.upscaling.tab_title", "Upscaling")
SHARP_PICTURE_STYLE_KEY = "sharp_picture_style"
UPSCALING_TAB_INTRO = W("gui.upscaling.intro", "How the game's picture fills your window or screen, and how it is "
                        "drawn. Patch again after a change.")
# Picture size: two choices, one or the other (the owner, 2026-12-12: "i want two settings mutually exclusive: Stretch
# to Screen, and off"; "i want stretch to screen off in owners defaults"). Off keeps the game's own shape: the game as
# it is with the filter off (nothing installed), black bars at the sides with the filter on (Stretch=0). Stretch to
# Screen fills the screen with the filter on or off (Stretch=1); with the filter off it ships the companion in the
# kit's plain Pixel-Sharp style. Turning the filter on or off never changes it, and Off is never grayed out.
UPSCALING_FIT_LABEL = W("gui.upscaling.fit_label", "Picture size:")
UPSCALING_FIT_OFF = W("gui.upscaling.fit_off", "Off (the game keeps its own shape)")
UPSCALING_FIT_STRETCH = W("gui.upscaling.fit_stretch", "Stretch to Screen")
UPSCALING_FITS = (("off", UPSCALING_FIT_OFF), ("stretch", UPSCALING_FIT_STRETCH))
UPSCALING_FIT_KEYS = tuple(key for key, _label in UPSCALING_FITS)
UPSCALING_FILTER_LABEL = W("gui.upscaling.filter_label", "AI 4K Filter (Sharp Full Screen Picture)")
UPSCALING_FILTER_NOTE = W("gui.upscaling.filter_note", "With the filter on, Off keeps the picture's shape with black "
                          "bars at the sides; Stretch to Screen fills the whole screen.")
UPSCALING_GAME_BOX = W("gui.upscaling.game_box", "Virtual Families")
UPSCALING_FILTER_HELP_TITLE = W("gui.upscaling.filter_help_title", "Sharp Full Screen Picture (AI 4K Filter)")
# The picture kit's own words (src/picture_kit, copied byte for byte, so never edited here): the styles' names and
# lines, the Strength label and the preview pane's strings (filter_preview.TEXTS, through the pane's text= hook; its
# "1x" and "2x" are not words). tests/test_upscaling_tab_name.py checks each English is still the kit's.
UPSCALING_STYLE_WORDS = {
    picture_styles.AI_4K: (W("gui.upscaling.style.ai_4k", "AI 4K Filter"),
                           W("gui.upscaling.style.ai_4k_about", "The game's picture redrawn sharp and smooth by the AI "
                             "4K Filter as you play (the default).")),
    picture_styles.PIXEL_SHARP: (W("gui.upscaling.style.pixel_sharp", "Pixel-Sharp"),
                                 W("gui.upscaling.style.pixel_sharp_about", "Each game pixel a crisp square block, "
                                   "only the seams softened: the original art, big.")),
}
UPSCALING_STRENGTH_LABEL = W("gui.upscaling.strength_label", "Strength: lower keeps the original pixel art; higher is "
                             "smoother (more AI look)")
UPSCALING_PREVIEW_WORDS = {
    "label": W("gui.upscaling.preview.label", "Preview: what the game will look like with these settings"),
    "zoom_label": W("gui.upscaling.preview.zoom_label", "Preview size:"),
    "note_fallback": W("gui.upscaling.preview.note_fallback", "The game's pictures could not be read (choose its "
                       "vanilla folder), so a test picture is shown."),
    "note_upscaled": W("gui.upscaling.preview.note_upscaled", "Upscaled Art is shown here as Pixel-Sharp: the preview "
                       "does not draw the 4x art. In the game, the 4x art replaces the game's pictures where it is "
                       "available."),
    "note_slow": W("gui.upscaling.preview.note_slow", "A smaller preview: this Python has no numpy (pip install numpy "
                   "for a bigger one)."),
    "error": W("gui.upscaling.preview.error", "The preview could not be drawn: {error}"),
}
# Stretch to Screen without the filter installs Sharp Full Screen Picture's DLL, which needs Fix Vanilla Game Bugs
# (its mouse fix puts the mouse on the right spot). While what it needs is unticked, Stretch to Screen is grayed out
# with this note and Off is shown; the saved choice is kept, so ticking the patch again brings it back. A patch then
# uses Off and says so in the log; it never fails and never ticks the other patch (the owner, 2026-12-12: an option
# that needs a patch that is off is grayed out with a short note, and the build treats Picture size as Off).
UPSCALING_STRETCH_NEEDS_NOTE = W("gui.upscaling.stretch_needs_note",
                                 "Stretch to Screen needs {needs} (Patches tab).")
UPSCALING_TEXTS = (UPSCALING_TAB_INTRO, UPSCALING_FIT_LABEL, UPSCALING_FIT_OFF, UPSCALING_FIT_STRETCH,
                   UPSCALING_FILTER_LABEL, UPSCALING_FILTER_NOTE, UPSCALING_STRETCH_NEEDS_NOTE)
# The settings key every patcher shares ({game: "off" | "stretch"}); this patcher's one game.
UPSCALING_FITS_KEY = "upscaling_fits"
UPSCALING_GAME = "vf1"
# The key an older patcher kept the fit in ("bars" or "stretch", from the filter's Settings window): read, not written.
OLD_SHARP_PICTURE_FIT_KEY = "sharp_picture_fit"


def upscaling_fit_or_off(value) -> str:
    """A Picture size: "stretch" only when it says so, else "off" (an older "bars" is Off)."""
    return "stretch" if value == "stretch" else "off"


def load_upscaling_fit(settings_path: Path | None = None) -> str:
    """The Picture size the local settings file keeps ("upscaling_fits": {"vf1": "off" | "stretch"}). An older file
    has only "sharp_picture_fit": "stretch" is Stretch to Screen, "bars" (black bars) is Off."""
    data = _load_settings_file(settings_path or local_settings_path())
    saved = data.get(UPSCALING_FITS_KEY)
    if isinstance(saved, dict):
        return upscaling_fit_or_off(saved.get(UPSCALING_GAME))
    if isinstance(saved, str):
        return upscaling_fit_or_off(saved)
    return upscaling_fit_or_off(data.get(OLD_SHARP_PICTURE_FIT_KEY))


def save_upscaling_fit(fit: str, settings_path: Path | None = None) -> None:
    """Keep the Picture size in the local settings file (the older key is dropped; every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data[UPSCALING_FITS_KEY] = {UPSCALING_GAME: upscaling_fit_or_off(fit)}
    data.pop(OLD_SHARP_PICTURE_FIT_KEY, None)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _walk_widgets(widget):
    """A widget and everything inside it (nothing for None)."""
    if widget is None:
        return
    yield widget
    for child in widget.winfo_children():
        yield from _walk_widgets(child)


def upscaling_companion_needed(filter_on: bool, fit: str, hd_scale: int = 0) -> bool:
    """Whether the build installs Sharp Full Screen Picture's vf1sharp.dll: the AI 4K Filter on, Stretch to Screen, or
    HD Graphics 2x or 4x."""
    return bool(filter_on) or fit == "stretch" or hd_scale > 0


def with_pip_command(text: str, python: str | None = None) -> str:
    """The preview's numpy note with a command that works here: this very Python's pip, never whichever "pip" the PATH
    has, if any. As PowerShell (Windows' Terminal) takes it: a path with a space is quoted after "&"."""
    python = python or sys.executable or "python"
    if python.lower().endswith("pythonw.exe"):
        python = python[:-len("w.exe")] + ".exe"
    return text.replace("pip install numpy", (f'& "{python}"' if " " in python else python) + " -m pip install numpy")


def upscaling_preview_text(key: str, default: str) -> str:
    """The preview pane's string `key` (filter_preview.TEXTS) in the chosen translation; one it does not name (its
    "1x" and "2x") stays as the kit has it. "error" keeps its {error}, which the pane fills."""
    words = UPSCALING_PREVIEW_WORDS.get(key)
    return with_pip_command(T(words) if words is not None else default)


def upscaling_style(filter_on: bool, chosen: str) -> str:
    """The style written: the chosen one with the filter on, else the kit's plain Pixel-Sharp (the game's own pixels
    made big, for Stretch to Screen without the filter)."""
    return picture_kit.shown_style(chosen) if filter_on else picture_styles.PIXEL_SHARP


def upscaling_patcher_fit(fit: str) -> str:
    """The patcher's fit for a Picture size: "stretch" (Stretch=1), else "bars" (Off: the picture's own shape)."""
    return "stretch" if fit == "stretch" else "bars"


def load_sharp_picture_style(settings_path: Path | None = None) -> str:
    """The Upscaling tab's style the local settings file keeps; the AI 4K Filter for anything else or none (an older
    "upscaled-art" among them)."""
    saved = _load_settings_file(settings_path or local_settings_path()).get(SHARP_PICTURE_STYLE_KEY)
    return picture_kit.shown_style(saved)


def save_sharp_picture_style(style: str, settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data[SHARP_PICTURE_STYLE_KEY] = picture_kit.shown_style(style)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# The AI 4K Filter's Strength (picture kit v5; the owner, 2026-12-09: "ok when you do the final release and any updates
# in place = 50% strength 4k filter"): the Upscaling tab's slider, 0..100 in steps of 5, 50 by default and in Owner's
# Defaults. Kept in the local settings file ("sharp_picture_strength") and written into "Sharp Picture.ini"
# (Strength=) with the style. No live preview.
SHARP_PICTURE_STRENGTH_KEY = "sharp_picture_strength"


def load_sharp_picture_strength(settings_path: Path | None = None) -> int:
    """The Strength the local settings file keeps; 50 for anything else or none."""
    saved = _load_settings_file(settings_path or local_settings_path()).get(SHARP_PICTURE_STRENGTH_KEY)
    return picture_styles.strength_or_default(saved)


def save_sharp_picture_strength(strength: int, settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data[SHARP_PICTURE_STRENGTH_KEY] = picture_styles.strength_or_default(strength)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# HD Graphics (the Virtual Villagers Fun Patcher's row on its Upscaling tab, the owner 2026-12-11: Disabled / 2x / 4x;
# Disabled by default, 4x in Owner's Defaults): the game drawn on the graphics card with its art made 2x or 4x
# (vf1sharp.dll's HD renderer). Kept in the local settings file ("picture_hd": {"vf1": 0 | 2 | 4}, VV's key and
# shape) and written as HDScale= into "Sharp Picture.ini", with the art for that scale, when you patch. On, it ships
# Sharp Full Screen Picture's DLL even with the AI 4K Filter's switch off (as Stretch to Screen does).
PICTURE_HD_SETTING_KEY = "picture_hd"
PICTURE_HD_LABEL = W("gui.upscaling.hd_label", "HD Graphics:")
PICTURE_HD_CHOICES = ((0, W("gui.upscaling.hd_disabled", "Disabled")), (2, W("gui.upscaling.hd_2x", "2x HD Graphics")),
                      (4, W("gui.upscaling.hd_4x", "4x HD Graphics")))
PICTURE_HD_HELP = W("gui.upscaling.hd_help", "Draws the game on your graphics card with its art redrawn at 2x or 4x "
                    "the detail (the same sizes on screen, sharper art). Disabled: the original art, with the AI 4K "
                    "Filter as set above. With HD Graphics on, the filter is used only if HD cannot start. 4x needs "
                    "about 1 GB of graphics memory. **Needs Fix Vanilla Game Bugs** (its full screen mouse fix puts "
                    "clicks on the right spot of the HD picture).")
UPSCALING_HD_NEEDS = W("gui.upscaling.hd_needs", "HD Graphics (the Upscaling tab) needs {needs}: tick it on the "
                       "Patches tab, or set HD Graphics to Disabled. Nothing was written.")
# A scale whose art ships in zips of its own (the release's HD art over the size gate) and is not all in yet
# (vf1_patcher.hd_art_missing): said under the choices, naming every zip of it, and HD stays off when you patch (the
# Run Log says so in vf1_patcher.HD_ART_NOT_DOWNLOADED, the same English).
PICTURE_HD_NOT_DOWNLOADED = W("gui.upscaling.hd_not_downloaded", "{scale}x HD Graphics (art not downloaded: {parts})")
UPSCALING_TEXTS += (PICTURE_HD_LABEL, *(label for _value, label in PICTURE_HD_CHOICES), PICTURE_HD_HELP,
                    PICTURE_HD_NOT_DOWNLOADED)

# How much memory (RAM) the game needs, told in the question before a patch (the owner, 2026-12-30: "put a prompt in the
# patcher saying how much memory is required"; the Virtual Villagers Fun Patcher asks the same way). USE is what test
# copies used that day with Skin Tones and the other patches on (386 MB with HD Graphics off, 1121 MB at 2x, 1266 MB at 4x), rounded up.
# MOST adds the pictures HD Graphics may keep after a long time: its 1 GB budget at 4x; at 2x the whole art set and the
# 0.5 GB beside it (hd_fit_budget), so 2x can end up with more than 4x.
MEMORY_USE_GB = {0: 0.4, 2: 1.2, 4: 1.3}
MEMORY_MOST_GB = {0: 0.4, 2: 2.4, 4: 1.7}
MEMORY_SPARE_GB = 0.5                    # Windows and the graphics driver need some more while the game runs
MEMORY_NEED = W("gui.memory.need", "Memory (RAM) the game uses while you play with HD Graphics off: about {use} GB. "
                "Closing the game frees it all.")
MEMORY_NEED_HD = W("gui.memory.need_hd", "Memory (RAM) the game uses while you play with {hd}: about {use} GB, and up "
                   "to about {most} GB after a long time. Closing the game frees it all.")
MEMORY_PC = W("gui.memory.pc", "This PC has {total} GB, and {free} GB is free now.")
MEMORY_SHORT = W("gui.memory.short", "That may not be enough right now. Close other programs before you play.")
MEMORY_SHORT_HD = W("gui.memory.short_hd", "That may not be enough right now. Close other programs before you play, or "
                    "set HD Graphics to Disabled on the Upscaling tab.")
UPSCALING_TEXTS += (MEMORY_NEED, MEMORY_NEED_HD, MEMORY_PC, MEMORY_SHORT, MEMORY_SHORT_HD)


def pc_memory_gb() -> tuple[float, float] | None:
    """(this PC's memory, the memory free now) in GB; None when Windows does not say."""
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in ("total", "free", "total_page", "free_page", "total_virtual",
                                                    "free_virtual", "free_extended")]
    status = Status()
    status.length = ctypes.sizeof(status)
    try:
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
    except (AttributeError, OSError):
        return None
    return status.total / 2 ** 30, status.free / 2 ** 30


def memory_text(hd_scale: int, memory: tuple[float, float] | None) -> str:
    """The question's lines about memory, for this HD Graphics scale and this PC's (total, free) GB."""
    use, most = MEMORY_USE_GB[hd_scale], MEMORY_MOST_GB[hd_scale]
    lines = [T(MEMORY_NEED_HD, hd=T(dict(PICTURE_HD_CHOICES)[hd_scale]), use=f"{use:.1f}", most=f"{most:.1f}")
             if hd_scale else T(MEMORY_NEED, use=f"{use:.1f}")]
    if memory is not None:
        total, free = memory
        lines.append(T(MEMORY_PC, total=f"{total:.1f}", free=f"{free:.1f}"))
        if free < most + MEMORY_SPARE_GB:
            lines.append(T(MEMORY_SHORT_HD if hd_scale else MEMORY_SHORT))
    return "\n".join(lines)




def load_picture_hd(settings_path: Path | None = None) -> int:
    """The HD Graphics scale the local settings file keeps for this game; 0 (Disabled) for anything else or none."""
    saved = _load_settings_file(settings_path or local_settings_path()).get(PICTURE_HD_SETTING_KEY)
    return patcher.sharp_picture_hd_or_default(saved.get(UPSCALING_GAME) if isinstance(saved, dict) else None)


def save_picture_hd(scale: int, settings_path: Path | None = None) -> None:
    """Keep the HD Graphics scale in the local settings file (every other key, and other games', kept)."""
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    saved = data.get(PICTURE_HD_SETTING_KEY)
    saved = dict(saved) if isinstance(saved, dict) else {}
    saved[UPSCALING_GAME] = patcher.sharp_picture_hd_or_default(scale)
    data[PICTURE_HD_SETTING_KEY] = saved
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# Check logs automatically (the Virtual Villagers Fun Patcher's setting of that name, beside Check Saves & Logs / Repair
# Saves & Logs; on by default): remembered in the local settings file ("check_logs_automatically") and written into
# the game every time it is patched (settings.ini [CheckLogs]; vf1_close_check.py does the check when the game closes).
CHECK_LOGS_LABEL = W("gui.check_logs_label", "Check logs automatically (when the game closes; asks Repair / Not now "
                     "only if something is wrong)")
CHECK_LOGS_ON_STATUS = W("gui.check_logs_on_status",
                         "Check logs automatically: on. From the next time you patch, the game checks the families you "
                         "play when it closes and, only if something is wrong, asks Repair or Not now.")
CHECK_LOGS_OFF_STATUS = W("gui.check_logs_off_status",
                          "Check logs automatically: off. From the next time you patch, nothing is checked or asked when "
                          "the game closes; use Check Saves & Logs and Repair Saves & Logs.")


def load_check_logs_automatically(settings_path: Path | None = None) -> bool:
    """Whether the local settings file keeps Check logs automatically on (on unless it says False)."""
    return _load_settings_file(settings_path or local_settings_path()).get("check_logs_automatically") is not False


def save_check_logs_automatically(on: bool, settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data["check_logs_automatically"] = bool(on)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# More Events' replacement chance (the owner, 2026-12-05: "Slider, 50% in OD"; the same rule as the Virtual Villagers
# patchers'): how often a natural Random Event is one of the added events instead, 0 to 100% in steps of 5, set in
# More Events' Settings... window and kept in the local settings file ("more_events_replace_percent"). Default
# Patches puts it back to 30 (Select All Patches leaves it as it is), Owner's Defaults sets 50.
MORE_EVENTS_ID = "MoreEvents"
MORE_EVENTS_REPLACE_LABEL = W("gui.more_events_replace_label", "Replacement chance")
MORE_EVENTS_SETTINGS_INTRO = W(
    "gui.more_events_settings_intro",
    "How often a natural Random Event is one of the added events instead, of the same kind (a letter for a letter, a "
    "popup for a popup). 0% never, 100% every time one can happen. Events you pick (Pick an Event, Roll the Dice, "
    "Custom Events) are never replaced. Patch again after a change.")
# Filled in where it is shown: T(MORE_EVENTS_SETTINGS_NOTE, default=..., owners_default=...).
MORE_EVENTS_SETTINGS_NOTE = W("gui.more_events_settings_note", "Default {default}%; Owner's Defaults {owners_default}%.")


def load_more_events_replace_percent(settings_path: Path | None = None) -> int:
    """The replacement chance the local settings file keeps ("more_events_replace_percent"), kept to 0..100 on a step
    of 5; the default (30) when missing or not a number."""
    saved = _load_settings_file(settings_path or local_settings_path()).get("more_events_replace_percent")
    return more_events.replace_percent(saved)


def save_more_events_replace_percent(percent: int, settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data["more_events_replace_percent"] = more_events.replace_percent(percent)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# Custom Events' own switch, in its Settings... window: on by default, as the Virtual Villagers patcher's "Install my
# player events when patching"; kept in the local settings file ("custom_events_natural"). Works while More Events is on.
CUSTOM_EVENTS_NATURAL = W("gui.custom_events_natural", "My custom events also come by themselves")
CUSTOM_EVENTS_NATURAL_NOTE = W(
    "gui.custom_events_natural_note",
    "More Events then draws from its own events and the ones in this folder; an event with a bigger draw weight comes "
    "more often. Events written in the game, and events with \"Natural: no\", come only when you pick them. An event "
    "that lowers health, sets the food to 0 or changes a family member or the family for good, or that sets health to 0 "
    "(a death), can then come up without asking \"at your own risk\" first; \"Natural: no\" in its file keeps it out. Patch again after a change.")
NEEDS_MORE_EVENTS = W("gui.needs_more_events", "Needs More Events.")


def load_custom_events_natural(settings_path: Path | None = None) -> bool:
    return _load_settings_file(settings_path or local_settings_path()).get("custom_events_natural") is not False


def save_custom_events_natural(on: bool, settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _load_settings_file(path)
    data["custom_events_natural"] = bool(on)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def build_apply_namespace(
    *,
    game_dir: str,
    manifest: str,
    backup_dir: str | None = None,
    log: str | None = None,
    output_dir: str | None = None,
    output_parent_dir: str | None = None,
    dry_run: bool = False,
    settings: dict[str, patcher.PatchSetting] | None = None,
    selected_settings: set[str] | None = None,
    skin_tone_preference: int | None = None,
    skin_tone_random_inheritance: int | None = None,
    skin_tone_twins: tuple[int, int, int] | None = None,
    slider_values: dict[str, int | float] | None = None,
    content_filters: set[str] | None = None,
    sharp_picture_fit: str | None = None,
    sharp_picture_style: str | None = None,
    sharp_picture_strength: int | None = None,
    sharp_picture_hd: int | None = None,
    check_logs_automatically: bool | None = None,
    more_events_replace_percent: int | None = None,
    custom_events_natural: bool | None = None,
) -> Namespace:
    settings = settings or {}
    selected_settings = selected_settings or set()
    unknown = sorted(selected_settings - set(settings))
    if unknown:
        raise patcher.PatchError(f"Unknown selected setting(s): {', '.join(unknown)}")
    game = optional_path(game_dir)
    output = optional_path(output_dir)
    if not game and not output:
        raise patcher.PatchError(
            "Choose your vanilla Virtual Families folder, or an existing modded output folder to reconfigure.")
    # The Difficulty Sliders' numbers (by key; vf1_sliders.py): every one is written, so the modded folder's
    # settings.ini always holds what the window shows.
    numbers = {s.key: sliders.saved_value(s, (slider_values or {}).get(s.key)) for s in sliders.SLIDERS}
    return Namespace(
        **numbers,
        game_dir=game,
        manifest=required_path(manifest, "Patch manifest"),
        output_dir=output,
        output_parent_dir=optional_path(output_parent_dir),
        backup_dir=optional_path(backup_dir),
        log=optional_path(log),
        dry_run=bool(dry_run),
        enable=sorted(selected_settings) or None,
        # The Content Filters ticked in their Settings window (every run writes them, so the modded folder's
        # settings.ini always holds what the window shows); None keeps what the folder already holds.
        content_filters=None if content_filters is None else [f for f in custom_events.FILTER_IDS
                                                              if f in content_filters],
        custom_events_dir=None,
        disable=None,
        enable_all=False,
        disable_all=True,
        exe_name=None,
        dll=None,
        progress_callback=None,
        skin_tone_preference=skin_tone_preference,
        skin_tone_random_inheritance=skin_tone_random_inheritance,
        # Twins and triplets' three weights (Same tone, Each inherits, Each random); None keeps what the folder holds.
        skin_tone_twins=None if skin_tone_twins is None else tuple(int(v) for v in skin_tone_twins),
        # Sharp Full Screen Picture (AI 4K Filter)'s fit: bars or stretch; None keeps what the folder already holds.
        sharp_picture_fit=sharp_picture_fit,
        # The Upscaling tab's style (Sharp Picture.ini, only while the patch is on); None keeps what the folder holds.
        sharp_picture_style=sharp_picture_style,
        # The AI 4K Filter's Strength (0..100, steps of 5); None keeps what the folder holds.
        sharp_picture_strength=None if sharp_picture_strength is None
        else picture_styles.strength_or_default(sharp_picture_strength),
        # HD Graphics: 0 Disabled, 2 or 4 (Sharp Picture.ini HDScale=, with the art); None keeps what the folder holds.
        sharp_picture_hd=None if sharp_picture_hd is None else patcher.sharp_picture_hd_or_default(sharp_picture_hd),
        # Check logs automatically: "on" / "off"; None keeps what the folder already holds (on when it holds nothing).
        check_logs_automatically=(None if check_logs_automatically is None
                                  else "on" if check_logs_automatically else "off"),
        # More Events' replacement chance (0..100, steps of 5); None keeps what the folder already holds.
        more_events_replace_percent=None if more_events_replace_percent is None
        else more_events.replace_percent(more_events_replace_percent),
        # My custom events also come by themselves: "on" / "off"; None keeps what the folder already holds.
        custom_events_natural=(None if custom_events_natural is None else "on" if custom_events_natural else "off"),
    )


def setting_closure_maps(settings: dict[str, patcher.PatchSetting]) -> dict[str, frozenset[str]]:
    """Transitive prerequisites for a loaded manifest (empty if the manifest is inconsistent)."""
    try:
        return patcher.setting_prerequisites(settings)
    except patcher.PatchError:
        return {}


def build_restore_namespace(*, backup_dir: str, game_dir: str | None = None, log: str | None = None) -> Namespace:
    return Namespace(
        backup_dir=required_path(backup_dir, "Backup directory"),
        game_dir=optional_path(game_dir),
        log=optional_path(log),
        force_game_dir=False,
    )


def restore_destination_text(backup_dir: str) -> str:
    """' (<folder>)' naming where a backup restores to, or '' if the backup cannot be read."""
    try:
        recorded = patcher.read_json(Path(backup_dir) / patcher.BACKUP_MANIFEST).get("game_dir")
    except (patcher.PatchError, OSError, ValueError, AttributeError):
        return ""
    return f" ({recorded})" if recorded else ""


def success_file_lines(summary: dict[str, object]) -> list[str]:
    """The Modified file log shown after a successful run."""
    lines = []
    for row in summary.get("written_files", []) or []:
        if isinstance(row, dict):
            action = row.get("action") if "action" in row else T("gui.file_written", "written")
            lines.append(f"- {row.get('file_path')} ({action})")
    for rel in summary.get("removed_files", []) or []:
        lines.append(T("gui.file_removed", "- {file} (removed)", file=rel))
    for rel in summary.get("unchanged_files", []) or []:
        lines.append(T("gui.file_unchanged", "- {file} (already up to date)", file=rel))
    copied = summary.get("vanilla_files_copied") or 0
    if copied:
        lines.append(T("gui.files_copied", "- {count} unchanged game file(s) copied from the vanilla folder",
                       count=copied))
    return lines or [T("gui.none", "(none)")]


#  The patcher's windows, as the Virtual Villagers Fun Patcher's (src/vv_fun_patcher_gui.py): every window gets
#  Minimize and Maximize, and a dialog holds the patcher the Windows way -- every other window of the patcher is
#  disabled while it is open -- instead of with a Tk grab, which would stop the dialog from being minimized.


def _window_buttons(event) -> None:
    """Every window the patcher opens gets Minimize and Maximize.  Windows draws a window kept above its parent
    (transient) without them, so they are put back on its frame."""
    window = event.widget
    if not isinstance(window, tk.Toplevel) or sys.platform != "win32" or getattr(window, "_vf_buttons", False):
        return
    window._vf_buttons = True                   # once per window: changing the frame maps it again

    def add() -> None:
        try:
            if window.overrideredirect():
                return
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = user32.GetAncestor(window.winfo_id(), 2)            # the window's own frame (GA_ROOT)
            if not hwnd:
                return
            style = user32.GetWindowLongW(hwnd, -16)                  # GWL_STYLE
            wanted = style | 0x00020000 | 0x00010000                  # WS_MINIMIZEBOX | WS_MAXIMIZEBOX
            if wanted != style:
                user32.SetWindowLongW(hwnd, -16, wanted)
                user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
            owner = getattr(window, "_vf_owner", None)
            if getattr(window, "_vf_disabled", None) is not None and owner is not None and owner.winfo_exists():
                _owned_by(window, owner)        # Tk drops the owner when the transient is cleared
        except (tk.TclError, OSError, AttributeError):
            pass                                # a window without its buttons is still a window
    # Tk ignores Minimize on a window kept above another (transient), so to Tk the patcher's windows are
    # ordinary ones; _hold makes a dialog's window its owner's in Windows' own terms, which keeps it above.
    try:
        master = window.transient()
        if master:
            window._vf_owner = window.nametowidget(str(master)).winfo_toplevel()
            window.wm_transient("")
            window.update_idletasks()
            if getattr(window, "_vf_disabled", None) is not None:
                _owned_by(window, window._vf_owner)
            else:
                _follow_owner(window, window._vf_owner)
    except (tk.TclError, KeyError, OSError, AttributeError):
        pass
    # Cancelled if the window closes first: an after() left on a closed window runs a command Tk has already deleted,
    # a Tcl background error ("invalid command name ...add").
    jobs = [window.after_idle(add), window.after(150, add), window.after(600, add)]

    def closed(event) -> None:
        if event.widget is not window:
            return                              # one of its widgets, not the window
        while jobs:
            with contextlib.suppress(tk.TclError):
                window.after_cancel(jobs.pop())
    window.bind("<Destroy>", closed, add="+")


_TK_GRAB_SET, _TK_GRAB_RELEASE = tk.Misc.grab_set, tk.Misc.grab_release


def _app_windows(widget) -> list:
    """The patcher's own windows: the main one and every Toplevel under it."""
    root = widget._root()
    out = [root]
    todo = list(root.winfo_children())
    while todo:
        w = todo.pop()
        if isinstance(w, tk.Toplevel):
            out.append(w)
        todo.extend(w.winfo_children())
    return out


def _follow_owner(window, owner) -> None:
    """A window kept above another but not holding it (How to Use) hides when that window is minimized and comes
    back with it, without being owned in Windows' terms (which would take its own Minimize away)."""
    def hidden(event) -> None:
        if event.widget is not owner:
            return
        try:
            if owner.state() == "iconic" and window.winfo_exists() and window.state() == "normal":
                window.withdraw()
                window._vf_followed = True
        except tk.TclError:
            pass

    def shown(event) -> None:
        if event.widget is not owner:
            return
        try:
            if getattr(window, "_vf_followed", False) and window.winfo_exists():
                window._vf_followed = False
                window.deiconify()
        except tk.TclError:
            pass

    bound = [(owner, "<Unmap>", owner.bind("<Unmap>", hidden, add="+")),
             (owner, "<Map>", owner.bind("<Map>", shown, add="+"))]

    def gone(event) -> None:
        if event.widget is window:
            for widget, sequence, funcid in bound:
                _unbind_one(widget, sequence, funcid)

    window.bind("<Destroy>", gone, add="+")


def _owned_by(top, owner) -> None:
    """Make `owner` the dialog's owner in Windows' own terms: Windows keeps the dialog above it and hides and
    shows it with its owner, while Tk, which ignores Minimize on its transients, still lets it minimize."""
    import ctypes
    user32 = ctypes.windll.user32
    user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    top.update_idletasks()
    hwnd = user32.GetAncestor(top.winfo_id(), 2)
    owner_hwnd = user32.GetAncestor(owner.winfo_id(), 2)
    if hwnd and owner_hwnd:
        user32.SetWindowLongPtrW(hwnd, -8, owner_hwnd)              # GWLP_HWNDPARENT: the owner


def _hold_windows(self) -> None:
    """grab_set for a dialog the way Windows holds windows (Tk refuses to minimize anything while a Tk grab is in
    effect): every other window of the patcher is disabled, as Tk's grab blocked them all, each counting the
    dialogs holding it and enabled again when the last one goes."""
    top = self.winfo_toplevel()
    if top is top._root() or top.master is None:
        return _TK_GRAB_SET(self)
    if getattr(top, "_vf_disabled", None) is not None:
        return None                             # already holding (taken back after a "Please wait")
    owner = top.master.winfo_toplevel()
    disabled = []
    for w in _app_windows(top):
        if w is top:
            continue
        try:
            if not w.winfo_exists():
                continue
            w._vf_held = getattr(w, "_vf_held", 0) + 1
            w.wm_attributes("-disabled", True)
            disabled.append(w)
        except tk.TclError:
            pass
    top._vf_disabled = disabled
    top._vf_bindings = []
    if getattr(top, "_vf_owner", None) is None:
        top._vf_owner = owner                   # _window_buttons keeps it owned as it settles
    try:
        _owned_by(top, owner)
    except (OSError, AttributeError, tk.TclError):
        pass
    top._vf_bindings.append((top, "<Destroy>", top.bind(
        "<Destroy>", lambda e: _let_go(top) if e.widget is top else None, add="+")))
    _minimize_together(top, owner)
    return None                                 # focus is left as it is, as Tk's grab left it


def _unbind_one(widget, sequence: str, funcid: str) -> None:
    """Remove one binding: `unbind(sequence, funcid)` removes them all on older Pythons."""
    try:
        script = widget.tk.call("bind", widget._w, sequence)
        kept = "\n".join(line for line in str(script).split("\n") if funcid not in line)
        widget.tk.call("bind", widget._w, sequence, kept)
        widget.deletecommand(funcid)
    except tk.TclError:
        pass


def _let_go(top) -> None:
    disabled = getattr(top, "_vf_disabled", None)
    if disabled is None:
        return
    top._vf_disabled = None
    for widget, sequence, funcid in getattr(top, "_vf_bindings", []):
        if widget is not top:                   # the dialog's own go with it
            _unbind_one(widget, sequence, funcid)
    top._vf_bindings = []
    for w in disabled:
        try:
            w._vf_held = max(0, getattr(w, "_vf_held", 1) - 1)
            if not w._vf_held and w.winfo_exists():
                w.wm_attributes("-disabled", False)
        except tk.TclError:
            pass
    try:
        owner = top.master.winfo_toplevel()
        if owner.winfo_exists():
            if owner.state() == "iconic":
                owner.deiconify()
            owner.lift()
    except tk.TclError:
        pass


def _release_windows(self) -> None:
    top = self.winfo_toplevel()
    if getattr(top, "_vf_disabled", None) is not None:
        _let_go(top)
    else:
        _TK_GRAB_RELEASE(self)


def _minimize_together(top, owner) -> None:
    """A held dialog minimized minimizes its owner (so no disabled window is left on screen), and the owner
    restored brings the dialog back."""
    def unmapped(event) -> None:
        if event.widget is not top:
            return
        try:
            if top.state() == "iconic" and owner.state() != "iconic":
                owner.iconify()
        except tk.TclError:
            pass

    def mapped(event) -> None:
        if event.widget is not owner:
            return
        try:
            if getattr(top, "_vf_disabled", None) is not None and top.winfo_exists() and top.state() == "iconic":
                top.deiconify()
                top.lift()
        except tk.TclError:
            pass

    top._vf_bindings.append((top, "<Unmap>", top.bind("<Unmap>", unmapped, add="+")))
    top._vf_bindings.append((owner, "<Map>", owner.bind("<Map>", mapped, add="+")))


def install_window_behaviour(root: tk.Misc) -> None:
    """Minimize and Maximize on every window, and dialogs that hold the patcher the Windows way."""
    root.bind_class("Toplevel", "<Map>", _window_buttons, add="+")
    if sys.platform == "win32":
        tk.Misc.grab_set, tk.Misc.grab_release = _hold_windows, _release_windows


# The Last Names window's row of someone with no last name yet (the Virtual Villagers patcher's highlight).
NO_LAST_NAME_BACKGROUND = "#fff2a8"


class RouterLines(logging.Handler):
    """The save-folder router's lines (vf1_save_layout.LOG: a writer wrote a file in the older place because a link
    is on the way to the save's own place, vf1_save_layout.log_written) in the Run Log of the window built last, in
    English as every log line. Only the main thread changes the Run Log: a line logged on another thread (a tool run
    behind the "Please wait" window, _run_with_wait) waits here until the next Run Log line."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.window = None
        self.waiting: queue.SimpleQueue[str] = queue.SimpleQueue()

    def emit(self, record: logging.LogRecord) -> None:
        self.waiting.put(self.format(record) + "\n")
        if self.window is not None and threading.current_thread() is threading.main_thread():
            with contextlib.suppress(tk.TclError):              # the window was closed meanwhile
                self.window._append_log("")

    def take(self) -> str:
        """Every line waiting, in order, as one text ('' when none)."""
        lines = []
        with contextlib.suppress(queue.Empty):
            while True:
                lines.append(self.waiting.get_nowait())
        return "".join(lines)


ROUTER_LINES = RouterLines()


def show_router_lines(window) -> None:
    """From now on the router's lines go to ``window``'s Run Log (its _append_log). A line still waiting for an earlier
    window (closed, or another test's) is dropped: it is never shown in this one's Run Log."""
    if ROUTER_LINES.window is not window:
        ROUTER_LINES.take()
    ROUTER_LINES.window = window
    if ROUTER_LINES not in vf1_save_layout.LOG.handlers:
        vf1_save_layout.LOG.addHandler(ROUTER_LINES)


def stop_router_lines(window) -> None:
    """``window``'s Run Log is gone (its <Destroy>): when the router's lines go to it, they stop, the handler is
    taken off the router's logger and a line still waiting is dropped. Another window's lines are left alone."""
    if ROUTER_LINES.window is window:
        ROUTER_LINES.window = None
        vf1_save_layout.LOG.removeHandler(ROUTER_LINES)
        ROUTER_LINES.take()


# How often the main thread pumps the event loop while a worker runs.
WAIT_POLL_SECONDS = 0.03
# How often the main thread looks for what a patching run's worker thread handed it (_drain_worker_inbox).
WORKER_POLL_MS = 50
# Game Speed's Normal: the paused time is never aged in, but the game catches up the real time from the change to the
# next time it runs (time away, up to 24 hours: vf1_game_mechanics), as for any family saved at Normal.
UNPAUSE_WARNING = W("gui.unpause_warning",
                    "Set to Normal, the next time you play this family the game will catch up the time from now until "
                   "then, as when you quit without pausing (up to 24 hours of it). Family members may age, have "
                   "babies or die in that time.\n\n")
BACKUP_SPEED_INTRO = W("gui.backup_speed_intro",
                       "Sets the game speed of the save you choose in the backup you choose, exactly as the game's own "
                      "Pause and Unpause set it. Only the backup's copies change; your own saves do not. A backup "
                      "set to Normal catches up on the time since you set it when you restore it and play (up to 24 "
                      "hours of it). Slow and Fast are not offered: the game never keeps them in a save.")
# How long to keep retrying the modal grab before giving up loudly.
GRAB_TIMEOUT_SECONDS = 2.0


SETTINGS_ROW_MAX_HEIGHT = 4000  # px: the tallest one row may be, far below Windows' 32,767 px window limit


@dataclass
class SettingsRow:
    """One row of the Patch Settings page: a category heading, a warning, the difficulty presets line or a patch
    (``setting_id`` set). ``category`` is the category key, so a search box can filter rows by setting or category."""
    widget: tk.Widget
    item: int
    kind: str
    setting_id: str | None = None
    category: str | None = None
    pady: tuple[int, int] = (0, 0)
    stretch: bool = True
    visible: bool = True


class SettingsRowStack:
    """The Patch Settings page with no height limit: every row is its own small window on the canvas, stacked top to
    bottom by its own height, instead of one frame holding every row. A Tk frame (a Windows window) taller than
    32,767 px paints blank, so one frame for every row put a ceiling on how many patches the page could hold; the
    canvas's own coordinates have no such ceiling, and Tk maps only the rows in view (each row is a few hundred px at
    most), so any number of rows fits. ``set_filter`` hides rows that do not match without rebuilding them."""

    def __init__(self, canvas: tk.Canvas) -> None:
        self.canvas = canvas
        self.rows: list[SettingsRow] = []
        self.width = 1
        self._pending: str | None = None
        self.content_height = 0

    def add(self, widget: tk.Widget, *, kind: str = "row", setting_id: str | None = None,
            category: str | None = None, pady: tuple[int, int] = (0, 0), stretch: bool = True) -> SettingsRow:
        item = self.canvas.create_window(0, 0, window=widget, anchor="nw")
        if stretch:
            self.canvas.itemconfigure(item, width=self.width)
        row = SettingsRow(widget, item, kind, setting_id, category, pady, stretch)
        self.rows.append(row)
        widget.bind("<Configure>", lambda _event: self.schedule_layout(), add="+")
        self.schedule_layout()
        return row

    def clear(self) -> None:
        for row in self.rows:
            self.canvas.delete(row.item)
            with contextlib.suppress(tk.TclError):
                row.widget.destroy()
        self.rows = []
        self.layout()
        self.canvas.yview_moveto(0)

    def set_width(self, width: int) -> None:
        self.width = max(1, int(width))
        for row in self.rows:
            if row.stretch:
                self.canvas.itemconfigure(row.item, width=self.width)
        self.schedule_layout()

    def set_filter(self, keep=None) -> None:
        """Show only the rows ``keep(row)`` accepts (None shows every row)."""
        for row in self.rows:
            row.visible = True if keep is None else bool(keep(row))
        self.layout()
        self.canvas.yview_moveto(0)

    def schedule_layout(self) -> None:
        if self._pending is None:
            with contextlib.suppress(tk.TclError):
                self._pending = idle_until_destroyed(self.canvas, self.layout)

    def layout(self) -> None:
        self._pending = None
        try:
            if not self.canvas.winfo_exists():
                return
        except tk.TclError:
            return
        y = 0
        for row in self.rows:
            if not row.visible:
                self.canvas.itemconfigure(row.item, state="hidden")
                continue
            y += row.pady[0]
            self.canvas.itemconfigure(row.item, state="normal")
            self.canvas.coords(row.item, 0, y)
            with contextlib.suppress(tk.TclError):
                y += row.widget.winfo_reqheight()
            y += row.pady[1]
        self.content_height = y
        self.canvas.configure(scrollregion=(0, 0, self.width, max(1, y)))


class WaitWindow(tk.Toplevel):
    """A modal wait popup with a moving progress bar.

    Copying the game and patching runs on a worker thread; this keeps the
    window painting so Windows never relabels it "(Not Responding)".
    """

    def __init__(self, parent: tk.Misc, title: str, message: str, modal: bool = True) -> None:
        super().__init__(parent)
        self._modal = modal
        self.title(title)
        # The X does nothing on purpose: the work cannot be cancelled part way
        # without leaving a half-copied game folder behind.
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        # Both scroll bars, always shown, and resizable (the owner, 2026-12-12: every window).
        frame = scroll_both.scroll_window(self, padding=28)
        ttk.Label(frame, text=message, justify="center").pack()
        self._bar = ttk.Progressbar(frame, mode="indeterminate", length=300)
        self._bar.pack(pady=(18, 0))
        self._bar.start(12)
        if modal:
            self.transient(parent)
        self._center(parent)
        if modal:
            self._take_grab()
        with contextlib.suppress(tk.TclError):
            self.update()

    def _center(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        width, height = self.winfo_width(), self.winfo_height()
        try:
            viewable = bool(parent.winfo_viewable())
        except tk.TclError:
            viewable = False
        if viewable:
            # Not clamped: on a monitor left of or above the primary one these
            # coordinates are legitimately negative.
            x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        else:
            x = max(0, (self.winfo_screenwidth() - width) // 2)
            y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"+{x}+{y}")

    def _take_grab(self) -> None:
        """Grab input, retrying until the window manager has mapped us.

        The grab is what stops a second click starting a second worker
        against the same output folder, so a failed grab raises.
        """
        deadline = time.monotonic() + GRAB_TIMEOUT_SECONDS
        while True:
            try:
                self.grab_set()
                return
            except tk.TclError:
                if time.monotonic() >= deadline:
                    raise
                with contextlib.suppress(tk.TclError):
                    self.update()
                time.sleep(WAIT_POLL_SECONDS)

    def close(self) -> None:
        with contextlib.suppress(tk.TclError):
            self._bar.stop()
        if self._modal:
            with contextlib.suppress(tk.TclError):
                self.grab_release()
        with contextlib.suppress(tk.TclError):
            self.destroy()


def copy_prompt_text(source_name: str | None, source: int, target: int, new_name: str, folder: Path,
                     replaced: bool = False, old_name: str | None = None) -> str:
    """Copy Player Slot's question (the wording every patcher shares, the owner 2026-11-01): for a target that holds
    a family (``replaced``) it names that family and says it will be replaced; otherwise it says the slot is empty."""
    source_text = source_name or T("gui.no_name", "(no name)")
    old_text = old_name or T("gui.unreadable", "(unreadable)")
    if replaced:
        return T("gui.copy_prompt_replace",
                 "Save {target} holds the {old} family. It will be replaced by a copy of {source_name} "
                 "(Save {source}), named {new_name}. The whole save folder ({folder}) is backed up first, and "
                 "{old}'s files are kept in Backups\\<date> Replaced Save {target}. Replace it?",
                 target=target, old=old_text, source_name=source_text, source=source, new_name=new_name,
                 folder=folder)
    return T("gui.copy_prompt_empty",
             "Save {target} is empty. It will get a copy of {source_name} (Save {source}), named {new_name}. The "
             "whole save folder ({folder}) is backed up first. Copy it?",
             target=target, source_name=source_text, source=source, new_name=new_name, folder=folder)


# Move and Delete (the Virtual Villagers patcher's Copy Player Slot window, src/vv_copy_slot_window.py, in the words
# every patcher shares; "family" where it says "village").
SLOT_FILES_WORDS = W("gui.slot_files_words",
                     "its save, the game's older copies of it, its Family History log, Family Tree files, Children, "
                    "Outfits, Names and Slot files")


def move_replace_text(folder: Path, source_name: str, source: int, target: int, old_name: str) -> str:
    """The question for a move into a slot that holds a family."""
    return T("gui.move_replace",
             "Save {target} holds the {old_name} family. It will be replaced by {source_name}, moved from Save "
             "{source} with all its files. The whole save folder ({folder}) is backed up first, and {old_name}'s "
             "files are kept in Backups\\<date> {replaced} {target}. Replace it?",
             target=target, old_name=old_name, source_name=source_name, source=source, folder=folder,
             replaced=move_slot.REPLACED)


def move_prompt_text(folder: Path, plan: move_slot.Plan) -> str:
    """The move's own question, above the list of every file."""
    text = T("gui.move_prompt",
             "{name} will move from Save {source} to Save {target}, keeping its name, with "
             "{files_words}. Save {source} will be empty. The whole save folder ({folder}) is backed up "
             "first.",
             name=plan.name, source=plan.source, target=plan.target, files_words=T(SLOT_FILES_WORDS), folder=folder)
    if plan.removals:
        if plan.overwritten is None:
            text += " " + T("gui.move_prompt_leftovers",
                            "Leftover files from an earlier family in Save {target} are kept in Backups\\<date> "
                            "{replaced} {target}.", target=plan.target, replaced=move_slot.REPLACED)
        else:
            text += " " + T("gui.move_prompt_set_aside",
                            "The files in Save {target} are kept in Backups\\<date> {replaced} {target}.",
                            target=plan.target, replaced=move_slot.REPLACED)
    if plan.moved_record is not None:
        text += " " + T("gui.move_prompt_record",
                        "Its Family History log gets a Family Moved record (moved from Save {source} to Save "
                        "{target}).", source=plan.source, target=plan.target)
    return text + "\n\n" + T("gui.move_prompt_list", "Everything that will change ({count} file(s) moved):",
                             count=len(plan.moves))


def move_preview_lines(plan: move_slot.Plan) -> list[str]:
    """The list under the move's question: each file moved (old -> new), then each file set aside."""
    return plan.preview() + [T("gui.move_kept_in", "Kept in Backups\\<date> {replaced} {target}:  {path}", target=plan.target,
                               replaced=move_slot.REPLACED, path=path) for path in plan.removals]


def backups_words(backups: int, asides: int) -> str:
    """What else of the slot a delete sends to the Recycle Bin, said plainly so nothing surprises the player (the
    end-to-end check, 2026-11-27): the slot's copies inside earlier backups -- whatever family the slot held when each
    was made -- and the files a copy or move set aside, a move's undo copy among them."""
    parts = []
    if backups:
        parts.append(T("gui.delete_backups_words",
                       "this slot's copies inside {count} earlier backup(s) of the save folder, even a backup made "
                       "when the slot held an older family, and a move's \"Before Move\" backup", count=backups))
    if asides:
        parts.append(T("gui.delete_asides_words",
                       "{count} folder(s) of files a copy or a move set aside from this slot (Backups\\<date> "
                       "Replaced Save ...), a move's undo copy", count=asides))
    if not parts:
        return ""
    if len(parts) == 2:
        return " " + T("gui.delete_same_goes_both", "The same goes for {first} and {second}.",
                       first=parts[0], second=parts[1])
    return " " + T("gui.delete_same_goes", "The same goes for {what}.", what=parts[0])


def delete_prompt_text(folder: Path, plan: delete_slot.Plan) -> str:
    """The delete's question above the list of every file."""
    if plan.name is not None:
        family = plan.name or T("gui.no_name", "(no name)")
    elif lp.long_path(rename_family.save_path(Path(folder), plan.slot)).is_file():
        family = T("gui.delete_unreadable_save", "an unreadable save")
    else:
        family = T("gui.delete_leftover_files", "no family, leftover files")
    text = (T("gui.delete_prompt", "Every file of Save {slot} ({family}) goes to the Recycle Bin: {files_words}.",
              slot=plan.slot, family=family, files_words=T(SLOT_FILES_WORDS))
            + backups_words(plan.backups, plan.asides))
    text += " " + T("gui.delete_prompt_rest",
                    "Pictures stay where they are. Other slots are not touched. No new backup is made: anything can "
                    "be put back from the Recycle Bin. ({folder})", folder=folder)
    return text + "\n\n" + T("gui.delete_prompt_count", "{files} file(s) to the Recycle Bin, {pictures} picture(s) kept:",
                             files=len(plan.files), pictures=len(plan.pictures))


def delete_final_text(plan: delete_slot.Plan) -> str:
    """The second, explicit question, naming the family."""
    family = plan.name or T("gui.delete_the_files", "the files")
    return T("gui.delete_final",
             "Delete {family} from Save {slot}? Its {count} file(s), in this save folder and in its "
             "backups, go to the Recycle Bin. Delete it?", family=family, slot=plan.slot, count=len(plan.files))


def _who(info) -> str:
    """A family's name for Check Saves & Logs / Repair Saves & Logs (a save this tool cannot read has none)."""
    return info.name if info.name is not None else T("gui.save_n", "Save {slot}", slot=info.slot)


def _has_save(folder: Path, info) -> bool:
    """Check Saves & Logs / Repair Saves & Logs: the slot has a save file (whatever is wrong with it)."""
    return lp.long_path(rename_family.save_path(folder, info.slot)).is_file()


class VF1PatcherGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root._vf1_run_log = self._append_log      # reconcile_view.RUN_LOG: a report refused for a link
        install_window_behaviour(root)
        self.root.title(T(APP_DISPLAY_NAME))
        # 960 tall: at 820 the patch list was squeezed to about one row (the page asks for more than it had)
        self.root.geometry("920x960")
        self.root.minsize(760, 560)

        self.game_dir_var = tk.StringVar()
        self.manifest_var = tk.StringVar()
        self.backup_dir_var = tk.StringVar()
        self.output_parent_dir_var = tk.StringVar()
        self.output_dir_var = tk.StringVar()
        self.log_path_var = tk.StringVar()
        self.restore_backup_var = tk.StringVar()
        self.restore_log_var = tk.StringVar()
        self.status_var = tk.StringVar(
            value=T("gui.status_start", "Choose a vanilla Virtual Families folder, or choose an existing modded output "
                    "folder, plus a patch manifest."))
        self.version_var = tk.StringVar(value=T("gui.version_not_loaded", "Version: not loaded"))
        self.saves_found_var = tk.StringVar(value="")
        self.help_keys: set[str] = set()
        self._help_windows: dict[str, tk.Toplevel] = {}
        self._help_titles: dict[str, str] = {}          # a patch's guide key -> its name in the window
        # Skin Tones' Preferred skin tone (written to settings.ini [SkinTones] by Enable/Disable Patches)
        self._skin_tone_labels = self._skin_tone_choices()      # the drop-down's words as they were last filled in
        self.skin_tone_preference_var = tk.StringVar(value=self._skin_tone_labels[0])
        self.skin_tone_random_on_var = tk.BooleanVar(value=False)       # [SkinTones] RandomInheritance, 0 = off
        self.skin_tone_random_var = tk.IntVar(value=SKIN_TONE_RANDOM_START)
        # [SkinTones] TwinsSame / TwinsInherit / TwinsRandom, 0..100 each
        self.skin_tone_twins_vars = [tk.IntVar(value=v) for v in patcher.SKIN_TONE_TWINS_DEFAULT]
        self._skin_tone_folder: str | None = None       # the output folder the drop-down's tone was read from
        self.output_dir_var.trace_add("write", self._load_skin_tone_preference)
        # vf1last.dll's note of a fresh file it could not make is read where the patched copies keep it
        self.output_dir_var.trace_add("write", self._remember_dll_folders)
        self.game_dir_var.trace_add("write", self._remember_dll_folders)
        self._skin_tone_window: tk.Toplevel | None = None
        self._skin_preview: dict[str, object] = {}

        self.settings: dict[str, patcher.PatchSetting] = {}
        self.setting_vars: dict[str, tk.BooleanVar] = {}
        # The Difficulty Sliders' numbers (one per slider, by key), kept in the local settings file.
        self.slider_vars: dict[str, tk.DoubleVar] = {}
        self._slider_windows: dict[str, tk.Toplevel] = {}
        # The Difficulty Sliders page (open_difficulty_sliders), and every slider shown in it or in a row's Settings...
        # window: (setting id, track, box, note), grayed with the note while its patch is not ticked.
        self._difficulty_sliders_window: tk.Toplevel | None = None
        self._difficulty_slider_rows: list[tuple[str, tk.Scale, ttk.Entry, ttk.Label]] = []
        # The Run Log's Difficulty Sliders lines (_slider_changed): the numbers it last gave, and the wait before the
        # next line.
        self._slider_logged: dict[str, int | float] = {}
        self._slider_log_job: str | None = None
        self.setting_prerequisites: dict[str, frozenset[str]] = {}
        self._syncing_settings = False
        self.description_widgets: list[tk.Text] = []
        self.loaded_manifest_path: str | None = None
        self.loaded_manifest_data: dict[str, object] | None = None
        self.last_auto_output_dir = ""
        self.busy_controls: list[tk.Widget] = []
        self.window_icon_image: tk.PhotoImage | None = None
        self.title_icon_image: tk.PhotoImage | None = None
        self._work_wait: WaitWindow | None = None
        self._work_wait_previous_close = None

        self._load_saved_paths()
        self._load_slider_values()
        # The Upscaling tab: Picture size ("off" or "stretch"), the style and the Strength, each saved at once.
        self.upscaling_fit_var = tk.StringVar(master=self.root, value=load_upscaling_fit())
        # What the Picture size buttons show: the choice, but Off while Stretch to Screen needs an unticked patch.
        self.upscaling_fit_shown_var = tk.StringVar(master=self.root, value=self.upscaling_fit_var.get())
        self.sharp_picture_style_var = tk.StringVar(master=self.root, value=load_sharp_picture_style())
        self.sharp_picture_strength_var = tk.IntVar(master=self.root, value=load_sharp_picture_strength())
        # saved at once whenever it changes (the slider, the presets)
        self.sharp_picture_strength_var.trace_add("write", lambda *_args: self._save_sharp_picture_strength())
        self.picture_hd_var = tk.IntVar(master=self.root, value=load_picture_hd())
        self.picture_hd_var.trace_add("write", lambda *_args: self._save_picture_hd())
        self.check_logs_var = tk.BooleanVar(master=self.root, value=load_check_logs_automatically())
        # More Events' replacement chance (0..100, steps of 5), kept in the local settings file.
        self.more_events_replace_var = tk.IntVar(master=self.root, value=load_more_events_replace_percent())
        self.custom_natural_var = tk.BooleanVar(master=self.root, value=load_custom_events_natural())
        self.custom_natural_var.trace_add("write", lambda *_args: self._save_custom_natural())
        saved_filters = load_content_filter_settings()
        self.content_filter_vars = {f: tk.BooleanVar(master=self.root, value=f in saved_filters)
                                    for f in custom_events.FILTER_IDS}
        self._load_icons()
        self._build_styles()
        self._build_layout()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _asset_path_candidates(self, name: str) -> list[Path]:
        script_dir = Path(__file__).resolve().parent
        return [script_dir / name, script_dir / "assets" / name]

    def _load_icons(self) -> None:
        for path in self._asset_path_candidates(PATCHER_ICON_ICO):
            if path.is_file():
                try:
                    self.root.iconbitmap(str(path))
                    break
                except tk.TclError:
                    pass
        for path in self._asset_path_candidates(PATCHER_ICON_PNG):
            if path.is_file():
                try:
                    self.window_icon_image = tk.PhotoImage(file=str(path))
                    self.root.iconphoto(True, self.window_icon_image)
                    # Beside the title at its own size (the icon's 8-bit 64x64 frame), never scaled.
                    self.title_icon_image = self.window_icon_image
                    break
                except tk.TclError:
                    pass

    def _load_saved_paths(self) -> None:
        import vf1_save_folder
        vf1_save_folder.remember_roots(load_save_roots())   # the save tools look in the picked save roots too
        saved = load_saved_paths()
        self.game_dir_var.set(saved.get("vanilla_game_dir") or guess_game_dir())
        if saved.get("modded_output_dir"):
            self.output_dir_var.set(saved["modded_output_dir"])
        if saved.get("modded_output_parent_dir"):
            self.output_parent_dir_var.set(saved["modded_output_parent_dir"])

    def _build_styles(self) -> None:
        style = ttk.Style()
        style.configure("Title.TLabel", font=("", 15, "bold"))
        style.configure("Section.TLabelframe.Label", font=("", 10, "bold"))
        style.configure("Muted.TLabel", foreground="#555555")
        style.configure("Status.TLabel", foreground="#333333")
        # A patch row's "?" and Settings... buttons: no padding above or below the words, so the rows stay short
        # (the settings page's height guard, with the Settings... rows' IMPORTANT lines).
        style.configure(PATCH_ROW_BUTTON_STYLE, padding=(2, 0))
        # Underlined, because a blue label with no underline reads as static text.
        link_font = tkfont.nametofont("TkDefaultFont").copy()
        link_font.configure(underline=True)
        self._link_font = link_font
        style.configure("Link.TLabel", foreground="#0645ad", font=link_font)
        style.configure("LinkHover.TLabel", foreground="#c5350b", font=link_font)

    def _build_layout(self) -> None:
        # The page fills the window; only when the window is smaller than it can shrink to (a short screen, a big
        # Windows text size, a wider font) does it scroll, keeping at least five rows (100 px) of the patch list. A
        # short screen (1920x1080 at 150% is 1280x720 to the patcher) once squeezed Patch Settings away completely.
        # Short of room, the notebook (weight 3) gives up three quarters of it and the Run Log (weight 1) one.
        root_frame = window_page(
            self.root, padding=12,
            give=lambda: max(0, self.settings_canvas.winfo_reqheight() - 100) * 4 // 3)
        root_frame.columnconfigure(0, weight=1)
        root_frame.rowconfigure(1, weight=3)
        root_frame.rowconfigure(2, weight=1)

        header = ttk.Frame(root_frame)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        header.columnconfigure(1, weight=1)
        if self.title_icon_image is not None:
            ttk.Label(header, image=self.title_icon_image).grid(row=0, column=0, rowspan=4, sticky="w", padx=(0, 10))
        ttk.Label(header, text=T(APP_DISPLAY_NAME), style="Title.TLabel").grid(row=0, column=1, sticky="w")
        version_box = ttk.Frame(header)          # the version and Getting started's "?", as the VF2 patcher's
        version_box.grid(row=0, column=2, sticky="e", padx=(12, 0))
        ttk.Label(version_box, textvariable=self.version_var, style="Muted.TLabel").pack(side="left")
        self._help_button(version_box, "getting_started").pack(side="left", padx=(6, 0))
        wrap_to_width(ttk.Label(header, text=T(PROJECT_CREATOR_MESSAGE), style="Muted.TLabel", justify="left",
                                wraplength=660)).grid(row=1, column=1, sticky="ew", pady=(2, 0))
        header_links = ttk.Frame(header)
        header_links.grid(row=1, column=2, sticky="e", padx=(12, 0), pady=(2, 0))
        update_link = ttk.Label(header_links, text=T("gui.check_for_updates", "Check for updates"), style="Link.TLabel",
                                cursor="hand2")
        update_link.pack(side="left")
        self._help_button(header_links, "check_for_updates").pack(side="left", padx=(3, 0))
        update_link.bind("<Button-1>", lambda _event: self._open_updates_url())
        update_link.bind("<Enter>", lambda _event: update_link.configure(style="LinkHover.TLabel"))
        update_link.bind("<Leave>", lambda _event: update_link.configure(style="Link.TLabel"))
        wrap_to_width(ttk.Label(header, text=T(SAVE_COMPATIBILITY_NOTE), style="Muted.TLabel", justify="left",
                                wraplength=660)).grid(row=2, column=1, columnspan=2, sticky="ew", pady=(2, 0))
        wrap_to_width(ttk.Label(header, text=T(AI_DISCLOSURE), style="Muted.TLabel", justify="left",
                                wraplength=660)).grid(row=3, column=1, columnspan=2, sticky="ew", pady=(2, 0))

        # Patches on one tab, the tools (save backups) on another; the Run Log below serves both.
        self.sections = ttk.Notebook(root_frame)
        self.sections.grid(row=1, column=0, sticky="nsew")
        patches_tab = ttk.Frame(self.sections, padding=(0, 10, 0, 0))
        picture_tab = ttk.Frame(self.sections)
        tools_tab = ttk.Frame(self.sections, padding=14)
        self.sections.add(patches_tab, text=T("gui.tab_patches", "Patches"))
        self.sections.add(picture_tab, text=T(PICTURE_TAB_TITLE))
        self.sections.add(tools_tab, text=T("gui.tab_tools", "Tools"))
        # The Upscaling tab scrolls inside itself (its live preview makes it taller than the Patches tab can be when
        # the page is short of room and the notebook gives up height).
        self._build_picture_tab(scrollable_panel(picture_tab, padding=14))   # both bars, always (2026-12-12)
        patches_tab.columnconfigure(0, weight=1)
        patches_tab.rowconfigure(1, weight=1)
        self._build_file_section(patches_tab).grid(row=0, column=0, sticky="ew")
        self._build_settings_section(patches_tab).grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self._build_action_section(patches_tab).grid(row=2, column=0, sticky="ew", pady=(10, 0))
        self._build_tools_tab(tools_tab)
        self._build_log_section(root_frame).grid(row=2, column=0, sticky="nsew", pady=(10, 0))

    def _build_file_section(self, parent: tk.Widget) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=T("gui.patch_input", "Patch Input"), style="Section.TLabelframe", padding=10)
        frame.columnconfigure(1, weight=1)
        self._path_row(frame, 0, T("gui.path_vanilla", "Vanilla game folder (optional if reconfiguring an existing "
                                   "modded folder)"), self.game_dir_var, self._browse_game_dir, help_key="game_folder")
        self._path_row(frame, 1, T("gui.path_manifest", "Patch manifest"), self.manifest_var, self._browse_manifest,
                       help_key="patch_manifest")
        self._path_row(frame, 2, T("gui.path_output_parent", "Save modified folders under"), self.output_parent_dir_var,
                       self._browse_output_parent_dir, optional=True, help_key="output_location")
        self._path_row(frame, 3, T("gui.path_output", "Modded output folder"), self.output_dir_var,
                       self._browse_output_dir, optional=True, help_key="output_location")
        self._path_row(frame, 4, T("gui.path_backup", "Backup folder"), self.backup_dir_var, self._browse_backup_dir,
                       optional=True, help_key="backup_folder")
        self._path_row(frame, 5, T("gui.path_log", "Patch log"), self.log_path_var, self._browse_log_path,
                       optional=True, help_key="backup_folder")
        return frame

    def _build_settings_section(self, parent: tk.Widget) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=T("gui.patch_settings", "Patch Settings"), style="Section.TLabelframe",
                               padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        controls = ttk.Frame(frame)
        controls.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        controls.columnconfigure(0, weight=1)
        # Two rows of buttons, each wrapping onto another line when the window is narrow (in a big Windows text size
        # or a wider font the first row once ran past Patch Settings' edge).
        presets = FlowRow(controls, gap=6)
        presets.grid(row=0, column=0, sticky="ew")
        presets.add(self._with_help(presets, lambda p: self._button(
            p, T("gui.load_manifest_settings", "Load Manifest Settings"), self.load_manifest_settings),
            "load_manifest"))
        # The Virtual Villagers Fun Patcher's four preset buttons, with its names and "?" guides.
        presets.add(self._with_help(presets, lambda p: self._button(
            p, T("gui.select_all_patches", "Select All Patches"), self.select_all_settings), "select_all"))
        presets.add(self._with_help(presets, lambda p: self._button(
            p, T("gui.default_patches", "Default Patches"), self.select_default_settings), "default_patches"))
        presets.add(self._with_help(presets, lambda p: self._button(
            p, T("gui.owners_defaults", "Owner's Defaults"), self.select_owners_defaults), "owners_defaults"))
        presets.add(self._with_help(presets, lambda p: self._button(
            p, T("gui.deselect_all_patches", "Deselect All Patches"), self.clear_all_settings), "deselect_all"))
        categories = FlowRow(controls, gap=6)
        categories.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        categories.add(self._with_help(categories, lambda p: self._button(
            p, T("gui.enable_main_patches", "Enable All Main Patches"), lambda: self.select_category_settings("main")),
            "enable_main"))
        categories.add(self._with_help(categories, lambda p: self._button(
            p, T("gui.enable_optional_content", "Enable all Optional Content"),
            lambda: self.select_category_settings("optional")), "enable_optional"))
        # The owner (Virtual Villagers): "a button to easily tick and untick certain patches ... like in a separate
        # settings menu."
        categories.add(self._with_help(categories, lambda p: self._button(
            p, T("gui.patch_selection_settings_button", "Patch Selection Settings..."),
            self.open_patch_selection_settings), "patch_selection_settings"))
        # Every Difficulty Slider on one page (the Virtual Villagers Fun Patcher's Difficulty Sliders... button).
        categories.add(self._with_help(categories, lambda p: self._button(
            p, T(DIFFICULTY_SLIDERS_BUTTON), self.open_difficulty_sliders), "difficulty_sliders"))
        self._build_patch_search_row(controls).grid(row=2, column=0, sticky="w", pady=(6, 0))

        outer = ttk.Frame(frame)
        outer.grid(row=1, column=0, sticky="nsew")
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)

        self.settings_canvas = tk.Canvas(outer, height=170, borderwidth=0, highlightthickness=0)
        # Both bars always shown, grayed while the rows fit (the owner, 2026-12-12); the rows fill the list's width.
        scroll_both.bars(self.settings_canvas, outer)

        # No single frame holds the rows (a frame taller than 32,767 px paints blank): each row is its own small
        # window on the canvas, so the page holds any number of patches. The rows are the canvas's own children.
        self.settings_inner = self.settings_canvas
        self.settings_rows = SettingsRowStack(self.settings_canvas)
        self.settings_canvas.bind("<Configure>", self._on_settings_canvas_configure)
        self.settings_canvas.configure(takefocus=1, yscrollincrement=20)
        self.settings_canvas.bind("<MouseWheel>", self._scroll_settings_canvas)
        self.settings_canvas.bind("<Button-1>", lambda _event: self.settings_canvas.focus_set(), add="+")
        for key, amount, what in (("<Up>", -1, "units"), ("<Down>", 1, "units"), ("<Prior>", -1, "pages"),
                                  ("<Next>", 1, "pages")):
            self.settings_canvas.bind(key, lambda _event, n=amount, w=what: self._key_scroll_settings(n, w))
        self.settings_canvas.bind("<Home>", lambda _event: self._key_scroll_settings(0, "top"))
        self.settings_canvas.bind("<End>", lambda _event: self._key_scroll_settings(0, "bottom"))
        self._render_settings_placeholder(T("gui.settings_placeholder", "Load a manifest to see toggleable patch "
                                            "settings."))
        return frame

    # ------------------------------------------------------------------ the patch search (main window)
    def _build_patch_search_row(self, parent: tk.Widget) -> ttk.Frame:
        """The Virtual Villagers Fun Patcher's per-game search box, above the patch list: typing shows only the
        patches whose NAME holds the text (any case); clearing the box shows every patch again. The box never ticks
        or unticks anything, and never takes the focus itself: click it (or Tab to it) to type."""
        self.patch_search_var = tk.StringVar()
        row = ttk.Frame(parent)
        ttk.Label(row, text=T("gui.search_patch_names", "Search patch names:")).pack(side="left")
        self.patch_search_entry = ttk.Entry(row, textvariable=self.patch_search_var, width=40)
        self.patch_search_entry.pack(side="left", padx=(6, 0))
        self._help_button(row, "patch_search").pack(side="left", padx=(4, 0))
        self.patch_search_var.trace_add("write", self._filter_patch_settings)
        return row

    def _patch_search_keep(self, term: str):
        """The rows the search box keeps: a patch row whose NAME matches, and a heading or note (the Experimental
        warning, the Difficulty presets' line) only while a matching patch row of its category comes after it. None
        (every row) for an empty box."""
        if not (term or "").strip():
            return None
        kept: set[int] = set()
        later: set[str | None] = set()            # categories with a matching patch row further down the page
        for row in reversed(self.settings_rows.rows):
            if row.setting_id is not None:
                setting = self.settings.get(row.setting_id)
                if setting is not None and patch_name_matches(setting_label(setting), term):
                    kept.add(id(row))
                    later.add(row.category)
            elif row.kind == "placeholder" or row.category in later:
                kept.add(id(row))
        return lambda row: id(row) in kept

    def _filter_patch_settings(self, *_args) -> None:
        """The search box changed: the page's rows are hidden or shown, never rebuilt, so the ticks (the patches' own
        variables) are untouched. The list goes back to the top, as the Virtual Villagers patcher's does."""
        self.settings_rows.set_filter(self._patch_search_keep(self.patch_search_var.get()))

    def _build_log_section(self, parent: tk.Widget) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=T("gui.run_log", "Run Log"), style="Section.TLabelframe", padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(frame, height=8, wrap="word", state="disabled")
        scroll_both.bars(self.log_text, frame)          # both bars, always shown
        show_router_lines(self)                         # a writer's line about a link (vf1_save_layout.log_written)
        self.log_text.bind("<Destroy>", lambda _event: stop_router_lines(self), add="+")   # until the log is gone
        return frame

    def _build_action_section(self, parent: tk.Widget) -> ttk.Frame:
        frame = ttk.Frame(parent)
        frame.columnconfigure(3, weight=1)
        self._with_help(frame, lambda p: self._button(p, T("gui.dry_run_button", "Dry Run (Validate Only)"),
                                                      lambda: self.start_apply(dry_run=True)),
                        "dry_run").grid(row=0, column=0, padx=(0, 8))
        self._with_help(frame, lambda p: self._apply_button(p, T("gui.enable_disable_button", "Enable/Disable Patches"),
                                                            lambda: self.start_apply(dry_run=False)),
                        "enable_disable").grid(row=0, column=1, padx=(0, 8))
        ttk.Label(
            frame,
            text=T("gui.dry_run_note", "Dry Run validates that the patcher's working. It does not actually change or "
                   "write files."),
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        restore_frame = ttk.Frame(frame)
        restore_frame.grid(row=2, column=0, columnspan=5, sticky="ew", pady=(10, 0))
        restore_frame.columnconfigure(1, weight=1)
        ttk.Label(restore_frame, text=T("gui.restore_backup_label", "Restore backup")).grid(row=0, column=0, sticky="w",
                                                                                           padx=(0, 8))
        ttk.Entry(restore_frame, textvariable=self.restore_backup_var).grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self._button(restore_frame, T("gui.browse", "Browse"), self._browse_restore_backup).grid(row=0, column=2,
                                                                                                  padx=(0, 8))
        ttk.Label(restore_frame, text=T("gui.restore_log_label", "Restore log")).grid(row=1, column=0, sticky="w",
                                                                                     padx=(0, 8), pady=(6, 0))
        ttk.Entry(restore_frame, textvariable=self.restore_log_var).grid(row=1, column=1, sticky="ew", padx=(0, 6), pady=(6, 0))
        self._button(restore_frame, T("gui.save_as", "Save As"), self._browse_restore_log).grid(row=1, column=2,
                                                                                                padx=(0, 8), pady=(6, 0))
        self._with_help(restore_frame, lambda p: self._button(p, T("gui.restore_backup_button", "Restore Backup"),
                                                              self.start_restore),
                        "restore_backup").grid(row=0, column=3, rowspan=2, sticky="ns")

        # The status wraps to the room beside the buttons (a long one was cut off at the window's edge).
        status = ttk.Label(frame, textvariable=self.status_var, style="Status.TLabel", justify="left")
        status.grid(row=0, column=3, sticky="ew", padx=(8, 0))
        status.bind("<Configure>", lambda event: status.configure(wraplength=max(120, event.width - 4)))
        return frame

    def _path_row(self, parent: ttk.LabelFrame, row: int, label: str, variable: tk.StringVar, command: object,
                  *, optional: bool = False, help_key: str | None = None) -> None:
        shown = T("gui.path_optional", "{label} (optional)", label=label) if optional else label
        ttk.Label(parent, text=shown).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=(0, 6), pady=3)
        self._button(parent, T("gui.browse", "Browse"), command).grid(row=row, column=2, sticky="ew", pady=3)
        if help_key:
            self._help_button(parent, help_key).grid(row=row, column=3, padx=(4, 0), pady=3)

    def _button(self, parent: tk.Widget, text: str, command: object) -> ttk.Button:
        button = ttk.Button(parent, text=text, command=command)
        self.busy_controls.append(button)
        return button

    def _apply_button(self, parent: tk.Widget, text: str, command: object) -> tk.Button:
        button = tk.Button(parent, text=text, command=command, fg="#00802b", font=("", 10, "bold"), padx=12)
        self.busy_controls.append(button)
        return button

    def _open_updates_url(self) -> None:
        try:
            webbrowser.open(PATCHER_RELEASES_URL)
        except Exception as exc:
            self._show_error(lambda tr: tr("gui.update_link_failed", "Could not open update link: {error}", error=exc))

    def _browse_game_dir(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_vanilla_folder", "Select the vanilla Virtual Families game "
                                               "folder"))
        if path:
            self.game_dir_var.set(path)
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_manifest(self) -> None:
        path = filedialog.askopenfilename(
            title=T("gui.select_manifest", "Select a Virtual Families 1 patch manifest"),
            filetypes=[(T("gui.json_manifests", "JSON manifests"), "*.json"), (T("gui.all_files", "All files"), "*.*")],
        )
        if path:
            self.manifest_var.set(path)
            self.load_manifest_settings()
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_backup_dir(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_backup_folder", "Select a backup output folder"))
        if path:
            self.backup_dir_var.set(path)

    def _browse_output_dir(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_output_folder", "Select the modded output folder"))
        if path:
            self.output_dir_var.set(path)
            self.output_parent_dir_var.set(str(Path(path).resolve().parent))
            self._save_current_paths()

    def _browse_output_parent_dir(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_output_parent", "Select where to save the modified Virtual "
                                               "Families folder"))
        if path:
            self.output_parent_dir_var.set(path)
            self.output_dir_var.set("")
            self.last_auto_output_dir = ""
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_log_path(self) -> None:
        path = filedialog.asksaveasfilename(title=T("gui.choose_log_path", "Choose patch log path"),
                                            defaultextension=".json",
                                            filetypes=[(T("gui.json_logs", "JSON logs"), "*.json"),
                                                       (T("gui.all_files", "All files"), "*.*")])
        if path:
            self.log_path_var.set(path)

    def _browse_restore_backup(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_patch_backup", "Select a Virtual Families 1 patch backup "
                                               "folder"))
        if path:
            self.restore_backup_var.set(path)

    def _browse_restore_log(self) -> None:
        path = filedialog.asksaveasfilename(title=T("gui.choose_restore_log_path", "Choose restore log path"),
                                            defaultextension=".json",
                                            filetypes=[(T("gui.json_logs", "JSON logs"), "*.json"),
                                                       (T("gui.all_files", "All files"), "*.*")])
        if path:
            self.restore_log_var.set(path)

    def load_manifest_settings(self) -> bool:
        manifest_text = self.manifest_var.get()

        def load():
            path = Path(required_path(manifest_text, "Patch manifest")).resolve()
            data = patcher.read_json(path)
            return path, data, patcher.manifest_settings(data)

        try:
            manifest_path, manifest, settings = load()
        except Exception as exc:
            # The placeholder destroys the setting controls, so the loaded
            # state goes with them: Apply must never read the checkboxes of a
            # manifest nobody can see.
            self.settings = {}
            self.setting_vars = {}
            self.setting_prerequisites = {}
            self.loaded_manifest_path = None
            self.loaded_manifest_data = None
            self.version_var.set(T("gui.version_unknown", "Version: unknown"))
            self._render_settings_placeholder(T("gui.settings_placeholder", "Load a manifest to see toggleable patch "
                                                "settings."))
            self._refresh_upscaling_fit()
            self._show_error(lambda tr: tr("gui.manifest_not_loaded", "Could not load manifest settings: {error}",
                                           error=exc))
            return False

        self.settings = settings
        self.loaded_manifest_path = str(manifest_path)
        self.loaded_manifest_data = manifest
        version = manifest_version_label(manifest)
        self.version_var.set(T("gui.version", "Version: {version}", version=version) if version
                             else T("gui.version_unknown", "Version: unknown"))
        self.setting_vars = {}
        self.description_widgets = []
        self.setting_prerequisites = setting_closure_maps(settings)
        inner = str(self.settings_inner)
        self.busy_controls = [control for control in self.busy_controls if not str(control).startswith(inner + ".")]
        self._clear_settings_rows()

        if not settings:
            self._render_settings_placeholder(T("gui.no_settings", "This manifest does not declare toggleable "
                                                "settings."))
        else:
            row = 0
            for _key, label, color, category_settings in categorized_settings(settings):
                self._add_settings_row(self._category_header(self.settings_inner, T(label), color), kind="heading",
                                       category=_key, pady=(8 if row else 0, 4))
                row += 1
                if _key == patcher.EXPERIMENTAL_CATEGORY:
                    self._add_settings_row(self._markup_label(self.settings_inner, f"**{T(EXPERIMENTAL_WARNING)}**"),
                                           kind="warning", category=_key, pady=(0, 4))
                    row += 1
                if _key == sliders.CATEGORY:
                    # The Difficulty presets, under the Difficulty Sliders' heading, above the first slider row.
                    self._add_settings_row(self._difficulty_presets_line(self.settings_inner), kind="presets",
                                           category=_key, pady=(0, 4), stretch=False)
                    row += 1
                for setting in category_settings:
                    var = tk.BooleanVar(value=setting.default)
                    self.setting_vars[setting.id] = var
                    if setting.id == SHARP_PICTURE_ID:
                        # Its switch is on the Upscaling tab (the owner, 2026-12-11), not on the Patches tab.
                        self._bind_upscaling_filter(var)
                        continue
                    item = ttk.Frame(self.settings_inner, padding=(0, 2))
                    item.columnconfigure(0, weight=1)
                    head = ttk.Frame(item)
                    head.grid(row=0, column=0, sticky="w")
                    ttk.Checkbutton(head, text=setting_label(setting), variable=var).pack(side="left")
                    if how_to_use.patch_key(setting.id) in how_to_use.guide_lines():
                        self._help_button(head, how_to_use.patch_key(setting.id), setting.label).pack(
                            side="left", padx=(6, 0))
                    if setting.id in sliders.BY_ID:
                        ttk.Button(head, text=T(PATCH_SETTINGS_BUTTON),
                                   command=lambda setting_id=setting.id: self.open_slider_settings(setting_id)).pack(
                            side="left", padx=(6, 0))
                    elif setting.id == "ContentFilters":
                        ttk.Button(head, text=T(PATCH_SETTINGS_BUTTON), command=self.open_content_filter_settings).pack(
                            side="left", padx=(6, 0))
                    elif setting.id == "CustomEvents":
                        ttk.Button(head, text=T(PATCH_SETTINGS_BUTTON), command=self.open_custom_events_window).pack(
                            side="left", padx=(6, 0))
                    elif setting.id == MORE_EVENTS_ID:
                        ttk.Button(head, text=T(PATCH_SETTINGS_BUTTON), command=self.open_more_events_settings).pack(
                            side="left", padx=(6, 0))
                    elif setting.id == SKIN_TONES_ID:
                        # Its Preferred skin tone is in its own Settings... window; the drop-down shows the modded
                        # folder's own tone from the start.
                        self._load_skin_tone_preference(force=True)
                        ttk.Button(head, text=T(PATCH_SETTINGS_BUTTON), command=self.open_skin_tone_settings).pack(
                            side="left", padx=(6, 0))
                    for button in head.winfo_children():
                        if isinstance(button, ttk.Button):
                            button.configure(style=PATCH_ROW_BUTTON_STYLE)
                    details = setting_description_text(
                        setting, settings, self.setting_prerequisites.get(setting.id, frozenset()))
                    # the IMPORTANT line, when the row has one, is the description's first bold part and the
                    # warning, when it has one, its last: both drawn in red
                    self._markup_label(item, details, important=bool(settings_important_line(setting.id)),
                                       warning=bool(settings_warning_line(setting.id))).grid(
                        row=1, column=0, sticky="ew", padx=(22, 0))
                    self._add_settings_row(item, kind="setting", setting_id=setting.id, category=_key)
                    row += 1
            for setting_id, var in self.setting_vars.items():
                var.trace_add("write", lambda *_args, setting_id=setting_id: self._on_setting_toggled(setting_id))
                # Stretch to Screen on the Upscaling tab is grayed out while a patch it needs is unticked.
                var.trace_add("write", lambda *_args: self._refresh_upscaling_fit())
                # The Difficulty Sliders page's notes follow the rows' ticks.
                var.trace_add("write", lambda *_args: self._refresh_difficulty_sliders())
            self._normalize_setting_selection()
        self._refresh_upscaling_fit()
        self._refresh_difficulty_sliders()
        self._filter_patch_settings()              # a reload keeps the search box's text and shows only its matches
        self.status_var.set(T("gui.manifest_loaded", "Loaded {count} setting(s) from {file}.", count=len(settings),
                              file=manifest_path.name))
        self._append_log(f"Loaded manifest settings: {manifest_path}\n")
        self._auto_populate_output_dir()
        return True

    def open_skin_tone_settings(self) -> tk.Toplevel:
        """Skin Tones' Settings window (a second click brings it forward), held the Windows way while open: the
        Preferred skin tone (No preference, Default/Base Game or S1..S10) and its "?", which shows the ten tones on a
        woman and a man, and Random inheritance: a tick and its "Chance of random skin tone" slider (1..100). They are
        the modded output folder's own choices (settings.ini [SkinTones]), written there by Enable/Disable Patches."""
        existing = self._skin_tone_window
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        self._load_skin_tone_preference()
        self._show_skin_tone_preference(self.skin_tone_preference())       # in the window's language now
        title = (setting_label(self.settings[SKIN_TONES_ID]) if SKIN_TONES_ID in self.settings
                 else T("gui.skin_tones", "Skin Tones"))
        dialog, frame = self._scrolling_dialog(T("gui.settings_window_title", "{patch} - Settings", patch=title))
        self._skin_tone_window = dialog
        ttk.Label(frame, text=title, font=("Segoe UI", 10, "bold"), wraplength=560, justify="left").pack(anchor="w")
        ttk.Label(frame, text=T(SKIN_TONE_SETTINGS_INTRO), wraplength=560, justify="left").pack(anchor="w", pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        ttk.Label(line, text=T("gui.preferred_skin_tone", "Preferred skin tone:")).pack(side="left")
        box = ttk.Combobox(line, textvariable=self.skin_tone_preference_var, values=self._skin_tone_labels,
                           state="readonly", width=18)
        box.pack(side="left", padx=(8, 0))
        self._help_button(line, "skin_tone_preference").pack(side="left", padx=(4, 0))
        ttk.Label(frame, text=T(SKIN_TONE_RANDOM_INTRO), wraplength=560, justify="left").pack(anchor="w", pady=(10, 4))
        tick = ttk.Checkbutton(frame, text=T(SKIN_TONE_RANDOM_LABEL), variable=self.skin_tone_random_on_var)
        tick.pack(anchor="w")
        chance = ttk.Frame(frame)
        chance.pack(fill="x", anchor="w", pady=(4, 0))
        ttk.Label(chance, text=T(SKIN_TONE_RANDOM_CHANCE_LABEL)).pack(side="left")
        shown = ttk.Label(chance, width=5)

        def show_chance(*_args) -> None:
            shown.configure(text=T("gui.percent", "{value}%", value=self.skin_tone_random_var.get()))

        slider = tk.Scale(chance, from_=1, to=100, orient="horizontal", showvalue=False, length=260,
                          variable=self.skin_tone_random_var, command=lambda _value: show_chance())
        slider.pack(side="left", padx=(8, 0))
        shown.pack(side="left", padx=(6, 0))
        show_chance()

        def follow_tick(*_args) -> None:
            slider.configure(state="normal" if self.skin_tone_random_on_var.get() else "disabled")

        trace = self.skin_tone_random_on_var.trace_add("write", follow_tick)
        follow_tick()
        # Twins and triplets: three sliders, 0..100 in steps of 5, each with its live share of the three
        ttk.Label(frame, text=T(SKIN_TONE_TWINS_INTRO), wraplength=560, justify="left").pack(anchor="w", pady=(10, 4))
        twins_grid = ttk.Frame(frame)
        twins_grid.pack(fill="x", anchor="w")
        twins_shown: list[ttk.Label] = []
        twins_sliders: list[tk.Scale] = []
        zero_note = ttk.Label(frame, text="", wraplength=560, justify="left", foreground="#B00000")

        def show_twins(*_args) -> None:
            weights = self.skin_tone_twins()
            total = sum(weights)
            for k, label in enumerate(twins_shown):
                share = (weights[k] * 100 + total // 2) // total if total else (100 if k == 0 else 0)
                label.configure(text=T("gui.skin_twins_share", "{weight} ({share}%)", weight=weights[k], share=share))
            zero_note.configure(text="" if total else T(SKIN_TONE_TWINS_ZERO_NOTE))

        for k, text in enumerate(SKIN_TONE_TWINS_LABELS):
            ttk.Label(twins_grid, text=T("gui.label_colon", "{label}:", label=T(text))).grid(row=k, column=0, sticky="w")
            slider_k = tk.Scale(twins_grid, from_=0, to=100, resolution=SKIN_TONE_TWINS_STEP, orient="horizontal",
                                showvalue=False, length=220, variable=self.skin_tone_twins_vars[k],
                                command=lambda _value: show_twins())
            slider_k.grid(row=k, column=1, sticky="w", padx=(8, 0))
            shown_k = ttk.Label(twins_grid, width=10)
            shown_k.grid(row=k, column=2, sticky="w", padx=(6, 0))
            twins_sliders.append(slider_k)
            twins_shown.append(shown_k)
        zero_note.pack(anchor="w")
        twins_traces = [var.trace_add("write", show_twins) for var in self.skin_tone_twins_vars]
        show_twins()
        ttk.Label(frame, text=T(SKIN_TONE_SETTINGS_NOTE), wraplength=560, justify="left",
                  foreground="#555555").pack(anchor="w", pady=(8, 0))

        def close() -> None:
            self._skin_tone_window = None
            try:
                self.skin_tone_random_on_var.trace_remove("write", trace)
                for var, name in zip(self.skin_tone_twins_vars, twins_traces):
                    var.trace_remove("write", name)
            except tk.TclError:
                pass
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T("gui.close", "Close"), command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog.close = close
        dialog.preference_box = box
        dialog.random_tick = tick
        dialog.random_slider = slider
        dialog.twins_sliders = twins_sliders
        dialog.twins_shown = twins_shown
        dialog.twins_zero_note = zero_note
        self._hold(dialog)
        return dialog

    def _remember_dll_folders(self, *_args) -> None:
        """The folders vf1last.dll may be in (the patched copy's and the game folder's "Virtual Families 1 Patcher
        Files"): the Last Names window and Number Names read its note of a fresh file it could not make there."""
        import vf1_save_folder
        dirs = [clean_path_text(v.get()) for v in (self.output_dir_var, self.game_dir_var)]
        last_names.remember_dll_folders([Path(d) / vf1_save_folder.PATCHER_FILES_FOLDER for d in dirs if d])

    def _load_skin_tone_preference(self, *_args, force: bool = False) -> None:
        """The drop-down shows the modded output folder's own Preferred skin tone (settings.ini [SkinTones]; No
        preference when it has none): set when the settings are built and again whenever the output folder changes,
        so Enable/Disable Patches never writes one folder's choice into another. Setting the same folder again (Apply
        and Dry Run fill in the output folder first) keeps the tone the player picked."""
        output = clean_path_text(self.output_dir_var.get())
        if not force and output == self._skin_tone_folder:
            return
        self._skin_tone_folder = output
        ini = Path(output) / patcher.SETTINGS_REL if output else None
        try:
            data = ini.read_bytes() if ini is not None and ini.is_file() else None
        except OSError:
            data = None
        current = patcher.skin_tone_preference(data)
        chance = patcher.skin_tone_random(data)
        self._show_skin_tone_preference(current)
        self.skin_tone_random_on_var.set(chance > 0)
        self.skin_tone_random_var.set(chance or SKIN_TONE_RANDOM_START)
        for var, value in zip(self.skin_tone_twins_vars, patcher.skin_tone_twins(data)):
            var.set(value)

    def skin_tone_twins(self) -> tuple[int, int, int]:
        """Twins and triplets' three weights (Same tone, Each inherits from the parents, Each random), 0..100 each, on
        the slider's steps of 5."""
        out = []
        for var, default in zip(self.skin_tone_twins_vars, patcher.SKIN_TONE_TWINS_DEFAULT):
            try:
                value = int(var.get())
            except (tk.TclError, ValueError):
                value = default
            value = min(max(value, 0), 100)
            out.append(value - value % SKIN_TONE_TWINS_STEP)
        return tuple(out)  # type: ignore[return-value]

    @staticmethod
    def _skin_tone_choices() -> list[str]:
        """The Preferred skin tone drop-down's words, in SKIN_TONE_PREFERENCES' order (as the window shows them)."""
        return [T(choice) for choice in SKIN_TONE_PREFERENCES]

    def _show_skin_tone_preference(self, preference: int) -> None:
        """The drop-down at this tone, in the window's language now; its Settings window, when open, lists the same
        words. skin_tone_preference reads the tone back by them, whatever language is chosen since."""
        self._skin_tone_labels = self._skin_tone_choices()
        dialog = self._skin_tone_window
        if dialog is not None and hasattr(dialog, "preference_box") and dialog.winfo_exists():
            dialog.preference_box.configure(values=self._skin_tone_labels)
        self.skin_tone_preference_var.set(self._skin_tone_labels[SKIN_TONE_PREFERENCE_VALUES.index(preference)])

    def skin_tone_preference(self) -> int:
        """0 for No preference, else the tone: 1..10, or 15 for Default/Base Game."""
        value = self.skin_tone_preference_var.get()
        choices = self._skin_tone_labels
        return SKIN_TONE_PREFERENCE_VALUES[choices.index(value)] if value in choices else 0

    def skin_tone_random(self) -> int:
        """Random inheritance: 0 when the tick is off, else the slider's chance, 1..100."""
        if not self.skin_tone_random_on_var.get():
            return 0
        try:
            return min(max(int(self.skin_tone_random_var.get()), 1), 100)
        except (tk.TclError, ValueError):
            return SKIN_TONE_RANDOM_START

    def _set_skin_tone_settings(self, preference: int, random_percent: int,
                                twins: tuple[int, int, int] = patcher.SKIN_TONE_TWINS_DEFAULT) -> None:
        """A preset's Skin Tones settings: the Preferred skin tone, Random inheritance (0 off) and Twins and triplets'
        three weights."""
        self._show_skin_tone_preference(preference)
        self.skin_tone_random_on_var.set(random_percent > 0)
        self.skin_tone_random_var.set(random_percent or SKIN_TONE_RANDOM_START)
        for var, value in zip(self.skin_tone_twins_vars, twins):
            var.set(value)

    def _add_settings_row(self, widget: tk.Widget, *, kind: str = "row", setting_id: str | None = None,
                          category: str | None = None, pady: tuple[int, int] = (0, 0),
                          stretch: bool = True) -> SettingsRow:
        """Put one row on the Patch Settings page; the mouse wheel over any part of it scrolls the page."""
        pending = [widget]
        while pending:
            child = pending.pop()
            if child.bind("<MouseWheel>") == "":
                child.bind("<MouseWheel>", self._scroll_settings_canvas)
            pending.extend(child.winfo_children())
        return self.settings_rows.add(widget, kind=kind, setting_id=setting_id, category=category, pady=pady,
                                      stretch=stretch)

    def _key_scroll_settings(self, amount: int, what: str) -> str:
        if what == "top":
            self.settings_canvas.yview_moveto(0)
        elif what == "bottom":
            canvas = self.settings_canvas
            canvas.yview_moveto(1)
            # A canvas squeezed smaller than its own border scrolls past the end; keep the last row in view.
            height = self.settings_rows.content_height
            if height > 0 and canvas.canvasy(0) >= height:
                last = [row for row in self.settings_rows.rows if row.visible]
                if last:
                    # The view's top lands off by the canvas's border, so move once, measure, and correct; aimed
                    # inside the last row, not at its top edge, so a pixel of rounding never shows the row before.
                    y = float(canvas.coords(last[-1].item)[1])
                    y += max(1, last[-1].widget.winfo_reqheight() // 2)
                    canvas.yview_moveto(y / height)
                    canvas.yview_moveto((2 * y - canvas.canvasy(0)) / height)
        else:
            self.settings_canvas.yview_scroll(amount, what)
        return "break"

    def _on_settings_canvas_configure(self, event: tk.Event) -> None:
        self.settings_rows.set_width(event.width)
        if getattr(self, "_markup_resize_job", None) is None:     # once for any number of Configure events
            self._markup_resize_job = idle_until_destroyed(self.settings_canvas, self._resize_markup_labels_now)

    def _resize_markup_labels_now(self) -> None:
        self._markup_resize_job = None
        self._resize_all_markup_labels()

    def _markup_label(self, parent: tk.Widget, text: str, important: bool = False, warning: bool = False) -> tk.Text:
        """``text`` with its **bold** parts; with ``important``, its first bold part (a Settings... row's IMPORTANT
        line, settings_important_line) is drawn in red; with ``warning``, its last bold part (the row's warning,
        settings_warning_line) too. Marked by place, not by their English words, so a translation is red as well."""
        widget = tk.Text(parent, height=1, wrap="word", borderwidth=0, highlightthickness=0, padx=0, pady=0,
                         background=self.root.cget("background"), foreground="#555555")
        normal_font = tkfont.nametofont("TkDefaultFont").copy()
        bold_font = normal_font.copy()
        bold_font.configure(weight="bold")
        widget.tag_configure("normal", font=normal_font, foreground="#555555")
        widget.tag_configure("bold", font=bold_font, foreground="#555555")
        widget.tag_configure("important", font=bold_font, foreground=SETTINGS_IMPORTANT_COLOR)
        first_bold = True
        segments = markup_segments(text)
        last_bold = max((i for i, (_segment, bold) in enumerate(segments) if bold), default=-1)
        for index, (segment, bold) in enumerate(segments):
            red = (important and bold and first_bold) or (warning and bold and index == last_bold)
            tag = ("important" if red else "bold") if bold else "normal"
            first_bold = first_bold and not bold
            widget.insert("end", segment, tag)
        widget._vf1_description_text = text  # type: ignore[attr-defined]
        widget._vf1_normal_font = normal_font  # type: ignore[attr-defined]
        widget.configure(state="disabled", cursor="arrow")
        widget.bind("<Configure>", lambda _event, text_widget=widget: self._resize_markup_label(text_widget))
        widget.bind("<MouseWheel>", self._scroll_settings_canvas)
        self.description_widgets.append(widget)
        # Queued on the label itself and cancelled if it goes first (a reload, or the window closed at once).
        idle_until_destroyed(widget, lambda text_widget=widget: self._resize_markup_label(text_widget))
        return widget

    def _category_header(self, parent: tk.Widget, text: str, color: str) -> tk.Label:
        return tk.Label(parent, text=text, fg=color, font=("", 10, "bold"), anchor="w",
                        background=self.root.cget("background"))

    def _resize_markup_label(self, widget: tk.Text) -> None:
        # Reloading a manifest destroys these labels while their idle resize
        # callbacks are still queued; a dead widget here is expected.
        try:
            if not widget.winfo_exists():
                return
        except tk.TclError:
            return
        text = getattr(widget, "_vf1_description_text", "")
        normal_font = getattr(widget, "_vf1_normal_font", tkfont.nametofont("TkDefaultFont"))
        width = widget.winfo_width() - 4
        # A row out of view is unmapped, so its width is stale: estimate it from the page width until it shows.
        laid_out = width >= 80 and bool(widget.winfo_viewable())
        if not laid_out:
            # (before the page is first shown it has no width yet: the description's own requested width)
            page = self.settings_canvas.winfo_width()
            width = max(80, page - 60 if page > 100 else widget.winfo_reqwidth())
        display_lines = estimate_wrapped_lines(text, width, normal_font.measure)
        if laid_out:
            # Asking Tk to count wrapped lines in a text that is not laid out yet (a 1-pixel-wide, hidden or
            # not-yet-shown window) is pathologically slow and froze the window's main loop (and the GUI tests)
            # on some display settings, so only a label with a real width is counted; the <Configure> event
            # runs this again as soon as it has one.
            try:
                count = widget.count("1.0", "end-1c", "displaylines")
                display_lines = max(display_lines, int(count[0]) if count else 1)
            except tk.TclError:
                display_lines = max(display_lines, int(widget.index("end-1c").split(".", 1)[0]))
        height = max(1, display_lines)
        if int(widget.cget("height")) != height:
            widget.configure(height=height)
            self.settings_rows.schedule_layout()

    def _resize_all_markup_labels(self) -> None:
        for widget in list(self.description_widgets):
            with contextlib.suppress(tk.TclError):
                if widget.winfo_exists():
                    self._resize_markup_label(widget)

    def _scroll_settings_canvas(self, event: tk.Event) -> str:
        delta = getattr(event, "delta", 0)
        units = -1 * int(delta / 120) if delta else 0
        if units:
            self.settings_canvas.yview_scroll(units, "units")
        return "break"

    def _render_settings_placeholder(self, text: str) -> None:
        self._clear_settings_rows()
        self._add_settings_row(ttk.Label(self.settings_inner, text=text, style="Muted.TLabel", padding=(0, 8)),
                               kind="placeholder", stretch=False)

    def _clear_settings_rows(self) -> None:
        self.settings_rows.clear()
        for child in self.settings_inner.winfo_children():
            child.destroy()

    def select_default_settings(self) -> None:
        """Default Patches: exactly the manifest's defaults, what a fresh install starts with."""
        with self._bulk_setting_change():
            for setting_id, var in self.setting_vars.items():
                var.set(self.settings[setting_id].default)
        # The normal game: every Difficulty Slider back to 1x (the bank to the game's 10%), as the Virtual Villagers
        # Fun Patcher's Default Patches sets every slider to 1x (the owner, 2026-11-27) and as the Virtual Families 2
        # patcher's does.
        for slider in sliders.SLIDERS:
            self.slider_vars[slider.key].set(slider.default)
        self._save_slider_values()
        self._reset_upscaling()
        self._set_picture_hd(patcher.SHARP_PICTURE_HD_DEFAULT)   # HD Graphics Disabled (the owner, 2026-12-11)
        self._set_skin_tone_settings(0, 0, patcher.SKIN_TONE_TWINS_DEFAULT)   # No preference, off, 100 / 0 / 0
        self._set_more_events_replace(more_events.REPLACE_PERCENT_DEFAULT)
        self.custom_natural_var.set(True)                        # saved by its trace

    def _reset_upscaling(self) -> None:
        """Default Patches and Owner's Defaults put the Upscaling tab back to Picture size Off (the owner, 2026-12-12:
        "i want stretch to screen off in owners defaults") and the AI 4K Filter style at Strength 50 (2026-12-09: "50%
        strength 4k filter"). The filter's own switch is the patch's tick, set by the preset itself."""
        self._set_upscaling_fit("off")
        self.sharp_picture_style_var.set(picture_kit.DEFAULT)
        self._save_sharp_picture_style()
        self.sharp_picture_strength_var.set(picture_styles.STRENGTH_DEFAULT)   # saved by its trace

    def select_all_settings(self) -> None:
        """Select All Patches: what the Virtual Villagers Fun Patcher's Select All ticks (patcher.select_all_selection):
        every patch except the Experimental ones, Skin Tones, Change Sex and Gender Presentation, Content Notes,
        Content Filters and the Difficulty Sliders other than 0.1-10x Sickness Speed and 0.1-10x Food Eaten. Slider
        numbers are left as they are; Picture size goes back to Off (the owner, 2026-12-12), as in both defaults."""
        wanted = patcher.select_all_selection(self.settings)
        with self._bulk_setting_change():
            for setting_id, var in self.setting_vars.items():
                var.set(setting_id in wanted)
        self._set_upscaling_fit("off")

    def select_owners_defaults(self) -> None:
        """Owner's Defaults: the owner's own choice, every patch except OWNERS_DEFAULT_OFF_SETTING_IDS; of two patches
        that cannot be on together, the one in OWNERS_DEFAULT_PREFERRED_IDS. Every Difficulty Slider is ticked and
        set to the owner's number (the owner, 2026-11-29: 2x prices, sickness and food eaten, 0.5x salaries, 1%
        interest; 2026-12-03: Random Events 4x; the rest 1x)."""
        with self._bulk_setting_change(prefer=OWNERS_DEFAULT_PREFERRED_IDS):
            for setting_id, var in self.setting_vars.items():
                var.set(setting_id not in OWNERS_DEFAULT_OFF_SETTING_IDS)
        for slider in sliders.SLIDERS:
            self.slider_vars[slider.key].set(slider.owners_default)
        self._save_slider_values()
        self._reset_upscaling()          # the AI 4K Filter is ticked above (Strength 50), Picture size Off
        self._set_picture_hd(patcher.SHARP_PICTURE_HD_OWNERS_DEFAULT)   # HD Graphics 4x (the owner, 2026-12-11)
        # No preference, Random inheritance on at 50, Twins and triplets each a third (100 / 100 / 100)
        self._set_skin_tone_settings(0, SKIN_TONE_OWNERS_RANDOM, patcher.SKIN_TONE_TWINS_OWNERS_DEFAULT)
        # More Events' replacement chance at 50 (the owner, 2026-12-05: "Slider, 50% in OD").
        self._set_more_events_replace(more_events.REPLACE_PERCENT_OWNERS_DEFAULT)
        self.custom_natural_var.set(True)                        # my custom events also come by themselves

    def select_difficulty_preset(self, name: str) -> None:
        """Easy, Normal or Hard: all eleven Difficulty Sliders set to the preset's numbers (saved at once, as the
        Settings... windows save them); a slider at its normal number is unticked, any other ticked. Normal is the
        normal game, with every slider unticked. Owner's Defaults is separate and is not changed."""
        numbers = sliders.preset_numbers(name)
        ticks = sliders.preset_ticks(name)
        self.log_slider_changes()           # what was changed before, on its own lines
        before = self.slider_values()
        with self._bulk_setting_change():
            for setting_id in sliders.BY_ID:
                var = self.setting_vars.get(setting_id)
                if var is not None:
                    var.set(setting_id in ticks)
        for setting_id, value in numbers.items():
            self.slider_vars[sliders.BY_ID[setting_id].key].set(value)
        self._save_slider_values()
        # One Run Log line: the level and every slider it changed.
        after = self.slider_values()
        changes = [E(DIFFICULTY_PRESET_CHANGE, name=s.name, number=sliders.plain_label(s, after[s.key]),
                     was=sliders.plain_label(s, before[s.key])) for s in sliders.SLIDERS if after[s.key] != before[s.key]]
        if changes:
            self._append_log(E(DIFFICULTY_PRESET_LOG, preset=name, changes=", ".join(changes)) + "\n")
        else:
            self._append_log(E(DIFFICULTY_PRESET_UNCHANGED_LOG, preset=name) + "\n")
        self._slider_logged.update(after)
        if self._slider_log_job is not None:
            with contextlib.suppress(tk.TclError):
                self.root.after_cancel(self._slider_log_job)
            self._slider_log_job = None

    def _difficulty_presets_line(self, parent: tk.Widget) -> ttk.Frame:
        """"Difficulty:" with Easy, Normal and Hard buttons and their "?" (the Virtual Villagers games' three levels,
        as the Virtual Families 2 patcher has them)."""
        line = ttk.Frame(parent)
        ttk.Label(line, text=T("gui.difficulty", "Difficulty:")).pack(side="left")
        for name in sliders.PRESET_NAMES:
            # Not a busy control: Load Manifest Settings rebuilds this line (as the rows' Settings... buttons).
            ttk.Button(line, text=T(name), command=lambda name=name: self.select_difficulty_preset(name)).pack(
                side="left", padx=(6, 0))
        self._help_button(line, "difficulty_presets").pack(side="left", padx=(4, 0))
        return line

    def clear_all_settings(self) -> None:
        """Deselect All Patches: nothing ticked, and Picture size Off (nothing installed), as the Virtual Villagers Fun
        Patcher's."""
        with self._bulk_setting_change():
            for var in self.setting_vars.values():
                var.set(False)
        self._set_upscaling_fit("off")

    def set_named_settings(self, setting_ids, tick: bool) -> list[str]:
        """Tick (or untick) these settings the way the player's own clicks do: a tick also ticks what it needs, an
        untick also unticks what needs it. Returns the ids whose box this changed directly."""
        changed = []
        for setting_id in setting_ids:
            var = self.setting_vars.get(setting_id)
            if var is not None and var.get() != tick:
                var.set(tick)
                changed.append(setting_id)
        return changed

    def open_patch_selection_settings(self) -> tk.Toplevel | None:
        """The Patch Selection Settings window, as in the Virtual Villagers Fun Patcher: a search box, one checkbox
        per patch, and Tick These / Untick These for the patches chosen."""
        existing = getattr(self, "_patch_selection_dialog", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        if not self.setting_vars and not self._ensure_manifest_settings_loaded():
            return None
        dialog, frame = self._scrolling_dialog(T("gui.patch_selection_title", "Patch Selection Settings"))
        self._patch_selection_dialog = dialog
        ttk.Label(frame, text=T("gui.patch_selection_heading", "Tick or untick several patches at once"),
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=T("gui.patch_selection_intro",
                   "Choose patches below, then press Tick These or Untick These. A patch that needs another one "
                   "turns it on too, just as when you tick it yourself, and unticking a patch also unticks the "
                   "patches that need it."),
            wraplength=560, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        search = ttk.Frame(frame)
        search.pack(fill="x", pady=(0, 8))
        ttk.Label(search, text=T("gui.search", "Search:")).pack(side="left")
        search_var = tk.StringVar()
        ttk.Entry(search, textvariable=search_var, width=40).pack(side="left", padx=(6, 0))
        rows = ttk.Frame(frame)
        rows.pack(fill="x")
        choices: list[tuple[str, str, tk.BooleanVar, ttk.Checkbutton]] = []
        for setting in self.settings.values():
            var = tk.BooleanVar(value=False)
            box = ttk.Checkbutton(rows, text=setting_label(setting), variable=var)
            box.pack(anchor="w", padx=(6, 0))
            choices.append((setting.id, setting_label(setting), var, box))
        self._patch_selection_choices = choices

        def filter_rows(*_args) -> None:
            term = search_var.get()
            for _sid, label, _var, box in choices:
                box.pack_forget()
            for _sid, label, _var, box in choices:
                if patch_name_matches(label, term):
                    box.pack(anchor="w", padx=(6, 0))
        search_var.trace_add("write", filter_rows)
        self._patch_selection_search = search_var

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def apply(tick: bool) -> None:
            chosen = [sid for sid, _label, var, _box in choices if var.get()]
            if not chosen:
                messagebox.showinfo(T("gui.patch_selection_title", "Patch Selection Settings"),
                                    T("gui.tick_one_patch", "Tick at least one patch in the list first."),
                                    parent=dialog)
                return
            if tick:
                for sid in chosen:
                    clash = [o for o in self.settings[sid].excludes if o in chosen]
                    if clash:
                        self.last_selection_problem = T(
                            "gui.cannot_both_be_on", "{first} and {second} cannot both be on. Choose one of them.",
                            first=setting_label(self.settings[sid]), second=setting_label(self.settings[clash[0]]))
                        if not getattr(self, "quiet_selection", False):
                            messagebox.showerror(T("gui.patch_selection_title", "Patch Selection Settings"),
                                                 self.last_selection_problem, parent=dialog)
                        return
            self.set_named_settings(chosen, tick)
            labels = ", ".join(setting_label(self.settings[sid]) for sid in chosen)
            count = sum(1 for sid in chosen if self.setting_vars[sid].get() == tick)
            if tick:
                self.status_var.set(T("gui.ticked_patches", "Ticked {count} {count: one=patch | other=patches}: "
                                      "{names}.", count=count, names=labels))
            else:
                self.status_var.set(T("gui.unticked_patches", "Unticked {count} {count: one=patch | other=patches}: "
                                      "{names}.", count=count, names=labels))
        self._patch_selection_apply = apply
        ttk.Button(buttons, text=T("gui.tick_these", "Tick These"), command=lambda: apply(True)).pack(side="left")
        ttk.Button(buttons, text=T("gui.untick_these", "Untick These"), command=lambda: apply(False)).pack(
            side="left", padx=(8, 0))
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="right")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        return dialog

    def select_category_settings(self, category: str) -> None:
        with self._bulk_setting_change():
            for setting_id in setting_ids_for_category(self.settings, category):
                var = self.setting_vars.get(setting_id)
                if var is not None:
                    var.set(True)
                    self._tick_prerequisites(setting_id)

    @contextlib.contextmanager
    def _bulk_setting_change(self, prefer=frozenset()):
        """Set many checkboxes, then make the result consistent once (of two patches that cannot be on together,
        the one in `prefer`, else the one on by default)."""
        previous = self._syncing_settings
        self._syncing_settings = True
        try:
            yield
        finally:
            self._syncing_settings = previous
        if not previous:
            self._normalize_setting_selection(prefer)

    def _on_setting_toggled(self, setting_id: str) -> None:
        """Dependencies close in both directions.

        Ticking a setting ticks what it needs; unticking a prerequisite
        unticks everything that needs it. The graph comes from the
        manifest's "requires" lists, never from a hardcoded list.
        """
        if self._syncing_settings:
            return
        var = self.setting_vars.get(setting_id)
        if var is None:
            return
        if var.get():
            self._syncing_settings = True
            try:
                self._tick_prerequisites(setting_id)
                # ticking one of two patches that cannot be on together unticks the other
                setting = self.settings.get(setting_id)
                for other in (setting.excludes if setting else ()):
                    if other in self.setting_vars:
                        self.setting_vars[other].set(False)
            finally:
                self._syncing_settings = False
        self._normalize_setting_selection(frozenset({setting_id}) if var.get() else frozenset())

    def _tick_prerequisites(self, setting_id: str) -> None:
        for other in sorted(self.setting_prerequisites.get(setting_id, frozenset())):
            other_var = self.setting_vars.get(other)
            if other_var is not None:
                other_var.set(True)

    def _normalize_setting_selection(self, prefer=frozenset()) -> None:
        """Untick any setting whose prerequisite is unticked, and one of any two that cannot be on together."""
        previous = self._syncing_settings
        self._syncing_settings = True
        try:
            changed = True
            while changed:
                changed = False
                if self.settings:
                    ticked = self.selected_settings()
                    keep = patcher.resolve_exclusions(self.settings, ticked, prefer=set(prefer))
                    for setting_id in ticked - keep:
                        self.setting_vars[setting_id].set(False)
                        changed = True
                for setting_id, var in self.setting_vars.items():
                    prerequisites = self.setting_prerequisites.get(setting_id, frozenset())
                    satisfied = all(self.setting_vars[o].get() for o in prerequisites if o in self.setting_vars)
                    if not satisfied and var.get():
                        var.set(False)
                        changed = True
        finally:
            self._syncing_settings = previous

    def selected_settings(self) -> set[str]:
        return {setting_id for setting_id, var in self.setting_vars.items() if var.get()}

    def start_apply(self, *, dry_run: bool) -> None:
        if not self._ensure_manifest_settings_loaded():
            return
        self._auto_populate_output_dir()
        self._save_current_paths()
        try:
            selected, picture_style, picture_fit = self.upscaling_build()
            args = build_apply_namespace(
                game_dir=self.game_dir_var.get(),
                manifest=self.manifest_var.get(),
                output_dir=self.output_dir_var.get(),
                output_parent_dir=self.output_parent_dir_var.get(),
                backup_dir=self.backup_dir_var.get(),
                log=self.log_path_var.get(),
                dry_run=dry_run,
                settings=self.settings,
                selected_settings=selected,
                # only while Skin Tones is ticked: otherwise what the folder holds is kept as it is
                skin_tone_preference=(self.skin_tone_preference() if SKIN_TONES_ID in self.selected_settings()
                                      else None),
                skin_tone_random_inheritance=(self.skin_tone_random() if SKIN_TONES_ID in self.selected_settings()
                                              else None),
                skin_tone_twins=(self.skin_tone_twins() if SKIN_TONES_ID in self.selected_settings() else None),
                slider_values=self.slider_values(),
                content_filters=self.content_filters(),
                sharp_picture_fit=picture_fit,
                sharp_picture_style=picture_style,
                sharp_picture_strength=self.sharp_picture_strength(),
                sharp_picture_hd=self.picture_hd(),
                check_logs_automatically=self.check_logs_var.get(),
                more_events_replace_percent=self.more_events_replace_percent(),
                custom_events_natural=bool(self.custom_natural_var.get()),
            )
        except patcher.PatchError as exc:
            self._set_error(str(exc))
            return
        inbox = self._worker_inbox()                    # the run's lines, shown by the main thread as they come
        args.progress_callback = lambda message: inbox.put(("log", message + "\n"))

        if not dry_run and not messagebox.askyesno(
            T("gui.enable_disable_title", "Enable/Disable {app}", app=T(APP_DISPLAY_NAME)),
            T("gui.enable_disable_question",
              "This will validate the selected folder, then enable checked patches and disable unchecked patches. "
              "With a vanilla folder it refreshes the separate modded output folder first; with only a modded output "
              "folder it reconfigures that existing modded folder. Continue?")
            + "\n\n" + memory_text(self.picture_hd(), pc_memory_gb()),
        ):
            return
        label = "Dry run" if dry_run else "Enable/Disable patches"
        fallback = self.upscaling_fallback_message()
        self._run_worker(label, lambda: patcher.apply_manifest(args), args=args, dry_run=dry_run)
        if fallback:
            self._append_log(fallback + "\n")

    def start_restore(self) -> None:
        try:
            # No destination: a backup is restored into the folder it was
            # taken from, which the backup records. Backups are taken of the
            # modded folder; the vanilla folder field is never passed here.
            args = build_restore_namespace(backup_dir=self.restore_backup_var.get(), game_dir=None,
                                           log=self.restore_log_var.get())
        except patcher.PatchError as exc:
            self._set_error(str(exc))
            return
        if not messagebox.askyesno(
            T(APP_DISPLAY_NAME),
            T("gui.restore_question", "Restore the selected backup into the folder it was taken from{destination}?",
              destination=restore_destination_text(args.backup_dir)),
        ):
            return
        self._run_worker("Restore backup", lambda: patcher.restore_backup(args))

    def _ensure_manifest_settings_loaded(self) -> bool:
        try:
            current = str(Path(required_path(self.manifest_var.get(), "Patch manifest")).resolve())
        except patcher.PatchError as exc:
            self._set_error(str(exc))
            return False
        if current != self.loaded_manifest_path:
            return self.load_manifest_settings()
        return True

    def _auto_populate_output_dir(self) -> None:
        game_dir_text = clean_path_text(self.game_dir_var.get())
        if not game_dir_text:
            return
        manifest = self.loaded_manifest_data if isinstance(self.loaded_manifest_data, dict) else {}
        try:
            folder_name = patcher.manifest_output_folder_name(manifest)
        except patcher.PatchError:
            folder_name = patcher.DEFAULT_OUTPUT_FOLDER
        game_dir = Path(game_dir_text)
        parent_text = clean_path_text(self.output_parent_dir_var.get())
        parent_dir = Path(parent_text).resolve() if parent_text else patcher.default_output_parent(game_dir)
        default_output = str((parent_dir / folder_name).resolve())
        current = clean_path_text(self.output_dir_var.get())
        if not current or current == self.last_auto_output_dir:
            self.output_dir_var.set(default_output)
            self.last_auto_output_dir = default_output

    def _save_current_paths(self) -> None:
        try:
            save_saved_paths(
                vanilla_game_dir=self.game_dir_var.get(),
                modded_output_parent_dir=self.output_parent_dir_var.get(),
                modded_output_dir=self.output_dir_var.get(),
            )
        except OSError as exc:
            self._append_log(f"Could not save local patcher paths: {exc}\n")

    # The patching runs' names (_run_worker's label, also the key of _WORK_WAIT_DETAIL and the Run Log's English),
    # as the status line and the wait popup show them.
    _RUN_LABELS = {
        "Dry run": W("gui.run.dry_run", "Dry run"),
        "Enable/Disable patches": W("gui.run.enable_disable", "Enable/Disable patches"),
        "Restore backup": W("gui.run.restore_backup", "Restore backup"),
    }

    def _run_label(self, label: str) -> str:
        """A patching run's name as the window shows it."""
        return T(self._RUN_LABELS[label]) if label in self._RUN_LABELS else label

    def _run_worker(self, label: str, func: object, *, args: object | None = None, dry_run: bool = False) -> None:
        self._set_busy(True)
        self.status_var.set(T("gui.run_running", "{label} running - please wait...", label=self._run_label(label)))
        self._open_work_wait(label)
        self._append_log(f"\n== {label} ==\n")
        self._append_log("Please wait…\n\nChecking your game files and preparing the patches.\n")
        inbox = self._worker_inbox()

        def worker() -> None:              # never touches Tk, and holds nothing of the window (see _worker_inbox)
            stdout = io.StringIO()
            stderr = io.StringIO()
            success = True
            message = ""
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    func()
                except patcher.PatchError as exc:
                    success = False
                    message = f"ERROR: {exc}"
                except Exception:
                    success = False
                    message = traceback.format_exc()
            output = stdout.getvalue()
            err_output = stderr.getvalue()
            summary = getattr(args, "last_apply_summary", None) if args is not None else None
            inbox.put(("done", (label, success, message, output, err_output, summary, dry_run)))

        # If the thread cannot start, nothing would ever call _finish_worker
        # and the modal popup would lock the app; undo the busy state here.
        try:
            threading.Thread(target=worker, daemon=True).start()
            self.root.after(WORKER_POLL_MS, self._drain_worker_inbox)
        except RuntimeError as exc:
            self._close_work_wait()
            self._set_busy(False)
            self.status_var.set(T("gui.run_not_started", "{label} could not start", label=self._run_label(label)))
            self._append_log(f"ERROR: could not start the {label} thread: {exc}\n")
            messagebox.showerror(T("gui.could_not_start", "Could not start"),
                                 T("gui.run_no_thread", "{label} could not be started because a worker thread could "
                                   "not be created:\n\n{error}", label=self._run_label(label), error=exc))

    def _worker_inbox(self) -> queue.SimpleQueue:
        """What a patching run's worker thread hands the main thread: ("log", text) for each line of the run and
        ("done", the _finish_worker arguments) at its end. A worker thread never calls Tk itself: with no main loop
        to take the call it waits for one (a run that never finishes), and a window it held the last reference to
        would be freed on that thread, which makes Tcl abort the patcher. It only puts in this queue, which the main
        thread empties (_drain_worker_inbox)."""
        inbox = self.__dict__.get("_inbox")
        if inbox is None:
            inbox = self._inbox = queue.SimpleQueue()
        return inbox

    def _drain_worker_inbox(self) -> None:
        """On the main thread, every WORKER_POLL_MS while a run goes on: its lines shown, and its end handled."""
        inbox, finished = self._worker_inbox(), None
        while finished is None:
            try:
                kind, value = inbox.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self._append_log(value)
            else:
                finished = value
        if finished is not None:
            self._finish_worker(*finished)
            return
        with contextlib.suppress(tk.TclError):              # the window was closed meanwhile
            self.root.after(WORKER_POLL_MS, self._drain_worker_inbox)

    def _finish_worker(self, label: str, success: bool, message: str, stdout: str, stderr: str,
                       summary: dict[str, object] | None = None, dry_run: bool = False) -> None:
        if stdout:
            self._append_log(stdout)
        if stderr:
            self._append_log(stderr)
        if message:
            self._append_log(message + "\n")
        # Closed BEFORE any dialog: a messagebox behind the modal popup's grab
        # would be unreachable and the app would look hung.
        self._close_work_wait()
        self._set_busy(False)
        if success:
            self.status_var.set(T("gui.run_complete", "{label} complete.", label=self._run_label(label)))
            self._save_current_paths()
            if summary and not dry_run:
                self._move_files_after_patch(summary)
                self._show_apply_success(summary)
        else:
            self.status_var.set(T("gui.run_failed", "{label} failed.", label=self._run_label(label)))
            if message:
                messagebox.showerror(T(APP_DISPLAY_NAME), message.removeprefix("ERROR: ").strip())

    # What the popup says the run is DOING, keyed on the label _run_worker got.
    _WORK_WAIT_DETAIL = {
        "Dry run": W("gui.wait_detail.dry_run", "Checking your game files. Nothing is written in a dry run."),
        "Restore backup": W("gui.wait_detail.restore_backup",
                            "Restoring the selected backup into the folder it was taken from."),
    }

    def _work_wait_detail(self, label: str) -> str:
        return T(self._WORK_WAIT_DETAIL.get(label) or W("gui.wait_detail.patching",
                                                         "Checking your game files and writing the patched game."))

    def _work_wait_message(self, label: str) -> str:
        """A patching run's label gets its detail; a tool passes its whole message, already in the window's words
        (the Virtual Villagers patcher's wording: "Backing up saves…" and so on)."""
        if label in self._WORK_WAIT_DETAIL or label == "Enable/Disable patches":
            return T("gui.wait_in_progress", "{label} in progress.\n\n{detail}\nThis can take a minute.",
                     label=self._run_label(label), detail=self._work_wait_detail(label))
        return label

    def _open_work_wait(self, label: str) -> None:
        """Show the wait popup for a long background run. Never raises."""
        self._work_wait = None
        self._work_wait_previous_close = None
        try:
            wait = WaitWindow(self.root, T("gui.please_wait", "Please wait"), self._work_wait_message(label))
        except tk.TclError:
            for child in self.root.winfo_children():
                if isinstance(child, WaitWindow):
                    with contextlib.suppress(tk.TclError, AttributeError):
                        child.destroy()
            return
        self._work_wait = wait
        # Closing the app from the title bar while the worker writes game
        # files would destroy every widget under it.
        with contextlib.suppress(tk.TclError):
            self._work_wait_previous_close = self.root.protocol("WM_DELETE_WINDOW")
            self.root.protocol("WM_DELETE_WINDOW", lambda: None)

    def _close_work_wait(self) -> None:
        wait = self._work_wait
        if wait is not None:
            wait.close()
        self._work_wait = None
        previous = self._work_wait_previous_close
        if previous is not None:
            with contextlib.suppress(tk.TclError):
                self.root.protocol("WM_DELETE_WINDOW", previous)
        self._work_wait_previous_close = None

    def _set_busy(self, busy: bool) -> None:
        # a control of an earlier manifest's settings may be gone (Load Manifest Settings rebuilds them); a read-only
        # drop-down goes back to read-only, never to typeable
        self.busy_controls = [control for control in self.busy_controls if control.winfo_exists()]
        for control in self.busy_controls:
            idle = "readonly" if isinstance(control, ttk.Combobox) else "normal"
            control.configure(state="disabled" if busy else idle)

    def _set_error(self, message: str, log: str | None = None) -> None:
        """``message`` on the status line; the Run Log gets ``log`` (its English, the log's words) or else
        ``message``."""
        self.status_var.set(message.splitlines()[0] if message else message)
        self._append_log(f"ERROR: {message if log is None else log}\n")

    def _show_error(self, words) -> None:
        """words(tr) is the error: on the status line in the chosen translation (tr=T), in the Run Log in English
        (tr=E)."""
        self._set_error(words(T), words(E))

    def _append_log(self, text: str) -> None:
        text = ROUTER_LINES.take() + text           # the router's lines logged meanwhile come first (RouterLines)
        if not text:
            return
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _log_links(self, tool: str, links) -> None:
        """One Run Log line for each link (a junction or a symbolic link) a save tool met and skipped: nothing in the
        place it names was read, copied, moved or deleted (vf1_long_paths.is_link)."""
        for link in links:
            self._append_log(E("gui.link_skipped_log", "{tool}: skipped {path}: it is a link (a junction or a "
                               "symbolic link) to another place, which is never followed, copied, moved or deleted "
                               "through.", tool=tool, path=link) + "\n")

    def _log_history_links(self, tool: str, folder, slots) -> None:
        """One Run Log line for each link (a junction or a symbolic link) on the way to a slot's Family History log:
        a log edit never goes through one (vf1_family_history.links). A link that is one of the log's own numbered
        files is named as that file, skipped (the other files were handled, though no record is added); any other
        link (the log folder, or a folder on its way) means the whole log was not edited."""
        for slot in slots:
            base = family_history.history_folder(Path(folder), slot)
            for link in family_history.links(Path(folder), slot):
                if Path(link).parent == base and family_history.HISTORY_FILE.match(Path(link).name):
                    self._append_log(E("gui.log_file_link_skipped_log", "{tool}: {file} of Save {slot} was skipped: "
                                       "{path} is a link (a junction or a symbolic link) to another place, and a log "
                                       "is never edited through a link. The log's other files were handled; a new "
                                       "record is never added while one of its files is a link (it would be "
                                       "numbered without the records behind the link).", tool=tool,
                                       file=Path(link).name, slot=slot, path=link) + "\n")
                    continue
                self._append_log(E("gui.log_link_skipped_log", "{tool}: the Family History log of Save {slot} was "
                                   "not edited: {path} is a link (a junction or a symbolic link) to another place, "
                                   "and a log is never edited through a link.", tool=tool, slot=slot, path=link)
                                 + "\n")

    def _show_apply_success(self, summary: dict[str, object]) -> None:
        settings = summary.get("settings", {})
        enabled_labels = []
        disabled_labels = []
        if isinstance(settings, dict):
            for row in settings.get("available", []):
                if not isinstance(row, dict):
                    continue
                setting = self.settings.get(row.get("id")) if isinstance(row.get("id"), str) else None
                label = setting_label(setting) if setting is not None and row.get("label") == setting.label \
                    else str(row.get("label") or row.get("id"))
                if row.get("enabled"):
                    enabled_labels.append(label)
                else:
                    if row.get("inactive_reason"):
                        label += f" ({row['inactive_reason']})"
                    disabled_labels.append(label)

        def compact(values: list[str], limit: int = 18) -> str:
            if not values:
                return T("gui.none", "(none)")
            shown = values[:limit]
            suffix = "" if len(values) <= limit else "\n" + T("gui.and_more", "...and {count} more.",
                                                              count=len(values) - limit)
            return "\n".join(f"- {value}" for value in shown) + suffix

        vanilla_dir = str(summary.get("game_dir", ""))
        output_dir = str(summary.get("output_dir", ""))
        save_dir = str(summary.get("modded_save_dir", ""))
        log_path = str(summary.get("log_path", ""))
        win = tk.Toplevel(self.root)
        win.title(T("gui.complete_title", "{app} complete", app=T(APP_DISPLAY_NAME)))
        win.geometry("780x620")
        win.minsize(620, 430)
        win.transient(self.root)
        # The window's page, both scroll bars always shown (the owner, 2026-12-12); the file log has its own.
        body = window_page(win, padding=14)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(7, weight=1)

        ttk.Label(body, text=T("gui.complete_heading", "Enable/Disable complete!"), style="Title.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Label(body, text=T("gui.complete_enabled", "Patches enabled successfully:"),
                  style="Section.TLabelframe.Label").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Label(body, text=compact(enabled_labels, limit=10), wraplength=720, justify="left").grid(row=2, column=0, sticky="ew")
        ttk.Label(body, text=T("gui.complete_disabled", "Patches disabled/restored to vanilla:"),
                  style="Section.TLabelframe.Label").grid(row=3, column=0, sticky="w", pady=(10, 0))
        ttk.Label(body, text=compact(disabled_labels, limit=10), wraplength=720, justify="left").grid(row=4, column=0, sticky="ew")

        paths = ttk.Frame(body)
        paths.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        paths.columnconfigure(1, weight=1)
        self._path_link_row(paths, 0, T("gui.vanilla_path", "Vanilla Game Folder Path"), vanilla_dir)
        self._path_link_row(paths, 1, T("gui.modified_path", "Modified Game Folder Path"), output_dir)
        self._path_link_row(paths, 2, T("gui.modified_saves_path", "Modified Game Saves Folder Path"), save_dir)
        if summary.get("save_files_note"):
            ttk.Label(paths, text=T("gui.save_files_note", "The patcher's files there: {note}",
                                    note=summary["save_files_note"]), wraplength=720, justify="left").grid(
                row=3, column=0, columnspan=2, sticky="w")

        ttk.Label(body, text=T("gui.modified_file_log", "Modified file log:"), style="Section.TLabelframe.Label").grid(
            row=6, column=0, sticky="w", pady=(12, 0))
        log_frame = ttk.Frame(body)
        log_frame.grid(row=7, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        file_text = tk.Text(log_frame, height=14, wrap="none")
        scroll_both.bars(file_text, log_frame)          # both bars, always shown
        file_lines = success_file_lines(summary)
        if log_path:
            file_lines = [T("gui.patch_log_line", "Patch log: {path}", path=log_path), ""] + file_lines
        file_text.insert("end", "\n".join(file_lines))
        file_text.configure(state="disabled")

        footer_text = T(
            "gui.complete_footer",
            "To play existing Virtual Families saves, copy the contents of your original "
            "Documents/LDW/{save_folder} save folder into the modded save folder above. "
            "Existing game saves are unaltered in the original game folder.\n\n"
            "Have fun! -Lorsieab2 :)", save_folder=patcher.VANILLA_SAVE_FOLDER)
        ttk.Label(body, text=footer_text, wraplength=720, justify="left").grid(row=8, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(body, text=T("gui.close", "Close"), command=win.destroy).grid(row=9, column=0, sticky="e",
                                                                                pady=(12, 0))

    def _path_link_row(self, parent: tk.Widget, row: int, label: str, path: str) -> None:
        ttk.Label(parent, text=T("gui.label_colon", "{label}:", label=label)).grid(row=row, column=0, sticky="w",
                                                                                 padx=(0, 8), pady=2)
        link = tk.Label(parent, text=path or T("gui.not_available", "(not available)"), fg="#0057c2",
                        font=("", 9, "bold"),
                        cursor="hand2" if path else "arrow", anchor="w")
        link.grid(row=row, column=1, sticky="ew", pady=2)
        if path:
            link.bind("<Button-1>", lambda _event, value=path: self._open_path(value))

    def _open_path(self, path: str) -> None:
        try:
            subprocess.Popen(["explorer", path])
        except Exception as exc:
            messagebox.showerror(T(APP_DISPLAY_NAME), T("gui.open_path_failed", "Could not open path:\n{path}\n\n{error}",
                                                        path=path, error=exc))

    # ------------------------------------------------------------------ help ("?") guides

    # ------------------------------------------------------------------ the Difficulty Sliders
    def content_filters(self) -> set[str]:
        return {f for f, var in self.content_filter_vars.items() if var.get()}

    def _save_content_filters(self) -> None:
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_content_filter_settings(self.content_filters())

    def open_content_filter_settings(self) -> tk.Toplevel:
        """Content Filters' Settings window: the Virtual Villagers Fun Patcher's 28 filters, one tick box each (each
        tick is saved at once), with which of the game's own events each one keeps out."""
        existing = getattr(self, "_content_filter_window", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        content_filters = T("gui.content_filters", "Content Filters")
        dialog, frame = self._scrolling_dialog(T("gui.settings_window_title", "{patch} - Settings",
                                                 patch=content_filters))
        self._content_filter_window = dialog
        ttk.Label(frame, text=content_filters, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frame, text=T(CONTENT_FILTERS_INTRO), wraplength=560, justify="left").pack(anchor="w", pady=(4, 8))
        titles = custom_events.STOCK_EVENT_TITLES          # the game's own titles, as the game shows them
        for fid, label in custom_events.FILTERS.items():
            stock = [titles[i] if i in titles else T("gui.stock_event_n", "event {number}", number=i)
                     for i, tags in sorted(custom_events.STOCK_EVENT_FILTERS.items()) if fid in tags]
            if stock:
                text = T("gui.content_filter_keeps_out", "{id}  {name}  (keeps out: {events})", id=fid,
                         name=T(label), events=", ".join(stock))
            else:
                text = f"{fid}  {T(label)}"
            ttk.Checkbutton(frame, text=text, variable=self.content_filter_vars[fid],
                            command=self._save_content_filters).pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="right")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.close = dialog.destroy
        self._hold(dialog)
        return dialog

    def upscaling_fit(self) -> str:
        """The Picture size now: "off" or "stretch" (Off when the variable holds anything else)."""
        try:
            return upscaling_fit_or_off(self.upscaling_fit_var.get())
        except tk.TclError:
            return "off"

    def _set_upscaling_fit(self, fit: str) -> None:
        self.upscaling_fit_var.set(upscaling_fit_or_off(fit))
        self._save_upscaling_fit()

    def _save_upscaling_fit(self) -> None:
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_upscaling_fit(self.upscaling_fit())

    def upscaling_filter_on(self) -> bool:
        """Whether the AI 4K Filter's switch (Sharp Full Screen Picture's tick) is on."""
        var = getattr(self, "setting_vars", {}).get(SHARP_PICTURE_ID)
        try:
            return bool(var.get()) if var is not None else False
        except tk.TclError:
            return False

    def upscaling_build(self) -> tuple[set[str], str, str]:
        """What a patch applies for the Upscaling tab: (the patches, the style, the patcher's fit).

        | filter | Picture size      | vf1sharp.dll  | Style=              | Stretch= |
        | off    | Off               | not installed | -                   | -        |
        | off    | Stretch to Screen | installed     | pixel-sharp         | 1        |
        | on     | Off               | installed     | the chosen style    | 0        |
        | on     | Stretch to Screen | installed     | the chosen style    | 1        |

        Stretch to Screen without the filter adds Sharp Full Screen Picture to this patch only (its tick stays off); it
        needs what the patch needs (Fix Vanilla Game Bugs). While that is unticked the patch uses Off (nothing
        installed): it never fails and never ticks it (upscaling_fallback_message says so in the log). HD Graphics
        without the filter adds it the same way; it needs Fix Vanilla Game Bugs too, and a clear error says so when
        that is not ticked."""
        selected = set(self.selected_settings())
        filter_on = SHARP_PICTURE_ID in selected
        fit = self.upscaling_effective_fit()
        hd = self.picture_hd()
        if hd and not filter_on and SHARP_PICTURE_ID in self.settings:
            missing = [self.settings[o].label for o in sorted(self.setting_prerequisites.get(SHARP_PICTURE_ID, ()))
                       if o in self.settings and o not in selected]
            if missing:
                raise patcher.PatchError(T(UPSCALING_HD_NEEDS, needs=", ".join(missing)))
        if upscaling_companion_needed(filter_on, fit, hd) and SHARP_PICTURE_ID in self.settings:
            selected.add(SHARP_PICTURE_ID)
        return selected, upscaling_style(filter_on, self.sharp_picture_style_var.get()), upscaling_patcher_fit(fit)

    def upscaling_stretch_missing(self, shown: bool = False) -> list[str]:
        """The names of the unticked patches Stretch to Screen needs, with the filter's switch and the Patches tab as
        they are now: none with the filter on (its switch ticks what it needs) or without a loaded manifest, else
        Sharp Full Screen Picture's unticked prerequisites (Fix Vanilla Game Bugs). In English for the log; shown=True
        gives them as the Patches tab shows them (the chosen translation)."""
        if SHARP_PICTURE_ID not in self.settings:
            return []
        selected = self.selected_settings()
        if SHARP_PICTURE_ID in selected:
            return []
        return [setting_label(self.settings[o]) if shown else self.settings[o].label
                for o in sorted(self.setting_prerequisites.get(SHARP_PICTURE_ID, ()))
                if o in self.settings and o not in selected]

    def upscaling_effective_fit(self) -> str:
        """The Picture size a patch uses: the chosen one, but Off while Stretch to Screen needs an unticked patch."""
        fit = self.upscaling_fit()
        return "off" if fit == "stretch" and self.upscaling_stretch_missing() else fit

    def upscaling_fallback_message(self) -> str | None:
        """The log's line when Stretch to Screen is chosen but a patch it needs is unticked (the patch uses Off)."""
        missing = self.upscaling_stretch_missing() if self.upscaling_fit() == "stretch" else []
        return patcher.PICTURE_SIZE_OFF_NOTE.format(needs=", ".join(missing)) if missing else None

    def _choose_upscaling_fit(self) -> None:
        """A Picture size button was clicked: it becomes the choice, saved at once."""
        self.upscaling_fit_var.set(upscaling_fit_or_off(self.upscaling_fit_shown_var.get()))
        self._save_upscaling_fit()

    def _refresh_upscaling_fit(self) -> None:
        """Stretch to Screen is grayed out, with its note, while a patch it needs is unticked, and the buttons show
        Off; the choice itself (and the settings file) is kept. Follows the Patches tab and the filter's switch."""
        missing = self.upscaling_stretch_missing()
        shown = "off" if missing else self.upscaling_fit()
        with contextlib.suppress(tk.TclError):
            if self.upscaling_fit_shown_var.get() != shown:
                self.upscaling_fit_shown_var.set(shown)
        for value, button in zip(UPSCALING_FIT_KEYS, getattr(self, "upscaling_fit_buttons", ())):
            with contextlib.suppress(tk.TclError):
                button.state(["disabled"] if value == "stretch" and missing else ["!disabled"])
        note = getattr(self, "upscaling_stretch_note", None)
        if note is None:
            return
        with contextlib.suppress(tk.TclError):
            if missing:
                needs = ", ".join(self.upscaling_stretch_missing(shown=True))
                note.configure(text=T(UPSCALING_STRETCH_NEEDS_NOTE, needs=needs))
                if not note.winfo_manager():
                    note.pack(anchor="w", fill="x", padx=(20, 0), pady=(2, 0), after=self.upscaling_fit_line)
            else:
                note.configure(text="")
                note.pack_forget()

    def _save_sharp_picture_style(self) -> None:
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_sharp_picture_style(self.sharp_picture_style_var.get())

    def _picture_style_choices(self, parent: tk.Widget) -> None:
        """The styles offered (vf1_picture_kit.STYLES), each with its one line, saved at once."""
        for value, label, about in picture_kit.STYLES:
            words = UPSCALING_STYLE_WORDS.get(value)
            if words is not None:
                label, about = T(words[0]), T(words[1])
            wrap_to_width(ttk.Radiobutton(parent, text=f"{label}: {about}", value=value,
                                          variable=self.sharp_picture_style_var,
                                          command=self._save_sharp_picture_style)).pack(anchor="w", fill="x",
                                                                                         pady=(4, 0))

    def sharp_picture_strength(self) -> int:
        """The AI 4K Filter's Strength now: 0..100 on a step of 5 (50 when the variable holds nothing readable)."""
        try:
            value = self.sharp_picture_strength_var.get()
        except (tk.TclError, ValueError, TypeError):
            value = None
        return picture_styles.strength_or_default(value)

    def _save_sharp_picture_strength(self) -> None:
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_sharp_picture_strength(self.sharp_picture_strength())

    def _picture_strength_slider(self, parent: tk.Widget) -> ttk.Frame:
        """The AI 4K Filter's Strength (picture kit v5): its label, then 0, the track (steps of 5), 100 and the number;
        saved at once. No live preview: it shows in the game after patching."""
        box = ttk.Frame(parent)
        wrap_to_width(ttk.Label(box, text=T(UPSCALING_STRENGTH_LABEL), justify="left")).pack(anchor="w", fill="x")
        line = ttk.Frame(box)
        line.pack(anchor="w", pady=(2, 0))
        ttk.Label(line, text=str(picture_styles.STRENGTH_MIN)).pack(side="left")
        tk.Scale(line, variable=self.sharp_picture_strength_var, orient="horizontal",
                 from_=picture_styles.STRENGTH_MIN, to=picture_styles.STRENGTH_MAX,
                 resolution=picture_styles.STRENGTH_STEP, length=220,
                 showvalue=False).pack(side="left", padx=(4, 4))
        ttk.Label(line, text=str(picture_styles.STRENGTH_MAX)).pack(side="left")
        ttk.Label(line, textvariable=self.sharp_picture_strength_var, width=4, anchor="e").pack(side="left",
                                                                                               padx=(8, 0))
        box.pack(anchor="w", fill="x", pady=(8, 0))
        return box

    def _picture_preview(self, parent: tk.Widget) -> None:
        """The live preview under the Strength slider (picture kit v6, filter_preview.PreviewPane): the game's
        Details screen with one family member (vf1_picture_preview.preview_scene, drawn from the chosen game folder),
        as the filter shows it on this screen with the chosen style, Strength and fit; redrawn when any of them or the
        game folder changes. Without a readable game folder the kit's test picture is shown. Since kit v7 the pane's
        worker thread holds only the scene function, so it is a plain module function holding no Tk object, and the
        pane stops drawing by itself when the window closes."""
        self.picture_preview = filter_preview.PreviewPane(
            parent, picture_preview.preview_scene, self.upscaling_preview_settings, self.game_dir_var.get,
            text=upscaling_preview_text)
        # A blank picture of the preview's full size until the first is drawn, so the tab's layout does not jump
        # (the kit's preview is never bigger: FAST_VIEW with numpy, SLOW_VIEW without).
        view_w, view_h = filter_preview.FAST_VIEW if filter_preview.np is not None else filter_preview.SLOW_VIEW
        self._picture_preview_blank = tk.PhotoImage(master=self.root, width=view_w, height=view_h)
        self.picture_preview.canvas.configure(image=self._picture_preview_blank)
        self.picture_preview.pack(anchor="w", pady=(10, 0))
        for var in (self.sharp_picture_style_var, self.sharp_picture_strength_var, self.upscaling_fit_var,
                    self.upscaling_fit_shown_var, self.game_dir_var):
            var.trace_add("write", lambda *_args: self.picture_preview.changed())
        self.picture_preview.changed()

    def upscaling_preview_settings(self) -> tuple[str, int, bool]:
        """What the preview draws: (style, Strength, stretch) as the patch writes them (the plain Pixel-Sharp picture
        with the filter off; for Off, the picture's own shape)."""
        return (upscaling_style(self.upscaling_filter_on(), self.sharp_picture_style_var.get()),
                self.sharp_picture_strength(), self.upscaling_effective_fit() == "stretch")

    def _build_picture_tab(self, tab: ttk.Frame) -> None:
        """The Upscaling tab (the Virtual Villagers Fun Patcher's, the owner 2026-12-11: every picture setting here and
        only here): Picture size (Off or Stretch to Screen), the AI 4K Filter's switch with its style and Strength, a
        place for HD art, and the live preview; saved at once and written when you patch."""
        tab.columnconfigure(0, weight=1)
        wrap_to_width(ttk.Label(tab, text=T(UPSCALING_TAB_INTRO), justify="left")).grid(row=0, column=0, sticky="ew")
        box = ttk.LabelFrame(tab, text=T(UPSCALING_GAME_BOX), style="Section.TLabelframe", padding=10)
        box.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        # Picture size: one line, Off or Stretch to Screen (Off is never grayed out; Stretch to Screen is, with a note
        # under the line, while a patch it needs is unticked).
        fit = ttk.Frame(box)
        fit.pack(anchor="w", fill="x")
        self.upscaling_fit_line = fit
        ttk.Label(fit, text=T(UPSCALING_FIT_LABEL)).pack(side="left", padx=(0, 6))
        self.upscaling_fit_buttons = []
        for value, label in UPSCALING_FITS:
            button = ttk.Radiobutton(fit, text=T(label), value=value, variable=self.upscaling_fit_shown_var,
                                     command=self._choose_upscaling_fit)
            button.pack(side="left", padx=(0, 10))
            self.upscaling_fit_buttons.append(button)
        self._help_button(fit, "sharp_picture_fit").pack(side="left")
        self.upscaling_stretch_note = wrap_to_width(ttk.Label(box, text="", justify="left"))
        self.upscaling_fit_var.trace_add("write", lambda *_args: self._refresh_upscaling_fit())
        # The AI 4K Filter: its switch (Sharp Full Screen Picture's tick, bound when the manifest is loaded), then its
        # style and Strength, grayed out while it is off.
        switch = ttk.Frame(box)
        switch.pack(anchor="w", fill="x", pady=(8, 0))
        self.upscaling_filter_check = ttk.Checkbutton(switch, text=T(UPSCALING_FILTER_LABEL), state="disabled")
        self.upscaling_filter_check.pack(side="left")
        self._help_button(switch, how_to_use.patch_key(SHARP_PICTURE_ID),
                          T(UPSCALING_FILTER_HELP_TITLE)).pack(side="left", padx=(6, 0))
        filter_box = ttk.Frame(box, padding=(20, 0, 0, 0))
        filter_box.pack(anchor="w", fill="x")
        wrap_to_width(ttk.Label(filter_box, text=T(UPSCALING_FILTER_NOTE), justify="left")).pack(anchor="w", fill="x")
        self._picture_style_choices(filter_box)
        self._picture_strength_slider(filter_box)
        self.upscaling_filter_box = filter_box
        # HD Graphics (Disabled / 2x / 4x) between the filter and the preview, as on the Virtual Villagers Fun
        # Patcher's Upscaling tab.
        self.upscaling_hd_frame = ttk.Frame(box)
        self.upscaling_hd_frame.pack(anchor="w", fill="x")
        self._build_picture_hd(self.upscaling_hd_frame)
        self._picture_preview(box)
        self._upscaling_filter_ticked()
        self._refresh_upscaling_fit()

    def _build_picture_hd(self, parent: tk.Widget) -> None:
        """HD Graphics: its label and three choices on one line (saved at once), and its help under them, the
        dependency in **bold** (as the Virtual Villagers Fun Patcher's build_picture_hd_row)."""
        line = ttk.Frame(parent)
        line.pack(anchor="w", fill="x", pady=(8, 0))
        ttk.Label(line, text=T(PICTURE_HD_LABEL)).pack(side="left", padx=(0, 6))
        for value, label in PICTURE_HD_CHOICES:
            ttk.Radiobutton(line, text=T(label), value=value, variable=self.picture_hd_var).pack(side="left",
                                                                                                padx=(0, 10))
        for scale, _label in PICTURE_HD_CHOICES[1:]:
            missing = patcher.hd_art_missing(scale, hash_files=False)   # sizes only: the window never waits
            if missing:
                wrap_to_width(ttk.Label(parent, text=T(PICTURE_HD_NOT_DOWNLOADED, scale=scale,
                                                       parts=", ".join(missing)), justify="left")).pack(
                    anchor="w", fill="x", pady=(2, 0))
        help_text = self._markup_label(parent, T(PICTURE_HD_HELP))
        help_text.unbind("<MouseWheel>")   # the wheel scrolls this tab, not the Patches tab's list
        help_text.pack(anchor="w", fill="x", pady=(2, 0))

    def picture_hd(self) -> int:
        """The HD Graphics scale now: 0 (Disabled), 2 or 4 (Disabled when the variable holds anything else)."""
        try:
            return patcher.sharp_picture_hd_or_default(self.picture_hd_var.get())
        except (tk.TclError, ValueError, TypeError, AttributeError):
            return 0

    def _set_picture_hd(self, scale: int) -> None:
        self.picture_hd_var.set(patcher.sharp_picture_hd_or_default(scale))   # saved by its trace

    def _save_picture_hd(self) -> None:
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_picture_hd(self.picture_hd())

    def _bind_upscaling_filter(self, var: tk.BooleanVar) -> None:
        """A loaded manifest's Sharp Full Screen Picture tick becomes the Upscaling tab's AI 4K Filter switch."""
        check = getattr(self, "upscaling_filter_check", None)
        if check is not None:
            check.configure(variable=var, state="normal")
        var.trace_add("write", lambda *_args: self._upscaling_filter_ticked())
        self._upscaling_filter_ticked()

    def _upscaling_filter_ticked(self) -> None:
        """The filter's switch moved: its style and Strength are grayed out while it is off (the Picture size choice is
        never changed: the owner, 2026-12-12; Stretch to Screen follows _refresh_upscaling_fit); the preview follows."""
        on = self.upscaling_filter_on()
        for widget in _walk_widgets(getattr(self, "upscaling_filter_box", None)):
            with contextlib.suppress(tk.TclError):
                if isinstance(widget, tk.Scale):
                    widget.configure(state="normal" if on else "disabled")
                elif isinstance(widget, ttk.Radiobutton):
                    widget.state(["!disabled"] if on else ["disabled"])
        preview = getattr(self, "picture_preview", None)
        if preview is not None:
            preview.changed()

    def more_events_replace_percent(self) -> int:
        """More Events' replacement chance now: 0..100 on a step of 5 (the default when the variable holds nothing
        readable)."""
        try:
            value = self.more_events_replace_var.get()
        except (tk.TclError, ValueError, TypeError):
            value = None
        return more_events.replace_percent(value)

    def _set_more_events_replace(self, percent: int) -> None:
        """Set and save the replacement chance (Default Patches, Owner's Defaults, the slider and its box)."""
        self.more_events_replace_var.set(more_events.replace_percent(percent))
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_more_events_replace_percent(self.more_events_replace_percent())

    def open_more_events_settings(self) -> tk.Toplevel:
        """More Events' Settings window (a second click brings it forward), held the Windows way while open: the
        replacement chance slider (label, track, number box and "?"), 0 to 100% in steps of 5, saved at once."""
        existing = getattr(self, "_more_events_window", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        title = (setting_label(self.settings[MORE_EVENTS_ID]) if MORE_EVENTS_ID in self.settings
                 else T("gui.more_events", "More Events"))
        dialog, frame = self._scrolling_dialog(T("gui.settings_window_title", "{patch} - Settings", patch=title))
        self._more_events_window = dialog
        ttk.Label(frame, text=title, font=("Segoe UI", 10, "bold"), wraplength=560, justify="left").pack(anchor="w")
        ttk.Label(frame, text=T(MORE_EVENTS_SETTINGS_INTRO), wraplength=560, justify="left").pack(anchor="w",
                                                                                                pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        ttk.Label(line, text=T("gui.label_colon", "{label}:", label=T(MORE_EVENTS_REPLACE_LABEL))).pack(
            side="left", padx=(0, 4))
        ttk.Label(line, text=T("gui.percent", "{value}%", value=0)).pack(side="left")
        position = tk.IntVar(master=line, value=self.more_events_replace_percent())

        def moved(_value) -> None:
            value = more_events.replace_percent(position.get())
            if value != self.more_events_replace_percent():
                self._set_more_events_replace(value)

        scale = tk.Scale(line, variable=position, orient="horizontal", from_=0, to=more_events.REPLACE_PERCENT_MAX,
                         resolution=more_events.REPLACE_PERCENT_STEP, length=200, showvalue=False, command=moved)
        scale.pack(side="left")
        ttk.Label(line, text=T("gui.percent", "{value}%", value=more_events.REPLACE_PERCENT_MAX)).pack(side="left")
        text = tk.StringVar(master=line)
        box = ttk.Entry(line, textvariable=text, width=5, justify="right")
        box.pack(side="left", padx=(6, 0))

        def show(*_args) -> None:
            value = self.more_events_replace_percent()
            text.set(f"{value}%")           # the box's own number, read back by commit (never translated)
            if position.get() != value:
                position.set(value)

        def commit(_event=None) -> None:
            try:
                typed = text.get().strip().rstrip("%").strip().replace(",", ".")
            except tk.TclError:
                return       # the window is closing
            try:
                number = float(typed)
            except ValueError:
                show()       # nothing like a number: the slider's number again
                return
            self._set_more_events_replace(more_events.replace_percent(number))
            show()

        show()
        trace = self.more_events_replace_var.trace_add("write", show)
        box.bind("<Return>", commit)
        box.bind("<KP_Enter>", commit)
        box.bind("<FocusOut>", commit)
        self._help_button(line, "more_events_replace_percent").pack(side="left", padx=(4, 0))
        ttk.Label(frame, text=T(MORE_EVENTS_SETTINGS_NOTE, default=more_events.REPLACE_PERCENT_DEFAULT,
                                owners_default=more_events.REPLACE_PERCENT_OWNERS_DEFAULT), wraplength=560,
                  justify="left",
                  foreground="#555555").pack(anchor="w", pady=(8, 0))

        def forget(event) -> None:
            # The window closed: the track and box stop following the number (the number itself stays).
            if event.widget is line:
                with contextlib.suppress(tk.TclError, ValueError):
                    self.more_events_replace_var.trace_remove("write", trace)

        line.bind("<Destroy>", forget, add="+")

        def close() -> None:
            commit()                        # a number typed and not yet taken
            self._more_events_window = None
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T("gui.close", "Close"), command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog.close = close
        dialog.scale, dialog.box, dialog.commit = scale, box, commit
        self._hold(dialog)
        return dialog

    def _save_custom_natural(self) -> None:
        with contextlib.suppress(OSError, TypeError, ValueError, tk.TclError):
            save_custom_events_natural(bool(self.custom_natural_var.get()))

    def open_custom_events_window(self) -> tk.Toplevel:
        """Custom Events' Settings window: the Custom Events folder, every event found there and what the patcher
        will do with it (ready, off, kept out by a filter, or not used and why), with Open Folder and Check Again."""
        existing = getattr(self, "_custom_events_window", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        custom = T("gui.custom_events", "Custom Events")
        dialog, frame = self._scrolling_dialog(T("gui.settings_window_title", "{patch} - Settings", patch=custom))
        self._custom_events_window = dialog
        folder = custom_events.default_folder()
        ttk.Label(frame, text=custom, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frame, text=T(CUSTOM_EVENTS_INTRO, folder=folder), wraplength=560, justify="left").pack(
            anchor="w", pady=(4, 8))
        holder, box = scroll_both.scrolled(frame, tk.Text, width=80, height=14, wrap="word")
        holder.pack(fill="both", expand=True)

        def check() -> None:
            events = custom_events.load_folder(folder)
            ticked = self.content_filters() if self.setting_vars.get("ContentFilters") is not None \
                and self.setting_vars["ContentFilters"].get() else set()
            notes = bool(self.setting_vars.get("ContentNotes") is not None and self.setting_vars["ContentNotes"].get())
            _data, report = custom_events.compile_events(events, ticked, notes, tr=T)
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("end", "\n".join(report) if report else T("gui.no_custom_events", "No events yet: the folder "
                                                                 "has no .txt file with an Event: line."))
            box.configure(state="disabled")

        def open_folder() -> None:
            with contextlib.suppress(OSError):
                folder.mkdir(parents=True, exist_ok=True)
                os.startfile(str(folder))  # type: ignore[attr-defined]

        check()
        more_on = self.setting_vars.get(MORE_EVENTS_ID) is not None and bool(self.setting_vars[MORE_EVENTS_ID].get())
        natural = ttk.Checkbutton(frame, text=T(CUSTOM_EVENTS_NATURAL), variable=self.custom_natural_var,
                                  state="normal" if more_on else "disabled")
        natural.pack(anchor="w", pady=(10, 0))
        ttk.Label(frame, text=T(CUSTOM_EVENTS_NATURAL_NOTE) if more_on else T(NEEDS_MORE_EVENTS), wraplength=560,
                  justify="left", foreground="#555555").pack(anchor="w", padx=(20, 0))
        dialog.natural_check = natural
        # The Virtual Villagers patcher's Custom Island Event Library button, with its "?", in the patch's Settings
        # window; the list above is checked again when the library closes.
        library = ttk.Frame(frame)
        library.pack(fill="x", pady=(10, 0))
        ttk.Button(library, text=T(CUSTOM_EVENT_LIBRARY_BUTTON),
                   command=lambda: self.custom_event_library(dialog, check)).pack(side="left")
        self._help_button(library, "custom_event_library").pack(side="left", padx=(3, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T("gui.open_custom_events_folder", "Open the Custom Events Folder"),
                   command=open_folder).pack(side="left")
        ttk.Button(buttons, text=T("gui.check_again", "Check Again"), command=check).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="right")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.close = dialog.destroy
        dialog.report_box = box
        dialog.check = check
        self._hold(dialog)
        return dialog

    def custom_event_library(self, parent: tk.Misc | None = None, on_close=None) -> tk.Toplevel:
        """The Custom Event Library window (vf1_custom_event_library): the Virtual Villagers patcher's Custom Island
        Event Library, for the events of the Custom Events folder. One window at a time."""
        import vf1_custom_event_library as library
        existing = getattr(self, "_custom_event_library", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        window = library.open_library(parent or self.root, custom_events.default_folder(), on_close)
        self._custom_event_library = window
        return window

    def _load_slider_values(self) -> None:
        for key, value in load_slider_settings().items():
            self.slider_vars[key] = tk.DoubleVar(master=self.root, value=value)
        self._slider_logged = self.slider_values()
        for variable in self.slider_vars.values():
            variable.trace_add("write", lambda *_args: self._slider_changed())
        self.root.bind("<Destroy>", self._slider_log_closed, add="+")

    def _slider_changed(self) -> None:
        """A Difficulty Slider's number was set (anywhere): its Run Log line waits until the number has stayed the same
        DIFFICULTY_SLIDER_LOG_DELAY_MS (a drag is one line)."""
        with contextlib.suppress(tk.TclError):
            if self._slider_log_job is not None:
                self.root.after_cancel(self._slider_log_job)
            self._slider_log_job = self.root.after(DIFFICULTY_SLIDER_LOG_DELAY_MS, self.log_slider_changes)

    def log_slider_changes(self) -> None:
        """Write a Run Log line for each Difficulty Slider whose number differs from the one last logged (a window
        closing and the patcher closing call this at once)."""
        if self._slider_log_job is not None:
            with contextlib.suppress(tk.TclError):
                self.root.after_cancel(self._slider_log_job)
            self._slider_log_job = None
        with contextlib.suppress(tk.TclError):
            now = self.slider_values()
            for slider in sliders.SLIDERS:
                was, number = self._slider_logged.get(slider.key, slider.default), now[slider.key]
                if number != was:
                    self._slider_logged[slider.key] = number
                    self._append_log(E(DIFFICULTY_SLIDER_LOG, name=slider.name,
                                       number=sliders.plain_label(slider, number),
                                       was=sliders.plain_label(slider, was)) + "\n")

    def _slider_log_closed(self, event) -> None:
        """The patcher's window is going: its wait is cancelled (never left to run on a closed window) and any line
        still waiting is written, if the Run Log is still there."""
        if event.widget is self.root:
            self.log_slider_changes()

    def slider_number(self, key: str):
        """A slider's number now, kept within its range (2.0 is 2); its default when the box holds nothing readable."""
        slider = sliders.BY_KEY[key]
        try:
            value = slider.range.clamp(float(self.slider_vars[key].get()))
        except (tk.TclError, ValueError, TypeError, KeyError):
            value = None
        return slider.default if value is None else value

    def slider_values(self) -> dict[str, int | float]:
        return {s.key: self.slider_number(s.key) for s in sliders.SLIDERS}

    def _save_slider_values(self) -> None:
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_slider_settings(self.slider_values())

    def open_slider_settings(self, setting_id: str) -> tk.Toplevel:
        """A Difficulty Slider's Settings window (one per slider; a second click brings it forward), held the Windows
        way while open: its name, what the numbers mean, and the slider (label, track, number box and "?")."""
        existing = self._slider_windows.get(setting_id)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        slider = sliders.BY_ID[setting_id]
        title = self.settings[setting_id].label if setting_id in self.settings else slider.name
        shown = setting_label(self.settings[setting_id]) if setting_id in self.settings else T(slider.name)
        dialog, frame = self._scrolling_dialog(T("gui.settings_window_title", "{patch} - Settings", patch=shown))
        self._slider_windows[setting_id] = dialog
        ttk.Label(frame, text=shown, font=("Segoe UI", 10, "bold"), wraplength=560, justify="left").pack(anchor="w")
        ttk.Label(frame, text=T(INTEREST_SETTINGS_INTRO) if slider.percent else T(SLIDER_SETTINGS_INTRO),
                  wraplength=560, justify="left").pack(anchor="w", pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        scale, box = self._slider_line(line, slider, title)  # (the "?" guide's title stays in the guide's own words)
        # Grayed, with the Difficulty Sliders page's note, while the patch is not ticked (the main PC, 2026-12-13).
        note = ttk.Label(line, text="", foreground="#666666", wraplength=300, justify="left")
        note.pack(side="left", padx=(8, 0))
        self._difficulty_slider_rows.append((setting_id, scale, box, note))
        self._slider_window_closes(dialog, [(setting_id, scale, box, note)])
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="right")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.close = dialog.destroy
        dialog.slider_row = (setting_id, scale, box, note)
        self._refresh_difficulty_sliders()
        self._hold(dialog)
        return dialog

    def _slider_window_closes(self, dialog: tk.Toplevel, rows: list) -> None:
        """When `dialog` (the page or a row's Settings... window) closes: a Difficulty Slider line still waiting is
        written at once, and its sliders are no longer grayed by the ticks."""
        def closed(event) -> None:
            if event.widget is not dialog:
                return
            self.log_slider_changes()
            self._difficulty_slider_rows[:] = [row for row in self._difficulty_slider_rows if row not in rows]
            if self._difficulty_sliders_window is dialog:
                self._difficulty_sliders_window = None
        dialog.bind("<Destroy>", closed, add="+")

    def open_difficulty_sliders(self) -> tk.Toplevel:
        """The Difficulty Sliders page (the Virtual Villagers Fun Patcher's, src/vv_fun_patcher_gui.py
        _open_difficulty_sliders): the Difficulty presets' line, then every slider, each with its patch's name, its
        track, number box and "?" (_slider_line, as in the row's Settings... window: the same number, saved at once),
        grayed out with a note while its patch is not ticked. A second click brings the page forward. Not held, as the
        Virtual Villagers Fun Patcher's: the rows can be ticked while it is open, and the notes follow. Its changes
        are written to the Run Log as every slider change is (_slider_changed)."""
        existing = self._difficulty_sliders_window
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        title = T(DIFFICULTY_SLIDERS_TITLE)
        dialog, frame = self._scrolling_dialog(title)
        self._difficulty_sliders_window = dialog
        ttk.Label(frame, text=title, font=("Segoe UI", 10, "bold"), wraplength=560, justify="left").pack(anchor="w")
        ttk.Label(frame, text=T(DIFFICULTY_SLIDERS_INTRO), wraplength=560, justify="left").pack(anchor="w",
                                                                                                pady=(4, 6))
        self._difficulty_presets_line(frame).pack(anchor="w", pady=(0, 6))
        rows = []
        for slider in sliders.SLIDERS:
            line = ttk.Frame(frame)
            line.pack(fill="x", anchor="w", pady=2)
            name = self.settings[slider.setting_id].label if slider.setting_id in self.settings else slider.name
            scale, box = self._slider_line(line, slider, name)     # its label is the patch's name
            note = ttk.Label(line, text="", foreground="#666666", wraplength=300, justify="left")
            note.pack(side="left", padx=(8, 0))
            rows.append((slider.setting_id, scale, box, note))
        self._difficulty_slider_rows.extend(rows)
        self._slider_window_closes(dialog, rows)        # a line still waiting is written as the page closes
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="right")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.close = dialog.destroy
        dialog.rows = rows
        self._refresh_difficulty_sliders()
        return dialog

    def _refresh_difficulty_sliders(self) -> None:
        """Gray out each slider on the Difficulty Sliders page and in the rows' Settings... windows whose patch is not
        ticked, with a note (the Virtual Villagers Fun Patcher's _refresh_difficulty_sliders)."""
        rows = self._difficulty_slider_rows
        for row in list(rows):
            setting_id, scale, box, note = row
            try:
                if not scale.winfo_exists():
                    rows.remove(row)
                    continue
                variable = self.setting_vars.get(setting_id)
                on = bool(variable is not None and variable.get())
                scale.configure(state="normal" if on else "disabled")
                box.state(["!disabled"] if on else ["disabled"])
                note.configure(text="" if on else T(DIFFICULTY_SLIDER_OFF_NOTE))
            except tk.TclError:
                rows.remove(row)

    def _slider_line(self, parent: tk.Widget, slider, title: str):
        """One slider kept whole on its line (the Virtual Villagers Fun Patcher's _multiplier_slider): its label, the
        track's two ends, the track (moving it sets the number and saves), the type-in box and the "?". Returns the
        track and the box."""
        variable = self.slider_vars[slider.key]
        group = ttk.Frame(parent)
        group.pack(side="left")
        ttk.Label(group, text=T("gui.label_colon", "{label}:", label=T(slider.name))).pack(side="left", padx=(0, 4))
        position = tk.IntVar(master=group, value=sliders.slider_position(slider, self.slider_number(slider.key)))

        def moved(_value) -> None:
            value = sliders.slider_value(slider, position.get())
            if value != self.slider_number(slider.key):
                variable.set(value)
            self._save_slider_values()

        def follow(*_args) -> None:
            # The number came from elsewhere (the box, Owner's Defaults): the knob goes to it.
            value = self.slider_number(slider.key)
            if sliders.slider_value(slider, position.get()) != value:
                position.set(sliders.slider_position(slider, value))

        low, high = sliders.track_ends(slider)
        ttk.Label(group, text=sliders.value_label(slider, slider.range[0])).pack(side="left")
        scale = tk.Scale(group, variable=position, orient="horizontal", from_=low, to=high, resolution=1,
                         length=160, showvalue=False, command=moved)
        scale.pack(side="left")
        ttk.Label(group, text=sliders.value_label(slider, slider.range[-1])).pack(side="left")
        follow_id = variable.trace_add("write", follow)
        scale.position = position
        box = self._slider_box(group, slider)
        self._help_button(group, how_to_use.patch_key(slider.setting_id), title).pack(side="left", padx=(4, 0))

        def forget(event) -> None:
            # The window closed: its track and box stop following the number (the number itself stays).
            if event.widget is group:
                for trace in (follow_id, box.trace_id):
                    with contextlib.suppress(tk.TclError, ValueError):
                        variable.trace_remove("write", trace)

        group.bind("<Destroy>", forget, add="+")
        group.scale, group.box = scale, box
        return scale, box

    def _slider_box(self, group: tk.Widget, slider) -> ttk.Entry:
        """A slider's type-in box: it always shows the slider's number ("2", "-2" for half, "1%"); a number typed (or
        pasted) moves the slider when Enter is pressed or the box is left, kept within the slider's range; anything
        else puts the slider's number back. Nothing out of range is ever saved."""
        variable = self.slider_vars[slider.key]
        text = tk.StringVar(master=group)
        box = ttk.Entry(group, textvariable=text, width=5, justify="right")
        box.pack(side="left", padx=(6, 0))

        def show(*_args) -> None:
            text.set(sliders.value_label(slider, self.slider_number(slider.key)))

        show()

        def commit(_event=None) -> None:
            value = sliders.typed_value(slider, text.get())
            if value is None:
                show()
                return
            changed = value != self.slider_number(slider.key)
            variable.set(value)
            show()
            if changed:
                self._save_slider_values()

        box.trace_id = variable.trace_add("write", show)
        box.bind("<Return>", commit)
        box.bind("<KP_Enter>", commit)
        box.bind("<FocusOut>", commit)
        box.text_variable = text
        box.commit = commit
        return box

    def _help_button(self, parent: tk.Widget, key: str, title: str | None = None) -> ttk.Button:
        """A small "?" button that opens the brief guide for one feature.

        ``key`` names the guide in how_to_use.json; a key with no guide fails
        here, while the window is built, never later on a click.
        """
        how_to_use.guide(key, title)
        self.help_keys.add(key)
        if title:
            self._help_titles[key] = title       # a patch's guide is listed under its name in How to Use...
        return ttk.Button(parent, text="?", width=2, command=lambda: self._show_how_to_use(key, title))

    def _with_help(self, parent: tk.Widget, make_widget: object, key: str) -> ttk.Frame:
        """A button followed by its "?" in one cell of a grid."""
        frame = ttk.Frame(parent)
        make_widget(frame).pack(side="left")
        self._help_button(frame, key).pack(side="left", padx=(3, 0))
        return frame

    def _show_how_to_use(self, key: str, title: str | None = None) -> tk.Toplevel:
        """The small "How to use" window for one feature."""
        window = self._help_windows.get(key)
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.focus_set()
            return window
        guide = how_to_use.guide(key, title)
        window = tk.Toplevel(self.root)
        window.title(T("gui.how_to_use.window_title", "How to use: {title}", title=guide.title))
        window.transient(self.root)
        frame = scrollable_frame(window, padding=16)          # both bars, resizable (the owner, 2026-12-12)
        ttk.Label(frame, text=guide.title, font=("Segoe UI", 11, "bold"), wraplength=480, justify="left").pack(
            anchor="w", pady=(0, 8))
        if guide.warning:
            # The owner's own words, in red and bold (Owner's Defaults).
            ttk.Label(frame, text=guide.warning, wraplength=480, justify="left", foreground="#cc0000",
                      font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 6))
        for line in guide.lines:
            ttk.Label(frame, text=line, wraplength=480, justify="left").pack(anchor="w", pady=(0, 6))
        if key in SKIN_PREVIEW_HELP_KEYS:
            self._skin_tone_preview(frame)
        close = ttk.Button(frame, text=T("gui.close", "Close"), command=window.destroy)
        close.pack(anchor="e", pady=(8, 0))
        window.bind("<Escape>", lambda _event: window.destroy())
        self._center_dialog(window)
        close.focus_set()
        self._help_windows[key] = window
        return window

    def show_how_to_use_guide(self) -> tk.Toplevel:
        """How to Use... (as the Virtual Families 2 patcher's): a list of every topic and the page of the one chosen.
        The patches are listed by their names in the window, once a manifest is loaded."""
        existing = self._help_windows.get("*guide")
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            return existing
        window = tk.Toplevel(self.root)
        window.title(T("gui.how_to_use.guide_title", "How to Use"))
        window.transient(self.root)
        window.geometry("820x520")
        # The window's page, both bars always shown (the owner, 2026-12-12); the list and the page in it have theirs.
        body = window_page(window)
        scroll_both.always_resizable(window)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        topics_box, topics = scrolled_listbox(body, width=30, exportselection=False)
        topics_box.grid(row=0, column=0, sticky="ns", padx=(12, 6), pady=12)
        entries = [(how_to_use.section(key), key, how_to_use.control_title(key)) for key in how_to_use.keys()]
        entries += [(T("gui.how_to_use.patches_section", "Patches"), key, title) for key, title in sorted(self._help_titles.items(), key=lambda kv: kv[1])
                    if key.startswith("patch:")]
        last_section = None
        index_of: dict[int, tuple[str, str]] = {}
        for sect, key, title in entries:
            if sect != last_section:
                last_section = sect
                topics.insert("end", f"-- {sect} --")
                topics.itemconfigure("end", foreground="#555555")
            topics.insert("end", "  " + title)
            index_of[topics.size() - 1] = (key, title)
        page_box, page = scroll_both.scrolled(body, tk.Text, wrap="word", state="disabled", padx=10, pady=8,
                                              font=("Segoe UI", 10), width=60, height=20)
        page_box.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
        page.tag_configure("title", font=("Segoe UI", 12, "bold"), spacing3=8)
        page.tag_configure("line", spacing3=8)
        page.tag_configure("warning", spacing3=8, foreground="#cc0000", font=("Segoe UI", 10, "bold"))

        def show(key: str, title: str) -> None:
            guide = how_to_use.guide(key, title)
            page.configure(state="normal")
            page.delete("1.0", "end")
            page.insert("end", guide.title + "\n", "title")
            if guide.warning:
                page.insert("end", guide.warning + "\n", "warning")
            for line in guide.lines:
                page.insert("end", line + "\n", "line")
            page.configure(state="disabled")

        def picked(_event=None) -> None:
            chosen = topics.curselection()
            if chosen and chosen[0] in index_of:
                show(*index_of[chosen[0]])

        topics.bind("<<ListboxSelect>>", picked)
        first = min(index_of)
        topics.selection_set(first)
        show(*index_of[first])
        ttk.Button(body, text=T("gui.close", "Close"), command=window.destroy).grid(
            row=1, column=0, columnspan=2, sticky="e", padx=12, pady=(0, 12))
        window.bind("<Escape>", lambda _event: window.destroy())
        self._help_windows["*guide"] = window
        window._vf1_topics = topics  # type: ignore[attr-defined]
        window._vf1_page = page  # type: ignore[attr-defined]
        return window

    def _skin_tone_preview_folder(self) -> Path | None:
        for value in (self.game_dir_var.get(), self.output_dir_var.get()):
            text = clean_path_text(value)
            if text and (Path(text) / "Images").is_dir():
                return Path(text)
        return None

    def _skin_tone_preview(self, frame: ttk.Frame) -> ttk.Label:
        """Skin Tones' preview in a "?" guide: a woman (top) and a man in S1..S10, left to right, standing and facing
        you, made in the background from the game folder's own pictures (vf1_skin_art.preview); nothing is shipped."""
        import vf1_skin_art as skin_art
        label = ttk.Label(frame, text=T("gui.skin_preview_making", "Making the picture of the ten tones from your "
                                        "game's own pictures..."),
                          wraplength=480, justify="left")
        label.pack(anchor="w", pady=(4, 6))
        folder = self._skin_tone_preview_folder()
        if folder is None:
            label.configure(text=T("gui.skin_preview_no_folder", "Choose your Virtual Families folder to see the ten "
                                   "tones here, drawn from your game's own pictures."))
            return label
        key = str(folder.resolve())

        def show(result: object) -> None:
            try:
                if not label.winfo_exists():
                    return
                if isinstance(result, pi.Image):
                    photo = result.scaled(2).photo(tk, label)
                    label.configure(image=photo, text="")
                    label.image = photo            # type: ignore[attr-defined]  # keep it while the label lives
                    label.master.update_idletasks()
                    window = label.winfo_toplevel()
                    if isinstance(window, tk.Toplevel):
                        self._center_dialog(window)
                else:
                    label.configure(text=str(result))
            except tk.TclError:
                pass

        done = self._skin_preview.get(key)
        if done is not None:
            show(done)
            return label

        box: list[object] = []
        made = self._skin_preview

        def work() -> None:            # never touches Tk, and holds nothing of the window: the window polls for it
            try:
                result: object = skin_art.preview(folder)
            except (pi.PictureError, OSError, ValueError) as exc:
                result = T("gui.skin_preview_failed", "The picture of the ten tones could not be made: {error}",
                           error=exc)
            if isinstance(result, pi.Image):
                made[key] = result
            box.append(result)

        jobs: list[str] = []                # the pending look, cancelled if the guide closes first

        def poll() -> None:
            jobs.clear()
            try:
                if not label.winfo_exists():
                    return
                if box:
                    show(box[0])
                else:
                    jobs.append(label.after(100, poll))
            except tk.TclError:
                pass

        def closed(_event=None) -> None:    # an after() left on a closed window is a Tcl background error
            while jobs:
                with contextlib.suppress(tk.TclError):
                    label.after_cancel(jobs.pop())
        threading.Thread(target=work, daemon=True).start()
        jobs.append(label.after(100, poll))
        label.bind("<Destroy>", closed, add="+")
        return label

    def _center_dialog(self, window: tk.Toplevel) -> None:
        window.update_idletasks()
        try:
            viewable = bool(self.root.winfo_viewable())
        except tk.TclError:
            viewable = False
        width, height = window.winfo_reqwidth(), window.winfo_reqheight()
        if viewable:
            x = self.root.winfo_rootx() + (self.root.winfo_width() - width) // 2
            y = self.root.winfo_rooty() + (self.root.winfo_height() - height) // 2
        else:
            x = max(0, (window.winfo_screenwidth() - width) // 2)
            y = max(0, (window.winfo_screenheight() - height) // 2)
        window.geometry(f"+{x}+{y}")

    def _link(self, parent: tk.Widget, text: str, command: object) -> ttk.Label:
        """A clickable, underlined link label (the same look as Check for updates)."""
        link = ttk.Label(parent, text=text, style="Link.TLabel", cursor="hand2")
        link.bind("<Button-1>", lambda _event: command())
        link.bind("<Enter>", lambda _event: link.configure(style="LinkHover.TLabel"))
        link.bind("<Leave>", lambda _event: link.configure(style="Link.TLabel"))
        return link

    # ------------------------------------------------------------------ Tools tab

    def _build_tools_tab(self, tab: ttk.Frame) -> None:
        """Everything that is not a patch, laid out as the Virtual Villagers Fun Patcher's Tools tab: one box for
        the game, the save folders found in blue, the save tools in one row of links and the family and game tools
        in the next, each link with its "?"; then the guide."""
        box = ttk.LabelFrame(tab, text=T(TOOLS_GAME_TITLE), padding=10)
        box.pack(fill="x")
        box.columnconfigure(0, weight=1)
        wrap_to_width(ttk.Label(box, textvariable=self.saves_found_var, foreground="#245a9a", wraplength=760,
                                justify="left")).grid(row=0, column=0, sticky="ew")

        def links_row(row: int, links: tuple) -> None:
            """One row of links, each with its "?", that wraps onto another line when the window is narrow."""
            flow = FlowRow(box, gap=18)
            flow.grid(row=row, column=0, sticky="ew", pady=(6, 0))
            for text, command, key in links:
                pair = ttk.Frame(flow)
                self._link(pair, text, command).pack(side="left")
                self._help_button(pair, key).pack(side="left", padx=(3, 0))
                flow.add(pair)

        # The same links in the same places as the Virtual Families 2 patcher's Tools tab.
        links_row(1, ((T("gui.link.back_up_saves", "Back Up Saves..."), self.back_up_saves, "back_up_saves"),
                      (T("gui.link.restore_saves", "Restore Saves..."), self.restore_saves, "restore_saves"),
                      (T("gui.link.copy_player_slot", "Copy Player Slot..."), self.copy_player_slot,
                       "copy_player_slot"),
                      (T("gui.link.rename_family", "Rename Family..."), self.rename_family, "rename_family"),
                      (T("gui.link.game_speed", "Game Speed..."), self.game_speed, "game_speed")))
        links_row(2, ((T("gui.link.family_tree", "Family Tree Maker..."), self.open_family_tree, "family_tree"),
                      (T("gui.link.last_names", "Last Names..."), self.last_names_window, "last_names"),
                      (T("gui.link.game_mechanics", "Game Mechanics..."), self.game_mechanics, "game_mechanics"),
                      (T("gui.link.picture_studio", "Picture Studio..."), self.picture_maker, "picture_maker"),
                      (T("gui.link.game_text", "Game Text..."), self.game_text, "game_text")))
        # The Virtual Families 2 patcher's Skin Tones... link, in the same place: beside Translations. Unicode Font...
        # sits with the language tools: on the family row it ran past the box's edge.
        # The Virtual Villagers patcher's Custom Island Event Library is a tool of its own on its Tools tab: here at
        # the end of this row (the rows above are full).
        links_row(3, ((T("gui.link.translations", "Translations..."), self.translations, "translations"),
                      (T("gui.link.skin_tones", "Skin Tones..."), self.skin_tones, "skin_tones_window"),
                      (T("gui.link.unicode_font", "Unicode Font..."), self.unicode_font, "unicode_font"),
                      (T(CUSTOM_EVENT_LIBRARY_BUTTON), self.custom_event_library, "custom_event_library")))
        # The Virtual Villagers patcher's Backups..., Check Saves & Logs... and Repair Saves & Logs..., in its order, on
        # a row of their own (the save tools' row is full), and Add Earlier Deaths to Revive... after them: on the save
        # tools' row it ran past the box's edge.
        links_row(4, ((T("gui.link.backups", "Backups..."), self.backups, "backups"),
                      (T("gui.link.check_logs", "Check Saves & Logs..."), self.check_saves_and_logs, "check_logs"),
                      (T("gui.link.repair_logs", "Repair Saves & Logs..."), self.repair_saves_and_logs, "repair_logs"),
                      (T("gui.link.ellipsis", "{tool}...", tool=T(REVIVE_EARLIER_TITLE)), self.revive_backfill,
                       "revive_backfill")))
        # The Virtual Villagers patcher's Save Folder... (Custom Save Folder, the owner 2026-12-11), on a row of its own.
        # Write Family Roster... (the Virtual Villagers patcher's Village Population roster, the owner's #40) beside it:
        # the rows above are full.
        links_row(5, ((T("gui.link.save_folder", "Save Folder..."), self.save_folder, "save_folder"),
                      (T("gui.link.family_roster", "Write Family Roster..."), self.write_family_roster,
                       "family_roster"),
                      # The Virtual Villagers patcher's Custom Stuff...: the player's own names.
                      (T("gui.link.custom_stuff", "Custom Stuff..."), self.custom_stuff, "custom_stuff"),
                      # The patcher's files in the save folder under their short names.
                      (T("gui.link.ellipsis", "{tool}...", tool=T(MOVE_FILES_TITLE)), self.move_files, "move_files")))
        # The Virtual Villagers patcher's "Check logs automatically", under them (its src/vv_fun_patcher_gui.py).
        # The check box's words wrap in a narrow window, so its "?" always has its room.
        check_logs_row = ttk.Frame(box)
        check_logs_row.grid(row=6, column=0, sticky="ew", pady=(4, 0))
        wrap_to_width(ttk.Checkbutton(check_logs_row, text=T(CHECK_LOGS_LABEL), variable=self.check_logs_var,
                                      command=self._check_logs_changed), start=600, within=check_logs_row,
                      less=40).pack(side="left")
        self._help_button(check_logs_row, "check_logs_automatically").pack(side="left", anchor="n", padx=(3, 0))

        guide_box = ttk.LabelFrame(tab, text=T("gui.how_to_use_box", "How to Use"), padding=10)
        guide_box.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(guide_box)
        row.pack(anchor="w")
        self._link(row, T("gui.link.how_to_use", "How to Use..."), self.show_how_to_use_guide).pack(side="left")
        self._help_button(row, "how_to_use").pack(side="left", padx=(3, 0))
        # The save folders found are read again whenever the tab is shown, as the Virtual Villagers patcher's
        # game line is always current (no Refresh link).
        self.sections.bind("<<NotebookTabChanged>>", lambda _event: self._refresh_saves_found(), add="+")
        self._refresh_saves_found()

    # ------------------------------------------------------------------ Save Folder

    def save_folder(self):
        """The Save Folder window (vf1_save_folder_window): where a patched copy saves. It opens on the modded copy
        in the Modded output folder, when there is one."""
        import vf1_save_folder_window
        exe = None
        output = clean_path_text(self.output_dir_var.get())
        if output:
            with contextlib.suppress(OSError, patcher.PatchError):
                exe, _state = patcher.find_modded_executable(Path(output), patcher.manifest_output_exe_name(
                    patcher.read_json(patcher.DEFAULT_MANIFEST)))
        return vf1_save_folder_window.open_save_folder(self.root, exe, remember=self._remember_save_root)

    def _remember_save_root(self, root: Path) -> None:
        """A save root the player picked, kept in the local settings so the save tools look there too."""
        import vf1_save_folder
        roots = vf1_save_folder.remember_roots([*vf1_save_folder.remembered_roots(), root])
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_save_roots([str(r) for r in roots])
        self._refresh_saves_found()

    # ------------------------------------------------------------------ Translations

    def translations(self):
        """The Translations window (vf1_translations_window): the game's language, the built-in editor, adding,
        exporting and sharing translations. It knows the vanilla folder (the game's English lines and fonts) and the
        modded copies (where the choice is written)."""
        import vf1_translations_window
        folders = [self.game_dir_var.get(), self.output_dir_var.get(), self.output_parent_dir_var.get()]
        return vf1_translations_window.open_window(self.root, [f for f in folders if f and f.strip()],
                                                   log=self._append_log)

    # ------------------------------------------------------------------ Custom Stuff

    def custom_stuff(self) -> tk.Toplevel:
        """The Custom Stuff window (vf1_custom_stuff_window): the player's own names. One at a time."""
        import vf1_custom_stuff_window
        existing = getattr(self, "_custom_stuff", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        self._custom_stuff = vf1_custom_stuff_window.open_custom_stuff(self.root, lambda: [
            self.output_dir_var.get(), self.output_parent_dir_var.get(), self.game_dir_var.get()])
        return self._custom_stuff

    # ------------------------------------------------------------------ Family Tree Maker

    def open_family_tree(self):
        """The Family Tree Maker (vf1_family_tree_window): choose a save folder and a family, then the editor."""
        import vf1_family_tree_window as tree_window
        saved = load_tree_settings()
        if not hasattr(self, "tree_style"):
            self.tree_style = saved.get("style") or None
        if not hasattr(self, "tree_window"):
            self.tree_window = saved.get("window") or {}
        _documents, folders = self._save_folders()
        documents = save_backup.documents_folder()
        stock = documents / "LDW" / "Virtual Families" if documents is not None else None
        if stock is not None and stock.is_dir() and stock not in folders:
            folders.append(stock)
        return tree_window.open_family_tree(self, folders=folders)

    def _save_settings(self) -> None:
        """The Family Tree Maker's look and window, remembered for the next tree (the patcher's local settings)."""
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_tree_settings(getattr(self, "tree_style", None), getattr(self, "tree_window", None))

    # ------------------------------------------------------------------ Back Up Saves / Restore Saves
    #
    # The tools' windows follow the Virtual Villagers Fun Patcher's (src/vv_fun_patcher_gui.py): the same
    # titles, headings, wording, buttons, waits and result windows, with this game's own family wording.

    def _save_folders(self) -> tuple[Path | None, list[Path]]:
        """(Documents, the modded game's save folders found there)."""
        documents = save_backup.documents_folder()
        extra: list[str] = []
        output = clean_path_text(self.output_dir_var.get())
        if output:
            import vf1_save_folder      # each exe's save folder: its name cut at the first dot, as the game cuts it
            with contextlib.suppress(OSError):
                extra = [vf1_save_folder.exe_stem(p) for p in Path(output).glob("*.exe") if p.is_file()]
        return documents, save_backup.find_save_folders(documents, tuple(extra))

    def _refresh_saves_found(self) -> None:
        documents, folders = self._save_folders()
        if documents is None:
            text = T("gui.no_documents", "Windows did not report where your Documents folder is, so the save "
                     "folders cannot be found.")
        elif not folders:
            text = T("gui.no_save_folders", "No modded save folders were found in {folder}. A modded game makes its "
                     "save folder the first time it is played.", folder=documents / "LDW")
        else:
            import vf1_save_folder
            text = T("gui.save_folders_found", "Save folders found: {folders}",
                     folders=", ".join(vf1_save_folder.folder_label(f, folders) for f in folders))
        self.saves_found_var.set(text)

    def back_up_saves(self) -> None:
        """Let the player pick save folders, then pause the game (if running) and copy."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(T("gui.back_up_saves", "Back Up Saves"),
                                 T("gui.no_documents", "Windows did not report where your Documents folder is, so the "
                                   "save folders cannot be found."))
            return
        if not folders:
            messagebox.showinfo(
                T("gui.back_up_saves", "Back Up Saves"),
                T("gui.no_save_folders_for", "No modded save folders were found for {game} in {folder}.\n\nA modded "
                  "game makes its save folder the first time it is played.", game=T(TOOLS_GAME_TITLE),
                  folder=documents / "LDW"))
            return
        self._show_backup_chooser(folders)

    def _scrolling_dialog(self, title: str) -> tuple[tk.Toplevel, ttk.Frame]:
        """A dialog whose content scrolls both ways once it is larger than the window, both bars always shown
        (scrollable_frame: resizable, its smallest size a third of the opening size)."""
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.transient(self.root)
        return dialog, scrollable_frame(dialog, padding=16)

    def _hold(self, dialog: tk.Toplevel, focus: tk.Widget | None = None) -> None:
        """Hold the patcher behind a dialog (the main window stays inert while it is open).  The dialog opens where
        Windows puts a new window, as the Virtual Villagers patcher's do: a wide one centred on the patcher would
        start off the left of the screen."""
        dialog.update_idletasks()
        with contextlib.suppress(tk.TclError):
            dialog.grab_set()
        with contextlib.suppress(tk.TclError):
            (focus or dialog).focus_set()

    def _show_backup_chooser(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog(T("gui.back_up_saves", "Back Up Saves"))
        ttk.Label(frame, text=T("gui.backup_choose", "Choose the save folders to back up:"),
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=T("gui.backup_intro",
                   "Each folder is copied into a new dated folder inside it: <save folder>\\Backups\\<date and "
                   "time>, with the patcher's own files for each save ({data_folder}). If the "
                   "game is running it is paused for the copy and then resumes by itself. This game saves when you "
                   "quit normally and autosaves every 10 real-life minutes while running (even paused), so a backup "
                   "made while the game is running holds the family as of its last save or autosave; quit the game "
                   "normally first to be sure the latest state is backed up. Game speed is set to Paused in the "
                   "backup's family saves (your own saves are unchanged), so a restored backup opens paused and "
                   "never catches up on the time since it was made.", data_folder=vf1_save_layout.older_place("", "")),
            wraplength=640, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        ttk.Label(frame, text=T(TOOLS_GAME_TITLE)).pack(anchor="w", pady=(6, 0))
        choices: list[tuple[Path, tk.BooleanVar]] = []
        for folder in folders:
            label = folder.name
            if save_backup.running_game_count(folder):
                label = T("gui.backup_running", "{folder}   (running: will be paused for the copy)", folder=label)
            var = tk.BooleanVar(value=save_backup.is_patcher_save_folder(folder.name))
            ttk.Checkbutton(frame, text=label, variable=var).pack(anchor="w", padx=(14, 0))
            choices.append((folder, var))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def start() -> None:
            chosen = [folder for folder, var in choices if var.get()]
            if not chosen:
                messagebox.showinfo(T("gui.back_up_saves", "Back Up Saves"),
                                    T("gui.tick_one_folder", "Tick at least one save folder."), parent=dialog)
                return
            dialog.destroy()
            self._run_backups(chosen)

        ttk.Button(buttons, text=T("gui.back_up_selected", "Back Up Selected"), command=start).pack(side="left")
        ttk.Button(buttons, text=T("gui.cancel", "Cancel"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        dialog._vf1_choices = choices  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    def _run_with_wait(self, message: str, func: object) -> object:
        """Run ``func`` off the main thread behind the "Please wait" window showing ``message``; re-raise what
        it raised."""
        box: dict[str, object] = {}

        def target() -> None:
            try:
                box["value"] = func()
            except BaseException as exc:  # handed back to the caller below
                box["error"] = exc

        self._open_work_wait(message)
        try:
            thread = threading.Thread(target=target, daemon=True)
            thread.start()
            while thread.is_alive():
                with contextlib.suppress(tk.TclError):
                    self.root.update()
                time.sleep(WAIT_POLL_SECONDS)
        finally:
            self._close_work_wait()
            with contextlib.suppress(tk.TclError):      # the router's lines the tool logged on its thread (RouterLines)
                self._append_log("")
        if "error" in box:
            raise box["error"]  # type: ignore[misc]
        return box.get("value")

    def _run_backups(self, folders: list[Path]) -> list[tuple[Path, object, str | None]]:
        def work():
            outcomes = []
            for folder in folders:
                try:
                    outcomes.append((folder, save_backup.back_up_save_folder(folder), None))
                except (save_backup.BackupError, OSError) as exc:
                    outcomes.append((folder, None, patcher.shown_path(exc)))
            return outcomes

        outcomes = self._run_with_wait(T("gui.backing_up_wait", "Backing up saves…\n\nA running game is paused for "
                                         "the copy."), work)
        made = sum(1 for _folder, result, _error in outcomes if result is not None)
        self.status_var.set(T("gui.backed_up_status", "Back Up Saves: {made} of {count} save folder(s) backed up.",
                              made=made, count=len(outcomes)))
        self._show_backup_results(outcomes)
        return outcomes

    def _show_backup_results(self, outcomes) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog(T("gui.back_up_saves", "Back Up Saves"))
        for folder, result, error in outcomes:
            ttk.Label(frame, text=folder.name, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))
            if result is None:
                ttk.Label(frame, text=T("gui.not_backed_up", "NOT backed up: {error}", error=error), wraplength=640,
                          justify="left", foreground="#a01010").pack(anchor="w", padx=(14, 0))
                continue
            lines = [
                T("gui.backed_up_files", "Backed up {count} file(s), {size}; every copy was checked against the "
                  "original (size and SHA-256).", count=result.file_count,
                  size=save_backup.describe_size(result.total_bytes)),
                T("gui.backup_folder_line", "Backup folder: {folder}", folder=result.backup_folder),
            ]
            if result.paused_slots:
                lines.append(T("gui.backup_paused_slots", "Game speed set to Paused in the backup's {saves} (your own "
                               "saves are unchanged), so a restored backup opens paused and never catches up on the "
                               "time since it was made.", saves=", ".join(result.paused_slots)))
            for name, why in result.not_paused:
                lines.append(T("gui.backup_not_paused", "Not set to Paused in the backup: {name} -- {why}. That copy "
                               "is exactly as your save is.", name=name, why=why))
            lines.append(
                T("gui.backup_game_was_running", "The game was running: it was paused for the copy and has resumed. "
                  "The backup holds the family as of its last save (the game saves by itself every 10 minutes, and "
                  "when you quit it normally).")
                if result.paused
                else T("gui.backup_game_not_running", "The game was not running."))
            ttk.Label(frame, text="\n".join(lines), wraplength=640, justify="left").pack(anchor="w", padx=(14, 0))
            if result.resume_problems:
                ttk.Label(
                    frame,
                    text=T("gui.backup_not_resumed", "The backup is complete, but the game could not be resumed: "
                           "{problems}. If it stays frozen, close it from Task Manager; the backup above is safe.",
                           problems="; ".join(result.resume_problems)),
                    wraplength=640, justify="left", foreground="#a01010").pack(anchor="w", padx=(14, 0))
            self._link(frame, T("gui.open_backup_folder", "Open Backup Folder"),
                       lambda path=result.backup_folder: self._open_folder(path)).pack(
                anchor="w", padx=(14, 0), pady=(2, 0))
            # Details...: what each family save in this backup holds (vf1_backup_details_window; read-only).
            self._link(frame, T("gui.details_link", "Details..."),
                       lambda f=folder, path=result.backup_folder: self._backup_details(dialog, f, path)).pack(
                anchor="w", padx=(14, 0), pady=(2, 0))
        ttk.Button(frame, text=T("gui.close", "Close"), command=dialog.destroy).pack(pady=(16, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    def _backup_details(self, parent: tk.Toplevel, folder: Path, backup: Path) -> tk.Toplevel | None:
        """The Backups window (Details...) at ``backup`` in ``folder``: what each family save in it holds."""
        import vf1_backup_details_window
        return vf1_backup_details_window.show_backup_details(parent, self._save_folders()[1], folder, backup)

    def backups(self) -> tk.Toplevel | None:
        """Backups... (the Tools tab; the Virtual Villagers patcher's Backups... button,
        vv_backup_details_window.show_backup_details(app, None)): every backup of the save folders found, at the first
        folder and its newest backup.  Read-only."""
        import vf1_backup_details_window
        return vf1_backup_details_window.show_backup_details(self.root, self._save_folders()[1])

    def _open_folder(self, path: Path) -> None:
        """Open a folder (a file's own folder) in Explorer, or say it is not there."""
        target = Path(path).expanduser()
        if lp.long_path(target).is_file():
            target = target.parent
        if not lp.long_path(target).is_dir():
            self.status_var.set(T("gui.folder_not_found", "Folder not found: {folder}", folder=target))
            messagebox.showerror(T("gui.cannot_open_folder", "Cannot open folder"), self.status_var.get())
            return
        self._open_path(str(target))

    def restore_saves(self) -> None:
        """List the backups of the modded game's saves so the player can restore or delete one."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(T("gui.restore_saves", "Restore Saves"),
                                 T("gui.no_documents", "Windows did not report where your Documents folder is, so the "
                                   "save folders cannot be found."))
            return
        if not any(save_backup.list_backups(folder) for folder in folders):
            messagebox.showinfo(T("gui.restore_saves", "Restore Saves"),
                                T("gui.no_backups_yet", "There are no backups of {game} yet.\n\nUse Back Up Saves to "
                                  "make one.", game=T(TOOLS_GAME_TITLE)))
            return
        self._show_restore_window(folders)

    @staticmethod
    def _backup_families(info) -> dict[int, str]:
        """Each slot the backup holds, with the family's name in the backup's own save (a long one in its Long Paths
        folder, save_backup.long_places)."""
        names = {slot.slot: slot.name for slot in rename_family.read_slots(Path(info.path),
                                                                           save_backup.long_places(Path(info.path)))}
        return {slot: names.get(slot) or T("gui.no_name", "(no name)") for slot in info.slots}

    def _show_restore_window(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog(T("gui.restore_saves", "Restore Saves"))
        ttk.Label(frame, text=T("gui.restore_choose", "Choose a backup to restore:"),
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=T("gui.restore_intro",
                   "Newest first. The game must be closed: quit it from its own menu before restoring. Your saves as "
                   "they are now are backed up first, as \"<date> Before Restore\", so a restore can be "
                   "undone."),
            wraplength=700, justify="left",
        ).pack(anchor="w", pady=(4, 8))
        backups_box, listbox = scrolled_listbox(frame, width=110, height=12, exportselection=False)
        backups_box.pack(fill="both", expand=True)
        details = ttk.Label(frame, text="", wraplength=700, justify="left")
        details.pack(anchor="w", pady=(6, 0))
        scope = tk.StringVar(value="whole")
        slot_choice = tk.StringVar()
        options = ttk.Frame(frame)
        options.pack(anchor="w", pady=(8, 0))
        ttk.Radiobutton(options, text=T("gui.restore_whole", "The whole save folder"), value="whole",
                        variable=scope).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(options, text=T("gui.restore_one_slot", "One save slot only:"), value="slot",
                        variable=scope).grid(row=1, column=0, sticky="w")
        slots = ttk.Combobox(options, textvariable=slot_choice, state="readonly", width=50)
        slots.grid(row=1, column=1, sticky="w", padx=(8, 0))
        entries: list[tuple[Path, object, dict[int, str]]] = []
        slot_numbers: list[int] = []            # the slot of each choice in the drop-down, in its order

        def describe(folder: Path, info, families: dict[int, str]) -> str:
            saves = (", ".join(T("gui.save_slot_name", "Save {slot}: {name}", slot=slot, name=name)
                               for slot, name in families.items())
                     or T("gui.no_family_saves", "no family saves"))
            variant = folder.name.removeprefix(TOOLS_GAME_TITLE + " - ")     # the folder's own name: never translated
            return T("gui.restore_entry", "{label}   [{variant}]   {saves}   {count} files, {size}", label=info.label,
                     variant=variant, saves=saves, count=info.file_count, size=save_backup.describe_size(info.size))

        def refresh() -> None:
            entries.clear()
            listbox.delete(0, "end")
            listed = [(folder, info) for folder in folders for info in save_backup.list_backups(folder)]
            listed.sort(key=lambda item: item[1].when, reverse=True)
            for folder, info in listed:
                families = self._backup_families(info)
                entries.append((folder, info, families))
                listbox.insert("end", describe(folder, info, families))
            if entries:
                listbox.selection_set(0)
            selected()

        def current():
            chosen = listbox.curselection()
            return entries[chosen[0]] if chosen else None

        def selected(_event=None) -> None:
            item = current()
            if item is None:
                details.configure(text="")
                slots.configure(values=[])
                slot_choice.set("")
                slot_numbers.clear()
                return
            _folder, info, families = item
            details.configure(text=T("gui.backup_folder_line", "Backup folder: {folder}", folder=info.path))
            slot_numbers[:] = list(families)
            values = [T("gui.save_slot_name", "Save {slot}: {name}", slot=slot, name=name)
                      for slot, name in families.items()]
            slots.configure(values=values)
            slot_choice.set(values[0] if values else "")

        def chosen_slot():
            if scope.get() != "slot":
                return None
            index = slots.current()             # the choice's place in the drop-down, not its words
            if index < 0 or index >= len(slot_numbers):
                return False
            return slot_numbers[index]

        def restore() -> None:
            item = current()
            if item is None:
                return
            slot = chosen_slot()
            if slot is False:
                messagebox.showinfo(T("gui.restore_saves", "Restore Saves"),
                                    T("gui.restore_no_family_save", "This backup holds no family save to choose."),
                                    parent=dialog)
                return
            self._run_restore(dialog, item[0], item[1], slot)
            # The "Please wait" window held the patcher and let it go on closing; hold it again, so the main
            # window stays inert behind this one, as it was before the restore.
            if dialog.winfo_exists():
                with contextlib.suppress(tk.TclError):
                    dialog.grab_set()
                refresh()

        def delete() -> None:
            item = current()
            if item is None:
                return
            folder, info, families = item
            if not messagebox.askyesno(
                T("gui.delete_backup", "Delete Backup"),
                T("gui.delete_backup_question", "Delete this backup permanently?\n\n{backup}\n\n{path}\n\n"
                  "Your current saves are not affected.", backup=describe(folder, info, families), path=info.path),
                parent=dialog,
            ):
                return
            try:
                save_backup.delete_backup(folder, info.path)
            except (save_backup.BackupError, OSError) as exc:
                messagebox.showerror(T("gui.delete_backup", "Delete Backup"), patcher.shown_path(exc), parent=dialog)
            refresh()

        listbox.bind("<<ListboxSelect>>", selected)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T("gui.restore_button", "Restore..."), command=restore).pack(side="left")
        ttk.Button(buttons, text=T("gui.delete_backup_button", "Delete Backup..."), command=delete).pack(
            side="left", padx=(8, 0))
        # Details...: what each family save in the chosen backup holds (vf1_backup_details_window; read-only).
        def show_details() -> None:
            item = current()
            if item is not None:
                import vf1_backup_details_window
                vf1_backup_details_window.show_backup_details(dialog, folders, item[0], item[1].path)

        ttk.Button(buttons, text=T("gui.details_link", "Details..."), command=show_details).pack(side="left",
                                                                                                 padx=(8, 0))
        dialog._vf1_details = show_details  # type: ignore[attr-defined]
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        dialog._vf1_listbox = listbox  # type: ignore[attr-defined]
        dialog._vf1_restore = restore  # type: ignore[attr-defined]
        dialog._vf1_delete = delete  # type: ignore[attr-defined]
        dialog._vf1_scope = scope  # type: ignore[attr-defined]
        dialog._vf1_slot_choice = slot_choice  # type: ignore[attr-defined]
        refresh()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    def _run_restore(self, parent: tk.Toplevel, folder: Path, info, slot: int | None) -> bool:
        """Confirm exactly what will change, then restore with the game closed. True if it restored."""
        if save_backup.running_game_count(folder):
            messagebox.showerror(
                T("gui.restore_saves", "Restore Saves"),
                T("gui.restore_game_running", "{exe} is running.\n\nQuit the game from its own menu first, then "
                  "restore: a running game writes its family over the restored save the next time it saves (by itself "
                  "every 10 minutes, or when it quits). Nothing was changed.", exe=save_backup.game_exe_name(folder)),
                parent=parent)
            return False
        try:
            # Hashes both copies of every file, which can take a while: off the main thread, behind the wait.
            plan = self._run_with_wait(T("gui.checking_backup_wait", "Checking the backup…"),
                                       lambda: save_backup.plan_restore(folder, info.path, slot))
        except (save_backup.BackupError, OSError) as exc:
            messagebox.showerror(T("gui.restore_saves", "Restore Saves"), patcher.shown_path(exc), parent=parent)
            return False
        if plan.changes == 0:
            messagebox.showinfo(T("gui.restore_saves", "Restore Saves"),
                                T("gui.restore_nothing", "Your saves already match this backup; there is nothing to "
                                  "restore."), parent=parent)
            return False
        what = (T("gui.restore_what_whole", "the whole save folder") if slot is None
                else T("gui.restore_what_slot", "Save {slot} only", slot=slot))
        lines = ([T("gui.restore_replace_line", "Replace: {path}", path=path) for path in plan.replace]
                 + [T("gui.restore_add_line", "Add: {path}", path=path) for path in plan.add]
                 + [T("gui.restore_remove_line", "Remove: {path}", path=path) for path in plan.remove]
                 + [restore_note_line(each, plan.note_kinds.get(each, [0, 1])) for each in plan.note_slots])
        shown = "\n".join(lines[:20])
        if len(lines) > 20:
            shown += "\n" + T("gui.restore_and_more", "... and {count} more", count=len(lines) - 20)
        if not messagebox.askyesno(
            T("gui.restore_saves", "Restore Saves"),
            T("gui.restore_confirm", "Restore {what} of {folder} from the backup of {backup}?\n\n"
              "{replaced} file(s) will be replaced, {added} added and {removed} removed:"
              "\n\n{files}\n\nYour saves as they are now are backed up first, so this can be undone.",
              what=what, folder=folder.name, backup=info.label, replaced=len(plan.replace), added=len(plan.add),
              removed=len(plan.remove), files=shown),
            parent=parent,
        ):
            return False
        try:
            result = self._run_with_wait(T("gui.restoring_wait", "Restoring saves…"),
                                         lambda: save_backup.restore_backup(folder, info.path, slot))
        except (save_backup.BackupError, OSError) as exc:
            self.status_var.set(T("gui.restore_incomplete", "Restore Saves: the restore did not complete."))
            messagebox.showerror(T("gui.restore_saves", "Restore Saves"), patcher.shown_path(exc), parent=parent)
            return False
        undo = ("\n\n" + T("gui.restore_undo", "Your saves from before the restore are in:\n{folder}",
                           folder=result.before_restore.backup_folder)
                if result.before_restore else "")
        self.status_var.set(T("gui.restored_status", "Restore Saves: {folder} restored from {backup}.",
                              folder=folder.name, backup=info.label))
        self._log_history_links(E("gui.restore_saves", "Restore Saves"), folder,
                                save_backup.restored_slots(result.plan))
        messagebox.showinfo(
            T("gui.restore_saves", "Restore Saves"),
            T("gui.restored", "Restored {what} from the backup of {backup}: every file was checked against the "
              "backup.{undo}", what=what, backup=info.label, undo=undo),
            parent=parent)
        return True

    # ------------------------------------------------------------------ Rename Family

    def rename_family(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then type the new name (the Virtual Villagers patcher's Rename Tribe).

        The family list is read from the saves and is only for choosing; the counter and every refusal come from
        vf1_rename_family. The rename itself runs off the main thread."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(T("gui.rename_family", "Rename Family"),
                                 T("gui.no_documents", "Windows did not report where your Documents folder is, so the "
                                   "save folders cannot be found."))
            return None
        folders = [folder for folder in folders if any(s.name is not None for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                T("gui.rename_family", "Rename Family"),
                T("gui.no_family_saves_found", "No modded family saves were found in {folder}.\n\nStart a family in "
                  "the modded game first; it makes its save folder then.", folder=documents / "LDW"))
            return None
        return self._show_rename_dialog(folders)

    def _show_rename_dialog(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog(T("gui.rename_family", "Rename Family"))
        ttk.Label(
            frame,
            text=T("gui.rename_intro",
                   "Changes the family's name inside its save. The game must be closed: it saves by itself every 10 "
                   "minutes and when you quit it, "
                   "which would put the old name back. The save folder is backed up first, into <save folder>\\Backups"
                   "\\<date and time> Before Rename, and the family's Family History log gets one line "
                   "noting the new name."),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        name_var = tk.StringVar()
        counter_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": []}

        ttk.Label(frame, text=T("gui.save_folder_label", "Save folder:")).grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text=T("gui.family_label", "Family:")).grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text=T("gui.new_name_label", "New name:")).grid(row=3, column=0, sticky="w", pady=(8, 0))
        name_entry = ttk.Entry(frame, textvariable=name_var, width=36)
        name_entry.grid(row=3, column=1, sticky="w", pady=(8, 0))
        counter = ttk.Label(frame, textvariable=counter_var)
        counter.grid(row=3, column=2, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        note_var = tk.StringVar()           # a name the save keeps as a short form: allowed, and what the game shows
        ttk.Label(frame, textvariable=note_var, wraplength=560, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w")
        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, columnspan=3, sticky="w", pady=(12, 0))
        rename_button = ttk.Button(buttons, text=T("gui.rename_button", "Rename"))
        rename_button.pack(side="left")
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf1_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def refresh_check(*_args) -> None:
            name = name_var.get()
            counter_var.set(rename_family.room_text(name))
            counter.configure(foreground="#a01010" if rename_family.room_used(name) > rename_family.MAX_LENGTH else "")
            info = chosen_slot()
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), info))
            problem = None
            if folder() is None:
                problem = T("gui.no_save_folder_found", "No save folder was found for this game.")
            elif info is None:
                problem = T("gui.choose_family", "Choose a family.")
            elif info.problem:
                problem = info.problem
            elif name:
                problem = rename_family.name_problem(name)
                if problem is None and name == info.name:
                    problem = T("gui.already_name", "That is already this family's name.")
            problem_var.set(problem or "")
            note_var.set(rename_family.long_name_note(name) if problem is None else "")
            ok = problem is None and bool(name)
            rename_button.configure(state="normal" if ok else "disabled")

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
            refresh_check()

        def start() -> None:
            info = chosen_slot()
            where = folder()
            if info is None or where is None:
                return
            new_name = name_var.get()
            problem = rename_family.name_problem(new_name)
            if problem is not None:
                messagebox.showerror(T("gui.rename_family", "Rename Family"), problem, parent=dialog)
                return
            if not messagebox.askyesno(
                    T("gui.rename_family", "Rename Family"),
                    T("gui.rename_confirm", "Rename \"{old}\" (Save {slot}) in {folder} to \"{new}\"?\n\n"
                      "The save folder is backed up first.", old=info.name or T("gui.no_name", "(no name)"),
                      slot=info.slot, folder=where.name, new=new_name), parent=dialog):
                return
            try:
                result = self._run_with_wait(
                    T("gui.renaming_wait", "Renaming the family…\n\nThe save folder is backed up first."),
                    lambda: rename_family.rename_family(where, info.slot, new_name))
            except (rename_family.RenameError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(T("gui.rename_nothing", "Rename Family: nothing was renamed."))
                messagebox.showerror(T("gui.rename_family", "Rename Family"), patcher.shown_path(exc), parent=dialog)
                load_slots()
                return
            old = result.old_name or T("gui.no_name", "(no name)")
            self.status_var.set(T("gui.renamed_status", "Rename Family: {old} is now {new}.", old=old,
                                  new=result.new_name))
            self._log_history_links(E("gui.rename_family", "Rename Family"), where, [info.slot])
            matched = (" " + T("gui.renamed_children", "{count} Children file(s) matched to the renamed save.",
                               count=len(result.rematched)) if result.rematched else "")
            messagebox.showinfo(
                T("gui.rename_family", "Rename Family"),
                T("gui.renamed", "\"{old}\" is now \"{new}\" (Save {slot}, {folder}).\n\n{changed} save file(s) "
                  "changed and read back; {notes} log(s) noted the rename.", old=old, new=result.new_name,
                  slot=result.slot, folder=where.name, changed=len(result.changed), notes=len(result.notes))
                + matched
                + "\n\n" + T("gui.backup_line", "Backup: {folder}", folder=result.backup.backup_folder),
                parent=dialog)
            name_var.set("")
            load_slots()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            refresh_check()

        rename_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", refresh_check)
        name_var.trace_add("write", refresh_check)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog._vf1_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf1_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf1_slot_list = slot_list  # type: ignore[attr-defined]
        dialog._vf1_name_var = name_var  # type: ignore[attr-defined]
        dialog._vf1_note_var = note_var  # type: ignore[attr-defined]
        dialog._vf1_counter_var = counter_var  # type: ignore[attr-defined]
        dialog._vf1_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf1_rename_button = rename_button  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        dialog._vf1_choose = choose  # type: ignore[attr-defined]
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog, focus=name_entry)
        return dialog

    # ------------------------------------------------------------------ Check Saves & Logs / Repair Saves & Logs
    #
    # The Virtual Villagers patcher's two log tools (its src/vv_fun_patcher_gui.py _log_tool): the same picker, the same
    # report with its four verdicts, and Repair's checklist; vf1_log_tools does the work.

    def check_saves_and_logs(self) -> tk.Toplevel | None:
        """Check Saves & Logs: pick a save folder and a family, then read every file kept for it (nothing is written)."""
        return self._log_tool(repair=False)

    def repair_saves_and_logs(self) -> tk.Toplevel | None:
        """Repair Saves & Logs: pick a save folder and a family; with the game closed, tick what to repair."""
        return self._log_tool(repair=True)

    def _log_tool(self, repair: bool) -> tk.Toplevel | None:
        title = (T("gui.repair_logs", "Repair Saves & Logs") if repair
                 else T("gui.check_logs", "Check Saves & Logs"))
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(title, T("gui.no_documents", "Windows did not report where your Documents folder is, "
                                          "so the save folders cannot be found."))
            return None
        # any family with a save file, even one this tool cannot read: Check reports what is wrong with it
        folders = [folder for folder in folders
                   if any(_has_save(folder, s) for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                title,
                T("gui.no_family_saves_found", "No modded family saves were found in {folder}.\n\nStart a family in "
                  "the modded game first; it makes its save folder then.", folder=documents / "LDW"))
            return None
        return self._show_log_tool_dialog(folders, repair)

    def _show_log_tool_dialog(self, folders: list[Path], repair: bool) -> tk.Toplevel:
        title = (T("gui.repair_logs", "Repair Saves & Logs") if repair
                 else T("gui.check_logs", "Check Saves & Logs"))
        dialog, frame = self._scrolling_dialog(title)
        if repair:
            intro = T("gui.repair_logs_intro",
                      "Puts right what is confirmed wrong in a family's save and the patcher's files for it, where that "
                      "can be done safely: you tick what to repair. The game must be closed. The save folder is backed "
                      "up first, into <save folder>\\Backups\\<date and time> Before Repair.")
        else:
            intro = T("gui.check_logs_intro",
                      "Checks every log and data file the patcher keeps for one family against its save, and shows "
                      "what agrees and what does not. It only reads: nothing is changed, so the game may be running.")
        ttk.Label(frame, text=intro, wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w",
                                                                         pady=(0, 10))
        folder_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": []}
        ttk.Label(frame, text=T("gui.save_folder_label", "Save folder:")).grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text=T("gui.family_label", "Family:")).grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
        go_button = ttk.Button(buttons, text=T("gui.link.repair_logs", "Repair Saves & Logs...") if repair
                               else T("gui.check_button", "Check"))
        go_button.pack(side="left")
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf1_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen():
            picked = slot_list.curselection()
            info = state["slots"][picked[0]] if picked else None
            where = folder()
            return info if info is not None and where is not None and _has_save(where, info) else None

        def refresh(*_args) -> None:
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), chosen()))
            problem = None
            if folder() is None:
                problem = T("gui.no_save_folder_found", "No save folder was found for this game.")
            elif chosen() is None:
                problem = T("gui.choose_family", "Choose a family.")
            problem_var.set(problem or "")
            go_button.configure(state="normal" if problem is None else "disabled")

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if info.name is not None), None)
                if first is None:
                    first = next((n for n, info in enumerate(state["slots"]) if _has_save(where, info)), None)
                if first is not None:
                    slot_list.selection_set(first)
            refresh()

        def start() -> None:
            info, where = chosen(), folder()
            if info is None or where is None:
                return
            if repair:
                self._repair_logs(dialog, where, info)
            else:
                self._check_logs(dialog, where, info)

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            refresh()

        go_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", refresh)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog._vf1_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf1_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf1_slot_list = slot_list  # type: ignore[attr-defined]
        dialog._vf1_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf1_go_button = go_button  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        dialog._vf1_choose = choose  # type: ignore[attr-defined]
        dialog._vf1_refresh = refresh  # type: ignore[attr-defined]   # its line again, after answers are kept
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    # ------------------------------------------------------------------ Write Family Roster
    #
    # The Virtual Villagers patcher's Village Population roster (vf1_family_roster), written when asked: the same picker
    # as Check Saves & Logs, then one file for the chosen family in Save <N>\Logs\Family Roster.

    def write_family_roster(self) -> tk.Toplevel | None:
        """Write Family Roster: pick a save folder and a family, then write its roster (the save is only read)."""
        title = T("gui.family_roster", "Write Family Roster")
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(title, T("gui.no_documents", "Windows did not report where your Documents folder is, "
                                          "so the save folders cannot be found."))
            return None
        folders = [folder for folder in folders
                   if any(_has_save(folder, s) for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                title,
                T("gui.no_family_saves_found", "No modded family saves were found in {folder}.\n\nStart a family in "
                  "the modded game first; it makes its save folder then.", folder=documents / "LDW"))
            return None
        return self._show_roster_dialog(folders)

    def _show_roster_dialog(self, folders: list[Path]) -> tk.Toplevel:
        title = T("gui.family_roster", "Write Family Roster")
        dialog, frame = self._scrolling_dialog(title)
        ttk.Label(frame, text=T("gui.family_roster_intro",
                                "Writes one text file listing the family members living at home in the chosen save "
                                "(only the living, as the Virtual Villagers roster; the departed stay in the logs and on "
                                "the family tree): name, age, sex, head and body, parents, spouse, career, skin tone and "
                                "whether they were revived. It goes in <save folder>\\Patcher\\Save <N>\\Logs, as "
                                "Roster.txt, replacing the one written before. The save is only read, so "
                                "the game may be running."),
                  wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": []}
        ttk.Label(frame, text=T("gui.save_folder_label", "Save folder:")).grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text=T("gui.family_label", "Family:")).grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
        go_button = ttk.Button(buttons, text=T("gui.family_roster", "Write Family Roster"))
        go_button.pack(side="left")
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen():
            picked = slot_list.curselection()
            info = state["slots"][picked[0]] if picked else None
            where = folder()
            return info if info is not None and where is not None and _has_save(where, info) else None

        def refresh(*_args) -> None:
            problem = None
            if folder() is None:
                problem = T("gui.no_save_folder_found", "No save folder was found for this game.")
            elif chosen() is None:
                problem = T("gui.choose_family", "Choose a family.")
            problem_var.set(problem or "")
            go_button.configure(state="normal" if problem is None else "disabled")

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if info.name is not None), None)
                if first is None:
                    first = next((n for n, info in enumerate(state["slots"]) if _has_save(where, info)), None)
                if first is not None:
                    slot_list.selection_set(first)
            refresh()

        def start() -> None:
            info, where = chosen(), folder()
            if info is None or where is None:
                return
            try:
                written = self._run_with_wait(T("gui.family_roster_wait", "Writing the family roster…\n\nThe save is "
                                                "only read."), lambda: family_roster.write_roster(where, info.slot))
            except (family_roster.gen.GenealogyError, OSError) as exc:
                self._regrab(dialog)
                self._show_error(lambda tr: tr("gui.family_roster_failed", "Write Family Roster: {who} (Save {slot}): "
                                               "the roster was not written. {error}", who=_who(info), slot=info.slot,
                                               error=patcher.shown_path(exc)))
                messagebox.showerror(title, T("gui.family_roster_failed", "Write Family Roster: {who} (Save {slot}): "
                                              "the roster was not written. {error}", who=_who(info), slot=info.slot,
                                              error=patcher.shown_path(exc)), parent=dialog)
                return
            self._regrab(dialog)
            self.status_var.set(T("gui.family_roster_status", "Write Family Roster: {who} (Save {slot}): {count} "
                                  "family {count: one=member | other=members} written.", who=_who(info),
                                  slot=info.slot, count=written.people))
            self._append_log(family_roster.describe(written) + "\n")
            messagebox.showinfo(title, T("gui.family_roster_written", "The family roster of {who} (Save {slot}) lists "
                                         "{count} family {count: one=member | other=members}.\n\n{path}",
                                         who=_who(info), slot=info.slot, count=written.people,
                                         path="\n".join(str(p) for p in written.paths)), parent=dialog)

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            refresh()

        go_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", refresh)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog._vf1_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf1_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf1_slot_list = slot_list  # type: ignore[attr-defined]
        dialog._vf1_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf1_go_button = go_button  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        dialog._vf1_choose = choose  # type: ignore[attr-defined]
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    def _check_logs_changed(self) -> None:
        """The "Check logs automatically" box: remembered, and written into the game the next time it is patched."""
        on = bool(self.check_logs_var.get())
        self.status_var.set(T(CHECK_LOGS_ON_STATUS) if on else T(CHECK_LOGS_OFF_STATUS))
        with contextlib.suppress(OSError):
            save_check_logs_automatically(on)

    def _regrab(self, window: tk.Misc) -> None:
        """Give the grab back to a dialog after a window it opened closes (the patcher stays inert behind it)."""
        with contextlib.suppress(tk.TclError):
            if window.winfo_exists():
                window.grab_set()

    def _check_logs(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel | None:
        """Run the read-only checker off the main thread and show its report."""
        try:
            result = self._run_with_wait(T("gui.checking_logs_wait", "Checking the logs…\n\nNothing is changed."),
                                         lambda: log_tools.check(folder, info.slot))
        except (log_tools.LogToolError, OSError) as exc:
            self._regrab(parent)
            self.status_var.set(T("gui.check_logs_failed", "Check Saves & Logs: the logs could not be checked."))
            messagebox.showerror(T("gui.check_logs", "Check Saves & Logs"), patcher.shown_path(exc), parent=parent)
            return None
        self._regrab(parent)
        self.status_var.set(T("gui.check_logs_status", "Check Saves & Logs: {who}: {summary}", who=_who(info),
                              summary=result.summary))
        return self._show_log_report(parent, folder, info, result)

    def _show_log_report(self, parent: tk.Toplevel, folder: Path, info, result) -> tk.Toplevel:
        """The checker's report, in a scrollable read-only window."""
        window = tk.Toplevel(parent)
        window.title(T("gui.check_logs_report_title", "Check Saves & Logs - {who} (Save {slot})", who=_who(info),
                       slot=info.slot))
        window.transient(parent)
        # The window's page, both scroll bars always shown (the owner, 2026-12-12); the report in it has its own.
        frame = window_page(window, padding=12)
        ttk.Label(frame, text=T("gui.check_logs_report_heading", "{folder}\n{who}: {summary}", folder=folder.name,
                                who=_who(info), summary=result.summary), font=("Segoe UI", 10, "bold"),
                  wraplength=760, justify="left").pack(anchor="w")
        ttk.Label(
            frame,
            text=T("gui.check_logs_verdicts",
                   "OK: agrees with the save.  WRONG: confirmed wrong (\"repairable\" says whether Repair Saves & Logs "
                   "can put it right).  NOTE: a difference that is not proof of an error, or something left as it is "
                   "on purpose.  UNCHECKED: nothing to check it against, or it could not be read."),
            wraplength=760, justify="left",
        ).pack(anchor="w", pady=(4, 8))
        body, text = scroll_both.scrolled(frame, tk.Text, wrap="word", width=110, height=30)
        body.pack(fill="both", expand=True)
        text.tag_configure("WRONG", foreground="#a01010")
        text.tag_configure("file", font=("Segoe UI", 9, "bold"))
        for line, look in result.tagged:        # each line's tag from its kind (log_tools), never from its words
            text.insert("end", line + "\n", look if look in ("file", "WRONG") else ())
        text.insert("end", f"\n{result.summary}\n", "file")
        text.configure(state="disabled")

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        ttk.Button(frame, text=T("gui.close", "Close"), command=close).pack(anchor="e", pady=(8, 0))
        window._vf1_text = text  # type: ignore[attr-defined]
        window._vf1_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        open_page_window(window, frame)
        self._hold(window)
        return window

    def _repair_logs(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel | None:
        """Repair one family's saves and logs, with the game closed: the checklist the player ticks."""
        exe = save_backup.game_exe_name(folder)
        if save_backup.running_game_count(folder):
            messagebox.showerror(
                T("gui.repair_logs", "Repair Saves & Logs"),
                T("gui.repair_game_running", "{exe} is running.\n\nQuit the game first (from its own menu), then "
                  "choose Repair Saves & Logs again. Repair Saves & Logs never pauses or closes a game. Nothing was "
                  "changed.", exe=exe), parent=parent)
            return None
        def look():
            # The checker, then the read-only reconciliation whose questions the checklist asks (the Virtual
            # Villagers patcher's "reconcile" kind): one that cannot run is said in the checklist, never an error.
            checked = log_tools.check(folder, info.slot)
            try:
                return checked, vf1_reconcile.reconcile(folder, info.slot)
            except (vf1_reconcile.ReconcileError, OSError, ValueError, KeyError, IndexError, struct.error) as exc:
                return checked, exc

        try:
            result, rec = self._run_with_wait(T("gui.checking_logs_wait_yet", "Checking the logs…\n\nNothing is "
                                                "changed yet."), look)
        except (log_tools.LogToolError, OSError) as exc:
            self._regrab(parent)
            self.status_var.set(T("gui.repair_check_failed", "Repair Saves & Logs: the logs could not be checked; "
                                  "nothing was changed."))
            messagebox.showerror(T("gui.repair_logs", "Repair Saves & Logs"), patcher.shown_path(exc), parent=parent)
            return None
        self._regrab(parent)
        if not result.repairs:
            self.status_var.set(T("gui.repair_nothing", "Repair Saves & Logs: {who}: nothing to repair.",
                                  who=_who(info)))
        # The checklist always opens, as the Virtual Villagers patcher's does: it also holds Backups... and Game
        # speed..., and every kind is a row (one with nothing to do is shown disabled, with a gray note).
        return self._show_repair_checklist(parent, folder, info, result, rec)

    def _repair_list_dialog(self, parent: tk.Toplevel, title: str, lines: list[str]) -> tk.Toplevel:
        """A checklist row's whole list (the Virtual Villagers patcher's "Show the list..." window,
        _history_list_dialog): every line, in a scrolled read-only text, with Close."""
        window = tk.Toplevel(parent)
        window.title(T("gui.repair_list_title", "Repair Saves & Logs: {title}", title=title))
        window.transient(parent)
        # The window's page, both scroll bars always shown (the owner, 2026-12-12); the list in it has its own.
        frame = window_page(window, padding=12)
        ttk.Label(frame, text=T("gui.repair_list_heading", "{title} ({count}):", title=title, count=len(lines)),
                  wraplength=760, justify="left").pack(anchor="w", pady=(0, 8))
        body, text = scroll_both.scrolled(frame, tk.Text, wrap="word", width=110, height=30)
        body.pack(fill="both", expand=True)
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        ttk.Button(frame, text=T("gui.close", "Close"), command=close).pack(anchor="w", pady=(8, 0))
        window._vf1_text = text  # type: ignore[attr-defined]
        window._vf1_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        open_page_window(window, frame)
        self._hold(window)
        return window

    def _repair_game_speed(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel:
        """Game speed... in Repair Saves & Logs: the Game Speed window, at this save folder and family."""
        dialog = self._show_speed_dialog([folder])
        index = next((n for n, s in enumerate(game_speed.read_slots(folder)) if s.slot == info.slot), None)
        if index is not None:
            dialog._vf1_choose(index)  # type: ignore[attr-defined]
        dialog.bind("<Destroy>", lambda event: self._regrab(parent) if event.widget is dialog else None, add="+")
        return dialog

    def _repair_last_names(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel:
        """Choose... on Repair Saves & Logs' "Give last names" row (the Virtual Villagers patcher's Choose... on its
        "Give villagers last names" row, which opens its last names window): the Last Names window, at this save
        folder and family."""
        dialog = self._show_last_names_dialog([folder])
        index = next((n for n, s in enumerate(rename_family.read_slots(folder)) if s.slot == info.slot), None)
        if index is not None:
            dialog._vf1_choose(index)  # type: ignore[attr-defined]
        dialog.bind("<Destroy>", lambda event: self._regrab(parent) if event.widget is dialog else None, add="+")
        return dialog

    def _show_repair_checklist(self, parent: tk.Toplevel, folder: Path, info, result,
                               rec=None) -> tk.Toplevel | None:
        """`rec`: the read-only reconciliation (vf1_reconcile.Reconciliation) whose questions are asked here, the
        error it stopped on, or None (not run)."""
        title = T("gui.repair_logs", "Repair Saves & Logs")
        import vf1_number_names
        try:
            # Read before the window opens: while the note beside vf1last.dll cannot be read, the family's Number Names
            # file is not known (vf1_last_names.NoteUnreadable), and the window does not open.
            auto_on = vf1_number_names.read_auto(folder, info.slot)
            number_waiting = vf1_number_names.waiting_line(folder, info.slot)
        except OSError as exc:
            self._regrab(parent)
            self.status_var.set(T("gui.repair_check_failed", "Repair Saves & Logs: the logs could not be checked; "
                                  "nothing was changed."))
            messagebox.showerror(title, patcher.shown_path(exc), parent=parent)
            return None
        window, frame = self._scrolling_dialog(title)
        window.transient(parent)
        ttk.Label(frame, text=f"{folder.name}\n{_who(info)}: {result.summary}", font=("Segoe UI", 10, "bold"),
                  wraplength=640, justify="left").pack(anchor="w")
        ttk.Label(frame, text=T("gui.repair_intro", "Tick what to repair. The save folder is backed up first, into "
                                "<save folder>\\Backups\\<date and time> Before Repair; if anything fails, "
                                "every file is put back."),
                  wraplength=640, justify="left").pack(anchor="w", pady=(4, 8))
        ticks: list[tuple[str, tk.BooleanVar]] = []
        shown_rows: list[tuple[str, ttk.Checkbutton]] = []
        lists: dict[str, object] = {}
        # Number family members who share a name automatically (the Virtual Villagers patcher's tick, on by default):
        # the save's own setting, the "auto" line of its Number Names file (vf1_number_names). On, vf1numbers.dll
        # numbers a baby named like someone at home, and every Repair numbers the duplicates (the row below ticked and
        # held); off, nothing is numbered unless the row below is ticked. Kept when Repair is pressed.
        auto_var = tk.BooleanVar(master=window, value=auto_on)
        numbering: dict = {"var": None, "tick": None, "found": False, "forced": False}
        # The repairs of what is wrong; then what older records lack (the Virtual Villagers patcher's retroactive
        # additions) and the renames after them, in vf1_log_tools.KINDS order (the Virtual Villagers patcher's row
        # order), each kind ticked or not as its own default says. Every kind is a row: one with nothing to do is
        # disabled, with a gray note saying why (the Virtual Villagers patcher's checklist).
        heading = False
        for row in result.rows:
            if row.addition and not heading:
                heading = True
                ttk.Label(frame, text=T("gui.repair_additions", "Add what older records lack:"),
                          font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(12, 0))
            fix = row.fix
            if row.id == vf1_number_names.KIND_ID:
                auto_tick = ttk.Checkbutton(frame, variable=auto_var, text=T(
                    "gui.number_auto", "Number family members who share a name automatically (Soda I, Soda II...), "
                    "in the game and the logs"))
                auto_tick.pack(anchor="w", pady=(6, 0))
                waiting = number_waiting
                if waiting:                 # vf1last.dll could not make the new family's fresh file yet
                    ttk.Label(frame, text=waiting, foreground="#a01010", wraplength=640, justify="left").pack(
                        anchor="w", padx=(20, 0))
                shown_rows.append(("number_names_auto", auto_tick))
            var = tk.BooleanVar(master=window, value=(fix.default if fix is not None else row.questions > 0))
            line = ttk.Frame(frame)
            line.pack(anchor="w", pady=(6, 0))
            tick = ttk.Checkbutton(line, text=row.text, variable=var)
            tick.pack(side="left")
            shown_rows.append((row.id, tick))
            if row.id == vf1_number_names.KIND_ID:
                numbering.update(var=var, tick=tick, found=fix is not None)
            if row.id == "tree_last_names":
                # Choose... (the Virtual Villagers patcher's "Give villagers last names" row): the Last Names
                # window at this family, to choose each one's last name -- there even when nobody lacks one.
                choose_names = lambda: self._repair_last_names(window, folder, info)  # noqa: E731
                ttk.Button(line, text=T("gui.choose_button", "Choose…"), command=choose_names).pack(side="left",
                                                                                                   padx=(8, 0))
                window._vf1_choose_names = choose_names  # type: ignore[attr-defined]
            if fix is None and row.questions:
                # Nothing decided yet, a question for you (the Virtual Villagers patcher's row of a kind with only
                # questions): ticked, as its row is; the answers are given with Answer the questions... below.
                ticks.append((row.id, var))
                ttk.Label(frame, text=f"{row.label}: {row.note}", wraplength=620, justify="left",
                          foreground=GRAY_NOTE).pack(anchor="w", padx=(22, 0))
                continue
            if fix is None:
                tick.state(["disabled"])
                ttk.Label(frame, text=f"{row.label}: {row.note}", wraplength=620, justify="left",
                          foreground=GRAY_NOTE).pack(anchor="w", padx=(22, 0))
                continue
            ticks.append((fix.id, var))
            # At most PREVIEW_LINES lines, then "... and N more" and Show the list... (the Virtual Villagers
            # patcher's long previews).
            preview = list(fix.lines[:PREVIEW_LINES])
            if len(fix.lines) > PREVIEW_LINES:
                preview.append(T("gui.preview_more", "... and {count} more", count=len(fix.lines) - PREVIEW_LINES))
                show = (lambda title=fix.title, all_lines=list(fix.lines):
                        self._repair_list_dialog(window, title, all_lines))
                lists[fix.id] = show
                ttk.Button(line, text=T("gui.show_the_list", "Show the list…"), command=show).pack(side="left",
                                                                                                  padx=(8, 0))
            ttk.Label(frame, text="\n".join(preview), wraplength=620, justify="left",
                      foreground=GRAY_NOTE).pack(anchor="w", padx=(22, 0))

        def auto_changed(*_args) -> None:
            if numbering["var"] is None:
                return
            ticked, numbering["forced"] = auto_number_tick(auto_var.get(), numbering["found"],
                                                           numbering["var"].get(), numbering["forced"])
            if ticked != numbering["var"].get():
                numbering["var"].set(ticked)
            if numbering["found"]:
                numbering["tick"].state(["disabled"] if auto_var.get() else ["!disabled"])

        auto_var.trace_add("write", auto_changed)
        auto_changed()
        # This folder's backups and what each one holds (the Virtual Villagers patcher's Backups... row), read-only.
        backups_row = ttk.Frame(frame)
        backups_row.pack(anchor="w", pady=(12, 0))

        def backups() -> tk.Toplevel | None:
            import vf1_backup_details_window
            return vf1_backup_details_window.show_backup_details(window, self._save_folders()[1], folder)

        ttk.Button(backups_row, text=T("gui.backups_button", "Backups…"), command=backups).pack(side="left")
        ttk.Label(backups_row, text=T("gui.backups_row", "See every backup of this save folder: family members, "
                                      "generation, money, food, game speed, last saved and last played")).pack(
            side="left", padx=(8, 0))
        # The family's game speed (the Game Speed window, at this family).
        speed_row = ttk.Frame(frame)
        speed_row.pack(anchor="w", pady=(4, 0))
        speed_now = next((s.state.words(T) for s in game_speed.read_slots(folder)
                          if s.slot == info.slot and s.state is not None and not s.problem), None)
        speed = lambda: self._repair_game_speed(window, folder, info)  # noqa: E731
        ttk.Button(speed_row, text=T("gui.game_speed_button", "Game speed…"), command=speed).pack(side="left")
        ttk.Label(speed_row, text=(T("gui.repair_speed_now", "Set this family's game speed in its save: Paused or "
                                     "Normal (now {speed})", speed=speed_now) if speed_now else
                                   T("gui.repair_speed", "Set this family's game speed in its save: Paused or "
                                     "Normal"))).pack(side="left", padx=(8, 0))
        # The read-only reconciliation's questions (the Virtual Villagers patcher's "reconcile" kind of this checklist,
        # its Answer the questions... and Answered questions...; vf1_answered_questions). Each answer is kept when
        # Repair is pressed; "Don't know" is not, and is asked again. One answer is carried out, as the Virtual
        # Villagers patcher's is: "give the name back" (the save folder backed up first; vf1_answered_questions.answer).
        # (Until 2026-12-14: "An answer never changes the save or a log.")
        reconciled = rec if isinstance(rec, vf1_reconcile.Reconciliation) else None
        # ...and the checklist rows' own questions (Babies lost with their mother: the Virtual Villagers patcher's
        # plan_lost question; the owner's answer to Q47, "Ask like VV"), asked with them, each with its row's label.
        lost_asked = answered_questions.log_questions(result)
        lost_ids = {q.qid for q in lost_asked}
        lost_row = next((r for r in result.rows if r.id == log_tools.LOST_ID), None)
        asked = (answered_questions.questions(reconciled) if reconciled is not None else []) + lost_asked
        held = answered_questions.held_back(reconciled) if reconciled is not None else {}
        answers: dict[str, str] = {q.qid: q.default for q in asked}    # each choice's English
        answered_state: dict = {"changed": {}, "cleared": set(), "asked_again": set()}
        ttk.Label(frame, text=T("gui.repair_questions_heading_record", "Contradictions the read-only reconciliation "
                                "found (asked; your answers are kept and written in the Family History log; only "
                                "\"give the name back\" renames anyone, after a backup)"),
                  font=("Segoe UI", 9, "bold"), wraplength=640, justify="left").pack(anchor="w", pady=(12, 0))
        if isinstance(rec, Exception):
            questions_note = T("gui.repair_questions_failed", "The reconciliation could not run: {error}",
                               error=patcher.shown_path(rec))
        elif any(q.qid not in lost_ids for q in asked):
            questions_note = T("gui.repair_questions_note", "{count} contradiction(s) between the save, its older "
                               "copies and the Family History log. Answer them with the button below; \"Don't know "
                               "(leave it)\" changes nothing and asks again next time.",
                               count=len([q for q in asked if q.qid not in lost_ids]))
        elif lost_asked:
            questions_note = T("gui.repair_questions_no_contradiction", "No contradiction waits for your answer.")
        else:
            questions_note = T("gui.repair_questions_none", "No question waits for your answer.")
        if lost_asked:
            questions_note += " " + T("gui.repair_row_questions", "The rows above ask {count} question(s) too, with "
                                      "the same button: only \"Yes\" adds anything, when you press Repair (the save "
                                      "folder is backed up first).", count=len(lost_asked))
        ttk.Label(frame, text=questions_note, wraplength=620, justify="left", foreground=GRAY_NOTE).pack(
            anchor="w", padx=(22, 0))
        questions_row = ttk.Frame(frame)
        questions_row.pack(anchor="w", pady=(4, 0))
        kept_count = answered_questions.count(folder, info.slot)

        def answer_questions() -> tk.Toplevel:
            return self._repair_questions(window, asked, answers)

        def answered_list() -> tk.Toplevel | None:
            return self._answered_questions_dialog(window, folder, info, reconciled, asked, answers, answered_state,
                                                   answered_changed)

        questions_button = ttk.Button(questions_row, text=T("gui.answer_questions", "Answer the {count} question(s)…",
                                                            count=len(asked)), command=answer_questions)
        answered_button = ttk.Button(questions_row, text=T("gui.answered_questions", "Answered questions ({count})…",
                                                           count=kept_count), command=answered_list)
        if asked:
            questions_button.pack(side="left")
        answered_button.pack(side="left", padx=(8, 0) if asked else (0, 0))
        if not kept_count:
            answered_button.state(["disabled"])

        def answered_changed() -> None:
            # A question answered before and changed or cleared in Answered questions is asked again here.
            questions_button.configure(text=T("gui.answer_questions", "Answer the {count} question(s)…",
                                              count=len(asked)))
            if asked and not questions_button.winfo_ismapped():
                questions_button.pack(side="left", before=answered_button)
                answered_button.pack_configure(padx=(8, 0))
            elif not asked:
                questions_button.pack_forget()
                answered_button.pack_configure(padx=(0, 0))

        ttk.Label(frame, text=T("gui.answered_rule", "A question you leave at \"Don't know\" changes nothing and is "
                                "asked again; any other answer is kept and not asked again ({count} answered before, "
                                "not asked now). Answered questions lists them: change an answer or clear it there.",
                                count=len(held)),
                  foreground=GRAY_NOTE, wraplength=640, justify="left").pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(14, 0))

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        # The setting as the save keeps it, read again at each Repair: a change kept by an earlier Repair (or elsewhere)
        # is not reported again.
        numbering_now = {"on": auto_on}

        def keep_auto() -> str | None:
            """The numbering setting, when it was changed: its line for the report and the Run Log (also when it could
            not be kept: why), or None (unchanged)."""
            if auto_var.get() == numbering_now["on"]:
                return None
            try:
                changed = log_tools.save_number_auto(folder, info.slot, auto_var.get())
            except (log_tools.LogToolError, save_backup.BackupError, OSError) as exc:
                not_kept = T("gui.number_auto_not_kept", "The numbering setting was not kept. {error}",
                             error=patcher.shown_path(exc))
                messagebox.showerror(title, not_kept, parent=window)
                return not_kept
            numbering_now["on"] = auto_var.get()
            if not changed:
                return None
            return (T("gui.number_auto_on", "Number family members who share a name automatically: on.")
                    if auto_var.get() else
                    T("gui.number_auto_off", "Number family members who share a name automatically: off."))

        def answering() -> bool:
            """The reconciliation's questions answered, changed or cleared (the rows' questions: lost_given)."""
            return (any(not answered_questions.dont_know(answers.get(q.qid)) for q in asked if q.qid not in lost_ids)
                    or bool(answered_state["changed"]) or bool(answered_state["cleared"]))

        def lost_given(ids: list[str]) -> dict[str, str]:
            """The answers to the Babies lost with their mother row's questions, other than "Don't know": carried out
            by its Repair, and only when it is ticked (the Virtual Villagers patcher applies and keeps the answers of
            the ticked kinds only)."""
            if log_tools.LOST_ID not in ids:
                return {}
            return {q.qid: answers[q.qid] for q in lost_asked if not answered_questions.dont_know(answers.get(q.qid))}

        def start() -> None:
            ids = [fix_id for fix_id, var in ticks if var.get()]
            given = lost_given(ids)
            if not given and lost_row is not None and lost_row.fix is None and log_tools.LOST_ID in ids:
                ids.remove(log_tools.LOST_ID)       # only its questions, none answered: nothing to do
            # An answer kept before and changed or cleared in Answered questions is carried out as it is now, never as
            # it was kept (a cleared one as "Don't know"): the repair reads the kept answers, then these (Codex on VF2
            # #773; the same here).
            pending = {**answered_state["changed"],
                       **{qid: vf1_reconcile.DONT_KNOW for qid in answered_state["cleared"]}}
            if pending and log_tools.LOST_ID in ids and not any(
                    r.id == log_tools.LOST_ID
                    for r in log_tools.check(folder, info.slot, answers={**pending, **given}).repairs):
                ids.remove(log_tools.LOST_ID)       # its repair was only the answers now changed or cleared
            given = {**pending, **given}
            try:
                numbering_now["on"] = vf1_number_names.read_auto(folder, info.slot)
            except OSError as exc:              # vf1_last_names.NoteUnreadable: the family's file is not known now
                self._regrab(window)
                self.status_var.set(T("gui.repair_nothing_repaired", "Repair Saves & Logs: nothing was repaired."))
                messagebox.showerror(title, patcher.shown_path(exc), parent=window)
                return
            done = None
            backup = None
            message = []
            if ids:
                try:
                    done = self._run_with_wait(T("gui.repairing_wait", "Repairing…\n\nThe save folder is backed up "
                                                 "first."), lambda: log_tools.repair(folder, info.slot, ids,
                                                                                      answers=given))
                except log_tools.NothingToRepair:
                    done = None             # what was ticked has nothing left to do: a Repair all the same, below
                except (log_tools.LogToolError, save_backup.BackupError, OSError) as exc:
                    self._regrab(window)
                    self.status_var.set(T("gui.repair_nothing_repaired", "Repair Saves & Logs: nothing was repaired."))
                    messagebox.showerror(title, patcher.shown_path(exc), parent=window)
                    return
            if done is not None:
                report = log_tools.describe(done)
                kept = keep_auto()              # after the repairs, as the Virtual Villagers patcher keeps it
                if kept:
                    report += "\n" + kept
                self.status_var.set(T("gui.repair_done_status", "Repair Saves & Logs: {who}: {count} repair(s) done.",
                                      who=_who(info), count=len(done.done)))
                # Every change in the Run Log too (the Family History log has its "Repaired" record): each repair and
                # what it changed, and the backup made first.
                self._append_log(T("gui.repair_run_log", "Repair Saves & Logs: {report}", report=report) + "\n")
                self._log_links(E("gui.repair_logs", "Repair Saves & Logs"), done.backup.links)
                self._log_history_links(E("gui.repair_logs", "Repair Saves & Logs"), folder, [info.slot])
                message.append(report)
            else:
                # Nothing ticked, or nothing left to do in what was: a Repair as the Virtual Villagers patcher's (its
                # Repair always runs, whatever is ticked or answered: vv_log_tools.approve_repair backs up first): the
                # save folder backed up first, the game checked again and every number in use kept, then the setting
                # kept if it changed and the answers below kept, and all of it reported.
                try:
                    backup = self._run_with_wait(T("gui.repairing_wait", "Repairing…\n\nThe save folder is backed up "
                                                   "first."), lambda: log_tools.back_up(folder, slot=info.slot))
                except (log_tools.LogToolError, save_backup.BackupError, OSError) as exc:
                    self._regrab(window)
                    self.status_var.set(T("gui.repair_nothing_repaired", "Repair Saves & Logs: nothing was repaired."))
                    messagebox.showerror(title, patcher.shown_path(exc), parent=window)
                    return
                kept = keep_auto()
                report = "\n".join(([kept] if kept else []) + [T("log_tools.describe_backup", "Backup: {folder}",
                                                                  folder=backup.backup_folder)])
                self.status_var.set(T("gui.repair_done_status", "Repair Saves & Logs: {who}: {count} repair(s) done.",
                                      who=_who(info), count=0))
                self._append_log(T("gui.repair_run_log", "Repair Saves & Logs: {report}", report=report) + "\n")
                self._log_links(E("gui.repair_logs", "Repair Saves & Logs"), backup.links)
                message.append(report)
            if done is not None and given:
                # The answers carried out are kept once the repair is done (a repair that fails keeps none): in the
                # slot's Log Decisions file, not asked again, and in the Run Log.
                lost_kept = [q for q in lost_asked if q.qid in given]
                family = reconciled.family if reconciled else (result.family or None)
                try:
                    # They are kept under the questions as asked, before the repairs just run renamed anyone (Give last
                    # names to everyone in the family tree...): each of those renames is kept beside them as an alias
                    # entry, as a name given back is, so an answer follows its mother to her new name (Codex on VF2
                    # #773; the same here).
                    moved = answered_questions.followed(folder, info.slot, lost_kept, log_tools.names_given(done))
                    lines = answered_questions.keep(folder, info.slot, family, lost_kept, answers, renamed=moved)
                except OSError as exc:
                    error = patcher.shown_path(exc)
                    self._append_log(E("gui.lost_answers_not_kept_log", "Repair Saves & Logs: {who}: your answers "
                                       "about babies lost with their mother were not kept ({error}); what they added "
                                       "is in the repair above.", who=_who(info), error=error) + "\n")
                    message.append(T("gui.lost_answers_not_kept", "Your answers about babies lost with their mother "
                                     "could not be kept ({error}); what they added stays added.", error=error))
                else:
                    if lines:
                        where = answered_questions.path(folder, info.slot).relative_to(folder)
                        self._append_log(E("gui.lost_answers_kept_log", "Repair Saves & Logs: {who}: your answers "
                                           "about babies lost with their mother, kept in {file} (what they added is "
                                           "in the repair above):", who=_who(info), file=where) + "\n"
                                         + "".join(f"  {line}\n" for line in lines))
                        message.append(T("gui.lost_answers_kept", "Your answers about babies lost with their mother: "
                                         "{count} (kept, and not asked again; see Answered questions; listed in the "
                                         "Run Log).", count=len(lines)))
            failed = None
            if answering():
                # The answers, after the backup every Repair makes first, carried out as the Virtual Villagers
                # patcher's are (its vv_log_tools.approve_repair):
                # "<the record's name> is right (give the name back)" first -- the save folder backed up first, then
                # the save and the logs, or (someone who is not a living family member) the logs and the parent's
                # name in each living child's record at home
                # (vf1_answered_questions.answer) -- then every answer kept in the slot's answers file, then the
                # Family History log's "Repaired" record of them. Everything goes in the Run Log. The rows' own
                # questions are not among them: only their ticked row's repair, once done, keeps those (above; Codex on
                # VF2 #773; the same here).
                family = reconciled.family if reconciled else None
                # One backup per Repair, made above whatever was ticked: a name given back uses it and makes no
                # "(before last names)" of its own, and the Run Log and the "Repaired" record name it (the Virtual
                # Villagers patcher's Repair makes one backup; the VF chat's parity call, 2026-12-17).
                made = done.backup if done is not None else backup
                # The repairs just run may have renamed a family member a question names (Give last names to everyone
                # in the family tree...): the name is given back to them under their new name (Codex on #307).
                reconciling = [q for q in asked if q.qid not in lost_ids]
                targets = (answered_questions.retarget(folder, info.slot, reconciling, log_tools.names_given(done))
                           if done is not None else reconciling)

                def work():
                    return answered_questions.answer(folder, info.slot, family, targets, answers,
                                                     answered_state["changed"], answered_state["cleared"],
                                                     backup=made)
                given_back = None
                outcome = None
                try:
                    outcome = (self._run_with_wait(T("gui.giving_names_back_wait", "Giving the names back…\n\nThe "
                                                     "save folder is backed up first."), work)
                               if answered_questions.give_backs(targets, answers) else work())
                    lines, given_back = outcome.lines, outcome.result
                except answered_questions.GiveBackError as exc:
                    failed = patcher.shown_path(exc)
                    given_back = getattr(exc, "given_back", None)    # the names given back before the rest failed
                    self._append_log(E("gui.names_not_given_back_log", "Repair Saves & Logs: {who}: the names were not "
                                       "given back ({error}); your answers changed nothing and none was kept.",
                                       who=_who(info), error=failed) + "\n")
                    message.append(T("gui.names_not_given_back", "{error} Your answers changed nothing and none was "
                                     "kept; every question will be asked again.", error=failed))
                except OSError as exc:
                    failed = patcher.shown_path(exc)
                    given_back = getattr(exc, "given_back", None)    # the names given back before the answers failed
                    self._append_log(E("gui.answers_not_kept_log", "Repair Saves & Logs: {who}: your answers were not "
                                       "kept ({error}).", who=_who(info), error=failed) + "\n")
                    message.append(T("gui.answers_not_kept", "Your answers could not be kept ({error}); they will be "
                                     "asked again.", error=failed))
                if given_back is not None:
                    # Every name given back, the files changed and the backup made first, in the Run Log too (the
                    # Family History log has its "Last names given" record).
                    # someone not living: the logs, and the parent's name in each living child's record at home that
                    # names them (vf1_last_names.give_names_in_logs)
                    import vf1_last_names
                    pairs = [f"{key[0]} -> {new}" + (
                        E("gui.logs_and_parents_mark", " (not a living family member: the logs, and in the save "
                          "{fields})", fields=vf1_last_names.parent_field_words(given_back.parents[key]))
                        if given_back.parents.get(key) else
                        E("gui.logs_only_mark", " (the logs only: not a living family member; the save was not "
                          "changed)") if key in given_back.logs_only else "")
                        for key, new in given_back.renamed.items()]
                    changed_files = [p.relative_to(folder) if p.is_relative_to(folder) else p
                                     for p in given_back.changed]
                    self._append_log(E("gui.names_given_back_log", "Repair Saves & Logs: {who}: names given back, as "
                                       "you answered, in the save and the logs ({count} file(s) changed and read back; "
                                       "the save folder was backed up first, into {backup}):", who=_who(info),
                                       count=len(given_back.changed),
                                       backup="; ".join(str(b.backup_folder) for b in given_back.backups)) + "\n"
                                     + "".join(f"  {pair}\n" for pair in pairs)
                                     + "".join(E("gui.changed_file_log", "  Changed: {file}", file=p) + "\n"
                                               for p in changed_files))
                    for made_backup in given_back.backups:
                        if made_backup is not made:     # the Repair's own backup's links are listed above
                            self._log_links(E("gui.repair_logs", "Repair Saves & Logs"), made_backup.links)
                    message.insert(len(message) - (failed is not None), T(
                        "gui.names_given_back", "Names given back, as you answered: {names}. The save and the logs "
                        "were changed; the save folder was backed up first, into {backup}.", names="; ".join(pairs),
                        backup="; ".join(str(b.backup_folder) for b in given_back.backups)))
                if failed is None:
                    if lines:
                        where = answered_questions.path(folder, info.slot).relative_to(folder)
                        if given_back is None:
                            self._append_log(E("gui.answers_kept_record_log", "Repair Saves & Logs: {who}: the "
                                               "reconciliation's answers, kept in {file} (nothing in the save was "
                                               "changed):", who=_who(info), file=where) + "\n"
                                             + "".join(f"  {line}\n" for line in lines))
                        else:
                            self._append_log(E("gui.answers_kept_given_record_log", "Repair Saves & Logs: {who}: "
                                               "the reconciliation's answers, kept in {file} (the names given back are "
                                               "listed above; nothing else in the save was changed):",
                                               who=_who(info), file=where) + "\n"
                                             + "".join(f"  {line}\n" for line in lines))
                        # The Repairs log of the Virtual Villagers patcher: the Family History log's "Repaired" record.
                        if outcome.record is not None:
                            shown = (outcome.record.relative_to(folder) if outcome.record.is_relative_to(folder)
                                     else outcome.record)
                            self._append_log(E("gui.answers_record_log", "Repair Saves & Logs: {who}: the answers "
                                               "are written in the Family History log's Repaired record ({file}).",
                                               who=_who(info), file=shown) + "\n")
                        elif outcome.record_error is not None:
                            self._append_log(E("gui.answers_record_failed_log", "Repair Saves & Logs: {who}: the "
                                               "Family History log's Repaired record of the answers could not be "
                                               "written ({error}); the answers are kept.", who=_who(info),
                                               error=outcome.record_error) + "\n")
                        else:
                            self._append_log(E("gui.answers_no_record_log", "Repair Saves & Logs: {who}: the slot has "
                                               "no Family History log, so no Repaired record of the answers was "
                                               "written (a log is never started).", who=_who(info)) + "\n")
                    if given_back is None:
                        message.append(T("gui.answers_kept_record", "The reconciliation's questions you answered: "
                                         "{count} (kept, and not asked again; see Answered questions; listed in the "
                                         "Run Log and the Family History log's Repaired record). Your answers changed "
                                         "nothing in the save.", count=len(lines)))
                    else:
                        message.append(T("gui.answers_kept_given_record", "The reconciliation's questions you "
                                         "answered: {count} (kept, and not asked again; see Answered questions; listed "
                                         "in the Run Log and the Family History log's Repaired record). Only the names "
                                         "given back changed anything else.",
                                         count=len(lines)))
                    if done is None and given_back is None:
                        self.status_var.set(T("gui.answers_kept_record_status", "Repair Saves & Logs: {who}: "
                                              "{count} answer(s) kept, changed or cleared; the save was not changed.",
                                              who=_who(info), count=len(lines)))
                    elif done is None:
                        self.status_var.set(T("gui.names_given_back_status", "Repair Saves & Logs: {who}: {names} "
                                              "name(s) given back; {count} answer(s) kept, changed or cleared.",
                                              who=_who(info), names=len(given_back.renamed), count=len(lines)))
            if failed is not None and done is None:
                self._regrab(window)
                messagebox.showerror(title, "\n\n".join(message), parent=window)
                return
            close()
            refresh = getattr(parent, "_vf1_refresh", None)
            if failed is None and (answering() or given) and callable(refresh):
                refresh()                   # the picker's line, with the answers now kept
            messagebox.showinfo(title, "\n\n".join(message), parent=parent)

        ttk.Button(buttons, text=T("gui.repair_button", "Repair"), command=start).pack(side="left")
        ttk.Button(buttons, text=T("gui.cancel", "Cancel"), command=close).pack(side="left", padx=(8, 0))
        window._vf1_answers = answers  # type: ignore[attr-defined]
        window._vf1_asked = asked  # type: ignore[attr-defined]
        window._vf1_answered_state = answered_state  # type: ignore[attr-defined]
        window._vf1_answer_questions = answer_questions  # type: ignore[attr-defined]
        window._vf1_answered_list = answered_list  # type: ignore[attr-defined]
        window._vf1_questions_button = questions_button  # type: ignore[attr-defined]
        window._vf1_answered_button = answered_button  # type: ignore[attr-defined]
        window._vf1_rows = shown_rows  # type: ignore[attr-defined]
        window._vf1_lists = lists  # type: ignore[attr-defined]
        window._vf1_backups = backups  # type: ignore[attr-defined]
        window._vf1_speed = speed  # type: ignore[attr-defined]
        window._vf1_ticks = ticks  # type: ignore[attr-defined]
        window._vf1_number_auto = auto_var  # type: ignore[attr-defined]
        window._vf1_start = start  # type: ignore[attr-defined]
        window._vf1_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        self._hold(window)
        return window

    def _repair_questions(self, parent: tk.Toplevel, asked: list, answers: dict) -> tk.Toplevel:
        """Answer the questions... in Repair Saves & Logs (the Virtual Villagers patcher's _repair_questions): one
        answer per question, from its own choices, kept in `answers` (each choice's English) until Repair is pressed."""
        window, frame = self._scrolling_dialog(T("gui.repair_answers_title", "Repair Saves & Logs: your answers"))
        window.transient(parent)
        ttk.Label(frame, text=T("gui.repair_answers_intro", "Choose an answer to each question. \"Don't know (leave "
                                "it)\" changes nothing and asks again next time; any other answer is kept when you "
                                "press Repair, and not asked again. \"Give the name back\" is carried out: the save "
                                "folder is backed up first, then that family member gets the name back in the save "
                                "and the logs (someone who is not a living family member: in the logs, and as the "
                                "parent's name in each living child's record at home, or the father a mother at home "
                                "is expecting by). "
                                "Every other answer changes nothing in the save. Every answer kept is written in the "
                                "Family History log's Repaired record, with the game closed."),
                  wraplength=640, justify="left").pack(anchor="w")
        if any(question.label is not None for question in asked):
            ttk.Label(frame, text=T("gui.repair_answers_rows", "A \"Yes\" to a row's question (Babies lost with their "
                                    "mother) is different: Repair adds what it says to the Family History log, the "
                                    "save folder backed up first, and then keeps your answer."),
                      wraplength=640, justify="left").pack(anchor="w", pady=(4, 0))
        chosen: dict[str, tuple] = {}
        for question in asked:
            # The Virtual Villagers patcher's "<kind label>: <question>" for a row's question.
            text = (T("gui.repair_question", "Reconciliation: {question}", question=question.text)
                    if question.label is None else
                    T("gui.repair_question_kind", "{kind}: {question}", kind=question.label, question=question.text))
            ttk.Label(frame, text=text, wraplength=640, justify="left").pack(anchor="w", pady=(8, 0))
            var = tk.StringVar(master=window, value=question.shown_of(answers.get(question.qid, question.default)))
            ttk.Combobox(frame, textvariable=var, values=question.options, state="readonly", width=60).pack(anchor="w")
            chosen[question.qid] = (question, var)

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        def keep() -> None:
            for qid, (question, var) in chosen.items():
                answers[qid] = question.english_of(var.get())
            close()

        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(12, 0))
        ttk.Button(buttons, text=T("gui.keep_answers", "Keep these answers"), command=keep).pack(side="left")
        ttk.Button(buttons, text=T("gui.cancel", "Cancel"), command=close).pack(side="left", padx=(8, 0))
        window._vf1_choices = chosen  # type: ignore[attr-defined]
        window._vf1_keep = keep  # type: ignore[attr-defined]
        window._vf1_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        self._hold(window)
        return window

    def _answered_questions_dialog(self, parent: tk.Toplevel, folder: Path, info, rec, asked: list, answers: dict,
                                   state: dict, on_change=None) -> tk.Toplevel | None:
        """Answered questions... in Repair Saves & Logs (the Virtual Villagers patcher's _answered_questions_dialog):
        every answer kept for this family, with its date and whether a question found now is that one. Change an
        answer, or clear it (asked again). Nothing is written here: Repair keeps the changes and lists them in the Run
        Log. A question answered before and still found is asked again in this Repair -- back among Answer the
        questions, with the new answer chosen (cleared: "Don't know") -- so a changed answer is kept as a first one
        is."""
        try:
            rows = answered_questions.listing(folder, info.slot, rec)
        except OSError as exc:
            messagebox.showerror(T("gui.answered_title_short", "Answered questions"),
                                 T("gui.answered_unreadable", "Your answers could not be read ({error}).",
                                   error=patcher.shown_path(exc)), parent=parent)
            return None
        window, frame = self._scrolling_dialog(T("gui.answered_title", "Repair Saves & Logs: answered questions"))
        window.transient(parent)
        ttk.Label(frame, wraplength=700, justify="left", text=T(
            "gui.answered_intro", "{who} (Save {slot}): every question you answered, with your answer. An answer is "
            "never asked again; only \"Don't know\" is. Change an answer, or tick Clear to be asked again. Nothing "
            "changes until you press Repair: a question still found is asked again with your new answer chosen, "
            "and the Run Log and the Family History log's Repaired record list every change. Only \"give the name "
            "back\" renames anyone, after a backup.", who=_who(info),
            slot=info.slot)).pack(anchor="w")
        if not rows:
            ttk.Label(frame, text=T("gui.answered_none", "No answer is kept for this family yet."),
                      foreground=GRAY_NOTE).pack(anchor="w", pady=(8, 0))
        nav = ttk.Frame(frame)
        nav.pack(anchor="w", pady=(8, 0))
        body = ttk.Frame(frame)
        body.pack(anchor="w", fill="x")
        asked_again = state.setdefault("asked_again", set())

        def pending(row) -> str:
            """The answer Repair would keep now: one changed here, or chosen since in Answer the questions."""
            if row.ident in asked_again:
                return answers.get(row.live.qid, row.answer)
            return state["changed"].get(row.ident, row.answer)

        def cleared_now(row) -> bool:
            return (answered_questions.dont_know(pending(row)) if row.ident in asked_again
                    else row.ident in state["cleared"])

        choices = {r.ident: tk.StringVar(master=window, value=r.shown(r.answer if cleared_now(r) else pending(r)))
                   for r in rows}
        clears = {r.ident: tk.BooleanVar(master=window, value=cleared_now(r)) for r in rows}
        page = {"n": 0}
        pages = max(1, (len(rows) + answered_questions.PAGE - 1) // answered_questions.PAGE)
        page_label = ttk.Label(nav)
        previous = ttk.Button(nav, text=T("gui.previous", "Previous"), command=lambda: turn(-1))
        following = ttk.Button(nav, text=T("gui.next", "Next"), command=lambda: turn(1))
        if pages > 1:
            previous.pack(side="left")
            following.pack(side="left", padx=(6, 0))
            page_label.pack(side="left", padx=(8, 0))

        def show() -> None:
            for widget in body.winfo_children():
                widget.destroy()
            start = page["n"] * answered_questions.PAGE
            for row in rows[start:start + answered_questions.PAGE]:
                text = (T("gui.repair_question_kind", "{kind}: {question}", kind=T(log_tools.LOST_LABEL),
                          question=row.text) if row.ident.startswith(log_tools.LOST_QID + "|") else
                        T("gui.repair_question", "Reconciliation: {question}", question=row.text))
                ttk.Label(body, text=text, wraplength=700, justify="left").pack(anchor="w", pady=(10, 0))
                status = (T("gui.answered_asked_again", "Asked again in this Repair (Answer the questions).")
                          if row.ident in asked_again else row.status(T))
                ttk.Label(body, text=T("gui.answered_row", "Your answer: {answer} (answered {date}). {status}",
                                       answer=row.shown(row.answer), date=row.date, status=status),
                          wraplength=700, justify="left", foreground=GRAY_NOTE).pack(anchor="w")
                line = ttk.Frame(body)
                line.pack(anchor="w")
                if row.options:
                    ttk.Label(line, text=T("gui.answered_change", "Change it to:")).pack(side="left")
                    ttk.Combobox(line, textvariable=choices[row.ident], values=[row.shown(o) for o in row.options],
                                 state="readonly", width=56).pack(side="left", padx=(6, 0))
                ttk.Checkbutton(line, variable=clears[row.ident], text=T("gui.answered_clear", "Clear (ask again)")
                                ).pack(side="left", padx=(8, 0))
            page_label.configure(text=T("gui.answered_page", "Page {page} of {pages} ({count} answer(s))",
                                        page=page["n"] + 1, pages=pages, count=len(rows)))
            previous.state(["disabled"] if page["n"] == 0 else ["!disabled"])
            following.state(["disabled"] if page["n"] >= pages - 1 else ["!disabled"])

        def turn(step: int) -> None:
            page["n"] = min(max(0, page["n"] + step), pages - 1)
            show()

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        def keep() -> None:
            for row in rows:
                cleared = clears[row.ident].get()
                shown = choices[row.ident].get()
                new = row.live.english_of(shown) if row.live is not None else shown
                state["changed"].pop(row.ident, None)
                state["cleared"].discard(row.ident)
                if row.live is not None and (cleared or new != row.answer):
                    # Asked again in this Repair, the new answer chosen: kept as a first answer is. Under the question's
                    # id now (an answer kept under a family member's older name matches it through an alias, and
                    # answered_questions.keep replaces that entry), as Answer the questions and Repair read it.
                    if not any(q.qid == row.live.qid for q in asked):
                        asked.append(row.live)
                    answers[row.live.qid] = vf1_reconcile.DONT_KNOW if cleared else new
                    asked_again.add(row.ident)
                    if cleared:
                        state["cleared"].add(row.ident)
                elif row.ident in asked_again:
                    # Back to the answer kept: no longer asked again, and nothing is pending for it.
                    asked[:] = [q for q in asked if q.qid != row.live.qid]
                    answers.pop(row.live.qid, None)
                    asked_again.discard(row.ident)
                elif cleared:
                    state["cleared"].add(row.ident)
                elif row.options and new != row.answer:
                    state["changed"][row.ident] = new
            if on_change is not None:
                on_change()
            close()

        show()
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(12, 0))
        ttk.Button(buttons, text=T("gui.keep_changes", "Keep these changes"), command=keep).pack(side="left")
        ttk.Button(buttons, text=T("gui.cancel", "Cancel"), command=close).pack(side="left", padx=(8, 0))
        window._vf1_rows = rows  # type: ignore[attr-defined]
        window._vf1_choices = choices  # type: ignore[attr-defined]
        window._vf1_clears = clears  # type: ignore[attr-defined]
        window._vf1_turn = turn  # type: ignore[attr-defined]
        window._vf1_keep = keep  # type: ignore[attr-defined]
        window._vf1_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        self._hold(window)
        return window

    # ------------------------------------------------------------------ Last Names

    def last_names_window(self) -> tk.Toplevel | None:
        """Family Members Have Last Names' rules and renames (vf1_last_names), the Virtual Villagers patcher's last-names
        window in Repair Saves & Logs: the family's rule, each living person's own rule for their children, and the
        last name of everyone the family tree knows, alive or dead, chosen from the list or typed, with the rules'
        autofill, Random last names and By generation (vf1_tree_last_names). The renames run off the main thread."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(T("gui.last_names", "Last Names"),
                                 T("gui.no_documents", "Windows did not report where your Documents folder is, so the "
                                   "save folders cannot be found."))
            return None
        folders = [folder for folder in folders if any(s.name is not None for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                T("gui.last_names", "Last Names"),
                T("gui.no_family_saves_found", "No modded family saves were found in {folder}.\n\nStart a family in "
                  "the modded game first; it makes its save folder then.", folder=documents / "LDW"))
            return None
        return self._show_last_names_dialog(folders)

    def _show_last_names_dialog(self, folders: list[Path]) -> tk.Toplevel:
        import dataclasses
        import random as _random
        import vf1_genealogy as genealogy
        import vf1_tree_last_names as tree_names
        dialog, frame = self._scrolling_dialog(T("gui.last_names", "Last Names"))
        ttk.Label(
            frame,
            text=T("gui.last_names_intro",
                   "Family Members Have Last Names: the family's rule for its babies' last names, each person's own "
                   "rule for their children (it always wins over the family's), and the last name of everyone in the "
                   "family tree, living and dead. A baby takes its last name by the rule; the founder takes the "
                   "family's name; an adopted child takes the family's last name; a married-in spouse arrives with a "
                   "random one from the list. Set one person's last name and the boxes of their children and "
                   "grandchildren fill in by the rules (a box you typed yourself is never changed). Random last names "
                   "and By generation fill many boxes at once. Highlighted: no last name yet. A last name the rules "
                   "do not give is marked with the one they do; Fix wrong last names puts them right, and a name you "
                   "gave someone yourself is never marked. The changed names show in red bold; nothing is written "
                   "until you press Save. Changing a last name renames that person in the save, in every log and in "
                   "the family tree. The game must be closed for a rename: the save folder is backed up first, into "
                   "<save folder>\\Backups\\<date and time> Before Names."),
            wraplength=640, justify="left",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        rule_var = tk.StringVar()
        problem_var = tk.StringVar()
        unfit_var = tk.StringVar()
        waiting_var = tk.StringVar()
        state: dict = {"slots": [], "rows": [], "tree": None, "living": set(), "vars": {}, "labels": {}, "marks": {},
                       "typed": set(), "pinned": set(), "held": set(), "given": set(), "unfit": {}, "how": None,
                       "random": None, "widgets": {}, "ticks": {}}
        filling = [False]
        # The rules' names as the drop-downs show them, in the rules' order: a choice is found by its place in these
        # lists (rule_key, own_of), so it is the same in any language.
        rule_labels = [T(label) for label in last_names.FAMILY_RULES.values()]
        own_labels = [T(label) for label in last_names.OWN_RULES.values()]
        own_shown = dict(zip(last_names.OWN_RULES, own_labels))
        normal_font = tkfont.nametofont("TkDefaultFont")
        bold_font = normal_font.copy()
        bold_font.configure(weight="bold")
        dialog._vf1_bold_font = bold_font  # type: ignore[attr-defined]   # kept: a dropped font is deleted

        ttk.Label(frame, text=T("gui.save_folder_label", "Save folder:")).grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=3, sticky="we", pady=2)
        ttk.Label(frame, text=T("gui.family_label", "Family:")).grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=3, sticky="we", pady=(4, 2))
        ttk.Label(frame, text=T("gui.last_names_from", "Last names come from:")).grid(row=3, column=0, sticky="w",
                                                                                      pady=(8, 0))
        rule_box = ttk.Combobox(frame, textvariable=rule_var, values=rule_labels, state="readonly", width=34)
        rule_box.grid(row=3, column=1, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(frame, text=T("gui.sort_by", "Sort by:")).grid(row=4, column=0, sticky="w", pady=(6, 0))
        sort_labels = [T(label) for label in tree_names.SORTS.values()]
        sort_var = tk.StringVar(value=sort_labels[list(tree_names.SORTS).index(getattr(self, "_last_names_sort", "tree"))])
        sort_box = ttk.Combobox(frame, textvariable=sort_var, values=sort_labels, state="readonly",
                                width=max(34, max(len(label) for label in sort_labels) + 2))
        sort_box.grid(row=4, column=1, columnspan=3, sticky="w", pady=(6, 0))
        people = ttk.LabelFrame(frame, text=T("gui.everyone_in_tree", "Everyone in the family tree"), padding=8)
        people.grid(row=5, column=0, columnspan=4, sticky="we", pady=(10, 0))
        notes = ttk.Frame(frame)
        notes.grid(row=6, column=0, columnspan=4, sticky="w", pady=(4, 0))
        wrong_var = tk.StringVar()
        ttk.Label(notes, textvariable=wrong_var, foreground="#a01010", wraplength=640, justify="left").pack(anchor="w")
        # vf1last.dll could not make the new family's fresh file yet: nothing of the earlier family's is shown
        ttk.Label(notes, textvariable=waiting_var, foreground="#a01010", wraplength=640, justify="left").pack(anchor="w")
        ttk.Label(notes, textvariable=unfit_var, foreground="#a01010", wraplength=640, justify="left").pack(anchor="w")
        by_generation = ttk.LabelFrame(frame, text=T("gui.by_generation", "By generation"), padding=8)
        by_generation.grid(row=7, column=0, columnspan=4, sticky="we", pady=(10, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=640, justify="left").grid(
            row=8, column=0, columnspan=4, sticky="w", pady=(4, 0))
        tools = ttk.Frame(frame)                # the buttons that fill boxes; Save and Close below them
        tools.grid(row=9, column=0, columnspan=4, sticky="w", pady=(12, 0))
        suggest_button = ttk.Button(tools, text=T("gui.suggest_by_rules", "Suggest by the rules"))
        suggest_button.pack(side="left")
        fix_button = ttk.Button(tools, text=T("gui.fix_wrong_last_names", "Fix wrong last names"))
        fix_button.pack(side="left", padx=(8, 0))
        none_button = ttk.Button(tools, text=T("gui.none_for_all", "None for all"))
        none_button.pack(side="left", padx=(8, 0))
        random_button = ttk.Button(tools, text=T("gui.random_last_names_button", "Random last names…"))
        random_button.pack(side="left", padx=(8, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=10, column=0, columnspan=4, sticky="w", pady=(8, 0))
        save_button = ttk.Button(buttons, text=T("gui.save_button", "Save"))
        save_button.pack(side="left")
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf1_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=640, justify="left").grid(
            row=11, column=0, columnspan=4, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def box_of(pid: int) -> str:
            return " ".join(last_names.words(state["vars"][pid].get()))

        def boxes() -> dict:
            return {pid: box_of(pid) for pid in state["vars"]}

        def rule_key() -> str | None:
            return next((k for k, v in zip(last_names.FAMILY_RULES, rule_labels) if v == rule_var.get()), None)

        def own_of(own_var) -> str:
            return next((k for k, v in zip(last_names.OWN_RULES, own_labels) if v == own_var.get()), "")

        def tree_now():
            """The family tree with the rules as the window shows them (the pending family and own rules)."""
            tree = state["tree"]
            rec = last_names.Record(rule_key() or tree.record.rule, dict(tree.record.own), list(tree.record.used),
                                    list(tree.record.other), whole=set(tree.record.whole),
                                    given=set(tree.record.given))
            for person, _last_var, own_var, _known in state["rows"]:
                if own_var is not None and person.key is not None:
                    rule = own_of(own_var)
                    if rule:
                        rec.own[person.key] = rule
                    else:
                        rec.drop_own(person.key)
            return dataclasses.replace(tree, record=rec)

        def wanted() -> tuple[dict, dict, list]:
            """(renames: key -> new whole name, own rules: key -> rule, the people renamed) as the rows show them."""
            renames, own, who = {}, {}, []
            tree = state["tree"]
            for person, _last_var, own_var, _known in state["rows"]:
                if own_var is not None:
                    own[person.key] = own_of(own_var)
                if tree.problem(person):
                    continue
                last = box_of(person.pid)
                if last == tree.last_now(person):
                    continue
                new = tree.new_name(person, last)
                if new != person.name:
                    renames.setdefault(person.key, set()).add(new)
                    who.append(person)
            return renames, own, who

        def fill(values: dict) -> None:
            filling[0] = True
            try:
                for pid, last in values.items():
                    if pid in state["vars"] and box_of(pid) != last:
                        state["vars"][pid].set(last)
            finally:
                filling[0] = False

        def autofill(sources) -> None:
            """The boxes the rules derive from the ones just set: their children's, grandchildren's... by their parents'
            own rules or the family's (the owner, 2026-12-07: "if i set one last name. everyone else's autofills"),
            their brothers and sisters, and everyone else in every generation, living or dead, whose last name the
            rules do not give (vf1_tree_last_names.every_generation, as the Virtual Villagers patcher's window).
            A box the player typed, or set with Random or By generation, is never changed."""
            tree = state["tree"]
            if tree is None:
                return
            found = tree_names.every_generation(
                tree_now(), boxes(), mine=state["typed"] | state["pinned"] | set(sources),
                given=state["given"], sources=sources, held=state["held"])
            for pid in found.lasts:
                state["unfit"].pop(pid, None)
            state["unfit"].update(found.unfit)
            state["given"] -= {pid for pid, last in found.lasts.items() if last != box_of(pid)}
            fill(found.lasts)

        def rules_changed(*_args) -> None:
            """The family's rule, or someone's own, picked: every generation follows it at once."""
            if state["tree"] is not None:
                state["held"].clear()
                autofill(())
            refresh_check()

        def mine() -> set:
            """The people whose last name the player gave: typed, picked, random or set for a generation, here or in an
            earlier visit. Theirs is never wrong."""
            return state["typed"] | state["pinned"] | state["given"]

        def wrong_now() -> dict:
            return tree_names.wrong_last_names(tree_now(), boxes(), mine())

        def fix_wrong() -> None:
            """Every last name the rules do not give, put right; a name the player gave is kept."""
            if state["tree"] is None:
                return
            right = {pid: last for pid, (last, _want) in wrong_now().items()}
            state["held"] -= set(right)
            for pid in right:
                state["unfit"].pop(pid, None)
            fill(right)
            refresh_check()

        def suggest() -> None:
            """The rules' last names for everyone: those with none get one, wrong ones are put right. A box the player
            set in this visit is kept."""
            if state["tree"] is None:
                return
            found = tree_names.by_the_rules(tree_now(), boxes(), state["typed"] | state["pinned"])
            state["held"] -= set(found.lasts)
            # a child named by the rules is not one the player named: they follow the next change too
            state["given"] -= {pid for pid, last in found.lasts.items() if last != box_of(pid)}
            state["given"] -= {p.pid for p in state["tree"].people if not p.root}
            state["unfit"] = dict(found.unfit)
            fill(found.lasts)
            refresh_check()

        def none_for_all() -> None:
            """Nobody has a last name: every box empty, as the player's own choice."""
            tree = state["tree"]
            if tree is None:
                return
            everyone = [p.pid for p in tree.people if not tree.problem(p)]
            state.update(typed=set(), held=set(), unfit={}, pinned=set(everyone))
            fill(dict.fromkeys(everyone, ""))
            refresh_check()

        def one_name(person, var) -> None:
            """Ticked: the second word is a last name; unticked: the words are one first name."""
            tree = state["tree"]
            before = tree.last_now(person)
            whole = set(tree.record.whole)
            (whole.discard if var.get() else whole.add)(last_names.base_of(person.name))
            tree = state["tree"] = dataclasses.replace(tree, record=dataclasses.replace(tree.record, whole=whole))
            if box_of(person.pid) == before:              # the box still showed the name as it was read
                fill({person.pid: tree.last_now(person)})
            base = last_names.base_of(person.name)
            for other in tree.people:                     # a namesake's name is read the same way, a numeral or not
                if other.pid != person.pid and last_names.base_of(other.name) == base:
                    if other.pid in state["ticks"]:
                        state["ticks"][other.pid].set(var.get())
                    if box_of(other.pid) == before:
                        fill({other.pid: tree.last_now(other)})
            refresh_check()

        def resort(*_args) -> None:
            """Move the rows to the chosen order; their boxes, marks and ticks go with them. Nothing is written."""
            sort = list(tree_names.SORTS)[sort_labels.index(sort_var.get())]
            self._last_names_sort = sort
            if state["tree"] is None:
                return
            for row, person in enumerate(tree_names.sorted_people(state["tree"].people, sort), start=1):
                for widget in state["widgets"][person.pid]:
                    widget.grid_configure(row=row)

        def typed(pid: int) -> None:
            if filling[0]:
                return
            state["typed"].add(pid)
            state["unfit"].pop(pid, None)
            autofill([pid])
            refresh_check()

        def refresh_check(*_args) -> None:
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), chosen_slot()))
            problem = None
            tree = state["tree"]
            if folder() is None:
                problem = T("gui.no_save_folder_found", "No save folder was found for this game.")
            elif chosen_slot() is None:
                problem = T("gui.choose_family", "Choose a family.")
            elif tree is not None:
                renames, _own, _who = wanted()
                for key, news in renames.items():
                    if len(news) > 1:
                        problem = T("gui.last_names_clash", "{name}: two people of this name and look would get "
                                    "different last names, so they cannot be told apart in the logs.", name=key[0])
                        break
                    new = next(iter(news))
                    problem = last_names.name_problem(new)
                    if problem:
                        problem = f"{new}: {problem}"
                        break
            problem_var.set(problem or "")
            save_button.configure(state="normal" if problem is None else "disabled")
            restyle()

        def restyle() -> None:
            """Red bold for each person whose last name (or own rule) the boxes would change (the Virtual Villagers
            patcher's, the owner, 2026-10-10); each row's mark says why a box cannot be used."""
            tree = state["tree"]
            for button in (suggest_button, fix_button, none_button, random_button):
                button.configure(state="normal" if tree is not None and tree.people else "disabled")
            if tree is None:
                unfit_var.set("")
                wrong_var.set("")
                return
            saved_own = tree.record.own
            wrong = wrong_now()
            fix_button.configure(state="normal" if wrong else "disabled")
            wrong_var.set(T("gui.wrong_last_names", "{count} last name(s) are not what the rules give.",
                            count=len(wrong)) if wrong else "")
            for person, _last_var, own_var, _known in state["rows"]:
                changed = box_of(person.pid) != tree.last_now(person) and not tree.problem(person)
                if own_var is not None and own_of(own_var) != saved_own.get(person.key, ""):
                    changed = True
                label = state["labels"][person.pid]
                missing = not box_of(person.pid) and not tree.problem(person)
                label.configure(font=bold_font if changed else normal_font,
                                foreground="#c00000" if changed else "#000000" if missing else "",
                                background=NO_LAST_NAME_BACKGROUND if missing else "")
                why = tree.problem(person) or state["unfit"].get(person.pid, "")
                if not why and changed:
                    why = last_names.name_problem(tree.new_name(person, box_of(person.pid))) or ""
                if not why and person.pid in wrong:
                    why = wrong[person.pid][1].mark()
                state["marks"][person.pid].set(why)
            left = [f"{tree.by_id[pid].name.rstrip(' ')}: {why}" for pid, why in state["unfit"].items()
                    if pid in tree.by_id]
            unfit_var.set(T("gui.last_names_left", "Left as they are (no last name could be given): {people}.",
                            people="; ".join(left)) if left else "")

        def load_people(quiet: bool = False) -> None:
            for child in people.winfo_children():
                child.destroy()
            state.update(rows=[], tree=None, vars={}, labels={}, marks={}, typed=set(), pinned=set(), held=set(),
                         given=set(), unfit={}, how=None, widgets={}, ticks={})
            info, where = chosen_slot(), folder()
            waiting_var.set("")
            if info is None or where is None or info.problem:
                load_generations()
                refresh_check()
                return
            try:
                waiting_var.set(last_names.waiting_line(where, info.slot) or "")
                rec = last_names.read(where, info.slot)
            except last_names.NoteUnreadable as exc:
                # The family's file is not known while the note beside vf1last.dll cannot be read: nothing of either
                # family's is shown, and Save does nothing (state["tree"] stays None).
                problem_var.set(patcher.shown_path(exc))
                if not quiet:
                    messagebox.showerror(T("gui.last_names", "Last Names"), patcher.shown_path(exc), parent=dialog)
                load_generations()
                refresh_check()
                return
            except last_names.RecordError as exc:
                problem_var.set(patcher.shown_path(exc))
                rec = last_names.Record()
            rule_var.set(rule_labels[list(last_names.FAMILY_RULES).index(rec.family_rule)])
            members = last_names.family_members(where, info.slot)
            family = last_names.family_name(where, info.slot).strip()
            try:
                tree = tree_names.load(where, info.slot)
            except (genealogy.GenealogyError, OSError, ValueError):
                tree = tree_names.Tree(family, rec, [])          # the living only, below
            tree = dataclasses.replace(tree, record=rec, family=tree.family or family)
            listed = {p.key for p in tree.people}
            extra = [tree_names.TreePerson(-1 - n, m.name, m.key, alive=True, years=m.years)
                     for n, m in enumerate(members) if m.key not in listed]
            if extra:
                tree = dataclasses.replace(tree, people=tree.people + extra)
            state["tree"] = tree
            state["living"] = {m.key for m in members}
            state["given"] = tree_names.given_people(tree)
            known = tuple(tree.known)
            for column, heading in enumerate((T("gui.last_names_member_heading", "Family member (age, generation)"),
                                              T("gui.last_names_name_heading", "Last name (pick or type)"),
                                              T("gui.last_names_children_heading", "Their children's last names"))):
                ttk.Label(people, text=heading, font=("Segoe UI", 9, "bold")).grid(row=0, column=column, sticky="w",
                                                                                 padx=(0, 10))
            for row, person in enumerate(tree.people, start=1):
                label = ttk.Label(people, text=person.label(), wraplength=260, justify="left")
                label.grid(row=row, column=0, sticky="w", padx=(0, 10), pady=1)
                last_var = tk.StringVar(value=tree.last_now(person))
                box = ttk.Combobox(people, textvariable=last_var, values=list(last_names.pool()), width=22)
                if tree.problem(person):
                    box.configure(state="disabled")
                box.grid(row=row, column=1, sticky="w", padx=(0, 10), pady=1)
                own_var = None
                if person.key in state["living"]:
                    own_var = tk.StringVar(value=own_shown.get(rec.own_rule(person.key) or "", own_labels[0]))
                    own_box = ttk.Combobox(people, textvariable=own_var, values=own_labels, state="readonly", width=30)
                    own_box.grid(row=row, column=2, sticky="w", pady=1)
                    own_var.trace_add("write", rules_changed)
                mark = tk.StringVar()
                said = ttk.Frame(people)                  # why, and the tick below it
                said.grid(row=row, column=3, sticky="w", padx=(8, 0))
                ttk.Label(said, textvariable=mark, foreground="#a01010", wraplength=240, justify="left").pack(anchor="w")
                guessed = tree_names.guessed_last_name(tree, person)
                if guessed:
                    tick = tk.BooleanVar(value=not last_names.one_first_name(person.name, tree.known))
                    ttk.Checkbutton(said, variable=tick, command=lambda p=person, v=tick: one_name(p, v),
                                    text=T("gui.is_a_last_name", "'{word}' is a last name", word=guessed)).pack(anchor="w")
                    state["ticks"][person.pid] = tick
                state["widgets"][person.pid] = [label, box, said] + ([own_box] if own_var is not None else [])
                last_var.trace_add("write", lambda *_a, pid=person.pid: typed(pid))
                state["vars"][person.pid] = last_var
                state["labels"][person.pid] = label
                state["marks"][person.pid] = mark
                state["rows"].append((person, last_var, own_var, known))
            if not tree.people:
                ttk.Label(people, text=T("gui.nobody_known", "Nobody of this family is known.")).grid(
                    row=1, column=0, columnspan=3, sticky="w")
            resort()
            load_generations()
            refresh_check()

        # ---- By generation (the owner, 2026-12-07: "i would also like to pick last names per generation, 1-30" and
        # "yeah, and for every individual in that generation")
        generation_var = tk.StringVar()
        whole_var = tk.StringVar()
        generation_state: dict = {"rows": [], "frame": None}

        def generations_there() -> list[int]:
            tree = state["tree"]
            if tree is None:
                return []
            return sorted({p.generation for p in tree.people if 1 <= p.generation <= tree_names.MAX_GENERATION})

        def fitting_names(person) -> list[str]:
            tree = state["tree"]
            return [n for n in last_names.pool() if tree.fits(person, n)]

        def set_people(pairs: list) -> list:
            """Set each (person, last name) box (not a box the player typed); returns the people set."""
            tree = state["tree"]
            done = []
            filling[0] = True
            try:
                for person, last in pairs:
                    if person.pid in state["typed"]:
                        continue
                    problem = tree.problem(person)
                    if problem or not tree.fits(person, last):
                        state["unfit"][person.pid] = problem or T(
                            "gui.last_name_does_not_fit", "{name} {last} does not fit, even as a long name",
                            name=person.name.rstrip(" "), last=last)
                        continue
                    state["unfit"].pop(person.pid, None)
                    state["vars"][person.pid].set(last)
                    state["pinned"].add(person.pid)
                    state["held"].discard(person.pid)
                    done.append(person.pid)
            finally:
                filling[0] = False
            autofill(done)
            refresh_check()
            return done

        def generation_number() -> int | None:
            try:
                number = int(generation_var.get())
            except ValueError:
                return None
            return number if number in generations_there() else None

        def set_generation(last: str | None = None) -> None:
            """Everyone in the generation (a box the player typed is kept as typed); then the later generations
            follow by the rules."""
            number = generation_number()
            last = " ".join(last_names.words(whole_var.get() if last is None else last))
            if number is None or not last:
                return
            set_people([(p, last) for p in state["tree"].in_generation(number)])

        def random_generation() -> None:
            number = generation_number()
            if number is None:
                return
            group = state["tree"].in_generation(number)
            names = [n for n in last_names.pool() if all(state["tree"].fits(p, n) for p in group
                                                         if not state["tree"].problem(p))] or list(last_names.pool())
            whole_var.set(_random.SystemRandom().choice(names))
            set_generation()

        def random_one(person) -> None:
            names = [n for n in fitting_names(person) if n != box_of(person.pid)] or fitting_names(person)
            if names:
                set_people([(person, _random.SystemRandom().choice(names))])
            else:
                state["unfit"][person.pid] = T("gui.no_last_name_fits", "no last name from the list fits, even as a "
                                               "long name")
                refresh_check()

        def show_generation(*_args) -> None:
            if generation_state["frame"] is not None:
                generation_state["frame"].destroy()
            generation_state["rows"] = []
            holder = ttk.Frame(by_generation)
            holder.grid(row=2, column=0, columnspan=5, sticky="w", pady=(6, 0))
            generation_state["frame"] = holder
            number = generation_number()
            if number is None:
                return
            tree = state["tree"]
            for row, person in enumerate(tree.in_generation(number)):
                ttk.Label(holder, text=person.label(), wraplength=300, justify="left").grid(
                    row=row, column=0, sticky="w", padx=(0, 10), pady=1)
                box = ttk.Combobox(holder, textvariable=state["vars"][person.pid], values=list(last_names.pool()),
                                   width=22)
                if tree.problem(person):
                    box.configure(state="disabled")
                box.grid(row=row, column=1, sticky="w", padx=(0, 6), pady=1)
                button = ttk.Button(holder, text=T("gui.random_button", "Random"), command=lambda p=person: random_one(p))
                if tree.problem(person):
                    button.configure(state="disabled")
                button.grid(row=row, column=2, sticky="w", pady=1)
                generation_state["rows"].append((person, button))

        def load_generations() -> None:
            for child in by_generation.winfo_children():
                child.destroy()
            generation_state["frame"] = None
            there = generations_there()
            ttk.Label(by_generation, text=T("gui.generation_label", "Generation:")).grid(row=0, column=0, sticky="w")
            values = [str(n) for n in range(1, tree_names.MAX_GENERATION + 1)]
            pick = ttk.Combobox(by_generation, textvariable=generation_var, values=values, state="readonly", width=5)
            pick.grid(row=0, column=1, sticky="w", padx=(6, 12))
            ttk.Label(by_generation, text=(T("gui.generations_there", "(generations 1 to {last} are in this family; "
                                             "1 is the founders)", last=there[-1])
                                           if there else T("gui.nobody_is_known", "(nobody is known)"))).grid(
                row=0, column=2, columnspan=3, sticky="w")
            ttk.Label(by_generation, text=T("gui.set_whole_generation", "Set for the whole generation:")).grid(
                row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
            ttk.Combobox(by_generation, textvariable=whole_var, values=list(last_names.pool()), width=22).grid(
                row=1, column=2, sticky="w", padx=(0, 6), pady=(6, 0))
            ttk.Button(by_generation, text=T("gui.set_button", "Set"), command=set_generation).grid(
                row=1, column=3, sticky="w", pady=(6, 0))
            ttk.Button(by_generation, text=T("gui.random_button", "Random"), command=random_generation).grid(
                row=1, column=4, sticky="w", padx=(6, 0), pady=(6, 0))
            pick.bind("<<ComboboxSelected>>", show_generation)
            generation_var.set(str(there[0]) if there else "")
            show_generation()

        # ---- Random last names (the Virtual Villagers patcher's random_dialog, the owner, 2026-12-07)
        def random_dialog() -> tk.Toplevel | None:
            """Random last names from the list, for everyone in the family tree or only those with none, each their own
            or one a family shares (children follow their parents' new names by the rules). The boxes show the names
            at once (red bold); Reroll draws others; any box can still be edited; nothing is written until Save."""
            tree = state["tree"]
            if tree is None or not tree.people:
                return None
            earlier = tree_names.earlier_last_names(tree)
            snapshot = boxes()
            saved = {k: set(state[k]) for k in ("typed", "pinned", "held", "given")}
            saved_unfit = dict(state["unfit"])
            remembered = state["random"] or {"who": "missing", "families": True, "seed": tree_names.random_seed()}
            sub = tk.Toplevel(dialog)
            sub.title(T("gui.random_last_names", "Random last names"))
            sub.transient(dialog)
            sub_frame = scrollable_frame(sub, padding=12)
            who_var = tk.StringVar(value=remembered["who"])
            families_var = tk.StringVar(value="family" if remembered["families"] else "each")
            seed_var = tk.StringVar(value=str(remembered["seed"]))
            summary = tk.StringVar()
            ttk.Label(sub_frame, wraplength=520, justify="left",
                      text=T("gui.random_last_names_intro",
                             "Random last names, drawn from the list, for everyone in the family tree, living and "
                             "dead. The names show in the Last Names window behind this one in red bold; change any of "
                             "them, or press Reroll for others. Nothing is written until you press Save in the Last "
                             "Names window.")).pack(anchor="w")
            who_box = ttk.LabelFrame(sub_frame, text=T("gui.random_who", "Who"), padding=8)
            who_box.pack(fill="x", pady=(8, 0))
            ttk.Radiobutton(who_box, text=T("gui.random_who_missing", "Only those who have no last name"),
                            variable=who_var, value="missing").pack(anchor="w")
            ttk.Radiobutton(who_box, text=T("gui.random_who_everyone", "Everyone (replaces the last names they have "
                                            "now)"), variable=who_var, value="everyone").pack(anchor="w")
            family_box = ttk.LabelFrame(sub_frame, text=T("gui.random_families", "Families"), padding=8)
            family_box.pack(fill="x", pady=(8, 0))
            ttk.Radiobutton(family_box, text=T("gui.random_each", "Fully random per person"), variable=families_var,
                            value="each").pack(anchor="w")
            ttk.Radiobutton(family_box, text=T("gui.random_family", "Each family shares one random name (founders and "
                                               "married-in spouses get one from the list; children follow their "
                                               "parents by the family's rules)"),
                            variable=families_var, value="family").pack(anchor="w")
            seed_row = ttk.Frame(sub_frame)
            seed_row.pack(anchor="w", pady=(8, 0))
            ttk.Label(seed_row, text=T("gui.seed_label", "Seed:")).pack(side="left")
            ttk.Entry(seed_row, textvariable=seed_var, width=10).pack(side="left", padx=(6, 0))
            ttk.Label(sub_frame, textvariable=summary, wraplength=520, justify="left").pack(anchor="w", pady=(8, 0))

            def restore() -> None:
                fill(snapshot)
                for k in ("typed", "pinned", "held", "given"):
                    state[k].clear()
                    state[k].update(saved[k])
                state["unfit"].clear()
                state["unfit"].update(saved_unfit)

            def seed_now() -> int | None:
                try:
                    return int(seed_var.get().strip())
                except ValueError:
                    return None

            def preview(*_args) -> None:
                restore()
                seed = seed_now()
                if seed is None:
                    summary.set(T("gui.seed_whole_number", "The seed is a whole number."))
                    refresh_check()
                    return
                targets = tree_names.random_targets(tree, who_var.get(), snapshot)
                found = tree_names.assign(tree_now(), targets, boxes=snapshot, mode="random",
                                          families=families_var.get() == "family", seed=seed)
                changed = {pid: last for pid, last in found.lasts.items() if last != snapshot.get(pid, "")}
                fill(changed)
                # one name a family shares: a child's is their parents' by the rules, not one the player gave them, so
                # it still follows when a parent's name or a rule changes
                # (theirs too when it is the name they had, or one typed or drawn before)
                follows = ({pid for pid in found.lasts if not tree.by_id[pid].root}
                           if families_var.get() == "family" else set())
                state["pinned"].update(set(changed) - follows)
                for kind in ("pinned", "given", "typed"):
                    state[kind] -= follows
                state["held"] -= set(changed) | follows        # left alone by an earlier one, not by this
                state["held"].update(pid for pid in state["vars"] if pid not in state["pinned"]
                                     and pid not in state["typed"] and pid not in follows)
                for pid in targets:
                    state["unfit"].pop(pid, None)
                state["unfit"].update(found.unfit)
                text = T("gui.random_count", "{count} people get a new last name.", count=len(changed))
                if found.unfit:
                    text += " " + T("gui.random_unfit", "{count} cannot be given one and are left as they are: "
                                    "{people}.", count=len(found.unfit),
                                    people="; ".join(f"{tree.by_id[pid].name.rstrip(' ')} ({why})"
                                                     for pid, why in found.unfit.items()))
                summary.set(text)
                refresh_check()

            def reroll() -> None:
                seed_var.set(str(tree_names.random_seed()))

            def apply_it() -> None:
                if seed_now() is None:
                    return
                now_boxes = boxes()
                changed_now = [p for p in tree.people if now_boxes.get(p.pid, "") != snapshot.get(p.pid, "")]
                replaced = [p for p in changed_now if snapshot.get(p.pid)]
                if who_var.get() == "everyone" and replaced and not messagebox.askokcancel(
                        T("gui.random_last_names", "Random last names"),
                        T("gui.random_replace_question", "This changes the last name of {count} people who have one "
                          "now, so the whole family's names change: in the save, in every log and in the family "
                          "tree. A backup of the save folder is made first, and nothing is written until you press "
                          "Save in the Last Names window.\n\nReplace their last names?", count=len(replaced)),
                        icon="warning", parent=sub):
                    return
                asked = [p for p in changed_now if p.pid in earlier and not snapshot.get(p.pid)]
                if asked:
                    lines = "\n".join(T("gui.earlier_record", "{person}: an earlier record calls them {names}",
                                        person=p.label(),
                                        names=T("gui.or", " or ").join(earlier[p.pid]))
                                      for p in asked)
                    answer = messagebox.askyesnocancel(
                        T("gui.random_last_names", "Random last names"),
                        T("gui.earlier_records_question", "Earlier records give these people a last name:\n\n{lines}"
                          "\n\nYes: give them the random names anyway.\nNo: leave them as they are (no change).\n"
                          "Cancel: go back.", lines=lines), icon="warning", parent=sub)
                    if answer is None:
                        return
                    if not answer:
                        fill({p.pid: snapshot[p.pid] for p in asked})
                        for p in asked:
                            if p.pid not in saved["pinned"]:
                                state["pinned"].discard(p.pid)
                            state["held"].add(p.pid)
                        refresh_check()
                remembered.update(who=who_var.get(), families=families_var.get() == "family", seed=seed_now())
                state["random"] = remembered
                state["how"] = "Random last names (Last Names window)"
                close_sub()

            def close_sub() -> None:
                sub.destroy()
                self._regrab(dialog)

            def cancel() -> None:
                restore()
                refresh_check()
                close_sub()

            for variable in (who_var, families_var, seed_var):
                variable.trace_add("write", preview)
            row = ttk.Frame(sub_frame)
            row.pack(anchor="w", pady=(12, 0))
            ttk.Button(row, text=T("gui.reroll", "Reroll"), command=reroll).pack(side="left")
            ttk.Button(row, text=T("gui.use_these", "Use these"), command=apply_it).pack(side="left", padx=(16, 0))
            ttk.Button(row, text=T("gui.cancel", "Cancel"), command=cancel).pack(side="left", padx=8)
            sub.protocol("WM_DELETE_WINDOW", cancel)
            preview()
            sub._vf1_who = who_var  # type: ignore[attr-defined]
            sub._vf1_families = families_var  # type: ignore[attr-defined]
            sub._vf1_seed = seed_var  # type: ignore[attr-defined]
            sub._vf1_summary = summary  # type: ignore[attr-defined]
            sub._vf1_reroll = reroll  # type: ignore[attr-defined]
            sub._vf1_use = apply_it  # type: ignore[attr-defined]
            sub._vf1_cancel = cancel  # type: ignore[attr-defined]
            self._hold(sub)
            return sub

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
            load_people()

        def start() -> None:
            info, where = chosen_slot(), folder()
            if info is None or where is None or state["tree"] is None:
                return
            renames, own, who = wanted()
            renames = {key: next(iter(news)) for key, news in renames.items()}
            rule = rule_key()
            everyone = any(key not in state["living"] for key in renames)
            if renames:
                lines = "\n".join(f"{key[0]} -> {new}" for key, new in renames.items())
                left = [f"{state['tree'].by_id[pid].name.rstrip(' ')}: {why}" for pid, why in state["unfit"].items()
                        if pid in state["tree"].by_id]
                more = ("\n\n" + T("gui.last_names_left_list", "Left as they are (no last name could be given):\n"
                                   "{people}", people="\n".join(left))) if left else ""
                if not messagebox.askyesno(
                        T("gui.last_names", "Last Names"),
                        T("gui.last_names_confirm", "Rename these members of \"{family}\" (Save {slot}) in the save, "
                          "in every log and in the family tree?\n\n{lines}{more}\n\nThe save folder is backed up "
                          "first.", family=info.name, slot=info.slot, lines=lines, more=more), parent=dialog):
                    return
            how = state["how"]
            whole = set(state["tree"].record.whole)
            given = {state["tree"].by_id[pid].key for pid in mine()} - {None}
            try:
                result = self._run_with_wait(
                    T("gui.giving_last_names_wait", "Giving the last names…\n\nThe save folder is backed up first."),
                    lambda: last_names.give_last_names(where, info.slot, renames, rule, own, everyone=everyone,
                                                       how=how, whole=whole, given=given))
            except (last_names.LastNamesError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(T("gui.last_names_nothing", "Last Names: nothing was changed."))
                messagebox.showerror(T("gui.last_names", "Last Names"), patcher.shown_path(exc), parent=dialog)
                load_people(quiet=True)             # the error is shown once
                return
            self.status_var.set(T("gui.last_names_saved_status", "Last Names: Save {slot} saved.", slot=info.slot))
            self._log_history_links(E("gui.last_names", "Last Names"), where, [info.slot])
            message = T("gui.last_names_saved", "The last-name rules of \"{family}\" (Save {slot}) are saved.",
                        family=info.name, slot=info.slot)
            if result.renamed:
                message += "\n\n" + T("gui.last_names_renamed", "{renamed} family member(s) renamed; {changed} file(s) "
                                      "changed and read back.", renamed=len(result.renamed),
                                      changed=len(result.changed))
                message += "\n\n" + T("gui.backup_line", "Backup: {folder}", folder=result.backup.backup_folder)
            messagebox.showinfo(T("gui.last_names", "Last Names"), message, parent=dialog)
            load_people()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            load_people()

        save_button.configure(command=start)
        random_button.configure(command=random_dialog)
        suggest_button.configure(command=suggest)
        fix_button.configure(command=fix_wrong)
        none_button.configure(command=none_for_all)
        sort_var.trace_add("write", resort)
        rule_var.trace_add("write", rules_changed)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", lambda _e: load_people())
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog._vf1_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf1_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf1_slot_list = slot_list  # type: ignore[attr-defined]
        dialog._vf1_rule_var = rule_var  # type: ignore[attr-defined]
        dialog._vf1_rows = state  # type: ignore[attr-defined]
        dialog._vf1_waiting_var = waiting_var  # type: ignore[attr-defined]
        dialog._vf1_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf1_unfit_var = unfit_var  # type: ignore[attr-defined]
        dialog._vf1_save_button = save_button  # type: ignore[attr-defined]
        dialog._vf1_wrong_var = wrong_var  # type: ignore[attr-defined]
        dialog._vf1_sort_var = sort_var  # type: ignore[attr-defined]
        dialog._vf1_fix_button = fix_button  # type: ignore[attr-defined]
        dialog._vf1_fix_wrong = fix_wrong  # type: ignore[attr-defined]
        dialog._vf1_suggest = suggest  # type: ignore[attr-defined]
        dialog._vf1_none_for_all = none_for_all  # type: ignore[attr-defined]
        dialog._vf1_one_name = one_name  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        dialog._vf1_choose = choose  # type: ignore[attr-defined]
        dialog._vf1_random = random_dialog  # type: ignore[attr-defined]
        dialog._vf1_generation_var = generation_var  # type: ignore[attr-defined]
        dialog._vf1_whole_var = whole_var  # type: ignore[attr-defined]
        dialog._vf1_set_generation = set_generation  # type: ignore[attr-defined]
        dialog._vf1_show_generation = show_generation  # type: ignore[attr-defined]
        dialog._vf1_generation_rows = generation_state  # type: ignore[attr-defined]
        dialog._vf1_random_one = random_one  # type: ignore[attr-defined]
        dialog._vf1_random_generation = random_generation  # type: ignore[attr-defined]
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog, focus=rule_box)
        return dialog

    # ------------------------------------------------------------------ Copy Player Slot

    def copy_player_slot(self) -> tk.Toplevel | None:
        """Pick a save folder, a family to copy, a slot (empty, or one to replace) and a new name (the Fish & Plant Tycoon patcher's
        Copy Slot, laid out as Rename Family). The lists are read from the saves and are only for choosing; every
        refusal comes from vf1_copy_slot. The copy itself runs off the main thread."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(T("gui.copy_player_slot", "Copy Player Slot"),
                                 T("gui.no_documents", "Windows did not report where your Documents folder is, so the "
                                   "save folders cannot be found."))
            return None
        folders = [folder for folder in folders if any(s.name is not None for s in copy_slot.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                T("gui.copy_player_slot", "Copy Player Slot"),
                T("gui.no_family_saves_found", "No modded family saves were found in {folder}.\n\nStart a family in "
                  "the modded game first; it makes its save folder then.", folder=documents / "LDW"))
            return None
        return self._show_copy_dialog(folders)

    def _copy_prompt(self, parent: tk.Misc, text: str, title: str | None = None) -> tk.Toplevel:
        """The Yes / No question before a copy, held the Windows way. No is the default: it has the focus, and
        Return and Escape answer No (as the Virtual Villagers patcher's Move Files question); only a click on Yes
        (or Space on it) copies. The answer is in prompt._vf1_answer["yes"]."""
        prompt = tk.Toplevel(parent)
        prompt.title(title if title is not None else T("gui.copy_player_slot", "Copy Player Slot"))
        prompt.transient(parent)
        answer = {"yes": False}
        frame = scrollable_frame(prompt, padding=16)          # both bars, resizable (the owner, 2026-12-12)
        ttk.Label(frame, text=text, wraplength=480, justify="left").pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(14, 0))

        def finish(yes: bool) -> None:
            answer["yes"] = yes
            prompt.destroy()

        yes_button = ttk.Button(buttons, text=T("gui.yes", "Yes"), command=lambda: finish(True))
        yes_button.pack(side="left")
        no_button = ttk.Button(buttons, text=T("gui.no", "No"), default="active", command=lambda: finish(False))
        no_button.pack(side="left", padx=(8, 0))
        for key in ("<Return>", "<KP_Enter>", "<Escape>"):
            prompt.bind(key, lambda _event: finish(False))
        prompt.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        prompt._vf1_answer = answer  # type: ignore[attr-defined]
        prompt._vf1_text = text  # type: ignore[attr-defined]
        prompt._vf1_yes = yes_button  # type: ignore[attr-defined]
        prompt._vf1_no = no_button  # type: ignore[attr-defined]
        self._hold(prompt, focus=no_button)
        return prompt

    def _ask_copy(self, parent: tk.Misc, text: str) -> bool:
        """Ask before a copy (see _copy_prompt); True only when the player clicked Yes."""
        prompt = self._copy_prompt(parent, text)
        prompt.wait_window()
        return bool(prompt._vf1_answer["yes"])  # type: ignore[attr-defined]

    def _ask_slot(self, parent: tk.Misc, title: str, text: str) -> bool:
        """Move's and Delete's Yes / No (the copy's prompt under their own title); True only after a click on Yes."""
        prompt = self._copy_prompt(parent, text, title)
        prompt.wait_window()
        return bool(prompt._vf1_answer["yes"])  # type: ignore[attr-defined]

    def _preview_prompt(self, parent: tk.Misc, title: str, message: str, lines: list[str],
                        question: str) -> tk.Toplevel:
        """Yes / No under a scrolled list of every file (the Virtual Villagers patcher's Move / Delete preview); No is
        the default: it has the focus, and Return, Escape and closing the window answer No."""
        prompt = tk.Toplevel(parent)
        prompt.title(title)
        prompt.transient(parent)
        answer = {"yes": False}
        # The window's page, both bars always shown (the owner, 2026-12-12); the list in it has its own.
        frame = window_page(prompt, padding=16)
        ttk.Label(frame, text=message, wraplength=640, justify="left").pack(anchor="w")
        box, listing = scroll_both.scrolled(frame, tk.Text, width=96, height=16, wrap="none", font="TkDefaultFont")
        box.pack(fill="both", expand=True, pady=(8, 0))
        listing.insert("1.0", "\n".join(lines))
        listing.configure(state="disabled")
        ttk.Label(frame, text=question).pack(anchor="w", pady=(8, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(12, 0))

        def finish(yes: bool) -> None:
            answer["yes"] = yes
            prompt.destroy()

        yes_button = ttk.Button(buttons, text=T("gui.yes", "Yes"), command=lambda: finish(True))
        yes_button.pack(side="left")
        no_button = ttk.Button(buttons, text=T("gui.no", "No"), default="active", command=lambda: finish(False))
        no_button.pack(side="left", padx=(8, 0))
        for key in ("<Return>", "<KP_Enter>", "<Escape>"):
            prompt.bind(key, lambda _event: finish(False))
        prompt.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        prompt._vf1_answer = answer  # type: ignore[attr-defined]
        prompt._vf1_text = message  # type: ignore[attr-defined]
        prompt._vf1_lines = list(lines)  # type: ignore[attr-defined]
        prompt._vf1_yes = yes_button  # type: ignore[attr-defined]
        prompt._vf1_no = no_button  # type: ignore[attr-defined]
        open_page_window(prompt, frame)
        self._hold(prompt, focus=no_button)
        return prompt

    def _ask_preview(self, parent: tk.Misc, title: str, message: str, lines: list[str], question: str) -> bool:
        """Ask under the list of every file (see _preview_prompt); True only when the player clicked Yes."""
        prompt = self._preview_prompt(parent, title, message, lines, question)
        prompt.wait_window()
        return bool(prompt._vf1_answer["yes"])  # type: ignore[attr-defined]

    def _show_copy_dialog(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog(T("gui.copy_player_slot", "Copy Player Slot"))
        ttk.Label(
            frame,
            text=T("gui.copy_intro_copy",
                   "Copies a family into another save slot under a new name, with everything the patcher keeps for "
                   "it (its Family History log, Family Tree files, Children, Outfits and Slot files). The family you "
                   "copy is not changed. The game must be closed: it saves by itself every 10 minutes and when you "
                   "quit it, which would write over the new slot. The save folder is backed up first, into <save "
                   "folder>\\Backups\\<date and time> Before Copy. A slot with no save file is empty, as the "
                   "game sees it. Copying into a slot that holds a family replaces that family (you are asked first); "
                   "its files are kept in Backups\\<date> Replaced Save <N>.")
            + " " + T("gui.copy_intro_time_skip",
                      "A time skip under way is not copied: it goes on in its own slot, so it is never lived or paid "
                      "for twice, and the message after the copy says so. Move and Delete take it with the slot.")
            + "\n\n"
            + T("gui.copy_intro_move",
                "Move instead takes the family itself, keeping its name, to the other slot with everything tied to "
                "its slot -- its save and the game's older copies of it, its Family History log, Family Tree files, "
                "Children, Outfits, Names and Slot files -- and leaves its slot empty. You see every file before "
                "saying Yes; the folder is backed up first (\"before move\").")
            + "\n\n"
            + T("gui.copy_intro_delete",
                "Delete sends every file of a slot -- its save, logs, data, family tree files and its files inside "
                "every backup -- to the Recycle Bin, where it can be put back. Pictures stay. You see every file and "
                "are asked twice."),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        name_var = tk.StringVar()
        counter_var = tk.StringVar()
        problem_var = tk.StringVar()
        mode_var = tk.StringVar(value="copy")
        state: dict = {"slots": [], "families": [], "targets": [], "deletable": []}

        ttk.Label(frame, text=T("gui.save_folder_label", "Save folder:")).grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text=T("gui.do_label", "Do:")).grid(row=2, column=0, sticky="nw", pady=(4, 0))
        modes = ttk.Frame(frame)
        modes.grid(row=2, column=1, columnspan=2, sticky="w", pady=(4, 2))
        for value, words in (("copy", T("gui.mode_copy", "Copy (a second family, under a new name)")),
                             ("move", T("gui.mode_move", "Move (the same family and all its files; its slot is left "
                                        "empty)")),
                             ("delete", T("gui.mode_delete", "Delete (every file of the slot to the Recycle Bin; "
                                          "pictures stay)"))):
            ttk.Radiobutton(modes, text=words, value=value, variable=mode_var).pack(anchor="w")
        from_words = {"copy": T("gui.copy_family_label", "Copy family:"),
                      "move": T("gui.move_family_label", "Move family:"),
                      "delete": T("gui.delete_slot_label", "Delete slot:")}
        button_words = {"copy": T("gui.copy_button", "Copy"), "move": T("gui.move_button", "Move"),
                        "delete": T("gui.delete_button", "Delete")}
        from_label = ttk.Label(frame, text=from_words["copy"])
        from_label.grid(row=3, column=0, sticky="nw", pady=(4, 0))
        source_box, source_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        source_box.grid(row=3, column=1, columnspan=2, sticky="we", pady=(4, 2))
        to_label = ttk.Label(frame, text=T("gui.into_slot_label", "Into slot:"))
        to_label.grid(row=4, column=0, sticky="nw", pady=(4, 0))
        target_box, target_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        target_box.grid(row=4, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text=T("gui.new_name_label", "New name:")).grid(row=5, column=0, sticky="w", pady=(8, 0))
        name_entry = ttk.Entry(frame, textvariable=name_var, width=36)
        name_entry.grid(row=5, column=1, sticky="w", pady=(8, 0))
        counter = ttk.Label(frame, textvariable=counter_var)
        counter.grid(row=5, column=2, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))
        note_var = tk.StringVar()           # a name the save keeps as a short form: allowed, and what the game shows
        ttk.Label(frame, textvariable=note_var, wraplength=560, justify="left").grid(
            row=7, column=0, columnspan=3, sticky="w")
        buttons = ttk.Frame(frame)
        buttons.grid(row=8, column=0, columnspan=3, sticky="w", pady=(12, 0))
        copy_button = ttk.Button(buttons, text=button_words["copy"])
        copy_button.pack(side="left")
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf1_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=9, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen(listbox: tk.Listbox, key: str):
            picked = listbox.curselection()
            return state[key][picked[0]] if picked and picked[0] < len(state[key]) else None

        def mode() -> str:
            return mode_var.get()

        def refresh_check(*_args) -> None:
            name = name_var.get()
            how = mode()
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(
                folder(), chosen(source_list, "deletable" if how == "delete" else "families")), export=False)
            from_label.configure(text=from_words[how])
            to_label.configure(text="" if how == "delete" else T("gui.into_slot_label", "Into slot:"))
            target_list.configure(state="disabled" if how == "delete" else "normal")
            name_entry.configure(state="normal" if how == "copy" else "disabled")
            copy_button.configure(text=button_words[how])
            if how != "copy":
                counter_var.set(T("gui.keeps_its_name", "(the family keeps its name)") if how == "move" else "")
                note_var.set("")
                counter.configure(foreground="")
                problem = None
                if folder() is None:
                    problem = T("gui.no_save_folder_found", "No save folder was found for this game.")
                elif how == "delete":
                    if chosen(source_list, "deletable") is None:
                        problem = (T("gui.nothing_to_delete", "No slot of this save folder has any file to delete.")
                                   if not state["deletable"] else T("gui.choose_slot_delete", "Choose a slot to "
                                                                    "delete."))
                else:
                    source, target = chosen(source_list, "families"), chosen(target_list, "targets")
                    if source is None:
                        problem = T("gui.choose_family_move", "Choose a family to move.")
                    elif source.problem:
                        problem = source.problem
                    elif target is None:
                        problem = T("gui.choose_slot_move", "Choose a slot to move to.")
                    elif target.slot == source.slot:
                        problem = T("gui.move_onto_itself", "Choose another slot to move to: a family cannot be moved "
                                    "onto itself.")
                problem_var.set(problem or "")
                copy_button.configure(state="normal" if problem is None else "disabled")
                return
            counter_var.set(rename_family.room_text(name))
            counter.configure(foreground="#a01010" if rename_family.room_used(name) > rename_family.MAX_LENGTH else "")
            source, target = chosen(source_list, "families"), chosen(target_list, "targets")
            problem = None
            if folder() is None:
                problem = T("gui.no_save_folder_found", "No save folder was found for this game.")
            elif source is None:
                problem = T("gui.choose_family_copy", "Choose a family to copy.")
            elif source.problem:
                problem = source.problem
            elif target is None:
                problem = T("gui.choose_slot_copy", "Choose a slot to copy into.")
            elif target.slot == source.slot:
                problem = T("gui.copy_onto_itself", "Choose another slot to copy into: a family cannot be copied onto "
                            "itself.")
            elif name:
                problem = rename_family.name_problem(name)
            problem_var.set(problem or "")
            note_var.set(rename_family.long_name_note(name) if problem is None else "")
            copy_button.configure(state="normal" if problem is None and bool(name) else "disabled")

        def load_slots(*_args) -> None:
            target_list.configure(state="normal")          # a disabled list cannot be filled
            source_list.delete(0, "end")
            target_list.delete(0, "end")
            state["slots"], state["families"], state["targets"], state["deletable"] = [], [], [], []
            where = folder()
            if where is not None:
                state["slots"] = copy_slot.read_slots(where)
                state["families"] = [info for info in state["slots"] if info.name is not None]
                state["targets"] = list(state["slots"])          # any slot but the source; a used one is replaced
                if mode() == "delete":
                    # Delete's own list: every slot with any file Delete finds (vf1_delete_slot.deletable_slots).
                    state["deletable"] = delete_slot.deletable_slots(where)
                    for _slot, label in state["deletable"]:
                        source_list.insert("end", label)
                    if state["deletable"]:
                        source_list.selection_set(0)
                else:
                    for info in state["families"]:
                        source_list.insert("end", info.label)
                    first = next((n for n, info in enumerate(state["families"]) if not info.problem), None)
                    if first is not None:
                        source_list.selection_set(first)
                for info in state["targets"]:
                    target_list.insert("end", info.label)
                empty = next((n for n, info in enumerate(state["targets"]) if info.empty), None)
                if empty is not None:
                    target_list.selection_set(empty)
            refresh_check()

        def start_move(source, target, where: Path) -> None:
            """Move (the Virtual Villagers patcher's confirm_and_move): refused at once while the game runs; a target
            that holds a family gets the replace question first; then the move's question over the list of every
            file. Only Yes to both backs up and moves exactly what was listed."""
            title = T(move_slot.TITLE)
            nothing = T("gui.move_nothing", "Move Player Slot: nothing was moved.")
            try:
                move_slot._refuse_if_running(where, save_backup.WindowsProcesses())
                plan = move_slot.plan_move(where, source.slot, target.slot)
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(nothing)
                messagebox.showerror(title, patcher.shown_path(exc), parent=dialog)
                load_slots()
                return
            if plan.overwritten is not None and not self._ask_slot(
                    dialog, title, move_replace_text(where, plan.name, source.slot, target.slot,
                                                     plan.overwritten or T("gui.unreadable", "(unreadable)"))):
                self.status_var.set(nothing)
                return
            if not self._ask_preview(dialog, title, move_prompt_text(where, plan), move_preview_lines(plan),
                                     T("gui.move_it", "Move it?")):
                self.status_var.set(nothing)
                return
            shown = plan.signature()
            try:
                result = self._run_with_wait(
                    T("gui.moving_wait", "Moving the slot…\n\nThe save folder is backed up first."),
                    lambda: move_slot.move_slot(where, source.slot, target.slot, expected=shown))
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(nothing)
                messagebox.showerror(title, patcher.shown_path(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(T("gui.moved_status", "Move Player Slot: {name} moved from Save {source} to Save "
                                  "{target}.", name=result.name, source=result.source, target=result.target))
            self._log_links(E(move_slot.TITLE), result.links)
            if result.recycled:
                self._append_log(E("gui.moved_report_recycled_log", "Move Player Slot: Save {source}'s old "
                                   "reconciliation report ({count} file(s) in Logs\\Reconciliation) was sent to the "
                                   "Recycle Bin, not moved; Save {target}'s is written again the next time a family "
                                   "window shows it.", source=result.source, target=result.target,
                                   count=len(result.recycled)) + "\n")
            if result.not_recycled:
                self._append_log(E("gui.moved_report_left_log", "Move Player Slot: Save {source}'s old reconciliation "
                                   "report could not be sent to the Recycle Bin ({problem}); it is still here:",
                                   source=result.source, problem=result.recycle_problem) + "\n"
                                 + "".join(f"  {lp.shown_path(p)}\n" for p in result.not_recycled))
            aside = ("\n\n" + T("gui.moved_aside", "What Save {target} held before is kept in {folder}.",
                                target=result.target, folder=result.set_aside)
                     if result.set_aside else "")
            messagebox.showinfo(
                title,
                T("gui.moved", "\"{name}\" was moved from Save {source} to Save {target} ({folder}), with {moved} "
                  "file(s); {updated} of them now name Save {target} inside. Save {source} is empty. Every file was "
                  "read back.", name=result.name, source=result.source, target=result.target, folder=where.name,
                  moved=len(result.moved), updated=len(result.updated))
                + aside + "\n\n" + T("gui.backup_line", "Backup: {folder}", folder=result.backup.backup_folder),
                parent=dialog)
            load_slots()

        def start_delete(slot: int, where: Path) -> None:
            """Delete (the Virtual Villagers patcher's confirm_and_delete): refused at once while the game runs; every
            file is listed first, then a second question names the family. Only Yes to both sends exactly what was
            listed to the Recycle Bin."""
            title = T(delete_slot.TITLE)
            nothing = T("gui.delete_nothing", "Delete Player Slot: nothing was deleted.")
            try:
                delete_slot._refuse_if_running(where, save_backup.WindowsProcesses())
                plan = delete_slot.plan_delete(where, slot)
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(nothing)
                messagebox.showerror(title, patcher.shown_path(exc), parent=dialog)
                load_slots()
                return
            delete_slot.warm_recycle_bin(where)      # the drive's Recycle Bin question, answered while the list is read
            if not self._ask_preview(dialog, title, delete_prompt_text(where, plan), plan.preview(),
                                     T("gui.delete_it", "Delete it?")) \
                    or not self._ask_slot(dialog, title, delete_final_text(plan)):
                self.status_var.set(nothing)
                return
            shown = plan.signature()
            try:
                result = self._run_with_wait(
                    T("gui.deleting_wait", "Sending the slot's files to the Recycle Bin…"),
                    lambda: delete_slot.delete_slot(where, slot, expected=shown))
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(nothing)
                messagebox.showerror(title, patcher.shown_path(exc), parent=dialog)
                load_slots()
                return
            self._log_links(E(delete_slot.TITLE), result.links)
            notes = ("\n\n" + "\n".join(result.notes)) if result.notes else ""
            kept = (" " + T("gui.pictures_kept", "{count} picture(s) were kept.", count=len(result.pictures))
                    if result.pictures else "")
            if result.problem is None:
                self.status_var.set(T("gui.deleted_status", "Delete Player Slot: Save {slot} sent to the Recycle "
                                      "Bin.", slot=result.slot))
                messagebox.showinfo(
                    title,
                    T("gui.deleted", "Save {slot} ({name}) was deleted: {count} file(s), from this save folder and "
                      "{backups} backup(s), are in the Recycle Bin, where they can be put back.", slot=result.slot,
                      name=result.name or T("gui.no_family", "no family"), count=len(result.recycled),
                      backups=result.backups_touched) + kept + notes, parent=dialog)
            else:
                self.status_var.set(T("gui.partly_deleted_status", "Delete Player Slot: Save {slot} was only partly "
                                      "deleted.", slot=result.slot))
                # Every file still here in the Run Log too, by its full path (the message names the first 25).
                self._append_log(delete_slot.run_log_text(result))
                messagebox.showerror(
                    title,
                    T("gui.partly_deleted", "{problem} {recycled} file(s) are in the Recycle Bin; {left} are still "
                      "here:", problem=result.problem, recycled=len(result.recycled), left=len(result.not_recycled))
                    + f"\n\n{delete_slot.left_text(result)}{notes}", parent=dialog)
            load_slots()

        def start() -> None:
            if mode() == "delete":
                picked, where = chosen(source_list, "deletable"), folder()
                if picked is not None and where is not None:
                    start_delete(picked[0], where)
                return
            source, target, where = chosen(source_list, "families"), chosen(target_list, "targets"), folder()
            if source is None or target is None or where is None or target.slot == source.slot:
                return
            if mode() == "move":
                start_move(source, target, where)
                return
            new_name = name_var.get()
            problem = rename_family.name_problem(new_name)
            title = T("gui.copy_player_slot", "Copy Player Slot")
            if problem is not None:
                messagebox.showerror(title, problem, parent=dialog)
                return
            replacing = not target.empty
            if not self._ask_copy(dialog, copy_prompt_text(source.name, source.slot, target.slot, new_name, where,
                                                           replacing, target.name)):
                return
            try:
                result = self._run_with_wait(
                    T("gui.copying_wait", "Copying the family…\n\nThe save folder is backed up first."),
                    lambda: copy_slot.copy_slot(where, source.slot, target.slot, new_name, replace=replacing))
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(T("gui.copy_nothing", "Copy Player Slot: nothing was copied."))
                messagebox.showerror(title, patcher.shown_path(exc), parent=dialog)
                load_slots()
                return
            old_name = result.old_name or T("gui.no_name", "(no name)")
            self.status_var.set(T("gui.copied_status", "Copy Player Slot: {old} was copied to Save {target} as "
                                  "{new}.", old=old_name, target=result.target, new=result.new_name))
            self._log_links(E("gui.copy_player_slot", "Copy Player Slot"), result.links)
            report_left = [p for p in result.left_out if copy_slot.regenerated(Path(*p.parts[2:]))]
            if report_left:
                self._append_log(E("gui.copied_left_out_log", "Copy Player Slot: Save {source}'s Logs\\Reconciliation "
                                   "({count} file(s)) was left out of the copy; Save {target}'s is written again the "
                                   "next time a family window shows it.", source=result.source, target=result.target,
                                   count=len(report_left)) + "\n")
            not_copied = ""
            for skip in result.time_skips:                 # a time skip under way: never lived or paid for twice
                save_name = skip.path.name[:-len(".dat")]
                if save_name.casefold() == rename_family.save_path(where, result.source).name.casefold():
                    not_copied += "\n\n" + T(
                        "gui.copied_time_skip", "Not copied: the time skip under way in Save {source} (years lived: "
                        "{done} of {years}). It goes on in Save {source}; Save {target} starts with no time skip, so "
                        "it is never lived or paid for twice.", source=result.source, target=result.target,
                        done=skip.done, years=skip.years)
                else:
                    not_copied += "\n\n" + T(
                        "gui.copied_time_skip_older", "Not copied: the time skip under way in {save}, an older save "
                        "of Save {source} (years lived: {done} of {years}).", save=save_name, source=result.source,
                        done=skip.done, years=skip.years)
                self._append_log(E("gui.copied_time_skip_log", "Copy Player Slot: Save {source}'s time skip under "
                                   "way (years lived: {done} of {years}; price paid: {paid}) was left out of the "
                                   "copy: {file}.", source=result.source, done=skip.done, years=skip.years,
                                   paid="yes" if skip.paid else "no", file=skip.path) + "\n")
            if result.replaced:
                cleared = " " + T("gui.copy_cleared_replaced", "{family}'s files were moved into {folder}.",
                                  family=result.replaced_name or T("gui.the_old_family", "The old family"),
                                  folder=result.aside_folder)
            elif result.set_aside:
                cleared = " " + T("gui.copy_cleared_left", "What a deleted family left there was moved into "
                                  "{folder}.", folder=result.aside_folder)
            else:
                cleared = ""
            messagebox.showinfo(
                title,
                T("gui.copied", "\"{old}\" (Save {source}) was copied to Save {target} as \"{new}\" ({folder}).",
                  old=old_name, source=result.source, target=result.target, new=result.new_name, folder=where.name)
                + "\n\n" + T("gui.copied_files", "{count} file(s) written and read back.", count=len(result.written))
                + cleared + not_copied + "\n\n" + T("gui.backup_line", "Backup: {folder}",
                                                    folder=result.backup.backup_folder),
                parent=dialog)
            name_var.set("")
            load_slots()

        def choose(source_index: int, target_index: int = 0) -> None:          # clicks (the tests)
            source_list.selection_clear(0, "end")
            source_list.selection_set(source_index)
            target_list.selection_clear(0, "end")
            target_list.selection_set(target_index)
            refresh_check()

        copy_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        source_list.bind("<<ListboxSelect>>", refresh_check)
        target_list.bind("<<ListboxSelect>>", refresh_check)
        name_var.trace_add("write", refresh_check)
        mode_var.trace_add("write", load_slots)        # Copy/Move list the families; Delete every slot with files
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog._vf1_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf1_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf1_source_list = source_list  # type: ignore[attr-defined]
        dialog._vf1_target_list = target_list  # type: ignore[attr-defined]
        dialog._vf1_name_var = name_var  # type: ignore[attr-defined]
        dialog._vf1_note_var = note_var  # type: ignore[attr-defined]
        dialog._vf1_counter_var = counter_var  # type: ignore[attr-defined]
        dialog._vf1_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf1_copy_button = copy_button  # type: ignore[attr-defined]
        dialog._vf1_mode_var = mode_var  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        dialog._vf1_choose = choose  # type: ignore[attr-defined]
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog, focus=name_entry)
        return dialog

    # ------------------------------------------------------------------ Game Mechanics

    def game_mechanics(self) -> tk.Toplevel:
        """Show how the game works underneath (patcher/vf1_game_mechanics.py), with the members of a family the save
        folders hold (vf1_game_mechanics_family). It only reads: no save is written (Browse... keeps the chosen exe
        in the patcher's own settings file). One window at a time; asking again brings it to the front."""
        window = getattr(self, "_game_mechanics_window", None)
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            return window
        import vf1_game_mechanics_family
        _documents, folders = self._save_folders()

        def find():
            """Refresh: the save folders and their families read again."""
            return vf1_game_mechanics_family.find_families(self._save_folders()[1])

        window = game_mechanics.open_window(self.root, vf1_game_mechanics_family.find_families(folders), find=find,
                                            exes=load_game_mechanics_exes(), save_exes=save_game_mechanics_exes)
        window.transient(self.root)
        self._game_mechanics_window = window
        return window

    # ------------------------------------------------------------------ Picture Studio

    def picture_maker(self):
        """Picture Studio: the family drawn as the game draws them, saved as PNGs (patcher/vf1_picture_maker.py). It
        only reads the saves and the game folder.  The save folders are the Tools tab's (and the stock game's); the
        game folders the patcher's modded output and vanilla folders.  It does not hold the patcher, as the Virtual
        Villagers patcher's Picture Studio does not: a patch run's "Please wait" window still holds every window of
        the patcher, Picture Studio too, while it runs (WaitWindow._take_grab)."""
        import vf1_picture_maker as picture_maker
        _documents, folders = self._save_folders()
        documents = save_backup.documents_folder()
        stock = documents / "LDW" / "Virtual Families" if documents is not None else None
        if stock is not None and stock.is_dir() and stock not in folders:
            folders.append(stock)
        games = [clean_path_text(var.get()) for var in (self.output_dir_var, self.game_dir_var)]
        window = picture_maker.open_window(
            self.root, save_folders=folders, game_folders=[Path(g) for g in games if g])
        window.window.transient(self.root)
        # The Text tab's name-fit line follows the Unicode rows ticked here (Render Unicode with In-Game Fonts, Use
        # Unicode Font), as the Virtual Families 2 patcher's.
        window.text_tab.follow_patcher(self)
        return window

    # ------------------------------------------------------------------ Game Text

    def game_text(self):
        """Any text in the game's own fonts, drawn as the game draws it, saved as a PNG: Picture Studio opened on its
        Text tab (patcher/vf1_game_text.py), as the Virtual Villagers patcher's "Game Text..." opens it; the window of
        its own is gone. It only reads the game folder."""
        window = self.picture_maker()
        window.show_tab("text")
        return window

    def unicode_font(self):
        """The font Use Unicode Font draws the game's text with (patcher/vf1_unicode_font.py), written into the
        modded folder's settings.ini [UnicodeFont]."""
        import vf1_unicode_font as unicode_font_window
        games = [clean_path_text(self.output_dir_var.get())]
        window = unicode_font_window.open_window(
            self.root, game_folders=[Path(g) for g in games if g], hold=self._hold,
            show_help=lambda: self._show_how_to_use("unicode_font"))
        window.window.transient(self.root)
        return window

    # ------------------------------------------------------------------ Skin Tones

    def skin_tones(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then a tone for each family member (the Virtual Families 2 patcher's Skin
        Tones window, laid out as Rename Family). The tones file is read and written by vf1_skin_tones; the change runs
        off the main thread."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(T("gui.skin_tones", "Skin Tones"),
                                 T("gui.no_documents", "Windows did not report where your Documents folder is, so the "
                                   "save folders cannot be found."))
            return None
        folders = [folder for folder in folders
                   if any(s.problem is None for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                T("gui.skin_tones", "Skin Tones"),
                T("gui.no_family_saves_found", "No modded family saves were found in {folder}.\n\nStart a family in "
                  "the modded game first; it makes its save folder then.", folder=documents / "LDW"))
            return None
        return self._show_skin_tones_dialog(folders)

    def _show_skin_tones_dialog(self, folders: list[Path]) -> tk.Toplevel:
        import random as _random
        import struct
        import vf1_genealogy as genealogy
        import vf1_tree_last_names as tree_names
        dialog, frame = self._scrolling_dialog(T("gui.skin_tones", "Skin Tones"))
        ttk.Label(
            frame,
            text=T(
                "gui.skin_tones_intro",
                "Choose each family member's skin tone, the one the Skin Tones patch draws in the game: S1 Porcelain "
                "to S10 Ebony, or Default/Base Game (the game's own skin). By generation below sets the tones of "
                "everyone in the family tree, the dead too, a generation at a time or one by one; their "
                "children and grandchildren then follow by the inheritance rule. Changed tones show in red bold; "
                "nothing is written until you press Apply. The game must be closed: it writes the tones itself when "
                "it saves. The save folder is backed up first, into <save folder>\\Backups\\<date and time> "
                "Before Tones, and the family's Family History log notes each change."
            ),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": [], "family": None, "rows": [], "tree": None, "tree_rows": [], "vars": {},
                       "labels": {}, "start": {}, "hand": set(), "pinned": set(), "unfit": {}, "generation": None}
        filling = [False]
        normal_font = tkfont.nametofont("TkDefaultFont")
        bold_font = normal_font.copy()
        bold_font.configure(weight="bold")
        dialog._vf1_bold_font = bold_font  # type: ignore[attr-defined]   # kept: a dropped font is deleted

        ttk.Label(frame, text=T("gui.save_folder_label", "Save folder:")).grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text=T("gui.family_label", "Family:")).grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text=T("gui.skin_tones_label", "Skin tones:")).grid(row=3, column=0, sticky="nw", pady=(8, 0))
        people = ttk.Frame(frame)
        people.grid(row=3, column=1, columnspan=2, sticky="we", pady=(8, 0))
        by_generation = ttk.LabelFrame(frame, text=T("gui.by_generation_tree", "By generation (everyone in the family "
                                                     "tree)"), padding=8)
        by_generation.grid(row=4, column=0, columnspan=3, sticky="we", pady=(10, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, columnspan=3, sticky="w", pady=(12, 0))
        apply_button = ttk.Button(buttons, text=T("gui.apply_button", "Apply"))
        apply_button.pack(side="left")
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf1_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def tone_of(pid: int) -> int:
            """The tone a tree row's box holds now (NONE: not set)."""
            row = next(r for r in state["tree_rows"] if r.person.pid == pid)
            if row.member is None:
                return skin_tones.NONE
            value = skin_tones.choice_value(state["vars"][pid].get(), row.member.birth)
            return row.member.tone if value is None else value

        def wanted() -> dict[int, int]:
            out: dict[int, int] = {}
            for member, box in state["rows"]:
                if box is None or member.entry is None:      # no entry yet: wanted_created adds theirs
                    continue
                value = skin_tones.choice_value(box.get(), member.birth)
                if value is not None and value != member.tone:
                    out[member.slot] = value
            return out

        def wanted_entries() -> dict[int, tuple]:
            """The people By generation changed who are not in the house: entry -> (person, tone)."""
            out: dict[int, tuple] = {}
            for row in state["tree_rows"]:
                if row.household or row.problem or row.entry is None:
                    continue
                tone = tone_of(row.person.pid)
                if tone != row.member.tone:
                    out[row.entry] = (row.member, tone)
            return out

        def wanted_created() -> list[tuple]:
            """The people the file keeps no tone for who were given one: (their new entry, the person, tone)."""
            return [(row.new, row.member, tone_of(row.person.pid)) for row in state["tree_rows"]
                    if row.creatable and tone_of(row.person.pid) != skin_tones.NONE]

        def restyle() -> None:
            """Red bold for each person whose tone the boxes would change (the Virtual Villagers patcher's look)."""
            for row in state["tree_rows"]:
                for label in state["labels"].get(row.person.pid, []):
                    changed = row.member is not None and not row.problem and tone_of(row.person.pid) != row.member.tone
                    with contextlib.suppress(tk.TclError):
                        label.configure(font=bold_font if changed else normal_font,
                                        foreground="#c00000" if changed else "")
            for member, box in state["rows"]:
                label = state["labels"].get(("slot", member.slot))
                if label is not None and box is not None:
                    value = skin_tones.choice_value(box.get(), member.birth)
                    changed = value is not None and value != member.tone
                    with contextlib.suppress(tk.TclError):
                        label.configure(font=bold_font if changed else normal_font,
                                        foreground="#c00000" if changed else "")

        def refresh_check(*_args) -> None:
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), chosen_slot()))
            family = state["family"]
            problem = None
            if folder() is None:
                problem = T("gui.no_save_folder_found", "No save folder was found for this game.")
            elif chosen_slot() is None:
                problem = T("gui.choose_family", "Choose a family.")
            elif family is not None and family.problem:
                problem = family.problem
            elif family is not None and not family.members:
                problem = T("gui.nobody_lives_here", "Nobody lives in this family's house.")
            problem_var.set(problem or "")
            apply_button.configure(state="normal" if problem is None
                                   and (wanted() or wanted_entries() or wanted_created()) else "disabled")
            restyle()

        def var_for(pid: int, label: str) -> tk.StringVar:
            if pid not in state["vars"]:
                var = tk.StringVar(value=label)
                var.trace_add("write", lambda *_a, pid=pid: None if filling[0] else hand_set(pid))
                state["vars"][pid] = var
            return state["vars"][pid]

        def hand_set(pid: int) -> None:
            state["hand"].add(pid)
            refresh_check()

        def set_tone(pid: int, tone: int) -> None:
            filling[0] = True
            try:
                state["vars"][pid].set(skin_tones.tone_label(tone))
            finally:
                filling[0] = False

        def autofill(sources) -> None:
            """The tones the inheritance rule gives the children (born, not adopted) of the people just set, and their
            children, oldest generation first (vf1_skin_tones.inherited_tone). A tone set by hand, or by Set or Random,
            is never changed."""
            tree = state["tree"]
            if tree is None:
                return
            # It flows only through tones that change: a child whose tone the file does not keep (grayed out), or
            # whose tone stays the same, passes nothing on (their children keep theirs).
            by_pid = {r.person.pid: r for r in state["tree_rows"]}
            changed = set(sources)
            for q in tree.people:                               # oldest generation first
                if q.pid in changed or q.adopted or not ({q.father, q.mother} & changed):
                    continue
                row = by_pid[q.pid]
                if q.pid in state["hand"] or q.pid in state["pinned"] or row.problem or row.member is None:
                    continue
                father = tone_of(q.father) if q.father in by_pid else skin_tones.NONE
                mother = tone_of(q.mother) if q.mother in by_pid else skin_tones.NONE
                tone = skin_tones.inherited_tone(father, mother)
                if tone is None:
                    state["unfit"][q.pid] = T("gui.no_parent_tone", "neither parent's tone is known")
                    continue
                state["unfit"].pop(q.pid, None)
                if tone != tone_of(q.pid):
                    set_tone(q.pid, tone)
                    changed.add(q.pid)

        def set_people(pairs) -> None:
            done = []
            for row, tone in pairs:
                pid = row.person.pid
                if row.problem or row.member is None or pid in state["hand"]:
                    continue
                set_tone(pid, tone)
                state["pinned"].add(pid)
                done.append(pid)
            autofill(done)
            refresh_check()

        def chose_one(row) -> None:
            """A tone picked in one person's box in By generation: theirs by hand; their descendants follow."""
            pid = row.person.pid
            state["hand"].add(pid)
            autofill([pid])
            refresh_check()

        def random_one(row) -> None:
            tones = [t for t in skin_tones.scale() if t != tone_of(row.person.pid)]
            state["hand"].discard(row.person.pid)
            set_people([(row, _random.SystemRandom().choice(tones))])

        generation_var = tk.StringVar()
        whole_var = tk.StringVar()

        def generation_rows():
            try:
                number = int(generation_var.get())
            except ValueError:
                return []
            return [r for r in state["tree_rows"] if r.person.generation == number]

        def set_generation(label: str | None = None) -> None:
            tone = skin_tones.choice_value(label if label is not None else whole_var.get(), skin_tones.NONE)
            if tone is None:
                return
            set_people([(row, tone) for row in generation_rows()])

        def random_generation() -> None:
            tone = _random.SystemRandom().choice(skin_tones.scale())
            whole_var.set(skin_tones.tone_label(tone))
            set_generation()

        def show_generation(*_args) -> None:
            holder = state["generation"]
            if holder is not None:
                holder.destroy()
            holder = ttk.Frame(by_generation)
            holder.grid(row=2, column=0, columnspan=5, sticky="w", pady=(6, 0))
            state["generation"] = holder
            for pid in list(state["labels"]):
                if isinstance(pid, int):
                    state["labels"][pid] = [w for w in state["labels"][pid] if w.winfo_exists()
                                            and w.master is not holder]
            for n, row in enumerate(generation_rows()):
                label = ttk.Label(holder, text=row.person.label(), wraplength=300, justify="left")
                label.grid(row=n, column=0, sticky="w", padx=(0, 10), pady=1)
                if row.problem:
                    ttk.Label(holder, text=row.problem, foreground="#808080", wraplength=320, justify="left").grid(
                        row=n, column=1, columnspan=2, sticky="w", pady=1)
                    continue
                state["labels"].setdefault(row.person.pid, []).append(label)
                box = ttk.Combobox(holder, textvariable=state["vars"][row.person.pid],
                                   values=skin_tones.choices(row.member), state="readonly", width=22)
                box.grid(row=n, column=1, sticky="w", padx=(0, 6), pady=1)
                box.bind("<<ComboboxSelected>>", lambda _e, row=row: chose_one(row))
                ttk.Button(holder, text=T("gui.random_button", "Random"), command=lambda row=row: random_one(row)).grid(
                    row=n, column=2, sticky="w", pady=1)
            restyle()

        def load_generations() -> None:
            for child in by_generation.winfo_children():
                child.destroy()
            state["generation"] = None
            there = sorted({r.person.generation for r in state["tree_rows"]
                            if 1 <= r.person.generation <= tree_names.MAX_GENERATION})
            ttk.Label(by_generation, text=T("gui.generation_label", "Generation:")).grid(row=0, column=0, sticky="w")
            pick_box = ttk.Combobox(by_generation, textvariable=generation_var,
                                    values=[str(n) for n in range(1, tree_names.MAX_GENERATION + 1)],
                                    state="readonly", width=5)
            pick_box.grid(row=0, column=1, sticky="w", padx=(6, 12))
            ttk.Label(by_generation, text=(T("gui.generations_there", "(generations 1 to {last} are in this family; "
                                             "1 is the founders)", last=there[-1])
                                           if there else T("gui.nobody_is_known", "(nobody is known)"))).grid(
                row=0, column=2, columnspan=3, sticky="w")
            ttk.Label(by_generation, text=T("gui.set_whole_generation", "Set for the whole generation:")).grid(
                row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
            ttk.Combobox(by_generation, textvariable=whole_var, values=skin_tones.presets(), state="readonly",
                         width=22).grid(row=1, column=2, sticky="w", padx=(0, 6), pady=(6, 0))
            ttk.Button(by_generation, text=T("gui.set_button", "Set"), command=set_generation).grid(
                row=1, column=3, sticky="w", pady=(6, 0))
            ttk.Button(by_generation, text=T("gui.random_button", "Random"), command=random_generation).grid(
                row=1, column=4, sticky="w", padx=(6, 0), pady=(6, 0))
            pick_box.bind("<<ComboboxSelected>>", show_generation)
            generation_var.set(str(there[0]) if there else "")
            show_generation()

        def load_family(*_args) -> None:
            for child in people.winfo_children():
                child.destroy()
            state.update(rows=[], family=None, tree=None, tree_rows=[], vars={}, labels={}, hand=set(),
                         pinned=set(), unfit={})
            info, where = chosen_slot(), folder()
            if info is not None and where is not None and info.problem is None:
                family = skin_tones.read_family(where, info.slot)
                state["family"] = family
                try:
                    _family, state["tree"], state["tree_rows"] = skin_tones.tree_tones(where, info.slot, family)
                except (genealogy.GenealogyError, OSError, ValueError, IndexError, struct.error):
                    state["tree"], state["tree_rows"] = None, []
                by_slot = {r.member.slot: r for r in state["tree_rows"] if r.household and r.member is not None}
                if family.problem is None:
                    for row, member in enumerate(family.members):
                        sex = T("gui.female", "female") if member.gender == 1 else T("gui.male", "male")
                        parents = f"; {member.parents_text}" if member.parents_text else ""
                        label = ttk.Label(people, text=T("gui.skin_member", "{name} ({sex}, {age}{parents})",
                                                         name=member.name, sex=sex, age=member.age_years,
                                                         parents=parents))
                        label.grid(row=row, column=0, sticky="w", pady=1)
                        state["labels"][("slot", member.slot)] = label
                        box = None
                        tree_row = by_slot.get(member.slot)
                        if member.editable or (tree_row is not None and tree_row.creatable):
                            if tree_row is not None:
                                var = var_for(tree_row.person.pid, skin_tones.tone_label(member.tone))
                            else:
                                var = tk.StringVar(value=member.shown_tone)
                                state["vars"][("slot", member.slot)] = var
                            box = ttk.Combobox(people, textvariable=var, values=skin_tones.choices(member),
                                               state="readonly", width=22)
                            box.bind("<<ComboboxSelected>>", refresh_check)
                            box.grid(row=row, column=1, sticky="w", padx=(8, 0), pady=1)
                        else:
                            ttk.Label(people, text=T(skin_tones.NO_TONE_YET)).grid(
                                row=row, column=1, sticky="w", padx=(8, 0), pady=1)
                        state["rows"].append((member, box))
                for tree_row in state["tree_rows"]:
                    if tree_row.member is not None and not tree_row.problem:
                        var_for(tree_row.person.pid, skin_tones.tone_label(tree_row.member.tone))
            elif info is not None and info.problem:
                state["family"] = skin_tones.Family(where, info.slot, info.problem)
            load_generations()
            refresh_check()

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
            load_family()

        def start() -> None:
            info, where, family = chosen_slot(), folder(), state["family"]
            changes, entries, created = wanted(), wanted_entries(), wanted_created()
            if info is None or where is None or family is None or family.problem \
                    or not (changes or entries or created):
                return
            by_slot = {member.slot: member for member, _box in state["rows"]}
            lines = [f"{by_slot[slot].name}: {skin_tones.tone_label(by_slot[slot].tone)} -> "
                     f"{skin_tones.tone_label(tone)}" for slot, tone in changes.items()]
            lines += [T("gui.skin_not_in_house", "{name} (not in the house): {old} -> {new}", name=member.name,
                        old=skin_tones.tone_label(member.tone), new=skin_tones.tone_label(tone))
                      for member, tone in entries.values()]
            lines += [(T("gui.skin_created_away", "{name} (not in the house, no tone kept yet): {new}",
                         name=member.name, new=skin_tones.tone_label(tone)) if new.slot < 0 else
                       T("gui.skin_created", "{name} (no tone kept yet): {new}", name=member.name,
                         new=skin_tones.tone_label(tone)))
                      for new, member, tone in created]
            left = [f"{row.person.name.rstrip(' ')}: {state['unfit'][row.person.pid]}"
                    for row in state["tree_rows"] if row.person.pid in state["unfit"]]
            more = ("\n\n" + T("gui.left_as_they_are", "Left as they are:") + "\n" + "\n".join(left)) if left else ""
            if not messagebox.askyesno(
                T("gui.skin_tones", "Skin Tones"),
                T("gui.skin_confirm", "Change these skin tones in Save {slot} ({folder})?", slot=info.slot,
                  folder=where.name) + "\n\n" + "\n".join(lines) + more
                + "\n\n" + T("gui.backed_up_first", "The save folder is backed up first."),
                parent=dialog,
            ):
                return
            how = "Skin Tones window, By generation" if (entries or created or state["pinned"] or state["hand"]) \
                else "Skin Tones window"
            try:
                result = self._run_with_wait(
                    T("gui.skin_wait", "Setting the skin tones…\n\nThe save folder is backed up first."),
                    lambda: skin_tones.set_tones(where, info.slot, changes, entries=entries, how=how,
                                                 created=created),
                )
            except (skin_tones.SkinToneError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(T("gui.skin_nothing", "Skin Tones: nothing was changed."))
                messagebox.showerror(T("gui.skin_tones", "Skin Tones"), patcher.shown_path(exc), parent=dialog)
                load_family()
                return
            self.status_var.set(T("gui.skin_changed_status", "Skin Tones: {count} skin tone(s) changed in Save "
                                  "{slot}.", count=len(result.changes), slot=result.slot))
            self._log_history_links(E("gui.skin_tones", "Skin Tones"), where, [result.slot])
            messagebox.showinfo(
                T("gui.skin_tones", "Skin Tones"),
                T("gui.skin_changed", "{count} skin tone(s) changed (Save {slot}, {folder}) and read back; {logs} "
                  "log(s) noted the change.", count=len(result.changes), slot=result.slot, folder=where.name,
                  logs=len(result.notes))
                + "\n\n" + T("gui.backup_line", "Backup: {folder}", folder=result.backup.backup_folder),
                parent=dialog,
            )
            load_family()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            load_family()

        def pick(slot: int, label: str) -> None:     # a choice in a family member's box (the tests)
            for member, box in state["rows"]:
                if member.slot == slot and box is not None:
                    box.set(label)
            refresh_check()

        def generation_pick(name: str, label: str) -> None:   # a choice in a By generation box (the tests)
            row = next(r for r in generation_rows() if r.person.name == name)
            state["vars"][row.person.pid].set(label)
            chose_one(row)

        apply_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", load_family)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf1_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf1_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf1_slot_list = slot_list  # type: ignore[attr-defined]
        dialog._vf1_state = state  # type: ignore[attr-defined]
        dialog._vf1_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf1_apply_button = apply_button  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        dialog._vf1_choose = choose  # type: ignore[attr-defined]
        dialog._vf1_pick = pick  # type: ignore[attr-defined]
        dialog._vf1_generation_var = generation_var  # type: ignore[attr-defined]
        dialog._vf1_whole_var = whole_var  # type: ignore[attr-defined]
        dialog._vf1_show_generation = show_generation  # type: ignore[attr-defined]
        dialog._vf1_set_generation = set_generation  # type: ignore[attr-defined]
        dialog._vf1_random_generation = random_generation  # type: ignore[attr-defined]
        dialog._vf1_generation_rows = generation_rows  # type: ignore[attr-defined]
        dialog._vf1_generation_pick = generation_pick  # type: ignore[attr-defined]
        dialog._vf1_random_one = random_one  # type: ignore[attr-defined]
        dialog._vf1_tone_of = tone_of  # type: ignore[attr-defined]
        self._hold(dialog)
        return dialog

    # ------------------------------------------------------------------ Add Earlier Deaths to Revive

    def revive_backfill(self) -> tk.Toplevel | None:
        """Add Earlier Deaths to Revive: pick save folders (as Back Up Saves, and as the Virtual Families 2 patcher's
        tool), then record every family member who died before Revive a Family Member was on (vf1_revive_backfill),
        in each folder and the backups in it. The live saves wait while the game runs; backups never do."""
        title = T(REVIVE_EARLIER_TITLE)
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(title, T("gui.no_documents", "Windows did not report where your Documents folder is, "
                                          "so the save folders cannot be found."))
            return None
        if not folders:
            messagebox.showinfo(
                title,
                T("gui.no_save_folders_for_game", "No modded save folders were found for {game} in {folder}.\n\nA "
                  "modded game makes its save folder the first time it is played.", game=T(TOOLS_GAME_TITLE),
                  folder=documents / "LDW"))
            return None
        dialog, frame = self._scrolling_dialog(title)
        ttk.Label(frame, text=T("gui.revive_choose", "Choose the save folders to record:"),
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=T("gui.revive_intro",
                   "Records each family member of the current generation who died before Revive a Family Member was "
                   "on, so Revive can bring them back: who they were, their looks, likes, career and the age they "
                   "would return at (20 if they died at 20 or older, else the age they died at). Your saves, backups, "
                   "logs and names are only read. Your backups are recorded even while the game runs; a running "
                   "game's own saves wait until you quit it."),
            wraplength=640, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        choices: list[tuple[Path, tk.BooleanVar]] = []
        for folder in folders:
            label = folder.name
            if save_backup.running_game_count(folder):
                label += T("gui.revive_running", "   (running: only its backups are recorded now)")
            var = tk.BooleanVar(value=save_backup.is_patcher_save_folder(folder.name))
            ttk.Checkbutton(frame, text=label, variable=var).pack(anchor="w", padx=(14, 0))
            choices.append((folder, var))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def start() -> None:
            chosen = [folder for folder, var in choices if var.get()]
            if not chosen:
                messagebox.showinfo(title, T("gui.tick_one_folder", "Tick at least one save folder."), parent=dialog)
                return
            dialog.destroy()
            self._run_revive_backfill(chosen)

        ttk.Button(buttons, text=T("gui.record_selected", "Record Selected"), command=start).pack(side="left")
        ttk.Button(buttons, text=T("gui.cancel", "Cancel"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf1_choices = choices  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        self._hold(dialog)
        return dialog

    def _run_revive_backfill(self, folders: list[Path]) -> list:
        """Record the chosen folders, then show what was recorded, laid out as the Virtual Families 2 patcher's."""
        import vf1_revive_backfill as backfill

        def work():
            outcomes = []
            for folder in folders:
                running = save_backup.running_game_count(folder) > 0
                try:
                    outcomes.append((folder, backfill.backfill(folder, running), None))
                except (backfill.BackfillError, OSError, ValueError) as exc:
                    outcomes.append((folder, None, patcher.shown_path(exc)))
            return outcomes

        outcomes = self._run_with_wait(T("gui.revive_wait", "Recording the family members who died…"), work)
        title = T(REVIVE_EARLIER_TITLE)
        self.status_var.set(T("gui.revive_status", "{tool}: {count} save folder(s) read.", tool=title,
                              count=len(outcomes)))
        dialog, frame = self._scrolling_dialog(title)
        for folder, results, error in outcomes:
            ttk.Label(frame, text=folder.name, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))
            lines = ([T("gui.revive_not_recorded", "NOT recorded: {error}", error=error)] if error
                     else [])      # as VF2: earlier saves may be recorded already
            for r in results or []:
                where = f"{r.folder.name}: " if Path(r.folder) != Path(folder) else ""     # a backup's own name
                if r.waiting:
                    lines.append(where + T("gui.revive_waiting", "the saves wait until you quit the game (the running "
                                           "game uses them)"))
                for path, why in r.left:
                    lines.append(f"{where}{path.name[:-len('.dat')]}: {why}")
                for p in r.planned if r.written else []:
                    lines.append(where + T("gui.revive_recorded", "{file}: recorded",
                                           file=p.path.name[:-len('.dat')]))
                    lines += ["    " + backfill.summary(s) for s in p.added]
            if not lines:
                lines.append(T("gui.revive_none_missing", "No family member of the current generation is missing from "
                               "Revive: every one who died is already recorded."))
            ttk.Label(frame, text="\n".join(lines), wraplength=640, justify="left",
                      **({"foreground": "#a01010"} if error else {})).pack(anchor="w", padx=(14, 0))
        ttk.Button(frame, text=T("gui.close", "Close"), command=dialog.destroy).pack(pady=(16, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf1_outcomes = outcomes  # type: ignore[attr-defined]
        self._hold(dialog)
        return outcomes

    # ------------------------------------------------------------------ Move Files to Save Folders

    def _installed_copies(self) -> list[Path]:
        """The patched games the patcher knows: the output and game folders, and those beside them."""
        import vf1_short_names
        return vf1_short_names.installed_copies(clean_path_text(v.get()) for v in (
            self.output_dir_var, self.game_dir_var, self.output_parent_dir_var))

    def move_files(self) -> tk.Toplevel | None:
        """Move Files to Save Folders: pick save folders, then move the patcher's files in each to their short names
        (vf1_short_names.move)."""
        title = T(MOVE_FILES_TITLE)
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(title, T("gui.no_documents", "Windows did not report where your Documents folder is, "
                                          "so the save folders cannot be found."))
            return None
        if not folders:
            messagebox.showinfo(
                title,
                T("gui.no_save_folders_for_game", "No modded save folders were found for {game} in {folder}.\n\nA "
                  "modded game makes its save folder the first time it is played.", game=T(TOOLS_GAME_TITLE),
                  folder=documents / "LDW"))
            return None
        dialog, frame = self._scrolling_dialog(title)
        ttk.Label(frame, text=T("gui.move_files_choose", "Choose the save folders:"),
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=T("gui.move_files_intro",
                   "Moves the patcher's own files in each save folder to short names (Patcher\\Save <N>), so their "
                   "paths are never too long for Windows. The game's own files and your backups are not touched. Quit "
                   "the game first. The save folder is backed up first, and every file is checked before the old one "
                   "goes. Patching a game does this by itself."),
            wraplength=640, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        choices: list[tuple[Path, tk.BooleanVar]] = []
        for folder in folders:
            var = tk.BooleanVar(value=save_backup.is_patcher_save_folder(folder.name))
            ttk.Checkbutton(frame, text=folder.name, variable=var).pack(anchor="w", padx=(14, 0))
            choices.append((folder, var))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def start() -> None:
            chosen = [folder for folder, var in choices if var.get()]
            if not chosen:
                messagebox.showinfo(title, T("gui.tick_one_folder", "Tick at least one save folder."), parent=dialog)
                return
            dialog.destroy()
            self._run_move_files(chosen)

        ttk.Button(buttons, text=T("gui.move_files_button", "Move Files"), command=start).pack(side="left")
        ttk.Button(buttons, text=T("gui.cancel", "Cancel"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf1_choices = choices  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        self._hold(dialog)
        return dialog

    def _move_files_in(self, folder: Path, copies: list[Path], patching: bool = False) -> tuple[str, bool]:
        """(What happened in one save folder, as the windows say it; whether it went well); the Run Log lists it."""
        import vf1_short_names
        self._remember_dll_folders()
        run = vf1_short_names.when_patching if patching else vf1_short_names.move
        try:
            result = self._run_with_wait(T("gui.move_files_wait", "Moving the patcher's files to their short names…"),
                                         lambda: run(folder, copies))
        except (vf1_short_names.MoveError, OSError, ValueError) as exc:
            text = T("gui.move_files_not", "Not moved: {error}", error=patcher.shown_path(exc))
            self._append_log(f"Move Files to Save Folders: {folder}: {text}\n")
            return text, False
        for line in result.log_lines():
            self._append_log(line + "\n")
        if result.moved:
            text = T("gui.move_files_done", "{count} file(s) moved to short names. The backup from before: {backup}.",
                     count=len(result.moved), backup=result.backup.name)
        else:
            text = T("gui.move_files_none", "Every file has its short name already.")
        if result.links:
            text += " " + T("gui.move_files_links", "{count} file(s) stay where they are: their short place is behind "
                            "a link (the Run Log lists them).", count=len(result.links))
        return text, True

    def _run_move_files(self, folders: list[Path]) -> list[tuple[Path, str, bool]]:
        """Move the chosen save folders' files, then say what happened in each."""
        copies = self._installed_copies()
        outcomes = [(folder, *self._move_files_in(folder, copies)) for folder in folders]
        title = T(MOVE_FILES_TITLE)
        self.status_var.set(T("gui.move_files_status", "{tool}: {count} save folder(s) done.", tool=title,
                              count=sum(good for _folder, _text, good in outcomes)))
        dialog, frame = self._scrolling_dialog(title)
        for folder, text, good in outcomes:
            ttk.Label(frame, text=folder.name, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))
            ttk.Label(frame, text=text, wraplength=640, justify="left",
                      **({} if good else {"foreground": "#a01010"})).pack(anchor="w", padx=(14, 0))
        ttk.Button(frame, text=T("gui.close", "Close"), command=dialog.destroy).pack(pady=(16, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf1_outcomes = outcomes  # type: ignore[attr-defined]
        self._hold(dialog)
        return outcomes

    def _move_files_after_patch(self, summary: dict[str, object]) -> None:
        """The game just patched: its save folder's files get their short names, and the finished window says so."""
        folder = str(summary.get("modded_save_dir", ""))
        if folder and Path(folder).parent.parent.is_dir():
            text, _good = self._move_files_in(Path(folder), self._installed_copies(), patching=True)
            summary["save_files_note"] = text

    # ------------------------------------------------------------------ Game Speed

    def game_speed(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then Paused or Normal, written into the closed game's save (laid out as
        Rename Family)."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(T("gui.game_speed", "Game Speed"),
                                 T("gui.no_documents", "Windows did not report where your Documents folder is, so the "
                                   "save folders cannot be found."))
            return None
        folders = [folder for folder in folders if any(s.state is not None for s in game_speed.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                T("gui.game_speed", "Game Speed"),
                T("gui.no_family_saves_found", "No modded family saves were found in {folder}.\n\nStart a family in "
                  "the modded game first; it makes its save folder then.", folder=documents / "LDW"))
            return None
        return self._show_speed_dialog(folders)

    def _show_speed_dialog(self, folders: list[Path]) -> tk.Toplevel:
        title = T("gui.game_speed", "Game Speed")
        dialog, frame = self._scrolling_dialog(title)
        ttk.Label(
            frame,
            text=T("gui.game_speed_intro",
                   "Sets a family's game speed inside its save. The game must be closed: it saves by itself every 10 "
                   "minutes and when you quit it, which would put the old speed back. The save folder is backed up "
                   "first, into <save folder>\\Backups\\<date and time> Before Speed. Paused works as "
                   "if you paused just before the game last saved; Normal as if you unpaused it now, so the paused "
                   "time is never aged in. Time Controls' Slow, Fast, 5x and 10x are not offered: the game never "
                   "keeps them in a save and always loads a family at Normal (or Paused)."),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        target_var = tk.StringVar(value="")
        problem_var = tk.StringVar()
        state: dict = {"slots": []}

        ttk.Label(frame, text=T("gui.save_folder_label", "Save folder:")).grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text=T("gui.family_label", "Family:")).grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text=T("gui.new_speed_label", "New speed:")).grid(row=3, column=0, sticky="w", pady=(8, 0))
        targets = ttk.Frame(frame)
        targets.grid(row=3, column=1, columnspan=2, sticky="w", pady=(8, 0))
        for name in game_speed.TARGETS:         # the value is the English name, the key set_speed takes
            ttk.Radiobutton(targets, text=T(name), value=name, variable=target_var).pack(side="left", padx=(0, 14))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=3, sticky="w", pady=(12, 0))
        set_button = ttk.Button(buttons, text=T("gui.set_speed_button", "Set Speed"))
        set_button.pack(side="left")
        ttk.Button(buttons, text=T("gui.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
        # The game speed in backups (ported from the Virtual Villagers patcher's Repair Saves & Logs; the owner,
        # v1.35.92: "ALLOW THE ABILITY IN REPAIR SAVES TO SET THE GAME SPEED IN BACKUPS TOO", and 2026-10-08: a
        # restored backup must never catch up on the time since it was made). Only backups' copies change.
        ttk.Separator(frame).grid(row=6, column=0, columnspan=3, sticky="we", pady=(14, 8))
        backup_speed_button = ttk.Button(frame, text=T("gui.backup_speed_button", "Set the speed in a backup…"),
                                         command=lambda: self._backup_speed_dialog(dialog, folder(), on_close=load_backups))
        backup_speed_button.grid(row=7, column=0, columnspan=3, sticky="w")
        pause_backups_var = tk.BooleanVar(value=False)
        pause_backups_box = ttk.Checkbutton(frame, variable=pause_backups_var)
        pause_backups_box.grid(row=8, column=0, columnspan=3, sticky="w", pady=(4, 0))
        picked_saves: list[Path] = []
        pick_row = ttk.Frame(frame)
        pick_row.grid(row=9, column=0, columnspan=3, sticky="w", pady=(4, 0))
        pick_label = ttk.Label(pick_row, text=T("gui.pause_none_chosen", "Set other saves to Paused: none chosen"))
        pause_button = ttk.Button(frame, text=T("gui.pause_button", "Set the saves to Paused"))
        pause_button.grid(row=10, column=0, columnspan=3, sticky="w", pady=(6, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf1_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=11, column=0, columnspan=3, sticky="w", pady=(8, 0))
        unpaused: list[Path] = []

        def show_picked() -> None:
            pick_label.configure(text=T("gui.pause_chosen", "Set other saves to Paused: {count} chosen",
                                        count=len(picked_saves))
                                 if picked_saves else T("gui.pause_none_chosen", "Set other saves to Paused: none "
                                                        "chosen"))
            wanted = (pause_backups_var.get() and unpaused) or picked_saves
            pause_button.configure(state="normal" if wanted else "disabled")

        def pick_saves() -> None:
            where = folder()
            start_in = where / save_backup.BACKUPS_FOLDER if where is not None else None
            where_to = {"initialdir": str(start_in)} if start_in is not None and start_in.is_dir() else {}
            chosen = filedialog.askopenfilenames(
                parent=dialog, title=T("gui.pause_pick_title", "Saves to set to Paused game speed"),
                filetypes=[(T("gui.vf_saves_filetype", "Virtual Families saves"), "*.ldw")], **where_to)
            picked_saves[:] = [Path(p) for p in chosen]
            show_picked()

        ttk.Button(pick_row, text=T("gui.choose_saves", "Choose saves…"), command=pick_saves).pack(side="left")
        pick_label.pack(side="left", padx=(8, 0))

        def load_backups() -> None:
            where = folder()
            unpaused[:] = []
            if where is not None:
                with contextlib.suppress(OSError):
                    unpaused[:] = self._run_with_wait(T("gui.unpaused_wait", "Looking for backed-up saves that are "
                                                        "not paused…\n\nNothing is changed."),
                                                      lambda: game_speed.unpaused_backup_saves(where))
            pause_backups_var.set(bool(unpaused))
            if unpaused:
                pause_backups_box.configure(
                    text=T("gui.pause_backups", "Set the game speed to Paused in {count} backed-up save(s) of this "
                           "folder that are not paused (so a restored backup never catches up)",
                           count=len(unpaused)))
                pause_backups_box.grid()
            else:
                pause_backups_box.grid_remove()
            has_backups = where is not None and bool(save_backup.list_backups(where))
            backup_speed_button.configure(state="normal" if has_backups else "disabled")
            show_picked()

        def pause_now() -> None:
            to_pause = list(unpaused if pause_backups_var.get() else []) + list(picked_saves)
            if not to_pause:
                return
            if not messagebox.askyesno(
                    title,
                    T("gui.pause_confirm", "Set the game speed to Paused in {count} save(s)?\n\nOnly the backups' "
                      "copies change; your own saves do not.", count=len(to_pause)), parent=dialog):
                return
            paused = self._run_with_wait(T("gui.pause_wait", "Setting the saves to Paused…"),
                                         lambda: game_speed.pause_saves(to_pause))
            text = T("gui.paused_count", "Game speed set to Paused in {count} save(s)", count=len(paused.paused))
            if paused.already:
                text += T("gui.paused_already", "; {count} already paused", count=len(paused.already))
            if paused.skipped:
                text += T("gui.paused_skipped", "; left as they were: {saves}",
                          saves="; ".join(f"{p.name} ({why})" for p, why in paused.skipped))
            text += T("gui.paused_how", ". Each save was paused exactly as the game's own pause key pauses it (its "
                      "game clock stopped and its timers kept), as if you had paused and quit.")
            self.status_var.set(T("gui.paused_status", "Game Speed: {count} backed-up save(s) set to Paused.",
                                  count=len(paused.paused)))
            messagebox.showinfo(title, text, parent=dialog)
            picked_saves[:] = []
            load_backups()

        pause_backups_var.trace_add("write", lambda *_a: show_picked())
        pause_button.configure(command=pause_now)

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def check(*_args) -> None:
            info = chosen_slot()
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), info))
            target = target_var.get()
            if folder() is None:
                problem = T("gui.no_save_folder_found", "No save folder was found for this game.")
            elif info is None or info.state is None:
                problem = (info.problem if info is not None and info.problem
                           else T("gui.choose_family", "Choose a family."))
            elif info.problem:
                problem = info.problem
            elif not target:
                problem = T("gui.choose_paused_or_normal", "Choose Paused or Normal.")
            elif info.state.label == target:
                problem = T("gui.speed_already", "This family is {speed} already.",
                            speed=game_speed.shown_speed(target))
            else:
                problem = ""
            problem_var.set(problem)
            set_button.configure(state="disabled" if problem else "normal")

        def picked(*_args) -> None:
            info = chosen_slot()
            if info is not None and info.state is not None and info.problem is None:
                target_var.set(game_speed.NORMAL_NAME if info.state.kind == "paused" else game_speed.PAUSED)
            check()

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = game_speed.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"])
                              if info.state is not None and not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
            picked()
            load_backups()

        def start() -> None:
            info = chosen_slot()
            where = folder()
            target = target_var.get()
            check()
            if info is None or where is None or problem_var.get():
                return
            family = info.name or T("gui.no_name", "(no name)")
            if not messagebox.askyesno(
                    title,
                    T("gui.speed_confirm", "Set \"{family}\" (Save {slot}) in {folder} from {old} to {new}?",
                      family=family, slot=info.slot, folder=where.name, old=info.state.words(T),
                      new=game_speed.shown_speed(target))
                    + "\n\n" + (T(UNPAUSE_WARNING) if target == game_speed.NORMAL_NAME else "")
                    + T("gui.backed_up_first", "The save folder is backed up first."), parent=dialog):
                return
            try:
                result = self._run_with_wait(
                    T("gui.speed_wait", "Setting the game speed…\n\nThe save folder is backed up first."),
                    lambda: game_speed.set_speed(where, info.slot, target))
            except (game_speed.SpeedError, save_backup.BackupError, OSError) as exc:
                self.status_var.set(T("gui.speed_nothing", "Game Speed: nothing was changed."))
                messagebox.showerror(title, patcher.shown_path(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(T("gui.speed_status", "Game Speed: Save {slot} is now {speed}.", slot=info.slot,
                                  speed=game_speed.shown_speed(result.after)))
            self._log_history_links(E("gui.game_speed", "Game Speed"), where, [info.slot])
            messagebox.showinfo(
                title,
                T("gui.speed_done", "\"{family}\" is now {new} (Save {slot}, {folder}); it was {old}.\n\nThe save was "
                  "changed and read back.", family=family, new=game_speed.shown_speed(result.after), slot=info.slot,
                  folder=where.name, old=game_speed.shown_speed(result.before))
                + "\n\n" + T("gui.backup_line", "Backup: {folder}", folder=result.backup.backup_folder),
                parent=dialog)
            load_slots()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            picked()

        set_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", picked)
        target_var.trace_add("write", check)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog._vf1_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf1_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf1_slot_list = slot_list  # type: ignore[attr-defined]
        dialog._vf1_target_var = target_var  # type: ignore[attr-defined]
        dialog._vf1_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf1_set_button = set_button  # type: ignore[attr-defined]
        dialog._vf1_start = start  # type: ignore[attr-defined]
        dialog._vf1_choose = choose  # type: ignore[attr-defined]
        dialog._vf1_backup_speed_button = backup_speed_button  # type: ignore[attr-defined]
        dialog._vf1_pause_backups_var = pause_backups_var  # type: ignore[attr-defined]
        dialog._vf1_pause_backups_box = pause_backups_box  # type: ignore[attr-defined]
        dialog._vf1_picked_saves = picked_saves  # type: ignore[attr-defined]
        dialog._vf1_pick_saves = pick_saves  # type: ignore[attr-defined]
        dialog._vf1_pick_label = pick_label  # type: ignore[attr-defined]
        dialog._vf1_pause_button = pause_button  # type: ignore[attr-defined]
        dialog._vf1_pause_now = pause_now  # type: ignore[attr-defined]
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    def _backup_speed_dialog(self, parent, folder: Path | None, on_close=None) -> tk.Toplevel | None:
        """One backup of this save folder, a save in it and a game speed; Set the speed changes that backup's copy
        only (vf1_game_speed.set_backup_speed), never the saves the game plays (ported from the Virtual Villagers
        patcher's _backup_speed_dialog)."""
        backups = save_backup.list_backups(folder) if folder is not None else []
        if not backups:
            return None
        window, inner = self._scrolling_dialog(T("gui.backup_speed_title", "Game Speed: game speed in a backup"))
        window.transient(parent)
        ttk.Label(inner, wraplength=560, justify="left", text=T(BACKUP_SPEED_INTRO)).pack(anchor="w")
        title = T("gui.game_speed", "Game Speed")

        def label(info) -> str:
            slots = ", ".join(T("gui.save_n", "Save {slot}", slot=n) for n in info.slots)
            return f"{info.label}" + (f" ({slots})" if slots else "")

        # Each box's choice is found by its place in the box (current()), never by its words.
        labels = [f"{i}. {label(info)}" for i, info in enumerate(backups, 1)]   # unique, newest first
        backup_var = tk.StringVar(value=labels[0])
        ttk.Label(inner, text=T("gui.backup_label", "Backup:")).pack(anchor="w", pady=(8, 0))
        backup_box = ttk.Combobox(inner, textvariable=backup_var, values=labels, state="readonly", width=70)
        backup_box.pack(anchor="w")
        save_var = tk.StringVar()
        ttk.Label(inner, text=T("gui.save_label", "Save:")).pack(anchor="w", pady=(8, 0))
        save_box = ttk.Combobox(inner, textvariable=save_var, state="readonly", width=70)
        save_box.pack(anchor="w")
        speed_keys = list(game_speed.SPEED_CHOICES.values())          # the English names set_backup_speed takes
        speed_var = tk.StringVar(value=T(game_speed.SPEED_CHOICES["paused"]))
        ttk.Label(inner, text=T("gui.game_speed_label", "Game speed:")).pack(anchor="w", pady=(8, 0))
        speed_box = ttk.Combobox(inner, textvariable=speed_var, values=[T(name) for name in speed_keys],
                                 state="readonly", width=20)
        speed_box.pack(anchor="w")
        saves: list = []

        def chosen_backup():
            return backups[max(backup_box.current(), 0)]

        def load_saves(*_args) -> None:
            info = chosen_backup()
            saves[:] = game_speed.read_backup_slots(info.path)
            names = [slot.label for slot in saves]
            save_box.configure(values=names)
            save_var.set(names[0] if names else "")

        def apply() -> None:
            info = chosen_backup()
            index = save_box.current()
            if not 0 <= index < len(saves):
                messagebox.showinfo(title, T("gui.backup_no_slot_saves", "Backup {backup}:\nIt holds no slot saves.",
                                             backup=info.label), parent=window)
                return
            number = saves[index].slot
            target = speed_keys[max(speed_box.current(), 0)]
            if not messagebox.askyesno(
                    title,
                    T("gui.backup_speed_confirm", "Set the game speed of Save {slot} in backup {backup} to {speed}?",
                      slot=number, backup=info.label, speed=game_speed.shown_speed(target)) + "\n\n"
                    + (T(UNPAUSE_WARNING) if target == game_speed.NORMAL_NAME else "")
                    + T("gui.backup_copy_only", "Only the backup's copy changes; your own saves do not."),
                    parent=window):
                return
            try:
                done = self._run_with_wait(T("gui.backup_speed_wait", "Setting the game speed in the backup…"),
                                           lambda: game_speed.set_backup_speed(folder, info.path, target, number))
            except (game_speed.SpeedError, save_backup.BackupError, OSError) as exc:
                messagebox.showerror(title, T("gui.speed_not_changed", "The game speed was not changed. {error}",
                                              error=exc), parent=window)
                return
            lines = [T("gui.backup_heading", "Backup {backup}:", backup=info.label)]
            lines += [T("gui.speed_changed_line", "{name}: {new} (was {old})", name=name,
                        new=game_speed.shown_speed(new), old=game_speed.shown_speed(old))
                      for name, old, new in done.changed]
            lines += [T("gui.speed_already_line", "{name}: already {speed}", name=name,
                        speed=game_speed.shown_speed(target)) for name in done.already]
            lines += [T("gui.speed_left_line", "{name}: left as it is ({why})", name=name, why=why)
                      for name, why in done.skipped]
            if len(lines) == 1:
                lines.append(T("gui.no_slot_saves", "It holds no slot saves."))
            lines.append(T("gui.own_saves_unchanged", "Your own saves were not changed."))
            self.status_var.set(T("gui.backup_speed_status", "Game Speed: backup {backup} changed.",
                                  backup=info.label) if done.changed
                                else T("gui.speed_nothing", "Game Speed: nothing was changed."))
            messagebox.showinfo(title, "\n".join(lines), parent=window)
            load_saves()

        backup_box.bind("<<ComboboxSelected>>", load_saves)
        load_saves()
        buttons = ttk.Frame(inner)
        buttons.pack(anchor="w", pady=(12, 0))
        ttk.Button(buttons, text=T("gui.set_the_speed", "Set the speed"), command=apply).pack(side="left")

        def close() -> None:
            window.destroy()
            with contextlib.suppress(tk.TclError):
                parent.grab_set()               # the Game Speed window holds the patcher again
            if on_close is not None:
                on_close()                      # a backup set to Normal here is listed to pause again

        ttk.Button(buttons, text=T("gui.close", "Close"), command=close).pack(side="left", padx=(8, 0))
        window.protocol("WM_DELETE_WINDOW", close)
        window._vf1_close = close  # type: ignore[attr-defined]
        window._vf1_backup_var = backup_var  # type: ignore[attr-defined]
        window._vf1_backup_labels = labels  # type: ignore[attr-defined]
        window._vf1_load_saves = load_saves  # type: ignore[attr-defined]
        window._vf1_save_var = save_var  # type: ignore[attr-defined]
        window._vf1_save_box = save_box  # type: ignore[attr-defined]
        window._vf1_speed_var = speed_var  # type: ignore[attr-defined]
        window._vf1_apply = apply  # type: ignore[attr-defined]
        self._hold(window)
        return window

    def _on_close(self) -> None:
        self._save_current_paths()
        self.log_slider_changes()           # a Difficulty Slider line still waiting
        self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    root = tk.Tk()
    vf1_window_text.load_chosen()       # the chosen translation of the windows' words, before any window is built
    vf1_scrollbars.use_window_text()    # scroll_both's own words (its question boxes' OK and Cancel) through it too
    app = VF1PatcherGUI(root)
    app.manifest_var.set(argv[0] if argv else str(patcher.DEFAULT_MANIFEST))
    root.after(100, app.load_manifest_settings)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
