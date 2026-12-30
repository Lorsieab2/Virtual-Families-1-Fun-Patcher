/* hd_render_vf1.h -- the HD shadow renderer in Virtual Families 1 (vf1sharp.dll): the Virtual Villagers Fun
   Patcher's own (its native/vvfp_sharp_picture/hd_render.h, main at commit 2705a5d1c, its PR #995;
   data/hd_renderer_source.json records its blob), with only Virtual Families 1's parts changed.  The owner,
   2026-12-11: VF has "the same implementation" as VV; VV owns the renderer.  OFF unless "Sharp Picture.ini" says
   HDScale=2 or 4.

   Included by vf1sharp.c after its own helpers (sp_import, sp_set, sp_client, g_hwnd, g_self) and the picture kit
   (sp_fit, sp_stretch, sp_style, sp_strength, sp_kernel and the fit shaders' bytecode).  The kit's files are not
   changed.  This renderer has a Direct3D 9Ex device of its own, so the filter's frame ring (sp_frame / sp_frames) is
   never shared and its sizes never matter here.  The files it includes beside it (hd_math.h, hd_registry.h,
   hd_art.h, hd_index.h, install_sites.h, hd_shaders.hlsl) are VV's byte for byte.

   THE FILTER ON THE HD PICTURE (the owner, 2026-12-12: "the hd art is meant to work with the 4k filter").  The HD
   screen target is shown through the picture kit's own fit, in the Picture tab's style and Strength (hd_show): the
   AI 4K Filter's Catmull-Rom fit (fit_rows, fit_columns) with its Strength's Pixel-Sharp mix, or Pixel-Sharp
   (pixel_sharp) -- the kit's shaders and kernel, made on this device.  The edge-directed 2x is not run: the HD art
   already holds the detail it would guess.

   THE DESIGN (VV's).  The game keeps drawing its own 800x600 picture on the CPU (gameplay, clicks and the hit test
   read it).  Each of its drawing routines is hooked at its entry and RECORDS what it draws, in order, as a command,
   with the game's own arithmetic (hd_math.h); at the frame's present the commands are drawn by the GPU into a render
   target of K logical pixels per pixel that persists from frame to frame (the screen), and that target is shown in the
   window (black bars or stretch, as the filter).  No CPU picture is compared, read back or uploaded per frame; a
   picture is uploaded once, at its first draw (its HD art decoded in the background, hd_art.h).

   THE HOOKS (in memory only; all or none):
     H1 the picture loader 0x40B350        a STATIC record (PLACEHOLDER when the file was missing)
     H2 the Ex blitter 0x404C30            alpha and scale draws (its alpha 1, scale 1 path is an SDL_UpperBlit: H6);
                                           behind Skin Tones' own hook there when Skin Tones is on (hd_skin_chain)
     H3 the tinted blitter 0x408EC0        the per-pixel tint; its other cases call H2 and H4, which record them
     H4 the rectangle fill 0x403B40        opaque fills and blended rectangles (straight lines come here too)
     H5 the line 0x403DD0                  diagonal lines (a Bresenham walk)
     H5b the gradient line 0x404200        Virtual Families 1's own: its alpha runs from one end to the other
     H6 the SDL_UpperBlit import           plain blits, the text's opaque glyphs
     H7 the SDL_FreeSurface import         the end of a record
     H8 the colored font 0x402940          a FONT_VARIANT: the font's texture times the color
     H9 the frame (the filter's own SDL_UpdateTexture / SDL_RenderPresent hooks)
        and the SDL_CreateRGBSurface / SDL_ConvertSurface imports: which surface is the screen, which a temporary.
     H5c the alpha copy 0x40B6D0           Virtual Families 1's own: a picture's alpha from another's (the light
                                           spots; their copy of the screen under them is a blit from the screen)
     H10 Skin Tones' toned rows (vf1skin.dll tells HD when it keeps or frees one): their HD art made once from the
        sheet's (hd_derive_row); Render Unicode with In-Game Fonts' letters (vf1text.dll: VF1SharpPicture_Hd*).
   VV's H10 (its export for a companion that fills, blits or frees with SDL functions it looked up itself) is not
   here: no Virtual Families 1 companion draws that way.  Skin Tones, the one that makes and frees surfaces through
   its own SDL pointers (its toned rows, drawn by the game's own blitter), tells HD through H10 above before it frees
   one; every other companion draws through the game's imports and routines, which HD hooks.  VV's The Secret City,
   The Tree of Life and New Believers hooks (the fading line, the raw copy, the Focus Window, the filled triangle) are
   not here either: Virtual Families 1 has none of those routines.
   Each draw records the surface it draws INTO (the game's gfx+0x30 at the time): any surface but the screen becomes
   an OFFSCREEN render target, so offscreen compositions need no special case.

   STARTED LAST.  vf1fun.dll starts the filter first (VF1SharpPicture_Startup) and this renderer after every other
   companion (VF1SharpPicture_StartHD), still before the game's own Init, so every picture the game loads is met by H1,
   and Skin Tones' hook is already in place to follow.

   FAILURE.  Anything that fails (device, shaders, memory, an exception) stops HD for the session and the AI 4K Filter
   draws the game's own picture as before (hd_failed; "HD Graphics Log.txt" beside the DLL says why). */

#include <intrin.h>
#include <stdarg.h>
#include "hd_math.h"
#include "hd_registry.h"
#include "install_sites.h"   /* VV's native/shared/install_sites.h, byte for byte */

/* Generated by native\build_sharp.bat from hd_shaders.hlsl (fxc, shader model 3). */
#include "hd_vs_draw.h"
#include "hd_ps_tex.h"
#include "hd_ps_color.h"
#include "hd_ps_box.h"
#include "hd_ps_tint.h"
#include "hd_ps_sdl.h"
#include "hd_ps_ex.h"
#include "hd_ps_derive.h"   /* Virtual Families 1's own: hd_vf1_shaders.hlsl */
#include "hd_ps_soft_tex.h"
#include "hd_ps_soft_sdl.h"
#include "hd_ps_soft_ex.h"
#include "hd_ps_soft_tint.h"

/* Virtual Families 1 has no debug or test build of the renderer: none of VV's debug code is compiled. */
#define HD_DEBUG 0

/* ---- the game (Virtual Families 1.01.00) ------------------------------------------------------------------------- */

#define HD_GFX_TARGET 0x30          /* gfx: the surface draws go into (the screen) */
#define HD_GFX_W 0x08               /* gfx: the logical width and height */
#define HD_GFX_H 0x0C
#define HD_GFX_CLIP 0x60            /* gfx: the clip rectangle x1, y1, x2, y2 */

typedef struct {
    unsigned int va;
    unsigned char len;
    unsigned char bytes[10];
} hd_site;

/* The entries hooked, with their first whole instructions (checked, then copied to the trampolines).  Virtual
   Families 1's own routines (the same LDW engine as A New Home's, recompiled: the same arguments, offsets and returns,
   found by matching each routine's instructions with A New Home's).  HD_GLINE is Virtual Families 1's alone: a line
   whose alpha runs from one end's to the other's (its one caller: 0x4082B0, from 0x491D9A).  HD_AMASK too: the
   picture's alpha copied from another picture's (ldwImage 0x40B6D0; its one caller, 0x40AD10, is called from the
   light spots' update 0x490C90, which first copies the screen under each spot into its picture, 0x4045C0). */
enum { HD_LOAD, HD_EX, HD_TINT, HD_RECT, HD_LINE, HD_FONT, HD_GLINE, HD_AMASK, HD_SITES };
static const hd_site HD_VF1[HD_SITES] = {
    {0x40B350, 6, {0x81, 0xEC, 0x40, 0x01, 0x00, 0x00}},                           /* sub esp,140h */
    {0x404C30, 5, {0x83, 0xEC, 0x5C, 0xD9, 0xEE}},                                 /* sub esp,5Ch; fldz */
    {0x408EC0, 6, {0x83, 0xEC, 0x34, 0x53, 0x8B, 0xD9}},                           /* sub esp,34h; push ebx; mov ebx,ecx */
    {0x403B40, 5, {0x83, 0xEC, 0x14, 0x55, 0x56}},                                 /* sub esp,14h; push ebp; push esi */
    {0x403DD0, 7, {0x83, 0xEC, 0x18, 0x8B, 0x44, 0x24, 0x24}},                     /* sub esp,18h; mov eax,[esp+24h] */
    {0x402940, 6, {0x83, 0xEC, 0x0C, 0x56, 0x8B, 0xF1}},                           /* sub esp,0Ch; push esi; mov esi,ecx */
    {0x404200, 7, {0x83, 0xEC, 0x1C, 0x8B, 0x44, 0x24, 0x20}},                     /* sub esp,1Ch; mov eax,[esp+20h] */
    {0x40B6D0, 7, {0x83, 0xEC, 0x08, 0x80, 0x79, 0x04, 0x00}},                     /* sub esp,8; cmp byte [ecx+4],0 */
};
/* Callers of SDL_CreateRGBSurface, by their return address: the screen (ldwGame's window setup 0x408460, which runs
   before HD starts: the screen is found by its pixels, hd_target), the loader's stand-in for a missing picture
   (0x40B350). */
#define HD_SCREEN_MAKER_LO 0x408460u
#define HD_SCREEN_MAKER_HI 0x408680u
#define HD_LOADER_LO 0x40B350u
#define HD_LOADER_HI 0x40B5A0u

/* SDL 2.0.3's SDL_Surface (32-bit) and SDL_PixelFormat. */
#define HD_S_FORMAT(s) (*(const unsigned int *const *)((const unsigned char *)(s) + 4))
#define HD_S_W(s) (*(const int *)((const unsigned char *)(s) + 8))
#define HD_S_H(s) (*(const int *)((const unsigned char *)(s) + 12))
#define HD_S_PITCH(s) (*(const int *)((const unsigned char *)(s) + 16))
#define HD_S_PIXELS(s) (*(void *const *)((const unsigned char *)(s) + 20))
#define HD_S_CLIP(s) ((const int *)((const unsigned char *)(s) + 36))
#define HD_PIXELFORMAT_ARGB8888 0x16362004u
#define HD_PIXELFORMAT_RGB888 0x16161804u
#define HD_PIXELFORMAT_ABGR8888 0x16762004u   /* Virtual Families 1's letter sheets and pages (vf1text.dll) */

/* ---- settings and state -------------------------------------------------------------------------------------------- */

static int hd_scale;                 /* 0 off; 1 the 1x reference (debug builds); 2, 4: K screen pixels a logical one */
static unsigned int hd_budget_mb = 512;
static int hd_budget_auto;           /* no HDBudgetMB: the whole installed set, when the card has room (hd_fit_budget) */
static unsigned int hd_set_mb;       /* the installed HD art's textures, all loaded at once */
static int hd_hooked, hd_failed;
static hd_registry hd_reg;
static hd_surf *hd_screen;           /* the SCREEN record */
static int hd_suppress;              /* inside a draw that records itself: its inner draws are not recorded again */
static int hd_in_load, hd_load_stand_in;
static const void *hd_frame_pixels;  /* the game's finished picture this frame (its screen's pixels) */
static int hd_frame_pitch;

static struct {
    int(__cdecl *get_blend)(void *, int *);
    int(__cdecl *get_alpha_mod)(void *, unsigned char *);
    int(__cdecl *get_color_mod)(void *, unsigned char *, unsigned char *, unsigned char *);
} hd_sdl;

/* ---- commands ------------------------------------------------------------------------------------------------------ */

enum { HD_OP_DRAW = 1, HD_OP_BOX, HD_OP_FILL, HD_OP_POINTS, HD_OP_INIT };
/* COPY: SDL's NONE and opaque fills; SDL: SDL's BLEND; RGB: the Ex blitter's blend exactly (ps_ex and ps_box, ONE /
   INVSRCALPHA, color only); TRUNC: the game's
   truncating blends (the source's term premultiplied the game's way, ONE / INVSRCALPHA, color only). */
enum { HD_BLEND_COPY = 0, HD_BLEND_SDL, HD_BLEND_RGB, HD_BLEND_TRUNC, HD_BLEND_SDL_PIXEL, HD_BLEND_ALPHA };
/* SDL_PIXEL: SDL's per-pixel-alpha blit exactly (ps_sdl): ONE / INVSRCALPHA, every channel.  ALPHA (Virtual Families
   1's HD_AMASK): the source's alpha written over the target's, its color left as it is. */
enum { HD_PS_TEX = 0, HD_PS_TINT };

typedef struct {
    unsigned char op, blend, filter, ps;   /* ps: HD_OP_DRAW's pixel shader */
    hd_surf *target, *src;
    hd_rect dst, srect;              /* logical pixels */
    D3DCOLOR mod, tint;              /* see hd_shaders.hlsl */
    int first, count;                /* HD_OP_POINTS: pixels in hd_pts */
    IDirect3DTexture9 *snap;         /* HD_OP_INIT: the surface's pixels when it became a target (released after) */
    const void *site;                /* the game's call site (for the debug build's report) */
} hd_cmd;

static hd_cmd *hd_cmds;
static int hd_ncmds, hd_capcmds;
static int *hd_pts;                  /* x, y pairs */
static int hd_npts, hd_cappts;
#define HD_MAX_CMDS 400000           /* frames are never drawn without a present; this only bounds memory */

/* ---- the device ------------------------------------------------------------------------------------------------------ */

typedef HRESULT(WINAPI *hd_create9ex_fn)(UINT, IDirect3D9Ex **);
static IDirect3D9Ex *hd_d3d;
static IDirect3DDevice9Ex *hd_dev;
static D3DPRESENT_PARAMETERS hd_pp;
static IDirect3DVertexShader9 *hd_vs;
static IDirect3DPixelShader9 *hd_ps_tex, *hd_ps_color, *hd_ps_box, *hd_ps_tint, *hd_ps_sdl, *hd_ps_ex;
static IDirect3DPixelShader9 *hd_ps_derive;   /* Virtual Families 1's own (a toned row's HD art) */
static IDirect3DPixelShader9 *hd_ps_soft_tex, *hd_ps_soft_sdl, *hd_ps_soft_ex, *hd_ps_soft_tint;   /* 1x pictures enlarged */
/* The filter on the HD picture: the picture kit's own fit shaders (sharp_picture.hlsl), on this device. */
static IDirect3DVertexShader9 *hd_fit_vs;
static IDirect3DPixelShader9 *hd_fit_rows, *hd_fit_columns, *hd_fit_sharp;
static IDirect3DTexture9 *hd_fit_mid;
static int hd_fit_mid_w, hd_fit_mid_h;
/* The span table (ps_box, sampler 1): G32R32F, HD_SPANS_W x HD_SPANS_H, rows filled per frame.  Two rows a scaled
   draw, so one upload holds 512 scaled draws (New Believers' Overview Map makes over 200); draws of the same
   rectangles share their two rows (hd_span_find).  A frame that makes more grows its rows and the replay moves the
   GPU window to each draw's pair (hd_span_window_base): no scaled draw is ever left out. */
#define HD_SPANS_W 1024
#define HD_SPANS_H 1024
static IDirect3DTexture9 *hd_spans_tex;
static float *hd_spans;             /* the frame's rows: HD_SPANS_W (first, last) pairs each */
static int hd_nspan_rows, hd_capspan_rows;
static int (*hd_span_keys)[6];      /* each row pair's src x, w, dst w, src y, h, dst h */
static int hd_span_base = -1;       /* the frame's row in the GPU table's first row (-1: none uploaded) */
static int hd_span_starts[HD_SPANS_W], hd_span_ends[HD_SPANS_W];
static IDirect3DVertexDeclaration9 *hd_decl;
static unsigned int hd_max_tex = 2048;
static int hd_uploads;               /* textures uploaded this frame */

typedef struct {
    float x, y, u, v;
    D3DCOLOR mod, tint;
    float box[4];
    float dk[4];
} hd_vertex;

