"""vf1fun.dll's own Win32 windows (the Upgrades menu and its pages), made for real with the Windows dialog manager.

A small harness built with native/build.bat's MSVC settings includes native/vf1fun/vf1fun.cpp and takes each
page's in-memory dialog template (the same Template the DLL hands DialogBoxIndirectParamW). Each page is created
with CreateDialogIndirectParamW and a stand-in dialog procedure (the real ones read the game's memory):

* every control the page's code adds is in the template (DLGTEMPLATE.cdit equals the controls written; a
  hand-written count once said 29 for the Family page's 31 controls, so Windows made only the first 29 and the page
  had no Evict Family and no Close button), and Windows makes every one of them, Close (IDOK) included;
* every control lies inside the page, in dialog units and in pixels at 100%, 125% and 150% (96, 120 and 144 DPI:
  the dialog font's base units at that DPI) and in the window Windows really made at this machine's DPI;
* the controls that show names (the Family page's Name box and family line, the Services, Villager Cheats and
  Clothing and Hairstyles name lists) draw Cuneiform and the other scripts, not the empty "missing letter" box:
  each control is drawn (WM_PRINTCLIENT) with a name and compared with the same control drawing two code points no
  font has. With the dialog font alone (the old way) Cuneiform IS drawn as missing boxes, so the check can see it;
* the Name box is still a plain EDIT control, not subclassed, with the same text limit, and it keeps a pasted
  supplementary-plane name exactly (copy and paste are the EDIT control's own).

It needs the Visual Studio 2026 toolchain (vcvars32.bat), so the tests skip elsewhere."""
import os
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>

struct Page { const char *name; Template &(*get)(); };
static const Page kPages[] = {
    { "Upgrades Menu", UpgradesTemplate }, { "Cheat Upgrades", CheatsTemplate },
    { "Villager Cheats", VillagerCheatsTemplate }, { "Flea Market", FleaMarketTemplate },
    { "Store Cheats", StoreCheatsTemplate }, { "House and Yard", HouseTemplate },
    { "Special Upgrades", PurchasesTemplate }, { "Time Controls", TimeTemplate },
    { "Family", FamilyTemplate }, { "Clothing and Hairstyles", AppearanceTemplate },
    { "Services", ServicesTemplate }, { "Patcher Achievements", AchievementsTemplate },
    { "Revive a Family Member", ReviveTemplate }, { "Pick an Event", PickEventTemplate },
    { "Story / Cheat Upgrades", StoryTemplate }, { "Owned Upgrades", OwnedUpgradesTemplate },
    { "Custom Events", CustomEventsTemplate }, { "Write an Event", CeWriterTemplate }, { "Answer", CeAnswerTemplate },
    { "Outcome", CeOutcomeTemplate },
};

struct Ctl { short x, y, cx, cy; WORD id, cls; };
static int gFail;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); ++gFail; } } while (0)

// Walks the template the way the dialog manager reads it; returns the number of controls found in its words.
static int Walk(Template &t, Ctl *out, int max, wchar_t *face) {
    const WORD *w = (const WORD *)t.Get();
    int n = sizeof(DLGTEMPLATE) / 2;
    n += 2;                                   // menu, class
    while (w[n++]) {}                         // title
    n++;                                      // point size
    int f = 0; while ((face[f] = w[n++]) != 0) ++f;
    int k = 0;
    while (n < t.Size()) {
        if (n % 2) ++n;
        const DLGITEMTEMPLATE *it = (const DLGITEMTEMPLATE *)(w + n);
        n += sizeof(DLGITEMTEMPLATE) / 2;
        WORD cls = w[n] == 0xFFFF ? w[n + 1] : 0;
        n += 2;
        while (w[n++]) {}
        n++;                                  // creation data
        if (k < max) { out[k].x = it->x; out[k].y = it->y; out[k].cx = it->cx; out[k].cy = it->cy; out[k].id = it->id; out[k].cls = cls; }
        ++k;
    }
    return k;
}

static INT_PTR CALLBACK Stand(HWND, UINT msg, WPARAM, LPARAM) { return msg == WM_INITDIALOG; }

static BOOL CALLBACK CountChild(HWND, LPARAM p) { ++*(int *)p; return TRUE; }

static void BaseUnits(const wchar_t *face, int pt, int dpi, int *bx, int *by) {
    HDC dc = CreateCompatibleDC(0);
    HFONT font = CreateFontW(-MulDiv(pt, dpi, 72), 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, 0, 0, face);
    HGDIOBJ old = SelectObject(dc, font);
    TEXTMETRICW tm; GetTextMetricsW(dc, &tm);
    SIZE s; GetTextExtentPoint32W(dc, L"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz", 52, &s);
    *bx = (s.cx / 26 + 1) / 2;
    *by = tm.tmHeight;
    SelectObject(dc, old); DeleteObject(font); DeleteDC(dc);
}

static int Layout() {
    for (const Page &p : kPages) {
        Template &t = p.get();
        DLGTEMPLATE *d = t.Get();
        Ctl c[128]; wchar_t face[64];
        int found = Walk(t, c, 128, face);
        printf("%s: %d controls, %dx%d\n", p.name, found, d->cx, d->cy);
        CHECK(t.Dropped() == 0, "%s: %d controls left out of the template", p.name, t.Dropped());
        CHECK(found == d->cdit, "%s: the template holds %d controls but says %d", p.name, found, d->cdit);
        bool ok = false, cancel = false;
        for (int i = 0; i < found && i < 128; ++i) {
            if (c[i].id == IDOK) ok = true;
            if (c[i].id == IDCANCEL) cancel = true;
            CHECK(c[i].x >= 0 && c[i].y >= 0 && c[i].x + c[i].cx <= d->cx && c[i].y + c[i].cy <= d->cy,
                  "%s: control %d (id %d) at %d,%d %dx%d is outside the %dx%d page (dialog units)", p.name, i,
                  (short)c[i].id, c[i].x, c[i].y, c[i].cx, c[i].cy, d->cx, d->cy);
            for (int dpi = 96; dpi <= 144; dpi += 24) {
                int bx, by; BaseUnits(face, 9, dpi, &bx, &by);
                int r = MulDiv(c[i].x + c[i].cx, bx, 4), b = MulDiv(c[i].y + c[i].cy, by, 8);
                int W = MulDiv(d->cx, bx, 4), H = MulDiv(d->cy, by, 8);
                CHECK(r <= W && b <= H, "%s at %d DPI: control id %d ends at %d,%d past the %dx%d client area",
                      p.name, dpi, (short)c[i].id, r, b, W, H);
            }
        }
        // a way out: a Close (IDOK) button, or a Cancel (IDCANCEL) button (a chooser or an editor: VV's OK / Cancel)
        CHECK(ok || cancel, "%s: no Close (IDOK) or Cancel (IDCANCEL) button", p.name);
        HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), d, 0, Stand, 0);
        CHECK(dlg != 0, "%s: CreateDialogIndirectParamW failed (%lu)", p.name, GetLastError());
        if (!dlg) continue;
        int children = 0;
        EnumChildWindows(dlg, CountChild, (LPARAM)&children);
        CHECK(children == found, "%s: Windows made %d of the %d controls", p.name, children, found);
        wchar_t text[32] = L"";
        if (cancel) {
            GetWindowTextW(GetDlgItem(dlg, IDCANCEL), text, 32);
            CHECK(!wcscmp(text, L"Cancel"), "%s: IDCANCEL is not the Cancel button", p.name);
            text[0] = 0;
            if (ok) GetWindowTextW(GetDlgItem(dlg, IDOK), text, 32);
            CHECK(!ok || !wcscmp(text, L"OK"), "%s: beside Cancel, IDOK is not the OK button", p.name);
        } else {
            GetWindowTextW(GetDlgItem(dlg, IDOK), text, 32);
            CHECK(!wcscmp(text, L"Close"), "%s: IDOK is not the Close button", p.name);
        }
        RECT client; GetClientRect(dlg, &client);
        for (int i = 0; i < found && i < 128; ++i) {
            if (c[i].id == 0xFFFF) continue;
            HWND w = GetDlgItem(dlg, c[i].id);
            CHECK(w != 0, "%s: control id %d was not made", p.name, c[i].id);
            if (!w) continue;
            RECT r; GetWindowRect(w, &r);
            MapWindowPoints(0, dlg, (POINT *)&r, 2);
            CHECK(r.left >= 0 && r.top >= 0 && r.right <= client.right && r.bottom <= client.bottom,
                  "%s: control id %d at %ld,%ld-%ld,%ld is outside the %ldx%ld client area", p.name, c[i].id,
                  r.left, r.top, r.right, r.bottom, client.right, client.bottom);
        }
        DestroyWindow(dlg);
    }
    return gFail ? 1 : 0;
}

