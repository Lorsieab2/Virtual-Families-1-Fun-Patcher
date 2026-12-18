// number_names.h -- Number Duplicate Names Automatically: the numbering and the save's Number Names file, shared word
// for word by the Virtual Families 1 patcher (native/vf1numbers/vf1numbers.cpp) and the Virtual Families 2 patcher
// (runtime/native/b200numbers/b200numbers.cpp). A port of the Virtual Villagers Fun Patcher's
// native/vvfp_number_names/vvfp_number_names.c (VV main 81623812 and later).
//
// The owner (2026-10-20, for the Virtual Villagers patcher): numbering family members who share a full name ("Chip
// Kenobi I", "Chip Kenobi II", ...) "must be ON BY DEFAULT" and done automatically, "so names are numbered in the game
// and in every log". Repair Saves & Logs' Number duplicate names numbers everyone the save and the logs know -- the
// living, the dead and the gone -- oldest first. This file does the part only the running game can do: the moment a
// baby is named, before anything else (the Family Tree, the log, Skin Tones) has seen the name.
//
// WHAT IT DECIDES (NnNext). Given the baby's whole name and the whole names of everyone living at home (UTF-8), the
// number the baby takes: when another living family member has that same full name (their own name without the Roman
// numeral a numbering gave it -- "Chip Kenobi II" is a Chip Kenobi), the next number after the highest such a family
// member holds, an unnumbered one counting as I: a living "Chip Kenobi" makes the baby "Chip Kenobi II"; a living
// "Chip Kenobi I" and "Chip Kenobi III", "Chip Kenobi IV". A name that is no one else's keeps its name (a Roman number
// only for real duplicates, the owner, 2026-10-08). A baby whose own name already ends in a numeral is left as it is.
// The family member who already had the name is never renamed here (the next Repair Saves & Logs makes them "I", in
// the save and every log at once, backed up first), and the caller gives the number only when the numbered name fits
// the game's name limit.
//
// THE FILE (one per save, in the save's own folder; the caller names it): UTF-8 text, a header line ("VF1 NUMBER NAMES
// v1" or "VF2 NUMBER NAMES v1": NN_HEADER), then "auto<TAB>on" or "auto<TAB>off" (no file, or no such line, is on:
// the Virtual Villagers patcher's per-village setting), then "used<TAB><name without its number><TAB><n>" lines.
// NUMBERS ARE NEVER GIVEN TWICE (the owner, 2026-10-20: "a new namesake gets the next free number after the highest
// ever used for that name (including dead/gone holders in the logs)"): Repair Saves & Logs writes the numbers the save
// and the logs know, and each number given here is added at once (NnGiven), so the number given is one past the
// highest of the living namesakes AND of every number the file keeps for the name, and a name the file keeps a number
// for is numbered even with no living namesake. A file whose first line is not the header is never replaced. Without
// a file name (the save is not known yet) only the living count, nothing is written, and the next Repair puts right
// anything that clashes.
//
// No C runtime: Win32 only, as every companion of both patchers.
#pragma once

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include "../common/long_path.h"   // a file past MAX_PATH (a deep save folder) by its long form

#ifndef NN_HEADER
#error "define NN_HEADER (the Number Names file's first line) before including number_names.h"
#endif

static const unsigned kNnFileMax = 262144;   // a bigger file is not read (and never replaced)
static const unsigned kNnNameMax = 1300;     // a whole name, UTF-8 (the longest name box: 1,200 bytes)
static const int kNnHighest = 3999;          // MMMCMXCIX: the last number Roman numerals write

static char gNnText[kNnFileMax + 1];         // the file read last
static unsigned gNnSize;
static bool gNnPresent;                      // the file read last is there (ours or not)
static bool gNnOurs;                         // ... and starts with NN_HEADER

static unsigned NnLen(const char *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }
static bool NnSame(const char *a, const char *b, unsigned n) {
    for (unsigned i = 0; i < n; ++i) if (a[i] != b[i]) return false;
    return true;
}
static void NnCopy(char *dst, const char *src, unsigned n) { for (unsigned i = 0; i < n; ++i) dst[i] = src[i]; }
static const char *NnNextLine(const char *line) {
    while (*line && *line != '\n') ++line;
    return *line ? line + 1 : 0;
}
static unsigned NnLineLen(const char *line) {
    unsigned n = 0;
    while (line[n] && line[n] != '\r' && line[n] != '\n') ++n;
    return n;
}

