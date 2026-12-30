"""The Custom Event Library window: the Virtual Villagers Fun Patcher's Custom Island Event Library
(src/vv_cie_library_window.py), ported for Virtual Families 1 (the owner, 2026-12-11: the same implementation as the
Virtual Villagers patcher wherever Virtual Families allows).

It writes and keeps the player's own Custom Events in the patcher's "Custom Events" folder, in the game's own plain
text format (vf1_custom_events: Event:, Text:, Page:, Choice:, Outcome:, Result:, Next: and the effect lines).  The
format is never changed: one file may hold several events, and only the event that was edited is written again; every
other line of its file (the notes, the other events, the blank lines) stays byte for byte as it was.  An event that was
opened and saved without a change is written back exactly as it was read.

Each file is written through a temporary file moved over the old one.  Delete sends the event's file to the Recycle Bin
(never a hard delete) after asking; when the file holds other events too, they are written back without it, so the
Recycle Bin keeps the file as it was.  An event with problems is saved too, but the patcher leaves it out until its
problems are fixed (vf1_custom_events.compile_events).

The window is one fixed-size, resizable window, laid out as the Virtual Villagers patcher's: left, the event as a tree
(its pages, their buttons, each button's outcomes with their chances); right, the tabs for the part chosen: Event (the
title, on or off, its content filters), Text (the page's text or the outcome's result, with an Insert menu for {name},
and the fit meter), Next (a page's buttons; a button's outcomes and weights; an outcome's weight and the page it goes
to), Changes (an outcome's changes, the risky ones marked, and its own content filters) and Check (every problem the
game's own checks find, click one to go to its part, and the chances of every outcome).  The Virtual Villagers
window's Roles and Lists tabs are left out: an event of this game has one family member ({name}) or everyone, and no
lists or game words.

Every check is the patcher's own: the event is written in the file format and read back with vf1_custom_events.parse,
exactly as Enable/Disable Patches reads it, so the Check tab can never pass an event the patcher would refuse.

Nothing is written until Save (or Save As..., Delete...).  Before a file is written over, its old bytes are copied to
"Library Backups\\<file> <date and time>.bak" in the Custom Events folder (older backups are kept), and every change
the window makes is logged, one dated line each, in "Logs\\Custom Event Library.txt" there: the patcher reads only the
folder's own .txt files, never its subfolders.  Closing, or starting another event, with changes not saved asks
Yes/No/Cancel (save them, leave them, stay).
"""
from __future__ import annotations

import copy
import datetime
import os
import re
import tempfile
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import vf1_custom_events as ce
import scroll_both
from vf1_scrollbars import AutoScrollbar, horizontal_bar, scrolled_listbox, window_page
from vf1_window_text import E, T, W

GAME_NAME = "Virtual Families 1"
TITLE = W("custom_event_library.title", "Custom Event Library")
WIDTH, HEIGHT = 1180, 780
MIN_WIDTH, MIN_HEIGHT = 900, 600
RED = "#b00020"
GREEN = "#1b5e20"
EXAMPLE_NAME = "Example Custom Event (example, off).txt"
WRAP = 100                       # the longest line written for a text, before it carries on on the next line

INTRO = W("custom_event_library.intro",
          "Write your own events with choices and chances. Each event is kept in the patcher's Custom Events folder; "
          "the patcher puts the ones that pass every check in the game when you patch, and you pick one to happen "
          "from Custom Events in the game.")
# Shown with T(HELP_TEXT, **help_values()): {name} stays as it is (the word the player writes in a text).
HELP_TEXT = W(
    "custom_event_library.help",
    "How an event is built\n"
    "An event starts with its first page: a popup with text and up to {choices} buttons (with no button of "
    "your own, the popup has one OK button). Each button has one or more outcomes; when the button is clicked, the "
    "game picks one of them at random, an outcome with a bigger weight more often. An outcome can show a popup of "
    "its own (its result), make changes to the family, and go on to another page, which has its own text and "
    "buttons. Pages may branch, but never lead back to an earlier one. \"Add a part after this one\" adds a button "
    "to a page, an outcome to a button, or a new page after an outcome.\n\n"
    "Text\n"
    "Use the Insert menu for the name that changes: {name} is the first name of the event's family member. An "
    "empty line starts a new paragraph; the lines of one paragraph are joined into one.\n\n"
    "Popup or email\n"
    "The Event tab makes the event a popup or an email that waits on the computer, with its subject and sender. "
    "There you also choose whether it comes by itself, and how often.\n\n"
    "Changes\n"
    "Money, food, happiness, health, energy and fed (raised, lowered or set to a number, 0 too), a sickness or a cure, a promotion, mess in the house, weeds in "
    "the yard, and cleaning, as the game's own events do. Also a like or a dislike, the age, the first name and the "
    "hairstyle of the event's family member, a new child, a collectible and a tray item. A change is made to "
    "the event's family member or to everyone. A gender presentation and a sex change are made to the "
    "event's family member, and need Change Sex and Gender Presentation. Lowering health, setting it under 100, setting the food to 0, and changing a family member or the family for "
    "good are risky: the game asks \"at your own risk\" when you pick such an event, but not when it comes by itself. "
    "Lowering health stops at 1, but setting it to 0 lets them die.\n\n"
    "Content filters\n"
    "Tick the content filters your event touches (Event tab), or that one outcome alone touches (Changes tab). When "
    "the player ticks one of them in the patcher, the event is left out; a filter ticked for one outcome drops only "
    "that outcome.\n\n"
    "Fitting on the screen\n"
    "Popups scroll in {game}, so text never runs off the screen. The fit meter shows the limits: a title or a "
    "button's words up to {title_limit} characters, a page's text or an outcome's result up to "
    "{text_limit}.\n\n"
    "Limits\n"
    "A page has up to {choices} buttons, a button up to {outcomes} outcomes, an outcome up to "
    "{effects} changes, and an event up to {pages} pages. The patcher puts at most "
    "{events} events in the game: the first ones that are on and pass every check.\n\n"
    "Saving\n"
    "Nothing is written until you click Save. Save writes the event to its file in the Custom Events folder and "
    "leaves the file's other events as they are; a new event gets a file of its own. Before a file is written over, "
    "the patcher keeps a copy of it in the folder's Library Backups folder, and every change is written in "
    "Logs\\Custom Event Library.txt there. Events with problems are kept, but the patcher leaves them out until the "
    "problems on the Check tab are fixed, and an event that is off stays out too. Patch again after a change. Delete "
    "moves the event's file to the Recycle Bin (the file's other events are written back without it). Export and "
    "Import share an event as a file. Closing with changes not saved asks whether to save them first.\n\n"
    "Left out\n"
    "The Virtual Villagers patcher's library has more that {game} cannot do, so it is left out here: changes "
    "that send someone away, start a puzzle, or change skills, titles or faith; the Roles tab (an "
    "event here has one family member, {name}, or everyone); and the Lists tab and game words.")


def help_values() -> dict:
    """The values HELP_TEXT's {choices}, {game} ... stand for."""
    return {"choices": ce.MAX_CHOICES, "game": GAME_NAME, "title_limit": ce.MAX_TITLE,
            "text_limit": f"{ce.MAX_TEXT:,}", "outcomes": ce.MAX_OUTCOMES, "effects": ce.MAX_EFFECTS,
            "pages": ce.MAX_PAGES, "events": ce.MAX_EVENTS}


SCROLLING = W("custom_event_library.scrolling", "Popups scroll in {game}: only the text limits count")
MANY_ANSWERS = W("custom_event_library.fit.many_answers", "Many answers may hide the picture.")
NO_EVENTS = W("custom_event_library.no_events", "(no events saved yet)")
NOT_SAVED = W("custom_event_library.not_saved", "(not saved yet)")
NO_TITLE = W("custom_event_library.no_title", "(no title)")
ENDS = W("custom_event_library.ends", "(the event ends)")
NEW_TEXT = "Write what happens here."
NEW_BUTTON = "A new button"
OK_WORDS = W("custom_event_library.ok_button", "The OK button")
KIND_NAMES = {"popup": W("custom_event_library.kind.popup", "Popup"),
              "email": W("custom_event_library.kind.email", "Email")}
PERSON = W("custom_event_library.person", "The event's family member")
EVERYONE = W("custom_event_library.everyone", "Everyone")
# The tabs (select_part goes to a tab by its constant).
EVENT_TAB = W("custom_event_library.tab.event", "Event")
TEXT_TAB = W("custom_event_library.tab.text", "Text")
NEXT_TAB = W("custom_event_library.tab.next", "Next")
CHANGES_TAB = W("custom_event_library.tab.changes", "Changes")
CHECK_TAB = W("custom_event_library.tab.check", "Check")
# The question before leaving changes not saved: "Save them before {doing}?"
GOING_ON = W("custom_event_library.doing.going_on", "going on")
CLOSING = W("custom_event_library.doing.closing", "closing")
TEXT_SHOWN = W("custom_event_library.text.shown", "Text shown:")
CHARACTERS = W("custom_event_library.characters", "{used} of {limit} characters")
CHANCE = W("custom_event_library.chance", "Chance: {chance}")
AT_OWN_RISK = W("custom_event_library.at_own_risk", "  (at your own risk)")
FROM_TO = W("custom_event_library.form.range", "From {low} to {high}.")
# On the status line, and in English in the library's log.
SAVED_IN = W("custom_event_library.saved_in", "Saved in {file}")
NOT_SAVED_ERROR = W("custom_event_library.not_saved.error", "The event could not be saved: {error}")
EVENT_FILES = W("custom_event_library.event_files", "Custom Events")                     # the file dialogs' type

# Changes, in the order the Add menu offers them, with their plain names (vf1_custom_events' effects, every one).
EFFECT_ORDER = ("money", "food", "food_set", "happiness", "health", "energy", "fed",
                "happiness_set", "health_set", "energy_set", "fed_set", "sick", "cure", "promote",
                "house_mess", "weeds", "clean_house", "clean_yard", "presentation", "sex_change", "like",
                "dislike", "age", "rename", "hairstyle", "adopt", "child", "give_collectible", "give_tray_item")
EFFECT_NAMES = {
    "money": W("custom_event_library.effect_name.money", "Add or take money"),
    "food": W("custom_event_library.effect_name.food", "Add or take food"),
    "food_set": W("custom_event_library.effect_name.food_set", "Set the food to an amount"),
    "happiness": W("custom_event_library.effect_name.happiness", "Raise or lower happiness"),
    "health": W("custom_event_library.effect_name.health", "Raise or lower health"),
    "energy": W("custom_event_library.effect_name.energy", "Raise or lower energy"),
    "fed": W("custom_event_library.effect_name.fed", "Raise or lower how fed"),
    "happiness_set": W("custom_event_library.effect_name.happiness_set", "Set happiness to a number"),
    "health_set": W("custom_event_library.effect_name.health_set", "Set health to a number (0: they die)"),
    "energy_set": W("custom_event_library.effect_name.energy_set", "Set energy to a number"),
    "fed_set": W("custom_event_library.effect_name.fed_set", "Set how fed to a number"),
    "sick": W("custom_event_library.effect_name.sick", "Make someone sick"),
    "cure": W("custom_event_library.effect_name.cure", "Cure a sickness"),
    "promote": W("custom_event_library.effect_name.promote", "Give a promotion"),
    "house_mess": W("custom_event_library.effect_name.house_mess", "Mess in the house"),
    "weeds": W("custom_event_library.effect_name.weeds", "Weeds in the yard"),
    "clean_house": W("custom_event_library.effect_name.clean_house", "Clean the house"),
    "clean_yard": W("custom_event_library.effect_name.clean_yard", "Clean the yard"),
    "presentation": W("custom_event_library.effect_name.presentation", "Change the gender presentation"),
    # the Virtual Villagers patcher's name for it (vv_cie_library_window.EFFECT_NAMES), for a family member
    "sex_change": W("custom_event_library.effect_name.sex_change",
                    "A family member's sex changes (the game's own sex field)"),
    "like": W("custom_event_library.effect_name.like", "Give a like"),
    "dislike": W("custom_event_library.effect_name.dislike", "Give a dislike"),
    "age": W("custom_event_library.effect_name.age", "Change age (years)"),
    "rename": W("custom_event_library.effect_name.rename", "Rename"),
    "hairstyle": W("custom_event_library.effect_name.hairstyle", "New hairstyle"),
    "adopt": W("custom_event_library.effect_name.adopt", "Adopt a child"),
    "child": W("custom_event_library.effect_name.child", "A child of the couple"),
    "give_collectible": W("custom_event_library.effect_name.collectible", "A collectible"),
    "give_tray_item": W("custom_event_library.effect_name.tray_item", "A tray item"),
}
EFFECT_KEYWORD = {"money": "Money", "food": "Food", "food_set": "Food", "happiness": "Happiness", "health": "Health",
                  "energy": "Energy", "fed": "Fed",
                  "happiness_set": "Happiness", "health_set": "Health", "energy_set": "Energy", "fed_set": "Fed",
                  "sick": "Sick", "cure": "Cure", "promote": "Promote",
                  "house_mess": "House mess", "weeds": "Weeds", "clean_house": "Clean house",
                  "clean_yard": "Clean yard", "presentation": "Presentation", "sex_change": "Sex change",
                  "like": "Like", "dislike": "Dislike", "age": "Age", "rename": "Rename", "hairstyle": "Hairstyle",
                  "adopt": "Adopt", "child": "Child", "give_collectible": "Collectible",
                  "give_tray_item": "Tray item"}
STATS = ("happiness", "health", "energy", "fed")
WHO_KINDS = STATS + ce.STAT_SETS + ("sick", "cure", "promote")
RISKY = {
    "health": W("custom_event_library.risky.health",
                "At your own risk: lowering health makes the game ask \"at your own risk\" when you pick the event. "
                "This stops at 1."),
    "food_set": W("custom_event_library.risky.food_set",
                  "At your own risk: setting the food to 0 makes the game ask \"at your own risk\" when you pick the "
                  "event."),
}
DIES = W("custom_event_library.risky.dies", "At your own risk: a health of 0 means they die. The game asks \"at your own risk\" when you pick the "
         "event. Content filters F01 and F03.")
RISKY["health_set"] = W("custom_event_library.risky.health_set", "At your own risk: this can lower health, so the game asks \"at your own "
                        "risk\" when you pick the event.")
CHANGES_FAMILY = W("custom_event_library.risky.family",
                   "At your own risk: this event can change a family member or the family for good, so the game asks "
                   "\"at your own risk\" when you pick it.")
CHILD_SEX_NAMES = {0: W("custom_event_library.child.boy", "A boy"), 1: W("custom_event_library.child.girl", "A girl"),
                   2: W("custom_event_library.child.any", "A boy or a girl")}
AGE_WAYS = {0: W("custom_event_library.age.change", "Add or take years"),
            1: W("custom_event_library.age.set", "Set the age")}
# The stats by name, as describe_effect says them ("Happiness +10 for everyone").
STAT_NAMES = {
    "happiness": W("custom_event_library.stat.happiness", "Happiness"),
    "health": W("custom_event_library.stat.health", "Health"),
    "energy": W("custom_event_library.stat.energy", "Energy"),
    "fed": W("custom_event_library.stat.fed", "Fed"),
}
# Each sickness by its first name in the file format (a later name for the same sickness is another word for it).
SYMPTOM_NAMES: dict[int, str] = {}
for _name, _number in ce.SYMPTOMS.items():
    SYMPTOM_NAMES.setdefault(_number, _name)
# A gender presentation by its word in the file format (Presentation: other / own), and in plain words.
PRESENTATION_WORDS = {1: "other", 0: "own"}
PRESENTATION_NAMES = {
    1: W("custom_event_library.presentation.other", "The other style (the other sex's look)"),
    0: W("custom_event_library.presentation.own", "Their own style again"),
}


