// looks_page.inc -- Villager Cheats' Looks area (included by vf1fun.cpp): "Change sex...", "Gender presentation: use
// the other sex's look" and "Reset to original" for the person picked in the list, the Virtual Villagers patcher's
// Change Appearance words (2026-11-15), as the Virtual Families 2 patcher's Story / Cheat Upgrades page has them.
// This page only asks; the companion DLLs do:
//   vf1gender.dll   "Change Sex and Gender Presentation" (native/vf1gender), setting ChangeSexAndGender
//   vf1origlook.dll "Original Looks" (native/vf1origlook), setting OriginalLooks
// Each is installed beside this DLL only while its setting is on (patcher/manifest.json) and loaded at startup. A
// control whose DLL is not loaded (its row off, or it could not be installed) is greyed out. All of it is free (the
// owner, 2026-12-04: "Changing tone gender appearance is free").

static const wchar_t kGenderDll[] = L"vf1gender.dll";
static const wchar_t kOrigLookDll[] = L"vf1origlook.dll";

// An export of a loaded companion, or 0 (looked up by name: never loaded here).
static void *LooksProc(const wchar_t *dll, const char *name) {
    HMODULE m = GetModuleHandleW(dll);
    return m ? (void *)GetProcAddress(m, name) : 0;
}

// Original Looks or Change Sex and Gender Presentation: its DLL from beside this one, then its Startup.
static void LoadLooksCompanion(const wchar_t *dll, const char *startupName) {
    wchar_t path[MAX_PATH];
    InitSettingsPath();
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), dll);
    HMODULE m = LoadLibraryW(path);
    if (!m) return;
    typedef int (__cdecl *StartupFn)();
    StartupFn startup = (StartupFn)GetProcAddress(m, startupName);
    if (startup) startup();   // not installed: its controls stay greyed out
}

// Every patcher writer of a head or body calls this BEFORE it writes, so Original Looks does not take the change for
// the game's own (the game's own changes are folded into the original look; the patcher's never are).
static void LooksPatcherChange(int slot) {
    typedef void (__cdecl *ChangeFn)(int);
    if (ChangeFn change = (ChangeFn)LooksProc(kOrigLookDll, "VF1OrigLook_PatcherChange")) change(slot);
}

typedef int (__cdecl *LooksSlotFn)(int);
typedef int (__cdecl *LooksSlot2Fn)(int, int);
typedef int (__cdecl *LooksLookFn)(int, int *, int *, int *);

// The person's sex, head and body now, from whichever of the two DLLs is loaded.
static bool LooksNow(int slot, int *sex, int *head, int *body) {
    LooksLookFn now = (LooksLookFn)LooksProc(kGenderDll, "VF1Gender_Now");
    if (!now) now = (LooksLookFn)LooksProc(kOrigLookDll, "VF1OrigLook_Now");
    return now && now(slot, sex, head, body) == 1;
}

static int LooksSelected(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_VC_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    int who = sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
    return who >= 0 && who < VillagerSlots && VillagerPresent(who) ? who : -1;
}

static const wchar_t *LooksName(int who) { return NameW((const char *)(Villager(who) + 0x2A44), 0x19); }
static const wchar_t *SexWordLower(int sex) { return sex == 1 ? TR(L"female") : TR(L"male"); }

