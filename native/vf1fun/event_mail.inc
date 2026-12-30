// ---------------------------------------------------------------- Event e-mails waiting on the computer (event_mail.inc)
// The owner (2026-12-05): "Email events appear as actual emails that need a person dropped on the computer to see."
// A picked Email Event (Pick an Event: the game's own, and More Events') does not pop up when the Upgrades menu
// closes: it waits on the computer as the game's own event e-mails do, and happens -- its choices too -- only when a
// family member is dropped on the computer. (The Virtual Villagers patcher's queue of picked events, VVFP repository
// native/vvfp_story_upgrades/story_queue.inc and story_collection.inc, kept beside the save as native/shared/
// sidecar_io.h keeps its files.)
//
// THE GAME'S COMPUTER MAIL (every address read from the stock executable; tests/test_ingame_popup.py pins them):
//   theGameState +0x1B808 holds up to 10 waiting mails, each a type (1 a Random Event e-mail, 2 a dating site
//   answer, 3 a letter). 0x424500 thiscall(gs; type) ret 4 adds one (not when one of that type already waits:
//   0x424030), 0x424070 lights the computer's mail icon while any waits, and dropping a family member on the
//   computer (0x444FEC) takes the first off (0x423FA0); a type 1 sets the next Random Event time and opens the
//   game's e-mail event: 0x44507D `call FireEmailEvent 0x41B3A0`. The island-event check queues the game's own
//   e-mail at 0x44531D `call 0x424500` (66 of 100 checks; the other 34 show a Popup Event at once).
//
// HOW THIS DLL USES IT (two calls pointed at this file, both or neither; the executable's bytes are otherwise stock):
//   * a picked e-mail is put in this file's queue and a type 1 on the computer (the game's own mail, its own icon);
//   * 0x44507D: when a type 1 is opened and a picked e-mail waits, the first one happens -- a game event through the
//     game's own path with only it in the event list (events.inc FireOnlyEvent), a More Events one in the game's
//     own popup in the e-mail look (more_events.inc) -- and another type 1 is put on the computer while more wait
//     (the game's own e-mail too, when it was waiting behind them). With none waiting the call is the game's own
//     (or More Events' natural e-mail). One that cannot happen when it is opened gives its money back.
//   * 0x44531D: the game's own e-mail, queued while a picked one waits, is not lost (the game keeps one type 1):
//     it is opened after the picked ones.
//   * the game does not save its waiting mails (+0x1B808 is past the part of theGameState the save writes), so the
//     picked e-mails are kept per save in this patcher's own file, never in the save:
//       "<save folder>\Virtual Families 1 Patcher Data\Event Mail\<save file>.dat"
//     written after each save of slots 1-5 and read after each load: used only when the save file is exactly the
//     one it was written with (its FNV-1a 64 and size, as the Children, Revive and Skin Tones files are bound),
//     so another save, or an older or a newer one, never gets them. The patcher's tools that rewrite a save (Rename
//     Family, Game Speed, Repair Saves & Logs, a paused backup) carry this file along to the new bytes, as they carry
//     those files (vf1_genealogy.children_rekeys). If a save still does not match its file (a save edited by
//     something else, or an older save put back), the e-mails waiting in it are not dropped: their prices are given
//     back in the loaded game, the player is told, and the file is kept aside (never deleted). One entry this build
//     does not know (its event is no longer in the event list) never costs the others: only it is given back and
//     logged, and the rest stay on the computer (EvMailGiveBackUnknown).

// EV_MAIL_GAME: the game's event 1..71; EV_MAIL_MORE: More Events' k; either | EV_MAIL_OVERRIDE when it was picked
// with Pick an Event's override (it is forced when it is opened, as it would have been at once: events.inc)
// EV_MAIL_CUSTOM: a custom event, `index` its fingerprint (custom_events.inc CeFingerprint). Its kind also holds the
// family member in it: | (villager slot + 1) << 16 (0: Random) | the low 10 bits of their name's FNV-1a << 22, so
// another person in that slot is never taken for them. Never with EV_MAIL_OVERRIDE. An older vf1fun.dll does not know
// the kind and gives back only that entry.
struct EvMail { int kind, index, cost; };
enum { EV_MAIL_MAX = 32 };
static EvMail gMail[EV_MAIL_MAX];
static int gMailCount;
static bool gMailNatural;                   // the game's own event e-mail waits behind the picked ones
static bool gMailOn;
static bool gMailShut[6];                   // a slot's file was there but could not be read: never replaced

