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
// as the Virtual Villagers patcher's Custom Island Event opens on its editor (VVFP repository dialog 302; the area
// 1 spec, 2026-12-11); "From the library..." lists every event to play, edit or delete. The one queued plays as soon
// as the store's windows close, for Pick an Event's price ($2,000; free with Free and Guaranteed Cheats). A custom
// event is never part of the game's random draw, so the game's own events keep exactly their odds. Its popup is the
// game's own Random Event popup, whose text scrolls: no text is ever cut.
// The event's person ({name}, "person" effects) is a family member at home, drawn with this DLL's own random numbers,
// as are an outcome among several and an amount "5 to 50": the game's rand() is never called more often.
// Effects (EFFECT_CODES): only what the game's own events or the patcher's proven cheats already do, through the same
// code: MoneyAdjust, FoodAdjust (clamps at 0), the Villager Cheats' stat fields (kept in 0..100; lowering health stops at
// 1, so only an event that sets health to 0 kills: CE_HEALTH_SET, by the game's own SetHealth), SetSymptom 2 / 6 (the Power Failure's and Allergy Season's), CureVillager, PromoteVillager
// (Professional Career Training's AdvanceCareer, only someone with a career), SpawnMess (The Blowing Trash's slots),
// SpawnWeedsInYard (The Free Lawn Service's), CleanHouse / CleanGarden (Housekeeping / Landscaping Services).
// A gender presentation (CE_PRESENTATION, the Virtual Villagers patcher's effect "presentation", code 23: the
// VVFP repository's docs/event-collection/cie-v6-binary.md section 34) goes through vf1gender.dll's own
// VF1Gender_SetPresentation, as the Villager Cheats' Looks area does (looks_page.inc SetPresentationLogged): only that
// DLL's Gender Presentation file is written, never the save. The DLL is found with GetModuleHandle and GetProcAddress,
// never loaded here; without it the change is not made and the outcome's line says so (CePresentationMake).
// A sex change (CE_SEX_CHANGE, the Virtual Villagers patcher's "sex_change", code 22: cie-v6-binary.md section 29) goes
// through the same DLL's VF1Gender_ChangeSex, as the Looks area's Change sex does: that DLL writes the sex the game
// keeps, tells the other DLLs and writes the Family History record (CeSexChangeMake).
// A new hairstyle (CE_HAIR, More Events' "Hair: random"; the owner: "hairstyles can change. same as vv") is the
// Virtual Villagers patcher's appearance effect with "head": "random" (VVFP repository
// docs/event-collection/cie-v6-binary.md section 22; story_graph.inc CG_LOOK_RANDOM, CGE_APPEARANCE): the person's head
// row becomes any row of the game's own sheet but the current one, written as Change Appearance writes it (CeHairMake).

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
// `name`: a Rename's new first name (none: a random one). `made` (a CE_LIKE .. CE_GIVE_TRAY_ITEM effect, while its
// outcome is shown): 1 made, -1 refused, 0 not yet; never in a file.
enum { CE_MAX_NAME = 18 };                    // the letters of a Rename's name (vf1_custom_events.MAX_NAME)
struct CeEffect { int code, a, b, target; wchar_t name[2 * CE_MAX_NAME + 1]; int made; };
// `condition`: its If: (0 none, CE_IF_PRESENTATION), the last field of its compiled line when it has one
struct CeOutcome { int weight, next, effectCount; wchar_t *result; CeEffect *effects; int condition; };
struct CeChoice { wchar_t *label; int outcomeCount; CeOutcome *outcomes; };
struct CePage { wchar_t *text; int choiceCount; CeChoice *choices; };
// kind: CE_KIND_POPUP or CE_KIND_EMAIL (0, a More Events' or an unfinished one, is a popup); subject and from: an
// e-mail's ("" or 0: the title, "Your Neighbors"); drawWeight and natural: how it comes by itself. A version 1 or 2 file
// has none of these: a popup, weight 1, natural.
struct CeEvent {
    wchar_t *title; bool risky; int pageCount; CePage *pages; bool written;
    int kind; wchar_t *subject, *from; int drawWeight; bool natural;
};
enum { CE_KIND_POPUP = 1, CE_KIND_EMAIL = 2 };   // the compiled file's numbers (vf1_custom_events.KINDS)
static bool CeIsEmail(const CeEvent &ev) { return ev.kind == CE_KIND_EMAIL; }
// CE_MAX_WRITTEN: the events written in the game (Write an Event, below), after the compiled ones
enum { CE_MAX_EVENTS = 200, CE_MAX_PAGES = 32, CE_MAX_CHOICES = 7, CE_MAX_OUTCOMES = 8, CE_MAX_EFFECTS = 16,
       CE_MAX_WRITTEN = 200 };
// CE_CHOICES_BEFORE_3: a page's most answers in a version 1 or 2 file
enum { CE_CHOICES_BEFORE_3 = 4, CE_MAX_HEADER = 60, CE_MAX_DRAW_WEIGHT = 10000 };
enum { CE_MONEY = 1, CE_FOOD, CE_FOOD_SET, CE_HAPPINESS, CE_HEALTH, CE_ENERGY, CE_FED, CE_SICK, CE_CURE, CE_PROMOTE,
       CE_HOUSE_MESS, CE_WEEDS, CE_CLEAN_HOUSE, CE_CLEAN_YARD };
// More Events' own effects (more_events.inc; vf1_more_events.MORE_CODES). A player's Custom Events.dat can never hold
// them: the reader stops at a code past CE_CLEAN_YARD.
enum { CE_COLLECTIBLE = CE_CLEAN_YARD + 1, CE_TRAY_ITEM, CE_REMOVE_SOCK, CE_GROUP, CE_WEATHER };
// The gender presentation (vf1_custom_events.EFFECT_CODES "presentation"): a = 1 the other sex's style, 0 their own
// again; b = 0 in a file (CeLinesFor keeps 1 made / -1 refused there while the outcome is shown). Both lists have it.
enum { CE_PRESENTATION = CE_WEATHER + 1 };
// A new hairstyle for the event's person (vf1_more_events.MORE_CODES "hair", More Events only: a player's
// Custom Events.dat never holds it, the reader stops at it); b as CE_PRESENTATION's: 1 made, -1 refused (CeLinesFor).
enum { CE_HAIR = CE_PRESENTATION + 1 };
// A sex change for the event's person (vf1_custom_events.EFFECT_CODES "sex_change"): a = b = 0 in a file; b as
// CE_PRESENTATION's: 1 made, -1 refused (CeLinesFor).
enum { CE_SEX_CHANGE = CE_HAIR + 1 };
// The effects of a version 3 file (vf1_custom_events.EFFECT_KEYWORDS_3; made by custom_event_effects.inc), for the
// event's person: a like or a dislike (a: its place in the game's list), the age (a: years, b 1: set), a new first name,
// a hairstyle (as CE_HAIR); for the house: a child adopted or the couple's own (a: years, b: 0 boy, 1 girl, 2 either), a
// collectible and a tray item (as CE_COLLECTIBLE, CE_TRAY_ITEM). 27 is the Virtual Families 2 patcher's sex change.
enum { CE_LIKE = CE_SEX_CHANGE + 1, CE_DISLIKE, CE_AGE, CE_RENAME, CE_NEW_HAIR = CE_RENAME + 2, CE_ADOPT, CE_CHILD,
       CE_GIVE_COLLECTIBLE, CE_GIVE_TRAY_ITEM };
// A stat set to a number, 0 to 100 (vf1_custom_events.EFFECT_CODES "happiness_set" ..), for the event's person or everyone.
// Health 0 is a death (CeKills): the owner, 2026-12-30.
enum { CE_HAPPINESS_SET = CE_GIVE_TRAY_ITEM + 1, CE_HEALTH_SET, CE_ENERGY_SET, CE_FED_SET };
static bool CeIsStatSet(int code) { return code >= CE_HAPPINESS_SET && code <= CE_FED_SET; }
static bool CeIsNewEffect(int code) { return code >= CE_LIKE && code <= CE_FED_SET && code != CE_RENAME + 1; }
static void CeSetHealth(int person, int health);   // custom_event_effects.inc: the game's own SetHealth
enum { CE_MAX_AGE_CHANGE = 35, CE_AGE_SET_LOW = 5, CE_AGE_SET_HIGH = 75, CE_CHILD_LOW = 2, CE_CHILD_HIGH = 13 };
// custom_event_effects.inc: the change made (once), and its line
static bool CeMadeByCode(int code);           // CE_LIKE .. CE_RENAME, CE_ADOPT, CE_CHILD: the ones with their own code
static int CeNewMake(const CeEffect &x, int person);
static void CeNewLine(const CeEffect &x, int person, wchar_t *out, int cap);
static int CeLikeCount();
static const wchar_t *CeLikeWord(int at, bool dislike);

// An outcome's If: (vf1_custom_events.CONDITIONS): the presentation can be made for the event's person now
// (CePresentationReady).
enum { CE_IF_PRESENTATION = 5 };
// The newest VF1CE version this reads (vf1_custom_events.FORMAT_LINE_3): 1, 2 (If: and Presentation) and 3 (Sex change
// and the effects after it, E lines of 9 fields: the kind, subject, from, draw weight and natural; up to 7 answers on
// a page).
enum { CE_FILE_VERSION = 3 };
enum { CE_TARGET_PERSON = 0, CE_TARGET_EVERYONE = 1, CE_TARGET_OTHERS = 2 };
static bool gCeMore;                          // a More Events event is playing (more_events.inc)
struct CeEffect;
static void MeApplyHouse(const CeEffect &x);   // more_events.inc
static int SetPresentationLogged(int who, int on);   // looks_page.inc
static CeEvent gCustomEvents[CE_MAX_EVENTS + CE_MAX_WRITTEN];
static int gCustomEventCount;
static int gCompiledEventCount;               // gCustomEvents[0..this) are Custom Events.dat's; the rest are written
static bool gCustomEventsLoaded;
static int gCustomPending;                    // the custom event (1-based) to play once the store's windows close
static int gCustomWho = -1;                   // its family member in the picture (a villager slot), or -1: Random
static bool EvMailCanQueue(bool *full);       // event_mail.inc: another bought e-mail can wait on the computer
static int EvMailWhoKind(int who);            // ... the kind of a custom event's e-mail, its family member in it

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
// Once the save folder uses short names it is "Patcher\Events\Written.dat" (../common/save_route.h).
// The folders are made only when one is saved. A test sets gCeWrittenFile (the file) or gCeDataFolder (the patcher
// data folder) first, so it never reads or writes the player's Documents.
static wchar_t gCeWrittenFile[MAX_PATH];
static wchar_t gCeDataFolder[MAX_PATH];
// Every path buffer of the written events' files: the save folder (under MAX_PATH) with "\Virtual Families 1 Patcher
// Data\Custom Events\Written Events.dat" and the longest helper name (".before delete 9999.bak"); a name that does not
// fit is refused, never cut. A path past MAX_PATH (a deep save folder) is read, written, copied and moved by its long
// form (../common/long_path.h vf2_long_wpath), a shorter one by the very call as before.
static const int kCePathCap = MAX_PATH + 128;
static bool CeDataFolder(wchar_t *out, int cap, bool make) {
    if (gCeDataFolder[0]) { wcscpy_s(out, cap, gCeDataFolder); return true; }
    return PatcherDataFolder(out, cap, make);
}
static bool CeWrittenPath(wchar_t *out, int cap, bool make) {
    if (gCeWrittenFile[0]) { wcscpy_s(out, cap, gCeWrittenFile); return true; }
    if (!CeDataFolder(out, cap, false) || wcslen(out) + 40 >= (size_t)cap) return false;
    wcscat_s(out, cap, L"\\Custom Events\\Written Events.dat");
    PlaceFile(out, cap, make);
    return true;
}

// Before 2026-12-11 the written events were "...\Virtual Families 1 Patcher Data\Written Custom Events.dat". That
// file is copied to the new place once, while the new one is not there yet; the old file is kept, never deleted or
// changed, and the Family History log says so. True when it was copied.
static bool CeMoveWritten() {
    if (gCeWrittenFile[0]) return false;
    wchar_t folder[kCePathCap], old[kCePathCap], now[kCePathCap];
    wchar_t oldForm[VF2_LONG_ROOM], nowForm[VF2_LONG_ROOM];
    if (!CeDataFolder(folder, kCePathCap, false) || wcslen(folder) + 40 >= (size_t)kCePathCap) return false;
    swprintf(old, kCePathCap, L"%ls\\Written Custom Events.dat", folder);
    PlaceFile(old, kCePathCap, false);
    const wchar_t *oldAt = vf2_long_wpath(old, oldForm);
    DWORD was = oldAt ? GetFileAttributesW(oldAt) : INVALID_FILE_ATTRIBUTES;
    if (was == INVALID_FILE_ATTRIBUTES || (was & FILE_ATTRIBUTE_DIRECTORY)) return false;       // nothing to move
    if (!CeWrittenPath(now, kCePathCap, false)) return false;
    const wchar_t *nowAt = vf2_long_wpath(now, nowForm);
    if (!nowAt || GetFileAttributesW(nowAt) != INVALID_FILE_ATTRIBUTES) return false;
    if (!CeWrittenPath(now, kCePathCap, true) || !CopyFileW(oldAt, nowAt, TRUE)) return false;
    if (LogOn() && LogsRecord)
        LogsRecord(LOG_EN(L"Custom Events moved"), -1,
                   LOG_EN(L"Moved: the events written before 2026-12-11 were copied to the file the written events are kept "
                          L"in now.\nThe old file is kept.\n"));
    return true;
}

static void CeLoadFile(const wchar_t *path, int limit, bool written);
static int CeLetters(const wchar_t *s);

// A field that is only digits, `low` to `high`; else false.
static bool CeFieldNumber(const char *s, int n, int low, int high, int *out) {
    if (n < 1 || n > 9) return false;
    int v = 0;
    for (int i = 0; i < n; ++i) {
        if (s[i] < '0' || s[i] > '9') return false;
        v = v * 10 + (s[i] - '0');
    }
    *out = v;
    return v >= low && v <= high;
}

// A version 3 E line's fields past the page count (vf1_custom_events.compile_events): kind, subject, from, draw weight
// and natural. False when one is not what the patcher writes; only an e-mail has a subject or a sender.
static bool CeReadHeader(CeEvent &ev, char **field, const int *len) {
    int natural = 0;
    if (!CeFieldNumber(field[4], len[4], CE_KIND_POPUP, CE_KIND_EMAIL, &ev.kind)
        || !CeFieldNumber(field[7], len[7], 1, CE_MAX_DRAW_WEIGHT, &ev.drawWeight)
        || !CeFieldNumber(field[8], len[8], 0, 1, &natural))
        return false;
    ev.natural = natural == 1;
    ev.subject = CeText(field[5], len[5]);
    ev.from = CeText(field[6], len[6]);
    if (!ev.subject || !ev.from) return false;
    if (!CeIsEmail(ev) && (ev.subject[0] || ev.from[0])) return false;
    return CeLetters(ev.subject) <= CE_MAX_HEADER && CeLetters(ev.from) <= CE_MAX_HEADER;
}

// The writer's limits (CE_MAX_MONEY / CE_MAX_FOOD below; the patcher's MAX_MONEY / MAX_FOOD): the loader checks every
// amount against them again, so a damaged or hand-edited file can never push a huge amount into the game.
static const int kCeFileMaxMoney = 1000000, kCeFileMaxFood = 100000;
static wchar_t gCeLoadWhy[400];               // why an event (and every one after it) was not loaded, or empty
// The library's read-only "Not offered:" note (VV's story_graph.inc cg_lib.problems; the area 1 spec, 2026-12-11):
// one line "<file or event>: <why>" for each file that was not read whole and each event that is not offered. It
// replaces the one-time message box the Custom Events window showed before.
static wchar_t gCeNotOffered[4000];
static void CeNotOffered(const wchar_t *what, const wchar_t *why) {
    wchar_t line[600];
    _snwprintf_s(line, 600, _TRUNCATE, L"%ls: %ls\r\n", what, why);
    wcsncat_s(gCeNotOffered, 4000, line, _TRUNCATE);
}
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

// A version 3 effect as vf1_custom_events._effect_3 makes it (its Content Filter apart: CeEffectValid).
static bool CeNewEffectValid(const CeEffect &x) {
    if (CeIsStatSet(x.code))
        return (x.target == CE_TARGET_PERSON || x.target == CE_TARGET_EVERYONE) && !x.name[0] && !x.b
            && x.a >= 0 && x.a <= 100;
    if (x.target != CE_TARGET_PERSON || (x.name[0] && x.code != CE_RENAME)) return false;
    switch (x.code) {
    case CE_LIKE: case CE_DISLIKE: return x.a >= 0 && x.a < CeLikeCount() && !x.b;
    case CE_AGE:
        return x.b ? x.b == 1 && x.a >= CE_AGE_SET_LOW && x.a <= CE_AGE_SET_HIGH
                   : x.a && x.a >= -CE_MAX_AGE_CHANGE && x.a <= CE_MAX_AGE_CHANGE;
    case CE_ADOPT: case CE_CHILD: return x.a >= CE_CHILD_LOW && x.a <= CE_CHILD_HIGH && x.b >= 0 && x.b <= 2;
    }
    return CeIsNewEffect(x.code) && !x.a && !x.b;
}
// An X line's sixth field, a Rename's name: 1 to CE_MAX_NAME letters.
static bool CeReadName(CeEffect &x, char *s, int n) {
    wchar_t *name = CeText(s, n);
    const int letters = name ? CeLetters(name) : 0;
    const bool ok = letters >= 1 && letters <= CE_MAX_NAME && x.code == CE_RENAME;
    if (ok) wcscpy_s(x.name, name);
    free(name);
    return ok;
}

