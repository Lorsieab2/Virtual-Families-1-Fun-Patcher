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


def test_every_event_parses_and_vf1_builds_93():
    events = me.all_events()
    assert len(events) == 95              # the approved 40, More Events 2's 27 (Part A) and the packs' 28
    assert [ev.problems for ev in events if ev.problems] == []
    vf1 = me.events_for("VF1")
    assert len(vf1) == 93
    assert sum(ev.more.kind == "email" for ev in vf1) == 30
    assert {ev.more.id for ev in events} - {ev.more.id for ev in vf1} == {"P16", "P17"}   # Virtual Families 2 only
    assert len({ev.title for ev in events}) == 95
    assert len({ev.more.id for ev in events}) == 95


PACK_EVENTS = {   # the owner's items #10 and #27 (2026-12-14): the family-friendly packs, in the list's order
    "families": ["P40", "E29", "P51", "P52", "P53", "E30", "P54", "P55", "P56", "P57", "P58"],
    "names": ["P41", "P42", "P43", "P44", "P45", "P46", "P47", "P48", "P49", "P50", "P59", "P60", "P61", "P62",
              "P63", "P64", "P65"],
}


def test_the_packs_are_named_in_one_place_and_count_as_one_slot_each():
    # each pack event says its pack; PACKS names each pack and the row that turns it on: Family Event Packs (the
    # owner, Q62 of 2026-12-14: "the packs get their own row like VV's")
    assert {k: v[1] for k, v in me.PACKS.items()} == {"families": "FamilyEventPacks", "names": "FamilyEventPacks"}
    assert me.PACKS_SETTING == "FamilyEventPacks"
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    assert {s["id"] for s in manifest["settings"]} >= {row for _, row in me.PACKS.values()}
    assert {pack: [ev.more.id for ev in me.pack_events(pack, "VF1")] for pack in me.PACKS} == PACK_EVENTS
    packed = [ev.more.id for ev in me.events_for("VF1") if ev.more.pack]
    assert sorted(packed) == sorted(sum(PACK_EVENTS.values(), []))
    # the natural draw's slots: a pack's events of one kind are one slot, everything else one each
    slots = {kind: me.draw_slots(kind, "VF1") for kind in ("email", "popup")}
    assert ("P40", "P51", "P52", "P53", "P54", "P55", "P56", "P57", "P58") in slots["popup"]
    assert ("E29", "E30") in slots["email"]
    assert tuple(f"P{i}" for i in [*range(41, 51), *range(59, 66)]) in slots["popup"]
    assert ("M03",) in slots["email"] and ("M01",) in slots["popup"]
    every = [i for kind in slots for slot in slots[kind] for i in slot]
    assert sorted(every) == sorted([ev.more.id for ev in me.events_for("VF1")] + ["M01", "M02", "M03"])
    assert sum(len(s) for s in slots.values()) == len(me.events_for("VF1")) + 3 - 25   # each pack: 1 slot a kind


COUPLE_EVENTS = {   # plan step 5 (the owner's items #10 and #27): who each couple event is about (title, Who, Needs)
    "P55": ("A Close Friend", "adult", ("single",)),                                   # VV anrel04_same_sex_crush
    "P56": ("Still Sweethearts", "elder", ("a same-sex spouse at home",)),             # VV anrel26_two_elders
    "P57": ("Renewing Their Vows", "adult", ("a same-sex spouse at home",)),           # VV blf36_blessing_two
    "P58": ("Family Day at School", "adult", ("their child 5+", "a same-sex spouse at home")),   # VF only (Q7)
}


def _effects(ev) -> list[list[tuple[str, int, int]]]:
    return [[(f.kind, f.a, f.target) for f in o.effects] for c in ev.pages[0].choices for o in c.outcomes]


def test_the_couple_events_need_who_they_are_about_and_name_the_spouse():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {eid: (by_id[eid].title, by_id[eid].more.who, by_id[eid].more.needs) for eid in COUPLE_EVENTS} == \
        COUPLE_EVENTS
    assert {by_id[eid].more.pack for eid in COUPLE_EVENTS} == {"families"}
    assert {by_id[eid].more.games for eid in COUPLE_EVENTS} == {("VF1", "VF2")}
    # Happy Without Romance is any single adult's: a relative asks when they will settle down
    assert (by_id["P51"].more.who, by_id["P51"].more.needs) == ("adult", ("single",))
    # the spouse is named ({spouse}), never "(Name)'s spouse"; only an event whose person has one at home names them
    spouse_named = ["P50", "P56", "P57", "P58", "P63", "P64"]
    assert sorted(eid for eid, ev in by_id.items() if me.uses_spouse(ev)) == spouse_named
    for eid in spouse_named:
        assert not any(re.search(r"(?i)(?<![({])\bspouse\b", w) for w in me._event_words(by_id[eid])), eid
    # a crush is never on someone at home (the friend lives elsewhere), and never someone married's (single)
    crush = by_id["P55"]
    assert "a close friend" in crush.pages[0].text and "at home" not in " ".join(me._event_words(crush))
    assert [c.label for c in crush.pages[0].choices] == [
        "Tell the Friend", "Spend More Time Together", "Speak with a Trusted Relative", "Reflect Before Acting"]
    assert len([o for c in crush.pages[0].choices for o in c.outcomes]) == 8          # VV's 4 x 2, VF1's limit
    assert _effects(crush) == [[], [], [], [("happiness", 10, ce.TARGET_PERSON)], [], [], [], []]   # VV's B2
    # the two elders: VV's mood on both (A1, B1, C1) is the person's and everyone else's at home (the spouse's)
    both = [("happiness", 10, ce.TARGET_PERSON), ("happiness", 10, me.TARGET_OTHERS)]
    assert _effects(by_id["P56"]) == [both, [], both, [], both, [], [], []]
    # VV's two choices for the vow renewal, its fish a cake: everyone celebrates, and everyone eats far too much
    vows = by_id["P57"]
    assert [c.label for c in vows.pages[0].choices] == ["The Friend Says Yes at Once", "The Friend Asks What They'd Like"]
    party = [("happiness", 15, ce.TARGET_EVERYONE), ("food", -10, ce.TARGET_PERSON)]
    assert _effects(vows) == [party, party]
    assert "fish" not in " ".join(me._event_words(vows)) and "cake" in vows.pages[0].choices[1].outcomes[0].result
    # Family Day: the whole family is happy, whichever way the poster is made
    day = _effects(by_id["P58"])
    assert len(day) == 3 and day == [[("happiness", 10, ce.TARGET_EVERYONE)]] * 3


