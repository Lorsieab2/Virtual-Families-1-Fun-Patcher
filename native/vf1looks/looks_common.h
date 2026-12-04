// looks_common.h -- what vf1gender.dll (Change Sex and Gender Presentation) and vf1origlook.dll (Original Looks)
// share: the game's fixed addresses (vf1looks_sites.h), reading the family, the per-save files beside the save,
// following each person from tick to tick, and the tick itself. Each DLL includes it once (static code). The
// Virtual Families 2 patcher's runtime/native/b200looks/looks_common.h is the same code over that game's pins: keep the
// two alike.
//
// THE FILES (one per feature and save slot, inside the slot root that Copy / Move / Delete Player Slot and Back Up
// Saves already carry: patcher/vf1_copy_slot.py slot_root):
//   <save folder>\Virtual Families 1 Patcher\Save <S>\Data\<Kind>\<Kind> - Save <S>.dat
// ASCII, CRLF, deterministic, written temp-then-replace at most every 2 s while there is something new:
//   VFP ORIGINAL LOOKS 1 | VFP GENDER PRESENTATION 1
//   Game: VF1
//   Founder: <hex of generation 1 parent 1's stored name bytes>
//   P <slot -1..29> <hex name> <value> <value> [<value>]
// A missing file is empty. A file that does not read, or whose Founder is another family's, is renamed aside to
// "<name>.other-<k>.dat" (never deleted, never overwritten) and a new one is started. No family yet: nothing is
// written. At 400 entries no new one is added; nothing valid is ever dropped.
//
// THE PEOPLE. Key = (slot, stored name); the sex is not part of it (it can change). Each tick (at most every 250 ms,
// on the game's thread): an entry whose slot now holds nobody, or someone of another name, gets slot -1 (kept); a
// newcomer is matched: a living person in another slot with the same name and the same head and body who has an
// entry (Next Generation's copy) -> a copy of that entry; else ONE slot -1 entry of that name (Revive) -> that entry;
// two or more -> a new one (never a guess).
//
// THE TICK. Neither DLL hooks a game routine for it: Startup (on the game's thread, from vf1fun.dll's VF1Fun_Startup)
// sets a WH_GETMESSAGE hook on that thread only, which Windows calls each time the game takes a message from its
// queue, and a 250 ms thread timer, so a message comes even while nobody touches the mouse.
#pragma once

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include "vf1looks_sites.h"

// ================================================================ the game
// Virtual Families 1 is not relocated: every address is fixed (vf1looks_sites.h). In the tests these three are pointed
// at a fake family in memory.
static unsigned char *gTreeBase, *gManagerBase;
static unsigned char *const *gStateHolder;

// The image is the one the pins were taken from (loaded at 0x400000, the three draws' bytes as pinned): true.
static inline bool LooksPinsMatch() {
    if ((unsigned)GetModuleHandleW(0) != 0x400000u) return false;
    for (unsigned k = 0; k < LOOKS_PIN_COUNT; ++k) {
        const LooksPin &p = kLooksPins[k];
        for (unsigned i = 0; i < p.len; ++i)
            if (((const unsigned char *)p.va)[i] != p.bytes[i]) return false;
    }
    return true;
}

static bool LooksResolve() {
    if ((unsigned)GetModuleHandleW(0) != 0x400000u) return false;
    gTreeBase = (unsigned char *)LOOKS_FAMILY_TREE;
    gManagerBase = (unsigned char *)LOOKS_VILLAGER_MANAGER;
    gStateHolder = (unsigned char *const *)LOOKS_GAME_STATE_INSTANCE;
    return true;
}

static int I32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }
static unsigned char *GameState() { return gStateHolder ? *gStateHolder : 0; }

static unsigned char *Villager(int slot) {
    if (slot < 0 || slot >= (int)LOOKS_HOUSEHOLD_SLOTS || !gManagerBase) return 0;
    return gManagerBase + LOOKS_VILLAGER_ARRAY_OFFSET + (unsigned)slot * LOOKS_VILLAGER_STRIDE;
}

