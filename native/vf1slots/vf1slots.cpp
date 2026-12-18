// vf1slots.dll -- "Scrollable Item Slots (like the Decorate tab)", a companion of vf1fun.dll for Virtual Families 1.
// One feature, one DLL: nothing else is installed here.
//
// The owner (2026-12-04), word for word: "Add a scrollable items list (the item slots on the left) that acts like the
// vf2 decorate tab!!! For both vf1 and 2", and on how many: "should have the same amount of slots as the decorate
// tab. Items are remembered in a dll". And for every patch: "use dlls and outside files unless necessary!!!"
//
// THE STOCK GAME (every address below is the vanilla 1.01.00 executable's; VF1 has no ASLR).
// The item tray down the left of the house and the store is CToolTray ToolTray (0x8958E8): EIGHT places of 8 bytes,
// (item, uses) at +0 .. +0x3F; +0x88 the height of a place (60, the constructor 0x496E70), +0x8C/+0x90/+0x94/+0x98 the
// tray's rectangle (x -3..57, y 28..508); +0xA0 the place in the hand (-1 none), +0xA4 an item is being dragged,
// +0xA5 it is being used.
//   GetAvailableSlot 0x497330   the first empty place of the eight, else -1;
//   IsSlotAvailable  0x497350   GetAvailableSlot != -1: the store refuses a purchase with string 0x38A when it says
//                               no (0x44A169), A Small Package and the other events ask it first (0x41895F);
//   ItemInTray       0x497130   is the item (Male / Female Outfit 0x12 / 0x13 read as 0x40 / 0x41) in a place: the
//                               store refuses a second one with string 0x387 (0x44A154);
//   AddItem          0x4973E0   GetAvailableSlot, then (item, uses) into that place (every purchase, 0x449B58);
//   Draw             0x496F80   each place k at y = top + k * 60 (the house 0x440B24, the store 0x448EDC);
//   HandleMouseDown  0x497680   a click on a place with an item picks it up (the house 0x446341, the store
//                               0x449F30); a click on an empty place does nothing and returns false;
//   HandleMouseUp    0x497740   the drop: on another place the two swap (0x497520), elsewhere it is used;
//   Reset            0x497580   empties the eight and gives the two gloves (items 2 and 1, uses -1, never used up)
//                               and item 4; theGameState::Init calls it for a new family (0x4241C9);
//   LoadState        0x4975E0   the save's eight places (a bad item becomes 0), and the gloves back if missing;
//   SaveState        0x496EE0   the eight places, 0x40 bytes, into the save (theGameState+0xDBCC).
// So a family holds at most eight things in the tray, the two gloves included.
//
// THE VF2 DECORATE TAB, the model: CFurnitureManager's storage drawer holds 512 items (AddToStorage refuses at
// [this+1004h] >= 200h). It is a strip of cubes that scrolls when it is DRAGGED on a place without an item (HandleMouseDown
// on the strip, HandleMouseMove moving it), a click on an item picks it up, and an item added to it scrolls the strip
// so the new item shows (AddToStorage -> CalcStorageScrolling(true)). It has no arrows and no wheel.
//
// WHAT THIS COMPANION DOES. The tray becomes a window onto a list of 512 places, the Decorate tab's number, plus the
// two gloves. The gloves stay where they are in the tray and never scroll; the other places (six, as the game starts
// a family) show six places of the list, in order. The list is kept here and beside each save (below), never in the
// game's save.
//   * Drag the tray up or down, starting on an empty place (as the Decorate tab is dragged on an empty spot): every 60
//     pixels (one place) the window moves one place. A click on an item still picks it up, and dragging an item, a
//     drop on another place and using an item are the game's own, unchanged.
//   * The mouse wheel over the tray moves the window one place per notch (an addition: the Decorate tab has no wheel;
//     the game itself ignores the wheel everywhere).
//   * Nothing scrolls while an item is in the hand.
//   * When the eight places are full and the list has room, anything the game adds (a purchase, an event's item, the
//     patcher's Flea Market) scrolls the window to the list's first empty place, the way an item added to the Decorate
//     tab scrolls it into view, so the game's own AddItem fills it. IsSlotAvailable says yes while the list has room
//     and nothing is in the hand (then the window can move), so the store sells into the list; with 512 full, or an
//     item in the hand and no empty place shown, it says no as before.
//   * ItemInTray sees the whole list, so the store still refuses a second outfit of a kind.
//   * Each outfit's own picture (Fix Vanilla Game Bugs, vf1fun.dll outfits.inc) travels with it through the list:
//     vf1fun.dll lends this DLL two functions (VF1Slots_LinkOutfits).
// No arrow buttons: the game's own scroll arrows (images 0xC7 / 0xC8, 47 x 34) do not fit above the tray (28 pixels)
// or below it (the status bar starts at the tray's bottom), and the Decorate tab has none.
//
// THE SAVE STAYS THE STOCK GAME'S. The game saves the eight places it shows, exactly as it always does, so a save
// loads in the unpatched game with those eight, and the gloves are always among them. The rest of the list is kept in
// a sidecar beside the save:
//   "<save folder>\Virtual Families 1 Patcher Data\Item Slots\<save file>.dat"   (slots 1..5, never rotated)
// written after theGameState::Save(slot) and read after Load(slot). It names the eight places it was written with and
// is used only while the loaded save holds exactly those (the Outfits sidecar's rule): a save played in the unpatched
// game that changed the tray gives the eight places only, and the file is then moved aside as
// "...ldw.earlier-<k>.dat" before a new one is written, never deleted. A damaged file becomes
// "...ldw.unreadable-<k>.dat"; one another program holds is never replaced. Copy, Move and Delete Player Slot carry
// the files (patcher/vf1_copy_slot.py), as Back Up Saves does with the whole save folder.
//
// Loaded by vf1fun.dll (VF1Fun_Startup, theGame::Init's slot, before the real Init) only while the ScrollableItemSlots
// setting is on; the patcher installs this file only then. Installing is: setting -> every pin -> all the writes, or
// none: with anything not as the stock game has it, NOTHING is written and the tray is the game's own eight places.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <intrin.h>

