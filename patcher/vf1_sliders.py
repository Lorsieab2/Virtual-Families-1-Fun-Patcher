"""The Difficulty Sliders (the owner, 2026-11-29): the Virtual Villagers Fun Patcher's 0.1x-10x sliders, for Virtual
Families 1.

Each slider is a patch row of its own (manifest category "sliders": off for players, ticked by Owner's Defaults) with a
Settings... button that opens its own window: a track, a number box and a "?" guide, exactly as the Virtual Villagers
Fun Patcher's (src/vv_fun_patcher.py MultiplierRange; src/vv_fun_patcher_gui.py _multiplier_slider). The numbers go
from 0.1 to 10 in tenths, 1 the normal game; the label reads -10 to 10 (10 is 10 times, -2 half, -10 a tenth). The
bank's rate is a whole percent, 1% to 11%, 10% the normal game.

The number is written by the patcher into "Virtual Families 1 Patcher Files\\settings.ini", section [Sliders], one
line per slider ("Prices=2", "Salary=0.5", "BankInterestRate=1"); vf1fun.dll reads it at start
(native/vf1fun/sliders.inc). A slider whose row is off, or that is at 1x, installs nothing: the normal game.

Every slider multiplies on top of the game's own effects and the patcher's cheats and items (Health Plan, Food Club,
the Store Cheats' price multiplier, the Lucky Rock ...): it never replaces or blocks them. The game's rand is never
called more or less often than in the normal game; the sliders' fractions come from vf1fun.dll's own numbers.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from vf1_window_text import W

SECTION = "Sliders"
CATEGORY = "sliders"
MULTIPLIER_MINIMUM_TENTHS = 1          # 0.1x
MULTIPLIER_MAXIMUM = 10                # 10x
DEFAULT = 1                            # the normal game
# The sliders run on a logarithmic track (the Virtual Villagers Fun Patcher's: 1,000 steps from 0.1 to 10, 1 in the
# middle). The track's step is only where the knob is; the number is always the one in the box beside it.
SLIDER_STEPS = 1000


def multiplier_tenths(value) -> int | None:
    """A multiplier as tenths (2 -> 20, 0.5 -> 5), or None when it is not a number of at most one decimal place."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value \
            or value in (float("inf"), float("-inf")):
        return None
    tenths = round(value * 10)
    return tenths if abs(value * 10 - tenths) < 1e-6 else None


def multiplier_number(tenths: int) -> int | float:
    """The multiplier `tenths` stand for: an int when whole (20 -> 2), else one decimal place (5 -> 0.5)."""
    return tenths // 10 if tenths % 10 == 0 else round(tenths / 10, 1)


