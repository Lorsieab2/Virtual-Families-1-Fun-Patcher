"""Custom Events, Content Filters and Content Notes (patcher/vf1_custom_events.py, native/vf1fun/custom_events.inc).

* the format: every keyword, paragraphs, choices, weighted outcomes, branching pages, every effect, and each rule an
  event must pass (unknown lines, bad numbers, a missing or unreachable page, a loop, the limits);
* the shipped example file is an example, off, and never compiled;
* the filters drop an outcome, leave an event out, and drop the pages only a dropped outcome reached; the notes;
* the stock events' tags are the DLL's bit for bit, name only real events, and none carries a note label (so the
  game's own text is never changed); the 28 filters are the Virtual Villagers patcher's, word for word;
* the compiled file is what the DLL's own loader reads back (a harness built from vf1fun.cpp, MSVC only);
* the patcher writes [ContentFilters] and Custom Events.dat, and removes the file when the row is off;
* custom events never enter the game's random draw (the DLL never writes a custom event into the event list).
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

import vf1_custom_events as ce
import vf1_patcher as vp

INC = (ROOT / "native" / "vf1fun" / "custom_events.inc").read_text(encoding="utf-8")
CPP = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
EXAMPLE_DIR = ROOT / "release" / "Custom Events"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

BRANCHING = """\
# a note
Event: The Test Event
Content: F23
Text: The first line
    goes on here.

    A new paragraph for {name}.
Choice: Go left
    Outcome: 3
    Result: Left, good.
    Money: 5 to 50
    Happiness: +10 everyone
    Next: left page
    Outcome: 1
    Content: F02
    Result: Left, bad.
    Health: -20 person
Choice: Go right
    Food: set 0
    Sick: allergies everyone
Page: left page
Text: You went left.
Choice: Fine
    House mess: 4
    Weeds: 2
    Clean house: yes
    Clean yard: yes
    Cure: person
    Promote: everyone
    Energy: -5 person
    Fed: +30 everyone
