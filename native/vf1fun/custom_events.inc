// ---------------------------------------------------------------- Custom Events, Content Filters (custom_events.inc)
// The Virtual Villagers patcher's Custom Island Events, content filters and Scrolling Popups, for Virtual Families'
// Random Events (patcher/vf1_custom_events.py is the format, its checks and the compiler; this file only reads what
// the patcher compiled).
//
// CONTENT FILTERS (setting ContentFilters; settings.ini [ContentFilters] F01..F28 = 1 for a ticked filter). The game's
// own events whose words touch a ticked filter (StockEventFilters, the patcher's STOCK_EVENT_FILTERS bit for bit;
// tests/test_custom_events.py compares them) are taken out of CIslandEvents::mEventList (0x502090) once, before the
// first Random Event can happen. The chooser 0x41B1F0 skips an empty entry (the same rule Pick an Event uses), so the
// natural draw, Roll the Dice and Pick an Event never show them; the destructor 0x41A940 skips an empty entry too.
// The list is not saved (Island state is not saved), so nothing in a save changes. The filtered events' objects are
// kept here, never freed. The patcher already left out the custom events and outcomes a ticked filter keeps out.
//
// CUSTOM EVENTS (setting CustomEvents): "Custom Events.dat" beside this DLL. The Upgrades menu's "Custom Events..."
// lists them; the one picked plays as soon as the store's windows close, for Pick an Event's price ($2,000; free with
// Free and Guaranteed Cheats). A custom event is never part of the game's random draw, so the game's own events keep
// exactly their odds. Its popups are this DLL's own windows whose text box scrolls: no text is ever cut.
// The event's person ({name}, "person" effects) is a family member at home, drawn with this DLL's own random numbers,
// as are an outcome among several and an amount "5 to 50": the game's rand() is never called more often.
// Effects (EFFECT_CODES): only what the game's own events or the patcher's proven cheats already do, through the same
// code: MoneyAdjust, FoodAdjust (clamps at 0), the Villager Cheats' stat fields (kept in 0..100; health never below
// 1, so no event kills), SetSymptom 2 / 6 (the Power Failure's and Allergy Season's), CureVillager, PromoteVillager
// (Professional Career Training's AdvanceCareer, only someone with a career), SpawnMess (The Blowing Trash's slots),
// SpawnWeedsInYard (The Free Lawn Service's), CleanHouse / CleanGarden (Housekeeping / Landscaping Services).

// Each stock event's filters as bits (bit k = F(k+1)); 0 for every event not listed.
static unsigned StockEventFilters(int index) {
    switch (index) {
    case 17: return 0x00400040u;   // "How've you been?" (Sam): F07, F23
    case 18: return 0x00008000u;   // "Remember me?": F16
    case 37: return 0x00100000u;   // The Earthquake: F21
    case 40: return 0x00000080u;   // Allergy Season: F08
    case 49: return 0x00040000u;   // The Little Visitor (boy): F19
    case 50: return 0x00040000u;   // The Little Visitor (girl): F19
    case 68: return 0x00000080u;   // The Power Failure: F08
    }
    return 0;
}
static unsigned gContentFilters;              // bit k = filter F(k+1) ticked
static void *gFilteredEvents[72];             // the stock events the filters took out of the list
static bool gStockFiltersApplied;

static void ReadContentFilters() {
    gContentFilters = 0;
    if (!SettingOn(L"ContentFilters", false)) return;
    for (int k = 0; k < 28; ++k) {
        wchar_t key[8];
        swprintf(key, 8, L"F%02d", k + 1);
        if (GetPrivateProfileIntW(L"ContentFilters", key, 0, SettingsPath) == 1) gContentFilters |= 1u << k;
    }
}

