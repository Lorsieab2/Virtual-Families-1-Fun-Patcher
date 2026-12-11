/* vf1hdart.dll -- "HD Upscaled Art" (LDW Ultimate HD Remaster): Virtual Families 1 drawn with its pictures made 4x
   bigger by waifu2x, into a 3200x2400 picture shown fitted to the window (the picture kit's Upscaled Art,
   native/common/upscaled_art.h, the Fish and Plant Tycoon Fix Patcher's byte for byte; the owner, 2026-12-10: "optimize
   the game speed ... as much as possible").  Active only while "Sharp Picture.ini" beside this DLL says
   Style=upscaled-art and the art is in "Upscaled Art\" beside it.  The AI 4K Filter (vf1sharp.dll) stays the
   fallback: whatever this companion does not show, it shows.

   THE GAME.  Virtual Families 1.01.00 (no ASLR: fixed addresses) is an SDL 2.0.3 game; its 800x600 ARGB8888 picture
   is an SDL surface at the game window's +0x30, handed to SDL once a frame by the frame routine 0x404670
   (SDL_UpdateTexture, SDL_RenderClear, SDL_RenderCopy, SDL_RenderPresent; vf1sharp.dll's wrappers by now).  Every
   picture comes from one loader, ldwImageImpl(name) 0x40B350 (thiscall, ret 4; the SDL surface at the object's +0).
   Pictures reach the screen through SDL_UpperBlit (the plain blitter 0x404BC0, the text, vf1text.dll) and the
   scaled/faded blitter BlitRectWithAlpha 0x404C30 (thiscall: surface, x, y, ldwRect l/t/r/b, alpha, scale,
   centred; ret 28h; SDL_UpperBlit itself at scale 1 and alpha 1).  The text's colored copies come from the font tint
   0x402940 (thiscall: font, colour 0x??BBGGRR; ret 4; white is the font's sheet itself).  The day's haze and the
   night are the fill 0x403B40 (thiscall: window, ldwRect *, r, g, b, alpha as floats 0..1; ret 14h; SDL_FillRect at
   alpha 1, else its own blend), clipped to the window's clip rectangle at +0x60.  Anything else (lines, the lamps'
   screen copies, pixel writes) is caught by the screen's check (upscaled_art.h, NEVER WRONG).

   THE HOOKS (all checked first, then written, or none):
     0x40B350 (81 EC 40 01 00 00): loader() runs the loader and notes the surface's picture name (ua_loaded).
     0x404C30: blit_ex() runs the blitter and notes the same draw (ua_drew, or the plain blit's ua_after_blit).  With
       Skin Tones installed the entry is vf1skin.dll's: it rewrites the arguments for a toned person, so this companion
       sits between it and the game (VF1Skin_ChainBlit) and sees the arguments the game draws with.  Otherwise its own
       entry jump (83 EC 5C D9 EE stock).
     0x402940 (83 EC 0C 56 8B F1): tint() notes a colored copy with its sheet (ua_recolored).
     0x403B40 (83 EC 14 55 56): fill() mirrors the fill (ua_filled; ua_sync first under a blended one).
     SDL_UpperBlit, SDL_FreeSurface (SDL2.dll's own), SDL_UpdateTexture and SDL_RenderPresent (vf1sharp.dll's
       wrappers): import slots of the game.
   Skin Tones' toned rows (one-row recolored copies swapped in at 0x404C30) are told to this companion as they are
   made and let go (VF1Skin_NoteRows).  A toned row's art is the kit's to make from the sheet's art and the
   patcher's skin data beside it (ua_toned); a sheet without them is made from the screen, in the right colors.

   THE PICTURE.  While the window is bigger or smaller than 800x600 and not minimized, the frame's SDL_UpdateTexture
   is held, not done (nothing shows SDL's texture or vf1sharp.dll's copy; made only if the frame falls back), and
   SDL_RenderPresent shows the shadow with this companion's own
   Direct3D 9Ex device, fitted exactly as vf1sharp.dll fits its picture (black bars or stretch, Sharp Picture.ini
   Stretch=), and vf1sharp.dll's VF1SharpPicture_Rect reports this fit (VF1HDArt_Rect) so the mouse lands where it
   did.  At 800x600, or if anything fails (then for the session), the frame goes on to vf1sharp.dll as before.

   Started by vf1fun.dll from theGame::Init's slot after vf1skin.dll and only while Sharp Full Screen Picture is on,
   on the game's own thread.  Game files, art and saves are untouched; no log, nothing written, no debug output. */
