// ---------------------------------------------------------------- More Events (setting MoreEvents)
// The Virtual Villagers patcher's "More Island Events" for Virtual Families: the owner's 38 new Random Events for
// this game (patcher/vf1_more_events.py, the approved draft word for word; more_events_data.inc is written from it).
// They are Custom Events' events (custom_events.inc): the same structures, popups (their text scrolls: nothing is
// ever cut), outcomes, effects, Content Filters and Content Notes, and this DLL's own random numbers (CeRandom).
//
// WHEN THEY COME (the owner's rule, Q2 of the draft; the Virtual Villagers patcher's story_collection.inc): the two
// places the game delivers a natural Random Event call this DLL instead of the game's own fire --
//   0x445353 `call FireEvent 0x41B360`      (the island-event check's Popup Event, UpdateScene)
//   0x44507D `call FireEmailEvent 0x41B3A0` (the queued event e-mail being opened)
// -- and there the roll against the replacement chance (gMeReplacePercent in 100: settings.ini [MoreEvents]
// ReplacePercent, 0..100 from the slider in More Events' Settings... window, ME_REPLACE_DEFAULT 30 when missing;
// Owner's Defaults 50): on a pass one of
// these events of the SAME kind (an Email Event for the e-mail, a Popup Event for the popup) that can happen now comes
// instead, each equally likely, and the game's own event does not happen that time. When none can, or the roll fails,
// the game's own call is made unchanged, so the game's events keep exactly their own odds among themselves. Every roll
// and draw is CeRandom: the game's rand() is never called for them. The game's two event achievements count it, as
// FireEvent / FireEmailEvent count every event (0x413210 ids 4 and 5). How often the check comes is the game's timer,
// so the Event and Collectible Frequency slider (sliders.inc) changes these as it changes the game's own.
// Roll the Dice and the game's own Pick an Event entries are never replaced. Pick an Event lists these after the
// game's 71 (events.inc); the Family History log writes each one as a Random Event (vf1logs.dll VF1Logs_RandomEvent).
//
// Every Random Event Can Happen (events.inc, gEveryEventOn: the [Patches] value EveryEventCanHappen) covers these too,
// as the Virtual Families 2 patcher's does: with it on, an event's age limits and needs are skipped (any family
// member at home can be its person; the night and two people at home are not needed), except the needs that are
// technically impossible without them: TV Night's TV (its group activity is watching it). Content Filters, each
// outcome's If: and the replacement chance above are unchanged.

struct MeInfo {
    const wchar_t *title;
    int kind;                       // 1 Email Event, 2 Popup Event
    int ageLow, ageHigh;            // the person's age, [low, high) in the game's age units (-1: no bound)
    unsigned needs;                 // bit k: need k (ME_NEED_*)
    unsigned filters;               // the event's own Content Filters (bit k = F(k+1))
    unsigned outcomeFilters[8];     // each outcome's filters, in choice order
    int conditions[8];              // each outcome's If: (ME_IF_*), in choice order
    const wchar_t *note;            // its Content Notes line, or 0
    CePage *page;
};
enum { ME_EMAIL = 1, ME_POPUP = 2 };
enum { ME_NEED_TV = 1, ME_NEED_NIGHT = 2, ME_NEED_TWO = 3 };   // 4..6 are Virtual Families 2's weather: none here
enum { ME_IF_FEW_WEEDS = 1, ME_IF_MANY_WEEDS, ME_IF_TIDY, ME_IF_UNTIDY };
enum { ME_PICK_BASE = 1000 };       // Pick an Event's list data for More Events' event k: ME_PICK_BASE + k

struct MeWord { const wchar_t *token; const wchar_t *male; const wchar_t *female; };   // a pronoun: his / her

#include "more_events_data.inc"

static int MoreEventCount() { return ME_COUNT; }

// ---- the house
static int MeMessCount(int low, int high) {   // live mess pieces of these types (the 30 slots SpawnMess fills)
    const unsigned char *slot = Collectables + 4;
    int n = 0;
    for (int i = 0; i < 30; ++i, slot += 0x1C) {
        int type = *(const int *)(slot + 4);
        if (slot[0] && type >= low && type <= high) ++n;
    }
    return n;
}
static int MeWeeds() { return MeMessCount(0x88, 0x8B); }
static int MeTrash() { return MeMessCount(0x84, 0x87); }   // the candy wrappers: the game's trash (The Blowing Trash)

static bool MeCondition(int code) {
    switch (code) {
    case ME_IF_FEW_WEEDS: return MeWeeds() <= 5;
    case ME_IF_MANY_WEEDS: return MeWeeds() > 5;
    case ME_IF_TIDY: return MeWeeds() == 0 && MeTrash() == 0;
    case ME_IF_UNTIDY: return MeWeeds() > 0 || MeTrash() > 0;
    }
    return true;
}