def multiplier_text(value) -> str:
    """A multiplier as players read it and vf1fun.dll parses it: "2", "0.5"."""
    tenths = multiplier_tenths(value)
    if tenths is None or tenths < 0:
        raise ValueError(f"not a multiplier: {value!r}")
    return str(tenths // 10) if tenths % 10 == 0 else f"{tenths // 10}.{tenths % 10}"


class MultiplierRange:
    """A slider's numbers, `minimum` to `maximum` in steps of `step_tenths` tenths (the Virtual Villagers Fun
    Patcher's MultiplierRange). [0] is the smallest, [-1] the largest; `value in` it is True for a number on a step
    within them; iterating gives every step."""

    def __init__(self, maximum: int, minimum_tenths: int = MULTIPLIER_MINIMUM_TENTHS, step_tenths: int = 1) -> None:
        self.minimum_tenths, self.maximum_tenths, self.step_tenths = minimum_tenths, maximum * 10, step_tenths

    def __getitem__(self, index: int):
        if index == 0:
            return multiplier_number(self.minimum_tenths)
        if index == -1:
            return multiplier_number(self.maximum_tenths)
        raise IndexError(index)

    def __contains__(self, value) -> bool:
        tenths = multiplier_tenths(value)
        return tenths is not None and self.minimum_tenths <= tenths <= self.maximum_tenths \
            and (tenths - self.minimum_tenths) % self.step_tenths == 0

    def __iter__(self):
        return (multiplier_number(t) for t in range(self.minimum_tenths, self.maximum_tenths + 1, self.step_tenths))

    def __len__(self) -> int:
        return (self.maximum_tenths - self.minimum_tenths) // self.step_tenths + 1

    def __repr__(self) -> str:
        return f"MultiplierRange({self[0]}..{self[-1]})"

    def clamp(self, value) -> int | float | None:
        """`value` rounded to a step and kept within the range (a saved 0 is the smallest, a saved 500 the largest), or
        None when it is not a number (a bool, text, NaN)."""
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            return None
        if value in (float("inf"), float("-inf")):
            return self[-1] if value > 0 else self[0]
        step = self.step_tenths
        tenths = round(round(value * 10) / step) * step
        return multiplier_number(max(self.minimum_tenths, min(self.maximum_tenths, tenths)))


def parse_multiplier(text: str) -> int | float | None:
    """A typed number ("0.5", ".5", "2", "2x", "1,5", "10%"): rounded to a tenth, or None when nothing like a number
    was typed. Not range-checked (MultiplierRange.clamp does that)."""
    cleaned = str(text).strip().rstrip("xX%").strip().replace(",", ".")
    if not cleaned or not cleaned.isascii():
        return None
    sign = ""
    if cleaned[0] in "+-":
        sign, cleaned = cleaned[0], cleaned[1:]
    whole, dot, fraction = cleaned.partition(".")
    if not (whole or fraction) or (whole and not whole.isdigit()) or (fraction and not fraction.isdigit()) \
            or (dot and not fraction and not whole):
        return None
    value = float(sign + (whole or "0") + "." + (fraction or "0"))
    value = max(-1e12, min(1e12, value))            # a huge number is simply far out of range (never inf)
    return multiplier_number(round(value * 10))


@dataclass(frozen=True)
class Slider:
    setting_id: str        # the patch row (manifest id, settings.ini [Patches] key)
    ini_key: str           # its number in settings.ini [Sliders]
    key: str               # the patcher window's saved-settings key and the command line's --<key with dashes>
    name: str              # the row's and the slider's name
    owners_default: int | float      # what Owner's Defaults sets it to (the owner, 2026-11-29)
    meaning: str           # what N does, for the command line and the logs
    percent: bool = False  # the bank's rate: a whole percent 1..11, not a multiplier

    @property
    def range(self) -> MultiplierRange:
        return INTEREST_RANGE if self.percent else MULTIPLIER_RANGE

    @property
    def default(self) -> int:
        return INTEREST_DEFAULT if self.percent else DEFAULT

    @property
    def option(self) -> str:
        return "--" + self.key.replace("_", "-")


MULTIPLIER_RANGE = MultiplierRange(MULTIPLIER_MAXIMUM)
# The bank's rate (the owner: "the Brokerage Account 'banking interest rate', which gives a 2% boost up to 11%"):
# the game's own 1% to 11% in whole percents, the same as the Cheat Upgrades rate and the Brokerage Account's steps.
INTEREST_RANGE = MultiplierRange(11, minimum_tenths=10, step_tenths=10)
INTEREST_DEFAULT = 10

SLIDERS = (
    Slider("PricesMultiplier", "Prices", "prices_multiplier", W("sliders.name.PricesMultiplier", "0.1-10x Prices"), 2,
           "every store price (items and house upgrades) and every Upgrades menu price is this many times "
           "its price"),
    Slider("SicknessMultiplier", "Sickness", "sickness_multiplier",
           W("sliders.name.SicknessMultiplier", "0.1-10x Sickness Speed"), 2,
           "a healthy family member falls ill this many times as often"),
    Slider("FoodEatenMultiplier", "FoodEaten", "food_eaten_multiplier",
           W("sliders.name.FoodEatenMultiplier", "0.1-10x Food Eaten"), 2,
           "each meal takes this many times its food from the kitchen"),
    Slider("CareerProgressMultiplier", "CareerProgress", "career_progress_multiplier",
           W("sliders.name.CareerProgressMultiplier", "0.1-10x Career Progress Speed"),
           1, "each successful work session brings this many times its progress"),
    Slider("SalaryMultiplier", "Salary", "salary_multiplier",
           W("sliders.name.SalaryMultiplier", "0.1-10x Salary Payouts"), 0.5,
           "every salary payment, at every career level, is this many times its amount"),
    Slider("BankInterestRate", "BankInterestRate", "interest_rate_percent",
           W("sliders.name.BankInterestRate", "1-11% Bank Interest Rate"), 1,
           "the family's bank interest rate, in percent a game day, before the Brokerage Account", percent=True),
    Slider("FoodGainMultiplier", "FoodGain", "food_gain_multiplier",
           W("sliders.name.FoodGainMultiplier", "0.1-10x Food Gained per Food Source"), 1,
           "each food source (groceries, organics, the Food Club, events, the + food cheat buttons) gives "
           "this many times its food"),
    Slider("AgeSpeedMultiplier", "AgeSpeed", "age_speed_multiplier",
           W("sliders.name.AgeSpeedMultiplier", "0.1-10x Age Timer Speed"), 1,
           "family members' age clock (growing up, pregnancy, old age, and the upkeep it drives) runs this many "
           "times as fast"),
    Slider("PracticeSuccessMultiplier", "PracticeSuccess", "skill_success_multiplier",
           W("sliders.name.PracticeSuccessMultiplier", "0.1-10x Skill/Career Practice Success"),
           1, "each work session succeeds this many times as often"),
    # Event Frequency and Collectible Frequency (the owner, 2026-12-03: the one "Event and Collectible Frequency"
    # slider split in two, as the Virtual Villagers Fun Patcher's More Frequent Island Events and Collectible and
    # Mushroom Frequency; Owner's Defaults ticks both, Random Events at 4x and collectibles at 1x). The Event
    # Frequency row keeps the old slider's id and keys, so a saved number still reaches it; Collectible Frequency
    # takes the old number too when it has none of its own (collectible_migrated).
    Slider("EventFrequencyMultiplier", "EventFrequency", "event_frequency_multiplier",
           W("sliders.name.EventFrequencyMultiplier", "0.1-10x Event Frequency"), 4,
           "Random Events (e-mail and popup) come this many times as often"),
    Slider("CollectibleFrequencyMultiplier", "CollectibleFrequency", "collectible_frequency_multiplier",
           W("sliders.name.CollectibleFrequencyMultiplier", "0.1-10x Collectible Frequency"), 1,
           "yard collectibles come this many times as often"),
)
BY_ID = {slider.setting_id: slider for slider in SLIDERS}
BY_KEY = {slider.key: slider for slider in SLIDERS}
EVENT_FREQUENCY = BY_ID["EventFrequencyMultiplier"]
COLLECTIBLE_FREQUENCY = BY_ID["CollectibleFrequencyMultiplier"]


def collectible_migrated(values: dict, event_key: str, collectible_key: str) -> dict:
    """`values` (a saved settings group or a settings.ini [Sliders] section) with Collectible Frequency's number
    carried over from Event Frequency's when only the old single slider's number is there (a file written before
    the owner split "Event and Collectible Frequency" in two, 2026-12-03): nothing changes for that player. Keys are
    matched without regard to case, as settings.ini reads them."""
    folded = {str(key).casefold() for key in values}
    if collectible_key.casefold() in folded or event_key.casefold() not in folded:
        return values
    event = next(value for key, value in values.items() if str(key).casefold() == event_key.casefold())
    return {**values, collectible_key: event}

# Learning Skills Never Fails (the owner, 2026-12-03: its own row, the Virtual Villagers Fun Patcher's name; off by
# default and in Owner's Defaults; Select All Patches ticks it, as the Virtual Villagers Fun Patcher's Select All
# does). It wins over the Skill/Career Practice Success slider.
NEVER_FAILS_ID = "LearningSkillsNeverFails"

# The Difficulty presets (the owner, 2026-12-03: Easy / Normal / Hard, the Virtual Villagers games' three levels; the
# owner approved these numbers on 2026-12-03; the same as the Virtual Families 2 patcher's). Each
# sets all eleven sliders at once: a slider at its normal number (1x, or the game's own 10%) is unticked, any other is
# ticked. Normal is the normal game. Owner's Defaults is separate and unchanged.
PRESET_NAMES = (W("sliders.preset.easy", "Easy"),
           W("sliders.preset.normal", "Normal"), W("sliders.preset.hard", "Hard"))
PRESETS: dict[str, dict[str, int | float]] = {
    "Easy": {"PricesMultiplier": 0.5, "SicknessMultiplier": 0.5, "FoodEatenMultiplier": 0.5,
             "CareerProgressMultiplier": 2, "SalaryMultiplier": 2, "BankInterestRate": 11, "FoodGainMultiplier": 2,
             "AgeSpeedMultiplier": 1, "PracticeSuccessMultiplier": 2, "EventFrequencyMultiplier": 1,
             "CollectibleFrequencyMultiplier": 1},
    "Normal": {"PricesMultiplier": 1, "SicknessMultiplier": 1, "FoodEatenMultiplier": 1,
               "CareerProgressMultiplier": 1, "SalaryMultiplier": 1, "BankInterestRate": 10, "FoodGainMultiplier": 1,
               "AgeSpeedMultiplier": 1, "PracticeSuccessMultiplier": 1, "EventFrequencyMultiplier": 1,
               "CollectibleFrequencyMultiplier": 1},
    "Hard": {"PricesMultiplier": 2, "SicknessMultiplier": 2, "FoodEatenMultiplier": 2,
             "CareerProgressMultiplier": 0.5, "SalaryMultiplier": 0.5, "BankInterestRate": 5, "FoodGainMultiplier": 0.5,
             "AgeSpeedMultiplier": 1, "PracticeSuccessMultiplier": 0.5, "EventFrequencyMultiplier": 1,
             "CollectibleFrequencyMultiplier": 1},
}


def preset_numbers(name: str) -> dict[str, int | float]:
    """The eleven numbers a preset gives, by setting id (KeyError for an unknown preset)."""
    return dict(PRESETS[name])


def preset_ticks(name: str) -> set[str]:
    """The slider rows a preset ticks: those whose number is not the slider's normal one."""
    numbers = PRESETS[name]
    return {slider.setting_id for slider in SLIDERS if numbers[slider.setting_id] != slider.default}


def slider_text(slider: Slider, value) -> str:
    """The number settings.ini holds for `slider` at `value` ("2", "0.5"; the bank's rate "1")."""
    return multiplier_text(value)


def saved_value(slider: Slider, value):
    """A slider's number from a settings file, kept within its range; its default (1x, 10%) when missing or not a
    number."""
    clamped = slider.range.clamp(value)
    return slider.default if clamped is None else clamped


def ini_values(values: dict[str, object]) -> dict[str, str]:
    """settings.ini [Sliders]: every slider's number, from `values` (by key) or its default."""
    return {s.ini_key: slider_text(s, saved_value(s, values.get(s.key))) for s in SLIDERS}


def read_ini_values(section: dict[str, str]) -> dict[str, int | float]:
    """The numbers a settings.ini [Sliders] section holds, by key (missing or unreadable: the default). A section
    from before the split keeps its EventFrequency number for Collectible Frequency too."""
    section = collectible_migrated(section, EVENT_FREQUENCY.ini_key, COLLECTIBLE_FREQUENCY.ini_key)
    out = {}
    for s in SLIDERS:
        value = None
        for key, text in section.items():
            if key.casefold() == s.ini_key.casefold():
                value = parse_multiplier(text)
                break
        out[s.key] = saved_value(s, value)
    return out


# ------------------------------------------------------------------------------------------- the window's numbers
# The sliders' labels (the Virtual Villagers Fun Patcher, the owner 2026-11-17: "-10 to 10" is JUST THE LABEL -- 10
# is x 10, -10 the opposite, a tenth, the middle the normal game; nothing is truly negative). A multiplier of 1 or
# more is shown as itself ("2", "10"); below 1 as minus what it divides by ("-2" is half, "-10" a tenth). The number
# kept, saved and written for vf1fun.dll is the multiplier itself.
def multiplier_label(value) -> str:
    """A slider's label for a multiplier: "2" for x 2, "-2" for half, "1" the normal game."""
    if value >= 1:
        return multiplier_text(value)
    divisor = round(1 / value, 1)
    return "-" + (str(int(divisor)) if divisor == int(divisor) else f"{divisor:g}")


def value_label(slider: Slider, value) -> str:
    """What the slider's box shows: the multiplier's label, or the bank's rate with its percent sign."""
    return f"{multiplier_text(value)}%" if slider.percent else multiplier_label(value)


def plain_label(slider: Slider, value) -> str:
    """A number as the logs and guides write it: "2x", "0.5x", "1%"."""
    return multiplier_text(value) + ("%" if slider.percent else "x")


def typed_value(slider: Slider, text: str):
    """A slider's type-in box: what was typed as the number it stands for, kept within the slider's range, or None
    when nothing like a number was typed (the box then shows the slider's number again). For a multiplier the label
    is read back ("-2" is half; -1 to 0 is the middle, the normal game); the bank's rate is a whole percent."""
    value = parse_multiplier(text)
    if value is None:
        return None
    if not slider.percent:
        if value <= -1:
            value = 1 / -value
        elif value <= 0:
            value = 1
    return slider.range.clamp(value)


def slider_position(slider: Slider, value) -> int:
    """The track step nearest a number: logarithmic (0..SLIDER_STEPS) for a multiplier, the percent itself for the
    bank's rate."""
    numbers = slider.range
    low, high = numbers[0], numbers[-1]
    value = min(max(float(value), low), high)
    if slider.percent:
        return int(round(value))
    return round(math.log(value / low) / math.log(high / low) * SLIDER_STEPS)


def slider_value(slider: Slider, position):
    """The number at a track step, rounded to a tenth (to a whole percent for the bank's rate)."""
    numbers = slider.range
    if slider.percent:
        return numbers.clamp(round(float(position)))
    low, high = numbers[0], numbers[-1]
    position = min(max(float(position), 0.0), SLIDER_STEPS)
    raw = low * (high / low) ** (position / SLIDER_STEPS)
    return numbers.clamp(round(raw) if raw >= 10 else raw)


def track_ends(slider: Slider) -> tuple[int, int]:
    """The track's first and last step."""
    return (int(slider.range[0]), int(slider.range[-1])) if slider.percent else (0, SLIDER_STEPS)