# ---- Plain words ---------------------------------------------------------------------------------------------------


def capital(words: str) -> str:
    return words[:1].upper() + words[1:]


def sentence(words: str) -> str:
    """A problem as a plain sentence: a capital first letter and a full stop."""
    words = capital(words.strip())
    return words if words.endswith((".", "!", "?")) else words + "."


def money(n: int) -> str:
    return f"-${-n:,}" if n < 0 else f"${n:,}"


def who_words(target: int) -> str:
    return T("custom_event_library.who.everyone", "everyone") if target == ce.TARGET_EVERYONE else \
        T("custom_event_library.who.person", "the event's family member")


def describe_effect(x: ce.Effect) -> str:
    """One change in plain words."""
    k = x.kind
    if k == "money":
        if x.a == x.b:
            return T("custom_event_library.effect.gain_money", "Gain {amount}", amount=money(x.a)) if x.a >= 0 else \
                T("custom_event_library.effect.lose_money", "Lose {amount}", amount=money(-x.a))
        return T("custom_event_library.effect.money_random", "Money changes by {low} to {high}, at random",
                 low=money(x.a), high=money(x.b))
    if k == "food":
        if x.a == x.b:
            return T("custom_event_library.effect.gain_food", "Gain {amount} food", amount=f"{x.a:,}") \
                if x.a >= 0 else T("custom_event_library.effect.lose_food", "Lose {amount} food", amount=f"{-x.a:,}")
        return T("custom_event_library.effect.food_random", "Food changes by {low} to {high}, at random",
                 low=f"{x.a:,}", high=f"{x.b:,}")
    if k == "food_set":
        return T("custom_event_library.effect.food_set", "Set the food to {amount}", amount=f"{x.a:,}")
    if k in ce.STAT_SETS:
        if x.kills:
            return T("custom_event_library.effect.dies", "{who} dies", who=capital(who_words(x.target)))
        return T("custom_event_library.effect.stat_set", "{stat} becomes {amount} for {who}",
                 stat=T(STAT_NAMES[k[:-4]]), amount=x.a, who=who_words(x.target))
    if k in STATS:
        return T("custom_event_library.effect.stat", "{stat} {amount} for {who}", stat=T(STAT_NAMES[k]),
                 amount=f"{x.a:+d}", who=who_words(x.target))
    if k == "sick":
        return T("custom_event_library.effect.sick", "{who} gets {sickness}", who=capital(who_words(x.target)),
                 sickness=SYMPTOM_NAMES.get(x.a) or T("custom_event_library.effect.a_sickness", "a sickness"))
    if k == "cure":
        return T("custom_event_library.effect.cure", "Cure {who}", who=who_words(x.target))
    if k == "promote":
        return T("custom_event_library.effect.promote", "Promote {who} (only someone with a career)",
                 who=who_words(x.target))
    if k == "house_mess":
        return T("custom_event_library.effect.house_mess", "{count} pieces of mess in the house", count=x.a)
    if k == "weeds":
        return T("custom_event_library.effect.weeds", "{count} weeds in the yard", count=x.a)
    if k == "clean_house":
        return T(EFFECT_NAMES["clean_house"])
    if k == "clean_yard":
        return T(EFFECT_NAMES["clean_yard"])
    if k == "presentation":
        return T("custom_event_library.effect.presentation_other",
                 "The event's family member dresses in the other style") if x.a else \
            T("custom_event_library.effect.presentation_own", "The event's family member is back to their own style")
    if k == "sex_change":
        return T("custom_event_library.effect.sex_change",
                 "The event's family member's sex changes (a pregnancy goes on)")
    if k in ("like", "dislike"):
        words = ce.like_words()
        word = words[x.a] if 0 <= x.a < len(words) else "?"
        return T("custom_event_library.effect.like", "The event's family member now likes {word}", word=word) \
            if k == "like" else \
            T("custom_event_library.effect.dislike", "The event's family member now dislikes {word}", word=word)
    if k == "age":
        return T("custom_event_library.effect.age_set", "The event's family member is now {years} years old",
                 years=x.a) if x.b else \
            T("custom_event_library.effect.age", "The event's family member's age changes by {years} years",
              years=f"{x.a:+d}")
    if k == "rename":
        return T("custom_event_library.effect.rename", "The event's family member is renamed {name}", name=x.name) \
            if x.name else T("custom_event_library.effect.rename_random",
                             "The event's family member gets a new random name")
    if k == "hairstyle":
        return T("custom_event_library.effect.hairstyle", "The event's family member gets a new random hairstyle")
    if k == "adopt":
        return T("custom_event_library.effect.adopt", "{child}, {years} years old, is adopted",
                 child=T(CHILD_SEX_NAMES[x.b]), years=x.a)
    if k == "child":
        return T("custom_event_library.effect.child", "{child} of the couple, {years} years old, joins the family",
                 child=T(CHILD_SEX_NAMES[x.b]), years=x.a)
    if k == "give_collectible":
        return T("custom_event_library.effect.collectible", "A collectible appears in the yard")
    if k == "give_tray_item":
        return T("custom_event_library.effect.tray_item", "An item is put in the tray")
    return k


def risk_words(x: ce.Effect) -> str:
    return T(DIES) if x.kills else T(RISKY[x.kind]) if x.risky else T(CHANGES_FAMILY) if x.changes_family else ""


def new_effect(kind: str) -> ce.Effect:
    """A change with its first amount (never a risky one)."""
    if kind == "money":
        return ce.Effect("money", 50, 50)
    if kind == "food":
        return ce.Effect("food", 100, 100)
    if kind == "food_set":
        return ce.Effect("food_set", 100)
    if kind in ce.STAT_SETS:
        return ce.Effect(kind, 100)
    if kind in STATS:
        return ce.Effect(kind, 10)
    if kind == "sick":
        return ce.Effect("sick", next(iter(SYMPTOM_NAMES)))
    if kind in ("house_mess", "weeds"):
        return ce.Effect(kind, 5)
    if kind == "presentation":
        return ce.Effect("presentation", 1)
    if kind == "age":
        return ce.Effect("age", 5)
    if kind in ("adopt", "child"):
        return ce.Effect(kind, 5, ce.CHILD_SEXES["any"])
    return ce.Effect(kind)


# ---- The event in memory -------------------------------------------------------------------------------------------
#
# The event is vf1_custom_events' own CustomEvent.  Every page always has at least one button in memory: a page with
# none of the player's own has one unlabelled button (its OK button), which is written only when it has outcomes worth
# writing.  A part is a tuple of indexes: (page,), (page, button) or (page, button, outcome).


def new_event(title: str = "A New Event") -> ce.CustomEvent:
    ev = ce.CustomEvent(title)
    ev.pages.append(ce.Page("start", text=NEW_TEXT))
    return complete(ev)


def complete(ev: ce.CustomEvent) -> ce.CustomEvent:
    """Every page with at least one button, every button with at least one outcome (as the game reads them)."""
    for page in ev.pages:
        if not page.choices:
            page.choices.append(ce.Choice(""))
        for c in page.choices:
            if not c.outcomes:
                c.outcomes.append(ce.Outcome())
    return ev


def part_at(ev: ce.CustomEvent, part: tuple | None):
    """The page, button or outcome a part names, or None."""
    if not part:
        return None
    try:
        page = ev.pages[part[0]]
        if len(part) == 1:
            return page
        c = page.choices[part[1]]
        return c if len(part) == 2 else c.outcomes[part[2]]
    except IndexError:
        return None


def page_words(ev: ce.CustomEvent, index: int) -> str:
    return T("custom_event_library.words.first_page", "the first page") if index == 0 else \
        T("custom_event_library.words.page", "page {page}", page=ev.pages[index].name)


def button_words(c: ce.Choice) -> str:
    return T("custom_event_library.words.button", "button \"{label}\"", label=c.label) if c.label else \
        T("custom_event_library.words.ok_button", "the OK button")


def part_words(ev: ce.CustomEvent, part: tuple | None) -> str:
    """A part in plain words: "page Second, button "Flip a coin", outcome 2"."""
    if not part or part_at(ev, part) is None:
        return T("custom_event_library.words.the_event", "the event")
    words = page_words(ev, part[0])
    if len(part) >= 2:
        words += ", " + button_words(ev.pages[part[0]].choices[part[1]])
    if len(part) == 3:
        words += T("custom_event_library.words.outcome", ", outcome {number}", number=part[2] + 1)
    return words


def chance(c: ce.Choice, index: int, available: bool = True) -> float:
    """The outcome's share of its choice; with available=False, when the If: is not true (an If: outcome never comes
    then, and the others share it all)."""
    def weight(o: ce.Outcome) -> int:
        return 0 if o.conditions and not available else max(0, o.weight)
    total = sum(weight(o) for o in c.outcomes)
    return 100.0 * weight(c.outcomes[index]) / total if total else 0.0


def condition_words(cond: str, true: bool = True) -> str:
    """When an If: is true (or, with true=False, not true), in words."""
    if cond == "presentation available":
        return T("custom_event_library.summary.presentation_available", "the gender presentation can be made") \
            if true else T("custom_event_library.summary.presentation_unavailable",
                           "the gender presentation cannot be made")
    return cond if true else T("custom_event_library.summary.not_condition", "not {condition}", condition=cond)


def percent(value: float) -> str:
    return f"{value:.0f}%" if abs(value - round(value)) < 0.05 else f"{value:.1f}%"


def outcome_summary(o: ce.Outcome) -> str:
    bits = [describe_effect(x) for x in o.effects]
    if o.result:
        bits.insert(0, T("custom_event_library.summary.a_popup", "a popup"))
    words = ", ".join(bits) if bits else T("custom_event_library.summary.nothing", "nothing happens")
    words += T("custom_event_library.summary.then_page", ", then page {page}", page=o.next) if o.next else ""
    for cond in o.conditions:
        words += T("custom_event_library.summary.only_when", ", only when {condition}", condition=condition_words(cond))
    return words


def free_page_name(ev: ce.CustomEvent) -> str:
    names = {p.name.lower() for p in ev.pages}
    n = len(ev.pages) + 1
    while f"page {n}" in names:
        n += 1
    return f"Page {n}"


def page_name_problem(ev: ce.CustomEvent, name: str, index: int) -> str:
    """Why a page cannot have this name, or ""."""
    if not name:
        return T("custom_event_library.page_name.empty", "A page needs a name.")
    if name.lower() == "start":
        return T("custom_event_library.page_name.start", "Only the first page is called start.")
    if any(i != index and p.name.lower() == name.lower() for i, p in enumerate(ev.pages)):
        return T("custom_event_library.page_name.taken", "There is already a page called {name}.", name=name)
    return ""


def rename_page(ev: ce.CustomEvent, index: int, name: str) -> None:
    """The page's new name, and every outcome that goes to it follows."""
    old = ev.pages[index].name.lower()
    ev.pages[index].name = name
    for page in ev.pages:
        for c in page.choices:
            for o in c.outcomes:
                if o.next.lower() == old:
                    o.next = name


def delete_page(ev: ce.CustomEvent, index: int) -> None:
    """The page goes; every outcome that went to it ends the event instead."""
    gone = ev.pages.pop(index).name.lower()
    for page in ev.pages:
        for c in page.choices:
            for o in c.outcomes:
                if o.next.lower() == gone:
                    o.next = ""


def canonical(text: str) -> str:
    """The text as the game shows it: the lines of a paragraph joined by one space, the paragraphs (split by an empty
    line) by an empty line (vf1_custom_events.parse reads a file's text so)."""
    paragraphs = []
    for block in re.split(r"\n[ \t]*\n", text.replace("\r", "")):
        words = " ".join(line.strip() for line in block.split("\n") if line.strip())
        if words:
            paragraphs.append(words)
    return "\n\n".join(paragraphs)


def looks_like_keyword(line: str, version: int = 1) -> bool:
    """True when a line of text would be read as a keyword line (Money: ..., Choice: ...) in an event of this
    Version: (From: ... is one only in version 3)."""
    m = ce._KEY_LINE.match(line.strip())
    return bool(m and m.group(1).strip().lower() in ce.keywords_for(version))


def file_version(ev: ce.CustomEvent) -> int:
    """The Version: the event's file gets: the one it needs, and never lower than the one its writer gave it."""
    return max(ce.needed_version(ev), ev.version)


def _outcome_shape(o: ce.Outcome) -> tuple:
    return (o.weight, canonical(o.result), o.next.strip(), tuple(o.content), tuple(o.conditions),
            tuple((x.kind, x.a, x.b, x.target, x.name) for x in o.effects))


EMPTY_OUTCOME = _outcome_shape(ce.Outcome())


def shape(ev: ce.CustomEvent) -> tuple:
    """Everything the game reads of an event, so two events with the same shape are the same event."""
    pages = []
    for p in ev.pages:
        choices = [(c.label.strip(), tuple(_outcome_shape(o) for o in c.outcomes) or (EMPTY_OUTCOME,))
                   for c in p.choices]
        if len(choices) == 1 and not choices[0][0] and choices[0][1] == (EMPTY_OUTCOME,):
            choices = []
        pages.append((p.name.strip(), canonical(p.text), tuple(choices)))
    email = (ev.subject.strip(), ev.sender.strip()) if ev.kind == "email" else ()
    return (ev.title.strip(), ev.enabled, ev.example, tuple(ev.content), tuple(pages), ev.kind, email, ev.draw_weight,
            ev.natural)


# ---- Writing an event in the file format ---------------------------------------------------------------------------


@dataclass
class Written:
    text: str
    owners: dict[int, tuple | None] = field(default_factory=dict)  # line number (from 1) -> its part (None: the event)
    issues: list[tuple[tuple, str]] = field(default_factory=list)  # (part, why) the format cannot write as it is
    version: int = 1                                               # the event's Version: (its keywords)

    def add(self, line: str, part: tuple | None) -> None:
        self.text += line + "\n"
        self.owners[self.text.count("\n")] = part


def _wrap(paragraph: str, width: int = WRAP, version: int = 1) -> list[str]:
    """A paragraph as lines of at most `width` characters where it can be cut: only at a single space, never before
    words that would be read as a keyword line, so the lines read back as exactly this paragraph."""
    pieces, start = [], 0
    while len(paragraph) - start > width:
        cut = None
        for i in range(start + width, start, -1):
            if paragraph[i] == " " and paragraph[i - 1] != " " and i + 1 < len(paragraph) \
                    and paragraph[i + 1] != " " and not looks_like_keyword(paragraph[i + 1:], version):
                cut = i
                break
        if cut is None:
            break
        pieces.append(paragraph[start:cut])
        start = cut + 1
    pieces.append(paragraph[start:])
    return pieces


def _text_lines(out: Written, key: str, text: str, part: tuple, indent: str) -> None:
    paragraphs = canonical(text).split("\n\n")
    for i, paragraph in enumerate(paragraphs):
        pieces = _wrap(paragraph, version=out.version)
        if i == 0:
            out.add(f"{indent}{key}: {pieces[0]}".rstrip(), part)
        else:
            out.add("", part)
            if looks_like_keyword(paragraph, out.version):
                out.issues.append((part, T("custom_event_library.problem.keyword_paragraph",
                                           "a paragraph starts with \"{start}:\", which the file would read as a "
                                           "keyword line. Reword the start of that paragraph",
                                           start=paragraph.split(':', 1)[0])))
            out.add(indent + "    " + pieces[0], part)
        for piece in pieces[1:]:
            out.add(indent + "    " + piece, part)


