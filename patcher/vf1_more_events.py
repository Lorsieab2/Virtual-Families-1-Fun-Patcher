"""More Events: the owner's new Random Events for Virtual Families 1 and 2 (approved 2026-12-03, "ok i like the
events"), the Virtual Villagers Fun Patcher's "More Island Events" for this game.

THE EVENTS.  EVENTS_TEXT below is the approved draft ("VF More Events - Proposed New Random Events"), word for word,
written in the Custom Events format (vf1_custom_events: Event:, Text:, Choice:, Outcome:, Result: and the effects)
with a few More Events lines that only this list may use (MoreSyntax): Id:, Games:, Kind:, Who:, Needs:, If: and the
effects Collectible:, Tray item:, Remove sock:, Group: and Weather:.  The same text is in both patchers (the
Virtual Families 2 patcher's src/vf2_more_events.py); each game builds the events its Games: line names (Q3: every
game the draft marks), so Virtual Families 1 has 38 (Snow Day and Weather Gadget are Virtual Families 2 only).
The draft's names are kept: (Name) is the event's family member, (he/she), (his/her), (him/her), (himself/herself)
follow that person (capitalised as written), and (Family) is the family's last name.

HOW THEY COME (the owner's answer to Q2, the Virtual Villagers patcher's rule, story_collection.inc
SC_REPLACE_PERCENT): when a natural Random Event is due, a roll against the replacement chance (the slider in More
Events' Settings... window, 0 to 100% in steps of 5: REPLACE_PERCENT_DEFAULT 30, Owner's Defaults
REPLACE_PERCENT_OWNERS_DEFAULT 50) gives one of these instead, of the
same kind (an Email Event for an e-mail, a Popup Event for a popup: Q4), drawn equally among the ones that can happen
now.  When none can, the game's own event comes as always.  The game's own events keep exactly their own odds among
themselves, and the Event Frequency slider changes how often any event comes, these included.  Every
roll and draw is vf1fun.dll's own random numbers (custom_events.inc CeRandom): the game's rand() is never called for
them.  Pick an Event lists them too (after the game's 71), and the Family History log writes each one as a
Random Event, as it writes the game's own.

THE ENGINE.  They are Custom Events' events: the same popups (their text scrolls, so nothing is ever cut), the same
outcomes and effects (custom_events.inc CeApply), the same Content Filters (an event or outcome tagged with a ticked
filter is left out, exactly as vf1_custom_events.apply_filters leaves a custom one out) and Content Notes.  They are
built into vf1fun.dll (native/vf1fun/more_events_data.inc, written by `python tools/gen_more_events.py` from this
file; tests/test_more_events.py fails when it is stale) so that every line is in the patch-strings list and can be
translated, as the rest of the patches' text.

THE PACKS (the owner's items #10 and #27, 2026-12-14).  The family-friendly events adapted from the Virtual Villagers
patcher's anthology "Love by Choice, Coming Out, Names and Presentation" are in packs: each one's "Pack:" line names
its pack, and PACKS answers every pack question in one place (its name, the setting row that turns it on, and
draw_slots, which counts a pack as ONE slot of the natural draw, as the Virtual Villagers patcher counts a series).
Nobody is ever renamed by them: a name event shows a first name drawn for it ((Chosen), CHOSEN), text only.  The
packs have a row of their own, Family Event Packs
(the owner, Q62 of 2026-12-14: "the packs get their own row like VV's: off by default, and Owner's Defaults and Select
All tick it", the Virtual Villagers patcher's Isola Grand Event Collection row): it needs More Events, and settings.ini
holds its [Patches] value FamilyEventPacks (PACKS_SETTING). The table marks each pack event (native_table) and
vf1fun.dll leaves every marked one out of MeListed without that value: never drawn, never listed by Pick an Event,
never played.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import combinations

import vf1_custom_events as ce

GAME = "VF1"

# The replacement chance (the owner, 2026-12-05: "Raise the island event replacement chance to 50%, same rules all
# games even vf", "In owners defaults only", "Slider, 50% in OD"; it was a 30-50% share drawn each time, Q2 of
# 2026-12-03). One number, 0 to 100% in steps of 5, set with the slider in More Events' Settings... window: 30 by
# default (Default Patches and Select All Patches), 50 in Owner's Defaults. The patcher writes it into settings.ini
# [MoreEvents] ReplacePercent; vf1fun.dll reads it at start (more_events.inc), REPLACE_PERCENT_DEFAULT when missing.
# Only the natural draw is replaced: Pick an Event, Roll the Dice and Custom Events never read it.
REPLACE_PERCENT_DEFAULT = 30
REPLACE_PERCENT_OWNERS_DEFAULT = 50
REPLACE_PERCENT_STEP = 5
REPLACE_PERCENT_MAX = 100
REPLACE_SECTION = "MoreEvents"
REPLACE_KEY = "ReplacePercent"
# Custom Events' "My custom events also come by themselves" (1 / 0): the player's own events join the same draw, each as
# likely as its Draw weight: says. vf1fun.dll reads it at start (more_events.inc); missing is off.
CUSTOM_NATURAL_KEY = "CustomNatural"


def replace_percent(value) -> int:
    """A replacement chance kept to 0..100 on a step of 5 (a typed "42" is 40, "43" 45); REPLACE_PERCENT_DEFAULT when
    `value` is not a number (a bool, text, NaN or nothing)."""
    if isinstance(value, str):
        text = value.strip().rstrip("%").strip()
        try:
            value = float(text)
        except ValueError:
            return REPLACE_PERCENT_DEFAULT
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return REPLACE_PERCENT_DEFAULT
    value = max(0.0, min(float(REPLACE_PERCENT_MAX), float(value)))
    steps = int(value / REPLACE_PERCENT_STEP + 0.5)          # half a step rounds up (42.5 is 45)
    return min(REPLACE_PERCENT_MAX, steps * REPLACE_PERCENT_STEP)

# ---------------------------------------------------------------- the More Events lines (MoreSyntax)
KINDS = {"email": 1, "popup": 2}
# Who: the person the event picks, by the game's ages (20 age units a year: the patches' kAgeTeen 280 = 14 years,
# kAgeAdult 380 = 19 years). (low years, high years) with None for no bound; "anyone" is every family member at home.
WHO = {
    "anyone": (None, None),
    "adult": ("adult", None),
    "teen": ("teen", "adult"),
    "child": (None, "teen"),
    "child 5+": (5, "teen"),
    "child 6+": (6, "teen"),
    "child 5 to 10": (5, 11),
    # The owner's age rule (the Virtual Villagers patcher's "actions follow the game's age rules": nobody does or
    # says what their age doesn't normally let them do). The game's own line under which a child is still a baby is
    # 5 years (Virtual Families 2's diaper events: age < 100 units; both games make a newborn at 2 years), so a line
    # where the person talks, walks off on their own or does something by themselves needs 5 or more.
    "anyone 5+": (5, None),
    "anyone 10+": (10, None),            # putting up a tent, doing the dishes
    "teen or adult": ("teen", None),     # cooking for the whole family
    "child 5+ or teen": (5, "adult"),    # school news, school games
    "child 6+ or teen": (6, "adult"),    # writing letters, a science project
    "teen 16+": (16, "adult"),           # a driving test
    "teen 17+": (17, "adult"),           # graduating
    "age 16": (16, 17),                  # turning sixteen
    # The owner's elder (2026-12-14): 45 or more, the age both games draw the old head from (Virtual Families 2's
    # 900 age units). The Virtual Villagers patcher's elder is 55, but few here live long past it.
    "elder": (45, None),
}
NEEDS = {
    "tv": 1,               # a TV in the house (TV Night's own requirement)
    "night": 2,            # the game's night (VF1: CNight's day test is false)
    "two people": 3,       # two or more family members at home
    "rain or storm": 4,    # Virtual Families 2's weather (Virtual Families 1 has none: the need is left out there)
    "snow": 5,             # Virtual Families 2's weather
    "normal or sunny": 6,  # Virtual Families 2's weather
    # What the event's words take for granted about its person (the person must have it; Every Random Event Can
    # Happen skips these, as it skips the ages):
    "their child 5+": 7,   # a child of the person's own (5 or more, under 19) at home: "a card your child made you"
    "a job": 8,            # the person has a career: "at work", "your manager"
    "a spouse at home": 9,  # the person and their spouse (any generation's couple) at home: "It's an anniversary!"
    # Who the event is about (Every Random Event Can Happen and Pick an Event's override never skip these: a couple's
    # or a single adult's event never happens to someone it is not true of):
    "single": 10,          # an adult (19+) with no current spouse: never someone who is married
    "a same-sex spouse at home": 11,  # married, the spouse at home, and both recorded sexes the same (not the look)
}
# The needs that may name the spouse: an event with (Spouse) needs one of them (and Every Random Event Can Happen
# then never skips it, so {spouse} always has someone to name).
SPOUSE_NEEDS = ("a spouse at home", "a same-sex spouse at home")
# An event whose choice or outcome takes money is offered only when the family can pay the dearest of them, as a
# trip is (money_needed; the native MeCostNow). Every Random Event Can Happen never skips the price.
WEATHER_NEEDS = {4, 5, 6}
CONDITIONS = {             # an outcome's If:, checked when the outcome is drawn (an outcome whose If: fails is left out)
    "at most 5 weeds": 1,
    "more than 5 weeds": 2,
    "no weeds and no trash": 3,
    "weeds or trash": 4,
    **ce.CONDITIONS,       # "presentation available" (5): vf1gender.dll is in the game (a player's file has it too)
    "hair available": 6,   # another hairstyle can be given to the person now (custom_events.inc CeHairReady)
}
GROUPS = {"tv": 1, "yard": 2}            # TV Night's group activity; The Rare Bird's run to the yard
WEATHERS = {"raining or foggy": 1}       # the Weather Machine e-mail's (Virtual Families 2)
TRAY_ITEMS = {"small package": 1}        # A Small Package's own list
TARGET_OTHERS = 2                        # everyone at home except the event's person
# The packs (THE PACKS, above): id -> (name, the setting row that turns the pack on). Every pack is behind the one
# row Family Event Packs (PACKS_SETTING), whose [Patches] value vf1fun.dll reads.
PACKS_SETTING = "FamilyEventPacks"
PACKS = {
    "families": ("Families of Every Kind", PACKS_SETTING),
    "names": ("Names, Coming Out and Presentation", PACKS_SETTING),
}

# The new name a name event shows, (Chosen) in the draft and {chosen} in the table (plan step 8; the owner's answer to
# Q2, 2026-12-14: "Show a name, like VV", the Virtual Villagers patcher's new-name role: its cie-v6-binary.md 28,
# story_graph.inc cg_new_name). Its "Chosen:" line says the sex of the list the name comes from: the person's, the
# other one, the spouse's (the spouse chooses it; the event needs the spouse at home) or either (a coworker or a
# teacher the game does not know). vf1fun.dll draws it once when the event starts (more_events.inc MeDrawChosen), a first name no
# family member has (ignoring case; any of the list when every one is taken), so every line of the event shows the
# same name. Nobody is renamed: the name is text only, never written to the save, the Names file or any other file.
CHOSEN = {"same sex": 1, "other sex": 2, "the spouse's sex": 3, "either sex": 4}
# The game's own first names, male then female: the two comma lists its new-person routine names from
# (SetRandomName 0x4896F0 reads the male list at 0x4D6FC8, the female at 0x4D73C8). vf1fun.dll reads them where
# the game keeps them (more_events.inc MeNamesList), and keeps this copy built in (native_table) for when it
# cannot; tests/test_more_events_chosen.py pins it to the stock executable.
FIRST_NAMES_VA = (0x4D6FC8, 0x4D73C8)
FIRST_NAMES = (
    (
        "Ajax", "Alex", "Amaretto", "Apollo", "Archie", "Arrow", "Astro", "Atom", "Beamer", "Bin", "Bistro",
        "Bit", "Bluff", "Boeing", "Bonzo", "Bono", "Bosh", "Bot", "Buck", "Bug", "Buzz", "Camino", "Chad",
        "Chip", "Click", "Cirrus", "Colonel", "Comet", "Cosmo", "Cooper", "Crimson", "Cursor", "Cyber", "Dante",
        "Doc", "Droopy", "Duke", "Dynamite", "Epsilon", "Excel", "Flicker", "Floppy", "Font", "Friday",
        "Fulcrum", "Garry", "Gemini", "Gigo", "Glitch", "Greco", "Habit", "Hacker", "Hal", "Harry", "Havoc",
        "Hippo", "Hiro", "Hobbit", "Hobo", "Homer", "Hoot", "Hopi", "Hub", "Hubby", "Humph", "Ice", "Idol",
        "Inch", "Ink", "Input", "Jerry", "Jester", "Jet", "Jumbo", "Junior", "Kel", "Kita", "Lagos", "Legend",
        "Leo", "Lex", "Limbo", "Link", "Logic", "Login", "Logo", "Load", "Loot", "Loyal", "Lucky", "Lux", "Kin",
        "Kudos", "Linux", "Maestro", "Metro", "Micro", "Macro", "Mago", "Malibu", "Master", "Max", "Merlino",
        "Moss", "Nap", "Nero", "Nobel", "Nomad", "Nugget", "Oslo", "Omicron", "Opus", "Orbit", "Otto", "Peanut",
        "Phantom", "Piccolo", "Ping", "Pismo", "Pod", "Ponto", "Pop", "Rialto", "Rio", "Rudi", "Sam", "Saffron",
        "Seven", "Snap", "Spider", "Spot", "Unix", "Tech", "Tiny", "Toby", "Token", "Tom", "Tonic", "Tux",
        "Typo", "Uolle", "Vector", "Vulcano", "Yodo", "Yogi", "Yuri", "Wired", "Zak", "Zest", "Ziggy", "Zip",
        "Zif", "Zulu"
    ),
    (
        "Ada", "Adware", "Ata", "Atlas", "Adope", "Alfa", "Alina", "Aspen", "Asta", "Atara", "Aurora", "Eudora",
        "Eva", "Babette", "Baci", "Basilia", "Becky", "Bib", "Bitmap", "Beta", "Betty", "Bijou", "Bliss",
        "Blondie", "Bonny", "Boots", "Bubbles", "Burca", "Callie", "Camden", "Candy", "Capadocia", "Carrera",
        "Chaka", "City", "Cocoa", "Cookie", "Corona", "Dakota", "Decibel", "Decimal", "Deb", "Diskette",
        "Dollar", "Dora", "Electra", "Elsa", "Emma", "Etna", "Evita", "Fabula", "Fate", "Flash", "Frau",
        "Freckles", "Gaga", "Galatia", "Gallia", "Gemma", "Geometry", "Giga", "Gipsi", "Global", "Happi",
        "Icona", "Inky", "Iota", "Java", "Jet", "Jpeg", "Jura", "Kaiser", "Kara", "Karma", "Laila", "Libra",
        "Logica", "Lola", "Luna", "Luce", "Lutetia", "Magica", "Mafalda", "Meteora", "Mime", "Montana", "Mysti",
        "Nappa", "Odessa", "Omega", "Opali", "Oriona", "Pacifica", "Pam", "Pan", "Papiri", "Paprika", "Pasha",
        "Peni", "Pepper", "Peta", "Pinki", "Pixel", "Pixie", "Portal", "Primary", "Prisma", "Proxy", "Puma",
        "Purple", "Ribbons", "Ro", "Roxy", "Rubella", "Rupee", "Rusty", "Samba", "Sampi", "Siberia", "Sigma",
        "Skye", "Smiley", "Sonoma", "Sprite", "Spell", "Stella", "Star", "Sumatra", "Sunny", "Taffy", "Tilde",
        "Tiny", "Twinkle", "Utopia", "Vanilla", "Vegas", "Verona", "Veronica", "Vesta", "Vista", "Viva",
        "Webby", "Wifi", "Wiki", "Wizzy", "Yotta", "Zappa", "Zebi", "Zebra", "Zest", "Zia", "Zodiac", "Zoe"
    ),
)


def chosen_room() -> int:
    """The longest name of the two lists: {chosen}'s worst case (VV's role_name_room)."""
    return max(len(n) for n in FIRST_NAMES[0] + FIRST_NAMES[1])

MORE_CODES = {"collectible": 15, "tray_item": 16, "remove_sock": 17, "group": 18, "weather": 19,
              # after Presentation's 20 (custom_events.inc CE_HAIR): a new hairstyle for the person, More Events only
              "hair": 21}
# Hair: random (A Bold New Hair Color; the owner: "hairstyles can change. same as vv"): the Virtual Villagers patcher's
# appearance effect with "head": "random" (that patcher's docs/event-collection/cie-v6-binary.md section 22):
# the person's head row becomes any row of the game's own sheet but the current one (0-49 for each sex, every row
# fitting every age), drawn with vf1fun.dll's own random numbers. Virtual Families has no separate hair color: the
# head row is the face and hairstyle, as Change Appearance writes it. If: hair available leaves the outcome out when
# no other row can be given. A hair outcome carries Content Filter F27 (vf1_custom_events.EFFECT_FILTERS "hair"), as
# VV tags anrel30's (the main PC, 2026-12-15): with F27 ticked its choice's other outcome comes.
HAIRS = {"random": 0}
EFFECT_CODES = {**ce.EFFECT_CODES, **MORE_CODES}


@dataclass
class More:
    id: str = ""
    games: tuple[str, ...] = ()
    kind: str = ""
    who: str = "anyone"
    needs: tuple[str, ...] = ()
    pack: str = ""
    chosen: str = ""         # CHOSEN: the sex of the list the new name comes from


class MoreSyntax:
    """The lines only the More Events list may use (vf1_custom_events.parse(..., more=MoreSyntax))."""

    EVENT_KEYS = ("id", "games", "kind", "who", "needs", "pack", "chosen")
    OUTCOME_KEYS = ("if", "collectible", "tray item", "remove sock", "group", "weather", "weeds", "happiness",
                    "energy", "hair")
    KEYWORDS = EVENT_KEYS + OUTCOME_KEYS

    @staticmethod
    def event_key(ev: ce.CustomEvent, key: str, value: str) -> str:
        more = ev.more if ev.more is not None else More()
        ev.more = more
        v = value.strip()
        low = v.lower()
        if key == "id":
            if not re.fullmatch(r"[EP]\d\d", v):
                return "Id: write E01..E99 or P01..P99"
            more.id = v
        elif key == "games":
            games = tuple(g.strip().upper() for g in v.split(",") if g.strip())
            if not games or any(g not in ("VF1", "VF2") for g in games):
                return "Games: write VF1, VF2 or both"
            more.games = games
        elif key == "kind":
            if low not in KINDS:
                return "Kind: write Email or Popup"
            more.kind = low
        elif key == "who":
            if low not in WHO:
                return "Who: write " + ", ".join(WHO)
            more.who = low
        elif key == "needs":
            if low not in NEEDS:
                return "Needs: write " + ", ".join(NEEDS)
            more.needs = more.needs + (low,)
        elif key == "pack":
            if low not in PACKS:
                return "Pack: write " + ", ".join(PACKS)
            more.pack = low
        elif key == "chosen":
            if low not in CHOSEN:
                return "Chosen: write " + ", ".join(list(CHOSEN)[:-1]) + " or " + list(CHOSEN)[-1]
            more.chosen = low
        return ""

    @staticmethod
    def effect(key: str, value: str) -> tuple[ce.Effect | None, str]:
        low = value.strip().lower()
        if key == "weeds":
            m = re.fullmatch(r"(\d+)(?:\s+to\s+(\d+))?", low)
            if not m:
                return None, "Weeds: needs a number from 1 to 15, or 3 to 6"
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            if not 1 <= a <= b <= ce.MAX_MESS:
                return None, "Weeds: the numbers must be from 1 to 15"
            return ce.Effect("weeds", a, b), ""
        if key in ("happiness", "energy"):
            m = re.fullmatch(r"([+-]?\d+)\s+others", low)
            if m:
                n = int(m.group(1))
                if not -100 <= n <= 100 or n == 0:
                    return None, f"{key.capitalize()}: the number must be from -100 to +100 (not 0)"
                return ce.Effect(key, n, 0, TARGET_OTHERS), ""
            return ce._effect(key, value)
        if key == "collectible":
            return (ce.Effect("collectible"), "") if low == "yes" else (None, "Collectible: write yes")
        if key == "tray item":
            if low not in TRAY_ITEMS:
                return None, "Tray item: write small package"
            return ce.Effect("tray_item", TRAY_ITEMS[low]), ""
        if key == "remove sock":
            n = ce._number(low)
            if n is None or not 1 <= n <= ce.MAX_MESS:
                return None, "Remove sock: needs a number from 1 to 15"
            return ce.Effect("remove_sock", n), ""
        if key == "group":
            if low not in GROUPS:
                return None, "Group: write tv or yard"
            return ce.Effect("group", GROUPS[low]), ""
        if key == "weather":
            if low not in WEATHERS:
                return None, "Weather: write raining or foggy"
            return ce.Effect("weather", WEATHERS[low]), ""
        if key == "hair":
            if low not in HAIRS:
                return None, "Hair: write random (the event's person)"
            return ce.Effect("hair", HAIRS[low]), ""
        return None, f"unknown effect {key}"

    @staticmethod
    def condition(value: str) -> tuple[str, str]:
        low = value.strip().lower()
        if low not in CONDITIONS:
            return "", "If: write " + ", ".join(CONDITIONS)
        return low, ""


# ---------------------------------------------------------------- the events (the approved draft, word for word)
# Every outcome that changes nothing shows "(no effect)" (the draft's building notes: the VV rule of 2026-11-23).
# An outcome among several shows the draft's own words for it (as its result), so the player can tell which came.
NO_EFFECT = "(no effect)"

EVENTS_TEXT = """
# ================================================================ EMAIL EVENTS (a letter in the inbox)
Event: The Garden Club Newsletter
Id: E01
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Garden Club Newsletter

    Dear (Family) family, this month's newsletter is mostly about tomatoes. Mrs. Pickering's tomatoes, to be exact,
    which she says are "the size of a toddler's head." We have asked her to stop saying that. Members who weed their
    yard this week get a free packet of seeds at the meeting.
