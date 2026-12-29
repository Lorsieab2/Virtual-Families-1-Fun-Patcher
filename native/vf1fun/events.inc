// ---------------------------------------------------------------- Pick an Event (setting PickAnEvent)
// The Virtual Villagers patcher's "Pick Island Event", for Virtual Families' Random Events: the Upgrades menu's
// "Pick an Event..." lists all 71 of the game's events (Email Events and Popup Events, each by the game's own title,
// as the Family History log names them). A picked Popup Event happens as soon as the store's windows close, through
// the game's own path, FireEvent 0x41B360; a picked Email Event arrives on the computer, as the game's own event
// e-mails do, and happens when a family member is dropped on it, through FireEmailEvent 0x41B3A0 (what opening the
// e-mail calls; event_mail.inc). So its dialog, its choices, its effects, the game's two event achievements and the
// Family History record are exactly a natural event's.
//
// How only that one can be chosen: the chooser 0x41B1F0 scans CIslandEvents::mEventList (0x502090, events 1..71)
// and skips an empty entry. For the call every other entry is emptied, then each is put back, so the chooser's own
// rules still apply to the picked event (its CanFire: a Little Visitor needs room for a child, a Talent Scout a
// child...). An event that cannot happen now does not happen and the price is given back; nothing else changes.
//
// The list marks an event that cannot happen now " - not possible right now", from the game's own CanFire, called
// so that it changes nothing (PickProbe), and says what it needs (kPickNeeds, traced from each CanFire). The
// override (VV's, story_override.inc): a ticked box lets the player pick an event the game would not run now when
// what its own code needs is there; such an event is forced only through its own CanFire's answer (ForcedCanFire),
// so its words, choices and effects stay the game's own. Events that need a family member of a kind the family does
// not have, room the game has not got, or that can not be forced safely stay closed (kPickNeeds says which).
//
// The price is Roll the Dice's, $2,000 (free with Free and Guaranteed Cheats), times the Prices slider (sliders.inc).
static void **const IslandEventList = (void **)0x502090;
static const int kIslandEventCount = 71;
// The game builds its event list lazily: CIslandEvents::Get (0x41B170) constructs the one CIslandEvents (0x419EE0,
// which only allocates the 71 events and fills mEventList) on its first call and keeps it at 0x502040. Nothing calls
// it before the first Random Event is drawn, so until then the list is all zeros: Pick an Event listed none of the
// game's events, and the Content Filters and Every Random Event Can Happen were not applied to the first draw. Every
// reader here calls Get first, which builds the list if it is not built yet (the game's own path, once).
static void *const *const IslandEventsInstance = (void *const *)0x502040;
static bool IslandEventListReady() {
    IslandEventsGet();
    return *IslandEventsInstance != 0;
}
static const FireEventFn FireEmailEvent = (FireEventFn)0x41B3A0;
typedef int (__thiscall *EventIntFn)(void *event);
typedef bool (__thiscall *EventBoolFn)(void *event);
static const int EventTitleSlot = 0x08 / 4;   // GetTitle: `mov eax, string id; ret` for all 71 events
static const int EventEmailSlot = 0x14 / 4;   // the e-mail flag: `mov al, 1 / xor al, al; ret` for all 71
static const int EventCanFireSlot = 0x04 / 4; // CanFire: the chooser 0x41B1F0 calls it on every entry

static const int PickAnEventPrice = 2000;
static int PickAnEventCost() { return gFreeCheats ? 0 : SliderPrice(PickAnEventPrice); }   // x the Prices slider

static bool EventIsEmail(void *event) { return ((EventBoolFn)(*(void ***)event)[EventEmailSlot])(event); }

// Every event's title and its string id, read once for a whole list (EventTitlesRead): the chooser's lines compare
// each title with every earlier one, which read the game's string table 2,556 times for one list (71 each now).
static wchar_t gEventTitle[kIslandEventCount + 1][128];
static int gEventTitleId[kIslandEventCount + 1];

static void EventTitlesRead() {
    for (int i = 1; i <= kIslandEventCount; ++i) {
        void *event = IslandEventList[i];
        gEventTitle[i][0] = 0;
        gEventTitleId[i] = 0;
        if (!event) continue;
        gEventTitleId[i] = ((EventIntFn)(*(void ***)event)[EventTitleSlot])(event);
        // GameTextW's result lives only until four more are read
        wcscpy_s(gEventTitle[i], 128, GameTextW(GetString(StringsGet(), gEventTitleId[i]), 120));
    }
}

// "The Earthquake  (Popup Event)", "Subject: Tax Audit  (Email Event)": the title first, so typing a letter in the
// list jumps to the events that start with it (the list box's own way); a title that an earlier event already has
// gets " (2)" (the game has two Electric Bill Corrections, two Tax Audits, two Little Visitors...). The titles as
// EventTitlesRead read them last.
static void EventLabel(int index, wchar_t *out, int cap) {
    void *event = IslandEventList[index];
    out[0] = 0;
    if (!event) return;
    int id = gEventTitleId[index];
    const wchar_t *title = gEventTitle[index];
    int same = 1;
    for (int j = 1; j < index; ++j) {
        if (!IslandEventList[j]) continue;
        if (gEventTitleId[j] == id || wcscmp(gEventTitle[j], title) == 0)
            ++same;
    }
    wchar_t number[16] = L"";
    if (same > 1) swprintf(number, 16, L" (%d)", same);
    swprintf(out, cap, L"%ls%ls  (%ls)", title, number, EventIsEmail(event) ? TR(L"Email Event") : TR(L"Popup Event"));
}

