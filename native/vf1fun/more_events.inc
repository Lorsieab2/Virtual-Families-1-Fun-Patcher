// ---------------------------------------------------------------- More Events (setting MoreEvents)
// The Virtual Villagers patcher's "More Island Events" for Virtual Families: the owner's 68 new Random Events for
// this game (patcher/vf1_more_events.py, the approved drafts word for word; more_events_data.inc is written from it):
// 65 written events and More Events 2's three mixers, whose text is put together each time (MxPlay, below).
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
// so the Event Frequency slider (sliders.inc) changes these as it changes the game's own.
// Roll the Dice and the game's own Pick an Event entries are never replaced. Pick an Event lists these after the
// game's 71 (events.inc); the Family History log writes each one as a Random Event (vf1logs.dll VF1Logs_RandomEvent).
//
// Every Random Event Can Happen (events.inc, gEveryEventOn: the [Patches] value EveryEventCanHappen) covers these too,
// as the Virtual Families 2 patcher's does: with it on, an event's age limits and needs are skipped (any family
// member at home can be its person; the night and two people at home are not needed), except the needs that are
// technically impossible without them: TV Night's TV (its group activity is watching it). Content Filters, each
// outcome's If:, the replacement chance above and the money an event's choice may take (MeCost) are unchanged.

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
enum { ME_NEED_CHILD = 7, ME_NEED_JOB = 8, ME_NEED_SPOUSE = 9 };   // the person's own: MePersonFits
enum { ME_IF_FEW_WEEDS = 1, ME_IF_MANY_WEEDS, ME_IF_TIDY, ME_IF_UNTIDY };
enum { ME_PICK_BASE = 1000 };       // Pick an Event's list data for More Events' event k: ME_PICK_BASE + k

struct MeWord { const wchar_t *token; const wchar_t *male; const wchar_t *female; };   // a pronoun: his / her

// More Events 2's mixers (the draft's Part B; vf1_more_events.MIXERS): their pools' lines.
struct MxInfo { const wchar_t *title; int kind; };
struct MxLine { const wchar_t *text; int ageLow, ageHigh; unsigned filters; int flags; };
struct MxPlace {
    const wchar_t *name;
    int cost;                       // dollars (the owner's TRIP COST)
    unsigned filters;               // the place's own Content Filters (by the sea, a lake or a pool: F22)
    int activityCount;
    const MxLine *activities;
    MxLine funny;                   // its Who: the trip's person (the line names them)
    const wchar_t *souvenir;
};
#define MX_LEN(a) ((int)(sizeof(a) / sizeof((a)[0])))

#include "more_events_data.inc"

// Pick an Event and the natural roll number the events 0..ME_COUNT-1, then the mixers ME_COUNT..+MX_COUNT-1.
static int MoreEventCount() { return ME_COUNT + MX_COUNT; }
static bool MeIsMixer(int k) { return k >= ME_COUNT && k < ME_COUNT + MX_COUNT; }
static int MeKind(int k) { return MeIsMixer(k) ? gMixers[k - ME_COUNT].kind : gMoreEvents[k].kind; }
static const wchar_t *MeTitle(int k) { return MeIsMixer(k) ? gMixers[k - ME_COUNT].title : gMoreEvents[k].title; }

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

static int FounderSlot();   // family.inc: the current couple
static int SpouseSlot();
static unsigned char *CurrentFamily();   // family.inc: the current generation's Family Tree record

static bool MeSameName(const unsigned char *a, const unsigned char *b) {
    return a[0] && strncmp((const char *)a, (const char *)b, 0x19) == 0;
}

// The child is in the current generation's Family Tree record (children at +0x1B8, 0xD8 apart, up to 6; SPeepRecord
// +0x1A used, +0x28 villager slot) and the person is one of its two parents. An adopted child (AdoptOutsideChild:
// SpawnPeep with no parent names, then AddOffspring) is the couple's only this way.
static bool MeInParentsRecord(int c, int p) {
    if (p != FounderSlot() && p != SpouseSlot()) return false;
    unsigned char *r = CurrentFamily();
    if (!r) return false;
    int children = *(int *)(r + 0x1B4);
    for (int k = 0; k < children && k < 6; ++k) {
        const unsigned char *peep = r + 0x1B8 + k * 0xD8;
        if (peep[0x1A] && *(const int *)(peep + 0x28) == c && MeSameName(peep, Villager(c) + 0x2A44)) return true;
    }
    return false;
}

