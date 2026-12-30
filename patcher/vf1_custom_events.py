"""Custom Events and Content Filters (the next release; the owner ticked the Virtual Villagers Fun Patcher's Custom
Island Events, content filters and notes, and Scrolling Popups for both Virtual Families games).

CUSTOM EVENTS.  A player writes events in plain text files in the patcher's "Custom Events" folder (beside How to
Use.txt).  The patcher checks them and compiles every enabled one into "Virtual Families 1 Patcher Files\\Custom
Events.dat" in the modded game; vf1fun.dll lists them on the Upgrades menu ("Custom Events...") and plays the one
picked as soon as the Upgrades menu is closed, in a popup whose text scrolls (it is never cut).  As in the Virtual Villagers
Fun Patcher's Custom Island Events, an event written in the game happens only when the player picks it; one from the
folder also comes by itself, in More Events' draw, while "My custom events also come by themselves" is on. The 71 stock
Random Events keep their own odds among themselves.

Every effect is one the game's own Random Events (or the patcher's proven cheats) already make: money (Tax Audit,
Photo Contest ...), food (School Fund-raiser, Tiny White Box, The Trainer's "set to 0"), happiness, health, energy
and fed (the Villager Cheats' own fields, kept within 0..100; lowering health
stops at 1, and only "Health: set 0" lets someone die), a sickness
(Allergy Season's allergies, the Power Failure's upset stomach), a cure (the Villager Cheats' cure), a career
promotion (Professional Career Training), house mess (The Blowing Trash), weeds (The Free Lawn Service) and cleaning
(Housekeeping and Landscaping Services); with Version: 3 also a like or dislike, the age, the first name, a hairstyle,
a child, a collectible and a tray item, each as the patcher's own menus make it. Nothing else can be set. "Risky"
effects (lowering health, setting health under 100 or food to 0) are allowed, as the Virtual Villagers owner asked for Custom Island
Events, behind a "Do this at your own risk" question in the game when the player picks the event (Cancel is the
default); one that comes by itself does not ask.

THE FORMAT (the example file explains it to players too).  One file holds any number of events.  A line that starts
with "#" is a note and is skipped.  A line that starts (indented or not) with one of the keywords below and ":" is a
keyword line; every other line continues the text of the Text: or Result: above it (a blank line is a paragraph).

    Event: <title>                 starts an event (the popup's title; at most 60 characters)
    Version: 3                     needed for the lines marked (3) here and for a page with more than 4 choices; 2 for
                                   Presentation: and If:.  An older patcher then leaves the event out
    Kind: popup | email            (3) how it comes (default popup); an email waits on the family's computer and opens
                                   in the game's own e-mail look when a family member is dropped there
    Subject: <words>               (3) with Kind: email, its subject line (at most 60 characters; default the title)
    From: <words>                  (3) with Kind: email, who it is from (at most 60; default "Your Neighbors")
    Draw weight: <number>          (3) how often it comes by itself, against the others (1..10,000; default 1)
    Natural: yes | no              (3) whether it may come by itself (default yes)
    Enabled: yes | no              (default yes)
    Example: yes                   marks the shipped example; it is never compiled while Enabled: no
    Content: F07, F23              the content filters the event touches (F01..F28); see FILTERS
    Text: <words>                  the first page's text ({name} is the event's person's first name)
    Page: <name>                   starts another page, reached by an outcome's Next:
    Choice: <button words>         a choice on the page (at most 7, more than 4 only with Version: 3; none: one OK
                                   button)
    Outcome: <weight>              a random outcome of the choice above (weight 1..1000; default one outcome)
    Content: F02                   (after Outcome:) the filters this outcome alone touches
    Result: <words>                the outcome's own page of text (optional)
    Next: <page name>              the outcome then shows that page (branching; no loops)
    Money: +50 | -20 | 5 to 50     money gained (negative: lost); "a to b" is a random amount
    Food: +100 | -20 | 10 to 40 | set 0
    Happiness: +20 [everyone | person]   (also Health:, Energy:, Fed:; default: person)
    Sick: allergies | upset stomach [everyone | person]
    Cure: everyone | person
    Promote: everyone | person     (only those who have a career)
    House mess: 5                  pieces of mess in the house (1..15)
    Weeds: 5                       weeds in the yard (1..15)
    Clean house: yes
    Clean yard: yes
    Presentation: other | own      the person dresses in the other sex's style, or their own again (Change Sex
                                   and Gender Presentation's choice; the recorded sex stays); F27
    Sex change: yes                (3) the person's sex changes, as Change sex does (the sex the game keeps); F27
    Like: running person           (3) one of the game's own likes for the event's person, the same dislike gone (Dislike:
                                   the other way round); no free place: nothing changes
    Age: -5 person | set 18 person (3) years added or taken (-35..+35), or an age (5..75); a grown-up stays 18 or older,
                                   a child 5 or older
    Rename: Maya person | random person   (3) a new first name (at most 18 characters); a last name stays
    Hairstyle: random person       (3) another hairstyle, at random; F27
    Adopt: girl 5 house            (3) a child (girl, boy or any; 2..13 years) is adopted; Child: the same, a child of the
                                   couple.  When the family or the house is full, none comes and the line says so
    Collectible: yes               (3) a collectible in the yard
    Tray item: yes                 (3) an item in the tray
    If: presentation available     (after Outcome:) the outcome can come only while Change Sex and Gender
                                   Presentation is in the game; another outcome of its choice must have no If:

VERSION 3.  The lines marked (3) stand right under Event: (before its Text:), each at most once.  They are keywords only
in an event with "Version: 3": in any other event such a line is read exactly as it always was, so an old event whose
text has an indented line "From: Grandma" keeps it.

PRESENTATION.  The Virtual Villagers patcher's "presentation" effect (code 23; its Custom Events' OTHER PRESENTATION
<who> and OWN PRESENTATION <who>): the person keeps the sex the game records and is drawn with the other sex's look
(other) or their own again (own), through vf1gender.dll's VF1Gender_SetPresentation, which vf1fun.dll finds with
GetModuleHandle and GetProcAddress (never loading it).  Only that DLL's own Gender Presentation file is written,
never the save.  When the DLL is not in the game (its row off) the change is not made and the outcome's line says
so, as the Virtual Villagers patcher's "could not be made" line does; If: presentation available leaves such an
outcome out instead, so another outcome of the choice comes.

SEX CHANGE.  The Virtual Villagers patcher's "sex_change" effect (its number too: 22), only for the event's person:
vf1gender.dll's VF1Gender_ChangeSex, exactly as Villager Cheats' Change sex makes it (the same head and body numbers, a
pregnancy goes on, the Family History log's record).  Without that DLL the change is not made and the outcome's line
says so; If: presentation available fits it as well.  Players' events only: no More Events event has it.

CONTENT FILTERS.  The Virtual Villagers Fun Patcher's 28 filters (src/vv_event_content.py FILTERS, same ids and
words).  A ticked filter keeps its content out: a custom event that touches it is left out (not compiled); a random
outcome that alone touches it is dropped and the others keep their shares; when that leaves a choice with no outcome,
the event is left out.  Unlike the Virtual Villagers patcher (whose filters touch only its new events), here they
also apply to the game's own 71 Random Events, the owner's rule for this port: STOCK_EVENT_FILTERS tags the stock
events whose own words touch a filter, and vf1fun.dll empties those events' entries of the event list at start, so
neither the natural draw, Roll the Dice nor Pick an Event can show them.  A stock event can only be kept out whole
(its choices are the game's own).

CONTENT NOTES.  As the Virtual Villagers patcher's: an event that can still show content of a note label starts
with "Content note: <labels>" (never which outcome comes).  No stock event's tags carry a note label, so the game's
own text is never changed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from vf1_window_text import E, W

FOLDER_NAME = "Custom Events"
COMPILED_NAME = "Custom Events.dat"
FILTERS_SECTION = "ContentFilters"
FORMAT_LINE = "VF1CE\t1"
# A file with an If: or a Presentation is version 2 (custom_events.inc CE_FILE_VERSION): every older vf1fun.dll refuses
# its header whole instead of reading those lines wrongly. A file without them stays version 1.
FORMAT_LINE_2 = "VF1CE\t2"
# A file with a Sex change, an e-mail, a draw weight, Natural: no or a page of more than 4 choices is version 3: every
# event's E line then has 9 fields (compile_events). A file that needs none of them stays version 1 or 2, byte for byte.
FORMAT_LINE_3 = "VF1CE\t3"
# An event's "Version:" (as the Virtual Villagers patcher's "Version:" line, vv_player_events.py TOP_KEYS): 2 for a
# player's event with Presentation: or If:, 3 for the version 3 lines (needed_version). Every older patcher refuses the
# line ("unknown line Version:", or NEWER_VERSION), so it leaves the event out instead of folding those lines into its
# text; a newer number is refused with NEWER_VERSION.
EVENT_VERSION = 3
NEWER_VERSION = "This event file was written by a newer patcher; update to use it."

# The Virtual Villagers Fun Patcher's content filters, word for word (src/vv_event_content.py FILTERS).
# Their names are shown in Content Filters' Settings window (vf1_window_text: T(FILTERS[id])).
FILTERS: dict[str, str] = {
    "F01": W("custom_events.filter.F01", "Child and baby deaths"),
    "F02": W("custom_events.filter.F02", "Pregnancy loss, stillbirth and death in childbirth"),
    "F03": W("custom_events.filter.F03", "All deaths in events"),
    "F04": W("custom_events.filter.F04", "Disappearances"),
    "F05": W("custom_events.filter.F05", "Grief and bereavement"),
    "F06": W("custom_events.filter.F06", "Serious injury, permanent impairment and amputation"),
    "F07": W("custom_events.filter.F07", "Burns, scars and lasting visible injuries"),
    "F08": W("custom_events.filter.F08", "Serious illness and medical emergencies"),
    "F09": W("custom_events.filter.F09", "Epidemics and contagion"),
    "F10": W("custom_events.filter.F10", "Difficult births and premature babies"),
    "F11": W("custom_events.filter.F11", "Severe emotional distress"),
    "F12": W("custom_events.filter.F12", "Hopelessness"),
    "F13": W("custom_events.filter.F13", "Unsettling and eerie scenes"),
    "F14": W("custom_events.filter.F14", "Implied past abuse"),
    "F15": W("custom_events.filter.F15", "Historical war, persecution, slavery and displacement"),
    "F16": W("custom_events.filter.F16", "Bullying and social cruelty"),
    "F17": W("custom_events.filter.F17", "Prejudice and discrimination as a subject"),
    "F18": W("custom_events.filter.F18", "Children in danger"),
    "F19": W("custom_events.filter.F19", "Abandonment and orphanhood"),
    "F20": W("custom_events.filter.F20", "Hunger and poverty"),
    "F21": W("custom_events.filter.F21", "Serious disasters"),
    "F22": W("custom_events.filter.F22", "Deep water and drowning"),
    "F23": W("custom_events.filter.F23", "Fires"),
    "F24": W("custom_events.filter.F24", "Animal death and serious animal injury"),
    "F25": W("custom_events.filter.F25", "Hunting and fishing"),
    "F26": W("custom_events.filter.F26", "Creepy-crawlies (snakes, spiders, insects)"),
    "F27": W("custom_events.filter.F27", "Lasting changes to a villager"),
    "F28": W("custom_events.filter.F28", "Teen romance and intimacy"),
}
FILTER_IDS = tuple(FILTERS)

# The Virtual Villagers patcher's content notes (NOTE_LABELS), in its order, and the filters each one names.
NOTE_LABELS: dict[str, tuple[str, ...]] = {
    "Child death": ("F01",),
    "Pregnancy loss": ("F02",),
    "Bereavement": ("F03", "F05"),
    "Serious injury": ("F06",),
    "Disappearance": ("F04",),
    "Historical suffering": ("F15",),
    "Emotional distress": ("F11", "F12"),
}
NOTE_PREFIX = "Content note: "

# The game's own Random Events whose own words touch a filter (event list index 1..71: the game's titles in
# docs/game-mechanics/events_registry.tsv; the full texts were read from the vanilla executable's string table).
# Every other stock event touches none.  An owner decision may add or remove any of these.
STOCK_EVENT_FILTERS: dict[int, tuple[str, ...]] = {
    17: ("F07", "F23"),   # "How've you been?" (Sam): "I fell down some stairs ... oh, and I caught on fire"
    18: ("F16",),         # "Remember me?" (Jo): "I never liked your hair ... Good Riddance"
    37: ("F21",),         # The Earthquake: "your house has suffered some damage"
    40: ("F08",),         # Allergy Season: gives villagers a sickness (the sickness effect's filter, as in VV)
    49: ("F19",),         # The Little Visitor (boy): "a little boy ... who appears to be abandoned"
    50: ("F19",),         # The Little Visitor (girl): the same words
    68: ("F08",),         # The Power Failure: "Take a chance" can give an upset stomach (the sickness effect)
}
STOCK_EVENT_COUNT = 71
# Their titles, as the game shows them (the e-mails by their subject lines).
STOCK_EVENT_TITLES = {17: "How've you been? (Sam)", 18: "Remember me?", 37: "The Earthquake", 40: "Allergy Season",
                      49: "The Little Visitor (boy)", 50: "The Little Visitor (girl)", 68: "The Power Failure"}

# Effects (the numbers vf1fun.dll's custom_events.inc reads).
EFFECT_CODES = {
    "money": 1, "food": 2, "food_set": 3, "happiness": 4, "health": 5, "energy": 6, "fed": 7, "sick": 8,
    "cure": 9, "promote": 10, "house_mess": 11, "weeds": 12, "clean_house": 13, "clean_yard": 14,
    # after More Events' own 15..19 (vf1_more_events.MORE_CODES): custom_events.inc CE_PRESENTATION
    "presentation": 20,
    # after More Events' hair (21): custom_events.inc CE_SEX_CHANGE, the Virtual Villagers patcher's own number
    "sex_change": 22,
    # Version: 3 only (27 is the Virtual Families 2 patcher's sex change); custom_events.inc CE_LIKE .. CE_GIVE_TRAY_ITEM
    "like": 23, "dislike": 24, "age": 25, "rename": 26, "hairstyle": 28, "adopt": 29, "child": 30,
    "give_collectible": 31, "give_tray_item": 32,
    # a stat set to 0..100 (Health: set 0 person; the owner, 2026-12-30): CE_HAPPINESS_SET ..
    "happiness_set": 33, "health_set": 34, "energy_set": 35, "fed_set": 36,
}
STAT_SETS = ("happiness_set", "health_set", "energy_set", "fed_set")
# A health of 0 is a death (Effect.kills): "Child and baby deaths" and "All deaths in events", whoever it is for.
DEATH_FILTERS = ("F01", "F03")
TARGET_PERSON, TARGET_EVERYONE = 0, 1
SYMPTOMS = {"upset stomach": 2, "allergies": 6}   # the Power Failure's and Allergy Season's SetSymptom numbers
# Presentation: other (1, the other sex's style) or own (0, their own again); on / off are the same words.
PRESENTATIONS = {"other": 1, "own": 0, "on": 1, "off": 0}
# The sickness effect carries F08 (as the Virtual Villagers patcher's EFFECT_FILTERS "sick"); a gender presentation
# or a sex change F27, "Lasting changes to a villager" (the Virtual Villagers patcher tags its appearance outcomes
# so), and so does More Events' new hairstyle ("hair", vf1_more_events.MORE_CODES; a player's file never has it): VV's "The Changing Hair
# Color" (anrel30) is F27 on its hair outcomes (the main PC, 2026-12-15).
EFFECT_FILTERS = {"sick": ("F08",), "presentation": ("F27",), "sex_change": ("F27",), "hair": ("F27",),
                  "hairstyle": ("F27",)}
# An outcome's If: in a player's file (More Events have these and their own: vf1_more_events.CONDITIONS), with the
# number custom_events.inc reads (CE_IF_PRESENTATION; more_events.inc ME_IF_PRESENTATION is the same).
CONDITIONS = {"presentation available": 5}

MAX_TITLE = 60
MAX_CHOICE = 60
MAX_TEXT = 20000
MAX_CHOICES = 7
MAX_CHOICES_BEFORE_3 = 4       # what an event without Version: 3 may have (every older patcher's limit)
MAX_OUTCOMES = 8
MAX_EFFECTS = 16
MAX_PAGES = 32
MAX_EVENTS = 200
MAX_MONEY = 1_000_000
MAX_FOOD = 100_000
MAX_WEIGHT = 1000
MAX_MESS = 15
MAX_HEADER = 60                # an e-mail's Subject: and From:
MAX_DRAW_WEIGHT = 10_000
MAX_AGE_CHANGE = 35            # Age: years added or taken; the game's side keeps a grown-up 18 or more, a child 5 or more
AGE_SET = (5, 75)              # Age: set
CHILD_AGES = (2, 13)           # Adopt: and Child:, as the family page's own
MAX_NAME = 18                  # Rename: the letters the game's own name box takes
# Adopt: and Child: (Effect.b), as the game's sexes, and either.
CHILD_SEXES = {"boy": 0, "girl": 1, "any": 2}

# How an event comes, with the number of the compiled file (custom_events.inc CE_KIND_POPUP, CE_KIND_EMAIL).
KINDS = {"popup": 1, "email": 2}
_KIND_WORDS = {"popup": "popup", "email": "email", "e-mail": "email"}
KEYWORDS = ("event", "enabled", "example", "content", "text", "page", "choice", "outcome", "result", "next", "money",
            "food", "happiness", "health", "energy", "fed", "sick", "cure", "promote", "house mess", "weeds",
            "clean house", "clean yard", "presentation", "if", "version")
# Keywords only in an event with Version: 3 (every other event reads such a line as it always did).
HEADER_KEYWORDS_3 = ("kind", "subject", "from", "draw weight", "natural")
EFFECT_KEYWORDS_3 = ("sex change", "like", "dislike", "age", "rename", "hairstyle", "adopt", "child", "collectible",
                     "tray item")
_EFFECT_KINDS_3 = frozenset(("like", "dislike", "age", "rename", "hairstyle", "adopt", "child", "give_collectible",
                             "give_tray_item") + STAT_SETS)
KEYWORDS_3 = HEADER_KEYWORDS_3 + EFFECT_KEYWORDS_3
_KEY_LINE = re.compile(r"^([A-Za-z][A-Za-z ]*?)\s*:\s?(.*)$")


@dataclass
class Effect:
    kind: str
    a: int = 0
    b: int = 0
    target: int = TARGET_PERSON
    name: str = ""              # Rename: the new first name; "" a random one

    @property
    def risky(self) -> bool:
        return ((self.kind == "health" and self.a < 0) or (self.kind == "food_set" and self.a == 0)
                or (self.kind == "health_set" and self.a < 100))

    @property
    def kills(self) -> bool:
        """Health set to 0: how the game marks a death."""
        return self.kind == "health_set" and self.a == 0

    @property
    def changes_family(self) -> bool:
        """It changes a family member or the family for good, so the game asks "at your own risk" too when picked."""
        return self.kind in ("sex_change", "age", "rename", "adopt", "child")


@dataclass
class Outcome:
    weight: int = 1
    result: str = ""
    next: str = ""
    content: list[str] = field(default_factory=list)
    effects: list[Effect] = field(default_factory=list)
    line: int = 0
    conditions: list[str] = field(default_factory=list)    # its If: (CONDITIONS; More Events' own too), at most one


@dataclass
class Choice:
    label: str
    outcomes: list[Outcome] = field(default_factory=list)
    line: int = 0


@dataclass
class Page:
    name: str
    text: str = ""
    choices: list[Choice] = field(default_factory=list)
    line: int = 0


@dataclass
class CustomEvent:
    title: str
    file: str = ""
    line: int = 0
    enabled: bool = True
    example: bool = False
    content: list[str] = field(default_factory=list)
    pages: list[Page] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    version: int = 1        # its Version: (needed_version says which one it must have)
    kind: str = "popup"     # Kind: popup or email (KINDS)
    subject: str = ""       # an email's Subject: ("": the title)
    sender: str = ""        # an email's From: ("": Your Neighbors)
    draw_weight: int = 1    # Draw weight: (against the others, when it comes by itself)
    natural: bool = True    # Natural: may it come by itself
    more: object = None     # More Events' own lines (vf1_more_events.More); None for a custom event

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def risky(self) -> bool:
        return any(e.risky for p in self.pages for c in p.choices for o in c.outcomes for e in o.effects)

    @property
    def changes_family(self) -> bool:
        return any(e.changes_family for p in self.pages for c in p.choices for o in c.outcomes for e in o.effects)

    def tags(self) -> set[str]:
        """Every filter the event can touch (its own, its outcomes', and its effects')."""
        out = set(self.content)
        for p in self.pages:
            for c in p.choices:
                for o in c.outcomes:
                    out |= outcome_tags(o)
        return out


def outcome_tags(o: Outcome) -> set[str]:
    tags = set(o.content)
    for e in o.effects:
        tags |= set(EFFECT_FILTERS.get(e.kind, ()))
        if e.kills:
            tags |= set(DEATH_FILTERS)
    return tags


# ---------------------------------------------------------------- parsing
def _number(text: str) -> int | None:
    t = text.strip().replace(",", "").replace("$", "")
    if re.fullmatch(r"[+-]?\d+", t):
        return int(t)
    return None


def _target(words: str) -> int | None:
    w = words.strip().lower()
    if w in ("", "person", "the person"):
        return TARGET_PERSON
    if w in ("everyone", "all", "everybody"):
        return TARGET_EVERYONE
    return None


def like_words() -> tuple[str, ...]:
    """The game's own words for what a family member likes or dislikes (one list for both), in its order."""
    from vf1_game_mechanics_family import LIKE_WORDS
    return LIKE_WORDS


