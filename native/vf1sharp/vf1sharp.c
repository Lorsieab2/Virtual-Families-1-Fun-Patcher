/* vf1sharp.dll -- "Sharp Full Screen Picture (AI 4K Filter)": the game's picture drawn sharp at the window's own size,
   up to 3840x2160 (the owner, 2026-11-26: "I prefer a filter made by you. 4k please"; 2026-11-27: filter E, the
   automatic step-down, bars or stretch, New Believers' window size for every game; 2026-11-28: off by default, on in
   Owner's Defaults; 2026-12-08: "I'd like options: Pixel-sharp / the 4k filter (rename to AI 4k filter) / the graphics
   replacement", chosen on the patcher's Picture tab).

   The filter itself is native/common/sharp_picture.h and .hlsl, the Fish and Plant Tycoon Fix Patcher's picture kit
   (v5) byte for byte (tests/test_picture_kit.py checks them against its SHA256SUMS); this file gives only Virtual
   Families 1's hook addresses and settings.  They are the Virtual Villagers Fun
   Patcher's "VVFP Sharp Picture.dll" filter with the Pixel-Sharp style added: the same Direct3D 9Ex device, the same
   shaders, the same step-down, bars and stretch.  The research prototype's CPU reference of the AI 4K Filter
   (vv4k_filters.c / .h, byte for byte too) is what the tests compare the drawn picture with.  Only where it starts,
   and so what it can change, is Virtual Families 1's (this file).

   THE STYLE.  "Sharp Picture.ini" beside this DLL, [Sharp Picture] Style= (the Picture tab): "pixel-sharp" draws each
   game pixel as a whole-number block, only the seams blended; anything else ("ai-4k", the default, or
   "upscaled-art", whose own companion is not made yet) draws the AI 4K Filter.  Stretch=1 stretches, Stretch=0 keeps
   black bars; with no Stretch= line settings.ini's [SharpPicture] Fit=stretch is read, as before.  Strength=0..100
   (kit v5; the owner, 2026-12-09: "50% strength 4k filter"; sp_read_style reads it into sp_strength, 50 when missing
   or bad) mixes the AI 4K Filter with Pixel-Sharp in its last pass; sp_render binds the frame on sampler s1 for it.
   100 is the AI 4K Filter exactly as before.

   THE STOCK GAME.  Virtual Families 1 draws a fixed 800x600 picture (ldwGame's window setup 0x408460: SDL_CreateWindow
   resizable 0x408552, SDL_CreateRenderer 0x40858B, an ARGB8888 streaming texture 0x4085A0, the "linear" hint after
   it and SDL_RenderSetLogicalSize 0x4085BD), and every frame its frame routine (0x404670) hands SDL 2.0.3 that
   picture with SDL_UpdateTexture, then SDL_RenderClear, SDL_RenderCopy and SDL_RenderPresent (0x404685, 0x40468E,
   0x40469F, 0x4046A8): the frame routine of the Virtual Villagers games, byte for byte.  SDL stretches the picture
   over the window nearest-neighbour at an uneven factor (1920x1080 full screen: 1.8x), so it is blocky.

   WHAT THIS COMPANION DOES.
     * Its SDL_UpdateTexture import also copies the finished picture into a texture of a Direct3D 9Ex device of our
       own on the game's window; SDL_RenderClear and SDL_RenderCopy then do nothing and SDL_RenderPresent draws the
       picture with the filter and presents it: the edge-directed 2x scaler (twice, 4x, when the picture is shown
       more than twice its size), then a Catmull-Rom fit to the window -- black bars at the sides (the default), or
       stretched to fill (THE STYLE above); or, with the Pixel-Sharp style, in one pass.  The GPU time of each frame is measured; when
       frames run late (over 20 ms on average over 60 frames) it steps down to 2x for the rest of the session.
     * The window's size is not this companion's: it draws at whatever size the window is.  The 1024x768 window
       (New Believers' size, every game's, the owner, 2026-11-27) that this companion used to give the game is
       vf1bigwindow.dll's now, "Big Game Window (1024x768)", a patch of its own, on by default, so the window is big
       with this filter off too (the owner, 2026-12-05: "Always big").  With both on, the filter draws in that
       1024x768 window and, in full screen, at the screen's size.
     * A click on a black bar does nothing (SDL's event filter drops the press and its release; a filter already
       set is still called for everything else).  Where the mouse is in the game's picture is vf1fsmouse.dll's work
       (Fix Vanilla Game Bugs): it asks this companion for the picture's rectangle (VF1SharpPicture_Rect) while the
       filter draws, so bars and stretch both map.
     * Any Direct3D failure: the filter stops for the session and SDL draws as before (its texture is kept up to
       date every frame).

   WHERE IT DIFFERS FROM THE VIRTUAL VILLAGERS ONE.  That one starts before WinMain, so it makes the game DPI aware
   and catches SDL_CreateWindow.  vf1fun.dll starts this one from theGame::Init's slot (VF1Fun_Startup), when
   ldwGame's constructor has already made the window, and a window's DPI awareness is fixed when it is made: so the
   window stays as the game made it, and the filter draws at the size Windows gives the game.  At 100% Windows
   scaling that is the screen's real pixels (3840x2160 on a 4K screen); above 100%, Windows enlarges the finished
   picture by its scaling, as it does the stock game's.

   ALL OR NONE.  Installed only when SDL2.dll is loaded and reports 2.0.3; the game's frame routine calls its
   SDL_UpdateTexture, SDL_RenderClear, SDL_RenderCopy and SDL_RenderPresent imports in that order; those imports
   still hold SDL2.dll's own addresses; SDL has exactly one window, with a renderer whose logical size is the game's
   800x600; and it draws only when Direct3D 9Ex is there (the d3d9.dll SDL's own Direct3D renderer loaded -- this
   companion loads no DLL).  No byte of the game's code or of SDL2.dll is written: four entries of the game's import
   table.  Started by vf1fun.dll only while the setting is on, on the
   game's own thread.  Game files, art and saves are untouched; it reads Sharp Picture.ini and settings.ini and writes nothing.  No text,
   no debug output. */
