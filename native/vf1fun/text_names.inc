// ---------------------------------------------------------------- names in this DLL's own windows
// The patcher's one rule for text in the save (patcher/vf1_text.py, vf1text.dll, native/vf1text/text_rule.inc): a
// Windows-1252 character is stored as its one byte, any other character as UTF-8, in the same string (all UTF-8 when
// the mix would read back differently); it is read per sequence: each well-formed UTF-8 sequence is its character,
// every other byte is Windows-1252 (its five unassigned bytes as Latin-1). A name typed in this DLL's own windows
// (Spawn Child, Adopt Outside Child) is stored by that rule, cut only between whole characters (the same cluster table,
// generated from vf1_text.py). The stock game shows such a name as Latin-1 letters where it must (the characters
// outside Windows-1252); Render Unicode with In-Game Fonts or Use Unicode Font show it as typed.
#include "../vf1text/extenders.inc"
#pragma warning(push)
#pragma warning(disable: 4505)   // text_rule.inc is shared with vf1text: its IsUtf8 and Decode are not used here
#include "../vf1text/text_rule.inc"
#pragma warning(pop)

static bool NameExtender(unsigned cp) {
    int lo = 0, hi = (int)(sizeof ExtenderRanges / sizeof ExtenderRanges[0]) - 1;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        if (cp < ExtenderRanges[mid][0]) hi = mid - 1;
        else if (cp > ExtenderRanges[mid][1]) lo = mid + 1;
        else return true;
    }
    return false;
}

// One limit for every name box (vf1text.dll / vf1font.dll, native/vf1text/names.inc): a name longer than
// its save field is kept there as its short form, the whole name in the save's Names file. Set by LoadTextCompanion
// when one of the two is installed; without them a name is only what fits its field.
typedef const char *(__cdecl *TextFullNameFn)(const char *stored);
typedef int (__cdecl *TextStoreNameFn)(const char *full, int room, char *out);
static TextFullNameFn TextFullName;
typedef int (__stdcall *TextActiveFn)();
static TextActiveFn TextActive;      // VF1Text_UnicodeTextActive: nonzero only once the text DLL's hooks are installed
static TextStoreNameFn TextStoreName;
typedef void (__cdecl *TextFlushNamesFn)();
static TextFlushNamesFn TextFlushNames;   // VF1Text_FlushNames: writes every Names record not in its file yet
typedef void (__cdecl *TextWholeNameFn)(void *impl);
static TextWholeNameFn TextDrawWholeName; // VF1Text_DrawWholeName: draw this name box's text whole (details_names.inc)

// `bytes` (n bytes of stored text) as UTF-16 by the per-sequence rule into out (at most cap units; a NUL follows).
// Returns the units written.
static int DecodeStoredW(const char *bytes, int n, wchar_t *out, int cap) {
    int k = 0;
    for (int i = 0; i < n;) {
        unsigned cp;
        int w = Utf8At((const unsigned char *)bytes + i, n - i, &cp);
        if (!w) { cp = SingleCp((unsigned char)bytes[i]); w = 1; }
        if (cp >= 0x10000) {
            if (k + 2 > cap) break;
            out[k++] = (wchar_t)(0xD800 + ((cp - 0x10000) >> 10));
            out[k++] = (wchar_t)(0xDC00 + ((cp - 0x10000) & 0x3FF));
        } else {
            if (k + 1 > cap) break;
            out[k++] = (wchar_t)cp;
        }
        i += w;
    }
    out[k] = 0;
    return k;
}

// The name in a save field (up to its NUL or `cap` bytes) as text for a window, by the one rule: the whole name when
// it is a short form. The result lives until four more names have been read.
static const wchar_t *NameW(const char *bytes, int cap = 64) {
    static wchar_t ring[4][VF1_NAME_BOX_BYTES + 8];
    static int next;
    wchar_t *out = ring[next];
    next = (next + 1) & 3;
    out[0] = 0;
    if (!bytes) return out;
    char field[64];
    if (TextFullName && cap < (int)sizeof field) {
        int k = 0;
        while (k < cap && bytes[k]) { field[k] = bytes[k]; ++k; }
        field[k] = 0;
        const char *whole = TextFullName(field);
        if (whole && whole != field) { bytes = whole; cap = VF1_NAME_BOX_BYTES; }
    }
    int n = 0;
    while (n < cap && bytes[n]) ++n;
    DecodeStoredW(bytes, n, out, VF1_NAME_BOX_BYTES + 6);
    return out;
}

