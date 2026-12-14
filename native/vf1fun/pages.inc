// pages.inc -- the Upgrades menu's newer pages; included after features.inc.

static int GenerationNumber() { return *(int *)0x5AB908; }     // CFamilyTree+0, starts at 1
// The Upgrades menu's "Oldest Villager" (and the longevity achievements) use the game's own record
// (CGameStats+0x20, years, saved with the village) unless it is obviously cheated: an age no family
// reaches (over 150 years, the longest the mortality curves leave anyone alive) is ignored, and the oldest
// villager in the house now stands in for it. The Family Tree stores no ages, so it cannot supply one.
// "Generation" is the Family Tree's own count (CFamilyTree+0, starting at 1).
static const int kBelievableOldestYears = 150;
static int OldestEverAge() {
    int recorded = *(int *)0x50C580;
    if (recorded <= kBelievableOldestYears) return recorded;
    int oldest = 0;
    for (int i = 0; i < 30; ++i) {
        unsigned char *v = (unsigned char *)0x5B8898 + 0x14640 + i * 0x145FC;
        if (!v[0x13574]) continue;
        int years = *(int *)(v + 0x2A34) / 20;
        if (years <= kBelievableOldestYears && years > oldest) oldest = years;
    }
    return oldest;
}

// ---- Store, achievement and collection cheats (VF2 wording)
enum { ID_SC_STATUS = 500, ID_SC_X2, ID_SC_X5, ID_SC_X100, ID_SC_RESET_PRICES,
       ID_SC_ACH_ALL, ID_SC_ACH_RESET, ID_SC_COL_ALL, ID_SC_COL_RESET, ID_SC_ANTISPAM };
static bool AntiSpamOwned();
static void SetAntiSpam(bool on);

static void RefreshStoreCheats(HWND dlg) {
    wchar_t s[96];
    if (gVillage.priceMultiplier == 1)
        swprintf(s, 96, TR(L"Store prices: original"));
    else
        swprintf(s, 96, TR(L"Store prices: %dx"), gVillage.priceMultiplier);
    wcscat_s(s, 96, AntiSpamOwned() ? L"     Anti-spam: installed" : L"     Anti-spam: not installed");
    SetDlgItemTextW(dlg, ID_SC_STATUS, s);
}

