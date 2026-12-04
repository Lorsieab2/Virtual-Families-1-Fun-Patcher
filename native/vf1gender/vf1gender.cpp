// vf1gender.dll -- "Change Sex and Gender Presentation", a companion DLL for Virtual Families 1. One feature, one DLL
// (the Virtual Villagers patcher's "VVFP Gender Presentation.dll" and its Change sex; the Virtual Families 2 patcher's
// vf2gender_b200.dll is the same code over that game's pins). vf1fun.dll's Villager Cheats asks; this DLL does.
//
// CHANGE SEX writes the person's sex field (CVillager +2A38h: 0 male, 1 female) to the other value. The head and body
// numbers stay (each sex has as many rows). The current generation's own Family Tree entries of that person (valid,
// the slot, the name: the game's own FindPeepRecord 0x4817B0 matches a child's entry by slot, sex and head) take the
// new sex too; earlier generations, and the parent names on children's records, stay as recorded. A "Sex Changes" line
// is appended, the birth sex is kept (first change only) in the Gender Presentation file, and every loaded companion
// is told (VvfpFamilyMemberSexChanged, game 1); Skin Tones, which has no such export yet, keeps the tone and the birth
// tone through its own VF1Skin_ToneOf / VF1Skin_ToneGive. Family History writes "Appearance changed" (How: Change
// sex). Nothing else changes: the name, history, parents, marriage, skills and career stay. A pregnant person stays
// pregnant: the delivery (0x48C073..0x48C307) reads no sex. Babies follow the game's own rule, which reads the sex
// field (the Matriarch, a woman with a career, 0x489950, and the Patriarch, a man with a career, 0x4899C0; the
// conception 0x48EB33 needs both): no gate is added and none removed.
//
// GENDER PRESENTATION is a flag per person in the Gender Presentation file; the sex field is never written. The three
// draws that read the sex (vf1looks_sites.h: DrawVillager 0x48B58F, the portrait 0x486BD7, the Random Event picture
// 0x486DE4; each the only read of the sex in its routine) are spliced to read the DRAWN sex: the other value while the
// flag is on. Everything else reads the field as before; the in-game Family Tree draws its own record.
//
// Loaded by vf1fun.dll while the ChangeSexAndGender setting is on. Files and people: looks_common.h.

#include "../vf1looks/looks_common.h"


static Store gStore = { "Gender Presentation", "VFP GENDER PRESENTATION 1", 2 };
static bool gInstalled;

// ================================================================ the drawn sex
static bool gFlip[LOOKS_HOUSEHOLD_SLOTS];
static Name gFlipName[LOOKS_HOUSEHOLD_SLOTS];

static void RebuildFlips() {
    for (unsigned s = 0; s < LOOKS_HOUSEHOLD_SLOTS; ++s) gFlip[s] = false;
    if (!gStore.bound) return;
    for (unsigned i = 0; i < gStore.count; ++i) {
        const Entry &e = gStore.e[i];
        if (e.slot < 0 || e.v[0] == 0) continue;
        gFlip[e.slot] = true;
        gFlipName[e.slot] = e.name;
    }
}

// The sex a draw shows for villager `v`: the field, or the other value while their gender presentation is on (checked
// by name too, so a newcomer in the slot is never drawn with it).
static int __cdecl DrawnSex(const unsigned char *v) {
    int sex = I32(v, LOOKS_VILLAGER_GENDER);
    int slot = SlotOf(v);
    if (slot < 0 || !gFlip[slot] || (sex != 0 && sex != 1)) return sex;
    return NameIs(v + LOOKS_VILLAGER_NAME, gFlipName[slot]) ? 1 - sex : sex;
}

static int gDrawn;
static unsigned gResume[3];

// Each stub: every register (and xmm0-xmm7) as it was, the drawn sex asked for, the stock compare made against it
// (`cmp field, zero` -> `cmp drawn, 0`: the same flags for the setne that follows), back to the next instruction.
#define LOOKS_SAVE_XMM __asm sub esp, 128 __asm movdqu [esp], xmm0 __asm movdqu [esp + 16], xmm1 \
    __asm movdqu [esp + 32], xmm2 __asm movdqu [esp + 48], xmm3 __asm movdqu [esp + 64], xmm4 \
    __asm movdqu [esp + 80], xmm5 __asm movdqu [esp + 96], xmm6 __asm movdqu [esp + 112], xmm7
#define LOOKS_LOAD_XMM __asm movdqu xmm0, [esp] __asm movdqu xmm1, [esp + 16] __asm movdqu xmm2, [esp + 32] \
    __asm movdqu xmm3, [esp + 48] __asm movdqu xmm4, [esp + 64] __asm movdqu xmm5, [esp + 80] \
    __asm movdqu xmm6, [esp + 96] __asm movdqu xmm7, [esp + 112] __asm add esp, 128

// DrawVillager: cmp [esi+2A38h], ecx (ecx 0) -- the villager is esi.
static __declspec(naked) void StubDrawVillager() {
    __asm pushad
    LOOKS_SAVE_XMM
    __asm {
        push esi
        call DrawnSex
        add esp, 4
        mov gDrawn, eax
    }
    LOOKS_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, 0
        jmp dword ptr [gResume]
    }
}

