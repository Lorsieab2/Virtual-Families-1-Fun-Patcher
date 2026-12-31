// family.inc -- marriage, babies, adoption, divorce and eviction.
// Included by vf1fun.cpp after pages.inc. The rows mirror the Virtual
// Families 2 patcher's "Marriage and family" and "Pregnancy one-shots"
// Special Upgrades, plus Adopt a Child, Spawn a Baby, Adopt New Person and
// Evict Family. Every address and recipe is from research/villagers.md (read
// in VF1's own code); every hook is a call-site retarget or a vtable slot,
// installed only after the original bytes are checked.

// ---------------------------------------------------------------- game functions
typedef void *(__thiscall *ThisPtrFn)(void *self);
typedef bool (__thiscall *ThisBoolFn)(void *self);
typedef int (__thiscall *ThisIntFn)(void *self);
typedef bool (__thiscall *VillagerArgFn)(void *self, void *villager);
typedef bool (__thiscall *TwoVillagersFn)(void *self, void *a, void *b);
typedef bool (__thiscall *NextGenerationFn)(void *self, void *villager, int childIndex);
typedef void (__thiscall *LifeEventFn)(void *state, int id, int a, int b);
typedef void (__thiscall *IntArgFn)(void *self, int value);
typedef void (__thiscall *ForgetPlansFn)(void *villager, void *self);
typedef bool (__thiscall *ChanceFn)(void *state, int a, int b, int c);
typedef bool (__thiscall *ImpregnateFn)(void *villager, int one, const char *father, int head, int body, int flag);
typedef int (__thiscall *Spawn3Fn)(void *manager, int voice, int gender, int age);
typedef int (__thiscall *Spawn12Fn)(void *manager, int voice, int gender, int age, const char *parent1,
                                    const char *parent2, int fatherBody, int fatherHead, int motherBody,
                                    int motherHead, int x, int y, int unused);
typedef void (__thiscall *SetActiveFn)(void *scene, bool active);
typedef void *(__cdecl *SceneRefFn)();

static void *const FamilyTree = (void *)0x5AB908;
static const ThisPtrFn GetCurrentFamily = (ThisPtrFn)0x481730;
static const ThisBoolFn CanMarry = (ThisBoolFn)0x481750;
static const ThisIntFn EmptyOffspringSlots = (ThisIntFn)0x4816E0;
static const VillagerArgFn AddOffspring = (VillagerArgFn)0x481AA0;
static const TwoVillagersFn UpdateParents = (TwoVillagersFn)0x4819C0;
static const NextGenerationFn StartNextGeneration = (NextGenerationFn)0x481B30;
static const VillagerArgFn StartFamilyTree = (VillagerArgFn)0x481E00;  // = Reset + StartNextGeneration(v, -1)
static const VoidThisFn MakeRoomInTree = (VoidThisFn)0x4818A0;
static const VoidThisFn ResetFamilyTree = (VoidThisFn)0x481560;
static const VoidThisFn ResetVillagers = (VoidThisFn)0x489800;           // CVillagerManager: all 30 slots
static const ThisPtrFn GetMatriarch = (ThisPtrFn)0x489950;
static const ThisPtrFn GetPatriarch = (ThisPtrFn)0x4899C0;
static const ThisIntFn Population = (ThisIntFn)0x48AC90;
static const VoidThisFn ClearFocus = (VoidThisFn)0x48A410;               // CVillagerManager
static const VoidThisFn DetachAll = (VoidThisFn)0x486860;                // CVillager
static const ForgetPlansFn ForgetPlans = (ForgetPlansFn)0x48C5A0;        // (v, v), as the death path
static const LifeEventFn QueueLifeEventPending = (LifeEventFn)0x423E10;
static const IntArgFn QueueMail = (IntArgFn)0x424500;                    // theGameState; 2 = marriage proposal
typedef bool (__thiscall *MailQueuedFn)(void *state, int type);
static const MailQueuedFn MailQueued = (MailQueuedFn)0x424030;   // theGameState: is this mail already queued? (QueueMail checks it too)
static const IntArgFn AddHappiness = (IntArgFn)0x48F9F0;                 // CVillagerState (Marry: 300)
static const IntArgFn AddHappinessTrend = (IntArgFn)0x48F990;            // CVillagerState (Marry: 10)
typedef void (__thiscall *ProgressFn)(void *self, int id, int amount);
static const ProgressFn IncrementProgress = (ProgressFn)0x413210;
static const ChanceFn ChanceOfPregnancy = (ChanceFn)0x48FC10;
static const ImpregnateFn Impregnate = (ImpregnateFn)0x4864D0;
static const Spawn3Fn SpawnPeep = (Spawn3Fn)0x48BC60;
static const Spawn12Fn SpawnPeepFull = (Spawn12Fn)0x48B2E0;
static const SetActiveFn SetSceneActive = (SetActiveFn)0x40C700;
static const SceneRefFn AdoptionScene = (SceneRefFn)0x436510;            // CAdoptionScene::Ref
static const VoidThisFn GeneratePeepCandidate = (VoidThisFn)0x4383D0;    // CDatingScene: the reroll
static unsigned *const DatingVtable = (unsigned *)0x4B6C64;

