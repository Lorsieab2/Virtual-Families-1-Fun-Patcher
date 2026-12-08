// vf1pets.dll -- "All Three Pets at Once", a companion of vf1fun.dll for Virtual Families 1.
// One feature, one DLL: nothing else is installed here.
//
// The owner (2026-12-07), word for word: "add a mod to vf1 to allow families to have all 3 pets at once!!!! (dog cat
// and turtle)", "allow us to pick them up and move them with the mouse", "in the cheats menu allow us to remove 1 or
// all pets!!" and "i like how vf2's pets are handled for vf1".
//
// THE STOCK GAME (every address below is the vanilla 1.01.00 executable's; VF1 has no ASLR).
// CPetManager PetManager (0x513CC0) already holds THIRTY pets, exactly as Virtual Families 2's does: CPet objects of
// 0x2BD8 bytes at +0x2BE4 (GetPet 0x4342B0: index 0..0x1D). Every one of its loops covers all thirty:
//   SaveState     0x4342D0   each pet's 0x30-byte record into the save (theGameState+0xE1F0, 30 x 0x30 = 0x5A0);
//   LoadState     0x434310   each pet reset (CPet::Reset 0x430F80), then its record read back (CPet::LoadState);
//   Iterate       0x4343E0   CPet::Update 0x431210 for each present pet (the house's update, 0x4455A4);
//   DrawPets      0x434410   each present pet on screen (the house's draw, 0x44596C);
//   CheckForPetClick 0x434650   the front-most pet under a point (the house's mouse-down, 0x44710E);
//   FindEmptySlot 0x434360   the first pet that is not present; SpawnPet 0x434780 = FindEmptySlot + CPet::Init.
// A pet: +0x1BA0 its index, +0x1BA4 / +0x1BA8 its picture's top-left in the world, +0x1BE0 its kind (cat 0, dog 1,
// turtle 2: the drop handler 0x443D9E), +0x1BE4 present.
// Only two places hold the family to ONE pet:
//   * the drop handler (0x443DB4): dropping a Pet Cat, Pet Dog or Pet Turtle asks "Replace your current pet?" (string
//     16) when pet 0 is present (PetExists(0), 0x443DBA), then empties the WHOLE manager (CPetManager::Reset 0x434260,
//     0x443DDE) and spawns the new pet in slot 0;
//   * the store's specials (0x449573 / 0x449597 / 0x4495BC): each pet is offered unless pet 0 is that animal.
// Nothing else reads a pet by number: the pets' own code walks them, plays their animations and has them follow a
// family member, and no family member's code reads a pet (docs/game-mechanics, Pets).
//
// THE VIRTUAL FAMILIES 2 MODEL (theMainScene, B212's own objects): a press on a pet remembers it; when the mouse then
// moves 15 pixels or more with the button down the pet is picked up (CPet::Pickup) and its feet follow the mouse,
// 20 pixels below it, every frame (SetFeetPos); letting go drops it there (CPet::Drop); a press and release without
// that move is a click, which startles the pet (CPet::Agitate) as before.
//
// WHAT THIS COMPANION DOES
//   * One of each: a family can have a cat, a dog and a turtle at once. Dropping a pet asks "Replace your current
//     pet?" only when the family already has THAT animal, and Yes replaces only that one (the game's own question and
//     its own SpawnPet into the first free slot). So a family has at most three pets, one of each kind.
//   * The store offers each pet unless the family already has that animal (any of its pets, not only pet 0).
//   * Pick up and move, as Virtual Families 2: press on a pet and move the mouse 15 pixels to pick it up; it hangs
//     from the mouse (its feet 20 pixels below the pointer, the pet still, its plans forgotten) until the button is
//     let go; it is then put down at the nearest spot the pets can walk on (the game's own search, 0x492E40, which
//     SpawnPet's drop uses too) and waits a moment before going about its business. A click without moving startles
//     it, as before (now when the button is let go, as in Virtual Families 2).
//   * Remove one pet, or all of them: vf1fun.dll's Cheat Upgrades window lists the pets and asks first; each pet is
//     emptied with the game's own CPet::Reset, as the stock drop handler empties every pet before a new one.
//
// THE SAVE STAYS THE STOCK GAME'S. The game already saves and loads all thirty pets: a save with three pets is a
// save the original game writes and reads itself (each pet comes back where the game puts a loaded pet), and an old
// save with one pet loads unchanged. Nothing is kept beside the save. With this patch off, the game still loads,
// draws and saves the three pets; only its own rules come back: a new pet dropped replaces ALL of them (asking first
// only when pet 0 is there), and the store looks at pet 0 alone.
//
// Loaded by vf1fun.dll (VF1Fun_Startup, theGame::Init's slot, before the real Init) only while the AllThreePets
// setting is on; the patcher installs this file only then. Installing is: setting -> every pin -> all the writes, or
// none: with anything not as the stock game has it, NOTHING is written and the game keeps its one pet.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

