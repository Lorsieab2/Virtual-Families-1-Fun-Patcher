// family_stats.h -- the Family Statistics file: the counting, the same-family rules and the files. Shared, word for
// word, by the Virtual Families 1 patcher (native/vf1stats/) and the Virtual Families 2 patcher
// (runtime/native/b200stats/). It holds NO game address and reads no game memory: the companion DLL that includes it
// hands it the living family (FsLive) at the game's save, and the harness (family_stats_harness.cpp) hands it the
// same from a test's files.
//
// THE MODEL is the Virtual Villagers Fun Patcher's Village Statistics (native/statistics_export/ in that repo):
//   - every row counts exactly what its label says, and a row that cannot be counted exactly is left out;
//   - the statistics live in the patcher's own files, never in the save;
//   - they are bound to the LIVING family, not to the save slot: a save slot reused by a new family is a NEW family,
//     any person shared between the family recorded at the last save and the family now means the same family,
//     and a recorded family that cannot be read is never the same family;
//   - a file that is locked is never replaced, and an unreadable one is moved aside, never overwritten;
//   - the state file is versioned ("VF FAMILY STATISTICS v1"); any other version is never read.
//
// WHERE THE NUMBERS COME FROM. Virtual Families keeps no history (no birth, marriage or death is kept in the save),
// so every counted row is read from the slot's own Family History log (vf1logs.dll / vf2history_b200.dll), which
// writes each event as it happens; the "now" rows (family members at home, the oldest of them, the current
// generation) are the game's own memory at the save. Per save slot, beside the save:
//
//   <slot folder>\Logs\Family History\Family History <k>.txt      read, never written here
//   <slot folder>\Statistics\Family Statistics.txt                 the readable statistics, replaced at each save
//   <slot folder>\Statistics\Family Statistics.dat                 the state: version, log start, living family
//
// <slot folder> is "<save folder>\Virtual Families <1|2> Patcher\Save <N>". A new family or Start Over deletes that
// folder (Backups kept) through the log DLL, so a new family's statistics start empty with its log.
//
// WHICH RECORDS COUNT. The family's records are the log's records from its START: the first record, or the record
// after the last "Evict Family" or "Start Over" (everything before Evict Family belongs to the family that left), or,
// when the living family changed while the log saw no such record (the log was off), the end of the log at the save
// that found the change. The backfilled "Family Tree" record (no dates) counts for nothing.
#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include "family_stats_live.h"
#include "../common/long_path.h"   // a file past MAX_PATH (a deep save folder) by its long form
#include "../common/file_place.h"  // a file kept under its short name, or its longer place

enum {
    FS_WRITTEN = 1,        // the statistics and the state were written (the same family, or the first save)
    FS_NEW_FAMILY = 2,     // a different family: the old files were moved aside and new ones written
    FS_LOCKED = 3,         // the state file could not be opened: nothing was written (the next save retries)
    FS_FAILED = 4,         // a file could not be moved aside or written: the old state is kept (the next save retries)
    FS_TEXT_KEPT = 5,      // the state was written; the statistics file is locked and was not replaced
};

static const unsigned kFsMaxPeople = 30;
static const unsigned kFsMaxFiles = 4096;
static const unsigned kFsMaxFileBytes = 64u << 20;
static const unsigned kFsLine = 4096;    // a log or state line: a whole name (3,603 UTF-8 bytes) and its label

// ---------------------------------------------------------------- small helpers (no C runtime)
static unsigned FsLen(const char *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }
static bool FsStarts(const char *s, const char *p) { for (unsigned i = 0; p[i]; ++i) if (s[i] != p[i]) return false; return true; }
static bool FsEq(const char *a, const char *b) {
    for (unsigned i = 0;; ++i) { if (a[i] != b[i]) return false; if (!a[i]) return true; }
}
static void FsCopy(char *d, const char *s, unsigned cap) {
    unsigned i = 0;
    while (s && s[i] && i + 1 < cap) { d[i] = s[i]; ++i; }
    // never end inside a UTF-8 character: a cut name is cut where the companion's own text cuts it
    if (s && s[i] && ((unsigned char)s[i] & 0xC0u) == 0x80u) {
        while (i > 0 && ((unsigned char)d[i - 1] & 0xC0u) == 0x80u) --i;
        if (i > 0) --i;
    }
    if (cap) d[i] = 0;
}
static void FsZero(void *p, unsigned n) { volatile unsigned char *d = (volatile unsigned char *)p; for (unsigned i = 0; i < n; ++i) d[i] = 0; }

