// vf1text.dll -- Render Unicode with In-Game Fonts (Virtual Families 1 Fun Patcher).
//
// Installed in "<game>\Virtual Families 1 Patcher Files\" only while the setting is on; vf1fun.dll loads it and
// calls VF1Text_Startup() once, before theGame::Init. Everything is a jump at a function entry (VF1 has no
// ASLR), each checked against the stock bytes first; nothing of the game's art or saves is changed.
//
// Text: a game string is read by the patcher's one rule (patcher/vf1_text.py): valid UTF-8 is UTF-8, anything
// else is one character per byte (Windows-1252, its five unassigned bytes as Latin-1). It is drawn one whole
// character (grapheme cluster) at a time:
//   * the game's own letter: U+0020..U+007F and U+00A2..U+00FF, which every font sheet has, and the control
//     characters, which the game draws as its row 0 ("!"), exactly as the stock game does;
//   * an emoji shown as a picture: drawn in colour by DirectWrite and Direct2D (glyph_color.inc, the same steps as
//     patcher/vf1_glyph_color.py; emoji.inc says which), kept on a colour page the tint never touches;
//   * else a patcher-made letter: "Unicode Text\<font>.png / .txt" beside this DLL (scripts/build_vf1_glyphs.py);
//   * else the letter drawn now by Windows in the font's style (glyph_gdi.inc, the same steps as
//     patcher/vf1_glyph_gdi.py), kept for the rest of the session;
//   * else the missing-letter box.
// Each letter is drawn as the game draws its own: the box clipped by ldwGameWindowImpl 0x407E60, then
// SDL_UpperBlit for a solid colour or BlitRectWithAlpha 0x404C30 for a see-through one, from a copy of the
// sheet tinted by ANDing every pixel with MapRGBA(r, g, b, 255) (0x402940), x moving on by the box's width
// plus the font's spacing.
//
// Hooked (function entries):
//   0x402320 ldwFont::GetWidth(text, scale)            -> FontGetWidth
//   0x409660 ldwGameWindowImpl::DrawString            -> DrawString
//   0x409450 ldwGameWindowImpl::DrawString(n bytes)   -> DrawStringN (word wrapping measures with it)
//   0x40D740 ldwTextControl::GetText(buffer, size)    -> GetText: never cuts inside a character
//   0x40DA70 ldwTextControlImpl::HandleMessage         -> TextMessage: types any character, deletes whole ones
//   0x4049BB the SDL_TEXTINPUT case of ldwGame's event loop (the stock game keeps only 1-byte text):
//            every character of the event is posted to the text box as (5, 0, 0x40000000 | code point).
//   0x40D370 ldwTextControlImpl::SetEditable          -> SetEditableHook: a name box takes VF1_NAME_BOX_BYTES
//   0x40D430 ldwTextControlImpl::SetText               -> SetTextHook: a name box opens with the whole name
//   0x40D140 ldwTextControlImpl::Draw                  -> BoxDrawHook: a long name scrolls, never cut
//   0x409D70 the justified word wrapper                -> WrapHook: whole names for short forms
//   (names.inc: one character limit for every name box, the short forms and the Names files, and names fitted
//   with "…" to the room of each fixed spot the game draws them in: DrawString / GetWidth find the game's call
//   site by return address, NameSpots)
//
// The C runtime is not used (no CRT start-up runs under the tests' emulator): memory comes from the process
// heap, strings are walked by hand.
//
// Built a second time with VF1_FONT_MODE as vf1font.dll -- Use Unicode Font (overrides in-game fonts), the
// setting that cannot be on with Render Unicode with In-Game Fonts: the same hooks, typing and storage, but every
// letter, the game's own ones too, is drawn by Windows with the font chosen in the patcher (settings.ini
// [UnicodeFont] Face= and File=, Segoe UI when none), then Segoe UI and the fallback chain. Each game font keeps
// its height, baseline and weight; the size is fitted so that "The quick brown fox jumps over the lazy dog
// 0123456789" is as wide as the game font draws it, so layouts still fit (FitChosenFont, the same as
// patcher/vf1_game_fonts.fit_unicode_font). Its files are "Unicode Font\<font>.txt" (the styles).

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#ifdef VF1_FONT_MODE
static const bool FontMode = true;
#define SUB_FOLDER L"Unicode Font\\"
#else
static const bool FontMode = false;
#define SUB_FOLDER L"Unicode Text\\"
#endif

#include "extenders.inc"

// ================================================================ the game
struct SDL_PixelFormat {
    unsigned format;
    void *palette;
    unsigned char BitsPerPixel, BytesPerPixel, pad[2];
    unsigned Rmask, Gmask, Bmask, Amask;
};
struct SDL_Surface {
    unsigned flags;
    SDL_PixelFormat *format;
    int w, h, pitch;
    void *pixels;
};
struct SDL_Rect { int x, y, w, h; };
struct ldwRect { int left, top, right, bottom; };

typedef SDL_Surface *(__cdecl *IMG_LoadFn)(const char *);
typedef SDL_Surface *(__cdecl *CreateRGBSurfaceFn)(unsigned, int, int, int, unsigned, unsigned, unsigned, unsigned);
typedef unsigned (__cdecl *MapRGBAFn)(SDL_PixelFormat *, unsigned char, unsigned char, unsigned char, unsigned char);
typedef int (__cdecl *LockFn)(SDL_Surface *);
typedef void (__cdecl *UnlockFn)(SDL_Surface *);
typedef int (__cdecl *UpperBlitFn)(SDL_Surface *, const SDL_Rect *, SDL_Surface *, SDL_Rect *);

#define IAT(addr, type) (*(type *)(addr))
static const unsigned IAT_UpperBlit = 0x4B2244, IAT_MapRGBA = 0x4B22A0, IAT_Lock = 0x4B229C,
                      IAT_Unlock = 0x4B22A4, IAT_CreateRGBSurface = 0x4B2298, IAT_IMG_Load = 0x4B2300;

typedef bool (__thiscall *ClipFn)(void *window, ldwRect *rect, int *x, int *y);
typedef void (__thiscall *AlphaBlitFn)(void *window, SDL_Surface *, int x, int y, ldwRect rect, float alpha,
                                       float scale, bool);
typedef SDL_Surface *(__thiscall *TintFn)(void *impl, unsigned colour);
typedef bool (__thiscall *IsValidFn)(void *impl);
typedef void (__thiscall *SourceRectFn)(void *impl, int ch, ldwRect *rect);
typedef void *(__cdecl *MessagesFn)();
typedef void (__thiscall *PostFn)(void *messages, int message, int a, int b);
typedef void (__thiscall *PostChangedFn)(void *messages, int message, int a);
typedef void (__thiscall *EndEditFn)(void *control);