// ---------------------------------------------------------------- the game
static const unsigned kManager = 0x513CC0;
static const unsigned kFirstPet = 0x2BE4, kPetSize = 0x2BD8;
static const int kSlots = 30;
static const unsigned kIndex = 0x1BA0, kKind = 0x1BE0, kPresent = 0x1BE4;
static const int kCat = 0, kDog = 1, kTurtle = 2, kKinds = 3;

static const unsigned kPetExists = 0x434720, kManagerReset = 0x434260, kAgitate = 0x431710, kPetUpdate = 0x431210;
static const unsigned kDrawPets = 0x434410, kPetReset = 0x430F80, kSetFeet = 0x431670, kForgetPlans = 0x432810;
static const unsigned kPlanToWait = 0x434AB0, kNearestWalkable = 0x492E40, kCollisionMap = 0x8352E0;
static const unsigned kGameWindow = 0x500668;           // ldwGameWindow::Get() 0x4080B0 returns it
static const unsigned kCursorPos = 0x4083B0;            // ldwGameWindow::GetCursorPos(ldwPoint *) (the game's pixels)
static const unsigned kViewX = 0x895784, kViewY = 0x895788;   // the house's scroll: world = screen + view
static const unsigned kOffered = 0x4495DF, kNotOffered = 0x4495E6;   // the specials draw: list the item / next item

// VF2's numbers (theMainScene): a move of 15 pixels picks the pet up; its feet hang 0x14 pixels below the pointer.
static const int kPickupMove = 15, kHangBelow = 0x14;
static const int kWaitAfterDrop = 3;                    // PlanToWait's first argument: CPet::Init waits 1..5 (rand(5)+1)
static const int kWaitPose = 2;                         // ... and its second: CPet::Init's pose

struct ldwPoint { int x, y; };
typedef void (__thiscall *PetFn)(void *pet);
typedef void (__thiscall *PetOfFn)(void *pet, void *self);   // CPet::ForgetPlans(this, the pet): ret 4, as Init calls it
typedef void (__thiscall *PetPointFn)(void *pet, int x, int y);
typedef void (__thiscall *PetWaitFn)(void *pet, int seconds, int pose);
typedef ldwPoint *(__thiscall *NearestFn)(void *map, ldwPoint *out, int x, int y, int direction, bool exact);
typedef ldwPoint *(__thiscall *CursorFn)(void *window, ldwPoint *out);

static const PetFn PetReset = (PetFn)kPetReset;
static const PetFn Agitate = (PetFn)kAgitate;
static const PetOfFn ForgetPlans = (PetOfFn)kForgetPlans;
static const PetPointFn SetFeetPos = (PetPointFn)kSetFeet;
static const PetWaitFn PlanToWait = (PetWaitFn)kPlanToWait;
static const NearestFn NearestWalkable = (NearestFn)kNearestWalkable;
static const CursorFn CursorPos = (CursorFn)kCursorPos;

static unsigned char *Pet(int slot) { return (unsigned char *)(kManager + kFirstPet + (unsigned)slot * kPetSize); }
static bool Present(int slot) { return Pet(slot)[kPresent] != 0; }
static int KindOf(int slot) { return *(const int *)(Pet(slot) + kKind); }
static int SlotOf(const void *pet) {
    unsigned at = (unsigned)pet - (kManager + kFirstPet);
    if ((unsigned)pet < kManager + kFirstPet || at % kPetSize || at / kPetSize >= (unsigned)kSlots) return -1;
    return (int)(at / kPetSize);
}

