/* custom_names.h -- Custom Stuff: the player's own first and last names, added to the game's own.

   Shared, byte for byte, by the Virtual Families 1 patcher (native/shared, vf1custom.dll) and the Virtual Families 2
   patcher (runtime/native/shared, vf2custom_b200.dll). After the Virtual Villagers Fun Patcher's
   native/vvfp_custom_names, with Virtual Families' own naming routine.

   THE RULE.  The game's own names stay; a custom name is one more name on the game's list, no more and no less
   likely than any other on it.  Nothing is written into the executable file or a save's layout.

   THE LISTS are the patcher's files beside this DLL:
       Custom Stuff\First Names - Male.txt, Custom Stuff\First Names - Female.txt, Custom Stuff\Last Names.txt
   UTF-8, one name a line; a line starting with '#' and an empty line are skipped.  Read once, as the game opens.
   The patcher writes only names it accepted; the same rules are checked here again (cn_name_of), so a file changed
   by hand cannot put an unsafe name into the game.

   HOW A NAME IS STORED: as the game's text boxes store one.  A Windows-1252 letter is one byte, any other letter
   UTF-8; a name whose mixed bytes would read back as other letters is UTF-8 throughout.  A name with a letter the
   game's own fonts lack (outside A-Z and U+00A1..U+00FF) is given only while a Unicode companion draws the text.

   FIRST NAMES.  CVillagerBio::SetRandomName rolls 1..S (S is the operand of its first push), flips a coin, and then
   either builds a name from two lists of syllables or copies entry number S of the comma list for the sex.  The one
   place hooked is the start of that copy, where both sexes' list branches meet.  With C custom names for the sex, a
   custom one is written instead with chance C / (S + C), each equally likely; the routine then returns through its
   own epilogue.  Otherwise the game copies its own name, exactly as before.  The syllable names are untouched, and
   none of the game's random numbers is used.

   LAST NAMES are handed to the Last Names companion, which adds them to its list wherever it draws from it.  They keep
   to the letters of the game's own fonts: the Last Names records and every log hold them. */
#ifndef CUSTOM_NAMES_H
#define CUSTOM_NAMES_H

#include <windows.h>
#include <string.h>
#include "install_sites.h"

#define CN_LIST_MAX 1000                /* names kept per list */
#define CN_FIRST_MAX 10                 /* bytes of a first name, as stored */
#define CN_LAST_MAX 12                  /* bytes of a last name, as stored */
#define CN_NAME_ROOM 25                 /* CVillagerBio's name field, its NUL included */
#define CN_FILE_MAX 131072
#define CN_BIO_SEX 4                    /* CVillagerBio: 1 is a woman */
#define CN_BIO_NAME 0x10

enum { CN_MALE, CN_FEMALE, CN_LAST, CN_LISTS };

struct cn_name {
    char text[CN_LAST_MAX + 1];
    unsigned char needs_unicode;        /* has a letter the game's own fonts lack */
};

struct cn_site {                        /* the naming routine in this executable */
    unsigned int pool_push;             /* push imm32: S */
    unsigned int copy;                  /* the start of the list copy: `original`, six bytes of whole instructions */
    unsigned int epilogue;              /* the routine's own pops and ret 4 */
    unsigned char original[6];
    unsigned char push_bio;             /* push of the register that holds the CVillagerBio there */
};

static struct cn_name cn_names[CN_LISTS][CN_LIST_MAX];
static int cn_count[CN_LISTS];
static unsigned int cn_pool;            /* S; 0 while not installed */
static int (*cn_unicode)(void);         /* whether a Unicode companion draws the game's text now */

/* ---- the draw (never the game's own random numbers) */

static unsigned long long cn_seed;

static unsigned int cn_random(void) {
    unsigned long long z;
    if (cn_seed == 0) {
        LARGE_INTEGER counter;
        counter.QuadPart = 0;
        (void)QueryPerformanceCounter(&counter);
        cn_seed = (unsigned long long)counter.QuadPart ^ ((unsigned long long)GetTickCount() << 32)
                  ^ ((unsigned long long)GetCurrentProcessId() << 16) ^ 1u;
    }
    cn_seed += 0x9E3779B97F4A7C15ull;
    z = cn_seed;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return (unsigned int)((z ^ (z >> 31)) >> 32);
}

static unsigned int cn_below(unsigned int n) {          /* unbiased; n >= 1 */
    unsigned int limit = 0xFFFFFFFFu - 0xFFFFFFFFu % n, r;
    do {
        r = cn_random();
    } while (r >= limit);
    return r % n;
}

/* ---- the lists */

