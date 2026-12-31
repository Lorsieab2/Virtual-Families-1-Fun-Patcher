// vf1petfix.dll -- "Pet Fixes", a companion of vf1fun.dll for Virtual Families 1.
//
// The owner (2026-12-30), word for word: "dragging the pets in Virtual Fmilies 1 should also move the main scene/house
// with it, like Virtual Families 2. and they should make sounds when clicked (use the Virtual families 2 sounds for
// dogs, cats and turtles)" and "include the pet fixes in a single patch "Pet Fixes", default on in defaults and owners
// defaults". Before that (2026-12-07): "allow us to pick them up and move them with the mouse". Then (2026-12-31): "for
// vf1's pet moving with the cursor, can you make it so that it works like how villagers scroll the screen when picked
// up?" and "make the pet sounds louder".
//
// WHAT THIS COMPANION DOES, for one pet (the original game) or three (All Three Pets at Once, vf1pets.dll)
//   * Pick up and move, as Virtual Families 2: press on a pet and move the mouse 15 pixels to pick it up; it hangs
//     from the mouse (its feet 20 pixels below the pointer, the pet still, its plans forgotten) until the button is
//     let go; it is then put down at the nearest spot the pets can walk on (the game's own search, 0x492E40, which
//     SpawnPet's drop uses too) and waits a moment before going about its business.
//   * The house moves along exactly as with a family member in the hand (theMainScene's mouse move, 0x445F67): the
//     pointer steers the view, which moves towards it all the time, a pixel a frame for every 20 the pointer is from
//     the middle of the picture (400, 280), so faster the further out it is and still in the middle; the pointer counts
//     as at least 20 pixels inside the picture (60 at the bottom), and the ends of the house are the game's. (Only a
//     family member who is selected, not in the hand, has the scrolling at the edges, CWorldView's 0x496590.)
//   * A click without moving startles the pet (CPet::Agitate), as before, and it now makes a sound: Virtual Families
//     2's CPet::Agitate (0x4BC610) plays one of 9 dog sounds for a dog and one of 5 cat sounds for a cat. Its turtle
//     is silent there; here the turtle has Virtual Families 2's lizard sound, its only reptile's.
//
// THE SOUNDS are the files in "Pet Sounds" beside this DLL, loaded by the game's own ldwSoundFx at a pet's first click
// and played at the game's own sound volume. They are Virtual Families 2's made as loud as this game's own sounds
// (tools/louder_pet_sounds.py): as they were, a meow was 12 dB quieter. A file that is missing or does not load is not
// played; nothing else changes. Nothing is saved, so a save is the same with this patch on or off.
//
// Loaded by vf1fun.dll (VF1Fun_Startup) only while the PetFixes setting is on; the patcher installs this file only
// then. Installing is: setting -> every pin -> all the writes, or none.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

// ---------------------------------------------------------------- the game
static const unsigned kManager = 0x513CC0;
static const unsigned kFirstPet = 0x2BE4, kPetSize = 0x2BD8;
static const int kSlots = 30;
static const unsigned kKind = 0x1BE0, kPresent = 0x1BE4;
static const int kCat = 0, kDog = 1, kTurtle = 2;

static const unsigned kAgitate = 0x431710, kPetUpdate = 0x431210, kDrawPets = 0x434410;
static const unsigned kSetFeet = 0x431670, kForgetPlans = 0x432810;
static const unsigned kPlanToWait = 0x434AB0, kNearestWalkable = 0x492E40, kCollisionMap = 0x8352E0;
static const unsigned kGameWindow = 0x500668;           // ldwGameWindow::Get() 0x4080B0 returns it
static const unsigned kCursorPos = 0x4083B0;            // ldwGameWindow::GetCursorPos(ldwPoint *) (the game's pixels)
static const unsigned kView = 0x895784;                 // CWorldView: +0 / +4 the house's scroll (world = screen + view)
static const unsigned kEdgeScroll = 0x496590;           // CWorldView: scroll while this world point is at an edge
static const unsigned kSteer = 0x4965F0;                // CWorldView: move this much every frame
static const unsigned kStopScroll = 0x496630;           // CWorldView: stand still
static const unsigned kHouseRect = 0x4FE180;            // the house's part of the picture: 0, 0, 800, 561
static const unsigned kSoundCtor = 0x40C880;            // ldwSoundFx::ldwSoundFx(const char *file)
static const unsigned kSoundPlay = 0x40C8F0;            // ldwSoundFx::Play(bool loop)
static const unsigned kSoundVolume = 0x40C980;          // ldwSoundFx::SetVolume(float)
static const unsigned kMasterVolume = 0x569C18 + 0xF20; // CSound's sound volume (CSound::Play 0x44C390 uses it)
static const unsigned kSoundCount = 0x5008AC;           // how many ldwSoundFx there are: the last one closes fmod