Outcome: 1
If: at most 5 weeds
Money: +10
Outcome: 1
If: more than 5 weeds
Result: (no effect)

Event: Lost Cat Found
Id: E02
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Thank you!!!

    Dear (Family) family, our cat Biscuit was found sleeping in your flower box. She is home now and very proud of
    herself. Please accept a small thank-you. Biscuit says nothing, because she is a cat.
Money: 15 to 40

Event: The Wrong Pizza
Id: E03
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Delivery Mix-Up

    Dear customer, last night one of our drivers left a large pineapple-and-anchovy pizza at your door by mistake.
    We are very sorry. We will not ask what happened to it. A coupon is attached.
Food: +30

Event: Neighborhood Yard Sale
Id: E04
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Yard Sale Saturday!

    Neighbors! Bring your old things and your loose change. Last year somebody sold a lamp shaped like a duck for $40,
    and we are still talking about it.
Choice: Sell Some Old Things
Money: 10 to 60
Choice: Stay Home
Result: (no effect)

Event: The Book Club
Id: E05
Games: VF1, VF2
Kind: Email
Who: adult
Text: Subject: Book Club, This Thursday

    Hi (Name)! We are reading the one about the lighthouse keeper. Nobody has finished it. Come anyway, there will be
    cake, and we will mostly talk about the cake.
Happiness: +5 everyone

Event: Pen Pal
Id: E06
Games: VF1, VF2
Kind: Email
Who: child 6+ or teen
Text: Subject: Hello from far away!

    Dear (Name), my name is Ana and my class picked your town on the map. Do you have a dog? We have three goats.
    One of them eats socks. Please write back!
Happiness: +10 person
Remove sock: 1

Event: Library Late Fee Amnesty
Id: E07
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Good News from the Library

    This month only, we forgive every late fee! Bring back that book about birds. We know it was you. We are not angry.
Money: 5 to 25

Event: Coupon Mix-Up
Id: E08
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Oops! Our Mistake

    Dear shopper, our coupon printer printed "99% off" instead of "9% off." We have honored it for exactly one
    customer before anyone noticed. That customer was you.
Food: +50

Event: The Talent Show
Id: E09
Games: VF1, VF2
Kind: Email
Who: child 5+
Text: Subject: School Talent Show

    Dear (Family) family, (Name) has signed up for the talent show. (He/She) has not told us what the talent is. (He/She)
    only said "you'll see."
Choice: Go and Cheer
Outcome: 1
Result: A whistling act nobody expected.
Happiness: +20 person
Outcome: 1
Happiness: +10 everyone
Choice: Too Busy Tonight
Happiness: -10 person

Event: Recipe Swap
Id: E10
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Grandma Rosa's Soup

    Dear neighbor, here is the soup recipe you asked about. Do not skip the bay leaf. Grandma Rosa will know.
Food: +20

Event: Power Company Survey
Id: E11
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Tell Us How We're Doing

    Please rate our service from 1 to 10. Before you answer, please remember that we are the ones with the lights.
Choice: Give a Fair Answer
Money: +5
Choice: Ignore It
Result: (no effect)

Event: The Marathon
Id: E12
Games: VF1, VF2
Kind: Email
Who: adult
Text: Subject: Charity Fun Run

    (Name), the town fun run is this weekend. Every runner gets a T-shirt in a color we are calling "bold."
Choice: Run It
Energy: -20 person
Happiness: +15 person
Choice: Cheer From the Side
Result: (no effect)

Event: Old Photo Found
Id: E13
Games: VF1, VF2
Kind: Email
Who: adult
Content: F22
Text: Subject: Look What I Found!

    Hi (Name), I was cleaning the attic and found a photo of us at the lake, the summer you fell out of the canoe twice.
    I'm framing it. You're welcome.
Happiness: +5 everyone

Event: Utility Rebate
Id: E14
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Energy Saver Rebate

    Your household used less power this season. Thank you for turning off the lights. (We assume it was you and not a
    power cut.)
Money: 20 to 45

Event: The Hiccup Cure
Id: E15
Games: VF1, VF2
Kind: Email
Who: anyone 5+
Text: Subject: Did It Work?

    Dear (Name), did my hiccup cure work? Hold your breath, drink water upside down, and think about a giraffe. If it did
    not work, try a different giraffe.
Result: (no effect)

Event: Science Fair Volunteer
Id: E16
Games: VF1, VF2
Kind: Email
Who: adult
Text: Subject: Judges Needed

    We need one more judge for the school science fair. Last year's winner made a volcano. The year before, also a
    volcano. Please come and be amazed by a volcano.
Choice: Volunteer
Energy: -10 person
Happiness: +5 everyone
Choice: Decline Politely
Result: (no effect)

Event: Wrong Address Package
Id: E17
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: About the Box

    Hi, a box for you was left at our house. It was labeled "fragile" and also "this side up" on every side. We
    brought it over.
Tray item: small package

Event: Thank You From the Food Bank
Id: E18
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Holiday Food Drive

    The food bank is collecting for families this winter. Anything you can spare helps.
Choice: Give Some Food
Food: -40
Happiness: +10 everyone
Choice: Not This Time
Result: (no effect)

Event: A Letter From the Mayor
Id: E19
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Tidy Town Award

    The town thanks every household that kept its yard tidy this year. Yours was on the list. The list was short.
Outcome: 1
If: no weeds and no trash
Money: +50
Outcome: 1
If: weeds or trash
Result: (no effect)

Event: Lost Glove
Id: E20
Games: VF1, VF2
Kind: Email
Who: anyone
Text: Subject: Found: One Glove

    Someone left a single blue glove on our fence. If it's yours, it is waiting there, waving at everybody who walks by.
Result: (no effect)

# ================================================================ POPUP EVENTS (a window that opens right away)
Event: The Ice Cream Truck
Id: P01
Games: VF1, VF2
Kind: Popup
Who: child 5+
Text: The ice cream truck is playing its song at the end of the street. (Name) is already at the window with both hands
    pressed to the glass.
Choice: Buy Ice Cream for Everyone ($15)
Money: -15
Happiness: +10 everyone
Choice: Not Today
Happiness: -5 person

Event: Rainy Day Puddles
Id: P02
Games: VF1, VF2
Kind: Popup
Who: child 5+
Needs: rain or storm
Text: It rained all morning. (Name) has found the biggest puddle in the yard and is testing, very scientifically, how
    high a splash can go.
Happiness: +15 person

Event: The Squirrel Thief
Id: P03
Games: VF1, VF2
Kind: Popup
Who: anyone
Text: A squirrel has carried off a bread roll from the kitchen window. It is now sitting on the fence eating it, and
    looking at the family as if they owe it butter.
Food: -10
Happiness: +5 everyone

Event: The Broken Sprinkler
Id: P04
Games: VF1, VF2
Kind: Popup
Who: anyone
Text: The neighbors' sprinkler is stuck and is watering your whole yard, the path and the mail carrier.
Choice: Help Fix It
Money: +10
Choice: Enjoy the Free Watering
Weeds: 3 to 6

Event: Movie Night
Id: P05
Games: VF1, VF2
Kind: Popup
Who: anyone
Needs: tv
Text: Somebody found an old family movie in a box. Everyone gathers to watch, mostly to laugh at the haircuts.
Group: tv

Event: Surprise Bake Sale Leftovers
Id: P06
Games: VF1, VF2
Kind: Popup
Who: anyone
Text: A neighbor drops off a tray of leftover cookies from the school bake sale. "We made too many," she says, which
    nobody has ever said about cookies before.
Food: +25

Event: The Garage Band
Id: P07
Games: VF1, VF2
Kind: Popup
Who: teen
Text: (Name) and some friends want to practice their band in the garage. They know three songs. Two of them are the same
    song.
Choice: Let Them Play
Happiness: +20 person
Energy: -5 others
Choice: Ask Them to Practice Elsewhere
Happiness: -10 person

Event: Spring Cleaning
Id: P08
Games: VF1, VF2
Kind: Popup
Who: anyone
Text: The sun is out and the windows are open. It feels like the right day to clean the whole house.
Choice: Clean Everything
Energy: -15 everyone
Clean house: yes
Choice: Maybe Next Weekend
Result: (no effect)

Event: A Stray Puppy
Id: P09
Games: VF1, VF2
Kind: Popup
Who: anyone 5+
Text: A small puppy follows (Name) all the way home and sits on the doorstep, wagging. After a long, happy afternoon,
    the owner arrives, very relieved, and takes the puppy home.
Happiness: +10 everyone

Event: Power Nap
Id: P10
Games: VF1, VF2
Kind: Popup
Who: adult
Text: (Name) sits down "just for a minute" and wakes up an hour later with a cushion pattern on (his/her) face.
Energy: +30 person

Event: The Lemonade Stand
Id: P11
Games: VF1, VF2
Kind: Popup
Who: child 6+
Text: (Name) wants to set up a lemonade stand in front of the house. (He/She) has already made a sign. It says
    "LEMMONADE."
Choice: Help Set It Up
Food: -5
Money: 5 to 30
Happiness: +15 person
Choice: Maybe Another Day
Happiness: -5 person

Event: Fireflies
Id: P12
Games: VF1, VF2
Kind: Popup
Who: anyone
Needs: night
Content: F26
Text: The yard is full of fireflies tonight. Everyone goes outside to watch them blink on and off over the grass.
Group: yard
Happiness: +5 everyone

Event: The Dropped Groceries
Id: P13
Games: VF1, VF2
Kind: Popup
Who: adult
Text: On the way in, the bottom of the grocery bag gives out. Oranges roll down the whole street. A few neighbors help
    chase them. One orange is never seen again.
Food: -10