// The effects only More Events have, each through the game's own code (custom_events.inc CeApply calls this):
//   a collectible: the "Oh! A collectible!" e-mail's own call, CCollectableItem 0x414A20(-1, 0, 0, 1);
//   a tray item: A Small Package's own list (items 0x14..0x19, each 1 in 6, here by CeRandom) through its own
//     TrayAddItem 0x4973E0 with the item's use count 0x4968E0 (nothing when the tray is full);
//   a sock picked up: one live sock (0x7E..0x83) taken off as Housekeeping's RemoveAll takes each (0x413B50);
//   a group activity: TV Night's own call (0x48AB50 0x4B, 7, -1, 1) or The Rare Bird's run to the yard (its area
//     0x48A720, then 0x48AB50 0x8E, 0, -1, 0).
typedef void (__thiscall *MeSpawnCollectibleFn)(void *self, int type, int x, int y, int force);
typedef void (__thiscall *MeRemoveOneFn)(void *self, int index);
struct MeArea { int left, top, right, bottom; };
typedef void (__thiscall *MeGroupAreaFn)(void *manager, MeArea area);
typedef void (__thiscall *MeGroupFn)(void *manager, int action, int who, int place, int flag);
static void MeApplyHouse(const CeEffect &x) {
    switch (x.code) {
    case CE_COLLECTIBLE: ((MeSpawnCollectibleFn)0x414A20)(Collectables, -1, 0, 0, 1); return;
    case CE_TRAY_ITEM: {
        int item = 0x14 + (int)CeRandom(6);
        TrayAddItem(ToolTray, item, GetUseCount(Inventory, item));
        return;
    }
    case CE_REMOVE_SOCK: {
        int left = x.a;
        unsigned char *slot = Collectables + 4;
        for (int i = 0; i < 30 && left > 0; ++i, slot += 0x1C) {
            int type = *(int *)(slot + 4);
            if (slot[0] && type >= 0x7E && type <= 0x83) { ((MeRemoveOneFn)0x413B50)(Collectables, i + 2); --left; }
        }
        return;
    }
    case CE_GROUP:
        if (x.a == 1) {
            ((MeGroupFn)0x48AB50)(VillagerManager, 0x4B, 7, -1, 1);
        } else {
            MeArea area = { 0xAE, 0x10D, 0xF0, 0x135 };
            ((MeGroupAreaFn)0x48A720)(VillagerManager, area);
            ((MeGroupFn)0x48AB50)(VillagerManager, 0x8E, 0, -1, 0);
        }
        return;
    case CE_WEATHER: return;   // Virtual Families 1 has no weather (no event of this game uses it)
    }
}

// ---- the names: {family} and the person's he / his / him / himself (capitalised as the draft writes them)
typedef int (__cdecl *MeLastOfFn)(const char *whole, char *out, int cap);
static FARPROC MeCompanion(const wchar_t *dll, const char *name) {
    HMODULE m = GetModuleHandleW(dll);
    return m ? GetProcAddress(m, name) : 0;
}

static const wchar_t *MeFamily(int person, wchar_t *buf, int cap) {
    buf[0] = 0;
    // Family Members Have Last Names (vf1last.dll started: LastGive is set): the person's own last name
    MeLastOfFn lastOf = LastGive ? (MeLastOfFn)MeCompanion(L"vf1last.dll", "VF1Last_LastOf") : 0;
    if (lastOf && person >= 0) {
        char last[64] = "";
        if (lastOf((const char *)(Villager(person) + 0x2A44), last, (int)sizeof last) > 0)
            wcscpy_s(buf, cap, NameW(last, (int)sizeof last));
    }
    unsigned char *gs = (unsigned char *)GameStateGet();
    if (!buf[0] && gs) wcscpy_s(buf, cap, NameW((const char *)(gs + 0x1B12C), 0x1C));   // the family's own name
    if (!buf[0] && person >= 0) wcscpy_s(buf, cap, NameW((const char *)(Villager(person) + 0x2A44), 0x19));
    return buf;
}

static const wchar_t *MeToken(const wchar_t *p, int person, size_t *used, wchar_t *buf, int cap) {
    if (wcsncmp(p, L"{family}", 8) == 0) { *used = 8; return MeFamily(person, buf, cap); }
    bool female = person >= 0 && *(int *)(Villager(person) + 0x2A38) == 1;
    for (const MeWord *w = gMeWords; w->token; ++w) {   // more_events_data.inc: the pronouns the events use
        size_t n = wcslen(w->token);
        if (wcsncmp(p, w->token, n) == 0) { *used = n; return Tr(female ? w->female : w->male); }
    }
    return 0;
}