"""


def one(text: str) -> ce.CustomEvent:
    events = ce.parse(text, "t.txt")
    assert len(events) == 1
    return events[0]


# ===================================================================== the format
def test_a_branching_event_reads_back_exactly():
    ev = one(BRANCHING)
    assert ev.ok, ev.problems
    assert ev.title == "The Test Event" and ev.enabled and not ev.example and ev.content == ["F23"]
    start, left = ev.pages
    assert start.text == "The first line goes on here.\n\nA new paragraph for {name}."
    assert [c.label for c in start.choices] == ["Go left", "Go right"]
    good, bad = start.choices[0].outcomes
    assert (good.weight, good.result, good.next) == (3, "Left, good.", "left page")
    assert [(e.kind, e.a, e.b, e.target) for e in good.effects] == [("money", 5, 50, 0), ("happiness", 10, 0, 1)]
    assert (bad.weight, bad.content, [(e.kind, e.a, e.target) for e in bad.effects]) == (1, ["F02"], [("health", -20, 0)])
    right = start.choices[1].outcomes
    assert len(right) == 1 and [(e.kind, e.a, e.target) for e in right[0].effects] == [("food_set", 0, 0), ("sick", 6, 1)]
    assert left.name == "left page" and left.text == "You went left."
    assert [e.kind for e in left.choices[0].outcomes[0].effects] == [
        "house_mess", "weeds", "clean_house", "clean_yard", "cure", "promote", "energy", "fed"]
    assert ev.risky                                   # lowers health, sets food to 0
    assert ev.tags() == {"F23", "F02", "F08"}        # the sickness effect carries F08


def test_a_page_without_choices_has_one_ok_button():
    ev = one("Event: E\nText: Hello.\nMoney: +5\n")
    assert ev.ok
    (choice,) = ev.pages[0].choices
    assert choice.label == "" and choice.outcomes[0].effects[0].a == 5
    data, report = ce.compile_events([ev])
    assert "C\t\t1" in data.decode() and report == ["t.txt: E: ready"]


@pytest.mark.parametrize("text, problem", [
    ("Event:\nText: x\n", "needs a title"),
    ("Event: " + "x" * 61 + "\nText: x\n", "longer than 60"),
    ("Event: E\n", "has no Text:"),
    ("Event: E\nText: x\nMoney: lots\n", "Money: needs a number"),
    ("Event: E\nText: x\nMoney: 0\n", "0 changes nothing"),
    ("Event: E\nText: x\nMoney: +2000000\n", "from -1,000,000 to 1,000,000"),
    ("Event: E\nText: x\nHealth: +500 person\n", "-100 to +100"),
    ("Event: E\nText: x\nHealth: +5 the dog\n", "everyone or person"),
    ("Event: E\nText: x\nSick: flu person\n", "allergies or upset stomach"),
    ("Event: E\nText: x\nWeeds: 99\n", "from 1 to 15"),
    ("Event: E\nText: x\nOutcome: 0\n", "weight must be"),
    ("Event: E\nText: x\nContent: F99\n", "unknown filter F99"),
    ("Event: E\nText: x\nTeleport: yes\n", "unknown line Teleport:"),
    ("Event: E\nText: x\nNext: nowhere\n", "no page called nowhere"),
    ("Event: E\nText: x\nPage: p\nText: y\n", "never reached"),
    ("Event: E\nText: x\nNext: a\nPage: a\nText: a\nNext: b\nPage: b\nText: b\nNext: a\n", "a loop of pages"),
    ("Event: E\nText: x\nNext: start\n", "cannot go back to the first page"),
    ("Event: E\nText: x\n" + "".join(f"Choice: c{i}\n" for i in range(5)), "more than 4 choices"),
    ("Event: E\nText: x\nMoney: +1\nChoice: a\n", "comes before the page's first Choice:"),
    ("Event: E\nEnabled: maybe\nText: x\n", "write yes or no"),
])
def test_each_rule_refuses_with_its_reason(text, problem):
    ev = one(text)
    assert not ev.ok and any(problem in p for p in ev.problems), ev.problems
    data, report = ce.compile_events([ev])
    assert data.decode().strip() == ce.FORMAT_LINE and "NOT USED" in report[0]


def test_amount_ranges_and_signs():
    ev = one("Event: E\nText: x\nMoney: 50 to 5\nFood: -20\n")
    money, food = ev.pages[0].choices[0].outcomes[0].effects
    assert (money.a, money.b) == (5, 50) and (food.kind, food.a, food.b) == ("food", -20, -20)


def test_text_is_any_language_and_escaped():
    ev = one("Event: Été\nText: Zoë\ttab \\ back\n    日本語\n")
    data, _ = ce.compile_events([ev])
    lines = data.decode("utf-8").splitlines()
    assert lines[1] == "E\tÉté\t0\t1"
    assert lines[2] == "P\tZoë\\ttab \\\\ back 日本語\t0"           # no Choice: and no effect


# ===================================================================== the shipped example
def test_the_example_file_is_an_example_and_off():
    files = sorted(EXAMPLE_DIR.glob("*.txt"))
    assert [f.name for f in files] == ["Example Custom Event (example, off).txt"]
    text = files[0].read_text(encoding="utf-8")
    assert text.startswith("# EXAMPLE FILE")
    events = ce.load_folder(EXAMPLE_DIR)
    assert len(events) == 2 and all(e.ok and e.example and not e.enabled for e in events)
    assert events[1].kind == "email" and [len(p.choices) for p in events[1].pages] == [3, 2]
    data, report = ce.compile_events(events)
    assert data.decode().strip() == ce.FORMAT_LINE and report == [
        "Example Custom Event (example, off).txt: Example Event: off (Enabled: no)",
        "Example Custom Event (example, off).txt: The Mystery Parcel: off (Enabled: no)"]
    assert ce.default_folder() == EXAMPLE_DIR


# ===================================================================== filters and notes
def test_a_filtered_outcome_is_dropped_and_the_others_keep_their_shares():
    ev = one(BRANCHING.replace("Content: F23\n", "", 1))
    out = ce.apply_filters(ev, {"F02"}).event
    assert [o.result for o in out.pages[0].choices[0].outcomes] == ["Left, good."]
    assert [p.name for p in out.pages] == ["start", "left page"]


def test_an_event_or_a_whole_choice_touching_a_filter_is_left_out():
    ev = one(BRANCHING)
    assert ce.apply_filters(ev, {"F23"}).event is None
    assert "F08" in ce.apply_filters(one(BRANCHING.replace("Content: F23\n", "", 1)), {"F08"}).reason
    data, report = ce.compile_events([ev], {"F23"})
    assert data.decode().strip() == ce.FORMAT_LINE and report == ["t.txt: The Test Event: kept out by your content "
                                                                  "filters F23"]


def test_pages_only_a_dropped_outcome_reached_are_dropped():
    text = ("Event: E\nText: x\nChoice: a\nOutcome: 1\nNext: p\nContent: F04\nOutcome: 1\nResult: ok\n"
            "Page: p\nText: only through the filtered outcome\n")
    ev = one(text)
    assert ev.ok, ev.problems
    out = ce.apply_filters(ev, {"F04"}).event
    assert [p.name for p in out.pages] == ["start"]
    data, _ = ce.compile_events([ev], {"F04"})
    assert "only through" not in data.decode() and "\tE\t0\t1" in "\t" + data.decode().splitlines()[1]


def test_a_page_reached_only_through_a_filtered_outcome_never_keeps_the_event_out():
    text = ("Event: E\nText: x\nChoice: a\nOutcome: 1\nContent: F08\nNext: sick\nOutcome: 1\nResult: safe\n"
            "Page: sick\nText: y\nSick: allergies person\n")
    ev = one(text)
    assert ev.ok, ev.problems
    out = ce.apply_filters(ev, {"F08"}).event
    assert out is not None and [p.name for p in out.pages] == ["start"]
    assert [o.result for o in out.pages[0].choices[0].outcomes] == ["safe"]
    # a choice the player can still reach that loses every outcome still keeps the event out
    assert ce.apply_filters(one("Event: E\nText: x\nChoice: a\nSick: allergies person\n"), {"F08"}).event is None


def test_content_notes_name_what_can_still_come_and_never_the_outcome():
    text = "Event: E\nContent: F05\nText: x\nOutcome: 1\nContent: F06\nOutcome: 1\n"
    data, _ = ce.compile_events([one(text)], notes=True)
    assert "P\tContent note: Bereavement, Serious injury\\n\\nx\t1" in data.decode()
    data, _ = ce.compile_events([one(text)], {"F06"}, notes=True)
    assert "P\tContent note: Bereavement\\n\\nx\t1" in data.decode()
    data, _ = ce.compile_events([one(text)], notes=False)
    assert "Content note" not in data.decode()


def test_the_filters_are_the_virtual_villagers_patchers_word_for_word():
    vv = Path(r"C:\vvrel101\src\vv_event_content.py")
    if not vv.is_file():
        pytest.skip("the Virtual Villagers patcher's source is not on this machine")
    text = vv.read_text(encoding="utf-8")
    for fid, label in ce.FILTERS.items():
        assert f'"{fid}": "{label}",' in text
    for label, ids in ce.NOTE_LABELS.items():
        inner = ", ".join(f'"{i}"' for i in ids)
        assert f'"{label}": ({inner}{"," if len(ids) == 1 else ""}),' in text


# ===================================================================== the game's own events
def stock_switch() -> dict[int, int]:
    body = INC.split("static unsigned StockEventFilters(int index) {", 1)[1].split("\n}\n", 1)[0]
    return {int(i): int(v, 16) for i, v in re.findall(r"case (\d+): return (0x[0-9A-Fa-f]+)u;", body)}


def test_the_stock_tags_are_the_dlls_bit_for_bit():
    masks = ce.stock_masks()
    assert len(masks) == 72 and masks[0] == 0
    assert stock_switch() == {i: m for i, m in enumerate(masks) if m}


def test_the_stock_tags_name_real_events_and_never_a_note_label():
    registry = (ROOT / "docs" / "game-mechanics" / "events_registry.tsv").read_text(encoding="utf-8").splitlines()
    titles = {int(r.split("\t")[0]): r.split("\t")[4].replace("Subject: ", "") for r in registry}
    assert len(titles) == ce.STOCK_EVENT_COUNT
    assert set(ce.STOCK_EVENT_TITLES) == set(ce.STOCK_EVENT_FILTERS)
    for i, title in ce.STOCK_EVENT_TITLES.items():
        assert title.split(" (")[0] == titles[i].split(" (")[0] or title.startswith(titles[i]), (i, title, titles[i])
    noted = {f for ids in ce.NOTE_LABELS.values() for f in ids}
    assert not noted & {f for tags in ce.STOCK_EVENT_FILTERS.values() for f in tags}


def test_stock_filters_empty_the_list_once_and_never_add_to_it():
    body = INC.split("static void ApplyStockContentFilters() {", 1)[1].split("\n}\n", 1)[0]
    assert "!IslandEventListReady()) return;" in body
    assert "if (!IslandEventList[i]) return;      // not the list this DLL knows" in body
    assert "gFilteredEvents[i] = IslandEventList[i];\n            IslandEventList[i] = 0;" in body
    # nothing in the custom events writes a pointer into the game's list: they never enter the random draw
    assert INC.count("IslandEventList[i] = ") == 1
    assert "FireEvent" not in INC.split("// ---- the compiled events", 1)[1]
    assert "ReadContentFilters();" in CPP and CPP.count("ApplyStockContentFilters();") == 2
    assert 'GetPrivateProfileIntW(L"ContentFilters", key, 0, SettingsPath) == 1' in INC


def test_the_effect_numbers_and_the_symptoms_agree_with_the_dll():
    enum = re.search(r"enum \{ CE_MONEY = 1, ([^}]*)\}", INC).group(1)
    names = ["CE_MONEY"] + [n.strip() for n in enum.split(",") if n.strip()]
    player = {k: v for k, v in ce.EFFECT_CODES.items() if v <= 14}   # the rest have their own enums
    assert [n[3:].lower() for n in names] == list(player)
    assert list(player.values()) == list(range(1, len(names) + 1))
    assert "enum { CE_PRESENTATION = CE_WEATHER + 1 };" in INC and ce.EFFECT_CODES["presentation"] == 20
    assert "if (x.a == 2 || x.a == 6) SetSymptom(Villager(i) + 0x2AD4, x.a);" in INC
    assert set(ce.SYMPTOMS.values()) == {2, 6}
    assert "ClampStat(*Stat(i, STAT_HEALTH) + x.a, 1)" in INC          # lowering never kills: only CE_HEALTH_SET does
    assert "GetRandom" not in INC                                         # the game's rand() is never called


def test_the_upgrades_menu_plays_a_picked_event_after_the_store_closes():
    handler = CPP.split("static bool __fastcall StoreHandleMessage(", 1)[1].split("\n}\n", 1)[0]
    assert handler.index("gCustomPending = 0;") < handler.index("ShowUpgrades();") < handler.index(
        "PlayCustomEvent(scene, picked);")
    assert 'EnableWindow(GetDlgItem(dlg, ID_UP_CUSTOM), SettingOn(L"CustomEvents", true));' in CPP
    assert "static int CustomEventCost() { return PickAnEventCost(); }" in INC      # free cheats, Prices slider
    # at your own risk (VV's caption and advice line), Cancel by default, on top
    risk = INC.split("static bool CeRiskOk(HWND owner, bool body, bool family, bool kills) {", 1)[1].split("\n}\n", 1)[0]
    assert "MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2 | MB_TOPMOST) == IDOK" in risk
    assert 'TR(L"Custom Event: do at your own risk")' in risk
    assert 'L"%ls%ls%ls%ls%ls\\r\\n\\r\\n%ls"' in risk and "Continue at your own risk!" in risk
    # the event itself is the game's own popup (ingame_popup.inc), whose text scrolls; never a window of the DLL's
    assert "IgRun(scene, gCeTitle, &gCeFirst, email ? -1 : person, email, CeAnswer, CeManyAnswers)" in INC
    assert handler.count("LeaveFullscreen") == 1                          # the Upgrades menu's own windows only
    assert "DialogBoxIndirectParamW" not in INC.split("// ---- the Custom Event window on")[0]


def test_the_delivered_record_names_each_answer_by_its_words():
    """The area 1 spec: "Choice: <button words>", two answers "<words>, then <words>", never a letter."""
    log = INC.split("static void CeLogChoice(const wchar_t *words, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert 'LOG_EN(L", then ")' in log and "CeWithName(words, person)" in log
    assert "'A'" not in log and "L'A'" not in log
    assert "CeLogChoice(c.label, gCePlay.person);" in INC
    more = (ROOT / "native" / "vf1fun" / "more_events.inc").read_text(encoding="utf-8")
    assert "CeLogChoice(e.page->choices[pick].label, gMePlay.person);" in more
    assert 'CeLogChoice(choice == 0 ? LOG_EN(L"Go on the Trip") : LOG_EN(L"Maybe Next Year"), person);' in more


def test_an_answer_button_says_the_persons_name():
    """Seen live, 2026-12-30: a custom event's button read "Goodbye, {name}" (the log had the name)."""
    assert "p.labels[k] = p.owned[1 + k] = CeWithName(gCeMore ? Tr(label) : label, person);" in INC