typedef void (__thiscall *EvMailPushFn)(void *gs, int type);
typedef bool (__thiscall *EvMailHasFn)(void *gs, int type);
static const EvMailPushFn EvMailPush = (EvMailPushFn)0x424500;
static const EvMailHasFn EvMailHas = (EvMailHasFn)0x424030;
static const int kMailEvent = 1;            // the game's Random Event e-mail

static bool EvMailStock() {
    static const unsigned char push[] = { 0x56, 0x57, 0x8B, 0x7C, 0x24, 0x0C, 0x57, 0x8B, 0xF1, 0xE8 };
    static const unsigned char has[] = { 0x56, 0x8B, 0x74, 0x24, 0x08, 0x33, 0xC0, 0x81, 0xC1, 0x08, 0xB8, 0x01, 0x00 };
    static const unsigned char pop[] = { 0x8B, 0x81, 0x08, 0xB8, 0x01, 0x00, 0x85, 0xC0 };
    return memcmp((const void *)0x424500, push, sizeof push) == 0 && memcmp((const void *)0x424030, has, sizeof has) == 0
        && memcmp((const void *)0x423FA0, pop, sizeof pop) == 0;
}

// What an entry's kind says without its marks: EV_MAIL_GAME, EV_MAIL_MORE or EV_MAIL_CUSTOM; a kind with any other bit
// stays as it is, which is none of them.
static const unsigned kMailCustomMarks = 0xFFDF0000u;   // a custom event's: bits 16-20 the slot, 22-31 the name
static int EvMailBase(int kind) {
    if ((kind & 0xFF) == EV_MAIL_CUSTOM) return (int)((unsigned)kind & ~kMailCustomMarks);
    return kind & ~EV_MAIL_OVERRIDE;
}

static unsigned EvMailNameMark(int slot) {
    static_assert(VillagerSlots <= 30);          // the slot has 5 bits
    unsigned h = 2166136261u;
    const unsigned char *name = Villager(slot) + 0x2A44;
    for (int i = 0; i < 0x19 && name[i]; ++i) { h ^= name[i]; h *= 16777619u; }
    return h & 0x3FF;
}
static int EvMailWhoKind(int who) {
    if (!CeAtHome(who)) return EV_MAIL_CUSTOM;
    return (int)(EV_MAIL_CUSTOM | (unsigned)(who + 1) << 16 | EvMailNameMark(who) << 22);
}
// The family member a custom event's kind names while they are at home under the same name, else -1 (Random).
static int EvMailWho(int kind) {
    const int who = (int)(((unsigned)kind >> 16) & 0x1F) - 1;
    return CeAtHome(who) && EvMailNameMark(who) == (unsigned)kind >> 22 ? who : -1;
}

// True while another bought e-mail can wait; else *full says why not (all places taken, or no queue in this game file).
static bool EvMailCanQueue(bool *full) {
    *full = gMailOn && gMailCount >= EV_MAIL_MAX;
    return gMailOn && !*full;
}

// A picked e-mail onto the computer. False (nothing waits, the caller gives the money back) when it cannot be.
static bool EvMailQueue(int kind, int index, int cost) {
    void *gs = GameStateGet();
    if (!gMailOn || !gs || gMailCount >= EV_MAIL_MAX) return false;
    if (gMailCount == 0 && EvMailHas(gs, kMailEvent)) gMailNatural = true;   // the game's own waits: after ours
    EvMailPush(gs, kMailEvent);
    if (!EvMailHas(gs, kMailEvent)) return false;                            // the computer's ten places are full
    gMail[gMailCount].kind = kind;
    gMail[gMailCount].index = index;
    gMail[gMailCount].cost = cost;
    ++gMailCount;
    return true;
}

static bool MeDeliverPicked(int k, int cost, void *scene, bool force);   // more_events.inc
static void MeGiveBack(int cost);

