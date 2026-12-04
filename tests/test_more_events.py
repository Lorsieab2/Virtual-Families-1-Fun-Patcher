"""More Events (patcher/vf1_more_events.py, native/vf1fun/more_events.inc): the owner's approved events, built through
Custom Events' parser, filters and structures, and the natural-event rule."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tools"))

import gen_more_events  # noqa: E402
import vf1_custom_events as ce  # noqa: E402
import vf1_more_events as me  # noqa: E402

NATIVE = ROOT / "native" / "vf1fun"


def test_every_event_parses_and_vf1_builds_65():
    events = me.all_events()
    assert len(events) == 67                                 # the approved 40 and More Events 2's 27 (Part A)
    assert [ev.problems for ev in events if ev.problems] == []
    vf1 = me.events_for("VF1")
    assert len(vf1) == 65
    assert sum(ev.more.kind == "email" for ev in vf1) == 28
    assert {ev.more.id for ev in events} - {ev.more.id for ev in vf1} == {"P16", "P17"}   # Virtual Families 2 only
    assert len({ev.title for ev in events}) == 67
    assert len({ev.more.id for ev in events}) == 67


def test_more_events_2_part_a_is_the_draft():
    # The owner's answer of 2026-12-03: keep all 27 (19 Popups, 8 Emails), ids E21..E28 and P21..P39, both games.
    two = [ev for ev in me.all_events() if int(ev.more.id[1:]) >= (21 if ev.more.id[0] == "E" else 21)]
    assert sorted(ev.more.id for ev in two) == [f"E{i}" for i in range(21, 29)] + [f"P{i}" for i in range(21, 40)]
    assert all(ev.more.games == ("VF1", "VF2") for ev in two)
    by_id = {ev.more.id: ev for ev in two}
    assert by_id["P23"].more.needs == ("night",) and by_id["P21"].more.needs == ("two people",)
    assert by_id["E23"].more.who == "child or teen" and by_id["P27"].more.who == "child 5 to 10"
    assert [x.kind for x in by_id["P38"].pages[0].choices[0].outcomes[1].effects] == ["promote", "happiness"]
    assert by_id["E27"].pages[0].choices[1].outcomes[0].result == me.NO_EFFECT
    assert not any("bittersweet" in ev.title for ev in two)   # the draft's "(bittersweet)" notes are not titles


def test_the_generated_table_is_fresh():
    # line ends follow the checkout (core.autocrlf), so compare the text, not the bytes
    assert (NATIVE / "more_events_data.inc").read_bytes().replace(b"\r\n", b"\n") == \
        gen_more_events.render().replace(b"\r\n", b"\n"), \
        "run python tools/gen_more_events.py"


def test_the_table_holds_the_share_and_count():
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert "ME_COUNT = 65, ME_REPLACE_LOW = 30, ME_REPLACE_HIGH = 50" in inc
    assert "MX_COUNT = 3, MX_TRIP = 0, MX_MILESTONE = 1, MX_NEWS = 2, MX_TRIP_PLACES = 16" in inc
    assert (me.REPLACE_PERCENT_LOW, me.REPLACE_PERCENT_HIGH) == (30, 50)


def test_every_draft_name_is_a_placeholder_and_every_text_is_marked():
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    for draft in me.PLACEHOLDERS:
        assert draft not in inc
    tokens = set(re.findall(r"\{[A-Za-z]+\}", inc)) - {"{ 1, 2 }"}
    assert tokens <= set(me.PLACEHOLDERS.values()) | {"{DESTINATION}", "{SOUVENIR}"}
    strings = json.loads((ROOT / "data" / "vf1_patch_strings.json").read_text(encoding="utf-8"))["strings"]
    english = {s["english"] for s in strings}
    for ev in me.events_for("VF1"):
        assert ev.title in english
        assert me.with_placeholders(ev.pages[0].text) in english
        for c in ev.pages[0].choices:
            assert not c.label or me.with_placeholders(c.label) in english


# ---------------------------------------------------------------- More Events 2's mixers (Part B)
def _english() -> set[str]:
    strings = json.loads((ROOT / "data" / "vf1_patch_strings.json").read_text(encoding="utf-8"))["strings"]
    return {s["english"] for s in strings}


def test_every_mixer_line_is_in_the_patch_strings():
    english = _english()
    lines = me.mixer_lines()
    assert len(lines) == 4 + 4 + 16 * 6 + 1 + 6 + 8 + 3 + 3 + 4 + 3 + 10 + 4 + 3   # every pool, every place
    missing = [t for t in lines if me.with_placeholders(t) not in english]
    assert missing == []
    for glue in (me.TRIP_OFFER, me.TRIP_GO, me.TRIP_NOT_NOW, me.NEWS_EMAIL, me.NO_EFFECT):
        assert glue in english, glue
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8")
    for glue in (me.TRIP_OFFER, me.TRIP_GO, me.TRIP_NOT_NOW):   # the code's own words are the Python's
        assert glue in src, glue
    assert 'TR(L"Subject: %ls\\n\\n{name} %ls.\\n\\n%ls")' in src
    # the printf templates are listed as formats, so a translation's plain '%' is escaped (Codex on #135)
    strings = json.loads((ROOT / "data" / "vf1_patch_strings.json").read_text(encoding="utf-8"))["strings"]
    fmt = {s["english"]: s["format"] for s in strings}
    for form in (me.TRIP_OFFER, me.TRIP_GO, me.NEWS_EMAIL):
        assert fmt[form] is True, form


def test_the_trip_costs_are_the_owners_table():
    for p in me.TRIP_PLACES:       # the owner's TRIP COST table (2026-12-03)
        assert not p.souvenir.startswith(("a ", "the "))   # the closing's own "the {SOUVENIR}" takes its place
        assert p.cost in (100, 150, 200, 250, 300, 350, 400, 500)
    costs = {p.name: p.cost for p in me.TRIP_PLACES}
    assert costs["the zoo"] == 100 and costs["a tropical island"] == 500 and costs["a cruise"] == 500
    assert costs["the big city"] == 300 and costs["a castle tour"] == 350 and costs["a mountain ski resort"] == 400
    assert sorted(costs.values()) == [100] * 4 + [150] * 3 + [200] * 3 + [250, 300, 350, 400, 500, 500]


def test_the_trip_is_offered_only_where_the_family_can_pay():
    assert me.trip_places_offered(99) == []                  # nothing affordable: the trip cannot happen now
    cheap = me.trip_places_offered(100)
    assert sorted(p.name for p in cheap) == sorted(["the zoo", "the aquarium", "a camping trip",
                                                   "Grandma and Grandpa's farm"])
    assert len(me.trip_places_offered(250)) == 11 and len(me.trip_places_offered(500)) == 16
    # the Content Filters leave every place at least two activities (the lake cabin's fishing carries F25)
    assert len(me.trip_places_offered(500, {"F25"})) == 16
    lake = next(p for p in me.TRIP_PLACES if p.name == "a lake cabin")
    assert len(me.lines_kept(lake.activities, {"F25"})) == 2
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    open_ = _body(src, "static bool MxPlaceOpen(")
    assert "(float)pl.cost > CurrentMoney() - (float)gMeHeld" in open_ and "kept >= MX_TRIP_PICKED" in open_
    assert "gEveryEventOn" not in open_                       # Every Random Event Can Happen never skips the price
    person = _body(src, "static int MxPickPerson(int m) {")
    assert person.index("MxPlaceOpen(p)") < person.index("return -1;")
    picked = _body(src, "static void MePlayPicked(")
    assert picked.index("gMeHeld = cost;") < picked.index("MePickPerson(k)") < picked.index("gMeHeld = 0;")
    trip = _body(src, "static int MxTrip(")
    assert trip.index("MxTripOffer(place, person) != 0") < trip.index("CE_MONEY, -pl.cost, -pl.cost")
    assert 'TR_N(L"(no effect)")' in trip                     # Maybe Next Year: (no effect)
    assert "MX_TRIP_HAPPINESS, 0, CE_TARGET_EVERYONE" in trip and "MX_TRIP_ENERGY, 0, CE_TARGET_EVERYONE" in trip
    assert "MX_TRIP_HAPPINESS = 20, MX_TRIP_ENERGY = -10" in (NATIVE / "more_events_data.inc").read_text("utf-8")


def test_milestone_and_good_news_pick_a_line_that_fits_the_person():
    def fitting(pool, years):
        return [x.text for x in pool if me.fits(x, years)]
    assert fitting(me.MILESTONE_LINES, 3) == []               # a toddler: no milestone, so never its person
    assert fitting(me.MILESTONE_LINES, 5) == ["tied (his/her) shoes all by (himself/herself)",
                                              "read a whole chapter book out loud",
                                              "learned to swim without the floaties"]
    assert len(fitting(me.MILESTONE_LINES, 12)) == 2         # 5+ and 6+
    assert fitting(me.MILESTONE_LINES, 15) == ["got (his/her) first job interview",
                                               "cooked the whole family dinner, start to finish"]
    assert len(fitting(me.MILESTONE_LINES, 30)) == 2
    assert all(not x.flag & me.MX_FLAG_WORK for x in me.NEWS_LINES if me.fits(x, 10))
    assert all(x.flag & me.MX_FLAG_WORK for x in me.NEWS_LINES if me.fits(x, 30))
    assert [x.text for x in me.NEWS_LINES if x.flag & me.MX_FLAG_RAISE] == ["got a raise"]
    assert me.PROMOTE_ONE_IN == 5 and me.BITTERSWEET_ONE_IN == 4
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    fits = _body(src, "static bool MxFits(")
    assert "l.filters & gContentFilters" in fits and "MeAge(person)" in fits
    assert "MxPick(gMxMsLines, MX_LEN(gMxMsLines), person)" in _body(src, "static bool MxMilestone(")
    news = _body(src, "static bool MxNews(")
    assert "MxPick(gMxNewsLines, MX_LEN(gMxNewsLines), person)" in news
    assert "(news.flags & MX_FLAG_RAISE) && CeRandom(MX_PROMOTE_ONE_IN) == 0" in news
    assert "MX_WORK_MONEY_LOW, MX_WORK_MONEY_HIGH" in news
    person = _body(src, "static int MxPickPerson(int m) {")
    assert "MxAnyFits(gMxMsLines" in person and "MxAnyFits(gMxNewsLines" in person
    # a signature of the news' own kind (school or office), never the other's
    assert "(gMxNewsSignatures[i].flags & MX_FLAG_WORK) == work" in _body(src, "static int MxPickSignature(")
    assert [x.flag for x in me.NEWS_SIGNATURES] == [0, 0, me.MX_FLAG_WORK, me.MX_FLAG_WORK]


def test_the_mixers_join_the_roll_pick_an_event_the_log_and_the_filters():
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "static int MoreEventCount() { return ME_COUNT + MX_COUNT; }" in src
    natural = _body(src, "static bool MeReplaceNatural(")
    assert "for (int k = 0; k < MoreEventCount(); ++k)" in natural and "MeKind(k) != kind" in natural
    assert [m.kind for m in me.MIXERS] == ["popup", "popup", "email"]
    assert "if (MeIsMixer(k)) return MxPickPerson(k - ME_COUNT);" in _body(src, "static int MePickPerson(")
    assert "MxPlay(k - ME_COUNT, person)" in _body(src, "static void MePlay(")
    play = _body(src, "static void MxPlay(int m, int person) {")
    assert "if (shown) MeLog(gMixers[m].kind, gMixers[m].title, choice);" in play
    assert "Tr(MeTitle(k))" in _body(src, "static void MeLabel(")
    # every draw is this DLL's own random numbers
    mixers = src[src.index("// ---- More Events 2's mixers"):src.index("static void MxPlay(int m, int person) {")]
    assert "CeRandom(" in mixers and "rand()" not in mixers and "GetRandom" not in mixers
    # the only filtered line is the lake cabin's fishing (F25); ticked, it is never drawn
    tagged = [x for p in me.TRIP_PLACES for x in p.activities if x.content]
    assert [(x.text, x.content) for x in tagged] == [
        ("They went fishing and caught one fish, which they named and let go.", ("F25",))]
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert f"0x{ce.filters_mask({'F25'}):08X}u" in inc
    # no closing, title, opening or reaction is ever filtered out (MxPick always finds one)
    for pool in (me.TRIP_TITLES, me.TRIP_OPENINGS, me.TRIP_CLOSINGS_NICE, me.TRIP_CLOSINGS_BITTERSWEET,
                 me.MILESTONE_OPENINGS, me.MILESTONE_REACTIONS, me.NEWS_SUBJECTS, me.NEWS_SIGNATURES):
        assert all(not (isinstance(x, me.Line) and x.content) for x in pool)
    events = (NATIVE / "events.inc").read_text(encoding="utf-8")
    assert "k < MoreEventCount()" in events and "index - kPickMoreBase < MoreEventCount()" in events


def test_the_mixers_on_the_game_mechanics_page():
    import vf1_game_mechanics as gm
    texts = [f.text for f in gm._more_events()]
    assert any("68 more Random Events (29 Email Events, 39 Popup Events; 3 of them" in t for t in texts)
    assert any(t.startswith("Popup Event: The Family Trip (") and "a tropical island $500" in t for t in texts)
    assert any(t.startswith("Email Event: Good News From School / Work (") and "1 time in 5" in t for t in texts)


def test_every_outcome_that_changes_nothing_says_no_effect():
    for ev in me.all_events():
        for c in ev.pages[0].choices:
            for o in c.outcomes:
                if not o.effects:
                    assert o.result.endswith(me.NO_EFFECT), (ev.title, c.label)


def test_tags_are_custom_events_tags():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert by_id["P15"].tags() == {"F08"}                 # a sickness effect carries F08, as a custom event's
    assert by_id["P14"].tags() == {"F08"}
    assert all(not ce.note_labels(ev) for ev in by_id.values())
    # Science Fair Ribbon's ant project: the creepy-crawlies filter keeps it out, as it does Fireflies (Codex on #135)
    assert by_id["E24"].tags() == {"F26"}
    assert not _native_keeps(by_id["E24"], {"F26"}) and _native_keeps(by_id["E24"], set())


def _native_keeps(ev, ticked: set[str]) -> bool:
    """more_events.inc MeFiltersAllow, emulated."""
    mask = ce.filters_mask(ticked)
    if ce.filters_mask(set(ev.content)) & mask:
        return False
    return all(any(not (ce.filters_mask(ce.outcome_tags(o)) & mask) for o in c.outcomes)
               for c in ev.pages[0].choices)


def test_the_dll_filter_rule_is_apply_filters():
    for ev in me.all_events():
        for ticked in (set(), {"F08"}, {"F08", "F23"}, set(ce.FILTER_IDS)):
            assert _native_keeps(ev, ticked) == (ce.apply_filters(ev, ticked).event is not None), ev.title


def test_conditions_and_needs():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert [o.conditions for o in by_id["E01"].pages[0].choices[0].outcomes] == [["at most 5 weeds"],
                                                                                 ["more than 5 weeds"]]
    assert me.needs_for(by_id["P02"], "VF1") == ()            # Virtual Families 1 has no weather
    assert me.needs_for(by_id["P02"], "VF2") == ("rain or storm",)
    assert me.needs_for(by_id["P05"], "VF1") == ("tv",)
    assert me.age_bounds("child 5 to 10") == (5, 11)
    assert me.age_bounds("teen") == (14, 19)


def test_the_more_lines_are_never_read_in_a_custom_event():
    events = ce.parse("Event: Mine\nKind: Email\nText: hello\nCollectible: yes\n", "mine.txt")
    assert events[0].problems and events[0].more is None


def test_the_engine_is_wired():
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8")
    assert "{ 0x445353, 0xE8, 0x41B360 }" in src and "{ 0x44507D, 0xE8, 0x41B3A0 }" in src
    assert "ME_REPLACE_LOW + CeRandom(ME_REPLACE_HIGH - ME_REPLACE_LOW + 1)" in src
    assert "GetRandom" not in src                              # never the game's rand() for a roll or a draw
    fun = (NATIVE / "vf1fun.cpp").read_text(encoding="utf-8")
    assert '#include "more_events.inc"' in fun and "InstallMoreEvents();" in fun
    events = (NATIVE / "events.inc").read_text(encoding="utf-8")
    assert "MePlayPicked(index - kPickMoreBase)" in events
    logs = (ROOT / "native" / "vf1logs" / "vf1logs.cpp").read_text(encoding="utf-8")
    assert "VF1Logs_RandomEvent" in logs


def test_the_row():
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "MoreEvents")
    assert row["label"] == "More Events" and row["default"] is False and row["category"] == "optional"
    guides = json.loads((ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8"))
    assert any("MoreEvents" in g["ids"] for g in guides["patches"])
    assert "More Events" in (ROOT / "release" / "How to Use.txt").read_text(encoding="utf-8")


def _body(src: str, signature: str) -> str:
    start = src.index(signature)
    return src[start:src.index("\n}\n", start)]


def test_every_random_event_can_happen_skips_ages_and_needs_but_the_tv():
    # The owner's parity rule (2026-12-03): Every Random Event Can Happen (the [Patches] value EveryEventCanHappen,
    # read into gEveryEventOn) covers More Events as Virtual Families 2's does: no age limits, no needs except the
    # technically impossible one (TV Night's TV). The 30-50% replacement rule does not read it.
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    fits = _body(src, "static bool MePersonFits(")
    assert fits.index("MeAtHome(i)") < fits.index("if (gEveryEventOn) return true;") < fits.index("MeAge(i)")
    # someone gone to college or boarding school (+0x13578) is never the person nor counted at home (Codex)
    assert "static bool MeAtHome(int i) { return VillagerPresent(i) && !Villager(i)[0x13578]; }" in src
    assert "if (MeAtHome(i)) ++home;" in _body(src, "static bool MeNeedsHold(")
    needs = _body(src, "static bool MeNeedsHold(")
    skip = needs.index("if (gEveryEventOn) return true;")
    assert needs.index("ME_NEED_TV") < skip < needs.index("ME_NEED_NIGHT") < needs.index("ME_NEED_TWO")
    assert "gEveryEventOn" not in _body(src, "static bool MeReplaceNatural(")
    assert "gEveryEventOn" not in _body(src, "static bool MeFiltersAllow(")
    events = (NATIVE / "events.inc").read_text(encoding="utf-8")
    assert 'gEveryEventOn = SettingOn(L"EveryEventCanHappen", false);' in events
    startup = _body((NATIVE / "vf1fun.cpp").read_text(encoding="utf-8").replace("\r\n", "\n"),
                    "VF1Fun_Startup()")
    assert startup.index("ReadEveryEventCanHappen();") < startup.index("InstallMoreEvents();")
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "EveryEventCanHappen")
    assert "added events of More Events" in row["description"] and "except TV Night's TV" in row["description"]
    assert "30 to 50% chance is unchanged" in row["description"]


def test_every_added_event_counts_toward_the_event_achievements():
    # FireEvent / FireEmailEvent count ids 4 and 5 for every event, picked ones included (Codex): so do these
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    count = _body(src, "static void MeCountEvent(")
    assert "(Achievements, 4, 1)" in count and "(Achievements, 5, 1)" in count
    natural = _body(src, "static bool MeReplaceNatural(")
    assert natural.index("MeCountEvent();") < natural.index("MePlay(")
    picked = _body(src, "static void MePlayPicked(")
    assert picked.index("return;") < picked.index("MeCountEvent();") < picked.index("MePlay(")
