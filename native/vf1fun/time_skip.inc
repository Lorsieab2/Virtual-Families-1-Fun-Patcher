// time_skip.inc -- Choose Time Skip Amount, on the Time Controls page (setting TimeControls). Included after
// services.inc (it sells at the Time Warp's price).
//
// The Virtual Villagers Fun Patcher's Story / Cheat upgrade of the same name (VVFP-ref, origin/main:
// native/vvfp_story_upgrades/story_time_skip.inc; the owner, 2026-10-10: "add a cheat upgrade: Choose Time Skip Amount
// (costs same as the normal upgrade). Choose a number of years to skip from 1-72."), asked for in Virtual Families by
// the owner on 2026-12-07: "from vv: pick time warp, time warp etc from tech screen upgrades".
//
// AS IN VV:
//   * the player types 1 to 72 years; the family moves forward that many years as a run of the Time Warp's own
//     advance, one Time Warp at a time, the game running normally between them, so a baby born in one step grows
//     through the next, and birthdays, leaving home and old age all happen by the game's own rules;
//   * it costs what the Time Warp costs (Virtual Families 1: the store's $2,000 x the Prices slider; free with Free
//     and Guaranteed Cheats), charged once, with the first step. Cancel, or a family that cannot afford it, charges
//     nothing;
//   * it is refused while the game is paused, with VV's words ("... is unavailable while the game is paused. No tech
//     points have been deducted.", money here), and no step ever lands while the game is paused, the first included:
//     every step, the first too, is made by the tick below, never by the button;
//   * a step waits while the game is paused, while one of the game's own dialogs or a popup of this patcher's is up,
//     and until the game has run unpaused on its own for kTimeSkipSettleMs since then (and since the last step),
//     counted only between two main-scene frames at most kTimeSkipFrameGapMs apart; a longer gap, a pause or a popup
//     starts the count again from 0;
//   * the game's own dialogs (VF1 1.0's ldwDialog::DoModal 0x401B10, its own loop): every e-mail and pop-up event
//     (the chooser 0x41B1F0, 0x41B2C5), every question and message box (Start Over, quit, the house, the family
//     tree's person, the job and store boxes...) is run with "update the parent" 0, so its loop never runs the scene
//     behind it (0x401C60 calls the parent's update only when +0xC is set): theGame::GameUpdate, and the tick with
//     it, does not run at all while one is up, and the frame after it comes more than kTimeSkipFrameGapMs late. The
//     one dialog run with "update the parent" 1 is the tutorial tip (CTutorialTip 0x56B0A8, 0x44E650 -> 0x44E744),
//     which marks itself showing in its +0x630 byte (set at 0x44E6A7 before DoModal, cleared at 0x44E632 after it;
//     the game's own reader 0x44E2C0): the tick holds while it is set. The store, the computer, the family tree and
//     the menus are other scenes (theGameState +0x1B300 not 0), where the tick is not called;
//   * loading a save, Start Over or a new family drops the rest, and so does a family with no one left at home; then
//     no closing message is shown (a cut-short skip is not "N years have passed");
//   * when the last step is made a message says "N years have passed."
//
// VIRTUAL FAMILIES 1'S OWN TIME: the Time Warp (features.inc, TimeWarp: VF2's, step for step) lives 61 age units at
// once, 20 a year (3 years and 1 unit); VV's is 3, 6 or 12 years by the game speed, VV's own clock. Here every step is
// TimeWarpBy with whole years only, at most kTimeSkipStepYears (60 units, under the time-flow upkeep's 86,400-second
// cap at the slowest speed, the same path as the Time Warp's 61), so N years are exactly N x 20 units, and the money
// the step brings is capped at $250 a year, the Time Warp's $750 for its 3 years.
//
// THE LOG (everything is logged; the owner, 2026-12-06): each step is one Family History "Time Warp" record, with the
// Time Warp's own lines (Cost, Age units added) and "Changed by: Choose Time Skip Amount (years X to Y of N)"; the
// price is on the first step's record, $0 on the rest. A skip that is cut short ends with a "Time Skip" record saying
// how many of the years were lived and why it stopped; a finished one ends with "Time Skip" too.

