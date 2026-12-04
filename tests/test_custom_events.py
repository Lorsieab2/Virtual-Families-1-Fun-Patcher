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
    assert lines[1] == "E\tÉté\t0\t1\t1\t\t\t"                   # a popup: no Subject, To or From
    assert lines[2] == "P\tZoë\\ttab \\\\ back 日本語\t0"           # no Choice: and no effect


# ===================================================================== the shipped example
def test_the_example_file_is_an_example_and_off():
    files = sorted(EXAMPLE_DIR.glob("*.txt"))
    assert [f.name for f in files] == ["Example Custom E-mail (example, off).txt",
                                       "Example Custom Event (example, off).txt"]
    for f in files:
        assert f.read_text(encoding="utf-8").startswith("# EXAMPLE FILE")
    events = ce.load_folder(EXAMPLE_DIR)
    assert len(events) == 2 and all(ev.ok and ev.example and not ev.enabled for ev in events)
    assert [ev.kind for ev in events] == [ce.KIND_EMAIL, ce.KIND_POPUP]
    assert events[0].subject == "A Note From the Town Library" and events[0].sender == "The Town Library"
    data, report = ce.compile_events(events)
    assert data.decode().strip() == ce.FORMAT_LINE and report == [
        "Example Custom E-mail (example, off).txt: Example E-mail: off (Enabled: no)",
        "Example Custom Event (example, off).txt: Example Event: off (Enabled: no)"]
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
    assert "if (!IslandEventList[i]) return;      // not built yet" in body
    assert "gFilteredEvents[i] = IslandEventList[i];\n            IslandEventList[i] = 0;" in body
    # nothing in the custom events writes a pointer into the game's list: they never enter the random draw
    assert INC.count("IslandEventList[i] = ") == 1
    assert "FireEvent" not in INC.split("// ---- the compiled events", 1)[1]
    assert "ReadContentFilters();" in CPP and CPP.count("ApplyStockContentFilters();") == 2
    assert 'GetPrivateProfileIntW(L"ContentFilters", key, 0, SettingsPath) == 1' in INC


def test_the_effect_numbers_and_the_symptoms_agree_with_the_dll():
    enum = re.search(r"enum \{ CE_MONEY = 1, ([^}]*)\}", INC).group(1)
    names = ["CE_MONEY"] + [n.strip() for n in enum.split(",") if n.strip()]
    assert [n[3:].lower() for n in names] == list(ce.EFFECT_CODES)
    assert list(ce.EFFECT_CODES.values()) == list(range(1, len(names) + 1))
    assert "if (x.a == 2 || x.a == 6) SetSymptom(Villager(i) + 0x2AD4, x.a);" in INC
    assert set(ce.SYMPTOMS.values()) == {2, 6}
    assert "ClampStat(*Stat(i, STAT_HEALTH) + x.a, 1)" in INC          # never kills
    assert "GetRandom" not in INC                                         # the game's rand() is never called