static unsigned char *GameStateBytes() { return (unsigned char *)GameStateGet(); }

// ---------------------------------------------------------------- family records
// CFamilyTree record: +0 used, +4 parent-1 SPeepRecord, +0xDC parent-2, +0x1B4
// child count. SPeepRecord: +0 name, +0x1A used, +0x28 villager slot (-1 gone).
static unsigned char *CurrentFamily() {
    unsigned char *r = (unsigned char *)GetCurrentFamily(FamilyTree);
    return r && r[0] ? r : 0;
}
static int RecordSlot(unsigned char *peep) {
    if (!peep[0x1A]) return -1;
    int slot = *(int *)(peep + 0x28);
    return slot >= 0 && slot < VillagerSlots && VillagerPresent(slot) ? slot : -1;
}
// Generation g's record (1 the first .. the current one; the count at tree +0, as GetCurrentFamily reads it), or 0
// when it is not used.
static unsigned char *FamilyRecord(int g) {
    unsigned char *tree = (unsigned char *)FamilyTree;
    int count = *(int *)tree;
    if (g < 1 || g > count || count > 30) return 0;
    unsigned char *r = tree + g * 0x6C8 - 0x6C4;
    return r[0] ? r : 0;
}
static int FamilyGenerations() { int count = *(int *)FamilyTree; return count < 0 ? 0 : count > 30 ? 30 : count; }
static int FounderSlot() { unsigned char *r = CurrentFamily(); return r ? RecordSlot(r + 4) : -1; }
static int SpouseSlot() { unsigned char *r = CurrentFamily(); return r ? RecordSlot(r + 0xDC) : -1; }
static bool GameOver() { return Population(VillagerManager) == 0 && *(int *)0x50C560 != 0; }
static bool Pregnant(int slot) { return slot >= 0 && *(int *)(Villager(slot) + 0x2AF8) != 0; }
static const char *VillagerName(int slot) { return (const char *)(Villager(slot) + 0x2A44); }

// ---------------------------------------------------------------- Change Appearance and the Family Tree
// The tree keeps its own copy of each person's head and body (SPeepRecord +0x20 /
// +0x24), written when the person joins (AddOffspring, StartNextGeneration);
// UpdatePeepRecord (0x4818F0) refreshes only the career and likes, so a changed
// look would never reach the tree portrait. This writes it into the CURRENT
// family's record for that villager (same slot and name); earlier generations'
// records are history and stay as they were.
static void SyncTreeLook(int slot) {
    unsigned char *r = CurrentFamily();
    if (!r) return;
    unsigned char *peeps[8];
    int n = 0;
    peeps[n++] = r + 4;
    peeps[n++] = r + 0xDC;
    int children = *(int *)(r + 0x1B4);
    for (int c = 0; c < children && c < 6; ++c) peeps[n++] = r + 0x1B8 + c * 0xD8;
    for (int i = 0; i < n; ++i) {
        unsigned char *p = peeps[i];
        if (p[0x1A] && *(int *)(p + 0x28) == slot && strncmp((const char *)p, VillagerName(slot), 25) == 0) {
            *(int *)(p + 0x20) = *(int *)(Villager(slot) + 0x2A60);
            *(int *)(p + 0x24) = *(int *)(Villager(slot) + 0x2A64);
        }
    }
}

// Last Names (vf1last.dll, when loaded) keeps a person's own rule by name, head, body and sex: after a head or body
// change its VF1Last_LookChanged(slot, old head, old body) moves their "person" lines to the new look.
static void LastNamesLook(int slot, int oldHead, int oldBody) {
    HMODULE last = GetModuleHandleW(L"vf1last.dll");
    typedef int (__cdecl *LookChangedFn)(int, int, int);
    LookChangedFn changed = last ? (LookChangedFn)GetProcAddress(last, "VF1Last_LookChanged") : 0;
    if (changed) changed(slot, oldHead, oldBody);
}

