// vf1logs.dll -- the "Family History" log, the Virtual Families 1 Fun Patcher's companion for one feature.
// One feature, one DLL.
//
// Virtual Families 1 keeps no history (docs/vf1-save-format.md section 3: no marriage, birth or death date,
// no earlier spouse, no twins), and its Family Tree forgets a spouse who leaves or dies before any child.
// So this DLL writes every family event down as it happens, one line each, from the game's own memory, with the
// game's own words where it has them (the string table in the executable: "Male", "Female", "Nursing", the
// causes of death, "{name} is going to college!", "New Generation", every e-mail subject and pop-up title), in
// the same wording as the Virtual Families 2 patcher's Family History. Per save slot, beside the save:
//
//   <save folder>\Virtual Families 1 Patcher\Save <N>\Logs\Family History\Family History <k>.txt
//
// Every file opens with "Family: <family name> (Save <N>)"; every line is "[YYYY-MM-DD HH:MM:SS] <event>", the
// conceptions, births, deaths and events numbered ("Birth 3: ..."). Nothing is ever rewritten; after 2000 lines
// the next line opens the next numbered file. A new family (the game's new-family adoption) and Start Over wipe
// that slot's folder, Backups and pictures excepted (WipeSlot); an existing family whose log has no lines yet gets
// what its save's Family Tree holds, marked "[backfilled, no date]". The line formats are listed in
// docs/FAMILY_HISTORY.md and read by patcher/vf1_family_history.py.
//
// vf1fun.dll loads this DLL (while the FamilyHistory setting is on) at the end of its own start-up, after
// vf1kids.dll, and calls VF1Logs_Startup() once. Installing is: setting -> verify every pin (vf1logs_sites.h,
// proved by tools/vf1_logs_sites.py) -> plan -> apply, all or nothing. A function entry another companion
// already hooked (vf1kids.dll) is chained, never overwritten blindly. VF1 has no ASLR.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stddef.h>
#include <intrin.h>

#include "vf1logs_sites.h"
#include "../common/long_path.h"   // every file call on a save's path, past MAX_PATH too (a deep save folder)
#include "../common/save_route.h"  // where a file of the slot is: its longer place or its short name
#include "../shared/baby_alike.h"
#include "../vf1stats/family_stats_live.h"   // what this DLL hands the statistics companion, vf1stats.dll, at a save
#include "../vf1text/text_rule.inc"   // the per-sequence read rule: a name is written to the log as UTF-8
#pragma warning(disable: 4505)        // text_rule.inc: only Utf8At, SingleCp and Utf8Put are used here

#pragma intrinsic(_ReturnAddress)

struct LogsStatus {
    unsigned magic;
    unsigned version;
    unsigned requested;
    unsigned resolved;
    unsigned installed;
    unsigned writes;
    unsigned records;     // Family History records written this session
    unsigned lastLoad;    // 0 none, 1 log found or created, 2 backfilled
    unsigned wipes;       // slot folders wiped (Start Over, new family)
};
extern "C" __declspec(dllexport) volatile LogsStatus VF1Logs_Status = { 0x474C3156u, 2u, 0, 0, 0, 0, 0, 0, 0 };

static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];

// Every path buffer of a save's files: room for the slot folder below a save folder up to MAX_PATH and the deepest
// name in it (SlotRoot keeps 120 more). A path past MAX_PATH (a deep save folder) is read, written, appended to and
// wiped by its long form (../common/long_path.h); a path that does not fit is refused, never cut.
static const unsigned kLogsPathCap = MAX_PATH + 192;

// vf1logs.log beside the DLL: what this launch left out (as vf1kids.log, vf1revive.log and vf1skin.log); written
// only when something was left out.
static bool LogStarted;
static void Log(const char *line) {
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 16 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *name = L"vf1logs.log";
    for (unsigned i = 0; name[i]; ++i) path[n++] = name[i];
    path[n] = 0;
    HANDLE h = CreateFileW(path, LogStarted ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           LogStarted ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    LogStarted = true;
    unsigned len = 0;
    while (line[len]) ++len;
    DWORD written = 0;
    WriteFile(h, line, len, &written, 0);
    WriteFile(h, "\r\n", 2, &written, 0);
    CloseHandle(h);
}

// ================================================================ small helpers (no C runtime)
static void Copy(void *dst, const void *src, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    const volatile unsigned char *s = (const volatile unsigned char *)src;
    for (unsigned i = 0; i < n; ++i) d[i] = s[i];
}

static void Zero(void *dst, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    for (unsigned i = 0; i < n; ++i) d[i] = 0;
}

static unsigned Length(const char *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }

static bool SameText(const char *a, const char *b, unsigned max) {
    for (unsigned i = 0; i < max; ++i) {
        if (a[i] != b[i]) return false;
        if (!a[i]) return true;
    }
    return true;
}

static bool StartsWith(const char *s, const char *prefix) {
    for (unsigned i = 0; prefix[i]; ++i) if (s[i] != prefix[i]) return false;
    return true;
}

// The whole name a stored name stands for (One character limit for every name box: the short form in the save, the
// whole name in the save's Names file), from vf1text.dll or vf1font.dll when one is loaded; else the name itself.
typedef const char *(__cdecl *FullNameFn)(const char *);
static const char *WholeName(const char *stored) {
    static FullNameFn fn;
    static bool looked;
    if (!looked) {
        HMODULE m = GetModuleHandleW(L"vf1text.dll");
        if (!m) m = GetModuleHandleW(L"vf1font.dll");
        // vf1fun.dll loads the text companion before theGame::Init; until then, look again next time
        if (m) { fn = (FullNameFn)GetProcAddress(m, "VF1Text_FullName"); looked = true; }
    }
    const char *r = fn ? fn(stored) : stored;
    return r ? r : stored;
}

// A text being built in a fixed buffer; anything past the end is dropped, never overrun.
struct Text {
    char *buf;
    unsigned cap;
    unsigned n;
    void Init(char *b, unsigned c) { buf = b; cap = c; n = 0; buf[0] = 0; }
    Text &S(const char *s) {
        while (s && *s && n + 1 < cap) buf[n++] = *s++;
        buf[n] = 0;
        return *this;
    }
    Text &Name(const char *s, unsigned max) {   // a game text field: at most `max` bytes, tabs and line ends dropped
        // A name longer than its field is kept in the save as its short form; the whole name (the save's Names
        // file, vf1text.dll / vf1font.dll) is written instead.
        if (s) {
            char field[64];
            unsigned k = 0;
            while (k < max && k + 1 < sizeof field && s[k]) { field[k] = s[k]; ++k; }
            field[k] = 0;
            const char *whole = WholeName(field);
            if (whole != field) { s = whole; max = 0xFFFFu; }
        }
        return Utf8(s, max);
    }
    // Game text in the log's UTF-8: read with the stored form's per-sequence rule (text_rule.inc: a valid UTF-8
    // sequence stays, any other byte is its Windows-1252 character), at most `max` bytes, tabs and line ends dropped.
    Text &Utf8(const char *s, unsigned max) {
        const unsigned char *u = (const unsigned char *)s;
        unsigned len = 0;
        while (u && len < max && u[len]) ++len;
        for (unsigned i = 0; i < len;) {
            unsigned cp;
            int k = Utf8At(u + i, (int)(len - i), &cp);
            if (!k) { cp = SingleCp(u[i]); k = 1; }
            i += (unsigned)k;
            if (cp == '\t' || cp == '\r' || cp == '\n') continue;
            unsigned char seq[4];
            int m = Utf8Put(cp, seq);
            if (n + (unsigned)m >= cap) break;
            for (int j = 0; j < m; ++j) buf[n++] = (char)seq[j];
        }
        buf[n] = 0;
        return *this;
    }
    Text &U(unsigned v) {
        char d[12];
        unsigned k = 0;
        do { d[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
        while (k && n + 1 < cap) buf[n++] = d[--k];
        buf[n] = 0;
        return *this;
    }
    Text &I(int v) {
        if (v < 0) { S("-"); return U(0u - (unsigned)v); }
        return U((unsigned)v);
    }
    Text &Two(unsigned v) { if (v < 10) S("0"); return U(v); }
    Text &NL() { return S("\r\n"); }
    // A wide text (the Fun Patcher's own words, vf1fun.dll), in UTF-8, up to its end or a line end; tabs dropped.
    // Returns where it stopped (the line end, or the text's end).
    const wchar_t *W(const wchar_t *s) {
        while (s && *s && *s != L'\n' && *s != L'\r') {
            const wchar_t *e = s;
            while (*e && *e != L'\n' && *e != L'\r' && *e != L'\t' && e - s < 256) ++e;
            if (e > s) {
                char seq[256 * 3 + 4];
                int m = WideCharToMultiByte(CP_UTF8, 0, s, (int)(e - s), seq, (int)sizeof(seq), 0, 0);
                for (int j = 0; j < m && n + 1 < cap; ++j) buf[n++] = seq[j];
                buf[n] = 0;
            }
            s = e;
            if (*s == L'\t') ++s;
        }
        return s;
    }
    // Each line of a wide text ("a\nb"), as "<indent><line>" lines; empty lines are left out.
    Text &Lines(const char *indent, const wchar_t *s) {
        while (s && *s) {
            while (*s == L'\n' || *s == L'\r') ++s;
            if (!*s) break;
            S(indent);
            s = W(s);
            NL();
        }
        return *this;
    }
};

// ================================================================ the game
typedef bool (__thiscall *ImpregnateFn)(void *villager, int one, const char *father, int head, int body, int flag);
typedef void (__thiscall *ThisVoidFn)(void *self);
typedef void *(__thiscall *ThisPtrFn)(void *self);
typedef int (__thiscall *DatingMailFn)(void *scene, int which, int param);
typedef int (__cdecl *LetterMailFn)(void *scene);
typedef void (__thiscall *ReportDeathFn)(void *tree, void *villager);
typedef bool (__thiscall *UpdateParentsFn)(void *tree, void *a, void *b);
typedef bool (__thiscall *StartNextGenerationFn)(void *tree, void *villager, int peep);
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef void (__thiscall *DoModalFn)(void *dialog, void *parent, int updateParent);
typedef bool (__thiscall *ThisBoolFn)(void *self);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);
typedef const char *(__thiscall *GetStringFn)(void *strings, int id);
typedef void *(__cdecl *SingletonFn)();

static ImpregnateFn NextImpregnate;
static ThisVoidFn NextPhysiology;
static DatingMailFn NextDatingMail;
static LetterMailFn NextLetterMail;
static ThisVoidFn OrigSetLeftHome;
static ReportDeathFn NextReportDeathEnd, NextReportDeathBody;
static ThisVoidFn NextRestart;
static DoModalFn NextDoModal;
static UpdateParentsFn OrigUpdateParents;
static StartNextGenerationFn OrigStartNextGeneration;
static GameStateSlotFn NextLoad, NextSave;

static unsigned char *Tree() { return (unsigned char *)LOGS_FAMILY_TREE; }
static unsigned char *Manager() { return (unsigned char *)LOGS_VILLAGER_MANAGER; }
static unsigned char *GameState() { return *(unsigned char **)LOGS_GAME_STATE_INSTANCE; }
static int I32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }

static unsigned char *Villager(int slot) {
    if (slot < 0 || slot >= (int)LOGS_HOUSEHOLD_SLOTS) return 0;
    return Manager() + LOGS_VILLAGER_ARRAY_OFFSET + (unsigned)slot * LOGS_VILLAGER_STRIDE;
}

static int SlotOf(const void *villager) {
    if (!villager) return -1;
    unsigned off = (unsigned)villager - (unsigned)(Manager() + LOGS_VILLAGER_ARRAY_OFFSET);
    if (off % LOGS_VILLAGER_STRIDE || off / LOGS_VILLAGER_STRIDE >= LOGS_HOUSEHOLD_SLOTS) return -1;
    return (int)(off / LOGS_VILLAGER_STRIDE);
}

static int Generations() {
    int g = I32(Tree(), 0);
    return g < 0 || g > (int)LOGS_TREE_GENERATIONS ? 0 : g;
}

static unsigned char *Record(int gen) {
    if (gen <= 0 || gen > (int)LOGS_TREE_GENERATIONS) return 0;
    unsigned char *rec = Tree() + (unsigned)gen * LOGS_FAMILY_RECORD_SIZE - LOGS_FAMILY_RECORD_BASE;
    return rec[0] ? rec : 0;
}

static int RecordChildren(const unsigned char *rec) {
    int n = I32(rec, LOGS_RECORD_CHILD_COUNT);
    return n < 0 ? 0 : n > (int)LOGS_TREE_CHILDREN ? (int)LOGS_TREE_CHILDREN : n;
}

static unsigned char *Peep(unsigned char *rec, int which) {    // 0 parent 1, 1 parent 2, 2.. children
    if (which == 0) return rec + LOGS_RECORD_PARENT1;
    if (which == 1) return rec + LOGS_RECORD_PARENT2;
    return rec + LOGS_RECORD_CHILDREN + (unsigned)(which - 2) * LOGS_PEEP_RECORD_SIZE;
}

static int CurrentSlot() {
    unsigned char *gs = GameState();
    if (!gs) return 0;
    int s = I32(gs, LOGS_GAME_STATE_SLOT);
    return s >= 1 && s <= 5 ? s : 0;
}

static const char *FamilyName() {
    unsigned char *gs = GameState();
    return gs ? (const char *)(gs + LOGS_GAME_STATE_FAMILY_NAME) : "";
}

// The Family History log is written in English whatever the game shows (the Translations setting, vf1tr.dll):
// the Family Tree Maker reads its words back. vf1tr.dll, when loaded, gives a line's English and the English of a
// title the game showed translated; without it the game's own text is English.
typedef const char *(__cdecl *TrEnglishFn)(int);
typedef const char *(__cdecl *TrEnglishOfFn)(const char *);
static FARPROC TrFunction(const char *name) {
    HMODULE tr = GetModuleHandleW(L"vf1tr.dll");
    return tr ? GetProcAddress(tr, name) : 0;
}
static const char *EnglishOf(const char *shown) {
    static TrEnglishOfFn fn;
    if (!fn) fn = (TrEnglishOfFn)TrFunction("VF1Tr_EnglishOf");
    return fn && shown ? fn(shown) : shown;
}

// The executable's own words, in English.
static const char *Word(int id) {
    static TrEnglishFn english;
    if (!english) english = (TrEnglishFn)TrFunction("VF1Tr_English");
    if (english) {
        if (const char *e = english(id)) return e;
    }
    void *strings = ((SingletonFn)LOGS_STRINGS_GET)();
    const char *s = strings ? ((GetStringFn)LOGS_STRINGS_GET_STRING)(strings, id) : 0;
    return s ? s : "";
}
static const char *SexWord(int sex) { return Word(sex == 1 ? (int)LOGS_STR_FEMALE : (int)LOGS_STR_MALE); }
static const char *CauseWord(int cause) {
    int id = (int)LOGS_STR_CAUSE_UNKNOWN + 1 + cause;      // -1 Unknown causes .. 4 Act of Nature
    if (id < (int)LOGS_STR_CAUSE_UNKNOWN || id > (int)LOGS_STR_CAUSE_LAST) id = (int)LOGS_STR_CAUSE_UNKNOWN;
    return Word(id);
}

struct Person {
    int slot;
    int sex;
    int age;
    int head;
    int body;
    char name[28];
};

static void Capture(const unsigned char *v, Person &p) {
    Zero(&p, sizeof(p));
    p.slot = SlotOf(v);
    if (!v) { p.slot = -1; return; }
    p.sex = I32(v, LOGS_VILLAGER_GENDER);
    p.age = I32(v, LOGS_VILLAGER_AGE);
    p.head = I32(v, LOGS_VILLAGER_HEAD);
    p.body = I32(v, LOGS_VILLAGER_BODY);
    Copy(p.name, v + LOGS_VILLAGER_NAME, LOGS_VILLAGER_NAME_LEN);
    p.name[LOGS_VILLAGER_NAME_LEN] = 0;
}

static unsigned Years(int units) { return units < 0 ? 0u : (unsigned)units / LOGS_UNITS_PER_YEAR; }

// Up to 28 Children (vf1kids.dll) keeps children 7..28 out of the record; its VF1Kids_IsExtraChild answers whether
// the villager in a slot is a living one of them (as vf1revive.dll asks it). False when that DLL is not loaded.
typedef int (__cdecl *KidsExtraFn)(int slot, int gender, const char *name);
static bool ExtraChild(const Person &p) {
    HMODULE kids = GetModuleHandleW(L"vf1kids.dll");
    KidsExtraFn extra = kids ? (KidsExtraFn)GetProcAddress(kids, "VF1Kids_IsExtraChild") : 0;
    return extra && extra(p.slot, p.sex, p.name) != 0;
}

enum { ROLE_GRANDPARENT = -2 };

// Where the villager stands in the Family Tree: 0 parent 1, 1 parent 2, 2.. a child (children 7..28 from Up to 28
// Children), ROLE_GRANDPARENT a parent of the generation before, -1 none of these (as the Virtual Families 2
// patcher's Family History, its #531). A record's slot is checked with the name, as the game's own records go stale.
static int TreeRole(const Person &p) {
    unsigned char *rec = Record(Generations());
    if (!rec || p.slot < 0) return -1;
    int n = 2 + RecordChildren(rec);
    for (int k = 0; k < n; ++k) {
        unsigned char *peep = Peep(rec, k);
        if (peep[LOGS_PEEP_VALID] && I32(peep, LOGS_PEEP_SLOT) == p.slot && SameText((const char *)peep, p.name, 25))
            return k;
    }
    if (ExtraChild(p)) return 2 + (int)LOGS_TREE_CHILDREN;
    if (unsigned char *before = Record(Generations() - 1)) {
        for (int k = 0; k < 2; ++k) {
            unsigned char *peep = Peep(before, k);
            if (peep[LOGS_PEEP_VALID] && I32(peep, LOGS_PEEP_SLOT) == p.slot && SameText((const char *)peep, p.name, 25))
                return ROLE_GRANDPARENT;
        }
    }
    return -1;
}

static const char *RoleText(int role) {
    return role == 0 ? "Parent" : role == 1 ? "Parent (married in)" : role >= 2 ? "Child" :
           role == ROLE_GRANDPARENT ? "Grandparent" : "(not in the Family Tree)";
}

// ---- the Virtual Villagers patcher's record lines ("  Label: value"), a family member as it writes a villager:
// the name, then (one step further in) the age, sex, head and body.
static void Field(Text &t, const char *indent, const char *label, const char *value) {
    t.S(indent).S(label).S(": ").S(value).NL();
}

static void Member(Text &t, const char *indent, const char *label, const Person &p, const char *ageLabel) {
    char deeper[12];
    Text d;
    d.Init(deeper, sizeof(deeper));
    d.S(indent).S("  ");
    t.S(indent).S(label).S(": ").Name(p.name, LOGS_VILLAGER_NAME_LEN).NL();
    if (ageLabel) t.S(deeper).S(ageLabel).S(": ").U(Years(p.age)).NL();
    t.S(deeper).S("Sex: ").S(SexWord(p.sex)).NL();
    t.S(deeper).S("Head: ").I(p.head).NL();
    t.S(deeper).S("Body: ").I(p.body).NL();
}

// A family member at the top of a record: "  Name: ..", "  <age label>: ..", "  Sex: ..", "  Head: ..", "  Body: ..".
static void Self(Text &t, const Person &p, const char *ageLabel) {
    t.S("  Name: ").Name(p.name, LOGS_VILLAGER_NAME_LEN).NL();
    t.S("  ").S(ageLabel).S(": ").U(Years(p.age)).NL();
    t.S("  Sex: ").S(SexWord(p.sex)).NL();
    t.S("  Head: ").I(p.head).NL();
    t.S("  Body: ").I(p.body).NL();
}

static void Generation(Text &t, int g) { t.S("  Generation: ").I(g).NL(); }

// A file operation on a save's file that failed, in vf1logs.log with the Windows error it failed with (captured
// right after the failing call): nothing fails silently.
static void LogFailed(const char *what, const char *path, DWORD error) {
    static char line[kLogsPathCap + 128];
    Text t;
    t.Init(line, sizeof(line));
    t.S(what).S(": ").S(path).S(" (Windows error ").U((unsigned)error).S(")");
    Log(line);
}

// A write that wrote fewer bytes than asked: no Windows error (never a stale one), the bytes instead.
static void LogShortWrite(const char *what, const char *path, unsigned put, unsigned want) {
    static char line[kLogsPathCap + 128];
    Text t;
    t.Init(line, sizeof(line));
    t.S(what).S(": ").S(path).S(" (short write, ").U(put).S(" of ").U(want).S(" bytes)");
    Log(line);
}

// Not there (a file or a folder not made yet): not a failure.
static bool Absent(DWORD error) { return error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND; }

// ================================================================ the Family History files
static char ReadBuffer[0x100000];
// A record's lines, and the whole record with its heading and a new file's header (one more name). A whole name is up to
// 3 * 1200 bytes in UTF-8 (kNameBytes, below) and a remarriage's record writes five.
static char Body[0x10000];
static char Line[sizeof(Body) + 0x2000];

static const unsigned kRecordsPerFile = 2000;
static const unsigned kMaxFiles = 4096;

static bool ReadWhole(const char *path, unsigned *got) {
    *got = 0;
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING,
                                   FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD error = GetLastError();
        if (!Absent(error)) LogFailed("A Family History file could not be read", path, error);
        return false;
    }
    DWORD n = 0;
    BOOL ok = ReadFile(h, ReadBuffer, sizeof(ReadBuffer) - 1, &n, 0);
    DWORD error = ok ? 0u : GetLastError();
    CloseHandle(h);
    if (!ok) {
        LogFailed("A Family History file could not be read", path, error);
        return false;
    }
    ReadBuffer[n] = 0;
    *got = n;
    return true;
}

static bool Exists(const char *path) { return vf2_long_GetFileAttributes(path) != INVALID_FILE_ATTRIBUTES; }

// Every folder from the save folder's drive down to `path`'s own folder.
static void MakeParents(const char *path) {
    char p[kLogsPathCap];
    unsigned n = Length(path);
    if (n >= sizeof(p)) return;
    Copy(p, path, n + 1);
    for (unsigned i = 3; i < n; ++i) {
        if (p[i] == '\\') {
            p[i] = 0;
            vf2_long_CreateDirectory(p, 0);   // an existing one is fine
            p[i] = '\\';
        }
    }
}

static bool AppendText(const char *path, const char *text, unsigned len) {
    MakeParents(path);
    HANDLE h = vf2_long_CreateFile(path, FILE_APPEND_DATA, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        LogFailed("A Family History record could not be written to", path, GetLastError());
        return false;
    }
    DWORD written = 0;
    BOOL ok = WriteFile(h, text, len, &written, 0);
    DWORD error = ok ? 0u : GetLastError();
    CloseHandle(h);
    if (error) LogFailed("A Family History record could not be written whole to", path, error);
    else if (written != len) LogShortWrite("A Family History record could not be written whole to", path, written, len);
    return ok && written == len;
}