// ------------------------------------------------------------------ names in any script
static unsigned Draw(HWND w, int *ink) {
    RECT r; GetClientRect(w, &r);
    HDC wdc = GetDC(w), mdc = CreateCompatibleDC(wdc);
    BITMAPINFO bi = {};
    bi.bmiHeader.biSize = sizeof bi.bmiHeader; bi.bmiHeader.biWidth = r.right; bi.bmiHeader.biHeight = -r.bottom;
    bi.bmiHeader.biPlanes = 1; bi.bmiHeader.biBitCount = 32;
    void *bits; HBITMAP bm = CreateDIBSection(mdc, &bi, DIB_RGB_COLORS, &bits, 0, 0);
    HGDIOBJ old = SelectObject(mdc, bm);
    HBRUSH white = CreateSolidBrush(0xFFFFFF); FillRect(mdc, &r, white); DeleteObject(white);
    SendMessageW(w, WM_PRINTCLIENT, (WPARAM)mdc, PRF_CLIENT | PRF_ERASEBKGND);
    GdiFlush();
    const DWORD *p = (const DWORD *)bits;
    int n = r.right * r.bottom;
    unsigned h = 2166136261u;
    // ink: pixels unlike the most common one (the background)
    DWORD bg = p[n / 2 + r.right - 2] & 0xFFFFFF;
    int same = 0;
    for (int i = 0; i < n; ++i) { h = (h ^ (p[i] & 0xFFFFFF)) * 16777619u; same += (p[i] & 0xFFFFFF) == bg; }
    *ink = n - same;
    SelectObject(mdc, old); DeleteObject(bm); DeleteDC(mdc); ReleaseDC(w, wdc);
    return h;
}

static void Show(HWND w, const wchar_t *s) {
    wchar_t cls[16]; GetClassNameW(w, cls, 16);
    if (!_wcsicmp(cls, L"ListBox")) { SendMessageW(w, LB_RESETCONTENT, 0, 0); SendMessageW(w, LB_ADDSTRING, 0, (LPARAM)s); }
    else SetWindowTextW(w, s);
}

// One character at a time, so a single missing letter shows: each is compared with a code point no font has.
static const wchar_t kMissing[] = L"\U0010FFFD";                 // private use, plane 16
static const struct { const char *name; const wchar_t *letters; } kScripts[] = {
    { "Cuneiform", L"\U0001208D\U00012000\U0001202D" }, { "Egyptian", L"\U00013000\U00013080" },
    { "Gothic", L"\U00010330\U00010331" }, { "Latin", L"AZ\u00EB\u00DF" }, { "Turkish", L"\u0130\u0131\u011F\u015F" },
    { "Polish", L"\u0141\u017A" }, { "Vietnamese", L"\u1EA0\u1EB7" }, { "Greek", L"\u03A9\u03B1" },
    { "Cyrillic", L"\u0416\u044F" }, { "Armenian", L"\u0531\u0561" }, { "Georgian", L"\u10D0\u10D1" },
    { "Hebrew", L"\u05D0\u05D1" }, { "Arabic", L"\u0628\u0627" }, { "Japanese", L"\u65E5\u672C\u306B" },
    { "Korean", L"\uAC00\uD55C" }, { "Chinese Ext B", L"\U00020000\U0002A6D6" }, { "emoji", L"\U0001F4A9\U0001F44D" },
    { "Thai", L"\u0E01\u0E02" }, { "Devanagari", L"\u0905\u0906" }, { "Ethiopic", L"\u1200\u1201" },
    { "Cherokee", L"\u13A0\u13A1" },
};

static bool Tofu(HWND w, const wchar_t *letter, int *ink) {
    int missingInk;
    Show(w, kMissing); unsigned missing = Draw(w, &missingInk);
    Show(w, letter); unsigned drawn = Draw(w, ink);
    return drawn == missing;
}

// the next letter (one code point) of s into out; returns the rest
static const wchar_t *NextLetter(const wchar_t *s, wchar_t *out) {
    int n = (s[0] >= 0xD800 && s[0] < 0xDC00) ? 2 : 1;
    memcpy(out, s, n * 2); out[n] = 0;
    return s + n;
}

struct NameCtl { const char *page; Template &(*get)(); int id; };

static int Names() {
    using namespace appearance;
    const NameCtl kCtls[] = {
        { "Family Name box", FamilyTemplate, ID_FA_NAME }, { "Family line", FamilyTemplate, ID_FA_STATUS },
        { "Services list", ServicesTemplate, ID_SV_WHO }, { "Villager Cheats list", VillagerCheatsTemplate, ID_VC_LIST },
        { "Clothing and Hairstyles list", AppearanceTemplate, ID_AP_LIST },
        { "Story / Cheat Upgrades list", StoryTemplate, ID_ST_LIST },
    };
    // Windows' font fallback in these controls works only in a shown window (as in the game), so each page is shown
    // far off the screen, owned by an off-screen tool window (no taskbar button) and never activated.
    HWND owner = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, L"STATIC", L"", WS_POPUP, -20000, -20000, 10, 10,
                                 0, 0, 0, 0);
    ShowWindow(owner, SW_SHOWNOACTIVATE);
    for (const NameCtl &n : kCtls) {
        HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), n.get().Get(), owner, Stand, 0);
        SetWindowPos(dlg, 0, -20000, -20000, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW);
        HWND w = GetDlgItem(dlg, n.id);
        int ink;
        // the dialog font alone: Cuneiform is drawn as missing boxes (what the owner saw), so the check can see it
        CHECK(Tofu(w, L"\U0001208D", &ink), "%s: the dialog font now draws Cuneiform; the check is stale", n.page);
        CHECK(NameFont(dlg) != 0, "%s: no name font", n.page);
        // as the page's WM_INITDIALOG leaves the control
        UseNameFont(dlg, n.id);
        for (const auto &s : kScripts) {
            wchar_t letter[3];
            for (const wchar_t *p = s.letters; *p;) {
                p = NextLetter(p, letter);
                bool tofu = Tofu(w, letter, &ink);
                CHECK(!tofu && ink > 0, "%s: a %s letter (U+%04X) is drawn as a missing box (ink %d)", n.page, s.name,
                      letter[1] ? 0x10000 + ((letter[0] - 0xD800) << 10) + (letter[1] - 0xDC00) : letter[0], ink);
            }
        }
        DestroyWindow(dlg);
    }
    DestroyWindow(owner);
    printf("names checked in %d controls, %d scripts\n", (int)(sizeof kCtls / sizeof kCtls[0]), (int)(sizeof kScripts / sizeof kScripts[0]));
    return gFail ? 1 : 0;
}

// The Name box is the EDIT control's own: not subclassed, the same limit, a pasted name kept exactly.
static int NameBox() {
    HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), FamilyTemplate().Get(), 0, Stand, 0);
    HWND w = GetDlgItem(dlg, ID_FA_NAME);
    SendMessageW(w, EM_LIMITTEXT, VF1_NAME_BOX_BYTES, 0);   // as FamilyProc's WM_INITDIALOG
    UseNameFont(dlg, ID_FA_NAME);
    wchar_t cls[16]; GetClassNameW(w, cls, 16);
    CHECK(!_wcsicmp(cls, L"Edit"), "the Name box is a %ls, not an EDIT control", cls);
    WNDCLASSEXW wc = { sizeof wc };
    GetClassInfoExW(0, L"Edit", &wc);
    CHECK((WNDPROC)GetWindowLongPtrW(w, GWLP_WNDPROC) == wc.lpfnWndProc, "the Name box is subclassed");
    CHECK(SendMessageW(w, EM_GETLIMITTEXT, 0, 0) == VF1_NAME_BOX_BYTES, "the Name box's limit changed");
    // EM_REPLACESEL is what the EDIT control's own paste (WM_PASTE, Ctrl+V) does with the clipboard's text
    const wchar_t *name = L"\U0001208D Ninsun \U0001F44D\U0001F3FD";
    SendMessageW(w, EM_REPLACESEL, TRUE, (LPARAM)name);
    wchar_t got[VF1_NAME_BOX_BYTES + 1];
    GetDlgItemTextW(dlg, ID_FA_NAME, got, VF1_NAME_BOX_BYTES + 1);   // as FamilyProc reads it
    CHECK(!wcscmp(got, name), "the Name box changed a pasted name");
    DestroyWindow(dlg);
    return gFail ? 1 : 0;
}

