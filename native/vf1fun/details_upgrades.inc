// details_upgrades.inc -- the Details screen's Upgrades button (setting DetailsUpgrades, on by default; the owner,
// 2026-12-07: "put the upgrades button that vv has in its details screen ... change appearance / set age to 18 / the
// upgrade that makes people up to 35 years younger / grant running"). Included after story_page.inc and
// appearance_page.inc.
//
// The Virtual Villagers Fun Patcher's Villager Details "Upgrades" button and its "Villager Upgrades" window
// (VVFP native/vv1_origins_icons: dialog 202, ShowOriginsPermanentChangeConfirm, ShowOriginsRowMessage, the
// Change Appearance picker ShowOriginsAppearancePicker; scripts/build_vv1_origins_feature.py: the rows' rules),
// for the family member the Details screen shows. VV's rows, costs and words, in Virtual Families 1's money:
//   Grant Youth (-35 years, min age 5)   $50,000   VV1: age - 700 units, at least 100 units (5 years)
//   Grant Running                        $40,000   VV1: the Running like into a free like place, its dislike removed
//   Set Age to 18                        $50,000   VV1: the age becomes 360 units
//   Change Appearance                    $5,000    VV1: charged once, only on an OK that changes something
// (VV's fifth row, Grant Full Mastery, was not asked for.) Under them, for the whole family (the owner, 2026-12-13:
// VV's Tech screen rows "Grant Running to All" and "Everyone Exactly 18", $1,000,000 each; VF has no Tech screen, so
// they are here, with Choose Time Skip Amount):
//   Grant Running to All Family Members  $1,000,000  VV2's ApplyVV2RunningToAll (vv2_origins_icons.c:540-593)
//   All Family Members are Exactly 18    $1,000,000  VV2's ApplyVV2AgeToAll (vv2_origins_icons.c:632-677)
//   Choose Time Skip Amount              (time_skip.inc: the whole family, at the Time Warp's price; the owner,
//                                        2026-12-11), also on Time Controls
// Every price goes through the Prices slider, and Free and Guaranteed Cheats makes it free, as every other Upgrades
// menu price.
//
// Virtual Families 1's own rules where VV's do not fit:
//   * a grown-up (18 or older, or with a career, a marriage or a baby on the way: story_page.inc's StoryWho) is never
//     made younger than 18 (the game never makes a grown-up young again); a child's floor is VV's 5 years. Grant Youth
//     never makes anyone older (VV1 would make a child under 5 five): such a child is "already full of youth".
//   * the age is MOVED, as VV1 moves it: a pregnancy's age at conception (+2AF8h) moves by the same amount, so the
//     pregnancy stays as far along.
//   * Running: Virtual Families 1 has three like places (VV1 four). Liking running is what makes a family member run
//     (the walk speed 0x48734F..0x4873C9: the "running" like, index 29, gives the running speed 15Eh).
//   * Change Appearance: Virtual Families 1 has no mask; its head look (Auto / Young / Old) is vf1headlook.dll's, the
//     skin tone vf1skin.dll's (free, as Villager Cheats', the owner 2026-12-04). The preview is drawn from the game's own
//     sprite sheets; nothing is written to the game before OK.
// Every upgrade bought is written to the Family History log (vf1logs.dll) with its price.
//
// Each row has VV's picture beside it and VV's checkmark badge on the picture (the owner, 2026-12-13): the icons are
// the Virtual Villagers patcher's own (assets/origins, byte for byte in native/vf1fun/origins: vf1fun.rc, recorded in
// data/origins_icons_source.json), the same picture per row as VV1's dialog 202 (vv1_origins_icons.rc:171-199: Grant
// Youth, Set Age to 18 and Change Appearance 106, Grant Running 108; the badge 109). VV shows the badge only on an owned
// Tech or Food Point Doubler, never on a Villager Upgrades row (vv1_origins_icons.c:2828-2852), so here it is hidden.

// The first DU_FAMILY rows are for the family member shown; the rest for the whole family.
enum { DU_YOUTH, DU_RUNNING, DU_AGE18, DU_LOOKS, DU_RUNNING_ALL, DU_AGE18_ALL, DU_LOOKS_ALL, DU_ROWS,
       DU_FAMILY = DU_RUNNING_ALL };
// VV's icon resources (vv1_origins_icons.rc:6-9): vf1fun.rc holds the ones used here.
enum { DU_ICON_YOUTH = 106, DU_ICON_RUNNING = 108, DU_ICON_CHECK = 109 };
struct DuRow { const wchar_t *name; const wchar_t *label; int cost; int icon; };
static const DuRow kDuRows[DU_ROWS] = {
    { TR_N(L"Grant Youth"), TR_N(L"Grant Youth (-35 years, min age 5; grown-ups min 18)"), 50000, DU_ICON_YOUTH },
    { TR_N(L"Grant Running"), TR_N(L"Grant Running"), 40000, DU_ICON_RUNNING },
    { TR_N(L"Set Age to 18"), TR_N(L"Set Age to 18"), 50000, DU_ICON_YOUTH },
    { TR_N(L"Change Appearance"), TR_N(L"Change Appearance"), 5000, DU_ICON_YOUTH },
    // VV2's Tech screen rows (vv2_origins_icons.rc:79-97: their pictures 108 and 106), "family members" for villagers
    { TR_N(L"Grant Running to All Family Members"), TR_N(L"Grant Running to All Family Members"), 1000000,
      DU_ICON_RUNNING },
    { TR_N(L"All Family Members are Exactly 18"), TR_N(L"All Family Members are Exactly 18"), 1000000, DU_ICON_YOUTH },
    // VV2's Tech screen row (vv2_origins_icons.rc:137-138: its picture 106), the owner's $450,000 (VV2's 450,000)
    { TR_N(L"Change Appearance for All"), TR_N(L"Change Appearance for All"), 450000, DU_ICON_YOUTH },
};
static const int kDuYearsOff = 35 * 20;      // VV1: 700 age units
static const int kDuChildFloor = 5 * 20;     // VV1: 100 age units
static const int kDuGrownFloor = 18 * 20;
static const int kDuAge18 = 18 * 20;         // VV1: 360 age units
static const int kDuOldUnits = 900;          // the game's old head from 45 years (vf1headlook_sites.h)
static const wchar_t kDuTitle[] = TR_N(L"Villager Upgrades");

// The results (VV1's ShowOriginsRowMessage statuses).
enum { DU_GO, DU_DONE, DU_NO_CHANGE, DU_NO_SLOT, DU_NO_SLOT_DISLIKE_REMOVED, DU_NOT_LIVING, DU_POOR, DU_ASKED_NO };

// What a row needs to know of the family member: their record and whether the game counts them grown up.
struct DuWho { unsigned char *v; int slot; bool living; bool grown; };

static int DuPrice(int row) { return gFreeCheats ? 0 : SliderPrice(kDuRows[row].cost); }

// DuMoney ("$50,000") is in time_skip.inc, included before this file: the time skip's price is written the same way.

// ---------------------------------------------------------------- the rules (pure: tests/test_details_upgrades.py)
static int *DuAge(unsigned char *v) { return (int *)(v + 0x2A34); }
static int *DuLikes(unsigned char *v) { return (int *)(v + 0x13620); }
static int *DuDislikes(unsigned char *v) { return (int *)(v + 0x1362C); }

// Grant Youth's new age: 35 years younger, never below the floor, never older than now.
static int DuYouthTarget(int age, bool grown) {
    int floor = grown ? kDuGrownFloor : kDuChildFloor;
    int target = age - kDuYearsOff;
    if (target < floor) target = floor;
    return target < age ? target : age;
}

// Whether the row would change anything (DU_GO), or why not. `like` / `dislike`: the Running entry's index in the
// likes and dislikes lists (-1: the game has none).
static int DuPreflight(int row, const DuWho &who, int like, int dislike) {
    if (!who.v || !who.living) return DU_NOT_LIVING;
    int age = *DuAge(who.v);
    switch (row) {
    case DU_YOUTH: return DuYouthTarget(age, who.grown) == age ? DU_NO_CHANGE : DU_GO;
    case DU_AGE18: return age == kDuAge18 ? DU_NO_CHANGE : DU_GO;
    case DU_RUNNING: {
        const int *l = DuLikes(who.v), *d = DuDislikes(who.v);
        if (like < 0) return DU_NO_SLOT;
        for (int s = 0; s < 3; ++s) if (l[s] == like) return DU_NO_CHANGE;
        for (int s = 0; s < 3; ++s) if (l[s] == -1) return DU_GO;
        for (int s = 0; s < 3; ++s) if (dislike >= 0 && d[s] == dislike) return DU_NO_SLOT_DISLIKE_REMOVED;
        return DU_NO_SLOT;
    }
    }
    return DU_NO_CHANGE;
}

// The age moved to `target` (VV1's detail_shift_age): a pregnancy's age at conception moves with it.
static void DuMoveAge(unsigned char *v, int target) {
    int *age = DuAge(v);
    long long delta = (long long)target - *age;
    *age = target;
    int *conceived = (int *)(v + 0x2AF8);
    if (*conceived) {
        long long c = *conceived + delta;
        *conceived = c < 1 ? 1 : c > 0x7FFFFFFF ? 0x7FFFFFFF : (int)c;
    }
}

static void DuClearDislike(unsigned char *v, int dislike) {
    int *d = DuDislikes(v);
    for (int s = 0; s < 3; ++s) if (dislike >= 0 && d[s] == dislike) d[s] = -1;
}

// The row's change (after DuPreflight said DU_GO).
static void DuApply(int row, const DuWho &who, int like, int dislike) {
    unsigned char *v = who.v;
    switch (row) {
    case DU_YOUTH: DuMoveAge(v, DuYouthTarget(*DuAge(v), who.grown)); break;
    case DU_AGE18: DuMoveAge(v, kDuAge18); break;
    case DU_RUNNING: {
        int *l = DuLikes(v);
        for (int s = 0; s < 3; ++s) if (l[s] == -1) { l[s] = like; break; }
        DuClearDislike(v, dislike);
        break;
    }
    }
}

// ---------------------------------------------------------------- the game's side (stood in for by the tests)
static float DuMoneyNowGame() { return CurrentMoney(); }
static void DuChargeGame(int price) { if (price) MoneyAdjust(Money, (float)-price, false); }
static int DuAskGame(HWND owner, const wchar_t *text, UINT flags) {
    return MessageBoxW(owner, text, TR(kDuTitle), flags | MB_TOPMOST | MB_SETFOREGROUND);
}
static float (*gDuMoneyNow)() = DuMoneyNowGame;
static void (*gDuCharge)(int price) = DuChargeGame;
static int (*gDuAsk)(HWND owner, const wchar_t *text, UINT flags) = DuAskGame;

static int DuRunningLike() { return NameIndex(LikeNames(), "running"); }
static int DuRunningDislike() { return NameIndex(DislikeNames(), "running"); }

// The Family History log: what the row changed, how, and the price paid.
static void DuLog(int slot, int row, const LogSnap &before, int price, const wchar_t *extra) {
    if (!LogOn() || slot < 0) return;
    wchar_t more[300], cost[64];
    more[0] = 0;
    if (extra) wcscat_s(more, 300, extra);
    if (price) { swprintf(cost, 64, LOG_EN(L"Cost: $%d\n"), price); wcscat_s(more, 300, cost); }
    LogValues(slot, LOG_EN(kDuRows[row].name), before, more);
}

// The Family History log: a row the family could not afford (LogPurchase: "Purchase refused", nothing charged).
static void DuLogPoor(int row, int price, int slot) {
    wchar_t how[80];
    swprintf(how, 80, LOG_EN(L"not enough money ($%.0f)"), gDuMoneyNow());
    LogPurchase(PURCHASE_REFUSED, LOG_EN(kDuRows[row].name), 0, price, how, slot);
}