Event: The Mystery Smell
Id: P14
Games: VF1, VF2
Kind: Popup
Who: anyone
Text: There is a strange smell in the kitchen. Nobody knows what it is. Everyone has a theory. The dog, if there is one,
    has an alibi.
Choice: Search the Kitchen
Outcome: 1
Result: A forgotten sandwich behind the fridge.
Food: -5
Outcome: 1
Result: It was coming from outside.
Collectible: yes
Choice: Open a Window and Hope
Outcome: 1
Result: The smell goes away.

    (no effect)
Outcome: 1
Sick: upset stomach person

Event: Pollen Day
Id: P15
Games: VF1, VF2
Kind: Popup
Who: anyone
Text: The trees on the street are all blooming at once. Everything is covered in yellow dust, including the cat.
Sick: allergies person

Event: Snow Day
Id: P16
Games: VF2
Kind: Popup
Who: child 5+
Needs: snow
Text: School is closed because of the snow! (Name) is outside before breakfast, building something that is either a
    snowman or a very short dragon.
Happiness: +20 person

Event: Weather Gadget
Id: P17
Games: VF2
Kind: Popup
Who: anyone
Needs: normal or sunny
Text: A neighbor is testing a "weather balloon" he built from a kit. He says it will predict tomorrow. It looks like it
    might change today.
Choice: Watch the Launch
Weather: raining or foggy
Choice: Stay Inside
Result: (no effect)

Event: The Board Game Night
Id: P18
Games: VF1, VF2
Kind: Popup
Who: anyone
Needs: two people
Text: Someone dusts off an old board game. Nobody remembers the rules, so everyone makes up their own. Nobody wins. It is
    the best night in weeks.
Happiness: +10 everyone

Event: Lost Tooth
Id: P19
Games: VF1, VF2
Kind: Popup
Who: child 5 to 10
Text: (Name) has lost a tooth and is showing everybody the gap. By morning there is a coin under the pillow and a very
    small thank-you note.
Money: +1
Happiness: +15 person

Event: Fix-It Afternoon
Id: P20
Games: VF1, VF2
Kind: Popup
Who: adult
Text: (Name) has decided to fix the squeaky door by (himself/herself). (He/She) has watched one video about it and owns
    one screwdriver.
Choice: Let (Him/Her) Try
Outcome: 7
Result: The door stops squeaking.
Happiness: +10 person
Outcome: 3
Result: It squeaks louder.
Happiness: -5 person
Choice: Call Somebody ($20)
Money: -20

# ================================================================ MORE EVENTS 2: SWEET FAMILY MOMENTS

Event: Pancake Sunday
Id: P21
Games: VF1, VF2
Kind: Popup
Who: teen or adult
Needs: two people
Text: (Name) got up early and made pancakes for everyone. Some were round. Most were shaped like states nobody could
    name. The family voted the lumpiest one "the best pancake ever made," and (Name) has not stopped smiling.
Happiness: +10 everyone
Food: -10

Event: The Blanket Fort
Id: P22
Games: VF1, VF2
Kind: Popup
Who: child 5+
Text: (Name) built a blanket fort in the living room out of every pillow in the house. Admission is one hug. The
    line goes all the way to the kitchen.
Choice: Pay the Hug
Happiness: +15 person
Happiness: +5 everyone
Choice: Ask for a Tour Later
Happiness: -5 person

Event: Stargazing
Id: P23
Games: VF1, VF2
Kind: Popup
Who: anyone 5+
Needs: night
Text: The family lay out in the yard and looked at the stars. (Name) found the Big Dipper, then a "Medium Dipper,"
    then a constellation (he/she) named after the family dog the (Family)s don't have yet.
Happiness: +10 everyone
Energy: +5 everyone

Event: The Family Photo
Id: P24
Games: VF1, VF2
Kind: Popup
Who: anyone
Needs: two people
Text: Time for the yearly family photo. It took eleven tries. In one, everyone is blinking. In another, (Name) is
    sneezing. The one that goes on the fridge is the one where everybody is laughing.
Happiness: +10 everyone

Event: Grandma's Recipe Card
Id: P25
Games: VF1, VF2
Kind: Popup
Who: adult
Text: While cleaning a drawer, (Name) found Grandma's old recipe card for apple pie, in her curly handwriting, with
    a note in the corner: "more cinnamon than you think." (Name) baked it that night. It wasn't quite the same. It
    was close enough to make everyone quiet for a minute, and then ask for seconds.
Food: +20
Happiness: +5 everyone

Event: Dance Party in the Kitchen
Id: P26
Games: VF1, VF2
Kind: Popup
Who: anyone 10+
Needs: two people
Text: A good song came on the radio while (Name) was doing the dishes. The dishes did not get finished. Nobody minded.
Happiness: +10 everyone
Energy: -5 everyone

Event: The Handmade Card
Id: E21
Games: VF1, VF2
Kind: Email
Who: adult
Needs: their child 5+
Text: Subject: (scanned from the fridge)

    (Name), this is a card your child made you at school. The teacher asked us to send a copy "for safekeeping."
    It says: "YOU ARE THE BEST AT EVERYTHING EXCEPT SINGING." There is a drawing of you. You are taller than the house.
Happiness: +15 person

# ================================================================ MORE EVENTS 2: MILESTONES

Event: The Lost Tooth
Id: P27
Games: VF1, VF2
Kind: Popup
Who: child 5 to 10
Text: (Name) lost (his/her) first tooth! (He/She) has shown it to every member of the family, twice, and has asked
    what the going rate is these days.
Choice: Leave a Dollar Under the Pillow
Money: -1
Happiness: +15 person
Choice: Leave a Shiny Coin
Happiness: +10 person

Event: Learning to Ride a Bike
Id: P28
Games: VF1, VF2
Kind: Popup
Who: child 5+
Text: (Name) rode a bike all the way to the end of the street without anyone holding on. (He/She) didn't know nobody
    was holding on until (he/she) turned around. Then (he/she) fell over. Then (he/she) got right back on.
Happiness: +20 person
Energy: -10 person

Event: The First Day of School
Id: P29
Games: VF1, VF2
Kind: Popup
Who: child 5 to 10
Text: First day of school. (Name) marched in without looking back, which was wonderful, and also a little hard to
    watch. The family waved anyway. (Name) waved back from the window at the very last second.
Happiness: +10 person
Happiness: +5 everyone

Event: Sweet Sixteen
Id: P30
Games: VF1, VF2
Kind: Popup
Who: age 16
Text: (Name) turned sixteen this week. The cake had sixteen candles and one "for luck," and it took three breaths
    to blow them all out. (Name) says (he/she) feels "basically the same." (He/She) is standing a little taller.
Happiness: +20 person
Food: -15

Event: The Driving Test
Id: E22
Games: VF1, VF2
Kind: Email
Who: teen 16+
Text: Subject: Driving Test Results

    Dear (Name), thank you for taking your driving test today. The examiner has asked us to pass on that you
    signaled at every turn, and also at two places where there was no turn.
Outcome: 3
Result: Passed!
Happiness: +25 person
Outcome: 1
Result: Not this time, but the examiner said "very close."
Happiness: -5 person

Event: Graduation Day
Id: P31
Games: VF1, VF2
Kind: Popup
Who: teen 17+
Text: (Name) graduated! (His/Her) name was read out, a little wrong, and the family cheered anyway, loud enough that
    the people in front turned around. Afterward (Name) said (he/she) can't believe it's over. Neither can anyone else.
Happiness: +20 person
Happiness: +10 everyone

Event: The Moving-Out Talk
Id: P32
Games: VF1, VF2
Kind: Popup
Who: teen
Text: (Name) has started talking about "someday getting my own place." Someday is far away. Still, the family made
    (his/her) favorite dinner tonight, just because.
Food: -15
Happiness: +10 everyone

Event: Anniversary Dinner
Id: P33
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: two people
Needs: a spouse at home
Text: It's an anniversary! (Name) found the old photo album, and the family spent the evening laughing at the
    haircuts. Some of the haircuts were (Name)'s.
Choice: Go Out to Dinner
Money: -40
Happiness: +20 everyone
Choice: Cook Something Special at Home
Food: -25
Happiness: +15 everyone

Event: Growing Out of It
Id: P34
Games: VF1, VF2
Kind: Popup
Who: child 6+
Text: (Name) packed up (his/her) old stuffed animals for younger kids at the shelter. All except one, the one with
    one ear, who "just stays."
Happiness: +5 person
Happiness: +5 everyone

# ================================================================ MORE EVENTS 2: SCHOOL ACHIEVEMENTS

Event: Report Card Day
Id: E23
Games: VF1, VF2
Kind: Email
Who: child 5+ or teen
Text: Subject: Report Card

    Dear (Family) family, (Name)'s report card is attached. The teacher's note says: "a joy to have in class,
    asks excellent questions, sometimes several at once."
Outcome: 2
Result: Straight A's!
Happiness: +20 person
Outcome: 2
Result: Good grades, and a big jump in math.
Happiness: +10 person

Event: The Spelling Bee
Id: P35
Games: VF1, VF2
Kind: Popup
Who: child 6+
Text: (Name) made it to the final round of the school spelling bee. The last word was "rhythm."
Outcome: 1
Result: Spelled it right and won!
Happiness: +25 person
Happiness: +5 everyone
Outcome: 1
Result: Second place, and a very shiny ribbon.
Happiness: +10 person

Event: Science Fair Ribbon
Id: E24
Games: VF1, VF2
Kind: Email
Who: child 6+ or teen
Content: F26
Text: Subject: Science Fair Results

    Congratulations! (Name)'s project, "Which Snack Do Ants Like Best?", won a ribbon. The judges were impressed by
    the research. The ants were impressed by the snacks. It was, for once, not a volcano.
Happiness: +20 person

Event: The Big Game
Id: P36
Games: VF1, VF2
Kind: Popup
Who: child 5+ or teen
Text: (Name)'s team played in the big game today. The whole family came and brought a sign. The sign had a typo.
Outcome: 1
Result: They won!
Happiness: +20 person
Happiness: +10 everyone
Outcome: 1
Result: They lost by one point, and went out for ice cream anyway.
Happiness: +5 everyone
Money: -10

Event: The School Play
Id: P37
Games: VF1, VF2
Kind: Popup
Who: child 5+
Text: (Name) played "Tree Number Three" in the school play. (He/She) had no lines. (He/She) swayed with more feeling
    than any tree has ever swayed. The family gave a standing ovation, which was confusing, because it was during
    the first act.
Happiness: +15 person
Happiness: +5 everyone

Event: Honor Roll
Id: E25
Games: VF1, VF2
Kind: Email
Who: teen
Text: Subject: Honor Roll

    Dear (Family) family, we're proud to tell you that (Name) made the honor roll. (His/Her) favorite teacher, Mr.
    Alvarez, is retiring at the end of the year, and he asked us to say this was "the best way to send me off."
Happiness: +20 person

# ================================================================ MORE EVENTS 2: WORK ACHIEVEMENTS

Event: Employee of the Month
Id: E26
Games: VF1, VF2
Kind: Email
Who: adult
Needs: a job
Text: Subject: Employee of the Month!

    Congratulations, (Name)! You are this month's Employee of the Month. Your photo is now on the wall by the
    break room, next to the sign about cleaning the microwave.
Money: +50
Happiness: +15 person

Event: The Big Presentation
Id: P38
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: a job
Needs: their child 5+
Text: (Name) has a big presentation at work tomorrow and practiced it on the family at dinner. Twice. The kids can
    now give it too.
Choice: Cheer (Him/Her) On
Outcome: 2
Result: The presentation went great.
Happiness: +15 person
Money: +25
Outcome: 1
Result: The boss loved it so much there's talk of a promotion.
Promote: person
Happiness: +20 person
Choice: Let (Him/Her) Rest Instead
Energy: +15 person

Event: Retirement Party at Work
Id: E27
Games: VF1, VF2
Kind: Email
Who: adult
Needs: a job
Text: Subject: Farewell for Dot

    Hi (Name), Dot from accounting retires on Friday after thirty-one years. She trained half the office, including
    you. There will be cake, a card everyone signs, and probably some crying near the copier.
Choice: Go and Say Goodbye
Happiness: +10 person
Energy: -5 person
Choice: Sign the Card Only
Result: (no effect)

Event: First Paycheck
Id: P39
Games: VF1, VF2
Kind: Popup
Who: teen
Text: (Name) got (his/her) first paycheck from a summer job and spent part of it taking the whole family out for
    burgers. (He/She) insisted on paying. (He/She) also insisted everyone notice (he/she) was paying.
Food: +20
Happiness: +15 everyone

Event: A Thank-You From a Customer
Id: E28
Games: VF1, VF2
Kind: Email
Who: adult
Needs: a job
Text: Subject: You Made My Week

    Dear (Name), I just wanted to say thank you for your help last Tuesday. You were patient and kind, and you didn't
    laugh when I called the stapler "the clicker." I told your manager.
Happiness: +15 person

# ================================================================ THE PACKS (the owner's items #10 and #27)
# Family-friendly events from the Virtual Villagers patcher's anthology "Love by Choice, Coming Out, Names and
# Presentation" (its REL, CHILD and BLF events; Lorsieab2, expansion ChatGPT), adapted for Virtual Families. Each one
# carries its pack (PACKS). Nobody is ever renamed: a name event shows a new name drawn for it ((Chosen), CHOSEN),
# text only.

Event: Why Do People Fall in Love?
Id: P40
Games: VF1, VF2
Kind: Popup
Who: child 5 to 10
Needs: two people
Pack: families
Text: (Name) has been watching the grown-ups at home and asks a big question at dinner: "Why do people fall in
    love?"
Choice: Explain Affection and Choice
Outcome: 1
Result: (Name) hears that two people can care about each other so much that they choose to build a life together.

    (no effect)
Outcome: 1
Result: (Name) learns that a best friend and a sweetheart are not always the same thing.

    (no effect)
Choice: Talk About Different Families
Outcome: 1
Result: (Name) hears that a family can have a mom and a dad, two moms, two dads or just one parent, and that love
    is what makes it a family.

    (no effect)
Outcome: 1
Result: (Name) learns that some grown-ups are happiest on their own, and that's okay too.

    (no effect)
Choice: Tell a Gentle Family Story
Outcome: 1
Result: Someone at the table tells the story of meeting a very special person for the first time.

    (no effect)
Outcome: 1
Result: The story of a very awkward first meeting makes (Name) laugh until (he/she) gets the hiccups.
Happiness: +10 person
Choice: Let the Questions Wait
Outcome: 1
Result: (Name) decides that crushes sound like a lot of work and goes back to (his/her) dessert.

    (no effect)
Outcome: 1
Result: (Name) happily goes back to building a pillow fort.

    (no effect)

Event: You're Invited!
Id: E29
Games: VF1, VF2
Kind: Email
Who: adult
Pack: families
Text: Subject: You're Invited!

    Dear (Family) family, three couples on our street are getting married on the same Saturday, so we're throwing one
    big wedding party in the park for all of them: Rosa and Dan, Mike and Theo, and Grace and June. Everyone is
    welcome. Bring your dancing shoes!
Choice: Go and Dance
Outcome: 1
Result: The three couples cut one giant cake together, and the first dance turns into everybody's dance.
Happiness: +10 everyone
Outcome: 1
Result: A little rain moves the party under the picnic shelter. Nobody minds.
Happiness: +5 everyone
Choice: Bring a Dish
Result: (Name)'s potato salad is gone in ten minutes.
Food: -10
Happiness: +10 person
Choice: Help Decorate
Result: (Name) hangs paper lanterns in every tree in the park.
Energy: -10 person
Happiness: +10 person
Choice: Send a Card
Result: The couples write back with a thank-you note and a photo of all six of them.

    (no effect)

Event: The Name That Fits
Id: P41
Games: VF1, VF2
Kind: Popup
Who: teen or adult
Pack: names
Chosen: same sex
Text: (Name) has been thinking about a new name, (Chosen), one that feels more like (his/her) own, and asks the
    family to try it out.
