// time_skip.inc -- Choose Time Skip Amount, on the Time Controls page (setting TimeControls) and in the Details
// screen's Upgrades window (details_upgrades.inc, priced in money: the owner, 2026-12-11; not on the Story page).
// Included after services.inc (it sells at the Time Warp's price) and event_mail.inc (its file is kept as that one's).
//
// The Virtual Villagers Fun Patcher's Story / Cheat upgrade of the same name (VVFP repository:
// native/vvfp_story_upgrades/story_time_skip.inc; the owner, 2026-10-10: "add a cheat upgrade: Choose Time Skip Amount
// (costs same as the normal upgrade). Choose a number of years to skip from 1-72."), asked for in Virtual Families by
// the owner on 2026-12-07: "from vv: pick time warp, time warp etc from tech screen upgrades". Its words, titles and
// records are the ones Virtual Families 1 and 2 share (the area 1 spec, 2026-12-11: VV's words with "family" for
// "village" and "$N" for "N tech points").
//
// AS IN VV:
//   * the player types 1 to 72 years; the family moves forward that many years as a run of the Time Warp's own
//     advance, one Time Warp at a time, the game running normally between them, so a baby born in one step grows
//     through the next, and birthdays, leaving home and old age all happen by the game's own rules;
//   * the checks come in VV's order: paused (refused before anything opens), a skip already under way ("Not right
//     now"), nobody at home, the years, the price question (OK / Cancel), the money ("Not enough money"), then it
//     starts;
//   * it costs what the Time Warp costs (Virtual Families 1: the store's $2,000 x the Prices slider; free with Free
//     and Guaranteed Cheats), charged once, with the first step. Cancel, or a family that cannot afford it, charges
//     nothing;
//   * no step ever lands while the game is paused, the first included: every step, the first too, is made by the tick
//     below, never by the button;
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
//   * a Time Warp bought while a skip is under way is refused ("Not right now") and logged: it would add its 3 years
//     in the middle of the run;
//   * when the last step is made a box titled "Time Skip" says "N years have passed."
//
// THE SKIP SURVIVES A QUIT (VV's story_queue.inc keeps a bought purchase in a per-slot file): after each save of slots
// 1-5 the skip under way, {years asked for, done, left, charged}, is written to
//     "<save folder>\Virtual Families 1 Patcher Data\Time Skip\<save file>.dat"
// bound to the save just written (its FNV-1a 64 and size, as event_mail.inc binds its file), atomically (.tmp, then
// MoveFileEx). Loading that same save goes on with the skip where the save left it, with no new charge (a skip saved
// before its first step still charges then, once). A file that belongs to another save (another family, or a save
// changed since) is never used: its skip ends with a "Time Skip" record and the file is kept aside. A save made with no
// skip under way writes an empty record. A load drops what is in memory first: a skip that waits in the loaded save
// comes back from its file; one that was never saved ends with a record. The game's load runs with the Family History
// log shut (vf1logs.dll writes nothing during a load), so a record a load brings is written at the next frame, into
// the log of the save it belongs to (VF1Logs_RecordSlot).
//
// VIRTUAL FAMILIES 1'S OWN TIME: the Time Warp (features.inc, TimeWarp: VF2's, step for step) lives 61 age units at
// once, 20 a year (3 years and 1 unit); VV's is 3, 6 or 12 years by the game speed, VV's own clock. Here every step is
// TimeWarpBy with whole years only, at most kTimeSkipStepYears (60 units, under the time-flow upkeep's 86,400-second
// cap at the slowest speed, the same path as the Time Warp's 61), so N years are exactly N x 20 units, and the money
// the step brings is capped at $250 a year, the Time Warp's $750 for its 3 years.
//
// THE LOG (everything is logged; the owner, 2026-12-06): a "Time Skip" record when it starts (the years asked for and
// the cost); each step a Family History "Time Warp" record, with the Time Warp's own lines (Cost, Age units added) and
// "Changed by: Choose Time Skip Amount (years X to Y of N)", the price on the first step's record, $0 on the rest; and
// a "Time Skip" record when it ends: "Ended: finished." or "Ended: stopped early. <why>."; and one when a load brings a
// saved skip back: "Resumed: the time skip resumed from the save at year N of M." Every purchase that does not
// happen is a "Purchase cancelled" or "Purchase refused" record.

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
    int slot;           // the save slot (1-5) of the family it is for, 0 when not known
    bool inSave;        // the last save of that slot holds it: loading that save goes on with it
    DWORD settleMs;     // running time since the last step, the last pause or the last dialog
    DWORD lastFrame;    // the last frame's tick, 0 = none counted
} gTimeSkip;