// The portrait (Details, Adoption, proposal): cmp [ebx+2A38h], edi (edi 0) -- the villager is ebx.
static __declspec(naked) void StubDetail() {
    __asm pushad
    LOOKS_SAVE_XMM
    __asm {
        push ebx
        call DrawnSex
        add esp, 4
        mov gDrawn, eax
    }
    LOOKS_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, 0
        jmp dword ptr [gResume + 4]
    }
}

// The Random Event picture: cmp [esi+2A38h], ebp (ebp 0) -- the villager is esi.
static __declspec(naked) void StubEvent() {
    __asm pushad
    LOOKS_SAVE_XMM
    __asm {
        push esi
        call DrawnSex
        add esp, 4
        mov gDrawn, eax
    }
    LOOKS_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, 0
        jmp dword ptr [gResume + 8]
    }
}

// The three splices, all or none: each site must still hold the stock compare.
static bool InstallSplices() {
    static const unsigned kPins[3] = { LOOKS_PIN_DV_SEX, LOOKS_PIN_PORTRAIT_SEX, LOOKS_PIN_EVENT_SEX };
    void *stubs[3] = { (void *)StubDrawVillager, (void *)StubDetail, (void *)StubEvent };
    unsigned at[3];
    for (int k = 0; k < 3; ++k) {
        const LooksPin &p = kLooksPins[kPins[k]];
        at[k] = p.va + p.splice_offset;
        const unsigned char *now = (const unsigned char *)at[k];
        for (unsigned i = 0; i < p.splice_len; ++i)
            if (now[i] != p.bytes[p.splice_offset + i]) return false;
    }
    for (int k = 0; k < 3; ++k) {
        const LooksPin &p = kLooksPins[kPins[k]];
        gResume[k] = at[k] + p.splice_len;
        unsigned char patch[8];
        patch[0] = 0xE9;
        *(unsigned *)(patch + 1) = (unsigned)stubs[k] - (at[k] + 5);
        for (unsigned i = 5; i < p.splice_len; ++i) patch[i] = 0x90;
        DWORD old = 0;
        if (!VirtualProtect((void *)at[k], p.splice_len, PAGE_EXECUTE_READWRITE, &old)) return false;
        for (unsigned i = 0; i < p.splice_len; ++i) ((unsigned char *)at[k])[i] = patch[i];
        VirtualProtect((void *)at[k], p.splice_len, old, &old);
        FlushInstructionCache(GetCurrentProcess(), (void *)at[k], p.splice_len);
    }
    return true;
}

// ================================================================ the store
static void Observe() {
    if (gInstalled) CarryRename(gStore);
    if (!gInstalled || !Bind(gStore)) { RebuildFlips(); return; }
    Live live[LOOKS_HOUSEHOLD_SLOTS];
    ReadLive(live);
    Follow(gStore, live, 0);               // nobody gets an entry by being seen: only by a change
    RebuildFlips();
}

static void LooksTick() {
    Observe();
    if (gStore.bound && gStore.dirty && GetTickCount() - gStore.lastWrite >= 2000) Flush(gStore);
}

// ================================================================ the changes
static const wchar_t *const kCompanions[] = {
    L"vf1kids.dll", L"vf1revive.dll", L"vf1last.dll", L"vf1skin.dll", L"vf1origlook.dll", L"vf1logs.dll",
    L"vf1stats.dll", L"vf1fun.dll",
};

static void PatcherChange(int slot) {
    if (void *fn = Export(L"vf1origlook.dll", "VF1OrigLook_PatcherChange")) CallSafe(fn, slot, 0, 0, 0);
}

