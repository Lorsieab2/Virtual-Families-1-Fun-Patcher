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


def test_every_event_parses_and_vf1_builds_38():
    events = me.all_events()
    assert len(events) == 40
    assert [ev.problems for ev in events if ev.problems] == []
    vf1 = me.events_for("VF1")
    assert len(vf1) == 38
    assert sum(ev.more.kind == "email" for ev in vf1) == 20
    assert {ev.more.id for ev in events} - {ev.more.id for ev in vf1} == {"P16", "P17"}   # Virtual Families 2 only
    assert len({ev.title for ev in events}) == 40


def test_the_generated_table_is_fresh():
    # line ends follow the checkout (core.autocrlf), so compare the text, not the bytes
    assert (NATIVE / "more_events_data.inc").read_bytes().replace(b"\r\n", b"\n") == \
        gen_more_events.render().replace(b"\r\n", b"\n"), \
        "run python tools/gen_more_events.py"


def test_the_table_holds_the_default_chance_and_count():
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert "ME_COUNT = 38, ME_REPLACE_DEFAULT = 30 }" in inc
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
    assert tokens <= set(me.PLACEHOLDERS.values())
    strings = json.loads((ROOT / "data" / "vf1_patch_strings.json").read_text(encoding="utf-8"))["strings"]
    english = {s["english"] for s in strings}
    for ev in me.events_for("VF1"):
        assert ev.title in english
        assert me.with_placeholders(ev.pages[0].text) in english
        for c in ev.pages[0].choices:
            assert not c.label or me.with_placeholders(c.label) in english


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
    for other in ("events.inc", "custom_events.inc"):
        assert "gMeReplacePercent" not in (NATIVE / other).read_text(encoding="utf-8")
    assert "GetRandom" not in src                             # never the game's rand() for a roll or a draw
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
    # technically impossible one (TV Night's TV). The replacement chance does not read it.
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