// ---------------------------------------------------------------- pregnancy one-shots
// gVillage.armed: the next successful pregnancy (VF1 creates the babies at
// conception, CVillager::Impregnate 0x4864D0). Cleared when Impregnate succeeds.
enum { ARM_FORCE = 1, ARM_MALE = 2, ARM_FEMALE = 4, ARM_SINGLE = 8, ARM_TWINS = 16, ARM_TRIPLETS = 32 };
// Force Successful Pregnancy counts only while Free and Guaranteed Cheats is on: a shot armed in an earlier
// session (NextPregnancy in settings.ini) does nothing without it.
static bool ForceArmed() { return gFreeCheats && (gVillage.armed & ARM_FORCE) != 0; }

// 0x48EB8C: the try-for-a-baby step's ChanceOfPregnancy roll on the mother.
static bool gOlderPregnancies;
static bool gPrivateRomantic;
// Allow Older Pregnancies, exactly the Virtual Families 2 patcher's VF2RollOlderPregnancy: when the older
// of the two parents is 50 or older, the stock chance (the same arithmetic as VF1's ChanceOfPregnancy
// 0x48FC10, without its "mother over 50 = never" cutoff at 0x48FC97) is taken in tenths of a percent,
// capped by the older parent's age ((60 - age) x 10 tenths up to 59, 69 - age from 60 to 68, then 1),
// never below 1 tenth, and rolled out of 1000. Younger couples keep the stock roll.
// ChanceOfPregnancy(mother age, father age, father fertility) on the mother's CVillagerState (+0x4C fertility).
static int OlderPregnancyCapTenths(int years) {
    if (years <= 59) return (60 - years) * 10;
    if (years <= 68) return 69 - years;
    return 1;
}
static bool __fastcall ChanceWrapper(void *state, void *, int a, int b, int c) {
    if (ForceArmed()) return true;
    int mother = a / 20, father = b / 20, older = mother > father ? mother : father;
    if (gOlderPregnancies && older >= 50) {
        int motherFertility = *(int *)((unsigned char *)state + 0x4C);
        int chance = 105 - (100 - motherFertility) / 3 - (100 - c) / 3;
        if (father >= 41) chance -= (father - 40) / 5;
        if (mother > 30) chance -= 2 * (mother - 20);
        int tenths = chance * 10, cap = OlderPregnancyCapTenths(older);
        if (tenths > cap) tenths = cap;
        if (tenths < 1) tenths = 1;
        return GetRandom(1000) < tenths;
    }
    return ChanceOfPregnancy(state, a, b, c);
}
// One pregnancy per house (v1.14, the same rule as vf1revive.dll's BabyMother): while anybody living in the house is
// expecting, the try-for-a-baby step takes its own no-mother exit (0x48EB5D -> 0x48EE5A), so nobody conceives and
// nothing else happens (no roll, and not the failed roll's cooldown and mood changes at 0x48EC55). The step's mother
// (GetMatriarch 0x489950) is the first adult woman at home in slot order, so a revived wife in a lower place than an
// expecting wife could conceive alongside her, even with Revive switched off later, and the first baby never arrived.
// A mother who died expecting keeps her pregnancy field (only the delivery, which runs for the living, clears it), so
// only the living count.
extern "C" int __cdecl SomeoneLivingExpecting() {
    for (int s = 0; s < VillagerSlots; ++s) {
        const unsigned char *v = Villager(s);
        if (v[0x13574] && *(const int *)(v + 0x2AE0) > 0 && *(const int *)(v + 0x2AF8) != 0) return 1;
    }
    return 0;
}
// 0x48EB8C's call, installed whatever the settings: while someone is expecting the step's exit, otherwise the roll,
// ChanceWrapper with Allow Older Pregnancies or Cheat Upgrades on, else the stock ChanceOfPregnancy itself with the
// same registers and stack (exactly the game's roll). At the exit the call's return address (0x48EB91) and the roll's
// three arguments are dropped, which leaves the stack as at 0x48EB5D's jump to the exit.
static void *gChanceRoll = (void *)0x48FC10;
__declspec(naked) static void ChanceStep() {
    __asm {
        pushad
        call SomeoneLivingExpecting
        test eax, eax
        popad                       // does not change the flags
        jnz no_baby
        jmp dword ptr [gChanceRoll]
    no_baby:
        add esp, 16
        push 0x48EE5A
        ret
    }
}
// 0x48EBB2: the same step's Impregnate call.
static bool __fastcall ImpregnateWrapper(void *v, void *, int one, const char *father, int head, int body, int flag) {
    // the Family History log's Conception record says the cheat made it (vf1logs.dll forgets it after this call)
    if (LogsConceptionHow && ForceArmed()) LogsConceptionHow(LOG_EN(L"Force Successful Pregnancy"));
    bool ok = Impregnate(v, one, father, head, body, flag);
    if (ok) gVillage.armed = 0;
    return ok;
}
// 0x486570 / 0x486586: Impregnate's twin and triplet rolls, rand(100) against
// 7+bonus and 25+bonus. The game still checks the free child slots, so twins
// and triplets fall back to what the family has room for.
static int __cdecl FirstBabyRoll(int n) {
    if (gVillage.armed & ARM_SINGLE) return n - 1;
    if (gVillage.armed & (ARM_TWINS | ARM_TRIPLETS)) return 0;
    return GetRandom(n);
}
static int __cdecl SecondBabyRoll(int n) {
    if (gVillage.armed & ARM_TWINS) return n - 1;
    if (gVillage.armed & ARM_TRIPLETS) return 0;
    return GetRandom(n);
}
// 0x486627: Impregnate's spawn of the first baby; twins copy its gender (but for Fraternal Twins/Triplets, below).
static int __fastcall BabySpawnWrapper(void *m, void *, int voice, int gender, int age, const char *p1, const char *p2,
                                       int fb, int fh, int mb, int mh, int x, int y, int unused) {
    if (gVillage.armed & ARM_MALE) gender = 0;
    if (gVillage.armed & ARM_FEMALE) gender = 1;
    return SpawnPeepFull(m, voice, gender, age, p1, p2, fb, fh, mb, mh, x, y, unused);
}