PRESENTATION_EVENTS = {   # plan step 7 (the owner's item #27; Q60, Q63): title, Who, Needs, and VV's event
    "P59": ("The Clothes That Felt Right", "teen or adult", ()),                # VV anrel36 (anrel13 merged in, Q6)
    "P60": ("A New Beginning at Seventeen", "teen 17+", ()),                    # VV anrel16
    "P61": ("A Different Look After All These Years", "elder", ()),             # VV anrel18
    "P62": ("The Person They Have Always Been", "adult", ("two people",)),      # VV anrel15
    "P63": ("Changing Together", "adult", ("a spouse at home",)),               # VV anrel20
    "P64": ("New to the Family, New Name", "adult", ("a spouse at home",)),     # VV anrel31 (no presentation)
}
# The outcomes that change the person's presentation: (choice, outcome), in the list's order
PRESENTATION_OUTCOMES = {"P59": [(0, 0)], "P60": [(1, 0)], "P61": [(0, 0), (0, 1)], "P62": [(1, 0)], "P63": [(0, 0)]}
PRONOUN = re.compile(r"(?i)\((?:he/she|his/her|him/her|himself/herself)\)")


def _has_presentation(o) -> bool:
    return any(x.kind == "presentation" for x in o.effects)


def test_the_presentation_events_change_only_the_look_and_name_the_person():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {eid: (by_id[eid].title, by_id[eid].more.who, by_id[eid].more.needs) for eid in PRESENTATION_EVENTS} == \
        PRESENTATION_EVENTS
    assert {by_id[eid].more.pack for eid in PRESENTATION_EVENTS} == {"names"}
    assert {by_id[eid].more.games for eid in PRESENTATION_EVENTS} == {("VF1", "VF2")}
    assert {by_id[eid].more.kind for eid in PRESENTATION_EVENTS} == {"popup"}
    found = {ev.more.id: [(ci, oi) for ci, c in enumerate(ev.pages[0].choices) for oi, o in enumerate(c.outcomes)
                          if _has_presentation(o)] for ev in me.all_events()}
    assert {eid: where for eid, where in found.items() if where} == PRESENTATION_OUTCOMES
    # the other style only (the recorded sex never changes, Q60): Presentation: other, the event's person
    other = ("presentation", 1, ce.TARGET_PERSON)
    happy = ("happiness", 10, ce.TARGET_PERSON)
    both = [happy, ("happiness", 10, me.TARGET_OTHERS)]
    assert _effects(by_id["P59"]) == [[other, happy], [], [], [], [], [], [], []]
    assert _effects(by_id["P60"]) == [[happy], [], [other], [], [], [], [], []]
    assert _effects(by_id["P61"]) == [[other, happy], [other, happy], [], [], [], [], [], []]
    assert _effects(by_id["P62"]) == [[], [], [other, happy], [], both, [], [], []]
    assert _effects(by_id["P63"]) == [[other], [], [], [], both, [], [], []]
    assert _effects(by_id["P64"]) == [[happy], [], [], [], [happy], [], [happy], []]
    assert [c.label for c in by_id["P59"].pages[0].choices][0] == "Try the New Look"
    assert [c.label for c in by_id["P60"].pages[0].choices][1] == "Try a Look That Can Be Changed Back"
    # an event that can change (Name)'s look names (Name), never a pronoun: the game's pronouns follow the recorded
    # sex, and the look may be the other one (plan rule 7)
    for eid in PRESENTATION_OUTCOMES:
        words = " ".join(me._event_words(by_id[eid]))
        assert not PRONOUN.search(words), eid
    # nobody is renamed, and no romance in the seventeen-year-old's event
    assert not {x.kind for ev in me.all_events() for c in ev.pages[0].choices for o in c.outcomes
                for x in o.effects} & {"name", "rename", "sex", "sex_change"}
    assert not re.search(r"(?i)\b(date|dating|crush|romance|romantic|sweetheart|kiss)", " ".join(
        me._event_words(by_id["P60"])))
    # Changing Together is the couple's playful afternoon (VV's A1), with (Spouse) naming the other
    assert "playful afternoon" in by_id["P63"].pages[0].choices[0].outcomes[0].result
    assert me.uses_spouse(by_id["P63"]) and me.uses_spouse(by_id["P64"])


def test_every_presentation_outcome_has_an_if_fallback_in_its_choice():
    native = {eid: conds for conds, eid in re.findall(
        r'^    \{ TR_N\(L"[^"]*"\), \d, -?\d+, -?\d+, 0x[0-9A-F]+u, 0x[0-9A-F]+u, \{ [^}]* \}, \{ ([^}]*) \}, '
        r'.*// (\w\d\d)$', (NATIVE / "more_events_data.inc").read_text(encoding="utf-8"), re.M)}
    vf1 = {ev.more.id for ev in me.events_for("VF1")}
    seen = 0
    for ev in me.all_events():
        outcomes = [o for c in ev.pages[0].choices for o in c.outcomes]
        assert len(outcomes) <= 8, ev.more.id              # VF1's MeInfo: 8 outcomes an event
        for c in ev.pages[0].choices:
            shown = [o for o in c.outcomes if _has_presentation(o)]
            for o in shown:
                seen += 1
                # drawn only while Change Sex and Gender Presentation is installed and started (the If:), and
                # Content Filter F27 drops it
                assert o.conditions == ["presentation available"], (ev.more.id, c.label)
                assert "F27" in ce.outcome_tags(o), (ev.more.id, c.label)
            if shown:
                # another outcome of the same choice comes without it: no If:, no presentation, no F27
                fallback = [o for o in c.outcomes if not o.conditions and not _has_presentation(o)]
                assert fallback and all("F27" not in ce.outcome_tags(o) for o in fallback), (ev.more.id, c.label)
            assert all(_has_presentation(o) for o in c.outcomes if o.conditions == ["presentation available"]), \
                (ev.more.id, c.label)
        if ev.more.id in vf1:   # the table's If: codes, 5 (presentation available) on each presentation outcome
            want = [str(me.CONDITIONS[o.conditions[0]]) if o.conditions else "0" for o in outcomes]
            assert native[ev.more.id].split(", ") == want, ev.more.id
            assert all(code == "5" for code, o in zip(want, outcomes) if _has_presentation(o)), ev.more.id
    assert seen == 6