static const ClipFn Clip = (ClipFn)0x407E60;
static const AlphaBlitFn AlphaBlit = (AlphaBlitFn)0x404C30;
static const TintFn Tinted = (TintFn)0x402940;
static const MessagesFn Messages = (MessagesFn)0x402140;
static const PostFn Post = (PostFn)0x401E80;
static const PostChangedFn PostChanged = (PostChangedFn)0x401EA0;
static const EndEditFn EndEdit = (EndEditFn)0x40D4F0;
static const unsigned DefaultColour = 0x4E927C;     // the colour used when a colour's alpha is 0
static const int UnicodeKey = 0x40000000;           // a posted character that is a whole code point

// The four fonts' glyph tables (theStringManager 0x44FCC0; vf1_game_fonts.find_game_fonts).
struct KnownFont { unsigned table; const char *name; };
static const KnownFont Known[] = {
    { 0x4EB6F0, "SegoeUi33" }, { 0x4EC610, "SegoeUiBold17" }, { 0x4ED538, "SegoeUiBold18" },
    { 0x4EE460, "SegoeUiBold24" },
};

// ================================================================ small helpers (no C runtime)
static HMODULE ThisModule;
static HANDLE Heap;
static void *Alloc(unsigned n) {
    if (!Heap) Heap = GetProcessHeap();
    return HeapAlloc(Heap, HEAP_ZERO_MEMORY, n);
}
static void Free(void *p) { if (p) HeapFree(Heap, 0, p); }
static unsigned Len(const char *s) { unsigned n = 0; while (s[n]) ++n; return n; }
static unsigned WLen(const wchar_t *s) { unsigned n = 0; while (s[n]) ++n; return n; }
static void Copy(void *d, const void *s, unsigned n) {
    volatile unsigned char *dd = (volatile unsigned char *)d;
    const unsigned char *ss = (const unsigned char *)s;
    for (unsigned i = 0; i < n; ++i) dd[i] = ss[i];
}
static bool Same(const void *a, const void *b, unsigned n) {
    const unsigned char *x = (const unsigned char *)a, *y = (const unsigned char *)b;
    for (unsigned i = 0; i < n; ++i) if (x[i] != y[i]) return false;
    return true;
}
static bool SameNoCase(const wchar_t *a, const wchar_t *b) {
    for (;; ++a, ++b) {
        wchar_t x = *a, y = *b;
        if (x >= L'A' && x <= L'Z') x = (wchar_t)(x + 32);
        if (y >= L'A' && y <= L'Z') y = (wchar_t)(y + 32);
        if (x != y) return false;
        if (!x) return true;
    }
}

#include "text_rule.inc"

static bool IsExtender(unsigned cp) {
    int lo = 0, hi = (int)(sizeof ExtenderRanges / sizeof ExtenderRanges[0]) - 1;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        if (cp < ExtenderRanges[mid][0]) hi = mid - 1;
        else if (cp > ExtenderRanges[mid][1]) lo = mid + 1;
        else return true;
    }
    return false;
}
static bool Regional(unsigned cp) { return cp >= 0x1F1E6 && cp <= 0x1F1FF; }

// Where the cluster starting at code point i ends (vf1_text.clusters): CR LF is one character, and a zero width
// joiner joins the next character unless that is CR or LF.
static int ClusterEnd(const unsigned *cps, int n, int i) {
    int j = i + 1;
    if (cps[i] == '\r' && j < n && cps[j] == '\n') ++j;
    else if (Regional(cps[i]) && j < n && Regional(cps[j])) ++j;
    while (j < n) {
        unsigned cp = cps[j];
        if (cp == 0x200D) { ++j; if (j < n && cps[j] != '\r' && cps[j] != '\n') ++j; continue; }
        if (IsExtender(cp)) { ++j; continue; }
        break;
    }
    return j;
}

// The piece the draw and measure loops take at code point i (vf1_text.clusters(draw=True)): the cluster, except
// that CR LF is CR and then LF, so a line break is drawn exactly as before (a lone "\n" goes to the next line).
static int DrawEnd(const unsigned *cps, int n, int i) {
    if (cps[i] == '\r' && i + 1 < n && cps[i + 1] == '\n') return i + 1;
    return ClusterEnd(cps, n, i);
}

// ================================================================ letters the patch adds
struct Page;
struct Extra {
    Extra *next;
    unsigned hash;
    unsigned keyLen;
    unsigned char key[384];           // the letter, or a shaped run (shape.inc), in UTF-8 (longer: not kept, drawn as the box)
    struct Sheet *sheet;              // the font sheet it is on (the patcher-made one or a page)
    int x, y, w;
};
struct TintList { TintList *next; unsigned colour; SDL_Surface *surface; };
#ifndef VF1TEXT_LETTER_PAGES
#define VF1TEXT_LETTER_PAGES 16       // pages of letters a font keeps (tests/test_vf1text_caches.py builds it with 1)
#endif
// colour: a page of colour emoji (glyph_color.inc), drawn as it is whatever the text's colour
// lastUse: when a letter on it was last drawn or measured (a full font reuses its least recently used page)
// hd, hdK: the page's copy K times the size while HD Graphics draws (hd_text.inc), else 0
struct Sheet { SDL_Surface *white; TintList *tints; int usedX, usedY; bool colour; unsigned lastUse; unsigned char *hd; int hdK; };
static void HdNewPage(Sheet *page);
static void HdTint(SDL_Surface *sheet, SDL_Surface *tinted, unsigned colour);
static void HdSheet(SDL_Surface *sheet, const wchar_t *path);

struct Style {
    wchar_t face[64];
    int weight, em, baseline;
    unsigned char lut[256];
    bool ok;
};

struct FontExtra {
    void *impl;                       // the ldwFontImpl this belongs to
    char name[32];
    int height;
    Style style;
    Sheet shipped;                    // the patcher-made sheet (may be empty)
    Sheet pages[VF1TEXT_LETTER_PAGES];   // letters drawn this session, 1024 x 16 rows each
    int pageCount, pageNow;           // pages made; the one being filled
    Sheet colourPages[4];             // colour emoji drawn this session (glyph_color.inc), never tinted
    int colourPageCount, colourPageNow;
    Extra *buckets[512];
};
static unsigned UseClock;             // counts letter uses (Sheet::lastUse)
static FontExtra *Fonts[8];
static wchar_t Folder[MAX_PATH];      // ...\Virtual Families 1 Patcher Files\Unicode Text\ (with the slash)
static wchar_t PatcherFolder[MAX_PATH];   // ...\Virtual Families 1 Patcher Files\ (with the slash)
static char FolderUtf8[MAX_PATH * 3];

static unsigned Hash(const unsigned char *s, unsigned n) {
    unsigned h = 2166136261u;
    for (unsigned i = 0; i < n; ++i) { h ^= s[i]; h *= 16777619u; }
    return h;
}

static Extra *FindExtra(FontExtra *f, const unsigned char *key, unsigned n) {
    unsigned h = Hash(key, n);
    for (Extra *e = f->buckets[h & 511]; e; e = e->next)
        if (e->hash == h && e->keyLen == n && Same(e->key, key, n)) return e;
    return 0;
}

