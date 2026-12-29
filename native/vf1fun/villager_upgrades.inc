// villager_upgrades.inc -- the Virtual Families 2 patcher's villager-details cheats that exist in Virtual
// Families 1, as free rows on the Villager Cheats page:
//   Add Running Like           gives the liking for running, clears the dislike
//   Set Age to 18              this villager only
// and helpers of VF2's paid services (services.inc): Boarding School (a child leaves the house like the game's
// own "is going to college" departure) and the likes and dislikes lists.
//
// Likes and dislikes are two 3-slot lists of indexes (-1 = empty) at villager
// +0x13620 and +0x1362C, into the comma-separated name lists of strings 0x45B
// (likes, read by 0x481E20) and 0x45C (dislikes, read by 0x481420).

// The lists in English whatever the translation (translate.inc): the code finds a like by its English name and the
// game keeps only the index, so the English list is the one to search (a translated list has the same items).
static const char *LikeNames() { const char *e = GameEnglish(0x45B); return e ? e : GetString(StringsGet(), 0x45B); }
static const char *DislikeNames() { const char *e = GameEnglish(0x45C); return e ? e : GetString(StringsGet(), 0x45C); }

static int NameIndex(const char *list, const char *name) {  // index of `name` in "a, b, c", or -1
    if (!list) return -1;
    size_t n = strlen(name);
    int index = 0;
    const char *p = list;
    while (*p) {
        while (*p == ' ') ++p;
        const char *end = strchr(p, ',');
        size_t len = end ? (size_t)(end - p) : strlen(p);
        if (len == n && strncmp(p, name, n) == 0) return index;
        if (!end) break;
        p = end + 1;
        ++index;
    }
    return -1;
}
static int NameCount(const char *list) {
    if (!list || !*list) return 0;
    int n = 1;
    for (const char *p = list; *p; ++p) if (*p == ',') ++n;
    return n;
}
static bool NameAt(const char *list, int index, char *out, int cap) {
    const char *p = list;
    for (int i = 0; p && *p; ++i) {
        while (*p == ' ') ++p;
        const char *end = strchr(p, ',');
        size_t len = end ? (size_t)(end - p) : strlen(p);
        if (i == index) {
            if ((int)len >= cap) len = cap - 1;
            memcpy(out, p, len); out[len] = 0;
            return true;
        }
        if (!end) break;
        p = end + 1;
    }
    return false;
}

static int *Likes(int i) { return (int *)(Villager(i) + 0x13620); }
static int *Dislikes(int i) { return (int *)(Villager(i) + 0x1362C); }

// Puts entry `at` of the likes (or dislikes) into the first free place of `to`, unless it is there already, and clears
// its opposite, entry `opposite` of `from`. False: every place is full, and nothing was changed.
static bool PutWord(int *to, int at, int *from, int opposite) {
    int room = -1;
    bool has = false;
    for (int s = 0; s < 3; ++s) {
        if (to[s] == at) has = true;
        else if (to[s] == -1 && room < 0) room = s;
    }
    if (!has && room < 0) return false;
    if (!has) to[room] = at;
    for (int s = 0; s < 3; ++s) if (opposite >= 0 && from[s] == opposite) from[s] = -1;
    return true;
}

// Gives the like called `name`, and clears the matching dislike. Returns 0 when done, or the reason.
static const wchar_t *GiveLike(int i, const char *name) {
    int like = NameIndex(LikeNames(), name);
    if (like < 0) return TR(L"The game has no such like.");
    return PutWord(Likes(i), like, Dislikes(i), NameIndex(DislikeNames(), name))
               ? 0 : TR(L"Every like slot is already full.");
}

// Age in units is villager +0x2A34, 20 units = 1 year. Written directly to 360 (18 years) for everyone,
// exactly as the Virtual Families 2 patcher's VF2SetSelectedVillagerAge does (owner decision: "Set age to 18"
// directly sets the age).
static const wchar_t *SetAgeTo18(int i) {
    *(int *)(Villager(i) + 0x2A34) = 18 * 20;
    return 0;
}

// The game's own "goes to college" departure (0x489EB5..0x489ED8): forget plans,
// SetLeftHome, life event 5 (the "is going to college!" picture). Children only.
typedef void (__thiscall *SetLeftHomeFn)(void *villager);
static const wchar_t *BoardingSchool(int i) {
    if (HasCareer(i)) return TR(L"Boarding school is for children only.");
    unsigned char *v = Villager(i);
    if (v[0x13578]) return TR(L"Has already left home.");
    ForgetPlans(v, v);
    if (v[0x13575]) ClearFocus(VillagerManager);
    LogFamilyEvent(LOGS_BOARDING_SCHOOL, i);   // Family History: the departure that follows is Boarding School
    ((SetLeftHomeFn)0x4857F0)(v);
    QueueLifeEventPending(GameStateGet(), 5, *(int *)(v + 0x13538), -1);
    return 0;
}

static const wchar_t *ApplyVillagerUpgrade(int id, int slot) {
    switch (id) {
    case ID_VC_RUNNING: return GiveLike(slot, "running");
    case ID_VC_AGE18: return SetAgeTo18(slot);
    }
    return 0;
}