// ---------------------------------------------------------------- Fraternal Twins/Triplets (setting FraternalTwins)
// 0x4866EA and 0x486757: Impregnate's copies of the first baby (0x48B350, InitTwin 0x485310) for the second and the third.
// A fraternal one is BabySpawnWrapper again, so Next pregnancy's boys or girls holds for it too.
#include "../shared/fraternal_twins.h"

// ---------------------------------------------------------------- marriage
// 0x43845F: CDatingScene::GeneratePeepCandidate spawns the candidate with the
// opposite gender of the family's adult (`sete dl` at 0x43844D). The Family
// page's Marriage candidates (per family, gVillage.sameSex; owner item #11):
//   Opposite sex  the game's own gender (the default)
//   Same sex      the head's own gender
//   Either        the same or the opposite, 50% each: one roll of the game's
//                 own GetRandom(2) for each candidate, so Allow Reroll's
//                 Reject (a new candidate) rolls again
static int CandidateGender(int gender) {
    bool same = gVillage.sameSex == CANDIDATES_SAME ||
                (gVillage.sameSex == CANDIDATES_EITHER && GetRandom(2) == 0);
    return same ? (gender ? 0 : 1) : gender;
}
static int __fastcall CandidateSpawnWrapper(void *m, void *, int voice, int gender, int age) {
    return SpawnPeep(m, voice, CandidateGender(gender), age);
}

// The Marry button (0x43823F) does the wedding bookkeeping only when the game
// has both a matriarch and a patriarch, so for two women or two men it is
// skipped. This does the same steps for them, in the same order: baby
// cooldown flag, dowry achievements, same-career achievement, the dowry,
// CFamilyTree::UpdateParents, happiness, and the wedding life event.
static int ResidentAdult(int candidate) {
    int s = FounderSlot();
    if (s >= 0 && s != candidate) return s;
    for (int i = 0; i < VillagerSlots; ++i) {
        unsigned char *v = Villager(i);
        if (i != candidate && VillagerPresent(i) && !v[0x13578] && *(int *)(v + 0x2B6C) != -1)
            return i;
    }
    return -1;
}
static void SameGenderWedding(int resident, int candidate, int dowry) {
    unsigned char *a = Villager(resident), *b = Villager(candidate);
    *(int *)(GameStateBytes() + 0x1B150) = 1;
    if (dowry > 200) IncrementProgress(Achievements, 6, 1);
    else if (dowry < 75) IncrementProgress(Achievements, 7, 1);
    if (*(int *)(a + 0x2B6C) == *(int *)(b + 0x2B6C)) IncrementProgress(Achievements, 8, 1);
    MoneyAdjust(Money, (float)dowry, false);
    GiveLastName(candidate, LAST_SPOUSE);   // Family Members Have Last Names: the spouse arrives with one
    UpdateParents(FamilyTree, a, b);
    AddHappiness(a + 0x2AD4, 300); AddHappiness(b + 0x2AD4, 300);
    AddHappinessTrend(a + 0x2AD4, 10); AddHappinessTrend(b + 0x2AD4, 10);
    QueueLifeEventPending(GameStateGet(), 1, resident, candidate);
}

