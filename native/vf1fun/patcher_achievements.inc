// patcher_achievements.inc -- the Virtual Families 2 patcher's custom
// achievements that make sense in Virtual Families 1, with the same names and
// wording, one bit each in gVillage.achievements (saved per village in the
// sidecar as "PatcherAchievements"). They are separate from the game's Trophies
// screen, whose table is fixed in the executable, so the Upgrades menu shows
// them on their own page. A new village starts with none (theGameState::Init
// resets gVillage).
//
// Left out because VF1 cannot meet them: the pet goals, and the behavior,
// holiday, birthday and furniture goals (VF1 has none of those items or
// behaviors). "No More Worries" and "Solving World Hunger" use the maximums of the
// Clamp Money and Food setting (4,000,000,000 coins, 2,147,483,647 food).
//
// The state is read live every 15 seconds on the main scene (CheckAchievements,
// from FeaturesTick) and when the page opens.
struct PatcherAchievement { const wchar_t *name; const wchar_t *how; };
enum { ACH_LUCKY_70, ACH_GREAT_80, ACH_MIGHTY_90, ACH_CENTENARIAN, ACH_OLDEST_IN_HISTORY, ACH_RAINBOW, ACH_SPIKY,
       ACH_BLUES_CLUES, ACH_DECADE_IN_BLUE, ACH_NO_MORE_WORRIES, ACH_WORLD_HUNGER, ACH_EXTRAORDINAIRE, ACH_COUNT };
static const PatcherAchievement kAchievements[ACH_COUNT] = {
    { TR_N(L"Lucky 70's"), TR_N(L"Have a person reach age 70.") },
    { TR_N(L"Great 80's"), TR_N(L"Have a person reach age 80.") },
    { TR_N(L"Mighty 90's"), TR_N(L"Have a person reach age 90.") },
    { TR_N(L"Centenarian"), TR_N(L"Have a person reach age 100 or more.") },
    { TR_N(L"Oldest Person in History"), TR_N(L"Have a person surpass age 122.") },
    { TR_N(L"Return of the Rainbow"), TR_N(L"Have a female villager with head value 49 in the family tree.") },
    { TR_N(L"Spiky!"), TR_N(L"Have a male villager with head value 48 in the family tree.") },
    { TR_N(L"Blue's Clues"), TR_N(L"Have a male villager with head value 49 in the family tree.") },
    { TR_N(L"A Decade in Blue"), TR_N(L"Have a female villager with head value 48 in the family tree.") },
    { TR_N(L"No More Worries"), TR_N(L"Have the maximum amount of coins in the bank account.") },
    { TR_N(L"Solving World Hunger"), TR_N(L"Have the maximum amount of food in the fridge.") },
    { TR_N(L"Achiever Extraordinaire"), TR_N(L"Complete every enabled achievement.") },
};

// VF1's head sheets have rows 0-49. Return of the Rainbow is the female sheet's last
// row (49, the rainbow hair); Spiky! is the male sheet's second-to-last row (48, the
// black mohawk); Blue's Clues is the male sheet's last row (49) and A Decade in Blue the
// female sheet's second-to-last row (48), as the owner specified.
static const int kLastHead = 49;

static int AchievementsUnlocked() {
    int n = 0;
    for (int i = 0; i < ACH_COUNT; ++i)
        if (gVillage.achievements & (1u << i)) ++n;
    return n;
}

static void UnlockAchievement(int bit) {
    if (bit < 0 || bit >= ACH_COUNT || (gVillage.achievements & (1u << bit)))
        return;
    gVillage.achievements |= 1u << bit;
    if (LogsRecord) {      // the Family History log: once, as it is unlocked (its English name)
        wchar_t lines[200];
        swprintf(lines, 200, LOG_EN(L"Patcher achievement: %ls\n"), kAchievements[bit].name);
        LogsRecord(LOG_EN(L"Achievement unlocked"), -1, lines);
    }
}