static Extra *AddExtra(FontExtra *f, const unsigned char *key, unsigned n) {
    if (n > sizeof ((Extra *)0)->key) return 0;
    Extra *e = (Extra *)Alloc(sizeof(Extra));
    if (!e) return 0;
    e->hash = Hash(key, n);
    e->keyLen = n;
    Copy(e->key, key, n);
    e->next = f->buckets[e->hash & 511];
    f->buckets[e->hash & 511] = e;
    return e;
}

// The page of `pages` (count made so far, at most `most`) a new letter `w` pixels wide goes on: the one being filled
// (*now), else a new page while there is room for one, else the least recently used page, emptied (its letters are
// forgotten and drawn again when next needed; its surfaces and their tinted copies are kept and written over). A full
// font so keeps every letter it draws, instead of drawing the letters that no longer fit again on every frame.
// 0 when no page can be had.
static void DefaultMasks(FontExtra *f, unsigned *r, unsigned *g, unsigned *b, unsigned *a);
static Sheet *PageFor(FontExtra *f, Sheet *pages, int *count, int *now, int most, int w, bool colour) {
    const int pageW = 1024, bands = 16;
    Sheet *page = *count ? &pages[*now] : 0;
    if (page && page->usedX + w > pageW) { page->usedX = 0; page->usedY += f->height; }
    if (page && page->usedY + f->height <= f->height * bands) return page;
    if (*count < most) {
        unsigned r, g, b, a;
        DefaultMasks(f, &r, &g, &b, &a);
        SDL_Surface *s = IAT(IAT_CreateRGBSurface, CreateRGBSurfaceFn)(0, pageW, f->height * bands, 32, r, g, b, a);
        if (s) {
            *now = (*count)++;
            page = &pages[*now];
            page->white = s;
            page->colour = colour;
            page->usedX = page->usedY = 0;
            HdNewPage(page);
            return page;
        }
        if (!*count) return 0;                    // no memory for a new page: a page made before is reused
    }
    int oldest = 0;
    for (int i = 1; i < *count; ++i)
        if (UseClock - pages[i].lastUse > UseClock - pages[oldest].lastUse) oldest = i;
    page = &pages[oldest];
    for (int b = 0; b < 512; ++b)
        for (Extra **p = &f->buckets[b]; *p;) {
            Extra *e = *p;
            if (e->sheet == page) { *p = e->next; Free(e); } else p = &e->next;
        }
    *now = oldest;
    page->usedX = page->usedY = 0;
    return page;
}

static Extra *MakeColourLetter(FontExtra *f, const unsigned *cps, int n, const unsigned char *key, unsigned keyLen);
static void HdPutLetter(FontExtra *f, Extra *e, const unsigned *use, int count, bool drawn, const unsigned char *rows1,
                        int w1);   // hd_text.inc
static void HdPutColour(FontExtra *f, Extra *e, const wchar_t *face, const wchar_t *text, int units,
                        const unsigned char *rows1, int w1);
#include "glyph_file.inc"
#include "glyph_gdi.inc"
#include "glyph_color.inc"
#include "hd_text.inc"
#include "shape.inc"

// The tinted copy of a sheet (0x402940's rule: white is the sheet itself, else every pixel ANDed with
// MapRGBA(r, g, b, 255)), kept per colour. A colour page is drawn as it is (Windows does not recolour emoji).
static SDL_Surface *TintedSheet(Sheet *sheet, unsigned colour) {
    SDL_Surface *white = sheet->white;
    if (!white || sheet->colour) return white;
    unsigned char r = (unsigned char)colour, g = (unsigned char)(colour >> 8), b = (unsigned char)(colour >> 16);
    if (r == 0xFF && g == 0xFF && b == 0xFF) return white;
    for (TintList *t = sheet->tints; t; t = t->next)
        if ((t->colour & 0xFFFFFF) == (colour & 0xFFFFFF)) return t->surface;
    SDL_PixelFormat *fmt = white->format;
    SDL_Surface *s = IAT(IAT_CreateRGBSurface, CreateRGBSurfaceFn)(0, white->w, white->h, fmt->BitsPerPixel,
                                                                 fmt->Rmask, fmt->Gmask, fmt->Bmask, fmt->Amask);
    if (!s) return 0;
    unsigned mask = IAT(IAT_MapRGBA, MapRGBAFn)(s->format, r, g, b, 0xFF);
    IAT(IAT_Lock, LockFn)(s);
    IAT(IAT_Lock, LockFn)(white);
    for (int y = 0; y < white->h; ++y) {
        unsigned *src = (unsigned *)((unsigned char *)white->pixels + y * white->pitch);
        unsigned *dst = (unsigned *)((unsigned char *)s->pixels + y * s->pitch);
        for (int x = 0; x < white->w; ++x) dst[x] = src[x] & mask;
    }
    IAT(IAT_Unlock, UnlockFn)(white);
    IAT(IAT_Unlock, UnlockFn)(s);
    HdTint(white, s, colour);
    TintList *t = (TintList *)Alloc(sizeof(TintList));
    if (!t) return s;
    t->colour = colour;
    t->surface = s;
    t->next = sheet->tints;
    sheet->tints = t;
    return s;
}

static void FitChosenFont(FontExtra *f, void *impl);   // Use Unicode Font: below

static FontExtra *ExtraFor(void *impl) {
    for (int i = 0; i < 8; ++i)
        if (Fonts[i] && Fonts[i]->impl == impl) return Fonts[i];
    int slot = -1;
    for (int i = 0; i < 8; ++i) if (!Fonts[i]) { slot = i; break; }
    if (slot < 0) return 0;
    FontExtra *f = (FontExtra *)Alloc(sizeof(FontExtra));
    if (!f) return 0;
    f->impl = impl;
    f->height = *(int *)((char *)impl + 4);
    unsigned table = *(unsigned *)((char *)impl + 0x18);
    const char *name = "";
    for (unsigned i = 0; i < sizeof Known / sizeof Known[0]; ++i)
        if (Known[i].table == table) name = Known[i].name;
    Copy(f->name, name, Len(name) + 1);
    LoadGlyphFile(f);
    if (FontMode) FitChosenFont(f, impl);
    Fonts[slot] = f;
    return f;
}

// ================================================================ one letter
// What to draw for the letter cps[i..j): a byte the game draws itself (byte >= 0), or a patcher letter.
struct Letter { int byte; Extra *extra; };

static bool GameHasByte(void *impl, unsigned b) {
    // the font's 256-entry map (impl+0x1C) gives row 0 to a byte without a row; row 0 is "!" (0x21).
    int row = *(int *)((char *)impl + 0x1C + 4 * b);
    if (row != 0) return true;
    return b == 0x21;
}

static unsigned Compose(const unsigned *cps, int n);   // NFC of a short cluster, or 0

