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


def test_the_table_holds_the_share_and_count():
    inc = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
    assert "ME_COUNT = 38, ME_REPLACE_LOW = 30, ME_REPLACE_HIGH = 50" in inc
    assert (me.REPLACE_PERCENT_LOW, me.REPLACE_PERCENT_HIGH) == (30, 50)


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
    assert "{ 0x445353, 0xE8, 0x41B360 }" in src
    mail = (NATIVE / "event_mail.inc").read_text(encoding="utf-8")   # the e-mail's call: picked e-mails first
    assert "{ 0x44507D, 0xE8, 0x41B3A0 }" in mail and "return MeNaturalEmail(events, 0, scene);" in mail
    assert "ME_REPLACE_LOW + CeRandom(ME_REPLACE_HIGH - ME_REPLACE_LOW + 1)" in src
    assert "GetRandom" not in src                              # never the game's rand() for a roll or a draw
    fun = (NATIVE / "vf1fun.cpp").read_text(encoding="utf-8")
    assert '#include "more_events.inc"' in fun and "InstallMoreEvents();" in fun
    events = (NATIVE / "events.inc").read_text(encoding="utf-8")
    assert "MePlayPicked(index - kPickMoreBase, scene)" in events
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
