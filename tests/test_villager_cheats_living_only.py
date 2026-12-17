"""Villager Cheats never revive anyone, and a written custom event the Content Filters keep out is listed, marked
and never played (as in the Virtual Families 2 patcher).

Max health writes 100 into the health field, and a health of 0 is how the game marks someone who has died. So the
cheat must only ever reach living family members at home: VillagerPresent is the slot's present flag AND a health
above 0, the one caller skips every slot that is not present, and ApplyVillagerCheat itself refuses such a slot (so
a later caller cannot revive anyone either)."""
import re

from conftest import ROOT

VF1FUN = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
CUSTOM = (ROOT / "native" / "vf1fun" / "custom_events.inc").read_text(encoding="utf-8")


def _body(source: str, signature: str) -> str:
    start = source.index(signature)
    depth, i = 0, source.index("{", start)
    for j in range(i, len(source)):
        depth += {"{": 1, "}": -1}.get(source[j], 0)
        if depth == 0:
            return source[i:j + 1]
    raise AssertionError(signature)


def test_villager_present_means_alive_at_home():
    body = _body(VF1FUN, "static bool VillagerPresent(int i)")
    assert "v[0x13574] != 0" in body                      # the slot's present flag
    assert "*(int *)(v + 0x2AE0) > 0" in body             # health (state +0x2AD4 + 0x0C) above 0: alive
    assert re.search(r"STAT_HEALTH = 0x0C", VF1FUN)


def test_max_health_refuses_a_dead_or_departed_slot():
    body = _body(VF1FUN, "static void ApplyVillagerCheat(int i, int id)")
    first = body.splitlines()[1].strip()
    assert first == "if (i < 0 || i >= VillagerSlots || !VillagerPresent(i)) return;"
    assert body.index("!VillagerPresent(i)") < body.index("STAT_HEALTH) = 100")


def test_every_caller_skips_slots_that_are_not_present():
    calls = [m.start() for m in re.finditer(r"\bApplyVillagerCheat\(i, id\);", VF1FUN)]
    assert calls, "ApplyVillagerCheat is called"
    for at in calls:
        loop = VF1FUN[VF1FUN.rindex("for (int i = 0; i < VillagerSlots; ++i)", 0, at):at]
        assert "if (!VillagerPresent(i) || (who >= 0 && who != i)) continue;" in loop
    # the only call outside its own definition
    assert len(re.findall(r"\bApplyVillagerCheat\(", VF1FUN)) == len(calls) + 1


def test_written_event_kept_out_is_listed_marked_and_not_played():
    # only a written event, kept out by F08 (its sickness) or by F27 (a gender presentation), each named on its own
    kept = _body(CUSTOM, "static bool CeKeptOut(const CeEvent &ev)")
    assert "return CeKeptOutBy(ev) != 0;" in kept
    by = _body(CUSTOM, "static unsigned CeKeptOutBy(const CeEvent &ev)")
    assert by.splitlines()[1].strip() == "if (!ev.written) return 0;"
    assert "if ((gContentFilters & kCeSickFilter) && CeEventSickens(ev)) kept |= kCeSickFilter;" in by
    assert "if ((gContentFilters & kCeLastingFilter) && CeEventHas(ev, CE_PRESENTATION)) kept |= kCeLastingFilter;" in by
    fill = _body(CUSTOM, "static void CeFillList(HWND dlg, int select)")
    assert "CeKeptOut(gCustomEvents[i])" in fill
    assert 'TR(L"kept out by your Content Filters")' in fill   # VF2's words
    assert fill.index("CeKeptOut") < fill.index("LB_ADDSTRING")  # still listed, after the mark
    # an event from the library or queued in the editor is bought in CeBuy: refused there before it waits
    buy = _body(CUSTOM, "static bool CeBuy(HWND owner, int index, int who)")
    refuse = "if (const unsigned kept = CeKeptOutBy(ev)) {"
    assert buy.index(refuse) < buy.index("gCustomPending = index + 1")
    refused = buy[buy.index(refuse):buy.index("CeRiskOk")]
    assert "return false;" in refused and "CeLogPurchase(PURCHASE_REFUSED" in refused
    for f in ("(F08)", "(F27)", "(F08, F27)"):                  # the refusal names the filter that keeps it out
        assert f in refused
    note = _body(CUSTOM, "static wchar_t *CeNotOfferedNote()")
    # and named under "Not offered:" in the library, a line for each filter that keeps it out
    assert "const unsigned kept = CeKeptOutBy(gCustomEvents[i]);" in note
    assert "keep out (F08)." in note and "keep out (F27)." in note