// Story / Cheat Upgrades' Set exact values: every range, every refusal and every "at your own risk" question.
static int Story() {
    const wchar_t *why;
    StoryWho child = { 10 * 20, false, false, false, false };
    StoryWho adult = { 30 * 20, true, true, false, false };
    StoryWho careerless = { 25 * 20, false, false, false, false };   // e.g. revived at 20 with no career
    StoryWho youngMother = { 17 * 20, false, true, true, false };    // a partner under 18 counts as grown up
    StoryWho curve = { 30 * 20, true, false, false, true };
    struct Case { int field; long long value; const StoryWho *who; int want; const char *what; };
    const Case kCases[] = {
        { SF_HEALTH, 0, &adult, STORY_RISK, "health 0 (the game's mark of a death: asks Yes / No first)" },
        { SF_HEALTH, 1, &adult, STORY_OK, "health 1" }, { SF_HEALTH, 100, &adult, STORY_OK, "health 100" },
        { SF_HEALTH, 101, &adult, STORY_REFUSE, "health 101" }, { SF_HEALTH, -1, &adult, STORY_REFUSE, "health -1" },
        { SF_HAPPY, 0, &adult, STORY_OK, "happiness 0" }, { SF_HAPPY, 100, &adult, STORY_OK, "happiness 100" },
        { SF_HAPPY, 101, &adult, STORY_REFUSE, "happiness 101" },
        { SF_ENERGY, 0, &adult, STORY_OK, "energy 0" }, { SF_ENERGY, 101, &adult, STORY_REFUSE, "energy 101" },
        { SF_FED, 0, &adult, STORY_OK, "Fed 0 (hunger 100)" }, { SF_FED, 99, &adult, STORY_OK, "Fed 99 (hunger 1)" },
        { SF_FED, 100, &adult, STORY_REFUSE, "Fed 100 (hunger 0, under SetHunger's minimum)" },
        { SF_AGE, -1, &adult, STORY_REFUSE, "age -1" }, { SF_AGE, 0, &child, STORY_OK, "a child made 0" },
        { SF_AGE, 17, &child, STORY_OK, "a child made 17" }, { SF_AGE, 18, &child, STORY_OK, "a child made 18" },
        { SF_AGE, 19, &child, STORY_RISK, "a child made 19" }, { SF_AGE, 40, &child, STORY_RISK, "a child made 40" },
        { SF_AGE, 17, &adult, STORY_RISK, "a grown-up made 17" }, { SF_AGE, 0, &adult, STORY_RISK, "a grown-up made 0" },
        { SF_AGE, 18, &adult, STORY_OK, "a grown-up made 18" }, { SF_AGE, 75, &adult, STORY_OK, "75" },
        { SF_AGE, 76, &adult, STORY_RISK, "76 with the stock old age" },
        { SF_AGE, 76, &curve, STORY_OK, "76 with the Mortality Curve" },
        { SF_AGE, 150, &curve, STORY_OK, "150 with the Mortality Curve" },
        { SF_AGE, 151, &curve, STORY_RISK, "151 (past the Oldest Villager record)" },
        { SF_AGE, 100000000, &curve, STORY_RISK, "100,000,000 years" },
        { SF_AGE, 100000001, &curve, STORY_REFUSE, "100,000,001 years (past the age field)" },
        { SF_AGE, 10, &careerless, STORY_RISK, "a 25-year-old with no career made 10" },
        { SF_AGE, 16, &youngMother, STORY_RISK, "a pregnant 17-year-old partner made 16" },
        { SF_AGE, 30, &youngMother, STORY_OK, "a 17-year-old partner made 30 (already a grown-up)" },
        { SF_COUNT, 1, &adult, STORY_REFUSE, "no such field" },
    };
    for (const Case &c : kCases) {
        int got = StoryCheck(c.field, c.value, *c.who, &why);
        CHECK(got == c.want, "StoryCheck, %s: %d, not %d", c.what, got, c.want);
        CHECK(c.field == SF_COUNT || (got == STORY_OK) == (why == 0),
              "StoryCheck, %s: a reason only when refused or risky", c.what);
    }
    // health 0 asks with the owner's warning as it is (2026-12-03); health 101 is refused with the 0-100 range
    StoryCheck(SF_HEALTH, 0, adult, &why);
    CHECK(why && !wcscmp(why, L"A health of 0 is how the game marks someone who has died. Setting it may make this "
                              L"family member die, or the game may behave unpredictably. Set health to 0 anyway?"),
          "health 0's warning is not the owner's words");
    StoryCheck(SF_HEALTH, 101, adult, &why);
    CHECK(why && !wcscmp(why, L"Health is a number from 0 to 100."), "health 101's reason is not the 0-100 range");
    // the widest age, in age units plus a day's catch-up, stays inside the age field
    CHECK(kMaxAgeYears * 20 + 144 < 0x7FFFFFFFLL, "the widest age overflows the age field");
    CHECK(StoryNumber(L"") == -1 && StoryNumber(L"   ") == -1, "a blank box is not 'keep'");
    CHECK(StoryNumber(L"42") == 42 && StoryNumber(L" 42 ") == 42, "42 is not read");
    CHECK(StoryNumber(L"1,000") == 1000, "1,000 is not read");
    CHECK(StoryNumber(L"4x") == -2 && StoryNumber(L"4 2") == -2 && StoryNumber(L"-3") == -2, "a non-number is read");
    CHECK(StoryNumber(L"99999999999999999999") == kMaxAgeYears + 1, "a long number is not kept out of range");
    // every Story button goes to an Upgrades menu page button, or is handled on the page (Revive)
    for (const auto &link : kStoryLinks)
        CHECK(link.menu == 0 ? link.id == ID_ST_REVIVE
                             : link.menu >= ID_UP_CHEATS && link.menu < ID_UP_STORY && link.menu != ID_UP_COUNTERS,
              "Story button %d goes nowhere", link.id);
    printf("story: %d cases\n", (int)(sizeof kCases / sizeof kCases[0]));
    return gFail ? 1 : 0;
}