// CFamilyTree records (0x5AB908 + 4 + i * 0x6C8): +4 parent-1 and +0xDC
// parent-2 SPeepRecords, +0x1B4 child count, +0x1B8 children. SPeepRecord:
// +0x1A used, +0x1C gender (0 male, 1 female), +0x20 head.
static bool FamilyTreeHas(int gender, int head) {
    for (int r = 0; r < 30; ++r) {
        unsigned char *rec = (unsigned char *)(0x5AB908 + 4 + r * 0x6C8);
        if (!rec[0]) continue;
        unsigned char *peeps[8];
        int n = 0;
        peeps[n++] = rec + 4;
        peeps[n++] = rec + 0xDC;
        int children = *(int *)(rec + 0x1B4);
        for (int c = 0; c < children && c < 6; ++c) peeps[n++] = rec + 0x1B8 + c * 0xD8;
        for (int i = 0; i < n; ++i)
            if (peeps[i][0x1A] && *(int *)(peeps[i] + 0x1C) == gender && *(int *)(peeps[i] + 0x20) == head)
                return true;
    }
    return false;
}

static void CheckAchievements() {
    int oldest = OldestEverAge();
    if (oldest >= 70) UnlockAchievement(ACH_LUCKY_70);
    if (oldest >= 80) UnlockAchievement(ACH_GREAT_80);
    if (oldest >= 90) UnlockAchievement(ACH_MIGHTY_90);
    if (oldest >= 100) UnlockAchievement(ACH_CENTENARIAN);
    // VF2: Oldest Person in History unlocks at an age of 122 years and one tick (122 * 20 + 1).
    bool past122 = oldest > 122;
    for (int i = 0; i < 30 && !past122; ++i)
        if (Villager(i)[0x13574] && *(int *)(Villager(i) + 0x2A34) >= 122 * 20 + 1) past122 = true;
    if (past122) UnlockAchievement(ACH_OLDEST_IN_HISTORY);
    if (FamilyTreeHas(1, kLastHead)) UnlockAchievement(ACH_RAINBOW);
    if (FamilyTreeHas(0, kLastHead - 1)) UnlockAchievement(ACH_SPIKY);
    if (FamilyTreeHas(0, kLastHead)) UnlockAchievement(ACH_BLUES_CLUES);
    if (FamilyTreeHas(1, kLastHead - 1)) UnlockAchievement(ACH_DECADE_IN_BLUE);
    if (*(float *)Money >= 4000000000.f) UnlockAchievement(ACH_NO_MORE_WORRIES);
    if (*Food == 2147483647) UnlockAchievement(ACH_WORLD_HUNGER);
    if (AchievementsUnlocked() == ACH_COUNT - 1) UnlockAchievement(ACH_EXTRAORDINAIRE);
}

enum { ID_PA_LIST = 760 };

static INT_PTR CALLBACK AchievementsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        CheckAchievements();
        HWND list = GetDlgItem(dlg, ID_PA_LIST);
        int stop = 120;
        SendMessageW(list, LB_SETTABSTOPS, 1, (LPARAM)&stop);
        for (int i = 0; i < ACH_COUNT; ++i) {
            wchar_t line[200];
            swprintf(line, 200, L"%s %s\t%s", (gVillage.achievements & (1u << i)) ? L"[x]" : L"[  ]",
                     Tr(kAchievements[i].name), Tr(kAchievements[i].how));
            SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        }
        wchar_t s[64];
        swprintf(s, 64, TR(L"%d of %d unlocked"), AchievementsUnlocked(), (int)ACH_COUNT);
        SetDlgItemTextW(dlg, ID_PA_LIST + 1, s);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) EndDialog(dlg, 0);
        return TRUE;
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static Template &AchievementsTemplate() {
    static Template t;
    t.Begin(TR_N(L"Patcher Achievements"), 420, 150);
    t.Item(LISTBOX, LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER, 10, 10, 400, 100, ID_PA_LIST, L"");
    t.Item(STATIC, SS_LEFT, 10, 124, 150, 12, ID_PA_LIST + 1, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 335, 128, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowAchievements(HWND owner) {
    DialogBoxIndirectParamW(Module, AchievementsTemplate().Get(), owner, AchievementsProc, 0);
}
