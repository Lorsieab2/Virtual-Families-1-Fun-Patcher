// owned_upgrades.inc -- Story / Cheat Upgrades' "Owned Upgrades..." window. Included by story_page.inc.
//
// The owner (2026-12-03, both Virtual Families patchers): "i want an option to enable and disable anti-spam in the
// game and any other upgrades". One tick box for every one-time upgrade the family can own: ticked = owned. The
// boxes open showing what the family owns now; Apply asks first (Yes / No, No the default), then writes each one the
// game's own way. Turning one on here is free. Each one turned off is asked about on its own (the owner, Q50): "Remove
// X? It is not refunded, and you can buy it again later.", and once its record reads not owned, "X was removed. No
// refund was issued." The ones turned on share one question listing them.
//
// The upgrades and their records:
//   * the 15 Home Improvements (store items 66..80): the byte theGameState + 0x0C + 16 x (item - 64) (0x2C .. 0x10C),
//     the one theStoreScene::Buy (0x449A70) sets at 0x449B77 from the store table's index (0x4F1308 + 20 x row,
//     +0x0C = item - 64). The game draws, rewards and offers each one from that byte alone (the happiness update
//     0x48FF30, the action records' "owned improvement", the events that give one). Buying one also counts toward
//     the trophies (0x413210: Retail therapy 0x2B for each; Fish Tank 0x24, Collection of Paintings 0x26, Swimming
//     Pool 0x27, Pinball Machine 0x28, Radio and MP3 Player 0x29, Outdoor Barbecue Grill 0x2A), so turning one on
//     here counts them too; the everyone-celebrates walk after a purchase is not played;
//   * the Anti-spam Software (store item 47): the byte theGameState + 0x1CC (pages.inc AntiSpamOwned / SetAntiSpam);
//     only while Free and Guaranteed Cheats is on, as the Store Cheats page's Anti-Spam Software Ownership button
//     (pages.inc hides it and refuses it without that cheat, and the manifest says so);
//   * the patcher's Special Upgrades (only while "Add visible mobile version purchases" is on): the Brokerage
//     Account, Food Club, Health Plan, Lucky Rock, Maid, Gardener, Money Doubler and Food Doubler, in Slot N.ini
//     (features.inc VillageState),
//     each turned on or off exactly as the Special Upgrades page buys or removes it (pages.inc).
// Left out: the career rooms (levels 1-3, CTech 0x50C620; the game never lowers a level), the pets (an animal the
// game places in the house, not a record), the repairs A Box of Tools and Parts makes permanent (gs + 0x20C..0x27C:
// a malfunction fixed, not something bought), and the services and consumables (groceries, medicines, Time Warp...).

enum { ID_ST_OWNED = 830 };   // the Story / Cheat Upgrades page's button that opens this window
enum { ID_OU_FIRST = 840, ID_OU_APPLY = 880, ID_OU_NOTE };
enum { OU_HOME, OU_ANTISPAM, OU_SPECIAL };

struct OwnedRow {
    int kind;
    int item;                       // OU_HOME / OU_ANTISPAM: the store item (its name is the game's own)
    const wchar_t *name;            // OU_SPECIAL: the Special Upgrades page's name
    int VillageState::*field;       // OU_SPECIAL: its record in Slot N.ini
};