static Letter LetterFor(FontExtra *f, void *impl, const unsigned *cps, int i, int j) {
    Letter l = { -1, 0 };
    unsigned cp = cps[i];
    if (j - i > 1) {
        unsigned single = Compose(cps + i, j - i);
        if (single) { cp = single; j = i + 1; }
    }
    if (j - i == 1) {
        if (cp < 0x20 || (cp >= 0x80 && cp < 0xA0)) { l.byte = (int)cp; return l; }   // as the stock game
        // Use Unicode Font draws every letter with the chosen font, the game's own ones too
        if (!FontMode && cp < 0x100 && GameHasByte(impl, cp)) { l.byte = (int)cp; return l; }
    }
    unsigned char key[384];
    unsigned n = 0;
    if (j - i == 1) n = (unsigned)Utf8Put(cp, key);
    else for (int k = i; k < j && n + 4 <= sizeof key; ++k) n += (unsigned)Utf8Put(cps[k], key + n);
    if (!f) { l.byte = 0; return l; }
    // a colour emoji (glyph_color.inc) is kept under its own key (a leading 0x01, never in a letter's UTF-8), before
    // the patcher-made letters: the same emoji may be shipped black and white
    bool picture = WantColour() && IsColourEmoji(j - i == 1 ? &cp : cps + i, j - i == 1 ? 1 : j - i);
    if (picture && n + 1 <= sizeof key) {
        for (unsigned k = n; k > 0; --k) key[k] = key[k - 1];
        key[0] = 1;
        ++n;
    }
    Extra *e = FindExtra(f, key, n);
    if (e && e->sheet) e->sheet->lastUse = ++UseClock;
    if (!e) e = (j - i == 1) ? MakeLetter(f, &cp, 1, key, n) : MakeLetter(f, cps + i, j - i, key, n);
    if (!e) { l.byte = 0; return l; }
    l.extra = e;
    return l;
}

static unsigned Compose(const unsigned *cps, int n) {
    typedef int (WINAPI *NormalizeFn)(int, const wchar_t *, int, wchar_t *, int);
    static NormalizeFn normalize;
    static bool looked;
    if (!looked) {
        looked = true;
        HMODULE m = LoadLibraryW(L"normaliz.dll");
        if (m) normalize = (NormalizeFn)GetProcAddress(m, "NormalizeString");
    }
    if (!normalize || n > 8) return 0;
    wchar_t in[20], out[8];
    int k = 0;
    for (int i = 0; i < n; ++i) {
        if (cps[i] >= 0x10000) { in[k++] = (wchar_t)(0xD800 + ((cps[i] - 0x10000) >> 10)); in[k++] = (wchar_t)(0xDC00 + ((cps[i] - 0x10000) & 0x3FF)); }
        else in[k++] = (wchar_t)cps[i];
    }
    int got = normalize(1 /* NormalizationC */, in, k, out, 8);
    if (got == 1 && !(out[0] >= 0xD800 && out[0] <= 0xDFFF)) return out[0];
    if (got == 2 && out[0] >= 0xD800 && out[0] <= 0xDBFF) return 0x10000 + ((out[0] - 0xD800) << 10) + (out[1] - 0xDC00);
    return 0;
}

// ================================================================ the game's drawing, a letter at a time
static void *ImplOf(void *font) { return *(void **)((char *)font + 4); }

static bool ImplValid(void *impl) {
    return impl && (*(IsValidFn *)(*(void ***)impl))(impl);
}

static void SourceRect(void *impl, int byte, ldwRect *r) {
    SourceRectFn fn = ((SourceRectFn *)*(void ***)impl)[1];
    fn(impl, (int)(signed char)byte, r);
}

// ================================================================ Use Unicode Font
// The chosen font: settings.ini [UnicodeFont] Face= (Segoe UI when none), and File= a .ttf/.otf the patcher copied
// beside this DLL (loaded for this game only). Each game font keeps its height, baseline and weight; its em is
// fitted so that FitReference is as wide as the game font draws it, within 60% to 130% of the font's own em
// (patcher/vf1_game_fonts.fit_unicode_font, the same arithmetic).
static const char FitReference[] = "The quick brown fox jumps over the lazy dog 0123456789";
static wchar_t ChosenFace[64];

static void ReadChosenFont() {
    if (ChosenFace[0]) return;
    wchar_t ini[MAX_PATH];
    unsigned at = WLen(PatcherFolder);
    const wchar_t *name = L"settings.ini";
    if (at + 13 >= MAX_PATH) return;
    Copy(ini, PatcherFolder, at * 2);
    Copy(ini + at, name, (WLen(name) + 1) * 2);
    GetPrivateProfileStringW(L"UnicodeFont", L"Face", L"Segoe UI", ChosenFace, 64, ini);
    if (!ChosenFace[0]) Copy(ChosenFace, L"Segoe UI", 9 * 2);
    wchar_t file[MAX_PATH];
    GetPrivateProfileStringW(L"UnicodeFont", L"File", L"", file, MAX_PATH, ini);
    if (file[0]) {
        // only a plain file name in the patcher's "Unicode Font" folder
        bool plain = true;
        for (wchar_t *p = file; *p; ++p) if (*p == L'\\' || *p == L'/' || *p == L':') plain = false;
        unsigned fl = WLen(Folder), nl = WLen(file);
        if (plain && fl + nl < MAX_PATH) {
            wchar_t full[MAX_PATH];
            Copy(full, Folder, fl * 2);
            Copy(full + fl, file, (nl + 1) * 2);
            AddFontResourceExW(full, FR_PRIVATE, 0);
        }
    }
}

static int FaceWidth(const wchar_t *face, int em, int weight, const char *text) {
    GdiFace *g = FaceFor(face, em, weight);
    if (!g || !g->ok) return 0;
    wchar_t w[64];
    int n = 0;
    while (text[n] && n < 63) { w[n] = (wchar_t)(unsigned char)text[n]; ++n; }
    HGDIOBJ old = SelectObject(GlyphDC, g->font);
    SIZE size = { 0, 0 };
    GetTextExtentPoint32W(GlyphDC, w, n, &size);
    SelectObject(GlyphDC, old);
    return size.cx;
}

static void SourceRect(void *impl, int byte, ldwRect *r);

static void FitChosenFont(FontExtra *f, void *impl) {
    ReadChosenFont();
    unsigned n = WLen(ChosenFace);
    Copy(f->style.face, ChosenFace, (n + 1) * 2);
    int game = 0;
    for (const char *p = FitReference; *p; ++p) {
        ldwRect r;
        SourceRect(impl, (unsigned char)*p, &r);
        game += r.right - r.left;
    }
    int em0 = f->style.em;
    int width = FaceWidth(f->style.face, em0, f->style.weight, FitReference);
    if (width <= 0 || game <= 0) return;      // not installed: the chain draws it at the font's own size
    int em = (em0 * game * 2 + width) / (2 * width);
    int lo = em0 * 6 / 10, hi = em0 * 13 / 10;
    if (em < lo) em = lo;
    if (em > hi) em = hi;
    f->style.em = em;
}

struct Run {
    unsigned *cps;
    unsigned char *widths;
    int n;
    unsigned buf[256];
    unsigned char wbuf[256];
};