def effect_line(x: ce.Effect) -> str:
    """One change as its line in the file format."""
    key = EFFECT_KEYWORD[x.kind]
    who = "everyone" if x.target == ce.TARGET_EVERYONE else "person"
    if x.kind in ("money", "food"):
        a, b = min(x.a, x.b), max(x.a, x.b)
        return f"{key}: {a:+d}" if a == b else f"{key}: {a} to {b}"
    if x.kind == "food_set":
        return f"{key}: set {x.a}"
    if x.kind in ce.STAT_SETS:
        return f"{key}: set {x.a} {who}"
    if x.kind in STATS:
        return f"{key}: {x.a:+d} {who}"
    if x.kind == "sick":
        return f"{key}: {SYMPTOM_NAMES.get(x.a, str(x.a))} {who}"
    if x.kind in ("cure", "promote"):
        return f"{key}: {who}"
    if x.kind in ("house_mess", "weeds"):
        return f"{key}: {x.a}"
    if x.kind == "presentation":
        return f"{key}: {PRESENTATION_WORDS.get(x.a, 'other')}"
    if x.kind in ("like", "dislike"):
        words = ce.like_words()
        return f"{key}: {words[x.a] if 0 <= x.a < len(words) else x.a} person"
    if x.kind == "age":
        return f"{key}: set {x.a} person" if x.b else f"{key}: {x.a:+d} person"
    if x.kind == "rename":
        return f"{key}: {x.name.strip() or 'random'} person"
    if x.kind == "hairstyle":
        return f"{key}: random person"
    if x.kind in ("adopt", "child"):
        return f"{key}: {next(k for k, v in ce.CHILD_SEXES.items() if v == x.b)} {x.a} house"
    return f"{key}: yes"


def write_event(ev: ce.CustomEvent, newline: str = "\n") -> Written:
    """The event in the file format (vf1_custom_events' docstring), with the part each line belongs to."""
    out = Written("", version=file_version(ev))
    out.add(f"Event: {ev.title.strip()}".rstrip(), None)          # the event's own lines: the Event tab
    if out.version > 1:
        out.add(f"Version: {out.version}", None)                   # older patchers leave it out (vf1_custom_events)
    if ev.kind == "email":
        out.add("Kind: email", None)
        for key, value in (("Subject", ev.subject), ("From", ev.sender)):
            if value.strip():
                out.add(f"{key}: {value.strip()}", None)
    if ev.draw_weight != 1:
        out.add(f"Draw weight: {ev.draw_weight}", None)
    if not ev.natural:
        out.add("Natural: no", None)
    if ev.example:
        out.add("Example: yes", None)
    out.add("Enabled: " + ("yes" if ev.enabled else "no"), None)
    if ev.content:
        out.add("Content: " + ", ".join(ev.content), None)
    for pi, page in enumerate(ev.pages):
        if pi:
            out.add("", (pi,))
            out.add(f"Page: {page.name.strip()}".rstrip(), (pi,))
        _text_lines(out, "Text", page.text, (pi,), "")
        for ci, c in enumerate(page.choices):
            label = c.label.strip()
            if label:
                out.add(f"Choice: {label}", (pi, ci))
            elif len(page.choices) > 1:
                out.add("Choice:", (pi, ci))          # an empty label among buttons: the check says so
            explicit = len(c.outcomes) > 1 or any(o.weight != 1 or o.content or o.conditions for o in c.outcomes)
            for oi, o in enumerate(c.outcomes):
                part = (pi, ci, oi)
                if explicit:
                    out.add(f"    Outcome: {o.weight}", part)
                    if o.content:
                        out.add("    Content: " + ", ".join(o.content), part)
                    for cond in o.conditions:
                        out.add(f"    If: {cond}", part)
                if canonical(o.result):
                    _text_lines(out, "Result", o.result, part, "    ")
                if o.next.strip():
                    out.add(f"    Next: {o.next.strip()}", part)
                for x in o.effects:
                    out.add("    " + effect_line(x), part)
    if newline != "\n":
        out.text = out.text.replace("\n", newline)
    return out


@dataclass
class Problem:
    part: tuple | None
    words: str

    def plain(self, ev: ce.CustomEvent) -> str:
        where = part_words(ev, self.part)
        return sentence(f"{capital(where)}: {self.words}" if self.part else self.words)


def check_event(ev: ce.CustomEvent) -> list[Problem]:
    """Every problem the patcher would find: the event is written in the file format and read back with
    vf1_custom_events.parse, as Enable/Disable Patches reads it."""
    written = write_event(ev)
    problems = [Problem(None, T("custom_event_library.problem.in_its_file",
                                "in its file, {why}. The editor cannot show that line, so Save will not write the "
                                "event over it: fix it in the file with a text editor, or use Save As... to keep your "
                                "changes as a new event", why=why.rstrip('.')))
                for why in ev.problems]
    problems += [Problem(part, why) for part, why in written.issues]
    parsed = ce.parse(written.text)
    if len(parsed) != 1:
        problems.append(Problem(None, T("custom_event_library.problem.not_one_event",
                                        "the event cannot be read back as one event")))
        return problems
    back = parsed[0]
    unwritable = {part for part, _why in written.issues}
    for problem in back.problems:
        m = re.match(r"line (\d+): (.*)$", problem, re.S)
        if m:
            part = written.owners.get(int(m.group(1)))
            if part not in unwritable:               # what follows from a line the format cannot write is said once
                problems.append(Problem(part, m.group(2)))
            continue
        part = None
        if problem.startswith("the first page"):
            part, problem = (0,), problem[len("the first page"):].lstrip(": ")
        else:
            for i, page in sorted(enumerate(ev.pages), key=lambda item: -len(item[1].name)):
                head = f"page {page.name.strip()}"
                if i and problem.startswith(head):
                    part, problem = (i,), problem[len(head):].lstrip(": ")
                    break
        problems.append(Problem(part, problem))
    if not problems and shape(complete(back)) != shape(ev):
        problems.append(Problem(None, T("custom_event_library.problem.read_differently",
                                        "something in this event would be read differently from its file; check "
                                        "the text of each page and outcome")))
    return problems


def chances_text(ev: ce.CustomEvent) -> str:
    """The chances of every outcome: each page, each button, each outcome's share and what it does."""
    lines = []
    for pi, page in enumerate(ev.pages):
        lines.append(capital(page_words(ev, pi)))
        for c in page.choices:
            lines.append(f"  {capital(button_words(c))}")
            conds = sorted({cond for o in c.outcomes for cond in o.conditions})
            for oi, o in enumerate(c.outcomes):
                line = f"    {percent(chance(c, oi)):>6}  {outcome_summary(o)}"
                if conds and not o.conditions:      # its share when the If: is not true
                    line += T("custom_event_library.chances.when_not", ", {chance} when {condition}",
                              chance=percent(chance(c, oi, available=False)),
                              condition=", ".join(condition_words(x, False) for x in conds))
                lines.append(line)
        lines.append("")
    return "\n".join(lines).rstrip("\n")


# ---- The library: the Custom Events folder -------------------------------------------------------------------------


def write_atomic(path: Path, payload: bytes) -> None:
    """`payload` into `path` through a temporary file in the same folder, moved over the old file.  The temporary file
    ends in .tmp, never .txt, so a leftover one (a crash between the write and the move) is never read as events."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".tmp-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


BACKUP_FOLDER = "Library Backups"
LOG_FOLDER = "Logs"
LOG_NAME = "Custom Event Library.txt"


def backup_path(path: Path, when: datetime.datetime | None = None) -> Path:
    """Where a copy of a library file is kept before it is written over: "Library Backups\\<file> <date and
    time>.bak", with " (2)", " (3)" and so on when that name is taken, so a backup is never written over."""
    stamp = (when or datetime.datetime.now()).strftime("%Y-%m-%d %H-%M-%S")
    folder = path.parent / BACKUP_FOLDER
    target = folder / f"{path.name} {stamp}.bak"
    n = 2
    while target.exists():
        target = folder / f"{path.name} {stamp} ({n}).bak"
        n += 1
    return target


def keep_backup(path: Path) -> Path | None:
    """A copy of `path` as it is now, in a backup of its own (older backups are kept), before it is written over;
    None when there is no file yet."""
    if not path.is_file():
        return None
    target = backup_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(target, path.read_bytes())
    return target


def write_with_backup(path: Path, payload: bytes) -> Path | None:
    """`payload` into `path`, atomically, after a copy of the old file is kept; the copy, or None (a new file)."""
    kept = keep_backup(path)
    write_atomic(path, payload)
    return kept


def log_path(folder: Path) -> Path:
    return Path(folder) / LOG_FOLDER / LOG_NAME


def log_change(folder: Path, words: str, when: datetime.datetime | None = None) -> bool:
    """One dated line in the library's log (UTF-8, Windows line ends).  False when it could not be written."""
    stamp = (when or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    path = log_path(folder)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="") as handle:
            handle.write(f"{stamp}  {words}\r\n")
    except OSError:
        return False
    return True


class ChangedOutside(ValueError):
    """The event's file was changed outside the library after the event was opened."""


class UnreadLines(ValueError):
    """The event's file holds lines the editor cannot read: writing the event again would lose them."""


def changed_outside(file: str) -> str:
    """ChangedOutside's words, shown in the window."""
    return T("custom_event_library.error.changed_outside",
             "{file} was changed outside the library after this event was opened", file=file)


@dataclass
class FileText:
    path: Path
    bom: bool
    text: str

    @property
    def newline(self) -> str:
        return "\r\n" if "\r\n" in self.text or not self.text else "\n"

    def lines(self) -> list[str]:
        return self.text.splitlines(keepends=True)

    def payload(self, text: str) -> bytes:
        return ("﻿" if self.bom else "").encode("utf-8") + text.encode("utf-8")


def read_file(path: Path) -> FileText:
    raw = Path(path).read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    return FileText(Path(path), bom, raw[3 if bom else 0:].decode("utf-8"))


def event_spans(text: str) -> list[tuple[int, int]]:
    """Each event's lines in its file (indexes from 0, the end not included): from its Event: line to the next event,
    without the blank lines and notes after it (they stay with the file)."""
    lines = text.splitlines(keepends=True)
    starts = [ev.line - 1 for ev in ce.parse(text)]
    spans = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(lines)
        while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1][:1] == "#"):
            end -= 1
        spans.append((start, end))
    return spans


@dataclass
class Entry:
    """One event in the library."""
    file: str
    index: int
    title: str
    problems: int
    enabled: bool

    def words(self) -> str:
        bits = [f"{self.title or T(NO_TITLE)}  ({self.file})"]
        if self.problems:
            bits.append(T("custom_event_library.entry.problems", "{count} problem(s)", count=self.problems))
        if not self.enabled:
            bits.append(T("custom_event_library.entry.off", "off"))
        return bits[0] + ("  - " + ", ".join(bits[1:]) if len(bits) > 1 else "")


def library_files(folder: Path | None) -> list[Path]:
    if folder is None or not Path(folder).is_dir():
        return []
    return sorted(Path(folder).glob("*.txt"), key=lambda p: p.name.lower())


def library_events(folder: Path | None) -> list[Entry]:
    """Every event of every .txt file in the folder, in the order the patcher reads them."""
    entries = []
    for path in library_files(folder):
        try:
            events = ce.parse(read_file(path).text, path.name)
        except (OSError, UnicodeDecodeError):
            entries.append(Entry(path.name, -1, path.stem, 1, False))
            continue
        for i, ev in enumerate(events):
            entries.append(Entry(path.name, i, ev.title, len(ev.problems), ev.enabled))
    return entries


def beyond_the_limit(entries: list[Entry], file: str, index: int) -> bool:
    """True when the event is on and passes every check, but comes after the first MAX_EVENTS such events: the
    patcher leaves it out (vf1_custom_events.compile_events), unless the player's content filters leave out some of
    the events before it."""
    usable = [(e.file, e.index) for e in entries if e.enabled and not e.problems]
    return (file, index) in usable[ce.MAX_EVENTS:]


@dataclass
class Source:
    """Where the open event came from: its file, its place in the file, and its lines as they were read."""
    file: str
    index: int
    lines: str
    shape: tuple
    backup: Path | None = None           # the copy of the file kept before the last save wrote over it


def read_event(folder: Path, file: str, index: int) -> tuple[ce.CustomEvent, Source]:
    """One event of a library file, ready to edit, and where it came from.  The problems the patcher found in the
    file's lines stay on the event (ev.problems): those lines are not in the editor, so the Check tab names them and
    Save refuses to write the event over them (UnreadLines)."""
    text = read_file(Path(folder) / file).text
    events = ce.parse(text, file)
    spans = event_spans(text)
    if not 0 <= index < len(events):
        raise ChangedOutside(T("custom_event_library.error.no_longer_holds", "{file} no longer holds that event",
                               file=file))
    ev = complete(copy.deepcopy(events[index]))
    all_lines = text.splitlines()

    def quoted(problem: str) -> str:                  # 'line 5: ...' -> 'line 5 ("Mony: 50"): ...'
        m = re.match(r"line (\d+): ", problem)
        if m and 0 < int(m.group(1)) <= len(all_lines):
            return f"line {m.group(1)} (\"{all_lines[int(m.group(1)) - 1].strip()}\"): {problem[m.end():]}"
        return problem

    ev.problems = [quoted(p) for p in events[index].problems]
    start, end = spans[index]
    return ev, Source(file, index, "".join(text.splitlines(keepends=True)[start:end]), shape(ev))


def event_block(ev: ce.CustomEvent, source: Source | None, newline: str) -> str:
    """The event's lines for its file: the lines it was read from when it is unchanged (byte for byte), else written
    again."""
    if source is not None and shape(ev) == source.shape:
        return source.lines
    return write_event(ev, newline).text


def save_in_file(folder: Path, ev: ce.CustomEvent, source: Source) -> Source:
    """The event written over its own lines of its file; the file's other lines stay as they are."""
    f = read_file(Path(folder) / source.file)
    spans = event_spans(f.text)
    lines = f.lines()
    if source.index >= len(spans):
        raise ChangedOutside(changed_outside(source.file))
    start, end = spans[source.index]
    if "".join(lines[start:end]) != source.lines:
        raise ChangedOutside(changed_outside(source.file))
    if ev.problems and shape(ev) != source.shape:
        raise UnreadLines(T("custom_event_library.error.unread_lines",
                            "{file} holds {count} line(s) of this event that the editor cannot read (they are on the "
                            "Check tab), and saving would lose them", file=source.file, count=len(ev.problems)))
    block = event_block(ev, source, f.newline)
    text = "".join(lines[:start]) + block + "".join(lines[end:])
    kept = write_with_backup(f.path, f.payload(text))
    return Source(source.file, source.index, block, shape(ev), kept)


def add_to_file(folder: Path, ev: ce.CustomEvent, file: str) -> Source:
    """The event added at the end of a file (a new file when there is none)."""
    path = Path(folder) / file
    if path.exists():
        f = read_file(path)
        newline = f.newline
        index = len(ce.parse(f.text))
        text = f.text
        if text and not text.endswith(("\n", "\r")):
            text += newline
        if text.strip():
            text += newline
    else:
        f = FileText(path, False, "")
        newline, index, text = "\r\n", 0, ""
    block = write_event(ev, newline).text
    kept = write_with_backup(path, f.payload(text + block))
    return Source(file, index, block, shape(ev), kept)


def _recycle(paths: list[Path]) -> None:
    import vf1_translations
    vf1_translations.recycle(paths)


class PartlyDeleted(OSError):
    """The file went to the Recycle Bin, but its other events could not be put back in its place."""


