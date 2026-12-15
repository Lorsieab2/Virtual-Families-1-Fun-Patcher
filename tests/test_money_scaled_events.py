"""Random Events Scale With Money (setting EventsScaleWithMoney; native/vf1fun/money_events.inc): the owner's decision
Q55, "Scale by money only" -- the Virtual Villagers Fun Patcher's "Island Events Scale With Stored Food and Tech
Points" (VVFP-ref origin/main native/vvfp_island_events_scale/vvfp_island_events_scale.c), with the family's money as
the stored amount: a Random Event's money gain or loss becomes the game's own amount plus a tenth of the family's
money (rounded down), never less than the game's own amount, with its own sign.

* always: the rule (vf1_game_mechanics.money_scaled, the DLL's MsScaled), its source, which events it scales and
  when, that it is off when the row is unticked, that Custom Events keep their amounts, the row (off in both
  Defaults, ticked by Select All, its words, its guide);
* with the vanilla executable (VF1_VANILLA_DIR): every call site holds the bytes the DLL expects, each scaled event
  sets its award where the DLL reads it, and its words show "${award}" (a named price shows a fixed number);
* emulated (the MSVC toolchain): the DLL's own code with the game's, in unicorn (tests/kids_emu.py).

Not here (needs the running game): the popups and the Family History log in play.
"""
from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

FUN = ROOT / "native" / "vf1fun"
SOURCE = FUN / "vf1fun.cpp"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def code_only(text: str) -> str:
    return re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))


MONEY = _read(FUN / "money_events.inc") if (FUN / "money_events.inc").is_file() else ""
CPP = _read(SOURCE)
CUSTOM = _read(FUN / "custom_events.inc")
MORE = _read(FUN / "more_events.inc")
MANIFEST = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
ROW_ID = "EventsScaleWithMoney"
LABEL = "Random Events Scale With Money"

# The game's events whose money is the event's own award (+8, "${award}" in its words), and when the dialog has it:
# 1 when it opens (after CalcAward, vtable +0x3C), 2 when choice A is clicked (after the result text, +0x2C), 4 the
# electric bill's own "no more than the money there is" (traced in the vanilla disassembly; see money_events.inc).
OPEN, CLICK, CLAMP = 1, 2, 4
SCALED = {2: OPEN | CLAMP, **{n: OPEN for n in (3, 5, 6, 10, 11, 22, 23, 24, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35,
                                              36, 38, 39, 45, 46, 63)},
          58: OPEN | CLICK, 55: CLICK, 70: CLICK}
# A price the words name before the choice: never scaled (event: its MoneyAdjust site and the float it takes).
NAMED_PRICES = {55: (0x418C4B, 0x4B55BC, -20.0), 56: (0x418DB0, 0x4B560C, -100.0), 59: (0x41904B, 0x4B56E8, -10.0),
                60: (0x4190E8, 0x4B55BC, -20.0), 61: (0x419188, None, -20.0), 62: (0x419248, None, -50.0),
                65: (0x41966B, 0x4B58A8, -250.0), 66: (0x419798, 0x4B58FC, -5.0), 71: (0x419C78, 0x4B5A68, -25.0)}


# ===================================================================== the rule
def test_the_rule_is_vvs_stored_rule_with_the_money():
    import vf1_game_mechanics as gm
    s = gm.money_scaled
    assert s(50, 5000) == 550 and s(-50, 5000) == -550          # a gain and a loss grow the same way
    assert s(300, 5000.0) == 800                                  # VV's own example, in dollars
    assert s(50, 9) == 50 and s(50, 19.99) == 51                  # a tenth of the whole dollars, rounded down
    assert s(50, 0) == 50 and s(-50, -40) == -50                  # never less than the game's own amount
    assert s(0, 5000) == 0                                        # no gain or loss stays none
    assert s(2**31 - 10, 4_000_000_000) == 2**31 - 1              # kept within a 32-bit int
    assert s(-(2**31) + 10, 4_000_000_000) == -(2**31)
    assert s(-5, 4_000_000_000) == -400_000_005                   # the Clamp Max Money and Food maximum