enum { ID_PE_LIST = 760, ID_PE_HEAD, ID_PE_OVERRIDE, ID_PE_DESC };

// More Events (more_events.inc): listed after the game's 71, as list data ME_PICK_BASE + k.
static bool gMoreEventsOn;
static int MoreEventCount();
static bool MeListed(int k);
static void MeLabel(int k, wchar_t *out, int cap);
static void MePlayPicked(int k, void *scene, bool force);
static bool MeIsEmailPick(int k);
static void MeDescribe(int k, wchar_t *out, int cap);
static int MePickState(int k, bool force, wchar_t *why, int cap);   // 1 can happen, 0 not (why)
static void MeNeedsWords(int k, wchar_t *out, int cap);              // what it needs, in words
static bool EvMailQueue(int kind, int index, int cost);   // event_mail.inc: an e-mail waiting on the computer
enum { EV_MAIL_GAME = 1, EV_MAIL_MORE = 2, EV_MAIL_OVERRIDE = 0x100 };   // the kind, | OVERRIDE: picked with it
enum { EV_MAIL_CUSTOM = 3 };   // ... a custom event (custom_events.inc), | its family member (event_mail.inc)
static const int kPickMoreBase = 1000;   // more_events.inc ME_PICK_BASE
static const wchar_t *MeTitle(int k);

// The Family History log's "Event: ..." line for a picked entry (the game's event `index`, or More Events' at
// kPickMoreBase + k): its English title where the translation knows it, and where it shows.
static void PickEventLogLine(int index, wchar_t *out, int cap) {
    out[0] = 0;
    if (index >= kPickMoreBase) {
        int k = index - kPickMoreBase;
        if (k < MoreEventCount())
            swprintf(out, cap, LOG_EN(L"Event: %.120ls (%ls)"), MeTitle(k),
                     MeIsEmailPick(k) ? LOG_EN(L"Email Event") : LOG_EN(L"Popup Event"));
        return;
    }
    if (index < 1 || index > kIslandEventCount || !IslandEventListReady() || !IslandEventList[index]) return;
    void *event = IslandEventList[index];
    int id = ((EventIntFn)(*(void ***)event)[EventTitleSlot])(event);
    wchar_t title[128];
    if (const char *english = GameEnglish(id)) MultiByteToWideChar(1252, 0, english, -1, title, 128);
    else wcscpy_s(title, 128, GameTextW(GetString(StringsGet(), id), 120));
    title[127] = 0;
    swprintf(out, cap, LOG_EN(L"Event: %ls (%ls)"), title,
             EventIsEmail(event) ? LOG_EN(L"Email Event") : LOG_EN(L"Popup Event"));
}

// A bought event that cannot happen before anything was charged: no money is said to be "given back".
static void NothingChargedMessage() {
    Message(GameWindow(), TR(L"That event can't happen right now, so nothing happened. No money has been deducted."));
}

// The refund message, the same in Virtual Families 1 and 2 (the shared spec, 2026-12-11). A free pick (Free and
// Guaranteed Cheats) took nothing, so it says "No money has been deducted" (VV: "No tech points have been deducted"), never "Your $0 was given back".
static void GivenBackMessage(int cost) {
    if (cost <= 0) { NothingChargedMessage(); return; }
    wchar_t s[200];
    swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
    Message(GameWindow(), s);
}

// ---- the Family History records
// Every Pick an Event purchase is a record (the owner, 2026-12-06: everything is logged), with VV's words:
//   Purchase made       picked and paid: Item / Event / Price / Charged / Override: on (when used) / Changed by
//   Purchase cancelled  Cancel, Esc or the X on the picker, Cancel on the price question
//   Purchase refused    not enough money, or it could not happen now before anything was charged
//   Purchase refunded   charged, then it could not happen: the same money given back
// A reason is a plain sentence (VV's pl_reason_line): no reader parses these lines, so the label is "Reason:"
// (Roll the Dice, Custom Events and Choose Time Skip Amount keep LogPurchase's "How:").
enum { PURCHASE_MADE = 3 };
static void LogPickLines(int what, const wchar_t *detail, int price, const wchar_t *reason, bool overrideOn) {
    if (!LogOn() || !LogsRecord) return;
    static const wchar_t *const kinds[] = { LOG_EN(L"Purchase cancelled"), LOG_EN(L"Purchase refused"),
                                            LOG_EN(L"Purchase refunded"), LOG_EN(L"Purchase made") };
    wchar_t lines[1024], line[400];
    swprintf(lines, 1024, LOG_EN(L"Item: %ls\n"), LOG_EN(L"Pick an Event"));
    if (detail && detail[0]) {
        swprintf(line, 400, L"%.380ls\n", detail);
        wcsncat_s(lines, 1024, line, _TRUNCATE);
    }
    if (what == PURCHASE_MADE)
        swprintf(line, 400, LOG_EN(L"Price: $%d\nCharged: $%d\n"), price, price);
    else if (what == PURCHASE_REFUNDED && price > 0)
        swprintf(line, 400, LOG_EN(L"Price: $%d\nCharged: $%d, given back\n"), price, price);
    else
        swprintf(line, 400, LOG_EN(L"Price: $%d\nCharged: nothing\n"), price);
    wcsncat_s(lines, 1024, line, _TRUNCATE);
    if (overrideOn) wcsncat_s(lines, 1024, LOG_EN(L"Override: on\n"), _TRUNCATE);
    if (what == PURCHASE_MADE) {
        swprintf(line, 400, LOG_EN(L"Changed by: %ls\n"), LOG_EN(L"Pick an Event"));
    } else {
        swprintf(line, 400, LOG_EN(L"Reason: %.380ls\n"), reason);
    }
    wcsncat_s(lines, 1024, line, _TRUNCATE);
    LogsRecord(kinds[what], -1, lines);
}

