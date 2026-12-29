"""Every paid story purchase is in the Family History log, the ones that do not happen too (the owner, 2026-12-06:
"everything is important and must be logged"; the VV-to-VF porting audit, 2026-12-10).

The Virtual Villagers patcher logs only a delivered island event. Virtual Families 1 logged the delivered Pick an Event,
Roll the Dice, Custom Event and Time Skip, but nothing when the player called a purchase off, nothing when one was
refused before anything was charged, and nothing when one was bought and then could not happen (its money given
back). Each of those now writes one record (vf1logs.dll's VF1Logs_Record, the "Label: value" lines every vf1fun
record has):

  Purchase cancelled   Cancel (or Esc), the window's X, Cancel on the price question or on the risk question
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
NOTHING_CHARGED = "That event can't happen right now, so nothing happened. No money has been deducted."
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
static void __cdecl TCheat(int who, const wchar_t *, const wchar_t *detail) { TRecord(L"Cheat", who, detail); }
// the C runtime's own start sets this in the game (%s is a wide string there); the emulator does not run it
extern "C" __declspec(dllexport) void __cdecl T_Crt() {
    *__local_stdio_printf_options() |= _CRT_INTERNAL_PRINTF_LEGACY_WIDE_SPECIFIERS;
}
extern "C" __declspec(dllexport) void __cdecl T_Logs(int on) {
    LogsEvent = on ? &TEvent : 0;
    LogsRecord = on ? &TRecord : 0;
    LogsCheat = on ? &TCheat : 0;
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Log() { return gTLog; }
extern "C" __declspec(dllexport) int __cdecl T_Ids(int which) {
    return which == 0 ? IDOK : which == 1 ? ID_CE_PLAY : which == 2 ? ID_UP_DICE : which == 3 ? ID_UP_PICK :
           which == 4 ? ID_SU_BUY : 0;
}
extern "C" __declspec(dllexport) void __cdecl T_Special(unsigned id) { PurchasesProc((HWND)0x77, WM_COMMAND, id, 0); }
extern "C" __declspec(dllexport) int __cdecl T_HealthPlan() { return gVillage.healthPlan; }
// the Money and Food Doublers: owned, their calls (sites: 0 the first salary call's target), a salary and a food source
extern "C" __declspec(dllexport) int __cdecl T_Doublers() { return gVillage.moneyDoubler + 2 * gVillage.foodDoubler; }
extern "C" __declspec(dllexport) unsigned __cdecl T_DoublerSite(int i) {
    static const unsigned sites[] = { 0x48BDD4, 0x48F657, 0x446E70, 0x419C8A };
    return sites[i] + 5 + *(const int *)(sites[i] + 1);
}
extern "C" __declspec(dllexport) unsigned __cdecl T_DoublerHook(int food) {
    return food ? (unsigned)&SliderFoodSource : (unsigned)&SliderSalaryPay;
}
extern "C" __declspec(dllexport) void __cdecl T_Pay(int dollars) { SliderSalaryPay(Money, 0, (float)dollars, true); }
extern "C" __declspec(dllexport) void __cdecl T_FoodSource(int food) { SliderFoodSource(Food, 0, food); }
extern "C" __declspec(dllexport) int __cdecl T_FoodNow() { return *Food; }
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
extern "C" __declspec(dllexport) void __cdecl T_AfterLoadReset() { EventMailAfterLoad(0, 0); }
extern "C" __declspec(dllexport) void __cdecl T_MailDamaged(int keptAside) {
    gMailLater.keptAside = keptAside != 0; gMailLaterWaiting = true; }
extern "C" __declspec(dllexport) int __cdecl T_Take(const unsigned char *file, unsigned n, unsigned sumLo,
                                                    unsigned sumHi, unsigned size) {
    gMailOn = true;
    gMailCount = 0;
    gMailNatural = false;
    EvMailTake(file, n, ((unsigned long long)sumHi << 32) | sumLo, size,
               "C:\\Saves\\Data\\Event Mail\\Save 1.dat", 1);
    return gMailCount;
}
extern "C" __declspec(dllexport) unsigned __cdecl T_Mail(int i, int field) {
    return field == 0 ? gMail[i].kind : field == 1 ? gMail[i].index : gMail[i].cost;
}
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
extern "C" __declspec(dllexport) int __cdecl T_Custom() { return ShowCustomEvents((HWND)0x77) ? 1 : 0; }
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
    # The isolation-aware dialog wrapper (winbase.inl) asks QueryActCtxW for this DLL's activation context: it answers
    # NULL in its buffer, so the same path (GetModuleHandleExW, GetModuleFileNameW, CreateActCtxW) is taken every
    # run, not whichever one the stack's leftovers chose (tests/test_patch_text_sentinel.py).
    def query_act_ctx(emu):                                   # (flags, actctx, subinstance, class, buffer, size, &n)
        if emu.arg(4) and emu.arg(5) >= 8:
            emu.write(emu.arg(4), b"\0" * 8)
        return 1, 28
    e.dyn_procs["QueryActCtxW"] = query_act_ctx
    e.dyn_procs["FindActCtxSectionStringW"] = lambda emu: (0, 20)

    def module_handle_ex(emu):
        emu.w32(emu.arg(2), 0x30000000)
        return 1, 12
    e.dyn_procs["GetModuleHandleExW"] = module_handle_ex

    def protect(emu):                                         # VirtualProtect(address, size, new, &old)
        emu.w32(emu.arg(3), 0x20)
        return 1, 16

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
        "VirtualProtect": protect,                                      # a Special Upgrade's code patch (Lucky Rock)
        "ShowWindow": lambda emu: (1, 8),                               # a Doubler's picture and checkmark
        "LoadImageW": lambda emu: (0x5000 + emu.arg(1), 24),
        "SendDlgItemMessageW": lambda emu: (0, 20),                     # STM_SETICON (DuSetIcon)
        "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
        "FlushInstructionCache": lambda emu: (1, 12),
    })
    e.call(e.dll_export("T_Crt"))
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
    assert emu.boxes == ["Do you want to buy Pick an Event (An Event) for $2000?\r\n\r\nPress OK to confirm, or Cancel."]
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
    assert emu.boxes == ["Do you want to buy Pick an Event (An Event) for $2000?\r\n\r\nPress OK to confirm, or Cancel.",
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
    _mail_seams(emu)
    emu.call(emu.dll_export("T_Unmatched"), (2000, 500))
    assert money(emu) == 10000 and purchases(emu) == []               # nothing during a load: at the next frame
    emu.call(emu.dll_export("T_MailTick"))
    emu.call(emu.dll_export("T_MailTick"))                            # once
    assert money(emu) == 12500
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


# ---- Roll the Dice (the Virtual Villagers patcher's one question, "Not enough money." and "X completed.")
DICE_QUESTION = "Do you want to buy Roll the Dice for $2,000?\r\nPress OK to confirm, or Cancel."


def test_roll_the_dice_cancel_and_too_poor_are_logged(emu):
    dice = emu.call(emu.dll_export("T_Ids"), (2,))
    emu.answers = [IDCANCEL]
    emu.call(emu.dll_export("T_Upgrades"), (dice,))
    set_money(emu, 100)
    emu.answers = [IDOK]
    emu.call(emu.dll_export("T_Upgrades"), (dice,))
    assert money(emu) == 100 and emu.r32(emu.call(emu.dll_export("T_RollAddr"))) & 0xFF == 0
    assert emu.boxes == [DICE_QUESTION, DICE_QUESTION, "Not enough money."]
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Roll the Dice", "Price: $2000", "Charged: nothing",
            "How: Cancel on the price question"),
        rec("Purchase refused", "Item: Roll the Dice", "Price: $2000", "Charged: nothing",
            "How: not enough money ($100)")]


def test_roll_the_dice_ok_says_completed_and_rolls_once_the_menu_closes(emu):
    emu.answers = [IDOK, IDOK]
    emu.call(emu.dll_export("T_Upgrades"), (emu.call(emu.dll_export("T_Ids"), (2,)),))
    assert emu.boxes == [DICE_QUESTION, "Roll the Dice completed."]
    assert emu.r32(emu.call(emu.dll_export("T_RollAddr"))) & 0xFF == 1
    assert money(emu) == 10000 and purchases(emu) == []                # charged when the store rolls it


# ---- Special Upgrades (the same question and answers)
HEALTH_PLAN = 2                                                       # kPurchases[2]: $10,000
HEALTH_QUESTION = "Do you want to buy Health Plan for $10,000?\r\nPress OK to confirm, or Cancel."


def test_special_upgrades_ask_vvs_question_and_log_cancel_and_too_poor(emu):
    buy = emu.call(emu.dll_export("T_Ids"), (4,))
    emu.sel = HEALTH_PLAN
    emu.answers = [IDCANCEL]
    emu.call(emu.dll_export("T_Special"), (buy,))
    set_money(emu, 5000)
    emu.answers = [IDOK]
    emu.call(emu.dll_export("T_Special"), (buy,))
    assert money(emu) == 5000 and emu.call(emu.dll_export("T_HealthPlan")) == 0
    assert emu.boxes == [HEALTH_QUESTION, HEALTH_QUESTION, "Not enough money."]
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Health Plan", "Price: $10000", "Charged: nothing",
            "How: Cancel on the price question"),
        rec("Purchase refused", "Item: Health Plan", "Price: $10000", "Charged: nothing",
            "How: not enough money ($5000)")]


def test_special_upgrades_ok_charges_once_and_says_completed(emu):
    emu.sel = HEALTH_PLAN
    emu.answers = [IDOK, IDOK]
    emu.call(emu.dll_export("T_Special"), (emu.call(emu.dll_export("T_Ids"), (4,)),))
    assert emu.boxes == [HEALTH_QUESTION, "Health Plan completed."]
    assert money(emu) == 0 and emu.call(emu.dll_export("T_HealthPlan")) == 1
    assert purchases(emu) == []


# ---- the Money and Food Doublers (the owner, 2026-12-13: VV's Tech and Food Point Doublers, $500,000 each)
MONEY_DOUBLER, FOOD_DOUBLER = 6, 7                                    # kPurchases[6], [7]
MONEY_DOUBLER_QUESTION = "Do you want to buy Money Doubler for $500,000?\r\nPress OK to confirm, or Cancel."
SALARY_SITES, FOOD_SITES = (0x48BDD4, 0x48F657), (0x446E70, 0x419C8A)
MONEY_ADJUST, FOOD_ADJUST = 0x422740, 0x4221B0


def cheats(e):
    """The Special Upgrades' records (LogCheat: "Cheat|-1|..."), as their lines."""
    text = e.wstr(e.call(e.dll_export("T_Log")))
    return [part.split("|", 2)[2] for part in text.split("#") if part.startswith("Cheat|")]


