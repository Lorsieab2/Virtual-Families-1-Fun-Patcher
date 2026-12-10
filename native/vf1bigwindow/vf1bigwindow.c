/* vf1bigwindow.dll -- "Big Game Window (1024x768)": the game's window opens at 1024x768 instead of 800x600, and comes
   back at 1024x768 after full screen (the owner, 2026-12-05, after seeing it in a live test with Sharp Full Screen
   Picture on: "Wow I like how VF1's window's so big! I want that for all games!!"; asked whether it should be big
   even with the AI 4K Filter off: "Always big").

   It is the window-size part of vf1sharp.dll (Sharp Full Screen Picture (AI 4K Filter)), moved into a companion of its
   own so the window is big whether the filter is on or off (one feature per companion DLL).  vf1sharp.dll no longer
   changes the window's size; with both on, the filter draws in this companion's 1024x768 window.

   THE STOCK GAME.  Virtual Families 1 makes one resizable 800x600 SDL window (ldwGame's window setup 0x408460:
   SDL_CreateWindow 0x408552) and lets SDL 2.0.3 stretch its 800x600 picture over it (SDL_RenderSetLogicalSize
   0x4085BD).  When it leaves full screen it puts the window back to the size and place it keeps (+0x48 / +0x4C and
   +0x40 / +0x44 of its window object): SDL_SetWindowSize at 0x404789 and 0x409427, each followed by
   SDL_SetWindowPosition (0x40479A, 0x409438).

   WHAT THIS COMPANION DOES.
     * When it starts, a window of the game's own 800x600 (not full screen, not maximized) is made 1024x768 about the
       same middle.  (A game that starts in full screen -- ldw.ini FullScreen=1 -- gets it when it leaves full screen.)
     * Its SDL_SetWindowSize import gives 1024x768 whenever the game asks for its own 800x600 (leaving full screen);
       the SDL_SetWindowPosition right after it then keeps that window's middle, below the top of the screen's work
       area so the title bar can still be reached.  Any other size or place is the game's.
     * The game is not DPI aware, so Windows shows the window at 1024x768 times its display scaling: as big on the
       screen as with Sharp Full Screen Picture before (the size the owner liked).
     * The picture still fills the window through SDL's logical size (800x600, letterboxed by SDL), and the mouse is
       mapped onto it by vf1fsmouse.dll (Fix Vanilla Game Bugs): the game asks SDL where the pointer is, and SDL
       2.0.3 answers that in window pixels.  So this companion installs nothing unless vf1fsmouse.dll is
       already installed: a big window never comes with a mouse that is off.

   ALL OR NONE.  Installed only when SDL2.dll is loaded and reports 2.0.3; vf1fsmouse.dll is loaded and installed;
   the game's SDL_SetWindowSize and SDL_SetWindowPosition imports still hold SDL2.dll's own addresses; the game's two
   SDL_SetWindowSize calls are calls of that import (another build of the game installs nothing); and SDL has exactly
   one window, with a renderer whose logical size is the game's 800x600.  No byte of the game's code or of SDL2.dll is
   written: two entries of the game's import table.  Started by vf1fun.dll (VF1Fun_Startup, theGame::Init's slot,
   before the real Init, after vf1fsmouse.dll), on the game's own thread, only while the setting is on.  Game files,
   art and saves are untouched; no file is read or written, no text, no debug output. */
#include <windows.h>
#include <string.h>

#define BW_FRAME_W 800           /* the game's window and picture */
#define BW_FRAME_H 600
#define BW_WINDOW_W 1024         /* New Believers' window, for every game (the owner, 2026-11-27 and 2026-12-05) */
#define BW_WINDOW_H 768
#define BW_WINDOWPOS_SPECIAL 0x1FFF0000u   /* SDL_WINDOWPOS_UNDEFINED / CENTERED, any display */

/* The game's two SDL_SetWindowSize calls (leaving full screen): Virtual Families 1.01.00. */
static const unsigned int BW_SIZE_CALLS[2] = {0x404789u, 0x409427u};

typedef struct {
    unsigned char major, minor, patch;
} bw_sdl_version;
typedef void(__cdecl *bw_get_version_fn)(bw_sdl_version *);
typedef void(__cdecl *bw_window_xy_fn)(void *, int, int);
typedef void(__cdecl *bw_get_xy_fn)(void *, int *, int *);
typedef unsigned int(__cdecl *bw_window_flags_fn)(void *);
typedef void *(__cdecl *bw_window_from_id_fn)(unsigned int);
typedef void *(__cdecl *bw_get_renderer_fn)(void *);
typedef void(__cdecl *bw_logical_size_fn)(void *, int *, int *);
typedef int(__cdecl *bw_wm_info_fn)(void *, void *);
typedef int(__cdecl *bw_installed_fn)(void);