struct FsText {   // a text built in a heap buffer; anything past the end is dropped, never overrun
    char *buf; unsigned cap, n;
    void Init(char *b, unsigned c) { buf = b; cap = c; n = 0; if (c) buf[0] = 0; }
    FsText &S(const char *s) { while (s && *s && n + 1 < cap) buf[n++] = *s++; if (cap) buf[n] = 0; return *this; }
    FsText &U(unsigned v) {
        char d[12]; unsigned k = 0;
        do { d[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
        while (k && n + 1 < cap) buf[n++] = d[--k];
        if (cap) buf[n] = 0;
        return *this;
    }
    FsText &I(int v) { if (v < 0) { S("-"); return U(0u - (unsigned)v); } return U((unsigned)v); }
    FsText &X(unsigned v) {
        static const char hex[] = "0123456789ABCDEF";
        for (int k = 7; k >= 0; --k) { if (n + 1 < cap) buf[n++] = hex[(v >> (4 * k)) & 15u]; }
        if (cap) buf[n] = 0;
        return *this;
    }
    FsText &NL() { return S("\r\n"); }
};

static void *FsAlloc(unsigned n) { return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, n); }
static void FsFree(void *p) { if (p) HeapFree(GetProcessHeap(), 0, p); }

// ---------------------------------------------------------------- files
enum { FS_READ_OK = 0, FS_READ_MISSING, FS_READ_LOCKED };

// The whole file into a new heap buffer (nul-terminated); the caller frees it.
static int FsReadFile(const char *path, char **out, unsigned *len) {
    *out = 0; *len = 0;
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING,
                                   FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        return e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND ? FS_READ_MISSING : FS_READ_LOCKED;
    }
    DWORD high = 0, size = GetFileSize(h, &high);
    if (size == INVALID_FILE_SIZE || high || size > kFsMaxFileBytes) { CloseHandle(h); return FS_READ_LOCKED; }
    char *b = (char *)FsAlloc(size + 1);
    DWORD got = 0;
    BOOL ok = b && (size == 0 || ReadFile(h, b, size, &got, 0));
    CloseHandle(h);
    if (!ok || got != size) { FsFree(b); return FS_READ_LOCKED; }
    b[size] = 0;
    *out = b; *len = size;
    return FS_READ_OK;
}

static bool FsExists(const char *path) { return vf2_long_GetFileAttributes(path) != INVALID_FILE_ATTRIBUTES; }

// Every path buffer of the files: room for a slot folder below a save folder up to MAX_PATH and the deepest name in
// it (a log file, a set-aside name). A path past MAX_PATH (a deep save folder) goes by its long form (long_path.h).
static const unsigned kFsPathCap = MAX_PATH + 192;