// The first reason a file's reading stopped (`title`: the event refused, or 0; `what`: what is wrong, or 0: damaged).
static void CeLoadRefused(const wchar_t *path, const wchar_t *title, const wchar_t *what) {
    const wchar_t *slash = wcsrchr(path, L'\\');
    const wchar_t *file = slash ? slash + 1 : path;
    wchar_t why[400];
    if (title && what)
        swprintf(why, 400, TR(L"\"%.60ls\" and the events after it were not loaded, because its %ls."), title, what);
    else if (title)
        swprintf(why, 400, TR(L"\"%.60ls\" and the events after it were not loaded: the file is damaged there."), title);
    else
        wcscpy_s(why, 400, TR(L"The file is damaged, so the events from that point on were not loaded."));
    CeNotOffered(file, why);
    if (gCeLoadWhy[0]) return;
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
    wchar_t why[200];
    swprintf(why, 200, TR(L"It has more than %d events, so only the first %d were loaded."), limit, limit);
    CeNotOffered(CeFileName(path), why);
    if (gCeLoadWhy[0]) return;
    swprintf(gCeLoadWhy, 400, TR(L"%ls has more than %d events, so only the first %d were loaded."),
             CeFileName(path), limit, limit);
}

// A file that ends inside its last event (cut off while it was written or copied).
static void CeLoadCutOff(const wchar_t *path, const wchar_t *title) {
    wchar_t why[200];
    swprintf(why, 200, TR(L"It ends in the middle of \"%.60ls\", so that event was not loaded."), title ? title : L"");
    CeNotOffered(CeFileName(path), why);
    if (gCeLoadWhy[0]) return;
    swprintf(gCeLoadWhy, 400, TR(L"%ls ends in the middle of \"%.60ls\", so that event was not loaded."),
             CeFileName(path), title ? title : L"");
}

// A file written by a newer patcher (its VF1CE version is past CE_FILE_VERSION): none of its events were loaded, and
// it is never called damaged. The Virtual Villagers patcher refuses a .cieg version it does not know the same way
// (story_graph.inc cg_load).
static void CeLoadNewer(const wchar_t *path) {
    const wchar_t *why = TR(L"This event file was written by a newer patcher; update to use it.");
    CeNotOffered(CeFileName(path), why);
    if (gCeLoadWhy[0]) return;
    swprintf(gCeLoadWhy, 400, L"%ls: %ls", CeFileName(path), why);
}

// A file that is there but could not be read (locked, or not a file): none of its events were loaded.
static void CeLoadUnread(const wchar_t *path) {
    CeNotOffered(CeFileName(path), TR(L"It could not be read, so none of its events were loaded."));
    if (gCeLoadWhy[0]) return;
    swprintf(gCeLoadWhy, 400, TR(L"%ls could not be read, so none of its events were loaded."), CeFileName(path));
}

// Custom Events.dat (the patcher's), then the events written in the game; each read once.
static void LoadCustomEvents() {
    if (gCustomEventsLoaded) return;
    gCustomEventsLoaded = true;
    InitSettingsPath();
    wchar_t path[kCePathCap];
    wcscpy_s(path, MAX_PATH, SettingsPath);
    wchar_t *slash = wcsrchr(path, L'\\');
    if (slash) {
        wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - path), L"Custom Events.dat");
        CeLoadFile(path, CE_MAX_EVENTS, false);
    }
    gCompiledEventCount = gCustomEventCount;
    CeMoveWritten();                               // the old "Written Custom Events.dat", copied once (and logged)
    if (CeWrittenPath(path, kCePathCap, false)) CeLoadFile(path, CE_MAX_WRITTEN, true);
}

