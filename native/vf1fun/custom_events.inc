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
// CUSTOM EVENTS (setting CustomEvents): "Custom Events.dat" beside this DLL, and the events written in the game. The
// Upgrades menu's (and the Story page's) "Custom Events..." opens the Custom Event window, where an event is written,
// as the Virtual Villagers patcher's Custom Island Event opens on its editor (VVFP-ref origin/main dialog 302; the area
// 1 spec, 2026-12-11); "From the library..." lists every event to play, edit or delete. The one queued plays as soon
// as the store's windows close, for Pick an Event's price ($2,000; free with Free and Guaranteed Cheats). A custom
// event is never part of the game's random draw, so the game's own events keep exactly their odds. Its popup is the
// game's own Random Event popup, whose text scrolls: no text is ever cut.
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
struct CeEvent { wchar_t *title; bool risky; int pageCount; CePage *pages; bool written; };
// CE_MAX_WRITTEN: the events written in the game (Write an Event, below), after the compiled ones
enum { CE_MAX_EVENTS = 200, CE_MAX_PAGES = 32, CE_MAX_CHOICES = 4, CE_MAX_OUTCOMES = 8, CE_MAX_EFFECTS = 16,
       CE_MAX_WRITTEN = 200 };
enum { CE_MONEY = 1, CE_FOOD, CE_FOOD_SET, CE_HAPPINESS, CE_HEALTH, CE_ENERGY, CE_FED, CE_SICK, CE_CURE, CE_PROMOTE,
       CE_HOUSE_MESS, CE_WEEDS, CE_CLEAN_HOUSE, CE_CLEAN_YARD };
// More Events' own effects (more_events.inc; vf1_more_events.MORE_CODES). A player's Custom Events.dat can never hold
// them: the reader stops at a code past CE_CLEAN_YARD.
enum { CE_COLLECTIBLE = CE_CLEAN_YARD + 1, CE_TRAY_ITEM, CE_REMOVE_SOCK, CE_GROUP, CE_WEATHER };
enum { CE_TARGET_PERSON = 0, CE_TARGET_EVERYONE = 1, CE_TARGET_OTHERS = 2 };
static bool gCeMore;                          // a More Events event is playing (more_events.inc)
struct CeEffect;
static void MeApplyHouse(const CeEffect &x);   // more_events.inc
static CeEvent gCustomEvents[CE_MAX_EVENTS + CE_MAX_WRITTEN];
static int gCustomEventCount;
static int gCompiledEventCount;               // gCustomEvents[0..this) are Custom Events.dat's; the rest are written
static bool gCustomEventsLoaded;
static int gCustomPending;                    // the custom event (1-based) to play once the store's windows close
static int gCustomWho = -1;                   // its family member in the picture (a villager slot), or -1: Random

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

// The events written in the game: "Documents\LDW\<exe name>\Virtual Families 1 Patcher Data\Custom Events\Written
// Events.dat" (features.inc PatcherDataFolder; the patcher's own folder is replaced by every full patch, so they are
// never kept there), in the same VF1CE lines; the same place as Virtual Families 2's (the area 1 spec, 2026-12-11).
// The folders are made only when one is saved. A test sets gCeWrittenFile (the file) or gCeDataFolder (the patcher
// data folder) first, so it never reads or writes the player's Documents.
static wchar_t gCeWrittenFile[MAX_PATH];
static wchar_t gCeDataFolder[MAX_PATH];
static bool CeDataFolder(wchar_t *out, int cap, bool make) {
    if (gCeDataFolder[0]) { wcscpy_s(out, cap, gCeDataFolder); return true; }
    return PatcherDataFolder(out, cap, make);
}
static bool CeWrittenPath(wchar_t *out, int cap, bool make) {
    if (gCeWrittenFile[0]) { wcscpy_s(out, cap, gCeWrittenFile); return true; }
    if (!CeDataFolder(out, cap, make) || wcslen(out) + 40 >= (size_t)cap) return false;
    wcscat_s(out, cap, L"\\Custom Events");
    if (make) CreateDirectoryW(out, 0);
    wcscat_s(out, cap, L"\\Written Events.dat");
    return true;
}

// Before 2026-12-11 the written events were "...\Virtual Families 1 Patcher Data\Written Custom Events.dat". That
// file is copied to the new place once, while the new one is not there yet; the old file is kept, never deleted or
// changed, and the Family History log says so. True when it was copied.
static bool CeMoveWritten() {
    if (gCeWrittenFile[0]) return false;
    wchar_t folder[MAX_PATH], old[MAX_PATH], now[MAX_PATH];
    if (!CeDataFolder(folder, MAX_PATH, false) || wcslen(folder) + 40 >= MAX_PATH) return false;
    swprintf(old, MAX_PATH, L"%ls\\Written Custom Events.dat", folder);
    DWORD was = GetFileAttributesW(old);
    if (was == INVALID_FILE_ATTRIBUTES || (was & FILE_ATTRIBUTE_DIRECTORY)) return false;       // nothing to move
    if (!CeWrittenPath(now, MAX_PATH, false) || GetFileAttributesW(now) != INVALID_FILE_ATTRIBUTES) return false;
    if (!CeWrittenPath(now, MAX_PATH, true) || !CopyFileW(old, now, TRUE)) return false;
    if (LogOn() && LogsRecord)
        LogsRecord(LOG_EN(L"Custom Events moved"), -1,
                   LOG_EN(L"Moved: Written Custom Events.dat was copied to Custom Events\\Written Events.dat, in the "
                          L"same Virtual Families 1 Patcher Data folder.\nThe old file is kept.\n"));
    return true;
}

static void CeLoadFile(const wchar_t *path, int limit, bool written);

// The writer's limits (CE_MAX_MONEY / CE_MAX_FOOD below; the patcher's MAX_MONEY / MAX_FOOD): the loader checks every
// amount against them again, so a damaged or hand-edited file can never push a huge amount into the game.
static const int kCeFileMaxMoney = 1000000, kCeFileMaxFood = 100000;
static wchar_t gCeLoadWhy[400];               // why an event (and every one after it) was not loaded, or empty
static bool gCeLoadTold;                      // said once, when the Custom Events window first opens
// The written events' file was not read whole (damaged, cut off, too many events, or unreadable): only the events
// before that point are in memory, so it is never written over before a copy is set aside (CeSaveWritten).
static bool gCeWrittenDamaged;
static const wchar_t *gCeSaveWhy;             // why the last save was refused, or 0

// What is wrong with an effect's amount, or 0.
static const wchar_t *CeFileAmountProblem(const CeEffect &x) {
    switch (x.code) {
    case CE_MONEY:
        if (x.a < -kCeFileMaxMoney || x.a > kCeFileMaxMoney || x.b < -kCeFileMaxMoney || x.b > kCeFileMaxMoney)
            return TR(L"money is outside -1,000,000 to 1,000,000");
        return 0;
    case CE_FOOD:
        if (x.a < -kCeFileMaxFood || x.a > kCeFileMaxFood || x.b < -kCeFileMaxFood || x.b > kCeFileMaxFood)
            return TR(L"food is outside -100,000 to 100,000");
        return 0;
    case CE_FOOD_SET:
        return x.a < 0 || x.a > kCeFileMaxFood ? TR(L"food (set to) is outside 0 to 100,000") : 0;
    }
    return 0;
}

// The first reason a file's reading stopped (`title`: the event refused, or 0; `what`: what is wrong, or 0: damaged).
static void CeLoadRefused(const wchar_t *path, const wchar_t *title, const wchar_t *what) {
    if (gCeLoadWhy[0]) return;
    const wchar_t *slash = wcsrchr(path, L'\\');
    const wchar_t *file = slash ? slash + 1 : path;
    if (title && what)
        swprintf(gCeLoadWhy, 400, TR(L"\"%.60ls\" and the events after it were not loaded from %ls, because its %ls."),
                 title, file, what);
    else if (title)
        swprintf(gCeLoadWhy, 400, TR(L"\"%.60ls\" and the events after it were not loaded from %ls: the file is "
                                     L"damaged there."), title, file);
    else
        swprintf(gCeLoadWhy, 400, TR(L"%ls is damaged, so the events from that point on were not loaded."), file);
}

static const wchar_t *CeFileName(const wchar_t *path) {
    const wchar_t *slash = wcsrchr(path, L'\\');
    return slash ? slash + 1 : path;
}

// A file with more events than can be loaded: the first `limit` are, the rest are not.
static void CeLoadTooMany(const wchar_t *path, int limit) {
    if (gCeLoadWhy[0]) return;
    swprintf(gCeLoadWhy, 400, TR(L"%ls has more than %d events, so only the first %d were loaded."),
             CeFileName(path), limit, limit);
}

// A file that ends inside its last event (cut off while it was written or copied).
static void CeLoadCutOff(const wchar_t *path, const wchar_t *title) {
    if (gCeLoadWhy[0]) return;
    swprintf(gCeLoadWhy, 400, TR(L"%ls ends in the middle of \"%.60ls\", so that event was not loaded."),
             CeFileName(path), title ? title : L"");
}

// A file that is there but could not be read (locked, or not a file): none of its events were loaded.
static void CeLoadUnread(const wchar_t *path) {
    if (gCeLoadWhy[0]) return;
    swprintf(gCeLoadWhy, 400, TR(L"%ls could not be read, so none of its events were loaded."), CeFileName(path));
}

// Custom Events.dat (the patcher's), then the events written in the game; each read once.
static void LoadCustomEvents() {
    if (gCustomEventsLoaded) return;
    gCustomEventsLoaded = true;
    InitSettingsPath();
    wchar_t path[MAX_PATH];
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (slash) {
        wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"Custom Events.dat");
        CeLoadFile(path, CE_MAX_EVENTS, false);
    }
    gCompiledEventCount = gCustomEventCount;
    if (CeWrittenPath(path, MAX_PATH, false)) CeLoadFile(path, CE_MAX_WRITTEN, true);
}

