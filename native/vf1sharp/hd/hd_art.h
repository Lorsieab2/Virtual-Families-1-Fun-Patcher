/* hd_art.h -- the packaged HD art (the owner's HD renderer spec, Phase 4; "PACKAGE and cache 4x art"): pictures made
   once, offline, by the HD art pipeline (waifu2x swin_unet, 2x and 4x), shipped by the patcher in
   "Virtual Villagers Fun Patcher Files\HD Art\<k>x\" with an index.txt, and loaded ONCE per picture (decoded in the
   background from when the game loads or first draws it; see "loading in the background") into a GPU texture.  Nothing
   is resized or processed in the game: each draw only samples the texture.

   index.txt (written at patch time by src/package_hd_art.py from the art's listing.json), one line a picture, tab-separated:
     P  name  file  kind  logical_w  logical_h  texture_w  texture_h  cell_w  cell_h  cols  rows  gutter  fnv
   kind 0 whole (texel = logical * k), 1 grid (cells of cell_w x cell_h, each stored with `gutter` extruded texels
   around it: cell (c, r) starts at texel (c * (cell_w * k + 2 * gutter) + gutter, r * (...) + gutter)), 2 glyphs
   (the lines after it: G  x0  y0  x1  y1  tx  ty, each glyph's logical box and its texel origin).  name: the
   picture's file name, lower case; fnv: FNV-1a 32 of the game's own picture file, so a picture a mod changed (another
   file with that name) keeps its own 1x art.

   The PNGs are decoded to ARGB8888 with Windows' WIC on the loading thread (hd_art_decode); the biggest pictures come
   as BC3 (DXT5) .dds files the packager made, copied to the GPU as they are. */

#include <wincodec.h>   /* WIC: the PNG decoder of the loading thread */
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

/* A decoded art picture: ARGB8888 (B, G, R, A in memory), straight alpha.  Freed with free(). */
typedef struct {
    int w, h, pitch;
    unsigned char *px;
} hd_pixels;

/* The PNGs are decoded with Windows' own WIC, not the game's SDL2: the decode runs on the loading thread (hd_jobs_main),
   and the games' SDL 2.0.3 is not safe to call beside the game's own thread (its pixel formats are shared without a
   lock).  WIC returns the PNG's pixels as stored (no gamma or color management), as SDL2_image's libpng does. */
static const GUID HD_CLSID_WIC_FACTORY = {0xcacaf262, 0x9370, 0x4615, {0xa1, 0x3b, 0x9f, 0x55, 0x39, 0xda, 0x4c, 0x0a}};
static const GUID HD_IID_WIC_FACTORY = {0xec5ec8a9, 0xc395, 0x4314, {0x9c, 0x77, 0x54, 0xd7, 0xa9, 0x35, 0xff, 0x70}};
static const GUID HD_WIC_BGRA = {0x6fddc324, 0x4e03, 0x4bfe, {0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, 0x0f}};
static IWICImagingFactory *hd_wic;   /* the decoding thread's (only one thread decodes) */