// VF2's numbers (theMainScene): a move of 15 pixels picks the pet up; its feet hang 0x14 pixels below the pointer.
static const int kPickupMove = 15, kHangBelow = 0x14;
// This game's numbers for a family member in the hand (theMainScene's mouse move, 0x445F72..0x446018).
static const int kInside = 0x14, kInsideBottom = 0x3C;  // the pointer counts as at least this far inside the picture
static const int kMiddleX = 0x190, kMiddleY = 0x118, kPixelsPerStep = 20;
static const int kWaitAfterDrop = 3;                    // PlanToWait's first argument: CPet::Init waits 1..5 (rand(5)+1)
static const int kWaitPose = 2;                         // ... and its second: CPet::Init's pose

struct ldwPoint { int x, y; };
typedef void (__thiscall *PetFn)(void *pet);
typedef void (__thiscall *PetOfFn)(void *pet, void *self);   // CPet::ForgetPlans(this, the pet): ret 4, as Init calls it
typedef void (__thiscall *PetPointFn)(void *pet, int x, int y);
typedef void (__thiscall *PetWaitFn)(void *pet, int seconds, int pose);
typedef ldwPoint *(__thiscall *NearestFn)(void *map, ldwPoint *out, int x, int y, int direction, bool exact);
typedef ldwPoint *(__thiscall *CursorFn)(void *window, ldwPoint *out);
typedef void (__thiscall *ViewFn)(void *view);
typedef void (__thiscall *ViewPointFn)(void *view, int x, int y);
typedef void *(__thiscall *SoundCtorFn)(void *sound, const char *file);
typedef void (__thiscall *SoundPlayFn)(void *sound, bool loop);
typedef void (__thiscall *SoundVolumeFn)(void *sound, float volume);

static const PetFn Agitate = (PetFn)kAgitate;
static const PetOfFn ForgetPlans = (PetOfFn)kForgetPlans;
static const PetPointFn SetFeetPos = (PetPointFn)kSetFeet;
static const PetWaitFn PlanToWait = (PetWaitFn)kPlanToWait;
static const NearestFn NearestWalkable = (NearestFn)kNearestWalkable;
static const CursorFn CursorPos = (CursorFn)kCursorPos;
static const ViewPointFn Steer = (ViewPointFn)kSteer;
static const ViewFn StopScroll = (ViewFn)kStopScroll;
static const SoundCtorFn SoundCtor = (SoundCtorFn)kSoundCtor;
static const SoundPlayFn SoundPlay = (SoundPlayFn)kSoundPlay;
static const SoundVolumeFn SoundVolume = (SoundVolumeFn)kSoundVolume;

static unsigned char *Pet(int slot) { return (unsigned char *)(kManager + kFirstPet + (unsigned)slot * kPetSize); }
static bool Present(int slot) { return Pet(slot)[kPresent] != 0; }
static int KindOf(int slot) { return *(const int *)(Pet(slot) + kKind); }
static int SlotOf(const void *pet) {
    unsigned at = (unsigned)pet - (kManager + kFirstPet);
    if ((unsigned)pet < kManager + kFirstPet || at % kPetSize || at / kPetSize >= (unsigned)kSlots) return -1;
    return (int)(at / kPetSize);
}

// ---------------------------------------------------------------- status (read by the tests)
// magic 'VF1Q', version, requested, installed, held (slot + 1, 0 none), pending (slot + 1, 0 none), pickups, drops,
// startles (clicks passed to the game's Agitate), scrolls (frames a pet in the hand steered the view), sounds (played),
// sound (the last one's number + 1, in kSounds' order)
struct PetFixStatus {
    unsigned magic, version, requested, installed, held, pending, pickups, drops, startles, scrolls, sounds, sound;
};
extern "C" __declspec(dllexport) volatile PetFixStatus VF1PetFix_Status =
    { 0x51314656u, 1u, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };

static bool gOn;
static HMODULE ThisModule;