// ---- what the slot's log holds, kept between records, so a record costs its append and not a read of every file:
// each kind's highest number (NextNumber), the newest file's number and its records (NewestFile), worked out by one
// read of the files (HistoryScan) and moved on by each record Write appends (HistoryTrack). Trusted only while every
// file of the log is as this DLL last saw it (HistoryFresh: the same save folder and slot, each file's size and
// last-write time, no newer file); anything else that writes or wipes the folder, and a load, forgets it, and the
// files are read again.
struct FileStamp { DWORD attributes, sizeHigh, sizeLow; FILETIME written; };
struct KindHigh { unsigned len, high; char name[48]; };
static const unsigned kMaxKinds = 128;
static struct {
    bool ready;                      // the values below are what the files hold, while HistoryFresh says so
    char first[kLogsPathCap];       // the slot's "Family History 1.txt" (its save folder and slot)
    unsigned newest, records;        // NewestFile's two
    unsigned size;                   // the newest file's size
    char last;                       // its last byte ('\n' when it is empty)
    bool overflow;                   // kinds[] was full: a kind not there is read from the files
    unsigned kindCount;
    KindHigh kinds[kMaxKinds];
    FileStamp stamps[kMaxFiles + 1];
} Known;

static void HistoryForget() { Known.ready = false; }

// Text appended to the log by anything but Write (the first file's header, a kept Start Over record).
static bool Append(const char *path, const char *text, unsigned len) {
    HistoryForget();
    return AppendText(path, text, len);
}

// <save folder>\ (from the game's own save path, MakeGameStatePath, theGameState vtable +0Ch).
static bool SaveFolder(char *out, unsigned cap) {
    unsigned char *state = GameState();
    if (!state) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[LOGS_LDW_PATH_VSLOT / 4])(state, 1);
    unsigned n = Length(save);
    if (!save || n == 0 || n + 1 >= MAX_PATH) return false;
    unsigned cut = n;
    while (cut > 0 && save[cut - 1] != '\\' && save[cut - 1] != '/') --cut;
    if (cut == 0 || cut + 1 >= cap) return false;
    Copy(out, save, cut);
    out[cut] = 0;
    return true;
}

static const char kSaves[] = "Virtual Families 1 Patcher\\Save ";

// <save folder>\Virtual Families 1 Patcher\Save <slot>
static bool SlotRoot(int slot, Text &t) {
    char folder[MAX_PATH];
    if (slot < 1 || slot > 5 || !SaveFolder(folder, sizeof(folder))) return false;
    t.S(folder).S(kSaves).U((unsigned)slot);
    return t.n + 120 < t.cap;
}

static bool HistoryFile(int slot, unsigned number, char *out, unsigned cap) {
    Text t;
    t.Init(out, cap);
    if (!SlotRoot(slot, t)) return false;
    t.S("\\Logs\\Family History\\Family History ").U(number).S(".txt");
    if (t.n + 8 >= cap) return false;
    vf1_route_place(out, cap);
    return true;
}

// "Family: <name> (Save <N>)" -- the header every file opens with (the Virtual Villagers logs'
// "Village: <name> (Save <S>)").
static void Header(Text &t, int slot) {
    const char *name = FamilyName();
    t.S("Family: ");
    if (name[0]) t.Name(name, LOGS_GAME_STATE_FAMILY_NAME_LEN - 1); else t.S("(no name)");
    t.S(" (Save ").U((unsigned)slot).S(")").NL();
}

// The records of the text: their heading lines start with "[" (the dated and backfilled ones).
static unsigned CountRecords(const char *text, unsigned len) {
    unsigned count = 0;
    for (unsigned i = 0; i < len; ++i)
        if ((i == 0 || text[i - 1] == '\n') && text[i] == '[') ++count;
    return count;
}

// The newest file's number (0 when there is none) and how many records it holds.
static unsigned NewestFile(int slot, unsigned *records) {
    char path[kLogsPathCap];
    unsigned newest = 0;
    *records = 0;
    for (unsigned k = 1; k <= kMaxFiles; ++k) {
        if (!HistoryFile(slot, k, path, sizeof(path)) || !Exists(path)) break;
        newest = k;
    }
    unsigned got = 0;
    if (newest && HistoryFile(slot, newest, path, sizeof(path)) && ReadWhole(path, &got))
        *records = CountRecords(ReadBuffer, got);
    return newest;
}

// The first file, with its header, when the slot has none.
static void CreateLog(int slot) {
    char path[kLogsPathCap];
    unsigned records = 0;
    if (NewestFile(slot, &records) || !HistoryFile(slot, 1, path, sizeof(path))) return;
    Text t;
    t.Init(Line, sizeof(Line));
    Header(t, slot);
    Append(path, Line, t.n);
}

// The highest number of a record kind ("Birth" in "[...] Birth 12") in every file of the slot's log: the next
// record of that kind gets the number after it.
static unsigned NextNumber(int slot, const char *kind) {
    char path[kLogsPathCap];
    unsigned highest = 0, m = Length(kind);
    for (unsigned k = 1; k <= kMaxFiles && HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (!ReadWhole(path, &got)) continue;
        for (unsigned i = 0; i < got; ++i) {
            if ((i && ReadBuffer[i - 1] != '\n') || ReadBuffer[i] != '[') continue;
            unsigned j = i;
            while (j < got && ReadBuffer[j] != ']' && ReadBuffer[j] != '\n') ++j;
            j += 2;
            if (j + m + 1 > got || !StartsWith(ReadBuffer + j, kind) || ReadBuffer[j + m] != ' ') continue;
            unsigned v = 0;
            for (j += m + 1; j < got && ReadBuffer[j] >= '0' && ReadBuffer[j] <= '9' && v < 100000000u; ++j)
                v = v * 10 + (unsigned)(ReadBuffer[j] - '0');
            if (v > highest && (j >= got || ReadBuffer[j] == '\r' || ReadBuffer[j] == '\n')) highest = v;
        }
    }
    return highest + 1;
}

// ---- the log in memory (Known, above)
static const unsigned kWindow = sizeof(ReadBuffer) - 1;    // the most of a file ReadWhole reads

static bool Stamp(const char *path, FileStamp *s) {
    WIN32_FILE_ATTRIBUTE_DATA d;
    if (!vf2_long_GetFileAttributesEx(path, GetFileExInfoStandard, &d)) return false;
    s->attributes = d.dwFileAttributes;
    s->sizeHigh = d.nFileSizeHigh;
    s->sizeLow = d.nFileSizeLow;
    s->written = d.ftLastWriteTime;
    return true;
}

// The same file as last seen: still a file, the same size, the same last-write time (an attribute alone, such as
// OneDrive's online-only flags, changes no text).
static bool SameStamp(const FileStamp &a, const FileStamp &b) {
    return ((a.attributes ^ b.attributes) & FILE_ATTRIBUTE_DIRECTORY) == 0 && a.sizeHigh == b.sizeHigh &&
           a.sizeLow == b.sizeLow &&
           a.written.dwLowDateTime == b.written.dwLowDateTime && a.written.dwHighDateTime == b.written.dwHighDateTime;
}

static void NoteKind(const char *kind, unsigned n, unsigned v) {
    for (unsigned i = 0; i < Known.kindCount; ++i) {
        KindHigh &k = Known.kinds[i];
        if (k.len != n) continue;
        unsigned c = 0;
        while (c < n && k.name[c] == kind[c]) ++c;
        if (c < n) continue;
        if (v > k.high) k.high = v;
        return;
    }
    if (n >= sizeof(Known.kinds[0].name)) return;        // longer than any kind KnownHigh is asked for
    if (Known.kindCount >= kMaxKinds) { Known.overflow = true; return; }
    KindHigh &k = Known.kinds[Known.kindCount++];
    k.len = n;
    k.high = v;
    Copy(k.name, kind, n);
}

// The headings of `text` (`start`: its first byte begins a line) into Known.kinds, each kind's number as NextNumber
// reads it ("<kind> <n>" after the "[...] ", the line ending after the number); returns how many headings there are
// (CountRecords). *open: a heading NextNumber would read differently with more text after it.
static unsigned NoteText(const char *b, unsigned got, bool start, bool *open) {
    unsigned count = 0;
    for (unsigned i = 0; i < got; ++i) {
        if ((i ? b[i - 1] != '\n' : !start) || b[i] != '[') continue;
        ++count;
        unsigned j = i;
        while (j < got && b[j] != ']' && b[j] != '\n') ++j;
        j += 2;
        if (j >= got) { *open = true; continue; }
        unsigned e = j;
        while (e < got && b[e] != '\r' && b[e] != '\n') ++e;
        if (e >= got) *open = true;
        unsigned s = e;                                  // after the line's last space: the number
        while (s > j && b[s - 1] != ' ') --s;
        if (s == j) continue;
        unsigned v = 0, d = s;
        for (; d < e && b[d] >= '0' && b[d] <= '9' && v < 100000000u; ++d) v = v * 10 + (unsigned)(b[d] - '0');
        if (d == e && v) NoteKind(b + j, s - 1 - j, v);
    }
    return count;
}

// Every file of the slot's log read once into Known. False when a file could not be read whole as it stood (the
// files are then read the old way); Known.ready only when the next record can be counted on from memory.
static bool HistoryScan(int slot) {
    char path[kLogsPathCap];
    Known.ready = false;
    Known.overflow = false;
    Known.kindCount = 0;
    if (!HistoryFile(slot, 1, Known.first, sizeof(Known.first))) return false;
    unsigned newest = 0;
    for (unsigned k = 1; k <= kMaxFiles; ++k) {
        if (!HistoryFile(slot, k, path, sizeof(path)) || !Exists(path)) break;
        newest = k;
    }
    Known.newest = newest;
    Known.records = Known.size = 0;
    Known.last = '\n';
    bool open = false;
    for (unsigned k = 1; k <= newest; ++k) {
        FileStamp before, after;
        unsigned got = 0;
        if (!HistoryFile(slot, k, path, sizeof(path)) || !Stamp(path, &before) || !ReadWhole(path, &got) ||
            !Stamp(path, &after) || !SameStamp(before, after) || before.sizeHigh ||
            got != (before.sizeLow < kWindow ? before.sizeLow : kWindow))
            return false;
        Known.stamps[k] = before;
        bool cut = false;
        unsigned count = NoteText(ReadBuffer, got, true, &cut);
        if (k == newest) {
            Known.records = count;
            Known.size = before.sizeLow;
            if (got) Known.last = ReadBuffer[got - 1];
            open = cut && before.sizeLow < kWindow;      // past the window, nothing more is ever read
        }
    }
    Known.ready = !open;
    return true;
}

// Known is still what the slot's files hold: the same first file, every file as last seen, no newer file.
static bool HistoryFresh(int slot) {
    char path[kLogsPathCap];
    if (!Known.ready || !HistoryFile(slot, 1, path, sizeof(path)) || !SameText(path, Known.first, sizeof(path)))
        return false;
    for (unsigned k = 1; k <= Known.newest; ++k) {
        FileStamp now;
        if (!HistoryFile(slot, k, path, sizeof(path)) || !Stamp(path, &now) || !SameStamp(now, Known.stamps[k]))
            return false;
    }
    return Known.newest >= kMaxFiles || !HistoryFile(slot, Known.newest + 1, path, sizeof(path)) || !Exists(path);
}

// The highest number of `kind` in Known; false when only the files can say.
static bool KnownHigh(const char *kind, unsigned *high) {
    unsigned m = Length(kind);
    *high = 0;
    if (m >= sizeof(Known.kinds[0].name)) return false;
    for (unsigned i = 0; i < Known.kindCount; ++i) {
        const KindHigh &k = Known.kinds[i];
        if (k.len != m) continue;
        unsigned c = 0;
        while (c < m && k.name[c] == kind[c]) ++c;
        if (c == m) { *high = k.high; return true; }
    }
    return !Known.overflow;
}

// The record Write appended (`written`: whole) moves Known on; anything unexpected (a failed or short write, the
// file not the size it should be) forgets it.
static void HistoryTrack(int slot, unsigned file, const char *text, unsigned len, bool written) {
    char path[kLogsPathCap];
    if (!Known.ready) return;
    Known.ready = false;
    FileStamp now;
    if (!written || file > kMaxFiles || (file != Known.newest && file != Known.newest + 1) ||
        !HistoryFile(slot, file, path, sizeof(path)) || !Stamp(path, &now) || now.sizeHigh)
        return;
    bool fresh = file != Known.newest;
    unsigned before = fresh ? 0 : Known.size;
    if (now.sizeLow < before || now.sizeLow - before != len) return;
    if (fresh) {
        Known.newest = file;
        Known.records = 0;
        Known.last = '\n';
    }
    if (before < kWindow) {
        unsigned seen = len < kWindow - before ? len : kWindow - before;
        bool open = false;
        Known.records += NoteText(text, seen, before == 0 || Known.last == '\n', &open);
        if (open && len < kWindow - before) return;
    }
    Known.size = now.sizeLow;
    if (len) Known.last = text[len - 1];
    Known.stamps[file] = now;
    Known.ready = true;
}

// ---- "Appearance changed" waits for the family's next save (the owner, #13: as the Virtual Villagers patcher, whose
// Parentage Export holds the record until the village is next saved: native/shared/appearance_log.h,
// look_change_log.h). The game keeps a new look in the save only when it saves, so the log never runs ahead of the
// save. Each record is made at once (the name, age and looks as they were at the change), kept here in order with
// its save slot, and written by that slot's next save (SaveHook, before the Daily changes record), dated and numbered
// then. A save of another slot leaves it waiting for its own. Start Over and a new family drop the slot's waiting
// records with the rest of its history (WipeSlot). One still waiting when the game closes without saving is not
// written: the save never kept that look either. When this store is full, a record is written at once (never lost).
static const char kLooksKind[] = "Appearance changed";
static const unsigned kHeldRecords = 512, kHeldBytes = 0x40000;
static struct { int slot; unsigned at; } Held[kHeldRecords];
static char HeldText[kHeldBytes];
static unsigned HeldCount, HeldUsed;
static bool gReleasingHeld;

static bool HoldUntilSave(int slot, const char *lines) {
    unsigned n = Length(lines) + 1;
    if (!NextSave) return false;           // SaveHook is not installed (PlanHooks): no save would write it
    if (HeldCount >= kHeldRecords || n > kHeldBytes - HeldUsed) return false;
    Copy(HeldText + HeldUsed, lines, n);
    Held[HeldCount].slot = slot;
    Held[HeldCount].at = HeldUsed;
    ++HeldCount;
    HeldUsed += n;
    return true;
}

// One record: the heading "[YYYY-MM-DD HH:MM:SS] <kind> <n>" (numbered per kind, as the Virtual Villagers logs
// number theirs) and its "  Label: value" lines, then a blank line; appended to the newest file, or to a new
// numbered file when the newest holds 2000 records. A new file opens with `header` when one is given (another slot's
// own header: VF1Logs_RecordSlot), else with the family being played's. An "Appearance changed" record of the family
// being played waits for the next save (HoldUntilSave).
static void Write(int slot, const char *kind, const char *lines, bool backfilled = false, const char *header = 0) {
    char path[kLogsPathCap];
    if (slot < 1) return;
    if (!backfilled && !header && !gReleasingHeld && SameText(kind, kLooksKind, sizeof(kLooksKind)) &&
        HoldUntilSave(slot, lines))
        return;
    unsigned number, records = 0, newest, high = 0;
    if (HistoryFresh(slot) || HistoryScan(slot)) {
        number = KnownHigh(kind, &high) ? high + 1 : NextNumber(slot, kind);
        newest = Known.newest;
        records = Known.records;
    } else {
        number = NextNumber(slot, kind);
        newest = NewestFile(slot, &records);
    }
    unsigned file = !newest ? 1 : records >= kRecordsPerFile ? newest + 1 : newest;
    if (!HistoryFile(slot, file, path, sizeof(path))) return;
    Text t;
    t.Init(Line, sizeof(Line));
    if (!Exists(path)) {
        if (header) t.S(header);
        else Header(t, slot);
    }
    if (backfilled) {
        t.S("[backfilled, no date] ");
    } else {
        SYSTEMTIME now;
        GetLocalTime(&now);
        t.S("[").U(now.wYear).S("-").Two(now.wMonth).S("-").Two(now.wDay).S(" ").Two(now.wHour).S(":")
            .Two(now.wMinute).S(":").Two(now.wSecond).S("] ");
    }
    t.S(kind).S(" ").U(number).NL().S(lines).NL();
    bool written = AppendText(path, Line, t.n);
    if (written) ++VF1Logs_Status.records;
    HistoryTrack(slot, file, Line, t.n, written);
}

// The "Appearance changed" records waiting for `slot`'s save: written now, in order (`write`: the save keeps their
// looks now), or dropped with the slot's history (WipeSlot). Another slot's stay, in order.
static void ReleaseHeld(int slot, bool write) {
    unsigned kept = 0, used = 0;
    gReleasingHeld = true;
    for (unsigned i = 0; i < HeldCount; ++i) {
        const char *lines = HeldText + Held[i].at;
        if (Held[i].slot == slot) {
            if (write) Write(slot, kLooksKind, lines);
            continue;
        }
        unsigned n = Length(lines) + 1;
        if (used != Held[i].at) Copy(HeldText + used, lines, n);    // moves down: never over text still to read
        Held[kept].slot = Held[i].slot;
        Held[kept].at = used;
        ++kept;
        used += n;
    }
    HeldCount = kept;
    HeldUsed = used;
    gReleasingHeld = false;
}

// ---- remarriage: the spouse a person married before in the same generation and why they left ("died" or
// "divorced"), from this slot's own Family History (the save forgets a spouse who left or died before any
// child). Records after the last eviction, and after the last record that began a generation ("Generation",
// "New Generation"), only: a generation's number alone does not tell generations apart (Adopt New Person at 30
// generations moves the tree up a place, so two generations both say 30). A Death or Divorce says why the
// earlier spouse left only when it is in the same generation, and a Death only when it is not a child's: a
// namesake (a son named after his father) is never the earlier spouse.
// The names in the log are in UTF-8 (a log an earlier build wrote holds the stored form: read per sequence, it is the
// same text); kNameBytes holds a whole name's UTF-8 (a stored byte is at most three UTF-8 bytes).
static const unsigned kNameBytes = 3 * 1200 + 1;
static char EarlierA[kNameBytes], EarlierB[kNameBytes], EarlierHead[kNameBytes], ValueRaw[kNameBytes];

static bool Value(const char *p, const char *label, char *out, unsigned cap) {   // "  <label>: <value>", in UTF-8
    if (!StartsWith(p, label)) return false;
    p += Length(label);
    unsigned k = 0;
    while (*p && *p != '\r' && *p != '\n') { if (k + 1 < kNameBytes) ValueRaw[k++] = *p; ++p; }
    ValueRaw[k] = 0;
    Text t;
    t.Init(out, cap);
    t.Utf8(ValueRaw, k);
    return true;
}

static bool EarlierSpouse(int slot, int gen, const char *stored, char *earlier, char *how) {
    char path[kLogsPathCap];
    earlier[0] = how[0] = 0;
    Text h;
    h.Init(EarlierHead, kNameBytes);
    h.Name(stored, 25);                                  // the name as the log writes it
    const char *head = EarlierHead;
    char kind[16], g[12], role[32], *a = EarlierA, *b = EarlierB;
    int married = -1;                                   // the generation of the marriage `earlier` comes from
    kind[0] = a[0] = b[0] = g[0] = role[0] = 0;
    for (unsigned k = 1; k <= kMaxFiles && HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (!ReadWhole(path, &got)) continue;
        for (const char *p = ReadBuffer;; ) {
            bool heading = *p == '[' || *p == 0;
            if (heading && kind[0]) {                  // the record before ends: what it says
                int gn = 0;
                for (const char *q = g; *q >= '0' && *q <= '9'; ++q) gn = gn * 10 + (*q - '0');
                if ((SameText(kind, "Marriage", 16)) && gn == gen && (SameText(a, head, kNameBytes) || SameText(b, head, kNameBytes))) {
                    Copy(earlier, SameText(a, head, kNameBytes) ? b : a, kNameBytes);
                    how[0] = 0;
                    married = gn;
                } else if (SameText(kind, "Death", 16) && earlier[0] && gn == married && !SameText(role, "Child", 32) &&
                           SameText(a, earlier, kNameBytes)) {
                    Copy(how, "died", 5);
                } else if (SameText(kind, "Divorce", 16) && earlier[0] && gn == married && SameText(b, earlier, kNameBytes)) {
                    Copy(how, "divorced", 9);
                } else if (SameText(kind, "Evict Family", 16) || SameText(kind, "Generation", 16) ||
                           SameText(kind, "New Generation", 16)) {
                    earlier[0] = how[0] = 0;
                    married = -1;
                }
                kind[0] = a[0] = b[0] = g[0] = role[0] = 0;
            }
            if (!*p) break;
            if (*p == '[') {
                const char *q = p;
                while (*q && *q != ']') ++q;
                if (*q) q += 2;
                unsigned n = 0;
                while (*q && *q != '\r' && *q != '\n' && !(*q == ' ' && q[1] >= '0' && q[1] <= '9') && n < 15) kind[n++] = *q++;
                kind[n] = 0;
            } else {
                Value(p, "  Family member: ", a, kNameBytes) || Value(p, "  Name: ", a, kNameBytes) ||
                    Value(p, "  Married: ", b, kNameBytes) || Value(p, "  Divorced: ", b, kNameBytes) ||
                    Value(p, "  Generation: ", g, sizeof(g)) || Value(p, "  Family role: ", role, sizeof(role));
            }
            while (*p && *p != '\n') ++p;
            if (*p) ++p;
        }
    }
    return earlier[0] != 0;
}

// ---- what the slot's log says happened last to its family: Evict Family (the next family is the same slot's
// next family, its records following the evicted family's) or Start Over (the next family's log opens with it).
// Read from the log itself, so it belongs to that slot alone and outlives the game being closed: the last record
// that ends or begins a family ("Evict Family", "Start Over", "Generation", "New Generation") decides; anything
// after it does not. For Start Over the whole record (with its own date) is kept, to open the new log.
enum { TURN_NONE = 0, TURN_EVICTED = 1, TURN_STARTED_OVER = 2 };
static char Kept[0x1000];
static unsigned KeptLength;

// The records of the first `got` bytes of ReadBuffer: what they say last happened, into `turn` (and Kept).
static void TurnIn(unsigned got, int &turn) {
    for (unsigned i = 0; i < got; ++i) {
        if ((i && ReadBuffer[i - 1] != '\n') || ReadBuffer[i] != '[') continue;
        unsigned j = i;
        while (j < got && ReadBuffer[j] != ']' && ReadBuffer[j] != '\n') ++j;
        j += 2;
        if (j >= got) continue;
        const char *kind = ReadBuffer + j;
        bool evict = StartsWith(kind, "Evict Family "), over = StartsWith(kind, "Start Over ");
        if (!evict && !over && !StartsWith(kind, "Generation ") && !StartsWith(kind, "New Generation ")) continue;
        turn = evict ? TURN_EVICTED : over ? TURN_STARTED_OVER : TURN_NONE;
        KeptLength = 0;
        if (over) {                                   // the record: its heading up to the next heading
            unsigned end = i + 1;
            while (end < got && !(ReadBuffer[end - 1] == '\n' && ReadBuffer[end] == '[')) ++end;
            if (end - i < sizeof(Kept)) {
                Copy(Kept, ReadBuffer + i, end - i);
                KeptLength = end - i;
            }
        }
    }
}