// Once the game has built its event list (its CRT initializer 0x419EE0 runs before theGame::Init): a filtered event's
// entry is emptied. Called at startup and, until it has run, every frame.
static void ApplyStockContentFilters() {
    if (gStockFiltersApplied || !gContentFilters) return;
    for (int i = 1; i <= kIslandEventCount; ++i)
        if (!IslandEventList[i]) return;      // not built yet
    gStockFiltersApplied = true;
    for (int i = 1; i <= kIslandEventCount; ++i) {
        if (StockEventFilters(i) & gContentFilters) {
            gFilteredEvents[i] = IslandEventList[i];
            IslandEventList[i] = 0;
        }
    }
}

// ---- the compiled events
struct CeEffect { int code, a, b, target; };
struct CeOutcome { int weight, next, effectCount; wchar_t *result; CeEffect *effects; };
struct CeChoice { wchar_t *label; int outcomeCount; CeOutcome *outcomes; };
struct CePage { wchar_t *text; int choiceCount; CeChoice *choices; };
// kind: CE_KIND_POPUP, or CE_KIND_EMAIL (an e-mail in the family's inbox; its Subject/To/From, 0 or "": the defaults)
struct CeEvent { wchar_t *title; bool risky; int pageCount; CePage *pages; int kind; wchar_t *subject, *to, *from; };
enum { CE_KIND_POPUP = 1, CE_KIND_EMAIL = 2 };
enum { CE_MAX_EVENTS = 200, CE_MAX_PAGES = 32, CE_MAX_CHOICES = 4, CE_MAX_OUTCOMES = 8, CE_MAX_EFFECTS = 16 };
enum { CE_MONEY = 1, CE_FOOD, CE_FOOD_SET, CE_HAPPINESS, CE_HEALTH, CE_ENERGY, CE_FED, CE_SICK, CE_CURE, CE_PROMOTE,
       CE_HOUSE_MESS, CE_WEEDS, CE_CLEAN_HOUSE, CE_CLEAN_YARD };
// More Events' own effects (more_events.inc; vf1_more_events.MORE_CODES). A player's Custom Events.dat can never hold
// them: the reader stops at a code past CE_CLEAN_YARD.
enum { CE_COLLECTIBLE = CE_CLEAN_YARD + 1, CE_TRAY_ITEM, CE_REMOVE_SOCK, CE_GROUP, CE_WEATHER };
enum { CE_TARGET_PERSON = 0, CE_TARGET_EVERYONE = 1, CE_TARGET_OTHERS = 2 };
static bool gCeMore;                          // a More Events event is playing (more_events.inc)
struct CeEffect;
static void MeApplyHouse(const CeEffect &x);   // more_events.inc
static CeEvent gCustomEvents[CE_MAX_EVENTS];
static int gCustomEventCount;
static bool gCustomEventsLoaded;
static int gCustomPending;                    // the custom event (1-based) to play once the store's windows close
static int gCeEmailWaiting;                   // a custom e-mail (1-based) in the inbox, played when it is opened

// A field of a compiled line, unescaped ("\n" becomes a line break the text box shows), as a new wide string.
static wchar_t *CeText(const char *s, int n) {
    char *u = (char *)malloc((size_t)n * 2 + 1);
    if (!u) return 0;
    int m = 0;
    for (int i = 0; i < n; ++i) {
        if (s[i] == '\\' && i + 1 < n) {
            char c = s[++i];
            if (c == 'n') { u[m++] = '\r'; u[m++] = '\n'; }
            else if (c == 't') u[m++] = ' ';
            else u[m++] = c;
        } else {
            u[m++] = s[i];
        }
    }
    int w = MultiByteToWideChar(CP_UTF8, 0, u, m, 0, 0);
    wchar_t *out = (wchar_t *)malloc(((size_t)w + 1) * sizeof(wchar_t));
    if (out) { MultiByteToWideChar(CP_UTF8, 0, u, m, out, w); out[w] = 0; }
    free(u);
    return out;
}

// Splits a line at its tabs: returns the number of fields (at most `max`).
static int CeFields(char *line, char **field, int *len, int max) {
    int k = 0;
    char *p = line;
    while (k < max) {
        char *tab = strchr(p, '\t');
        field[k] = p;
        len[k] = tab ? (int)(tab - p) : (int)strlen(p);
        ++k;
        if (!tab) break;
        p = tab + 1;
    }
    return k;
}

