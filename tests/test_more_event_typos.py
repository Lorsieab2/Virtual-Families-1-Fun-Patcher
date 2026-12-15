"""Every added event's words are free of the typos the owner found (2026-12-08: "please fix typos in added events"):
a result that starts lowercase, two spaces in a row, a space before a stop or comma, an unbalanced quote, a curly
or stray apostrophe, a doubled word, a sentence run into the next, and British spellings (American is the default).

The shared text rules too (owner items #10 and #27, the family-friendly event packs): no "villag" in any event's words
(a family game: only the patch name "Villager Upgrades" may say it), none of the Virtual Villagers patcher's own words
the packs' stories come from ("sprite", "where supported", a tribe, Isola, a Heathen, a lavastone, a totem), titles
and answers in Title Case, no unkind word about who someone is, and romance only for grown-ups (an event whose words
are about a crush, dating or romance casts adults only, unless it is a child's question about it, listed below).

It reads the More Events list (patcher/vf1_more_events.py: every event's title, note, text, choices and results, and the
mixers' lines), so a new event or line is checked as soon as it is written. Virtual Families 2's patcher holds the
same text and the same test (tests/test_vf2_event_typos.py there).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))

import vf1_more_events as me  # noqa: E402

BRITISH = re.compile(r"(?i)\b(colour\w*|favourite\w*|honour\w*|neighbour\w*|armour\w*|labelled|signalled|"
                     r"snorkell\w*|travell\w*|cancell\w*|practis(e|ed|es|ing)|(real|organ|recogn|apolog)is(e|ed|es|ing)|"
                     r"maths|theatre|centre|grey|behaviour\w*|jeweller\w*|programme\w*|pyjama\w*|mums?|mummy|cosy|"
                     r"defence|licence|analys(e|ed|es|ing)|catalogue\w*|tyres?|aeroplanes?|whilst|amongst|learnt|"
                     r"spelt|dreamt|storeys?|kerb|napp(y|ies))\b")
# "villag" (a village, a villager): only the patch name "Villager Upgrades" may say it
VILLAG = re.compile(r"(?i)villag")
# the Virtual Villagers patcher's own words (its meta words and its island's places and peoples)
VV_WORDS = re.compile(r"(?i)\b(sprites?|where supported|if supported|tribes?|tribal|isola(ns?)?|heathens?|"
                      r"lavastones?|totems?)\b")
# unkind words about who someone is: every reaction in the packs is kind, or awkward but trying
UNKIND = re.compile(r"(?i)\b(disown\w*|freaks?|freakish|weirdos?|not normal|abnormal|unnatural|sinful|shameful|"
                    r"disgust\w*|slurs?)\b")
# romance: only grown-ups have it (never a teen or a child, never a minor with an adult)
ROMANCE = re.compile(r"(?i)\b(crush(es)?|romance|romantic\w*|courting|sweethearts?|dating|in love|kiss\w*|flirt\w*)\b")
ROMANCE_ANY_AGE = {"P40"}               # the events where a child only asks about it: Why Do People Fall in Love?
SMALL_WORDS = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "at", "for", "but", "by", "with", "from", "as",
               "into", "up", "off", "out"}


def texts() -> list[tuple[str, str, str]]:
    """(kind, where, words) for every text an added event can show."""
    out = []
    for ev in me.all_events():
        out.append(("title", ev.title, ev.title))
        if getattr(ev, "note", None):
            out.append(("note", ev.title, ev.note))
        for page in ev.pages:
            out.append(("text", ev.title, page.text))
            for choice in page.choices:
                out.append(("label", ev.title, choice.label))
                for outcome in choice.outcomes:
                    out.append(("result", ev.title, outcome.result))
    out += [("mixer", "a mixer line", line) for line in me.mixer_lines()]
    out += [("mixer", name, getattr(me, name)) for name in ("TRIP_OFFER", "TRIP_GO", "TRIP_NOT_NOW", "NEWS_EMAIL")]
    return [t for t in out if t[2]]


def problems(kind: str, words: str) -> list[str]:
    found = []
    if kind == "result" and words[0].islower():
        found.append("a result starts lowercase")
    if any("  " in line for line in words.split("\n")):
        found.append("two spaces in a row")
    if re.search(r" [,.;:!?)]", words):
        found.append("a space before a stop or comma")
    if words.count('"') % 2:
        found.append("an unbalanced quote")
    if re.search("[‘’“”`]", words) or re.search(r"(^|\s)'(\s|$)", words):
        found.append("a curly or stray apostrophe or quote")
    if re.search(r"(?i)\b([a-z]+) \1\b", words):
        found.append("a doubled word")
    if re.search(r"[a-z][.!?][A-Z]", words):
        found.append("no space after a sentence")
    if BRITISH.search(words):
        found.append(f"a British spelling ({BRITISH.search(words).group(0)})")
    if VILLAG.search(words.replace("Villager Upgrades", "")):
        found.append("says villag")
    if VV_WORDS.search(words):
        found.append(f"a Virtual Villagers word ({VV_WORDS.search(words).group(0)})")
    if UNKIND.search(words):
        found.append(f"an unkind word ({UNKIND.search(words).group(0)})")
    if kind in ("title", "label"):
        lower = [w for i, w in enumerate(words.split())
                 if w[:1].isalpha() and w[:1].islower() and (i == 0 or w.lower() not in SMALL_WORDS)]
        if lower:
            found.append(f"not in Title Case ({lower[0]})")
    return found


def test_the_scan_finds_each_kind_of_typo():
    assert problems("result", "straight A's!") == ["a result starts lowercase"]
    assert problems("text", "Last year  somebody") == ["two spaces in a row"]
    assert problems("text", "Hello , there") == ["a space before a stop or comma"]
    assert problems("text", 'She said "hi.') == ["an unbalanced quote"]
    assert problems("text", "It’s here") == ["a curly or stray apostrophe or quote"]
    assert problems("text", "the the cat") == ["a doubled word"]
    assert problems("text", "Done.Next") == ["no space after a sentence"]
    assert problems("text", "a big jump in maths") == ["a British spelling (maths)"]
    assert problems("text", "her favourite colour") == ["a British spelling (favourite)"]
    assert problems("text", "good behaviour") == ["a British spelling (behaviour)"]
    assert problems("text", "The colors are bright. \"Yes,\" (Name) said.") == []
    assert problems("result", "(no effect)") == []


def test_the_scan_finds_each_broken_text_rule():
    assert problems("text", "The whole village came.") == ["says villag"]
    assert problems("text", "A Villager smiles.") == ["says villag"]
    assert problems("text", "Bought with Villager Upgrades.") == []
    assert problems("label", "Try the Other Body Sprite") == ["a Virtual Villagers word (Sprite)"]
    assert problems("text", "a new look, where supported") == ["a Virtual Villagers word (where supported)"]
    assert problems("text", "the tribe gathers on Isola") == ["a Virtual Villagers word (tribe)"]
    assert problems("text", "back home on Isola") == ["a Virtual Villagers word (Isola)"]
    assert problems("text", "feeling isolated") == []
    assert problems("text", "They call it unnatural.") == ["an unkind word (unnatural)"]
    assert problems("label", "Tell the friend") == ["not in Title Case (friend)"]
    assert problems("title", "the Name That Fits") == ["not in Title Case (the)"]
    assert problems("label", "Ask What Would Help") == [] and problems("title", "A Name From the Family Tree") == []
    assert problems("text", "Tell the friend") == []          # only titles and answers are in Title Case


def test_no_added_event_has_a_typo():
    bad = [(kind, where, p, words[:80]) for kind, where, words in texts() for p in problems(kind, words)]
    assert not bad, bad[:10]
    assert len(texts()) > 300                    # every event, choice, result and mixer line was read


def _words(ev) -> str:
    page = ev.pages[0]
    return "\n".join([ev.title, page.text] + [c.label for c in page.choices]
                     + [o.result for c in page.choices for o in c.outcomes])


def test_romance_is_only_for_grown_ups():
    adult = me.age_bounds("adult")[0]
    bad = [ev.more.id for ev in me.all_events() if ROMANCE.search(_words(ev))
           and ev.more.id not in ROMANCE_ANY_AGE and (me.age_bounds(ev.more.who)[0] or 0) < adult]
    assert not bad, bad
    assert ROMANCE.search("a crush on a close friend") and not ROMANCE.search("a crushed can")
    known = {ev.more.id for ev in me.all_events()}
    assert ROMANCE_ANY_AGE <= known, ROMANCE_ANY_AGE - known
