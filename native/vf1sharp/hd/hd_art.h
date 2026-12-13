/* hd_art.h -- the packaged HD art (the owner's HD renderer spec, Phase 4; "PACKAGE and cache 4x art"): pictures made
   once, offline, by the HD art pipeline (waifu2x swin_unet, 2x and 4x), shipped by the patcher in
   "Virtual Villagers Fun Patcher Files\HD Art\<k>x\" with an index.txt, and loaded ONCE per picture (at its first draw)
   into a GPU texture.  Nothing is resized or processed in the game: each draw only samples the texture.

   index.txt (written at patch time by src/package_hd_art.py from the art's listing.json), one line a picture, tab-separated:
     P  name  file  kind  logical_w  logical_h  texture_w  texture_h  cell_w  cell_h  cols  rows  gutter  fnv
   kind 0 whole (texel = logical * k), 1 grid (cells of cell_w x cell_h, each stored with `gutter` extruded texels
   around it: cell (c, r) starts at texel (c * (cell_w * k + 2 * gutter) + gutter, r * (...) + gutter)), 2 glyphs
   (the lines after it: G  x0  y0  x1  y1  tx  ty, each glyph's logical box and its texel origin).  name: the
   picture's file name, lower case; fnv: FNV-1a 32 of the game's own picture file, so a picture a mod changed (another
   file with that name) keeps its own 1x art.

   The PNGs are decoded with the game's own SDL2_image (already in the process), converted to ARGB8888 with its SDL2;
   the biggest pictures come as BC3 (DXT5) .dds files the packager made, copied to the GPU as they are. */

#include "hd_index.h"   /* index.txt: hd_arts, hd_glyphs, hd_tile_files */

#define hd_art_int hd_index_int

/* A picture bigger than a texture the card takes, as a grid of tiles (hd_math.h, hd_tile_cuts): tile (i, j) holds the
   texels [cx[i], cx[i + 1]) x [cy[j], cy[j + 1]) of the picture. */
typedef struct {
    int nx, ny;
    int cx[HD_TILES_MAX + 1], cy[HD_TILES_MAX + 1];
    IDirect3DTexture9 *tex[HD_TILES_MAX * HD_TILES_MAX];
    int file[HD_TILES_MAX * HD_TILES_MAX];   /* tile files cut at patch time: the tile's index in hd_tile_files */
} hd_art_tiles;

static void hd_art_tiles_free(void *p) {
    hd_art_tiles *t = (hd_art_tiles *)p;
    int i;
    if (t == NULL) return;
    for (i = 0; i < t->nx * t->ny; ++i) {
        if (t->tex[i] != NULL) IDirect3DTexture9_Release(t->tex[i]);
    }
    free(t);
}

static wchar_t hd_art_dir[MAX_PATH];
static HMODULE hd_sdl_module;

static struct {
    void *(__cdecl *img_load)(const char *);
    void *(__cdecl *convert_format)(void *, unsigned int, unsigned int);
    void(__cdecl *free_surface)(void *);
} hd_img;

/* The whole of a small file into memory (NUL-terminated).  NULL: none. */
static char *hd_art_read(const wchar_t *path, DWORD *size) {
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    DWORD n, got = 0;
    char *data;
    if (f == INVALID_HANDLE_VALUE) return NULL;
    n = GetFileSize(f, NULL);
    if (n == INVALID_FILE_SIZE || n > (64u << 20) || (data = (char *)malloc((size_t)n + 1)) == NULL) {
        CloseHandle(f);
        return NULL;
    }
    if (!ReadFile(f, data, n, &got, NULL) || got != n) {
        CloseHandle(f);
        free(data);
        return NULL;
    }
    CloseHandle(f);
    data[n] = 0;
    if (size != NULL) *size = n;
    return data;
}

