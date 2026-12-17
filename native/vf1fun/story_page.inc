// story_page.inc -- the Upgrades menu's Story / Cheat Upgrades page. Included after villager_upgrades.inc.
//
// The Virtual Villagers Fun Patcher's "Story / Cheat Upgrades" window, for a family game. VV's window holds free
// upgrades, Pick Island Event and the Custom Island Event maker, which sets villagers' values ("anything Cheat
// Engine can set is supportable") and asks "do this at your own risk" before anything risky that does not crash or
// corrupt. Virtual Families 1 already has most of it on its own pages, so this page does not copy them:
//   * Story: buttons that open the existing pages (Pick an Event, Roll the Dice, Revive a Family Member, the Family
//     page, Services, Cheat Upgrades' money and food, Villager Cheats). Each goes through the Upgrades menu's own
//     button (the page closes with that button's id and the menu clicks it), so its setting, price, Free and
//     Guaranteed Cheats and confirmations are exactly the menu's own. A button whose page is off is greyed out here
//     too. Free upgrades are Free and Guaranteed Cheats' (its own patch row).
//   * Set exact values: what is new. One family member's age (in years), health, happiness, energy and Fed, each any
//     value the game's own fields hold (StoryCheck). A blank box keeps the value. A value that would break the
//     family's records is refused with the reason; a risky one asks first, with the owner's VV words, Cancel the
//     default. Health 0 (the owner, 2026-12-03) asks Yes / No first, No the default: it is how the game marks
//     someone who has died, so the game may let them die or behave unpredictably. Yes writes it through the game's
//     own CVillagerState::SetHealth (cause -1, "Unknown", the cause the game's own health damage passes) and nothing
//     more: the game does whatever it does with a health of 0 (its own old-age death is that same call, cause 2).
//   * Owned Upgrades... (owned_upgrades.inc): a tick box for every one-time upgrade the family can own.
//
// The fields are the Villager Cheats' own (vf1fun.cpp, confirmed live against the Detail screen): age in age units
// at villager +0x2A34 (20 a year; Set Age to 18 writes it the same way), health +0x0C, energy +0x34, happiness +0x38
// (0-100, 100 best) and hunger +0x40 (1-100, 100 starving; Fed = 100 - hunger) in the villager state.

#include "owned_upgrades.inc"   // the Owned Upgrades... window (its button is ID_ST_OWNED)

enum { ID_ST_PICK = 800, ID_ST_DICE, ID_ST_REVIVE, ID_ST_FAMILY, ID_ST_SERVICES, ID_ST_CHEATS, ID_ST_VILLAGERS,
       ID_ST_LIST, ID_ST_AGE, ID_ST_HEALTH, ID_ST_HAPPY, ID_ST_ENERGY, ID_ST_FED, ID_ST_SET, ID_ST_NOTE };

// The Story buttons and the Upgrades menu button each one clicks (0: handled on this page).
static const struct { int id; int menu; } kStoryLinks[] = {
    { ID_ST_PICK, ID_UP_PICK }, { ID_ST_DICE, ID_UP_DICE }, { ID_ST_REVIVE, 0 }, { ID_ST_FAMILY, ID_UP_FAMILY },
    { ID_ST_SERVICES, ID_UP_SERVICES }, { ID_ST_CHEATS, ID_UP_CHEATS }, { ID_ST_VILLAGERS, ID_UP_VILLAGERS },
};

// ---------------------------------------------------------------- the values and their ranges
enum { SF_AGE, SF_HEALTH, SF_HAPPY, SF_ENERGY, SF_FED, SF_COUNT };
enum { STORY_OK, STORY_RISK, STORY_REFUSE };
static const int kGrownUpUnits = 18 * 20;           // 18 years: the game's grown-up age (work, marriage, babies)
static const int kStockOldestYears = 75;            // the game's own old age lets nobody live past 75
static const int kOldestRecordYears = 150;          // above it the Oldest Villager record does not count an age
// The widest age the age field holds: years x 20 and the catch-up's ticks (at most 144 at a time) stay under 2^31.
static const long long kMaxAgeYears = 100000000;
static const struct { long long low, high; } kStoryRange[SF_COUNT] = {
    { 0, kMaxAgeYears },   // age, years
    { 0, 100 },            // health: 0 is how the game marks someone who has died (Population): it asks first
    { 0, 100 },            // happiness
    { 0, 100 },            // energy
    { 0, 99 },             // Fed: hunger 1-100 (SetHunger's minimum is 1)
};