static inline int SlotOf(const void *villager) {
    if (!villager || !gManagerBase) return -1;
    unsigned off = (unsigned)villager - (unsigned)(gManagerBase + LOOKS_VILLAGER_ARRAY_OFFSET);
    if (off % LOOKS_VILLAGER_STRIDE || off / LOOKS_VILLAGER_STRIDE >= LOOKS_HOUSEHOLD_SLOTS) return -1;
    return (int)(off / LOOKS_VILLAGER_STRIDE);
}

// In the house and alive (vf1fun VillagerPresent: the present byte, health above 0).
static bool Active(const unsigned char *v) {
    return v && v[LOOKS_VILLAGER_PRESENT] != 0 && I32(v, LOOKS_VILLAGER_HEALTH) > 0;
}

static int CurrentSlot() {
    unsigned char *gs = GameState();
    if (!gs) return 0;
    int s = I32(gs, LOOKS_GAME_STATE_SLOT);
    return s >= 1 && s <= 5 ? s : 0;
}

static int Generations() {
    if (!gTreeBase) return 0;
    int g = I32(gTreeBase, 0);
    return g < 0 || g > (int)LOOKS_TREE_GENERATIONS ? 0 : g;
}

static unsigned char *Record(int gen) {
    if (gen <= 0 || gen > (int)LOOKS_TREE_GENERATIONS || !gTreeBase) return 0;
    unsigned char *rec = gTreeBase + (unsigned)gen * LOOKS_FAMILY_RECORD_SIZE - LOOKS_FAMILY_RECORD_BASE;
    return rec[0] ? rec : 0;
}

static int RecordChildren(const unsigned char *rec) {
    int n = I32(rec, LOOKS_RECORD_CHILD_COUNT);
    return n < 0 ? 0 : n > (int)LOOKS_TREE_CHILDREN ? (int)LOOKS_TREE_CHILDREN : n;
}

static unsigned char *Peep(unsigned char *rec, int which) {    // 0 parent 1, 1 parent 2, 2.. children
    if (which == 0) return rec + LOOKS_RECORD_PARENT1;
    if (which == 1) return rec + LOOKS_RECORD_PARENT2;
    return rec + LOOKS_RECORD_CHILDREN + (unsigned)(which - 2) * LOOKS_PEEP_RECORD_SIZE;
}

// A stored name: at most 25 bytes, up to the first 0.
struct Name { unsigned char b[LOOKS_VILLAGER_NAME_LEN]; unsigned n; };

static void NameOf(const unsigned char *field, Name &out) {
    out.n = 0;
    while (out.n < LOOKS_VILLAGER_NAME_LEN && field[out.n]) { out.b[out.n] = field[out.n]; ++out.n; }
}

static bool SameName(const Name &a, const Name &b) {
    if (a.n != b.n) return false;
    for (unsigned i = 0; i < a.n; ++i) if (a.b[i] != b.b[i]) return false;
    return true;
}

static bool NameIs(const unsigned char *field, const Name &n) {
    Name f;
    NameOf(field, f);
    return SameName(f, n);
}

// The current generation's own entries of this person (valid, the slot, the name), as the game's own FindPeepRecord
// finds a child's: `set` is called for each (peep sex, head and body follow the person as Change Appearance's
// SyncTreeLook does in Virtual Families 1). Earlier generations and the parent names on children's records stay.
template <typename F> static void ForOwnPeeps(int slot, const Name &name, F set) {
    unsigned char *rec = Record(Generations());
    if (!rec) return;
    int n = 2 + RecordChildren(rec);
    for (int k = 0; k < n; ++k) {
        unsigned char *peep = Peep(rec, k);
        if (peep[LOOKS_PEEP_VALID] && I32(peep, LOOKS_PEEP_SLOT) == slot && NameIs(peep, name)) set(peep);
    }
}