static IWICImagingFactory *hd_wic_factory(void) {
    static int tried;
    if (hd_wic == NULL && !tried) {
        HMODULE ole = LoadLibraryExW(L"ole32.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
        HRESULT(WINAPI * init)(LPVOID, DWORD) =
            ole != NULL ? (HRESULT(WINAPI *)(LPVOID, DWORD))GetProcAddress(ole, "CoInitializeEx") : NULL;
        HRESULT(WINAPI * create)(REFCLSID, LPUNKNOWN, DWORD, REFIID, LPVOID *) =
            ole != NULL ? (HRESULT(WINAPI *)(REFCLSID, LPUNKNOWN, DWORD, REFIID, LPVOID *))GetProcAddress(
                              ole, "CoCreateInstance")
                        : NULL;
        tried = 1;
        if (init != NULL && create != NULL) {
            init(NULL, COINIT_MULTITHREADED);   /* already set up on this thread: its own apartment serves */
            if (FAILED(create(&HD_CLSID_WIC_FACTORY, NULL, CLSCTX_INPROC_SERVER, &HD_IID_WIC_FACTORY, (LPVOID *)&hd_wic))) {
                hd_wic = NULL;
            }
        }
    }
    return hd_wic;
}

/* The whole of a small file into memory (NUL-terminated).  NULL: none; *no_memory (when asked for) is then 1 when the
   file is there but there was no memory for it. */
static char *hd_art_read(const wchar_t *path, DWORD *size, volatile LONG *no_memory) {
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    DWORD n, got = 0;
    char *data;
    if (f == INVALID_HANDLE_VALUE) return NULL;
    n = GetFileSize(f, NULL);
    if (n == INVALID_FILE_SIZE || n > (64u << 20)) {
        CloseHandle(f);
        return NULL;
    }
    if ((data = (char *)malloc((size_t)n + 1)) == NULL) {
        if (no_memory != NULL) InterlockedExchange(no_memory, 1);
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
    if ((data = hd_art_read(index, &size, NULL)) == NULL) return 0;
    hd_index_parse(data, size);
    free(data);
    return hd_narts > 0;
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
    for (i = 0; i < hd_narts; ++i) {   /* strcmp, not lstrcmpA: a locale compare is ~1 us, times thousands of entries */
        if (strcmp(hd_arts[i].name, low) == 0) return i;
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
        if ((data = hd_art_read(path, &size, NULL)) != NULL) {
            unsigned int h = 2166136261u;
            DWORD i;
            for (i = 0; i < size; ++i) h = (h ^ (unsigned char)data[i]) * 16777619u;
            free(data);
            return h;
        }
    }
    return 0;
}

/* An empty static GPU texture for the art; when the graphics card has no room for it, once more after every picture
   not drawn this frame is released (they load again at their next draw).  NULL: not made. */
static IDirect3DTexture9 *hd_art_create(int w, int h, D3DFORMAT format) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    IDirect3DTexture9 *t = NULL;
    HD_PERF_MARK(t0);
    if (FAILED(IDirect3DDevice9_CreateTexture(dev, w, h, 1, 0, format, D3DPOOL_DEFAULT, &t, NULL))) {
        unsigned int before = (unsigned int)(hd_reg.tex_bytes >> 20);
        int released;
        HD_PERF_MARK(e0);
        released = hd_reg_evict(&hd_reg, 0);
        HD_PERF_ADD(evict_ticks, e0);
        t = NULL;
        if (released > 0) {
            hd_log("No graphics memory for a %d x %d picture at %u MB: %d pictures not drawn this frame were released "
                   "to make room.", w, h, before, released);
            if (FAILED(IDirect3DDevice9_CreateTexture(dev, w, h, 1, 0, format, D3DPOOL_DEFAULT, &t, NULL))) t = NULL;
        }
    }
    HD_PERF_ADD(create_ticks, t0);
    return t;
}

/* Rows [y, y + n) of the art into its GPU texture, through a SYSTEMMEM staging surface of just those rows that is
   released at once, so no CPU copy of the art stays in the game's 32-bit address space (the GPU keeps the only one).
   DXT5: y and n are multiples of 4 (n reaching the bottom may not be), src holds 4x4 block rows.  Its staging surface
   is a SYSTEMMEM texture's: Intel's driver (32.0.101.6629) refuses a DXT5 plain surface at every size
   (D3DERR_INVALIDCALL), so no BC3 picture loaded there and the original art was drawn.  0: failed. */
static int hd_art_fill(IDirect3DTexture9 *t, int w, D3DFORMAT format, const unsigned char *src, int src_pitch, int y,
                       int n) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    IDirect3DSurface9 *staging = NULL, *dst = NULL;
    IDirect3DTexture9 *holder = NULL;
    D3DLOCKED_RECT locked;
    POINT at;
    int i, ok = 0, dxt = format == D3DFMT_DXT5;
    int rows = dxt ? (n + 3) / 4 : n, first = dxt ? y / 4 : y, row_bytes = dxt ? (w + 3) / 4 * 16 : w * 4;
    HD_PERF_MARK(t0);
    if (dxt) {
        if (FAILED(IDirect3DDevice9_CreateTexture(dev, w, rows * 4, 1, 0, format, D3DPOOL_SYSTEMMEM, &holder, NULL))) {
            return 0;
        }
        if (FAILED(IDirect3DTexture9_GetSurfaceLevel(holder, 0, &staging))) staging = NULL;
        IDirect3DTexture9_Release(holder);                              /* its surface keeps it */
        if (staging == NULL) return 0;
    } else if (FAILED(IDirect3DDevice9_CreateOffscreenPlainSurface(dev, w, n, format, D3DPOOL_SYSTEMMEM, &staging,
                                                                   NULL))) {
        return 0;
    }
    if (SUCCEEDED(IDirect3DSurface9_LockRect(staging, &locked, NULL, 0))) {
        for (i = 0; i < rows; ++i) {
            memcpy((unsigned char *)locked.pBits + (size_t)i * locked.Pitch, src + (size_t)(first + i) * src_pitch,
                   (size_t)row_bytes);
        }
        IDirect3DSurface9_UnlockRect(staging);
        at.x = 0;
        at.y = y;
        ok = SUCCEEDED(IDirect3DTexture9_GetSurfaceLevel(t, 0, &dst)) &&
             SUCCEEDED(IDirect3DDevice9_UpdateSurface(dev, staging, NULL, dst, &at));
        if (dst != NULL) IDirect3DSurface9_Release(dst);
    }
    IDirect3DSurface9_Release(staging);
    HD_PERF_ADD(copy_ticks, t0);
    return ok;
}

/* One frame's part of making a GPU texture of the art: the texture made (empty) when the frame has room, then its rows
   copied in bands of at most HD_UPLOAD_BAND_BYTES while the frame has room: HD_UPLOAD_FRAME_BYTES, and
   HD_UPLOAD_FRAME_MS of copying (the same bytes took 25-52 ms on one iGPU as the GPU's load varied), so a big picture
   or tile takes a few frames.  The first band of a frame always goes, at least one row, so every load moves on.
   *row: rows copied so far.  1: the texture is whole; 0: not yet (the next frames go on); -1: no graphics memory or
   the copy failed. */