def test_the_doubler_sites_hold_the_vanilla_calls_until_one_is_owned(emu):
    """The four calls the Doublers use, read from the vanilla game in the emulator: each its vanilla call (E8/E9 rel32
    to CMoney::Adjust / CFoodStore::Adjust), untouched until a Doubler is owned (the sliders are at 1x here)."""
    for i in range(4):
        assert emu.call(emu.dll_export("T_DoublerSite"), (i,)) == (MONEY_ADJUST if i < 2 else FOOD_ADJUST)
    for site, opcode in zip(SALARY_SITES + FOOD_SITES, (0xE8, 0xE8, 0xE8, 0xE9)):
        assert emu.read(site, 1)[0] == opcode


def test_money_doubler_too_poor_then_bought_doubles_a_salary_only(emu):
    buy = emu.call(emu.dll_export("T_Ids"), (4,))
    emu.sel = MONEY_DOUBLER
    emu.answers = [IDOK]
    emu.call(emu.dll_export("T_Special"), (buy,))                     # $10,000: not enough
    assert emu.boxes == [MONEY_DOUBLER_QUESTION, "Not enough money."]
    assert purchases(emu) == [rec("Purchase refused", "Item: Money Doubler", "Price: $500000", "Charged: nothing",
                                  "How: not enough money ($10000)")]
    set_money(emu, 600000)
    emu.boxes, emu.answers = [], [IDOK, IDOK]
    emu.call(emu.dll_export("T_Special"), (buy,))
    assert emu.boxes == [MONEY_DOUBLER_QUESTION, "Money Doubler completed."]
    assert money(emu) == 100000 and emu.call(emu.dll_export("T_Doublers")) == 1
    assert cheats(emu)[-1] == "Bought: Money Doubler for $500000\nMoney: $600000 -> $100000\nMoney Doubler: off -> on\n"
    # owned: the four calls go to the hooks (each doubles only while its own Doubler is owned)
    pay, food = (emu.call(emu.dll_export("T_DoublerHook"), (k,)) for k in (0, 1))
    assert [emu.call(emu.dll_export("T_DoublerSite"), (i,)) for i in range(4)] == [pay, pay, food, food]
    before = emu.call(emu.dll_export("T_FoodNow"))
    emu.call(emu.dll_export("T_FoodSource"), (150,))
    assert emu.call(emu.dll_export("T_FoodNow")) == before + 150      # the Food Doubler is not owned
    emu.call(emu.dll_export("T_Pay"), (250,))
    assert money(emu) == 100500                                       # a salary of $250, doubled
    emu.call(emu.dll_export("T_Pay"), (-40,))
    assert money(emu) == 100460                                       # a loss is never doubled


