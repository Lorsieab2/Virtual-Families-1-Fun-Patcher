// custom_likes.h -- Custom Stuff: the player's own likes and dislikes, added to the game's own.
//
// Shared, byte for byte, by the Virtual Families 1 patcher (native/shared, vf1likes.dll) and the Virtual Families 2
// patcher (runtime/native/shared, vf2likes_b200.dll). After the Virtual Villagers Fun Patcher's
// native/vvfp_custom_likes, over Virtual Families' own files and people (looks_common.h, included before this with
// LOOKS_WORDS 4).
//
// THE RULE. The game's own words stay; the player's are additions, no more and no less likely than each of the game's.
// Each can have the effect of one of the game's words, or none (purely cosmetic).
//
// HOW THE GAME KEEPS THEM. A person has 3 likes and 3 dislikes: word numbers, places in the game's comma list, -1 for
// an empty place. The game acts on a word only by asking "is number N in this list".
//
// THE STAND-IN. No save ever holds a number the game does not know. In the person's list stands one of the game's own
// words: the one whose effect the player chose, so the game's own code gives the effect; or, for a cosmetic word, one of
// CL_CARRIERS, which no code of the game asks for. Which text it is shown as is kept in this companion's own file.
// Without this companion or its file, the person has an ordinary like of the game's.
//
// GIVING ONE. Right after the game picked a new person's likes and dislikes (still as many as it rolled), each pick
// becomes one of the player's with chance C / (S + C): S the bound of the game's own roll, C the player's words. Never
// one word twice on a person, never a stand-in already in either list: such a word is drawn again. The people who were
// there before keep what they have. None of the game's random numbers is used.
//
// SHOWING IT. The game's two routines that write a list as text run as before; then each stand-in's word in their text
// is replaced. The Details and Adoption screens and the family tree's own likes texts all come from them.
//
// THE PLAYER'S LIST is the patcher's file beside this DLL, "Custom Stuff\Likes and Dislikes.txt": UTF-8, a word a line,
// then "=" and the number of the game's word whose effect it has, or nothing for none. Read once, as the game opens.
// The patcher writes only words it accepted; the same rules are checked here again (ClWordOf). They keep to the letters
// of the game's own fonts: the family tree and every log hold them.
//
// THE FILE is "Custom Likes - Save <S>.dat", kept as looks_common.h's others are, one value a person (1 once they lived
// in the house) and their words. It holds the texts themselves, so changing the list never changes a person who has a
// word. A word counts only while its stand-in is still in that list: an event that takes a like away takes the word too.
//
// WHO IS WHO. Every person, an unborn baby and an adoption candidate too, is a record of the villager table, made in its
// slot. So here a record counts once it has a name, whether or not they are in the house yet. The words of a new person
// wait by slot (gNew) until there is a family to keep them with.
//
// Before it, each game's file gives CL_LIKES and CL_DISLIKES (the lists in a villager's record), CL_GAME_WORDS (how many
// words the game's list has) and CL_CARRIERS.
#pragma once

static const int CL_LIKE = 1, CL_DISLIKE = 2;
static const unsigned CL_PLACES = 3;            // in each list
static const unsigned CL_LIST_MAX = 1000;       // the player's words, at most
static const unsigned CL_TEXT_MAX = 16;         // letters of a word, one byte each
static const unsigned CL_FILE_MAX = 131072;
static const unsigned CL_LINE = 0x400;          // the game's own buffer for a list's text

struct ClWord { char text[CL_TEXT_MAX + 1]; int effect; };
static ClWord gWords[CL_LIST_MAX];
static unsigned gWordCount;
static unsigned gStock;                         // S; 0 while not installed

static Store gStore = { "Custom Likes", "VFP CUSTOM LIKES 1", 1 };