def _for_the_person(words: str) -> str:
    """`words` without "person" at its end: these effects are for the event's person only."""
    return re.sub(r"\s+(the\s+)?person$", "", words.strip(), flags=re.IGNORECASE)


def _effect_3(key: str, value: str) -> tuple[Effect | None, str]:
    """One of EFFECT_KEYWORDS_3's lines but Sex change:, or (None, the reason)."""
    name, v = key.capitalize(), _for_the_person(" ".join(value.split()))
    low = v.lower()
    if key in ("like", "dislike"):
        found = next((i for i, word in enumerate(like_words()) if word.lower() == low), None)
        if found is None:
            return None, f"{name}: write one of the game's own words, such as running or snakes, then person"
        return Effect(key, found), ""
    if key == "age":
        if low.startswith("set"):
            n = _number(low[3:])
            if n is None or not AGE_SET[0] <= n <= AGE_SET[1]:
                return None, f"Age: set needs a number of years from {AGE_SET[0]} to {AGE_SET[1]}"
            return Effect("age", n, 1), ""
        n = _number(low)
        if n is None or n == 0 or not -MAX_AGE_CHANGE <= n <= MAX_AGE_CHANGE:
            return None, f"Age: needs years from -{MAX_AGE_CHANGE} to +{MAX_AGE_CHANGE} (not 0), or set and an age"
        return Effect("age", n), ""
    if key == "rename":
        if low == "random":
            return Effect("rename"), ""
        if not v or low in ("person", "the person"):
            return None, "Rename: write the new first name or random, then person"
        if len(v) > MAX_NAME:
            return None, f"Rename: the name is longer than {MAX_NAME} characters"
        return Effect("rename", name=v), ""
    if key == "hairstyle":
        if low != "random":
            return None, "Hairstyle: write random person"
        return Effect("hairstyle"), ""
    if key in ("adopt", "child"):
        m = re.fullmatch(r"(boy|girl|any)\s+(\d+)(\s+house)?", low)
        if not m or not CHILD_AGES[0] <= int(m.group(2)) <= CHILD_AGES[1]:
            return None, f"{name}: write girl, boy or any, then an age from {CHILD_AGES[0]} to {CHILD_AGES[1]}, then house"
        return Effect(key, int(m.group(2)), CHILD_SEXES[m.group(1)]), ""
    if low not in ("yes", ""):
        return None, f"{name}: write yes"
    return Effect("give_" + key.replace(" ", "_")), ""