def test_buying_follows_the_area_1_order():
    """Money before the window opens; then refusals, the risky question, the price question (the area 1 spec)."""
    show = INC.split("static bool ShowCustomEvents(HWND owner) {", 1)[1].split("\n}\n", 1)[0]
    assert show.index("CurrentMoney() < price") < show.index("NotEnoughMoney(owner, price)") \
        < show.index("CeWriterTemplate()") < show.index("CeBuy(")
    buy = INC.split("static bool CeBuy(HWND owner, int index, int who) {", 1)[1].split("\n}\n", 1)[0]
    assert buy.index("CeKeptOutBy(ev)") < buy.index("CeRiskOk(owner, body, family, ") < buy.index("AskOkCancel(owner, s, ")
    assert 'TR(L"Do you want to buy Custom Event for $%d?")' in buy
    assert 'L"%ls\\r\\n%ls", ask, TR(L"Press OK to confirm, or Cancel."));' in buy     # VV's one CR LF
    assert 'TR(L"Custom Event"))' in buy
    assert "if (index == gCeKept.index) CeKeptReset();" in buy             # a queued draft starts fresh next time
    delete = INC.split("static bool CeDeleteWritten(HWND dlg, int index) {", 1)[1].split("\n}\n", 1)[0]
    assert 'TR(L"Delete \\"%.80ls\\"? It is gone for good: this cannot be undone.")' in delete
    assert delete.index("ConfirmRisky(dlg, s)") < delete.index("CeDeleteNow(index)")   # Yes / No, No by default