// 0x44507D: a family member was dropped on the computer and a Random Event e-mail is opened.
static bool __fastcall EvMailOpen(void *events, void *, void *scene) {
    if (gMailCount <= 0) {
        gMailNatural = false;
        return MeNaturalEmail(events, 0, scene);              // the game's own (More Events: maybe one of these)
    }
    EvMail m = gMail[0];
    for (int i = 1; i < gMailCount; ++i) gMail[i - 1] = gMail[i];
    --gMailCount;
    void *gs = GameStateGet();
    if (gs && (gMailCount > 0 || gMailNatural)) EvMailPush(gs, kMailEvent);   // the next stays on the computer
    bool done = false;
    int base = EvMailBase(m.kind);
    if (base == EV_MAIL_CUSTOM) return CeOpenEmail(m.index, EvMailWho(m.kind), m.cost, scene);   // its own refund
    bool force = (m.kind & EV_MAIL_OVERRIDE) != 0;   // picked with Pick an Event's override (events.inc)
    if (base == EV_MAIL_GAME) {
        done = FireOnlyEvent(scene, m.index, force);
        if (done) LogFamilyEvent(LOGS_PICK_EVENT, -1, -1);   // after the event's own record
    } else if (base == EV_MAIL_MORE) {
        done = MeDeliverPicked(m.index, m.cost, scene, force);
    }
    if (!done) {
        MoneyAdjust(Money, (float)m.cost, false);
        LogPick(PURCHASE_REFUNDED, base == EV_MAIL_MORE ? kPickMoreBase + m.index : m.index, m.cost,
                LOG_EN(L"It could not happen when its e-mail was opened."), force);
        LeaveFullscreen windowed;
        MeGiveBack(m.cost);
    }
    return done;
}

// 0x44531D: the island-event check queues the game's own e-mail (type 1, or any type the call is given).
static void __fastcall EvMailNaturalQueue(void *gs, void *, int type) {
    if (type == kMailEvent && gMailCount > 0) gMailNatural = true;
    EvMailPush(gs, type);
}

// VF1Fun_Startup: with Pick an Event, Custom Events or More Events on. The queue needs both calls and the mail functions stock, or
// it stays off (a picked e-mail is then refused and its money given back, as an event that cannot happen); the
// opening call alone still brings More Events' natural e-mails.
static void InstallEventMail() {
    if (!SettingOn(L"PickAnEvent", true) && !SettingOn(L"CustomEvents", true) && !gMoreEventsOn) return;
    static const SliderCall open[] = { { 0x44507D, 0xE8, 0x41B3A0 } };
    static const SliderCall queue[] = { { 0x44531D, 0xE8, 0x424500 } };
    bool stock = EvMailStock() && SliderCallHolds(queue[0], (void *)&EvMailNaturalQueue);
    if (!SliderRetarget(open, 1, (void *)&EvMailOpen)) return;
    if (stock && SliderRetarget(queue, 1, (void *)&EvMailNaturalQueue)) gMailOn = true;
}

// ---------------------------------------------------------------- the file
// Little-endian: "VF1EMAIL", version 1, the file's size; the save file's FNV-1a 64 it belongs to; the game's own
// e-mail waiting behind (0 / 1); the count; the save file's size; each e-mail (kind, index, price paid); the FNV-1a 64
// of all before it.
static const unsigned kMailFileVersion = 1;
static const unsigned kMailHead = 36;

static unsigned EvMailFileSize(int count) { return kMailHead + (unsigned)count * 12 + 8; }

// The FNV-1a 64 and size of the save file at `path` (false when it cannot be read).
static bool EvMailSaveSum(const char *path, unsigned long long *sum, unsigned *size) {
    DWORD error = 0;
    HANDLE h = OutfitOpen(path, &error);
    if (h == INVALID_HANDLE_VALUE) return false;
    unsigned long long hash = 0xCBF29CE484222325ull;
    static unsigned char buf[65536];
    bool ok = true;
    unsigned total = 0;
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof buf, &got, 0)) { ok = false; break; }
        if (!got) break;
        for (DWORD i = 0; i < got; ++i) { hash ^= buf[i]; hash *= 0x100000001B3ull; }
        total += got;
    }
    CloseHandle(h);
    *sum = hash;
    *size = total;
    return ok;
}

// The link the router found on the way to the save's own place for the file EvMailPaths named last ("" when none):
// EvMailWrite logs it after writing that file at the older place.
static char gEvMailLink[kOutfitPathCap];