// The result words (VV1's, with money for tech points).
static void DuResult(HWND owner, int row, int status) {
    wchar_t text[400];
    switch (status) {
    case DU_NO_CHANGE:
        if (row == DU_YOUTH) wcscpy_s(text, 400, TR(L"This family member is already full of youth. No money has been deducted."));
        else if (row == DU_RUNNING) wcscpy_s(text, 400, TR(L"This family member already likes Running. No money has been deducted."));
        else if (row == DU_LOOKS) wcscpy_s(text, 400, TR(L"The appearance is unchanged. No money has been deducted."));
        else wcscpy_s(text, 400, TR(L"No changes were needed. No money has been deducted."));
        break;
    case DU_NO_SLOT:
        wcscpy_s(text, 400, TR(L"This family member already has full Likes slots. Running can not be added."));
        break;
    case DU_NO_SLOT_DISLIKE_REMOVED:
        wcscpy_s(text, 400, TR(L"This family member's Likes are full, so Running could not be added, but their Running "
                               L"dislike was removed. No money has been deducted."));
        break;
    case DU_NOT_LIVING:
        wcscpy_s(text, 400, TR(L"No valid living family member is selected. No money has been deducted."));
        break;
    case DU_POOR:
        wcscpy_s(text, 400, TR(L"Not enough money."));
        break;
    default:
        swprintf(text, 400, TR(L"%ls completed."), Tr(kDuRows[row].name));
        break;
    }
    gDuAsk(owner, text, MB_OK | MB_ICONINFORMATION);
}

// VV1's price question (ShowOriginsPermanentChangeConfirm): "Do you want to buy X for $N?" with OK / Cancel. Every row
// asks it first, Change Appearance before its window opens. Cancel is written to the Family History log. True for OK.
static bool DuPriceQuestion(HWND owner, int row, int slot) {
    int price = DuPrice(row);
    wchar_t cost[48], text[600];
    DuMoney(cost, 48, price);
    BuyQuestionText(text, 600, Tr(kDuRows[row].name), cost);
    if (gDuAsk(owner, text, MB_OKCANCEL | MB_ICONQUESTION) == IDOK) return true;
    LogPurchase(PURCHASE_CANCELLED, LOG_EN(kDuRows[row].name), 0, price, LOG_EN(L"Cancel on the price question"), slot);
    return false;
}

// One of the first three rows, from start to finish (VV1: check, confirm, afford, change, one charge, result). Nothing
// is charged or written unless the player pressed OK, could afford it and the row changed something; a Running
// dislike is removed for free when the likes are full (VV1's own case). `like` / `dislike`: the Running entry's index
// in the game's lists (DuBuyRow reads them). Returns the status shown.
static int DuBuyRowWith(HWND owner, int row, const DuWho &who, int like, int dislike) {
    int status = DuPreflight(row, who, like, dislike);
    if (status == DU_NO_SLOT_DISLIKE_REMOVED) {
        LogSnap before = {};
        if (LogOn()) before = LogSnapOf(who.slot);
        DuClearDislike(who.v, dislike);
        DuLog(who.slot, row, before, 0, 0);
    }
    if (status != DU_GO) { DuResult(owner, row, status); return status; }
    int price = DuPrice(row);
    if (!DuPriceQuestion(owner, row, who.slot)) return DU_ASKED_NO;
    if (gDuMoneyNow() < (float)price) {
        DuLogPoor(row, price, who.slot);
        DuResult(owner, row, DU_POOR);
        return DU_POOR;
    }
    // asked again after the question: the game did not run while it was open, but nothing is written unchecked
    status = DuPreflight(row, who, like, dislike);
    if (status != DU_GO) {
        LogPurchase(PURCHASE_REFUSED, LOG_EN(kDuRows[row].name), 0, price,
                    status == DU_NOT_LIVING ? LOG_EN(L"after OK they were no longer living")
                    : status == DU_NO_CHANGE ? LOG_EN(L"after OK it had nothing left to change")
                    : LOG_EN(L"after OK there was no free place among the likes"), who.slot);
        DuResult(owner, row, status);
        return status;
    }
    LogSnap before = {};
    if (LogOn()) before = LogSnapOf(who.slot);
    DuApply(row, who, like, dislike);
    gDuCharge(price);
    DuLog(who.slot, row, before, price, 0);
    DuResult(owner, row, DU_DONE);
    return DU_DONE;
}

static int DuBuyRow(HWND owner, int row, const DuWho &who) {
    return DuBuyRowWith(owner, row, who, DuRunningLike(), DuRunningDislike());
}

// ---------------------------------------------------------------- the whole family's rows
// VV2's Tech screen rows "Grant Running to All Villagers" and "All Villagers are Exactly 18", for every living family
// member (VV's vv2_record_eligible: in the game, health above 0; here VillagerPresent, as Villager Cheats' Everyone):
//   * Running: a Running dislike is always removed; then the like goes into the first free like place, unless they
//     like running already or their three like places are full (VV2: "already have 3 likes").
//   * Age: the age is MOVED to exactly 18 (360 units), a pregnancy's age at conception with it (DuMoveAge; VV2 moves
//     its lived age and conception mark the same way).
// Paid once, only on OK and only when it changes someone (VV2 charges when its pass returns 1: a dislike removed
// counts); VV2's result words, in family members and money. Every family member changed has their own Family History
// record ("Values changed", how: the row), and the purchase one more (a "Cheat" record: the price, the money, how many).
static unsigned char *DuFamilyMemberGame(int i) { return VillagerPresent(i) ? Villager(i) : 0; }
static unsigned char *(*gDuFamilyMember)(int i) = DuFamilyMemberGame;   // stood in for by the tests

struct DuAll { int changed, dislikes, already, full, members; };   // VV2's four counts (a, b, c, d); members changed

static bool DuAllChanges(const DuAll &n) { return n.changed > 0 || n.dislikes > 0; }

// One pass over the family (VV2's loop): what the row would change (apply false), or the change (apply true: each
// family member changed logged). `like` / `dislike`: the Running entry's index (-1: the game has none).
static DuAll DuAllPass(int row, int like, int dislike, bool apply) {
    DuAll n = { 0, 0, 0, 0, 0 };
    if (row == DU_RUNNING_ALL && like < 0) return n;
    for (int i = 0; i < VillagerSlots; ++i) {
        unsigned char *v = gDuFamilyMember(i);
        if (!v) continue;
        LogSnap before = {};
        if (apply && LogOn()) before = LogSnapOf(i);
        bool changed = false;
        if (row == DU_AGE18_ALL) {
            if (*DuAge(v) == kDuAge18) {
                ++n.already;
            } else {
                if (apply) DuMoveAge(v, kDuAge18);
                ++n.changed;
                changed = true;
            }
        } else {
            int *l = DuLikes(v), *d = DuDislikes(v), room = -1;
            bool has = false, disliked = false;
            for (int s = 0; s < 3; ++s) {
                if (l[s] == like) has = true;
                else if (l[s] == -1 && room < 0) room = s;
                if (dislike >= 0 && d[s] == dislike) disliked = true;
            }
            if (disliked) {                              // always, even when the like cannot be added (VV2)
                if (apply) DuClearDislike(v, dislike);
                ++n.dislikes;
                changed = true;
            }
            if (has) {
                ++n.already;
            } else if (room < 0) {
                ++n.full;
            } else {
                if (apply) l[room] = like;
                ++n.changed;
                changed = true;
            }
        }
        if (changed) ++n.members;
        if (apply && changed) DuLog(i, row, before, 0, 0);
    }
    return n;
}

static const wchar_t *DuMembers(int n) { return n == 1 ? TR(L"family member") : TR(L"family members"); }

// VV2's result words (ShowVV2UpgradeResult, vv2_origins_icons.c:1017-1046 and 1069-1083), in family members and money.
static void DuAllText(wchar_t *text, int cap, int row, int status, const DuAll &n) {
    wchar_t line[200];
    if (status == DU_POOR) {
        wcscpy_s(text, cap, TR(L"Not enough money."));
    } else if (status != DU_DONE) {
        wcscpy_s(text, cap, row == DU_AGE18_ALL
                 ? TR(L"Everyone is already exactly 18. No money has been deducted.")
                 : TR(L"Everyone already likes running, or has full Likes slots. No money has been deducted."));
    } else if (row == DU_AGE18_ALL) {
        swprintf(text, cap, TR(L"Set %d %ls to Age 18."), n.changed, DuMembers(n.changed));
        swprintf(line, 200, TR(L"Skipped %d %ls: already exactly 18."), n.already, DuMembers(n.already));
        wcscat_s(text, cap, L"\r\n\r\n");
        wcscat_s(text, cap, line);
    } else {
        swprintf(text, cap, TR(L"Granted Running to %d %ls."), n.changed, DuMembers(n.changed));
        swprintf(line, 200, TR(L"Removed a Running dislike from %d %ls."), n.dislikes, DuMembers(n.dislikes));
        wcscat_s(text, cap, L"\r\n\r\n");
        wcscat_s(text, cap, line);
        swprintf(line, 200, TR(L"Skipped %d %ls: already like Running."), n.already, DuMembers(n.already));
        wcscat_s(text, cap, L"\r\n\r\n");
        wcscat_s(text, cap, line);
        swprintf(line, 200, TR(L"Skipped %d %ls: already have 3 likes."), n.full, DuMembers(n.full));
        wcscat_s(text, cap, L"\r\n\r\n");
        wcscat_s(text, cap, line);
    }
}

// The purchase's own Family History record: what was bought, its price, the money, and how many it changed.
static void DuAllLogText(wchar_t *lines, int cap, int row, int price, const DuAll &n, double before, double after) {
    swprintf(lines, cap, LOG_EN(L"Bought: %ls for $%d\nFamily members changed: %d\n"), kDuRows[row].name, price,
             n.members);
    wchar_t line[160];
    if (row == DU_RUNNING_ALL) {
        swprintf(line, 160, LOG_EN(L"Running granted: %d\nRunning dislikes removed: %d\n"), n.changed, n.dislikes);
        wcscat_s(lines, cap, line);
    }
    swprintf(line, 160, LOG_EN(L"Money: $%.0f -> $%.0f\n"), before, after);
    wcscat_s(lines, cap, line);
}

// A whole-family row, from start to finish (VF1's order, as DuBuyRowWith: nothing to change says so without asking;
// then VV's price question, the money, the change, one charge, VV2's result). Returns the status shown.
static int DuBuyAllWith(HWND owner, int row, int like, int dislike) {
    DuAll n = DuAllPass(row, like, dislike, false);
    wchar_t text[800];
    if (!DuAllChanges(n)) {
        DuAllText(text, 800, row, DU_NO_CHANGE, n);
        gDuAsk(owner, text, MB_OK | MB_ICONINFORMATION);
        return DU_NO_CHANGE;
    }
    int price = DuPrice(row);
    if (!DuPriceQuestion(owner, row, -1)) return DU_ASKED_NO;
    if (gDuMoneyNow() < (float)price) {
        DuLogPoor(row, price, -1);
        DuAllText(text, 800, row, DU_POOR, n);
        gDuAsk(owner, text, MB_OK | MB_ICONINFORMATION);
        return DU_POOR;
    }
    // asked again after the question: the game did not run while it was open, but nothing is written unchecked
    if (!DuAllChanges(DuAllPass(row, like, dislike, false))) {
        LogPurchase(PURCHASE_REFUSED, LOG_EN(kDuRows[row].name), 0, price,
                    LOG_EN(L"after OK it had nothing left to change"), -1);
        DuAllText(text, 800, row, DU_NO_CHANGE, n);
        gDuAsk(owner, text, MB_OK | MB_ICONINFORMATION);
        return DU_NO_CHANGE;
    }
    double before = gDuMoneyNow();
    n = DuAllPass(row, like, dislike, true);
    gDuCharge(price);
    if (LogOn()) {
        wchar_t lines[400];
        DuAllLogText(lines, 400, row, price, n, before, gDuMoneyNow());
        LogCheat(-1, LOG_EN(kDuRows[row].name), lines);
    }
    DuAllText(text, 800, row, DU_DONE, n);
    gDuAsk(owner, text, MB_OK | MB_ICONINFORMATION);
    return DU_DONE;
}

static int DuBuyAll(HWND owner, int row) { return DuBuyAllWith(owner, row, DuRunningLike(), DuRunningDislike()); }

// ---------------------------------------------------------------- Change Appearance
// The working look lives here until OK: the game's record is not written by a preview, so Cancel (or closing the
// window) changes nothing and charges nothing.
enum { DU_LOOK_AUTO, DU_LOOK_YOUNG, DU_LOOK_OLD };
struct DuPick {
    DuWho who;
    int sex;                         // the sex the game keeps (0 male, 1 female): Change sex changes it at once
    int age;
    int head0, body0, look0, tone0, present0;   // as the window opened
    int head, body, look, tone, present;        // chosen (present: Gender presentation, 1 the other sex's look)
    bool headWarned;
    bool lookOffered, toneOffered, genderOffered;
};

// The sex drawn: the one kept, or the other with Gender presentation.
static bool DuDrawnFemale(const DuPick &p) { return (p.sex == 1) != (p.present == 1); }