/* The art for scale k (2 or 4), if the patcher shipped it.  0: none (HD then draws the original art, filtered). */
static int hd_art_open(int k) {
    wchar_t index[MAX_PATH + 32];
    char *data;
    DWORD size;
    char sub[32];
    /* the folder as the patcher's own leaf ("HD Art\<k>x"): the path helper refuses an empty leaf */
    wsprintfA(sub, "HD Art\\%dx", k);
    if (vvfp_patcher_file_path_w(hd_art_dir, MAX_PATH, sub) == 0) return 0;
    wsprintfW(index, L"%s\\index.txt", hd_art_dir);
    if ((data = hd_art_read(index, &size)) == NULL) return 0;
    hd_index_parse(data, size);
    free(data);
    if (hd_sdl_module != NULL) {
        HMODULE image = GetModuleHandleW(L"SDL2_image.dll");
        hd_img.img_load = image != NULL ? (void *(__cdecl *)(const char *))GetProcAddress(image, "IMG_Load") : NULL;
        hd_img.convert_format = (void *(__cdecl *)(void *, unsigned int, unsigned int))GetProcAddress(
            hd_sdl_module, "SDL_ConvertSurfaceFormat");
        hd_img.free_surface = (void(__cdecl *)(void *))GetProcAddress(hd_sdl_module, "SDL_FreeSurface");
    }
    return hd_narts > 0 && hd_img.img_load != NULL && hd_img.convert_format != NULL && hd_img.free_surface != NULL;
}

/* The entry for a picture the game loaded as `name` ("Images/x.png", "x.png", ...): by its file name.  -1: none. */
static int hd_art_find(const char *name) {
    const char *base = name;
    char low[64];
    int i, n;
    for (; *name; ++name) {
        if (*name == '/' || *name == '\\') base = name + 1;
    }
    for (n = 0; base[n] && n < (int)sizeof low - 1; ++n) {
        low[n] = (char)(base[n] >= 'A' && base[n] <= 'Z' ? base[n] + 32 : base[n]);
    }
    low[n] = 0;
    for (i = 0; i < hd_narts; ++i) {
        if (lstrcmpA(hd_arts[i].name, low) == 0) return i;
    }
    return -1;
}

/* FNV-1a 32 of a file the game loaded (its name as the loader had it: from the game's folder, or its Images
   folder).  0: not found. */
static unsigned int hd_art_file_fnv(const char *name) {
    wchar_t path[MAX_PATH], exe[MAX_PATH], *slash = NULL, *w;
    static const char *const PREFIX[2] = {"", "Images\\"};
    int attempt;
    if (GetModuleFileNameW(NULL, exe, MAX_PATH) == 0) return 0;
    for (w = exe; *w; ++w) {
        if (*w == '\\' || *w == '/') slash = w;
    }
    if (slash == NULL) return 0;
    slash[1] = 0;
    for (attempt = 0; attempt < 2; ++attempt) {
        char rel[MAX_PATH];
        DWORD size;
        char *data;
        wsprintfA(rel, "%s%s", PREFIX[attempt], name);
        lstrcpynW(path, exe, MAX_PATH);
        if (MultiByteToWideChar(CP_ACP, 0, rel, -1, path + lstrlenW(path), MAX_PATH - lstrlenW(path)) == 0) continue;
        for (w = path; *w; ++w) {
            if (*w == '/') *w = '\\';
        }
        if ((data = hd_art_read(path, &size)) != NULL) {
            unsigned int h = 2166136261u;
            DWORD i;
            for (i = 0; i < size; ++i) h = (h ^ (unsigned char)data[i]) * 16777619u;
            free(data);
            return h;
        }
    }
    return 0;
}

/* A static GPU texture of the art: filled through a SYSTEMMEM staging texture that is released at once, so no CPU copy
   of the art stays in the game's 32-bit address space (the GPU keeps the only one).  rows: pixel rows, or 4x4 block
   rows for DXT5.  NULL: not made. */