def test_the_upgrades_menu_plays_a_picked_event_after_the_store_closes():
    handler = CPP.split("static bool __fastcall StoreHandleMessage(", 1)[1].split("\n}\n", 1)[0]
    assert handler.index("gCustomPending = 0;") < handler.index("ShowUpgrades();") < handler.index(
        "PlayCustomEvent(picked);")
    assert 'EnableWindow(GetDlgItem(dlg, ID_UP_CUSTOM), SettingOn(L"CustomEvents", true));' in CPP
    assert "static int CustomEventCost() { return PickAnEventCost(); }" in INC      # free cheats, Prices slider
    assert "MB_OKCANCEL | MB_DEFBUTTON2 | MB_ICONWARNING" in INC         # at your own risk, Cancel by default
    assert "ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL" in INC   # the text scrolls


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
    LoadCustomEvents();
    _setmode(_fileno(stdout), _O_BINARY);
    printf("%d\n", gCustomEventCount);
    for (int e = 0; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        printf("E|"); Put(v.title); printf("|%d|%d|%d|", v.risky ? 1 : 0, v.pageCount, v.kind);
        Put(v.subject ? v.subject : L"-"); printf("|"); Put(v.to ? v.to : L"-"); printf("|");
        Put(v.from ? v.from : L"-"); printf("\n");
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
        out.append(f"E|{e.title}|{int(e.risky)}|{len(e.pages)}|{e.kind}|{e.subject}|{e.to}|{e.sender}")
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
        f'cl /nologo /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp_path}\\\\" /Fe"{exe}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert build.returncode == 0, build.stdout + build.stderr
    events = ce.parse(BRANCHING + "\nEvent: Zoë 日本語\nText: second \\ one\nChoice: Only\n"
                      "\nEvent: Mail\nKind: Email\nSubject: Ünïcode: ok\nTo: Everyone\nFrom: Me\tand you\n"
                      "Text: hi\n", "t.txt")
    assert [ev.kind for ev in events] == [ce.KIND_POPUP, ce.KIND_POPUP, ce.KIND_EMAIL] and all(ev.ok for ev in events)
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


# ===================================================================== Email Events (the VV maker's parity)
def test_kind_email_and_its_own_lines():
    ev = ce.parse("Event: A\nKind: Email\nSubject: Hello\nTo: Grandma\nFrom: The Bakery\nText: x\n", "t.txt")[0]
    assert ev.ok and ev.kind == ce.KIND_EMAIL and (ev.subject, ev.to, ev.sender) == ("Hello", "Grandma", "The Bakery")
    assert ce.parse("Event: A\nKind: popup event\nText: x\n", "t")[0].kind == ce.KIND_POPUP
    assert ce.parse("Event: A\nText: x\n", "t")[0].kind == ce.KIND_POPUP              # the default
    bad = ce.parse("Event: A\nKind: letter\nText: x\n", "t")[0]
    assert "line 2: Kind: write Popup or Email" in bad.problems
    popup = ce.parse("Event: A\nSubject: Hi\nText: x\n", "t")[0]
    assert "Subject:, To: and From: are an e-mail's: add Kind: Email" in popup.problems
    long = ce.parse("Event: A\nKind: Email\nFrom: " + "x" * 201 + "\nText: x\n", "t")[0]
    assert any("From: is longer than 200" in p for p in long.problems)
    data, report = ce.compile_events([ev])
    assert data.decode().splitlines()[1] == "E\tA\t0\t1\t2\tHello\tGrandma\tThe Bakery"
    assert report == ["t.txt: A: ready (an e-mail)"]


def test_an_email_lands_in_the_inbox_and_plays_when_opened():
    play = INC.split("static void PlayCustomEvent(int index) {", 1)[1].split("\n}\n", 1)[0]
    assert "gCeEmailWaiting = index + 1;" in play
    assert "if (state && !CeMailQueued(state, CE_EVENT_MAIL)) CeQueueMail(state, CE_EVENT_MAIL);" in play
    assert "static const CeQueueMailFn CeQueueMail = (CeQueueMailFn)0x424500;" in INC
    assert "static const CeMailQueuedFn CeMailQueued = (CeMailQueuedFn)0x424030;" in INC
    assert "enum { CE_EVENT_MAIL = 1 };" in INC
    more = (ROOT / "native" / "vf1fun" / "more_events.inc").read_text(encoding="utf-8")
    email = more.split("static bool __fastcall MeNaturalEmail(", 1)[1].split("\n}\n", 1)[0]
    assert email.index("CeOpenWaitingEmail()") < email.index("MeReplaceNatural(ME_EMAIL)") < email.index("FireEmailEvent(")
    install = more.split("static void InstallMoreEvents() {", 1)[1].split("\n}\n", 1)[0]
    assert 'if (gMoreEventsOn || SettingOn(L"CustomEvents", true)) SliderRetarget(email, 1, (void *)&MeNaturalEmail);' \
        in install
    assert install.index("SliderRetarget(email") < install.index("if (!gMoreEventsOn) return;") < install.index(
        "SliderRetarget(popup")
    head = INC.split("static wchar_t *CeEmailText(", 1)[1].split("\n}\n", 1)[0]
    assert 'TR(L"Your Neighbors")' in head and 'TR(L"The {family} Family")' in head
    assert 'swprintf(head, n, TR(L"From: %ls\\r\\nTo: %ls\\r\\nSubject: %ls\\r\\n\\r\\n%ls")' in head


def test_the_vanilla_main_scene_queues_and_opens_event_mail_as_type_1():
    """0x44531D queues the island-event e-mail with ebp (1, set at 0x444DCC); 0x44503A opens type ebp through
    FireEmailEvent at 0x44507D: the type the DLL queues."""
    exe = Path(os.environ.get("VF1_VANILLA_DIR", "")) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("needs VF1_VANILLA_DIR")
    data = exe.read_bytes()
    import struct
    def at(va: int, n: int) -> bytes:
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        sections = struct.unpack_from("<H", data, pe + 6)[0]
        opt = struct.unpack_from("<H", data, pe + 20)[0]
        base = struct.unpack_from("<I", data, pe + 52)[0]
        for k in range(sections):
            sec = pe + 24 + opt + 40 * k
            vsize, vaddr, _raw_size, raw = struct.unpack_from("<IIII", data, sec + 8)
            if vaddr <= va - base < vaddr + vsize:
                off = raw + va - base - vaddr
                return data[off:off + n]
        raise AssertionError(hex(va))
    assert at(0x444DCC, 5) == b"\xBD\x01\x00\x00\x00"              # mov ebp, 1
    assert at(0x44531C, 6) == b"\x55\xE8" + struct.pack("<i", 0x424500 - 0x445322)   # push ebp; call QueueMail
    assert at(0x44503A, 2) == b"\x3B\xC5"                              # cmp eax, ebp
    assert at(0x44507D, 1) == b"\xE8"


def test_the_in_game_list_names_each_kind():
    proc = INC.split("static INT_PTR CALLBACK CustomEventsProc(", 1)[1].split("\n}\n", 1)[0]
    assert 'TR(L"Email Event")' in proc and 'TR(L"Popup Event")' in proc