def _effect(key: str, value: str) -> tuple[Effect | None, str]:
    """One effect line, or (None, the reason)."""
    v = value.strip()
    low = v.lower()
    if key == "sex change":
        if low not in ("yes", "", "person", "the person"):
            return None, "Sex change: write yes (it is for the event's person)"
        return Effect("sex_change"), ""
    if key in EFFECT_KEYWORDS_3:
        return _effect_3(key, value)
    if key in ("money", "food"):
        limit = MAX_MONEY if key == "money" else MAX_FOOD
        if key == "food" and low.startswith("set"):
            n = _number(low[3:])
            if n is None or not 0 <= n <= limit:
                return None, f"Food: set needs a number from 0 to {limit:,}"
            return Effect("food_set", n), ""
        m = re.fullmatch(r"([+-]?[\d,$]+)\s+to\s+([+-]?[\d,$]+)", low)
        if m:
            a, b = _number(m.group(1)), _number(m.group(2))
        else:
            a = b = _number(low)
        if a is None or b is None:
            return None, f"{key.capitalize()}: needs a number such as +50, -20 or 5 to 50"
        if a > b:
            a, b = b, a
        if a < -limit or b > limit:
            return None, f"{key.capitalize()}: the number must be from -{limit:,} to {limit:,}"
        if a == 0 and b == 0:
            return None, f"{key.capitalize()}: 0 changes nothing"
        return Effect(key, a, b), ""
    if key in ("happiness", "health", "energy", "fed"):
        if low.startswith("set"):
            m = re.fullmatch(r"set\s+(\d+)\s*(.*)", low)
            if not m or int(m.group(1)) > 100:
                return None, f"{key.capitalize()}: set needs a number from 0 to 100, then everyone or person"
            target = _target(m.group(2))
            if target is None:
                return None, f"{key.capitalize()}: after the number write everyone or person"
            return Effect(key + "_set", int(m.group(1)), 0, target), ""
        m = re.fullmatch(r"([+-]?\d+)\s*(.*)", low)
        if not m:
            return None, f"{key.capitalize()}: needs a number from -100 to +100, then everyone or person"
        n, target = int(m.group(1)), _target(m.group(2))
        if not -100 <= n <= 100 or n == 0:
            return None, f"{key.capitalize()}: the number must be from -100 to +100 (not 0; write set 0 to make it 0)"
        if target is None:
            return None, f"{key.capitalize()}: after the number write everyone or person"
        return Effect(key, n, 0, target), ""
    if key == "sick":
        for name, symptom in SYMPTOMS.items():
            if low.startswith(name):
                target = _target(low[len(name):])
                if target is None:
                    break
                return Effect("sick", symptom, 0, target), ""
        return None, "Sick: write allergies or upset stomach, then everyone or person"
    if key in ("cure", "promote"):
        target = _target(low)
        if target is None:
            return None, f"{key.capitalize()}: write everyone or person"
        return Effect(key, 0, 0, target), ""
    if key in ("house mess", "weeds"):
        n = _number(low)
        if n is None or not 1 <= n <= MAX_MESS:
            return None, f"{key.capitalize()}: needs a number from 1 to {MAX_MESS}"
        return Effect(key.replace(" ", "_"), n), ""
    if key in ("clean house", "clean yard"):
        if low not in ("yes", ""):
            return None, f"{key.capitalize()}: write yes"
        return Effect(key.replace(" ", "_")), ""
    if key == "presentation":
        words = low.split()
        if not words or words[0] not in PRESENTATIONS or _target(" ".join(words[1:])) != TARGET_PERSON:
            return None, "Presentation: write other or own (the event's person)"
        return Effect("presentation", PRESENTATIONS[words[0]]), ""
    return None, f"unknown effect {key}"


