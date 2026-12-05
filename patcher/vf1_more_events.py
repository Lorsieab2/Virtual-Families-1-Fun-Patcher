"""More Events: the owner's 40 new Random Events for Virtual Families 1 and 2 (approved 2026-12-03, "ok i like the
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
themselves, and the Event and Collectible Frequency slider changes how often any event comes, these included.  Every
roll and draw is vf1fun.dll's own random numbers (custom_events.inc CeRandom): the game's rand() is never called for
them.  Pick an Event lists them too (after the game's 71), and the Family History log writes each one as a
Random Event, as it writes the game's own.

THE ENGINE.  They are Custom Events' events: the same popups (their text scrolls, so nothing is ever cut), the same
outcomes and effects (custom_events.inc CeApply), the same Content Filters (an event or outcome tagged with a ticked
filter is left out, exactly as vf1_custom_events.apply_filters leaves a custom one out) and Content Notes.  They are
built into vf1fun.dll (native/vf1fun/more_events_data.inc, written by `python tools/gen_more_events.py` from this
file; tests/test_more_events.py fails when it is stale) so that every line is in the patch-strings list and can be
translated, as the rest of the patches' text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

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
}
NEEDS = {
    "tv": 1,               # a TV in the house (TV Night's own requirement)
    "night": 2,            # the game's night (VF1: CNight's day test is false)
    "two people": 3,       # two or more family members at home
    "rain or storm": 4,    # Virtual Families 2's weather (Virtual Families 1 has none: the need is left out there)
    "snow": 5,             # Virtual Families 2's weather
    "normal or sunny": 6,  # Virtual Families 2's weather
}
WEATHER_NEEDS = {4, 5, 6}
CONDITIONS = {             # an outcome's If:, checked when the outcome is drawn (an outcome whose If: fails is left out)
    "at most 5 weeds": 1,
    "more than 5 weeds": 2,
    "no weeds and no trash": 3,
    "weeds or trash": 4,
}
GROUPS = {"tv": 1, "yard": 2}            # TV Night's group activity; The Rare Bird's run to the yard
WEATHERS = {"raining or foggy": 1}       # the Weather Machine e-mail's (Virtual Families 2)
TRAY_ITEMS = {"small package": 1}        # A Small Package's own list
TARGET_OTHERS = 2                        # everyone at home except the event's person

MORE_CODES = {"collectible": 15, "tray_item": 16, "remove_sock": 17, "group": 18, "weather": 19}
EFFECT_CODES = {**ce.EFFECT_CODES, **MORE_CODES}


@dataclass
class More:
    id: str = ""
    games: tuple[str, ...] = ()
    kind: str = ""
    who: str = "anyone"
    needs: tuple[str, ...] = ()


class MoreSyntax:
    """The lines only the More Events list may use (vf1_custom_events.parse(..., more=MoreSyntax))."""

    EVENT_KEYS = ("id", "games", "kind", "who", "needs")
    OUTCOME_KEYS = ("if", "collectible", "tray item", "remove sock", "group", "weather", "weeds", "happiness",
                    "energy")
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
Who: child or teen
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

    Dear shopper, our coupon printer printed "99% off" instead of "9% off." We have honoured it for exactly one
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
Result: a whistling act nobody expected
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

    (Name), the town fun run is this weekend. Every runner gets a T-shirt in a colour we are calling "bold."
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
Who: anyone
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

    Hi, a box for you was left at our house. It was labelled "fragile" and also "this side up" on every side. We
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
Who: child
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
Who: child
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
Text: (Name) and some friends want to practise their band in the garage. They know three songs. Two of them are the same
    song.
Choice: Let Them Play
Happiness: +20 person
Energy: -5 others
Choice: Ask Them to Practise Elsewhere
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
Who: anyone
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
Result: a forgotten sandwich behind the fridge
Food: -5
Outcome: 1
Result: it was coming from outside
Collectible: yes
Choice: Open a Window and Hope
Outcome: 1
Result: the smell goes away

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
Who: child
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
Result: the door stops squeaking
Happiness: +10 person
Outcome: 3
Result: it squeaks louder
Happiness: -5 person
Choice: Call Somebody ($20)
Money: -20
"""