// Reads the whole file; an event that is not complete or breaks a limit stops the reading (the earlier ones stay).
static void LoadCustomEvents() {
    if (gCustomEventsLoaded) return;
    gCustomEventsLoaded = true;
    InitSettingsPath();
    wchar_t path[MAX_PATH];
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash) return;
    wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"Custom Events.dat");
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (f == INVALID_HANDLE_VALUE) return;
    DWORD size = GetFileSize(f, 0), got = 0;
    char *data = size != INVALID_FILE_SIZE && size < (64u << 20) ? (char *)malloc(size + 1) : 0;
    bool read = data && ReadFile(f, data, size, &got, 0) && got == size;
    CloseHandle(f);
    if (!read) { free(data); return; }
    data[size] = 0;
    char *line = data, *field[8];
    int len[8];
    bool header = false;
    int version = 0;
    CeEvent *ev = 0;
    CePage *page = 0;
    CeChoice *choice = 0;
    CeOutcome *outcome = 0;
    int pages = 0, choices = 0, outcomes = 0, effects = 0;   // how many of each the current parent still expects
    bool bad = false;
    while (*line && !bad) {
        char *end = strchr(line, '\n');
        char *next = end ? end + 1 : line + strlen(line);
        if (end) { *end = 0; if (end > line && end[-1] == '\r') end[-1] = 0; }
        int n = CeFields(line, field, len, 8);
        char kind = len[0] == 1 ? field[0][0] : 0;
        if (!header) {
            // version 2 (Kind: Email and its Subject / To / From); a version 1 file is read as popups
            version = n == 2 && len[0] == 5 && strncmp(field[0], "VF1CE", 5) == 0 ? atoi(field[1]) : 0;
            header = version == 1 || version == 2;
            if (!header) bad = true;
        } else if (kind == 'E' && n == (version == 2 ? 8 : 4) && !pages && !choices && !outcomes && !effects
                   && gCustomEventCount < CE_MAX_EVENTS) {
            int count = atoi(field[3]);
            if (count < 1 || count > CE_MAX_PAGES) { bad = true; break; }
            ev = &gCustomEvents[gCustomEventCount];
            ev->title = CeText(field[1], len[1]);
            ev->risky = field[2][0] == '1';
            ev->pageCount = 0;
            ev->pages = (CePage *)calloc(count, sizeof(CePage));
            ev->kind = version == 2 && atoi(field[4]) == CE_KIND_EMAIL ? CE_KIND_EMAIL : CE_KIND_POPUP;
            ev->subject = version == 2 ? CeText(field[5], len[5]) : 0;
            ev->to = version == 2 ? CeText(field[6], len[6]) : 0;
            ev->from = version == 2 ? CeText(field[7], len[7]) : 0;
            pages = count;
            if (!ev->title || !ev->pages || (version == 2 && (!ev->subject || !ev->to || !ev->from))) bad = true;
        } else if (kind == 'P' && n == 3 && ev && pages && !choices && !outcomes && !effects) {
            int count = atoi(field[2]);
            if (count < 0 || count > CE_MAX_CHOICES) { bad = true; break; }
            page = &ev->pages[ev->pageCount++];
            --pages;
            page->text = CeText(field[1], len[1]);
            page->choices = count ? (CeChoice *)calloc(count, sizeof(CeChoice)) : 0;
            page->choiceCount = 0;
            choices = count;
            if (!page->text || (count && !page->choices)) bad = true;
        } else if (kind == 'C' && n == 3 && page && choices && !outcomes && !effects) {
            int count = atoi(field[2]);
            if (count < 1 || count > CE_MAX_OUTCOMES) { bad = true; break; }
            choice = &page->choices[page->choiceCount++];
            --choices;
            choice->label = CeText(field[1], len[1]);
            choice->outcomes = (CeOutcome *)calloc(count, sizeof(CeOutcome));
            choice->outcomeCount = 0;
            outcomes = count;
            if (!choice->label || !choice->outcomes) bad = true;
        } else if (kind == 'O' && n == 5 && choice && outcomes && !effects) {
            int count = atoi(field[3]);
            if (count < 0 || count > CE_MAX_EFFECTS) { bad = true; break; }
            outcome = &choice->outcomes[choice->outcomeCount++];
            --outcomes;
            outcome->weight = atoi(field[1]);
            outcome->next = atoi(field[2]);
            outcome->result = CeText(field[4], len[4]);
            outcome->effects = count ? (CeEffect *)calloc(count, sizeof(CeEffect)) : 0;
            outcome->effectCount = 0;
            effects = count;
            if (outcome->weight < 1 || outcome->next < -1 || outcome->next >= CE_MAX_PAGES || !outcome->result
                || (count && !outcome->effects))
                bad = true;
        } else if (kind == 'X' && n == 5 && outcome && effects) {
            CeEffect *x = &outcome->effects[outcome->effectCount++];
            --effects;
            x->code = atoi(field[1]); x->a = atoi(field[2]); x->b = atoi(field[3]); x->target = atoi(field[4]);
            if (x->code < CE_MONEY || x->code > CE_CLEAN_YARD) bad = true;
        } else if (n == 1 && len[0] == 0) {
            // a blank line
        } else {
            bad = true;
        }
        if (!bad && ev && !pages && !choices && !outcomes && !effects) { ++gCustomEventCount; ev = 0; }
        line = next;
    }
    free(data);
    // an outcome's next page must be one of its event's pages: an event that breaks it is dropped (with the rest)
    for (int e = 0; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        for (int p = 0; p < v.pageCount; ++p)
            for (int c = 0; c < v.pages[p].choiceCount; ++c)
                for (int o = 0; o < v.pages[p].choices[c].outcomeCount; ++o)
                    if (v.pages[p].choices[c].outcomes[o].next >= v.pageCount) { gCustomEventCount = e; return; }
    }
}