static bool DecodeRun(Run *run, const char *text, int bytes, int whole = -1) {
    run->cps = run->buf; run->widths = run->wbuf;
    if (bytes > 256) {
        run->cps = (unsigned *)Alloc(sizeof(unsigned) * bytes);
        run->widths = (unsigned char *)Alloc((unsigned)bytes);
        if (!run->cps || !run->widths) {
            Free(run->cps); Free(run->widths);
            run->cps = run->buf; run->widths = run->wbuf;     // FreeRun must not free them again
            return false;
        }
    }
    run->n = Decode((const unsigned char *)text, bytes, run->cps, run->widths, whole);
    return true;
}
static void FreeRun(Run *run) {
    if (run->cps != run->buf) { Free(run->cps); Free(run->widths); }
}

// One letter's box: (sheet source rect, width). For a game byte the game's own GetCharSourceRect.
static void LetterBox(void *impl, const Letter &l, ldwRect *r) {
    if (l.extra) {
        r->left = l.extra->x; r->top = l.extra->y;
        r->right = l.extra->x + l.extra->w; r->bottom = l.extra->y + *(int *)((char *)impl + 4);
    } else {
        SourceRect(impl, l.byte, r);
    }
}

static void BlitLetter(void *window, SDL_Surface *surface, ldwRect rect, int x, int y, unsigned colour) {
    if (!surface) return;
    if (!Clip(window, &rect, &x, &y)) return;
    if ((colour >> 24) == 0xFF) {
        SDL_Rect src = { rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top };
        SDL_Rect dst = { x, y, src.w, src.h };
        IAT(IAT_UpperBlit, UpperBlitFn)(surface, &src, *(SDL_Surface **)((char *)window + 0x30), &dst);
    } else {
        float alpha = (float)((double)(colour >> 24) / 255.0);
        AlphaBlit(window, surface, x, y, rect, alpha, 1.0f, true);
    }
}

// Whole names for short forms, and names fitted to their spot on the screen (names.inc).
#include <intrin.h>
#pragma intrinsic(_AddressOfReturnAddress)
static const char *WithNames(const char *text, void *impl, char **owned, bool unfitted);
static unsigned GameSite(void *returnSlot);
static const char *NamesAt(const char *text, void *impl, unsigned site, char **owned);
static const char *OnScreen(void *window, void *impl, FontExtra *f, const char *text, int *x, int *y, char **owned);
static const char *WrapOnScreen(void *window, const char *text, int *x, int *y, int width, unsigned colour, void *font,
                                char **owned);
static bool ClampWanted(const char *text, int n);

// 0x409660 ldwGameWindowImpl::DrawString(text, x, y, colour, font), ret 0x14.
static void __fastcall DrawString(void *window, void *, const char *text, int x, int y, unsigned colour, void *font) {
    if (!font) font = *(void **)((char *)window + 0x5C);
    if (!font) return;
    void *impl = ImplOf(font);
    if (!impl || !*(void **)((char *)impl + 0xC)) return;
    int spacing = *(int *)((char *)impl + 8);
    if ((colour >> 24) == 0) colour = *(unsigned *)DefaultColour;
    SDL_Surface *game = Tinted(impl, colour);
    if (!game || !text) return;
    FontExtra *f = ExtraFor(impl);
    char *owned;
    text = NamesAt(text, impl, GameSite(_AddressOfReturnAddress()), &owned);
    char *placed;                                         // nothing runs off the screen (screen.inc)
    text = OnScreen(window, impl, f, text, &x, &y, &placed);
    Run run;
    if (!DecodeRun(&run, text, (int)Len(text))) { Free(placed); Free(owned); return; }
    int startX = x;
    for (int i = 0; i < run.n;) {
        int j = PieceEnd(f, run.cps, run.n, i);
        if (run.cps[i] == '\n' && j == i + 1) {
            y += *(int *)((char *)impl + 4);   // GetHeight(NULL) 0x4023F0
            x = startX;
            i = j;
            continue;
        }
        Letter l = LetterFor(f, impl, run.cps, i, j);
        i = j;
        ldwRect r;
        LetterBox(impl, l, &r);
        int w = r.right - r.left;
        if (w == 0) continue;
        SDL_Surface *s = l.extra ? TintedSheet(l.extra->sheet, colour) : game;
        BlitLetter(window, s, r, x, y, colour);
        x += w + spacing;
    }
    FreeRun(&run);
    Free(placed);
    Free(owned);
}

// The word wrapper's draws, kept so that an unchanged text is drawn again without being wrapped again (wrap.inc
// WrapText): while a text is wrapped, every DrawStringN that draws is noted with its arguments, its text as an offset
// into the wrapped text and its place relative to the wrapper's (x, y). A draw into another window, with another font
// or color, or of text outside the wrapped text is not noted: that wrap is not kept (only what the wrap's key holds
// is ever drawn again).
struct WrapDraw { void *window; int offset, count, dx, dy; unsigned colour; void *font; };
struct WrapRecording {
    const char *text; int n, x, y; WrapDraw *draws; int count, room; bool failed;
    void *impl, *font, *fontUsed; unsigned colour;
};
static WrapRecording *Recording;
static const int WrapMaxDraws = 4096;

static void RecordDraw(void *window, const char *text, int count, int x, int y, unsigned colour, void *font) {
    WrapRecording *r = Recording;
    if (r->failed) return;
    if (!text || text < r->text || text > r->text + r->n || r->count >= WrapMaxDraws || window != r->impl ||
        (font != r->font && font != r->fontUsed) || colour != r->colour) {
        r->failed = true;
        return;
    }
    if (r->count == r->room) {
        int room = r->room ? r->room * 2 : 32;
        WrapDraw *more = (WrapDraw *)Alloc(sizeof(WrapDraw) * (unsigned)room);
        if (!more) { r->failed = true; return; }
        Copy(more, r->draws, sizeof(WrapDraw) * (unsigned)r->count);
        Free(r->draws);
        r->draws = more;
        r->room = room;
    }
    WrapDraw *d = &r->draws[r->count++];
    d->window = window;
    d->offset = (int)(text - r->text);
    d->count = count;
    d->dx = x - r->x;
    d->dy = y - r->y;
    d->colour = colour;
    d->font = font;
}

// 0x409450: the same for the first `count` bytes; measureOnly draws nothing; returns the last line's width.
// A character that does not fit in `count` whole is not drawn (word wrapping never cuts one).
static int __fastcall DrawStringN(void *window, void *, const char *text, int count, int x, int y,
                                  bool measureOnly, unsigned colour, void *font) {
    if (Recording && !measureOnly) RecordDraw(window, text, count, x, y, colour, font);
    if (!font) font = *(void **)((char *)window + 0x5C);
    if (!font) return 0;
    void *impl = ImplOf(font);
    if (!impl || !*(void **)((char *)impl + 0xC)) return 0;
    int spacing = *(int *)((char *)impl + 8);
    if ((colour >> 24) == 0) colour = *(unsigned *)DefaultColour;
    SDL_Surface *game = Tinted(impl, colour);
    if (!game) return 0;
    if (count <= 0 || !text) return 0;
    int bytes = 0;
    while (bytes < count && text[bytes]) ++bytes;
    FontExtra *f = ExtraFor(impl);
    Run run;
    // word wrapping hands over pieces of a longer string: read the whole string, draw the characters in the piece
    if (!DecodeRun(&run, text, bytes, (int)Len(text))) return 0;
    int startX = x;
    for (int i = 0; i < run.n;) {
        int j = PieceEnd(f, run.cps, run.n, i);
        if (run.cps[i] == '\n' && j == i + 1) {
            y += *(int *)((char *)impl + 4);
            x = startX;
            i = j;
            continue;
        }
        Letter l = LetterFor(f, impl, run.cps, i, j);
        i = j;
        ldwRect r;
        LetterBox(impl, l, &r);
        int w = r.right - r.left;
        if (w == 0) continue;
        if (!measureOnly) {
            SDL_Surface *s = l.extra ? TintedSheet(l.extra->sheet, colour) : game;
            BlitLetter(window, s, r, x, y, colour);
        }
        x += w + spacing;
    }
    FreeRun(&run);
    return x - startX;
}