static void LogPick(int what, int index, int price, const wchar_t *reason, bool overrideOn = false) {
    wchar_t line[200];
    PickEventLogLine(index, line, 200);
    LogPickLines(what, line, price, reason, overrideOn);
}

// Before the picker opens (VV's order): a family that cannot pay is told so and nothing opens.
static bool PickAffordable(HWND owner) {
    int cost = PickAnEventCost();
    if (CurrentMoney() >= (float)cost) return true;
    double money = (double)CurrentMoney();
    long long have = (long long)money;           // whole dollars, rounded down (as floor, without the C runtime's)
    if ((double)have > money) --have;
    wchar_t s[200], reason[200];
    swprintf(s, 200, TR(L"This costs $%d, and your family has $%lld."), cost, have);
    MessageTitled(owner, s, TR(L"Not enough money"), MB_OK | MB_ICONINFORMATION);
    swprintf(reason, 200, LOG_EN(L"This costs $%d, and your family has $%lld."), cost, have);
    LogPick(PURCHASE_REFUSED, 0, cost, reason);
    return false;
}

// ---- what each event needs (traced from its CanFire in the executable; tests/test_pick_an_event_override.py
// checks the trace against the executable and the emulated events)
// The kinds (VV's): PN_ALWAYS its CanFire is always true; PN_OVERRIDE the override may force it (when `forceMember`,
// only with the family member its own code chose); PN_KIND it needs a family member of a kind the family has not got;
// PN_ROOM room the game has not got; PN_UNSAFE it can not be forced safely. `member`: its own code goes on to use the
// family member its CanFire chose (event +4) even when CanFire answers true without one (#65, #66, #69 dereference
// it), so it is not possible without one. `needs` finishes "it needs ...".
enum { PN_ALWAYS, PN_OVERRIDE, PN_KIND, PN_ROOM, PN_UNSAFE };
struct PickNeed { unsigned char kind; bool member, forceMember; const wchar_t *needs; };
#define PN_JOB TR_N(L"a family member at home with a job (not one expecting a baby)")
#define PN_JOB_PARENT TR_N(L"a family member at home with a job")
static const PickNeed kPickNeeds[kIslandEventCount + 1] = {
    { PN_ALWAYS, false, false, 0 },
    /*  1 Secret Admirer */ { PN_OVERRIDE, false, true,
                              TR_N(L"just one person in the family, at home with a job (not one expecting a baby)") },
    /*  2 */ { PN_ALWAYS, false, false, 0 }, /*  3 */ { PN_ALWAYS, false, false, 0 },
    /*  4 Funny (spam) */ { PN_UNSAFE, false, false, TR_N(L"the Every Random Event Can Happen patch") },
    /*  5 */ { PN_KIND, false, false, PN_JOB }, /*  6 */ { PN_KIND, false, false, PN_JOB },
    /*  7 */ { PN_KIND, false, false, PN_JOB }, /*  8 */ { PN_KIND, false, false, PN_JOB },
    /*  9 */ { PN_KIND, false, false, PN_JOB }, /* 10 */ { PN_KIND, false, false, PN_JOB },
    /* 11 */ { PN_KIND, false, false, PN_JOB },
    /* 12 spam */ { PN_OVERRIDE, false, false, TR_N(L"no Anti-spam Software on the computer") },
    /* 13 */ { PN_OVERRIDE, false, false, TR_N(L"no Anti-spam Software on the computer") },
    /* 14 */ { PN_OVERRIDE, false, false, TR_N(L"no Anti-spam Software on the computer") },
    /* 15 */ { PN_OVERRIDE, false, false, TR_N(L"no Anti-spam Software on the computer") },
    /* 16 */ { PN_KIND, false, false, PN_JOB }, /* 17 */ { PN_KIND, false, false, PN_JOB },
    /* 18 */ { PN_KIND, false, false, PN_JOB }, /* 19 */ { PN_ALWAYS, false, false, 0 },
    /* 20 Weather Machine */ { PN_UNSAFE, false, false, TR_N(L"the weather the game's own test asks for") },
    /* 21 hammock */ { PN_UNSAFE, false, false, TR_N(L"no hammock in the yard yet") },
    /* 22 */ { PN_ALWAYS, false, false, 0 }, /* 23 */ { PN_ALWAYS, false, false, 0 },
    /* 24 */ { PN_ALWAYS, false, false, 0 },
    /* 25 Rebate */ { PN_OVERRIDE, false, false, TR_N(L"a TV in the house") },
    /* 26 Rebate */ { PN_OVERRIDE, false, false, TR_N(L"a TV in the house") },
    /* 27 */ { PN_ALWAYS, false, false, 0 }, /* 28 */ { PN_ALWAYS, false, false, 0 },
    /* 29 */ { PN_ALWAYS, false, false, 0 }, /* 30 */ { PN_ALWAYS, false, false, 0 },
    /* 31 */ { PN_ALWAYS, false, false, 0 }, /* 32 */ { PN_ALWAYS, false, false, 0 },
    /* 33 */ { PN_ALWAYS, false, false, 0 }, /* 34 */ { PN_ALWAYS, false, false, 0 },
    /* 35 */ { PN_ALWAYS, false, false, 0 },
    /* 36 NCA */ { PN_OVERRIDE, false, false, TR_N(L"a family member at home without a job, or a baby on the way") },
    /* 37 Earthquake */ { PN_UNSAFE, false, false, TR_N(L"something in the house the earthquake can damage") },
    /* 38 NAS */ { PN_OVERRIDE, false, false, TR_N(L"weeds in the yard") },
    /* 39 Birdwatcher */ { PN_OVERRIDE, false, false, TR_N(L"a Birdhouse in the yard") },
    /* 40 */ { PN_ALWAYS, false, false, 0 }, /* 41 */ { PN_ALWAYS, false, false, 0 },
    /* 42 TV Night */ { PN_UNSAFE, false, false, TR_N(L"a TV for TV night") },
    /* 43 BBQ */ { PN_UNSAFE, false, false, TR_N(L"a grill in the yard") },
    /* 44 */ { PN_ALWAYS, false, false, 0 },
    /* 45 Photo Contest */ { PN_OVERRIDE, false, false, TR_N(L"at least two people in the family") },
    /* 46 */ { PN_ALWAYS, false, false, 0 }, /* 47 */ { PN_ALWAYS, false, false, 0 },
    /* 48 */ { PN_ALWAYS, false, false, 0 },
    /* 49 Little Visitor */ { PN_ROOM, false, false, TR_N(L"room for one more child in the family") },
    /* 50 Little Visitor */ { PN_ROOM, false, false, TR_N(L"room for one more child in the family") },
    /* 51 package */ { PN_ROOM, false, false, TR_N(L"a free place in the item tray") },
    /* 52 */ { PN_ROOM, false, false, TR_N(L"a free place in the item tray") },
    /* 53 */ { PN_ROOM, false, false, TR_N(L"a free place in the item tray") },
    /* 54 */ { PN_ALWAYS, false, false, 0 },
    /* 55 Scratch-Off */ { PN_UNSAFE, false, false, TR_N(L"more than $21") },
    /* 56 Wrong Address */ { PN_UNSAFE, false, false, TR_N(L"$99 or more, and not to own the item it brings yet") },
    /* 57 Delivery Truck */ { PN_UNSAFE, false, false, TR_N(L"not to own the item it brings yet") },
    /* 58 Talent Scout */ { PN_KIND, false, false, TR_N(L"a child under 14 at home") },
    /* 59 Talent Scout */ { PN_KIND, false, false, TR_N(L"a child under 14 at home") },
    /* 60 */ { PN_ALWAYS, false, false, 0 }, /* 61 */ { PN_ALWAYS, false, false, 0 },
    /* 62 */ { PN_ALWAYS, false, false, 0 },
    /* 63 Collector */ { PN_UNSAFE, false, false, TR_N(L"a collectible the collector can buy") },
    /* 64 */ { PN_ALWAYS, false, false, 0 },
    /* 65 Career Training */ { PN_UNSAFE, true, false, TR_N(L"a family member at home with a job, and more than $255") },
    /* 66 Trainer */ { PN_UNSAFE, true, false, TR_N(L"a family member at home with a job, and more than $5") },
    /* 67 */ { PN_ALWAYS, false, false, 0 }, /* 68 */ { PN_ALWAYS, false, false, 0 },
    /* 69 Career Change */ { PN_KIND, true, false, PN_JOB_PARENT },
    /* 70 Rare Bird */ { PN_UNSAFE, false, false, TR_N(L"no Birdhouse in the yard yet") },
    /* 71 Fund-raiser */ { PN_KIND, true, false, PN_JOB_PARENT },
};