// The whole of one file, however long (a file ends at 2000 records, not at a size), a buffer at a time: each time the
// records before the last heading, which is kept with what follows it. False when it could not all be read.
static bool TurnInFile(const char *path, int &turn) {
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING,
                                   FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        LogFailed("A Family History file could not be read", path, GetLastError());
        return false;
    }
    unsigned have = 0;
    bool whole = false;
    for (;;) {
        DWORD n = 0;
        if (!ReadFile(h, ReadBuffer + have, sizeof(ReadBuffer) - 1 - have, &n, 0)) {
            LogFailed("A Family History file could not be read", path, GetLastError());
            break;
        }
        have += n;
        ReadBuffer[have] = 0;
        if (!n) {
            TurnIn(have, turn);
            whole = true;
            break;
        }
        if (have < sizeof(ReadBuffer) - 1) continue;
        unsigned last = have - 1;
        while (last && !(ReadBuffer[last] == '[' && ReadBuffer[last - 1] == '\n')) --last;
        if (!last) break;                             // one record as long as the buffer: not a log of ours
        TurnIn(last, turn);
        Copy(ReadBuffer, ReadBuffer + last, have - last);
        have -= last;
    }
    CloseHandle(h);
    return whole;
}

// `whole`: every file was read to its end, so nothing else in the log says otherwise; TURN_NONE when not.
static int LastTurn(int slot, bool &whole) {
    char path[kLogsPathCap];
    int turn = TURN_NONE;
    whole = true;
    KeptLength = 0;
    for (unsigned k = 1; k <= kMaxFiles && HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k)
        if (!TurnInFile(path, turn)) whole = false;
    return whole ? turn : TURN_NONE;
}

// ================================================================ Daily changes
// The Virtual Villagers patcher's "Daily changes" record (its native/vvfp_cause_of_death/cod_daily.inc; the owner,
// 2026-12-06: "everything is important and must be logged for everything in all vv and vf games"): the slow everyday
// changes nothing else logs -- health going up and down, sickness starting and ending -- in ONE record per family
// member per game day, only for one whose health or sickness changed that day. Virtual Families has no skills, so a
// record holds health and sickness only.
//
// THE GAME DAY: the game's own clock, CGameTime::Seconds (the clock the bank's daily interest and the Food Club count
// days by; the save keeps it, a Time Warp moves it), over 86,400.
//
// WHEN: at every save of a family slot (theGameState's Save, 1..5: the autosave, the quit, a Start Over's): the first
// save of a new game day ends the day before, each family member's health at the start of their day (the save that
// began it, or when they came) against now. A save several game days after the last (time away, a Time Warp) ends one
// day: ONE record covering the whole jump, "Game days: <n>". While vf1fun's Choose Time Skip Amount is under way (its
// "Time Skip" record began it and no "Time Skip" record has ended it), no day ends: the whole skip is one record. A
// family member who is gone (died and was taken away, left home, or another took their place) gets their record at the
// next save, with their values as last seen; one who came starts their day then ("(arrived)").
//
// SICKNESS: after each physiology pass (the 2-second step, where the game's sickness check runs) each family member's
// symptoms and infections (CVillagerState +0x5C..+0x62, +0x80, +0x81, the ones vf1fun's Cure illnesses clears) are
// looked at, and the time each became sick or recovered is kept. A change the first pass after a load finds (the game
// catching up on the time away) is "between" the last save's time and then.
//
// KEPT: <save folder>\Virtual Families 1 Patcher\Save <N>\Daily Changes\Daily Changes.dat (the format below), written
// at each save BEFORE any record of that save (a temporary file, then moved over the last), so a quit and a load
// neither lose a day nor write one twice; a load starts again from it (what an unsaved session changed is not
// counted). Start Over and a new family wipe the slot's folder, and it with it. Its header also keeps whether a time
// skip is under way, written the moment that changes, so a load after a quit or a crash mid-skip ends no day early.
//
// THE DEAD: a family member whose health is 0 or less is not followed (VV's daily_day_now, cod_daily.inc 501): one
// who died is gone as last seen alive, even while the body is still in the house.
//
// NEVER TWICE: a change a feature made and logged in its own record is not the day's: a "Values changed" record's
// health (VF1Logs_ValuesEx), a "Cheat" record's details (VF1Logs_Cheat: the member it names, or everyone),
// a Random Event's effect lines (the game's own events: health; vf1fun's More Events and
// Custom Events, VF1Logs_RandomEventEx: health and sickness). The day ends where the feature found them ("Health:
// <start> -> <before it>") and goes on from where it left them; a sickness a feature started or ended is the state
// from then on, never written as "Became sick" or "Recovered". (A game Random Event's illness, Allergy Season, The
// Power Failure, is not in its record: the day tells it.)
static const unsigned kDailyMagic = 'V' | 'F' << 8 | 'D' << 16 | (unsigned)'1' << 24;   // "VFD1"
static const unsigned kDailyVersion = 2u;         // 1: entries without `parts` (DailyRead still takes one)
static const unsigned kDailyParts = 7;
static const unsigned kDailySeconds = 86400u;     // VV's DAILY_SECONDS (cod_daily.inc 65)
static const unsigned kDailyEvents = 8;
static const unsigned kDailyGone = 32;
enum { DAILY_SICK = 1, DAILY_WELL = 2, DAILY_SET_SICK = 3, DAILY_SET_WELL = 4 };
enum { DAILY_ARRIVED = 1 };

typedef int (__thiscall *SecondsFn)(void *gameTime);

#pragma pack(push, 4)
struct DailyEvent {
    SYSTEMTIME when;
    SYSTEMTIME since;             // wYear 0: seen when it happened; else between `since` and `when`
    unsigned what;                // DAILY_SICK .. DAILY_SET_WELL
};
struct DailyEntry {
    unsigned who;                 // the name's hash (0: nobody)
    unsigned char flags;          // DAILY_ARRIVED
    unsigned char count;          // events kept
    unsigned short spare;
    int health;                   // at the start of the day (or where the day's feature left it)
    unsigned more;                // sickness changes beyond the events kept
    SYSTEMTIME from;              // when the day began for them
    DailyEvent events[kDailyEvents];
    unsigned early;               // a feature changed the health that day: the day's part before it,
    int earlyFrom, earlyTo;       // earlyFrom -> earlyTo (and `parts`, between that feature and the later ones)
    int seenHealth, seenSick;     // as last seen
    Person seen;                  // ... and who they were then (name, age, sex, head, body)
    SYSTEMTIME goneAt;            // when the look found them gone
    unsigned partCount;           // version 2, from here: the day's parts between one feature's change and the next,
    struct { int from, to; } parts[kDailyParts];   // each from where a feature left the health to where the next found it
};
// The file: this header, then one entry per household slot (LOGS_HOUSEHOLD_SLOTS).
struct DailyHeader {
    unsigned magic, version, game, count;
    unsigned day;                 // the game day the entries' days began in
    unsigned skip;                // 1: a time skip was under way (no day ends until its end record)
    SYSTEMTIME saved;             // when it was written
};
#pragma pack(pop)

static struct {
    int slot;                     // the slot these days are of (0: none)
    bool known;                   // the entries hold a day (the file, or this session's first save)
    bool firstPass;               // the next physiology pass is the first after a load
    bool skip;                    // a Choose Time Skip Amount run is under way
    unsigned day;
    SYSTEMTIME saved;             // the last save's time
    DailyEntry e[LOGS_HOUSEHOLD_SLOTS];
    DailyEntry gone[kDailyGone];  // gone since the last save: their record is written at the next
    unsigned goneCount;
} Daily;
static struct {
    DailyHeader head;
    DailyEntry e[LOGS_HOUSEHOLD_SLOTS];
} DailyFile;
static const unsigned kDailyEntry1 = offsetof(DailyEntry, partCount);    // a version 1 entry's size
static DailyEntry DailyEnded[LOGS_HOUSEHOLD_SLOTS];
static unsigned char DailyEndedWrite[LOGS_HOUSEHOLD_SLOTS];

static void DailyForget() {
    Zero(&Daily, sizeof(Daily));
}

static unsigned DailyWho(const unsigned char *v) {   // FNV-1a of the stored name
    unsigned h = 2166136261u;
    const unsigned char *name = v + LOGS_VILLAGER_NAME;
    for (unsigned i = 0; i < LOGS_VILLAGER_NAME_LEN && name[i]; ++i) h = (h ^ name[i]) * 16777619u;
    return h ? h : 1u;
}

// A family member the day follows: in the house (present, not left home).
static bool DailyMember(const unsigned char *v) {
    return v[LOGS_VILLAGER_PRESENT] && !v[LOGS_VILLAGER_LEFT_HOME];
}

static int DailySick(const unsigned char *v) {
    const unsigned char *state = v + LOGS_VILLAGER_STATE;
    for (unsigned s = 0; s < 7; ++s) if (state[0x5C + s]) return 1;
    return state[0x80] || state[0x81] ? 1 : 0;
}

static void DailyBegin(DailyEntry &e, const unsigned char *v, unsigned char flags, const SYSTEMTIME &from) {
    Zero(&e, sizeof(e));
    e.who = DailyWho(v);
    e.flags = flags;
    e.health = I32(v, LOGS_VILLAGER_HEALTH);
    e.from = from;
    e.seenHealth = e.health;
    e.seenSick = DailySick(v);
    Capture(v, e.seen);
}

static void DailyAdd(DailyEntry &e, unsigned what, const SYSTEMTIME &when, const SYSTEMTIME *since) {
    if (e.count >= kDailyEvents) { ++e.more; return; }
    DailyEvent &ev = e.events[e.count++];
    Zero(&ev, sizeof(ev));
    ev.when = when;
    if (since) ev.since = *since;
    ev.what = what;
}

// Household slot `s`'s family member is gone from it: their day waits for the next save, as last seen.
static void DailyGoneFrom(int s) {
    DailyEntry &e = Daily.e[s];
    if (e.who && Daily.goneCount < kDailyGone) {
        DailyEntry &g = Daily.gone[Daily.goneCount++];
        g = e;
        GetLocalTime(&g.goneAt);
    }
    Zero(&e, sizeof(e));
}

// The look after each physiology pass (and at a save): who is in the house, and each one's sickness.
static void DailyLook() {
    if (!Daily.known || Daily.slot != CurrentSlot()) return;
    SYSTEMTIME now;
    bool stamped = false;           // the time is asked for only when something happened
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        DailyEntry &e = Daily.e[s];
        bool member = DailyMember(v) && I32(v, LOGS_VILLAGER_HEALTH) > 0;   // a body in the house is gone
        if (e.who && (!member || DailyWho(v) != e.who)) DailyGoneFrom(s);
        if (!member) continue;
        int health = I32(v, LOGS_VILLAGER_HEALTH);
        if (!e.who) {
            if (health <= 0) continue;
            if (!stamped) { GetLocalTime(&now); stamped = true; }
            DailyBegin(e, v, DAILY_ARRIVED, now);    // came since the last save
            continue;
        }
        int sick = DailySick(v);
        if (sick != e.seenSick) {
            if (!stamped) { GetLocalTime(&now); stamped = true; }
            DailyAdd(e, sick ? DAILY_SICK : DAILY_WELL, now, Daily.firstPass ? &Daily.saved : 0);
            e.seenSick = sick;
        }
        e.seenHealth = health;
        Capture(v, e.seen);
    }
}

// A feature changed household slot `s`'s family member and its own record says so: `was` -> `now` health (`given`;
// else from as last seen to now) and, with `sickness`, their sickness, are not the day's.
static void DailyFeature(int s, bool sickness, bool given, int was, int now) {
    if (!Daily.known || Daily.slot != CurrentSlot() || s < 0 || s >= (int)LOGS_HOUSEHOLD_SLOTS) return;
    const unsigned char *v = Villager(s);
    DailyEntry &e = Daily.e[s];
    if (!e.who || !DailyMember(v) || DailyWho(v) != e.who || I32(v, LOGS_VILLAGER_HEALTH) <= 0)
        return;                                                        // the next look sees them
    int health = I32(v, LOGS_VILLAGER_HEALTH);
    if (!given) { was = e.seenHealth; now = health; }
    if (was != now) {
        if (!e.early) {
            e.early = 1;
            e.earlyFrom = e.health;
            e.earlyTo = was;
            e.health = now;
        } else if (e.health == was || e.partCount < kDailyParts) {    // a later feature that day
            if (e.health != was) {
                e.parts[e.partCount].from = e.health;
                e.parts[e.partCount++].to = was;
            }
            e.health = now;
        } else {
            e.health += now - was;           // more than are kept: the change alone
        }
    }
    e.seenHealth = health;
    if (sickness) {
        int sick = DailySick(v);
        if (sick != e.seenSick) {
            SYSTEMTIME t;
            GetLocalTime(&t);
            DailyAdd(e, sick ? DAILY_SET_SICK : DAILY_SET_WELL, t, 0);
            e.seenSick = sick;
        }
    }
}

// Each family member's change since the last look as a feature's (vf1fun's events: the effect lines say it all).
static void DailyFeatureAll(bool sickness) {
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) DailyFeature(s, sickness, false, 0, 0);
}

// Anything to say about `e` (health `health` now, or as last seen).
static bool DailyChanged(const DailyEntry &e, int health) {
    if (e.more || e.partCount || e.health != health || (e.early && e.earlyFrom != e.earlyTo)) return true;
    for (unsigned k = 0; k < e.count; ++k)
        if (e.events[k].what == DAILY_SICK || e.events[k].what == DAILY_WELL) return true;   // a feature's is not
    return false;
}

static void DailyWhen(Text &t, const SYSTEMTIME &w) {
    t.U(w.wYear).S("-").Two(w.wMonth).S("-").Two(w.wDay).S(" ").Two(w.wHour).S(":").Two(w.wMinute).S(":")
        .Two(w.wSecond);
}

// The record of `e`: `p` the family member now (or as last seen, `gone`), health `health`, the day ending `to`.
static void DailyRecord(int slot, const DailyEntry &e, const Person &p, int health, bool gone, const SYSTEMTIME &to,
                        unsigned days) {
    Text t;
    t.Init(Body, sizeof(Body));
    t.S("  Name: ").Name(p.name, LOGS_VILLAGER_NAME_LEN).NL();
    t.S("  From: ");
    DailyWhen(t, e.from);
    if (e.flags & DAILY_ARRIVED) t.S(" (arrived)");
    t.NL().S("  To: ");
    DailyWhen(t, to);
    if (gone) t.S(" (last seen)");
    t.NL();
    if (days >= 2) t.S("  Game days: ").U(days).NL();
    t.S("  Age: ").U(Years(p.age)).NL();
    t.S("  Sex: ").S(SexWord(p.sex)).NL();
    t.S("  Head: ").I(p.head).NL();
    t.S("  Body: ").I(p.body).NL();
    if (e.early && e.earlyFrom != e.earlyTo) t.S("  Health: ").I(e.earlyFrom).S(" -> ").I(e.earlyTo).NL();
    for (unsigned k = 0; k < e.partCount; ++k)
        t.S("  Health: ").I(e.parts[k].from).S(" -> ").I(e.parts[k].to).NL();
    if (e.health != health) t.S("  Health: ").I(e.health).S(" -> ").I(health).NL();
    for (unsigned k = 0; k < e.count; ++k) {
        const DailyEvent &ev = e.events[k];
        if (ev.what != DAILY_SICK && ev.what != DAILY_WELL) continue;     // a feature's: its own record says it
        t.S(ev.what == DAILY_SICK ? "  Became sick: " : "  Recovered: ");
        if (ev.since.wYear) {
            t.S("between ");
            DailyWhen(t, ev.since);
            t.S(" and ");
        }
        DailyWhen(t, ev.when);
        t.NL();
    }
    if (e.more) t.S("  More sickness changes that day: ").U(e.more).NL();
    t.S("  Changed by: Everyday life").NL();
    Generation(t, Generations());
    Write(slot, "Daily changes", Body);
}

static bool DailyPath(int slot, char *out, unsigned cap, bool temporary) {
    Text t;
    t.Init(out, cap);
    if (!SlotRoot(slot, t)) return false;
    t.S("\\Daily Changes\\Daily Changes.dat");
    if (temporary) t.S(".tmp");
    if (t.n + 8 >= cap) return false;
    vf1_route_place(out, cap);
    return true;
}

// The kept days, written whole beside the last (a temporary file moved over it: never half written).
static bool DailyPublish(int slot) {
    char path[kLogsPathCap], temp[kLogsPathCap];
    if (!DailyPath(slot, path, sizeof(path), false) || !DailyPath(slot, temp, sizeof(temp), true)) return false;
    MakeParents(path);
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        LogFailed("The Daily Changes file could not be written (its temporary file)", temp, GetLastError());
        return false;
    }
    DWORD written = 0;
    BOOL ok = WriteFile(h, &DailyFile, sizeof(DailyFile), &written, 0);
    DWORD error = ok ? 0u : GetLastError();
    bool whole = ok && written == sizeof(DailyFile);
    CloseHandle(h);
    if (whole && !vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING)) { whole = false; error = GetLastError(); }
    if (!whole) {
        if (error) LogFailed("The Daily Changes file could not be written (it is kept as it was)", path, error);
        else LogShortWrite("The Daily Changes file could not be written (it is kept as it was)", path, written,
                           (unsigned)sizeof(DailyFile));
        vf2_long_DeleteFile(temp);
        return false;
    }
    return true;
}

// The file at `path` into DailyFile, a version 1 file's entries made version 2's. False when there is none, or it is not
// a whole file of ours.
static bool DailyRead(const char *path) {
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD error = GetLastError();
        if (!Absent(error)) LogFailed("The Daily Changes file could not be read", path, error);
        return false;
    }
    DWORD got = 0;
    BOOL ok = ReadFile(h, &DailyFile, sizeof(DailyFile), &got, 0);
    char extra;
    DWORD more = 0;
    if (ok && got == sizeof(DailyFile)) ok = ReadFile(h, &extra, 1, &more, 0) && more == 0;
    CloseHandle(h);
    DailyHeader &head = DailyFile.head;
    if (!ok || got < sizeof(head) || head.magic != kDailyMagic || head.game != 1 || head.count != LOGS_HOUSEHOLD_SLOTS ||
        head.skip > 1)
        return false;
    if (head.version == 1 && got == sizeof(head) + kDailyEntry1 * LOGS_HOUSEHOLD_SLOTS) {
        for (unsigned s = LOGS_HOUSEHOLD_SLOTS; s-- > 0;) {        // from the last: each moves up, never over one unread
            static unsigned char one[kDailyEntry1];
            Copy(one, (const unsigned char *)DailyFile.e + s * kDailyEntry1, kDailyEntry1);
            Zero(&DailyFile.e[s], sizeof(DailyEntry));
            Copy(&DailyFile.e[s], one, kDailyEntry1);
        }
        head.version = kDailyVersion;
        return true;
    }
    return head.version == kDailyVersion && got == sizeof(DailyFile);
}

// A load of `slot`: its days as its last save kept them.
static void DailyLoaded(int slot) {
    DailyForget();
    Daily.slot = slot;
    char path[kLogsPathCap];
    if (!DailyPath(slot, path, sizeof(path), false)) return;
    if (!DailyRead(path)) return;                    // none, or not ours: the next save begins the days again
    const DailyHeader &head = DailyFile.head;
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        const DailyEntry &k = DailyFile.e[s];
        if (k.count > kDailyEvents || (k.flags & ~DAILY_ARRIVED) || k.early > 1 || k.partCount > kDailyParts) return;
        for (unsigned n = 0; n < k.count; ++n)
            if (k.events[n].what < DAILY_SICK || k.events[n].what > DAILY_SET_WELL) return;
    }
    Daily.known = true;
    Daily.firstPass = true;
    Daily.day = head.day;
    Daily.saved = head.saved;
    Daily.skip = head.skip != 0;                 // a time skip a quit or a crash cut off goes on
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        bool member = DailyMember(v) && I32(v, LOGS_VILLAGER_HEALTH) > 0;
        if (DailyFile.e[s].who && member && DailyFile.e[s].who == DailyWho(v)) Daily.e[s] = DailyFile.e[s];
        else if (member) DailyBegin(Daily.e[s], v, 0, Daily.saved);   // the save holds them, the file not: from then
    }
}

// A save of `slot` (1..5) was written: the day's end when a new game day began, and the days kept for the next save.
static void DailySaved(int slot) {
    if (slot != CurrentSlot()) return;
    if (Daily.slot != slot) { DailyForget(); Daily.slot = slot; }
    SYSTEMTIME now;
    GetLocalTime(&now);
    unsigned day = (unsigned)((SecondsFn)LOGS_GT_SECONDS)((void *)LOGS_GAME_TIME) / kDailySeconds;
    if (!Daily.known) {
        // The first save this family is seen at (a family played before this log kept days, or a new one): every
        // family member's day begins now. Nobody at home (a Start Over's save): nothing is kept yet.
        bool anyone = false;
        Zero(&DailyFile, sizeof(DailyFile));
        for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
            const unsigned char *v = Villager(s);
            if (!DailyMember(v) || I32(v, LOGS_VILLAGER_HEALTH) <= 0) continue;
            DailyBegin(DailyFile.e[s], v, 0, now);
            anyone = true;
        }
        if (!anyone) return;
        DailyFile.head.magic = kDailyMagic;
        DailyFile.head.version = kDailyVersion;
        DailyFile.head.game = 1;
        DailyFile.head.count = LOGS_HOUSEHOLD_SLOTS;
        DailyFile.head.day = day;
        DailyFile.head.saved = now;
        DailyFile.head.skip = Daily.skip ? 1u : 0u;
        if (!DailyPublish(slot)) return;
        Copy(Daily.e, DailyFile.e, sizeof(Daily.e));
        Daily.known = true;
        Daily.day = day;
        Daily.saved = now;
        Daily.goneCount = 0;
        return;
    }
    DailyLook();
    bool rollover = day > Daily.day && !Daily.skip;
    unsigned days = rollover ? day - Daily.day : 0;
    Zero(&DailyFile, sizeof(DailyFile));
    Zero(DailyEndedWrite, sizeof(DailyEndedWrite));
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        const DailyEntry &e = Daily.e[s];
        if (!e.who) continue;
        if (rollover) {
            const unsigned char *v = Villager(s);
            DailyEnded[s] = e;
            DailyEndedWrite[s] = DailyChanged(e, I32(v, LOGS_VILLAGER_HEALTH)) ? 1 : 0;
            DailyBegin(DailyFile.e[s], v, 0, now);
        } else {
            DailyFile.e[s] = e;
        }
    }
    DailyFile.head.magic = kDailyMagic;
    DailyFile.head.version = kDailyVersion;
    DailyFile.head.game = 1;
    DailyFile.head.count = LOGS_HOUSEHOLD_SLOTS;
    DailyFile.head.day = rollover ? day : Daily.day;
    DailyFile.head.saved = now;
    DailyFile.head.skip = Daily.skip ? 1u : 0u;
    if (!DailyPublish(slot)) return;                 // nothing kept: the next save ends the day
    // Kept: now the records, each of a day the file has moved past.
    Copy(Daily.e, DailyFile.e, sizeof(Daily.e));
    Daily.day = DailyFile.head.day;
    Daily.saved = now;
    Daily.firstPass = false;
    for (unsigned k = 0; k < Daily.goneCount; ++k) {
        const DailyEntry &g = Daily.gone[k];
        if (DailyChanged(g, g.seenHealth)) DailyRecord(slot, g, g.seen, g.seenHealth, true, g.goneAt, 0);
    }
    Daily.goneCount = 0;
    for (int s = 0; rollover && s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        if (!DailyEndedWrite[s]) continue;
        Person p;
        Capture(Villager(s), p);
        DailyRecord(slot, DailyEnded[s], p, I32(Villager(s), LOGS_VILLAGER_HEALTH), false, now, days);
    }
}