#include "../common/save_route.h"

// ---------------------------------------------------------------- the game
static const unsigned kTray = 0x8958E8;
static const unsigned kPlaces = 8;
static const unsigned kPlaceHeight = 0x88, kLeft = 0x8C, kTop = 0x90, kRight = 0x94, kBottom = 0x98;
static const unsigned kInHand = 0xA0, kDragging = 0xA4, kUsing = 0xA5;
static const int kGloveA = 1, kGloveB = 2;              // uses -1, never used up; LoadState gives them back if missing
static const int kItems = 0x42;                         // LoadState keeps items 0 .. 0x41
static const int kMaleOutfit = 0x40, kFemaleOutfit = 0x41, kOutfitPictures = 50;

static const unsigned kFirstFree = 0x497330, kIsSlotAvailable = 0x497350, kItemInTray = 0x497130;
static const unsigned kDraw = 0x496F80, kMouseDown = 0x497680, kMouseUp = 0x497740, kReset = 0x497580;
static const unsigned kUpdateHint = 0x497360;           // CToolTray::UpdateHintText(place)
static const unsigned kGameWindow = 0x500668;           // ldwGameWindow::Get() 0x4080B0 returns it
static const unsigned kCursorPos = 0x4083B0;            // ldwGameWindow::GetCursorPos(ldwPoint *) (the game's pixels)
static const unsigned kGsVtableLoad = 0x4B5E68, kGsVtableSave = 0x4B5E6C;
static const unsigned kGsLoad = 0x424A50, kGsSave = 0x423790;
static const unsigned kMakePathSlot = 3;                // theGameState vtable +0xC: the save file's path

struct ldwPoint { int x, y; };
typedef void (__thiscall *TrayFn)(void *tray);
typedef bool (__thiscall *TrayPointFn)(void *tray, int x, int y);
typedef void (__thiscall *TrayPlaceFn)(void *tray, int place);
typedef ldwPoint *(__thiscall *CursorFn)(void *window, ldwPoint *out);
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);

static TrayFn NextDraw, NextReset;
static TrayPointFn NextDown, NextUp;
static GameStateSlotFn NextLoad, NextSave;
static const TrayPlaceFn UpdateHint = (TrayPlaceFn)kUpdateHint;
static const CursorFn CursorPos = (CursorFn)kCursorPos;

static unsigned char *Tray() { return (unsigned char *)kTray; }
static int *Place(unsigned k) { return (int *)(Tray() + k * 8); }
static int Field(unsigned at) { return *(int *)(Tray() + at); }
static bool Holding() { return Field(kInHand) != -1 || Tray()[kDragging] || Tray()[kUsing]; }
static bool Glove(int item) { return item == kGloveA || item == kGloveB; }

// ---------------------------------------------------------------- the outfits' pictures (vf1fun.dll outfits.inc)
typedef int (__cdecl *PictureOfFn)(int place);
typedef void (__cdecl *SetPictureFn)(int place, int picture);
static PictureOfFn PictureOf;
static SetPictureFn SetPicture;

// vf1fun.dll lends its two functions right after this DLL starts (only while Fix Vanilla Game Bugs keeps the
// pictures). Without them every outfit shows what the stock game shows.
extern "C" __declspec(dllexport) void __cdecl VF1Slots_LinkOutfits(PictureOfFn pictureOf, SetPictureFn setPicture) {
    PictureOf = pictureOf;
    SetPicture = setPicture;
}

// ---------------------------------------------------------------- status (read by the tests)
// magic 'VF1S', version, requested, installed, offset, window, hidden (items kept outside the window), lastLoad (0 none,
// 1 the list from the sidecar, 2 no sidecar, 3 a sidecar of another state of the save: not used, 4 damaged: moved
// aside, 5 shut: left as it is), lastSave (0 none, 1 written, 2 nothing to write, 3 failed, 4 shut: not written),
// scrolls (window moves)
struct SlotsStatus {
    unsigned magic, version, requested, installed, offset, window, hidden, lastLoad, lastSave, scrolls;
};
extern "C" __declspec(dllexport) volatile SlotsStatus VF1Slots_Status = { 0x53314656u, 1u, 0, 0, 0, 0, 0, 0, 0, 0 };

// ---------------------------------------------------------------- the list
// "should have the same amount of slots as the decorate tab": 512 places, as VF2's storage (AddToStorage, 200h).
static const unsigned kCapacity = 512;
static const unsigned kRoom = kCapacity + kPlaces;      // a window that grew by a place (a glove taken) never overflows
struct Entry { int item, uses, picture; };
static Entry gList[kRoom];
static unsigned gOffset, gWindow;                        // the tray shows gList[gOffset .. gOffset + gWindow)
static bool gOn;

static void Zero(void *p, unsigned n) { for (unsigned i = 0; i < n; ++i) ((volatile unsigned char *)p)[i] = 0; }

// The places that show the list, top to bottom: every place but the gloves'.
static unsigned Shown(unsigned *places) {
    unsigned n = 0;
    for (unsigned k = 0; k < kPlaces; ++k)
        if (!Glove(Place(k)[0])) places[n++] = k;
    return n;
}