static unsigned int hd_art_frame_bytes;   /* copied to the GPU this frame */
static LONGLONG hd_art_frame_ticks;       /* the time those copies took (QueryPerformanceCounter ticks) */
#define HD_UPLOAD_FRAME_BYTES (8u << 20)
#define HD_UPLOAD_BAND_BYTES (2u << 20)
#define HD_UPLOAD_FRAME_MS 16
static int hd_art_frame_full(void) {
    static LARGE_INTEGER freq;
    if (freq.QuadPart == 0) QueryPerformanceFrequency(&freq);
    return hd_art_frame_bytes >= HD_UPLOAD_FRAME_BYTES ||
           hd_art_frame_ticks * 1000 >= (LONGLONG)HD_UPLOAD_FRAME_MS * freq.QuadPart;
}
static int hd_art_step(IDirect3DTexture9 **t, int *row, int w, int h, D3DFORMAT format, const unsigned char *src,
                       int src_pitch) {
    int unit = format == D3DFMT_DXT5 ? 4 : 1;                           /* rows copied together */
    unsigned int unit_bytes = format == D3DFMT_DXT5 ? (unsigned int)((w + 3) / 4 * 16) : (unsigned int)(w * 4);
    if (*t == NULL) {
        LARGE_INTEGER c0, c1;
        if ((hd_art_frame_bytes > 0 || hd_art_frame_ticks > 0) && hd_art_frame_full()) return 0;   /* made next frame */
        QueryPerformanceCounter(&c0);
        *t = hd_art_create(w, h, format);
        QueryPerformanceCounter(&c1);
        hd_art_frame_ticks += c1.QuadPart - c0.QuadPart;   /* a texture made counts toward the frame's time too */
        if (*t == NULL) return -1;
        *row = 0;
    }
    while (*row < h) {
        unsigned int room = hd_art_frame_bytes < HD_UPLOAD_FRAME_BYTES ? HD_UPLOAD_FRAME_BYTES - hd_art_frame_bytes : 0;
        int n;
        LARGE_INTEGER t0, t1;
        if (room > HD_UPLOAD_BAND_BYTES) room = HD_UPLOAD_BAND_BYTES;
        n = (int)(room / unit_bytes) * unit;
        if ((hd_art_frame_bytes > 0 || hd_art_frame_ticks > 0) && hd_art_frame_full()) return 0;   /* next frames */
        if (n <= 0) n = unit;
        if (n > h - *row) n = h - *row;
        QueryPerformanceCounter(&t0);
        if (!hd_art_fill(*t, w, format, src, src_pitch, *row, n)) return -1;
        QueryPerformanceCounter(&t1);
        hd_art_frame_ticks += t1.QuadPart - t0.QuadPart;
        hd_art_frame_bytes += (unsigned int)((n + unit - 1) / unit) * unit_bytes;
        *row += n;
    }
    return 1;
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
            if (n < 0) {
                why = "out of memory";
                break;
            }
            n = hd_tile_cuts(axis ? e->th : e->tw, maxt, lo, hi, n, axis ? t->cy : t->cx, HD_TILES_MAX);
            free(lo);
            free(hi);
            if (n == 0) break;
            if (axis) t->ny = n;
            else t->nx = n;
        }
        if (t->nx > 0 && t->ny > 0) return t;
        free(t);
        if (why == NULL) why = "one of its cells or glyphs is bigger than a tile, or it needs too many tiles";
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

/* ---- loading in the background (the HD Remaster performance standards: no frame waits on a load) --------------------

   A picture's HD art is read and decoded by one worker thread of its own: a PNG through Windows' WIC into
   ARGB8888, a BC3 .dds file as its bytes, and the game's own picture file's FNV-1a when the art was not checked against
   it yet.  The frame that first draws the picture draws the game's own picture (smoothed) while that runs; once
   decoded, the draws copy it to the GPU, at most HD_UPLOAD_FRAME_BYTES a frame (hd_art_step: a big picture or tile in
   bands of rows over a few frames), and draw the HD art from then on.  Each decoded copy is
   freed as soon as it is on the GPU.  A picture installed as tile files is decoded a tile at a time, at most
   HD_TILES_AHEAD tiles ahead of the copy (the worker sets it aside and the next draw picks it up again), so a big sheet
   is never decoded whole in the game's 32-bit address space.

   The game loading a picture (a scene's pictures, as it enters the scene) starts its decode at once, at the back of
   the queue (a draw's goes first), while the decoded pictures waiting stay under HD_PREFETCH_HELD_BYTES and, with the
   textures, under the budget.  No load starts while the process's free address space would drop under
   hd_address_reserve_mb with it: the picture keeps the game's own art until there is room.  The budget's LRU
   (hd_reg_evict) releases the textures not drawn lately; a released picture loads again the same way. */

#define HD_PREFETCH_HELD_BYTES (256ull << 20)
#define HD_ADDRESS_RESERVE_MB 512u
/* A game allowed 4 GB (the patcher marks it so) keeps 1 GB free of new loads: more than the game itself uses in all
   (New Believers, 249 villagers, all Skin Tones: 930 MB), so the HD art can never take what the game still needs. */
#define HD_ADDRESS_RESERVE_4GB_MB 1024u
#define HD_ADDRESS_4GB_MB 3072u              /* more address space than this in all: allowed 4 GB */
#define HD_TILES_AHEAD 2