// ---------------------------------------------------------------- status (read by the tests)
// magic 'VF1P', version, requested, installed, held (slot + 1, 0 none), pending (slot + 1, 0 none), pickups, drops,
// startles (clicks passed to the game's Agitate), removed (pets emptied by the cheat), replaced (by a drop's Yes)
struct PetsStatus {
    unsigned magic, version, requested, installed, held, pending, pickups, drops, startles, removed, replaced;
};
extern "C" __declspec(dllexport) volatile PetsStatus VF1Pets_Status = { 0x50314656u, 1u, 0, 0, 0, 0, 0, 0, 0, 0, 0 };

static bool gOn;

// ---------------------------------------------------------------- one of each
static bool KindOwned(int kind) {
    for (int s = 0; s < kSlots; ++s)
        if (Present(s) && KindOf(s) == kind) return true;
    return false;
}

// ---------------------------------------------------------------- holding a pet
static void *gHeld;                 // the pet in the hand (its CPet), or 0; read by UpdateEntry
static int gHeldSlot = -1, gPending = -1;
static ldwPoint gPress, gFeet;

static void Publish() {
    VF1Pets_Status.held = gHeldSlot >= 0 ? (unsigned)gHeldSlot + 1 : 0u;
    VF1Pets_Status.pending = gPending >= 0 ? (unsigned)gPending + 1 : 0u;
}

static void Forget(int slot) {
    if (gHeldSlot == slot) { gHeld = 0; gHeldSlot = -1; }
    if (gPending == slot) gPending = -1;
    Publish();
}

// The button is read from Windows (GetAsyncKeyState), never from SDL, as vf1slots.dll reads it: only vf1fsmouse.dll
// asks SDL for the mouse, so nothing is converted twice.
static bool LeftButtonDown() {
    int button = GetSystemMetrics(SM_SWAPBUTTON) ? VK_RBUTTON : VK_LBUTTON;
    return (GetAsyncKeyState(button) & 0x8000) != 0;
}

static bool Cursor(ldwPoint &p) {
    void *window = *(void **)kGameWindow;
    if (!window) return false;
    CursorPos(window, &p);
    return true;
}

static int Distance(int a, int b) { return a > b ? a - b : b - a; }

static void HangFromTheMouse(const ldwPoint &screen) {
    gFeet.x = screen.x + *(const int *)kViewX;
    gFeet.y = screen.y + *(const int *)kViewY + kHangBelow;
    SetFeetPos(gHeld, gFeet.x, gFeet.y);
}

static void PickUp(int slot, const ldwPoint &screen) {
    gPending = -1;
    gHeldSlot = slot;
    gHeld = Pet(slot);
    ForgetPlans(gHeld, gHeld);                           // what it was doing ends here (the game's own ForgetPlans)
    HangFromTheMouse(screen);
    ++VF1Pets_Status.pickups;
    Publish();
}

// Put down where the pets can walk: the game's own search for the nearest such spot (CPet::Init's spawn uses it),
// then CPet::Init's own order: the feet there, and a short wait in the pose a new pet starts in.
static void PutDown() {
    void *pet = gHeld;
    gHeld = 0;
    gHeldSlot = -1;
    ldwPoint at = gFeet;
    NearestWalkable((void *)kCollisionMap, &at, gFeet.x, gFeet.y, -1, false);
    SetFeetPos(pet, at.x, at.y);
    PlanToWait(pet, kWaitAfterDrop, kWaitPose);
    ++VF1Pets_Status.drops;
    Publish();
}

// Each frame the house draws its pets, before the game draws them (also while the game is paused).
static void Tick() {
    if (!gOn) return;
    if (gHeldSlot >= 0 && !Present(gHeldSlot)) Forget(gHeldSlot);   // emptied while in the hand (never by the game)
    if (gPending >= 0 && !Present(gPending)) Forget(gPending);
    if (gHeldSlot < 0 && gPending < 0) return;
    bool down = LeftButtonDown();
    ldwPoint p = { 0, 0 };
    bool where = Cursor(p);
    if (gHeldSlot >= 0) {
        if (down && where) HangFromTheMouse(p);
        else PutDown();                                  // where it was last drawn: the pointer's last place
        return;
    }
    if (!down) {                                         // a click: the game's own reaction to a click on a pet
        int slot = gPending;
        gPending = -1;
        Publish();
        Agitate(Pet(slot));
        ++VF1Pets_Status.startles;
        return;
    }
    if (where && (Distance(p.x, gPress.x) >= kPickupMove || Distance(p.y, gPress.y) >= kPickupMove))
        PickUp(gPending, p);
}