// ================================================================ text and files
struct Text {
    char *p; unsigned n, cap;
    void Init(char *buf, unsigned c) { p = buf; n = 0; cap = c; if (c) p[0] = 0; }
    Text &C(char c) { if (n + 1 < cap) { p[n++] = c; p[n] = 0; } return *this; }
    Text &S(const char *s) { while (s && *s) C(*s++); return *this; }
    Text &I(int v) {
        if (v < 0) { C('-'); v = -v; }
        char d[12]; int k = 0;
        do { d[k++] = (char)('0' + v % 10); v /= 10; } while (v);
        while (k) C(d[--k]);
        return *this;
    }
    Text &Hex(const unsigned char *b, unsigned len) {
        static const char kHex[] = "0123456789ABCDEF";
        for (unsigned i = 0; i < len; ++i) C(kHex[b[i] >> 4]).C(kHex[b[i] & 15]);
        return *this;
    }
    Text &Bytes(const unsigned char *b, unsigned len) { for (unsigned i = 0; i < len; ++i) C((char)b[i]); return *this; }
    bool Full() const { return n + 1 >= cap; }
};

static unsigned Length(const char *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }

// <save folder>\ (from the game's own save path, MakeGameStatePath, theGameState vtable +0Ch), as Family History.
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);
static bool SaveFolder(char *out, unsigned cap) {
    unsigned char *state = GameState();
    if (!state) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[LOOKS_LDW_PATH_VSLOT / 4])(state, 1);
    unsigned n = Length(save);
    if (!save || n == 0 || n + 1 >= MAX_PATH) return false;
    unsigned cut = n;
    while (cut > 0 && save[cut - 1] != '\\' && save[cut - 1] != '/') --cut;
    if (cut == 0 || cut + 1 >= cap) return false;
    for (unsigned i = 0; i < cut; ++i) out[i] = save[i];
    out[cut] = 0;
    return true;
}

// <save folder>\Virtual Families 1 Patcher\Save <S>\Data\<kind>\<kind> - Save <S><ext>
static bool DataPath(int slot, const char *kind, const char *ext, char *out, unsigned cap) {
    char folder[MAX_PATH];
    if (slot < 1 || slot > 5 || !SaveFolder(folder, sizeof(folder))) return false;
    Text t;
    t.Init(out, cap);
    t.S(folder).S("Virtual Families 1 Patcher\\Save ").I(slot).S("\\Data\\").S(kind).S("\\").S(kind).S(" - Save ")
     .I(slot).S(ext);
    return !t.Full() && t.n + 24 < cap;
}

static void MakeParents(const char *path) {
    char p[MAX_PATH + 64];
    unsigned n = Length(path);
    if (n >= sizeof(p)) return;
    for (unsigned i = 0; i <= n; ++i) p[i] = path[i];
    for (unsigned i = 3; i < n; ++i) {
        if (p[i] == '\\') { p[i] = 0; CreateDirectoryA(p, 0); p[i] = '\\'; }
    }
}

static bool Exists(const char *path) { return GetFileAttributesA(path) != INVALID_FILE_ATTRIBUTES; }

// The whole file into `buf` (0-terminated); false when it is missing or cannot be read.
static bool ReadAll(const char *path, char *buf, unsigned cap, unsigned *got) {
    *got = 0;
    HANDLE h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD n = 0;
    BOOL ok = ReadFile(h, buf, cap - 1, &n, 0);
    DWORD more = 0;
    char probe;
    BOOL tail = ok && n == cap - 1 && ReadFile(h, &probe, 1, &more, 0) && more;   // too long for the buffer
    CloseHandle(h);
    if (!ok || tail) return false;
    buf[n] = 0;
    *got = n;
    return true;
}

