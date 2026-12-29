// family_page.inc -- the Upgrades menu's Family page. Included after family.inc.

enum { ID_FA_STATUS = 700, ID_FA_CAND_OPPOSITE, ID_FA_CAND_SAME, ID_FA_CAND_EITHER, ID_FA_REROLL, ID_FA_EMAIL, ID_FA_DIVORCE,
       ID_FA_FORCE, ID_FA_ANYGENDER, ID_FA_MALE, ID_FA_FEMALE, ID_FA_ANYCOUNT, ID_FA_SINGLE, ID_FA_TWINS,
       ID_FA_TRIPLETS, ID_FA_NAME, ID_FA_AGE, ID_FA_CHILD_BOY, ID_FA_CHILD_GIRL, ID_FA_ADOPT_BOY, ID_FA_ADOPT_GIRL,
       ID_FA_NEWPERSON, ID_FA_EVICT, ID_FA_REVIVE };
// gFamilyAction (vf1fun.cpp): ADOPT_EVICT or ADOPT_NEW_PERSON, carried out by the store once the dialogs close.

static void RefreshFamily(HWND dlg) {
    wchar_t s[200];
    int a = FounderSlot(), b = SpouseSlot();
    if (GameOver())
        swprintf(s, 200, TR(L"Your family has been lost. You can adopt a new person."));
    else if (!CurrentFamily())
        wcsncpy_s(s, 200, TR(L"There is no family yet."), _TRUNCATE);   // also shown as it is elsewhere: no printf format
    else
        swprintf(s, 200, TR(L"Family: %ls%ls%ls        Children: %d of %d%s"), a >= 0 ? NameW(VillagerName(a), 0x19) : TR(L"(gone)"),
                 b >= 0 ? TR(L" and ") : L"", b >= 0 ? NameW(VillagerName(b), 0x19) : L"",
                 KidsChildren ? KidsChildren() : 6 - EmptyOffspringSlots(FamilyTree), KidsLimit ? KidsLimit() : 6,
                 Pregnant(a) || Pregnant(b) ? TR(L"        Expecting") : L"");
    SetDlgItemTextW(dlg, ID_FA_STATUS, s);
    CheckRadioButton(dlg, ID_FA_CAND_OPPOSITE, ID_FA_CAND_EITHER, ID_FA_CAND_OPPOSITE + SavedCandidates(gVillage.sameSex));
    CheckDlgButton(dlg, ID_FA_REROLL, gVillage.reroll ? BST_CHECKED : BST_UNCHECKED);
    CheckDlgButton(dlg, ID_FA_FORCE, (gVillage.armed & ARM_FORCE) ? BST_CHECKED : BST_UNCHECKED);
    int g = (gVillage.armed & ARM_MALE) ? ID_FA_MALE : (gVillage.armed & ARM_FEMALE) ? ID_FA_FEMALE : ID_FA_ANYGENDER;
    CheckRadioButton(dlg, ID_FA_ANYGENDER, ID_FA_FEMALE, g);
    int c = (gVillage.armed & ARM_SINGLE) ? ID_FA_SINGLE : (gVillage.armed & ARM_TWINS) ? ID_FA_TWINS
          : (gVillage.armed & ARM_TRIPLETS) ? ID_FA_TRIPLETS : ID_FA_ANYCOUNT;
    CheckRadioButton(dlg, ID_FA_ANYCOUNT, ID_FA_TRIPLETS, c);
    EnableWindow(GetDlgItem(dlg, ID_FA_NEWPERSON), GameOver());
    EnableWindow(GetDlgItem(dlg, ID_FA_REVIVE), ReviveCount != 0);
}

// ---------------------------------------------------------------- Revive a Family Member
// Everyone who died (a snapshot in vf1revive.dll's file) and is not back yet: their name, age at death, cause, the age
// they would come back at, whether every detail is exact, and why one cannot be brought back now.
enum { ID_RV_MONEY = 740, ID_RV_LIST, ID_RV_INFO, ID_RV_REVIVE };

