"""Check that every combination of the three More Events mixers makes sense (the owner, 2026-12-11: "just make the
combos make sense"), as the Virtual Villagers patcher's scripts/mixer_sense_check.py does for its mixers.

The mixers (patcher/vf1_more_events.py, Part B) put The Family Trip, Milestone and Good News From School / Work
together from pools of lines. Each line is tagged with what it takes for granted (MX_TAGS), and the DLL draws only
lines that suit the place, the milestone or the news (more_events.inc MxSuits). This walks EVERY combination those
picks can make (vf1_more_events.mixer_combos) and judges each one's words by the rules below, which are written
separately from the tags, so a wrong tag is caught by its words. One bad combination stops the build:
tools/gen_more_events.py calls assert_sense() before it writes more_events_data.inc.

    python tools/mixer_sense_check.py           # check; print the counts and 10 samples per mixer

The Virtual Villagers rules, as they apply here:
  R1  the cast fits: every line that names the person fits their age (and work news needs a job);
  R2  the buttons fit: only The Family Trip has buttons, "Go on the Trip ($price)" and "Maybe Next Year", always
      for the place offered and at its own price;
  R3  the endings fit: the trip's story (only after Go on the Trip) and every closing, reaction and signature suit
      the place, the milestone or the news (the rules below);
  R4  severity: every mixer is light, so no line has an injury, a death or a disappearance;
  R5  a "disagree" line: none (no mixer is a dispute);
  R6  shuffled choices: none (the trip's two buttons keep their order; the two activities' order changes nothing);
  R7  every place, milestone and piece of news keeps a title, an opening, a reaction or signature and a NICE
      closing that suit it, for every age it can be drawn for; and every tagged line suits something;
  R8  the "talks it over" opening: no mixer has two people at odds, so it does not apply.
"""
from __future__ import annotations

import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))

import vf1_more_events as me  # noqa: E402

# ---- the rules, by the words (written apart from the tags)
# Day outings: their activities fill one day, so no long weekend, suitcases, last night or postcards.
DAY_OUTINGS = {"a water park", "an amusement park", "the zoo", "the aquarium"}
# Reached by plane or by ship: nobody falls asleep in the car on the way home.
NOT_BY_CAR = {"a tropical island", "a cruise"}
# Always on the move: nowhere to wish they could stay forever.
NO_STAY = {"a road trip", "a castle tour"}
# Sand or dirt to bring home in their shoes.
SANDY = {"a tropical island", "the beach", "a national park", "Grandma and Grandpa's farm", "the desert canyon"}
# Milestones nobody shows others how to do three times, and ones nobody "couldn't do at all" as a little one.
NOT_SHOWN = re.compile(r"job interview|marathon|puzzle|poem")
NOT_LEARNED = re.compile(r"job interview|marathon|puzzle")

SEVERE = re.compile(r"(?i)\b(die[sd]?|dying|dead|death|injur\w*|hurt\w*|hospital\w*|funeral|disappear\w*|vanish\w*|"
                    r"bleed\w*|blood|ambulance|broken (arm|leg|bone)|drown\w*)\b")
DISPUTE = re.compile(r"(?i)\b(disagree\w*|argu(e|es|ed|ing|ment))\b")


def _place(c: me.Combo):
    return next((x for role, x in c.parts if role == "place"), None)


def _part(c: me.Combo, role: str):
    return next((x for r, x in c.parts if r == role), None)