// ---------------------------------------------------------------- the game's calls, replaced
// The drop handler's PetExists(0) (0x443DBA): is there a pet of the kind being dropped?
static int __cdecl DropKindOwned(int kind) {
    return KindOwned(kind) ? 1 : 0;
}

// The drop handler's CPetManager::Reset (0x443DDE), reached when nothing is in the way or the question said Yes: only
// a pet of the kind being dropped is emptied (the game's own CPet::Reset, and the index the manager's Reset gives
// back), never the others. SpawnPet then puts the new pet into the first free slot, as stock.
static void EmptySlot(int slot) {
    Forget(slot);
    unsigned char *pet = Pet(slot);
    PetReset(pet);
    *(int *)(pet + kIndex) = slot;
}

static void __cdecl DropMakeRoom(int kind) {
    for (int s = 0; s < kSlots; ++s)
        if (Present(s) && KindOf(s) == kind) {
            EmptySlot(s);
            ++VF1Pets_Status.replaced;
        }
}

// The house's press on a pet (0x447125, CPet::Agitate): remembered, decided as the mouse moves (Tick).
static void __cdecl PetPressed(void *pet, int x, int y) {
    int slot = SlotOf(pet);
    if (!gOn || slot < 0 || gHeldSlot >= 0) { Agitate(pet); return; }
    gPending = slot;
    gPress.x = x;
    gPress.y = y;
    Publish();
}

// The store's specials (0x449573 / 0x449597 / 0x4495BC): offered unless the family has that animal.
static int __cdecl Owned(int kind) { return KindOwned(kind) ? 1 : 0; }

// ---------------------------------------------------------------- the entry thunks
// Every entry keeps ecx and edx as they came in (only eax, the answer, and the flags change), as vf1slots.dll's do.
static PetFn NextUpdate, NextDraw;

static __declspec(naked) void DropKindEntry() {          // replaces PetExists(index): thiscall, ret 4; esi = the kind
    __asm { push ecx
            push edx
            push esi
            call DropKindOwned
            add esp, 4
            pop edx
            pop ecx
            ret 4 }
}
static __declspec(naked) void DropRoomEntry() {          // replaces CPetManager::Reset: thiscall, ret; esi = the kind
    __asm { push ecx
            push edx
            push esi
            call DropMakeRoom
            add esp, 4
            pop edx
            pop ecx
            ret }
}
static __declspec(naked) void PressEntry() {             // replaces CPet::Agitate: thiscall, ret; edi, ebp = the press
    __asm { push ecx
            push edx
            push ebp
            push edi
            push ecx
            call PetPressed
            add esp, 12
            pop edx
            pop ecx
            ret }
}
static __declspec(naked) void UpdateEntry() {            // CPet::Update: the pet in the hand stays still
    __asm { cmp ecx, gHeld
            je held
            jmp dword ptr [NextUpdate]
    held:   ret }
}
static __declspec(naked) void DrawEntry() {              // CPetManager::DrawPets: thiscall, ret
    __asm { push ecx
            push edx
            call Tick
            pop edx
            pop ecx
            jmp dword ptr [NextDraw] }
}
static __declspec(naked) void OfferCatEntry() {
    __asm { push ecx
            push edx
            push 0
            call Owned
            add esp, 4
            pop edx
            pop ecx
            test eax, eax
            jnz owned
            push 0x4495DF                                // kOffered
            ret
    owned:  push 0x4495E6                                // kNotOffered
            ret }
}
static __declspec(naked) void OfferDogEntry() {
    __asm { push ecx
            push edx
            push 1
            call Owned
            add esp, 4
            pop edx
            pop ecx
            test eax, eax
            jnz owned
            push 0x4495DF                                // kOffered
            ret
    owned:  push 0x4495E6                                // kNotOffered
            ret }
}
static __declspec(naked) void OfferTurtleEntry() {
    __asm { push ecx
            push edx
            push 2
            call Owned
            add esp, 4
            pop edx
            pop ecx
            test eax, eax
            jnz owned
            push 0x4495DF                                // kOffered
            ret
    owned:  push 0x4495E6                                // kNotOffered
            ret }
}