// Written to "<path>.tmp" first, then moved over `path` (never half a file).
static bool WriteReplace(const char *path, const char *text, unsigned len) {
    char temp[MAX_PATH + 80];
    Text t;
    t.Init(temp, sizeof(temp));
    t.S(path).S(".tmp");
    if (t.Full()) return false;
    MakeParents(path);
    HANDLE h = CreateFileA(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    BOOL ok = WriteFile(h, text, len, &written, 0) && written == len && FlushFileBuffers(h);
    CloseHandle(h);
    if (!ok || !MoveFileExA(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileA(temp);
        return false;
    }
    return true;
}

static inline bool Append(const char *path, const char *text, unsigned len) {
    MakeParents(path);
    HANDLE h = CreateFileA(path, FILE_APPEND_DATA, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    BOOL ok = WriteFile(h, text, len, &written, 0) && written == len;
    CloseHandle(h);
    return ok != FALSE;
}

// "<name>.dat" -> "<name>.other-<k>.dat", the first k (1..999) not taken. Never deletes or overwrites.
static bool RenameAside(const char *path) {
    unsigned n = Length(path);
    if (n < 5) return false;
    for (int k = 1; k < 1000; ++k) {
        char aside[MAX_PATH + 80];
        Text t;
        t.Init(aside, sizeof(aside));
        for (unsigned i = 0; i + 4 < n; ++i) t.C(path[i]);
        t.S(".other-").I(k).S(".dat");
        if (t.Full()) return false;
        if (Exists(aside)) continue;
        return MoveFileExA(path, aside, MOVEFILE_WRITE_THROUGH) != FALSE;
    }
    return false;
}

// ================================================================ the store
static const unsigned kMaxEntries = 400;

struct Entry {
    int slot;              // -1..29
    Name name;
    int v[3];              // Original Looks: sex, head, body (the original). Gender Presentation: on, birth sex.
    // not saved: what this session last saw of them (Original Looks), whether it saw them yet
    int last[3];
    bool seen;
};

struct Store {
    const char *kind;      // "Original Looks" / "Gender Presentation"
    const char *magic;     // "VFP ORIGINAL LOOKS 1" / "VFP GENDER PRESENTATION 1"
    unsigned values;       // 3 / 2
    Entry e[kMaxEntries];
    unsigned count;
    int slot;              // the save slot it is bound to, 0 none
    Name founder;
    bool bound, dirty, failed;
    DWORD lastWrite;
};

static bool HexByte(const char *s, unsigned char *out) {
    unsigned v = 0;
    for (int i = 0; i < 2; ++i) {
        char c = s[i];
        v <<= 4;
        if (c >= '0' && c <= '9') v |= (unsigned)(c - '0');
        else if (c >= 'A' && c <= 'F') v |= (unsigned)(c - 'A' + 10);
        else return false;
    }
    *out = (unsigned char)v;
    return true;
}

// "<hex>" (an even number of upper-case hex digits, at most 25 bytes) up to the next space or line end.
static const char *ParseHex(const char *s, Name &out) {
    out.n = 0;
    while (*s && *s != ' ' && *s != '\r' && *s != '\n') {
        if (out.n >= LOOKS_VILLAGER_NAME_LEN || !HexByte(s, &out.b[out.n])) return 0;
        ++out.n;
        s += 2;
    }
    return s;
}

static const char *ParseInt(const char *s, int *out) {
    bool negative = *s == '-';
    if (negative) ++s;
    if (*s < '0' || *s > '9') return 0;
    long long v = 0;
    while (*s >= '0' && *s <= '9') { v = v * 10 + (*s - '0'); if (v > 0x7FFFFFFF) return 0; ++s; }
    *out = negative ? -(int)v : (int)v;
    return s;
}

static const char *Line(const char *s, const char *want) {
    unsigned n = Length(want);
    for (unsigned i = 0; i < n; ++i) if (s[i] != want[i]) return 0;
    s += n;
    if (s[0] != '\r' || s[1] != '\n') return 0;
    return s + 2;
}

// The file's text into the store; false when it does not read as this kind's file for `founder`.
static bool ParseStore(Store &st, const char *text, const Name &founder) {
    const char *s = Line(text, st.magic);
    if (!s) return false;
    s = Line(s, "Game: VF1");
    if (!s) return false;
    if (s[0] != 'F' || s[1] != 'o' || s[2] != 'u' || s[3] != 'n' || s[4] != 'd' || s[5] != 'e' || s[6] != 'r'
        || s[7] != ':' || s[8] != ' ')
        return false;
    Name f;
    s = ParseHex(s + 9, f);
    if (!s || s[0] != '\r' || s[1] != '\n' || !SameName(f, founder)) return false;
    s += 2;
    st.count = 0;
    while (*s) {
        if (s[0] != 'P' || s[1] != ' ' || st.count >= kMaxEntries) return false;
        Entry &e = st.e[st.count];
        s = ParseInt(s + 2, &e.slot);
        if (!s || *s++ != ' ' || e.slot < -1 || e.slot >= (int)LOOKS_HOUSEHOLD_SLOTS) return false;
        s = ParseHex(s, e.name);
        if (!s || e.name.n == 0) return false;
        for (unsigned k = 0; k < st.values; ++k) {
            if (*s++ != ' ') return false;
            s = ParseInt(s, &e.v[k]);
            if (!s) return false;
        }
        if (s[0] != '\r' || s[1] != '\n') return false;
        s += 2;
        e.seen = false;
        ++st.count;
    }
    return true;
}

static char gFileText[kMaxEntries * 96 + 512];

static unsigned RenderStore(const Store &st) {
    Text t;
    t.Init(gFileText, sizeof(gFileText));
    t.S(st.magic).S("\r\nGame: VF1\r\nFounder: ").Hex(st.founder.b, st.founder.n).S("\r\n");
    for (unsigned i = 0; i < st.count; ++i) {
        const Entry &e = st.e[i];
        t.S("P ").I(e.slot).C(' ').Hex(e.name.b, e.name.n);
        for (unsigned k = 0; k < st.values; ++k) t.C(' ').I(e.v[k]);
        t.S("\r\n");
    }
    return t.Full() ? 0 : t.n;
}

// Written now (when there is something new). False when it could not be written.
static bool Flush(Store &st) {
    if (!st.bound) return false;
    if (!st.dirty) return !st.failed;
    char path[MAX_PATH + 80];
    unsigned len = RenderStore(st);
    bool ok = len && DataPath(st.slot, st.kind, ".dat", path, sizeof(path)) && WriteReplace(path, gFileText, len);
    st.lastWrite = GetTickCount();
    st.failed = !ok;
    if (ok) st.dirty = false;
    return ok;
}

// The founder (generation 1's parent 1, by the name the record stores); false when there is no family yet.
static bool Founder(Name &out) {
    unsigned char *rec = Record(1);
    if (!rec || Generations() < 1) return false;
    unsigned char *peep = Peep(rec, 0);
    if (!peep[LOOKS_PEEP_VALID]) return false;
    NameOf(peep, out);
    return out.n != 0;
}

static char gReadText[kMaxEntries * 96 + 4096];

// Bound to the save slot and family now playing; true when bound. A change of slot or family writes what the old one
// had first; another family's file (or one that does not read) is renamed aside and a new one is started.
static bool Bind(Store &st) {
    int slot = CurrentSlot();
    Name founder;
    if (!slot || !Founder(founder)) return st.bound && st.slot == slot;   // no family yet: keep what is bound
    if (st.bound && st.slot == slot && SameName(st.founder, founder)) return true;
    if (st.bound && st.dirty) Flush(st);
    st.bound = false;
    st.count = 0;
    st.dirty = st.failed = false;
    st.slot = slot;
    st.founder = founder;
    char path[MAX_PATH + 80];
    if (!DataPath(slot, st.kind, ".dat", path, sizeof(path))) return false;
    unsigned got = 0;
    if (Exists(path)) {
        bool read = ReadAll(path, gReadText, sizeof(gReadText), &got);
        if (!read || !ParseStore(st, gReadText, founder)) {
            st.count = 0;
            if (!RenameAside(path)) return false;    // never overwritten: the store stays unbound
        }
    }
    st.bound = true;
    st.lastWrite = GetTickCount();
    return true;
}

static int FindEntry(const Store &st, int slot, const Name &name) {
    for (unsigned i = 0; i < st.count; ++i)
        if (st.e[i].slot == slot && SameName(st.e[i].name, name)) return (int)i;
    return -1;
}

// A new entry for (slot, name), values `v`; -1 at 400.
static int AddEntry(Store &st, int slot, const Name &name, const int *v) {
    if (st.count >= kMaxEntries) return -1;
    Entry &e = st.e[st.count];
    e.slot = slot;
    e.name = name;
    for (unsigned k = 0; k < 3; ++k) e.v[k] = k < st.values ? v[k] : 0;
    e.seen = false;
    st.dirty = true;
    return (int)st.count++;
}

struct Live { bool here; Name name; int sex, head, body; };

static void ReadLive(Live *live) {
    for (int s = 0; s < (int)LOOKS_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        live[s].here = Active(v);
        if (!live[s].here) continue;
        NameOf(v + LOOKS_VILLAGER_NAME, live[s].name);
        live[s].here = live[s].name.n != 0;
        live[s].sex = I32(v, LOOKS_VILLAGER_GENDER);
        live[s].head = I32(v, LOOKS_VILLAGER_HEAD);
        live[s].body = I32(v, LOOKS_VILLAGER_BODY);
    }
}

// The entries follow the people (the rules at the top). `make` (may be 0) is asked for a newcomer nobody's entry
// fits: it returns the values of a new entry, or false for none.
typedef bool (*MakeFn)(const Live &who, int *v);
static void Follow(Store &st, const Live *live, MakeFn make) {
    for (unsigned i = 0; i < st.count; ++i) {
        Entry &e = st.e[i];
        if (e.slot < 0) continue;
        if (!live[e.slot].here || !SameName(live[e.slot].name, e.name)) { e.slot = -1; e.seen = false; st.dirty = true; }
    }
    for (int s = 0; s < (int)LOOKS_HOUSEHOLD_SLOTS; ++s) {
        const Live &w = live[s];
        if (!w.here || FindEntry(st, s, w.name) >= 0) continue;
        int copy = -1;
        for (int t = 0; t < (int)LOOKS_HOUSEHOLD_SLOTS && copy < 0; ++t)
            if (t != s && live[t].here && SameName(live[t].name, w.name) && live[t].head == w.head
                && live[t].body == w.body)
                copy = FindEntry(st, t, w.name);
        if (copy >= 0) {
            int v[3] = { st.e[copy].v[0], st.e[copy].v[1], st.e[copy].v[2] };
            AddEntry(st, s, w.name, v);
            continue;
        }
        int one = -1, many = 0;
        for (unsigned i = 0; i < st.count; ++i)
            if (st.e[i].slot == -1 && SameName(st.e[i].name, w.name)) { one = (int)i; ++many; }
        if (many == 1) {
            st.e[one].slot = s;
            st.e[one].seen = false;
            st.dirty = true;
            continue;
        }
        int v[3] = { 0, 0, 0 };
        if (make && make(w, v)) AddEntry(st, s, w.name, v);
    }
}

// ================================================================ the tick
static void LooksTick();          // each DLL's own
static HHOOK gMessageHook;
static DWORD gLastTick;

static LRESULT CALLBACK LooksMessageHook(int code, WPARAM wp, LPARAM lp) {
    if (code >= 0) {
        DWORD now = GetTickCount();
        if (now - gLastTick >= 250) {
            gLastTick = now;
            LooksTick();
        }
    }
    return CallNextHookEx(gMessageHook, code, wp, lp);
}

static bool StartTick() {
    gMessageHook = SetWindowsHookExW(WH_GETMESSAGE, LooksMessageHook, 0, GetCurrentThreadId());
    if (!gMessageHook) return false;
    SetTimer(0, 0, 250, 0);
    return true;
}

// ================================================================ the other companions
// `fn(args)` through a frame that keeps esp whatever calling convention the export really has.
static int CallSafe(void *fn, int a, int b, int c, int d) {
    int result = 0;
    __asm {
        push ebx
        mov ebx, esp
        push d
        push c
        push b
        push a
        call fn
        mov esp, ebx
        pop ebx
        mov result, eax
    }
    return result;
}

static void *Export(const wchar_t *dll, const char *name) {
    HMODULE m = GetModuleHandleW(dll);
    return m ? (void *)GetProcAddress(m, name) : 0;
}
