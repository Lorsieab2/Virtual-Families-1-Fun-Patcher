// ---------------------------------------------------------------- collectible pickups (pickups.inc)
// A family member dropped on a yard collectible (the house's drop 0x4413B0, its call 0x441466) goes through
// ProcessNearbyCollectables (0x413420, ecx the listener registry 0x500F40): GetNearbyCollectable (0x413F80) takes
// the first unclaimed item within 30 pixels of the feet (distance squared below 0x384) and claims it (slot +0x14 the
// person's id +0x13538, +0x18 the clock), and the person starts "Found a new item" (behavior 0x132, pushed at
// 0x413577 through NewBehavior 0x4858D0, which runs its handler 0x4798A0 at once): bend, then carry the item
// (PlanToCarry 0x48CE70 -> SetCarrying 0x486A10 -> CCollectableItem::Carry 0x413EE0, which takes the item off the
// ground). When the carry ends -- at the collection, or at any interruption (ForgetPlans 0x48C5A0 and a drag
// 0x488190 both end it) -- SetCarrying(-1) calls the listeners' Drop (0x413630 -> CCollectableItem::Drop 0x415050):
// the first of an item goes into its collection (+0x5E0 count, the collection's trophy), a second one is sold online
// at once ($5, $15 or $50 by rarity, the Recycler / Monetizer / Seller trophies). Yard collectibles are kinds
// 0x4E-0x7D in CCollectableItem's slots 0-1 (this +0x34C, 0x1C bytes each); messes (0x7E-0x90) are slots 2-31.

// FIX (Fix Vanilla Game Bugs): A SECOND PICKUP OF AN ITEM ALREADY TAKEN REMOVES ANOTHER ITEM OF THE SAME KIND.
// Carry does not know which item the person was dropped on: it removes the item of the carried kind NEAREST the
// person, out to 1,000 pixels (distance squared below 1,000,000: `mov ebx, 0xF4240` at 0x413EEB), and only in the
// yard slots (Remove 0x413B50 when the index is below 2, 0x413F60). The claim is let go about a second after it was
// made (CCollectableItem::Update 0x414D9A-0x414DBA), so a second person dropped on the same item then picks it too;
// the first removes it and the second removes the next item of that kind up to 1,000 pixels away. Virtual Families 1
// refuses a second item of a kind already out (Add 0x414A20), so this is rarely reachable in this game; it is fixed
// anyway, as in all five Virtual Villagers games (the owner: "all vv and vf games for all mushrooms and
// collectibles"). Carry now looks only as far as the drop reached (0x384, the hit-test's own limit): a person
// stands, unmoved, within that reach of the item they were dropped on, so a single pickup removes exactly what it
// removed before, and a later pickup whose item is gone removes nothing.
static void InstallExactPickups() {
    static const unsigned char stock[] = { 0xBB, 0x40, 0x42, 0x0F, 0x00 };   // mov ebx, 0xF4240 (1,000 pixels)
    static const unsigned char exact[] = { 0xBB, 0x84, 0x03, 0x00, 0x00 };   // mov ebx, 0x384 (30 pixels)
    if (BytesAre(0x413EEB, stock, sizeof stock))
        WriteCode(0x413EEB, exact, sizeof exact);
}

// A FAMILY HAS NO SCIENTISTS (Fix Vanilla Game Bugs). Picking up a collectible the family already has shows line 447h,
// "Collecting an item for the scientists", left over from Virtual Villagers (the owner, 2026-12-30: "Collecting another
// item"). The game's own record of the line {id, key*, text*, override*} gets the new words as its override, which
// GetString returns first; its text stays, so a translation of the line still finds it and, set later by vf1tr.dll,
// takes this override's place. The string manager is built first: its constructor fills the overrides.
static void InstallCollectAgainText() {
    struct GameLine { int id; const char *key; const char *text; const char *shown; };
    static const char stock[] = "Collecting an item for the scientists";
    StringsGet();
    GameLine *line = *(GameLine **)(0x56E840 + 4 * 0x447);
    if (line && line->id == 0x447 && !line->shown && !strcmp(line->text, stock)) line->shown = "Collecting another item";
}