// ================================================================ the player's list
// The word on one line (n bytes of UTF-8), its effect after "=": true when it is a word to give.
static bool ClWordOf(const char *line, int n, ClWord &out) {
    wchar_t wide[CL_TEXT_MAX * 4 + 1];
    int equals = 0;
    while (equals < n && line[equals] != '=') ++equals;
    out.effect = -1;
    if (equals < n) {
        int k = equals + 1, v = 0;
        while (k < n && line[k] == ' ') ++k;
        if (k == n) return false;
        for (; k < n; ++k) {
            if (line[k] < '0' || line[k] > '9' || v > 1000) return false;
            v = v * 10 + (line[k] - '0');
        }
        if (v >= CL_GAME_WORDS) return false;
        out.effect = v;
        n = equals;
    }
    while (n > 0 && line[n - 1] == ' ') --n;
    if (n <= 0) return false;
    int used = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, line, n, wide, CL_TEXT_MAX * 4);
    if (used <= 0 || used > (int)CL_TEXT_MAX) return false;
    for (int k = 0; k < used; ++k) {
        wchar_t c = wide[k];
        if (c < 0x20 || (c >= 0x7F && c <= 0xA0) || c > 0xFF || c == L',' || c == L'%') return false;
        if (c >= 0x80 && c < 0xC0 && k && (unsigned char)out.text[k - 1] >= 0xC0) return false;   // reads as UTF-8
        out.text[k] = (char)c;
    }
    out.text[used] = 0;
    return true;
}