# ===================================================================== the DLL reads what the patcher wrote
LOADER_HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    char b[65536]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
int wmain(int argc, wchar_t **argv) {
    wcscpy_s(SettingsPath, MAX_PATH, argv[1]);
    swprintf(gCeWrittenFile, MAX_PATH, L"%ls.no written events", argv[1]);   // never the player's Documents
    LoadCustomEvents();
    _setmode(_fileno(stdout), _O_BINARY);
    printf("%d\n", gCustomEventCount);
    for (int e = 0; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        printf("E|"); Put(v.title); printf("|%d|%d\n", v.risky ? 1 : 0, v.pageCount);
        for (int p = 0; p < v.pageCount; ++p) {
            printf("P|"); Put(v.pages[p].text); printf("|%d\n", v.pages[p].choiceCount);
            for (int c = 0; c < v.pages[p].choiceCount; ++c) {
                CeChoice &ch = v.pages[p].choices[c];
                printf("C|"); Put(ch.label); printf("|%d\n", ch.outcomeCount);
                for (int o = 0; o < ch.outcomeCount; ++o) {
                    CeOutcome &oc = ch.outcomes[o];
                    printf("O|%d|%d|%d|", oc.weight, oc.next, oc.effectCount); Put(oc.result); printf("\n");
                    for (int x = 0; x < oc.effectCount; ++x)
                        printf("X|%d|%d|%d|%d\n", oc.effects[x].code, oc.effects[x].a, oc.effects[x].b,
                               oc.effects[x].target);
                }
            }
        }
    }
    // {name} with nobody at home, and the roll of a weighted outcome
    wchar_t *named = CeWithName(L"{name} and {name}", -1);
    printf("N|"); Put(named); printf("\n");
    return 0;
}
'''


def expected_dump(events: list[ce.CustomEvent]) -> str:
    out = [str(len(events))]
    for e in events:
        out.append(f"E|{e.title}|{int(e.risky)}|{len(e.pages)}")
        index = {p.name.lower(): i for i, p in enumerate(e.pages)}
        for p in e.pages:
            out.append(f"P|{p.text.replace(chr(10), chr(13) + chr(10))}|{len(p.choices)}")
            for c in p.choices:
                out.append(f"C|{c.label}|{len(c.outcomes)}")
                for o in c.outcomes:
                    out.append(f"O|{o.weight}|{index[o.next.lower()] if o.next else -1}|{len(o.effects)}|{o.result}")
                    out.extend(f"X|{ce.EFFECT_CODES[x.kind]}|{x.a}|{x.b}|{x.target}" for x in o.effects)
    out.append("N|someone and someone")
    return "\n".join(out) + "\n"


@pytest.mark.skipif(os.name != "nt" or not VCVARS.is_file(), reason="needs the MSVC toolchain (vcvars32.bat)")
def test_the_dlls_loader_reads_back_exactly_what_the_patcher_compiled(tmp_path):
    src = tmp_path / "loader.cpp"
    src.write_text(LOADER_HARNESS.replace("@SOURCE@", (ROOT / "native" / "vf1fun" / "vf1fun.cpp").as_posix()),
                   encoding="utf-8")
    exe = tmp_path / "loader.exe"
    script = tmp_path / "build.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp_path}\\\\" /Fe"{exe}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert build.returncode == 0, build.stdout + build.stderr
    events = ce.parse(BRANCHING + "\nEvent: Zoë 日本語\nText: second \\ one\nChoice: Only\n", "t.txt")
    data, _ = ce.compile_events(events)
    (tmp_path / ce.COMPILED_NAME).write_bytes(data)
    run = subprocess.run([str(exe), str(tmp_path / "settings.ini")], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    assert run.stdout.decode("utf-8") == expected_dump(events)
    # a damaged file keeps the events before the damage and nothing after it
    lines = data.decode().splitlines()
    second = next(i for i, l in enumerate(lines) if l.startswith("E\tZo"))
    (tmp_path / ce.COMPILED_NAME).write_bytes(("\r\n".join(lines[:second + 1] + ["Q\tbroken"]) + "\r\n").encode())
    run = subprocess.run([str(exe), str(tmp_path / "settings.ini")], capture_output=True, timeout=60)
    assert run.stdout.decode("utf-8") == expected_dump(events[:1])


def _loader_with_reason(tmp_path) -> Path:
    src = tmp_path / "loader_why.cpp"
    harness = LOADER_HARNESS.replace("    return 0;\n}", '    printf("W|"); Put(gCeLoadWhy); printf("\\n");\n    return 0;\n}')
    src.write_text(harness.replace("@SOURCE@", (ROOT / "native" / "vf1fun" / "vf1fun.cpp").as_posix()), encoding="utf-8")
    exe = tmp_path / "loader_why.exe"
    script = tmp_path / "build_why.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp_path}\\\\" /Fe"{exe}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


@pytest.mark.skipif(os.name != "nt" or not VCVARS.is_file(), reason="needs the MSVC toolchain (vcvars32.bat)")
@pytest.mark.parametrize("kind, amount, why", [
    ("food", 2000000000, "food is outside -100,000 to 100,000"),
    ("money", -1000001, "money is outside -1,000,000 to 1,000,000"),
    ("food_set", 100001, "food (set to) is outside 0 to 100,000"),
])
def test_a_hand_edited_amount_out_of_range_is_refused_with_a_reason(tmp_path, kind, amount, why):
    """The DLL re-checks every amount against the writer's limits (the patcher's MAX_MONEY / MAX_FOOD): a damaged or
    hand-edited Custom Events.dat can never push a huge amount. The event with it is refused whole (with every event
    after it, as for any damage), never used in part, and the Custom Events window says why."""
    exe = _loader_with_reason(tmp_path)
    source = {"food": "Food: +5", "money": "Money: +5", "food_set": "Food: set 5"}[kind]
    events = ce.parse(f"Event: First\nText: x\nMoney: +5\n\nEvent: Second\nText: y\n{source}\n\n"
                      "Event: Third\nText: z\nMoney: +5\n", "t.txt")
    data, _ = ce.compile_events(events)
    lines = data.decode().splitlines()
    second = next(i for i, l in enumerate(lines) if l.startswith("E\tSecond"))
    x = next(i for i in range(second, len(lines)) if lines[i].startswith("X\t"))
    parts = lines[x].split("\t")
    assert int(parts[1]) == ce.EFFECT_CODES[kind]
    parts[2] = parts[3] = str(amount)
    lines[x] = "\t".join(parts)
    (tmp_path / ce.COMPILED_NAME).write_bytes(("\r\n".join(lines) + "\r\n").encode())
    run = subprocess.run([str(exe), str(tmp_path / "settings.ini")], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    out = run.stdout.decode("utf-8").splitlines()
    assert out[0] == "1" and out[1].startswith("E|First|")                  # the one before it, whole
    reason = next(l for l in out if l.startswith("W|"))[2:]
    assert "Second" in reason and why in reason


@pytest.mark.skipif(os.name != "nt" or not VCVARS.is_file(), reason="needs the MSVC toolchain (vcvars32.bat)")
def test_amounts_at_the_writers_limits_still_load(tmp_path):
    exe = _loader_with_reason(tmp_path)
    events = ce.parse("Event: Edge\nText: x\nMoney: -1000000 to 1000000\nFood: -100000 to 100000\n", "t.txt")
    data, _ = ce.compile_events(events)
    (tmp_path / ce.COMPILED_NAME).write_bytes(data)
    out = subprocess.run([str(exe), str(tmp_path / "settings.ini")], capture_output=True,
                         timeout=60).stdout.decode("utf-8").splitlines()
    assert out[0] == "1" and "W|" in out


# The events written in the game: read, then event 1 replaced (or added) twice, as Write an Event's OK does.
WRITTEN_HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    char b[8192]; int n = WideCharToMultiByte(CP_UTF8, 0, s ? s : L"", -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
static int Save(const wchar_t *title) {
    CeDraft d;
    CeDraftFrom(d, 0);
    CeEvent e;
    if (!CeEventFromDraft(d, title, L"Words.", e)) return -1;
    CeDraftFree(d);
    if (CeCommitWritten(0, &e)) return 1;
    CeEventFree(e);
    return 0;
}
int wmain(int argc, wchar_t **argv) {
    _setmode(_fileno(stdout), _O_BINARY);
    swprintf(SettingsPath, MAX_PATH, L"%ls\\settings.ini", argv[1]);             // no Custom Events.dat there
    swprintf(gCeWrittenFile, MAX_PATH, L"%ls\\Written Custom Events.dat", argv[1]);
    LoadCustomEvents();
    printf("%d\n", gCustomEventCount - gCompiledEventCount);
    printf("W|"); Put(gCeLoadWhy); printf("\n");
    if (argc > 2) {
        printf("S|%d\n", Save(L"Saved once"));
        printf("Y|"); Put(gCeSaveWhy); printf("\n");
        printf("S|%d\n", Save(L"Saved twice"));
    }
    return 0;
}
'''