static IDirect3DTexture9 *hd_art_texture(int w, int h, D3DFORMAT format, const unsigned char *src, int src_pitch,
                                         int rows) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    IDirect3DTexture9 *staging = NULL, *t = NULL;
    D3DLOCKED_RECT locked;
    int y, row_bytes = format == D3DFMT_DXT5 ? (w + 3) / 4 * 16 : w * 4;
    if (FAILED(IDirect3DDevice9_CreateTexture(dev, w, h, 1, 0, format, D3DPOOL_SYSTEMMEM, &staging, NULL))) return NULL;
    if (SUCCEEDED(IDirect3DTexture9_LockRect(staging, 0, &locked, NULL, 0))) {
        for (y = 0; y < rows; ++y) {
            memcpy((unsigned char *)locked.pBits + (size_t)y * locked.Pitch, src + (size_t)y * src_pitch,
                   (size_t)row_bytes);
        }
        IDirect3DTexture9_UnlockRect(staging, 0);
        if (FAILED(IDirect3DDevice9_CreateTexture(dev, w, h, 1, 0, format, D3DPOOL_DEFAULT, &t, NULL)) ||
            FAILED(IDirect3DDevice9_UpdateTexture(dev, (IDirect3DBaseTexture9 *)staging, (IDirect3DBaseTexture9 *)t))) {
            if (t != NULL) IDirect3DTexture9_Release(t);
            t = NULL;
        }
    }
    IDirect3DTexture9_Release(staging);
    return t;
}

/* hd_art_texture; when the graphics card has no room for it, once more after every picture not drawn this frame is
   released (they load again at their next draw). */
static IDirect3DTexture9 *hd_art_make(int w, int h, D3DFORMAT format, const unsigned char *src, int src_pitch,
                                      int rows) {
    IDirect3DTexture9 *t = hd_art_texture(w, h, format, src, src_pitch, rows);
    if (t == NULL) {
        unsigned int before = (unsigned int)(hd_reg.tex_bytes >> 20);
        int released = hd_reg_evict(&hd_reg, 0);
        if (released > 0) {
            hd_log("No graphics memory for a %d x %d picture at %u MB: %d pictures not drawn this frame were released "
                   "to make room.", w, h, before, released);
            t = hd_art_texture(w, h, format, src, src_pitch, rows);
        }
    }
    return t;
}

/* The boxes of one axis (0: x, 1: y) no tile cut may go through, in texels: each sheet cell with its gutters, each
   glyph with its gutters, or the whole picture.  Returns the count (lo / hi malloc'd; free them), -1 out of memory. */
static int hd_art_boxes(const hd_art_entry *e, int axis, int k, int **lo, int **hi) {
    int n, i, g = e->gutter;
    if (e->kind == 1) n = axis ? e->rows : e->cols;
    else if (e->kind == 2) n = e->nglyphs;
    else n = 1;
    if (n < 1) n = 1;
    *lo = (int *)malloc((size_t)n * sizeof(int));
    *hi = (int *)malloc((size_t)n * sizeof(int));
    if (*lo == NULL || *hi == NULL) {
        free(*lo);
        free(*hi);
        return -1;
    }
    for (i = 0; i < n; ++i) {
        if (e->kind == 1) {
            int stride = (axis ? e->ch : e->cw) * k + 2 * g;
            (*lo)[i] = i * stride;
            (*hi)[i] = (i + 1) * stride;
        } else if (e->kind == 2 && e->nglyphs > 0) {
            const hd_glyph *gl = &hd_glyphs[e->first_glyph + i];
            int t0 = axis ? gl->ty : gl->tx, len = axis ? gl->ly1 - gl->ly0 : gl->lx1 - gl->lx0;
            (*lo)[i] = t0 - g;
            (*hi)[i] = t0 + len * k + g;
        } else {
            (*lo)[i] = 0;
            (*hi)[i] = axis ? e->th : e->tw;
        }
    }
    return n;
}

/* The tile grid for a picture bigger than `maxt` texels a side: NULL (and the reason logged) when it cannot be cut on
   its boxes' edges -- one cell or glyph bigger than a tile, a whole picture, a BC3 file, or too many tiles. */