enum { kTimeSkipMinYears = 1, kTimeSkipMaxYears = 72, kTimeSkipStepYears = 3, kTimeSkipUnitsPerYear = 20 };
static const DWORD kTimeSkipSettleMs = 1000;
static const DWORD kTimeSkipFrameGapMs = 250;
static const float kTimeSkipGainPerYear = 250.f;   // the Time Warp's $750 cap on what 3 years bring

static struct {
    bool active;
    int total;          // the years asked for
    int remaining;      // years still to go
    int done;           // years lived so far
    bool charged;       // the first step (and its price) is made
    DWORD settleMs;     // running time since the last step, the last pause or the last dialog
    DWORD lastFrame;    // the last frame's tick, 0 = none counted
} gTimeSkip;

// The tutorial tip is up (see above): its showing byte, read only when the game's own code still is VF1 1.0's (the
// reader 0x44E2C0 "mov al,[ecx+0x630]; ret" and the tip's address in the caller 0x445469 "mov ecx,0x56B0A8").
static const unsigned kTutorialTip = 0x56B0A8;
static bool TimeSkipTipShowing() {
    static int known = -1;
    if (known < 0) {
        static const unsigned char reader[] = { 0x8A, 0x81, 0x30, 0x06, 0x00, 0x00, 0xC3 };
        static const unsigned char caller[] = { 0xB9, 0xA8, 0xB0, 0x56, 0x00, 0xE8 };
        known = memcmp((const void *)0x44E2C0, reader, sizeof reader) == 0 &&
                memcmp((const void *)0x445469, caller, sizeof caller) == 0;
    }
    return known && *(const unsigned char *)(kTutorialTip + 0x630) != 0;
}

// Why a step may not land now: the game paused, a tutorial tip up, or this patcher's own popup up.
static bool TimeSkipHeld() { return GamePaused() || TimeSkipTipShowing() || gIg.active; }

// The years of the next step: at most kTimeSkipStepYears, the last step what is left. Pure.
static int TimeSkipStepYears(int remaining) {
    if (remaining <= 0) return 0;
    return remaining < kTimeSkipStepYears ? remaining : kTimeSkipStepYears;
}

// Whether `years` is a number the upgrade takes. Pure.
static bool TimeSkipYearsValid(int years) { return years >= kTimeSkipMinYears && years <= kTimeSkipMaxYears; }

// What it costs now: the Time Warp's own price (services.inc; free with Free and Guaranteed Cheats).
static int TimeSkipPrice() { return TimeControlsWarpPrice(); }

// Someone at home the years can age (the Time Warp ages everyone at home).
static bool TimeSkipAnyoneHome() {
    for (int i = 0; i < VillagerSlots; ++i)
        if (VillagerPresent(i) && !Villager(i)[0x13578]) return true;
    return false;
}

// "1 year" / "N years", translated, into `out`.
static const wchar_t *TimeSkipYearsText(int years, wchar_t *out, int cap) {
    if (years == 1) wcscpy_s(out, cap, TR(L"1 year"));
    else swprintf(out, cap, TR(L"%d years"), years);
    return out;
}

// The step's Family History record (English, as every log line).
static void TimeSkipLogStep(int years, int cost) {
    if (!LogOn() || !LogsRecord) return;
    int units = years * kTimeSkipUnitsPerYear;
    wchar_t lines[400];
    swprintf(lines, 400, LOG_EN(L"Cost: $%d\nAge units added: %d (%d %ls)\nChanged by: Choose Time Skip Amount (years "
                                L"%d to %d of %d)\n"),
             cost, units, years, years == 1 ? LOG_EN(L"year") : LOG_EN(L"years"), gTimeSkip.done - years + 1,
             gTimeSkip.done, gTimeSkip.total);
    LogsRecord(LOG_EN(L"Time Warp"), -1, lines);
}