Choice: Tell Friends the New Name
Outcome: 1
Result: Friends start using it right away, and it sounds just right.

    (no effect)
Outcome: 1
Result: A few friends need reminders, but everyone makes a sincere effort.

    (no effect)
Choice: Ask for a Small Celebration
Outcome: 1
Result: The family bakes a cake with (Chosen) written on top in icing.
Happiness: +10 everyone
Outcome: 1
Result: (Name) decides a quiet "congratulations" at dinner feels better.

    (no effect)
Choice: Try the Name at Home First
Outcome: 1
Result: (Name) smiles every time someone at home says (Chosen) out loud.
Happiness: +10 person
Outcome: 1
Result: (Name) tries out one more name before deciding.

    (no effect)
Choice: Skip the Explanation
Outcome: 1
Result: Nobody asks for a reason, and nobody needs one.

    (no effect)
Outcome: 1
Result: A few weeks later, (Name) shares what the name means, when ready.

    (no effect)

Event: The Private Truth
Id: P42
Games: VF1, VF2
Kind: Popup
Who: teen or adult
Needs: two people
Pack: names
Text: (Name) wants to tell the family something important about who (he/she) is, but isn't ready for everyone to
    know at once.
Choice: Tell One Trusted Person
Outcome: 1
Result: The one (Name) picks listens warmly and keeps it safe.

    (no effect)
Outcome: 1
Result: They aren't sure what to say, so they ask how they can help.

    (no effect)
Choice: Write It Down First
Outcome: 1
Result: Writing it in a notebook makes the words easier to find.

    (no effect)
Outcome: 1
Result: (Name) decides the notebook is just for (him/her).

    (no effect)
Choice: Wait Until Ready
Outcome: 1
Result: (Name) feels relieved to go at (his/her) own pace.
Happiness: +10 person
Outcome: 1
Result: A kind talk at breakfast helps (Name) decide to share it sooner.

    (no effect)
Choice: Share Only Part of It
Outcome: 1
Result: (Name) feels heard without telling everything.

    (no effect)
Outcome: 1
Result: The family respects (Name)'s privacy and doesn't ask for more.

    (no effect)

Event: The Friend Who Needed Time
Id: P43
Games: VF1, VF2
Kind: Popup
Who: teen or adult
Pack: names
Text: (Name)'s best friend shared some big personal news today about who they are. (Name) was surprised, and wants
    to answer kindly.
Choice: Say the Friendship Matters
Outcome: 1
Result: The friend says that's exactly what they needed to hear.

    (no effect)
Outcome: 1
Result: (Name) admits to feeling unsure, but stays just as close.

    (no effect)
Choice: Ask Respectful Questions
Outcome: 1
Result: The friend answers what they're comfortable sharing.

    (no effect)
Outcome: 1
Result: The friend asks for a little privacy, and (Name) respects it.

    (no effect)
Choice: Listen and Learn
Outcome: 1
Result: (Name) gets more comfortable with a few new words.

    (no effect)
Outcome: 1
Result: (Name) realizes a good friend doesn't need every detail to be there for someone.

    (no effect)
Choice: Hang Out Like Always
Outcome: 1
Result: They spend the afternoon playing video games, same as always.

    (no effect)
Outcome: 1
Result: They agree to talk about it again only if the friend wants to.

    (no effect)

Event: The Parent Who Wanted to Understand
Id: P44
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: their child 5+
Pack: names
Text: One of (Name)'s children asks to be called by a different name, and to dress a little differently. (Name)
    wants to understand.
Choice: Hug Your Child First
Outcome: 1
Result: The child feels safe and loved.

    (no effect)
Outcome: 1
Result: The child is glad, and then asks for a little quiet time.

    (no effect)
Choice: Ask What Would Help
Outcome: 1
Result: (Name) helps choose how to spell the new name, and a favorite shirt.

    (no effect)
Outcome: 1
Result: The child only asks (Name) to listen.

    (no effect)
Choice: Practice the New Name
Outcome: 1
Result: Little by little, the whole family gets used to it.

    (no effect)
Outcome: 1
Result: (Name) slips up now and then, and corrects it gently.

    (no effect)
Choice: Let the Child Decide Who to Tell
Outcome: 1
Result: The child chooses who to tell, and when.

    (no effect)
Outcome: 1
Result: The child wants to keep it in the family for now.

    (no effect)

Event: A Name From the Family Tree
Id: P45
Games: VF1, VF2
Kind: Popup
Who: teen or adult
Pack: names
Text: (Name) has been looking through old family photos and finds a great-grandparent's name that feels like a
    perfect fit. (Name) wonders about going by it.
Choice: Ask the Family About Them
Outcome: 1
Result: Everyone shares a story about the great-grandparent, and the name feels even more right.
Happiness: +10 person
Outcome: 1
Result: Nobody remembers much, but a faded letter in the album says the great-grandparent loved to dance.

    (no effect)
Choice: Try It at Home First
Result: The family practices the name at dinner. It takes a few tries, and then it sticks.
Happiness: +5 everyone
Choice: Keep It as a Middle Name
Result: (Name) decides to keep it close as a middle name for now.

    (no effect)

Event: A New Name at Last
Id: P46
Games: VF1, VF2
Kind: Popup
Who: elder
Pack: names
Chosen: same sex
Text: (Name) tells the family that (he/she) has never liked (his/her) first name, and that it's never too late to
    go by a new name: (Chosen).
Choice: Throw a Little Party
Result: The family makes a banner with (Chosen) on it, and (Name) laughs harder than anyone.
Happiness: +10 person
Choice: Ask Why Now
Result: (Name) says life is too short to answer to a name that never fit.

    (no effect)
Choice: Practice Together
Result: Everyone slips up once or twice, and (Name) gently corrects them each time.

    (no effect)

Event: A New Name at Work
Id: P47
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: a job
Pack: names
Chosen: either sex
Text: A coworker of (Name)'s has started going by a new name, (Chosen), and asked everyone at work to use it.
    (Name) wants to get it right.
Choice: Practice It Out Loud
Result: (Name) practices on the way in and gets it right on the first try.
Happiness: +5 person
Choice: Ask the Coworker
Result: The coworker is glad (Name) asked, and shows how to say it.

    (no effect)
Choice: Correct Others Kindly
Result: When someone slips up, (Name) quietly says (Chosen), and the coworker gives a grateful nod.
Happiness: +5 person

Event: Coming Out After All These Years
Id: P48
Games: VF1, VF2
Kind: Popup
Who: elder
Needs: two people
Pack: names
Text: (Name) gathers the family in the living room. After many years of keeping it private, (Name) wants everyone
    to know that (he/she) is gay.
Choice: Give a Big Hug
Result: The family hugs (Name) all at once.
Happiness: +10 person
Choice: Say Thank You for Telling Us
Result: (Name) says it feels like setting down a heavy bag after a long walk.
Happiness: +10 person
Choice: Ask Gentle Questions
Outcome: 1
Result: (Name) answers a few and saves the rest for another day.

    (no effect)
Outcome: 1
Result: (Name) tells the story of the first time (he/she) knew, and everyone listens.
Happiness: +5 everyone

Event: Why Does Someone Have a New Name?
Id: P49
Games: VF1, VF2
Kind: Popup
Who: child 5 to 10
Pack: names
Chosen: either sex
Text: (Name)'s teacher came back after the break with a new name, (Chosen), and (Name) has a lot of questions about
    it.
Choice: Explain Simply
Result: (Name) hears that sometimes people choose a name that fits them better, and that using it is a way to be
    kind.

    (no effect)
Choice: Practice the New Name
Result: (Name) practices saying (Chosen) until it's easy.
Happiness: +5 person
Choice: Draw a Welcome Back Card
Result: (Name) draws a card with (Chosen) in big, bright letters.
Happiness: +5 person

Event: The Couple and the New Name
Id: P50
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: a spouse at home
Pack: names
Chosen: the spouse's sex
Text: (Spouse) has been thinking about going by a new name, (Chosen), and asks what (Name) thinks.
Choice: Say It Sounds Right
Result: Hearing it from (Name) first makes (Chosen) feel real to (Spouse).
Happiness: +5 everyone
Choice: Help Choose the Spelling
Result: They spend the evening trying out spellings on sticky notes.

    (no effect)
Choice: Ask What Would Help
Result: (Spouse)'s only wish is for (Name) to use (Chosen) at home first.

    (no effect)

Event: Happy Without Romance
Id: P51
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: single
Pack: families
Text: A nosy relative calls to ask when (Name) will settle down. (Name) explains that (he/she) isn't looking for
    romance, and is perfectly happy with friends, family and a good book.
Choice: Stand Firm
Result: The relative says, "Fair enough," and asks about the garden instead.
Happiness: +5 person
Choice: Change the Subject
Result: (Name) talks about a new recipe, and the call ends with laughter.

    (no effect)
Choice: Invite Them Over
Result: The relative comes for dinner and never brings it up again.
Happiness: +5 everyone

Event: Every Color
Id: P52
Games: VF1, VF2
Kind: Popup
Who: anyone 5+
Pack: families
Text: The neighborhood is having a chalk day for "families of every kind," and (Name) wants to draw something on
    the sidewalk out front.
Choice: Draw the Whole Family
Result: (Name) draws everyone holding hands, in every color in the box.
Happiness: +10 person
Choice: Draw a Big Rainbow
Result: The rainbow stretches across three driveways, and the neighbors add their names under it.
Happiness: +5 everyone
Choice: Share the Chalk
Result: (Name) shares the chalk with the kids next door and makes two new friends.
Energy: -5 person
Happiness: +5 person

Event: The Party Without Labels
Id: P53
Games: VF1, VF2
Kind: Popup
Who: teen or adult
Pack: families
Text: (Name) is invited to a party where the only rule is "come as you are." Nobody asks anyone to explain
    themselves, just what music they like.
Choice: Dance All Night
Result: (Name) dances until (his/her) feet hurt and comes home grinning.
Energy: -10 person
Happiness: +10 person
Choice: Help Make the Snacks
Result: (Name) makes two new friends over a bowl of popcorn.
Happiness: +5 person
Choice: Stay Home This Time
Result: (Name) stays home, glad to know the door is open next time.

    (no effect)

Event: Families Day at the Library
Id: E30
Games: VF1, VF2
Kind: Email
Who: adult
Pack: families
Text: Subject: Families Day at the Library

    Dear (Family) family, this Saturday the library is celebrating families of every kind: big ones, small ones,
    one-parent families, two-mom and two-dad families, and grandparents raising grandkids. There will be story time,
    crafts and cookies. Please join us!
Choice: Bring Everyone
Result: The children's librarian reads a story so funny that everybody snorts.
Happiness: +5 everyone
Choice: Volunteer to Read
Result: (Name) reads a story aloud and gets a round of applause.
Energy: -10 person
Happiness: +10 person
Choice: Send a Thank-You Note
Result: The librarian pins it up on the board by the front desk.

    (no effect)
Event: Chosen Family
Id: P54
Games: VF1, VF2
Kind: Popup
Who: adult
Pack: families
Text: (Name)'s oldest friend has come to every birthday and every holiday for years. Tonight (Name) asks the friend
    to make it official: family by choice, not by blood.
Choice: Honor the Bond
Result: The friend says yes, and the whole family welcomes its newest member with a big group hug.
Happiness: +10 everyone
Choice: Ask What to Call Them
Result: They settle on "honorary family," and the friend says it sounds just right.
Happiness: +5 everyone
Choice: Keep It Simple
Result: The friend smiles and says no title is needed: they have been family all along.
Happiness: +5 person

Event: A Close Friend
Id: P55
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: single
Pack: families
Text: (Name) has realized that (he/she) has romantic feelings for a close friend of the same sex, someone from
    across town whom (he/she) has known for years.
Choice: Tell the Friend
Outcome: 1
Result: The friend feels the same way, and the two of them begin courting.

    (no effect)
Outcome: 1
Result: The friend doesn't share the feelings, but answers warmly, and the friendship stays as close as ever.

    (no effect)
Choice: Spend More Time Together
Outcome: 1
Result: Over long walks and late talks, their connection grows into romance.

    (no effect)
Outcome: 1
Result: They discover their bond feels more like family.
Happiness: +10 person
Choice: Speak with a Trusted Relative
Outcome: 1
Result: (Name) calls a trusted relative, who offers encouragement without making assumptions.

    (no effect)
Outcome: 1
Result: The relative listens thoughtfully and asks what support would help.

    (no effect)
Choice: Reflect Before Acting
Outcome: 1
Result: (Name) becomes more certain of (his/her) feelings.

    (no effect)
Outcome: 1
Result: (Name) decides no confession is needed to value the friendship.

    (no effect)

Event: Still Sweethearts
Id: P56
Games: VF1, VF2
Kind: Popup
Who: elder
Needs: a same-sex spouse at home
Pack: families
Text: (Name) and (Spouse) have been married for many years, and they still spend long afternoons together. Today
    (Name) wonders whether they are still sweethearts after all this time.
Choice: Speak Openly
Outcome: 1
Result: (Name) says so out loud, and (Spouse) says the same. They hold hands all the way home.
Happiness: +10 person
Happiness: +10 others
Outcome: 1
Result: (Spouse) laughs and says some things don't need saying, and (Name) is glad to agree.

    (no effect)
Choice: Share a Favorite Memory
Outcome: 1
Result: They grow closer through the stories of their lives together.
Happiness: +10 person
Happiness: +10 others
Outcome: 1
Result: They enjoy remembering the past, and nothing needs to change.

    (no effect)
Choice: Go to the Neighborhood Dance Together
Outcome: 1
Result: (Name) and (Spouse) dance every slow song and come home happy.
Happiness: +10 person
Happiness: +10 others
Outcome: 1
Result: They decide a quiet afternoon on the porch suits them better.

    (no effect)
Choice: Give It Time
Outcome: 1
Result: Their afternoons grow a little longer and a little sweeter.

    (no effect)
Outcome: 1
Result: They cherish each other's company without needing a label for it.

    (no effect)

Event: Renewing Their Vows
Id: P57
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: a same-sex spouse at home
Pack: families
Text: (Name) and (Spouse) have been together for a while, and they'd like to renew their vows in the backyard, led
    by a family friend. They're both a bit nervous asking. The friend listens to them, then smiles.
Choice: The Friend Says Yes at Once
Result: "Of course," says the friend. "I'd be honored." The ceremony is small and simple, in the backyard at sunset,
    with a few friends and a lot of flowers. The friend says the old words. (Name) and (Spouse) hold hands the whole
    time, trying not to cry and both failing. Afterward, everyone eats far too much cake. It's a very good evening.
Happiness: +15 everyone
Food: -10
Choice: The Friend Asks What They'd Like
Result: "What sort of ceremony would you like?" asks the friend. "Big? Small? Old words or new ones?" The two of them
    look at each other, relieved. "Small," says (Name). "Old words," says (Spouse). "With cake," they both add. The
    friend laughs. It's small, with old words and a great deal of cake, and exactly what they wanted.
Happiness: +15 everyone
Food: -10

Event: Family Day at School
Id: P58
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: their child 5+
Needs: a same-sex spouse at home
Pack: families
Text: It's Family Day at school, and the kids in class are each making a poster about their family. (Name),
    (Spouse) and their child spread out markers and glitter on the kitchen table.
Choice: Draw the Whole Family
Result: Their child draws (Name), (Spouse) and everyone else holding hands in front of the house. The teacher hangs
    it right by the classroom door.
Happiness: +10 everyone
Choice: Add Family Photos
Result: They glue in photos from birthdays and holidays, and their child proudly tells the class about each one.
Happiness: +10 everyone
Choice: Go to Family Day Together
Result: (Name) and (Spouse) both come to school for Family Day, and their child beams when the whole class says hello.
Happiness: +10 everyone

