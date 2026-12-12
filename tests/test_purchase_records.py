"""Every paid story purchase is in the Family History log, the ones that do not happen too (the owner, 2026-12-06:
"everything is important and must be logged"; the VV-to-VF porting audit, 2026-12-10).

The Virtual Villagers patcher logs only a delivered island event. Virtual Families 1 logged the delivered Pick an Event,
Roll the Dice, Custom Event and Time Skip, but nothing when the player called a purchase off, nothing when one was
refused before anything was charged, and nothing when one was bought and then could not happen (its money given
back). Each of those now writes one record (vf1logs.dll's VF1Logs_Record, the "Label: value" lines every vf1fun
record has):

  Purchase cancelled   Cancel (or Esc), the window's X, No on the price question, Cancel on the risk question
  Purchase refused     not enough money, the Content Filters keep it out, it cannot happen now (nothing charged)
  Purchase refunded    charged, then it could not happen: the money given back

and the money never changes for a cancel or a refusal. Emulated: a harness DLL that includes native/vf1fun/vf1fun.cpp
runs with the vanilla exe in tests/kids_emu.py (as tests/test_event_list_money_age.py does): the game's own event list,
CMoney::Adjust and the real dialog procedures, with the Windows calls and the event firing as stand-ins. It needs the
vanilla game (VF1_VANILLA_DIR) and the MSVC toolchain, so it skips elsewhere."""
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

OPERATOR_NEW, MONEY = 0x497B14, 0x50C60C
FIRE_EVENT, FIRE_EMAIL_EVENT, GAME_WINDOW = 0x41B360, 0x41B3A0, 0x4080B0
VILLAGERS, STRIDE = 0x5B8898 + 0x14640, 0x145FC
LB_ADDSTRING, LB_GETCURSEL, LB_GETITEMDATA, LB_SETITEMDATA = 0x180, 0x188, 0x199, 0x19A
WM_INITDIALOG, WM_COMMAND, WM_CLOSE = 0x110, 0x111, 0x10
IDOK, IDCANCEL, IDYES, IDNO = 1, 2, 6, 7
ALLERGY = 40                          # Allergy Season: a Popup Event whose CanFire is always true (`mov al, 1; ret`)
# What the player is told when a bought event cannot happen: given back only when it was charged.
NOTHING_CHARGED = "That event can't happen right now, so nothing happened. Nothing was charged."
GIVEN_BACK = "That event can't happen right now, so nothing happened. Your $2000 was given back."