// The stock measure of `bytes` bytes of text, no names replaced: ldwFont::GetWidth's arithmetic.
static int Measure(void *impl, FontExtra *f, const char *text, int bytes, float scale) {
    int spacing = *(int *)((char *)impl + 8);
    Run run;
    if (!DecodeRun(&run, text, bytes)) return 0;
    int widest = 0, line = 0;
    for (int i = 0; i < run.n;) {
        int j = PieceEnd(f, run.cps, run.n, i);
        if (run.cps[i] == '\n' && j == i + 1) {
            if (line && line > widest) widest = line;
            line = 0;
            i = j;
            continue;
        }
        Letter l = LetterFor(f, impl, run.cps, i, j);
        i = j;
        ldwRect r;
        LetterBox(impl, l, &r);
        line += (int)((double)(spacing - r.left + r.right) * (double)scale);
    }
    FreeRun(&run);
    if (line > widest) widest = line;
    if (widest) widest -= spacing;
    return widest;
}
static int MeasureRaw(void *impl, FontExtra *f, const char *text, int bytes) {
    return Measure(impl, f, text, bytes, 1.0f);
}

// 0x402320 ldwFont::GetWidth(text, scale), ret 8.
static int __fastcall FontGetWidth(void *font, void *, const char *text, float scale) {
    void *impl = ImplOf(font);
    if (!impl || !ImplValid(impl) || !text) return 0;
    FontExtra *f = ExtraFor(impl);
    char *owned;
    text = NamesAt(text, impl, GameSite(_AddressOfReturnAddress()), &owned);
    int w = Measure(impl, f, text, (int)Len(text), scale);
    Free(owned);
    return w;
}

// ================================================================ typing
// The text a box holds is stored text (text_rule.inc): the game's string is what the box shows, and a typed character
// is added by the write rule, so a box's 1,200 bytes are bytes as stored.

// `s` (n bytes, in any form: UTF-8, stored, mixed) as canonical stored bytes on the heap (*out, NUL-terminated); the
// byte count, or -1 when memory is short.
static int CanonStored(const unsigned char *s, int n, unsigned char **out) {
    *out = 0;
    Run run;
    if (!DecodeRun(&run, (const char *)s, n)) return -1;
    unsigned char *buf = (unsigned char *)Alloc((unsigned)run.n * 4 + 4);
    if (!buf) { FreeRun(&run); return -1; }
    int m = EncodeStored(run.cps, run.n, buf);
    buf[m] = 0;
    FreeRun(&run);
    *out = buf;
    return m;
}

// `s` (n bytes of stored text) as UTF-8 into out (room for 4 * n + 1 bytes); the byte count.
static int StoredToUtf8(const unsigned char *s, int n, char *out) {
    Run run;
    int m = 0;
    if (DecodeRun(&run, (const char *)s, n)) {
        for (int i = 0; i < run.n; ++i) m += Utf8Put(run.cps[i], (unsigned char *)out + m);
        FreeRun(&run);
    }
    out[m] = 0;
    return m;
}

// The text in buf (len bytes) with code point cp added, stored by the write rule, on the heap and NUL-terminated
// (*m bytes), or 0 when memory is short. (The whole text is stored again: a character can change how its neighbours
// must be stored.) The caller frees it.
static unsigned char *AppendedText(const char *buf, int len, unsigned cp, int *m) {
    Run run;
    *m = 0;
    if (!DecodeRun(&run, buf, len)) return 0;
    unsigned *cps = (unsigned *)Alloc(sizeof(unsigned) * (unsigned)(run.n + 1));
    unsigned char *out = (unsigned char *)Alloc((unsigned)(run.n + 1) * 4 + 4);
    if (cps && out) {
        for (int i = 0; i < run.n; ++i) cps[i] = run.cps[i];
        cps[run.n] = cp;
        *m = EncodeStored(cps, run.n + 1, out);
        out[*m] = 0;
    } else {
        Free(out);
        out = 0;
    }
    Free(cps);
    FreeRun(&run);
    return out;
}

// Removes the last whole character (cluster) of the text in buf (len bytes), the rest stored again by the rule.
static void DropLastCluster(char *buf, int len) {
    Run run;
    if (len <= 0) return;
    if (!DecodeRun(&run, buf, len)) { buf[len - 1] = 0; return; }
    int last = 0;
    for (int i = 0; i < run.n;) { last = i; i = ClusterEnd(run.cps, run.n, i); }
    unsigned char *out = (unsigned char *)Alloc((unsigned)run.n * 4 + 4);
    if (!out) { FreeRun(&run); buf[len - 1] = 0; return; }
    int m = EncodeStored(run.cps, last, out);
    Copy(buf, out, (unsigned)m);
    buf[m] = 0;
    Free(out);
    FreeRun(&run);
}

// The longest start of s (n bytes of stored text) in whole characters whose stored bytes fit in `room`: written to
// out (room bytes at most, no NUL); the byte count. (A start's stored length never shrinks as it grows, so the cut is
// found by halving.)
static int FitStored(const unsigned char *s, int n, int room, unsigned char *out) {
    if (room <= 0) return 0;
    Run run;
    if (!DecodeRun(&run, (const char *)s, n)) return 0;
    int *ends = (int *)Alloc(sizeof(int) * (unsigned)(run.n + 1));
    unsigned char *tmp = (unsigned char *)Alloc((unsigned)run.n * 4 + 4);
    int m = 0;
    if (ends && tmp) {
        int count = 0;
        for (int i = 0; i < run.n;) { i = ClusterEnd(run.cps, run.n, i); ends[count++] = i; }
        int lo = 0, hi = count;
        while (lo < hi) {
            int mid = (lo + hi + 1) / 2;
            if (EncodeStored(run.cps, ends[mid - 1], tmp) <= room) lo = mid; else hi = mid - 1;
        }
        if (lo) { m = EncodeStored(run.cps, ends[lo - 1], tmp); Copy(out, tmp, (unsigned)m); }
    }
    Free(ends);
    Free(tmp);
    FreeRun(&run);
    return m;
}

struct TextControl {               // ldwTextControlImpl, the fields the stock handler uses
    unsigned char raw[0x38];
};
#define TC_I(c, off) (*(int *)((c)->raw + (off)))
#define TC_B(c, off) ((c)->raw[(off)])
#define TC_P(c, off) (*(char **)((c)->raw + (off)))

