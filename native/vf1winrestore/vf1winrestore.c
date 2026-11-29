/* vf1winrestore.dll -- Fix Vanilla Game Bugs: the picture no longer freezes after the game window comes back from
   being minimized as a maximized window or in full screen.

   A port of the Virtual Villagers Fun Patcher's "VVFP Window Restore.dll" (its native/vvfp_window_restore/
   vvfp_window_restore.c, v1.35.101) to Virtual Families 1: the same check of SDL2.dll, the same message hook,
   nothing Villagers-only (VV's copy also starts two other Villagers companions; this one starts nothing).

   THE STOCK GAME.  Virtual Families 1 ships the very SDL2.dll the five Virtual Villagers games ship (SDL 2.0.3,
   FileVersion 2.0.3.0, SHA-256 D1972860...FABD) and draws through it the same way: its window is made resizable
   (SDL_CreateWindow flags 0x20, 0x408552), its full screen is "full screen desktop" (SDL_SetWindowFullscreen 0x1001,
   0x40475F), and every frame copies the game's picture into one streaming texture and calls SDL_RenderClear,
   SDL_RenderCopy and SDL_RenderPresent, whatever the window is doing.  SDL skips all drawing while its renderer is
   marked hidden (SDL_RenderPresent: `if (renderer->hidden) return;`, renderer+0xC0).  The renderer's window-event
   watch (SDL2.dll RVA 0xBBD30) marks it hidden on SDL_WINDOWEVENT_MINIMIZED and clears the mark ONLY on
   SDL_WINDOWEVENT_SHOWN or SDL_WINDOWEVENT_RESTORED (RVA 0xBBEC1..0xBBF06).  Windows reports a window that comes
   back from the taskbar as maximized with WM_SIZE / SIZE_MAXIMIZED, which SDL 2.0.3 turns into
   SDL_WINDOWEVENT_MAXIMIZED alone (its WM_SIZE switch, RVA 0xECBF9); and SDL_WINDOWEVENT_MAXIMIZED neither clears
   SDL's own "minimized" flag nor reaches the renderer (RVA 0xEB3B0: when the window already counts as maximized the
   event is dropped).  So after a maximized window is minimized and brought back the renderer stays hidden: the
   picture stops while the game keeps playing.  In full screen SDL 2.0.3 minimizes the window as soon as it loses
   focus (SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS defaults on) and keeps a maximized window's WS_MAXIMIZE style in full
   screen, so a game made full screen from a maximized window freezes on every alt-tab and back; and as SDL then
   believes the window is still minimized, the next alt-tab no longer minimizes it and nothing clears the mark
   while it stays full screen.  Un-maximizing the window (SIZE_RESTORED) is the only stock way out.  Later SDL
   versions fixed this the same way this companion does: on SIZE_MAXIMIZED they send SDL_WINDOWEVENT_RESTORED
   first, then SDL_WINDOWEVENT_MAXIMIZED.

   WHAT THIS COMPANION DOES.  A message hook on the game's own thread (WH_CALLWNDPROC) watches the game's SDL window
   (the window SDL gives its "SDL_WindowData" property).  When that window's WM_SIZE says SIZE_MAXIMIZED and its
   previous WM_SIZE said SIZE_MINIMIZED, the hook first hands SDL's own window procedure a WM_SIZE / SIZE_RESTORED
   with the same size; SDL's own code then marks the window restored, clears its minimized and maximized flags,
   unhides the renderer and, in full screen, puts the window back over the whole screen (SDL_OnWindowRestored);
   then the real SIZE_MAXIMIZED arrives and SDL records the window as maximized as before.  Every other message,
   and every other window (the patcher's own dialogs included), is untouched: a normal window, or a full screen
   game made from one, comes back exactly as before (stock SDL already redraws it).

   ALL OR NONE.  The hook is installed only when SDL2.dll is loaded, reports version 2.0.3, and holds the stock
   bytes of the three places above (its WM_SIZE switch, its SDL_WINDOWEVENT_MAXIMIZED case and the renderer watch's
   MINIMIZED / RESTORED cases); a different SDL2.dll installs nothing.  No byte of the game or of SDL2.dll is
   written.  Started by vf1fun.dll (VF1Fun_Startup, theGame::Init's slot, before the real Init), on the game's own
   thread, only with Fix Vanilla Game Bugs on.  The window already exists then (ldwGame's constructor makes it,
   0x402BB0 -> 0x40A110 -> 0x409840 -> 0x408460), and a thread's message hook sees every message from then on: the
   game is never minimized before it has started.  No file, no text, no save data, no debug output. */