def test_the_dll_has_the_same_rule():
    body = code_only(MONEY.split("static int MsScaledWith(int amount, long long money) {", 1)[1].split("\n}\n", 1)[0])
    assert "if (amount == 0) return 0;" in body
    assert "long long tenth = (money > 0 ? money : 0) / 10;" in body
    assert "static int MsScaled(int amount) { return MsScaledWith(amount, MsMoney()); }" in MONEY
    held = code_only(MONEY.split("static int MsMoreHeld(int amount, int held) {", 1)[1].split("\n}\n", 1)[0])
    assert "return MsScaledWith(amount, MsMoney() - (held > 0 ? held : 0));" in held
    assert "amount > 0 ? (long long)amount + tenth : (long long)amount - tenth" in body
    assert "if (out > 0x7FFFFFFFLL) out = 0x7FFFFFFFLL;" in body and "if (out < -0x7FFFFFFFLL - 1)" in body
    money = code_only(MONEY.split("static long long MsMoney() {", 1)[1].split("\n}\n", 1)[0])
    assert "float money = CurrentMoney();" in money and "return money > 0.f ? (long long)money : 0;" in money


def test_the_dll_scales_exactly_these_events():
    when = code_only(MONEY.split("static int MsWhen(int n) {", 1)[1].split("\n}\n", 1)[0])
    got = {}
    for cases, rule in re.findall(r"((?:case \d+: )+)return ([A-Z_ |]+);", re.sub(r"\s+", " ", when)):
        value = sum({"MS_OPEN": OPEN, "MS_CLICK": CLICK, "MS_CLAMP": CLAMP}[w.strip()] for w in rule.split("|"))
        for n in re.findall(r"case (\d+):", cases):
            got[int(n)] = value
    assert got == SCALED
    assert not set(got) & (set(NAMED_PRICES) - {55})              # #55's prize is scaled, its ticket price is not


def test_off_when_the_row_is_unticked():
    install = code_only(MONEY.split("static void InstallMoneyScaledEvents(bool on) {", 1)[1].split("\n}\n", 1)[0])
    assert install.lstrip().startswith("gMoneyScaleOn = on;")
    assert "if (!gMoneyScaleOn || gMsInstalled) return;" in install
    # all three sites the game's own, or nothing is written (and the patch is off)
    checks = install.index("BytesAre(0x41AE21") < install.index("InstallJump(0x41AE21")
    assert checks and "SliderCallHolds(kMsWindowCall, 0)" in install and "gMoneyScaleOn = false;" in install
    # every path that scales asks the row first
    for fn in ("static void __cdecl MsDialogOpen(", "static void __cdecl MsDialogClick(",
               "static void __fastcall MsWindowPay(", "static int MsMore("):
        body = code_only(MONEY.split(fn, 1)[1].split("\n}\n", 1)[0])
        assert "gMoneyScaleOn" in body, fn
    assert '#include "money_events.inc"' in CPP
    assert CPP.index('#include "events.inc"') < CPP.index('#include "money_events.inc"') < \
        CPP.index('#include "custom_events.inc"')
    startup = CPP.split("VF1Fun_Startup() {", 1)[1]
    assert 'InstallMoneyScaledEvents(SettingOn(L"EventsScaleWithMoney", false));' in startup


def test_custom_events_keep_their_own_amounts():
    # More Events' money is scaled only while one plays (gCeMore); a custom event never sets it
    assert code_only(CUSTOM).count("MsMore(") == 1
    assert "if (x.code == CE_MONEY && gCeMore) x.a = MsMore(x.a);" in CUSTOM
    lines = CUSTOM.split("static void CeLinesFor(", 1)[1].split("\n}\n", 1)[0]
    assert lines.index("x.a = draw ? CeAmount(x)") < lines.index("MsMore(x.a)") < lines.index("if (ranged) x.b = x.a;")
    # the money made is the amount the line says (CeAmount of a drawn effect is x.a)
    assert "case CE_MONEY: MoneyAdjust(Money, (float)CeAmount(x), false);" in CUSTOM
    for name in ("gCeMore = true;",):
        assert name not in code_only(CUSTOM)
    # the trip's price stays what its button says; what an event may take is checked as it would be scaled
    trip = MORE.split("static int MxTrip(int person, void *scene) {", 1)[1].split("\n}\n", 1)[0]
    assert trip.index("gMsUnscaled = true;") < trip.index("MxWithLines(MxTripStory") < trip.index("gMsUnscaled = false;")
    # ... from the money left once Pick an Event's held price is paid (Codex P2 on #318: the full balance made The Ice
    # Cream Truck $235 against $200 left with $2,200 and a $2,000 price; after the purchase it is $35)
    assert "int take = named ? -least : -MsMoreHeld(least, gMeHeld);" in MORE
    assert "int cost = MeCost(e);\n    if (cost > 0" not in MORE


# Codex P2 on #318 (018a24e): a More Events choice whose button names its price ("Buy Ice Cream for Everyone ($15)")
# took $515 with $5,000. The owner's rule: a price the words name before the choice stays what they say.
QUOTED = {("P01", "Buy Ice Cream for Everyone ($15)"), ("P20", "Call Somebody ($20)"),
          ("P27", "Leave a Dollar Under the Pillow")}


