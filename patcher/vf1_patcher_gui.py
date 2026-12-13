#!/usr/bin/env python3
"""Tkinter GUI for the Virtual Families 1 Fun Patcher.

Ported from the Virtual Families 2 Restoration/Addition Patcher's window
(offline_vf2_patcher_gui.py): the same Patch Input, Patch Settings, Run Log
and action sections, the same buttons and wording, around vf1_patcher's
apply/restore commands.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import os
import queue
import re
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
import vf1_patcher as patcher  # noqa: E402
import vf1_rename_family as rename_family  # noqa: E402
import vf1_last_names as last_names  # noqa: E402
import vf1_copy_slot as copy_slot  # noqa: E402
import vf1_delete_slot as delete_slot  # noqa: E402
import vf1_move_slot as move_slot  # noqa: E402
import vf1_game_mechanics as game_mechanics  # noqa: E402
import vf1_game_speed as game_speed  # noqa: E402
import vf1_log_tools as log_tools  # noqa: E402
import vf1_save_backup as save_backup  # noqa: E402
import vf1_skin_tones as skin_tones  # noqa: E402
import vf1_picture_image as pi  # noqa: E402
import vf1_sliders as sliders  # noqa: E402
import vf1_custom_events as custom_events  # noqa: E402
import vf1_more_events as more_events  # noqa: E402
import vf1_picture_kit as picture_kit  # noqa: E402
import vf1_picture_preview as picture_preview  # noqa: E402
from vf1_picture_kit import filter_preview  # noqa: E402
from vf1_picture_kit import styles as picture_styles  # noqa: E402
from vf1_scrollbars import FlowRow, scrolled_listbox, window_page, wrap_to_width  # noqa: E402
from vf1_tree_editor_tools import scrollable_frame  # noqa: E402

APP_DISPLAY_NAME = "Virtual Families 1 Fun Patcher"
# The Tools tab's box: the game its tools work on (the Virtual Villagers patcher's box names its game).
TOOLS_GAME_TITLE = "Virtual Families"
# The Tools tab tool that records family members who died before Revive was on (the same name in the Virtual
# Families 2 patcher; the owner, 2026-12-02: "rename to make it clearer").
REVIVE_EARLIER_TITLE = "Add Earlier Deaths to Revive"
# Repair Saves & Logs' checklist (the Virtual Villagers patcher's): the gray of its notes, and the lines a row shows
# before "... and N more" and Show the list...
GRAY_NOTE = "#555555"
PREVIEW_LINES = 8
PATCHER_RELEASES_URL = "https://github.com/Lorsieab2/Virtual-Families-1-Patcher/"
PATCHER_ICON_PNG = "patcher_icon.png"
PATCHER_ICON_ICO = "patcher_icon.ico"
LOCAL_SETTINGS_FILE = "patcher_local_settings.json"
PROJECT_CREATOR_MESSAGE = (
    'Created by Lorsieab2. This is a passion project dedicated to improving the '
    '"Virtual Families" experience!\n'
    'No copyright infringement intended! Please support the original game creators! :)'
)
SAVE_COMPATIBILITY_NOTE = "Vanilla Virtual Families saves are compatible with the modded version!"
AI_DISCLOSURE = (
    "Created with Claude AI (Claude Code). Applies a transparent JSON patch manifest to a vanilla "
    "Virtual Families install or an existing modded output folder."
)
SETTING_CATEGORIES = [
    ("main", "Main Patches", "#00802b"),
    ("optional", "Optional Patches", "#000000"),
    (sliders.CATEGORY, "Difficulty Sliders", "#1f4e9e"),
    (patcher.EXPERIMENTAL_CATEGORY, "Experimental", "#b30000"),
]
# A Difficulty Slider row's Settings window (the Virtual Villagers Fun Patcher's per-patch Settings windows, the owner
# 2026-11-19: "the patches should be the focus, any auxiliary settings go in separate button-hidden menus next to the
# respective patches"): its button beside the row's "?", and the words in the window.
PATCH_SETTINGS_BUTTON = "Settings..."
PATCH_ROW_BUTTON_STYLE = "PatchRow.TButton"
SLIDER_SETTINGS_INTRO = (
    "The slider reads -10 to 10: 10 is 10 times, -10 a tenth, -2 half, and 1, in the middle, the normal game. Drag "
    "it or type a number in the box (0.5 and -2 both mean half). It is used only while this patch is ticked. Click "
    "Enable/Disable Patches again after changing it.")
INTEREST_SETTINGS_INTRO = (
    "The family's bank interest rate, 1% to 11% a game day; 10% is the normal game. Drag the slider or type a number "
    "in the box. It is used only while this patch is ticked. Click Enable/Disable Patches again after changing it.")
CONTENT_FILTERS_INTRO = (
    "Tick the kinds of content to keep out. A game event whose own words touch a ticked filter no longer happens "
    "(the ones it keeps out are named beside it). A custom event that touches one is left out, and a random outcome "
    "that alone touches one is dropped. Used only while the Content Filters patch is ticked. Click Enable/Disable "
    "Patches again after changing them.")
CUSTOM_EVENTS_INTRO = (
    "Write your own events in plain text files (.txt) in this folder: {folder}\n\nThe example file there (off) "
    "shows how. Every time you click Enable/Disable Patches the patcher checks each file and puts the events it "
    "accepts in the game: Upgrades button, Custom Events. Below is what it will do with each one.\n\nYou can also "
    "write events in the game: Upgrades button, Custom Events, Queue event. Those are saved beside your saves "
    "(not in this folder), so patching again keeps them; they have one page each (pages that branch are written "
    "here).")
# The Virtual Villagers patcher's Custom Island Event Library (vf1_custom_event_library): in Custom Events' Settings
# window and on the Tools tab, each with its "?".
CUSTOM_EVENT_LIBRARY_BUTTON = "Custom Event Library..."
# The owner (2026-12-04, for both Virtual Families patchers, as the Virtual Villagers Fun Patcher): every patch row with
# a Settings... button starts its description with a red bold line saying what its settings do. The window adds it
# (setting_description_text) and draws a bold part that starts with "IMPORTANT:" in red. Skin Tones' line is the
# owner's own words (2026-12-04).
SETTINGS_IMPORTANT_PREFIX = "IMPORTANT:"
SETTINGS_IMPORTANT_COLOR = "#c00000"
SETTINGS_IMPORTANT_TEXT = "IMPORTANT: Before patching, please check Settings beside this patch's name to {ending}."
SETTINGS_IMPORTANT_ENDINGS = {
    "PricesMultiplier": "set how much everything in the stores and the Upgrades menu costs",
    "SicknessMultiplier": "set how often family members fall ill",
    "FoodEatenMultiplier": "set how much food each meal takes",
    "CareerProgressMultiplier": "set how fast careers progress",
    "SalaryMultiplier": "set how much every salary pays",
    "BankInterestRate": "set the bank's interest rate",
    "FoodGainMultiplier": "set how much food each food source gives",
    "AgeSpeedMultiplier": "set how fast family members age",
    "PracticeSuccessMultiplier": "set how often skill and career practice succeeds",
    "EventFrequencyMultiplier": "choose how often Random Events come",
    "CollectibleFrequencyMultiplier": "choose how often yard collectibles come",
    "ContentFilters": "choose which kinds of content to keep out",
    "CustomEvents": "see which of your own events go in the game",
    "SkinTones": "configure how skin tones work in-game",
    "MoreEvents": "choose how often its events replace the game's own",
}


# The red warning on the rows that make an event happen when the player says so (the Virtual Villagers Fun Patcher's
# ISLAND_EVENT_ADVISORY_PICK, shown once Pick an Event had its Override; adapted: Virtual Families has no island-event
# safeguards, so it says what the Override and Custom Events skip). Drawn bold and red at the end of the row's
# description, as a bold part starting with "Warning:".
SETTINGS_WARNING_PREFIX = "Warning:"
EVENT_PICK_WARNING = (
    "Warning: Pick an Event's Override and Custom Events skip the game's own rules for when an event can happen. A "
    "picked or custom event can happen when the game would not run it: it may not make story sense, and its effects "
    "happen as the event says.")
EVENT_PICK_WARNING_ROWS = ("PickAnEvent", "CustomEvents")


def settings_warning_line(setting_id: str) -> str:
    """The bold red warning at the end of a row's description ("" for any other row)."""
    return f"**{EVENT_PICK_WARNING}**" if setting_id in EVENT_PICK_WARNING_ROWS else ""


def settings_important_line(setting_id: str) -> str:
    """The bold IMPORTANT line at the start of a Settings... row's description ("" for any other row)."""
    ending = SETTINGS_IMPORTANT_ENDINGS.get(setting_id)
    return f"**{SETTINGS_IMPORTANT_TEXT.format(ending=ending)}**" if ending else ""


# Shown under the Experimental heading. Experimental settings default off and Select All Patches leaves them off.
EXPERIMENTAL_WARNING = patcher.EXPERIMENTAL_WARNING

# The settings the Owner's Defaults button leaves OFF, by exact id. The owner (2026-11-01): "I usually enable
# everything except the 28-child patch" -- every other setting is ticked, the cheats included.
# Content Filters stays off there too: the Virtual Villagers Fun Patcher's filters are off everywhere.
# Learning Skills Never Fails stays off there too, as in the Virtual Villagers Fun Patcher (the owner, 2026-12-03).
# Sharp Full Screen Picture (AI 4K Filter) is ticked there, with the AI 4K Filter style and black bars (the owner,
# 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter"; it was off there
# since 2026-12-08); Default Patches leaves it off. Big Game Window stays on in both.
OWNERS_DEFAULT_OFF_SETTING_IDS = frozenset({"UpTo28Children", "UseUnicodeFont", "ContentFilters",
                                            sliders.NEVER_FAILS_ID})
# Of two settings that cannot be on together, the one Owner's Defaults ticks (the owner, 2026-11-01, changing #55:
# Render Unicode with In-Game Fonts on, Use Unicode Font off).
OWNERS_DEFAULT_PREFERRED_IDS = frozenset({"RenderUnicodeInGameFonts"})
SETTING_CATEGORY_LOOKUP = {key: (label, color) for key, label, color in SETTING_CATEGORIES}
# Skin Tones' settings (the owner, 2026-11-28 and 2026-12-04), used only while the patch is ticked. They are in the
# patch's own Settings... window, as the Virtual Families 2 patcher's are and as the Difficulty Sliders', Content Filters'
# and Custom Events' are (the Virtual Villagers patcher's rule: a patch's options sit behind a button on its row), with
# a "?". The Preferred skin tone lists the eleven tones in the scale's order: Default/Base Game first, then light to dark.
SKIN_TONES_ID = "SkinTones"
SKIN_TONE_PREFERENCES = ("No preference", "Default/Base Game") + tuple(
    f"S{k} {name}" for k, name in enumerate(("Porcelain", "Fair", "Light golden", "Light olive", "Copper", "Warm brown",
                                             "Medium brown", "Deep brown", "Dark", "Ebony"), start=1))
SKIN_TONE_PREFERENCE_VALUES = patcher.SKIN_TONE_VALUES      # the stored number of each choice above
# Random inheritance (the owner, 2026-12-04, as in the Virtual Villagers patcher): a tick and a "Chance of random skin
# tone" slider, 1 to 100. Players' defaults: No preference, off; Owner's Defaults: No preference, on at 50 ("maybe for owners defaults there should be a 50:50 random:head inheritance chance."; first at 100: "my entire
# village to roughly be equal across all skin tones including default").
SKIN_TONE_RANDOM_LABEL = "Random inheritance"
SKIN_TONE_RANDOM_CHANCE_LABEL = "Chance of random skin tone:"
SKIN_TONE_RANDOM_START = 20             # the slider's number when the tick is first turned on (VV's and VF2's 20)
SKIN_TONE_OWNERS_RANDOM = 50 
SKIN_TONE_SETTINGS_INTRO = ("Preferred skin tone: with one of the eleven tones chosen (Default/Base Game is the game's "
                            "own skin), about 4 in 5 of the people the game makes at random (founders, adoptions by "
                            "every route, Adoption and proposal candidates, each Try Again or Reject too, your family "
                            "the first time) get it, and the rest one of "
                            "the other ten. With No preference every tone is as likely. Babies take their tone from "
                            "their parents, like their heads.")
SKIN_TONE_RANDOM_INTRO = ("Random inheritance: instead of taking their tone from their parents, this share of babies get "
                          "a random skin tone, any of the eleven, Default/Base Game included.")
SKIN_TONE_SETTINGS_NOTE = ("No preference, Random inheritance off and twins and triplets 100 / 0 / 0 are the normal "
                           "choices (Default Patches); Owner's Defaults turns Random inheritance on at 50 and sets twins "
                           "and triplets to 100 / 100 / 100. They are used only while Skin Tones is ticked, "
                           "and saved in the modded folder when you click Enable/Disable Patches. Changing someone's "
                           "skin tone in the game is always free. The \"?\" shows the ten tones on a woman and a man, "
                           "made from your own game's pictures.")
# Twins and triplets (the owner, 2026-12-08: "twins and triplets can get either the same skin tone, inherit from parents
# or random skin tone!!! (PUT A SETTING IN SKIN TONE SETTINGS!!!!!!!!) FOR OWNERS DEFAULTS EQUAL CHANCE OF ALL 3
# OUTCOMES"; "OH AND PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME!!!!! 0-100"; "use the same defaults as
# vv"): three sliders, 0..100 in steps of 5, each with its live share of the three; all three 0 is Same tone.
SKIN_TONE_TWINS_LABELS = ("Same tone", "Each inherits from the parents", "Each random")
SKIN_TONE_TWINS_INTRO = ("Twins and triplets: each multiple birth picks one of these for all its babies, with the chance "
                         "shown beside each slider. Same tone: the others copy the first baby's tone. Each inherits from "
                         "the parents: each baby takes its own tone from the parents. Each random: each baby gets any of "
                         "the eleven tones.")
SKIN_TONE_TWINS_ZERO_NOTE = "All three are 0, so twins and triplets get the same tone."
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
        rows.append(("other", "Other Patches", "#000000", grouped["other"]))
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
    state = "default on" if setting.default else "default off"
    details = f"{setting.id} - {state} - {setting.description}" if setting.description else f"{setting.id} - {state}"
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
PICTURE_TAB_TITLE = "Upscaling"
SHARP_PICTURE_STYLE_KEY = "sharp_picture_style"
UPSCALING_TAB_INTRO = ("How the game's picture fills your window or screen, and how it is drawn. Patch again after a "
                       "change.")
# Picture size: two choices, one or the other (the owner, 2026-12-12: "i want two settings mutually exclusive: Stretch
# to Screen, and off"; "i want stretch to screen off in owners defaults"). Off keeps the game's own shape: the game as
# it is with the filter off (nothing installed), black bars at the sides with the filter on (Stretch=0). Stretch to
# Screen fills the screen with the filter on or off (Stretch=1); with the filter off it ships the companion in the
# kit's plain Pixel-Sharp style. Turning the filter on or off never changes it, and Off is never grayed out.
UPSCALING_FIT_LABEL = "Picture size:"
UPSCALING_FIT_OFF = "Off (the game keeps its own shape)"
UPSCALING_FIT_STRETCH = "Stretch to Screen"
UPSCALING_FITS = (("off", UPSCALING_FIT_OFF), ("stretch", UPSCALING_FIT_STRETCH))
UPSCALING_FIT_KEYS = tuple(key for key, _label in UPSCALING_FITS)
UPSCALING_FILTER_LABEL = "AI 4K Filter (Sharp Full Screen Picture)"
UPSCALING_FILTER_NOTE = ("With the filter on, Off keeps the picture's shape with black bars at the sides; Stretch to "
                         "Screen fills the whole screen.")
# Stretch to Screen without the filter installs Sharp Full Screen Picture's DLL, which needs Fix Vanilla Game Bugs
# (its mouse fix puts the mouse on the right spot). While what it needs is unticked, Stretch to Screen is grayed out
# with this note and Off is shown; the saved choice is kept, so ticking the patch again brings it back. A patch then
# uses Off and says so in the log; it never fails and never ticks the other patch (the owner, 2026-12-12: an option
# that needs a patch that is off is grayed out with a short note, and the build treats Picture size as Off).
UPSCALING_STRETCH_NEEDS_NOTE = "Stretch to Screen needs {needs} (Patches tab)."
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
PICTURE_HD_LABEL = "HD Graphics:"
PICTURE_HD_CHOICES = ((0, "Disabled"), (2, "2x HD Graphics"), (4, "4x HD Graphics"))
PICTURE_HD_HELP = ("Draws the game on your graphics card with its art redrawn at 2x or 4x the detail (the same sizes "
                   "on screen, sharper art). Disabled: the original art, with the AI 4K Filter as set above. With HD "
                   "Graphics on, the filter is used only if HD cannot start. 4x needs about 1 GB of graphics memory. "
                   "**Needs Fix Vanilla Game Bugs** (its full screen mouse fix puts clicks on the right spot of the "
                   "HD picture).")
UPSCALING_HD_NEEDS = ("HD Graphics (the Upscaling tab) needs {needs}: tick it on the Patches tab, or set HD Graphics "
                      "to Disabled. Nothing was written.")
UPSCALING_TEXTS += (PICTURE_HD_LABEL, *(label for _value, label in PICTURE_HD_CHOICES), PICTURE_HD_HELP)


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
CHECK_LOGS_LABEL = "Check logs automatically (when the game closes; asks Repair / Not now only if something is wrong)"
CHECK_LOGS_ON_STATUS = ("Check logs automatically: on. From the next time you patch, the game checks the families you "
                        "play when it closes and, only if something is wrong, asks Repair or Not now.")
