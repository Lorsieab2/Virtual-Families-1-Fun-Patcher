// vf1fun.dll -- the Virtual Families 1 Fun Patcher's companion.
//
// The patched executable calls VF1Fun_StoreCreated(scene) at the end of the
// store screen's constructor (see patcher/vf1_patcher.py). This adds an
// "Upgrades" button to that screen and takes over the screen's HandleMessage
// vtable slot so a click on it opens a Windows dialog. Every other message
// goes to the game's own handler unchanged.
//
// All game addresses come from data/vf1_verified.json, where each one is
// recorded with the disassembly that confirms it. VF1 has no ASLR, so they
// are fixed.

#define WIN32_LEAN_AND_MEAN
// Modern (comctl32 v6) controls in this DLL's dialogs, through the manifest
// the linker embeds as resource 2 (see native/build.bat).
#define ISOLATION_AWARE_ENABLED 1
#include <windows.h>
#include <commctrl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <intrin.h>
#include <shlobj.h>
// Both scroll bars, always shown, on every Windows dialog made here (the owner, 2026-12-12): the Virtual Villagers
// patcher's header, byte for byte (data/scroll_both_source.json). Each dialog calls scroll_both_attach at
// WM_INITDIALOG.
#include "../common/scroll_both.h"

#include "../common/save_folder.h"
// One folder per save: where each save's data file is read and written (outfits.inc, event_mail.inc, time_skip.inc).
#include "../common/save_route.h"
#include "text_names.inc"
#include "translate.inc"

// ---------------------------------------------------------------- game ABI
struct ldwPoint { int x, y; };

typedef void *(__cdecl *NewFn)(size_t);
typedef void *(__cdecl *GetManagerFn)();
typedef void *(__thiscall *GetImageGridFn)(void *graphics, int image);
typedef void *(__thiscall *ButtonCtorFn)(void *self, int id, void *grid, ldwPoint pos, void *scene, bool flag);
typedef void (__thiscall *ButtonSetTextFn)(void *self, const char *text, unsigned c1, unsigned c2, unsigned c3, void *font);
typedef void (__thiscall *ButtonSetPosFn)(void *self, int x, int y);
typedef int (__thiscall *ButtonGetWidthFn)(void *self);
typedef void (__thiscall *AddControlFn)(void *scene, void *control);
typedef const char *(__thiscall *GetStringFn)(void *strings, int id);
typedef void (__thiscall *MoneyAdjustFn)(void *money, float amount, bool earned);
typedef void (__thiscall *MoneySetFn)(void *money, float amount);
typedef bool (__thiscall *TrayAddItemFn)(void *tray, int item, int uses);
typedef int (__thiscall *GetUseCountFn)(void *inventory, int item);
typedef bool (__thiscall *HandleMessageFn)(void *scene, int message, int param);
typedef void (__thiscall *FoodAdjustFn)(void *food, int amount);
typedef void *(__cdecl *IslandEventsGetFn)();
typedef bool (__thiscall *FireEventFn)(void *events, void *scene);

static const NewFn GameNew = (NewFn)0x497B14;                       // operator new
static const GetManagerFn GraphicsGet = (GetManagerFn)0x44F7C0;     // theGraphicsManager::Get
static const GetManagerFn StringsGet = (GetManagerFn)0x450530;      // theStringManager::Get
static const GetImageGridFn GetImageGrid = (GetImageGridFn)0x44F5A0;
static const ButtonCtorFn ButtonCtor = (ButtonCtorFn)0x4019F0;
static const ButtonSetTextFn ButtonSetText = (ButtonSetTextFn)0x4015D0;
static const ButtonSetPosFn ButtonSetPos = (ButtonSetPosFn)0x401430;
static const ButtonGetWidthFn ButtonGetWidth = (ButtonGetWidthFn)0x401440;
static const AddControlFn AddControl = (AddControlFn)0x40C4B0;
static const GetStringFn GetString = (GetStringFn)0x44FD90;
static const MoneyAdjustFn MoneyAdjust = (MoneyAdjustFn)0x422740;
static const MoneySetFn MoneySet = (MoneySetFn)0x422640;              // CMoney::Set: money = amount
static const TrayAddItemFn TrayAddItem = (TrayAddItemFn)0x4973E0;
static const GetUseCountFn GetUseCount = (GetUseCountFn)0x4968E0;
static const FoodAdjustFn FoodAdjust = (FoodAdjustFn)0x4221B0;  // adds; clamps at 0 when lowering
static int *const Food = (int *)0x50C550;
static const IslandEventsGetFn IslandEventsGet = (IslandEventsGetFn)0x41B170;
static const FireEventFn FireEvent = (FireEventFn)0x41B360;  // Random Event over a scene

static void *const Money = (void *)0x50C60C;         // +0: float money
static void *const ToolTray = (void *)0x8958E8;
static void *const Inventory = (void *)0x8957A0;
static unsigned *const ButtonTextColour = (unsigned *)0x4F1740;
// THE BANK INTEREST RATE.
// The game pays interest in CMoney's lazy interest routine (0x422830:
// money * 0.1 * whole game days, earned=true) and shows the projection
// (0x422810) and the bank dialog (0x415A7E) from the same double 0.1 at
// 0x4B4520; the dialog's "%" label loads the float 10.0 at 0x4B4528.
// NEITHER CONSTANT MAY BE WRITTEN: both are shared. 0x4B4528 is also an hour
// threshold in the day/night code (CNight, 0x491727 and 0x491773); v0.1.0 and
// v0.1.1 wrote it, which shifted day and night and never changed the interest
// actually paid. Instead the four instructions' memory operands are pointed at
// this DLL's own copies, which the cheat changes. With no rate set they hold
// the stock values, so the game behaves exactly as stock.
static double gInterestFraction = 0.1;   // replaces [0x4B4520] at three sites
static float gInterestPercent = 10.0f;   // replaces [0x4B4528] at the label
struct OperandSite { unsigned address; unsigned expected; void *replacement; };
static const OperandSite InterestSites[] = {
    { 0x422815, 0x4B4520, &gInterestFraction },  // projection: fmul qword [0x4B4520]
    { 0x422869, 0x4B4520, &gInterestFraction },  // payment: fmul qword [0x4B4520]
    { 0x415A80, 0x4B4520, &gInterestFraction },  // bank dialog: fld qword [0x4B4520]
    { 0x415887, 0x4B4528, &gInterestPercent },   // bank "%" label: fld dword [0x4B4528]
};

static void RedirectInterestOperands() {
    for (const OperandSite &s : InterestSites) {
        unsigned *operand = (unsigned *)s.address;
        if (*operand == (unsigned)s.replacement)
            continue;
        if (*operand != s.expected)
            return;  // not the bytes we verified: leave the game as it is
    }
    for (const OperandSite &s : InterestSites) {
        unsigned *operand = (unsigned *)s.address;
        DWORD old;
        if (VirtualProtect(operand, 4, PAGE_EXECUTE_READWRITE, &old)) {
            *operand = (unsigned)s.replacement;
            VirtualProtect(operand, 4, old, &old);
            FlushInstructionCache(GetCurrentProcess(), operand, 4);
        }
    }
}
static const unsigned char *const ItemTable = (const unsigned char *)0x4FE190;  // 32-byte records, item 1 at +0x20

static unsigned *const StoreVtable = (unsigned *)0x4B7220;
static const int StoreHandleMessageSlot = 3;
static const int DoneButtonImage = 0x26;
static const int DoneButtonX = 10, DoneButtonY = 0x236;
static const int UpgradesButtonId = 0x5646;  // 'VF', not used by the store
static const int MessageButtonClicked = 8;

static HandleMessageFn OriginalHandleMessage;
static HINSTANCE Module;

// ---------------------------------------------------------------- items
struct ItemRecord { int id, unknown1, unknown2, price, shortDesc, longDesc, flag, upgrade; };

static const ItemRecord *Item(int id) {
    return (const ItemRecord *)(ItemTable + id * 32);
}

static float CurrentMoney() { return *(float *)Money; }

// ---------------------------------------------------------------- dialogs
// Dialog templates are built in memory so the DLL needs no resource script.
// The template counts its own controls: DLGTEMPLATE.cdit is the number of Item() calls, never a number written by
// hand. (A hand-written count once said 29 for the Family page's 31 controls, so Windows created only the first 29
// and the page had no Evict Family and no Close button.) A control that would not fit the buffer is left out and
// counted in `dropped`, which tests/test_vf1fun_dialogs.py requires to be 0 for every dialog.
// The title and every control's text are translated here (translate.inc; TR_N marks them at the call). The buffer
// holds a page whose every text is as long as a translation may make it (tools/vf1_patch_text.wide_room, at most
// 600 bytes each); tests/test_patch_text_coverage.py checks that.
class Template {
    WORD buf[32768];
    int n;
    int dropped;
    void Str(const wchar_t *s) { do buf[n++] = *s; while (*s++); }
    static int Words(const wchar_t *s) { int k = 1; while (*s++) ++k; return k; }
public:
    DLGTEMPLATE *Begin(const wchar_t *title, int w, int h) {
        title = Tr(title);
        n = 0;
        dropped = 0;
        DLGTEMPLATE *t = (DLGTEMPLATE *)buf;
        t->style = DS_MODALFRAME | DS_CENTER | DS_SETFONT | WS_POPUP | WS_CAPTION | WS_SYSMENU;
        t->dwExtendedStyle = 0;
        t->cdit = 0;
        t->x = 0; t->y = 0; t->cx = (short)w; t->cy = (short)h;
        n = sizeof(DLGTEMPLATE) / 2;
        buf[n++] = 0; buf[n++] = 0;  // no menu, default class
        Str(title);
        buf[n++] = 9;                // point size
        Str(L"Segoe UI");
        return t;
    }
    void Item(WORD cls, DWORD style, int x, int y, int w, int h, int id, const wchar_t *text) {
        text = Tr(text);
        // the most this control takes: alignment, the item, its class, its text and its creation-data word
        int need = 1 + (int)(sizeof(DLGITEMTEMPLATE) / 2) + 2 + Words(text) + 1;
        if (n + need > (int)(sizeof buf / sizeof buf[0])) { ++dropped; return; }
        ++((DLGTEMPLATE *)buf)->cdit;
        // DLGITEMTEMPLATE must be DWORD aligned (n counts WORDs).
        if (n % 2) buf[n++] = 0;
        DLGITEMTEMPLATE *it = (DLGITEMTEMPLATE *)(buf + n);
        it->style = style | WS_CHILD | WS_VISIBLE;
        it->dwExtendedStyle = 0;
        it->x = (short)x; it->y = (short)y; it->cx = (short)w; it->cy = (short)h;
        it->id = (WORD)id;
        n += sizeof(DLGITEMTEMPLATE) / 2;
        buf[n++] = 0xFFFF; buf[n++] = cls;
        Str(text);
        buf[n++] = 0;  // no creation data
    }
    DLGTEMPLATE *Get() { return (DLGTEMPLATE *)buf; }
    int Size() const { return n; }          // in WORDs
    int Dropped() const { return dropped; }
};

enum { BUTTON = 0x80, EDIT = 0x81, STATIC = 0x82, LISTBOX = 0x83, COMBOBOX = 0x85 };

// Names can be in any script. With the dialogs' Segoe UI, its font links and Windows' own fallback, EDIT, LISTBOX
// and STATIC controls show Cuneiform (U+12000-U+1254F) as empty boxes. Segoe UI Historic (in Windows since 10) has
// Latin letters plus the historic scripts, and the same fallback still fills in every other script (CJK, emoji,
// Thai, Ethiopic...). So every control that shows a name -- the Name box, the name lists and the family line --
// uses Segoe UI Historic at the dialog font's own size; tests/test_vf1fun_dialogs.py draws each script both ways.
// The controls stay plain EDIT / LISTBOX / STATIC controls, so typing, Ctrl+C / Ctrl+V / Ctrl+X, EM_LIMITTEXT and
// the stored text are unchanged. Without that font the controls keep the dialog font.
static int CALLBACK FoundFont(const LOGFONTW *, const TEXTMETRICW *, DWORD, LPARAM found) {
    *(bool *)found = true;
    return 0;
}
static HFONT NameFont(HWND dlg) {
    static const wchar_t kFace[] = L"Segoe UI Historic";
    static struct { LONG height; HFONT font; } made[8];  // one per dialog font size (it changes only with the DPI)
    static int count, installed = -1;
    if (installed < 0) {
        LOGFONTW want = {};
        want.lfCharSet = DEFAULT_CHARSET;
        wcscpy_s(want.lfFaceName, kFace);
        bool found = false;
        HDC dc = GetDC(0);
        EnumFontFamiliesExW(dc, &want, FoundFont, (LPARAM)&found, 0);
        ReleaseDC(0, dc);
        installed = found;
    }
    HFONT base = (HFONT)SendMessageW(dlg, WM_GETFONT, 0, 0);
    LOGFONTW lf;
    if (!installed || !base || GetObjectW(base, sizeof lf, &lf) != sizeof lf)
        return 0;
    for (int i = 0; i < count; ++i)
        if (made[i].height == lf.lfHeight) return made[i].font;
    if (count == 8) return 0;
    wcscpy_s(lf.lfFaceName, kFace);
    lf.lfCharSet = DEFAULT_CHARSET;
    HFONT font = CreateFontIndirectW(&lf);
    if (font) { made[count].height = lf.lfHeight; made[count++].font = font; }
    return font;
}
// Called in WM_INITDIALOG before the control is filled (a list box sizes its rows by its font). A list box must have
// LBS_USETABSTOPS: without it, it draws its rows without that fallback, and Segoe UI Historic has no Turkish, Polish,
// Greek or Cyrillic letters of its own (the test finds them as missing boxes).
static void UseNameFont(HWND dlg, int id) {
    if (HFONT font = NameFont(dlg)) SendDlgItemMessageW(dlg, id, WM_SETFONT, (WPARAM)font, FALSE);
}

static HWND GameWindow() { return GetActiveWindow(); }

// While a patcher dialog is open the game leaves fullscreen (VF1's ldw.ini
// defaults to FullScreen=1), so the dialog cannot end up hidden behind it; the
// exact fullscreen mode is restored afterwards. Uses the game's own SDL2.dll.
class LeaveFullscreen {
    typedef void *(__cdecl *GetWindowFn)();
    typedef unsigned (__cdecl *GetFlagsFn)(void *);
    typedef int (__cdecl *SetFullscreenFn)(void *, unsigned);
    void *window;
    unsigned mode;
    SetFullscreenFn setFullscreen;
public:
    LeaveFullscreen() : window(0), mode(0), setFullscreen(0) {
        HMODULE sdl = GetModuleHandleW(L"SDL2.dll");
        if (!sdl)
            return;
        GetWindowFn focus = (GetWindowFn)GetProcAddress(sdl, "SDL_GetKeyboardFocus");
        GetWindowFn current = (GetWindowFn)GetProcAddress(sdl, "SDL_GL_GetCurrentWindow");
        GetFlagsFn flags = (GetFlagsFn)GetProcAddress(sdl, "SDL_GetWindowFlags");
        setFullscreen = (SetFullscreenFn)GetProcAddress(sdl, "SDL_SetWindowFullscreen");
        if (!flags || !setFullscreen)
            return;
        void *w = focus ? focus() : 0;
        if (!w && current)
            w = current();
        if (!w)
            return;
        const unsigned SDL_WINDOW_FULLSCREEN_DESKTOP = 0x1001, SDL_WINDOW_FULLSCREEN = 0x1;
        unsigned f = flags(w);
        if (f & SDL_WINDOW_FULLSCREEN) {
            mode = f & SDL_WINDOW_FULLSCREEN_DESKTOP;
            if (setFullscreen(w, 0) == 0)
                window = w;
        }
    }
    ~LeaveFullscreen() {
        if (window)
            setFullscreen(window, mode);
    }
};