// ---- this DLL's own random numbers (never the game's rand())
static unsigned gCeSeed;
static unsigned CeRandom(unsigned n) {    // 0..n-1
    if (!gCeSeed) {
        LARGE_INTEGER t;
        QueryPerformanceCounter(&t);
        gCeSeed = (unsigned)t.LowPart ^ GetTickCount() ^ 0x9E3779B9u;
        if (!gCeSeed) gCeSeed = 1;
    }
    gCeSeed ^= gCeSeed << 13; gCeSeed ^= gCeSeed >> 17; gCeSeed ^= gCeSeed << 5;
    return n ? gCeSeed % n : 0;
}

static int CeAmount(const CeEffect &x) { return x.a + (int)CeRandom((unsigned)(x.b - x.a + 1)); }

static int ClampStat(int v, int low) { return v < low ? low : v > 100 ? 100 : v; }

// One effect on one family member at home.
static void CeApplyToVillager(const CeEffect &x, int i) {
    switch (x.code) {
    case CE_HAPPINESS: *Stat(i, STAT_HAPPINESS) = ClampStat(*Stat(i, STAT_HAPPINESS) + x.a, 0); break;
    case CE_HEALTH: *Stat(i, STAT_HEALTH) = ClampStat(*Stat(i, STAT_HEALTH) + x.a, 1); break;   // never kills
    case CE_ENERGY: *Stat(i, STAT_ENERGY) = ClampStat(*Stat(i, STAT_ENERGY) + x.a, 0); break;
    case CE_FED: *Stat(i, STAT_HUNGER) = ClampStat(*Stat(i, STAT_HUNGER) - x.a, 1); break;      // Fed = 100 - hunger
    case CE_SICK: if (x.a == 2 || x.a == 6) SetSymptom(Villager(i) + 0x2AD4, x.a); break;
    case CE_CURE: CureVillager(i); break;
    case CE_PROMOTE: if (HasCareer(i)) PromoteVillager(i); break;
    }
}