# Who: "child or teen" (E06, "a child or teen") is every family member younger than an adult.
WHO["child or teen"] = (None, "adult")

# The draft's names, in the game's own {name} form (custom_events.inc CeWithName fills them).
PLACEHOLDERS = {
    "(Name)": "{name}", "(Family)": "{family}",
    "(he/she)": "{he}", "(He/She)": "{He}", "(his/her)": "{his}", "(His/Her)": "{His}",
    "(him/her)": "{him}", "(Him/Her)": "{Him}", "(himself/herself)": "{himself}",
}


def with_placeholders(text: str) -> str:
    for draft, token in PLACEHOLDERS.items():
        text = text.replace(draft, token)
    return text


def all_events() -> list[ce.CustomEvent]:
    """Every event of the list (both games), parsed and checked by the Custom Events parser."""
    return ce.parse(EVENTS_TEXT, "More Events", more=MoreSyntax)


def events_for(game: str = GAME) -> list[ce.CustomEvent]:
    """The events this game builds (its Games: line names it), in the list's order."""
    return [ev for ev in all_events() if game in ev.more.games]


def needs_for(ev: ce.CustomEvent, game: str = GAME) -> tuple[str, ...]:
    """The event's needs in this game: Virtual Families 1 has no weather, so a weather need is left out there."""
    if game == "VF1":
        return tuple(n for n in ev.more.needs if NEEDS[n] not in WEATHER_NEEDS)
    return ev.more.needs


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
           "child 5 to 10": "a child of 5 to 10", "child or teen": "a child or teen"}[ev.more.who]
    needs = {"tv": "a TV in the house", "night": "night", "two people": "two or more at home",
             "rain or storm": "rain or a storm", "snow": "snow", "normal or sunny": "Normal or Sunny weather"}
    parts = [f"for {who}"] + [f"needs {needs[n]}" for n in needs_for(ev, game)]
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
            "clean_house": "the house is cleaned (socks, wrappers, cobwebs, smudges)"}.get(x.kind, x.kind)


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
        "// the patch-strings list and translated where it is shown. Placeholders: {name} {family} and the pronouns",
        "// these events use (gMeWords, at the end).",
        f"enum {{ ME_COUNT = {len(events)}, ME_REPLACE_DEFAULT = {REPLACE_PERCENT_DEFAULT} }};",
    ]
    infos = []
    for e_i, ev in enumerate(events):
        assert ev.ok, (ev.title, ev.problems)
        assert len(ev.pages) == 1, ev.title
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
        notes = ", ".join(ce.note_labels(ev))
        note = _c(ce.NOTE_PREFIX + notes) if notes else "0"
        infos.append(
            f"    {{ {_c(ev.title)}, {KINDS[ev.more.kind]}, {-1 if low is None else low * 20}, "
            f"{-1 if high is None else high * 20}, 0x{needs:X}u, 0x{ce.filters_mask(set(ev.content)):08X}u, "
            f"{{ {', '.join(masks)} }}, {{ {', '.join(conds)} }}, {note}, gMeP{e_i} }},   // {ev.more.id}")
    lines.append("// title, kind (1 Email Event, 2 Popup Event), the person's age [low, high) in age units (-1: none),")
    lines.append("// needs (bit k: NEEDS k), the event's own filters, each outcome's filters and If: (in choice order),")
    lines.append("// its content note, its page.")
    lines.append("static const MeInfo gMoreEvents[ME_COUNT] = {")
    lines.extend(infos)
    lines.append("};")
    lines.append("// The pronouns these events use (MeToken): the man's word and the woman's, each translated where it is")
    lines.append("// put in. Only the ones used, so every word here is shown; the list ends with an empty row.")
    lines.append("static const MeWord gMeWords[] = {")
    lines.extend(f'    {{ L"{t}", {_c(PRONOUNS[t][0])}, {_c(PRONOUNS[t][1])} }},' for t in pronouns_used(game))
    lines.append("    { 0, 0, 0 },")
    lines.append("};")
    return "\n".join(lines) + "\n"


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
    joined = "\n".join(with_placeholders(t) for t in texts)
    return [t for t in PRONOUNS if t in joined]