// The sex `to` and/or presentation off for the person in `slot`. The file first (the birth sex, the flag): when it
// cannot be written nothing is changed. `how` names the Family History record (0: none, the caller writes its own).
// 1 done, 0 the file could not be written, -1 nobody (or a sex the game does not use).
static int Change(int slot, int to, bool presentationOff, const char *how) {
    unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    Observe();
    if (!gStore.bound) return 0;
    int from = I32(v, LOOKS_VILLAGER_GENDER);
    if ((from != 0 && from != 1) || (to != 0 && to != 1)) return -1;
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    bool sexChanges = to != from;
    bool flagChanges = presentationOff && i >= 0 && gStore.e[i].v[0] != 0;
    if (!sexChanges && !flagChanges) return 1;
    unsigned keepCount = gStore.count;
    bool keepDirty = gStore.dirty;
    Entry keep;
    if (i < 0) {
        int none[3] = { 0, -1, 0 };
        i = AddEntry(gStore, slot, name, none);
        if (i < 0) return 0;               // 400 kept: the birth sex could not be kept
    }
    keep = gStore.e[i];
    if (sexChanges && gStore.e[i].v[1] == -1) gStore.e[i].v[1] = from;
    if (flagChanges) gStore.e[i].v[0] = 0;
    gStore.dirty = true;
    if (!Flush(gStore)) {
        gStore.e[i] = keep;
        gStore.count = keepCount;
        gStore.dirty = keepDirty;
        gStore.failed = false;
        return 0;
    }
    PatcherChange(slot);
    RebuildFlips();
    if (!sexChanges) return 1;
    // Skin Tones keys its people by name and sex: without its own VvfpFamilyMemberSexChanged it would take the person
    // for a newcomer, so the tone and the birth tone are kept through its own exports.
    void *skinTold = Export(L"vf1skin.dll", "VvfpFamilyMemberSexChanged");
    typedef int (__cdecl *ToneOfFn)(int, int *);
    typedef int (__cdecl *ToneGiveFn)(int, int, int);
    ToneOfFn toneOf = skinTold ? 0 : (ToneOfFn)Export(L"vf1skin.dll", "VF1Skin_ToneOf");
    int tone = 0, birth = 0;
    if (toneOf) tone = toneOf(slot, &birth);
    *(int *)(v + LOOKS_VILLAGER_GENDER) = to;
    ForOwnPeeps(slot, name, [&](unsigned char *peep) { *(int *)(peep + LOOKS_PEEP_GENDER) = to; });
    char path[MAX_PATH + 80], line[64];
    if (DataPath(gStore.slot, "Sex Changes", ".txt", path, sizeof(path))) {
        Text t;
        t.Init(line, sizeof(line));
        t.C(from ? 'F' : 'M').C('\t').C(to ? 'F' : 'M').C('\t').Bytes(name.b, name.n).S("\r\n");
        Append(path, line, t.n);
    }
    if (tone > 0)
        if (ToneGiveFn give = (ToneGiveFn)Export(L"vf1skin.dll", "VF1Skin_ToneGive")) give(slot, tone, birth);
    for (const wchar_t *dll : kCompanions)
        if (void *told = Export(dll, "VvfpFamilyMemberSexChanged")) CallSafe(told, 1, slot, from, to);
    if (how) {
        typedef void (__cdecl *ChangedFn)(int, int, int, int, int, int, int, const char *);
        if (ChangedFn changed = (ChangedFn)Export(L"vf1logs.dll", "VF1Logs_AppearanceChanged")) {
            int head = I32(v, LOOKS_VILLAGER_HEAD), body = I32(v, LOOKS_VILLAGER_BODY);
            changed(slot, head, body, head, body, from, to, how);
        }
    }
    return 1;
}

// ---------------------------------------------------------------- exports
extern "C" __declspec(dllexport) int __cdecl VF1Gender_Startup() {
    if (gInstalled) return 1;
    if (!LooksResolve() || !LooksPinsMatch() || !InstallSplices() || !InstallRenameHooks()) return 0;
    gInstalled = true;
    StartTick();
    return 1;
}

// The person's sex, head and body now: 1 and the three filled; 0 when the slot holds nobody.
extern "C" __declspec(dllexport) int __cdecl VF1Gender_Now(int slot, int *sex, int *head, int *body) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v) || !sex || !head || !body) return 0;
    *sex = I32(v, LOOKS_VILLAGER_GENDER);
    *head = I32(v, LOOKS_VILLAGER_HEAD);
    *body = I32(v, LOOKS_VILLAGER_BODY);
    return 1;
}

// Gender presentation of the person in `slot`: 1 on, 0 off, -1 nobody.
extern "C" __declspec(dllexport) int __cdecl VF1Gender_Presentation(int slot) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    Observe();
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    return i >= 0 && gStore.e[i].v[0] != 0 ? 1 : 0;
}

// Gender presentation on or off: 1 done, 0 the file could not be written (nothing changed), -1 nobody.
extern "C" __declspec(dllexport) int __cdecl VF1Gender_SetPresentation(int slot, int on) {
    unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    Observe();
    if (!gStore.bound) return 0;
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    int want = on ? 1 : 0;
    if ((i >= 0 ? gStore.e[i].v[0] : 0) == want) return 1;
    unsigned keepCount = gStore.count;
    bool keepDirty = gStore.dirty;
    if (i < 0) {
        int none[3] = { 0, -1, 0 };
        i = AddEntry(gStore, slot, name, none);
        if (i < 0) return 0;
    }
    Entry keep = gStore.e[i];
    gStore.e[i].v[0] = want;
    gStore.dirty = true;
    if (!Flush(gStore)) {
        gStore.e[i] = keep;
        gStore.count = keepCount;
        gStore.dirty = keepDirty;
        gStore.failed = false;
        return 0;
    }
    PatcherChange(slot);
    RebuildFlips();
    return 1;
}

// Change sex: the other value. 1 done, 0 the file could not be written (nothing changed), -1 nobody.
extern "C" __declspec(dllexport) int __cdecl VF1Gender_ChangeSex(int slot) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    return Change(slot, 1 - I32(v, LOOKS_VILLAGER_GENDER), false, "Change sex");
}

// For Original Looks' Reset to original: gender presentation off and the sex `sex` (through Change sex, everything
// above follows), with no record of its own (Reset writes one). 1 done, 0 not written (nothing changed), -1 nobody.
extern "C" __declspec(dllexport) int __cdecl VF1Gender_ResetSex(int slot, int sex) {
    return Change(slot, sex, true, 0);
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