def delete_from_file(folder: Path, source: Source, recycle=None) -> tuple[bool, Path | None]:
    """The event out of its file: the file goes to the Recycle Bin, and when it held other events too they are
    written back without this one.  (True when the file is gone, as it held only this event; the backup of the file
    as it was.)

    The other events are written to a temporary .tmp file first, then the file goes to the Recycle Bin, then the
    temporary file is moved into its place.  A failed write or a refused Recycle Bin leaves the file as it was (an
    OSError); a failed move after the file went to the Recycle Bin raises PartlyDeleted, saying where the other
    events are, so the player is never told the file was left in place when it was not."""
    recycle = recycle or RECYCLE
    f = read_file(Path(folder) / source.file)
    spans = event_spans(f.text)
    lines = f.lines()
    if source.index >= len(spans) or "".join(lines[spans[source.index][0]:spans[source.index][1]]) != source.lines:
        raise ChangedOutside(changed_outside(source.file))
    start, end = spans[source.index]
    kept = keep_backup(f.path)
    if len(spans) == 1:
        recycle([f.path])
        return True, kept
    rest = lines[:start] + lines[end:]
    while start < len(rest) and start > 0 and not rest[start].strip() and not rest[start - 1].strip():
        del rest[start]                       # no second empty line where the event was
    fd, temp = tempfile.mkstemp(prefix=".tmp-", suffix=".tmp", dir=str(f.path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(f.payload("".join(rest)))
            handle.flush()
            os.fsync(handle.fileno())
        recycle([f.path])
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    try:
        os.replace(temp, f.path)
    except OSError as exc:
        raise PartlyDeleted(T("custom_event_library.error.partly_deleted",
                              "{file} went to the Recycle Bin, but its other events could not be put back in its "
                              "place ({error}). They are in {temp} in the Custom Events folder, and the whole file "
                              "as it was is in the Recycle Bin and in {backups}", file=source.file, error=exc,
                              temp=Path(temp).name, backups=BACKUP_FOLDER)) from exc
    return False, kept


def file_stem(name: str) -> str:
    """A file name from a title: letters (accented ones too), digits, spaces, - and _ (at most 64), or "Custom
    Event".  Nothing Windows refuses in a file name is kept, and a name Windows keeps for a device gets " Event"."""
    stem = re.sub(r"\s+", " ", re.sub(r"[^\w -]+", " ", name)).strip(" .")[:64].strip(" .")
    if stem.split(".")[0].upper() in WINDOWS_DEVICE_NAMES:
        stem += " Event"
    return stem or "Custom Event"


WINDOWS_DEVICE_NAMES = frozenset({"CON", "PRN", "AUX", "NUL"} | {f"COM{n}" for n in range(1, 10)}
                                 | {f"LPT{n}" for n in range(1, 10)})


def example_path(folder: Path | None) -> Path:
    """The shipped example: in the library's folder, else the patcher's own Custom Events folder."""
    if folder is not None and (Path(folder) / EXAMPLE_NAME).is_file():
        return Path(folder) / EXAMPLE_NAME
    return ce.default_folder() / EXAMPLE_NAME


def example_event(folder: Path | None) -> ce.CustomEvent:
    """The shipped example's event as a new event of the player's: on, and no longer marked as the example."""
    events = ce.parse(read_file(example_path(folder)).text)
    if not events:
        raise ValueError(T("custom_event_library.error.example_empty", "the example file holds no event"))
    ev = complete(copy.deepcopy(events[0]))
    ev.problems, ev.file, ev.example, ev.enabled = [], "", False, True
    return ev


def import_events(path: Path) -> list[ce.CustomEvent]:
    """The events of a file, ready to edit; ValueError when it holds none."""
    events = ce.parse(read_file(path).text, Path(path).name)
    if not events:
        raise ValueError(T("custom_event_library.error.no_event_line", "it has no Event: line"))
    out = []
    for ev in events:
        ev = complete(copy.deepcopy(ev))
        ev.problems, ev.file = [], ""
        out.append(ev)
    return out


# The dialogs, replaced in the tests.
ASK_YES_NO = messagebox.askyesno
ASK_YES_NO_CANCEL = messagebox.askyesnocancel
SHOW_INFO = messagebox.showinfo
SHOW_ERROR = messagebox.showerror
ASK_STRING = scroll_both.ask_string           # a question box with both scroll bars
ASK_OPEN = filedialog.askopenfilename
ASK_SAVE = filedialog.asksaveasfilename
RECYCLE = _recycle


# ---- The window ----------------------------------------------------------------------------------------------------


class ScrollingTab(ttk.Frame):
    """A tab whose page scrolls both ways once the window is smaller than the page (never a tall page); both bars
    are always shown (the owner, 2026-12-12)."""

    def __init__(self, notebook: ttk.Notebook, text: str) -> None:
        outer = ttk.Frame(notebook)
        notebook.add(outer, text=text)
        canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0)
        canvas.pack(side="left", fill="both", expand=True)

        def show(bar) -> None:
            bar.pack(side="right", fill="y", before=canvas)

        vertical = AutoScrollbar(outer, show, lambda bar: bar.pack_forget(), orient="vertical",
                                 command=canvas.yview)
        canvas.configure(yscrollcommand=vertical.set)
        vertical.place_now()                    # both bars always shown, grayed while the page fits
        horizontal_bar(canvas)
        super().__init__(canvas, padding=8)
        item = canvas.create_window(0, 0, window=self, anchor="nw")
        self.canvas = canvas

        def fit(_event=None) -> None:
            canvas.itemconfigure(item, width=max(canvas.winfo_width(), self.winfo_reqwidth()))
            canvas.configure(scrollregion=(0, 0, max(canvas.winfo_width(), self.winfo_reqwidth()),
                                           self.winfo_reqheight()))

        self.bind("<Configure>", fit, add="+")
        canvas.bind("<Configure>", fit, add="+")
        canvas.bind("<MouseWheel>", self._wheel, add="+")
        self.bind("<MouseWheel>", self._wheel, add="+")

    def _wheel(self, event) -> None:
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


def window_size(screen_width: int, screen_height: int) -> tuple[int, int, tuple[int, int]]:
    """The window's size and its smallest size: never bigger than the screen (less the taskbar's room); on a small
    screen every tab scrolls instead."""
    room_w, room_h = max(320, screen_width - 80), max(240, screen_height - 120)
    width, height = min(WIDTH, room_w), min(HEIGHT, room_h)
    return width, height, (min(MIN_WIDTH, width), min(MIN_HEIGHT, height))


def open_library(parent: tk.Misc, folder: Path, on_close=None) -> tk.Toplevel:
    """The window, for the Custom Events folder `folder`."""
    window = tk.Toplevel(parent)
    window.title(T(TITLE))
    try:
        window.transient(parent.winfo_toplevel())
    except tk.TclError:
        pass
    width, height, least = window_size(window.winfo_screenwidth(), window.winfo_screenheight())
    window.geometry(f"{width}x{height}")
    window.minsize(*least)
    window.resizable(True, True)
    window.library = Library(window, Path(folder), on_close)
    return window


class Library:
    def __init__(self, window: tk.Toplevel, folder: Path, on_close=None) -> None:
        self.window = window
        self.folder = folder
        self.on_close = on_close
        self.ev = new_event()
        self.source: Source | None = None
        self.dirty = False
        self.part: tuple = (0,)
        self.effect_index: int | None = None
        self.problems: list[Problem] = []
        self.library: list[Entry] = []
        self._loading = False
        self._job = None
        self._closed = False
        base = tkfont.nametofont("TkDefaultFont")
        self.fonts = {"label": base.copy(), "heading": base.copy()}
        self.fonts["label"].configure(weight="bold")
        self.fonts["heading"].configure(weight="bold")
        style = ttk.Style(window)
        style.configure("Library.Treeview", rowheight=base.metrics("linespace") + 6)

        outer = ttk.Frame(window, padding=10)
        outer.pack(fill="both", expand=True)
        self._build_top(outer)
        self._build_bottom(outer)
        panes = ttk.PanedWindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True, pady=(6, 0))
        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, weight=2)
        panes.add(right, weight=3)
        self._build_tree(left)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        self._tab_event()
        self._tab_text()
        self._tab_next()
        self._tab_effects()
        self._tab_check()
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Escape>", lambda _e: self.close())
        self.list_library()
        self.load_event(new_event(), None)
        # Held as the patcher's other windows are: the window behind stays inert while this one is open.
        self._grab_before = None
        try:
            self._grab_before = window.grab_current()
            window.grab_set()
        except tk.TclError:
            pass

    # ---- layout ----

    def _build_top(self, outer) -> None:
        top = ttk.Frame(outer)
        top.pack(fill="x")
        intro = ttk.Label(top, text=T(INTRO), justify="left", wraplength=MIN_WIDTH - 60)
        intro.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
        top.bind("<Configure>", lambda e: intro.configure(wraplength=max(300, e.width - 8)), add="+")
        ttk.Label(top, text=T("custom_event_library.folder", "Folder:")).grid(row=1, column=0, sticky="w")
        self.folder_var = tk.StringVar(master=self.window, value=str(self.folder))
        ttk.Entry(top, textvariable=self.folder_var, state="readonly", width=40).grid(
            row=1, column=1, sticky="we", padx=(4, 12))
        ttk.Label(top, text=T("custom_event_library.event_in_library", "Event in the library:")).grid(
            row=1, column=2, sticky="w")
        self.event_box = ttk.Combobox(top, state="readonly", width=44)
        self.event_box.grid(row=1, column=3, sticky="we", padx=(4, 0))
        top.columnconfigure(1, weight=1)
        top.columnconfigure(3, weight=1)

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(6, 0))
        self.buttons = {}
        for words, command in ((W("custom_event_library.button.new", "New"), self.new),
                               (W("custom_event_library.button.open", "Open"), self.open_selected),
                               (W("custom_event_library.button.save", "Save"), self.save),
                               (W("custom_event_library.button.save_as", "Save As..."), self.save_as),
                               (W("custom_event_library.button.duplicate", "Duplicate"), self.duplicate),
                               (W("custom_event_library.button.delete", "Delete..."), self.delete),
                               (W("custom_event_library.button.import", "Import..."), self.import_event),
                               (W("custom_event_library.button.export", "Export..."), self.export_event),
                               (W("custom_event_library.button.from_example", "New from the Example Event"),
                                self.new_from_example)):
            self.buttons[str(words)] = ttk.Button(buttons, text=T(words), command=command)   # by its English
        self.button_holder = buttons
        self.button_frames: list[ttk.Frame] = []
        self.button_rows = 0
        buttons.bind("<Configure>", lambda e: self._flow_buttons(e.width), add="+")
        self._flow_buttons(WIDTH)
        # The game's popups always scroll: only the text limits count (vf1_custom_events' MAX_ values).
        self.scrolling_label = ttk.Label(outer, text=T(SCROLLING, game=GAME_NAME))
        self.scrolling_label.pack(anchor="e", pady=(4, 0))

    def _flow_buttons(self, width: int) -> None:
        """The buttons in a row, carried on in a second row when the window is too narrow (never cut off)."""
        rows: list[list[ttk.Button]] = [[]]
        used = 0
        for button in self.buttons.values():
            need = button.winfo_reqwidth() + 4
            if rows[-1] and used + need > max(width, 1):
                rows.append([])
                used = 0
            rows[-1].append(button)
            used += need
        if len(rows) == self.button_rows and all(
                str(b.pack_info().get("in", "")) == str(self.button_frames[i]) for i, row in enumerate(rows)
                for b in row):
            return                                            # already laid out so
        for button in self.buttons.values():
            button.pack_forget()
        while len(self.button_frames) < len(rows):
            frame = ttk.Frame(self.button_holder)
            frame.pack(fill="x", anchor="w")
            self.button_frames.append(frame)
        for i, row in enumerate(rows):
            for button in row:
                button.pack(in_=self.button_frames[i], side="left", padx=(0, 4), pady=(0, 2))
                button.lift()                    # above its row's frame, made after it
        self.button_rows = len(rows)

    def _build_bottom(self, outer) -> None:
        bottom = ttk.Frame(outer)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        self.status = ttk.Label(bottom, text="", justify="left")
        self.status.pack(side="left", fill="x", expand=True)
        bottom.bind("<Configure>", lambda e: self.status.configure(wraplength=max(200, e.width - 200)), add="+")
        ttk.Button(bottom, text=T("custom_event_library.close", "Close"), command=self.close).pack(side="right")
        ttk.Button(bottom, text=T("custom_event_library.help_button", "Help"), command=self.show_help).pack(
            side="right", padx=(0, 6))

    def show_help(self) -> tk.Toplevel:
        """The Help, in a window of its own that scrolls (a message box would run off a small screen)."""
        old = getattr(self, "help_window", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        top = tk.Toplevel(self.window)
        top.title(T("custom_event_library.help_title", "{title}: Help", title=T(TITLE)))
        top.transient(self.window)
        width, height, _least = window_size(top.winfo_screenwidth(), top.winfo_screenheight())
        top.geometry(f"{min(640, width)}x{min(560, height)}")
        # The window's page, both scroll bars always shown, and resizable (the owner, 2026-12-12); the text has its own.
        frame = window_page(top, padding=10)
        scroll_both.always_resizable(top)
        ttk.Button(frame, text=T("custom_event_library.ok", "OK"), command=top.destroy).pack(side="bottom", anchor="e",
                                                                                         pady=(8, 0))
        holder, box = scroll_both.scrolled(frame, tk.Text, wrap="word", relief="flat", padx=6, pady=6, width=60,
                                           height=20)
        holder.pack(side="left", fill="both", expand=True)
        box.tag_configure("heading", font=self.fonts["heading"])
        for i, part in enumerate(T(HELP_TEXT, **help_values()).split("\n\n")):
            heading, _, body = part.partition("\n")
            box.insert("end", ("\n\n" if i else "") + heading + "\n", "heading")
            box.insert("end", body)
        box.configure(state="disabled")
        top.bind("<Escape>", lambda _e: top.destroy())
        top.bind("<Return>", lambda _e: top.destroy())
        self.help_window = top
        self.help_box = box
        return top

    def _build_tree(self, left) -> None:
        ttk.Label(left, text=T("custom_event_library.the_event", "The event"), font=self.fonts["label"]).pack(
            anchor="w")
        tools = ttk.Frame(left)
        tools.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(tools, text=T("custom_event_library.add_part", "Add a part after this one"),
                   command=self.add_part).pack(side="left")
        ttk.Button(tools, text=T("custom_event_library.delete_part", "Delete this part..."),
                   command=self.delete_part).pack(side="left", padx=(6, 0))
        holder = ttk.Frame(left)
        holder.pack(fill="both", expand=True, pady=(4, 0))
        self.tree = ttk.Treeview(holder, show="tree", selectmode="browse", style="Library.Treeview")
        bar = scroll_both.AlwaysScrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        horizontal_bar(self.tree)
        self.tree.column("#0", width=380, minwidth=600, stretch=True)
        self.tree.bind("<<TreeviewSelect>>", self._tree_selected)

    def _tab_event(self) -> None:
        page = ScrollingTab(self.tabs, T(EVENT_TAB))
        self.event_page = page
        ttk.Label(page, text=T("custom_event_library.event.title", "Title (shown at the top of every popup):")).grid(
            row=0, column=0, sticky="w")
        self.title_var = tk.StringVar(master=self.window)
        ttk.Entry(page, textvariable=self.title_var, width=50).grid(row=1, column=0, sticky="we")
        self.title_var.trace_add("write", lambda *_: self._title_changed())
        self.title_count = ttk.Label(page, text="")
        self.title_count.grid(row=2, column=0, sticky="w")
        how = ttk.Frame(page)
        how.grid(row=3, column=0, sticky="w", pady=(10, 0))
        ttk.Label(how, text=T("custom_event_library.event.how", "How it comes:")).grid(row=0, column=0, sticky="w")
        self.kind_var = tk.StringVar(master=self.window, value="popup")
        self.subject_var = tk.StringVar(master=self.window)
        self.from_var = tk.StringVar(master=self.window)
        for column, kind in enumerate(ce.KINDS, 1):
            ttk.Radiobutton(how, text=T(KIND_NAMES[kind]), variable=self.kind_var, value=kind,
                            command=self._header_changed).grid(row=0, column=column, sticky="w", padx=(6, 0))
        self.email_entries = []
        for row, (words, var) in enumerate(((T("custom_event_library.event.subject", "Subject:"), self.subject_var),
                                            (T("custom_event_library.event.from", "From:"), self.from_var)), 1):
            ttk.Label(how, text=words).grid(row=row, column=0, sticky="w", pady=(4, 0))
            entry = ttk.Entry(how, textvariable=var, width=40)
            entry.grid(row=row, column=1, columnspan=2, sticky="we", padx=(6, 0), pady=(4, 0))
            self.email_entries.append(entry)
            var.trace_add("write", lambda *_: self._header_changed())
        self.draw_var = tk.StringVar(master=self.window)
        ttk.Label(how, text=T("custom_event_library.event.draw_weight", "Draw weight (1 to {most}):",
                              most=f"{ce.MAX_DRAW_WEIGHT:,}")).grid(row=3, column=0, sticky="w", pady=(4, 0))
        ttk.Spinbox(how, from_=1, to=ce.MAX_DRAW_WEIGHT, textvariable=self.draw_var, width=8).grid(
            row=3, column=1, sticky="w", padx=(6, 0), pady=(4, 0))
        self.draw_var.trace_add("write", lambda *_: self._header_changed())
        self.natural_var = tk.BooleanVar(master=self.window, value=True)
        ttk.Checkbutton(how, text=T("custom_event_library.event.natural", "Can come by itself (with More Events)"),
                        variable=self.natural_var, command=self._header_changed).grid(row=4, column=0, columnspan=3,
                                                                                      sticky="w", pady=(4, 0))
        self.enabled_var = tk.BooleanVar(master=self.window, value=True)
        ttk.Checkbutton(page, text=T("custom_event_library.event.on", "On: the patcher puts this event in the game"),
                        variable=self.enabled_var, command=self._enabled_changed).grid(row=4, column=0, sticky="w",
                                                                                       pady=(10, 0))
        self.example_note = ttk.Label(page, text="", justify="left", wraplength=500)
        self.example_note.grid(row=5, column=0, sticky="w")
        ttk.Label(page, text=T("custom_event_library.event.filters",
                               "Content filters this event touches (when the player ticks one in the patcher, the "
                               "event is left out):"), justify="left", wraplength=500).grid(
            row=6, column=0, sticky="w", pady=(10, 2))
        holder, self.filter_list = scrolled_listbox(page, selectmode="multiple", height=8, width=60,
                                                    exportselection=False)
        holder.grid(row=7, column=0, sticky="we")
        for fid, words in ce.FILTERS.items():
            self.filter_list.insert("end", f"{fid}  {T(words)}")
        self.filter_list.bind("<<ListboxSelect>>", lambda _e: self._filters_changed())
        self.file_label = ttk.Label(page, text="", justify="left", wraplength=500)
        self.file_label.grid(row=8, column=0, sticky="w", pady=(10, 0))
        ttk.Label(page, justify="left", wraplength=500, text=T(
            "custom_event_library.event.by_itself",
            "You can always pick this event in the game. It can also come by itself when \"My custom events also come by "
            "themselves\" is on.")).grid(row=9, column=0, sticky="w", pady=(12, 0))
        page.columnconfigure(0, weight=1)

    def _tab_text(self) -> None:
        page = ScrollingTab(self.tabs, T(TEXT_TAB))
        self.text_page = page
        self.part_label = ttk.Label(page, text="", font=self.fonts["label"])
        self.part_label.pack(anchor="w")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text=T("custom_event_library.text.page_name", "Name of this page:")).pack(side="left")
        self.name_var = tk.StringVar(master=self.window)
        self.name_entry = ttk.Entry(row, textvariable=self.name_var, width=24)
        self.name_entry.pack(side="left", padx=(4, 4))
        self.rename_button = ttk.Button(row, text=T("custom_event_library.text.rename", "Rename"),
                                        command=self.rename_part)
        self.rename_button.pack(side="left")
        self.name_row = row

        which = ttk.Frame(page)
        which.pack(fill="x", pady=(8, 0))
        self.text_heading = ttk.Label(which, text=T(TEXT_SHOWN))
        self.text_heading.pack(side="left")
        self.insert_button = ttk.Menubutton(which, text=T("custom_event_library.text.insert", "Insert"))
        self.insert_button.pack(side="right")
        self.insert_menu = tk.Menu(self.insert_button, tearoff=False)
        self.insert_menu.add_command(label=T("custom_event_library.text.insert_name", "The family member's first name"),
                                     command=lambda: self.insert("{name}"))
        self.insert_button["menu"] = self.insert_menu

        holder = ttk.Frame(page)
        holder.pack(fill="x", pady=(6, 0))
        box = tk.Text(holder, wrap="word", height=10, width=60, padx=6, pady=6, borderwidth=1, relief="solid",
                      undo=True)
        scroll_both.bars(box, holder)                   # both bars, always shown
        box.bind("<<Modified>>", self._text_modified)
        self.text_box = box
        self.chars_label = ttk.Label(page, text="")
        self.chars_label.pack(anchor="w", pady=(2, 0))
        ttk.Label(page, text=T("custom_event_library.text.paragraphs", "An empty line starts a new paragraph; the "
                               "lines of one paragraph are joined into one."),
                  justify="left", wraplength=500).pack(anchor="w")

        ttk.Label(page, text=T("custom_event_library.text.fits", "Fits on the screen (the popup this part is in):"),
                  font=self.fonts["label"]).pack(anchor="w", pady=(10, 2))
        self.fit_frame = ttk.Frame(page)
        self.fit_frame.pack(fill="x")
        self.fit_rows: dict[str, tuple[ttk.Progressbar, ttk.Label]] = {}

    def _tab_next(self) -> None:
        page = ScrollingTab(self.tabs, T(NEXT_TAB))
        self.next_page = page
        # A page: its buttons.
        self.buttons_frame = ttk.Frame(page)
        ttk.Label(self.buttons_frame, justify="left", wraplength=500, text=T(
            "custom_event_library.next.buttons",
            "The buttons of this page, up to {count}. With no button of your own, the popup has one OK "
            "button. Click a button in the tree to give it outcomes.", count=ce.MAX_CHOICES)).pack(anchor="w")
        self.next_button_rows = ttk.Frame(self.buttons_frame)
        self.next_button_rows.pack(fill="x", pady=(6, 0))
        actions = ttk.Frame(self.buttons_frame)
        actions.pack(fill="x", pady=(6, 0))
        self.add_button_button = ttk.Button(actions, text=T("custom_event_library.next.add_button", "Add a button"),
                                            command=self.add_button)
        self.add_button_button.pack(side="left")
        self.remove_button_button = ttk.Button(actions, text=T("custom_event_library.next.remove_button",
                                                               "Remove the last button"), command=self.remove_button)
        self.remove_button_button.pack(side="left", padx=(6, 0))
        # A button: its words and its outcomes.
        self.outcomes_frame = ttk.Frame(page)
        words = ttk.Frame(self.outcomes_frame)
        words.pack(fill="x")
        ttk.Label(words, text=T("custom_event_library.next.button_words", "Words on the button:")).pack(side="left")
        self.label_var = tk.StringVar(master=self.window)
        self.label_entry = ttk.Entry(words, textvariable=self.label_var, width=40)
        self.label_entry.pack(side="left", padx=(4, 0))
        self.label_var.trace_add("write", lambda *_: self._label_changed())
        self.label_count = ttk.Label(self.outcomes_frame, text="")
        self.label_count.pack(anchor="w")
        ttk.Label(self.outcomes_frame, justify="left", wraplength=500, text=T(
            "custom_event_library.next.outcomes",
            "The outcomes of this button. When it is clicked the game picks one at random: a bigger weight is "
            "picked more often.")).pack(anchor="w", pady=(6, 0))
        holder = ttk.Frame(self.outcomes_frame)
        holder.pack(fill="x", pady=(6, 0))
        columns = ("outcome", "weight", "chance", "next")
        self.outcome_table = ttk.Treeview(holder, columns=columns, show="headings", height=6, selectmode="browse",
                                          style="Library.Treeview")
        for col, heading, width in (("outcome", W("custom_event_library.column.outcome", "Outcome"), 240),
                                    ("weight", W("custom_event_library.column.weight", "Weight"), 60),
                                    ("chance", W("custom_event_library.column.chance", "Chance"), 70),
                                    ("next", W("custom_event_library.column.next", "Then goes to"), 130)):
            self.outcome_table.heading(col, text=T(heading))
            self.outcome_table.column(col, width=width, minwidth=width, stretch=col == "outcome")
        bar = scroll_both.AlwaysScrollbar(holder, orient="vertical", command=self.outcome_table.yview)
        self.outcome_table.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.outcome_table.pack(side="left", fill="x", expand=True)
        horizontal_bar(self.outcome_table)
        self.outcome_table.bind("<Double-1>", self._outcome_opened)
        actions = ttk.Frame(self.outcomes_frame)
        actions.pack(fill="x", pady=(6, 0))
        ttk.Button(actions, text=T("custom_event_library.next.add_outcome", "Add an outcome"),
                   command=self.add_outcome).pack(side="left")
        ttk.Button(actions, text=T("custom_event_library.next.remove_outcome", "Remove the chosen outcome"),
                   command=self.remove_outcome).pack(side="left", padx=(6, 0))
        # An outcome: its weight and where it goes.
        self.way_frame = ttk.Frame(page)
        form = ttk.Frame(self.way_frame)
        form.pack(fill="x")
        ttk.Label(form, text=T("custom_event_library.next.weight", "Weight:")).grid(row=0, column=0, sticky="w")
        self.weight_var = tk.StringVar(master=self.window)
        ttk.Spinbox(form, from_=1, to=ce.MAX_WEIGHT, textvariable=self.weight_var, width=7).grid(
            row=0, column=1, sticky="w", padx=(4, 12))
        self.weight_var.trace_add("write", lambda *_: self._weight_changed())
        self.chance_label = ttk.Label(form, text="")
        self.chance_label.grid(row=0, column=2, sticky="w")
        ttk.Label(form, text=T("custom_event_library.next.goes_to", "Then goes to:")).grid(row=1, column=0, sticky="w",
                                                                                         pady=(6, 0))
        self.next_box = ttk.Combobox(form, state="readonly", width=30)
        self.next_box.grid(row=1, column=1, columnspan=2, sticky="w", padx=(4, 0), pady=(6, 0))
        self.next_box.bind("<<ComboboxSelected>>", lambda _e: self._next_changed())
        ttk.Label(self.way_frame, justify="left", wraplength=500, text=T(
            "custom_event_library.next.weight_help",
            "A weight from 1 to {most}. After its own popup and changes, the outcome can go on to "
            "another page; pages never lead back to an earlier one.", most=f"{ce.MAX_WEIGHT:,}")).pack(anchor="w",
                                                                                                    pady=(8, 0))

    def _tab_effects(self) -> None:
        page = ScrollingTab(self.tabs, T(CHANGES_TAB))
        self.effects_page = page
        self.effects_note = ttk.Label(page, justify="left", wraplength=500, text="")
        self.effects_note.pack(anchor="w")
        holder, self.effect_list = scrolled_listbox(page, height=6, width=70, exportselection=False)
        holder.pack(fill="x", pady=(6, 0))
        self.effect_list.bind("<<ListboxSelect>>", self._effect_selected)
        actions = ttk.Frame(page)
        actions.pack(fill="x", pady=(6, 0))
        self.add_effect_button = ttk.Menubutton(actions, text=T("custom_event_library.changes.add", "Add a change"))
        self.add_effect_button.pack(side="left")
        self.add_effect_menu = tk.Menu(self.add_effect_button, tearoff=False)
        for kind in EFFECT_ORDER:
            self.add_effect_menu.add_command(label=T(EFFECT_NAMES[kind]), command=lambda k=kind: self.add_effect(k))
        self.add_effect_button["menu"] = self.add_effect_menu
        ttk.Button(actions, text=T("custom_event_library.changes.remove", "Remove"), command=self.remove_effect).pack(
            side="left", padx=(6, 0))
        ttk.Button(actions, text=T("custom_event_library.changes.move_up", "Move up"),
                   command=lambda: self.move_effect(-1)).pack(side="left", padx=(6, 0))
        ttk.Button(actions, text=T("custom_event_library.changes.move_down", "Move down"),
                   command=lambda: self.move_effect(1)).pack(side="left", padx=(6, 0))
        self.effect_warning = ttk.Label(page, text="", foreground=RED, font=self.fonts["label"], wraplength=500)
        self.effect_warning.pack(anchor="w", pady=(6, 0))
        self.effect_form = ttk.Frame(page)
        self.effect_form.pack(fill="x", pady=(4, 0))
        ttk.Label(page, text=T("custom_event_library.changes.filters", "Content filters this outcome alone touches "
                               "(a ticked one drops only this outcome):"),
                  justify="left", wraplength=500).pack(anchor="w", pady=(12, 2))
        holder, self.outcome_filter_list = scrolled_listbox(page, selectmode="multiple", height=6, width=60,
                                                            exportselection=False)
        holder.pack(fill="x")
        for fid, words in ce.FILTERS.items():
            self.outcome_filter_list.insert("end", f"{fid}  {T(words)}")
        self.outcome_filter_list.bind("<<ListboxSelect>>", lambda _e: self._outcome_filters_changed())

    def _tab_check(self) -> None:
        page = ScrollingTab(self.tabs, T(CHECK_TAB))
        self.check_page = page
        self.check_status = ttk.Label(page, text="", font=self.fonts["label"], wraplength=500, justify="left")
        self.check_status.pack(anchor="w")
        ttk.Label(page, text=T("custom_event_library.check.click", "Click a problem to go to its part.")).pack(
            anchor="w")
        holder = ttk.Frame(page)
        holder.pack(fill="x", pady=(4, 0))
        problems = tk.Text(holder, wrap="word", height=8, width=60, padx=6, pady=6, borderwidth=1, relief="solid",
                           cursor="hand2")
        scroll_both.bars(problems, holder)              # both bars, always shown
        problems.configure(state="disabled")
        self.problem_box = problems

        ttk.Label(page, text=T("custom_event_library.check.chances", "The chances of every outcome"),
                  font=self.fonts["heading"]).pack(anchor="w", pady=(12, 2))
        holder = ttk.Frame(page)
        holder.pack(fill="x", pady=(4, 0))
        table = tk.Text(holder, wrap="none", height=16, width=60, padx=6, pady=6, borderwidth=1, relief="solid")
        bar = scroll_both.AlwaysScrollbar(holder, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=bar.set, state="disabled", font=("Consolas", 10))
        bar.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        horizontal_bar(table)
        self.chances_box = table

    # ---- loading and showing ----

    def load_event(self, ev: ce.CustomEvent, source: Source | None, dirty: bool = False) -> None:
        self.ev = complete(ev)
        self.source = source
        self.dirty = dirty
        self.part = (0,)
        self.effect_index = None
        self._loading = True
        try:
            self.title_var.set(ev.title)
            self.kind_var.set(ev.kind)
            self.subject_var.set(ev.subject)
            self.from_var.set(ev.sender)
            self.draw_var.set(str(ev.draw_weight))
            self.natural_var.set(ev.natural)
            self._show_header()
            self.enabled_var.set(ev.enabled)
            self._select_filters(self.filter_list, ev.content)
        finally:
            self._loading = False
        self.example_note.configure(text=T("custom_event_library.event.example", "This is the shipped example: the "
                                           "patcher leaves it out while it is off.") if ev.example else "")
        self.refresh_now()
        self.show_part()

    def changed(self) -> None:
        self.dirty = True
        self.schedule_refresh()

    def schedule_refresh(self) -> None:
        if self._closed:
            return
        if self._job is not None:
            self.window.after_cancel(self._job)
        self._job = self.window.after(300, self.refresh_now)

    def refresh_now(self) -> None:
        """Every check again: the tree, the problems, the chances, the fit meter and the status line."""
        if self._job is not None:
            try:
                self.window.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        if self._closed:
            return
        self.problems = check_event(self.ev)
        self.show_tree()
        self.show_problems()
        self.show_chances()
        self.show_fit()
        self.show_outcome_table()
        self.show_status()
        self.title_count.configure(text=T(CHARACTERS, used=len(self.ev.title.strip()), limit=ce.MAX_TITLE),
                                   foreground=RED if len(self.ev.title.strip()) > ce.MAX_TITLE else "")
        where = self.source.file if self.source else T(NOT_SAVED)
        self.file_label.configure(text=T("custom_event_library.event.kept_in", "Kept in the file: {file}", file=where))

    def name(self) -> str:
        return f"{self.ev.title.strip() or T(NO_TITLE)} ({self.source.file})" if self.source else T(NOT_SAVED)

    def show_status(self) -> None:
        saved = "" if not self.dirty else T("custom_event_library.status.changed", " - changed, not saved")
        name = self.name()
        if self.problems:
            words = T("custom_event_library.status.problems",
                      "{event}{saved}. {count} problem(s) to fix on the Check tab: the patcher leaves this event out "
                      "until they are fixed.", event=name, saved=saved, count=len(self.problems))
            self.status.configure(text=words, foreground=RED)
        elif not self.ev.enabled:
            self.status.configure(text=T("custom_event_library.status.off",
                                         "{event}{saved}. No problems, but it is off: the patcher leaves it out.",
                                         event=name, saved=saved), foreground="")
        else:
            self.status.configure(text=T("custom_event_library.status.ready",
                                         "{event}{saved}. No problems: the patcher puts this event in the game.",
                                         event=name, saved=saved), foreground=GREEN)
        self.window.title(T(TITLE) + " - " + name + (" *" if self.dirty else ""))

    @staticmethod
    def iid(part: tuple) -> str:
        return "p" + "-".join(str(i) for i in part)

    def show_tree(self) -> None:
        self._loading = True
        try:
            self.tree.delete(*self.tree.get_children())
            for pi, page in enumerate(self.ev.pages):
                first = canonical(page.text).split("\n")[0]
                words = capital(page_words(self.ev, pi)) + (f": {first[:60]}" if first else "")
                self.tree.insert("", "end", iid=self.iid((pi,)), text=words, open=True)
                for ci, c in enumerate(page.choices):
                    label = capital(button_words(c))
                    if not c.label and len(page.choices) == 1 and \
                            tuple(_outcome_shape(o) for o in c.outcomes) == (EMPTY_OUTCOME,):
                        label += T("custom_event_library.tree.only_closes", " (it only closes the popup)")
                    self.tree.insert(self.iid((pi,)), "end", iid=self.iid((pi, ci)), text=label, open=True)
                    for oi, o in enumerate(c.outcomes):
                        self.tree.insert(self.iid((pi, ci)), "end", iid=self.iid((pi, ci, oi)),
                                         text=T("custom_event_library.tree.outcome",
                                                "Outcome {number} ({chance}): {summary}", number=oi + 1,
                                                chance=percent(chance(c, oi)), summary=outcome_summary(o)))
            if self.tree.exists(self.iid(self.part)):
                self.tree.selection_set(self.iid(self.part))
                self.tree.see(self.iid(self.part))
        finally:
            self._loading = False

    def _tree_selected(self, _event=None) -> None:
        if self._loading:
            return
        picked = self.tree.selection()
        if not picked:
            return
        part = tuple(int(i) for i in picked[0][1:].split("-"))
        if part != self.part:
            self.part = part
            self.effect_index = None
            self.show_part()

    def select_part(self, part: tuple, tab: str | None = None) -> None:
        if part_at(self.ev, part) is None:
            return
        self.part = part
        self.effect_index = None
        if self.tree.exists(self.iid(part)):
            self._loading = True
            try:
                self.tree.selection_set(self.iid(part))
                self.tree.see(self.iid(part))
            finally:
                self._loading = False
        self.show_part()
        if tab:
            for t in self.tabs.tabs():
                if self.tabs.tab(t, "text") == T(tab):          # a tab's constant (TEXT_TAB ...), as shown
                    self.tabs.select(t)

    def show_part(self) -> None:
        self.part_label.configure(text=capital(part_words(self.ev, self.part)))
        self._loading = True
        try:
            is_page = len(self.part) == 1
            self.name_var.set(self.ev.pages[self.part[0]].name if is_page else "")
            state = "normal" if is_page and self.part[0] > 0 else "disabled"
            self.name_entry.configure(state=state)
            self.rename_button.configure(state=state)
        finally:
            self._loading = False
        self._show_text()
        self.show_next()
        self.show_effects()
        self.show_fit()

    def _text_of_part(self) -> str | None:
        item = part_at(self.ev, self.part)
        if isinstance(item, ce.Page):
            return item.text
        if isinstance(item, ce.Outcome):
            return item.result
        return None

    def _show_text(self) -> None:
        text = self._text_of_part()
        self._loading = True
        try:
            self.text_box.configure(state="normal")
            self.text_box.delete("1.0", "end")
            if text is None:
                self.text_heading.configure(text=T("custom_event_library.text.button_has_none",
                                                   "A button has no text of its own: its words are on the Next tab."))
                self.text_box.configure(state="disabled")
            else:
                self.text_heading.configure(text=T(TEXT_SHOWN) if len(self.part) == 1 else
                                            T("custom_event_library.text.own_popup",
                                              "Its own popup (empty: no popup of its own):"))
                self.text_box.insert("1.0", text)
            self.text_box.edit_modified(False)
            self.text_box.edit_reset()
        finally:
            self._loading = False
        self._count_chars(text or "")

    def _count_chars(self, text: str) -> None:
        used = len(canonical(text))
        if self._text_of_part() is None:
            self.chars_label.configure(text="", foreground="")
            return
        self.chars_label.configure(text=T("custom_event_library.text.characters",
                                          "{used} of {limit} characters (popups scroll: only this limit counts)",
                                          used=f"{used:,}", limit=f"{ce.MAX_TEXT:,}"),
                                   foreground=RED if used > ce.MAX_TEXT else "")

    def _text_modified(self, _event=None) -> None:
        if not self.text_box.edit_modified():
            return
        self.text_box.edit_modified(False)
        if self._loading:
            return
        item = part_at(self.ev, self.part)
        text = self.text_box.get("1.0", "end-1c")
        if isinstance(item, ce.Page):
            item.text = text
        elif isinstance(item, ce.Outcome):
            item.result = text
        else:
            return
        self._count_chars(text)
        self.changed()

    def insert(self, token: str) -> None:
        if str(self.text_box.cget("state")) == "disabled":
            return
        self.text_box.insert("insert", token)
        self.text_box.focus_set()

    def fit_meter(self) -> list[tuple[str, int, int]]:
        """(what, used, limit) for the popup the chosen part is in: its title, its text, its buttons' words."""
        rows = [(T("custom_event_library.fit.title", "The title"), len(self.ev.title.strip()), ce.MAX_TITLE)]
        item = part_at(self.ev, self.part)
        page = self.ev.pages[self.part[0]]
        if isinstance(item, ce.Outcome):
            rows.append((T("custom_event_library.fit.own_popup", "Its own popup's text"), len(canonical(item.result)),
                         ce.MAX_TEXT))
            return rows
        rows.append((T("custom_event_library.fit.page_text", "The page's text"), len(canonical(page.text)),
                     ce.MAX_TEXT))
        for c in page.choices:
            if c.label:
                rows.append((T("custom_event_library.fit.button", "Button \"{label}\"", label=c.label[:30]),
                             len(c.label.strip()), ce.MAX_CHOICE))
        return rows

    def show_fit(self) -> None:
        for child in self.fit_frame.winfo_children():
            child.destroy()
        self.fit_rows.clear()
        if part_at(self.ev, self.part) is None:
            return
        for row, (what, used, limit) in enumerate(self.fit_meter()):
            ttk.Label(self.fit_frame, text=what, width=28).grid(row=row, column=0, sticky="w", pady=1)
            bar = ttk.Progressbar(self.fit_frame, length=180, maximum=limit, value=min(used, limit))
            bar.grid(row=row, column=1, sticky="w", padx=(4, 8))
            over = used > limit
            words = T(CHARACTERS, used=f"{used:,}", limit=f"{limit:,}")
            if over:
                words += T("custom_event_library.fit.too_long", " - too long")
            label = ttk.Label(self.fit_frame, text=words, foreground=RED if over else "")
            label.grid(row=row, column=2, sticky="w")
            self.fit_rows[what] = (bar, label)
        item, page = part_at(self.ev, self.part), self.ev.pages[self.part[0]]
        if not isinstance(item, ce.Outcome) and len(page.choices) > ce.MAX_CHOICES_BEFORE_3:
            ttk.Label(self.fit_frame, text=T(MANY_ANSWERS)).grid(row=len(self.fit_rows), column=0, columnspan=3,
                                                                 sticky="w", pady=(4, 0))

    # ---- the Event tab ----

    @staticmethod
    def _select_filters(listbox: tk.Listbox, ids) -> None:
        listbox.selection_clear(0, "end")
        for i, fid in enumerate(ce.FILTER_IDS):
            if fid in ids:
                listbox.selection_set(i)

    @staticmethod
    def _filters_of(listbox: tk.Listbox) -> list[str]:
        return [ce.FILTER_IDS[i] for i in listbox.curselection()]

    def _title_changed(self) -> None:
        if self._loading:
            return
        self.ev.title = self.title_var.get()
        self.changed()

    def _show_header(self) -> None:
        for entry in self.email_entries:                # an e-mail's own; their words are kept with Popup picked
            entry.configure(state="normal" if self.kind_var.get() == "email" else "disabled")

    def _header_changed(self) -> None:
        if self._loading:
            return
        self.ev.kind = self.kind_var.get()
        email = self.ev.kind == "email"
        self.ev.subject = self.subject_var.get() if email else ""
        self.ev.sender = self.from_var.get() if email else ""
        self.ev.natural = bool(self.natural_var.get())
        typed = self.draw_var.get().strip().replace(",", "")
        self.ev.draw_weight = int(typed) if typed.isascii() and typed.isdigit() and len(typed) < 10 else 0   # 0: refused
        self._show_header()
        self.changed()

    def _enabled_changed(self) -> None:
        if self._loading:
            return
        self.ev.enabled = bool(self.enabled_var.get())
        self.changed()

    def _filters_changed(self) -> None:
        if self._loading:
            return
        self.ev.content = self._filters_of(self.filter_list)
        self.changed()

    # ---- the Next tab ----

    def show_next(self) -> None:
        for frame in (self.buttons_frame, self.outcomes_frame, self.way_frame):
            frame.pack_forget()
        item = part_at(self.ev, self.part)
        if isinstance(item, ce.Page):
            self.buttons_frame.pack(fill="x")
            self.show_button_rows()
        elif isinstance(item, ce.Choice):
            self.outcomes_frame.pack(fill="x")
            self._loading = True
            try:
                self.label_var.set(item.label)
            finally:
                self._loading = False
            ok_only = not item.label and len(self.ev.pages[self.part[0]].choices) == 1
            self.label_entry.configure(state="disabled" if ok_only else "normal")
            self._label_count()
            self.show_outcome_table()
        elif isinstance(item, ce.Outcome):
            self.way_frame.pack(fill="x")
            c = self.ev.pages[self.part[0]].choices[self.part[1]]
            self._loading = True
            try:
                self.weight_var.set(str(item.weight))
                names = [T(ENDS)] + [p.name for p in self.ev.pages[1:]]
                self.next_box.configure(values=names)
                target = next((p.name for p in self.ev.pages[1:] if p.name.lower() == item.next.lower()), None)
                self.next_box.set(target if target else (item.next or T(ENDS)))
            finally:
                self._loading = False
            self.chance_label.configure(text=T(CHANCE, chance=percent(chance(c, self.part[2]))))

    def show_button_rows(self) -> None:
        for child in self.next_button_rows.winfo_children():
            child.destroy()
        page = self.ev.pages[self.part[0]]
        labelled = [c for c in page.choices if c.label or len(page.choices) > 1]
        if not labelled:
            ttk.Label(self.next_button_rows, text=T("custom_event_library.next.no_buttons",
                                               "No buttons of your own: the popup has one OK button.")).grid(
                row=0, column=0, sticky="w")
        for i, c in enumerate(labelled):
            ttk.Label(self.next_button_rows, text=T("custom_event_library.next.button_number", "Button {number}:",
                                               number=i + 1)).grid(row=i, column=0, sticky="w", pady=2)
            var = tk.StringVar(master=self.window, value=c.label)
            ttk.Entry(self.next_button_rows, textvariable=var, width=40).grid(row=i, column=1, sticky="w", padx=4)
            var.trace_add("write", lambda *_a, c=c, var=var: self._button_label(c, var))
        self.add_button_button.configure(state="normal" if len(labelled) < ce.MAX_CHOICES else "disabled")
        self.remove_button_button.configure(state="normal" if labelled else "disabled")

    def _button_label(self, c: ce.Choice, var: tk.StringVar) -> None:
        if self._loading:
            return
        c.label = var.get()
        self.changed()

    def _label_changed(self) -> None:
        if self._loading:
            return
        item = part_at(self.ev, self.part)
        if isinstance(item, ce.Choice):
            item.label = self.label_var.get()
            self._label_count()
            self.changed()

    def _label_count(self) -> None:
        item = part_at(self.ev, self.part)
        used = len(item.label.strip()) if isinstance(item, ce.Choice) else 0
        self.label_count.configure(text=T(CHARACTERS, used=used, limit=ce.MAX_CHOICE) if isinstance(item, ce.Choice)
                                   and item.label else T("custom_event_library.next.ok_no_words",
                                                         "The OK button: it has no words of its own."),
                                   foreground=RED if used > ce.MAX_CHOICE else "")

    def show_outcome_table(self) -> None:
        table = self.outcome_table
        table.delete(*table.get_children())
        item = part_at(self.ev, self.part[:2]) if len(self.part) >= 2 else None
        if not isinstance(item, ce.Choice):
            return
        for oi, o in enumerate(item.outcomes):
            table.insert("", "end", iid=str(oi), values=(
                T("custom_event_library.table.outcome", "Outcome {number}: {summary}", number=oi + 1,
                  summary=outcome_summary(o)), o.weight, percent(chance(item, oi)), o.next or T(ENDS)))

    def _outcome_opened(self, _event=None) -> None:
        picked = self.outcome_table.selection()
        if picked and len(self.part) >= 2:
            self.select_part(self.part[:2] + (int(picked[0]),))

    def _weight_changed(self) -> None:
        if self._loading:
            return
        item = part_at(self.ev, self.part)
        if not isinstance(item, ce.Outcome):
            return
        try:
            weight = int(self.weight_var.get().strip().replace(",", ""))
        except ValueError:
            return                                   # kept as it was until the box holds a whole number
        item.weight = weight
        c = self.ev.pages[self.part[0]].choices[self.part[1]]
        self.chance_label.configure(text=T(CHANCE, chance=percent(chance(c, self.part[2]))))
        self.changed()

    def _next_changed(self) -> None:
        if self._loading:
            return
        item = part_at(self.ev, self.part)
        if isinstance(item, ce.Outcome):
            picked = self.next_box.get()
            item.next = "" if picked == T(ENDS) else picked
            self.changed()

    # ---- adding and deleting parts ----

    def add_button(self) -> None:
        page = self.ev.pages[self.part[0]]
        if len(page.choices) == 1 and not page.choices[0].label:
            ok = page.choices[0]
            if tuple(_outcome_shape(o) for o in ok.outcomes) == (EMPTY_OUTCOME,):
                page.choices.clear()
            else:
                ok.label = "OK"                         # the OK button's outcomes stay with a button called OK
        if len(page.choices) >= ce.MAX_CHOICES:
            SHOW_INFO(T(TITLE), T("custom_event_library.most_buttons", "A page has at most {count} buttons.",
                                  count=ce.MAX_CHOICES), parent=self.window)
            complete(self.ev)
            return
        page.choices.append(ce.Choice(NEW_BUTTON, [ce.Outcome()]))
        self.changed()
        self.refresh_now()
        self.select_part((self.part[0], len(page.choices) - 1), NEXT_TAB)

    def remove_button(self) -> None:
        page = self.ev.pages[self.part[0]]
        if not page.choices or (len(page.choices) == 1 and not page.choices[0].label):
            return
        c = page.choices[-1]
        if not ASK_YES_NO(T(TITLE), T("custom_event_library.ask.remove_button", "Remove {button} and its outcomes?",
                                      button=button_words(c)), parent=self.window):
            return
        page.choices.pop()
        complete(self.ev)
        self.part = (self.part[0],)
        self.changed()
        self.refresh_now()
        self.show_part()

    def add_outcome(self) -> None:
        if len(self.part) < 2:
            return
        c = self.ev.pages[self.part[0]].choices[self.part[1]]
        if len(c.outcomes) >= ce.MAX_OUTCOMES:
            SHOW_INFO(T(TITLE), T("custom_event_library.most_outcomes", "A button has at most {count} outcomes.",
                                  count=ce.MAX_OUTCOMES), parent=self.window)
            return
        c.outcomes.append(ce.Outcome())
        self.changed()
        self.refresh_now()
        self.select_part(self.part[:2] + (len(c.outcomes) - 1,), TEXT_TAB)

    def remove_outcome(self) -> None:
        if len(self.part) < 2:
            return
        c = self.ev.pages[self.part[0]].choices[self.part[1]]
        picked = self.outcome_table.selection()
        index = int(picked[0]) if picked else (self.part[2] if len(self.part) == 3 else None)
        if index is None:
            SHOW_INFO(T(TITLE), T("custom_event_library.choose_outcome", "Choose an outcome in the list first."),
                      parent=self.window)
            return
        self._delete_outcome(c, index)

    def _delete_outcome(self, c: ce.Choice, index: int) -> None:
        if len(c.outcomes) == 1:
            SHOW_INFO(T(TITLE), T("custom_event_library.one_outcome", "A button always has at least one outcome."),
                      parent=self.window)
            return
        if not ASK_YES_NO(T(TITLE), T("custom_event_library.ask.remove_outcome",
                                      "Remove outcome {number} and its changes?", number=index + 1),
                          parent=self.window):
            return
        c.outcomes.pop(index)
        self.part = self.part[:2]
        self.changed()
        self.refresh_now()
        self.show_part()

    def add_part(self) -> None:
        """A part after the chosen one: a button on a page, an outcome on a button, a new page after an outcome."""
        item = part_at(self.ev, self.part)
        if isinstance(item, ce.Page):
            self.add_button()
        elif isinstance(item, ce.Choice):
            self.add_outcome()
        elif isinstance(item, ce.Outcome):
            if item.next:
                SHOW_INFO(T(TITLE), T("custom_event_library.already_goes", "This outcome already goes to page {page}.",
                                      page=item.next), parent=self.window)
                return
            if len(self.ev.pages) >= ce.MAX_PAGES:
                SHOW_INFO(T(TITLE), T("custom_event_library.most_pages", "An event has at most {count} pages.",
                                      count=ce.MAX_PAGES), parent=self.window)
                return
            name = free_page_name(self.ev)
            self.ev.pages.append(ce.Page(name, text=NEW_TEXT, choices=[ce.Choice("", [ce.Outcome()])]))
            item.next = name
            self.changed()
            self.refresh_now()
            self.select_part((len(self.ev.pages) - 1,), TEXT_TAB)

    def delete_part(self) -> None:
        item = part_at(self.ev, self.part)
        if isinstance(item, ce.Page):
            if self.part[0] == 0:
                SHOW_INFO(T(TITLE), T("custom_event_library.first_page_stays", "The first page cannot be deleted."),
                          parent=self.window)
                return
            if not ASK_YES_NO(T(TITLE), T("custom_event_library.ask.delete_page",
                                          "Delete page {page}? The outcomes that go to it end the event instead.",
                                          page=item.name), parent=self.window):
                return
            delete_page(self.ev, self.part[0])
            self.part = (0,)
        elif isinstance(item, ce.Choice):
            page = self.ev.pages[self.part[0]]
            if len(page.choices) == 1 and not item.label:
                SHOW_INFO(T(TITLE), T("custom_event_library.ok_button_stays",
                                      "The OK button cannot be deleted: a popup always has a button."),
                          parent=self.window)
                return
            if not ASK_YES_NO(T(TITLE), T("custom_event_library.ask.delete_button", "Delete {button} and its outcomes?",
                                          button=button_words(item)), parent=self.window):
                return
            page.choices.pop(self.part[1])
            complete(self.ev)
            self.part = self.part[:1]
        elif isinstance(item, ce.Outcome):
            self._delete_outcome(self.ev.pages[self.part[0]].choices[self.part[1]], self.part[2])
            return
        else:
            return
        self.changed()
        self.refresh_now()
        self.show_part()

    def rename_part(self) -> None:
        if len(self.part) != 1 or self.part[0] == 0:
            return
        name = self.name_var.get().strip()
        why = page_name_problem(self.ev, name, self.part[0])
        if why:
            SHOW_ERROR(T(TITLE), why, parent=self.window)
            return
        rename_page(self.ev, self.part[0], name)
        self.changed()
        self.refresh_now()
        self.show_part()

    # ---- the Changes tab ----

    def outcome(self) -> ce.Outcome | None:
        item = part_at(self.ev, self.part)
        return item if isinstance(item, ce.Outcome) else None

    def show_effects(self) -> None:
        o = self.outcome()
        self.effect_list.delete(0, "end")
        state = "normal" if o is not None else "disabled"
        self.add_effect_button.configure(state=state)
        self.outcome_filter_list.configure(state=state)
        if o is None:
            self.effects_note.configure(text=T("custom_event_library.changes.choose_outcome",
                                               "Choose an outcome in the tree: the changes belong to an outcome, and "
                                               "happen when the game picks it."))
            self.effect_warning.configure(text="")
            self._loading = True
            try:
                self.outcome_filter_list.configure(state="normal")
                self.outcome_filter_list.selection_clear(0, "end")
                self.outcome_filter_list.configure(state="disabled")
            finally:
                self._loading = False
            self._effect_form()
            return
        self.effects_note.configure(text=T("custom_event_library.changes.note",
                                           "What happens to the family when this outcome is picked, in order (at most "
                                           "{count}).", count=ce.MAX_EFFECTS))
        for x in o.effects:
            self.effect_list.insert("end", describe_effect(x) + (T(AT_OWN_RISK) if risk_words(x) else ""))
        if self.effect_index is not None and self.effect_index < len(o.effects):
            self.effect_list.selection_set(self.effect_index)
        else:
            self.effect_index = None
        self._loading = True
        try:
            self._select_filters(self.outcome_filter_list, o.content)
        finally:
            self._loading = False
        self._effect_form()

    def _effect_selected(self, _event=None) -> None:
        picked = self.effect_list.curselection()
        self.effect_index = picked[0] if picked else None
        self._effect_form()

    def add_effect(self, kind: str) -> None:
        o = self.outcome()
        if o is None:
            return
        o.effects.append(new_effect(kind))
        self.effect_index = len(o.effects) - 1
        self.changed()
        self.show_effects()

    def remove_effect(self) -> None:
        o = self.outcome()
        if o is None or self.effect_index is None or self.effect_index >= len(o.effects):
            return
        o.effects.pop(self.effect_index)
        self.effect_index = None
        self.changed()
        self.show_effects()

    def move_effect(self, step: int) -> None:
        o = self.outcome()
        if o is None or self.effect_index is None:
            return
        new = self.effect_index + step
        if not 0 <= new < len(o.effects):
            return
        o.effects[self.effect_index], o.effects[new] = o.effects[new], o.effects[self.effect_index]
        self.effect_index = new
        self.changed()
        self.show_effects()

    def _effect_changed(self) -> None:
        o = self.outcome()
        if o is None or self.effect_index is None:
            return
        x = o.effects[self.effect_index]
        self.effect_list.delete(self.effect_index)
        self.effect_list.insert(self.effect_index, describe_effect(x) + (T(AT_OWN_RISK) if risk_words(x) else ""))
        self.effect_list.selection_set(self.effect_index)
        self.effect_warning.configure(text=risk_words(x))
        self.changed()

    def _outcome_filters_changed(self) -> None:
        o = self.outcome()
        if self._loading or o is None:
            return
        o.content = self._filters_of(self.outcome_filter_list)
        self.changed()

    def _number_field(self, row: int, words: str, value: int, setter) -> None:
        ttk.Label(self.effect_form, text=words).grid(row=row, column=0, sticky="w", pady=2)
        var = tk.StringVar(master=self.window, value=str(value))
        entry = ttk.Entry(self.effect_form, textvariable=var, width=12)
        entry.grid(row=row, column=1, sticky="w", padx=(4, 0))

        def changed(*_args) -> None:
            text = var.get().strip().replace(",", "").replace("$", "")
            if not re.fullmatch(r"[+-]?\d+", text):
                entry.configure(foreground=RED)
                return
            entry.configure(foreground="")
            setter(int(text))
            self._effect_changed()

        var.trace_add("write", changed)

    def _choice_field(self, row: int, words: str, options: dict, value, setter) -> None:
        ttk.Label(self.effect_form, text=words).grid(row=row, column=0, sticky="w", pady=2)
        box = ttk.Combobox(self.effect_form, state="readonly", width=30, values=list(options.values()))
        box.grid(row=row, column=1, sticky="w", padx=(4, 0))
        box.set(options.get(value, ""))

        def changed(_event=None) -> None:
            setter(next(k for k, v in options.items() if v == box.get()))
            self._effect_changed()

        box.bind("<<ComboboxSelected>>", changed)

    def _effect_note(self, row: int, words: str) -> None:
        ttk.Label(self.effect_form, justify="left", wraplength=460, text=words).grid(row=row, column=0, columnspan=2,
                                                                                     sticky="w")

    def _effect_form(self) -> None:
        for child in self.effect_form.winfo_children():
            child.destroy()
        o = self.outcome()
        if o is None or self.effect_index is None or self.effect_index >= len(o.effects):
            self.effect_warning.configure(text="")
            return
        x = o.effects[self.effect_index]
        self.effect_warning.configure(text=risk_words(x))
        ttk.Label(self.effect_form, text=T(EFFECT_NAMES[x.kind]) if x.kind in EFFECT_NAMES else x.kind,
                  font=self.fonts["label"]).grid(row=0, column=0, columnspan=2, sticky="w")

        def set_attr(name):
            return lambda v: setattr(x, name, v)

        if x.kind in ("money", "food"):
            limit = ce.MAX_MONEY if x.kind == "money" else ce.MAX_FOOD
            self._number_field(1, T("custom_event_library.form.from", "From:"), x.a, set_attr("a"))
            self._number_field(2, T("custom_event_library.form.to", "To:"), x.b, set_attr("b"))
            ttk.Label(self.effect_form, justify="left", wraplength=460, text=T(
                "custom_event_library.form.amounts",
                "From -{limit} to {limit}; a minus takes it away. The same number twice is a fixed amount; two "
                "numbers give an amount between them at random.", limit=f"{limit:,}")).grid(row=3, column=0,
                                                                                         columnspan=2, sticky="w")
        elif x.kind == "food_set":
            self._number_field(1, T("custom_event_library.form.food_becomes", "The food becomes:"), x.a,
                               set_attr("a"))
            ttk.Label(self.effect_form, text=T(FROM_TO, low=0, high=f"{ce.MAX_FOOD:,}")).grid(
                row=2, column=0, columnspan=2, sticky="w")
        elif x.kind in ce.STAT_SETS:
            self._number_field(1, T("custom_event_library.form.becomes", "Becomes:"), x.a, set_attr("a"))
            self._effect_note(2, T("custom_event_library.form.health_becomes",
                                   "From 0 to 100. 0 means they die: content filters F01 and F03.")
                              if x.kind == "health_set" else T(FROM_TO, low=0, high=100))
        elif x.kind in STATS:
            self._number_field(1, T("custom_event_library.form.amount", "Amount:"), x.a, set_attr("a"))
            ttk.Label(self.effect_form, text=T("custom_event_library.form.stat_range",
                                               "From -100 to +100, not 0; kept within 0 to 100.")).grid(
                row=2, column=0, columnspan=2, sticky="w")
        elif x.kind == "sick":
            self._choice_field(1, T("custom_event_library.form.sickness", "Sickness:"), SYMPTOM_NAMES, x.a,
                               set_attr("a"))
        elif x.kind in ("house_mess", "weeds"):
            self._number_field(1, T("custom_event_library.form.how_many", "How many:"), x.a, set_attr("a"))
            ttk.Label(self.effect_form, text=T(FROM_TO, low=1, high=ce.MAX_MESS)).grid(
                row=2, column=0, columnspan=2, sticky="w")
        elif x.kind == "presentation":
            self._choice_field(1, T("custom_event_library.form.style", "Style:"),
                               {k: T(v) for k, v in PRESENTATION_NAMES.items()}, x.a, set_attr("a"))
            ttk.Label(self.effect_form, justify="left", wraplength=460, text=T(
                "custom_event_library.form.presentation",
                "Needs Change Sex and Gender Presentation; the recorded sex stays. Without it the change is not "
                "made, and the outcome says so. Content filter F27.")).grid(row=2, column=0, columnspan=2,
                                                                          sticky="w")
        elif x.kind == "sex_change":
            ttk.Label(self.effect_form, justify="left", wraplength=460, text=T(
                "custom_event_library.form.sex_change",
                "As Change sex: the same head and body numbers, and a pregnancy goes on. For the event's family "
                "member. Needs Change Sex and Gender Presentation; without it the change is not made, and the "
                "outcome says so. Content filter F27.")).grid(row=1, column=0, columnspan=2, sticky="w")
        elif x.kind in ("like", "dislike"):
            self._choice_field(1, T("custom_event_library.form.like", "Like:") if x.kind == "like" else
                               T("custom_event_library.form.dislike", "Dislike:"),
                               dict(enumerate(ce.like_words())), x.a, set_attr("a"))
            self._effect_note(2, T(
                "custom_event_library.form.like_note",
                "The game's own words. The same dislike goes away. With no free place among their likes, nothing "
                "changes.") if x.kind == "like" else T(
                "custom_event_library.form.dislike_note",
                "The game's own words. The same like goes away. With no free place among their dislikes, nothing "
                "changes."))
        elif x.kind == "age":
            self._choice_field(1, T("custom_event_library.form.age_way", "How:"),
                               {k: T(v) for k, v in AGE_WAYS.items()}, x.b, set_attr("b"))
            self._number_field(2, T("custom_event_library.form.years", "Years:"), x.a, set_attr("a"))
            self._effect_note(3, T(
                "custom_event_library.form.age_note",
                "From -{most} to +{most} years, not 0, or an age from {low} to {high}. A grown-up stays 18 or older and "
                "a child 5 or older. A pregnancy goes on.", most=ce.MAX_AGE_CHANGE, low=ce.AGE_SET[0],
                high=ce.AGE_SET[1]))
        elif x.kind == "rename":
            ttk.Label(self.effect_form, text=T("custom_event_library.form.name", "Name:")).grid(
                row=1, column=0, sticky="w", pady=2)
            name = tk.StringVar(master=self.window, value=x.name)
            ttk.Entry(self.effect_form, textvariable=name, width=24).grid(row=1, column=1, sticky="w", padx=(4, 0))

            def renamed(*_args) -> None:
                x.name = " ".join(name.get().split())
                self._effect_changed()

            name.trace_add("write", renamed)
            self._effect_note(2, T(
                "custom_event_library.form.rename_note",
                "The new first name, up to {most} characters; empty: a random one of the game's names. A last name "
                "stays. The Family Tree and their children's records follow.", most=ce.MAX_NAME))
        elif x.kind == "hairstyle":
            self._effect_note(1, T("custom_event_library.form.hairstyle_note",
                                   "Any other hairstyle of their own sex, at random. Content filter F27."))
        elif x.kind in ("adopt", "child"):
            self._choice_field(1, T("custom_event_library.form.child", "Child:"),
                               {k: T(v) for k, v in CHILD_SEX_NAMES.items()}, x.b, set_attr("b"))
            self._number_field(2, T("custom_event_library.form.child_age", "Age:"), x.a, set_attr("a"))
            self._effect_note(3, T(
                "custom_event_library.form.child_note",
                "From {low} to {high} years old. When the family or the house is full, no child comes and the outcome "
                "says so.", low=ce.CHILD_AGES[0], high=ce.CHILD_AGES[1]))
        else:
            ttk.Label(self.effect_form, text=T("custom_event_library.form.nothing", "Nothing to set.")
                      if x.kind not in WHO_KINDS else "").grid(row=1, column=0, columnspan=2, sticky="w")
        if x.kind in WHO_KINDS:
            self._choice_field(4, T("custom_event_library.form.who", "Who:"),
                               {ce.TARGET_PERSON: T(PERSON), ce.TARGET_EVERYONE: T(EVERYONE)}, x.target,
                               set_attr("target"))

    # ---- the Check tab ----

    def show_problems(self) -> None:
        box = self.problem_box
        box.configure(state="normal")
        box.delete("1.0", "end")
        for tag in box.tag_names():
            if tag.startswith("p"):
                box.tag_delete(tag)
        if not self.problems:
            box.insert("end", T("custom_event_library.check.none", "No problems."))
            self.check_status.configure(text=T("custom_event_library.check.ready",
                                               "No problems: the patcher can put this event in the game."),
                                        foreground=GREEN)
        else:
            self.check_status.configure(text=T("custom_event_library.check.problems",
                                               "{count} problem(s): the patcher leaves this event out until they are "
                                               "fixed.", count=len(self.problems)), foreground=RED)
            for i, problem in enumerate(self.problems):
                start = box.index("end-1c")
                box.insert("end", problem.plain(self.ev) + ("\n" if i < len(self.problems) - 1 else ""))
                tag = f"p{i}"
                box.tag_add(tag, start, f"{start} lineend")
                box.tag_bind(tag, "<Button-1>", lambda _e, i=i: self.jump_to_problem(i))
        box.configure(state="disabled")

    def problem_lines(self) -> list[str]:
        return [p.plain(self.ev) for p in self.problems]

    def jump_to_problem(self, index: int) -> tuple | None:
        if index >= len(self.problems):
            return None
        part = self.problems[index].part
        if part is not None and part_at(self.ev, part) is not None:
            self.select_part(part, TEXT_TAB)
            return part
        self.tabs.select(0)                          # the event's own lines: its title, on or off, its filters
        return None

    def show_chances(self) -> None:
        box = self.chances_box
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", chances_text(self.ev))
        box.configure(state="disabled")

    def chances_shown(self) -> str:
        return self.chances_box.get("1.0", "end-1c")

    # ---- the library ----

    def list_library(self) -> None:
        self.library = library_events(self.folder)
        self.event_box.configure(values=[e.words() for e in self.library])
        if self.library:
            here = next((i for i, e in enumerate(self.library) if self.source is not None
                         and e.file == self.source.file and e.index == self.source.index), 0)
            self.event_box.current(here)
        else:
            self.event_box.set(T(NO_EVENTS))

    def _leave_changes(self, doing: str = GOING_ON) -> bool:
        """True when the open event may be left: no changes, or Yes (saved) or No (left) to the question; Cancel
        (and Esc, and a Save that did not happen) stays."""
        if not self.dirty:
            return True
        title = self.ev.title.strip()
        answer = ASK_YES_NO_CANCEL(T(TITLE), T("custom_event_library.ask.leave_changes",
                                               "\"{event}\" has changes that are not saved. Save them before "
                                               "{doing}?\n\nYes saves them, No leaves them, Cancel goes back to the "
                                               "event.", event=title or T(NO_TITLE), doing=T(doing)),
                                   parent=self.window, default=messagebox.YES)
        if answer is None:
            return False
        if answer:
            return self.save() is not None
        self.log(f"Left the changes to \"{title or E(NO_TITLE)}\" not saved")
        return True

    def log(self, words: str) -> None:
        """A change the window made, in the library's log; a log that cannot be written is said on the status
        line."""
        if not log_change(self.folder, words):
            self.status.configure(text=str(self.status.cget("text")) + T("custom_event_library.log_failed",
                                                                          " (The library's log could not be written.)"))

    def new(self) -> None:
        if self._leave_changes():
            self.load_event(new_event(), None, dirty=True)

    def new_from_example(self) -> None:
        if not self._leave_changes():
            return
        try:
            ev = example_event(self.folder)
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.example_unreadable", "The example could not be read: {error}",
                                   error=exc), parent=self.window)
            return
        self.load_event(ev, None, dirty=True)

    def open_selected(self) -> None:
        index = self.event_box.current()
        if index < 0 or index >= len(self.library):
            SHOW_INFO(T(TITLE), T("custom_event_library.choose_event", "Choose an event in the library first."),
                      parent=self.window)
            return
        entry = self.library[index]             # before the question: a Save made there lists the library anew
        if not self._leave_changes():
            return
        try:
            ev, source = read_event(self.folder, entry.file, entry.index)
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.cannot_open", "{file} cannot be opened: {error}",
                                   file=entry.file, error=exc), parent=self.window)
            return
        self.load_event(ev, source)

    def _saved(self, file: str) -> None:
        """After a save in `file`: the status line (shown) and the log's line (English, as the logs are)."""
        self.dirty = False
        self.list_library()
        self.refresh_now()
        title = self.ev.title.strip() or E(NO_TITLE)
        words = T(SAVED_IN, file=file)
        if self.problems:
            self.status.configure(text=T("custom_event_library.saved.problems",
                                         "{saved}, but the patcher leaves it out until the problems on the Check tab "
                                         "are fixed.", saved=words), foreground=RED)
        elif not self.ev.enabled:
            self.status.configure(text=T("custom_event_library.saved.off",
                                         "{saved}. It is off, so the patcher leaves it out.", saved=words),
                                  foreground="")
        elif self.source is not None and beyond_the_limit(self.library, self.source.file, self.source.index):
            self.status.configure(text=T("custom_event_library.saved.past_limit",
                                         "{saved}, but the patcher puts only the first {count} events that are on and "
                                         "pass every check in the game: this one is past them (unless your content "
                                         "filters leave some of those out).", saved=words, count=ce.MAX_EVENTS),
                                  foreground=RED)
        else:
            self.status.configure(text=T("custom_event_library.saved.ready",
                                         "{saved}: the patcher puts it in the game when you patch.", saved=words),
                                  foreground=GREEN)
        backup = self.source.backup if self.source is not None else None
        kept = f" (the file as it was: {BACKUP_FOLDER}\\{backup.name})" if backup is not None else ""
        self.log(f"{E(SAVED_IN, file=file)}: \"{title}\"{kept}; {len(self.problems)} problem(s)"
                 + ("" if self.ev.enabled else "; off"))

    def save(self) -> Source | None:
        if self.source is None:
            return self.save_as()
        try:
            self.source = save_in_file(self.folder, self.ev, self.source)
        except ChangedOutside as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.not_saved.changed_outside",
                                   "The event was not saved: {error}. Use Save As... to keep it in a file of its own, "
                                   "or open the event again.", error=exc), parent=self.window)
            self.log(f"Not saved: {exc}")
            return None
        except UnreadLines as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.not_saved.unread_lines",
                                   "The event was not saved: {error}. Fix those lines in the file with a text editor, "
                                   "or use Save As... to keep your changes as a new event; the file stays as it is.",
                                   error=exc), parent=self.window)
            self.log(f"Not saved: {exc}")
            return None
        except (OSError, UnicodeDecodeError) as exc:
            SHOW_ERROR(T(TITLE), T(NOT_SAVED_ERROR, error=exc), parent=self.window)
            self.log(f"Not saved in {self.source.file}: {exc}")
            return None
        self._saved(self.source.file)
        return self.source

    def save_as(self, name: str | None = None) -> Source | None:
        if name is None:
            name = ASK_STRING(T(TITLE), T("custom_event_library.save_as", "Save the event in the library as (a file "
                                          "name):"), parent=self.window, initialvalue=file_stem(self.ev.title))
        if not name:
            return None
        file = file_stem(name[:-4] if name.lower().endswith(".txt") else name) + ".txt"
        if (self.folder / file).exists() and not ASK_YES_NO(
                T(TITLE), T("custom_event_library.ask.add_to_file",
                            "{file} is already in the library. Add this event at its end? Its other events stay as "
                            "they are.", file=file), parent=self.window):
            return None
        try:
            self.source = add_to_file(self.folder, self.ev, file)
        except (OSError, UnicodeDecodeError) as exc:
            SHOW_ERROR(T(TITLE), T(NOT_SAVED_ERROR, error=exc), parent=self.window)
            self.log(f"Not saved in {file}: {exc}")
            return None
        self.ev.problems = []                 # a new event: written whole from the editor, no unread lines
        self._saved(file)
        return self.source

    def duplicate(self) -> None:
        copied = copy.deepcopy(self.ev)
        title = copied.title.strip()
        copied.title = (title[:ce.MAX_TITLE - 5] + " copy") if title else "A copy"
        copied.example = False
        copied.problems = []                  # a new event: its file's unread lines stay with the original
        self.load_event(copied, None, dirty=True)
        self.status.configure(text=T("custom_event_library.duplicated",
                                     "A copy, not saved yet: Save gives it a file of its own."), foreground="")

    def delete(self) -> None:
        if self.source is None:
            SHOW_INFO(T(TITLE), T("custom_event_library.open_to_delete", "Open an event from the library to delete "
                                  "it."), parent=self.window)
            return
        try:
            others = len(event_spans(read_file(self.folder / self.source.file).text)) - 1
        except (OSError, UnicodeDecodeError) as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.cannot_read", "{file} cannot be read: {error}",
                                   file=self.source.file, error=exc), parent=self.window)
            return
        title = self.ev.title.strip() or E(NO_TITLE)               # for the log
        shown = self.ev.title.strip() or T(NO_TITLE)
        if others > 0:
            words = T("custom_event_library.ask.delete_one_of",
                      "Delete \"{event}\"? Its file {file} goes to the Recycle Bin, and the file's other {count} "
                      "event(s) are written back without it. It can be put back from there.", event=shown,
                      file=self.source.file, count=others)
        else:
            words = T("custom_event_library.ask.delete",
                      "Delete \"{event}\"? Its file {file} goes to the Recycle Bin. It can be put back from there.",
                      event=shown, file=self.source.file)
        if not ASK_YES_NO(T(TITLE), words, parent=self.window, default=messagebox.NO):
            return
        file = self.source.file
        try:
            gone, kept = delete_from_file(self.folder, self.source)
        except ChangedOutside as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.not_deleted", "Nothing was deleted: {error}. Open the event "
                                   "again.", error=exc), parent=self.window)
            self.log(f"Not deleted: \"{title}\": {exc}")
            return
        except PartlyDeleted as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.partly_deleted", "\"{event}\" was only partly deleted: "
                                   "{error}.", event=shown, error=exc), parent=self.window)
            self.log(f"Partly deleted: \"{title}\": {exc}")
            self.source = None
            self.dirty = True
            self.list_library()
            return
        except OSError as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.left_in_place", "\"{event}\" was left in place: {error}",
                                   event=shown, error=exc), parent=self.window)
            self.log(f"Not deleted: \"{title}\" in {file}: {exc}")
            return
        self.log(f"Deleted \"{title}\": {file} went to the Recycle Bin"
                 + ("" if gone else ", and its other events were written back without it")
                 + (f" (the file as it was: {BACKUP_FOLDER}\\{kept.name})" if kept is not None else ""))
        self.source = None
        self.dirty = True
        self.list_library()
        self.refresh_now()
        self.status.configure(text=T("custom_event_library.recycled", "\"{event}\" was moved to the Recycle Bin. The "
                                     "event stays open here, not saved.", event=shown), foreground="")

    def import_event(self) -> None:
        if not self._leave_changes():
            return
        path = ASK_OPEN(parent=self.window, title=T("custom_event_library.import_title", "Import a Custom Event"),
                        filetypes=[(T(EVENT_FILES), "*.txt"),
                                   (T("custom_event_library.all_files", "All files"), "*.*")])
        if not path:
            return
        try:
            events = import_events(Path(path))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.not_an_event", "That file is not a Custom Event: {error}",
                                   error=exc), parent=self.window)
            return
        self.load_event(events[0], None, dirty=True)
        more = T("custom_event_library.imported_first", " The file holds {count} events: the first was imported.",
                 count=len(events)) if len(events) > 1 else ""
        self.status.configure(text=T("custom_event_library.imported", "Imported: Save keeps it in the library.{more}",
                                     more=more), foreground="")

    def export_event(self) -> Path | None:
        path = ASK_SAVE(parent=self.window, title=T("custom_event_library.export_title", "Export this Custom Event"),
                        defaultextension=".txt", initialfile=file_stem(self.ev.title) + ".txt",
                        filetypes=[(T(EVENT_FILES), "*.txt")])
        if not path:
            return None
        try:
            write_atomic(Path(path), write_event(self.ev, "\r\n").text.encode("utf-8"))
        except OSError as exc:
            SHOW_ERROR(T(TITLE), T("custom_event_library.not_exported", "The event could not be exported: {error}",
                                   error=exc), parent=self.window)
            return None
        self.status.configure(text=T("custom_event_library.exported", "Exported to {path}.", path=path),
                              foreground="")
        self.log(f"Exported \"{self.ev.title.strip() or E(NO_TITLE)}\" to {Path(path).name}")
        return Path(path)

    def close(self) -> None:
        if not self._leave_changes(CLOSING):
            return
        self._closed = True
        if self._job is not None:
            try:
                self.window.after_cancel(self._job)
            except tk.TclError:
                pass
        try:
            self.window.grab_release()
            if self._grab_before is not None and self._grab_before.winfo_exists():
                self._grab_before.grab_set()
        except tk.TclError:
            pass
        self.window.destroy()
        if self.on_close is not None:
            self.on_close()
