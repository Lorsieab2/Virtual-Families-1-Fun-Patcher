// custom_event_effects.inc -- included by vf1fun.cpp after details_upgrades.inc.
//
// The effects a Custom Event of format version 3 can have beyond the earlier ones (custom_events.inc CE_LIKE and on;
// vf1_custom_events.EFFECT_KEYWORDS_3). Each is made by the routine the patcher's own menus use, for the event's person:
//   Like / Dislike  PutWord (villager_upgrades.inc): the first free place, the opposite cleared; full: nothing changes.
//   Age             DuMoveAge (details_upgrades.inc): a pregnancy's age at conception moves with it. A grown-up never
//                   taken under 18, a child never under 5 (Grant Youth's floors), nobody aged past CE_AGE_SET_HIGH.
//   Rename          the Details screen's own rename, through the call that screen makes (RenameLikeDetails), so the
//                   Family Tree's copy and every DLL of the patcher's that follows a rename follow this one.
//   Adopt / Child   AdoptOutsideChild / SpawnChild (family.inc): the Family Tree, the last name and the Family History
//                   record are theirs.
// A change is made where its line is written (CeLinesFor), once, so the line says what came of it.

static bool CeMadeByCode(int code) {
    return (code >= CE_LIKE && code <= CE_RENAME) || code == CE_ADOPT || code == CE_CHILD;
}

// ---- likes and dislikes, by their places in the game's lists
static int CeLikeCount() { return NameCount(LikeNames()); }

// Entry `at` as the game shows it (in English for the Family History log), or "?".
static const wchar_t *CeLikeWord(int at, bool dislike) {
    static wchar_t word[64];
    char s[64];
    const char *english = dislike ? DislikeNames() : LikeNames();
    const char *list = gTrEnglish ? english : GetString(StringsGet(), dislike ? 0x45C : 0x45B);
    if (!NameAt(list, at, s, sizeof s) && !NameAt(english, at, s, sizeof s)) return L"?";
    wcsncpy_s(word, NameW(s, sizeof s), _TRUNCATE);
    return word;
}

// The like (or dislike) given; false when nothing changed: no free place, or they had it already.
static bool CeLikeMake(int person, int at, bool dislike) {
    char name[64];
    if (!NameAt(dislike ? DislikeNames() : LikeNames(), at, name, sizeof name)) return false;
    int *to = dislike ? Dislikes(person) : Likes(person), *from = dislike ? Likes(person) : Dislikes(person);
    int was[6];
    memcpy(was, to, 12);
    memcpy(was + 3, from, 12);
    PutWord(to, at, from, NameIndex(dislike ? LikeNames() : DislikeNames(), name));
    return memcmp(was, to, 12) != 0 || memcmp(was + 3, from, 12) != 0;
}

// ---- the age
// The age (in units) an Age effect gives someone of `age`: `years` more (or fewer), or set to `years`. Pure.
static int CeAgeTarget(int age, bool grown, int years, bool set) {
    const int floor = grown ? kDuGrownFloor : kDuChildFloor, most = CE_AGE_SET_HIGH * 20;
    int target = set ? years * 20 : age + years * 20;
    if (target > most) target = age > most && !set ? age : most;
    if (target < floor && (set || target < age)) target = !set && age < floor ? age : floor;   // years more always count
    return target;
}

// ---- the first name
static const unsigned kDetailsRenameCall = 0x44BCF8;   // the Details screen's call of CFamilyTree::ChangeName 0x481C20
typedef void (__thiscall *CeChangeNameFn)(void *tree, void *villager, const char *name);

// The others whose records name the family member in `slot` as their father, their mother or the father of the baby they
// expect, by name and looks, are given the new name `field` there (what the patcher's own renames change in a save:
// vf1_last_names.parents_at_home). Left alone when someone else at home shares both.
static void CeRenameInRecords(int slot, const char *old, const char *field) {
    static const struct { int name, room, head, body; } kNamed[] = {
        { 0x2A68, 0x1A, 0x2A9C, 0x2AA0 }, { 0x2A82, 0x1A, 0x2AA4, 0x2AA8 }, { 0x2AB0, 0x1C, 0x2AD0, 0x2ACC } };
    const int head = *Head(slot), body = *Body(slot);
    for (int i = 0; i < VillagerSlots; ++i)
        if (i != slot && VillagerPresent(i) && *Head(i) == head && *Body(i) == body
            && strncmp(VillagerName(i), old, 0x19) == 0) return;
    for (int i = 0; i < VillagerSlots; ++i) {
        if (i == slot || !VillagerPresent(i)) continue;
        unsigned char *v = Villager(i);
        for (const auto &f : kNamed) {
            if (*(int *)(v + f.head) != head || *(int *)(v + f.body) != body
                || strncmp((const char *)(v + f.name), old, 0x19) != 0) continue;
            memset(v + f.name, 0, f.room);
            strncpy_s((char *)(v + f.name), f.room, field, _TRUNCATE);
        }
    }
}

// The stored name `field` (0x19 bytes with its NUL) given as the Details screen gives a typed one: the screen's own call
// (a DLL that follows renames took it over: Skin Tones, Original Looks and the rest), then the name's bytes.
static bool RenameLikeDetails(int slot, const char *field) {
    const unsigned char *call = (const unsigned char *)kDetailsRenameCall;
    if (call[0] != 0xE8) return false;
    unsigned char *v = Villager(slot);
    char old[0x1A] = { 0 };
    memcpy(old, v + 0x2A44, 0x19);
    CeRenameInRecords(slot, old, field);
    ((CeChangeNameFn)(kDetailsRenameCall + 5 + *(const int *)(call + 1)))(FamilyTree, v, field);
    memcpy(v + 0x2A44, field, 0x19);
    return true;
}