#define UA_SDL2 1
#pragma warning(disable : 4505)   /* unused static functions of the shared header */
#include "upscaled_art.h"

#define LOADER_VA 0x0040B350u
#define BLIT_VA 0x00404C30u
#define TINT_VA 0x00402940u
#define FILL_VA 0x00403B40u
#define WINDOW_SCREEN 0x30
#define WINDOW_CLIP 0x60
#define FONT_IMAGE 0x0C

static const unsigned char LOADER_STOCK[6] = {0x81, 0xEC, 0x40, 0x01, 0x00, 0x00};
static const unsigned char BLIT_STOCK[5] = {0x83, 0xEC, 0x5C, 0xD9, 0xEE};
static const unsigned char TINT_STOCK[6] = {0x83, 0xEC, 0x0C, 0x56, 0x8B, 0xF1};
static const unsigned char FILL_STOCK[5] = {0x83, 0xEC, 0x14, 0x55, 0x56};

typedef void *(__fastcall *loader_fn)(void *self, void *edx, const char *name);
typedef void *(__fastcall *tint_fn)(void *font, void *edx, unsigned int colour);
typedef void(__fastcall *blit_fn)(void *self, void *edx, void *src, int x, int y, int l, int t, int r, int b,
                                  float alpha, float scale, int centred);
typedef void(__fastcall *fill_fn)(void *self, void *edx, int *rect, float r, float g, float b, float a);
typedef int(__cdecl *upper_blit_fn)(void *src, const int *sr, void *dst, int *dr);
typedef void(__cdecl *free_fn)(void *surface);
typedef int(__cdecl *update_fn)(void *texture, const void *rect, const void *pixels, int pitch);
typedef void(__cdecl *present_fn)(void *renderer);
typedef int(__cdecl *rect_fn)(int *x, int *y, int *w, int *h);
typedef void(__cdecl *row_note_fn)(void *row, void *sheet, int x, int y, int tone);
typedef void *(__cdecl *chain_blit_fn)(void *handler);
typedef int(__cdecl *note_rows_fn)(row_note_fn note);
typedef int(__cdecl *installed_fn)(void);
typedef void(__cdecl *use_rect_fn)(rect_fn rect);
typedef void *(__cdecl *window_from_id_fn)(unsigned int);
typedef void *(__cdecl *get_renderer_fn)(void *);
typedef int(__cdecl *wm_info_fn)(void *, void *);

static HMODULE g_self;
static blit_fn g_blit_next;             /* the game's blitter: our trampoline, or vf1skin.dll's */
static upper_blit_fn g_upper_blit;
static free_fn g_free;
static update_fn g_update_next;
static present_fn g_present_next;
static int g_installed;
static int g_in_ex;                     /* inside 0x404C30: its own SDL_UpperBlit is not noted twice */
static void *g_screen;                  /* the game's screen surface (the window's +0x30) */
static HWND g_hwnd;
static int g_stretch;
static int g_showing;                   /* the last frame was shown by this companion */
static int g_frame;                     /* this frame's picture went to SDL itself (ours to show) */

/* ---- the game's own code after each hooked entry ------------------------------------------------------------- */

__declspec(naked) static void loader_stock(void) {
    __asm {
        sub esp, 0x140
        mov eax, 0x0040B356
        jmp eax
    }
}

__declspec(naked) static void blit_stock(void) {
    __asm {
        sub esp, 0x5C
        fldz
        mov eax, 0x00404C35
        jmp eax
    }
}

__declspec(naked) static void tint_stock(void) {
    __asm {
        sub esp, 0x0C
        push esi
        mov esi, ecx
        mov eax, 0x00402946
        jmp eax
    }
}

__declspec(naked) static void fill_stock(void) {
    __asm {
        sub esp, 0x14
        push ebp
        push esi
        mov eax, 0x00403B45
        jmp eax
    }
}

/* ---- the screen ---------------------------------------------------------------------------------------------- */