// Reads one whole file (at most `limit` events, after those already read); an event that is not complete or breaks
// a limit stops the reading (the earlier ones stay).
static void CeLoadFile(const wchar_t *path, int limit, bool written) {
    const int first = gCustomEventCount, last = first + limit;
    wchar_t form[VF2_LONG_ROOM];
    const wchar_t *at = vf2_long_wpath(path, form);
    HANDLE f = at ? CreateFileW(at, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0) : INVALID_HANDLE_VALUE;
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
    enum { FIELDS = 10 };                 // one more than the longest line has (E in version 3: 9)
    char *line = data, *field[FIELDS];
    int len[FIELDS];
    bool header = false, newer = false;
    int version = 0;                      // the file's VF1CE version: 2 when it can hold Presentation and If:, 3 more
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
        int n = CeFields(line, field, len, FIELDS);
        char kind = len[0] == 1 ? field[0][0] : 0;
        if (!header) {
            version = n == 2 && len[0] == 5 && strncmp(field[0], "VF1CE", 5) == 0 ? atoi(field[1]) : 0;
            if (version > CE_FILE_VERSION) {
                CeLoadNewer(path);
                newer = true;
                break;
            }
            header = version >= 1;
            if (!header) bad = true;
        } else if (kind == 'E' && n == (version >= 3 ? 9 : 4) && !pages && !choices && !outcomes && !effects
                   && gCustomEventCount < last) {
            int count = atoi(field[3]);
            if (count < 1 || count > CE_MAX_PAGES) { bad = true; break; }
            ev = &gCustomEvents[gCustomEventCount];
            ev->title = CeText(field[1], len[1]);
            ev->risky = field[2][0] == '1';
            ev->written = written;
            ev->kind = CE_KIND_POPUP;
            ev->drawWeight = 1;
            ev->natural = true;
            ev->subject = ev->from = 0;
            ev->pageCount = 0;
            ev->pages = (CePage *)calloc(count, sizeof(CePage));
            pages = count;
            if (!ev->title || !ev->pages || (version >= 3 && !CeReadHeader(*ev, field, len))) bad = true;
        } else if (kind == 'P' && n == 3 && ev && pages && !choices && !outcomes && !effects) {
            int count = atoi(field[2]);
            if (count < 0 || count > (version >= 3 ? CE_MAX_CHOICES : CE_CHOICES_BEFORE_3)) { bad = true; break; }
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
        } else if (kind == 'O' && (n == 5 || n == 6) && choice && outcomes && !effects) {
            int count = atoi(field[3]);
            if (count < 0 || count > CE_MAX_EFFECTS) { bad = true; break; }
            outcome = &choice->outcomes[choice->outcomeCount++];
            --outcomes;
            outcome->weight = atoi(field[1]);
            outcome->next = atoi(field[2]);
            outcome->result = CeText(field[4], len[4]);
            outcome->effects = count ? (CeEffect *)calloc(count, sizeof(CeEffect)) : 0;
            outcome->effectCount = 0;
            outcome->condition = n == 6 ? atoi(field[5]) : 0;
            effects = count;
            if (outcome->weight < 1 || outcome->next < -1 || outcome->next >= CE_MAX_PAGES || !outcome->result
                || (count && !outcome->effects) || (n == 6 && (version < 2 || outcome->condition != CE_IF_PRESENTATION)))
                bad = true;
        } else if (kind == 'X' && (n == 5 || n == 6) && outcome && effects) {
            CeEffect *x = &outcome->effects[outcome->effectCount++];
            --effects;
            x->code = atoi(field[1]); x->a = atoi(field[2]); x->b = atoi(field[3]); x->target = atoi(field[4]);
            if (n == 6 && !CeReadName(*x, field[5], len[5])) {
                bad = true;
            } else if (CeIsNewEffect(x->code)) {
                bad = version < 3 || !CeNewEffectValid(*x);
            } else if (((x->code < CE_MONEY || x->code > CE_CLEAN_YARD) && x->code != CE_PRESENTATION
                 && x->code != CE_SEX_CHANGE)
                || (x->code == CE_PRESENTATION && version < 2) || (x->code == CE_SEX_CHANGE && version < 3)) {
                bad = true;
            } else if (x->code == CE_SEX_CHANGE && (x->a || x->b || x->target)) {
                bad = true;
            } else if (x->code == CE_PRESENTATION && ((x->a != 0 && x->a != 1) || x->b || x->target)) {
                bad = true;
            } else if (const wchar_t *what = CeFileAmountProblem(*x)) {
                CeLoadRefused(path, ev->title, what);   // refused whole: it is never counted, so never used in part
                bad = true;
            }
        } else if (n == 1 && len[0] == 0) {
            // a blank line
        } else if (kind == 'E' && n == (version >= 3 ? 9 : 4) && !pages && !choices && !outcomes && !effects) {   // one past the limit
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
    if (bad || ev || newer) whole = false;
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

// ---- the gender presentation (CE_PRESENTATION): vf1gender.dll's own exports, looked up by name, never loaded here
static void *CeGenderProc(const char *name) {
    HMODULE m = GetModuleHandleW(L"vf1gender.dll");
    return m ? (void *)GetProcAddress(m, name) : 0;
}
// If: presentation available -- the change can be made for `person` now: vf1gender.dll is in the game (its row,
// Change Sex and Gender Presentation, is on), its draws are installed (its Startup succeeded: VF1Gender_Presentation
// is -1 until then, and for anyone it does not know), and its writer is there. The export alone is not enough: the
// DLL is loaded even when its Startup failed. The Virtual Villagers patcher's check is the same: "installed", not
// "loaded" (gender_presentation.h VVFP_GP_INSTALLED, VvfpGenderPresentationInstalled).
static bool CePresentationReady(int person) {
    typedef int (__cdecl *PresentationFn)(int);
    PresentationFn now = (PresentationFn)CeGenderProc("VF1Gender_Presentation");
    return person >= 0 && CeGenderProc("VF1Gender_SetPresentation") && now && now(person) >= 0;
}
static bool CeConditionHolds(int condition, int person) {
    return condition == 0 || (condition == CE_IF_PRESENTATION && CePresentationReady(person));
}
// The person's gender presentation set (on 1: the other sex's style; 0: their own again), once, as the Looks area
// sets it (SetPresentationLogged: the Family History log's "Appearance changed" when the look drawn changed). False:
// not made -- nobody, vf1gender.dll not in the game, it does not know the person, or its file could not be written.
static bool CePresentationMake(int person, int on) {
    if (!CePresentationReady(person)) return false;
    return SetPresentationLogged(person, on ? 1 : 0) == 1;
}

// ---- a sex change (CE_SEX_CHANGE): vf1gender.dll's VF1Gender_ChangeSex, looked up the same way
// The sex the game keeps for `person` now (0 male, 1 female), or -1: vf1gender.dll is not in the game or not started,
// nobody at home there, or a sex the game does not use.
static int CeSexNow(int person) {
    typedef int (__cdecl *NowFn)(int, int *, int *, int *);
    NowFn now = (NowFn)CeGenderProc("VF1Gender_Now");
    int sex = -1, head = 0, body = 0;
    if (person < 0 || !now || now(person, &sex, &head, &body) != 1) return -1;
    return sex == 0 || sex == 1 ? sex : -1;
}
static bool CeSexChangeReady(int person) { return CeGenderProc("VF1Gender_ChangeSex") && CeSexNow(person) >= 0; }
// The person's sex changed to the other one, once, as the Looks area's Change sex makes it (vf1gender.dll writes its own
// "Appearance changed" record). False: not made -- as CePresentationMake's.
static bool CeSexChangeMake(int person) {
    typedef int (__cdecl *ChangeFn)(int);
    if (!CeSexChangeReady(person)) return false;
    return ((ChangeFn)CeGenderProc("VF1Gender_ChangeSex"))(person) == 1;
}

// ---- a new hairstyle (CE_HAIR): the Virtual Villagers patcher's "head": "random". Virtual Families 1 has no hair field
// and no dye: the head row (+0x2A60) is the face and hairstyle, one of AppearanceRows (0-49) of the person's own sex's
// sheet, and every row fits every age (vf1fun.cpp Head). VV's rule (story_graph.inc CGE_APPEARANCE): any row of the
// game's count but the villager's current one -- the roll k in 0 .. rows - 2, taken one up from the current row on.
// The rows `now` may change to among `rows` (0: none).
static int CeHairChoices(int rows, int now) { return rows < 1 ? 0 : rows - (now >= 0 && now < rows ? 1 : 0); }
// The row roll `roll` (0 .. CeHairChoices - 1) gives: never `now`.
static int CeHairRow(int now, int roll) { return now >= 0 && roll >= now ? roll + 1 : roll; }
// If: hair available -- another hairstyle can be given to `person` now: a living family member at home with a row
// other than their own to change to.
static bool CeHairReady(int person) {
    return person >= 0 && person < VillagerSlots && VillagerPresent(person)
        && CeHairChoices(AppearanceRows, *Head(person)) > 0;
}
// The new hairstyle, drawn with this DLL's own random numbers (never the game's rand()) and written as Change
// Appearance writes a head: Original Looks told first (the patcher's change, never folded into the original look),
// then the Family Tree portrait, Last Names and the Family History log's "Appearance changed" record. The body, the
// head look (vf1headlook.dll) and the skin tone are never touched. False: not made (nobody, or no other row).
static bool CeHairMake(int person) {
    if (!CeHairReady(person)) return false;
    int choices = CeHairChoices(AppearanceRows, *Head(person));
    int row = CeHairRow(*Head(person), (int)CeRandom((unsigned)choices));
    LooksPatcherChange(person);   // Original Looks: the patcher's change, not the game's
    int oldHead = *Head(person), oldBody = *Body(person);
    *Head(person) = row;
    SyncTreeLook(person);
    LastNamesLook(person, oldHead, oldBody);
    LogLook(person, oldHead, oldBody, LOG_EN("Random Event"));
    return true;
}

// One effect on one family member at home.
static void CeApplyToVillager(const CeEffect &x, int i) {
    switch (x.code) {
    case CE_HAPPINESS: *Stat(i, STAT_HAPPINESS) = ClampStat(*Stat(i, STAT_HAPPINESS) + x.a, 0); break;
    case CE_HEALTH: *Stat(i, STAT_HEALTH) = ClampStat(*Stat(i, STAT_HEALTH) + x.a, 1); break;   // lowering never kills
    case CE_ENERGY: *Stat(i, STAT_ENERGY) = ClampStat(*Stat(i, STAT_ENERGY) + x.a, 0); break;
    case CE_FED: *Stat(i, STAT_HUNGER) = ClampStat(*Stat(i, STAT_HUNGER) - x.a, 1); break;      // Fed = 100 - hunger
    case CE_SICK: if (x.a == 2 || x.a == 6) SetSymptom(Villager(i) + 0x2AD4, x.a); break;
    case CE_CURE: CureVillager(i); break;
    case CE_PROMOTE: if (HasCareer(i)) PromoteVillager(i); break;
    case CE_HAPPINESS_SET: *Stat(i, STAT_HAPPINESS) = ClampStat(x.a, 0); break;
    case CE_HEALTH_SET: CeSetHealth(i, ClampStat(x.a, 0)); break;                               // 0: they die
    case CE_ENERGY_SET: *Stat(i, STAT_ENERGY) = ClampStat(x.a, 0); break;
    case CE_FED_SET: *Stat(i, STAT_HUNGER) = 100 - ClampStat(x.a, 0); break;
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
    case CE_PRESENTATION:   // made where its line is written (CeLinesFor: b 1 or -1); else here
        if (!x.b) CePresentationMake(person, x.a);
        return;
    case CE_HAIR:
        if (!x.b) CeHairMake(person);
        return;
    case CE_SEX_CHANGE:
        if (!x.b) CeSexChangeMake(person);
        return;
    }
    if (CeMadeByCode(x.code)) {
        if (!x.made) CeNewMake(x, person);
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
// words, its exact amount written out (VVFP repository native/vvfp_story_upgrades/story_graph.inc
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

static const wchar_t *const gCeSetLines[4][2] = {        // [happiness, health, energy, fed][person, everyone]
    { TR_N(L"{name}'s happiness is now %d."), TR_N(L"Everyone's happiness is now %d.") },
    { TR_N(L"{name}'s health is now %d."), TR_N(L"Everyone's health is now %d.") },
    { TR_N(L"{name}'s energy is now %d."), TR_N(L"Everyone's energy is now %d.") },
    { TR_N(L"{name}'s Fed is now %d."), TR_N(L"Everyone's Fed is now %d.") },
};
// Health set to 0: how the game marks a death (its own old age's SetHealth(0, 2)).
static bool CeKills(const CeEffect &x) { return x.code == CE_HEALTH_SET && x.a == 0; }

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
    if (CeMadeByCode(x.code)) { CeNewLine(x, person, out, cap); return; }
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
    case CE_HAPPINESS_SET: case CE_HEALTH_SET: case CE_ENERGY_SET: case CE_FED_SET:
        if (!CeReachesAnyone(x, person)) return;
        if (CeKills(x)) CeLineCopy(out, cap, who ? TR(L"Everyone dies.") : TR(L"{name} dies."));
        else CeLinef(out, cap, Tr(gCeSetLines[x.code - CE_HAPPINESS_SET][who ? 1 : 0]), n);
        return;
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
    // b: 1 made, -1 refused (CeLinesFor); 0 not made yet (the panel's size): as it could be made now.
    // A refusal is the Virtual Villagers patcher's "could not be made" (story_graph.inc ce_compose_in_once).
    case CE_PRESENTATION:
        if (x.b < 0 || (x.b == 0 && !CePresentationReady(person)))
            CeLineCopy(out, cap, TR(L"The change to {name}'s style could not be made."));
        else
            CeLineCopy(out, cap, x.a ? TR(L"{name} now dresses in the other style.")
                                     : TR(L"{name} is back to their own style."));
        return;
    // VV's "<R>'s head changes." (story_graph.inc CG_AUTO_LINES "head"), for a hairstyle; b as the presentation's
    case CE_HAIR:
        if (x.b < 0 || (x.b == 0 && !CeHairReady(person)))
            CeLineCopy(out, cap, TR(L"The change to {name}'s hairstyle could not be made."));
        else
            CeLineCopy(out, cap, TR(L"{name}'s hairstyle changes."));
        return;
    // VV's "<R> is now male." / "<R> is now female." (CG_AUTO_LINES "sex_change"); made: the sex now is the new one
    case CE_SEX_CHANGE:
        if (x.b < 0 || (x.b == 0 && !CeSexChangeReady(person)))
            CeLineCopy(out, cap, TR(L"The change to {name}'s sex could not be made."));
        else
            CeLineCopy(out, cap, (CeSexNow(person) == 0) == (x.b > 0) ? TR(L"{name} is now male.")
                                                                     : TR(L"{name} is now female."));
        return;
    }
    // CE_WEATHER: Virtual Families 1 has no weather (MeApplyHouse): no line
}

// ---- the Family History log of the event playing (vf1logs.dll's VF1Logs_RandomEventEx): every answer and every effect
// line the popup showed, in English (the log is), each name put in. Begun when an event starts; written once it ends.
typedef void (__cdecl *CeLogFn)(int kind, const wchar_t *title, const wchar_t *choices, int who, const wchar_t *effects,
                                int cost);
enum { CE_LOG_POPUP = 0, CE_LOG_EMAIL = 1, CE_LOG_CUSTOM = 2 };
enum { CE_LOG_CHOICES_CAP = 4096 };
static wchar_t gCeLogChoices[CE_LOG_CHOICES_CAP];
static wchar_t gCeLogEffects[4096];
static wchar_t *CeWithName(const wchar_t *text, int person);

static void CeLogBegin() { gCeLogChoices[0] = gCeLogEffects[0] = 0; }

// The answer picked, by its button words (the area 1 spec, 2026-12-11: "Choice: <words>", "<words>, then <words>";
// no longer a letter), in English with the person's names put in, as the log is.
static void CeLogChoice(const wchar_t *words, int person) {
    if (!words || !words[0]) return;
    bool was = gTrEnglish;
    gTrEnglish = true;
    wchar_t *named = CeWithName(words, person);
    gTrEnglish = was;
    if (gCeLogChoices[0]) wcsncat_s(gCeLogChoices, CE_LOG_CHOICES_CAP, LOG_EN(L", then "), _TRUNCATE);
    wcsncat_s(gCeLogChoices, CE_LOG_CHOICES_CAP, named ? named : words, _TRUNCATE);
    free(named);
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
// `draw` (else its largest, for the panel's size), so the line says exactly what CeApplyAll then makes; a More
// Events money amount is then scaled by Random Events Scale With Money (never a custom event's). `text` gets
// one line per effect that changes something, or stays empty (cut at `cap`: CE_LINES_CAP always holds them all).
static void CeLinesFor(CeEffect *fx, int n, int person, bool draw, wchar_t *text, int cap) {
    text[0] = 0;
    for (int k = 0; k < n; ++k) {
        CeEffect &x = fx[k];
        bool ranged = x.code == CE_MONEY || x.code == CE_FOOD || x.code == CE_WEEDS;
        if (ranged && x.b != x.a) x.a = draw ? CeAmount(x) : (x.b < 0 ? x.a : x.b);
        if (x.code == CE_MONEY && gCeMore) x.a = MsMore(x.a);   // Random Events Scale With Money (money_events.inc)
        if (ranged) x.b = x.a;
        if (x.code == CE_PRESENTATION && draw && !x.b) x.b = CePresentationMake(person, x.a) ? 1 : -1;   // made once
        if (x.code == CE_HAIR && draw && !x.b) x.b = CeHairMake(person) ? 1 : -1;
        if (x.code == CE_SEX_CHANGE && draw && !x.b) x.b = CeSexChangeMake(person) ? 1 : -1;
        if (CeMadeByCode(x.code) && draw && !x.made) x.made = CeNewMake(x, person);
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
    for (int k = 0; k < n; ++k) if (!CeKills(fx[k])) CeApply(fx[k], person);
    for (int k = 0; k < n; ++k) if (CeKills(fx[k])) CeApply(fx[k], person);   // last: the others are for the living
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
    for (int k = 0; k < n; ++k) {
        fx[k] = o.effects[k];
        // a player's hairstyle, collectible and tray item are More Events' own
        if (fx[k].code == CE_NEW_HAIR) fx[k].code = CE_HAIR;
        else if (fx[k].code == CE_GIVE_COLLECTIBLE) fx[k].code = CE_COLLECTIBLE;
        else if (fx[k].code == CE_GIVE_TRAY_ITEM) fx[k].code = CE_TRAY_ITEM;
    }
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
// Events event plays, its other names too ({family}, {spouse}, {he}, {his}, {him}, {himself} and their capitals:
// MeToken). A name is the whole name the Names file keeps (NameW: up to VF1_NAME_BOX_BYTES), so each one has room
// for that much.
enum { CE_NAME_CAP = VF1_NAME_BOX_BYTES + 8 };
static wchar_t *CeWithName(const wchar_t *text, int person) {
    const wchar_t *name = person >= 0 ? NameW((const char *)(Villager(person) + 0x2A44), 0x19) : TR(L"someone");
    wchar_t who[CE_NAME_CAP];
    wcsncpy_s(who, CE_NAME_CAP, name ? name : L"", _TRUNCATE);
    size_t n = wcslen(text), w = wcslen(who), count = 0;
    for (const wchar_t *p = wcschr(text, L'{'); p; p = wcschr(p + 1, L'{')) ++count;
    size_t each = gCeMore ? CE_NAME_CAP : w > 128 ? w : 128;   // what one {...} may become
    size_t room = 2 * n + count * each + 1;   // a More Events line break is shown as CR LF
    wchar_t *out = (wchar_t *)malloc(room * sizeof(wchar_t));
    if (!out) return 0;
    wchar_t *o = out;
    for (const wchar_t *p = text; *p;) {
        size_t used = 0;
        wchar_t word[CE_NAME_CAP];
        const wchar_t *more = gCeMore && *p == L'{' ? MeToken(p, person, &used, word, CE_NAME_CAP) : 0;
        if (wcsncmp(p, L"{name}", 6) == 0) { wcscpy_s(o, w + 1, who); o += w; p += 6; }
        else if (more) { size_t k = wcslen(more); wcscpy_s(o, room - (o - out), more); o += k; p += used; }
        else if (gCeMore && *p == L'\n' && (p == text || p[-1] != L'\r')) { *o++ = L'\r'; *o++ = *p++; }
        else *o++ = *p++;
    }
    *o = 0;
    return out;
}

// ---- the event's popup: the GAME'S OWN Random Event popup (ingame_popup.inc), as the Virtual Villagers patcher shows
// its island events in each game's own dialog (VVFP repository native/shared/one_popup.h): one popup per event,
// in the game's own fonts and art; each answer's outcome replaces the text in it, a next page brings its answers
// again, and the game's own OK ends the event. The text scrolls (nothing is ever cut); up to seven answers.
enum { ID_CE_LIST = 865, ID_CE_PLAY, ID_CE_NOTE, ID_CE_DESC, ID_CE_HELP, ID_CE_EDIT, ID_CE_DELETE };

// A page as it is shown, its words still wide: the title, the text with the person's names put in (a result before
// it when an answer leads on to another page), the page (its choices), and each choice's words (More Events:
// translated, with the person's names). CeComposeFree frees what CeCompose made.
struct CePopup { const wchar_t *title; const wchar_t *text; const CePage *page; const wchar_t *labels[CE_MAX_CHOICES];
                 wchar_t *owned[1 + CE_MAX_CHOICES]; };

static void CeComposeFree(CePopup &p) {
    for (int k = 0; k <= CE_MAX_CHOICES; ++k) { free(p.owned[k]); p.owned[k] = 0; }
}

// `head`: an e-mail's From: and To: lines, shown as they are ({name} is only for the event's own words), or 0.
static void CeCompose(CePopup &p, const wchar_t *title, const wchar_t *before, const wchar_t *text, int person,
                      const CePage *page, const wchar_t *head = 0) {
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
    a = a ? a : b;
    if (head && head[0]) {
        size_t n = wcslen(head) + (a ? wcslen(a) : 0) + 3;
        wchar_t *both = (wchar_t *)malloc(n * sizeof(wchar_t));
        if (both) {
            swprintf(both, n, L"%ls\n\n%ls", head, a ? a : L"");
            free(a);
            a = both;
        }
    }
    p.owned[0] = a;
    p.text = p.owned[0] ? p.owned[0] : L"";
    for (int k = 0; page && k < page->choiceCount && k < CE_MAX_CHOICES; ++k) {
        const wchar_t *label = page->choices[k].label;      // {name} in it is the person's, as in the text
        p.labels[k] = p.owned[1 + k] = CeWithName(gCeMore ? Tr(label) : label, person);
        if (!p.labels[k]) p.labels[k] = label;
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

// The outcome picked by the weights among those whose If: holds now for the event's person (CeConditionHolds), or -1
// when the choice has none. A weight below 1 counts as nothing (the reader and the writer refuse one); weights that
// add up to nothing give the first outcome left, never a remainder by zero.
static int CeRollOutcome(const CeChoice &c, int person) {
    if (c.outcomeCount < 1 || !c.outcomes) return -1;
    int total = 0, first = -1, last = -1;
    for (int o = 0; o < c.outcomeCount; ++o) {
        if (!CeConditionHolds(c.outcomes[o].condition, person)) continue;
        if (first < 0) first = o;
        last = o;
        total += c.outcomes[o].weight > 0 ? c.outcomes[o].weight : 0;
    }
    if (first < 0) return -1;
    if (total <= 0) return first;
    int roll = (int)CeRandom((unsigned)total);
    for (int o = 0; o < c.outcomeCount; ++o) {
        if (!CeConditionHolds(c.outcomes[o].condition, person)) continue;
        roll -= c.outcomes[o].weight;
        if (roll < 0) return o;
    }
    return last;
}

// Family member `i` is living and at home (the Custom Event window's "Family member in the picture:" lists them).
static bool CeAtHome(int i) { return i >= 0 && i < VillagerSlots && VillagerPresent(i) && !Villager(i)[0x13578]; }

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

// The first lines of an event's e-mail (then a blank line and its words): who it is from, and the family it is to.
static void CeEmailHead(const CeEvent &ev, wchar_t *out, int cap) {
    const wchar_t *sender = ev.from && ev.from[0] ? ev.from : TR(L"Your Neighbors");
    unsigned char *gs = (unsigned char *)GameStateGet();
    const wchar_t *family = gs ? NameW((const char *)(gs + 0x1B12C), 0x1C) : L"";    // the save's family name
    wchar_t to[CE_NAME_CAP + 100];
    if (family && family[0]) _snwprintf_s(to, CE_NAME_CAP + 100, _TRUNCATE, TR(L"To: The %ls Family"), family);
    else wcsncpy_s(to, CE_NAME_CAP + 100, TR(L"To: Your Family"), _TRUNCATE);
    _snwprintf_s(out, cap, _TRUNCATE, L"%ls %ls\n%ls", TR(L"From:"), sender, to);
}

// An event's title row: its title, or an e-mail's subject.
static const wchar_t *CeTitleRow(const CeEvent &ev, bool email) {
    return email && ev.subject && ev.subject[0] ? ev.subject : ev.title;
}

// Page `page` (or none: -1) of the event, after `before` (a result, or 0), as the popup shows it (`head`: CeCompose).
static void CePageContent(const CeEvent &ev, const wchar_t *before, int page, int person, IgContent *out,
                          const wchar_t *head = 0) {
    CePopup p;
    bool has = page >= 0 && page < ev.pageCount;
    CeCompose(p, ev.title, before, has ? ev.pages[page].text : 0, person, has ? &ev.pages[page] : 0, head);
    CeContent(p, out);
    CeComposeFree(p);
}

// The answer when no outcome of it can come (its If: is not true and nothing else is left: the patcher keeps such an
// event out, so only a file it did not check can hold one): nothing is made, the event ends, and the popup says
// "(no effect)" -- never a popup that closes with nothing said.
static const CeOutcome kCeNoOutcome = { 1, -1, 0, (wchar_t *)L"", 0, 0 };

// The answer to the page now: its outcome (by weight), its effects, then its result and the next page in the same
// popup. False (the popup closes) when there is nothing more to show.
static bool CeAnswer(int k, IgContent *next) {
    const CeEvent &ev = gCustomEvents[gCePlay.event];
    if (gCePlay.page < 0 || gCePlay.page >= ev.pageCount) return false;
    const CePage &p = ev.pages[gCePlay.page];
    if (k < 0 || k >= p.choiceCount) return false;
    const CeChoice &c = p.choices[k];
    int rolled = CeRollOutcome(c, gCePlay.person);
    if (c.label && c.label[0]) CeLogChoice(c.label, gCePlay.person);   // its words (a page with OK only: none)
    if (rolled < 0) CeLogEffect(LOG_EN(L"No outcome of this answer could come."), gCePlay.person);
    const CeOutcome &o = rolled >= 0 ? c.outcomes[rolled] : kCeNoOutcome;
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
// Every reason is a plain sentence (the area 1 spec, 2026-12-11).
static void CeLogPurchaseTitled(int what, const wchar_t *title, int price, const wchar_t *how) {
    wchar_t line[120] = L"";
    if (title && title[0]) swprintf(line, 120, LOG_EN(L"Event: %.100ls"), title);
    LogPurchase(what, LOG_EN(L"Custom Events"), line, price, how);
}
static void CeLogPurchase(int what, int index, int price, const wchar_t *how) {
    CeLogPurchaseTitled(what, index >= 0 && index < gCustomEventCount ? gCustomEvents[index].title : 0, price, how);
}

// The event playing: its `k`-th later page of many answers, for the panel's room (IgRun).
static bool CeManyAnswers(int k, IgContent *page) {
    const CeEvent &ev = gCustomEvents[gCePlay.event];
    for (int p = 1; p < ev.pageCount; ++p) {
        if (ev.pages[p].choiceCount <= IG_FEW_CHOICES || k-- > 0) continue;
        CePageContent(ev, 0, p, gCePlay.person, page);
        return true;
    }
    return false;
}

// Event `ev` (place `index`) in the game's own popup, or in its e-mail look, to its end. False: it could not be shown,
// and nothing happened. `cost` is what its Family History record says was paid (-1: nothing said).
static bool CePlay(void *scene, int index, int person, bool email, int cost) {
    const CeEvent &ev = gCustomEvents[index];
    static wchar_t head[CE_NAME_CAP + CE_MAX_HEADER * 2 + 400];
    head[0] = 0;
    if (email) CeEmailHead(ev, head, (int)(sizeof head / sizeof head[0]));
    gCePlay.event = index;
    gCePlay.page = 0;
    gCePlay.person = person;
    gCePlay.steps = 0;
    CePageContent(ev, 0, 0, person, &gCeFirst, head);
    IgBytes(CeTitleRow(ev, email), gCeTitle, IG_TITLE_BYTES);
    CeLogBegin();
    // an e-mail shows no portrait: without a person the game keeps no empty row for one
    if (!IgRun(scene, gCeTitle, &gCeFirst, email ? -1 : person, email, CeAnswer, CeManyAnswers)) return false;
    CeLogEvent(CE_LOG_CUSTOM, ev.title, person, cost);   // the Family History log: what happened, and the price
    return true;
}

// ---- a custom event that comes by itself (settings.ini [MoreEvents] CustomNatural; the draw is more_events.inc's
// MeReplaceNatural): only the patcher's own files' events, never one written in the game, and never one with Natural: no.

// Event `ev` can come by itself now about `person`: every answer of its first page has an outcome that can come.
static bool CeCanComeNow(const CeEvent &ev, bool email, int person) {
    if (ev.written || !ev.natural || CeIsEmail(ev) != email || person < 0) return false;
    for (int c = 0; ev.pageCount > 0 && c < ev.pages[0].choiceCount; ++c) {
        const CeChoice &choice = ev.pages[0].choices[c];
        bool comes = false;
        for (int o = 0; o < choice.outcomeCount && !comes; ++o) comes = CeConditionHolds(choice.outcomes[o].condition, person);
        if (!comes) return false;
    }
    return ev.pageCount > 0;
}

// The weights of every custom event that can come by itself now, added up; or, with `at` below that sum, the place in
// gCustomEvents of the one it falls on (*found).
static unsigned CeNaturalWeights(bool email, int person, unsigned at = 0, int *found = 0) {
    LoadCustomEvents();                                  // read once, the first time
    unsigned sum = 0;
    for (int i = 0; i < gCustomEventCount; ++i) {
        if (!CeCanComeNow(gCustomEvents[i], email, person)) continue;
        sum += (unsigned)gCustomEvents[i].drawWeight;
        if (found && at < sum) { *found = i; return sum; }
    }
    return sum;
}

static void PlayCustomEvent(void *scene, int index) {
    if (index < 0 || index >= gCustomEventCount) return;
    int cost = CustomEventCost();
    // the family member in the picture (the Custom Event window's "Family member in the picture:"), while still at
    // home; else (Random, or gone since) one drawn now
    int person = CeAtHome(gCustomWho) ? gCustomWho : CePickPerson();
    gCustomWho = -1;
    if (!IgCanShow(scene, person)) {
        CeLogPurchase(PURCHASE_REFUSED, index, cost, LOG_EN(L"Its popup could not be shown."));
        NothingChargedMessage();                 // nothing was taken yet
        return;
    }
    MoneyAdjust(Money, (float)-cost, false);
    if (!CePlay(scene, index, person, false, cost)) {
        MoneyAdjust(Money, (float)cost, false);
        CeLogPurchase(PURCHASE_REFUNDED, index, cost, LOG_EN(L"Its popup could not be shown."));
        wchar_t s[200];
        swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
        Message(GameWindow(), s);
    }
}

// ---- an e-mail event (Kind: email): bought in the Custom Event window or the library, it waits on the family's
// computer as a picked Email Event does (event_mail.inc) and opens in the game's e-mail look when a family member is
// dropped there. It is found again by its title and first page's words, so a save keeps no copy of it.

// Words added to a fingerprint as they are once written to a file and read back (CeBytesText, CeText): a tab is a
// space, a line break has no CR, and half of a surrogate pair is U+FFFD.
static void CeHashWords(unsigned &h, const wchar_t *s) {
    bool paired = false;                       // the last half was the first of a pair
    for (; s && *s; ++s) {
        if (*s == L'\r') continue;
        unsigned c = *s == L'\t' ? L' ' : *s;
        if (paired) {
            paired = false;
        } else if (c >= 0xD800 && c <= 0xDFFF) {
            const wchar_t *next = s + 1;
            while (*next == L'\r') ++next;
            paired = c < 0xDC00 && *next >= 0xDC00 && *next <= 0xDFFF;
            if (!paired) c = 0xFFFD;
        }
        h ^= c; h *= 16777619u;
    }
}

// Which event it is: its title and its first page's words, never 0, the same as typed or as read back.
static int CeFingerprint(const CeEvent &ev) {
    unsigned h = 2166136261u;
    CeHashWords(h, ev.title);
    h ^= 0xFFFFu; h *= 16777619u;
    CeHashWords(h, ev.pageCount > 0 ? ev.pages[0].text : 0);
    return h ? (int)h : 1;
}

// The place in gCustomEvents of the event with that fingerprint (an e-mail before a popup with the same words), or -1.
static int CeFindEvent(int fingerprint) {
    LoadCustomEvents();
    int found = -1;
    for (int i = 0; i < gCustomEventCount; ++i) {
        if (CeFingerprint(gCustomEvents[i]) != fingerprint) continue;
        if (CeIsEmail(gCustomEvents[i])) return i;
        if (found < 0) found = i;
    }
    return found;
}

// The Family History record of an e-mail event paid for when it was queued (LogPickLines' "Purchase made").
static void CeLogPurchaseMade(const wchar_t *title, int price) {
    if (!LogOn() || !LogsRecord) return;
    wchar_t lines[600];
    _snwprintf_s(lines, 600, _TRUNCATE,
                 LOG_EN(L"Item: %ls\nEvent: %.100ls (%ls)\nPrice: $%d\nCharged: $%d\nChanged by: %ls\n"),
                 LOG_EN(L"Custom Events"), title ? title : L"", LOG_EN(L"Email Event"), price, price,
                 LOG_EN(L"Custom Events"));
    LogsRecord(LOG_EN(L"Purchase made"), -1, lines);
}

// An e-mail event that was paid for could not come: its money back, logged, and the player told.
static void CeGiveBackEmail(HWND owner, const wchar_t *title, int cost, const wchar_t *how) {
    MoneyAdjust(Money, (float)cost, false);
    CeLogPurchaseTitled(PURCHASE_REFUNDED, title, cost, how);
    wchar_t s[300];
    if (cost > 0)
        swprintf(s, 300, TR(L"Your e-mail event could not happen, so it was not played. Your $%d was given back."), cost);
    else
        wcscpy_s(s, 300, TR(L"Your e-mail event could not happen, so it was not played. Nothing was charged."));
    LeaveFullscreen windowed;                            // opened on the computer, the game can be full screen
    Message(owner, s);
}

// Bought (the questions already answered): the price now, and the e-mail on the computer. False: refused or given back.
static bool CeQueueEmail(HWND owner, int index, int who, int price) {
    const wchar_t *title = gCustomEvents[index].title;
    MoneyAdjust(Money, (float)-price, false);
    CeLogPurchaseMade(title, price);
    if (EvMailQueue(EvMailWhoKind(who), CeFingerprint(gCustomEvents[index]), price)) return true;
    CeGiveBackEmail(owner, title, price, LOG_EN(L"Its e-mail could not be put on the computer."));
    return false;
}

static unsigned CeKeptOutBy(const CeEvent &ev);

// Opened on the computer (event_mail.inc): the event plays in the e-mail look, whatever kind its file says now, with
// `who` in it (the family member picked when it was bought) or, with them gone, one at home drawn now. Its price was
// taken when it was queued. False: it could not happen, and the money was given back.
static bool CeOpenEmail(int fingerprint, int who, int cost, void *scene) {
    const int index = CeFindEvent(fingerprint);
    if (index < 0) {
        CeGiveBackEmail(GameWindow(), 0, cost, LOG_EN(L"Its event is no longer among the custom events."));
        return false;
    }
    const wchar_t *title = gCustomEvents[index].title;
    if (CeKeptOutBy(gCustomEvents[index])) {
        CeGiveBackEmail(GameWindow(), title, cost, LOG_EN(L"Your Content Filters keep it out now."));
        return false;
    }
    const int person = CeAtHome(who) ? who : CePickPerson();
    if (!IgCanShow(scene, person) || !CePlay(scene, index, person, true, -1)) {
        CeGiveBackEmail(GameWindow(), title, cost, LOG_EN(L"It could not happen when its e-mail was opened."));
        return false;
    }
    return true;
}

// ---- the Custom Event window on the Upgrades menu, its library, and the events written in the game
// The Virtual Villagers patcher's Custom Island Event window (VVFP repository native/vvfp_story_upgrades/
// vvfp_story_upgrades.rc dialogs 302, 310 and 312, story_custom_ui.inc): it opens on the editor ("Custom Event": the
// event title and description with their counters, up to 7 answers, each answer's outcomes with their chances, each
// outcome's words and effects, the family member in the picture, "Not in this game...", "From the library..." and
// "Queue event"); the draft is kept between openings until it is queued. Every value is checked when OK (Queue event)
// is clicked; a value out of range is refused with a message naming the range, never cut or changed; Cancel (Esc, the
// X) in an Answer or Outcome window keeps nothing of that window. The effects and limits are exactly the patcher's (patcher/vf1_custom_events.py: EFFECT_CODES, MAX_TITLE,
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
static const unsigned kCeDeathFilter = 1u << 0 | 1u << 2;   // F01, Child and baby deaths, and F03, All deaths in events (a health of 0)
static const unsigned kCeLastingFilter = 1u << 26;   // F27, Lasting changes to a villager (EFFECT_FILTERS presentation, sex_change)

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
    case CE_PRESENTATION: return TR(L"Gender presentation");
    case CE_SEX_CHANGE: return TR(L"Sex change");
    case CE_LIKE: return TR(L"Give a like");
    case CE_DISLIKE: return TR(L"Give a dislike");
    case CE_AGE: return TR(L"Change age (years)");
    case CE_RENAME: return TR(L"Rename");
    case CE_NEW_HAIR: return TR(L"New hairstyle");
    case CE_ADOPT: return TR(L"Adopt a child");
    case CE_CHILD: return TR(L"A child of the couple");
    case CE_GIVE_COLLECTIBLE: return TR(L"A collectible");
    case CE_GIVE_TRAY_ITEM: return TR(L"A tray item");
    case CE_HAPPINESS_SET: return TR(L"Happiness (set to)");
    case CE_HEALTH_SET: return TR(L"Health (set to)");
    case CE_ENERGY_SET: return TR(L"Energy (set to)");
    case CE_FED_SET: return TR(L"Fed (set to)");
    }
    return L"?";
}

// How many amount boxes the effect takes (2: "from" and "to", a random amount), and whether it is for a person.
static int CeKindAmounts(int code) {
    return code == CE_MONEY || code == CE_FOOD ? 2
         : code == CE_FOOD_SET || (code >= CE_HAPPINESS && code <= CE_FED) || code == CE_HOUSE_MESS || code == CE_WEEDS
           || code == CE_AGE || code == CE_ADOPT || code == CE_CHILD || CeIsStatSet(code)
         ? 1 : 0;
}
static bool CeKindWho(int code) {
    return (code >= CE_HAPPINESS && code <= CE_SICK) || code == CE_CURE || code == CE_PROMOTE || CeIsStatSet(code);
}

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
                  L"risk\" when you pick it.");
    case CE_HEALTH:
        return TR(L"From -100 to 100, not 0. Warning: lowering health makes the event ask \"at your own risk\" when "
                  L"you pick it. This stops at 1: to let someone die, use Health (set to) with 0.");
    case CE_HEALTH_SET:
        if (gContentFilters & kCeDeathFilter)
            return TR(L"From 0 to 100. Your Content Filters keep out deaths (F01 or F03), so an event written here can't "
                      L"set it to 0.");
        return TR(L"From 0 to 100. Warning: 0 means they die. Anything under 100 makes the event ask \"at your own risk\" "
                  L"when you pick it.");
    case CE_HAPPINESS_SET: case CE_ENERGY_SET: case CE_FED_SET:
        return TR(L"Sets it to a number from 0 to 100.");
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
    // the Virtual Villagers patcher's event editor's "A villager's gender presentation" (vv_cie_library_window.py)
    case CE_PRESENTATION:
        if (gContentFilters & kCeLastingFilter)
            return TR(L"Your Content Filters keep out lasting changes to a family member (F27), so an event written "
                      L"here can't change a gender presentation.");
        return TR(L"The event's person dresses in the other sex's style, or in their own again; the recorded sex "
                  L"stays. It needs Change Sex and Gender Presentation: without it the change is not made.");
    case CE_SEX_CHANGE:
        if (gContentFilters & kCeLastingFilter)
            return TR(L"Your Content Filters keep out lasting changes to a family member (F27), so an event written "
                      L"here can't change a sex.");
        return TR(L"The event's person's sex changes, as Change sex does: the same head and body numbers, and a "
                  L"pregnancy goes on. It needs Change Sex and Gender Presentation: without it the change is not "
                  L"made.");
    case CE_LIKE:
        return TR(L"The event's person likes it from now on, and no longer dislikes it. With no free place among "
                  L"their likes, nothing changes.");
    case CE_DISLIKE:
        return TR(L"The event's person dislikes it from now on, and no longer likes it. With no free place among "
                  L"their dislikes, nothing changes.");
    case CE_AGE:
        return TR(L"From -35 to 35 years, not 0, or an age from 5 to 75. A grown-up stays 18 or older and a child 5 or "
                  L"older. The event asks \"at your own risk\" when you pick it.");
    case CE_RENAME:
        return TR(L"A new first name of up to 18 characters; empty: a random one of the game's names. A last name "
                  L"stays. The event asks \"at your own risk\" when you pick it.");
    case CE_NEW_HAIR:
        if (gContentFilters & kCeLastingFilter)
            return TR(L"Your Content Filters keep out lasting changes to a family member (F27), so an event written "
                      L"here can't change a hairstyle.");
        return TR(L"Another hairstyle of their own sex, at random.");
    case CE_ADOPT: case CE_CHILD:
        return TR(L"A child from 2 to 13 years old. When the family or the house is full, no child comes. The event "
                  L"asks \"at your own risk\" when you pick it.");
    case CE_GIVE_COLLECTIBLE: return TR(L"A collectible appears in the yard.");
    case CE_GIVE_TRAY_ITEM: return TR(L"An item is put in the tray.");
    }
    return L"";
}

static const wchar_t *CeChildWord(int sex) {
    return sex == 0 ? TR(L"A boy") : sex == 1 ? TR(L"A girl") : TR(L"A boy or a girl");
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
    case CE_HEALTH_SET:
        if (!x.a) { swprintf(out, cap, TR(L"%ls: 0, a death (%ls)"), name, who); return; }
    case CE_HAPPINESS_SET: case CE_ENERGY_SET: case CE_FED_SET:
        swprintf(out, cap, L"%ls: %d (%ls)", name, x.a, who);
        return;
    case CE_SICK:
        swprintf(out, cap, L"%ls: %ls (%ls)", name, x.a == 6 ? TR(L"allergies") : TR(L"an upset stomach"), who);
        return;
    case CE_CURE: case CE_PROMOTE: swprintf(out, cap, L"%ls (%ls)", name, who); return;
    case CE_PRESENTATION:
        swprintf(out, cap, L"%ls: %ls (%ls)", name, x.a ? TR(L"the other style") : TR(L"their own style"),
                 TR(L"the event's person"));
        return;
    case CE_SEX_CHANGE: case CE_NEW_HAIR: swprintf(out, cap, L"%ls (%ls)", name, TR(L"the event's person")); return;
    case CE_LIKE: case CE_DISLIKE:
        swprintf(out, cap, L"%ls: %ls (%ls)", name, CeLikeWord(x.a, x.code == CE_DISLIKE), TR(L"the event's person"));
        return;
    case CE_AGE:
        swprintf(out, cap, x.b ? TR(L"%ls: set to %d (%ls)") : L"%ls: %+d (%ls)", name, x.a, TR(L"the event's person"));
        return;
    case CE_RENAME:
        swprintf(out, cap, L"%ls: %ls (%ls)", name, x.name[0] ? x.name : TR(L"a random name"),
                 TR(L"the event's person"));
        return;
    case CE_ADOPT: case CE_CHILD: swprintf(out, cap, L"%ls: %ls, %d", name, CeChildWord(x.b), x.a); return;
    }
    wcsncpy_s(out, cap, name, _TRUNCATE);
}

static bool CeEffectRisky(const CeEffect &x) {   // the patcher's Effect.risky
    return (x.code == CE_HEALTH && x.a < 0) || (x.code == CE_HEALTH_SET && x.a < 100) || (x.code == CE_FOOD_SET && x.a == 0);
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
            *why = x.code == CE_HAPPINESS ? TR(L"Happiness is a whole number from -100 to 100, not 0 (0 changes nothing). To make it 0, use Happiness (set to).")
                 : x.code == CE_HEALTH ? TR(L"Health is a whole number from -100 to 100, not 0 (0 changes nothing). To make it 0, use Health (set to).")
                 : x.code == CE_ENERGY ? TR(L"Energy is a whole number from -100 to 100, not 0 (0 changes nothing). To make it 0, use Energy (set to).")
                 : TR(L"Fed is a whole number from -100 to 100, not 0 (0 changes nothing). To make it 0, use Fed (set to).");
            return false;
        }
        break;
    case CE_HAPPINESS_SET: case CE_HEALTH_SET: case CE_ENERGY_SET: case CE_FED_SET:
        if (CeKills(x) && (filters & kCeDeathFilter)) {
            *why = TR(L"Your Content Filters keep out deaths (F01 or F03), so an event written here can't set health to 0. "
                      L"Untick F01 and F03 in the patcher's Content Filters to use it.");
            return false;
        }
        if (x.a < 0 || x.a > 100) {
            *why = x.code == CE_HAPPINESS_SET ? TR(L"Happiness (set to) is a whole number from 0 to 100.")
                 : x.code == CE_HEALTH_SET ? TR(L"Health (set to) is a whole number from 0 to 100.")
                 : x.code == CE_ENERGY_SET ? TR(L"Energy (set to) is a whole number from 0 to 100.")
                 : TR(L"Fed (set to) is a whole number from 0 to 100.");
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
    case CE_PRESENTATION:
        if (filters & kCeLastingFilter) {
            *why = TR(L"Your Content Filters keep out lasting changes to a family member (F27), so an event written "
                      L"here can't change a gender presentation. Untick F27 in the patcher's Content Filters to use "
                      L"it.");
            return false;
        }
        if ((x.a != 0 && x.a != 1) || x.b || x.target != CE_TARGET_PERSON) {
            *why = TR(L"Pick the style: the other style or their own style, for the event's person.");
            return false;
        }
        return true;
    case CE_SEX_CHANGE:
        if (filters & kCeLastingFilter) {
            *why = TR(L"Your Content Filters keep out lasting changes to a family member (F27), so an event written "
                      L"here can't change a sex. Untick F27 in the patcher's Content Filters to use it.");
            return false;
        }
        if (!x.a && !x.b && x.target == CE_TARGET_PERSON) return true;
        *why = TR(L"A sex change is only for the event's person.");
        return false;
    case CE_NEW_HAIR:
        if (filters & kCeLastingFilter) {
            *why = TR(L"Your Content Filters keep out lasting changes to a family member (F27), so an event written "
                      L"here can't change a hairstyle. Untick F27 in the patcher's Content Filters to use it.");
            return false;
        }
        return CeNewEffectValid(x);
    case CE_LIKE: case CE_DISLIKE: case CE_AGE: case CE_RENAME: case CE_ADOPT: case CE_CHILD: case CE_GIVE_COLLECTIBLE:
    case CE_GIVE_TRAY_ITEM:
        if (CeNewEffectValid(x)) return true;
        *why = x.code == CE_AGE ? TR(L"Change age is a whole number of years from -35 to 35, not 0, or an age from 5 to "
                                     L"75.")
             : x.code == CE_ADOPT || x.code == CE_CHILD ? TR(L"The child's age is a whole number from 2 to 13.")
             : TR(L"That is not an effect an event can have.");
        return false;
    default:
        *why = TR(L"That is not an effect an event can have.");
        return false;
    }
    if (!person) { *why = TR(L"Pick who it happens to: the event's person or everyone."); return false; }
    return true;
}

// The effect the outcome window's boxes describe: kind `code`, the amount boxes ("to" blank: one amount), who
// (CE_TARGET_PERSON / CE_TARGET_EVERYONE) and the choice box: the sickness (6 allergies, 2 an upset stomach) or the
// style (1 the other style, 0 their own), the like or dislike, how the age changes (1: set) or the child's sex; `name`: a
// Rename's. True with *out made, else false with *why. Pure:
// tests/test_vf1fun_dialogs.py runs it.
static bool CeEffectFromBoxes(int code, const wchar_t *from, const wchar_t *to, int who, int choice,
                              unsigned filters, CeEffect *out, const wchar_t **why, const wchar_t *name = L"") {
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
    if (code == CE_SICK) x.a = choice;
    if (code == CE_PRESENTATION) x.a = choice;
    if (code == CE_LIKE || code == CE_DISLIKE) x.a = choice;
    if (code == CE_AGE || code == CE_ADOPT || code == CE_CHILD) x.b = choice;
    if (code == CE_RENAME) {
        while (*name == L' ') ++name;
        if (CeLetters(name) > CE_MAX_NAME) {
            *why = TR(L"The new first name is longer than 18 characters.");
            return false;
        }
        wcscpy_s(x.name, name);
        for (size_t n = wcslen(x.name); n && x.name[n - 1] == L' '; --n) x.name[n - 1] = 0;
    }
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
    d.condition = s.condition;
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
    free(e.subject);
    free(e.from);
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
static bool CeEventHas(const CeEvent &e, int code) {
    for (int p = 0; p < e.pageCount; ++p)
        for (int c = 0; c < e.pages[p].choiceCount; ++c)
            for (int o = 0; o < e.pages[p].choices[c].outcomeCount; ++o)
                for (int k = 0; k < e.pages[p].choices[c].outcomes[o].effectCount; ++k)
                    if (e.pages[p].choices[c].outcomes[o].effects[k].code == code) return true;
    return false;
}
static bool CeEventChangesFamily(const CeEvent &e) {   // the patcher's changes_family
    static const int codes[] = { CE_SEX_CHANGE, CE_AGE, CE_RENAME, CE_ADOPT, CE_CHILD };
    for (int code : codes) if (CeEventHas(e, code)) return true;
    return false;
}
static bool CeEventSickens(const CeEvent &e) { return CeEventHas(e, CE_SICK); }
static bool CeEventKills(const CeEvent &e) {
    for (int p = 0; p < e.pageCount; ++p)
        for (int c = 0; c < e.pages[p].choiceCount; ++c)
            for (int o = 0; o < e.pages[p].choices[c].outcomeCount; ++o)
                for (int k = 0; k < e.pages[p].choices[c].outcomes[o].effectCount; ++k)
                    if (CeKills(e.pages[p].choices[c].outcomes[o].effects[k])) return true;
    return false;
}

// The event being written: its answers, title and text (the boxes hold the title and text while the window is open).
// The answers are the Virtual Families 2 patcher's chain (Answer -> Outcome -> Effect, the area 1 spec, 2026-12-11):
// an event's one answer may have no words, and is then its single OK button; with no answer at all the popup has one
// OK button that changes nothing.
struct CeDraft {
    int answerCount;
    CeChoice answers[CE_MAX_CHOICES];
    wchar_t *title, *text;
    bool email;                    // How it comes: Popup or Email; the subject and sender typed are kept either way
    wchar_t *subject, *from;
};
static void CeDraftFree(CeDraft &d) {
    for (int k = 0; k < d.answerCount; ++k) CeChoiceFree(d.answers[k]);
    free(d.title);
    free(d.text);
    free(d.subject);
    free(d.from);
    memset(&d, 0, sizeof d);
}
// A new event (e 0) or a copy of event e's first page.
static bool CeDraftFrom(CeDraft &d, const CeEvent *e) {
    memset(&d, 0, sizeof d);
    const CePage *p = e && e->pageCount > 0 ? &e->pages[0] : 0;
    d.title = CeDup(e ? e->title : L"");
    d.text = CeDup(p ? p->text : L"");
    d.email = e && CeIsEmail(*e);
    d.subject = CeDup(e && e->subject ? e->subject : L"");
    d.from = CeDup(e && e->from ? e->from : L"");
    bool fine = d.title && d.text && d.subject && d.from;
    for (int c = 0; fine && p && c < p->choiceCount && c < CE_MAX_CHOICES; ++c) {
        fine = CeChoiceCopy(d.answers[c], p->choices[c]);
        if (fine) d.answerCount = c + 1;
    }
    if (!fine) CeDraftFree(d);
    return fine;
}

// Another answer than `except` (-1: any) is the event's single OK button (it has no words).
static bool CeOtherIsOk(const CeDraft &d, int except) {
    for (int k = 0; k < d.answerCount; ++k)
        if (k != except && (!d.answers[k].label || !d.answers[k].label[0])) return true;
    return false;
}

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
// title 1-60 characters, the text 1-20,000, 0-7 answers of 1-60 characters with 1-8 outcomes each, each outcome's
// chance 1-1,000, its result up to 20,000 and up to 16 effects, each effect in its range; F08 and the sickness).
// Pure: tests/test_vf1fun_dialogs.py runs it.
static const wchar_t *CeDraftProblem(const wchar_t *title, const wchar_t *text, const CeDraft &d, unsigned filters) {
    if (!title || !title[0]) return TR(L"The event needs a title (1 to 60 characters).");
    if (CeLetters(title) > CE_MAX_TITLE)
        return TR(L"The title is longer than 60 characters. A title has 1 to 60 characters.");
    if (d.email && CeLetters(d.subject) > CE_MAX_HEADER) return TR(L"The subject is longer than 60 characters.");
    if (d.email && CeLetters(d.from) > CE_MAX_HEADER) return TR(L"The sender is longer than 60 characters.");
    if (!text || !text[0]) return TR(L"The event needs its text (1 to 20,000 characters).");
    if (CeLetters(text) > CE_MAX_TEXT)
        return TR(L"The text is longer than 20,000 characters. The text has 1 to 20,000 characters.");
    if (d.answerCount > CE_MAX_CHOICES) return TR(L"An event has at most 7 answers.");
    for (int k = 0; k < d.answerCount; ++k) {
        const CeChoice &c = d.answers[k];
        if ((!c.label || !c.label[0]) && d.answerCount > 1)
            return TR(L"Only an event's one answer can be left without words. Write the button's words.");
        if (CeLetters(c.label) > CE_MAX_CHOICE)
            return TR(L"The button words are longer than 60 characters. They have 1 to 60 characters.");
        if (c.outcomeCount < 1 || c.outcomeCount > CE_MAX_OUTCOMES)
            return TR(L"An answer has 1 to 8 outcomes. Click Add... to add one (an outcome with no words and no "
                      L"effects just closes the popup).");
        for (int o = 0; o < c.outcomeCount; ++o)
            if (const wchar_t *why = CeOutcomeProblem(c.outcomes[o], filters)) return why;
    }
    return 0;
}

// The written event the draft makes (one page; no answer: no choice at all, as the patcher compiles an event with only
// its Text:; one answer with no words: its single OK button). False when memory runs out.
static bool CeEventFromDraft(const CeDraft &d, const wchar_t *title, const wchar_t *text, CeEvent &out) {
    memset(&out, 0, sizeof out);
    out.written = true;
    out.kind = d.email ? CE_KIND_EMAIL : CE_KIND_POPUP;
    out.subject = CeDup(d.email ? d.subject : L"");
    out.from = CeDup(d.email ? d.from : L"");
    out.drawWeight = 1;
    out.natural = true;
    out.title = CeDup(title);
    out.pages = (CePage *)calloc(1, sizeof(CePage));
    if (!out.title || !out.pages || !out.subject || !out.from) { CeEventFree(out); return false; }
    out.pageCount = 1;
    CePage &p = out.pages[0];
    p.text = CeDup(text);
    int n = d.answerCount;
    p.choices = n ? (CeChoice *)calloc(n, sizeof(CeChoice)) : 0;
    if (!p.text || (n && !p.choices)) { CeEventFree(out); return false; }
    for (int k = 0; k < n; ++k) {
        if (!CeChoiceCopy(p.choices[k], d.answers[k])) { CeEventFree(out); return false; }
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
// The version the written events need (vf1_custom_events.needed_version): 3 for an e-mail, a draw weight, one that never
// comes by itself, a page of more than 4 answers, a Sex change or an effect after it, 2 for an
// If: or a Presentation; a file without them
// stays version 1, which every vf1fun.dll reads.
static int CeNeededVersion(const CeEvent *const *list, int count) {
    int version = 1;
    for (int i = 0; i < count; ++i) {
        if (CeIsEmail(*list[i]) || list[i]->drawWeight != 1 || !list[i]->natural) return 3;
        for (int p = 0; p < list[i]->pageCount; ++p) {
            if (list[i]->pages[p].choiceCount > CE_CHOICES_BEFORE_3) return 3;
            for (int c = 0; c < list[i]->pages[p].choiceCount; ++c)
                for (int o = 0; o < list[i]->pages[p].choices[c].outcomeCount; ++o) {
                    const CeOutcome &oc = list[i]->pages[p].choices[c].outcomes[o];
                    if (oc.condition) version = 2;
                    for (int k = 0; k < oc.effectCount; ++k) {
                        if (oc.effects[k].code == CE_SEX_CHANGE || CeIsNewEffect(oc.effects[k].code)) return 3;
                        if (oc.effects[k].code == CE_PRESENTATION) version = 2;
                    }
                }
        }
    }
    return version;
}
static void CeSerialize(const CeEvent *const *list, int count, CeBytes &b) {
    const int version = CeNeededVersion(list, count);
    CeBytesStr(b, "VF1CE\t");
    CeBytesInt(b, version);
    CeBytesStr(b, "\r\n");
    for (int i = 0; i < count; ++i) {
        const CeEvent &e = *list[i];
        CeBytesStr(b, "E\t");
        CeBytesText(b, e.title);
        CeBytesStr(b, CeEventRisky(e) ? "\t1\t" : "\t0\t");
        CeBytesInt(b, e.pageCount);
        if (version >= 3) {                             // the 5 fields every version 3 E line goes on with
            CeBytesStr(b, CeIsEmail(e) ? "\t2\t" : "\t1\t");
            if (CeIsEmail(e)) CeBytesText(b, e.subject);
            CeBytesStr(b, "\t");
            if (CeIsEmail(e)) CeBytesText(b, e.from);
            CeBytesStr(b, "\t");
            CeBytesInt(b, e.drawWeight);
            CeBytesStr(b, e.natural ? "\t1" : "\t0");
        }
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
                    if (oc.condition) {                 // its If: (compile_events writes it only when it has one)
                        CeBytesStr(b, "\t");
                        CeBytesInt(b, oc.condition);
                    }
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
                        if (x.name[0]) { CeBytesStr(b, "\t"); CeBytesText(b, x.name); }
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
// Events.dat.damaged" (then .damaged2 ... .damaged99; an earlier one is never replaced: VF2's own, #669, the
// VV-to-VF porting audit 2026-12-10); when it cannot be, nothing is saved (gCeSaveWhy says why).
static bool CeSaveWritten(const CeEvent *const *list, int count) {
    gCeSaveWhy = 0;
    wchar_t path[kCePathCap], temp[kCePathCap];
    wchar_t pathForm[VF2_LONG_ROOM], tempForm[VF2_LONG_ROOM];
    if (!CeWrittenPath(path, kCePathCap, true) || wcslen(path) + 12 >= (size_t)kCePathCap) return false;
    wcscpy_s(temp, kCePathCap, path);
    wcscat_s(temp, kCePathCap, L".new");
    const wchar_t *pathAt = vf2_long_wpath(path, pathForm), *tempAt = vf2_long_wpath(temp, tempForm);
    if (!pathAt || !tempAt) return false;
    CeBytes b = {};
    CeSerialize(list, count, b);
    if (b.bad) { free(b.p); return false; }
    if (gCeWrittenDamaged) {
        bool aside = false;
        for (int k = 1; k <= 99 && !aside; ++k) {
            wchar_t kept[kCePathCap], keptForm[VF2_LONG_ROOM];
            wcscpy_s(kept, kCePathCap, path);                                // a file's name: never translated
            wcscat_s(kept, kCePathCap, L".damaged");
            if (k > 1) {
                wchar_t number[8];
                _itow_s(k, number, 8, 10);
                wcscat_s(kept, kCePathCap, number);
            }
            const wchar_t *keptAt = vf2_long_wpath(kept, keptForm);
            if (!keptAt) break;
            if (CopyFileW(pathAt, keptAt, TRUE)) { aside = true; break; }   // never over an earlier one
            DWORD error = GetLastError();
            if (error == ERROR_FILE_NOT_FOUND) { aside = true; break; }    // it is gone already: nothing to keep
            if (error != ERROR_FILE_EXISTS) break;
        }
        if (!aside) {
            free(b.p);
            gCeSaveWhy = TR(L"The file of written events was not read whole, and a copy of it could not be set aside "
                            L"(its name with .damaged), so nothing was saved and none of its events were lost.");
            return false;
        }
    }
    HANDLE f = CreateFileW(tempAt, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (f == INVALID_HANDLE_VALUE) { free(b.p); return false; }
    DWORD put = 0;
    bool saved = WriteFile(f, b.p, (DWORD)b.n, &put, 0) && put == b.n && FlushFileBuffers(f);
    CloseHandle(f);
    free(b.p);
    if (!saved || !MoveFileExW(tempAt, pathAt, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(tempAt);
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
       ID_WO_SICK, ID_WO_HINT, ID_WO_ADD, ID_WO_REMOVE, ID_WO_CHOICE_LABEL,
       ID_WO_AMOUNT_LABEL, ID_WO_TO_LABEL, ID_WO_NAME };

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

// The choice box (ID_WO_SICK): the sickness, or for a gender presentation the style -- as the Virtual Villagers
// patcher's event editor offers it, the other sex's look or their own again (the first, the other style, picked).
static void CeFillChoice(HWND dlg, int code) {
    SendDlgItemMessageW(dlg, ID_WO_SICK, CB_RESETCONTENT, 0, 0);
    if (code == CE_PRESENTATION) {
        CeComboAdd(dlg, ID_WO_SICK, TR(L"The other style"), 1);
        CeComboAdd(dlg, ID_WO_SICK, TR(L"Their own style"), 0);
    } else if (code == CE_LIKE || code == CE_DISLIKE) {
        for (int k = 0; k < CeLikeCount(); ++k) CeComboAdd(dlg, ID_WO_SICK, CeLikeWord(k, code == CE_DISLIKE), k);
    } else if (code == CE_AGE) {
        CeComboAdd(dlg, ID_WO_SICK, TR(L"Add or take years"), 0);
        CeComboAdd(dlg, ID_WO_SICK, TR(L"Set the age"), 1);
    } else if (code == CE_ADOPT || code == CE_CHILD) {
        for (int sex = 2; sex >= 0; --sex) CeComboAdd(dlg, ID_WO_SICK, CeChildWord(sex), sex);
    } else {
        CeComboAdd(dlg, ID_WO_SICK, TR(L"Allergies"), 6);
        CeComboAdd(dlg, ID_WO_SICK, TR(L"An upset stomach"), 2);
    }
    SendDlgItemMessageW(dlg, ID_WO_SICK, CB_SETCURSEL, 0, 0);
}

static void CeShowKind(HWND dlg) {
    int code = CeComboValue(dlg, ID_WO_KIND), amounts = CeKindAmounts(code);
    EnableWindow(GetDlgItem(dlg, ID_WO_FROM), amounts > 0);
    EnableWindow(GetDlgItem(dlg, ID_WO_TO), amounts == 2);
    EnableWindow(GetDlgItem(dlg, ID_WO_WHO), CeKindWho(code));
    const bool rename = code == CE_RENAME;                  // the new name's box stands where the amounts are
    static const int amountIds[] = { ID_WO_FROM, ID_WO_TO, ID_WO_TO_LABEL };
    for (int id : amountIds) ShowWindow(GetDlgItem(dlg, id), rename ? SW_HIDE : SW_SHOW);
    ShowWindow(GetDlgItem(dlg, ID_WO_NAME), rename ? SW_SHOW : SW_HIDE);
    SetDlgItemTextW(dlg, ID_WO_AMOUNT_LABEL, rename ? TR(L"Name:") : TR(L"Amount:"));
    SetDlgItemTextW(dlg, ID_WO_CHOICE_LABEL, code == CE_PRESENTATION ? TR(L"Style:")
                                             : code == CE_LIKE ? TR(L"Like:") : code == CE_DISLIKE ? TR(L"Dislike:")
                                             : code == CE_AGE ? TR(L"How:")
                                             : code == CE_ADOPT || code == CE_CHILD ? TR(L"Child:") : TR(L"Sickness:"));
    CeFillChoice(dlg, code);
    EnableWindow(GetDlgItem(dlg, ID_WO_SICK), code == CE_SICK || code == CE_PRESENTATION || code == CE_LIKE
                 || code == CE_DISLIKE || code == CE_AGE || code == CE_ADOPT || code == CE_CHILD);
    SetDlgItemTextW(dlg, ID_WO_HINT, CeKindHint(code));
}

static INT_PTR CALLBACK CeOutcomeProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeOutcome *o = (CeOutcome *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG: {
        SetWindowLongPtrW(dlg, DWLP_USER, lp);
        o = (CeOutcome *)lp;
        SetDlgItemInt(dlg, ID_WO_WEIGHT, o->weight, FALSE);
        SetDlgItemTextW(dlg, ID_WO_WEIGHT_NOTE, TR(L"How likely it is, against the answer's other outcomes."));
        SendDlgItemMessageW(dlg, ID_WO_RESULT, EM_SETLIMITTEXT, 0, 0);   // never cut: a long result is refused on OK
        SetDlgItemTextW(dlg, ID_WO_RESULT, o->result ? o->result : L"");
        for (int code = CE_MONEY; code <= CE_CLEAN_YARD; ++code) {
            CeComboAdd(dlg, ID_WO_KIND, CeKindName(code), code);
            for (int set = CE_HAPPINESS_SET; code == CE_FED && set <= CE_FED_SET; ++set)   // beside the four they set
                CeComboAdd(dlg, ID_WO_KIND, CeKindName(set), set);
        }
        CeComboAdd(dlg, ID_WO_KIND, CeKindName(CE_PRESENTATION), CE_PRESENTATION);
        CeComboAdd(dlg, ID_WO_KIND, CeKindName(CE_SEX_CHANGE), CE_SEX_CHANGE);
        for (int code = CE_LIKE; code <= CE_GIVE_TRAY_ITEM; ++code)
            if (CeIsNewEffect(code) && !CeIsStatSet(code)) CeComboAdd(dlg, ID_WO_KIND, CeKindName(code), code);
        SendDlgItemMessageW(dlg, ID_WO_KIND, CB_SETCURSEL, 0, 0);
        CeComboAdd(dlg, ID_WO_WHO, TR(L"The event's person"), CE_TARGET_PERSON);
        CeComboAdd(dlg, ID_WO_WHO, TR(L"Everyone"), CE_TARGET_EVERYONE);
        SendDlgItemMessageW(dlg, ID_WO_WHO, CB_SETCURSEL, 0, 0);
        CeFillEffects(dlg, *o, 0);
        CeShowKind(dlg);                                 // fills the choice box (CeFillChoice)
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_WO_KIND && HIWORD(wp) == CBN_SELCHANGE) { CeShowKind(dlg); return TRUE; }
        if (HIWORD(wp) != BN_CLICKED) return TRUE;
        if (id == ID_WO_ADD) {
            if (o->effectCount >= CE_MAX_EFFECTS) { Message(dlg, TR(L"An outcome has at most 16 effects.")); return TRUE; }
            wchar_t from[64], to[64], name[64];
            GetDlgItemTextW(dlg, ID_WO_FROM, from, 64);
            GetDlgItemTextW(dlg, ID_WO_TO, to, 64);
            GetDlgItemTextW(dlg, ID_WO_NAME, name, 64);
            CeEffect x;
            const wchar_t *why;
            if (!CeEffectFromBoxes(CeComboValue(dlg, ID_WO_KIND), from, to, CeComboValue(dlg, ID_WO_WHO),
                                   CeComboValue(dlg, ID_WO_SICK), gContentFilters, &x, &why, name)) {
                Message(dlg, why);
                return TRUE;
            }
            o->effects[o->effectCount++] = x;
            CeFillEffects(dlg, *o, o->effectCount - 1);
            SetDlgItemTextW(dlg, ID_WO_FROM, L"");
            SetDlgItemTextW(dlg, ID_WO_TO, L"");
            SetDlgItemTextW(dlg, ID_WO_NAME, L"");
        } else if (id == ID_WO_REMOVE) {
            int k = CeSelectedRow(dlg, ID_WO_EFFECTS);
            if (k < 0 || k >= o->effectCount) return TRUE;
            memmove(&o->effects[k], &o->effects[k + 1], (size_t)(o->effectCount - k - 1) * sizeof(CeEffect));
            --o->effectCount;
            CeFillEffects(dlg, *o, k);
        } else if (id == IDOK) {
            long long weight = 1;
            wchar_t s[32];
            GetDlgItemTextW(dlg, ID_WO_WEIGHT, s, 32);
            if (!CeWhole(s, &weight) || weight < 1 || weight > CE_MAX_WEIGHT) {
                Message(dlg, TR(L"The chance is a whole number from 1 to 1,000: an outcome with 3 comes three times "
                                L"as often as one with 1."));
                return TRUE;
            }
            wchar_t *result = CeBoxText(dlg, ID_WO_RESULT);
            if (!result) return TRUE;
            if (CeLetters(result) > CE_MAX_TEXT) {
                free(result);
                Message(dlg, TR(L"The result is longer than 20,000 characters. A result has 0 to 20,000 characters."));
                return TRUE;
            }
            free(o->result);
            o->result = result;
            o->weight = (int)weight;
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
    t.Item(STATIC, SS_LEFT, 178, 178, 32, 10, ID_WO_AMOUNT_LABEL, TR_N(L"Amount:"));
    t.Item(EDIT, line, 212, 176, 50, 13, ID_WO_FROM, L"");
    t.Item(STATIC, SS_LEFT, 266, 178, 20, 10, ID_WO_TO_LABEL, TR_N(L"to:"));
    t.Item(EDIT, line, 288, 176, 52, 13, ID_WO_TO, L"");
    t.Item(EDIT, line, 212, 176, 128, 13, ID_WO_NAME, L"");    // Rename's, where the amounts are (CeShowKind)
    t.Item(STATIC, SS_LEFT, 16, 196, 34, 10, -1, TR_N(L"Who:"));
    t.Item(COMBOBOX, combo, 52, 194, 120, 60, ID_WO_WHO, L"");
    t.Item(STATIC, SS_LEFT, 178, 196, 36, 10, ID_WO_CHOICE_LABEL, TR_N(L"Sickness:"));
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
static bool CeEditOutcome(HWND owner, CeOutcome &target) {
    CeOutcome work;
    if (!CeOutcomeCopy(work, target)) return false;
    if (DialogBoxIndirectParamW(Module, CeOutcomeTemplate().Get(), owner, CeOutcomeProc, (LPARAM)&work) == 1) {
        CeOutcomeFree(target);
        target = work;
        return true;
    }
    CeOutcomeFree(work);
    return false;
}

// ---- the Answer window: its button words and its outcomes (the Virtual Families 2 patcher's: an event's one answer
// may have no words, and is then its single OK button)
enum { ID_WA_LABEL = 1530, ID_WA_COUNT, ID_WA_LIST, ID_WA_ADD, ID_WA_EDIT, ID_WA_REMOVE };
// alone: the event has no other answer (only then may the words stay empty); otherIsOk: another answer of the event is
// its single OK button (then this one may not have words).
struct CeAnswerEdit { CeChoice *c; bool alone, otherIsOk; };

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

// Why the answer's words can't be kept, or 0. Pure: tests/test_vf1fun_dialogs.py runs it.
static const wchar_t *CeAnswerProblem(const wchar_t *label, int outcomes, bool alone, bool otherIsOk) {
    if (!label[0] && !alone)
        return TR(L"Only an event's one answer can be left without words: it is then its single OK button. Write the "
                  L"button's words.");
    if (label[0] && otherIsOk)
        return TR(L"This event's other answer is its single OK button (it has no words). Give it words first, or "
                  L"remove it.");
    if (CeLetters(label) > CE_MAX_CHOICE)
        return TR(L"The button words are longer than 60 characters. They have 1 to 60 characters.");
    if (outcomes < 1)
        return TR(L"An answer has 1 to 8 outcomes. Click Add... to add one (an outcome with no words and no effects "
                  L"just closes the popup).");
    return 0;
}

static INT_PTR CALLBACK CeAnswerProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeAnswerEdit *e = (CeAnswerEdit *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG:
        SetWindowLongPtrW(dlg, DWLP_USER, lp);
        e = (CeAnswerEdit *)lp;
        SetDlgItemTextW(dlg, ID_WA_LABEL, e->c->label ? e->c->label : L"");
        CeShowCount(dlg, ID_WA_LABEL, ID_WA_COUNT, CE_MAX_CHOICE);
        CeFillOutcomes(dlg, *e->c, 0);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_WA_LABEL && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_WA_LABEL, ID_WA_COUNT, CE_MAX_CHOICE); return TRUE; }
        CeChoice *c = e->c;
        int row = CeSelectedRow(dlg, ID_WA_LIST);
        if (id == ID_WA_ADD && HIWORD(wp) == BN_CLICKED) {
            if (c->outcomeCount >= CE_MAX_OUTCOMES) { Message(dlg, TR(L"An answer has at most 8 outcomes.")); return TRUE; }
            CeOutcome &slot = c->outcomes[c->outcomeCount];
            if (!CeOutcomeNew(slot)) return TRUE;
            if (CeEditOutcome(dlg, slot)) {
                ++c->outcomeCount;
                CeFillOutcomes(dlg, *c, c->outcomeCount - 1);
            } else {
                CeOutcomeFree(slot);
            }
        } else if ((id == ID_WA_EDIT && HIWORD(wp) == BN_CLICKED) || (id == ID_WA_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            if (row >= 0 && row < c->outcomeCount && CeEditOutcome(dlg, c->outcomes[row])) CeFillOutcomes(dlg, *c, row);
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
            const wchar_t *why = CeAnswerProblem(label, c->outcomeCount, e->alone, e->otherIsOk);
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
    t.Begin(TR_N(L"Answer"), 330, 226);
    t.Item(STATIC, SS_LEFT, 8, 10, 60, 10, -1, TR_N(L"Button words:"));
    t.Item(EDIT, ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP, 70, 8, 186, 13, ID_WA_LABEL, L"");
    t.Item(STATIC, SS_LEFT, 260, 10, 62, 10, ID_WA_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 8, 26, 314, 20, -1,
           TR_N(L"Leave the words empty only for an event's one answer: it is then a single OK button."));
    t.Item(STATIC, SS_LEFT, 8, 50, 314, 10, -1,
           TR_N(L"Its outcomes: when it is clicked, one of them happens, picked by the chances."));
    t.Item(LISTBOX, LBS_NOTIFY | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP, 8, 62, 230, 124,
           ID_WA_LIST, L"");
    t.Item(BUTTON, push, 244, 62, 78, 14, ID_WA_ADD, TR_N(L"Add..."));
    t.Item(BUTTON, push, 244, 78, 78, 14, ID_WA_EDIT, TR_N(L"Edit..."));
    t.Item(BUTTON, push, 244, 94, 78, 14, ID_WA_REMOVE, TR_N(L"Remove"));
    t.Item(STATIC, SS_LEFT, 8, 190, 314, 10, -1, TR_N(L"Up to 8 outcomes. Double-click one to edit it."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 196, 204, 60, 16, IDOK, TR_N(L"OK"));
    t.Item(BUTTON, push, 262, 204, 60, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

static bool CeEditChoice(HWND owner, CeChoice &target, bool alone, bool otherIsOk) {
    CeChoice work;
    if (!CeChoiceCopy(work, target)) return false;
    CeAnswerEdit e = { &work, alone, otherIsOk };
    if (DialogBoxIndirectParamW(Module, CeAnswerTemplate().Get(), owner, CeAnswerProc, (LPARAM)&e) == 1) {
        CeChoiceFree(target);
        target = work;
        return true;
    }
    CeChoiceFree(work);
    return false;
}

// ---- Not in this game: what a Virtual Villagers Custom Island Event can do that a Virtual Families 1 event cannot,
// and why (the area 1 spec, 2026-12-11), in a box whose text scrolls
enum { ID_NH_TEXT = 1590 };

// One line each (each translated on its own), a blank line between them. A new string the caller frees.
static wchar_t *CeNotHereText() {
    const wchar_t *lines[] = {
        TR(L"A Virtual Villagers Custom Island Event can do these things that a Virtual Families 1 event cannot:"),
        TR(L"- Tech points: Virtual Families has no tech points. Events here give or take money instead."),
        TR(L"- The Origins menu: Virtual Families has none. Custom Events is on the Upgrades menu."),
        TR(L"- Making a villager vanish: nobody ever just disappears. An event can let someone die: Health (set to) 0."),
        TR(L"- Puzzles, fruit trees and other food sources: Virtual Families 1 has none of them."),
        TR(L"- Skills, masteries and titles: Virtual Families family members have no skills. Their career is their "
           L"one skill, and Promote raises it."),
        TR(L"Everything an event here can do is in the Outcome window's Effect list: money, food, happiness, health, "
           L"energy and fed (each can be set to 0), a sickness or a cure, a career promotion, house mess, weeds, cleaning, a gender "
           L"presentation, a sex change, a like or a dislike, an age, a new name, a hairstyle, a child, a collectible and "
           L"a tray item."),
    };
    CeBuf b = {};
    for (size_t k = 0; k < sizeof lines / sizeof lines[0]; ++k) {
        if (k) CeBufAdd(b, L"\r\n\r\n");
        CeBufAdd(b, lines[k]);
    }
    if (b.bad) { free(b.s); return 0; }
    return b.s;
}
// Three paragraphs (each translated on its own: a long help text is three lines of the strings table), a blank line
// between them.
static const wchar_t *CeParagraphs(const wchar_t *a, const wchar_t *b, const wchar_t *c) {
    static wchar_t s[4000];
    _snwprintf_s(s, 4000, _TRUNCATE, L"%ls\r\n\r\n%ls\r\n\r\n%ls", a, b, c);
    return s;
}
static INT_PTR CALLBACK CeNotHereProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG:
        if (wchar_t *text = CeNotHereText()) { SetDlgItemTextW(dlg, ID_NH_TEXT, text); free(text); }
        SetFocus(GetDlgItem(dlg, IDOK));
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return FALSE;
    case WM_COMMAND:
        if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) EndDialog(dlg, 0);
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &CeNotHereTemplate() {
    static Template t;
    t.Begin(TR_N(L"Not in this game"), 300, 200);
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 8, 8, 284, 164,
           ID_NH_TEXT, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 228, 178, 64, 16, IDOK, TR_N(L"Close"));
    return t;
}

// ---- the library: every event, from the patcher's Custom Events folder and written in the game, to play, edit or
// delete (VV's "From the library..." dialog 312, with Virtual Families' Play This Event / Edit / Delete kept)
// A written event the Content Filters keep out now (F08 ticked after it was written: its sickness): listed, marked
// "kept out by your Content Filters" and never played, as in the Virtual Families 2 patcher. (The patcher already left
// out the compiled events a filter keeps out.)
// A gender presentation, a sex change or a hairstyle the same with F27 (vf1_custom_events.EFFECT_FILTERS).
// The filters that keep written event `ev` out (kCeSickFilter, kCeDeathFilter, kCeLastingFilter), 0 when none does: what the
// description, the "Not offered:" note, the refusal and the log name (as Codex found in the Virtual Families 2 patcher,
// #765: an event kept out only by F27 was refused as sickness).
static unsigned CeKeptOutBy(const CeEvent &ev) {
    if (!ev.written) return 0;
    unsigned kept = 0;
    if ((gContentFilters & kCeSickFilter) && CeEventSickens(ev)) kept |= kCeSickFilter;
    if ((gContentFilters & kCeDeathFilter) && CeEventKills(ev)) kept |= kCeDeathFilter;
    if ((gContentFilters & kCeLastingFilter) && CeEventHas(ev, CE_PRESENTATION)) kept |= kCeLastingFilter;
    if ((gContentFilters & kCeLastingFilter) && CeEventHas(ev, CE_SEX_CHANGE)) kept |= kCeLastingFilter;
    if ((gContentFilters & kCeLastingFilter) && CeEventHas(ev, CE_NEW_HAIR)) kept |= kCeLastingFilter;
    return kept;
}
static bool CeKeptOut(const CeEvent &ev) {
    return CeKeptOutBy(ev) != 0;
}

// What the event is: its words, its answers, each answer's outcomes with their chances and what each changes.
static void CeDescribe(const CeEvent &ev, CeBuf &b) {
    wchar_t line[700];
    if (CeIsEmail(ev)) {
        CeBufAdd(b, TR(L"Subject:"));
        CeBufAdd(b, L" ");
        CeBufAdd(b, CeTitleRow(ev, true));
        CeBufAdd(b, L"\r\n");
        CeBufAdd(b, TR(L"From:"));
        CeBufAdd(b, L" ");
        CeBufAdd(b, ev.from && ev.from[0] ? ev.from : TR(L"Your Neighbors"));
        CeBufAdd(b, L"\r\n\r\n");
    }
    CeBufAdd(b, ev.title);
    CeBufAdd(b, L"\r\n");
    CeBufAdd(b, ev.written ? TR(L"Written in the game: Edit... changes it, Delete removes it.")
                           : TR(L"From the patcher's Custom Events folder."));
    CeBufAdd(b, L"\r\n");
    if (ev.risky || CeEventRisky(ev)) {
        CeBufAdd(b, TR(L"Risky: it can lower health or set the food to 0, so it asks \"at your own risk\" when you "
                       L"pick it."));
        CeBufAdd(b, L"\r\n");
    }
    if (CeEventKills(ev)) {
        CeBufAdd(b, TR(L"A family member can die in it."));
        CeBufAdd(b, L"\r\n");
    }
    if (CeEventChangesFamily(ev)) {
        CeBufAdd(b, TR(L"It can change a family member or the family for good, so it asks \"at your own risk\" when you "
                       L"pick it."));
        CeBufAdd(b, L"\r\n");
    }
    const unsigned kept = CeKeptOutBy(ev);
    if (kept & kCeSickFilter) {
        CeBufAdd(b, TR(L"It can make someone sick, which your Content Filters keep out (F08), so it is not played."));
        CeBufAdd(b, L"\r\n");
    }
    if (kept & kCeDeathFilter) {
        CeBufAdd(b, TR(L"Someone can die in it, which your Content Filters keep out (F01 or F03), so it is not played."));
        CeBufAdd(b, L"\r\n");
    }
    if ((kept & kCeLastingFilter) && CeEventHas(ev, CE_SEX_CHANGE)) {
        CeBufAdd(b, TR(L"It can change a sex, which your Content Filters keep out (F27), so it is not played."));
        CeBufAdd(b, L"\r\n");
    }
    if ((kept & kCeLastingFilter) && CeEventHas(ev, CE_PRESENTATION)) {
        CeBufAdd(b, TR(L"It can change a gender presentation, which your Content Filters keep out (F27), so it is not "
                       L"played."));
        CeBufAdd(b, L"\r\n");
    }
    if ((kept & kCeLastingFilter) && CeEventHas(ev, CE_NEW_HAIR)) {
        CeBufAdd(b, TR(L"It can change a hairstyle, which your Content Filters keep out (F27), so it is not played."));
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

// The read-only "Not offered:" note: a line "<file or event>: <why>" for each file not read whole (gCeNotOffered)
// and each written event the Content Filters keep out. A new string the caller frees.
static wchar_t *CeNotOfferedNote() {
    CeBuf b = {};
    CeBufAdd(b, TR(L"Not offered:"));
    bool any = gCeNotOffered[0] != 0;
    if (any) { CeBufAdd(b, L"\r\n"); CeBufAdd(b, gCeNotOffered); }
    for (int i = 0; i < gCustomEventCount; ++i) {
        const unsigned kept = CeKeptOutBy(gCustomEvents[i]);
        for (int f = 0; f < 3; ++f) {               // a line for each filter that keeps it out
            if (!(kept & (f == 0 ? kCeSickFilter : f == 1 ? kCeDeathFilter : kCeLastingFilter))) continue;
            wchar_t line[300];
            if (f == 0)
                _snwprintf_s(line, 300, _TRUNCATE, TR(L"%.80ls: it can make someone sick, which your Content Filters "
                                                      L"keep out (F08)."), gCustomEvents[i].title);
            else if (f == 1)
                _snwprintf_s(line, 300, _TRUNCATE, TR(L"%.80ls: someone can die in it, which your Content Filters keep "
                                                      L"out (F01 or F03)."), gCustomEvents[i].title);
            else if (CeEventHas(gCustomEvents[i], CE_SEX_CHANGE))
                _snwprintf_s(line, 300, _TRUNCATE, TR(L"%.80ls: it can change a sex, which your Content Filters keep "
                                                      L"out (F27)."), gCustomEvents[i].title);
            else if (!CeEventHas(gCustomEvents[i], CE_PRESENTATION))
                _snwprintf_s(line, 300, _TRUNCATE, TR(L"%.80ls: it can change a hairstyle, which your Content Filters "
                                                      L"keep out (F27)."), gCustomEvents[i].title);
            else
                _snwprintf_s(line, 300, _TRUNCATE, TR(L"%.80ls: it can change a gender presentation, which your "
                                                      L"Content Filters keep out (F27)."), gCustomEvents[i].title);
            CeBufAdd(b, any ? L"" : L"\r\n");
            CeBufAdd(b, line);
            CeBufAdd(b, L"\r\n");
            any = true;
        }
    }
    if (!any) { CeBufAdd(b, L" "); CeBufAdd(b, TR(L"none. Every event is in the list.")); }
    if (b.bad) { free(b.s); return 0; }
    return b.s;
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
        wchar_t line[400], title[200];
        _snwprintf_s(title, 200, _TRUNCATE, L"%ls: %.80ls",
                     CeIsEmail(gCustomEvents[i]) ? TR(L"Email Event") : TR(L"Popup Event"),
                     gCustomEvents[i].title ? gCustomEvents[i].title : L"");
        if (gCustomEvents[i].written)
            swprintf(line, 400, TR(L"%.150ls  (written in the game)"), title);
        else
            wcscpy_s(line, 400, title);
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

// The draft: kept between openings of the Custom Event window until it is queued (VV's ui.draft), with the place in
// gCustomEvents it was saved as (-1: not saved yet) and its family member in the picture (a villager slot, -1: Random).
struct CeWriter { CeDraft d; int index; int who; bool ready; };
static CeWriter gCeKept = { {}, -1, -1, false };

static void CeKeptReset() {
    CeDraftFree(gCeKept.d);
    gCeKept.index = gCeKept.who = -1;
    gCeKept.ready = false;
}
static bool CeKeptReady() {
    if (gCeKept.ready) return true;
    if (!CeDraftFrom(gCeKept.d, 0)) return false;
    gCeKept.index = gCeKept.who = -1;
    gCeKept.ready = true;
    return true;
}
// Event `index` was deleted: the draft's saved place follows (the draft itself is kept, as a new event if it was that).
static void CeKeptDeleted(int index) {
    if (gCeKept.index == index) gCeKept.index = -1;
    else if (gCeKept.index > index) --gCeKept.index;
}

// Written event `index` deleted: the file is first copied to "<file>.before delete N.bak" (N the first number not
// taken: a copy is never written over), then the event is taken out and the delete is logged. 0 when it was deleted,
// else why not (nothing changed).
static const wchar_t *CeDeleteNow(int index) {
    if (index < gCompiledEventCount || index >= gCustomEventCount || !gCustomEvents[index].written)
        return TR(L"The event could not be deleted, so nothing was changed.");
    wchar_t path[kCePathCap], copy[kCePathCap + 32], pathForm[VF2_LONG_ROOM], copyForm[VF2_LONG_ROOM];
    const wchar_t *keptName = L"";
    const wchar_t *pathAt = CeWrittenPath(path, kCePathCap, false) ? vf2_long_wpath(path, pathForm) : 0;
    if (pathAt && GetFileAttributesW(pathAt) != INVALID_FILE_ATTRIBUTES) {
        bool kept = false;
        for (int n = 1; n <= 9999 && !kept; ++n) {
            // a file's name: never translated; one that would not fit is refused, never cut
            if (_snwprintf_s(copy, kCePathCap + 32, _TRUNCATE, L"%ls.before delete %d.bak", path, n) < 0) break;
            const wchar_t *copyAt = vf2_long_wpath(copy, copyForm);
            if (!copyAt) break;
            if (GetFileAttributesW(copyAt) != INVALID_FILE_ATTRIBUTES) continue;
            kept = CopyFileW(pathAt, copyAt, TRUE) != 0;    // TRUE: never over a copy already there
            if (!kept) break;
        }
        if (!kept)
            return TR(L"A copy of the file of written events could not be kept before the delete, so nothing was deleted.");
        const wchar_t *slash = wcsrchr(copy, L'\\');
        keptName = slash ? slash + 1 : copy;
    }
    wchar_t title[CE_MAX_TITLE * 2 + 1];
    wcsncpy_s(title, CE_MAX_TITLE * 2 + 1, gCustomEvents[index].title ? gCustomEvents[index].title : L"", _TRUNCATE);
    if (!CeCommitWritten(index - gCompiledEventCount, 0))
        return gCeSaveWhy ? gCeSaveWhy : TR(L"The event could not be deleted, so nothing was changed.");
    CeKeptDeleted(index);
    if (LogOn() && LogsRecord) {
        wchar_t lines[500];
        if (keptName[0])
            swprintf(lines, 500, LOG_EN(L"Event: %ls\nKept: a copy of the file from before the delete, %ls.\n"), title,
                     keptName);
        else
            swprintf(lines, 500, LOG_EN(L"Event: %ls\n"), title);
        LogsRecord(LOG_EN(L"Custom Event deleted"), -1, lines);
    }
    return 0;
}

// Delete in the library: asked first (Yes / No, No the default), then CeDeleteNow. True when it was deleted.
static bool CeDeleteWritten(HWND dlg, int index) {
    wchar_t s[400];
    swprintf(s, 400, TR(L"Delete \"%.80ls\"? It is gone for good: this cannot be undone."), gCustomEvents[index].title);
    if (!ConfirmRisky(dlg, s)) return false;
    const wchar_t *why = CeDeleteNow(index);
    if (why) Message(dlg, why);
    return !why;
}

// The library's answers (EndDialog): the event to play, or the written event to edit, + its place in gCustomEvents.
enum { CE_LIB_PLAY = 0x10000, CE_LIB_EDIT = 0x20000 };

static INT_PTR CALLBACK CustomEventsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        CeFillList(dlg, gCeKept.index >= 0 ? gCeKept.index : 0);
        wchar_t *note = CeNotOfferedNote();
        SetDlgItemTextW(dlg, ID_CE_NOTE, note ? note : L"");
        free(note);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_CE_LIST && HIWORD(wp) == LBN_SELCHANGE) { CeShowSelected(dlg); return TRUE; }
        int index = CeSelectedEvent(dlg);
        if (id == ID_CE_PLAY || (id == ID_CE_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            if (index >= 0) EndDialog(dlg, CE_LIB_PLAY + index);   // asked and charged as the editor's Queue event
        } else if (id == ID_CE_EDIT && HIWORD(wp) == BN_CLICKED) {
            if (index < 0 || !gCustomEvents[index].written) break;
            if (gCustomEvents[index].pageCount != 1) {
                Message(dlg, TR(L"This event has more than one page, so it can't be edited here."));
                break;
            }
            EndDialog(dlg, CE_LIB_EDIT + index);
        } else if (id == ID_CE_DELETE && HIWORD(wp) == BN_CLICKED) {
            if (index < 0 || !gCustomEvents[index].written) break;
            if (CeDeleteWritten(dlg, index)) CeFillList(dlg, index < gCustomEventCount ? index : gCustomEventCount - 1);
        } else if (id == ID_CE_HELP && HIWORD(wp) == BN_CLICKED) {
            MessageTitled(dlg, CeParagraphs(
                                  TR(L"Every event you can play: the ones in the patcher's Custom Events folder (change "
                                  L"them there, then click Enable/Disable Patches) and the ones written in the game."),
                                  TR(L"Play This Event buys the picked event, as Queue event does. Edit... opens an event "
                                  L"written in the game in the Custom Event window. Delete removes one for good, after "
                                  L"keeping a copy of the file beside it (its name with .before delete)."),
                                  TR(L"Not offered lists each file that was not read whole and each event that is not "
                                  L"offered, with the reason.")),
                          TR(L"Custom Events: the library"));
        } else if (id == IDCANCEL) {
            EndDialog(dlg, 0);                           // Cancel, Esc: back to the Custom Event window
        }
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;       // the X: the same as Cancel
    }
    return FALSE;
}

static Template &CustomEventsTemplate() {
    static Template t;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Begin(TR_N(L"Custom Events: the library"), 440, 290);
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP,
           8, 8, 172, 196, ID_CE_LIST, L"");
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 186, 8, 246, 196,
           ID_CE_DESC, L"");
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 8, 210, 424, 52,
           ID_CE_NOTE, L"");
    t.Item(BUTTON, push, 8, 268, 20, 16, ID_CE_HELP, L"?");
    t.Item(BUTTON, push, 34, 268, 54, 16, ID_CE_EDIT, TR_N(L"Edit..."));
    t.Item(BUTTON, push, 92, 268, 54, 16, ID_CE_DELETE, TR_N(L"Delete"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 282, 268, 86, 16, ID_CE_PLAY, TR_N(L"Play This Event"));
    t.Item(BUTTON, push, 372, 268, 60, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

static int CeLibrary(HWND owner) {
    return (int)DialogBoxIndirectParamW(Module, CustomEventsTemplate().Get(), owner, CustomEventsProc, 0);
}

// ---- the Custom Event window: the editor, first (VV's Custom Island Event dialog 302 opens on it: the area 1 spec,
// 2026-12-11)
enum { ID_WE_TITLE = 1500, ID_WE_COUNT, ID_WE_TEXT, ID_WE_ANSWERS, ID_WE_ADD, ID_WE_EDIT, ID_WE_REMOVE, ID_WE_TEXT_COUNT,
       ID_WE_WHO, ID_WE_NOT_HERE, ID_WE_LIBRARY, ID_WE_HELP, ID_WE_POPUP, ID_WE_EMAIL, ID_WE_SUBJECT, ID_WE_FROM,
       ID_WE_NOTE };

static void CeFillAnswers(HWND dlg, const CeDraft &d, int select) {
    HWND list = GetDlgItem(dlg, ID_WE_ANSWERS);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    for (int k = 0; k < d.answerCount; ++k) {
        wchar_t line[400];
        const wchar_t *words = d.answers[k].label && d.answers[k].label[0] ? d.answers[k].label
                                                                           : TR(L"(a single OK button)");
        if (d.answers[k].outcomeCount == 1) swprintf(line, 400, TR(L"%.80ls  (1 outcome)"), words);
        else swprintf(line, 400, TR(L"%.80ls  (%d outcomes)"), words, d.answers[k].outcomeCount);
        SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
    }
    if (select >= d.answerCount) select = d.answerCount - 1;
    SendMessageW(list, LB_SETCURSEL, select, 0);
    CeListWidth(list);
    EnableWindow(GetDlgItem(dlg, ID_WE_ADD), d.answerCount < CE_MAX_CHOICES);
    EnableWindow(GetDlgItem(dlg, ID_WE_EDIT), d.answerCount > 0);
    EnableWindow(GetDlgItem(dlg, ID_WE_REMOVE), d.answerCount > 0);
}

// "Family member in the picture:": Random, then every family member at home by name; `who` picked (Random when they
// are no longer at home).
static void CeFillWho(HWND dlg, int who) {
    SendDlgItemMessageW(dlg, ID_WE_WHO, CB_RESETCONTENT, 0, 0);
    CeComboAdd(dlg, ID_WE_WHO, TR(L"Random"), -1);
    int pick = 0;
    for (int i = 0; i < VillagerSlots; ++i) {
        if (!CeAtHome(i)) continue;
        int row = (int)SendDlgItemMessageW(dlg, ID_WE_WHO, CB_ADDSTRING, 0,
                                           (LPARAM)NameW((const char *)(Villager(i) + 0x2A44), 0x19));
        if (row < 0) continue;
        SendDlgItemMessageW(dlg, ID_WE_WHO, CB_SETITEMDATA, row, i);
        if (i == who) pick = row;
    }
    SendDlgItemMessageW(dlg, ID_WE_WHO, CB_SETCURSEL, pick, 0);
}
static int CeWhoPicked(HWND dlg) {
    int row = (int)SendDlgItemMessageW(dlg, ID_WE_WHO, CB_GETCURSEL, 0, 0);
    int who = row < 0 ? -1 : (int)SendDlgItemMessageW(dlg, ID_WE_WHO, CB_GETITEMDATA, row, 0);
    return CeAtHome(who) ? who : -1;
}

// "How it comes:": the subject and the sender only with Email (their words stay in the boxes), and what it means.
static const wchar_t *CeHowNote(bool email) {
    return email ? TR(L"It comes as an e-mail: drop a family member on the computer to read it. Queue event also keeps it "
                      L"on this computer (From the library... lists it); Cancel keeps what you typed for the next time.")
                 : TR(L"Queue event saves the event on this computer, apart from the patcher's own files, and buys it. An "
                      L"event written here has one page; pages that branch are written in the patcher's Custom Events "
                      L"folder.");
}
static void CeShowHowItComes(HWND dlg) {
    const bool email = IsDlgButtonChecked(dlg, ID_WE_EMAIL) == BST_CHECKED;
    EnableWindow(GetDlgItem(dlg, ID_WE_SUBJECT), email);
    EnableWindow(GetDlgItem(dlg, ID_WE_FROM), email);
    SetDlgItemTextW(dlg, ID_WE_NOTE, CeHowNote(email));
}

// The draft in the window's boxes and lists.
static void CeShowDraft(HWND dlg) {
    CheckRadioButton(dlg, ID_WE_POPUP, ID_WE_EMAIL, gCeKept.d.email ? ID_WE_EMAIL : ID_WE_POPUP);
    SetDlgItemTextW(dlg, ID_WE_SUBJECT, gCeKept.d.subject ? gCeKept.d.subject : L"");
    SetDlgItemTextW(dlg, ID_WE_FROM, gCeKept.d.from ? gCeKept.d.from : L"");
    CeShowHowItComes(dlg);
    SetDlgItemTextW(dlg, ID_WE_TITLE, gCeKept.d.title ? gCeKept.d.title : L"");
    SetDlgItemTextW(dlg, ID_WE_TEXT, gCeKept.d.text ? gCeKept.d.text : L"");
    CeShowCount(dlg, ID_WE_TITLE, ID_WE_COUNT, CE_MAX_TITLE);
    CeShowCount(dlg, ID_WE_TEXT, ID_WE_TEXT_COUNT, CE_MAX_TEXT);
    CeFillAnswers(dlg, gCeKept.d, 0);
    CeFillWho(dlg, gCeKept.who);
}

// How it comes, its subject and its sender, from the boxes to the draft.
static void CeKeepHeader(HWND dlg) {
    wchar_t *subject = CeBoxText(dlg, ID_WE_SUBJECT), *from = CeBoxText(dlg, ID_WE_FROM);
    if (subject) { free(gCeKept.d.subject); gCeKept.d.subject = subject; }
    if (from) { free(gCeKept.d.from); gCeKept.d.from = from; }
    gCeKept.d.email = IsDlgButtonChecked(dlg, ID_WE_EMAIL) == BST_CHECKED;
}

// The words typed and the family member picked, kept in the draft for the next opening (Cancel keeps them, as VV's).
static void CeKeepBoxes(HWND dlg) {
    wchar_t *title = CeBoxText(dlg, ID_WE_TITLE), *text = CeBoxText(dlg, ID_WE_TEXT);
    if (title) { free(gCeKept.d.title); gCeKept.d.title = title; }
    if (text) { free(gCeKept.d.text); gCeKept.d.text = text; }
    CeKeepHeader(dlg);
    gCeKept.who = CeWhoPicked(dlg);
}

// Two drafts hold the same title, text, kind, subject, sender and answers (every outcome's chance, next page, words and effects).
static bool CeSameWords(const wchar_t *a, const wchar_t *b) { return !wcscmp(a ? a : L"", b ? b : L""); }
static bool CeSameDraft(const CeDraft &a, const CeDraft &b) {
    if (!CeSameWords(a.title, b.title) || !CeSameWords(a.text, b.text) || a.answerCount != b.answerCount) return false;
    if (a.email != b.email || !CeSameWords(a.subject, b.subject) || !CeSameWords(a.from, b.from)) return false;
    for (int c = 0; c < a.answerCount; ++c) {
        const CeChoice &x = a.answers[c], &y = b.answers[c];
        if (!CeSameWords(x.label, y.label) || x.outcomeCount != y.outcomeCount) return false;
        for (int o = 0; o < x.outcomeCount; ++o) {
            const CeOutcome &p = x.outcomes[o], &q = y.outcomes[o];
            if (p.weight != q.weight || p.next != q.next || p.effectCount != q.effectCount ||
                p.condition != q.condition || !CeSameWords(p.result, q.result))
                return false;
            for (int k = 0; k < p.effectCount; ++k) {
                const CeEffect &e = p.effects[k], &f = q.effects[k];
                if (e.code != f.code || e.a != f.a || e.b != f.b || e.target != f.target || wcscmp(e.name, f.name))
                    return false;
            }
        }
    }
    return true;
}

// The draft holds words or answers that are not saved anywhere: a new draft with anything in it, or an event from
// the library whose draft differs from the event as it is saved (its edits would be lost).
static bool CeKeptUnsaved() {
    if (gCeKept.index < 0)
        return (gCeKept.d.title && gCeKept.d.title[0]) || (gCeKept.d.text && gCeKept.d.text[0]) ||
               (gCeKept.d.subject && gCeKept.d.subject[0]) || (gCeKept.d.from && gCeKept.d.from[0]) ||
               gCeKept.d.answerCount > 0;
    if (gCeKept.index >= gCustomEventCount) return true;
    CeDraft saved;
    if (!CeDraftFrom(saved, &gCustomEvents[gCeKept.index])) return true;   // can't tell: ask
    bool same = CeSameDraft(gCeKept.d, saved);
    CeDraftFree(saved);
    return !same;
}

// Queue event: the draft checked as the patcher checks a Custom Events file, then saved among the events written in
// the game (Virtual Families' saving on OK: Written Events.dat, over the one it was edited from). The place in
// gCustomEvents of the event to buy, or -1 (refused: said why, nothing bought).
static int CeQueueDraft(HWND dlg) {
    CeDraft &d = gCeKept.d;
    CeKeepHeader(dlg);
    wchar_t *title = CeBoxText(dlg, ID_WE_TITLE), *text = CeBoxText(dlg, ID_WE_TEXT);
    const wchar_t *why = title && text ? CeDraftProblem(title, text, d, gContentFilters) : L"";
    if (why && why[0] && !CeDraftProblem(title, text, d, 0)) {   // only the Content Filters keep it out: a refusal
        const wchar_t *p08 = CeDraftProblem(title, text, d, gContentFilters & kCeSickFilter);
        const wchar_t *p27 = CeDraftProblem(title, text, d, gContentFilters & kCeLastingFilter);
        const wchar_t *deaths = CeDraftProblem(title, text, d, gContentFilters & kCeDeathFilter);
        const bool f08 = p08 && p08[0], f27 = p27 && p27[0];
        CeLogPurchaseTitled(PURCHASE_REFUSED, title, CustomEventCost(),
                            deaths && deaths[0] ? LOG_EN(L"Your Content Filters keep deaths out (F01 or F03).")
                            : f08 && f27 ? LOG_EN(L"Your Content Filters keep serious illness and lasting changes to a "
                                                L"family member out (F08, F27).")
                            : f27 ? LOG_EN(L"Your Content Filters keep lasting changes to a family member out (F27).")
                                  : LOG_EN(L"Your Content Filters keep serious illness out (F08)."));
    }
    int written = gCustomEventCount - gCompiledEventCount;
    int at = gCeKept.index >= gCompiledEventCount && gCeKept.index < gCustomEventCount
                 ? gCeKept.index - gCompiledEventCount : written;
    if (!why && at == written && written >= CE_MAX_WRITTEN)
        why = TR(L"There can be at most 200 events written in the game. Delete one in From the library... first.");
    CeEvent ev;
    if (!why && !CeEventFromDraft(d, title, text, ev)) why = L"";
    if (!why && !CeCommitWritten(at, &ev)) {
        CeEventFree(ev);
        why = gCeSaveWhy ? gCeSaveWhy : TR(L"The event could not be saved, so nothing was changed.");
    }
    if (why) {
        free(title);
        free(text);
        if (why[0]) Message(dlg, why);
        return -1;
    }
    free(d.title);
    free(d.text);
    d.title = title;
    d.text = text;
    gCeKept.index = gCompiledEventCount + at;
    gCeKept.who = CeWhoPicked(dlg);
    return gCeKept.index;
}

// Edit... in the library: written event `index` becomes the draft (asked first when the draft is not saved).
static void CeEditFromLibrary(HWND dlg, int index) {
    if (CeKeptUnsaved()) {
        wchar_t s[400];
        swprintf(s, 400, TR(L"The event you are writing is not saved. Put \"%.80ls\" in its place?"),
                 gCustomEvents[index].title);
        if (!ConfirmRisky(dlg, s)) return;
    }
    CeDraft fresh;
    if (!CeDraftFrom(fresh, &gCustomEvents[index])) return;
    CeDraftFree(gCeKept.d);
    gCeKept.d = fresh;
    gCeKept.index = index;
    CeShowDraft(dlg);
}

static INT_PTR CALLBACK CeWriterProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    CeDraft &d = gCeKept.d;
    switch (msg) {
    case WM_INITDIALOG:
        SendDlgItemMessageW(dlg, ID_WE_TEXT, EM_SETLIMITTEXT, 0, 0);   // never cut: a long text is refused on OK
        UseNameFont(dlg, ID_WE_WHO);
        CeShowDraft(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_WE_TITLE && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_WE_TITLE, ID_WE_COUNT, CE_MAX_TITLE); return TRUE; }
        if (id == ID_WE_TEXT && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_WE_TEXT, ID_WE_TEXT_COUNT, CE_MAX_TEXT); return TRUE; }
        if ((id == ID_WE_POPUP || id == ID_WE_EMAIL) && HIWORD(wp) == BN_CLICKED) { CeShowHowItComes(dlg); return TRUE; }
        int row = CeSelectedRow(dlg, ID_WE_ANSWERS);
        if (id == ID_WE_ADD && HIWORD(wp) == BN_CLICKED) {
            if (d.answerCount >= CE_MAX_CHOICES) { Message(dlg, TR(L"An event has at most 7 answers.")); return TRUE; }
            CeChoice &slot = d.answers[d.answerCount];
            if (!CeChoiceNew(slot)) return TRUE;
            if (!CeOutcomeNew(slot.outcomes[0])) { CeChoiceFree(slot); return TRUE; }
            slot.outcomeCount = 1;                       // one outcome to begin with: nothing happens, the popup closes
            if (CeEditChoice(dlg, slot, d.answerCount == 0, CeOtherIsOk(d, -1))) {
                ++d.answerCount;
                CeFillAnswers(dlg, d, d.answerCount - 1);
            } else {
                CeChoiceFree(slot);
            }
        } else if ((id == ID_WE_EDIT && HIWORD(wp) == BN_CLICKED) || (id == ID_WE_ANSWERS && HIWORD(wp) == LBN_DBLCLK)) {
            if (row >= 0 && row < d.answerCount && CeEditChoice(dlg, d.answers[row], d.answerCount == 1, CeOtherIsOk(d, row)))
                CeFillAnswers(dlg, d, row);
        } else if (id == ID_WE_REMOVE && HIWORD(wp) == BN_CLICKED) {
            if (row < 0 || row >= d.answerCount) return TRUE;
            CeChoiceFree(d.answers[row]);
            memmove(&d.answers[row], &d.answers[row + 1], (size_t)(d.answerCount - row - 1) * sizeof(CeChoice));
            --d.answerCount;
            memset(&d.answers[d.answerCount], 0, sizeof(CeChoice));
            CeFillAnswers(dlg, d, row);
        } else if (id == ID_WE_NOT_HERE && HIWORD(wp) == BN_CLICKED) {
            DialogBoxIndirectParamW(Module, CeNotHereTemplate().Get(), dlg, CeNotHereProc, 0);
        } else if (id == ID_WE_HELP && HIWORD(wp) == BN_CLICKED) {
            MessageTitled(dlg, CeParagraphs(
                                  TR(L"Write an event here: its title, its description and up to 7 answers, each with its "
                                  L"outcomes and their chances, and each outcome's words and effects. {name} is the "
                                  L"first name of the family member in the picture."),
                                  TR(L"Queue event saves the event on this computer (apart from the patcher's own files, "
                                  L"so patching again keeps it) and asks the price. A Popup comes as soon as the Upgrades "
                                  L"menu is closed; an Email waits on the computer until a family member is dropped "
                                  L"there. Cancel keeps what you wrote for next time."),
                                  TR(L"From the library... lists every event, from the patcher's Custom Events folder and "
                                  L"written here, to play, edit or delete. Not in this game... says what a Virtual "
                                  L"Villagers island event can do that this game cannot.")),
                          TR(L"Custom Event"));
        } else if (id == ID_WE_LIBRARY && HIWORD(wp) == BN_CLICKED) {
            CeKeepBoxes(dlg);
            int picked = CeLibrary(dlg);
            if (picked >= CE_LIB_EDIT && picked - CE_LIB_EDIT < gCustomEventCount) {
                CeEditFromLibrary(dlg, picked - CE_LIB_EDIT);
            } else if (picked >= CE_LIB_PLAY && picked - CE_LIB_PLAY < gCustomEventCount) {
                EndDialog(dlg, 1 + picked - CE_LIB_PLAY);   // that event, bought as it is; the draft stays
            } else {
                CeShowDraft(dlg);                            // a delete there may have changed what the draft is
            }
        } else if (id == IDOK && HIWORD(wp) == BN_CLICKED) {
            int index = CeQueueDraft(dlg);
            if (index >= 0) EndDialog(dlg, 1 + index);
        } else if (id == IDCANCEL && HIWORD(wp) == BN_CLICKED) {
            CeKeepBoxes(dlg);
            EndDialog(dlg, 0);                           // Cancel, Esc: nothing bought; the draft is kept
        }
        return TRUE;
    }
    case WM_CLOSE: CeKeepBoxes(dlg); EndDialog(dlg, 0); return TRUE;   // the X: the same as Cancel
    }
    return FALSE;
}

static Template &CeWriterTemplate() {
    static Template t;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP;
    t.Begin(TR_N(L"Custom Event"), 420, 332);
    t.Item(STATIC, SS_LEFT, 8, 10, 56, 10, -1, TR_N(L"Event title:"));
    t.Item(EDIT, ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP, 66, 8, 250, 13, ID_WE_TITLE, L"");
    t.Item(STATIC, SS_LEFT, 322, 10, 90, 10, ID_WE_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 8, 27, 92, 10, -1, TR_N(L"How it comes:"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON | WS_GROUP | WS_TABSTOP, 104, 26, 100, 12, ID_WE_POPUP, TR_N(L"Popup"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON, 210, 26, 100, 12, ID_WE_EMAIL, TR_N(L"Email"));
    t.Item(STATIC, SS_LEFT | WS_GROUP, 8, 42, 56, 10, -1, TR_N(L"Subject:"));
    t.Item(EDIT, ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP, 66, 40, 150, 13, ID_WE_SUBJECT, L"");
    t.Item(STATIC, SS_LEFT, 222, 42, 36, 10, -1, TR_N(L"From:"));
    t.Item(EDIT, ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP, 262, 40, 150, 13, ID_WE_FROM, L"");
    t.Item(STATIC, SS_LEFT, 8, 58, 56, 10, -1, TR_N(L"Description:"));
    t.Item(EDIT, ES_MULTILINE | ES_WANTRETURN | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 66, 56, 346, 78,
           ID_WE_TEXT, L"");
    t.Item(STATIC, SS_LEFT, 66, 136, 346, 10, ID_WE_TEXT_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 66, 148, 346, 20, -1,
           TR_N(L"{name} in the description or a result is the first name of the family member in the picture."));
    t.Item(BUTTON, BS_GROUPBOX, 8, 170, 404, 86, -1,
           TR_N(L"Answers (up to 7 buttons; none: one OK button; double-click to edit)"));
    t.Item(LISTBOX, LBS_NOTIFY | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP, 16, 184, 300,
           66, ID_WE_ANSWERS, L"");
    t.Item(BUTTON, push, 322, 184, 82, 14, ID_WE_ADD, TR_N(L"Add..."));
    t.Item(BUTTON, push, 322, 200, 82, 14, ID_WE_EDIT, TR_N(L"Edit..."));
    t.Item(BUTTON, push, 322, 216, 82, 14, ID_WE_REMOVE, TR_N(L"Remove"));
    t.Item(STATIC, SS_LEFT, 8, 264, 112, 10, -1, TR_N(L"Family member in the picture:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 122, 262, 190, 64, ID_WE_WHO, L"");
    t.Item(STATIC, SS_LEFT, 8, 280, 404, 26, ID_WE_NOTE, L"");   // CeShowHowItComes
    t.Item(BUTTON, push, 8, 310, 80, 16, ID_WE_NOT_HERE, TR_N(L"Not in this game..."));
    t.Item(BUTTON, push, 92, 310, 80, 16, ID_WE_LIBRARY, TR_N(L"From the library..."));
    t.Item(BUTTON, push, 176, 310, 20, 16, ID_WE_HELP, L"?");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 278, 310, 64, 16, IDOK, TR_N(L"Queue event"));
    t.Item(BUTTON, push, 346, 310, 66, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

// ---- buying it: the area 1 spec's order (VV's story_custom_island_event, with Virtual Families' money)
// The risky question: today's sentence, then VV's advice line; OK / Cancel, Cancel the default, topmost.
// `family`: with an effect that changes a family member or the family for good; `body`: health or the food, as ever.
// `kills`: with a health of 0.
static bool CeRiskOk(HWND owner, bool body, bool family, bool kills) {
    wchar_t s[1200];
    _snwprintf_s(s, 1200, _TRUNCATE, L"%ls%ls%ls%ls%ls\r\n\r\n%ls",
                 kills ? TR(L"A family member can die in this event.") : L"",
                 kills ? L"\r\n" : L"",
                 family ? TR(L"This event can change a family member or the family for good.") : L"",
                 family ? L"\r\n" : L"",
                 body ? TR(L"This event can lower health or set the food to 0. Do this at your own risk?")
                      : TR(L"Do this at your own risk?"),
                 TR(L"Recommended to make a backup of the save. May cause issues with gameplay. "
                    L"Continue at your own risk!"));
    return MessageBoxW(owner, s, TR(L"Custom Event: do at your own risk"),
                       MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2 | MB_TOPMOST) == IDOK;
}

// Event `index` (queued in the editor, or picked in the library) bought: the refusals, the risky question, the price
// question; then it is on its way: a popup comes, and is charged, as soon as the Upgrades menu is closed; an e-mail is
// charged now and waits on the computer. Every outcome is logged. True when it was bought.
static bool CeBuy(HWND owner, int index, int who) {
    if (index < 0 || index >= gCustomEventCount) return false;
    const CeEvent &ev = gCustomEvents[index];
    int price = CustomEventCost();
    // a written event the Content Filters now keep out (F08 or F27 ticked after it was written): which one says so
    if (CeKeptOutBy(ev) & kCeDeathFilter) {
        Message(owner, TR(L"A family member can die in this event, and your Content Filters keep deaths out (F01 or F03). "
                          L"Edit the event to take the death out, or untick F01 and F03 in the patcher."));
        CeLogPurchase(PURCHASE_REFUSED, index, price, LOG_EN(L"Your Content Filters keep deaths out (F01 or F03)."));
        return false;
    }
    if (const unsigned kept = CeKeptOutBy(ev)) {
        const bool f08 = (kept & kCeSickFilter) != 0, f27 = (kept & kCeLastingFilter) != 0;
        const bool sex = f27 && CeEventHas(ev, CE_SEX_CHANGE), hair = f27 && CeEventHas(ev, CE_NEW_HAIR);
        Message(owner, f08 && sex
                           ? TR(L"This event can make someone sick and change a sex, and your Content Filters keep "
                                L"both out (F08, F27). Edit the event to take them out, or untick F08 and F27 in the "
                                L"patcher.")
                       : sex
                           ? TR(L"This event can change a sex, and your Content Filters keep lasting changes to a "
                                L"family member out (F27). Edit the event to take the change out, or untick F27 in "
                                L"the patcher.")
                       : hair && !CeEventHas(ev, CE_PRESENTATION)
                           ? TR(L"This event can change a hairstyle, and your Content Filters keep lasting changes to a "
                                L"family member out (F27). Edit the event to take the change out, or untick F27 in "
                                L"the patcher.")
                       : f08 && f27
                           ? TR(L"This event can make someone sick and change a gender presentation, and your Content "
                                L"Filters keep both out (F08, F27). Edit the event to take them out, or untick F08 and "
                                L"F27 in the patcher.")
                       : f27
                           ? TR(L"This event can change a gender presentation, and your Content Filters keep lasting "
                                L"changes to a family member out (F27). Edit the event to take the change out, or "
                                L"untick F27 in the patcher.")
                           : TR(L"This event can make someone sick, and your Content Filters keep serious illness out "
                                L"(F08). Edit the event to take the sickness out, or untick F08 in the patcher."));
        CeLogPurchase(PURCHASE_REFUSED, index, price,
                      f08 && f27 ? LOG_EN(L"Your Content Filters keep serious illness and lasting changes to a family "
                                          L"member out (F08, F27).")
                      : f27 ? LOG_EN(L"Your Content Filters keep lasting changes to a family member out (F27).")
                            : LOG_EN(L"Your Content Filters keep serious illness out (F08)."));
        return false;
    }
    const bool email = CeIsEmail(ev);
    bool full = false;
    if (email && !EvMailCanQueue(&full)) {      // before any question: nothing is charged
        Message(owner, full ? TR(L"32 bought events are already waiting to happen, so no more can be queued now. "
                                 L"Nothing was charged.")
                            : TR(L"E-mail events are not available with this game file, so no event was queued. Choose "
                                 L"Popup instead."));
        CeLogPurchase(PURCHASE_REFUSED, index, price,
                      full ? LOG_EN(L"32 bought e-mails already wait on the computer.")
                           : LOG_EN(L"E-mail events are not available with this game file."));
        return false;
    }
    // the Virtual Villagers patcher's rule for risky (never crashing) effects: allowed, at the player's own risk
    const bool body = ev.risky || CeEventRisky(ev), family = CeEventChangesFamily(ev);
    if ((body || family) && !CeRiskOk(owner, body, family, CeEventKills(ev))) {
        CeLogPurchase(PURCHASE_CANCELLED, index, price,
                      LOG_EN(L"The player pressed Cancel on the at-your-own-risk question."));
        return false;
    }
    wchar_t s[300];
    wchar_t ask[200];                           // each line translated on its own (the strings table has no CR LF)
    swprintf(ask, 200, TR(L"Do you want to buy Custom Event for $%d?"), price);
    // VV's Custom Island Event (story_custom_ui.inc): one CR LF before "Press OK...", no blank line
    _snwprintf_s(s, 300, _TRUNCATE, L"%ls\r\n%ls", ask, TR(L"Press OK to confirm, or Cancel."));
    if (!AskOkCancel(owner, s, TR(L"Custom Event"))) {
        CeLogPurchase(PURCHASE_CANCELLED, index, price, LOG_EN(L"The player pressed Cancel on the price question."));
        return false;
    }
    if (email) {
        if (!CeQueueEmail(owner, index, who, price)) return false;
        MessageTitled(owner, TR(L"Your custom event is on its way. It comes as an e-mail: drop a family member on the "
                                L"computer to read it."), TR(L"Custom Event"));
    } else {
        gCustomPending = index + 1;
        gCustomWho = who;
        MessageTitled(owner, TR(L"Your custom event is on its way."), TR(L"Custom Event"));
    }
    if (index == gCeKept.index) CeKeptReset();        // the draft was queued: the next one starts fresh (VV)
    return true;
}

// The Upgrades menu's Custom Events...: the money first (a family that cannot pay is told so before the window
// opens), then the Custom Event window, then the purchase. True when an event was bought (the Upgrades menu then
// closes and it pops up).
static bool ShowCustomEvents(HWND owner) {
    LoadCustomEvents();
    int price = CustomEventCost();
    if (CurrentMoney() < price) {
        NotEnoughMoney(owner, price);
        wchar_t how[120];
        swprintf(how, 120, LOG_EN(L"The family has only $%.0f."), (double)CurrentMoney());
        CeLogPurchase(PURCHASE_REFUSED, -1, price, how);
        return false;
    }
    if (!CeKeptReady()) return false;
    int picked = (int)DialogBoxIndirectParamW(Module, CeWriterTemplate().Get(), owner, CeWriterProc, 0) - 1;
    if (picked < 0) {
        CeLogPurchase(PURCHASE_CANCELLED, -1, price, LOG_EN(L"The player pressed Cancel, Esc or the window's X."));
        return false;
    }
    return CeBuy(owner, picked, gCeKept.who);
}
