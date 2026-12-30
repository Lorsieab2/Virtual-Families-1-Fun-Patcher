"""A custom event that comes as an e-mail (Kind: email): bought in the Custom Event window or the library, it waits on
the family's computer as a picked Email Event does and opens in the game's own e-mail look when a family member is
dropped there. Emulated (tests/popup_emu.py): vf1fun.dll's own code with the vanilla game's own dialog and fonts."""
from __future__ import annotations

import struct
import sys

import pytest

from conftest import ROOT

import vf1_custom_events as ce

sys.path.insert(0, str(ROOT / "tests"))
MAIL = (ROOT / "native" / "vf1fun" / "event_mail.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
SETTINGS = "C:\\Game\\settings.ini"
COMPILED = f"C:\\Game\\{ce.COMPILED_NAME}"

EVENTS = """\
Event: The Mystery Parcel
Version: 3
Kind: email
Subject: Is this parcel yours?
From: Mrs. Alder {next door}
Text: A parcel for {name} is here.
Choice: Send it over
    Result: Inside is $50.
    Money: +50
Choice: Send it back
    Next: Later
Page: Later
Text: It comes back again.
Choice: Open it
    Result: Cookies.
    Food: +30

Event: Plain Mail
Version: 3
Kind: email
Text: Hello.

Event: A Popup
Text: Knock knock.
"""
HARNESS = r'''
static wchar_t gTLog[65536];
static void __cdecl TRecord(const wchar_t *kind, int who, const wchar_t *lines) {
    swprintf(gTLog + wcslen(gTLog), 4000, L"%ls|%d|%ls#", kind, who, lines);
}
static void __cdecl TEvent(int, int, int, int) {}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Log() { return gTLog; }
extern "C" __declspec(dllexport) void __cdecl T_Start(int mail) {
    LogsEvent = &TEvent;
    LogsRecord = &TRecord;
    LoadCustomEvents();
    gMailOn = mail != 0;
}
extern "C" __declspec(dllexport) int __cdecl T_Count() { return gCustomEventCount; }
extern "C" __declspec(dllexport) int __cdecl T_Buy(int index, int who) { return CeBuy(0, index, who) ? 1 : 0; }
extern "C" __declspec(dllexport) int __cdecl T_Pending() { return gCustomPending; }
extern "C" __declspec(dllexport) int __cdecl T_Open() { return EvMailOpen(IslandEventsGet(), 0, (void *)0x5000) ? 1 : 0; }
extern "C" __declspec(dllexport) void __cdecl T_Play(int index) { PlayCustomEvent((void *)0x5000, index); }
extern "C" __declspec(dllexport) int __cdecl T_Waiting() { return gMailCount; }
extern "C" __declspec(dllexport) unsigned __cdecl T_Mail(int i, int field) {
    return field == 0 ? gMail[i].kind : field == 1 ? gMail[i].index : gMail[i].cost;
}
extern "C" __declspec(dllexport) void __cdecl T_SetMail(int i, unsigned kind, unsigned index, int cost) {
    gMail[i].kind = (int)kind; gMail[i].index = (int)index; gMail[i].cost = cost;
    if (gMailCount <= i) gMailCount = i + 1;
}
// the waiting e-mails written to a file and read back: how many came back; the others at `bad`
extern "C" __declspec(dllexport) int __cdecl T_RoundTrip(int *badCount) {
    static unsigned char buf[kMailHead + EV_MAIL_MAX * 12 + 8];
    unsigned n = EvMailEncode(buf, 0x1234, 99);
    EvMail bad[EV_MAIL_MAX];
    int count = 0;
    bool natural = false;
    if (EvMailDecode(buf, n, 0x1234, 99, gMail, &count, &natural, bad, badCount) != 1) return -1;
    return gMailCount = count;
}
extern "C" __declspec(dllexport) void __cdecl T_GiveBackUnknown(unsigned kind, unsigned index, int cost) {
    gMailOwed.why = MAIL_OWED_NONE;
    EvMail m = { (int)kind, (int)index, cost };
    EvMailGiveBackUnknown(&m, 1, "C:\\x.dat", 1);
    EvMailPayOwed();
}
extern "C" __declspec(dllexport) void __cdecl T_Free(int on) { gFreeCheats = on != 0; }
extern "C" __declspec(dllexport) void __cdecl T_Forget() { gCustomEventsLoaded = false; gCustomEventCount = gCompiledEventCount = 0; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Describe(int index) {
    static wchar_t s[8000];
    CeBuf b = {};
    CeDescribe(gCustomEvents[index], b);
    wcsncpy_s(s, 8000, CeBufText(b), _TRUNCATE);
    return s;
}
'''
QUESTION = "Do you want to buy Custom Event for $2000?\r\nPress OK to confirm, or Cancel."
ON_ITS_WAY = ("Your custom event is on its way. It comes as an e-mail: drop a family member on the computer to read "
              "it.")
GIVEN_BACK = "Your e-mail event could not happen, so it was not played. Your $2000 was given back."


@pytest.fixture(scope="module")
def dll(tmp_path_factory):
    pytest.importorskip("unicorn")
    import popup_emu
    return popup_emu.build(tmp_path_factory.mktemp("custom_email"), HARNESS)


def start(dll, text=EVENTS, mail=1, **kw):
    import popup_emu
    e = popup_emu.PopupEmu(dll, **kw)
    e.files_on_disk[COMPILED] = ce.compile_events(ce.parse(text, "t.txt"))[0]
    e.dll_call("P_Load", e.wide(SETTINGS))
    e.dll_call("T_Start", mail)
    return e


@pytest.fixture
def emu(dll):
    return start(dll)


def records(e):
    return [r.split("|", 2) for r in e.wstr(e.dll_call("T_Log")).split("#") if r]


def answer(*clicks):
    """Each frame's click, in turn (2 the first answer ..., 1 OK), None a frame with none."""
    left = list(clicks)
    return lambda popup: left.pop(0) if left else "end"


def test_bought_it_waits_on_the_computer_and_opens_in_the_e_mail_look(emu):
    assert emu.dll_call("T_Count") == 3
    assert emu.dll_call("T_Buy", 0, -1) == 1
    assert emu.boxes == [QUESTION, ON_ITS_WAY]
    assert emu.money == 8000 and emu.pushed == [1] and emu.dll_call("T_Waiting") == 1
    assert emu.dll_call("T_Pending") == 0                            # nothing pops up when the menu closes
    assert records(emu) == [["Purchase made", "-1", "Item: Custom Events\nEvent: The Mystery Parcel (Email Event)\n"
                                                    "Price: $2000\nCharged: $2000\nChanged by: Custom Events\n"]]
    emu.turns = answer(3, None, 2, None, 1)                          # Send it back, Open it, OK
    assert emu.dll_call("T_Open") == 1
    first, second, last = emu.frames[0], emu.frames[2], emu.frames[4]
    assert all(f["email"] and f["title"] == "Is this parcel yours?" for f in emu.frames)
    assert first["text"] == "From: Mrs. Alder {next door}\nTo: The Miller Family\n\nA parcel for Maria is here."
    assert [a["words"] for a in first["answers"]] == ["Send it over", "Send it back"]
    assert second["text"] == "It comes back again." and [a["words"] for a in second["answers"]] == ["Open it"]
    assert last["text"].startswith("Cookies.") and last["choices"] == 0 and last["ok"]
    assert emu.money == 8000 and emu.dll_call("T_Waiting") == 0      # no second charge
    assert emu.boxes == [QUESTION, ON_ITS_WAY] and len(records(emu)) == 1


def test_no_subject_no_sender_and_no_family_name(emu):
    emu.write(emu.gs + 0x1B12C, b"\0")
    assert emu.dll_call("T_Buy", 1, -1) == 1
    emu.turns = answer(1)
    assert emu.dll_call("T_Open") == 1
    assert emu.frames[0]["title"] == "Plain Mail"
    assert emu.frames[0]["text"] == "From: Your Neighbors\nTo: Your Family\n\nHello."


def test_a_popup_event_is_as_before_but_says_it_is_on_its_way(emu):
    assert emu.dll_call("T_Buy", 2, -1) == 1
    assert emu.boxes == [QUESTION, "Your custom event is on its way."]
    assert emu.money == 10000 and emu.dll_call("T_Pending") == 3 and records(emu) == [] and emu.pushed == []
    emu.turns = answer(1)
    emu.dll_call("T_Play", 2)
    assert emu.money == 8000 and emu.frames[0]["text"] == "Knock knock." and not emu.frames[0]["email"]
    assert emu.frames[0]["title"] == "A Popup"


def test_the_family_member_picked_is_in_it_while_they_are_the_same(emu):
    for slot, name in ((1, "Otto"), (2, "Ben"), (29, "Zed")):
        emu.home(slot, name)
    emu.turns = lambda popup: "end"

    def person(after=lambda: None, who=2):
        assert emu.dll_call("T_Buy", 0, who) == 1
        after()
        emu.frames.clear()
        assert emu.dll_call("T_Open") == 1
        return emu.frames[0]["person"]
    assert [person() for _ in range(6)] == [2] * 6
    assert [person(who=29) for _ in range(6)] == [29] * 6
    # someone else in that slot, or gone from home: one at home, drawn when it is opened
    emu.home(2, "Ben")
    assert len({person(lambda: emu.home(2, "Anna")) for _ in range(20) if not emu.home(2, "Ben")}) > 1
    emu.home(2, "Ben")
    assert 2 not in {person(lambda: emu.home(2, "Ben", present=False)) for _ in range(12) if not emu.home(2, "Ben")}


def test_the_file_keeps_it_and_an_older_reader_gives_only_it_back(emu):
    emu.home(29, "Zed")
    emu.dll_call("T_SetMail", 0, 1, 40, 2000)
    emu.dll_call("T_Buy", 0, 29)
    emu.dll_call("T_Buy", 1, -1)
    before = [tuple(emu.dll_call("T_Mail", i, f) for f in range(3)) for i in range(3)]
    assert before[1][0] & 0xFF == 3 and before[1][0] >> 16 & 0x1F == 30 and before[2][0] == 3
    bad = emu.alloc(4)
    assert emu.dll_call("T_RoundTrip", bad) == 3 and emu.r32(bad) == 0
    assert [tuple(emu.dll_call("T_Mail", i, f) for f in range(3)) for i in range(3)] == before
    # the reader before this change: `base = kind & ~0x100` is none it knows, so it goes to `bad` alone
    assert before[1][0] & ~0x100 not in (1, 2) and before[2][0] & ~0x100 not in (1, 2)
    # a mark no build writes, or no fingerprint: unknown, given back alone
    for kind, index in ((3 | 0x100, 5), (3 | 0x200000, 5), (3, 0), (0x10001, 40), (0x10002, 3), (4, 5)):
        emu.dll_call("T_SetMail", 1, kind, index, 2000)
        assert emu.dll_call("T_RoundTrip", bad) == 2 and emu.r32(bad) == 1, hex(kind)
        emu.dll_call("T_SetMail", 1, *before[1])
        emu.dll_call("T_SetMail", 2, *before[2])


def test_an_event_that_is_gone_gives_its_money_back(emu):
    emu.dll_call("T_Buy", 0, -1)
    emu.files_on_disk[COMPILED] = ce.compile_events(ce.parse("Event: Other\nText: x\n", "t"))[0]
    emu.dll_call("T_Forget")
    emu.boxes.clear()
    assert emu.dll_call("T_Open") == 0
    assert emu.money == 10000 and emu.boxes == [GIVEN_BACK] and emu.frames == []
    assert records(emu)[1:] == [["Purchase refunded", "-1",
                                 "Item: Custom Events\nPrice: $2000\nCharged: $2000, given back\n"
                                 "How: Its event is no longer among the custom events.\n"]]
    assert emu.dll_call("T_Waiting") == 0


@pytest.mark.parametrize("kind", [3, 2])                              # a custom event, one of More Events'
def test_the_refund_box_leaves_full_screen(emu, kind):
    """A box over a full-screen game can stay hidden behind it: the game is in a window while it is open."""
    screen, during = [0x1001], []
    emu.sdl_module = 0x7E000000

    def switch(e):
        screen[0] = e.arg(1)
        return 0, 0
    emu.dyn_procs.update({"SDL_GetKeyboardFocus": lambda e: (0x7700, 0), "SDL_GL_GetCurrentWindow": lambda e: (0, 0),
                          "SDL_GetWindowFlags": lambda e: (screen[0], 0), "SDL_SetWindowFullscreen": switch})
    box = emu.imports["MessageBoxW"]
    emu.imports["MessageBoxW"] = lambda e: (during.append(screen[0]), box(e))[1]
    emu.dll_call("T_SetMail", 0, kind, 0x10000 | ord("X") << 8 | 9, 2000)       # an event that is not there
    assert emu.dll_call("T_Open") == 0 and emu.money == 12000
    assert len(emu.boxes) == 1 and "Your $2000 was given back." in emu.boxes[0]
    assert during == [0] and screen == [0x1001]


def test_a_file_that_now_says_popup_still_opens_as_the_mail_that_waited(emu):
    emu.dll_call("T_Buy", 1, -1)
    emu.files_on_disk[COMPILED] = ce.compile_events(ce.parse("Event: Plain Mail\nText: Hello.\n", "t"))[0]
    emu.dll_call("T_Forget")
    emu.turns = answer(1)
    assert emu.dll_call("T_Open") == 1
    assert emu.frames[0]["email"] and emu.frames[0]["title"] == "Plain Mail"


def test_a_free_one_that_cannot_come_says_nothing_was_charged(emu):
    emu.dll_call("T_Free", 1)
    emu.answers = [1]
    assert emu.dll_call("T_Buy", 0, -1) == 1
    assert emu.money == 10000
    emu.files_on_disk[COMPILED] = b"VF1CE\t1\r\n"
    emu.dll_call("T_Forget")
    emu.boxes.clear()
    assert emu.dll_call("T_Open") == 0 and emu.money == 10000
    assert emu.boxes == ["Your e-mail event could not happen, so it was not played. Nothing was charged."]


def test_without_the_queue_or_with_32_waiting_nothing_is_asked_or_charged(dll):
    e = start(dll, mail=0)
    assert e.dll_call("T_Buy", 0, -1) == 0
    assert e.money == 10000 and e.boxes == ["E-mail events are not available with this game file, so no event was "
                                            "queued. Choose Popup instead."]
    assert [r[0] for r in records(e)] == ["Purchase refused"]
    assert e.dll_call("T_Buy", 2, -1) == 1                            # a popup still can
    e = start(dll)
    for k in range(32):
        e.dll_call("T_SetMail", k, 3, 1234 + k, 0)
    assert e.dll_call("T_Buy", 0, -1) == 0
    assert e.money == 10000 and e.boxes == ["32 bought events are already waiting to happen, so no more can be queued "
                                            "now. Nothing was charged."]


def test_a_full_computer_gives_the_money_back(emu):
    emu.holds = False                                                 # the game's own ten mails are full
    assert emu.dll_call("T_Buy", 0, -1) == 0
    assert emu.money == 10000 and emu.boxes == [QUESTION, GIVEN_BACK]
    assert [r[0] for r in records(emu)] == ["Purchase made", "Purchase refunded"]


def test_the_next_mail_goes_on_the_computer_as_one_is_opened(emu):
    emu.dll_call("T_Buy", 0, -1)
    emu.dll_call("T_Buy", 1, -1)
    emu.pushed.clear()
    emu.turns = lambda popup: "end"
    assert emu.dll_call("T_Open") == 1 and emu.pushed == [1]
    assert emu.dll_call("T_Open") == 1 and emu.pushed == [1]
    assert [f["title"] for f in emu.frames] == ["Is this parcel yours?", "Plain Mail"]       # the oldest first


def test_an_entry_the_file_reader_does_not_know_is_logged_as_what_it_is(emu):
    kind = 3 | 0x200000
    emu.imports["CreateFileA"] = lambda e: (0x900, 28)
    emu.dll_call("T_GiveBackUnknown", kind, 0x10000 | ord("X") << 8 | 9, 700)
    assert emu.money == 10700
    assert f"Unknown e-mail: kind {kind}, event {0x10000 | ord('X') << 8 | 9}\n" in records(emu)[0][2]


def test_the_library_says_what_comes_as_an_e_mail(emu):
    text = emu.wstr(emu.dll_call("T_Describe", 0))
    assert text.startswith("Subject: Is this parcel yours?\r\nFrom: Mrs. Alder {next door}\r\n\r\nThe Mystery Parcel\r\n")
    assert emu.wstr(emu.dll_call("T_Describe", 1)).startswith("Subject: Plain Mail\r\nFrom: Your Neighbors\r\n")
    assert emu.wstr(emu.dll_call("T_Describe", 2)).startswith("A Popup\r\n")


def test_the_queue_is_installed_with_custom_events_alone():
    install = MAIL.split("static void InstallEventMail() {", 1)[1].split("\n}\n", 1)[0]
    assert ('if (!SettingOn(L"PickAnEvent", true) && !SettingOn(L"CustomEvents", true) && !gMoreEventsOn) return;'
            in install)