// The Looks area for the person picked (Everyone: greyed out).
static void ShowLooks(HWND dlg) {
    int who = LooksSelected(dlg);
    bool gender = LooksProc(kGenderDll, "VF1Gender_ChangeSex") != 0;
    bool orig = LooksProc(kOrigLookDll, "VF1OrigLook_Reset") != 0;
    int sex = 0, head = 0, body = 0;
    bool known = who >= 0 && LooksNow(who, &sex, &head, &body);
    wchar_t line[96];
    swprintf(line, 96, L"%ls %ls", TR(L"Sex:"), known ? (sex == 1 ? TR(L"Female") : TR(L"Male")) : L"");
    SetDlgItemTextW(dlg, ID_VC_SEXNOW, line);
    EnableWindow(GetDlgItem(dlg, ID_VC_CHANGESEX), known && gender);
    LooksSlotFn presentation = (LooksSlotFn)LooksProc(kGenderDll, "VF1Gender_Presentation");
    bool on = known && presentation && presentation(who) == 1;
    CheckDlgButton(dlg, ID_VC_PRESENT, on ? BST_CHECKED : BST_UNCHECKED);
    EnableWindow(GetDlgItem(dlg, ID_VC_PRESENT), known && gender);
    EnableWindow(GetDlgItem(dlg, ID_VC_RESET), known && orig);
}

static void LooksRefused(HWND dlg, const wchar_t *title) {
    MessageBoxW(dlg, TR(L"The look could not be kept: the patcher's file for this save could not be written. "
                        L"Nothing was changed."), title, MB_OK | MB_ICONWARNING);
}

// Yes/No with No as the default button.
static bool LooksAsk(HWND dlg, const wchar_t *text, const wchar_t *title) {
    return MessageBoxW(dlg, text, title, MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2) == IDYES;
}

static void LooksCat(wchar_t *out, int cap, const wchar_t *part) {
    wcscat_s(out, (size_t)cap, part);
}

// The Change sex warning's paragraphs from the third on (the pregnancy, babies, at once, what stays, what follows).
// `picker`: asked from Change Appearance (details_upgrades.inc), whose OK, Cancel and Undo changes do not touch it (the
// Virtual Villagers patcher's sex_change_ui.h words).
static void SexParagraphs(wchar_t *out, int cap, const wchar_t *name, bool pregnant, bool picker = false) {
    wchar_t part[1200];
    out[0] = 0;
    if (pregnant) {
        swprintf(part, 1200, WholeNameFormat(TR(L"%.40ls is pregnant. %.40ls stays pregnant, and the baby is born as before.")), name, name);
        LooksCat(out, cap, part);
        LooksCat(out, cap, L"\n\n");
    }
    LooksCat(out, cap, TR(L"Babies follow the game's own rule, which reads the sex it keeps: the game gives a couple a "
                          L"baby only when one of them is female and the other male. Nothing else changes with the "
                          L"sex."));
    LooksCat(out, cap, L"\n\n");
    LooksCat(out, cap, picker ? TR(L"It is done at once, not by OK or Cancel, and Undo changes does not undo it. Press "
                                   L"Change sex again to change it back.")
                              : TR(L"It is done at once. Press Change sex again to change it back."));
    LooksCat(out, cap, L"\n\n");
    swprintf(part, 1200, WholeNameFormat(TR(L"These stay as they are: the name, the head and body numbers, the skills, the career, the marriage and every parent record. Children keep %.40ls as the parent recorded at their birth.")), name);
    LooksCat(out, cap, part);
    LooksCat(out, cap, L"\n\n");
    swprintf(part, 1200, WholeNameFormat(TR(L"The patcher's own records follow %.40ls: the Family Tree, the logs, the skin tone and the original look.")), name);
    LooksCat(out, cap, part);
}

static bool LooksPregnant(int who) { return *(int *)(Villager(who) + 0x2AF8) != 0; }