def test_the_elder_is_45_the_age_of_the_old_head():
    # the owner's elder (2026-12-14): 45 or more, where the game itself draws the old head (900 age units)
    assert me.WHO["elder"] == (45, None) and me.age_bounds("elder") == (45, None)
    head = (NATIVE.parent / "vf1headlook" / "vf1headlook.cpp").read_text(encoding="utf-8")
    assert "the old head from 45 years, 900 age units" in head and 45 * 20 == 900
    assert sorted(ev.more.id for ev in me.all_events() if ev.more.who == "elder") == ["P46", "P48", "P56", "P61"]
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    rows = re.findall(r'^    \{ TR_N\(L"[^"]*"\), \d, (-?\d+), (-?\d+), .*// (\w\d\d)$', inc, re.M)
    assert {eid: (int(lo), int(hi)) for lo, hi, eid in rows if eid in ("P46", "P48", "P56", "P61")} == {
        "P46": (900, -1), "P48": (900, -1), "P56": (900, -1), "P61": (900, -1)}
    # a pack the list does not know is refused, and a player's own file never reads Pack:
    bad = ce.parse("Event: A\nId: P90\nGames: VF1\nKind: Popup\nWho: adult\nPack: robots\nText: x\n", "More",
                   more=me.MoreSyntax)
    assert any("Pack: write families, names" in p for p in bad[0].problems)
    own = ce.parse("Event: A\nText: x\nPack: names\n", "t.txt")
    assert own[0].more is None and any("unknown line Pack:" in p for p in own[0].problems)


def test_more_events_2_part_a_is_the_draft():
    # The owner's answer of 2026-12-03: keep all 27 (19 Popups, 8 Emails), ids E21..E28 and P21..P39, both games.
    two = [ev for ev in me.all_events() if int(ev.more.id[1:]) >= 21 and not ev.more.pack]
    assert sorted(ev.more.id for ev in two) == [f"E{i}" for i in range(21, 29)] + [f"P{i}" for i in range(21, 40)]
    assert all(ev.more.games == ("VF1", "VF2") for ev in two)
    by_id = {ev.more.id: ev for ev in two}
    assert by_id["P23"].more.needs == ("night",) and by_id["P21"].more.needs == ("two people",)
    assert by_id["E23"].more.who == "child 5+ or teen" and by_id["P27"].more.who == "child 5 to 10"
    assert [x.kind for x in by_id["P38"].pages[0].choices[0].outcomes[1].effects] == ["promote", "happiness"]
    assert by_id["E27"].pages[0].choices[1].outcomes[0].result == me.NO_EFFECT
    assert not any("bittersweet" in ev.title for ev in two)   # the draft's "(bittersweet)" notes are not titles


def test_the_generated_table_is_fresh():
    # line ends follow the checkout (core.autocrlf), so compare the text, not the bytes
    assert (NATIVE / "more_events_data.inc").read_bytes().replace(b"\r\n", b"\n") == \
        gen_more_events.render().replace(b"\r\n", b"\n"), \
        "run python tools/gen_more_events.py"


def test_the_table_holds_the_default_chance_and_count():
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert "ME_COUNT = 93, ME_REPLACE_DEFAULT = 30 }" in inc
    assert "MX_COUNT = 3, MX_TRIP = 0, MX_MILESTONE = 1, MX_NEWS = 2, MX_TRIP_PLACES = 16" in inc
    assert "ME_REPLACE_LOW" not in inc and "ME_REPLACE_HIGH" not in inc      # no share drawn each time any more
    # the owner, 2026-12-05: "Slider, 50% in OD" -- 30 by default, 50 in Owner's Defaults, 0..100 in steps of 5
    assert (me.REPLACE_PERCENT_DEFAULT, me.REPLACE_PERCENT_OWNERS_DEFAULT) == (30, 50)
    assert (me.REPLACE_PERCENT_STEP, me.REPLACE_PERCENT_MAX) == (5, 100)
    assert (me.REPLACE_SECTION, me.REPLACE_KEY) == ("MoreEvents", "ReplacePercent")
    assert not hasattr(me, "REPLACE_PERCENT_LOW") and not hasattr(me, "REPLACE_PERCENT_HIGH")


def test_the_replacement_chance_is_kept_on_its_steps():
    rp = me.replace_percent
    assert [rp(v) for v in (0, 5, 30, 50, 100)] == [0, 5, 30, 50, 100]
    assert [rp(v) for v in (-10, 101, 1e9, float("inf"), float("-inf"))] == [0, 100, 100, 100, 0]
    assert [rp(v) for v in (42, 42.5, 43, 2, 2.5, 97.5)] == [40, 45, 45, 0, 5, 100]
    assert [rp(v) for v in ("50", " 50% ", "35", "abc", "", None, True, float("nan"))] == [50, 50, 35, 30, 30, 30, 30,
                                                                                           30]


def _roll_replaces(percent: int, roll: int) -> bool:
    """more_events.inc MeReplaceNatural's roll, emulated: CeRandom(100) is 0..99; it passes below the chance."""
    return not roll >= percent