def _more_rows():
    """The ids of gMoreEvents' rows, in order (more_events_data.inc), with each row's text."""
    data = _read(FUN / "more_events_data.inc")
    table = data.split("static const MeInfo gMoreEvents[ME_COUNT] = {", 1)[1].split("\n};", 1)[0]
    return [(m.group(2), m.group(1)) for m in re.finditer(r"^    (\{ .*\}),   // ([EP]\d\d)$", table, re.M)]


def test_a_price_a_more_events_button_names_stays_what_it_says():
    sys.path.insert(0, str(ROOT / "patcher"))
    import vf1_more_events as me
    named = {(ev.more.id, c.label) for ev in me.all_events() for page in ev.pages for c in page.choices
             if me.names_its_price(c)}
    assert named == QUOTED
    # MeTell (the result page MeAnswer shows and makes) and what an event may take (MeCostNow) both leave them
    tell = code_only(MORE.split("static bool MeTell(", 1)[1].split("\n}\n", 1)[0])
    assert tell.index("gMsUnscaled = MeKeepsItsAmount(e, out);") < tell.index("CeResultText(") < \
        tell.index("gMsUnscaled = false;")
    cost = code_only(MORE.split("static int MeCostNow(", 1)[1].split("\n}\n", 1)[0])
    assert "MeKeepsItsAmount(" in cost


# The main PC's answer on #318 (2026-12-15): an outcome whose WORDS imply a fixed small amount (a coin, a tip, pocket
# change, a few dollars...) keeps it too, whether the words are the event's text, its button or its result, and an
# event with no choice counts. Each (event, choice, outcome) that keeps its amount, and the words that say so.
KEPT = {("P01", 0, 0), ("P20", 1, 0), ("P27", 0, 0),          # the button names the price
        ("P19", 0, 0), ("E02", 0, 0), ("E04", 0, 0), ("E07", 0, 0),
        ("P36", 0, 1)}                                         # its result: "went out for ice cream anyway"
SMALL = {"P19": "a coin under the pillow", "E02": "a small thank-you", "E04": "your loose change",
         "E07": "we forgive every late fee"}


def test_an_amount_the_words_name_or_call_small_stays_what_they_say():
    sys.path.insert(0, str(ROOT / "patcher"))
    import vf1_more_events as me
    events = {ev.more.id: ev for ev in me.all_events()}
    kept = {(ev.more.id, c_i, o_i) for ev in events.values() for c_i, c in enumerate(ev.pages[0].choices)
            for o_i, o in enumerate(c.outcomes) if me.keeps_its_amount(ev.pages[0], c, o)}
    assert kept == KEPT
    for eid, words in SMALL.items():
        assert words in events[eid].pages[0].text, eid
        assert me.names_a_small_amount(events[eid].pages[0].text), eid
    for words in ("a tip", "some pocket change", "a few dollars", "two coins", "$5", "went out for ice cream anyway",
                  "an ice-cream cone"):
        assert me.names_a_small_amount(words), words
    for words in ("Help Set It Up", "Go Out to Dinner", "Tidy Town Award", "Enjoy the Free Watering"):
        assert not me.names_a_small_amount(words), words
    # The Big Game's loss is its result's ice cream (the main PC, 2026-12-15); Anniversary Dinner's dinner out stays
    # scaled: neither its text nor its button names a small amount
    big = events["P36"].pages[0].choices[0].outcomes[1]
    assert "ice cream" in big.result and me.names_a_small_amount(big.result)
    dinner = events["P33"].pages[0]
    assert not any(me.names_a_small_amount(w) for w in [dinner.text] + [c.label for c in dinner.choices])
    # only money is kept: a choice with no money (The Lost Tooth's "Leave a Shiny Coin") marks nothing
    assert not any(eid == "P27" and c == 1 for eid, c, _ in kept)
    # the table marks them: bit k of the row's last value is outcome k, in choice order (as outcomeFilters)
    for eid, row in _more_rows():
        mask = int(re.search(r", (0x[0-9A-F]+)u \}$", row).group(1), 16)
        outs = [(c_i, o_i) for c_i, c in enumerate(events[eid].pages[0].choices) for o_i in range(len(c.outcomes))]
        want = sum(1 << k for k, (c_i, o_i) in enumerate(outs) if (eid, c_i, o_i) in KEPT)
        assert mask == want, eid
    assert "unsigned kept;" in MORE.split("struct MeInfo {", 1)[1].split("};", 1)[0]