static void Message(HWND owner, const wchar_t *text) {
    MessageBoxW(owner, Tr(text), TR(L"Virtual Families 1 Fun Patcher"), MB_OK | MB_ICONINFORMATION);
}
static bool Confirm(HWND owner, const wchar_t *text) {
    return MessageBoxW(owner, Tr(text), TR(L"Virtual Families 1 Fun Patcher"), MB_YESNO | MB_ICONQUESTION) == IDYES;
}
// A box with its own title, and OK / Cancel with its own title (Cancel the default when `cancelDefault`): the boxes
// whose words and titles Virtual Families 1 and 2 share (the area 1 spec, 2026-12-11). True for OK.
static void MessageTitled(HWND owner, const wchar_t *text, const wchar_t *title) {
    MessageBoxW(owner, Tr(text), Tr(title), MB_OK | MB_ICONINFORMATION);
}
static bool AskOkCancel(HWND owner, const wchar_t *text, const wchar_t *title, bool cancelDefault = false) {
    return MessageBoxW(owner, Tr(text), Tr(title),
                       MB_OKCANCEL | MB_ICONQUESTION | (cancelDefault ? MB_DEFBUTTON2 : 0)) == IDOK;
}
// VV's purchase question (vv1_origins_icons.c): "Do you want to buy X for $N?" CR LF "Press OK to confirm, or Cancel.",
// each line translated on its own (the strings table has no CR LF). `cost` is the price as shown ("$2,000").
static void BuyQuestionText(wchar_t *out, int cap, const wchar_t *item, const wchar_t *cost) {
    wchar_t ask[300];
    swprintf(ask, 300, TR(L"Do you want to buy %ls for %ls?"), item, cost);
    _snwprintf_s(out, cap, _TRUNCATE, L"%ls\r\n%ls", ask, TR(L"Press OK to confirm, or Cancel."));
}
// "Not enough money": "This costs $N, and your family has $M." (VV's "Not enough tech points" box, in money).
static void NotEnoughMoney(HWND owner, int price) {
    wchar_t s[200];
    swprintf(s, 200, TR(L"This costs $%d, and your family has $%.0f."), price, (double)CurrentMoney());
    MessageTitled(owner, s, TR(L"Not enough money"));
}
// A risky change's question: Yes / No with No the default, as every other risky confirm (Change sex, health 0, Owned
// Upgrades), so Enter never makes the change (live v1.13: Set Age to 18 defaulted to Yes).
static bool ConfirmRisky(HWND owner, const wchar_t *text) {
    return MessageBoxW(owner, Tr(text), TR(L"Virtual Families 1 Fun Patcher"),
                       MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2) == IDYES;
}
// A Windows message with its own title (Pick an Event's "Not enough money", "Pick an Event"; the Virtual Villagers
// patcher's boxes): `flags` the MB_ buttons and icon; the button pressed. Its text and title come translated (TR).
static int MessageTitled(HWND owner, const wchar_t *text, const wchar_t *title, UINT flags) {
    return MessageBoxW(owner, text, title, flags);
}

// ---- Free and Guaranteed Cheats (setting FreeAndGuaranteedCheats, off by default; the owner, 2026-11-01)
// The cheats that give something for nothing or never fail are behind their own setting: Force Successful
// Pregnancy (Family page), Instant job promotion (Villager Cheats), the Clothing and Hairstyles page, Anti-Spam
// Software Ownership (Store Cheats) and the Flea Market's Get for free. Each also needs its own page's setting
// (Cheat Upgrades, or Flea Market for Get for free). While it is off their buttons are hidden, and a click that
// still arrives is refused; an armed Force Successful Pregnancy from an earlier session does nothing.
// Read once at startup (ReadFreeCheatsSetting); a missing key is off.
static bool gFreeCheats;
static const wchar_t FreeCheatsNeeded[] =
    TR_N(L"This needs the Free and Guaranteed Cheats patch. Tick it in the patcher, then click Enable/Disable Patches.");
static bool FreeCheatsRefused(HWND dlg) {
    if (gFreeCheats) return false;
    Message(dlg, FreeCheatsNeeded);
    return true;
}
static void HideWithoutFreeCheats(HWND dlg, int id) {
    if (gFreeCheats) return;
    HWND control = GetDlgItem(dlg, id);
    EnableWindow(control, FALSE);
    ShowWindow(control, SW_HIDE);
}

// The Difficulty Sliders (sliders.inc), used before their definitions: by the Cheat Upgrades' food buttons, by every
// price the Upgrades menu charges (Roll the Dice, the Flea Market, Pick an Event, Bring Back to Life, Special Upgrades
// and Services), and by features.inc and pages.inc.
static int SliderPrice(int price);
static int SliderInterestBase();
static int SliderFoodGain(int amount);

// ---- Cheats
enum { ID_MONEY_NOW = 100, ID_ADD1K, ID_ADD10K, ID_ADD100K, ID_SET_EDIT, ID_SET, ID_RATE_EDIT, ID_RATE,
       ID_FOOD_NOW, ID_FOOD100, ID_FOOD1000, ID_FOOD_EDIT, ID_FOOD_SET, ID_MONEY0, ID_ADD100, ID_ADDMAX,
       ID_FOOD0, ID_FOOD10K, ID_FOODMAX };
// The Virtual Families 2 patcher's maximums: 4,000,000,000 coins and 2,147,483,647 food (a
// signed 32-bit int). VF1 never clamps upward (CMoney::Adjust 0x422740 and
// CFoodStore::Adjust 0x4221B0 only keep food from going below zero), so past 2^31 food wraps
// to a negative number; the Clamp Money and Food setting pins both to these values.
static const float kMaxMoney = 4000000000.f;
static const int kMaxFood = 2147483647;
static void AddFoodSaturating(int amount) {  // never wraps past the maximum
    long long total = (long long)*Food + amount;
    if (total > kMaxFood) total = kMaxFood;
    if (total < 0) total = 0;
    FoodAdjust(Food, (int)(total - *Food));
}

// Setting money to an amount: the game's own CMoney::Set (0x422640, money = amount; the new family's start uses it),
// never MoneyAdjust(target - money). Money is a float, so at a large balance the difference itself is rounded (its
// step is 256 near 4,000,000,000): "Set money to 123456" from $4,000,000,000 gave $123,392. The typed amount is
// rounded to a float once, here: exact up to 16,777,216, and the nearest float above that, as the game stores it.
static void SetMoneyTo(double target) { MoneySet(Money, (float)target); }
// The owner (2026-12-04): with Clamp Max Money and Food installed, a typed amount above the maximum is set to the
// maximum (and says so) instead of being refused; without it, such an amount is refused as before.
static bool ClampResourcesOn();  // features.inc

static void RefreshCheats(HWND dlg) {
    wchar_t s[128];
    swprintf(s, 128, TR(L"Money now: $%.0f        Interest rate now: %.1f%%"), CurrentMoney(), gInterestPercent);
    SetDlgItemTextW(dlg, ID_MONEY_NOW, s);
    swprintf(s, 128, TR(L"Food now: %d"), *Food);
    SetDlgItemTextW(dlg, ID_FOOD_NOW, s);
}

// The Family History log (vf1logs.dll; its loader is below): what this DLL's own windows change, one record for each
// thing the player does, after it is done, in English. Every one does nothing when the log is not installed.
// LOG_EN marks the log's own words: never shown, never translated (the Family Tree Maker reads the log in English).
#define LOG_EN(s) s
// Age (units), health, happiness, energy, fed; the lists, and the player's own words in them (Custom Stuff; "" none).
struct LogSnap { int v[5]; int likes[3], dislikes[3]; wchar_t own[2][3][20]; };
static LogSnap LogSnapOf(int i);
static void LogValues(int who, const wchar_t *how, const LogSnap &before, const wchar_t *more = 0);
static void LogCheat(int who, const wchar_t *what, const wchar_t *detail);
static void LogLook(int who, int oldHead, int oldBody, const char *how);
static void LogChangeLine(wchar_t *out, int cap, const wchar_t *format, long long before, long long now);
static bool LogOn();

// ---- Pets (All Three Pets at Once, vf1pets.dll; the owner, 2026-12-07: "in the cheats menu allow us to remove 1 or
// all pets!!"). The pets are listed and emptied by that DLL (its loader is below); this window only asks first and
// writes the Family History log. Without the DLL the rows are grayed out and say what they need.
typedef int (__cdecl *PetsListFn)(int *slots, int *kinds, int cap);
typedef int (__cdecl *PetsRemoveFn)(int slot);
typedef int (__cdecl *PetsRemoveAllFn)();
static PetsListFn PetsList;
static PetsRemoveFn PetsRemove;
static PetsRemoveAllFn PetsRemoveAll;
enum { ID_PET_LIST = 140, ID_PET_REMOVE, ID_PET_REMOVE_ALL, ID_PET_NOW };
static const int kPetSlots = 30;

static const wchar_t *PetName(int kind) {        // the store's own names: Pet Cat, Pet Dog, Pet Turtle (translated)
    return kind == 0 ? TR(L"Cat") : kind == 1 ? TR(L"Dog") : kind == 2 ? TR(L"Turtle") : TR(L"Pet");
}
static const wchar_t *PetLogName(int kind) {
    return kind == 0 ? LOG_EN(L"Cat") : kind == 1 ? LOG_EN(L"Dog") : kind == 2 ? LOG_EN(L"Turtle") : LOG_EN(L"Pet");
}

static void FillPets(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_PET_LIST);
    SendMessageW(list, CB_RESETCONTENT, 0, 0);
    int slots[kPetSlots], kinds[kPetSlots];
    int n = PetsList ? PetsList(slots, kinds, kPetSlots) : 0;
    if (n > kPetSlots) n = kPetSlots;
    for (int i = 0; i < n; ++i) {
        int row = (int)SendMessageW(list, CB_ADDSTRING, 0, (LPARAM)PetName(kinds[i]));
        if (row >= 0) SendMessageW(list, CB_SETITEMDATA, row, (LPARAM)(slots[i] * 16 + (kinds[i] & 15)));
    }
    if (n > 0) SendMessageW(list, CB_SETCURSEL, 0, 0);
    wchar_t s[96];
    if (!PetsList) wcscpy_s(s, 96, TR(L"Pets: needs the All Three Pets at Once patch"));
    else swprintf(s, 96, TR(L"Pets now: %d"), n);
    SetDlgItemTextW(dlg, ID_PET_NOW, s);
    EnableWindow(list, n > 0);
    EnableWindow(GetDlgItem(dlg, ID_PET_REMOVE), n > 0);
    EnableWindow(GetDlgItem(dlg, ID_PET_REMOVE_ALL), n > 0);
}

// Remove This Pet (one, the one picked) or Remove All Pets: asks first (No is the default), then the Family History
// log's "Cheat" record names each pet removed.
static void RemovePets(HWND dlg, bool all) {
    if (!PetsList || !PetsRemove || !PetsRemoveAll) return;
    wchar_t lines[400];
    lines[0] = 0;
    if (all) {
        if (!ConfirmRisky(dlg, TR(L"Remove all of the family's pets? They can't be brought back, but you can buy new ones in the store.")))
            return;
        int slots[kPetSlots], kinds[kPetSlots];
        int n = PetsList(slots, kinds, kPetSlots);
        if (n > kPetSlots) n = kPetSlots;
        PetsRemoveAll();
        for (int i = 0; i < n; ++i) {
            wchar_t line[64];
            swprintf(line, 64, LOG_EN(L"Removed: %ls\n"), PetLogName(kinds[i]));
            wcscat_s(lines, 400, line);
        }
    } else {
        HWND list = GetDlgItem(dlg, ID_PET_LIST);
        int row = (int)SendMessageW(list, CB_GETCURSEL, 0, 0);
        if (row < 0) return;
        int data = (int)SendMessageW(list, CB_GETITEMDATA, row, 0);
        int slot = data / 16, kind = data % 16;
        wchar_t q[200];
        swprintf(q, 200, TR(L"Remove the %ls? It can't be brought back, but you can buy a new one in the store."),
                 PetName(kind));
        if (!ConfirmRisky(dlg, q)) return;
        if (PetsRemove(slot)) swprintf(lines, 400, LOG_EN(L"Removed: %ls\n"), PetLogName(kind));
    }
    FillPets(dlg);
    LogCheat(-1, LOG_EN(L"Pet Cheats"), lines);
}

// ---- settings.ini beside this DLL (the game does not save these)
static wchar_t SettingsPath[MAX_PATH];

static void InitSettingsPath() {
    if (SettingsPath[0])
        return;
    GetModuleFileNameW(Module, SettingsPath, MAX_PATH);
    wchar_t *slash = wcsrchr(SettingsPath, L'\\');
    if (slash)
        wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - SettingsPath), L"settings.ini");
}

static float ReadSetting(const wchar_t *key, float fallback) {
    wchar_t s[64];
    GetPrivateProfileStringW(L"Cheats", key, L"", s, 64, SettingsPath);
    return s[0] ? (float)_wtof(s) : fallback;
}

static void WriteSetting(const wchar_t *key, float value) {
    InitSettingsPath();
    wchar_t s[64];
    swprintf(s, 64, L"%g", value);
    WritePrivateProfileStringW(L"Cheats", key, s, SettingsPath);
}

static void ApplyInterestRate(float percent) {
    RedirectInterestOperands();
    gInterestFraction = percent / 100.0;
    gInterestPercent = percent;
}

static void CheatInterestChanged(float percent);  // features.inc
static void SetInterestRate(float percent) {
    WriteSetting(L"InterestRate", percent);
    CheatInterestChanged(percent);
}