static void CeApply(const CeEffect &x, int person) {
    switch (x.code) {
    case CE_MONEY: MoneyAdjust(Money, (float)CeAmount(x), false); return;
    case CE_FOOD: FoodAdjust(Food, CeAmount(x)); return;
    case CE_FOOD_SET: FoodAdjust(Food, x.a - *Food); return;
    case CE_HOUSE_MESS:
        for (int k = 0; k < x.a && k < 15; ++k) {
            int c = gMessCycle++;
            int type = c % 3 == 0 ? 0x8E + c / 3 % 3 : c % 3 == 1 ? 0x7E + c / 3 % 6 : 0x84 + c / 3 % 4;
            int counter = c % 3 == 0 ? 0x704 : c % 3 == 1 ? 0x6F8 : 0x700;
            if (!SpawnMess(type, counter, 7)) break;
        }
        return;
    case CE_WEEDS: {   // "3 to 6" (More Events) is a random count; a custom event's is its one number
        int n = x.b > x.a ? CeAmount(x) : x.a;
        SpawnWeedsInYard(Collectables, n < 1 ? 1 : n > 15 ? 15 : n);
        return;
    }
    case CE_CLEAN_HOUSE: CleanHouse(); return;
    case CE_CLEAN_YARD: CleanGarden(); return;
    case CE_COLLECTIBLE: case CE_TRAY_ITEM: case CE_REMOVE_SOCK: case CE_GROUP: case CE_WEATHER:
        MeApplyHouse(x);   // more_events.inc
        return;
    }
    if (x.target == CE_TARGET_EVERYONE || x.target == CE_TARGET_OTHERS) {
        for (int i = 0; i < VillagerSlots; ++i)
            if (VillagerPresent(i) && (x.target == CE_TARGET_EVERYONE || (i != person && !Villager(i)[0x13578])))
                CeApplyToVillager(x, i);   // "others" (More Events): the rest of the family at home
    } else if (person >= 0 && VillagerPresent(person)) {
        CeApplyToVillager(x, person);
    }
}

static const wchar_t *MeToken(const wchar_t *p, int person, size_t *used, wchar_t *buf, int cap);   // more_events.inc

// "{name}" becomes the person's name (or "someone" with nobody at home); a new string the caller frees. While a More
// Events event plays, its other names too ({family}, {he}, {his}, {him}, {himself} and their capitals: MeToken).
static wchar_t *CeWithName(const wchar_t *text, int person) {
    const wchar_t *name = person >= 0 ? NameW((const char *)(Villager(person) + 0x2A44), 0x19) : TR(L"someone");
    wchar_t who[128];
    wcscpy_s(who, 128, name ? name : L"");
    size_t n = wcslen(text), w = wcslen(who), count = 0;
    for (const wchar_t *p = wcschr(text, L'{'); p; p = wcschr(p + 1, L'{')) ++count;
    size_t room = 2 * n + count * 128 + 1;   // a More Events line break is shown as CR LF
    wchar_t *out = (wchar_t *)malloc(room * sizeof(wchar_t));
    if (!out) return 0;
    wchar_t *o = out;
    for (const wchar_t *p = text; *p;) {
        size_t used = 0;
        wchar_t word[128];
        const wchar_t *more = gCeMore && *p == L'{' ? MeToken(p, person, &used, word, 128) : 0;
        if (wcsncmp(p, L"{name}", 6) == 0) { wcscpy_s(o, w + 1, who); o += w; p += 6; }
        else if (more) { size_t k = wcslen(more); wcscpy_s(o, room - (o - out), more); o += k; p += used; }
        else if (gCeMore && *p == L'\n' && (p == text || p[-1] != L'\r')) { *o++ = L'\r'; *o++ = *p++; }
        else *o++ = *p++;
    }
    *o = 0;
    return out;
}

// ---- the event's popup: the title, a scrolling text box, up to four choice buttons (or one OK)
enum { ID_CE_TEXT = 860, ID_CE_CHOICE1, ID_CE_CHOICE2, ID_CE_CHOICE3, ID_CE_CHOICE4, ID_CE_LIST, ID_CE_PLAY,
       ID_CE_NOTE };