def test_no_named_price_and_not_the_money_routine():
    code = code_only(MONEY).upper()
    for site, _, _ in NAMED_PRICES.values():
        assert f"0X{site:X}" not in code
    assert "0X422740" in code                    # only as The Broken Window's call's target, checked before it is moved
    assert code.count("WRITECODE(") == 0         # three call sites through InstallJump / SliderRetarget


# ===================================================================== the row
def _row():
    rows = [r for r in MANIFEST["settings"] if r["id"] == ROW_ID]
    assert len(rows) == 1, "the manifest has no Random Events Scale With Money row"
    return rows[0]


def test_the_row_is_off_in_both_defaults_ticked_by_select_all_and_mirrors_vvs_words():
    import vf1_patcher_gui as gui
    import vf1_patcher as vp
    row = _row()
    assert row["label"] == LABEL and row["default"] is False and row["category"] == "optional"
    ids = [r["id"] for r in MANIFEST["settings"]]
    assert ids.index(ROW_ID) == ids.index("EveryEventCanHappen") + 1
    # VV's defaults (the main PC, 2026-12-15): VV's stored row is off in Default Patches and in Owner's Defaults
    assert ROW_ID in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    settings = vp.manifest_settings(MANIFEST)
    assert ROW_ID in vp.select_all_selection(settings)
    text = row["description"]
    for words in ("money gains and losses grow with what the family has",
                  "the game's own amount plus a tenth of the family's money at that moment, rounded down, and never "
                  "less than the game's own amount",
                  "with $5,000 a gain of $50 becomes $550, and a loss of $50 becomes a loss of $550",
                  "Their popups show the scaled amount", "Custom Events keep their own amounts",
                  "Nothing is saved, so the patch can be ticked or unticked at any time",
                  "Off by default and in Owner's Defaults, as the Virtual Villagers Fun Patcher's; Select All "
                  "Patches ticks it.", "**Needs no other patch.**",
                  # the unscaled cases, in plain words
                  "the $20 lottery ticket, the $100 C.O.D.",
                  "the pay a career brings after Professional Network, Professional Association Award or "
                  "Professional Career Training"):
        assert words in text, words
    assert "Owner's Defaults and Select All Patches tick it" not in text


def test_the_row_text_fits():
    import vf1_how_to_use as how
    row = _row()
    longest = max(len(r["label"]) for r in MANIFEST["settings"] if r["id"] != ROW_ID)
    assert len(row["label"]) <= longest
    assert len(row["description"]) <= max(len(r["description"]) for r in MANIFEST["settings"] if r["id"] != ROW_ID)
    guide = how.guide_lines()[f"patch:{ROW_ID}"]
    assert 3 <= len(guide) <= how.MAX_LINES and sum(map(len, guide)) <= how.MAX_GUIDE_CHARS
    assert all(len(line) <= how.MAX_LINE_CHARS for line in guide)
    strings = json.loads((ROOT / "data" / "vf1_window_strings.json").read_text(encoding="utf-8"))
    names = {s["name"] for s in (strings["strings"] if isinstance(strings, dict) else strings)}
    assert f"setting.{ROW_ID}.label" in names


def test_game_mechanics_and_readme_name_it():
    import vf1_game_mechanics as gm
    assert gm.PATCH_SETTINGS[ROW_ID] == (LABEL, False)
    assert any(f"with_patcher(\"{ROW_ID}\"" in line for line in _read(ROOT / "patcher" / "vf1_game_mechanics.py")
               .splitlines())
    assert LABEL in _read(ROOT / "README.md")
    fact = next(f for f in gm.facts() if f"({gm.setting(ROW_ID)}" in f.text) if hasattr(gm, "facts") else None
    line = fact.text if fact else _read(ROOT / "patcher" / "vf1_game_mechanics.py")
    for words in ("the lottery ticket, the C.O.D.", "the pay a career brings after Professional Network"):
        assert words in line.replace("\n", " "), words
    assert LABEL in _read(ROOT / "release" / "Transparency Log.txt")


# ===================================================================== the vanilla executable
def _image():
    pefile = pytest.importorskip("pefile")
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    data = exe.read_bytes()
    img = pefile.PE(data=data).get_memory_mapped_image()
    return data, (lambda va, n: bytes(img[va - 0x400000:va - 0x400000 + n]))


def _vtables(at):
    """Each event's vtable, from the constructor 0x419EE0 (`mov dword [eax], vtable` then `mov [list + 4n], eax`)."""
    code = at(0x419EE0, 0x1000)
    out, last = {}, None
    for i in range(len(code) - 6):
        if code[i:i + 2] == b"\xC7\x00":
            last = struct.unpack_from("<I", code, i + 2)[0]
        elif code[i] == 0xA3 and last is not None:
            n = (struct.unpack_from("<I", code, i + 1)[0] - 0x502090) // 4
            if 1 <= n <= 71 and n not in out:
                out[n] = last
    assert len(out) == 71
    return out


