// vf1origlook.dll -- "Original Looks", a companion DLL for Virtual Families 1. One feature, one DLL (the Virtual
// Villagers patcher's "VVFP Original Look.dll"; the Virtual Families 2 patcher's vf2origlook_b200.dll is the same code
// over that game's pins).
//
// It keeps each family member's original look -- sex, head and body, the first time it saw them -- for Villager
// Cheats' "Reset to original". It writes nothing to the game except when Reset to original is chosen (then the head and
// body numbers, and the current generation's own Family Tree entries of that person). The skin tone is not part of the
// original (Skin Tones keeps its own birth tone).
//
// THE GAME'S OWN CHANGES ARE KEPT (the Virtual Villagers rule, owner 2026-10-28: "Keep game changes"): a look change
// it sees that no patcher writer announced is the game's own (the game's one writer of a living person's look, 0x446EF9,
// gives a man an outfit when an item is used) and is folded into the original. Every patcher writer (Change
// Appearance, Random look, Clothing and Hairstyles, Change sex, Gender presentation, Reset to original) calls
// VF1OrigLook_PatcherChange(slot) BEFORE it writes, so its change is not folded. When a save is loaded the look it last
// saw is the save's look (nothing is folded across sessions: an entry seen again starts from what it sees).
//
// Loaded by vf1fun.dll while the OriginalLooks setting is on. The file and the people: looks_common.h.

#include "../vf1looks/looks_common.h"


static Store gStore = { "Original Looks", "VFP ORIGINAL LOOKS 1", 3 };
static bool gAnnounced[LOOKS_HOUSEHOLD_SLOTS];
static bool gInstalled;

static bool MakeOriginal(const Live &w, int *v) {
    v[0] = w.sex;
    v[1] = w.head;
    v[2] = w.body;
    return true;
}

// One look at the family: entries follow the people, newcomers get their original, the game's own changes are folded.
static void Observe() {
    if (gInstalled) CarryRename(gStore);
    if (!gInstalled || !Bind(gStore)) return;
    Live live[LOOKS_HOUSEHOLD_SLOTS];
    ReadLive(live);
    Follow(gStore, live, MakeOriginal);
    for (unsigned i = 0; i < gStore.count; ++i) {
        Entry &e = gStore.e[i];
        if (e.slot < 0) continue;
        const Live &w = live[e.slot];
        int now[3] = { w.sex, w.head, w.body };
        if (!e.seen) {
            for (int k = 0; k < 3; ++k) e.last[k] = now[k];
            e.seen = true;
            continue;
        }
        bool changed = false;
        for (int k = 0; k < 3; ++k) changed = changed || now[k] != e.last[k];
        if (!changed) continue;
        if (!gAnnounced[e.slot]) {
            for (int k = 0; k < 3; ++k)
                if (now[k] != e.last[k] && e.v[k] != now[k]) { e.v[k] = now[k]; gStore.dirty = true; }
        }
        for (int k = 0; k < 3; ++k) e.last[k] = now[k];
    }
    for (unsigned s = 0; s < LOOKS_HOUSEHOLD_SLOTS; ++s) gAnnounced[s] = false;
}

static void LooksTick() {
    Observe();
    if (gStore.bound && gStore.dirty && GetTickCount() - gStore.lastWrite >= 2000) Flush(gStore);
}

static int EntryOf(int slot) {
    const unsigned char *v = Villager(slot);
    if (!Active(v)) return -1;
    Name n;
    NameOf(v + LOOKS_VILLAGER_NAME, n);
    return FindEntry(gStore, slot, n);
}

// ---------------------------------------------------------------- exports
extern "C" __declspec(dllexport) int __cdecl VF1OrigLook_Startup() {
    if (gInstalled) return 1;
    if (!LooksResolve() || !InstallRenameHooks()) return 0;
    gInstalled = true;
    StartTick();
    return 1;
}

// A patcher writer is about to change this person's look or sex: what it writes is not folded into the original.
// The family is looked at first, so the look before the change is the one known.
extern "C" __declspec(dllexport) void __cdecl VF1OrigLook_PatcherChange(int slot) {
    Observe();
    if (slot >= 0 && slot < (int)LOOKS_HOUSEHOLD_SLOTS) gAnnounced[slot] = true;
}