def test_the_roll_passes_exactly_percent_of_the_hundred():
    for percent in range(0, 101, 5):
        assert sum(_roll_replaces(percent, roll) for roll in range(100)) == percent
    assert not any(_roll_replaces(0, roll) for roll in range(100))      # 0%: never
    assert all(_roll_replaces(100, roll) for roll in range(100))        # 100%: every time one can happen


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
    assert len(lines) == 4 + 5 + 16 * 6 + 1 + 6 + 8 + 3 + 3 + 4 + 3 + 10 + 4 + 3   # every pool, every place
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
    person = _body(src, "static int MxFitList(int m, int *fits) {")
    assert "MxPlaceFor(p, i)" in person and "MxPlaceOpen(p)" in _body(src, "static bool MxPlaceFor(")
    picked = _body(src, "static void MePlayPicked(")
    assert picked.index("gMeHeld = cost;") < picked.index("MePickPerson(k)") < picked.index("gMeHeld = 0;")
    trip = _body(src, "static int MxTrip(")
    # ONE popup (the owner, 2026-12-08): the story is drawn first and shown after Go on the Trip in the offer's popup;
    # the price only when the family goes (MxTripAnswer), the rest after
    assert trip.index("gMxTrip.price = fx[0];") < trip.index("MxTripOffer(scene, place, person,") \
        < trip.index("if (offer != 0) return offer;") < trip.index("CeApplyAll(fx + 1, 2, person);")
    assert "MxShow(" not in trip                                 # no second popup for the story
    answer = _body(src, "static bool MxTripAnswer(")
    assert "if (gMxTrip.go) CeApply(gMxTrip.price, gMxTrip.person);" in answer
    assert "memcpy(next, gMxTrip.go ? &gMxGoing : &gMxNotNow, sizeof *next);" in answer and "return true;" in answer
    assert 'TR(L"(no effect)")' in _body(src, "static bool MxNoEffectPage(")   # Maybe Next Year: (no effect)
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
    assert "MxPick(gMxMsLines, MX_LEN(gMxMsLines), person, MX_ANY)" in _body(src, "static bool MxMilestone(")
    news = _body(src, "static bool MxNews(")
    assert "MxPick(gMxNewsLines, MX_LEN(gMxNewsLines), person, MX_ANY)" in news
    assert "(news.flags & MX_FLAG_RAISE) && CeRandom(MX_PROMOTE_ONE_IN) == 0" in news
    assert "MX_WORK_MONEY_LOW, MX_WORK_MONEY_HIGH" in news
    person = _body(src, "static int MxFitList(int m, int *fits) {")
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
    assert "if (MeIsMixer(k)) return MxFitList(k - ME_COUNT, fits);" in _body(src, "static int MeFitList(")
    assert "if (MeIsMixer(k)) return MxPlay(k - ME_COUNT, person, scene);" in _body(src, "static bool MePlay(")
    play = _body(src, "static bool MxPlay(int m, int person, void *scene) {")
    assert "if (shown) MeLog(gMixers[m].kind, gMixers[m].title, choice, person);" in play
    assert "Tr(MeTitle(k))" in _body(src, "static void MeLabel(")
    # every draw is this DLL's own random numbers
    mixers = src[src.index("// ---- More Events 2's mixers"):src.index("static bool MxPlay(int m, int person, void *scene) {")]
    assert "CeRandom(" in mixers and "rand()" not in mixers and "GetRandom" not in mixers
    # the filtered activities: the lake cabin's fishing (F25) and the aquarium's sharks swimming (F22); ticked, never
    # drawn (the places by the water carry F22 themselves: test_deep_water_filter_covers_every_water_line)
    tagged = [x for p in me.TRIP_PLACES for x in p.activities if x.content]
    assert [(x.text, x.content) for x in tagged] == [
        ("They went fishing and caught one fish, which they named and let go.", ("F25",)),
        ("They walked through a glass tunnel with sharks swimming overhead.", ("F22",))]
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert f"0x{ce.filters_mask({'F25'}):08X}u" in inc
    # no closing, title, opening or reaction is ever filtered out, and each pool has a line for any age (MxPick
    # always finds one, for the youngest person too)
    for pool in (me.TRIP_TITLES, me.TRIP_OPENINGS, me.TRIP_CLOSINGS_NICE, me.TRIP_CLOSINGS_BITTERSWEET,
                 me.MILESTONE_OPENINGS, me.MILESTONE_REACTIONS, me.MILESTONE_CLOSINGS_NICE,
                 me.MILESTONE_CLOSINGS_BITTERSWEET, me.NEWS_SUBJECTS, me.NEWS_SIGNATURES):
        assert all(not (isinstance(x, me.Line) and x.content) for x in pool)
        assert any(me.fits(x, 0) for x in pool)
    events = (NATIVE / "events.inc").read_text(encoding="utf-8")
    assert "k < MoreEventCount()" in events and "index - kPickMoreBase < MoreEventCount()" in events


def test_the_mixers_on_the_game_mechanics_page():
    import vf1_game_mechanics as gm
    texts = [f.text for f in gm._more_events()]
    assert any("68 more Random Events (29 Email Events, 39 Popup Events; 3 of them" in t for t in texts)
    assert any("(Family Event Packs, off by default): With More Events on too, 28 more Random Events" in t for t in texts)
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
    assert "{ 0x445353, 0xE8, 0x41B360 }" in src
    mail = (NATIVE / "event_mail.inc").read_text(encoding="utf-8")   # the e-mail's call: picked e-mails first
    assert "{ 0x44507D, 0xE8, 0x41B3A0 }" in mail and "return MeNaturalEmail(events, 0, scene);" in mail
    src_lf = src.replace("\r\n", "\n")
    roll = _body(src_lf, "static bool MeReplaceNatural(")
    assert "if (CeRandom(100) >= gMeReplacePercent) return false;" in roll
    assert roll.index("if (!gMoreEventsOn) return false;") < roll.index("CeRandom(100) >= gMeReplacePercent")
    assert "ME_REPLACE_LOW" not in src and "ME_REPLACE_HIGH" not in src
    assert "static unsigned gMeReplacePercent = ME_REPLACE_DEFAULT;" in src
    install = _body(src_lf, "static void InstallMoreEvents(")
    assert ('GetPrivateProfileIntW(L"MoreEvents", L"ReplacePercent", ME_REPLACE_DEFAULT, SettingsPath)'
            in install)
    assert "gMeReplacePercent = (unsigned)(percent < 0 ? 0 : percent > 100 ? 100 : percent);" in install
    # only the natural draw reads the chance: a picked event (Pick an Event, Roll the Dice, Custom Events) never does
    assert "gMeReplacePercent" not in _body(src_lf, "static void MePlayPicked(")
    for other in ("events.inc", "custom_events.inc", "event_mail.inc"):
        assert "gMeReplacePercent" not in (NATIVE / other).read_text(encoding="utf-8")
    assert "GetRandom" not in src                             # never the game's rand() for a roll or a draw
    fun = (NATIVE / "vf1fun.cpp").read_text(encoding="utf-8")
    assert '#include "more_events.inc"' in fun and "InstallMoreEvents();" in fun
    events = (NATIVE / "events.inc").read_text(encoding="utf-8")
    assert "MePlayPicked(index - kPickMoreBase, scene, over)" in events
    logs = (ROOT / "native" / "vf1logs" / "vf1logs.cpp").read_text(encoding="utf-8")
    assert "VF1Logs_RandomEvent" in logs


