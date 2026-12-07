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

// ALL CHILDREN COLLECT TOGETHER (setting AllChildrenCollectTogether, off by default; Owner's Defaults ticks it).
// The owner (2026-12-07): "dropping one child on a mushroom or collectible makes all of them run over and collect it.
// even if it disappears, all the children will run over and collect that item exactly once"; "the running over and
// collecting it part is cosmetic but they already have it. incase they get interrupted it still counts when dropped".
// When a child is dropped on a yard collectible (not a mess), at that instant every OTHER child at home gets the
// item through the game's own Drop (0x413630 with that child and the kind: exactly what the end of a normal pickup
// calls), one copy each: a first one goes into the collection, a later one is sold online, with the same trophies.
// Then each of them walks over and bends where the item lay (the stock pickup's bend, without its carry), for show:
// nothing they do afterwards gives another copy. The dropped child's own pickup is the stock one, unchanged.
// Who counts is the game's own rules: a child is under 14 (age < 0x118, the line the drag itself draws at 0x445D87);
// a child takes part when the game would let the player drag them (0x445C2E: 0x48AFE0 present and not away from
// home, 0x445C67 health above 0), and any family member dropped on an item collects it (0x413420 has no age test).
typedef bool (__thiscall *NearbyCollectablesFn)(void *registry, void *villager);
typedef void (__thiscall *CollectDropFn)(void *registry, void *villager, int kind);
typedef void (__thiscall *PlanGoFn)(void *villager, int x, int y, int speed, int priority);
typedef void (__thiscall *PlanIntFn)(void *villager, int value);
typedef void (__thiscall *PlanAnimFn)(void *villager, int id, float value, int n);
typedef void (__thiscall *PlanFn)(void *villager);
typedef void (__thiscall *PlanStartFn)(void *villager, void *self);
typedef char *(__cdecl *GameStrncpyFn)(char *dest, const char *src, size_t n);
static const NearbyCollectablesFn ProcessNearbyCollectables = (NearbyCollectablesFn)0x413420;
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
// already have the item, so nothing they do afterwards can give another copy.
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

static bool __fastcall CollectTogether(void *registry, void *, unsigned char *dropped) {
    int claim[2], when[2];
    for (int i = 0; i < 2; ++i) {
        claim[i] = *(int *)(YardSlot(i) + 0x14);
        when[i] = *(int *)(YardSlot(i) + 0x18);
    }
    bool found = ProcessNearbyCollectables(registry, dropped);
    if (!found || !dropped || *(int *)(dropped + 0x2A34) >= kChildAge) return found;
    int id = *(int *)(dropped + 0x13538), item = -1;
    for (int i = 0; i < 2 && item < 0; ++i) {
        unsigned char *s = YardSlot(i);
        int kind = *(int *)(s + 4);
        if (s[0] && kind >= 0x4E && kind <= 0x7D && *(int *)(s + 0x14) == id &&
            (claim[i] != id || when[i] != *(int *)(s + 0x18)))
            item = i;   // the item this drop just claimed
    }
    if (item < 0) return found;
    unsigned char *s = YardSlot(item);
    int kind = *(int *)(s + 4), x = *(int *)(s + 0xC), y = *(int *)(s + 0x10);
    static wchar_t lines[VillagerSlots * (VF1_NAME_BOX_BYTES + 80) + 400];
    wchar_t itemName[64];
    CollectibleName(kind, itemName, 64);
    swprintf(lines, sizeof lines / sizeof lines[0], LOG_EN(L"Item: %ls\n"), itemName);
    // First every copy, at the drop (so an interrupted walk never loses one), then the walks over.
    int given = 0, who[VillagerSlots];
    bool owned[VillagerSlots];
    for (int i = 0; i < VillagerSlots; ++i) {
        unsigned char *v = Villager(i);
        if (v == dropped || !CollectingChild(i)) continue;
        owned[given] = CollectionCount(kind) > 0;
        float before = CurrentMoney();
        CollectDrop(registry, v, kind);
        float paid = CurrentMoney() - before;
        int sold = (int)(paid >= 0 ? paid + 0.5f : paid - 0.5f);
        wchar_t line[VF1_NAME_BOX_BYTES + 80];
        const wchar_t *name = NameW((const char *)(v + 0x2A44), 0x19);
        if (!owned[given])
            swprintf(line, sizeof line / sizeof line[0], LOG_EN(L"Collected by: %ls (new in the collection)\n"), name);
        else
            swprintf(line, sizeof line / sizeof line[0], LOG_EN(L"Collected by: %ls (a duplicate, sold online for $%d)\n"),
                     name, sold);
        wcscat_s(lines, sizeof lines / sizeof lines[0], line);
        who[given++] = i;
    }
    for (int k = 0; k < given; ++k)
        ShowCollecting(Villager(who[k]), x, y, CollectSay(kind, owned[k]));
    if (given && LogsRecord && id >= 0 && id < VillagerSlots) {
        wcscat_s(lines, sizeof lines / sizeof lines[0], LOG_EN(L"How: All Children Collect Together\n"));
        LogsRecord(LOG_EN(L"Collected together"), id, lines);
    }
    return found;
}

static void InstallCollectTogether() {
    RedirectCall(0x441466, 0x413420, (void *)&CollectTogether);
}
