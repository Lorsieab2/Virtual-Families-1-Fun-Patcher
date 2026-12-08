// vf1headlook.dll -- "Head Look", a companion DLL for Virtual Families 1. One feature, one DLL (the Virtual Villagers
// patcher's "VVFP Head Look.dll"). vf1fun.dll's Change Appearance (the Details screen's Upgrades button) asks; this DLL
// keeps and draws.
//
// Each family member's head look: Auto (the game's own rule: the old head from 45 years, 900 age units), Young
// (always the young head) or Old (always the old head). The look is kept per person in the Head Look file beside the
// save (looks_common.h: <save folder>\Virtual Families 1 Patcher\Save <S>\Data\Head Look\Head Look - Save <S>.dat,
// "VFP HEAD LOOK 1", one value: 0 Auto, 1 Young, 2 Old) and follows the person as Original Looks' entries do. The head
// value, the age and the save file are never written.
//
// The three draws that choose the young or the old head (vf1headlook_sites.h: DrawVillager, the portrait, the Random
// Event picture) are spliced to compare the DRAWN age: the age under Auto, 0 under Young, 900 under Old (checked by
// name too, so a newcomer in the slot is never drawn with someone else's look). Everything else reads the age as
// before: work, marriage, babies and old age follow the real age.
//
// Loaded by vf1fun.dll while the DetailsUpgrades setting is on.

// The shared header's family-tree and companion helpers are not used here.
#pragma warning(disable : 4505)
#include "../vf1looks/looks_common.h"
#include "vf1headlook_sites.h"

static Store gStore = { "Head Look", "VFP HEAD LOOK 1", 1 };
static bool gInstalled;

enum { HEAD_AUTO = 0, HEAD_YOUNG = 1, HEAD_OLD = 2 };

// ================================================================ the drawn age
static int gLook[LOOKS_HOUSEHOLD_SLOTS];
static Name gLookName[LOOKS_HOUSEHOLD_SLOTS];

static void RebuildLooks() {
    for (unsigned s = 0; s < LOOKS_HOUSEHOLD_SLOTS; ++s) gLook[s] = HEAD_AUTO;
    if (!gStore.bound) return;
    for (unsigned i = 0; i < gStore.count; ++i) {
        const Entry &e = gStore.e[i];
        if (e.slot < 0 || (e.v[0] != HEAD_YOUNG && e.v[0] != HEAD_OLD)) continue;
        gLook[e.slot] = e.v[0];
        gLookName[e.slot] = e.name;
    }
}

// The age a head draw compares for villager `v`.
static int __cdecl DrawnAge(const unsigned char *v) {
    int age = I32(v, HEADLOOK_AGE);
    int slot = SlotOf(v);
    if (slot < 0 || gLook[slot] == HEAD_AUTO || !NameIs(v + LOOKS_VILLAGER_NAME, gLookName[slot])) return age;
    return gLook[slot] == HEAD_OLD ? HEADLOOK_OLD_UNITS : 0;
}

static int gDrawn;
static unsigned gResume[HEAD_PIN_COUNT];

#define HEAD_SAVE_XMM __asm sub esp, 128 __asm movdqu [esp], xmm0 __asm movdqu [esp + 16], xmm1 \
    __asm movdqu [esp + 32], xmm2 __asm movdqu [esp + 48], xmm3 __asm movdqu [esp + 64], xmm4 \
    __asm movdqu [esp + 80], xmm5 __asm movdqu [esp + 96], xmm6 __asm movdqu [esp + 112], xmm7
#define HEAD_LOAD_XMM __asm movdqu xmm0, [esp] __asm movdqu xmm1, [esp + 16] __asm movdqu xmm2, [esp + 32] \
    __asm movdqu xmm3, [esp + 48] __asm movdqu xmm4, [esp + 64] __asm movdqu xmm5, [esp + 80] \
    __asm movdqu xmm6, [esp + 96] __asm movdqu xmm7, [esp + 112] __asm add esp, 128

// Each stub: every register (and xmm0-xmm7) as it was, the drawn age asked for, the stock compare made against it
// (`cmp [rec+2A34h], 384h` -> `cmp drawn, 384h`: the same flags for the setl / jl that follows), back to the next
// instruction. popad and jmp leave the flags as the compare set them.
static __declspec(naked) void StubDrawVillager() {   // the villager is esi
    __asm pushad
    HEAD_SAVE_XMM
    __asm {
        push esi
        call DrawnAge
        add esp, 4
        mov gDrawn, eax
    }
    HEAD_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, HEADLOOK_OLD_UNITS
        jmp dword ptr [gResume]
    }
}