// A child of the person's own: the Family Tree lists the child under the person (adopted children too), or one of the
// child's two parents' names (bio +0x34, +0x4E) is the person's. A born child's first parent is written as the
// constant "Joey" (the try-for-a-baby step's name): the father is then the one whose head and body the step passed
// (bio +0x68, +0x6C; as vf1logs.dll and vf1skin.dll find him), or the mother's spouse in the current couple.
static bool MeChildOf(int c, int p) {
    const unsigned char *child = Villager(c), *parent = Villager(p);
    const unsigned char *name = parent + 0x2A44;
    if (MeInParentsRecord(c, p)) return true;
    if (MeSameName(child + 0x2A68, name) || MeSameName(child + 0x2A82, name)) return true;
    if (strcmp((const char *)(child + 0x2A68), "Joey") != 0) return false;   // the field is 0x1A, nul-ended
    if (*(const int *)(child + 0x2A9C) == *(const int *)(parent + 0x2A60) &&
        *(const int *)(child + 0x2AA0) == *(const int *)(parent + 0x2A64)) return true;
    int a = FounderSlot(), b = SpouseSlot();
    int other = p == a ? b : p == b ? a : -1;
    return other >= 0 && other != p && MeSameName(child + 0x2A82, Villager(other) + 0x2A44);
}

// A child of the person's own at home, 5 or more (old enough to make a card) and under 19 (a child or teen).
static bool MeHasOwnChild(int p) {
    for (int c = 0; c < VillagerSlots; ++c) {
        if (c == p || !MeAtHome(c)) continue;
        int age = MeAge(c);
        if (age >= 100 && age < 380 && MeChildOf(c, p)) return true;
    }
    return false;
}

// The person is one of the current couple, and both are at home.
static bool MeMarriedAtHome(int i) {
    int a = FounderSlot(), b = SpouseSlot();
    return a >= 0 && b >= 0 && a != b && (i == a || i == b) && MeAtHome(a) && MeAtHome(b);
}

static bool MePersonFits(const MeInfo &e, int i) {
    if (!MeAtHome(i)) return false;
    if (gEveryEventOn) return true;                     // Every Random Event Can Happen: no age limits or own needs
    int age = MeAge(i);
    if (!((e.ageLow < 0 || age >= e.ageLow) && (e.ageHigh < 0 || age < e.ageHigh))) return false;
    // what the event's words take for granted about the person (vf1_more_events.NEEDS 7..9)
    if ((e.needs & (1u << ME_NEED_JOB)) && !HasCareer(i)) return false;
    if ((e.needs & (1u << ME_NEED_CHILD)) && !MeHasOwnChild(i)) return false;
    if ((e.needs & (1u << ME_NEED_SPOUSE)) && !MeMarriedAtHome(i)) return false;
    return true;
}

static int gMeHeld;   // Pick an Event's price, about to be paid: an event or trip is offered only where the rest pays

// The dollars the event's dearest choice or outcome takes (0: none; vf1_more_events.money_needed).
static int MeCost(const MeInfo &e) {
    int cost = 0;
    for (int c = 0; c < e.page->choiceCount; ++c)
        for (int o = 0; o < e.page->choices[c].outcomeCount; ++o) {
            const CeOutcome &out = e.page->choices[c].outcomes[o];
            for (int x = 0; x < out.effectCount; ++x) {
                const CeEffect &f = out.effects[x];
                int least = f.b < f.a ? f.b : f.a;
                if (f.code == CE_MONEY && -least > cost) cost = -least;
            }
        }
    return cost;
}