#include <windows.h>

#define WR_SDL_PROP L"SDL_WindowData"

typedef struct {
    unsigned char major, minor, patch;
} wr_sdl_version;
typedef void(__cdecl *wr_get_version_fn)(wr_sdl_version *);

typedef struct {
    unsigned int rva;
    unsigned int length;
    const unsigned char *stock;
} wr_check;

/* SDL 2.0.3's WIN_WindowProc, case WM_SIZE (RVA 0xECBF9): SIZE_MINIMIZED -> SDL_WINDOWEVENT_MINIMIZED (7),
   SIZE_MAXIMIZED -> SDL_WINDOWEVENT_MAXIMIZED (8), anything else -> SDL_WINDOWEVENT_RESTORED (9). */
static const unsigned char WR_WM_SIZE[] = {
    0x8B, 0x4D, 0x10, 0x89, 0x8D, 0xA8, 0xFD, 0xFF, 0xFF, 0x83, 0xBD, 0xA8, 0xFD, 0xFF, 0xFF, 0x01, 0x74, 0x21, 0x83,
    0xBD, 0xA8, 0xFD, 0xFF, 0xFF, 0x02, 0x74, 0x02, 0xEB, 0x2C, 0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x08, 0x8B, 0x55, 0xF8,
    0x8B, 0x02, 0x50, 0xE8, 0xC9, 0xE5, 0xFF, 0xFF, 0x83, 0xC4, 0x10, 0xEB, 0x2A, 0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x07,
    0x8B, 0x4D, 0xF8, 0x8B, 0x11, 0x52, 0xE8, 0xB3, 0xE5, 0xFF, 0xFF, 0x83, 0xC4, 0x10, 0xEB, 0x14, 0x6A, 0x00, 0x6A,
    0x00, 0x6A, 0x09, 0x8B, 0x45, 0xF8, 0x8B, 0x08, 0x51, 0xE8, 0x9D, 0xE5, 0xFF, 0xFF, 0x83, 0xC4, 0x10,
};
/* SDL_SendWindowEvent, case SDL_WINDOWEVENT_MAXIMIZED (RVA 0xEB3B0): dropped when the window is already maximized,
   else only `flags |= SDL_WINDOW_MAXIMIZED` -- SDL_WINDOW_MINIMIZED stays set. */