CHECK_LOGS_OFF_STATUS = ("Check logs automatically: off. From the next time you patch, nothing is checked or asked when "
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
MORE_EVENTS_REPLACE_LABEL = "Replacement chance"
MORE_EVENTS_SETTINGS_INTRO = (
    "How often a natural Random Event is one of the added events instead, of the same kind (a letter for a letter, a "
    "popup for a popup). 0% never, 100% every time one can happen. Events you pick (Pick an Event, Roll the Dice, "
    "Custom Events) are never replaced. Patch again after a change.")
MORE_EVENTS_SETTINGS_NOTE = (f"Default {more_events.REPLACE_PERCENT_DEFAULT}%; Owner's Defaults "
                             f"{more_events.REPLACE_PERCENT_OWNERS_DEFAULT}%.")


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
            lines.append(f"- {row.get('file_path')} ({row.get('action', 'written')})")
    for rel in summary.get("removed_files", []) or []:
        lines.append(f"- {rel} (removed)")
    for rel in summary.get("unchanged_files", []) or []:
        lines.append(f"- {rel} (already up to date)")
    copied = summary.get("vanilla_files_copied") or 0
    if copied:
        lines.append(f"- {copied} unchanged game file(s) copied from the vanilla folder")
    return lines or ["(none)"]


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
    window.after_idle(add)
    window.after(150, add)
    window.after(600, add)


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


# How often the main thread pumps the event loop while a worker runs.
WAIT_POLL_SECONDS = 0.03
# How often the main thread looks for what a patching run's worker thread handed it (_drain_worker_inbox).
WORKER_POLL_MS = 50
# Game Speed's Normal: the paused time is never aged in, but the game catches up the real time from the change to the
# next time it runs (time away, up to 24 hours: vf1_game_mechanics), as for any family saved at Normal.
UNPAUSE_WARNING = ("Set to Normal, the next time you play this family the game will catch up the time from now until "
                   "then, as when you quit without pausing (up to 24 hours of it). Family members may age, have "
                   "babies or die in that time.\n\n")
BACKUP_SPEED_INTRO = ("Sets the game speed of the save you choose in the backup you choose, exactly as the game's own "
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
                self._pending = self.canvas.after_idle(self.layout)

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
        self.resizable(False, False)
        # The X does nothing on purpose: the work cannot be cancelled part way
        # without leaving a half-copied game folder behind.
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        frame = ttk.Frame(self, padding=28)
        frame.pack(fill="both", expand=True)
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
    source_text = source_name or "(no name)"
    old_text = old_name or "(unreadable)"
    if replaced:
        return (f"Save {target} holds the {old_text} family. It will be replaced by a copy of {source_text} "
                f"(Save {source}), named {new_name}. The whole save folder ({folder}) is backed up first, and "
                f"{old_text}'s files are kept in Backups\\Replaced by copy <date>. Replace it?")
    return (f"Save {target} is empty. It will get a copy of {source_text} (Save {source}), named {new_name}. The "
            f"whole save folder ({folder}) is backed up first. Copy it?")


# Move and Delete (the Virtual Villagers patcher's Copy Player Slot window, src/vv_copy_slot_window.py, in the words
# every patcher shares; "family" where it says "village").
SLOT_FILES_WORDS = ("its save, the game's older copies of it, its Family History log, Family Tree files, Children, "
                    "Outfits, Names and Slot files")


def move_replace_text(folder: Path, source_name: str, source: int, target: int, old_name: str) -> str:
    """The question for a move into a slot that holds a family."""
    return (f"Save {target} holds the {old_name} family. It will be replaced by {source_name}, moved from Save "
            f"{source} with all its files. The whole save folder ({folder}) is backed up first, and {old_name}'s "
            f"files are kept in Backups\\{move_slot.REPLACED} <date>. Replace it?")


def move_prompt_text(folder: Path, plan: move_slot.Plan) -> str:
    """The move's own question, above the list of every file."""
    text = (f"{plan.name} will move from Save {plan.source} to Save {plan.target}, keeping its name, with "
            f"{SLOT_FILES_WORDS}. Save {plan.source} will be empty. The whole save folder ({folder}) is backed up "
            "first.")
    if plan.removals:
        whose = "Leftover files from an earlier family" if plan.overwritten is None else "The files"
        text += f" {whose} in Save {plan.target} are kept in Backups\\{move_slot.REPLACED} <date>."
    if plan.moved_record is not None:
        text += (f" Its Family History log gets a Family Moved record (moved from Save {plan.source} to Save "
                 f"{plan.target}).")
    return text + f"\n\nEverything that will change ({len(plan.moves)} file(s) moved):"


def move_preview_lines(plan: move_slot.Plan) -> list[str]:
    """The list under the move's question: each file moved (old -> new), then each file set aside."""
    return plan.preview() + [f"Kept in Backups\\{move_slot.REPLACED} <date>:  {path}" for path in plan.removals]


def backups_words(backups: int, asides: int) -> str:
    """What else of the slot a delete sends to the Recycle Bin, said plainly so nothing surprises the player (the
    end-to-end check, 2026-11-27): the slot's copies inside earlier backups -- whatever family the slot held when each
    was made -- and the files a copy or move set aside, a move's undo copy among them."""
    parts = []
    if backups:
        parts.append(f"this slot's copies inside {backups} earlier backup(s) of the save folder, even a backup made "
                     "when the slot held an older family, and a move's \"(before move)\" backup")
    if asides:
        parts.append(f"{asides} folder(s) of files a copy or a move set aside from this slot (Backups\\Replaced by "
                     "...), a move's undo copy")
    if not parts:
        return ""
    return " The same goes for " + " and ".join(parts) + "."


def delete_prompt_text(folder: Path, plan: delete_slot.Plan) -> str:
    """The delete's question above the list of every file."""
    if plan.name is not None:
        family = plan.name or "(no name)"
    elif rename_family.save_path(Path(folder), plan.slot).is_file():
        family = "an unreadable save"
    else:
        family = "no family, leftover files"
    text = (f"Every file of Save {plan.slot} ({family}) goes to the Recycle Bin: {SLOT_FILES_WORDS}."
            + backups_words(plan.backups, plan.asides))
    text += (" Pictures stay where they are. Other slots are not touched. No new backup is made: anything can be put "
             f"back from the Recycle Bin. ({folder})")
    return text + f"\n\n{len(plan.files)} file(s) to the Recycle Bin, {len(plan.pictures)} picture(s) kept:"


def delete_final_text(plan: delete_slot.Plan) -> str:
    """The second, explicit question, naming the family."""
    family = plan.name or "the files"
    return (f"Delete {family} from Save {plan.slot}? Its {len(plan.files)} file(s), in this save folder and in its "
            "backups, go to the Recycle Bin. Delete it?")


def _who(info) -> str:
    """A family's name for Check Saves & Logs / Repair Saves & Logs (a save this tool cannot read has none)."""
    return info.name if info.name is not None else f"Save {info.slot}"


def _has_save(folder: Path, info) -> bool:
    """Check Saves & Logs / Repair Saves & Logs: the slot has a save file (whatever is wrong with it)."""
    return rename_family.save_path(folder, info.slot).is_file()


class VF1PatcherGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        install_window_behaviour(root)
        self.root.title(APP_DISPLAY_NAME)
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
            value="Choose a vanilla Virtual Families folder, or choose an existing modded output folder, plus a patch manifest.")
        self.version_var = tk.StringVar(value="Version: not loaded")
        self.saves_found_var = tk.StringVar(value="")
        self.help_keys: set[str] = set()
        self._help_windows: dict[str, tk.Toplevel] = {}
        self._help_titles: dict[str, str] = {}          # a patch's guide key -> its name in the window
        # Skin Tones' Preferred skin tone (written to settings.ini [SkinTones] by Enable/Disable Patches)
        self.skin_tone_preference_var = tk.StringVar(value=SKIN_TONE_PREFERENCES[0])
        self.skin_tone_random_on_var = tk.BooleanVar(value=False)       # [SkinTones] RandomInheritance, 0 = off
        self.skin_tone_random_var = tk.IntVar(value=SKIN_TONE_RANDOM_START)
        # [SkinTones] TwinsSame / TwinsInherit / TwinsRandom, 0..100 each
        self.skin_tone_twins_vars = [tk.IntVar(value=v) for v in patcher.SKIN_TONE_TWINS_DEFAULT]
        self._skin_tone_folder: str | None = None       # the output folder the drop-down's tone was read from
        self.output_dir_var.trace_add("write", self._load_skin_tone_preference)
        self._skin_tone_window: tk.Toplevel | None = None
        self._skin_preview: dict[str, object] = {}

        self.settings: dict[str, patcher.PatchSetting] = {}
        self.setting_vars: dict[str, tk.BooleanVar] = {}
        # The Difficulty Sliders' numbers (one per slider, by key), kept in the local settings file.
        self.slider_vars: dict[str, tk.DoubleVar] = {}
        self._slider_windows: dict[str, tk.Toplevel] = {}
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
        ttk.Label(header, text=APP_DISPLAY_NAME, style="Title.TLabel").grid(row=0, column=1, sticky="w")
        version_box = ttk.Frame(header)          # the version and Getting started's "?", as the VF2 patcher's
        version_box.grid(row=0, column=2, sticky="e", padx=(12, 0))
        ttk.Label(version_box, textvariable=self.version_var, style="Muted.TLabel").pack(side="left")
        self._help_button(version_box, "getting_started").pack(side="left", padx=(6, 0))
        wrap_to_width(ttk.Label(header, text=PROJECT_CREATOR_MESSAGE, style="Muted.TLabel", justify="left",
                                wraplength=660)).grid(row=1, column=1, sticky="ew", pady=(2, 0))
        header_links = ttk.Frame(header)
        header_links.grid(row=1, column=2, sticky="e", padx=(12, 0), pady=(2, 0))
        update_link = ttk.Label(header_links, text="Check for updates", style="Link.TLabel", cursor="hand2")
        update_link.pack(side="left")
        self._help_button(header_links, "check_for_updates").pack(side="left", padx=(3, 0))
        update_link.bind("<Button-1>", lambda _event: self._open_updates_url())
        update_link.bind("<Enter>", lambda _event: update_link.configure(style="LinkHover.TLabel"))
        update_link.bind("<Leave>", lambda _event: update_link.configure(style="Link.TLabel"))
        wrap_to_width(ttk.Label(header, text=SAVE_COMPATIBILITY_NOTE, style="Muted.TLabel", justify="left",
                                wraplength=660)).grid(row=2, column=1, columnspan=2, sticky="ew", pady=(2, 0))
        wrap_to_width(ttk.Label(header, text=AI_DISCLOSURE, style="Muted.TLabel", justify="left",
                                wraplength=660)).grid(row=3, column=1, columnspan=2, sticky="ew", pady=(2, 0))

        # Patches on one tab, the tools (save backups) on another; the Run Log below serves both.
        self.sections = ttk.Notebook(root_frame)
        self.sections.grid(row=1, column=0, sticky="nsew")
        patches_tab = ttk.Frame(self.sections, padding=(0, 10, 0, 0))
        picture_tab = ttk.Frame(self.sections)
        tools_tab = ttk.Frame(self.sections, padding=14)
        self.sections.add(patches_tab, text="Patches")
        self.sections.add(picture_tab, text=PICTURE_TAB_TITLE)
        self.sections.add(tools_tab, text="Tools")
        # The Upscaling tab scrolls inside itself (its live preview makes it taller than the Patches tab can be when
        # the page is short of room and the notebook gives up height).
        self._build_picture_tab(scrollable_frame(picture_tab, padding=14))
        patches_tab.columnconfigure(0, weight=1)
        patches_tab.rowconfigure(1, weight=1)
        self._build_file_section(patches_tab).grid(row=0, column=0, sticky="ew")
        self._build_settings_section(patches_tab).grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self._build_action_section(patches_tab).grid(row=2, column=0, sticky="ew", pady=(10, 0))
        self._build_tools_tab(tools_tab)
        self._build_log_section(root_frame).grid(row=2, column=0, sticky="nsew", pady=(10, 0))

    def _build_file_section(self, parent: tk.Widget) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text="Patch Input", style="Section.TLabelframe", padding=10)
        frame.columnconfigure(1, weight=1)
        self._path_row(frame, 0, "Vanilla game folder (optional if reconfiguring an existing modded folder)", self.game_dir_var, self._browse_game_dir, help_key="game_folder")
        self._path_row(frame, 1, "Patch manifest", self.manifest_var, self._browse_manifest, help_key="patch_manifest")
        self._path_row(frame, 2, "Save modified folders under", self.output_parent_dir_var, self._browse_output_parent_dir, optional=True, help_key="output_location")
        self._path_row(frame, 3, "Modded output folder", self.output_dir_var, self._browse_output_dir, optional=True, help_key="output_location")
        self._path_row(frame, 4, "Backup folder", self.backup_dir_var, self._browse_backup_dir, optional=True, help_key="backup_folder")
        self._path_row(frame, 5, "Patch log", self.log_path_var, self._browse_log_path, optional=True, help_key="backup_folder")
        return frame

    def _build_settings_section(self, parent: tk.Widget) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text="Patch Settings", style="Section.TLabelframe", padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        controls = ttk.Frame(frame)
        controls.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        controls.columnconfigure(0, weight=1)
        # Two rows of buttons, each wrapping onto another line when the window is narrow (in a big Windows text size
        # or a wider font the first row once ran past Patch Settings' edge).
        presets = FlowRow(controls, gap=6)
        presets.grid(row=0, column=0, sticky="ew")
        presets.add(self._with_help(presets, lambda p: self._button(p, "Load Manifest Settings",
                                                                    self.load_manifest_settings), "load_manifest"))
        # The Virtual Villagers Fun Patcher's four preset buttons, with its names and "?" guides.
        presets.add(self._with_help(presets, lambda p: self._button(p, "Select All Patches", self.select_all_settings),
                                    "select_all"))
        presets.add(self._with_help(presets, lambda p: self._button(p, "Default Patches",
                                                                    self.select_default_settings), "default_patches"))
        presets.add(self._with_help(presets, lambda p: self._button(p, "Owner's Defaults",
                                                                    self.select_owners_defaults), "owners_defaults"))
        presets.add(self._with_help(presets, lambda p: self._button(p, "Deselect All Patches",
                                                                    self.clear_all_settings), "deselect_all"))
        categories = FlowRow(controls, gap=6)
        categories.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        categories.add(self._with_help(categories, lambda p: self._button(p, "Enable All Main Patches",
                                                                          lambda: self.select_category_settings("main")),
                                       "enable_main"))
        categories.add(self._with_help(categories, lambda p: self._button(
            p, "Enable all Optional Content", lambda: self.select_category_settings("optional")), "enable_optional"))
        # The owner (Virtual Villagers): "a button to easily tick and untick certain patches ... like in a separate
        # settings menu."
        categories.add(self._with_help(categories, lambda p: self._button(p, "Patch Selection Settings...",
                                                                          self.open_patch_selection_settings),
                                       "patch_selection_settings"))
        self._build_patch_search_row(controls).grid(row=2, column=0, sticky="w", pady=(6, 0))

        outer = ttk.Frame(frame)
        outer.grid(row=1, column=0, sticky="nsew")
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)

        self.settings_canvas = tk.Canvas(outer, height=170, borderwidth=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=self.settings_canvas.yview)
        self.settings_canvas.configure(yscrollcommand=scrollbar.set)
        self.settings_canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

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
        self._render_settings_placeholder("Load a manifest to see toggleable patch settings.")
        return frame

    # ------------------------------------------------------------------ the patch search (main window)
    def _build_patch_search_row(self, parent: tk.Widget) -> ttk.Frame:
        """The Virtual Villagers Fun Patcher's per-game search box, above the patch list: typing shows only the
        patches whose NAME holds the text (any case); clearing the box shows every patch again. The box never ticks
        or unticks anything, and never takes the focus itself: click it (or Tab to it) to type."""
        self.patch_search_var = tk.StringVar()
        row = ttk.Frame(parent)
        ttk.Label(row, text="Search patch names:").pack(side="left")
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
                if setting is not None and patch_name_matches(setting.label, term):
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
        frame = ttk.LabelFrame(parent, text="Run Log", style="Section.TLabelframe", padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(frame, height=8, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        return frame

    def _build_action_section(self, parent: tk.Widget) -> ttk.Frame:
        frame = ttk.Frame(parent)
        frame.columnconfigure(3, weight=1)
        self._with_help(frame, lambda p: self._button(p, "Dry Run (Validate Only)", lambda: self.start_apply(dry_run=True)),
                        "dry_run").grid(row=0, column=0, padx=(0, 8))
        self._with_help(frame, lambda p: self._apply_button(p, "Enable/Disable Patches", lambda: self.start_apply(dry_run=False)),
                        "enable_disable").grid(row=0, column=1, padx=(0, 8))
        ttk.Label(
            frame,
            text="Dry Run validates that the patcher's working. It does not actually change or write files.",
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        restore_frame = ttk.Frame(frame)
        restore_frame.grid(row=2, column=0, columnspan=5, sticky="ew", pady=(10, 0))
        restore_frame.columnconfigure(1, weight=1)
        ttk.Label(restore_frame, text="Restore backup").grid(row=0, column=0, sticky="w", padx=(0, 8))
        ttk.Entry(restore_frame, textvariable=self.restore_backup_var).grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self._button(restore_frame, "Browse", self._browse_restore_backup).grid(row=0, column=2, padx=(0, 8))
        ttk.Label(restore_frame, text="Restore log").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
        ttk.Entry(restore_frame, textvariable=self.restore_log_var).grid(row=1, column=1, sticky="ew", padx=(0, 6), pady=(6, 0))
        self._button(restore_frame, "Save As", self._browse_restore_log).grid(row=1, column=2, padx=(0, 8), pady=(6, 0))
        self._with_help(restore_frame, lambda p: self._button(p, "Restore Backup", self.start_restore),
                        "restore_backup").grid(row=0, column=3, rowspan=2, sticky="ns")

        # The status wraps to the room beside the buttons (a long one was cut off at the window's edge).
        status = ttk.Label(frame, textvariable=self.status_var, style="Status.TLabel", justify="left")
        status.grid(row=0, column=3, sticky="ew", padx=(8, 0))
        status.bind("<Configure>", lambda event: status.configure(wraplength=max(120, event.width - 4)))
        return frame

    def _path_row(self, parent: ttk.LabelFrame, row: int, label: str, variable: tk.StringVar, command: object,
                  *, optional: bool = False, help_key: str | None = None) -> None:
        suffix = " (optional)" if optional else ""
        ttk.Label(parent, text=f"{label}{suffix}").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=(0, 6), pady=3)
        self._button(parent, "Browse", command).grid(row=row, column=2, sticky="ew", pady=3)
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
            self._set_error(f"Could not open update link: {exc}")

    def _browse_game_dir(self) -> None:
        path = filedialog.askdirectory(title="Select the vanilla Virtual Families game folder")
        if path:
            self.game_dir_var.set(path)
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_manifest(self) -> None:
        path = filedialog.askopenfilename(
            title="Select a Virtual Families 1 patch manifest",
            filetypes=[("JSON manifests", "*.json"), ("All files", "*.*")],
        )
        if path:
            self.manifest_var.set(path)
            self.load_manifest_settings()
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_backup_dir(self) -> None:
        path = filedialog.askdirectory(title="Select a backup output folder")
        if path:
            self.backup_dir_var.set(path)

    def _browse_output_dir(self) -> None:
        path = filedialog.askdirectory(title="Select the modded output folder")
        if path:
            self.output_dir_var.set(path)
            self.output_parent_dir_var.set(str(Path(path).resolve().parent))
            self._save_current_paths()

    def _browse_output_parent_dir(self) -> None:
        path = filedialog.askdirectory(title="Select where to save the modified Virtual Families folder")
        if path:
            self.output_parent_dir_var.set(path)
            self.output_dir_var.set("")
            self.last_auto_output_dir = ""
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_log_path(self) -> None:
        path = filedialog.asksaveasfilename(title="Choose patch log path", defaultextension=".json",
                                            filetypes=[("JSON logs", "*.json"), ("All files", "*.*")])
        if path:
            self.log_path_var.set(path)

    def _browse_restore_backup(self) -> None:
        path = filedialog.askdirectory(title="Select a Virtual Families 1 patch backup folder")
        if path:
            self.restore_backup_var.set(path)

    def _browse_restore_log(self) -> None:
        path = filedialog.asksaveasfilename(title="Choose restore log path", defaultextension=".json",
                                            filetypes=[("JSON logs", "*.json"), ("All files", "*.*")])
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
            self.version_var.set("Version: unknown")
            self._render_settings_placeholder("Load a manifest to see toggleable patch settings.")
            self._refresh_upscaling_fit()
            self._set_error(f"Could not load manifest settings: {exc}")
            return False

        self.settings = settings
        self.loaded_manifest_path = str(manifest_path)
        self.loaded_manifest_data = manifest
        version = manifest_version_label(manifest)
        self.version_var.set(f"Version: {version}" if version else "Version: unknown")
        self.setting_vars = {}
        self.description_widgets = []
        self.setting_prerequisites = setting_closure_maps(settings)
        inner = str(self.settings_inner)
        self.busy_controls = [control for control in self.busy_controls if not str(control).startswith(inner + ".")]
        self._clear_settings_rows()

        if not settings:
            self._render_settings_placeholder("This manifest does not declare toggleable settings.")
        else:
            row = 0
            for _key, label, color, category_settings in categorized_settings(settings):
                self._add_settings_row(self._category_header(self.settings_inner, label, color), kind="heading",
                                       category=_key, pady=(8 if row else 0, 4))
                row += 1
                if _key == patcher.EXPERIMENTAL_CATEGORY:
                    self._add_settings_row(self._markup_label(self.settings_inner, f"**{EXPERIMENTAL_WARNING}**"),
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
                    ttk.Checkbutton(head, text=setting.label, variable=var).pack(side="left")
                    if how_to_use.patch_key(setting.id) in how_to_use.guide_lines():
                        self._help_button(head, how_to_use.patch_key(setting.id), setting.label).pack(
                            side="left", padx=(6, 0))
                    if setting.id in sliders.BY_ID:
                        ttk.Button(head, text=PATCH_SETTINGS_BUTTON,
                                   command=lambda setting_id=setting.id: self.open_slider_settings(setting_id)).pack(
                            side="left", padx=(6, 0))
                    elif setting.id == "ContentFilters":
                        ttk.Button(head, text=PATCH_SETTINGS_BUTTON, command=self.open_content_filter_settings).pack(
                            side="left", padx=(6, 0))
                    elif setting.id == "CustomEvents":
                        ttk.Button(head, text=PATCH_SETTINGS_BUTTON, command=self.open_custom_events_window).pack(
                            side="left", padx=(6, 0))
                    elif setting.id == MORE_EVENTS_ID:
                        ttk.Button(head, text=PATCH_SETTINGS_BUTTON, command=self.open_more_events_settings).pack(
                            side="left", padx=(6, 0))
                    elif setting.id == SKIN_TONES_ID:
                        # Its Preferred skin tone is in its own Settings... window; the drop-down shows the modded
                        # folder's own tone from the start.
                        self._load_skin_tone_preference(force=True)
                        ttk.Button(head, text=PATCH_SETTINGS_BUTTON, command=self.open_skin_tone_settings).pack(
                            side="left", padx=(6, 0))
                    for button in head.winfo_children():
                        if isinstance(button, ttk.Button):
                            button.configure(style=PATCH_ROW_BUTTON_STYLE)
                    details = setting_description_text(
                        setting, settings, self.setting_prerequisites.get(setting.id, frozenset()))
                    self._markup_label(item, details).grid(row=1, column=0, sticky="ew", padx=(22, 0))
                    self._add_settings_row(item, kind="setting", setting_id=setting.id, category=_key)
                    row += 1
            for setting_id, var in self.setting_vars.items():
                var.trace_add("write", lambda *_args, setting_id=setting_id: self._on_setting_toggled(setting_id))
                # Stretch to Screen on the Upscaling tab is grayed out while a patch it needs is unticked.
                var.trace_add("write", lambda *_args: self._refresh_upscaling_fit())
            self._normalize_setting_selection()
        self._refresh_upscaling_fit()
        self._filter_patch_settings()             # a reload keeps the search box's text and shows only its matches
        self.status_var.set(f"Loaded {len(settings)} setting(s) from {manifest_path.name}.")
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
        title = self.settings[SKIN_TONES_ID].label if SKIN_TONES_ID in self.settings else "Skin Tones"
        dialog, frame = self._scrolling_dialog(f"{title} - {PATCH_SETTINGS_BUTTON.rstrip('.')}")
        self._skin_tone_window = dialog
        ttk.Label(frame, text=title, font=("Segoe UI", 10, "bold"), wraplength=560, justify="left").pack(anchor="w")
        ttk.Label(frame, text=SKIN_TONE_SETTINGS_INTRO, wraplength=560, justify="left").pack(anchor="w", pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        ttk.Label(line, text="Preferred skin tone:").pack(side="left")
        box = ttk.Combobox(line, textvariable=self.skin_tone_preference_var, values=SKIN_TONE_PREFERENCES,
                           state="readonly", width=18)
        box.pack(side="left", padx=(8, 0))
        self._help_button(line, "skin_tone_preference").pack(side="left", padx=(4, 0))
        ttk.Label(frame, text=SKIN_TONE_RANDOM_INTRO, wraplength=560, justify="left").pack(anchor="w", pady=(10, 4))
        tick = ttk.Checkbutton(frame, text=SKIN_TONE_RANDOM_LABEL, variable=self.skin_tone_random_on_var)
        tick.pack(anchor="w")
        chance = ttk.Frame(frame)
        chance.pack(fill="x", anchor="w", pady=(4, 0))
        ttk.Label(chance, text=SKIN_TONE_RANDOM_CHANCE_LABEL).pack(side="left")
        shown = ttk.Label(chance, width=5)

        def show_chance(*_args) -> None:
            shown.configure(text=f"{self.skin_tone_random_var.get()}%")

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
        ttk.Label(frame, text=SKIN_TONE_TWINS_INTRO, wraplength=560, justify="left").pack(anchor="w", pady=(10, 4))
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
                label.configure(text=f"{weights[k]} ({share}%)")
            zero_note.configure(text="" if total else SKIN_TONE_TWINS_ZERO_NOTE)

        for k, text in enumerate(SKIN_TONE_TWINS_LABELS):
            ttk.Label(twins_grid, text=text + ":").grid(row=k, column=0, sticky="w")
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
        ttk.Label(frame, text=SKIN_TONE_SETTINGS_NOTE, wraplength=560, justify="left",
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
        ttk.Button(buttons, text="Close", command=close).pack(side="right")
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
        self.skin_tone_preference_var.set(SKIN_TONE_PREFERENCES[SKIN_TONE_PREFERENCE_VALUES.index(current)])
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

    def skin_tone_preference(self) -> int:
        """0 for No preference, else the tone: 1..10, or 15 for Default/Base Game."""
        value = self.skin_tone_preference_var.get()
        return SKIN_TONE_PREFERENCE_VALUES[SKIN_TONE_PREFERENCES.index(value)] if value in SKIN_TONE_PREFERENCES else 0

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
        self.skin_tone_preference_var.set(SKIN_TONE_PREFERENCES[SKIN_TONE_PREFERENCE_VALUES.index(preference)])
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
        self.root.after_idle(self._resize_all_markup_labels)

    def _markup_label(self, parent: tk.Widget, text: str) -> tk.Text:
        widget = tk.Text(parent, height=1, wrap="word", borderwidth=0, highlightthickness=0, padx=0, pady=0,
                         background=self.root.cget("background"), foreground="#555555")
        normal_font = tkfont.nametofont("TkDefaultFont").copy()
        bold_font = normal_font.copy()
        bold_font.configure(weight="bold")
        widget.tag_configure("normal", font=normal_font, foreground="#555555")
        widget.tag_configure("bold", font=bold_font, foreground="#555555")
        widget.tag_configure("important", font=bold_font, foreground=SETTINGS_IMPORTANT_COLOR)
        for segment, bold in markup_segments(text):
            red = segment.startswith((SETTINGS_IMPORTANT_PREFIX, SETTINGS_WARNING_PREFIX))
            tag = ("important" if red else "bold") if bold else "normal"
            widget.insert("end", segment, tag)
        widget._vf1_description_text = text  # type: ignore[attr-defined]
        widget._vf1_normal_font = normal_font  # type: ignore[attr-defined]
        widget.configure(state="disabled", cursor="arrow")
        widget.bind("<Configure>", lambda _event, text_widget=widget: self._resize_markup_label(text_widget))
        widget.bind("<MouseWheel>", self._scroll_settings_canvas)
        self.description_widgets.append(widget)
        self.root.after_idle(lambda text_widget=widget: self._resize_markup_label(text_widget))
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

    def select_difficulty_preset(self, name: str) -> None:
        """Easy, Normal or Hard: all eleven Difficulty Sliders set to the preset's numbers (saved at once, as the
        Settings... windows save them); a slider at its normal number is unticked, any other ticked. Normal is the
        normal game, with every slider unticked. Owner's Defaults is separate and is not changed."""
        numbers = sliders.preset_numbers(name)
        ticks = sliders.preset_ticks(name)
        with self._bulk_setting_change():
            for setting_id in sliders.BY_ID:
                var = self.setting_vars.get(setting_id)
                if var is not None:
                    var.set(setting_id in ticks)
        for setting_id, value in numbers.items():
            self.slider_vars[sliders.BY_ID[setting_id].key].set(value)
        self._save_slider_values()

    def _difficulty_presets_line(self, parent: tk.Widget) -> ttk.Frame:
        """"Difficulty:" with Easy, Normal and Hard buttons and their "?" (the Virtual Villagers games' three levels,
        as the Virtual Families 2 patcher has them)."""
        line = ttk.Frame(parent)
        ttk.Label(line, text="Difficulty:").pack(side="left")
        for name in sliders.PRESET_NAMES:
            # Not a busy control: Load Manifest Settings rebuilds this line (as the rows' Settings... buttons).
            ttk.Button(line, text=name, command=lambda name=name: self.select_difficulty_preset(name)).pack(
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
        dialog, frame = self._scrolling_dialog("Patch Selection Settings")
        self._patch_selection_dialog = dialog
        ttk.Label(frame, text="Tick or untick several patches at once", font=("Segoe UI", 10, "bold")).pack(
            anchor="w")
        ttk.Label(
            frame,
            text=("Choose patches below, then press Tick These or Untick These. A patch that needs another one "
                  "turns it on too, just as when you tick it yourself, and unticking a patch also unticks the "
                  "patches that need it."),
            wraplength=560, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        search = ttk.Frame(frame)
        search.pack(fill="x", pady=(0, 8))
        ttk.Label(search, text="Search:").pack(side="left")
        search_var = tk.StringVar()
        ttk.Entry(search, textvariable=search_var, width=40).pack(side="left", padx=(6, 0))
        rows = ttk.Frame(frame)
        rows.pack(fill="x")
        choices: list[tuple[str, str, tk.BooleanVar, ttk.Checkbutton]] = []
        for setting in self.settings.values():
            var = tk.BooleanVar(value=False)
            box = ttk.Checkbutton(rows, text=setting.label, variable=var)
            box.pack(anchor="w", padx=(6, 0))
            choices.append((setting.id, setting.label, var, box))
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
                messagebox.showinfo("Patch Selection Settings", "Tick at least one patch in the list first.",
                                    parent=dialog)
                return
            if tick:
                for sid in chosen:
                    clash = [o for o in self.settings[sid].excludes if o in chosen]
                    if clash:
                        self.last_selection_problem = (
                            f"{self.settings[sid].label} and {self.settings[clash[0]].label} cannot both be on. "
                            "Choose one of them.")
                        if not getattr(self, "quiet_selection", False):
                            messagebox.showerror("Patch Selection Settings", self.last_selection_problem,
                                                 parent=dialog)
                        return
            self.set_named_settings(chosen, tick)
            labels = [self.settings[sid].label for sid in chosen]
            count = sum(1 for sid in chosen if self.setting_vars[sid].get() == tick)
            self.status_var.set(f"{'Ticked' if tick else 'Unticked'} {count} patch"
                                f"{'' if count == 1 else 'es'}: {', '.join(labels)}.")
        self._patch_selection_apply = apply
        ttk.Button(buttons, text="Tick These", command=lambda: apply(True)).pack(side="left")
        ttk.Button(buttons, text="Untick These", command=lambda: apply(False)).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="right")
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
            )
        except patcher.PatchError as exc:
            self._set_error(str(exc))
            return
        inbox = self._worker_inbox()                    # the run's lines, shown by the main thread as they come
        args.progress_callback = lambda message: inbox.put(("log", message + "\n"))

        if not dry_run and not messagebox.askyesno(
            f"Enable/Disable {APP_DISPLAY_NAME}",
            "This will validate the selected folder, then enable checked patches and disable unchecked patches. "
            "With a vanilla folder it refreshes the separate modded output folder first; with only a modded output "
            "folder it reconfigures that existing modded folder. Continue?",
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
            APP_DISPLAY_NAME,
            f"Restore the selected backup into the folder it was taken from{restore_destination_text(args.backup_dir)}?",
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

    def _run_worker(self, label: str, func: object, *, args: object | None = None, dry_run: bool = False) -> None:
        self._set_busy(True)
        self.status_var.set(f"{label} running - please wait...")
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
            self.status_var.set(f"{label} could not start")
            self._append_log(f"ERROR: could not start the {label} thread: {exc}\n")
            messagebox.showerror("Could not start",
                                 f"{label} could not be started because a worker thread could not be created:\n\n{exc}")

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
            self.status_var.set(f"{label} complete.")
            self._save_current_paths()
            if summary and not dry_run:
                self._show_apply_success(summary)
        else:
            self.status_var.set(f"{label} failed.")
            if message:
                messagebox.showerror(APP_DISPLAY_NAME, message.removeprefix("ERROR: ").strip())

    # What the popup says the run is DOING, keyed on the label _run_worker got.
    _WORK_WAIT_DETAIL = {
        "Dry run": "Checking your game files. Nothing is written in a dry run.",
        "Restore backup": "Restoring the selected backup into the folder it was taken from.",
    }

    def _work_wait_detail(self, label: str) -> str:
        return self._WORK_WAIT_DETAIL.get(label, "Checking your game files and writing the patched game.")

    def _work_wait_message(self, label: str) -> str:
        """A patching run's label gets its detail; a tool passes its whole message (the Virtual Villagers
        patcher's wording: "Backing up saves…" and so on)."""
        if label in self._WORK_WAIT_DETAIL or label == "Enable/Disable patches":
            return f"{label} in progress.\n\n{self._work_wait_detail(label)}\nThis can take a minute."
        return label

    def _open_work_wait(self, label: str) -> None:
        """Show the wait popup for a long background run. Never raises."""
        self._work_wait = None
        self._work_wait_previous_close = None
        try:
            wait = WaitWindow(self.root, "Please wait", self._work_wait_message(label))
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

    def _set_error(self, message: str) -> None:
        self.status_var.set(message.splitlines()[0] if message else message)
        self._append_log(f"ERROR: {message}\n")

    def _append_log(self, text: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _show_apply_success(self, summary: dict[str, object]) -> None:
        settings = summary.get("settings", {})
        enabled_labels = []
        disabled_labels = []
        if isinstance(settings, dict):
            for row in settings.get("available", []):
                if not isinstance(row, dict):
                    continue
                label = str(row.get("label") or row.get("id"))
                if row.get("enabled"):
                    enabled_labels.append(label)
                else:
                    if row.get("inactive_reason"):
                        label += f" ({row['inactive_reason']})"
                    disabled_labels.append(label)

        def compact(values: list[str], limit: int = 18) -> str:
            if not values:
                return "(none)"
            shown = values[:limit]
            suffix = "" if len(values) <= limit else f"\n...and {len(values) - limit} more."
            return "\n".join(f"- {value}" for value in shown) + suffix

        vanilla_dir = str(summary.get("game_dir", ""))
        output_dir = str(summary.get("output_dir", ""))
        save_dir = str(summary.get("modded_save_dir", ""))
        log_path = str(summary.get("log_path", ""))
        win = tk.Toplevel(self.root)
        win.title(f"{APP_DISPLAY_NAME} complete")
        win.geometry("780x620")
        win.minsize(620, 430)
        win.transient(self.root)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(0, weight=1)

        body = ttk.Frame(win, padding=14)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(7, weight=1)

        ttk.Label(body, text="Enable/Disable complete!", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(body, text="Patches enabled successfully:", style="Section.TLabelframe.Label").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Label(body, text=compact(enabled_labels, limit=10), wraplength=720, justify="left").grid(row=2, column=0, sticky="ew")
        ttk.Label(body, text="Patches disabled/restored to vanilla:", style="Section.TLabelframe.Label").grid(row=3, column=0, sticky="w", pady=(10, 0))
        ttk.Label(body, text=compact(disabled_labels, limit=10), wraplength=720, justify="left").grid(row=4, column=0, sticky="ew")

        paths = ttk.Frame(body)
        paths.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        paths.columnconfigure(1, weight=1)
        self._path_link_row(paths, 0, "Vanilla Game Folder Path", vanilla_dir)
        self._path_link_row(paths, 1, "Modified Game Folder Path", output_dir)
        self._path_link_row(paths, 2, "Modified Game Saves Folder Path", save_dir)

        ttk.Label(body, text="Modified file log:", style="Section.TLabelframe.Label").grid(row=6, column=0, sticky="w", pady=(12, 0))
        log_frame = ttk.Frame(body)
        log_frame.grid(row=7, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        file_text = tk.Text(log_frame, height=14, wrap="none")
        file_scroll_y = ttk.Scrollbar(log_frame, orient="vertical", command=file_text.yview)
        file_scroll_x = ttk.Scrollbar(log_frame, orient="horizontal", command=file_text.xview)
        file_text.configure(yscrollcommand=file_scroll_y.set, xscrollcommand=file_scroll_x.set)
        file_text.grid(row=0, column=0, sticky="nsew")
        file_scroll_y.grid(row=0, column=1, sticky="ns")
        file_scroll_x.grid(row=1, column=0, sticky="ew")
        file_lines = success_file_lines(summary)
        if log_path:
            file_lines = [f"Patch log: {log_path}", ""] + file_lines
        file_text.insert("end", "\n".join(file_lines))
        file_text.configure(state="disabled")

        footer_text = (
            f"To play existing Virtual Families saves, copy the contents of your original "
            f"Documents/LDW/{patcher.VANILLA_SAVE_FOLDER} save folder into the modded save folder above. "
            "Existing game saves are unaltered in the original game folder.\n\n"
            "Have fun! -Lorsieab2 :)"
        )
        ttk.Label(body, text=footer_text, wraplength=720, justify="left").grid(row=8, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(body, text="Close", command=win.destroy).grid(row=9, column=0, sticky="e", pady=(12, 0))

    def _path_link_row(self, parent: tk.Widget, row: int, label: str, path: str) -> None:
        ttk.Label(parent, text=f"{label}:").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
        link = tk.Label(parent, text=path or "(not available)", fg="#0057c2", font=("", 9, "bold"),
                        cursor="hand2" if path else "arrow", anchor="w")
        link.grid(row=row, column=1, sticky="ew", pady=2)
        if path:
            link.bind("<Button-1>", lambda _event, value=path: self._open_path(value))

    def _open_path(self, path: str) -> None:
        try:
            subprocess.Popen(["explorer", path])
        except Exception as exc:
            messagebox.showerror(APP_DISPLAY_NAME, f"Could not open path:\n{path}\n\n{exc}")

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
        dialog, frame = self._scrolling_dialog(f"Content Filters - {PATCH_SETTINGS_BUTTON.rstrip('.')}")
        self._content_filter_window = dialog
        ttk.Label(frame, text="Content Filters", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frame, text=CONTENT_FILTERS_INTRO, wraplength=560, justify="left").pack(anchor="w", pady=(4, 8))
        titles = custom_events.STOCK_EVENT_TITLES
        for fid, label in custom_events.FILTERS.items():
            stock = [titles.get(i, f"event {i}") for i, tags in sorted(custom_events.STOCK_EVENT_FILTERS.items())
                     if fid in tags]
            text = f"{fid}  {label}" + (f"  (keeps out: {', '.join(stock)})" if stock else "")
            ttk.Checkbutton(frame, text=text, variable=self.content_filter_vars[fid],
                            command=self._save_content_filters).pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="right")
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
                raise patcher.PatchError(UPSCALING_HD_NEEDS.format(needs=", ".join(missing)))
        if upscaling_companion_needed(filter_on, fit, hd) and SHARP_PICTURE_ID in self.settings:
            selected.add(SHARP_PICTURE_ID)
        return selected, upscaling_style(filter_on, self.sharp_picture_style_var.get()), upscaling_patcher_fit(fit)

    def upscaling_stretch_missing(self) -> list[str]:
        """The names of the unticked patches Stretch to Screen needs, with the filter's switch and the Patches tab as
        they are now: none with the filter on (its switch ticks what it needs) or without a loaded manifest, else
        Sharp Full Screen Picture's unticked prerequisites (Fix Vanilla Game Bugs)."""
        if SHARP_PICTURE_ID not in self.settings:
            return []
        selected = self.selected_settings()
        if SHARP_PICTURE_ID in selected:
            return []
        return [self.settings[o].label for o in sorted(self.setting_prerequisites.get(SHARP_PICTURE_ID, ()))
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
                note.configure(text=UPSCALING_STRETCH_NEEDS_NOTE.format(needs=", ".join(missing)))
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
        wrap_to_width(ttk.Label(box, text=picture_styles.STRENGTH_LABEL, justify="left")).pack(anchor="w", fill="x")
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
            parent, picture_preview.preview_scene, self.upscaling_preview_settings, self.game_dir_var.get)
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
        wrap_to_width(ttk.Label(tab, text=UPSCALING_TAB_INTRO, justify="left")).grid(row=0, column=0, sticky="ew")
        box = ttk.LabelFrame(tab, text="Virtual Families", style="Section.TLabelframe", padding=10)
        box.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        # Picture size: one line, Off or Stretch to Screen (Off is never grayed out; Stretch to Screen is, with a note
        # under the line, while a patch it needs is unticked).
        fit = ttk.Frame(box)
        fit.pack(anchor="w", fill="x")
        self.upscaling_fit_line = fit
        ttk.Label(fit, text=UPSCALING_FIT_LABEL).pack(side="left", padx=(0, 6))
        self.upscaling_fit_buttons = []
        for value, label in UPSCALING_FITS:
            button = ttk.Radiobutton(fit, text=label, value=value, variable=self.upscaling_fit_shown_var,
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
        self.upscaling_filter_check = ttk.Checkbutton(switch, text=UPSCALING_FILTER_LABEL, state="disabled")
        self.upscaling_filter_check.pack(side="left")
        self._help_button(switch, how_to_use.patch_key(SHARP_PICTURE_ID),
                          "Sharp Full Screen Picture (AI 4K Filter)").pack(side="left", padx=(6, 0))
        filter_box = ttk.Frame(box, padding=(20, 0, 0, 0))
        filter_box.pack(anchor="w", fill="x")
        wrap_to_width(ttk.Label(filter_box, text=UPSCALING_FILTER_NOTE, justify="left")).pack(anchor="w", fill="x")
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
        ttk.Label(line, text=PICTURE_HD_LABEL).pack(side="left", padx=(0, 6))
        for value, label in PICTURE_HD_CHOICES:
            ttk.Radiobutton(line, text=label, value=value, variable=self.picture_hd_var).pack(side="left",
                                                                                             padx=(0, 10))
        help_text = self._markup_label(parent, PICTURE_HD_HELP)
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
        title = self.settings[MORE_EVENTS_ID].label if MORE_EVENTS_ID in self.settings else "More Events"
        dialog, frame = self._scrolling_dialog(f"{title} - {PATCH_SETTINGS_BUTTON.rstrip('.')}")
        self._more_events_window = dialog
        ttk.Label(frame, text=title, font=("Segoe UI", 10, "bold"), wraplength=560, justify="left").pack(anchor="w")
        ttk.Label(frame, text=MORE_EVENTS_SETTINGS_INTRO, wraplength=560, justify="left").pack(anchor="w", pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        ttk.Label(line, text=MORE_EVENTS_REPLACE_LABEL + ":").pack(side="left", padx=(0, 4))
        ttk.Label(line, text="0%").pack(side="left")
        position = tk.IntVar(master=line, value=self.more_events_replace_percent())

        def moved(_value) -> None:
            value = more_events.replace_percent(position.get())
            if value != self.more_events_replace_percent():
                self._set_more_events_replace(value)

        scale = tk.Scale(line, variable=position, orient="horizontal", from_=0, to=more_events.REPLACE_PERCENT_MAX,
                         resolution=more_events.REPLACE_PERCENT_STEP, length=200, showvalue=False, command=moved)
        scale.pack(side="left")
        ttk.Label(line, text=f"{more_events.REPLACE_PERCENT_MAX}%").pack(side="left")
        text = tk.StringVar(master=line)
        box = ttk.Entry(line, textvariable=text, width=5, justify="right")
        box.pack(side="left", padx=(6, 0))

        def show(*_args) -> None:
            value = self.more_events_replace_percent()
            text.set(f"{value}%")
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
        ttk.Label(frame, text=MORE_EVENTS_SETTINGS_NOTE, wraplength=560, justify="left",
                  foreground="#555555").pack(anchor="w", pady=(8, 0))

        def forget(event) -> None:
            # The window closed: the track and box stop following the number (the number itself stays).
            if event.widget is line:
                with contextlib.suppress(tk.TclError, ValueError):
                    self.more_events_replace_var.trace_remove("write", trace)

        line.bind("<Destroy>", forget, add="+")

        def close() -> None:
            self._more_events_window = None
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Close", command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog.close = close
        dialog.scale, dialog.box, dialog.commit = scale, box, commit
        self._hold(dialog)
        return dialog

    def open_custom_events_window(self) -> tk.Toplevel:
        """Custom Events' Settings window: the Custom Events folder, every event found there and what the patcher
        will do with it (ready, off, kept out by a filter, or not used and why), with Open Folder and Check Again."""
        existing = getattr(self, "_custom_events_window", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        dialog, frame = self._scrolling_dialog(f"Custom Events - {PATCH_SETTINGS_BUTTON.rstrip('.')}")
        self._custom_events_window = dialog
        folder = custom_events.default_folder()
        ttk.Label(frame, text="Custom Events", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frame, text=CUSTOM_EVENTS_INTRO.format(folder=folder), wraplength=560, justify="left").pack(
            anchor="w", pady=(4, 8))
        box = tk.Text(frame, width=80, height=14, wrap="word")
        box.pack(fill="both", expand=True)

        def check() -> None:
            events = custom_events.load_folder(folder)
            ticked = self.content_filters() if self.setting_vars.get("ContentFilters") is not None \
                and self.setting_vars["ContentFilters"].get() else set()
            notes = bool(self.setting_vars.get("ContentNotes") is not None and self.setting_vars["ContentNotes"].get())
            _data, report = custom_events.compile_events(events, ticked, notes)
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("end", "\n".join(report) if report else "No events yet: the folder has no .txt file with an "
                                                                 "Event: line.")
            box.configure(state="disabled")

        def open_folder() -> None:
            with contextlib.suppress(OSError):
                folder.mkdir(parents=True, exist_ok=True)
                os.startfile(str(folder))  # type: ignore[attr-defined]

        check()
        # The Virtual Villagers patcher's Custom Island Event Library button, with its "?", in the patch's Settings
        # window; the list above is checked again when the library closes.
        library = ttk.Frame(frame)
        library.pack(fill="x", pady=(10, 0))
        ttk.Button(library, text=CUSTOM_EVENT_LIBRARY_BUTTON,
                   command=lambda: self.custom_event_library(dialog, check)).pack(side="left")
        self._help_button(library, "custom_event_library").pack(side="left", padx=(3, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Open the Custom Events Folder", command=open_folder).pack(side="left")
        ttk.Button(buttons, text="Check Again", command=check).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="right")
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
        dialog, frame = self._scrolling_dialog(f"{title} - {PATCH_SETTINGS_BUTTON.rstrip('.')}")
        self._slider_windows[setting_id] = dialog
        ttk.Label(frame, text=title, font=("Segoe UI", 10, "bold"), wraplength=560, justify="left").pack(anchor="w")
        ttk.Label(frame, text=INTEREST_SETTINGS_INTRO if slider.percent else SLIDER_SETTINGS_INTRO, wraplength=560,
                  justify="left").pack(anchor="w", pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        self._slider_line(line, slider, title)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="right")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.close = dialog.destroy
        self._hold(dialog)
        return dialog

    def _slider_line(self, parent: tk.Widget, slider, title: str):
        """One slider kept whole on its line (the Virtual Villagers Fun Patcher's _multiplier_slider): its label, the
        track's two ends, the track (moving it sets the number and saves), the type-in box and the "?". Returns the
        track and the box."""
        variable = self.slider_vars[slider.key]
        group = ttk.Frame(parent)
        group.pack(side="left")
        ttk.Label(group, text=slider.name + ":").pack(side="left", padx=(0, 4))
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
        window.title(f"How to use: {guide.title}")
        window.transient(self.root)
        window.resizable(False, False)
        frame = scrollable_frame(window, padding=16)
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
        close = ttk.Button(frame, text="Close", command=window.destroy)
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
        window.title("How to Use")
        window.transient(self.root)
        window.geometry("820x520")
        window.columnconfigure(1, weight=1)
        window.rowconfigure(0, weight=1)
        topics_box, topics = scrolled_listbox(window, width=30, exportselection=False)
        topics_box.grid(row=0, column=0, sticky="ns", padx=(12, 6), pady=12)
        entries = [(how_to_use.section(key), key, how_to_use.control_title(key)) for key in how_to_use.keys()]
        entries += [("Patches", key, title) for key, title in sorted(self._help_titles.items(), key=lambda kv: kv[1])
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
        page = tk.Text(window, wrap="word", state="disabled", padx=10, pady=8, font=("Segoe UI", 10))
        page.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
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
        ttk.Button(window, text="Close", command=window.destroy).grid(row=1, column=0, columnspan=2, sticky="e",
                                                                      padx=12, pady=(0, 12))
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
        label = ttk.Label(frame, text="Making the picture of the ten tones from your game's own pictures...",
                          wraplength=480, justify="left")
        label.pack(anchor="w", pady=(4, 6))
        folder = self._skin_tone_preview_folder()
        if folder is None:
            label.configure(text="Choose your Virtual Families folder to see the ten tones here, drawn from your "
                                 "game's own pictures.")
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
                result = f"The picture of the ten tones could not be made: {exc}"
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
        box = ttk.LabelFrame(tab, text=TOOLS_GAME_TITLE, padding=10)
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
        links_row(1, (("Back Up Saves...", self.back_up_saves, "back_up_saves"),
                      ("Restore Saves...", self.restore_saves, "restore_saves"),
                      ("Copy Player Slot...", self.copy_player_slot, "copy_player_slot"),
                      ("Rename Family...", self.rename_family, "rename_family"),
                      ("Game Speed...", self.game_speed, "game_speed")))
        links_row(2, (("Family Tree Maker...", self.open_family_tree, "family_tree"),
                      ("Last Names...", self.last_names_window, "last_names"),
                      ("Game Mechanics...", self.game_mechanics, "game_mechanics"),
                      ("Picture Studio...", self.picture_maker, "picture_maker"),
                      ("Game Text...", self.game_text, "game_text")))
        # The Virtual Families 2 patcher's Skin Tones... link, in the same place: beside Translations. Unicode Font...
        # sits with the language tools: on the family row it ran past the box's edge.
        # The Virtual Villagers patcher's Custom Island Event Library is a tool of its own on its Tools tab: here at
        # the end of this row (the rows above are full).
        links_row(3, (("Translations...", self.translations, "translations"),
                      ("Skin Tones...", self.skin_tones, "skin_tones_window"),
                      ("Unicode Font...", self.unicode_font, "unicode_font"),
                      (CUSTOM_EVENT_LIBRARY_BUTTON, self.custom_event_library, "custom_event_library")))
        # The Virtual Villagers patcher's Backups..., Check Saves & Logs... and Repair Saves & Logs..., in its order, on
        # a row of their own (the save tools' row is full), and Add Earlier Deaths to Revive... after them: on the save
        # tools' row it ran past the box's edge.
        links_row(4, (("Backups...", self.backups, "backups"),
                      ("Check Saves & Logs...", self.check_saves_and_logs, "check_logs"),
                      ("Repair Saves & Logs...", self.repair_saves_and_logs, "repair_logs"),
                      (REVIVE_EARLIER_TITLE + "...", self.revive_backfill, "revive_backfill")))
        # The Virtual Villagers patcher's Save Folder... (Custom Save Folder, the owner 2026-12-11), on a row of its own.
        links_row(5, (("Save Folder...", self.save_folder, "save_folder"),))
        # The Virtual Villagers patcher's "Check logs automatically", under them (its src/vv_fun_patcher_gui.py).
        # The check box's words wrap in a narrow window, so its "?" always has its room.
        check_logs_row = ttk.Frame(box)
        check_logs_row.grid(row=6, column=0, sticky="ew", pady=(4, 0))
        wrap_to_width(ttk.Checkbutton(check_logs_row, text=CHECK_LOGS_LABEL, variable=self.check_logs_var,
                                      command=self._check_logs_changed), start=600, within=check_logs_row,
                      less=40).pack(side="left")
        self._help_button(check_logs_row, "check_logs_automatically").pack(side="left", anchor="n", padx=(3, 0))

        guide_box = ttk.LabelFrame(tab, text="How to Use", padding=10)
        guide_box.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(guide_box)
        row.pack(anchor="w")
        self._link(row, "How to Use...", self.show_how_to_use_guide).pack(side="left")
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
        return vf1_translations_window.open_window(self.root, [f for f in folders if f and f.strip()])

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
            with contextlib.suppress(OSError):
                extra = [p.stem for p in Path(output).glob("*.exe") if p.is_file()]
        return documents, save_backup.find_save_folders(documents, tuple(extra))

    def _refresh_saves_found(self) -> None:
        documents, folders = self._save_folders()
        if documents is None:
            text = "Windows did not report where your Documents folder is, so the save folders cannot be found."
        elif not folders:
            text = (f"No modded save folders were found in {documents / 'LDW'}. A modded game makes its save "
                    "folder the first time it is played.")
        else:
            import vf1_save_folder
            text = "Save folders found: " + ", ".join(vf1_save_folder.folder_label(f, folders) for f in folders)
        self.saves_found_var.set(text)

    def back_up_saves(self) -> None:
        """Let the player pick save folders, then pause the game (if running) and copy."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror("Back Up Saves", "Windows did not report where your Documents folder is, so the "
                                 "save folders cannot be found.")
            return
        if not folders:
            messagebox.showinfo(
                "Back Up Saves",
                f"No modded save folders were found for {TOOLS_GAME_TITLE} in {documents / 'LDW'}.\n\nA modded game "
                "makes its save folder the first time it is played.")
            return
        self._show_backup_chooser(folders)

    def _scrolling_dialog(self, title: str) -> tuple[tk.Toplevel, ttk.Frame]:
        """A dialog whose content scrolls once it is taller than the screen."""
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
        dialog, frame = self._scrolling_dialog("Back Up Saves")
        ttk.Label(frame, text="Choose the save folders to back up:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=("Each folder is copied into a new dated folder inside it: <save folder>\\Backups\\Backup <date and "
                  f"time>, with the patcher's own files for each save ({save_backup.PATCHER_DATA_FOLDER}). If the "
                  "game is running it is paused for the copy and then resumes by itself. This game saves when you "
                  "quit normally and autosaves every 10 real-life minutes while running (even paused), so a backup "
                  "made while the game is running holds the family as of its last save or autosave; quit the game "
                  "normally first to be sure the latest state is backed up. Game speed is set to Paused in the "
                  "backup's family saves (your own saves are unchanged), so a restored backup opens paused and "
                  "never catches up on the time since it was made."),
            wraplength=640, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        ttk.Label(frame, text=TOOLS_GAME_TITLE).pack(anchor="w", pady=(6, 0))
        choices: list[tuple[Path, tk.BooleanVar]] = []
        for folder in folders:
            label = folder.name
            if save_backup.running_game_count(folder):
                label += "   (running: will be paused for the copy)"
            var = tk.BooleanVar(value=save_backup.is_patcher_save_folder(folder.name))
            ttk.Checkbutton(frame, text=label, variable=var).pack(anchor="w", padx=(14, 0))
            choices.append((folder, var))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def start() -> None:
            chosen = [folder for folder, var in choices if var.get()]
            if not chosen:
                messagebox.showinfo("Back Up Saves", "Tick at least one save folder.", parent=dialog)
                return
            dialog.destroy()
            self._run_backups(chosen)

        ttk.Button(buttons, text="Back Up Selected", command=start).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(8, 0))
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
                    outcomes.append((folder, None, str(exc)))
            return outcomes

        outcomes = self._run_with_wait("Backing up saves…\n\nA running game is paused for the copy.", work)
        made = sum(1 for _folder, result, _error in outcomes if result is not None)
        self.status_var.set(f"Back Up Saves: {made} of {len(outcomes)} save folder(s) backed up.")
        self._show_backup_results(outcomes)
        return outcomes

    def _show_backup_results(self, outcomes) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Back Up Saves")
        for folder, result, error in outcomes:
            ttk.Label(frame, text=folder.name, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))
            if result is None:
                ttk.Label(frame, text=f"NOT backed up: {error}", wraplength=640, justify="left",
                          foreground="#a01010").pack(anchor="w", padx=(14, 0))
                continue
            lines = [
                f"Backed up {result.file_count} file(s), {save_backup.describe_size(result.total_bytes)}; every copy "
                "was checked against the original (size and SHA-256).",
                f"Backup folder: {result.backup_folder}",
            ]
            if result.paused_slots:
                lines.append("Game speed set to Paused in the backup's " + ", ".join(result.paused_slots)
                             + " (your own saves are unchanged), so a restored backup opens paused and never "
                             "catches up on the time since it was made.")
            for name, why in result.not_paused:
                lines.append(f"Not set to Paused in the backup: {name} -- {why}. That copy is exactly as your "
                             "save is.")
            lines.append(
                "The game was running: it was paused for the copy and has resumed. The backup holds the family as "
                "of its last save (the game saves by itself every 10 minutes, and when you quit it normally)."
                if result.paused
                else "The game was not running.")
            ttk.Label(frame, text="\n".join(lines), wraplength=640, justify="left").pack(anchor="w", padx=(14, 0))
            if result.resume_problems:
                ttk.Label(
                    frame,
                    text=("The backup is complete, but the game could not be resumed: "
                          + "; ".join(result.resume_problems)
                          + ". If it stays frozen, close it from Task Manager; the backup above is safe."),
                    wraplength=640, justify="left", foreground="#a01010").pack(anchor="w", padx=(14, 0))
            self._link(frame, "Open Backup Folder",
                       lambda path=result.backup_folder: self._open_folder(path)).pack(
                anchor="w", padx=(14, 0), pady=(2, 0))
            # Details...: what each family save in this backup holds (vf1_backup_details_window; read-only).
            self._link(frame, "Details...",
                       lambda f=folder, path=result.backup_folder: self._backup_details(dialog, f, path)).pack(
                anchor="w", padx=(14, 0), pady=(2, 0))
        ttk.Button(frame, text="Close", command=dialog.destroy).pack(pady=(16, 0))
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
        if target.is_file():
            target = target.parent
        if not target.is_dir():
            self.status_var.set(f"Folder not found: {target}")
            messagebox.showerror("Cannot open folder", self.status_var.get())
            return
        self._open_path(str(target))

    def restore_saves(self) -> None:
        """List the backups of the modded game's saves so the player can restore or delete one."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror("Restore Saves", "Windows did not report where your Documents folder is, so the "
                                 "save folders cannot be found.")
            return
        if not any(save_backup.list_backups(folder) for folder in folders):
            messagebox.showinfo("Restore Saves",
                                f"There are no backups of {TOOLS_GAME_TITLE} yet.\n\nUse Back Up Saves to make one.")
            return
        self._show_restore_window(folders)

    @staticmethod
    def _backup_families(info) -> dict[int, str]:
        """Each slot the backup holds, with the family's name in the backup's own save."""
        names = {slot.slot: slot.name for slot in rename_family.read_slots(Path(info.path))}
        return {slot: names.get(slot) or "(no name)" for slot in info.slots}

    def _show_restore_window(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Restore Saves")
        ttk.Label(frame, text="Choose a backup to restore:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=("Newest first. The game must be closed: quit it from its own menu before restoring. Your saves as "
                  "they are now are backed up first, as \"Backup <date> (before restore)\", so a restore can be "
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
        ttk.Radiobutton(options, text="The whole save folder", value="whole", variable=scope).grid(
            row=0, column=0, sticky="w")
        ttk.Radiobutton(options, text="One save slot only:", value="slot", variable=scope).grid(
            row=1, column=0, sticky="w")
        slots = ttk.Combobox(options, textvariable=slot_choice, state="readonly", width=50)
        slots.grid(row=1, column=1, sticky="w", padx=(8, 0))
        entries: list[tuple[Path, object, dict[int, str]]] = []

        def describe(folder: Path, info, families: dict[int, str]) -> str:
            saves = ", ".join(f"Save {slot}: {name}" for slot, name in families.items()) or "no family saves"
            variant = folder.name.removeprefix(TOOLS_GAME_TITLE + " - ")
            return (f"{info.label}   [{variant}]   {saves}   "
                    f"{info.file_count} files, {save_backup.describe_size(info.size)}")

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
                return
            _folder, info, families = item
            details.configure(text=f"Backup folder: {info.path}")
            values = [f"Save {slot}: {name}" for slot, name in families.items()]
            slots.configure(values=values)
            slot_choice.set(values[0] if values else "")

        def chosen_slot():
            if scope.get() != "slot":
                return None
            text = slot_choice.get()
            if not text.startswith("Save "):
                return False
            return int(text.split(":", 1)[0].removeprefix("Save "))

        def restore() -> None:
            item = current()
            if item is None:
                return
            slot = chosen_slot()
            if slot is False:
                messagebox.showinfo("Restore Saves", "This backup holds no family save to choose.", parent=dialog)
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
                "Delete Backup",
                f"Delete this backup permanently?\n\n{describe(folder, info, families)}\n\n{info.path}\n\n"
                "Your current saves are not affected.",
                parent=dialog,
            ):
                return
            try:
                save_backup.delete_backup(folder, info.path)
            except (save_backup.BackupError, OSError) as exc:
                messagebox.showerror("Delete Backup", str(exc), parent=dialog)
            refresh()

        listbox.bind("<<ListboxSelect>>", selected)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Restore...", command=restore).pack(side="left")
        ttk.Button(buttons, text="Delete Backup...", command=delete).pack(side="left", padx=(8, 0))
        # Details...: what each family save in the chosen backup holds (vf1_backup_details_window; read-only).
        def show_details() -> None:
            item = current()
            if item is not None:
                import vf1_backup_details_window
                vf1_backup_details_window.show_backup_details(dialog, folders, item[0], item[1].path)

        ttk.Button(buttons, text="Details...", command=show_details).pack(side="left", padx=(8, 0))
        dialog._vf1_details = show_details  # type: ignore[attr-defined]
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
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
                "Restore Saves",
                f"{save_backup.game_exe_name(folder)} is running.\n\nQuit the game from its own menu first, then "
                "restore: a running game writes its family over the restored save the next time it saves (by itself "
                "every 10 minutes, or when it quits). Nothing was changed.",
                parent=parent)
            return False
        try:
            # Hashes both copies of every file, which can take a while: off the main thread, behind the wait.
            plan = self._run_with_wait("Checking the backup…",
                                       lambda: save_backup.plan_restore(folder, info.path, slot))
        except (save_backup.BackupError, OSError) as exc:
            messagebox.showerror("Restore Saves", str(exc), parent=parent)
            return False
        if plan.changes == 0:
            messagebox.showinfo("Restore Saves", "Your saves already match this backup; there is nothing to restore.",
                                parent=parent)
            return False
        what = "the whole save folder" if slot is None else f"Save {slot} only"
        lines = ([f"Replace: {path}" for path in plan.replace] + [f"Add: {path}" for path in plan.add]
                 + [f"Remove: {path}" for path in plan.remove])
        shown = "\n".join(lines[:20])
        if len(lines) > 20:
            shown += f"\n... and {len(lines) - 20} more"
        if not messagebox.askyesno(
            "Restore Saves",
            f"Restore {what} of {folder.name} from the backup of {info.label}?\n\n"
            f"{len(plan.replace)} file(s) will be replaced, {len(plan.add)} added and {len(plan.remove)} removed:"
            f"\n\n{shown}\n\nYour saves as they are now are backed up first, so this can be undone.",
            parent=parent,
        ):
            return False
        try:
            result = self._run_with_wait("Restoring saves…",
                                         lambda: save_backup.restore_backup(folder, info.path, slot))
        except (save_backup.BackupError, OSError) as exc:
            self.status_var.set("Restore Saves: the restore did not complete.")
            messagebox.showerror("Restore Saves", str(exc), parent=parent)
            return False
        undo = (f"\n\nYour saves from before the restore are in:\n{result.before_restore.backup_folder}"
                if result.before_restore else "")
        self.status_var.set(f"Restore Saves: {folder.name} restored from {info.label}.")
        messagebox.showinfo(
            "Restore Saves",
            f"Restored {what} from the backup of {info.label}: every file was checked against the backup.{undo}",
            parent=parent)
        return True

    # ------------------------------------------------------------------ Rename Family

    def rename_family(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then type the new name (the Virtual Villagers patcher's Rename Tribe).

        The family list is read from the saves and is only for choosing; the counter and every refusal come from
        vf1_rename_family. The rename itself runs off the main thread."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror("Rename Family", "Windows did not report where your Documents folder is, so the "
                                 "save folders cannot be found.")
            return None
        folders = [folder for folder in folders if any(s.name is not None for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Rename Family",
                f"No modded family saves were found in {documents / 'LDW'}.\n\nStart a family in the modded game "
                "first; it makes its save folder then.")
            return None
        return self._show_rename_dialog(folders)

    def _show_rename_dialog(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Rename Family")
        ttk.Label(
            frame,
            text=("Changes the family's name inside its save. The game must be closed: it saves by itself every 10 minutes and when you quit it, "
                  "which would put the old name back. The save folder is backed up first, into <save folder>\\Backups"
                  "\\Backup <date and time> (before rename), and the family's Family History log gets one line "
                  "noting the new name."),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        name_var = tk.StringVar()
        counter_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": []}

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="New name:").grid(row=3, column=0, sticky="w", pady=(8, 0))
        name_entry = ttk.Entry(frame, textvariable=name_var, width=36)
        name_entry.grid(row=3, column=1, sticky="w", pady=(8, 0))
        counter = ttk.Label(frame, textvariable=counter_var)
        counter.grid(row=3, column=2, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=3, sticky="w", pady=(12, 0))
        rename_button = ttk.Button(buttons, text="Rename")
        rename_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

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
            problem = None
            if folder() is None:
                problem = "No save folder was found for this game."
            elif info is None:
                problem = "Choose a family."
            elif info.problem:
                problem = info.problem
            elif name:
                problem = rename_family.name_problem(name)
                if problem is None and name == info.name:
                    problem = "That is already this family's name."
            problem_var.set(problem or "")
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
                messagebox.showerror("Rename Family", problem, parent=dialog)
                return
            if not messagebox.askyesno(
                    "Rename Family",
                    f"Rename \"{info.name or '(no name)'}\" (Save {info.slot}) in {where.name} to \"{new_name}\"?\n\n"
                    "The save folder is backed up first.", parent=dialog):
                return
            try:
                result = self._run_with_wait(
                    "Renaming the family…\n\nThe save folder is backed up first.",
                    lambda: rename_family.rename_family(where, info.slot, new_name))
            except (rename_family.RenameError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Rename Family: nothing was renamed.")
                messagebox.showerror("Rename Family", str(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Rename Family: {result.old_name or '(no name)'} is now {result.new_name}.")
            messagebox.showinfo(
                "Rename Family",
                f"\"{result.old_name or '(no name)'}\" is now \"{result.new_name}\" (Save {result.slot}, "
                f"{where.name}).\n\n{len(result.changed)} save file(s) changed and read back; {len(result.notes)} "
                f"log(s) noted the rename."
                + (f" {len(result.rematched)} Children file(s) matched to the renamed save." if result.rematched else "")
                + f"\n\nBackup: {result.backup.backup_folder}",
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
        title = "Repair Saves & Logs" if repair else "Check Saves & Logs"
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(title, "Windows did not report where your Documents folder is, so the save folders "
                                 "cannot be found.")
            return None
        # any family with a save file, even one this tool cannot read: Check reports what is wrong with it
        folders = [folder for folder in folders
                   if any(_has_save(folder, s) for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                title,
                f"No modded family saves were found in {documents / 'LDW'}.\n\nStart a family in the modded game "
                "first; it makes its save folder then.")
            return None
        return self._show_log_tool_dialog(folders, repair)

    def _show_log_tool_dialog(self, folders: list[Path], repair: bool) -> tk.Toplevel:
        title = "Repair Saves & Logs" if repair else "Check Saves & Logs"
        dialog, frame = self._scrolling_dialog(title)
        if repair:
            intro = ("Puts right what is confirmed wrong in a family's save and the patcher's files for it, where that "
                     "can be done safely: you tick what to repair. The game must be closed. The save folder is backed "
                     "up first, into <save folder>\\Backups\\Backup <date and time> (before repair).")
        else:
            intro = ("Checks every log and data file the patcher keeps for one family against its save, and shows what "
                     "agrees and what does not. It only reads: nothing is changed, so the game may be running.")
        ttk.Label(frame, text=intro, wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w",
                                                                         pady=(0, 10))
        folder_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": []}
        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
        go_button = ttk.Button(buttons, text="Repair Saves & Logs..." if repair else "Check")
        go_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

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
                problem = "No save folder was found for this game."
            elif chosen() is None:
                problem = "Choose a family."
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
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    def _check_logs_changed(self) -> None:
        """The "Check logs automatically" box: remembered, and written into the game the next time it is patched."""
        on = bool(self.check_logs_var.get())
        self.status_var.set(CHECK_LOGS_ON_STATUS if on else CHECK_LOGS_OFF_STATUS)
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
            result = self._run_with_wait("Checking the logs…\n\nNothing is changed.",
                                         lambda: log_tools.check(folder, info.slot))
        except (log_tools.LogToolError, OSError) as exc:
            self._regrab(parent)
            self.status_var.set("Check Saves & Logs: the logs could not be checked.")
            messagebox.showerror("Check Saves & Logs", str(exc), parent=parent)
            return None
        self._regrab(parent)
        self.status_var.set(f"Check Saves & Logs: {_who(info)}: {result.summary}")
        return self._show_log_report(parent, folder, info, result)

    def _show_log_report(self, parent: tk.Toplevel, folder: Path, info, result) -> tk.Toplevel:
        """The checker's report, in a scrollable read-only window."""
        window = tk.Toplevel(parent)
        window.title(f"Check Saves & Logs - {_who(info)} (Save {info.slot})")
        window.transient(parent)
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"{folder.name}\n{_who(info)}: {result.summary}", font=("Segoe UI", 10, "bold"),
                  wraplength=760, justify="left").pack(anchor="w")
        ttk.Label(
            frame,
            text=("OK: agrees with the save.  WRONG: confirmed wrong (\"repairable\" says whether Repair Saves & Logs "
                  "can put it right).  NOTE: a difference that is not proof of an error, or something left as it is on "
                  "purpose.  UNCHECKED: nothing to check it against, or it could not be read."),
            wraplength=760, justify="left",
        ).pack(anchor="w", pady=(4, 8))
        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)
        text = tk.Text(body, wrap="word", width=110, height=30)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure("WRONG", foreground="#a01010")
        text.tag_configure("file", font=("Segoe UI", 9, "bold"))
        for line in result.text.splitlines():
            verdict = line.split(None, 1)[0] if line.strip() else ""
            tag = "file" if line.startswith("== ") else ("WRONG" if verdict == "WRONG" else ())
            text.insert("end", line + "\n", tag)
        text.insert("end", f"\n{result.summary}\n", "file")
        text.configure(state="disabled")

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        ttk.Button(frame, text="Close", command=close).pack(anchor="e", pady=(8, 0))
        window._vf1_text = text  # type: ignore[attr-defined]
        window._vf1_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        self._hold(window)
        return window

    def _repair_logs(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel | None:
        """Repair one family's saves and logs, with the game closed: the checklist the player ticks."""
        exe = save_backup.game_exe_name(folder)
        if save_backup.running_game_count(folder):
            messagebox.showerror(
                "Repair Saves & Logs",
                f"{exe} is running.\n\nQuit the game first (from its own menu), then choose Repair Saves & Logs again. "
                "Repair Saves & Logs never pauses or closes a game. Nothing was changed.", parent=parent)
            return None
        try:
            result = self._run_with_wait("Checking the logs…\n\nNothing is changed yet.",
                                         lambda: log_tools.check(folder, info.slot))
        except (log_tools.LogToolError, OSError) as exc:
            self._regrab(parent)
            self.status_var.set("Repair Saves & Logs: the logs could not be checked; nothing was changed.")
            messagebox.showerror("Repair Saves & Logs", str(exc), parent=parent)
            return None
        self._regrab(parent)
        if not result.repairs:
            self.status_var.set(f"Repair Saves & Logs: {_who(info)}: nothing to repair.")
        # The checklist always opens, as the Virtual Villagers patcher's does: it also holds Backups... and Game
        # speed..., and every kind is a row (one with nothing to do is shown disabled, with a gray note).
        return self._show_repair_checklist(parent, folder, info, result)

    def _repair_list_dialog(self, parent: tk.Toplevel, title: str, lines: list[str]) -> tk.Toplevel:
        """A checklist row's whole list (the Virtual Villagers patcher's "Show the list..." window,
        _history_list_dialog): every line, in a scrolled read-only text, with Close."""
        window = tk.Toplevel(parent)
        window.title(f"Repair Saves & Logs: {title}")
        window.transient(parent)
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"{title} ({len(lines)}):", wraplength=760, justify="left").pack(anchor="w", pady=(0, 8))
        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)
        text = tk.Text(body, wrap="word", width=110, height=30)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        ttk.Button(frame, text="Close", command=close).pack(anchor="w", pady=(8, 0))
        window._vf1_text = text  # type: ignore[attr-defined]
        window._vf1_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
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

    def _show_repair_checklist(self, parent: tk.Toplevel, folder: Path, info, result) -> tk.Toplevel:
        window, frame = self._scrolling_dialog("Repair Saves & Logs")
        window.transient(parent)
        ttk.Label(frame, text=f"{folder.name}\n{_who(info)}: {result.summary}", font=("Segoe UI", 10, "bold"),
                  wraplength=640, justify="left").pack(anchor="w")
        ttk.Label(frame, text=("Tick what to repair. The save folder is backed up first, into <save folder>\\Backups\\"
                               "Backup <date and time> (before repair); if anything fails, every file is put back."),
                  wraplength=640, justify="left").pack(anchor="w", pady=(4, 8))
        ticks: list[tuple[str, tk.BooleanVar]] = []
        shown_rows: list[tuple[str, ttk.Checkbutton]] = []
        lists: dict[str, object] = {}
        # The repairs of what is wrong; then what older records lack (the Virtual Villagers patcher's retroactive
        # additions), each kind ticked or not as its own default says (vf1_log_tools.KINDS). Every kind is a row: one
        # with nothing to do is disabled, with a gray note saying why (the Virtual Villagers patcher's checklist).
        heading = False
        for row in sorted(result.rows, key=lambda r: r.addition):
            if row.addition and not heading:
                heading = True
                ttk.Label(frame, text="Add what older records lack:", font=("Segoe UI", 9, "bold")).pack(
                    anchor="w", pady=(12, 0))
            fix = row.fix
            var = tk.BooleanVar(master=window, value=fix is not None and fix.default)
            line = ttk.Frame(frame)
            line.pack(anchor="w", pady=(6, 0))
            tick = ttk.Checkbutton(line, text=row.text, variable=var)
            tick.pack(side="left")
            shown_rows.append((row.id, tick))
            if row.id == "tree_last_names":
                # Choose... (the Virtual Villagers patcher's "Give villagers last names" row): the Last Names
                # window at this family, to choose each one's last name -- there even when nobody lacks one.
                choose_names = lambda: self._repair_last_names(window, folder, info)  # noqa: E731
                ttk.Button(line, text="Choose…", command=choose_names).pack(side="left", padx=(8, 0))
                window._vf1_choose_names = choose_names  # type: ignore[attr-defined]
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
                preview.append(f"... and {len(fix.lines) - PREVIEW_LINES} more")
                show = (lambda title=fix.title, all_lines=list(fix.lines):
                        self._repair_list_dialog(window, title, all_lines))
                lists[fix.id] = show
                ttk.Button(line, text="Show the list…", command=show).pack(side="left", padx=(8, 0))
            ttk.Label(frame, text="\n".join(preview), wraplength=620, justify="left",
                      foreground=GRAY_NOTE).pack(anchor="w", padx=(22, 0))
        # This folder's backups and what each one holds (the Virtual Villagers patcher's Backups... row), read-only.
        backups_row = ttk.Frame(frame)
        backups_row.pack(anchor="w", pady=(12, 0))

        def backups() -> tk.Toplevel | None:
            import vf1_backup_details_window
            return vf1_backup_details_window.show_backup_details(window, self._save_folders()[1], folder)

        ttk.Button(backups_row, text="Backups…", command=backups).pack(side="left")
        ttk.Label(backups_row, text="See every backup of this save folder: family members, generation, money, food, "
                                    "game speed, last saved and last played").pack(side="left", padx=(8, 0))
        # The family's game speed (the Game Speed window, at this family).
        speed_row = ttk.Frame(frame)
        speed_row.pack(anchor="w", pady=(4, 0))
        speed_now = next((s.state.label for s in game_speed.read_slots(folder)
                          if s.slot == info.slot and s.state is not None and not s.problem), None)
        speed = lambda: self._repair_game_speed(window, folder, info)  # noqa: E731
        ttk.Button(speed_row, text="Game speed…", command=speed).pack(side="left")
        ttk.Label(speed_row, text="Set this family's game speed in its save: Paused or Normal"
                                  + (f" (now {speed_now})" if speed_now else "")).pack(side="left", padx=(8, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(14, 0))

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        def start() -> None:
            ids = [fix_id for fix_id, var in ticks if var.get()]
            if not ids:
                messagebox.showinfo("Repair Saves & Logs", "Tick at least one thing to repair.", parent=window)
                return
            try:
                done = self._run_with_wait("Repairing…\n\nThe save folder is backed up first.",
                                           lambda: log_tools.repair(folder, info.slot, ids))
            except (log_tools.LogToolError, save_backup.BackupError, OSError) as exc:
                self._regrab(window)
                self.status_var.set("Repair Saves & Logs: nothing was repaired.")
                messagebox.showerror("Repair Saves & Logs", str(exc), parent=window)
                return
            self.status_var.set(f"Repair Saves & Logs: {_who(info)}: {len(done.done)} repair(s) done.")
            close()
            messagebox.showinfo("Repair Saves & Logs", log_tools.describe(done), parent=parent)

        ttk.Button(buttons, text="Repair", command=start).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=close).pack(side="left", padx=(8, 0))
        window._vf1_rows = shown_rows  # type: ignore[attr-defined]
        window._vf1_lists = lists  # type: ignore[attr-defined]
        window._vf1_backups = backups  # type: ignore[attr-defined]
        window._vf1_speed = speed  # type: ignore[attr-defined]
        window._vf1_ticks = ticks  # type: ignore[attr-defined]
        window._vf1_start = start  # type: ignore[attr-defined]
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
            messagebox.showerror("Last Names", "Windows did not report where your Documents folder is, so the save "
                                 "folders cannot be found.")
            return None
        folders = [folder for folder in folders if any(s.name is not None for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Last Names",
                f"No modded family saves were found in {documents / 'LDW'}.\n\nStart a family in the modded game "
                "first; it makes its save folder then.")
            return None
        return self._show_last_names_dialog(folders)

    def _show_last_names_dialog(self, folders: list[Path]) -> tk.Toplevel:
        import dataclasses
        import random as _random
        import vf1_genealogy as genealogy
        import vf1_tree_last_names as tree_names
        dialog, frame = self._scrolling_dialog("Last Names")
        ttk.Label(
            frame,
            text=("Family Members Have Last Names: the family's rule for its babies' last names, each person's own rule "
                  "for their children (it always wins over the family's), and the last name of everyone in the family "
                  "tree, living and dead. A baby takes its last name by the rule; the founder takes the family's name; "
                  "an adopted child takes the family's last name; a married-in spouse arrives with a random one from "
                  "the list. Set one person's last name and the boxes of their children and grandchildren fill in by "
                  "the rules (a box you typed yourself is never changed). Random last names and By generation fill "
                  "many boxes at once. The changed names show in red bold; nothing is written until you press Save. "
                  "Changing a last name renames that person in the save, in every log and in the family tree. The game "
                  "must be closed for a rename: the save folder is backed up first, into <save folder>\\Backups\\Backup "
                  "<date and time> (before last names)."),
            wraplength=640, justify="left",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        rule_var = tk.StringVar()
        problem_var = tk.StringVar()
        unfit_var = tk.StringVar()
        state: dict = {"slots": [], "rows": [], "tree": None, "living": set(), "vars": {}, "labels": {}, "marks": {},
                       "typed": set(), "pinned": set(), "held": set(), "unfit": {}, "how": None, "random": None}
        filling = [False]
        rule_labels = list(last_names.FAMILY_RULES.values())
        own_labels = list(last_names.OWN_RULES.values())
        normal_font = tkfont.nametofont("TkDefaultFont")
        bold_font = normal_font.copy()
        bold_font.configure(weight="bold")
        dialog._vf1_bold_font = bold_font  # type: ignore[attr-defined]   # kept: a dropped font is deleted

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=3, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_list = tk.Listbox(frame, height=5, width=60, exportselection=False)
        slot_list.grid(row=2, column=1, columnspan=3, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="Last names come from:").grid(row=3, column=0, sticky="w", pady=(8, 0))
        rule_box = ttk.Combobox(frame, textvariable=rule_var, values=rule_labels, state="readonly", width=34)
        rule_box.grid(row=3, column=1, columnspan=3, sticky="w", pady=(8, 0))
        people = ttk.LabelFrame(frame, text="Everyone in the family tree", padding=8)
        people.grid(row=4, column=0, columnspan=4, sticky="we", pady=(10, 0))
        ttk.Label(frame, textvariable=unfit_var, foreground="#a01010", wraplength=640, justify="left").grid(
            row=5, column=0, columnspan=4, sticky="w", pady=(4, 0))
        by_generation = ttk.LabelFrame(frame, text="By generation", padding=8)
        by_generation.grid(row=6, column=0, columnspan=4, sticky="we", pady=(10, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=640, justify="left").grid(
            row=7, column=0, columnspan=4, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=8, column=0, columnspan=4, sticky="w", pady=(12, 0))
        random_button = ttk.Button(buttons, text="Random last names…")
        random_button.pack(side="left")
        save_button = ttk.Button(buttons, text="Save")
        save_button.pack(side="left", padx=(16, 0))
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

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
            return next((k for k, v in last_names.FAMILY_RULES.items() if v == rule_var.get()), None)

        def own_of(own_var) -> str:
            return next((k for k, v in last_names.OWN_RULES.items() if v == own_var.get()), "")

        def tree_now():
            """The family tree with the rules as the window shows them (the pending family and own rules)."""
            tree = state["tree"]
            rec = last_names.Record(rule_key() or tree.record.rule, dict(tree.record.own), list(tree.record.used),
                                    list(tree.record.other))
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
            own rules or the family's (the owner, 2026-12-07: "if i set one last name. everyone else's autofills").
            A box the player typed, or set with Random or By generation, is never changed."""
            tree = state["tree"]
            if tree is None:
                return
            sources = set(sources)
            targets: set = set()
            for pid in sources:
                targets.update(tree.descendants(pid))
            targets -= sources | state["typed"] | state["pinned"] | state["held"]
            if not targets:
                return
            found = tree_names.assign(tree_now(), targets, boxes=boxes(), mode="rule")
            for pid in targets:
                state["unfit"].pop(pid, None)
            state["unfit"].update(found.unfit)
            fill(found.lasts)

        def typed(pid: int) -> None:
            if filling[0]:
                return
            state["typed"].add(pid)
            state["unfit"].pop(pid, None)
            autofill([pid])
            refresh_check()

        def refresh_check(*_args) -> None:
            problem = None
            tree = state["tree"]
            if folder() is None:
                problem = "No save folder was found for this game."
            elif chosen_slot() is None:
                problem = "Choose a family."
            elif tree is not None:
                renames, _own, _who = wanted()
                for key, news in renames.items():
                    if len(news) > 1:
                        problem = (f"{key[0]}: two people of this name and look would get different last names, so "
                                   "they cannot be told apart in the logs.")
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
            if tree is None:
                unfit_var.set("")
                return
            saved_own = tree.record.own
            for person, _last_var, own_var, _known in state["rows"]:
                changed = box_of(person.pid) != tree.last_now(person) and not tree.problem(person)
                if own_var is not None and own_of(own_var) != saved_own.get(person.key, ""):
                    changed = True
                label = state["labels"][person.pid]
                label.configure(font=bold_font if changed else normal_font, foreground="#c00000" if changed else "")
                why = tree.problem(person) or state["unfit"].get(person.pid, "")
                if not why and changed:
                    why = last_names.name_problem(tree.new_name(person, box_of(person.pid))) or ""
                state["marks"][person.pid].set(why)
            left = [f"{tree.by_id[pid].name.rstrip(' ')}: {why}" for pid, why in state["unfit"].items()
                    if pid in tree.by_id]
            unfit_var.set(("Left as they are (no last name could be given): " + "; ".join(left) + ".") if left else "")

        def load_people() -> None:
            for child in people.winfo_children():
                child.destroy()
            state.update(rows=[], tree=None, vars={}, labels={}, marks={}, typed=set(), pinned=set(), held=set(),
                         unfit={}, how=None)
            info, where = chosen_slot(), folder()
            if info is None or where is None or info.problem:
                load_generations()
                refresh_check()
                return
            try:
                rec = last_names.read(where, info.slot)
            except last_names.RecordError as exc:
                problem_var.set(str(exc))
                rec = last_names.Record()
            rule_var.set(last_names.FAMILY_RULES[rec.family_rule])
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
            known = tuple(tree.known)
            for column, heading in enumerate(("Family member (age, generation)", "Last name (pick or type)",
                                              "Their children's last names")):
                ttk.Label(people, text=heading, font=("Segoe UI", 9, "bold")).grid(row=0, column=column, sticky="w",
                                                                                 padx=(0, 10))
            for row, person in enumerate(tree.people, start=1):
                label = ttk.Label(people, text=person.label(), wraplength=260, justify="left")
                label.grid(row=row, column=0, sticky="w", padx=(0, 10), pady=1)
                last_var = tk.StringVar(value=tree.last_now(person))
                box = ttk.Combobox(people, textvariable=last_var, values=list(last_names.POOL), width=22)
                if tree.problem(person):
                    box.configure(state="disabled")
                box.grid(row=row, column=1, sticky="w", padx=(0, 10), pady=1)
                own_var = None
                if person.key in state["living"]:
                    own_var = tk.StringVar(value=last_names.OWN_RULES.get(rec.own_rule(person.key) or "", own_labels[0]))
                    ttk.Combobox(people, textvariable=own_var, values=own_labels, state="readonly", width=30).grid(
                        row=row, column=2, sticky="w", pady=1)
                    own_var.trace_add("write", refresh_check)
                mark = tk.StringVar()
                ttk.Label(people, textvariable=mark, foreground="#a01010", wraplength=240, justify="left").grid(
                    row=row, column=3, sticky="w", padx=(8, 0))
                last_var.trace_add("write", lambda *_a, pid=person.pid: typed(pid))
                state["vars"][person.pid] = last_var
                state["labels"][person.pid] = label
                state["marks"][person.pid] = mark
                state["rows"].append((person, last_var, own_var, known))
            if not tree.people:
                ttk.Label(people, text="Nobody of this family is known.").grid(row=1, column=0, columnspan=3,
                                                                              sticky="w")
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
            return [n for n in last_names.POOL if tree.fits(person, n)]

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
                        state["unfit"][person.pid] = problem or (f"{person.name.rstrip(' ')} {last} does not fit, "
                                                                 "even as a long name")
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
            names = [n for n in last_names.POOL if all(state["tree"].fits(p, n) for p in group
                                                         if not state["tree"].problem(p))] or list(last_names.POOL)
            whole_var.set(_random.SystemRandom().choice(names))
            set_generation()

        def random_one(person) -> None:
            names = [n for n in fitting_names(person) if n != box_of(person.pid)] or fitting_names(person)
            if names:
                set_people([(person, _random.SystemRandom().choice(names))])
            else:
                state["unfit"][person.pid] = "no last name from the list fits, even as a long name"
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
                box = ttk.Combobox(holder, textvariable=state["vars"][person.pid], values=list(last_names.POOL),
                                   width=22)
                if tree.problem(person):
                    box.configure(state="disabled")
                box.grid(row=row, column=1, sticky="w", padx=(0, 6), pady=1)
                button = ttk.Button(holder, text="Random", command=lambda p=person: random_one(p))
                if tree.problem(person):
                    button.configure(state="disabled")
                button.grid(row=row, column=2, sticky="w", pady=1)
                generation_state["rows"].append((person, button))

        def load_generations() -> None:
            for child in by_generation.winfo_children():
                child.destroy()
            generation_state["frame"] = None
            there = generations_there()
            ttk.Label(by_generation, text="Generation:").grid(row=0, column=0, sticky="w")
            values = [str(n) for n in range(1, tree_names.MAX_GENERATION + 1)]
            pick = ttk.Combobox(by_generation, textvariable=generation_var, values=values, state="readonly", width=5)
            pick.grid(row=0, column=1, sticky="w", padx=(6, 12))
            ttk.Label(by_generation, text=(f"(generations 1 to {there[-1]} are in this family; 1 is the founders)"
                                           if there else "(nobody is known)")).grid(row=0, column=2, columnspan=3,
                                                                                    sticky="w")
            ttk.Label(by_generation, text="Set for the whole generation:").grid(row=1, column=0, columnspan=2,
                                                                               sticky="w", pady=(6, 0))
            ttk.Combobox(by_generation, textvariable=whole_var, values=list(last_names.POOL), width=22).grid(
                row=1, column=2, sticky="w", padx=(0, 6), pady=(6, 0))
            ttk.Button(by_generation, text="Set", command=set_generation).grid(row=1, column=3, sticky="w",
                                                                               pady=(6, 0))
            ttk.Button(by_generation, text="Random", command=random_generation).grid(row=1, column=4, sticky="w",
                                                                                     padx=(6, 0), pady=(6, 0))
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
            saved = {k: set(state[k]) for k in ("typed", "pinned", "held")}
            saved_unfit = dict(state["unfit"])
            remembered = state["random"] or {"who": "missing", "families": True, "seed": tree_names.random_seed()}
            sub = tk.Toplevel(dialog)
            sub.title("Random last names")
            sub.transient(dialog)
            sub_frame = scrollable_frame(sub, padding=12)
            who_var = tk.StringVar(value=remembered["who"])
            families_var = tk.StringVar(value="family" if remembered["families"] else "each")
            seed_var = tk.StringVar(value=str(remembered["seed"]))
            summary = tk.StringVar()
            ttk.Label(sub_frame, wraplength=520, justify="left",
                      text="Random last names, drawn from the list, for everyone in the family tree, living and dead. "
                           "The names show in the Last Names window behind this one in red bold; change any of them, "
                           "or press Reroll for others. Nothing is written until you press Save in the Last Names "
                           "window.").pack(anchor="w")
            who_box = ttk.LabelFrame(sub_frame, text="Who", padding=8)
            who_box.pack(fill="x", pady=(8, 0))
            ttk.Radiobutton(who_box, text="Only those who have no last name", variable=who_var,
                            value="missing").pack(anchor="w")
            ttk.Radiobutton(who_box, text="Everyone (replaces the last names they have now)", variable=who_var,
                            value="everyone").pack(anchor="w")
            family_box = ttk.LabelFrame(sub_frame, text="Families", padding=8)
            family_box.pack(fill="x", pady=(8, 0))
            ttk.Radiobutton(family_box, text="Fully random per person", variable=families_var,
                            value="each").pack(anchor="w")
            ttk.Radiobutton(family_box, text="Each family shares one random name (founders and married-in spouses get "
                            "one from the list; children follow their parents by the family's rules)",
                            variable=families_var, value="family").pack(anchor="w")
            seed_row = ttk.Frame(sub_frame)
            seed_row.pack(anchor="w", pady=(8, 0))
            ttk.Label(seed_row, text="Seed:").pack(side="left")
            ttk.Entry(seed_row, textvariable=seed_var, width=10).pack(side="left", padx=(6, 0))
            ttk.Label(sub_frame, textvariable=summary, wraplength=520, justify="left").pack(anchor="w", pady=(8, 0))

            def restore() -> None:
                fill(snapshot)
                for k in ("typed", "pinned", "held"):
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
                    summary.set("The seed is a whole number.")
                    refresh_check()
                    return
                targets = tree_names.random_targets(tree, who_var.get(), snapshot)
                found = tree_names.assign(tree_now(), targets, boxes=snapshot, mode="random",
                                          families=families_var.get() == "family", seed=seed)
                changed = {pid: last for pid, last in found.lasts.items() if last != snapshot.get(pid, "")}
                fill(changed)
                state["pinned"].update(changed)
                state["held"].update(pid for pid in state["vars"] if pid not in state["pinned"]
                                     and pid not in state["typed"])
                for pid in targets:
                    state["unfit"].pop(pid, None)
                state["unfit"].update(found.unfit)
                text = f"{len(changed)} people get a new last name."
                if found.unfit:
                    text += (f" {len(found.unfit)} cannot be given one and are left as they are: "
                             + "; ".join(f"{tree.by_id[pid].name.rstrip(' ')} ({why})"
                                         for pid, why in found.unfit.items()) + ".")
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
                        "Random last names",
                        f"This changes the last name of {len(replaced)} people who have one now, so the whole "
                        "family's names change: in the save, in every log and in the family tree. A backup of the "
                        "save folder is made first, and nothing is written until you press Save in the Last Names "
                        "window.\n\nReplace their last names?", icon="warning", parent=sub):
                    return
                asked = [p for p in changed_now if p.pid in earlier and not snapshot.get(p.pid)]
                if asked:
                    lines = "\n".join(f"{p.label()}: an earlier record calls them {' or '.join(earlier[p.pid])}"
                                      for p in asked)
                    answer = messagebox.askyesnocancel(
                        "Random last names",
                        f"Earlier records give these people a last name:\n\n{lines}\n\n"
                        "Yes: give them the random names anyway.\nNo: leave them as they are (no change).\n"
                        "Cancel: go back.", icon="warning", parent=sub)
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
            ttk.Button(row, text="Reroll", command=reroll).pack(side="left")
            ttk.Button(row, text="Use these", command=apply_it).pack(side="left", padx=(16, 0))
            ttk.Button(row, text="Cancel", command=cancel).pack(side="left", padx=8)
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
                more = ("\n\nLeft as they are (no last name could be given):\n" + "\n".join(left)) if left else ""
                if not messagebox.askyesno(
                        "Last Names",
                        f"Rename these members of \"{info.name}\" (Save {info.slot}) in the save, in every log and in "
                        f"the family tree?\n\n{lines}{more}\n\nThe save folder is backed up first.", parent=dialog):
                    return
            how = state["how"]
            try:
                result = self._run_with_wait(
                    "Giving the last names…\n\nThe save folder is backed up first.",
                    lambda: last_names.give_last_names(where, info.slot, renames, rule, own, everyone=everyone,
                                                       how=how))
            except (last_names.LastNamesError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Last Names: nothing was changed.")
                messagebox.showerror("Last Names", str(exc), parent=dialog)
                load_people()
                return
            self.status_var.set(f"Last Names: Save {info.slot} saved.")
            message = f"The last-name rules of \"{info.name}\" (Save {info.slot}) are saved."
            if result.renamed:
                message += (f"\n\n{len(result.renamed)} family member(s) renamed; {len(result.changed)} file(s) changed "
                            f"and read back.\n\nBackup: {result.backup.backup_folder}")
            messagebox.showinfo("Last Names", message, parent=dialog)
            load_people()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            load_people()

        save_button.configure(command=start)
        random_button.configure(command=random_dialog)
        rule_var.trace_add("write", refresh_check)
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
        dialog._vf1_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf1_unfit_var = unfit_var  # type: ignore[attr-defined]
        dialog._vf1_save_button = save_button  # type: ignore[attr-defined]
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
            messagebox.showerror("Copy Player Slot", "Windows did not report where your Documents folder is, so "
                                 "the save folders cannot be found.")
            return None
        folders = [folder for folder in folders if any(s.name is not None for s in copy_slot.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Copy Player Slot",
                f"No modded family saves were found in {documents / 'LDW'}.\n\nStart a family in the modded game "
                "first; it makes its save folder then.")
            return None
        return self._show_copy_dialog(folders)

    def _copy_prompt(self, parent: tk.Misc, text: str, title: str = "Copy Player Slot") -> tk.Toplevel:
        """The Yes / No question before a copy, held the Windows way. No is the default: it has the focus, and
        Return and Escape answer No (as the Virtual Villagers patcher's Move Files question); only a click on Yes
        (or Space on it) copies. The answer is in prompt._vf1_answer["yes"]."""
        prompt = tk.Toplevel(parent)
        prompt.title(title)
        prompt.transient(parent)
        prompt.resizable(False, False)
        answer = {"yes": False}
        frame = ttk.Frame(prompt, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=text, wraplength=480, justify="left").pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(14, 0))

        def finish(yes: bool) -> None:
            answer["yes"] = yes
            prompt.destroy()

        yes_button = ttk.Button(buttons, text="Yes", command=lambda: finish(True))
        yes_button.pack(side="left")
        no_button = ttk.Button(buttons, text="No", default="active", command=lambda: finish(False))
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
        frame = ttk.Frame(prompt, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=message, wraplength=640, justify="left").pack(anchor="w")
        box = ttk.Frame(frame)
        box.pack(fill="both", expand=True, pady=(8, 0))
        listing = tk.Text(box, width=96, height=16, wrap="none", font="TkDefaultFont")
        down = ttk.Scrollbar(box, orient="vertical", command=listing.yview)
        across = ttk.Scrollbar(box, orient="horizontal", command=listing.xview)
        listing.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        listing.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="we")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        listing.insert("1.0", "\n".join(lines))
        listing.configure(state="disabled")
        ttk.Label(frame, text=question).pack(anchor="w", pady=(8, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(12, 0))

        def finish(yes: bool) -> None:
            answer["yes"] = yes
            prompt.destroy()

        yes_button = ttk.Button(buttons, text="Yes", command=lambda: finish(True))
        yes_button.pack(side="left")
        no_button = ttk.Button(buttons, text="No", default="active", command=lambda: finish(False))
        no_button.pack(side="left", padx=(8, 0))
        for key in ("<Return>", "<KP_Enter>", "<Escape>"):
            prompt.bind(key, lambda _event: finish(False))
        prompt.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        prompt._vf1_answer = answer  # type: ignore[attr-defined]
        prompt._vf1_text = message  # type: ignore[attr-defined]
        prompt._vf1_lines = list(lines)  # type: ignore[attr-defined]
        prompt._vf1_yes = yes_button  # type: ignore[attr-defined]
        prompt._vf1_no = no_button  # type: ignore[attr-defined]
        self._hold(prompt, focus=no_button)
        return prompt

    def _ask_preview(self, parent: tk.Misc, title: str, message: str, lines: list[str], question: str) -> bool:
        """Ask under the list of every file (see _preview_prompt); True only when the player clicked Yes."""
        prompt = self._preview_prompt(parent, title, message, lines, question)
        prompt.wait_window()
        return bool(prompt._vf1_answer["yes"])  # type: ignore[attr-defined]

    def _show_copy_dialog(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Copy Player Slot")
        ttk.Label(
            frame,
            text=("Copies a family into another save slot under a new name, with everything the patcher keeps for "
                  "it (its Family History log, Family Tree files, Children, Outfits and Slot files). The family you "
                  "copy is not changed. The game must be closed: it saves by itself every 10 minutes and when you "
                  "quit it, which would write over the new slot. The save folder is backed up first, into <save "
                  "folder>\\Backups\\Backup <date and time> (before copy). A slot with no save file is empty, as the "
                  "game sees it. Copying into a slot that holds a family replaces that family (you are asked first); "
                  "its files are kept in Backups\\Replaced by copy <date>.\n\n"
                  "Move instead takes the family itself, keeping its name, to the other slot with everything tied to "
                  "its slot -- its save and the game's older copies of it, its Family History log, Family Tree files, "
                  "Children, Outfits, Names and Slot files -- and leaves its slot empty. You see every file before "
                  "saying Yes; the folder is backed up first (\"before move\").\n\n"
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

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Do:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        modes = ttk.Frame(frame)
        modes.grid(row=2, column=1, columnspan=2, sticky="w", pady=(4, 2))
        for value, words in (("copy", "Copy (a second family, under a new name)"),
                             ("move", "Move (the same family and all its files; its slot is left empty)"),
                             ("delete", "Delete (every file of the slot to the Recycle Bin; pictures stay)")):
            ttk.Radiobutton(modes, text=words, value=value, variable=mode_var).pack(anchor="w")
        from_label = ttk.Label(frame, text="Copy family:")
        from_label.grid(row=3, column=0, sticky="nw", pady=(4, 0))
        source_box, source_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        source_box.grid(row=3, column=1, columnspan=2, sticky="we", pady=(4, 2))
        to_label = ttk.Label(frame, text="Into slot:")
        to_label.grid(row=4, column=0, sticky="nw", pady=(4, 0))
        target_box, target_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        target_box.grid(row=4, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="New name:").grid(row=5, column=0, sticky="w", pady=(8, 0))
        name_entry = ttk.Entry(frame, textvariable=name_var, width=36)
        name_entry.grid(row=5, column=1, sticky="w", pady=(8, 0))
        counter = ttk.Label(frame, textvariable=counter_var)
        counter.grid(row=5, column=2, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=7, column=0, columnspan=3, sticky="w", pady=(12, 0))
        copy_button = ttk.Button(buttons, text="Copy")
        copy_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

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
            from_label.configure(text={"copy": "Copy family:", "move": "Move family:", "delete": "Delete slot:"}[how])
            to_label.configure(text="" if how == "delete" else "Into slot:")
            target_list.configure(state="disabled" if how == "delete" else "normal")
            name_entry.configure(state="normal" if how == "copy" else "disabled")
            copy_button.configure(text=how.capitalize())
            if how != "copy":
                counter_var.set("(the family keeps its name)" if how == "move" else "")
                counter.configure(foreground="")
                problem = None
                if folder() is None:
                    problem = "No save folder was found for this game."
                elif how == "delete":
                    if chosen(source_list, "deletable") is None:
                        problem = ("No slot of this save folder has any file to delete." if not state["deletable"]
                                   else "Choose a slot to delete.")
                else:
                    source, target = chosen(source_list, "families"), chosen(target_list, "targets")
                    if source is None:
                        problem = "Choose a family to move."
                    elif source.problem:
                        problem = source.problem
                    elif target is None:
                        problem = "Choose a slot to move to."
                    elif target.slot == source.slot:
                        problem = "Choose another slot to move to: a family cannot be moved onto itself."
                problem_var.set(problem or "")
                copy_button.configure(state="normal" if problem is None else "disabled")
                return
            counter_var.set(rename_family.room_text(name))
            counter.configure(foreground="#a01010" if rename_family.room_used(name) > rename_family.MAX_LENGTH else "")
            source, target = chosen(source_list, "families"), chosen(target_list, "targets")
            problem = None
            if folder() is None:
                problem = "No save folder was found for this game."
            elif source is None:
                problem = "Choose a family to copy."
            elif source.problem:
                problem = source.problem
            elif target is None:
                problem = "Choose a slot to copy into."
            elif target.slot == source.slot:
                problem = "Choose another slot to copy into: a family cannot be copied onto itself."
            elif name:
                problem = rename_family.name_problem(name)
            problem_var.set(problem or "")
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
            title = move_slot.TITLE
            try:
                move_slot._refuse_if_running(where, save_backup.WindowsProcesses())
                plan = move_slot.plan_move(where, source.slot, target.slot)
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Move Player Slot: nothing was moved.")
                messagebox.showerror(title, str(exc), parent=dialog)
                load_slots()
                return
            if plan.overwritten is not None and not self._ask_slot(
                    dialog, title, move_replace_text(where, plan.name, source.slot, target.slot,
                                                     plan.overwritten or "(unreadable)")):
                self.status_var.set("Move Player Slot: nothing was moved.")
                return
            if not self._ask_preview(dialog, title, move_prompt_text(where, plan), move_preview_lines(plan),
                                     "Move it?"):
                self.status_var.set("Move Player Slot: nothing was moved.")
                return
            shown = plan.signature()
            try:
                result = self._run_with_wait(
                    "Moving the slot…\n\nThe save folder is backed up first.",
                    lambda: move_slot.move_slot(where, source.slot, target.slot, expected=shown))
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Move Player Slot: nothing was moved.")
                messagebox.showerror(title, str(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Move Player Slot: {result.name} moved from Save {result.source} to Save "
                                f"{result.target}.")
            aside = (f"\n\nWhat Save {result.target} held before is kept in {result.set_aside}."
                     if result.set_aside else "")
            messagebox.showinfo(
                title,
                f"\"{result.name}\" was moved from Save {result.source} to Save {result.target} ({where.name}), with "
                f"{len(result.moved)} file(s); {len(result.updated)} of them now name Save {result.target} inside. "
                f"Save {result.source} is empty. Every file was read back.{aside}\n\nBackup: "
                f"{result.backup.backup_folder}",
                parent=dialog)
            load_slots()

        def start_delete(slot: int, where: Path) -> None:
            """Delete (the Virtual Villagers patcher's confirm_and_delete): refused at once while the game runs; every
            file is listed first, then a second question names the family. Only Yes to both sends exactly what was
            listed to the Recycle Bin."""
            title = delete_slot.TITLE
            try:
                delete_slot._refuse_if_running(where, save_backup.WindowsProcesses())
                plan = delete_slot.plan_delete(where, slot)
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Delete Player Slot: nothing was deleted.")
                messagebox.showerror(title, str(exc), parent=dialog)
                load_slots()
                return
            delete_slot.warm_recycle_bin(where)      # the drive's Recycle Bin question, answered while the list is read
            if not self._ask_preview(dialog, title, delete_prompt_text(where, plan), plan.preview(), "Delete it?") \
                    or not self._ask_slot(dialog, title, delete_final_text(plan)):
                self.status_var.set("Delete Player Slot: nothing was deleted.")
                return
            shown = plan.signature()
            try:
                result = self._run_with_wait(
                    "Sending the slot's files to the Recycle Bin…",
                    lambda: delete_slot.delete_slot(where, slot, expected=shown))
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Delete Player Slot: nothing was deleted.")
                messagebox.showerror(title, str(exc), parent=dialog)
                load_slots()
                return
            notes = ("\n\n" + "\n".join(result.notes)) if result.notes else ""
            kept = f" {len(result.pictures)} picture(s) were kept." if result.pictures else ""
            if result.problem is None:
                self.status_var.set(f"Delete Player Slot: Save {result.slot} sent to the Recycle Bin.")
                messagebox.showinfo(
                    title,
                    f"Save {result.slot} ({result.name or 'no family'}) was deleted: {len(result.recycled)} file(s), "
                    f"from this save folder and {result.backups_touched} backup(s), are in the Recycle Bin, where "
                    f"they can be put back.{kept}{notes}", parent=dialog)
            else:
                self.status_var.set(f"Delete Player Slot: Save {result.slot} was only partly deleted.")
                left = "\n".join(f"  {p.relative_to(where)}" for p in result.not_recycled[:25])
                more = f"\n  ...and {len(result.not_recycled) - 25} more" if len(result.not_recycled) > 25 else ""
                messagebox.showerror(
                    title,
                    f"{result.problem} {len(result.recycled)} file(s) are in the Recycle Bin; "
                    f"{len(result.not_recycled)} are still here:\n\n{left}{more}{notes}", parent=dialog)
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
            if problem is not None:
                messagebox.showerror("Copy Player Slot", problem, parent=dialog)
                return
            replacing = not target.empty
            if not self._ask_copy(dialog, copy_prompt_text(source.name, source.slot, target.slot, new_name, where,
                                                           replacing, target.name)):
                return
            try:
                result = self._run_with_wait(
                    "Copying the family…\n\nThe save folder is backed up first.",
                    lambda: copy_slot.copy_slot(where, source.slot, target.slot, new_name, replace=replacing))
            except (copy_slot.CopyError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Copy Player Slot: nothing was copied.")
                messagebox.showerror("Copy Player Slot", str(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Copy Player Slot: {result.old_name or '(no name)'} was copied to Save "
                                f"{result.target} as {result.new_name}.")
            if result.replaced:
                cleared = (f" {result.replaced_name or 'The old family'}'s files were moved into "
                           f"{result.aside_folder}.")
            elif result.set_aside:
                cleared = f" What a deleted family left there was moved into {result.aside_folder}."
            else:
                cleared = ""
            messagebox.showinfo(
                "Copy Player Slot",
                f"\"{result.old_name or '(no name)'}\" (Save {result.source}) was copied to Save {result.target} as "
                f"\"{result.new_name}\" ({where.name}).\n\n{len(result.written)} file(s) written and read back.{cleared}"
                f"\n\nBackup: {result.backup.backup_folder}",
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

    # ------------------------------------------------------------------ Picture Maker

    def picture_maker(self):
        """The family drawn as the game draws them, saved as PNGs (patcher/vf1_picture_maker.py). It only reads
        the saves and the game folder.  The save folders are the Tools tab's (and the stock game's); the game
        folders the patcher's modded output and vanilla folders."""
        import vf1_picture_maker as picture_maker
        _documents, folders = self._save_folders()
        documents = save_backup.documents_folder()
        stock = documents / "LDW" / "Virtual Families" if documents is not None else None
        if stock is not None and stock.is_dir() and stock not in folders:
            folders.append(stock)
        games = [clean_path_text(var.get()) for var in (self.output_dir_var, self.game_dir_var)]
        window = picture_maker.open_window(
            self.root, save_folders=folders, game_folders=[Path(g) for g in games if g], hold=self._hold,
            show_help=lambda: self._show_how_to_use("picture_maker"))
        window.window.transient(self.root)
        return window

    # ------------------------------------------------------------------ Game Text

    def game_text(self):
        """Any text in the game's own fonts, drawn as the game draws it, saved as a PNG (patcher/vf1_game_text.py).
        It only reads the game folder: the patcher's modded output and vanilla folders are offered."""
        import vf1_game_text as game_text_window
        games = [clean_path_text(var.get()) for var in (self.output_dir_var, self.game_dir_var)]
        window = game_text_window.open_window(
            self.root, game_folders=[Path(g) for g in games if g], hold=self._hold,
            show_help=lambda: self._show_how_to_use("game_text"))
        window.window.transient(self.root)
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
            messagebox.showerror("Skin Tones", "Windows did not report where your Documents folder is, so the save "
                                 "folders cannot be found.")
            return None
        folders = [folder for folder in folders
                   if any(s.problem is None for s in rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Skin Tones",
                f"No modded family saves were found in {documents / 'LDW'}.\n\nStart a family in the modded game "
                "first; it makes its save folder then.")
            return None
        return self._show_skin_tones_dialog(folders)

    def _show_skin_tones_dialog(self, folders: list[Path]) -> tk.Toplevel:
        import random as _random
        import struct
        import vf1_genealogy as genealogy
        import vf1_tree_last_names as tree_names
        dialog, frame = self._scrolling_dialog("Skin Tones")
        ttk.Label(
            frame,
            text=(
                "Choose each family member's skin tone, the one the Skin Tones patch draws in the game: S1 Porcelain "
                "to S10 Ebony, or Default/Base Game (the game's own skin). By generation below sets the tones of "
                "everyone in the family tree, the dead too, a generation at a time or one by one; their "
                "children and grandchildren then follow by the inheritance rule. Changed tones show in red bold; "
                "nothing is written until you press Apply. The game must be closed: it writes the tones itself when "
                "it saves. The save folder is backed up first, into <save folder>\\Backups\\Backup <date and time> "
                "(before skin tones), and the family's Family History log notes each change."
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

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_list = tk.Listbox(frame, height=5, width=60, exportselection=False)
        slot_list.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="Skin tones:").grid(row=3, column=0, sticky="nw", pady=(8, 0))
        people = ttk.Frame(frame)
        people.grid(row=3, column=1, columnspan=2, sticky="we", pady=(8, 0))
        by_generation = ttk.LabelFrame(frame, text="By generation (everyone in the family tree)", padding=8)
        by_generation.grid(row=4, column=0, columnspan=3, sticky="we", pady=(10, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, columnspan=3, sticky="w", pady=(12, 0))
        apply_button = ttk.Button(buttons, text="Apply")
        apply_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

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
            family = state["family"]
            problem = None
            if folder() is None:
                problem = "No save folder was found for this game."
            elif chosen_slot() is None:
                problem = "Choose a family."
            elif family is not None and family.problem:
                problem = family.problem
            elif family is not None and not family.members:
                problem = "Nobody lives in this family's house."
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
                    state["unfit"][q.pid] = "neither parent's tone is known"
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
                ttk.Button(holder, text="Random", command=lambda row=row: random_one(row)).grid(
                    row=n, column=2, sticky="w", pady=1)
            restyle()

        def load_generations() -> None:
            for child in by_generation.winfo_children():
                child.destroy()
            state["generation"] = None
            there = sorted({r.person.generation for r in state["tree_rows"]
                            if 1 <= r.person.generation <= tree_names.MAX_GENERATION})
            ttk.Label(by_generation, text="Generation:").grid(row=0, column=0, sticky="w")
            pick_box = ttk.Combobox(by_generation, textvariable=generation_var,
                                    values=[str(n) for n in range(1, tree_names.MAX_GENERATION + 1)],
                                    state="readonly", width=5)
            pick_box.grid(row=0, column=1, sticky="w", padx=(6, 12))
            ttk.Label(by_generation, text=(f"(generations 1 to {there[-1]} are in this family; 1 is the founders)"
                                           if there else "(nobody is known)")).grid(row=0, column=2, columnspan=3,
                                                                                    sticky="w")
            ttk.Label(by_generation, text="Set for the whole generation:").grid(row=1, column=0, columnspan=2,
                                                                               sticky="w", pady=(6, 0))
            ttk.Combobox(by_generation, textvariable=whole_var, values=list(skin_tones.PRESETS), state="readonly",
                         width=22).grid(row=1, column=2, sticky="w", padx=(0, 6), pady=(6, 0))
            ttk.Button(by_generation, text="Set", command=set_generation).grid(row=1, column=3, sticky="w",
                                                                               pady=(6, 0))
            ttk.Button(by_generation, text="Random", command=random_generation).grid(row=1, column=4, sticky="w",
                                                                                     padx=(6, 0), pady=(6, 0))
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
                        sex = "female" if member.gender == 1 else "male"
                        parents = f"; {member.parents_text}" if member.parents_text else ""
                        label = ttk.Label(people, text=f"{member.name} ({sex}, {member.age_years}{parents})")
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
                            ttk.Label(people, text=skin_tones.NO_TONE_YET).grid(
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
            lines += [f"{member.name} (not in the house): {skin_tones.tone_label(member.tone)} -> "
                      f"{skin_tones.tone_label(tone)}" for member, tone in entries.values()]
            lines += [f"{member.name} ({'not in the house, ' if new.slot < 0 else ''}no tone kept yet): "
                      f"{skin_tones.tone_label(tone)}" for new, member, tone in created]
            left = [f"{row.person.name.rstrip(' ')}: {state['unfit'][row.person.pid]}"
                    for row in state["tree_rows"] if row.person.pid in state["unfit"]]
            more = ("\n\nLeft as they are:\n" + "\n".join(left)) if left else ""
            if not messagebox.askyesno(
                "Skin Tones",
                f"Change these skin tones in Save {info.slot} ({where.name})?\n\n" + "\n".join(lines) + more
                + "\n\nThe save folder is backed up first.",
                parent=dialog,
            ):
                return
            how = "Skin Tones window, By generation" if (entries or created or state["pinned"] or state["hand"]) \
                else "Skin Tones window"
            try:
                result = self._run_with_wait(
                    "Setting the skin tones…\n\nThe save folder is backed up first.",
                    lambda: skin_tones.set_tones(where, info.slot, changes, entries=entries, how=how,
                                                 created=created),
                )
            except (skin_tones.SkinToneError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Skin Tones: nothing was changed.")
                messagebox.showerror("Skin Tones", str(exc), parent=dialog)
                load_family()
                return
            self.status_var.set(f"Skin Tones: {len(result.changes)} skin tone(s) changed in Save {result.slot}.")
            messagebox.showinfo(
                "Skin Tones",
                f"{len(result.changes)} skin tone(s) changed (Save {result.slot}, {where.name}) and read back; "
                f"{len(result.notes)} log(s) noted the change.\n\nBackup: {result.backup.backup_folder}",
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
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror(REVIVE_EARLIER_TITLE, "Windows did not report where your Documents folder is, so "
                                 "the save folders cannot be found.")
            return None
        if not folders:
            messagebox.showinfo(
                REVIVE_EARLIER_TITLE,
                f"No modded save folders were found for {TOOLS_GAME_TITLE} in {documents / 'LDW'}.\n\nA modded game "
                "makes its save folder the first time it is played.")
            return None
        dialog, frame = self._scrolling_dialog(REVIVE_EARLIER_TITLE)
        ttk.Label(frame, text="Choose the save folders to record:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=("Records each family member of the current generation who died before Revive a Family Member was "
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
                label += "   (running: only its backups are recorded now)"
            var = tk.BooleanVar(value=save_backup.is_patcher_save_folder(folder.name))
            ttk.Checkbutton(frame, text=label, variable=var).pack(anchor="w", padx=(14, 0))
            choices.append((folder, var))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def start() -> None:
            chosen = [folder for folder, var in choices if var.get()]
            if not chosen:
                messagebox.showinfo(REVIVE_EARLIER_TITLE, "Tick at least one save folder.", parent=dialog)
                return
            dialog.destroy()
            self._run_revive_backfill(chosen)

        ttk.Button(buttons, text="Record Selected", command=start).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(8, 0))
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
                    outcomes.append((folder, None, str(exc)))
            return outcomes

        outcomes = self._run_with_wait("Recording the family members who died…", work)
        self.status_var.set(f"{REVIVE_EARLIER_TITLE}: {len(outcomes)} save folder(s) read.")
        dialog, frame = self._scrolling_dialog(REVIVE_EARLIER_TITLE)
        for folder, results, error in outcomes:
            ttk.Label(frame, text=folder.name, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))
            lines = [f"NOT recorded: {error}"] if error else []      # as VF2: earlier saves may be recorded already
            for r in results or []:
                where = f"{r.folder.name}: " if Path(r.folder) != Path(folder) else ""     # a backup's own name
                if r.waiting:
                    lines.append(f"{where}the saves wait until you quit the game (the running game uses them)")
                for path, why in r.left:
                    lines.append(f"{where}{path.name[:-len('.dat')]}: {why}")
                for p in r.planned if r.written else []:
                    lines.append(f"{where}{p.path.name[:-len('.dat')]}: recorded")
                    lines += ["    " + backfill.summary(s) for s in p.added]
            if not lines:
                lines.append("No family member of the current generation is missing from Revive: every one who died "
                             "is already recorded.")
            ttk.Label(frame, text="\n".join(lines), wraplength=640, justify="left",
                      **({"foreground": "#a01010"} if error else {})).pack(anchor="w", padx=(14, 0))
        ttk.Button(frame, text="Close", command=dialog.destroy).pack(pady=(16, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf1_outcomes = outcomes  # type: ignore[attr-defined]
        self._hold(dialog)
        return outcomes

    # ------------------------------------------------------------------ Game Speed

    def game_speed(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then Paused or Normal, written into the closed game's save (laid out as
        Rename Family)."""
        documents, folders = self._save_folders()
        if documents is None:
            messagebox.showerror("Game Speed", "Windows did not report where your Documents folder is, so the "
                                 "save folders cannot be found.")
            return None
        folders = [folder for folder in folders if any(s.state is not None for s in game_speed.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Game Speed",
                f"No modded family saves were found in {documents / 'LDW'}.\n\nStart a family in the modded game "
                "first; it makes its save folder then.")
            return None
        return self._show_speed_dialog(folders)

    def _show_speed_dialog(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Game Speed")
        ttk.Label(
            frame,
            text=("Sets a family's game speed inside its save. The game must be closed: it saves by itself every 10 minutes and when you quit it, "
                  "which would put the old speed back. The save folder is backed up first, into <save folder>"
                  "\\Backups\\Backup <date and time> (before speed change). Paused works as if you paused just "
                  "before the game last saved; Normal as if you unpaused it now, so the paused time is never aged in. "
                  "Time Controls' Slow, Fast, 5x and 10x are not offered: the game never keeps them in a save and "
                  "always loads a family at Normal (or Paused)."),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        target_var = tk.StringVar(value="")
        problem_var = tk.StringVar()
        state: dict = {"slots": []}

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="New speed:").grid(row=3, column=0, sticky="w", pady=(8, 0))
        targets = ttk.Frame(frame)
        targets.grid(row=3, column=1, columnspan=2, sticky="w", pady=(8, 0))
        for name in game_speed.TARGETS:
            ttk.Radiobutton(targets, text=name, value=name, variable=target_var).pack(side="left", padx=(0, 14))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=3, sticky="w", pady=(12, 0))
        set_button = ttk.Button(buttons, text="Set Speed")
        set_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        # The game speed in backups (ported from the Virtual Villagers patcher's Repair Saves & Logs; the owner,
        # v1.35.92: "ALLOW THE ABILITY IN REPAIR SAVES TO SET THE GAME SPEED IN BACKUPS TOO", and 2026-10-08: a
        # restored backup must never catch up on the time since it was made). Only backups' copies change.
        ttk.Separator(frame).grid(row=6, column=0, columnspan=3, sticky="we", pady=(14, 8))
        backup_speed_button = ttk.Button(frame, text="Set the speed in a backup…",
                                         command=lambda: self._backup_speed_dialog(dialog, folder(), on_close=load_backups))
        backup_speed_button.grid(row=7, column=0, columnspan=3, sticky="w")
        pause_backups_var = tk.BooleanVar(value=False)
        pause_backups_box = ttk.Checkbutton(frame, variable=pause_backups_var)
        pause_backups_box.grid(row=8, column=0, columnspan=3, sticky="w", pady=(4, 0))
        picked_saves: list[Path] = []
        pick_row = ttk.Frame(frame)
        pick_row.grid(row=9, column=0, columnspan=3, sticky="w", pady=(4, 0))
        pick_label = ttk.Label(pick_row, text="Set other saves to Paused: none chosen")
        pause_button = ttk.Button(frame, text="Set the saves to Paused")
        pause_button.grid(row=10, column=0, columnspan=3, sticky="w", pady=(6, 0))
        unpaused: list[Path] = []

        def show_picked() -> None:
            pick_label.configure(text=f"Set other saves to Paused: {len(picked_saves)} chosen"
                                 if picked_saves else "Set other saves to Paused: none chosen")
            wanted = (pause_backups_var.get() and unpaused) or picked_saves
            pause_button.configure(state="normal" if wanted else "disabled")

        def pick_saves() -> None:
            where = folder()
            start_in = where / save_backup.BACKUPS_FOLDER if where is not None else None
            where_to = {"initialdir": str(start_in)} if start_in is not None and start_in.is_dir() else {}
            chosen = filedialog.askopenfilenames(
                parent=dialog, title="Saves to set to Paused game speed",
                filetypes=[("Virtual Families saves", "*.ldw")], **where_to)
            picked_saves[:] = [Path(p) for p in chosen]
            show_picked()

        ttk.Button(pick_row, text="Choose saves…", command=pick_saves).pack(side="left")
        pick_label.pack(side="left", padx=(8, 0))

        def load_backups() -> None:
            where = folder()
            unpaused[:] = []
            if where is not None:
                with contextlib.suppress(OSError):
                    unpaused[:] = self._run_with_wait("Looking for backed-up saves that are not paused…\n\n"
                                                      "Nothing is changed.",
                                                      lambda: game_speed.unpaused_backup_saves(where))
            pause_backups_var.set(bool(unpaused))
            if unpaused:
                pause_backups_box.configure(
                    text=f"Set the game speed to Paused in {len(unpaused)} backed-up save(s) of this folder that "
                         "are not paused (so a restored backup never catches up)")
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
                    "Game Speed",
                    f"Set the game speed to Paused in {len(to_pause)} save(s)?\n\nOnly the backups' copies change; "
                    "your own saves do not.", parent=dialog):
                return
            paused = self._run_with_wait("Setting the saves to Paused…", lambda: game_speed.pause_saves(to_pause))
            text = f"Game speed set to Paused in {len(paused.paused)} save(s)"
            if paused.already:
                text += f"; {len(paused.already)} already paused"
            if paused.skipped:
                text += "; left as they were: " + "; ".join(f"{p.name} ({why})" for p, why in paused.skipped)
            text += (". Each save was paused exactly as the game's own pause key pauses it (its game clock stopped "
                     "and its timers kept), as if you had paused and quit.")
            self.status_var.set(f"Game Speed: {len(paused.paused)} backed-up save(s) set to Paused.")
            messagebox.showinfo("Game Speed", text, parent=dialog)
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
            target = target_var.get()
            if folder() is None:
                problem = "No save folder was found for this game."
            elif info is None or info.state is None:
                problem = info.problem if info is not None and info.problem else "Choose a family."
            elif info.problem:
                problem = info.problem
            elif not target:
                problem = "Choose Paused or Normal."
            elif info.state.label == target:
                problem = f"This family is {target} already."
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
            if not messagebox.askyesno(
                    "Game Speed",
                    f"Set \"{info.name or '(no name)'}\" (Save {info.slot}) in {where.name} from {info.state.label} "
                    f"to {target}?\n\n{UNPAUSE_WARNING if target == game_speed.NORMAL_NAME else ''}"
                    "The save folder is backed up first.", parent=dialog):
                return
            try:
                result = self._run_with_wait(
                    "Setting the game speed…\n\nThe save folder is backed up first.",
                    lambda: game_speed.set_speed(where, info.slot, target))
            except (game_speed.SpeedError, save_backup.BackupError, OSError) as exc:
                self.status_var.set("Game Speed: nothing was changed.")
                messagebox.showerror("Game Speed", str(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Game Speed: Save {info.slot} is now {result.after}.")
            messagebox.showinfo(
                "Game Speed",
                f"\"{info.name or '(no name)'}\" is now {result.after} (Save {info.slot}, {where.name}); it was "
                f"{result.before}.\n\nThe save was changed and read back.\n\nBackup: {result.backup.backup_folder}",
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
        window, inner = self._scrolling_dialog("Game Speed: game speed in a backup")
        window.transient(parent)
        ttk.Label(inner, wraplength=560, justify="left", text=BACKUP_SPEED_INTRO).pack(anchor="w")

        def label(info) -> str:
            slots = ", ".join(f"Save {n}" for n in info.slots)
            return f"{info.label}" + (f" ({slots})" if slots else "")

        labels = [f"{i}. {label(info)}" for i, info in enumerate(backups, 1)]   # unique, newest first
        backup_var = tk.StringVar(value=labels[0])
        ttk.Label(inner, text="Backup:").pack(anchor="w", pady=(8, 0))
        backup_box = ttk.Combobox(inner, textvariable=backup_var, values=labels, state="readonly", width=70)
        backup_box.pack(anchor="w")
        save_var = tk.StringVar()
        ttk.Label(inner, text="Save:").pack(anchor="w", pady=(8, 0))
        save_box = ttk.Combobox(inner, textvariable=save_var, state="readonly", width=70)
        save_box.pack(anchor="w")
        speed_var = tk.StringVar(value=game_speed.SPEED_CHOICES["paused"])
        ttk.Label(inner, text="Game speed:").pack(anchor="w", pady=(8, 0))
        ttk.Combobox(inner, textvariable=speed_var, values=list(game_speed.SPEED_CHOICES.values()),
                     state="readonly", width=20).pack(anchor="w")
        saves: list = []

        def load_saves(*_args) -> None:
            info = backups[labels.index(backup_var.get())]
            saves[:] = game_speed.read_backup_slots(info.path)
            names = [slot.label for slot in saves]
            save_box.configure(values=names)
            save_var.set(names[0] if names else "")

        def apply() -> None:
            info = backups[labels.index(backup_var.get())]
            names = [slot.label for slot in saves]
            if save_var.get() not in names:
                messagebox.showinfo("Game Speed", f"Backup {info.label}:\nIt holds no slot saves.", parent=window)
                return
            number = saves[names.index(save_var.get())].slot
            target = speed_var.get()
            if not messagebox.askyesno(
                    "Game Speed",
                    f"Set the game speed of Save {number} in backup {info.label} to {target}?\n\n"
                    + (UNPAUSE_WARNING if target == game_speed.NORMAL_NAME else "")
                    + "Only the backup's copy changes; your own saves do not.", parent=window):
                return
            try:
                done = self._run_with_wait("Setting the game speed in the backup…",
                                           lambda: game_speed.set_backup_speed(folder, info.path, target, number))
            except (game_speed.SpeedError, save_backup.BackupError, OSError) as exc:
                messagebox.showerror("Game Speed", f"The game speed was not changed. {exc}", parent=window)
                return
            lines = [f"Backup {info.label}:"]
            lines += [f"{name}: {new} (was {old})" for name, old, new in done.changed]
            lines += [f"{name}: already {target}" for name in done.already]
            lines += [f"{name}: left as it is ({why})" for name, why in done.skipped]
            if len(lines) == 1:
                lines.append("It holds no slot saves.")
            lines.append("Your own saves were not changed.")
            self.status_var.set(f"Game Speed: backup {info.label} changed." if done.changed
                                else "Game Speed: nothing was changed.")
            messagebox.showinfo("Game Speed", "\n".join(lines), parent=window)
            load_saves()

        backup_box.bind("<<ComboboxSelected>>", load_saves)
        load_saves()
        buttons = ttk.Frame(inner)
        buttons.pack(anchor="w", pady=(12, 0))
        ttk.Button(buttons, text="Set the speed", command=apply).pack(side="left")

        def close() -> None:
            window.destroy()
            with contextlib.suppress(tk.TclError):
                parent.grab_set()               # the Game Speed window holds the patcher again
            if on_close is not None:
                on_close()                      # a backup set to Normal here is listed to pause again

        ttk.Button(buttons, text="Close", command=close).pack(side="left", padx=(8, 0))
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
        self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    root = tk.Tk()
    app = VF1PatcherGUI(root)
    app.manifest_var.set(argv[0] if argv else str(patcher.DEFAULT_MANIFEST))
    root.after(100, app.load_manifest_settings)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
