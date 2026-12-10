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
// There is no override: an event is never forced past its own CanFire.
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
    swprintf(out, cap, L"%s%s  (%s)", title, number, EventIsEmail(event) ? TR(L"Email Event") : TR(L"Popup Event"));
}

enum { ID_PE_LIST = 760, ID_PE_GO, ID_PE_NOTE, ID_PE_DESC };

// More Events (more_events.inc): listed after the game's 71, as list data ME_PICK_BASE + k.
static bool gMoreEventsOn;
static int MoreEventCount();
static bool MeListed(int k);
static void MeLabel(int k, wchar_t *out, int cap);
static void MePlayPicked(int k, void *scene);
static bool MeIsEmailPick(int k);
static void MeDescribe(int k, wchar_t *out, int cap);
static bool EvMailQueue(int kind, int index, int cost);   // event_mail.inc: an e-mail waiting on the computer
enum { EV_MAIL_GAME = 1, EV_MAIL_MORE = 2 };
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
    Message(GameWindow(), TR(L"That event can't happen right now, so nothing happened. Nothing was charged."));
}

static void LogPick(int what, int index, int price, const wchar_t *how) {
    wchar_t line[200];
    PickEventLogLine(index, line, 200);
    LogPurchase(what, LOG_EN(L"Pick an Event"), line, price, how);
}

// The Virtual Villagers patcher's Pick Island Event (VVFP-ref origin/main native/vvfp_story_upgrades/
// vvfp_story_upgrades.rc, dialog 301): the list on the left, the picked entry described on the right (what it is,
// where it shows, its price; a More Events event's first words), Pick This Event and Cancel.
static void PickEventDescribe(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_PE_LIST);
    int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    int index = row < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, row, 0);
    bool more = index >= kPickMoreBase && index - kPickMoreBase < MoreEventCount();
    static wchar_t text[8192];
    text[0] = 0;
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
    }
    SetDlgItemTextW(dlg, ID_PE_DESC, text);   // nothing picked: Pick This Event does nothing (its own check)
}

static INT_PTR CALLBACK PickEventProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        HWND list = GetDlgItem(dlg, ID_PE_LIST);
        IslandEventListReady();   // the game's 71 events, even before its first Random Event
        EventTitlesRead();        // once for the whole list
        SendMessageW(list, WM_SETREDRAW, FALSE, 0);   // filled in one go, then drawn once
        for (int i = 1; i <= kIslandEventCount; ++i) {
            wchar_t line[200];
            EventLabel(i, line, 200);
            if (!line[0]) continue;
            int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
            if (row >= 0) SendMessageW(list, LB_SETITEMDATA, row, i);
        }
        for (int k = 0; gMoreEventsOn && k < MoreEventCount(); ++k) {
            if (!MeListed(k)) continue;   // the Content Filters keep it out, as a filtered game event
            wchar_t line[200];
            MeLabel(k, line, 200);
            int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
            if (row >= 0) SendMessageW(list, LB_SETITEMDATA, row, kPickMoreBase + k);
        }
        SendMessageW(list, WM_SETREDRAW, TRUE, 0);   // the dialog is not shown yet: its first show paints the list
        SendMessageW(list, LB_SETCURSEL, 0, 0);
        wchar_t s[600];
        swprintf(s, 600, TR(L"The picked event pops up as soon as the Upgrades menu is closed, if it can happen now. "
                            L"Price: $%d. If it can't happen now, nothing happens and your money is given back."),
                 PickAnEventCost());
        wcscat_s(s, 600, L" ");
        wcscat_s(s, 600, TR(L"An Email Event arrives on the computer: drop a family member on it to read it."));
        SetDlgItemTextW(dlg, ID_PE_NOTE, s);
        PickEventDescribe(dlg);
        return TRUE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == ID_PE_LIST && HIWORD(wp) == LBN_SELCHANGE) {
            PickEventDescribe(dlg);
        } else if (LOWORD(wp) == ID_PE_GO || (LOWORD(wp) == ID_PE_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            HWND list = GetDlgItem(dlg, ID_PE_LIST);
            int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            if (row < 0) break;
            int index = (int)SendMessageW(list, LB_GETITEMDATA, row, 0);
            bool more = index >= kPickMoreBase && index - kPickMoreBase < MoreEventCount();
            if (!more && (index < 1 || index > kIslandEventCount)) break;
            wchar_t s[400], label[200];
            if (more) MeLabel(index - kPickMoreBase, label, 200);
            else { EventTitlesRead(); EventLabel(index, label, 200); }
            if (CurrentMoney() < PickAnEventCost()) {
                swprintf(s, 400, TR(L"Pick an Event costs $%d, and you don't have enough money."), PickAnEventCost());
                Message(dlg, s);
                wchar_t how[80];
                swprintf(how, 80, LOG_EN(L"not enough money ($%.0f)"), CurrentMoney());
                LogPick(PURCHASE_REFUSED, index, PickAnEventCost(), how);
                break;
            }
            swprintf(s, 400, TR(L"%s\n\nPick this event for $%d? It pops up as soon as the Upgrades menu is closed; "
                                L"an Email Event arrives on the computer."), label, PickAnEventCost());
            if (!Confirm(dlg, s)) {
                LogPick(PURCHASE_CANCELLED, index, PickAnEventCost(), LOG_EN(L"No on the price question"));
                break;
            }
            gPickPending = index;
            EndDialog(dlg, 1);   // the Upgrades menu closes too: the event shows the game's own dialog
        } else if (LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);   // Cancel, Esc: nothing picked, nothing charged
            LogPick(PURCHASE_CANCELLED, 0, PickAnEventCost(), LOG_EN(L"Cancel (or Esc)"));
        }
        return TRUE;
    case WM_CLOSE:                                       // the X: the same as Cancel
        EndDialog(dlg, 0);
        LogPick(PURCHASE_CANCELLED, 0, PickAnEventCost(), LOG_EN(L"the window's X"));
        return TRUE;
    }
    return FALSE;
}