static bw_window_xy_fn g_set_window_size;
static bw_window_xy_fn g_set_window_position;
static HWND g_hwnd;
static int g_grew;              /* the last SDL_SetWindowSize was the game's 800x600, given 1024x768 */
static int g_installed;
#ifdef VF1_TEST
static HMODULE g_test_module;   /* the harness's copy of the game, instead of this process's executable */
#endif

static HMODULE bw_sdl(void) {
    HMODULE sdl = GetModuleHandleA("SDL2.dll");
    bw_get_version_fn get_version;
    bw_sdl_version version;
    if (sdl == NULL) {
        return NULL;
    }
    get_version = (bw_get_version_fn)GetProcAddress(sdl, "SDL_GetVersion");
    if (get_version == NULL) {
        return NULL;
    }
    version.major = version.minor = version.patch = 0;
    get_version(&version);
    return version.major == 2 && version.minor == 0 && version.patch == 3 ? sdl : NULL;
}

/* 1 when Fix Vanilla Game Bugs' mouse fix is loaded and installed: it maps the mouse onto the picture in a window
   bigger than 800x600.  Only if it is already loaded (this companion loads no DLL). */
static int bw_mouse_fix_installed(void) {
    HMODULE mouse = GetModuleHandleA("vf1fsmouse.dll");
    bw_installed_fn installed;
    if (mouse == NULL) {
        return 0;
    }
    installed = (bw_installed_fn)GetProcAddress(mouse, "VF1FullscreenMouse_Installed");
    return installed != NULL && installed() == 1;
}

/* The game's import table entry for SDL2.dll's `name`, or NULL. */
static void **bw_import(HMODULE module, const char *name) {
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

/* 1 when `site` is `call <thunk>` and the thunk is `jmp dword ptr [slot]`. */
static int bw_calls_slot(unsigned int site, void **slot) {
    const unsigned char *s = (const unsigned char *)(UINT_PTR)site;
    const unsigned char *thunk;
    if (s[0] != 0xE8) {
        return 0;
    }
    thunk = s + 5 + *(const int *)(s + 1);
    return thunk[0] == 0xFF && thunk[1] == 0x25 && *(void *const *)(thunk + 2) == (void *)slot;
}

static void bw_set(void **slot, void *value) {
    DWORD old;
    if (VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &old)) {
        *slot = value;
        VirtualProtect(slot, sizeof *slot, old, &old);
    }
}

/* The game puts its window back to its own 800x600 (leaving full screen, 0x404789 / 0x409427): New Believers'
   1024x768 instead.  Any other size is the game's. */
static void __cdecl bw_set_window_size(void *window, int w, int h) {
    g_grew = w == BW_FRAME_W && h == BW_FRAME_H;
    if (g_grew) {
        w = BW_WINDOW_W;
        h = BW_WINDOW_H;
    }
    g_set_window_size(window, w, h);
}

/* The window's place the game kept for its 800x600 window, right after that size was given 1024x768: the same
   middle, kept below the top of the screen's work area so the title bar can still be reached. */
static void bw_same_middle(int *x, int *y) {
    HMONITOR monitor;
    MONITORINFO info;
    if (((unsigned int)*x & 0xFFFF0000u) == BW_WINDOWPOS_SPECIAL || ((unsigned int)*y & 0xFFFF0000u) == BW_WINDOWPOS_SPECIAL) {
        return;   /* SDL's own "centered" / "undefined": SDL places it */
    }
    *x -= (BW_WINDOW_W - BW_FRAME_W) / 2;
    *y -= (BW_WINDOW_H - BW_FRAME_H) / 2;
    monitor = g_hwnd != NULL ? MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTONEAREST) : NULL;
    info.cbSize = sizeof info;
    if (monitor != NULL && GetMonitorInfoW(monitor, &info)) {
        int top = info.rcWork.top + GetSystemMetrics(SM_CYCAPTION) + GetSystemMetrics(SM_CYSIZEFRAME);
        if (*x < info.rcWork.left) {
            *x = info.rcWork.left;
        }
        if (*y < top) {
            *y = top;
        }
    }
}

static void __cdecl bw_set_window_position(void *window, int x, int y) {
    if (g_grew) {
        g_grew = 0;
        bw_same_middle(&x, &y);
    }
    g_set_window_position(window, x, y);
}