HARNESS = r'''
#include "@SOURCE@"
static wchar_t gTLog[65536];
static void __cdecl TRecord(const wchar_t *kind, int who, const wchar_t *lines) {
    wchar_t head[96];
    swprintf(head, 96, L"%ls|%d|", kind, who);
    wcscat_s(gTLog, head);
    wcscat_s(gTLog, lines);
    wcscat_s(gTLog, L"#");
}
static void __cdecl TEvent(int kind, int, int a, int) {
    wchar_t s[64];
    swprintf(s, 64, L"EVENT %d|-1|%d#", kind, a);
    wcscat_s(gTLog, s);
}
extern "C" __declspec(dllexport) void __cdecl T_Logs(int on) {
    LogsEvent = on ? &TEvent : 0;
    LogsRecord = on ? &TRecord : 0;
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Log() { return gTLog; }
extern "C" __declspec(dllexport) int __cdecl T_Ids(int which) {
    return which == 0 ? IDOK : which == 1 ? ID_CE_PLAY : which == 2 ? ID_UP_DICE : which == 3 ? ID_UP_PICK : 0;
}
extern "C" __declspec(dllexport) int __cdecl T_Pick(unsigned msg, unsigned wp) {
    return (int)PickEventProc((HWND)0x77, msg, wp, 0);
}
extern "C" __declspec(dllexport) int __cdecl T_PickPending() { return gPickPending; }
extern "C" __declspec(dllexport) void __cdecl T_FirePicked(int index) { FirePickedEvent((void *)0x5000, index); }
extern "C" __declspec(dllexport) int __cdecl T_IsEmail(int index) {
    return IslandEventListReady() && IslandEventList[index] && EventIsEmail(IslandEventList[index]);
}
extern "C" __declspec(dllexport) void __cdecl T_Upgrades(unsigned id) { UpgradesProc((HWND)0x77, WM_COMMAND, id, 0); }
extern "C" __declspec(dllexport) unsigned __cdecl T_RollAddr() { return (unsigned)&RollPending; }
extern "C" __declspec(dllexport) void __cdecl T_Store() {
    StoreHandleMessage((void *)0x5000, 0, MessageButtonClicked, UpgradesButtonId);
}
extern "C" __declspec(dllexport) int __cdecl T_MailOpen(int kind, int index, int cost) {
    gMailOn = true;
    gMail[0].kind = kind; gMail[0].index = index; gMail[0].cost = cost;
    gMailCount = 1;
    gMailNatural = false;
    return EvMailOpen(IslandEventsGet(), 0, (void *)0x5000);
}
extern "C" __declspec(dllexport) void __cdecl T_Unmatched(int a, int b) {
    EvMail mail[2] = { { EV_MAIL_GAME, 37, a }, { EV_MAIL_GAME, 38, b } };
    EvMailGiveBackUnmatched(mail, 2, "C:\\Saves\\Save 1.dat", 1);
}
extern "C" __declspec(dllexport) void __cdecl T_MailTick() { EventMailTick(); }
extern "C" __declspec(dllexport) void __cdecl T_MailDamaged(int keptAside) {
    gMailLater.refund = false; gMailLater.keptAside = keptAside != 0; gMailLaterWaiting = true; }
extern "C" __declspec(dllexport) void __cdecl T_MorePicked(int k) { gMoreEventsOn = true; MePlayPicked(k, (void *)0x5000, false); }
extern "C" __declspec(dllexport) void __cdecl T_CeFake(int risky) {
    static wchar_t title[] = L"The Test Event", text[] = L"Something happens.";
    static CePage page;
    page.text = text; page.choiceCount = 0; page.choices = 0;
    CeEvent &e = gCustomEvents[0];
    e.title = title; e.risky = risky != 0; e.pageCount = 1; e.pages = &page; e.written = false;
    gCustomEventCount = gCompiledEventCount = 1;
    gCustomEventsLoaded = true;
}
extern "C" __declspec(dllexport) int __cdecl T_Custom(unsigned msg, unsigned wp) {
    return (int)CustomEventsProc((HWND)0x77, msg, wp, 0);
}
extern "C" __declspec(dllexport) int __cdecl T_CustomPending() { return gCustomPending; }
extern "C" __declspec(dllexport) void __cdecl T_PlayCustom(unsigned scene) { PlayCustomEvent((void *)scene, 0); }
extern "C" __declspec(dllexport) void __cdecl T_TimeSkip() { TimeSkipClicked((HWND)0x77); }
extern "C" __declspec(dllexport) int __cdecl T_SkipActive() { return gTimeSkip.active; }
extern "C" __declspec(dllexport) int __cdecl T_SkipPrice() { return TimeSkipPrice(); }
extern "C" __declspec(dllexport) int __cdecl T_PickPrice() { return PickAnEventCost(); }
'''