// Owned Upgrades: the list, the tick boxes' read, Apply's writes, and No writing nothing. The game's own calls
// (trophies, the Food Club's delivery, the helpers' timers, the Lucky Rock's code bytes) are recorded, not made.
static int gOwnedAnswer, gOwnedAsks;
static wchar_t gOwnedAsked[8192];
static int OwnedAskStub(HWND, const wchar_t *text) { ++gOwnedAsks; wcscpy_s(gOwnedAsked, 8192, text); return gOwnedAnswer; }
static int gOwnedCalls[64][2], gOwnedCallCount;
static void OwnedEffectStub(const OwnedRow *r, bool on) {
    if (gOwnedCallCount < 64) { gOwnedCalls[gOwnedCallCount][0] = r ? (int)(r - kOwnedRows) : -1; gOwnedCalls[gOwnedCallCount++][1] = on; }
}
static int Owned() {
    CHECK(kOwnedCount == 22, "%d rows, not 22", kOwnedCount);
    for (int i = 0; i < 15; ++i)
        CHECK(kOwnedRows[i].kind == OU_HOME && kOwnedRows[i].item == 66 + i, "row %d is not Home Improvement %d", i, 66 + i);
    CHECK(kOwnedRows[15].kind == OU_ANTISPAM && kOwnedRows[15].item == 47, "row 15 is not the Anti-spam Software");
    int VillageState::*specials[6] = { &VillageState::brokerage, &VillageState::foodClub, &VillageState::healthPlan,
                                       &VillageState::luckyRock, &VillageState::maid, &VillageState::gardener };
    for (int i = 0; i < 6; ++i)
        CHECK(kOwnedRows[16 + i].kind == OU_SPECIAL && kOwnedRows[16 + i].field == specials[i], "special row %d", i);
    CHECK(OwnedHomeOffset(66) == 0x2C && OwnedHomeOffset(68) == 0x4C && OwnedHomeOffset(72) == 0x8C &&
          OwnedHomeOffset(80) == 0x10C, "the Home Improvement bytes are not gs+0x2C..0x10C");
    static unsigned char gs[0x400], before[0x400];
    memset(gs, 0, sizeof gs);
    gs[0x4C] = 1; gs[0x1CC] = 1;                                   // Air Purifier, Anti-spam Software
    VillageState v = {}; v.priceMultiplier = 1; v.healthPlan = 1; v.bankRate = 11;
    gVillage = v;
    bool have[22];
    for (int i = 0; i < 22; ++i) have[i] = OwnedRead(kOwnedRows[i], gs);
    for (int i = 0; i < 22; ++i) {
        bool want = i == 2 || i == 15 || i == 16 || i == 18;   // Air Purifier, Anti-spam, Brokerage (11%), Health Plan
        CHECK(have[i] == want, "row %d reads %d", i, have[i]);
    }
    gVillage.bankRate = 0;                                          // the game's 10%: not owned
    CHECK(!OwnedRead(kOwnedRows[16], gs), "a 10%% rate reads as a Brokerage Account");
    gVillage.bankRate = 11;
    gOwnedEffect = OwnedEffectStub;
    bool shown[22], want[22];
    wchar_t names[22][128];
    for (int i = 0; i < 22; ++i) { shown[i] = true; want[i] = have[i]; swprintf(names[i], 128, L"<row %d>", i); }
    want[0] = true;   // Flat Screen TV on
    want[2] = false;  // Air Purifier off
    want[15] = false; // Anti-spam off
    want[16] = false; // Brokerage off
    want[17] = true;  // Food Club on
    want[20] = true;  // Maid on
    // No: nothing is written and nothing is called
    memcpy(before, gs, sizeof gs);
    VillageState kept = gVillage;
    gOwnedAnswer = IDNO; gOwnedAsks = 0; gOwnedCallCount = 0;
    CHECK(!OwnedApply(0, gs, want, shown, names, OwnedAskStub), "No still applied");
    CHECK(gOwnedAsks == 1, "Apply asked %d times", gOwnedAsks);
    CHECK(!memcmp(before, gs, sizeof gs) && !memcmp(&kept, &gVillage, sizeof kept) && gOwnedCallCount == 0,
          "No wrote something");
    CHECK(wcsstr(gOwnedAsked, L"Turn on (free):\n    <row 0>\n    <row 17>\n    <row 20>") != 0, "the question's Turn on list");
    CHECK(wcsstr(gOwnedAsked, L"Turn off:\n    <row 2>\n    <row 15>\n    <row 16>") != 0, "the question's Turn off list");
    CHECK(wcsstr(gOwnedAsked, L"Brokerage Account: each purchase adds 2%") && wcsstr(gOwnedAsked, L"Food Club: turning it on")
          && wcsstr(gOwnedAsked, L"Home Improvements: one turned on") && !wcsstr(gOwnedAsked, L"A Box of Tools"),
          "the question's notes");
    CHECK(!wcsstr(gOwnedAsked, L"<row 1>") && !wcsstr(gOwnedAsked, L"<row 18>"), "an unchanged row is in the question");
    // Yes: exactly the records the game keeps them in
    gOwnedAnswer = IDYES; gOwnedCallCount = 0;
    CHECK(OwnedApply(0, gs, want, shown, names, OwnedAskStub), "Yes did not apply");
    for (int i = 0; i < (int)sizeof gs; ++i) {
        int expect = i == 0x2C ? 1 : i == 0x4C ? 0 : i == 0x1CC ? 0 : before[i];
        CHECK(gs[i] == expect, "gs+0x%X is %d, not %d", i, gs[i], expect);
    }
    CHECK(gVillage.bankRate == 1 && gVillage.brokerage == 0, "Brokerage off: rate %d, not 1%%", gVillage.bankRate);
    CHECK(gVillage.foodClub == 1 && gVillage.maid == 1 && gVillage.healthPlan == 1 && gVillage.luckyRock == 0 &&
          gVillage.gardener == 0, "the Special Upgrades' records");
    static const int calls[][2] = { { 0, 1 }, { 2, 0 }, { 15, 0 }, { 16, 0 }, { 17, 1 }, { 20, 1 }, { -1, 1 } };
    CHECK(gOwnedCallCount == 7, "%d game calls, not 7", gOwnedCallCount);
    for (int k = 0; k < 7 && k < gOwnedCallCount; ++k)
        CHECK(gOwnedCalls[k][0] == calls[k][0] && gOwnedCalls[k][1] == calls[k][1], "game call %d: row %d on %d", k,
              gOwnedCalls[k][0], gOwnedCalls[k][1]);
    for (int i = 0; i < 22; ++i) CHECK(OwnedRead(kOwnedRows[i], gs) == want[i], "row %d does not read as applied", i);
    // The Brokerage Account from 1%: bought as often as it takes (3, 5, 7, 9, 11%)
    for (int i = 0; i < 22; ++i) want[i] = OwnedRead(kOwnedRows[i], gs);
    want[16] = true;
    CHECK(OwnedApply(0, gs, want, shown, names, OwnedAskStub) && gVillage.bankRate == 11 && gVillage.brokerage == 1,
          "Brokerage on from 1%%: rate %d", gVillage.bankRate);
    // A row not shown (Special Upgrades off) is never changed; turning off A Box of Tools and Parts says so
    for (int i = 0; i < 22; ++i) { want[i] = OwnedRead(kOwnedRows[i], gs); shown[i] = kOwnedRows[i].kind != OU_SPECIAL; }
    gs[OwnedHomeOffset(69)] = 1;
    want[3] = false; want[21] = true;                               // tools off, Gardener (hidden) on
    gOwnedCallCount = 0;
    CHECK(OwnedApply(0, gs, want, shown, names, OwnedAskStub), "tools off did not apply");
    CHECK(gs[OwnedHomeOffset(69)] == 0 && gVillage.gardener == 0, "a hidden row was changed");
    CHECK(wcsstr(gOwnedAsked, L"A Box of Tools and Parts: the repairs") && !wcsstr(gOwnedAsked, L"<row 21>"), "tools note");
    // The Anti-spam Software needs Free and Guaranteed Cheats (as the Store Cheats page's button): without it the row
    // is not shown, so Apply never turns it on or off
    CHECK(!OwnedRowShown(kOwnedRows[15], true, false) && OwnedRowShown(kOwnedRows[15], false, true),
          "the Anti-spam row ignores Free and Guaranteed Cheats");
    CHECK(OwnedRowShown(kOwnedRows[0], false, false) && !OwnedRowShown(kOwnedRows[16], false, true) &&
          OwnedRowShown(kOwnedRows[16], true, false), "the Home Improvement / Special Upgrades rows' visibility");
    for (int i = 0; i < 22; ++i) { want[i] = OwnedRead(kOwnedRows[i], gs); shown[i] = OwnedRowShown(kOwnedRows[i], true, false); }
    gs[0x1CC] = 0; want[15] = true; want[0] = !want[0];          // Anti-spam (hidden) on, and one shown change
    CHECK(OwnedApply(0, gs, want, shown, names, OwnedAskStub) && gs[0x1CC] == 0 && !wcsstr(gOwnedAsked, L"<row 15>"),
          "the Anti-spam Software was turned on without Free and Guaranteed Cheats");
    printf("owned: %d rows\n", kOwnedCount);
    return gFail ? 1 : 0;
}