/* The game's one SDL window (ids are given from 1 up; exactly one window with a renderer must be there), else NULL. */
static void *bw_game_window(HMODULE sdl, bw_get_renderer_fn get_renderer) {
    bw_window_from_id_fn from_id = (bw_window_from_id_fn)GetProcAddress(sdl, "SDL_GetWindowFromID");
    void *found = NULL;
    unsigned int id;
    int windows = 0;
    if (from_id == NULL) {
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
__declspec(dllexport) int __cdecl VF1BigWindow_Installed(void) {
    return g_installed;
}

#ifdef VF1_TEST
/* The harness runs a copy of the game's own code mapped into its process: look at that copy's imports. */
__declspec(dllexport) void __cdecl VF1BigWindow_TestUseModule(HMODULE module) {
    g_test_module = module;
}
#endif

/* Called once by vf1fun.dll from theGame::Init's slot, before the real Init, on the game's own thread, after
   vf1fsmouse.dll, only while the setting is on.  1 when installed; 0 (the stock window) otherwise. */
__declspec(dllexport) int __cdecl VF1BigWindow_Startup(void) {
    HMODULE sdl, module;
    void **size_slot, **position_slot, *window;
    bw_get_renderer_fn get_renderer;
    bw_logical_size_fn logical_size;
    bw_get_xy_fn get_size, get_position;
    bw_window_flags_fn window_flags;
    bw_wm_info_fn wm_info;
    unsigned char info[64];
    int i, lw = 0, lh = 0;
    if (g_installed) {
        return 1;
    }
    sdl = bw_sdl();
    if (sdl == NULL || !bw_mouse_fix_installed()) {
        return 0;
    }
    module = GetModuleHandleW(NULL);
#ifdef VF1_TEST
    if (g_test_module != NULL) {
        module = g_test_module;
    }
#endif
    size_slot = bw_import(module, "SDL_SetWindowSize");
    position_slot = bw_import(module, "SDL_SetWindowPosition");
    if (size_slot == NULL || *size_slot != (void *)GetProcAddress(sdl, "SDL_SetWindowSize") ||
        position_slot == NULL || *position_slot != (void *)GetProcAddress(sdl, "SDL_SetWindowPosition")) {
        return 0;   /* not SDL2.dll's own any more: someone else's hook */
    }
    for (i = 0; i < 2; ++i) {
        if (!bw_calls_slot(BW_SIZE_CALLS[i], size_slot)) {
            return 0;   /* another build of the game */
        }
    }
    get_renderer = (bw_get_renderer_fn)GetProcAddress(sdl, "SDL_GetRenderer");
    logical_size = (bw_logical_size_fn)GetProcAddress(sdl, "SDL_RenderGetLogicalSize");
    get_size = (bw_get_xy_fn)GetProcAddress(sdl, "SDL_GetWindowSize");
    get_position = (bw_get_xy_fn)GetProcAddress(sdl, "SDL_GetWindowPosition");
    window_flags = (bw_window_flags_fn)GetProcAddress(sdl, "SDL_GetWindowFlags");
    wm_info = (bw_wm_info_fn)GetProcAddress(sdl, "SDL_GetWindowWMInfo");
    if (get_renderer == NULL || logical_size == NULL || get_size == NULL || get_position == NULL ||
        window_flags == NULL || wm_info == NULL) {
        return 0;
    }
    window = bw_game_window(sdl, get_renderer);
    if (window == NULL) {
        return 0;   /* no window yet, or more than one: not the game as it starts */
    }
    logical_size(get_renderer(window), &lw, &lh);
    if (lw != BW_FRAME_W || lh != BW_FRAME_H) {
        return 0;   /* the picture is not the game's 800x600: SDL would not fit it to a bigger window */
    }
    ZeroMemory(info, sizeof info);
    info[0] = 2;   /* SDL_VERSION 2.0.3 */
    info[2] = 3;
    if (!wm_info(window, info) || *(HWND *)(info + 8) == NULL) {
        return 0;
    }
    g_hwnd = *(HWND *)(info + 8);
    g_set_window_size = (bw_window_xy_fn)*size_slot;
    g_set_window_position = (bw_window_xy_fn)*position_slot;
    bw_set(size_slot, (void *)bw_set_window_size);
    bw_set(position_slot, (void *)bw_set_window_position);
    g_installed = 1;
    /* A window of the game's own 800x600 (not full screen, not maximized): New Believers' 1024x768, same middle. */
    if ((window_flags(window) & (0x1u | 0x80u)) == 0) {   /* SDL_WINDOW_FULLSCREEN, SDL_WINDOW_MAXIMIZED */
        int w = 0, h = 0, x = 0, y = 0;
        get_size(window, &w, &h);
        get_position(window, &x, &y);
        if (w == BW_FRAME_W && h == BW_FRAME_H) {
            bw_set_window_size(window, w, h);
            bw_set_window_position(window, x, y);
        }
    }
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