#define SP_FRAME 0x404670u       /* Virtual Families 1.01.00's frame routine */
#define SP_FRAME_W 800           /* its picture */
#define SP_FRAME_H 600

/* The shared filter (the shaders it includes are made by native\build_sharp.bat).  Its sp_show and
   sp_start_upscaled_art are not used here: this companion uploads in SDL_UpdateTexture and presents in
   SDL_RenderPresent, and Virtual Families 1 has no Upscaled Art companion yet (Style=upscaled-art draws the AI 4K
   Filter). */
#pragma warning(disable : 4505)   /* an unused static function of the shared header */
#include "sharp_picture.h"

typedef struct {
    unsigned char major, minor, patch;
} sp_sdl_version;
typedef void(__cdecl *sp_get_version_fn)(sp_sdl_version *);
typedef int(__cdecl *sp_update_texture_fn)(void *, const void *, const void *, int);
typedef int(__cdecl *sp_renderer_fn)(void *);
typedef int(__cdecl *sp_copy_fn)(void *, void *, const void *, const void *);
typedef void(__cdecl *sp_present_fn)(void *);
typedef void *(__cdecl *sp_window_from_id_fn)(unsigned int);
typedef void *(__cdecl *sp_get_renderer_fn)(void *);
typedef void(__cdecl *sp_logical_size_fn)(void *, int *, int *);
typedef int(__cdecl *sp_wm_info_fn)(void *, void *);
typedef int(__cdecl *sp_event_filter_fn)(void *, void *);
typedef void(__cdecl *sp_set_filter_fn)(sp_event_filter_fn, void *);
typedef int(__cdecl *sp_get_filter_fn)(sp_event_filter_fn *, void **);

static HMODULE g_self;
static sp_update_texture_fn g_update_texture;
static sp_renderer_fn g_render_clear;
static sp_copy_fn g_render_copy;
static sp_present_fn g_render_present;
static sp_event_filter_fn g_next_filter;   /* a filter someone set before this one: still called */
static void *g_next_filter_data;

static int g_installed;
static HWND g_hwnd;
static volatile LONG g_active;  /* 1 while our device draws the game's picture */
static int g_frame_ready;       /* a picture was uploaded since the device was made */
static int g_same;              /* SPEED 2: this frame's picture is the one already on screen */
static int g_presented;         /* SPEED 2: our device presented at least once since it was made, at this size */
static unsigned char g_dropped[8];   /* a press on a bar was dropped: drop its release too (per button) */

/* ---- checks ----------------------------------------------------------------------------------------------------- */

static HMODULE sp_sdl(void) {
    HMODULE sdl = GetModuleHandleA("SDL2.dll");
    sp_get_version_fn get_version;
    sp_sdl_version version;
    if (sdl == NULL) {
        return NULL;
    }
    get_version = (sp_get_version_fn)GetProcAddress(sdl, "SDL_GetVersion");
    if (get_version == NULL) {
        return NULL;
    }
    version.major = version.minor = version.patch = 0;
    get_version(&version);
    return version.major == 2 && version.minor == 0 && version.patch == 3 ? sdl : NULL;
}