static Template &PickEventTemplate() {
    static Template t;
    const DWORD box = ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP;
    t.Begin(TR_N(L"Pick an Event"), 440, 262);
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 8, 8, 206,
           196, ID_PE_LIST, L"");
    t.Item(EDIT, box, 220, 8, 212, 196, ID_PE_DESC, L"");
    t.Item(STATIC, SS_LEFT, 8, 208, 424, 26, ID_PE_NOTE, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 282, 240, 86, 16, ID_PE_GO, TR_N(L"Pick This Event"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 372, 240, 60, 16, IDCANCEL, TR_N(L"Cancel"));
    return t;
}

// True when an event was picked (the Upgrades menu then closes).
static bool ShowPickEvent(HWND owner) {
    return DialogBoxIndirectParamW(Module, PickEventTemplate().Get(), owner, PickEventProc, 0) == 1;
}

// The game's event `index` alone, through the game's own path (FirePickedEvent's way): a picked e-mail opened on the
// computer (event_mail.inc). False when it cannot happen now.
static bool FireOnlyEvent(void *scene, int index) {
    if (index < 1 || index > kIslandEventCount || !IslandEventListReady() || !IslandEventList[index]) return false;
    void *kept[kIslandEventCount + 1];
    for (int i = 1; i <= kIslandEventCount; ++i) {
        kept[i] = IslandEventList[i];
        if (i != index) IslandEventList[i] = 0;
    }
    bool email = EventIsEmail(kept[index]);
    bool fired = (email ? FireEmailEvent : FireEvent)(IslandEventsGet(), scene);
    for (int i = 1; i <= kIslandEventCount; ++i)
        IslandEventList[i] = kept[i];
    return fired;
}

// After the store's windows have closed: the picked event. A Popup Event happens at once, through the game's own
// path, with every other entry of the event list emptied for the one call and put back right after. An Email Event
// waits on the computer, as the game's own event e-mails do (event_mail.inc): it happens, through the same path,
// when a family member is dropped on the computer.
static void FirePickedEvent(void *scene, int index) {
    if (index >= kPickMoreBase) { MePlayPicked(index - kPickMoreBase, scene); return; }   // More Events
    if (index < 1 || index > kIslandEventCount || !IslandEventListReady() || !IslandEventList[index]) return;
    int cost = PickAnEventCost();
    MoneyAdjust(Money, (float)-cost, false);
    if (EventIsEmail(IslandEventList[index])) {
        if (!EvMailQueue(EV_MAIL_GAME, index, cost)) {
            MoneyAdjust(Money, (float)cost, false);
            LogPick(PURCHASE_REFUNDED, index, cost, LOG_EN(L"its e-mail could not be put on the computer"));
            wchar_t s[200];
            swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
            Message(GameWindow(), s);
        }
        return;
    }
    void *kept[kIslandEventCount + 1];
    for (int i = 1; i <= kIslandEventCount; ++i) {
        kept[i] = IslandEventList[i];
        if (i != index) IslandEventList[i] = 0;
    }
    bool email = EventIsEmail(kept[index]);
    bool fired = (email ? FireEmailEvent : FireEvent)(IslandEventsGet(), scene);
    for (int i = 1; i <= kIslandEventCount; ++i)
        IslandEventList[i] = kept[i];
    if (!fired) {
        MoneyAdjust(Money, (float)cost, false);
        LogPick(PURCHASE_REFUNDED, index, cost, LOG_EN(L"it could not happen now"));
        wchar_t s[200];
        swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
        Message(GameWindow(), s);
    } else {
        LogFamilyEvent(LOGS_PICK_EVENT, -1, cost);   // after the event it fired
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
static const int EventCanFireSlot = 0x04 / 4;
static void *gSpamFunnyVtable[SpamFunnySlots];
static bool gEveryEventOn, gEveryEventDone;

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
}