def problems(c: me.Combo) -> list[str]:
    """What is wrong with one combination (empty: it makes sense)."""
    out = []
    text = c.text
    adult = me.age_bounds("adult")[0]
    teen = me.age_bounds("teen")[0]
    # R1: every line that has a Who fits the person; work news only for an adult with a job
    for role, x in c.parts:
        if isinstance(x, me.Line) and not me.fits(x, c.age, c.job):
            out.append(f"R1: the {role} needs {x.who}, the person is {c.age:g}")
    if c.mixer == "M01":
        name = _place(c).name
        if re.search(r"a long weekend at [^.]*\b(trip|tour|cruise|city)\.", text):
            out.append("R3: \"a long weekend at\" a trip, a tour, a cruise or the city")
        if re.search(r"trip to [^.]*\b(trip|tour|cruise)\.", text):
            out.append("R3: \"the family's trip to\" a trip, a tour or a cruise")
        if name in DAY_OUTINGS and re.search(r"long weekend|suitcases|On the last night|Back From Vacation|"
                                             r"Postcards From", text):
            out.append(f"R3: {name} is a day out, not an overnight trip")
        if name in NOT_BY_CAR and "in the car on the way home" in text:
            out.append(f"R3: nobody drives home from {name}")
        if name in NO_STAY and "stay forever" in text:
            out.append(f"R3: {name} keeps moving; there is nowhere to stay forever")
        if name not in SANDY and "home in their shoes" in text:
            out.append(f"R3: {name} has no sand or dirt to bring home in their shoes")
        if re.search(r", (which|who) [^.]* (is on the shelf|will have to do)", text):
            out.append("R3: the souvenir's own \", which ...\" runs into the closing")
        if re.search(r"(for the windowsill|its own chair|now lives on|backpack|fridge magnet)[^.]* is on the shelf",
                     text):
            out.append("R3: the souvenir is somewhere else than on the shelf")
        if re.search(r"fridge magnet from every town[^.]* will have to do", text):
            out.append("R3: a magnet from every town is many magnets")
    elif c.mixer == "M02":
        milestone = _part(c, "milestone").text
        if "show everyone how" in text and NOT_SHOWN.search(milestone):
            out.append("R3: nothing to show everyone how to do")
        if "couldn't do it at all" in text and NOT_LEARNED.search(milestone):
            out.append("R3: not something the person once couldn't do at all")
        if "growing up" in text and c.age >= adult:
            out.append("R3: an adult is not growing up too fast")
    else:
        news, sign = _part(c, "news"), _part(c, "signature").text
        work = bool(news.flag & me.MX_FLAG_WORK)
        school_sign = bool(re.search(r"teacher|Principal", sign))
        if work == school_sign:
            out.append("R3: work news signed by the school, or school news by the office")
        if "got a raise" in text and "everyone at the office" in text:
            out.append("R3: a raise is the manager's to tell, not the whole office's")
        if "gold star" in text and c.age >= teen:
            out.append("R1: a gold star is a child's, not a teen's")
        if work and (c.age < adult or not c.job):
            out.append("R1: work news for someone without a job")
    return out