def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("purchases")
    src = tmp_path / "purchase_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "purchase_harness.dll"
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
    exe = _vanilla_exe()
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(exe, harness_dll)
    e.rows = []                        # (text, item data) of the dialog's list
    e.sel = -1
    e.answers = []                     # the next MessageBoxW answers (then IDYES)
    e.boxes = []
    e.dialog_answer = 0                # what DialogBoxIndirectParamW returns
    e.on_dialog = None
    e.fired = 0                        # what FireEvent / FireEmailEvent return
    gs = e.alloc(0x1B400)
    family = e.alloc(0x200)
    e.write(family, b"\x01")
    title = e.alloc(0x40)
    e.write(title, b"An Event\0")

    def send(emu):
        msg, wp, lp = emu.arg(1), emu.arg(2), emu.arg(3)
        if msg == LB_ADDSTRING:
            emu.rows.append([emu.wstr(lp), 0])
            return len(emu.rows) - 1, 16
        if msg == LB_SETITEMDATA:
            if 0 <= wp < len(emu.rows):
                emu.rows[wp][1] = lp
            return 0, 16
        if msg == LB_GETCURSEL:
            return emu.sel & 0xFFFFFFFF, 16
        if msg == LB_GETITEMDATA:
            return (emu.rows[wp][1] if 0 <= wp < len(emu.rows) else -1) & 0xFFFFFFFF, 16
        return 0, 16

    def message(emu):
        emu.boxes.append(emu.wstr(emu.arg(1)))
        return (emu.answers.pop(0) if emu.answers else IDYES), 16

    def dialog(emu):
        if emu.on_dialog:
            emu.on_dialog(emu)
        return emu.dialog_answer, 20

    def fire(emu):
        return emu.fired, 4
    e.seam(OPERATOR_NEW, lambda emu: (emu.alloc(emu.arg(0) or 1), 0))
    e.seam(0x450530, lambda emu: (0x1234, 0))                 # theStringManager::Get
    e.seam(0x44FD90, lambda emu: (title, 4))                  # ::GetString: one title for every id
    e.seam(0x423660, lambda emu: (gs, 0))                     # theGameState::Get
    e.seam(0x481730, lambda emu: (family, 0))                 # CFamilyTree::GetCurrentFamily
    e.seam(0x44C560, lambda emu: (0, 4))                      # the cash sound
    e.seam(FIRE_EVENT, fire)                                  # the game's own Random Event (stood in for)
    e.seam(FIRE_EMAIL_EVENT, fire)
    e.seam(GAME_WINDOW, lambda emu: (0, 0))                   # no game window: the in-game popup cannot be built
    ptd = e.alloc(0x100)
    e.seam(0x49D9E5, lambda emu: (ptd, 0))                    # the C runtime's _getptd (its rand seed at +0x14)
    e.seam(0x422320, lambda emu: (0, 0))                      # the game clock (CMoney::UpdateInterest reads it)
    e.dyn_procs["QueryActCtxW"] = lambda emu: (1, 28)
    e.dyn_procs["FindActCtxSectionStringW"] = lambda emu: (0, 20)

    def module_handle_ex(emu):
        emu.w32(emu.arg(2), 0x30000000)
        return 1, 12
    e.dyn_procs["GetModuleHandleExW"] = module_handle_ex

    def module_file(emu):
        path = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1fun.dll\0".encode("utf-16-le")
        emu.write(emu.arg(1), path)
        return len(path) // 2 - 1, 12
    e.imports.update({
        "GetModuleFileNameW": module_file,
        "GetPrivateProfileIntW": lambda emu: (emu.arg(2), 16),        # every setting at its default
        "IsBadReadPtr": lambda emu: (0, 8),
        "HeapAlloc": lambda emu: (emu.alloc(emu.arg(2) or 1), 12),    # the popup's text (malloc)
        "HeapFree": lambda emu: (1, 12),
        "GetDlgItem": lambda emu: (0x1000 + emu.arg(1), 8),
        "SendMessageW": send,
        "MessageBoxW": message,
        "DialogBoxIndirectParamW": dialog,
        "EnableWindow": lambda emu: (0, 8),
        "IsWindowEnabled": lambda emu: (1, 4),
        "CheckDlgButton": lambda emu: (1, 12),
        "IsDlgButtonChecked": lambda emu: (0, 8),
        "InvalidateRect": lambda emu: (1, 12),
        "MoveFileExA": lambda emu: (1, 12),
        "GetLastError": lambda emu: (0, 0),
    })
    e.call(e.dll_export("T_Logs"), (1,))
    set_money(e, 10000)
    assert e.call(e.dll_export("T_PickPrice")) == 2000             # the records below say $2000
    return e


def money(e):
    return struct.unpack("<f", e.read(MONEY, 4))[0]


def set_money(e, amount):
    e.write(MONEY, struct.pack("<f", float(amount)))


def records(e):
    text = e.wstr(e.call(e.dll_export("T_Log")))
    return [r.split("|", 2) for r in text.split("#") if r]


def purchases(e):
    return [r for r in records(e) if r[0].startswith("Purchase")]


def home(e, slot=0):
    v = VILLAGERS + slot * STRIDE
    e.write(v + 0x13574, b"\x01\x00\x00\x00\x00")             # present, at home
    e.w32(v + 0x2AE0, 80)


def rec(kind, *lines):
    return [kind, "-1", "".join(line + "\n" for line in lines)]


def pick_open(e, index=ALLERGY):
    e.call(e.dll_export("T_Pick"), (WM_INITDIALOG, 0))
    e.sel = [data for _, data in e.rows].index(index)


MADE = ("Purchase made", "Item: Pick an Event", "Event: An Event (Popup Event)", "Price: $2000", "Charged: $2000",
        "Changed by: Pick an Event")