// The value of a Roman numeral word of `n` letters (I V X L C D M only); 0 when it is not one.
static int NnRomanValue(const char *word, unsigned n) {
    static const char letters[] = "IVXLCDM";
    static const int values[] = { 1, 5, 10, 50, 100, 500, 1000 };
    int total = 0;
    for (unsigned i = 0; i < n; ++i) {
        int v = 0, next = 0;
        for (unsigned k = 0; k < 7; ++k) {
            if (word[i] == letters[k]) v = values[k];
            if (i + 1 < n && word[i + 1] == letters[k]) next = values[k];
        }
        if (!v || (i + 1 < n && !next)) return 0;
        total += next > v ? -v : v;
    }
    return total > 0 ? total : 0;
}

// `n` (1..3999) in Roman numerals into out (at least 16 bytes); its length, 0 when out of range.
static unsigned NnRoman(int n, char *out) {
    static const int values[] = { 1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1 };
    static const char *const letters[] = { "M", "CM", "D", "CD", "C", "XC", "L", "XL", "X", "IX", "V", "IV", "I" };
    unsigned m = 0;
    if (n < 1 || n > kNnHighest) { out[0] = 0; return 0; }
    for (unsigned k = 0; k < 13; ++k) {
        while (n >= values[k]) {
            for (const char *p = letters[k]; *p; ++p) out[m++] = *p;
            n -= values[k];
        }
    }
    out[m] = 0;
    return m;
}

// The length of `name` without the numeral a numbering gives (its last word, of a name of two words or more, when
// that word is all I V X L C D M: vf1_genealogy / vf2_genealogy .unnumbered); *value its value (0 for none; a word of
// those letters is read as the letters add up, "IIII" as 4, and one that adds up to nothing as 1, as the Virtual
// Villagers patcher's DLL reads them).
static unsigned NnSplit(const char *name, int *value) {
    unsigned n = NnLen(name), space = n;
    *value = 0;
    while (space > 0 && name[space - 1] != ' ') --space;
    if (space <= 1 || space == n) return n;            // one word, or a name ending in a space
    for (unsigned k = space; k < n; ++k) {
        char c = name[k];
        if (c != 'I' && c != 'V' && c != 'X' && c != 'L' && c != 'C' && c != 'D' && c != 'M') return n;
    }
    int v = NnRomanValue(name + space, n - space);
    *value = v ? v : 1;
    return space - 1;
}

// The file at `path` into gNnText. True when it is there, whole and ours (NN_HEADER first, a UTF-8 BOM allowed).
static bool NnRead(const char *path) {
    gNnText[0] = 0;
    gNnSize = 0;
    gNnPresent = gNnOurs = false;
    if (!path || !path[0]) return false;
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING,
                                   FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    gNnPresent = true;
    DWORD got = 0;
    if (!ReadFile(h, gNnText, kNnFileMax, &got, 0) || got >= kNnFileMax) got = 0;
    CloseHandle(h);
    gNnText[got] = 0;
    unsigned start = got >= 3 && (unsigned char)gNnText[0] == 0xEF && (unsigned char)gNnText[1] == 0xBB
                     && (unsigned char)gNnText[2] == 0xBF ? 3u : 0u;
    unsigned hl = NnLen(NN_HEADER);
    if (got < start + hl || !NnSame(gNnText + start, NN_HEADER, hl)
        || (gNnText[start + hl] && gNnText[start + hl] != '\r' && gNnText[start + hl] != '\n')) {
        gNnText[0] = 0;
        return false;
    }
    gNnSize = got;
    gNnOurs = true;
    return true;
}

// The save's setting, from gNnText: false only for "auto<TAB>off" (no file, another file, no such line: on).
static bool NnAutoOn() {
    for (const char *line = gNnText; line && *line; line = NnNextLine(line)) {
        unsigned n = NnLineLen(line);
        if (n == 8 && NnSame(line, "auto\toff", 8)) return false;
        if (n == 7 && NnSame(line, "auto\ton", 7)) return true;
    }
    return true;
}

// The highest number gNnText keeps used for the name `key` (UTF-8, `kn` bytes, without its number); 0 for none.
static int NnRecorded(const char *key, unsigned kn) {
    int highest = 0;
    for (const char *line = gNnText; line && *line; line = NnNextLine(line)) {
        if (!NnSame(line, "used\t", 5)) continue;
        unsigned n = NnLineLen(line);
        if (n < 5 + kn + 2 || !NnSame(line + 5, key, kn) || line[5 + kn] != '\t') continue;
        int value = 0;
        unsigned digits = 0;
        for (unsigned k = 6 + kn; k < n; ++k) {
            if (line[k] < '0' || line[k] > '9' || ++digits > 4) { value = 0; break; }
            value = value * 10 + (line[k] - '0');
        }
        if (value > 0 && value <= kNnHighest && value > highest) highest = value;
    }
    return highest;
}

