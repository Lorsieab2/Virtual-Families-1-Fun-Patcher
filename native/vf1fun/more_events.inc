// ---------------------------------------------------------------- More Events (setting MoreEvents)
// The Virtual Villagers patcher's "More Island Events" for Virtual Families: the owner's 68 new Random Events for
// this game (patcher/vf1_more_events.py, the approved drafts word for word; more_events_data.inc is written from it):
// 65 written events and More Events 2's three mixers, whose text is put together each time (MxPlay, below), and the
// packs' 28 written events, only with Family Event Packs (MePackAllowed, below).
// They are Custom Events' events (custom_events.inc): the same structures, outcomes, effects, Content Filters and
// Content Notes, and this DLL's own random numbers (CeRandom). They show in the GAME'S OWN Random Event popup, in its
// own fonts and art (ingame_popup.inc; an Email Event in the game's e-mail look): their text scrolls, nothing is ever
// cut. An Email Event comes only when a family member is dropped on the computer: a natural one replaces the game's
// own e-mail there, a picked one waits on the computer until then (event_mail.inc).
//
// WHEN THEY COME (the owner's rule, Q2 of the draft; the Virtual Villagers patcher's story_collection.inc): the two
// places the game delivers a natural Random Event call this DLL instead of the game's own fire --
//   0x445353 `call FireEvent 0x41B360`      (the island-event check's Popup Event, UpdateScene)
//   0x44507D `call FireEmailEvent 0x41B3A0` (the queued event e-mail being opened; event_mail.inc's call, which
//                                             opens a waiting picked e-mail first)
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
// technically impossible without them: TV Night's TV (its group activity is watching it), and who the event is about:
// "single", "a same-sex spouse at home" and, for an event that names the spouse ({spouse}), "a spouse at home" (a
// couple's event never happens to someone it is not true of; MeKeepsPersonNeeds). Content Filters, each outcome's If:,
// the replacement chance above and the money an event's choice may take (MeCostNow) are unchanged.
//
// Family Event Packs (setting FamilyEventPacks; the owner, Q62 of 2026-12-14: "the packs get their own row like VV's:
// off by default, and Owner's Defaults and Select All tick it", the Virtual Villagers patcher's Isola Grand Event
// Collection row): the packs' events (MeInfo.pack) are left out of MeListed without it, as a ticked Content Filter
// leaves an event out, so the natural draw, Pick an Event's list and a waiting picked e-mail never have them.

struct MeInfo {
    const wchar_t *title;
    int kind;                       // 1 Email Event, 2 Popup Event
    int ageLow, ageHigh;            // the person's age, [low, high) in the game's age units (-1: no bound)
    unsigned needs;                 // bit k: need k (ME_NEED_*)
    unsigned filters;               // the event's own Content Filters (bit k = F(k+1))
    unsigned outcomeFilters[8];     // each outcome's filters, in choice order
    int conditions[8];              // each outcome's If: (ME_IF_*), in choice order
    const wchar_t *note;            // its Content Notes line, or 0
    int chosen;                     // {chosen}'s list (vf1_more_events.CHOSEN, ME_CHOSEN_*): 0 none
    CePage *page;
    int pack;                       // 1: a pack event (vf1_more_events.PACKS), only with Family Event Packs
    unsigned kept;                  // bit k: outcome k (choice order) whose words fix its money (keeps_its_amount)
};
enum { ME_EMAIL = 1, ME_POPUP = 2 };
enum { ME_NEED_TV = 1, ME_NEED_NIGHT = 2, ME_NEED_TWO = 3 };   // 4..6 are Virtual Families 2's weather: none here
enum { ME_NEED_CHILD = 7, ME_NEED_JOB = 8, ME_NEED_SPOUSE = 9 };   // the person's own: MePersonFits
enum { ME_NEED_SINGLE = 10, ME_NEED_SAME_SEX_SPOUSE = 11 };          // who it is about: never skipped
enum { ME_IF_FEW_WEEDS = 1, ME_IF_MANY_WEEDS, ME_IF_TIDY, ME_IF_UNTIDY, ME_IF_PRESENTATION, ME_IF_HAIR };
static_assert(ME_IF_PRESENTATION == CE_IF_PRESENTATION);   // a player's If: and More Events' are one list
enum { ME_PICK_BASE = 1000 };       // Pick an Event's list data for More Events' event k: ME_PICK_BASE + k

struct MeWord { const wchar_t *token; const wchar_t *male; const wchar_t *female; };   // a pronoun: his / her

// More Events 2's mixers (the draft's Part B; vf1_more_events.MIXERS): their pools' lines.
struct MxInfo { const wchar_t *title; int kind; };
// A line's tags (vf1_more_events.MX_TAGS): on a place, a milestone or a piece of news, what it is; on any other line,
// what it needs (MxSuits).
struct MxLine { const wchar_t *text; int ageLow, ageHigh; unsigned filters; int flags; unsigned tags; };
struct MxPlace {
    const wchar_t *name;
    int cost;                       // dollars (the owner's TRIP COST)
    unsigned filters;               // the place's own Content Filters (by the sea, a lake or a pool: F22)
    int activityCount;
    const MxLine *activities;
    MxLine funny;                   // its Who: the trip's person (the line names them)
    const wchar_t *souvenir;
    unsigned tags;                  // what the place is (a day out, by the sea...): the trip's lines must suit it
};
#define MX_LEN(a) ((int)(sizeof(a) / sizeof((a)[0])))

#include "more_events_data.inc"
#include "../vf1last/vf1last_pool.h"   // Last Names' own list: {chosen}'s last name for someone the family does not know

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