static __declspec(naked) void StubPortrait() {       // the villager is ebx
    __asm pushad
    HEAD_SAVE_XMM
    __asm {
        push ebx
        call DrawnAge
        add esp, 4
        mov gDrawn, eax
    }
    HEAD_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, HEADLOOK_OLD_UNITS
        jmp dword ptr [gResume + 4]
    }
}

static __declspec(naked) void StubEvent() {          // the villager is esi
    __asm pushad
    HEAD_SAVE_XMM
    __asm {
        push esi
        call DrawnAge
        add esp, 4
        mov gDrawn, eax
    }
    HEAD_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, HEADLOOK_OLD_UNITS
        jmp dword ptr [gResume + 8]
    }
}

static bool HeadPinsMatch() {
    if ((unsigned)GetModuleHandleW(0) != 0x400000u) return false;
    for (unsigned k = 0; k < HEAD_PIN_COUNT; ++k) {
        const HeadLookPin &p = kHeadPins[k];
        for (unsigned i = 0; i < p.len; ++i)
            if (((const unsigned char *)p.va)[i] != p.bytes[i]) return false;
    }
    return true;
}

// The three splices, all or none: each site must still hold the stock compare (HeadPinsMatch).
static bool InstallSplices() {
    void *stubs[HEAD_PIN_COUNT] = { (void *)StubDrawVillager, (void *)StubPortrait, (void *)StubEvent };
    for (int k = 0; k < HEAD_PIN_COUNT; ++k) {
        const HeadLookPin &p = kHeadPins[k];
        gResume[k] = p.va + p.splice_len;
        unsigned char patch[16];
        patch[0] = 0xE9;
        *(unsigned *)(patch + 1) = (unsigned)stubs[k] - (p.va + 5);
        for (unsigned i = 5; i < p.splice_len; ++i) patch[i] = 0x90;
        DWORD old = 0;
        if (!VirtualProtect((void *)p.va, p.splice_len, PAGE_EXECUTE_READWRITE, &old)) return false;
        for (unsigned i = 0; i < p.splice_len; ++i) ((unsigned char *)p.va)[i] = patch[i];
        VirtualProtect((void *)p.va, p.splice_len, old, &old);
        FlushInstructionCache(GetCurrentProcess(), (void *)p.va, p.splice_len);
    }
    return true;
}

// ================================================================ the store
static void Observe() {
    if (gInstalled) CarryRename(gStore);
    if (!gInstalled || !Bind(gStore)) { RebuildLooks(); return; }
    Live live[LOOKS_HOUSEHOLD_SLOTS];
    ReadLive(live);
    Follow(gStore, live, 0);               // nobody gets an entry by being seen: only by a choice
    RebuildLooks();
}

static void LooksTick() {
    Observe();
    if (gStore.bound && gStore.dirty && GetTickCount() - gStore.lastWrite >= 2000) Flush(gStore);
}

// ---------------------------------------------------------------- exports
extern "C" __declspec(dllexport) int __cdecl VF1HeadLook_Startup() {
    if (gInstalled) return 1;
    if (!LooksResolve() || !HeadPinsMatch() || !InstallSplices() || !InstallRenameHooks()) return 0;
    gInstalled = true;
    StartTick();
    return 1;
}

// The head look of the person in `slot`: 0 Auto, 1 Young, 2 Old; -1 nobody.
extern "C" __declspec(dllexport) int __cdecl VF1HeadLook_Get(int slot) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    Observe();
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    return i >= 0 && (gStore.e[i].v[0] == HEAD_YOUNG || gStore.e[i].v[0] == HEAD_OLD) ? gStore.e[i].v[0] : HEAD_AUTO;
}

// Keeps `look` (0 Auto, 1 Young, 2 Old) for the person in `slot`, the file written at once: 1 done, 0 the file could not
// be written (nothing changed), -1 nobody or no such look.
extern "C" __declspec(dllexport) int __cdecl VF1HeadLook_Set(int slot, int look) {
    unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v) || look < HEAD_AUTO || look > HEAD_OLD) return -1;
    Observe();
    if (!gStore.bound) return 0;
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    if ((i >= 0 ? gStore.e[i].v[0] : HEAD_AUTO) == look) return 1;
    unsigned keepCount = gStore.count;
    bool keepDirty = gStore.dirty;
    if (i < 0) {
        int none[3] = { HEAD_AUTO, 0, 0 };
        i = AddEntry(gStore, slot, name, none);
        if (i < 0) return 0;
    }
    Entry keep = gStore.e[i];
    gStore.e[i].v[0] = look;
    gStore.dirty = true;
    if (!Flush(gStore)) {
        gStore.e[i] = keep;
        gStore.count = keepCount;
        gStore.dirty = keepDirty;
        gStore.failed = false;
        return 0;
    }
    RebuildLooks();
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