static int PictureAt(unsigned place) {
    int item = Place(place)[0];
    if ((item != kMaleOutfit && item != kFemaleOutfit) || !PictureOf) return -1;
    int p = PictureOf((int)place);
    return p >= 0 && p < kOutfitPictures ? p : -1;
}

static void CountHidden() {
    unsigned n = 0;
    for (unsigned i = 0; i < kRoom; ++i)
        if (gList[i].item && (i < gOffset || i >= gOffset + gWindow)) ++n;
    VF1Slots_Status.hidden = n;
    VF1Slots_Status.offset = gOffset;
    VF1Slots_Status.window = gWindow;
}

// The list is the tray as it is now and nothing else (a new family, a load without a sidecar).
static void Rebase() {
    for (unsigned i = 0; i < kRoom; ++i) { gList[i].item = 0; gList[i].uses = 0; gList[i].picture = -1; }
    unsigned places[kPlaces];
    gWindow = Shown(places);
    gOffset = 0;
    for (unsigned j = 0; j < gWindow; ++j) {
        gList[j].item = Place(places[j])[0];
        gList[j].uses = Place(places[j])[1];
        gList[j].picture = PictureAt(places[j]);
    }
    CountHidden();
}

// The window's places as the tray holds them now (a swap, a purchase, an item used up) go back into the list.
static void Capture() {
    unsigned places[kPlaces];
    unsigned w = Shown(places);
    if (w > gWindow) {                                   // more places show than before: the rest moves down
        unsigned d = w - gWindow;
        for (unsigned i = kRoom - 1; i >= gOffset + w && i >= d; --i) gList[i] = gList[i - d];
    } else if (w < gWindow) {                            // fewer: the rest moves up
        unsigned d = gWindow - w;
        for (unsigned i = gOffset + w; i + d < kRoom; ++i) gList[i] = gList[i + d];
        for (unsigned i = kRoom - d; i < kRoom; ++i) { gList[i].item = 0; gList[i].uses = 0; gList[i].picture = -1; }
    }
    gWindow = w;
    for (unsigned j = 0; j < w; ++j) {
        Entry &e = gList[gOffset + j];
        e.item = Place(places[j])[0];
        e.uses = Place(places[j])[1];
        e.picture = PictureAt(places[j]);
    }
}

// The window shows gList[offset ..]: right after Capture (the same places).
static void Show(unsigned offset) {
    unsigned places[kPlaces];
    unsigned w = Shown(places);
    gOffset = offset;
    for (unsigned j = 0; j < w; ++j) {
        const Entry &e = gList[offset + j];
        Place(places[j])[0] = e.item;
        Place(places[j])[1] = e.uses;
        if (SetPicture) SetPicture((int)places[j], e.item ? e.picture : -1);
        UpdateHint(Tray(), (int)places[j]);
    }
    ++VF1Slots_Status.scrolls;
    CountHidden();
}

// How far the window can go: to one empty place after the list's last item (the Decorate tab's strip ends one cube
// after its last item), never past the 512.
static unsigned MaxOffset() {
    int last = -1;
    for (unsigned i = 0; i < kRoom; ++i)
        if (gList[i].item) last = (int)i;
    int top = last + 2 - (int)gWindow;
    int most = (int)kCapacity - (int)gWindow;
    if (top > most) top = most;
    return top > 0 ? (unsigned)top : 0u;
}

static void ScrollBy(int delta) {
    if (!gOn || Holding() || !delta) return;
    Capture();
    int to = (int)gOffset + delta;
    int most = (int)MaxOffset();
    if (to > most) to = most;
    if (to < 0) to = 0;
    if ((unsigned)to != gOffset) Show((unsigned)to);
}

// The list's first empty place outside the window, or -1 (the window is the tray, full when this is asked).
static int FreeEntry() {
    for (unsigned i = 0; i < kCapacity; ++i)
        if (!gList[i].item && (i < gOffset || i >= gOffset + gWindow)) return (int)i;
    return -1;
}

static int FirstEmptyPlace() {
    for (unsigned k = 0; k < kPlaces; ++k)
        if (Place(k)[0] == 0) return (int)k;
    return -1;
}

// ---------------------------------------------------------------- the tray's own functions, replaced
// GetAvailableSlot (thiscall, no argument): the first empty place, as stock; with the eight full and room in the list,
// the window moves to the list's first empty place first (nothing in the hand).
static int __cdecl FirstFree() {
    int k = FirstEmptyPlace();
    if (k >= 0 || !gOn || Holding()) return k;
    Capture();
    int e = FreeEntry();
    if (e < 0 || gWindow == 0) return -1;
    int to = e - ((int)gWindow - 1);
    int most = (int)kCapacity - (int)gWindow;
    if (to > most) to = most;
    if (to < 0) to = 0;
    Show((unsigned)to);
    return FirstEmptyPlace();
}

// IsSlotAvailable (thiscall, no argument): what FirstFree would find, without moving anything.
static bool __cdecl SlotAvailable() {
    if (FirstEmptyPlace() >= 0) return true;
    return gOn && !Holding() && gWindow > 0 && FreeEntry() >= 0;
}

// ItemInTray(item) (thiscall, ret 4): the eight places as stock, then the rest of the list.
static bool __cdecl ItemInTray(int item) {
    if (item == 0x12) item = kMaleOutfit;
    else if (item == 0x13) item = kFemaleOutfit;
    for (unsigned k = 0; k < kPlaces; ++k)
        if (Place(k)[0] == item) return true;
    if (!gOn) return false;
    for (unsigned i = 0; i < kRoom; ++i)
        if (gList[i].item == item && (i < gOffset || i >= gOffset + gWindow)) return true;
    return false;
}