// A name for one line of a list (the Family, Appearance, Villager Cheats and Services pages): the whole name when it
// has at most `clusters` whole characters (vf1_text.clusters: a letter with its marks, joined emoji, a flag), else
// its first `clusters` whole characters (trailing spaces dropped) and U+2026. Never half a character, never half a
// surrogate pair (the lists once cut names at 40 UTF-16 units). The result lives until four more have been made.
static unsigned ListCpAt(const wchar_t *s, int k, int n, int *units) {
    unsigned c = s[k];
    *units = 1;
    if (c >= 0xD800 && c <= 0xDBFF && k + 1 < n && s[k + 1] >= 0xDC00 && s[k + 1] <= 0xDFFF) {
        *units = 2;
        return 0x10000 + ((c - 0xD800) << 10) + (s[k + 1] - 0xDC00);
    }
    return c;
}
static const wchar_t *ListNameW(const wchar_t *name, int clusters = 40) {
    static wchar_t ring[4][VF1_NAME_BOX_BYTES + 16];
    static int next;
    wchar_t *out = ring[next];
    next = (next + 1) & 3;
    out[0] = 0;
    if (!name) return out;
    int n = 0;
    while (name[n] && n < VF1_NAME_BOX_BYTES + 8) ++n;
    int i = 0, count = 0;
    while (i < n && count < clusters) {
        int w;
        unsigned cp = ListCpAt(name, i, n, &w);
        int j = i + w;
        if (cp >= 0x1F1E6 && cp <= 0x1F1FF && j < n) {
            int w2;
            unsigned c2 = ListCpAt(name, j, n, &w2);
            if (c2 >= 0x1F1E6 && c2 <= 0x1F1FF) j += w2;
        }
        while (j < n) {
            int w2;
            unsigned c2 = ListCpAt(name, j, n, &w2);
            if (c2 == 0x200D) {
                j += w2;
                if (j < n && name[j] != L'\r' && name[j] != L'\n') { int w3; ListCpAt(name, j, n, &w3); j += w3; }
                continue;
            }
            if (NameExtender(c2)) { j += w2; continue; }
            break;
        }
        i = j;
        ++count;
    }
    int keep = i;
    if (keep < n) while (keep > 0 && name[keep - 1] == L' ') --keep;
    for (int k = 0; k < keep; ++k) out[k] = name[k];
    if (i < n) out[keep++] = 0x2026;
    out[keep] = 0;
    return out;
}

// A translated line whose name was written "%.40ls" (cut at 40 UTF-16 units, which could leave half a character)
// with each "%.40ls" read as "%ls": the caller passes the name whole (a message box wraps it) or fitted by ListNameW.
// The line's own text, and so every translation of it, stays as it is. The result lives until four more have been
// made.
static const wchar_t *WholeNameFormat(const wchar_t *format) {
    static wchar_t ring[4][1024];
    static int next;
    wchar_t *out = ring[next];
    next = (next + 1) & 3;
    int k = 0;
    for (int i = 0; format && format[i] && k < 1020;) {
        if (format[i] == L'%' && format[i + 1] == L'%') { out[k++] = L'%'; out[k++] = L'%'; i += 2; continue; }
        if (format[i] == L'%' && format[i + 1] == L'.' && format[i + 2] == L'4' && format[i + 3] == L'0'
            && format[i + 4] == L'l' && format[i + 5] == L's') {
            out[k++] = L'%'; out[k++] = L'l'; out[k++] = L's';
            i += 6;
            continue;
        }
        out[k++] = format[i++];
    }
    out[k] = 0;
    return out;
}