static const OwnedRow kOwnedRows[] = {
    { OU_HOME, 66, 0, 0 }, { OU_HOME, 67, 0, 0 }, { OU_HOME, 68, 0, 0 }, { OU_HOME, 69, 0, 0 },
    { OU_HOME, 70, 0, 0 }, { OU_HOME, 71, 0, 0 }, { OU_HOME, 72, 0, 0 }, { OU_HOME, 73, 0, 0 },
    { OU_HOME, 74, 0, 0 }, { OU_HOME, 75, 0, 0 }, { OU_HOME, 76, 0, 0 }, { OU_HOME, 77, 0, 0 },
    { OU_HOME, 78, 0, 0 }, { OU_HOME, 79, 0, 0 }, { OU_HOME, 80, 0, 0 },
    { OU_ANTISPAM, 47, 0, 0 },
    { OU_SPECIAL, 0, TR_N(L"Brokerage Account"), &VillageState::brokerage },
    { OU_SPECIAL, 0, TR_N(L"Food Club"), &VillageState::foodClub },
    { OU_SPECIAL, 0, TR_N(L"Health Plan"), &VillageState::healthPlan },
    { OU_SPECIAL, 0, TR_N(L"Lucky Rock"), &VillageState::luckyRock },
    { OU_SPECIAL, 0, TR_N(L"Maid"), &VillageState::maid },
    { OU_SPECIAL, 0, TR_N(L"Gardener"), &VillageState::gardener },
    { OU_SPECIAL, 0, TR_N(L"Money Doubler"), &VillageState::moneyDoubler },
    { OU_SPECIAL, 0, TR_N(L"Food Doubler"), &VillageState::foodDoubler },
};
static const int kOwnedCount = (int)(sizeof kOwnedRows / sizeof kOwnedRows[0]);
static const int kOwnedHomeFirst = 66, kOwnedHomeLast = 80, kOwnedAntiSpamItem = 47, kOwnedToolsItem = 69;

// The byte that says a Home Improvement is owned (theStoreScene::Buy's index: item - 64).
static int OwnedHomeOffset(int item) { return 0x0C + 16 * (item - 64); }

// ---------------------------------------------------------------- the records (pure: the tests run them)
// Whether row r is in the window: the Special Upgrades only while their page is on, the Anti-spam Software only
// while Free and Guaranteed Cheats is on. A row not shown is never read into Apply's question or written.
static bool OwnedRowShown(const OwnedRow &r, bool specials, bool freeCheats) {
    if (r.kind == OU_SPECIAL) return specials;
    if (r.kind == OU_ANTISPAM) return freeCheats;
    return true;
}


// Whether the family owns row r now. `gs` is theGameState.
static bool OwnedRead(const OwnedRow &r, const unsigned char *gs) {
    switch (r.kind) {
    case OU_HOME: return gs[OwnedHomeOffset(r.item)] != 0;
    case OU_ANTISPAM: return gs[0x1CC] != 0;
    }
    if (r.field == &VillageState::brokerage) return BankRate() > 10;   // as the Special Upgrades page reads it
    return gVillage.*r.field != 0;
}

// Writes row r's own record: owned (on) or not. The Brokerage Account is bought as the Special Upgrades page buys it
// (BuyBrokerage: +2% a purchase, at most 11%, owned above 10%) as often as it takes to own it (at most 6 times, from
// 1%), and removed as that page removes it (the rate drops to 1%).
static void OwnedWrite(const OwnedRow &r, unsigned char *gs, bool on) {
    switch (r.kind) {
    case OU_HOME: gs[OwnedHomeOffset(r.item)] = on ? 1 : 0; return;
    case OU_ANTISPAM: gs[0x1CC] = on ? 1 : 0; return;
    }
    if (r.field == &VillageState::brokerage) {
        if (on) {
            for (int i = 0; i < 6 && BankRate() <= 10; ++i) BuyBrokerage();
        } else if (BankRate() > 10) {
            BuyBrokerage();
        }
        return;
    }
    gVillage.*r.field = on ? 1 : 0;
}

// The trophy theStoreScene::Buy counts for a Home Improvement besides Retail therapy (0x2B), or 0.
static int OwnedHomeTrophy(int item) {
    switch (item) {
    case 71: return 0x24;   // Fish Tank
    case 67: return 0x26;   // Collection of Paintings
    case 77: return 0x27;   // Swimming Pool
    case 75: return 0x28;   // Pinball Machine
    case 74: return 0x29;   // Radio and MP3 Player
    case 79: return 0x2A;   // Outdoor Barbecue Grill
    }
    return 0;
}

