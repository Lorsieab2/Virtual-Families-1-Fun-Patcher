"""Custom Events, format version 3: an event is a popup or an e-mail (Kind:, Subject:, From:), a page has up to 7
answers, and Draw weight: / Natural: say how it comes by itself (patcher/vf1_custom_events.py, custom_events.inc).

* every event file of versions 1 and 2 still compiles to the very same bytes (tests/fixtures/custom_events_before_v3
  holds what the patcher made before version 3), even one whose text has a line "From: Grandma";
* Version: 3 is needed for the new lines, and each rule refuses with its reason;
* the DLL's own reader (a harness built from vf1fun.cpp, MSVC only) reads every field back, writes the same bytes, and
  refuses a version 3 line it could misread.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

import vf1_custom_events as ce

VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
BEFORE = ROOT / "tests" / "fixtures" / "custom_events_before_v3"

PARCEL = """\
Event: The Mystery Parcel
Version: 3
Kind: email
Subject: Is this parcel yours?
From: Mrs. Alder next door
Draw weight: 2
Text: A parcel for {name} was left on my porch by mistake. What should I do with it?
Choice: Send it over
    Outcome: 3
    Result: Inside is a $50 thank-you from an old friend.
    Money: +50
    Outcome: 1
    Result: It is only packing paper.
Choice: Keep it, with our thanks
    Result: Mrs. Alder is delighted, and so is {name}.
    Happiness: +10 person
Choice: Send it back
    Next: Later
Page: Later
Text: A week later the parcel comes back again.
Choice: Open it at last
    Result: It is full of cookies.
    Food: +30