def test_an_owned_doubler_is_asked_about_then_removed_unpaid_and_logged(emu):
    """Remove asks first, as every upgrade's removal (the owner, Q50); No keeps it."""
    question = "Remove Food Doubler? It is not refunded, and you can buy it again later."
    set_money(emu, 1000000)
    buy = emu.call(emu.dll_export("T_Ids"), (4,))
    emu.sel = FOOD_DOUBLER
    emu.answers = [IDOK, IDOK]
    emu.call(emu.dll_export("T_Special"), (buy,))
    assert money(emu) == 500000 and emu.call(emu.dll_export("T_Doublers")) == 2
    before = emu.call(emu.dll_export("T_FoodNow"))
    emu.call(emu.dll_export("T_FoodSource"), (150,))
    assert emu.call(emu.dll_export("T_FoodNow")) == before + 300      # a grocery bag's 150, doubled
    emu.boxes, emu.answers = [], [IDNO]
    emu.call(emu.dll_export("T_Special"), (buy,))
    assert emu.boxes == [question] and emu.call(emu.dll_export("T_Doublers")) == 2
    emu.boxes, emu.answers = [], [IDYES, IDOK]
    emu.call(emu.dll_export("T_Special"), (buy,))                     # Yes: gone, nothing paid back
    assert emu.boxes == [question, "Food Doubler was removed. No refund was issued."]
    assert money(emu) == 500000 and emu.call(emu.dll_export("T_Doublers")) == 0
    assert cheats(emu)[-1] == "Removed: Food Doubler\nFood Doubler: on -> off\n"
    emu.call(emu.dll_export("T_FoodSource"), (150,))
    assert emu.call(emu.dll_export("T_FoodNow")) == before + 450      # removed: the game's own 150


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