// ---------------------------------------------------------------- the preview's composition (pure: the tests)
// The Details screen's portrait as the game puts it together (CVillager 0x486B60): the big body
// (highrez_bodies_final2.png, 164 x 164 cells, image 5) and on it the big head (bigheads00.png / bigheads10.png side by
// side, 99 x 94 cells, image 4), both placed from the animation table the game loads from Assets\animpts.dat at start
// (0x570408; 0x4514A0 the body's offset, 0x451430 its neck, 0x451540 the head's offset, the front-facing eyes-open
// frame 12). The scale is the game's: a child's body age/700 + 0.5 and head (age/14 + 80)/100 under 280 units, else 1;
// each offset rounded as the game rounds it. The table is only read. A table that does not look like the game's (a
// picture other than 4 and 5, a column or offset outside the cells) gives the layout the game uses for most people.
struct DuPart { int col, row, x, y, pct; };   // the cell's column and row; its top-left from the person's place; percent
struct DuPortrait { DuPart body, head; bool fromGame; };
static const unsigned char *const kDuAnim = (const unsigned char *)0x570408;
enum { DU_BODY_CELL = 164, DU_HEAD_W = 99, DU_HEAD_H = 94, DU_HEAD_COLUMNS = 6, DU_GRID_ROWS = 50 };

static int DuAt(const unsigned char *p) { return *(const int *)p; }
static int DuRound(int v, float s) { return (int)((double)v * (double)s + 0.5); }

static DuPortrait DuCompose(const unsigned char *anim, bool female, int age, bool old, int head, int body) {
    int sf = female ? 1 : 0;
    head = head < 0 || head >= DU_GRID_ROWS ? 0 : head;
    body = body < 0 || body >= DU_GRID_ROWS ? 0 : body;
    // the stand-in: the game's own values for most bodies and heads
    int bodyCol = sf, bx = 85, by = 140, nx = 85, ny = 50, headCol = sf * 3, hx = 44, hy = 60;
    bool fromGame = false;
    if (anim) {
        const unsigned char *be = anim + 0x38 * 0xCA4 + (sf * 2) * 0x328 + 0x76F4;
        const unsigned char *nk = anim + 0x38 * 0xCA4 + ((sf * 2) * 0x65 + body) * 8 + 0x76FC;
        const unsigned char *he = anim + (sf * 15 + 12) * 0x328 + 0x34774;
        int v[9] = { DuAt(be + 4), DuAt(be + 0x198 + body * 8), DuAt(be + 0x19C + body * 8), DuAt(nk), DuAt(nk + 4),
                     DuAt(he + 4), DuAt(he + 0x198 + head * 8), DuAt(he + 0x19C + head * 8), 0 };
        bool ok = DuAt(be) == 5 && DuAt(he) == 4 && v[0] >= 0 && v[0] < 2 && v[5] >= 0 && v[5] < DU_HEAD_COLUMNS;
        for (int i = 1; ok && i <= 4; ++i) ok = v[i] >= 0 && v[i] <= DU_BODY_CELL;
        for (int i = 6; ok && i <= 7; ++i) ok = v[i] >= 0 && v[i] <= DU_HEAD_W;
        if (ok) {
            bodyCol = v[0]; bx = v[1]; by = v[2]; nx = v[3]; ny = v[4]; headCol = v[5]; hx = v[6]; hy = v[7];
            fromGame = true;
        }
    }
    float bs = age < 280 ? (float)(age / 700.0 + 0.5) : 1.0f;
    float hs = age < 280 ? (float)((age / 14.0 + 80.0) / 100.0) : 1.0f;
    DuPortrait out;
    out.fromGame = fromGame;
    out.body.col = bodyCol;
    out.body.row = body;
    out.body.x = -DuRound(bx, bs);
    out.body.y = -DuRound(by, bs);
    out.body.pct = (int)(bs * 100.0);
    int neckX = out.body.x + DuRound(nx, bs), neckY = out.body.y + DuRound(ny, bs);
    out.head.col = headCol + (old ? DU_HEAD_COLUMNS : 0);   // the old heads: bigheads10.png, the same column
    out.head.row = head;
    out.head.x = neckX - DuRound(hx + 6, hs);
    out.head.y = neckY - DuRound(hy + 3, hs);
    out.head.pct = (int)(100.0 * hs);
    return out;
}

// ---------------------------------------------------------------- Head by hair color
// The Virtual Villagers patcher's "Head by hair colour" buttons (the owner, 2026-12-13): Black, Brown, Red / Ginger,
// Blonde, Other (VV's appearance_extras.h VVFP_AX_HAIR_FIRST 3510..3514; vv1_origins_icons.rc:244-249,
// vv2_origins_icons.c:3225-3261). Each picks a head of the drawn sex whose hair is that color, another one than now when
// the group holds another (VV's vvfp_ax_pick_from). The groups: the game's 50 heads of each sex (bigheads00.png, men
// column 0, women column 3) sorted by the hair in the game's own pictures, as VV sorted its heads ("adjust an index if
// any head is miscategorised"). Black, black-and-white, green, purple, bald and the mohawk: by eye.
enum { DU_HAIR_BLACK, DU_HAIR_BROWN, DU_HAIR_RED, DU_HAIR_BLONDE, DU_HAIR_OTHER, DU_HAIRS, DU_HAIR_MAX = 16 };
static const unsigned char kDuHair[2][DU_HAIRS][DU_HAIR_MAX] = {
    {   // men
        { 0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 49 },                               // Black
        { 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26 },          // Brown
        { 32, 33, 34, 35, 36, 37, 38 },                                          // Red / Ginger
        { 27, 28, 29, 30, 39, 40, 41, 42, 43, 44, 45, 46 },                      // Blonde
        { 3, 31, 47, 48 },                                                       // Other
    },
    {   // women
        { 0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12 },                               // Black
        { 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28 },      // Brown
        { 32, 33, 34, 35, 36, 37, 38 },                                          // Red / Ginger
        { 29, 30, 39, 40, 41, 42, 43, 44, 45, 46, 47 },                          // Blonde
        { 3, 31, 48, 49 },                                                       // Other
    },
};
static const unsigned char kDuHairN[2][DU_HAIRS] = { { 12, 15, 7, 12, 4 }, { 12, 16, 7, 11, 4 } };

// A head of `color` for the drawn sex: rows[roll % n], once more when that is the head now (VV's vvfp_ax_pick_from).
static int DuHairHead(bool female, int color, int now, unsigned roll, unsigned again) {
    if (color < 0 || color >= DU_HAIRS) return now;
    const unsigned char *rows = kDuHair[female ? 1 : 0][color];
    int n = kDuHairN[female ? 1 : 0][color];
    int v = rows[roll % n];
    if (v == now && n > 1) v = rows[again % n];
    return v;
}

// The other DLLs' parts (stood in for by the tests).
typedef int (__cdecl *DuHeadGetFn)(int slot);
typedef int (__cdecl *DuHeadSetFn)(int slot, int look);
static DuHeadGetFn DuHeadGet() { return (DuHeadGetFn)LooksProc(L"vf1headlook.dll", "VF1HeadLook_Get"); }
static int DuHeadSetGame(int slot, int look) {
    DuHeadSetFn set = (DuHeadSetFn)LooksProc(L"vf1headlook.dll", "VF1HeadLook_Set");
    return set ? set(slot, look) : 0;
}
static void DuLookWrittenGame(int slot, int oldHead, int oldBody) {
    SyncTreeLook(slot);
    LastNamesLook(slot, oldHead, oldBody);
    LogLook(slot, oldHead, oldBody, LOG_EN("Change Appearance"));
}
static int DuToneSetGame(int slot, int tone) { return SkinSet ? SkinSet(slot, tone) : 0; }
static int (*gDuHeadSet)(int slot, int look) = DuHeadSetGame;
static void (*gDuLookWritten)(int slot, int oldHead, int oldBody) = DuLookWrittenGame;
static int (*gDuToneSet)(int slot, int tone) = DuToneSetGame;
static int (*gDuPresentSet)(int slot, int on) = SetPresentationLogged;   // looks_page.inc: kept and logged

static bool DuPickChanged(const DuPick &p) { return p.head != p.head0 || p.body != p.body0 || p.look != p.look0; }
static bool DuToneChanged(const DuPick &p) { return p.toneOffered && p.tone != p.tone0; }
static bool DuPresentChanged(const DuPick &p) { return p.genderOffered && p.present != p.present0; }

// The head look's Random (VV's appearance_extras.h vvfp_ax_random_look): Young or Old, the other one when it is already
// one of them. `roll` 0 or 1 picks between them from Auto.
static int DuRandomLook(int now, int roll) {
    if (now == DU_LOOK_YOUNG) return DU_LOOK_OLD;
    if (now == DU_LOOK_OLD) return DU_LOOK_YOUNG;
    return roll ? DU_LOOK_OLD : DU_LOOK_YOUNG;
}

// The tone they were born with, as Skin Tones keeps it (vf1skin.dll's VF1Skin_Get); 0 when none is kept.
static int DuBirthTone(int slot) {
    int tone = 0, birth = 0;
    return SkinGet && SkinGet(slot, &tone, &birth) == 1 && birth > 0 ? birth : 0;
}

// Reset to birth tone (VV's skin_tone.h, button 3515): the chosen tone becomes the birth tone. OK keeps it, free, as any
// tone. True when the choice changed.
static bool DuResetToBirthTone(DuPick &p) {
    if (!p.toneOffered) return false;
    int birth = DuBirthTone(p.who.slot);
    if (!birth || birth == p.tone) return false;
    p.tone = birth;
    return true;
}

// "Warning: This will change the villager's head genetics." (VV1), once a window, before the head first changes. False:
// the change is not made.
static bool DuHeadWarn(HWND owner, DuPick &p, int newHead) {
    if (newHead == p.head || p.headWarned) return true;
    if (gDuAsk(owner, TR(L"Warning: This will change the family member's head genetics."),
               MB_OKCANCEL | MB_ICONWARNING) != IDOK)
        return false;
    p.headWarned = true;
    return true;
}

// OK: the head, body and head look are written and charged once when any changed; the skin tone and Gender
// presentation (both free, as the Virtual Villagers patcher's) when they changed. Returns DU_DONE (written and
// charged), DU_NO_CHANGE (nothing to write), DU_POOR (not enough money: nothing written, the window stays open) or
// DU_NOT_LIVING.
static int DuPickCommit(DuPick &p) {
    if (!p.who.v || !p.who.living) return DU_NOT_LIVING;
    bool looks = DuPickChanged(p), tone = DuToneChanged(p), present = DuPresentChanged(p);
    if (!looks && !tone && !present) return DU_NO_CHANGE;
    int price = looks ? DuPrice(DU_LOOKS) : 0;
    if (looks && gDuMoneyNow() < (float)price) { DuLogPoor(DU_LOOKS, price, p.who.slot); return DU_POOR; }
    LogSnap before = {};
    if (LogOn()) before = LogSnapOf(p.who.slot);
    wchar_t extra[160];
    extra[0] = 0;
    if (looks) {
        if (p.look != p.look0) {
            if (gDuHeadSet(p.who.slot, p.look) != 1) {
                p.look = p.look0;                  // could not be kept: nothing of it is charged
                looks = DuPickChanged(p);
                price = looks ? price : 0;
            } else {
                static const wchar_t *const kLook[] = { LOG_EN(L"Auto"), LOG_EN(L"Young"), LOG_EN(L"Old") };
                swprintf(extra, 160, LOG_EN(L"Head look: %ls -> %ls\n"), kLook[p.look0], kLook[p.look]);
            }
        }
        if (p.head != p.head0 || p.body != p.body0) {
            LooksPatcherChange(p.who.slot);   // Original Looks: the patcher's change, not the game's
            int *head = (int *)(p.who.v + 0x2A60), *body = (int *)(p.who.v + 0x2A64);
            int oldHead = *head, oldBody = *body;
            *head = p.head;
            *body = p.body;
            gDuLookWritten(p.who.slot, oldHead, oldBody);
        }
        if (looks) gDuCharge(price);
    }
    if (tone) gDuToneSet(p.who.slot, p.tone);   // Skin Tones writes its own "Appearance changed" record
    if (present && gDuPresentSet(p.who.slot, p.present) == 0) {   // kept and logged ("Gender presentation on / off")
        p.present = p.present0;                // refused: nothing of it changed
        present = false;
    }
    if (looks) DuLog(p.who.slot, DU_LOOKS, before, price, extra);
    return looks || tone || present ? DU_DONE : DU_NO_CHANGE;
}