// The skip's last record: how many of the years were lived, and why it ended.
static void TimeSkipLogEnd(const wchar_t *why) {
    if (!LogOn() || !LogsRecord) return;
    wchar_t lines[400];
    swprintf(lines, 400, LOG_EN(L"Years asked for: %d\nYears lived: %d\nEnded: %ls\n"), gTimeSkip.total,
             gTimeSkip.done, why);
    LogsRecord(LOG_EN(L"Time Skip"), -1, lines);
}

// One step: the Time Warp's advance for the next years, then its record. `cost` is charged with it (the first step).
static void TimeSkipStep(int cost) {
    int years = TimeSkipStepYears(gTimeSkip.remaining);
    if (years <= 0) return;
    TimeWarpBy((unsigned)(years * kTimeSkipUnitsPerYear), kTimeSkipGainPerYear * (float)years);
    if (cost) MoneyAdjust(Money, (float)-cost, false);
    gTimeSkip.remaining -= years;
    gTimeSkip.done += years;
    gTimeSkip.settleMs = 0;
    gTimeSkip.lastFrame = 0;
    TimeSkipLogStep(years, cost);
}

// The closing message, once the last step is made.
static void TimeSkipFinish(HWND owner) {
    gTimeSkip.active = false;
    TimeSkipLogEnd(LOG_EN(L"finished"));
    wchar_t s[200];
    if (gTimeSkip.done == 1) wcscpy_s(s, 200, TR(L"Time Skip: 1 year has passed."));
    else swprintf(s, 200, TR(L"Time Skip: %d years have passed."), gTimeSkip.done);
    if (owner) {
        Message(owner, s);
    } else {
        LeaveFullscreen windowed;
        Message(GameWindow(), s);
    }
}

// The rest of a skip under way is dropped (features.inc: a load, Start Over or a new family; or no one left at home).
static void TimeSkipStop(const wchar_t *why) {
    if (!gTimeSkip.active) return;
    gTimeSkip.active = false;
    TimeSkipLogEnd(why);
}
static void TimeSkipDrop() { TimeSkipStop(LOG_EN(L"stopped early: another save was loaded or a new family started")); }

// Every main-scene frame (features.inc, FeaturesTick): the next step once the game has run on its own long enough.
static void TimeSkipTick() {
    if (!gTimeSkip.active) return;
    if (!CurrentFamily() || GameOver() || !TimeSkipAnyoneHome()) {
        TimeSkipStop(LOG_EN(L"stopped early: no one is left at home"));
        return;
    }
    DWORD now = GetTickCount();
    if (TimeSkipHeld()) {                           // paused, or a dialog is up: the count starts again after it
        gTimeSkip.settleMs = 0;
        gTimeSkip.lastFrame = 0;
        return;
    }
    if (gTimeSkip.lastFrame && now - gTimeSkip.lastFrame <= kTimeSkipFrameGapMs)
        gTimeSkip.settleMs += now - gTimeSkip.lastFrame;
    else
        gTimeSkip.settleMs = 0;                     // the first frame, or one after a gap (a game dialog, a menu)
    gTimeSkip.lastFrame = now ? now : 1;
    if (gTimeSkip.settleMs < kTimeSkipSettleMs) return;
    int cost = 0;
    if (!gTimeSkip.charged) {                       // the first step: the price, if the family still has it
        cost = TimeSkipPrice();
        if (CurrentMoney() < cost) {
            TimeSkipStop(LOG_EN(L"stopped before the first step: not enough money, nothing was charged"));
            wchar_t s[300];
            swprintf(s, 300, TR(L"Choose Time Skip Amount costs $%d, the same as the Time Warp. Your family no longer "
                                L"has enough money, so the time skip did not start. Nothing was charged."), cost);
            LeaveFullscreen windowed;
            Message(GameWindow(), s);
            return;
        }
        gTimeSkip.charged = true;
    }
    TimeSkipStep(cost);
    if (gTimeSkip.remaining <= 0) TimeSkipFinish(0);
}