Event: The Clothes That Felt Right
Id: P59
Games: VF1, VF2
Kind: Popup
Who: teen or adult
Pack: names
Text: (Name) has found that clothes in the other style, the kind usually worn by the other sex, feel more
    comfortable. It doesn't change who (Name) is. It just feels right.
Choice: Try the New Look
Outcome: 1
If: presentation available
Result: (Name) smiles at the new look in the mirror.
Presentation: other
Happiness: +10 person
Outcome: 1
Result: (Name) experiments for a while, then happily goes back to familiar clothes.

    (no effect)
Choice: Change Only the Clothing Color
Outcome: 1
Result: (Name) finds a favorite shade.

    (no effect)
Outcome: 1
Result: (Name) decides a bigger change can wait for another day.

    (no effect)
Choice: Talk to a Trusted Friend
Outcome: 1
Result: The friend offers warm support.

    (no effect)
Outcome: 1
Result: The friend listens without needing a label for any of it.

    (no effect)
Choice: Make No Change Yet
Outcome: 1
Result: (Name) feels comfortable waiting.

    (no effect)
Outcome: 1
Result: Later, (Name) tries a few outfits in private.

    (no effect)

Event: A New Beginning at Seventeen
Id: P60
Games: VF1, VF2
Kind: Popup
Who: teen 17+
Pack: names
Chosen: other sex
Text: (Name) is almost grown up and wants a new beginning: to be known by a new name, (Chosen), and to try a look in
    the other style, the kind usually worn by the other sex.
Choice: Listen and Use the New Name
Outcome: 1
Result: (Name) feels relieved and more at ease with friends.
Happiness: +10 person
Outcome: 1
Result: A relative needs practice saying (Chosen), but makes a sincere effort.

    (no effect)
Choice: Try a Look That Can Be Changed Back
Outcome: 1
If: presentation available
Result: (Name) enjoys trying the new look, knowing it can be changed back at any time.
Presentation: other
Outcome: 1
Result: (Name) experiments, then decides to wait before changing looks.

    (no effect)
Choice: Talk with a Trusted Adult
Outcome: 1
Result: The trusted adult listens without asking for an explanation.

    (no effect)
Outcome: 1
Result: The trusted adult asks what support (Name) would like at home.

    (no effect)
Choice: Keep the Conversation Private
Outcome: 1
Result: (Name) feels safe choosing when to tell others.

    (no effect)
Outcome: 1
Result: Later, (Name) decides to share the news with a close friend.

    (no effect)

Event: A Different Look After All These Years
Id: P61
Games: VF1, VF2
Kind: Popup
Who: elder
Pack: names
Text: After many years, (Name) tells the family that it's time for a different look: clothes in the other style,
    the kind usually worn by the other sex. It's never too late to feel at home in what you wear.
Choice: Help Choose a New Look
Outcome: 1
If: presentation available
Result: (Name) loves seeing the new look in the mirror at last.
Presentation: other
Happiness: +10 person
Outcome: 1
If: presentation available
Result: (Name) tries a few outfits and settles on a quieter version of the new look.
Presentation: other
Happiness: +10 person
Outcome: 1
Result: (Name) spends the afternoon trying on outfits and decides to think it over a little longer.

    (no effect)
Choice: Listen to the Story Behind It
Outcome: 1
Result: (Name) shares old memories and feels understood.

    (no effect)
Outcome: 1
Result: (Name) keeps the past private and feels respected.

    (no effect)
Choice: Invite a Trusted Friend Over
Outcome: 1
Result: The friend responds with love and curiosity.

    (no effect)
Outcome: 1
Result: The friend takes time to understand, and stays just as fond of (Name).

    (no effect)
Choice: Make No Assumptions
Result: (Name) explains that clothes alone don't define anyone, and the family agrees.

    (no effect)

Event: The Person They Have Always Been
Id: P62
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: two people
Pack: names
Chosen: other sex
Text: (Name) gathers the family to share something important: (Name)'s gender is not the one everyone assumed.
Choice: Ask What Name and Words to Use
Outcome: 1
Result: The family starts using the new name, (Chosen), and words, with affection.

    (no effect)
Outcome: 1
Result: The family asks a few respectful questions and practices.

    (no effect)
Choice: Offer to Help with a New Look
Outcome: 1
If: presentation available
Result: (Name) feels more comfortable with the new look.
Presentation: other
Happiness: +10 person
Outcome: 1
Result: (Name) would rather wait before changing looks.

    (no effect)
Choice: Celebrate Privately
Outcome: 1
Result: The family shares a quiet, happy moment with (Name).
Happiness: +10 person
Happiness: +10 others
Outcome: 1
Result: (Name) would rather skip the fuss, and feels supported anyway.

    (no effect)
Choice: Let Them Set the Pace
Outcome: 1
Result: (Name) makes changes gradually and confidently.

    (no effect)
Outcome: 1
Result: (Name) decides that some things about the way (Name) dresses don't need to change.

    (no effect)

Event: Changing Together
Id: P63
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: a spouse at home
Pack: names
Text: Over the years, (Name) and (Spouse) have both noticed that their taste in clothes has changed. Maybe it's
    time to try something new.
Choice: Try New Looks Together
Outcome: 1
If: presentation available
Result: (Name) and (Spouse) enjoy a playful afternoon of experimenting, and (Name) decides to keep one of the new
    looks for now.
Presentation: other
Outcome: 1
Result: One of them prefers familiar clothes, and the other feels supported.

    (no effect)
Choice: Ask What Each Person Wants
Outcome: 1
Result: They learn not to make assumptions about each other.

    (no effect)
Outcome: 1
Result: They discover they want different amounts of attention when they go out.

    (no effect)
Choice: Choose a Quiet Change
Outcome: 1
Result: They enjoy a comfortable new routine.
Happiness: +10 person
Happiness: +10 others
Outcome: 1
Result: They decide not to change anything yet.

    (no effect)
Choice: Invite Friends to Celebrate
Outcome: 1
Result: Their friends respond with affection and curiosity.

    (no effect)
Outcome: 1
Result: The couple would rather keep it private, and skips the get-together.

    (no effect)

Event: New to the Family, New Name
Id: P64
Games: VF1, VF2
Kind: Popup
Who: adult
Needs: a spouse at home
Pack: names
Chosen: same sex
Text: Since marrying (Spouse), (Name) has felt more at home in the (Family) family every day. Now (Name) asks
    everyone to use a name different from the one (he/she) arrived with: (Chosen).
Choice: Use the New Name
Outcome: 1
Result: (Name) feels welcomed without needing to explain.
Happiness: +10 person
Outcome: 1
Result: A few relatives ask how to say (Chosen), and practice.

    (no effect)
Choice: Offer a Quiet Introduction
Outcome: 1
Result: (Name) meets the neighbors at a comfortable pace.

    (no effect)
Outcome: 1
Result: (Name) would rather not be introduced to everyone just yet.

    (no effect)
Choice: Ask If the Old Name Should Stay Private
Outcome: 1
Result: (Name) appreciates the discretion.
Happiness: +10 person
Outcome: 1
Result: (Name) says either name is fine in some places.

    (no effect)
Choice: Let Them Decide When to Share
Outcome: 1
Result: (Name) feels in control of (his/her) own story.
Happiness: +10 person
Outcome: 1
Result: Later, (Name) chooses to explain what (Chosen) means.

    (no effect)

Event: A Bold New Hair Color
Id: P65
Games: VF1, VF2
Kind: Popup
Who: teen or adult
Pack: names
Text: (Name) wants a dramatic new hair color, a bold way to show a little more of who (Name) is.
Choice: Try a Vivid Dye
Outcome: 1
If: hair available
Result: (Name) loves the bright result.
Hair: random
Happiness: +10 person
Outcome: 1
Result: The shade comes out differently than expected, and (Name) plans to try again later.

    (no effect)
Choice: Ask a Friend to Help
Outcome: 1
If: hair available
Result: The dye goes on evenly and looks great.
Hair: random
Outcome: 1
Result: The friend suggests testing a small amount first.

    (no effect)
Choice: Choose a Subtle Change
Outcome: 1
If: hair available
Result: (Name) feels refreshed without drawing much attention.
Hair: random
Outcome: 1
Result: (Name) decides the subtle color isn't enough and plans another try.

    (no effect)
Choice: Keep the Natural Color
Outcome: 1
Result: (Name) realizes the familiar look still feels right.

    (no effect)
Outcome: 1
Result: (Name) saves the dye for a future celebration.

    (no effect)