#include "../common/save_route.h"     // one folder per save: where the Names file is (names.inc)
#include "names.inc"
#include "wrap.inc"
#include "screen.inc"

// A mark typed right after a character that was refused belongs to that character and is refused too: it must never
// land on the box's last character. RefusedState 1: the last typed character was refused (a following extender is
// refused); 2: a zero width joiner was refused (the character after it joins it, so that is refused as well).
static TextControl *RefusedBox;
static int RefusedState;
static bool JoinsRefused(TextControl *c, unsigned cp) {
    if (RefusedBox != c) return false;
    return RefusedState == 2 || IsExtender(cp);
}
static bool Refuse(TextControl *c, unsigned cp) {
    RefusedBox = c;
    RefusedState = cp == 0x200D ? 2 : 1;
    return true;
}
static void Accepted(TextControl *c) {
    if (RefusedBox == c) { RefusedBox = 0; RefusedState = 0; }
}

// A box that is not a name box never gets wider than its stock text could be: a typed character that would make the
// text wider than its byte limit times the widest plain letter of its font is refused. (A name box scrolls instead.)
static bool WiderThanStock(TextControl *c, const char *text) {
    void *font = *(void **)(c->raw + 0x3C);
    if (!font) {
        void *window = *(void **)0x500668;
        font = window ? *(void **)((char *)*(void **)window + 0x5C) : 0;
    }
    if (!font) return false;
    float scale = *(float *)(c->raw + 0x58);
    int widest = 0;
    for (char ch = 0x21; ch <= 0x7E; ++ch) {
        char one[2] = { ch, 0 };
        int w = GameGetWidth(font, one, scale);
        if (w > widest) widest = w;
    }
    return GameGetWidth(font, text, scale) > TC_I(c, 0x28) * widest;
}

// Adds code point cp to the box's text; false (the text as it was) when it would pass the box's bytes as stored, or,
// in a box that is not a name box, the widest stock text.
static bool AppendToBox(TextControl *c, char *buf, int len, unsigned cp) {
    int m;
    unsigned char *out = AppendedText(buf, len, cp, &m);
    bool ok = out && m <= TC_I(c, 0x28) && (IsNameBox(c) || !WiderThanStock(c, (const char *)out));
    if (ok) { Copy(buf, out, (unsigned)m); buf[m] = 0; }
    Free(out);
    return ok;
}

// 0x40DA70 ldwTextControlImpl::HandleMessage(message, a, b), ret 0xC: the stock rules, plus a whole code
// point posted as (5, 0, 0x40000000 | cp) is added by the write rule when it fits, and backspace deletes a whole
// character.
static bool __fastcall TextMessage(TextControl *c, void *, int message, int a, int ch) {
    if (!TC_B(c, 0x25) || !*((char *)TC_P(c, 0x1C) + 8)) return false;
    if (message == 6) return a != 0x3E8;
    if (message != 5) return false;
    char *buf = TC_P(c, 0x30);
    int len = TC_B(c, 0x2F) ? TC_I(c, 0x34) : (int)Len(buf);
    if (ch == 8) {
        RefusedBox = 0;
        if (len > 0) {
            if (TC_B(c, 0x2F)) buf[len - 1] = 0; else DropLastCluster(buf, len);
            PostChanged(Messages(), 0xC, TC_I(c, 4));
        }
        return true;
    }
    if (ch == 0xD || ch == 9) { EndEdit(c); return true; }
    unsigned typed = (ch & UnicodeKey) ? ((unsigned)ch & 0x1FFFFF) : (unsigned)ch;
    if (ch & UnicodeKey) {
        // a numbers-only box, a box in its other mode, or a control character: not typed
        if (TC_B(c, 0x2D) || TC_B(c, 0x2F) || typed < 0x20 || (typed >= 0x7F && typed < 0xA0) || typed > 0x10FFFF ||
            (typed >= 0xD800 && typed <= 0xDFFF))
            return true;
        if (len >= TC_I(c, 0x28) || JoinsRefused(c, typed) || !AppendToBox(c, buf, len, typed))   // bytes as stored
            return Refuse(c, typed);
        Accepted(c);
        PostChanged(Messages(), 0xC, TC_I(c, 4));
        return true;
    }
    bool numeric = TC_B(c, 0x2D) != 0;
    bool ok = (!numeric && ch > 0x1F && ch <= 0xFF) || (numeric && ch >= 0x30 && ch <= 0x39) || (len == 0 && ch == 0x2D);
    if (len >= TC_I(c, 0x28)) return ok ? Refuse(c, typed) : true;
    if (!ok) return true;
    if (JoinsRefused(c, typed) || (IsNameBox(c) && len + 1 > VF1_NAME_BOX_BYTES)) return Refuse(c, typed);
    buf[len] = (char)ch;
    buf[len + 1] = 0;
    Accepted(c);
    PostChanged(Messages(), 0xC, TC_I(c, 4));
    return true;
}

// 0x40D740 ldwTextControl::GetText(buffer, size), ret 8: strncpy(buffer, text, size); buffer[size-1] = 0 --
// and never a piece of a character.
// A name box gives the game the short form of a longer name (names.inc ShortFor), recording the whole name in the
// Names file of the slot the call site writes to.
static void __fastcall GetText(void *control, void *, char *buffer, int size) {
    TextControl *box = *(TextControl **)((char *)control + 0x10);
    char *text = TC_P(box, 0x30);
    if (size <= 0) return;
    int n = (int)Len(text);
    if (IsNameBox(box) && !TC_B(box, 0x2F) && size - 1 < VF1_NAME_BOX_BYTES) {
        unsigned ret = (unsigned)(UINT_PTR)_ReturnAddress();
        for (unsigned i = 0; i < sizeof KeepWhenUnchanged / sizeof KeepWhenUnchanged[0]; ++i)
            if (KeepWhenUnchanged[i] == ret && StillAsOpened(box)) {
                for (int k = 0; k < size; ++k) buffer[k] = 0;   // "": the game keeps the stored name
                return;
            }
        int slot = 0;
        for (unsigned i = 0; i < sizeof NameSites / sizeof NameSites[0]; ++i)
            if (NameSites[i].ret == ret) slot = NameSites[i].slot < 0 ? SlotNow() : NameSites[i].slot;
        char out[VF1_NAME_BOX_BYTES + 1];
        int keep = ShortFor(text, n, size - 1, slot, out);      // by the write rule, the short form too
        int i = 0;
        for (; i < keep; ++i) buffer[i] = out[i];
        for (; i < size; ++i) buffer[i] = 0;
        return;
    }
    int keep = n;
    if (n > size - 1) {                           // too long: its start in whole characters (stored again by the rule)
        keep = FitStored((const unsigned char *)text, n, size - 1, (unsigned char *)buffer);
    } else {
        for (int k = 0; k < n; ++k) buffer[k] = text[k];
    }
    int i = keep;
    for (; i < size; ++i) buffer[i] = 0;          // strncpy pads with NULs
}