# ---- Pick an Event (the Virtual Villagers patcher's words: the VF area-1 shared spec, 2026-12-11)
def test_closing_pick_an_event_charges_nothing_shows_nothing_and_is_logged(emu):
    pick_open(emu)
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, IDCANCEL))     # Cancel, or Esc
    emu.call(emu.dll_export("T_Pick"), (WM_CLOSE, 0))              # the window's X
    assert money(emu) == 10000 and emu.call(emu.dll_export("T_PickPending")) == 0
    assert emu.boxes == []                                         # no message
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Pick an Event", "Price: $2000", "Charged: nothing",
            "Reason: The picker was closed with Cancel or Esc."),
        rec("Purchase cancelled", "Item: Pick an Event", "Price: $2000", "Charged: nothing",
            "Reason: The picker was closed with the window's X.")]


def test_cancel_on_the_price_question_charges_nothing_and_is_logged(emu):
    pick_open(emu)
    emu.answers = [IDCANCEL]
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, emu.call(emu.dll_export("T_Ids"), (0,))))
    assert money(emu) == 10000 and emu.call(emu.dll_export("T_PickPending")) == 0
    assert emu.boxes == ["Do you want to buy Pick an Event (An Event) for $2000?\n\nPress OK to confirm, or Cancel."]
    assert purchases(emu) == [rec("Purchase cancelled", "Item: Pick an Event", "Event: An Event (Popup Event)",
                                  "Price: $2000", "Charged: nothing",
                                  "Reason: Cancel was pressed on the price question.")]


def test_a_family_that_cannot_pay_is_told_before_the_picker_opens_and_it_is_logged(emu):
    set_money(emu, 1500.75)
    opened = []
    emu.on_dialog = lambda emu: opened.append(1)
    emu.call(emu.dll_export("T_Upgrades"), (emu.call(emu.dll_export("T_Ids"), (3,)),))
    assert opened == [] and money(emu) == 1500.75 and emu.call(emu.dll_export("T_PickPending")) == 0
    assert emu.boxes == ["This costs $2000, and your family has $1500."]
    assert purchases(emu) == [rec("Purchase refused", "Item: Pick an Event", "Price: $2000", "Charged: nothing",
                                  "Reason: This costs $2000, and your family has $1500.")]
    set_money(emu, 2000)                                              # enough: the picker opens
    emu.call(emu.dll_export("T_Upgrades"), (emu.call(emu.dll_export("T_Ids"), (3,)),))
    assert opened == [1] and len(purchases(emu)) == 1


def test_a_bought_pick_says_it_is_on_its_way_and_is_logged_when_it_is_paid(emu):
    pick_open(emu)
    emu.answers = [IDOK, IDOK]
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, emu.call(emu.dll_export("T_Ids"), (0,))))
    assert emu.call(emu.dll_export("T_PickPending")) == ALLERGY and money(emu) == 10000
    assert emu.boxes == ["Do you want to buy Pick an Event (An Event) for $2000?\n\nPress OK to confirm, or Cancel.",
                         "An Event is on its way."]
    assert records(emu) == []                                         # nothing paid yet
    emu.fired = 1
    emu.call(emu.dll_export("T_FirePicked"), (ALLERGY,))
    assert money(emu) == 8000
    assert records(emu) == [rec(*MADE), ["EVENT 9", "-1", "-1"]]    # then the Pick an Event record, as before


def test_a_pick_that_cannot_happen_is_given_back_and_logged(emu):
    pick_open(emu)
    emu.fired = 0
    emu.call(emu.dll_export("T_FirePicked"), (ALLERGY,))
    assert money(emu) == 10000                                        # charged, then given back: never more
    assert emu.boxes == [GIVEN_BACK]
    assert purchases(emu) == [rec(*MADE),
                              rec("Purchase refunded", "Item: Pick an Event", "Event: An Event (Popup Event)",
                                  "Price: $2000", "Charged: $2000, given back", "Reason: It could not happen now.")]


def test_a_picked_email_that_cannot_be_queued_is_given_back_and_logged(emu):
    email = next(i for i in range(1, 72) if emu.call(emu.dll_export("T_IsEmail"), (i,)))
    emu.call(emu.dll_export("T_FirePicked"), (email,))               # the mail queue is off: it cannot wait
    assert money(emu) == 10000
    made = ("Purchase made", "Item: Pick an Event", "Event: An Event (Email Event)") + MADE[3:]
    assert purchases(emu) == [rec(*made),
                              rec("Purchase refunded", "Item: Pick an Event", "Event: An Event (Email Event)",
                                  "Price: $2000", "Charged: $2000, given back",
                                  "Reason: Its e-mail could not be put on the computer.")]