// Written whole to "<path>.tmp", then put in place in one step. A file in place that is locked (open in another
// program) is never replaced: the temporary file is removed and false returned.
static bool FsReplace(const char *path, const char *text, unsigned len) {
    char tmp[kFsPathCap + 16];
    FsText t; t.Init(tmp, sizeof(tmp)); t.S(path).S(".tmp");
    if (t.n + 1 >= sizeof(tmp)) return false;
    HANDLE h = vf2_long_CreateFile(tmp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD w = 0;
    BOOL ok = WriteFile(h, text, len, &w, 0) && w == len && FlushFileBuffers(h);
    CloseHandle(h);
    if (!ok || !vf2_long_MoveFileEx(tmp, path, MOVEFILE_REPLACE_EXISTING)) {
        vf2_long_DeleteFile(tmp);
        return false;
    }
    return true;
}

// What an earlier family's file is called: shorter beside the file's short name ("Statistics.previous-<stamp>-<k>.dat").
static const char *FsPrevious(const char *path) {
    unsigned n = FsLen(path);
    while (n > 0 && path[n - 1] != '\\') --n;
    return FsStarts(path + n, "Statistics.") ? "previous" : "previous-family";
}

// "<base>.<why>-<stamp>-<n><ext>" for the first n whose name is free; the file is moved there (never over another
// file, never deleted). True when it was moved or there was nothing to move.
static bool FsMoveAside(const char *path, const char *why, unsigned long long stamp, char *moved = 0, unsigned cap = 0) {
    if (!FsExists(path)) return true;
    unsigned n = FsLen(path), dot = n;
    while (dot > 0 && path[dot - 1] != '.' && path[dot - 1] != '\\') --dot;
    if (dot == 0 || path[dot - 1] != '.') dot = n + 1;
    for (unsigned k = 0; k < 1000; ++k) {
        char aside[kFsPathCap + 32];
        FsText t; t.Init(aside, sizeof(aside));
        for (unsigned i = 0; i + 1 < dot && i < n; ++i) { char c[2] = { path[i], 0 }; t.S(c); }
        t.S(".").S(why).S("-");
        char num[24]; FsText s; s.Init(num, sizeof(num));
        unsigned long long v = stamp; char d[24]; unsigned m = 0;
        do { d[m++] = (char)('0' + (unsigned)(v % 10)); v /= 10; } while (v && m < 22);
        while (m) { char c[2] = { d[--m], 0 }; s.S(c); }
        t.S(num).S("-").U(k);
        if (dot <= n) t.S(path + dot - 1);
        if (t.n + 1 >= sizeof(aside)) return false;
        if (vf2_long_MoveFileEx(path, aside, MOVEFILE_WRITE_THROUGH)) { if (moved) FsCopy(moved, aside, cap); return true; }
        if (!FsExists(aside)) return false;     // the name was free and the move still failed (locked)
    }
    return false;
}

// ---------------------------------------------------------------- the same family (VV's roster_match.c, for VF)
// Two people are the same when they are in the same household slot (a slot never moves while its person lives)
// with the same fingerprint (strong: survives a rename) or the same name (weak: names repeat). The recorded family
// and the family now are the same family when ANY strong match is found; otherwise only when weak matches are a
// strict majority of the smaller family. Each recorded person is matched at most once. An empty family on either
// side gives nothing to compare: the same family.
static int FsSamePerson(const FsPerson &a, const FsPerson &b) {
    if (a.slot != b.slot) return 0;
    if (a.fp && b.fp && a.fp == b.fp) return 2;
    return FsEq(a.name, b.name) ? 1 : 0;
}

static bool FsSameFamily(const FsPerson *was, int wasCount, const FsPerson *now, int nowCount) {
    if (wasCount <= 0 || nowCount <= 0) return true;
    for (int j = 0; j < nowCount; ++j)
        for (int i = 0; i < wasCount; ++i)
            if (FsSamePerson(was[i], now[j]) == 2) return true;
    bool used[kFsMaxPeople];
    for (unsigned i = 0; i < kFsMaxPeople; ++i) used[i] = false;
    int matched = 0;
    for (int j = 0; j < nowCount; ++j)
        for (int i = 0; i < wasCount && i < (int)kFsMaxPeople; ++i)
            if (!used[i] && FsSamePerson(was[i], now[j])) { used[i] = true; ++matched; break; }
    int smaller = wasCount < nowCount ? wasCount : nowCount;
    return matched * 2 > smaller;
}

// ---------------------------------------------------------------- the state file
// VF FAMILY STATISTICS v1 game=<1|2>
// log=<the first heading of Family History 1.txt, or "-">
// start=<index of the family's first record across the log's files>
// seen=<how many records the log held at that save>
// people=<n>
// <slot><TAB><fingerprint, 8 hex digits><TAB><name>        (n lines)
struct FsState {
    char logFirst[160];
    unsigned start;
    unsigned seen;
    int count;
    FsPerson people[kFsMaxPeople];
};

enum { FS_STATE_OK = 0, FS_STATE_MISSING, FS_STATE_LOCKED, FS_STATE_DAMAGED };

static bool FsLineAt(const char *&p, char *out, unsigned cap) {   // the next line (no line end); false at the end
    if (!*p) return false;
    unsigned k = 0;
    while (*p && *p != '\n') { if (*p != '\r' && k + 1 < cap) out[k++] = *p; ++p; }
    if (*p == '\n') ++p;
    out[k] = 0;
    return true;
}

static bool FsNumber(const char *s, unsigned *v) {
    unsigned x = 0;
    if (!*s) return false;
    for (; *s; ++s) { if (*s < '0' || *s > '9' || x > 100000000u) return false; x = x * 10 + (unsigned)(*s - '0'); }
    *v = x;
    return true;
}

static bool FsHex(const char *s, unsigned n, unsigned *v) {
    unsigned x = 0;
    for (unsigned i = 0; i < n; ++i) {
        char c = s[i];
        unsigned d = c >= '0' && c <= '9' ? (unsigned)(c - '0') : c >= 'A' && c <= 'F' ? (unsigned)(c - 'A' + 10) : 99u;
        if (d > 15) return false;
        x = x * 16 + d;
    }
    *v = x;
    return true;
}

static int FsParseState(const char *text, int game, FsState &st) {
    FsZero(&st, sizeof(st));
    static char line[kFsLine];
    const char *p = text;
    char header[48];
    FsText h; h.Init(header, sizeof(header)); h.S("VF FAMILY STATISTICS v1 game=").U((unsigned)game);
    if (!FsLineAt(p, line, sizeof(line)) || !FsEq(line, header)) return FS_STATE_DAMAGED;
    if (!FsLineAt(p, line, sizeof(line)) || !FsStarts(line, "log=")) return FS_STATE_DAMAGED;
    FsCopy(st.logFirst, line + 4, sizeof(st.logFirst));
    if (!FsLineAt(p, line, sizeof(line)) || !FsStarts(line, "start=") || !FsNumber(line + 6, &st.start)) return FS_STATE_DAMAGED;
    if (!FsLineAt(p, line, sizeof(line)) || !FsStarts(line, "seen=") || !FsNumber(line + 5, &st.seen)) return FS_STATE_DAMAGED;
    unsigned n = 0;
    if (!FsLineAt(p, line, sizeof(line)) || !FsStarts(line, "people=") || !FsNumber(line + 7, &n) || n > kFsMaxPeople)
        return FS_STATE_DAMAGED;
    for (unsigned i = 0; i < n; ++i) {
        if (!FsLineAt(p, line, sizeof(line))) return FS_STATE_DAMAGED;
        unsigned slot = 0, k = 0;
        while (line[k] >= '0' && line[k] <= '9' && k < 3) { slot = slot * 10 + (unsigned)(line[k] - '0'); ++k; }
        if (k == 0 || slot >= kFsMaxPeople || line[k] != '\t') return FS_STATE_DAMAGED;
        unsigned fp = 0;
        if (!FsHex(line + k + 1, 8, &fp) || line[k + 9] != '\t') return FS_STATE_DAMAGED;
        st.people[i].slot = (int)slot;
        st.people[i].fp = fp;
        FsCopy(st.people[i].name, line + k + 10, sizeof(st.people[i].name));
    }
    while (FsLineAt(p, line, sizeof(line))) if (line[0]) return FS_STATE_DAMAGED;   // nothing after the people
    st.count = (int)n;
    return FS_STATE_OK;
}

static int FsReadState(const char *path, int game, FsState &st) {
    char *text = 0; unsigned len = 0;
    int r = FsReadFile(path, &text, &len);
    if (r == FS_READ_MISSING) { FsZero(&st, sizeof(st)); return FS_STATE_MISSING; }
    if (r != FS_READ_OK) return FS_STATE_LOCKED;
    int s = FsParseState(text, game, st);
    FsFree(text);
    return s;
}

static unsigned FsStateText(char *buf, unsigned cap, int game, const char *logFirst, unsigned start, unsigned seen,
                            const FsPerson *people, int count) {
    FsText t; t.Init(buf, cap);
    t.S("VF FAMILY STATISTICS v1 game=").U((unsigned)game).NL();
    t.S("log=").S(logFirst[0] ? logFirst : "-").NL();
    t.S("start=").U(start).NL();
    t.S("seen=").U(seen).NL();
    t.S("people=").U((unsigned)count).NL();
    for (int i = 0; i < count; ++i) {
        t.U((unsigned)people[i].slot).S("\t").X(people[i].fp).S("\t");
        for (const char *s = people[i].name; *s; ++s) { char c[2] = { *s == '\t' || *s == '\r' || *s == '\n' ? ' ' : *s, 0 }; t.S(c); }
        t.NL();
    }
    return t.n;
}

// ---------------------------------------------------------------- the log
// Every record of the slot's log, in order, across "Family History 1.txt", "2", ... A record is its heading line
// ("[when] <Kind> <n>") and the lines after it up to the next heading.
// The log is read one file at a time (every file the writer can make, never all of them in memory at once).
struct FsLog { const char *root; unsigned count; char first[160]; };

static void FsLogPath(const char *root, unsigned k, char *out, unsigned cap) {
    FsText t; t.Init(out, cap);
    t.S(root).S("\\Logs\\Family History\\Family History ").U(k).S(".txt");
    file_place(out, cap);
}

// A file's size and last-write time: the same while nobody wrote to it.
struct FsStamp { DWORD sizeHigh, sizeLow; FILETIME written; };

static bool FsStampOf(const char *path, FsStamp &s) {
    WIN32_FILE_ATTRIBUTE_DATA d;
    if (!vf2_long_GetFileAttributesEx(path, GetFileExInfoStandard, &d) || (d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY))
        return false;
    s.sizeHigh = d.nFileSizeHigh;
    s.sizeLow = d.nFileSizeLow;
    s.written = d.ftLastWriteTime;
    return true;
}

static bool FsSameStamp(const FsStamp &a, const FsStamp &b) {
    return a.sizeHigh == b.sizeHigh && a.sizeLow == b.sizeLow && a.written.dwLowDateTime == b.written.dwLowDateTime
        && a.written.dwHighDateTime == b.written.dwHighDateTime;
}

// The first file's first heading, kept while that file is as it was when it was read.
static struct { bool ready; char root[kFsPathCap]; FsStamp stamp; char first[160]; } FsFirst;

// How many files the log has, and its identity: its first record's heading (a log started again has another).
static bool FsLogRead(const char *root, FsLog &log) {
    FsZero(&log, sizeof(log));
    log.root = root;
    for (unsigned k = 1; k <= kFsMaxFiles; ++k) {
        char path[kFsPathCap];
        FsLogPath(root, k, path, sizeof(path));
        if (!FsExists(path)) break;
        log.count = k;
    }
    if (log.count) {
        char path[kFsPathCap];
        FsLogPath(root, 1, path, sizeof(path));
        FsStamp stamp;
        const bool stamped = FsStampOf(path, stamp);
        if (stamped && FsFirst.ready && FsEq(FsFirst.root, root) && FsSameStamp(FsFirst.stamp, stamp)) {
            FsCopy(log.first, FsFirst.first, sizeof(log.first));
            return true;
        }
        FsFirst.ready = false;
        char *text = 0; unsigned len = 0;
        if (FsReadFile(path, &text, &len) != FS_READ_OK) return false;
        const char *p = text;
        static char line[kFsLine];
        while (FsLineAt(p, line, sizeof(line))) if (line[0] == '[') { FsCopy(log.first, line, sizeof(log.first)); break; }
        FsFree(text);
        if (stamped && FsLen(root) + 1 < sizeof(FsFirst.root)) {
            FsCopy(FsFirst.root, root, sizeof(FsFirst.root));
            FsFirst.stamp = stamp;
            FsCopy(FsFirst.first, log.first, sizeof(FsFirst.first));
            FsFirst.ready = true;
        }
    }
    return true;
}

// The kind of a heading line: "[2026-10-24 12:34:56] Birth 3" -> "Birth"; the date into `when`.
static bool FsHeading(const char *line, char *kind, unsigned cap, char *when, unsigned wcap) {
    if (line[0] != '[') return false;
    unsigned i = 1, k = 0;
    while (line[i] && line[i] != ']') { if (k + 1 < wcap) when[k++] = line[i]; ++i; }
    when[k] = 0;
    if (line[i] != ']' || line[i + 1] != ' ') return false;
    i += 2;
    unsigned end = FsLen(line), cut = end;
    while (cut > i && line[cut - 1] >= '0' && line[cut - 1] <= '9') --cut;
    if (cut == end || cut <= i || line[cut - 1] != ' ') return false;
    k = 0;
    for (unsigned j = i; j + 1 < cut && k + 1 < cap; ++j) kind[k++] = line[j];
    kind[k] = 0;
    return k > 0;
}

// ---------------------------------------------------------------- the counts
struct FsTally { char what[120]; unsigned n; };
static const unsigned kFsTallies = 48;
struct FsList {
    FsTally rows[kFsTallies];
    unsigned count, other;
    void Add(const char *what) {
        for (unsigned i = 0; i < count; ++i) if (FsEq(rows[i].what, what)) { ++rows[i].n; return; }
        if (count < kFsTallies) { FsCopy(rows[count].what, what, sizeof(rows[count].what)); rows[count].n = 1; ++count; }
        else ++other;
    }
};

struct FsCounts {
    unsigned records;               // the family's records counted (backfilled ones are not)
    char firstWhen[40];
    unsigned conceptions;
    unsigned births, single, twins, triplets;
    unsigned marriages, remarriages, sameSex;
    unsigned divorces;
    unsigned arrived; FsList arrivedHow;
    unsigned leftHome; FsList leftHow;
    unsigned deaths; FsList causes;
    int oldestDeath; char oldestDeathName[sizeof(((FsPerson *)0)->name)];
    unsigned generations;
    unsigned events, email, popup;
    unsigned revived, rollDice, pickEvent, renamed;
};

// One record's lines, read for the rows it adds to.
static void FsCountRecord(FsCounts &c, const char *kind, const char *when, const char *body) {
    char line[kFsLine];
    const char *p = body;
    if (FsEq(kind, "Family Tree")) return;                 // backfilled from the save: no event of its own
    if (!c.records) FsCopy(c.firstWhen, when, sizeof(c.firstWhen));
    ++c.records;
    if (FsEq(kind, "Conception")) { ++c.conceptions; return; }
    if (FsEq(kind, "Birth")) {
        ++c.births;
        while (FsLineAt(p, line, sizeof(line))) {
            if (FsEq(line, "  Born as: Twin")) ++c.twins;
            else if (FsEq(line, "  Born as: Triplet")) ++c.triplets;
            else if (FsEq(line, "  Born as: Single birth")) ++c.single;
        }
        return;
    }
    if (FsEq(kind, "Marriage")) {
        ++c.marriages;
        char top[40] = "", sexA[24] = "", sexB[24] = "";
        while (FsLineAt(p, line, sizeof(line))) {
            if (FsEq(line, "  Remarried: yes")) ++c.remarriages;
            if (line[0] == ' ' && line[1] == ' ' && line[2] != ' ') {
                unsigned k = 0;
                while (line[2 + k] && line[2 + k] != ':' && k + 1 < sizeof(top)) { top[k] = line[2 + k]; ++k; }
                top[k] = 0;
            } else if (FsStarts(line, "    Sex: ")) {
                if (FsEq(top, "Family member") && !sexA[0]) FsCopy(sexA, line + 9, sizeof(sexA));
                if (FsEq(top, "Married") && !sexB[0]) FsCopy(sexB, line + 9, sizeof(sexB));
            }
        }
        if (sexA[0] && sexB[0] && FsEq(sexA, sexB)) ++c.sameSex;
        return;
    }
    if (FsEq(kind, "Divorce")) { ++c.divorces; return; }
    if (FsEq(kind, "Arrived")) {
        // Before 2026-12-03 Revive a Family Member wrote an "Arrived" record ("How: Revived (Revive a Family
        // Member)"); it now writes "Revived", as Virtual Families 1 does. An old one is a revival, not one who joined.
        bool how = false;
        while (FsLineAt(p, line, sizeof(line))) if (FsStarts(line, "  How: ")) {
            if (FsStarts(line + 7, "Revived")) { ++c.revived; return; }
            ++c.arrived;
            c.arrivedHow.Add(line + 7);
            how = true;
            break;
        }
        if (!how) { ++c.arrived; c.arrivedHow.Add("(not said)"); }
        return;
    }
    if (FsEq(kind, "Left Home")) {
        ++c.leftHome;
        bool what = false;
        while (FsLineAt(p, line, sizeof(line))) {
            if (!FsStarts(line, "  What happened: ")) continue;
            const char *v = line + 17;
            unsigned n = FsLen(v);
            static const char college[] = " is going to college!";
            unsigned m = sizeof(college) - 1;
            c.leftHow.Add(n > m && FsEq(v + n - m, college) ? "Went to college" : v);   // the name is not the reason
            what = true;
            break;
        }
        if (!what) c.leftHow.Add("(not said)");
        return;
    }
    if (FsEq(kind, "Death")) {
        ++c.deaths;
        static char name[sizeof(((FsPerson *)0)->name)];
        name[0] = 0;
        bool cause = false;
        while (FsLineAt(p, line, sizeof(line))) {
            if (FsStarts(line, "  Name: ")) FsCopy(name, line + 8, sizeof(name));
            else if (FsStarts(line, "  Cause of death: ")) { c.causes.Add(line + 18); cause = true; }
            else if (FsStarts(line, "  Age at death: ")) {
                unsigned age = 0;
                if (FsNumber(line + 16, &age) && (int)age > c.oldestDeath) {
                    c.oldestDeath = (int)age;
                    FsCopy(c.oldestDeathName, name, sizeof(c.oldestDeathName));
                }
            }
        }
        if (!cause) c.causes.Add("(not said)");
        return;
    }
    if (FsEq(kind, "Generation") || FsEq(kind, "New Generation")) { ++c.generations; return; }
    if (FsEq(kind, "Random Event")) {
        ++c.events;
        while (FsLineAt(p, line, sizeof(line))) {
            if (FsStarts(line, "  Email Event: ")) { ++c.email; break; }
            if (FsStarts(line, "  Popup Event: ")) { ++c.popup; break; }
        }
        return;
    }
    if (FsEq(kind, "Revived")) { ++c.revived; return; }
    if (FsEq(kind, "Roll the Dice")) { ++c.rollDice; return; }
    if (FsEq(kind, "Pick an Event")) { ++c.pickEvent; return; }
    if (FsEq(kind, "Renamed")) { ++c.renamed; return; }
}

// A record that carries the family on to someone new without changing families: the heir of Next Generation
// ("New Generation", or a "Generation" record with "How: Heir ...") or Adopt New Person ("How: Adopt New Person").
// Its "Name:" is the heir. A founder ("How: Founder ...") is not: that is a new family.
static bool FsHeirRecord(const char *kind, const char *body, char *name, unsigned cap) {
    bool heir = FsEq(kind, "New Generation"), adopt = FsEq(kind, "Generation");
    if (!heir && !adopt) return false;
    char line[kFsLine];
    const char *p = body;
    name[0] = 0;
    while (FsLineAt(p, line, sizeof(line))) {
        if (FsStarts(line, "  Name: ") && !name[0]) FsCopy(name, line + 8, cap);
        if (adopt && (FsEq(line, "  How: Adopt New Person") || FsStarts(line, "  How: Heir"))) heir = true;
    }
    return heir && name[0];
}

static const unsigned kFsHeirs = 8;
struct FsScan {
    unsigned total;
    int lastBoundary;
    unsigned heirs;                 // heirs named after `seen` and after the last boundary
    char heir[kFsHeirs][sizeof(((FsPerson *)0)->name)];
};

// ---------------------------------------------------------------- the walk, kept between saves
// A save used to read every file of the log twice. The log only grows at its newest file (the writer starts a new file
// every 2000 records), so each walk now keeps where it stood after the files before the newest one (FsMark), and the
// next save starts there when every one of those files is as it was (the same size and last-write time, taken before
// the file was read) and the walk asks the same of them. The newest file is always read. The result is the result of
// a walk from the first file, byte for byte (tests/test_family_statistics.py); anything else is walked from the start.
static void FsMove(void *to, const void *from, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)to;
    const unsigned char *s = (const unsigned char *)from;
    for (unsigned i = 0; i < n; ++i) d[i] = s[i];
}