static hd_art_tiles *hd_art_plan_tiles(const hd_art_entry *e, const char *name, int k, int maxt) {
    hd_art_tiles *t = NULL;
    int *lo = NULL, *hi = NULL, n, axis, len = lstrlenA(e->file);
    const char *why = NULL;
    if (len > 4 && lstrcmpiA(e->file + len - 4, ".dds") == 0) why = "it is a BC3 picture";
    else if (e->kind == 0) why = "it is one whole picture, which cannot be cut without a seam";
    if (why == NULL && (t = (hd_art_tiles *)calloc(1, sizeof *t)) != NULL) {
        for (axis = 0; axis < 2; ++axis) {
            n = hd_art_boxes(e, axis, k, &lo, &hi);
            if (n < 0) break;
            n = hd_tile_cuts(axis ? e->th : e->tw, maxt, lo, hi, n, axis ? t->cy : t->cx, HD_TILES_MAX);
            free(lo);
            free(hi);
            if (n == 0) break;
            if (axis) t->ny = n;
            else t->nx = n;
        }
        if (t->nx > 0 && t->ny > 0) return t;
        free(t);
        why = "one of its cells or glyphs is bigger than a tile, or it needs too many tiles";
    } else if (why == NULL) {
        why = "out of memory";
    }
    hd_log("HD art for %s not used: it is %dx%d, bigger than one texture tile on this graphics card (%d), and it "
           "cannot be cut into tiles (%s). Its original art is drawn.", name, e->tw, e->th, maxt, why);
    return NULL;
}

/* A picture installed as tile files (cut at patch time): its grid, or NULL (and the reason logged) when the files do
   not make the whole picture or a tile is bigger than the card's largest texture. */
static hd_art_tiles *hd_art_file_tiles(const hd_art_entry *e, const char *name) {
    hd_art_tiles *t = (hd_art_tiles *)calloc(1, sizeof *t);
    int i;
    const char *why = NULL;
    if (t == NULL) {
        why = "out of memory";
    } else if (!hd_index_tile_grid(e, t->cx, t->cy, &t->nx, &t->ny, t->file, HD_TILES_MAX)) {
        why = "its tile files do not make the whole picture";
    } else {
        for (i = 0; i < t->nx && why == NULL; ++i) {
            if ((unsigned int)(t->cx[i + 1] - t->cx[i]) > hd_max_tex) why = "a tile is bigger than the card takes";
        }
        for (i = 0; i < t->ny && why == NULL; ++i) {
            if ((unsigned int)(t->cy[i + 1] - t->cy[i]) > hd_max_tex) why = "a tile is bigger than the card takes";
        }
    }
    if (why == NULL) return t;
    free(t);
    hd_log("HD art for %s not used: %s (%d x %d, %d tile files; this graphics card's largest picture: %u). Its "
           "original art is drawn.", name, why, e->tw, e->th, e->ntiles, hd_max_tex);
    return NULL;
}

/* Each tile file into its own texture, one at a time (the whole picture is never decoded).  0 made; 1 a file missing,
   damaged or of the wrong size; 2 no graphics memory.  `bytes`: the textures' bytes. */
static int hd_art_load_tile_files(hd_art_tiles *t, unsigned int *bytes) {
    int n;
    for (n = 0; n < t->nx * t->ny; ++n) {
        const hd_tile_file *f = &hd_tile_files[t->file[n]];
        wchar_t wpath[MAX_PATH + 160];
        char path[MAX_PATH * 3];
        void *loaded, *argb = NULL;
        int w = f->x1 - f->x0, h = f->y1 - f->y0, result = 1;
        wsprintfW(wpath, L"%s\\", hd_art_dir);
        MultiByteToWideChar(CP_UTF8, 0, f->file, -1, wpath + lstrlenW(wpath), 160);
        if (WideCharToMultiByte(CP_UTF8, 0, wpath, -1, path, sizeof path, NULL, NULL) != 0 &&
            (loaded = hd_img.img_load(path)) != NULL) {
            argb = hd_img.convert_format(loaded, HD_PIXELFORMAT_ARGB8888, 0);
            hd_img.free_surface(loaded);
        }
        if (argb != NULL && HD_S_W(argb) == w && HD_S_H(argb) == h) {
            t->tex[n] = hd_art_make(w, h, D3DFMT_A8R8G8B8, (const unsigned char *)HD_S_PIXELS(argb), HD_S_PITCH(argb),
                                    h);
            result = t->tex[n] != NULL ? 0 : 2;
            if (result == 0) *bytes += (unsigned int)(w * h * 4);
        }
        if (argb != NULL) hd_img.free_surface(argb);
        if (result != 0) return result;
    }
    return 0;
}