// The save file and this file where the router (native/common/save_route.h) puts it: the older layout's "<save folder>\
// Virtual Families 1 Patcher Data\Event Mail\<save>.dat" or the save's own "...\Virtual Families 1 Patcher\Save <S>\
// Data\Event Mail\<save>.dat", and its folder.
static bool EvMailPaths(void *state, int slot, char *save, char *folder, char *file) {
    gEvMailLink[0] = 0;
    const char *s = ((SavePathFn)(*(void ***)state)[3])(state, slot);
    if (!s) return false;
    size_t n = strlen(s);
    if (n == 0 || n + 1 >= MAX_PATH) return false;
    static Vf1Route route;
    if (!vf1_route_sidecar(&route, s, "Event Mail", ".dat") || strlen(route.older) >= kOutfitPathCap) return false;
    memcpy(save, s, n + 1);
    memcpy(folder, route.folder, strlen(route.folder) + 1);
    memcpy(file, route.path, strlen(route.path) + 1);
    memcpy(gEvMailLink, route.link, strlen(route.link) + 1);
    return true;
}

// A More Events e-mail's event in the file: by its Id, never by its place in the list (Codex on #312: More Events
// numbers its mixers after its events, so an added event moves them, and a place kept in a file would name another
// event). The Id is 0x10000 | its letter << 8 | its number: an event's from its table (kMeIds: E21, P41), a mixer's
// 'M' and its number (M01..M03). A file of an earlier build keeps the place in a released list, which every release
// with Event Mail had the same: More Events' first 65 events (kept first and in order: tests/test_event_mail_ids.py),
// then its 3 mixers. For testers only (the FP review of {chosen}, VF1 finding 4): the unreleased Family Event Packs
// builds before the Ids (217a415 and its like, 71 events) kept the place in their own list, so a file one of them
// wrote reads its places 65-67 (pack events there) as the three mixers; any later place is refunded as unknown.
// Released v1.13 and v1.14 files are read right.
enum { EV_MAIL_ID = 0x10000, EV_MAIL_V1_EVENTS = 65, EV_MAIL_V1_MIXERS = 3 };

// What the file keeps for e-mail `m`'s event: a game event's number, a More Events event's Id (-1: none).
static int EvMailStored(const EvMail &m) {
    if (EvMailBase(m.kind) != EV_MAIL_MORE) return m.index;
    if (m.index >= 0 && m.index < ME_COUNT) return EV_MAIL_ID | kMeIds[m.index];
    if (MeIsMixer(m.index)) return EV_MAIL_ID | ('M' << 8) | (m.index - ME_COUNT + 1);
    return -1;
}

// The More Events event (or mixer) the file's `stored` names in this build, -1 when it has none.
static int EvMailMoreIndex(int stored) {
    if (stored >= 0 && stored < EV_MAIL_V1_EVENTS) return stored < ME_COUNT ? stored : -1;      // an earlier build's
    if (stored >= EV_MAIL_V1_EVENTS && stored < EV_MAIL_V1_EVENTS + EV_MAIL_V1_MIXERS)
        return stored - EV_MAIL_V1_EVENTS < MX_COUNT ? ME_COUNT + stored - EV_MAIL_V1_EVENTS : -1;
    if ((stored & ~0xFFFF) != EV_MAIL_ID) return -1;
    int code = stored & 0xFFFF;
    if ((code >> 8) == 'M') {
        int mixer = (code & 0xFF) - 1;
        return mixer >= 0 && mixer < MX_COUNT ? ME_COUNT + mixer : -1;
    }
    for (int k = 0; k < ME_COUNT; ++k)
        if (kMeIds[k] == code) return k;
    return -1;
}

static unsigned EvMailEncode(unsigned char *out, unsigned long long saveSum, unsigned saveSize) {
    unsigned size = EvMailFileSize(gMailCount);
    memset(out, 0, size);
    memcpy(out, "VF1EMAIL", 8);
    OutfitPut32(out + 8, kMailFileVersion);
    OutfitPut32(out + 12, size);
    OutfitPut32(out + 16, (unsigned)saveSum);
    OutfitPut32(out + 20, (unsigned)(saveSum >> 32));
    OutfitPut32(out + 24, gMailNatural ? 1u : 0u);
    OutfitPut32(out + 28, (unsigned)gMailCount);
    OutfitPut32(out + 32, saveSize);
    for (int i = 0; i < gMailCount; ++i) {
        OutfitPut32(out + kMailHead + i * 12, (unsigned)gMail[i].kind);
        OutfitPut32(out + kMailHead + i * 12 + 4, (unsigned)EvMailStored(gMail[i]));
        OutfitPut32(out + kMailHead + i * 12 + 8, (unsigned)gMail[i].cost);
    }
    unsigned long long sum = OutfitFnv(out, size - 8);
    OutfitPut32(out + size - 8, (unsigned)sum);
    OutfitPut32(out + size - 4, (unsigned)(sum >> 32));
    return size;
}