def test_a_picked_email_that_cannot_happen_when_opened_is_given_back_and_logged(emu):
    email = next(i for i in range(1, 72) if emu.call(emu.dll_export("T_IsEmail"), (i,)))
    set_money(emu, 8000)                                              # paid when it was put on the computer
    emu.fired = 0
    assert emu.call(emu.dll_export("T_MailOpen"), (1, email, 2000)) == 0
    assert emu.call(emu.dll_export("T_MailOpen"), (1 | 0x100, email, 2000)) == 0   # picked with the override
    assert money(emu) == 12000
    refunded = ("Purchase refunded", "Item: Pick an Event", "Event: An Event (Email Event)", "Price: $2000",
                "Charged: $2000, given back")
    assert purchases(emu) == [rec(*refunded, "Reason: It could not happen when its e-mail was opened."),
                              rec(*refunded, "Override: on", "Reason: It could not happen when its e-mail was opened.")]


def test_waiting_emails_given_back_for_another_save_are_logged(emu):
    emu.call(emu.dll_export("T_Unmatched"), (2000, 500))
    assert money(emu) == 12500
    assert purchases(emu) == []                                       # the log is shut during a load ...
    emu.call(emu.dll_export("T_MailTick"))                            # ... so it is written at the next frame
    emu.call(emu.dll_export("T_MailTick"))                            # once
    assert purchases(emu) == [rec("Purchase refunded", "Item: Pick an Event", "E-mails waiting: 2",
                                  "Price: $2500", "Charged: $2500, given back",
                                  "Reason: The loaded save is not the one they were bought in.")]


def test_a_damaged_mail_file_is_logged_at_the_next_frame(emu):
    # review: the damaged Event Mail file branch kept the file aside with no record
    emu.call(emu.dll_export("T_MailDamaged"), (1,))
    assert records(emu) == []
    emu.call(emu.dll_export("T_MailTick"))
    emu.call(emu.dll_export("T_MailTick"))
    assert len(records(emu)) == 1
    kind, _, lines = records(emu)[0]
    assert kind == "Pick an Event" and lines.startswith("Item: Pick an Event\nReason: The file of picked e-mails")
    assert "kept aside (renamed, never deleted)" in lines and "nothing was given back" in lines


def test_a_more_events_pick_nobody_can_take_is_refused_and_logged(emu):
    emu.call(emu.dll_export("T_MorePicked"), (0,))                    # nobody at home
    assert money(emu) == 10000
    assert emu.boxes == [NOTHING_CHARGED]                             # nothing was taken, so nothing "given back"
    got = purchases(emu)
    assert len(got) == 1 and got[0][0] == "Purchase refused"
    lines = got[0][2].splitlines()
    assert lines[0] == "Item: Pick an Event" and lines[1].startswith("Event: ")
    assert lines[2:] == ["Price: $2000", "Charged: nothing", "Reason: It could not happen now."]


# ---- Roll the Dice
def test_roll_the_dice_no_and_too_poor_are_logged(emu):
    dice = emu.call(emu.dll_export("T_Ids"), (2,))
    emu.answers = [IDNO]
    emu.call(emu.dll_export("T_Upgrades"), (dice,))
    set_money(emu, 100)
    emu.call(emu.dll_export("T_Upgrades"), (dice,))
    assert money(emu) == 100 and emu.r32(emu.call(emu.dll_export("T_RollAddr"))) & 0xFF == 0
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Roll the Dice", "Price: $2000", "Charged: nothing",
            "How: No on the price question"),
        rec("Purchase refused", "Item: Roll the Dice", "Price: $2000", "Charged: nothing",
            "How: not enough money ($100)")]


def test_roll_the_dice_with_no_event_to_happen_is_given_back_and_logged(emu):
    roll = emu.call(emu.dll_export("T_RollAddr"))
    emu.on_dialog = lambda emu: emu.write(roll, b"\x01")             # Roll the Dice bought in the Upgrades menu
    emu.fired = 0
    emu.call(emu.dll_export("T_Store"))
    assert money(emu) == 10000
    assert purchases(emu) == [rec("Purchase refunded", "Item: Roll the Dice", "Price: $2000",
                                  "Charged: $2000, given back", "How: no Popup Event could happen now")]