// Event #4's entry: with Every Random Event Can Happen applied it is a spam e-mail like 12 to 15 (the code below).
// gEveryEventDone: the patch was tried (once); gEveryEventApplied: its vtable swap was made. Only the second makes #4 a
// spam e-mail here: a swap refused (a game this DLL does not know) leaves #4 one that can never be forced.
static bool gEveryEventDone, gEveryEventApplied;
static PickNeed PickNeedOf(int index) {
    if (index == 4 && gEveryEventApplied) return kPickNeeds[12];
    return kPickNeeds[index];
}

// ---- the game's own CanFire, called so that it changes nothing
// CanFire is not a pure test: most write the family member they chose to event +4 (The Collector also its offer to
// +8); their 0x48A500 and 0x403650 draw from the C runtime's rand (the seed at _getptd()+0x14, 0x498BD8); #55, #56,
// #65 and #66 bring the bank's interest up to date (CMoney::UpdateInterest 0x422830: the money and its day at
// Money+4), which reads the game clock (0x422320, the CGameTime at 0x50C5D0; the start time at 0x4E9230). The probe
// keeps each of those, sets the interest's day to its largest value (0x422830 then pays nothing: `cmp eax, [edi+4];
// jbe`), asks, and puts every one back, so the game is exactly as before (tests/test_pick_an_event_override.py
// compares all of the game's memory before and after, for every event). `member` gets event +4 as CanFire left it.
typedef void *(__cdecl *GamePtdFn)();
static const GamePtdFn GamePtd = (GamePtdFn)0x49D9E5;          // the game's own _getptd
static unsigned char *const GameClock = (unsigned char *)0x50C5D0;   // GameStartTime 0x4E9230: features.inc
static bool PickProbe(void *event, void **member) {
    unsigned char keptEvent[16], keptClock[0x40], keptStart[8];
    memcpy(keptEvent, event, sizeof keptEvent);
    memcpy(keptClock, GameClock, sizeof keptClock);
    memcpy(keptStart, GameStartTime, sizeof keptStart);
    unsigned *seed = (unsigned *)((unsigned char *)GamePtd() + 0x14);
    unsigned keptSeed = *seed;
    unsigned *day = (unsigned *)((unsigned char *)Money + 4);
    unsigned keptDay = *day;
    float keptMoney = *(float *)Money;
    *day = 0xFFFFFFFFu;
    bool can = ((EventBoolFn)(*(void ***)event)[EventCanFireSlot])(event);
    if (member) *member = *(void **)((unsigned char *)event + 4);
    *day = keptDay;
    *(float *)Money = keptMoney;
    *seed = keptSeed;
    memcpy(GameStartTime, keptStart, sizeof keptStart);
    memcpy(GameClock, keptClock, sizeof keptClock);
    memcpy(event, keptEvent, sizeof keptEvent);
    return can;
}