/* The record's HD texture (a STATIC picture with packaged art): 1 made, 0 not (the original art is used). */
static int hd_art_upload(hd_surf *s) {
    int idx, n;
    unsigned int bytes = 0;
    hd_art_entry *e;
    char path[MAX_PATH * 3];
    wchar_t wpath[MAX_PATH + 160];
    void *loaded, *argb;
    IDirect3DTexture9 *t = NULL;
    hd_art_tiles *tiles = NULL;
    int read_ok = 0, tile_max = (int)(hd_max_tex < HD_TILE_CAP ? hd_max_tex : HD_TILE_CAP);
    if (hd_narts == 0 || s->name[0] == 0) return 0;
#if HD_DEBUG
    {   /* test build only: a smaller tile (VVFP_HD_TILE), so a by-eye check sees tiles on art that fits one texture */
        char v[16];
        DWORD got = GetEnvironmentVariableA("VVFP_HD_TILE", v, sizeof v);
        if (got > 0 && got < sizeof v && hd_art_int(v) >= 64 && hd_art_int(v) < tile_max) tile_max = hd_art_int(v);
    }
#endif
    if (s->art == 0) {
        idx = hd_art_find(s->name);
        s->art = idx < 0 ? -1 : idx + 1;
    }
    if (s->art < 0) return 0;
    e = &hd_arts[s->art - 1];
    if (e->state >= 0 && e->lw == s->w && e->lh == s->h && e->ntiles > 0) {
        /* installed as tile files (cut at patch time, too big to decode whole): each file its own texture */
        tiles = hd_art_file_tiles(e, s->name);
        if (tiles == NULL) e->state = -1;
    } else if (e->state >= 0 && e->lw == s->w && e->lh == s->h && (e->tw > tile_max || e->th > tile_max)) {
        /* bigger than a texture tile (the card's largest texture, at most HD_TILE_CAP): cut into tiles on its cells'
           edges; when it cannot be, that picture keeps its original art (logged once) */
        tiles = hd_art_plan_tiles(e, s->name, hd_scale, tile_max);
        if (tiles == NULL) e->state = -1;
    }
    if (e->state < 0 || e->lw != s->w || e->lh != s->h) {
        hd_art_tiles_free(tiles);
        s->art = -1;
        return 0;
    }
    if (e->state == 0) {
        unsigned int fnv = hd_art_file_fnv(s->name);
        e->state = fnv != 0 && fnv == e->fnv ? 1 : -1;
        if (e->state < 0) {
            HD_NOTE("HD art for %s not used: the game's file differs (%08X, the art's %08X)", s->name, fnv, e->fnv);
            hd_log("HD art for %s not used: the game's picture file is not the one the art was made from (another mod "
                   "changed it?). Its original art is drawn.", s->name);
            hd_art_tiles_free(tiles);
            s->art = -1;
            return 0;
        }
    }
    wsprintfW(wpath, L"%s\\", hd_art_dir);
    MultiByteToWideChar(CP_UTF8, 0, e->file, -1, wpath + lstrlenW(wpath), 160);
    n = lstrlenW(wpath);
    if (e->ntiles > 0) {   /* tile files, one decoded at a time */
        int result = hd_art_load_tile_files(tiles, &bytes);
        read_ok = result != 1;
        if (result == 0) {
            t = tiles->tex[0];
        } else {
            hd_art_tiles_free(tiles);
            tiles = NULL;
            bytes = 0;
        }
    } else if (n > 4 && lstrcmpiW(wpath + n - 4, L".dds") == 0) {   /* BC3 (DXT5), made by the packager */
        DWORD size = 0;
        unsigned char *dds = (unsigned char *)hd_art_read(wpath, &size);
        int bw = (e->tw + 3) / 4, bh = (e->th + 3) / 4;
        if (dds != NULL && size >= 128 + (DWORD)bw * (DWORD)bh * 16 && memcmp(dds, "DDS ", 4) == 0 &&
            *(const int *)(dds + 12) == e->th && *(const int *)(dds + 16) == e->tw && memcmp(dds + 84, "DXT5", 4) == 0) {
            read_ok = 1;
            t = hd_art_make(e->tw, e->th, D3DFMT_DXT5, dds + 128, bw * 16, bh);
            bytes = (unsigned int)(bw * bh * 16);
        }
        free(dds);
    } else if (WideCharToMultiByte(CP_UTF8, 0, wpath, -1, path, sizeof path, NULL, NULL) != 0 &&
               (loaded = hd_img.img_load(path)) != NULL) {
        argb = hd_img.convert_format(loaded, HD_PIXELFORMAT_ARGB8888, 0);
        hd_img.free_surface(loaded);
        if (argb != NULL && HD_S_W(argb) == e->tw && HD_S_H(argb) == e->th) {
            const unsigned char *px = (const unsigned char *)HD_S_PIXELS(argb);
            int pitch = HD_S_PITCH(argb);
            read_ok = 1;
            if (tiles == NULL) {
                t = hd_art_make(e->tw, e->th, D3DFMT_A8R8G8B8, px, pitch, e->th);
                bytes = (unsigned int)(e->tw * e->th * 4);
            } else {   /* each tile its own texture, counted in the budget by its own size */
                int ti, tj, ok = 1;
                for (tj = 0; tj < tiles->ny && ok; ++tj) {
                    for (ti = 0; ti < tiles->nx && ok; ++ti) {
                        int x0 = tiles->cx[ti], y0 = tiles->cy[tj];
                        int w = tiles->cx[ti + 1] - x0, h = tiles->cy[tj + 1] - y0;
                        IDirect3DTexture9 *tt = hd_art_make(w, h, D3DFMT_A8R8G8B8, px + (size_t)y0 * pitch + (size_t)x0 * 4,
                                                            pitch, h);
                        tiles->tex[tj * tiles->nx + ti] = tt;
                        if (tt == NULL) ok = 0;
                        else bytes += (unsigned int)(w * h * 4);
                    }
                }
                if (ok) {
                    t = tiles->tex[0];
                } else {
                    hd_art_tiles_free(tiles);
                    tiles = NULL;
                    bytes = 0;
                }
            }
        }
        if (argb != NULL) hd_img.free_surface(argb);
    }
    if (t == NULL) {
        hd_art_tiles_free(tiles);
        HD_NOTE("HD art %s could not be read or made", e->file);
        hd_log("HD art %s (%d x %d) could not be loaded (%s; %u MB of pictures in graphics memory). The original art is "
               "drawn for it this session.", e->ntiles > 0 ? s->name : e->file, e->tw, e->th, read_ok ? "no graphics memory for it" : "its file is missing or damaged",
               (unsigned int)(hd_reg.tex_bytes >> 20));
        e->state = -1;
        s->art = -1;
        return 0;
    }
    s->tex = t;
    s->tiles = tiles;
    s->tex_w = e->tw;
    s->tex_h = e->th;
    s->tex_k = hd_scale;
    if (tiles != NULL && !e->tiles_logged) {
        e->tiles_logged = 1;
        hd_log("HD art for %s (%dx%d) is drawn from %d x %d tiles (this graphics card's tile: %d).", s->name, e->tw,
               e->th, tiles->nx, tiles->ny, tile_max);
    }
    HD_NOTE("HD art %s: %dx%d", s->name, e->tw, e->th);
    hd_reg_has_tex(&hd_reg, s, bytes);
    HD_COUNT(uploads);
    return 1;
}