def test_the_call_sites_hold_what_the_dll_expects():
    _, at = _image()
    # the dialog's CalcAward call (mov edx, [ecx]; mov eax, [edx+0x3C]; call eax), then the jump's place
    assert at(0x41AE1A, 7) == bytes.fromhex("8b118b423cffd0")
    assert at(0x41AE21, 8) == bytes.fromhex("399e380800007536")
    # the click: the result text (mov edx, [edx+0x2C]; push eax; call edx), then push eax; mov ecx, esi; call 0x419E50
    assert at(0x41B144, 6) == bytes.fromhex("8b522c50ffd2")
    assert at(0x41B14A, 8) == b"\x50\x8B\xCE\xE8" + struct.pack("<i", 0x419E50 - 0x41B152)
    assert at(0x41B13E, 6) == bytes.fromhex("8b8630080000")       # the choice the click passes: dialog +0x830
    assert at(0x41AE03, 3) == bytes.fromhex("8b4e50")             # the event: dialog +0x50
    # The Broken Window: push 1; push ecx; mov ecx, Money; fstp [esp]; call CMoney::Adjust
    assert at(0x41863F, 5) == b"\xE8" + struct.pack("<i", 0x422740 - 0x418644)
    for stock in ("399e38080000", "508bcee8feecffff"):
        assert stock in MONEY.replace("0x", "").replace(", ", "").lower().replace(" ", "")


def test_each_scaled_event_sets_its_award_where_the_dll_reads_it():
    _, at = _image()
    vt = _vtables(at)
    slot = lambda n, k: struct.unpack("<I", at(vt[n] + 4 * k, 4))[0]   # noqa: E731
    sets_award = (b"\x89\x46\x08", b"\xC7\x41\x08", b"\x89\x41\x08", b"\xC7\x46\x08")   # mov [esi/ecx + 8], ...
    for n, rule in SCALED.items():
        if rule & OPEN and n not in (58, 63):
            assert any(s in at(slot(n, 15), 0x60) for s in sets_award), n           # its CalcAward
        impact = slot(n, 12 if n >= 55 else 13)
        assert b"\xE8" in at(impact, 0x40), n
    assert any(s in at(slot(63, 1), 0x150) for s in (b"\x01\x4E\x08", b"\x01\x56\x08", b"\x01\x7E\x08"))   # CanFire
    assert b"\xC7\x41\x08\xF4\x01\x00\x00" in at(slot(58, 11), 0x20)                 # its result text: $500
    assert b"\x89\x4E\x08" in at(slot(70, 14), 0x30)                                 # its choice: the bill
    assert b"\x89\x46\x08" in at(slot(55, 11), 0x60)                                 # its result text: the prize
    for n, (site, constant, amount) in NAMED_PRICES.items():
        code = at(site - 0x11, 0x16)
        if constant is not None:
            assert struct.pack("<I", constant) in code, n
            assert struct.unpack("<f", at(constant, 4))[0] == amount, n
        assert at(site, 1) == b"\xE8", n


def test_the_words_show_the_award_and_name_the_prices():
    data, at = _image()
    import vf1_translation_strings as ts
    table = ts.read_table(data)
    vt = _vtables(at)

    def words(n):
        code = at(struct.unpack("<I", at(vt[n] + 12, 4))[0], 5)
        assert code[0] == 0xB8, n                                   # mov eax, string id; ret
        return table[struct.unpack_from("<I", code, 1)[0]][1]
    for n, rule in SCALED.items():
        if rule & OPEN:
            assert "${award}" in words(n), n
    assert "${award}" in table[0x597][1] and "${award}" in table[0x5F3][1]   # the lottery prize, the bird's bill
    for n, (_, _, amount) in NAMED_PRICES.items():
        if n != 59:
            assert f"${-int(amount)}" in words(n), n
    assert "$100" in table[0x5AF][1]                                          # the contest's prize, fixed words