def test_the_row():
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "MoreEvents")
    assert row["label"] == "More Events" and row["default"] is False and row["category"] == "optional"
    guides = json.loads((ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8"))
    assert any("MoreEvents" in g["ids"] for g in guides["patches"])
    assert "More Events" in (ROOT / "release" / "How to Use.txt").read_text(encoding="utf-8")


def test_the_family_event_packs_row_is_off_by_default_and_owners_defaults_and_select_all_tick_it():
    """The owner (Q62, 2026-12-14): "the packs get their own row like VV's: off by default, and Owner's Defaults and
    Select All tick it" -- the Virtual Villagers patcher's Isola Grand Event Collection row, which needs the rows that
    run its events. Here the packs' events need More Events: ticking the row ticks it."""
    import vf1_patcher as vp
    import vf1_patcher_gui as gui
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    ids = [s["id"] for s in manifest["settings"]]
    assert ids.index("FamilyEventPacks") == ids.index("MoreEvents") + 1
    row = next(s for s in manifest["settings"] if s["id"] == "FamilyEventPacks")
    assert (row["label"], row["default"], row["category"]) == ("Family Event Packs", False, "optional")
    assert row["requires"] == ["MoreEvents"]
    for words in ("Families of Every Kind", "Names, Coming Out and Presentation", "Nobody is ever renamed",
                  "With this row off, none of them can come, and Pick an Event does not list them",
                  "Off by default; Owner's Defaults and Select All tick it.", "Not yet tested in a running game."):
        assert words in row["description"], words
    settings = vp.manifest_settings(manifest)
    assert "MoreEvents" in vp.setting_prerequisites(settings)["FamilyEventPacks"]
    assert "FamilyEventPacks" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert "FamilyEventPacks" in vp.select_all_selection(settings)
    every = set(settings)
    assert "FamilyEventPacks" in vp.effective_settings_report(settings, every)["enabled"]
    assert "FamilyEventPacks" not in vp.effective_settings_report(settings, every - {"MoreEvents"})["enabled"]
    guides = json.loads((ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8"))
    guide = " ".join(next(g for g in guides["patches"] if "FamilyEventPacks" in g["ids"])["guide"])
    for words in ("Families of Every Kind", "Names, Coming Out and Presentation", "With it off, none of them comes",
                  "Off by default; Owner's Defaults and Select All tick it.", "Adds 28 family-friendly Random Events",
                  "Five can dress", "Change Sex and Gender Presentation is installed and started"):
        assert words in guide, words
    assert "Family Event Packs" in (ROOT / "release" / "How to Use.txt").read_text(encoding="utf-8")


def test_the_table_marks_each_pack_event_and_the_dll_keeps_them_out_without_the_row():
    """Family Event Packs: the pack events are built into vf1fun.dll with the rest, each marked in the table; the DLL
    reads the [Patches] value FamilyEventPacks and, without it, leaves every marked event out of MeListed, which the
    natural draw (MeReplaceNatural through MePickPerson and MeFitList), Pick an Event's list (events.inc) and a waiting
    picked e-mail (MeDeliverPicked) all ask."""
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    marks = {i: int(m) for m, i in re.findall(r"gMeP\d+, ([01]), 0x[0-9A-F]+u \},\s+// ([EP]\d\d)$", inc, re.M)}
    assert len(marks) == len(me.events_for("VF1"))
    assert {i for i, m in marks.items() if m} == {ev.more.id for ev in me.events_for("VF1") if ev.more.pack}
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "int pack;" in src.split("struct MeInfo {", 1)[1].split("};", 1)[0]
    install = _body(src, "static void InstallMoreEvents(")
    assert 'gMePacksOn = SettingOn(L"FamilyEventPacks", false);' in install
    assert install.index("gMePacksOn = ") < install.index("if (!gMoreEventsOn) return;")
    listed = _body(src, "static bool MeListed(int k) {")
    assert "MePackAllowed(gMoreEvents[k])" in listed and "MeFiltersAllow(gMoreEvents[k])" in listed
    assert "static bool MePackAllowed(const MeInfo &e) { return !e.pack || gMePacksOn; }" in src
    assert "if (!MeListed(k) || !MeNeedsHold(e)) return 0;" in _body(src, "static int MeFitList(")
    events = (NATIVE / "events.inc").read_text(encoding="utf-8")
    assert "if (!MeListed(k)) continue;" in events


def _body(src: str, signature: str) -> str:
    start = src.index(signature)
    return src[start:src.index("\n}\n", start)]


def test_every_random_event_can_happen_skips_ages_and_needs_but_the_tv():
    # The owner's parity rule (2026-12-03): Every Random Event Can Happen (the [Patches] value EveryEventCanHappen,
    # read into gEveryEventOn) covers More Events as Virtual Families 2's does: no age limits, no needs except the
    # technically impossible one (TV Night's TV). The replacement chance does not read it.
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    fits = _body(src, "static bool MePersonFits(")
    assert fits.index("MeAtHome(i)") < fits.index("if (MeRelaxed()) return true;") < fits.index("MeAge(i)")
    # someone gone to college or boarding school (+0x13578) is never the person nor counted at home (Codex)
    assert "static bool MeAtHome(int i) { return VillagerPresent(i) && !Villager(i)[0x13578]; }" in src
    assert "if (MeAtHome(i)) ++home;" in _body(src, "static bool MeNeedsHold(")
    needs = _body(src, "static bool MeNeedsHold(")
    skip = needs.index("if (MeRelaxed()) return true;")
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
    assert "More Events' replacement chance is unchanged" in row["description"]


def test_every_added_event_counts_toward_the_event_achievements():
    # FireEvent / FireEmailEvent count ids 4 and 5 for every event, picked ones included (Codex): so do these
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    count = _body(src, "static void MeCountEvent(")
    assert "(Achievements, 4, 1)" in count and "(Achievements, 5, 1)" in count
    natural = _body(src, "static bool MeReplaceNatural(")
    assert natural.index("MeCountEvent();") < natural.index("MePlay(")
    picked = _body(src, "static void MePlayPicked(")
    assert picked.index("return;") < picked.index("MeCountEvent();") < picked.index("MePlay(")


# ---------------------------------------------------------------- ages and deep water (fix/more-events-age-and-water)
# The owner's age rule (the Virtual Villagers patcher's): nobody does or says what their age doesn't normally let them.
# Under 5 years (100 age units) a child is still a baby (Virtual Families 2's diaper events; both games make a newborn
# at 2 years), so a line where the person talks, wanders off or does something by themselves needs 5 or more.
AGE_FIXES = {
    "E06": "child 6+ or teen", "E15": "anyone 5+", "E22": "teen 16+", "E23": "child 5+ or teen",
    "E24": "child 6+ or teen", "P01": "child 5+", "P02": "child 5+", "P09": "anyone 5+", "P16": "child 5+",
    "P21": "teen or adult", "P22": "child 5+", "P23": "anyone 5+", "P26": "anyone 10+", "P30": "age 16",
    "P31": "teen 17+", "P36": "child 5+ or teen",
}
BABY_AGES = (0, 40, 60, 99)   # age units: the youngest a family member can be, up to 4 years 19 units


def _native_events() -> dict[str, tuple[int, int, int]]:
    """more_events_data.inc gMoreEvents: id -> (ageLow, ageHigh, filters) as the DLL reads them."""
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    rows = re.findall(r'^    \{ TR_N\(L"[^"]*"\), \d, (-?\d+), (-?\d+), 0x[0-9A-F]+u, 0x([0-9A-F]{8})u, .*// (\w\d\d)$',
                      inc, re.M)
    return {eid: (int(lo), int(hi), int(f, 16)) for lo, hi, f, eid in rows}


def _native_person_fits(row, age: int) -> bool:
    """more_events.inc MePersonFits' age test (Every Random Event Can Happen off)."""
    low, high, _ = row
    return (low < 0 or age >= low) and (high < 0 or age < high)


def test_an_age_limited_event_never_picks_a_baby():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {eid: by_id[eid].more.who for eid in AGE_FIXES} == AGE_FIXES
    native = _native_events()
    assert len(native) == 93
    for eid in AGE_FIXES:
        if eid in native:   # P16 is Virtual Families 2 only
            assert not any(_native_person_fits(native[eid], age) for age in BABY_AGES), eid
    # a family of a baby and two adults: the baby is never the person of these, an adult may be
    for eid in ("E15", "P09", "P21", "P23", "P26"):
        assert not _native_person_fits(native[eid], 60) and _native_person_fits(native[eid], 30 * 20), eid
    # the years each one needs, in age units
    assert native["P30"][:2] == (320, 340)          # Sweet Sixteen: 16 exactly
    assert native["E22"][:2] == (320, 380)          # The Driving Test: 16 to 18
    assert native["P31"][:2] == (340, 380)          # Graduation Day: 17 to 18
    assert native["P21"][:2] == (280, -1)           # Pancake Sunday: a teen or an adult cooks
    assert native["P26"][:2] == (200, -1)           # Dance Party in the Kitchen: 10 or more do the dishes
    assert native["E06"][:2] == (120, 380) and native["E23"][:2] == (100, 380)
    # no event that names the person is left for anyone, a baby included, unless its words fit any age
    any_age = {"P24"}   # The Family Photo: "(Name) is sneezing" in one of the tries
    for ev in me.events_for("VF1"):
        named = "(Name)" in ev.pages[0].text or any("(Name)" in c.label for c in ev.pages[0].choices)
        if named and ev.more.who == "anyone":
            assert ev.more.id in any_age, ev.more.id


def test_an_age_limited_mixer_line_never_picks_a_baby():
    # The trip names its person in its funny line, one opening and one closing: each that has them talk or do
    # something needs 5 or more (the tent 10); the person is someone a place's funny line fits (MxPlaceFor).
    any_age = {"A seagull stole (Name)'s sandwich and did not say sorry.",
               "A goat at the petting zoo ate the corner of the map. They found the exit anyway.",
               "An octopus stared at (Name) for five whole minutes. (Name) blinked first."}
    for p in me.TRIP_PLACES:
        assert (p.funny.who == "anyone") == (p.funny.text in any_age), p.name
    road = next(p for p in me.TRIP_PLACES if p.name == "a road trip")
    assert road.funny.text.startswith("(Name) asked \"are we there yet?\"") and road.funny.who == "anyone 5+"
    for years in (0, 2, 4):
        offered = me.trip_places_offered(500, age_years=years)
        assert sorted(p.name for p in offered) == ["the aquarium", "the beach", "the zoo"], years
        assert all(me.fits(x, years) == ("(Name)" not in me._texts([x])[0] or x == me.TRIP_CLOSINGS_BITTERSWEET[2])
                   for x in me.TRIP_OPENINGS + me.TRIP_CLOSINGS_BITTERSWEET)
    assert len(me.trip_places_offered(500, age_years=5)) == 15 and len(me.trip_places_offered(500, age_years=10)) == 16
    # the generated table holds each funny line's ages: "are we there yet?" needs 100 age units (5 years)
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert re.search(r'are we there yet\?\\" forty-one times\. Someone counted\."\), 100, -1, ', inc)
    assert re.search(r'put the tent up backwards\. It still worked\."\), 200, -1, ', inc)
    # and the DLL picks so: the person, the place, the opening and the closing all by the person's age
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    place_for = _body(src, "static bool MxPlaceFor(")
    assert "MxPlaceOpen(p) && (MxFits(gMxTripPlaces[p].funny, person) || MeRelaxed())" in place_for
    person = _body(src, "static int MxFitList(int m, int *fits) {")
    assert "any = MxPlaceFor(p, i);" in person and person.index("MeAtHome(i)") < person.index("MxPlaceFor(p, i)")
    trip = _body(src, "static int MxTrip(")
    assert "MxPickPlace(person)" in trip and "MxPick(gMxTripOpenings, MX_LEN(gMxTripOpenings), person, pl.tags)" in trip
    assert "MX_LEN(gMxTripBitter), person,\n                                      pl.tags)" in trip
    assert "MxPlaceFor(p, person)" in _body(src, "static int MxPickPlace(")
    assert "MxPick(bitter, bitterCount, person, has)" in _body(src, "static const MxLine &MxClosing(")


WATER = re.compile(r"(?i)\b(lake|sea|ocean|swim\w*|swam|snorkel\w*|boat|canoe|cruise|ship|wave pool|lazy river|"
                   r"water park|beach|waves|floaties)\b")


def test_deep_water_filter_covers_every_water_line():
    # Content Filter F22 (Deep water and drowning) covers every event and mixer line about swimming, the sea, a lake,
    # boats or canoes: an event by its own tag, a pool line by its own, a trip's place by the place's.
    for ev in me.all_events():
        page = ev.pages[0]
        words = " ".join([page.text] + [c.label for c in page.choices] + [o.result for c in page.choices
                                                                          for o in c.outcomes])
        assert bool(WATER.search(words)) == ("F22" in ev.content), ev.title
    assert [ev.more.id for ev in me.all_events() if "F22" in ev.content] == ["E13"]   # the lake and the canoe
    for p in me.TRIP_PLACES:
        place_words = " ".join([p.name, p.funny.text, p.souvenir] + [a.text for a in p.activities])
        if "F22" in p.content:
            assert WATER.search(place_words), p.name
            continue
        for x in p.activities + (p.funny,):
            assert bool(WATER.search(x.text)) == ("F22" in x.content), x.text
    assert sorted(p.name for p in me.TRIP_PLACES if "F22" in p.content) == [
        "a cruise", "a lake cabin", "a tropical island", "a water park", "the beach"]
    for pool in (me.TRIP_OPENINGS, me.TRIP_CLOSINGS_NICE, me.TRIP_CLOSINGS_BITTERSWEET, me.MILESTONE_LINES,
                 me.MILESTONE_REACTIONS, me.NEWS_LINES):
        for x in pool:
            text = me._texts([x])[0]
            assert bool(WATER.search(text)) == (isinstance(x, me.Line) and "F22" in x.content), text


def test_deep_water_tagged_events_and_lines_are_filtered():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert by_id["E13"].tags() == {"F22"}
    assert not _native_keeps(by_id["E13"], {"F22"}) and _native_keeps(by_id["E13"], set())
    f22 = ce.filters_mask({"F22"})
    assert _native_events()["E13"][2] == f22                          # the DLL's table holds the tag
    # a ticked F22 leaves out the five places by the water, and the swimming milestone
    offered = {p.name for p in me.trip_places_offered(500, {"F22"})}
    assert len(offered) == 11 and not offered & {"a cruise", "a lake cabin", "a tropical island", "a water park",
                                                 "the beach"}
    aquarium = next(p for p in me.TRIP_PLACES if p.name == "the aquarium")
    assert len(me.lines_kept(aquarium.activities, {"F22"})) == 2 and "the aquarium" in offered
    assert [x.text for x in me.lines_kept(me.MILESTONE_LINES, {"F22"}) if me.fits(x, 7)] == [
        "tied (his/her) shoes all by (himself/herself)", "read a whole chapter book out loud",
        "wrote (his/her) first poem (it rhymes \"cat\" with \"cat\")"]
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert len(re.findall(rf"^    \{{ TR_N\(L\"[^\"]*\"\), \d+, 0x{f22:08X}u, ", inc, re.M)) == 5
    assert re.search(rf'learned to swim without the floaties"\), 100, 280, 0x{f22:08X}u, ', inc)
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    open_ = _body(src, "static bool MxPlaceOpen(")
    assert "if (pl.filters & gContentFilters) return false;" in open_


# ---------------------------------------------------------------- what the words take for granted (fix/more-events-needs-child)
# An event whose words take a child, a job or a spouse of its person for granted needs them (Every Random Event Can
# Happen skips these, as it skips the ages); one whose choice or outcome takes money needs the family to have it.
PERSON_NEEDS = {
    "E21": ("their child 5+",),                  # The Handmade Card: "a card your child made you at school"
    "E26": ("a job",),                           # Employee of the Month: "the wall by the break room"
    "E27": ("a job",),                           # Retirement Party at Work: "She trained half the office, including you"
    "E28": ("a job",),                           # A Thank-You From a Customer: "I told your manager"
    "P38": ("a job", "their child 5+"),          # The Big Presentation: "at work tomorrow ... The kids can now give it too"
    "P33": ("two people", "a spouse at home"),   # Anniversary Dinner: "It's an anniversary!"
    "P44": ("their child 5+",),                  # The Parent Who Wanted to Understand: "Hug Your Child First"
    "P47": ("a job",),                           # A New Name at Work: "at work"
    "P50": ("a spouse at home",),                # The Couple and the New Name: "(Spouse) has been thinking"
    "P51": ("single",),                          # Happy Without Romance: "when (Name) will settle down"
    "P55": ("single",),                          # A Close Friend: feelings for a friend, never someone married
    "P56": ("a same-sex spouse at home",),       # Still Sweethearts: "(Name) and (Spouse)", two elders
    "P57": ("a same-sex spouse at home",),       # Renewing Their Vows: "vows"
    "P58": ("their child 5+", "a same-sex spouse at home"),   # Family Day at School: "their child", "(Spouse)"
    "P63": ("a spouse at home",),                # Changing Together: "(Name) and (Spouse)"
    "P64": ("a spouse at home",),                # New to the Family, New Name: "Since marrying (Spouse)"
}
TAKEN_FOR_GRANTED = {
    "their child 5+": re.compile(r"(?i)\byour child\b|\bthe kids\b"),
    "a job": re.compile(r"(?i)\bat work\b|\byour manager\b|\bthe office\b|\bbreak room\b"),
    # (Spouse) too: the spouse's name needs a spouse at home, or a same-sex one (vf1_more_events.SPOUSE_NEEDS)
    "a spouse at home": re.compile(r"(?i)\banniversary\b|\bspouse\b"),
    # a same-sex couple at home (plan step 5): never a guess from "two moms" in a story about someone else's family
    "a same-sex spouse at home": re.compile(r"(?i)\btwo moms\b|\btwo dads\b|\bvows\b"),
}


def _native_needs() -> dict[str, int]:
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    rows = re.findall(r'^    \{ TR_N\(L"[^"]*"\), \d, -?\d+, -?\d+, 0x([0-9A-F]+)u, .*// (\w\d\d)$', inc, re.M)
    return {eid: int(mask, 16) for mask, eid in rows}


def test_an_event_needs_what_its_words_take_for_granted():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {eid: by_id[eid].more.needs for eid in PERSON_NEEDS} == PERSON_NEEDS
    assert set(TAKEN_FOR_GRANTED) <= set(me.NEEDS)
    for ev in me.all_events():
        page = ev.pages[0]
        words = " ".join([ev.title, page.text] + [c.label for c in page.choices])
        for need, pattern in TAKEN_FOR_GRANTED.items():
            has = need in ev.more.needs
            if need == "a spouse at home":       # a same-sex spouse at home is a spouse at home too
                has = bool(set(ev.more.needs) & set(me.SPOUSE_NEEDS))
            if need == "a same-sex spouse at home":
                # "two moms", "two dads" and "vows" need the couple at home; the couple's own events say who it is
                # with (Spouse) rather than those words (Still Sweethearts, Family Day at School)
                assert not pattern.search(words) or has, (ev.more.id, need)
                assert not has or me.uses_spouse(ev), (ev.more.id, need)
                continue
            assert bool(pattern.search(words)) == has, (ev.more.id, need)
    native = _native_needs()
    for eid, needs in PERSON_NEEDS.items():
        for need in needs:
            assert native[eid] >> me.NEEDS[need] & 1, (eid, need)
    assert not any(native[eid] >> 7 for eid in native if eid not in PERSON_NEEDS)
    # the DLL: the person's own needs after the ages (and skipped with Every Random Event Can Happen)
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "enum { ME_NEED_CHILD = 7, ME_NEED_JOB = 8, ME_NEED_SPOUSE = 9 };" in src
    assert [me.NEEDS[n] for n in ("their child 5+", "a job", "a spouse at home")] == [7, 8, 9]
    fits = _body(src, "static bool MePersonFits(")
    skip, age = fits.index("if (MeRelaxed()) return true;"), fits.index("MeAge(i)")
    for check in ("(e.needs & (1u << ME_NEED_JOB)) && !HasCareer(i)",
                  "(e.needs & (1u << ME_NEED_CHILD)) && !MeHasOwnChild(i)",
                  "(e.needs & (1u << ME_NEED_SPOUSE)) && MeSpouseAtHome(i) < 0"):
        assert skip < age < fits.index(check), check
    child = _body(src, "static bool MeHasOwnChild(")
    assert "age >= 100 && age < 380 && MeChildOf(c, p)" in child and "MeAtHome(c)" in child
    of = _body(src, "static bool MeChildOf(")
    assert "MeSameName(child + 0x2A68, name) || MeSameName(child + 0x2A82, name)" in of   # either parent's name
    assert '"Joey"' in of and "child + 0x2A9C" in of and "MeSameName(child + 0x2A82, Villager(other) + 0x2A44)" in of
    # an adopted child has no parent names: the current Family Tree record lists it under the couple
    assert of.index("if (MeInParentsRecord(c, p)) return true;") < of.index('"Joey"')
    record = _body(src, "static bool MeInParentsRecord(")
    assert "p != FounderSlot() && p != SpouseSlot()" in record and "r + 0x1B8 + k * 0xD8" in record
    assert "peep[0x1A] && *(const int *)(peep + 0x28) == c" in record
    married = _body(src, "static int MeSpouseAtHome(")   # the couple of any generation (test_more_events_couples)
    assert "int s = MeSpouseOf(i);" in married and "MeAtHome(i) && MeAtHome(s)" in married


def test_work_news_needs_a_job():
    work = [x.text for x in me.NEWS_LINES if x.flag & me.MX_FLAG_WORK]
    assert len(work) == 5
    assert [x.text for x in me.NEWS_LINES if me.fits(x, 30, job=False)] == []      # an adult with no job: no news
    assert [x.text for x in me.NEWS_LINES if me.fits(x, 30)] == work
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    fits = _body(src, "static bool MxFits(")
    assert fits.index("if (person < 0) return true;") < \
        fits.index("if ((l.flags & MX_FLAG_WORK) && !HasCareer(person)) return false;")


def test_an_event_that_takes_money_needs_the_family_to_have_it():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    costs = {eid: me.money_needed(ev) for eid, ev in by_id.items() if me.money_needed(ev)}
    assert costs == {"P01": 15, "P20": 20, "P27": 1, "P33": 40, "P36": 10}
    src = (NATIVE / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "static int MeCost(" not in src     # the unscaled twin is gone: MeCostNow is the one price check
    cost = _body(src, "static int MeCostNow(")
    assert "if (f.code != CE_MONEY || least >= 0) continue;" in cost and "if (take > cost) cost = take;" in cost
    needs = _body(src, "static bool MeNeedsHold(")
    assert needs.index("(float)cost > CurrentMoney() - (float)gMeHeld") < needs.index("if (MeRelaxed())")
    picked = _body(src, "static void MePlayPicked(")
    assert picked.index("gMeHeld = cost;") < picked.index("MePickPerson(k)")