// What the game (or the Special Upgrades page) does besides the record when it is bought; r == 0 once after every
// change (the Lucky Rock's code bytes and the bank's rate). The tests point gOwnedEffect at their own recorder.
static void OwnedGameEffect(const OwnedRow *r, bool on) {
    if (!r) { ApplyVillageEffects(); return; }
    if (!on) return;
    if (r->kind == OU_HOME) {
        IncrementProgress(Achievements, 0x2B, 1);
        if (int trophy = OwnedHomeTrophy(r->item)) IncrementProgress(Achievements, trophy, 1);
    } else if (r->field == &VillageState::foodClub) {
        FoodClubJoin();                                   // today's delivery, and the next one in a day
    } else if (r->field == &VillageState::maid) {
        HireHelper(&gVillage.maidNext);                   // the first visit in a game hour
    } else if (r->field == &VillageState::gardener) {
        HireHelper(&gVillage.gardenerNext);
    }
}
static void (*gOwnedEffect)(const OwnedRow *r, bool on) = OwnedGameEffect;

// ---------------------------------------------------------------- the question
static void OwnedAppend(wchar_t *out, int cap, const wchar_t *text) { wcscat_s(out, cap, text); }

// The row's name as the window shows it.
static const wchar_t *OwnedName(const OwnedRow &r, wchar_t *out, int cap) {
    if (r.kind == OU_SPECIAL) { wcscpy_s(out, cap, Tr(r.name)); return out; }
    const char *name = GetString(StringsGet(), Item(r.item)->shortDesc);
    wcscpy_s(out, cap, name ? GameTextW(name, 120) : L"?");
    return out;
}

// The row's name in English, for the Family History log (the game's own English name of an item).
static const wchar_t *OwnedEnglishName(const OwnedRow &r) {
    if (r.kind == OU_SPECIAL) return r.name;
    const char *name = GameEnglish(Item(r.item)->shortDesc);
    if (!name) name = GetString(StringsGet(), Item(r.item)->shortDesc);
    return name ? GameTextW(name, 120) : LOG_EN(L"?");
}

// What cannot be fully undone among the changes, under their question.
static void OwnedNotes(wchar_t *out, int cap, bool homeOn, bool toolsOff, bool brokerage, bool foodOn) {
    if (homeOn || toolsOff || brokerage || foodOn) {
        OwnedAppend(out, cap, L"\n\n");
        OwnedAppend(out, cap, TR(L"Not fully undone by turning it back:"));
    }
    if (brokerage) {
        OwnedAppend(out, cap, L"\n    ");
        OwnedAppend(out, cap, TR(L"Brokerage Account: each purchase adds 2% to the bank's interest rate, at most 11%, "
                                 L"and it counts as owned above 10%. Turning it on buys it as often as that takes; "
                                 L"turning it off drops the rate to 1%, not back to what it was."));
    }
    if (foodOn) {
        OwnedAppend(out, cap, L"\n    ");
        OwnedAppend(out, cap, TR(L"Food Club: turning it on brings a delivery at once (500 food and all four food "
                                 L"groups), which stays if it is turned off again."));
    }
    if (homeOn) {
        OwnedAppend(out, cap, L"\n    ");
        OwnedAppend(out, cap, TR(L"Home Improvements: one turned on counts toward the trophies, as buying it in the "
                                 L"store does, and the count stays if it is turned off again."));
    }
    if (toolsOff) {
        OwnedAppend(out, cap, L"\n    ");
        OwnedAppend(out, cap, TR(L"A Box of Tools and Parts: the repairs it already made permanent stay permanent."));
    }
}