// Whether the game's event `index` can happen now: 1 yes, 0 not now, and with `force` (the override) 1 when the
// override can make it happen. `why` (when given) gets the sentence the picker shows after "Not possible right
// now: " / "Not possible even with the override: ".
static int PickEventState(int index, bool force, wchar_t *why, int cap) {
    if (why) why[0] = 0;
    void *event = IslandEventList[index];
    if (!event) return 0;
    PickNeed need = PickNeedOf(index);
    void *member = 0;
    bool can = PickProbe(event, &member);
    if (can && need.member && !member) can = false;
    if (can) return 1;
    const wchar_t *needs = need.needs ? need.needs : PN_JOB;
    if (force && need.kind == PN_OVERRIDE && (!need.forceMember || member)) return 1;
    if (!why) return 0;
    if (force && need.kind == PN_OVERRIDE)               // its own code still needs the family member it chooses
        swprintf(why, cap, TR(L"it needs %ls."), TR(PN_JOB));
    else if (force && need.kind == PN_UNSAFE)
        swprintf(why, cap, TR(L"it can not be forced safely: it needs %ls."), Tr(needs));
    else
        swprintf(why, cap, TR(L"it needs %ls."), Tr(needs));
    return 0;
}

// ---- forcing a picked event (the override)
// For the one call that fires it, the picked event gets a copy of its vtable whose CanFire is ForcedCanFire: the
// game's own CanFire runs first (it chooses the family member its event uses, as always), then the answer is the
// game's, or, with the override, true when the event is one the override may force and what its code needs is
// there. Nothing else of the event changes; the vtable is put back right after (the executable is never changed).
// ForcedCanFire also keeps #65, #66, #69 and #71 from happening without the family member their code uses.
static const int kEventVtableSlots = 17;   // every event's vtable: 17 entries (0x4B45E4...)
static void *gForcedVtable[kEventVtableSlots];
static void **gForcedOriginal;
static int gForcedIndex;
static bool gForcedOverride;
static bool __fastcall ForcedCanFire(void *self, void *) {
    bool can = ((EventBoolFn)gForcedOriginal[EventCanFireSlot])(self);
    PickNeed need = PickNeedOf(gForcedIndex);
    void *member = *(void **)((unsigned char *)self + 4);
    if (can && need.member && !member) return false;
    if (can) return true;
    return gForcedOverride && need.kind == PN_OVERRIDE && (!need.forceMember || member);
}

// The game's event `index` alone, through the game's own path (FireEvent, or FireEmailEvent for an e-mail), with
// every other entry of the event list emptied for the one call and put back right after. False when it cannot
// happen now.
static bool FireOnlyEvent(void *scene, int index, bool force) {
    if (index < 1 || index > kIslandEventCount || !IslandEventListReady() || !IslandEventList[index]) return false;
    void *kept[kIslandEventCount + 1];
    for (int i = 1; i <= kIslandEventCount; ++i) {
        kept[i] = IslandEventList[i];
        if (i != index) IslandEventList[i] = 0;
    }
    void *event = kept[index];
    void **vtable = *(void ***)event;
    for (int k = 0; k < kEventVtableSlots; ++k) gForcedVtable[k] = vtable[k];
    gForcedVtable[EventCanFireSlot] = (void *)&ForcedCanFire;
    gForcedOriginal = vtable;
    gForcedIndex = index;
    gForcedOverride = force;
    *(void ***)event = gForcedVtable;
    bool email = EventIsEmail(event);
    bool fired = (email ? FireEmailEvent : FireEvent)(IslandEventsGet(), scene);
    *(void ***)event = vtable;
    gForcedOverride = false;
    for (int i = 1; i <= kIslandEventCount; ++i)
        IslandEventList[i] = kept[i];
    return fired;
}

// ---- the picker
// The Virtual Villagers patcher's Pick Island Event (VVFP repository native/vvfp_story_upgrades/
// story_outcomes_ui.inc chooser_dialog): the heading, the list on the left, the picked entry described on the right,
// the override box, OK and Cancel. Resizable (resizable.inc), never smaller than it opens.
static struct {
    bool override;                              // the box (unticked each time the picker opens)
    signed char state[kIslandEventCount + 1][2];   // [strict, with the override]: 1 possible, 0 not, -1 not asked
    signed char more[64][2];
} gPick;

static bool PickRowIsMore(int index) { return index >= kPickMoreBase && index - kPickMoreBase < MoreEventCount(); }

// 1 when entry `index` can be picked now (with the box as it is), else 0; `why` as PickEventState's.
static int PickRowState(int index, bool force, wchar_t *why, int cap) {
    if (PickRowIsMore(index)) {
        int k = index - kPickMoreBase;
        if (why || k >= 64 || gPick.more[k][force] < 0) {
            int s = MePickState(k, force, why, cap);
            if (k < 64) gPick.more[k][force] = (signed char)s;
            return s;
        }
        return gPick.more[k][force];
    }
    if (index < 1 || index > kIslandEventCount) return 0;
    if (why || gPick.state[index][force] < 0) {
        int s = PickEventState(index, force, why, cap);
        gPick.state[index][force] = (signed char)s;
        return s;
    }
    return gPick.state[index][force];
}