"""

# Who: "child or teen" (E06, "a child or teen") is every family member younger than an adult.
WHO["child or teen"] = (None, "adult")


# ---------------------------------------------------------------- More Events 2, Part B: the mixers
# The owner's answers of 2026-12-03 ("VF More Events 2 - Family Moments, Milestones and Vacations"): build the mixer in
# both games. A mixer is an event whose text is put together each time from pools of lines, at random by vf1fun.dll's
# own random numbers (CeRandom), only as the draft groups them: a trip's activities, funny line and souvenir are its
# own place's; a Milestone or Good News line is one whose Who fits the event's person. Every line is the draft's own
# words (a pool line is translated as one line, so every one is in the patch-strings list). They join the same
# replacement roll as the events above, as more events of their kind (Family Trip and Milestone are Popup Events, Good
# News an Email Event), and Pick an Event lists them after the events above.
@dataclass(frozen=True)
class Line:
    text: str
    who: str = "anyone"
    content: tuple[str, ...] = ()   # the Content Filters this line touches: it is left out when one is ticked
    flag: int = 0                   # MX_FLAG_*
    # The combos make sense (the owner, 2026-12-11: "just make the combos make sense"): MX_TAGS. On a trip's place, a
    # milestone or a piece of news, what it IS; on a title, opening, reaction, closing or signature, what it NEEDS:
    # such a line is drawn only with a place, milestone or piece of news that has every one of its tags (suits).
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Place:
    name: str
    cost: int
    activities: tuple[Line, ...]
    funny: Line                     # its Who: the person the trip picks (the line names them)
    souvenir: str                   # without its "a" / "the": the closing's own "the {SOUVENIR}" takes its place
    content: tuple[str, ...] = ()   # the place's own Content Filters: it is never offered when one is ticked
    tags: tuple[str, ...] = ()      # what the place is (MX_TAGS): the trip's other lines must suit it


@dataclass(frozen=True)
class Mixer:
    id: str
    title: str
    kind: str
    games: tuple[str, ...] = ("VF1", "VF2")


MX_FLAG_NAME = 1    # a Milestone opening the person's name follows ("Big news in the (Family) house: (Name) ...")
MX_FLAG_WORK = 2    # a Good News line about work (the work effects); only for someone with a job (MxFits)
MX_FLAG_RAISE = 4   # "got a raise": the small chance of a promotion

# What a place, a milestone or a piece of news is, and so what the lines drawn with it may take for granted (Line.tags,
# Place.tags). Each is one bit of the native tables' tags (MxSuits: a line's bits must all be the place's, the
# milestone's or the news' own). mixer_sense_check.py checks every combination the picks can make.
MX_TAGS = {
    # The Family Trip: its place
    "overnight": "the family stayed away at least one night (a long weekend, suitcases, the last night, postcards)",
    "stay": "a place to stay at, so someone can wish they could stay forever",
    "at": "its name reads after \"a long weekend at\"",
    "trip to": "its name reads after \"the family's trip to\" (not a trip itself: a cruise, a road trip...)",
    "sandy": "sand or dirt can come home in everyone's shoes",
    "by car": "the family drove there and back",
    "shelf": "its souvenir sits on a shelf",
    "plain souvenir": "its souvenir reads as a sentence's subject (no \", which ...\" in it)",
    # Milestone: the milestone
    "show how": "something the person can show others how to do",
    "learned": "something the person once could not do at all",
    "growing up": "a child's or a teen's step of growing up",
    # Good News From School / Work: the news
    "office news": "work news the whole office would share (a raise is the manager's to tell)",
}

MIXERS = (
    Mixer("M01", "The Family Trip", "popup"),
    Mixer("M02", "Milestone", "popup"),
    Mixer("M03", "Good News From School / Work", "email"),
)

# The effects (the draft's Part B, and the owner's TRIP COST of 2026-12-03). A trip's price is the place's own
# dollars, paid as every other More Events amount is (Money: -15 for The Ice Cream Truck): exactly, not scaled by
# the Prices slider (which scales the store's and the Upgrades menu's prices, never an event's own amount).
TRIP_HAPPINESS = 20          # everyone
TRIP_ENERGY = -10            # everyone (tired from the trip)
MILESTONE_PERSON = 15        # the person's happiness
MILESTONE_EVERYONE = 5       # everyone's happiness (the person's too)
SCHOOL_HAPPINESS = 15        # the person
WORK_HAPPINESS = 10          # the person
WORK_MONEY = (25, 75)        # dollars, drawn each time
PROMOTE_ONE_IN = 5           # "got a raise": 1 in 5 also promotes the person (only someone with a career)
BITTERSWEET_ONE_IN = 4       # a closing is BITTERSWEET 1 time in 4, NICE the other 3

# The trip's offer (the draft: the popup offers the trip, "Go on the Trip ($X)" / "Maybe Next Year"). The offer's
# one sentence is the only line the draft did not write (it names the place before the family goes).
TRIP_OFFER = "The family is thinking about a getaway: %ls."
TRIP_GO = "Go on the Trip ($%d)"
TRIP_NOT_NOW = "Maybe Next Year"
NEWS_EMAIL = "Subject: %ls\n\n{name} %ls.\n\n%ls"   # the Good News e-mail: its subject, the news, its signature

TRIP_TITLES = ("The Family Trip", Line("Back From Vacation", tags=("overnight",)),
               Line("Postcards From the (Family)s", tags=("overnight",)), "Home Again")
# A line that names the person (Line(..., "anyone 5+")) needs someone its Who: fits: the trip's person is picked so.
# The last opening is new (2026-12-11): it fits every place, so a cruise, a road trip, a camping trip or a castle tour
# (whose names read after neither "at" nor "trip to") always has one.
TRIP_OPENINGS = (
    Line("The (Family)s just got back from a long weekend at {DESTINATION}.", tags=("overnight", "at")),
    Line("The suitcases are finally unpacked after the family's trip to {DESTINATION}.",
         tags=("overnight", "trip to")),
    Line("(Name) is still telling everyone about the family's trip to {DESTINATION}.", "anyone 5+", tags=("trip to",)),
    Line("Somebody brought half of {DESTINATION} home in their shoes, which is how you know it was a good trip.",
         tags=("sandy",)),
    "The (Family)s are home from {DESTINATION}, and everyone has a story to tell.",
)


def _place(name: str, cost: int, activities: tuple, funny: str | Line, souvenir: str, content=(), tags=()) -> Place:
    acts = tuple(a if isinstance(a, Line) else Line(a) for a in activities)
    return Place(name, cost, acts, funny if isinstance(funny, Line) else Line(funny), souvenir, tuple(content),
                 tuple(tags))


# The places' own tags (MX_TAGS), by what their lines say: a water park, an amusement park, the zoo and the aquarium
# are day outings; the island and the cruise are reached by plane or ship; the banana's and the captain's souvenirs
# carry a ", which ..." / ", who ..." of their own.
_DAY = ("at", "trip to", "by car")
_AWAY = ("overnight", "stay", "at", "trip to", "by car")


# The draft's 16 places, in its order, each with the owner's TRIP COST. A souvenir is written without the draft's
# leading "a" / "the", which the closing's own "the {SOUVENIR}" replaces. A place by the sea, a lake or a pool
# carries the deep-water filter (F22) itself, as does every other line with swimming in it; each funny line that has
# the person do or say something has the ages it needs (the owner's age rule).
TRIP_PLACES = (
    _place("a tropical island", 500, (
        "They snorkeled over a reef full of fish the color of crayons.",
        "They swung in hammocks until nobody remembered what day it was.",
        "They took a little boat out and saw dolphins jumping right beside it.",
        "They learned to crack a coconut, eventually."),
        Line("(Name) tried to bring a coconut home in a carry-on bag. Airport security had questions.", "anyone 5+"),
        "seashell that still smells like the sea", content=("F22",),
        tags=("overnight", "stay", "at", "trip to", "sandy", "shelf", "plain souvenir")),
    _place("a water park", 150, (
        "They went down the tallest slide three times, and screamed every time.",
        "They floated around the lazy river until their fingers wrinkled.",
        "They got splashed by the giant tipping bucket on purpose."),
        Line("(Name) lost a flip-flop in the wave pool. The wave pool kept it.", "anyone 5+"),
        "photo of everyone mid-scream on the big slide", content=("F22",),
        tags=_DAY + ("shelf", "plain souvenir")),
    _place("a mountain ski resort", 400, (
        "They skied down the bunny hill, then the next hill, then the bunny hill again.",
        "They had a snowball fight that ended in a truce and hot chocolate.",
        "They rode the chair lift and watched the whole valley go white."),
        Line("(Name) spent the first hour sitting down in the snow more than skiing. By the last day, (he/she) was the "
             "one teaching.", "anyone 5+"),
        "little wooden skier for the windowsill", tags=_AWAY + ("plain souvenir",)),
    _place("the beach", 150, (
        "They built a sandcastle with a moat, a drawbridge and a seagull guard.",
        "They chased the waves and let the waves chase them back.",
        "They found a crab that was clearly the boss of the whole beach."),
        "A seagull stole (Name)'s sandwich and did not say sorry.",
        "jar of sand with one very small shell in it", content=("F22",),
        tags=_AWAY + ("sandy", "shelf", "plain souvenir")),
    _place("an amusement park", 200, (
        "They rode the roller coaster with their arms up the whole way.",
        "They won a giant stuffed banana at the ring toss.",
        "They watched the fireworks from the top of the Ferris wheel."),
        Line("(Name) went on the spinning teacups four times and walked in a curve for the rest of the afternoon.",
             "anyone 5+"),
        "giant stuffed banana, which now has its own chair", tags=_DAY),
    _place("the zoo", 100, (
        "They watched the penguins waddle in a very serious line.",
        "They fed a giraffe, who had a very long, very purple tongue.",
        "They saw the lion yawn, which was the most exciting thing all day."),
        "A goat at the petting zoo ate the corner of the map. They found the exit anyway.",
        "plush penguin named \"Sir Waddles\"", tags=_DAY + ("shelf", "plain souvenir")),
    _place("a lake cabin", 200, (
        Line("They went fishing and caught one fish, which they named and let go.", content=("F25",)),
        "They paddled a canoe in a circle for a while before they worked out the steering.",
        "They roasted marshmallows until the stars came out."),
        Line("(Name) swears (he/she) saw a moose. Nobody else did. The moose has been getting bigger in every "
             "retelling.", "anyone 5+"),
        "smooth flat stone for skipping \"next time\"", content=("F22",),
        tags=_AWAY + ("shelf", "plain souvenir")),
    _place("the big city", 300, (
        "They saw a show with real singing and real dancing.",
        "They rode to the top of a tall building and looked down at the tiny cars.",
        "They ate at a tiny restaurant with a very big menu."),
        Line("(Name) waved at a statue for a full minute before realizing it was a statue.", "anyone 5+"),
        "snow globe of a city where it never snows",
        tags=("overnight", "stay", "trip to", "by car", "shelf", "plain souvenir")),
    _place("a national park", 150, (
        "They hiked to a waterfall and felt the spray.",
        "They saw a herd of deer at sunrise.",
        "They camped in a tent and listened to the rain on the roof."),
        Line("(Name) put the tent up backwards. It still worked.", "anyone 10+"),
        "patch for (Name)'s backpack", tags=_AWAY + ("sandy", "plain souvenir")),
    _place("Grandma and Grandpa's farm", 100, (
        "They collected eggs from the hens and only dropped one.",
        "They rode in the back of the hay wagon.",
        "They picked strawberries and ate about as many as they picked."),
        Line("The rooster woke everyone at five every morning. (Name) has opinions about the rooster.", "anyone 5+"),
        "jar of Grandma's strawberry jam", tags=_AWAY + ("sandy", "shelf", "plain souvenir")),
    _place("a camping trip", 100, (
        "They pitched a tent by a creek and listened to it all night.",
        "They told stories around the campfire until the fire was just glowing.",
        "They made s'mores, and some of the marshmallows survived."),
        Line("(Name) heard \"a bear\" outside the tent. It was a raccoon. It was a very confident raccoon.",
             "anyone 5+"),
        "pine cone that now lives on the kitchen table",
        tags=("overnight", "stay", "by car", "plain souvenir")),
    _place("the aquarium", 100, (
        Line("They walked through a glass tunnel with sharks swimming overhead.", content=("F22",)),
        "They touched a starfish in the touch pool, very gently.",
        "They watched the jellyfish glow in the dark room for a long, quiet time."),
        "An octopus stared at (Name) for five whole minutes. (Name) blinked first.",
        "little plush octopus", tags=_DAY + ("shelf", "plain souvenir")),
    _place("a road trip", 200, (
        "They sang every song on the radio, including the ads.",
        "They stopped at the world's second-largest ball of yarn.",
        "They ate at a diner with pie the size of a hubcap."),
        Line("(Name) asked \"are we there yet?\" forty-one times. Someone counted.", "anyone 5+"),
        "fridge magnet from every town they drove through", tags=("overnight", "by car")),
    _place("a castle tour", 350, (
        "They climbed a spiral staircase all the way to the top of a tower.",
        "They walked along the old stone walls and looked out over the hills.",
        "They watched knights in armor put on a show."),
        Line("(Name) tried on a knight's helmet and could not see where (he/she) was going for a while.",
             "anyone 5+"),
        "tiny wooden shield with the family's initial on it",
        tags=("overnight", "by car", "shelf", "plain souvenir")),
    _place("a cruise", 500, (
        "They watched the sun set over the ocean from the top deck.",
        "They swam in a pool in the middle of the sea.",
        "They ate at a buffet so long you could not see the end of it."),
        Line("(Name) got lost on the ship twice. It is a very big ship.", "anyone 5+"),
        "photo with the captain, who was very patient", content=("F22",),
        tags=("overnight", "stay")),
    _place("the desert canyon", 250, (
        "They hiked along a red rock trail and saw a lizard doing push-ups.",
        "They watched the sunset turn the whole canyon orange.",
        "They saw more stars than they knew existed."),
        Line("(Name) shouted into the canyon. The canyon shouted back. (Name) shouted back at the canyon for a while.",
             "anyone 5+"),
        "little bottle of colored sand", tags=_AWAY + ("sandy", "shelf", "plain souvenir")),
)
TRIP_ACTIVITIES_PICKED = 2

TRIP_CLOSINGS_NICE = (
    "Everyone agrees it was the best trip ever, at least until the next one.",
    Line("The photos are on the fridge, and the {SOUVENIR} is on the shelf.", tags=("shelf",)),
    "Now the family is planning where to go next year.",
)
# A bittersweet closing that suits nothing of the trip's is never drawn: a NICE one comes instead (MxClosing).
TRIP_CLOSINGS_BITTERSWEET = (
    Line("On the last night, (Name) said (he/she) wished they could stay forever. The {SOUVENIR} will have to do.",
         "anyone 5+", tags=("stay", "plain souvenir")),
    "It went by too fast, the way the best trips do.",
    Line("(Name) fell asleep in the car on the way home, smiling. Ordinary life was waiting, and that's all right too.",
         tags=("by car",)),
)

# MIXER 2: "MILESTONE". Template: {OPENING} {MILESTONE} {REACTION} {CLOSING}.
# An adult's milestone has no bittersweet closing that suits it (nothing they "couldn't do at all", no "growing up"):
# theirs is always a NICE one.
MILESTONE_LINES = (
    Line("tied (his/her) shoes all by (himself/herself)", "child 5 to 10", tags=("show how", "learned", "growing up")),
    Line("read a whole chapter book out loud", "child 5 to 10", tags=("show how", "learned", "growing up")),
    Line("learned to swim without the floaties", "child 5+", content=("F22",),
         tags=("show how", "learned", "growing up")),
    Line("wrote (his/her) first poem (it rhymes \"cat\" with \"cat\")", "child 6+", tags=("learned", "growing up")),
    Line("got (his/her) first job interview", "teen", tags=("growing up",)),
    Line("cooked the whole family dinner, start to finish", "teen", tags=("show how", "learned", "growing up")),
    Line("finished a marathon", "adult"),
    Line("finally finished the puzzle that has been on the table since spring", "adult"),
)
MILESTONE_OPENINGS = (
    Line("Big news in the (Family) house:", flag=MX_FLAG_NAME),
    Line("Today, (Name)"),
    Line("Everyone stop what you're doing:", flag=MX_FLAG_NAME),
)
MILESTONE_REACTIONS = (
    "The family cheered loud enough to scare the neighbor's cat.",
    "There was a small parade down the hallway.",
    Line("(Name) has been asked to show everyone how (he/she) did it, three times.", tags=("show how",)),
)
MILESTONE_CLOSINGS_NICE = ("It went on the calendar in red.", "Tonight's dessert is in (Name)'s honor.")
MILESTONE_CLOSINGS_BITTERSWEET = (Line("It feels like yesterday (he/she) couldn't do it at all.", tags=("learned",)),
                                  Line("Everybody is growing up a little too fast around here.",
                                       tags=("growing up",)))

# MIXER 3: "GOOD NEWS FROM SCHOOL / WORK" (an Email Event).
NEWS_SUBJECTS = ("Good News!", "Congratulations", "We Wanted You to Know")
NEWS_LINES = (
    Line("got a gold star for kindness", "child 5+"),          # school age (The First Day of School: 5); not a teen's
    Line("won the class art contest", "child 5+ or teen"),
    Line("read the most books in the class this month", "child 5+ or teen"),
    Line("helped a new student find (his/her) way around all week", "child 5+ or teen"),
    Line("was chosen to read the morning announcements", "child 5+ or teen"),
    Line("finished a big project early", "adult", flag=MX_FLAG_WORK, tags=("office news",)),
    Line("trained the new hire, who says (Name) is \"the best\"", "adult", flag=MX_FLAG_WORK, tags=("office news",)),
    Line("was thanked by the boss in front of everyone", "adult", flag=MX_FLAG_WORK, tags=("office news",)),
    Line("fixed something nobody else could fix", "adult", flag=MX_FLAG_WORK, tags=("office news",)),
    Line("got a raise", "adult", flag=MX_FLAG_WORK | MX_FLAG_RAISE),
)
# The signatures as the draft pairs them: the school's for school news, the office's (MX_FLAG_WORK) for work news.
NEWS_SIGNATURES = (
    Line("- (Name)'s teacher"),
    Line("- the Principal's office"),
    Line("- your manager", flag=MX_FLAG_WORK),
    Line("- everyone at the office", flag=MX_FLAG_WORK, tags=("office news",)),   # never "got a raise"
)


def mixers_for(game: str = GAME) -> list[Mixer]:
    return [m for m in MIXERS if game in m.games]


def mixer_lines() -> list[str]:
    """Every line the mixers can show, as written here (before its names are put in)."""
    out = _texts(TRIP_TITLES) + _texts(TRIP_OPENINGS)
    for p in TRIP_PLACES:
        out += [p.name] + [a.text for a in p.activities] + [p.funny.text, p.souvenir]
    out += _texts(TRIP_CLOSINGS_NICE) + _texts(TRIP_CLOSINGS_BITTERSWEET)
    out += [x.text for x in MILESTONE_LINES + MILESTONE_OPENINGS] + _texts(MILESTONE_REACTIONS)
    out += _texts(MILESTONE_CLOSINGS_NICE) + _texts(MILESTONE_CLOSINGS_BITTERSWEET)
    out += list(NEWS_SUBJECTS) + [x.text for x in NEWS_LINES + NEWS_SIGNATURES]
    return out + [m.title for m in MIXERS]


def _texts(pool) -> list[str]:
    return [x.text if isinstance(x, Line) else x for x in pool]


def fits(line: Line | str, age_years: float, job: bool = True) -> bool:
    """A pool line whose Who: fits a person of this age (the native MxFits, in years); a work line needs a job."""
    if isinstance(line, Line) and line.flag & MX_FLAG_WORK and not job:
        return False
    low, high = age_bounds(line.who) if isinstance(line, Line) else (None, None)
    return (low is None or age_years >= low) and (high is None or age_years < high)


def tag_mask(tags) -> int:
    """The tags as the native tables' bits (MX_TAGS' order); an unknown tag is an error."""
    names = list(MX_TAGS)
    mask = 0
    for t in tags:
        mask |= 1 << names.index(t)
    return mask


def suits(line: Line | str, has) -> bool:
    """A line drawn with a place, a milestone or a piece of news that has these tags (the native MxSuits): every tag
    the line needs is one of them. None: no place, milestone or news to suit (any line)."""
    return has is None or not isinstance(line, Line) or set(line.tags) <= set(has)


# ---- every combination the mixers' picks can make (the native MxTrip, MxMilestone and MxNews, in Python), for
# mixer_sense_check.py. The Content Filters only leave lines out, so they are not walked; the two activities
# are a pair (their order changes nothing).
@dataclass(frozen=True)
class Combo:
    mixer: str                     # M01, M02, M03
    age: float                     # the person's age in years
    job: bool                      # the person has a job
    parts: tuple                   # (role, Line | str | Place) in the text's order
    text: str                      # as shown, with the draft's names: (Name), (he/she)...


def _pick(pool, age, job, has, person=True) -> list:
    return [x for x in pool if (not person or fits(x, age, job)) and suits(x, has)]


def _closings(nice, bitter, age, job, has, tagged=True) -> list:
    """MxClosing's possible lines: a NICE one, or a BITTERSWEET one that fits and suits (when none does, a NICE one
    comes instead; before 2026-12-11 the pool's first line came, as `tagged` False shows)."""
    sad = _pick(bitter, age, job, has)
    if not tagged:
        sad = sad or [bitter[0]]
    return _pick(nice, age, job, has) + sad


def mixer_ages() -> list[float]:
    """One age in years for each span the mixers' Who: lines tell apart (0, each bound, and a grown adult)."""
    pools = (TRIP_OPENINGS + TRIP_CLOSINGS_NICE + TRIP_CLOSINGS_BITTERSWEET + MILESTONE_LINES + MILESTONE_OPENINGS
             + MILESTONE_REACTIONS + MILESTONE_CLOSINGS_NICE + MILESTONE_CLOSINGS_BITTERSWEET + NEWS_LINES
             + tuple(p.funny for p in TRIP_PLACES))
    bounds = {0, 40} | {b for x in pools if isinstance(x, Line) for b in age_bounds(x.who) if b is not None}
    return sorted(bounds)


def mixer_combos(game: str = GAME, tagged: bool = True):
    """Every combination the mixers can show. `tagged` False: the picks as they were before 2026-12-11 (only the
    place and the person's age matched), for the checker's own test that it finds what was wrong."""
    adult = age_bounds("adult")[0]
    for age in mixer_ages():
        for job in ((True, False) if age >= adult else (False,)):
            yield from _trip_combos(age, job, tagged)
            yield from _milestone_combos(age, job, tagged)
            yield from _news_combos(age, job, tagged)


def _trip_combos(age, job, tagged):
    for p in TRIP_PLACES:
        if not fits(p.funny, age, job):
            continue
        has = p.tags if tagged else None
        for title in _pick(TRIP_TITLES, age, job, has, person=False):
            for opening in _pick(TRIP_OPENINGS, age, job, has):
                for a1, a2 in combinations(p.activities, 2):
                    for closing in _closings(TRIP_CLOSINGS_NICE, TRIP_CLOSINGS_BITTERSWEET, age, job, has, tagged):
                        text = (f"{_texts([title])[0]}\n\n"
                                f"{_texts([opening])[0].replace('{DESTINATION}', p.name)} {a1.text} {a2.text}\n\n"
                                f"{p.funny.text}\n\n{_texts([closing])[0].replace('{SOUVENIR}', p.souvenir)}")
                        parts = (("place", p), ("title", title), ("opening", opening), ("activity", a1),
                                 ("activity", a2), ("funny", p.funny), ("closing", closing))
                        yield Combo("M01", age, job, parts, text)