# ===================================================================== emulated
# A small harness DLL that includes native/vf1fun/vf1fun.cpp exports the pieces; the vanilla exe and that DLL share
# one unicorn address space (tests/kids_emu.py), as tests/test_event_list_money_age.py.
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
HARNESS = r'''
#include "@SOURCE@"
extern "C" __declspec(dllexport) int __cdecl T_Ready() { return IslandEventListReady(); }
extern "C" __declspec(dllexport) int __cdecl T_Install(int on) { InstallMoneyScaledEvents(on != 0); return gMsInstalled; }
extern "C" __declspec(dllexport) int __cdecl T_On() { return gMoneyScaleOn; }
extern "C" __declspec(dllexport) int __cdecl T_Scaled(int amount) { return MsScaled(amount); }
extern "C" __declspec(dllexport) int __cdecl T_More(int amount, int trip) {
    gMsUnscaled = trip != 0; int r = MsMore(amount); gMsUnscaled = false; return r; }
extern "C" __declspec(dllexport) int __cdecl T_MoreHeld(int amount, int held) { return MsMoreHeld(amount, held); }
// More Events' event `k`: what it may take now (MeCostNow), and choice `pick`'s first outcome as MeAnswer tells it
// (MeTell, nothing made): the popup's text.
extern "C" __declspec(dllexport) int __cdecl T_MoreCostNow(int k) { return MeCostNow(gMoreEvents[k]); }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_MoreTellAt(int k, int pick, int o, int person) {
    static wchar_t buf[4096];
    const MeInfo &e = gMoreEvents[k];
    buf[0] = 0;
    gCeMore = true;
    CePopup p;
    if (MeTell(e, e.page->choices[pick].outcomes[o], person, false, p)) {
        wcsncpy_s(buf, 4096, p.text, _TRUNCATE);
        CeComposeFree(p);
    }
    gCeMore = false;
    return buf;
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_MoreTell(int k, int pick, int person) {
    return T_MoreTellAt(k, pick, 0, person);
}
'''
MONEY_VA, EVENT_LIST, OPERATOR_NEW = 0x50C60C, 0x502090, 0x497B14


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("moneyscale")
    src = tmp_path / "moneyscale_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "moneyscale_harness.dll"
    script = tmp_path / "build_harness.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W3 /LD "{src}" /Fo"{tmp_path}\\\\" /Fe"{dll}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) \
        / "Microsoft Visual Studio" / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    return dll


@pytest.fixture
def emu(harness_dll):
    _image()
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe", harness_dll)
    gs = e.alloc(0x1B400)
    ptd = e.alloc(0x100)
    e.texts = []                                              # (dialog, text id) each formatter call was given
    e.seam(OPERATOR_NEW, lambda emu: (emu.alloc(emu.arg(0) or 1), 0))
    e.seam(0x423660, lambda emu: (gs, 0))                     # theGameState::Get
    e.seam(0x44C560, lambda emu: (0, 4))                      # the cash sound
    e.seam(0x49D9E5, lambda emu: (ptd, 0))                    # the C runtime's _getptd (rand's seed)
    e.seam(0x422320, lambda emu: (0, 0))                      # the game clock
    e.seam(0x413210, lambda emu: (0, 8))                      # the money achievements' counts (an earned gain)

    def formatter(emu):                                       # the dialog's text formatter 0x419E50 (thiscall, 1 arg)
        emu.texts.append((emu.ecx, emu.arg(0)))
        return 0, 4
    e.seam(0x419E50, formatter)
    e.seam(0x41AE27, lambda emu: (None, 0))                   # where the open detour gives back: stop here
    e.seam(0x41B152, lambda emu: (None, 0))                   # where the click detour gives back: stop here

    def protect(emu):                                         # VirtualProtect(address, size, new, &old)
        emu.w32(emu.arg(3), 0x20)
        return 1, 16
    e.imports.update({"VirtualProtect": protect, "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
                      "FlushInstructionCache": lambda emu: (1, 12)})
    assert e.call(e.dll_export("T_Ready"))
    return e


def _money(e, value=None):
    if value is not None:
        e.write(MONEY_VA, struct.pack("<f", value))
    return struct.unpack("<f", bytes(e.read(MONEY_VA, 4)))[0]


def _event(e, n):
    return e.r32(EVENT_LIST + 4 * n)


def _award(e, event, value=None):
    if value is not None:
        e.w32(event + 8, value & 0xFFFFFFFF)
    return struct.unpack("<i", bytes(e.read(event + 8, 4)))[0]


def _install(e, on=True):
    return e.call(e.dll_export("T_Install"), [1 if on else 0])


def _dialog(e, event, choice=0):
    d = e.alloc(0x900)
    e.w32(d + 0x50, event)
    e.w32(d + 0x830, choice)
    return d


def _jump_to(e, site, dialog, eax=0):
    """mov esi, dialog; mov eax, eax; xor ebx, ebx; jmp site -- the dialog's own registers at the site."""
    stub = e.fake_code(bytes(20))
    e.write(stub, b"\xBE" + struct.pack("<I", dialog) + b"\xB8" + struct.pack("<I", eax) + b"\x31\xDB\xE9"
            + struct.pack("<i", site - (stub + 17)))
    e.call(stub)