// The list's line: the label, then " - not possible right now" or " (only with the override)".
static void PickRowLabel(int index, wchar_t *out, int cap) {
    if (PickRowIsMore(index)) MeLabel(index - kPickMoreBase, out, cap);
    else EventLabel(index, out, cap);
    if (!out[0]) return;
    if (!PickRowState(index, false, 0, 0))
        wcsncat_s(out, cap, PickRowState(index, gPick.override, 0, 0) ? TR(L" (only with the override)")
                                                                      : TR(L" - not possible right now"), _TRUNCATE);
}

static void PickFillList(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_PE_LIST);
    int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    int keep = row < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, row, 0);
    SendMessageW(list, WM_SETREDRAW, FALSE, 0);   // filled in one go, then drawn once
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    int select = 0;
    for (int i = 1; i <= kIslandEventCount; ++i) {
        wchar_t line[300];
        PickRowLabel(i, line, 300);
        if (!line[0]) continue;
        int at = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        if (at >= 0) SendMessageW(list, LB_SETITEMDATA, at, i);
        if (i == keep && at >= 0) select = at;
    }
    for (int k = 0; gMoreEventsOn && k < MoreEventCount(); ++k) {
        if (!MeListed(k)) continue;   // the Content Filters keep it out, as a filtered game event
        wchar_t line[300];
        PickRowLabel(kPickMoreBase + k, line, 300);
        int at = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        if (at >= 0) SendMessageW(list, LB_SETITEMDATA, at, kPickMoreBase + k);
        if (kPickMoreBase + k == keep && at >= 0) select = at;
    }
    SendMessageW(list, WM_SETREDRAW, TRUE, 0);
    InvalidateRect(list, 0, TRUE);
    SendMessageW(list, LB_SETCURSEL, select, 0);
}

static int PickSelected(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_PE_LIST);
    int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    return row < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, row, 0);
}

// What entry `index` needs, in words ("Normally not possible right now (it needs ...)").
static const wchar_t *PickNeedsWords(int index) {
    static wchar_t words[400];
    if (PickRowIsMore(index)) {
        MeNeedsWords(index - kPickMoreBase, words, 400);
        return words;
    }
    PickNeed need = PickNeedOf(index);
    return Tr(need.needs ? need.needs : PN_JOB);
}

// The right pane: the entry (what it is, where it shows, its price, its words), then why it can not happen now, or
// that the override makes it happen; OK only on an entry that can be picked.
static void PickEventDescribe(HWND dlg) {
    int index = PickSelected(dlg);
    bool more = PickRowIsMore(index);
    static wchar_t text[8192];
    text[0] = 0;
    bool open = false;
    if (more || (index >= 1 && index <= kIslandEventCount && IslandEventList[index])) {
        wchar_t line[600];
        if (more) MeLabel(index - kPickMoreBase, line, 600);
        else EventLabel(index, line, 600);
        wcsncat_s(text, 8192, line, _TRUNCATE);
        wcsncat_s(text, 8192, L"\r\n\r\n", _TRUNCATE);
        bool email = more ? MeIsEmailPick(index - kPickMoreBase) : EventIsEmail(IslandEventList[index]);
        wcsncat_s(text, 8192,
                  email ? TR(L"Where: an Email Event arrives on the family computer. Drop a family member on it to "
                             L"read it.")
                        : TR(L"Where: it pops up in the game's own Random Event popup as soon as the Upgrades menu is "
                             L"closed."),
                  _TRUNCATE);
        wcsncat_s(text, 8192, L"\r\n", _TRUNCATE);
        swprintf(line, 600, TR(L"Price: $%d. If it can't happen now, nothing happens and your money is given back."),
                 PickAnEventCost());
        wcsncat_s(text, 8192, line, _TRUNCATE);
        wcsncat_s(text, 8192, L"\r\n\r\n", _TRUNCATE);
        if (more) {
            wcsncat_s(text, 8192, TR(L"From More Events."), _TRUNCATE);
            wcsncat_s(text, 8192, L"\r\n\r\n", _TRUNCATE);
            static wchar_t words[4096];
            MeDescribe(index - kPickMoreBase, words, 4096);
            wcsncat_s(text, 8192, words, _TRUNCATE);
        } else {
            wcsncat_s(text, 8192, TR(L"One of the game's own Random Events: its words, answers and effects are the "
                                     L"game's own."), _TRUNCATE);
        }
        wchar_t why[600];
        if (PickRowState(index, false, why, 600)) {
            open = true;
        } else if (gPick.override && PickRowState(index, true, 0, 0)) {
            open = true;
            swprintf(line, 600, TR(L"Normally not possible right now (it needs %ls). With the override it happens "
                                   L"anyway, with the family members your family has: it may not make story sense, "
                                   L"and its effects happen."), PickNeedsWords(index));
            wcsncat_s(text, 8192, L"\r\n\r\n", _TRUNCATE);
            wcsncat_s(text, 8192, line, _TRUNCATE);
        } else {
            if (gPick.override) PickRowState(index, true, why, 600);
            swprintf(line, 600, gPick.override ? TR(L"Not possible even with the override: %ls")
                                                : TR(L"Not possible right now: %ls"), why);
            wcsncat_s(text, 8192, L"\r\n\r\n", _TRUNCATE);
            wcsncat_s(text, 8192, line, _TRUNCATE);
        }
    }
    SetDlgItemTextW(dlg, ID_PE_DESC, text);
    EnableWindow(GetDlgItem(dlg, IDOK), open);
}