def condition(value: str) -> tuple[str, str]:
    """A player's If: (CONDITIONS), or ("", the reason)."""
    low = " ".join(value.strip().lower().split())
    if low not in CONDITIONS:
        return "", "If: write " + ", ".join(CONDITIONS)
    return low, ""


def parse_filter_ids(value: str) -> tuple[list[str], list[str]]:
    ids, bad = [], []
    for part in re.split(r"[,;\s]+", value.strip()):
        if not part:
            continue
        p = part.upper()
        if re.fullmatch(r"F\d", p):
            p = "F0" + p[1:]
        (ids if p in FILTERS else bad).append(p if p in FILTERS else part)
    return ids, bad


def _yes(value: str) -> bool | None:
    v = value.strip().lower()
    return True if v in ("yes", "y", "on", "true", "1") else False if v in ("no", "n", "off", "false", "0") else None


def keywords_for(version: int) -> tuple[str, ...]:
    """The keywords of a player's event with this Version:."""
    return KEYWORDS + (KEYWORDS_3 if version >= 3 else ())


def _versions(lines: list[str]) -> dict[int, int]:
    """Each event's Version: (its Event: line's number from 1 -> the last whole number written), read ahead: which
    lines are keywords depends on it, and Version: may stand under them."""
    out: dict[int, int] = {}
    start = 0
    for number, raw in enumerate(lines, 1):
        m = _KEY_LINE.match(raw.strip())
        key = m.group(1).strip().lower() if m else ""
        if key == "event":
            start = number
            out[start] = 1
        elif key == "version" and start and raw[:1] not in " \t":
            value = m.group(2).strip()
            if value.isascii() and value.isdigit() and len(value) < 10:
                out[start] = int(value)
    return out