static const unsigned char WR_MAXIMIZED[] = {
    0x8B, 0x4D, 0x08, 0x8B, 0x51, 0x30, 0x81, 0xE2, 0x80, 0x00, 0x00, 0x00, 0x74, 0x07, 0x33, 0xC0, 0xE9, 0xF0, 0x01,
    0x00, 0x00, 0x8B, 0x45, 0x08, 0x8B, 0x48, 0x30, 0x81, 0xC9, 0x80, 0x00, 0x00, 0x00, 0x8B, 0x55, 0x08, 0x89, 0x4A,
    0x30, 0xE9, 0x08, 0x01, 0x00, 0x00,
};
/* SDL_RendererEventWatch (RVA 0xBBEC1): MINIMIZED sets renderer->hidden (+0xC0); only RESTORED (not hidden) clears it. */
static const unsigned char WR_RENDER_WATCH[] = {
    0x8B, 0x45, 0x0C, 0x0F, 0xB6, 0x48, 0x0C, 0x83, 0xF9, 0x07, 0x75, 0x0F, 0x8B, 0x55, 0xFC, 0xC7, 0x82, 0xC0, 0x00,
    0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0xEB, 0x2A, 0x8B, 0x45, 0x0C, 0x0F, 0xB6, 0x48, 0x0C, 0x83, 0xF9, 0x09, 0x75,
    0x1E, 0x8B, 0x55, 0xF8, 0x52, 0xE8, 0xFF, 0xA9, 0x02, 0x00, 0x83, 0xC4, 0x04, 0x83, 0xE0, 0x08, 0x75, 0x0D, 0x8B,
    0x45, 0xFC, 0xC7, 0x80, 0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

static const wr_check WR_CHECKS[] = {
    {0xECBF9u, (unsigned int)sizeof WR_WM_SIZE, WR_WM_SIZE},
    {0xEB3B0u, (unsigned int)sizeof WR_MAXIMIZED, WR_MAXIMIZED},
    {0xBBEC1u, (unsigned int)sizeof WR_RENDER_WATCH, WR_RENDER_WATCH},
};

static HHOOK g_hook;
static HWND g_minimized;   /* the SDL window whose last WM_SIZE said SIZE_MINIMIZED, else NULL */
static int g_inside;       /* our own WM_SIZE / SIZE_RESTORED is being delivered */
static int g_installed;
#ifdef VF1_TEST
__declspec(dllexport) LONG VF1WindowRestore_Resyncs;   /* WM_SIZE / SIZE_RESTORED handed to SDL (the tests read it) */
#endif

/* 1 when the SDL2.dll in this process is 2.0.3 with the stock bytes at all three places, else 0. */
static int wr_sdl_is_stock(void) {
    HMODULE sdl = GetModuleHandleA("SDL2.dll");
    const unsigned char *base;
    const IMAGE_NT_HEADERS *nt;
    wr_get_version_fn get_version;
    wr_sdl_version version;
    unsigned int i, j;
    if (sdl == NULL) {
        return 0;
    }
    get_version = (wr_get_version_fn)GetProcAddress(sdl, "SDL_GetVersion");
    if (get_version == NULL) {
        return 0;
    }
    version.major = version.minor = version.patch = 0;
    get_version(&version);
    if (version.major != 2 || version.minor != 0 || version.patch != 3) {
        return 0;
    }
    base = (const unsigned char *)sdl;
    if (((const IMAGE_DOS_HEADER *)base)->e_magic != IMAGE_DOS_SIGNATURE) {
        return 0;
    }
    nt = (const IMAGE_NT_HEADERS *)(base + ((const IMAGE_DOS_HEADER *)base)->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) {
        return 0;
    }
    for (i = 0; i < sizeof WR_CHECKS / sizeof WR_CHECKS[0]; ++i) {
        if (WR_CHECKS[i].rva + WR_CHECKS[i].length > nt->OptionalHeader.SizeOfImage) {
            return 0;
        }
        for (j = 0; j < WR_CHECKS[i].length; ++j) {
            if (base[WR_CHECKS[i].rva + j] != WR_CHECKS[i].stock[j]) {
                return 0;
            }
        }
    }
    return 1;
}

static void wr_on_size(HWND window, WPARAM kind, LPARAM size) {
    if (GetPropW(window, WR_SDL_PROP) == NULL) {
        return;                                   /* not SDL's window: a patcher dialog, a companion's own window */
    }
    if (kind == SIZE_MINIMIZED) {
        g_minimized = window;
        return;
    }
    if (kind == SIZE_MAXIMIZED && g_minimized == window && !g_inside) {
        /* Back from the taskbar as a maximized (or full screen, still WS_MAXIMIZE) window: let SDL see the restore
           first, as later SDL versions do; the real SIZE_MAXIMIZED follows. */
        g_minimized = NULL;
        g_inside = 1;
        SendMessageW(window, WM_SIZE, SIZE_RESTORED, size);
        g_inside = 0;
#ifdef VF1_TEST
        InterlockedIncrement(&VF1WindowRestore_Resyncs);
#endif
        return;
    }
    if (g_minimized == window) {
        g_minimized = NULL;
    }
}

static LRESULT CALLBACK wr_hook(int code, WPARAM wparam, LPARAM lparam) {
    if (code == HC_ACTION && lparam != 0) {
        const CWPSTRUCT *message = (const CWPSTRUCT *)lparam;
        if (message->message == WM_SIZE) {
            __try {
                wr_on_size(message->hwnd, message->wParam, message->lParam);
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                g_inside = 0;
            }
        }
    }
    return CallNextHookEx(g_hook, code, wparam, lparam);
}

/* 1 when the hook is installed (for the tests), else 0. */
__declspec(dllexport) int __cdecl VF1WindowRestore_Installed(void) {
    return g_installed;
}

/* Called once by vf1fun.dll from theGame::Init's slot, before the real Init, on the game's own thread.  1 when
   installed; 0 (the stock game) with any other SDL2.dll. */
__declspec(dllexport) int __cdecl VF1WindowRestore_Startup(void) {
    if (g_installed) {
        return 1;
    }
    if (!wr_sdl_is_stock()) {
        return 0;
    }
    g_hook = SetWindowsHookExW(WH_CALLWNDPROC, wr_hook, NULL, GetCurrentThreadId());
    if (g_hook != NULL) {
        g_installed = 1;
    }
    return g_installed;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