/* The UTF-8 letter at p (n bytes left): its length and code point; 0 for a malformed one. */
static int cn_letter(const unsigned char *p, int n, unsigned int *cp) {
    int len, k;
    static const unsigned int least[5] = { 0, 0, 0x80, 0x800, 0x10000 };
    if (n < 1) return 0;
    if (p[0] < 0x80) { *cp = p[0]; return 1; }
    len = (p[0] & 0xE0) == 0xC0 ? 2 : (p[0] & 0xF0) == 0xE0 ? 3 : (p[0] & 0xF8) == 0xF0 ? 4 : 0;
    if (len == 0 || n < len) return 0;
    *cp = p[0] & (0x7Fu >> len);
    for (k = 1; k < len; ++k) {
        if ((p[k] & 0xC0) != 0x80) return 0;
        *cp = (*cp << 6) | (p[k] & 0x3Fu);
    }
    return *cp >= least[len] && *cp <= 0x10FFFF && (*cp < 0xD800 || *cp > 0xDFFF) ? len : 0;
}

/* The Windows-1252 byte of a letter, 0 for none. */
static unsigned char cn_1252(unsigned int cp) {
    static const unsigned short high[32] = {
        0x20AC, 0, 0x201A, 0x0192, 0x201E, 0x2026, 0x2020, 0x2021, 0x02C6, 0x2030, 0x0160, 0x2039, 0x0152, 0, 0x017D, 0,
        0, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2013, 0x2014, 0x02DC, 0x2122, 0x0161, 0x203A, 0x0153, 0, 0x017E,
        0x0178 };
    int k;
    if (cp < 0x80 || (cp >= 0xA0 && cp <= 0xFF)) return (unsigned char)cp;
    for (k = 0; k < 32; ++k) if (high[k] == cp) return (unsigned char)(0x80 + k);
    return 0;
}

/* The name on one line (n bytes of UTF-8) as the game stores it: 1 when it is a name to give, else 0. */
static int cn_name_of(const char *line, int n, int max, struct cn_name *out) {
    const unsigned char *p = (const unsigned char *)line;
    unsigned char mixed[CN_LAST_MAX * 4 + 4];
    unsigned int cps[CN_LAST_MAX + 1], cp;
    int letters = 0, i, k, used = 0, numeral = 1, same = 1, at = 0;
    if (n <= 0 || n > CN_LAST_MAX * 4) return 0;
    out->needs_unicode = 0;
    for (i = 0; i < n; ) {
        int len = cn_letter(p + i, n - i, &cp);
        unsigned char one;
        if (len == 0 || cp <= 0x20 || (cp >= 0x7F && cp <= 0xA0) || cp == ',' || cp == '%' || letters >= max) return 0;
        cps[letters++] = cp;
        if (cp > 0xFF) out->needs_unicode = 1;
        if (cp > 0x7F || strchr("IVXLCDM", (int)cp) == NULL) numeral = 0;
        one = cn_1252(cp);
        if (one) {
            mixed[used++] = one;
        } else {
            memcpy(mixed + used, p + i, (size_t)len);
            used += len;
        }
        i += len;
    }
    if (numeral) return 0;              /* Number Duplicate Names' numerals */
    for (k = 0; k < letters; ++k)       /* the mark of a name cut short: Last Names passes such a name over */
        if (cps[k] == 0x2026 || (k + 2 < letters && cps[k] == '.' && cps[k + 1] == '.' && cps[k + 2] == '.')) return 0;
    /* Would the stored bytes read back as the same letters?  Read as the game's companions read them: a well-formed
       UTF-8 sequence is its letter, any other byte its Windows-1252 letter. */
    for (k = 0; k < letters && same; ++k) {
        int len = cn_letter(mixed + at, used - at, &cp);
        if (len == 0) {
            len = 1;
            same = cn_1252(cps[k]) == mixed[at] && mixed[at] >= 0x80;
        } else {
            same = cp == cps[k];
        }
        at += len;
    }
    if (!same || at != used) {
        memcpy(mixed, line, (size_t)n);
        used = n;
        out->needs_unicode = 1;
    }
    if (used > max) return 0;
    memcpy(out->text, mixed, (size_t)used);
    out->text[used] = 0;
    return 1;
}

static void cn_read_list(const wchar_t *folder, const wchar_t *file, int which) {
    static char data[CN_FILE_MAX + 1];
    wchar_t path[MAX_PATH];
    const char *line, *end;
    HANDLE h;
    DWORD got = 0;
    int max = which == CN_LAST ? CN_LAST_MAX : CN_FIRST_MAX;
    cn_count[which] = 0;
    if (lstrlenW(folder) + lstrlenW(file) >= MAX_PATH) return;
    lstrcpyW(path, folder);
    lstrcatW(path, file);
    h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING,
                    FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) return;
    if (!ReadFile(h, data, CN_FILE_MAX, &got, NULL)) got = 0;
    CloseHandle(h);
    data[got] = 0;
    line = data;
    if (got >= 3 && memcmp(data, "\xEF\xBB\xBF", 3) == 0) line += 3;
    while (*line && cn_count[which] < CN_LIST_MAX) {
        struct cn_name name;
        int n, k, seen = 0;
        end = line + strcspn(line, "\n");
        n = (int)(end - line);
        while (n > 0 && (line[n - 1] == '\r' || line[n - 1] == ' ' || line[n - 1] == '\t')) --n;
        while (n > 0 && (*line == ' ' || *line == '\t')) { ++line; --n; }
        if (n > 0 && *line != '#' && cn_name_of(line, n, max, &name)
            && !(which == CN_LAST && name.needs_unicode)) {
            for (k = 0; k < cn_count[which] && !seen; ++k) seen = strcmp(cn_names[which][k].text, name.text) == 0;
            if (!seen) cn_names[which][cn_count[which]++] = name;
        }
        line = *end ? end + 1 : end;
    }
}