// ---------------------------------------------------------------- dragging and the wheel
static volatile long gWheel;                             // notches turned since the last frame (+ = away from you)
static bool gDrag;
static int gDragY, gDragRest;
// The button is read from Windows (GetAsyncKeyState), never from SDL: only vf1fsmouse.dll asks SDL for the mouse,
// so nothing is converted twice (tests/test_fullscreen_mouse.py).
static bool LeftButtonDown() {
    int button = GetSystemMetrics(SM_SWAPBUTTON) ? VK_RBUTTON : VK_LBUTTON;
    return (GetAsyncKeyState(button) & 0x8000) != 0;
}

static int __cdecl WheelWatch(void *, void *event) {     // SDL_AddEventWatch: every event as SDL queues it
    const int *e = (const int *)event;
    if (e && e[0] == 0x403) _InterlockedExchangeAdd(&gWheel, e[5]);   // SDL_MOUSEWHEEL (2.0.3): type .. x +16, y +20
    return 1;
}

static bool InTray(int x, int y) {
    return x >= Field(kLeft) && x <= Field(kRight) && y >= Field(kTop) && y <= Field(kBottom);
}

static bool Cursor(ldwPoint &p) {
    void *window = *(void **)kGameWindow;
    if (!window) return false;
    CursorPos(window, &p);
    return true;
}

// Each frame the tray is drawn (the house and the store), before the game draws it.
static void Scroll() {
    int notches = (int)_InterlockedExchange(&gWheel, 0);
    ldwPoint p = { 0, 0 };
    bool where = (gDrag || notches) && Cursor(p);
    if (gDrag) {
        bool down = LeftButtonDown();
        if (!down || Holding() || !where) {
            gDrag = false;
        } else {
            int height = Field(kPlaceHeight) > 0 ? Field(kPlaceHeight) : 60;
            gDragRest += gDragY - p.y;                   // dragged up: the later places come up
            gDragY = p.y;
            while (gDragRest >= height) { ScrollBy(1); gDragRest -= height; }
            while (gDragRest <= -height) { ScrollBy(-1); gDragRest += height; }
        }
    }
    if (notches && where && InTray(p.x, p.y)) ScrollBy(-notches);
}

static void __cdecl DrawTray(void *tray) {
    if (gOn) Scroll();
    NextDraw(tray);
}

// A press on an empty place of the tray starts a drag (the game itself does nothing there and says so).
static bool __cdecl TrayDown(void *tray, int x, int y) {
    if (gOn && !Holding() && InTray(x, y)) {
        int height = Field(kPlaceHeight);
        int k = height > 0 ? (y - Field(kTop)) / height : -1;
        if (k >= 0 && k < (int)kPlaces && Place((unsigned)k)[0] == 0) {
            gDrag = true;
            gDragY = y;
            gDragRest = 0;
        }
    }
    return NextDown(tray, x, y);
}

static bool __cdecl TrayUp(void *tray, int x, int y) {
    gDrag = false;
    return NextUp(tray, x, y);
}

// theGameState::Init's Reset (a new family): the list is the new tray.
static void __cdecl TrayReset(void *tray);

// ---------------------------------------------------------------- the sidecar
// 6252 bytes, little-endian: "VF1SLOTS", version 1, the game tag "VF1V101", the file's size (24 bytes); what it
// describes: the eight places as saved (item, uses: 64 bytes); the window's offset, the window's places and the
// list's size (512); the 512 places (item, uses, picture: -1, or 0..49 for an outfit); the FNV-1a 64 of everything
// before it.
static const unsigned kFileVersion = 1;
static const unsigned kBind = 24, kHead = kBind + kPlaces * 8, kEntries = kHead + 12;
static const unsigned kFileSize = kEntries + kCapacity * 12 + 8;

static void Put32(unsigned char *p, unsigned v) { p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8); p[2] = (unsigned char)(v >> 16); p[3] = (unsigned char)(v >> 24); }
static unsigned Get32(const unsigned char *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((unsigned)p[3] << 24); }
static bool Same(const unsigned char *a, const char *b, unsigned n) {
    for (unsigned i = 0; i < n; ++i) if (a[i] != (unsigned char)b[i]) return false;
    return true;
}
static unsigned long long Fnv(const unsigned char *p, unsigned n) {
    unsigned long long h = 0xCBF29CE484222325ull;
    for (unsigned i = 0; i < n; ++i) { h ^= p[i]; h *= 0x100000001B3ull; }
    return h;
}

static void Encode(unsigned char *out) {
    Zero(out, kFileSize);
    const char *magic = "VF1SLOTS", *tag = "VF1V101";
    for (unsigned i = 0; i < 8; ++i) { out[i] = (unsigned char)magic[i]; out[12 + i] = (unsigned char)(i < 7 ? tag[i] : 0); }
    Put32(out + 8, kFileVersion);
    Put32(out + 20, kFileSize);
    for (unsigned k = 0; k < kPlaces; ++k) {
        Put32(out + kBind + k * 8, (unsigned)Place(k)[0]);
        Put32(out + kBind + k * 8 + 4, (unsigned)Place(k)[1]);
    }
    Put32(out + kHead, gOffset);
    Put32(out + kHead + 4, gWindow);
    Put32(out + kHead + 8, kCapacity);
    for (unsigned i = 0; i < kCapacity; ++i) {
        Put32(out + kEntries + i * 12, (unsigned)gList[i].item);
        Put32(out + kEntries + i * 12 + 4, (unsigned)gList[i].uses);
        Put32(out + kEntries + i * 12 + 8, (unsigned)gList[i].picture);
    }
    unsigned long long sum = Fnv(out, kFileSize - 8);
    Put32(out + kFileSize - 8, (unsigned)sum);
    Put32(out + kFileSize - 4, (unsigned)(sum >> 32));
}