RISK_TITLE = "Custom Event: do at your own risk"
PRICE_QUESTION = "Do you want to buy Custom Event for $2000?\r\nPress OK to confirm, or Cancel."


def test_closing_custom_event_charges_nothing_and_is_logged(emu):
    """Cancel, Esc or the X in the Custom Event window (DialogBoxIndirectParamW returns 0): nothing bought, logged."""
    custom_open(emu)
    emu.dialog_answer = 0
    assert emu.call(emu.dll_export("T_Custom")) == 0
    assert money(emu) == 10000 and emu.call(emu.dll_export("T_CustomPending")) == 0
    assert emu.boxes == []
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Custom Events", "Price: $2000", "Charged: nothing",
            "How: The player pressed Cancel, Esc or the window's X.")]


def test_custom_event_money_first_then_risk_then_price_each_logged(emu):
    """The area 1 spec's order: a family that cannot pay is told before the window opens (it never opens); then the
    risky question (OK / Cancel, Cancel the default, topmost) before the price question (OK / Cancel)."""
    custom_open(emu, risky=True)
    opened = []
    emu.on_dialog = lambda emu: opened.append(1)
    emu.dialog_answer = 1                                             # Queue event: the event in place 0
    set_money(emu, 10)
    assert emu.call(emu.dll_export("T_Custom")) == 0
    assert opened == [] and emu.boxes == ["This costs $2000, and your family has $10."]
    set_money(emu, 10000)
    emu.boxes = []
    emu.answers = [IDCANCEL]                                          # Cancel on the risky question
    assert emu.call(emu.dll_export("T_Custom")) == 0
    assert len(opened) == 1 and len(emu.boxes) == 1
    assert emu.boxes[0].endswith("\r\n\r\nRecommended to make a backup of the save. May cause issues with gameplay. "
                                 "Continue at your own risk!")
    emu.boxes = []
    emu.answers = [IDOK, IDCANCEL]                                    # OK on the risk, Cancel on the price
    assert emu.call(emu.dll_export("T_Custom")) == 0
    assert emu.boxes[1] == PRICE_QUESTION
    assert money(emu) == 10000 and emu.call(emu.dll_export("T_CustomPending")) == 0
    event = "Event: The Test Event"
    assert purchases(emu) == [
        rec("Purchase refused", "Item: Custom Events", "Price: $2000", "Charged: nothing",
            "How: The family has only $10."),
        rec("Purchase cancelled", "Item: Custom Events", event, "Price: $2000", "Charged: nothing",
            "How: The player pressed Cancel on the at-your-own-risk question."),
        rec("Purchase cancelled", "Item: Custom Events", event, "Price: $2000", "Charged: nothing",
            "How: The player pressed Cancel on the price question.")]
    emu.boxes = []
    emu.answers = [IDOK, IDOK]                                        # bought: it waits for the menu to close
    assert emu.call(emu.dll_export("T_Custom")) == 1
    assert emu.call(emu.dll_export("T_CustomPending")) == 1 and money(emu) == 10000   # charged when it pops up
    assert len(purchases(emu)) == 3