// A time skip began (`on`) or ended in save slot `slot`: the days in memory (the slot being played) and, at once, the
// slot's Daily Changes file, so a save during the skip, or a load of the slot after a quit or a crash in it, never
// ends a day early. Only the file's header changes (the days it keeps are the last save's).
static void DailyMarkFile(int slot, bool on) {
    char path[kLogsPathCap];
    if (!DailyPath(slot, path, sizeof(path), false)) return;
    if (!DailyRead(path)) return;                    // no save kept days yet: the first save writes the flag
    DailyHeader &head = DailyFile.head;
    if (head.skip == (on ? 1u : 0u)) return;
    head.skip = on ? 1u : 0u;
    DailyPublish(slot);
}

static void DailySkipSet(int slot, bool on) {
    if (slot < 1 || slot > 5) return;
    if (slot == CurrentSlot()) {
        if (Daily.slot != slot) { DailyForget(); Daily.slot = slot; }
        if (Daily.skip == on) return;               // the file has it already (each step says so again)
        Daily.skip = on;
    }
    DailyMarkFile(slot, on);
}

// vf1fun's "Time Skip" records for save slot `slot`: one with "Ended:" ends the skip; any other (it began, or a
// load resumed it) starts it.
static void DailySkipRecord(int slot, const char *kind, const wchar_t *lines) {
    if (!SameText(kind, "Time Skip", 10)) return;
    bool ended = false;
    for (const wchar_t *s = lines; s && *s && !ended; ++s) {
        const wchar_t *w = L"Ended:";
        unsigned k = 0;
        while (w[k] && s[k] == w[k]) ++k;
        ended = w[k] == 0;
    }
    DailySkipSet(slot, !ended);
}

// ================================================================ wiping a slot (Start Over, a new family)
// Deletes everything in <save folder>\Virtual Families 1 Patcher\Save <slot>\ but what the Virtual Villagers Fun
// Patcher's Start Over keeps (its native/shared/save_reset.c, wipe_walk and wipe_file), in any folder of it:
//   * a folder named Backups, never entered (Copy Player Slot's "Backups\Replaced by copy <date> ..." is there; the
//     copies Repair Saves & Logs makes first, "Backup <date> (before repair)", are in the save folder's own Backups,
//     never in a slot's folder);
//   * every picture, by its name's end: .png, .jpg, .jpeg, .bmp, .gif (VV's list, the Family Tree Maker's
//     PICTURE_TYPES): the tree pictures in Family Tree ("Virtual Families 1 Family Tree - Save <N>.png" and its
//     " - Page <k>.png"), the pictures Export as Picture saves in Data\Family Tree (its first folder) and the pasted
//     pictures the tree shows, Data\Family Tree\Pictures\Pasted <date>.png.
//   * the files the looks DLLs and the Statistics DLL set aside, never deleted by them: a store they could not read,
//     "Data\<Kind>\<Kind> - Save <N>.other-<k>.dat" (vf1looks/looks_common.h RenameAside; Original Looks, Gender
//     Presentation, Head Look), and the statistics of an earlier family or a damaged state,
//     "Statistics\Family Statistics.previous-family-<stamp>-<k>.dat" (and .txt) and
//     "Statistics\Family Statistics.unreadable-<stamp>-<k>.dat" (vf1stats/family_stats.h FsMoveAside), each matched
//     by its folder of the slot folder and its whole name only (AsideLooks, AsideStatistics); the live files go.
// The short layout's folder, "Patcher\Save <slot>" (../common/save_route.h), is wiped with it (`shorter`): there the
// files directly in it that the longer layouts keep outside the slot's folder stay too (vf1_route_wipe_keeps).
// Everything else goes: the logs, the statistics, every data file (the .tree file and the tree's edits too) and the
// tree's page and report (.html, .txt). A link or junction is never followed or deleted (as VV's). A folder that
// still holds something kept stays (RemoveDirectory refuses it). What it did is counted, for the record that says so
// (`backups`: the slot folder's own Backups folder was there and kept; `deeper`: a Backups folder further down was;
// `looks`, `stats`: the set-aside looks and statistics files kept; `root`: the slot folder's path length, set by the
// outermost DeleteTree; `refused`: nothing was wiped, the slot folder or a folder above it being a link, WipeFolder, or
// the slot's history not read whole, WipeSlot).
static struct { unsigned removed, pictures, failed, backups, deeper, looks, stats, root, refused, shorter; } Wiped;
enum { REFUSED_LINK = 1, REFUSED_UNREAD = 2 };      // Wiped.refused

static bool EndsWithText(const char *name, const char *tail) {
    unsigned n = Length(name), t = Length(tail);
    return n >= t && lstrcmpiA(name + n - t, tail) == 0;
}

static bool IsPicture(const char *name) {
    return EndsWithText(name, ".png") || EndsWithText(name, ".jpg") || EndsWithText(name, ".jpeg")
        || EndsWithText(name, ".bmp") || EndsWithText(name, ".gif");
}

static char LowerAscii(char c) { return c >= 'A' && c <= 'Z' ? (char)(c - 'A' + 'a') : c; }

// Whether `s` begins with `head`, any case (ASCII).
static bool HeadIgnoringCase(const char *s, const char *head) {
    for (; *head; ++s, ++head)
        if (LowerAscii(*s) != LowerAscii(*head)) return false;
    return true;
}

static bool SameIgnoringCase(const char *a, const char *b) { return HeadIgnoringCase(a, b) && !a[Length(b)]; }

// The length of the decimal number `s` begins with, as RenameAside and FsMoveAside write one (no leading zero but
// "0" itself), at most `most` digits; 0 when there is none.
static unsigned NumberAt(const char *s, unsigned most) {
    unsigned n = 0;
    while (s[n] >= '0' && s[n] <= '9') ++n;
    return n == 0 || n > most || (n > 1 && s[0] == '0') ? 0 : n;
}

// A looks store RenameAside set aside: `name` in the folder `path` (`len` characters) is
// "<slot folder>\Data\<Kind>\<Kind> - Save <1-5>.other-<1-999>.dat", any case.
static bool AsideLooks(const char *path, unsigned len, const char *name) {
    static const char *const kinds[] = { "Original Looks", "Gender Presentation", "Head Look" };
    static const char data[] = "\\Data\\";
    const unsigned d = sizeof(data) - 1;
    if (len <= Wiped.root + d || !HeadIgnoringCase(path + Wiped.root, data)) return false;
    for (unsigned k = 0; k < sizeof(kinds) / sizeof(kinds[0]); ++k) {
        const unsigned n = Length(kinds[k]);
        if (len != Wiped.root + d + n || !SameIgnoringCase(path + Wiped.root + d, kinds[k])) continue;
        if (!HeadIgnoringCase(name, kinds[k]) || !HeadIgnoringCase(name + n, " - Save ")) return false;
        const char *s = name + n + 8;
        if (*s < '1' || *s > '5' || !HeadIgnoringCase(s + 1, ".other-")) return false;
        s += 8;
        const unsigned m = NumberAt(s, 3);
        return m && *s != '0' && SameIgnoringCase(s + m, ".dat");
    }
    return false;
}

// A statistics file FsMoveAside set aside: `name` in the folder `path` (`len` characters) is
// "<slot folder>\Statistics\Family Statistics.previous-family-<stamp>-<0-999>.dat" (or .txt) or
// "...\Family Statistics.unreadable-<stamp>-<0-999>.dat", any case.
static bool IsAsideStatistics(const char *name, const char *head);

static bool AsideStatistics(const char *path, unsigned len, const char *name) {
    static const char folder[] = "\\Statistics";
    if (len != Wiped.root + sizeof(folder) - 1 || !SameIgnoringCase(path + Wiped.root, folder)) return false;
    return IsAsideStatistics(name, "Family Statistics.");
}

static bool IsAsideStatistics(const char *name, const char *head) {
    if (!HeadIgnoringCase(name, head)) return false;
    const char *s = name + Length(head);
    const bool unreadable = HeadIgnoringCase(s, "unreadable-");
    if (unreadable) s += 11;
    else if (HeadIgnoringCase(s, "previous-family-")) s += 16;
    else if (HeadIgnoringCase(s, "previous-")) s += 9;          // beside its short name
    else return false;
    unsigned m = NumberAt(s, 20);                      // the stamp, GetTickCount64
    if (!m || s[m] != '-') return false;
    s += m + 1;
    m = NumberAt(s, 3);
    if (!m) return false;
    return SameIgnoringCase(s + m, ".dat") || (!unreadable && SameIgnoringCase(s + m, ".txt"));
}

// The same for `name`, a file directly in the short layout's slot folder ("Patcher\Save <S>"): "<Kind>.other-<k>.dat".
static bool AsideLooksShort(const char *name) {
    static const char *const kinds[] = { "Original Looks", "Gender", "Head Look" };
    for (unsigned k = 0; k < sizeof(kinds) / sizeof(kinds[0]); ++k) {
        if (!HeadIgnoringCase(name, kinds[k]) || !HeadIgnoringCase(name + Length(kinds[k]), ".other-")) continue;
        const char *s = name + Length(kinds[k]) + 7;
        const unsigned m = NumberAt(s, 3);
        return m && *s != '0' && SameIgnoringCase(s + m, ".dat");
    }
    return false;
}