static HandleMessageFn OriginalDatingHandleMessage;
static bool __fastcall DatingHandleMessage(void *scene, void *, int message, int param) {
    unsigned char *s = (unsigned char *)scene;
    int candidate = *(int *)(s + 0xC);
    if (message == MessageButtonClicked && param == 2 && gVillage.reroll && candidate != -1) {
        GeneratePeepCandidate(scene);  // discards the old candidate itself
        return true;
    }
    if (message == MessageButtonClicked && param == 1 && candidate != -1) {
        bool native = GetMatriarch(VillagerManager) && GetPatriarch(VillagerManager);
        int resident = ResidentAdult(candidate), dowry = *(int *)(s + 8);
        bool r = OriginalDatingHandleMessage(scene, message, param);
        if (!native && resident >= 0 &&
            *(int *)(Villager(resident) + 0x2A38) == *(int *)(Villager(candidate) + 0x2A38))
            SameGenderWedding(resident, candidate, dowry);
        return r;
    }
    return OriginalDatingHandleMessage(scene, message, param);
}

// Force Marriage Email: the same mail the main scene queues (0x44526A) when a
// proposal is due. Only when the family can marry (parent-2 free).
static const wchar_t *ForceMarriageEmail() {
    if (!CurrentFamily() || !CanMarry(FamilyTree))
        return TR(L"Nobody in the family can get married right now.");
    if (!GetMatriarch(VillagerManager) && !GetPatriarch(VillagerManager))
        return TR(L"There is no adult to propose to.");
    if (MailQueued(GameStateGet(), 2))  // the game queues only one (0x424500 checks 0x424030), as VF2 does
        return TR(L"A marriage proposal is already queued.");
    QueueMail(GameStateGet(), 2);
    return TR(L"A marriage proposal has been queued.");
}

// Divorce Spouse: research/villagers.md section 3's recipe. The spouse is the
// one who married in (parent-2 of the current family).
static const wchar_t *DivorceSpouse() {
    unsigned char *r = CurrentFamily();
    int spouse = SpouseSlot();
    if (!r || spouse < 0) return TR(L"Nobody in the house is married.");
    LogFamilyEvent(LOGS_DIVORCE, spouse);   // Family History: logged while the spouse is still in the house
    // As VF2DivorceSpouse: allowed at any time, even while expecting. VF1 (unlike VF2) creates the babies at
    // conception and reserves their villager slots (theGameState +0x1B120..0x1B128), so when the spouse who
    // leaves is the one expecting, that pregnancy ends with them and the reserved slots are freed, as Evict
    // does; otherwise nobody would be left to deliver them and the slots would stay taken in the save.
    // A pregnancy of the parent who stays is kept.
    unsigned char *v = Villager(spouse);
    if (Pregnant(spouse)) {
        unsigned char *gs = GameStateBytes();
        *(int *)(v + 0x2AF8) = 0;
        *(int *)(gs + 0x1B120) = -1; *(int *)(gs + 0x1B124) = -1; *(int *)(gs + 0x1B128) = -1;
    }
    DetachAll(v);
    ForgetPlans(v, v);
    if (v[0x13575]) ClearFocus(VillagerManager);
    v[0x13574] = 0;
    // VF2 clears the whole 0xD8-byte second-adult record of the family.
    memset(r + 0xDC, 0, 0xD8);
    *(int *)(r + 0xDC + 0x28) = -1;  // VF1's "no villager slot" for a record
    SaveCurrentGame(GameStateGet());
    return 0;
}

// ---------------------------------------------------------------- children
// The name field holds 24 bytes and its NUL (the game writes at most 0x19); the name is stored as UTF-8, cut only
// between whole characters (text_names.inc), so nothing that fits is lost and nothing is cut in half. A longer name
// (up to the one name limit) is stored as its short form, the whole name in the save's Names file, when
// vf1text.dll or vf1font.dll is installed (StoreTypedName).
static void SetName(int slot, const wchar_t *name) {
    char s[26] = { 0 };
    if (!name || !name[0]) return;
    if (StoreTypedName(name, s) <= 0) return;
    strncpy_s((char *)(Villager(slot) + 0x2A44), 0x19, s, _TRUNCATE);
}

// A child of the current couple, any age 2-13: the parents' names, heads and
// bodies go into the new villager the way a birth records them, so the look is
// inherited, and AddOffspring puts it in the Family Tree. Not a birth: no
// "new baby" event and no births statistic.
static const wchar_t *SpawnChild(int gender, int years, const wchar_t *name) {
    if (!CurrentFamily()) return TR(L"There is no family yet.");
    if (EmptyOffspringSlots(FamilyTree) <= 0) return FamilyFullText();
    if (years < 2 || years > 13) return TR(L"Enter an age from 2 to 13.");
    int a = FounderSlot(), b = SpouseSlot();
    if (a < 0) a = b;
    if (b < 0) b = a;
    if (a < 0) return TR(L"A child needs at least one parent in the house.");
    unsigned char *p1 = Villager(a), *p2 = Villager(b);
    int slot = SpawnPeepFull(VillagerManager, -1, gender, years * 20, VillagerName(a), VillagerName(b),
                             *(int *)(p1 + 0x2A64), *(int *)(p1 + 0x2A60), *(int *)(p2 + 0x2A64),
                             *(int *)(p2 + 0x2A60), 0, 0, 0);
    if (slot < 0) return TR(L"The house is full.");
    SetName(slot, name);
    AddOffspring(FamilyTree, Villager(slot));
    GiveLastName(slot, LAST_BORN, a, b);    // Family Members Have Last Names: the parents' rule
    LogFamilyEvent(LOGS_SPAWN_CHILD, slot, a, b);
    return 0;
}