// The two ages on a line, in years (20 age units each). The age at death is "?" when it is not known; the age they
// come back at is always vf1revive's own (info[8], the age ReviveAge spawns them at), so an unknown age at death
// shows "back at 20" (the owner: unknown -> 20), never "back at ?".
static void ReviveAgeTexts(const int *info, wchar_t *died, wchar_t *back, int cap) {
    if (info[10]) swprintf(died, cap, L"%d", info[3] / 20);
    else swprintf(died, cap, L"?");
    swprintf(back, cap, L"%d", info[8] / 20);
}

static void ReviveLine(int i, const int *info, wchar_t *line, int cap) {
    const char *cause = GetString(StringsGet(), 0x507 + 1 + (info[4] >= -1 && info[4] <= 4 ? info[4] : -1));
    const wchar_t *why = ReviveRefusal(info[1]);
    wchar_t died[24], back[24];
    ReviveAgeTexts(info, died, back, 24);
    wchar_t causeText[64];
    swprintf(causeText, 64, L"%.60ls", cause ? NameW(cause, 64) : L"");
    swprintf(line, cap, WholeNameFormat(TR(L"%.40ls\tdied at %ls, %ls\tback at %ls%ls")),
             ListNameW(NameW(ReviveName(i), 0x19)),
             died, causeText, back,
             why ? TR(L"  (cannot now)") : info[7] ? L"" : TR(L"  (some details not known)"));
}

