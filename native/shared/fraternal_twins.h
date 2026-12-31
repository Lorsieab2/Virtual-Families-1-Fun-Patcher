// fraternal_twins.h -- Fraternal Twins/Triplets, the same file in the Virtual Families 1 and 2 Fun Patchers.
//
// Both games make the babies of a pregnancy the same way (CVillager::Impregnate): the first baby by the villager
// manager's twelve-argument SpawnSpecificPeep (the parents' names, heads and bodies: its own head, body, likes,
// dislikes and first name), and each baby after it by SpawnSpecificPeep(CVillager &), a copy of the one before it
// (InitTwin: the same sex, head, body, likes and dislikes; another first name). The two copy calls come here instead: a fraternal
// baby is made by the first baby's own call again, with the same parents and the game's own random sex (-1), so a
// one-shot that chooses the babies' sex still chooses it; an identical one is made by the game's copy.
//
// The odds of twins and triplets themselves are not touched. The owner (2026-12-30): "50% chance for twins/triplet
// births to be fraternal instead of identical", and a triplet birth can also have two alike and one different.
//   twins:    50% identical, 50% fraternal
//   triplets: 50% all identical, 25% two identical and one fraternal (each of the three as likely to be the one),
//             25% all fraternal
#pragma once

#define FT_ARGS 12
#define FT_GENDER 1                          // the first baby's call: voice, sex, age, father's name, mother's name, ...
#define FT_MOTHER_NAME 4

typedef int(__cdecl *FtRandomFn)(int n);     // the game's GetRandom: 0..n-1
typedef int(__thiscall *FtSpawnFn)(void *manager, int, int, int, int, int, int, int, int, int, int, int, int);
typedef int(__thiscall *FtCopyFn)(void *manager, void *first);

struct FtGame {
    unsigned villagers, villagerSize;        // the manager's villagers: the first one's place, and each one's size
    unsigned motherName, babiesCarried;      // in a villager: her name, and how many she carries (1, 2 or 3)
    FtRandomFn random;
    FtSpawnFn spawn;                         // what the first baby's call reached
    FtCopyFn copy;                           // SpawnSpecificPeep(CVillager &)
};
struct FtBirth {
    int args[FT_ARGS];                       // the first baby's call
    int slots[3];                            // the babies made so far (-1: no room for one)
    int made;
    int alike[3];                            // for each baby after the first: the earlier baby it copies, -1 fraternal
};
static FtGame Ft;
static FtBirth FtNow;

// Who copies whom in a birth of `babies`.
static void FtRoll(int babies, FtRandomFn random, int alike[3]) {
    alike[0] = -1;
    alike[1] = alike[2] = 0;
    if (random(2)) return;                   // identical, all of them
    alike[1] = -1;
    if (babies < 3) return;
    alike[2] = -1;
    if (random(2)) return;                   // all three fraternal
    const int other = random(3);             // two alike and one not: which one is not
    if (other == 0) alike[2] = 1;
    else if (other == 1) alike[2] = 0;
    else alike[1] = 0;
}

static int FtSpawn(void *manager, const int *a, int gender) {
    return Ft.spawn(manager, a[0], gender, a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9], a[10], a[11]);
}

// The first baby's call.
static int __fastcall FtFirstBaby(void *manager, void *, int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7,
                                  int a8, int a9, int a10, int a11) {
    const int args[FT_ARGS] = { a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11 };
    for (int i = 0; i < FT_ARGS; ++i) FtNow.args[i] = args[i];
    FtNow.slots[0] = FtSpawn(manager, args, args[FT_GENDER]);
    FtNow.made = 1;
    return FtNow.slots[0];
}

// The second and the third baby's call; `before` the baby before it, which the game would copy.
static int __fastcall FtNextBaby(void *manager, void *, void *before) {
    const int k = FtNow.made;
    if (k < 1 || k > 2) return Ft.copy(manager, before);         // not after a first baby: the game's own copy
    if (k == 1) {
        const char *mother = (const char *)FtNow.args[FT_MOTHER_NAME] - Ft.motherName;
        FtRoll(*(const int *)(mother + Ft.babiesCarried), Ft.random, FtNow.alike);
    }
    const int like = FtNow.alike[k];
    int slot;
    if (like < 0) {
        slot = FtSpawn(manager, FtNow.args, -1);
    } else {
        const int s = FtNow.slots[like];
        void *model = s >= 0 ? (char *)manager + Ft.villagers + Ft.villagerSize * (unsigned)s : before;
        slot = Ft.copy(manager, model);
    }
    FtNow.slots[k] = slot;
    FtNow.made = k + 1;
    return slot;
}