// A "Time Skip" end record a load brought, written at the next frame into its slot's log (see above).
static struct { int total, done; wchar_t why[160]; bool waiting; } gTimeSkipEnds[6];
// A skip a load brought back from its save: its "Time Skip" record ("Resumed: ..."), written at the next frame.
static struct { int slot, total, done; bool charged, waiting; } gTimeSkipResumed;

// The slot of the family being played (theGameState +0x1B188: 1-5, else 0).
static int TimeSkipSlotNow() {
    unsigned char *gs = (unsigned char *)GameStateGet();
    int slot = gs ? *(int *)(gs + 0x1B188) : 0;
    return slot >= 1 && slot <= 5 ? slot : 0;
}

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

// A skip is under way (services.inc and pages.inc refuse a Time Warp then).
static bool TimeSkipUnderWay() { return gTimeSkip.active; }

// "$50,000": a price as the Details screen's Upgrades window writes its prices (details_upgrades.inc uses it too).
static void DuMoney(wchar_t *out, int cap, long long amount) {
    wchar_t digits[32];
    swprintf(digits, 32, L"%lld", amount < 0 ? -amount : amount);
    int n = (int)wcslen(digits), k = 0;
    wchar_t buf[48];
    if (amount < 0) buf[k++] = L'-';
    buf[k++] = L'$';
    for (int i = 0; i < n; ++i) {
        buf[k++] = digits[i];
        if ((n - 1 - i) % 3 == 0 && i < n - 1) buf[k++] = L',';
    }
    buf[k] = 0;
    wcscpy_s(out, cap, buf);
}

// The family can pay `price` now (one test for the button, the start and the first step: a free skip always can).
static bool TimeSkipCanPay(int price) { return price <= 0 || CurrentMoney() >= price; }

// The button's label: "Choose Time Skip Amount ($2,000)..." or "Choose Time Skip Amount (free)...", translated.
static const wchar_t *TimeSkipButtonText(wchar_t *out, int cap) {
    int price = TimeSkipPrice();
    wchar_t cost[48];
    DuMoney(cost, 48, price);
    if (price) swprintf(out, cap, TR(L"Choose Time Skip Amount (%ls)..."), cost);
    else wcscpy_s(out, cap, TR(L"Choose Time Skip Amount (free)..."));
    return out;
}