// The file's e-mails go to `mail` / `count` / `natural`, in their order. An entry this build does not know (its event
// is not in the game's list or More Events' list, as after a change to the event list, or its price is below zero)
// goes to `bad` / `badCount` instead, its price clamped to zero: only that entry is given back, the rest stay. 1:
// valid and for this save; 0: valid, for another save (or a save changed since); -1: damaged.
static int EvMailDecode(const unsigned char *in, unsigned n, unsigned long long saveSum, unsigned saveSize,
                        EvMail *mail, int *count, bool *natural, EvMail *bad, int *badCount) {
    *count = 0;
    *natural = false;
    *badCount = 0;
    if (n < EvMailFileSize(0) || memcmp(in, "VF1EMAIL", 8) != 0 || OutfitGet32(in + 8) != kMailFileVersion
        || OutfitGet32(in + 12) != n)
        return -1;
    unsigned many = OutfitGet32(in + 28);
    if (many > EV_MAIL_MAX || n != EvMailFileSize((int)many)) return -1;
    unsigned long long sum = OutfitFnv(in, n - 8);
    if (OutfitGet32(in + n - 8) != (unsigned)sum || OutfitGet32(in + n - 4) != (unsigned)(sum >> 32)) return -1;
    int good = 0, wrong = 0;
    for (unsigned i = 0; i < many; ++i) {
        int kind = (int)OutfitGet32(in + kMailHead + i * 12), index = (int)OutfitGet32(in + kMailHead + i * 12 + 4);
        int cost = (int)OutfitGet32(in + kMailHead + i * 12 + 8);
        // the kind, | EV_MAIL_OVERRIDE when it was picked with Pick an Event's override. Any other bit is a mark this
        // build does not know: that entry is not played but given back alone, as any entry it does not know (#220)
        // a More Events one: kept by its Id (EvMailStored), or by an earlier build's place
        // a custom event is looked up when it is opened: here any fingerprint is known
        int base = EvMailBase(kind);
        int more = base == EV_MAIL_MORE ? EvMailMoreIndex(index) : -1;
        bool known = (base == EV_MAIL_GAME && index >= 1 && index <= kIslandEventCount)
                  || (base == EV_MAIL_MORE && more >= 0 && more < MoreEventCount())
                  || (base == EV_MAIL_CUSTOM && index != 0);
        EvMail &to = known && cost >= 0 ? mail[good++] : bad[wrong++];
        to.kind = kind;
        to.index = known && base == EV_MAIL_MORE ? more : index;
        to.cost = cost < 0 ? 0 : cost;
    }
    *count = good;
    *badCount = wrong;
    *natural = OutfitGet32(in + 24) == 1;
    bool mine = OutfitGet32(in + 16) == (unsigned)saveSum && OutfitGet32(in + 20) == (unsigned)(saveSum >> 32)
             && OutfitGet32(in + 32) == saveSize;
    return mine ? 1 : 0;
}

// What a load found to give back. The game also loads every slot at startup, only to read its family's name, so nothing
// is paid or moved at the load itself: the money comes at the next frame of the main scene (EventMailTick), in the
// family being played, and the file is replaced or set aside only after a save that holds the money (EventMailAfterSave).
// Until then the file stays as it is, so a game closed before that save finds it, and pays it, again at the next load.
enum { MAIL_OWED_NONE, MAIL_OWED_UNMATCHED, MAIL_OWED_UNKNOWN };
static struct { int why; bool paid; int slot, count; EvMail mail[EV_MAIL_MAX]; char path[kOutfitPathCap]; } gMailOwed;
static bool gMailOther[6];                  // a slot's file belongs to another save: set aside before it is written

// The record of a damaged file. The Family History log is shut during a load (vf1logs.dll writes nothing then), so it is
// written at the next frame of the main scene (EventMailTick), into the family just loaded.
static struct { bool keptAside; } gMailLater;
static bool gMailLaterWaiting;