static void DeleteTree(char *path, unsigned len, unsigned cap) {
    if (len + 4 >= cap) return;
    if (!Wiped.root) Wiped.root = len;
    Copy(path + len, "\\*", 3);
    WIN32_FIND_DATAA found;
    int wide = 0;
    HANDLE h = vf2_long_find_first(path, &found, &wide);
    DWORD error = h == INVALID_HANDLE_VALUE ? GetLastError() : 0u;
    path[len] = 0;
    if (h == INVALID_HANDLE_VALUE) {
        if (!Absent(error)) LogFailed("Wipe: a folder could not be listed (nothing in it deleted)", path, error);
        return;
    }
    do {
        const char *name = found.cFileName;
        if (name[0] == '.' && (name[1] == 0 || (name[1] == '.' && name[2] == 0))) continue;
        if (found.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;   // a link: never followed or deleted
        bool dir = (found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
        if (dir && lstrcmpiA(name, "Backups") == 0) {
            if (len == Wiped.root) Wiped.backups = 1;   // the slot folder's own
            else Wiped.deeper = 1;
            continue;
        }
        if (!dir && IsPicture(name)) { ++Wiped.pictures; continue; }
        if (!dir && Wiped.shorter && len == Wiped.root) {
            if (vf1_route_wipe_keeps(name)) continue;      // the settings and the kinds' files: no wipe reaches them
            if (AsideLooksShort(name)) { ++Wiped.looks; continue; }
            if (IsAsideStatistics(name, "Statistics.")) { ++Wiped.stats; continue; }
        }
        if (!dir && AsideLooks(path, len, name)) { ++Wiped.looks; continue; }
        if (!dir && AsideStatistics(path, len, name)) { ++Wiped.stats; continue; }
        unsigned n = Length(name);
        if (len + 1 + n + 1 >= cap) continue;
        path[len] = '\\';
        Copy(path + len + 1, name, n + 1);
        if (dir) {
            DeleteTree(path, len + 1 + n, cap);
            if (!vf2_long_RemoveDirectory(path)) {        // a folder still holding something kept stays
                DWORD e = GetLastError();
                if (e != ERROR_DIR_NOT_EMPTY) LogFailed("Wipe: a folder could not be removed", path, e);
            }
        } else {
            if (found.dwFileAttributes & FILE_ATTRIBUTE_READONLY) vf2_long_SetFileAttributes(path, FILE_ATTRIBUTE_NORMAL);
            if (vf2_long_DeleteFile(path)) {
                ++Wiped.removed;
            } else {
                ++Wiped.failed;
                LogFailed("Wipe: a file could not be deleted (it is left as it is)", path, GetLastError());
            }
        }
        path[len] = 0;
    } while (vf2_long_find_next(h, &found, wide));
    FindClose(h);
}

// ---- never through a link
// DeleteTree skips every link inside the folder it is given, but not that folder: when the slot folder, or a folder
// above it up to the save folder ("Virtual Families 1 Patcher"), is a link, everything in the place the link names
// would go. The wipe is then refused and nothing is deleted. A link is FP's rule: a reparse point whose tag has the
// name-surrogate bit (a directory junction, a symbolic link); a OneDrive placeholder is a reparse point but not a
// link. The save folder itself is not asked about: it may be kept elsewhere through a link, and the patcher's own
// walks begin at it too. Asked with the wide calls in the \\?\ form, so a path past MAX_PATH is asked as it is.
static const DWORD kNameSurrogate = 0x20000000u;      // IsReparseTagNameSurrogate

// Whether the folder that is the first `n` characters of `path` is a link; one that cannot be asked about counts as
// one (it is never wiped).
static bool IsLinkFolder(const char *path, unsigned n) {
    wchar_t wide[VF2_LONG_ROOM];
    // "\\?\C:\..." or "\\?\UNC\server\share\...": the one shared long form (../common/long_path.h vf2_long_form)
    if (!vf2_long_form(path, n, wide, VF2_LONG_ROOM)) return true;
    DWORD a = GetFileAttributesW(wide);
    if (a == INVALID_FILE_ATTRIBUTES) return !Absent(GetLastError());   // not there: nothing to wipe through
    if (!(a & FILE_ATTRIBUTE_REPARSE_POINT)) return false;
    WIN32_FIND_DATAW found;
    HANDLE h = FindFirstFileW(wide, &found);           // the folder's own entry: its reparse tag in dwReserved0
    if (h == INVALID_HANDLE_VALUE) return true;
    FindClose(h);
    return (found.dwReserved0 & kNameSurrogate) != 0;
}

// The first link among the folders of `path` (`len` characters), from the folder itself up to, not including, the
// save folder (its first `keep` characters): that link's length, 0 when there is none.
static unsigned LinkOnTheWay(const char *path, unsigned len, unsigned keep) {
    unsigned end = len;
    while (end > keep) {
        if (IsLinkFolder(path, end)) return end;
        while (end > keep && path[end - 1] != '\\' && path[end - 1] != '/') --end;
        if (end > keep) --end;                         // the separator
    }
    return 0;
}

// The folder a wipe was last refused at (WipeFolder), for the log.
static char WipeRefusedAt[kLogsPathCap];

// The wipe of the folder `path` (`len` characters, the save folder its first `keep`): DeleteTree, or, when the folder
// or one above it is a link, nothing at all, with a line in vf1logs.log naming that folder (and Wiped.refused for the
// record). False when refused.
static bool WipeRefused(const char *path, unsigned len, unsigned keep) {
    unsigned link = LinkOnTheWay(path, len, keep);
    if (!link) return false;
    unsigned n = link < sizeof(WipeRefusedAt) ? link : (unsigned)sizeof(WipeRefusedAt) - 1;
    Copy(WipeRefusedAt, path, n);
    WipeRefusedAt[n] = 0;
    Wiped.refused = REFUSED_LINK;
    char line[sizeof(WipeRefusedAt) + 128];
    Text t;
    t.Init(line, sizeof(line));
    t.S("Wipe refused (nothing deleted): this folder is a link (a junction or a symbolic link) to another place: ")
        .S(WipeRefusedAt);
    Log(line);
    return true;
}

static bool WipeFolder(char *path, unsigned len, unsigned keep, unsigned cap) {
    if (WipeRefused(path, len, keep)) return false;
    DeleteTree(path, len, cap);
    return true;
}

// `readable` false: the slot's history could not be read whole, so an eviction in it may be missed: nothing is deleted.
static void WipeSlot(int slot, bool readable = true) {
    static char path[kLogsPathCap], shorter[kLogsPathCap];
    char folder[MAX_PATH];
    Text t, s;
    t.Init(path, sizeof(path));
    s.Init(shorter, sizeof(shorter));
    Zero(&Wiped, sizeof(Wiped));
    if (!SlotRoot(slot, t) || !SaveFolder(folder, sizeof(folder))) return;
    // SlotRoot: <save folder>Virtual Families 1 Patcher\Save <1-5>
    const unsigned keep = Length(folder) - 1;
    s.S(folder).S(VF1_ROUTE_SHORT).S("\\Save ").U((unsigned)slot);
    if (!readable) {
        Wiped.refused = REFUSED_UNREAD;
        Log("Wipe refused (nothing deleted): the slot's Family History could not be read whole");
    } else if (!WipeRefused(shorter, s.n, keep) && WipeFolder(path, t.n, keep, sizeof(path))) {
        Wiped.root = 0;
        Wiped.shorter = 1;
        WipeFolder(shorter, s.n, keep, sizeof(shorter));
    }
    HistoryForget();
    if (slot == Daily.slot) DailyForget();        // its Daily Changes file went with the folder
    ReleaseHeld(slot, false);                     // its waiting "Appearance changed" records went with its history
    ++VF1Logs_Status.wipes;
}

// What the last WipeSlot removed and kept, as a record's lines (the Start Over record; a new family's first record
// when an earlier family's files were there): "  Removed: <n> files (...)"; "  Kept: " with the Backups folder when
// the slot folder has one, else "a Backups folder" when only a deeper one was kept, "<k> pictures" (every kept
// picture) when any, and "<k> set-aside looks files" and "<k> set-aside statistics files" when any, joined with ", "
// and a last " and ", left out when nothing was kept; and
// "  Not removed: <f> files (in use or read-only)" when any could not be deleted, or "  Not removed: everything (...)"
// when the wipe was refused (WipeFolder: a link; WipeSlot: a history not read whole).
// The separator before the next of `parts` things the Kept line names (`said` of them named so far).
static void KeptNext(Text &t, unsigned &said, unsigned parts) {
    if (said) t.S(said + 1 == parts ? " and " : ", ");
    ++said;
}

static void WipedLines(Text &t) {
    t.S("  Removed: ").U(Wiped.removed).S(Wiped.removed == 1 ? " file" : " files")
        .S(" (the logs, the statistics, the data, and the Family Tree page and report)").NL();
    if (Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.looks || Wiped.stats) {
        const unsigned parts = (Wiped.backups || Wiped.deeper ? 1u : 0u) + (Wiped.pictures ? 1u : 0u) +
                               (Wiped.looks ? 1u : 0u) + (Wiped.stats ? 1u : 0u);
        unsigned said = 0;
        t.S("  Kept: ");
        if (Wiped.backups || Wiped.deeper) KeptNext(t, said, parts);
        if (Wiped.backups) t.S("the Backups folder");
        else if (Wiped.deeper) t.S("a Backups folder");
        if (Wiped.pictures) KeptNext(t, said, parts);
        if (Wiped.pictures) t.U(Wiped.pictures).S(Wiped.pictures == 1 ? " picture" : " pictures");
        if (Wiped.looks) KeptNext(t, said, parts);
        if (Wiped.looks) t.U(Wiped.looks).S(Wiped.looks == 1 ? " set-aside looks file" : " set-aside looks files");
        if (Wiped.stats) KeptNext(t, said, parts);
        if (Wiped.stats) t.U(Wiped.stats).S(Wiped.stats == 1 ? " set-aside statistics file" :
                                                               " set-aside statistics files");
        t.NL();
    }
    if (Wiped.failed) t.S("  Not removed: ").U(Wiped.failed).S(Wiped.failed == 1 ? " file" : " files")
                          .S(" (in use or read-only)").NL();
    if (Wiped.refused == REFUSED_UNREAD)
        t.S("  Not removed: everything (the slot's Family History could not be read whole)").NL();
    else if (Wiped.refused) t.S("  Not removed: everything (the slot's folder, or a folder above it, is a link to another "
                           "place: a junction or a symbolic link is never wiped through)").NL();
}

// ================================================================ the events
static int gInLoad;
// A pending Evict Family or Start Over is not kept in memory: the slot's own log says it (LastTurn), so it never
// reaches another slot and outlives the game being closed before the slot's next family is adopted.
static int gBoardingSchool;       // vf1fun's Boarding School is sending this slot's villager away (+1)
static int gInEvent;              // a Random Event's dialog is open
static char gEventTitle[256];     // the newest Random Event's title, as the player saw it
static const char *gEventKind = "Popup Event";

// ---- conception: the try-for-a-baby step's one Impregnate call; the father is the patriarch whose head and
// body the step passes (0x48EB99..0x48EBA8). Kept per mother for her births this session.
struct Conceived { int valid; char mother[28]; Person father; };
static Conceived Fathers[LOGS_HOUSEHOLD_SLOTS];
// How the conception came about, when a cheat made it (vf1fun.dll's Force Successful Pregnancy tells it, through
// VF1Logs_ConceptionHow, just before the game's Impregnate): written as the next Conception record's "How" line.
static char gConceptionHow[64];
// The father this DLL found for the conception in progress (from the step itself, before Impregnate runs), so the
// companions inside the same call (vf1last.dll) can ask for him: the mother's slot + 1 (0 none) and his villager.
static int gConceivingMother;
static const unsigned char *gConceivingFather;
// A couple pregnancy made by an event (vf1fun.dll's coming effect, owner items #8 and #9), told through
// VF1Logs_ConceptionPartner just before the event makes the carrier pregnant: the other parent's villager slot (-1:
// none told) and whether the couple's PARTNER carries (the carry roll gave the babies to the partner instead of the
// villager the event named). The game's own field keeps the constant "Joey"; the log names the real partner. Only
// for the conception in progress: ConceptionHook forgets it after the call, or when the call is not that conception's
// (it does not pass the partner's head and body), and the physiology pass forgets one no conception used.
static int gConceptionPartner = -1;
static int gPartnerCarries;

static void ForgetPartner() {
    gConceptionPartner = -1;
    gPartnerCarries = 0;
}

// A villager's name in a record line, or "(unknown)" when the villager is not known.
static Text &NameOr(Text &t, const Person &p, bool known) {
    return known ? t.Name(p.name, LOGS_VILLAGER_NAME_LEN) : t.S("(unknown)");
}

static void OnConception(const unsigned char *mother, const unsigned char *father) {
    int slot = CurrentSlot();
    if (!slot) return;
    Person m, f;
    Capture(mother, m);
    Capture(father, f);
    if (m.slot >= 0) {
        Conceived &c = Fathers[m.slot];
        c.valid = father != 0;
        Copy(c.mother, m.name, 28);
        c.father = f;
    }
    Text t;
    t.Init(Body, sizeof(Body));
    Member(t, "  ", "Mother", m, "Age at conception");
    if (father) Member(t, "  ", "Father", f, "Age at conception");
    else Field(t, "  ", "Father", "(unknown)");
    t.S("  Babies ").S(Word(LOGS_STR_NURSING)).S(": ").I(I32(mother, LOGS_VILLAGER_CARRIED)).NL();
    if (gConceptionHow[0]) Field(t, "  ", "How", gConceptionHow);
    Generation(t, Generations());
    // Who carries (the Virtual Villagers patcher's notes, word for word): the carrier is always the record's Mother
    // (the villager the game made pregnant, whatever their sex) and the partner its Father, so a man who carries, and
    // a couple's pregnancy in which the partner carries, each get a note naming both. Only an event's couple pregnancy
    // (its told partner is this conception's father) gets them.
    const bool male = m.sex == 0, event = gConceptionPartner >= 0;
    if (gPartnerCarries) {
        t.S("  Note: The partner carries (").Name(m.name, LOGS_VILLAGER_NAME_LEN).S(" carries the babies instead of ");
        NameOr(t, f, father != 0).S("; ").Name(m.name, LOGS_VILLAGER_NAME_LEN).S(" is named as the Mother)").NL();
    } else if (male && event) {
        t.S("  Note: Carried by ").Name(m.name, LOGS_VILLAGER_NAME_LEN).S(", who is male (named as the Mother; ");
        NameOr(t, f, father != 0).S(" is named as the Father)").NL();
    }
    if (gPartnerCarries && male) t.S("  Note: ").Name(m.name, LOGS_VILLAGER_NAME_LEN).S(", who carries, is male").NL();
    Write(slot, "Conception", Body);
}

// ---- births: what the physiology pass delivered
struct PassState {
    int reserved[3];
    int pregnant[LOGS_HOUSEHOLD_SLOTS];
    unsigned char present[LOGS_HOUSEHOLD_SLOTS];
};
static PassState Before;

static void SnapshotPass(PassState &s) {
    const unsigned char *gs = GameState();
    for (int k = 0; k < 3; ++k) s.reserved[k] = gs ? I32(gs, LOGS_GAME_STATE_RESERVED_BABY + 4u * (unsigned)k) : -1;
    for (int i = 0; i < (int)LOGS_HOUSEHOLD_SLOTS; ++i) {
        const unsigned char *v = Villager(i);
        s.pregnant[i] = I32(v, LOGS_VILLAGER_PREGNANT);
        s.present[i] = v[LOGS_VILLAGER_PRESENT];
    }
}

// The father: the one this session saw at the conception, else the current generation's other parent whose
// head and body are the ones the game kept at conception (Impregnate stores the patriarch's head and body it is
// given at +0x2AD0 / +0x2ACC; the name it is given is the constant "Joey"). False when neither is known.
static bool Father(const Person &mother, Person &out) {
    Zero(&out, sizeof(out));
    if (mother.slot >= 0 && Fathers[mother.slot].valid && SameText(Fathers[mother.slot].mother, mother.name, 28)) {
        out = Fathers[mother.slot].father;
        return true;
    }
    unsigned char *rec = Record(Generations());
    const unsigned char *m = Villager(mother.slot);
    if (!rec || !m) return false;
    for (int k = 0; k < 2; ++k) {
        unsigned char *peep = Peep(rec, k);
        unsigned char *other = Peep(rec, 1 - k);
        if (!peep[LOGS_PEEP_VALID] || !SameText((const char *)peep, mother.name, 25) || !other[LOGS_PEEP_VALID]) continue;
        if (I32(other, LOGS_PEEP_HEAD) != I32(m, LOGS_VILLAGER_FATHER_HEAD) ||
            I32(other, LOGS_PEEP_BODY) != I32(m, LOGS_VILLAGER_FATHER_BODY)) return false;
        Copy(out.name, other, 25);
        out.sex = I32(other, LOGS_PEEP_GENDER);
        out.head = I32(other, LOGS_PEEP_HEAD);
        out.body = I32(other, LOGS_PEEP_BODY);
        return true;
    }
    return false;
}

// The baby's skin tone (Skin Tones, vf1skin.dll: rolled at the conception), for the Birth record's "Skin tone" line
// (the Virtual Villagers patcher's BIRTH_LINE); 0 when Skin Tones is not in the game.
typedef int (__cdecl *SkinGetFn)(int slot, int *tone, int *birth);
static int BabySkinTone(int slot) {
    HMODULE skin = GetModuleHandleW(L"vf1skin.dll");
    SkinGetFn get = skin ? (SkinGetFn)GetProcAddress(skin, "VF1Skin_Get") : 0;
    int tone = 0, birth = 0;
    return get && get(slot, &tone, &birth) ? tone : 0;
}

static const char *SkinToneName(int tone);

// A person's "Skin tone" line in the record that tells of their arrival (an adoption, a marriage, a founder: the owner,
// 2026-12-07, random new people get a random tone); nothing when Skin Tones is not in the game. Asking may be the first
// time vf1skin.dll sees them, when it would tell the log of their first tone (VF1Logs_Event EV_FIRST_TONE): the line
// here says it, so that is not written too (and the record being built is not written over).
static bool gAskingSkin;
static void SkinLine(Text &t, const char *indent, int who) {
    if (who < 0) return;
    gAskingSkin = true;
    const int tone = BabySkinTone(who);
    gAskingSkin = false;
    if (tone) Field(t, indent, "Skin tone", SkinToneName(tone));
}

static const unsigned kVillagerLikes = 0x13620;      // InitTwin's copy 0x4853A1..0x4853F2

// A multiple birth's Twins and triplets outcome (vf1skin.dll's TWINS_*), for the Birth record; 0 when not known.
typedef int (__cdecl *SkinTwinsFn)(int slot);
static const char *TwinsOutcomeName(int slot) {
    HMODULE skin = GetModuleHandleW(L"vf1skin.dll");
    SkinTwinsFn twins = skin ? (SkinTwinsFn)GetProcAddress(skin, "VF1Skin_TwinsOutcome") : 0;
    const int outcome = twins ? twins(slot) : 0;
    return outcome == 1 ? "Same tone" : outcome == 2 ? "Each inherits from the parents" : outcome == 3 ? "Each random" : 0;
}

// "Identical to Ann; fraternal to Bob": a baby of a birth with Fraternal Twins/Triplets, for its Birth record; nothing
// when every baby of the birth is alike, as the game's own twins are (the record is then as it always was).
static void AlikeLine(Text &t, const int *born, int n, int i) {
    bool alike[3] = { false, false, false }, mixed = false;
    for (int j = 0; j < n; ++j) {
        alike[j] = BabiesAlike(Villager(born[i]), Villager(born[j]), LOGS_VILLAGER_GENDER, LOGS_VILLAGER_HEAD,
                               LOGS_VILLAGER_BODY, kVillagerLikes);
        if (!BabiesAlike(Villager(born[0]), Villager(born[j]), LOGS_VILLAGER_GENDER, LOGS_VILLAGER_HEAD,
                         LOGS_VILLAGER_BODY, kVillagerLikes)) mixed = true;
    }
    if (!mixed) return;
    t.S("  Birth type: ");
    bool any = false;
    for (int pass = 0; pass < 2; ++pass) {
        bool begun = false;
        for (int j = 0; j < n; ++j) {
            if (j == i || alike[j] != (pass == 0)) continue;
            Person o;
            Capture(Villager(born[j]), o);
            if (begun) t.S(" and ");
            else t.S(pass == 0 ? "Identical to " : any ? "; fraternal to " : "Fraternal to ");
            t.Name(o.name, 25);
            begun = any = true;
        }
    }
    t.NL();
}

static void OnBirths(int mother) {
    int slot = CurrentSlot();
    const unsigned char *gs = GameState();
    if (!slot || !gs) return;
    int born[3], n = 0;
    for (int k = 0; k < 3; ++k) {
        int b = Before.reserved[k];
        if (b < 0 || b >= (int)LOGS_HOUSEHOLD_SLOTS || b == mother) continue;
        if (I32(gs, LOGS_GAME_STATE_RESERVED_BABY + 4u * (unsigned)k) != -1) continue;
        if (Before.present[b] || !Villager(b)[LOGS_VILLAGER_PRESENT]) continue;
        born[n++] = b;
    }
    if (!n) return;
    Person m, f;
    Capture(Villager(mother), m);
    bool known = Father(m, f);
    if (m.slot >= 0) Fathers[m.slot].valid = 0;
    // Parents by their sex (the Virtual Villagers patcher's parents_follow_sex): a man who carried a woman's baby is the
    // child's Father and she its Mother, each with their own name, head and body, and the record says who carried (its
    // CARRIED_BY_FATHER_FORMAT, which a reader pairing the carrier's Conception with this Birth looks for). Two of one
    // sex, or a partner not known, keep the carrier as the Mother, as the game recorded it.
    const bool bySex = known && m.sex == 0 && f.sex == 1;
    const Person &mo = bySex ? f : m, &fa = bySex ? m : f;
    for (int i = 0; i < n; ++i) {
        Person c;
        Capture(Villager(born[i]), c);
        Text t;
        t.Init(Body, sizeof(Body));
        t.S("  Child: ").Name(c.name, 25).NL();
        t.S("    Sex: ").S(SexWord(c.sex)).NL().S("    Head: ").I(c.head).NL().S("    Body: ").I(c.body).NL();
        if (int tone = BabySkinTone(born[i])) Field(t, "    ", "Skin tone", SkinToneName(tone));
        t.S("  Mother: ").Name(mo.name, 25).NL().S("    Head: ").I(mo.head).NL().S("    Body: ").I(mo.body).NL();
        if (known) t.S("  Father: ").Name(fa.name, 25).NL().S("    Head: ").I(fa.head).NL().S("    Body: ").I(fa.body).NL();
        else Field(t, "  ", "Father", "(unknown)");
        Field(t, "  ", "Born as", n == 1 ? "Single birth" : n == 2 ? "Twin" : "Triplet");
        if (n > 1) AlikeLine(t, born, n, i);
        if (const char *twins = n > 1 ? TwinsOutcomeName(born[i]) : 0) Field(t, "  ", "Twins and triplets skin tone", twins);
        Generation(t, Generations());
        if (bySex) {
            t.S("  Note: Carried by ").Name(m.name, 25).S(", who is male (named as the Father; ").Name(f.name, 25)
                .S(" is named as the Mother)").NL();
        }
        Write(slot, "Birth", Body);
    }
}

// ---- deaths (each caller sets the villager's present byte to 0 right after, so each death is reported once)
// A family member whose health the Fun Patcher set to 0 (the Story page's Set exact values, VF1Logs_Values): their
// death, when the game reports it, says how ("How: Set exact values"). Per slot, checked with the name.
struct DeathCause { char name[28]; char how[64]; };
static DeathCause DeathHow[LOGS_HOUSEHOLD_SLOTS];

// Babies lost with their mother (the Virtual Villagers patcher's cod_lost.inc lost_line): a mother who dies while
// expecting keeps her pregnancy field (+2AF8h) set, since its only write of 0 is the delivery inside the physiology
// pass (0x48C2EE), which runs for the living only; so her babies are never born, and her Death record says so. How
// many she carried (+2AFCh: 1, 2 or 3; any other value is one baby), or 0 when she was not expecting.
static int LostBabies(const unsigned char *v) {
    if (!v || !I32(v, LOGS_VILLAGER_PREGNANT)) return 0;
    const int carried = I32(v, LOGS_VILLAGER_CARRIED);
    return carried == 2 || carried == 3 ? carried : 1;
}

static void ReportDeathHook(ReportDeathFn next, void *tree, void *villager) {
    const unsigned char *v = (const unsigned char *)villager;
    Person p;
    Capture(v, p);
    bool dead = v && I32(v, LOGS_VILLAGER_HEALTH) <= 0;
    int cause = v ? I32(v, LOGS_VILLAGER_CAUSE) : -1;
    const int lost = LostBabies(v);                    // read before the game's own ReportDeath runs
    int role = TreeRole(p);
    int gen = Generations();
    char widowed[28];
    widowed[0] = 0;
    if (dead && (role == 0 || role == 1)) {            // the other parent, alive, is left with no spouse
        unsigned char *rec = Record(gen);
        unsigned char *other = rec ? Peep(rec, 1 - role) : 0;
        if (other && other[LOGS_PEEP_VALID] && I32(other, LOGS_PEEP_SLOT) != -1) {
            Copy(widowed, other, 25);
            widowed[25] = 0;
        }
    }
    // The babies' father, as their Birth record would name him, while the tree still holds him (the game's own
    // ReportDeath may take the dead parent's place).
    Person father;
    Zero(&father, sizeof(father));
    const bool fatherKnown = dead && lost && Father(p, father);
    next(tree, villager);
    int slot = CurrentSlot();
    if (!dead || p.slot < 0 || !slot) return;
    Text t;
    t.Init(Body, sizeof(Body));
    t.S("  Name: ").Name(p.name, 25).NL();
    t.S("  Age at death: ").U(Years(p.age)).NL();
    t.S("  Sex: ").S(SexWord(p.sex)).NL();
    Field(t, "  ", "Cause of death", CauseWord(cause));
    DeathCause &why = DeathHow[p.slot];
    if (why.how[0] && SameText(why.name, p.name, 28)) Field(t, "  ", "How", why.how);
    why.how[0] = why.name[0] = 0;
    if (lost)
        t.S("  ").S(Word(LOGS_STR_NURSING)).S(": yes, ").I(lost).S(lost == 1 ? " baby" : " babies")
            .S(" (never born: lost with their mother)").NL();
    t.S("  Head: ").I(p.head).NL().S("  Body: ").I(p.body).NL();
    Field(t, "  ", "Family role", RoleText(role));
    Generation(t, gen);
    if (widowed[0]) t.S("  Current spouse of ").Name(widowed, 25).S(": (none)").NL();
    Write(slot, "Death", Body);
    if (!lost) return;
    // ... and a "Lost before birth" record after it (the Virtual Villagers patcher's cod_lost.inc lost_record): the
    // mother, the father, the babies and what happened. The babies get no record of their own.
    Fathers[p.slot].valid = 0;
    t.Init(Body, sizeof(Body));
    t.S("  Mother: ").Name(p.name, 25).NL().S("    Head: ").I(p.head).NL().S("    Body: ").I(p.body).NL();
    if (fatherKnown)
        t.S("  Father: ").Name(father.name, 25).NL().S("    Head: ").I(father.head).NL().S("    Body: ").I(father.body)
            .NL();
    else Field(t, "  ", "Father", "(unknown)");
    t.S("  Babies ").S(Word(LOGS_STR_NURSING)).S(": ").I(lost).NL();
    Field(t, "  ", "What happened", "the mother died while nursing; never born");
    Generation(t, gen);
    Write(slot, "Lost before birth", Body);
}

// ---- marriage and remarriage (UpdateParents: the one it writes into the record's second parent married in)
static void OnMarriage(const Person &head, const Person &spouse, int gen) {
    int slot = CurrentSlot();
    if (!slot) return;
    static char earlier[kNameBytes];
    char how[12];
    bool again = EarlierSpouse(slot, gen, head.name, earlier, how);
    Text t;
    t.Init(Body, sizeof(Body));
    Member(t, "  ", "Family member", head, "Age");
    Member(t, "  ", "Married", spouse, "Age");
    SkinLine(t, "    ", spouse.slot);
    if (again) {
        t.S("  Remarried: yes").NL().S("  Earlier spouse: ").Utf8(earlier, kNameBytes);
        if (how[0]) t.S(" (").S(how).S(")");
        t.NL();
    }
    t.S("  Current spouse of ").Name(head.name, 25).S(": ").Name(spouse.name, 25).NL();
    Generation(t, gen);
    Write(slot, "Marriage", Body);
}

// ---- a generation begins: a new family, Next Generation (the heir chosen), Adopt New Person
static void OnGeneration(const unsigned char *v, int peep, int before) {
    int slot = CurrentSlot();
    if (!slot || !v) return;
    Person p;
    Capture(v, p);
    const char *how;
    bool evicted = false, cleared = false;
    if (before == 0) {
        bool whole;
        int turn = LastTurn(slot, whole);
        if (turn == TURN_EVICTED) {
            how = "Founder (after the eviction)";    // the evicted family's records stay; this family's follow
            evicted = true;
        } else {
            // A brand-new family in this slot (a new game, or after Start Over): the folder is the new family's.
            // After Start Over its own record (written then, with its date) opens the new log.
            WipeSlot(slot, whole);
            // an earlier family's files (not after Start Over, whose own record already says what went): said
            cleared = turn != TURN_STARTED_OVER && (Wiped.removed || Wiped.failed || Wiped.refused);
            char path[kLogsPathCap];
            bool gone = HistoryFile(slot, 1, path, sizeof(path)) && !Exists(path);   // else the record is still in it
            CreateLog(slot);
            if (turn == TURN_STARTED_OVER && KeptLength && gone && Append(path, Kept, KeptLength))
                ++VF1Logs_Status.records;
            how = "Founder (adopted and started the family)";
        }
    } else {
        how = peep < 0 ? "Adopt New Person" : "Heir (inherited the house)";
    }
    Text t;
    t.Init(Body, sizeof(Body));
    Self(t, p, "Age");
    if (before == 0 || peep < 0) SkinLine(t, "  ", p.slot);     // a founder, Adopt New Person: someone new
    Field(t, "  ", "How", how);
    if (cleared) WipedLines(t);
    Generation(t, Generations());
    if (evicted)            // the heading counts every Generation record in the log, the evicted family's too
        t.S("  Note: Generation 1 of the family after the eviction (the records before Evict Family are the family "
            "that left)").NL();
    Write(slot, before && peep >= 0 ? Word(LOGS_STR_NEW_GENERATION) : "Generation", Body);
}

// ---- leaving home: at 19 (the game's own picture caption, "{name} is going to college!"), The Talent Scout,
// the patcher's Boarding School
static void OnLeftHome(const unsigned char *v, unsigned from) {
    int slot = CurrentSlot();
    if (!slot || !v) return;
    Person p;
    Capture(v, p);
    Text t;
    t.Init(Body, sizeof(Body));
    Self(t, p, "Age");
    t.S("  What happened: ");
    if (from == LOGS_LEFT_HOME_AT_19) {
        for (const char *s = Word(LOGS_STR_COLLEGE_TITLE); *s;) {
            if (StartsWith(s, "{name}")) { t.Name(p.name, 25); s += 6; }
            else { char c[2] = { *s++, 0 }; t.S(c); }
        }
    } else if (from == LOGS_LEFT_HOME_TALENT_SCOUT) {
        t.S("Left home with ").Name(gInEvent ? gEventTitle : "The Talent Scout", 200).S(" (").S(gEventKind).S(")");
    } else if (gBoardingSchool == p.slot + 1) {
        t.S("Sent to Boarding School");
    } else {
        t.S("Left home");
    }
    t.NL();
    Generation(t, Generations());
    Write(slot, "Left Home", Body);
}

// ---- the Random Events (an Email Event or a Popup Event), and who joined or left the house with them
struct HouseMember { unsigned char present; Person p; };
static HouseMember Household[LOGS_HOUSEHOLD_SLOTS];

static void SnapshotHousehold(HouseMember *h) {
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        h[s].present = v[LOGS_VILLAGER_PRESENT];
        Capture(v, h[s].p);
    }
}

// VV's "Arrived" record: a family member who joined the family from outside.
static void Arrived(int slot, const Person &c, const char *how, const Person *a, const Person *b) {
    Text t;
    t.Init(Body, sizeof(Body));
    Self(t, c, "Age at arrival");
    SkinLine(t, "  ", c.slot);
    Field(t, "  ", "How", how);
    if (a) {
        t.S("  Parents:").NL();
        const Person *both[2] = { a, b };
        for (int k = 0; k < 2; ++k) {
            const Person *q = both[k];
            if (!q || q->slot < 0 || (k == 1 && b->slot == a->slot)) continue;
            t.S("    ").S(q->sex == 1 ? "Mother" : "Father").S(": ").Name(q->name, 25).NL();
            t.S("      Head: ").I(q->head).NL().S("      Body: ").I(q->body).NL();
        }
    }
    Field(t, "  ", "Family role", RoleText(TreeRole(c)));
    Generation(t, Generations());
    Write(slot, "Arrived", Body);
}

static void OnEvent() {
    int slot = CurrentSlot();
    if (!slot) return;
    char how[300];
    Text h;
    h.Init(how, sizeof(how));
    h.S("Adopted (").S(gEventKind).S(": ").Name(gEventTitle, 200).S(")");
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        if (!Household[s].present && v[LOGS_VILLAGER_PRESENT]) {
            Person now;
            Capture(v, now);
            Arrived(slot, now, how, 0, 0);
        } else if (Household[s].present && !v[LOGS_VILLAGER_PRESENT]) {
            Text t;
            t.Init(Body, sizeof(Body));
            Self(t, Household[s].p, "Age");
            t.S("  What happened: Left the house (").S(gEventKind).S(": ").Name(gEventTitle, 200).S(")").NL();
            Generation(t, Generations());
            Write(slot, "Left Home", Body);
        }
    }
}

// The stock events and choices whose own code, every branch of it, changes nothing the log does not compare: what the
// dialog calls for them (the result text +0x2C, the choice +0x38, ImpactGame +0x30 / +0x34) is a plain ret, or changes
// only the money (AdjustMoney 0x422740: the money, its sound, and the money-earned counters only when it rises), the
// food (0x4221B0, 0x422160) or the event's own amount (+8). Read in the vanilla disassembly; docs/FAMILY_HISTORY.md
// has the table. Bit 1 is choice A (or an event with no choices), bit 2 choice B. Any other event or choice (an
// item, the yard, an illness, a villager's animation, a later event's flag, career progress...) never says
// "(no effect)": its own record, or nothing, is what the log knows.
static const unsigned char kNoEffect[72] = {
    /*  0 */ 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    /* 10 */ 0, 0, 1, 1, 1, 1, 1, 1, 1, 0,       // 12..18: ImpactGame is a plain ret
    /* 20 */ 0, 0, 1, 1, 1, 0, 0, 1, 1, 1,       // 22, 23, 24, 27, 34, 45: + the amount; 28, 29, 30, 36, 46: - it
    /* 30 */ 1, 0, 0, 0, 1, 0, 1, 0, 0, 0,
    /* 40 */ 0, 0, 0, 0, 0, 1, 1, 0, 0, 2,
    /* 50 */ 2, 2, 2, 2, 3, 3, 2, 0, 2, 3,       // 54 A food, 55 and 59 money; the B choices are a plain ret
    /* 60 */ 0, 0, 2, 0, 1, 2, 3, 2, 0, 2,       // 64 A a plain ret (B is not); 66 A money and food
    /* 70 */ 2, 3,                               // 71 A money and food
};