struct CePopup { const wchar_t *title; const wchar_t *text; const CePage *page; const wchar_t *labels[4]; };
// page 0: only OK; labels: the choices' words as shown (More Events: translated, with the person's names)

static INT_PTR CALLBACK CePopupProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_INITDIALOG: {
        const CePopup *p = (const CePopup *)lp;
        SetWindowTextW(dlg, p->title);
        SetDlgItemTextW(dlg, ID_CE_TEXT, p->text);
        int choices = p->page ? p->page->choiceCount : 0;
        bool labelled = choices > 0 && p->page->choices[0].label[0];
        for (int k = 0; k < 4; ++k) {
            HWND b = GetDlgItem(dlg, ID_CE_CHOICE1 + k);
            if (labelled && k < choices) SetWindowTextW(b, p->labels[k] ? p->labels[k] : p->page->choices[k].label);
            else ShowWindow(b, SW_HIDE);
        }
        ShowWindow(GetDlgItem(dlg, IDOK), labelled ? SW_HIDE : SW_SHOW);
        SetFocus(GetDlgItem(dlg, labelled ? ID_CE_CHOICE1 : IDOK));
        return FALSE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) >= ID_CE_CHOICE1 && LOWORD(wp) <= ID_CE_CHOICE4) EndDialog(dlg, LOWORD(wp) - ID_CE_CHOICE1);
        else if (LOWORD(wp) == IDOK && IsWindowVisible(GetDlgItem(dlg, IDOK))) EndDialog(dlg, 0);
        return TRUE;
    case WM_CLOSE:
        if (IsWindowVisible(GetDlgItem(dlg, IDOK))) EndDialog(dlg, 0);   // a question waits for its answer
        return TRUE;
    }
    return FALSE;
}

static Template &CustomEventPopupTemplate() {
    static Template t;
    t.Begin(TR_N(L"Custom Event"), 320, 250);
    // The text box scrolls (Scrolling Popups): any amount of text, never cut.
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 10, 300, 150,
           ID_CE_TEXT, L"");
    for (int k = 0; k < 4; ++k)
        t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 166 + 18 * k, 300, 16, ID_CE_CHOICE1 + k, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 235, 228, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}

static int CeShowPopup(const wchar_t *title, const wchar_t *text, int person, const CePage *page) {
    // More Events' words are the patches' own text: translated here (TR_N marked them in more_events_data.inc)
    if (gCeMore) { title = Tr(title); text = Tr(text); }
    wchar_t *shown = CeWithName(text, person);
    CePopup p = { title, shown ? shown : text, page, { 0, 0, 0, 0 } };
    wchar_t *labels[4] = { 0, 0, 0, 0 };
    for (int k = 0; gCeMore && page && k < page->choiceCount && k < 4; ++k)
        p.labels[k] = labels[k] = CeWithName(Tr(page->choices[k].label), person);
    INT_PTR r = DialogBoxIndirectParamW(Module, CustomEventPopupTemplate().Get(), GameWindow(), CePopupProc, (LPARAM)&p);
    free(shown);
    for (int k = 0; k < 4; ++k) free(labels[k]);
    return r < 0 ? 0 : (int)r;
}

static int CeRollOutcome(const CeChoice &c) {
    int total = 0;
    for (int o = 0; o < c.outcomeCount; ++o) total += c.outcomes[o].weight;
    int roll = (int)CeRandom((unsigned)total);
    for (int o = 0; o < c.outcomeCount; ++o) {
        roll -= c.outcomes[o].weight;
        if (roll < 0) return o;
    }
    return c.outcomeCount - 1;
}

// A family member at home, by this DLL's own random numbers (-1: nobody).
static int CePickPerson() {
    int present[VillagerSlots], n = 0;
    for (int i = 0; i < VillagerSlots; ++i) if (VillagerPresent(i)) present[n++] = i;
    return n ? present[CeRandom((unsigned)n)] : -1;
}