static void EvMailOwe(int why, const EvMail *mail, int count, const char *path, int slot) {
    if (count <= 0 || strlen(path) >= sizeof gMailOwed.path) return;
    gMailOwed.why = why;
    gMailOwed.paid = false;
    gMailOwed.slot = slot;
    gMailOwed.count = count < EV_MAIL_MAX ? count : EV_MAIL_MAX;
    for (int i = 0; i < gMailOwed.count; ++i) gMailOwed.mail[i] = mail[i];
    strcpy_s(gMailOwed.path, path);
}

// True when the file can be replaced or renamed: one that cannot would be paid again at every load.
static bool EvMailCanMove(const char *path) {
    HANDLE h = vf2_long_CreateFile(path, DELETE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, 0, OPEN_EXISTING,
                                   FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        FunFileLog(path, "could not be moved", GetLastError(), "; it is kept, and nothing is given back now.");
        return false;
    }
    CloseHandle(h);
    return true;
}

// The family is being played: the owed prices are given back and logged, and the player is told, once.
static void EvMailPayOwed() {
    if (gMailOwed.why == MAIL_OWED_NONE || gMailOwed.paid) return;
    if (!EvMailCanMove(gMailOwed.path)) {
        gMailShut[gMailOwed.slot] = true;       // kept as it is: never written over, never given back twice
        gMailOwed.why = MAIL_OWED_NONE;
        return;
    }
    gMailOwed.paid = true;
    const int count = gMailOwed.count;
    long long total = 0;
    for (int i = 0; i < count; ++i) total += gMailOwed.mail[i].cost;
    if (total > 0) MoneyAdjust(Money, (float)total, false);
    wchar_t s[300];
    if (gMailOwed.why == MAIL_OWED_UNMATCHED) {
        swprintf(s, 300, LOG_EN(L"E-mails waiting: %d"), count);
        LogPickLines(PURCHASE_REFUNDED, s, (int)total,
                     LOG_EN(L"The loaded save is not the one they were bought in."), false);
        if (total > 0)
            swprintf(s, 300, TR(L"%d picked event e-mail(s) waiting on the computer belonged to a different version of "
                                L"this save, so they were taken off the computer and your $%lld was given back."),
                     count, total);
        else                                              // free picks: nothing was charged, so nothing is "given back"
            swprintf(s, 300, TR(L"%d picked event e-mail(s) waiting on the computer belonged to a different version of "
                                L"this save, so they were taken off the computer. Nothing was charged for them."), count);
    } else {
        for (int i = 0; i < count; ++i) {
            const EvMail &m = gMailOwed.mail[i];
            // a More Events Id this build does not have as its letter and number (X99), as the lists write it
            const int base = EvMailBase(m.kind), letter = (m.index >> 8) & 0xFF;
            if (base == EV_MAIL_MORE && (m.index & ~0xFFFF) == EV_MAIL_ID && letter >= 'A' && letter <= 'Z')
                swprintf(s, 100, LOG_EN(L"Unknown e-mail: kind %d, event %lc%02d"), base, (wchar_t)letter,
                         m.index & 0xFF);
            else
                swprintf(s, 100, LOG_EN(L"Unknown e-mail: kind %d, event %d"), base, m.index);
            LogPickLines(PURCHASE_REFUNDED, s, m.cost, LOG_EN(L"Its event is not in this patcher's event list."),
                         base != EV_MAIL_CUSTOM && (m.kind & EV_MAIL_OVERRIDE) != 0);
        }
        if (total > 0)
            swprintf(s, 300, TR(L"%d picked event e-mail(s) waiting on the computer are for an event this version of the "
                                L"patcher does not have, so they were taken off the computer and your $%lld was given "
                                L"back. Your other waiting e-mails are still there."), count, total);
        else                                              // free picks: nothing was charged, so nothing is "given back"
            swprintf(s, 300, TR(L"%d picked event e-mail(s) waiting on the computer are for an event this version of the "
                                L"patcher does not have, so they were taken off the computer. Nothing was charged for "
                                L"them. Your other waiting e-mails are still there."), count);
    }
    LeaveFullscreen windowed;
    Message(GameWindow(), s);
}