def _written_harness(tmp_path, harness=WRITTEN_HARNESS) -> Path:
    src = tmp_path / "written.cpp"
    src.write_text(harness.replace("@SOURCE@", (ROOT / "native" / "vf1fun" / "vf1fun.cpp").as_posix()),
                   encoding="utf-8")
    exe = tmp_path / "written.exe"
    script = tmp_path / "build_written.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp_path}\\\\" /Fe"{exe}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


# Queue event keeps an e-mail's fingerprint, and the next start looks for the same one among the events read back.
FINGERPRINT_HARNESS = r'''
#include "@SOURCE@"
static int Print(const wchar_t *title, const wchar_t *text) {
    CeDraft d;
    CeDraftFrom(d, 0);
    CeEvent e;
    if (!CeEventFromDraft(d, title, text, e)) return 0;
    CeDraftFree(d);
    if (!CeCommitWritten(0, &e)) return 0;
    return CeFingerprint(gCustomEvents[0]);
}
int wmain(int argc, wchar_t **argv) {
    swprintf(SettingsPath, MAX_PATH, L"%ls\\settings.ini", argv[1]);
    swprintf(gCeWrittenFile, MAX_PATH, L"%ls\\Written Events.dat", argv[1]);
    LoadCustomEvents();
    static const wchar_t *const kWords[] = {
        L"Plain words", L"One\ttab", L"Two\t\t tabs  and   spaces", L"A line\r\nand\nanother\rone", L"back\\\\slash \\t",
        L"\xE000 private \xF8FF", L"half \xD83D", L"\xDE00 half", L"\xD83D\xDE00 whole", L"\xD83D\xD83D\xDE00\xDE00",
        L"\xD83D\r\xDE00", L"\xD83D\t\xDE00", L" ends \t", L"\x00A0\x2028\xFEFF\xFFFF\x0B\x0C\x01" };
    for (int i = 0; i < sizeof kWords / sizeof *kWords; ++i)
        for (int where = 0; where < 2; ++where) {
            const int before = Print(where ? L"T" : kWords[i], where ? kWords[i] : L"x");
            gCustomEventsLoaded = false;
            gCustomEventCount = gCompiledEventCount = 0;
            LoadCustomEvents();                                      // the next start of the game
            printf("%d %d %s\n", i, where, before && gCustomEventCount == 1 && CeFindEvent(before) == 0 ? "found" : "LOST");
            CeCommitWritten(0, 0);
        }
    printf("%u\n", (unsigned)Print(L"Plain", L"Two\r\nlines"));
    return 0;
}
'''