static wchar_t gCeWas[CE_NAME_CAP];           // the name before the last Rename, or the last child's name: for the line

// The person's first name changed to `typed` ("": a random one nobody at home has, of the game's names for their sex);
// their own last name stays. False: not made (a name that does not fit the game's box with it).
static bool CeRenameMake(int person, const wchar_t *typed) {
    wchar_t first[ME_CHOSEN_ROOM + CE_NAME_CAP], last[ME_LAST_ROOM], whole[CE_NAME_CAP + ME_LAST_ROOM + ME_CHOSEN_ROOM];
    wcscpy_s(first, typed);
    if (!first[0]) {
        MeChosenFrom(MeNamesList(*(int *)(Villager(person) + 0x2A38) == 1));
        wcscpy_s(first, gMeChosen);
        gMeChosen[0] = 0;
    }
    if (!first[0]) return false;
    MeOwnLastName(person, last, ME_LAST_ROOM);
    swprintf(whole, sizeof whole / sizeof whole[0], last[0] ? L"%ls %ls" : L"%ls%ls", first, last);
    char field[0x1A] = { 0 }, all[VF1_NAME_BOX_BYTES + 1];
    const int bytes = FitNameStored(whole, all, VF1_NAME_BOX_BYTES);
    if (bytes <= 0 || (!TextStoreName && bytes > kDetailsTypedBytes)) return false;   // else cut: never half a name
    if (StoreTypedName(whole, field) <= 0) return false;
    wcsncpy_s(gCeWas, NameW(VillagerName(person), 0x19), _TRUNCATE);
    field[0x18] = 0;
    return RenameLikeDetails(person, field);
}

// ---- a child
static bool CeChildMake(const CeEffect &x) {
    bool here[VillagerSlots];
    for (int i = 0; i < VillagerSlots; ++i) here[i] = VillagerPresent(i);
    const int sex = x.b == 2 ? (int)CeRandom(2) : x.b;
    if (x.code == CE_ADOPT ? AdoptOutsideChild(sex, x.a, 0) : SpawnChild(sex, x.a, 0)) return false;   // a reason
    gCeWas[0] = 0;
    for (int i = 0; i < VillagerSlots; ++i)
        if (!here[i] && VillagerPresent(i)) wcsncpy_s(gCeWas, NameW(VillagerName(i), 0x19), _TRUNCATE);
    return true;
}

// ---- a health (CE_HEALTH_SET)
// The game's own SetHealth with cause -1, "Unknown", as the Story page's Set exact values (story_page.inc): at 0 the
// game treats them as it does everyone who died.
static void CeSetHealth(int person, int health) { StorySetHealth(Stat(person, 0), health, kStoryCauseUnknown); }

// ---- making one, and its line
// 1 made, -1 not.
static int CeNewMake(const CeEffect &x, int person) {
    if (x.code == CE_ADOPT || x.code == CE_CHILD) return CeChildMake(x) ? 1 : -1;
    if (person < 0 || person >= VillagerSlots || !VillagerPresent(person)) return -1;
    if (x.code == CE_RENAME) return CeRenameMake(person, x.name) ? 1 : -1;
    LogSnap before = {};
    if (LogOn()) before = LogSnapOf(person);
    bool made = false;
    if (x.code == CE_LIKE || x.code == CE_DISLIKE) {
        made = CeLikeMake(person, x.a, x.code == CE_DISLIKE);
    } else if (x.code == CE_AGE) {
        unsigned char *v = Villager(person);
        const int target = CeAgeTarget(*DuAge(v), DuGrownUp(person), x.a, x.b == 1);
        made = target != *DuAge(v);
        if (made) DuMoveAge(v, target);
    }
    if (made && LogOn()) LogValues(person, LOG_EN(L"Custom Event"), before);
    return made ? 1 : -1;
}

// The line of effect `x` (x.made as CeNewMake gave it; 0: as it could be made now, for the panel's size).
static void CeNewLine(const CeEffect &x, int person, wchar_t *out, int cap) {
    out[0] = 0;
    const bool there = person >= 0 && person < VillagerSlots && VillagerPresent(person);
    const bool refused = x.made < 0;
    switch (x.code) {
    case CE_LIKE: case CE_DISLIKE:            // nothing changed: no line ("(no effect)" when it is the only one)
        if (!refused && there)
            _snwprintf_s(out, cap, _TRUNCATE, x.code == CE_LIKE ? TR(L"{name} now likes %ls.") : TR(L"{name} now dislikes %ls."),
                         CeLikeWord(x.a, x.code == CE_DISLIKE));
        return;
    case CE_AGE:
        if (refused || !there) { CeLineCopy(out, cap, TR(L"{name}'s age could not be changed.")); return; }
        CeLinef(out, cap, TR(L"{name} is now %d years old."),
                (x.made ? *DuAge(Villager(person))
                        : CeAgeTarget(*DuAge(Villager(person)), DuGrownUp(person), x.a, x.b == 1)) / 20);
        return;
    case CE_RENAME:
        if (refused || !there) { CeLineCopy(out, cap, TR(L"{name}'s name could not be changed.")); return; }
        _snwprintf_s(out, cap, _TRUNCATE, TR(L"%ls is now called {name}."),
                     x.made ? gCeWas : NameW(VillagerName(person), 0x19));
        return;
    case CE_ADOPT: case CE_CHILD:
        if (refused) { CeLineCopy(out, cap, TR(L"No child could join the family (it may be full).")); return; }
        _snwprintf_s(out, cap, _TRUNCATE, x.code == CE_ADOPT ? TR(L"%ls is adopted into the family.")
                                                             : TR(L"%ls, a child of the couple, joins the family."),
                     x.made && gCeWas[0] ? gCeWas : TR(L"A child"));
        return;
    }
}