static const D3DVERTEXELEMENT9 HD_DECL[] = {
    {0, 0, D3DDECLTYPE_FLOAT2, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0},
    {0, 8, D3DDECLTYPE_FLOAT2, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 0},
    {0, 16, D3DDECLTYPE_D3DCOLOR, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_COLOR, 0},
    {0, 20, D3DDECLTYPE_D3DCOLOR, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_COLOR, 1},
    {0, 24, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 1},
    {0, 40, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 2},
    D3DDECL_END()};

#define HD_NOTE(...) ((void)0)
#define HD_COUNT(what) ((void)0)
#define HD_PERF_MARK(v) ((void)0)
#define HD_PERF_ADD(field, v) ((void)0)

/* ---- the log ------------------------------------------------------------------------------------------------------ */

/* "HD Graphics Log.txt" beside the DLL (started fresh each session, 200 lines at most): how HD started, which art it
   could not load and why, when the graphics memory budget made it release pictures, and why HD stopped.  Written
   only when one of those happens (never per frame).  The file stays open for the session: opening and closing it
   for a line can take 10-200 ms (the file is scanned on close), and a picture's load can log. */
static int hd_log_lines = -1;
static HANDLE hd_log_file = INVALID_HANDLE_VALUE;

static void hd_log(const char *fmt, ...) {
    wchar_t path[VVFP_PATCHER_FILES_PATH_CAP];
    char text[1100];
    HANDLE f;
    DWORD wrote;
    SYSTEMTIME now;
    va_list args;
    int len;
    if (hd_log_lines >= 200) return;
    if (hd_log_file == INVALID_HANDLE_VALUE) {
        if (vvfp_patcher_file_path_w(path, VVFP_PATCHER_FILES_PATH_CAP, "HD Graphics Log.txt") == 0) return;
        hd_log_file = CreateFileW(path, FILE_APPEND_DATA | (hd_log_lines < 0 ? GENERIC_WRITE : 0),
                                  FILE_SHARE_READ | FILE_SHARE_DELETE, NULL,
                                  hd_log_lines < 0 ? CREATE_ALWAYS : OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (hd_log_file == INVALID_HANDLE_VALUE) return;
    }
    f = hd_log_file;
    if (hd_log_lines < 0) hd_log_lines = 0;
    ++hd_log_lines;
    GetLocalTime(&now);
    len = wsprintfA(text, "%04u-%02u-%02u %02u:%02u:%02u  ", now.wYear, now.wMonth, now.wDay, now.wHour, now.wMinute,
                    now.wSecond);
    va_start(args, fmt);
    len += wvsprintfA(text + len, fmt, args);   /* the callers' text stays far under wvsprintfA's 1024 */
    va_end(args);
    text[len++] = '\r';
    text[len++] = '\n';
    SetFilePointer(f, 0, NULL, FILE_END);
    WriteFile(f, text, (DWORD)len, &wrote, NULL);
}

/* ---- the registry's GPU side ----------------------------------------------------------------------------------------- */

static void hd_art_tiles_free(void *tiles);

static void hd_release_surf(hd_surf *s) {
    if (s->tiles != NULL) {   /* tiled HD art: every tile (tex is the first tile's) */
        hd_art_tiles_free(s->tiles);
        s->tiles = NULL;
    } else if (s->tex != NULL) {
        IUnknown_Release((IUnknown *)s->tex);
    }
    s->tex = NULL;
}

static int hd_on(void) {
    return hd_hooked && !hd_failed && hd_scale > 0;
}

/* HD stops for the session: every GPU object goes; the hooks stay and pass every call straight on. */
static void hd_jobs_stop(void);
static void hd_art_retire_sweep(int all);

static void hd_stop(const char *why) {
    int i;
    (void)why;
    HD_NOTE("HD stopped: %s", why);
    hd_log("HD Graphics stopped for this session: %s. The AI 4K Filter draws the game instead.", why);
    hd_failed = 1;
    hd_jobs_stop();
    for (i = 0; i < hd_ncmds; ++i) {
        if (hd_cmds[i].snap != NULL) IDirect3DTexture9_Release(hd_cmds[i].snap);
    }
    hd_ncmds = hd_npts = hd_nspan_rows = 0;
    hd_reg_clear(&hd_reg);
    hd_art_retire_sweep(1);
    hd_screen = NULL;
    SP_RELEASE(hd_fit_mid);
    SP_RELEASE(hd_fit_sharp);
    SP_RELEASE(hd_fit_columns);
    SP_RELEASE(hd_fit_rows);
    SP_RELEASE(hd_fit_vs);
    SP_RELEASE(hd_decl);
    SP_RELEASE(hd_ps_ex);
    SP_RELEASE(hd_ps_sdl);
    SP_RELEASE(hd_ps_derive);
    SP_RELEASE(hd_ps_soft_tint);
    SP_RELEASE(hd_ps_soft_ex);
    SP_RELEASE(hd_ps_soft_sdl);
    SP_RELEASE(hd_ps_soft_tex);
    SP_RELEASE(hd_ps_tint);
    SP_RELEASE(hd_spans_tex);
    SP_RELEASE(hd_ps_box);
    SP_RELEASE(hd_ps_color);
    SP_RELEASE(hd_ps_tex);
    SP_RELEASE(hd_vs);
    SP_RELEASE(hd_dev);
    SP_RELEASE(hd_d3d);
}

static hd_create9ex_fn hd_create9ex(void) {
    static hd_create9ex_fn create9ex;
    if (create9ex == NULL) {
        /* the system's own d3d9.dll: the one already loaded (SDL's renderer loads it), else from System32 only */
        HMODULE d3d9 = GetModuleHandleW(L"d3d9.dll");
        if (d3d9 == NULL) d3d9 = LoadLibraryExW(L"d3d9.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
        create9ex = d3d9 != NULL ? (hd_create9ex_fn)GetProcAddress(d3d9, "Direct3DCreate9Ex") : NULL;
    }
    return create9ex;
}

/* The card's largest picture, asked before the art's index is read (hd_art_open refuses a tile over it): the device
   is made later, and until then the smallest one any card has (2048) kept two of the game's fonts, whose tiles are
   wider, at their original art. */
static void hd_ask_max_tex(void) {
    hd_create9ex_fn create9ex = hd_create9ex();
    IDirect3D9Ex *d3d = NULL;
    D3DCAPS9 caps;
    if (create9ex == NULL || FAILED(create9ex(D3D_SDK_VERSION, &d3d))) return;
    if (SUCCEEDED(IDirect3D9Ex_GetDeviceCaps(d3d, D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, &caps)) &&
        caps.MaxTextureWidth >= hd_max_tex && caps.MaxTextureHeight >= hd_max_tex) {
        hd_max_tex = caps.MaxTextureWidth < caps.MaxTextureHeight ? caps.MaxTextureWidth : caps.MaxTextureHeight;
    }
    IDirect3D9Ex_Release(d3d);
}

static int hd_make_device(int cw, int ch) {
    hd_create9ex_fn create9ex = hd_create9ex();
    D3DCAPS9 caps;
    IDirect3DDevice9 *dev;
    if (create9ex == NULL || FAILED(create9ex(D3D_SDK_VERSION, &hd_d3d))) return 0;
    if (FAILED(IDirect3D9Ex_GetDeviceCaps(hd_d3d, D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, &caps)) ||
        caps.PixelShaderVersion < D3DPS_VERSION(3, 0) || caps.VertexShaderVersion < D3DVS_VERSION(3, 0) ||
        caps.MaxTextureWidth < (DWORD)(SP_FRAME_W * hd_scale) || caps.MaxTextureHeight < (DWORD)(SP_FRAME_H * hd_scale)) {
        return 0;
    }
    hd_max_tex = caps.MaxTextureWidth < caps.MaxTextureHeight ? caps.MaxTextureWidth : caps.MaxTextureHeight;
    memset(&hd_pp, 0, sizeof hd_pp);
    hd_pp.Windowed = TRUE;
    hd_pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    hd_pp.BackBufferFormat = D3DFMT_X8R8G8B8;
    hd_pp.BackBufferWidth = cw;
    hd_pp.BackBufferHeight = ch;
    hd_pp.BackBufferCount = 1;
    hd_pp.hDeviceWindow = g_hwnd;
    hd_pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
    /* FPU_PRESERVE: the game's floating point keeps its precision */
    if (FAILED(IDirect3D9Ex_CreateDeviceEx(hd_d3d, D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, g_hwnd,
                                           D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_FPU_PRESERVE, &hd_pp, NULL,
                                           &hd_dev))) {
        return 0;
    }
    dev = (IDirect3DDevice9 *)hd_dev;
    /* Virtual Families 1's own (toned rows' HD art): without it those rows keep their own pixels */
    if (FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_derive, &hd_ps_derive))) {
        hd_ps_derive = NULL;
    }
    return SUCCEEDED(IDirect3DDevice9_CreateVertexShader(dev, (const DWORD *)g_hd_vs_draw, &hd_vs)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_soft_tex, &hd_ps_soft_tex)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_soft_sdl, &hd_ps_soft_sdl)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_soft_ex, &hd_ps_soft_ex)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_soft_tint, &hd_ps_soft_tint)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_tex, &hd_ps_tex)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_color, &hd_ps_color)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_box, &hd_ps_box)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_tint, &hd_ps_tint)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_sdl, &hd_ps_sdl)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_hd_ps_ex, &hd_ps_ex)) &&
           SUCCEEDED(IDirect3DDevice9_CreateTexture(dev, HD_SPANS_W, HD_SPANS_H, 1, D3DUSAGE_DYNAMIC, D3DFMT_G32R32F,
                                                    D3DPOOL_DEFAULT, &hd_spans_tex, NULL)) &&
           SUCCEEDED(IDirect3DDevice9_CreateVertexDeclaration(dev, HD_DECL, &hd_decl)) &&
           SUCCEEDED(IDirect3DDevice9_CreateVertexShader(dev, (const DWORD *)g_sp_vs_quad, &hd_fit_vs)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_sp_fit_rows, &hd_fit_rows)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_sp_fit_columns, &hd_fit_columns)) &&
           SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_sp_pixel_sharp, &hd_fit_sharp));
}

/* No HDBudgetMB set: the budget holds the whole installed set, with room for the screens, toned rows and letter pages
   beside it, when that fits in three quarters of the card's texture memory, so no picture is released and loaded
   again in play.  Else the fixed budget (1024 MB at 4x, else 512).  Once, when the device is first made (Virtual
   Families 1's own rule, which VV adopted). */
static void hd_fit_budget(void) {
    static int done;
    unsigned int avail, need;
    if (done || !hd_budget_auto || hd_set_mb == 0 || hd_dev == NULL) return;
    done = 1;
    avail = IDirect3DDevice9_GetAvailableTextureMem((IDirect3DDevice9 *)hd_dev) >> 20;
    need = hd_set_mb + 512;
    if (need > hd_budget_mb && need <= avail / 4 * 3) {
        hd_budget_mb = need;
        hd_log("Graphics memory budget %u MB: the whole HD set (%u MB) stays loaded (the card has %u MB).", need,
               hd_set_mb, avail);
    } else if (need > hd_budget_mb) {
        hd_log("Graphics memory budget %u MB: the whole HD set (%u MB) does not fit in the card's %u MB, so pictures "
               "not drawn lately are released and load again when drawn.", hd_budget_mb, hd_set_mb, avail);
    }
}

/* The device, made at the first need (the window exists before the game's first draw).  0: HD cannot run. */
static int hd_device(void) {
    int cw, ch;
    if (hd_dev != NULL) return 1;
    if (hd_failed || g_hwnd == NULL || !sp_client(&cw, &ch)) return 0;
    if (!hd_make_device(cw, ch)) {
        hd_stop("no Direct3D 9Ex device with shader model 3 for this window");
        return 0;
    }
    hd_fit_budget();
    return 1;
}

/* A render target of the record's logical size times K, cleared to transparent black (a new SDL surface's own
   pixels). */
static int hd_make_target(hd_surf *s) {
    IDirect3DTexture9 *t = NULL;
    IDirect3DSurface9 *level = NULL;
    int k = hd_scale, w = s->w * k, h = s->h * k;
    if (w <= 0 || h <= 0 || (unsigned int)w > hd_max_tex || (unsigned int)h > hd_max_tex ||
        FAILED(IDirect3DDevice9_CreateTexture((IDirect3DDevice9 *)hd_dev, w, h, 1, D3DUSAGE_RENDERTARGET,
                                              D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &t, NULL))) {
        return 0;
    }
    if (SUCCEEDED(IDirect3DTexture9_GetSurfaceLevel(t, 0, &level))) {
        IDirect3DDevice9_ColorFill((IDirect3DDevice9 *)hd_dev, level, NULL, D3DCOLOR_ARGB(0, 0, 0, 0));
        IDirect3DSurface9_Release(level);
    }
    s->tex = t;
    s->is_target = 1;
    s->tex_w = w;
    s->tex_h = h;
    s->tex_k = k;
    hd_reg_has_tex(&hd_reg, s, (unsigned int)(w * h * 4));
    return 1;
}

/* A dynamic texture holding the surface's pixels as they are now (ARGB8888, or RGB888 shown opaque).  NULL: none. */
static IDirect3DTexture9 *hd_upload_pixels(const void *surface) {
    IDirect3DTexture9 *t = NULL;
    D3DLOCKED_RECT locked;
    const unsigned int *format = HD_S_FORMAT(surface);
    int w = HD_S_W(surface), h = HD_S_H(surface), pitch = HD_S_PITCH(surface), y, opaque, swap = 0;
    const unsigned char *pixels = (const unsigned char *)HD_S_PIXELS(surface);
    if (format == NULL || pixels == NULL || w <= 0 || h <= 0 || (unsigned int)w > hd_max_tex ||
        (unsigned int)h > hd_max_tex) {
        return NULL;
    }
    if (*format == HD_PIXELFORMAT_ARGB8888) {
        opaque = 0;
    } else if (*format == HD_PIXELFORMAT_ABGR8888) {
        /* Virtual Families 1: Render Unicode with In-Game Fonts' letter sheets and pages (RGBA in memory, as
           SDL_image loads a PNG): red and blue swapped into the texture's order */
        opaque = 0;
        swap = 1;
    } else if (*format == HD_PIXELFORMAT_RGB888) {
        opaque = 1;
    } else {
        HD_NOTE("a surface %p in pixel format %08X: not drawn", surface, *format);
        return NULL;
    }
    if (FAILED(IDirect3DDevice9_CreateTexture((IDirect3DDevice9 *)hd_dev, w, h, 1, D3DUSAGE_DYNAMIC,
                                              opaque ? D3DFMT_X8R8G8B8 : D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &t, NULL))) {
        return NULL;
    }
    if (FAILED(IDirect3DTexture9_LockRect(t, 0, &locked, NULL, D3DLOCK_DISCARD))) {
        IDirect3DTexture9_Release(t);
        return NULL;
    }
    for (y = 0; y < h; ++y) {
        unsigned char *out = (unsigned char *)locked.pBits + (size_t)y * locked.Pitch;
        const unsigned char *in = pixels + (size_t)y * pitch;
        if (swap) {
            int i;
            for (i = 0; i < w; ++i) {
                unsigned int p = ((const unsigned int *)in)[i];
                ((unsigned int *)out)[i] = (p & 0xFF00FF00u) | ((p & 0xFFu) << 16) | ((p >> 16) & 0xFFu);
            }
        } else {
            memcpy(out, in, (size_t)w * 4);
        }
    }
    IDirect3DTexture9_UnlockRect(t, 0);
    ++hd_uploads;
    HD_COUNT(uploads);
    return t;
}

static void hd_quad(float x0, float y0, float x1, float y1, float u0, float v0, float u1, float v1, D3DCOLOR mod,
                    D3DCOLOR tint, const float box[4], const float dk[4]);