def _milestone_combos(age, job, tagged):
    for line in _pick(MILESTONE_LINES, age, job, None):
        has = line.tags if tagged else None
        for opening in _pick(MILESTONE_OPENINGS, age, job, has, person=False):
            for reaction in _pick(MILESTONE_REACTIONS, age, job, has, person=False):
                for closing in _closings(MILESTONE_CLOSINGS_NICE, MILESTONE_CLOSINGS_BITTERSWEET, age, job, has,
                                         tagged):
                    head = opening.text + (" (Name)" if opening.flag & MX_FLAG_NAME else "")
                    text = f"{head} {line.text}. {_texts([reaction])[0]} {_texts([closing])[0]}"
                    parts = (("opening", opening), ("milestone", line), ("reaction", reaction), ("closing", closing))
                    yield Combo("M02", age, job, parts, text)


def _news_combos(age, job, tagged):
    for news in _pick(NEWS_LINES, age, job, None):
        has = news.tags if tagged else None
        for subject in _pick(NEWS_SUBJECTS, age, job, has, person=False):
            for sign in NEWS_SIGNATURES:
                if (sign.flag & MX_FLAG_WORK) != (news.flag & MX_FLAG_WORK) or not suits(sign, has):
                    continue
                text = f"Subject: {subject}\n\n(Name) {news.text}.\n\n{sign.text}"
                yield Combo("M03", age, job, (("subject", subject), ("news", news), ("signature", sign)), text)


def lines_kept(lines, ticked) -> list:
    """The pool lines the ticked Content Filters leave (the native MxFits' filter test)."""
    return [x for x in lines if not (isinstance(x, Line) and set(x.content) & set(ticked))]


def trip_places_offered(money: float, ticked=frozenset(), age_years: float | None = None) -> list[Place]:
    """The places a trip may offer: the family can pay the place's price, the Content Filters leave the place itself
    and at least two of its activities (the native MxPlaceOpen), and, for a person of this age, its funny line fits
    them (MxPlaceFor; None: anyone). None: the trip cannot happen now (for them)."""
    return [p for p in TRIP_PLACES
            if p.cost <= money and not set(p.content) & set(ticked)
            and len(lines_kept(p.activities, ticked)) >= TRIP_ACTIVITIES_PICKED
            and (age_years is None or fits(p.funny, age_years))]


def describe_mixer(m: Mixer) -> str:
    """One plain line for the Game Mechanics page."""
    head = ("Email Event: " if m.kind == "email" else "Popup Event: ") + m.title
    if m.id == "M01":
        prices = ", ".join(f"{p.name} ${p.cost}" for p in TRIP_PLACES)
        return (f"{head} (for anyone at home whose age fits the lines that name them: 5 or more to talk or wander "
                f"off, 10 or more to put up the tent; put together each time from the draft's lines: one of the "
                f"{len(TRIP_PLACES)} places that the family can afford, {TRIP_ACTIVITIES_PICKED} of its activities, "
                f"its funny line and its souvenir, with a title, an opening and a closing that suit the place (an "
                f"outing never gets an overnight line); the closing is bittersweet 1 time in {BITTERSWEET_ONE_IN}, "
                f"when one suits the place): "
                f"“Go on the Trip ($price)”: money -$price, happiness {TRIP_HAPPINESS:+d} for everyone, energy "
                f"{TRIP_ENERGY:+d} for everyone / “{TRIP_NOT_NOW}”: nothing. Prices: {prices}; when the family can "
                f"afford none, it cannot happen now; the deep-water filter leaves out "
                f"{', '.join(p.name for p in TRIP_PLACES if 'F22' in p.content)}")
    if m.id == "M02":
        return (f"{head} (for a child of 5 or more, a teen or an adult; a milestone that fits the person's age, put "
                f"together each time with a reaction and a closing that suit the milestone; the closing is "
                f"bittersweet 1 time in {BITTERSWEET_ONE_IN} for a child's or a teen's milestone, never for an "
                f"adult's): happiness "
                f"{MILESTONE_PERSON:+d} for the person, happiness {MILESTONE_EVERYONE:+d} for everyone")
    return (f"{head} (school news for a child of 5 or more or a teen (a gold star only for a child), signed by the "
            f"school; work news for an adult with a job, signed by the office (a raise only by the manager); put "
            f"together each "
            f"time): school: happiness {SCHOOL_HAPPINESS:+d} for the person / work: happiness {WORK_HAPPINESS:+d} "
            f"for the person, money +${WORK_MONEY[0]} to +${WORK_MONEY[1]}; “got a raise” also promotes the person "
            f"(someone with a career) 1 time in {PROMOTE_ONE_IN}")

# The draft's names, in the game's own {name} form (custom_events.inc CeWithName fills them). (Spouse) is the person's
# spouse at home, by the whole name as {name} (more_events.inc MeSpouseName); only in an event that needs one.
PLACEHOLDERS = {
    "(Name)": "{name}", "(Family)": "{family}", "(Spouse)": "{spouse}", "(Chosen)": "{chosen}",
    "(he/she)": "{he}", "(He/She)": "{He}", "(his/her)": "{his}", "(His/Her)": "{His}",
    "(him/her)": "{him}", "(Him/Her)": "{Him}", "(himself/herself)": "{himself}",
}


def with_placeholders(text: str) -> str:
    for draft, token in PLACEHOLDERS.items():
        text = text.replace(draft, token)
    return text


def _event_words(ev: ce.CustomEvent) -> list[str]:
    return [ev.title] + [w for page in ev.pages for w in [page.text] + [c.label for c in page.choices]
                         + [o.result for c in page.choices for o in c.outcomes]]


def uses_spouse(ev: ce.CustomEvent) -> bool:
    """The event names the person's spouse ((Spouse) / {spouse}) somewhere in its words."""
    return any("(Spouse)" in w or "{spouse}" in w for w in _event_words(ev))


def spouse_problem(ev: ce.CustomEvent) -> str:
    """Why an event that names the spouse could not be cast ("" when it can): it needs a spouse at home."""
    if ev.more is not None and uses_spouse(ev) and not set(ev.more.needs) & set(SPOUSE_NEEDS):
        return "(Spouse) needs Needs: a spouse at home or Needs: a same-sex spouse at home"
    return ""


def check_spouse_needs(ev: ce.CustomEvent) -> None:
    assert not spouse_problem(ev), (ev.title, spouse_problem(ev))


def uses_chosen(ev: ce.CustomEvent) -> bool:
    """The event shows a new name ((Chosen) / {chosen}) somewhere in its words."""
    return any("(Chosen)" in w or "{chosen}" in w for w in _event_words(ev))


def chosen_problem(ev: ce.CustomEvent) -> str:
    """Why the new name could not be drawn ("" when it can): (Chosen) needs its Chosen: line (whose list), the line
    needs (Chosen) in the words, and the spouse's sex needs the spouse at home."""
    if ev.more is None:
        return ""
    if uses_chosen(ev) and not ev.more.chosen:
        return "(Chosen) needs a Chosen: line (" + ", ".join(list(CHOSEN)[:-1]) + " or " + list(CHOSEN)[-1] + ")"
    if ev.more.chosen and not uses_chosen(ev):
        return "Chosen: but no (Chosen) in the words"
    if ev.more.chosen == "the spouse's sex" and not set(ev.more.needs) & set(SPOUSE_NEEDS):
        return "Chosen: the spouse's sex needs Needs: a spouse at home or Needs: a same-sex spouse at home"
    return ""


def check_chosen(ev: ce.CustomEvent) -> None:
    assert not chosen_problem(ev), (ev.title, chosen_problem(ev))


def token_problem(ev: ce.CustomEvent) -> str:
    """A {...} name the DLL does not fill would show as written, and so would a (...) placeholder written in the wrong
    case, such as "(chosen)" or "(CHOSEN)" (with_placeholders replaces only the exact ones; the FP review of {chosen})
    ("" when there is none)."""
    known = set(PLACEHOLDERS.values())
    by_fold: dict[str, list[str]] = {}
    for draft in PLACEHOLDERS:
        by_fold.setdefault(draft.casefold(), []).append(draft)
    for w in _event_words(ev):
        for token in re.findall(r"\{[^{}]*\}", w):
            if token not in known:
                return f"{token} is not a name the game fills (write " + ", ".join(PLACEHOLDERS) + ")"
        for draft in re.findall(r"\([^()]*\)", w):
            if draft not in PLACEHOLDERS and draft.casefold() in by_fold:
                return f"{draft} is written in the wrong case: write " + " or ".join(by_fold[draft.casefold()])
    return ""


def title_problem(ev: ce.CustomEvent) -> str:
    """Why the title can not be used ("" when it can): a title is shown as it is written, so a name in it would show
    as "(Spouse)"."""
    for draft, token in PLACEHOLDERS.items():
        if draft in ev.title or token in ev.title:
            used = draft if draft in ev.title else token
            return f"Event: the title is shown as written, so it can't hold {used}; put names in the text"
    return ""


def needs_problem(ev: ce.CustomEvent) -> str:
    """Why the needs can never all hold ("" when they can): "single" with a spouse at home."""
    needs = ev.more.needs if ev.more is not None else ()
    for other in SPOUSE_NEEDS:
        if "single" in needs and other in needs:
            return f"Needs: single can't go with Needs: {other} (nobody is both)"
    return ""


def checked(events: list[ce.CustomEvent]) -> list[ce.CustomEvent]:
    """The parsed events, each with the More Events rules the parser does not know (title_problem, needs_problem,
    spouse_problem, chosen_problem, token_problem) added."""
    for ev in events:
        for why in (title_problem(ev), needs_problem(ev), spouse_problem(ev), chosen_problem(ev), token_problem(ev)):
            if why:
                ev.problems.append(why)
    return events


def mixer_problems() -> list[str]:
    """The mixers' lines that name the spouse or show a new name: a mixer has no needs, so (Spouse) in one could name
    nobody, and no Chosen: line, so (Chosen) would show no name."""
    return [line for line in mixer_lines() if any(w in line for w in ("(Spouse)", "{spouse}", "(Chosen)", "{chosen}"))]


def all_events() -> list[ce.CustomEvent]:
    """Every event of the list (both games), parsed and checked by the Custom Events parser."""
    return checked(ce.parse(EVENTS_TEXT, "More Events", more=MoreSyntax))


def events_for(game: str = GAME) -> list[ce.CustomEvent]:
    """The events this game builds (its Games: line names it), in the list's order."""
    return [ev for ev in all_events() if game in ev.more.games]


def pack_events(pack: str, game: str = GAME) -> list[ce.CustomEvent]:
    """One pack's events this game builds, in the list's order."""
    return [ev for ev in events_for(game) if ev.more.pack == pack]


def draw_slots(kind: str, game: str = GAME) -> list[tuple[str, ...]]:
    """The natural draw's slots for one kind ("email" or "popup"), each its events' ids: an event outside a pack is a
    slot of its own, a pack's events of that kind are ONE slot (the Virtual Villagers patcher's rule: a series is one
    event), and a mixer of that kind is one. The DLL still draws every event as one slot until its draw learns packs."""
    slots: list[tuple[str, ...]] = []
    packs: dict[str, int] = {}
    for ev in events_for(game):
        if ev.more.kind != kind:
            continue
        if not ev.more.pack:
            slots.append((ev.more.id,))
            continue
        if ev.more.pack not in packs:
            packs[ev.more.pack] = len(slots)
            slots.append(())
        slots[packs[ev.more.pack]] += (ev.more.id,)
    return slots + [(m.id,) for m in mixers_for(game) if m.kind == kind]


def needs_for(ev: ce.CustomEvent, game: str = GAME) -> tuple[str, ...]:
    """The event's needs in this game: Virtual Families 1 has no weather, so a weather need is left out there."""
    if game == "VF1":
        return tuple(n for n in ev.more.needs if NEEDS[n] not in WEATHER_NEEDS)
    return ev.more.needs


def money_needed(ev: ce.CustomEvent) -> int:
    """The dollars the event's dearest choice or outcome takes (0: none): the family must have them (MeCostNow)."""
    costs = [-min(x.a, x.b if x.b else x.a) for page in ev.pages for c in page.choices for o in c.outcomes
             for x in o.effects if x.kind == "money" and min(x.a, x.b if x.b else x.a) < 0]
    return max(costs, default=0)


# Random Events Scale With Money (the owner's Q55) scales a More Event's money, except where its WORDS fix the
# amount: a price its button names ("Buy Ice Cream for Everyone ($15)", "Leave a Dollar Under the Pillow"), which the
# player agrees to before choosing, and a small amount its text, button or result names (the main PC, 2026-12-15: "a
# coin, a tip, pocket change, a few dollars"; Lost Tooth's "a coin under the pillow", Lost Cat Found's "a small
# thank-you", the Yard Sale's "loose change", the library's "late fee"; and The Big Game's "went out for ice cream
# anyway", the main PC on #318: ice cream is a small amount, a dinner out is not). The native MeInfo.kept,
# MeKeepsItsAmount.
_NAMES_A_PRICE = re.compile(r"\$\s*\d|\bdollars?\b", re.I)
_NAMES_A_SMALL_AMOUNT = re.compile(
    r"\$\s*\d|\bdollars?\b|\bcoins?\b|\btips?\b|\b(?:loose|pocket|spare) change\b|\bbucks?\b|\bpenn(?:y|ies)\b|"
    r"\bnickels?\b|\bdimes?\b|\bsmall thank-you\b|\blate fees?\b|\bice[- ]cream\b", re.I)


def names_its_price(choice) -> bool:
    """The choice's button names the money it takes or gives: that money is never scaled (MeKeepsItsAmount)."""
    return bool(_NAMES_A_PRICE.search(choice.label)) and any(
        x.kind == "money" for o in choice.outcomes for x in o.effects)


def names_a_small_amount(words: str) -> bool:
    """The words name a dollar amount or call the money small (a coin, a tip, pocket change, a few dollars, ice
    cream...)."""
    return bool(_NAMES_A_SMALL_AMOUNT.search(words or ""))


def keeps_its_amount(page, choice, outcome) -> bool:
    """The outcome's money stays what the words say (never scaled): its button names its price, or the event's text,
    the button or the outcome's result names a small amount. False for an outcome with no money."""
    if not any(x.kind == "money" for x in outcome.effects):
        return False
    return names_its_price(choice) or any(names_a_small_amount(w) for w in (page.text, choice.label, outcome.result))


def age_bounds(who: str, teen_years: int = 14, adult_years: int = 19) -> tuple[int | None, int | None]:
    """Who:'s ages as [low, high) in years (None: no bound)."""
    low, high = WHO[who]
    named = {"teen": teen_years, "adult": adult_years}
    return (named.get(low, low), named.get(high, high))


def label(ev: ce.CustomEvent) -> str:
    """Pick an Event's line: "Email Event: <title>" / "Popup Event: <title>", as the game's own events are listed."""
    return ("Email Event: " if ev.more.kind == "email" else "Popup Event: ") + ev.title