// Adopt an outside child: the game's own "The Little Visitor" event (the
// abandoned child at the door, choice A "Adopt ... into your family",
// CEventTheLittleVisitor1/2::ImpactGame 0x418800 / 0x4188B0) does exactly this:
// SpawnPeep(voice 1, gender, 60 units = 3 years) with no parents, AddOffspring
// into the Family Tree, then achievement progress 0xC and 0xD. This does the
// same at any age 2-13 with an optional name. The child has no parents in the
// house, so its look is the game's own random one, not the couple's.
static const wchar_t *AdoptOutsideChild(int gender, int years, const wchar_t *name) {
    if (!CurrentFamily()) return TR(L"There is no family yet.");
    if (EmptyOffspringSlots(FamilyTree) <= 0) return FamilyFullText();
    if (years < 2 || years > 13) return TR(L"Enter an age from 2 to 13.");
    int slot = SpawnPeep(VillagerManager, 1, gender, years * 20);
    if (slot < 0) return TR(L"The house is full.");
    SetName(slot, name);   // SetName fits the name to its field, whole characters only
    AddOffspring(FamilyTree, Villager(slot));
    GiveLastName(slot, LAST_ADOPTED);       // Family Members Have Last Names: the family's last name
    LogFamilyEvent(LOGS_ADOPT_CHILD, slot);
    IncrementProgress(Achievements, 0xC, 1);
    IncrementProgress(Achievements, 0xD, 1);
    return 0;
}

// ---------------------------------------------------------------- Revive a Family Member
// vf1revive.dll (the Revive setting) keeps a snapshot of everyone who died; this brings one back, for money. The
// price is the one constant below: $25,000 (the owner, 2026-11-26), above the game's dearest purchase (the third career
// room, $15,000) and Adoption Services ($4,000, a new child), since it brings back the same person. Free while Free and
// Guaranteed Cheats is on, as every paid item.
static const int kRevivePrice = 25000;
static int RevivePrice() { return gFreeCheats ? 0 : SliderPrice(kRevivePrice); }   // x the Prices slider (sliders.inc)

// vf1revive.cpp's REVIVE_* reasons, in words.
static const wchar_t *ReviveRefusal(int why) {
    switch (why) {
    case 0: return 0;
    case 1: return TR(L"They are not dead (they were brought back already).");
    case 2: return TR(L"They are of an earlier generation: only the current generation can be revived for now.");
    case 3: return TR(L"They are alive in the house.");
    case 4: return TR(L"The house is full.");
    case 5: return TR(L"Their age at death is not known, so they cannot be brought back.");
    case 8: return TR(L"There is no family yet.");
    }
    return TR(L"They could not be brought back. Nothing was changed.");
}

// Brings snapshot `i` back and charges the price; 0 when done, or the reason (nothing charged).
static const wchar_t *ReviveMember(int i, int *how) {
    int info[11];
    if (!ReviveCount || !ReviveInfo(i, info)) return TR(L"There is no such family member.");
    if (const wchar_t *why = ReviveRefusal(info[1])) return why;
    int price = RevivePrice();
    if (CurrentMoney() < price) return TR(L"You don't have enough money for that.");
    int slot = ReviveDo(i, how);
    if (slot < 0) return ReviveRefusal(-slot);
    if (price) MoneyAdjust(Money, (float)-price, false);
    LogFamilyEvent(LOGS_REVIVED, slot, info[3], *how);   // the age at death, and how they came back
    return 0;
}

// ---------------------------------------------------------------- Evict Family and Adopt New Person
// Both open the game's own new-family adoption screen (CAdoptionScene with
// +0x10 = 0, scene 7), as Next Generation opens it (0x43926C..0x43927A). On
// Adopt that screen starts a new family tree (0x4368C5) and sets the starting
// money (0x4368D6); while one of these is pending, both calls are adjusted:
// the money is kept, and Adopt New Person adds the new adult as the next
// generation of the existing tree instead of wiping it.
enum { ADOPT_NONE, ADOPT_EVICT, ADOPT_NEW_PERSON };  // gAdoptionMode, features.inc