def _needs_3(what: str) -> str:
    return (f"{what} needs Version: 3 (older patchers then leave it out instead of misreading it)")


def _header_line(ev: CustomEvent, key: str, value: str) -> str:
    """One of HEADER_KEYWORDS_3 read into the event: "", or the reason it cannot be."""
    name = key.capitalize()
    v = " ".join(value.split())
    if key == "kind":
        if v.lower() not in _KIND_WORDS:
            return "Kind: write popup or email"
        ev.kind = _KIND_WORDS[v.lower()]
    elif key in ("subject", "from"):
        if not v:
            return f"{name}: needs 1 to {MAX_HEADER} characters"
        if len(v) > MAX_HEADER:
            return f"{name}: is longer than {MAX_HEADER} characters"
        setattr(ev, "sender" if key == "from" else "subject", v)
    elif key == "draw weight":
        n = _number(v)
        if n is None or not 1 <= n <= MAX_DRAW_WEIGHT:
            return f"Draw weight: write a whole number from 1 to {MAX_DRAW_WEIGHT:,}"
        ev.draw_weight = n
    else:
        flag = _yes(v)
        if flag is None:
            return "Natural: write yes or no"
        ev.natural = flag
    return ""


def parse(text: str, file: str = "", more=None) -> list[CustomEvent]:
    """Every event in one file's text, each with its problems (an event with problems is never compiled).

    ``more`` is vf1_more_events.MoreSyntax for the built-in More Events list only: its extra lines (Kind:, Who:,
    Needs:, If: and its effects) are never read in a player's custom event file."""
    keywords = KEYWORDS + (tuple(k for k in more.KEYWORDS if k not in KEYWORDS) if more else ())
    events: list[CustomEvent] = []
    ev: CustomEvent | None = None
    page: Page | None = None
    choice: Choice | None = None
    outcome: Outcome | None = None
    target: tuple[object, str] | None = None     # (object, attribute) the following text lines continue
    all_lines = text.splitlines()
    versions = _versions(all_lines) if more is None else {}
    plain = keywords
    seen: set[str] = set()                       # the version 3 lines this event already has
    for number, raw in enumerate(all_lines, 1):
        line = raw.rstrip()
        if line.lstrip().startswith("#") and not (target and raw[:1] in " \t"):
            continue
        m = _KEY_LINE.match(line.strip())
        key = m.group(1).strip().lower() if m else ""
        if key == "event":
            keywords = plain + (KEYWORDS_3 if versions.get(number, 1) == 3 else ())
            seen = set()
        if m and key in keywords:
            value = m.group(2)
            target = None
            if key == "event":
                ev = CustomEvent(value.strip(), file, number)
                page = Page("start", line=number)
                ev.pages.append(page)
                choice = outcome = None
                events.append(ev)
                if not ev.title:
                    ev.problems.append(f"line {number}: Event: needs a title")
                elif len(ev.title) > MAX_TITLE:
                    ev.problems.append(f"line {number}: the title is longer than {MAX_TITLE} characters")
                continue
            if ev is None:
                continue        # lines before the first Event: (notes, the file's own help) are skipped
            where = f"line {number}"
            if more is not None and key in more.EVENT_KEYS:
                why = more.event_key(ev, key, value)
                if why:
                    ev.problems.append(f"{where}: {why}")
            elif key == "version":
                low = value.strip()
                if raw[:1] in " \t":
                    ev.problems.append(f"{where}: Version: write it at the start of its line")
                elif not (low.isascii() and low.isdigit()) or int(low) < 1:   # only 0-9: "²".isdigit() too
                    ev.problems.append(f"{where}: Version: write 1, 2 or {EVENT_VERSION}")
                elif int(low) > EVENT_VERSION:
                    ev.problems.append(f"{where}: {NEWER_VERSION}")
                else:
                    ev.version = int(low)
            elif more is None and key in HEADER_KEYWORDS_3:
                name = key.capitalize()
                if key in seen:
                    why = f"this event already has a {name}:"
                elif ev.pages[0].text or len(ev.pages) > 1 or page.choices:
                    why = f"{name}: write it right under Event:, before Text:"
                else:
                    why = _header_line(ev, key, value)
                seen.add(key)
                if why:
                    ev.problems.append(f"{where}: {why}")
            elif key in ("enabled", "example"):
                flag = _yes(value)
                if flag is None:
                    ev.problems.append(f"{where}: {key.capitalize()}: write yes or no")
                elif key == "enabled":
                    ev.enabled = flag
                else:
                    ev.example = flag
            elif key == "content":
                ids, bad = parse_filter_ids(value)
                if bad:
                    ev.problems.append(f"{where}: Content: unknown filter {', '.join(bad)} (F01 to F28)")
                (outcome.content if outcome is not None else ev.content).extend(ids)
            elif key == "text":
                if page.text:
                    ev.problems.append(f"{where}: this page already has a Text:")
                page.text = value.strip()
                target = (page, "text")
            elif key == "page":
                name = value.strip()
                if not name:
                    ev.problems.append(f"{where}: Page: needs a name")
                elif any(p.name.lower() == name.lower() for p in ev.pages):
                    ev.problems.append(f"{where}: there is already a page called {name}")
                page = Page(name, line=number)
                ev.pages.append(page)
                choice = outcome = None
            elif key == "choice":
                label = value.strip()
                if not label:
                    ev.problems.append(f"{where}: Choice: needs the button's words")
                elif len(label) > MAX_CHOICE:
                    ev.problems.append(f"{where}: a choice is longer than {MAX_CHOICE} characters")
                choice = Choice(label, line=number)
                page.choices.append(choice)
                outcome = None
            elif key == "outcome":
                choice = choice or _ok_choice(page, number)
                weight = _number(value) if value.strip() else 1
                if weight is None or not 1 <= weight <= MAX_WEIGHT:
                    ev.problems.append(f"{where}: Outcome: the weight must be a whole number from 1 to {MAX_WEIGHT}")
                    weight = 1
                outcome = Outcome(weight, line=number)
                choice.outcomes.append(outcome)
            else:
                choice = choice or _ok_choice(page, number)
                if outcome is None:
                    if choice.outcomes:
                        outcome = choice.outcomes[-1]
                    else:
                        outcome = Outcome(line=number)
                        choice.outcomes.append(outcome)
                if key == "result":
                    if outcome.result:
                        ev.problems.append(f"{where}: this outcome already has a Result:")
                    outcome.result = value.strip()
                    target = (outcome, "result")
                elif key == "next":
                    if outcome.next:
                        ev.problems.append(f"{where}: this outcome already has a Next:")
                    outcome.next = value.strip()
                elif key == "if":
                    cond, why = (more.condition if more is not None else condition)(value)
                    if why:
                        ev.problems.append(f"{where}: {why}")
                    elif outcome.conditions:
                        ev.problems.append(f"{where}: this outcome already has an If:")
                    else:
                        outcome.conditions.append(cond)
                else:
                    effect, why = (more.effect if more is not None and key in more.OUTCOME_KEYS else _effect)(key, value)
                    if effect is None:
                        ev.problems.append(f"{where}: {why}")
                    else:
                        outcome.effects.append(effect)
            continue
        # A line that starts, not indented, like a keyword ("Mony: 5") is a mistyped keyword, even inside a text:
        # a text line that really starts that way is written indented, as every continued line may be.
        if more is None and key in KEYWORDS_3 and ev is not None and (target is None or line[:1] not in " \t"):
            ev.problems.append(f"line {number}: " + _needs_3(m.group(1).strip().capitalize() + ":"))
            continue
        if m and line[:1] not in " \t" and ev is not None and (target is None or len(key.split()) <= 2):
            ev.problems.append(f"line {number}: unknown line {m.group(1).strip()}: (a keyword is misspelt, or a "
                               f"line of text: indent it)")
            continue
        if target is not None:
            obj, attr = target
            old = getattr(obj, attr)
            words = line.strip()
            if not words:           # a blank line: a new paragraph
                new = old if not old or old.endswith("\n\n") else old.rstrip("\n") + "\n\n"
            elif not old or old.endswith("\n"):
                new = old + words
            else:                   # the same paragraph: the popup wraps it
                new = old + " " + words
            setattr(obj, attr, new)
        elif line.strip() and ev is not None:
            ev.problems.append(f"line {number}: this line is not part of a Text: or Result: (indent it, or start it "
                               f"with a keyword)")
    for ev in events:
        _check(ev, MAX_CHOICES if more is None else MAX_CHOICES_BEFORE_3)
        if more is not None:
            continue
        if ev.kind != "email" and (ev.subject or ev.sender):
            ev.problems.append(f"line {ev.line}: Subject: and From: are only for an event with Kind: email")
        needed = needed_version(ev)
        if ev.version >= needed:
            continue
        if any(x.kind in STAT_SETS for p in ev.pages for c in p.choices for o in c.outcomes for x in o.effects):
            ev.problems.append(f"line {ev.line}: " + _needs_3("Happiness:, Health:, Energy: or Fed: with set"))
            continue
        crowded = next((p for p in ev.pages if len(p.choices) > MAX_CHOICES_BEFORE_3), None)
        if crowded:                        # Kind: and the like were not even read without Version: 3
            ev.problems.append(f"line {crowded.line}: "
                               + _needs_3(f"a page with more than {MAX_CHOICES_BEFORE_3} choices"))
        else:
            ev.problems.append(f"line {ev.line}: an event with Presentation: or If: starts with Version: "
                               f"{needed} (older patchers then leave it out instead of misreading it)")
    return events