// The event's number (1..71) in the game's own list, 0 when it is none of them.
static int EventNumber(const void *event) {
    for (int n = 1; event && n <= (int)LOGS_EVENT_COUNT; ++n)
        if (*(void *const *)(LOGS_ISLAND_EVENTS + 4u * (unsigned)n) == event) return n;
    return 0;
}

static bool NoEffectProven(int number, int choice) {
    if (number < 1 || number > (int)LOGS_EVENT_COUNT) return false;
    return (kNoEffect[number] & (choice == 1 ? 2 : choice <= 0 ? 1 : 0)) != 0;
}

// Whether OnEvent will write a record: somebody came into the house or left it since SnapshotHousehold.
static bool HouseholdChanged() {
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s)
        if ((Household[s].present != 0) != (Villager(s)[LOGS_VILLAGER_PRESENT] != 0)) return true;
    return false;
}

// ---- what a Random Event changed: the money, the food and each family member's age, health, happiness, energy and
// fed, before its dialog and after it (the game is held while the dialog is up: DoModal runs with "update the
// parent" 0, so only the event's own ImpactGame changes them). The same five values VF1Logs_Values writes.
// Money is CMoney+0 (a float) at 0x50C60C and food the int at 0x50C550, as vf1fun.dll reads them (vf1fun.cpp);
// happiness, energy and hunger are CVillagerState +0x38, +0x34 and +0x40 (fed is 100 - hunger, the Detail screen's bar).
static float *const kMoney = (float *)LOGS_MONEY;
static int *const kFood = (int *)LOGS_FOOD;
enum { VAL_AGE, VAL_HEALTH, VAL_HAPPINESS, VAL_ENERGY, VAL_FED, VAL_COUNT };
static const char *const kValueNames[VAL_COUNT] = { "Age", "Health", "Happiness", "Energy", "Fed" };

static void ValuesOf(const unsigned char *v, int out[VAL_COUNT]) {
    const unsigned char *state = v + LOGS_VILLAGER_STATE;
    out[VAL_AGE] = I32(v, LOGS_VILLAGER_AGE);
    out[VAL_HEALTH] = I32(state, 0x0C);
    out[VAL_HAPPINESS] = I32(state, 0x38);
    out[VAL_ENERGY] = I32(state, 0x34);
    out[VAL_FED] = 100 - I32(state, 0x40);
}

// A value as the log writes it: the age in years (as the Details screen shows it), the rest as they are.
static int Shown(int field, int value) { return field == VAL_AGE ? (int)Years(value) : value; }

struct EventSnap {
    int money, food;
    struct { unsigned char present; char name[28]; int v[VAL_COUNT]; } p[LOGS_HOUSEHOLD_SLOTS];
};
static EventSnap EventBefore;

static void SnapshotEvent(EventSnap &s) {
    s.money = (int)*kMoney;
    s.food = *kFood;
    for (int i = 0; i < (int)LOGS_HOUSEHOLD_SLOTS; ++i) {
        const unsigned char *v = Villager(i);
        s.p[i].present = v[LOGS_VILLAGER_PRESENT];
        Copy(s.p[i].name, v + LOGS_VILLAGER_NAME, LOGS_VILLAGER_NAME_LEN);
        s.p[i].name[LOGS_VILLAGER_NAME_LEN] = 0;
        ValuesOf(v, s.p[i].v);
    }
}

// "  Effect: ..." lines for what changed since `before` (a family member who came or went is their own record).
static void EffectLines(Text &t, const EventSnap &before) {
    int money = (int)*kMoney;
    if (money != before.money) t.S("  Effect: Money: $").I(before.money).S(" -> $").I(money).NL();
    if (*kFood != before.food) t.S("  Effect: Food: ").I(before.food).S(" -> ").I(*kFood).NL();
    for (int i = 0; i < (int)LOGS_HOUSEHOLD_SLOTS; ++i) {
        const unsigned char *v = Villager(i);
        if (!before.p[i].present || !v[LOGS_VILLAGER_PRESENT] ||
            !SameText(before.p[i].name, (const char *)(v + LOGS_VILLAGER_NAME), 25)) continue;
        int now[VAL_COUNT];
        ValuesOf(v, now);
        for (int f = 0; f < VAL_COUNT; ++f) {
            int a = Shown(f, before.p[i].v[f]), b = Shown(f, now[f]);
            if (a == b) continue;
            t.S("  Effect: ").Name(before.p[i].name, 25).S(": ").S(kValueNames[f]).S(" ").I(a).S(" -> ").I(b).NL();
        }
    }
}

// ---- careers: CVillagerSkills at villager +0x2B6C (id, -1 for none; level 0 Beginner .. 7 Master), as vf1fun.dll
// reads them (vf1fun.cpp, services.inc). A career's name is the executable's string 0x112 + id and its level's
// 0x1C1 + level (patcher/vf1_family_tree.py writes them the same way).
// The game changes a career from many places (work, items, events, coming of age), and AdvanceCareer is called up to
// 20 times for one of them (0x4178EE, 0x443705), so the log does not hook it: it keeps what each family member's
// career was and writes one "Career changed" record when it is different -- after the physiology pass, around a
// Random Event's dialog (How: the event) and after the Fun Patcher's own changes (How: what it did).
static const unsigned kVillagerCareer = LOGS_VILLAGER_CAREER;
static const int kStrCareer = 0x112, kStrCareerLevel = 0x1C1, kCareers = 108, kCareerLevels = 8;
struct CareerSeen { int valid; char name[28]; int id, level; };
static CareerSeen Careers[LOGS_HOUSEHOLD_SLOTS];

static void CareerText(Text &t, int id, int level) {
    if (id < 0) { t.S("(none)"); return; }
    if (id < kCareers) t.S(Word(kStrCareer + id)); else t.S("Career ").I(id);
    t.S(", ");
    if (level >= 0 && level < kCareerLevels) t.S(Word(kStrCareerLevel + level)); else t.S("Level ").I(level);
}

// Compares every family member at home (only `who`, when it is 0..29) with what was seen, and writes a record for
// each one whose career changed (when `log`), with "How: <how>" when `how` is given. Somebody new in a slot (a birth,
// a load, an arrival) is only seen.
static void SeeCareers(int who, bool log, const char *how) {
    int slot = CurrentSlot();
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        if (who >= 0 && s != who) continue;
        const unsigned char *v = Villager(s);
        CareerSeen &c = Careers[s];
        if (!v[LOGS_VILLAGER_PRESENT] || I32(v, LOGS_VILLAGER_HEALTH) <= 0) { c.valid = 0; continue; }
        int id = I32(v, kVillagerCareer), level = I32(v, kVillagerCareer + 4);
        if (!c.valid || !SameText(c.name, (const char *)(v + LOGS_VILLAGER_NAME), 25)) {
            c.valid = 1;
            Copy(c.name, v + LOGS_VILLAGER_NAME, LOGS_VILLAGER_NAME_LEN);
            c.name[LOGS_VILLAGER_NAME_LEN] = 0;
            c.id = id;
            c.level = level;
            continue;
        }
        if (c.id == id && (id < 0 || c.level == level)) continue;
        if (log && slot && !gInLoad) {
            Person p;
            Capture(v, p);
            Text t;
            t.Init(Body, sizeof(Body));
            Self(t, p, "Age");
            t.S("  Old career: "); CareerText(t, c.id, c.level); t.NL();
            t.S("  New career: "); CareerText(t, id, level); t.NL();
            if (how && how[0]) Field(t, "  ", "How", how);
            Generation(t, Generations());
            Write(slot, "Career changed", Body);
        }
        c.id = id;
        c.level = level;
    }
}

static void ForgetCareers() { Zero(Careers, sizeof(Careers)); }

// Whether SeeCareers would write a "Career changed" record now (the same test, nothing written or kept).
static bool CareersChanged() {
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        const CareerSeen &c = Careers[s];
        if (!v[LOGS_VILLAGER_PRESENT] || I32(v, LOGS_VILLAGER_HEALTH) <= 0) continue;
        if (!c.valid || !SameText(c.name, (const char *)(v + LOGS_VILLAGER_NAME), 25)) continue;
        int id = I32(v, kVillagerCareer), level = I32(v, kVillagerCareer + 4);
        if (!(c.id == id && (id < 0 || c.level == level))) return true;
    }
    return false;
}

// A Random Event record: its kind and title, the choice (-1 none), then any further lines (`extra`, already laid out).
static void EventRecord(int slot, const char *kind, const char *title, int choice, const char *extra = 0) {
    Text t;
    t.Init(Body, sizeof(Body));
    t.S("  ").S(kind).S(": ").Name(title, 200).NL();
    if (choice >= 0) t.S("  Choice: ").S(choice ? "B" : "A").NL();
    if (extra) t.S(extra);
    Generation(t, Generations());
    Write(slot, "Random Event", Body);
}

// ---- vf1fun's More Events (its own popups, not the game's dialog): each one is a Random Event record, as the game's
// own events are, with its kind, its English title and the choice (0 A, 1 B; -1 for an event with no choices). It
// also becomes the newest event, so a Pick an Event record written after it names it.
extern "C" __declspec(dllexport) void __cdecl VF1Logs_RandomEvent(int email, const char *title, int choice) {
    if (!VF1Logs_Status.installed || !title) return;
    Text t;
    t.Init(gEventTitle, sizeof(gEventTitle));
    t.Name(title, sizeof(gEventTitle) - 1);
    gEventKind = email ? "Email Event" : "Popup Event";
    int slot = CurrentSlot();
    if (slot && !gInLoad) EventRecord(slot, gEventKind, gEventTitle, choice);
}

// ---- vf1fun's own family changes (VF1Logs_Event)
enum { EV_DIVORCE = 1, EV_EVICT = 2, EV_SPAWN_CHILD = 3, EV_ADOPT_CHILD = 4, EV_ROLL_DICE = 5, EV_BOARDING_SCHOOL = 6,
       EV_REVIVED = 7, EV_APPEARANCE = 8, EV_PICK_EVENT = 9, EV_FIRST_TONE = 10 };

// A skin tone as the log writes it (vf1skin.dll's names; 15, or none, is Default/Base Game: the game's own skin).
static const char *SkinToneName(int tone) {
    static const char *const names[10] = { "Porcelain", "Fair", "Light golden", "Light olive", "Copper", "Warm brown",
                                           "Medium brown", "Deep brown", "Dark", "Ebony" };
    return tone >= 1 && tone <= 10 ? names[tone - 1] : "Default/Base Game";
}

extern "C" __declspec(dllexport) void __cdecl VF1Logs_Event(int kind, int who, int a, int b) {
    if (!VF1Logs_Status.installed) return;
    if (kind == EV_FIRST_TONE && gAskingSkin) return;      // an arrival record being written names the tone (SkinLine)
    int slot = CurrentSlot();
    if (!slot) return;
    Person p, pa, pb;
    Capture(Villager(who), p);
    Capture(Villager(a), pa);
    Capture(Villager(b), pb);
    Text t;
    t.Init(Body, sizeof(Body));
    if (kind == EV_DIVORCE && p.slot >= 0) {
        // Before the spouse leaves: the record still holds the generation's other parent. Divorce Spouse takes
        // parent 2 whenever that villager lives, so a widowed parent 2 (parent 1 died with children: the
        // game keeps parent 1 with slot -1) can be divorced too; then nobody living is left behind.
        unsigned char *rec = Record(Generations());
        unsigned char *head = rec ? Peep(rec, 0) : 0;
        bool known = head && head[LOGS_PEEP_VALID];
        const unsigned char *hv = known ? Villager(I32(head, LOGS_PEEP_SLOT)) : 0;
        bool living = hv && hv[LOGS_VILLAGER_PRESENT] && I32(hv, LOGS_VILLAGER_HEALTH) > 0 &&
                      SameText((const char *)head, (const char *)(hv + LOGS_VILLAGER_NAME), 25);
        if (living) {
            t.S("  Family member: ").Name((const char *)head, 25).NL();
            t.S("    Sex: ").S(SexWord(I32(head, LOGS_PEEP_GENDER))).NL();
            t.S("    Head: ").I(I32(head, LOGS_PEEP_HEAD)).NL().S("    Body: ").I(I32(head, LOGS_PEEP_BODY)).NL();
        } else {
            Field(t, "  ", "Family member", known ? "(none)" : "(unknown)");
        }
        Member(t, "  ", "Divorced", p, "Age");
        Field(t, "  ", "How", "Divorce Spouse");
        if (living) t.S("  Current spouse of ").Name((const char *)head, 25).S(": (none)").NL();
        Generation(t, Generations());
        Write(slot, "Divorce", Body);
    } else if (kind == EV_EVICT) {
        t.S("  Family members:");
        bool any = false;
        for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
            unsigned char *v = Villager(s);
            if (!v[LOGS_VILLAGER_PRESENT] || I32(v, LOGS_VILLAGER_HEALTH) <= 0) continue;
            t.S(any ? ", " : " ").Name((const char *)(v + LOGS_VILLAGER_NAME), LOGS_VILLAGER_NAME_LEN);
            any = true;
        }
        if (!any) t.S(" (none)");
        t.NL();
        Generation(t, Generations());
        Write(slot, "Evict Family", Body);       // the slot's next family reads it there (LastTurn)
    } else if (kind == EV_SPAWN_CHILD && p.slot >= 0) {
        Arrived(slot, p, "Spawn Child", &pa, &pb);
    } else if (kind == EV_ADOPT_CHILD && p.slot >= 0) {
        Arrived(slot, p, "Adopted (Adopt Outside Child)", 0, 0);
    } else if (kind == EV_ROLL_DICE) {
        t.S("  Cost: $").I(a).NL();
        t.S("  ").S(gEventKind).S(": ").Name(gEventTitle[0] ? gEventTitle : "(none)", 200).NL();
        Generation(t, Generations());
        Write(slot, "Roll the Dice", Body);
    } else if (kind == EV_PICK_EVENT) {
        // vf1fun's Pick an Event, after the event it fired (its own record, Random Event N, is already written). `a` < 0:
        // no Cost line (vf1fun's own "Purchase made" record holds the price, so it is never written twice).
        if (a >= 0) t.S("  Cost: $").I(a).NL();
        t.S("  ").S(gEventKind).S(": ").Name(gEventTitle[0] ? gEventTitle : "(none)", 200).NL();
        Generation(t, Generations());
        Write(slot, "Pick an Event", Body);
    } else if (kind == EV_REVIVED && p.slot >= 0) {
        // vf1fun's Revive a Family Member (vf1revive.dll): `a` the age at death in age units, `b` how they came back
        // (1 child, 2 child 7..28, 3 parent, 4 spouse, 5 family member outside the tree, 7 a spouse whose partner
        // remarried: a family member, drawn under the current spouse on the Family Tree screen).
        Self(t, p, "Age");
        t.S("  Age at death: ").U(Years(a)).NL();
        Field(t, "  ", "How", "Revive a Family Member");
        Field(t, "  ", "Returned as", b == 1 || b == 2 ? "Child" : b == 3 ? "Parent" : b == 4 ? "Spouse"
                                     : b == 7 ? "Family member (shown under the current spouse in the Family Tree)"
                                     : "Family member (not in the Family Tree)");
        Field(t, "  ", "Family role", RoleText(TreeRole(p)));
        Generation(t, Generations());
        HistoryForget();                             // a revival reads the log's files again
        Write(slot, "Revived", Body);
    } else if (kind == EV_BOARDING_SCHOOL) {
        gBoardingSchool = who + 1;                   // SetLeftHome follows at once (villager_upgrades.inc)
    } else if (kind == EV_APPEARANCE && p.slot >= 0) {
        // vf1skin.dll's Change Appearance (Skin Tones): `a` the skin tone before, `b` after (1..10, 15 Default/Base Game). The
        // Virtual Villagers patcher's "Appearance changed" record, its "Old skin tone" / "New skin tone" lines.
        Self(t, p, "Age");
        Field(t, "  ", "Old skin tone", SkinToneName(a));
        Field(t, "  ", "New skin tone", SkinToneName(b));
        Field(t, "  ", "How", "Change Appearance");
        Generation(t, Generations());
        Write(slot, "Appearance changed", Body);
    } else if (kind == EV_FIRST_TONE && p.slot >= 0 && !gInLoad) {
        // vf1skin.dll gave a family member already in the house their first skin tone (`b`), once per person: the
        // first time Skin Tones saw them (a family played before Skin Tones was on, a spouse, an adopted child).
        // Babies are not told here: their tone is rolled at the conception and is on their Birth record.
        Self(t, p, "Age");
        Field(t, "  ", "Old skin tone", "(none)");
        Field(t, "  ", "New skin tone", SkinToneName(b));
        Field(t, "  ", "How", "First seen");
        Generation(t, Generations());
        Write(slot, "Appearance changed", Body);
    }
}

// ---- for Change Sex and Gender Presentation (vf1gender.dll) and Original Looks (vf1origlook.dll): a family member's
// look or sex was changed by Change sex or Reset to original ("Appearance changed", the Virtual Villagers patcher's
// record with its "Old sex" / "New sex" lines; the Virtual Families 2 patcher's B200History_AppearanceChanged writes
// the same lines). `how` is "Change sex" or "Reset to original". A gender presentation change (`oldShown` /
// `newShown`: 0 own look, 1 the other sex's look; -1 not part of it) adds the Virtual Villagers patcher's two lines
// (native/shared/look_change_log.h): "Old gender presentation: Own look" / "New gender presentation: Other sex's look".
static const char *PresentationWord(int shown) { return shown ? "Other sex's look" : "Own look"; }

static void AppearanceRecord(int who, int oldHead, int oldBody, int newHead, int newBody, int oldSex, int newSex,
                             int oldShown, int newShown, const char *how) {
    if (!VF1Logs_Status.installed || gInLoad || !how) return;
    int slot = CurrentSlot();
    if (!slot) return;
    Person p;
    Capture(Villager(who), p);
    if (p.slot < 0) return;
    Text t;
    t.Init(Body, sizeof(Body));
    t.S("  Name: ").Name(p.name, LOGS_VILLAGER_NAME_LEN).NL();
    t.S("  Old head: ").I(oldHead).NL();
    t.S("  Old body: ").I(oldBody).NL();
    t.S("  New head: ").I(newHead).NL();
    t.S("  New body: ").I(newBody).NL();
    t.S("  Old sex: ").S(SexWord(oldSex)).NL();
    t.S("  New sex: ").S(SexWord(newSex)).NL();
    if (oldShown >= 0 && newShown >= 0 && (oldShown != 0) != (newShown != 0)) {
        t.S("  Old gender presentation: ").S(PresentationWord(oldShown)).NL();
        t.S("  New gender presentation: ").S(PresentationWord(newShown)).NL();
    }
    Field(t, "  ", "How", how);
    Generation(t, Generations());
    Write(slot, "Appearance changed", Body);
}

extern "C" __declspec(dllexport) void __cdecl VF1Logs_AppearanceChanged(int who, int oldHead, int oldBody, int newHead,
                                                                        int newBody, int oldSex, int newSex,
                                                                        const char *how) {
    AppearanceRecord(who, oldHead, oldBody, newHead, newBody, oldSex, newSex, -1, -1, how);
}

// The same record with the gender presentation before and after (vf1fun.dll's Gender presentation: use the other
// sex's look, in Change Appearance and in Villager Cheats' Looks area).
extern "C" __declspec(dllexport) void __cdecl VF1Logs_AppearanceChangedEx(int who, int oldHead, int oldBody,
                                                                          int newHead, int newBody, int oldSex,
                                                                          int newSex, int oldShown, int newShown,
                                                                          const char *how) {
    AppearanceRecord(who, oldHead, oldBody, newHead, newBody, oldSex, newSex, oldShown, newShown, how);
}

// ---- the Fun Patcher's own changes (vf1fun.dll): one record for each thing the player does, written after it is
// done, with what it changed; nothing when nothing changed. Its words are English (the log is), in UTF-8.

// A wide text, in UTF-8, cut at `cap` (for a "How" line and the like).
static void Narrow(const wchar_t *s, char *out, unsigned cap) {
    Text t;
    t.Init(out, cap);
    if (s) t.W(s);
}

// "Values changed": a family member's age, health, happiness, energy and fed (`oldv` before, `newv` after, the age in
// age units, fed 0..100), only the ones that changed, as "  <Value>: <old> -> <new>"; then `more` ("Label: ..." lines
// the Fun Patcher made, one per "\n": likes, dislikes, the price paid), "How: <how>" and the generation. A career
// the same action changed is in the same record ("Old career" / "New career"). A family member whose health this sets
// to 0 is remembered: their Death record says how.
extern "C" __declspec(dllexport) void __cdecl VF1Logs_ValuesEx(int who, const wchar_t *how, const int *oldv,
                                                               const int *newv, const wchar_t *more) {
    if (!VF1Logs_Status.installed || gInLoad || !how || !oldv || !newv) return;
    int slot = CurrentSlot();
    Person p;
    Capture(Villager(who), p);
    if (!slot || p.slot < 0) return;
    DailyFeature(p.slot, true, true, oldv[VAL_HEALTH], newv[VAL_HEALTH]);   // this record tells it: not the day's
    char howText[64];
    Narrow(how, howText, sizeof(howText));
    Text t;
    t.Init(Body, sizeof(Body));
    t.S("  Name: ").Name(p.name, LOGS_VILLAGER_NAME_LEN).NL();
    bool any = false;
    for (int f = 0; f < VAL_COUNT; ++f) {
        int a = Shown(f, oldv[f]), b = Shown(f, newv[f]);
        if (a == b) continue;
        t.S("  ").S(kValueNames[f]).S(": ").I(a).S(" -> ").I(b).NL();
        any = true;
    }
    // a career the same action changed (Advanced Career Training, Career Change): in this record, not one of its own
    const unsigned char *v = Villager(p.slot);
    const CareerSeen &c = Careers[p.slot];
    int id = I32(v, kVillagerCareer), level = I32(v, kVillagerCareer + 4);
    if (c.valid && SameText(c.name, p.name, 25) && !(c.id == id && (id < 0 || c.level == level))) {
        t.S("  Old career: "); CareerText(t, c.id, c.level); t.NL();
        t.S("  New career: "); CareerText(t, id, level); t.NL();
        any = true;
    }
    SeeCareers(p.slot, false, 0);
    if (more && more[0]) { t.Lines("  ", more); any = true; }
    if (any) {
        Field(t, "  ", "How", howText);
        Generation(t, Generations());
        Write(slot, "Values changed", Body);
    }
    if (oldv[VAL_HEALTH] > 0 && newv[VAL_HEALTH] <= 0) {
        DeathCause &d = DeathHow[p.slot];
        Copy(d.name, p.name, 28);
        Copy(d.how, howText, sizeof(d.how));
    }
}