// The SDL_TEXTINPUT case: the event's text (UTF-8) at [esp+0x30]; eax = its length. 1 byte goes on as the
// stock game does (0x4049C4); anything longer is posted a character at a time here.
//
// The game's SDL2.dll (2.0.3) makes typed text in WM_KEYDOWN (0x100EC509): ToUnicode gives ONE UTF-16 unit, and its
// UTF-32 -> UTF-8 conversion (0x100EC5B1..0x100EC6D4) writes that unit alone as 3 bytes, so a character above
// U+FFFF (an emoji, Cuneiform) arrives as two SDL_TEXTINPUT events: "ED A0..AF xx" (the high surrogate), then
// "ED B0..BF xx" (the low one). Neither is UTF-8, so both were dropped. (That SDL ignores WM_CHAR, 0x100EC7AF; an
// input method's whole words come from WM_IME_COMPOSITION as real UTF-8.) A high half waits for the next event; a
// low half right after it makes the whole code point; any other text in between drops the waiting half.
extern "C" __declspec(dllexport) volatile unsigned VF1Text_PendingHigh = 0;   // a high half waiting, or 0

static int SurrogateAt(const unsigned char *s, int n, unsigned *unit) {
    if (n < 3 || s[0] != 0xED || s[1] < 0xA0 || s[1] > 0xBF || (s[2] & 0xC0) != 0x80) return 0;
    *unit = 0xD000u | ((unsigned)(s[1] & 0x3F) << 6) | (s[2] & 0x3Fu);
    return 3;
}

static void __cdecl PostTypedText(const char *text) {
    int n = (int)Len(text);
    for (int i = 0; i < n;) {
        unsigned cp;
        unsigned unit;
        int s = SurrogateAt((const unsigned char *)text + i, n - i, &unit);
        if (s) {
            i += s;
            if (unit < 0xDC00) { VF1Text_PendingHigh = unit; continue; }
            unsigned high = VF1Text_PendingHigh;
            VF1Text_PendingHigh = 0;
            if (!high) continue;                              // a low half alone is never typed
            cp = 0x10000 + ((high - 0xD800) << 10) + (unit - 0xDC00);
            Post(Messages(), 5, 0, UnicodeKey | (int)cp);
            continue;
        }
        VF1Text_PendingHigh = 0;
        int k = Utf8At((const unsigned char *)text + i, n - i, &cp);
        if (!k) { ++i; continue; }
        i += k;
        if (cp < 0x20 || (cp >= 0x7F && cp < 0xA0)) continue;     // control characters are never typed
        Post(Messages(), 5, 0, cp < 0x80 ? (int)cp : (UnicodeKey | (int)cp));
    }
}

static const unsigned TextInputSite = 0x4049BB, TextInputOne = 0x4049C4, TextInputDone = 0x404A87;
__declspec(naked) static void TextInputDetour() {
    __asm {
        cmp eax, 1
        jne several
        mov dword ptr [VF1Text_PendingHigh], 0
        push TextInputOne
        ret
    several:
        lea eax, [esp + 0x30]
        push eax
        call PostTypedText
        add esp, 4
        push TextInputDone
        ret
    }
}

// ================================================================ installing
static bool WriteCode(unsigned site, const unsigned char *bytes, int n) {
    DWORD old;
    if (!VirtualProtect((void *)site, (SIZE_T)n, PAGE_EXECUTE_READWRITE, &old)) return false;
    Copy((void *)site, bytes, (unsigned)n);
    VirtualProtect((void *)site, (SIZE_T)n, old, &old);
    FlushInstructionCache(GetCurrentProcess(), (void *)site, (SIZE_T)n);
    return true;
}

struct Hook { unsigned site; unsigned char stock[9]; int n; void *target; };

extern "C" __declspec(dllexport) volatile unsigned VF1Text_Installed = 0;
static volatile int HooksAllIn = 0;                // set once, after the last of the hooks is written

// For vf1tr.dll and vf1fun.dll's Copy and Paste: does the game now draw and store UTF-8? Nonzero only once every hook
// is installed (the DLL installs all or nothing), not merely because the DLL is loaded. Modelled on Fish / Plant's
// FtfpUnicodeTextActive. Exported undecorated: the linker pragma names the stdcall symbol.
#pragma comment(linker, "/EXPORT:VF1Text_UnicodeTextActive=_VF1Text_UnicodeTextActive@0")
extern "C" int __stdcall VF1Text_UnicodeTextActive() { return HooksAllIn; }

extern "C" __declspec(dllexport) int __cdecl VF1Text_Startup() {
    static const Hook hooks[] = {
        { 0x402320, { 0x83, 0xEC, 0x10, 0x55, 0x8B, 0x69, 0x04 }, 7, (void *)&FontGetWidth },
        { 0x409660, { 0x83, 0xEC, 0x44, 0x8B, 0x44, 0x24, 0x58 }, 7, (void *)&DrawString },
        { 0x409450, { 0x83, 0xEC, 0x4C, 0x8B, 0x44, 0x24, 0x68 }, 7, (void *)&DrawStringN },
        { 0x40D740, { 0x8B, 0x41, 0x10, 0x8B, 0x48, 0x30, 0x56 }, 7, (void *)&GetText },
        { 0x40DA70, { 0x80, 0x79, 0x25, 0x00, 0x0F, 0x84, 0xD5, 0x00, 0x00 }, 9, (void *)&TextMessage },
        { TextInputSite, { 0x83, 0xF8, 0x01, 0x0F, 0x85, 0xC3, 0x00, 0x00, 0x00 }, 9, (void *)&TextInputDetour },
        // one character limit for every name box (names.inc)
        { 0x40D370, { 0x53, 0x8A, 0x5C, 0x24, 0x08 }, 5, (void *)&SetEditableHook },
        { 0x40D430, { 0x56, 0x8B, 0xF1, 0x8B, 0x46, 0x30 }, 6, (void *)&SetTextHook },
        { 0x40D140, { 0x83, 0xEC, 0x34, 0x56, 0x8B, 0xF1 }, 6, (void *)&BoxDrawHook },
        { 0x409D70, { 0x81, 0xEC, 0xDC, 0x04, 0x00, 0x00 }, 6, (void *)&WrapHook },
    };
    const int count = (int)(sizeof hooks / sizeof hooks[0]);
    // all or nothing: every site must hold the stock bytes
    for (int i = 0; i < count; ++i)
        if (!Same((void *)hooks[i].site, hooks[i].stock, (unsigned)hooks[i].n)) return 0;
    if (!FindFolder()) return 0;
    for (int i = 0; i < count; ++i) {
        unsigned char patch[16];
        patch[0] = 0xE9;
        *(int *)(patch + 1) = (int)((unsigned)hooks[i].target - (hooks[i].site + 5));
        for (int k = 5; k < hooks[i].n; ++k) patch[k] = 0x90;
        if (!WriteCode(hooks[i].site, patch, hooks[i].n)) return 0;
        VF1Text_Installed |= 1u << i;
    }
    HooksAllIn = 1;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