typedef struct {
    int entry;                  /* hd_arts index */
    char name[HD_NAME_CAP];     /* the game's picture as it loaded it */
    int check;                  /* the game's file's FNV-1a is read too (the entry was not checked yet) */
    unsigned int fnv;
    unsigned long long held;    /* the decoded bytes it may hold at once (counted when started) */
    int drawn;                  /* a draw asked for it (else a prefetch) */
    int cancel;                 /* its picture was freed before the art was used, or it is finished: freed once the
                                   worker is not on it (hd_jobs_sweep) */
    int planned;                /* the checks and the tile plan are done (main thread) */
    volatile LONG done;         /* the worker is not on it (finished, or set aside HD_TILES_AHEAD tiles ahead) */
    volatile LONG decoded;      /* pieces decoded */
    volatile LONG used;         /* pieces on the GPU (their decoded copies freed) */
    volatile LONG failed;       /* a tile file could not be read (missing, damaged, or no memory for it) */
    volatile LONG no_memory;    /* a file could not be read for want of memory, not because it is missing or damaged */
    int finished;               /* its textures went to a picture (freed once the worker is not on it) */
    int npieces;
    hd_pixels **piece;          /* decoded pictures: the whole picture, or each tile file in the grid's order */
    unsigned char *dds;         /* BC3: the whole file */
    DWORD dds_size;
    hd_art_tiles *tiles;        /* the grid (tile files: planned when started) and the GPU tiles made so far */
    int next;                   /* the next tile to make */
    IDirect3DTexture9 *gpu;     /* a whole picture's texture while its rows are copied (hd_art_step) */
    int row;                    /* rows copied so far into the texture being filled (gpu, or the next tile's) */
    unsigned int bytes;         /* the textures' bytes made so far */
    int read_ok;                /* the files were read and are of the right size (else missing, damaged or no_memory) */
} hd_job;

static CRITICAL_SECTION hd_jobs_cs;
static HANDLE hd_jobs_event, hd_jobs_thread;
static hd_job **hd_jobs_queue;         /* waiting for the worker, the next first (guarded by hd_jobs_cs) */
static int hd_jobs_queued;
static hd_job **hd_jobs_all;           /* every job not freed yet (main thread) */
static int hd_jobs_count;
static unsigned long long hd_jobs_held; /* their decoded bytes (main thread) */
static volatile LONG hd_jobs_quit;

static int hd_art_is_dds(const hd_art_entry *e) {
    int n = lstrlenA(e->file);
    return n > 4 && lstrcmpiA(e->file + n - 4, ".dds") == 0;
}

/* The art folder's file (UTF-8 name) as a wide path. */
static void hd_art_path(const char *file, wchar_t *wpath) {
    wsprintfW(wpath, L"%s\\", hd_art_dir);
    MultiByteToWideChar(CP_UTF8, 0, file, -1, wpath + lstrlenW(wpath), 160);
}

/* An art PNG decoded to ARGB8888 (WIC; free it with free()).  NULL: missing or damaged. */
static hd_pixels *hd_art_decode(const char *file, volatile LONG *no_memory) {
    wchar_t wpath[MAX_PATH + 160];
    IWICImagingFactory *f = hd_wic_factory();
    IWICBitmapDecoder *dec = NULL;
    IWICBitmapFrameDecode *frame = NULL;
    IWICFormatConverter *conv = NULL;
    UINT w = 0, h = 0;
    hd_pixels *p = NULL;
    HRESULT hr;
    if (f == NULL) return NULL;
    hd_art_path(file, wpath);
    hr = IWICImagingFactory_CreateDecoderFromFilename(f, wpath, NULL, GENERIC_READ, WICDecodeMetadataCacheOnDemand, &dec);
    if (SUCCEEDED(hr)) hr = IWICBitmapDecoder_GetFrame(dec, 0, &frame);
    if (SUCCEEDED(hr)) hr = IWICImagingFactory_CreateFormatConverter(f, &conv);
    if (SUCCEEDED(hr)) {
        hr = IWICFormatConverter_Initialize(conv, (IWICBitmapSource *)frame, &HD_WIC_BGRA, WICBitmapDitherTypeNone, NULL,
                                            0.0, WICBitmapPaletteTypeCustom);
    }
    if (SUCCEEDED(hr)) hr = IWICFormatConverter_GetSize(conv, &w, &h);
    if (SUCCEEDED(hr) && w > 0 && h > 0 && w <= 65536 && h <= 65536 && (unsigned long long)w * h * 4 < (1ull << 31)) {
        p = (hd_pixels *)malloc(sizeof *p + (size_t)w * h * 4);
        if (p == NULL) {
            hr = E_OUTOFMEMORY;
        } else {
            p->w = (int)w;
            p->h = (int)h;
            p->pitch = (int)w * 4;
            p->px = (unsigned char *)(p + 1);
            hr = IWICFormatConverter_CopyPixels(conv, NULL, (UINT)p->pitch, (UINT)((size_t)w * h * 4), p->px);
            if (FAILED(hr)) {
                free(p);
                p = NULL;
            }
        }
    }
    if (hr == E_OUTOFMEMORY || hr == HRESULT_FROM_WIN32(ERROR_NOT_ENOUGH_MEMORY)) InterlockedExchange(no_memory, 1);
    if (conv != NULL) IWICFormatConverter_Release(conv);
    if (frame != NULL) IWICBitmapFrameDecode_Release(frame);
    if (dec != NULL) IWICBitmapDecoder_Release(dec);
    return p;
}

/* The worker's part of a job: read and decode (the entry's fields and the tile grid it reads do not change while it
   runs).  Tile files: from the next undecoded one, while it is fewer than HD_TILES_AHEAD ahead of the copy. */