/* The game's import table entry for SDL2.dll's `name`, or NULL. */
static void **sp_import(HMODULE module, const char *name) {
    const unsigned char *base = (const unsigned char *)module;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    const IMAGE_DATA_DIRECTORY *dir = &nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    const IMAGE_IMPORT_DESCRIPTOR *d;
    if (dir->VirtualAddress == 0) {
        return NULL;
    }
    for (d = (const IMAGE_IMPORT_DESCRIPTOR *)(base + dir->VirtualAddress); d->Name != 0; ++d) {
        const IMAGE_THUNK_DATA *names;
        IMAGE_THUNK_DATA *slots;
        if (lstrcmpiA((const char *)(base + d->Name), "SDL2.dll") != 0 || d->OriginalFirstThunk == 0) {
            continue;
        }
        names = (const IMAGE_THUNK_DATA *)(base + d->OriginalFirstThunk);
        slots = (IMAGE_THUNK_DATA *)(base + d->FirstThunk);
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            if (!IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal) &&
                lstrcmpA((const char *)((const IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData))->Name,
                         name) == 0) {
                return (void **)&slots->u1.Function;
            }
        }
    }
    return NULL;
}

/* 1 when the frame routine's first 0x48 bytes call the thunks of the four imports, in this order. */
static int sp_frame_calls(unsigned int frame, void **const slots[4]) {
    const unsigned char *s = (const unsigned char *)(UINT_PTR)frame;
    int i, found = 0;
    for (i = 0; i < 0x48 && found < 4; ++i) {
        const unsigned char *thunk;
        if (s[i] != 0xE8) {
            continue;
        }
        thunk = s + i + 5 + *(const int *)(s + i + 1);
        if (thunk[0] == 0xFF && thunk[1] == 0x25 && *(void *const *)(thunk + 2) == (void *)slots[found]) {
            ++found;
            i += 4;
        }
    }
    return found == 4;
}

static void sp_set(void **slot, void *value) {
    DWORD old;
    if (VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &old)) {
        *slot = value;
        VirtualProtect(slot, sizeof *slot, old, &old);
    }
}

/* ---- the picture's place in the window ---------------------------------------------------------------------------- */

static int sp_client(int *w, int *h) {
    RECT r;
    if (g_hwnd == NULL || !GetClientRect(g_hwnd, &r) || r.right <= 0 || r.bottom <= 0) {
        return 0;
    }
    *w = r.right;
    *h = r.bottom;
    return 1;
}

/* For vf1fsmouse.dll: the game's picture in the window's pixels while this filter draws it; 0 when SDL draws (then
   SDL's own viewport is the picture's place). */
__declspec(dllexport) int __cdecl VF1SharpPicture_Rect(int *x, int *y, int *w, int *h) {
    int cw, ch;
    if (!g_active || !sp_client(&cw, &ch)) {
        return 0;
    }
    sp_fit(cw, ch, x, y, w, h);
    return 1;
}

/* A press on a black bar does nothing (and nor does its release).  SDL calls its filter before its watchers, so the
   event still holds window pixels here. */
static int __cdecl sp_filter(void *userdata, void *event) {
    unsigned int type = *(const unsigned int *)event;
    (void)userdata;
    if (g_active && !sp_stretch && (type == 0x401u || type == 0x402u)) {   /* SDL_MOUSEBUTTONDOWN / UP */
        unsigned char button = ((const unsigned char *)event)[16] & 7;
        int ex = *(const int *)((const unsigned char *)event + 20), ey = *(const int *)((const unsigned char *)event + 24);
        int cw, ch, x, y, w, h;
        if (type == 0x402u && g_dropped[button]) {
            g_dropped[button] = 0;
            return 0;
        }
        if (type == 0x401u && sp_client(&cw, &ch)) {
            sp_fit(cw, ch, &x, &y, &w, &h);
            if (ex < x || ey < y || ex >= x + w || ey >= y + h) {
                g_dropped[button] = 1;
                return 0;
            }
        }
    }
    return g_next_filter != NULL ? g_next_filter(g_next_filter_data, event) : 1;
}

/* ---- Direct3D (sharp_picture.h) ---------------------------------------------------------------------------------- */

/* The filter stops for the session: SDL draws (its texture is current). */
static void sp_stop(void) {
    InterlockedExchange(&g_active, 0);
    sp_fail();
}

#ifdef VF1_TEST
/* The test build keeps a copy of the last picture drawn (before it is presented), for the harness. */
static unsigned int *g_test_picture;
static int g_test_w, g_test_h, g_test_stages;