// What StoryCheck knows of the family member.
struct StoryWho {
    int ageUnits;          // their age now
    bool career;           // a career (career id is not -1)
    bool partner;          // the family's founder or spouse
    bool pregnant;
    bool mortalityCurve;   // Older Villager Mortality Curve is on (old age past 75 is possible)
};

// Whether `value` may be written to `field` for `who`: STORY_OK, STORY_RISK (ask first; *why says the risk) or
// STORY_REFUSE (*why says why), the reason already translated. Pure: tests/test_vf1fun_dialogs.py runs it.
static int StoryCheck(int field, long long value, const StoryWho &who, const wchar_t **why) {
    *why = 0;
    if (field < 0 || field >= SF_COUNT) return STORY_REFUSE;
    if (value < kStoryRange[field].low || value > kStoryRange[field].high) {
        // translated here, where the reason is made (TR is the translation call itself)
        switch (field) {
        case SF_AGE: *why = TR(L"Age is a number of years from 0 to 100,000,000."); break;
        case SF_HEALTH:
            *why = TR(L"Health is a number from 0 to 100.");
            break;
        case SF_HAPPY: *why = TR(L"Happiness is a number from 0 to 100."); break;
        case SF_ENERGY: *why = TR(L"Energy is a number from 0 to 100."); break;
        default: *why = TR(L"Fed is a number from 0 (starving) to 99 (the game's fullest)."); break;
        }
        return STORY_REFUSE;
    }
    if (field == SF_HEALTH && value == 0) {
        *why = TR(L"A health of 0 is how the game marks someone who has died. Setting it may make this family "
                  L"member die, or the game may behave unpredictably. Set health to 0 anyway?");
        return STORY_RISK;
    }
    if (field != SF_AGE) return STORY_OK;
    long long units = value * 20;
    bool grown = who.ageUnits >= kGrownUpUnits || who.career || who.partner || who.pregnant;
    if (grown && units < kGrownUpUnits) {
        *why = TR(L"They are a grown-up (18 or older, or with a career, a marriage or a baby on the way). The game "
                    L"never makes a grown-up young again, so a child with a career, a marriage or a pregnancy is "
                    L"something the game itself never has.");
        return STORY_RISK;
    }
    if (!grown && units > kGrownUpUnits) {
        *why = TR(L"They are a child. The game's own steps at 18 (going to college, a first career) happen when a "
                    L"child turns 18, so a child made older than 18 may skip them and be a grown-up with no career. "
                    L"(Set Age to 18 on Villager Cheats makes them exactly 18.)");
        return STORY_RISK;
    }
    if (value > kOldestRecordYears) {
        *why = TR(L"Older than 150 years: the Oldest Villager record does not count it, and old age is likely to "
                    L"take them at their next birthday.");
        return STORY_RISK;
    }
    if (value > kStockOldestYears && !who.mortalityCurve) {
        *why = TR(L"Older than 75 years: the game's own old age lets nobody live past 75, so they are likely to die "
                    L"at their next birthday (Older Villager Mortality Curve lets them live longer).");
        return STORY_RISK;
    }
    return STORY_OK;
}

// A number typed in a box: -1 when blank (keep the value), -2 when not a whole number, else the number (at most
// one more than the widest range, so a long number is still refused as out of range).
static long long StoryNumber(const wchar_t *text) {
    while (*text == L' ') ++text;
    if (!*text) return -1;
    long long n = 0;
    for (const wchar_t *p = text; *p; ++p) {
        if (*p == L' ') { while (*p == L' ') ++p; if (*p) return -2; break; }
        if (*p == L',') continue;   // 1,000 as the page writes it
        if (*p < L'0' || *p > L'9') return -2;
        n = n * 10 + (*p - L'0');
        if (n > kMaxAgeYears + 1) n = kMaxAgeYears + 1;
    }
    return n;
}

// The owner's own "do this at your own risk" words (VV, 2026-10-06): the risk, then the advice; OK / Cancel with
// Cancel the default. True when the player chose OK.
static bool StoryRisk(HWND owner, const wchar_t *risk) {
    wchar_t text[2048];
    swprintf(text, 2048, L"%ls\n\n%ls", risk,
             TR(L"Recommended to make a backup of the save. May cause issues with gameplay. Continue at your own "
                L"risk!"));
    return MessageBoxW(owner, text, TR(L"Story / Cheat Upgrades: do at your own risk"),
                       MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2) == IDOK;
}