// ALL CHILDREN COLLECT TOGETHER (setting AllChildrenCollectTogether, off by default; Owner's Defaults ticks it).
// The owner (2026-12-07): "dropping one child on a mushroom or collectible makes all of them run over and collect it.
// even if it disappears, all the children will run over and collect that item exactly once"; "the running over and
// collecting it part is cosmetic but they already have it. incase they get interrupted it still counts when dropped".
// The owner (2026-12-11, about Virtual Villagers 5, for every game): "the item itself should visually still be able to
// be picked up by children as normal (stock game)"; and (2026-12-12) "No, never twice": nobody is paid twice for one
// item.
// When a child is dropped on a yard collectible (not a mess), at that instant the dropped child and every other child
// who can collect with them -- none, or any number -- get the item through the game's own Drop
// (0x413630 with that child and the kind: exactly what the end of a normal pickup calls), one copy each: a first one
// goes into the collection, a later one is sold online, with the same trophies. Nothing is taken off the ground at the
// drop: the dropped child's own pickup is the stock one (its bend, then its carry takes the item), and while the item
// is there more children can be dropped on it as the game allows. Every other child with empty hands walks over and
// bends where the item lay (the stock pickup's bend, without its carry), for show; a child already carrying something
// is credited only and keeps its load. The item is remembered (its slot, kind, place and end time, +8: fixed while it
// is up) with the children it credited, so nobody it credited is paid for it again: the dropped child's own delivery,
// a later drop of a credited child on it and a later pickup of it by a credited child pay nothing. A credited child
// dropped on it is "claimed": its load is paid whether or not the item is still there when it bends (another pickup
// may have taken it first). A child that was not credited (away at the first drop, say) is the stock game's. The two
// call sites of SetCarrying (0x486A10, the only caller of the listeners' Carry and Drop) come here for that:
// 0x486A24 (Carry 0x4135C0, a load picked up) and 0x486A37 (Drop 0x413630, a load put down: at the collection or at
// any interruption). A child dropped with nobody else to collect with is credited the same way, at the drop, and its
// own pickup then pays nothing more, as the Virtual Villagers patcher's (vvfp_all_children_collect.c new_drop and
// vv1_job / vv2_job: the dropped child is always credited, with no test for others; the owner, 2026-12-13): so an
// interrupted pickup of a lone child still counts, and its record is written as for any drop.
// Who counts is the game's own rules: a child is under 14 (age < 0x118, the line the drag itself draws at 0x445D87);
// a child takes part when the game would let the player drag them (0x445C2E: 0x48AFE0 present and not away from
// home, 0x445C67 health above 0), and any family member dropped on an item collects it (0x413420 has no age test).
typedef bool (__thiscall *NearbyCollectablesFn)(void *registry, void *villager);
typedef bool (__thiscall *CollectCarryFn)(void *registry, void *villager, int kind);
typedef void (__thiscall *CollectDropFn)(void *registry, void *villager, int kind);
typedef void (__thiscall *PlanGoFn)(void *villager, int x, int y, int speed, int priority);
typedef void (__thiscall *PlanIntFn)(void *villager, int value);
typedef void (__thiscall *PlanAnimFn)(void *villager, int id, float value, int n);
typedef void (__thiscall *PlanFn)(void *villager);
typedef void (__thiscall *PlanStartFn)(void *villager, void *self);
typedef char *(__cdecl *GameStrncpyFn)(char *dest, const char *src, size_t n);
static const NearbyCollectablesFn ProcessNearbyCollectables = (NearbyCollectablesFn)0x413420;
static const CollectCarryFn CollectCarry = (CollectCarryFn)0x4135C0;   // every listener's Carry for that kind
static const CollectDropFn CollectDrop = (CollectDropFn)0x413630;   // every listener's Drop for that kind
static const PlanGoFn PlanToGo = (PlanGoFn)0x48C910;                // (x, y) feet point, speed, priority
static const PlanIntFn PlanStep0D = (PlanIntFn)0x48CB50;            // the stock pickup's step 0xD (1)
static const PlanAnimFn PlanStep1A = (PlanAnimFn)0x48DBA0;          // its step 0x1A (0x16, 1.0, 2): 0x44BF30 on 0x568C68
static const PlanFn PlanStep1B = (PlanFn)0x48DC10;                  // its step 0x1B
static const PlanStartFn StartNewBehavior = (PlanStartFn)0x48DE50;
static const GameStrncpyFn GameStrncpy = (GameStrncpyFn)0x4993C0;
static const int kCollectBehavior = 0x132;   // the stock pickup's behavior (its handler 0x4798A0)
static const int kChildAge = 0x118;          // 14 years: under it a child (the drag's own test, 0x445D87)