static void hd_job_run(hd_job *j) {
    const hd_art_entry *e = &hd_arts[j->entry];
    if (j->check && j->fnv == 0) {
        j->fnv = hd_art_file_fnv(j->name);
        if (j->fnv == 0) j->fnv = 1;                     /* not found: never the art's */
    }
    if (j->check && j->fnv != e->fnv) return;            /* not used: nothing to decode */
    if (e->ntiles > 0) {
        while (j->decoded < j->npieces && !j->cancel && j->decoded - j->used < HD_TILES_AHEAD) {
            hd_pixels *argb = hd_art_decode(hd_tile_files[j->tiles->file[j->decoded]].file, &j->no_memory);
            if (argb == NULL) {                          /* not read: the art is not used */
                InterlockedExchange(&j->failed, 1);
                break;
            }
            j->piece[j->decoded] = argb;
            InterlockedIncrement(&j->decoded);
        }
    } else if (hd_art_is_dds(e)) {
        wchar_t wpath[MAX_PATH + 160];
        hd_art_path(e->file, wpath);
        j->dds = (unsigned char *)hd_art_read(wpath, &j->dds_size, &j->no_memory);
        InterlockedExchange(&j->decoded, 1);
    } else {
        j->piece[0] = hd_art_decode(e->file, &j->no_memory);
        InterlockedExchange(&j->decoded, 1);
    }
}

static DWORD WINAPI hd_jobs_main(LPVOID unused) {
    (void)unused;
    for (;;) {
        hd_job *j = NULL;
        if (hd_jobs_quit) return 0;
        EnterCriticalSection(&hd_jobs_cs);
        if (hd_jobs_queued > 0) {
            j = hd_jobs_queue[0];
            --hd_jobs_queued;
            memmove(hd_jobs_queue, hd_jobs_queue + 1, (size_t)hd_jobs_queued * sizeof *hd_jobs_queue);
        }
        LeaveCriticalSection(&hd_jobs_cs);
        if (j == NULL) {
            WaitForSingleObject(hd_jobs_event, INFINITE);
            continue;
        }
        __try {
            hd_job_run(j);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            /* a damaged file: the pieces decoded so far; the rest stay NULL and the art is not used */
        }
        InterlockedExchange(&j->done, 1);
    }
}

/* The worker and its queue, once the index is read.  0: no worker (each load then runs in the frame that asks). */
static int hd_jobs_start(void) {
    hd_jobs_queue = (hd_job **)calloc((size_t)hd_narts, sizeof *hd_jobs_queue);
    hd_jobs_all = (hd_job **)calloc((size_t)hd_narts, sizeof *hd_jobs_all);
    if (hd_jobs_queue == NULL || hd_jobs_all == NULL) return 0;
    InitializeCriticalSection(&hd_jobs_cs);
    hd_jobs_event = CreateEventW(NULL, FALSE, FALSE, NULL);
    if (hd_jobs_event != NULL) hd_jobs_thread = CreateThread(NULL, 0, hd_jobs_main, NULL, 0, NULL);
    if (hd_jobs_thread != NULL) SetThreadPriority(hd_jobs_thread, THREAD_PRIORITY_BELOW_NORMAL);
    return hd_jobs_thread != NULL;
}

/* HD stopped: the worker ends after the job it is on (the jobs' memory is the process's until it exits). */
static void hd_jobs_stop(void) {
    if (hd_jobs_thread == NULL) return;
    InterlockedExchange(&hd_jobs_quit, 1);
    SetEvent(hd_jobs_event);
}

/* The job to the worker (a draw's first, a prefetch last); with no worker, run now. */
static void hd_job_queue(hd_job *j, int first) {
    InterlockedExchange(&j->done, 0);
    if (hd_jobs_thread == NULL) {
        hd_job_run(j);
        j->done = 1;
        return;
    }
    EnterCriticalSection(&hd_jobs_cs);
    if (first) {
        memmove(hd_jobs_queue + 1, hd_jobs_queue, (size_t)hd_jobs_queued * sizeof *hd_jobs_queue);
        hd_jobs_queue[0] = j;
    } else {
        hd_jobs_queue[hd_jobs_queued] = j;
    }
    ++hd_jobs_queued;
    LeaveCriticalSection(&hd_jobs_cs);
    SetEvent(hd_jobs_event);
}

/* The job's memory freed and the entry free for a new load.  Only while the worker is not on it (done). */
static void hd_job_free(hd_art_entry *e) {
    hd_job *j = (hd_job *)e->job;
    int i;
    if (j == NULL) return;
    for (i = 0; i < j->npieces; ++i) {
        free(j->piece[i]);
    }
    free(j->dds);
    if (j->gpu != NULL) IDirect3DTexture9_Release(j->gpu);
    hd_art_tiles_free(j->tiles);
    for (i = 0; i < hd_jobs_count; ++i) {
        if (hd_jobs_all[i] == j) {
            hd_jobs_all[i] = hd_jobs_all[--hd_jobs_count];
            break;
        }
    }
    hd_jobs_held -= j->held;
    e->job = NULL;
    free(j);
}

/* Done with a job: freed now when the worker is not on it, else once it is (hd_jobs_sweep). */
static void hd_job_end(hd_art_entry *e) {
    hd_job *j = (hd_job *)e->job;
    if (j == NULL) return;
    j->cancel = 1;
    if (j->done) hd_job_free(e);
}

/* The process's free address space, in MB (a 32-bit process has 2-4 GB in all). */
static unsigned int hd_free_address_mb(void) {
    MEMORYSTATUSEX m;
    m.dwLength = sizeof m;
    return GlobalMemoryStatusEx(&m) ? (unsigned int)(m.ullAvailVirtual >> 20) : 0;
}