// Health 0's own question (the owner, 2026-12-03): StoryCheck's words as they are, Yes / No with No the default.
// True when the player chose Yes.
static bool StoryHealthZero(HWND owner, const wchar_t *warning) {
    return MessageBoxW(owner, warning, TR(L"Story / Cheat Upgrades: do at your own risk"),
                       MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) == IDYES;
}

// CVillagerState::SetHealth 0x48F820 (health, cause): above 0 it keeps health at most 100 and the cause -1; at 0 it
// stores 0 and the cause (docs/vf1-save-format.md, section 2). The game's old-age death is SetHealth(0, 2).
typedef void (__thiscall *StorySetHealthFn)(void *state, int health, int cause);
static const StorySetHealthFn StorySetHealth = (StorySetHealthFn)0x48F820;
static const int kStoryCauseUnknown = -1;

// ---------------------------------------------------------------- the page
static const int kStoryBoxes[SF_COUNT] = { ID_ST_AGE, ID_ST_HEALTH, ID_ST_HAPPY, ID_ST_ENERGY, ID_ST_FED };

static int StoryValue(int slot, int field) {
    switch (field) {
    case SF_AGE: return *(int *)(Villager(slot) + 0x2A34) / 20;
    case SF_HEALTH: return *Stat(slot, STAT_HEALTH);
    case SF_HAPPY: return *Stat(slot, STAT_HAPPINESS);
    case SF_ENERGY: return *Stat(slot, STAT_ENERGY);
    case SF_FED: return Fed(slot);
    }
    return 0;
}

static StoryWho StoryWhoOf(int slot) {
    StoryWho w;
    w.ageUnits = *(int *)(Villager(slot) + 0x2A34);
    w.career = HasCareer(slot);
    w.partner = slot == FounderSlot() || slot == SpouseSlot();
    w.pregnant = Pregnant(slot);
    w.mortalityCurve = gMortalityOn;
    return w;
}

static int StorySelected(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_ST_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    int who = sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
    return who >= 0 && who < VillagerSlots && VillagerPresent(who) ? who : -1;
}

static void FillStoryList(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_ST_LIST);
    int keep = StorySelected(dlg);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    for (int i = 0; i < VillagerSlots; ++i) {
        if (!VillagerPresent(i)) continue;
        wchar_t line[VF1_NAME_BOX_BYTES + 200];
        swprintf(line, VF1_NAME_BOX_BYTES + 200,
                 WholeNameFormat(TR(L"%.40ls\tAge %d  Health %d  Happy %d  Energy %d  Fed %d")),
                 ListNameW(NameW(VillagerName(i), 0x19)), StoryValue(i, SF_AGE), StoryValue(i, SF_HEALTH),
                 StoryValue(i, SF_HAPPY), StoryValue(i, SF_ENERGY), StoryValue(i, SF_FED));
        int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        SendMessageW(list, LB_SETITEMDATA, row, i);
        if (i == keep) SendMessageW(list, LB_SETCURSEL, row, 0);
    }
}

static void ShowStoryValues(HWND dlg) {
    int who = StorySelected(dlg);
    for (int f = 0; f < SF_COUNT; ++f) {
        if (who < 0) SetDlgItemTextW(dlg, kStoryBoxes[f], L"");
        else SetDlgItemInt(dlg, kStoryBoxes[f], StoryValue(who, f), FALSE);
        EnableWindow(GetDlgItem(dlg, kStoryBoxes[f]), who >= 0);
    }
    EnableWindow(GetDlgItem(dlg, ID_ST_SET), who >= 0);
}