// The Change sex question for `who` into `text` (cap 6000); false when it cannot be asked (vf1gender.dll not loaded,
// the person not known). `picker`: asked from Change Appearance.
static bool SexQuestion(int who, bool picker, wchar_t *text) {
    int sex = 0, head = 0, body = 0;
    if (who < 0 || !LooksProc(kGenderDll, "VF1Gender_ChangeSex") || !LooksNow(who, &sex, &head, &body)) return false;
    wchar_t name[VF1_NAME_BOX_BYTES + 8], part[1200], rest[4000];
    wcscpy_s(name, VF1_NAME_BOX_BYTES + 8, LooksName(who));
    const wchar_t *to = SexWordLower(sex == 1 ? 0 : 1);
    swprintf(text, 6000, WholeNameFormat(TR(L"Change %.40ls's sex to %ls?")), name, to);
    LooksCat(text, 6000, L"\n\n");
    swprintf(part, 1200, WholeNameFormat(TR(L"This changes the sex the game keeps for %.40ls. The game then draws %.40ls with the %ls hairstyles and outfits (the same head and body numbers).")), name, name, to);
    LooksCat(text, 6000, part);
    LooksCat(text, 6000, L"\n\n");
    SexParagraphs(rest, 4000, name, LooksPregnant(who), picker);
    LooksCat(text, 6000, rest);
    return true;
}

static void ChangeSexClicked(HWND dlg) {
    int who = LooksSelected(dlg);
    LooksSlotFn change = (LooksSlotFn)LooksProc(kGenderDll, "VF1Gender_ChangeSex");
    wchar_t text[6000];
    if (!change || !SexQuestion(who, false, text)) return;
    if (!LooksAsk(dlg, text, TR(L"Change sex")) || LooksSelected(dlg) != who) return;
    if (change(who) == 0) LooksRefused(dlg, TR(L"Change sex"));
}

// Gender presentation kept for `who` (free) and, when it changed, written to the Family History log ("Appearance
// changed": the look drawn changed; the head, body and sex kept are the same; VV's "Old gender presentation" / "New
// gender presentation" lines). 0: vf1gender.dll refused it.
static int SetPresentationLogged(int who, int on) {
    LooksSlot2Fn set = (LooksSlot2Fn)LooksProc(kGenderDll, "VF1Gender_SetPresentation");
    if (who < 0 || !set) return 0;
    LooksSlotFn now = (LooksSlotFn)LooksProc(kGenderDll, "VF1Gender_Presentation");
    int before = now ? now(who) : -1;
    if (set(who, on) == 0) return 0;
    int sex = 0, head = 0, body = 0;
    if (before >= 0 && before != on && LooksNow(who, &sex, &head, &body)) {
        const char *how = on ? LOG_EN("Gender presentation on") : LOG_EN("Gender presentation off");
        if (LogsLookEx) LogsLookEx(who, head, body, head, body, sex, sex, before, on, how);
        else if (LogsLook) LogsLook(who, head, body, head, body, sex, sex, how);   // an older vf1logs.dll
    }
    return 1;
}

static void PresentationClicked(HWND dlg) {
    int who = LooksSelected(dlg);
    if (who < 0 || !LooksProc(kGenderDll, "VF1Gender_SetPresentation")) return;
    int on = IsDlgButtonChecked(dlg, ID_VC_PRESENT) == BST_CHECKED ? 1 : 0;
    if (SetPresentationLogged(who, on) == 0) LooksRefused(dlg, TR(L"Gender presentation"));
}