struct FsMark {
    bool ready, counted;            // `counted`: a walk that counts (FsCounts), else one that only scans
    char root[kFsPathCap];
    unsigned files;                 // the files walked: 1..files, every file but the newest at that save
    unsigned start, seen;           // the walk's own
    FsStamp stamps[kFsMaxFiles + 1];
    FsScan s;
    FsCounts c;
};
static FsMark FsMarks[2];           // [0] the scan, [1] the count

// Two values of `start` (or `seen`) walk files 1..files alike when they are equal, or when both are past every record
// of those files (`total`): no record there is then counted (or named as an heir) by either.
static bool FsSameFrom(unsigned a, unsigned b, unsigned total) { return a == b || (a >= total && b >= total); }

static bool FsMarkUsable(const FsMark &m, const FsLog &log, unsigned start, unsigned seen, bool counted) {
    if (!m.ready || m.counted != counted || !FsEq(m.root, log.root) || m.files < 1 || m.files >= log.count
        || !FsSameFrom(m.start, start, m.s.total) || !FsSameFrom(m.seen, seen, m.s.total))
        return false;
    for (unsigned f = 1; f <= m.files; ++f) {
        char path[kFsPathCap];
        FsLogPath(log.root, f, path, sizeof(path));
        FsStamp now;
        if (!FsStampOf(path, now) || !FsSameStamp(now, m.stamps[f])) return false;
    }
    return true;
}