# ---- Custom Events
def custom_open(e, risky=False):
    e.call(e.dll_export("T_CeFake"), (int(risky),))
    e.rows = [["The Test Event", 0]]
    e.sel = 0


def test_closing_custom_events_charges_nothing_and_is_logged(emu):
    custom_open(emu)
    emu.call(emu.dll_export("T_Custom"), (WM_COMMAND, IDCANCEL))
    emu.call(emu.dll_export("T_Custom"), (WM_CLOSE, 0))
    assert money(emu) == 10000 and emu.call(emu.dll_export("T_CustomPending")) == 0
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Custom Events", "Price: $2000", "Charged: nothing", "How: Cancel (or Esc)"),
        rec("Purchase cancelled", "Item: Custom Events", "Price: $2000", "Charged: nothing", "How: the window's X")]


def test_custom_event_no_risk_cancel_and_too_poor_are_logged(emu):
    play = emu.call(emu.dll_export("T_Ids"), (1,))
    custom_open(emu, risky=True)
    emu.answers = [IDNO]                                              # the price question
    emu.call(emu.dll_export("T_Custom"), (WM_COMMAND, play))
    emu.answers = [IDYES, IDCANCEL]                                   # then Cancel on the risk question
    emu.call(emu.dll_export("T_Custom"), (WM_COMMAND, play))
    set_money(emu, 10)
    emu.call(emu.dll_export("T_Custom"), (WM_COMMAND, play))
    assert money(emu) == 10 and emu.call(emu.dll_export("T_CustomPending")) == 0
    event = "Event: The Test Event"
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Custom Events", event, "Price: $2000", "Charged: nothing",
            "How: No on the price question"),
        rec("Purchase cancelled", "Item: Custom Events", event, "Price: $2000", "Charged: nothing",
            "How: Cancel on the at-your-own-risk question"),
        rec("Purchase refused", "Item: Custom Events", event, "Price: $2000", "Charged: nothing",
            "How: not enough money ($10)")]


def test_a_custom_event_that_cannot_be_shown_is_logged(emu):
    custom_open(emu)
    emu.call(emu.dll_export("T_PlayCustom"), (0,))                    # no scene: refused before any charge
    assert money(emu) == 10000
    assert emu.boxes == [NOTHING_CHARGED]                             # never "your $2000 was given back"
    emu.call(emu.dll_export("T_PlayCustom"), (0x5000,))               # charged, then the popup could not be built
    assert money(emu) == 10000
    assert emu.boxes[1] == GIVEN_BACK
    event = "Event: The Test Event"
    assert purchases(emu) == [
        rec("Purchase refused", "Item: Custom Events", event, "Price: $2000", "Charged: nothing",
            "How: its popup could not be shown"),
        rec("Purchase refunded", "Item: Custom Events", event, "Price: $2000", "Charged: $2000, given back",
            "How: its popup could not be shown")]


# ---- Choose Time Skip Amount
def test_time_skip_cancel_no_and_too_poor_are_logged(emu):
    home(emu)
    price = emu.call(emu.dll_export("T_SkipPrice"))
    assert price > 0
    emu.dialog_answer = 0                                             # Cancel, Esc or the X on the years box
    emu.call(emu.dll_export("T_TimeSkip"))
    emu.dialog_answer = 6
    emu.answers = [IDNO]                                              # No on the price question
    emu.call(emu.dll_export("T_TimeSkip"))
    set_money(emu, price - 1)
    emu.call(emu.dll_export("T_TimeSkip"))
    assert money(emu) == price - 1 and emu.call(emu.dll_export("T_SkipActive")) == 0
    p = f"Price: ${price}"
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Choose Time Skip Amount", p, "Charged: nothing",
            "How: Cancel, Esc or the window's X"),
        rec("Purchase cancelled", "Item: Choose Time Skip Amount", "Years: 6", p, "Charged: nothing",
            "How: No on the price question"),
        rec("Purchase refused", "Item: Choose Time Skip Amount", "Years: 6", p, "Charged: nothing",
            f"How: not enough money (${price - 1})")]


def test_without_the_log_nothing_is_written_and_nothing_breaks(emu):
    emu.call(emu.dll_export("T_Logs"), (0,))
    pick_open(emu)
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, IDCANCEL))
    emu.call(emu.dll_export("T_FirePicked"), (ALLERGY,))
    assert records(emu) == [] and money(emu) == 10000