static bool ClSame(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

static void ClParse(const char *line) {
    gWordCount = 0;
    if ((unsigned char)line[0] == 0xEF && (unsigned char)line[1] == 0xBB && (unsigned char)line[2] == 0xBF) line += 3;
    while (*line && gWordCount < CL_LIST_MAX) {
        const char *end = line;
        while (*end && *end != '\n') ++end;
        int n = (int)(end - line);
        while (n > 0 && (line[n - 1] == '\r' || line[n - 1] == ' ' || line[n - 1] == '\t')) --n;
        while (n > 0 && (*line == ' ' || *line == '\t')) { ++line; --n; }
        ClWord &w = gWords[gWordCount];
        if (n > 0 && *line != '#' && ClWordOf(line, n, w)) {
            bool seen = false;
            for (unsigned k = 0; k < gWordCount && !seen; ++k) seen = ClSame(gWords[k].text, w.text);
            if (!seen) ++gWordCount;
        }
        line = *end ? end + 1 : end;
    }
}

static void ClReadList(HINSTANCE self) {
    static char data[CL_FILE_MAX + 1];
    static const wchar_t kFile[] = L"Custom Stuff\\Likes and Dislikes.txt";
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(self, path, MAX_PATH), got = 0;
    gWordCount = 0;
    if (n == 0 || n >= MAX_PATH) return;
    while (n > 0 && path[n - 1] != L'\\') --n;
    if (n + sizeof(kFile) / sizeof(kFile[0]) > MAX_PATH) return;
    for (unsigned k = 0; k < sizeof(kFile) / sizeof(kFile[0]); ++k) path[n + k] = kFile[k];
    HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, 0, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    if (!ReadFile(h, data, CL_FILE_MAX, &got, 0)) got = 0;
    CloseHandle(h);
    data[got] = 0;
    ClParse(data);
}

// ================================================================ the draw (never the game's own random numbers)
static unsigned long long gSeed;

static unsigned ClRandom() {
    if (!gSeed) {
        LARGE_INTEGER counter;
        counter.QuadPart = 0;
        QueryPerformanceCounter(&counter);
        gSeed = ((unsigned long long)counter.QuadPart ^ ((unsigned long long)GetTickCount() << 32)
                 ^ ((unsigned long long)GetCurrentProcessId() << 16)) | 1u;
    }
    gSeed += 0x9E3779B97F4A7C15ull;
    unsigned long long z = gSeed;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return (unsigned)((z ^ (z >> 31)) >> 32);
}

static unsigned ClBelow(unsigned n) {            // unbiased; n >= 1
    unsigned limit = 0xFFFFFFFFu - 0xFFFFFFFFu % n, r;
    do { r = ClRandom(); } while (r >= limit);
    return r % n;
}

// ================================================================ a new person
struct ClNew {
    bool on;
    int save;                                    // the save slot playing then
    int lists[2 * CL_PLACES];
    Word w[LOOKS_WORDS];
};
static ClNew gNew[LOOKS_HOUSEHOLD_SLOTS];

static int *ClList(unsigned char *v, int list) { return (int *)(v + (list == CL_LIKE ? CL_LIKES : CL_DISLIKES)); }
static const int *ClList(const unsigned char *v, int list) {
    return (const int *)(v + (list == CL_LIKE ? CL_LIKES : CL_DISLIKES));
}
static bool ClHolds(const int *list, int word) { return list[0] == word || list[1] == word || list[2] == word; }

static bool ClListsAre(const unsigned char *v, const int *lists) {
    for (unsigned k = 0; k < CL_PLACES; ++k)
        if (ClList(v, CL_LIKE)[k] != lists[k] || ClList(v, CL_DISLIKE)[k] != lists[CL_PLACES + k]) return false;
    return true;
}

// The game's word that stands for `w`, in neither list; -1 for none.
static int ClStandIn(const ClWord &w, const int *likes, const int *dislikes) {
    if (w.effect >= 0) return ClHolds(likes, w.effect) || ClHolds(dislikes, w.effect) ? -1 : w.effect;
    static const int kCarriers[] = CL_CARRIERS;
    const unsigned count = sizeof(kCarriers) / sizeof(kCarriers[0]);
    unsigned first = ClBelow(count);
    for (unsigned k = 0; k < count; ++k) {
        int word = kCarriers[(first + k) % count];
        if (!ClHolds(likes, word) && !ClHolds(dislikes, word)) return word;
    }
    return -1;
}

// The game has just picked the likes and dislikes of the person in record `v`.
static void ClPicked(unsigned char *v) {
    int slot = SlotOf(v);
    if (slot < 0 || !gStock) return;
    ClNew &made = gNew[slot];
    made.on = true;
    made.save = CurrentSlot();
    for (unsigned k = 0; k < LOOKS_WORDS; ++k) made.w[k].list = 0;
    int *lists[2] = { ClList(v, CL_LIKE), ClList(v, CL_DISLIKE) };
    unsigned n = 0;
    for (int side = 0; side < 2 && gWordCount; ++side) {
        for (unsigned k = 0; k < CL_PLACES && n < LOOKS_WORDS; ++k) {
            int was = lists[side][k], word = -1;
            unsigned pick = 0;
            if (was == -1) continue;
            lists[side][k] = -1;                 // its own place is free
            for (int tries = 0; tries < 16 && word < 0; ++tries) {
                pick = ClBelow(gStock + gWordCount);
                if (pick < gStock) break;        // the game's own pick stays
                pick -= gStock;
                bool twice = false;
                for (unsigned j = 0; j < n; ++j) twice |= ClSame((const char *)made.w[j].text.b, gWords[pick].text);
                if (!twice) word = ClStandIn(gWords[pick], lists[0], lists[1]);
            }
            lists[side][k] = word >= 0 ? word : was;
            if (word < 0) continue;
            Word &w = made.w[n++];
            w.list = side == 0 ? CL_LIKE : CL_DISLIKE;
            w.word = word;
            w.text.n = Length(gWords[pick].text);
            for (unsigned c = 0; c <= w.text.n; ++c) w.text.b[c] = (unsigned char)gWords[pick].text[c];
        }
    }
    for (unsigned k = 0; k < CL_PLACES; ++k) {
        made.lists[k] = lists[0][k];
        made.lists[CL_PLACES + k] = lists[1][k];
    }
}

// ================================================================ keeping them
static bool ClLookIs(const Entry &e, const unsigned char *v) {
    return e.hasLook && e.look[0] == I32(v, LOOKS_VILLAGER_GENDER) && e.look[1] == I32(v, LOOKS_VILLAGER_HEAD)
           && e.look[2] == I32(v, LOOKS_VILLAGER_BODY);
}

// One of the entry's stand-ins is still in the person's lists.
static bool ClHasOne(const Entry &e, const unsigned char *v) {
    for (unsigned k = 0; k < LOOKS_WORDS; ++k)
        if (e.w[k].list && ClHolds(ClList(v, e.w[k].list), e.w[k].word)) return true;
    return false;
}

static int ClEntryAt(int slot) {
    for (unsigned i = 0; i < gStore.count; ++i) if (gStore.e[i].slot == slot) return (int)i;
    return -1;
}

static void ClRemove(unsigned i) {
    for (--gStore.count; i < gStore.count; ++i) gStore.e[i] = gStore.e[i + 1];
    gStore.dirty = true;
}

static bool ClSameWords(const Word *a, const Word *b) {
    for (unsigned k = 0; k < LOOKS_WORDS; ++k)
        if (a[k].list != b[k].list || (a[k].list && (a[k].word != b[k].word || !SameName(a[k].text, b[k].text))))
            return false;
    return true;
}

// The person has left the slot: kept for a Revive when they lived here, else (a candidate, an unborn baby) forgotten.
// Someone Next Generation copied leaves two slots: they are kept once.
static void ClLeave(unsigned i) {
    if (!gStore.e[i].v[0]) { ClRemove(i); return; }
    gStore.e[i].slot = -1;
    gStore.dirty = true;
    for (unsigned k = 0; k < gStore.count; ++k) {
        const Entry &a = gStore.e[i], &b = gStore.e[k];
        if (k == i || b.slot != -1 || !SameName(a.name, b.name) || !a.hasLook || !b.hasLook) continue;
        if (a.look[0] != b.look[0] || a.look[1] != b.look[1] || a.look[2] != b.look[2] || !ClSameWords(a.w, b.w)) continue;
        ClRemove(k);
        break;                                   // the others were made one the same way
    }
}

static void ClKeep(int slot, const Name &name, const unsigned char *v, const Word *w) {
    if (gStore.count >= kMaxEntries)             // full: the one who left longest ago makes room
        for (unsigned i = 0; i < gStore.count; ++i) if (gStore.e[i].slot == -1) { ClRemove(i); break; }
    int none[3] = { 0, 0, 0 };
    int i = AddEntry(gStore, slot, name, none);
    if (i < 0) return;
    Entry &e = gStore.e[i];
    for (unsigned k = 0; k < LOOKS_WORDS; ++k) e.w[k] = w[k];
    e.look[0] = I32(v, LOOKS_VILLAGER_GENDER);
    e.look[1] = I32(v, LOOKS_VILLAGER_HEAD);
    e.look[2] = I32(v, LOOKS_VILLAGER_BODY);
    e.hasLook = true;
}

static void Observe() {
    if (!gStock) return;
    CarryRename(gStore);
    if (!Bind(gStore)) return;
    for (int s = 0; s < (int)LOOKS_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        Name name;
        NameOf(v + LOOKS_VILLAGER_NAME, name);
        ClNew &made = gNew[s];
        bool fresh = made.on && made.save == gStore.slot && ClListsAre(v, made.lists);
        if (made.on && !fresh) made.on = false;                 // someone else is there now
        int i = ClEntryAt(s);
        if (i >= 0) {
            Entry &e = gStore.e[i];
            bool same = name.n && !fresh && (SameName(e.name, name) || (ClLookIs(e, v) && ClHasOne(e, v)));
            if (!same) { ClLeave(i); i = -1; }
            else if (!SameName(e.name, name)) { e.name = name; gStore.dirty = true; }     // renamed by another writer
        }
        if (!name.n) continue;                                  // nobody, or not named yet: gNew waits
        if (fresh) {
            if (made.w[0].list) { ClKeep(s, name, v, made.w); i = ClEntryAt(s); }
            made.on = false;
        } else if (i < 0) {
            // Next Generation's copy of someone in another slot; else a Revive: the one who left with this name and look
            int from = -1, left = -1, many = 0;
            for (unsigned k = 0; k < gStore.count; ++k) {
                const Entry &e = gStore.e[k];
                if (!SameName(e.name, name) || !ClLookIs(e, v) || !ClHasOne(e, v)) continue;
                if (e.slot >= 0) from = (int)k;
                else { left = (int)k; ++many; }
            }
            if (from >= 0) {
                Word w[LOOKS_WORDS];
                for (unsigned k = 0; k < LOOKS_WORDS; ++k) w[k] = gStore.e[from].w[k];
                ClKeep(s, name, v, w);
                i = ClEntryAt(s);
            } else if (many == 1) {
                gStore.e[left].slot = s;
                gStore.dirty = true;
                i = left;
            }
        }
        if (i < 0) continue;
        Entry &e = gStore.e[i];
        if (!e.v[0] && Active(v)) { e.v[0] = 1; gStore.dirty = true; }
        if (!ClLookIs(e, v)) {
            e.look[0] = I32(v, LOOKS_VILLAGER_GENDER);
            e.look[1] = I32(v, LOOKS_VILLAGER_HEAD);
            e.look[2] = I32(v, LOOKS_VILLAGER_BODY);
            e.hasLook = true;
            gStore.dirty = true;
        }
        unsigned n = 0;                                         // a stand-in that is gone takes its word with it
        for (unsigned k = 0; k < LOOKS_WORDS; ++k) {
            if (!e.w[k].list) continue;
            if (!ClHolds(ClList(v, e.w[k].list), e.w[k].word)) { gStore.dirty = true; continue; }
            if (n != k) e.w[n] = e.w[k];
            ++n;
        }
        for (unsigned k = n; k < LOOKS_WORDS; ++k) e.w[k].list = 0;
        if (!n) ClRemove(i);
    }
}

static void LooksTick() {
    Observe();
    if (gStore.bound && gStore.dirty && GetTickCount() - gStore.lastWrite >= 2000) Flush(gStore);
}

// ================================================================ showing them
// The words of the person in record `v` (LOOKS_WORDS of them); 0 for none known.
static const Word *ClWordsOf(const unsigned char *v) {
    int slot = SlotOf(v);
    if (slot < 0) return 0;
    if (gNew[slot].on && ClListsAre(v, gNew[slot].lists)) return gNew[slot].w;
    if (!gStore.bound || gStore.slot != CurrentSlot()) return 0;
    int i = ClEntryAt(slot);
    return i >= 0 && (NameIs(v + LOOKS_VILLAGER_NAME, gStore.e[i].name) || ClLookIs(gStore.e[i], v)) ? gStore.e[i].w : 0;
}

// The player's word that `word` in that list of the person in record `v` is shown as; 0 for the game's own.
static const Name *ClShown(const unsigned char *v, int list, int word) {
    const Word *w = word < 0 ? 0 : ClWordsOf(v);
    for (unsigned k = 0; w && k < LOOKS_WORDS; ++k)
        if (w[k].list == list && w[k].word == word && w[k].text.n && w[k].text.n <= LOOKS_VILLAGER_NAME_LEN)
            return &w[k].text;
    return 0;
}

// The text the game wrote for `list` (its words with commas between), each stand-in's word replaced. A text that is not
// what the game writes, or would not fit, is left as it is.
static void ClReplace(const unsigned char *v, int list, char *text) {
    static char out[CL_LINE];
    const int *words = ClList(v, list);
    const char *at = text;
    unsigned used = 0;
    bool any = false;
    for (unsigned k = 0; k < CL_PLACES && *at; ++k) {
        if (words[k] == -1 || words[k] >= CL_GAME_WORDS) continue;    // a number past the list is no text
        const Name *shown = ClShown(v, list, words[k]);
        unsigned n = 0, space = 0;
        while (at[n] && at[n] != ',') ++n;
        if (shown) { any = true; while (space < n && at[space] == ' ') ++space; }  // the list's space after a comma
        unsigned take = shown ? space + shown->n : n;
        if (used + take + 2 > CL_LINE) return;
        if (used) out[used++] = ',';
        for (unsigned c = 0; c < take; ++c)
            out[used++] = !shown || c < space ? at[c] : (char)shown->b[c - space];
        at += n;
        if (*at == ',') ++at;
    }
    if (!any || *at) return;
    out[used] = 0;
    for (unsigned c = 0; c <= used; ++c) text[c] = out[c];
}

typedef char *(__fastcall *ClTextFn)(const int *list);
static ClTextFn gLikesText, gDislikesText;       // the game's routines, past the two jumps written on them

static char *__fastcall ClLikesText(const int *list) {
    char *text = gLikesText(list);
    const unsigned char *v = (const unsigned char *)list - CL_LIKES;
    if (text && SlotOf(v) >= 0) ClReplace(v, CL_LIKE, text);
    return text;
}
static char *__fastcall ClDislikesText(const int *list) {
    char *text = gDislikesText(list);
    const unsigned char *v = (const unsigned char *)list - CL_DISLIKES;
    if (text && SlotOf(v) >= 0) ClReplace(v, CL_DISLIKE, text);
    return text;
}

// The dislikes' pick, the last of a new person's two.
typedef void (__fastcall *ClPickFn)(int *dislikes, void *edx, int *likes);
static ClPickFn gPick;
static void __fastcall ClPick(int *dislikes, void *edx, int *likes) {
    gPick(dislikes, edx, likes);
    unsigned char *v = (unsigned char *)dislikes - CL_DISLIKES;
    if ((unsigned char *)likes == v + CL_LIKES) ClPicked(v);
}

// A twin or triplet: the game copies the first one's lists, so theirs are the same words.
typedef int (__fastcall *ClTwinFn)(unsigned char *v, void *edx, const unsigned char *sibling);
static ClTwinFn gTwin;
static int __fastcall ClTwin(unsigned char *v, void *edx, const unsigned char *sibling) {
    int result = gTwin(v, edx, sibling), slot = SlotOf(v);
    const Word *w = sibling ? ClWordsOf(sibling) : 0;
    if (slot < 0) return result;
    ClNew &made = gNew[slot];
    made.on = true;
    made.save = CurrentSlot();
    for (unsigned k = 0; k < LOOKS_WORDS; ++k) {
        if (w) made.w[k] = w[k];
        else made.w[k].list = 0;
    }
    for (unsigned k = 0; k < CL_PLACES; ++k) {
        made.lists[k] = ClList(v, CL_LIKE)[k];
        made.lists[CL_PLACES + k] = ClList(v, CL_DISLIKE)[k];
    }
    return result;
}

// ================================================================ the four places
struct ClSites {
    unsigned likesText, dislikesText;            // the entries of the two text routines
    unsigned entry;                              // whole stock instructions there, 5 to 8 bytes
    unsigned char stock[8];
    unsigned pickCall, pickRoutine;              // E8 rel32, and the routine it calls
    unsigned twinCall, twinRoutine;              // the same: a twin made from the first one (this; the first)
    unsigned bounds[2];                          // the pushes of the two rolls' bound (6A n)
};

static void ClRel(unsigned char *at, unsigned target) { *(unsigned *)at = target - ((unsigned)at + 4); }

// All four, or none. The caller found them; the bytes are checked again as they are changed (install_sites.h).
static bool ClInstall(const ClSites &s) {
    const unsigned char *b0 = (const unsigned char *)s.bounds[0], *b1 = (const unsigned char *)s.bounds[1];
    if (gStock) return true;
    if (b0[0] != 0x6A || b1[0] != 0x6A || b0[1] != b1[1] || b0[1] < 40 || b0[1] > 127 || b0[1] > CL_GAME_WORDS + 1)
        return false;
    if (s.entry < 5 || s.entry > 8) return false;
    unsigned char *page = vvfp_code_page_alloc(64);
    if (!page) return false;
    const unsigned entries[2] = { s.likesText, s.dislikesText };
    for (unsigned k = 0; k < 2; ++k) {           // each: the stock instructions, then on into the routine
        unsigned char *p = page + 16 * k;
        for (unsigned c = 0; c < s.entry; ++c) p[c] = s.stock[c];
        p[s.entry] = 0xE9;
        ClRel(p + s.entry + 1, entries[k] + s.entry);
    }
    if (!vvfp_code_page_seal(page, 64)) return false;
    gLikesText = (ClTextFn)(void *)page;
    gDislikesText = (ClTextFn)(void *)(page + 16);
    gPick = (ClPickFn)s.pickRoutine;
    gTwin = (ClTwinFn)s.twinRoutine;
    unsigned char call[5] = { 0xE8 }, twin[5] = { 0xE8 };
    *(unsigned *)(call + 1) = s.pickRoutine - (s.pickCall + 5);
    *(unsigned *)(twin + 1) = s.twinRoutine - (s.twinCall + 5);
    static vvfp_site_write w[4];
    vvfp_site_branch(&w[0], s.likesText, (int)s.entry, s.stock, 0xE9, (const void *)ClLikesText);
    vvfp_site_branch(&w[1], s.dislikesText, (int)s.entry, s.stock, 0xE9, (const void *)ClDislikesText);
    vvfp_site_branch(&w[2], s.pickCall, 5, call, 0xE8, (const void *)ClPick);
    vvfp_site_branch(&w[3], s.twinCall, 5, twin, 0xE8, (const void *)ClTwin);
    if (!vvfp_install_sites(w, 4)) {
        VirtualFree(page, 0, MEM_RELEASE);
        return false;
    }
    gStock = b0[1];
    return true;
}

// The player's word a person's `word` is shown as, into out[room]: 1, or 0 for the game's own. dislike: 0 a like.
extern "C" __declspec(dllexport) int __cdecl CustomLikes_Text(const void *villager, int dislike, int word, char *out,
                                                              unsigned room) {
    if (!gStock || !villager || !out) return 0;
    const Name *shown = ClShown((const unsigned char *)villager, dislike ? CL_DISLIKE : CL_LIKE, word);
    if (!shown || shown->n >= room) return 0;
    for (unsigned c = 0; c < shown->n; ++c) out[c] = (char)shown->b[c];
    out[shown->n] = 0;
    return 1;
}