Choice: Leave it on the porch
"""
SEVEN = "Event: Seven\nVersion: 3\nNatural: no\nText: Pick.\n" + "".join(f"Choice: Answer {k}\n" for k in range(1, 8))


def one(text: str) -> ce.CustomEvent:
    events = ce.parse(text, "t.txt")
    assert len(events) == 1
    return events[0]


# ===================================================================== versions 1 and 2 never change
def test_every_older_event_compiles_to_the_very_same_bytes():
    events = ce.parse((BEFORE / "events.txt").read_text(encoding="utf-8"), "events.txt")
    assert ce.compile_events(events)[0] == (BEFORE / "compiled.dat").read_bytes()
    assert ce.compile_events(events, {"F05", "F08"}, True)[0] == (BEFORE / "compiled_filtered.dat").read_bytes()
    assert "From: Grandma Subject: Your birthday" in events[0].pages[0].text and events[0].sender == ""
    # the same events are left out, for the same reason, except a new keyword's: it now says what it needs
    problems = "".join(f"{e.title}\t{p}\n" for e in events for p in e.problems)
    old = (BEFORE / "problems.txt").read_text(encoding="utf-8")
    assert old.count("\n") == problems.count("\n") == 2
    assert problems.splitlines()[1] == old.splitlines()[1]
    assert problems.splitlines()[0] == ("Not indented\tline 67: From: needs Version: 3 (older patchers then leave it "
                                        "out instead of misreading it)")


def test_an_older_event_beside_a_version_3_one_keeps_its_own_lines():
    """The compiled file's version is the whole file's: each other line of an older event stays as it was."""
    old = (BEFORE / "events.txt").read_text(encoding="utf-8")
    alone = ce.compile_events(ce.parse(old, "t.txt"))[0].decode().splitlines()
    both = ce.compile_events(ce.parse(old + "\n" + SEVEN, "t.txt"))[0].decode().splitlines()
    assert both[0] == "VF1CE\t3"
    for a, b in zip(alone[1:], both[1:]):
        assert b == (a + "\t1\t\t\t1\t1" if a.startswith("E\t") else a)


# ===================================================================== version 3
def test_the_example_of_the_format():
    ev = one(PARCEL)
    assert ev.ok, ev.problems
    assert (ev.kind, ev.subject, ev.sender, ev.draw_weight, ev.natural) == (
        "email", "Is this parcel yours?", "Mrs. Alder next door", 2, True)
    lines = ce.compile_events([ev])[0].decode().splitlines()
    assert lines[:2] == [ce.FORMAT_LINE_3, "E\tThe Mystery Parcel\t0\t2\t2\tIs this parcel yours?\tMrs. Alder next door"
                                           "\t2\t1"]


def test_an_email_without_subject_or_sender_leaves_them_to_the_game():
    ev = one("Event: Hello\nKind: E-mail\nVersion: 3\nText: x\n")     # Version: may come after them
    assert ev.ok and ev.kind == "email"
    assert ce.compile_events([ev])[0].decode().splitlines()[1] == "E\tHello\t0\t1\t2\t\t\t1\t1"


def test_a_page_has_up_to_seven_answers():
    ev = one(SEVEN)
    assert ev.ok and len(ev.pages[0].choices) == ce.MAX_CHOICES == 7
    lines = ce.compile_events([ev])[0].decode().splitlines()
    assert lines[1] == "E\tSeven\t0\t1\t1\t\t\t1\t0" and lines[2] == "P\tPick.\t7"
    assert one(SEVEN + "Choice: Answer 8\n").problems == ["the first page: more than 7 choices"]
    assert one(SEVEN.replace("Version: 3\nNatural: no\n", "")).problems == [
        "line 1: a page with more than 4 choices needs Version: 3 (older patchers then leave it out instead of "
        "misreading it)"]


def test_an_event_that_needs_nothing_new_is_compiled_as_before():
    ev = one("Event: A\nVersion: 3\nKind: popup\nDraw weight: 1\nNatural: yes\nText: x\n")
    assert ev.ok and ce.needed_version(ev) == 1
    assert ce.compile_events([ev])[0] == b"VF1CE\t1\r\nE\tA\t0\t1\r\nP\tx\t0\r\n"


@pytest.mark.parametrize("head, problem", [
    ("Version: 3\nKind: letter\n", "line 3: Kind: write popup or email"),
    ("Version: 3\nKind: email\nKind: email\n", "line 4: this event already has a Kind:"),
    ("Version: 3\nSubject: Hi\n", "line 1: Subject: and From: are only for an event with Kind: email"),
    ("Version: 3\nKind: popup\nFrom: Me\n", "line 1: Subject: and From: are only for an event with Kind: email"),
    ("Version: 3\nKind: email\nSubject:\n", "line 4: Subject: needs 1 to 60 characters"),
    ("Version: 3\nKind: email\nFrom: " + "x" * 61 + "\n", "line 4: From: is longer than 60 characters"),
    ("Version: 3\nDraw weight: 0\n", "line 3: Draw weight: write a whole number from 1 to 10,000"),
    ("Version: 3\nDraw weight: 10001\n", "line 3: Draw weight: write a whole number from 1 to 10,000"),
    ("Version: 3\nNatural: maybe\n", "line 3: Natural: write yes or no"),
    ("Version: 4\nText: a\n", f"line 2: {ce.NEWER_VERSION}"),
    ("Version: 2\nKind: email\n", "line 3: Kind: needs Version: 3 (older patchers then leave it out instead of "
                                  "misreading it)"),
    ("    Natural: no\n", "line 2: Natural: needs Version: 3 (older patchers then leave it out instead of "
                          "misreading it)"),
])
def test_each_new_rule_refuses_with_its_reason(head, problem):
    ev = one("Event: A\n" + head + "Text: x\n")
    assert problem in ev.problems
    assert ce.compile_events([ev])[0] == b"VF1CE\t1\r\n"


def test_the_new_lines_stand_before_the_text():
    ev = one("Event: A\nVersion: 3\nKind: email\nText: Dear all,\n    From: Grandma\n")
    assert ev.problems == ["line 5: From: write it right under Event:, before Text:"]


def test_more_events_keep_their_own_rules():
    import vf1_more_events as me
    events = me.events_for("VF1")
    assert events and all(e.ok and len(p.choices) <= ce.MAX_CHOICES_BEFORE_3 for e in events for p in e.pages)
    five = "Event: A\nId: X01\nText: x\n" + "".join(f"Choice: {k}\n" for k in range(5))
    assert "the first page: more than 4 choices" in ce.parse(five, "m", more=me.MoreSyntax)[0].problems


# ===================================================================== the library writes it
def test_the_library_writes_every_field_and_never_lowers_a_version():
    import vf1_custom_event_library as lib
    for text in (PARCEL, SEVEN):
        ev = one(text)
        assert lib.check_event(ev) == [] and lib.shape(one(lib.write_event(ev).text)) == lib.shape(ev)
    assert lib.write_event(one(PARCEL)).text.startswith(
        "Event: The Mystery Parcel\nVersion: 3\nKind: email\nSubject: Is this parcel yours?\n"
        "From: Mrs. Alder next door\nDraw weight: 2\n")
    assert "\nVersion: 3\n" in lib.write_event(one("Event: A\nVersion: 3\nText: x\n")).text
    assert "Version:" not in lib.write_event(one("Event: A\nText: x\n")).text


def test_the_library_keeps_from_grandma():
    """An older event's words are only words; in version 3 a paragraph that starts so is said to be a problem."""
    import vf1_custom_event_library as lib
    ev = one("Event: A\nText: Hello.\n\n    From: Grandma\n")
    assert ev.pages[0].text == "Hello.\n\nFrom: Grandma" and lib.check_event(ev) == []
    ev.kind = "email"
    assert any('a paragraph starts with "From:"' in p.words for p in lib.check_event(ev))
    long = one("Event: A\nVersion: 3\nNatural: no\nText: " + "word " * 18 + "From: Grandma " + "word " * 20 + "\n")
    assert lib.check_event(long) == []