def test_a_safe_custom_event_asks_only_the_price(emu):
    custom_open(emu)
    emu.dialog_answer = 1
    emu.answers = [IDOK]
    assert emu.call(emu.dll_export("T_Custom")) == 1
    assert emu.boxes == [PRICE_QUESTION, "Your custom event is on its way."] and purchases(emu) == []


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
            "How: Its popup could not be shown."),
        rec("Purchase refunded", "Item: Custom Events", event, "Price: $2000", "Charged: $2000, given back",
            "How: Its popup could not be shown.")]


# ---- Choose Time Skip Amount
def test_time_skip_cancel_no_and_too_poor_are_logged(emu):
    home(emu)
    price = emu.call(emu.dll_export("T_SkipPrice"))
    assert price > 0
    emu.dialog_answer = 0                                             # Cancel, Esc or the X on the years box
    emu.call(emu.dll_export("T_TimeSkip"))
    emu.dialog_answer = 6
    emu.answers = [IDCANCEL]                                          # Cancel on the price question (OK / Cancel)
    emu.call(emu.dll_export("T_TimeSkip"))
    set_money(emu, price - 1)
    emu.answers = [IDOK]                                              # OK: then the money is checked
    emu.call(emu.dll_export("T_TimeSkip"))
    assert money(emu) == price - 1 and emu.call(emu.dll_export("T_SkipActive")) == 0
    assert emu.boxes[-1] == f"This costs ${price}, and your family has ${price - 1}."
    p = f"Price: ${price}"
    assert purchases(emu) == [
        rec("Purchase cancelled", "Item: Choose Time Skip Amount", p, "Charged: nothing",
            "How: The player pressed Cancel, Esc or the window's X on the years box."),
        rec("Purchase cancelled", "Item: Choose Time Skip Amount", "Years: 6", p, "Charged: nothing",
            "How: The player pressed Cancel on the price question."),
        rec("Purchase refused", "Item: Choose Time Skip Amount", "Years: 6", p, "Charged: nothing",
            f"How: The family has only ${price - 1}.")]