// 1: it describes the tray now, the list is taken from it; 0: valid, but for another state of the save; -1: damaged.
static int Decode(const unsigned char *in, unsigned n) {
    if (n != kFileSize || !Same(in, "VF1SLOTS", 8) || !Same(in + 12, "VF1V101\0", 8) || Get32(in + 8) != kFileVersion
        || Get32(in + 20) != kFileSize)
        return -1;
    unsigned long long sum = Fnv(in, n - 8);
    if (Get32(in + n - 8) != (unsigned)sum || Get32(in + n - 4) != (unsigned)(sum >> 32)) return -1;
    unsigned offset = Get32(in + kHead), window = Get32(in + kHead + 4);
    if (Get32(in + kHead + 8) != kCapacity || window > kPlaces || offset + window > kCapacity) return -1;
    for (unsigned i = 0; i < kCapacity; ++i) {
        int item = (int)Get32(in + kEntries + i * 12), picture = (int)Get32(in + kEntries + i * 12 + 8);
        bool outfit = item == kMaleOutfit || item == kFemaleOutfit;
        if (item < 0 || item >= kItems || Glove(item)) return -1;
        if (picture != -1 && (!outfit || picture < 0 || picture >= kOutfitPictures)) return -1;
    }
    for (unsigned k = 0; k < kPlaces; ++k)
        if ((unsigned)Place(k)[0] != Get32(in + kBind + k * 8) || (unsigned)Place(k)[1] != Get32(in + kBind + k * 8 + 4))
            return 0;
    unsigned places[kPlaces];
    if (Shown(places) != window) return 0;
    for (unsigned j = 0; j < window; ++j) {                 // the window in the file is the tray's places, in order
        const unsigned char *e = in + kEntries + (offset + j) * 12;
        if ((int)Get32(e) != Place(places[j])[0] || (int)Get32(e + 4) != Place(places[j])[1]) return -1;
    }
    for (unsigned i = 0; i < kRoom; ++i) {
        gList[i].item = i < kCapacity ? (int)Get32(in + kEntries + i * 12) : 0;
        gList[i].uses = i < kCapacity ? (int)Get32(in + kEntries + i * 12 + 4) : 0;
        gList[i].picture = i < kCapacity ? (int)Get32(in + kEntries + i * 12 + 8) : -1;
    }
    gOffset = offset;
    gWindow = window;
    for (unsigned j = 0; j < window; ++j)                   // the window's pictures are the Outfits sidecar's
        gList[offset + j].picture = PictureAt(places[j]);
    return 1;
}