extern "C" __declspec(dllexport) void __cdecl VF1Logs_Values(int who, const wchar_t *how, const int *oldv,
                                                             const int *newv) {
    VF1Logs_ValuesEx(who, how, oldv, newv, 0);
}

// A record of `kind` from the Fun Patcher: "  Name: <who>" when `who` is a family member (-1: the whole family),
// `lines` ("Label: value" lines, one per "\n"), and the generation. Nothing when there are no lines.
static void PatcherRecord(const char *kind, int who, const char *first, const wchar_t *lines) {
    if (!VF1Logs_Status.installed || gInLoad || !lines || !lines[0]) return;
    int slot = CurrentSlot();
    if (!slot) return;
    Text t;
    t.Init(Body, sizeof(Body));
    if (who >= 0) {
        Person p;
        Capture(Villager(who), p);
        if (p.slot >= 0) t.S("  Name: ").Name(p.name, LOGS_VILLAGER_NAME_LEN).NL();
    }
    if (first) t.S(first);
    t.Lines("  ", lines);
    Generation(t, Generations());
    Write(slot, kind, Body);
}

// "Cheat": a cheat, a store purchase or a free item of the Fun Patcher's: "  Cheat: <what>" and its `detail` lines
// ("Money: $100 -> $10100", "Bought: Cola for $5", one per "\n"). `who` -1 for the whole family.
extern "C" __declspec(dllexport) void __cdecl VF1Logs_Cheat(int who, const wchar_t *what, const wchar_t *detail) {
    if (!what) return;
    char first[200];
    Text t;
    t.Init(first, sizeof(first));
    t.S("  Cheat: ");
    t.W(what);
    t.NL();
    if (VF1Logs_Status.installed && !gInLoad && detail && detail[0]) {   // its details tell it: not the day's
        if (who >= 0) DailyFeature(who, true, false, 0, 0);
        else DailyFeatureAll(true);
    }
    PatcherRecord("Cheat", who, first, detail);
}

// "Time Warp": the price paid and the age units everyone at home lived at once (the births, deaths and departures
// it brings are their own records, written as they happen).
extern "C" __declspec(dllexport) void __cdecl VF1Logs_TimeWarp(int cost, int units) {
    if (!VF1Logs_Status.installed || gInLoad) return;
    int slot = CurrentSlot();
    if (!slot) return;
    Text t;
    t.Init(Body, sizeof(Body));
    t.S("  Cost: $").I(cost).NL();
    t.S("  Age units added: ").I(units).S(" (").U(Years(units)).S(Years(units) == 1 ? " year)" : " years)").NL();
    t.S("  Changed by: Time Warp").NL();   // as a time skip's steps say "Changed by: Choose Time Skip Amount (...)"
    Generation(t, Generations());
    Write(slot, "Time Warp", Body);
}

// Any other record the Fun Patcher writes whole (a patcher achievement): its kind and its "Label: value" lines.
extern "C" __declspec(dllexport) void __cdecl VF1Logs_Record(const wchar_t *kind, int who, const wchar_t *lines) {
    if (!kind || !kind[0]) return;
    char k[48];
    Narrow(kind, k, sizeof(k));
    if (VF1Logs_Status.installed && !gInLoad) DailySkipRecord(CurrentSlot(), k, lines);
    PatcherRecord(k, who, 0, lines);
}

// A record of `kind` for save slot `slot`'s log, whether or not that family is the one being played (vf1fun
// time_skip.inc: the end of a time skip a load dropped, written after the load, into the log of the save it was
// for). The name and the generation lines only for the family being played; another slot's record only into a log
// that is already there (a new log's first lines name the family being played). When that log's newest file is full,
// the next file opens with the newest file's own header line, never the family being played's; with no header line to
// copy, nothing is written.
extern "C" __declspec(dllexport) void __cdecl VF1Logs_RecordSlot(int slot, const wchar_t *kind, int who,
                                                                 const wchar_t *lines) {
    if (!VF1Logs_Status.installed || gInLoad || !kind || !kind[0] || !lines || !lines[0] || slot < 1 || slot > 5)
        return;
    char k[48];
    Narrow(kind, k, sizeof(k));
    DailySkipRecord(slot, k, lines);           // a skip a load dropped ends in its own slot's Daily Changes file
    if (slot == CurrentSlot()) {
        PatcherRecord(k, who, 0, lines);
        return;
    }
    unsigned records = 0;
    unsigned newest = NewestFile(slot, &records);
    if (!newest) return;
    static char head[4 * LOGS_GAME_STATE_FAMILY_NAME_LEN + 64];
    head[0] = 0;
    if (records >= kRecordsPerFile) {
        char path[kLogsPathCap];
        unsigned got = 0;
        if (!HistoryFile(slot, newest, path, sizeof(path)) || !ReadWhole(path, &got) || got < 8 ||
            !StartsWith(ReadBuffer, "Family: "))
            return;
        unsigned i = 0;
        while (i < got && i + 2 < sizeof(head) && ReadBuffer[i] != '\n') {
            head[i] = ReadBuffer[i];
            ++i;
        }
        if (i >= got || ReadBuffer[i] != '\n') return;   // no whole header line (or one too long to copy)
        head[i] = '\n';
        head[i + 1] = 0;
    }
    Text t;
    t.Init(Body, sizeof(Body));
    t.Lines("  ", lines);
    Write(slot, k, Body, false, head[0] ? head : 0);
}

// vf1fun's More Events and Custom Events (its own popups): a Random Event record as VF1Logs_RandomEvent writes it,
// with the family member it happened to, every answer (`choices`: "A", "A, then B"; 0 for none), each effect line
// as the popup showed it (`effects`, one per "\n", in English) and the price paid (`cost` < 0: none). `kind` 0 Popup
// Event, 1 Email Event, 2 Custom Event. It becomes the newest event, as VF1Logs_RandomEvent's does.
extern "C" __declspec(dllexport) void __cdecl VF1Logs_RandomEventEx(int kind, const wchar_t *title, const wchar_t *choices,
                                                                    int who, const wchar_t *effects, int cost) {
    if (!VF1Logs_Status.installed || !title) return;
    Text t;
    t.Init(gEventTitle, sizeof(gEventTitle));
    t.W(title);
    gEventKind = kind == 1 ? "Email Event" : kind == 2 ? "Custom Event" : "Popup Event";
    int slot = CurrentSlot();
    if (!slot || gInLoad) return;
    DailyFeatureAll(true);                // its effect lines tell each health and sickness it changed
    static char extra[0x3000];
    Text x;
    x.Init(extra, sizeof(extra));
    Person p;
    Capture(Villager(who), p);
    if (p.slot >= 0) x.S("  Family member: ").Name(p.name, LOGS_VILLAGER_NAME_LEN).NL();
    if (choices && choices[0]) { x.S("  Choice: "); x.W(choices); x.NL(); }
    x.Lines("  Effect: ", effects);
    if (cost >= 0) x.S("  Cost: $").I(cost).NL();
    // gEventTitle is UTF-8 already: written as it is (Name reads it per sequence, the same text)
    EventRecord(slot, gEventKind, gEventTitle, -1, extra);
    SeeCareers(-1, true, gEventTitle);
}

// vf1fun's Force Successful Pregnancy, just before the game's Impregnate runs: the next Conception record says how
// (0 or "" forgets it). Only for the conception in progress: ConceptionHook forgets it after the call.
extern "C" __declspec(dllexport) void __cdecl VF1Logs_ConceptionHow(const wchar_t *how) {
    gConceptionHow[0] = 0;
    if (how) Narrow(how, gConceptionHow, sizeof(gConceptionHow));
}

// An event's couple pregnancy (vf1fun.dll), just before it makes the carrier pregnant through the step's Impregnate call
// (0x48EBB2, this DLL's hook in the chain): `partner` is the other parent's villager slot, `partnerCarries` 1 when the
// carry roll gave the babies to the couple's partner instead of the villager the event named. The Conception record
// names the partner as its Father (whatever the partner's sex) and says who carries; the babies' Birth records name
// the parents by their sex. Only for the conception in progress (ConceptionHook forgets it after the call); a partner
// out of range, or not the villager whose head and body the call passes, is not used.
extern "C" __declspec(dllexport) void __cdecl VF1Logs_ConceptionPartner(int partner, int partnerCarries) {
    gConceptionPartner = partner >= 0 && partner < (int)LOGS_HOUSEHOLD_SLOTS ? partner : -1;
    gPartnerCarries = gConceptionPartner >= 0 && partnerCarries != 0;
}

// ---- reading the log back, for the other companions
// The father of the babies of the mother in `mother` (a villager slot): the man this DLL found at the conception --
// the one in progress (inside the game's Impregnate) or her last one this session. His villager slot, or -1 when
// none is known (vf1skin.dll and vf1last.dll use it when the Family Tree does not tell them).
extern "C" __declspec(dllexport) int __cdecl VF1Logs_ConceptionFather(int mother) {
    if (!VF1Logs_Status.installed || mother < 0 || mother >= (int)LOGS_HOUSEHOLD_SLOTS) return -1;
    if (gConceivingMother == mother + 1) return gConceivingFather ? SlotOf(gConceivingFather) : -1;
    const Conceived &c = Fathers[mother];
    const unsigned char *m = Villager(mother);
    if (!c.valid || !SameText(c.mother, (const char *)(m + LOGS_VILLAGER_NAME), 28) || c.father.slot < 0) return -1;
    const unsigned char *f = Villager(c.father.slot);
    // still him: the same name, head and body
    if (!SameText(c.father.name, (const char *)(f + LOGS_VILLAGER_NAME), 25) ||
        I32(f, LOGS_VILLAGER_HEAD) != c.father.head || I32(f, LOGS_VILLAGER_BODY) != c.father.body) return -1;
    return c.father.slot;
}

// Whether this slot's log says the family member in `parent` is a parent of the one in `child`: a Birth record of
// the child naming them as Mother or Father, or an Arrived record (Spawn Child) naming them under Parents. Read by
// name (a namesake is the same name); 1 yes, 0 no or not known. The log is read once and kept until a record is
// written or another slot is played.
static const unsigned kMaxBirths = 1024;
struct BirthLine { unsigned child, mother, father; };
static BirthLine Births[kMaxBirths];
static unsigned BirthCount, BirthsRecords = 0xFFFFFFFFu;
static int BirthsSlot;

static unsigned Hash(const char *s) {          // FNV-1a of a name as the log writes it
    unsigned h = 2166136261u;
    for (; s && *s; ++s) h = (h ^ (unsigned char)*s) * 16777619u;
    return h;
}

static void ReadBirths(int slot) {
    char path[kLogsPathCap];
    BirthCount = 0;
    BirthsSlot = slot;
    BirthsRecords = VF1Logs_Status.records;
    static char kind[16], child[kNameBytes], mother[kNameBytes], father[kNameBytes];
    kind[0] = child[0] = mother[0] = father[0] = 0;
    for (unsigned k = 1; k <= kMaxFiles && HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (!ReadWhole(path, &got)) continue;
        for (const char *p = ReadBuffer;; ) {
            bool heading = *p == '[' || *p == 0;
            if (heading && kind[0]) {
                if ((SameText(kind, "Birth", 16) || SameText(kind, "Arrived", 16)) && child[0] && BirthCount < kMaxBirths) {
                    BirthLine &b = Births[BirthCount++];
                    b.child = Hash(child);
                    b.mother = mother[0] ? Hash(mother) : 0;
                    b.father = father[0] ? Hash(father) : 0;
                }
                kind[0] = child[0] = mother[0] = father[0] = 0;
            }
            if (!*p) break;
            if (*p == '[') {
                const char *q = p;
                while (*q && *q != ']') ++q;
                if (*q) q += 2;
                unsigned n = 0;
                while (*q && *q != '\r' && *q != '\n' && !(*q == ' ' && q[1] >= '0' && q[1] <= '9') && n < 15) kind[n++] = *q++;
                kind[n] = 0;
            } else if (SameText(kind, "Birth", 16)) {
                Value(p, "  Child: ", child, kNameBytes) || Value(p, "  Mother: ", mother, kNameBytes) ||
                    Value(p, "  Father: ", father, kNameBytes);
            } else if (SameText(kind, "Arrived", 16)) {
                Value(p, "  Name: ", child, kNameBytes) || Value(p, "    Mother: ", mother, kNameBytes) ||
                    Value(p, "    Father: ", father, kNameBytes);
            }
            while (*p && *p != '\n') ++p;
            if (*p) ++p;
        }
    }
}

extern "C" __declspec(dllexport) int __cdecl VF1Logs_IsParentOf(int child, int parent) {
    if (!VF1Logs_Status.installed) return 0;
    int slot = CurrentSlot();
    const unsigned char *c = Villager(child), *p = Villager(parent);
    if (!slot || !c || !p || child == parent) return 0;
    if (slot != BirthsSlot || BirthsRecords != VF1Logs_Status.records) ReadBirths(slot);
    static char name[kNameBytes];
    Text t;
    t.Init(name, kNameBytes);
    t.Name((const char *)(c + LOGS_VILLAGER_NAME), LOGS_VILLAGER_NAME_LEN);
    unsigned ch = Hash(name);
    t.Init(name, kNameBytes);
    t.Name((const char *)(p + LOGS_VILLAGER_NAME), LOGS_VILLAGER_NAME_LEN);
    unsigned pa = Hash(name);
    for (unsigned i = 0; i < BirthCount; ++i)
        if (Births[i].child == ch && (Births[i].mother == pa || Births[i].father == pa)) return 1;
    return 0;
}

// ================================================================ an existing family's first log
// What the save's Family Tree holds, once, when the slot's log has no records yet: one record per generation, its
// parents, its children (a slot of -1: "Died: yes") and the newest generation's current spouse. Nothing the tree
// does not hold (no dates, ages, causes, twins or earlier spouses).
static void PeepLines(Text &t, const char *label, unsigned char *peep) {
    t.S("  ").S(label).S(": ").Name((const char *)peep, 25).NL();
    t.S("    Sex: ").S(SexWord(I32(peep, LOGS_PEEP_GENDER))).NL();
    t.S("    Head: ").I(I32(peep, LOGS_PEEP_HEAD)).NL().S("    Body: ").I(I32(peep, LOGS_PEEP_BODY)).NL();
    if (I32(peep, LOGS_PEEP_SLOT) == -1) t.S("    Died: yes").NL();
}

static void Backfill(int slot) {
    int gens = Generations();
    for (int g = 1; g <= gens; ++g) {
        unsigned char *rec = Record(g);
        if (!rec) continue;
        unsigned char *p1 = Peep(rec, 0), *p2 = Peep(rec, 1);
        bool v1 = p1[LOGS_PEEP_VALID] != 0, v2 = p2[LOGS_PEEP_VALID] != 0;
        Text t;
        t.Init(Body, sizeof(Body));
        if (v1) PeepLines(t, "Parent", p1);
        if (v2) PeepLines(t, "Parent (married in)", p2);
        int n = RecordChildren(rec);
        for (int c = 0; c < n; ++c)
            if (Peep(rec, 2 + c)[LOGS_PEEP_VALID]) PeepLines(t, "Child", Peep(rec, 2 + c));
        if (g == gens && v1 && v2 && I32(p1, LOGS_PEEP_SLOT) != -1 && I32(p2, LOGS_PEEP_SLOT) != -1)
            t.S("  Current spouse of ").Name((const char *)p1, 25).S(": ").Name((const char *)p2, 25).NL();
        Generation(t, g);
        t.S("  Note: Recorded afterwards (from the save's Family Tree: no dates, ages, causes, twins or earlier spouses)")
            .NL();
        Write(slot, "Family Tree", Body, true);
    }
}

static void OnLoaded(int slot) {
    HistoryForget();                       // a load reads the log's files again
    DailyLoaded(slot);                     // the days as the slot's last save kept them
    Zero(DeathHow, sizeof(DeathHow));
    gConceptionHow[0] = 0;
    ForgetPartner();
    ForgetCareers();
    SeeCareers(-1, false, 0);              // what the save holds is where the careers start
    if (Generations() <= 0) return;        // no family: the new family's adoption starts the log
    Zero(Fathers, sizeof(Fathers));
    CreateLog(slot);
    VF1Logs_Status.lastLoad = 1;
    char path[kLogsPathCap];
    for (unsigned k = 1; HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (ReadWhole(path, &got) && CountRecords(ReadBuffer, got)) return;   // never backfilled twice
    }
    Backfill(slot);
    VF1Logs_Status.lastLoad = 2;
}

// ================================================================ the hooks
// The father the step chose, when the game's own GetPatriarch is not him: Revive a Family Member (vf1revive.dll) lets
// a revived spouse or parent with no career father a baby (it chooses the step's father with a career counted for
// them), and GetPatriarch, which needs a career, does not name him. He is then the current generation's parent in the
// Family Tree whose villager is at home, alive, a man, with the head and body the step passes -- as the Birth record
// names the father from the tree.
static unsigned char *TreeFather(const void *mother, int head, int body) {
    unsigned char *rec = Record(Generations());
    if (!rec) return 0;
    for (int k = 0; k < 2; ++k) {
        unsigned char *peep = Peep(rec, k);
        unsigned char *v = peep[LOGS_PEEP_VALID] ? Villager(I32(peep, LOGS_PEEP_SLOT)) : 0;
        if (!v || v == mother || !v[LOGS_VILLAGER_PRESENT] || v[LOGS_VILLAGER_LEFT_HOME]) continue;
        if (I32(v, LOGS_VILLAGER_HEALTH) <= 0 || I32(v, LOGS_VILLAGER_GENDER) != 0) continue;
        if (!SameText((const char *)peep, (const char *)(v + LOGS_VILLAGER_NAME), 25)) continue;
        if (I32(v, LOGS_VILLAGER_HEAD) == head && I32(v, LOGS_VILLAGER_BODY) == body) return v;
    }
    return 0;
}

static bool __fastcall ConceptionHook(void *mother, void *, int one, const char *father, int head, int body, int flag) {
    unsigned char *patriarch = 0;
    if (gConceptionPartner >= 0) {
        // An event's couple pregnancy: the partner it told, when the call passes the partner's head and body. Any
        // other call is not the conception the partner was told for: the partner is forgotten, and the step's father
        // is found as before.
        unsigned char *p = Villager(gConceptionPartner);
        if (p != mother && p[LOGS_VILLAGER_PRESENT] && I32(p, LOGS_VILLAGER_HEAD) == head &&
            I32(p, LOGS_VILLAGER_BODY) == body)
            patriarch = p;
        else
            ForgetPartner();
    }
    if (!patriarch) {
        // The step passes the patriarch's head and body (0x48EB99..0x48EBB2): he is the father.
        patriarch = (unsigned char *)((ThisPtrFn)LOGS_VM_GET_PATRIARCH)(Manager());
        if (patriarch && (I32(patriarch, LOGS_VILLAGER_HEAD) != head || I32(patriarch, LOGS_VILLAGER_BODY) != body))
            patriarch = 0;
        if (!patriarch) patriarch = TreeFather(mother, head, body);   // a revived father with no career
    }
    int m = SlotOf(mother);
    gConceivingMother = m + 1;                                    // for VF1Logs_ConceptionFather, during the call
    gConceivingFather = patriarch;
    bool ok = NextImpregnate(mother, one, father, head, body, flag);
    gConceivingMother = 0;
    gConceivingFather = 0;
    if (ok && !gInLoad) OnConception((const unsigned char *)mother, patriarch);
    gConceptionHow[0] = 0;
    ForgetPartner();
    return ok;
}

static void __fastcall PhysiologyHook(void *manager, void *) {
    ForgetPartner();                  // told for a conception that never ran: never for a later one
    SnapshotPass(Before);
    NextPhysiology(manager);
    for (int i = 0; i < (int)LOGS_HOUSEHOLD_SLOTS; ++i)
        if (Before.pregnant[i] && !I32(Villager(i), LOGS_VILLAGER_PREGNANT)) OnBirths(i);
    SeeCareers(-1, true, 0);          // a career the game changed (work, an item, growing up)
    if (!gInLoad) {
        DailyLook();                  // who is in the house, and each one's sickness (Daily changes)
        Daily.firstPass = false;
    }
}

static void __fastcall DeathEndHook(void *tree, void *, void *villager) { ReportDeathHook(NextReportDeathEnd, tree, villager); }
static void __fastcall BodyRemovalHook(void *tree, void *, void *villager) { ReportDeathHook(NextReportDeathBody, tree, villager); }

// Start Over: the slot's folder is wiped (Backups and pictures kept: WipeSlot) and its log holds only the Start Over
// record, dated now, saying what was removed and kept, until the slot's next family opens a new log with it
// (OnGeneration). theGameState::Restart saves the emptied family at once (Init 0x424110, then 0x4238E0: Save(0),
// Save(slot), Save(slot + 20)), so the record is never left over a family that is still played.
static void __fastcall RestartHook(void *state, void *) {
    int slot = CurrentSlot();
    if (slot) {
        WipeSlot(slot);
        Text t;
        t.Init(Body, sizeof(Body));
        t.S(Wiped.refused ? "  The earlier family's history was not cleared." :
                            "  The earlier family's history was cleared.").NL();
        WipedLines(t);
        Write(slot, "Start Over", Body);
    }
    NextRestart(state);
}

// A Random Event's dialog: an Email Event when the event is an e-mail (its vtable +0x14, as the chooser and the
// dialog's own draw ask it), else a Popup Event; its title as the dialog draws it (+0x54); after the player's
// choice (+0x830, 0 A / 1 B, on an event with choices), who joined or left the house with it.
static void __fastcall EventDialogHook(void *dialog, void *, void *parent, int updateParent) {
    const unsigned char *d = (const unsigned char *)dialog;
    void *event = *(void *const *)(d + LOGS_EVENT_DIALOG_EVENT);
    Text t;
    t.Init(gEventTitle, sizeof(gEventTitle));
    t.Name(EnglishOf(*(const char *const *)(d + LOGS_EVENT_DIALOG_TITLE)), sizeof(gEventTitle) - 1);
    bool email = event && ((ThisBoolFn)(*(void ***)event)[LOGS_EVENT_VSLOT_EMAIL / 4])(event);
    bool choices = event && ((ThisBoolFn)(*(void ***)event)[LOGS_EVENT_VSLOT_HAS_CHOICES / 4])(event);
    gEventKind = email ? "Email Event" : "Popup Event";
    SnapshotHousehold(Household);
    SeeCareers(-1, true, 0);          // anything before the event is not the event's
    SnapshotEvent(EventBefore);
    unsigned recordsBefore = VF1Logs_Status.records;
    ++gInEvent;
    NextDoModal(dialog, parent, updateParent);
    --gInEvent;
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {   // its effect lines tell the health (not an illness)
        const unsigned char *v = Villager(s);
        if (EventBefore.p[s].present && v[LOGS_VILLAGER_PRESENT] &&
            SameText(EventBefore.p[s].name, (const char *)(v + LOGS_VILLAGER_NAME), 25))
            DailyFeature(s, false, true, EventBefore.p[s].v[VAL_HEALTH], I32(v, LOGS_VILLAGER_HEALTH));
    }
    int slot = CurrentSlot();
    if (!slot || gInLoad) return;
    static char effects[0x2000];
    Text x;
    x.Init(effects, sizeof(effects));
    EffectLines(x, EventBefore);
    // "(no effect)" (the owner's rule for every outcome that did nothing): only for an event and choice whose code can
    // change nothing but the money and the food (NoEffectProven), and then only when they did not change, no record
    // was written during the dialog (Left Home), nobody came or left and no career changed.
    int choice = choices ? I32(d, LOGS_EVENT_DIALOG_CHOICE) : -1;
    if (!x.n && VF1Logs_Status.records == recordsBefore && !HouseholdChanged() && !CareersChanged() &&
        NoEffectProven(EventNumber(event), choice))
        x.S("  Effect: (no effect)").NL();
    EventRecord(slot, gEventKind, gEventTitle, choice, effects);
    OnEvent();
    char how[300];
    Text h;
    h.Init(how, sizeof(how));
    h.S(gEventKind).S(": ").Name(gEventTitle, 200);
    SeeCareers(-1, true, how);
}