static void ResetClicked(HWND dlg) {
    int who = LooksSelected(dlg);
    LooksLookFn get = (LooksLookFn)LooksProc(kOrigLookDll, "VF1OrigLook_Get");
    LooksSlotFn reset = (LooksSlotFn)LooksProc(kOrigLookDll, "VF1OrigLook_Reset");
    int sex = 0, head = 0, body = 0, osex = 0, ohead = 0, obody = 0;
    if (who < 0 || !get || !reset || !LooksNow(who, &sex, &head, &body)) return;
    if (get(who, &osex, &ohead, &obody) != 1) {
        MessageBoxW(dlg, TR(L"No original look is kept for them yet."), TR(L"Reset to original"),
                    MB_OK | MB_ICONINFORMATION);
        return;
    }
    bool sexChanges = osex != sex && (osex == 0 || osex == 1) && LooksProc(kGenderDll, "VF1Gender_ResetSex") != 0;
    bool skin = LooksProc(L"vf1skin.dll", "VF1Skin_ToneReset") != 0 || LooksProc(L"vf1skin.dll", "VF1Skin_Reset") != 0;
    wchar_t name[VF1_NAME_BOX_BYTES + 8], text[6000], part[1200];
    wcscpy_s(name, VF1_NAME_BOX_BYTES + 8, LooksName(who));
    swprintf(text, 6000, WholeNameFormat(TR(L"Reset %.40ls to their original look?")), name);
    LooksCat(text, 6000, L"\n\n");
    if (sexChanges && skin)
        swprintf(part, 1200, WholeNameFormat(TR(L"Head %d, body %d, and sex %ls -- the look %.40ls had when the patcher first saw them. Gender presentation is turned off, and the skin tone goes back to the birth tone.")),
                 ohead, obody, SexWordLower(osex), name);
    else if (sexChanges)
        swprintf(part, 1200, WholeNameFormat(TR(L"Head %d, body %d, and sex %ls -- the look %.40ls had when the patcher first saw them. Gender presentation is turned off.")),
                 ohead, obody, SexWordLower(osex), name);
    else if (skin)
        swprintf(part, 1200, WholeNameFormat(TR(L"Head %d, body %d -- the look %.40ls had when the patcher first saw them. Gender presentation is turned off, and the skin tone goes back to the birth tone.")),
                 ohead, obody, name);
    else
        swprintf(part, 1200, WholeNameFormat(TR(L"Head %d, body %d -- the look %.40ls had when the patcher first saw them. Gender presentation is turned off.")),
                 ohead, obody, name);
    LooksCat(text, 6000, part);
    if (sexChanges) {
        wchar_t rest[4000];
        SexParagraphs(rest, 4000, name, LooksPregnant(who));
        LooksCat(text, 6000, L"\n\n");
        LooksCat(text, 6000, rest);
    }
    if (!LooksAsk(dlg, text, TR(L"Reset to original")) || LooksSelected(dlg) != who) return;
    int done = reset(who);
    if (done == 0) LooksRefused(dlg, TR(L"Reset to original"));
    else if (done == -1)
        MessageBoxW(dlg, TR(L"No original look is kept for them yet."), TR(L"Reset to original"),
                    MB_OK | MB_ICONINFORMATION);
}

// The Looks area's controls (y = its top): 66 units high.
static void LooksTemplate(Template &t, int y) {
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Item(BUTTON, BS_GROUPBOX, 6, y, 328, 66, -1, TR_N(L"Looks of the person picked above"));
    t.Item(STATIC, SS_LEFT, 14, y + 16, 130, 12, ID_VC_SEXNOW, L"");
    t.Item(BUTTON, push, 150, y + 13, 132, 16, ID_VC_CHANGESEX, TR_N(L"Change sex..."));
    t.Item(BUTTON, BS_AUTOCHECKBOX | WS_TABSTOP, 14, y + 32, 312, 12, ID_VC_PRESENT,
           TR_N(L"Gender presentation: use the other sex's look"));
    t.Item(BUTTON, push, 14, y + 46, 132, 16, ID_VC_RESET, TR_N(L"Reset to original"));
}

// The Looks area's clicks: true when `id` was one of its controls. Each refreshes the list and the area.
static bool LooksCommand(HWND dlg, int id) {
    if (id == ID_VC_CHANGESEX) ChangeSexClicked(dlg);
    else if (id == ID_VC_PRESENT) PresentationClicked(dlg);
    else if (id == ID_VC_RESET) ResetClicked(dlg);
    else return false;
    HWND list = GetDlgItem(dlg, ID_VC_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    FillVillagerList(dlg);
    if (sel > 0) SendMessageW(list, LB_SETCURSEL, sel, 0);
    int who = LooksSelected(dlg);
    if (who >= 0) {
        SetDlgItemInt(dlg, ID_VC_HEAD, *Head(who), FALSE);
        SetDlgItemInt(dlg, ID_VC_BODY, *Body(who), FALSE);
    }
    ShowLooks(dlg);
    return true;
}