// Every path buffer of the file: the router's own (../common/save_route.h), so its deepest place fits; a path past
// MAX_PATH (a deep save folder) is read, written and set aside by its long form (../common/long_path.h). A name that
// does not fit is refused, never cut.
static const unsigned kPathCap = VF1_ROUTE_CAP;
static unsigned Append(char *out, unsigned n, const char *s) {
    while (*s && n + 1 < kPathCap) out[n++] = *s++;
    out[n] = 0;
    return n;
}
static unsigned AppendNumber(char *out, unsigned n, unsigned v) {
    char d[12];
    unsigned k = 0;
    do { d[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
    while (k && n + 1 < kPathCap) out[n++] = d[--k];
    out[n] = 0;
    return n;
}

// The router's last answer (Paths): the older layout's place, where an earlier family's file is set aside, and the
// link found on the way to the save's own place, if any.
static Vf1Route gRoute;

// The slot's file where the router (native/common/save_route.h) puts it: the older layout's "<save folder>\Virtual
// Families 1 Patcher Data\Item Slots\<save file>.dat" or the save's own "...\Virtual Families 1 Patcher\Save <S>\Data\
// Item Slots\<save file>.dat" (folder: up to "Item Slots"; data: the folder above it).
static bool Paths(void *state, int slot, char *data, char *folder, char *file) {
    const char *save = ((MakePathFn)(*(void ***)state)[kMakePathSlot])(state, slot);
    if (!save) return false;
    unsigned n = 0, cut = 0;
    while (save[n]) { if (save[n] == '\\' || save[n] == '/') cut = n + 1; if (++n >= MAX_PATH) return false; }
    if (cut == 0 || cut == n) return false;
    if (!vf1_route_sidecar(&gRoute, save, "Item Slots", ".dat")) return false;
    Append(data, 0, gRoute.parent);
    Append(folder, 0, gRoute.folder);
    unsigned p = Append(file, 0, gRoute.path);
    return p + 1 < kPathCap && vf1_route_len(gRoute.older) + 1 < kPathCap;
}

// "<name>.ldw.<kind>-<k>.dat" beside it (or beside `name`, another place of the same file); true when the file has
// moved. It is never deleted. When it has not, `error` (if given) says why: Windows' error.
static bool MoveAside(const char *path, const char *kind, const char *name = 0, DWORD *error = 0) {
    char aside[kPathCap];
    const char *base = name ? name : path;
    unsigned n = 0;
    while (base[n]) ++n;
    unsigned m = 0;
    while (kind[m]) ++m;
    if (error) *error = ERROR_BAD_PATHNAME;
    // "<name less .dat>.<kind>-<k>.dat": a set-aside name that does not fit is refused (the file stays), never cut
    if (n < 4 || n - 4 + 1 + m + 1 + 3 + 4 + 1 > kPathCap) return false;
    for (unsigned k = 1; k < 1000; ++k) {
        unsigned a = 0;
        for (; a < n - 4; ++a) aside[a] = base[a];
        aside[a] = 0;
        a = Append(aside, a, ".");
        a = Append(aside, a, kind);
        a = Append(aside, a, "-");
        a = AppendNumber(aside, a, k);
        a = Append(aside, a, ".dat");
        if (vf2_long_MoveFileEx(path, aside, 0)) return true;
        DWORD e = GetLastError();
        if (error) *error = e;
        if (e != ERROR_ALREADY_EXISTS && e != ERROR_FILE_EXISTS) return false;
    }
    return false;
}

static int gListSlot = -1;                               // the slot whose save the list belongs to (-1: a new family)
static bool gListHasFile;                                // the list came from, or was written to, that slot's file
static bool gShut[6];                                    // a slot's file is there but could not be read: never replaced

static void AfterLoad(void *state, int slot) {
    Rebase();
    gListSlot = slot;
    gListHasFile = false;
    gShut[slot] = false;
    char data[kPathCap], folder[kPathCap], path[kPathCap];
    if (!Paths(state, slot, data, folder, path)) { VF1Slots_Status.lastLoad = 2; return; }
    HANDLE h = INVALID_HANDLE_VALUE;
    DWORD error = 0;
    for (unsigned k = 0; k < 5; ++k) {
        h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
        if (h != INVALID_HANDLE_VALUE) break;
        error = GetLastError();
        if (error != ERROR_SHARING_VIOLATION && error != ERROR_LOCK_VIOLATION && error != ERROR_ACCESS_DENIED) break;
        Sleep(k == 0 ? 10 : k == 1 ? 40 : k == 2 ? 200 : k == 3 ? 750 : 0);   // about a second in all; a short hold waits 10 ms
    }
    if (h == INVALID_HANDLE_VALUE) {
        if (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND) { VF1Slots_Status.lastLoad = 2; return; }
        gShut[slot] = true;
        VF1Slots_Status.lastLoad = 5;
        return;
    }
    static unsigned char file[kFileSize + 1];
    DWORD got = 0;
    BOOL ok = ReadFile(h, file, sizeof file, &got, 0);
    CloseHandle(h);
    if (!ok) { gShut[slot] = true; VF1Slots_Status.lastLoad = 5; return; }
    int r = Decode(file, got);
    if (r > 0) {
        gListHasFile = true;
        VF1Slots_Status.lastLoad = 1;
    } else if (r == 0) {
        VF1Slots_Status.lastLoad = 3;                    // kept as it is until the next save moves it aside
    } else {
        Rebase();
        if (MoveAside(path, "unreadable", 0, &error)) {
            VF1Slots_Status.lastLoad = 4;
        } else {
            vf1_route_aside_failed(path, error);         // never silent: vf1slots.log names the file and the error
            gShut[slot] = true;
            VF1Slots_Status.lastLoad = 5;
        }
    }
    CountHidden();
}

static void AfterSave(void *state, int slot) {
    if (gShut[slot]) { VF1Slots_Status.lastSave = 4; return; }
    char data[kPathCap], folder[kPathCap], path[kPathCap], temp[kPathCap];
    if (!Paths(state, slot, data, folder, path)) { VF1Slots_Status.lastSave = 3; return; }
    Capture();
    CountHidden();
    bool there = vf2_long_GetFileAttributes(path) != INVALID_FILE_ATTRIBUTES;
    bool ours = there && gListSlot == slot && gListHasFile;
    // A file that is not this list's (an earlier family's after a start over, or one that did not match the loaded
    // save) is moved aside at every save, even one with nothing beyond the eight places: left in place it could
    // match a later save of the same eight places and bring that other list back (Codex, PR #144).
    // An earlier family's file never moves (docs/per-save-folders.md section 3): it is set aside in the older layout's
    // folder whichever place it was read from, so no wipe of the save's own folder reaches it.
    // Both layouts can hold a file (save_route.h rule 5): each is set aside, routed again after each, or the next load
    // would route to the one left and bring the earlier family's hidden items back (Codex, PR #319). The list is still
    // written where the router answered first.
    static Vf1Route first;
    first = gRoute;
    char other[kPathCap];
    Append(other, 0, path);
    for (int k = 0; k < 2 && there && !ours; ++k) {
        if (gRoute.own) vf1_route_make_older_folders(&gRoute);
        DWORD error = 0;
        if (!MoveAside(other, "earlier", gRoute.older, &error)) {
            vf1_route_earlier_aside_failed(other, error);    // never silent: vf1slots.log names the file and the error
            gShut[slot] = true;
            VF1Slots_Status.lastSave = 4;
            return;
        }
        if (!Paths(state, slot, data, folder, other)) { VF1Slots_Status.lastSave = 3; return; }
        there = vf2_long_GetFileAttributes(other) != INVALID_FILE_ATTRIBUTES;
    }
    gRoute = first;
    Append(data, 0, gRoute.parent);
    Append(folder, 0, gRoute.folder);
    if (!VF1Slots_Status.hidden && !ours) {
        VF1Slots_Status.lastSave = 2;                    // nothing beyond the eight places: no file is needed
        gListSlot = slot;
        return;
    }
    static unsigned char file[kFileSize];
    Encode(file);
    vf2_long_CreateDirectory(data, 0);
    vf2_long_CreateDirectory(folder, 0);
    // its temporary file: beside it, or in the older place when that file's own place is a link (save_route.h)
    char helperLink[VF1_ROUTE_CAP + VF1_ROUTE_HELPER_ROOM];
    if (!vf1_route_temp(path, gRoute.link, ".tmp", temp, sizeof temp, helperLink, sizeof helperLink)) {
        VF1Slots_Status.lastSave = 3;
        return;
    }
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) { VF1Slots_Status.lastSave = 3; return; }
    DWORD written = 0;
    BOOL ok = WriteFile(h, file, kFileSize, &written, 0) && written == kFileSize;
    if (ok) ok = FlushFileBuffers(h);
    CloseHandle(h);
    if (!ok || !vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING)) {
        vf2_long_DeleteFile(temp);
        VF1Slots_Status.lastSave = 3;
        return;
    }
    gListSlot = slot;
    gListHasFile = true;
    VF1Slots_Status.lastSave = 1;
    vf1_route_note(&gRoute);             // a link on the way to the save's own folder: written at the older place
    vf1_route_note_at(helperLink, temp);   // its temporary file written in the older place because of a link
}