/* The screen locked, its pixels for upscaled_art.h; 0 when it cannot be. */
static int lock_screen(void) {
    if (g_screen == NULL || ua_fn.lock(g_screen) != 0) return 0;
    ua_screen = (const unsigned char *)UA_PIXELS(g_screen);
    ua_screen_pitch = UA_PITCH(g_screen);
    if (ua_screen == NULL) {
        ua_fn.unlock(g_screen);
        return 0;
    }
    return 1;
}

/* Notes the window's screen surface (each draw's window holds it). */
static void *screen_of(void *window) {
    void *screen = window != NULL ? *(void **)((char *)window + WINDOW_SCREEN) : NULL;
    if (screen != NULL && screen != g_screen && UA_SURF_W(screen) == UA_W && UA_SURF_H(screen) == UA_H) {
        g_screen = screen;
        ua_stop();   /* a new screen: the shadow is made again from it */
    }
    return screen;
}

/* ---- the hooks ----------------------------------------------------------------------------------------------- */

static void *__fastcall loader(void *self, void *edx, const char *name) {
    void *result = ((loader_fn)(void *)loader_stock)(self, edx, name);
    __try {
        if (self != NULL && *(void **)self != NULL) ua_loaded(*(void **)self, name);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
    return result;
}

static void *__fastcall tint(void *font, void *edx, unsigned int colour) {
    void *made = ((tint_fn)(void *)tint_stock)(font, edx, colour);
    __try {
        void *image = font != NULL ? *(void **)((char *)font + FONT_IMAGE) : NULL;
        void *sheet = image != NULL ? *(void **)image : NULL;   /* 0x40B6C0: the image's surface */
        if (made != NULL && sheet != NULL && made != sheet) {
            ua_recolored(made, sheet, ((colour & 0xFFu) << 16) | (colour & 0xFF00u) | ((colour >> 16) & 0xFFu));
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
    return made;
}

/* BlitRectWithAlpha's rectangle on the screen, as the game makes it (VF1.exe 0x404D0D..0x404D65): the scaled size
   truncated, centred on the unscaled one when asked (signed division). */
static int ex_rect(int x, int y, int sw, int sh, float scale, int centred, int r[4]) {
    int w = (int)((float)sw * scale), h = (int)((float)sh * scale);
    if (w <= 0 || h <= 0) return 0;
    if (centred) {
        x -= (w - sw) / 2;
        y -= (h - sh) / 2;
    }
    r[0] = x;
    r[1] = y;
    r[2] = w;
    r[3] = h;
    return 1;
}

static void __fastcall blit_ex(void *self, void *edx, void *src, int x, int y, int l, int t, int r, int b,
                               float alpha, float scale, int centred) {
    int mirror = 0, plain = 0, c[6], rect[4];
    if (ua_live && !ua_failed && src != NULL) {
        __try {
            void *dst = screen_of(self);
            if (dst == g_screen && dst != NULL && src != dst && scale > 0.0f && alpha > 0.0f && lock_screen()) {
                plain = scale == 1.0f && alpha == 1.0f;
                if (plain) {
                    int sr[4];
                    sr[0] = l;
                    sr[1] = t;
                    sr[2] = r - l;
                    sr[3] = b - t;
                    mirror = ua_clip_blit(src, sr, dst, x, y, c);
                    if (mirror) ua_before(src, c);
                } else {
                    mirror = ex_rect(x, y, r - l, b - t, scale, centred & 0xFF, rect);
                    if (mirror) ua_sync(rect[0] - 1, rect[1] - 1, rect[2] + 2, rect[3] + 2);
                }
                ua_fn.unlock(g_screen);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            mirror = 0;
        }
    }
    ++g_in_ex;
    g_blit_next(self, edx, src, x, y, l, t, r, b, alpha, scale, centred);
    --g_in_ex;
    if (mirror && ua_fn.lock(src) == 0) {
        if (lock_screen()) {
            __try {
                if (plain) {
                    ua_after_blit(src, c);
                } else {
                    ua_drew(src, l, t, r - l, b - t, rect[0], rect[1], rect[2], rect[3], alpha, 0xFFFFFFu,
                            UA_DREW_BLEND, 1);
                }
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                ua_fail();
            }
            ua_fn.unlock(g_screen);
        }
        ua_fn.unlock(src);
    }
}

/* A colour channel as the fill makes it: trunc(f * 255), its low byte (VF1.exe 0x403BA6..0x403C26). */
static unsigned int channel(float f) {
    return (unsigned int)(int)(f * 255.0) & 0xFFu;
}

static void __fastcall fill(void *self, void *edx, int *rect, float r, float g, float b, float a) {
    int box[4], mirror = 0, blend = a != 1.0f;
    if (ua_live && !ua_failed && rect != NULL && a > 0.0f) {
        __try {
            const int *clip = (const int *)((char *)self + WINDOW_CLIP);   /* left, top, right, bottom */
            box[0] = rect[0];
            box[1] = rect[1];
            box[2] = rect[2];
            box[3] = rect[3];
            if (screen_of(self) == g_screen && g_screen != NULL && box[0] <= clip[2] && box[2] >= clip[0] &&
                box[1] <= clip[3] && box[3] >= clip[1]) {   /* the game's own test (0x403B4E..0x403B7C) */
                if (box[0] < clip[0]) box[0] = clip[0];
                if (box[2] > clip[2]) box[2] = clip[2];
                if (box[1] < clip[1]) box[1] = clip[1];
                if (box[3] > clip[3]) box[3] = clip[3];
                mirror = box[2] > box[0] && box[3] > box[1];
                if (mirror && blend && lock_screen()) {
                    ua_sync(box[0], box[1], box[2] - box[0], box[3] - box[1]);
                    ua_fn.unlock(g_screen);
                }
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            mirror = 0;
        }
    }
    ((fill_fn)(void *)fill_stock)(self, edx, rect, r, g, b, a);
    if (mirror && lock_screen()) {
        __try {
            ua_filled(box[0], box[1], box[2] - box[0], box[3] - box[1],
                      ((blend ? channel(a) : 0xFFu) << 24) | (channel(r) << 16) | (channel(g) << 8) | channel(b), blend);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            ua_fail();
        }
        ua_fn.unlock(g_screen);
    }
}

static int __cdecl hook_upper_blit(void *src, const int *sr, void *dst, int *dr) {
    int mirror = 0, c[6], result;
    if (ua_live && !ua_failed && !g_in_ex && src != NULL && dst != NULL && dst == g_screen && src != dst) {
        __try {
            if (lock_screen()) {
                mirror = ua_clip_blit(src, sr, dst, dr != NULL ? dr[0] : 0, dr != NULL ? dr[1] : 0, c);
                if (mirror) ua_before(src, c);
                ua_fn.unlock(g_screen);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            mirror = 0;
        }
    }
    result = g_upper_blit(src, sr, dst, dr);
    if (mirror && result == 0 && ua_fn.lock(src) == 0) {
        if (lock_screen()) {
            __try {
                ua_after_blit(src, c);
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                ua_fail();
            }
            ua_fn.unlock(g_screen);
        }
        ua_fn.unlock(src);
    }
    return result;
}

static void __cdecl hook_free(void *surface) {
    if (surface != NULL) {
        __try {
            ua_forget(surface);
            if (surface == g_screen) {
                g_screen = NULL;
                ua_stop();
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    g_free(surface);
}

/* Skin Tones' toned rows (VF1Skin_NoteRows): a row made from `sheet` at (x, y) in `tone` (its art: the sheet's art
   toned by the kit from the patcher's skin data, ua_toned), or let go (tone 0: forgotten, as a freed row's address
   can be a new surface's).  A sheet without art or skin data is made from the screen, in the right colors. */
static void __cdecl skin_row(void *row, void *sheet, int x, int y, int tone) {
    __try {
        if (row == NULL) return;
        if (sheet != NULL && tone > 0) {
            ua_toned(row, sheet, tone, x, y);
        } else {
            ua_forget(row);
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

/* ---- showing the frame --------------------------------------------------------------------------------------- */

/* The window's client size when the shadow should be shown: not minimized and not the game's own 800x600. */
static int client(int *cw, int *ch) {
    RECT rc;
    if (g_hwnd == NULL || IsIconic(g_hwnd) || !GetClientRect(g_hwnd, &rc) || rc.right <= 0 || rc.bottom <= 0) return 0;
    if (rc.right == UA_W && rc.bottom == UA_H) return 0;
    *cw = rc.right;
    *ch = rc.bottom;
    return 1;
}

/* For vf1sharp.dll (VF1SharpPicture_UseRect): the picture's place in the window while this companion shows it. */
__declspec(dllexport) int __cdecl VF1HDArt_Rect(int *x, int *y, int *w, int *h) {
    int cw, ch;
    if (!g_showing || ua_failed || !client(&cw, &ch)) return 0;
    ua_fit(cw, ch, g_stretch, 0, x, y, w, h);
    return 1;
}

/* The frame's upload, held while this companion shows the frame (its picture is drawn from the shadow, so neither
   SDL's texture nor vf1sharp.dll's copy is used: no 800x600 upload a frame); made only if the frame falls back. */
static void *g_held_texture;
static const void *g_held_pixels;
static int g_held_pitch;

static int __cdecl hook_update(void *texture, const void *rect, const void *pixels, int pitch) {
    int cw, ch;
    g_frame = 0;
    if (!ua_failed && rect == NULL && g_screen != NULL && pixels == UA_PIXELS(g_screen) && client(&cw, &ch)) {
        g_frame = 1;
        g_held_texture = texture;
        g_held_pixels = pixels;
        g_held_pitch = pitch;
        return 0;
    }
    return g_update_next(texture, rect, pixels, pitch);
}

/* Shows this frame from the shadow; 1 when it is on the screen. */
static int present(void) {
    int cw, ch, x, y, w, h, ok = 0;
    if (!g_frame || !client(&cw, &ch) || !lock_screen()) return 0;
    __try {
        ok = ua_live ? 1 : ua_start();
        if (ok) {
            ua_fit(cw, ch, g_stretch, 0, &x, &y, &w, &h);   /* vf1sharp.dll's fit (sp_fit, sp_round 0) */
            ok = ua_show(g_hwnd, cw, ch, x, y, w, h, 1);
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        ok = 0;
    }
    ua_fn.unlock(g_screen);
    if (!ok) ua_fail();
    return ok;
}

static void __cdecl hook_present(void *renderer) {
    if (!ua_failed && g_frame) {
        int ok = 0;
        __try {
            ok = present();
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            ua_fail();
            ok = 0;
        }
        g_frame = 0;
        g_showing = ok;
        if (ok) return;
        g_update_next(g_held_texture, NULL, g_held_pixels, g_held_pitch);   /* the held upload, for the fallback */
    }
    if (!g_frame && g_showing && ua_live) {   /* back at 800x600 (or minimized): vf1sharp.dll shows the frames */
        ua_stop();
        g_showing = 0;
    }
    g_present_next(renderer);
}

/* ---- install ------------------------------------------------------------------------------------------------- */

/* The game's import slot for SDL2.dll's `name`, or NULL. */
static void **import_slot(HMODULE module, const char *name) {
    const unsigned char *base = (const unsigned char *)module;
    const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    const IMAGE_DATA_DIRECTORY *dir = &nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    const IMAGE_IMPORT_DESCRIPTOR *d;
    if (dir->VirtualAddress == 0) return NULL;
    for (d = (const IMAGE_IMPORT_DESCRIPTOR *)(base + dir->VirtualAddress); d->Name != 0; ++d) {
        const IMAGE_THUNK_DATA *names;
        IMAGE_THUNK_DATA *slots;
        if (lstrcmpiA((const char *)(base + d->Name), "SDL2.dll") != 0 || d->OriginalFirstThunk == 0) continue;
        names = (const IMAGE_THUNK_DATA *)(base + d->OriginalFirstThunk);
        slots = (IMAGE_THUNK_DATA *)(base + d->FirstThunk);
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            if (!IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal) &&
                lstrcmpA((const char *)((const IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData))->Name, name) == 0) {
                return (void **)&slots->u1.Function;
            }
        }
    }
    return NULL;
}

/* 1 when `p` lies inside `module`'s image. */
static int inside(HMODULE module, const void *p) {
    const BYTE *base = (const BYTE *)module;
    const IMAGE_NT_HEADERS *nt;
    if (base == NULL) return 0;
    nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    return (const BYTE *)p >= base && (const BYTE *)p < base + nt->OptionalHeader.SizeOfImage;
}

static int holds(unsigned int va, const unsigned char *bytes, int n) {
    return memcmp((const void *)(UINT_PTR)va, bytes, (size_t)n) == 0;
}

/* An entry jump to `to` over `n` stolen bytes (nops after the jump). */
static int write_jump(unsigned int va, int n, const void *to) {
    unsigned char code[8];
    DWORD old, ignored;
    int i;
    code[0] = 0xE9;
    *(int *)(code + 1) = (int)((UINT_PTR)to - (va + 5));
    for (i = 5; i < n; ++i) code[i] = 0x90;
    if (!VirtualProtect((void *)(UINT_PTR)va, (SIZE_T)n, PAGE_EXECUTE_READWRITE, &old)) return 0;
    memcpy((void *)(UINT_PTR)va, code, (size_t)n);
    VirtualProtect((void *)(UINT_PTR)va, (SIZE_T)n, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)(UINT_PTR)va, (SIZE_T)n);
    return 1;
}

static void set_slot(void **slot, void *value) {
    DWORD old, ignored;
    if (VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &old)) {
        *slot = value;
        VirtualProtect(slot, sizeof *slot, old, &ignored);
    }
}

/* Sharp Picture.ini Stretch= (1 stretch, 0 black bars); with no such line settings.ini [SharpPicture] Fit=stretch:
   vf1sharp.dll's own rule (sp_read_settings). */
static void read_stretch(void) {
    wchar_t path[1024], fit[32];
    UINT stretch;
    g_stretch = 0;
    if (!ua_beside(g_self, path, L"Sharp Picture.ini")) return;
    stretch = GetPrivateProfileIntW(L"Sharp Picture", L"Stretch", 2, path);
    if (stretch == 0 || stretch == 1) {
        g_stretch = (int)stretch;
        return;
    }
    if (!ua_beside(g_self, path, L"settings.ini")) return;
    GetPrivateProfileStringW(L"SharpPicture", L"Fit", L"bars", fit, 32, path);
    g_stretch = lstrcmpiW(fit, L"stretch") == 0;
}

/* The game's one SDL window's HWND (vf1sharp.dll finds it the same way), else NULL. */
static HWND game_hwnd(HMODULE sdl) {
    window_from_id_fn from_id = (window_from_id_fn)GetProcAddress(sdl, "SDL_GetWindowFromID");
    wm_info_fn wm_info = (wm_info_fn)GetProcAddress(sdl, "SDL_GetWindowWMInfo");
    void *found = NULL;
    unsigned char info[64];
    unsigned int id;
    int windows = 0;
    if (from_id == NULL || wm_info == NULL) return NULL;
    for (id = 1; id <= 64; ++id) {
        void *window = from_id(id);
        if (window != NULL) {
            ++windows;
            found = window;
        }
    }
    if (windows != 1) return NULL;
    memset(info, 0, sizeof info);
    info[0] = 2;   /* SDL_VERSION 2.0.3 */
    info[2] = 3;
    if (!wm_info(found, info)) return NULL;
    return *(HWND *)(info + 8);
}

static int install(void) {
    HMODULE sdl = GetModuleHandleA("SDL2.dll"), sharp = GetModuleHandleA("vf1sharp.dll"), skin, game;
    installed_fn sharp_installed;
    use_rect_fn use_rect;
    chain_blit_fn chain = NULL;
    note_rows_fn note_rows = NULL;
    void **upper, **free_slot, **update, **present_slot;
    int own_blit;
    if (sdl == NULL || sharp == NULL || !ua_size(800, 600)) return 0;
    sharp_installed = (installed_fn)GetProcAddress(sharp, "VF1SharpPicture_Installed");
    use_rect = (use_rect_fn)GetProcAddress(sharp, "VF1SharpPicture_UseRect");
    if (sharp_installed == NULL || use_rect == NULL || !sharp_installed()) return 0;   /* no fallback, no present */
    ua_fn.lock = (int(__cdecl *)(void *))GetProcAddress(sdl, "SDL_LockSurface");
    ua_fn.unlock = (void(__cdecl *)(void *))GetProcAddress(sdl, "SDL_UnlockSurface");
    ua_fn.get_blend = (int(__cdecl *)(void *, int *))GetProcAddress(sdl, "SDL_GetSurfaceBlendMode");
    ua_fn.get_color_key = (int(__cdecl *)(void *, unsigned int *))GetProcAddress(sdl, "SDL_GetColorKey");
    ua_fn.get_alpha_mod = (int(__cdecl *)(void *, unsigned char *))GetProcAddress(sdl, "SDL_GetSurfaceAlphaMod");
    ua_fn.get_color_mod = (int(__cdecl *)(void *, unsigned char *, unsigned char *, unsigned char *))GetProcAddress(
        sdl, "SDL_GetSurfaceColorMod");
    if (ua_fn.lock == NULL || ua_fn.unlock == NULL || ua_fn.get_blend == NULL || ua_fn.get_color_key == NULL ||
        ua_fn.get_alpha_mod == NULL || ua_fn.get_color_mod == NULL) {
        return 0;
    }
    g_hwnd = game_hwnd(sdl);
    if (g_hwnd == NULL) return 0;
    game = GetModuleHandleW(NULL);
    upper = import_slot(game, "SDL_UpperBlit");
    free_slot = import_slot(game, "SDL_FreeSurface");
    update = import_slot(game, "SDL_UpdateTexture");
    present_slot = import_slot(game, "SDL_RenderPresent");
    if (upper == NULL || free_slot == NULL || update == NULL || present_slot == NULL) return 0;
    if (*upper != (void *)GetProcAddress(sdl, "SDL_UpperBlit") || *free_slot != (void *)GetProcAddress(sdl, "SDL_FreeSurface") ||
        !inside(sharp, *update) || !inside(sharp, *present_slot)) {
        return 0;   /* not SDL2.dll's own, or not vf1sharp.dll's wrappers: someone else's hook */
    }
    /* the entries: stock, except 0x404C30 may be vf1skin.dll's */
    skin = GetModuleHandleA("vf1skin.dll");
    if (skin != NULL) {
        chain = (chain_blit_fn)GetProcAddress(skin, "VF1Skin_ChainBlit");
        note_rows = (note_rows_fn)GetProcAddress(skin, "VF1Skin_NoteRows");
    }
    own_blit = holds(BLIT_VA, BLIT_STOCK, 5);
    if (!holds(LOADER_VA, LOADER_STOCK, 6) || !holds(TINT_VA, TINT_STOCK, 6) || !holds(FILL_VA, FILL_STOCK, 5)) return 0;
    if (!own_blit) {
        const unsigned char *at = (const unsigned char *)(UINT_PTR)BLIT_VA;
        if (chain == NULL || note_rows == NULL || at[0] != 0xE9 ||
            !inside(skin, (const void *)(UINT_PTR)(BLIT_VA + 5 + *(const int *)(at + 1)))) {
            return 0;   /* someone else's entry: nothing is installed */
        }
    }
    read_stretch();
    /* write: from here every check has passed */
    if (own_blit) {
        g_blit_next = (blit_fn)(void *)blit_stock;
        if (!write_jump(BLIT_VA, 5, (const void *)blit_ex)) return 0;
    } else {
        g_blit_next = (blit_fn)chain((void *)blit_ex);
        if (g_blit_next == NULL) return 0;
        note_rows(skin_row);
    }
    write_jump(LOADER_VA, 6, (const void *)loader);
    write_jump(TINT_VA, 6, (const void *)tint);
    write_jump(FILL_VA, 5, (const void *)fill);
    g_upper_blit = (upper_blit_fn)*upper;
    g_free = (free_fn)*free_slot;
    g_update_next = (update_fn)*update;
    g_present_next = (present_fn)*present_slot;
    set_slot(upper, (void *)hook_upper_blit);
    set_slot(free_slot, (void *)hook_free);
    set_slot(update, (void *)hook_update);
    set_slot(present_slot, (void *)hook_present);
    use_rect(VF1HDArt_Rect);
    return 1;
}

/* 1 when the hooks are installed (for the tests), else 0. */
__declspec(dllexport) int __cdecl VF1HDArt_Installed(void) {
    return g_installed;
}

/* Called once by vf1fun.dll from theGame::Init's slot, after vf1sharp.dll and vf1skin.dll, on the game's own thread,
   only while Sharp Full Screen Picture is on.  1 when installed; 0 (the AI 4K Filter, or the stock game) otherwise. */
__declspec(dllexport) int __cdecl VF1HDArt_Startup(void) {
    static int started;
    if (started) return g_installed;
    started = 1;
    __try {
        g_installed = ua_chosen(g_self) && install();
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        g_installed = 0;
    }
    return g_installed;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        g_self = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