// OK (or a double-click on an entry that can be picked): the price question, then the pick waits for the Upgrades
// menu to close. True when it was bought.
static bool PickChosen(HWND dlg) {
    int index = PickSelected(dlg);
    bool more = PickRowIsMore(index);
    if (!more && (index < 1 || index > kIslandEventCount || !IslandEventList[index])) return false;
    bool strict = PickRowState(index, false, 0, 0) != 0;
    if (!strict && !(gPick.override && PickRowState(index, true, 0, 0))) return false;   // OK is off there
    bool over = !strict;                       // picked only because the override is ticked
    int cost = PickAnEventCost();
    const wchar_t *title = more ? Tr(MeTitle(index - kPickMoreBase)) : gEventTitle[index];
    wchar_t s[600], ask[400];                  // VV's Pick Island Event: a blank line, then "Press OK..." (CR LF)
    swprintf(ask, 400, TR(L"Do you want to buy Pick an Event (%ls) for $%d?"), title, cost);
    _snwprintf_s(s, 600, _TRUNCATE, L"%ls\r\n\r\n%ls", ask, TR(L"Press OK to confirm, or Cancel."));
    if (MessageTitled(dlg, s, TR(L"Pick an Event"), MB_OKCANCEL | MB_ICONQUESTION) != IDOK) {
        LogPick(PURCHASE_CANCELLED, index, cost, LOG_EN(L"Cancel was pressed on the price question."), over);
        return false;
    }
    gPickPending = index;
    gPickOverride = over;
    swprintf(s, 600, TR(L"%ls is on its way."), title);
    MessageTitled(dlg, s, TR(L"Pick an Event"), MB_OK | MB_ICONINFORMATION);
    return true;
}

static INT_PTR CALLBACK PickEventProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        IslandEventListReady();   // the game's 71 events, even before its first Random Event
        EventTitlesRead();        // once for the whole list
        memset(&gPick, 0xFF, sizeof gPick);   // every entry asked afresh at each opening
        gPick.override = false;               // the override is off each time the picker opens (VV's)
        CheckDlgButton(dlg, ID_PE_OVERRIDE, BST_UNCHECKED);
        PickFillList(dlg);
        PickEventDescribe(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == ID_PE_LIST && HIWORD(wp) == LBN_SELCHANGE) {
            PickEventDescribe(dlg);
        } else if (LOWORD(wp) == ID_PE_OVERRIDE && HIWORD(wp) == BN_CLICKED) {
            bool on = IsDlgButtonChecked(dlg, ID_PE_OVERRIDE) == BST_CHECKED;
            // the override's warning: the shared spec's words (VV's OV_WARNING with "event" and "family member")
            if (on && MessageTitled(dlg, TR(L"With the override ticked you can pick events the game would not run "
                                            L"right now. Such an event happens anyway, with the family members your "
                                            L"family has: it may not make story sense, and its effects (money lost, "
                                            L"items damaged, a family member's job changed, and so on) happen as the "
                                            L"event says.\n\nEvents that are truly impossible (no family member "
                                            L"the event's own code needs, or no room left in the game's records) "
                                            L"stay closed.\n\nPress OK to turn the override on, or Cancel."),
                                    TR(L"Pick an Event"), MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2) != IDOK) {
                CheckDlgButton(dlg, ID_PE_OVERRIDE, BST_UNCHECKED);   // Cancel: the box unticked again
                on = false;
            }
            if (on != gPick.override) {
                gPick.override = on;
                PickFillList(dlg);
                PickEventDescribe(dlg);
            }
        } else if (LOWORD(wp) == IDOK || (LOWORD(wp) == ID_PE_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            if (IsWindowEnabled(GetDlgItem(dlg, IDOK)) && PickChosen(dlg))
                EndDialog(dlg, 1);   // the Upgrades menu closes too: the event shows the game's own dialog
        } else if (LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);   // Cancel, Esc: nothing picked, nothing charged, no message
            LogPick(PURCHASE_CANCELLED, 0, PickAnEventCost(), LOG_EN(L"The picker was closed with Cancel or Esc."));
        }
        return TRUE;
    case WM_CLOSE:                                       // the X: the same as Cancel
        EndDialog(dlg, 0);
        LogPick(PURCHASE_CANCELLED, 0, PickAnEventCost(), LOG_EN(L"The picker was closed with the window's X."));
        return TRUE;
    }
    return FALSE;
}

// The picker's window: resizable first (resizable.inc), then the picker.
static INT_PTR CALLBACK PickEventWindowProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    INT_PTR handled;
    if (ResizeHook(dlg, msg, wp, lp, &handled)) return handled;
    return PickEventProc(dlg, msg, wp, lp);
}