@pytest.mark.skipif(os.name != "nt" or not VCVARS.is_file(), reason="needs the MSVC toolchain (vcvars32.bat)")
def test_a_written_event_is_found_again_after_a_restart(tmp_path):
    """Whatever the title or the text holds: a tab, line breaks, halves of a surrogate pair, private letters."""
    exe = _written_harness(tmp_path, FINGERPRINT_HARNESS)
    done = subprocess.run([str(exe), str(tmp_path)], capture_output=True, text=True, timeout=60)
    *lines, plain = done.stdout.splitlines()
    assert len(lines) == 28 and [line for line in lines if not line.endswith("found")] == []
    h = 2166136261                                         # ordinary words: the number the waiting e-mails already have
    for c in (*map(ord, "Plain"), 0xFFFF, *map(ord, "Two\nlines")):
        h = (h ^ c) * 16777619 & 0xFFFFFFFF
    assert int(plain) == h


# A result and the page it leads to, each `argv[1]` times `argv[2]`, as the popup is given them: the bytes of its text,
# its line breaks, and (a text of line breaks only) its lines.
POPUP_TEXT_HARNESS = r'''
#include "@SOURCE@"
static int OneEach(void *, const char *, int n) { return n > 4 ? 100 : 10; }
int wmain(int argc, wchar_t **argv) {
    static IgContent c;
    static int starts[IG_MAX_LINES], lens[IG_MAX_LINES];
    int n = _wtoi(argv[1]), w = (int)wcslen(argv[2]);
    wchar_t *s = (wchar_t *)calloc((size_t)n * w + 1, sizeof(wchar_t));
    for (int i = 0; i < n; ++i) memcpy(s + i * w, argv[2], w * sizeof(wchar_t));
    if (CeLetters(s) > CE_MAX_TEXT) return 2;
    CePopup p;
    CeCompose(p, L"Title", s, s, -1, 0);
    CeContent(p, &c);
    int bytes = (int)strlen(c.text), breaks = 0;
    for (int i = 0; i < bytes; ++i) breaks += c.text[i] == '\n';
    printf("%d %d %d\n", bytes, breaks, breaks < bytes ? 0 : IgWrapText(c.text, 16, OneEach, 0, starts, lens, IG_MAX_LINES));
    return 0;
}
'''


@pytest.mark.skipif(os.name != "nt" or not VCVARS.is_file(), reason="needs the MSVC toolchain (vcvars32.bat)")
def test_a_result_and_its_next_page_are_shown_whole_at_the_longest(tmp_path):
    exe = _written_harness(tmp_path, POPUP_TEXT_HARNESS)

    def shown(letter, n):
        run = subprocess.run([str(exe), str(n), letter], capture_output=True, timeout=60)
        assert run.returncode == 0, run.stderr
        return [int(v) for v in run.stdout.split()]
    assert shown("\u6c49", 12000)[0] == 72002                    # the review's case: Chinese, 3 bytes each
    assert shown("\U00020000", ce.MAX_TEXT)[0] == 8 * ce.MAX_TEXT + 2
    bytes_, breaks, lines = shown("\n", ce.MAX_TEXT)
    assert bytes_ == breaks == 2 * ce.MAX_TEXT + 2 and lines == breaks + 1


