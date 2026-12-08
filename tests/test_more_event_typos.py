"""Every added event's words are free of the typos the owner found (2026-12-08: "please fix typos in added events"):
a result that starts lowercase, two spaces in a row, a space before a stop or comma, an unbalanced quote, a curly
or stray apostrophe, a doubled word, a sentence run into the next, and British spellings (American is the default).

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
                     r"maths|theatre|centre|grey)\b")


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
    if re.search("[â€˜â€™â€œâ€`]", words) or re.search(r"(^|\s)'(\s|$)", words):
        found.append("a curly or stray apostrophe or quote")
    if re.search(r"(?i)\b([a-z]+) \1\b", words):
        found.append("a doubled word")
    if re.search(r"[a-z][.!?][A-Z]", words):
        found.append("no space after a sentence")
    if BRITISH.search(words):
        found.append(f"a British spelling ({BRITISH.search(words).group(0)})")
    return found


def test_the_scan_finds_each_kind_of_typo():
    assert problems("result", "straight A's!") == ["a result starts lowercase"]
    assert problems("text", "Last year  somebody") == ["two spaces in a row"]
    assert problems("text", "Hello , there") == ["a space before a stop or comma"]
    assert problems("text", 'She said "hi.') == ["an unbalanced quote"]
    assert problems("text", "Itâ€™s here") == ["a curly or stray apostrophe or quote"]
    assert problems("text", "the the cat") == ["a doubled word"]
    assert problems("text", "Done.Next") == ["no space after a sentence"]
    assert problems("text", "a big jump in maths") == ["a British spelling (maths)"]
    assert problems("text", "her favourite colour") == ["a British spelling (favourite)"]
    assert problems("text", "The colors are bright. \"Yes,\" (Name) said.") == []
    assert problems("result", "(no effect)") == []


def test_no_added_event_has_a_typo():
    bad = [(kind, where, p, words[:80]) for kind, where, words in texts() for p in problems(kind, words)]
    assert not bad, bad[:10]
    assert len(texts()) > 300                    # every event, choice, result and mixer line was read