// The number the baby `name` takes (2..3999), or 0: the save's setting off, no name, a name already numbered, no
// namesake living or recorded, or no number left. `living`: the whole names of everyone else living at home.
// `file`: the save's Number Names file (0 or "" when the save is not known yet: only the living count).
static int NnNext(const char *file, const char *name, const char *const *living, int count) {
    int own = 0, highest = 0;
    if (!name || !name[0] || NnLen(name) >= kNnNameMax) return 0;
    unsigned n = NnSplit(name, &own);
    if (own || n != NnLen(name)) return 0;              // already numbered: left as it is
    for (int i = 0; living && i < count; ++i) {
        const char *other = living[i];
        if (!other || NnLen(other) >= kNnNameMax) continue;
        int value = 0;
        unsigned on = NnSplit(other, &value);
        if (on == n && NnSame(other, name, n) && (value ? value : 1) > highest) highest = value ? value : 1;
    }
    NnRead(file);
    if (!NnAutoOn()) return 0;                          // the save's setting is off
    int recorded = NnRecorded(name, n);
    if (recorded > highest) highest = recorded;         // a dead or gone namesake's number: never given again
    if (highest == 0 || highest >= kNnHighest) return 0;
    return highest + 1;
}

// Every folder of `path` up to its file, made when missing (CreateDirectory on each; one that is there is fine).
static void NnMakeFolders(const char *path) {
    char part[MAX_PATH * 2];
    unsigned n = NnLen(path);
    if (n >= sizeof part) return;
    for (unsigned i = 3; i < n; ++i) {                  // past "C:\" (or the "\\" of a share: its first folders fail)
        if (path[i] != '\\') continue;
        NnCopy(part, path, i);
        part[i] = 0;
        vf2_long_CreateDirectory(part, 0);
    }
}

// Adds "used<TAB><name><TAB><number>" to the save's file (a new file, the setting on, when there is none), through a
// temporary file moved over the old one. A file that is not ours (or could not be read) is never replaced. True when
// written. `name`: the baby's name as it was, without the number (UTF-8).
static bool NnGiven(const char *file, const char *name, int number) {
    static char out[kNnFileMax + kNnNameMax + 64];
    char digits[8], tmp[MAX_PATH * 2 + 16];
    if (!file || !file[0] || !name || !name[0] || number < 2 || number > kNnHighest) return false;
    unsigned fn = NnLen(file), nn = NnLen(name);
    if (fn + 10 >= sizeof tmp || nn >= kNnNameMax) return false;
    for (unsigned k = 0; k < nn; ++k) if (name[k] == '\t' || name[k] == '\r' || name[k] == '\n') return false;
    NnRead(file);
    if (gNnPresent && !gNnOurs) return false;
    unsigned m = 0;
    if (gNnOurs) {
        NnCopy(out, gNnText, gNnSize);
        m = gNnSize;
        if (m && out[m - 1] != '\n') out[m++] = '\n';
    } else {
        unsigned hl = NnLen(NN_HEADER);
        NnCopy(out, NN_HEADER, hl);
        m = hl;
        NnCopy(out + m, "\nauto\ton\n", 9);
        m += 9;
    }
    if (m + nn + 16 > kNnFileMax) return false;
    NnCopy(out + m, "used\t", 5);
    m += 5;
    NnCopy(out + m, name, nn);
    m += nn;
    out[m++] = '\t';
    unsigned d = 0;
    for (int v = number; v; v /= 10) digits[d++] = (char)('0' + v % 10);
    while (d) out[m++] = digits[--d];
    out[m++] = '\n';
    NnCopy(tmp, file, fn);
    NnCopy(tmp + fn, ".used-tmp", 10);
    NnMakeFolders(file);
    HANDLE h = vf2_long_CreateFile(tmp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD wrote = 0;
    BOOL ok = WriteFile(h, out, m, &wrote, 0) && wrote == m && FlushFileBuffers(h);
    CloseHandle(h);
    if (!ok || !vf2_long_MoveFileEx(tmp, file, MOVEFILE_REPLACE_EXISTING)) {
        vf2_long_DeleteFile(tmp);
        return false;
    }
    NnCopy(gNnText, out, m);
    gNnText[m] = 0;
    gNnSize = m;
    gNnPresent = gNnOurs = true;
    return true;
}