// The original look of the person in `slot`: 1 and the three filled; 0 when none is kept for them yet.
extern "C" __declspec(dllexport) int __cdecl VF1OrigLook_Get(int slot, int *sex, int *head, int *body) {
    Observe();
    int i = EntryOf(slot);
    if (i < 0 || !sex || !head || !body) return 0;
    *sex = gStore.e[i].v[0];
    *head = gStore.e[i].v[1];
    *body = gStore.e[i].v[2];
    return 1;
}

// The person's look now: 1 and the three filled; 0 when the slot holds nobody.
extern "C" __declspec(dllexport) int __cdecl VF1OrigLook_Now(int slot, int *sex, int *head, int *body) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v) || !sex || !head || !body) return 0;
    *sex = I32(v, LOOKS_VILLAGER_GENDER);
    *head = I32(v, LOOKS_VILLAGER_HEAD);
    *body = I32(v, LOOKS_VILLAGER_BODY);
    return 1;
}

// Reset to original: the original head and body, gender presentation off and, when the original sex differs from
// the sex now, the sex back too (through Change sex: vf1gender.dll's VF1Gender_ResetSex). Then Skin Tones'
// reset-to-birth-tone export when it has one. One "Appearance changed" record (How: Reset to original).
// 1 done; 0 the patcher's file could not be written (nothing was changed); -1 no original is kept for them yet;
// -2 the slot holds nobody.
extern "C" __declspec(dllexport) int __cdecl VF1OrigLook_Reset(int slot) {
    Observe();
    unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -2;
    int i = EntryOf(slot);
    if (i < 0) return -1;
    if (!Flush(gStore)) return 0;
    int oldSex = I32(v, LOOKS_VILLAGER_GENDER), oldHead = I32(v, LOOKS_VILLAGER_HEAD);
    int oldBody = I32(v, LOOKS_VILLAGER_BODY);
    const int sex = gStore.e[i].v[0], head = gStore.e[i].v[1], body = gStore.e[i].v[2];
    if (void *resetSex = Export(L"vf1gender.dll", "VF1Gender_ResetSex")) {
        if (CallSafe(resetSex, slot, sex, 0, 0) == 0) return 0;     // its file could not be written: nothing changed
    }
    Observe();
    gAnnounced[slot] = true;
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    *(int *)(v + LOOKS_VILLAGER_HEAD) = head;
    *(int *)(v + LOOKS_VILLAGER_BODY) = body;
    ForOwnPeeps(slot, name, [&](unsigned char *peep) {
        *(int *)(peep + LOOKS_PEEP_HEAD) = head;
        *(int *)(peep + LOOKS_PEEP_BODY) = body;
    });
    // Last Names keeps a person's own rule by name, head, body and sex: int __cdecl VF1Last_LookChanged(int slot,
    // int oldHead, int oldBody) moves their lines to the new look (Last Names off, or an older DLL: skipped quietly).
    if (void *last = Export(L"vf1last.dll", "VF1Last_LookChanged")) CallSafe(last, slot, oldHead, oldBody, 0);
    // Skin Tones' reset to the birth tone: VF1Skin_ToneReset(slot) (free; it writes its own "Appearance changed"
    // record), else the older VF1Skin_Reset; neither there (Skin Tones off): skipped quietly.
    if (void *skin = Export(L"vf1skin.dll", "VF1Skin_ToneReset")) ((int (__cdecl *)(int))skin)(slot);
    else if (void *own = Export(L"vf1skin.dll", "VF1Skin_Reset")) ((int (__cdecl *)(int))own)(slot);
    typedef void (__cdecl *ChangedFn)(int, int, int, int, int, int, int, const char *);
    if (ChangedFn changed = (ChangedFn)Export(L"vf1logs.dll", "VF1Logs_AppearanceChanged"))
        changed(slot, oldHead, oldBody, head, body, oldSex, I32(v, LOOKS_VILLAGER_GENDER), "Reset to original");
    return 1;
}

// Change Sex and Gender Presentation tells every companion (VvfpFamilyMemberSexChanged, game 1 = Virtual Families 1):
// the change was announced, so the sex it now sees is not folded.
extern "C" __declspec(dllexport) int __cdecl VvfpFamilyMemberSexChanged(int game, int slot, int, int newSex) {
    if (game != 1 || slot < 0 || slot >= (int)LOOKS_HOUSEHOLD_SLOTS) return 0;
    int i = EntryOf(slot);
    if (i >= 0 && gStore.e[i].seen) gStore.e[i].last[0] = newSex;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