static void sp_test_keep(int w, int h, int stages) {
    IDirect3DSurface9 *back = NULL, *copy = NULL;
    D3DLOCKED_RECT locked;
    int y;
    if (FAILED(IDirect3DDevice9_GetBackBuffer((IDirect3DDevice9 *)sp_dev, 0, 0, D3DBACKBUFFER_TYPE_MONO, &back))) {
        return;
    }
    if (FAILED(IDirect3DDevice9_CreateOffscreenPlainSurface((IDirect3DDevice9 *)sp_dev, w, h, D3DFMT_X8R8G8B8,
                                                            D3DPOOL_SYSTEMMEM, &copy, NULL))) {
        IDirect3DSurface9_Release(back);
        return;
    }
    if (SUCCEEDED(IDirect3DDevice9_GetRenderTargetData((IDirect3DDevice9 *)sp_dev, back, copy)) &&
        SUCCEEDED(IDirect3DSurface9_LockRect(copy, &locked, NULL, D3DLOCK_READONLY))) {
        if (g_test_w != w || g_test_h != h) {
            HeapFree(GetProcessHeap(), 0, g_test_picture);
            g_test_picture = (unsigned int *)HeapAlloc(GetProcessHeap(), 0, (SIZE_T)w * h * 4);
            g_test_w = w;
            g_test_h = h;
        }
        if (g_test_picture != NULL) {
            for (y = 0; y < h; ++y) {
                memcpy(g_test_picture + (size_t)y * w, (const unsigned char *)locked.pBits + (size_t)y * locked.Pitch,
                       (size_t)w * 4);
            }
        }
        g_test_stages = stages;
        IDirect3DSurface9_UnlockRect(copy);
    }
    IDirect3DSurface9_Release(copy);
    IDirect3DSurface9_Release(back);
}

/* The last picture drawn: its size and stages (2 = 4x, 1 = 2x, 0 = Pixel-Sharp); copied into `out` when it holds
   w x h. */
__declspec(dllexport) int __cdecl VF1SharpPicture_TestPicture(unsigned int *out, int capacity, int *w, int *h,
                                                              int *stages) {
    *w = g_test_w;
    *h = g_test_h;
    *stages = g_test_stages;
    if (g_test_picture == NULL || out == NULL || capacity < g_test_w * g_test_h) {
        return 0;
    }
    memcpy(out, g_test_picture, (size_t)g_test_w * g_test_h * 4);
    return 1;
}

/* The harness runs a copy of the game's code mapped into its own process: look at that copy's imports. */
static HMODULE g_test_module;
__declspec(dllexport) void __cdecl VF1SharpPicture_TestUseModule(HMODULE module) {
    g_test_module = module;
}

/* The step-down, for the harness: as if the GPU had run late (the rest of the session at 2x). */
__declspec(dllexport) void __cdecl VF1SharpPicture_TestStepDown(void) {
    sp_stages = 1;
    SP_RELEASE(sp_doubled4);
    SP_RELEASE(sp_lattice4);
    SP_RELEASE(sp_mid);
}
#endif

/* Draw the picture into the window and present it.  0: our device failed. */
static int sp_draw(void) {
    HRESULT hr;
    int cw, ch, stages = 0, q = -1;
    RECT r;
    if (IsIconic(g_hwnd) || !GetClientRect(g_hwnd, &r) || r.right <= 0 || r.bottom <= 0) {
        return 1;   /* nothing to show */
    }
    cw = r.right;
    ch = r.bottom;
    if (sp_create9ex == NULL) {
        /* Direct3D 9Ex from the d3d9.dll SDL's own Direct3D renderer has already loaded (the system's; this
           companion never loads a DLL itself).  Not loaded -- SDL chose another renderer -- or no 9Ex: SDL draws. */
        HMODULE d3d9 = GetModuleHandleW(L"d3d9.dll");
        sp_create9ex = d3d9 != NULL ? (sp_create9ex_fn)GetProcAddress(d3d9, "Direct3DCreate9Ex") : NULL;
        if (sp_create9ex == NULL) {
            return 0;
        }
    }
    if (sp_dev == NULL || (int)sp_pp.BackBufferWidth != cw || (int)sp_pp.BackBufferHeight != ch) {
        g_frame_ready = 0;   /* a new device (a new window size): the next frame's picture is uploaded into it */
        g_presented = 0;
        g_same = 0;
    }
    if (!sp_ready(g_hwnd, cw, ch)) {
        return 0;
    }
    if (!g_frame_ready) {
        return 1;   /* the next frame's picture is not uploaded yet */
    }
    if (g_same && g_presented) {
        return 1;   /* SPEED 2: the picture on screen is this frame's already */
    }
    if (!sp_render(cw, ch, &stages, &q)) {
        return 0;
    }
#ifdef VF1_TEST
    sp_test_keep(cw, ch, stages);
#endif
    if (q >= 0) {
        IDirect3DQuery9_Issue(sp_q_end[q], D3DISSUE_END);
        IDirect3DQuery9_Issue(sp_q_disjoint[q], D3DISSUE_END);
        IDirect3DQuery9_Issue(sp_q_freq[q], D3DISSUE_END);
        sp_q_pending[q] = 1;
    }
    hr = IDirect3DDevice9Ex_PresentEx(sp_dev, NULL, NULL, NULL, NULL, 0);
    if (hr == D3DERR_DEVICELOST || hr == D3DERR_DEVICEHUNG || hr == D3DERR_DEVICEREMOVED || hr == D3DERR_OUTOFVIDEOMEMORY) {
        return 0;
    }
    g_presented = 1;
    sp_timing();
    return 1;
}