def pool_problems() -> list[str]:
    """R4, R5 and R7 over the pools themselves."""
    out = []
    for line in me.mixer_lines():
        if SEVERE.search(line):
            out.append(f"R4: a light mixer line is not light: {line!r}")
        if DISPUTE.search(line):
            out.append(f"R5: a mixer line is a dispute: {line!r}")
    adult = me.age_bounds("adult")[0]
    for age in me.mixer_ages():
        for job in ((True, False) if age >= adult else (False,)):
            for p in me.TRIP_PLACES:
                if not me.fits(p.funny, age, job):
                    continue
                for role, pool, person in (("title", me.TRIP_TITLES, False), ("opening", me.TRIP_OPENINGS, True),
                                           ("closing", me.TRIP_CLOSINGS_NICE, True)):
                    if not me._pick(pool, age, job, p.tags, person):
                        out.append(f"R7: {p.name} has no {role} for someone of {age:g}")
                if len(p.activities) < me.TRIP_ACTIVITIES_PICKED:
                    out.append(f"R7: {p.name} has fewer than {me.TRIP_ACTIVITIES_PICKED} activities")
            for line in me._pick(me.MILESTONE_LINES, age, job, None):
                for role, pool in (("opening", me.MILESTONE_OPENINGS), ("reaction", me.MILESTONE_REACTIONS),
                                   ("closing", me.MILESTONE_CLOSINGS_NICE)):
                    if not me._pick(pool, age, job, line.tags, role == "closing"):   # only a closing names them
                        out.append(f"R7: {line.text!r} has no {role} for someone of {age:g}")
            for news in me._pick(me.NEWS_LINES, age, job, None):
                if not [s for s in me.NEWS_SIGNATURES if (s.flag & me.MX_FLAG_WORK) == (news.flag & me.MX_FLAG_WORK)
                        and me.suits(s, news.tags)]:
                    out.append(f"R7: {news.text!r} has no signature")
    # every tagged line suits some place, milestone or news (else it can never be drawn: repair it or drop it)
    contexts = [p.tags for p in me.TRIP_PLACES] + [x.tags for x in me.MILESTONE_LINES + me.NEWS_LINES]
    dependent = (me.TRIP_TITLES + me.TRIP_OPENINGS + me.TRIP_CLOSINGS_NICE + me.TRIP_CLOSINGS_BITTERSWEET
                 + me.MILESTONE_OPENINGS + me.MILESTONE_REACTIONS + me.MILESTONE_CLOSINGS_NICE
                 + me.MILESTONE_CLOSINGS_BITTERSWEET + me.NEWS_SUBJECTS + me.NEWS_SIGNATURES)
    for x in dependent:
        if not any(me.suits(x, has) for has in contexts):
            out.append(f"R7: {me._texts([x])[0]!r} suits nothing, so it is never drawn")
    for x in me.TRIP_PLACES:
        if set(x.tags) - set(me.MX_TAGS):
            out.append(f"{x.name}: unknown tags {set(x.tags) - set(me.MX_TAGS)}")
    return out


def check(game: str = me.GAME, tagged: bool = True) -> tuple[dict[str, int], list[tuple[me.Combo, list[str]]]]:
    """Every combination: the count per mixer, and each bad one with what is wrong."""
    counts: dict[str, int] = {}
    bad = []
    for c in me.mixer_combos(game, tagged):
        counts[c.mixer] = counts.get(c.mixer, 0) + 1
        found = problems(c)
        if found:
            bad.append((c, found))
    return counts, bad


def assert_sense(game: str = me.GAME) -> dict[str, int]:
    """Stop (SystemExit) on any combination or pool that does not make sense; the counts when all do."""
    counts, bad = check(game)
    pools = pool_problems()
    if bad or pools:
        lines = pools + [f"{c.mixer} (age {c.age:g}): {'; '.join(found)}\n    {c.text!r}" for c, found in bad[:20]]
        raise SystemExit(f"mixer_sense_check: {len(bad)} combinations and {len(pools)} pool problems do not make "
                         f"sense:\n" + "\n".join(lines))
    return counts


SAMPLE_NAMES = {"(Name)": "Sam", "(Family)": "Lee", "(he/she)": "he", "(He/She)": "He", "(his/her)": "his",
                "(His/Her)": "His", "(him/her)": "him", "(Him/Her)": "Him", "(himself/herself)": "himself"}


def sample_text(c: me.Combo) -> str:
    text = c.text
    for draft, word in SAMPLE_NAMES.items():
        text = text.replace(draft, word)
    return text


def samples(game: str = me.GAME, per_mixer: int = 10, seed: int = 2026_12_11, tagged: bool = True) -> dict:
    """`per_mixer` combinations of each mixer, drawn at random (always the same ones for the seed)."""
    by: dict[str, list] = {}
    for c in me.mixer_combos(game, tagged):
        by.setdefault(c.mixer, []).append(c)
    rng = random.Random(seed)
    return {m: rng.sample(cs, min(per_mixer, len(cs))) for m, cs in sorted(by.items())}


def main() -> int:
    try:
        counts = assert_sense()
    except SystemExit as e:
        print(e)
        return 1
    _, before = check(tagged=False)
    print(f"Every combination makes sense: {counts} (untagged, as before 2026-12-11: {len(before)} would not).")
    for m, cs in samples().items():
        print(f"\n== {m}")
        for c in cs:
            print(f"- (age {c.age:g}) " + sample_text(c).replace("\n\n", " / "))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