// Every main-scene frame (features.inc, FeaturesTick): what a load brought.
static void EventMailTick() {
    EvMailPayOwed();
    if (!gMailLaterWaiting) return;
    gMailLaterWaiting = false;
    if (LogOn() && LogsRecord) {
        LogsRecord(LOG_EN(L"Pick an Event"), -1,
                   gMailLater.keptAside
                       ? LOG_EN(L"Item: Pick an Event\nReason: The file of picked e-mails waiting on the computer for "
                                L"this save was damaged, so it was kept aside (renamed, never deleted). Its e-mails "
                                L"could not be read, so none came back and nothing was given back.\n")
                       : LOG_EN(L"Item: Pick an Event\nReason: The file of picked e-mails waiting on the computer for "
                                L"this save was damaged and could not be kept aside, so it is left as it is and never "
                                L"written over. Its e-mails could not be read, so none came back and nothing was given "
                                L"back.\n"));
    }
}

// A file for a save that is not the loaded one (edited by something other than the patcher's tools, or an older save
// put back): its e-mails were paid for, so they are never just dropped. Their prices are given back in the family being
// played, the player is told, and the file is kept aside at the next save (never deleted; it is not given back twice).
static void EvMailGiveBackUnmatched(const EvMail *mail, int count, const char *path, int slot) {
    gMailOther[slot] = true;
    EvMailOwe(MAIL_OWED_UNMATCHED, mail, count, path, slot);
}

static bool EvMailWrite(const char *folder, const char *path, unsigned long long saveSum, unsigned saveSize);

// Entries of this save's file that this build does not know (EvMailDecode's `bad`): the e-mails it does know stay on
// the computer; these were paid for, so each one's price is given back, logged, and the player is told. The next save
// writes the file without them, so they are never given back twice.
static void EvMailGiveBackUnknown(const EvMail *bad, int count, const char *path, int slot) {
    EvMailOwe(MAIL_OWED_UNKNOWN, bad, count, path, slot);
}

static void EvMailTake(const unsigned char *file, unsigned got, unsigned long long saveSum, unsigned saveSize,
                       const char *path, int slot);

// After theGameState::Load(slot) succeeded: the save's waiting picked e-mails come back onto the computer.
static void EventMailAfterLoad(void *state, int slot) {
    gMailLaterWaiting = false;                  // a record of an earlier load not yet written belongs to no family now
    gMailOwed.why = MAIL_OWED_NONE;
    gMailCount = 0;
    gMailNatural = false;
    if (!gMailOn || slot < 1 || slot > 5) return;
    gMailShut[slot] = gMailOther[slot] = false;
    char save[MAX_PATH], folder[kOutfitPathCap], path[kOutfitPathCap];
    if (!EvMailPaths(state, slot, save, folder, path)) return;
    DWORD error = 0;
    HANDLE h = OutfitOpen(path, &error);
    if (h == INVALID_HANDLE_VALUE) {
        if (error != ERROR_FILE_NOT_FOUND && error != ERROR_PATH_NOT_FOUND) {
            gMailShut[slot] = true;
            FunFileLog(path, "could not be read", error, "; it is kept, and not written over this session.");
        }
        return;
    }
    static unsigned char file[kMailHead + EV_MAIL_MAX * 12 + 8 + 1];
    DWORD got = 0;
    BOOL ok = ReadFile(h, file, sizeof file, &got, 0);
    error = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok) {
        gMailShut[slot] = true;
        FunFileLog(path, "could not be read", error, "; it is kept, and not written over this session.");
        return;
    }
    unsigned long long saveSum = 0;
    unsigned saveSize = 0;
    if (!EvMailSaveSum(save, &saveSum, &saveSize)) { gMailShut[slot] = true; return; }
    EvMailTake(file, got, saveSum, saveSize, path, slot);
}

// The Event Mail file `file` (`got` bytes) read for the loaded save with this hash and size: its e-mails come back
// onto the computer (EventMailAfterLoad).
static void EvMailTake(const unsigned char *file, unsigned got, unsigned long long saveSum, unsigned saveSize,
                       const char *path, int slot) {
    EvMail mail[EV_MAIL_MAX], bad[EV_MAIL_MAX];
    int count = 0, badCount = 0;
    bool natural = false;
    int r = EvMailDecode(file, got, saveSum, saveSize, mail, &count, &natural, bad, &badCount);
    if (r < 0) {
        if (!OutfitMoveAside(path)) gMailShut[slot] = true;   // a damaged file is kept aside, never deleted
        gMailLater.keptAside = !gMailShut[slot];              // its record at the next frame
        gMailLaterWaiting = true;
        return;
    }
    if (r == 0) {
        for (int i = 0; i < badCount; ++i) mail[count + i] = bad[i];   // all of it is given back: the known and not
        EvMailGiveBackUnmatched(mail, count + badCount, path, slot);
        return;
    }
    for (int i = 0; i < count; ++i) gMail[i] = mail[i];
    gMailCount = count;
    gMailNatural = natural;
    EvMailGiveBackUnknown(bad, badCount, path, slot);
    if (gMailCount > 0) {
        void *gs = GameStateGet();
        if (gs) {
            if (EvMailHas(gs, kMailEvent)) gMailNatural = true;
            EvMailPush(gs, kMailEvent);
        }
    }
}