static bool __fastcall AdoptStartFamilyTree(void *tree, void *, void *villager) {
    if (gAdoptionMode == ADOPT_NEW_PERSON) {
        if (*(int *)tree >= 30) MakeRoomInTree(tree);
        return StartNextGeneration(tree, villager, -1);
    }
    return StartFamilyTree(tree, villager);
}
static void __fastcall AdoptMoneySet(void *money, void *, float amount) {
    if (gAdoptionMode != ADOPT_NONE) {
        gAdoptionMode = ADOPT_NONE;
        return;
    }
    MoneySet(money, amount);
}

static void OpenNewFamilyAdoption(void *storeScene, int mode) {
    unsigned char *gs = GameStateBytes();
    // Family History: logged before anything changes (it names the household Evict sends away).
    if (mode == ADOPT_EVICT) LogFamilyEvent(LOGS_EVICT, -1);
    gAdoptionMode = mode;
    SetSceneActive(storeScene, false);
    ClearFocus(VillagerManager);
    if (mode == ADOPT_EVICT) {  // VF2's Evict: reset the family tree and the villagers, keep the rest
        ResetFamilyTree(FamilyTree);
        ResetVillagers(VillagerManager);
    }
    // Nobody is left to deliver babies reserved earlier (theGameState::Init's value).
    *(int *)(gs + 0x1B120) = -1; *(int *)(gs + 0x1B124) = -1; *(int *)(gs + 0x1B128) = -1;
    ((unsigned char *)AdoptionScene())[0x10] = 0;
    *(int *)(gs + 0x1B300) = 7;
}

// ---------------------------------------------------------------- installation
// A `call rel32` at `site` that must currently reach `target`.
static bool RetargetCall(unsigned site, unsigned target, void *replacement) {
    unsigned char *p = (unsigned char *)site;
    if (p[0] != 0xE8) return false;
    unsigned now = site + 5 + *(int *)(p + 1);
    if (now == (unsigned)replacement) return true;
    if (now != target) return false;
    int rel = (int)((unsigned)replacement - (site + 5));
    return WriteCode(site + 1, &rel, 4);
}

// Force Successful Pregnancy skips the refusal that has nothing to do with whether a pregnancy would
// succeed (VF2: "exactly the random refusals, nothing else"). In VF1's drop-on-spouse pairing the
// only such refusal is the baby cooldown: the pairing compares gameState+0x1B150 with the current
// seconds (call at 0x4412CA, `cmp [ecx+0x1B150], eax; jae too_soon`, string 0x3E3 "too soon"). While
// the shot is armed that call reports the largest possible time, so the cooldown always counts as over.
static unsigned __fastcall PairingSeconds(void *gameState, void *) {
    if (ForceArmed()) return 0xFFFFFFFFu;
    return ((unsigned (__thiscall *)(void *))0x4036D0)(gameState);
}
// A couple that cannot conceive ("private adult romantic time", VF2): same-sex, or an opposite-sex couple
// whose family already has six children. Used by the caption, and below by the cooldown.
static bool PrivateCoupleNow() {
    int a = FounderSlot(), b = SpouseSlot();
    if (a < 0 || b < 0) return false;
    // VF2ClassifyRomanticSpouseDrop: a same-sex couple only while Marriage candidates is Same sex or Either.
    bool sameSex = *(int *)(Villager(a) + 0x2A38) == *(int *)(Villager(b) + 0x2A38);
    if (sameSex) return gVillage.sameSex != 0;
    return EmptyOffspringSlots(FamilyTree) <= 0;
}

// VF2's cooldown rule (VF2StoreTryForBabyCooldownMaybe): the failed-attempt cooldown is not stored for a
// couple that cannot conceive (so they can try again at once instead of "It is too soon to try to make a
// baby again."), nor for an older couple (50+) while Allow Older Pregnancies is on. VF1 stores it in the
// plan step that rolls ChanceOfPregnancy: `mov [eax+0x1B150], edi` (edi = now + 0x4B0, the same 1,200 s
// VF2 uses) at 0x48EC70.
extern "C" int __cdecl ShouldStoreFailedAttemptCooldown() {
    if (gPrivateRomantic && PrivateCoupleNow()) return 0;
    if (gOlderPregnancies) {
        // VF2StoreTryForBabyCooldownMaybe: either parent 50 or older (internal age >= 50 * 20)
        int a = FounderSlot(), b = SpouseSlot();
        if ((a >= 0 && *(int *)(Villager(a) + 0x2A34) >= 50 * 20) || (b >= 0 && *(int *)(Villager(b) + 0x2A34) >= 50 * 20))
            return 0;
    }
    return 1;
}
__declspec(naked) static void CooldownStoreDetour() {
    __asm {
        pushad
        call ShouldStoreFailedAttemptCooldown
        test eax, eax
        popad                       // does not change the flags
        jz skip
        mov dword ptr [eax + 0x1B150], edi
    skip:
        push 0x48EC76               // the stock code continues with `call 0x48F9F0`
        ret
    }
}
static void InstallCooldownRule() {
    static const unsigned char stock[] = { 0x89, 0xB8, 0x50, 0xB1, 0x01, 0x00 };  // mov [eax+0x1B150], edi
    InstallJump(0x48EC70, stock, 6, (void *)&CooldownStoreDetour);
}