/* A draw from a picture with HD art: the source rectangle split by the art's cells (grid) or glyphs, each piece
   sampled from its own place in the texture (the gutters never read), drawn at its place in the destination.  A tiled
   picture: each piece from the tile holding its cell or glyph (the cuts never go through one), in that tile's texels;
   the sampler clamps at the tile's edges, and a cell's filtering reads only its own gutter there. */
static void hd_art_draw(const hd_cmd *c, const hd_surf *s, int k, IDirect3DPixelShader9 *ps) {
    static const float none[4] = {0, 0, 0, 0};
    const hd_art_entry *e = &hd_arts[s->art - 1];
    const hd_art_tiles *tl = (const hd_art_tiles *)s->tiles;
    int K = s->tex_k, g = e->gutter, n, i, cx0, cx1, cy0, cy1, cx, cy;
    int cur = -1, tx0 = 0, ty0 = 0, tw = s->tex_w, th = s->tex_h;
    float sx = (float)c->dst.w / (float)c->srect.w, sy = (float)c->dst.h / (float)c->srect.h;
    int filter = (K == k && c->dst.w == c->srect.w && c->dst.h == c->srect.h) ? D3DTEXF_POINT : D3DTEXF_LINEAR;
    if (tl == NULL) hd_set_source(ps, (IDirect3DTexture9 *)s->tex, s->tex_w, s->tex_h, filter);
#define HD_ART_PIECE(rx, ry, rw, rh, ox, oy)                                                                           \
    do {                                                                                                               \
        int ix0 = c->srect.x > (rx) ? c->srect.x : (rx), iy0 = c->srect.y > (ry) ? c->srect.y : (ry);                  \
        int ix1 = c->srect.x + c->srect.w < (rx) + (rw) ? c->srect.x + c->srect.w : (rx) + (rw);                      \
        int iy1 = c->srect.y + c->srect.h < (ry) + (rh) ? c->srect.y + c->srect.h : (ry) + (rh);                      \
        if (ix1 > ix0 && iy1 > iy0) {                                                                                  \
            if (tl != NULL) {                                                                                          \
                int ti = hd_tile_of(tl->cx, tl->nx, (ox)), tj = hd_tile_of(tl->cy, tl->ny, (oy));                      \
                if (tj * tl->nx + ti != cur) {                                                                         \
                    cur = tj * tl->nx + ti;                                                                            \
                    tx0 = tl->cx[ti];                                                                                  \
                    ty0 = tl->cy[tj];                                                                                  \
                    tw = tl->cx[ti + 1] - tx0;                                                                         \
                    th = tl->cy[tj + 1] - ty0;                                                                         \
                    hd_set_source(ps, tl->tex[cur], tw, th, filter);                                                   \
                }                                                                                                      \
            }                                                                                                          \
            {                                                                                                          \
            float u0 = (float)((ox) - tx0 + (ix0 - (rx)) * K) / (float)tw;                                             \
            float v0 = (float)((oy) - ty0 + (iy0 - (ry)) * K) / (float)th;                                             \
            float u1 = (float)((ox) - tx0 + (ix1 - (rx)) * K) / (float)tw;                                             \
            float v1 = (float)((oy) - ty0 + (iy1 - (ry)) * K) / (float)th;                                             \
            float dx0 = ((float)c->dst.x + (float)(ix0 - c->srect.x) * sx) * (float)k;                                 \
            float dy0 = ((float)c->dst.y + (float)(iy0 - c->srect.y) * sy) * (float)k;                                 \
            float dx1 = ((float)c->dst.x + (float)(ix1 - c->srect.x) * sx) * (float)k;                                 \
            float dy1 = ((float)c->dst.y + (float)(iy1 - c->srect.y) * sy) * (float)k;                                 \
            hd_quad(dx0, dy0, dx1, dy1, u0, v0, u1, v1, c->mod, c->tint, none, none);                                  \
            }                                                                                                          \
        }                                                                                                              \
    } while (0)
    if (e->kind == 1) {   /* grid */
        cx0 = c->srect.x / e->cw;
        cy0 = c->srect.y / e->ch;
        cx1 = (c->srect.x + c->srect.w - 1) / e->cw;
        cy1 = (c->srect.y + c->srect.h - 1) / e->ch;
        if (cx1 >= e->cols) cx1 = e->cols - 1;
        if (cy1 >= e->rows) cy1 = e->rows - 1;
        for (cy = cy0; cy <= cy1; ++cy) {
            for (cx = cx0; cx <= cx1; ++cx) {
                HD_ART_PIECE(cx * e->cw, cy * e->ch, e->cw, e->ch, cx * (e->cw * K + 2 * g) + g,
                             cy * (e->ch * K + 2 * g) + g);
            }
        }
    } else if (e->kind == 2) {   /* glyphs */
        n = e->nglyphs;
        for (i = 0; i < n; ++i) {
            const hd_glyph *gl = &hd_glyphs[e->first_glyph + i];
            HD_ART_PIECE(gl->lx0, gl->ly0, gl->lx1 - gl->lx0, gl->ly1 - gl->ly0, gl->tx, gl->ty);
        }
    } else {               /* whole */
        HD_ART_PIECE(0, 0, e->lw, e->lh, 0, 0);
    }
#undef HD_ART_PIECE
}