def needed_version(ev: CustomEvent) -> int:
    """The lowest version that holds the event: 3 with an e-mail, a draw weight, Natural: no, a page of more than 4
    choices or one of EFFECT_KEYWORDS_3 or STAT_SETS, 2 with a Presentation: or an If: (the lines an older reader does not know),
    else 1."""
    outcomes = [o for p in ev.pages for c in p.choices for o in c.outcomes]
    kinds = {x.kind for o in outcomes for x in o.effects}
    if ("sex_change" in kinds or kinds & _EFFECT_KINDS_3 or ev.kind == "email" or ev.draw_weight != 1 or not ev.natural
            or any(len(p.choices) > MAX_CHOICES_BEFORE_3 for p in ev.pages)):
        return 3
    return 2 if "presentation" in kinds or any(o.conditions for o in outcomes) else 1


def _ok_choice(page: Page, number: int) -> Choice:
    """The one OK button of a page written without a Choice:."""
    choice = Choice("", line=number)
    page.choices.append(choice)
    return choice


def _check(ev: CustomEvent, most_choices: int = MAX_CHOICES) -> None:
    """Every rule a whole event must pass (problems are added to ev.problems)."""
    for page in ev.pages:
        page.text = page.text.strip("\n")
        for c in page.choices:
            for o in c.outcomes:
                o.result = o.result.strip("\n")
    if not 1 <= ev.draw_weight <= MAX_DRAW_WEIGHT:           # the library's box (a file's line is checked as it is read)
        ev.problems.append(f"Draw weight: write a whole number from 1 to {MAX_DRAW_WEIGHT:,}")
    names = {p.name.lower(): i for i, p in enumerate(ev.pages)}
    if len(ev.pages) > MAX_PAGES:
        ev.problems.append(f"more than {MAX_PAGES} pages")
    for page in ev.pages:
        where = "the first page" if page.name == "start" else f"page {page.name}"
        if not page.text:
            ev.problems.append(f"{where} has no Text:")
        if len(page.text) > MAX_TEXT:
            ev.problems.append(f"{where}: the text is longer than {MAX_TEXT:,} characters")
        labelled = [c for c in page.choices if c.label]
        if labelled and len(labelled) != len(page.choices):
            ev.problems.append(f"{where}: an Outcome or effect comes before the page's first Choice:")
        if len(page.choices) > most_choices:
            ev.problems.append(f"{where}: more than {most_choices} choices")
        for c in page.choices:
            if c.label and not c.outcomes:
                c.outcomes.append(Outcome(line=c.line))      # a choice with nothing written: it just closes
            if len(c.outcomes) > MAX_OUTCOMES:
                ev.problems.append(f"{where}: a choice has more than {MAX_OUTCOMES} outcomes")
            if any(cond in CONDITIONS for o in c.outcomes for cond in o.conditions) and \
                    all(o.conditions for o in c.outcomes):
                ev.problems.append(f"line {c.line}: a choice with an If: outcome needs another outcome with no If: "
                                   f"(it comes when the If: is not true)")
            for o in c.outcomes:
                if len(o.effects) > MAX_EFFECTS:
                    ev.problems.append(f"line {o.line}: more than {MAX_EFFECTS} effects in one outcome")
                if len(o.result) > MAX_TEXT:
                    ev.problems.append(f"line {o.line}: the result is longer than {MAX_TEXT:,} characters")
                if o.next and o.next.lower() not in names:
                    ev.problems.append(f"line {o.line}: Next: there is no page called {o.next}")
                if o.next and o.next.lower() == "start":
                    ev.problems.append(f"line {o.line}: Next: cannot go back to the first page")
    if ev.problems:
        return
    # every page reachable, and no loop (the Virtual Villagers patcher's graphs are the same: a DAG)
    edges = {i: sorted({names[o.next.lower()] for c in p.choices for o in c.outcomes if o.next})
             for i, p in enumerate(ev.pages)}
    state: dict[int, int] = {}

    def visit(i: int, path: list[int]) -> None:
        state[i] = 1
        for j in edges[i]:
            if state.get(j) == 1:
                cyc = path[path.index(j):] + [j] if j in path else [i, j]
                ev.problems.append("a loop of pages: " + " > ".join(ev.pages[k].name for k in cyc))
            elif j not in state:
                visit(j, path + [j])
        state[i] = 2

    visit(0, [0])
    for i, p in enumerate(ev.pages):
        if i not in state:
            ev.problems.append(f"page {p.name} is never reached (no outcome's Next: names it)")


