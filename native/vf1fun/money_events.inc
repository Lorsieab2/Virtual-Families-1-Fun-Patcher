// ---------------------------------------------------------------- Random Events Scale With Money (EventsScaleWithMoney)
// The owner's decision Q55 ("Scale by money only", 2026-12-15): the Virtual Villagers Fun Patcher's "Island Events
// Scale With Stored Food and Tech Points" (VVFP-ref origin/main native/vvfp_island_events_scale/
// vvfp_island_events_scale.c, its STORED rule), with the family's MONEY as the stored amount. A Virtual Families
// household never passes VV's 25 villagers, so the population rule is not used.
//
// THE RULE (MsScaled). A Random Event's money gain or loss becomes the game's own amount plus a tenth of the family's
// money at that moment (whole dollars, rounded down; none when the money is $0 or less), never less than the game's
// own amount; a loss grows the same way ($50 with $5,000 is $550; -$50 is -$550). An amount of $0 stays $0. The
// sum is kept within a 32-bit int, as VV's es_clamp. The money is read as it stands (the game's float, CMoney +0);
// MoneyAdjust then gives or takes it as always, so a loss still never takes the money below $0.
//
// WHICH AMOUNTS. Only the money an event gives or takes as its own amount, where the popup can show what is given:
//   * the event's award (+8: what the event's words print as "${award}"), right after the game set it, so the popup
//     prints the scaled amount and ImpactGame (vtable +0x30 / +0x34) gives or takes exactly that:
//       - when the event's dialog opens (MS_OPEN), after its CalcAward (vtable +0x3C, the constructor 0x41A970's one
//         call at 0x41AE1C): #2, #3, #5, #6, #10, #11, #22-24, #26-36 (not #25), #38, #39, #45, #46, and the two
//         offers whose words show it: The Talent Scout (#58: its result text, run by the dialog's layout pass, set
//         $500) and The Mysterious Collector (#63: its CanFire set the collection's price);
//       - when choice A is clicked (MS_CLICK), after its result text (vtable +0x2C, called at 0x41B148, which the
//         dialog prints at once): The Talent Scout (#58, set again there), the Scratch-Off Lottery Ticket's prize
//         (#55; $0 when the ticket loses) and The Rare Bird's bill (#70, set by its choice, vtable +0x38);
//       - #2 (the electric bill's error) then keeps the game's own rule: no more than the money there is (MS_CLAMP);
//   * The Broken Window (#44): rand(30) + 1 dollars, rolled inside its ImpactGame and never shown, at its own
//     MoneyAdjust call (0x41863F).
// NOT SCALED: a price the event's words name as a number before the player chooses (the $20 lottery ticket, the $100
// C.O.D., the $10 contest entry and the contest's "$100" prize, the $20 / $20 / $50 cleaning services, the $250
// career training, the $5 trainer, the $25 popcorn): the text cannot show another amount. The career pay #7, #8 and
// #65 bring through AdvanceCareer (0x48F657) is a salary (the Salary slider's). #4's award is $0.
// More Events (more_events.inc) are the patcher's own events, as VV's More Island Events are scaled by the same rule
// (VVFP-ref adv_vv1.inc / adv_vv345.inc t_scaled): CeLinesFor scales each money effect while one plays (gCeMore), so
// its effect line, the Family History log's line and the money made agree. An amount the words fix stays what they
// say, as the game's own: The Family Trip's price (MxTrip), a choice whose button names its price (more_events.inc
// MeKeepsItsAmount: The Ice Cream Truck's "($15)", Fix-It Afternoon's "Call Somebody ($20)", The Lost Tooth's "Leave
// a Dollar Under the Pillow") and money whose words call it small (the main PC, 2026-12-15: Lost Tooth's "a coin under
// the pillow", Lost Cat Found's "a small thank-you", the Yard Sale's "loose change", the library's "late fee", The Big
// Game's "went out for ice cream anyway"). Custom Events (the player's own, gCeMore false) keep their own amounts.
//
// HOW. The game's code is checked first and changed only at three call sites, all of them or none: two jumps in the
// event dialog (0x41AE21, right after the CalcAward call, and 0x41B14A, right after the click-time result text: the
// Power Failure fix's return address 0x41B14A stays the game's) and The Broken Window's MoneyAdjust call. The money
// routine itself (CMoney::Adjust 0x422740) is never changed. Which event is on screen is found by its place in the
// game's event list (IslandEventList), so a More Event or a custom event (the in-game popup's own event object) is
// never scaled. Nothing is saved: the patch can be ticked or unticked at any time. The Family History log compares
// the money before and after the dialog (vf1logs.dll EffectLines), so it writes the scaled amount.
static bool gMoneyScaleOn;
static bool gMsInstalled;
static bool gMsUnscaled;   // a price the words name is being drawn (more_events.inc MxTrip, MeTell): it stays as named

enum { MS_OPEN = 1, MS_CLICK = 2, MS_CLAMP = 4 };

// Which of the game's events (1..71) are scaled, and when.
static int MsWhen(int n) {
    switch (n) {
    case 2: return MS_OPEN | MS_CLAMP;
    case 3: case 5: case 6: case 10: case 11: case 22: case 23: case 24: case 26: case 27: case 28: case 29: case 30:
    case 31: case 32: case 33: case 34: case 35: case 36: case 38: case 39: case 45: case 46: case 63:
        return MS_OPEN;
    case 58: return MS_OPEN | MS_CLICK;
    case 55: case 70: return MS_CLICK;
    }
    return 0;
}