// ---------------------------------------------------------------- the sounds
static const char *const kSounds[] = {
    "sfx_catmeow.ogg", "sfx_catmeow_2.ogg", "sfx_catmeow_3.ogg", "sfx_catmeow_4.ogg", "sfx_catmeow_5.ogg",
    "sfx_dog.ogg", "sfx_dog_2.ogg", "sfx_dog_3.ogg", "sfx_dog_4.ogg", "sfx_dog_5.ogg", "sfx_dog_6.ogg",
    "sfx_dog_7.ogg", "sfx_dog_8.ogg", "sfx_dog_9.ogg",
    "sfx_lizard.ogg",
};
static const unsigned kSoundFiles = sizeof kSounds / sizeof kSounds[0];
struct Range { unsigned first, count; };
static const Range kOfKind[] = { { 0, 5 }, { 5, 9 }, { 14, 1 } };   // cat, dog, turtle
static void *gSound[kSoundFiles][1];                    // each an ldwSoundFx: one pointer, to its impl
static bool gTried[kSoundFiles];

// The impl's first field is fmod's sample, 0 when the file could not be read (0x40C808).
static bool SoundLoaded(unsigned i) { return gSound[i][0] && *(void **)gSound[i][0]; }

static void LoadPetSound(unsigned i) {
    gTried[i] = true;
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(ThisModule, path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return;
    while (n > 0 && path[n - 1] != L'\\') --n;
    const wchar_t *folder = L"Pet Sounds\\";
    for (unsigned k = 0; folder[k]; ++k) { if (n + 1 >= MAX_PATH) return; path[n++] = folder[k]; }
    for (unsigned k = 0; kSounds[i][k]; ++k) { if (n + 1 >= MAX_PATH) return; path[n++] = (wchar_t)kSounds[i][k]; }
    path[n] = 0;
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) return;
    // The game reads a sound by its name in the Sounds folder, so this one is reached from there (as VF2's songs are);
    // a path with letters outside the PC's code page works this way too.
    char file[96];
    unsigned m = 0;
    for (const char *p = "..\\Virtual Families 1 Patcher Files\\Pet Sounds\\"; *p; ++p) file[m++] = *p;
    for (const char *p = kSounds[i]; *p; ++p) file[m++] = *p;
    file[m] = 0;
    int before = *(volatile int *)kSoundCount;
    SoundCtor(gSound[i], file);
    // Not counted: the game closes fmod when its own last sound goes, and this one lives as long as the game does.
    if (*(volatile int *)kSoundCount == before + 1) *(volatile int *)kSoundCount = before;
}

// Never the game's random numbers: a click must not change what happens next in the family.
static unsigned Pick(unsigned count) {
    static unsigned state;
    if (!state) state = GetTickCount() | 1u;
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state % count;
}

static void PlayPetSound(int kind) {
    if (kind < kCat || kind > kTurtle) return;
    const Range &r = kOfKind[kind];
    unsigned i = r.first + Pick(r.count);
    if (!gTried[i]) LoadPetSound(i);
    if (!SoundLoaded(i)) return;
    SoundVolume(gSound[i], *(const float *)kMasterVolume);
    SoundPlay(gSound[i], false);
    ++VF1PetFix_Status.sounds;
    VF1PetFix_Status.sound = i + 1;
}

// ---------------------------------------------------------------- holding a pet
static void *gHeld;                 // the pet in the hand (its CPet), or 0; read by UpdateEntry and ScrollEntry
static int gHeldSlot = -1, gPending = -1;
static ldwPoint gPress, gFeet;

static void Publish() {
    VF1PetFix_Status.held = gHeldSlot >= 0 ? (unsigned)gHeldSlot + 1 : 0u;
    VF1PetFix_Status.pending = gPending >= 0 ? (unsigned)gPending + 1 : 0u;
}