def test_emulated_off_changes_nothing(emu):
    assert _install(emu, False) == 0 and emu.call(emu.dll_export("T_On")) == 0
    assert bytes(emu.read(0x41AE21, 6)) == bytes.fromhex("399e38080000")
    assert bytes(emu.read(0x41B14A, 8)) == bytes.fromhex("508bcee8feecffff")
    assert bytes(emu.read(0x41863F, 5)) == b"\xE8" + struct.pack("<i", 0x422740 - 0x418644)
    _money(emu, 5000.0)
    assert emu.call(emu.dll_export("T_More"), [40, 0]) == 40     # More Events too


def test_emulated_the_rule_and_the_sites(emu):
    _money(emu, 5000.0)
    assert _install(emu) == 1 and emu.call(emu.dll_export("T_On")) == 1
    scaled = emu.dll_export("T_Scaled")
    assert [emu.call(scaled, [a & 0xFFFFFFFF]) for a in (50, -50, 0)] == [550, (-550) & 0xFFFFFFFF, 0]
    _money(emu, 19.99)
    assert emu.call(scaled, [50]) == 51
    _money(emu, -40.0)
    assert emu.call(scaled, [50]) == 50
    assert bytes(emu.read(0x41AE21, 1)) == b"\xE9" and bytes(emu.read(0x41B14A, 1)) == b"\xE9"
    assert bytes(emu.read(0x41863F, 1)) == b"\xE8"
    assert _install(emu) == 1                                    # a second call changes nothing more


def test_emulated_the_dialog_shows_and_gives_the_scaled_award(emu):
    _money(emu, 5000.0)
    _install(emu)
    for n, stock, want in ((22, 50, 550), (28, -50, -550), (4, 50, 50), (58, 500, 1000)):
        event = _event(emu, n)
        _award(emu, event, stock)
        _jump_to(emu, 0x41AE21, _dialog(emu, event))
        assert _award(emu, event) == want, n
    # #2, the electric bill's error: no more than the money there is, as its own CalcAward
    _money(emu, 100.0)
    _award(emu, _event(emu, 2), 95)                            # 95 + 10 would be more than the $100
    _jump_to(emu, 0x41AE21, _dialog(emu, _event(emu, 2)))
    assert _award(emu, _event(emu, 2)) == 100
    # an event that is not one of the game's (a More Event's or custom event's popup) is never touched
    other = emu.alloc(0x20)
    _award(emu, other, 50)
    _jump_to(emu, 0x41AE21, _dialog(emu, other))
    assert _award(emu, other) == 50


def test_emulated_the_click_scales_choice_a_only_and_still_formats_the_text(emu):
    _money(emu, 5000.0)
    _install(emu)
    bird, gift = _event(emu, 70), _event(emu, 22)
    _award(emu, bird, 275)
    d = _dialog(emu, bird, choice=1)
    _jump_to(emu, 0x41B14A, d, eax=0x5F4)
    assert _award(emu, bird) == 275 and emu.texts[-1] == (d, 0x5F4)
    d = _dialog(emu, bird, choice=0)
    _jump_to(emu, 0x41B14A, d, eax=0x5F3)
    assert _award(emu, bird) == 775 and emu.texts[-1] == (d, 0x5F3)
    _award(emu, gift, 50)                                        # scaled when its dialog opened, not again
    _jump_to(emu, 0x41B14A, _dialog(emu, gift), eax=0x500)
    assert _award(emu, gift) == 50


def test_emulated_the_broken_window_and_more_events(emu):
    _money(emu, 5000.0)
    _install(emu)
    emu.call(0x418620, ecx=_event(emu, 44))                      # its ImpactGame: rand(30) + 1, then scaled
    assert 501 <= _money(emu) - 5000.0 <= 530
    _money(emu, 5000.0)
    more = emu.dll_export("T_More")
    assert emu.call(more, [40, 0]) == 540 and emu.call(more, [(-40) & 0xFFFFFFFF, 0]) == (-540) & 0xFFFFFFFF
    assert emu.call(more, [(-300) & 0xFFFFFFFF, 1]) == (-300) & 0xFFFFFFFF   # The Family Trip's price