def test_without_the_log_nothing_is_written_and_nothing_breaks(emu):
    emu.call(emu.dll_export("T_Logs"), (0,))
    pick_open(emu)
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, IDCANCEL))
    emu.call(emu.dll_export("T_FirePicked"), (ALLERGY,))
    assert records(emu) == [] and money(emu) == 10000


def _fnv(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def _mail_file(save_sum: int, items, save_size: int) -> bytes:
    """The Event Mail file event_mail.inc writes (EvMailEncode)."""
    body = b"VF1EMAIL" + struct.pack("<II", 1, 36 + 12 * len(items) + 8) + struct.pack("<Q", save_sum)
    body += struct.pack("<III", 0, len(items), save_size)
    for kind, index, cost in items:
        body += struct.pack("<iii", kind, index, cost)
    return body + struct.pack("<Q", _fnv(body))


def _mail_seams(emu):
    """The file calls EvMailTake makes and the game's mail queue: what was written, moved and pushed."""
    written = {}
    handles = {}

    def name(e, addr):
        return e.read(addr, 260).split(b"\0", 1)[0].decode()

    def create(e):
        handles[0x700] = name(e, e.arg(0))
        return 0x700, 28

    def write(e):
        written[handles[e.arg(0)]] = e.read(e.arg(1), e.arg(2))
        e.w32(e.arg(3), e.arg(2))
        return 1, 20

    moves = []

    def move(e):
        moves.append((name(e, e.arg(0)), name(e, e.arg(1))))
        return 1, 12
    pushes = []

    def push(e):                                                       # theGameState: a mail onto the computer
        pushes.append(e.arg(0))
        return 0, 4
    emu.seam(0x424500, push)
    emu.seam(0x424030, lambda e: (0, 4))                                        # none of the game's own waits
    emu.imports.update({
        "CreateDirectoryA": lambda e: (1, 8),
        "CreateFileA": create,
        "WriteFile": write,
        "FlushFileBuffers": lambda e: (1, 4),
        "CloseHandle": lambda e: (1, 4),
        "MoveFileExA": move,
        "DeleteFileA": lambda e: (1, 4),
    })
    return written, moves, pushes


def test_one_unknown_waiting_email_is_given_back_and_the_rest_kept(emu):
    """An Event Mail file with one entry this build does not know (an event number past the list, as after a change
    to the event list) used to be refused whole and moved aside, so every waiting paid e-mail in that save was lost
    with no money back. Now only that entry is given back and logged; the good ones stay on the computer, and the
    next save writes the file without the bad one (so it is never given back twice)."""
    written, moves, pushes = _mail_seams(emu)
    save_sum, save_size = 0x1122334455667788, 4321
    good = [(1, ALLERGY, 2000), (1, 38, 1500)]
    data = _mail_file(save_sum, [good[0], (1, 999, 700), good[1]], save_size)
    buf = emu.alloc(len(data))
    emu.write(buf, data)
    kept = emu.call(emu.dll_export("T_Take"), (buf, len(data), save_sum & 0xFFFFFFFF, save_sum >> 32, save_size))
    assert kept == 2                                                   # the good ones stay, in their order
    got = [tuple(emu.call(emu.dll_export("T_Mail"), (i, f)) for f in range(3)) for i in range(2)]
    assert got == good
    assert money(emu) == 10000 and purchases(emu) == [] and moves == []   # nothing at the load itself (the game loads
    emu.call(emu.dll_export("T_MailTick"))                             # every slot at startup): at the next frame,
    emu.call(emu.dll_export("T_MailTick"))                             # once
    assert money(emu) == 10700                                         # only the bad one's $700 is given back
    assert purchases(emu) == [rec("Purchase refunded", "Item: Pick an Event", "Unknown e-mail: kind 1, event 999",
                                  "Price: $700", "Charged: $700, given back",
                                  "Reason: Its event is not in this patcher's event list.")]
    assert len(emu.boxes) == 1 and "$700 was given back" in emu.boxes[0]   # the player is told
    assert moves == [] and written == {}                               # the file: at the next save (test_time_skip.py)
    assert pushes                                                      # the good ones wait on the computer again


def test_several_unknown_free_emails_are_each_logged_and_nothing_is_said_given_back(emu):
    """Every unknown entry gets its own record at the next frame (not only the last), a free pick says nothing was
    charged (never "$0 was given back"), and an override pick keeps its Override line."""
    written, moves, pushes = _mail_seams(emu)
    save_sum, save_size = 0x1122334455667788, 4321
    unknown_id = 0x10000 | ord("X") << 8 | 99                           # a More Events Id this build has not: X99
    data = _mail_file(save_sum, [(1, 999, 0), (1, ALLERGY, 2000), (2 | 0x100, 100000, 0), (2, unknown_id, 0)],
                      save_size)
    buf = emu.alloc(len(data))
    emu.write(buf, data)
    assert emu.call(emu.dll_export("T_Take"), (buf, len(data), save_sum & 0xFFFFFFFF, save_sum >> 32, save_size)) == 1
    assert purchases(emu) == [] and emu.boxes == []
    emu.call(emu.dll_export("T_MailTick"))
    emu.call(emu.dll_export("T_MailTick"))
    assert money(emu) == 10000                                         # nothing was charged, nothing given
    assert len(emu.boxes) == 1 and "Nothing was charged for them." in emu.boxes[0]
    assert "$0" not in emu.boxes[0] and "given back" not in emu.boxes[0]
    reason = "Reason: Its event is not in this patcher's event list."
    assert purchases(emu) == [
        rec("Purchase refunded", "Item: Pick an Event", "Unknown e-mail: kind 1, event 999",
            "Price: $0", "Charged: nothing", reason),
        rec("Purchase refunded", "Item: Pick an Event", "Unknown e-mail: kind 2, event 100000",
            "Price: $0", "Charged: nothing", "Override: on", reason),
        rec("Purchase refunded", "Item: Pick an Event", "Unknown e-mail: kind 2, event X99",       # as its letter and
            "Price: $0", "Charged: nothing", reason)]                                              # number (the FP review)


def test_a_later_load_drops_unknown_records_not_yet_written(emu):
    """Records a load brought belong to that family: a second load before the next frame drops them."""
    _mail_seams(emu)
    save_sum, save_size = 0x1122334455667788, 4321
    data = _mail_file(save_sum, [(1, 999, 700)], save_size)
    buf = emu.alloc(len(data))
    emu.write(buf, data)
    emu.call(emu.dll_export("T_Take"), (buf, len(data), save_sum & 0xFFFFFFFF, save_sum >> 32, save_size))
    emu.call(emu.dll_export("T_AfterLoadReset"))
    emu.call(emu.dll_export("T_MailTick"))
    assert purchases(emu) == [] and money(emu) == 10000 and emu.boxes == []


def test_a_mail_file_for_another_save_gives_back_unknown_entries_too(emu):
    """A file bound to another save gives back every entry, the unknown ones too (nothing paid is ever dropped)."""
    _mail_seams(emu)
    data = _mail_file(1, [(1, ALLERGY, 2000), (2, 100000, 300)], 10)
    buf = emu.alloc(len(data))
    emu.write(buf, data)
    assert emu.call(emu.dll_export("T_Take"), (buf, len(data), 2, 0, 10)) == 0
    assert money(emu) == 10000
    emu.call(emu.dll_export("T_MailTick"))
    assert money(emu) == 12300
