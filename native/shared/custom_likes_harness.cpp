// custom_likes_harness.cpp -- the test harness of vf1likes.dll and vf2likes_b200.dll (custom_likes.h): a stand-in game
// that rolls, renames, shows, loses and revives people, and checks what the companion makes of it. Shared, byte for
// byte, by both patchers; CL_VF2 builds the Virtual Families 2 one. Never shipped.
//
//   custom_likes_harness.exe <empty folder>\        "custom likes: ok" when every check held
//
// The stand-in's routines start as the game's do (the same first bytes at the places that are hooked) and are
// hooked by the companion's own install.
#pragma warning(disable : 4505 4996)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef CL_VF2
#include "../b200likes/b200likes.cpp"
#define SAVES "Virtual Families 2 Patcher"
#else
#include "../vf1likes/vf1likes.cpp"
#define SAVES "Virtual Families 1 Patcher"
#endif

// ---------------------------------------------------------------- the stand-in game
static char gFolder[MAX_PATH];
static void *gVtable[8];
static unsigned char *gState;

static const char *__fastcall FakePath(void *, void *, int slot) {
    static char path[MAX_PATH];
    sprintf(path, "%sGame%d.ldw", gFolder, slot);
    return path;
}

static char gGameText[2][CL_LINE];
static char *GameText(const int *list, int which) {      // as GetListAsString: "w1, w2" with the list's own space
    char *out = gGameText[which];
    int n = 0;
    for (int k = 0; k < 3; ++k) {
        if (list[k] == -1 || list[k] >= CL_GAME_WORDS) continue;
        n += sprintf(out + n, list[k] ? " word%d," : "word%d,", list[k]);
    }
    out[n ? n - 1 : 0] = 0;
    return out;
}
static char *__fastcall GameLikes(const int *list) { return GameText(list, 0); }
static char *__fastcall GameDislikes(const int *list) { return GameText(list, 1); }

static int gRoll[2][3];                                   // what the game rolls next: likes, dislikes
static void __fastcall GamePick(int *dislikes, void *, int *likes) {
    for (int k = 0; k < 3; ++k) { likes[k] = gRoll[0][k]; dislikes[k] = gRoll[1][k]; }
}

// A twin: a copy of the first one's lists and look, named apart (Twin below).
static int __fastcall GameTwin(unsigned char *v, void *, const unsigned char *sibling) {
    memcpy(v, sibling, LOOKS_VILLAGER_STRIDE);
    memset(v + LOOKS_VILLAGER_NAME, 0, 25);
    memcpy(v + LOOKS_VILLAGER_NAME, "Twin", 4);
    return 7;
}

#ifdef CL_VF2
static const unsigned char kEntryBytes[6] = { 0x55, 0x8B, 0xEC, 0x83, 0xEC, 0x10 };
static const unsigned char kUndo[4] = { 0x8B, 0xE5, 0x5D, 0x90 };                      // mov esp, ebp; pop ebp
#else
static const unsigned char kEntryBytes[5] = { 0x51, 0x53, 0x55, 0x56, 0x57 };
static const unsigned char kUndo[5] = { 0x5F, 0x5E, 0x5D, 0x5B, 0x59 };
#endif
enum { GAME_ROLL = CL_GAME_WORDS == 120 ? 121 : CL_GAME_WORDS };
static unsigned char *gCode;