def test_emulated_what_an_event_may_take_is_scaled_from_the_money_left_after_pick_an_event(emu):
    # Codex P2 on #318: $2,200 with Pick an Event's $2,000 held: a $15 loss is $35 once the price is paid, not $235
    _money(emu, 2200.0)
    _install(emu)
    held = emu.dll_export("T_MoreHeld")
    assert emu.call(held, [(-15) & 0xFFFFFFFF, 2000]) == (-35) & 0xFFFFFFFF
    assert emu.call(held, [(-15) & 0xFFFFFFFF, 0]) == (-235) & 0xFFFFFFFF
    assert emu.call(held, [(-15) & 0xFFFFFFFF, 3000]) == (-15) & 0xFFFFFFFF   # nothing left: no bonus
    assert emu.call(held, [40, 2000]) == 60


def test_emulated_a_price_a_more_events_button_names_is_not_scaled(emu):
    # Codex P2 on #318 (018a24e): with $5,000 "Buy Ice Cream for Everyone ($15)" took $515
    emu.imports.update({"QueryPerformanceCounter": lambda e: (e.w32(e.arg(0), 12345) or 1, 4),
                        "GetTickCount": lambda e: (777, 0),
                        "HeapAlloc": lambda e: (e.alloc(max(e.arg(2), 4)), 12), "HeapFree": lambda e: (1, 12),
                        "GetProcessHeap": lambda e: (0x5000, 0)})
    villager = 0x5B8898 + 0x14640                                # family member 0, at home
    emu.w32(villager + 0x2B6C, 0xFFFFFFFF)
    emu.write(villager + 0x13574, b"\x01")
    emu.w32(villager + 0x2AE0, 1)
    emu.write(villager + 0x13578, b"\x00")
    k = {eid: i for i, (eid, _) in enumerate(_more_rows())}
    _money(emu, 5000.0)
    _install(emu)
    cost = emu.dll_export("T_MoreCostNow")
    tell = lambda eid, pick: emu.wstr(emu.call(emu.dll_export("T_MoreTell"), (k[eid], pick, 0)))   # noqa: E731
    assert emu.call(cost, [k["P01"]]) == 15 and "The family loses $15." in tell("P01", 0)
    assert emu.call(cost, [k["P20"]]) == 20 and "The family loses $20." in tell("P20", 1)
    assert emu.call(cost, [k["P27"]]) == 1 and "The family loses $1." in tell("P27", 0)
    # an amount no button names is still scaled: Anniversary Dinner's "Go Out to Dinner" ($40), a gift ($50)
    assert emu.call(cost, [k["P33"]]) == 540 and "The family loses $540." in tell("P33", 0)
    assert "The family gains $550." in tell("E19", 0)


def test_emulated_an_amount_the_words_call_small_is_not_scaled(emu):
    # the main PC on #318: Lost Tooth's "a coin under the pillow" gave $501 with $5,000
    emu.imports.update({"QueryPerformanceCounter": lambda e: (e.w32(e.arg(0), 12345) or 1, 4),
                        "GetTickCount": lambda e: (777, 0),
                        "HeapAlloc": lambda e: (e.alloc(max(e.arg(2), 4)), 12), "HeapFree": lambda e: (1, 12),
                        "GetProcessHeap": lambda e: (0x5000, 0)})
    villager = 0x5B8898 + 0x14640                                # family member 0, at home
    emu.w32(villager + 0x2B6C, 0xFFFFFFFF)
    emu.write(villager + 0x13574, b"\x01")
    emu.w32(villager + 0x2AE0, 1)
    emu.write(villager + 0x13578, b"\x00")
    k = {eid: i for i, (eid, _) in enumerate(_more_rows())}
    _money(emu, 5000.0)
    _install(emu)
    tell = lambda eid, pick: emu.wstr(emu.call(emu.dll_export("T_MoreTell"), (k[eid], pick, 0)))   # noqa: E731
    assert "The family gains $1." in tell("P19", 0)            # a coin under the pillow
    assert "The family gains $40." in tell("E02", 0)           # a small thank-you (its largest: nothing drawn)
    assert "The family gains $60." in tell("E04", 0)           # the yard sale's loose change
    assert "The family gains $25." in tell("E07", 0)           # the forgiven late fee
    assert "The family gains $550." in tell("E19", 0)          # the Tidy Town Award still grows
    assert "The family gains $530." in tell("P11", 0)          # and the lemonade stand ($30, its largest)
    # The Big Game's ice cream after the loss (its second outcome); Anniversary Dinner's dinner out still grows
    lost = emu.wstr(emu.call(emu.dll_export("T_MoreTellAt"), (k["P36"], 0, 1, 0)))
    assert "The family loses $10." in lost
    cost = emu.dll_export("T_MoreCostNow")
    assert emu.call(cost, [k["P36"]]) == 10 and emu.call(cost, [k["P33"]]) == 540