// "A time skip is already under way (N more years to go). Keep the game running until it is done.", translated.
static const wchar_t *TimeSkipUnderWayText(wchar_t *out, int cap) {
    if (gTimeSkip.remaining == 1)
        wcscpy_s(out, cap, TR(L"A time skip is already under way (1 more year to go). Keep the game running until it "
                              L"is done."));
    else
        swprintf(out, cap, TR(L"A time skip is already under way (%d more years to go). Keep the game running until "
                              L"it is done."), gTimeSkip.remaining);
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

// The skip's first record: the years asked for and what it costs.
static void TimeSkipLogStart(int price) {
    if (!LogOn() || !LogsRecord) return;
    wchar_t lines[200];
    swprintf(lines, 200, LOG_EN(L"Years asked for: %d\nCost: $%d\n"), gTimeSkip.total, price);
    LogsRecord(LOG_EN(L"Time Skip"), -1, lines);
}

// The skip's last record's lines: how many of the years were lived, and why it ended (`why` 0: finished; else a
// plain sentence, "Ended: stopped early. <why>").
static void TimeSkipEndLines(wchar_t *lines, int cap, int total, int done, const wchar_t *why) {
    if (why) swprintf(lines, cap, LOG_EN(L"Years asked for: %d\nYears lived: %d\nEnded: stopped early. %.150ls\n"),
                      total, done, why);
    else swprintf(lines, cap, LOG_EN(L"Years asked for: %d\nYears lived: %d\nEnded: finished.\n"), total, done);
}

static void TimeSkipLogEnd(const wchar_t *why) {
    if (!LogOn() || !LogsRecord) return;
    wchar_t lines[400];
    TimeSkipEndLines(lines, 400, gTimeSkip.total, gTimeSkip.done, why);
    LogsRecord(LOG_EN(L"Time Skip"), -1, lines);
}

// An end record for `slot`'s log, written at the next frame (a load is under way: see above).
static void TimeSkipEndLater(int slot, int total, int done, const wchar_t *why) {
    if (slot < 1 || slot > 5) return;
    gTimeSkipEnds[slot].total = total;
    gTimeSkipEnds[slot].done = done;
    wcscpy_s(gTimeSkipEnds[slot].why, 160, why);
    gTimeSkipEnds[slot].waiting = true;
}

// The waiting end records, into their own slots' logs (the slot being played through the plain record, when this
// vf1logs.dll has no VF1Logs_RecordSlot).
static void TimeSkipWriteEnds() {
    for (int slot = 1; slot <= 5; ++slot) {
        if (!gTimeSkipEnds[slot].waiting) continue;
        gTimeSkipEnds[slot].waiting = false;
        if (!LogOn()) continue;
        wchar_t lines[400];
        TimeSkipEndLines(lines, 400, gTimeSkipEnds[slot].total, gTimeSkipEnds[slot].done, gTimeSkipEnds[slot].why);
        if (LogsRecordSlot) LogsRecordSlot(slot, LOG_EN(L"Time Skip"), -1, lines);
        else if (LogsRecord && slot == TimeSkipSlotNow()) LogsRecord(LOG_EN(L"Time Skip"), -1, lines);
    }
    if (gTimeSkipResumed.waiting) {          // after the ends: a skip that ended in this slot is older than this one
        gTimeSkipResumed.waiting = false;
        if (!LogOn()) return;
        wchar_t lines[400];
        swprintf(lines, 400, LOG_EN(L"Years asked for: %d\nYears lived: %d\nResumed: the time skip resumed from the "
                                    L"save at year %d of %d. %ls\n"),
                 gTimeSkipResumed.total, gTimeSkipResumed.done, gTimeSkipResumed.done + 1, gTimeSkipResumed.total,
                 gTimeSkipResumed.charged ? LOG_EN(L"It was paid for before the save, so nothing more is charged.")
                                          : LOG_EN(L"Its price is charged with its first step."));
        int slot = gTimeSkipResumed.slot;
        if (LogsRecordSlot) LogsRecordSlot(slot, LOG_EN(L"Time Skip"), -1, lines);
        else if (LogsRecord && slot == TimeSkipSlotNow()) LogsRecord(LOG_EN(L"Time Skip"), -1, lines);
    }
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

// The closing box, once the last step is made: VV's "Time Skip" notice.
static void TimeSkipFinish(HWND owner) {
    gTimeSkip.active = false;
    TimeSkipLogEnd(0);
    wchar_t s[200];
    if (gTimeSkip.done == 1) wcscpy_s(s, 200, TR(L"1 year has passed."));
    else swprintf(s, 200, TR(L"%d years have passed."), gTimeSkip.done);
    if (owner) {
        MessageTitled(owner, s, TR(L"Time Skip"));
    } else {
        LeaveFullscreen windowed;
        MessageTitled(GameWindow(), s, TR(L"Time Skip"));
    }
}

// The rest of a skip under way is dropped, with its end record (`why`: a plain sentence).
static void TimeSkipStop(const wchar_t *why) {
    if (!gTimeSkip.active) return;
    gTimeSkip.active = false;
    TimeSkipLogEnd(why);
}

// Start Over or a new family (features.inc, theGameState::Init): the skip ends with its family.
static void TimeSkipDrop() { TimeSkipStop(LOG_EN(L"A new family was started.")); }

// Before theGameState::Load (features.inc): the skip in memory is dropped. One that waits in its save comes back from
// its file when that save is loaded (TimeSkipAfterLoad); one that was never saved ends here, its record written at the
// next frame (the log is shut during a load).
static void TimeSkipBeforeLoad() {
    gTimeSkipResumed.waiting = false;            // brought back by a load that another load replaces at once
    if (!gTimeSkip.active) return;
    gTimeSkip.active = false;
    if (!gTimeSkip.inSave)
        TimeSkipEndLater(gTimeSkip.slot, gTimeSkip.total, gTimeSkip.done, LOG_EN(L"A save was loaded before it was done."));
}

// Every main-scene frame (features.inc, FeaturesTick): the waiting end records, then the next step once the game has
// run on its own long enough.
static void TimeSkipTick() {
    TimeSkipWriteEnds();
    if (!gTimeSkip.active) return;
    if (!CurrentFamily() || GameOver() || !TimeSkipAnyoneHome()) {
        TimeSkipStop(LOG_EN(L"No one is left at home."));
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
        if (!TimeSkipCanPay(cost)) {
            TimeSkipStop(LOG_EN(L"The family no longer had the money for the first step, so nothing was charged."));
            wchar_t s[300], money[48];
            DuMoney(money, 48, cost);
            swprintf(s, 300, TR(L"Choose Time Skip Amount costs %ls, the same as the Time Warp. Your family no longer "
                                L"has enough money, so the time skip did not start. No money has been deducted."), money);
            LeaveFullscreen windowed;
            MessageTitled(GameWindow(), s, TR(L"Choose Time Skip Amount"));
            return;
        }
        gTimeSkip.charged = true;
    }
    TimeSkipStep(cost);
    if (gTimeSkip.remaining <= 0) TimeSkipFinish(0);
}

// ---- the file
// Little-endian, 56 bytes: "VF1TSKIP", version 1, the file's size; the save file's FNV-1a 64 it belongs to (+16); the
// years asked for (+24, 0: no skip under way); the years done (+28); the save file's size (+32, at event_mail.inc's
// place, so the patcher's tools re-match both the same way); the years left (+36); charged 0 / 1 (+40); 0 (+44); the
// FNV-1a 64 of all before it.
static const unsigned kTimeSkipFileVersion = 1;
static const unsigned kTimeSkipFileSize = 56;

struct TimeSkipSaved { int total, done, left; bool charged; };

static void TimeSkipEncode(unsigned char *out, const TimeSkipSaved &s, unsigned long long saveSum, unsigned saveSize) {
    memset(out, 0, kTimeSkipFileSize);
    memcpy(out, "VF1TSKIP", 8);
    OutfitPut32(out + 8, kTimeSkipFileVersion);
    OutfitPut32(out + 12, kTimeSkipFileSize);
    OutfitPut32(out + 16, (unsigned)saveSum);
    OutfitPut32(out + 20, (unsigned)(saveSum >> 32));
    OutfitPut32(out + 24, (unsigned)s.total);
    OutfitPut32(out + 28, (unsigned)s.done);
    OutfitPut32(out + 32, saveSize);
    OutfitPut32(out + 36, (unsigned)s.left);
    OutfitPut32(out + 40, s.charged ? 1u : 0u);
    unsigned long long sum = OutfitFnv(out, kTimeSkipFileSize - 8);
    OutfitPut32(out + kTimeSkipFileSize - 8, (unsigned)sum);
    OutfitPut32(out + kTimeSkipFileSize - 4, (unsigned)(sum >> 32));
}

// The file's skip goes to `s`. 1: valid and for this save; 0: valid, for another save (or a save changed since);
// -1: damaged. A record with no skip under way has total 0.
static int TimeSkipDecode(const unsigned char *in, unsigned n, unsigned long long saveSum, unsigned saveSize,
                          TimeSkipSaved *s) {
    s->total = s->done = s->left = 0;
    s->charged = false;
    if (n != kTimeSkipFileSize || memcmp(in, "VF1TSKIP", 8) != 0 || OutfitGet32(in + 8) != kTimeSkipFileVersion
        || OutfitGet32(in + 12) != n)
        return -1;
    unsigned long long sum = OutfitFnv(in, n - 8);
    if (OutfitGet32(in + n - 8) != (unsigned)sum || OutfitGet32(in + n - 4) != (unsigned)(sum >> 32)) return -1;
    int total = (int)OutfitGet32(in + 24), done = (int)OutfitGet32(in + 28), left = (int)OutfitGet32(in + 36);
    unsigned charged = OutfitGet32(in + 40);
    if (total == 0) {
        if (done != 0 || left != 0 || charged != 0) return -1;
    } else if (!TimeSkipYearsValid(total) || done < 0 || left < 1 || done + left != total || charged > 1
               || (done > 0 && !charged)) {
        return -1;
    }
    s->total = total;
    s->done = done;
    s->left = left;
    s->charged = charged == 1;
    bool mine = OutfitGet32(in + 16) == (unsigned)saveSum && OutfitGet32(in + 20) == (unsigned)(saveSum >> 32)
             && OutfitGet32(in + 32) == saveSize;
    return mine ? 1 : 0;
}

// The save file and this file where the router (native/common/save_route.h) puts it: the older layout's "<save folder>\
// Virtual Families 1 Patcher Data\Time Skip\<save>.dat" or the save's own "...\Virtual Families 1 Patcher\Save <S>\
// Data\Time Skip\<save>.dat", and its folder. `link` (when given) is the link the router found on the way to the save's
// own place.
static bool TimeSkipPaths(void *state, int slot, char *save, char *folder, char *file, char *link = 0) {
    const char *s = ((SavePathFn)(*(void ***)state)[3])(state, slot);
    if (!s) return false;
    size_t n = strlen(s);
    if (n == 0 || n + 1 >= MAX_PATH) return false;
    static Vf1Route route;
    if (!vf1_route_sidecar(&route, s, "Time Skip", ".dat") || strlen(route.older) >= kOutfitPathCap) return false;
    memcpy(save, s, n + 1);
    memcpy(folder, route.folder, strlen(route.folder) + 1);
    memcpy(file, route.path, strlen(route.path) + 1);
    if (link) memcpy(link, route.link, strlen(route.link) + 1);
    return true;
}

// After theGameState::Load(slot) succeeded: the skip that waits in this save goes on, with no new charge; one that
// belongs to another save ends with a record and its file is kept aside.
static void TimeSkipAfterLoad(void *state, int slot) {
    if (slot < 1 || slot > 5) return;
    char save[MAX_PATH], folder[kOutfitPathCap], path[kOutfitPathCap];
    if (!TimeSkipPaths(state, slot, save, folder, path)) return;
    DWORD error = 0;
    HANDLE h = OutfitOpen(path, &error);
    if (h == INVALID_HANDLE_VALUE) {
        if (error != ERROR_FILE_NOT_FOUND && error != ERROR_PATH_NOT_FOUND)
            FunFileLog(path, "could not be read", error, "; it is kept, and read again at the next load.");
        return;
    }
    unsigned char file[kTimeSkipFileSize + 1];
    DWORD got = 0;
    BOOL ok = ReadFile(h, file, sizeof file, &got, 0);
    if (!ok) FunFileLog(path, "could not be read", GetLastError(), "; it is kept, and read again at the next load.");
    CloseHandle(h);
    unsigned long long saveSum = 0;
    unsigned saveSize = 0;
    if (!ok || !EvMailSaveSum(save, &saveSum, &saveSize)) return;   // read again at the next load
    TimeSkipSaved s;
    int r = TimeSkipDecode(file, got, saveSum, saveSize, &s);
    if (r < 0) { OutfitMoveAside(path); return; }                    // damaged: kept aside, never deleted
    if (s.total == 0) return;                                        // no skip was under way at that save
    if (r == 0) {
        TimeSkipEndLater(slot, s.total, s.done, LOG_EN(L"Another family or another version of this save was loaded."));
        OutfitMoveAside(path);
        return;
    }
    gTimeSkip.active = true;
    gTimeSkip.total = s.total;
    gTimeSkip.done = s.done;
    gTimeSkip.remaining = s.left;
    gTimeSkip.charged = s.charged;
    gTimeSkip.slot = slot;
    gTimeSkip.inSave = true;
    gTimeSkip.settleMs = 0;
    gTimeSkip.lastFrame = 0;
    gTimeSkipResumed.slot = slot;                // its record at the next frame (the log is shut during a load)
    gTimeSkipResumed.total = s.total;
    gTimeSkipResumed.done = s.done;
    gTimeSkipResumed.charged = s.charged;
    gTimeSkipResumed.waiting = true;
}

// After theGameState::Save(slot) succeeded: the file holds the skip under way now (or that none is), for the save just
// written.
static void TimeSkipAfterSave(void *state, int slot) {
    if (slot < 1 || slot > 5) return;
    char save[MAX_PATH], folder[kOutfitPathCap], path[kOutfitPathCap], temp[kOutfitPathCap + 8], link[kOutfitPathCap];
    if (!TimeSkipPaths(state, slot, save, folder, path, link)) return;
    bool mine = gTimeSkip.active && (gTimeSkip.slot == slot || gTimeSkip.slot == 0);
    if (!mine && vf2_long_GetFileAttributes(path) == INVALID_FILE_ATTRIBUTES) return;   // nothing to keep
    unsigned long long saveSum = 0;
    unsigned saveSize = 0;
    if (!EvMailSaveSum(save, &saveSum, &saveSize)) return;
    TimeSkipSaved s = { 0, 0, 0, false };
    if (mine) {
        s.total = gTimeSkip.total;
        s.done = gTimeSkip.done;
        s.left = gTimeSkip.remaining;
        s.charged = gTimeSkip.charged;
    }
    unsigned char file[kTimeSkipFileSize];
    TimeSkipEncode(file, s, saveSum, saveSize);
    char parent[kOutfitPathCap];
    snprintf(parent, sizeof parent, "%s", folder);
    char *cut = strrchr(parent, '\\');
    if (cut) { *cut = 0; vf2_long_CreateDirectory(parent, 0); }
    vf2_long_CreateDirectory(folder, 0);
    // its temporary file: beside it, or in the older place when that file's own place is a link (save_route.h)
    char helperLink[VF1_ROUTE_CAP + VF1_ROUTE_HELPER_ROOM];
    if (!vf1_route_temp(path, link, ".tmp", temp, sizeof temp, helperLink, sizeof helperLink)) {
        FunFileLog(path, "could not be written", ERROR_FILENAME_EXCED_RANGE, "; the one there is kept as it was.");
        return;
    }
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        FunFileLog(path, "could not be written", GetLastError(), "; the one there is kept as it was.");
        return;
    }
    DWORD written = 0, error = 0;
    BOOL ok = FunWriteWhole(h, file, kTimeSkipFileSize, &written, &error);
    CloseHandle(h);
    if (ok && !vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        ok = FALSE;
        error = GetLastError();
    }
    if (!ok) {
        vf2_long_DeleteFile(temp);   // the file itself is kept as it was; the temporary file goes
        FunFileLogShort(path, "could not be written", error, written, kTimeSkipFileSize, "; the one there is kept as it was.");
        return;
    }
    vf1_route_note_at(link, path);       // a link on the way to the save's own folder: written at the older place
    vf1_route_note_at(helperLink, temp);   // its temporary file written in the older place because of a link
    if (mine) {
        gTimeSkip.slot = slot;
        gTimeSkip.inSave = true;
    }
}

// ---- the years box
enum { ID_TS_YEARS = 590, ID_TS_NOTE };

static INT_PTR CALLBACK TimeSkipYearsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        SendDlgItemMessageW(dlg, ID_TS_YEARS, EM_LIMITTEXT, 2, 0);
        SetDlgItemInt(dlg, ID_TS_YEARS, kTimeSkipMinYears, FALSE);
        wchar_t s[400], money[48];
        int price = TimeSkipPrice();
        DuMoney(money, 48, price);
        if (price) swprintf(s, 400, TR(L"The family moves forward one Time Warp at a time (up to 3 years each), and the "
                                       L"game runs normally after each: birthdays, babies, leaving home and old age "
                                       L"all happen as after a Time Warp. It costs %ls once, the Time Warp's price. "
                                       L"Keep the game running (not paused) until it is done."), money);
        else wcscpy_s(s, 400, TR(L"The family moves forward one Time Warp at a time (up to 3 years each), and "
                                         L"the game runs normally after each: birthdays, babies, leaving home and old "
                                         L"age all happen as after a Time Warp. It is free: Free and Guaranteed Cheats "
                                         L"is on. Keep the game running (not paused) until it is done."));
        SetDlgItemTextW(dlg, ID_TS_NOTE, s);
        SetFocus(GetDlgItem(dlg, ID_TS_YEARS));
        SendDlgItemMessageW(dlg, ID_TS_YEARS, EM_SETSEL, 0, -1);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return FALSE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == IDOK) {
            BOOL ok = FALSE;
            int years = (int)GetDlgItemInt(dlg, ID_TS_YEARS, &ok, FALSE);
            if (!ok || !TimeSkipYearsValid(years)) {
                MessageTitled(dlg, TR(L"Enter a number of years from 1 to 72."), TR(L"Choose Time Skip Amount"));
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
static const wchar_t *TimeSkipNobodyText() {
    return TR(L"Nobody at home can move forward in time. No money has been deducted.");
}

// Starts a skip of `years` (already confirmed and paid for): 0 when under way, else why not. Nothing is stepped or
// charged here: the tick makes every step, the first with the price, once the game has run unpaused for a moment.
static const wchar_t *TimeSkipStart(int years) {
    static wchar_t underWay[300], poor[200];
    if (!TimeSkipYearsValid(years)) return TR(L"Enter a number of years from 1 to 72.");
    if (gTimeSkip.active) return TimeSkipUnderWayText(underWay, 300);
    if (GamePaused()) return TimeSkipPausedText();
    if (!CurrentFamily() || !TimeSkipAnyoneHome()) return TimeSkipNobodyText();
    int price = TimeSkipPrice();
    if (!TimeSkipCanPay(price)) {
        swprintf(poor, 200, TR(L"This costs $%d, and your family has $%.0f."), price, (double)CurrentMoney());
        return poor;
    }
    gTimeSkip.active = true;
    gTimeSkip.total = gTimeSkip.remaining = years;
    gTimeSkip.done = 0;
    gTimeSkip.charged = false;
    gTimeSkip.slot = TimeSkipSlotNow();
    gTimeSkip.inSave = false;
    gTimeSkip.settleMs = 0;
    gTimeSkip.lastFrame = 0;
    TimeSkipLogStart(price);
    return 0;
}

// A Time Warp bought while a skip is under way (Time Controls, the Services page): refused, told and logged. True when
// refused.
static bool TimeSkipRefusesTimeWarp(HWND dlg) {
    if (!gTimeSkip.active) return false;
    wchar_t s[300];
    MessageTitled(dlg, TimeSkipUnderWayText(s, 300), TR(L"Not right now"));
    LogPurchase(PURCHASE_REFUSED, LOG_EN(L"Time Warp"), 0, TimeControlsWarpPrice(), LOG_EN(L"A time skip is under way."));
    return true;
}

// The Choose Time Skip Amount button (Time Controls and the Details screen's Upgrades): VV's checks in VV's order,
// the years, the price question, the money, then it starts.
static bool TimeSkipClicked(HWND dlg) {
    wchar_t s[600];
    const wchar_t *title = TR(L"Choose Time Skip Amount");
    const wchar_t *item = LOG_EN(L"Choose Time Skip Amount");
    if (GamePaused()) {
        MessageTitled(dlg, TimeSkipPausedText(), title);
        LogPurchase(PURCHASE_REFUSED, item, 0, TimeSkipPrice(), LOG_EN(L"The game is paused."));
        return false;
    }
    if (gTimeSkip.active) {
        MessageTitled(dlg, TimeSkipUnderWayText(s, 600), TR(L"Not right now"));
        LogPurchase(PURCHASE_REFUSED, item, 0, TimeSkipPrice(), LOG_EN(L"A time skip is already under way."));
        return false;
    }
    if (!CurrentFamily() || !TimeSkipAnyoneHome()) {
        MessageTitled(dlg, TimeSkipNobodyText(), title);
        LogPurchase(PURCHASE_REFUSED, item, 0, TimeSkipPrice(), LOG_EN(L"Nobody at home can move forward in time."));
        return false;
    }
    int years = TimeSkipAskYears(dlg);
    if (!TimeSkipYearsValid(years)) {                            // Cancel: nothing said, nothing charged
        if (years == 0)
            LogPurchase(PURCHASE_CANCELLED, item, 0, TimeSkipPrice(),
                        LOG_EN(L"The player pressed Cancel, Esc or the window's X on the years box."));
        return false;
    }
    int price = TimeSkipPrice();
    wchar_t logYears[32];
    swprintf(logYears, 32, LOG_EN(L"Years: %d"), years);
    wchar_t ask[200], moves[200], money[48];    // each line translated on its own (the strings table has no CR LF)
    DuMoney(money, 48, price);
    if (years == 1) {
        swprintf(ask, 200, TR(L"Do you want to buy Choose Time Skip Amount (1 year) for %ls?"), money);
        wcscpy_s(moves, 200, TR(L"The family moves forward 1 year, one Time Warp at a time."));
    } else {
        swprintf(ask, 200, TR(L"Do you want to buy Choose Time Skip Amount (%d years) for %ls?"), years, money);
        swprintf(moves, 200, TR(L"The family moves forward %d years, one Time Warp at a time."), years);
    }
    _snwprintf_s(s, 600, _TRUNCATE, L"%ls\r\n%ls\r\n%ls", ask, moves, TR(L"Press OK to confirm, or Cancel."));
    if (!AskOkCancel(dlg, s, title)) {
        LogPurchase(PURCHASE_CANCELLED, item, logYears, price, LOG_EN(L"The player pressed Cancel on the price question."));
        return false;
    }
    if (!TimeSkipCanPay(price)) {
        NotEnoughMoney(dlg, price);
        swprintf(s, 600, LOG_EN(L"The family has only $%.0f."), (double)CurrentMoney());
        LogPurchase(PURCHASE_REFUSED, item, logYears, price, s);
        return false;
    }
    const wchar_t *why = TimeSkipStart(years);
    if (why) {                                                   // the family changed while the boxes were open
        MessageTitled(dlg, why, title);
        LogPurchase(PURCHASE_REFUSED, item, logYears, price, LOG_EN(L"It could not start now."));
        return false;
    }
    if (years == 1)
        wcscpy_s(s, 600, TR(L"The time skip of 1 year is on its way: the first Time Warp comes once the game has run for "
                            L"a moment. Keep the game running (not paused): a message will say when it is done."));
    else
        swprintf(s, 600, TR(L"The time skip of %d years is on its way: the first Time Warp comes once the game has run "
                            L"for a moment. Keep the game running (not paused): a message will say when it is done."),
                 years);
    MessageTitled(dlg, s, title);
    return true;
}