static void hd_set_source(IDirect3DPixelShader9 *ps, IDirect3DTexture9 *tex, int tex_w, int tex_h, int filter);
#include "hd_art.h"

/* hd_art_upload; debug builds also count its time toward the frame's (hd_perf). */
static int hd_art_upload_timed(hd_surf *s) {
#if HD_DEBUG
    int made;
    HD_PERF_T0;
    made = hd_art_upload(s);
    HD_PERF_T1;
    return made;
#else
    return hd_art_upload(s);
#endif
}

/* One of the game's own big pictures (the sheets of bodies: 2912 x 4550, 50 MB) as a texture, copied to the graphics
   card in bands.  hd_upload_pixels writes through a dynamic texture, which needs the whole picture's size in one piece
   of the game's 2 GB of addresses; with none that long its Lock fails, and the picture was not drawn at all: people were
   only a head (the owner, 2026-12-28).  This needs no piece longer than a band, and when the card is full the pictures
   not drawn this frame make room (hd_art_create).  NULL: not made. */
#define HD_BIG_PICTURE_BYTES (4u << 20)
static IDirect3DTexture9 *hd_upload_bands(const void *surface) {
    const unsigned int *format = HD_S_FORMAT(surface);
    const unsigned char *pixels = (const unsigned char *)HD_S_PIXELS(surface);
    int w = HD_S_W(surface), h = HD_S_H(surface), pitch = HD_S_PITCH(surface), y, n, band;
    IDirect3DTexture9 *t;
    D3DFORMAT made;
    if (format == NULL || pixels == NULL || w <= 0 || h <= 0 || (unsigned int)w > hd_max_tex ||
        (unsigned int)h > hd_max_tex) {
        return NULL;
    }
    if (*format == HD_PIXELFORMAT_ARGB8888) made = D3DFMT_A8R8G8B8;
    else if (*format == HD_PIXELFORMAT_RGB888) made = D3DFMT_X8R8G8B8;
    else return NULL;
    if ((t = hd_art_create(w, h, made)) == NULL) return NULL;
    band = (int)(HD_UPLOAD_BAND_BYTES / ((unsigned int)w * 4));
    if (band < 1) band = 1;
    for (y = 0; y < h; y += n) {
        n = h - y < band ? h - y : band;
        if (!hd_art_fill(t, w, made, pixels, pitch, y, n)) {
            IDirect3DTexture9_Release(t);
            return NULL;
        }
    }
    ++hd_uploads;
    HD_COUNT(uploads);
    return t;
}

/* A picture's own pixels as a texture: a big STATIC one in bands, any other (or a big one in another pixel format) at
   once; when that fails, the other way.  A picture that cannot be made is said in the log (20 times at most). */
static IDirect3DTexture9 *hd_upload_picture(const hd_surf *s) {
    int big = s->kind == HD_KIND_STATIC && (unsigned long long)s->w * (unsigned long long)s->h * 4 > HD_BIG_PICTURE_BYTES;
    IDirect3DTexture9 *t = big ? hd_upload_bands(s->surface) : hd_upload_pixels(s->surface);
    if (t == NULL) t = big ? hd_upload_pixels(s->surface) : hd_upload_bands(s->surface);
    if (t == NULL) {
        static int logged;
        if (logged < 20) {
            ++logged;
            hd_log("No memory to draw a %d x %d picture (%s); it is tried again at its next draw.", s->w, s->h, s->name);
        }
    }
    return t;
}

/* The record's texture for drawing FROM it this frame (made at its first draw; a TEMP's pixels again each frame it is
   drawn).  0: nothing to draw from. */
static int hd_extra_ready(hd_surf *s);
static int hd_source_ready(hd_surf *s) {
    if (s->is_target) return s->tex != NULL;
    /* Virtual Families 1's pictures made while the game runs, with HD art of their own (hd_extras) */
    if (s->kind == HD_KIND_STATIC && s->art < 0 && hd_scale > 1 && hd_extra_ready(s)) return 1;
    if (s->kind == HD_KIND_TEMP && s->tex != NULL && s->uploaded_frame != hd_reg.frame) {
        hd_reg_drop_tex(&hd_reg, s);
    }
    /* the HD art, once loaded in the background; until then (and for good when it has none) the game's own picture */
    if ((s->tex == NULL || s->tex_k == 1) && hd_scale > 1 && s->kind == HD_KIND_STATIC && s->art >= 0 &&
        hd_art_upload_timed(s)) {
        s->uploaded_frame = hd_reg.frame;
#if HD_DEBUG
        hd_dbg_uploaded(s);
#endif
        return 1;
    }
    if (s->tex == NULL) {
        IDirect3DTexture9 *t = hd_upload_picture(s);
        if (t == NULL) return 0;
        s->tex = t;
        s->tex_w = s->w;
        s->tex_h = s->h;
        s->tex_k = 1;   /* the 1x art (Phase 3); Phase 4 loads the packaged 2x / 4x art here */
        s->uploaded_frame = hd_reg.frame;
        hd_reg_has_tex(&hd_reg, s, (unsigned int)(s->w * s->h * 4));
#if HD_DEBUG
        hd_dbg_uploaded(s);
#endif
    }
    return 1;
}

/* ---- recording ---------------------------------------------------------------------------------------------------- */

/* A blended fill's color as the game computes its source term: (A * c) >> 8 a channel, alpha A. */
static D3DCOLOR hd_premul(int A, int r, int g, int b) {
    return D3DCOLOR_ARGB(A, (A * r) >> 8, (A * g) >> 8, (A * b) >> 8);
}

/* Two span table rows (columns, then rows) for a scaled draw of src into dst (logical): the game's own boxes
   (hd_span_row); a pair made earlier this frame for the same rectangles is used again.  The rows grow as the frame
   needs (never capped).  -1 only when memory runs out or the draw is wider than the table (wider than any screen). */
static int hd_span_rows(const hd_rect *src, const hd_rect *dst) {
    int row = hd_nspan_rows, pair;
    const int key[6] = {src->x, src->w, dst->w, src->y, src->h, dst->h};
    if (dst->w > HD_SPANS_W || dst->h > HD_SPANS_W) return -1;
    pair = hd_span_find((const int(*)[6])hd_span_keys, row / 2, HD_SPANS_H / 2, key);
    if (pair >= 0) return 2 * pair;
    if (row + 2 > hd_capspan_rows) {
        int cap = hd_capspan_rows ? hd_capspan_rows * 2 : HD_SPANS_H;
        float *rows = (float *)realloc(hd_spans, (size_t)HD_SPANS_W * cap * 2 * sizeof *rows);
        int(*keys)[6];
        if (rows == NULL) return -1;
        hd_spans = rows;
        keys = (int(*)[6])realloc(hd_span_keys, (size_t)(cap / 2) * sizeof *keys);
        if (keys == NULL) return -1;
        hd_span_keys = keys;
        hd_capspan_rows = cap;
    }
    hd_span_row(src->x, src->w, dst->w, hd_spans + (size_t)row * HD_SPANS_W * 2, hd_span_starts, hd_span_ends);
    hd_span_row(src->y, src->h, dst->h, hd_spans + (size_t)(row + 1) * HD_SPANS_W * 2, hd_span_starts, hd_span_ends);
    memcpy(hd_span_keys[row / 2], key, sizeof key);
    hd_nspan_rows += 2;
    return row;
}

/* The frame's rows from `base` (as many as the GPU table holds) into it; hd_span_base says which.  0: the lock
   failed. */
static int hd_span_upload(int base) {
    D3DLOCKED_RECT locked;
    int y, n = hd_nspan_rows - base < HD_SPANS_H ? hd_nspan_rows - base : HD_SPANS_H;
    if (FAILED(IDirect3DTexture9_LockRect(hd_spans_tex, 0, &locked, NULL, D3DLOCK_DISCARD))) return 0;
    for (y = 0; y < n; ++y) {
        memcpy((unsigned char *)locked.pBits + (size_t)y * locked.Pitch,
               hd_spans + (size_t)(base + y) * HD_SPANS_W * 2, (size_t)HD_SPANS_W * 2 * sizeof *hd_spans);
    }
    IDirect3DTexture9_UnlockRect(hd_spans_tex, 0);
    hd_span_base = base;
    return 1;
}

static int hd_recording(void) {
    return hd_hooked && !hd_failed && hd_scale > 0 && hd_suppress == 0;
}

static hd_cmd *hd_push(int op, hd_surf *target, const void *site) {
    hd_cmd *c;
    if (hd_ncmds >= hd_capcmds) {
        int cap = hd_capcmds ? hd_capcmds * 2 : 4096;
        hd_cmd *grown;
        if (cap > HD_MAX_CMDS) return NULL;
        grown = (hd_cmd *)realloc(hd_cmds, (size_t)cap * sizeof *grown);
        if (grown == NULL) return NULL;
        hd_cmds = grown;
        hd_capcmds = cap;
    }
    c = &hd_cmds[hd_ncmds++];
    memset(c, 0, sizeof *c);
    c->op = (unsigned char)op;
    c->target = target;
    c->site = site;
    c->mod = 0xFFFFFFFFu;
    hd_reg_touch(&hd_reg, target);
    return c;
}

/* The record for a surface the game draws FROM (registered now if the renderer never met it: a TEMP). */
static hd_surf *hd_source(const void *surface) {
    hd_surf *s = hd_reg_find(&hd_reg, surface);
    if (s == NULL) {
        s = hd_reg_add(&hd_reg, surface, HD_KIND_TEMP, HD_S_W(surface), HD_S_H(surface));
        HD_NOTE("drawn from an unregistered surface %p (%dx%d): a TEMP", surface, HD_S_W(surface), HD_S_H(surface));
    }
    return s;
}

/* The record for the surface the game draws INTO: the screen, else an OFFSCREEN render target (made now; a surface
   that had pixels already starts with them: an INIT command). */
static hd_surf *hd_target(const void *surface, const void *site) {
    hd_surf *s;
    if (!hd_device()) return NULL;
    if (hd_screen != NULL && surface == hd_screen->surface) {
        s = hd_screen;
    } else {
        s = hd_reg_find(&hd_reg, surface);
        /* Virtual Families 1 makes its screen before HD starts (vf1fun.dll starts it from theGame::Init's slot): the
           screen is the surface whose pixels the frame hands SDL.  Met already (drawn into before the first frame was
           handed over: an OFFSCREEN target), it keeps its target and what was drawn into it. */
        if (hd_screen == NULL && hd_frame_pixels != NULL && HD_S_PIXELS(surface) == hd_frame_pixels) {
            if (s != NULL && s->is_target) {
                s->kind = HD_KIND_SCREEN;
            } else {
                s = hd_reg_add(&hd_reg, surface, HD_KIND_SCREEN, HD_S_W(surface), HD_S_H(surface));
            }
            hd_screen = s;
        }
        /* never met: its pixels are whatever the CPU put there (taken below) */
        if (s == NULL) s = hd_reg_add(&hd_reg, surface, HD_KIND_TEMP, HD_S_W(surface), HD_S_H(surface));
        if (s == NULL) return NULL;
    }
    if (!s->is_target) {
        IDirect3DTexture9 *snap = NULL;
        int had = s->kind != HD_KIND_SCREEN;
        hd_reg_drop_tex(&hd_reg, s);
        if (had) {
            HD_NOTE("drawn into %s %p (%dx%d) from %p: now a render target", s->name[0] ? s->name : "a surface",
                    surface, s->w, s->h, site);
            snap = hd_upload_pixels(surface);
            s->kind = HD_KIND_OFFSCREEN;
        }
        if (!hd_make_target(s)) {
            if (snap != NULL) IDirect3DTexture9_Release(snap);
            hd_stop("a render target could not be made");
            return NULL;
        }
        if (snap != NULL) {
            hd_cmd *c = hd_push(HD_OP_INIT, s, site);
            if (c == NULL) {
                IDirect3DTexture9_Release(snap);
                return NULL;
            }
            c->snap = snap;
            c->blend = HD_BLEND_COPY;
            c->dst.w = c->srect.w = s->w;
            c->dst.h = c->srect.h = s->h;
        }
    }
    return s;
}

/* A draw from `src` (a record) into `target`: the source the GPU samples (a font copy draws its font's own texture
   times its color), or NULL. */
static hd_surf *hd_drawn_from(hd_surf *src, hd_surf *target, D3DCOLOR *mod) {
    if (src->kind == HD_KIND_FONT_VARIANT) {
        if (src->parent == NULL || src->parent->dead) {
            src->kind = HD_KIND_TEMP;   /* its font is gone: its own pixels */
        } else {
            *mod = (*mod & 0xFF000000u) | (src->color & 0x00FFFFFFu);
            src = src->parent;
        }
    }
    /* Virtual Families 1 copies the screen into a picture (the light spots, 0x4045C0): the screen's target is sampled
       then, as it stands at that command; never a draw from the surface it draws into */
    if (src == target || (src->kind == HD_KIND_SCREEN && target->kind == HD_KIND_SCREEN)) {
        HD_NOTE("a draw from the surface it draws into (%p): not drawn", src->surface);
        return NULL;
    }
    if (!hd_source_ready(src)) return NULL;
    hd_reg_touch(&hd_reg, src);
    return src;
}

/* The SDL blend of a plain blit from `surface`: its blend mode, alpha mod and color mod. */
static int hd_sdl_blend(void *surface, D3DCOLOR *mod) {
    int mode = 1;
    unsigned char a = 255, r = 255, g = 255, b = 255;
    if (hd_sdl.get_blend != NULL) hd_sdl.get_blend(surface, &mode);
    if (hd_sdl.get_alpha_mod != NULL) hd_sdl.get_alpha_mod(surface, &a);
    if (hd_sdl.get_color_mod != NULL) hd_sdl.get_color_mod(surface, &r, &g, &b);
    *mod = D3DCOLOR_ARGB(a, r, g, b);
    if (mode == 0) return HD_BLEND_COPY;
    if (mode != 1) HD_NOTE("a blit in SDL blend mode %d (drawn as blend)", mode);
    return HD_BLEND_SDL;
}

static void hd_rec_blit(void *src, const hd_rect *srect, void *dst, const hd_rect *drect, const void *site) {
    hd_surf *t = hd_target(dst, site), *s;
    D3DCOLOR mod;
    int blend;
    hd_cmd *c;
    if (t == NULL || (s = hd_source(src)) == NULL) return;
    blend = hd_sdl_blend(src, &mod);
    if ((s = hd_drawn_from(s, t, &mod)) == NULL) return;
    if ((c = hd_push(HD_OP_DRAW, t, site)) == NULL) return;
    c->src = s;
    c->srect = *srect;
    c->dst = *drect;
    c->blend = (unsigned char)(blend == HD_BLEND_SDL && mod == 0xFFFFFFFFu ? HD_BLEND_SDL_PIXEL : blend);
    c->mod = mod;
    HD_COUNT(blits);
}

/* ---- the hooks ------------------------------------------------------------------------------------------------------ */

typedef int(__fastcall *hd_load_fn)(void *, void *, const char *);
typedef void(__fastcall *hd_ex_fn)(void *, void *, void *, int, int, int, int, int, int, float, float, int);
typedef void(__fastcall *hd_tint_fn)(void *, void *, void *, int, int, int, int, int, int, unsigned int, float, float);
typedef void(__fastcall *hd_rect_fn)(void *, void *, int *, float, float, float, float);
typedef void(__fastcall *hd_line_fn)(void *, void *, int, int, int, int, float, float, float, float);
typedef void(__fastcall *hd_gline_fn)(void *, void *, int, int, int, int, unsigned int, float, float);
typedef void *(__fastcall *hd_font_fn)(void *, void *, unsigned int);
typedef int(__cdecl *hd_blit_fn)(void *, int *, void *, int *);
typedef void(__cdecl *hd_free_fn)(void *);
typedef void *(__cdecl *hd_create_fn)(unsigned int, int, int, int, unsigned int, unsigned int, unsigned int,
                                       unsigned int);