// Walks every record, one file at a time. With `c`, counts the records from `start` (a boundary resets the counts:
// the family before it is not this one). Always finds the total, the last boundary, and the heirs named in records
// from `seen` on. False when a log file cannot be read. With `mark`, starts where the last such walk stood when it
// may (above), and keeps where this one stands after every file but the newest.
static bool FsWalk(const FsLog &log, unsigned start, unsigned seen, FsCounts *c, FsScan &s, FsMark *mark = 0) {
    unsigned from = 1;
    if (mark && FsMarkUsable(*mark, log, start, seen, c != 0)) {
        FsMove(&s, &mark->s, sizeof(s));
        if (c) FsMove(c, &mark->c, sizeof(*c));
        from = mark->files + 1;
    } else {
        FsZero(&s, sizeof(s));
        s.lastBoundary = -1;
        if (mark) {
            mark->ready = false;
            mark->files = 0;
            if (FsLen(log.root) + 1 >= sizeof(mark->root)) mark = 0;     // a root it could not hold whole: no mark
        }
    }
    static char kind[64], when[64], line[kFsLine];
    for (unsigned f = from; f <= log.count; ++f) {
        char path[kFsPathCap];
        FsLogPath(log.root, f, path, sizeof(path));
        if (mark && f < log.count && !FsStampOf(path, mark->stamps[f])) mark = 0;   // taken before the file is read
        char *text = 0; unsigned len = 0;
        int r = FsReadFile(path, &text, &len);
        if (r == FS_READ_MISSING) break;
        if (r != FS_READ_OK) return false;
        const char *p = text;
        while (*p) {
            if (!FsLineAt(p, line, sizeof(line))) break;
            if (!FsHeading(line, kind, sizeof(kind), when, sizeof(when))) continue;
            unsigned index = s.total++;
            bool boundary = FsEq(kind, "Evict Family") || FsEq(kind, "Start Over");
            if (boundary) {
                s.lastBoundary = (int)index;
                s.heirs = 0;
                if (c && index >= start) FsZero(c, sizeof(*c));
                continue;
            }
            bool counted = c && index >= start;
            bool heirs = index >= seen && (FsEq(kind, "New Generation") || FsEq(kind, "Generation"));
            if (!counted && !heirs) continue;
            const char *end = p;          // the record's body: up to the next heading
            while (*end) {
                if (end[0] == '[' && (end == text || end[-1] == '\n')) break;
                while (*end && *end != '\n') ++end;
                if (*end == '\n') ++end;
            }
            unsigned blen = (unsigned)(end - p);
            char *body = (char *)FsAlloc(blen + 1);
            if (body) {
                for (unsigned i = 0; i < blen; ++i) body[i] = p[i];
                body[blen] = 0;
                if (counted) FsCountRecord(*c, kind, when, body);
                if (heirs && s.heirs < kFsHeirs && FsHeirRecord(kind, body, s.heir[s.heirs], sizeof(s.heir[0]))) ++s.heirs;
                FsFree(body);
            }
            p = end;
        }
        FsFree(text);
        if (mark && f + 1 == log.count) {                  // every file but the newest walked: kept for the next save
            FsCopy(mark->root, log.root, sizeof(mark->root));
            mark->counted = c != 0;
            mark->files = f;
            mark->start = start;
            mark->seen = seen;
            FsMove(&mark->s, &s, sizeof(s));
            if (c) FsMove(&mark->c, c, sizeof(*c));
            mark->ready = true;
        }
    }
    return true;
}