// The family's money in whole dollars (rounded down; 0 when it is $0 or less).
static long long MsMoney() {
    float money = CurrentMoney();
    return money > 0.f ? (long long)money : 0;
}

// `amount` plus a tenth of `money` (whole dollars, 0 or more), never less than `amount`, with its own sign; 0 stays 0.
static int MsScaledWith(int amount, long long money) {
    if (amount == 0) return 0;
    long long tenth = (money > 0 ? money : 0) / 10;
    long long out = amount > 0 ? (long long)amount + tenth : (long long)amount - tenth;
    if (out > 0x7FFFFFFFLL) out = 0x7FFFFFFFLL;
    if (out < -0x7FFFFFFFLL - 1) out = -0x7FFFFFFFLL - 1;
    return (int)out;
}

// `amount` plus a tenth of the family's money now, never less than `amount`, with its own sign; 0 stays 0.
static int MsScaled(int amount) { return MsScaledWith(amount, MsMoney()); }

// A More Events money effect (custom_events.inc CeLinesFor, more_events.inc): scaled while the patch is on.
static int MsMore(int amount) { return gMoneyScaleOn && !gMsUnscaled ? MsScaled(amount) : amount; }

// The same, for what an event may take once `held` dollars are paid first (Pick an Event's price, more_events.inc
// gMeHeld): the event plays after the purchase, so its amount is scaled from the money left then.
static int MsMoreHeld(int amount, int held) {
    if (!gMoneyScaleOn || gMsUnscaled) return amount;
    return MsScaledWith(amount, MsMoney() - (held > 0 ? held : 0));
}

// The event's number in the game's list, 0 when it is none of them (a More Event's or custom event's popup).
static int MsEventNumber(const void *event) {
    if (!event) return 0;
    for (int n = 1; n <= kIslandEventCount; ++n)
        if (IslandEventList[n] == event) return n;
    return 0;
}

static void MsScaleAward(void *event, int when) {
    int n = MsEventNumber(event);
    int rule = MsWhen(n);
    if (!(rule & when)) return;
    int *award = (int *)((unsigned char *)event + 8);
    int scaled = MsScaled(*award);
    if ((rule & MS_CLAMP) && scaled > 0 && (long long)scaled > MsMoney()) scaled = (int)MsMoney();   // #2's own rule
    *award = scaled;
}

static const unsigned kMsDialogEvent = 0x50, kMsDialogChoice = 0x830;   // vf1logs_sites.h LOGS_EVENT_DIALOG_*

// The dialog has just asked the event for its award (0x41AE1C).
static void __cdecl MsDialogOpen(unsigned char *dialog) {
    if (gMoneyScaleOn) MsScaleAward(*(void **)(dialog + kMsDialogEvent), MS_OPEN);
}

// A choice was clicked and the event has just given its result text (0x41B148); only choice A (0) gives money.
static void __cdecl MsDialogClick(unsigned char *dialog) {
    if (gMoneyScaleOn && *(int *)(dialog + kMsDialogChoice) == 0)
        MsScaleAward(*(void **)(dialog + kMsDialogEvent), MS_CLICK);
}

// 0x41AE21 `cmp dword ptr [esi+0x838], ebx` (esi the dialog), then `jne` at 0x41AE27: done again after the call.
__declspec(naked) static void MsOpenDetour() {
    __asm {
        pushad
        push esi
        call MsDialogOpen
        add esp, 4
        popad
        cmp dword ptr [esi + 0x838], ebx
        push 0x41AE27
        ret
    }
}

// 0x41B14A `push eax; mov ecx, esi; call 0x419E50` (eax the result text's id): done after, returning to 0x41B152.
__declspec(naked) static void MsClickDetour() {
    __asm {
        pushad
        push esi
        call MsDialogClick
        add esp, 4
        popad
        push eax
        mov ecx, esi
        push 0x41B152
        push 0x419E50
        ret
    }
}

// The Broken Window's ImpactGame 0x418620: MoneyAdjust(rand(30) + 1) at 0x41863F.
static void __fastcall MsWindowPay(void *money, void *, float amount, bool earned) {
    if (gMoneyScaleOn) amount = (float)MsScaled((int)amount);
    MoneyAdjust(money, amount, earned);
}

static const unsigned char kMsOpenStock[] = { 0x39, 0x9E, 0x38, 0x08, 0x00, 0x00 };
static const unsigned char kMsClickStock[] = { 0x50, 0x8B, 0xCE, 0xE8, 0xFE, 0xEC, 0xFF, 0xFF };
static const SliderCall kMsWindowCall = { 0x41863F, 0xE8, 0x422740 };

// `on`: the row's [Patches] EventsScaleWithMoney (VF1Fun_Startup).
static void InstallMoneyScaledEvents(bool on) {
    gMoneyScaleOn = on;
    if (!gMoneyScaleOn || gMsInstalled) return;
    // every site the game's own, or nothing is changed
    if (!BytesAre(0x41AE21, kMsOpenStock, sizeof kMsOpenStock) ||
        !BytesAre(0x41B14A, kMsClickStock, sizeof kMsClickStock) || !SliderCallHolds(kMsWindowCall, 0)) {
        gMoneyScaleOn = false;
        return;
    }
    gMsInstalled = InstallJump(0x41AE21, kMsOpenStock, sizeof kMsOpenStock, (void *)&MsOpenDetour) &&
                   InstallJump(0x41B14A, kMsClickStock, sizeof kMsClickStock, (void *)&MsClickDetour) &&
                   SliderRetarget(&kMsWindowCall, 1, (void *)&MsWindowPay);
    if (!gMsInstalled) gMoneyScaleOn = false;
}