// Always installed (one pregnancy per house). `cheats`: Allow Older Pregnancies or Cheat Upgrades is on, the two that
// share the roll's call site (ChanceWrapper) and the pairing's clock (Force Successful Pregnancy); with both off the
// roll is the game's own.
static void InstallChanceHook(bool cheats) {
    // the step's exit, where ChanceStep leaves: pop edi; pop esi; mov ecx, [esp+0x28]
    static const unsigned char stepExit[] = { 0x5F, 0x5E, 0x8B, 0x4C, 0x24, 0x28 };
    if (cheats) gChanceRoll = (void *)&ChanceWrapper;
    if (BytesAre(0x48EE5A, stepExit, sizeof stepExit))
        RetargetCall(0x48EB8C, 0x48FC10, (void *)&ChanceStep);
    else if (cheats)                // the exit is not the game's: no guard, the settings' roll as before
        RetargetCall(0x48EB8C, 0x48FC10, (void *)&ChanceWrapper);
    if (cheats)
        RetargetCall(0x4412CA, 0x4036D0, (void *)&PairingSeconds);
}

// Next Generation, exactly the Virtual Families 2 patcher's VF2CanStartNextGenerationAtOlderAge (part of
// Allow Older Pregnancies). The Family Tree screen shows its Next Generation button only when the current
// family's "a parent died and children survive" flag is set (CFamilyTree 0x481780, called at 0x439390).
// While Allow Older Pregnancies is on, the button is also offered when a child survives and the oldest
// villager who is in the game, at home and alive is 60 or older. The game's own flow then retires everyone
// but the chosen heir, as it does after a death.
static bool __fastcall NextGenerationGate(void *tree) {
    typedef bool (__thiscall *FlagFn)(void *);
    if (((FlagFn)0x481780)(tree)) return true;
    if (!gOlderPregnancies) return false;
    if (((ThisIntFn)0x481850)(tree) <= 0) return false;  // CountSurvivingChildren
    int oldest = -1;
    for (int i = 0; i < 30; ++i) {
        unsigned char *v = Villager(i);
        if (!v[0x13574] || v[0x13578] || *(int *)(v + 0x2AE0) <= 0) continue;  // active, at home, health > 0
        if (*(int *)(v + 0x2A34) > oldest) oldest = *(int *)(v + 0x2A34);
    }
    return oldest >= 60 * 20;
}
static void InstallNextGenerationGate() {
    RetargetCall(0x439390, 0x481780, (void *)&NextGenerationGate);
}

// Fraternal Twins/Triplets, with or without Cheat Upgrades (`cheats`: the babies' spawn that gives Next babies
// Male / Female their sex; the game's own without them).
static void InstallFraternalTwins(bool cheats) {
    const FtGame game = { 0x14640, 0x145FC, 0x2A44, 0x2AFC, GetRandom,
                          cheats ? (FtSpawnFn)(void *)&BabySpawnWrapper : (FtSpawnFn)0x48B2E0, (FtCopyFn)0x48B350 };
    Ft = game;
    RetargetCall(0x486627, 0x48B2E0, (void *)&FtFirstBaby);
    RetargetCall(0x4866EA, 0x48B350, (void *)&FtNextBaby);
    RetargetCall(0x486757, 0x48B350, (void *)&FtNextBaby);
}

static void InstallFamilyHooks() {
    RetargetCall(0x4368C5, 0x481E00, (void *)&AdoptStartFamilyTree);
    RetargetCall(0x4368D6, 0x422640, (void *)&AdoptMoneySet);
    RetargetCall(0x48EBB2, 0x4864D0, (void *)&ImpregnateWrapper);
    RetargetCall(0x486570, 0x403650, (void *)&FirstBabyRoll);
    RetargetCall(0x486586, 0x403650, (void *)&SecondBabyRoll);
    if (!SettingOn(L"FraternalTwins", false))          // else InstallFraternalTwins, which calls it for each baby
        RetargetCall(0x486627, 0x48B2E0, (void *)&BabySpawnWrapper);
    RetargetCall(0x43845F, 0x48BC60, (void *)&CandidateSpawnWrapper);
    HookVtableSlot(DatingVtable + 3, (void *)&DatingHandleMessage, (unsigned *)&OriginalDatingHandleMessage);
}