namespace du_pick {
using namespace Gdiplus;
enum { ID_PREVIEW = 2000, ID_HEAD_PREV, ID_HEAD_NEXT, ID_HEAD_NUM, ID_BODY_PREV = 2011, ID_BODY_NEXT, ID_BODY_NUM,
       ID_LOOK_AUTO = 2030, ID_LOOK_YOUNG, ID_LOOK_OLD, ID_UNDO = 3500, ID_RESET, ID_RANDOM_HEAD, ID_RANDOM_BODY,
       ID_RANDOM_LOOK = 3505, ID_CHANGE_SEX = 3506, ID_PRESENT, ID_TONE_LABEL, ID_TONE,
       ID_HAIR_BLACK = 3510, ID_HAIR_BROWN, ID_HAIR_RED, ID_HAIR_BLONDE, ID_HAIR_OTHER, ID_TONE_RESET = 3515,
       ID_PRICE = 3520 };
static DuPick gPick;

// The game's own pictures, read from its Images folder: the big heads (young, old) and the big bodies.
enum { SHEET_HEADS, SHEET_OLD_HEADS, SHEET_BODIES, SHEETS };
static const wchar_t *const kSheetFiles[SHEETS] = { L"bigheads00.png", L"bigheads10.png", L"highrez_bodies_final2.png" };
static const int kSheetWidth[SHEETS] = { DU_HEAD_W * DU_HEAD_COLUMNS, DU_HEAD_W * DU_HEAD_COLUMNS, DU_BODY_CELL * 2 };
static const int kSheetCell[SHEETS] = { DU_HEAD_H, DU_HEAD_H, DU_BODY_CELL };
static Bitmap *gSheets[SHEETS];

static Bitmap *Sheet(int k) {
    appearance::Start();   // GDI+ itself: Change Appearance for All can be the first window to draw a sheet
    if (!gSheets[k]) {
        wchar_t path[MAX_PATH];
        GetModuleFileNameW(0, path, MAX_PATH);
        wchar_t *slash = wcsrchr(path, L'\\');
        if (slash) *slash = 0;
        wcscat_s(path, MAX_PATH, L"\\Images\\");
        wcscat_s(path, MAX_PATH, kSheetFiles[k]);
        gSheets[k] = new Bitmap(path);
        if (gSheets[k]->GetLastStatus() != Ok || (int)gSheets[k]->GetWidth() != kSheetWidth[k] ||
            (int)gSheets[k]->GetHeight() < kSheetCell[k] * DU_GRID_ROWS) {
            delete gSheets[k];
            gSheets[k] = 0;
        }
    }
    return gSheets[k];
}

// One row of a sheet in the person's skin tone, as the game draws it (vf1skin.dll's VF1Skin_TonePicture: the same
// masks, only read). Kept for the head and the body until the row or the tone changes.
struct TonedRow { Bitmap *bmp; int sheet, row, tone; bool tried; };
static TonedRow gToned[2];   // the head, the body

// The picture to draw a part from and the top of its row in it: the toned row, or the sheet itself (no tone, the
// game's own skin, or Skin Tones not in the game).
static Bitmap *Part(int which, int k, int row, int tone, int *top) {
    Bitmap *sheet = Sheet(k);
    int cell = kSheetCell[k];
    *top = row * cell;
    if (!sheet || tone < 1 || tone > 10) return sheet;
    TonedRow &c = gToned[which];
    if (c.tried && c.sheet == k && c.row == row && c.tone == tone) {
        if (c.bmp) *top = 0;
        return c.bmp ? c.bmp : sheet;
    }
    delete c.bmp;
    c.bmp = 0;
    c.sheet = k; c.row = row; c.tone = tone; c.tried = true;
    typedef int (__cdecl *ToneFn)(const wchar_t *, int, int, int, unsigned *, int);
    ToneFn toneRow = (ToneFn)LooksProc(L"vf1skin.dll", "VF1Skin_TonePicture");
    if (!toneRow) return sheet;
    int w = kSheetWidth[k];
    Bitmap *out = new Bitmap(w, cell, PixelFormat32bppARGB);
    bool ok = false;
    Rect from(0, row * cell, w, cell), to(0, 0, w, cell);
    BitmapData src, dst;
    if (out->GetLastStatus() == Ok && sheet->LockBits(&from, ImageLockModeRead, PixelFormat32bppARGB, &src) == Ok) {
        if (out->LockBits(&to, ImageLockModeWrite, PixelFormat32bppARGB, &dst) == Ok) {
            if (dst.Stride == w * 4 && src.Stride >= w * 4) {
                for (int y = 0; y < cell; ++y)
                    memcpy((char *)dst.Scan0 + y * dst.Stride, (const char *)src.Scan0 + y * src.Stride, (size_t)w * 4);
                ok = toneRow(kSheetFiles[k], row, cell, tone, (unsigned *)dst.Scan0, w) == 1;
            }
            out->UnlockBits(&dst);
        }
        sheet->UnlockBits(&src);
    }
    if (!ok) { delete out; return sheet; }
    c.bmp = out;
    *top = 0;
    return out;
}

static bool ShowsOld() {
    return gPick.look == DU_LOOK_OLD || (gPick.look == DU_LOOK_AUTO && gPick.age >= kDuOldUnits);
}

// The preview: one picture, the head on the body as the Details screen draws them (DuCompose), in the person's skin
// tone, framed as a grown-up of that look would be (a child is drawn smaller in it, as the game draws them), drawn
// off-screen first.
static void Draw(DRAWITEMSTRUCT *d) {
    int w = d->rcItem.right - d->rcItem.left, h = d->rcItem.bottom - d->rcItem.top;
    if (w <= 0 || h <= 0) return;
    HDC mem = CreateCompatibleDC(d->hDC);
    HBITMAP bmp = CreateCompatibleBitmap(d->hDC, w, h);
    HGDIOBJ oldBmp = SelectObject(mem, bmp);
    RECT all = { 0, 0, w, h };
    FillRect(mem, &all, (HBRUSH)GetStockObject(WHITE_BRUSH));
    FrameRect(mem, &all, (HBRUSH)GetStockObject(GRAY_BRUSH));
    {
        bool female = DuDrawnFemale(gPick), old = ShowsOld();
        DuPortrait now = DuCompose(kDuAnim, female, gPick.age, old, gPick.head, gPick.body);
        DuPortrait grown = DuCompose(kDuAnim, female, 600, old, gPick.head, gPick.body);
        int x0 = min(grown.body.x, grown.head.x), y0 = min(grown.body.y, grown.head.y);
        int x1 = max(grown.body.x + DU_BODY_CELL, grown.head.x + DU_HEAD_W);
        int y1 = max(grown.body.y + DU_BODY_CELL, grown.head.y + DU_HEAD_H);
        float k = min((float)(w - 8) / (float)(x1 - x0), (float)(h - 8) / (float)(y1 - y0));
        float ox = (w - (x1 - x0) * k) / 2 - x0 * k, oy = (h - (y1 - y0) * k) / 2 - y0 * k;
        int tone = gPick.toneOffered ? gPick.tone : 0;
        Graphics g(mem);
        g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
        g.SetPixelOffsetMode(PixelOffsetModeHalf);
        struct { const DuPart *part; int which, sheet, cw, ch; } parts[2] = {
            { &now.body, 1, SHEET_BODIES, DU_BODY_CELL, DU_BODY_CELL },
            { &now.head, 0, now.head.col >= DU_HEAD_COLUMNS ? SHEET_OLD_HEADS : SHEET_HEADS, DU_HEAD_W, DU_HEAD_H } };
        for (auto &p : parts) {
            int top = 0;
            Bitmap *from = Part(p.which, p.sheet, p.part->row, tone, &top);
            if (!from) continue;
            float scale = p.part->pct / 100.0f * k;
            RectF to(ox + p.part->x * k, oy + p.part->y * k, p.cw * scale, p.ch * scale);
            g.DrawImage(from, to, (REAL)((p.part->col % DU_HEAD_COLUMNS) * p.cw), (REAL)top, (REAL)p.cw, (REAL)p.ch,
                        UnitPixel);
        }
    }
    BitBlt(d->hDC, d->rcItem.left, d->rcItem.top, w, h, mem, 0, 0, SRCCOPY);
    SelectObject(mem, oldBmp);
    DeleteObject(bmp);
    DeleteDC(mem);
}

static void Refresh(HWND dlg) {
    wchar_t s[96];
    swprintf(s, 96, TR(L"Hairstyle %d"), gPick.head);
    SetDlgItemTextW(dlg, ID_HEAD_NUM, s);
    swprintf(s, 96, TR(L"Outfit %d"), gPick.body);
    SetDlgItemTextW(dlg, ID_BODY_NUM, s);
    CheckRadioButton(dlg, ID_LOOK_AUTO, ID_LOOK_OLD, ID_LOOK_AUTO + gPick.look);
    CheckDlgButton(dlg, ID_PRESENT, gPick.present == 1 ? BST_CHECKED : BST_UNCHECKED);
    wchar_t cost[48], text[200];
    DuMoney(cost, 48, DuPrice(DU_LOOKS));
    swprintf(text, 200, TR(L"OK charges %ls. Cancel changes nothing."), cost);
    SetDlgItemTextW(dlg, ID_PRICE, text);
    if (gPick.toneOffered) {
        HWND box = GetDlgItem(dlg, ID_TONE);
        int n = (int)SendMessageW(box, CB_GETCOUNT, 0, 0);
        for (int i = 0; i < n; ++i)
            if ((int)SendMessageW(box, CB_GETITEMDATA, i, 0) == gPick.tone) SendMessageW(box, CB_SETCURSEL, i, 0);
    }
    InvalidateRect(GetDlgItem(dlg, ID_PREVIEW), 0, FALSE);
}

static void SetHead(HWND dlg, int head) {
    head = (head % AppearanceRows + AppearanceRows) % AppearanceRows;
    if (!DuHeadWarn(dlg, gPick, head)) return;
    gPick.head = head;
    Refresh(dlg);
}

// Change sex (the Virtual Villagers patcher's sex_change_ui.h): asked, then done at once by vf1gender.dll, which logs
// it; not by OK or Cancel, and Undo changes does not undo it. Free. The preview is then drawn from the new sex's
// pictures.
static void ChangeSex(HWND dlg) {
    LooksSlotFn change = (LooksSlotFn)LooksProc(kGenderDll, "VF1Gender_ChangeSex");
    wchar_t text[6000];
    if (!change || !SexQuestion(gPick.who.slot, true, text)) return;
    if (!LooksAsk(dlg, text, TR(L"Change sex"))) return;
    if (change(gPick.who.slot) == 0) { LooksRefused(dlg, TR(L"Change sex")); return; }
    gPick.sex = *(int *)(gPick.who.v + 0x2A38) == 1 ? 1 : 0;
    Refresh(dlg);
}

static INT_PTR CALLBACK Proc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_INITDIALOG: {
        appearance::Start();
        for (int id = ID_LOOK_AUTO; id <= ID_LOOK_OLD; ++id) EnableWindow(GetDlgItem(dlg, id), gPick.lookOffered);
        EnableWindow(GetDlgItem(dlg, ID_RANDOM_LOOK), gPick.lookOffered);
        HWND tone = GetDlgItem(dlg, ID_TONE);
        if (gPick.toneOffered) {
            for (const auto &c : kSkinChoices) {
                if (c.tone == SKIN_RESET) continue;
                int row = (int)SendMessageW(tone, CB_ADDSTRING, 0, (LPARAM)Tr(c.label));
                SendMessageW(tone, CB_SETITEMDATA, row, c.tone);
            }
            EnableWindow(GetDlgItem(dlg, ID_TONE_RESET), DuBirthTone(gPick.who.slot) != 0);   // none kept: grayed
        } else {
            ShowWindow(tone, SW_HIDE);
            ShowWindow(GetDlgItem(dlg, ID_TONE_LABEL), SW_HIDE);
            ShowWindow(GetDlgItem(dlg, ID_TONE_RESET), SW_HIDE);
        }
        if (!gPick.genderOffered) {   // Change Sex and Gender Presentation is off: neither is offered (VV's)
            ShowWindow(GetDlgItem(dlg, ID_CHANGE_SEX), SW_HIDE);
            ShowWindow(GetDlgItem(dlg, ID_PRESENT), SW_HIDE);
        }
        EnableWindow(GetDlgItem(dlg, ID_RESET), LooksProc(kOrigLookDll, "VF1OrigLook_Get") != 0);
        Refresh(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_DRAWITEM:
        if (wp == ID_PREVIEW) { Draw((DRAWITEMSTRUCT *)lp); return TRUE; }
        return FALSE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        switch (id) {
        case ID_HEAD_PREV: SetHead(dlg, gPick.head - 1); break;
        case ID_HEAD_NEXT: SetHead(dlg, gPick.head + 1); break;
        case ID_RANDOM_HEAD: SetHead(dlg, GetRandom(AppearanceRows)); break;
        case ID_HAIR_BLACK: case ID_HAIR_BROWN: case ID_HAIR_RED: case ID_HAIR_BLONDE: case ID_HAIR_OTHER:
            SetHead(dlg, DuHairHead(DuDrawnFemale(gPick), id - ID_HAIR_BLACK, gPick.head, (unsigned)GetRandom(0x7FFF),
                                    (unsigned)GetRandom(0x7FFF)));
            break;
        case ID_BODY_PREV: gPick.body = (gPick.body + AppearanceRows - 1) % AppearanceRows; Refresh(dlg); break;
        case ID_BODY_NEXT: gPick.body = (gPick.body + 1) % AppearanceRows; Refresh(dlg); break;
        case ID_RANDOM_BODY: gPick.body = GetRandom(AppearanceRows); Refresh(dlg); break;
        case ID_LOOK_AUTO: case ID_LOOK_YOUNG: case ID_LOOK_OLD:
            if (HIWORD(wp) == BN_CLICKED) { gPick.look = id - ID_LOOK_AUTO; Refresh(dlg); }
            break;
        case ID_RANDOM_LOOK:   // VV's Random: Young or Old, shown in the preview; OK keeps it, Cancel does not
            if (gPick.lookOffered) { gPick.look = DuRandomLook(gPick.look, GetRandom(2)); Refresh(dlg); }
            break;
        case ID_PRESENT:
            if (HIWORD(wp) == BN_CLICKED) {
                gPick.present = IsDlgButtonChecked(dlg, ID_PRESENT) == BST_CHECKED ? 1 : 0;
                Refresh(dlg);
            }
            break;
        case ID_CHANGE_SEX: ChangeSex(dlg); break;
        case ID_TONE:
            if (HIWORD(wp) == CBN_SELCHANGE) {
                HWND box = GetDlgItem(dlg, ID_TONE);
                int sel = (int)SendMessageW(box, CB_GETCURSEL, 0, 0);
                if (sel >= 0) gPick.tone = (int)SendMessageW(box, CB_GETITEMDATA, sel, 0);
                InvalidateRect(GetDlgItem(dlg, ID_PREVIEW), 0, FALSE);
            }
            break;
        case ID_TONE_RESET:
            if (DuResetToBirthTone(gPick)) Refresh(dlg);
            break;
        case ID_UNDO:   // everything this window would write; Change sex was done at once and stays
            gPick.head = gPick.head0; gPick.body = gPick.body0; gPick.look = gPick.look0; gPick.tone = gPick.tone0;
            gPick.present = gPick.present0;
            Refresh(dlg);
            break;
        case ID_RESET: {   // Original Looks' head and body, the Auto head look, the birth tone, presentation off
            typedef int (__cdecl *OrigGetFn)(int, int *, int *, int *);
            OrigGetFn get = (OrigGetFn)LooksProc(kOrigLookDll, "VF1OrigLook_Get");
            int sex = 0, head = gPick.head, body = gPick.body;
            if (!get || get(gPick.who.slot, &sex, &head, &body) != 1 || head < 0 || head >= AppearanceRows ||
                body < 0 || body >= AppearanceRows) {   // VV's words (appearance_extras.h)
                gDuAsk(dlg, TR(L"Original look not known. Nothing was changed."), MB_OK | MB_ICONINFORMATION);
                break;
            }
            if (!DuHeadWarn(dlg, gPick, head)) break;
            gPick.head = head; gPick.body = body; gPick.look = DU_LOOK_AUTO;
            if (gPick.genderOffered) gPick.present = 0;
            DuResetToBirthTone(gPick);
            Refresh(dlg);
            break;
        }
        case IDOK: {
            int status = DuPickCommit(gPick);
            if (status == DU_POOR) { DuResult(dlg, DU_LOOKS, DU_POOR); break; }
            EndDialog(dlg, IDOK);
            DuResult(GetParent(dlg), DU_LOOKS, status);
            break;
        }
        case IDCANCEL:                                   // Cancel, Esc: nothing written, nothing charged
            EndDialog(dlg, IDCANCEL);
            LogPurchase(PURCHASE_CANCELLED, LOG_EN(kDuRows[DU_LOOKS].name), 0, DuPrice(DU_LOOKS),
                        LOG_EN(L"Cancel (or Esc)"), gPick.who.slot);
            break;
        }
        return TRUE;
    }
    case WM_CLOSE:                                       // the X: the same as Cancel
        EndDialog(dlg, IDCANCEL);
        LogPurchase(PURCHASE_CANCELLED, LOG_EN(kDuRows[DU_LOOKS].name), 0, DuPrice(DU_LOOKS), LOG_EN(L"the window's X"),
                    gPick.who.slot);
        return TRUE;
    }
    return FALSE;
}
}  // namespace du_pick