// ---- the years box
enum { ID_TS_YEARS = 590, ID_TS_NOTE };

static INT_PTR CALLBACK TimeSkipYearsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        SendDlgItemMessageW(dlg, ID_TS_YEARS, EM_LIMITTEXT, 2, 0);
        SetDlgItemInt(dlg, ID_TS_YEARS, kTimeSkipMinYears, FALSE);
        wchar_t s[400];
        int price = TimeSkipPrice();
        if (price) swprintf(s, 400, TR(L"The family moves forward one Time Warp at a time (up to 3 years each), and the "
                                       L"game runs normally after each: birthdays, babies, leaving home and old age "
                                       L"all happen as after a Time Warp. It costs $%d once, the Time Warp's price. "
                                       L"Keep the game running (not paused) until it is done."), price);
        else wcscpy_s(s, 400, TR(L"The family moves forward one Time Warp at a time (up to 3 years each), and "
                                         L"the game runs normally after each: birthdays, babies, leaving home and old "
                                         L"age all happen as after a Time Warp. It is free: Free and Guaranteed Cheats "
                                         L"is on. Keep the game running (not paused) until it is done."));
        SetDlgItemTextW(dlg, ID_TS_NOTE, s);
        SetFocus(GetDlgItem(dlg, ID_TS_YEARS));
        SendDlgItemMessageW(dlg, ID_TS_YEARS, EM_SETSEL, 0, -1);
        return FALSE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == IDOK) {
            BOOL ok = FALSE;
            int years = (int)GetDlgItemInt(dlg, ID_TS_YEARS, &ok, FALSE);
            if (!ok || !TimeSkipYearsValid(years)) {
                Message(dlg, TR(L"Enter a number of years from 1 to 72."));
                SetFocus(GetDlgItem(dlg, ID_TS_YEARS));
                SendDlgItemMessageW(dlg, ID_TS_YEARS, EM_SETSEL, 0, -1);
                return TRUE;
            }
            EndDialog(dlg, years);
            return TRUE;
        }
        if (LOWORD(wp) == IDCANCEL) { EndDialog(dlg, 0); return TRUE; }
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &TimeSkipTemplate() {
    static Template t;
    t.Begin(TR_N(L"Choose Time Skip Amount"), 260, 112);
    t.Item(STATIC, SS_LEFT, 8, 10, 150, 10, -1, TR_N(L"How many years to skip? (1-72)"));
    t.Item(EDIT, ES_LEFT | ES_NUMBER | WS_BORDER | WS_TABSTOP, 160, 8, 40, 13, ID_TS_YEARS, L"");
    t.Item(STATIC, SS_LEFT, 204, 10, 48, 10, -1, TR_N(L"years"));
    t.Item(STATIC, SS_LEFT, 8, 28, 244, 56, ID_TS_NOTE, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 120, 90, 64, 16, IDOK, TR_N(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 188, 90, 64, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

// The years the player chose, or 0 (Cancel).
static int TimeSkipAskYears(HWND owner) {
    return (int)DialogBoxIndirectParamW(Module, TimeSkipTemplate().Get(), owner, TimeSkipYearsProc, 0);
}

// VV's refusal (story_time_skip.inc), with money for VV's tech points.
static const wchar_t *TimeSkipPausedText() {
    return TR(L"Choose Time Skip Amount is unavailable while the game is paused. No money has been deducted.");
}

// Starts a skip of `years` (already confirmed): 0 when under way, else why not. Nothing is stepped or charged here:
// the tick makes every step, the first with the price, once the game has run unpaused for a moment.
static const wchar_t *TimeSkipStart(int years) {
    if (!TimeSkipYearsValid(years)) return TR(L"Enter a number of years from 1 to 72.");
    if (gTimeSkip.active) return TR(L"A time skip is already under way. Keep the game running until it is done.");
    if (GamePaused()) return TimeSkipPausedText();
    if (!CurrentFamily() || !TimeSkipAnyoneHome()) return TR(L"There is no one at home to move forward in time.");
    int price = TimeSkipPrice();
    if (CurrentMoney() < price) return TR(L"You don't have enough money for that.");
    gTimeSkip.active = true;
    gTimeSkip.total = gTimeSkip.remaining = years;
    gTimeSkip.done = 0;
    gTimeSkip.charged = false;
    gTimeSkip.settleMs = 0;
    gTimeSkip.lastFrame = 0;
    return 0;
}

// Time Controls' Choose Time Skip Amount button (pages.inc): asks for the years, the price, then starts it.
static void TimeSkipClicked(HWND dlg) {
    wchar_t s[600], n[32];
    const wchar_t *item = LOG_EN(L"Choose Time Skip Amount");
    if (GamePaused() && !gTimeSkip.active) {
        Message(dlg, TimeSkipPausedText());
        LogPurchase(PURCHASE_REFUSED, item, 0, TimeSkipPrice(), LOG_EN(L"the game is paused"));
        return;
    }
    if (gTimeSkip.active) {
        swprintf(s, 600, TR(L"A time skip is already under way (%ls to go). Keep the game running until it is done."),
                 TimeSkipYearsText(gTimeSkip.remaining, n, 32));
        Message(dlg, s);
        LogPurchase(PURCHASE_REFUSED, item, 0, TimeSkipPrice(), LOG_EN(L"a time skip is already under way"));
        return;
    }
    if (!CurrentFamily() || !TimeSkipAnyoneHome()) {
        Message(dlg, TR(L"There is no one at home to move forward in time."));
        LogPurchase(PURCHASE_REFUSED, item, 0, TimeSkipPrice(), LOG_EN(L"no one is at home"));
        return;
    }
    int years = TimeSkipAskYears(dlg);
    if (!TimeSkipYearsValid(years)) {                            // Cancel: nothing said, nothing charged
        if (years == 0)
            LogPurchase(PURCHASE_CANCELLED, item, 0, TimeSkipPrice(), LOG_EN(L"Cancel, Esc or the window's X"));
        return;
    }
    int price = TimeSkipPrice();
    wchar_t logYears[32];
    swprintf(logYears, 32, LOG_EN(L"Years: %d"), years);
    TimeSkipYearsText(years, n, 32);
    if (price) swprintf(s, 600, TR(L"Do you want to buy Choose Time Skip Amount (%ls) for $%d? The family moves forward "
                                   L"%ls, one Time Warp at a time."), n, price, n);
    else swprintf(s, 600, TR(L"Do you want Choose Time Skip Amount (%ls)? It is free: Free and Guaranteed Cheats is on. "
                             L"The family moves forward %ls, one Time Warp at a time."), n, n);
    if (!Confirm(dlg, s)) {
        LogPurchase(PURCHASE_CANCELLED, item, logYears, price, LOG_EN(L"No on the price question"));
        return;
    }
    if (price && CurrentMoney() < price) {
        swprintf(s, 600, TR(L"Choose Time Skip Amount costs $%d, the same as the Time Warp. Your family has $%.0f, which "
                            L"is not enough. Nothing was changed."), price, CurrentMoney());
        Message(dlg, s);
        swprintf(s, 600, LOG_EN(L"not enough money ($%.0f)"), CurrentMoney());
        LogPurchase(PURCHASE_REFUSED, item, logYears, price, s);
        return;
    }
    const wchar_t *why = TimeSkipStart(years);
    if (why) {
        Message(dlg, why);
        LogPurchase(PURCHASE_REFUSED, item, logYears, price, LOG_EN(L"it could not start now"));
        return;
    }
    swprintf(s, 600, TR(L"The time skip of %ls is on its way: the first Time Warp comes once the game has run for a "
                        L"moment. Keep the game running (not paused): a message will say when it is done."), n);
    Message(dlg, s);
}