static bool __fastcall GameStateLoad(void *state, void *, int slot) {
    bool ok = NextLoad(state, slot);
    if (ok && slot >= 1 && slot <= 5) AfterLoad(state, slot);
    return ok;
}

static bool __fastcall GameStateSave(void *state, void *, int slot) {
    bool ok = NextSave(state, slot);
    if (ok && slot >= 1 && slot <= 5) AfterSave(state, slot);
    return ok;
}

static void __cdecl TrayReset(void *tray) {
    NextReset(tray);
    gDrag = false;
    Rebase();
    gListSlot = -1;                                      // a new family: a file in its slot is an earlier family's
    gListHasFile = false;
    // A file that could not be read at load (another program held it) was the earlier family's: the new family's
    // first save sets it aside (.earlier-<k>, never deleted) and writes its own list. If it is still held, that
    // move fails and the slot is shut again; the file is never replaced.
    for (unsigned s = 0; s < sizeof(gShut) / sizeof(gShut[0]); ++s) gShut[s] = false;
}

// ---------------------------------------------------------------- the entry thunks
// The game's own callers may count on registers its tray functions leave alone: AddItem (0x4973E0) uses ecx (the
// tray) right after GetAvailableSlot returns, which never writes ecx (the compiler knew). So every entry this DLL
// puts in the game keeps ecx and edx exactly as they came in (only eax, the answer, and the flags change), and passes
// the tray (ecx) and the arguments to the C functions above.
static __declspec(naked) void FirstFreeEntry() {
    __asm { push ecx
            push edx
            call FirstFree
            pop edx
            pop ecx
            ret }
}
static __declspec(naked) void SlotAvailableEntry() {
    __asm { push ecx
            push edx
            call SlotAvailable
            pop edx
            pop ecx
            ret }
}
static __declspec(naked) void ItemInTrayEntry() {         // thiscall (item), ret 4
    __asm { push ecx
            push edx
            push dword ptr [esp + 12]
            call ItemInTray
            add esp, 4
            pop edx
            pop ecx
            ret 4 }
}
static __declspec(naked) void DrawTrayEntry() {           // thiscall (), ret
    __asm { push ecx
            push edx
            push ecx
            call DrawTray
            add esp, 4
            pop edx
            pop ecx
            ret }
}
static __declspec(naked) void TrayResetEntry() {          // thiscall (), ret
    __asm { push ecx
            push edx
            push ecx
            call TrayReset
            add esp, 4
            pop edx
            pop ecx
            ret }
}
static __declspec(naked) void TrayDownEntry() {           // thiscall (x, y), ret 8
    __asm { push ecx
            push edx
            push dword ptr [esp + 16]
            push dword ptr [esp + 16]
            push ecx
            call TrayDown
            add esp, 12
            pop edx
            pop ecx
            ret 8 }
}
static __declspec(naked) void TrayUpEntry() {             // thiscall (x, y), ret 8
    __asm { push ecx
            push edx
            push dword ptr [esp + 16]
            push dword ptr [esp + 16]
            push ecx
            call TrayUp
            add esp, 12
            pop edx
            pop ecx
            ret 8 }
}

// ---------------------------------------------------------------- install: every pin, then all writes or none
struct Pin { unsigned va; unsigned len; const char *hex; };
static const Pin kPins[] = {
    { kFirstFree, 20, "33c0833cc100740b83c00183f8087cf283c8ffc3" },
    { kIsSlotAvailable, 16, "e8dbffffff33c983f8ff0f95c18ac1c3" },
    { kItemInTray, 53, "8b54240483fa127507ba40000000eb0a83fa137505ba4100000033c08d6424003914c1740d83c00183f8087cf332c0c20400b001c2" },
    { 0x497310, 32, "8b4424082b819000000099f7b98800000085c07c0583f8087c0383c8ffc20800" },   // PointToSlot: the layout
    { kMouseDown, 32, "568bf18b4c24083b8e8c0000000f8c8e0000003b8e940000000f8f820000008b" },
    { kMouseUp, 32, "53568bf18b9ea000000083fbffc6869c0000000075075e32c05bc2080080bea5" },
    { kReset, 32, "56578bf133ff578bcec704fe00000000e8cbfdffff83c70183ff087ce96aff6a" },
    { kDraw, 32, "5356578bf133ff80bea40000000074083bbea0000000743a8b1cfe85db74338b" },
    { kCursorPos, 34, "568b7424088d46045056c70600000000c70000000000e803f5080083c4088bc65ec2" },
    { 0x4080B0, 6, "a168065000c3" },
    { 0x4241C4, 5, "b9e8588900" },                                                            // mov ecx, ToolTray
};
struct CallHook { unsigned site; unsigned target; };
static const CallHook kCalls[] = {
    { 0x440B24, kDraw }, { 0x448EDC, kDraw },             // the house's and the store's tray draw
    { 0x446341, kMouseDown }, { 0x449F30, kMouseDown },   // their press
    { 0x445A36, kMouseUp }, { 0x449F07, kMouseUp },       // their release
    { 0x4241C9, kReset },                                 // theGameState::Init's tray reset
};