# ===================================================================== the DLL
HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    static char b[262144]; int n = WideCharToMultiByte(CP_UTF8, 0, s ? s : L"", -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
// argv: settings.ini, the file the events read are written to again
int wmain(int argc, wchar_t **argv) {
    _setmode(_fileno(stdout), _O_BINARY);
    wcscpy_s(SettingsPath, MAX_PATH, argv[1]);
    swprintf(gCeWrittenFile, MAX_PATH, L"%ls.no written events", argv[1]);
    LoadCustomEvents();
    printf("%d\n", gCustomEventCount);
    static const CeEvent *list[CE_MAX_EVENTS];
    for (int e = 0; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        list[e] = &v;
        printf("E|"); Put(v.title); printf("|%d|", v.kind); Put(v.subject); printf("|"); Put(v.from);
        printf("|%d|%d|%d\n", v.drawWeight, v.natural ? 1 : 0, v.pages[0].choiceCount);
    }
    printf("W|"); Put(gCeLoadWhy); printf("\n");
    swprintf(gCeWrittenFile, MAX_PATH, L"%ls", argv[2]);
    if (!CeSaveWritten(list, gCustomEventCount)) return 2;
    return 0;
}
'''


@pytest.fixture(scope="module")
def loader(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat)")
    tmp = tmp_path_factory.mktemp("v3")
    src, exe, script = tmp / "v3.cpp", tmp / "v3.exe", tmp / "build.bat"
    src.write_text(HARNESS.replace("@SOURCE@", (ROOT / "native" / "vf1fun" / "vf1fun.cpp").as_posix()), encoding="utf-8")
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp}\\\\" /Fe"{exe}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert build.returncode == 0, build.stdout + build.stderr

    def run(data: bytes, folder: Path) -> tuple[list[str], bytes]:
        (folder / ce.COMPILED_NAME).write_bytes(data)
        again = folder / "again.dat"
        done = subprocess.run([str(exe), str(folder / "settings.ini"), str(again)], capture_output=True, timeout=60)
        assert done.returncode == 0, done.stderr
        return done.stdout.decode("utf-8").splitlines(), again.read_bytes()
    return run


def test_the_dll_reads_version_3_and_writes_the_same_bytes(loader, tmp_path):
    text = PARCEL + "\n" + SEVEN + "\nEvent: Zoë\nVersion: 3\nKind: email\nSubject: 日本語 \\ x\nText: y\n"
    data = ce.compile_events(ce.parse(text, "t.txt"))[0]
    out, again = loader(data, tmp_path)
    assert out == ["3", "E|The Mystery Parcel|2|Is this parcel yours?|Mrs. Alder next door|2|1|3",
                   "E|Seven|1|||1|0|7", "E|Zoë|2|日本語 \\ x||1|1|0", "W|"]
    assert again == data


def test_the_dll_reads_and_writes_older_files_as_before(loader, tmp_path):
    for name in ("compiled.dat", "compiled_filtered.dat"):
        data = (BEFORE / name).read_bytes()
        out, again = loader(data, tmp_path)
        assert out[-1] == "W|" and all("|1|||1|1|" in line for line in out[1:-1]) and int(out[0]) >= 2
        assert again == data


@pytest.mark.parametrize("change", [
    lambda e: e[:4] + ["3"] + e[5:],                        # a kind that does not exist
    lambda e: e[:4] + ["1"] + e[5:],                        # a popup with a subject
    lambda e: e[:5] + ["s" * 61] + e[6:],                   # a subject too long
    lambda e: e[:6] + ["f" * 61] + e[7:],
    lambda e: e[:7] + ["0"] + e[8:],                        # the weight, and natural
    lambda e: e[:7] + ["10001"] + e[8:],
    lambda e: e[:7] + ["2x"] + e[8:],
    lambda e: e[:7] + ["99999999999999"] + e[8:],
    lambda e: e[:8] + ["2"],
    lambda e: e[:8],                                        # a field missing, or one too many
    lambda e: e + ["1"],
    lambda e: e[:4],
])
def test_a_version_3_line_that_is_not_the_patchers_is_refused(loader, tmp_path, change):
    data = ce.compile_events(ce.parse(SEVEN + "\n" + PARCEL, "t.txt"))[0].decode().split("\r\n")
    at = next(i for i, line in enumerate(data) if line.startswith("E\tThe Mystery"))
    data[at] = "\t".join(change(data[at].split("\t")))
    out, _ = loader("\r\n".join(data).encode(), tmp_path)
    assert out[0] == "1" and out[1].startswith("E|Seven|") and "damaged" in out[-1]


def test_more_than_four_answers_only_in_a_version_3_file(loader, tmp_path):
    five = "VF1CE\t2\r\nE\tA\t0\t1\r\nP\tx\t5\r\n" + "C\ta\t1\r\nO\t1\t-1\t0\t\r\n" * 5
    assert loader(five.encode(), tmp_path)[0][0] == "0"
    eight = "VF1CE\t3\r\nE\tA\t0\t1\t1\t\t\t1\t1\r\nP\tx\t8\r\n" + "C\ta\t1\r\nO\t1\t-1\t0\t\r\n" * 8
    assert loader(eight.encode(), tmp_path)[0][0] == "0"
    out, _ = loader(b"VF1CE\t4\r\nE\tA\t0\t1\r\nP\tx\t0\r\n", tmp_path)
    assert out[0] == "0" and "newer patcher" in out[-1]