static Template &PickEventTemplate() {
    static Template t;
    const DWORD box = ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP;
    t.Begin(TR_N(L"Pick an Event"), 440, 262);
    t.Item(STATIC, SS_LEFT, 8, 6, 424, 10, ID_PE_HEAD, TR_N(L"Choose the event that will happen next:"));
    // a wrapping list (resizable.inc, VV's): every entry in full, on as many lines as it needs
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | LBS_NOINTEGRALHEIGHT | LBS_OWNERDRAWVARIABLE | LBS_HASSTRINGS |
           WS_VSCROLL | WS_BORDER | WS_TABSTOP, 8, 18, 206, 200, ID_PE_LIST, L"");
    t.Item(EDIT, box, 220, 18, 212, 200, ID_PE_DESC, L"");
    t.Item(BUTTON, BS_AUTOCHECKBOX | WS_TABSTOP, 8, 224, 424, 12, ID_PE_OVERRIDE,
           TR_N(L"Override: allow events that are normally not possible"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 306, 242, 60, 14, IDOK, TR_N(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 372, 242, 60, 14, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

// True when an event was picked (the Upgrades menu then closes).
static bool ShowPickEvent(HWND owner) {
    return DialogBoxIndirectParamW(Module, PickEventTemplate().Get(), owner, PickEventWindowProc, 0) == 1;
}

// After the store's windows have closed: the picked event, paid now ("Purchase made"). A Popup Event happens at once
// (FireOnlyEvent); an Email Event waits on the computer, as the game's own event e-mails do (event_mail.inc), and
// happens, through the same path, when a family member is dropped on the computer. One that cannot happen is given
// back ("Purchase refunded").
static void FirePickedEvent(void *scene, int index) {
    bool over = gPickOverride;
    gPickOverride = false;
    if (index >= kPickMoreBase) { MePlayPicked(index - kPickMoreBase, scene, over); return; }   // More Events
    if (index < 1 || index > kIslandEventCount || !IslandEventListReady() || !IslandEventList[index]) return;
    int cost = PickAnEventCost();
    MoneyAdjust(Money, (float)-cost, false);
    LogPick(PURCHASE_MADE, index, cost, 0, over);
    if (EventIsEmail(IslandEventList[index])) {
        if (!EvMailQueue(EV_MAIL_GAME | (over ? EV_MAIL_OVERRIDE : 0), index, cost)) {
            MoneyAdjust(Money, (float)cost, false);
            LogPick(PURCHASE_REFUNDED, index, cost, LOG_EN(L"Its e-mail could not be put on the computer."), over);
            GivenBackMessage(cost);
        }
        return;
    }
    if (!FireOnlyEvent(scene, index, over)) {
        MoneyAdjust(Money, (float)cost, false);
        LogPick(PURCHASE_REFUNDED, index, cost, LOG_EN(L"It could not happen now."), over);
        GivenBackMessage(cost);
    } else {
        LogFamilyEvent(LOGS_PICK_EVENT, -1, -1);   // after the event it fired (its price is on Purchase made)
    }
}

// ---------------------------------------------------------------- Every Random Event Can Happen (EveryEventCanHappen)
// The Virtual Villagers Fun Patcher's "Every Island Event Can Happen" (off by default; Owner's Defaults and Select
// All Patches tick it). Virtual Families 1 has no technology levels; the one Random Event its game switches off is #4,
// the spam e-mail "Funny" (CEventTheSpam1, vtable 0x4B4714): its CanFire (vtable +4) and its e-mail flag (+0x14) are
// both the shared `xor al, al; ret` 0x417380, so the chooser 0x41B1F0 never picks it (and it would not be an e-mail).
// The owner (2026-12-03): with this on, it comes like the other spam e-mails (12 to 15). The event gets its own copy
// of its vtable (17 slots, 0x4B4714..0x4B4754) with their CanFire 0x417C30 (not once the Anti-spam Software is
// installed: game state +0x1CC == 1) and their e-mail flag 0x417FE0 (`mov al, 1; ret`). Its title (string 0x515),
// text (0x514), award (0x417670: none) and ImpactGame (0x418430: MoneyAdjust by that award, $0) stay the game's own.
// The executable is not changed, its vtable included: only the event's vtable pointer, in the event list the game
// builds (IslandEventListReady) and never saves. Every address is checked first; anything unexpected leaves the event as it is.
static const unsigned SpamFunnyVtable = 0x4B4714u;
static const int SpamFunnyIndex = 4, SpamFunnySlots = 17;
static void *gSpamFunnyVtable[SpamFunnySlots];
static bool gEveryEventOn;   // gEveryEventDone: above

static void ReadEveryEventCanHappen() { gEveryEventOn = SettingOn(L"EveryEventCanHappen", false); }

// At startup (and, until it is done, every frame), with the game's event list built first.
static void ApplyEveryEventCanHappen() {
    if (!gEveryEventOn || gEveryEventDone || !IslandEventListReady()) return;
    void *event = IslandEventList[SpamFunnyIndex];
    if (!event) return;                         // not the list this DLL knows
    gEveryEventDone = true;
    static const unsigned char returnFalse[] = { 0x32, 0xC0, 0xC3 };                            // xor al, al; ret
    static const unsigned char returnTrue[] = { 0xB0, 0x01, 0xC3 };                             // mov al, 1; ret
    static const unsigned char spamCanFire[] = { 0xE8, 0x2B, 0xBA, 0x00, 0x00, 0x80, 0xB8, 0xCC, 0x01, 0x00, 0x00,
                                                 0x01, 0x0F, 0x95, 0xC0, 0xC3 };  // GameState()->+0x1CC != 1
    void **vtable = *(void ***)event;
    if ((unsigned)vtable != SpamFunnyVtable) return;
    if ((unsigned)vtable[EventCanFireSlot] != 0x417380u || (unsigned)vtable[EventEmailSlot] != 0x417380u) return;
    if (!BytesAre(0x417380u, returnFalse, sizeof returnFalse) || !BytesAre(0x417FE0u, returnTrue, sizeof returnTrue) ||
        !BytesAre(0x417C30u, spamCanFire, sizeof spamCanFire))
        return;
    for (int k = 0; k < SpamFunnySlots; ++k) gSpamFunnyVtable[k] = vtable[k];
    gSpamFunnyVtable[EventCanFireSlot] = (void *)0x417C30u;
    gSpamFunnyVtable[EventEmailSlot] = (void *)0x417FE0u;
    *(void ***)event = gSpamFunnyVtable;
    gEveryEventApplied = true;
}