// The Yes / No question for the upgrades turned on: every one, then what cannot be fully undone among them. `names`
// holds each row's name.
static void OwnedQuestion(wchar_t *out, int cap, const bool *want, const bool *have, const bool *shown,
                          const wchar_t (*names)[128]) {
    out[0] = 0;
    OwnedAppend(out, cap, TR(L"Change the upgrades your family owns?"));
    OwnedAppend(out, cap, L"\n\n");
    OwnedAppend(out, cap, TR(L"Turn on (free):"));
    bool homeOn = false, brokerage = false, foodOn = false;
    for (int i = 0; i < kOwnedCount; ++i) {
        if (!shown[i] || have[i] || !want[i]) continue;
        OwnedAppend(out, cap, L"\n    ");
        OwnedAppend(out, cap, names[i]);
        const OwnedRow &r = kOwnedRows[i];
        if (r.kind == OU_HOME) homeOn = true;
        if (r.kind == OU_SPECIAL && r.field == &VillageState::brokerage) brokerage = true;
        if (r.kind == OU_SPECIAL && r.field == &VillageState::foodClub) foodOn = true;
    }
    OwnedNotes(out, cap, homeOn, false, brokerage, foodOn);
    OwnedAppend(out, cap, L"\n\n");
    OwnedAppend(out, cap, TR(L"Yes changes them now. No changes nothing."));
}

// The Yes / No question for row i turned off (the owner, Q50), `name` as the window shows it; its note under it.
static void OwnedRemoveQuestion(wchar_t *out, int cap, int i, const wchar_t *name) {
    const OwnedRow &r = kOwnedRows[i];
    swprintf(out, cap, TR(L"Remove %s? It is not refunded, and you can buy it again later."), name);
    OwnedNotes(out, cap, false, r.kind == OU_HOME && r.item == kOwnedToolsItem,
               r.kind == OU_SPECIAL && r.field == &VillageState::brokerage, false);
}

// The result once row i's removal reads as done.
static void OwnedTellBox(HWND owner, const wchar_t *text) { Message(owner, text); }
static void (*gOwnedTell)(HWND owner, const wchar_t *text) = OwnedTellBox;   // the tests point it at their recorder

static int OwnedAskBox(HWND owner, const wchar_t *text) {
    return MessageBoxW(owner, text, TR(L"Owned Upgrades"), MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2);
}

// Writes row i (owned: on) with the game's own effect, and its line in the Family History log.
static void OwnedChange(unsigned char *gs, int i, bool on, wchar_t *log, int cap) {
    OwnedWrite(kOwnedRows[i], gs, on);
    gOwnedEffect(&kOwnedRows[i], on);
    if (LogOn()) {
        wchar_t line[200];
        swprintf(line, 200, on ? LOG_EN(L"Turned on: %ls\n") : LOG_EN(L"Turned off: %ls\n"),
                 OwnedEnglishName(kOwnedRows[i]));
        wcscat_s(log, cap, line);
    }
}

// Apply: nothing is written unless the player answers Yes. Each upgrade turned off first, one question each, and once
// its record reads not owned, its result; then one question for those turned on. True when something was written.
static bool OwnedApply(HWND dlg, unsigned char *gs, const bool *want, const bool *shown,
                       const wchar_t (*names)[128], int (*ask)(HWND, const wchar_t *)) {
    bool have[kOwnedCount];
    bool any = false, anyOn = false;
    for (int i = 0; i < kOwnedCount; ++i) {
        have[i] = OwnedRead(kOwnedRows[i], gs);
        if (shown[i] && want[i] != have[i]) any = true;
        if (shown[i] && want[i] && !have[i]) anyOn = true;
    }
    if (!any) { Message(dlg, TR_N(L"Nothing to change: every box already shows what your family owns.")); return false; }
    static wchar_t text[8192];
    static wchar_t log[4096];          // the Family History log's lines: each upgrade turned on or off, in English
    log[0] = 0;
    bool wrote = false;
    for (int i = 0; i < kOwnedCount; ++i) {
        if (!shown[i] || !have[i] || want[i]) continue;
        OwnedRemoveQuestion(text, 8192, i, names[i]);
        if (ask(dlg, text) != IDYES) continue;
        OwnedChange(gs, i, false, log, 4096);
        wrote = true;
        if (!OwnedRead(kOwnedRows[i], gs)) {
            swprintf(text, 8192, TR(L"%s was removed. No refund was issued."), names[i]);
            gOwnedTell(dlg, text);
        }
    }
    if (anyOn) {
        OwnedQuestion(text, 8192, want, have, shown, names);
        if (ask(dlg, text) == IDYES) {
            for (int i = 0; i < kOwnedCount; ++i) {
                if (!shown[i] || have[i] || !want[i]) continue;
                OwnedChange(gs, i, true, log, 4096);
                wrote = true;
            }
        }
    }
    if (!wrote) return false;
    gOwnedEffect(0, true);
    LogCheat(-1, LOG_EN(L"Owned Upgrades"), log);
    return true;
}