static unsigned char *YardSlot(int i) { return Collectables + 0x34C + i * 0x1C; }
static int CollectionCount(int kind) { return *(int *)(Collectables + 0x5E0 + 4 * (kind - 0x4E)); }

// An item a drop credited (one per yard slot) and the household slots it credited (bit i: slot i).
struct CollectCredit {
    bool used;
    int kind, x, y, when;
    unsigned who;
};
static CollectCredit gCollectCredit[2];
static int gCollectClaim[VillagerSlots];   // the kind of a credited item this person was dropped on; -1 none
static int gCollectPaid[VillagerSlots];    // the kind of this person's load that was credited already; -1 none

static int PersonSlot(const void *v) {
    for (int i = 0; i < VillagerSlots; ++i)
        if (Villager(i) == v) return i;
    return -1;
}

// Yard slot s still holds the item c credited: up, the same kind, end time and place.
static bool CreditHeld(int s, const CollectCredit &c) {
    const unsigned char *at = YardSlot(s);
    return c.used && at[0] && *(const int *)(at + 4) == c.kind && *(const int *)(at + 8) == c.when &&
           *(const int *)(at + 0xC) == c.x && *(const int *)(at + 0x10) == c.y;
}

// "Old Coins, common 1": the Game Mechanics page's name for a collectible (the game gives none of its own).
static void CollectibleName(int kind, wchar_t *out, int cap) {
    static const wchar_t *const collections[4] = { LOG_EN(L"Old Coins"), LOG_EN(L"Nuts and Twigs"),
                                                   LOG_EN(L"Picture Pieces"), LOG_EN(L"Bugs") };
    static const wchar_t *const rarities[3] = { LOG_EN(L"common"), LOG_EN(L"uncommon"), LOG_EN(L"rare") };
    int k = kind - 0x4E;
    swprintf(out, cap, LOG_EN(L"%ls, %ls %d"), collections[k / 12], rarities[k % 12 / 4], k % 4 + 1);
}

// A child the game would let the player drag, at home: the ones who collect with the dropped child.
static bool CollectingChild(int i) {
    unsigned char *v = Villager(i);
    return v[0x13574] && !v[0x13578] && *(int *)(v + 0x2AE0) > 0 && *(int *)(v + 0x2A34) < kChildAge;
}

// The walk over and the pickup, for show: the stock pickup's own plan steps in its own order (0x479938-0x47999E),
// with a walk to the item first and without its two carry steps (0x48CE70) or its walk to the collection: they
// already have the item, so nothing they do afterwards can give another copy, and nothing is taken off the ground.
static void ShowCollecting(unsigned char *v, int x, int y, int say) {
    ForgetPlans(v, v);
    *(int *)(v + 0x13590) = kCollectBehavior;
    GameStrncpy((char *)v + 0x13594, GetString(StringsGet(), say), 0x27);
    PlanToGo(v, x, y, 0xC8, 0);
    PlanStep0D(v, 1);
    PlanStep1A(v, 0x16, 1.0f, 2);
    PlanStep1B(v);
    StartNewBehavior(v, v);
}