def load_folder(folder: Path) -> list[CustomEvent]:
    """Every event in every .txt file of the folder (sorted by file name), read as UTF-8."""
    events: list[CustomEvent] = []
    if not folder.is_dir():
        return events
    for path in sorted(folder.glob("*.txt"), key=lambda p: p.name.lower()):
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            bad = CustomEvent(path.stem, path.name)
            bad.problems.append(f"the file could not be read as UTF-8 text ({exc.__class__.__name__})")
            events.append(bad)
            continue
        events.extend(parse(text, path.name))
    return events


# ---------------------------------------------------------------- filters and notes
@dataclass
class Prepared:
    """An event as it would be compiled under the ticked filters: None when the filters keep it out (``reason``, in
    English; ``filters``, the filters that keep it out, and ``every_outcome``, whether it is because a choice lost
    every outcome, for compile_events' report)."""
    event: CustomEvent | None
    reason: str = ""
    filters: tuple[str, ...] = ()
    every_outcome: bool = False


def apply_filters(ev: CustomEvent, ticked: set[str]) -> Prepared:
    """The event with every outcome the ticked filters drop removed (and the pages only they reached), or the reason
    it is kept out."""
    if not ticked:
        return Prepared(ev)
    hit = set(ev.content) & ticked
    if hit:
        return Prepared(None, "content filters " + ", ".join(sorted(hit)), tuple(sorted(hit)))
    import copy
    out = copy.deepcopy(ev)
    for page in out.pages:
        for c in page.choices:
            c.dropped = [o for o in c.outcomes if outcome_tags(o) & ticked]
            c.outcomes = [o for o in c.outcomes if not (outcome_tags(o) & ticked)]
    # the pages the kept outcomes still reach; a page reached only through a dropped outcome is dropped with it
    names = {p.name.lower(): p for p in out.pages}
    reached, todo = {"start"}, ["start"]
    while todo:
        p = names[todo.pop()]
        for c in p.choices:
            for o in c.outcomes:
                n = o.next.lower()
                if n and n not in reached:
                    reached.add(n)
                    todo.append(n)
    out.pages = [p for p in out.pages if p.name.lower() in reached]
    # only a choice the player can still reach that lost every outcome keeps the event out; so does one left with
    # only If: outcomes (the one for when the If: is not true was dropped: nothing could come then, as _check says)
    for page in out.pages:
        for c in page.choices:
            if not c.outcomes or (c.dropped and all(o.conditions for o in c.outcomes)):
                hits = sorted(set().union(*(outcome_tags(o) & ticked for o in c.dropped)))
                why = " (every outcome of a choice)" if not c.outcomes else \
                    " (every outcome of a choice that has no If:)"
                return Prepared(None, "content filters " + ", ".join(hits) + why, tuple(hits), True)
    for page in out.pages:
        for c in page.choices:
            del c.dropped
    return Prepared(out)


