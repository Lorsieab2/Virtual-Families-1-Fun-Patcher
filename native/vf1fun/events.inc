// ---------------------------------------------------------------- Pick an Event (setting PickAnEvent)
// The Virtual Villagers patcher's "Pick Island Event", for Virtual Families' Random Events: the Upgrades menu's
// "Pick an Event..." lists all 71 of the game's events (Email Events and Popup Events, each by the game's own title,
// as the Family History log names them). The picked one happens as soon as the store's windows close, through the
// game's own path: FireEvent 0x41B360 for a Popup Event, FireEmailEvent 0x41B3A0 for an Email Event (what opening
// the e-mail calls), so its dialog, its choices, its effects, the game's two event achievements and the Family
// History record are exactly a natural event's.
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
static const FireEventFn FireEmailEvent = (FireEventFn)0x41B3A0;
typedef int (__thiscall *EventIntFn)(void *event);
typedef bool (__thiscall *EventBoolFn)(void *event);
static const int EventTitleSlot = 0x08 / 4;   // GetTitle: `mov eax, string id; ret` for all 71 events
static const int EventEmailSlot = 0x14 / 4;   // the e-mail flag: `mov al, 1 / xor al, al; ret` for all 71

static const int PickAnEventPrice = 2000;
static int PickAnEventCost() { return gFreeCheats ? 0 : SliderPrice(PickAnEventPrice); }   // x the Prices slider

static bool EventIsEmail(void *event) { return ((EventBoolFn)(*(void ***)event)[EventEmailSlot])(event); }

// "Popup Event: The Earthquake", "Email Event: Subject: Tax Audit"; a title that an earlier event already has gets
// " (2)" (the game has two Electric Bill Corrections, two Tax Audits, two Little Visitors...).
static void EventLabel(int index, wchar_t *out, int cap) {
    void *event = IslandEventList[index];
    out[0] = 0;
    if (!event) return;
    int id = ((EventIntFn)(*(void ***)event)[EventTitleSlot])(event);
    wchar_t title[128];   // GameTextW's result lives only until four more are read
    wcscpy_s(title, 128, GameTextW(GetString(StringsGet(), id), 120));
    int same = 1;
    for (int j = 1; j < index; ++j) {
        void *other = IslandEventList[j];
        if (!other) continue;
        int otherId = ((EventIntFn)(*(void ***)other)[EventTitleSlot])(other);
        if (otherId == id || wcscmp(GameTextW(GetString(StringsGet(), otherId), 120), title) == 0)
            ++same;
    }
    wchar_t number[16] = L"";
    if (same > 1) swprintf(number, 16, L" (%d)", same);
    swprintf(out, cap, L"%s: %s%s", EventIsEmail(event) ? TR(L"Email Event") : TR(L"Popup Event"), title, number);
}

enum { ID_PE_LIST = 760, ID_PE_GO, ID_PE_NOTE };

// More Events (more_events.inc): listed after the game's 71, as list data ME_PICK_BASE + k.
static bool gMoreEventsOn;
static int MoreEventCount();
static bool MeListed(int k);
static void MeLabel(int k, wchar_t *out, int cap);
static void MePlayPicked(int k);
static const int kPickMoreBase = 1000;   // more_events.inc ME_PICK_BASE

static INT_PTR CALLBACK PickEventProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        HWND list = GetDlgItem(dlg, ID_PE_LIST);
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
        SendMessageW(list, LB_SETCURSEL, 0, 0);
        wchar_t s[300];
        swprintf(s, 300, TR(L"The picked event happens as soon as the store closes, if it can happen now. Price: $%d. "
                            L"If it can't happen now, nothing happens and your money is given back."),
                 PickAnEventCost());
        SetDlgItemTextW(dlg, ID_PE_NOTE, s);
        return TRUE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == ID_PE_GO || (LOWORD(wp) == ID_PE_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            HWND list = GetDlgItem(dlg, ID_PE_LIST);
            int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            if (row < 0) break;
            int index = (int)SendMessageW(list, LB_GETITEMDATA, row, 0);
            bool more = index >= kPickMoreBase && index - kPickMoreBase < MoreEventCount();
            if (!more && (index < 1 || index > kIslandEventCount)) break;
            wchar_t s[400], label[200];
            if (more) MeLabel(index - kPickMoreBase, label, 200);
            else EventLabel(index, label, 200);
            if (CurrentMoney() < PickAnEventCost()) {
                swprintf(s, 400, TR(L"Pick an Event costs $%d, and you don't have enough money."), PickAnEventCost());
                Message(dlg, s);
                break;
            }
            swprintf(s, 400, TR(L"%s\n\nPick this event for $%d? It happens as soon as the store closes."), label,
                     PickAnEventCost());
            if (!Confirm(dlg, s))
                break;
            gPickPending = index;
            EndDialog(dlg, 1);   // the Upgrades menu closes too: the event shows the game's own dialog
        } else if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &PickEventTemplate() {
    static Template t;
    t.Begin(TR_N(L"Pick an Event"), 300, 222);
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 10, 280, 150, ID_PE_LIST, L"");
    t.Item(STATIC, SS_LEFT, 10, 164, 280, 32, ID_PE_NOTE, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 10, 200, 90, 16, ID_PE_GO, TR_N(L"Pick This Event"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 215, 200, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}

// True when an event was picked (the Upgrades menu then closes).
static bool ShowPickEvent(HWND owner) {
    return DialogBoxIndirectParamW(Module, PickEventTemplate().Get(), owner, PickEventProc, 0) == 1;
}

// After the store's windows have closed: the picked event, through the game's own path, with every other entry of
// the event list emptied for the one call and put back right after.
static void FirePickedEvent(void *scene, int index) {
    if (index >= kPickMoreBase) { MePlayPicked(index - kPickMoreBase); return; }   // More Events: its own popups
    if (index < 1 || index > kIslandEventCount || !IslandEventList[index]) return;
    int cost = PickAnEventCost();
    MoneyAdjust(Money, (float)-cost, false);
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
        wchar_t s[200];
        swprintf(s, 200, TR(L"That event can't happen right now, so nothing happened. Your $%d was given back."), cost);
        Message(GameWindow(), s);
    } else {
        LogFamilyEvent(LOGS_PICK_EVENT, -1, cost);   // after the event it fired
    }
}