// ---------------------------------------------------------------- the cheat (vf1fun.dll's Cheat Upgrades window)
// The pets now, in slot order: up to `cap` slots and kinds; the number of pets.
extern "C" __declspec(dllexport) int __cdecl VF1Pets_List(int *slots, int *kinds, int cap) {
    int n = 0;
    for (int s = 0; s < kSlots; ++s) {
        if (!Present(s)) continue;
        if (n < cap) {
            if (slots) slots[n] = s;
            if (kinds) kinds[n] = KindOf(s);
        }
        ++n;
    }
    return n;
}

// Empties one pet (1), or nothing when there is none in that slot (0).
extern "C" __declspec(dllexport) int __cdecl VF1Pets_Remove(int slot) {
    if (!gOn || slot < 0 || slot >= kSlots || !Present(slot)) return 0;
    EmptySlot(slot);
    ++VF1Pets_Status.removed;
    return 1;
}

// Empties every pet; the number emptied.
extern "C" __declspec(dllexport) int __cdecl VF1Pets_RemoveAll() {
    int n = 0;
    for (int s = 0; s < kSlots; ++s) n += VF1Pets_Remove(s);
    return n;
}

// ---------------------------------------------------------------- install: every pin, then all writes or none
struct Pin { unsigned va; unsigned len; const char *hex; };
static const Pin kPins[] = {
    { kPetExists, 16, "8b44240483f81d771350e881fbffff80" },
    { kManagerReset, 16, "56578bf9e8473efdff8907e8c0c20100" },
    { kAgitate, 16, "51568bf156e8263100008386d81b0000" },
    { kPetUpdate, 16, "568bf1568d8e74170000e8a143000056" },
    { kDrawPets, 16, "558bec83e4f883ec188b158457890053" },
    { kPetReset, 16, "53568bf1e8d726ffff8986c82b0000e8" },
    { kSetFeet, 16, "51568bf1e8a7ffffffd95c2404d94424" },
    { kForgetPlans, 16, "c7817017000000000000e921200000cc" },
    { kPlanToWait, 16, "83ec34a198ec4f0033c4894424308b54" },
    { kNearestWalkable, 16, "51538b5c241085db555657894c24107d" },
    { kCursorPos, 34, "568b7424088d46045056c70600000000c70000000000e803f5080083c4088bc65ec2" },
    { 0x4080B0, 6, "a168065000c3" },
    { 0x443DB4, 6, "53b9c03c5100" },                    // the drop handler: push ebx (0); mov ecx, PetManager
    { 0x443D9E, 15, "33f683ed3e740a83ed01750a8d7502" },  // ... its kinds into esi: cat 0, dog 1, turtle 2
    { 0x443DD9, 5, "b9c03c5100" },
    { 0x447119, 5, "b9c03c5100" },                      // the house's press: GetPet(the clicked one), then Agitate
    { 0x447123, 2, "8bc8" },
    { 0x4343F9, 2, "8bce" },                            // the update loop: mov ecx, esi (the pet)
    { 0x445967, 5, "b9c03c5100" },                      // the house's draw: mov ecx, PetManager
    { 0x449573, 6, "55b9c03c5100" },                    // the store's three pet checks (each written over: a jmp)
    { 0x449597, 6, "55b9c03c5100" },
    { 0x4495BC, 6, "55b9c03c5100" },
};
struct CallHook { unsigned site; unsigned target; };
static const CallHook kCalls[] = {
    { 0x443DBA, kPetExists },                           // the drop: is there a pet in the way?
    { 0x443DDE, kManagerReset },                        // the drop: empty the manager
    { 0x447125, kAgitate },                             // the house's press on a pet
    { 0x4343FB, kPetUpdate },                           // each present pet's update
    { 0x44596C, kDrawPets },                            // the house draws its pets
};
static const unsigned kStoreChecks[kKinds] = { 0x449573, 0x449597, 0x4495BC };