def note_labels(ev: CustomEvent) -> list[str]:
    tags = ev.tags()
    return [label for label, ids in NOTE_LABELS.items() if tags & set(ids)]


def stock_events_kept_out(ticked: set[str]) -> list[int]:
    return sorted(i for i, tags in STOCK_EVENT_FILTERS.items() if set(tags) & ticked)


def filters_mask(ticked: set[str]) -> int:
    """The ticked filters as bits (F01 = bit 0), as vf1fun.dll reads them."""
    return sum(1 << FILTER_IDS.index(f) for f in ticked if f in FILTERS)


def stock_masks() -> list[int]:
    """Each stock event's filters as bits, index 0..71 (0 unused), as custom_events.inc's kStockEventFilters."""
    return [filters_mask(set(STOCK_EVENT_FILTERS.get(i, ()))) for i in range(STOCK_EVENT_COUNT + 1)]


def filters_ini_values(ticked: set[str], notes: bool) -> dict[str, str]:
    """settings.ini's [ContentFilters]: one line per filter (1 ticked), and Notes."""
    values = {f: "1" if f in ticked else "0" for f in FILTER_IDS}
    values["Notes"] = "1" if notes else "0"
    return values


def read_filters_ini(values: dict[str, str]) -> set[str]:
    return {f for f in FILTER_IDS if str(values.get(f, "0")).strip() == "1"}


# ---------------------------------------------------------------- compiling
def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "").replace("\n", "\\n")


def compile_events(events: list[CustomEvent], ticked: set[str] = frozenset(), notes: bool = False,
                   tr=E) -> tuple[bytes, list[str]]:
    """The .dat vf1fun.dll reads, and one line per event saying what happened to it (in English, for the patch log;
    Custom Events' Settings window passes tr=vf1_window_text.T to show it in the window's words).

    Lines (UTF-8, tab-separated, "\\n" "\\t" "\\\\" escaped):
        VF1CE 1                                                  (2 when an event has an If: or a Presentation, 3
                                                                 when one needs Version: 3: needed_version)
        E <title> <risky 0/1> <page count>                       an event; in a version 3 file every one goes on with
          [<kind> <subject> <from> <draw weight> <natural 0/1>]  these (kind 1 popup, 2 email; an empty subject or
                                                                 from is the default)
        P <text>                                                 its pages, in order (page 0 first)
        C <label> <outcome count>                                the page's choices ("" = one OK button)
        O <weight> <next page or -1> <effect count> <result> [<if>]   a choice's outcomes (<if>: CONDITIONS, only
                                                                     when it has one)
        X <code> <a> <b> <target> [<name>]                       an outcome's effects (<name>: a Rename's, only when
                                                                 it is not random)
    """
    report: list[str] = []
    lines = [FORMAT_LINE]
    heads: list[tuple[int, CustomEvent]] = []    # each E line's place, for the version 3 fields
    count = 0
    version = 1
    for ev in events:
        label = f"{ev.file}: {ev.title or tr('custom_events.no_title', '(no title)')}"
        if not ev.ok:
            report.append(tr("custom_events.not_used", "{event}: NOT USED, {problems}", event=label,
                             problems="; ".join(ev.problems)))
            continue
        if not ev.enabled:
            report.append(tr("custom_events.off", "{event}: off (Enabled: no)", event=label))
            continue
        prepared = apply_filters(ev, set(ticked))
        if prepared.event is None:
            if prepared.every_outcome:
                report.append(tr("custom_events.kept_out_choice", "{event}: kept out by your content filters "
                                 "{filters} (every outcome of a choice)", event=label,
                                 filters=", ".join(prepared.filters)))
            else:
                report.append(tr("custom_events.kept_out", "{event}: kept out by your content filters {filters}",
                                 event=label, filters=", ".join(prepared.filters)))
            continue
        if count >= MAX_EVENTS:
            report.append(tr("custom_events.too_many", "{event}: NOT USED, more than {count} events", event=label,
                             count=MAX_EVENTS))
            continue
        e = prepared.event
        version = max(version, needed_version(e))
        index = {p.name.lower(): i for i, p in enumerate(e.pages)}
        heads.append((len(lines), e))
        lines.append("\t".join(("E", _esc(e.title), "1" if e.risky else "0", str(len(e.pages)))))
        labels = note_labels(e) if notes else []
        for i, p in enumerate(e.pages):
            text = p.text
            if i == 0 and labels:
                text = NOTE_PREFIX + ", ".join(labels) + "\n\n" + text
            lines.append("P\t" + _esc(text) + "\t" + str(len(p.choices)))
            for c in p.choices:
                lines.append("\t".join(("C", _esc(c.label), str(len(c.outcomes)))))
                for o in c.outcomes:
                    nxt = index[o.next.lower()] if o.next else -1
                    fields = ["O", str(o.weight), str(nxt), str(len(o.effects)), _esc(o.result)]
                    if o.conditions:
                        fields.append(str(CONDITIONS[o.conditions[0]]))
                    lines.append("\t".join(fields))
                    for x in o.effects:
                        lines.append("\t".join(("X", str(EFFECT_CODES[x.kind]), str(x.a), str(x.b), str(x.target))
                                               + ((_esc(x.name),) if x.name else ())))
        count += 1
        if e.risky or e.changes_family:
            report.append(tr("custom_events.ready_risky", "{event}: ready (asks 'at your own risk' when you pick it)",
                             event=label))
        else:
            report.append(tr("custom_events.ready", "{event}: ready", event=label))
    lines[0] = {1: FORMAT_LINE, 2: FORMAT_LINE_2, 3: FORMAT_LINE_3}[version]
    if version >= 3:
        for at, e in heads:
            email = e.kind == "email"
            lines[at] = "\t".join((lines[at], str(KINDS[e.kind]), _esc(e.subject) if email else "",
                                   _esc(e.sender) if email else "", str(e.draw_weight), "1" if e.natural else "0"))
    return ("\r\n".join(lines) + "\r\n").encode("utf-8"), report


def default_folder(patcher_dir: Path | None = None) -> Path:
    """The patcher's "Custom Events" folder: beside How to Use.txt in a release (the bundle folder's parent), else
    the repository's release/Custom Events."""
    here = (patcher_dir or Path(__file__).resolve().parent)
    bundled = here.parent / FOLDER_NAME
    return bundled if bundled.is_dir() else here.parent / "release" / FOLDER_NAME