static bool MeCondition(int code, int person) {
    switch (code) {
    case ME_IF_FEW_WEEDS: return MeWeeds() <= 5;
    case ME_IF_MANY_WEEDS: return MeWeeds() > 5;
    case ME_IF_TIDY: return MeWeeds() == 0 && MeTrash() == 0;
    case ME_IF_UNTIDY: return MeWeeds() > 0 || MeTrash() > 0;
    case ME_IF_PRESENTATION: return CePresentationReady(person);   // custom_events.inc: it can be made for them now
    case ME_IF_HAIR: return CeHairReady(person);                   // custom_events.inc: another hairstyle can be given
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

// The person's own last name with Family Members Have Last Names (vf1last.dll started: LastGive is set), "" without.
static const wchar_t *MeOwnLastName(int person, wchar_t *buf, int cap) {
    buf[0] = 0;
    MeLastOfFn lastOf = LastGive ? (MeLastOfFn)MeCompanion(L"vf1last.dll", "VF1Last_LastOf") : 0;
    if (lastOf && person >= 0) {
        char last[64] = "";
        if (lastOf((const char *)(Villager(person) + 0x2A44), last, (int)sizeof last) > 0)
            wcsncpy_s(buf, cap, NameW(last, (int)sizeof last), _TRUNCATE);
    }
    return buf;
}

// {family}: the person's own last name (Last Names), else the save's family name, else the person's name. The save's
// family name is the one the family was started with, so it may not be the person's (someone who married in, as
// P64's): the same as before the packs (the FP review of {chosen}, finding 5: documented, not changed).
static const wchar_t *MeFamily(int person, wchar_t *buf, int cap) {
    MeOwnLastName(person, buf, cap);
    unsigned char *gs = (unsigned char *)GameStateGet();
    if (!buf[0] && gs) wcscpy_s(buf, cap, NameW((const char *)(gs + 0x1B12C), 0x1C));   // the family's own name
    if (!buf[0] && person >= 0) wcscpy_s(buf, cap, NameW((const char *)(Villager(person) + 0x2A44), 0x19));
    return buf;
}

static const wchar_t *MeSpouseName(int person);

// {chosen}: the new name the event shows (MeDrawChosen, below), drawn once as it starts; empty between events. With
// Last Names on it has a last name after it (VF1Last_LastOf's 64 bytes at most, its NUL counted).
enum { ME_LAST_ROOM = 64 };
static wchar_t gMeChosen[ME_CHOSEN_ROOM + 1 + ME_LAST_ROOM];

static const wchar_t *MeToken(const wchar_t *p, int person, size_t *used, wchar_t *buf, int cap) {
    if (wcsncmp(p, L"{family}", 8) == 0) { *used = 8; return MeFamily(person, buf, cap); }
    if (wcsncmp(p, L"{spouse}", 8) == 0) { *used = 8; return MeSpouseName(person); }
    if (wcsncmp(p, L"{chosen}", 8) == 0) { *used = 8; return gMeChosen[0] ? gMeChosen : TR(L"someone"); }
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
static unsigned char *FamilyRecord(int g);   // family.inc: generation g's record
static int RecordSlot(unsigned char *peep);
static int FamilyGenerations();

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
// Last, the Family History log (vf1logs.dll): a Birth record of the child, or Spawn Child's Arrived record, naming the
// person as a parent (a child whose own fields no longer say it, after a Next Generation or a remarriage).
static bool MeLogSaysParent(int c, int p) {
    typedef int (__cdecl *ParentFn)(int child, int parent);
    ParentFn said = LogsEvent ? (ParentFn)MeCompanion(L"vf1logs.dll", "VF1Logs_IsParentOf") : 0;
    return said && said(c, p) == 1;
}

static bool MeChildOf(int c, int p) {
    const unsigned char *child = Villager(c), *parent = Villager(p);
    const unsigned char *name = parent + 0x2A44;
    if (MeInParentsRecord(c, p)) return true;
    if (MeSameName(child + 0x2A68, name) || MeSameName(child + 0x2A82, name)) return true;
    if (strcmp((const char *)(child + 0x2A68), "Joey") != 0) return MeLogSaysParent(c, p);   // the field is 0x1A
    if (*(const int *)(child + 0x2A9C) == *(const int *)(parent + 0x2A60) &&
        *(const int *)(child + 0x2AA0) == *(const int *)(parent + 0x2A64)) return true;
    int a = FounderSlot(), b = SpouseSlot();
    int other = p == a ? b : p == b ? a : -1;
    if (other >= 0 && other != p && MeSameName(child + 0x2A82, Villager(other) + 0x2A44)) return true;
    return MeLogSaysParent(c, p);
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

// One of a generation record's two parents (+4 or +0xDC) who is still that family member: a slot RecordSlot keeps
// whose name is the record's (a slot freed by a death may hold someone else by now); else -1.
static int MeRecordedParent(unsigned char *r, int off) {
    unsigned char *peep = r + off;
    int slot = RecordSlot(peep);
    return slot >= 0 && MeSameName(peep, Villager(slot) + 0x2A44) ? slot : -1;
}

// The person's current spouse, a family member now (at home or not), or -1: the other of a generation's couple when
// both are still family members, the current couple first, then each earlier generation's (the grandparents who live
// on with the family after a Next Generation). Every record's slot is checked with its name (MeRecordedParent): a slot
// freed by a death may hold someone else by now. Same-sex couples too: SameGenderWedding (family.inc) records them
// through the game's own UpdateParents.
static int MeSpouseOf(int i) {
    if (i < 0) return -1;
    for (int g = FamilyGenerations(); g >= 1; --g) {
        unsigned char *r = g == FamilyGenerations() ? CurrentFamily() : FamilyRecord(g);
        if (!r) continue;
        int p = MeRecordedParent(r, 4), q = MeRecordedParent(r, 0xDC);
        if (p >= 0 && q >= 0 && p != q && (i == p || i == q)) return i == p ? q : p;
    }
    return -1;
}

// The person's spouse at home, or -1: the person and their current spouse (MeSpouseOf: any generation) both at home.
// One rule for "a spouse at home", "a same-sex spouse at home" and {spouse}, in both games (VV keeps no marriage, so
// it has no such need: the main PC's ruling, anyone with a living spouse at home, any generation).
static int MeSpouseAtHome(int i) {
    int s = MeSpouseOf(i);
    return s >= 0 && MeAtHome(i) && MeAtHome(s) ? s : -1;
}

// "single": an adult (19 or more) with no current spouse. Never someone married, so a crush is never an affair.
static bool MeSingle(int i) { return MeAge(i) >= 380 && MeSpouseOf(i) < 0; }

// "a same-sex spouse at home": the spouse is at home and both RECORDED sex fields (+0x2A38) are the same; the sex the
// pronouns follow, never the gender presentation (vf1gender.dll's look).
static bool MeSameSexSpouseAtHome(int i) {
    int s = MeSpouseAtHome(i);
    return s >= 0 && *(int *)(Villager(i) + 0x2A38) == *(int *)(Villager(s) + 0x2A38);
}

// {spouse}: the person's spouse at home (MeSpouseAtHome) by the whole name (the Names file's, as {name}: NameW), or
// "someone" with none.
static const wchar_t *MeSpouseName(int person) {
    int s = MeSpouseAtHome(person);
    return s >= 0 ? NameW((const char *)(Villager(s) + 0x2A44), 0x19) : TR(L"someone");
}

// The event names the person's spouse: {spouse} in its text, a choice or a result, or its new name is of the spouse's
// sex (the spouse chooses it: Chosen: the spouse's sex).
enum { ME_CHOSEN_SAME = 1, ME_CHOSEN_OTHER, ME_CHOSEN_SPOUSE, ME_CHOSEN_EITHER };
static bool MeUsesSpouse(const MeInfo &e) {
    if (e.chosen == ME_CHOSEN_SPOUSE) return true;
    const CePage *pg = e.page;
    if (!pg) return false;
    if (pg->text && wcsstr(pg->text, L"{spouse}")) return true;
    for (int c = 0; c < pg->choiceCount; ++c) {
        if (pg->choices[c].label && wcsstr(pg->choices[c].label, L"{spouse}")) return true;
        for (int o = 0; o < pg->choices[c].outcomeCount; ++o) {
            const wchar_t *result = pg->choices[c].outcomes[o].result;
            if (result && wcsstr(result, L"{spouse}")) return true;
        }
    }
    return false;
}

// ---- {chosen}: the new name a name event shows (plan step 8; the owner's answer to Q2, 2026-12-14: "Show a name,
// like VV"). The Virtual Villagers patcher's new-name role (VVFP repository docs/event-collection/
// cie-v6-binary.md 28; native/vvfp_story_upgrades/story_graph.inc cg_new_name, cg_stranger_name, cg_name_taken): the
// sex of the list first, then a first name no family member has, ignoring case, else any of the list. Drawn once
// when the event starts (MePlay), so every line of it shows the same name; nobody is renamed. The name is text only:
// it is kept in gMeChosen alone, never in the save, the Names file or any other file (the Family History record has
// it only where the event's own words do).

// The game's own first names of one sex: the comma lists its new-person routine names from (SetRandomName 0x4896F0:
// the male at 0x4D6FC8, the female at 0x4D73C8), read where the game keeps them when they are letters and commas
// ending in one, else the same lists built in (more_events_data.inc kMeNames), as VV's cg_names_list.
// Read inside __try, as VV copies its lists (story_graph.inc 3316-3325): a fault gives the built-in lists.
static const char *MeNamesList(int female) {
    const char *list = (const char *)(size_t)(female ? 0x4D73C8 : 0x4D6FC8);
    bool ok = false;
    __try {
        int n = 0;
        bool letters = true;
        for (; n < 2048 && list[n]; ++n) {
            char c = list[n];
            if (!(c == ',' || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'))) { letters = false; break; }
        }
        ok = letters && n > 0 && n < 2048 && list[0] != ',' && list[n - 1] == ',';
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        ok = false;
    }
    return ok ? list : kMeNames[female ? 1 : 0];
}

static wchar_t MeFold(wchar_t c) { return c >= L'a' && c <= L'z' ? (wchar_t)(c - L'a' + L'A') : c; }

// Whether `name` (n letters) is a family member's first name: the word before any space of the whole name the Names
// file keeps (NameW), ignoring case. Every family member, at home or away (VV: every living villager).
static bool MeNameTaken(const char *name, int n) {
    for (int i = 0; i < VillagerSlots; ++i) {
        if (!VillagerPresent(i)) continue;
        const wchar_t *whole = NameW((const char *)(Villager(i) + 0x2A44), 0x19);
        if (!whole) continue;
        int k = 0;
        while (k < n && whole[k] && whole[k] != L' ' && MeFold(whole[k]) == MeFold((wchar_t)(unsigned char)name[k])) ++k;
        if (k == n && (!whole[k] || whole[k] == L' ')) return true;
    }
    return false;
}

// One name of the comma list into gMeChosen, each equally likely (CeRandom): first among those no family member has,
// else among them all (VV's two passes). A name longer than ME_CHOSEN_ROOM is never taken, where VV cuts one to 31
// letters (cg_stranger_name 3407): the game's own lists have none (Capadocia, 9, is the longest), so only a changed
// exe's list could (the FP review of {chosen}, VF1 finding 3: documented, not changed).
static void MeChosenFrom(const char *list) {
    gMeChosen[0] = 0;
    for (int pass = 0; pass < 2; ++pass) {
        int count = 0;
        for (const char *s = list; *s;) {
            const char *e = s;
            while (*e && *e != ',') ++e;
            int n = (int)(e - s);
            if (n > 0 && n <= ME_CHOSEN_ROOM && (pass == 1 || !MeNameTaken(s, n))) ++count;
            s = *e ? e + 1 : e;
        }
        if (!count) continue;
        int pick = (int)CeRandom((unsigned)count), k = 0;
        for (const char *s = list; *s;) {
            const char *e = s;
            while (*e && *e != ',') ++e;
            int n = (int)(e - s);
            if (n > 0 && n <= ME_CHOSEN_ROOM && (pass == 1 || !MeNameTaken(s, n)) && k++ == pick) {
                for (int j = 0; j < n; ++j) gMeChosen[j] = (wchar_t)(unsigned char)s[j];
                gMeChosen[n] = 0;
                return;
            }
            s = *e ? e + 1 : e;
        }
    }
}

static bool MeFemale(int i) { return i >= 0 && *(int *)(Villager(i) + 0x2A38) == 1; }   // the recorded sex

// One of Last Names' own list (vf1last_pool.h), each equally likely: VV's "random" last name.
static void MePoolLastName(wchar_t *buf, int cap) {
    buf[0] = 0;
    const char *pick = VF1LastPool[CeRandom(VF1_LAST_POOL_COUNT)];
    int n = 0;
    for (; pick[n] && n < cap - 1; ++n) buf[n] = (wchar_t)(unsigned char)pick[n];
    buf[n] = 0;
}

// The event's new name for `person` (-1: no one is cast yet, Pick an Event's description): from the list of the sex
// its Chosen: line says (the person's, the other one, the spouse's, or either by a coin), recorded sexes (+0x2A38),
// as the pronouns follow. VV's cg_new_name reads cg.female, which a presentation role flips (story_graph.inc 3543,
// cg_word_female 2333); here the recorded sex, as VF1's pronouns (MeToken) follow it (the FP review of {chosen}, VF1
// finding 1: documented, not changed). A sex it cannot know (nobody cast, no spouse at home) is male, as VV's
// female_of starts at 0: same sex a man's name, other sex a woman's (the FP review, finding 2 as VF2's).
// With Family Members Have Last Names on (LastGive), a last name after it as VV's cg_new_name modes give one
// (story_graph.inc 3550-3590; anrel09, anrel10 and anrel19 use "same"): the person's own for same or other sex, the
// spouse's own for the spouse's sex, one of Last Names' list for either sex (someone the family does not know). Off:
// the first name only. Text only: never written to the save, the Names file or any other file.
static void MeDrawChosen(const MeInfo &e, int person) {
    gMeChosen[0] = 0;
    if (!e.chosen) return;
    const int whose = e.chosen == ME_CHOSEN_SPOUSE ? (person >= 0 ? MeSpouseAtHome(person) : -1) : person;
    const int sex = whose >= 0 && MeFemale(whose) ? 1 : 0;
    const int female = e.chosen == ME_CHOSEN_OTHER ? 1 - sex : e.chosen == ME_CHOSEN_EITHER ? (int)CeRandom(2) : sex;
    MeChosenFrom(MeNamesList(female));
    if (!gMeChosen[0] || !LastGive) return;
    wchar_t last[ME_LAST_ROOM];
    last[0] = 0;
    if (e.chosen == ME_CHOSEN_EITHER) MePoolLastName(last, ME_LAST_ROOM);
    else if (whose >= 0) MeOwnLastName(whose, last, ME_LAST_ROOM);
    if (!last[0]) return;
    wcscat_s(gMeChosen, L" ");
    wcscat_s(gMeChosen, last);
}

// The person needs that are never skipped (Every Random Event Can Happen, Pick an Event's override): "single", "a
// same-sex spouse at home", and "a spouse at home" when the event names the spouse.
static bool MeKeepsPersonNeeds(const MeInfo &e) {
    return (e.needs & ((1u << ME_NEED_SINGLE) | (1u << ME_NEED_SAME_SEX_SPOUSE))) ||
           ((e.needs & (1u << ME_NEED_SPOUSE)) && MeUsesSpouse(e));
}

// Pick an Event's override (events.inc) for the pick being looked at or played: the same relaxing as Every Random
// Event Can Happen (no age limits or own needs, no night or two people), never the TV or the money.
static bool gMeForce;
static bool MeRelaxed() { return gEveryEventOn || gMeForce; }

static bool MePersonFits(const MeInfo &e, int i) {
    if (!MeAtHome(i)) return false;
    // who the event is about, never skipped (MeKeepsPersonNeeds): a couple's event only for the couple
    if ((e.needs & (1u << ME_NEED_SINGLE)) && !MeSingle(i)) return false;
    if ((e.needs & (1u << ME_NEED_SAME_SEX_SPOUSE)) && !MeSameSexSpouseAtHome(i)) return false;
    if ((e.needs & (1u << ME_NEED_SPOUSE)) && MeUsesSpouse(e) && MeSpouseAtHome(i) < 0) return false;
    if (MeRelaxed()) return true;                       // Every Random Event Can Happen: no age limits or own needs
    int age = MeAge(i);
    if (!((e.ageLow < 0 || age >= e.ageLow) && (e.ageHigh < 0 || age < e.ageHigh))) return false;
    // what the event's words take for granted about the person (vf1_more_events.NEEDS 7..9)
    if ((e.needs & (1u << ME_NEED_JOB)) && !HasCareer(i)) return false;
    if ((e.needs & (1u << ME_NEED_CHILD)) && !MeHasOwnChild(i)) return false;
    if ((e.needs & (1u << ME_NEED_SPOUSE)) && MeSpouseAtHome(i) < 0) return false;
    return true;
}

static int gMeHeld;   // Pick an Event's price, about to be paid: an event or trip is offered only where the rest pays

// The words fix the money of outcome `out` (MeInfo.kept; vf1_more_events.keeps_its_amount): its button names its price
// ("Buy Ice Cream for Everyone ($15)") or the event's words name a small amount ("a coin under the pillow"), so Random
// Events Scale With Money leaves it as they say (money_events.inc).
static bool MeKeepsItsAmount(const MeInfo &e, const CeOutcome &out) {
    int k = 0;
    for (int c = 0; c < e.page->choiceCount; ++c) {
        const CeChoice &ch = e.page->choices[c];
        if (&out >= ch.outcomes && &out < ch.outcomes + ch.outcomeCount) {
            k += (int)(&out - ch.outcomes);
            return k < 32 && ((e.kept >> k) & 1u) != 0;
        }
        k += ch.outcomeCount;
    }
    return false;
}

// What it may take now: the dollars the event's dearest choice or outcome takes (0: none; unscaled, it is
// vf1_more_events.money_needed). With Random Events Scale With Money, that loss as it would be scaled (money_events.inc)
// from the money left once Pick an Event's price (gMeHeld) is paid, as it will be when the event plays; an amount its
// words fix stays what they say (MeKeepsItsAmount).
static int MeCostNow(const MeInfo &e) {
    int cost = 0;
    for (int c = 0; c < e.page->choiceCount; ++c)
        for (int o = 0; o < e.page->choices[c].outcomeCount; ++o) {
            const CeOutcome &out = e.page->choices[c].outcomes[o];
            bool named = MeKeepsItsAmount(e, out);
            for (int x = 0; x < out.effectCount; ++x) {
                const CeEffect &f = out.effects[x];
                int least = f.b < f.a ? f.b : f.a;
                if (f.code != CE_MONEY || least >= 0) continue;
                int take = named ? -least : -MsMoreHeld(least, gMeHeld);
                if (take > cost) cost = take;
            }
        }
    return cost;
}

static bool MeNeedsHold(const MeInfo &e) {
    unsigned char *gs = (unsigned char *)GameStateGet();
    if ((e.needs & (1u << ME_NEED_TV)) && !(gs && gs[0x17C] == 1)) return false;   // TV Night's own CanFire test
    // the family can pay what the event may take (after Pick an Event's price): never skipped, as a trip's price
    int cost = MeCostNow(e);
    if (cost > 0 && (float)cost > CurrentMoney() - (float)gMeHeld) return false;
    if (MeRelaxed()) return true;     // Every Random Event Can Happen: only the TV (technically impossible without)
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

// Family Event Packs (InstallMoreEvents reads it): a pack event only with it.
static bool gMePacksOn;
static bool MePackAllowed(const MeInfo &e) { return !e.pack || gMePacksOn; }

// A mixer touches no filter itself: its lines that touch a ticked one are left out where they are drawn (MxFits).
static bool MeListed(int k) {
    return MeIsMixer(k) || (k >= 0 && k < ME_COUNT && MePackAllowed(gMoreEvents[k]) && MeFiltersAllow(gMoreEvents[k]));
}


static int MxFitList(int m, int *fits);

// Everyone event k may happen to now, into `fits` (VillagerSlots); how many (no random draw: Pick an Event's list
// asks it, MePickPerson draws from it).
static int MeFitList(int k, int *fits) {
    if (MeIsMixer(k)) return MxFitList(k - ME_COUNT, fits);
    const MeInfo &e = gMoreEvents[k];
    if (!MeListed(k) || !MeNeedsHold(e)) return 0;
    int n = 0;
    for (int i = 0; i < VillagerSlots; ++i) if (MePersonFits(e, i)) fits[n++] = i;
    return n;
}

// The person (or -1 when the event cannot happen now).
static int MePickPerson(int k) {
    int fits[VillagerSlots];
    int n = MeFitList(k, fits);
    return n ? fits[CeRandom((unsigned)n)] : -1;
}

// An outcome of choice `c`, among those its filters and If: (for `person`) leave (-1: none).
static int MeRollOutcome(const MeInfo &e, int c, int person) {
    int first = 0;
    for (int j = 0; j < c; ++j) first += e.page->choices[j].outcomeCount;
    const CeChoice &ch = e.page->choices[c];
    int total = 0;
    for (int o = 0; o < ch.outcomeCount; ++o)
        if (!(e.outcomeFilters[first + o] & gContentFilters) && MeCondition(e.conditions[first + o], person))
            total += ch.outcomes[o].weight;
    if (total <= 0) return -1;
    int roll = (int)CeRandom((unsigned)total);
    for (int o = 0; o < ch.outcomeCount; ++o) {
        if ((e.outcomeFilters[first + o] & gContentFilters) || !MeCondition(e.conditions[first + o], person)) continue;
        roll -= ch.outcomes[o].weight;
        if (roll < 0) return o;
    }
    return -1;
}

typedef void (__cdecl *MeLogFn)(int email, const char *title, int choice);   // vf1logs.dll's VF1Logs_RandomEvent

// The event's page as shown (its text, after its Content Notes line when Notes are on, and its choices). Its words
// are translated where they are composed (CeCompose: the title, the note, the text and every label, each by its own
// key).
static void MeAsk(const MeInfo &e, int person, CePopup &p) {
    bool notes = e.note && GetPrivateProfileIntW(L"ContentFilters", L"Notes", 0, SettingsPath) == 1;
    CeCompose(p, e.title, notes ? e.note : 0, e.page->text, person, e.page);
}

// An outcome's result page (CeResultText: its Result text, translated, then a line for each effect, or "(no
// effect)"; every More Events outcome ends the event). With `apply` its effects are made, each as its line says; an
// amount its words fix is made as they say (MeKeepsItsAmount), never scaled.
static bool MeTell(const MeInfo &e, const CeOutcome &out, int person, bool apply, CePopup &p) {
    gMsUnscaled = MeKeepsItsAmount(e, out);
    wchar_t *text = CeResultText(out, person, apply, true);
    gMsUnscaled = false;
    if (!text) return false;
    CeCompose(p, e.title, 0, text, person, 0);
    free(text);
    return true;
}

// Its Family History record: its kind, its English title, the person, the answer and every effect line the popup
// showed (CeLogChoice / CeLogEffect, begun with CeLogBegin when it started). A log without VF1Logs_RandomEventEx
// gets the record VF1Logs_RandomEvent writes (the choice: -1 for an event with no choices).
static void MeLog(int kind, const wchar_t *english, int choice, int person) {
    if (!LogsEvent) return;
    if (MeCompanion(L"vf1logs.dll", "VF1Logs_RandomEventEx")) {
        CeLogEvent(kind == ME_EMAIL ? CE_LOG_EMAIL : CE_LOG_POPUP, english, person, -1);
        return;
    }
    MeLogFn log = (MeLogFn)MeCompanion(L"vf1logs.dll", "VF1Logs_RandomEvent");
    if (log) {
        char title[200];
        if (!WideCharToMultiByte(CP_UTF8, 0, english, -1, title, (int)sizeof title, 0, 0)) title[0] = 0;
        log(kind == ME_EMAIL, title, choice);
    }
}

static bool MxPlay(int m, int person, void *scene);

static IgContent gMeFirst;
static char gMeTitle[IG_TITLE_BYTES];
static struct { int k, person, pick; } gMePlay;

// The answer: its outcome (among those its filters and If: leave), its effects, then its result in the same popup.
static bool MeAnswer(int pick, IgContent *next) {
    const MeInfo &e = gMoreEvents[gMePlay.k];
    if (pick < 0 || pick >= e.page->choiceCount) pick = 0;
    gMePlay.pick = pick;
    if (e.page->choices[pick].label[0]) CeLogChoice(e.page->choices[pick].label, gMePlay.person);   // its words
    int o = MeRollOutcome(e, pick, gMePlay.person);
    if (o < 0) CeLogEffect(LOG_EN(L"No outcome of this answer could come."), gMePlay.person);
    const CeOutcome &out = o >= 0 ? e.page->choices[pick].outcomes[o] : kCeNoOutcome;   // "(no effect)"
    CePopup p;
    if (!MeTell(e, out, gMePlay.person, true, p)) return false;   // its effects are made here
    CeContent(p, next);
    CeComposeFree(p);
    return true;
}

// The event, with its person, in the game's own popup over the scene (the e-mail look for an Email Event): its page,
// the choice, the outcome, its effects and its result, then its Family History record. False when the popup could
// not be shown (nothing happened).
static bool MePlay(int k, int person, void *scene) {
    if (MeIsMixer(k)) return MxPlay(k - ME_COUNT, person, scene);
    const MeInfo &e = gMoreEvents[k];
    gCeMore = true;
    gMePlay.k = k;
    gMePlay.person = person;
    gMePlay.pick = 0;
    MeDrawChosen(e, person);          // {chosen}: once, before its first line, so every line shows the same name
    CePopup p;
    MeAsk(e, person, p);
    CeContent(p, &gMeFirst);
    IgBytes(p.title, gMeTitle, IG_TITLE_BYTES);
    CeComposeFree(p);
    CeLogBegin();
    bool shown = IgRun(scene, gMeTitle, &gMeFirst, person, e.kind == ME_EMAIL, MeAnswer);
    gCeMore = false;
    gMeChosen[0] = 0;                 // text only: forgotten once the event ends
    if (!shown) return false;
    MeLog(e.kind, e.title, e.page->choices[gMePlay.pick].label[0] ? gMePlay.pick : -1, person);
    return true;
}

// ---- More Events 2's mixers (the draft's Part B: The Family Trip, Milestone, Good News From School / Work)
// Each time, the text is put together from its pools (more_events_data.inc gMx*), every draw by CeRandom, only as the
// draft groups the lines: a trip's activities, funny line and souvenir are its own place's; a milestone or a piece of
// news is one whose Who fits the person; a closing is BITTERSWEET 1 time in MX_BITTERSWEET_ONE_IN, else NICE. A line
// that touches a ticked Content Filter is never drawn. Every line is translated as it is put in (Tr), and the names
// ({name}, {family}, the pronouns) are filled as an event's (CeWithName). The combos make sense (the owner,
// 2026-12-11): a title, opening, reaction, closing or signature is drawn only where it suits the place, the milestone
// or the news (MxSuits; tools/mixer_sense_check.py checks every combination these picks can make).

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
    return person >= 0 && MeRelaxed() && MxAnyFits(pool, n, -1);
}

// A line drawn with a place, a milestone or a piece of news that has the tags `has`: every tag it needs is one of them.
static bool MxSuits(const MxLine &l, unsigned has) { return (l.tags & ~has) == 0; }

static const unsigned MX_ANY = ~0u;   // no place, milestone or news to suit: any line

// A line of the pool for the person that suits `has`, each equally likely (-1: none). Every Random Event Can Happen
// skips the person's age, never the suiting.
static int MxPick(const MxLine *pool, int n, int person, unsigned has) {
    int fit[32], k = 0;
    for (int i = 0; i < n && k < 32; ++i) if (MxFits(pool[i], person) && MxSuits(pool[i], has)) fit[k++] = i;
    if (!k && person >= 0 && MeRelaxed()) return MxPick(pool, n, -1, has);
    return k ? fit[CeRandom((unsigned)k)] : -1;
}

// A closing for the person that suits `has`: BITTERSWEET now and then, NICE most of the time. When no bittersweet one
// suits (an adult's milestone; a cruise's souvenir), a NICE one comes instead: each NICE pool always has one for any
// age and any place, milestone or news (tools/mixer_sense_check.py, R7).
static const MxLine &MxClosing(const MxLine *nice, int niceCount, const MxLine *bitter, int bitterCount, int person,
                               unsigned has) {
    int k = CeRandom(MX_BITTERSWEET_ONE_IN) == 0 ? MxPick(bitter, bitterCount, person, has) : -1;
    if (k >= 0) return bitter[k];
    k = MxPick(nice, niceCount, person, has);
    return nice[k < 0 ? 0 : k];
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
    return MxPlaceOpen(p) && (MxFits(gMxTripPlaces[p].funny, person) || MeRelaxed());
}

static int MxPickPlace(int person) {
    int open[MX_TRIP_PLACES], n = 0;
    for (int p = 0; p < MX_TRIP_PLACES; ++p) if (MxPlaceFor(p, person)) open[n++] = p;
    return n ? open[CeRandom((unsigned)n)] : -1;
}

// Everyone mixer m may happen to now (none: it cannot happen now): for a trip, someone at home a place the family can
// afford fits; for a Milestone or Good News, someone a line fits. How many, into `fits`.
static int MxFitList(int m, int *fits) {
    int n = 0;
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
    return n;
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

// ---- the mixers' popups: the game's own popup (ingame_popup.inc), as an event's
// A mixer's page as composed (CePopup: wide, translated, with the person's names; CeComposeFree frees it): `title`
// (an English key, translated here), `text` (already put together and translated; freed here) and its answers
// (already translated), if any.
static bool MxCompose(CePopup &p, const wchar_t *title, wchar_t *text, int person, const wchar_t *const *labels,
                      int n) {
    memset(&p, 0, sizeof p);
    if (!text) return false;
    p.owned[0] = CeWithName(text, person);
    free(text);
    p.owned[1] = CeWithName(Tr(title), person);
    p.text = p.owned[0] ? p.owned[0] : L"";
    p.title = p.owned[1] ? p.owned[1] : Tr(title);
    for (int k = 0; k < n && k < 2; ++k) {
        p.owned[2 + k] = CeWithName(labels[k], person);
        p.labels[k] = p.owned[2 + k] ? p.owned[2 + k] : labels[k];
    }
    return true;
}

static wchar_t *MxCopy(const wchar_t *s);

// The trip's offer: the place, "Go on the Trip ($X)" or "Maybe Next Year".
static bool MxOfferPage(CePopup &p, int place, int person) {
    const MxPlace &pl = gMxTripPlaces[place];
    const wchar_t *where = Tr(pl.name);
    size_t n = wcslen(TR(L"The family is thinking about a getaway: %ls.")) + wcslen(where) + 1;
    wchar_t *text = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (text) swprintf(text, n, TR(L"The family is thinking about a getaway: %ls."), where);
    wchar_t go[160];
    swprintf(go, 160, TR(L"Go on the Trip ($%d)"), pl.cost);
    const wchar_t *labels[2] = { go, TR(L"Maybe Next Year") };
    return MxCompose(p, gMixers[MX_TRIP].title, text, person, labels, 2);
}

// Maybe Next Year's page: "(no effect)".
static bool MxNoEffectPage(CePopup &p, int person) {
    return MxCompose(p, gMixers[MX_TRIP].title, MxCopy(TR(L"(no effect)")), person, 0, 0);
}

static IgContent gMxFirst, gMxNotNow, gMxGoing;   // a mixer's first page; the trip's two outcomes
static char gMxTitle[IG_TITLE_BYTES];
static struct { int person; bool go; CeEffect price; } gMxTrip;

// A composed page as the popup shows it (the game's bytes); its title to gMxTitle when `title`.
static void MxContent(const CePopup &p, IgContent *out, bool title) {
    IgBytes(p.text, out->text, IG_TEXT_BYTES);
    out->choices = 0;
    out->okAnswers = false;
    for (int k = 0; k < 4 && p.labels[k]; ++k) IgBytes(p.labels[k], out->labels[out->choices++], IG_LABEL_BYTES);
    if (title) IgBytes(p.title, gMxTitle, IG_TITLE_BYTES);
}

static bool MxNoAnswer(int, IgContent *) { return false; }

// A mixer's popup: its title and text (freed here) with the person's names, OK to close. False when not shown.
static bool MxShow(void *scene, const wchar_t *title, wchar_t *text, int person, bool email) {
    CePopup p;
    if (!MxCompose(p, title, text, person, 0, 0)) return false;
    MxContent(p, &gMxFirst, true);
    CeComposeFree(p);
    return IgRun(scene, gMxTitle, &gMxFirst, person, email, MxNoAnswer);
}

// Both answers in the same popup (the owner, 2026-12-08: "all this should be in a single popup"): Maybe Next Year
// "(no effect)"; Go on the Trip pays the price as the family goes, then the trip's story under its own title.
static bool MxTripAnswer(int pick, IgContent *next) {
    gMxTrip.go = pick == 0;
    if (gMxTrip.go) CeApply(gMxTrip.price, gMxTrip.person);
    memcpy(next, gMxTrip.go ? &gMxGoing : &gMxNotNow, sizeof *next);
    return true;
}

// The trip's offer in the game's popup, `story` (freed here) its Go on the Trip outcome (-1: not shown; 0: go; 1: not
// now).
static int MxTripOffer(void *scene, int place, int person, const wchar_t *title, wchar_t *story) {
    CePopup p;
    wchar_t *going = story ? MxCat(MxCat(MxCopy(Tr(title)), L"\n\n"), story) : 0;
    free(story);
    if (!MxCompose(p, gMixers[MX_TRIP].title, going, person, 0, 0)) return -1;
    MxContent(p, &gMxGoing, false);
    CeComposeFree(p);
    if (!MxNoEffectPage(p, person)) return -1;
    MxContent(p, &gMxNotNow, false);
    CeComposeFree(p);
    if (!MxOfferPage(p, place, person)) return -1;
    MxContent(p, &gMxFirst, true);
    CeComposeFree(p);
    gMxTrip.person = person;
    gMxTrip.go = false;
    if (!IgRun(scene, gMxTitle, &gMxFirst, person, false, MxTripAnswer)) return -1;
    return gMxTrip.go ? 0 : 1;
}

static CeEffect MxEffect(int code, int a, int b, int target) {
    CeEffect x = { code, a, b, target };
    return x;
}

// A mixer's text (freed here) with its effects' lines under it (CeLinesFor: each amount drawn now, so the lines say
// exactly what CeApplyAll then makes), as every event outcome shows them.
static wchar_t *MxWithLines(wchar_t *text, CeEffect *fx, int n, int person) {
    static wchar_t lines[CE_LINES_CAP];
    CeLinesFor(fx, n, person, true, lines, CE_LINES_CAP);
    if (!text || !lines[0]) return text;
    return MxCat(MxCat(text, L"\n\n"), lines);
}

// The Family Trip, in ONE popup: the offer, then (when the family goes) the price, the story, happiness and tiredness
// for all. The story is drawn before the offer (as every event's outcome is); only going makes its effects.
static int MxTrip(int person, void *scene) {
    int place = MxPickPlace(person);
    if (place < 0) return -1;
    const MxPlace &pl = gMxTripPlaces[place];
    CeEffect fx[3] = { MxEffect(CE_MONEY, -pl.cost, -pl.cost, CE_TARGET_PERSON),
                       MxEffect(CE_HAPPINESS, MX_TRIP_HAPPINESS, 0, CE_TARGET_EVERYONE),
                       MxEffect(CE_ENERGY, MX_TRIP_ENERGY, 0, CE_TARGET_EVERYONE) };
    int acts[8], n = 0;
    for (int a = 0; a < pl.activityCount && n < 8; ++a) if (MxFits(pl.activities[a], -1)) acts[n++] = a;
    int first = (int)CeRandom((unsigned)n);
    int second = (first + 1 + (int)CeRandom((unsigned)(n - 1))) % n;   // another one (MxPlaceOpen: n >= 2)
    int title = MxPick(gMxTripTitles, MX_LEN(gMxTripTitles), -1, pl.tags);
    int opening = MxPick(gMxTripOpenings, MX_LEN(gMxTripOpenings), person, pl.tags);
    const MxLine &closing = MxClosing(gMxTripNice, MX_LEN(gMxTripNice), gMxTripBitter, MX_LEN(gMxTripBitter), person,
                                      pl.tags);
    gMsUnscaled = true;                             // the price stays what the button says (money_events.inc)
    wchar_t *story = MxWithLines(MxTripStory(place, opening < 0 ? 0 : opening, acts[first], acts[second], closing),
                                 fx, 3, person);
    gMsUnscaled = false;
    gMxTrip.price = fx[0];                          // paid as the family goes (MxTripAnswer), before the story shows
    int offer = MxTripOffer(scene, place, person, gMxTripTitles[title < 0 ? 0 : title].text, story);
    if (offer != 0) return offer;                   // not shown (-1), or Maybe Next Year (1)
    CeApplyAll(fx + 1, 2, person);
    return 0;
}

// Milestone: a milestone that fits the person; happiness for the person and for everyone.
static bool MxMilestone(int person, void *scene) {
    int line = MxPick(gMxMsLines, MX_LEN(gMxMsLines), person, MX_ANY);
    if (line < 0) return false;
    unsigned has = gMxMsLines[line].tags;                   // the reaction and the closing suit the milestone
    int opening = MxPick(gMxMsOpenings, MX_LEN(gMxMsOpenings), -1, has);
    int reaction = MxPick(gMxMsReactions, MX_LEN(gMxMsReactions), -1, has);
    const MxLine &closing = MxClosing(gMxMsNice, MX_LEN(gMxMsNice), gMxMsBitter, MX_LEN(gMxMsBitter), person, has);
    CeEffect fx[2] = { MxEffect(CE_HAPPINESS, MX_MILESTONE_PERSON, 0, CE_TARGET_PERSON),
                       MxEffect(CE_HAPPINESS, MX_MILESTONE_EVERYONE, 0, CE_TARGET_EVERYONE) };
    wchar_t *text = MxWithLines(MxMilestoneText(opening < 0 ? 0 : opening, line, reaction < 0 ? 0 : reaction, closing),
                                fx, 2, person);
    if (!MxShow(scene, gMixers[MX_MILESTONE].title, text, person, false)) return false;
    CeApplyAll(fx, 2, person);
    return true;
}

// A signature of the news' own kind that suits it: the school's for school news, the office's for work news (a raise
// only the manager's).
static int MxPickSignature(int work, unsigned has) {
    int fit[8], k = 0;
    for (int i = 0; i < MX_LEN(gMxNewsSignatures) && k < 8; ++i)
        if ((gMxNewsSignatures[i].flags & MX_FLAG_WORK) == work && MxFits(gMxNewsSignatures[i], -1)
            && MxSuits(gMxNewsSignatures[i], has)) fit[k++] = i;
    return k ? fit[CeRandom((unsigned)k)] : 0;
}

// Good News From School / Work (an Email Event: the game's e-mail look): school news for a child or teen, work news
// for an adult. "got a raise" also promotes the person 1 time in MX_PROMOTE_ONE_IN (only someone with a career:
// CeApply's CE_PROMOTE).
static bool MxNews(int person, void *scene) {
    int line = MxPick(gMxNewsLines, MX_LEN(gMxNewsLines), person, MX_ANY);
    if (line < 0) return false;
    const MxLine &news = gMxNewsLines[line];
    int subject = MxPick(gMxNewsSubjects, MX_LEN(gMxNewsSubjects), -1, news.tags);
    CeEffect fx[3];
    int n = 0;
    if (news.flags & MX_FLAG_WORK) {
        fx[n++] = MxEffect(CE_HAPPINESS, MX_WORK_HAPPINESS, 0, CE_TARGET_PERSON);
        fx[n++] = MxEffect(CE_MONEY, MX_WORK_MONEY_LOW, MX_WORK_MONEY_HIGH, CE_TARGET_PERSON);
        if ((news.flags & MX_FLAG_RAISE) && CeRandom(MX_PROMOTE_ONE_IN) == 0)
            fx[n++] = MxEffect(CE_PROMOTE, 0, 0, CE_TARGET_PERSON);
    } else {
        fx[n++] = MxEffect(CE_HAPPINESS, MX_SCHOOL_HAPPINESS, 0, CE_TARGET_PERSON);
    }
    wchar_t *text = MxWithLines(MxNewsText(subject < 0 ? 0 : subject, line,
                                           MxPickSignature(news.flags & MX_FLAG_WORK, news.tags)), fx, n, person);
    if (!MxShow(scene, gMixers[MX_NEWS].title, text, person, gMixers[MX_NEWS].kind == ME_EMAIL)) return false;
    CeApplyAll(fx, n, person);
    return true;
}

// A mixer, in the game's own popup. False when its popup could not be shown (nothing happened).
static bool MxPlay(int m, int person, void *scene) {
    gCeMore = true;
    CeLogBegin();
    int choice = -1;            // the Family History record's choice: the trip's (0 go, 1 not now)
    bool shown;
    if (m == MX_TRIP) {
        choice = MxTrip(person, scene);
        shown = choice >= 0;
        if (shown) CeLogChoice(choice == 0 ? LOG_EN(L"Go on the Trip") : LOG_EN(L"Maybe Next Year"), person);
        if (choice == 1) CeLogEffect(LOG_EN(L"(no effect)"), person);   // Maybe Next Year
    }
    else if (m == MX_MILESTONE) shown = MxMilestone(person, scene);
    else shown = MxNews(person, scene);
    gCeMore = false;
    if (shown) MeLog(gMixers[m].kind, gMixers[m].title, choice, person);
    return shown;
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
// "My custom events also come by themselves" (settings.ini [MoreEvents] CustomNatural, off when missing).
static bool gMeCustomNatural = false;

static bool MeReplaceNatural(int kind, void *scene) {
    if (!gMoreEventsOn) return false;
    if (CeRandom(100) >= gMeReplacePercent) return false;
    int can[ME_COUNT + MX_COUNT], who[ME_COUNT + MX_COUNT], n = 0;
    for (int k = 0; k < MoreEventCount(); ++k) {   // the events and the mixers: each one of its kind equally likely
        if (MeKind(k) != kind) continue;
        int person = MePickPerson(k);
        if (person >= 0) { can[n] = k; who[n] = person; ++n; }
    }
    // the player's own events in the same draw: each as likely as its Draw weight: says, an added event weighing 1
    const int someone = gMeCustomNatural ? CePickPerson() : -1;
    const unsigned custom = someone >= 0 ? CeNaturalWeights(kind == ME_EMAIL, someone) : 0;
    if (!n && !custom) return false;            // none can happen now: the game's own event comes
    int pick = (int)CeRandom((unsigned)n + custom);
    if (pick >= n) {
        int index = -1;
        CeNaturalWeights(kind == ME_EMAIL, someone, (unsigned)(pick - n), &index);
        if (index < 0 || !IgCanShow(scene, someone)) return false;
        MeCountEvent();
        return CePlay(scene, index, someone, kind == ME_EMAIL, -1);   // free: nothing is asked or charged
    }
    if (!IgCanShow(scene, who[pick])) return false;   // the popup cannot be shown: the game's own event comes
    MeCountEvent();
    return MePlay(can[pick], who[pick], scene);
}

static bool __fastcall MeNaturalPopup(void *events, void *, void *scene) {
    if (MeReplaceNatural(ME_POPUP, scene)) return true;
    return FireEvent(events, scene);
}
static bool __fastcall MeNaturalEmail(void *events, void *, void *scene) {
    if (MeReplaceNatural(ME_EMAIL, scene)) return true;
    return FireEmailEvent(events, scene);
}

// ---- Pick an Event (events.inc)
static void MeLabel(int k, wchar_t *out, int cap) {   // the title first, as EventLabel's (typing a letter jumps)
    swprintf(out, cap, L"%ls  (%ls)", Tr(MeTitle(k)), MeKind(k) == ME_EMAIL ? TR(L"Email Event") : TR(L"Popup Event"));
}

static bool MeIsEmailPick(int k) { return MeKind(k) == ME_EMAIL; }

// Pick an Event's description of event k: its first page's words, the names as "someone" and the family's (no one is
// picked yet), a new name ({chosen}) as one of its list; a mixer's words are put together only when it happens.
static void MeDescribe(int k, wchar_t *out, int cap) {
    out[0] = 0;
    if (MeIsMixer(k)) {
        wcsncpy_s(out, cap, TR(L"Its words are put together from the owner's lines each time it happens."), _TRUNCATE);
        return;
    }
    if (k < 0 || k >= ME_COUNT || !gMoreEvents[k].page || !gMoreEvents[k].page->text) return;
    bool was = gCeMore;
    gCeMore = true;                                        // its own names ({family}, {he}...) and line breaks
    MeDrawChosen(gMoreEvents[k], -1);                      // {chosen}: a name of its list, as it may come
    wchar_t *words = CeWithName(Tr(gMoreEvents[k].page->text), -1);
    gMeChosen[0] = 0;
    gCeMore = was;
    if (words) wcsncpy_s(out, cap, words, _TRUNCATE);
    free(words);
}

static void MeGiveBack(int cost) { GivenBackMessage(cost); }   // events.inc: "No money has been deducted" when it was free

// Pick an Event's list (events.inc): what event k needs that is not there now, in words, with the override's relaxing
// when `force` (*unsafe: a need the override never skips, the TV, the money or who the event is about, so it can not
// be forced safely).
static void MeWhy(int k, bool force, wchar_t *out, int cap, bool *unsafe) {
    *unsafe = false;
    bool was = gMeForce;
    gMeForce = force;
    gMeHeld = PickAnEventCost();                 // what is left once Pick an Event is paid
    const wchar_t *words = 0;
    wchar_t money[200];
    if (MeIsMixer(k)) {
        bool place = false;
        for (int p = 0; p < MX_TRIP_PLACES && !place; ++p) place = MxPlaceOpen(p);
        if (k - ME_COUNT == MX_TRIP && !place) {
            *unsafe = true;
            words = TR(L"a trip the family can pay for once Pick an Event is paid");
        } else {
            words = MeRelaxed() ? TR(L"a family member at home") : TR(L"a family member at home its words fit");
        }
    } else if (k >= 0 && k < ME_COUNT) {
        const MeInfo &e = gMoreEvents[k];
        unsigned char *gs = (unsigned char *)GameStateGet();
        int cost = MeCostNow(e), home = 0;
        for (int i = 0; i < VillagerSlots; ++i) if (MeAtHome(i)) ++home;
        if ((e.needs & (1u << ME_NEED_TV)) && !(gs && gs[0x17C] == 1)) {
            *unsafe = true;
            words = TR(L"a TV");
        } else if (cost > 0 && (float)cost > CurrentMoney() - (float)gMeHeld) {
            *unsafe = true;
            swprintf(money, 200, TR(L"$%d for what it may cost, once Pick an Event is paid"), cost);
            words = money;
        } else if (!MeRelaxed() && (e.needs & (1u << ME_NEED_NIGHT)) && IsDayTime(Night)) {
            words = TR(L"night time");
        } else if (!MeRelaxed() && (e.needs & (1u << ME_NEED_TWO)) && home < 2) {
            words = TR(L"two family members at home");
        } else {
            // a need the override never skips (single, a same-sex spouse, the spouse it names): not forced safely
            bool kept = MeKeepsPersonNeeds(e);
            if (MeRelaxed() && kept) *unsafe = true;
            words = MeRelaxed() && !kept ? TR(L"a family member at home")
                                         : TR(L"a family member at home it fits (its ages and what it needs)");
        }
    }
    wcsncpy_s(out, cap, words ? words : L"", _TRUNCATE);
    gMeHeld = 0;
    gMeForce = was;
}

// 1 when event k can happen now (with the override's relaxing when `force`), else 0 and `why` (when given): "it
// needs ..." or "it can not be forced safely: it needs ...". No random draw: nothing changes.
static int MePickState(int k, bool force, wchar_t *why, int cap) {
    if (why) why[0] = 0;
    if (k < 0 || k >= MoreEventCount()) return 0;
    int fits[VillagerSlots];
    bool was = gMeForce;
    gMeForce = force;
    gMeHeld = PickAnEventCost();
    int n = MeFitList(k, fits);
    gMeHeld = 0;
    gMeForce = was;
    if (n > 0) return 1;
    if (why) {
        wchar_t words[400];
        bool unsafe;
        MeWhy(k, force, words, 400, &unsafe);
        swprintf(why, cap, force && unsafe ? TR(L"it can not be forced safely: it needs %ls.") : TR(L"it needs %ls."),
                 words);
    }
    return 0;
}

// What event k needs (no override), in words: "Normally not possible right now (it needs ...)".
static void MeNeedsWords(int k, wchar_t *out, int cap) {
    bool unsafe;
    MeWhy(k, false, out, cap, &unsafe);
}

// After the store's windows have closed: the picked one, if it can happen now (else the money back, as the game's).
// A Popup Event shows at once, in the game's popup; an Email Event waits on the computer (event_mail.inc) until a
// family member is dropped on it. `force`: picked with the override (as Every Random Event Can Happen relaxes it).
static void MePlayPicked(int k, void *scene, bool force) {
    int cost = PickAnEventCost();
    gMeHeld = cost;                              // a trip only to a place the family can pay for after this price
    gMeForce = force;
    int person = MePickPerson(k);
    gMeHeld = 0;
    bool email = MeKind(k) == ME_EMAIL;
    if (person < 0 || (!email && !IgCanShow(scene, person))) {
        gMeForce = false;
        LogPick(PURCHASE_REFUSED, kPickMoreBase + k, cost, LOG_EN(L"It could not happen now."), force);
        NothingChargedMessage();                 // nothing was taken yet
        return;
    }
    MoneyAdjust(Money, (float)-cost, false);
    LogPick(PURCHASE_MADE, kPickMoreBase + k, cost, 0, force);
    if (email) {
        gMeForce = false;
        if (!EvMailQueue(EV_MAIL_MORE | (force ? EV_MAIL_OVERRIDE : 0), k, cost)) {
            MoneyAdjust(Money, (float)cost, false);
            LogPick(PURCHASE_REFUNDED, kPickMoreBase + k, cost, LOG_EN(L"Its e-mail could not be put on the computer."),
                    force);
            MeGiveBack(cost);
        }
        return;
    }
    MeCountEvent();                              // as a picked game event counts, through FireEvent
    bool played = MePlay(k, person, scene);
    gMeForce = false;
    if (!played) {
        MoneyAdjust(Money, (float)cost, false);
        LogPick(PURCHASE_REFUNDED, kPickMoreBase + k, cost, LOG_EN(L"It could not happen now."), force);
        MeGiveBack(cost);
        return;
    }
    LogFamilyEvent(LOGS_PICK_EVENT, -1, -1);   // after the event's own record, as for the game's events
}

// A picked More Events e-mail, opened on the computer (event_mail.inc): it happens now, if it still can.
static bool MeDeliverPicked(int k, int cost, void *scene, bool force) {
    (void)cost;                    // its price is on Purchase made, already logged by the caller
    gMeForce = force;
    int person = k >= 0 && k < MoreEventCount() ? MePickPerson(k) : -1;
    bool played = person >= 0 && IgCanShow(scene, person);
    if (played) {
        MeCountEvent();
        played = MePlay(k, person, scene);
    }
    gMeForce = false;
    if (played) LogFamilyEvent(LOGS_PICK_EVENT, -1, -1);   // its price is on Purchase made
    return played;
}

// ---- install (VF1Fun_Startup, setting MoreEvents)
static void InstallMoreEvents() {
    gMoreEventsOn = SettingOn(L"MoreEvents", false);
    gMePacksOn = SettingOn(L"FamilyEventPacks", false);
    if (!gMoreEventsOn) return;
    // The replacement chance (settings.ini [MoreEvents] ReplacePercent), kept to 0..100.
    int percent = (int)GetPrivateProfileIntW(L"MoreEvents", L"ReplacePercent", ME_REPLACE_DEFAULT, SettingsPath);
    gMeReplacePercent = (unsigned)(percent < 0 ? 0 : percent > 100 ? 100 : percent);
    gMeCustomNatural = GetPrivateProfileIntW(L"MoreEvents", L"CustomNatural", 0, SettingsPath) == 1
                       && SettingOn(L"CustomEvents", false);
    static const SliderCall popup[] = { { 0x445353, 0xE8, 0x41B360 } };
    SliderRetarget(popup, 1, (void *)&MeNaturalPopup);
    // the e-mail's call (0x44507D) is event_mail.inc's: it opens a waiting picked e-mail first, else MeNaturalEmail
}
