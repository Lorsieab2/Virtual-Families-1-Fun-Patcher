// vf1text.dll / vf1font.dll: HD Graphics for the letters this DLL makes itself (the owner, 2026-12-11: "upscale every
// graphic ... no skips"). vf1sharp.dll's HD renderer draws the game K times the size (2 or 4) with the patcher's HD
// art; the letters here are pictures the renderer never loads, so this DLL tells it about them
// (vf1sharp.c's VF1SharpPicture_Hd* exports, hd/hd_render_vf1.h "pictures made while the game runs"):
//   * the patcher-made letter sheet ("Unicode Text\<font>.png") gets its packaged HD art, as the game's own fonts do
//     (VF1SharpPicture_HdSheet);
//   * a page of letters Windows draws while the game runs keeps a copy K times the size, and every letter put on the
//     page is drawn a second time, by Windows at K times the size, on the copy: that copy is the page's HD picture
//     (VF1SharpPicture_HdPage; ...HdPageChanged: only the part a letter was drawn on goes into its texture). A letter
//     Windows cannot draw (the missing-letter box) is its 1x pixels made K times as big;
//   * a colored copy of a sheet or page is that sheet's HD picture times the color (VF1SharpPicture_HdTint), as the
//     game's colored fonts are.
// Nothing here runs when HD is off (VF1SharpPicture_HdScale 0) or vf1sharp.dll is not loaded: no copy is made.

typedef int (__cdecl *HdScaleFn)(void);
typedef int (__cdecl *HdPageFn)(void *, const unsigned char *, int, int);
typedef void (__cdecl *HdPageChangedFn)(void *, int, int, int, int);
typedef void (__cdecl *HdTintFn)(void *, void *, unsigned);
typedef void (__cdecl *HdSheetFn)(void *, const wchar_t *);
static struct {
    bool looked;
    HdScaleFn scale;
    HdPageFn page;
    HdPageChangedFn changed;
    HdTintFn tint;
    HdSheetFn sheet;
} Hd;

static bool HdLook() {
    if (!Hd.looked) {
        Hd.looked = true;
        HMODULE m = GetModuleHandleW(L"vf1sharp.dll");
        if (m) {
            Hd.scale = (HdScaleFn)GetProcAddress(m, "VF1SharpPicture_HdScale");
            Hd.page = (HdPageFn)GetProcAddress(m, "VF1SharpPicture_HdPage");
            Hd.changed = (HdPageChangedFn)GetProcAddress(m, "VF1SharpPicture_HdPageChanged");
            Hd.tint = (HdTintFn)GetProcAddress(m, "VF1SharpPicture_HdTint");
            Hd.sheet = (HdSheetFn)GetProcAddress(m, "VF1SharpPicture_HdSheet");
            if (!Hd.scale || !Hd.page || !Hd.changed || !Hd.tint || !Hd.sheet) Hd.scale = 0;
        }
    }
    return Hd.scale != 0;
}

static void HdSheet(SDL_Surface *sheet, const wchar_t *path) {
    if (sheet && HdLook() && Hd.scale() > 1) Hd.sheet(sheet, path);
}

static void HdTint(SDL_Surface *sheet, SDL_Surface *tinted, unsigned colour) {
    if (sheet && tinted && HdLook() && Hd.scale() > 1) Hd.tint(sheet, tinted, colour);
}

// A new page: its K-times copy (1 byte a texel, the letter's alpha; a color page 4, ARGB), kept for the session.
static void HdNewPage(Sheet *page) {
    page->hd = 0;
    page->hdK = 0;
    if (!page->white || !HdLook()) return;
    int k = Hd.scale();
    if (k < 2) return;
    int bytes = page->colour ? 4 : 1;
    unsigned w = (unsigned)(page->white->w * k), h = (unsigned)(page->white->h * k);
    unsigned char *px = (unsigned char *)Alloc(w * h * (unsigned)bytes);
    if (!px) return;
    if (!Hd.page(page->white, px, (int)(w * (unsigned)bytes), bytes)) { Free(px); return; }
    page->hd = px;
    page->hdK = k;
}

// The letter `e` (just put on its page from `rows1`, w1 wide at 1x) on the page's copy: drawn by Windows K times the
// size (`drawn`: it was drawn by Windows at 1x too), else its 1x pixels made K times as big.
static void HdPutLetter(FontExtra *f, Extra *e, const unsigned *use, int count, bool drawn, const unsigned char *rows1,
                        int w1) {
    Sheet *page = e ? e->sheet : 0;
    if (!page || !page->hd || page->colour) return;
    const int k = page->hdK, pitch = page->white->w * k, H = f->height * k, W = e->w * k;
    unsigned char *rows = 0;
    int w = 0;
    bool big = false;
    if (drawn) {
        Style s = f->style;
        s.em *= k;
        s.baseline *= k;
        big = DrawLetter(s, H, use, count, &rows, &w);
    }
    unsigned char *dst = page->hd + (unsigned)(e->y * k) * (unsigned)pitch + (unsigned)(e->x * k);
    for (int y = 0; y < H; ++y)
        for (int x = 0; x < W; ++x) {
            unsigned v;
            if (big) v = x < w ? f->style.lut[rows[y * w + x]] : 0;
            else {
                v = x / k < w1 ? rows1[(y / k) * w1 + x / k] : 0;
                if (drawn) v = f->style.lut[v];
            }
            dst[y * pitch + x] = (unsigned char)v;
        }
    if (rows) Free(rows);
    Hd.changed(page->white, e->x * k, e->y * k, W, H);
}

// A color letter `e` (straight RGBA rows1, w1 wide at 1x) on its color page's copy: drawn again K times the size.
static void HdPutColour(FontExtra *f, Extra *e, const wchar_t *face, const wchar_t *text, int units,
                        const unsigned char *rows1, int w1) {
    Sheet *page = e ? e->sheet : 0;
    if (!page || !page->hd || !page->colour) return;
    const int k = page->hdK, pitch = page->white->w * k, H = f->height * k, W = e->w * k;
    unsigned char *rows = 0;
    int w = 0;
    bool big = VF1Text_ColourLetter(face, 400, f->style.em * k, f->style.baseline * k, H, text, units, &rows, &w) &&
               rows;
    unsigned *dst = (unsigned *)page->hd + (unsigned)(e->y * k) * (unsigned)pitch + (unsigned)(e->x * k);
    for (int y = 0; y < H; ++y)
        for (int x = 0; x < W; ++x) {
            const unsigned char *s = 0;
            if (big) s = x < w ? rows + (y * w + x) * 4 : 0;
            else if (x / k < w1) s = rows1 + ((y / k) * w1 + x / k) * 4;
            dst[y * pitch + x] = s && s[3] ? (unsigned)s[3] << 24 | (unsigned)s[0] << 16 | (unsigned)s[1] << 8 | s[2] : 0;
        }
    if (rows) Free(rows);
    Hd.changed(page->white, e->x * k, e->y * k, W, H);
}