typedef void *(__cdecl *hd_convert_fn)(void *, const void *, unsigned int);
static hd_load_fn hd_load_orig;
static hd_ex_fn hd_ex_orig;
static hd_tint_fn hd_tint_orig;
static hd_rect_fn hd_rect_orig;
static hd_line_fn hd_line_orig;
static hd_gline_fn hd_gline_orig;
typedef void(__fastcall *hd_amask_fn)(void *, void *, void *, int, int, const int *);
static hd_amask_fn hd_amask_orig;
static hd_font_fn hd_font_orig;
static hd_blit_fn hd_blit_next;
static hd_free_fn hd_free_next;
static hd_create_fn hd_create_next;
static hd_convert_fn hd_convert_next;

static void hd_gfx_clip(const void *gfx, hd_clip *c) {
    const int *r = (const int *)((const unsigned char *)gfx + HD_GFX_CLIP);
    c->x1 = r[0];
    c->y1 = r[1];
    c->x2 = r[2];
    c->y2 = r[3];
}

static void *hd_gfx_target(const void *gfx) {
    return *(void *const *)((const unsigned char *)gfx + HD_GFX_TARGET);
}

/* H1: the picture loader (thiscall: image object, name; ret 4).  The image's surface is a STATIC picture. */
static int __fastcall hd_load(void *image, void *edx, const char *name) {
    int result;
    ++hd_in_load;
    hd_load_stand_in = 0;
    result = hd_load_orig(image, edx, name);
    --hd_in_load;
    if (hd_hooked && !hd_failed) {
        __try {
            void *surface = image != NULL ? *(void **)image : NULL;
            if (surface != NULL) {
                hd_surf *s = hd_reg_add(&hd_reg, surface, hd_load_stand_in ? HD_KIND_PLACEHOLDER : HD_KIND_STATIC,
                                        HD_S_W(surface), HD_S_H(surface));
                if (s != NULL && name != NULL) {
                    lstrcpynA(s->name, name, HD_NAME_CAP);
                    hd_art_prefetch(s);   /* the scene's pictures start decoding as the game loads them */
                }
                HD_COUNT(loads);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    return result;
}

/* H2: the Ex blitter (thiscall: src, x, y, sx1, sy1, sx2, sy2, alpha, scale, centered; ret 28h). */
static void __fastcall hd_ex(void *gfx, void *edx, void *src, int x, int y, int sx1, int sy1, int sx2, int sy2,
                             float alpha, float scale, int centered) {
    if (hd_recording() && gfx != NULL && src != NULL && alpha > 0.0f && scale > 0.0f &&
        !(alpha == 1.0f && scale == 1.0f)) {   /* alpha 1, scale 1: its SDL_UpperBlit, recorded there */
        __try {
            hd_surf *t = hd_target(hd_gfx_target(gfx), _ReturnAddress()), *s;
            D3DCOLOR mod = D3DCOLOR_ARGB(hd_alpha_byte(alpha), 255, 255, 255);
            hd_cmd *c;
            if (t != NULL && (s = hd_source(src)) != NULL && (s = hd_drawn_from(s, t, &mod)) != NULL) {
                if (scale == 1.0f) {   /* alpha only: the source rectangle as given (the callers clipped it) */
                    if (sx2 > sx1 && sy2 > sy1 && (c = hd_push(HD_OP_DRAW, t, _ReturnAddress())) != NULL) {
                        c->src = s;
                        c->srect.x = sx1;
                        c->srect.y = sy1;
                        c->srect.w = sx2 - sx1;
                        c->srect.h = sy2 - sy1;
                        c->dst.x = x;
                        c->dst.y = y;
                        c->dst.w = c->srect.w;
                        c->dst.h = c->srect.h;
                        c->blend = HD_BLEND_RGB;
                        c->mod = mod;
                        HD_COUNT(ex);
                    }
                } else {
                    hd_ex_geom g;
                    const unsigned char *gb = (const unsigned char *)gfx;
                    if (hd_ex_scaled(x, y, sx1, sy1, sx2, sy2, scale, centered & 0xFF, *(const int *)(gb + HD_GFX_W),
                                     *(const int *)(gb + HD_GFX_H), &g) &&
                        (c = hd_push(HD_OP_BOX, t, _ReturnAddress())) != NULL) {
                        c->src = s;
                        c->srect = g.src;
                        c->dst = g.dst;
                        c->first = hd_span_rows(&g.src, &g.dst);
                        if (c->first < 0) {
                            HD_NOTE("a scaled draw from %p: no memory for its spans", _ReturnAddress());
                            c->op = 0;   /* not drawn */
                        }
                        c->blend = HD_BLEND_RGB;
                        c->mod = mod;
                        HD_COUNT(ex_scaled);
                    }
                }
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            hd_stop("an exception while recording the Ex blitter");
        }
    }
    hd_ex_orig(gfx, edx, src, x, y, sx1, sy1, sx2, sy2, alpha, scale, centered);
}

/* H3: the tinted blitter (thiscall: sprite, x, y, sx1, sy1, sx2, sy2, tint RGBA, alpha, scale; ret 28h).  When the
   picture has its hit-test flag and the tint's alpha is not 0, it tints every pixel itself (recorded here; its
   inner draws are not); else it calls the Ex blitter and the rectangle fill, which record themselves. */
static void __fastcall hd_tint(void *gfx, void *edx, void *sprite, int x, int y, int sx1, int sy1, int sx2, int sy2,
                               unsigned int tint, float alpha, float scale) {
    int own = 0;
    if (hd_recording() && gfx != NULL && sprite != NULL) {
        __try {
            const unsigned char *image = *(const unsigned char *const *)((const unsigned char *)sprite + 4);
            if (image != NULL && image[4] != 0 && (tint >> 24) != 0) {
                int s4[4], cx = x, cy = y;
                hd_clip clip;
                own = 1;
                s4[0] = sx1;
                s4[1] = sy1;
                s4[2] = sx2;
                s4[3] = sy2;
                hd_gfx_clip(gfx, &clip);
                if (hd_game_clip(s4, &cx, &cy, &clip)) {
                    void *src = *(void *const *)image;
                    hd_surf *t = hd_target(hd_gfx_target(gfx), _ReturnAddress()), *s;
                    int ta = hd_tint_alpha_byte(alpha);
                    D3DCOLOR mod = D3DCOLOR_ARGB(ta, 255, 255, 255);
                    hd_cmd *c;
                    if (t != NULL && src != NULL && (s = hd_source(src)) != NULL &&
                        (s = hd_drawn_from(s, t, &mod)) != NULL) {
                        hd_rect r;
                        hd_ex_geom g;
                        r.x = s4[0];
                        r.y = s4[1];
                        r.w = s4[2] - s4[0];
                        r.h = s4[3] - s4[1];
                        if (scale < 1.0f) {   /* 0x4068A0: the Ex blitter's scaled body, tinted (not reached in stock) */
                            const unsigned char *gb = (const unsigned char *)gfx;
                            if (hd_ex_scaled(cx, cy, s4[0], s4[1], s4[2], s4[3], scale, 0,
                                             *(const int *)(gb + HD_GFX_W), *(const int *)(gb + HD_GFX_H), &g) &&
                                (c = hd_push(HD_OP_BOX, t, _ReturnAddress())) != NULL) {
                                c->srect = g.src;
                                c->dst = g.dst;
                                c->first = hd_span_rows(&g.src, &g.dst);
                                if (c->first < 0) {
                                    c->op = 0;   /* not drawn */
                                    c = NULL;
                                }
                            } else {
                                c = NULL;
                            }
                        } else if (r.w > 0 && r.h > 0 && (c = hd_push(HD_OP_DRAW, t, _ReturnAddress())) != NULL) {
                            c->srect = r;
                            c->dst.x = cx;
                            c->dst.y = cy;
                            c->dst.w = r.w;
                            c->dst.h = r.h;
                        } else {
                            c = NULL;
                        }
                        if (c != NULL) {
                            c->src = s;
                            c->blend = (unsigned char)(c->op == HD_OP_DRAW ? HD_BLEND_TRUNC : HD_BLEND_RGB);
                            c->ps = HD_PS_TINT;
                            c->mod = mod;
                            c->tint = D3DCOLOR_ARGB(tint >> 24, tint & 0xFF, (tint >> 8) & 0xFF, (tint >> 16) & 0xFF);
                            HD_COUNT(tints);
                        }
                    }
                }
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            hd_stop("an exception while recording the tinted blitter");
            own = 0;
        }
    }
    if (own) ++hd_suppress;
    hd_tint_orig(gfx, edx, sprite, x, y, sx1, sy1, sx2, sy2, tint, alpha, scale);
    if (own) --hd_suppress;
}

/* H4: the rectangle fill (thiscall: int rect[4] (x1, y1, x2, y2; clipped in place), r, g, b, a; ret 14h). */
static void __fastcall hd_rect_hook(void *gfx, void *edx, int *rect, float r, float g, float b, float a) {
    if (hd_recording() && gfx != NULL && rect != NULL) {
        __try {
            int q[4];
            hd_clip clip;
            hd_cmd *c;
            hd_surf *t;
            memcpy(q, rect, sizeof q);
            hd_gfx_clip(gfx, &clip);
            if (hd_rect_clip(q, &clip) && q[2] > q[0] && q[3] > q[1] &&
                (t = hd_target(hd_gfx_target(gfx), _ReturnAddress())) != NULL &&
                (c = hd_push(HD_OP_FILL, t, _ReturnAddress())) != NULL) {
                c->dst.x = q[0];
                c->dst.y = q[1];
                c->dst.w = q[2] - q[0];
                c->dst.h = q[3] - q[1];
                if (a == 1.0f) {   /* SDL_FillRect of MapRGB: opaque, alpha 255 */
                    c->blend = HD_BLEND_COPY;
                    c->mod = D3DCOLOR_ARGB(255, hd_color_byte(r), hd_color_byte(g), hd_color_byte(b));
                } else {           /* blended, the alpha byte left alone */
                    c->blend = HD_BLEND_TRUNC;
                    c->mod = hd_premul(hd_alpha_byte(a), hd_color_byte(r), hd_color_byte(g), hd_color_byte(b));
                }
                HD_COUNT(rects);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            hd_stop("an exception while recording a rectangle");
        }
    }
    hd_rect_orig(gfx, edx, rect, r, g, b, a);
}

static void hd_put_point(void *ctx, int x, int y) {
    (void)ctx;
    if (hd_npts + 2 > hd_cappts) {
        int cap = hd_cappts ? hd_cappts * 2 : 4096;
        int *grown = (int *)realloc(hd_pts, (size_t)cap * sizeof *grown);
        if (grown == NULL) return;
        hd_pts = grown;
        hd_cappts = cap;
    }
    hd_pts[hd_npts++] = x;
    hd_pts[hd_npts++] = y;
}

/* H5: the line (thiscall: x1, y1, x2, y2, r, g, b, a; ret 20h).  A straight line is a rectangle (H4 records it). */
static void __fastcall hd_line(void *gfx, void *edx, int x1, int y1, int x2, int y2, float r, float g, float b,
                               float a) {
    if (hd_recording() && gfx != NULL && hd_line_is_diagonal(x1, y1, x2, y2)) {
        __try {
            hd_clip clip;
            hd_surf *t;
            hd_cmd *c;
            int first = hd_npts, n;
            hd_gfx_clip(gfx, &clip);
            n = hd_line_points(x1, y1, x2, y2, &clip, hd_put_point, NULL);
            if (n > 0 && hd_npts == first + 2 * n && (t = hd_target(hd_gfx_target(gfx), _ReturnAddress())) != NULL &&
                (c = hd_push(HD_OP_POINTS, t, _ReturnAddress())) != NULL) {
                c->first = first;
                c->count = n;
                c->blend = HD_BLEND_TRUNC;   /* always blended, even at alpha 1 */
                c->mod = hd_premul(hd_alpha_byte(a), hd_color_byte(r), hd_color_byte(g), hd_color_byte(b));
                HD_COUNT(lines);
            } else {
                hd_npts = first;
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            hd_stop("an exception while recording a line");
        }
    }
    hd_line_orig(gfx, edx, x1, y1, x2, y2, r, g, b, a);
}

/* H5b: Virtual Families 1's gradient line 0x404200 (thiscall: x1, y1, x2, y2, color 0x00BBGGRR, alpha at the start,
   alpha at the end; ret 1Ch).  Drawn only when both ends are inside the clip (its edges
   included).  Its alphas are the game's (int)(a * 255.0 + 0.5); the first pixel has the start's, then each step adds
   ((|end - start| << 8) / twice the long side), toward the end's (so the alpha goes only halfway: the game's own);
   a pixel's alpha is that sum >> 8.  The walk is Bresenham's, both ends drawn.  Each channel but alpha:
   ((255 - a) * dst >> 8) + (a * src >> 8), HD_BLEND_TRUNC with the color premultiplied the game's way.  A run of
   pixels with one alpha is one command. */
static int hd_gline_alpha(float a) {
    return (int)((double)a * 255.0 + 0.5);
}

static void __fastcall hd_gline(void *gfx, void *edx, int x1, int y1, int x2, int y2, unsigned int color, float a0,
                                float a1) {
    if (hd_recording() && gfx != NULL) {
        __try {
            hd_clip clip;
            hd_surf *t;
            hd_gfx_clip(gfx, &clip);
            if (x1 >= clip.x1 && x1 <= clip.x2 && y1 >= clip.y1 && y1 <= clip.y2 && x2 >= clip.x1 && x2 <= clip.x2 &&
                y2 >= clip.y1 && y2 <= clip.y2 && (x1 != x2 || y1 != y2) &&
                (t = hd_target(hd_gfx_target(gfx), _ReturnAddress())) != NULL) {
                int r = (int)(color & 0xFF), g = (int)((color >> 8) & 0xFF), b = (int)((color >> 16) & 0xFF);
                int A0 = hd_gline_alpha(a0), A1 = hd_gline_alpha(a1);
                int dx = x2 - x1, dy = y2 - y1, sx = dx < 0 ? -1 : 1, sy = dy < 0 ? -1 : 1;
                int ax = (dx < 0 ? -dx : dx) * 2, ay = (dy < 0 ? -dy : dy) * 2;
                int step = ((A1 > A0 ? A1 - A0 : A0 - A1) << 8) / (ax > ay ? ax : ay);
                int acc = A0 << 8, x = x1, y = y1, err, alpha = A0, run = -1;
                hd_cmd *c = NULL;
                if (a1 < a0) step = -step;
                err = ax > ay ? ay - ax / 2 : ax - ay / 2;
                for (;;) {
                    if (alpha != run || c == NULL) {   /* a new alpha: a new command */
                        c = hd_push(HD_OP_POINTS, t, _ReturnAddress());
                        if (c == NULL) break;
                        c->first = hd_npts;
                        c->blend = HD_BLEND_TRUNC;
                        c->mod = hd_premul(alpha < 0 ? 0 : (alpha > 255 ? 255 : alpha), r, g, b);
                        run = alpha;
                    }
                    hd_put_point(NULL, x, y);
                    if (hd_npts != c->first + 2 * (c->count + 1)) {   /* no memory for the point */
                        c->op = 0;
                        break;
                    }
                    ++c->count;
                    if (ax > ay ? x == x2 : y == y2) break;
                    if (ax > ay) {
                        if (err >= 0) {
                            y += sy;
                            err -= ax;
                        }
                        x += sx;
                        err += ay;
                    } else {
                        if (err >= 0) {
                            x += sx;
                            err -= ay;
                        }
                        y += sy;
                        err += ax;
                    }
                    acc += step;
                    alpha = acc >> 8;
                }
                HD_COUNT(lines);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            hd_stop("an exception while recording a gradient line");
        }
    }
    hd_gline_orig(gfx, edx, x1, y1, x2, y2, color, a0, a1);
}

/* H5c: Virtual Families 1's alpha copy 0x40B6D0 (thiscall on the target picture's ldwImageImpl: the source ldwImage,
   x, y, the source rectangle or NULL for the whole; ret 10h).  Each pixel's alpha byte of the target at (x, y) on
   becomes the source's; the color stays.  The width and height are held to the target's room right and down of
   (x, y) (the game's only clip).  Recorded as a draw that writes the alpha alone (HD_BLEND_ALPHA). */
static void __fastcall hd_amask(void *impl, void *edx, void *src, int x, int y, const int *rect) {
    if (hd_recording() && impl != NULL && src != NULL) {
        __try {
            void *target = *(void **)impl;
            void *src_impl = *(void **)((unsigned char *)src + 4);
            void *source = src_impl != NULL ? *(void **)src_impl : NULL;
            if (target != NULL && source != NULL && *((unsigned char *)impl + 4) != 0) {
                int sx = rect != NULL ? rect[0] : 0, sy = rect != NULL ? rect[1] : 0;
                int w = rect != NULL ? rect[2] - rect[0] : HD_S_W(source);
                int h = rect != NULL ? rect[3] - rect[1] : HD_S_H(source);
                if (w > HD_S_W(target) - x) w = HD_S_W(target) - x;
                if (h > HD_S_H(target) - y) h = HD_S_H(target) - y;
                if (w > 0 && h > 0) {
                    hd_surf *t = hd_target(target, _ReturnAddress()), *s;
                    D3DCOLOR mod = 0xFFFFFFFFu;
                    hd_cmd *c;
                    if (t != NULL && (s = hd_source(source)) != NULL && (s = hd_drawn_from(s, t, &mod)) != NULL &&
                        (c = hd_push(HD_OP_DRAW, t, _ReturnAddress())) != NULL) {
                        c->src = s;
                        c->srect.x = sx;
                        c->srect.y = sy;
                        c->srect.w = w;
                        c->srect.h = h;
                        c->dst.x = x;
                        c->dst.y = y;
                        c->dst.w = w;
                        c->dst.h = h;
                        c->blend = HD_BLEND_ALPHA;
                        c->mod = mod;
                    }
                }
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            hd_stop("an exception while recording an alpha copy");
        }
    }
    hd_amask_orig(impl, edx, src, x, y, rect);
}

/* H8: the colored font copy (thiscall: the font, color RGBA; ret 4): white returns the font's own picture; any other
   color a copy, AND the color.  The copy is a FONT_VARIANT: its font's texture times the color. */
static void *__fastcall hd_font(void *font, void *edx, unsigned int color) {
    void *result = hd_font_orig(font, edx, color);
    if (hd_hooked && !hd_failed && result != NULL && font != NULL) {
        __try {
            const void *const *image = *(const void *const *const *)((const unsigned char *)font + 12);
            const void *own = image != NULL ? image[0] : NULL;
            if (own != NULL && result != own) {
                hd_surf *v = hd_reg_find(&hd_reg, result);
                if (v == NULL) v = hd_reg_add(&hd_reg, result, HD_KIND_FONT_VARIANT, HD_S_W(result), HD_S_H(result));
                if (v != NULL && v->kind != HD_KIND_FONT_VARIANT) {
                    hd_surf *p = hd_reg_find(&hd_reg, own);
                    if (p == NULL) p = hd_reg_add(&hd_reg, own, HD_KIND_TEMP, HD_S_W(own), HD_S_H(own));
                    hd_reg_drop_tex(&hd_reg, v);
                    v->kind = HD_KIND_FONT_VARIANT;
                    v->parent = p;
                    v->color = ((color & 0xFFu) << 16) | (color & 0xFF00u) | ((color >> 16) & 0xFFu);
                    HD_COUNT(font_variants);
                }
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    return result;
}

/* H6: SDL_UpperBlit (the plain blit, the text's opaque glyphs, the Ex blitter's alpha 1 scale 1 path). */
static int __cdecl hd_upper_blit(void *src, int *sr, void *dst, int *dr) {
    hd_rect in, s_out, d_out, clip;
    int has = sr != NULL, dx = dr != NULL ? dr[0] : 0, dy = dr != NULL ? dr[1] : 0, result;
    if (has) memcpy(&in, sr, sizeof in);
    result = hd_blit_next(src, sr, dst, dr);
    if (result == 0 && hd_recording() && src != NULL && dst != NULL && src != dst) {
        __try {
            memcpy(&clip, HD_S_CLIP(dst), sizeof clip);
            if (hd_upper_blit_clip(HD_S_W(src), HD_S_H(src), has ? &in : NULL, dx, dy, &clip, &s_out, &d_out)) {
#if HD_DEBUG
                if (dr != NULL && (dr[0] != d_out.x || dr[1] != d_out.y || dr[2] != d_out.w || dr[3] != d_out.h)) {
                    HD_NOTE("SDL_UpperBlit from %p: SDL clipped to %d,%d %dx%d, the renderer to %d,%d %dx%d",
                            _ReturnAddress(), dr[0], dr[1], dr[2], dr[3], d_out.x, d_out.y, d_out.w, d_out.h);
                }
#endif
                hd_rec_blit(src, &s_out, dst, &d_out, _ReturnAddress());
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            hd_stop("an exception while recording SDL_UpperBlit");
        }
    }
    return result;
}

static void hd_extra_gone(const void *surface);
/* H7: SDL_FreeSurface: the record ends (its texture goes after the frame when the frame uses it). */
static void __cdecl hd_free(void *surface) {
    if (surface != NULL && hd_hooked) {
        __try {
            hd_surf *s = hd_reg_find(&hd_reg, surface);
            if (hd_screen != NULL && surface == hd_screen->surface) hd_screen = NULL;
            hd_extra_gone(surface);   /* Virtual Families 1: a companion's picture (below) */
            if (s != NULL) hd_art_forget(s);
            hd_reg_free(&hd_reg, surface);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    hd_free_next(surface);
}

/* SDL_CreateRGBSurface: the screen (made by 0x408460), the loader's stand-in for a missing picture, any other a TEMP
   (the colored font copies become FONT_VARIANTs in H8). */
static void *__cdecl hd_create(unsigned int flags, int w, int h, int depth, unsigned int rm, unsigned int gm,
                               unsigned int bm, unsigned int am) {
    void *s = hd_create_next(flags, w, h, depth, rm, gm, bm, am);
    unsigned int from = (unsigned int)(UINT_PTR)_ReturnAddress();
    if (s != NULL && hd_hooked && !hd_failed) {
        __try {
            if (from >= HD_SCREEN_MAKER_LO && from < HD_SCREEN_MAKER_HI) {
                hd_screen = hd_reg_add(&hd_reg, s, HD_KIND_SCREEN, w, h);
            } else if (hd_in_load && from >= HD_LOADER_LO && from < HD_LOADER_HI) {
                hd_load_stand_in = 1;   /* converted next; the loader's hook registers the result */
            } else {
                hd_reg_add(&hd_reg, s, HD_KIND_TEMP, w, h);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    return s;
}

/* SDL_ConvertSurface outside the loader: a TEMP. */
static void *__cdecl hd_convert(void *src, const void *format, unsigned int flags) {
    void *s = hd_convert_next(src, format, flags);
    if (s != NULL && hd_hooked && !hd_failed && !hd_in_load) {
        __try {
            hd_reg_add(&hd_reg, s, HD_KIND_TEMP, HD_S_W(s), HD_S_H(s));
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    return s;
}

/* ---- the frame: replay and present ----------------------------------------------------------------------------- */

#define HD_VB_QUADS 1024
static hd_vertex hd_vb[HD_VB_QUADS * 6];
static int hd_nv;
static struct {
    const void *rt_key;              /* the target's texture (or the back buffer) */
    IDirect3DPixelShader9 *ps;
    IDirect3DTexture9 *tex;
    int blend, filter;
} hd_st;
#define HD_ST_NONE ((IDirect3DTexture9 *)(INT_PTR)-1)

static void hd_flush(void) {
    if (hd_nv > 0) {
        IDirect3DDevice9_DrawPrimitiveUP((IDirect3DDevice9 *)hd_dev, D3DPT_TRIANGLELIST, hd_nv / 3, hd_vb,
                                         sizeof hd_vb[0]);
        hd_nv = 0;
    }
}

static void hd_set_target(IDirect3DSurface9 *rt, int w, int h, const void *key) {
    float xf[4];
    if (key == hd_st.rt_key) return;
    hd_flush();
    IDirect3DDevice9_SetRenderTarget((IDirect3DDevice9 *)hd_dev, 0, rt);
    xf[0] = 2.0f / (float)w;
    xf[1] = -2.0f / (float)h;
    /* Direct3D 9 samples pixel i at screen coordinate i, not i + 0.5: the quads' edges move half a pixel up-left */
    xf[2] = -1.0f - 1.0f / (float)w;
    xf[3] = 1.0f + 1.0f / (float)h;
    IDirect3DDevice9_SetVertexShaderConstantF((IDirect3DDevice9 *)hd_dev, 0, xf, 1);
    hd_st.rt_key = key;
}

static void hd_set_blend(int blend) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    if (blend == hd_st.blend) return;
    hd_flush();
    hd_st.blend = blend;
    if (blend == HD_BLEND_COPY || blend == HD_BLEND_ALPHA) {
        IDirect3DDevice9_SetRenderState(dev, D3DRS_ALPHABLENDENABLE, FALSE);
        IDirect3DDevice9_SetRenderState(dev, D3DRS_COLORWRITEENABLE,
                                        blend == HD_BLEND_ALPHA ? D3DCOLORWRITEENABLE_ALPHA : 0xF);
        return;
    }
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ALPHABLENDENABLE, TRUE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_BLENDOP, D3DBLENDOP_ADD);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SRCBLEND,
                                    blend == HD_BLEND_TRUNC || blend == HD_BLEND_SDL_PIXEL || blend == HD_BLEND_RGB
                                        ? D3DBLEND_ONE
                                                                                           : D3DBLEND_SRCALPHA);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA);
    if (blend == HD_BLEND_SDL || blend == HD_BLEND_SDL_PIXEL) {   /* SDL's BLEND: dstA = srcA + dstA * (1 - srcA) */
        IDirect3DDevice9_SetRenderState(dev, D3DRS_SEPARATEALPHABLENDENABLE, TRUE);
        IDirect3DDevice9_SetRenderState(dev, D3DRS_SRCBLENDALPHA, D3DBLEND_ONE);
        IDirect3DDevice9_SetRenderState(dev, D3DRS_DESTBLENDALPHA, D3DBLEND_INVSRCALPHA);
        IDirect3DDevice9_SetRenderState(dev, D3DRS_COLORWRITEENABLE, 0xF);
    } else {                       /* the game's own blends write the color only */
        IDirect3DDevice9_SetRenderState(dev, D3DRS_SEPARATEALPHABLENDENABLE, FALSE);
        IDirect3DDevice9_SetRenderState(dev, D3DRS_COLORWRITEENABLE,
                                        D3DCOLORWRITEENABLE_RED | D3DCOLORWRITEENABLE_GREEN | D3DCOLORWRITEENABLE_BLUE);
    }
}

static void hd_set_source(IDirect3DPixelShader9 *ps, IDirect3DTexture9 *tex, int tex_w, int tex_h, int filter) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    if (ps == hd_st.ps && tex == hd_st.tex && filter == hd_st.filter) return;
    hd_flush();
    if (ps != hd_st.ps) IDirect3DDevice9_SetPixelShader(dev, ps);
    if (tex != hd_st.tex) IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)tex);
    if (tex != NULL && ps == hd_ps_box && (tex != hd_st.tex || ps != hd_st.ps)) {
        float tx[4];
        tx[0] = 1.0f / (float)tex_w;
        tx[1] = 1.0f / (float)tex_h;
        tx[2] = tx[3] = 0.0f;
        IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, tx, 1);
    }
    if (filter != hd_st.filter) {
        IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_MINFILTER, (DWORD)filter);
        IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_MAGFILTER, (DWORD)filter);
    }
    hd_st.ps = ps;
    hd_st.tex = tex;
    hd_st.filter = filter;
}

/* One quad: target pixels (x0, y0)-(x1, y1); texture coordinates (u0, v0)-(u1, v1) (box draws: destination logical
   pixels). */
static void hd_quad(float x0, float y0, float x1, float y1, float u0, float v0, float u1, float v1, D3DCOLOR mod,
                    D3DCOLOR tint, const float box[4], const float dk[4]) {
    hd_vertex *v;
    int i;
    static const unsigned char corner[6] = {0, 1, 2, 2, 1, 3};
    if (hd_nv + 6 > HD_VB_QUADS * 6) hd_flush();
    v = &hd_vb[hd_nv];
    for (i = 0; i < 6; ++i) {
        int c = corner[i];
        v[i].x = c & 1 ? x1 : x0;
        v[i].y = c & 2 ? y1 : y0;
        v[i].u = c & 1 ? u1 : u0;
        v[i].v = c & 2 ? v1 : v0;
        v[i].mod = mod;
        v[i].tint = tint;
        memcpy(v[i].box, box, sizeof v[i].box);
        memcpy(v[i].dk, dk, sizeof v[i].dk);
    }
    hd_nv += 6;
}

static int hd_bind_target(hd_surf *t) {
    IDirect3DSurface9 *rt = NULL;
    if (t == NULL || t->tex == NULL || !t->is_target) return 0;
    if (t->tex == hd_st.rt_key) return 1;
    if (FAILED(IDirect3DTexture9_GetSurfaceLevel((IDirect3DTexture9 *)t->tex, 0, &rt))) return 0;
    hd_set_target(rt, t->tex_w, t->tex_h, t->tex);
    IDirect3DSurface9_Release(rt);   /* the texture keeps it */
    return 1;
}

static void hd_draw_cmd(const hd_cmd *c) {
    static const float none[4] = {0, 0, 0, 0};
    int k;
    if (!hd_bind_target(c->target)) return;
    k = c->target->tex_k;
    hd_set_blend(c->blend);
    switch (c->op) {
    case HD_OP_FILL:
        hd_set_source(hd_ps_color, NULL, 1, 1, D3DTEXF_POINT);
        hd_quad((float)(c->dst.x * k), (float)(c->dst.y * k), (float)((c->dst.x + c->dst.w) * k),
                (float)((c->dst.y + c->dst.h) * k), 0, 0, 0, 0, c->mod, 0, none, none);
        break;
    case HD_OP_POINTS: {
        int i;
        hd_set_source(hd_ps_color, NULL, 1, 1, D3DTEXF_POINT);
        for (i = 0; i < c->count; ++i) {   /* each logical pixel a K x K block: the 1x geometry exactly */
            float x = (float)(hd_pts[c->first + 2 * i] * k), y = (float)(hd_pts[c->first + 2 * i + 1] * k);
            hd_quad(x, y, x + (float)k, y + (float)k, 0, 0, 0, 0, c->mod, 0, none, none);
        }
        break;
    }
    case HD_OP_INIT:
        hd_set_source(hd_ps_tex, c->snap, c->dst.w, c->dst.h, D3DTEXF_POINT);
        hd_quad(0, 0, (float)c->target->tex_w, (float)c->target->tex_h, 0, 0, 1, 1, 0xFFFFFFFFu, 0, none, none);
        break;
    case HD_OP_DRAW: {
        hd_texels t;
        const hd_surf *s = c->src;
        int filter;
        if (s == NULL || s->tex == NULL) return;
        filter = s->tex_k == k ? D3DTEXF_POINT : D3DTEXF_LINEAR;
        hd_src_texels(&c->srect, s->tex_k, s->tex_w, s->tex_h, &t);
        {
            IDirect3DPixelShader9 *ps = c->ps == HD_PS_TINT ? hd_ps_tint
                                      : c->blend == HD_BLEND_SDL_PIXEL ? hd_ps_sdl
                                      : c->blend == HD_BLEND_RGB       ? hd_ps_ex
                                                                       : hd_ps_tex;
            if (HD_ART_LOADED(s)) {
                hd_art_draw(c, s, k, ps);
                break;
            }
            if (filter == D3DTEXF_LINEAR) {   /* enlarged: hd_vf1_shaders.hlsl's own filter (no lines, no outlines) */
                float box[4], dk[4] = {0, 0, 0, 0};
                box[0] = (float)t.tx;
                box[1] = (float)t.ty;
                box[2] = (float)t.tw;
                box[3] = (float)t.th;
                dk[0] = (float)s->tex_w;
                dk[1] = (float)s->tex_h;
                ps = ps == hd_ps_tint ? hd_ps_soft_tint
                     : ps == hd_ps_sdl ? hd_ps_soft_sdl
                     : ps == hd_ps_ex  ? hd_ps_soft_ex
                                       : hd_ps_soft_tex;
                hd_set_source(ps, (IDirect3DTexture9 *)s->tex, s->tex_w, s->tex_h, D3DTEXF_POINT);
                hd_quad((float)(c->dst.x * k), (float)(c->dst.y * k), (float)((c->dst.x + c->dst.w) * k),
                        (float)((c->dst.y + c->dst.h) * k), t.u0, t.v0, t.u1, t.v1, c->mod, c->tint, box, dk);
                break;
            }
            hd_set_source(ps, (IDirect3DTexture9 *)s->tex, s->tex_w, s->tex_h, filter);
        }
        hd_quad((float)(c->dst.x * k), (float)(c->dst.y * k), (float)((c->dst.x + c->dst.w) * k),
                (float)((c->dst.y + c->dst.h) * k), t.u0, t.v0, t.u1, t.v1, c->mod, c->tint, none, none);
        break;
    }
    case HD_OP_BOX: {
        const hd_surf *s = c->src;
        float box[4], dk[4];
        if (s == NULL || s->tex == NULL) return;
        if (HD_ART_LOADED(s)) {   /* the HD art: scaled with filtering (its boxes are the 1x art's) */
            hd_art_draw(c, s, k, c->blend == HD_BLEND_RGB ? hd_ps_ex : hd_ps_tex);
            break;
        }
        box[0] = (float)c->srect.x;
        box[1] = (float)c->srect.y;
        box[2] = (float)c->srect.w;
        box[3] = (float)c->srect.h;
        dk[0] = (float)c->dst.w;
        dk[1] = (float)c->dst.h;
        dk[2] = (float)s->tex_k;
        {   /* its span table rows: the GPU window moved to them first when they lie outside it */
            int base = hd_span_window_base(c->first, hd_span_base, HD_SPANS_H);
            if (base != hd_span_base) {
                hd_flush();   /* the quads so far read the window as it was */
                if (!hd_span_upload(base)) return;
            }
            dk[3] = (float)(c->first - hd_span_base);
        }
        hd_set_source(hd_ps_box, (IDirect3DTexture9 *)s->tex, s->tex_w, s->tex_h, D3DTEXF_POINT);
        hd_quad((float)(c->dst.x * k), (float)(c->dst.y * k), (float)((c->dst.x + c->dst.w) * k),
                (float)((c->dst.y + c->dst.h) * k), 0, 0, (float)c->dst.w, (float)c->dst.h, c->mod, c->tint, box, dk);
        break;
    }
    default:
        break;
    }
}

static void hd_states(void) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    IDirect3DDevice9_SetVertexShader(dev, hd_vs);
    IDirect3DDevice9_SetVertexDeclaration(dev, hd_decl);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ZENABLE, D3DZB_FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_CULLMODE, D3DCULL_NONE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_LIGHTING, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ALPHATESTENABLE, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SCISSORTESTENABLE, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SRGBWRITEENABLE, FALSE);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_SRGBTEXTURE, FALSE);
    {
        static const float sp[4] = {1.0f / HD_SPANS_W, 1.0f / HD_SPANS_H, 0.0f, 0.0f};
        IDirect3DDevice9_SetTexture(dev, 1, (IDirect3DBaseTexture9 *)hd_spans_tex);
        IDirect3DDevice9_SetSamplerState(dev, 1, D3DSAMP_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice9_SetSamplerState(dev, 1, D3DSAMP_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice9_SetSamplerState(dev, 1, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
        IDirect3DDevice9_SetSamplerState(dev, 1, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
        IDirect3DDevice9_SetSamplerState(dev, 1, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
        IDirect3DDevice9_SetPixelShaderConstantF(dev, 1, sp, 1);
    }
    hd_st.rt_key = NULL;
    hd_st.ps = NULL;
    hd_st.tex = HD_ST_NONE;
    hd_st.blend = -1;
    hd_st.filter = -1;
}

/* The frame's commands, in order, into their targets.  0: the device failed. */
static int hd_replay(void) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    int i;
    if (hd_ncmds == 0) return 1;
    hd_span_base = -1;
    if (hd_nspan_rows > 0 && !hd_span_upload(0)) return 0;
    if (FAILED(IDirect3DDevice9_BeginScene(dev))) return 0;
    hd_states();
    for (i = 0; i < hd_ncmds; ++i) hd_draw_cmd(&hd_cmds[i]);
    hd_flush();
    IDirect3DDevice9_SetTexture(dev, 0, NULL);
    IDirect3DDevice9_SetTexture(dev, 1, NULL);
    IDirect3DDevice9_EndScene(dev);
    return 1;
}

/* ---- Virtual Families 1's pictures made while the game runs ------------------------------------------------------- */
/* The game's pictures get their HD art from the patcher's packaged art (hd_art.h).  Two companions make pictures while
   the game runs, and give HD what it needs to draw those in HD too (the owner, 2026-12-11: "upscale every graphic ...
   no skips"); each is in hd_extras, by its surface:
     a ROW: Skin Tones' toned copy of one row of a sheet of people (vf1skin.dll, VF1Skin_ChainBlit's callbacks).  Its HD
       art is made once, on the graphics card, from the sheet's HD art (hd_derive_row, hd_vf1_shaders.hlsl), when it
       is first drawn; a sheet without HD art leaves the row's own pixels (uploaded once).
     a PAGE: Render Unicode with In-Game Fonts' page of letters Windows drew while the game runs (vf1text.dll /
       vf1font.dll): the DLL draws each letter a second time, K times the size, on a copy of the page it keeps
       (VF1SharpPicture_HdPage); that copy is the page's texture, uploaded again only after letters were added.
   Their colored copies are FONT_VARIANTs of them (VF1SharpPicture_HdTint), as the game's colored fonts are (H8); the
   patcher-made letter sheets vf1text.dll loads itself get their packaged art (VF1SharpPicture_HdSheet). */
enum { HD_EXTRA_FREE = 0, HD_EXTRA_GONE, HD_EXTRA_ROW, HD_EXTRA_PAGE };
typedef struct {
    const void *surface;
    int what;
    const void *sheet;               /* ROW: the sheet, the row's index and height */
    int row, cell_h;
    const unsigned char *pixels;     /* PAGE: its K-times copy (1 byte a texel: white of that alpha; or 4: ARGB) */
    int pitch, bytes, w, h, dirty;
    int dx0, dy0, dx1, dy1;          /* PAGE: the part of the copy changed since its texture was made (dirty 2) */
} hd_extra;
#define HD_EXTRAS 2048
static hd_extra hd_extras[HD_EXTRAS];

static hd_extra *hd_extra_slot(const void *surface, int add) {
    unsigned int at = (unsigned int)(((UINT_PTR)surface >> 4) * 2654435761u) % HD_EXTRAS, i;
    hd_extra *gone = NULL;
    for (i = 0; i < HD_EXTRAS; ++i) {
        hd_extra *x = &hd_extras[(at + i) % HD_EXTRAS];
        if (x->what == HD_EXTRA_FREE) return add ? (gone != NULL ? gone : x) : NULL;
        if (x->what == HD_EXTRA_GONE) {
            if (gone == NULL) gone = x;
        } else if (x->surface == surface) {
            return x;
        }
    }
    return add ? gone : NULL;
}

/* A companion's picture is freed: its entry goes (a new picture may get its address). */
static void hd_extra_gone(const void *surface) {
    hd_extra *x = hd_extra_slot(surface, 0);
    if (x != NULL) x->what = HD_EXTRA_GONE;
}

/* A record for a companion's picture: a STATIC without packaged art (its HD texture is made here). */
static hd_surf *hd_extra_record(const void *surface) {
    hd_surf *s = hd_reg_find(&hd_reg, surface);
    if (s == NULL || s->kind != HD_KIND_STATIC) {
        s = hd_reg_add(&hd_reg, surface, HD_KIND_STATIC, HD_S_W(surface), HD_S_H(surface));
    } else {
        hd_reg_drop_tex(&hd_reg, s);
    }
    if (s != NULL) s->art = -1;
    return s;
}

/* The rectangle (x0, y0)-(x1, y1) of a page's K-times copy into its texture (locked at that rectangle; 1 byte a texel:
   white, that alpha; or 4: ARGB). */
static int hd_page_copy(IDirect3DTexture9 *t, const hd_extra *x, int x0, int y0, int x1, int y1, DWORD flags) {
    D3DLOCKED_RECT locked;
    RECT r;
    int y, i;
    r.left = x0;
    r.top = y0;
    r.right = x1;
    r.bottom = y1;
    if (FAILED(IDirect3DTexture9_LockRect(t, 0, &locked, flags & D3DLOCK_DISCARD ? NULL : &r, flags))) return 0;
    for (y = y0; y < y1; ++y) {
        const unsigned char *in = x->pixels + (size_t)y * x->pitch + (size_t)x0 * x->bytes;
        unsigned int *out = (unsigned int *)((unsigned char *)locked.pBits + (size_t)(y - y0) * locked.Pitch);
        if (flags & D3DLOCK_DISCARD) out = (unsigned int *)((unsigned char *)locked.pBits + (size_t)y * locked.Pitch) + x0;
        if (x->bytes == 4) {
            memcpy(out, in, (size_t)(x1 - x0) * 4);
        } else {
            for (i = 0; i < x1 - x0; ++i) out[i] = in[i] ? ((unsigned int)in[i] << 24) | 0x00FFFFFFu : 0;
        }
    }
    IDirect3DTexture9_UnlockRect(t, 0);
    ++hd_uploads;
    return 1;
}

/* A page's K-times copy as a new texture. */
static IDirect3DTexture9 *hd_upload_page(const hd_extra *x) {
    IDirect3DTexture9 *t = NULL;
    if (x->w <= 0 || x->h <= 0 || (unsigned int)x->w > hd_max_tex || (unsigned int)x->h > hd_max_tex ||
        FAILED(IDirect3DDevice9_CreateTexture((IDirect3DDevice9 *)hd_dev, x->w, x->h, 1, D3DUSAGE_DYNAMIC,
                                              D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &t, NULL))) {
        return NULL;
    }
    if (!hd_page_copy(t, x, 0, 0, x->w, x->h, D3DLOCK_DISCARD)) {
        IDirect3DTexture9_Release(t);
        return NULL;
    }
    return t;
}

/* `h` rows of a surface from row `y0` as a texture (the sheet's own row at 1x). */
static IDirect3DTexture9 *hd_upload_rows(const void *surface, int y0, int h) {
    IDirect3DTexture9 *t = NULL;
    D3DLOCKED_RECT locked;
    const unsigned int *format = HD_S_FORMAT(surface);
    const unsigned char *pixels = (const unsigned char *)HD_S_PIXELS(surface);
    int w = HD_S_W(surface), pitch = HD_S_PITCH(surface), y;
    if (format == NULL || *format != HD_PIXELFORMAT_ARGB8888 || pixels == NULL || y0 < 0 || h <= 0 ||
        y0 + h > HD_S_H(surface) || (unsigned int)w > hd_max_tex ||
        FAILED(IDirect3DDevice9_CreateTexture((IDirect3DDevice9 *)hd_dev, w, h, 1, D3DUSAGE_DYNAMIC, D3DFMT_A8R8G8B8,
                                              D3DPOOL_DEFAULT, &t, NULL))) {
        return NULL;
    }
    if (FAILED(IDirect3DTexture9_LockRect(t, 0, &locked, NULL, D3DLOCK_DISCARD))) {
        IDirect3DTexture9_Release(t);
        return NULL;
    }
    for (y = 0; y < h; ++y) {
        memcpy((unsigned char *)locked.pBits + (size_t)y * locked.Pitch, pixels + (size_t)(y0 + y) * pitch,
               (size_t)w * 4);
    }
    IDirect3DTexture9_UnlockRect(t, 0);
    return t;
}

/* A toned row's HD art: the sheet's HD art of that row, drawn once through ps_derive with the sheet's row and the
   toned row at 1x (hd_vf1_shaders.hlsl).  NULL: the sheet has no HD art (or it could not be made), or its HD art is
   still loading in the background (hd_art.h; each call moves the load on): the row's own pixels are drawn
   meanwhile, and the row asks again at its next draw (hd_extra_ready). */
static IDirect3DTexture9 *hd_derive_row(hd_surf *row, const hd_extra *x) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    hd_surf *sheet = hd_reg_find(&hd_reg, x->sheet);
    IDirect3DTexture9 *rt = NULL, *base = NULL, *tone = NULL;
    IDirect3DSurface9 *level = NULL;
    int k = hd_scale, ok = 0;
    hd_cmd c;
    float consts[4];
    if (sheet == NULL || hd_ps_derive == NULL || sheet->kind != HD_KIND_STATIC || row->h != x->cell_h ||
        row->w != sheet->w || x->row < 0 || (x->row + 1) * x->cell_h > sheet->h) {
        return NULL;
    }
    if (sheet->art < 0) return NULL;                                     /* no HD art: the row's own pixels */
    /* released for the memory budget, a sheet keeps its scale (tex_k): only its texture says it is loaded.  Without
       this the row was made from no picture at all, and kept: a black box, or nobody, where the person is */
    if ((sheet->tex == NULL || !HD_ART_LOADED(sheet)) && !hd_source_ready(sheet)) return NULL;
    if (sheet->tex == NULL || !HD_ART_LOADED(sheet) || sheet->tex_k != k) return NULL;   /* not loaded yet, or none */
    if ((unsigned int)(row->w * k) > hd_max_tex || (unsigned int)(row->h * k) > hd_max_tex) return NULL;
    base = hd_upload_rows(sheet->surface, x->row * x->cell_h, x->cell_h);
    tone = hd_upload_pixels(row->surface);
    if (base != NULL && tone != NULL &&
        SUCCEEDED(IDirect3DDevice9_CreateTexture(dev, row->w * k, row->h * k, 1, D3DUSAGE_RENDERTARGET,
                                                 D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &rt, NULL)) &&
        SUCCEEDED(IDirect3DTexture9_GetSurfaceLevel(rt, 0, &level)) && SUCCEEDED(IDirect3DDevice9_BeginScene(dev))) {
        int s;
        hd_states();
        IDirect3DDevice9_ColorFill(dev, level, NULL, D3DCOLOR_ARGB(0, 0, 0, 0));
        hd_set_target(level, row->w * k, row->h * k, rt);
        for (s = 2; s <= 3; ++s) {
            IDirect3DDevice9_SetTexture(dev, (DWORD)s, (IDirect3DBaseTexture9 *)(s == 2 ? base : tone));
            IDirect3DDevice9_SetSamplerState(dev, (DWORD)s, D3DSAMP_MINFILTER, D3DTEXF_LINEAR);
            IDirect3DDevice9_SetSamplerState(dev, (DWORD)s, D3DSAMP_MAGFILTER, D3DTEXF_LINEAR);
            IDirect3DDevice9_SetSamplerState(dev, (DWORD)s, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
            IDirect3DDevice9_SetSamplerState(dev, (DWORD)s, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
            IDirect3DDevice9_SetSamplerState(dev, (DWORD)s, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
        }
        consts[0] = (float)k;
        consts[1] = (float)row->w;
        consts[2] = (float)row->h;
        consts[3] = 0.0f;
        IDirect3DDevice9_SetPixelShaderConstantF(dev, 2, consts, 1);
        hd_set_blend(HD_BLEND_COPY);
        memset(&c, 0, sizeof c);
        c.op = HD_OP_DRAW;
        c.src = sheet;
        c.srect.y = x->row * x->cell_h;
        c.srect.w = c.dst.w = row->w;
        c.srect.h = c.dst.h = row->h;
        c.mod = 0xFFFFFFFFu;
        hd_art_draw(&c, sheet, k, hd_ps_derive);
        hd_flush();
        IDirect3DDevice9_SetTexture(dev, 0, NULL);
        IDirect3DDevice9_SetTexture(dev, 1, NULL);
        IDirect3DDevice9_SetTexture(dev, 2, NULL);
        IDirect3DDevice9_SetTexture(dev, 3, NULL);
        ok = SUCCEEDED(IDirect3DDevice9_EndScene(dev));
        hd_st.rt_key = NULL;   /* the replay binds its own targets again */
    }
    if (level != NULL) IDirect3DSurface9_Release(level);
    if (base != NULL) IDirect3DTexture9_Release(base);
    if (tone != NULL) IDirect3DTexture9_Release(tone);
    if (!ok && rt != NULL) {
        IDirect3DTexture9_Release(rt);
        rt = NULL;
    }
    if (rt != NULL) hd_reg_touch(&hd_reg, sheet);
    return rt;
}

/* The HD texture of a companion's picture (see above), made when it has none (or a page's letters changed).
   0: none here (the record's own pixels are drawn). */
static int hd_extra_ready(hd_surf *s) {
    hd_extra *x = hd_extra_slot(s->surface, 0);
    IDirect3DTexture9 *t;
    if (x == NULL || (x->what != HD_EXTRA_ROW && x->what != HD_EXTRA_PAGE) || !hd_device()) return 0;
    if (s->tex != NULL && !(x->what == HD_EXTRA_PAGE && x->dirty)) {
        if (s->tex_k == hd_scale) return 1;
        /* a toned row drawn from its own pixels while its sheet's HD art loads in the background: its HD art is made
           once the sheet's is in (hd_derive_row) */
        if (x->what != HD_EXTRA_ROW) return 0;
    }
    if (s->tex != NULL && x->dirty == 2 && s->tex_k == hd_scale &&
        hd_page_copy((IDirect3DTexture9 *)s->tex, x, x->dx0, x->dy0, x->dx1, x->dy1, 0)) {
        x->dirty = 0;   /* only the letters added since: written into the texture it has */
        return 1;
    }
    t = x->what == HD_EXTRA_PAGE ? hd_upload_page(x) : hd_derive_row(s, x);
    if (t == NULL) return 0;
    if (s->tex != NULL && s->tex_k == 1 && s->tiles == NULL) {
        /* the row's own pixels, drawn while the sheet's art loaded: released a few frames later, as hd_art_upload
           releases a picture's (releasing at once can wait on the GPU) */
        IDirect3DTexture9 *old = (IDirect3DTexture9 *)s->tex;
        void (*release)(hd_surf *) = hd_reg.release;
        hd_reg.release = NULL;
        hd_reg_drop_tex(&hd_reg, s);
        hd_reg.release = release;
        hd_art_retire(old);
    } else {
        hd_reg_drop_tex(&hd_reg, s);
    }
    s->tex = t;
    s->tex_w = s->w * hd_scale;
    s->tex_h = s->h * hd_scale;
    s->tex_k = hd_scale;
    s->uploaded_frame = hd_reg.frame;
    hd_reg_has_tex(&hd_reg, s, (unsigned int)(s->tex_w * s->tex_h * 4));
    x->dirty = 0;
    return 1;
}

/* H10: Skin Tones keeps a toned row (`row` of `sheet`, `cell_h` high) or lets it go (VF1Skin_ChainBlit). */
static void __cdecl hd_row_kept(void *surface, const void *sheet, int cell_h, int row) {
    if (surface == NULL || !hd_hooked || hd_failed) return;
    __try {
        hd_extra *x;
        if (hd_extra_record(surface) == NULL) return;
        if ((x = hd_extra_slot(surface, 1)) == NULL) return;
        memset(x, 0, sizeof *x);
        x->surface = surface;
        x->what = HD_EXTRA_ROW;
        x->sheet = sheet;
        x->row = row;
        x->cell_h = cell_h;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

static void __cdecl hd_row_freed(void *surface) {
    if (surface == NULL || !hd_hooked) return;
    __try {
        hd_extra_gone(surface);
        hd_reg_free(&hd_reg, surface);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

/* For vf1text.dll / vf1font.dll (vf1sharp.c's VF1SharpPicture_Hd* exports).  The scale they draw a page's copy at: K
   while HD runs with art (2 or 4), else 0 (no copy is kept). */
static int hd_text_scale(void) {
    return hd_hooked && !hd_failed && hd_scale > 1 ? hd_scale : 0;
}

/* A page of letters and its K-times copy (`bytes` 1: alpha only, white; 4: ARGB8888), which the DLL keeps for the
   session and draws every letter of the page into as well. */
static int hd_text_page(void *page, const unsigned char *pixels, int pitch, int bytes) {
    hd_extra *x;
    if (page == NULL || pixels == NULL || (bytes != 1 && bytes != 4) || hd_text_scale() == 0) return 0;
    __try {
        /* a copy the card cannot take whole: the page stays as the game made it (drawn from its own pixels) */
        if (!hd_device() || (unsigned int)(HD_S_W(page) * hd_scale) > hd_max_tex ||
            (unsigned int)(HD_S_H(page) * hd_scale) > hd_max_tex) {
            return 0;
        }
        if (hd_extra_record(page) == NULL || (x = hd_extra_slot(page, 1)) == NULL) return 0;
        memset(x, 0, sizeof *x);
        x->surface = page;
        x->what = HD_EXTRA_PAGE;
        x->pixels = pixels;
        x->pitch = pitch;
        x->bytes = bytes;
        x->w = HD_S_W(page) * hd_scale;
        x->h = HD_S_H(page) * hd_scale;
        x->dirty = 1;
        return 1;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

/* A letter was drawn on a page's copy at (px, py), pw x ph (texels): that part goes into its texture at its next
   draw (never the whole page again). */
static void hd_text_page_changed(void *page, int px, int py, int pw, int ph) {
    hd_extra *x = page != NULL && hd_hooked ? hd_extra_slot(page, 0) : NULL;
    int x1 = px + pw, y1 = py + ph;
    if (x == NULL || x->what != HD_EXTRA_PAGE) return;
    if (px < 0) px = 0;
    if (py < 0) py = 0;
    if (x1 > x->w) x1 = x->w;
    if (y1 > x->h) y1 = x->h;
    if (x1 <= px || y1 <= py) return;
    if (x->dirty == 1) return;   /* the whole page is made again anyway */
    if (x->dirty == 0) {
        x->dx0 = px;
        x->dy0 = py;
        x->dx1 = x1;
        x->dy1 = y1;
        x->dirty = 2;
        return;
    }
    if (px < x->dx0) x->dx0 = px;
    if (py < x->dy0) x->dy0 = py;
    if (x1 > x->dx1) x->dx1 = x1;
    if (y1 > x->dy1) x->dy1 = y1;
}

/* A colored copy of a letter sheet or page (every pixel ANDed with the color, 0x00BBGGRR): a FONT_VARIANT. */
static void hd_text_tint(void *sheet, void *tinted, unsigned int color) {
    if (sheet == NULL || tinted == NULL || sheet == tinted || !hd_hooked || hd_failed) return;
    __try {
        hd_surf *p = hd_reg_find(&hd_reg, sheet), *v = hd_reg_find(&hd_reg, tinted);
        if (p == NULL) p = hd_reg_add(&hd_reg, sheet, HD_KIND_TEMP, HD_S_W(sheet), HD_S_H(sheet));
        if (v == NULL) v = hd_reg_add(&hd_reg, tinted, HD_KIND_FONT_VARIANT, HD_S_W(tinted), HD_S_H(tinted));
        if (p == NULL || v == NULL) return;
        hd_reg_drop_tex(&hd_reg, v);
        v->kind = HD_KIND_FONT_VARIANT;
        v->parent = p;
        v->color = ((color & 0xFFu) << 16) | (color & 0xFF00u) | ((color >> 16) & 0xFFu);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

/* A letter sheet the patcher made (Render Unicode with In-Game Fonts' "Unicode Text\<font>.png"), loaded by the DLL
   itself from `path`: its packaged HD art is the index's "vf1text/<file name>" (vf1_patcher.install_hd_art), used when
   the file is the one the art was made from. */
static void hd_text_sheet(void *surface, const wchar_t *path) {
    const wchar_t *base = path, *w;
    char key[64];
    int n = 0, i;
    if (surface == NULL || path == NULL || hd_text_scale() == 0 || hd_narts == 0) return;
    for (w = path; *w; ++w) {
        if (*w == L'\\' || *w == L'/') base = w + 1;
    }
    lstrcpynA(key, "vf1text/", sizeof key);
    n = lstrlenA(key);
    for (; *base && n < (int)sizeof key - 1; ++base) {
        if (*base > 0x7E) return;
        key[n++] = (char)(*base >= L'A' && *base <= L'Z' ? *base + 32 : *base);
    }
    key[n] = 0;
    __try {
        for (i = 0; i < hd_narts; ++i) {
            if (strcmp(hd_arts[i].name, key) == 0) {   /* strcmp, as hd_art_find: no locale compare */
                hd_surf *s;
                if (hd_arts[i].state == 0) {   /* the file the art was made from? (FNV-1a 32, as hd_art_file_fnv) */
                    DWORD size = 0, b;
                    char *data = hd_art_read(path, &size, NULL);
                    unsigned int h = 2166136261u;
                    for (b = 0; data != NULL && b < size; ++b) h = (h ^ (unsigned char)data[b]) * 16777619u;
                    hd_arts[i].state = data != NULL && h == hd_arts[i].fnv ? 1 : -1;
                    free(data);
                    if (hd_arts[i].state < 0) {
                        hd_log("HD art for %s not used: the letters file is not the one the art was made from. Its "
                               "original art is drawn.", key);
                    }
                }
                s = hd_extra_record(surface);
                if (s == NULL) return;
                lstrcpynA(s->name, key, HD_NAME_CAP);
                s->art = hd_arts[i].state > 0 ? i + 1 : -1;
                return;
            }
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

/* The pictures on the screen are never released for the budget: one drawn in the last HD_KEEP_FRAMES frames stays, even
   over the budget.  hd_reg_evict alone does not hold them here: it spares the pictures of the frame being built, and
   hd_frame_end has already started the next one, so a screen that needs more than the budget lost pictures it had just
   drawn and loaded them again every frame.  Only when the address space is nearly used up (HD_ADDRESS_CRITICAL_MB) do
   they go too; no load starts again until hd_address_reserve_mb is free (hd_job_start). */
#define HD_KEEP_FRAMES 30u
#define HD_ADDRESS_CRITICAL_MB 256u
static int hd_evict_idle(hd_registry *r, unsigned long long budget, unsigned int keep) {
    hd_surf *s = r->lru_tail;
    int n = 0;
    while (s != NULL && r->tex_bytes > budget) {
        hd_surf *prev = s->lru_prev;
        if (r->frame - s->used_frame <= keep) break;   /* the list is in order of use: the rest are newer */
        if (s->kind != HD_KIND_SCREEN && s->kind != HD_KIND_OFFSCREEN) {
            hd_reg_drop_tex(r, s);
            ++n;
        }
        s = prev;
    }
    return n;
}

/* The frame is done with: the commands, the INIT pictures, the records freed during it. */
static void hd_frame_end(void) {
    static int critical;        /* the address space was nearly used up at the last look */
    int i;
    for (i = 0; i < hd_ncmds; ++i) {
        if (hd_cmds[i].snap != NULL) IDirect3DTexture9_Release(hd_cmds[i].snap);
    }
    hd_ncmds = 0;
    hd_npts = 0;
    hd_nspan_rows = 0;
    hd_uploads = 0;
    hd_jobs_sweep();
    hd_reg_end_frame(&hd_reg);
    {
        static int logged;
        unsigned int before = (unsigned int)(hd_reg.tex_bytes >> 20);
        int released = hd_evict_idle(&hd_reg, (unsigned long long)hd_budget_mb << 20,
                                     critical ? 0 : HD_KEEP_FRAMES);
        if (released > 0 && logged < 20) {
            ++logged;
            hd_log("Graphics memory budget (%u MB) reached at %u MB: %d pictures not drawn lately were released; they load "
                   "again when the game next draws them.", hd_budget_mb, before, released);
        }
    }
    {   /* once a second: the 32-bit process's address space -- when it runs short, a smaller budget (logged) */
        static DWORD checked;
        DWORD now = GetTickCount();
        if (now - checked >= 1000) {
            unsigned int free_mb = hd_free_address_mb(), tex_mb = (unsigned int)(hd_reg.tex_bytes >> 20);
            checked = now;
            critical = free_mb < HD_ADDRESS_CRITICAL_MB;
            if (free_mb < hd_address_reserve_mb() && tex_mb > 256 && tex_mb / 4 * 3 < hd_budget_mb) {
                hd_budget_mb = tex_mb / 4 * 3;
                hd_log("The game's address space is short (%u MB free): graphics memory budget lowered to %u MB.",
                       free_mb, hd_budget_mb);
            }
        }
    }
}

/* One pass of the picture kit's fit shaders on this device (the kit's sp_pass, on hd_dev). */
static void hd_fit_pass(IDirect3DPixelShader9 *ps, IDirect3DTexture9 *from, int from_w, int from_h,
                        IDirect3DSurface9 *to) {
    static const float quad[4][4] = {{-2, 2, 0.5f, 1}, {2, 2, 0.5f, 1}, {-2, -2, 0.5f, 1}, {2, -2, 0.5f, 1}};
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    float size[4];
    size[0] = (float)from_w;
    size[1] = (float)from_h;
    size[2] = 1.0f / (float)from_w;
    size[3] = 1.0f / (float)from_h;
    IDirect3DDevice9_SetRenderTarget(dev, 0, to);
    IDirect3DDevice9_SetPixelShader(dev, ps);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)from);
    IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, size, 1);
    IDirect3DDevice9_DrawPrimitiveUP(dev, D3DPT_TRIANGLESTRIP, 2, quad, sizeof quad[0]);
}

static void hd_fit_sampler(IDirect3DDevice9 *dev, DWORD stage) {
    IDirect3DDevice9_SetSamplerState(dev, stage, D3DSAMP_MINFILTER, D3DTEXF_POINT);
    IDirect3DDevice9_SetSamplerState(dev, stage, D3DSAMP_MAGFILTER, D3DTEXF_POINT);
    IDirect3DDevice9_SetSamplerState(dev, stage, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
    IDirect3DDevice9_SetSamplerState(dev, stage, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
    IDirect3DDevice9_SetSamplerState(dev, stage, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
    IDirect3DDevice9_SetSamplerState(dev, stage, D3DSAMP_SRGBTEXTURE, FALSE);
}

/* The screen's target (W*K x H*K) shown in the window (cw x ch) through the filter as set, in the filter's rectangle
   (sp_fit: black bars, or stretched) -- the owner, 2026-12-12: "the hd art is meant to work with the 4k filter"; the
   same as the Fish & Plant Tycoon Fix Patcher's HD renderer (its 6e4d22a).  The AI 4K Filter: the kit's Catmull-Rom
   fit, its kernel widened when the picture is shown smaller than the target (sp_kernel), and its Strength's
   Pixel-Sharp mix read from the target itself (fitMap: the target's own size, prescale 1; Strength 0: Pixel-Sharp
   alone, no filter).  Pixel-Sharp: the kit's pixel_sharp from the target when the picture is at least the target's
   size; smaller, the fit alone (Strength 100), which does not alias.  The edge-directed 2x is not run: the HD art
   already holds the detail it would guess.  The shaders are made with the device and the middle target only when the
   window's width or the target's height changes: nothing is made per frame. */
static int hd_show(int cw, int ch) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)hd_dev;
    IDirect3DSurface9 *back = NULL;
    IDirect3DTexture9 *screen;
    float consts[4][4];
    int x, y, w, h, sw, sh, ok = 1;
    if (FAILED(IDirect3DDevice9_GetBackBuffer(dev, 0, 0, D3DBACKBUFFER_TYPE_MONO, &back))) return 0;
    if (FAILED(IDirect3DDevice9_BeginScene(dev))) {
        IDirect3DSurface9_Release(back);
        return 0;
    }
    hd_st.rt_key = NULL;   /* the replay's cached states are not this pass's */
    hd_st.ps = NULL;
    hd_st.tex = HD_ST_NONE;
    hd_st.blend = -1;
    hd_st.filter = -1;
    IDirect3DDevice9_SetVertexShader(dev, hd_fit_vs);
    IDirect3DDevice9_SetFVF(dev, D3DFVF_XYZW);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_CULLMODE, D3DCULL_NONE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ZENABLE, D3DZB_FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ALPHABLENDENABLE, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SEPARATEALPHABLENDENABLE, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_COLORWRITEENABLE, 0xF);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SRGBWRITEENABLE, FALSE);
    hd_fit_sampler(dev, 0);
    if (hd_screen == NULL || hd_screen->tex == NULL || !hd_screen->is_target) {
        IDirect3DDevice9_SetRenderTarget(dev, 0, back);
        IDirect3DDevice9_Clear(dev, 0, NULL, D3DCLEAR_TARGET, D3DCOLOR_XRGB(0, 0, 0), 1.0f, 0);
    } else {
        screen = (IDirect3DTexture9 *)hd_screen->tex;
        sw = hd_screen->tex_w;
        sh = hd_screen->tex_h;
        sp_fit(cw, ch, &x, &y, &w, &h);
        consts[0][0] = (float)x;
        consts[0][1] = (float)y;
        consts[0][2] = (float)w;
        consts[0][3] = (float)h;
        consts[1][0] = (float)sw;   /* fitMap: the target is the frame, prescale 1, no offset */
        consts[1][1] = (float)sh;
        consts[1][2] = 1.0f;
        consts[1][3] = 0.0f;
        if (hd_fit_single_pass(sp_style == SP_STYLE_PIXEL_SHARP, w, h, sw, sh)) {
            IDirect3DDevice9_SetPixelShaderConstantF(dev, 1, &consts[0][0], 2);
            hd_fit_pass(hd_fit_sharp, screen, sw, sh, back);
        } else if (hd_fit_mid == NULL || hd_fit_mid_w != cw || hd_fit_mid_h != sh) {
            SP_RELEASE(hd_fit_mid);
            hd_fit_mid_w = cw;
            hd_fit_mid_h = sh;
            ok = SUCCEEDED(IDirect3DDevice9_CreateTexture(dev, cw, sh, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A16B16G16R16F,
                                                          D3DPOOL_DEFAULT, &hd_fit_mid, NULL));
        }
        if (ok && !hd_fit_single_pass(sp_style == SP_STYLE_PIXEL_SHARP, w, h, sw, sh)) {
            sp_kernel(consts[2], w, sw, 1);
            IDirect3DDevice9_SetPixelShaderConstantF(dev, 1, &consts[0][0], 3);
            {
                IDirect3DSurface9 *mid = NULL;
                if (FAILED(IDirect3DTexture9_GetSurfaceLevel(hd_fit_mid, 0, &mid))) {
                    ok = 0;
                } else {
                    hd_fit_pass(hd_fit_rows, screen, sw, sh, mid);
                    IDirect3DSurface9_Release(mid);
                }
            }
            sp_kernel(consts[2], h, sh, 1);
            IDirect3DDevice9_SetPixelShaderConstantF(dev, 3, &consts[2][0], 1);
            /* the Strength: Pixel-Sharp from the HD picture (s1) mixed in by fit_columns */
            consts[3][0] = hd_fit_strength(sp_style == SP_STYLE_PIXEL_SHARP, sp_strength);
            consts[3][1] = 1.0f / (float)sw;
            consts[3][2] = 1.0f / (float)sh;
            consts[3][3] = 0.0f;
            IDirect3DDevice9_SetPixelShaderConstantF(dev, 4, &consts[3][0], 1);
            hd_fit_sampler(dev, 1);
            IDirect3DDevice9_SetTexture(dev, 1, (IDirect3DBaseTexture9 *)screen);
            if (ok) hd_fit_pass(hd_fit_columns, hd_fit_mid, cw, sh, back);
            IDirect3DDevice9_SetTexture(dev, 1, NULL);
        }
    }
    IDirect3DDevice9_SetTexture(dev, 0, NULL);
    IDirect3DDevice9_EndScene(dev);
    IDirect3DSurface9_Release(back);
    return ok;
}

/* The window's new size: the same device, its back buffer that size (Direct3D 9Ex keeps every texture). */
static int hd_resize(int cw, int ch) {
    if ((int)hd_pp.BackBufferWidth == cw && (int)hd_pp.BackBufferHeight == ch) return 1;
    hd_pp.BackBufferWidth = cw;
    hd_pp.BackBufferHeight = ch;
    return SUCCEEDED(IDirect3DDevice9Ex_ResetEx(hd_dev, &hd_pp, NULL));
}

/* Called from the filter's SDL_UpdateTexture hook with the game's finished picture.  1: HD draws this frame (the
   filter does not need its copy). */
static int hd_take_frame(const void *pixels, int pitch) {
    if (!hd_on()) return 0;
    hd_frame_pixels = pixels;
    hd_frame_pitch = pitch;
    return 1;
}

/* Called from the filter's SDL_RenderPresent hook.  1: HD drew and presented the frame; 0: HD is off or just failed
   (the filter then makes its device and shows the game's pictures from the next upload on). */
static int hd_present(void) {
    int cw, ch, ok = 0;
    HRESULT hr;
    if (!hd_on()) return 0;
#if HD_DEBUG
    hd_perf_frame();
#endif
    __try {
        if (hd_device()) {
            ok = hd_replay();
#if HD_DEBUG
            if (ok) hd_dbg_frame();
#endif
            if (ok && !IsIconic(g_hwnd) && sp_client(&cw, &ch)) {
                ok = hd_resize(cw, ch) && hd_show(cw, ch);
                if (ok) {
#ifdef VVFP_TEST
                    sp_test_keep_hd(cw, ch);
#endif
                    hr = IDirect3DDevice9Ex_PresentEx(hd_dev, NULL, NULL, NULL, NULL, 0);
                    if (hr == D3DERR_DEVICELOST || hr == D3DERR_DEVICEHUNG || hr == D3DERR_DEVICEREMOVED ||
                        hr == D3DERR_OUTOFVIDEOMEMORY) {
                        ok = 0;
                    }
                }
            }
            if (ok) hd_frame_end();
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        ok = 0;
    }
    if (!ok) {
        if (!hd_failed) hd_stop("the device failed while drawing a frame");
        return 0;
    }
    return 1;
}

/* ---- start ------------------------------------------------------------------------------------------------------ */

/* "Sharp Picture.ini": HDScale=0 (off, the default; also any other value), 2 or 4 (K screen pixels a logical one,
   drawn with the packaged HD art for that scale, or the original art where there is none); 1 the 1x GPU reference,
   debug builds only.  HDBudgetMB: the textures' budget (64-2048); when missing, the whole installed set if the card
   has room (hd_fit_budget), else 1024 at 4x, 512 at 2x. */
static void hd_read_settings(const wchar_t *ini) {
    int scale = GetPrivateProfileIntW(L"Sharp Picture", L"HDScale", 0, ini);
    int budget = GetPrivateProfileIntW(L"Sharp Picture", L"HDBudgetMB", -1, ini);
    hd_budget_auto = budget < 0;
    if (budget < 0) budget = scale == 4 ? 1024 : 512;
    hd_scale = (scale == 2 || scale == 4 || (HD_DEBUG && scale == 1)) ? scale : 0;
    hd_budget_mb = (unsigned int)(budget < 64 ? 64 : (budget > 2048 ? 2048 : budget));
#if HD_DEBUG
    hd_dbg_settings(ini);
#endif
}

/* One entry's trampoline: its first whole instructions, then a jump back to the rest. */
static void hd_trampoline(const hd_site *site, unsigned char *tramp) {
    unsigned char *at = (unsigned char *)(UINT_PTR)site->va;
    memcpy(tramp, at, site->len);
    tramp[site->len] = 0xE9;
    *(int *)(tramp + site->len + 1) = (int)((at + site->len) - (tramp + site->len + 5));
}

/* Skin Tones (vf1skin.dll) holds the Ex blitter's entry when it is on (it gives a toned person's draw a toned copy
   of the row): HD then follows it, through its VF1Skin_ChainBlit, so the toned copy is what is recorded.  NULL: the
   entry is the game's own (or not Skin Tones', and HD does not start). */
typedef void *(__cdecl *hd_chain_fn)(void *, void(__cdecl *)(void *, const void *, int, int),
                                     void(__cdecl *)(void *));
static hd_chain_fn hd_skin_chain(void) {
    HMODULE skin = GetModuleHandleW(L"vf1skin.dll");
    if (skin == NULL || *(const unsigned char *)(UINT_PTR)HD_VF1[HD_EX].va != 0xE9) return NULL;
    return (hd_chain_fn)GetProcAddress(skin, "VF1Skin_ChainBlit");
}

/* Called by vf1fun.dll after every other companion has started (VF1SharpPicture_StartHD), HDScale set: the hooks, all
   or none. */
static void hd_start(HMODULE module, HMODULE sdl) {
    static void *const HOOKS[HD_SITES] = {(void *)hd_load, (void *)hd_ex, (void *)hd_tint, (void *)hd_rect_hook,
                                          (void *)hd_line, (void *)hd_font, (void *)hd_gline, (void *)hd_amask};
    void **blit_slot, **free_slot, **create_slot, **convert_slot;
    vvfp_site_write sites[HD_SITES];
    unsigned char *tramps;
    hd_chain_fn chain;
    int i, n;
    if (hd_scale == 0 || hd_hooked) return;
    hd_sdl.get_blend = (int(__cdecl *)(void *, int *))GetProcAddress(sdl, "SDL_GetSurfaceBlendMode");
    hd_sdl.get_alpha_mod = (int(__cdecl *)(void *, unsigned char *))GetProcAddress(sdl, "SDL_GetSurfaceAlphaMod");
    hd_sdl.get_color_mod = (int(__cdecl *)(void *, unsigned char *, unsigned char *, unsigned char *))GetProcAddress(
        sdl, "SDL_GetSurfaceColorMod");
    blit_slot = sp_import(module, "SDL_UpperBlit");
    free_slot = sp_import(module, "SDL_FreeSurface");
    create_slot = sp_import(module, "SDL_CreateRGBSurface");
    convert_slot = sp_import(module, "SDL_ConvertSurface");
    if (hd_sdl.get_blend == NULL || hd_sdl.get_alpha_mod == NULL || hd_sdl.get_color_mod == NULL || blit_slot == NULL ||
        free_slot == NULL || create_slot == NULL || convert_slot == NULL || *blit_slot == NULL || *free_slot == NULL ||
        *create_slot == NULL || *convert_slot == NULL) {
        return;
    }
    chain = vvfp_site_holds(HD_VF1[HD_EX].va, HD_VF1[HD_EX].bytes, HD_VF1[HD_EX].len) ? NULL : hd_skin_chain();
    for (i = 0; i < HD_SITES; ++i) {
        if (i == HD_EX && chain != NULL) continue;
        if (!vvfp_site_holds(HD_VF1[i].va, HD_VF1[i].bytes, HD_VF1[i].len)) {
            hd_log("HD Graphics did not start: the game's drawing code at %08X is not as expected.", HD_VF1[i].va);
            return;
        }
    }
    tramps = vvfp_code_page_alloc(4096);
    if (tramps == NULL) return;
    for (i = 0; i < HD_SITES; ++i) {
        if (i != HD_EX || chain == NULL) hd_trampoline(&HD_VF1[i], tramps + 32 * i);
    }
    if (!vvfp_code_page_seal(tramps, 4096)) return;
    hd_load_orig = (hd_load_fn)(void *)(tramps + 32 * HD_LOAD);
    hd_ex_orig = (hd_ex_fn)(void *)(tramps + 32 * HD_EX);
    hd_tint_orig = (hd_tint_fn)(void *)(tramps + 32 * HD_TINT);
    hd_rect_orig = (hd_rect_fn)(void *)(tramps + 32 * HD_RECT);
    hd_line_orig = (hd_line_fn)(void *)(tramps + 32 * HD_LINE);
    hd_font_orig = (hd_font_fn)(void *)(tramps + 32 * HD_FONT);
    hd_gline_orig = (hd_gline_fn)(void *)(tramps + 32 * HD_GLINE);
    hd_amask_orig = (hd_amask_fn)(void *)(tramps + 32 * HD_AMASK);
    hd_blit_next = (hd_blit_fn)*blit_slot;
    hd_free_next = (hd_free_fn)*free_slot;
    hd_create_next = (hd_create_fn)*create_slot;
    hd_convert_next = (hd_convert_fn)*convert_slot;
    hd_reg_init(&hd_reg, hd_release_surf);
    for (i = n = 0; i < HD_SITES; ++i) {
        if (i == HD_EX && chain != NULL) continue;
        vvfp_site_branch(&sites[n++], HD_VF1[i].va, HD_VF1[i].len, HD_VF1[i].bytes, 0xE9, HOOKS[i]);
    }
    if (chain != NULL) {   /* after Skin Tones' own hook, before the game's routine */
        void *next = chain((void *)hd_ex, hd_row_kept, hd_row_freed);
        if (next == NULL) return;
        hd_ex_orig = (hd_ex_fn)next;
    }
    if (!vvfp_install_sites(sites, n)) {
        if (chain != NULL) chain((void *)hd_ex_orig, NULL, NULL);   /* Skin Tones goes straight on again */
        return;
    }
    sp_set(blit_slot, (void *)hd_upper_blit);
    sp_set(free_slot, (void *)hd_free);
    sp_set(create_slot, (void *)hd_create);
    sp_set(convert_slot, (void *)hd_convert);
    hd_hooked = 1;
    hd_sdl_module = sdl;
    if (hd_scale > 1) hd_ask_max_tex();
    if (hd_scale > 1 && !hd_art_open(hd_scale)) {
        HD_NOTE("no HD art for %dx: the original art is drawn, filtered", hd_scale);
        hd_log("HD Graphics %dx started without HD art (none installed for %dx): the original art is drawn, smoothed.",
               hd_scale, hd_scale);
    } else if (hd_scale > 1) {
        unsigned long long set = 0;
        for (i = 0; i < hd_narts; ++i) {
            if (hd_arts[i].state >= 0) set += (unsigned long long)hd_arts[i].tw * (unsigned long long)hd_arts[i].th * 4;
        }
        hd_set_mb = (unsigned int)((set + (1u << 20) - 1) >> 20);
        if (!hd_jobs_start()) {
            hd_log("HD art loads in the frame that first draws it (no loading thread could be started).");
        }
        hd_log("HD Graphics %dx started: %d HD pictures installed (%u MB of textures); graphics memory budget %u MB "
               "(pictures not drawn lately are released past it and load again when drawn).", hd_scale, hd_narts,
               hd_set_mb, hd_budget_mb);
        if (hd_dev != NULL) hd_fit_budget();
    }
#if HD_DEBUG
    hd_dbg_started();
#endif
}