// ---- who and when
static int MeAge(int i) { return *(int *)(Villager(i) + 0x2A34); }

// In the family and at home: not gone to college or boarding school (+0x13578, as services.inc checks).
static bool MeAtHome(int i) { return VillagerPresent(i) && !Villager(i)[0x13578]; }

static bool MePersonFits(const MeInfo &e, int i) {
    if (!MeAtHome(i)) return false;
    if (gEveryEventOn) return true;                     // Every Random Event Can Happen: no age limits
    int age = MeAge(i);
    return (e.ageLow < 0 || age >= e.ageLow) && (e.ageHigh < 0 || age < e.ageHigh);
}

static bool MeNeedsHold(const MeInfo &e) {
    unsigned char *gs = (unsigned char *)GameStateGet();
    if ((e.needs & (1u << ME_NEED_TV)) && !(gs && gs[0x17C] == 1)) return false;   // TV Night's own CanFire test
    if (gEveryEventOn) return true;   // Every Random Event Can Happen: only the TV (technically impossible without)
    if ((e.needs & (1u << ME_NEED_NIGHT)) && IsDayTime(Night)) return false;
    if (e.needs & (1u << ME_NEED_TWO)) {
        int home = 0;
        for (int i = 0; i < VillagerSlots; ++i) if (MeAtHome(i)) ++home;
        if (home < 2) return false;
    }
    return true;
}

// The Content Filters leave an event out when it touches a ticked filter itself, or when a choice keeps no outcome
// (vf1_custom_events.apply_filters, the same rule as a custom event's).
static bool MeFiltersAllow(const MeInfo &e) {
    if (e.filters & gContentFilters) return false;
    int k = 0;
    for (int c = 0; c < e.page->choiceCount; ++c) {
        bool kept = false;
        for (int o = 0; o < e.page->choices[c].outcomeCount; ++o, ++k)
            if (!(e.outcomeFilters[k] & gContentFilters)) kept = true;
        if (!kept) return false;
    }
    return true;
}

static bool MeListed(int k) { return k >= 0 && k < ME_COUNT && MeFiltersAllow(gMoreEvents[k]); }

// The person (or -1 when the event cannot happen now).
static int MePickPerson(int k) {
    const MeInfo &e = gMoreEvents[k];
    if (!MeListed(k) || !MeNeedsHold(e)) return -1;
    int fits[VillagerSlots], n = 0;
    for (int i = 0; i < VillagerSlots; ++i) if (MePersonFits(e, i)) fits[n++] = i;
    return n ? fits[CeRandom((unsigned)n)] : -1;
}

// An outcome of choice `c`, among those its filters and If: leave (-1: none).
static int MeRollOutcome(const MeInfo &e, int c) {
    int first = 0;
    for (int j = 0; j < c; ++j) first += e.page->choices[j].outcomeCount;
    const CeChoice &ch = e.page->choices[c];
    int total = 0;
    for (int o = 0; o < ch.outcomeCount; ++o)
        if (!(e.outcomeFilters[first + o] & gContentFilters) && MeCondition(e.conditions[first + o]))
            total += ch.outcomes[o].weight;
    if (total <= 0) return -1;
    int roll = (int)CeRandom((unsigned)total);
    for (int o = 0; o < ch.outcomeCount; ++o) {
        if ((e.outcomeFilters[first + o] & gContentFilters) || !MeCondition(e.conditions[first + o])) continue;
        roll -= ch.outcomes[o].weight;
        if (roll < 0) return o;
    }
    return -1;
}

typedef void (__cdecl *MeLogFn)(int email, const char *title, int choice);   // vf1logs.dll's VF1Logs_RandomEvent

// The event, with its person: its page (with the Content Notes line when notes are on), the choice, the outcome, its
// effects and its result, then its Family History record.
// The event's popup (its text, after its Content Notes line when Notes are on, and its choices): the choice picked.
// Its words are translated where they are shown (CeShowPopup: the title, the text and every label, each by its own
// key); a noted text is the translated note and the translated text, put together here.
static int MeAsk(const MeInfo &e, int person) {
    wchar_t *noted = 0;
    if (e.note && GetPrivateProfileIntW(L"ContentFilters", L"Notes", 0, SettingsPath) == 1) {
        const wchar_t *note = Tr(e.note), *text = Tr(e.page->text);
        size_t n = wcslen(note) + wcslen(text) + 3;
        noted = (wchar_t *)malloc(n * sizeof(wchar_t));
        if (noted) swprintf(noted, n, L"%ls\n\n%ls", note, text);
    }
    CePage shown = *e.page;
    if (noted) shown.text = noted;
    int pick = CeShowPopup(e.title, shown.text, person, &shown);
    free(noted);
    return pick < 0 || pick >= e.page->choiceCount ? 0 : pick;
}