static void FillRevive(HWND dlg) {
    wchar_t s[160];
    int price = RevivePrice();
    swprintf(s, 160, TR(L"Money: $%.0f     Price: $%d%s"), CurrentMoney(), price,
             gFreeCheats ? TR(L"  (Free and Guaranteed Cheats: free)") : L"");
    SetDlgItemTextW(dlg, ID_RV_MONEY, s);
    HWND list = GetDlgItem(dlg, ID_RV_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    int n = ReviveCount ? ReviveCount() : 0;
    for (int i = 0; i < n; ++i) {
        int info[11];
        if (!ReviveInfo(i, info) || info[0] != 1) continue;           // the dead only (1); a revived one is not listed
        wchar_t line[VF1_NAME_BOX_BYTES + 200];
        ReviveLine(i, info, line, VF1_NAME_BOX_BYTES + 200);
        int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        SendMessageW(list, LB_SETITEMDATA, row, i);
    }
    int rows = (int)SendMessageW(list, LB_GETCOUNT, 0, 0);
    if (rows <= 0) {
        SetDlgItemTextW(dlg, ID_RV_INFO, TR(L"Nobody of this family has died since Revive was turned on, and the "
                                            L"Tools tab's Add Earlier Deaths to Revive... found nobody who died "
                                            L"before that."));
        EnableWindow(GetDlgItem(dlg, ID_RV_REVIVE), FALSE);
        return;
    }
    if (sel < 0 || sel >= rows) sel = 0;
    SendMessageW(list, LB_SETCURSEL, sel, 0);
    int info[11];
    int i = (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
    ReviveInfo(i, info);
    const wchar_t *why = ReviveRefusal(info[1]);
    SetDlgItemTextW(dlg, ID_RV_INFO, why ? why
                    : info[7] ? TR(L"Every detail of them is known: they come back exactly as they were.")
                              : TR(L"Some details of them are not known (they died before Revive was on): those "
                                   L"start fresh."));
    EnableWindow(GetDlgItem(dlg, ID_RV_REVIVE), why == 0);
}

static const wchar_t *ReviveOutcome(int how) {
    switch (how) {
    case 1: case 2: return TR(L"They are back in the house, in their own place in the Family Tree.");
    case 3: return TR(L"They are back in the house, in their own place in the Family Tree.");
    case 4: return TR(L"They are back in the house, as the spouse again.");
    case 7: return TR(L"They are back in the house as a family member, not a spouse (their partner remarried): the "
                      L"Family Tree screen shows them under the current spouse.");
    }
    return TR(L"They are back in the house as a family member, not in the Family Tree (it has no room for another child).");
}

static INT_PTR CALLBACK ReviveProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        UseNameFont(dlg, ID_RV_LIST);
        int stops[2] = { 100, 190 };
        SendMessageW(GetDlgItem(dlg, ID_RV_LIST), LB_SETTABSTOPS, 2, (LPARAM)stops);
        FillRevive(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_RV_LIST && HIWORD(wp) == LBN_SELCHANGE) {
            FillRevive(dlg);
        } else if (id == ID_RV_REVIVE) {
            HWND list = GetDlgItem(dlg, ID_RV_LIST);
            int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            if (sel < 0) return TRUE;
            int i = (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
            wchar_t text[VF1_NAME_BOX_BYTES + 300];
            swprintf(text, VF1_NAME_BOX_BYTES + 300, WholeNameFormat(TR(L"Bring %.40ls back for $%d?")),
                     NameW(ReviveName(i), 0x19), RevivePrice());
            if (!Confirm(dlg, text)) return TRUE;
            int how = 0;
            const wchar_t *why = ReviveMember(i, &how);
            Message(dlg, why ? why : ReviveOutcome(how));
            FillRevive(dlg);
        } else if (id == IDOK || id == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &ReviveTemplate() {
    static Template t;
    t.Begin(TR_N(L"Revive a Family Member"), 340, 196);
    t.Item(STATIC, SS_LEFT, 10, 8, 320, 12, ID_RV_MONEY, L"");
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 24, 320, 100, ID_RV_LIST, L"");
    t.Item(STATIC, SS_LEFT, 10, 128, 320, 36, ID_RV_INFO, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 10, 172, 90, 16, ID_RV_REVIVE, TR_N(L"Bring them back"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 255, 172, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowRevive(HWND owner) { DialogBoxIndirectParamW(Module, ReviveTemplate().Get(), owner, ReviveProc, 0); }

static void ReadArmed(HWND dlg) {
    int m = 0;
    if (gFreeCheats && IsDlgButtonChecked(dlg, ID_FA_FORCE)) m |= ARM_FORCE;  // needs Free and Guaranteed Cheats
    if (IsDlgButtonChecked(dlg, ID_FA_MALE)) m |= ARM_MALE;
    if (IsDlgButtonChecked(dlg, ID_FA_FEMALE)) m |= ARM_FEMALE;
    if (IsDlgButtonChecked(dlg, ID_FA_SINGLE)) m |= ARM_SINGLE;
    if (IsDlgButtonChecked(dlg, ID_FA_TWINS)) m |= ARM_TWINS;
    if (IsDlgButtonChecked(dlg, ID_FA_TRIPLETS)) m |= ARM_TRIPLETS;
    gVillage.armed = m;
}

// Marriage candidates (owner item #11): the radio button now checked becomes the family's choice, and each change is
// written to the Family History log as a Cheat record ("Marriage candidates: Opposite sex -> Either").
static const wchar_t *const kCandidateWords[] = { LOG_EN(L"Opposite sex"), LOG_EN(L"Same sex"), LOG_EN(L"Either") };
static void ReadCandidates(HWND dlg, int id) {
    if (IsDlgButtonChecked(dlg, id) != BST_CHECKED) return;
    int before = SavedCandidates(gVillage.sameSex), now = id - ID_FA_CAND_OPPOSITE;
    if (now == before) return;
    gVillage.sameSex = now;
    if (LogOn()) {
        wchar_t lines[120];
        swprintf(lines, 120, LOG_EN(L"Marriage candidates: %ls -> %ls\n"), kCandidateWords[before], kCandidateWords[now]);
        LogCheat(-1, LOG_EN(L"Family: Marriage, Babies and Children"), lines);
    }
}

// A refused Spawn button in the Family History log (the main PC on item #12, 2026-12-13: everything is logged): one
// "Purchase refused" record (LogPurchase, as a story purchase that could not be bought) with the button's English
// name, the Age box as typed ("(blank)" when empty), a price of $0 (free: nothing charged) and the refusal in English.
// `problem` is what SpawnChild / AdoptOutsideChild returned (0 when the child was put in the house: then nothing is
// written here; vf1logs writes its "Arrived"): the refusal as shown, matched back to its English (the log's words).
static void LogSpawnRefused(int id, const wchar_t *age, const wchar_t *problem) {
    if (!problem) return;
    static const wchar_t *const kRefusals[] = {
        LOG_EN(L"There is no family yet."), LOG_EN(L"This family already has six children."),
        LOG_EN(L"This family has no room for another child (28 at most)."), LOG_EN(L"Enter an age from 2 to 13."),
        LOG_EN(L"A child needs at least one parent in the house."), LOG_EN(L"The house is full.") };
    const wchar_t *english = problem;    // a refusal not listed here: as shown
    for (const wchar_t *refusal : kRefusals)
        if (!wcscmp(problem, Tr(refusal))) english = refusal;
    const wchar_t *button = id == ID_FA_CHILD_BOY ? LOG_EN(L"Spawn child in house (male)")
                          : id == ID_FA_CHILD_GIRL ? LOG_EN(L"Spawn child in house (female)")
                          : id == ID_FA_ADOPT_BOY ? LOG_EN(L"Spawn outside child in house (male)")
                          : LOG_EN(L"Spawn outside child in house (female)");
    wchar_t typed[16] = L"";
    int n = 0;
    for (const wchar_t *s = age; s && *s && n < 15; ++s) typed[n++] = *s >= 0x20 ? *s : L'?';
    while (n > 0 && typed[n - 1] == L' ') --n;
    typed[n] = 0;
    wchar_t detail[48];
    swprintf(detail, 48, LOG_EN(L"Age typed: %ls"), n ? typed : LOG_EN(L"(blank)"));
    LogPurchase(PURCHASE_REFUSED, button, detail, 0, english);
}

static void Report(HWND dlg, const wchar_t *problem, const wchar_t *done) {
    if (problem || done) Message(dlg, problem ? problem : done);
    RefreshFamily(dlg);
}

static INT_PTR CALLBACK FamilyProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG:
        UseNameFont(dlg, ID_FA_STATUS);
        UseNameFont(dlg, ID_FA_NAME);
        SetDlgItemTextW(dlg, ID_FA_AGE, L"5");
        // the one name limit (1,200 UTF-16 units here, at most 1,200 bytes of UTF-8 in any case; SetName cuts to 1,200 bytes)
        SendDlgItemMessageW(dlg, ID_FA_NAME, EM_LIMITTEXT, VF1_NAME_BOX_BYTES, 0);
        HideWithoutFreeCheats(dlg, ID_FA_FORCE);
        RefreshFamily(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        wchar_t name[VF1_NAME_BOX_BYTES + 1];
        GetDlgItemTextW(dlg, ID_FA_NAME, name, VF1_NAME_BOX_BYTES + 1);
        switch (id) {
        case ID_FA_CAND_OPPOSITE: case ID_FA_CAND_SAME: case ID_FA_CAND_EITHER: ReadCandidates(dlg, id); break;
        case ID_FA_REROLL: gVillage.reroll = IsDlgButtonChecked(dlg, id) == BST_CHECKED; break;
        case ID_FA_FORCE: case ID_FA_ANYGENDER: case ID_FA_MALE: case ID_FA_FEMALE:
        case ID_FA_ANYCOUNT: case ID_FA_SINGLE: case ID_FA_TWINS: case ID_FA_TRIPLETS:
            ReadArmed(dlg);
            break;
        case ID_FA_EMAIL: Message(dlg, ForceMarriageEmail()); break;
        case ID_FA_DIVORCE:
            if (MessageBoxW(dlg, TR(L"WARNING: this permanently removes the spouse from the Family Tree and the "
                            L"house. It cannot be undone.\n\nDivorce now?"), TR(L"Divorce Spouse"),
                            MB_OKCANCEL | MB_ICONWARNING) == IDOK)
                Report(dlg, DivorceSpouse(), 0);  // the spouse simply goes away: no popup, no life event
            break;
        case ID_FA_CHILD_BOY: case ID_FA_CHILD_GIRL: {
            wchar_t age[8];
            GetDlgItemTextW(dlg, ID_FA_AGE, age, 8);
            const wchar_t *problem = SpawnChild(id == ID_FA_CHILD_GIRL ? 1 : 0, _wtoi(age), name);
            LogSpawnRefused(id, age, problem);   // logged first: the record does not wait for the box to be closed
            Report(dlg, problem, 0);
            break;
        }
        case ID_FA_ADOPT_BOY: case ID_FA_ADOPT_GIRL: {
            wchar_t age[8];
            GetDlgItemTextW(dlg, ID_FA_AGE, age, 8);
            const wchar_t *problem = AdoptOutsideChild(id == ID_FA_ADOPT_GIRL ? 1 : 0, _wtoi(age), name);
            LogSpawnRefused(id, age, problem);
            Report(dlg, problem, 0);
            break;
        }
        case ID_FA_NEWPERSON:
            if (!GameOver()) { RefreshFamily(dlg); break; }
            gFamilyAction = ADOPT_NEW_PERSON;
            EndDialog(dlg, 0);
            break;
        case ID_FA_EVICT:
            if (MessageBoxW(dlg, TR(L"This button will EVICT your current family and RESET the Family Tree. You will "
                            L"keep all the money, the house, the furnishings and everything you own.\n\nARE YOU SURE "
                            L"YOU WANT TO EVICT YOUR CURRENT FAMILY?\n\nClick OK to continue. Otherwise, click Cancel."),
                            TR(L"Evict Family"), MB_OKCANCEL | MB_ICONWARNING) == IDOK) {
                gFamilyAction = ADOPT_EVICT;
                EndDialog(dlg, 0);
            }
            break;
        case ID_FA_REVIVE:
            if (ReviveCount) ShowRevive(dlg);
            RefreshFamily(dlg);
            break;
        case IDOK: case IDCANCEL: EndDialog(dlg, 0); break;
        }
        return TRUE;
    }
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static Template &FamilyTemplate() {
    static Template t;
    const DWORD check = BS_AUTOCHECKBOX | WS_TABSTOP, radio = BS_AUTORADIOBUTTON, push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Begin(TR_N(L"Family: Marriage, Babies and Children"), 300, 406);
    // two lines tall: two long names, the children and "Expecting" wrap to a second line at 100%, 125% and 150%
    t.Item(STATIC, SS_LEFT, 10, 6, 280, 16, ID_FA_STATUS, L"");
    t.Item(BUTTON, BS_GROUPBOX, 6, 24, 288, 62, -1, TR_N(L"Marriage"));
    // Marriage candidates (owner item #11, the Virtual Villagers Fun Patcher's "any sex" couples as a choice)
    t.Item(STATIC, SS_LEFT, 14, 37, 80, 12, -1, TR_N(L"Marriage candidates:"));
    t.Item(BUTTON, radio | WS_GROUP | WS_TABSTOP, 96, 36, 62, 12, ID_FA_CAND_OPPOSITE, TR_N(L"Opposite sex"));
    t.Item(BUTTON, radio, 160, 36, 52, 12, ID_FA_CAND_SAME, TR_N(L"Same sex"));
    t.Item(BUTTON, radio, 214, 36, 44, 12, ID_FA_CAND_EITHER, TR_N(L"Either"));
    t.Item(BUTTON, check | WS_GROUP, 14, 50, 260, 12, ID_FA_REROLL, TR_N(L"Allow Reroll of Marriage Candidates (Reject shows another)"));
    t.Item(BUTTON, push, 14, 65, 130, 16, ID_FA_EMAIL, TR_N(L"Force Marriage Email"));
    t.Item(BUTTON, push, 152, 65, 134, 16, ID_FA_DIVORCE, TR_N(L"Divorce Spouse (spouse leaves)..."));
    t.Item(BUTTON, BS_GROUPBOX, 6, 90, 288, 74, -1, TR_N(L"Next pregnancy (stays set until a pregnancy succeeds)"));
    t.Item(BUTTON, check, 14, 102, 200, 12, ID_FA_FORCE, TR_N(L"Force Successful Pregnancy"));
    t.Item(STATIC, SS_LEFT, 14, 118, 48, 12, -1, TR_N(L"Babies:"));
    t.Item(BUTTON, radio | WS_GROUP | WS_TABSTOP, 64, 118, 56, 12, ID_FA_ANYGENDER, TR_N(L"Either"));
    t.Item(BUTTON, radio, 122, 118, 56, 12, ID_FA_MALE, TR_N(L"Male"));
    t.Item(BUTTON, radio, 180, 118, 60, 12, ID_FA_FEMALE, TR_N(L"Female"));
    t.Item(STATIC, SS_LEFT | WS_GROUP, 14, 134, 48, 12, -1, TR_N(L"How many:"));
    t.Item(BUTTON, radio | WS_GROUP | WS_TABSTOP, 64, 134, 50, 12, ID_FA_ANYCOUNT, TR_N(L"Any"));
    t.Item(BUTTON, radio, 114, 134, 56, 12, ID_FA_SINGLE, TR_N(L"Singleton"));
    t.Item(BUTTON, radio, 172, 134, 48, 12, ID_FA_TWINS, TR_N(L"Twins"));
    t.Item(BUTTON, radio, 222, 134, 60, 12, ID_FA_TRIPLETS, TR_N(L"Triplets"));
    t.Item(STATIC, SS_LEFT | WS_GROUP, 14, 149, 274, 12, -1, TR_N(L"Twins and triplets need free child places (6 per family)."));
    // Each button that adds or removes a person says how, in brackets (the owner, 2026-11-01). Both Spawn rows
    // put the child straight into the house; no game event, e-mail or popup is shown:
    //   Spawn child in house          the couple's own child (their names as parents, an inherited look)
    //   Spawn outside child in house  a child from outside, adopted (no parents, the game's random look), as the
    //                                 game's own Little Visitor event's "Adopt" choice does, without its popup
    t.Item(BUTTON, BS_GROUPBOX, 6, 168, 288, 110, -1, TR_N(L"Add children (age 2-13)"));
    t.Item(STATIC, SS_LEFT, 14, 182, 88, 12, -1, TR_N(L"Name (optional):"));
    t.Item(EDIT, ES_LEFT | ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP | WS_GROUP, 104, 180, 100, 14, ID_FA_NAME, L"");
    t.Item(STATIC, SS_LEFT, 14, 200, 44, 12, -1, TR_N(L"Age 2-13:"));
    t.Item(EDIT, ES_LEFT | ES_NUMBER | WS_BORDER | WS_TABSTOP, 58, 198, 24, 14, ID_FA_AGE, L"");
    t.Item(BUTTON, push, 14, 216, 134, 16, ID_FA_CHILD_BOY, TR_N(L"Spawn child in house (male)"));
    t.Item(BUTTON, push, 152, 216, 134, 16, ID_FA_CHILD_GIRL, TR_N(L"Spawn child in house (female)"));
    t.Item(BUTTON, push, 14, 236, 272, 16, ID_FA_ADOPT_BOY, TR_N(L"Spawn outside child in house (male)"));
    t.Item(BUTTON, push, 14, 256, 272, 16, ID_FA_ADOPT_GIRL, TR_N(L"Spawn outside child in house (female)"));
    // Revive a Family Member (the Revive setting): only someone who died, never one who divorced, left or was evicted.
    t.Item(BUTTON, BS_GROUPBOX, 6, 282, 288, 36, -1, TR_N(L"Bring back the dead"));
    t.Item(BUTTON, push, 14, 296, 272, 16, ID_FA_REVIVE, TR_N(L"Revive a Family Member (someone who died comes back)..."));
    t.Item(BUTTON, BS_GROUPBOX, 6, 322, 288, 56, -1, TR_N(L"Start again"));
    t.Item(BUTTON, push, 14, 336, 272, 16, ID_FA_NEWPERSON, TR_N(L"Adopt New Person (the game's Adoption screen; after a game over)"));
    t.Item(BUTTON, push, 14, 356, 272, 16, ID_FA_EVICT, TR_N(L"Evict Family (everyone leaves the house)..."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 219, 384, 75, 16, IDOK, TR_N(L"Close"));    return t;
}
static void ShowFamily(HWND owner) { DialogBoxIndirectParamW(Module, FamilyTemplate().Get(), owner, FamilyProc, 0); }