// An heir the log named since the last save is at home now: the family went on to its next generation.
static bool FsHeirAtHome(const FsScan &s, const FsPerson *now, int count) {
    for (unsigned h = 0; h < s.heirs; ++h)
        for (int i = 0; i < count; ++i)
            if (FsEq(s.heir[h], now[i].name)) return true;
    return false;
}

// ---------------------------------------------------------------- the readable file
static void FsRow(FsText &t, const char *label, unsigned v) { t.S(label).S(": ").U(v).NL(); }
static void FsSub(FsText &t, const char *label, unsigned v) { t.S("  ").S(label).S(": ").U(v).NL(); }
static void FsSubs(FsText &t, const FsList &l) {
    for (unsigned i = 0; i < l.count; ++i) FsSub(t, l.rows[i].what, l.rows[i].n);
    if (l.other) FsSub(t, "Other", l.other);
}

static unsigned FsStatisticsText(char *buf, unsigned cap, const FsLive &live, const FsCounts &c) {
    FsText t; t.Init(buf, cap);
    t.S("Family Statistics").NL();
    t.S("Family: ").S(live.family && live.family[0] ? live.family : "(no name)").S(" (Save ").U((unsigned)live.saveSlot).S(")").NL();
    t.S("Written at the game's save: ").S(live.when ? live.when : "").NL();
    t.S("Counted from: this family's Family History log, ").U(c.records).S(c.records == 1 ? " record" : " records");
    if (c.records) t.S(" from ").S(c.firstWhen).S(" on");
    t.S(". Events from before the log began are not in it, and the backfilled Family Tree record is not counted.").NL();
    t.NL();
    t.S("Now").NL();
    FsRow(t, "Family members at home", (unsigned)live.count);
    int oldest = -1;
    for (int i = 0; i < live.count; ++i) if (live.people[i].age > oldest) oldest = live.people[i].age;
    if (oldest >= 0) {
        t.S("Oldest family member at home: ");
        bool first = true;
        for (int i = 0; i < live.count; ++i)
            if (live.people[i].age == oldest) { if (!first) t.S(", "); t.S(live.people[i].name); first = false; }
        t.S(" (").U((unsigned)oldest).S(")").NL();
    } else {
        t.S("Oldest family member at home: (nobody at home)").NL();
    }
    FsRow(t, "Current generation", live.generation < 0 ? 0u : (unsigned)live.generation);
    t.NL();
    t.S("Counted from the log").NL();
    FsRow(t, "Generations begun", c.generations);
    FsRow(t, "Babies conceived", c.conceptions);
    FsRow(t, "Babies born", c.births);
    FsSub(t, "Single births", c.single);
    FsSub(t, "Babies born as twins", c.twins);
    FsSub(t, "Babies born as triplets", c.triplets);
    FsRow(t, "Marriages", c.marriages);
    FsSub(t, "Remarriages", c.remarriages);
    FsSub(t, "Same-sex marriages", c.sameSex);
    FsRow(t, "Divorces", c.divorces);
    FsRow(t, "Family members who joined", c.arrived);
    FsSubs(t, c.arrivedHow);
    FsRow(t, "Family members who left home", c.leftHome);
    FsSubs(t, c.leftHow);
    FsRow(t, "Deaths", c.deaths);
    FsSubs(t, c.causes);
    if (c.deaths) t.S("Oldest age at death: ").U((unsigned)c.oldestDeath).S(" (").S(c.oldestDeathName).S(")").NL();
    else t.S("Oldest age at death: (no deaths)").NL();
    FsRow(t, "Family members revived", c.revived);         // Revive a Family Member: both games
    if (live.game == 2) FsRow(t, "Family members renamed", c.renamed);
    FsRow(t, "Random Events", c.events);
    FsSub(t, "Email Events", c.email);
    FsSub(t, "Popup Events", c.popup);
    if (live.game == 1) {
        FsRow(t, "Roll the Dice used", c.rollDice);
        FsRow(t, "Pick an Event used", c.pickEvent);
    }
    return t.n;
}