def describe(ev: ce.CustomEvent, game: str = GAME) -> str:
    """One plain line for the Game Mechanics page: what each choice does."""
    who = {"anyone": "anyone at home", "adult": "an adult", "teen": "a teen", "child": "a child",
           "child 5+": "a child of 5 or more", "child 6+": "a child of 6 or more",
           "child 5 to 10": "a child of 5 to 10", "child or teen": "a child or teen",
           "anyone 5+": "anyone of 5 or more", "anyone 10+": "anyone of 10 or more",
           "teen or adult": "a teen or an adult", "child 5+ or teen": "a child of 5 or more or a teen",
           "child 6+ or teen": "a child of 6 or more or a teen", "teen 16+": "a teen of 16 or more",
           "teen 17+": "a teen of 17 or more", "age 16": "someone who is 16",
           "elder": "an elder of 45 or more"}[ev.more.who]
    needs = {"tv": "a TV in the house", "night": "night", "two people": "two or more at home",
             "rain or storm": "rain or a storm", "snow": "snow", "normal or sunny": "Normal or Sunny weather",
             "their child 5+": "a child of theirs of 5 or more at home", "a job": "a job",
             "a spouse at home": "their spouse at home", "single": "no spouse (an adult)",
             "a same-sex spouse at home": "their same-sex spouse at home"}
    parts = [f"for {who}"] + [f"needs {needs[n]}" for n in needs_for(ev, game)]
    if ev.more.pack:
        parts.append("only with Family Event Packs")
    if ev.more.chosen:
        sex = {"same sex": "the person's sex", "other sex": "the other sex", "the spouse's sex": "the spouse's sex",
               "either sex": "either sex"}[ev.more.chosen]
        parts.append(f"shows a new name of {sex} (from the game's own first names; nobody is renamed)")
    if money_needed(ev):
        parts.append(f"needs ${money_needed(ev)} to pay for it")
    choices = []
    page = ev.pages[0]
    for c in page.choices:
        total = sum(o.weight for o in c.outcomes)
        outs = []
        for o in c.outcomes:
            what = ", ".join(_effect_words(x) for x in o.effects) or "nothing"
            cond = f"with {o.conditions[0]}: " if o.conditions else ""
            share = f"{o.weight * 100 // total}%: " if len(c.outcomes) > 1 and not o.conditions else ""
            outs.append(f"{cond}{share}{what}")
        choices.append((f"“{c.label}”: " if c.label else "") + "; ".join(outs))
    return f"{label(ev)} ({', '.join(parts)}): " + " / ".join(choices)


def _effect_words(x: ce.Effect) -> str:
    target = {ce.TARGET_PERSON: "the person", ce.TARGET_EVERYONE: "everyone", TARGET_OTHERS: "everyone else"}
    if x.kind in ("money", "food"):
        sign = "$" if x.kind == "money" else ""
        amount = f"{x.a:+d}" if x.a == x.b else f"{x.a:+d} to {x.b:+d}"
        return f"{x.kind} {amount.replace('+', '+' + sign).replace('-', '-' + sign)}"
    if x.kind in ("happiness", "energy", "health", "fed"):
        return f"{x.kind} {x.a:+d} for {target[x.target]}"
    if x.kind == "sick":
        sym = {v: k for k, v in ce.SYMPTOMS.items()}.get(x.a, "a symptom")
        return f"{sym} for {target[x.target]}"
    if x.kind == "weeds":
        return f"{x.a} to {x.b} weeds in the yard" if x.b > x.a else f"{x.a} weeds in the yard"
    return {"collectible": "a collectible in the yard", "tray_item": "a tray item (A Small Package's list)",
            "remove_sock": f"{x.a} sock picked up", "group": "everyone watches TV" if x.a == 1 else
            "everyone runs to the yard", "weather": "the weather turns Raining or Foggy",
            "clean_house": "the house is cleaned (socks, wrappers, cobwebs, smudges)",
            "presentation": "the person dresses in the other style" if x.a else
            "the person is back to their own style",
            "hair": "the person gets a new hairstyle (any other row of the game's own)"}.get(x.kind, x.kind)


# ---------------------------------------------------------------- the native table (tools/gen_more_events.py)
def _c(text: str) -> str:
    """A C wide literal, marked for the patch-strings list (TR_N: translated where it is shown)."""
    if not text:
        return 'L""'
    out = text.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "\\n")
    return f'TR_N(L"{out}")'


def native_table(game: str = GAME) -> str:
    """native/vf1fun/more_events_data.inc: the events as custom_events.inc's own structures."""
    events = events_for(game)
    lines = [
        "// more_events_data.inc -- WRITTEN BY tools/gen_more_events.py FROM patcher/vf1_more_events.py: do not edit.",
        "// More Events' events, as Custom Events' own structures (custom_events.inc). Every text is marked (TR_N) for",
        "// the patch-strings list and translated where it is shown. Placeholders: {name} {family} {spouse} {chosen} and the",
        "// pronouns these events use (gMeWords, at the end).",
        f"enum {{ ME_COUNT = {len(events)}, ME_REPLACE_DEFAULT = {REPLACE_PERCENT_DEFAULT} }};",
    ]
    infos = []
    for e_i, ev in enumerate(events):
        assert ev.ok, (ev.title, ev.problems)
        assert len(ev.pages) == 1, ev.title
        check_spouse_needs(ev)
        check_chosen(ev)
        page = ev.pages[0]
        for c_i, c in enumerate(page.choices):
            for o_i, o in enumerate(c.outcomes):
                if o.effects:
                    body = ", ".join(f"{{ {EFFECT_CODES[x.kind]}, {x.a}, {x.b}, {x.target} }}" for x in o.effects)
                    lines.append(f"static CeEffect gMeX{e_i}_{c_i}_{o_i}[] = {{ {body} }};")
            outs = ", ".join(
                f"{{ {o.weight}, -1, {len(o.effects)}, (wchar_t *){_c(with_placeholders(o.result))}, "
                f"{f'gMeX{e_i}_{c_i}_{o_i}' if o.effects else '0'} }}" for o_i, o in enumerate(c.outcomes))
            lines.append(f"static CeOutcome gMeO{e_i}_{c_i}[] = {{ {outs} }};")
        chs = ", ".join(f"{{ (wchar_t *){_c(with_placeholders(c.label))}, {len(c.outcomes)}, gMeO{e_i}_{c_i} }}"
                        for c_i, c in enumerate(page.choices))
        lines.append(f"static CeChoice gMeC{e_i}[] = {{ {chs} }};")
        lines.append(f"static CePage gMeP{e_i}[] = {{ {{ (wchar_t *){_c(with_placeholders(page.text))}, "
                     f"{len(page.choices)}, gMeC{e_i} }} }};")
        low, high = age_bounds(ev.more.who)
        needs = 0
        for n in needs_for(ev, game):
            needs |= 1 << NEEDS[n]
        conds = []
        masks = []
        for c in page.choices:
            for o in c.outcomes:
                conds.append(str(CONDITIONS[o.conditions[0]] if o.conditions else 0))
                masks.append(f"0x{ce.filters_mask(ce.outcome_tags(o)):08X}u")
        outcomes = [(c, o) for c in page.choices for o in c.outcomes]
        assert len(outcomes) <= 32, ev.title
        kept = sum(1 << k for k, (c, o) in enumerate(outcomes) if keeps_its_amount(page, c, o))
        notes = ", ".join(ce.note_labels(ev))
        note = _c(ce.NOTE_PREFIX + notes) if notes else "0"
        infos.append(
            f"    {{ {_c(ev.title)}, {KINDS[ev.more.kind]}, {-1 if low is None else low * 20}, "
            f"{-1 if high is None else high * 20}, 0x{needs:X}u, 0x{ce.filters_mask(set(ev.content)):08X}u, "
            f"{{ {', '.join(masks)} }}, {{ {', '.join(conds)} }}, {note}, {CHOSEN.get(ev.more.chosen, 0)}, gMeP{e_i}, "
            f"{1 if ev.more.pack else 0}, 0x{kept:X}u }},"
            f"   // {ev.more.id}")
    lines.append("// title, kind (1 Email Event, 2 Popup Event), the person's age [low, high) in age units (-1: none),")
    lines.append("// needs (bit k: NEEDS k), the event's own filters, each outcome's filters and If: (in choice order),")
    lines.append("// its content note, its new name's list (CHOSEN: 0 none, 1 the person's sex, 2 the other, 3 the spouse's,")
    lines.append("// 4 either), its page, 1 for a pack event (only with Family Event Packs), and the outcomes whose")
    lines.append("// words fix their money (bit k: outcome k in choice order; never scaled by Random Events Scale With Money).")
    lines.append("static const MeInfo gMoreEvents[ME_COUNT] = {")
    lines.extend(infos)
    lines.append("};")
    ids = [ev.more.id for ev in events]
    assert len(set(ids)) == len(ids) and all(re.fullmatch(r"[EP]\d\d", i) for i in ids), ids
    lines.append("// Each event's Id ('E' or 'P' << 8 | its number: E21, P41), the name a waiting e-mail's file keeps for it")
    lines.append("// (event_mail.inc EvMailStored), never its place in this list, which an added event moves.")
    lines.append("static const unsigned short kMeIds[ME_COUNT] = {")
    codes = [f"0x{ord(i[0]) << 8 | int(i[1:]):04X}" for i in ids]
    lines.extend("    " + ", ".join(codes[k:k + 12]) + "," for k in range(0, len(codes), 12))
    lines.append("};")
    lines.append("// {chosen}: the game's own first names (FIRST_NAMES), male then female, one comma list each as the game keeps")
    lines.append("// them, and the longest one's letters.")
    lines.append(f"enum {{ ME_CHOSEN_ROOM = {chosen_room()} }};")
    lines.append("static const char *const kMeNames[2] = {")
    lines.extend(f'    "{",".join(names)},",' for names in FIRST_NAMES)
    lines.append("};")
    lines.append("// The pronouns these events use (MeToken): the man's word and the woman's, each translated where it is")
    lines.append("// put in. Only the ones used, so every word here is shown; the list ends with an empty row.")
    lines.append("static const MeWord gMeWords[] = {")
    lines.extend(f'    {{ L"{t}", {_c(PRONOUNS[t][0])}, {_c(PRONOUNS[t][1])} }},' for t in pronouns_used(game))
    lines.append("    { 0, 0, 0 },")
    lines.append("};")
    lines.extend(mixer_table(game))
    return "\n".join(lines) + "\n"


def _mx_line(x: Line | str) -> str:
    """One MxLine: its text (marked), the Who's ages [low, high) in age units (-1: none), its filters, its flags, its
    tags (MX_TAGS' bits)."""
    x = x if isinstance(x, Line) else Line(x)
    low, high = age_bounds(x.who)
    return (f"{{ {_c(with_placeholders(x.text))}, {-1 if low is None else low * 20}, "
            f"{-1 if high is None else high * 20}, 0x{ce.filters_mask(set(x.content)):08X}u, {x.flag}, "
            f"0x{tag_mask(x.tags):X}u }}")


def _mx_pool(name: str, pool) -> list[str]:
    return [f"static const MxLine {name}[] = {{"] + [f"    {_mx_line(x)}," for x in pool] + ["};"]


def mixer_table(game: str = GAME) -> list[str]:
    """More Events 2's mixers (Part B) as more_events.inc's MxInfo / MxLine / MxPlace tables."""
    mixers = mixers_for(game)
    assert [m.id for m in mixers] == ["M01", "M02", "M03"], mixers   # more_events.inc MX_TRIP, MX_MILESTONE, MX_NEWS
    assert not mixer_problems(), ("(Spouse) or (Chosen) in a mixer line", mixer_problems())
    lines = [
        "// ---- More Events 2's mixers (the draft's Part B): each one's text is put together from these pools.",
        f"enum {{ MX_COUNT = {len(mixers)}, MX_TRIP = 0, MX_MILESTONE = 1, MX_NEWS = 2, "
        f"MX_TRIP_PLACES = {len(TRIP_PLACES)}, MX_TRIP_PICKED = {TRIP_ACTIVITIES_PICKED},",
        f"       MX_BITTERSWEET_ONE_IN = {BITTERSWEET_ONE_IN}, MX_PROMOTE_ONE_IN = {PROMOTE_ONE_IN}, "
        f"MX_TRIP_HAPPINESS = {TRIP_HAPPINESS}, MX_TRIP_ENERGY = {TRIP_ENERGY},",
        f"       MX_MILESTONE_PERSON = {MILESTONE_PERSON}, MX_MILESTONE_EVERYONE = {MILESTONE_EVERYONE}, "
        f"MX_SCHOOL_HAPPINESS = {SCHOOL_HAPPINESS}, MX_WORK_HAPPINESS = {WORK_HAPPINESS},",
        f"       MX_WORK_MONEY_LOW = {WORK_MONEY[0]}, MX_WORK_MONEY_HIGH = {WORK_MONEY[1]} }};",
        f"enum {{ MX_FLAG_NAME = {MX_FLAG_NAME}, MX_FLAG_WORK = {MX_FLAG_WORK}, MX_FLAG_RAISE = {MX_FLAG_RAISE} }};",
        "// the tags' bits (MX_TAGS): a place's, a milestone's or a piece of news' own; a line drawn with it",
        "// needs every bit of its own tags to be among them (MxSuits)",
        *[f"//   0x{1 << i:X}: {name}" for i, name in enumerate(MX_TAGS)],
        "// title, kind (1 Email Event, 2 Popup Event)",
        "static const MxInfo gMixers[MX_COUNT] = {",
    ]
    lines += [f"    {{ {_c(m.title)}, {KINDS[m.kind]} }},   // {m.id}" for m in mixers]
    lines.append("};")
    lines.append("// each line: its text, the Who's ages [low, high) in age units (-1: none), its filters, its flags,")
    lines.append("// its tags")
    lines += _mx_pool("gMxTripTitles", TRIP_TITLES) + _mx_pool("gMxTripOpenings", TRIP_OPENINGS)
    for i, p in enumerate(TRIP_PLACES):
        lines += _mx_pool(f"gMxTripActs{i}", p.activities)
    lines.append("// the place, its price in dollars, its own filters, its activities, its funny line (with its Who's ages),")
    lines.append("// its souvenir, its tags")
    lines.append("static const MxPlace gMxTripPlaces[MX_TRIP_PLACES] = {")
    lines += [f"    {{ {_c(p.name)}, {p.cost}, 0x{ce.filters_mask(set(p.content)):08X}u, {len(p.activities)}, "
              f"gMxTripActs{i},\n      {_mx_line(p.funny)},\n      {_c(with_placeholders(p.souvenir))}, "
              f"0x{tag_mask(p.tags):X}u }},"
              for i, p in enumerate(TRIP_PLACES)]
    lines.append("};")
    lines += _mx_pool("gMxTripNice", TRIP_CLOSINGS_NICE) + _mx_pool("gMxTripBitter", TRIP_CLOSINGS_BITTERSWEET)
    lines += _mx_pool("gMxMsLines", MILESTONE_LINES) + _mx_pool("gMxMsOpenings", MILESTONE_OPENINGS)
    lines += _mx_pool("gMxMsReactions", MILESTONE_REACTIONS) + _mx_pool("gMxMsNice", MILESTONE_CLOSINGS_NICE)
    lines += _mx_pool("gMxMsBitter", MILESTONE_CLOSINGS_BITTERSWEET)
    lines += _mx_pool("gMxNewsSubjects", NEWS_SUBJECTS) + _mx_pool("gMxNewsLines", NEWS_LINES)
    lines += _mx_pool("gMxNewsSignatures", NEWS_SIGNATURES)
    return lines


# The pronoun placeholders: the man's word and the woman's (MeToken puts the person's one in, translated).
PRONOUNS = {
    "{he}": ("he", "she"), "{He}": ("He", "She"), "{his}": ("his", "her"), "{His}": ("His", "Her"),
    "{him}": ("him", "her"), "{Him}": ("Him", "Her"), "{himself}": ("himself", "herself"),
}


def pronouns_used(game: str = GAME) -> list[str]:
    """The pronoun placeholders this game's events use, in PRONOUNS' order."""
    texts = []
    for ev in events_for(game):
        for page in ev.pages:
            texts.append(page.text)
            for c in page.choices:
                texts.append(c.label)
                texts.extend(o.result for o in c.outcomes)
    if mixers_for(game):
        texts.extend(mixer_lines())
    joined = "\n".join(with_placeholders(t) for t in texts)
    return [t for t in PRONOUNS if t in joined]