/* The free address space no new load may take, in MB. */
static unsigned int hd_address_reserve_mb(void) {
    static unsigned int reserve;
    if (reserve == 0) {
        MEMORYSTATUSEX m;
        m.dwLength = sizeof m;
        reserve = GlobalMemoryStatusEx(&m) && (m.ullTotalVirtual >> 20) > HD_ADDRESS_4GB_MB ? HD_ADDRESS_RESERVE_4GB_MB
                                                                                          : HD_ADDRESS_RESERVE_MB;
    }
    return reserve;
}

/* hd_free_address_mb read once a frame (it asks the system for its memory counters, ~1 ms: a scene's first frame
   starts or retries hundreds of loads), less what the loads not finished yet will hold: HD_LOAD_COPIES times their
   decoded bytes (the decoded picture, and its texture while that is filled).  A load waiting in the queue holds nothing
   the system can count yet, so without this every frame started more: New Believers got down to 79 MB free at its start
   (2026-12-30).  A load already decoded is counted twice, which only makes the next one wait. */
#define HD_LOAD_COPIES 2u
static unsigned long long hd_free_address_now;
static unsigned int hd_free_address_frame = 0xFFFFFFFFu;
static unsigned long long hd_free_address_bytes(void) {
    if (hd_free_address_frame != hd_reg.frame) {
        hd_free_address_frame = hd_reg.frame;
        hd_free_address_now = (unsigned long long)hd_free_address_mb() << 20;
        hd_free_address_now = hd_free_address_now > hd_jobs_held * HD_LOAD_COPIES
                                  ? hd_free_address_now - hd_jobs_held * HD_LOAD_COPIES : 0;
    }
    return hd_free_address_now;
}

/* Starts the entry's load (a draw's first in the queue, a prefetch last), when there is room for it. */
static void hd_job_start(int idx, const char *name, int drawn) {
    hd_art_entry *e = &hd_arts[idx];
    int n = e->ntiles > 0 ? e->ntiles : 1;
    unsigned long long held = (unsigned long long)e->tw * (unsigned long long)e->th * (hd_art_is_dds(e) ? 1 : 4);
    hd_art_tiles *tiles = NULL;
    hd_job *j;
    if (e->job != NULL || hd_jobs_all == NULL || hd_jobs_count >= hd_narts) return;
    if (e->ntiles > 0) held = held / (unsigned long long)n * HD_TILES_AHEAD;   /* a few tiles at a time */
    if (hd_free_address_bytes() < held * HD_LOAD_COPIES + ((unsigned long long)hd_address_reserve_mb() << 20)) {
        return;   /* no room in the address space now: the game's own art */
    }
    if (!drawn && (hd_jobs_held + held > HD_PREFETCH_HELD_BYTES ||
                   hd_reg.tex_bytes + hd_jobs_held + held > ((unsigned long long)hd_budget_mb << 20))) {
        return;   /* a prefetch only while it fits; the draw loads it */
    }
    if (e->ntiles > 0) {   /* installed as tile files (cut at patch time, too big to decode whole): the grid first */
        tiles = hd_art_file_tiles(e, name);
        if (tiles == NULL) {
            e->state = -1;
            return;
        }
    }
    j = (hd_job *)calloc(1, sizeof *j + (size_t)n * sizeof(void *));
    if (j == NULL) {
        hd_art_tiles_free(tiles);
        return;
    }
    j->piece = (hd_pixels **)(j + 1);
    j->npieces = n;
    j->entry = idx;
    j->tiles = tiles;
    lstrcpynA(j->name, name, HD_NAME_CAP);
    j->check = e->state == 0;
    j->held = held;
    j->drawn = drawn;
    e->job = j;
    hd_jobs_all[hd_jobs_count++] = j;
    hd_jobs_held += held;
    hd_free_address_now -= held * HD_LOAD_COPIES;   /* it is at least that: checked above */
    hd_job_queue(j, drawn);
}

/* A job a draw now waits for: to the front of the queue if the worker has not taken it yet; set aside (tile files
   HD_TILES_AHEAD ahead of the copy) with tiles still to decode and room for them: queued again, first. */
static void hd_job_wanted(hd_job *j) {
    int i;
    j->drawn = 1;
    if (j->done) {
        if (hd_arts[j->entry].ntiles > 0 && !j->failed && !j->cancel && j->decoded < j->npieces &&
            j->decoded - j->used < HD_TILES_AHEAD && !(j->check && j->fnv != hd_arts[j->entry].fnv)) {
            hd_job_queue(j, 1);
        }
        return;
    }
    if (hd_jobs_thread == NULL) return;
    EnterCriticalSection(&hd_jobs_cs);
    for (i = 0; i < hd_jobs_queued; ++i) {
        if (hd_jobs_queue[i] == j) {
            memmove(hd_jobs_queue + 1, hd_jobs_queue, (size_t)i * sizeof *hd_jobs_queue);
            hd_jobs_queue[0] = j;
            break;
        }
    }
    LeaveCriticalSection(&hd_jobs_cs);
}

/* The game loaded a picture (its scene's): its HD art starts decoding now, if it fits (hd_job_start). */
static void hd_art_prefetch(hd_surf *s) {
    int idx;
    if (hd_scale < 2 || hd_narts == 0 || s->name[0] == 0 || s->kind != HD_KIND_STATIC) return;
    if (s->art == 0) {
        idx = hd_art_find(s->name);
        s->art = idx < 0 ? -1 : idx + 1;
    }
    if (s->art < 0) return;
    if (hd_arts[s->art - 1].state < 0 || hd_arts[s->art - 1].lw != s->w || hd_arts[s->art - 1].lh != s->h) return;
    hd_job_start(s->art - 1, s->name, 0);
}