/* ---- the game's imports ------------------------------------------------------------------------------------------- */

#ifdef VF1_PROBE
/* SPEED PROBE (scratch build only, never shipped): per-frame times and per-image-load times into a CSV given by the
   VF1_PROBE_OUT environment variable, written at exit.  VF1_PROBE_MODE=off keeps the hooks but lets SDL draw. */
#define PR_MAX 200000
typedef struct { double t, a, b; int kind; char name[52]; } pr_rec;   /* kind 0 frame, 1 image load */
static pr_rec *pr_buf;
static volatile LONG pr_n;
static double pr_freq, pr_last_present, pr_upload_ms;
static double pr_now(void) { LARGE_INTEGER c; QueryPerformanceCounter(&c); return (double)c.QuadPart * 1000.0 / pr_freq; }
static void pr_add(int kind, double t, double a, double b, const char *name) {
    LONG i;
    if (pr_buf == NULL) return;
    i = InterlockedIncrement(&pr_n) - 1;
    if (i >= PR_MAX) return;
    pr_buf[i].kind = kind; pr_buf[i].t = t; pr_buf[i].a = a; pr_buf[i].b = b;
    pr_buf[i].name[0] = 0;
    if (name != NULL) lstrcpynA(pr_buf[i].name, name, sizeof pr_buf[i].name);
}
typedef void *(__cdecl *pr_img_load_fn)(const char *);
typedef void *(__cdecl *pr_img_typed_fn)(void *, int, const char *);
static pr_img_load_fn pr_img_load;
static pr_img_typed_fn pr_img_typed;
typedef void(__cdecl *pr_delay_fn)(unsigned);
static pr_delay_fn pr_delay;
static double pr_delay_ms;
static void __cdecl pr_delay_hook(unsigned ms) { double t0 = pr_now(); pr_delay(ms); pr_delay_ms += pr_now() - t0; }
static void *__cdecl pr_img_load_hook(const char *file) {
    double t0 = pr_now();
    void *s = pr_img_load(file);
    double t1 = pr_now();
    const char *base = file;
    const char *c;
    for (c = file; c != NULL && *c; ++c) if (*c == '\\' || *c == '/') base = c + 1;
    pr_add(1, t0, t1 - t0, 0, base);
    return s;
}
static void *__cdecl pr_img_typed_hook(void *rw, int freesrc, const char *type) {
    double t0 = pr_now();
    void *s = pr_img_typed(rw, freesrc, type);
    pr_add(2, t0, pr_now() - t0, 0, type);
    return s;
}
static void **pr_import(HMODULE module, const char *dll, const char *name) {
    const unsigned char *base = (const unsigned char *)module;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    const IMAGE_DATA_DIRECTORY *dir = &nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    const IMAGE_IMPORT_DESCRIPTOR *d;
    for (d = (const IMAGE_IMPORT_DESCRIPTOR *)(base + dir->VirtualAddress); d->Name != 0; ++d) {
        const IMAGE_THUNK_DATA *names;
        IMAGE_THUNK_DATA *slots;
        if (lstrcmpiA((const char *)(base + d->Name), dll) != 0 || d->OriginalFirstThunk == 0) continue;
        names = (const IMAGE_THUNK_DATA *)(base + d->OriginalFirstThunk);
        slots = (IMAGE_THUNK_DATA *)(base + d->FirstThunk);
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            if (!IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal) &&
                lstrcmpA((const char *)((const IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData))->Name, name) == 0)
                return (void **)&slots->u1.Function;
        }
    }
    return NULL;
}
static void pr_start(void) {
    LARGE_INTEGER f;
    void **slot;
    QueryPerformanceFrequency(&f);
    pr_freq = (double)f.QuadPart;
    pr_buf = (pr_rec *)VirtualAlloc(NULL, sizeof(pr_rec) * PR_MAX, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    slot = pr_import(GetModuleHandleW(NULL), "SDL2_image.dll", "IMG_Load");
    if (slot != NULL) { pr_img_load = (pr_img_load_fn)*slot; sp_set(slot, (void *)pr_img_load_hook); }
    slot = pr_import(GetModuleHandleW(NULL), "SDL2.dll", "SDL_Delay");
    if (slot != NULL) { pr_delay = (pr_delay_fn)*slot; sp_set(slot, (void *)pr_delay_hook); }
    slot = pr_import(GetModuleHandleW(NULL), "SDL2_image.dll", "IMG_LoadTyped_RW");
    if (slot != NULL) { pr_img_typed = (pr_img_typed_fn)*slot; sp_set(slot, (void *)pr_img_typed_hook); }
}
static void pr_write(void) {
    char path[MAX_PATH], line[160];
    HANDLE h;
    LONG i, n = pr_n < PR_MAX ? pr_n : PR_MAX;
    DWORD w;
    if (pr_buf == NULL || GetEnvironmentVariableA("VF1_PROBE_OUT", path, MAX_PATH) == 0) return;
    h = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
    if (h == INVALID_HANDLE_VALUE) return;
    WriteFile(h, "kind,t_ms,a_ms,b_ms,name\r\n", 26, &w, NULL);
    for (i = 0; i < n; ++i) {
        int len = wsprintfA(line, "%d,%d.%03d,%d.%03d,%d.%03d,%s\r\n", pr_buf[i].kind,
                            (int)pr_buf[i].t, (int)((pr_buf[i].t - (int)pr_buf[i].t) * 1000),
                            (int)pr_buf[i].a, (int)((pr_buf[i].a - (int)pr_buf[i].a) * 1000),
                            (int)pr_buf[i].b, (int)((pr_buf[i].b - (int)pr_buf[i].b) * 1000), pr_buf[i].name);
        WriteFile(h, line, (DWORD)len, &w, NULL);
    }
    CloseHandle(h);
}
#endif

/* SPEED (prototype, 2026-12-10).  Two savings while our device draws:
   1. SDL's own SDL_UpdateTexture is skipped.  It copied the 800x600 picture into SDL's Direct3D texture every frame
      only so SDL could take over if our device failed (measured: about 5 ms of the game's thread a frame).  Now the
      last picture is remembered and handed to SDL only when that happens (sp_hand_back).
   2. A frame identical to the one on screen is not drawn or presented again (g_same): popups, menus and paused
      screens are mostly still pictures.  The window keeps the last presented picture; a new window size, a new
      device or any change draws at once.
   g_fast is always 1 in a release build; the probe build reads VF1_PROBE_FAST to compare. */
static int g_fast = 1;
static void *g_last_texture;
static const void *g_last_pixels;
static int g_last_pitch;
static unsigned char *g_shown;    /* a copy of the picture last presented (800x600x4), for the identical-frame skip */

static int sp_same_as_shown(const void *pixels, int pitch) {
    int y;
    if (g_shown == NULL) {
        g_shown = (unsigned char *)HeapAlloc(GetProcessHeap(), 0, (SIZE_T)SP_FRAME_W * SP_FRAME_H * 4);
        if (g_shown == NULL) return 0;
        for (y = 0; y < SP_FRAME_H; ++y)
            memcpy(g_shown + (size_t)y * SP_FRAME_W * 4, (const unsigned char *)pixels + (size_t)y * pitch, SP_FRAME_W * 4);
        return 0;
    }
    for (y = 0; y < SP_FRAME_H; ++y) {
        const unsigned char *row = (const unsigned char *)pixels + (size_t)y * pitch;
        unsigned char *kept = g_shown + (size_t)y * SP_FRAME_W * 4;
        if (memcmp(kept, row, SP_FRAME_W * 4) != 0) {
            for (; y < SP_FRAME_H; ++y)   /* from the first changed row on: keep the new picture */
                memcpy(g_shown + (size_t)y * SP_FRAME_W * 4, (const unsigned char *)pixels + (size_t)y * pitch,
                       SP_FRAME_W * 4);
            return 0;
        }
    }
    return 1;
}

/* Our device stopped: SDL gets the last picture before it draws. */
static void sp_hand_back(void) {
    if (g_fast && g_last_texture != NULL && g_last_pixels != NULL) {
        g_update_texture(g_last_texture, NULL, g_last_pixels, g_last_pitch);
    }
}

static int __cdecl sp_update_texture(void *texture, const void *rect, const void *pixels, int pitch) {
    int result = 0;
#ifdef VF1_PROBE
    double t0 = pr_now();
#endif
    g_same = 0;
    if (g_fast && g_active && sp_frame != NULL && rect == NULL && pixels != NULL) {
        g_last_texture = texture;   /* SDL's copy is skipped while we draw (SPEED 1) */
        g_last_pixels = pixels;
        g_last_pitch = pitch;
        if (sp_same_as_shown(pixels, pitch) && g_frame_ready && g_presented) {
            g_same = 1;             /* nothing new to draw (SPEED 2) */
        } else if (sp_upload(pixels, pitch)) {
            g_frame_ready = 1;
        } else {
            result = g_update_texture(texture, rect, pixels, pitch);
        }
    } else {
        result = g_update_texture(texture, rect, pixels, pitch);   /* SDL keeps a current picture */
        if (g_active && sp_frame != NULL && rect == NULL && pixels != NULL && sp_upload(pixels, pitch)) {
            g_frame_ready = 1;
        }
    }
#ifdef VF1_PROBE
    pr_upload_ms = pr_now() - t0;
#endif
    return result;
}

static int __cdecl sp_render_clear(void *renderer) {
    return g_active ? 0 : g_render_clear(renderer);
}

static int __cdecl sp_render_copy(void *renderer, void *texture, const void *from, const void *to) {
    return g_active ? 0 : g_render_copy(renderer, texture, from, to);
}

#ifdef VF1_PROBE
static void sp_render_present_real(void *renderer);
/* a = gap since the previous present (the whole frame), b = this present's own time (filter draw + Present, or
   SDL's present); the upload time (microseconds) in the name column */
static void __cdecl sp_render_present(void *renderer) {
    double t0 = pr_now(), gap = pr_last_present > 0 ? t0 - pr_last_present : 0;
    char up[24];
    sp_render_present_real(renderer);
    pr_last_present = pr_now();
    wsprintfA(up, "%d/%d", (int)(pr_upload_ms * 1000), (int)(pr_delay_ms * 1000));
    pr_delay_ms = 0;
    pr_add(0, t0, gap, pr_last_present - t0, up);
}
static void sp_render_present_real(void *renderer) {
#else
static void __cdecl sp_render_present(void *renderer) {
#endif
    if (g_active) {
        int ok = 0;
        __try {
            ok = sp_draw();
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            ok = 0;
        }
        if (ok) {
            return;
        }
        sp_stop();   /* from now on SDL draws */
        sp_hand_back();   /* with this frame's picture (SPEED 1 skipped SDL's copy) */
    }
    g_render_present(renderer);
}

/* ---- start -------------------------------------------------------------------------------------------------------- */

/* Beside this DLL: "Sharp Picture.ini" [Sharp Picture] Style= (sp_read_style: "pixel-sharp" or the AI 4K Filter),
   Strength= (sp_read_style too, into sp_strength: 0..100 in steps of 5, else 50) and Stretch= (1 stretch, 0 black
   bars); with no Stretch= line, settings.ini [SharpPicture] Fit: "stretch", or black
   bars (anything else, or none). */
static void sp_read_settings(void) {
    wchar_t path[MAX_PATH], fit[32];
    DWORD n = GetModuleFileNameW(g_self, path, MAX_PATH);
    wchar_t *slash;
    UINT stretch;
    sp_stretch = 0;
    sp_style = SP_STYLE_AI_4K;
    if (n == 0 || n >= MAX_PATH - 24) {
        return;
    }
    slash = wcsrchr(path, L'\\');
    if (slash == NULL) {
        return;
    }
    lstrcpyW(slash + 1, L"Sharp Picture.ini");
    sp_style = sp_read_style(path);
    stretch = GetPrivateProfileIntW(L"Sharp Picture", L"Stretch", 2, path);
    if (stretch == 0 || stretch == 1) {
        sp_stretch = (int)stretch;
        return;
    }
    lstrcpyW(slash + 1, L"settings.ini");
    GetPrivateProfileStringW(L"SharpPicture", L"Fit", L"bars", fit, 32, path);
    sp_stretch = lstrcmpiW(fit, L"stretch") == 0;
}

/* The game's one SDL window (ids are given from 1 up; exactly one window with a renderer must be there), else NULL. */
static void *sp_game_window(HMODULE sdl) {
    sp_window_from_id_fn from_id = (sp_window_from_id_fn)GetProcAddress(sdl, "SDL_GetWindowFromID");
    sp_get_renderer_fn get_renderer = (sp_get_renderer_fn)GetProcAddress(sdl, "SDL_GetRenderer");
    void *found = NULL;
    unsigned int id;
    int windows = 0;
    if (from_id == NULL || get_renderer == NULL) {
        return NULL;
    }
    for (id = 1; id <= 64; ++id) {
        void *window = from_id(id);
        if (window != NULL) {
            ++windows;
            found = window;
        }
    }
    return windows == 1 && get_renderer(found) != NULL ? found : NULL;
}

/* 1 when the hooks are installed (for the tests), else 0. */
__declspec(dllexport) int __cdecl VF1SharpPicture_Installed(void) {
    return g_installed;
}

/* Called once by vf1fun.dll from theGame::Init's slot, before the real Init, on the game's own thread, only while
   the setting is on.  1 when installed; 0 (the stock game) otherwise. */
__declspec(dllexport) int __cdecl VF1SharpPicture_Startup(void) {
    static const char *const FRAME_NAMES[4] = {"SDL_UpdateTexture", "SDL_RenderClear", "SDL_RenderCopy",
                                               "SDL_RenderPresent"};
    HMODULE sdl, module;
    void **frame_slots[4], *window;
    sp_wm_info_fn wm_info;
    sp_set_filter_fn set_filter;
    sp_get_filter_fn get_filter;
    sp_logical_size_fn logical_size;
    unsigned char info[64];
    int i, lw = 0, lh = 0;
    if (g_installed) {
        return 1;
    }
    sdl = sp_sdl();
    if (sdl == NULL) {
        return 0;
    }
    module = GetModuleHandleW(NULL);
#ifdef VF1_TEST
    if (g_test_module != NULL) {
        module = g_test_module;
    }
#endif
    for (i = 0; i < 4; ++i) {
        frame_slots[i] = sp_import(module, FRAME_NAMES[i]);
        if (frame_slots[i] == NULL || *frame_slots[i] != (void *)GetProcAddress(sdl, FRAME_NAMES[i])) {
            return 0;   /* not SDL2.dll's own any more: someone else's hook */
        }
    }
    if (!sp_frame_calls(SP_FRAME, frame_slots)) {
        return 0;   /* another build of the game */
    }
    wm_info = (sp_wm_info_fn)GetProcAddress(sdl, "SDL_GetWindowWMInfo");
    set_filter = (sp_set_filter_fn)GetProcAddress(sdl, "SDL_SetEventFilter");
    get_filter = (sp_get_filter_fn)GetProcAddress(sdl, "SDL_GetEventFilter");
    logical_size = (sp_logical_size_fn)GetProcAddress(sdl, "SDL_RenderGetLogicalSize");
    if (wm_info == NULL || set_filter == NULL || get_filter == NULL || logical_size == NULL) {
        return 0;
    }
    window = sp_game_window(sdl);
    if (window == NULL) {
        return 0;   /* no window yet, or more than one: not the game as it starts */
    }
    logical_size(((sp_get_renderer_fn)GetProcAddress(sdl, "SDL_GetRenderer"))(window), &lw, &lh);
    if (lw != SP_FRAME_W || lh != SP_FRAME_H) {
        return 0;   /* the picture is not the game's 800x600 */
    }
    memset(info, 0, sizeof info);
    info[0] = 2;   /* SDL_VERSION 2.0.3 */
    info[2] = 3;
    if (!wm_info(window, info) || *(HWND *)(info + 8) == NULL) {
        return 0;
    }
    g_hwnd = *(HWND *)(info + 8);
    sp_read_settings();
    g_update_texture = (sp_update_texture_fn)*frame_slots[0];
    g_render_clear = (sp_renderer_fn)*frame_slots[1];
    g_render_copy = (sp_copy_fn)*frame_slots[2];
    g_render_present = (sp_present_fn)*frame_slots[3];
    if (!get_filter(&g_next_filter, &g_next_filter_data)) {
        g_next_filter = NULL;
        g_next_filter_data = NULL;
    }
    set_filter(sp_filter, NULL);
    sp_set(frame_slots[0], (void *)sp_update_texture);
    sp_set(frame_slots[1], (void *)sp_render_clear);
    sp_set(frame_slots[2], (void *)sp_render_copy);
    sp_set(frame_slots[3], (void *)sp_render_present);
#ifdef VF1_PROBE
    pr_start();
    {
        char mode[16];
        g_fast = !(GetEnvironmentVariableA("VF1_PROBE_FAST", mode, sizeof mode) && mode[0] == '0');
        if (GetEnvironmentVariableA("VF1_PROBE_MODE", mode, sizeof mode) && lstrcmpiA(mode, "off") == 0) {
            g_installed = 1;
            return 1;   /* hooks in, filter off: SDL draws */
        }
    }
#endif
    InterlockedExchange(&g_active, 1);
    g_installed = 1;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        g_self = instance;
        DisableThreadLibraryCalls(instance);
    }
#ifdef VF1_PROBE
    if (reason == DLL_PROCESS_DETACH) pr_write();
#endif
    return TRUE;
}
