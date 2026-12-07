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

// A filtered event's entry is emptied, once. The game builds its event list only on the first CIslandEvents::Get
// (0x41B170, which runs the constructor 0x419EE0), not at startup, so the list is built here first
// (IslandEventListReady, events.inc): the filters hold from the very first Random Event. Called at startup and,
// until it has run, every frame.
static void ApplyStockContentFilters() {
    if (gStockFiltersApplied || !gContentFilters || !IslandEventListReady()) return;
    for (int i = 1; i <= kIslandEventCount; ++i)
        if (!IslandEventList[i]) return;      // not the list this DLL knows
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
struct CeEvent { wchar_t *title; bool risky; int pageCount; CePage *pages; };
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
    char *line = data, *field[6];
    int len[6];
    bool header = false;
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
        int n = CeFields(line, field, len, 6);
        char kind = len[0] == 1 ? field[0][0] : 0;
        if (!header) {
            header = n == 2 && len[0] == 5 && strncmp(field[0], "VF1CE", 5) == 0 && atoi(field[1]) == 1;
            if (!header) bad = true;
        } else if (kind == 'E' && n == 4 && !pages && !choices && !outcomes && !effects
                   && gCustomEventCount < CE_MAX_EVENTS) {
            int count = atoi(field[3]);
            if (count < 1 || count > CE_MAX_PAGES) { bad = true; break; }
            ev = &gCustomEvents[gCustomEventCount];
            ev->title = CeText(field[1], len[1]);
            ev->risky = field[2][0] == '1';
            ev->pageCount = 0;
            ev->pages = (CePage *)calloc(count, sizeof(CePage));
            pages = count;
            if (!ev->title || !ev->pages) bad = true;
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
    // Clamp Max Money and Food (features.inc): never past the maximum, never wrapped (the owner, 2026-12-04)
    case CE_MONEY: MoneyAdjust(Money, (float)CeAmount(x), false); if (gClampResources) ClampResources(); return;
    case CE_FOOD: if (gClampResources) AddFoodSaturating(CeAmount(x)); else FoodAdjust(Food, CeAmount(x)); return;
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

// ---- every outcome's effect lines (the VV way; the owner, 2026-12-05: "Like VV: on every outcome")
// The Virtual Villagers patcher shows every island-event outcome with one automatic line per effect under its own
// words, its exact amount written out (VVFP-ref origin/main native/vvfp_story_upgrades/story_graph.inc
// CG_AUTO_LINES: "<R> gains <N> health.", "The village gains <N> food.", "Everyone celebrates."), and "(no effect)"
// when nothing changes; only a food / tech line whose amount the text already states as "(award)" is hidden, and
// Virtual Families events have no "(award)". These are the same lines for a family: generated, never new event text.
// Each is translated by its own key; {name} (and More Events' pronouns) are filled as the event's words are.
enum { CE_LINE_GAIN = 0, CE_LINE_LOSE = 1 };
// One line holds at most CE_LINE_CAP characters (a longer translation is cut there, never written past); an outcome's
// lines (CE_MAX_EFFECTS of them, each with its new line) always fit in CE_LINES_CAP.
enum { CE_LINE_CAP = 1024, CE_LINES_CAP = CE_MAX_EFFECTS * (CE_LINE_CAP + 1) + 1 };
// The table lines are printf formats (tools/vf1_patch_text.py FORMAT_TABLES: vf1tr.dll writes a plain '%' of their
// translation as "%%").
static const wchar_t *const gCeStatLines[4][3][2] = {   // [happiness, health, energy, fed][person, everyone, others]
    { { TR_N(L"{name} gains %d happiness."), TR_N(L"{name} loses %d happiness.") },
      { TR_N(L"Everyone gains %d happiness."), TR_N(L"Everyone loses %d happiness.") },
      { TR_N(L"Everyone else gains %d happiness."), TR_N(L"Everyone else loses %d happiness.") } },
    { { TR_N(L"{name} gains %d health."), TR_N(L"{name} loses %d health.") },
      { TR_N(L"Everyone gains %d health."), TR_N(L"Everyone loses %d health.") },
      { TR_N(L"Everyone else gains %d health."), TR_N(L"Everyone else loses %d health.") } },
    { { TR_N(L"{name} gains %d energy."), TR_N(L"{name} loses %d energy.") },
      { TR_N(L"Everyone gains %d energy."), TR_N(L"Everyone loses %d energy.") },
      { TR_N(L"Everyone else gains %d energy."), TR_N(L"Everyone else loses %d energy.") } },
    { { TR_N(L"{name}'s Fed rises by %d."), TR_N(L"{name}'s Fed falls by %d.") },
      { TR_N(L"Everyone's Fed rises by %d."), TR_N(L"Everyone's Fed falls by %d.") },
      { TR_N(L"Everyone else's Fed rises by %d."), TR_N(L"Everyone else's Fed falls by %d.") } },
};
static const wchar_t *const gCeWhoLines[3][3] = {        // [sick, cure, promote][person, everyone, others]
    { TR_N(L"{name} becomes sick."), TR_N(L"Everyone becomes sick."), TR_N(L"Everyone else becomes sick.") },
    { TR_N(L"{name} is cured."), TR_N(L"Everyone is cured."), TR_N(L"Everyone else is cured.") },
    { TR_N(L"{name} is promoted."), TR_N(L"Everyone with a career is promoted."),
      TR_N(L"Everyone else with a career is promoted.") },
};

// Whether an effect on family members (CeApply's target) reaches anyone now.
static bool CeReachesAnyone(const CeEffect &x, int person) {
    for (int i = 0; i < VillagerSlots; ++i) {
        if (!VillagerPresent(i)) continue;
        bool in = x.target == CE_TARGET_EVERYONE ? true
                : x.target == CE_TARGET_OTHERS ? i != person && !Villager(i)[0x13578]
                : i == person;
        if (in && (x.code != CE_PROMOTE || HasCareer(i))) return true;
    }
    return false;
}

// A line made from `format` and its amount, or copied: cut at `cap`, never written past it.
static void CeLinef(wchar_t *out, int cap, const wchar_t *format, int n) { _snwprintf_s(out, cap, _TRUNCATE, format, n); }
static void CeLineCopy(wchar_t *out, int cap, const wchar_t *s) { wcsncpy_s(out, cap, s, _TRUNCATE); }

// The line for effect `x` with its amount already drawn (x.a), in `out` (empty: the effect changes nothing now).
static void CeEffectLine(const CeEffect &x, int person, wchar_t *out, int cap) {
    out[0] = 0;
    int n = x.a, size = n < 0 ? -n : n;
    int who = x.target == CE_TARGET_EVERYONE ? 1 : x.target == CE_TARGET_OTHERS ? 2 : 0;
    int sign = n < 0 ? CE_LINE_LOSE : CE_LINE_GAIN;
    switch (x.code) {
    case CE_MONEY:
        if (n) CeLinef(out, cap, n > 0 ? TR(L"The family gains $%d.") : TR(L"The family loses $%d."), size);
        return;
    case CE_FOOD:
        if (n) CeLinef(out, cap, n > 0 ? TR(L"The family gains %d food.") : TR(L"The family loses %d food."), size);
        return;
    case CE_FOOD_SET: CeLinef(out, cap, TR(L"The family's food is now %d."), n); return;
    case CE_HAPPINESS: case CE_HEALTH: case CE_ENERGY: case CE_FED: {
        if (!n || !CeReachesAnyone(x, person)) return;
        int stat = x.code == CE_HAPPINESS ? 0 : x.code == CE_HEALTH ? 1 : x.code == CE_ENERGY ? 2 : 3;
        CeLinef(out, cap, Tr(gCeStatLines[stat][who][sign]), size);
        return;
    }
    case CE_SICK: case CE_CURE: case CE_PROMOTE:
        if (x.code == CE_SICK && x.a != 2 && x.a != 6) return;   // CeApplyToVillager's two symptoms only
        if (!CeReachesAnyone(x, person)) return;
        CeLineCopy(out, cap, Tr(gCeWhoLines[x.code == CE_SICK ? 0 : x.code == CE_CURE ? 1 : 2][who]));
        return;
    case CE_HOUSE_MESS: if (n > 0) CeLineCopy(out, cap, TR(L"The house gets messier.")); return;
    case CE_WEEDS: {
        int w = n < 1 ? 1 : n > 15 ? 15 : n;                     // CeApply's own bounds
        if (w == 1) CeLineCopy(out, cap, TR(L"1 weed grows in the yard."));
        else CeLinef(out, cap, TR(L"%d weeds grow in the yard."), w);
        return;
    }
    case CE_CLEAN_HOUSE: CeLineCopy(out, cap, TR(L"The house is cleaned.")); return;
    case CE_CLEAN_YARD: CeLineCopy(out, cap, TR(L"The yard is cleaned.")); return;
    case CE_COLLECTIBLE: CeLineCopy(out, cap, TR(L"A collectible appears in the yard.")); return;
    case CE_TRAY_ITEM: CeLineCopy(out, cap, TR(L"An item is put in the tray.")); return;
    case CE_REMOVE_SOCK:
        if (n == 1) CeLineCopy(out, cap, TR(L"1 sock is picked up."));
        else if (n > 1) CeLinef(out, cap, TR(L"%d socks are picked up."), n);
        return;
    case CE_GROUP:
        CeLineCopy(out, cap, x.a == 1 ? TR(L"Everyone watches TV.") : TR(L"Everyone goes out to the yard."));
        return;
    }
    // CE_WEATHER: Virtual Families 1 has no weather (MeApplyHouse): no line
}

// ---- the Family History log of the event playing (vf1logs.dll's VF1Logs_RandomEventEx): every answer and every effect
// line the popup showed, in English (the log is), each name put in. Begun when an event starts; written once it ends.
typedef void (__cdecl *CeLogFn)(int kind, const wchar_t *title, const wchar_t *choices, int who, const wchar_t *effects,
                                int cost);
enum { CE_LOG_POPUP = 0, CE_LOG_EMAIL = 1, CE_LOG_CUSTOM = 2 };
static wchar_t gCeLogChoices[96];
static wchar_t gCeLogEffects[4096];
static wchar_t *CeWithName(const wchar_t *text, int person);

static void CeLogBegin() { gCeLogChoices[0] = gCeLogEffects[0] = 0; }

static void CeLogChoice(int k) {
    wchar_t letter[16];
    swprintf(letter, 16, gCeLogChoices[0] ? LOG_EN(L", then %c") : LOG_EN(L"%c"), (wchar_t)(L'A' + k));
    wcsncat_s(gCeLogChoices, 96, letter, _TRUNCATE);
}

static void CeLogEffect(const wchar_t *english, int person) {
    if (!LogOn() || !english || !english[0]) return;
    bool was = gTrEnglish;
    gTrEnglish = true;
    wchar_t *named = CeWithName(english, person);
    gTrEnglish = was;
    wcsncat_s(gCeLogEffects, 4096, named ? named : english, _TRUNCATE);
    wcsncat_s(gCeLogEffects, 4096, LOG_EN(L"\n"), _TRUNCATE);
    free(named);
}

static void CeLogEvent(int kind, const wchar_t *title, int person, int cost) {
    CeLogFn log = LogsEvent ? (CeLogFn)GetProcAddress(GetModuleHandleW(L"vf1logs.dll"), "VF1Logs_RandomEventEx") : 0;
    if (log) log(kind, title, gCeLogChoices[0] ? gCeLogChoices : 0, person, gCeLogEffects, cost);
}

// The lines of effects `fx` (n of them, changed in place): each ranged amount (money, food, weeds) drawn once when
// `draw` (else its largest, for the panel's size), so the line says exactly what CeApplyAll then makes. `text` gets
// one line per effect that changes something, or stays empty (cut at `cap`: CE_LINES_CAP always holds them all).
static void CeLinesFor(CeEffect *fx, int n, int person, bool draw, wchar_t *text, int cap) {
    text[0] = 0;
    for (int k = 0; k < n; ++k) {
        CeEffect &x = fx[k];
        bool ranged = x.code == CE_MONEY || x.code == CE_FOOD || x.code == CE_WEEDS;
        if (ranged && x.b != x.a) x.a = draw ? CeAmount(x) : (x.b < 0 ? x.a : x.b);
        if (ranged) x.b = x.a;
        wchar_t line[CE_LINE_CAP];
        CeEffectLine(x, person, line, CE_LINE_CAP);                // before anything is made: who it reaches now
        if (!line[0]) continue;
        if (draw && LogOn()) {                                     // the Family History log: the same line in English
            static wchar_t english[CE_LINE_CAP];
            gTrEnglish = true;
            CeEffectLine(x, person, english, CE_LINE_CAP);
            gTrEnglish = false;
            CeLogEffect(english, person);
        }
        if (text[0]) wcsncat_s(text, cap, L"\n", _TRUNCATE);
        wcsncat_s(text, cap, line, _TRUNCATE);
    }
}

static void CeApplyAll(const CeEffect *fx, int n, int person) {
    for (int k = 0; k < n; ++k) CeApply(fx[k], person);
}

static bool CeEndsNoEffect(const wchar_t *s) {
    const wchar_t *english = TR_N(L"(no effect)");
    const wchar_t *marks[2] = { english, Tr(english) };   // as written, and as translated
    size_t n = wcslen(s);
    while (n && (s[n - 1] == L' ' || s[n - 1] == L'\n' || s[n - 1] == L'\r')) --n;
    for (const wchar_t *m : marks) {
        size_t k = wcslen(m);
        if (k && n >= k && wcsncmp(s + n - k, m, k) == 0) return true;
    }
    return false;
}

// Outcome `o`'s result as shown: its Result text (translated for More Events), then a line for each effect, or
// "(no effect)" when it changes nothing and ends the event (`ends`). With `apply`, its effects are made, each with
// the amount its line says; without, nothing is made and the largest amounts are written (the panel's size).
// A new string, sized to hold all of it (a Result may be MAX_TEXT long), that the caller frees; 0: nothing to show
// (no Result text, no effect, and the event goes on to its next page).
static wchar_t *CeResultText(const CeOutcome &o, int person, bool apply, bool ends) {
    CeEffect fx[CE_MAX_EFFECTS];
    int n = o.effectCount < CE_MAX_EFFECTS ? o.effectCount : CE_MAX_EFFECTS;
    for (int k = 0; k < n; ++k) fx[k] = o.effects[k];
    static wchar_t lines[CE_LINES_CAP];
    CeLinesFor(fx, n, person, apply, lines, CE_LINES_CAP);
    if (apply) CeApplyAll(fx, n, person);
    const wchar_t *words = o.result && o.result[0] ? (gCeMore ? Tr(o.result) : o.result) : L"";
    const wchar_t *tail = lines[0] ? lines : ends && !CeEndsNoEffect(words) ? TR(L"(no effect)") : L"";
    if (apply && !lines[0] && ends) CeLogEffect(LOG_EN(L"(no effect)"), person);
    if (!words[0] && !tail[0]) return 0;
    size_t size = wcslen(words) + 2 + wcslen(tail) + 1;
    wchar_t *text = (wchar_t *)malloc(size * sizeof(wchar_t));
    if (!text) return 0;
    wcscpy_s(text, size, words);
    if (tail[0]) {
        if (words[0]) wcscat_s(text, size, L"\n\n");
        wcscat_s(text, size, tail);
    }
    return text;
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

// ---- the event's popup: the GAME'S OWN Random Event popup (ingame_popup.inc), as the Virtual Villagers patcher shows
// its island events in each game's own dialog (VVFP-ref origin/main native/shared/one_popup.h): one popup per event,
// in the game's own fonts and art; each answer's outcome replaces the text in it, a next page brings its answers
// again, and the game's own OK ends the event. The text scrolls (nothing is ever cut); up to four answers.
enum { ID_CE_LIST = 865, ID_CE_PLAY, ID_CE_NOTE };

// A page as it is shown, its words still wide: the title, the text with the person's names put in (a result before
// it when an answer leads on to another page), the page (its choices), and each choice's words (More Events:
// translated, with the person's names). CeComposeFree frees what CeCompose made.
struct CePopup { const wchar_t *title; const wchar_t *text; const CePage *page; const wchar_t *labels[4]; wchar_t *owned[5]; };

static void CeComposeFree(CePopup &p) {
    for (int k = 0; k < 5; ++k) { free(p.owned[k]); p.owned[k] = 0; }
}

static void CeCompose(CePopup &p, const wchar_t *title, const wchar_t *before, const wchar_t *text, int person,
                      const CePage *page) {
    memset(&p, 0, sizeof p);
    // More Events' words are the patches' own text: translated here (TR_N marked them in more_events_data.inc)
    if (gCeMore) {
        title = Tr(title);
        if (before && before[0]) before = Tr(before);
        if (text && text[0]) text = Tr(text);
    }
    p.title = title;
    p.page = page;
    wchar_t *a = before && before[0] ? CeWithName(before, person) : 0;
    wchar_t *b = text && text[0] ? CeWithName(text, person) : 0;
    if (a && b) {
        size_t n = wcslen(a) + wcslen(b) + 5;
        wchar_t *both = (wchar_t *)malloc(n * sizeof(wchar_t));
        if (both) swprintf(both, n, L"%ls\n\n%ls", a, b);
        free(a);
        free(b);
        a = both;
        b = 0;
    }
    p.owned[0] = a ? a : b;
    p.text = p.owned[0] ? p.owned[0] : L"";
    for (int k = 0; page && k < page->choiceCount && k < 4; ++k) {
        if (gCeMore) p.labels[k] = p.owned[1 + k] = CeWithName(Tr(page->choices[k].label), person);
        else p.labels[k] = page->choices[k].label;
    }
}

// The page as the popup shows it (the game's bytes): a page whose choices have no words shows OK, which answers it.
static void CeContent(const CePopup &p, IgContent *c) {
    IgBytes(p.text, c->text, IG_TEXT_BYTES);
    int n = p.page ? p.page->choiceCount : 0;
    if (n > IG_MAX_CHOICES) n = IG_MAX_CHOICES;
    bool labelled = n > 0 && p.page->choices[0].label[0];
    c->choices = labelled ? n : 0;
    c->okAnswers = !labelled && n > 0;
    for (int k = 0; k < c->choices; ++k) IgBytes(p.labels[k] ? p.labels[k] : L"", c->labels[k], IG_LABEL_BYTES);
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

static IgContent gCeFirst, gCeHint;                  // the first page shown; a page measured for the panel's size
static char gCeTitle[IG_TITLE_BYTES];
static struct { int event, page, person, steps; } gCePlay;

// Page `page` (or none: -1) of the event, after `before` (a result, or 0), as the popup shows it.
static void CePageContent(const CeEvent &ev, const wchar_t *before, int page, int person, IgContent *out) {
    CePopup p;
    bool has = page >= 0 && page < ev.pageCount;
    CeCompose(p, ev.title, before, has ? ev.pages[page].text : 0, person, has ? &ev.pages[page] : 0);
    CeContent(p, out);
    CeComposeFree(p);
}

// The answer to the page now: its outcome (by weight), its effects, then its result and the next page in the same
// popup. False (the popup closes) when there is nothing more to show.
static bool CeAnswer(int k, IgContent *next) {
    const CeEvent &ev = gCustomEvents[gCePlay.event];
    if (gCePlay.page < 0 || gCePlay.page >= ev.pageCount) return false;
    const CePage &p = ev.pages[gCePlay.page];
    if (k < 0 || k >= p.choiceCount) return false;
    const CeChoice &c = p.choices[k];
    if (c.label && c.label[0]) CeLogChoice(k);         // an answer the player picked (a page with OK only: none)
    const CeOutcome &o = c.outcomes[CeRollOutcome(c)];
    int page = o.next;
    if (page < 0 || page >= ev.pageCount || ++gCePlay.steps >= CE_MAX_PAGES) page = -1;
    gCePlay.page = page;
    wchar_t *result = CeResultText(o, gCePlay.person, true, page < 0);   // its effects made here, each line as made
    if (!result && page < 0) return false;
    CePageContent(ev, result, page, gCePlay.person, next);
    free(result);
    return true;
}

// What the panel must hold: every page with its answers, every result with the page it leads to (as many as the
// panel is sized for, IG_MAX_HINTS: past them none is put together, as IgHintAdd would take none of them).
static void CeHints(const CeEvent &ev, int person) {
    IgHintsBegin();
    for (int g = 0; g < ev.pageCount && gIg.hintCount < IG_MAX_HINTS; ++g) {
        const CePage &p = ev.pages[g];
        CePageContent(ev, 0, g, person, &gCeHint);
        IgHintAdd(gCeHint);
        for (int c = 0; c < p.choiceCount && gIg.hintCount < IG_MAX_HINTS; ++c)
            for (int o = 0; o < p.choices[c].outcomeCount && gIg.hintCount < IG_MAX_HINTS; ++o) {
                const CeOutcome &out = p.choices[c].outcomes[o];
                wchar_t *result = CeResultText(out, person, false, out.next < 0);   // its lines at the largest amounts
                if (!result) continue;
                CePageContent(ev, result, out.next, person, &gCeHint);
                free(result);
                IgHintAdd(gCeHint);
            }
    }
}

// After the store's windows have closed: the event, in the game's own popup over the scene (the game waits while it
// is up, as for any Random Event). When the popup cannot be shown nothing happens and nothing is charged.
static void PlayCustomEvent(void *scene, int index) {
    if (index < 0 || index >= gCustomEventCount) return;
    const CeEvent &ev = gCustomEvents[index];
    int cost = CustomEventCost();
    int person = CePickPerson();
    if (!IgCanShow(scene, person)) {
        wchar_t s[200];
        swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
        Message(GameWindow(), s);
        return;
    }
    MoneyAdjust(Money, (float)-cost, false);
    gCePlay.event = index;
    gCePlay.page = 0;
    gCePlay.person = person;
    gCePlay.steps = 0;
    CeHints(ev, person);
    CePageContent(ev, 0, 0, person, &gCeFirst);
    IgBytes(ev.title, gCeTitle, IG_TITLE_BYTES);
    CeLogBegin();
    if (!IgRun(scene, gCeTitle, &gCeFirst, person, false, CeAnswer)) {
        MoneyAdjust(Money, (float)cost, false);
        wchar_t s[200];
        swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
        Message(GameWindow(), s);
        return;
    }
    CeLogEvent(CE_LOG_CUSTOM, ev.title, person, cost);   // the Family History log: what happened, and the price
}

// ---- the list on the Upgrades menu
static INT_PTR CALLBACK CustomEventsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        HWND list = GetDlgItem(dlg, ID_CE_LIST);
        SendMessageW(list, WM_SETREDRAW, FALSE, 0);   // filled in one go (200 lines: 19 ms one by one, 2 ms so)
        for (int i = 0; i < gCustomEventCount; ++i) {
            int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)gCustomEvents[i].title);
            if (row >= 0) SendMessageW(list, LB_SETITEMDATA, row, i);
        }
        SendMessageW(list, WM_SETREDRAW, TRUE, 0);   // the dialog is not shown yet: its first show paints the list
        SendMessageW(list, LB_SETCURSEL, 0, 0);
        wchar_t s[400];
        if (gCustomEventCount)
            swprintf(s, 400, TR(L"Your own events, from the patcher's Custom Events folder. The picked one pops up as "
                                L"soon as the Upgrades menu is closed. Price: $%d."), CustomEventCost());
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
            swprintf(s, 400, TR(L"%.80ls\n\nPlay this event for $%d? It pops up as soon as the Upgrades menu is "
                                L"closed."),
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