static bool MeNeedsHold(const MeInfo &e) {
    unsigned char *gs = (unsigned char *)GameStateGet();
    if ((e.needs & (1u << ME_NEED_TV)) && !(gs && gs[0x17C] == 1)) return false;   // TV Night's own CanFire test
    // the family can pay what the event may take (after Pick an Event's price): never skipped, as a trip's price
    int cost = MeCost(e);
    if (cost > 0 && (float)cost > CurrentMoney() - (float)gMeHeld) return false;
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

// A mixer touches no filter itself: its lines that touch a ticked one are left out where they are drawn (MxFits).
static bool MeListed(int k) { return MeIsMixer(k) || (k >= 0 && k < ME_COUNT && MeFiltersAllow(gMoreEvents[k])); }

static int MxPickPerson(int m);

// The person (or -1 when the event cannot happen now).
static int MePickPerson(int k) {
    if (MeIsMixer(k)) return MxPickPerson(k - ME_COUNT);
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

// Its Family History record: its kind, its English title and the choice (-1: an event with no choices).
static void MeLog(int kind, const wchar_t *english, int choice) {
    MeLogFn log = LogsEvent ? (MeLogFn)MeCompanion(L"vf1logs.dll", "VF1Logs_RandomEvent") : 0;
    if (log) {
        char title[200];
        if (!WideCharToMultiByte(CP_UTF8, 0, english, -1, title, (int)sizeof title, 0, 0)) title[0] = 0;
        log(kind == ME_EMAIL, title, choice);
    }
}

static void MxPlay(int m, int person);

static void MePlay(int k, int person) {
    if (MeIsMixer(k)) { MxPlay(k - ME_COUNT, person); return; }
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
    MeLog(e.kind, e.title, c.label[0] ? pick : -1);
}

// ---- More Events 2's mixers (the draft's Part B: The Family Trip, Milestone, Good News From School / Work)
// Each time, the text is put together from its pools (more_events_data.inc gMx*), every draw by CeRandom, only as the
// draft groups the lines: a trip's activities, funny line and souvenir are its own place's; a milestone or a piece of
// news is one whose Who fits the person; a closing is BITTERSWEET 1 time in MX_BITTERSWEET_ONE_IN, else NICE. A line
// that touches a ticked Content Filter is never drawn. Every line is translated as it is put in (Tr), and the names
// ({name}, {family}, the pronouns) are filled as an event's (CeWithName).

// A pool line the ticked Content Filters leave, whose Who fits the person (person -1: any age).
static bool MxFits(const MxLine &l, int person) {
    if (l.filters & gContentFilters) return false;
    if (person < 0) return true;
    if ((l.flags & MX_FLAG_WORK) && !HasCareer(person)) return false;   // work news: only someone with a job
    int age = MeAge(person);
    return (l.ageLow < 0 || age >= l.ageLow) && (l.ageHigh < 0 || age < l.ageHigh);
}

// With Every Random Event Can Happen on, a person no line's Who fits may still have one (its age limits skipped,
// as an event's are: MePersonFits).
static bool MxAnyFits(const MxLine *pool, int n, int person) {
    for (int i = 0; i < n; ++i) if (MxFits(pool[i], person)) return true;
    return person >= 0 && gEveryEventOn && MxAnyFits(pool, n, -1);
}

// A line of the pool for the person, each that fits equally likely (-1: none).
static int MxPick(const MxLine *pool, int n, int person) {
    int fit[32], k = 0;
    for (int i = 0; i < n && k < 32; ++i) if (MxFits(pool[i], person)) fit[k++] = i;
    if (!k && person >= 0 && gEveryEventOn) return MxPick(pool, n, -1);
    return k ? fit[CeRandom((unsigned)k)] : -1;
}

// A closing for the person: BITTERSWEET now and then, NICE most of the time (each pool always has a line for any age).
static const MxLine &MxClosing(const MxLine *nice, int niceCount, const MxLine *bitter, int bitterCount, int person) {
    bool sad = CeRandom(MX_BITTERSWEET_ONE_IN) == 0;
    int k = sad ? MxPick(bitter, bitterCount, person) : MxPick(nice, niceCount, person);
    return sad ? bitter[k < 0 ? 0 : k] : nice[k < 0 ? 0 : k];
}

// A place the trip may offer: the family can pay its price (after Pick an Event's, when picked there), and the
// filters leave the place itself and two of its activities. Every Random Event Can Happen never skips the price.
static bool MxPlaceOpen(int p) {
    const MxPlace &pl = gMxTripPlaces[p];
    if (pl.filters & gContentFilters) return false;
    if ((float)pl.cost > CurrentMoney() - (float)gMeHeld) return false;
    int kept = 0;
    for (int a = 0; a < pl.activityCount; ++a) if (MxFits(pl.activities[a], -1)) ++kept;
    return kept >= MX_TRIP_PICKED;
}

// An open place whose funny line (it names the person) fits the person's age (the owner's age rule; Every Random
// Event Can Happen skips it, as it skips an event's ages).
static bool MxPlaceFor(int p, int person) {
    return MxPlaceOpen(p) && (MxFits(gMxTripPlaces[p].funny, person) || gEveryEventOn);
}

static int MxPickPlace(int person) {
    int open[MX_TRIP_PLACES], n = 0;
    for (int p = 0; p < MX_TRIP_PLACES; ++p) if (MxPlaceFor(p, person)) open[n++] = p;
    return n ? open[CeRandom((unsigned)n)] : -1;
}

// The person (-1: the mixer cannot happen now): for a trip, someone at home a place the family can afford fits; for
// a Milestone or Good News, someone a line fits.
static int MxPickPerson(int m) {
    int fits[VillagerSlots], n = 0;
    for (int i = 0; i < VillagerSlots; ++i) {
        if (!MeAtHome(i)) continue;
        if (m == MX_TRIP) {
            bool any = false;
            for (int p = 0; p < MX_TRIP_PLACES && !any; ++p) any = MxPlaceFor(p, i);
            if (!any) continue;
        }
        if (m == MX_MILESTONE && !MxAnyFits(gMxMsLines, MX_LEN(gMxMsLines), i)) continue;
        if (m == MX_NEWS && !MxAnyFits(gMxNewsLines, MX_LEN(gMxNewsLines), i)) continue;
        fits[n++] = i;
    }
    return n ? fits[CeRandom((unsigned)n)] : -1;
}

// ---- the mixers' texts (each a new string the caller frees; 0 when out of memory)
static wchar_t *MxCopy(const wchar_t *s) {
    size_t n = wcslen(s) + 1;
    wchar_t *out = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (out) memcpy(out, s, n * sizeof(wchar_t));
    return out;
}

static wchar_t *MxCat(wchar_t *s, const wchar_t *add) {   // s (freed) and add, together
    if (!s || !add) { free(s); return 0; }
    size_t a = wcslen(s), b = wcslen(add);
    wchar_t *out = (wchar_t *)malloc((a + b + 1) * sizeof(wchar_t));
    if (out) { memcpy(out, s, a * sizeof(wchar_t)); memcpy(out + a, add, (b + 1) * sizeof(wchar_t)); }
    free(s);
    return out;
}

static wchar_t *MxReplace(const wchar_t *text, const wchar_t *token, const wchar_t *value) {
    size_t t = wcslen(token), v = wcslen(value), n = 0;
    for (const wchar_t *p = wcsstr(text, token); p; p = wcsstr(p + t, token)) ++n;
    size_t room = wcslen(text) + n * v + 1;
    wchar_t *out = (wchar_t *)malloc(room * sizeof(wchar_t));
    if (!out) return 0;
    wchar_t *o = out;
    for (const wchar_t *p = text; *p;) {
        if (wcsncmp(p, token, t) == 0) { memcpy(o, value, v * sizeof(wchar_t)); o += v; p += t; }
        else *o++ = *p++;
    }
    *o = 0;
    return out;
}

// The trip's story: an opening at the place, two of its activities, its funny line, a closing (with its souvenir).
static wchar_t *MxTripStory(int place, int opening, int act1, int act2, const MxLine &closing) {
    const MxPlace &pl = gMxTripPlaces[place];
    wchar_t *s = MxReplace(Tr(gMxTripOpenings[opening].text), L"{DESTINATION}", Tr(pl.name));
    s = MxCat(MxCat(s, L" "), Tr(pl.activities[act1].text));
    s = MxCat(MxCat(s, L" "), Tr(pl.activities[act2].text));
    s = MxCat(MxCat(MxCat(s, L"\n\n"), Tr(pl.funny.text)), L"\n\n");
    wchar_t *end = MxReplace(Tr(closing.text), L"{SOUVENIR}", Tr(pl.souvenir));
    s = MxCat(s, end);
    free(end);
    return s;
}

// The milestone: an opening (the person's name after one that ends without it), the milestone, a reaction, a closing.
static wchar_t *MxMilestoneText(int opening, int line, int reaction, const MxLine &closing) {
    const MxLine &o = gMxMsOpenings[opening];
    wchar_t *s = MxCopy(Tr(o.text));
    if (o.flags & MX_FLAG_NAME) s = MxCat(s, L" {name}");
    s = MxCat(MxCat(MxCat(s, L" "), Tr(gMxMsLines[line].text)), L". ");
    return MxCat(MxCat(MxCat(s, Tr(gMxMsReactions[reaction].text)), L" "), Tr(closing.text));
}

// The Good News e-mail: its subject, the person's news, its signature.
static wchar_t *MxNewsText(int subject, int line, int signature) {
    const wchar_t *subj = Tr(gMxNewsSubjects[subject].text), *news = Tr(gMxNewsLines[line].text),
                  *sign = Tr(gMxNewsSignatures[signature].text);
    // the translated template goes straight to swprintf, so it is listed as a printf format (its '%' escaped)
    size_t n = wcslen(TR(L"Subject: %ls\n\n{name} %ls.\n\n%ls")) + wcslen(subj) + wcslen(news) + wcslen(sign) + 1;
    wchar_t *s = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (s) swprintf(s, n, TR(L"Subject: %ls\n\n{name} %ls.\n\n%ls"), subj, news, sign);
    return s;
}

// A mixer's popup: its title and text with the person's names; its choices when `page` has them (the pick, or -1).
static int MxShow(const wchar_t *title, wchar_t *text, int person, const CePage *page) {
    if (!text) return -1;
    wchar_t *named = CeWithName(Tr(title), person);
    int pick = CeShowPopup(named ? named : title, text, person, page);
    free(named);
    free(text);
    return pick;
}

// The trip's offer: the place, "Go on the Trip ($X)" or "Maybe Next Year" (0: go; anything else: not now).
static int MxTripOffer(int place, int person) {
    const MxPlace &pl = gMxTripPlaces[place];
    const wchar_t *where = Tr(pl.name);
    size_t n = wcslen(TR(L"The family is thinking about a getaway: %ls.")) + wcslen(where) + 1;
    wchar_t *text = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (text) swprintf(text, n, TR(L"The family is thinking about a getaway: %ls."), where);
    wchar_t go[160];
    swprintf(go, 160, TR(L"Go on the Trip ($%d)"), pl.cost);
    CeChoice choices[2] = { { go, 1, 0 }, { (wchar_t *)TR_N(L"Maybe Next Year"), 1, 0 } };
    CePage page = { text, 2, choices };
    return MxShow(gMixers[MX_TRIP].title, text, person, &page);
}

static CeEffect MxEffect(int code, int a, int b, int target) {
    CeEffect x = { code, a, b, target };
    return x;
}

// The Family Trip: the offer, then (when the family goes) the price, the story, happiness and tiredness for all.
static int MxTrip(int person) {
    int place = MxPickPlace(person);
    if (place < 0) return -1;
    if (MxTripOffer(place, person) != 0) {
        CeShowPopup(gMixers[MX_TRIP].title, TR_N(L"(no effect)"), person, 0);   // Maybe Next Year
        return 1;
    }
    const MxPlace &pl = gMxTripPlaces[place];
    CeApply(MxEffect(CE_MONEY, -pl.cost, -pl.cost, CE_TARGET_PERSON), person);
    int acts[8], n = 0;
    for (int a = 0; a < pl.activityCount && n < 8; ++a) if (MxFits(pl.activities[a], -1)) acts[n++] = a;
    int first = (int)CeRandom((unsigned)n);
    int second = (first + 1 + (int)CeRandom((unsigned)(n - 1))) % n;   // another one (MxPlaceOpen: n >= 2)
    int title = MxPick(gMxTripTitles, MX_LEN(gMxTripTitles), -1);
    int opening = MxPick(gMxTripOpenings, MX_LEN(gMxTripOpenings), person);
    const MxLine &closing = MxClosing(gMxTripNice, MX_LEN(gMxTripNice), gMxTripBitter, MX_LEN(gMxTripBitter), person);
    MxShow(gMxTripTitles[title < 0 ? 0 : title].text,
           MxTripStory(place, opening < 0 ? 0 : opening, acts[first], acts[second], closing), person, 0);
    CeApply(MxEffect(CE_HAPPINESS, MX_TRIP_HAPPINESS, 0, CE_TARGET_EVERYONE), person);
    CeApply(MxEffect(CE_ENERGY, MX_TRIP_ENERGY, 0, CE_TARGET_EVERYONE), person);
    return 0;
}

// Milestone: a milestone that fits the person; happiness for the person and for everyone.
static bool MxMilestone(int person) {
    int line = MxPick(gMxMsLines, MX_LEN(gMxMsLines), person);
    if (line < 0) return false;
    int opening = MxPick(gMxMsOpenings, MX_LEN(gMxMsOpenings), -1);
    int reaction = MxPick(gMxMsReactions, MX_LEN(gMxMsReactions), -1);
    const MxLine &closing = MxClosing(gMxMsNice, MX_LEN(gMxMsNice), gMxMsBitter, MX_LEN(gMxMsBitter), person);
    MxShow(gMixers[MX_MILESTONE].title,
           MxMilestoneText(opening < 0 ? 0 : opening, line, reaction < 0 ? 0 : reaction, closing), person, 0);
    CeApply(MxEffect(CE_HAPPINESS, MX_MILESTONE_PERSON, 0, CE_TARGET_PERSON), person);
    CeApply(MxEffect(CE_HAPPINESS, MX_MILESTONE_EVERYONE, 0, CE_TARGET_EVERYONE), person);
    return true;
}

// A signature of the news' own kind: the school's for school news, the office's for work news.
static int MxPickSignature(int work) {
    int fit[8], k = 0;
    for (int i = 0; i < MX_LEN(gMxNewsSignatures) && k < 8; ++i)
        if ((gMxNewsSignatures[i].flags & MX_FLAG_WORK) == work && MxFits(gMxNewsSignatures[i], -1)) fit[k++] = i;
    return k ? fit[CeRandom((unsigned)k)] : 0;
}

// Good News From School / Work: school news for a child or teen, work news for an adult. "got a raise" also promotes
// the person 1 time in MX_PROMOTE_ONE_IN (only someone with a career: CeApply's CE_PROMOTE).
static bool MxNews(int person) {
    int line = MxPick(gMxNewsLines, MX_LEN(gMxNewsLines), person);
    if (line < 0) return false;
    const MxLine &news = gMxNewsLines[line];
    int subject = MxPick(gMxNewsSubjects, MX_LEN(gMxNewsSubjects), -1);
    MxShow(gMixers[MX_NEWS].title,
           MxNewsText(subject < 0 ? 0 : subject, line, MxPickSignature(news.flags & MX_FLAG_WORK)), person, 0);
    if (news.flags & MX_FLAG_WORK) {
        CeApply(MxEffect(CE_HAPPINESS, MX_WORK_HAPPINESS, 0, CE_TARGET_PERSON), person);
        CeApply(MxEffect(CE_MONEY, MX_WORK_MONEY_LOW, MX_WORK_MONEY_HIGH, CE_TARGET_PERSON), person);
        if ((news.flags & MX_FLAG_RAISE) && CeRandom(MX_PROMOTE_ONE_IN) == 0)
            CeApply(MxEffect(CE_PROMOTE, 0, 0, CE_TARGET_PERSON), person);
    } else {
        CeApply(MxEffect(CE_HAPPINESS, MX_SCHOOL_HAPPINESS, 0, CE_TARGET_PERSON), person);
    }
    return true;
}

static void MxPlay(int m, int person) {
    LeaveFullscreen windowed;   // its popups are this DLL's own windows
    gCeMore = true;
    int choice = -1;            // the Family History record's choice: the trip's (0 go, 1 not now)
    bool shown;
    if (m == MX_TRIP) { choice = MxTrip(person); shown = choice >= 0; }
    else if (m == MX_MILESTONE) shown = MxMilestone(person);
    else shown = MxNews(person);
    gCeMore = false;
    if (shown) MeLog(gMixers[m].kind, gMixers[m].title, choice);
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
    int can[ME_COUNT + MX_COUNT], who[ME_COUNT + MX_COUNT], n = 0;
    for (int k = 0; k < MoreEventCount(); ++k) {   // the events and the mixers: each one of its kind equally likely
        if (MeKind(k) != kind) continue;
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
    swprintf(out, cap, L"%ls: %ls", MeKind(k) == ME_EMAIL ? TR(L"Email Event") : TR(L"Popup Event"), Tr(MeTitle(k)));
}

// After the store's windows have closed: the picked one, if it can happen now (else the money back, as the game's).
static void MePlayPicked(int k) {
    int cost = PickAnEventCost();
    gMeHeld = cost;                              // a trip only to a place the family can pay for after this price
    int person = MePickPerson(k);
    gMeHeld = 0;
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