static INT_PTR CALLBACK CheatsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG:
        RefreshCheats(dlg);
        FillPets(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_PET_REMOVE || id == ID_PET_REMOVE_ALL) {
            if (HIWORD(wp) == BN_CLICKED) RemovePets(dlg, id == ID_PET_REMOVE_ALL);
            return TRUE;
        }
        if (id == ID_PET_LIST) return TRUE;
        long long moneyBefore = (long long)CurrentMoney(), foodBefore = *Food;
        double rateBefore = gInterestPercent;
        float add = id == ID_ADD100 ? 100.f : id == ID_ADD10K ? 10000.f : 0.f;
        if ((id == ID_MONEY0 && !Confirm(dlg, TR_N(L"Set your money to $0?"))) ||
            (id == ID_FOOD0 && !Confirm(dlg, TR_N(L"Set your food to 0?"))))
            return TRUE;
        if (id == ID_MONEY0 || id == ID_ADDMAX) {
            SetMoneyTo(id == ID_ADDMAX ? kMaxMoney : 0.f);
            RefreshCheats(dlg);
        } else if (id == ID_FOOD0 || id == ID_FOODMAX) {
            FoodAdjust(Food, (id == ID_FOODMAX ? kMaxFood : 0) - *Food);
            RefreshCheats(dlg);
        } else if (id == ID_FOOD100 || id == ID_FOOD10K) {
            // x the Food Gained per Food Source slider, as the Virtual Families 2 patcher's food buttons (sliders.inc).
            AddFoodSaturating(SliderFoodGain(id == ID_FOOD100 ? 100 : 10000));
            RefreshCheats(dlg);
        } else if (add) {
            MoneyAdjust(Money, add, false);  // not "earned": no money achievements
            RefreshCheats(dlg);
        } else if (id == ID_SET) {
            wchar_t s[64];
            GetDlgItemTextW(dlg, ID_SET_EDIT, s, 64);
            double target = _wtof(s);
            bool capped = target > kMaxMoney && ClampResourcesOn();
            if (capped) target = kMaxMoney;
            if (target < 0 || target > kMaxMoney) { Message(dlg, TR_N(L"Enter an amount from 0 to 4,000,000,000.")); break; }
            SetMoneyTo(target);
            RefreshCheats(dlg);
            if (capped) Message(dlg, TR_N(L"Your money was set to the maximum, $4,000,000,000 (capped at the maximum)."));
        } else if (id == ID_RATE) {
            wchar_t s[64];
            GetDlgItemTextW(dlg, ID_RATE_EDIT, s, 64);
            float rate = (float)_wtof(s);
            if (rate < 1 || rate > 11) { Message(dlg, TR_N(L"Enter a rate from 1 to 11 percent.")); break; }
            SetInterestRate(rate);
            RefreshCheats(dlg);
        } else if (id == ID_FOOD_SET) {
            wchar_t s[64];
            GetDlgItemTextW(dlg, ID_FOOD_EDIT, s, 64);
            long long target = _wtoi64(s);   // past the int64 range it gives the int64 maximum: still above
            bool capped = target > kMaxFood && ClampResourcesOn();
            if (capped) target = kMaxFood;
            if (target < 0 || target > kMaxFood) { Message(dlg, TR_N(L"Enter an amount of food from 0 to 2,147,483,647.")); break; }
            AddFoodSaturating((int)(target - *Food));
            RefreshCheats(dlg);
            if (capped) Message(dlg, TR_N(L"Your food was set to the maximum, 2,147,483,647 (capped at the maximum)."));
        } else if (id == IDCANCEL || id == IDOK) {
            EndDialog(dlg, 0);
        }
        if (LogOn()) {      // the Family History log: what the button changed
            wchar_t lines[400];
            lines[0] = 0;
            LogChangeLine(lines, 400, LOG_EN(L"Money: $%lld -> $%lld\n"), moneyBefore, (long long)CurrentMoney());
            LogChangeLine(lines, 400, LOG_EN(L"Food: %lld -> %lld\n"), foodBefore, *Food);
            if (gInterestPercent != rateBefore) {
                wchar_t line[96];
                swprintf(line, 96, LOG_EN(L"Interest rate: %.1f%% -> %.1f%%\n"), rateBefore, (double)gInterestPercent);
                wcscat_s(lines, 400, line);
            }
            LogCheat(-1, LOG_EN(L"Money and Food Cheats"), lines);
        }
        return TRUE;
    }
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static Template &CheatsTemplate() {
    static Template t;
    t.Begin(TR_N(L"Cheat Upgrades"), 260, 256);
    t.Item(STATIC, SS_LEFT, 10, 8, 240, 12, ID_MONEY_NOW, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 26, 56, 16, ID_MONEY0, TR_N(L"No Money"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 70, 26, 56, 16, ID_ADD100, L"+ 100");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 130, 26, 62, 16, ID_ADD10K, L"+ 10,000");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 196, 26, 53, 16, ID_ADDMAX, TR_N(L"Max"));
    t.Item(STATIC, SS_LEFT, 10, 52, 80, 12, -1, TR_N(L"Set money to $"));
    t.Item(EDIT, ES_LEFT | ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP, 92, 50, 75, 14, ID_SET_EDIT, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 174, 49, 75, 16, ID_SET, TR_N(L"Set"));
    t.Item(STATIC, SS_LEFT, 10, 78, 80, 12, -1, TR_N(L"Interest rate %"));
    t.Item(EDIT, ES_LEFT | ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP, 92, 76, 75, 14, ID_RATE_EDIT, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 174, 75, 75, 16, ID_RATE, TR_N(L"Set rate"));
    t.Item(STATIC, SS_LEFT, 10, 104, 240, 12, ID_FOOD_NOW, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 120, 56, 16, ID_FOOD0, TR_N(L"No Food"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 70, 120, 56, 16, ID_FOOD100, L"+ 100");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 130, 120, 62, 16, ID_FOOD10K, L"+ 10,000");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 196, 120, 53, 16, ID_FOODMAX, TR_N(L"Max"));
    t.Item(STATIC, SS_LEFT, 10, 146, 80, 12, -1, TR_N(L"Set food to"));
    t.Item(EDIT, ES_LEFT | ES_AUTOHSCROLL | ES_NUMBER | WS_BORDER | WS_TABSTOP, 92, 144, 75, 14, ID_FOOD_EDIT, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 174, 143, 75, 16, ID_FOOD_SET, TR_N(L"Set"));
    t.Item(STATIC, SS_LEFT, 10, 172, 240, 12, ID_PET_NOW, L"");
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 10, 188, 72, 14, ID_PET_LIST, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 88, 187, 78, 16, ID_PET_REMOVE, TR_N(L"Remove This Pet"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 171, 187, 78, 16, ID_PET_REMOVE_ALL, TR_N(L"Remove All Pets"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 174, 232, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowCheats(HWND owner) { DialogBoxIndirectParamW(Module, CheatsTemplate().Get(), owner, CheatsProc, 0); }

// ---- Villager cheats
// Villager i (0-29) is at VillagerManager + 0x14640 + i * 0x145FC
// (CVillagerManager::GetVillager 0x489900). Its CVillagerState is at +0x2AD4
// (every CVillagerState::SetSymptom caller), with VF2's layout, confirmed
// live against the Detail screen: health +0x0C, energy +0x34 and happiness
// +0x38 (100 best), and hunger +0x40 (1-100, 100 STARVING: the Detail
// screen's Fed bar is 100 - hunger; writing 100 emptied it in a live test,
// 2026-10-10); seven symptom flags at
// +0x5C and their end times at +0x64. The name is at +0x2A44; a villager who
// is present has the byte at +0x13574 set and health above 0
// (CVillagerManager::Population 0x48AC90).
static unsigned char *const VillagerManager = (unsigned char *)0x5B8898;
static const int VillagerSlots = 30;

static unsigned char *Villager(int i) { return VillagerManager + 0x14640 + i * 0x145FC; }
static bool VillagerPresent(int i) {
    unsigned char *v = Villager(i);
    return v[0x13574] != 0 && *(int *)(v + 0x2AE0) > 0;
}
static int *Stat(int i, int offset) { return (int *)(Villager(i) + 0x2AD4 + offset); }

enum { STAT_HEALTH = 0x0C, STAT_ENERGY = 0x34, STAT_HAPPINESS = 0x38, STAT_HUNGER = 0x40 };
static int Fed(int i) { return 100 - *Stat(i, STAT_HUNGER); }
enum { ID_VC_LIST = 400, ID_VC_HEALTH, ID_VC_CURE, ID_VC_HAPPY, ID_VC_ENERGY, ID_VC_FED, ID_VC_ALL,
       ID_VC_HEAD, ID_VC_BODY, ID_VC_LOOKS, ID_VC_RANDOM_LOOKS, ID_VC_PROMOTE, ID_VC_CAREER,
       ID_VC_BOARD, ID_VC_DESENS, ID_VC_LEARN, ID_VC_PSYCHO, ID_VC_RUNNING, ID_VC_AGE18, ID_VC_SKIN, ID_VC_SKIN_SET,
       ID_VC_SEXNOW, ID_VC_CHANGESEX, ID_VC_PRESENT, ID_VC_RESET };   // the Looks area: looks_page.inc
static const wchar_t *ApplyVillagerUpgrade(int id, int slot);  // villager_upgrades.inc

// Skin Tones (vf1skin.dll, loaded below while the SkinTones setting is on): Change Appearance's skin tone row. The
// DLL keeps each person's tone in its own file beside the save and writes the "Appearance changed" record.
typedef int (__cdecl *SkinGetFn)(int slot, int *tone, int *birth);
typedef int (__cdecl *SkinSetFn)(int slot, int tone);
typedef int (__cdecl *SkinResetFn)(int slot);
static SkinGetFn SkinGet;
static SkinSetFn SkinSet;
static SkinResetFn SkinReset;
enum { SKIN_DEFAULT = 15, SKIN_RESET = -1 };
// The choices, in the combo box's order (the scale): Default/Base Game (the game's own skin), the ten tones light to
// dark, the birth tone. Every change is free (the owner, 2026-12-04).
static const struct { int tone; const wchar_t *label; } kSkinChoices[] = {
    { SKIN_DEFAULT, TR_N(L"Default/Base Game") },
    { 1, TR_N(L"S1 Porcelain") }, { 2, TR_N(L"S2 Fair") }, { 3, TR_N(L"S3 Light golden") },
    { 4, TR_N(L"S4 Light olive") }, { 5, TR_N(L"S5 Copper") }, { 6, TR_N(L"S6 Warm brown") },
    { 7, TR_N(L"S7 Medium brown") }, { 8, TR_N(L"S8 Deep brown") }, { 9, TR_N(L"S9 Dark") },
    { 10, TR_N(L"S10 Ebony") }, { SKIN_RESET, TR_N(L"Reset to birth tone") },
};

// Cure: the seven symptoms and their end times, and both infections. The
// infections are two flags, mild at +0x80 and serious at +0x81 (villager
// +0x2B54 / +0x2B55; UpdateDisease 0x490640 sets them at 0x4907C1 / 0x4907B2
// and keeps no timer for them). The game's own full cures clear exactly those
// two bytes: Vancomycin (the drop handler, 0x446B65 / 0x446B6C) and the
// Imported Candy's +20 health outcome (0x443A0D / 0x443A13), which then ends
// every symptom as here.
static void CureVillager(int i) {
    unsigned char *state = Villager(i) + 0x2AD4;
    for (int s = 0; s < 7; ++s) {
        state[0x5C + s] = 0;
        *(unsigned *)(state + 0x64 + s * 4) = 0;
    }
    state[0x80] = 0;  // mild infection
    state[0x81] = 0;  // serious infection
}

// Appearance: VF1 has no separate clothing or hair field. The head row
// (+0x2A60: face and hair) and the body row (+0x2A64: clothes) are each one
// of 50 sprite-sheet rows, 0-49 (CVillager::Init 0x485108..0x4851A8; drawn at
// 0x48B944 / 0x48B5A2), and every row fits every age.
static const int AppearanceRows = 50;
static int *Head(int i) { return (int *)(Villager(i) + 0x2A60); }
static int *Body(int i) { return (int *)(Villager(i) + 0x2A64); }
static void SyncTreeLook(int slot);  // family.inc
static void LastNamesLook(int slot, int oldHead, int oldBody);  // family.inc
static void LooksPatcherChange(int slot);  // looks_page.inc
static void ShowLooks(HWND dlg);
static bool LooksCommand(HWND dlg, int id);
typedef int (__cdecl *RandomFn)(int n);
static const RandomFn GetRandom = (RandomFn)0x403650;  // ldwGameState::GetRandom

// Careers (CVillagerSkills at villager +0x2B6C: id, level, experience, salary).
// A child has career id -1. Both calls are the ones the game's own Random Events
// make: CEventProfessionalCareerTraining::ImpactGame (0x419650) calls
// AdvanceCareer(villager, giveMoney=false, forcePromotion=true) and
// CEventCareerChangeCouncelor::ImpactGame (0x419A20) calls ResetCareer().
typedef void (__thiscall *AdvanceCareerFn)(void *skills, void *villager, bool giveMoney, bool force);
typedef void (__thiscall *ResetCareerFn)(void *skills);
static bool HasCareer(int i) { return *(int *)(Villager(i) + 0x2B6C) != -1; }
static void PromoteVillager(int i) {
    ((AdvanceCareerFn)0x48F590)(Villager(i) + 0x2B6C, Villager(i), false, true);
}
static void ChangeCareer(int i) { ((ResetCareerFn)0x48F020)(Villager(i) + 0x2B6C); }

// Living family members at home only: VillagerPresent is the slot's present flag AND a health above 0 (0 is how the
// game marks a death), so Max health never writes 100 over a dead or departed person's 0 and never revives anyone.
// The one caller (VillagerCheatsProc) already skips them; this guard keeps it so for any later caller.
static void ApplyVillagerCheat(int i, int id) {
    if (i < 0 || i >= VillagerSlots || !VillagerPresent(i)) return;
    if (id == ID_VC_HEALTH || id == ID_VC_ALL) *Stat(i, STAT_HEALTH) = 100;
    if (id == ID_VC_CURE || id == ID_VC_ALL) CureVillager(i);
    if (id == ID_VC_HAPPY || id == ID_VC_ALL) *Stat(i, STAT_HAPPINESS) = 100;
    if (id == ID_VC_ENERGY || id == ID_VC_ALL) *Stat(i, STAT_ENERGY) = 100;
    if (id == ID_VC_FED || id == ID_VC_ALL) *Stat(i, STAT_HUNGER) = 1;  // fully fed (SetHunger's minimum)
}

// Any symptom or infection CureVillager clears (the Family History log says the illnesses were cured).
static bool Ill(int i) {
    const unsigned char *state = Villager(i) + 0x2AD4;
    for (int s = 0; s < 7; ++s) if (state[0x5C + s]) return true;
    return state[0x80] || state[0x81];
}

// The Villager Cheats button, as the Family History log's "How" says it (English, as the log is).
static const wchar_t *VillagerCheatHow(int id) {
    switch (id) {
    case ID_VC_HEALTH: return LOG_EN(L"Max health");
    case ID_VC_CURE: return LOG_EN(L"Cure illnesses");
    case ID_VC_HAPPY: return LOG_EN(L"Max happiness");
    case ID_VC_ENERGY: return LOG_EN(L"Max energy");
    case ID_VC_FED: return LOG_EN(L"Fill up (Fed)");
    }
    return LOG_EN(L"All of these (max health, cure illnesses, max happiness, energy and fed)");
}

static void FillVillagerList(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_VC_LIST);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)TR(L"Everyone"));
    SendMessageW(list, LB_SETITEMDATA, row, -1);
    for (int i = 0; i < VillagerSlots; ++i) {
        if (!VillagerPresent(i))
            continue;
        wchar_t line[VF1_NAME_BOX_BYTES + 200];
        swprintf(line, VF1_NAME_BOX_BYTES + 200,
                 WholeNameFormat(TR(L"%.40ls\tHealth %d  Happy %d  Fed %d  Energy %d  Head %d  Body %d")),
                 ListNameW(NameW((const char *)(Villager(i) + 0x2A44), 0x19)), *Stat(i, STAT_HEALTH), *Stat(i, STAT_HAPPINESS),
                 Fed(i), *Stat(i, STAT_ENERGY), *Head(i), *Body(i));
        row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        SendMessageW(list, LB_SETITEMDATA, row, i);
    }
    SendMessageW(list, LB_SETCURSEL, 0, 0);
}

