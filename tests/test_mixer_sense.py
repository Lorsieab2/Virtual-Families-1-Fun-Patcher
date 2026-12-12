"""The mixers' combos make sense (the owner, 2026-12-11: "just make the combos make sense"): every combination The
Family Trip, Milestone and Good News From School / Work can show is checked (tools/mixer_sense_check.py), the DLL
draws only lines that suit (more_events.inc MxSuits), and the table is never written with a bad one."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tools"))

import mixer_sense_check as sense  # noqa: E402
import vf1_more_events as me  # noqa: E402

NATIVE = ROOT / "native" / "vf1fun"


def _body(src: str, head: str) -> str:
    start = src.index(head)
    return src[start:src.index("\n}\n", start)]


def test_every_combination_makes_sense():
    counts = sense.assert_sense()
    assert set(counts) == {"M01", "M02", "M03"} and all(n > 100 for n in counts.values())
    assert sense.pool_problems() == []


def test_the_checker_finds_what_was_wrong_before():
    # the picks as they were before 2026-12-11 (only the place and the person's age matched): the checker must
    # find the old mismatches, or it checks nothing
    _, bad = sense.check(tagged=False)
    text = " ".join({p for _, ps in bad for p in ps})
    for words in ("a long weekend at", "is a day out", "nobody drives home", "nowhere to stay", "no sand or dirt",
                  "runs into the closing", "than on the shelf", "nothing to show", "once couldn't do",
                  "growing up too fast", "the manager's to tell"):
        assert words in text, words


@pytest.mark.parametrize("text, place, mixer, age, wrong", [
    ("The Family Trip\n\nThe Lees just got back from a long weekend at a cruise. x", "a cruise", "M01", 30, True),
    ("Back From Vacation\n\nx", "the zoo", "M01", 30, True),
    ("Home Again\n\nx (Name) fell asleep in the car on the way home, smiling.", "a cruise", "M01", 30, True),
    ("Home Again\n\nThe Lees are home from a cruise, and everyone has a story to tell.", "a cruise", "M01", 30,
     False),
])
def test_a_trip_rule_catches_its_words(text, place, mixer, age, wrong):
    p = next(x for x in me.TRIP_PLACES if x.name == place)
    c = me.Combo(mixer, age, True, (("place", p),), text)
    assert bool(sense.problems(c)) == wrong


def test_every_pool_line_is_light_and_no_dispute():
    for line in me.mixer_lines():
        assert not sense.SEVERE.search(line), line          # R4
        assert not sense.DISPUTE.search(line), line         # R5


def test_the_tags_are_the_table_bits():
    assert len(me.MX_TAGS) <= 32
    assert me.tag_mask(()) == 0 and me.tag_mask(("overnight", "at")) == 0x5
    with pytest.raises(ValueError):
        me.tag_mask(("no such tag",))
    for x in me.TRIP_PLACES:
        assert set(x.tags) <= set(me.MX_TAGS), x.name
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    # each line's tags close its row; each place's after its souvenir
    assert re.search(r'got back from a long weekend at \{DESTINATION\}\."\), -1, -1, 0x00000000u, 0, 0x5u \}', inc)
    assert re.search(r'L"- everyone at the office"\), -1, -1, 0x00000000u, 2, 0x800u \}', inc)
    cruise = me.tag_mask(next(p for p in me.TRIP_PLACES if p.name == "a cruise").tags)
    assert f'TR_N(L"photo with the captain, who was very patient"), 0x{cruise:X}u }},' in inc


def test_the_dll_draws_only_lines_that_suit():
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "struct MxLine { const wchar_t *text; int ageLow, ageHigh; unsigned filters; int flags; unsigned tags; };" \
        in src
    assert "static bool MxSuits(const MxLine &l, unsigned has) { return (l.tags & ~has) == 0; }" in src
    pick = _body(src, "static int MxPick(")
    assert "MxFits(pool[i], person) && MxSuits(pool[i], has)" in pick and "MxPick(pool, n, -1, has)" in pick
    closing = _body(src, "static const MxLine &MxClosing(")
    # a bittersweet closing only when one suits; else a NICE one, never the pool's first line regardless
    assert "MxPick(bitter, bitterCount, person, has) : -1;" in closing and "if (k >= 0) return bitter[k];" in closing
    assert "bitter[k < 0 ? 0 : k]" not in closing
    trip = _body(src, "static int MxTrip(")
    assert "MxPick(gMxTripTitles, MX_LEN(gMxTripTitles), -1, pl.tags)" in trip
    milestone = _body(src, "static bool MxMilestone(")
    assert "unsigned has = gMxMsLines[line].tags;" in milestone
    assert "MxPick(gMxMsReactions, MX_LEN(gMxMsReactions), -1, has)" in milestone
    news = _body(src, "static bool MxNews(")
    assert "MxPickSignature(news.flags & MX_FLAG_WORK, news.tags)" in news
    assert "MxSuits(gMxNewsSignatures[i], has)" in _body(src, "static int MxPickSignature(")


def test_the_python_picks_are_the_dlls():
    # a few combinations the old picks made and the new ones never do
    texts = [c.text for c in me.mixer_combos()]
    assert not any("long weekend at a cruise" in t or "trip to a road trip" in t for t in texts)
    assert not any("got a raise" in t and "everyone at the office" in t for t in texts)
    assert any("are home from a cruise" in t for t in texts)
    # an adult's milestone never closes bittersweet; a child's can
    adult = [c for c in me.mixer_combos() if c.mixer == "M02" and c.age >= 19]
    assert adult and not any(dict(c.parts)["closing"] in me.MILESTONE_CLOSINGS_BITTERSWEET for c in adult)
    assert any(dict(c.parts)["closing"] in me.MILESTONE_CLOSINGS_BITTERSWEET for c in me.mixer_combos()
               if c.mixer == "M02" and c.age < 19)


def test_the_table_is_never_written_with_a_bad_combo(monkeypatch):
    import gen_more_events
    bad = me.Line("The photos are on the fridge, and the {SOUVENIR} is on the shelf.")   # its "shelf" tag dropped
    monkeypatch.setattr(me, "TRIP_CLOSINGS_NICE", (me.TRIP_CLOSINGS_NICE[0], bad, me.TRIP_CLOSINGS_NICE[2]))
    with pytest.raises(SystemExit, match="do not make sense"):
        gen_more_events.render()


def test_the_mixers_keep_their_indexes():
    # the mixers come after the written events, so saved picks (Event Mail) and logs keep reading
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert "MX_COUNT = 3, MX_TRIP = 0, MX_MILESTONE = 1, MX_NEWS = 2" in inc
    assert [m.title for m in me.MIXERS] == ["The Family Trip", "Milestone", "Good News From School / Work"]