// ---------------------------------------------------------------- the window
static bool gOwnedShown[kOwnedCount];
static wchar_t gOwnedNames[kOwnedCount][128];

static void OwnedShowTicks(HWND dlg) {
    const unsigned char *gs = (const unsigned char *)GameStateGet();
    for (int i = 0; i < kOwnedCount; ++i)
        CheckDlgButton(dlg, ID_OU_FIRST + i, gOwnedShown[i] && OwnedRead(kOwnedRows[i], gs) ? BST_CHECKED : BST_UNCHECKED);
}

static INT_PTR CALLBACK OwnedProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        bool specials = SettingOn(L"SpecialUpgrades", true);
        for (int i = 0; i < kOwnedCount; ++i) {
            gOwnedShown[i] = OwnedRowShown(kOwnedRows[i], specials, gFreeCheats);
            OwnedName(kOwnedRows[i], gOwnedNames[i], 128);
            SetDlgItemTextW(dlg, ID_OU_FIRST + i, gOwnedNames[i]);
            ShowWindow(GetDlgItem(dlg, ID_OU_FIRST + i), gOwnedShown[i] ? SW_SHOW : SW_HIDE);
        }
        OwnedShowTicks(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND:
        if (HIWORD(wp) != BN_CLICKED) return TRUE;
        if (LOWORD(wp) == ID_OU_APPLY) {
            bool want[kOwnedCount];
            for (int i = 0; i < kOwnedCount; ++i) want[i] = IsDlgButtonChecked(dlg, ID_OU_FIRST + i) == BST_CHECKED;
            OwnedApply(dlg, (unsigned char *)GameStateGet(), want, gOwnedShown, gOwnedNames, OwnedAskBox);
            OwnedShowTicks(dlg);                          // what the family owns now
        } else if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static Template &OwnedUpgradesTemplate() {
    static Template t;
    const DWORD check = BS_AUTOCHECKBOX | WS_TABSTOP;
    t.Begin(TR_N(L"Owned Upgrades"), 300, 264);
    t.Item(BUTTON, BS_GROUPBOX, 6, 4, 288, 112, -1, TR_N(L"Home Improvements"));
    for (int i = 0; i < 15; ++i)
        t.Item(BUTTON, check, i < 8 ? 14 : 152, 18 + 12 * (i % 8), 134, 10, ID_OU_FIRST + i, L"");
    t.Item(BUTTON, BS_GROUPBOX, 6, 120, 288, 76, -1, TR_N(L"Store and Special Upgrades"));
    for (int i = 15; i < kOwnedCount; ++i) {   // 9 rows: 5, then 4
        int k = i - 15;
        t.Item(BUTTON, check, k < 5 ? 14 : 152, 134 + 12 * (k % 5), 134, 10, ID_OU_FIRST + i, L"");
    }
    t.Item(STATIC, SS_LEFT, 8, 202, 284, 34, ID_OU_NOTE,
           TR_N(L"Ticked means your family owns it. Apply asks first, listing every change; turning one on here is "
                L"free. An upgrade bought more than once (a career room's level) is not listed."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 140, 242, 75, 16, ID_OU_APPLY, TR_N(L"Apply..."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 219, 242, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}

static void ShowOwnedUpgrades(HWND owner) {
    DialogBoxIndirectParamW(Module, OwnedUpgradesTemplate().Get(), owner, OwnedProc, 0);
}