// The stock pickup's caption: "old" when the collection already has the item, else by its rarity (0x4798C3).
static int CollectSay(int kind, bool owned) {
    if (owned) return 0x447;
    int r = (kind - 0x4E) % 12 / 4;
    return r == 1 ? 0x445 : r == 2 ? 0x446 : 0x444;
}

// One copy for household slot i, through the game's own Drop, and its line in the record.
static bool CreditOne(void *registry, int i, int kind, wchar_t *lines, size_t cap) {
    unsigned char *v = Villager(i);
    bool owned = CollectionCount(kind) > 0;
    float before = CurrentMoney();
    CollectDrop(registry, v, kind);
    float paid = CurrentMoney() - before;
    int sold = (int)(paid >= 0 ? paid + 0.5f : paid - 0.5f);
    wchar_t line[VF1_NAME_BOX_BYTES + 80];
    const wchar_t *name = NameW((const char *)(v + 0x2A44), 0x19);
    if (!owned)
        swprintf(line, sizeof line / sizeof line[0], LOG_EN(L"Collected by: %ls (new in the collection)\n"), name);
    else
        swprintf(line, sizeof line / sizeof line[0], LOG_EN(L"Collected by: %ls (a duplicate, sold online for $%d)\n"),
                 name, sold);
    wcscat_s(lines, cap, line);
    return owned;
}

static bool __fastcall CollectTogether(void *registry, void *, unsigned char *dropped) {
    int claim[2], when[2];
    for (int i = 0; i < 2; ++i) {
        claim[i] = *(int *)(YardSlot(i) + 0x14);
        when[i] = *(int *)(YardSlot(i) + 0x18);
    }
    bool found = ProcessNearbyCollectables(registry, dropped);
    int d = PersonSlot(dropped);
    if (!found || d < 0) return found;
    gCollectClaim[d] = -1;                     // the game gave the dropped person a new job
    int id = *(int *)(dropped + 0x13538), item = -1;
    for (int i = 0; i < 2 && item < 0; ++i) {
        unsigned char *s = YardSlot(i);
        int kind = *(int *)(s + 4);
        if (s[0] && kind >= 0x4E && kind <= 0x7D && *(int *)(s + 0x14) == id &&
            (claim[i] != id || when[i] != *(int *)(s + 0x18)))
            item = i;   // the item this drop just claimed
    }
    if (item < 0) return found;
    CollectCredit &c = gCollectCredit[item];
    if (CreditHeld(item, c)) {                 // an item a drop credited already: the stock pickup
        if ((c.who >> d) & 1u) gCollectClaim[d] = c.kind;   // credited already: its load pays nothing
        return found;
    }
    if (*(int *)(dropped + 0x2A34) >= kChildAge) return found;
    unsigned char *s = YardSlot(item);
    int kind = *(int *)(s + 4), x = *(int *)(s + 0xC), y = *(int *)(s + 0x10);
    c.used = true;
    c.kind = kind;
    c.when = *(int *)(s + 8);
    c.x = x;
    c.y = y;
    c.who = 0;
    static wchar_t lines[VillagerSlots * (VF1_NAME_BOX_BYTES + 80) + 400];
    const size_t cap = sizeof lines / sizeof lines[0];
    wchar_t itemName[64];
    CollectibleName(kind, itemName, 64);
    swprintf(lines, cap, LOG_EN(L"Item: %ls\n"), itemName);
    // Every copy at the drop (so an interrupted walk or pickup never loses one): the dropped child's first, then
    // the others'; then the walks over.
    CreditOne(registry, d, kind, lines, cap);
    c.who |= 1u << d;
    gCollectClaim[d] = kind;                   // its own pickup takes the item and pays nothing more
    int runs = 0, who[VillagerSlots];
    bool owned[VillagerSlots];
    for (int i = 0; i < VillagerSlots; ++i) {
        if (i == d || !CollectingChild(i)) continue;
        bool had = CreditOne(registry, i, kind, lines, cap);
        c.who |= 1u << i;
        if (*(int *)(Villager(i) + 0x1358C) != -1) continue;   // carrying something: credited only, its load kept
        owned[runs] = had;
        who[runs++] = i;
    }
    for (int k = 0; k < runs; ++k)
        ShowCollecting(Villager(who[k]), x, y, CollectSay(kind, owned[k]));
    if (LogsRecord && id >= 0 && id < VillagerSlots) {
        wcscat_s(lines, cap, LOG_EN(L"How: All Children Collect Together\n"));
        LogsRecord(LOG_EN(L"Collected together"), id, lines);
    }
    return found;
}