static unsigned CallTarget(unsigned at) { return at + 5 + *(const int *)(at + 1); }

static int Nibble(char c) { return c <= '9' ? c - '0' : c - 'a' + 10; }
static bool PinMatches(const Pin &p) {
    const unsigned char *at = (const unsigned char *)p.va;
    for (unsigned i = 0; i < p.len; ++i)
        if (at[i] != (unsigned char)(Nibble(p.hex[2 * i]) * 16 + Nibble(p.hex[2 * i + 1]))) return false;
    return true;
}

static bool WriteCode(unsigned va, const unsigned char *bytes, unsigned len) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, len, PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < len; ++i) ((volatile unsigned char *)va)[i] = bytes[i];
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)va, len, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)va, len);
    return restored != FALSE;
}

struct Write5 { unsigned va; unsigned char bytes[5], original[5]; };
static const unsigned kCallCount = sizeof kCalls / sizeof kCalls[0];
static const unsigned kWrites = kCallCount + kKinds;

static void *CallHandler(unsigned i) {
    switch (i) {
    case 0: return (void *)&DropKindEntry;
    case 1: return (void *)&DropRoomEntry;
    case 2: return (void *)&PressEntry;
    case 3: return (void *)&UpdateEntry;
    default: return (void *)&DrawEntry;
    }
}

static bool Install() {
    for (const Pin &p : kPins)
        if (!PinMatches(p)) return false;
    unsigned next[kCallCount];
    for (unsigned i = 0; i < kCallCount; ++i) {
        const CallHook &c = kCalls[i];
        if (*(const unsigned char *)c.site != 0xE8) return false;
        unsigned now = CallTarget(c.site);
        if (now != c.target) return false;              // only the stock call: no other companion is chained here
        next[i] = now;
    }
    static Write5 w[kWrites];
    for (unsigned i = 0; i < kCallCount; ++i) {
        w[i].va = kCalls[i].site;
        w[i].bytes[0] = 0xE8;
        *(int *)(w[i].bytes + 1) = (int)((unsigned)CallHandler(i) - (kCalls[i].site + 5));
    }
    void *const offers[kKinds] = { (void *)&OfferCatEntry, (void *)&OfferDogEntry, (void *)&OfferTurtleEntry };
    for (unsigned k = 0; k < (unsigned)kKinds; ++k) {   // a jmp over the check's first five bytes
        Write5 &c = w[kCallCount + k];
        c.va = kStoreChecks[k];
        c.bytes[0] = 0xE9;
        *(int *)(c.bytes + 1) = (int)((unsigned)offers[k] - (kStoreChecks[k] + 5));
    }
    NextUpdate = (PetFn)next[3];
    NextDraw = (PetFn)next[4];
    gOn = true;
    unsigned done = 0;
    for (; done < kWrites; ++done) {
        for (unsigned j = 0; j < 5; ++j) w[done].original[j] = ((const unsigned char *)w[done].va)[j];
        if (!WriteCode(w[done].va, w[done].bytes, 5)) break;
    }
    if (done != kWrites) {
        for (unsigned j = 0; j < done; ++j) WriteCode(w[j].va, w[j].original, 5);
        gOn = false;
        return false;
    }
    return true;
}

// ---------------------------------------------------------------- startup
static HMODULE ThisModule;

static bool SettingOn() {
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(ThisModule, path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    unsigned cut = n;
    while (cut > 0 && path[cut - 1] != L'\\') --cut;
    const wchar_t *name = L"settings.ini";
    for (unsigned i = 0; name[i]; ++i) { if (cut + 1 >= MAX_PATH) return false; path[cut++] = name[i]; }
    path[cut] = 0;
    return GetPrivateProfileIntW(L"Patches", L"AllThreePets", 0, path) == 1;
}

extern "C" __declspec(dllexport) int __cdecl VF1Pets_Startup() {
    static bool started = false;
    if (started) return (int)VF1Pets_Status.installed;
    started = true;
    bool on = SettingOn();
    VF1Pets_Status.requested = on ? 1u : 0u;
    if (!on || (unsigned)GetModuleHandleW(0) != 0x400000u) return 0;
    if (!Install()) return 0;
    VF1Pets_Status.installed = 1;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