// A line of the game's own text (its string table: an item's name, translated or not) as text for a window, by the
// same one rule as names (UTF-8 when a Unicode setting is on, else Windows-1252), at most cap UTF-16 units and never
// half a surrogate pair. (swprintf's %hs would read it in the C locale: a translated name as mojibake.) The result lives
// until four more have been read.
static const wchar_t *GameTextW(const char *bytes, int cap = 60) {
    static wchar_t ring[4][256];
    static int next;
    wchar_t *out = ring[next];
    next = (next + 1) & 3;
    out[0] = 0;
    if (!bytes) return out;
    int n = 0;
    while (n < 1024 && bytes[n]) ++n;
    DecodeStoredW(bytes, n, out, cap < 255 ? cap : 255);
    return out;
}

// `name` stored by the write rule in at most `room` bytes (plus a NUL), cut only between whole characters
// (vf1_text.cut_to_bytes: a start's stored length never shrinks as it grows, so the cut is found by halving).
static int FitNameStored(const wchar_t *name, char *out, int room) {
    static unsigned cps[VF1_NAME_BOX_BYTES + 8];
    static int ends[VF1_NAME_BOX_BYTES + 8];
    static unsigned char tmp[4 * (VF1_NAME_BOX_BYTES + 8)];
    int n = 0;
    for (int i = 0; name && name[i] && n < VF1_NAME_BOX_BYTES + 8; ++i) {
        unsigned c = name[i];
        if (c >= 0xD800 && c <= 0xDBFF && name[i + 1] >= 0xDC00 && name[i + 1] <= 0xDFFF) {
            c = 0x10000 + ((c - 0xD800) << 10) + (name[i + 1] - 0xDC00);
            ++i;
        } else if (c >= 0xD800 && c <= 0xDFFF) {
            continue;                                   // an unpaired surrogate is never stored
        }
        if (c < 0x20 || (c >= 0x7F && c < 0xA0)) continue;   // nor a control character
        cps[n++] = c;
    }
    int count = 0;
    for (int i = 0; i < n;) {
        int j = i + 1;
        // vf1_text.clusters (control characters, CR and LF among them, were dropped above, so CR LF never occurs)
        if (cps[i] >= 0x1F1E6 && cps[i] <= 0x1F1FF && j < n && cps[j] >= 0x1F1E6 && cps[j] <= 0x1F1FF) ++j;
        while (j < n) {
            if (cps[j] == 0x200D) { ++j; if (j < n && cps[j] != '\r' && cps[j] != '\n') ++j; continue; }
            if (NameExtender(cps[j])) { ++j; continue; }
            break;
        }
        ends[count++] = j;
        i = j;
    }
    int lo = 0, hi = count;
    while (lo < hi) {
        int mid = (lo + hi + 1) / 2;
        if (EncodeStored(cps, ends[mid - 1], tmp) <= room) lo = mid; else hi = mid - 1;
    }
    int used = lo ? EncodeStored(cps, ends[lo - 1], tmp) : 0;
    memcpy(out, tmp, used);
    out[used] = 0;
    return used;
}

// A typed name into a member's 24-byte name field (plus its NUL): the name cut to the one limit; then its short form
// and the Names file when vf1text.dll / vf1font.dll is installed, else what fits the field.
static int StoreTypedName(const wchar_t *name, char *field25) {
    static char whole[VF1_NAME_BOX_BYTES + 1];
    if (FitNameStored(name, whole, VF1_NAME_BOX_BYTES) <= 0) return 0;
    if (TextStoreName) return TextStoreName(whole, 24, field25);
    return FitNameStored(name, field25, 24);
}

// For the tests (tests/test_vf1fun_names.py): the two rules, one call each.
extern "C" __declspec(dllexport) int __cdecl VF1Fun_FitName(const wchar_t *name, char *out, int room) {
    return FitNameStored(name, out, room);
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl VF1Fun_NameW(const char *bytes, int cap) {
    return NameW(bytes, cap);
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl VF1Fun_ListNameW(const wchar_t *name, int clusters) {
    return ListNameW(name, clusters);
}
extern "C" __declspec(dllexport) const wchar_t *__cdecl VF1Fun_WholeNameFormat(const wchar_t *format) {
    return WholeNameFormat(format);
}