// Set these values: every box is checked first; nothing is written when one is refused or a risk is cancelled.
static void SetStoryValues(HWND dlg) {
    int who = StorySelected(dlg);
    if (who < 0) { Message(dlg, TR_N(L"Pick a family member first.")); return; }
    StoryWho w = StoryWhoOf(who);
    long long value[SF_COUNT];
    bool any = false;
    for (int f = 0; f < SF_COUNT; ++f) {
        wchar_t text[32];
        GetDlgItemTextW(dlg, kStoryBoxes[f], text, 32);
        value[f] = StoryNumber(text);
        if (value[f] == -1) continue;            // blank: kept
        if (value[f] == StoryValue(who, f)) { value[f] = -1; continue; }   // unchanged: nothing to ask about
        const wchar_t *why;
        // not a whole number: refused with the box's range (-1 is outside every range)
        int verdict = StoryCheck(f, value[f] == -2 ? -1 : value[f], w, &why);
        if (verdict == STORY_REFUSE) { Message(dlg, why); return; }
        if (verdict == STORY_RISK && !(f == SF_HEALTH ? StoryHealthZero(dlg, why) : StoryRisk(dlg, why))) return;
        any = true;
    }
    if (!any) { Message(dlg, TR_N(L"Nothing to change: every box holds the value they already have.")); return; }
    wchar_t ask[VF1_NAME_BOX_BYTES + 300];
    swprintf(ask, VF1_NAME_BOX_BYTES + 300, WholeNameFormat(TR(L"Set these values for %.40ls?")),
             NameW(VillagerName(who), 0x19));
    if (!Confirm(dlg, ask)) return;
    LogSnap before = LogSnapOf(who);
    if (value[SF_AGE] >= 0) *(int *)(Villager(who) + 0x2A34) = (int)(value[SF_AGE] * 20);
    if (value[SF_HEALTH] >= 0) StorySetHealth(Stat(who, 0), (int)value[SF_HEALTH], kStoryCauseUnknown);
    if (value[SF_HAPPY] >= 0) *Stat(who, STAT_HAPPINESS) = (int)value[SF_HAPPY];
    if (value[SF_ENERGY] >= 0) *Stat(who, STAT_ENERGY) = (int)value[SF_ENERGY];
    if (value[SF_FED] >= 0) *Stat(who, STAT_HUNGER) = 100 - (int)value[SF_FED];
    LogValues(who, LOG_EN(L"Set exact values"), before);   // the Family History log (a health of 0: the death says so)
    FillStoryList(dlg);
    ShowStoryValues(dlg);
}

// The Story buttons that charge show what they charge now, as the Upgrades menu's (vf1fun.cpp): "Pick an Event
// ($2,000)...", the Prices slider's price, "(free)" with Free and Guaranteed Cheats.
static const wchar_t *StoryDiceText(wchar_t *out, int cap) {
    int price = RollTheDiceCost();
    wchar_t cost[48];
    DuMoney(cost, 48, price);
    if (price) swprintf(out, cap, TR(L"Roll the Dice (%ls)..."), cost);
    else wcscpy_s(out, cap, TR(L"Roll the Dice (free)..."));
    return out;
}
static const wchar_t *StoryReviveText(wchar_t *out, int cap) {
    int price = RevivePrice();
    wchar_t cost[48];
    DuMoney(cost, 48, price);
    if (price) swprintf(out, cap, TR(L"Revive a Family Member (%ls)..."), cost);
    else wcscpy_s(out, cap, TR(L"Revive a Family Member (free)..."));
    return out;
}