static void MakeCode(ClSites &s) {
    gCode = (unsigned char *)VirtualAlloc(0, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    memset(gCode, 0xCC, 4096);
    const void *to[2] = { (const void *)GameLikes, (const void *)GameDislikes };
    for (int k = 0; k < 2; ++k) {
        unsigned char *p = gCode + 64 * k;
        memcpy(p, kEntryBytes, sizeof kEntryBytes);
        p += sizeof kEntryBytes;
        memcpy(p, kUndo, sizeof kUndo);
        p += sizeof kUndo;
        *p = 0xE9;
        ClRel(p + 1, (unsigned)to[k]);
    }
    unsigned char *init = gCode + 128;                    // Init(likes, dislikes): pick(dislikes; likes)
    static const unsigned char head[] = { 0x8B, 0x44, 0x24, 0x04, 0x8B, 0x4C, 0x24, 0x08, 0x50 };
    memcpy(init, head, sizeof head);
    init[9] = 0xE8;
    ClRel(init + 10, (unsigned)GamePick);
    init[14] = 0xC3;
    unsigned char *twin = gCode + 160;                    // Twin(record, first): mov ecx, [esp+4]; push [esp+8]; call; ret
    static const unsigned char twinHead[] = { 0x8B, 0x4C, 0x24, 0x04, 0xFF, 0x74, 0x24, 0x08 };
    memcpy(twin, twinHead, sizeof twinHead);
    twin[8] = 0xE8;
    ClRel(twin + 9, (unsigned)GameTwin);
    twin[13] = 0xC3;
    s.twinCall = (unsigned)twin + 8;
    s.twinRoutine = (unsigned)GameTwin;
    gCode[192] = gCode[194] = 0x6A;
    gCode[193] = gCode[195] = (unsigned char)GAME_ROLL;
    s.likesText = (unsigned)gCode;
    s.dislikesText = (unsigned)gCode + 64;
    s.entry = sizeof kEntryBytes;
    memcpy(s.stock, kEntryBytes, sizeof kEntryBytes);
    s.pickCall = (unsigned)init + 9;
    s.pickRoutine = (unsigned)GamePick;
    s.bounds[0] = (unsigned)gCode + 192;
    s.bounds[1] = (unsigned)gCode + 194;
    DWORD old;
    VirtualProtect(gCode, 4096, PAGE_EXECUTE_READ, &old);
}

static unsigned char *V(int slot) { return Villager(slot); }
static int *L(int slot) { return ClList(V(slot), CL_LIKE); }
static int *D(int slot) { return ClList(V(slot), CL_DISLIKE); }
static void SetName(unsigned char *field, const char *name) { memset(field, 0, 25); memcpy(field, name, strlen(name)); }

static void House(int slot, bool in) {
#ifdef CL_VF2
    V(slot)[LOOKS_VILLAGER_ACTIVE] = in ? 1 : 0;
#else
    V(slot)[LOOKS_VILLAGER_PRESENT] = in ? 1 : 0;
    *(int *)(V(slot) + LOOKS_VILLAGER_HEALTH) = 100;
#endif
}
static void Empty(int slot) {
    memset(V(slot), 0, LOOKS_VILLAGER_STRIDE);
    for (int k = 0; k < 3; ++k) L(slot)[k] = D(slot)[k] = -1;
}
// CVillager::Init as the companion sees it: the lists picked, then the rest of the person.
static void Init(int slot, const char *name, int sex, int head, int body) {
    memset(V(slot), 0, LOOKS_VILLAGER_STRIDE);
    ((void(__cdecl *)(int *, int *))(void *)(gCode + 128))(L(slot), D(slot));
    SetName(V(slot) + LOOKS_VILLAGER_NAME, name);
    *(int *)(V(slot) + LOOKS_VILLAGER_GENDER) = sex;
    *(int *)(V(slot) + LOOKS_VILLAGER_HEAD) = head;
    *(int *)(V(slot) + LOOKS_VILLAGER_BODY) = body;
}
static int Twin(int slot, int first) {
    return ((int(__cdecl *)(unsigned char *, unsigned char *))(void *)(gCode + 160))(V(slot), V(first));
}
static const char *Likes(int slot) {
    return ((char *(__fastcall *)(const int *))(void *)gCode)(L(slot));
}
static const char *Dislikes(int slot) {
    return ((char *(__fastcall *)(const int *))(void *)(gCode + 64))(D(slot));
}
static void Roll(int a, int b, int c, int d) {
    gRoll[0][0] = a; gRoll[0][1] = b; gRoll[0][2] = -1;
    gRoll[1][0] = c; gRoll[1][1] = d; gRoll[1][2] = -1;
}
static void SaveSlot(int slot) { *(int *)(gState + LOOKS_GAME_STATE_SLOT) = slot; }

static void Family(const char *founder) {
    unsigned char *rec = gTreeBase + LOOKS_FAMILY_RECORD_SIZE - LOOKS_FAMILY_RECORD_BASE;
    memset(gTreeBase, 0, LOOKS_FAMILY_RECORD_SIZE * 32);
#ifdef CL_VF2
    *(int *)(gTreeBase + LOOKS_TREE_GENERATIONS_FIELD) = founder ? 1 : 0;
#else
    *(int *)gTreeBase = founder ? 1 : 0;
#endif
    if (!founder) return;
    rec[0] = 1;
    unsigned char *p = Peep(rec, 0);
    SetName(p, founder);
    p[LOOKS_PEEP_VALID] = 1;
}

static void Reopen() {                                    // the game closed and opened again
    Flush(gStore);
    gStore.bound = false;
    gStore.count = 0;
    memset(gNew, 0, sizeof gNew);
}
static const char *FileText(int slot) {
    static char text[65536];
    char path[MAX_PATH + 80];
    unsigned got = 0;
    text[0] = 0;
    if (DataPath(slot, "Custom Likes", ".dat", path, sizeof path)) ReadAll(path, text, sizeof text, &got);
    return text;
}

static int Fail(int line, const char *what) {
    printf("FAIL %d %s\nlikes(1) %s dislikes(1) %s\n%s\n", line, what, Likes(1), Dislikes(1), FileText(1));
    return 1;
}
#define CHECK(c) do { if (!(c)) return Fail(__LINE__, #c); } while (0)
#define IS(a, b) (!strcmp((a), (b)))

static unsigned Bits(const char *text, const char *word) { return strstr(text, word) ? 1u : 0u; }

// ---------------------------------------------------------------- the checks
static int TheList() {
    ClParse("\xEF\xBB\xBF# note\r\n kites = 29 \r\nkites\nold maps\ntwo,words\nhalf%\nJos\xC3\xA9\nx = 9999\ny = z\n= 4\n"
            "seventeen letters\n\xD0\x90\nsixteen letters!\nw = 0\nbad\x01\n");
    CHECK(gWordCount == 5);
    CHECK(IS(gWords[0].text, "kites") && gWords[0].effect == 29);
    CHECK(IS(gWords[1].text, "old maps") && gWords[1].effect == -1);
    CHECK(IS(gWords[2].text, "Jos\xE9") && gWords[2].effect == -1);
    CHECK(IS(gWords[3].text, "sixteen letters!") && IS(gWords[4].text, "w") && gWords[4].effect == 0);
    static char many[CL_FILE_MAX];
    int n = 0;
    for (unsigned k = 0; k < CL_LIST_MAX + 5; ++k) n += sprintf(many + n, "m%u\n", k);
    ClParse(many);
    CHECK(gWordCount == CL_LIST_MAX);
    ClParse("");
    CHECK(gWordCount == 0);
    return 0;
}

static int TheOdds() {
    // 1 cosmetic word among the game's: 1 in S + 1 of the single picks; a big list: C in S + C
    static char many[CL_FILE_MAX];
    static const unsigned kCount[2] = { 1, 500 };
    for (int t = 0; t < 2; ++t) {
        int n = 0;
        for (unsigned k = 0; k < kCount[t]; ++k) n += sprintf(many + n, "m%u\n", k);
        ClParse(many);
        const int tries = 200000;
        int own = 0;
        for (int i = 0; i < tries; ++i) {
            Roll(29, -1, -1, -1);
            Init(1, "Bob", 0, 7, 8);
            own += L(1)[0] != 29;
        }
        double want = (double)kCount[t] / (GAME_ROLL + kCount[t]), got = (double)own / tries;
        printf("odds %u: %.5f of %.5f\n", kCount[t], got, want);
        CHECK(got > want * 0.93 - 0.0005 && got < want * 1.07 + 0.0005);
    }
    // 4 picks: never one word twice, never a stand-in twice, every number one of the game's
    ClParse("a\nb\nc = 29\nd = 30\ne = 29\nf\ng\nh\ni\nj\nk\nl\nm\nn\no\np\nq\nr\ns\nt\nu\nv\nw\nx\ny\nz\n");
    for (int i = 0; i < 100000; ++i) {
        Roll(3, 29, 8, 40);
        Init(1, "Bob", 0, 7, 8);
        int all[4] = { L(1)[0], L(1)[1], D(1)[0], D(1)[1] };
        CHECK(L(1)[2] == -1 && D(1)[2] == -1);
        for (int a = 0; a < 4; ++a) {
            CHECK(all[a] >= 0 && all[a] < CL_GAME_WORDS);
            for (int b = 0; b < a; ++b) CHECK(all[a] != all[b]);
        }
        const Word *w = gNew[1].w;
        for (unsigned a = 0; a < LOOKS_WORDS && w[a].list; ++a)
            for (unsigned b = 0; b < a; ++b) CHECK(!SameName(w[a].text, w[b].text));
    }
    return 0;
}

// Rolls person `slot` until both her likes are the player's (kites has word 29's effect, old maps none).
static void Lucky(int slot, const char *name, int sex, int head, int body) {
    do {
        Roll(3, 40, 41, -1);
        Init(slot, name, sex, head, body);
    } while (gNew[slot].w[1].list != CL_LIKE || gNew[slot].w[2].list);
}

static int ThePeople() {
    static char many[8192];
    ClParse("kites = 29\nold maps\n");
    for (unsigned k = 2; k < 900; ++k) { gWords[k] = gWords[k % 2]; ++gWordCount; }          // both nearly certain
    (void)many;
    const char *own1 = "kites, old maps", *own2 = "old maps, kites";
    Family(0);
    Lucky(1, "Bob", 0, 7, 8);
    CHECK((L(1)[0] == 29) != (L(1)[1] == 29));            // the effect is the game's word's own
    CHECK(Bits(Likes(1), "kites") && Bits(Likes(1), "old maps"));       // shown before there is a family or a file
    CHECK(IS(Dislikes(1), " word41"));                    // the game's own pick stays the game's own text
    CHECK(IS(FileText(1), ""));
    Observe();
    CHECK(!gStore.count);
    Family("Ann");
    House(1, true);
    Observe();
    CHECK(gStore.count == 1 && !gNew[1].on && Flush(gStore));
    CHECK(strstr(FileText(1), "P 1 426F62 1 W 1 ") && strstr(FileText(1), " L 0 7 8\r\n"));
    CHECK(Bits(Likes(1), "kites") && Bits(Likes(1), "old maps"));
    Reopen();
    Observe();
    CHECK(gStore.count == 1 && Bits(Likes(1), "kites"));
    // the word's place: the game's space after its comma stays, whichever comes first
    CHECK(strstr(Likes(1), own1) || strstr(Likes(1), own2));

    // a new name, typed in the game or written by the patcher
    SetName(V(1) + LOOKS_VILLAGER_NAME, "Rob");
    Observe();
    CHECK(gStore.count == 1 && Bits(Likes(1), "kites"));
    gRename.on = true; gRename.slot = 1; NameOf(V(1) + LOOKS_VILLAGER_NAME, gRename.old);
    SetName(V(1) + LOOKS_VILLAGER_NAME, "Robin Smith");
    CHECK(Bits(Likes(1), "kites"));                       // between the two too
    Observe();
    CHECK(gStore.count == 1 && Bits(Likes(1), "kites") && strstr(FileText(1), "526F62696E20536D697468"));
    // another outfit
    *(int *)(V(1) + LOOKS_VILLAGER_BODY) = 9;
    Observe();
    CHECK(gStore.count == 1 && gStore.e[0].look[2] == 9 && Bits(Likes(1), "kites"));

    // Next Generation: the same person copied to another slot, then gone from the first
    memcpy(V(5), V(1), LOOKS_VILLAGER_STRIDE);
    Observe();
    CHECK(gStore.count == 2 && Bits(Likes(5), "kites"));
    Empty(1);
    Observe();
    CHECK(gStore.count == 2 && IS(Likes(1), "") && Bits(Likes(5), "kites"));

    // someone else in the slot of one who left; a Revive of that one elsewhere
    static unsigned char kept[LOOKS_VILLAGER_STRIDE];
    memcpy(kept, V(5), sizeof kept);
    gWordCount = 0;
    Roll(29, 8, -1, -1);
    Init(5, "Cy", 0, 7, 9);                               // the same look, and the words that stand for the player's
    CHECK(IS(Likes(5), " word29, word8"));
    Observe();
    CHECK(IS(Likes(5), " word29, word8"));
    Empty(5);
    Observe();
    CHECK(gStore.count == 1);                             // both slots of the one Next Generation copied: kept once
    memcpy(V(6), kept, sizeof kept);
    Observe();
    CHECK(Bits(Likes(6), "kites") && Bits(Likes(6), "old maps"));

    // a like the game takes away takes its word with it, and only it
    int at = L(6)[0] == 29 ? 0 : 1;
    L(6)[at] = -1;
    Observe();
    CHECK(IS(Likes(6), "old maps") || IS(Likes(6), " old maps"));
    L(6)[at] = 29;                                        // and the game's own word given later is the game's own
    CHECK(Bits(Likes(6), "word29") && Bits(Likes(6), "old maps"));
    L(6)[0] = L(6)[1] = -1;
    Observe();
    CHECK(gStore.count == 0);
    Empty(6);

    // an unborn baby and an adoption candidate: kept over a restart, forgotten when they never come
    ClParse("kites = 29\nold maps\n");
    for (unsigned k = 2; k < 900; ++k) { gWords[k] = gWords[k % 2]; ++gWordCount; }
    Lucky(2, "Baby", 1, 1, 1);
    Observe();
    Reopen();
    Observe();
    CHECK(gStore.count == 1 && Bits(Likes(2), "kites"));
    Empty(2);
    Observe();
    CHECK(gStore.count == 0);
    // twins and triplets: the first one's words, whether they are just picked or in the file already
    Lucky(2, "First", 1, 1, 1);
    CHECK(Twin(3, 2) == 7 && Bits(Likes(3), "kites") && Bits(Likes(3), "old maps"));
    Observe();
    CHECK(gStore.count == 2 && Twin(4, 3) == 7);
    Observe();
    Reopen();
    Observe();
    CHECK(gStore.count == 3 && Bits(Likes(2), "kites") && Bits(Likes(3), "kites") && Bits(Likes(4), "old maps"));
    Empty(2);
    Empty(3);
    Empty(4);
    Observe();
    CHECK(gStore.count == 0);
    int words = (int)gWordCount;                          // of one with none of the player's: none
    gWordCount = 0;
    Roll(29, 8, -1, -1);
    Init(2, "Plain", 1, 1, 1);
    Twin(3, 2);
    Observe();
    CHECK(gStore.count == 0 && IS(Likes(3), " word29, word8"));
    gWordCount = (unsigned)words;
    Empty(2);
    Empty(3);
    // named only later: the words wait
    Lucky(2, "", 1, 1, 1);
    Observe();
    CHECK(gNew[2].on && gStore.count == 0 && Bits(Likes(2), "kites"));
    SetName(V(2) + LOOKS_VILLAGER_NAME, "Late");
    Observe();
    CHECK(gStore.count == 1 && !gNew[2].on);

    // another save: its people never show this one's words, and this one's file is as it was
    House(2, true);
    Observe();
    SaveSlot(2);
    CHECK(Bits(Likes(2), "word29"));                      // not even before the companion looked again
    Observe();
    CHECK(Bits(Likes(2), "word29") && gStore.slot == 2 && gStore.count == 0);
    SaveSlot(1);
    Observe();
    CHECK(Bits(Likes(2), "kites") && gStore.count == 1);

    // Custom Stuff in the family tree's window and the logs ask by record
    char text[32];
    CHECK(CustomLikes_Text(V(2), 0, 29, text, sizeof text) == 1 && IS(text, "kites"));
    CHECK(CustomLikes_Text(V(2), 0, 29, text, 5) == 0 && CustomLikes_Text(V(2), 1, 29, text, sizeof text) == 0);
    CHECK(CustomLikes_Text(V(2), 0, 3, text, sizeof text) == 0 && CustomLikes_Text(0, 0, 29, text, sizeof text) == 0);

    // a list that is no villager's is left alone
    int loose[3] = { 29, 3, -1 };
    CHECK(IS(((char *(__fastcall *)(const int *))(void *)gCode)(loose), " word29, word3"));

    // a file that does not read is set aside, never written over
    Reopen();
    char path[MAX_PATH + 80];
    DataPath(1, "Custom Likes", ".dat", path, sizeof path);
    FILE *f = fopen(path, "wb");
    fputs("nonsense\r\n", f);
    fclose(f);
    Observe();
    CHECK(gStore.bound && gStore.count == 0 && Bits(Likes(2), "word29"));
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    strcpy(gFolder, argv[1]);
    gTreeBase = (unsigned char *)calloc(1, LOOKS_FAMILY_RECORD_SIZE * 33);
    gManagerBase = (unsigned char *)calloc(1, LOOKS_VILLAGER_ARRAY_OFFSET + 31 * LOOKS_VILLAGER_STRIDE);
    gState = (unsigned char *)calloc(1, 0x30000);
    gVtable[LOOKS_LDW_PATH_VSLOT / 4] = (void *)FakePath;
    *(void ***)gState = gVtable;
    gStateHolder = (unsigned char *const *)&gState;
    SaveSlot(1);
    for (int s = 0; s < (int)LOOKS_HOUSEHOLD_SLOTS; ++s) Empty(s);

    ClSites sites;
    MakeCode(sites);
    ClSites bad = sites;                                  // one byte that is not the game's: nothing is written
    bad.stock[2] ^= 1;
    static unsigned char before[4096];
    memcpy(before, gCode, sizeof before);
    if (ClInstall(bad) || memcmp(before, gCode, sizeof before) || gStock) return Fail(__LINE__, "a different game");
    if (!ClInstall(sites) || gStock != GAME_ROLL) return Fail(__LINE__, "install");
    if (TheList() || TheOdds() || ThePeople()) return 1;
    puts("custom likes: ok");
    return 0;
}