// ------------------------------------------------------------------ Custom Events: writing an event in the game
static CeEffect Fx(int code, const wchar_t *from, const wchar_t *to, int who, int sick) {
    CeEffect x = {};
    const wchar_t *why = 0;
    CHECK(CeEffectFromBoxes(code, from, to, who, sick, 0, &x, &why), "effect %d '%ls' to '%ls' refused: %ls", code,
          from, to, why ? why : L"");
    return x;
}
static void SetText(wchar_t *&s, const wchar_t *t) { free(s); s = CeDup(t); }
static CeOutcome &NewOutcome(CeChoice &c, int weight, const wchar_t *result) {
    CeOutcome &o = c.outcomes[c.outcomeCount++];
    CeOutcomeNew(o);
    o.weight = weight;
    SetText(o.result, result);
    return o;
}
static void Dump(const char *tag) {
    printf("%s %d %d\n", tag, gCustomEventCount, gCompiledEventCount);
}
static void Put(const wchar_t *s) {
    char b[65536]; int n = WideCharToMultiByte(CP_UTF8, 0, s ? s : L"", -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
static bool SameFile(const wchar_t *a, const wchar_t *b) {
    FILE *f = 0, *g = 0; _wfopen_s(&f, a, L"rb"); _wfopen_s(&g, b, L"rb");
    bool same = f && g;
    while (same) { int x = fgetc(f), y = fgetc(g); if (x != y) same = false; if (x == EOF || y == EOF) break; }
    if (f) fclose(f);
    if (g) fclose(g);
    return same;
}
// the real Write an Event window, driven from a timer inside its own modal loop: the boxes filled, then a button
static const wchar_t *gPokeTitle, *gPokeText;
static int gPokeButton;
static BOOL CALLBACK FindDialog(HWND w, LPARAM p) {
    wchar_t cls[16]; GetClassNameW(w, cls, 16);
    if (!wcscmp(cls, L"#32770")) { *(HWND *)p = w; return FALSE; }
    return TRUE;
}
static void CALLBACK Poke(HWND, UINT, UINT_PTR id, DWORD) {
    HWND dlg = 0;
    EnumThreadWindows(GetCurrentThreadId(), FindDialog, (LPARAM)&dlg);
    if (!dlg) return;
    KillTimer(0, id);
    SetWindowPos(dlg, 0, -20000, -20000, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);
    if (gPokeTitle) SetDlgItemTextW(dlg, ID_WE_TITLE, gPokeTitle);
    if (gPokeText) SetDlgItemTextW(dlg, ID_WE_TEXT, gPokeText);
    SendMessageW(dlg, WM_COMMAND, MAKEWPARAM(gPokeButton, BN_CLICKED), (LPARAM)GetDlgItem(dlg, gPokeButton));
}
static int DriveWriter(int index, const wchar_t *title, const wchar_t *text, int button) {
    gPokeTitle = title; gPokeText = text; gPokeButton = button;
    SetTimer(0, 0, 50, Poke);
    return CeWriteDialog(0, index);
}

static int Writer(const char *folder) {
    wchar_t dir[MAX_PATH], written[MAX_PATH], kept[MAX_PATH];
    MultiByteToWideChar(CP_ACP, 0, folder, -1, dir, MAX_PATH);
    swprintf(SettingsPath, MAX_PATH, L"%ls\\settings.ini", dir);   // Custom Events.dat beside it: the compiled one
    swprintf(written, MAX_PATH, L"%ls\\Written Custom Events.dat", dir);
    swprintf(kept, MAX_PATH, L"%ls\\after three.dat", dir);
    wcscpy_s(gCeWrittenFile, MAX_PATH, written);                    // never the player's Documents
    const wchar_t *why;
    // every effect box: the patcher's ranges, 0 refused where it changes nothing, F08 refusing the sickness
    struct Box { int code; const wchar_t *from, *to; int who, sick; unsigned filters; bool ok; };
    const Box kBoxes[] = {
        { CE_MONEY, L"0", L"", 0, 0, 0, false }, { CE_MONEY, L"0", L"0", 0, 0, 0, false },
        { CE_MONEY, L"-5", L"5", 0, 0, 0, true }, { CE_MONEY, L"1,000,000", L"", 0, 0, 0, true },
        { CE_MONEY, L"1000001", L"", 0, 0, 0, false }, { CE_MONEY, L"-1000001", L"", 0, 0, 0, false },
        { CE_MONEY, L"abc", L"", 0, 0, 0, false }, { CE_MONEY, L"", L"", 0, 0, 0, false },
        { CE_MONEY, L"5", L"x", 0, 0, 0, false }, { CE_MONEY, L"99999999999999", L"", 0, 0, 0, false },
        { CE_FOOD, L"100000", L"", 0, 0, 0, true }, { CE_FOOD, L"100001", L"", 0, 0, 0, false },
        { CE_FOOD, L"0", L"", 0, 0, 0, false }, { CE_FOOD_SET, L"0", L"", 0, 0, 0, true },
        { CE_FOOD_SET, L"100000", L"", 0, 0, 0, true }, { CE_FOOD_SET, L"100001", L"", 0, 0, 0, false },
        { CE_FOOD_SET, L"-1", L"", 0, 0, 0, false }, { CE_HAPPINESS, L"0", L"", 0, 0, 0, false },
        { CE_HAPPINESS, L"100", L"", 1, 0, 0, true }, { CE_HAPPINESS, L"-100", L"", 0, 0, 0, true },
        { CE_HAPPINESS, L"101", L"", 0, 0, 0, false }, { CE_HEALTH, L"-100", L"", 0, 0, 0, true },
        { CE_HEALTH, L"0", L"", 0, 0, 0, false }, { CE_ENERGY, L"-101", L"", 0, 0, 0, false },
        { CE_FED, L"+7", L"", 1, 0, 0, true }, { CE_FED, L"0", L"", 1, 0, 0, false },
        { CE_SICK, L"", L"", 1, 6, 0, true }, { CE_SICK, L"", L"", 0, 2, 0, true },
        { CE_SICK, L"", L"", 1, 6, 1u << 7, false }, { CE_SICK, L"", L"", 1, 3, 0, false },
        { CE_CURE, L"", L"", 0, 0, 0, true }, { CE_PROMOTE, L"", L"", 1, 0, 0, true },
        { CE_CURE, L"", L"", 1, 0, 1u << 7, true }, { CE_HAPPINESS, L"5", L"", 2, 0, 0, false },
        { CE_HOUSE_MESS, L"0", L"", 0, 0, 0, false }, { CE_HOUSE_MESS, L"1", L"", 0, 0, 0, true },
        { CE_HOUSE_MESS, L"15", L"", 0, 0, 0, true }, { CE_HOUSE_MESS, L"16", L"", 0, 0, 0, false },
        { CE_WEEDS, L"15", L"", 0, 0, 0, true }, { CE_WEEDS, L"0", L"", 0, 0, 0, false },
        { CE_CLEAN_HOUSE, L"", L"", 0, 0, 0, true }, { CE_CLEAN_YARD, L"", L"", 0, 0, 0, true },
        { CE_COLLECTIBLE, L"", L"", 0, 0, 0, false }, { 0, L"1", L"", 0, 0, 0, false },
    };
    int k = 0;
    for (const Box &b : kBoxes) {
        CeEffect x = {};
        bool ok = CeEffectFromBoxes(b.code, b.from, b.to, b.who, b.sick, b.filters, &x, &why);
        CHECK(ok == b.ok, "box %d (effect %d '%ls' to '%ls'): %d", k, b.code, b.from, b.to, ok);
        CHECK(ok == (why == 0), "box %d: a reason only when refused", k);
        CHECK(ok || (why && (wcsstr(why, L" to ") || wcsstr(why, L"F08") || wcsstr(why, L"Pick") ||
                             wcsstr(why, L"not an effect"))), "box %d: the reason names no range", k);
        ++k;
    }
    CeEffect x = Fx(CE_MONEY, L"50", L"5", 0, 0);
    CHECK(x.a == 5 && x.b == 50, "50 to 5 is not 5 to 50");
    CeEffectFromBoxes(CE_HEALTH, L"0", L"", 0, 0, 0, &x, &why);
    CHECK(why && !wcscmp(why, L"Health is a whole number from -100 to 100, not 0 (0 changes nothing)."),
          "health 0's reason");
    // 0-safety of the player: a range written backwards, one amount, the widest range; outcomes with no weight
    CeEffect back = { CE_MONEY, 9, 3, 0 }, one = { CE_MONEY, 7, 7, 0 }, wide = { CE_MONEY, -2147483647 - 1, 2147483647, 0 };
    CHECK(CeAmount(back) == 9 && CeAmount(one) == 7, "CeAmount of a backwards range / one amount");
    for (int i = 0; i < 100; ++i) { int a = CeAmount(wide); (void)a; }
    CeChoice none = {};
    CHECK(CeRollOutcome(none) == -1, "a choice with no outcome rolls %d", CeRollOutcome(none));
    CeOutcome zero[2] = {};
    CeChoice zeros = { 0, 2, zero };
    CHECK(CeRollOutcome(zeros) == 0, "weights adding up to 0 roll %d", CeRollOutcome(zeros));
    // the whole event's checks
    CeDraft d;
    CHECK(CeDraftFrom(d, 0) && d.answerCount == 0 && d.ok.outcomeCount == 1, "a new draft");
    wchar_t title61[62], title60[61], emoji[121], text[20002];
    for (int i = 0; i < 61; ++i) title61[i] = L'a' + i % 26;
    title61[61] = 0;
    wcsncpy_s(title60, 61, title61, 60);
    for (int i = 0; i < 60; ++i) { emoji[2 * i] = 0xD83D; emoji[2 * i + 1] = 0xDE00; }
    emoji[120] = 0;
    for (int i = 0; i < 20001; ++i) text[i] = L'x';
    text[20001] = 0;
    CHECK(CeDraftProblem(L"", L"words", d, 0) != 0, "no title");
    CHECK(CeDraftProblem(title60, L"words", d, 0) == 0, "a 60-letter title");
    CHECK(CeDraftProblem(emoji, L"words", d, 0) == 0, "60 emoji (two UTF-16 units each) are 60 letters");
    CHECK(CeDraftProblem(title61, L"words", d, 0) != 0, "a 61-letter title");
    CHECK(CeDraftProblem(L"T", L"", d, 0) != 0, "no text");
    CHECK(CeDraftProblem(L"T", text, d, 0) != 0, "20,001 letters of text");
    text[20000] = 0;
    CHECK(CeDraftProblem(L"T", text, d, 0) == 0, "20,000 letters of text");
    text[19999] = L'\n'; text[19998] = L'\r';                      // a line break is one letter, as the patcher counts
    CHECK(CeLetters(text) == 19999, "a CR LF counts %d", CeLetters(text));
    CeChoice &a = d.answers[d.answerCount++];
    CeChoiceNew(a);
    CHECK(CeDraftProblem(L"T", L"words", d, 0) != 0, "an answer with no words");
    SetText(a.label, title61);
    NewOutcome(a, 1, L"");
    CHECK(CeDraftProblem(L"T", L"words", d, 0) != 0, "61 letters of button words");
    SetText(a.label, L"Go");
    CHECK(CeDraftProblem(L"T", L"words", d, 0) == 0, "a fine answer");
    a.outcomes[0].weight = 0;
    CHECK(CeDraftProblem(L"T", L"words", d, 0) != 0, "a chance of 0");
    a.outcomes[0].weight = 1001;
    CHECK(CeDraftProblem(L"T", L"words", d, 0) != 0, "a chance of 1,001");
    a.outcomes[0].weight = 1000;
    a.outcomes[0].effects[a.outcomes[0].effectCount++] = Fx(CE_SICK, L"", L"", 1, 6);
    CHECK(CeDraftProblem(L"T", L"words", d, 0) == 0, "a sickness with F08 off");
    CHECK(CeDraftProblem(L"T", L"words", d, 1u << 7) != 0, "a sickness with F08 ticked");
    CeOutcomeFree(a.outcomes[0]);
    a.outcomeCount = 0;
    CHECK(CeDraftProblem(L"T", L"words", d, 0) != 0, "an answer with no outcome");
    CeDraftFree(d);

    // the events written here, saved and read back: the patcher's compiled file first (Custom Events.dat), then these
    LoadCustomEvents();
    CHECK(gCustomEventCount == 1 && gCompiledEventCount == 1 && !gCustomEvents[0].written, "the compiled event");
    // 1: two answers, weighted outcomes, every effect
    CeDraft w1;
    CeDraftFrom(w1, 0);
    CeChoice &left = w1.answers[w1.answerCount++], &right = w1.answers[w1.answerCount++];
    CeChoiceNew(left); CeChoiceNew(right);
    SetText(left.label, L"Go left");
    CeOutcome &good = NewOutcome(left, 3, L"Left, good.");
    good.effects[good.effectCount++] = Fx(CE_MONEY, L"5", L"50", 0, 0);
    good.effects[good.effectCount++] = Fx(CE_HAPPINESS, L"+10", L"", 1, 0);
    CeOutcome &bad = NewOutcome(left, 1, L"Left, bad.");
    bad.effects[bad.effectCount++] = Fx(CE_HEALTH, L"-20", L"", 0, 0);
    SetText(right.label, L"Go right");
    CeOutcome &r = NewOutcome(right, 1, L"");
    const CeEffect rightFx[] = { Fx(CE_FOOD_SET, L"0", L"", 0, 0), Fx(CE_HOUSE_MESS, L"4", L"", 0, 0),
                                 Fx(CE_WEEDS, L"2", L"", 0, 0), Fx(CE_CLEAN_HOUSE, L"", L"", 0, 0),
                                 Fx(CE_CLEAN_YARD, L"", L"", 0, 0), Fx(CE_CURE, L"", L"", 0, 0),
                                 Fx(CE_PROMOTE, L"", L"", 1, 0), Fx(CE_ENERGY, L"-5", L"", 0, 0),
                                 Fx(CE_FED, L"+7", L"", 1, 0), Fx(CE_FOOD, L"-20", L"30", 0, 0),
                                 Fx(CE_SICK, L"", L"", 1, 6) };
    for (const CeEffect &e : rightFx) r.effects[r.effectCount++] = e;
    const wchar_t *words1 = L"Hello {name}.\r\n\r\nA second paragraph with a \\ backslash and Zoë 日本語.";
    CHECK(CeDraftProblem(L"Written in the game", words1, w1, 0) == 0, "event 1 is refused");
    // 2: no answers, the OK button's outcome
    CeDraft w2;
    CeDraftFrom(w2, 0);
    SetText(w2.ok.outcomes[0].result, L"It was quiet.");
    w2.ok.outcomes[0].effects[w2.ok.outcomes[0].effectCount++] = Fx(CE_MONEY, L"+100", L"", 0, 0);
    // 3: words only
    CeDraft w3;
    CeDraftFrom(w3, 0);
    CeEvent e1, e2, e3;
    CHECK(CeEventFromDraft(w1, L"Written in the game", words1, e1) && e1.risky && e1.written, "event 1");
    CHECK(CeEventFromDraft(w2, L"A quiet one", L"Nothing much happens.", e2) && !e2.risky, "event 2");
    CHECK(CeEventFromDraft(w3, L"Bare words", L"Just words.", e3) && e3.pages[0].choiceCount == 0, "event 3");
    CHECK(e2.pages[0].choiceCount == 1 && !e2.pages[0].choices[0].label[0], "event 2's OK button");
    CHECK(CeCommitWritten(0, &e1) && CeCommitWritten(1, &e2) && CeCommitWritten(2, &e3), "saving");
    CHECK(gCustomEventCount == 4 && gCustomEvents[3].written, "three written after the compiled one");
    CeDraftFree(w1); CeDraftFree(w2); CeDraftFree(w3);
    CopyFileW(written, kept, FALSE);
    // what the Custom Events window says of event 1
    CeBuf b = {};
    CeDescribe(gCustomEvents[1], b);
    CHECK(wcsstr(CeBufText(b), L"Chance 3 in 4:") && wcsstr(CeBufText(b), L"Risky:") &&
          wcsstr(CeBufText(b), L"Answer 2: Go right") && wcsstr(CeBufText(b), L"Food (set to): 0"), "the description");
    free(b.s);
    // Cancel in the real window: nothing changed, in memory or in the file
    CHECK(DriveWriter(1, L"Changed and cancelled", L"Other words.", IDCANCEL) == -1, "Cancel saved something");
    CHECK(gCustomEventCount == 4 && !wcscmp(gCustomEvents[1].title, L"Written in the game"), "Cancel changed the list");
    CHECK(SameFile(written, kept), "Cancel changed the file");
    // OK in the real window: a new event saved; then deleted, and the file is as it was
    int made = DriveWriter(-1, L"Made in the window", L"Window words.", IDOK);
    CHECK(made == 4 && gCustomEventCount == 5 && !wcscmp(gCustomEvents[4].title, L"Made in the window"), "OK: %d", made);
    CHECK(!SameFile(written, kept), "OK saved nothing");
    CHECK(CeCommitWritten(3, 0) && gCustomEventCount == 4, "deleting");
    CHECK(SameFile(written, kept), "the file after the delete");
    // read back by the DLL's own reader, from both files
    gCustomEventsLoaded = false;
    gCustomEventCount = gCompiledEventCount = 0;
    LoadCustomEvents();
    printf("%d %d\n", gCustomEventCount, gCompiledEventCount);
    for (int e = 0; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        printf("E|"); Put(v.title); printf("|%d|%d|%d\n", v.risky ? 1 : 0, v.pageCount, v.written ? 1 : 0);
        for (int p = 0; p < v.pageCount; ++p) {
            printf("P|"); Put(v.pages[p].text); printf("|%d\n", v.pages[p].choiceCount);
            for (int c = 0; c < v.pages[p].choiceCount; ++c) {
                CeChoice &ch = v.pages[p].choices[c];
                printf("C|"); Put(ch.label); printf("|%d\n", ch.outcomeCount);
                for (int o = 0; o < ch.outcomeCount; ++o) {
                    CeOutcome &oc = ch.outcomes[o];
                    printf("O|%d|%d|%d|", oc.weight, oc.next, oc.effectCount); Put(oc.result); printf("\n");
                    for (int q = 0; q < oc.effectCount; ++q)
                        printf("X|%d|%d|%d|%d\n", oc.effects[q].code, oc.effects[q].a, oc.effects[q].b,
                               oc.effects[q].target);
                }
            }
        }
    }
    return gFail ? 1 : 0;
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "";
    if (!strcmp(mode, "writer") && argc > 2) {
        _setmode(_fileno(stdout), _O_BINARY);
        return Writer(argv[2]);
    }
    if (!strcmp(mode, "layout")) return Layout();
    if (!strcmp(mode, "names")) return Names();
    if (!strcmp(mode, "namebox")) return NameBox();
    if (!strcmp(mode, "story")) return Story();
    if (!strcmp(mode, "owned")) return Owned();
    return 2;
}
'''

SKIP_WITHOUT_TOOLCHAIN = pytest.mark.skipif(
    os.name != "nt" or not VCVARS.is_file(),
    reason="needs the MSVC toolchain (vcvars32.bat) on Windows")


@pytest.fixture(scope="module")
def harness_exe(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("fun_dialogs")
    src = tmp_path / "dialogs_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    exe = tmp_path / "dialogs_harness.exe"
    script = tmp_path / "build_harness.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp_path}\\\\" /Fe"{exe}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib /MANIFEST:EMBED "
        "\"/MANIFESTDEPENDENCY:type='win32' name='Microsoft.Windows.Common-Controls' version='6.0.0.0' "
        "processorArchitecture='x86' publicKeyToken='6595b64144ccf1df' language='*'\" || exit /b 1\r\n",
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) \
        / "Microsoft Visual Studio" / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


def run_case(exe, mode):
    run = subprocess.run([str(exe), mode], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    return run.stdout


@SKIP_WITHOUT_TOOLCHAIN
def test_every_page_shows_every_control_inside_it_at_100_125_and_150_percent(harness_exe):
    out = run_case(harness_exe, "layout")
    assert "Family: 33 controls" in out and "Revive a Family Member: 5 controls" in out


def _has_segoe_ui_historic():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as key:
            winreg.QueryValueEx(key, "Segoe UI Historic (TrueType)")
        return True
    except OSError:
        return False


@SKIP_WITHOUT_TOOLCHAIN
def test_names_in_any_script_are_drawn_not_as_missing_boxes(harness_exe):
    if not _has_segoe_ui_historic():
        pytest.skip("needs Windows' Segoe UI Historic")
    run_case(harness_exe, "names")


@SKIP_WITHOUT_TOOLCHAIN
def test_the_name_box_is_the_edit_controls_own(harness_exe):
    run_case(harness_exe, "namebox")


def test_no_vf1fun_window_blocks_copy_and_paste():
    """Ctrl+C / Ctrl+V / Ctrl+X in vf1fun's own windows are the EDIT controls' own: nothing in the DLL hooks the
    keyboard, filters WM_CHAR or runs its own message loop (the pages are DialogBoxIndirectParamW's modal loop), and
    the only subclassed control is the Clothing and Hairstyles picture canvas."""
    import re
    text = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                     for p in (ROOT / "native" / "vf1fun").glob("*.*"))
    for banned in ("SetWindowsHookEx", "WM_CHAR", "WM_KEYDOWN", "GetMessage", "PeekMessage", "TranslateAccelerator",
                   "IsDialogMessage", "WM_PASTE", "WM_GETDLGCODE"):
        assert banned not in text, banned
    assert re.findall(r"SetWindowLongPtrW\(GetDlgItem\(dlg, (\w+)\), GWLP_WNDPROC", text) == ["ID_AP_CANVAS"]


@SKIP_WITHOUT_TOOLCHAIN
def test_story_cheat_upgrades_values_keep_the_games_ranges_and_ask_before_risks(harness_exe):
    """Story / Cheat Upgrades' Set exact values: health 0-100 (0, the game's mark of a death, asks Yes / No first), happiness
    and energy 0-100, Fed 0-99 (hunger 1-100), age 0 to 100,000,000 years; a grown-up made a child, a child made
    older than 18 and an age past the game's oldest ask "at your own risk" first."""
    assert "story:" in run_case(harness_exe, "story")


def test_story_page_links_to_the_existing_pages_and_writes_only_the_villager_cheats_fields():
    """The Story buttons click the Upgrades menu's own buttons (no copy of Pick an Event, Roll the Dice, the Family
    page, Services or the money and food cheats), and Set exact values writes only the fields Villager Cheats
    already writes."""
    page = (ROOT / "native" / "vf1fun" / "story_page.inc").read_text(encoding="utf-8")
    main = SOURCE.read_text(encoding="utf-8")
    assert '#include "story_page.inc"' in main
    assert "SendMessageW(dlg, WM_COMMAND, MAKEWPARAM(next, BN_CLICKED), 0)" in main
    assert 'EnableWindow(GetDlgItem(dlg, ID_UP_STORY), SettingOn(L"CheatUpgrades", true));' in main
    for menu in ("ID_UP_PICK", "ID_UP_DICE", "ID_UP_FAMILY", "ID_UP_SERVICES", "ID_UP_CHEATS", "ID_UP_VILLAGERS"):
        assert f", {menu} }}" in page
    # no money, no event and no family call of its own
    for call in ("MoneyAdjust", "FireEvent", "FireEmailEvent", "FoodAdjust", "*Food =", "LogFamilyEvent"):
        assert call not in page, call
    writes = [line.strip() for line in page.splitlines() if line.strip().startswith("if (value[SF_")]
    assert writes == [
        "if (value[SF_AGE] >= 0) *(int *)(Villager(who) + 0x2A34) = (int)(value[SF_AGE] * 20);",
        "if (value[SF_HEALTH] >= 0) StorySetHealth(Stat(who, 0), (int)value[SF_HEALTH], kStoryCauseUnknown);",
        "if (value[SF_HAPPY] >= 0) *Stat(who, STAT_HAPPINESS) = (int)value[SF_HAPPY];",
        "if (value[SF_ENERGY] >= 0) *Stat(who, STAT_ENERGY) = (int)value[SF_ENERGY];",
        "if (value[SF_FED] >= 0) *Stat(who, STAT_HUNGER) = 100 - (int)value[SF_FED];",
    ]
    # the risk question is the owner's own words, OK / Cancel with Cancel the default
    assert "Recommended to make a backup of the save. May cause issues with gameplay. Continue at your own " in page
    assert "MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2" in page


@SKIP_WITHOUT_TOOLCHAIN
def test_owned_upgrades_reads_and_writes_the_games_own_records_and_no_writes_nothing(harness_exe):
    """Owned Upgrades (the owner, 2026-12-03): every one-time upgrade with a tick box that reads what the family owns
    (the 15 Home Improvements' bytes gs+0x2C..0x10C, the Anti-spam Software's gs+0x1CC, the six Special Upgrades in
    Slot N.ini); Yes writes exactly those records (the Brokerage Account bought or removed as the Special Upgrades page
    does), No writes nothing, and the question lists every change and what cannot be fully undone."""
    assert "owned: 22 rows" in run_case(harness_exe, "owned")


def test_owned_upgrades_is_a_button_on_the_story_page_and_its_text_is_translated():
    """The window opens from the Story / Cheat Upgrades page, lives in its own file, and every line it shows is in
    the translation template (data/vf1_patch_strings.json); its game calls are the store's and the Special Upgrades
    page's own."""
    import json
    import re
    story = (ROOT / "native" / "vf1fun" / "story_page.inc").read_text(encoding="utf-8")
    owned = (ROOT / "native" / "vf1fun" / "owned_upgrades.inc").read_text(encoding="utf-8")
    assert '#include "owned_upgrades.inc"' in story
    assert 'ID_ST_OWNED, TR_N(L"Owned Upgrades..."));' in story and "ShowOwnedUpgrades(dlg);" in story
    strings = {s["english"] for s in json.loads((ROOT / "data" / "vf1_patch_strings.json")
                                                .read_text(encoding="utf-8"))["strings"]}
    lines = re.findall(r'TR(?:_N)?\((L"(?:[^"\\]|\\.)*"(?:\s*L"(?:[^"\\]|\\.)*")*)\)', owned)
    assert len(lines) >= 20
    for line in lines + ['L"Owned Upgrades..."']:
        english = "".join(re.findall(r'L"((?:[^"\\]|\\.)*)"', line)).replace("\\n", "\n")
        assert english in strings, english
    # the game's own records and calls: theStoreScene::Buy's byte and trophies, the Special Upgrades page's purchases
    assert "case OU_HOME: return gs[OwnedHomeOffset(r.item)] != 0;" in owned
    assert "case OU_ANTISPAM: gs[0x1CC] = on ? 1 : 0; return;" in owned
    assert "IncrementProgress(Achievements, 0x2B, 1);" in owned
    for call in ("BuyBrokerage();", "FoodClubJoin();", "HireHelper(&gVillage.maidNext);",
                 "HireHelper(&gVillage.gardenerNext);", "ApplyVillageEffects();"):
        assert call in owned, call
    assert "MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2" in owned
    for call in ("MoneyAdjust", "FireEvent", "LogFamilyEvent"):
        assert call not in owned, call

def test_story_health_zero_asks_yes_no_first_and_no_writes_nothing():
    """The owner (2026-12-03): health may be set to 0, after a Yes / No warning that death or unpredictable behaviour
    may follow. No (the default) returns before anything is written, the other boxes too; Yes writes health through
    the game's own CVillagerState::SetHealth (0x48F820) and adds no death code of its own."""
    page = (ROOT / "native" / "vf1fun" / "story_page.inc").read_text(encoding="utf-8")
    assert "{ 0, 100 },            // health" in page
    assert 'TR_N(L"Health (0-100):")' in page and "Health (1-100)" not in page
    assert ('"A health of 0 is how the game marks someone who has died. Setting it may make this family "\n'
            '                  L"member die, or the game may behave unpredictably. Set health to 0 anyway?"') in page
    ask = page.split("static bool StoryHealthZero(", 1)[1].split("\n}\n", 1)[0]
    assert "MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) == IDYES" in ask
    assert "(StorySetHealthFn)0x48F820" in page and "kStoryCauseUnknown = -1" in page
    body = page.split("static void SetStoryValues(HWND dlg) {", 1)[1].split("\n}\n", 1)[0]
    ask_line = ("if (verdict == STORY_RISK && !(f == SF_HEALTH ? StoryHealthZero(dlg, why) : StoryRisk(dlg, why))) "
                "return;")
    assert ask_line in body
    # every question comes before the first write: No leaves every field as it was
    first_write = body.index("if (value[SF_AGE] >= 0)")
    assert body.index(ask_line) < body.index("if (!Confirm(dlg, ask)) return;") < first_write
    # no death code of its own: only the game's setter writes health
    for call in ("ReportDeath", "0x481CF0", "0x423E10", "STAT_HEALTH) ="):
        assert call not in page, call
    # VV's warning line under the boxes (owner 2026-12-07: "allow us to set these values to 0 ... use vv's dialog")
    assert 'TR_N(L"Warning: health 0 is how the game marks a death, so setting it asks Yes / No first.' in page


# ============================================================ Custom Events: writing an event in the game (VV's 302/310)
COMPILED_TEXT = "Event: From the folder\nText: Folder words.\nChoice: Fine\n"
WRITTEN_TEXT = """\
Event: Written in the game
Text: Hello {name}.

    A second paragraph with a \\ backslash and Zoë 日本語.
Choice: Go left
    Outcome: 3
    Result: Left, good.
    Money: 5 to 50
    Happiness: +10 everyone
    Outcome: 1
    Result: Left, bad.
    Health: -20 person
Choice: Go right
    Food: set 0
    House mess: 4
    Weeds: 2
    Clean house: yes
    Clean yard: yes
    Cure: person
    Promote: everyone
    Energy: -5
    Fed: +7 everyone
    Food: -20 to 30
    Sick: allergies everyone

Event: A quiet one
Text: Nothing much happens.
Result: It was quiet.
Money: +100

Event: Bare words
Text: Just words.
"""


def _loaded_dump(events, written) -> str:
    import vf1_custom_events as ce
    crlf = lambda s: s.replace("\n", "\r\n")  # noqa: E731  (the reader shows a line break as CR LF)
    out = [f"{len(events)} {len(events) - sum(written)}"]
    for e, w in zip(events, written):
        out.append(f"E|{e.title}|{int(e.risky)}|{len(e.pages)}|{int(w)}")
        for p in e.pages:
            out.append(f"P|{crlf(p.text)}|{len(p.choices)}")
            for c in p.choices:
                out.append(f"C|{c.label}|{len(c.outcomes)}")
                for o in c.outcomes:
                    out.append(f"O|{o.weight}|-1|{len(o.effects)}|{crlf(o.result)}")
                    out.extend(f"X|{ce.EFFECT_CODES[x.kind]}|{x.a}|{x.b}|{x.target}" for x in o.effects)
    return "\n".join(out) + "\n"


@SKIP_WITHOUT_TOOLCHAIN
def test_an_event_written_in_the_game_is_saved_exactly_as_the_patcher_compiles_it(harness_exe, tmp_path):
    """The owner (2026-12-07): Custom Events "match vv!! it has the ability to write your own event in the window".
    The writer's checks are the patcher's (every effect box's range, 0 refused where it changes nothing, F08 refusing
    the sickness, the title / text / button-word limits counted as the patcher counts them); three events written in
    the game are saved byte for byte as vf1_custom_events.compile_events writes the same events from a .txt file; the
    real Write an Event window's Cancel changes neither the list nor the file, its OK saves; a delete restores the
    file; and the DLL's own reader reads the compiled file and the written one back (the written ones marked)."""
    import vf1_custom_events as ce
    compiled = ce.parse(COMPILED_TEXT, "c.txt")
    (tmp_path / ce.COMPILED_NAME).write_bytes(ce.compile_events(compiled)[0])
    run = subprocess.run([str(harness_exe), "writer", str(tmp_path)], capture_output=True, timeout=120)
    out = run.stdout.decode("utf-8", "replace")
    assert run.returncode == 0, out + run.stderr.decode("utf-8", "replace")
    written = ce.parse(WRITTEN_TEXT, "w.txt")
    assert [e.problems for e in written] == [[], [], []]
    data, _ = ce.compile_events(written)
    assert (tmp_path / "after three.dat").read_bytes() == data
    assert (tmp_path / "Written Custom Events.dat").read_bytes() == data
    assert not list(tmp_path.glob("*.new"))                     # the save's new file replaced the old one
    assert out == _loaded_dump(compiled + written, [False, True, True, True])


def test_the_custom_events_windows_are_vvs_with_cancel_and_save_beside_the_saves():
    """Cancel (IDCANCEL; Esc and the X the same) in Custom Events, Pick an Event and every writer window; written events
    are saved in the Patcher Data folder beside the saves (never the patcher's own folder, which a full patch
    replaces), through a new file that replaces the old one."""
    inc = (ROOT / "native" / "vf1fun" / "custom_events.inc").read_text(encoding="utf-8")
    events = (ROOT / "native" / "vf1fun" / "events.inc").read_text(encoding="utf-8")
    features = (ROOT / "native" / "vf1fun" / "features.inc").read_text(encoding="utf-8")
    for name in ("CustomEventsTemplate", "CeWriterTemplate", "CeAnswerTemplate", "CeOutcomeTemplate"):
        body = inc.split(f"static Template &{name}() {{", 1)[1].split("\n}\n", 1)[0]
        assert 'IDCANCEL, TR_N(L"Cancel"));' in body, name
    body = events.split("static Template &PickEventTemplate() {", 1)[1].split("\n}\n", 1)[0]
    assert 'IDCANCEL, TR_N(L"Cancel"));' in body and "ES_READONLY" in body and "ID_PE_DESC" in body
    assert 'wcscat_s(out, cap, L"\\\\Written Custom Events.dat");' in inc
    assert "PatcherDataFolder(out, cap, make)" in inc and "static bool PatcherDataFolder(" in features
    assert "MoveFileExW(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)" in inc
    # the patcher's limits, the same numbers
    import vf1_custom_events as ce
    for name, value in (("TITLE", ce.MAX_TITLE), ("CHOICE", ce.MAX_CHOICE), ("TEXT", ce.MAX_TEXT),
                        ("MONEY", ce.MAX_MONEY), ("FOOD", ce.MAX_FOOD), ("WEIGHT", ce.MAX_WEIGHT), ("MESS", ce.MAX_MESS)):
        assert f"CE_MAX_{name} = {value}" in inc, name
    assert "CE_MAX_CHOICES = 4" in inc and "CE_MAX_OUTCOMES = 8" in inc and "CE_MAX_EFFECTS = 16" in inc
    assert f"kCeSickFilter = 1u << {ce.FILTER_IDS.index('F08')};" in inc