@pytest.fixture(scope="module")
def written_exe(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat)")
    return _written_harness(tmp_path_factory.mktemp("written"))


def _written(exe, folder, save=True) -> list[str]:
    args = [str(exe), str(folder)] + (["save"] if save else [])
    run = subprocess.run(args, capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    return run.stdout.decode("utf-8").splitlines()


def _three() -> bytes:
    events = ce.parse("Event: First\nText: x\nMoney: +5\n\nEvent: Second\nText: y\nMoney: +5\n\n"
                      "Event: Third\nText: z\nMoney: +5\n", "t.txt")
    return ce.compile_events(events)[0]


def _cut(data: bytes, title: str, keep: int) -> bytes:
    """The file up to event `title` and `keep` of its lines (0: up to it)."""
    lines = data.decode().splitlines()
    at = next(i for i, l in enumerate(lines) if l.startswith("E\t" + title))
    return ("\r\n".join(lines[:at + keep]) + "\r\n").encode()


def _damaged_variants() -> dict[str, tuple[bytes, str]]:
    data = _three()
    lines = data.decode().splitlines()
    second = next(i for i, l in enumerate(lines) if l.startswith("E\tSecond"))
    bad_amount = list(lines)
    x = next(i for i in range(second, len(lines)) if lines[i].startswith("X\t"))
    parts = bad_amount[x].split("\t")
    parts[2] = parts[3] = "2000000000"
    bad_amount[x] = "\t".join(parts)
    bad_next = list(lines)
    o = next(i for i in range(second, len(lines)) if lines[i].startswith("O\t"))
    parts = bad_next[o].split("\t")
    parts[2] = "5"                                                 # a page the event does not have
    bad_next[o] = "\t".join(parts)
    one = ce.compile_events(ce.parse("Event: Many\nText: t\nMoney: +1\n", "t.txt"))[0].decode().splitlines()
    many = ("\r\n".join(one[:1] + one[1:] * 201) + "\r\n").encode()          # 201 events: one more than fits
    return {
        "a damaged line": (_cut(data, "Second", 1) + b"Q\tbroken\r\nE\tThird\t0\t1\r\n", "damaged"),
        "an amount out of range": (("\r\n".join(bad_amount) + "\r\n").encode(), "money is outside"),
        "a page that is not there": (("\r\n".join(bad_next) + "\r\n").encode(), "damaged"),
        "cut off inside its last event": (_cut(data, "Third", 2), "ends in the middle of \"Third\""),
        "more events than can be loaded": (many, "more than 200 events"),
        "a NUL byte in it": (data[:len(data) // 2] + b"\0" + data[len(data) // 2:], "damaged"),
    }


@pytest.mark.parametrize("case", list(_damaged_variants()))
def test_a_written_file_not_read_whole_is_set_aside_before_it_is_ever_saved_over(written_exe, tmp_path, case):
    """Only the events before the damage are in memory, and a save rebuilds the whole file from memory: without a
    copy, every event from the damage on would be erased. It is copied aside first ("Written Custom Events.dat.damaged",
    an earlier one never replaced: VF2's own, #669), then saved; set aside once, and the load says why."""
    data, why = _damaged_variants()[case]
    folder = tmp_path / "data"
    folder.mkdir()
    path = folder / "Written Custom Events.dat"
    path.write_bytes(data)
    (folder / "Written Custom Events.dat.damaged").write_bytes(b"an earlier one")
    out = _written(written_exe, folder)
    assert why in out[1], out
    assert out[2] == "S|1" and out[4] == "S|1", out
    assert (folder / "Written Custom Events.dat.damaged").read_bytes() == b"an earlier one"
    assert (folder / "Written Custom Events.dat.damaged2").read_bytes() == data          # every event kept, as it was
    assert not (folder / "Written Custom Events.dat.damaged3").exists()                 # once, not on every save
    assert "Saved twice" in path.read_bytes().decode("utf-8")


def test_a_whole_written_file_is_saved_with_nothing_set_aside(written_exe, tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "Written Custom Events.dat").write_bytes(_three())
    out = _written(written_exe, folder)
    assert out[:3] == ["3", "W|", "S|1"] and out[4] == "S|1"
    assert [p.name for p in folder.iterdir()] == ["Written Custom Events.dat"]
    empty = tmp_path / "none"
    empty.mkdir()
    assert _written(written_exe, empty)[:3] == ["0", "W|", "S|1"]                 # no file yet: nothing to keep


def test_when_the_damaged_file_cannot_be_set_aside_nothing_is_saved_and_the_window_says_why(written_exe, tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    data = _three()[:-30]
    path = folder / "Written Custom Events.dat"
    path.write_bytes(data)
    for k in range(1, 100):                                       # every name it may use is taken
        (folder / ("Written Custom Events.dat.damaged" + (str(k) if k > 1 else ""))).write_bytes(b"kept")
    out = _written(written_exe, folder)
    assert out[2] == "S|0" and "could not be set aside" in out[3], out
    assert path.read_bytes() == data
    assert 'gCeSaveWhy ? gCeSaveWhy : TR(L"The event could not be saved, so nothing was changed.")' in INC
    assert 'gCeSaveWhy ? gCeSaveWhy : TR(L"The event could not be deleted, so nothing was changed.")' in INC


def test_a_written_file_that_cannot_be_opened_is_never_saved_over(written_exe, tmp_path):
    """Not "not there" (a folder in its place, or locked): nothing was read, so nothing may replace it."""
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "Written Custom Events.dat").mkdir()
    out = _written(written_exe, folder)
    assert out[0] == "0" and "could not be read" in out[1] and out[2] == "S|0", out
    assert (folder / "Written Custom Events.dat").is_dir()


def test_the_library_tells_why_an_event_was_not_loaded_in_its_not_offered_note():
    """VV's library (dialog 312): a read-only "Not offered:" note in place of the one-time box (the area 1 spec)."""
    proc = INC.split("static INT_PTR CALLBACK CustomEventsProc(", 1)[1].split("\n}\n", 1)[0]
    assert "CeNotOfferedNote()" in proc and "SetDlgItemTextW(dlg, ID_CE_NOTE," in proc
    assert "gCeLoadWhy" not in proc and "Message(" not in proc.split("case WM_COMMAND", 1)[0]
    note = INC.split("static wchar_t *CeNotOfferedNote() {", 1)[1].split("\n}\n", 1)[0]
    assert 'TR(L"Not offered:")' in note and "gCeNotOffered" in note
    template = INC.split("static Template &CustomEventsTemplate() {", 1)[1].split("\n}\n", 1)[0]
    note_item = next(item for item in template.split(";") if "ID_CE_NOTE" in item)
    assert "ES_READONLY" in note_item and "WS_VSCROLL" in note_item
    for setter in ("CeLoadRefused", "CeLoadTooMany", "CeLoadCutOff", "CeLoadUnread"):
        assert "CeNotOffered(" in INC.split(f"static void {setter}(", 1)[1].split("\n}\n", 1)[0], setter
    assert "static_assert(kCeFileMaxMoney == CE_MAX_MONEY && kCeFileMaxFood == CE_MAX_FOOD" in INC


# ===================================================================== the patcher writes it
def ns(**kw):
    base = dict(game_dir=None, output_dir=None, output_parent_dir=None, manifest=None, backup_dir=None, log=None,
                dry_run=False, enable=None, disable=None, enable_all=False, disable_all=False, exe_name=None,
                dll=None, exe=None, progress_callback=lambda message: None)
    base.update(kw)
    return argparse.Namespace(**{k: (str(v) if isinstance(v, Path) else v) for k, v in base.items()})


def test_the_filters_are_read_given_or_kept():
    kept = b"[ContentFilters]\r\nF03=1\r\nF21=1\r\nNotes=0\r\n"
    assert vp.content_filter_choices(ns(), kept) == {"F03", "F21"}
    assert vp.content_filter_choices(ns(content_filters="f5, F23"), kept) == {"F05", "F23"}
    assert vp.content_filter_choices(ns(content_filters="none"), kept) == set()
    assert vp.content_filter_choices(ns(content_filters=["F01"]), None) == {"F01"}
    with pytest.raises(vp.PatchError, match="unknown filter F77"):
        vp.content_filter_choices(ns(content_filters="F77"), None)
    values = ce.filters_ini_values({"F21"}, True)
    assert list(values) == [*ce.FILTER_IDS, "Notes"] and values["F21"] == "1" and values["F01"] == "0"


def test_the_payload_compiles_with_the_rows_filters_and_notes(tmp_path):
    (tmp_path / "mine.txt").write_text("Event: Mine\nContent: F05\nText: hi\n", encoding="utf-8")
    args = ns(custom_events_dir=tmp_path)
    data, report = vp.custom_events_payload(args, {"CustomEvents"}, {"F05"})
    assert "E\tMine" in data.decode() and "Content note" not in data.decode()     # the filters row is off
    data, report = vp.custom_events_payload(args, {"CustomEvents", "ContentFilters"}, {"F05"})
    assert "E\tMine" not in data.decode() and "kept out" in report[0]
    data, report = vp.custom_events_payload(args, {"CustomEvents", "ContentNotes"}, set())
    assert "Content note: Bereavement" in data.decode()


def test_the_cli_takes_the_filters_and_the_folder():
    args = vp.build_parser().parse_args(["apply", "--output-dir", "x", "--content-filters", "F01,F02",
                                         "--custom-events-dir", "d"])
    assert args.content_filters == "F01,F02" and args.custom_events_dir == "d"


def test_build_and_reconfigure_write_and_remove_the_compiled_file(workdir, vanilla_unchanged, tmp_path):
    folder = tmp_path / "events"
    folder.mkdir()
    (folder / "a.txt").write_text("Event: A\nText: hello\nMoney: +5\n", encoding="utf-8")
    out = workdir / "out"
    run = lambda **kw: vp.apply_manifest(ns(manifest=workdir / "patcher" / "manifest.json", custom_events_dir=folder,
                                            **kw))
    run(game_dir=vanilla_unchanged, output_dir=out, enable=["ContentFilters"], content_filters="F21")
    dat = out / vp.CUSTOM_EVENTS_REL
    assert dat.is_file() and "E\tA\t0\t1" in dat.read_text(encoding="utf-8")
    section = vp.read_ini_section((out / vp.SETTINGS_REL).read_bytes(), "ContentFilters")
    assert section["F21"] == "1" and section["F01"] == "0" and section["Notes"] == "0"
    run(output_dir=out, disable=["CustomEvents"])
    assert not dat.exists()
    section = vp.read_ini_section((out / vp.SETTINGS_REL).read_bytes(), "ContentFilters")
    assert section["F21"] == "1"                        # kept from the folder's own settings.ini