static INT_PTR CALLBACK StoryProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_INITDIALOG: {
        HWND menu = (HWND)lp;   // the Upgrades menu: a Story button is greyed out when the menu's own one is
        for (const auto &link : kStoryLinks) {
            bool on = link.menu ? (menu && IsWindowEnabled(GetDlgItem(menu, link.menu))) : ReviveCount != 0;
            EnableWindow(GetDlgItem(dlg, link.id), on);
        }
        {   // what each charges now: the Prices slider's price, "(free)" with Free and Guaranteed Cheats
            wchar_t label[160];
            SetDlgItemTextW(dlg, ID_ST_PICK, PickButtonText(label, 160));
            SetDlgItemTextW(dlg, ID_ST_DICE, StoryDiceText(label, 160));
            SetDlgItemTextW(dlg, ID_ST_REVIVE, StoryReviveText(label, 160));
        }
        UseNameFont(dlg, ID_ST_LIST);
        int stop = 90;
        SendMessageW(GetDlgItem(dlg, ID_ST_LIST), LB_SETTABSTOPS, 1, (LPARAM)&stop);
        FillStoryList(dlg);
        ShowStoryValues(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_ST_LIST && HIWORD(wp) == LBN_SELCHANGE) { ShowStoryValues(dlg); return TRUE; }
        if (HIWORD(wp) != BN_CLICKED) return TRUE;
        for (const auto &link : kStoryLinks)
            if (link.id == id && link.menu) { EndDialog(dlg, link.menu); return TRUE; }
        if (id == ID_ST_REVIVE) {
            if (ReviveCount) ShowRevive(dlg);
            FillStoryList(dlg);
            ShowStoryValues(dlg);
        } else if (id == ID_ST_OWNED) {
            ShowOwnedUpgrades(dlg);
        } else if (id == ID_ST_SET) {
            SetStoryValues(dlg);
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

static Template &StoryTemplate() {
    static Template t;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP, number = ES_LEFT | ES_NUMBER | WS_BORDER | WS_TABSTOP;
    t.Begin(TR_N(L"Story / Cheat Upgrades"), 300, 352);
    t.Item(BUTTON, BS_GROUPBOX, 6, 4, 288, 104, -1, TR_N(L"Story: the patcher's pages for events and family moments"));
    t.Item(BUTTON, push, 14, 18, 134, 16, ID_ST_PICK, TR_N(L"Pick an Event..."));
    t.Item(BUTTON, push, 152, 18, 134, 16, ID_ST_DICE, TR_N(L"Roll the Dice..."));
    t.Item(BUTTON, push, 14, 38, 134, 16, ID_ST_REVIVE, TR_N(L"Revive a Family Member..."));
    t.Item(BUTTON, push, 152, 38, 134, 16, ID_ST_FAMILY, TR_N(L"Family: marriage, babies..."));
    t.Item(BUTTON, push, 14, 58, 134, 16, ID_ST_SERVICES, TR_N(L"Services: Time Warp..."));
    t.Item(BUTTON, push, 152, 58, 134, 16, ID_ST_CHEATS, TR_N(L"Money and food..."));
    t.Item(BUTTON, push, 14, 78, 134, 16, ID_ST_VILLAGERS, TR_N(L"Villager Cheats..."));
    t.Item(BUTTON, push, 152, 78, 134, 16, ID_ST_OWNED, TR_N(L"Owned Upgrades..."));
    t.Item(BUTTON, BS_GROUPBOX, 6, 112, 288, 212, -1,
           TR_N(L"Set exact values for one family member (a blank box keeps the value)"));
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 14, 126, 272, 78, ID_ST_LIST, L"");
    t.Item(STATIC, SS_LEFT, 14, 212, 72, 12, -1, TR_N(L"Age (years):"));
    t.Item(EDIT, number, 88, 210, 54, 14, ID_ST_AGE, L"");
    t.Item(STATIC, SS_LEFT, 150, 212, 76, 12, -1, TR_N(L"Health (0-100):"));
    t.Item(EDIT, number, 228, 210, 54, 14, ID_ST_HEALTH, L"");
    t.Item(STATIC, SS_LEFT, 14, 230, 72, 12, -1, TR_N(L"Happiness (0-100):"));
    t.Item(EDIT, number, 88, 228, 54, 14, ID_ST_HAPPY, L"");
    t.Item(STATIC, SS_LEFT, 150, 230, 76, 12, -1, TR_N(L"Energy (0-100):"));
    t.Item(EDIT, number, 228, 228, 54, 14, ID_ST_ENERGY, L"");
    t.Item(STATIC, SS_LEFT, 14, 248, 72, 12, -1, TR_N(L"Fed (0-99):"));
    t.Item(EDIT, number, 88, 246, 54, 14, ID_ST_FED, L"");
    t.Item(BUTTON, push, 150, 245, 132, 16, ID_ST_SET, TR_N(L"Set these values..."));
    t.Item(STATIC, SS_LEFT, 14, 266, 272, 32, ID_ST_NOTE,
           TR_N(L"Age is 0 to 100,000,000 years. A value the game itself never makes (a grown-up made a child, a "
                L"child made older than 18, an age past the game's oldest) asks first: do this at your own risk."));
    // VV's line under the boxes (VVFP repository's story_custom_ui.inc UI_HEALTH_WARNING), with this game's own rule
    t.Item(STATIC, SS_LEFT, 14, 300, 272, 20, -1,
           TR_N(L"Warning: health 0 is how the game marks a death, so setting it asks Yes / No first. Every value may "
                L"be 0; any other risky value asks first too."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 219, 330, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}

// The Upgrades menu button the player chose here (the menu clicks it), or 0.
static int ShowStory(HWND menu) {
    return (int)DialogBoxIndirectParamW(Module, StoryTemplate().Get(), menu, StoryProc, (LPARAM)menu);
}