/* The game freed a picture: a load it started that nothing finished is dropped (hd_jobs_sweep). */
static void hd_art_forget(const hd_surf *s) {
    if (s->art > 0 && hd_arts[s->art - 1].job != NULL) ((hd_job *)hd_arts[s->art - 1].job)->cancel = 1;
}

/* A texture the frame being drawn may still read (the game's own picture a load just replaced), released
   HD_RETIRE_FRAMES frames later: releasing it at once can wait on the GPU (13-132 ms in the 2026-12-13 runs). */
#define HD_RETIRE_MAX 256
#define HD_RETIRE_FRAMES 3
static IDirect3DTexture9 *hd_retired[HD_RETIRE_MAX];
static unsigned int hd_retired_frame[HD_RETIRE_MAX];
static int hd_retired_count;

static void hd_art_retire(IDirect3DTexture9 *t) {
    if (hd_retired_count == HD_RETIRE_MAX) {   /* full: the oldest goes now */
        IDirect3DTexture9_Release(hd_retired[0]);
        memmove(hd_retired, hd_retired + 1, (HD_RETIRE_MAX - 1) * sizeof *hd_retired);
        memmove(hd_retired_frame, hd_retired_frame + 1, (HD_RETIRE_MAX - 1) * sizeof *hd_retired_frame);
        --hd_retired_count;
    }
    hd_retired[hd_retired_count] = t;
    hd_retired_frame[hd_retired_count++] = hd_reg.frame;
}

/* The retired textures old enough (all of them when HD stops: all = 1). */
static void hd_art_retire_sweep(int all) {
    int i = 0, n;
    while (i < hd_retired_count && (all || hd_reg.frame - hd_retired_frame[i] >= HD_RETIRE_FRAMES)) {
        IDirect3DTexture9_Release(hd_retired[i]);
        ++i;
    }
    n = hd_retired_count - i;
    memmove(hd_retired, hd_retired + i, (size_t)n * sizeof *hd_retired);
    memmove(hd_retired_frame, hd_retired_frame + i, (size_t)n * sizeof *hd_retired_frame);
    hd_retired_count = n;
}

/* After each frame: the next frame's copy starts empty, the retired textures old enough go, and the dropped loads the
   worker is not on are freed. */
static void hd_jobs_sweep(void) {
    int i;
    hd_art_frame_bytes = 0;
    hd_art_frame_ticks = 0;
    hd_art_retire_sweep(0);
    for (i = hd_jobs_count - 1; i >= 0; --i) {
        hd_job *j = hd_jobs_all[i];
        if (j->cancel && j->done) hd_job_free(&hd_arts[j->entry]);
    }
}

/* The next tiles of a job into their textures, while they are decoded and the frame has room.  0 made all; 1 not all
   yet; 2 a file missing, damaged or of the wrong size; 3 no graphics memory. */
static int hd_job_make_tiles(hd_job *j, const hd_art_entry *e) {
    hd_art_tiles *t = j->tiles;
    const unsigned char *px = NULL;
    int pitch = 0;
    if (e->ntiles == 0) {   /* one picture cut into tiles here */
        hd_pixels *argb = j->piece[0];
        if (argb == NULL || argb->w != e->tw || argb->h != e->th) return 2;
        px = argb->px;
        pitch = argb->pitch;
    }
    while (j->next < t->nx * t->ny) {
        int n = j->next, ti = n % t->nx, tj = n / t->nx;
        int x0 = t->cx[ti], y0 = t->cy[tj], w = t->cx[ti + 1] - x0, h = t->cy[tj + 1] - y0;
        const unsigned char *src;
        int made;
        if (e->ntiles > 0 && n >= j->decoded) return j->failed ? 2 : 1;   /* not decoded (yet) */
        if (e->ntiles > 0) {   /* tile files cut at patch time: each decoded file is one tile (the grid checked) */
            hd_pixels *argb = j->piece[n];
            if (argb == NULL || argb->w != w || argb->h != h) return 2;
            src = argb->px;
            pitch = argb->pitch;
        } else {
            src = px + (size_t)y0 * pitch + (size_t)x0 * 4;
        }
        made = hd_art_step(&t->tex[n], &j->row, w, h, D3DFMT_A8R8G8B8, src, pitch);
        if (made < 0) return 3;
        if (made == 0) return 1;                 /* the tile's rest in the next frames */
        j->row = 0;
        j->bytes += (unsigned int)(w * h * 4);   /* each tile its own texture, counted in the budget by its own size */
        if (e->ntiles > 0) {   /* its decoded copy is on the GPU now */
            free(j->piece[n]);
            j->piece[n] = NULL;
            InterlockedIncrement(&j->used);
        }
        ++j->next;
    }
    return 0;
}

/* The record's HD texture (a STATIC picture with packaged art): 1 made; 0 not now -- still loading (the game's own
   picture is drawn meanwhile), or not at all (s->art -1: the original art is used for good). */