// Pick an Event's price: free with Free and Guaranteed Cheats, else x the Prices slider (PickAnEventCost).
static int CustomEventCost() { return PickAnEventCost(); }

// A custom e-mail's head: "From:", "To:" and "Subject:" lines above its first page (a new string, or 0). Left blank,
// To: is the family ("The <family name> Family"), From: "Your Neighbors" and the subject the event's title.
static wchar_t *CeEmailText(const CeEvent &ev, const wchar_t *text, int person) {
    const wchar_t *from = ev.from && ev.from[0] ? ev.from : TR(L"Your Neighbors");
    const wchar_t *to = ev.to && ev.to[0] ? ev.to : TR(L"The {family} Family");
    const wchar_t *subject = ev.subject && ev.subject[0] ? ev.subject : ev.title;
    bool more = gCeMore;
    gCeMore = true;                              // the default To:'s {family} (MeToken); the page's text is left as is
    wchar_t *named = CeWithName(to, person);
    gCeMore = more;
    if (named) to = named;
    size_t n = wcslen(TR(L"From: %ls\r\nTo: %ls\r\nSubject: %ls\r\n\r\n%ls")) + wcslen(from) + wcslen(to)
               + wcslen(subject) + wcslen(text) + 1;
    wchar_t *head = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (head) swprintf(head, n, TR(L"From: %ls\r\nTo: %ls\r\nSubject: %ls\r\n\r\n%ls"), from, to, subject, text);
    free(named);
    return head;
}

// The event, page by page (an e-mail's first page with its head, its subject as the title).
static void PlayCustomPages(const CeEvent &ev) {
    int person = CePickPerson();
    bool email = ev.kind == CE_KIND_EMAIL;
    const wchar_t *title = email && ev.subject && ev.subject[0] ? ev.subject : ev.title;
    int page = 0;
    for (int steps = 0; page >= 0 && page < ev.pageCount && steps < CE_MAX_PAGES; ++steps) {
        const CePage &p = ev.pages[page];
        wchar_t *head = email && steps == 0 ? CeEmailText(ev, p.text, person) : 0;
        int pick = CeShowPopup(title, head ? head : p.text, person, &p);
        free(head);
        page = -1;
        if (pick < 0 || pick >= p.choiceCount) break;
        const CeChoice &c = p.choices[pick];
        const CeOutcome &o = c.outcomes[CeRollOutcome(c)];
        for (int k = 0; k < o.effectCount; ++k) CeApply(o.effects[k], person);
        if (o.result[0]) CeShowPopup(title, o.result, person, 0);
        page = o.next;
    }
}

// The game's own e-mail queue (theGameState; family.inc has the same two): an island-event e-mail is type 1 (the
// main scene queues it with 1 at 0x44531D and opens it through FireEmailEvent at 0x44507D, where the type is 1).
typedef void (__thiscall *CeQueueMailFn)(void *state, int type);
typedef bool (__thiscall *CeMailQueuedFn)(void *state, int type);
static const CeQueueMailFn CeQueueMail = (CeQueueMailFn)0x424500;
static const CeMailQueuedFn CeMailQueued = (CeMailQueuedFn)0x424030;
enum { CE_EVENT_MAIL = 1 };

// After the store's windows have closed (with the game out of fullscreen): a popup event plays now; an e-mail is
// put in the family's inbox (the game's own event e-mail) and plays when the player opens it (CeOpenWaitingEmail).
static void PlayCustomEvent(int index) {
    if (index < 0 || index >= gCustomEventCount) return;
    const CeEvent &ev = gCustomEvents[index];
    int cost = CustomEventCost();
    MoneyAdjust(Money, (float)-cost, false);
    if (ev.kind == CE_KIND_EMAIL) {
        gCeEmailWaiting = index + 1;
        void *state = GameStateGet();
        if (state && !CeMailQueued(state, CE_EVENT_MAIL)) CeQueueMail(state, CE_EVENT_MAIL);
        Message(GameWindow(), TR(L"The e-mail is in the family's inbox. Open it to read it."));
        return;
    }
    PlayCustomPages(ev);
}