// The confirmation text for a Villager Cheats button: what it does and to whom.
static const wchar_t *VillagerCheatAction(int id) {
    switch (id) {
    case ID_VC_HEALTH: return TR(L"Max health");
    case ID_VC_CURE: return TR(L"Cure all illnesses");
    case ID_VC_HAPPY: return TR(L"Max happiness");
    case ID_VC_ENERGY: return TR(L"Max energy");
    case ID_VC_FED: return TR(L"Fill up (Fed)");
    case ID_VC_ALL: return TR(L"Max health, cure illnesses, max happiness, energy and fed");
    case ID_VC_RUNNING: return TR(L"Add Running Like");
    case ID_VC_AGE18: return TR(L"Set Age to 18");
    case ID_VC_LOOKS: return TR(L"Change Appearance");
    case ID_VC_RANDOM_LOOKS: return TR(L"Give a random look");
    case ID_VC_SKIN_SET: return TR(L"Change skin tone");
    }
    return 0;
}
static bool ConfirmVillagerCheat(HWND dlg, int id) {
    const wchar_t *action = VillagerCheatAction(id);
    if (!action) return true;
    HWND list = GetDlgItem(dlg, ID_VC_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    int who = sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
    wchar_t text[VF1_NAME_BOX_BYTES + 300];
    if (id == ID_VC_AGE18) {
        // The owner (2026-12-03): Set Age to 18 always asks, for any age, naming the person and the change. With
        // no one picked nothing is asked: the button then says to pick one villager, and changes no one.
        if (who < 0 || who >= VillagerSlots) return true;
        swprintf(text, VF1_NAME_BOX_BYTES + 300,
                 WholeNameFormat(TR(L"Set %.40ls's age to 18? This changes their age from %d to 18.")),
                 NameW((const char *)(Villager(who) + 0x2A44), 0x19), *(int *)(Villager(who) + 0x2A34) / 20);
        return ConfirmRisky(dlg, text);           // No is the default (the owner's rule for risky confirms)
    }
    if (who < 0) swprintf(text, VF1_NAME_BOX_BYTES + 300, TR(L"%s for EVERYONE in the house?"), action);
    else swprintf(text, VF1_NAME_BOX_BYTES + 300, WholeNameFormat(TR(L"%s for %.40ls?")), action,
                  NameW((const char *)(Villager(who) + 0x2A44), 0x19));
    return Confirm(dlg, text);
}

static void FillSkinChoices(HWND dlg) {
    HWND skin = GetDlgItem(dlg, ID_VC_SKIN);
    for (int k = 0; k < (int)(sizeof kSkinChoices / sizeof kSkinChoices[0]); ++k) {
        int row = (int)SendMessageW(skin, CB_ADDSTRING, 0, (LPARAM)Tr(kSkinChoices[k].label));
        SendMessageW(skin, CB_SETITEMDATA, row, kSkinChoices[k].tone);
    }
    SendMessageW(skin, CB_SETCURSEL, 0, 0);
}

static INT_PTR CALLBACK VillagerCheatsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        UseNameFont(dlg, ID_VC_LIST);
        int stop = 90;
        SendMessageW(GetDlgItem(dlg, ID_VC_LIST), LB_SETTABSTOPS, 1, (LPARAM)&stop);
        FillVillagerList(dlg);
        HWND skin = GetDlgItem(dlg, ID_VC_SKIN);
        FillSkinChoices(dlg);
        if (!SkinSet) {                      // Skin Tones is off (or could not be installed): the row cannot be used
            EnableWindow(skin, FALSE);
            EnableWindow(GetDlgItem(dlg, ID_VC_SKIN_SET), FALSE);
        }
        ShowLooks(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id != ID_VC_LIST && HIWORD(wp) == BN_CLICKED && !ConfirmVillagerCheat(dlg, id))
            return TRUE;
        if (LooksCommand(dlg, id))
            return TRUE;
        if (id == ID_VC_LIST && HIWORD(wp) == LBN_SELCHANGE) {
            ShowLooks(dlg);
            HWND list = GetDlgItem(dlg, ID_VC_LIST);
            int who = (int)SendMessageW(list, LB_GETITEMDATA, SendMessageW(list, LB_GETCURSEL, 0, 0), 0);
            if (who >= 0 && who < VillagerSlots) {
                SetDlgItemInt(dlg, ID_VC_HEAD, *Head(who), FALSE);
                SetDlgItemInt(dlg, ID_VC_BODY, *Body(who), FALSE);
                int tone = 0, birth = 0;
                if (SkinGet && SkinGet(who, &tone, &birth)) {
                    HWND skin = GetDlgItem(dlg, ID_VC_SKIN);
                    for (int k = 0; k < (int)(sizeof kSkinChoices / sizeof kSkinChoices[0]); ++k)
                        if (kSkinChoices[k].tone == tone) SendMessageW(skin, CB_SETCURSEL, k, 0);
                }
            }
        } else if (id == ID_VC_SKIN_SET) {
            // Change Appearance's skin tone: the picked villager, or everyone; each change is logged by the DLL
            HWND list = GetDlgItem(dlg, ID_VC_LIST), skin = GetDlgItem(dlg, ID_VC_SKIN);
            int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            int who = sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
            int pick = (int)SendMessageW(skin, CB_GETCURSEL, 0, 0);
            int tone = pick < 0 ? SKIN_DEFAULT : (int)SendMessageW(skin, CB_GETITEMDATA, pick, 0);
            int done = 0;
            for (int i = 0; SkinSet && i < VillagerSlots; ++i) {
                if (!VillagerPresent(i) || (who >= 0 && who != i))
                    continue;
                done += tone == SKIN_RESET ? SkinReset(i) : SkinSet(i, tone);
            }
            if (!done && tone == SKIN_RESET)
                Message(dlg, TR_N(L"No birth tone is kept for them yet."));
        } else if (id == ID_VC_LOOKS || id == ID_VC_RANDOM_LOOKS) {
            HWND list = GetDlgItem(dlg, ID_VC_LIST);
            int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            int who = sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
            BOOL okHead, okBody;
            int head = (int)GetDlgItemInt(dlg, ID_VC_HEAD, &okHead, FALSE);
            int body = (int)GetDlgItemInt(dlg, ID_VC_BODY, &okBody, FALSE);
            if (id == ID_VC_LOOKS && (!okHead || !okBody || head >= AppearanceRows || body >= AppearanceRows)) {
                Message(dlg, TR_N(L"Head and body are each a number from 0 to 49."));
                return TRUE;
            }
            for (int i = 0; i < VillagerSlots; ++i) {
                if (!VillagerPresent(i) || (who >= 0 && who != i))
                    continue;
                LooksPatcherChange(i);   // Original Looks: the patcher's change, not the game's
                int oldHead = *Head(i), oldBody = *Body(i);
                *Head(i) = id == ID_VC_LOOKS ? head : GetRandom(AppearanceRows);
                *Body(i) = id == ID_VC_LOOKS ? body : GetRandom(AppearanceRows);
                SyncTreeLook(i);
                LastNamesLook(i, oldHead, oldBody);
                LogLook(i, oldHead, oldBody, id == ID_VC_LOOKS ? LOG_EN("Change Appearance") : LOG_EN("Change Appearance (random look)"));
            }
            FillVillagerList(dlg);
            if (sel > 0) SendMessageW(list, LB_SETCURSEL, sel, 0);
        } else if (id == ID_VC_RUNNING || id == ID_VC_AGE18) {
            HWND list = GetDlgItem(dlg, ID_VC_LIST);
            int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            int who = sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
            if (id == ID_VC_AGE18 && who < 0) {
                Message(dlg, TR_N(L"Pick one villager: Set Age to 18 only changes the selected villager."));
                return TRUE;
            }
            int done = 0;
            const wchar_t *why = 0;
            for (int i = 0; i < VillagerSlots; ++i) {
                if (!VillagerPresent(i) || (who >= 0 && who != i))
                    continue;
                LogSnap before = LogSnapOf(i);
                const wchar_t *reason = ApplyVillagerUpgrade(id, i);
                if (reason) why = reason; else ++done;
                if (!reason) LogValues(i, id == ID_VC_AGE18 ? LOG_EN(L"Set Age to 18") : LOG_EN(L"Add Running Like"), before);
            }
            if (!done && why) Message(dlg, why);
            FillVillagerList(dlg);
            if (sel > 0) SendMessageW(list, LB_SETCURSEL, sel, 0);
        } else if (id >= ID_VC_HEALTH && id <= ID_VC_ALL) {
            HWND list = GetDlgItem(dlg, ID_VC_LIST);
            int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            int who = sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
            for (int i = 0; i < VillagerSlots; ++i) {
                if (!VillagerPresent(i) || (who >= 0 && who != i)) continue;
                LogSnap before = LogSnapOf(i);
                bool sick = (id == ID_VC_CURE || id == ID_VC_ALL) && Ill(i);
                ApplyVillagerCheat(i, id);
                LogValues(i, VillagerCheatHow(id), before, sick ? LOG_EN(L"Illnesses: cured\n") : 0);
            }
            FillVillagerList(dlg);
            if (sel > 0) SendMessageW(list, LB_SETCURSEL, sel, 0);
        } else if (id == IDOK || id == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    }
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static void LooksTemplate(Template &t, int y);  // looks_page.inc
static Template &VillagerCheatsTemplate() {
    static Template t;
    // Instant job promotion, Career Change, Boarding School, Systematic Desensitization, Higher Learning and
    // Psychotherapy are VF2's paid services now, on the Services page (SpecialUpgrades), not cheats.
    t.Begin(TR_N(L"Villager Cheats"), 340, 366);
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 10, 320, 110, ID_VC_LIST, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 128, 90, 18, ID_VC_HEALTH, TR_N(L"Max health"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 105, 128, 90, 18, ID_VC_CURE, TR_N(L"Cure illnesses"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 200, 128, 90, 18, ID_VC_HAPPY, TR_N(L"Max happiness"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 152, 90, 18, ID_VC_ENERGY, TR_N(L"Max energy"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 105, 152, 90, 18, ID_VC_FED, TR_N(L"Fill up (Fed)"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 200, 152, 90, 18, ID_VC_ALL, TR_N(L"All of these"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 176, 104, 18, ID_VC_RUNNING, TR_N(L"Add Running Like"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 118, 176, 104, 18, ID_VC_AGE18, TR_N(L"Set Age to 18"));
    t.Item(BUTTON, BS_GROUPBOX, 6, 200, 328, 62, -1,
           TR_N(L"Change Appearance (hairstyle and face, clothes, skin tone)"));
    t.Item(STATIC, SS_LEFT, 14, 218, 30, 12, -1, TR_N(L"Head:"));
    t.Item(EDIT, ES_LEFT | ES_NUMBER | WS_BORDER | WS_TABSTOP, 44, 216, 26, 14, ID_VC_HEAD, L"");
    t.Item(STATIC, SS_LEFT, 78, 218, 30, 12, -1, TR_N(L"Body:"));
    t.Item(EDIT, ES_LEFT | ES_NUMBER | WS_BORDER | WS_TABSTOP, 108, 216, 26, 14, ID_VC_BODY, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 142, 215, 84, 16, ID_VC_LOOKS, TR_N(L"Change (0-49)"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 232, 215, 94, 16, ID_VC_RANDOM_LOOKS, TR_N(L"Random look"));
    t.Item(STATIC, SS_LEFT, 14, 240, 50, 12, -1, TR_N(L"Skin tone:"));
    // a drop-down list: comctl32 6 sizes the open list itself, so the control is one row high here
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 66, 238, 160, 14, ID_VC_SKIN, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 232, 237, 94, 16, ID_VC_SKIN_SET, TR_N(L"Set skin tone"));
    LooksTemplate(t, 268);
    t.Item(STATIC, SS_LEFT, 10, 344, 220, 12, -1, TR_N(L"Pick Everyone to change everybody at once."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 255, 340, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowVillagerCheats(HWND owner) {
    DialogBoxIndirectParamW(Module, VillagerCheatsTemplate().Get(), owner, VillagerCheatsProc, 0);
}

// ---- Flea Market
enum { ID_FM_LIST = 200, ID_FM_BUY, ID_FM_FREE, ID_FM_MONEY };

static bool FleaMarketItem(int id) {
    // Tray items: drinks, candies, medicines, care items, repair kits,
    // magazines, movies, bottles, books, kits and pets. Not groceries
    // (4-11, bought for the kitchen) and not the two toys (18-19), which the
    // store remaps to other ids.
    return (id >= 12 && id <= 17) || (id >= 20 && id <= 63);
}

static void RefreshFleaMoney(HWND dlg) {
    wchar_t s[64];
    swprintf(s, 64, TR(L"Money: $%.0f"), CurrentMoney());
    SetDlgItemTextW(dlg, ID_FM_MONEY, s);
}

static void BuyItem(HWND dlg, bool free) {
    if (free && FreeCheatsRefused(dlg)) return;  // Get for free needs Free and Guaranteed Cheats; Buy never does
    HWND list = GetDlgItem(dlg, ID_FM_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    if (sel < 0) { Message(dlg, TR_N(L"Pick an item first.")); return; }
    int id = (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
    int price = SliderPrice(Item(id)->price);   // x the Prices slider (sliders.inc)
    if (!free && CurrentMoney() < price) { Message(dlg, TR_N(L"You don't have enough money for that.")); return; }
    const char *itemName = GetString(StringsGet(), Item(id)->shortDesc);
    wchar_t text[200];
    if (!free) {
        swprintf(text, 200, TR(L"Buy %ls for $%d?"), itemName ? GameTextW(itemName) : TR(L"this item"), price);
        if (!Confirm(dlg, text)) return;
    }
    // Same calls the store makes when you buy (theStoreScene::Buy 0x449A70),
    // except the store's limited stock is not used up.
    if (!TrayAddItem(ToolTray, id, GetUseCount(Inventory, id))) {
        Message(dlg, TR_N(L"Your item tray is full. Use or sell something first."));
        return;
    }
    long long moneyBefore = (long long)CurrentMoney();
    if (!free) {
        MoneyAdjust(Money, (float)-price, false);
        swprintf(text, 200, TR(L"Purchased: %ls."), itemName ? GameTextW(itemName) : TR(L"item"));
        Message(dlg, text);
    }
    if (LogOn()) {     // the Family History log, in English (the game's own English name of the item)
        const char *english = GameEnglish(Item(id)->shortDesc);
        if (!english) english = itemName;
        wchar_t lines[400], name[160];
        swprintf(name, 160, LOG_EN(L"%ls"), english ? GameTextW(english, 120) : LOG_EN(L"(an item)"));
        if (free) swprintf(lines, 400, LOG_EN(L"Got for free: %ls\n"), name);
        else swprintf(lines, 400, LOG_EN(L"Bought: %ls for $%d\n"), name, price);
        LogChangeLine(lines, 400, LOG_EN(L"Money: $%lld -> $%lld\n"), moneyBefore, (long long)CurrentMoney());
        LogCheat(-1, LOG_EN(L"Flea Market"), lines);
    }
    RefreshFleaMoney(dlg);
}

static INT_PTR CALLBACK FleaProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        HWND list = GetDlgItem(dlg, ID_FM_LIST);
        int stop = 180;  // dialog units: the price column
        SendMessageW(list, LB_SETTABSTOPS, 1, (LPARAM)&stop);
        void *strings = StringsGet();
        for (int id = 1; id <= 80; ++id) {
            if (!FleaMarketItem(id))
                continue;
            const ItemRecord *r = Item(id);
            const char *name = GetString(strings, r->shortDesc);
            wchar_t line[160];
            swprintf(line, 160, L"%ls\t$%d", name ? GameTextW(name, 120) : L"?", SliderPrice(r->price));
            int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
            SendMessageW(list, LB_SETITEMDATA, row, id);
        }
        HideWithoutFreeCheats(dlg, ID_FM_FREE);
        RefreshFleaMoney(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND:
        switch (LOWORD(wp)) {
        case ID_FM_BUY: BuyItem(dlg, false); break;
        case ID_FM_FREE: BuyItem(dlg, true); break;
        case ID_FM_LIST: if (HIWORD(wp) == LBN_DBLCLK) BuyItem(dlg, false); break;
        case IDOK: case IDCANCEL: EndDialog(dlg, 0); break;
        }
        return TRUE;
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static Template &FleaMarketTemplate() {
    static Template t;
    t.Begin(TR_N(L"Flea Market"), 280, 250);
    t.Item(STATIC, SS_LEFT, 10, 8, 200, 12, ID_FM_MONEY, L"");
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 24, 260, 190, ID_FM_LIST, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 10, 224, 80, 16, ID_FM_BUY, TR_N(L"Buy"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 96, 224, 80, 16, ID_FM_FREE, TR_N(L"Get for free"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 190, 224, 80, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowFleaMarket(HWND owner) { DialogBoxIndirectParamW(Module, FleaMarketTemplate().Get(), owner, FleaProc, 0); }

// ---- Upgrades menu
enum { ID_UP_CHEATS = 300, ID_UP_FLEA, ID_UP_DICE, ID_UP_VILLAGERS, ID_UP_STORE, ID_UP_HOUSE,
       ID_UP_PURCHASES, ID_UP_TIME, ID_UP_COUNTERS, ID_UP_FAMILY, ID_UP_ACH, ID_UP_APPEARANCE, ID_UP_SERVICES, ID_UP_PICK,
       ID_UP_STORY, ID_UP_CUSTOM };
static void ShowAppearance(HWND owner);
static void ShowAchievements(HWND owner);
static int AchievementsUnlocked();
static const int kAchievementTotal = 12;  // ACH_COUNT, patcher_achievements.inc
static void ShowFamily(HWND owner);
static int gFamilyAction;
static void ShowStoreCheats(HWND owner);
static void ShowHouse(HWND owner);
static void ShowPurchases(HWND owner);
static void ShowServices(HWND owner);
static void ShowTime(HWND owner);
static int GenerationNumber();
static int OldestEverAge();
static const int RollTheDicePrice = 2000;  // VF2's "Roll the Dice (Random Event)", $2,000 (SPECIAL_ITEMS)
// Free with Free and Guaranteed Cheats; otherwise x the Prices slider (sliders.inc).
static int RollTheDiceCost() { return gFreeCheats ? 0 : SliderPrice(RollTheDicePrice); }
enum { PURCHASE_CANCELLED, PURCHASE_REFUSED, PURCHASE_REFUNDED };   // LogPurchase: a purchase that did not happen
static void LogPurchase(int what, const wchar_t *item, const wchar_t *detail, int price, const wchar_t *how,
                        int who = -1);
static bool RollPending;
static int gPickPending;             // Pick an Event (events.inc): the event to fire once the store's windows close
static bool gPickOverride;           // ... picked with the override ticked (events.inc)
static bool ShowPickEvent(HWND owner);
static bool PickAffordable(HWND owner);   // events.inc: false (told and logged) when the family cannot pay
static int ShowStory(HWND menu);  // story_page.inc: the menu button chosen there, or 0
static bool ShowCustomEvents(HWND owner);   // custom_events.inc

static bool SettingOn(const wchar_t *key, bool fallback);

// The priced buttons show the price they charge now (VV's story_bridge.h: "%s (%d,%03d tech points)..." from the live
// price): the Prices slider, "(free)" with Free and Guaranteed Cheats, as the Virtual Families 2 patcher's Story page.
static void DuMoney(wchar_t *out, int cap, long long amount);   // time_skip.inc: "$2,000"
static int PickAnEventCost();                                  // events.inc
static int CustomEventCost();                                  // custom_events.inc
static const wchar_t *DiceButtonText(wchar_t *out, int cap) {
    int price = RollTheDiceCost();
    wchar_t cost[48];
    DuMoney(cost, 48, price);
    if (price) swprintf(out, cap, TR(L"Roll the Dice (%ls): a Popup Event now"), cost);
    else wcscpy_s(out, cap, TR(L"Roll the Dice (free): a Popup Event now"));
    return out;
}
static const wchar_t *PickButtonText(wchar_t *out, int cap) {
    int price = PickAnEventCost();
    wchar_t cost[48];
    DuMoney(cost, 48, price);
    if (price) swprintf(out, cap, TR(L"Pick an Event (%ls)..."), cost);
    else wcscpy_s(out, cap, TR(L"Pick an Event (free)..."));
    return out;
}
static const wchar_t *CustomButtonText(wchar_t *out, int cap) {
    int price = CustomEventCost();
    wchar_t cost[48];
    DuMoney(cost, 48, price);
    if (price) swprintf(out, cap, TR(L"Custom Events (%ls)..."), cost);
    else wcscpy_s(out, cap, TR(L"Custom Events (free)..."));
    return out;
}

// Roll the Dice, bought as every Virtual Villagers purchase is (VV's one question, then the money, then "X
// completed."; the Villager Upgrades window's words): true when bought. Cancel and not enough money are logged.
static bool BuyRollTheDice(HWND dlg) {
    const wchar_t *title = TR_N(L"Upgrades Menu");
    int cost = RollTheDiceCost();
    wchar_t s[300], money[48];
    DuMoney(money, 48, cost);
    BuyQuestionText(s, 300, TR(L"Roll the Dice"), money);
    if (!AskOkCancel(dlg, s, title)) {
        LogPurchase(PURCHASE_CANCELLED, LOG_EN(L"Roll the Dice"), 0, cost, LOG_EN(L"Cancel on the price question"));
        return false;
    }
    if (CurrentMoney() < cost) {
        MessageTitled(dlg, TR_N(L"Not enough money."), title);
        swprintf(s, 300, LOG_EN(L"not enough money ($%.0f)"), CurrentMoney());
        LogPurchase(PURCHASE_REFUSED, LOG_EN(L"Roll the Dice"), 0, cost, s);
        return false;
    }
    swprintf(s, 300, TR(L"%ls completed."), TR(L"Roll the Dice"));
    MessageTitled(dlg, s, title);
    return true;
}

static INT_PTR CALLBACK UpgradesProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG:
        // Each page is a patch setting (Patches section of settings.ini,
        // written by the patcher); a page that is switched off is greyed out.
        EnableWindow(GetDlgItem(dlg, ID_UP_CHEATS), SettingOn(L"CheatUpgrades", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_VILLAGERS), SettingOn(L"CheatUpgrades", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_FLEA), SettingOn(L"FleaMarket", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_DICE), SettingOn(L"RollTheDice", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_PICK), SettingOn(L"PickAnEvent", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_CUSTOM), SettingOn(L"CustomEvents", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_STORE), SettingOn(L"CheatUpgrades", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_HOUSE), SettingOn(L"CheatUpgrades", true));
        // Time Controls is a patch of its own (the owner, 2026-12-03: as the Virtual Families 2 patcher's), no
        // longer part of Cheat Upgrades.
        EnableWindow(GetDlgItem(dlg, ID_UP_TIME), SettingOn(L"TimeControls", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_PURCHASES), SettingOn(L"SpecialUpgrades", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_SERVICES), SettingOn(L"SpecialUpgrades", true));
        {   // what each charges now: "$2,000" times the Prices slider, "(free)" with Free and Guaranteed Cheats
            wchar_t label[160];
            SetDlgItemTextW(dlg, ID_UP_DICE, DiceButtonText(label, 160));
            SetDlgItemTextW(dlg, ID_UP_PICK, PickButtonText(label, 160));
            SetDlgItemTextW(dlg, ID_UP_CUSTOM, CustomButtonText(label, 160));
        }
        EnableWindow(GetDlgItem(dlg, ID_UP_FAMILY), SettingOn(L"CheatUpgrades", true));
        EnableWindow(GetDlgItem(dlg, ID_UP_STORY), SettingOn(L"CheatUpgrades", true));
        // Clothing and Hairstyles gives any outfit or hairstyle for free: it also needs Free and Guaranteed Cheats.
        EnableWindow(GetDlgItem(dlg, ID_UP_APPEARANCE), SettingOn(L"CheatUpgrades", true) && gFreeCheats);
        {
            wchar_t s[96];
            swprintf(s, 96, TR(L"Generation: %d     Oldest Villager: %d     Achievements: %d/%d"), GenerationNumber(),
                     OldestEverAge(), AchievementsUnlocked(), kAchievementTotal);
            SetDlgItemTextW(dlg, ID_UP_COUNTERS, s);
        }
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND:
        switch (LOWORD(wp)) {
        case ID_UP_CHEATS: ShowCheats(dlg); break;
        case ID_UP_FLEA: ShowFleaMarket(dlg); break;
        case ID_UP_VILLAGERS: ShowVillagerCheats(dlg); break;
        case ID_UP_STORE: ShowStoreCheats(dlg); break;
        case ID_UP_HOUSE: ShowHouse(dlg); break;
        case ID_UP_PURCHASES: ShowPurchases(dlg); break;
        case ID_UP_SERVICES: ShowServices(dlg); break;
        case ID_UP_TIME: ShowTime(dlg); break;
        case ID_UP_ACH: ShowAchievements(dlg); break;
        case ID_UP_PICK:   // the money first, as Virtual Villagers' Pick Island Event; the event shows the game's dialog
            if (PickAffordable(dlg) && ShowPickEvent(dlg)) EndDialog(dlg, 0);
            break;
        case ID_UP_STORY:
            // Story / Cheat Upgrades: its Story buttons are this menu's own, clicked here once the page closes
            if (int next = ShowStory(dlg)) SendMessageW(dlg, WM_COMMAND, MAKEWPARAM(next, BN_CLICKED), 0);
            break;
        case ID_UP_CUSTOM: if (ShowCustomEvents(dlg)) EndDialog(dlg, 0); break;   // it pops up when the Upgrades menu closes
        case ID_UP_APPEARANCE: if (!FreeCheatsRefused(dlg)) ShowAppearance(dlg); break;
        case ID_UP_FAMILY:
            ShowFamily(dlg);
            if (gFamilyAction) EndDialog(dlg, 0);  // Evict / Adopt New Person leave the store
            break;
        case ID_UP_DICE:
            if (!BuyRollTheDice(dlg)) break;
            // The event shows the game's own dialog, so this one closes first.
            RollPending = true;
            EndDialog(dlg, 0);
            break;
        case IDOK: case IDCANCEL: EndDialog(dlg, 0); break;
        }
        return TRUE;
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static Template &UpgradesTemplate() {
    static Template t;
    t.Begin(TR_N(L"Upgrades Menu"), 220, 392);
    // two lines tall: at 125% and 150% the counters wrap to a second line (the font grows faster than the page)
    t.Item(STATIC, SS_LEFT, 10, 6, 200, 16, ID_UP_COUNTERS, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 24, 200, 18, ID_UP_CHEATS, TR_N(L"Cheat Upgrades: money, food, interest..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 46, 200, 18, ID_UP_VILLAGERS, TR_N(L"Villager Cheats: health, cures..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 68, 200, 18, ID_UP_STORE, TR_N(L"Store, Achievement and Collection Cheats..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 90, 200, 18, ID_UP_HOUSE, TR_N(L"House and Yard: trash, weeds, cleaning..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 112, 200, 18, ID_UP_TIME, TR_N(L"Time Controls: pause, speed..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 134, 200, 18, ID_UP_PURCHASES, TR_N(L"Special Upgrades: Food Club, Maid, Lucky Rock..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 156, 200, 18, ID_UP_SERVICES, TR_N(L"Services: Time Warp, Adoption, Career Training..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 178, 200, 18, ID_UP_FAMILY, TR_N(L"Family: marriage, babies, children..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 200, 200, 18, ID_UP_FLEA, TR_N(L"Flea Market..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 222, 200, 18, ID_UP_DICE, TR_N(L"Roll the Dice ($2,000): a Popup Event now"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 244, 200, 18, ID_UP_ACH, TR_N(L"Patcher Achievements..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 266, 200, 18, ID_UP_APPEARANCE, TR_N(L"Clothing and Hairstyles..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 288, 200, 18, ID_UP_PICK, TR_N(L"Pick an Event ($2,000)..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 310, 200, 18, ID_UP_STORY,
           TR_N(L"Story / Cheat Upgrades: set ages and needs, events..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 332, 200, 18, ID_UP_CUSTOM, TR_N(L"Custom Events ($2,000)..."));
    // VV's menu ending (the Origins Upgrades menu, vv5_task9_origins.rc:153-154; the owner, 2026-12-13): the line
    // "Press ESC to exit this menu." and a Cancel button (IDCANCEL, as Esc), 12 units below it, 6 above the edge.
    t.Item(STATIC, SS_CENTER, 10, 360, 200, 9, -1, TR_N(L"Press ESC to exit this menu."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 75, 372, 70, 14, IDCANCEL, TR_N(L"Cancel"));
    return t;
}
static void ShowUpgrades() { DialogBoxIndirectParamW(Module, UpgradesTemplate().Get(), GameWindow(), UpgradesProc, 0); }

// ---------------------------------------------------------------- vanilla bug fixes
// FIX: A CHEATED AGE BECOMES THE "OLDEST VILLAGER" RECORD.
// The game keeps the oldest age ever reached, in years, at 0x50C580 (CGameStats+0x20, saved with the
// village), and raises it in the aging step of AllVillagersTimeflowUpkeep (0x489EE4..0x489F07) to any
// villager's age. An age written by a cheat (e.g. a huge age set to make someone die) was recorded as
// is: one owner village read "Oldest Villager: 49999999". Now the record only rises when the villager
// AGED into it: their age before this step (age - the ticks just added, ebx, which every call in the
// step preserves) must already be within the record, or the new age must be a believable one (at most
// 150 years, above anything the mortality curves leave alive), so a new family's first villagers and
// every ordinary birthday, catch-up and Time Warp still count.
extern "C" int __cdecl OldestRecordAllowed(int age, int ticks) {
    int recorded = *(int *)0x50C580;
    int before = age - (ticks > 0 ? ticks : 0);
    return age / 20 <= 150 || before / 20 <= recorded;
}
__declspec(naked) static void OldestRecordDetour() {
    __asm {
        pushad
        push ebx                    // the ticks just added
        push dword ptr [edi]        // the villager's age now (edi = &age)
        call OldestRecordAllowed
        add esp, 8
        test eax, eax
        popad                       // does not change the flags
        jz skip
        mov eax, dword ptr ds:[0x50C580]
        push 0x489EE9               // the stock compare-and-record continues
        ret
    skip:
        mov edi, dword ptr [edi]    // as the stock code leaves it at 0x489F0D
        push 0x489F0D
        ret
    }
}
static bool InstallJump(unsigned site, const unsigned char *expected, int n, void *target);  // features.inc
static void InstallOldestRecordGuard() {
    static const unsigned char stock[] = { 0xA1, 0x80, 0xC5, 0x50, 0x00 };  // mov eax, [0x50C580]
    InstallJump(0x489EE4, stock, 5, (void *)&OldestRecordDetour);
}
// FIX: THE BANK CRASHES THE GAME WHEN THE FAMILY HAS ALMOST NO MONEY AND NOBODY EARNS PAY.
// The bank window's "Next 7 Days" chart (CBankingDlg 0x415300, its vtable slot 0x4B4508) scales its
// seven bars by the last day's projected balance (+0x6C, which the constructor 0x415630 computes at
// 0x4158A5..0x415B08): divisor = ftol(v6 / 5.0 + v6) (0x41531F..0x415332), kept at [esp+0x30]
// (0x415338) and used only by each bar's idiv (0x415392: height = int(value) * 140 / divisor). When
// the family has $0.423 or less and no member earns pay, the last day's projection stays under
// $0.834, the divisor is 0 and the idiv raises a divide error the game does not handle: it closes
// the moment the Bank button is clicked. Proved in Unicorn on the vanilla exe
// (tests/test_bank_chart_fix.py): $0, $0.39 and $0.423086 with no pay fault at 0x415392. Now a
// divisor of 0 is kept as 0x7FFFFFFF, so int(value) * 140 divides to 0 and every bar is drawn empty
// (no height); any other divisor is kept as the game computed it, so every other chart is drawn
// exactly as before. The detour replaces `mov [esp+0x30], eax; mov eax, [edi+0x70]` (0x415338,
// 7 bytes) and leaves every register, the flags and esp as those two instructions leave them at
// 0x41533F (edx, loaded at 0x415332, is not touched).
__declspec(naked) static void BankChartDivisorDetour() {
    __asm {
        pushfd                          // the flags, as the stock movs leave them
        test eax, eax
        jnz keep
        mov eax, 0x7FFFFFFF             // no divisor: every bar divides to 0
    keep:
        mov dword ptr [esp + 0x34], eax // [esp+0x30] under the pushed flags
        popfd
        mov eax, dword ptr [edi + 0x70] // the second stock instruction
        push 0x41533F
        ret
    }
}
static void InstallBankChartFix() {
    static const unsigned char stock[] = {
        0x89, 0x44, 0x24, 0x30,                    // mov dword ptr [esp + 0x30], eax
        0x8B, 0x47, 0x70 };                        // mov eax, dword ptr [edi + 0x70]
    InstallJump(0x415338, stock, sizeof stock, (void *)&BankChartDivisorDetour);
}
// FIX: A FAMILY WITH A DOG IS NEVER OFFERED THE PET TURTLE.
// The store's offer list (the specials draw, theStoreScene 0x449480) skips a
// pet the family already has. Its switch on the item (0x449511) sends Pet Cat
// (61) to 0x449573, Pet Dog (62) to 0x449597 and Pet Turtle (63) to 0x4495BC,
// and each tests the family pet's kind (pet +0x1BE0, as the drop handler sets
// it at 0x443DA0: cat 0, dog 1, turtle 2). The cat's test is kind == 0 and the
// dog's kind == 1, but the turtle's (0x4495D6) is also kind == 1, so with a
// dog the turtle is skipped and with a turtle it is still offered. Its
// compare's immediate (0x4495DC) becomes 2, the turtle's own kind. The whole
// compare and its jump are checked against the stock bytes first; anything
// else is left as it is.
static bool BytesAre(unsigned address, const unsigned char *expected, int n);  // features.inc
static bool WriteCode(unsigned address, const void *bytes, int n);              // features.inc
static void InstallPetTurtleOfferFix() {
    static const unsigned char stock[] = {
        0x83, 0xB8, 0xE0, 0x1B, 0x00, 0x00, 0x01,  // cmp dword ptr [eax + 0x1BE0], 1
        0x74, 0x07 };                              // je 0x4495E6 (not offered)
    static const unsigned char turtle = 0x02;
    if (BytesAre(0x4495D6, stock, sizeof stock))
        WriteCode(0x4495DC, &turtle, 1);
}
// FIX: A NEW PET SILENTLY REPLACES EVERY PET OF A SAVE THAT HOLDS MORE THAN ONE.
// The game's pet manager (0x513CC0) saves 30 pets, and All Three Pets at Once (vf1pets.dll) fills up to three of
// them. With that patch off, the original drop of a Pet Cat, Pet Dog or Pet Turtle (the drop handler 0x443DB4) asks
// "Replace your current pet?" (string 16, the question 0x41D1F0) only when pet 0 is there (PetExists(0), 0x443DBA),
// and then empties ALL thirty (CPetManager::Reset 0x434260) before the new pet: with pet 0 gone and others left, they
// all vanished without a word. Now any pet asks first: one pet asks the game's own question as before (it is exactly
// what happens); two or more ask in a Yes / No window (No the default) that says every one of them will go. No keeps
// them all, as the game's own No. Installed only while vf1pets.dll is not (it handles the drop itself, one kind at a
// time); a 1-pet family in pet 0 sees the original game exactly.
static const unsigned kPetManager = 0x513CC0, kPetFirst = 0x2BE4, kPetBytes = 0x2BD8;
static const int kPetPlaces = 30;
static int StockPets(int *kinds, int cap) {
    int n = 0;
    for (int s = 0; s < kPetPlaces; ++s) {
        const unsigned char *pet = (const unsigned char *)(kPetManager + kPetFirst + (unsigned)s * kPetBytes);
        if (!pet[0x1BE4]) continue;
        if (n < cap) kinds[n] = *(const int *)(pet + 0x1BE0);
        ++n;
    }
    return n;
}
// Replaces PetExists(0) (thiscall, ret 4): is there any pet at all?
static char __fastcall GuardAnyPet(void *, void *, int) {
    int kinds[1];
    return StockPets(kinds, 0) > 0 ? 1 : 0;
}
typedef int (__cdecl *QuestionFn)(void *owner, int text, int a, int b);
// Replaces the drop's question (cdecl): 0 goes on (empties every pet, then the new one), anything else keeps them.
static int __cdecl GuardReplaceQuestion(void *owner, int text, int a, int b) {
    int kinds[kPetPlaces];
    int n = StockPets(kinds, kPetPlaces);
    if (n > kPetPlaces) n = kPetPlaces;
    if (n <= 1) return ((QuestionFn)0x41D1F0)(owner, text, a, b);   // one pet: the game's own question
    wchar_t names[160];
    names[0] = 0;
    for (int i = 0; i < n; ++i) {
        if (i && i == n - 1) {
            wcscat_s(names, 160, L" ");
            wcscat_s(names, 160, TR(L"and"));
            wcscat_s(names, 160, L" ");
        } else if (i) {
            wcscat_s(names, 160, L", ");
        }
        wcscat_s(names, 160, PetName(kinds[i]));
    }
    wchar_t q[400];
    swprintf(q, 400, TR(L"Your family has %d pets (%ls). A new pet replaces ALL of them: every one of these %d pets "
                        L"will be gone. (All Three Pets at Once keeps them.)\n\nReplace all %d pets with the new one?"),
             n, names, n, n);
    LeaveFullscreen windowed;
    return ConfirmRisky(GameWindow(), q) ? 0 : 1;
}
static bool RedirectCall(unsigned site, unsigned stock, void *to);   // details_names.inc
static bool InstallPetReplaceGuard() {
    static const unsigned char drop[] = { 0x53, 0xB9, 0xC0, 0x3C, 0x51, 0x00 };   // push ebx (0); mov ecx, PetManager
    static const unsigned char ask[] = { 0x6A, 0x01, 0x53, 0x6A, 0x10, 0x57 };    // push 1; push ebx; push 16; push edi
    if (!BytesAre(0x443DB4, drop, sizeof drop) || !BytesAre(0x443DC3, ask, sizeof ask)) return false;
    unsigned char before[5];
    for (int i = 0; i < 5; ++i) before[i] = ((const unsigned char *)0x443DBA)[i];
    if (!RedirectCall(0x443DBA, 0x434720, (void *)&GuardAnyPet)) return false;
    if (RedirectCall(0x443DC9, 0x41D1F0, (void *)&GuardReplaceQuestion)) return true;
    WriteCode(0x443DBA, before, 5);                                   // both, or neither
    return false;
}
// FIX: "DRAG {HIM/HER} TO THE COMPUTER TO READ MESSAGE!" IS SHOWN WITH ITS PLACEHOLDER.
// Clicking the computer with nobody under the mouse (the house's mouse-down, 0x4470BC: the computer, object 0x20,
// under the click) shows the hint eString_DropPeepForEmail (id 0x3CD) through the hint line's setter 0x44E8C0
// (ecx 0x56B6F0: its 255-byte text first), which copies the string as it is: the player reads "{him/her}". The
// fix fills every "{a/b}" in the hint the setter made with the person's own word, a for a man and b for a woman (so
// a translation's "{le/la}" is filled the same way): the family member selected before the click ([gs +0x1B30C],
// which the click then clears at 0x4470CE; the detour at 0x4470C8 keeps it first), else the one family member at
// home; with no one to name, "him/her" without its braces. Only this one call (0x447100) goes through the fill.
static bool RedirectCall(unsigned site, unsigned stock, void *to);   // details_names.inc
typedef void (__thiscall *HintSetFn)(void *hint, int id, int arg);
static const HintSetFn HintSet = (HintSetFn)0x44E8C0;
static unsigned char *const HintLine = (unsigned char *)0x56B6F0;
static const int HintLineBytes = 0x100;
static int gDropHintPerson = -1;

// Each "{a/b}" in text (0-ended, cap bytes with its 0) becomes a (female 0), b (female 1) or "a/b" (female < 0).
// Any other brace ("{name}", or one never closed) is kept as it is.
static void FillSexChoices(char *text, int cap, int female) {
    char out[512];
    int n = 0;
    for (const char *p = text; *p && n < (int)sizeof out - 1;) {
        const char *close = *p == '{' ? strchr(p, '}') : 0;
        const char *slash = close ? (const char *)memchr(p, '/', (size_t)(close - p)) : 0;
        bool choice = slash && !memchr(slash + 1, '/', (size_t)(close - slash - 1)) &&
                      !memchr(p + 1, '{', (size_t)(close - p - 1));
        if (choice) {
            const char *from = female > 0 ? slash + 1 : p + 1;   // the woman's word, or the man's (or both)
            const char *to = female == 0 ? slash : close;
            while (from < to && n < (int)sizeof out - 1) out[n++] = *from++;
            p = close + 1;
            continue;
        }
        out[n++] = *p++;
    }
    if (n > cap - 1) n = cap - 1;
    memcpy(text, out, (size_t)n);
    text[n] = 0;
}

// The person the hint means: 0 a man, 1 a woman, -1 no one to name.
static int DropHintSex() {
    int who = gDropHintPerson;
    if (who < 0 || who >= VillagerSlots || !VillagerPresent(who) || Villager(who)[0x13578]) {
        who = -1;
        for (int i = 0; i < VillagerSlots; ++i) {
            if (!VillagerPresent(i) || Villager(i)[0x13578]) continue;   // gone to college or boarding school
            if (who >= 0) return -1;                                        // more than one: no one to name
            who = i;
        }
        if (who < 0) return -1;
    }
    return *(int *)(Villager(who) + 0x2A38) == 1 ? 1 : 0;
}

static void __fastcall DropHintShow(void *hint, void *, int id, int arg) {
    HintSet(hint, id, arg);
    if (hint == HintLine) FillSexChoices((char *)HintLine, HintLineBytes, DropHintSex());
}

__declspec(naked) static void DropHintPersonDetour() {
    __asm {
        mov ecx, dword ptr [eax + 0x1B30C]   // the family member selected before this click (eax: the game state)
        mov gDropHintPerson, ecx
        mov ecx, dword ptr [eax + 0x1B308]   // the stock instruction
        push 0x4470CE
        ret
    }
}

static void InstallDropHintFix() {
    static const unsigned char stock[] = { 0x8B, 0x88, 0x08, 0xB3, 0x01, 0x00 };   // mov ecx, [eax + 0x1B308]
    static const unsigned char call[] = { 0x68, 0xCD, 0x03, 0x00, 0x00,              // push 0x3CD
                                          0xB9, 0xF0, 0xB6, 0x56, 0x00 };            // mov ecx, 0x56B6F0
    if (!BytesAre(0x4470F6, call, sizeof call)) return;
    if (RedirectCall(0x447100, 0x44E8C0, (void *)&DropHintShow))
        InstallJump(0x4470C8, stock, sizeof stock, (void *)&DropHintPersonDetour);
}
// FIX: A NEW FAMILY IS LOST IF THE GAME IS CLOSED WITHOUT QUITTING.
// The stock game saves when the intro story starts (CStoryScene::Activate
// calls theGameState::SaveCurrentGame), which is BEFORE anyone is adopted, and
// not again until its autosave comes due (AutoSaveGame 0x423920, every 600 real
// seconds, from theGame::GameUpdate each frame) or the player quits through the
// menu. Those saves are an empty
// game (live 2026-10-10: 108,718 of 111,000 bytes zero, no villager), so a game
// closed any other way reloads with nobody in it and shows "All of your little
// family members died". The same gap follows Start Over and Next Generation,
// which also adopt through CAdoptionScene.
// The fix saves right after the Adopt button has been handled
// (CAdoptionScene::HandleMessage, message 8 / button 1: the villager is marked
// present, named and paid by then), the way the game's own dialogs call
// SaveCurrentGame from their message handlers.
typedef void *(__cdecl *GameStateGetFn)();
typedef bool (__thiscall *SaveCurrentGameFn)(void *state);
static const GameStateGetFn GameStateGet = (GameStateGetFn)0x423660;
static const SaveCurrentGameFn SaveCurrentGame = (SaveCurrentGameFn)0x4238E0;
static unsigned *const AdoptionVtable = (unsigned *)0x4B6BD4;
static const int AdoptButtonId = 1;
static HandleMessageFn OriginalAdoptionHandleMessage;

static bool __fastcall AdoptionHandleMessage(void *scene, void *, int message, int param) {
    // Only installed when HookVtableSlot recorded the stock handler, so this
    // is never null in practice; with no stock handler there is nothing to call.
    if (!OriginalAdoptionHandleMessage)
        return false;
    bool result = OriginalAdoptionHandleMessage(scene, message, param);
    if (message == MessageButtonClicked && param == AdoptButtonId)
        SaveCurrentGame(GameStateGet());
    return result;
}

// Every vtable slot this DLL has replaced, with the game's original handler for
// it. A second install of a slot finds it already replaced and hands back the
// recorded original, so the caller's pointer is never left null.
struct VtableHook { unsigned *slot; unsigned original; };
static VtableHook VtableHooks[32];
static int VtableHookCount;

// True when value points into the game's own executable image. The stock
// handler of every slot this DLL hooks is game code, so anything outside the
// image is a pointer some other module put there.
static bool IsGameCode(unsigned value) {
    const BYTE *base = (const BYTE *)GetModuleHandleW(NULL);
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    return value >= (unsigned)base && value - (unsigned)base < nt->OptionalHeader.SizeOfImage;
}

// Replaces slot with replacement and returns true, writing the slot's previous
// value to *original. Refuses (returns false, changes nothing, writes nothing)
// in exactly these cases:
//   - the slot is already recorded by this DLL but now holds some other value
//     (someone replaced it after us);
//   - the slot holds the replacement but this DLL has no record of it;
//   - the slot is not recorded and holds a value that is not game code (a
//     foreign pointer), since a first install needs the stock game handler there;
//   - all 32 record entries are in use.
// A second install of a recorded slot whose value is still the replacement
// returns the recorded original.
static bool HookVtableSlot(unsigned *slot, void *replacement, unsigned *original) {
    for (int i = 0; i < VtableHookCount; i++) {
        if (VtableHooks[i].slot == slot) {
            if (*slot != (unsigned)replacement)
                return false;
            *original = VtableHooks[i].original;
            return true;
        }
    }
    if (*slot == (unsigned)replacement || !IsGameCode(*slot))
        return false;
    if (VtableHookCount == 32)
        return false;
    DWORD old;
    if (!VirtualProtect(slot, 4, PAGE_READWRITE, &old))
        return false;
    VtableHooks[VtableHookCount].slot = slot;
    VtableHooks[VtableHookCount].original = *slot;
    VtableHookCount++;
    *original = *slot;
    *slot = (unsigned)replacement;
    VirtualProtect(slot, 4, old, &old);
    return true;
}

// Refused (the stock Adopt handler stays in the slot, nothing is hooked) when
// HookVtableSlot refuses; nothing is logged in that case.
static void HookAdoptionSave() {
    bool hooked = HookVtableSlot(AdoptionVtable + StoreHandleMessageSlot,
                                 (void *)&AdoptionHandleMessage,
                                 (unsigned *)&OriginalAdoptionHandleMessage);
    if (!hooked) {
        // Refused: the stock Adopt handler stays in the slot. Return early and
        // leave everything unchanged; nothing is logged for a refusal.
        return;
    }
}

static bool SettingOn(const wchar_t *key, bool fallback) {
    InitSettingsPath();
    return GetPrivateProfileIntW(L"Patches", key, fallback ? 1 : 0, SettingsPath) != 0;
}

static bool ReadFreeCheatsSetting() {
    gFreeCheats = SettingOn(L"FreeAndGuaranteedCheats", false);
    return gFreeCheats;
}

// ---------------------------------------------------------------- Custom Save Folder
// The owner (2026-12-11): "Custom Save Folder Location for each of the games or all of them. The default location =
// Documents\LDW\(Game Name) but I would like players to have the ability to select their own locations." And: "all
// patchers MUST use the SAME APPROACH!" So this is the Virtual Villagers patcher's own companion, native/
// vvfp_save_folder copied byte for byte (data/save_folder_source.json), built as "VF1 Save Folder.dll": with a folder
// picked for this copy it makes that folder stand in for Documents in every Documents lookup of the process, all or
// none, so the game keeps making LDW\<exe name> inside it and every companion follows; when it cannot (a drive not
// connected, a folder that cannot be made), the game saves in Documents as the stock game, it is logged ("VF1 Save
// Folder Log.txt") and the player is told once.
// Started BEFORE WinMain, as the Virtual Villagers patcher starts it (its native/vvfp_startup): the loader stub's
// winmain_entry (tools/build_stub.py) replaces the C runtime's call to WinMain and calls VF1Fun_EarlyStartup below,
// so the companion is in place before the game first asks for Documents (the game makes Documents\LDW\<exe name>
// before theGame::Init: a live test, 2026-12-12) and before vf1gamelog.dll and every other companion. Only when its
// choice file, "VF1 Save Folder.txt", is beside it: with none, nothing is loaded and the game is the stock game. The patcher writes the file when a folder is picked
// (patcher/vf1_save_folder.py); changing the folder rewrites only that file.
static void LoadSaveFolderCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash || wcslen(path) + 32 >= MAX_PATH) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"VF1 Save Folder.txt");
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) return;   // no choice: the stock game
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"VF1 Save Folder.dll");
    HMODULE folder = LoadLibraryW(path);
    if (!folder) return;
    typedef void (__stdcall *StartupFn)(int game, unsigned int shipped);
    StartupFn startup = (StartupFn)GetProcAddress(folder, "VvfpStartup");
    if (startup) startup(0, 0);   // names no game: every patcher's copy reads only its own files
}

// ---------------------------------------------------------------- Keep the Game's Own Log (ldwLog.txt)
// Its own DLL, vf1gamelog.dll, installed beside this one only while the KeepGameLog setting is on (patcher/
// manifest.json). Loaded first, before every other companion, so the game's log writer is replaced before anything
// can write a line. This DLL only loads it; the log is that DLL's own (native/vf1gamelog/vf1gamelog.c).
static void LoadGameLogCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"vf1gamelog.dll");
    HMODULE gameLog = LoadLibraryW(path);
    if (!gameLog) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(gameLog, "VF1GameLog_Startup");
    if (startup) startup();   // not installed (another build of the game): the game keeps its own log as before
}

// ---------------------------------------------------------------- Fix Vanilla Game Bugs: SDL 2.0.3's window and mouse
// Two of the fixes are companions of their own, each a port of the Virtual Villagers Fun Patcher's (whose games ship
// the very same SDL2.dll): vf1winrestore.dll (a maximized or full screen window that comes back from the taskbar or
// an alt-tab no longer shows a frozen picture) and vf1fsmouse.dll (in full screen and in any window bigger than the
// game's 800x600 picture, the game reads the mouse where the pointer is). Both are installed beside this DLL only
// while Fix Vanilla Game Bugs is on, and started here (the window and its renderer already exist: ldwGame's
// constructor makes them); each checks SDL2.dll (and the game) itself and installs nothing when anything differs.
static void LoadFixCompanion(const wchar_t *name, const char *startupName) {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), name);
    HMODULE fix = LoadLibraryW(path);
    if (!fix) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(fix, startupName);
    if (startup) startup();   // not installed (another SDL2.dll or game): the game is as before
}

// ---------------------------------------------------------------- Up to 28 Children
// The feature is its own DLL, vf1kids.dll, installed beside this one only while the
// UpTo28Children setting is on (patcher/manifest.json). This DLL only loads it and asks it
// two numbers for the Family page; everything else is in vf1kids.dll.
typedef int (__cdecl *KidsIntFn)();
static KidsIntFn KidsChildren, KidsLimit;

static void LoadKidsCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"vf1kids.dll");
    HMODULE kids = LoadLibraryW(path);
    if (!kids) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(kids, "VF1Kids_Startup");
    if (!startup || !startup()) return;   // not installed: the game keeps its own six-child limit
    KidsChildren = (KidsIntFn)GetProcAddress(kids, "VF1Kids_Children");
    KidsLimit = (KidsIntFn)GetProcAddress(kids, "VF1Kids_Limit");
}

// All Three Pets at Once (setting AllThreePets): vf1pets.dll, beside this one. Its List / Remove / RemoveAll are kept
// only when it installed, so the Cheat Upgrades window's pet rows work only then (FillPets grays them out otherwise).
static void LoadPetsCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"vf1pets.dll");
    HMODULE pets = LoadLibraryW(path);
    if (!pets) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(pets, "VF1Pets_Startup");
    if (!startup || !startup()) return;   // not installed: the game's own one pet
    PetsList = (PetsListFn)GetProcAddress(pets, "VF1Pets_List");
    PetsRemove = (PetsRemoveFn)GetProcAddress(pets, "VF1Pets_Remove");
    PetsRemoveAll = (PetsRemoveAllFn)GetProcAddress(pets, "VF1Pets_RemoveAll");
    if (!PetsList || !PetsRemove || !PetsRemoveAll) PetsList = 0, PetsRemove = 0, PetsRemoveAll = 0;
}

// ---------------------------------------------------------------- Family History log
// The feature is its own DLL, vf1logs.dll, installed beside this one only while the FamilyHistory setting is
// on (patcher/manifest.json). It is loaded after vf1kids.dll, so it can chain the function entries that one
// hooked. This DLL only loads it and tells it about what it does itself (Divorce Spouse, Evict Family, Spawn
// Child, Adopt Outside Child, Roll the Dice, Boarding School); the log is that DLL's own.
typedef void (__cdecl *LogsEventFn)(int kind, int who, int parentA, int parentB);
static LogsEventFn LogsEvent;
enum { LOGS_DIVORCE = 1, LOGS_EVICT = 2, LOGS_SPAWN_CHILD = 3, LOGS_ADOPT_CHILD = 4, LOGS_ROLL_DICE = 5,
       LOGS_BOARDING_SCHOOL = 6, LOGS_REVIVED = 7, LOGS_PICK_EVENT = 9 };   // 8 is vf1skin.dll's

static void LogFamilyEvent(int kind, int who, int parentA = -1, int parentB = -1) {
    if (LogsEvent) LogsEvent(kind, who, parentA, parentB);
}

// The log's records of this DLL's own changes (vf1logs.cpp: Values changed, Cheat, Time Warp, Appearance changed,
// Conception's How, and a record of any other kind).
typedef void (__cdecl *LogsValuesFn)(int who, const wchar_t *how, const int *oldv, const int *newv, const wchar_t *more);
typedef void (__cdecl *LogsCheatFn)(int who, const wchar_t *what, const wchar_t *detail);
typedef void (__cdecl *LogsTimeWarpFn)(int cost, int units);
typedef void (__cdecl *LogsRecordFn)(const wchar_t *kind, int who, const wchar_t *lines);
// A record for a given save slot's log (Choose Time Skip Amount's end record after a load: time_skip.inc).
typedef void (__cdecl *LogsRecordSlotFn)(int slot, const wchar_t *kind, int who, const wchar_t *lines);
typedef void (__cdecl *LogsLookFn)(int who, int oldHead, int oldBody, int newHead, int newBody, int oldSex, int newSex,
                                   const char *how);
// The same with the gender presentation before and after (0 own look, 1 the other sex's look): VV's "Old gender
// presentation" / "New gender presentation" lines.
typedef void (__cdecl *LogsLookExFn)(int who, int oldHead, int oldBody, int newHead, int newBody, int oldSex,
                                     int newSex, int oldShown, int newShown, const char *how);
typedef void (__cdecl *LogsHowFn)(const wchar_t *how);
static LogsValuesFn LogsValues;
static LogsCheatFn LogsCheat;
static LogsTimeWarpFn LogsTimeWarp;
static LogsRecordFn LogsRecord;
static LogsRecordSlotFn LogsRecordSlot;
static LogsLookFn LogsLook;
static LogsLookExFn LogsLookEx;
static LogsHowFn LogsConceptionHow;

static bool LogOn() { return LogsEvent != 0; }

// A paid story purchase (Pick an Event, Roll the Dice, Custom Events, Choose Time Skip Amount) that did not happen,
// in the Family History log (the owner, 2026-12-06: everything is logged; the VV-to-VF porting audit, 2026-12-10).
// A delivered one keeps its own record (Pick an Event, Roll the Dice, Random Event, Time Warp / Time Skip).
//   Purchase cancelled  the player called it off: Cancel (or Esc), the window's X, No on a question
//   Purchase refused    it could not be bought (not enough money, kept out, cannot happen now): nothing charged
//   Purchase refunded   charged, then it could not happen: the same money given back
// `detail` is one more "Label: value" line (the event, the years), or 0; `who` the family member it was for (-1: none).
static void LogPurchase(int what, const wchar_t *item, const wchar_t *detail, int price, const wchar_t *how, int who) {
    if (!LogOn() || !LogsRecord) return;
    static const wchar_t *const kinds[] = { LOG_EN(L"Purchase cancelled"), LOG_EN(L"Purchase refused"),
                                            LOG_EN(L"Purchase refunded") };
    wchar_t lines[1024], line[400];
    swprintf(lines, 1024, LOG_EN(L"Item: %.200ls\n"), item);
    if (detail && detail[0]) {
        swprintf(line, 400, L"%.380ls\n", detail);
        wcsncat_s(lines, 1024, line, _TRUNCATE);
    }
    if (what == PURCHASE_REFUNDED && price > 0)
        swprintf(line, 400, LOG_EN(L"Price: $%d\nCharged: $%d, given back\n"), price, price);
    else
        swprintf(line, 400, LOG_EN(L"Price: $%d\nCharged: nothing\n"), price);
    wcsncat_s(lines, 1024, line, _TRUNCATE);
    swprintf(line, 400, LOG_EN(L"How: %.380ls\n"), how);
    wcsncat_s(lines, 1024, line, _TRUNCATE);
    LogsRecord(kinds[what], who, lines);
}

static const char *LikeNames();      // villager_upgrades.inc: the likes and dislikes lists, in English
static const char *DislikeNames();
static bool NameAt(const char *list, int index, char *out, int cap);

// Custom Stuff: the player's own word (vf1likes.dll) this person's like or dislike `index` is shown as; "" for the
// game's own.
static void OwnLikeText(int i, int dislike, int index, wchar_t *out, int cap) {
    typedef int (__cdecl *TextFn)(const void *villager, int dislike, int word, char *out, unsigned room);
    HMODULE m = GetModuleHandleW(L"vf1likes.dll");
    TextFn text = m ? (TextFn)GetProcAddress(m, "CustomLikes_Text") : 0;
    char word[20];
    out[0] = 0;
    if (index < 0 || !text || !text(Villager(i), dislike, index, word, sizeof word)) return;
    if (!MultiByteToWideChar(1252, 0, word, -1, out, cap)) out[0] = 0;
}

static LogSnap LogSnapOf(int i) {
    LogSnap s;
    s.v[0] = *(int *)(Villager(i) + 0x2A34);
    s.v[1] = *Stat(i, STAT_HEALTH);
    s.v[2] = *Stat(i, STAT_HAPPINESS);
    s.v[3] = *Stat(i, STAT_ENERGY);
    s.v[4] = Fed(i);
    for (int k = 0; k < 3; ++k) {
        s.likes[k] = ((int *)(Villager(i) + 0x13620))[k];
        s.dislikes[k] = ((int *)(Villager(i) + 0x1362C))[k];
        OwnLikeText(i, 0, s.likes[k], s.own[0][k], 20);     // now: a removed one's word is gone afterwards
        OwnLikeText(i, 1, s.dislikes[k], s.own[1][k], 20);
    }
    return s;
}

// "running, dancing" (the game's English names, or the player's own words), or "(none)".
static void LogListText(wchar_t *out, int cap, const int *list, const wchar_t (*own)[20], const char *names) {
    out[0] = 0;
    for (int k = 0; k < 3; ++k) {
        char name[48];
        if (list[k] < 0 || !NameAt(names, list[k], name, sizeof name)) continue;
        wchar_t w[48];
        int n = 0;
        for (; name[n] && n < 47; ++n) w[n] = (wchar_t)(unsigned char)name[n];
        w[n] = 0;
        if (own[k][0]) wcscpy_s(w, own[k]);
        if (out[0]) wcscat_s(out, cap, LOG_EN(L", "));
        wcscat_s(out, cap, w);
    }
    if (!out[0]) wcscpy_s(out, cap, LOG_EN(L"(none)"));
}

static void LogListChange(wchar_t *out, int cap, const wchar_t *label, const LogSnap &before, const LogSnap &after,
                          int dislikes) {
    const int *was = dislikes ? before.dislikes : before.likes, *now = dislikes ? after.dislikes : after.likes;
    const char *names = dislikes ? DislikeNames() : LikeNames();
    if (was[0] == now[0] && was[1] == now[1] && was[2] == now[2]) return;
    wchar_t a[200], b[200], line[460];
    LogListText(a, 200, was, before.own[dislikes], names);
    LogListText(b, 200, now, after.own[dislikes], names);
    swprintf(line, 460, LOG_EN(L"%ls: %ls -> %ls\n"), label, a, b);
    wcscat_s(out, cap, line);
}

// A family member's values, likes and dislikes now against `before` ("Values changed"; nothing when nothing changed),
// with `more` lines ("Cost: $1750") and how it was done.
static void LogValues(int who, const wchar_t *how, const LogSnap &before, const wchar_t *more) {
    if (!LogsValues || who < 0 || who >= VillagerSlots) return;
    LogSnap now = LogSnapOf(who);
    wchar_t extra[1200];
    extra[0] = 0;
    LogListChange(extra, 1200, LOG_EN(L"Likes"), before, now, 0);
    LogListChange(extra, 1200, LOG_EN(L"Dislikes"), before, now, 1);
    if (more) wcscat_s(extra, 1200, more);
    LogsValues(who, how, before.v, now.v, extra);
}

static void LogCheat(int who, const wchar_t *what, const wchar_t *detail) {
    if (LogsCheat && detail && detail[0]) LogsCheat(who, what, detail);
}

// Change Appearance's new head or body ("Appearance changed"), when either changed.
static void LogLook(int who, int oldHead, int oldBody, const char *how) {
    if (!LogsLook || who < 0 || who >= VillagerSlots) return;
    int head = *(int *)(Villager(who) + 0x2A60), body = *(int *)(Villager(who) + 0x2A64);
    if (head == oldHead && body == oldBody) return;
    int sex = *(int *)(Villager(who) + 0x2A38);
    LogsLook(who, oldHead, oldBody, head, body, sex, sex, how);
}

// "Money: $100 -> $10100" (and the same for food and the rest) when it changed, onto `out`.
static void LogChangeLine(wchar_t *out, int cap, const wchar_t *format, long long before, long long now) {
    if (before == now) return;
    wchar_t line[160];
    swprintf(line, 160, format, before, now);
    wcscat_s(out, cap, line);
}

static void LoadLogsCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"vf1logs.dll");
    HMODULE logs = LoadLibraryW(path);
    if (!logs) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(logs, "VF1Logs_Startup");
    if (!startup || !startup()) return;   // not installed: no log, the game is unchanged
    LogsEvent = (LogsEventFn)GetProcAddress(logs, "VF1Logs_Event");
    LogsValues = (LogsValuesFn)GetProcAddress(logs, "VF1Logs_ValuesEx");
    LogsCheat = (LogsCheatFn)GetProcAddress(logs, "VF1Logs_Cheat");
    LogsTimeWarp = (LogsTimeWarpFn)GetProcAddress(logs, "VF1Logs_TimeWarp");
    LogsRecord = (LogsRecordFn)GetProcAddress(logs, "VF1Logs_Record");
    LogsRecordSlot = (LogsRecordSlotFn)GetProcAddress(logs, "VF1Logs_RecordSlot");
    LogsLook = (LogsLookFn)GetProcAddress(logs, "VF1Logs_AppearanceChanged");
    LogsLookEx = (LogsLookExFn)GetProcAddress(logs, "VF1Logs_AppearanceChangedEx");
    LogsConceptionHow = (LogsHowFn)GetProcAddress(logs, "VF1Logs_ConceptionHow");
}

// ---------------------------------------------------------------- Family Members Have Last Names
// The feature is its own DLL, vf1last.dll, installed beside this one only while the LastNames setting is on
// (patcher/manifest.json). It is loaded after vf1kids.dll and BEFORE vf1logs.dll: the Family History log chains the
// same calls around it, so every record names a person with the last name just given. This DLL tells it about the
// people its own windows make (Spawn Child, Adopt Outside Child, the same-sex wedding's spouse) before the log hears
// of them.
typedef int (__cdecl *LastGiveFn)(int slot, int how, int a, int b);
static LastGiveFn LastGive;
enum { LAST_BORN = 1, LAST_SPOUSE = 2, LAST_ADOPTED = 3, LAST_FOUNDER = 4 };

static void GiveLastName(int slot, int how, int a = -1, int b = -1) {
    if (LastGive) LastGive(slot, how, a, b);
}

static void LoadLastNamesCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"vf1last.dll");
    HMODULE last = LoadLibraryW(path);
    if (!last) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(last, "VF1Last_Startup");
    if (!startup || !startup()) return;   // not installed: names stay as the game makes them
    LastGive = (LastGiveFn)GetProcAddress(last, "VF1Last_Give");
}

// ---------------------------------------------------------------- Revive a Family Member
// The feature is its own DLL, vf1revive.dll, installed beside this one only while the Revive setting is on
// (patcher/manifest.json). It is loaded after vf1logs.dll (it chains the same two ReportDeath calls). It takes the
// snapshots and brings a person back; this DLL shows the Family page's list, charges the price and logs the revival.
typedef int (__cdecl *ReviveCountFn)();
typedef int (__cdecl *ReviveInfoFn)(int i, int *out);
typedef const char *(__cdecl *ReviveNameFn)(int i);
typedef int (__cdecl *ReviveDoFn)(int i, int *how);
static ReviveCountFn ReviveCount;
static ReviveInfoFn ReviveInfo;
static ReviveNameFn ReviveName;
static ReviveDoFn ReviveDo;

static void LoadReviveCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"vf1revive.dll");
    HMODULE revive = LoadLibraryW(path);
    if (!revive) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(revive, "VF1Revive_Startup");
    if (!startup || !startup()) return;   // not installed: no snapshots, no Revive button
    ReviveCount = (ReviveCountFn)GetProcAddress(revive, "VF1Revive_Count");
    ReviveInfo = (ReviveInfoFn)GetProcAddress(revive, "VF1Revive_Info");
    ReviveName = (ReviveNameFn)GetProcAddress(revive, "VF1Revive_Name");
    ReviveDo = (ReviveDoFn)GetProcAddress(revive, "VF1Revive_Revive");
    if (!ReviveCount || !ReviveInfo || !ReviveName || !ReviveDo) ReviveCount = 0;
}

// ---------------------------------------------------------------- Skin Tones
// The feature is its own DLL, vf1skin.dll, installed beside this one only while the SkinTones setting is on
// (patcher/manifest.json). It is loaded after vf1revive.dll (it chains the same theGameState Load and Save slots and
// the conception call vf1logs.dll chains). It draws everybody in their tone and keeps the tones; this DLL only offers
// Change Appearance's skin tone row (Villager Cheats, above).
static void LoadSkinCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"vf1skin.dll");
    HMODULE skin = LoadLibraryW(path);
    if (!skin) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(skin, "VF1Skin_Startup");
    if (!startup || !startup()) return;   // not installed: nobody is toned and the row stays disabled
    SkinGet = (SkinGetFn)GetProcAddress(skin, "VF1Skin_Get");
    SkinSet = (SkinSetFn)GetProcAddress(skin, "VF1Skin_Set");
    SkinReset = (SkinResetFn)GetProcAddress(skin, "VF1Skin_Reset");
    if (!SkinGet || !SkinSet || !SkinReset) SkinSet = 0;
}

// ---------------------------------------------------------------- Render Unicode with In-Game Fonts / Use Unicode Font
// Each is its own DLL, installed beside this one only while its setting is on (patcher/manifest.json): vf1text.dll
// (RenderUnicodeInGameFonts) or vf1font.dll (UseUnicodeFont, the same source built to draw every letter with the
// chosen font). The two settings cannot both be on; if both were, only vf1text.dll is loaded. This DLL only loads
// it; typing, storing and drawing text are that DLL's.
static void LoadTextCompanion(const wchar_t *name) {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), name);
    HMODULE text = LoadLibraryW(path);
    if (!text) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(text, "VF1Text_Startup");
    if (!startup || !startup()) return;   // not installed (a site already changed): the game draws text as before
    // One character limit for every name box: the whole names (text_names.inc)
    TextFullName = (TextFullNameFn)GetProcAddress(text, "VF1Text_FullName");
    TextStoreName = (TextStoreNameFn)GetProcAddress(text, "VF1Text_StoreName");
    TextActive = (TextActiveFn)GetProcAddress(text, "VF1Text_UnicodeTextActive");
    TextFlushNames = (TextFlushNamesFn)GetProcAddress(text, "VF1Text_FlushNames");
    // Full Names on the Details Screen: the Details box's name drawn whole (details_names.inc)
    TextDrawWholeName = (TextWholeNameFn)GetProcAddress(text, "VF1Text_DrawWholeName");
}

// ---------------------------------------------------------------- Translations
// Its own DLL, vf1tr.dll, installed beside this one only while the Translations setting is on (patcher/
// manifest.json). Loaded last, after vf1text.dll / vf1font.dll, so it can tell whether the game draws UTF-8. It
// changes no hook of this DLL or of the others: it sets the string table's own override pointers (see
// native/vf1tr/vf1tr.c). This DLL only loads it.
static void LoadTranslationsCompanion() {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"vf1tr.dll");
    HMODULE tr = LoadLibraryW(path);
    if (!tr) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(tr, "VF1Tr_Startup");
    if (startup) startup();   // not installed: the game stays in English
}

// "This family already has six children." -- or the 28 when Up to 28 Children is installed.
static const wchar_t *FamilyFullText() {
    return KidsLimit ? TR(L"This family has no room for another child (28 at most).")
                     : TR(L"This family already has six children.");
}

#include "features.inc"
#include "sliders.inc"
#include "resizable.inc"
#include "events.inc"
#include "money_events.inc"
#include "ingame_popup.inc"
#include "custom_events.inc"
#include "more_events.inc"
#include "outfits.inc"
#include "event_mail.inc"
#include "store_keys.inc"
#include "clipboard.inc"
#include "details_names.inc"
#include "pages.inc"
#include "family.inc"
#include "tree_names.inc"
#include "money_box.inc"
#include "family_page.inc"
#include "villager_upgrades.inc"
#include "story_page.inc"
#include "songs.inc"
#include "labels.inc"
#include "computer.inc"
#include "appearance_page.inc"
#include "looks_page.inc"
#include "services.inc"
#include "time_skip.inc"
#include "patcher_achievements.inc"
#include "pickups.inc"
#include "details_upgrades.inc"
#include "custom_event_effects.inc"

// ---------------------------------------------------------------- hooks
static bool __fastcall StoreHandleMessage(void *scene, void *, int message, int param) {
    if (message == MessageButtonClicked && param == UpgradesButtonId) {
        RollPending = false;
        gPickPending = 0;
        gPickOverride = false;
        gCustomPending = 0;
        gFamilyAction = 0;
        {
            LeaveFullscreen windowed;
            ShowUpgrades();
        }
        if (RollPending) {
            RollPending = false;
            int cost = RollTheDiceCost();
            MoneyAdjust(Money, (float)-cost, false);
            if (!FireEvent(IslandEventsGet(), scene)) {
                MoneyAdjust(Money, (float)cost, false);
                LogPurchase(PURCHASE_REFUNDED, LOG_EN(L"Roll the Dice"), 0, cost, LOG_EN(L"no Popup Event could happen now"));
                wchar_t s[140];
                swprintf(s, 140, TR(L"No Popup Event can happen right now, so the dice weren't rolled. Your $%d was refunded."), cost);
                Message(GameWindow(), s);
            } else {
                LogFamilyEvent(LOGS_ROLL_DICE, -1, cost);   // after the event it fired
            }
        }
        if (gPickPending) {
            int picked = gPickPending;
            gPickPending = 0;
            FirePickedEvent(scene, picked);
        }
        if (gCustomPending) {
            int picked = gCustomPending - 1;
            gCustomPending = 0;
            PlayCustomEvent(scene, picked);   // in the game's own popup (ingame_popup.inc)
        }
        if (gFamilyAction) {
            OpenNewFamilyAdoption(scene, gFamilyAction);
            gFamilyAction = 0;
        }
        return false;
    }
    return OriginalHandleMessage(scene, message, param);
}

static void HookStoreHandleMessage() {
    unsigned *slot = StoreVtable + StoreHandleMessageSlot;
    if (*slot == (unsigned)&StoreHandleMessage)
        return;
    OriginalHandleMessage = (HandleMessageFn)*slot;
    DWORD old;
    if (VirtualProtect(slot, 4, PAGE_READWRITE, &old)) {
        *slot = (unsigned)&StoreHandleMessage;
        VirtualProtect(slot, 4, old, &old);
    }
}

static void AddUpgradesButton(void *scene) {
    void *button = GameNew(0x14);
    if (!button)
        return;
    void *grid = GetImageGrid(GraphicsGet(), DoneButtonImage);
    ldwPoint pos = { DoneButtonX, DoneButtonY };
    ButtonCtor(button, UpgradesButtonId, grid, pos, scene, false);
    void *font = *(void **)StringsGet();
    unsigned colour = *ButtonTextColour;
    ButtonSetText(button, TR_A(60, "Upgrades"), colour, colour, colour, font);
    int width = ButtonGetWidth(button);
    ButtonSetPos(button, DoneButtonX + width + 12, DoneButtonY);
    AddControl(scene, button);
}

// Called once per frame, from theGame::GameUpdate's vtable slot, before the
// real GameUpdate runs (ldwGame::Run 0x402CC0 calls GameUpdate then GameDraw
// each pass of its main loop). Periodic features hang off this.
extern "C" __declspec(dllexport) void __cdecl VF1Fun_Tick() {
    ApplyEveryEventCanHappen();   // events.inc: once, as soon as the game's event list exists
    ApplyStockContentFilters();   // custom_events.inc: once, as soon as the game's event list exists
    FeaturesTick();
}

// Called once at startup, from theGame::Init's vtable slot, before the real
// Init runs. Only plain memory writes here: the game is not set up yet.
// Called by the loader stub before WinMain (winmain_entry): only the save folder companion starts here; everything
// else waits for VF1Fun_Startup at theGame::Init, as before. Reads nothing of the game's.
extern "C" __declspec(dllexport) void __cdecl VF1Fun_EarlyStartup() {
    LoadSaveFolderCompanion();
}

extern "C" __declspec(dllexport) void __cdecl VF1Fun_Startup() {
    InitSettingsPath();
    if (SettingOn(L"KeepGameLog", false))   // first: before anything can write a line of the game's log
        LoadGameLogCompanion();
    float rate = ReadSetting(L"InterestRate", -1.f);
    if (rate >= 1 && rate <= 11)
        ApplyInterestRate(rate);
    ReadFreeCheatsSetting();
    InstallFeatureHooks();
    ReadEveryEventCanHappen();    // events.inc: the Random Event the game switches off (#4)
    ApplyEveryEventCanHappen();
    ReadContentFilters();         // custom_events.inc: the stock events the Content Filters keep out
    InstallMoreEvents();          // more_events.inc: the natural events' two call sites (setting MoreEvents)
    InstallEventMail();           // event_mail.inc: picked e-mails wait on the computer (after InstallMoreEvents)
    ApplyStockContentFilters();
    InstallDifficultySliders();      // sliders.inc: before the bank's rate is applied below
    InstallMoneyScaledEvents(SettingOn(L"EventsScaleWithMoney", false));   // money_events.inc
    if (SettingOn(L"VF2Songs", true))
        InstallVF2Songs();
    if (SettingOn(L"CheatUpgrades", true))
        InstallFamilyHooks();
    if (SettingOn(L"FraternalTwins", false))
        InstallFraternalTwins(SettingOn(L"CheatUpgrades", true));
    gPrivateRomantic = SettingOn(L"PrivateRomanticTime", true);
    bool behaviorLabels = SettingOn(L"BehaviorLabelVariants", true);
    InstallBehaviorLabelVariants(behaviorLabels, gPrivateRomantic);
    if (behaviorLabels)  // VF2 keeps the computer's 50:50 under the setting that holds its labels
        InstallComputerFiftyFifty();
    gClampResources = SettingOn(L"ClampMoneyAndFood", true);
    gOlderPregnancies = SettingOn(L"AllowOlderPregnancies", true);
    InstallChanceHook(gOlderPregnancies || SettingOn(L"CheatUpgrades", true));  // always: one pregnancy per house
    if (gOlderPregnancies || gPrivateRomantic)
        InstallCooldownRule();
    if (gOlderPregnancies)  // VF2: Next Generation at 60 is part of Allow Older Pregnancies
        InstallNextGenerationGate();
    if (rate >= 1 && rate <= 11)
        gCheatInterestPercent = rate;
    ApplyEffectiveInterest();
    // Sharp Full Screen Picture (AI 4K Filter): vf1sharp.dll draws the game's finished picture itself, at whatever size
    // the window is (Big Game Window's 1024x768 below, or the game's 800x600). Started before vf1fsmouse.dll, which
    // then asks it where the picture is in the window.
    if (SettingOn(L"SharpPicture", false))
        LoadFixCompanion(L"vf1sharp.dll", "VF1SharpPicture_Startup");
    if (SettingOn(L"FixVanillaGameBugs", true)) {
        LoadFixCompanion(L"vf1winrestore.dll", "VF1WindowRestore_Startup");
        LoadFixCompanion(L"vf1fsmouse.dll", "VF1FullscreenMouse_Startup");
        HookAdoptionSave();
        InstallPowerFailureFix();
        InstallOldestRecordGuard();
        InstallBankChartFix();
        InstallPetTurtleOfferFix();
        InstallOutfitPictureFix();
        InstallDropHintFix();
        InstallExactPickups();        // pickups.inc
        InstallCollectAgainText();    // pickups.inc
    }
    if (SettingOn(L"AllChildrenCollectTogether", false))   // pickups.inc
        InstallCollectTogether();
    if (SettingOn(L"AllThreePets", false))   // after the pet turtle fix: it replaces the store checks that fix touches
        LoadPetsCompanion();
    if (SettingOn(L"PetFixes", true))        // picking pets up, the view moving along, their click sounds
        LoadFixCompanion(L"vf1petfix.dll", "VF1PetFix_Startup");
    // Fix Vanilla Game Bugs: a new pet never empties a save's pets without asking. Not with vf1pets.dll installed (it
    // owns the same two calls and replaces one kind only).
    if (SettingOn(L"FixVanillaGameBugs", true) && !PetsList)
        InstallPetReplaceGuard();
    // Big Game Window (1024x768): vf1bigwindow.dll opens the game's window at 1024x768 and gives it back that size
    // after full screen, with Sharp Full Screen Picture on or off. After vf1fsmouse.dll: it installs nothing unless
    // that mouse fix is installed (the mouse would be off in a window bigger than the game's 800x600 picture).
    if (SettingOn(L"BigGameWindow", true))
        LoadFixCompanion(L"vf1bigwindow.dll", "VF1BigWindow_Startup");
    if (SettingOn(L"ScrollableItemSlots", false))  // after the outfit pictures: it borrows two of their functions
        LoadSlotsCompanion();
    if (SettingOn(L"StoreRefreshKey", true))
        InstallStoreRefreshKey();
    if (SettingOn(L"UpTo28Children", false))
        LoadKidsCompanion();
    // Custom Stuff: Your Own Names: vf1custom.dll reads the player's lists beside it. vf1last.dll asks it for the last
    // names; empty or missing lists change nothing.
    if (SettingOn(L"CustomNames", true))
        LoadFixCompanion(L"vf1custom.dll", "VF1Custom_Startup");
    // Custom Stuff: Your Own Likes and Dislikes: vf1likes.dll reads the player's list beside it; with an empty or missing
    // one, nobody new gets one.
    if (SettingOn(L"CustomLikes", true))
        LoadFixCompanion(L"vf1likes.dll", "VF1Likes_Startup");
    if (SettingOn(L"LastNames", false))       // after vf1kids.dll, before vf1logs.dll: the log sees the last names
        LoadLastNamesCompanion();
    if (SettingOn(L"FamilyHistory", false))   // after vf1kids.dll: it chains that DLL's hooks
        LoadLogsCompanion();
    if (SettingOn(L"Revive", false))          // after vf1logs.dll: it chains the same two calls
        LoadReviveCompanion();
    if (SettingOn(L"SkinTones", false))       // after vf1revive.dll: it chains the same vtable slots
        LoadSkinCompanion();
    if (SettingOn(L"OriginalLooks", true))      // after the companions it tells: it looks them up when it needs them
        LoadLooksCompanion(L"vf1origlook.dll", "VF1OrigLook_Startup");
    if (SettingOn(L"ChangeSexAndGender", false))
        LoadLooksCompanion(L"vf1gender.dll", "VF1Gender_Startup");
    if (SettingOn(L"DetailsUpgrades", true)) {   // details_upgrades.inc: the Details screen's Upgrades button
        InstallDetailsUpgrades();
        LoadHeadLookCompanion();
    }
    if (SettingOn(L"RenderUnicodeInGameFonts", false))
        LoadTextCompanion(L"vf1text.dll");
    else if (SettingOn(L"UseUnicodeFont", false))
        LoadTextCompanion(L"vf1font.dll");
    if (SettingOn(L"CopyPasteInTextBoxes", true))   // after the text DLLs: a paste follows their rules when installed
        InstallClipboard();
    if (SettingOn(L"FullNamesOnDetailsScreen", true))   // after the text DLLs: with one installed, only the wider box
        InstallDetailsNames();
    InstallTreeNames();                      // the Family Tree's last names on a second line (owner, 2026-12-08)
    InstallMoneyBox();                       // money too wide for its box: no cents (owner, 2026-12-28)
    if (SettingOn(L"Translations", false))   // last: after the text companions
        LoadTranslationsCompanion();
    // HD Graphics (the Upscaling tab; "Sharp Picture.ini" HDScale): vf1sharp.dll's HD renderer starts after every
    // other companion, so Skin Tones' hook on the game's blitter is in place for it to follow, and still before the
    // game's own Init, so every picture the game loads is met by it. Off (no HDScale): it does nothing.
    if (SettingOn(L"SharpPicture", false)) {
        HMODULE sharp = GetModuleHandleW(L"vf1sharp.dll");
        typedef int (__cdecl *StartHdFn)();
        StartHdFn startHd = sharp ? (StartHdFn)GetProcAddress(sharp, "VF1SharpPicture_StartHD") : 0;
        if (startHd) startHd();
    }
}

extern "C" __declspec(dllexport) void __cdecl VF1Fun_StoreCreated(void *scene) {
    HookStoreHandleMessage();
    AddUpgradesButton(scene);
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        Module = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