static int hd_art_upload(hd_surf *s) {
    int idx, result;
    unsigned int bytes = 0;
    hd_art_entry *e;
    hd_job *j;
    IDirect3DTexture9 *t = NULL;
    hd_art_tiles *tiles = NULL;
    int tile_max = (int)(hd_max_tex < HD_TILE_CAP ? hd_max_tex : HD_TILE_CAP);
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
    if (e->state < 0 || e->lw != s->w || e->lh != s->h) {
        s->art = -1;
        return 0;
    }
    if ((j = (hd_job *)e->job) == NULL) {
        HD_PERF_MARK(t0);
        hd_job_start(s->art - 1, s->name, 1);   /* the game's own picture until it is decoded */
        HD_PERF_ADD(start_ticks, t0);
        if (e->state < 0) s->art = -1;           /* its tile files do not make the picture (logged) */
        return 0;
    }
    if (j->finished) return 0;                   /* another copy of it just loaded: freed after this frame */
    j->cancel = 0;
    {
        HD_PERF_MARK(w0);
        hd_job_wanted(j);
        HD_PERF_ADD(wanted_ticks, w0);
    }
    if (!j->done && !(e->ntiles > 0 && j->decoded > 0)) return 0;
    if (!j->planned) {   /* once: the game's file, then the tiles */
        HD_PERF_MARK(p0);
        if (e->state == 0) {
            e->state = j->fnv != 0 && j->fnv == e->fnv ? 1 : -1;
            if (e->state < 0) {
                HD_NOTE("HD art for %s not used: the game's file differs (%08X, the art's %08X)", s->name, j->fnv,
                        e->fnv);
                hd_log("HD art for %s not used: the game's picture file is not the one the art was made from (another "
                       "mod changed it?). Its original art is drawn.", s->name);
                hd_job_end(e);
                s->art = -1;
                return 0;
            }
        }
        if (e->ntiles == 0 && (e->tw > tile_max || e->th > tile_max)) {
            /* bigger than a texture tile (the card's largest texture, at most HD_TILE_CAP): cut into tiles on its
               cells' edges; when it cannot be (or it is a BC3 picture), that picture keeps its original art (logged
               once) */
            tiles = hd_art_plan_tiles(e, s->name, hd_scale, tile_max);
            if (tiles == NULL) e->state = -1;
            if (e->state < 0) {
                hd_job_end(e);
                s->art = -1;
                return 0;
            }
            j->tiles = tiles;
        }
        j->planned = 1;
        HD_PERF_ADD(plan_ticks, p0);
    }
    if (j->tiles != NULL) {
        result = hd_job_make_tiles(j, e);
        if (result == 1) {
            hd_job_wanted(j);   /* room for more tiles ahead: the worker goes on */
            return 0;           /* the rest in the next frames */
        }
        if (result == 0) {
            tiles = j->tiles;
            j->tiles = NULL;
            t = tiles->tex[0];
            bytes = j->bytes;
        }
        j->read_ok = result != 2;
    } else if (hd_art_is_dds(e)) {   /* BC3 (DXT5), made by the packager */
        int bw = (e->tw + 3) / 4, bh = (e->th + 3) / 4;
        unsigned char *dds = j->dds;
        if (dds != NULL && j->dds_size >= 128 + (DWORD)bw * (DWORD)bh * 16 && memcmp(dds, "DDS ", 4) == 0 &&
            *(const int *)(dds + 12) == e->th && *(const int *)(dds + 16) == e->tw && memcmp(dds + 84, "DXT5", 4) == 0) {
            j->read_ok = 1;
            result = hd_art_step(&j->gpu, &j->row, e->tw, e->th, D3DFMT_DXT5, dds + 128, bw * 16);
            if (result == 0) return 0;           /* the rest in the next frames */
            if (result > 0) {
                t = j->gpu;
                j->gpu = NULL;
            }
            bytes = (unsigned int)(bw * bh * 16);
        }
    } else {
        hd_pixels *argb = j->piece[0];
        if (argb != NULL && argb->w == e->tw && argb->h == e->th) {
            j->read_ok = 1;
            result = hd_art_step(&j->gpu, &j->row, e->tw, e->th, D3DFMT_A8R8G8B8, argb->px, argb->pitch);
            if (result == 0) return 0;           /* the rest in the next frames */
            if (result > 0) {
                t = j->gpu;
                j->gpu = NULL;
            }
            bytes = (unsigned int)(e->tw * e->th * 4);
        }
    }
    if (t == NULL) {
        HD_NOTE("HD art %s could not be read or made", e->file);
        hd_log("HD art %s (%d x %d) could not be loaded (%s; %u MB of pictures in graphics memory). The original art is "
               "drawn for it this session.", e->ntiles > 0 ? s->name : e->file, e->tw, e->th,
               j->read_ok ? "no graphics memory for it" :
               j->no_memory ? "the game had no memory left to read it" : "its file is missing or damaged",
               (unsigned int)(hd_reg.tex_bytes >> 20));
        e->state = -1;
        hd_job_end(e);
        s->art = -1;
        return 0;
    }
    j->finished = 1;
    {
        HD_PERF_MARK(f0);
        hd_job_end(e);   /* the decoded copy goes: the GPU keeps the only one */
        HD_PERF_ADD(free_ticks, f0);
    }
    HD_PERF_MARK(r0);
    if (s->tex != NULL) {   /* the game's own picture, drawn while it loaded: released a few frames later */
        IDirect3DTexture9 *old = s->tiles == NULL ? s->tex : NULL;
        void (*release)(hd_surf *) = hd_reg.release;
        if (old != NULL) hd_reg.release = NULL;   /* the counts go now, the texture later (hd_art_retire) */
        hd_reg_drop_tex(&hd_reg, s);
        hd_reg.release = release;
        if (old != NULL) hd_art_retire(old);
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
    HD_PERF_ADD(reg_ticks, r0);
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