// The main scene opens a mail: type 2 is the dating e-mail (it opens the dating scene), type 3 a letter from a
// child who left home (the game composes it, no subject line).
static int __fastcall DatingMailHook(void *scene, void *, int which, int param) {
    int slot = CurrentSlot();
    if (slot && !gInLoad) EventRecord(slot, "Email Event", "A marriage proposal (the dating e-mail)", -1);
    return NextDatingMail(scene, which, param);
}

static int __cdecl LetterMailHook(void *scene) {
    int slot = CurrentSlot();
    if (slot && !gInLoad) EventRecord(slot, "Email Event", "A letter from a child who left home", -1);
    return NextLetterMail(scene);
}

static bool __fastcall UpdateParentsHook(void *tree, void *, void *a, void *b) {
    Person pa, pb;
    Capture((const unsigned char *)a, pa);
    Capture((const unsigned char *)b, pb);
    bool ok = OrigUpdateParents(tree, a, b);
    unsigned char *rec = Record(Generations());
    if (ok && !gInLoad && rec) {
        // The one who married in is the one UpdateParents wrote into the record's second parent; either sex.
        unsigned char *spouse = Peep(rec, 1);
        bool bIn = I32(spouse, LOGS_PEEP_SLOT) == pb.slot && SameText((const char *)spouse, pb.name, 25);
        if (bIn) OnMarriage(pa, pb, Generations()); else OnMarriage(pb, pa, Generations());
    }
    return ok;
}

static bool __fastcall StartNextGenerationHook(void *tree, void *, void *villager, int peep) {
    int before = Generations();
    bool ok = OrigStartNextGeneration(tree, villager, peep);
    if (ok && !gInLoad) OnGeneration((const unsigned char *)villager, peep, before);
    return ok;
}

static void __fastcall SetLeftHomeHook(void *villager, void *) {
    unsigned from = (unsigned)_ReturnAddress();
    bool was = ((unsigned char *)villager)[LOGS_VILLAGER_LEFT_HOME] != 0;
    OrigSetLeftHome(villager);
    if (!was && !gInLoad) OnLeftHome((const unsigned char *)villager, from);
    gBoardingSchool = 0;
}

static bool __fastcall LoadHook(void *state, void *, int slot) {
    ++gInLoad;
    bool ok = NextLoad(state, slot);
    --gInLoad;
    if (ok && slot >= 1 && slot <= 5) OnLoaded(slot);
    return ok;
}

// ---- The statistics companion (vf1stats.dll, docs/FAMILY_STATISTICS.md). That DLL owns the feature (the counting, the
// same-family rules, the files) and holds no game address; this DLL, which already reads the family from the game,
// loads it while settings.ini says [Patches] FamilyStatistics=1, chains theGameState's Save slot for it, and after
// each successful save of a family slot (1..5: never the settings file 0 nor the backup N+20) hands it the living
// family at home -- each one's slot, a fingerprint of sex, head and body, age in years and whole name, as the log
// writes them -- the Family Tree's generation and the family's name.
static FsAfterSaveFn StatsAfterSave;
static FsPerson StatsPeople[LOGS_HOUSEHOLD_SLOTS];
static char StatsRoot[kLogsPathCap], StatsFamily[256], StatsWhen[32];
extern "C" __declspec(dllexport) volatile unsigned VF1Logs_StatisticsSaves = 0;

static void StatisticsAfterSave(int slot) {
    Text root;
    root.Init(StatsRoot, sizeof(StatsRoot));
    if (!StatsAfterSave || !SlotRoot(slot, root)) return;
    int n = 0;
    for (int s = 0; s < (int)LOGS_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        if (!v[LOGS_VILLAGER_PRESENT] || v[LOGS_VILLAGER_LEFT_HOME] || I32(v, LOGS_VILLAGER_HEALTH) <= 0) continue;
        Person p;
        Capture(v, p);
        FsPerson &f = StatsPeople[n++];
        f.slot = s;
        f.fp = FsFingerprint(p.sex, p.head, p.body);
        f.age = (int)Years(p.age);
        Text name;
        name.Init(f.name, sizeof(f.name));
        name.Name(p.name, LOGS_VILLAGER_NAME_LEN);
    }
    Text family;
    family.Init(StatsFamily, sizeof(StatsFamily));
    if (FamilyName()[0]) family.Name(FamilyName(), LOGS_GAME_STATE_FAMILY_NAME_LEN - 1);
    SYSTEMTIME now;
    GetLocalTime(&now);
    Text when;
    when.Init(StatsWhen, sizeof(StatsWhen));
    when.U(now.wYear).S("-").Two(now.wMonth).S("-").Two(now.wDay).S(" ").Two(now.wHour).S(":").Two(now.wMinute)
        .S(":").Two(now.wSecond);
    FsLive live;
    live.game = 1;
    live.saveSlot = slot;
    live.generation = Generations();
    live.family = StatsFamily;
    live.people = StatsPeople;
    live.count = n;
    live.when = StatsWhen;
    StatsAfterSave(StatsRoot, &live);
    ++VF1Logs_StatisticsSaves;
}

static bool __fastcall SaveHook(void *state, void *, int slot) {
    bool ok = NextSave(state, slot);
    if (ok && slot >= 1 && slot <= 5) {
        ReleaseHeld(slot, true);           // "Appearance changed": the save keeps the new looks now
        DailySaved(slot);                  // the Daily changes record (a day's end), its file first
        StatisticsAfterSave(slot);
    }
    return ok;
}

// ================================================================ verify, plan and install
static unsigned ImageEnd() {
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + dos->e_lfanew);
    return (unsigned)exe + nt->OptionalHeader.SizeOfImage;
}

static bool InExe(unsigned va) { return va >= 0x400000u && va < ImageEnd(); }

static unsigned JumpTarget(unsigned at) { return at + 5 + *(const int *)(at + 1); }

// A 5-byte jmp at a pin's start to code outside the executable: another companion hooked that entry.
static bool ForeignEntry(unsigned va) {
    return *(const unsigned char *)va == 0xE9 && !InExe(JumpTarget(va));
}

// Inside the event dialog's handler, "Random Events Scale With Money" (vf1fun.dll, native/vf1fun/money_events.inc, loaded
// first) replaces these 8 bytes with its jump. It only changes the event's amounts after its result text, and goes back
// to the instruction after them, so the log's own reading of the dialog stands: that jump is let through, nothing else.
static bool PinsMatch() {
    if ((unsigned)GetModuleHandleW(0) != 0x400000u) return false;
    unsigned end = ImageEnd();
    for (unsigned i = 0; i < sizeof(LOGS_PINS) / sizeof(LOGS_PINS[0]); ++i) {
        const LogsPin &p = LOGS_PINS[i];
        if (p.va < 0x401000u || p.va + p.len > end) return false;
        const unsigned char *live = (const unsigned char *)p.va;
        unsigned from = ForeignEntry(p.va) ? 5u : 0u;
        for (unsigned k = from; k < p.len; ++k) {
            if (p.va + k == LOGS_MONEY_SCALE_SITE && k + LOGS_MONEY_SCALE_LEN <= p.len && ForeignEntry(LOGS_MONEY_SCALE_SITE)) {
                k += LOGS_MONEY_SCALE_LEN - 1;
                continue;
            }
            if (!p.mask[k] && live[k] != p.bytes[k]) return false;
        }
    }
    return true;
}

static const unsigned char *PinBytes(unsigned va) {
    for (unsigned i = 0; i < sizeof(LOGS_PINS) / sizeof(LOGS_PINS[0]); ++i)
        if (LOGS_PINS[i].va == va) return LOGS_PINS[i].bytes;
    return 0;
}

struct Write5 { unsigned va; unsigned char bytes[5]; unsigned char original[5]; };
static const unsigned kMaxWrites = 12;
struct Plan {
    Write5 writes[kMaxWrites];
    unsigned count;
    unsigned load;             // theGameState's Load slot: the value it holds now
    unsigned save;             // theGameState's Save slot (Daily changes, the statistics companion): the value it holds now
    bool chainSave;            // it can be chained (the stock function, or a companion's handler outside the exe)
};

__declspec(align(4096)) static unsigned char Trampolines[4096];
static unsigned TrampolineUsed;

static void *CallHandler(unsigned i) {
    switch (i) {
    case LOGS_CALL_CONCEPTION: return (void *)&ConceptionHook;
    case LOGS_CALL_PHYSIOLOGY: return (void *)&PhysiologyHook;
    case LOGS_CALL_DATING_MAIL: return (void *)&DatingMailHook;
    case LOGS_CALL_LETTER_MAIL: return (void *)&LetterMailHook;
    case LOGS_CALL_DEATH_END: return (void *)&DeathEndHook;
    case LOGS_CALL_BODY_REMOVAL: return (void *)&BodyRemovalHook;
    case LOGS_CALL_RESTART: return (void *)&RestartHook;
    case LOGS_CALL_EVENT_DIALOG: return (void *)&EventDialogHook;
    }
    return 0;
}

static void SetCallNext(unsigned i, unsigned target) {
    switch (i) {
    case LOGS_CALL_CONCEPTION: NextImpregnate = (ImpregnateFn)target; break;
    case LOGS_CALL_PHYSIOLOGY: NextPhysiology = (ThisVoidFn)target; break;
    case LOGS_CALL_DATING_MAIL: NextDatingMail = (DatingMailFn)target; break;
    case LOGS_CALL_LETTER_MAIL: NextLetterMail = (LetterMailFn)target; break;
    case LOGS_CALL_DEATH_END: NextReportDeathEnd = (ReportDeathFn)target; break;
    case LOGS_CALL_BODY_REMOVAL: NextReportDeathBody = (ReportDeathFn)target; break;
    case LOGS_CALL_RESTART: NextRestart = (ThisVoidFn)target; break;
    case LOGS_CALL_EVENT_DIALOG: NextDoModal = (DoModalFn)target; break;
    }
}

static void *EntryHandler(unsigned i) {
    switch (i) {
    case LOGS_ENTRY_FT_UPDATE_PARENTS: return (void *)&UpdateParentsHook;
    case LOGS_ENTRY_FT_START_NEXT_GEN: return (void *)&StartNextGenerationHook;
    case LOGS_ENTRY_V_SET_LEFT_HOME: return (void *)&SetLeftHomeHook;
    }
    return 0;
}

static void SetEntryOriginal(unsigned i, void *t) {
    switch (i) {
    case LOGS_ENTRY_FT_UPDATE_PARENTS: OrigUpdateParents = (UpdateParentsFn)t; break;
    case LOGS_ENTRY_FT_START_NEXT_GEN: OrigStartNextGeneration = (StartNextGenerationFn)t; break;
    case LOGS_ENTRY_V_SET_LEFT_HOME: OrigSetLeftHome = (ThisVoidFn)t; break;
    }
}

static bool AddWrite(Plan &plan, unsigned va, unsigned char op, void *target) {
    if (plan.count >= kMaxWrites) return false;
    Write5 &w = plan.writes[plan.count++];
    w.va = va;
    w.bytes[0] = op;
    *(int *)(w.bytes + 1) = (int)((unsigned)target - (va + 5));
    return true;
}

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    TrampolineUsed = 0;
    // Calls: each must reach the stock function, or a companion's wrapper of it (outside the executable).
    for (unsigned i = 0; i < sizeof(LOGS_CALL_HOOKS) / sizeof(LOGS_CALL_HOOKS[0]); ++i) {
        const LogsCallHook &h = LOGS_CALL_HOOKS[i];
        if (*(const unsigned char *)h.site != 0xE8) return false;
        unsigned now = JumpTarget(h.site);
        if (now != h.target && InExe(now)) return false;
        SetCallNext(i, now);
        if (!AddWrite(plan, h.site, 0xE8, CallHandler(i))) return false;
    }
    // Entries: stock (steal whole instructions) or another companion's jmp (chain to it).
    for (unsigned i = 0; i < sizeof(LOGS_ENTRY_HOOKS) / sizeof(LOGS_ENTRY_HOOKS[0]); ++i) {
        const LogsEntryHook &h = LOGS_ENTRY_HOOKS[i];
        const unsigned char *pin = PinBytes(h.va);
        const unsigned char *live = (const unsigned char *)h.va;
        if (!pin || h.steal < 5 || h.steal > 16 || TrampolineUsed + 32 > sizeof(Trampolines)) return false;
        unsigned char *t = Trampolines + TrampolineUsed;
        bool stock = true;
        for (unsigned k = 0; k < h.steal; ++k) if (live[k] != pin[k]) stock = false;
        if (stock) {
            Copy(t, live, h.steal);
            t[h.steal] = 0xE9;
            *(int *)(t + h.steal + 1) = (int)((h.va + h.steal) - ((unsigned)t + h.steal + 5));
        } else if (ForeignEntry(h.va)) {
            t[0] = 0xE9;
            *(int *)(t + 1) = (int)(JumpTarget(h.va) - ((unsigned)t + 5));
        } else {
            return false;
        }
        SetEntryOriginal(i, t);
        TrampolineUsed += 32;
        if (!AddWrite(plan, h.va, 0xE9, EntryHandler(i))) return false;
    }
    // theGameState's Load slot: the stock function, or a companion's handler.
    unsigned load = *(const unsigned *)LOGS_GS_VTABLE_LOAD;
    if (load != LOGS_GS_LOAD && InExe(load)) return false;
    plan.load = load;
    // ... and its Save slot, for the Daily changes record and the statistics companion: the stock function, or a
    // companion's handler. Other code of the executable's there: no Daily changes record (the log installs without
    // it), and the statistics companion, which needs it, installs nothing.
    plan.save = *(const unsigned *)LOGS_GS_VTABLE_SAVE;
    plan.chainSave = plan.save == LOGS_GS_SAVE || !InExe(plan.save);
    if (!plan.chainSave && !StatsAfterSave)
        Log("theGameState's Save slot holds other code of the executable's: no Daily changes record (the Family "
            "History log installs without it)");
    if (StatsAfterSave && !plan.chainSave) return false;
    return true;
}

static bool WriteCode(unsigned va, const unsigned char *bytes, unsigned len) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, len, PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < len; ++i) ((volatile unsigned char *)va)[i] = bytes[i];
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)va, len, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)va, len);
    return restored != FALSE;
}

static bool WriteSlot(unsigned va, unsigned value) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, 4, PAGE_READWRITE, &old)) return false;
    *(volatile unsigned *)va = value;
    DWORD ignored = 0;
    VirtualProtect((void *)va, 4, old, &ignored);
    return true;
}

static bool Apply(Plan &plan) {
    DWORD old = 0;
    if (!VirtualProtect(Trampolines, sizeof(Trampolines), PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < plan.count; ++i) {
        Write5 &w = plan.writes[i];
        Copy(w.original, (const void *)w.va, 5);
        if (!WriteCode(w.va, w.bytes, 5)) {
            for (unsigned j = 0; j < i; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original, 5);
            return false;
        }
        ++VF1Logs_Status.writes;
    }
    NextLoad = (GameStateSlotFn)plan.load;
    if (!WriteSlot(LOGS_GS_VTABLE_LOAD, (unsigned)&LoadHook)) {
        for (unsigned j = 0; j < plan.count; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original, 5);
        return false;
    }
    ++VF1Logs_Status.writes;
    if (plan.chainSave) {
        NextSave = (GameStateSlotFn)plan.save;
        if (!WriteSlot(LOGS_GS_VTABLE_SAVE, (unsigned)&SaveHook)) {
            WriteSlot(LOGS_GS_VTABLE_LOAD, plan.load);
            for (unsigned j = 0; j < plan.count; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original, 5);
            return false;
        }
        ++VF1Logs_Status.writes;
    }
    return true;
}

// A file beside this DLL (the Fun Patcher's files folder).
static void Beside(const wchar_t *name, wchar_t *path) {
    unsigned n = 0;
    while (Folder[n] && n + 20 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    for (unsigned i = 0; name[i] && n + 1 < MAX_PATH; ++i) path[n++] = name[i];
    path[n] = 0;
}

// The Fun Patcher's own settings file, [Patches] FamilyHistory=1 (vf1fun loads this DLL only then).
static bool SettingOn(const wchar_t *key = L"FamilyHistory") {
    wchar_t path[MAX_PATH];
    Beside(L"settings.ini", path);
    return GetPrivateProfileIntW(L"Patches", key, 0, path) == 1;
}

// The statistics companion: vf1stats.dll beside this one, while [Patches] FamilyStatistics=1. Without it (the setting
// off, the file missing or not that DLL) nothing of it is installed and the Save slot is left alone.
static void LoadStatistics() {
    StatsAfterSave = 0;
    if (!SettingOn(L"FamilyStatistics")) return;
    wchar_t path[MAX_PATH];
    Beside(L"vf1stats.dll", path);
    HMODULE stats = LoadLibraryW(path);
    if (stats) StatsAfterSave = (FsAfterSaveFn)GetProcAddress(stats, "VF1Stats_AfterSave");
}

// ================================================================ Check logs automatically
// The Virtual Villagers Fun Patcher's setting of that name, for a family: when the game closes, the families played
// are checked and, only if Repair Saves & Logs can put something right, the player is asked Repair or Not now. The
// check is the patcher's own (patcher/vf1_close_check.py, with vf1_log_tools' very checks and repairs); all this DLL
// does is start it once, as the game opens, while settings.ini says [CheckLogs] Automatic=1 and names the Python and
// the patcher folder it was patched with (vf1_patcher.with_check_logs). That program only waits for this game to
// end (its process id), so nothing is read, shown or written while the game runs, and the game's own quit is never
// held up. Anything missing (the setting off, Python or the patcher moved): nothing is started.
// VF1Logs_CloseCheck: 0 not asked for, 1 started, 2 asked for but could not be started.
extern "C" __declspec(dllexport) volatile unsigned VF1Logs_CloseCheck = 0;

static bool WideAdd(wchar_t *out, unsigned cap, unsigned &n, const wchar_t *s) {
    for (unsigned i = 0; s[i]; ++i) {
        if (n + 1 >= cap) return false;
        out[n++] = s[i];
    }
    out[n] = 0;
    return true;
}

static bool WideNumber(wchar_t *out, unsigned cap, unsigned &n, unsigned value) {
    wchar_t digits[12];
    unsigned k = 0;
    do { digits[k++] = (wchar_t)(L'0' + value % 10); value /= 10; } while (value && k < 11);
    wchar_t text[12];
    for (unsigned i = 0; i < k; ++i) text[i] = digits[k - 1 - i];
    text[k] = 0;
    return WideAdd(out, cap, n, text);
}

static bool IsFile(const wchar_t *path) {
    DWORD a = GetFileAttributesW(path);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static void StartCloseCheck() {
    wchar_t ini[MAX_PATH];
    Beside(L"settings.ini", ini);
    if (GetPrivateProfileIntW(L"CheckLogs", L"Automatic", 0, ini) != 1) return;
    VF1Logs_CloseCheck = 2;
    static wchar_t python[MAX_PATH], patcher[MAX_PATH], script[MAX_PATH], exe[MAX_PATH], line[4 * MAX_PATH + 64];
    if (!GetPrivateProfileStringW(L"CheckLogs", L"Python", L"", python, MAX_PATH, ini) || !IsFile(python)) return;
    if (!GetPrivateProfileStringW(L"CheckLogs", L"Patcher", L"", patcher, MAX_PATH, ini)) return;
    unsigned n = 0;
    if (!WideAdd(script, MAX_PATH, n, patcher)) return;
    if (n && script[n - 1] != L'\\' && !WideAdd(script, MAX_PATH, n, L"\\")) return;
    if (!WideAdd(script, MAX_PATH, n, L"vf1_close_check.py") || !IsFile(script)) return;
    DWORD got = GetModuleFileNameW(0, exe, MAX_PATH);
    if (got == 0 || got >= MAX_PATH) return;
    unsigned cap = sizeof(line) / sizeof(line[0]);
    n = 0;
    if (!WideAdd(line, cap, n, L"\"") || !WideAdd(line, cap, n, python) || !WideAdd(line, cap, n, L"\" \"")
        || !WideAdd(line, cap, n, script) || !WideAdd(line, cap, n, L"\" --pid ")
        || !WideNumber(line, cap, n, GetCurrentProcessId()) || !WideAdd(line, cap, n, L" --exe \"")
        || !WideAdd(line, cap, n, exe) || !WideAdd(line, cap, n, L"\"")) return;
    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    Zero(&si, sizeof(si));
    Zero(&pi, sizeof(pi));
    si.cb = sizeof(si);
    if (!CreateProcessW(python, line, 0, 0, FALSE, CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, 0, patcher, &si, &pi))
        return;
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    VF1Logs_CloseCheck = 1;
}

extern "C" __declspec(dllexport) int __cdecl VF1Logs_Startup() {
    static bool started = false;
    if (started) return (int)VF1Logs_Status.installed;
    started = true;
    DWORD n = GetModuleFileNameW(ThisModule, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 0;
    unsigned cut = n;
    while (cut > 0 && Folder[cut - 1] != L'\\') --cut;
    if (!cut) return 0;
    Folder[cut] = 0;
    bool on = SettingOn();
    VF1Logs_Status.requested = on ? 1u : 0u;
    if (!on || !PinsMatch()) return 0;
    LoadStatistics();
    static Plan plan;
    if (!PlanHooks(plan)) return 0;
    VF1Logs_Status.resolved = 1;
    if (Apply(plan)) {
        VF1Logs_Status.installed = 1;
        StartCloseCheck();   // Check logs automatically: only with the log installed (what it checks is mostly its own)
    }
    return (int)VF1Logs_Status.installed;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