// SetCarrying's Carry (a load picked up): a credited person's load is marked paid when they were dropped on the item
// (claimed) or when this pickup takes a credited item off the ground; the pickup itself is the game's. A claim covers
// only the credited item: when that one is gone already, CCollectableItem::Carry takes the nearest OTHER yard item of
// the kind in reach (a new one of the kind may have come up since), and that real item is the game's own load, paid
// as usual.
static bool __fastcall CollectCarryHook(void *registry, void *, unsigned char *v, int kind) {
    int i = PersonSlot(v);
    if (i >= 0) {
        gCollectPaid[i] = gCollectClaim[i] == kind ? kind : -1;
        gCollectClaim[i] = -1;
    }
    bool held[2], up[2];
    for (int s = 0; s < 2; ++s) {
        held[s] = gCollectCredit[s].kind == kind && CreditHeld(s, gCollectCredit[s]);
        up[s] = YardSlot(s)[0] != 0;
    }
    bool result = CollectCarry(registry, v, kind);
    for (int s = 0; s < 2; ++s) {
        if (!held[s] || CreditHeld(s, gCollectCredit[s])) continue;
        if (i >= 0 && ((gCollectCredit[s].who >> i) & 1u)) gCollectPaid[i] = kind;
        gCollectCredit[s].used = false;        // gone: the next item there is a new one
    }
    for (int s = 0; s < 2; ++s)
        if (up[s] && !held[s] && !YardSlot(s)[0] && i >= 0) gCollectPaid[i] = -1;   // another item: the game's own
    return result;
}

// SetCarrying's Drop (a load put down, at the collection or at any interruption): a load marked paid gives nothing.
static void __fastcall CollectDropHook(void *registry, void *, unsigned char *v, int kind) {
    int i = PersonSlot(v);
    if (i >= 0) {
        bool paid = kind != -1 && gCollectPaid[i] == kind;
        gCollectPaid[i] = -1;
        if (paid) return;
    }
    CollectDrop(registry, v, kind);
}

static void InstallCollectTogether() {
    for (int i = 0; i < VillagerSlots; ++i) gCollectClaim[i] = gCollectPaid[i] = -1;
    // all three, or none
    unsigned char before[2][5];
    for (int k = 0; k < 5; ++k) {
        before[0][k] = ((const unsigned char *)0x486A24)[k];
        before[1][k] = ((const unsigned char *)0x486A37)[k];
    }
    if (!RedirectCall(0x486A24, 0x4135C0, (void *)&CollectCarryHook)) return;
    if (!RedirectCall(0x486A37, 0x413630, (void *)&CollectDropHook)) {
        WriteCode(0x486A24, before[0], 5);
        return;
    }
    if (!RedirectCall(0x441466, 0x413420, (void *)&CollectTogether)) {
        WriteCode(0x486A24, before[0], 5);
        WriteCode(0x486A37, before[1], 5);
    }
}