// Reads one whole file (at most `limit` events, after those already read); an event that is not complete or breaks
// a limit stops the reading (the earlier ones stay).
static void CeLoadFile(const wchar_t *path, int limit, bool written) {
    const int first = gCustomEventCount, last = first + limit;
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (f == INVALID_HANDLE_VALUE) {
        DWORD error = GetLastError();
        if (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND) return;   // none yet: nothing to keep
        CeLoadUnread(path);
        if (written) gCeWrittenDamaged = true;
        return;
    }
    DWORD size = GetFileSize(f, 0), got = 0;
    char *data = size != INVALID_FILE_SIZE && size < (64u << 20) ? (char *)malloc(size + 1) : 0;
    bool read = data && ReadFile(f, data, size, &got, 0) && got == size;
    CloseHandle(f);
    if (!read) {
        free(data);
        CeLoadUnread(path);
        if (written) gCeWrittenDamaged = true;
        return;
    }
    data[size] = 0;
    // a NUL inside it ends the text there: what follows is never read, so the file is damaged
    bool whole = strlen(data) == size;
    if (!whole) CeLoadRefused(path, 0, 0);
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
                   && gCustomEventCount < last) {
            int count = atoi(field[3]);
            if (count < 1 || count > CE_MAX_PAGES) { bad = true; break; }
            ev = &gCustomEvents[gCustomEventCount];
            ev->title = CeText(field[1], len[1]);
            ev->risky = field[2][0] == '1';
            ev->written = written;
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
            if (x->code < CE_MONEY || x->code > CE_CLEAN_YARD) {
                bad = true;
            } else if (const wchar_t *what = CeFileAmountProblem(*x)) {
                CeLoadRefused(path, ev->title, what);   // refused whole: it is never counted, so never used in part
                bad = true;
            }
        } else if (n == 1 && len[0] == 0) {
            // a blank line
        } else if (kind == 'E' && n == 4 && !pages && !choices && !outcomes && !effects) {   // one past the limit
            CeLoadTooMany(path, limit);
            bad = true;
        } else {
            bad = true;
        }
        if (!bad && ev && !pages && !choices && !outcomes && !effects) { ++gCustomEventCount; ev = 0; }
        line = next;
    }
    if (bad) CeLoadRefused(path, ev && ev->title ? ev->title : 0, 0);   // the first reason is kept
    else if (ev) CeLoadCutOff(path, ev->title);                          // the file ends inside its last event
    if (bad || ev) whole = false;
    free(data);
    if (!whole && written) gCeWrittenDamaged = true;
    // an outcome's next page must be one of its event's pages: an event that breaks it is dropped (with the rest)
    for (int e = first; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        for (int p = 0; p < v.pageCount; ++p)
            for (int c = 0; c < v.pages[p].choiceCount; ++c)
                for (int o = 0; o < v.pages[p].choices[c].outcomeCount; ++o)
                    if (v.pages[p].choices[c].outcomes[o].next >= v.pageCount) {
                        CeLoadRefused(path, v.title, 0);
                        if (written) gCeWrittenDamaged = true;
                        gCustomEventCount = e;
                        return;
                    }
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

// "a to b": a random amount. A range written backwards is its first number; the span is counted in 64 bits, so no
// range wraps (CeRandom(0), a span of 2^32, is 0: never a remainder by zero).
static int CeAmount(const CeEffect &x) {
    if (x.b < x.a) return x.a;
    return (int)((long long)x.a + CeRandom((unsigned)((long long)x.b - x.a + 1)));
}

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
enum { ID_CE_LIST = 865, ID_CE_PLAY, ID_CE_NOTE, ID_CE_DESC, ID_CE_WRITE, ID_CE_EDIT, ID_CE_DELETE };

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

// The outcome picked by the weights, or -1 when the choice has none. A weight below 1 counts as nothing (the reader
// and the writer refuse one); weights that add up to nothing give the first outcome, never a remainder by zero.
static int CeRollOutcome(const CeChoice &c) {
    if (c.outcomeCount < 1 || !c.outcomes) return -1;
    int total = 0;
    for (int o = 0; o < c.outcomeCount; ++o) total += c.outcomes[o].weight > 0 ? c.outcomes[o].weight : 0;
    if (total <= 0) return 0;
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

static IgContent gCeFirst;                           // the first page shown (the panel is sized for it: IgRun)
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
    int rolled = CeRollOutcome(c);
    if (rolled < 0) return false;
    if (c.label && c.label[0]) CeLogChoice(k);         // an answer the player picked (a page with OK only: none)
    const CeOutcome &o = c.outcomes[rolled];
    int page = o.next;
    if (page < 0 || page >= ev.pageCount || ++gCePlay.steps >= CE_MAX_PAGES) page = -1;
    gCePlay.page = page;
    wchar_t *result = CeResultText(o, gCePlay.person, true, page < 0);   // its effects made here, each line as made
    if (!result && page < 0) return false;
    CePageContent(ev, result, page, gCePlay.person, next);
    free(result);
    return true;
}

// After the store's windows have closed: the event, in the game's own popup over the scene (the game waits while it
// is up, as for any Random Event). When the popup cannot be shown nothing happens and nothing is charged.
// The Family History log: a Custom Events purchase that did not happen (LogPurchase), with the event's title.
static void CeLogPurchase(int what, int index, int price, const wchar_t *how) {
    wchar_t line[120] = L"";
    if (index >= 0 && index < gCustomEventCount && gCustomEvents[index].title)
        swprintf(line, 120, LOG_EN(L"Event: %.100ls"), gCustomEvents[index].title);
    LogPurchase(what, LOG_EN(L"Custom Events"), line, price, how);
}

static void PlayCustomEvent(void *scene, int index) {
    if (index < 0 || index >= gCustomEventCount) return;
    const CeEvent &ev = gCustomEvents[index];
    int cost = CustomEventCost();
    int person = CePickPerson();
    if (!IgCanShow(scene, person)) {
        CeLogPurchase(PURCHASE_REFUSED, index, cost, LOG_EN(L"its popup could not be shown"));
        NothingChargedMessage();                 // nothing was taken yet
        return;
    }
    MoneyAdjust(Money, (float)-cost, false);
    gCePlay.event = index;
    gCePlay.page = 0;
    gCePlay.person = person;
    gCePlay.steps = 0;
    CePageContent(ev, 0, 0, person, &gCeFirst);
    IgBytes(ev.title, gCeTitle, IG_TITLE_BYTES);
    CeLogBegin();
    if (!IgRun(scene, gCeTitle, &gCeFirst, person, false, CeAnswer)) {
        MoneyAdjust(Money, (float)cost, false);
        CeLogPurchase(PURCHASE_REFUNDED, index, cost, LOG_EN(L"its popup could not be shown"));
        wchar_t s[200];
        swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
        Message(GameWindow(), s);
        return;
    }
    CeLogEvent(CE_LOG_CUSTOM, ev.title, person, cost);   // the Family History log: what happened, and the price
}

// ---- the list on the Upgrades menu, and the events written in the game
// The Virtual Villagers patcher's Custom Island Event window (VVFP-ref origin/main native/vvfp_story_upgrades/
// vvfp_story_upgrades.rc dialogs 302 and 310, story_custom_ui.inc): plain Windows dialogs in which an event is written
// in the game: its title (with a character counter), its text, up to 4 answers, each answer's outcomes with their
// chances, and each outcome's words and effects. Every value is checked when OK is clicked; a value out of range is
// refused with a message naming the range, never cut or changed; Cancel (Esc, the X) keeps nothing of its own
// dialog. The effects and limits are exactly the patcher's (patcher/vf1_custom_events.py: EFFECT_CODES, MAX_TITLE,
// MAX_CHOICE, MAX_TEXT, MAX_CHOICES, MAX_OUTCOMES, MAX_EFFECTS, MAX_MONEY, MAX_FOOD, MAX_WEIGHT, MAX_MESS and what
// is risky), and an event written here is saved in the very VF1CE lines compile_events writes (CeSerialize), so the
// same reader reads both files. A written event has one page: pages that branch stay a Custom Events folder feature.
// The patcher already kept the Content Filters' content out of the compiled events; an event written here can only
// add the sickness effect, which F08 keeps out (refused while it is ticked, and such an event is not played).
// The event itself always plays in the game's own popup (above); only these choosers and editors are Windows dialogs.
enum { CE_MAX_TITLE = 60, CE_MAX_CHOICE = 60, CE_MAX_TEXT = 20000, CE_MAX_MONEY = 1000000, CE_MAX_FOOD = 100000,
       CE_MAX_WEIGHT = 1000, CE_MAX_MESS = 15 };
static_assert(kCeFileMaxMoney == CE_MAX_MONEY && kCeFileMaxFood == CE_MAX_FOOD);   // the loader checks these limits
static const unsigned kCeSickFilter = 1u << 7;   // F08, Serious illness and medical emergencies (EFFECT_FILTERS)

// ---- text
struct CeBuf { wchar_t *s; size_t n, cap; bool bad; };   // a growing wide string (bad: memory ran out)
static void CeBufAdd(CeBuf &b, const wchar_t *t) {
    if (!t || b.bad) return;
    size_t k = wcslen(t);
    if (b.n + k + 1 > b.cap) {
        size_t cap = b.cap ? b.cap : 256;
        while (cap < b.n + k + 1) cap *= 2;
        wchar_t *p = (wchar_t *)realloc(b.s, cap * sizeof(wchar_t));
        if (!p) { b.bad = true; return; }
        b.s = p;
        b.cap = cap;
    }
    memcpy(b.s + b.n, t, k * sizeof(wchar_t));
    b.n += k;
    b.s[b.n] = 0;
}
static const wchar_t *CeBufText(const CeBuf &b) { return b.s ? b.s : L""; }

static wchar_t *CeDup(const wchar_t *s) {
    if (!s) s = L"";
    size_t n = wcslen(s) + 1;
    wchar_t *d = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (d) wcscpy_s(d, n, s);
    return d;
}

static bool CeSpace(wchar_t c) { return c == L' ' || c == L'\t' || c == L'\r' || c == L'\n'; }

// The spaces and line breaks at both ends taken off, in place (the patcher strips each value the same way).
static void CeTrim(wchar_t *s) {
    size_t n = wcslen(s), a = 0;
    while (a < n && CeSpace(s[a])) ++a;
    while (n > a && CeSpace(s[n - 1])) --n;
    memmove(s, s + a, (n - a) * sizeof(wchar_t));
    s[n - a] = 0;
}

// Characters as the patcher counts them (a Python string's length): a line break is one, a letter past U+FFFF one.
static int CeLetters(const wchar_t *s) {
    int n = 0;
    for (; s && *s; ++s)
        if (*s != L'\r' && !(*s >= 0xDC00 && *s <= 0xDFFF)) ++n;
    return n;
}

// A box's whole text, trimmed; a new string the caller frees.
static wchar_t *CeBoxText(HWND dlg, int id) {
    int n = GetWindowTextLengthW(GetDlgItem(dlg, id));
    wchar_t *s = (wchar_t *)malloc(((size_t)n + 1) * sizeof(wchar_t));
    if (!s) return 0;
    s[0] = 0;
    GetDlgItemTextW(dlg, id, s, n + 1);
    CeTrim(s);
    return s;
}

// A whole number as the patcher reads one ("+50", "-20", "1,000", "$5"); false when the box holds none. A number past
// any range is kept past it (so it is refused, never cut).
static bool CeWhole(const wchar_t *s, long long *v) {
    while (*s == L' ') ++s;
    bool minus = false;
    if (*s == L'+' || *s == L'-') minus = *s++ == L'-';
    long long n = 0;
    int digits = 0;
    for (; *s; ++s) {
        if (*s == L',' || *s == L'$') continue;
        if (*s == L' ') {
            while (*s == L' ') ++s;
            if (*s) return false;
            break;
        }
        if (*s < L'0' || *s > L'9') return false;
        ++digits;
        n = n * 10 + (*s - L'0');
        if (n > 10000000000LL) n = 10000000000LL;
    }
    if (!digits) return false;
    *v = minus ? -n : n;
    return true;
}

// ---- the effects (EFFECT_CODES, in the patcher's order)
static const wchar_t *CeKindName(int code) {
    switch (code) {
    case CE_MONEY: return TR(L"Money");
    case CE_FOOD: return TR(L"Food (add or take)");
    case CE_FOOD_SET: return TR(L"Food (set to)");
    case CE_HAPPINESS: return TR(L"Happiness");
    case CE_HEALTH: return TR(L"Health");
    case CE_ENERGY: return TR(L"Energy");
    case CE_FED: return TR(L"Fed");
    case CE_SICK: return TR(L"Sick");
    case CE_CURE: return TR(L"Cure");
    case CE_PROMOTE: return TR(L"Promote");
    case CE_HOUSE_MESS: return TR(L"House mess");
    case CE_WEEDS: return TR(L"Weeds");
    case CE_CLEAN_HOUSE: return TR(L"Clean house");
    case CE_CLEAN_YARD: return TR(L"Clean yard");
    }
    return L"?";
}

// How many amount boxes the effect takes (2: "from" and "to", a random amount), and whether it is for a person.
static int CeKindAmounts(int code) {
    return code == CE_MONEY || code == CE_FOOD ? 2
         : code == CE_FOOD_SET || (code >= CE_HAPPINESS && code <= CE_FED) || code == CE_HOUSE_MESS || code == CE_WEEDS
         ? 1 : 0;
}
static bool CeKindWho(int code) { return (code >= CE_HAPPINESS && code <= CE_SICK) || code == CE_CURE || code == CE_PROMOTE; }

static const wchar_t *CeKindHint(int code) {
    switch (code) {
    case CE_MONEY:
        return TR(L"Dollars from -1,000,000 to 1,000,000 (minus: the family loses them). With \"to\" filled in, a random "
                  L"amount in that range. 0 changes nothing.");
    case CE_FOOD:
        return TR(L"Food from -100,000 to 100,000 (minus: the family loses it). With \"to\" filled in, a random amount "
                  L"in that range. 0 changes nothing.");
    case CE_FOOD_SET:
        return TR(L"Sets the food to a number from 0 to 100,000. Setting it to 0 makes the event ask \"at your own "
                  L"risk\" before it plays.");
    case CE_HEALTH:
        return TR(L"From -100 to 100, not 0. Warning: lowering health makes the event ask \"at your own risk\" before "
                  L"it plays. An event never takes health below 1, so it never kills.");
    case CE_HAPPINESS: case CE_ENERGY: case CE_FED:
        return TR(L"From -100 to 100, not 0. The value stays within the game's own range.");
    case CE_SICK:
        if (gContentFilters & kCeSickFilter)
            return TR(L"Your Content Filters keep out serious illness (F08), so an event written here can't make "
                      L"anyone sick.");
        return TR(L"Allergies (as Allergy Season gives) or an upset stomach (as the Power Failure gives).");
    case CE_CURE: return TR(L"Cures the sickness, as the Villager Cheats' cure does.");
    case CE_PROMOTE: return TR(L"A promotion, as Professional Career Training gives. Only someone with a career.");
    case CE_HOUSE_MESS: return TR(L"From 1 to 15 pieces of mess in the house.");
    case CE_WEEDS: return TR(L"From 1 to 15 weeds in the yard.");
    case CE_CLEAN_HOUSE: return TR(L"The house is cleaned, as by the Housekeeping Service.");
    case CE_CLEAN_YARD: return TR(L"The yard is cleaned, as by the Landscaping Service.");
    }
    return L"";
}

// The effect in words, for the lists and the description.
static void CeEffectText(const CeEffect &x, wchar_t *out, int cap) {
    const wchar_t *who = x.target == CE_TARGET_EVERYONE ? TR(L"everyone") : TR(L"the event's person");
    const wchar_t *name = CeKindName(x.code);
    switch (x.code) {
    case CE_MONEY: case CE_FOOD:
        if (x.b != x.a) swprintf(out, cap, TR(L"%ls: a random amount from %+d to %+d"), name, x.a, x.b);
        else swprintf(out, cap, L"%ls: %+d", name, x.a);
        return;
    case CE_FOOD_SET: case CE_HOUSE_MESS: case CE_WEEDS: swprintf(out, cap, L"%ls: %d", name, x.a); return;
    case CE_HAPPINESS: case CE_HEALTH: case CE_ENERGY: case CE_FED:
        swprintf(out, cap, L"%ls: %+d (%ls)", name, x.a, who);
        return;
    case CE_SICK:
        swprintf(out, cap, L"%ls: %ls (%ls)", name, x.a == 6 ? TR(L"allergies") : TR(L"an upset stomach"), who);
        return;
    case CE_CURE: case CE_PROMOTE: swprintf(out, cap, L"%ls (%ls)", name, who); return;
    }
    wcsncpy_s(out, cap, name, _TRUNCATE);
}

static bool CeEffectRisky(const CeEffect &x) {   // the patcher's Effect.risky
    return (x.code == CE_HEALTH && x.a < 0) || (x.code == CE_FOOD_SET && x.a == 0);
}

// Whether effect x may be in an event written here (vf1_custom_events._effect's ranges and refusals, the same fields
// it makes: money and food a..b, the rest one number in a); *why says why not, with the valid range. `filters`: the
// ticked Content Filters (F08 keeps the sickness out). Pure: tests/test_vf1fun_dialogs.py runs it.
static bool CeEffectValid(const CeEffect &x, unsigned filters, const wchar_t **why) {
    *why = 0;
    bool person = x.target == CE_TARGET_PERSON || x.target == CE_TARGET_EVERYONE;
    switch (x.code) {
    case CE_MONEY: case CE_FOOD: {
        int limit = x.code == CE_MONEY ? CE_MAX_MONEY : CE_MAX_FOOD;
        if (x.a <= x.b && x.a >= -limit && x.b <= limit && (x.a || x.b)) return true;
        *why = x.code == CE_MONEY
             ? TR(L"Money is a whole number from -1,000,000 to 1,000,000 (0 changes nothing), or a range from one such "
                  L"number to another for a random amount.")
             : TR(L"Food is a whole number from -100,000 to 100,000 (0 changes nothing), or a range from one such "
                  L"number to another for a random amount.");
        return false;
    }
    case CE_FOOD_SET:
        if (x.a >= 0 && x.a <= CE_MAX_FOOD) return true;
        *why = TR(L"Food (set to) is a whole number from 0 to 100,000.");
        return false;
    case CE_HAPPINESS: case CE_HEALTH: case CE_ENERGY: case CE_FED:
        if (x.a < -100 || x.a > 100 || x.a == 0) {
            *why = x.code == CE_HAPPINESS ? TR(L"Happiness is a whole number from -100 to 100, not 0 (0 changes nothing).")
                 : x.code == CE_HEALTH ? TR(L"Health is a whole number from -100 to 100, not 0 (0 changes nothing).")
                 : x.code == CE_ENERGY ? TR(L"Energy is a whole number from -100 to 100, not 0 (0 changes nothing).")
                 : TR(L"Fed is a whole number from -100 to 100, not 0 (0 changes nothing).");
            return false;
        }
        break;
    case CE_SICK:
        if (filters & kCeSickFilter) {
            *why = TR(L"Your Content Filters keep out serious illness (F08), so an event written here can't make "
                      L"anyone sick. Untick F08 in the patcher's Content Filters to use it.");
            return false;
        }
        if (x.a != 2 && x.a != 6) { *why = TR(L"Pick the sickness: allergies or an upset stomach."); return false; }
        break;
    case CE_CURE: case CE_PROMOTE: break;
    case CE_HOUSE_MESS: case CE_WEEDS:
        if (x.a >= 1 && x.a <= CE_MAX_MESS) return true;
        *why = x.code == CE_WEEDS ? TR(L"Weeds is a whole number from 1 to 15.")
                                  : TR(L"House mess is a whole number of pieces from 1 to 15.");
        return false;
    case CE_CLEAN_HOUSE: case CE_CLEAN_YARD: return true;
    default:
        *why = TR(L"That is not an effect an event can have.");
        return false;
    }
    if (!person) { *why = TR(L"Pick who it happens to: the event's person or everyone."); return false; }
    return true;
}

// The effect the outcome window's boxes describe: kind `code`, the amount boxes ("to" blank: one amount), who
// (CE_TARGET_PERSON / CE_TARGET_EVERYONE) and the sickness (6 allergies, 2 an upset stomach). True with *out made,
// else false with *why. Pure: tests/test_vf1fun_dialogs.py runs it.
static bool CeEffectFromBoxes(int code, const wchar_t *from, const wchar_t *to, int who, int sickness,
                              unsigned filters, CeEffect *out, const wchar_t **why) {
    CeEffect x = { code, 0, 0, CeKindWho(code) ? who : CE_TARGET_PERSON };
    int amounts = CeKindAmounts(code);
    if (amounts) {
        long long a = 0, b = 0;
        const wchar_t *t = to ? to : L"";
        while (*t == L' ') ++t;
        bool read = CeWhole(from ? from : L"", &a);
        if (read && amounts == 2 && *t) read = CeWhole(t, &b);
        else b = a;
        if (!read) a = b = 0x7FFFFFFF;                   // not a whole number: refused with the range
        if (a > b) { long long s = a; a = b; b = s; }    // "50 to 5" is "5 to 50", as the patcher reads it
        if (a < -0x7FFFFFFFLL) a = -0x7FFFFFFFLL;        // past every range: still refused
        if (b > 0x7FFFFFFFLL) b = 0x7FFFFFFFLL;
        if (a > 0x7FFFFFFFLL) a = 0x7FFFFFFFLL;
        x.a = (int)a;
        x.b = amounts == 2 ? (int)b : 0;
        if (!read && amounts == 2) x.b = x.a;
    }
    if (code == CE_SICK) x.a = sickness;
    if (!CeEffectValid(x, filters, why)) return false;
    *out = x;
    return true;
}

// ---- events in memory: copies the dialogs edit (each list at its largest), and freeing
static void CeOutcomeFree(CeOutcome &o) {
    free(o.result);
    free(o.effects);
    memset(&o, 0, sizeof o);
}
static bool CeOutcomeNew(CeOutcome &o) {
    memset(&o, 0, sizeof o);
    o.weight = 1;
    o.next = -1;
    o.result = CeDup(L"");
    o.effects = (CeEffect *)calloc(CE_MAX_EFFECTS, sizeof(CeEffect));
    if (o.result && o.effects) return true;
    CeOutcomeFree(o);
    return false;
}
static bool CeOutcomeCopy(CeOutcome &d, const CeOutcome &s) {
    if (!CeOutcomeNew(d)) return false;
    d.weight = s.weight;
    free(d.result);
    d.result = CeDup(s.result);
    if (!d.result) { CeOutcomeFree(d); return false; }
    for (int k = 0; k < s.effectCount && k < CE_MAX_EFFECTS; ++k) d.effects[d.effectCount++] = s.effects[k];
    return true;
}
static void CeChoiceFree(CeChoice &c) {
    for (int o = 0; c.outcomes && o < c.outcomeCount; ++o) CeOutcomeFree(c.outcomes[o]);
    free(c.outcomes);
    free(c.label);
    memset(&c, 0, sizeof c);
}
static bool CeChoiceNew(CeChoice &c) {
    memset(&c, 0, sizeof c);
    c.label = CeDup(L"");
    c.outcomes = (CeOutcome *)calloc(CE_MAX_OUTCOMES, sizeof(CeOutcome));
    if (c.label && c.outcomes) return true;
    CeChoiceFree(c);
    return false;
}
static bool CeChoiceCopy(CeChoice &d, const CeChoice &s) {
    if (!CeChoiceNew(d)) return false;
    free(d.label);
    d.label = CeDup(s.label);
    if (!d.label) { CeChoiceFree(d); return false; }
    for (int o = 0; o < s.outcomeCount && o < CE_MAX_OUTCOMES; ++o) {
        if (!CeOutcomeCopy(d.outcomes[o], s.outcomes[o])) { CeChoiceFree(d); return false; }
        d.outcomeCount = o + 1;
    }
    return true;
}
static void CeEventFree(CeEvent &e) {
    for (int p = 0; e.pages && p < e.pageCount; ++p) {
        CePage &page = e.pages[p];
        for (int c = 0; page.choices && c < page.choiceCount; ++c) CeChoiceFree(page.choices[c]);
        free(page.choices);
        free(page.text);
    }
    free(e.pages);
    free(e.title);
    memset(&e, 0, sizeof e);
}

static bool CeEventRisky(const CeEvent &e) {
    for (int p = 0; p < e.pageCount; ++p)
        for (int c = 0; c < e.pages[p].choiceCount; ++c)
            for (int o = 0; o < e.pages[p].choices[c].outcomeCount; ++o)
                for (int k = 0; k < e.pages[p].choices[c].outcomes[o].effectCount; ++k)
                    if (CeEffectRisky(e.pages[p].choices[c].outcomes[o].effects[k])) return true;
    return false;
}
static bool CeEventSickens(const CeEvent &e) {
    for (int p = 0; p < e.pageCount; ++p)
        for (int c = 0; c < e.pages[p].choiceCount; ++c)
            for (int o = 0; o < e.pages[p].choices[c].outcomeCount; ++o)
                for (int k = 0; k < e.pages[p].choices[c].outcomes[o].effectCount; ++k)
                    if (e.pages[p].choices[c].outcomes[o].effects[k].code == CE_SICK) return true;
    return false;
}

// The event being written: its answers (labelled choices), or with none the OK button's choice, whose first outcome
// "What happens..." edits. The title and text live in their boxes while the window is open.
struct CeDraft {
    int answerCount;
    CeChoice answers[CE_MAX_CHOICES];
    CeChoice ok;
    wchar_t *title, *text;
};
static void CeDraftFree(CeDraft &d) {
    for (int k = 0; k < d.answerCount; ++k) CeChoiceFree(d.answers[k]);
    CeChoiceFree(d.ok);
    free(d.title);
    free(d.text);
    memset(&d, 0, sizeof d);
}
// A new event (e 0) or a copy of written event e's one page.
static bool CeDraftFrom(CeDraft &d, const CeEvent *e) {
    memset(&d, 0, sizeof d);
    const CePage *p = e && e->pageCount > 0 ? &e->pages[0] : 0;
    d.title = CeDup(e ? e->title : L"");
    d.text = CeDup(p ? p->text : L"");
    bool answers = p && p->choiceCount > 0 && p->choices[0].label && p->choices[0].label[0];
    bool fine = d.title && d.text;
    for (int c = 0; fine && answers && c < p->choiceCount && c < CE_MAX_CHOICES; ++c) {
        fine = CeChoiceCopy(d.answers[c], p->choices[c]);
        if (fine) d.answerCount = c + 1;
    }
    if (fine) fine = !answers && p && p->choiceCount > 0 ? CeChoiceCopy(d.ok, p->choices[0]) : CeChoiceNew(d.ok);
    if (fine && d.ok.outcomeCount == 0) {
        fine = CeOutcomeNew(d.ok.outcomes[0]);
        if (fine) d.ok.outcomeCount = 1;
    }
    if (!fine) CeDraftFree(d);
    return fine;
}

static bool CeOutcomeDoes(const CeOutcome &o) { return (o.result && o.result[0]) || o.effectCount > 0; }

// Why one outcome can't be saved (the checks its window makes), or 0.
static const wchar_t *CeOutcomeProblem(const CeOutcome &o, unsigned filters) {
    if (o.weight < 1 || o.weight > CE_MAX_WEIGHT)
        return TR(L"The chance is a whole number from 1 to 1,000: an outcome with 3 comes three times as often as one "
                  L"with 1.");
    if (CeLetters(o.result) > CE_MAX_TEXT)
        return TR(L"The result is longer than 20,000 characters. A result has 0 to 20,000 characters.");
    if (o.effectCount > CE_MAX_EFFECTS) return TR(L"An outcome has at most 16 effects.");
    for (int k = 0; k < o.effectCount; ++k) {
        const wchar_t *why;
        if (!CeEffectValid(o.effects[k], filters, &why)) return why;
    }
    return 0;
}

// Why the event can't be saved, or 0: every rule vf1_custom_events.parse and _check make for a one-page event (the
// title 1-60 characters, the text 1-20,000, 0-4 answers of 1-60 characters with 1-8 outcomes each, each outcome's
// chance 1-1,000, its result up to 20,000 and up to 16 effects, each effect in its range; F08 and the sickness).
// Pure: tests/test_vf1fun_dialogs.py runs it.
static const wchar_t *CeDraftProblem(const wchar_t *title, const wchar_t *text, const CeDraft &d, unsigned filters) {
    if (!title || !title[0]) return TR(L"The event needs a title (1 to 60 characters).");
    if (CeLetters(title) > CE_MAX_TITLE)
        return TR(L"The title is longer than 60 characters. A title has 1 to 60 characters.");
    if (!text || !text[0]) return TR(L"The event needs its text (1 to 20,000 characters).");
    if (CeLetters(text) > CE_MAX_TEXT)
        return TR(L"The text is longer than 20,000 characters. The text has 1 to 20,000 characters.");
    if (d.answerCount > CE_MAX_CHOICES) return TR(L"An event has at most 4 answers.");
    for (int k = 0; k < d.answerCount; ++k) {
        const CeChoice &c = d.answers[k];
        if (!c.label || !c.label[0]) return TR(L"An answer needs its button words (1 to 60 characters).");
        if (CeLetters(c.label) > CE_MAX_CHOICE)
            return TR(L"The button words are longer than 60 characters. They have 1 to 60 characters.");
        if (c.outcomeCount < 1 || c.outcomeCount > CE_MAX_OUTCOMES)
            return TR(L"An answer has 1 to 8 outcomes. Click Add... to add one (an outcome with no words and no "
                      L"effects just closes the popup).");
        for (int o = 0; o < c.outcomeCount; ++o)
            if (const wchar_t *why = CeOutcomeProblem(c.outcomes[o], filters)) return why;
    }
    if (!d.answerCount)
        for (int o = 0; o < d.ok.outcomeCount; ++o)
            if (const wchar_t *why = CeOutcomeProblem(d.ok.outcomes[o], filters)) return why;
    return 0;
}

// The written event the draft makes (one page; no answers and nothing happening: no choice at all, as the patcher
// compiles an event with only its Text:). False when memory runs out.
static bool CeEventFromDraft(const CeDraft &d, const wchar_t *title, const wchar_t *text, CeEvent &out) {
    memset(&out, 0, sizeof out);
    out.written = true;
    out.title = CeDup(title);
    out.pages = (CePage *)calloc(1, sizeof(CePage));
    if (!out.title || !out.pages) { CeEventFree(out); return false; }
    out.pageCount = 1;
    CePage &p = out.pages[0];
    p.text = CeDup(text);
    bool ok = false;
    for (int o = 0; !d.answerCount && o < d.ok.outcomeCount; ++o) ok = ok || CeOutcomeDoes(d.ok.outcomes[o]);
    int n = d.answerCount ? d.answerCount : ok ? 1 : 0;
    p.choices = n ? (CeChoice *)calloc(n, sizeof(CeChoice)) : 0;
    if (!p.text || (n && !p.choices)) { CeEventFree(out); return false; }
    for (int k = 0; k < n; ++k) {
        if (!CeChoiceCopy(p.choices[k], d.answerCount ? d.answers[k] : d.ok)) { CeEventFree(out); return false; }
        p.choiceCount = k + 1;
    }
    out.risky = CeEventRisky(out);
    return true;
}

// ---- the written events' file: the VF1CE lines compile_events writes, byte for byte (UTF-8, tabs between the
// fields, each line ended by CR LF; "\" a tab and a line break escaped as _esc does, a CR left out)
struct CeBytes { char *p; size_t n, cap; bool bad; };
static void CeBytesAdd(CeBytes &b, const char *s, size_t k) {
    if (b.bad) return;
    if (b.n + k + 1 > b.cap) {
        size_t cap = b.cap ? b.cap : 4096;
        while (cap < b.n + k + 1) cap *= 2;
        char *p = (char *)realloc(b.p, cap);
        if (!p) { b.bad = true; return; }
        b.p = p;
        b.cap = cap;
    }
    memcpy(b.p + b.n, s, k);
    b.n += k;
    b.p[b.n] = 0;
}
static void CeBytesStr(CeBytes &b, const char *s) { CeBytesAdd(b, s, strlen(s)); }
static void CeBytesInt(CeBytes &b, int v) {
    char s[16];
    _snprintf_s(s, sizeof s, _TRUNCATE, "%d", v);
    CeBytesStr(b, s);
}
static void CeBytesText(CeBytes &b, const wchar_t *s) {
    CeBuf e = {};
    wchar_t one[2] = { 0, 0 };
    for (; s && *s; ++s) {
        if (*s == L'\\') CeBufAdd(e, L"\\\\");
        else if (*s == L'\t') CeBufAdd(e, L"\\t");
        else if (*s == L'\n') CeBufAdd(e, L"\\n");
        else if (*s != L'\r') { one[0] = *s; CeBufAdd(e, one); }
    }
    if (e.bad) b.bad = true;
    int n = e.n ? WideCharToMultiByte(CP_UTF8, 0, e.s, (int)e.n, 0, 0, 0, 0) : 0;
    char *u = n > 0 ? (char *)malloc((size_t)n) : 0;
    if (n > 0 && !u) b.bad = true;
    if (u) {
        WideCharToMultiByte(CP_UTF8, 0, e.s, (int)e.n, u, n, 0, 0);
        CeBytesAdd(b, u, (size_t)n);
    }
    free(u);
    free(e.s);
}
static void CeSerialize(const CeEvent *const *list, int count, CeBytes &b) {
    CeBytesStr(b, "VF1CE");
    CeBytesStr(b, "\t1\r\n");
    for (int i = 0; i < count; ++i) {
        const CeEvent &e = *list[i];
        CeBytesStr(b, "E\t");
        CeBytesText(b, e.title);
        CeBytesStr(b, CeEventRisky(e) ? "\t1\t" : "\t0\t");
        CeBytesInt(b, e.pageCount);
        CeBytesStr(b, "\r\n");
        for (int p = 0; p < e.pageCount; ++p) {
            const CePage &page = e.pages[p];
            CeBytesStr(b, "P\t");
            CeBytesText(b, page.text);
            CeBytesStr(b, "\t");
            CeBytesInt(b, page.choiceCount);
            CeBytesStr(b, "\r\n");
            for (int c = 0; c < page.choiceCount; ++c) {
                const CeChoice &ch = page.choices[c];
                CeBytesStr(b, "C\t");
                CeBytesText(b, ch.label);
                CeBytesStr(b, "\t");
                CeBytesInt(b, ch.outcomeCount);
                CeBytesStr(b, "\r\n");
                for (int o = 0; o < ch.outcomeCount; ++o) {
                    const CeOutcome &oc = ch.outcomes[o];
                    CeBytesStr(b, "O\t");
                    CeBytesInt(b, oc.weight);
                    CeBytesStr(b, "\t");
                    CeBytesInt(b, oc.next);
                    CeBytesStr(b, "\t");
                    CeBytesInt(b, oc.effectCount);
                    CeBytesStr(b, "\t");
                    CeBytesText(b, oc.result);
                    CeBytesStr(b, "\r\n");
                    for (int k = 0; k < oc.effectCount; ++k) {
                        const CeEffect &x = oc.effects[k];
                        CeBytesStr(b, "X\t");
                        CeBytesInt(b, x.code);
                        CeBytesStr(b, "\t");
                        CeBytesInt(b, x.a);
                        CeBytesStr(b, "\t");
                        CeBytesInt(b, x.b);
                        CeBytesStr(b, "\t");
                        CeBytesInt(b, x.target);
                        CeBytesStr(b, "\r\n");
                    }
                }
            }
        }
    }
}

// The whole file, through a new file beside it that then replaces it (MoveFileEx): a failed save leaves the old
// file as it was. False when it could not be saved.
// A file that was not read whole (gCeWrittenDamaged) is first copied aside, kept as it was, beside it as "Written
// Custom Events.dat.damaged" (then .damaged2 ... .damaged99; an earlier one is never replaced: VF2's own, #669, the
// VV-to-VF porting audit 2026-12-10); when it cannot be, nothing is saved (gCeSaveWhy says why).
static bool CeSaveWritten(const CeEvent *const *list, int count) {
    gCeSaveWhy = 0;
    wchar_t path[MAX_PATH], temp[MAX_PATH];
    if (!CeWrittenPath(path, MAX_PATH, true) || wcslen(path) + 12 >= MAX_PATH) return false;
    wcscpy_s(temp, MAX_PATH, path);
    wcscat_s(temp, MAX_PATH, L".new");
    CeBytes b = {};
    CeSerialize(list, count, b);
    if (b.bad) { free(b.p); return false; }
    if (gCeWrittenDamaged) {
        bool aside = false;
        for (int k = 1; k <= 99 && !aside; ++k) {
            wchar_t kept[MAX_PATH];
            wcscpy_s(kept, MAX_PATH, path);                                  // a file's name: never translated
            wcscat_s(kept, MAX_PATH, L".damaged");
            if (k > 1) {
                wchar_t number[8];
                _itow_s(k, number, 8, 10);
                wcscat_s(kept, MAX_PATH, number);
            }
            if (CopyFileW(path, kept, TRUE)) { aside = true; break; }       // never over an earlier one
            DWORD error = GetLastError();
            if (error == ERROR_FILE_NOT_FOUND) { aside = true; break; }    // it is gone already: nothing to keep
            if (error != ERROR_FILE_EXISTS) break;
        }
        if (!aside) {
            free(b.p);
            gCeSaveWhy = TR(L"Written Custom Events.dat was not read whole, and a copy of it could not be set aside "
                            L"(as Written Custom Events.dat.damaged), so nothing was saved and none of its events "
                            L"were lost.");
            return false;
        }
    }
    HANDLE f = CreateFileW(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (f == INVALID_HANDLE_VALUE) { free(b.p); return false; }
    DWORD put = 0;
    bool saved = WriteFile(f, b.p, (DWORD)b.n, &put, 0) && put == b.n && FlushFileBuffers(f);
    CloseHandle(f);
    free(b.p);
    if (!saved || !MoveFileExW(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(temp);
        return false;
    }
    gCeWrittenDamaged = false;              // the file now holds exactly what is in memory (its copy is aside)
    return true;
}

// Written event `at` (0-based among the written ones; their count: a new one) replaced by `ev` (0: deleted). The
// file is saved first; only a saved change is made in the list, so a failed save changes nothing.
static bool CeCommitWritten(int at, CeEvent *ev) {
    int written = gCustomEventCount - gCompiledEventCount;
    if (at < 0 || at > written || (!ev && at == written) || (ev && at == written && written >= CE_MAX_WRITTEN))
        return false;
    const CeEvent *list[CE_MAX_WRITTEN + 1];
    int n = 0;
    for (int i = 0; i <= written; ++i) {
        if (i == at) { if (ev) list[n++] = ev; continue; }
        if (i < written) list[n++] = &gCustomEvents[gCompiledEventCount + i];
    }
    if (!CeSaveWritten(list, n)) return false;
    CeEvent *slot = &gCustomEvents[gCompiledEventCount + at];
    if (!ev) {
        CeEventFree(*slot);
        memmove(slot, slot + 1, (size_t)(written - at - 1) * sizeof(CeEvent));
        --gCustomEventCount;
        memset(&gCustomEvents[gCustomEventCount], 0, sizeof(CeEvent));
    } else {
        if (at < written) CeEventFree(*slot);
        else ++gCustomEventCount;
        *slot = *ev;
    }
    return true;
}

// ---- the dialogs' small parts
// A list box as wide as its widest row (its horizontal scroll bar), so no row is ever cut.
static void CeListWidth(HWND list) {
    HDC dc = GetDC(list);
    HGDIOBJ old = SelectObject(dc, (HGDIOBJ)SendMessageW(list, WM_GETFONT, 0, 0));
    int rows = (int)SendMessageW(list, LB_GETCOUNT, 0, 0), widest = 0;
    for (int i = 0; i < rows; ++i) {
        int n = (int)SendMessageW(list, LB_GETTEXTLEN, i, 0);
        wchar_t *s = n >= 0 ? (wchar_t *)malloc(((size_t)n + 1) * sizeof(wchar_t)) : 0;
        if (!s) continue;
        SendMessageW(list, LB_GETTEXT, i, (LPARAM)s);
        SIZE size = {};
        GetTextExtentPoint32W(dc, s, n, &size);
        if (size.cx > widest) widest = size.cx;
        free(s);
    }
    SelectObject(dc, old);
    ReleaseDC(list, dc);
    SendMessageW(list, LB_SETHORIZONTALEXTENT, widest + 8, 0);
}

// "12 / 60" under a box, and "too long" past the limit (the box itself never cuts what is typed or pasted).
static void CeShowCount(HWND dlg, int box, int counter, int most) {
    wchar_t *t = CeBoxText(dlg, box);
    int n = t ? CeLetters(t) : 0;
    free(t);
    wchar_t s[120];
    if (n > most) swprintf(s, 120, TR(L"%d / %d: too long"), n, most);
    else swprintf(s, 120, L"%d / %d", n, most);
    SetDlgItemTextW(dlg, counter, s);
}

static int CeSelectedRow(HWND dlg, int id) { return (int)SendDlgItemMessageW(dlg, id, LB_GETCURSEL, 0, 0); }

static int CeComboValue(HWND dlg, int id) {
    int row = (int)SendDlgItemMessageW(dlg, id, CB_GETCURSEL, 0, 0);
    return row < 0 ? 0 : (int)SendDlgItemMessageW(dlg, id, CB_GETITEMDATA, row, 0);
}
static void CeComboAdd(HWND dlg, int id, const wchar_t *text, int value) {
    int row = (int)SendDlgItemMessageW(dlg, id, CB_ADDSTRING, 0, (LPARAM)text);
    if (row >= 0) SendDlgItemMessageW(dlg, id, CB_SETITEMDATA, row, value);
}

// An outcome in one line: its chance, its first words and its effects.
static void CeOutcomeRow(const CeOutcome &o, int total, wchar_t *out, int cap) {
    CeBuf b = {};
    if (o.result && o.result[0]) {
        wchar_t words[64];
        int k = 0;
        const wchar_t *s = o.result;
        for (; *s && k < 56; ++s) words[k++] = *s == L'\r' || *s == L'\n' ? L' ' : *s;
        words[k] = 0;
        CeBufAdd(b, words);
        if (*s) CeBufAdd(b, L"...");
    } else {
        CeBufAdd(b, TR(L"(no words)"));
    }
    for (int k = 0; k < o.effectCount; ++k) {
        wchar_t line[300];
        CeEffectText(o.effects[k], line, 300);
        CeBufAdd(b, k ? L"; " : L"  |  ");
        CeBufAdd(b, line);
    }
    if (!o.effectCount) { CeBufAdd(b, L"  |  "); CeBufAdd(b, TR(L"(no effect)")); }
    swprintf(out, cap, TR(L"Chance %d in %d: %ls"), o.weight, total, CeBufText(b));
    free(b.s);
}

// ---- the Outcome window: its chance, its words (Result) and its effects
enum { ID_WO_WEIGHT = 1560, ID_WO_WEIGHT_NOTE, ID_WO_RESULT, ID_WO_EFFECTS, ID_WO_KIND, ID_WO_FROM, ID_WO_TO, ID_WO_WHO,
       ID_WO_SICK, ID_WO_HINT, ID_WO_ADD, ID_WO_REMOVE };
struct CeOutcomeEdit { CeOutcome *o; bool single; };   // single: the OK button's one outcome (no chance to set)

static void CeFillEffects(HWND dlg, const CeOutcome &o, int select) {
    HWND list = GetDlgItem(dlg, ID_WO_EFFECTS);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    for (int k = 0; k < o.effectCount; ++k) {
        wchar_t line[300];
        CeEffectText(o.effects[k], line, 300);
        SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
    }
    if (select >= o.effectCount) select = o.effectCount - 1;
    SendMessageW(list, LB_SETCURSEL, select, 0);
    CeListWidth(list);
    EnableWindow(GetDlgItem(dlg, ID_WO_REMOVE), o.effectCount > 0);
}

static void CeShowKind(HWND dlg) {
    int code = CeComboValue(dlg, ID_WO_KIND), amounts = CeKindAmounts(code);
    EnableWindow(GetDlgItem(dlg, ID_WO_FROM), amounts > 0);
    EnableWindow(GetDlgItem(dlg, ID_WO_TO), amounts == 2);
    EnableWindow(GetDlgItem(dlg, ID_WO_WHO), CeKindWho(code));
    EnableWindow(GetDlgItem(dlg, ID_WO_SICK), code == CE_SICK);
    SetDlgItemTextW(dlg, ID_WO_HINT, CeKindHint(code));
}

static INT_PTR CALLBACK CeOutcomeProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeOutcomeEdit *e = (CeOutcomeEdit *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG: {
        SetWindowLongPtrW(dlg, DWLP_USER, lp);
        e = (CeOutcomeEdit *)lp;
        SetDlgItemInt(dlg, ID_WO_WEIGHT, e->o->weight, FALSE);
        EnableWindow(GetDlgItem(dlg, ID_WO_WEIGHT), !e->single);
        SetDlgItemTextW(dlg, ID_WO_WEIGHT_NOTE, e->single ? TR(L"The OK button has this one outcome.")
                                                         : TR(L"How likely it is, against the answer's other outcomes."));
        SendDlgItemMessageW(dlg, ID_WO_RESULT, EM_SETLIMITTEXT, 0, 0);   // never cut: a long result is refused on OK
        SetDlgItemTextW(dlg, ID_WO_RESULT, e->o->result ? e->o->result : L"");
        for (int code = CE_MONEY; code <= CE_CLEAN_YARD; ++code) CeComboAdd(dlg, ID_WO_KIND, CeKindName(code), code);
        SendDlgItemMessageW(dlg, ID_WO_KIND, CB_SETCURSEL, 0, 0);
        CeComboAdd(dlg, ID_WO_WHO, TR(L"The event's person"), CE_TARGET_PERSON);
        CeComboAdd(dlg, ID_WO_WHO, TR(L"Everyone"), CE_TARGET_EVERYONE);
        SendDlgItemMessageW(dlg, ID_WO_WHO, CB_SETCURSEL, 0, 0);
        CeComboAdd(dlg, ID_WO_SICK, TR(L"Allergies"), 6);
        CeComboAdd(dlg, ID_WO_SICK, TR(L"An upset stomach"), 2);
        SendDlgItemMessageW(dlg, ID_WO_SICK, CB_SETCURSEL, 0, 0);
        CeFillEffects(dlg, *e->o, 0);
        CeShowKind(dlg);
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_WO_KIND && HIWORD(wp) == CBN_SELCHANGE) { CeShowKind(dlg); return TRUE; }
        if (HIWORD(wp) != BN_CLICKED) return TRUE;
        if (id == ID_WO_ADD) {
            if (e->o->effectCount >= CE_MAX_EFFECTS) { Message(dlg, TR(L"An outcome has at most 16 effects.")); return TRUE; }
            wchar_t from[64], to[64];
            GetDlgItemTextW(dlg, ID_WO_FROM, from, 64);
            GetDlgItemTextW(dlg, ID_WO_TO, to, 64);
            CeEffect x;
            const wchar_t *why;
            if (!CeEffectFromBoxes(CeComboValue(dlg, ID_WO_KIND), from, to, CeComboValue(dlg, ID_WO_WHO),
                                   CeComboValue(dlg, ID_WO_SICK), gContentFilters, &x, &why)) {
                Message(dlg, why);
                return TRUE;
            }
            e->o->effects[e->o->effectCount++] = x;
            CeFillEffects(dlg, *e->o, e->o->effectCount - 1);
            SetDlgItemTextW(dlg, ID_WO_FROM, L"");
            SetDlgItemTextW(dlg, ID_WO_TO, L"");
        } else if (id == ID_WO_REMOVE) {
            int k = CeSelectedRow(dlg, ID_WO_EFFECTS);
            if (k < 0 || k >= e->o->effectCount) return TRUE;
            memmove(&e->o->effects[k], &e->o->effects[k + 1], (size_t)(e->o->effectCount - k - 1) * sizeof(CeEffect));
            --e->o->effectCount;
            CeFillEffects(dlg, *e->o, k);
        } else if (id == IDOK) {
            long long weight = 1;
            if (!e->single) {
                wchar_t s[32];
                GetDlgItemTextW(dlg, ID_WO_WEIGHT, s, 32);
                if (!CeWhole(s, &weight) || weight < 1 || weight > CE_MAX_WEIGHT) {
                    Message(dlg, TR(L"The chance is a whole number from 1 to 1,000: an outcome with 3 comes three "
                                    L"times as often as one with 1."));
                    return TRUE;
                }
            }
            wchar_t *result = CeBoxText(dlg, ID_WO_RESULT);
            if (!result) return TRUE;
            if (CeLetters(result) > CE_MAX_TEXT) {
                free(result);
                Message(dlg, TR(L"The result is longer than 20,000 characters. A result has 0 to 20,000 characters."));
                return TRUE;
            }
            free(e->o->result);
            e->o->result = result;
            e->o->weight = (int)weight;
            EndDialog(dlg, 1);
        } else if (id == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &CeOutcomeTemplate() {
    static Template t;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP, line = ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP,
                combo = CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP,
                list = LBS_NOTIFY | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP;
    t.Begin(TR_N(L"Outcome"), 360, 290);
    t.Item(STATIC, SS_LEFT, 8, 10, 70, 10, -1, TR_N(L"Chance (1-1,000):"));
    t.Item(EDIT, line | ES_NUMBER, 80, 8, 44, 13, ID_WO_WEIGHT, L"");
    t.Item(STATIC, SS_LEFT, 130, 10, 222, 10, ID_WO_WEIGHT_NOTE, L"");
    t.Item(STATIC, SS_LEFT, 8, 28, 344, 10, -1,
           TR_N(L"Result: the words shown after the answer (may be empty; {name} works here too):"));
    t.Item(EDIT, ES_MULTILINE | ES_WANTRETURN | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 8, 40, 344, 64,
           ID_WO_RESULT, L"");
    t.Item(BUTTON, BS_GROUPBOX, 8, 108, 344, 154, -1, TR_N(L"Effects (up to 16)"));
    t.Item(LISTBOX, list, 16, 120, 328, 50, ID_WO_EFFECTS, L"");
    t.Item(STATIC, SS_LEFT, 16, 178, 34, 10, -1, TR_N(L"Effect:"));
    t.Item(COMBOBOX, combo, 52, 176, 120, 100, ID_WO_KIND, L"");
    t.Item(STATIC, SS_LEFT, 178, 178, 32, 10, -1, TR_N(L"Amount:"));
    t.Item(EDIT, line, 212, 176, 50, 13, ID_WO_FROM, L"");
    t.Item(STATIC, SS_LEFT, 266, 178, 20, 10, -1, TR_N(L"to:"));
    t.Item(EDIT, line, 288, 176, 52, 13, ID_WO_TO, L"");
    t.Item(STATIC, SS_LEFT, 16, 196, 34, 10, -1, TR_N(L"Who:"));
    t.Item(COMBOBOX, combo, 52, 194, 120, 60, ID_WO_WHO, L"");
    t.Item(STATIC, SS_LEFT, 178, 196, 36, 10, -1, TR_N(L"Sickness:"));
    t.Item(COMBOBOX, combo, 216, 194, 124, 60, ID_WO_SICK, L"");
    t.Item(STATIC, SS_LEFT, 16, 212, 328, 26, ID_WO_HINT, L"");
    t.Item(BUTTON, push, 16, 242, 80, 14, ID_WO_ADD, TR_N(L"Add Effect"));
    t.Item(BUTTON, push, 100, 242, 80, 14, ID_WO_REMOVE, TR_N(L"Remove Effect"));
    t.Item(STATIC, SS_LEFT, 186, 244, 158, 14, -1, TR_N(L"Add Effect puts the boxes' effect in the list."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 228, 268, 60, 16, IDOK, TR_N(L"OK"));
    t.Item(BUTTON, push, 292, 268, 60, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

// The outcome window on a copy of `target`; OK puts the copy in its place, Cancel keeps `target` as it was.
static bool CeEditOutcome(HWND owner, CeOutcome &target, bool single) {
    CeOutcome work;
    if (!CeOutcomeCopy(work, target)) return false;
    CeOutcomeEdit e = { &work, single };
    if (DialogBoxIndirectParamW(Module, CeOutcomeTemplate().Get(), owner, CeOutcomeProc, (LPARAM)&e) == 1) {
        CeOutcomeFree(target);
        target = work;
        return true;
    }
    CeOutcomeFree(work);
    return false;
}

// ---- the Answer window: its button words and its outcomes
enum { ID_WA_LABEL = 1530, ID_WA_COUNT, ID_WA_LIST, ID_WA_ADD, ID_WA_EDIT, ID_WA_REMOVE };

static void CeFillOutcomes(HWND dlg, const CeChoice &c, int select) {
    HWND list = GetDlgItem(dlg, ID_WA_LIST);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    int total = 0;
    for (int o = 0; o < c.outcomeCount; ++o) total += c.outcomes[o].weight;
    for (int o = 0; o < c.outcomeCount; ++o) {
        wchar_t line[1000];
        CeOutcomeRow(c.outcomes[o], total, line, 1000);
        SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
    }
    if (select >= c.outcomeCount) select = c.outcomeCount - 1;
    SendMessageW(list, LB_SETCURSEL, select, 0);
    CeListWidth(list);
    EnableWindow(GetDlgItem(dlg, ID_WA_EDIT), c.outcomeCount > 0);
    EnableWindow(GetDlgItem(dlg, ID_WA_REMOVE), c.outcomeCount > 0);
}

static INT_PTR CALLBACK CeAnswerProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeChoice *c = (CeChoice *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG:
        SetWindowLongPtrW(dlg, DWLP_USER, lp);
        c = (CeChoice *)lp;
        SetDlgItemTextW(dlg, ID_WA_LABEL, c->label ? c->label : L"");
        CeShowCount(dlg, ID_WA_LABEL, ID_WA_COUNT, CE_MAX_CHOICE);
        CeFillOutcomes(dlg, *c, 0);
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_WA_LABEL && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_WA_LABEL, ID_WA_COUNT, CE_MAX_CHOICE); return TRUE; }
        int row = CeSelectedRow(dlg, ID_WA_LIST);
        if (id == ID_WA_ADD && HIWORD(wp) == BN_CLICKED) {
            if (c->outcomeCount >= CE_MAX_OUTCOMES) { Message(dlg, TR(L"An answer has at most 8 outcomes.")); return TRUE; }
            CeOutcome &slot = c->outcomes[c->outcomeCount];
            if (!CeOutcomeNew(slot)) return TRUE;
            if (CeEditOutcome(dlg, slot, false)) {
                ++c->outcomeCount;
                CeFillOutcomes(dlg, *c, c->outcomeCount - 1);
            } else {
                CeOutcomeFree(slot);
            }
        } else if ((id == ID_WA_EDIT && HIWORD(wp) == BN_CLICKED) || (id == ID_WA_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            if (row >= 0 && row < c->outcomeCount && CeEditOutcome(dlg, c->outcomes[row], false))
                CeFillOutcomes(dlg, *c, row);
        } else if (id == ID_WA_REMOVE && HIWORD(wp) == BN_CLICKED) {
            if (row < 0 || row >= c->outcomeCount) return TRUE;
            CeOutcomeFree(c->outcomes[row]);
            memmove(&c->outcomes[row], &c->outcomes[row + 1], (size_t)(c->outcomeCount - row - 1) * sizeof(CeOutcome));
            --c->outcomeCount;
            memset(&c->outcomes[c->outcomeCount], 0, sizeof(CeOutcome));
            CeFillOutcomes(dlg, *c, row);
        } else if (id == IDOK && HIWORD(wp) == BN_CLICKED) {
            wchar_t *label = CeBoxText(dlg, ID_WA_LABEL);
            if (!label) return TRUE;
            const wchar_t *why = !label[0] ? TR(L"An answer needs its button words (1 to 60 characters).")
                               : CeLetters(label) > CE_MAX_CHOICE
                               ? TR(L"The button words are longer than 60 characters. They have 1 to 60 characters.")
                               : c->outcomeCount < 1
                               ? TR(L"An answer has 1 to 8 outcomes. Click Add... to add one (an outcome with no words "
                                    L"and no effects just closes the popup).")
                               : 0;
            if (why) { free(label); Message(dlg, why); return TRUE; }
            free(c->label);
            c->label = label;
            EndDialog(dlg, 1);
        } else if (id == IDCANCEL && HIWORD(wp) == BN_CLICKED) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &CeAnswerTemplate() {
    static Template t;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Begin(TR_N(L"Answer"), 330, 204);
    t.Item(STATIC, SS_LEFT, 8, 10, 60, 10, -1, TR_N(L"Button words:"));
    t.Item(EDIT, ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP, 70, 8, 186, 13, ID_WA_LABEL, L"");
    t.Item(STATIC, SS_LEFT, 260, 10, 62, 10, ID_WA_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 8, 28, 314, 10, -1,
           TR_N(L"Its outcomes: when it is clicked, one of them happens, picked by the chances."));
    t.Item(LISTBOX, LBS_NOTIFY | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP, 8, 40, 230, 124,
           ID_WA_LIST, L"");
    t.Item(BUTTON, push, 244, 40, 78, 14, ID_WA_ADD, TR_N(L"Add..."));
    t.Item(BUTTON, push, 244, 56, 78, 14, ID_WA_EDIT, TR_N(L"Edit..."));
    t.Item(BUTTON, push, 244, 72, 78, 14, ID_WA_REMOVE, TR_N(L"Remove"));
    t.Item(STATIC, SS_LEFT, 8, 168, 314, 10, -1, TR_N(L"Up to 8 outcomes. Double-click one to edit it."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 196, 182, 60, 16, IDOK, TR_N(L"OK"));
    t.Item(BUTTON, push, 262, 182, 60, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

static bool CeEditChoice(HWND owner, CeChoice &target) {
    CeChoice work;
    if (!CeChoiceCopy(work, target)) return false;
    if (DialogBoxIndirectParamW(Module, CeAnswerTemplate().Get(), owner, CeAnswerProc, (LPARAM)&work) == 1) {
        CeChoiceFree(target);
        target = work;
        return true;
    }
    CeChoiceFree(work);
    return false;
}

// ---- the Write an Event window
enum { ID_WE_TITLE = 1500, ID_WE_COUNT, ID_WE_TEXT, ID_WE_ANSWERS, ID_WE_ADD, ID_WE_EDIT, ID_WE_REMOVE, ID_WE_HAPPENS,
       ID_WE_HAPPENS_NOTE };
struct CeWriter { CeDraft d; int index; };   // index: the event's place in gCustomEvents (-1: new); after OK, its place

static void CeFillAnswers(HWND dlg, const CeDraft &d, int select) {
    HWND list = GetDlgItem(dlg, ID_WE_ANSWERS);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    for (int k = 0; k < d.answerCount; ++k) {
        wchar_t line[400];
        if (d.answers[k].outcomeCount == 1) swprintf(line, 400, TR(L"%.80ls  (1 outcome)"), d.answers[k].label);
        else swprintf(line, 400, TR(L"%.80ls  (%d outcomes)"), d.answers[k].label, d.answers[k].outcomeCount);
        SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
    }
    if (select >= d.answerCount) select = d.answerCount - 1;
    SendMessageW(list, LB_SETCURSEL, select, 0);
    CeListWidth(list);
    EnableWindow(GetDlgItem(dlg, ID_WE_ADD), d.answerCount < CE_MAX_CHOICES);
    EnableWindow(GetDlgItem(dlg, ID_WE_EDIT), d.answerCount > 0);
    EnableWindow(GetDlgItem(dlg, ID_WE_REMOVE), d.answerCount > 0);
    EnableWindow(GetDlgItem(dlg, ID_WE_HAPPENS), d.answerCount == 0);
    wchar_t note[1000];
    if (d.answerCount) wcscpy_s(note, 1000, TR(L"Each answer has its own outcomes."));
    else CeOutcomeRow(d.ok.outcomes[0], d.ok.outcomes[0].weight, note, 1000);
    SetDlgItemTextW(dlg, ID_WE_HAPPENS_NOTE, note);
}

static INT_PTR CALLBACK CeWriterProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeWriter *w = (CeWriter *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG:
        SetWindowLongPtrW(dlg, DWLP_USER, lp);
        w = (CeWriter *)lp;
        SendDlgItemMessageW(dlg, ID_WE_TEXT, EM_SETLIMITTEXT, 0, 0);   // never cut: a long text is refused on OK
        SetDlgItemTextW(dlg, ID_WE_TITLE, w->d.title);
        SetDlgItemTextW(dlg, ID_WE_TEXT, w->d.text);
        CeShowCount(dlg, ID_WE_TITLE, ID_WE_COUNT, CE_MAX_TITLE);
        CeFillAnswers(dlg, w->d, 0);
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_WE_TITLE && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_WE_TITLE, ID_WE_COUNT, CE_MAX_TITLE); return TRUE; }
        CeDraft &d = w->d;
        int row = CeSelectedRow(dlg, ID_WE_ANSWERS);
        if (id == ID_WE_ADD && HIWORD(wp) == BN_CLICKED) {
            if (d.answerCount >= CE_MAX_CHOICES) { Message(dlg, TR(L"An event has at most 4 answers.")); return TRUE; }
            CeChoice &slot = d.answers[d.answerCount];
            if (!CeChoiceNew(slot)) return TRUE;
            if (!CeOutcomeNew(slot.outcomes[0])) { CeChoiceFree(slot); return TRUE; }
            slot.outcomeCount = 1;                       // one outcome to begin with: nothing happens, the popup closes
            if (CeEditChoice(dlg, slot)) {
                ++d.answerCount;
                CeFillAnswers(dlg, d, d.answerCount - 1);
            } else {
                CeChoiceFree(slot);
            }
        } else if ((id == ID_WE_EDIT && HIWORD(wp) == BN_CLICKED) || (id == ID_WE_ANSWERS && HIWORD(wp) == LBN_DBLCLK)) {
            if (row >= 0 && row < d.answerCount && CeEditChoice(dlg, d.answers[row])) CeFillAnswers(dlg, d, row);
        } else if (id == ID_WE_REMOVE && HIWORD(wp) == BN_CLICKED) {
            if (row < 0 || row >= d.answerCount) return TRUE;
            CeChoiceFree(d.answers[row]);
            memmove(&d.answers[row], &d.answers[row + 1], (size_t)(d.answerCount - row - 1) * sizeof(CeChoice));
            --d.answerCount;
            memset(&d.answers[d.answerCount], 0, sizeof(CeChoice));
            CeFillAnswers(dlg, d, row);
        } else if (id == ID_WE_HAPPENS && HIWORD(wp) == BN_CLICKED) {
            if (!d.answerCount && CeEditOutcome(dlg, d.ok.outcomes[0], true)) CeFillAnswers(dlg, d, 0);
        } else if (id == IDOK && HIWORD(wp) == BN_CLICKED) {
            wchar_t *title = CeBoxText(dlg, ID_WE_TITLE), *text = CeBoxText(dlg, ID_WE_TEXT);
            const wchar_t *why = title && text ? CeDraftProblem(title, text, d, gContentFilters) : L"";
            CeEvent ev;
            if (!why && !CeEventFromDraft(d, title, text, ev)) why = L"";
            int at = w->index >= 0 ? w->index - gCompiledEventCount : gCustomEventCount - gCompiledEventCount;
            if (!why && !CeCommitWritten(at, &ev)) {
                CeEventFree(ev);
                why = gCeSaveWhy ? gCeSaveWhy : TR(L"The event could not be saved, so nothing was changed.");
            }
            free(title);
            free(text);
            if (why) {
                if (why[0]) Message(dlg, why);
                return TRUE;
            }
            w->index = gCompiledEventCount + at;
            EndDialog(dlg, 1);
        } else if (id == IDCANCEL && HIWORD(wp) == BN_CLICKED) {
            EndDialog(dlg, 0);                           // Cancel, Esc: nothing of this window is kept or saved
        }
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;   // the X: the same as Cancel
    }
    return FALSE;
}

static Template &CeWriterTemplate() {
    static Template t;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Begin(TR_N(L"Write an Event"), 400, 300);
    t.Item(STATIC, SS_LEFT, 8, 10, 40, 10, -1, TR_N(L"Title:"));
    t.Item(EDIT, ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP, 50, 8, 270, 13, ID_WE_TITLE, L"");
    t.Item(STATIC, SS_LEFT, 326, 10, 66, 10, ID_WE_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 8, 26, 40, 10, -1, TR_N(L"Text:"));
    t.Item(EDIT, ES_MULTILINE | ES_WANTRETURN | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 50, 24, 342, 90,
           ID_WE_TEXT, L"");
    t.Item(STATIC, SS_LEFT, 50, 116, 342, 22, -1,
           TR_N(L"{name} in the text or a result is the first name of the family member the event is about (someone "
                L"at home, picked when it plays). Up to 20,000 characters."));
    t.Item(BUTTON, BS_GROUPBOX, 8, 142, 384, 104, -1, TR_N(L"Answers (up to 4; with none, the popup has one OK button)"));
    t.Item(LISTBOX, LBS_NOTIFY | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP, 16, 156, 288,
           60, ID_WE_ANSWERS, L"");
    t.Item(BUTTON, push, 310, 156, 74, 14, ID_WE_ADD, TR_N(L"Add..."));
    t.Item(BUTTON, push, 310, 172, 74, 14, ID_WE_EDIT, TR_N(L"Edit..."));
    t.Item(BUTTON, push, 310, 188, 74, 14, ID_WE_REMOVE, TR_N(L"Remove"));
    t.Item(BUTTON, push, 16, 222, 96, 14, ID_WE_HAPPENS, TR_N(L"What happens..."));
    t.Item(STATIC, SS_LEFT, 118, 220, 266, 22, ID_WE_HAPPENS_NOTE, L"");
    t.Item(STATIC, SS_LEFT, 8, 250, 384, 24, -1,
           TR_N(L"An event written here has one page; pages that branch are written in the patcher's Custom Events "
                L"folder. OK saves it on this computer, apart from the patcher's own files, so patching again keeps "
                L"it."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 268, 278, 60, 16, IDOK, TR_N(L"OK"));
    t.Item(BUTTON, push, 332, 278, 60, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

// The Write an Event window for a new event (index -1) or written event `index`: its place in gCustomEvents once
// saved, or -1 (Cancel: nothing changed, nothing saved).
static int CeWriteDialog(HWND owner, int index) {
    CeWriter w;
    if (!CeDraftFrom(w.d, index >= 0 ? &gCustomEvents[index] : 0)) return -1;
    w.index = index;
    INT_PTR done = DialogBoxIndirectParamW(Module, CeWriterTemplate().Get(), owner, CeWriterProc, (LPARAM)&w);
    CeDraftFree(w.d);
    return done == 1 ? w.index : -1;
}

// ---- the Custom Events window: the list, the picked event described beside it, and its buttons
// A written event the Content Filters keep out now (F08 ticked after it was written: its sickness): listed, marked
// "kept out by your Content Filters" and never played, as in the Virtual Families 2 patcher. (The patcher already left
// out the compiled events a filter keeps out.)
static bool CeKeptOut(const CeEvent &ev) {
    return ev.written && (gContentFilters & kCeSickFilter) && CeEventSickens(ev);
}

// What the event is: its words, its answers, each answer's outcomes with their chances and what each changes.
static void CeDescribe(const CeEvent &ev, CeBuf &b) {
    wchar_t line[700];
    CeBufAdd(b, ev.title);
    CeBufAdd(b, L"\r\n");
    CeBufAdd(b, ev.written ? TR(L"Written in the game: Edit... changes it, Delete removes it.")
                           : TR(L"From the patcher's Custom Events folder."));
    CeBufAdd(b, L"\r\n");
    if (ev.risky || CeEventRisky(ev)) {
        CeBufAdd(b, TR(L"Risky: it can lower health or set the food to 0, so it asks \"at your own risk\" before it "
                       L"plays."));
        CeBufAdd(b, L"\r\n");
    }
    if (CeKeptOut(ev)) {
        CeBufAdd(b, TR(L"It can make someone sick, which your Content Filters keep out (F08), so it is not played."));
        CeBufAdd(b, L"\r\n");
    }
    for (int p = 0; p < ev.pageCount; ++p) {
        const CePage &page = ev.pages[p];
        CeBufAdd(b, L"\r\n");
        if (ev.pageCount > 1) {
            swprintf(line, 700, TR(L"Page %d of %d:"), p + 1, ev.pageCount);
            CeBufAdd(b, line);
            CeBufAdd(b, L"\r\n");
        }
        CeBufAdd(b, page.text);
        CeBufAdd(b, L"\r\n");
        if (!page.choiceCount) { CeBufAdd(b, TR(L"It has one OK button, which changes nothing.")); CeBufAdd(b, L"\r\n"); }
        for (int c = 0; c < page.choiceCount; ++c) {
            const CeChoice &ch = page.choices[c];
            CeBufAdd(b, L"\r\n");
            if (ch.label && ch.label[0]) swprintf(line, 700, TR(L"Answer %d: %.80ls"), c + 1, ch.label);
            else wcscpy_s(line, 700, TR(L"The OK button:"));
            CeBufAdd(b, line);
            CeBufAdd(b, L"\r\n");
            int total = 0;
            for (int o = 0; o < ch.outcomeCount; ++o) total += ch.outcomes[o].weight;
            for (int o = 0; o < ch.outcomeCount; ++o) {
                const CeOutcome &oc = ch.outcomes[o];
                const wchar_t *indent = ch.outcomeCount > 1 ? L"        " : L"    ";
                if (ch.outcomeCount > 1) {
                    swprintf(line, 700, TR(L"Chance %d in %d:"), oc.weight, total);
                    CeBufAdd(b, L"    ");
                    CeBufAdd(b, line);
                    CeBufAdd(b, L"\r\n");
                }
                if (oc.result && oc.result[0]) { CeBufAdd(b, indent); CeBufAdd(b, oc.result); CeBufAdd(b, L"\r\n"); }
                for (int k = 0; k < oc.effectCount; ++k) {
                    CeEffectText(oc.effects[k], line, 700);
                    CeBufAdd(b, indent);
                    CeBufAdd(b, L"- ");
                    CeBufAdd(b, line);
                    CeBufAdd(b, L"\r\n");
                }
                if (!oc.effectCount) { CeBufAdd(b, indent); CeBufAdd(b, TR(L"(no effect)")); CeBufAdd(b, L"\r\n"); }
                if (oc.next >= 0) {
                    swprintf(line, 700, TR(L"Then page %d."), oc.next + 1);
                    CeBufAdd(b, indent);
                    CeBufAdd(b, line);
                    CeBufAdd(b, L"\r\n");
                }
            }
        }
    }
}

static int CeSelectedEvent(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_CE_LIST);
    int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    int index = row < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, row, 0);
    return index >= 0 && index < gCustomEventCount ? index : -1;
}

static void CeShowSelected(HWND dlg) {
    int index = CeSelectedEvent(dlg);
    CeBuf b = {};
    if (index >= 0) CeDescribe(gCustomEvents[index], b);
    SetDlgItemTextW(dlg, ID_CE_DESC, CeBufText(b));
    free(b.s);
    bool written = index >= 0 && gCustomEvents[index].written;
    EnableWindow(GetDlgItem(dlg, ID_CE_PLAY), index >= 0);
    EnableWindow(GetDlgItem(dlg, ID_CE_EDIT), written);
    EnableWindow(GetDlgItem(dlg, ID_CE_DELETE), written);
}

// The list, filled in one go (200 lines: 19 ms one by one, 2 ms so), event `select` picked.
static void CeFillList(HWND dlg, int select) {
    HWND list = GetDlgItem(dlg, ID_CE_LIST);
    SendMessageW(list, WM_SETREDRAW, FALSE, 0);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    int pick = 0;
    for (int i = 0; i < gCustomEventCount; ++i) {
        wchar_t line[400];
        if (gCustomEvents[i].written)
            swprintf(line, 400, TR(L"%.80ls  (written in the game)"), gCustomEvents[i].title);
        else
            wcsncpy_s(line, 400, gCustomEvents[i].title ? gCustomEvents[i].title : L"", _TRUNCATE);
        if (CeKeptOut(gCustomEvents[i])) {          // listed, marked, never played (CeKeptOut)
            wcsncat_s(line, 400, L" - ", _TRUNCATE);
            wcsncat_s(line, 400, TR(L"kept out by your Content Filters"), _TRUNCATE);
        }
        int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        if (row >= 0) SendMessageW(list, LB_SETITEMDATA, row, i);
        if (i == select && row >= 0) pick = row;
    }
    SendMessageW(list, WM_SETREDRAW, TRUE, 0);
    InvalidateRect(list, 0, TRUE);
    SendMessageW(list, LB_SETCURSEL, pick, 0);
    CeListWidth(list);
    CeShowSelected(dlg);
}

static INT_PTR CALLBACK CustomEventsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        CeFillList(dlg, 0);
        wchar_t s[800];
        if (gCustomEventCount)
            swprintf(s, 800, TR(L"Your own events: from the patcher's Custom Events folder, and the ones written here in "
                                L"the game. The picked one pops up as soon as the Upgrades menu is closed. Price: $%d. "
                                L"An event written here has one page (pages that branch are written in the Custom "
                                L"Events folder)."), CustomEventCost());
        else
            wcscpy_s(s, 800, TR(L"No custom events yet. Click Write a New Event... to write one here, or write them in "
                                L"the patcher's Custom Events folder (see the example file there), then click "
                                L"Enable/Disable Patches."));
        SetDlgItemTextW(dlg, ID_CE_NOTE, s);
        if (gCeLoadWhy[0] && !gCeLoadTold) {           // an event that was not loaded, and why (once a session)
            gCeLoadTold = true;
            Message(dlg, gCeLoadWhy);
        }
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_CE_LIST && HIWORD(wp) == LBN_SELCHANGE) { CeShowSelected(dlg); return TRUE; }
        int index = CeSelectedEvent(dlg);
        int written = gCustomEventCount - gCompiledEventCount;
        if (id == ID_CE_PLAY || (id == ID_CE_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            if (index < 0) break;
            wchar_t s[400];
            // a written event the Content Filters now keep out (F08 ticked after it was written) is not played
            if (CeKeptOut(gCustomEvents[index])) {
                Message(dlg, TR(L"This event can make someone sick, and your Content Filters keep serious illness out "
                                L"(F08). Edit the event to take the sickness out, or untick F08 in the patcher."));
                CeLogPurchase(PURCHASE_REFUSED, index, CustomEventCost(),
                              LOG_EN(L"the Content Filters keep serious illness out (F08)"));
                break;
            }
            if (CurrentMoney() < CustomEventCost()) {
                swprintf(s, 400, TR(L"A custom event costs $%d, and you don't have enough money."), CustomEventCost());
                Message(dlg, s);
                swprintf(s, 400, LOG_EN(L"not enough money ($%.0f)"), CurrentMoney());
                CeLogPurchase(PURCHASE_REFUSED, index, CustomEventCost(), s);
                break;
            }
            swprintf(s, 400, TR(L"%.80ls\n\nPlay this event for $%d? It pops up as soon as the Upgrades menu is "
                                L"closed."),
                     gCustomEvents[index].title, CustomEventCost());
            if (!Confirm(dlg, s)) {
                CeLogPurchase(PURCHASE_CANCELLED, index, CustomEventCost(), LOG_EN(L"No on the price question"));
                break;
            }
            // The Virtual Villagers patcher's rule for risky (never crashing) effects: allowed, at the player's own risk.
            if ((gCustomEvents[index].risky || CeEventRisky(gCustomEvents[index]))
                && MessageBoxW(dlg, TR(L"This event can lower health or set the food to 0. Do this at your own risk?"),
                               TR(L"Virtual Families 1 Fun Patcher"),
                               MB_OKCANCEL | MB_DEFBUTTON2 | MB_ICONWARNING) != IDOK) {
                CeLogPurchase(PURCHASE_CANCELLED, index, CustomEventCost(),
                              LOG_EN(L"Cancel on the at-your-own-risk question"));
                break;
            }
            gCustomPending = index + 1;
            EndDialog(dlg, 1);
        } else if (id == ID_CE_WRITE && HIWORD(wp) == BN_CLICKED) {
            if (written >= CE_MAX_WRITTEN) {
                Message(dlg, TR(L"There can be at most 200 events written in the game. Delete one first."));
                break;
            }
            int made = CeWriteDialog(dlg, -1);
            if (made >= 0) CeFillList(dlg, made);
        } else if (id == ID_CE_EDIT && HIWORD(wp) == BN_CLICKED) {
            if (index < 0 || !gCustomEvents[index].written) break;
            if (gCustomEvents[index].pageCount != 1) {
                Message(dlg, TR(L"This event has more than one page, so it can't be edited here."));
                break;
            }
            int made = CeWriteDialog(dlg, index);
            if (made >= 0) CeFillList(dlg, made);
        } else if (id == ID_CE_DELETE && HIWORD(wp) == BN_CLICKED) {
            if (index < 0 || !gCustomEvents[index].written) break;
            wchar_t s[400];
            swprintf(s, 400, TR(L"Delete \"%.80ls\"? It is removed from this computer and can't be brought back."),
                     gCustomEvents[index].title);
            if (!ConfirmRisky(dlg, s)) break;
            if (!CeCommitWritten(index - gCompiledEventCount, 0)) {
                Message(dlg, gCeSaveWhy ? gCeSaveWhy : TR(L"The event could not be deleted, so nothing was changed."));
                break;
            }
            CeFillList(dlg, index < gCustomEventCount ? index : gCustomEventCount - 1);
        } else if (id == IDCANCEL) {
            EndDialog(dlg, 0);                           // Cancel, Esc: nothing played, nothing charged
            CeLogPurchase(PURCHASE_CANCELLED, -1, CustomEventCost(), LOG_EN(L"Cancel (or Esc)"));
        }
        return TRUE;
    }
    case WM_CLOSE:                                       // the X: the same as Cancel
        EndDialog(dlg, 0);
        CeLogPurchase(PURCHASE_CANCELLED, -1, CustomEventCost(), LOG_EN(L"the window's X"));
        return TRUE;
    }
    return FALSE;
}

static Template &CustomEventsTemplate() {
    static Template t;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Begin(TR_N(L"Custom Events"), 440, 262);
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP,
           8, 8, 172, 196, ID_CE_LIST, L"");
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 186, 8, 246, 196,
           ID_CE_DESC, L"");
    t.Item(STATIC, SS_LEFT, 8, 208, 424, 26, ID_CE_NOTE, L"");
    t.Item(BUTTON, push, 8, 240, 90, 16, ID_CE_WRITE, TR_N(L"Write a New Event..."));
    t.Item(BUTTON, push, 102, 240, 54, 16, ID_CE_EDIT, TR_N(L"Edit..."));
    t.Item(BUTTON, push, 160, 240, 54, 16, ID_CE_DELETE, TR_N(L"Delete"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 282, 240, 86, 16, ID_CE_PLAY, TR_N(L"Play This Event"));
    t.Item(BUTTON, push, 372, 240, 60, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

// True when an event was picked (the Upgrades menu then closes).
static bool ShowCustomEvents(HWND owner) {
    LoadCustomEvents();
    return DialogBoxIndirectParamW(Module, CustomEventsTemplate().Get(), owner, CustomEventsProc, 0) == 1;
}