/* `folder` ends in a backslash. */
static void cn_read_lists(const wchar_t *folder) {
    cn_read_list(folder, L"Custom Stuff\\First Names - Male.txt", CN_MALE);
    cn_read_list(folder, L"Custom Stuff\\First Names - Female.txt", CN_FEMALE);
    cn_read_list(folder, L"Custom Stuff\\Last Names.txt", CN_LAST);
}

static int cn_usable(int which) {
    int k, n = 0, unicode = cn_unicode != NULL && cn_unicode();
    for (k = 0; k < cn_count[which]; ++k) if (unicode || !cn_names[which][k].needs_unicode) ++n;
    return n;
}

static const char *cn_usable_at(int which, int index) {
    int k, unicode = cn_unicode != NULL && cn_unicode();
    if (index < 0) return NULL;
    for (k = 0; k < cn_count[which]; ++k)
        if ((unicode || !cn_names[which][k].needs_unicode) && index-- == 0) return cn_names[which][k].text;
    return NULL;
}

/* ---- the hook */

/* The game is about to copy a first name from its list: 1 when a custom one was written instead. */
static int __cdecl cn_pick(unsigned char *bio) {
    int which = *(const int *)(bio + CN_BIO_SEX) == 1 ? CN_FEMALE : CN_MALE;
    unsigned int count = (unsigned int)cn_usable(which), pick;
    const char *name;
    if (cn_pool == 0 || count == 0) return 0;
    pick = cn_below(cn_pool + count);
    if (pick < cn_pool) return 0;       /* the game's own */
    name = cn_usable_at(which, (int)(pick - cn_pool));
    if (name == NULL || strlen(name) >= CN_NAME_ROOM) return 0;
    memcpy(bio + CN_BIO_NAME, name, strlen(name) + 1);
    return 1;
}

static void cn_rel32(unsigned char *at, unsigned int target) {
    unsigned int rel = target - ((unsigned int)(ULONG_PTR)at + 4);
    memcpy(at, &rel, 4);
}

/* Installs the one hook, or nothing.  The caller proved the site; the bytes are checked again as they are changed. */
static int cn_install(const struct cn_site *s) {
    unsigned char *page, *p;
    unsigned char jump[6];
    vvfp_site_write w;
    unsigned int pool;
    if (cn_pool != 0) return 1;
    if (*(const unsigned char *)(ULONG_PTR)s->pool_push != 0x68) return 0;
    memcpy(&pool, (const void *)(ULONG_PTR)(s->pool_push + 1), 4);
    if (pool < 50 || pool > 400) return 0;
    page = vvfp_code_page_alloc(64);
    if (page == NULL) return 0;
    p = page;
    *p++ = 0x60;                                    /* pushad */
    *p++ = s->push_bio;                             /* push bio */
    *p++ = 0xE8; cn_rel32(p, (unsigned int)(ULONG_PTR)&cn_pick); p += 4;
    *p++ = 0x83; *p++ = 0xC4; *p++ = 0x04;          /* add esp, 4 */
    *p++ = 0x85; *p++ = 0xC0;                       /* test eax, eax */
    *p++ = 0x61;                                    /* popad (keeps the flags) */
    *p++ = 0x75; *p++ = 0x0B;                       /* jnz taken */
    memcpy(p, s->original, 6); p += 6;
    *p++ = 0xE9; cn_rel32(p, s->copy + 6); p += 4;
    *p++ = 0xE9; cn_rel32(p, s->epilogue); p += 4;  /* taken: */
    if (!vvfp_code_page_seal(page, 64)) return 0;
    jump[0] = 0xE9;
    {
        unsigned int rel = (unsigned int)(ULONG_PTR)page - (s->copy + 5);
        memcpy(jump + 1, &rel, 4);
    }
    jump[5] = 0x90;
    vvfp_site_bytes(&w, s->copy, 6, s->original, jump);
    cn_pool = pool;
    if (!vvfp_install_sites(&w, 1)) {
        cn_pool = 0;
        VirtualFree(page, 0, MEM_RELEASE);
        return 0;
    }
    return 1;
}

/* The folder this DLL is in, with its backslash; 0 when Windows does not say. */
static int cn_folder(HINSTANCE self, wchar_t *folder) {
    DWORD n = GetModuleFileNameW(self, folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 0;
    while (n > 0 && folder[n - 1] != L'\\') --n;
    folder[n] = 0;
    return n != 0;
}

#endif