static void Forget(int slot) {
    if (gHeldSlot == slot) { gHeld = 0; gHeldSlot = -1; StopScroll((void *)kView); }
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

// Where the thing in the hand is: the pointer, kept inside the house's part of the picture as a held person's is.
static ldwPoint InHand(const ldwPoint &screen) {
    const int *r = (const int *)kHouseRect;             // left, top, right, bottom
    ldwPoint p = screen;
    if (p.x < r[0] + kInside) p.x = r[0] + kInside;
    else if (p.x > r[2] - kInside) p.x = r[2] - kInside;
    if (p.y < r[1] + kInside) p.y = r[1] + kInside;
    else if (p.y > r[3] - kInsideBottom) p.y = r[3] - kInsideBottom;
    return p;
}

// The view moves towards the pointer, as with a held person; not while the game itself is taking the view somewhere.
static void SteerTheView(const ldwPoint &screen) {
    if (((const unsigned char *)kView)[8]) return;
    ldwPoint p = InHand(screen);
    Steer((void *)kView, (p.x - kMiddleX) / kPixelsPerStep, (p.y - kMiddleY) / kPixelsPerStep);
    ++VF1PetFix_Status.scrolls;
}

static int Distance(int a, int b) { return a > b ? a - b : b - a; }

static void HangFromTheMouse(const ldwPoint &screen) {
    ldwPoint p = InHand(screen);
    gFeet.x = p.x + ((const int *)kView)[0];
    gFeet.y = p.y + ((const int *)kView)[1] + kHangBelow;
    SetFeetPos(gHeld, gFeet.x, gFeet.y);
}

static void PickUp(int slot, const ldwPoint &screen) {
    gPending = -1;
    gHeldSlot = slot;
    gHeld = Pet(slot);
    ForgetPlans(gHeld, gHeld);                           // what it was doing ends here (the game's own ForgetPlans)
    HangFromTheMouse(screen);
    SteerTheView(screen);
    ++VF1PetFix_Status.pickups;
    Publish();
}

// Put down where the pets can walk: the game's own search for the nearest such spot (CPet::Init's spawn uses it),
// then CPet::Init's own order: the feet there, and a short wait in the pose a new pet starts in.
static void PutDown() {
    void *pet = gHeld;
    gHeld = 0;
    gHeldSlot = -1;
    StopScroll((void *)kView);
    ldwPoint at = gFeet;
    NearestWalkable((void *)kCollisionMap, &at, gFeet.x, gFeet.y, -1, false);
    SetFeetPos(pet, at.x, at.y);
    PlanToWait(pet, kWaitAfterDrop, kWaitPose);
    ++VF1PetFix_Status.drops;
    Publish();
}

// Each frame the house draws its pets, before the game draws them (also while the game is paused).
static void __cdecl Tick() {
    if (!gOn) return;
    if (gHeldSlot >= 0 && !Present(gHeldSlot)) Forget(gHeldSlot);   // emptied while in the hand (the cheat)
    if (gPending >= 0 && !Present(gPending)) Forget(gPending);
    if (gHeldSlot < 0 && gPending < 0) return;
    bool down = LeftButtonDown();
    ldwPoint p = { 0, 0 };
    bool where = Cursor(p);
    if (gHeldSlot >= 0) {
        if (down && where) { HangFromTheMouse(p); SteerTheView(p); }
        else PutDown();                                  // where it was last drawn: the pointer's last place
        return;
    }
    if (!down) {                                         // a click: the game's own reaction to a click on a pet
        int slot = gPending;
        gPending = -1;
        Publish();
        Agitate(Pet(slot));
        ++VF1PetFix_Status.startles;
        PlayPetSound(KindOf(slot));
        return;
    }
    if (where && (Distance(p.x, gPress.x) >= kPickupMove || Distance(p.y, gPress.y) >= kPickupMove))
        PickUp(gPending, p);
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

// ---------------------------------------------------------------- the entry thunks
// Every entry keeps ecx and edx as they came in, as vf1slots.dll's do.
static PetFn NextUpdate, NextDraw;
static ViewPointFn NextScroll;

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
static __declspec(naked) void ScrollEntry() {            // the selected person's edge scroll (x, y): thiscall, ret 8
    __asm { cmp gHeld, 0
            jne pet
            jmp dword ptr [NextScroll]
    pet:    ret 8 }                                      // a pet is in the hand: the view is the pet's
}

// ---------------------------------------------------------------- install: every pin, then all writes or none
struct Pin { unsigned va; unsigned len; const char *hex; };
static const Pin kPins[] = {
    { kAgitate, 16, "51568bf156e8263100008386d81b0000" },
    { kPetUpdate, 16, "568bf1568d8e74170000e8a143000056" },
    { kDrawPets, 16, "558bec83e4f883ec188b158457890053" },
    { kSetFeet, 16, "51568bf1e8a7ffffffd95c2404d94424" },
    { kForgetPlans, 16, "c7817017000000000000e921200000cc" },
    { kPlanToWait, 16, "83ec34a198ec4f0033c4894424308b54" },
    { kNearestWalkable, 16, "51538b5c241085db555657894c24107d" },
    { kCursorPos, 34, "568b7424088d46045056c70600000000c70000000000e803f5080083c4088bc65ec2" },
    { 0x4080B0, 6, "a168065000c3" },
    { 0x447119, 5, "b9c03c5100" },
    { 0x447123, 2, "8bc8" },
    { 0x4343F9, 2, "8bce" },
    { 0x445967, 5, "b9c03c5100" },
    { kEdgeScroll, 42, "80790800754e8b4424042b0183caff83f8287d0501510ceb143de40200007e0683410c01eb07c7410c00" },
    { kSteer, 21, "8b4424048b54240889410c895110c6410800c20800" },
    { kStopScroll, 14, "33d233c089410c895110885108c3" },
    { kSoundCtor, 16, "6aff687be84a0064a100000000505156" },
    { kSoundPlay, 7, "8b09e939ffffff" },
    { 0x40C830, 16, "568bf18b0685c07442803da208500000" },   // the impl's Play
    { kSoundVolume, 14, "8b01d9442404833800d950087425" },
    { 0x40C7DE, 7, "8305ac08500001" },   // the constructor counts itself
    { 0x40C801, 9, "e850b0080085c08906" },   // ... and keeps fmod's sample, or 0
    { 0x44C428, 6, "d985200f0000" },   // CSound::Play: the sound volume
    { 0x4455FC, 5, "b984578900" },   // mov ecx, the view
};
struct CallHook { unsigned site; unsigned target; };
static const CallHook kCalls[] = {
    { 0x447125, kAgitate },                             // the house's press on a pet
    { 0x4343FB, kPetUpdate },                           // each present pet's update
    { 0x44596C, kDrawPets },                            // the house draws its pets
    { 0x445601, kEdgeScroll },                          // the view follows the selected person
};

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

static void *CallHandler(unsigned i) {
    switch (i) {
    case 0: return (void *)&PressEntry;
    case 1: return (void *)&UpdateEntry;
    case 2: return (void *)&DrawEntry;
    default: return (void *)&ScrollEntry;
    }
}

static bool Install() {
    for (const Pin &p : kPins)
        if (!PinMatches(p)) return false;
    static Write5 w[kCallCount];
    for (unsigned i = 0; i < kCallCount; ++i) {
        const CallHook &c = kCalls[i];
        if (*(const unsigned char *)c.site != 0xE8) return false;
        if (CallTarget(c.site) != c.target) return false;   // only the stock call: no other companion is chained here
        w[i].va = c.site;
        w[i].bytes[0] = 0xE8;
        *(int *)(w[i].bytes + 1) = (int)((unsigned)CallHandler(i) - (c.site + 5));
    }
    NextUpdate = (PetFn)kPetUpdate;
    NextDraw = (PetFn)kDrawPets;
    NextScroll = (ViewPointFn)kEdgeScroll;
    gOn = true;
    unsigned done = 0;
    for (; done < kCallCount; ++done) {
        for (unsigned j = 0; j < 5; ++j) w[done].original[j] = ((const unsigned char *)w[done].va)[j];
        if (!WriteCode(w[done].va, w[done].bytes, 5)) break;
    }
    if (done != kCallCount) {
        for (unsigned j = 0; j < done; ++j) WriteCode(w[j].va, w[j].original, 5);
        gOn = false;
        return false;
    }
    return true;
}

// ---------------------------------------------------------------- startup
static bool SettingOn() {
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(ThisModule, path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    unsigned cut = n;
    while (cut > 0 && path[cut - 1] != L'\\') --cut;
    const wchar_t *name = L"settings.ini";
    for (unsigned i = 0; name[i]; ++i) { if (cut + 1 >= MAX_PATH) return false; path[cut++] = name[i]; }
    path[cut] = 0;
    return GetPrivateProfileIntW(L"Patches", L"PetFixes", 0, path) == 1;
}

extern "C" __declspec(dllexport) int __cdecl VF1PetFix_Startup() {
    static bool started = false;
    if (started) return (int)VF1PetFix_Status.installed;
    started = true;
    bool on = SettingOn();
    VF1PetFix_Status.requested = on ? 1u : 0u;
    if (!on || (unsigned)GetModuleHandleW(0) != 0x400000u) return 0;
    if (!Install()) return 0;
    VF1PetFix_Status.installed = 1;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