// ---------------------------------------------------------------- at the game's save
static void FsPath(char *out, unsigned cap, const char *root, const char *name) {
    FsText t; t.Init(out, cap); t.S(root).S("\\Statistics\\").S(name);
    file_place(out, cap);
}

// After the game saved slot live.saveSlot successfully: decide whose statistics these are, count, write.
static int FsAfterSave(const char *root, const FsLive &live) {
    static FsState st;
    static FsCounts counts;
    static FsLog log;
    char dat[kFsPathCap], txt[kFsPathCap];
    FsPath(dat, sizeof(dat), root, "Family Statistics.dat");
    FsPath(txt, sizeof(txt), root, "Family Statistics.txt");
    if (FsLen(dat) + 16 >= kFsPathCap) return FS_FAILED;      // never a cut name
    int count = live.count < 0 ? 0 : live.count > (int)kFsMaxPeople ? (int)kFsMaxPeople : live.count;

    int state = FsReadState(dat, live.game, st);
    if (state == FS_STATE_LOCKED) return FS_LOCKED;
    static FsScan scan;
    bool sameLog = false;
    if (!FsLogRead(root, log)) return FS_LOCKED;           // a log file that cannot be read: the next save retries
    sameLog = state == FS_STATE_OK && FsEq(st.logFirst, log.first[0] ? log.first : "-");
    if (!FsWalk(log, 0xFFFFFFFFu, sameLog ? st.seen : 0xFFFFFFFFu, 0, scan, &FsMarks[0])) return FS_LOCKED;

    bool newFamily = false;
    unsigned start = 0;
    if (state == FS_STATE_MISSING) {
        start = 0;                                          // the first save: the whole log is this family's
    } else if (state == FS_STATE_DAMAGED) {
        newFamily = true;                                   // never the same family; nothing old is credited
        start = scan.total;
    } else if (FsSameFamily(st.people, st.count, live.people, count) || (sameLog && FsHeirAtHome(scan, live.people, count))) {
        // the same people, or an heir the log named since the last save (Next Generation, Adopt New Person)
        start = !sameLog ? 0u : st.start > scan.total ? scan.total : st.start;
    } else {
        newFamily = true;
        if (!sameLog) start = 0;                            // the log began again with the new family
        else if (scan.lastBoundary >= 0 && (unsigned)scan.lastBoundary >= st.start) start = (unsigned)scan.lastBoundary + 1;
        else start = scan.total;                            // the log never saw the change: from now on
    }

    FsZero(&counts, sizeof(counts));
    static FsScan again;
    if (!FsWalk(log, start, 0xFFFFFFFFu, &counts, again, &FsMarks[1])) return FS_LOCKED;

    // The family recorded for the next save: the family now, or the one recorded when nobody is at home now.
    const FsPerson *keep = count ? live.people : st.people;
    int keepCount = count ? count : (state == FS_STATE_OK && !newFamily ? st.count : 0);
    unsigned cap = 64u * 1024u;
    char *buf = (char *)FsAlloc(cap);
    if (!buf) return FS_FAILED;
    file_make_parents(dat);
    file_make_parents(txt);
    char aside[kFsPathCap + 32];
    aside[0] = 0;
    if (newFamily) {
        // The state first: until a new one is in place the old one says "another family", so a failure anywhere
        // here leaves the next save to find the change again. Nothing is deleted.
        unsigned long long stamp = GetTickCount64();
        if (!FsMoveAside(dat, state == FS_STATE_DAMAGED ? "unreadable" : FsPrevious(dat), stamp, aside, sizeof(aside))) {
            FsFree(buf);
            return FS_FAILED;
        }
        if (!FsMoveAside(txt, FsPrevious(txt), stamp)) {
            if (aside[0]) vf2_long_MoveFileEx(aside, dat, MOVEFILE_WRITE_THROUGH);
            FsFree(buf);
            return FS_FAILED;
        }
    }
    unsigned n = FsStateText(buf, cap, live.game, log.first, start, scan.total, keep, keepCount);
    if (!FsReplace(dat, buf, n)) {
        if (aside[0]) vf2_long_MoveFileEx(aside, dat, MOVEFILE_WRITE_THROUGH);   // the old state back: next save retries
        FsFree(buf);
        return FS_FAILED;
    }
    n = FsStatisticsText(buf, cap, live, counts);
    bool text = FsReplace(txt, buf, n);
    FsFree(buf);
    if (!text) return FS_TEXT_KEPT;
    return newFamily ? FS_NEW_FAMILY : FS_WRITTEN;
}