static INT_PTR CALLBACK StoreCheatsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG:
        HideWithoutFreeCheats(dlg, ID_SC_ANTISPAM);
        RefreshStoreCheats(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND: {
        int pricesBefore = gVillage.priceMultiplier;
        bool spamBefore = AntiSpamOwned();
        const wchar_t *done = 0;          // the Family History log's line for a done achievement or collection cheat
        switch (LOWORD(wp)) {
        // VF2: buying the price mode you already have takes it away again.
        case ID_SC_X2: gVillage.priceMultiplier = gVillage.priceMultiplier == 2 ? 1 : 2; break;
        case ID_SC_X5: gVillage.priceMultiplier = gVillage.priceMultiplier == 5 ? 1 : 5; break;
        case ID_SC_X100: gVillage.priceMultiplier = gVillage.priceMultiplier == 100 ? 1 : 100; break;
        case ID_SC_RESET_PRICES: gVillage.priceMultiplier = 1; break;
        // VF2's "Anti-Spam Software Ownership" cheat (item 0x158): free; buying it again switches it back.
        // Free: it needs Free and Guaranteed Cheats.
        case ID_SC_ANTISPAM: if (!FreeCheatsRefused(dlg)) SetAntiSpam(!AntiSpamOwned()); break;
        case ID_SC_ACH_ALL:
            if (Confirm(dlg, TR_N(L"Complete every achievement? Reset Achievements is the only way back."))) {
                CompleteAllAchievements();
                done = LOG_EN(L"Achievements: every achievement completed\n");
                Message(dlg, TR_N(L"Every achievement is complete."));
            }
            break;
        case ID_SC_ACH_RESET:
            if (MessageBoxW(dlg, TR(L"Reset all goals and progress?"), TR(L"Reset Achievements"), MB_YESNO | MB_ICONQUESTION) == IDYES) {
                ResetAllAchievements(Achievements);
                done = LOG_EN(L"Achievements: every goal and its progress reset\n");
            }
            break;
        case ID_SC_COL_ALL:
            if (Confirm(dlg, TR_N(L"Complete every collection?"))) {
                CompleteCollections();
                done = LOG_EN(L"Collections: every collection completed\n");
                Message(dlg, TR_N(L"Every collection is complete."));
            }
            break;
        case ID_SC_COL_RESET:
            if (MessageBoxW(dlg, TR(L"Remove every collected item and reset collection progress?"), TR(L"Reset all collections"), MB_YESNO | MB_ICONQUESTION) == IDYES) {
                ResetCollections();
                done = LOG_EN(L"Collections: every collected item removed and the progress reset\n");
            }
            break;
        case IDOK: case IDCANCEL: EndDialog(dlg, 0); return TRUE;
        }
        if (LogOn()) {
            wchar_t lines[300];
            lines[0] = 0;
            LogChangeLine(lines, 300, LOG_EN(L"Store prices: %lldx -> %lldx\n"), pricesBefore, gVillage.priceMultiplier);
            if (spamBefore != AntiSpamOwned())
                wcscat_s(lines, 300, spamBefore ? LOG_EN(L"Anti-spam: installed -> not installed\n")
                                                : LOG_EN(L"Anti-spam: not installed -> installed\n"));
            if (done) wcscat_s(lines, 300, done);
            LogCheat(-1, LOG_EN(L"Store, Achievement and Collection Cheats"), lines);
        }
        RefreshStoreCheats(dlg);
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &StoreCheatsTemplate() {
    static Template t;
    t.Begin(TR_N(L"Store, Achievement and Collection Cheats"), 250, 194);
    t.Item(STATIC, SS_LEFT, 10, 8, 230, 12, ID_SC_STATUS, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 24, 55, 16, ID_SC_X2, TR_N(L"2x Prices"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 69, 24, 55, 16, ID_SC_X5, TR_N(L"5x Prices"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 128, 24, 55, 16, ID_SC_X100, TR_N(L"100x Prices"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 187, 24, 53, 16, ID_SC_RESET_PRICES, TR_N(L"Reset"));
    t.Item(STATIC, SS_LEFT, 10, 50, 230, 12, -1, TR_N(L"Achievements"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 64, 112, 16, ID_SC_ACH_ALL, TR_N(L"Complete all Achievements"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 128, 64, 112, 16, ID_SC_ACH_RESET, TR_N(L"Reset Achievements"));
    t.Item(STATIC, SS_LEFT, 10, 90, 230, 12, -1, TR_N(L"Collections"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 104, 112, 16, ID_SC_COL_ALL, TR_N(L"Complete all collections"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 128, 104, 112, 16, ID_SC_COL_RESET, TR_N(L"Reset all collections"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 130, 230, 16, ID_SC_ANTISPAM, TR_N(L"Anti-Spam Software Ownership (install / uninstall)"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 165, 170, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowStoreCheats(HWND owner) {
    DialogBoxIndirectParamW(Module, StoreCheatsTemplate().Get(), owner, StoreCheatsProc, 0);
}

// ---- House and yard
enum { ID_HY_TRASH = 520, ID_HY_CLEAN, ID_HY_WEEDS, ID_HY_GARDEN, ID_HY_BREAK, ID_HY_FIX };

// The eight props the game's random malfunction picks from (theMainScene
// UpdateScene 0x444ECD): 0x16 power failure, 0x19/0x1A/0x1B/0x1C/0x1E leaks
// and clogs, 0x1F/0x20 fires. CEnvironment (0x8752F0): SetProp 0x4938C0,
// ClearProp 0x493CF0, active byte at +4+8*prop. The game's own events and
// repairs call these two functions the same way.
typedef void (__thiscall *PropFn)(void *environment, int prop);
static const int kMalfunctionProps[] = { 0x16, 0x19, 0x1A, 0x1B, 0x1C, 0x1E, 0x1F, 0x20 };
static bool PropActive(int prop) { return *(unsigned char *)(0x8752F4 + 8 * prop) != 0; }
static int SetAllMalfunctions(bool on) {
    int changed = 0;
    for (int prop : kMalfunctionProps) {
        if (PropActive(prop) == on) continue;
        ((PropFn)(on ? 0x4938C0 : 0x493CF0))((void *)0x8752F0, prop);
        ++changed;
    }
    return changed;
}

static INT_PTR CALLBACK HouseProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: scroll_both_attach(dlg); return TRUE;
    case WM_COMMAND: {
        wchar_t s[96], log[160];      // log: the Family History log's line (English), when something was done
        log[0] = 0;
        int n;
        switch (LOWORD(wp)) {
        case ID_HY_TRASH:
            n = FillHouseWithTrash();
            swprintf(s, 96, TR(L"Spawned %d pieces of mess."), n);
            if (n) swprintf(log, 160, LOG_EN(L"House: %d pieces of mess spawned\n"), n);
            Message(dlg, s);
            break;
        case ID_HY_CLEAN: CleanHouse(); wcscpy_s(log, 160, LOG_EN(L"House: cleaned\n")); Message(dlg, TR_N(L"The house is clean.")); break;
        case ID_HY_WEEDS:
            n = FillYardWithWeeds();
            swprintf(s, 96, TR(L"Spawned %d weeds."), n);
            if (n) swprintf(log, 160, LOG_EN(L"Yard: %d weeds spawned\n"), n);
            Message(dlg, s);
            break;
        case ID_HY_GARDEN: CleanGarden(); wcscpy_s(log, 160, LOG_EN(L"Garden: weeded\n")); Message(dlg, TR_N(L"The garden is weeded.")); break;
        case ID_HY_BREAK:
            n = SetAllMalfunctions(true);  // some may already have been active
            swprintf(s, 96, TR(L"All %d house malfunctions are now active."), (int)(sizeof kMalfunctionProps / sizeof kMalfunctionProps[0]));
            if (n) swprintf(log, 160, LOG_EN(L"House malfunctions: %d started (all are active)\n"), n);
            Message(dlg, s);
            break;
        case ID_HY_FIX:
            n = SetAllMalfunctions(false);
            swprintf(s, 96, TR(L"Fixed %d malfunctions."), n);
            if (n) swprintf(log, 160, LOG_EN(L"House malfunctions: %d fixed\n"), n);
            Message(dlg, s);
            break;
        case IDOK: case IDCANCEL: EndDialog(dlg, 0); break;
        }
        LogCheat(-1, LOG_EN(L"House and Yard"), log);
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &HouseTemplate() {
    static Template t;
    t.Begin(TR_N(L"House and Yard"), 250, 172);
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 10, 230, 16, ID_HY_TRASH, TR_N(L"Fill available house slots with trash (5 smudges, 5 socks, 5 wrappers)"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 30, 230, 16, ID_HY_CLEAN, TR_N(L"Clean House"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 54, 230, 16, ID_HY_WEEDS, TR_N(L"Fill available yard slots with weeds (15)"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 74, 230, 16, ID_HY_GARDEN, TR_N(L"Clean Garden"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 98, 230, 16, ID_HY_BREAK, TR_N(L"Trigger all house malfunctions (leaks, clogs, fires, power failure)"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 118, 230, 16, ID_HY_FIX, TR_N(L"Fix all house malfunctions"));
    t.Item(STATIC, SS_LEFT, 10, 140, 150, 24, -1, TR_N(L"There are 30 mess slots in all, shared by the house and yard."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 165, 148, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowHouse(HWND owner) { DialogBoxIndirectParamW(Module, HouseTemplate().Get(), owner, HouseProc, 0); }

// ---- Special Upgrades (VF2's mobile purchases, plus the Maid and Gardener)
// Anti-spam Software (item 47, $125): the game's own record of owning it is the byte at
// theGameState+0x1CC (set when the software is dropped on a computer, 0x442DA5; the spam
// events test it, 0x417C35), and the game saves it.
static bool AntiSpamOwned() { return ((unsigned char *)GameStateGet())[0x1CC] != 0; }
static void SetAntiSpam(bool on) { ((unsigned char *)GameStateGet())[0x1CC] = on ? 1 : 0; }

struct Purchase {
    int id; const wchar_t *name; int price;
    int VillageState::*owned;
    const wchar_t *what;
};
static int BankRate() { return gVillage.bankRate ? gVillage.bankRate : SliderInterestBase(); }
// VF2ApplyVisibleSpecialUpgrade 0x117: the Brokerage Account is "owned" while the rate is above 10%.
static bool PurchaseOwned(const Purchase &p) {
    if (p.owned == &VillageState::brokerage) return BankRate() > 10;
    return gVillage.*p.owned != 0;
}
// VF2's Brokerage Account: buying adds 2 points (at most 11%); buying it while owned sets the rate to 1%.
static void BuyBrokerage() {
    int rate = BankRate();
    gVillage.bankRate = rate > 10 ? 1 : (rate + 2 > 11 ? 11 : rate + 2);
    gVillage.brokerage = gVillage.bankRate > 10;
}
// Its price times the Prices slider (sliders.inc): the list, the question and the charge all read this.
static int PurchasePrice(const Purchase &p) { return SliderPrice(p.price); }
// The Money and Food Doublers: VV's Tech and Food Point Doublers (the Virtual Villagers patcher's Tech screen rows 3 and
// 4, 500,000 tech points; the owner, 2026-12-13: $500,000 here). VV's picture (104, 105) and, while owned, its green
// checkmark (109) beside the Buy button when one is picked in the list; owned, the button reads Remove and removes it
// at once, unpaid and with no question, as VV's Tech menu does ("<row> was removed. No refund was issued.").
static void DuSetIcon(HWND dlg, int id, int resource);   // details_upgrades.inc: VV's picture into an SS_ICON
static bool PurchaseIsDoubler(const Purchase &p) {
    return p.owned == &VillageState::moneyDoubler || p.owned == &VillageState::foodDoubler;
}
enum { ID_SU_LIST = 540, ID_SU_BUY, ID_SU_DESC, ID_SU_ICON, ID_SU_CHECK };
enum { SU_ICON_MONEY = 104, SU_ICON_FOOD = 105, SU_ICON_CHECK = 109 };
static const Purchase kPurchases[] = {
    { 0, TR_N(L"Brokerage Account"), 10000, &VillageState::brokerage, TR_N(L"Upgrade your broker: a permanent 2% boost to your family's banking interest rate, up to 11%. Buy again to remove it: the rate then drops to 1%, as in the Virtual Families 2 patcher.") },
    { 1, TR_N(L"Food Club"), 10000, &VillageState::foodClub, TR_N(L"It's a CSA (Community Sources Agriculture) subscription! Bags of organic, local groceries containing all 4 food groups, delivered each day (helps prevent accidental starvation). Plus a permanent 50% discount on all food! Buy again to remove it.") },
    { 2, TR_N(L"Health Plan"), 10000, &VillageState::healthPlan, TR_N(L"A permanent 75% discount on all health care and medicines. Buy again to remove it.") },
    { 3, TR_N(L"Lucky Rock"), 77777, &VillageState::luckyRock, TR_N(L"This lucky rock increases the rate and rarity of random collectibles that appear in the yard. Buy again to remove it.") },
    { 4, TR_N(L"Maid"), 1000, &VillageState::maid, TR_N(L"No more stray wrappers and socks, ever! A maid comes every game hour during the day. Buy again to let her go.") },
    { 5, TR_N(L"Gardener"), 1000, &VillageState::gardener, TR_N(L"Had enough of pulling weeds? A gardener comes every game hour during the day. Buy again to let him go.") },
    { 6, TR_N(L"Money Doubler"), 500000, &VillageState::moneyDoubler, TR_N(L"Doubles every salary payment and the pay for each job done, as the Virtual Villagers patcher's Tech Point Doubler. Purchases, cheats and events are never doubled. Remove it at any time; it is not refunded.") },
    { 7, TR_N(L"Food Doubler"), 500000, &VillageState::foodDoubler, TR_N(L"Doubles the food of every grocery bag put in the kitchen and of the School Fund-raiser, as the Virtual Villagers patcher's Food Point Doubler. Cheats and the Food Club are never doubled. Remove it at any time; it is not refunded.") },
};

// The row picked: its words, and for a Doubler VV's picture, the checkmark while owned and Remove on the button.
static void ShowPurchaseRow(HWND dlg, int sel) {
    const Purchase &p = kPurchases[sel];
    SetDlgItemTextW(dlg, ID_SU_DESC, Tr(p.what));
    bool doubler = PurchaseIsDoubler(p), owned = doubler && PurchaseOwned(p);
    if (doubler) {
        DuSetIcon(dlg, ID_SU_ICON, p.owned == &VillageState::moneyDoubler ? SU_ICON_MONEY : SU_ICON_FOOD);
        DuSetIcon(dlg, ID_SU_CHECK, SU_ICON_CHECK);
    }
    ShowWindow(GetDlgItem(dlg, ID_SU_ICON), doubler ? SW_SHOW : SW_HIDE);
    ShowWindow(GetDlgItem(dlg, ID_SU_CHECK), owned ? SW_SHOW : SW_HIDE);
    SetDlgItemTextW(dlg, ID_SU_BUY, owned ? TR(L"Remove") : TR(L"Buy"));
}

static void FillPurchases(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_SU_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    for (const Purchase &p : kPurchases) {
        wchar_t line[96];
        swprintf(line, 96, L"%s\t$%d%s", Tr(p.name), PurchasePrice(p), PurchaseOwned(p) ? TR(L"  (owned)") : L"");
        SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
    }
    SendMessageW(list, LB_SETCURSEL, sel < 0 ? 0 : sel, 0);
    sel = sel < 0 ? 0 : sel;
    ShowPurchaseRow(dlg, sel);
}

// The Family History log: a Special Upgrade bought (its price, the money) or removed; the Brokerage Account's rate.
static void LogPurchase(const Purchase &p, bool bought, long long moneyBefore, int rateBefore) {
    if (!LogOn()) return;
    wchar_t lines[400];
    if (bought) swprintf(lines, 400, LOG_EN(L"Bought: %ls for $%d\n"), p.name, PurchasePrice(p));
    else swprintf(lines, 400, LOG_EN(L"Removed: %ls\n"), p.name);
    if (bought) LogChangeLine(lines, 400, LOG_EN(L"Money: $%lld -> $%lld\n"), moneyBefore, (long long)CurrentMoney());
    if (p.owned == &VillageState::brokerage)
        LogChangeLine(lines, 400, LOG_EN(L"Bank interest rate: %lld%% -> %lld%%\n"), rateBefore, BankRate());
    if (PurchaseIsDoubler(p)) {   // VV's "Village changed" line: "<row>: off -> on"
        wchar_t line[96];
        swprintf(line, 96, LOG_EN(L"%ls: %ls -> %ls\n"), p.name, bought ? LOG_EN(L"off") : LOG_EN(L"on"),
                 bought ? LOG_EN(L"on") : LOG_EN(L"off"));
        wcscat_s(lines, 400, line);
    }
    LogCheat(-1, LOG_EN(L"Special Upgrades"), lines);
}

static INT_PTR CALLBACK PurchasesProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        int stop = 120;
        SendMessageW(GetDlgItem(dlg, ID_SU_LIST), LB_SETTABSTOPS, 1, (LPARAM)&stop);
        FillPurchases(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        HWND list = GetDlgItem(dlg, ID_SU_LIST);
        int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
        if (LOWORD(wp) == ID_SU_LIST && HIWORD(wp) == LBN_SELCHANGE && sel >= 0) {
            ShowPurchaseRow(dlg, sel);
        } else if (LOWORD(wp) == ID_SU_BUY && sel >= 0) {
            const Purchase &p = kPurchases[sel];
            wchar_t text[300];
            if (PurchaseIsDoubler(p) && PurchaseOwned(p)) {
                // VV's Tech menu: an owned Doubler's Remove, at once, no question and no refund.
                gVillage.*p.owned = 0;
                LogPurchase(p, false, 0, BankRate());
                swprintf(text, 300, TR(L"%ls was removed. No refund was issued."), Tr(p.name));
                MessageTitled(dlg, text, TR_N(L"Special Upgrades"));
            } else if (PurchaseOwned(p)) {
                // As in the Virtual Families 2 patcher: buying an upgrade again removes it (no refund).
                swprintf(text, 300, TR(L"Remove %s? It is not refunded, and you can buy it again later."), Tr(p.name));
                if (Confirm(dlg, text)) {
                    int rate = BankRate();
                    if (p.owned == &VillageState::brokerage) BuyBrokerage();
                    else gVillage.*p.owned = 0;
                    LogPurchase(p, false, 0, rate);
                    swprintf(text, 300, TR(L"%s removed."), Tr(p.name));
                    Message(dlg, text);
                }
            } else {
                // VV's one question for every purchase, then the money, then "X completed." (the Villager Upgrades
                // window's words); a cancel and too little money are written to the Family History log.
                const wchar_t *title = TR_N(L"Special Upgrades");
                wchar_t cost[48];
                DuMoney(cost, 48, PurchasePrice(p));
                BuyQuestionText(text, 300, Tr(p.name), cost);
                bool ok = AskOkCancel(dlg, text, title);
                if (!ok) {
                    LogPurchase(PURCHASE_CANCELLED, LOG_EN(p.name), 0, PurchasePrice(p),
                                LOG_EN(L"Cancel on the price question"));
                } else if (CurrentMoney() < PurchasePrice(p)) {
                    MessageTitled(dlg, TR_N(L"Not enough money."), title);
                    swprintf(text, 300, LOG_EN(L"not enough money ($%.0f)"), CurrentMoney());
                    LogPurchase(PURCHASE_REFUSED, LOG_EN(p.name), 0, PurchasePrice(p), text);
                    ok = false;
                }
                if (ok) {
                    int rate = BankRate();
                    long long moneyBefore = (long long)CurrentMoney();
                    MoneyAdjust(Money, (float)-PurchasePrice(p), false);
                    swprintf(text, 300, TR(L"%ls completed."), Tr(p.name));
                    // VF2's purchase popups.
                    if (p.owned == &VillageState::brokerage) BuyBrokerage();
                    else if (p.owned == &VillageState::foodClub) {
                        FoodClubJoin();
                        swprintf(text, 300, TR(L"You are signed up for the Food Club!\n\nYou have received a food delivery "
                                            L"containing the 4 food groups!\nYou will now get a new food delivery every day."));
                    } else if (p.owned == &VillageState::maid) {
                        gVillage.maid = 1; HireHelper(&gVillage.maidNext);
                        swprintf(text, 300, TR(L"You have a maid! Now the house will always be clean."));
                    } else if (p.owned == &VillageState::gardener) {
                        gVillage.gardener = 1; HireHelper(&gVillage.gardenerNext);
                        swprintf(text, 300, TR(L"You have a gardener! No more pesky weeds."));
                    } else gVillage.*p.owned = 1;
                    LogPurchase(p, true, moneyBefore, rate);
                    MessageTitled(dlg, text, title);
                }
            }
            ApplyVillageEffects();
            FillPurchases(dlg);
        } else if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &PurchasesTemplate() {
    static Template t;
    t.Begin(TR_N(L"Special Upgrades"), 250, 180);
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 10, 230, 90, ID_SU_LIST, L"");
    t.Item(STATIC, SS_LEFT, 10, 104, 230, 48, ID_SU_DESC, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 10, 156, 75, 16, ID_SU_BUY, TR_N(L"Buy"));
    // a Doubler's picture and, owned, the checkmark on it (VV's places: the badge 14 right and 12 down)
    t.Item(STATIC, SS_ICON, 113, 152, 24, 24, ID_SU_ICON, L"");
    t.Item(STATIC, SS_ICON, 127, 164, 12, 12, ID_SU_CHECK, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 165, 156, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowPurchases(HWND owner) { DialogBoxIndirectParamW(Module, PurchasesTemplate().Get(), owner, PurchasesProc, 0); }

// ---- Time controls
enum { ID_TC_STATUS = 560, ID_TC_PAUSE, ID_TC_RESUME, ID_TC_NORMAL, ID_TC_X2, ID_TC_X5, ID_TC_X10,
       ID_TC_WARP, ID_TC_SLOW, ID_TC_SKIP };
// Slow / Normal / Fast are VF1's own engine speeds, the same three the Virtual Villagers games offer: the
// time-flow upkeep (0x489E08) knows exactly 20 (slow, half speed), 10 (normal) and 5 (fast, 2x), each with
// its own catch-up cap (0x5CF8 / 0x7918 / 0x9538 seconds). 5x and 10x stay as extra choices.
static const int kSpeedSlow = 20;

static int TimeControlsWarpPrice();                        // services.inc: the Services page's Time Warp price
static const wchar_t *TimeControlsWarp();                  // services.inc: buys it (0 when done, else the reason)
static bool TimeSkipClicked(HWND dlg);                     // time_skip.inc: Choose Time Skip Amount (true: started)
static const wchar_t *TimeSkipButtonText(wchar_t *out, int cap);   // time_skip.inc: its button's label
static bool TimeSkipRefusesTimeWarp(HWND dlg);              // time_skip.inc: no Time Warp while a skip runs

static void RefreshTime(HWND dlg) {
    wchar_t s[128];
    const wchar_t *speed = gWantedSpeed == kSpeedSlow ? TR(L"slow") : gWantedSpeed == 5 ? TR(L"fast (2x)") : gWantedSpeed == 2 ? L"5x" : gWantedSpeed == 1 ? L"10x" : TR(L"normal");
    swprintf(s, 128, TR(L"%s. Speed: %s."), GamePaused() ? TR(L"Paused") : TR(L"Running"), speed);
    SetDlgItemTextW(dlg, ID_TC_STATUS, s);
    int price = TimeControlsWarpPrice();
    wchar_t cost[32];
    if (price) swprintf(cost, 32, L"$%d", price);
    else swprintf(cost, 32, L"%s", TR(L"free"));
    swprintf(s, 128, TR(L"Time Warp: +3 years (%s)"), cost);
    SetDlgItemTextW(dlg, ID_TC_WARP, s);
    SetDlgItemTextW(dlg, ID_TC_SKIP, TimeSkipButtonText(s, 128));   // time_skip.inc: the same price
}

// Time Warp, as the Virtual Families 2 patcher's Time Controls has it: the store's Time Warp at its price (the Services
// page's: $2,000 x the Prices slider; free with Free and Guaranteed Cheats), asked first; a family that cannot afford
// it is told so and nothing changes.
static void TimeControlsWarpClicked(HWND dlg) {
    if (TimeSkipRefusesTimeWarp(dlg)) return;   // a time skip is under way: refused and logged
    int price = TimeControlsWarpPrice();
    wchar_t s[300];
    if (price && CurrentMoney() < price) {
        swprintf(s, 300, TR(L"The Time Warp costs $%d, the same as the store's Time Warp. Your family has $%.0f, which "
                            L"is not enough. Nothing was changed."), price, CurrentMoney());
        Message(dlg, s);
        return;
    }
    if (price) swprintf(s, 300, TR(L"Everyone at home ages at once, with every normal rule: birthdays, leaving home, and "
                                   L"old age. It costs $%d, the store's Time Warp price. Continue?"), price);
    else swprintf(s, 300, L"%s", TR(L"Everyone at home ages at once, with every normal rule: birthdays, leaving home, "
                                    L"and old age. It is free: Free and Guaranteed Cheats is on. Continue?"));
    if (!Confirm(dlg, s)) return;
    const wchar_t *why = TimeControlsWarp();
    Message(dlg, why ? why : TR(L"Time warp completed! It's 3 years later!"));
}

static INT_PTR CALLBACK TimeProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: RefreshTime(dlg); scroll_both_attach(dlg); return TRUE;
    case WM_COMMAND:
        switch (LOWORD(wp)) {
        case ID_TC_PAUSE: PauseGame(); break;
        case ID_TC_RESUME: ResumeGame(); break;
        case ID_TC_NORMAL: gWantedSpeed = 10; if (!GamePaused()) { SetSpeed(GameTime, 10); *GameSpeedSlot() = 10; } break;
        case ID_TC_SLOW: gWantedSpeed = kSpeedSlow; ApplyGameSpeed(); break;
        case ID_TC_X2: gWantedSpeed = 5; ApplyGameSpeed(); break;
        case ID_TC_X5: gWantedSpeed = 2; ApplyGameSpeed(); break;
        case ID_TC_X10: gWantedSpeed = 1; ApplyGameSpeed(); break;
        // Time Warp is also VF2's paid Special Upgrade, on the Services page (SpecialUpgrades), at the same price.
        case ID_TC_WARP: TimeControlsWarpClicked(dlg); break;
        case ID_TC_SKIP: TimeSkipClicked(dlg); break;
        case IDOK: case IDCANCEL: EndDialog(dlg, 0); return TRUE;
        }
        RefreshTime(dlg);
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &TimeTemplate() {
    static Template t;
    t.Begin(TR_N(L"Time Controls"), 250, 168);
    t.Item(STATIC, SS_LEFT, 10, 8, 230, 12, ID_TC_STATUS, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 24, 112, 16, ID_TC_PAUSE, TR_N(L"Pause"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 128, 24, 112, 16, ID_TC_RESUME, TR_N(L"Resume"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 48, 73, 16, ID_TC_SLOW, TR_N(L"Slow"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 88, 48, 74, 16, ID_TC_NORMAL, TR_N(L"Normal"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 167, 48, 73, 16, ID_TC_X2, TR_N(L"Fast"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 70, 112, 16, ID_TC_X5, L"5x");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 128, 70, 112, 16, ID_TC_X10, L"10x");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 94, 230, 16, ID_TC_WARP, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 116, 230, 16, ID_TC_SKIP, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 165, 144, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowTime(HWND owner) { DialogBoxIndirectParamW(Module, TimeTemplate().Get(), owner, TimeProc, 0); }