// After theGameState::Save(slot) succeeded: the file holds the picked e-mails waiting now, for the save just written.
static void EventMailAfterSave(void *state, int slot) {
    if (!gMailOn || slot < 1 || slot > 5 || gMailShut[slot]) return;
    char save[MAX_PATH], folder[kOutfitPathCap], path[kOutfitPathCap];
    if (!EvMailPaths(state, slot, save, folder, path)) return;
    const bool owed = gMailOwed.why != MAIL_OWED_NONE && gMailOwed.slot == slot;
    if (owed && !gMailOwed.paid) return;        // this save does not hold the money yet: the file is read again
    if (gMailOther[slot]) {                     // never written over: kept aside
        if (!OutfitMoveAside(path)) { gMailShut[slot] = true; return; }
        gMailOther[slot] = false;
        gMailOwed.why = MAIL_OWED_NONE;
    }
    if (gMailCount == 0 && vf2_long_GetFileAttributes(path) == INVALID_FILE_ATTRIBUTES) return;   // nothing to keep
    unsigned long long saveSum = 0;
    unsigned saveSize = 0;
    if (!EvMailSaveSum(save, &saveSum, &saveSize)) return;
    bool written = EvMailWrite(folder, path, saveSum, saveSize);
    if (gMailOwed.why == MAIL_OWED_NONE || !owed) return;
    gMailOwed.why = MAIL_OWED_NONE;
    // the given back entries are still in a file that could not be written: kept aside, never given back twice
    if (!written && vf2_long_GetFileAttributes(path) != INVALID_FILE_ATTRIBUTES && !OutfitMoveAside(path))
        gMailShut[slot] = true;
}

// The file at `path` holds the picked e-mails waiting now, bound to the save with this hash and size: written to a
// temporary file, then put in place. False when it could not be.
static bool EvMailWrite(const char *folder, const char *path, unsigned long long saveSum, unsigned saveSize) {
    char temp[kOutfitPathCap + 8];
    static unsigned char file[kMailHead + EV_MAIL_MAX * 12 + 8];
    unsigned size = EvMailEncode(file, saveSum, saveSize);
    char parent[kOutfitPathCap];
    snprintf(parent, sizeof parent, "%s", folder);
    char *cut = strrchr(parent, '\\');
    if (cut) { *cut = 0; vf2_long_CreateDirectory(parent, 0); }
    vf2_long_CreateDirectory(folder, 0);
    // its temporary file: beside it, or in the older place when that file's own place is a link (save_route.h)
    char helperLink[VF1_ROUTE_CAP + VF1_ROUTE_HELPER_ROOM];
    if (!vf1_route_temp(path, gEvMailLink, ".tmp", temp, sizeof temp, helperLink, sizeof helperLink)) {
        FunFileLog(path, "could not be written", ERROR_FILENAME_EXCED_RANGE, "; the one there is kept as it was.");
        return false;
    }
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        FunFileLog(path, "could not be written", GetLastError(), "; the one there is kept as it was.");
        return false;
    }
    DWORD written = 0, error = 0;
    BOOL ok = FunWriteWhole(h, file, size, &written, &error);
    CloseHandle(h);
    if (ok && !vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        ok = FALSE;
        error = GetLastError();
    }
    if (!ok) {
        vf2_long_DeleteFile(temp);   // the file itself is kept as it was; the temporary file goes
        FunFileLogShort(path, "could not be written", error, written, size, "; the one there is kept as it was.");
        return false;
    }
    vf1_route_note_at(gEvMailLink, path);   // a link on the way to the save's own folder: written at the older place
    vf1_route_note_at(helperLink, temp);   // its temporary file written in the older place because of a link
    return true;
}

// theGameState::Init (a new family): nothing waits.
static void EventMailReset() {
    gMailOwed.why = MAIL_OWED_NONE;
    gMailCount = 0;
    gMailNatural = false;
}