// An outcome's result popup (translated in CeShowPopup), when it has one.
static void MeTell(const MeInfo &e, const CeOutcome &out, int person) {
    if (out.result[0]) CeShowPopup(e.title, out.result, person, 0);
}

static void MePlay(int k, int person) {
    const MeInfo &e = gMoreEvents[k];
    LeaveFullscreen windowed;   // its popups are this DLL's own windows
    gCeMore = true;
    int pick = MeAsk(e, person);
    const CeChoice &c = e.page->choices[pick];
    int o = MeRollOutcome(e, pick);
    if (o >= 0) {
        const CeOutcome &out = c.outcomes[o];
        for (int x = 0; x < out.effectCount; ++x) CeApply(out.effects[x], person);
        MeTell(e, out, person);
    }
    gCeMore = false;
    MeLogFn log = LogsEvent ? (MeLogFn)MeCompanion(L"vf1logs.dll", "VF1Logs_RandomEvent") : 0;
    if (log) {
        char title[200];
        if (!WideCharToMultiByte(CP_UTF8, 0, e.title, -1, title, (int)sizeof title, 0, 0)) title[0] = 0;
        log(e.kind == ME_EMAIL, title, c.label[0] ? pick : -1);
    }
}

// ---- the natural events
typedef void (__thiscall *MeProgressFn)(void *achievements, int id, int amount);
// FireEvent / FireEmailEvent's own two achievement counts, for every added event that happens (natural or picked).
static void MeCountEvent() {
    ((MeProgressFn)0x413210)(Achievements, 4, 1);
    ((MeProgressFn)0x413210)(Achievements, 5, 1);
}

// The replacement chance in 100 (InstallMoreEvents reads it): 0 never replaces, 100 always tries.
static unsigned gMeReplacePercent = ME_REPLACE_DEFAULT;

static bool MeReplaceNatural(int kind) {
    if (!gMoreEventsOn) return false;
    if (CeRandom(100) >= gMeReplacePercent) return false;
    int can[ME_COUNT], who[ME_COUNT], n = 0;
    for (int k = 0; k < ME_COUNT; ++k) {
        if (gMoreEvents[k].kind != kind) continue;
        int person = MePickPerson(k);
        if (person >= 0) { can[n] = k; who[n] = person; ++n; }
    }
    if (!n) return false;                       // none can happen now: the game's own event comes
    int pick = (int)CeRandom((unsigned)n);
    MeCountEvent();
    MePlay(can[pick], who[pick]);
    return true;
}

static bool __fastcall MeNaturalPopup(void *events, void *, void *scene) {
    if (MeReplaceNatural(ME_POPUP)) return true;
    return FireEvent(events, scene);
}
static bool __fastcall MeNaturalEmail(void *events, void *, void *scene) {
    if (MeReplaceNatural(ME_EMAIL)) return true;
    return FireEmailEvent(events, scene);
}

// ---- Pick an Event (events.inc)
static void MeLabel(int k, wchar_t *out, int cap) {
    swprintf(out, cap, L"%ls: %ls", gMoreEvents[k].kind == ME_EMAIL ? TR(L"Email Event") : TR(L"Popup Event"),
             Tr(gMoreEvents[k].title));
}

// After the store's windows have closed: the picked one, if it can happen now (else the money back, as the game's).
static void MePlayPicked(int k) {
    int person = MePickPerson(k);
    int cost = PickAnEventCost();
    if (person < 0) {
        wchar_t s[200];
        swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
        Message(GameWindow(), s);
        return;
    }
    MoneyAdjust(Money, (float)-cost, false);
    MeCountEvent();                              // as a picked game event counts, through FireEvent
    MePlay(k, person);
    LogFamilyEvent(LOGS_PICK_EVENT, -1, cost);   // after the event's own record, as for the game's events
}

// ---- install (VF1Fun_Startup, setting MoreEvents)
static void InstallMoreEvents() {
    gMoreEventsOn = SettingOn(L"MoreEvents", false);
    if (!gMoreEventsOn) return;
    // The replacement chance (settings.ini [MoreEvents] ReplacePercent), kept to 0..100.
    int percent = (int)GetPrivateProfileIntW(L"MoreEvents", L"ReplacePercent", ME_REPLACE_DEFAULT, SettingsPath);
    gMeReplacePercent = (unsigned)(percent < 0 ? 0 : percent > 100 ? 100 : percent);
    static const SliderCall popup[] = { { 0x445353, 0xE8, 0x41B360 } };
    static const SliderCall email[] = { { 0x44507D, 0xE8, 0x41B3A0 } };
    SliderRetarget(popup, 1, (void *)&MeNaturalPopup);
    SliderRetarget(email, 1, (void *)&MeNaturalEmail);
}