// The Virtual Villagers patcher's Change Appearance (dialog 208's order): the picture, the head and body pickers, the
// head look and its Random, Randomize with Head by hair color, Gender presentation, the skin tone and Reset to birth
// tone, the price, then Undo changes / Reset to original / Change sex... / OK / Cancel.
static Template &DuPickTemplate() {
    static Template t;
    using namespace du_pick;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Begin(TR_N(L"Change Appearance"), 300, 354);
    t.Item(STATIC, SS_OWNERDRAW, 95, 8, 110, 124, ID_PREVIEW, L"");
    t.Item(BUTTON, push, 56, 136, 16, 14, ID_HEAD_PREV, L"<");
    t.Item(STATIC, SS_CENTER, 76, 139, 148, 10, ID_HEAD_NUM, L"");
    t.Item(BUTTON, push, 228, 136, 16, 14, ID_HEAD_NEXT, L">");
    t.Item(BUTTON, push, 56, 152, 16, 14, ID_BODY_PREV, L"<");
    t.Item(STATIC, SS_CENTER, 76, 155, 148, 10, ID_BODY_NUM, L"");
    t.Item(BUTTON, push, 228, 152, 16, 14, ID_BODY_NEXT, L">");
    t.Item(BUTTON, BS_GROUPBOX, 10, 172, 280, 28, -1, TR_N(L"Head look"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON | WS_GROUP | WS_TABSTOP, 18, 184, 100, 10, ID_LOOK_AUTO, TR_N(L"Auto (old from 45)"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON, 124, 184, 52, 10, ID_LOOK_YOUNG, TR_N(L"Young"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON, 182, 184, 42, 10, ID_LOOK_OLD, TR_N(L"Old"));
    t.Item(BUTTON, push | WS_GROUP, 230, 181, 54, 13, ID_RANDOM_LOOK, TR_N(L"Random"));
    t.Item(BUTTON, BS_GROUPBOX, 10, 204, 280, 56, -1, TR_N(L"Randomize"));
    t.Item(BUTTON, push, 18, 214, 72, 13, ID_RANDOM_HEAD, TR_N(L"Random head"));
    t.Item(BUTTON, push, 96, 214, 72, 13, ID_RANDOM_BODY, TR_N(L"Random body"));
    // VV's Head by hair colour row (vv1_origins_icons.rc:244-249), its words on a line of their own here
    t.Item(STATIC, SS_LEFT, 18, 231, 266, 9, -1, TR_N(L"Head by hair color:"));
    t.Item(BUTTON, push, 18, 242, 50, 13, ID_HAIR_BLACK, TR_N(L"Black"));
    t.Item(BUTTON, push, 72, 242, 50, 13, ID_HAIR_BROWN, TR_N(L"Brown"));
    t.Item(BUTTON, push, 126, 242, 58, 13, ID_HAIR_RED, TR_N(L"Red / Ginger"));
    t.Item(BUTTON, push, 188, 242, 46, 13, ID_HAIR_BLONDE, TR_N(L"Blonde"));
    t.Item(BUTTON, push, 238, 242, 46, 13, ID_HAIR_OTHER, TR_N(L"Other"));
    t.Item(BUTTON, BS_AUTOCHECKBOX | WS_TABSTOP, 14, 266, 272, 10, ID_PRESENT,
           TR_N(L"Gender presentation: use the other sex's look"));
    t.Item(STATIC, SS_LEFT, 14, 282, 46, 9, ID_TONE_LABEL, TR_N(L"Skin tone:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 62, 280, 120, 70, ID_TONE, L"");
    t.Item(BUTTON, push, 188, 279, 84, 13, ID_TONE_RESET, TR_N(L"Reset to birth tone"));
    t.Item(STATIC, SS_CENTER, 6, 298, 288, 20, ID_PRICE, L"");
    t.Item(BUTTON, push, 8, 330, 56, 16, ID_UNDO, TR_N(L"Undo changes"));
    t.Item(BUTTON, push, 68, 330, 66, 16, ID_RESET, TR_N(L"Reset to original"));
    t.Item(BUTTON, push, 138, 330, 56, 16, ID_CHANGE_SEX, TR_N(L"Change sex..."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 198, 330, 44, 16, IDOK, TR_N(L"OK"));
    t.Item(BUTTON, push, 246, 330, 46, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

static INT_PTR DuPickDialogGame(HWND owner) {
    return DialogBoxIndirectParamW(Module, DuPickTemplate().Get(), owner, du_pick::Proc, 0);
}
static INT_PTR (*gDuPickDialog)(HWND owner) = DuPickDialogGame;   // stood in for by the tests

// Change Appearance's row: VV's price question first (VV1 detail row 4, VV2's confirm before the window), then the
// window. Cancel on the question opens nothing; the money is checked, and charged, at the window's OK.
static void DuShowPicker(HWND owner, const DuWho &who) {
    if (!who.v || !who.living) { DuResult(owner, DU_LOOKS, DU_NOT_LIVING); return; }
    DuPick &p = du_pick::gPick;
    p = DuPick();
    p.who = who;
    p.sex = *(int *)(who.v + 0x2A38) == 1 ? 1 : 0;
    typedef int (__cdecl *PresentationFn)(int);
    PresentationFn shown = (PresentationFn)LooksProc(kGenderDll, "VF1Gender_Presentation");
    p.genderOffered = shown && LooksProc(kGenderDll, "VF1Gender_ChangeSex") &&
                      LooksProc(kGenderDll, "VF1Gender_SetPresentation");
    p.present = p.present0 = shown && shown(who.slot) == 1 ? 1 : 0;
    p.age = *DuAge(who.v);
    p.head = p.head0 = *(int *)(who.v + 0x2A60);
    p.body = p.body0 = *(int *)(who.v + 0x2A64);
    if (p.head < 0 || p.head >= AppearanceRows || p.body < 0 || p.body >= AppearanceRows) {
        DuResult(owner, DU_LOOKS, DU_NOT_LIVING);
        return;
    }
    DuHeadGetFn get = DuHeadGet();
    int look = get ? get(who.slot) : -1;
    p.lookOffered = look >= 0;
    p.look = p.look0 = look >= 0 ? look : DU_LOOK_AUTO;
    int tone = 0, birth = 0;
    p.toneOffered = SkinSet && SkinGet && SkinGet(who.slot, &tone, &birth) == 1;
    p.tone = p.tone0 = p.toneOffered ? tone : 0;
    if (!DuPriceQuestion(owner, DU_LOOKS, who.slot)) return;
    gDuPickDialog(owner);
}

// ---------------------------------------------------------------- Change Appearance for All (VV2's dialog 214)
// The owner (2026-12-13): VV2's Tech screen row "Change Appearance for All", for the whole family, $450,000, through
// the looks writers Change Appearance already uses (the record's head and body with Original Looks' patcher change, the
// family tree and Last Names; Head Look's file; Skin Tones' file) and no file of its own. VV2's window (dialog 214,
// vv2_origins_icons.rc:280-373; vv2_origins_icons.c:3204-3760) without its masks (Virtual Families has none): for men and
// for women a Body and a Head cycler, each with VV2's "No change" before the first; the family-wide Heads (Off, Random,
// All Black / Brown / Red / Ginger / Blonde / Other hair) and Bodies (Off, Random) that gray the cyclers they replace;
// the Head look rows (Leave as is, Auto, Young, Old, Random); the Skin tone list (a skin tone alone is free, VV's
// SKIN_TONE_FOR_ALL_FREE); Undo changes and Reset to original. VV's price question first, as every row here; OK pays
// once and only when someone's head, body or head look changed. Each family member changed has one record of their own
// (an "Appearance changed" record, or a "Cheat" record for a head look alone; a skin tone is Skin Tones' own record), and
// the purchase one more.
enum { DU_ALL_NONE = -1, DU_ALL_HEADS_RANDOM = 1, DU_ALL_HEADS_HAIR = 2, DU_ALL_LOOK_RANDOM = 3 };
struct DuAllPick {
    int body[2], head[2];        // [0] men, [1] women (the sex drawn); DU_ALL_NONE: No change
    int headMode, bodyMode;      // 0 Off; heads DU_ALL_HEADS_RANDOM or DU_ALL_HEADS_HAIR + the color (kDuHair); bodies 1 Random
    int look[2];                 // DU_ALL_NONE Leave as is, DU_LOOK_AUTO / YOUNG / OLD, DU_ALL_LOOK_RANDOM
    int tone;                    // 0 Leave as is, else the tone for everyone (1..10, SKIN_DEFAULT)
    bool reset;                  // Reset to original: each one's original look, the Auto head look, the birth tone
    bool lookOffered, toneOffered;
};
struct DuAllPlan { int slot, head, body, look, tone, oldHead, oldBody, oldLook, oldTone; };

// The other DLLs' parts and the dice (stood in for by the tests).
static unsigned DuAllRollGame(unsigned n) { return n ? (unsigned)GetRandom((int)n) % n : 0; }
static int DuAllLookGetGame(int slot) { DuHeadGetFn get = DuHeadGet(); return get ? get(slot) : -1; }
static bool DuAllOriginalGame(int slot, int *head, int *body) {
    typedef int (__cdecl *OrigGetFn)(int, int *, int *, int *);
    OrigGetFn get = (OrigGetFn)LooksProc(kOrigLookDll, "VF1OrigLook_Get");
    int sex = 0;
    return get && get(slot, &sex, head, body) == 1 && *head >= 0 && *head < AppearanceRows && *body >= 0 &&
           *body < AppearanceRows;
}
static bool DuAllFemaleGame(int slot, const unsigned char *v) {   // the sex drawn: the kept one, or Gender presentation's
    typedef int (__cdecl *PresentationFn)(int);
    PresentationFn shown = (PresentationFn)LooksProc(kGenderDll, "VF1Gender_Presentation");
    return (*(const int *)(v + 0x2A38) == 1) != (shown && shown(slot) == 1);
}
static void DuAllLookWrittenGame(int slot, int oldHead, int oldBody, const char *how) {
    SyncTreeLook(slot);
    LastNamesLook(slot, oldHead, oldBody);
    LogLook(slot, oldHead, oldBody, how);
}
static unsigned (*gDuAllRoll)(unsigned n) = DuAllRollGame;
static int (*gDuAllLookGet)(int slot) = DuAllLookGetGame;
static bool (*gDuAllOriginal)(int slot, int *head, int *body) = DuAllOriginalGame;
static bool (*gDuAllFemale)(int slot, const unsigned char *v) = DuAllFemaleGame;
static void (*gDuAllLookWritten)(int slot, int oldHead, int oldBody, const char *how) = DuAllLookWrittenGame;

static bool DuAllChosen(const DuAllPick &p) {   // anything at all chosen (a skin tone too)
    return p.body[0] >= 0 || p.body[1] >= 0 || p.head[0] >= 0 || p.head[1] >= 0 || p.headMode || p.bodyMode ||
           p.look[0] != DU_ALL_NONE || p.look[1] != DU_ALL_NONE || p.tone || p.reset;
}
static bool DuAllLooksChanged(const DuAllPlan &m) {
    return m.head != m.oldHead || m.body != m.oldBody || m.look != m.oldLook;
}

// Every living family member's new look, worked out before anything is written (VV2's vv2_caf_build_plan: Reset to
// original first, then the cyclers, then the family-wide Heads and Bodies; then the head look and the skin tone).
// Returns how many family members there are; `out` holds each one's look now and planned.
static int DuAllPlanFamily(const DuAllPick &p, DuAllPlan *out, int cap) {
    int n = 0;
    for (int i = 0; i < VillagerSlots && n < cap; ++i) {
        unsigned char *v = gDuFamilyMember(i);
        if (!v) continue;
        DuAllPlan &m = out[n++];
        int s = gDuAllFemale(i, v) ? 1 : 0;
        m.slot = i;
        m.head = m.oldHead = *(int *)(v + 0x2A60);
        m.body = m.oldBody = *(int *)(v + 0x2A64);
        int look = p.lookOffered ? gDuAllLookGet(i) : -1;
        m.look = m.oldLook = look;
        int tone = 0, birth = 0;
        bool toned = p.toneOffered && SkinGet && SkinGet(i, &tone, &birth) == 1;
        m.tone = m.oldTone = toned ? tone : 0;
        int h = 0, b = 0;
        if (p.reset && gDuAllOriginal(i, &h, &b)) {
            m.head = h;
            m.body = b;
            if (look >= 0) m.look = DU_LOOK_AUTO;
            if (toned && birth > 0) m.tone = birth;
        }
        if (p.head[s] >= 0) m.head = p.head[s];
        if (p.body[s] >= 0) m.body = p.body[s];
        if (p.headMode == DU_ALL_HEADS_RANDOM) {
            m.head = (int)gDuAllRoll(AppearanceRows);
        } else if (p.headMode >= DU_ALL_HEADS_HAIR && p.headMode < DU_ALL_HEADS_HAIR + DU_HAIRS) {
            int c = p.headMode - DU_ALL_HEADS_HAIR;
            m.head = kDuHair[s][c][gDuAllRoll(kDuHairN[s][c])];
        }
        if (p.bodyMode) m.body = (int)gDuAllRoll(AppearanceRows);
        if (look >= 0 && p.look[s] == DU_ALL_LOOK_RANDOM) m.look = DuRandomLook(m.look, (int)gDuAllRoll(2));
        else if (look >= 0 && p.look[s] >= DU_LOOK_AUTO && p.look[s] <= DU_LOOK_OLD) m.look = p.look[s];
        if (toned && p.tone) m.tone = p.tone;
    }
    return n;
}

static const wchar_t kDuAllName[] = TR_N(L"Change Appearance for All");

// OK: the plan, the money, VV2's head genetics warning, then the head looks (the only writes that can fail: one that
// fails puts the others back and nothing is changed or paid), the skin tones, the heads and bodies, one charge and the
// records. DU_DONE, DU_NO_CHANGE (said), DU_POOR (said; the window stays open) or DU_ASKED_NO (the warning's Cancel; the
// window stays open).
// Not bought: "Purchase refused" with the reason (everything is logged).
static void DuAllRefused(const wchar_t *how) {
    LogPurchase(PURCHASE_REFUSED, LOG_EN(kDuAllName), 0, DuPrice(DU_LOOKS_ALL), how, -1);
}
static int DuAllCommit(HWND owner, const DuAllPick &p) {
    if (!DuAllChosen(p)) {   // VV2's words, in money
        DuAllRefused(LOG_EN(L"no appearance options were selected"));
        gDuAsk(owner, TR(L"No appearance options were selected. No money has been deducted."),
               MB_OK | MB_ICONINFORMATION);
        return DU_NO_CHANGE;
    }
    static DuAllPlan plan[64];
    int n = DuAllPlanFamily(p, plan, 64), others = 0, tones = 0;
    bool heads = false;
    for (int k = 0; k < n; ++k) {
        if (DuAllLooksChanged(plan[k])) ++others;
        if (plan[k].tone != plan[k].oldTone) ++tones;
        if (plan[k].head != plan[k].oldHead) heads = true;
    }
    if (others + tones == 0) {
        DuAllRefused(LOG_EN(L"no family member to change"));
        gDuAsk(owner, TR(L"No family members matched the selected appearance options. No money has been deducted."),
               MB_OK | MB_ICONINFORMATION);
        return DU_NO_CHANGE;
    }
    int price = others ? DuPrice(DU_LOOKS_ALL) : 0;
    if (others && gDuMoneyNow() < (float)price) {
        DuLogPoor(DU_LOOKS_ALL, price, -1);
        DuResult(owner, DU_LOOKS_ALL, DU_POOR);
        return DU_POOR;
    }
    if (heads && gDuAsk(owner, TR(L"Warning: This will change the head genetics of every family member of the selected "
                                  L"sex, affecting their descendants.\n\nProceed?"),
                        MB_OKCANCEL | MB_ICONWARNING) != IDOK) {
        LogPurchase(PURCHASE_CANCELLED, LOG_EN(kDuAllName), 0, DuPrice(DU_LOOKS_ALL),
                    LOG_EN(L"Cancel on the head genetics warning"), -1);
        return DU_ASKED_NO;
    }
    for (int k = 0; k < n; ++k) {
        if (plan[k].look == plan[k].oldLook || gDuHeadSet(plan[k].slot, plan[k].look) == 1) continue;
        for (int j = 0; j < k; ++j)
            if (plan[j].look != plan[j].oldLook) gDuHeadSet(plan[j].slot, plan[j].oldLook);
        DuAllRefused(LOG_EN(L"the head looks could not be kept"));
        gDuAsk(owner, TR(L"The head looks could not be kept: the patcher's file for this save could not be written. "
                         L"Nothing was changed and no money has been deducted."), MB_OK | MB_ICONINFORMATION);
        return DU_NO_CHANGE;
    }
    double before = gDuMoneyNow();
    static const char *const kLook[] = { LOG_EN("Auto"), LOG_EN("Young"), LOG_EN("Old") };
    for (int k = 0; k < n; ++k) {
        const DuAllPlan &m = plan[k];
        if (m.tone != m.oldTone) gDuToneSet(m.slot, m.tone);   // Skin Tones writes its own "Appearance changed" record
        if (!DuAllLooksChanged(m)) continue;
        char how[160];
        if (m.look != m.oldLook)
            sprintf_s(how, 160, LOG_EN("Change Appearance for All; Head look: %s -> %s"), kLook[m.oldLook % 3],
                      kLook[m.look % 3]);
        else
            strcpy_s(how, 160, LOG_EN("Change Appearance for All"));
        if (m.head != m.oldHead || m.body != m.oldBody) {
            LooksPatcherChange(m.slot);   // Original Looks: the patcher's change, not the game's
            unsigned char *v = gDuFamilyMember(m.slot);
            *(int *)(v + 0x2A60) = m.head;
            *(int *)(v + 0x2A64) = m.body;
            gDuAllLookWritten(m.slot, m.oldHead, m.oldBody, how);
        } else if (LogOn()) {             // the head look alone: its own record
            wchar_t line[120];
            swprintf(line, 120, LOG_EN(L"Head look: %hs -> %hs\n"), kLook[m.oldLook % 3], kLook[m.look % 3]);
            LogCheat(m.slot, LOG_EN(kDuAllName), line);
        }
    }
    if (others) {
        gDuCharge(price);
        if (LogOn()) {
            wchar_t lines[300];
            swprintf(lines, 300, LOG_EN(L"Bought: %ls for $%d\nFamily members changed: %d\nMoney: $%.0f -> $%.0f\n"),
                     LOG_EN(kDuAllName), price, others, before, (double)gDuMoneyNow());
            LogCheat(-1, LOG_EN(kDuAllName), lines);
        }
    }
    wchar_t text[300];
    if (others)
        swprintf(text, 300, TR(L"Change Appearance for All applied to %d %ls."), others, DuMembers(others));
    else
        wcscpy_s(text, 300, TR(L"The skin tones were changed. A skin tone alone is free: no money has been deducted."));
    gDuAsk(owner, text, MB_OK | MB_ICONINFORMATION);
    return DU_DONE;
}

namespace du_all {
using namespace Gdiplus;
enum { ID_PREVIEW = 3201,                      // + sex * 3 + part (0 body, 1 head), VV2's ids
       ID_PREV = 3211, ID_NEXT = 3221,         // + sex * 3 + part
       ID_HEADS = 3250, ID_BODIES = 3260,      // + the mode
       ID_LOOK = 3520,                         // + sex * 10 + 0 Leave as is, 1 Auto, 2 Young, 3 Old, 4 Random
       ID_UNDO = 3500, ID_RESET = 3501, ID_TONE_LABEL = 3508, ID_TONE = 3509, ID_PRICE = 3510 };
static DuAllPick gAll;
static bool gOrigOffered;

// One part's picture: the young head or the body of the cycler's sex, the game's own, or VV2's "No change".
static void DrawPart(DRAWITEMSTRUCT *d, int sex, int part, int row) {
    int w = d->rcItem.right - d->rcItem.left, h = d->rcItem.bottom - d->rcItem.top;
    if (w <= 0 || h <= 0) return;
    HDC mem = CreateCompatibleDC(d->hDC);
    HBITMAP bmp = CreateCompatibleBitmap(d->hDC, w, h);
    HGDIOBJ oldBmp = SelectObject(mem, bmp);
    RECT all = { 0, 0, w, h };
    FillRect(mem, &all, (HBRUSH)GetStockObject(WHITE_BRUSH));
    FrameRect(mem, &all, (HBRUSH)GetStockObject(GRAY_BRUSH));
    Bitmap *sheet = row >= 0 ? du_pick::Sheet(part ? du_pick::SHEET_HEADS : du_pick::SHEET_BODIES) : 0;
    if (sheet) {
        int cw = part ? DU_HEAD_W : DU_BODY_CELL, ch = part ? DU_HEAD_H : DU_BODY_CELL;
        int col = part ? sex * 3 : sex;
        float k = min((float)(w - 6) / (float)cw, (float)(h - 6) / (float)ch);
        Graphics g(mem);
        g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
        g.SetPixelOffsetMode(PixelOffsetModeHalf);
        RectF to((w - cw * k) / 2, (h - ch * k) / 2, cw * k, ch * k);
        g.DrawImage(sheet, to, (REAL)(col * cw), (REAL)(row * ch), (REAL)cw, (REAL)ch, UnitPixel);
    } else {
        HGDIOBJ oldFont = SelectObject(mem, (HFONT)SendMessageW(d->hwndItem, WM_GETFONT, 0, 0));
        SetBkMode(mem, TRANSPARENT);
        wchar_t text[80];
        if (row >= 0) swprintf(text, 80, part ? TR(L"Hairstyle %d") : TR(L"Outfit %d"), row);
        else wcscpy_s(text, 80, TR(L"No change"));
        DrawTextW(mem, text, -1, &all, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        SelectObject(mem, oldFont);
    }
    BitBlt(d->hDC, d->rcItem.left, d->rcItem.top, w, h, mem, 0, 0, SRCCOPY);
    SelectObject(mem, oldBmp);
    DeleteObject(bmp);
    DeleteDC(mem);
}

static void Repaint(HWND dlg) {
    for (int s = 0; s < 2; ++s)
        for (int part = 0; part < 2; ++part) InvalidateRect(GetDlgItem(dlg, ID_PREVIEW + s * 3 + part), 0, FALSE);
}

// A family-wide group (VV2's caf_set_group): its radio checked; any but Off grays the cyclers it replaces and clears
// them.
static void SetMode(HWND dlg, int part, int mode) {
    int first = part ? ID_HEADS : ID_BODIES, count = part ? DU_ALL_HEADS_HAIR + DU_HAIRS : 2;
    CheckRadioButton(dlg, first, first + count - 1, first + mode);
    (part ? gAll.headMode : gAll.bodyMode) = mode;
    for (int s = 0; s < 2; ++s) {
        EnableWindow(GetDlgItem(dlg, ID_PREV + s * 3 + part), mode == 0);
        EnableWindow(GetDlgItem(dlg, ID_NEXT + s * 3 + part), mode == 0);
        if (mode) (part ? gAll.head : gAll.body)[s] = DU_ALL_NONE;
    }
    Repaint(dlg);
}

// Every control to its start: the window opening, and Undo changes (VV2's caf_start).
static void Start(HWND dlg) {
    gAll.body[0] = gAll.body[1] = gAll.head[0] = gAll.head[1] = DU_ALL_NONE;
    gAll.look[0] = gAll.look[1] = DU_ALL_NONE;
    gAll.tone = 0;
    gAll.reset = false;
    SetMode(dlg, 1, 0);
    SetMode(dlg, 0, 0);
    for (int s = 0; s < 2; ++s) CheckRadioButton(dlg, ID_LOOK + s * 10, ID_LOOK + s * 10 + 4, ID_LOOK + s * 10);
    SendDlgItemMessageW(dlg, ID_TONE, CB_SETCURSEL, 0, 0);
}

// Reset to original (VV's vvfp_ax_reset_all_ask): how many originals are known; nothing is written before OK.
static void AskReset(HWND dlg) {
    int known = 0, unknown = 0, h = 0, b = 0;
    for (int i = 0; i < VillagerSlots; ++i)
        if (gDuFamilyMember(i)) ++(gDuAllOriginal(i, &h, &b) ? known : unknown);
    if (!known) {
        gDuAsk(dlg, TR(L"Original look not known. Nothing was changed."), MB_OK | MB_ICONINFORMATION);
        return;
    }
    wchar_t text[400];
    swprintf(text, 400, TR(L"Reset %d %ls to their original look (head, body, the Auto head look and the birth skin tone) "
                           L"when you press OK? The other choices here are applied over it."), known, DuMembers(known));
    if (unknown) {
        wchar_t more[200];
        swprintf(more, 200, TR(L"The original look of %d %ls is not known; they keep theirs."), unknown,
                 DuMembers(unknown));
        wcscat_s(text, 400, L"\n\n");
        wcscat_s(text, 400, more);
    }
    if (gDuAsk(dlg, text, MB_OKCANCEL | MB_ICONQUESTION) == IDOK) gAll.reset = true;
}

static void Cancelled(HWND dlg, const wchar_t *how) {
    EndDialog(dlg, IDCANCEL);
    LogPurchase(PURCHASE_CANCELLED, LOG_EN(kDuAllName), 0, DuPrice(DU_LOOKS_ALL), how, -1);
}

static INT_PTR CALLBACK Proc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_INITDIALOG: {
        HWND tone = GetDlgItem(dlg, ID_TONE);
        int row = (int)SendMessageW(tone, CB_ADDSTRING, 0, (LPARAM)TR(L"Leave as is"));
        SendMessageW(tone, CB_SETITEMDATA, row, 0);
        for (const auto &c : kSkinChoices) {
            if (c.tone == SKIN_RESET) continue;
            row = (int)SendMessageW(tone, CB_ADDSTRING, 0, (LPARAM)Tr(c.label));
            SendMessageW(tone, CB_SETITEMDATA, row, c.tone);
        }
        if (!gAll.toneOffered) {
            ShowWindow(tone, SW_HIDE);
            ShowWindow(GetDlgItem(dlg, ID_TONE_LABEL), SW_HIDE);
        }
        for (int s = 0; s < 2; ++s)
            for (int k = 0; k <= 4; ++k) EnableWindow(GetDlgItem(dlg, ID_LOOK + s * 10 + k), gAll.lookOffered);
        EnableWindow(GetDlgItem(dlg, ID_RESET), gOrigOffered);
        wchar_t cost[48], text[200];
        DuMoney(cost, 48, DuPrice(DU_LOOKS_ALL));
        swprintf(text, 200, TR(L"OK charges %ls. Cancel changes nothing."), cost);
        SetDlgItemTextW(dlg, ID_PRICE, text);
        Start(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_DRAWITEM: {
        int id = (int)wp - ID_PREVIEW, s = id / 3, part = id % 3;
        if (id < 0 || s > 1 || part > 1) return FALSE;
        DrawPart((DRAWITEMSTRUCT *)lp, s, part, part ? gAll.head[s] : gAll.body[s]);
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if ((id >= ID_PREV && id < ID_PREV + 6) || (id >= ID_NEXT && id < ID_NEXT + 6)) {
            int k = id >= ID_NEXT ? id - ID_NEXT : id - ID_PREV, s = k / 3, part = k % 3;
            if (part > 1) return TRUE;
            int &v = (part ? gAll.head : gAll.body)[s];
            v += id >= ID_NEXT ? 1 : -1;               // VV2's caf_cycle: No change, then 0 .. 49
            if (v < DU_ALL_NONE) v = AppearanceRows - 1;
            if (v >= AppearanceRows) v = DU_ALL_NONE;
            InvalidateRect(GetDlgItem(dlg, ID_PREVIEW + k), 0, FALSE);
        } else if (id >= ID_HEADS && id < ID_HEADS + DU_ALL_HEADS_HAIR + DU_HAIRS) {
            SetMode(dlg, 1, id - ID_HEADS);
        } else if (id >= ID_BODIES && id < ID_BODIES + 2) {
            SetMode(dlg, 0, id - ID_BODIES);
        } else if (id >= ID_LOOK && id < ID_LOOK + 15 && (id - ID_LOOK) % 10 <= 4) {
            int s = (id - ID_LOOK) / 10, k = (id - ID_LOOK) % 10;
            gAll.look[s] = k == 0 ? DU_ALL_NONE : k == 4 ? DU_ALL_LOOK_RANDOM : k - 1;
        } else if (id == ID_TONE && HIWORD(wp) == CBN_SELCHANGE) {
            int sel = (int)SendDlgItemMessageW(dlg, ID_TONE, CB_GETCURSEL, 0, 0);
            gAll.tone = sel < 0 ? 0 : (int)SendDlgItemMessageW(dlg, ID_TONE, CB_GETITEMDATA, sel, 0);
        } else if (id == ID_UNDO) {
            Start(dlg);
        } else if (id == ID_RESET) {
            AskReset(dlg);
        } else if (id == IDOK) {
            int status = DuAllCommit(dlg, gAll);
            if (status != DU_POOR && status != DU_ASKED_NO) EndDialog(dlg, IDOK);
        } else if (id == IDCANCEL) {
            Cancelled(dlg, LOG_EN(L"Cancel (or Esc)"));
        }
        return TRUE;
    }
    case WM_CLOSE: Cancelled(dlg, LOG_EN(L"the window's X")); return TRUE;
    }
    return FALSE;
}
}  // namespace du_all

// VV2's dialog 214, without the masks: the men's and the women's cyclers (each with its Head look row), the family-wide
// Heads and Bodies and the Skin tone list on the right, the price, then Undo changes / Reset to original / OK / Cancel.
static Template &DuAllTemplate() {
    static Template t;
    using namespace du_all;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP, radio = BS_AUTORADIOBUTTON;
    t.Begin(kDuAllName, 486, 284);
    static const wchar_t *const kGroup[2] = { TR_N(L"Male Family Members"), TR_N(L"Female Family Members") };
    static const wchar_t *const kLooks[5] = { TR_N(L"Leave as is"), TR_N(L"Auto (old from 45)"), TR_N(L"Young"),
                                              TR_N(L"Old"), TR_N(L"Random") };
    static const int kLookX[5] = { 52, 106, 182, 220, 250 }, kLookW[5] = { 52, 74, 36, 28, 40 };
    for (int s = 0; s < 2; ++s) {
        int y = 4 + s * 120;
        t.Item(BUTTON, BS_GROUPBOX, 6, y, 296, 116, -1, kGroup[s]);
        for (int part = 0; part < 2; ++part) {
            int x = 22 + part * 140;
            t.Item(STATIC, SS_CENTER, x, y + 12, 70, 9, -1, part ? TR_N(L"Head") : TR_N(L"Body"));
            t.Item(BUTTON, push, x - 14, y + 46, 12, 20, ID_PREV + s * 3 + part, L"<");
            t.Item(STATIC, SS_OWNERDRAW, x, y + 22, 70, 74, ID_PREVIEW + s * 3 + part, L"");
            t.Item(BUTTON, push, x + 72, y + 46, 12, 20, ID_NEXT + s * 3 + part, L">");
        }
        t.Item(STATIC, SS_LEFT, 12, y + 101, 40, 9, -1, TR_N(L"Head look:"));
        for (int k = 0; k < 5; ++k)
            t.Item(BUTTON, radio | (k ? 0 : WS_GROUP | WS_TABSTOP), kLookX[k], y + 100, kLookW[k], 10,
                   ID_LOOK + s * 10 + k, kLooks[k]);
    }
    static const wchar_t *const kHeads[DU_ALL_HEADS_HAIR + DU_HAIRS] = {
        TR_N(L"Off (use Head selectors at left)"), TR_N(L"Random (by sex)"), TR_N(L"All Black Hair"),
        TR_N(L"All Brown Hair"), TR_N(L"All Red / Ginger Hair"), TR_N(L"All Blonde Hair"),
        TR_N(L"All Other Hair / Styles") };
    t.Item(BUTTON, BS_GROUPBOX, 310, 4, 170, 100, -1, TR_N(L"Family-wide Heads"));
    for (int k = 0; k < DU_ALL_HEADS_HAIR + DU_HAIRS; ++k)
        t.Item(BUTTON, radio | (k ? 0 : WS_GROUP | WS_TABSTOP), 318, 16 + k * 12, 156, 10, ID_HEADS + k, kHeads[k]);
    t.Item(BUTTON, BS_GROUPBOX, 310, 108, 170, 40, -1, TR_N(L"Family-wide Bodies"));
    t.Item(BUTTON, radio | WS_GROUP | WS_TABSTOP, 318, 120, 156, 10, ID_BODIES, TR_N(L"Off (use Body selectors at left)"));
    t.Item(BUTTON, radio, 318, 132, 156, 10, ID_BODIES + 1, TR_N(L"Random (by sex)"));
    t.Item(STATIC, SS_LEFT, 312, 158, 40, 9, ID_TONE_LABEL, TR_N(L"Skin tone:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP | WS_GROUP, 354, 156, 126, 120, ID_TONE, L"");
    t.Item(STATIC, SS_LEFT, 312, 176, 168, 60, -1,
           TR_N(L"A skin tone alone is free. The head look and the skin tone need Head Look and Skin Tones."));
    t.Item(STATIC, SS_CENTER, 6, 246, 474, 9, ID_PRICE, L"");
    t.Item(BUTTON, push, 8, 262, 60, 16, ID_UNDO, TR_N(L"Undo changes"));
    t.Item(BUTTON, push, 72, 262, 74, 16, ID_RESET, TR_N(L"Reset to original"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 374, 262, 50, 16, IDOK, TR_N(L"OK"));
    t.Item(BUTTON, push, 430, 262, 50, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

static INT_PTR DuAllDialogGame(HWND owner) {
    return DialogBoxIndirectParamW(Module, DuAllTemplate().Get(), owner, du_all::Proc, 0);
}
static INT_PTR (*gDuAllDialog)(HWND owner) = DuAllDialogGame;   // stood in for by the tests

// The row: VV's price question first (as Change Appearance asks it), then the window; OK pays only when someone changed.
static void DuShowAllPicker(HWND owner) {
    DuAllPick &p = du_all::gAll;
    p = DuAllPick();
    p.lookOffered = DuHeadGet() != 0;
    p.toneOffered = SkinSet && SkinGet;
    du_all::gOrigOffered = LooksProc(kOrigLookDll, "VF1OrigLook_Get") != 0;
    if (!DuPriceQuestion(owner, DU_LOOKS_ALL, -1)) return;
    gDuAllDialog(owner);
}

// ---------------------------------------------------------------- the Villager Upgrades window (VV1's dialog 202)
enum { ID_DU_BUY = 3600, ID_DU_COST = 3610, ID_DU_WHO = 3620, ID_DU_SKIP = 3630, ID_DU_CHECK = 3640, ID_DU_ICON = 3650,
       ID_DU_FAMILY = 3660 };
static DuWho gDuWho;

// A row's picture, as the dialog manager draws VV's ICON statement: the icon resource at the system's icon size (the
// static control takes that size). Not in this build (a test harness without vf1fun.rc): no picture.
static void DuSetIcon(HWND dlg, int id, int resource) {
    HICON icon = (HICON)LoadImageW(Module, MAKEINTRESOURCEW(resource), IMAGE_ICON, 0, 0, LR_DEFAULTSIZE | LR_SHARED);
    if (icon) SendDlgItemMessageW(dlg, id, STM_SETICON, (WPARAM)icon, 0);
}

// Whether a row shows VV's checkmark badge: VV shows it only on an owned Tech or Food Point Doubler (vv1_origins_icons.c:
// 2844-2852, vv2_origins_icons.c:345-350), so no Villager Upgrades row ever shows it.
static bool DuRowChecked(int) { return false; }
// Choose Time Skip Amount (time_skip.inc), for the whole family: here as VV has it among its upgrades, priced in money
// (the owner, 2026-12-11), and still on Time Controls. Part of the Time Controls patch: grayed out when that is off.
static bool DuTimeSkipOffered() { return SettingOn(L"TimeControls", true); }

static INT_PTR CALLBACK DuProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        UseNameFont(dlg, ID_DU_WHO);
        wchar_t s[VF1_NAME_BOX_BYTES + 32];
        swprintf(s, VF1_NAME_BOX_BYTES + 32, L"%ls", gDuWho.v ? NameW((const char *)(gDuWho.v + 0x2A44), 0x19) : L"");
        SetDlgItemTextW(dlg, ID_DU_WHO, s);
        for (int row = 0; row < DU_ROWS; ++row) {
            wchar_t cost[48];
            DuMoney(cost, 48, DuPrice(row));
            SetDlgItemTextW(dlg, ID_DU_COST + row, cost);
            DuSetIcon(dlg, ID_DU_ICON + row, kDuRows[row].icon);
            DuSetIcon(dlg, ID_DU_CHECK + row, DU_ICON_CHECK);
            ShowWindow(GetDlgItem(dlg, ID_DU_CHECK + row), DuRowChecked(row) ? SW_SHOW : SW_HIDE);
        }
        wchar_t skip[128];
        SetDlgItemTextW(dlg, ID_DU_SKIP, TimeSkipButtonText(skip, 128));   // "Choose Time Skip Amount ($N)..."
        EnableWindow(GetDlgItem(dlg, ID_DU_SKIP), DuTimeSkipOffered());
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_DU_SKIP) {
            // Once the skip has started this window closes, so the game runs (VV: the menu closes, then the skip).
            if (DuTimeSkipOffered() && TimeSkipClicked(dlg)) EndDialog(dlg, 0);
        } else if (id >= ID_DU_BUY && id < ID_DU_BUY + DU_ROWS) {
            int row = id - ID_DU_BUY;
            if (row == DU_LOOKS) DuShowPicker(dlg, gDuWho);
            else if (row == DU_LOOKS_ALL) DuShowAllPicker(dlg);
            else if (row >= DU_FAMILY) DuBuyAll(dlg, row);
            else DuBuyRow(dlg, row, gDuWho);
        } else if (id == IDCANCEL || id == IDOK) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

// A row's top: the family member's rows under their name, the whole family's under "For the whole family:".
static int DuRowY(int row) { return row < DU_FAMILY ? 22 + row * 32 : 164 + (row - DU_FAMILY) * 32; }

static Template &DuTemplate() {
    static Template t;
    t.Begin(kDuTitle, 310, 310);
    t.Item(STATIC, SS_LEFT | SS_NOPREFIX, 10, 6, 290, 10, ID_DU_WHO, L"");
    t.Item(STATIC, SS_LEFT, 10, 150, 290, 10, ID_DU_FAMILY, TR_N(L"For the whole family:"));
    for (int row = 0; row < DU_ROWS; ++row) {
        int y = DuRowY(row);
        // VV's row (dialog 202): the picture at x 8, its badge on it at x 22, 12 units lower, the words from x 40
        t.Item(STATIC, SS_ICON, 8, y - 2, 24, 24, ID_DU_ICON + row, L"");
        t.Item(STATIC, SS_ICON, 22, y + 10, 12, 12, ID_DU_CHECK + row, L"");
        t.Item(STATIC, SS_LEFT, 40, y, 195, 10, -1, kDuRows[row].label);
        t.Item(STATIC, SS_LEFT, 40, y + 12, 150, 9, ID_DU_COST + row, L"");
        t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, y + 1, 55, 18, ID_DU_BUY + row, TR_N(L"Buy"));
    }
    // the label is set when the window opens: "Choose Time Skip Amount ($N)..." (time_skip.inc)
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 260, 285, 18, ID_DU_SKIP, TR_N(L"Choose Time Skip Amount (free)..."));
    t.Item(STATIC, SS_CENTER, 20, 282, 270, 9, -1, TR_N(L"Press ESC to exit this menu."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 120, 292, 70, 14, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

// The family member the Details screen shows: theGameState +1B308h, the villager id the screen passes to
// CVillagerManager::GetVillager (0x44BC56..0x44BC67).
typedef unsigned char *(__thiscall *GetVillagerFn)(void *manager, int id);
// Whether the game counts the family member grown up (Set exact values' own rule: story_page.inc).
static bool DuGrownUp(int slot) {
    StoryWho s = StoryWhoOf(slot);
    return s.ageUnits >= kGrownUpUnits || s.career || s.partner || s.pregnant;
}
static DuWho DuDetailsWho() {
    DuWho w = { 0, -1, false, false };
    unsigned char *gs = (unsigned char *)GameStateGet();
    if (!gs) return w;
    unsigned char *v = ((GetVillagerFn)0x489900)(VillagerManager, *(int *)(gs + 0x1B308));
    unsigned off = (unsigned)(v - Villager(0));
    if (!v || off % 0x145FC || off / 0x145FC >= (unsigned)VillagerSlots) return w;
    w.slot = (int)(off / 0x145FC);
    w.v = v;
    w.living = VillagerPresent(w.slot);
    w.grown = w.living && DuGrownUp(w.slot);
    return w;
}

static void ShowDetailsUpgrades() {
    gDuWho = DuDetailsWho();
    DialogBoxIndirectParamW(Module, DuTemplate().Get(), GameWindow(), DuProc, 0);
}

// ---------------------------------------------------------------- the button on the Details screen
// theVillagerScene (vtable 0x4B7288, made once when the game starts, 0x4231A2): its Done button is the game's button
// art 26h at (8, 235h), id 1 (0x44A4E5..0x44A54A). The Upgrades button is the same art, beside Done, as the store's
// Upgrades button beside the store's Done. It is added the first time the screen is shown (Activate, slot 9) and its
// click (HandleMessage, slot 3: message 8, the button's id) opens the Villager Upgrades window; every other message
// goes to the game's own handler.
static unsigned *const DetailsVtable = (unsigned *)0x4B7288;
static const int DetailsActivateSlot = 9;
static const int DetailsDoneX = 8, DetailsDoneY = 0x235;
static const int DetailsUpgradesButtonId = 0x5647;   // 'VG', not used by the screen (its buttons are 1, 3 and 4)
typedef void (__thiscall *ActivateFn)(void *scene, bool on);
static HandleMessageFn OriginalDetailsHandleMessage;
static ActivateFn OriginalDetailsActivate;
static void *gDetailsButtonScene;

static void AddDetailsUpgradesButton(void *scene) {
    void *button = GameNew(0x14);
    if (!button) return;
    void *grid = GetImageGrid(GraphicsGet(), DoneButtonImage);
    ldwPoint pos = { DetailsDoneX, DetailsDoneY };
    ButtonCtor(button, DetailsUpgradesButtonId, grid, pos, scene, false);
    void *font = *(void **)StringsGet();
    unsigned colour = *ButtonTextColour;
    ButtonSetText(button, TR_A(60, "Upgrades"), colour, colour, colour, font);
    int width = ButtonGetWidth(button);
    ButtonSetPos(button, DetailsDoneX + width + 12, DetailsDoneY);
    AddControl(scene, button);
}

static void __fastcall DetailsActivate(void *scene, void *, bool on) {
    if (on && scene != gDetailsButtonScene) {
        AddDetailsUpgradesButton(scene);
        gDetailsButtonScene = scene;
    }
    OriginalDetailsActivate(scene, on);
}

static bool __fastcall DetailsHandleMessage(void *scene, void *, int message, int param) {
    if (message == MessageButtonClicked && param == DetailsUpgradesButtonId) {
        LeaveFullscreen windowed;
        ShowDetailsUpgrades();
        return false;
    }
    return OriginalDetailsHandleMessage(scene, message, param);
}

// Both slots, or neither.
static void InstallDetailsUpgrades() {
    unsigned activate = 0, handle = 0;
    if (!HookVtableSlot(DetailsVtable + DetailsActivateSlot, (void *)&DetailsActivate, &activate)) return;
    OriginalDetailsActivate = (ActivateFn)activate;
    if (!HookVtableSlot(DetailsVtable + StoreHandleMessageSlot, (void *)&DetailsHandleMessage, &handle)) {
        DWORD old;
        unsigned *slot = DetailsVtable + DetailsActivateSlot;
        if (VirtualProtect(slot, 4, PAGE_READWRITE, &old)) { *slot = activate; VirtualProtect(slot, 4, old, &old); }
        return;
    }
    OriginalDetailsHandleMessage = (HandleMessageFn)handle;
}

// Head Look (vf1headlook.dll), installed with this setting: Change Appearance's head look.
static void LoadHeadLookCompanion() { LoadLooksCompanion(L"vf1headlook.dll", "VF1HeadLook_Startup"); }