// The main scene opens an event e-mail (more_events.inc's FireEmailEvent hook): true when it was the waiting custom
// e-mail, played now; false lets the game (or More Events) choose as always.
static bool CeOpenWaitingEmail() {
    int index = gCeEmailWaiting - 1;
    gCeEmailWaiting = 0;
    if (index < 0 || index >= gCustomEventCount) return false;
    LeaveFullscreen windowed;   // its popups are this DLL's own windows
    PlayCustomPages(gCustomEvents[index]);
    return true;
}

// ---- the list on the Upgrades menu
static INT_PTR CALLBACK CustomEventsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        HWND list = GetDlgItem(dlg, ID_CE_LIST);
        for (int i = 0; i < gCustomEventCount; ++i) {
            wchar_t label[200];       // "Email Event: <title>" / "Popup Event: <title>", as Pick an Event's lines
            swprintf(label, 200, L"%ls: %ls", gCustomEvents[i].kind == CE_KIND_EMAIL ? TR(L"Email Event")
                                                                                    : TR(L"Popup Event"),
                     gCustomEvents[i].title);
            int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)label);
            if (row >= 0) SendMessageW(list, LB_SETITEMDATA, row, i);
        }
        SendMessageW(list, LB_SETCURSEL, 0, 0);
        wchar_t s[400];
        if (gCustomEventCount)
            swprintf(s, 400, TR(L"Your own events, from the patcher's Custom Events folder. The picked one happens as "
                                L"soon as the store closes. Price: $%d."), CustomEventCost());
        else
            wcscpy_s(s, 400, TR(L"No custom events yet. Write them in the patcher's Custom Events folder (see the "
                                L"example file there), then click Enable/Disable Patches."));
        SetDlgItemTextW(dlg, ID_CE_NOTE, s);
        EnableWindow(GetDlgItem(dlg, ID_CE_PLAY), gCustomEventCount > 0);
        return TRUE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == ID_CE_PLAY || (LOWORD(wp) == ID_CE_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            HWND list = GetDlgItem(dlg, ID_CE_LIST);
            int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            if (row < 0) break;
            int index = (int)SendMessageW(list, LB_GETITEMDATA, row, 0);
            if (index < 0 || index >= gCustomEventCount) break;
            wchar_t s[400];
            if (CurrentMoney() < CustomEventCost()) {
                swprintf(s, 400, TR(L"A custom event costs $%d, and you don't have enough money."), CustomEventCost());
                Message(dlg, s);
                break;
            }
            swprintf(s, 400, TR(L"%.80ls\n\nPlay this event for $%d? It happens as soon as the store closes."),
                     gCustomEvents[index].title, CustomEventCost());
            if (!Confirm(dlg, s)) break;
            // The Virtual Villagers patcher's rule for risky (never crashing) effects: allowed, at the player's own risk.
            if (gCustomEvents[index].risky
                && MessageBoxW(dlg, TR(L"This event can lower health or set the food to 0. Do this at your own risk?"),
                               TR(L"Virtual Families 1 Fun Patcher"),
                               MB_OKCANCEL | MB_DEFBUTTON2 | MB_ICONWARNING) != IDOK)
                break;
            gCustomPending = index + 1;
            EndDialog(dlg, 1);
        } else if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &CustomEventsTemplate() {
    static Template t;
    t.Begin(TR_N(L"Custom Events"), 300, 222);
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 10, 280, 150, ID_CE_LIST, L"");
    t.Item(STATIC, SS_LEFT, 10, 164, 280, 32, ID_CE_NOTE, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 10, 200, 90, 16, ID_CE_PLAY, TR_N(L"Play This Event"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 215, 200, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}

// True when an event was picked (the Upgrades menu then closes).
static bool ShowCustomEvents(HWND owner) {
    LoadCustomEvents();
    return DialogBoxIndirectParamW(Module, CustomEventsTemplate().Get(), owner, CustomEventsProc, 0) == 1;
}