static unsigned ImageEnd() {
    const unsigned char *base = (const unsigned char *)0x400000;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    return 0x400000u + nt->OptionalHeader.SizeOfImage;
}
static bool InExe(unsigned va) { return va >= 0x400000u && va < ImageEnd(); }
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

static bool WriteSlot(unsigned va, unsigned value) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, 4, PAGE_READWRITE, &old)) return false;
    *(volatile unsigned *)va = value;
    DWORD ignored = 0;
    VirtualProtect((void *)va, 4, old, &ignored);
    return true;
}

struct Write5 { unsigned va; unsigned char bytes[5], original[5]; };
static const unsigned kWrites = 3 + sizeof kCalls / sizeof kCalls[0];

static void *CallHandler(unsigned i) {
    switch (i) {
    case 0: case 1: return (void *)&DrawTrayEntry;
    case 2: case 3: return (void *)&TrayDownEntry;
    case 4: case 5: return (void *)&TrayUpEntry;
    default: return (void *)&TrayResetEntry;
    }
}

static bool Install() {
    for (const Pin &p : kPins)
        if (!PinMatches(p)) return false;
    unsigned next[sizeof kCalls / sizeof kCalls[0]];
    for (unsigned i = 0; i < sizeof kCalls / sizeof kCalls[0]; ++i) {
        const CallHook &c = kCalls[i];
        if (*(const unsigned char *)c.site != 0xE8) return false;
        unsigned now = CallTarget(c.site);
        if (now != c.target && InExe(now)) return false;     // the stock function, or a companion's wrapper of it
        next[i] = now;
    }
    if (next[0] != next[1] || next[2] != next[3] || next[4] != next[5]) return false;
    unsigned load = *(const unsigned *)kGsVtableLoad, save = *(const unsigned *)kGsVtableSave;
    if ((load != kGsLoad && InExe(load)) || (save != kGsSave && InExe(save))) return false;

    static Write5 w[kWrites];
    const unsigned entries[3] = { kFirstFree, kIsSlotAvailable, kItemInTray };
    void *const replaced[3] = { (void *)&FirstFreeEntry, (void *)&SlotAvailableEntry, (void *)&ItemInTrayEntry };
    for (unsigned i = 0; i < 3; ++i) {                       // a jmp at the function's first instruction
        w[i].va = entries[i];
        w[i].bytes[0] = 0xE9;
        *(int *)(w[i].bytes + 1) = (int)((unsigned)replaced[i] - (entries[i] + 5));
    }
    for (unsigned i = 0; i < sizeof kCalls / sizeof kCalls[0]; ++i) {
        Write5 &c = w[3 + i];
        c.va = kCalls[i].site;
        c.bytes[0] = 0xE8;
        *(int *)(c.bytes + 1) = (int)((unsigned)CallHandler(i) - (kCalls[i].site + 5));
    }
    NextDraw = (TrayFn)next[0];
    NextDown = (TrayPointFn)next[2];
    NextUp = (TrayPointFn)next[4];
    NextReset = (TrayFn)next[6];
    NextLoad = (GameStateSlotFn)load;
    NextSave = (GameStateSlotFn)save;
    Rebase();
    gOn = true;
    unsigned done = 0;
    for (; done < kWrites; ++done) {
        for (unsigned j = 0; j < 5; ++j) w[done].original[j] = ((const unsigned char *)w[done].va)[j];
        if (!WriteCode(w[done].va, w[done].bytes, 5)) break;
    }
    bool ok = done == kWrites && WriteSlot(kGsVtableLoad, (unsigned)&GameStateLoad);
    if (ok && !WriteSlot(kGsVtableSave, (unsigned)&GameStateSave)) {
        WriteSlot(kGsVtableLoad, load);
        ok = false;
    }
    if (!ok) {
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
    return GetPrivateProfileIntW(L"Patches", L"ScrollableItemSlots", 0, path) == 1;
}

// The wheel: SDL2.dll's own event watch (the game never reads the wheel). Without SDL2.dll, dragging still works.
static void WatchTheWheel() {
    HMODULE sdl = GetModuleHandleW(L"SDL2.dll");
    if (!sdl) return;
    typedef void (__cdecl *AddWatchFn)(int (__cdecl *)(void *, void *), void *);
    AddWatchFn add = (AddWatchFn)GetProcAddress(sdl, "SDL_AddEventWatch");
    if (add) add(&WheelWatch, 0);
}

extern "C" __declspec(dllexport) int __cdecl VF1Slots_Startup() {
    static bool started = false;
    if (started) return (int)VF1Slots_Status.installed;
    started = true;
    bool on = SettingOn();
    VF1Slots_Status.requested = on ? 1u : 0u;
    if (!on || (unsigned)GetModuleHandleW(0) != 0x400000u) return 0;
    if (!Install()) return 0;
    VF1Slots_Status.installed = 1;
    WatchTheWheel();
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
