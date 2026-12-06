/* big_window_harness -- vf1bigwindow.dll (Big Game Window (1024x768)) with Virtual Families 1's own event pump, its
   own SDL2.dll and a real window, with Sharp Full Screen Picture OFF (vf1sharp.dll is never loaded here).

   usage: big_window_harness.exe <SDL2.dll folder> <game exe> fixed|nomouse|hooked|refused <big window test DLL>
                                 <vf1fsmouse test DLL>

   The game's executable (a copy of the vanilla "Virtual Families.exe") is mapped into this process at its own base,
   0x400000; its SDL2.dll imports are bound to the real SDL2.dll.  Its OWN event pump (0x4047B0) runs, unchanged, as
   machine code, with a stand-in input manager whose listener writes down what the game receives, as in
   native/vf1fsmouse/fullscreen_mouse_harness.c (whose machinery this is).  Everything happens on a private desktop
   of its own that nobody sees (the software renderer: SDL's logical-size arithmetic is the same for every renderer).

   A window is made as the game makes it (0x408552..0x4085BD: SDL_CreateWindow 800x600 resizable at (400,300),
   SDL_CreateRenderer(-1, 0), an ARGB8888 texture, the logical size of the game's 800x600 picture, through the
   mapped game's imports).  Then the two companions start as vf1fun.dll starts them from theGame::Init's slot:
   vf1fsmouse.dll (Fix Vanilla Game Bugs), then vf1bigwindow.dll.

     fixed    both installed.  The window is 1024x768 about the 800x600 window's middle; the game reads the picture's
              own pixel under the pointer everywhere in it (moves, presses, releases) and the pointer warp is exact;
              the same in the game's full screen (0x1001); leaving full screen as the game does (its SDL_SetWindowSize
              800x600 and SDL_SetWindowPosition, through its imports) gives 1024x768 again, same middle, mouse exact;
              any other size the game asks for is the game's.
     nomouse  vf1fsmouse.dll not there: vf1bigwindow.dll installs nothing (a big window never comes with a mouse
              that is off), and the window keeps its 800x600.
     hooked   the game's SDL_SetWindowSize import is someone else's hook: nothing installed, 800x600 kept.
     refused  the game's first SDL_SetWindowSize call (0x404789) changed by one byte (another build of the game):
              nothing installed, 800x600 kept.

   Prints "ok <check>" / "FAIL <check>" and "== N check(s), M failure(s) ==".  Exit code 0 only with no failure. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int(__cdecl *init_fn)(unsigned int);
typedef void *(__cdecl *create_window_fn)(const char *, int, int, int, int, unsigned int);
typedef void *(__cdecl *create_renderer_fn)(void *, int, unsigned int);
typedef void *(__cdecl *create_texture_fn)(void *, unsigned int, int, int, int);
typedef int(__cdecl *hint_fn)(const char *, const char *);
typedef int(__cdecl *logical_fn)(void *, int, int);
typedef void(__cdecl *window_xy_fn)(void *, int, int);
typedef void(__cdecl *get_xy_fn)(void *, int *, int *);
typedef int(__cdecl *fullscreen_fn)(void *, unsigned int);
typedef int(__cdecl *poll_fn)(void *);
typedef int(__cdecl *wm_info_fn)(void *, void *);
typedef int(__cdecl *int_ptr_fn)(void *);
typedef void(__cdecl *quit_fn)(void);
typedef int(__cdecl *startup_fn)(void);
typedef int(__cdecl *installed_fn)(void);
typedef void(__cdecl *use_module_fn)(HMODULE);
typedef void(__cdecl *convert_fn)(int, int *, int *);

/* Virtual Families 1.01.00: its picture, the event pump, the routine that hands it the input manager, the first of
   its two SDL_SetWindowSize calls. */
#define GAME_W 800
#define GAME_H 600
#define GAME_PUMP 0x4047B0u
#define GAME_MANAGER 0x402140u
#define GAME_SIZE_CALL 0x404789u
#define BIG_W 1024
#define BIG_H 768
#define START_X 400
#define START_Y 300

static HMODULE g_sdl;
static unsigned char *g_image;
static poll_fn s_poll;
static int g_checks, g_failures;
static convert_fn g_convert;
static window_xy_fn g_real_size;

#define LOG_MAX 64
static int g_got[LOG_MAX][3], g_got_n;
static int g_said[LOG_MAX][3], g_said_n;

static void check(int condition, const char *name) {
    ++g_checks;
    if (!condition) {
        ++g_failures;
    }
    printf("%s %s\n", condition ? "ok" : "FAIL", name);
}

static void __stdcall unexpected_import(void) {
    printf("FAIL the game's code called an import other than SDL2.dll's\n");
    ExitProcess(20);
}

/* The listener's method (thiscall, three arguments, callee pops): the game's dispatch calls it. */
static void __fastcall listener_event(void *self, void *unused, int kind, int x, int y) {
    (void)self;
    (void)unused;
    if (g_got_n < LOG_MAX) {
        g_got[g_got_n][0] = kind;
        g_got[g_got_n][1] = x;
        g_got[g_got_n][2] = y;
        ++g_got_n;
    }
}

/* The game's import of SDL_PollEvent, through here: SDL's own converted coordinates written down. */
static int __cdecl poll_through(void *event) {
    int got = s_poll(event);
    if (got) {
        unsigned int type = *(unsigned int *)event;
        unsigned char button = ((unsigned char *)event)[16];
        if ((type == 0x400 || ((type == 0x401 || type == 0x402) && button == 1)) && g_said_n < LOG_MAX) {
            g_said[g_said_n][0] = type == 0x400 ? 1 : (type == 0x401 ? 2 : 3);
            g_said[g_said_n][1] = *(int *)((unsigned char *)event + 20);
            g_said[g_said_n][2] = *(int *)((unsigned char *)event + 24);
            ++g_said_n;
        }
    }
    return got;
}

/* Someone else's hook on the game's SDL_SetWindowSize import (mode "hooked"): passes everything on. */
static void __cdecl someone_elses_size(void *window, int w, int h) {
    g_real_size(window, w, h);
}

/* The stand-in input manager: manager -> { list, listener, flag }, listener -> vtable -> { -, event }. */
static void *g_vtable[2] = {NULL, (void *)listener_event};
static void *g_listener[1] = {g_vtable};
static unsigned char g_manager[64];
static void *g_holder[1] = {g_manager};

/* Map the executable at its own base; bind SDL2.dll's imports; trap the others.  0 on failure. */
static int map_game(const char *path) {
    HANDLE file = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    DWORD size, got;
    unsigned char *raw;
    IMAGE_NT_HEADERS *nt;
    IMAGE_SECTION_HEADER *section;
    IMAGE_IMPORT_DESCRIPTOR *d;
    int i;
    if (file == INVALID_HANDLE_VALUE) {
        return 0;
    }
    size = GetFileSize(file, NULL);
    raw = (unsigned char *)malloc(size);
    if (raw == NULL || !ReadFile(file, raw, size, &got, NULL) || got != size) {
        CloseHandle(file);
        return 0;
    }
    CloseHandle(file);
    nt = (IMAGE_NT_HEADERS *)(raw + ((IMAGE_DOS_HEADER *)raw)->e_lfanew);
    g_image = (unsigned char *)VirtualAlloc((void *)(UINT_PTR)nt->OptionalHeader.ImageBase,
                                            nt->OptionalHeader.SizeOfImage, MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    if (g_image != (unsigned char *)(UINT_PTR)nt->OptionalHeader.ImageBase) {
        printf("FAIL the game's base 0x%lX is taken in this process\n", nt->OptionalHeader.ImageBase);
        return 0;
    }
    memcpy(g_image, raw, nt->OptionalHeader.SizeOfHeaders);
    section = IMAGE_FIRST_SECTION(nt);
    for (i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        memcpy(g_image + section[i].VirtualAddress, raw + section[i].PointerToRawData,
               min(section[i].SizeOfRawData, section[i].Misc.VirtualSize ? section[i].Misc.VirtualSize
                                                                         : section[i].SizeOfRawData));
    }
    free(raw);
    nt = (IMAGE_NT_HEADERS *)(g_image + ((IMAGE_DOS_HEADER *)g_image)->e_lfanew);
    for (d = (IMAGE_IMPORT_DESCRIPTOR *)(g_image +
                                         nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress);
         d->Name != 0; ++d) {
        int sdl = lstrcmpiA((const char *)(g_image + d->Name), "SDL2.dll") == 0;
        IMAGE_THUNK_DATA *names = (IMAGE_THUNK_DATA *)(g_image + d->OriginalFirstThunk);
        IMAGE_THUNK_DATA *slots = (IMAGE_THUNK_DATA *)(g_image + d->FirstThunk);
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            void *target = (void *)unexpected_import;
            if (sdl && !IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) {
                const char *name = (const char *)((IMAGE_IMPORT_BY_NAME *)(g_image + names->u1.AddressOfData))->Name;
                target = (void *)GetProcAddress(g_sdl, name);
                if (target == NULL) {
                    printf("FAIL SDL2.dll has no %s\n", name);
                    return 0;
                }
            }
            slots->u1.Function = (DWORD)(UINT_PTR)target;
        }
    }
    return 1;
}

/* The mapped game's import entry for SDL2.dll's `name`. */
static void **game_import(const char *name) {
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(g_image + ((IMAGE_DOS_HEADER *)g_image)->e_lfanew);
    IMAGE_IMPORT_DESCRIPTOR *d;
    for (d = (IMAGE_IMPORT_DESCRIPTOR *)(g_image +
                                         nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress);
         d->Name != 0; ++d) {
        IMAGE_THUNK_DATA *names = (IMAGE_THUNK_DATA *)(g_image + d->OriginalFirstThunk);
        IMAGE_THUNK_DATA *slots = (IMAGE_THUNK_DATA *)(g_image + d->FirstThunk);
        if (lstrcmpiA((const char *)(g_image + d->Name), "SDL2.dll") != 0) {
            continue;
        }
        for (; names->u1.AddressOfData != 0; ++names, ++slots) {
            if (!IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal) &&
                strcmp((const char *)((IMAGE_IMPORT_BY_NAME *)(g_image + names->u1.AddressOfData))->Name, name) == 0) {
                return (void **)&slots->u1.Function;
            }
        }
    }
    printf("FAIL the game imports no %s\n", name);
    ExitProcess(21);
}

static void run_pump(unsigned int pump, void *self) {
    __asm {
        mov ecx, self
        call pump
    }
}

static unsigned char g_window_object[0x400];   /* the game's window object, as far as the pump looks */
static void *g_window, *g_renderer;
static HWND g_hwnd;
static int_ptr_fn s_clear, s_present;

static void drain(void) {
    unsigned char event[64];
    MSG message;
    while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    while (s_poll(event)) {
    }
}

/* SDL applies a new window size to its renderer at its next drawing call. */
static void settle(void) {
    drain();
    s_clear(g_renderer);
    s_present(g_renderer);
    drain();
}

/* One message at window pixel (x, y), then the game's pump: what the game received for it vs SDL's event. */
static int send_and_pump(UINT message, int x, int y, int *game_x, int *game_y, int *sdl_x, int *sdl_y) {
    int kind = message == WM_MOUSEMOVE ? 1 : (message == WM_LBUTTONDOWN ? 2 : 3);
    int i;
    drain();
    g_got_n = g_said_n = 0;
    SendMessageW(g_hwnd, message, message == WM_LBUTTONDOWN ? MK_LBUTTON : 0, MAKELPARAM(x, y));
    {
        /* Nobody's pointer is on this private desktop's window: drop the WM_MOUSELEAVE Windows posts at once (a real
           pointer over the game sends none), as fullscreen_mouse_harness.c does. */
        MSG leave;
        while (PeekMessageW(&leave, g_hwnd, WM_MOUSELEAVE, WM_MOUSELEAVE, PM_REMOVE)) {
        }
    }
    run_pump(GAME_PUMP, g_window_object);
    for (i = 0; i < g_said_n && i < g_got_n; ++i) {
        if (g_said[i][0] == kind && g_got[i][0] == kind) {
            *game_x = g_got[i][1];
            *game_y = g_got[i][2];
            *sdl_x = g_said[i][1];
            *sdl_y = g_said[i][2];
            return 1;
        }
    }
    return 0;
}

static int clampi(int v, int lo, int hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

/* The window's size: SDL's and the client area's (the game is not DPI aware, nor is this harness). */
static void window_size(int *w, int *h, int *cw, int *ch) {
    RECT client;
    ((get_xy_fn)GetProcAddress(g_sdl, "SDL_GetWindowSize"))(g_window, w, h);
    GetClientRect(g_hwnd, &client);
    *cw = client.right;
    *ch = client.bottom;
}

/* One window state: points across it, moves, presses and releases through the game's own pump. */
static void mouse_scenario(const char *label) {
    int ww = 0, wh = 0, cw, ch;
    int points[9][2];
    int i, worst = 0, received = 0, middle_x = -1, middle_y = -1, last_x = -1, last_y = -1, x, y, bad = 0;
    char name[256];
    window_size(&ww, &wh, &cw, &ch);
    points[0][0] = 0;          points[0][1] = 0;
    points[1][0] = ww / 2;     points[1][1] = wh / 2;
    points[2][0] = ww - 1;     points[2][1] = wh - 1;
    points[3][0] = ww / 4;     points[3][1] = wh / 3;
    points[4][0] = 3 * ww / 4; points[4][1] = 2 * wh / 3;
    points[5][0] = 2;          points[5][1] = wh / 2;       /* in the left bar when there is one */
    points[6][0] = ww - 3;     points[6][1] = wh / 2;       /* in the right bar */
    points[7][0] = ww / 2;     points[7][1] = 2;
    points[8][0] = ww / 3;     points[8][1] = wh - 2;
    printf("-- %s: window %dx%d, the game's picture %dx%d\n", label, ww, wh, GAME_W, GAME_H);
    {
        int a, b, c, d;   /* SDL drops a move to where its mouse already is */
        send_and_pump(WM_MOUSEMOVE, ww / 2 + 1, wh / 2 + 1, &a, &b, &c, &d);
    }
    for (i = 0; i < 9; ++i) {
        UINT kinds[3] = {WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP};
        int k;
        for (k = 0; k < 3; ++k) {
            int gx = -1, gy = -1, sx = 0, sy = 0, dx, dy;
            if (!send_and_pump(kinds[k], points[i][0], points[i][1], &gx, &gy, &sx, &sy)) {
                continue;
            }
            ++received;
            /* the picture's pixel there: SDL's own conversion of its event, inside the picture */
            dx = gx - clampi(sx, 0, GAME_W - 1);
            dy = gy - clampi(sy, 0, GAME_H - 1);
            if (abs(dx) > worst) worst = abs(dx);
            if (abs(dy) > worst) worst = abs(dy);
            if (i == 1 && k == 1) {
                middle_x = gx;
                middle_y = gy;
            }
            if (i == 2 && k == 1) {
                last_x = gx;
                last_y = gy;
            }
        }
    }
    sprintf_s(name, sizeof name, "%s: the game's pump received every move, press and release (%d)", label, received);
    check(received == 27, name);
    sprintf_s(name, sizeof name, "%s: the game reads the picture's pixel under the pointer, exactly", label);
    check(worst == 0, name);
    sprintf_s(name, sizeof name, "%s: a click in the window's middle is the picture's middle (%d,%d)", label, middle_x,
              middle_y);
    check(abs(middle_x - GAME_W / 2) <= 1 && abs(middle_y - GAME_H / 2) <= 1, name);
    sprintf_s(name, sizeof name, "%s: a click on the window's last pixel is the picture's last (%d,%d)", label, last_x,
              last_y);
    check(last_x == GAME_W - 1 && last_y == GAME_H - 1, name);
    for (y = 0; y < GAME_H; y += 7) {
        for (x = 0; x < GAME_W; x += 7) {
            int wx = x, wy = y;
            g_convert(0, &wx, &wy);
            g_convert(1, &wx, &wy);
            if (wx != x || wy != y) {
                ++bad;
            }
        }
    }
    sprintf_s(name, sizeof name, "%s: the pointer warp lands on the same picture pixel (game -> window -> game)", label);
    check(bad == 0, name);
}

static void size_check(const char *label, int want_w, int want_h) {
    int w = 0, h = 0, cw = 0, ch = 0;
    char name[200];
    window_size(&w, &h, &cw, &ch);
    sprintf_s(name, sizeof name, "%s: %dx%d (client %dx%d)", label, w, h, cw, ch);
    check(w == want_w && h == want_h && cw == want_w && ch == want_h, name);
}

static void place_check(const char *label, int want_x, int want_y) {
    int x = 0, y = 0;
    char name[200];
    ((get_xy_fn)GetProcAddress(g_sdl, "SDL_GetWindowPosition"))(g_window, &x, &y);
    sprintf_s(name, sizeof name, "%s (%d,%d)", label, x, y);
    check(x == want_x && y == want_y, name);
}

static int run(int argc, char **argv) {
    char path[MAX_PATH * 2], desktop_name[64];
    HDESK desktop;
    init_fn s_init;
    create_window_fn s_create_window;
    create_renderer_fn s_create_renderer;
    create_texture_fn s_create_texture;
    hint_fn s_hint;
    logical_fn s_logical;
    fullscreen_fn s_fullscreen;
    wm_info_fn s_wm_info;
    quit_fn s_quit;
    unsigned char info[64];
    int fixed, nomouse, hooked, refused, mouse_installed = 0, big_installed;
    HMODULE big, mouse;
    startup_fn big_startup;
    installed_fn big_is_installed;
    use_module_fn big_use_module;

    /* The game's base, 0x400000, must be free for the copy of the game (this harness is linked at 0x30000000):
       start again, suspended, with 0x400000 held, and pass on the exit code (as fullscreen_mouse_harness.c). */
    {
        MEMORY_BASIC_INFORMATION mbi;
        VirtualQuery((void *)0x400000, &mbi, sizeof mbi);
        if (!(mbi.State == MEM_RESERVE && mbi.AllocationBase == (void *)0x400000)) {
            STARTUPINFOW si;
            PROCESS_INFORMATION pi;
            DWORD code = 1;
            if (GetEnvironmentVariableA("VF1_BIG_WINDOW_CHILD", path, sizeof path) != 0) {
                printf("FAIL 0x400000 could not be held for the game\n");
                return 2;
            }
            SetEnvironmentVariableA("VF1_BIG_WINDOW_CHILD", "1");
            memset(&si, 0, sizeof si);
            si.cb = sizeof si;
            si.dwFlags = STARTF_USESTDHANDLES;
            si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
            si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
            si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
            if (!CreateProcessW(NULL, GetCommandLineW(), NULL, NULL, TRUE, CREATE_SUSPENDED, NULL, NULL, &si, &pi)) {
                printf("FAIL start the harness again (%lu)\n", GetLastError());
                return 2;
            }
            if (VirtualAllocEx(pi.hProcess, (void *)0x400000, 0x1000000, MEM_RESERVE, PAGE_EXECUTE_READWRITE) !=
                (void *)0x400000) {
                printf("FAIL hold 0x400000 in the started copy (%lu)\n", GetLastError());
                TerminateProcess(pi.hProcess, 2);
                return 2;
            }
            ResumeThread(pi.hThread);
            WaitForSingleObject(pi.hProcess, INFINITE);
            GetExitCodeProcess(pi.hProcess, &code);
            CloseHandle(pi.hThread);
            CloseHandle(pi.hProcess);
            return (int)code;
        }
    }
    if (argc < 6) {
        printf("usage: big_window_harness <SDL2.dll folder> <game exe> fixed|nomouse|hooked|refused <big window DLL>"
               " <vf1fsmouse DLL>\n");
        return 2;
    }
    fixed = strcmp(argv[3], "fixed") == 0;
    nomouse = strcmp(argv[3], "nomouse") == 0;
    hooked = strcmp(argv[3], "hooked") == 0;
    refused = strcmp(argv[3], "refused") == 0;
    if (!fixed && !nomouse && !hooked && !refused) {
        return 2;
    }

    sprintf_s(desktop_name, sizeof desktop_name, "vf1_big_window_%lu", GetCurrentProcessId());
    desktop = CreateDesktopA(desktop_name, NULL, NULL, 0, GENERIC_ALL, NULL);
    if (desktop == NULL || !SetThreadDesktop(desktop)) {
        printf("FAIL private desktop (%lu)\n", GetLastError());
        return 3;
    }
    sprintf_s(path, sizeof path, "%s\\SDL2.dll", argv[1]);
    g_sdl = LoadLibraryA(path);
    if (g_sdl == NULL || !map_game(argv[2])) {
        printf("FAIL load SDL2.dll or map %s\n", argv[2]);
        return 4;
    }
    s_poll = (poll_fn)GetProcAddress(g_sdl, "SDL_PollEvent");
    *game_import("SDL_PollEvent") = (void *)poll_through;
    {
        /* The pump gets the stand-in input manager (this mapped copy only), as in fullscreen_mouse_harness.c. */
        unsigned char *at = (unsigned char *)(UINT_PTR)GAME_MANAGER;
        if (at[0] != 0x6A || at[1] != 0xFF) {
            printf("FAIL the input manager routine is not where expected\n");
            return 6;
        }
        at[0] = 0xB8;
        *(void **)(at + 1) = (void *)g_holder;
        at[5] = 0xC3;
        *(void **)(g_manager + 4) = (void *)g_listener;
    }
    if (refused) {
        /* another build of the game: its first SDL_SetWindowSize call no longer reaches the import */
        unsigned char *at = (unsigned char *)(UINT_PTR)GAME_SIZE_CALL;
        if (at[0] != 0xE8) {
            printf("FAIL the game's SDL_SetWindowSize call is not where expected\n");
            return 6;
        }
        at[1] ^= 0x01;
    }
    g_real_size = (window_xy_fn)GetProcAddress(g_sdl, "SDL_SetWindowSize");
    if (hooked) {
        *game_import("SDL_SetWindowSize") = (void *)someone_elses_size;
    }

    s_init = (init_fn)GetProcAddress(g_sdl, "SDL_Init");
    s_create_window = (create_window_fn)*game_import("SDL_CreateWindow");
    s_create_renderer = (create_renderer_fn)*game_import("SDL_CreateRenderer");
    s_create_texture = (create_texture_fn)*game_import("SDL_CreateTexture");
    s_hint = (hint_fn)*game_import("SDL_SetHint");
    s_logical = (logical_fn)*game_import("SDL_RenderSetLogicalSize");
    s_fullscreen = (fullscreen_fn)*game_import("SDL_SetWindowFullscreen");
    s_clear = (int_ptr_fn)*game_import("SDL_RenderClear");
    s_present = (int_ptr_fn)*game_import("SDL_RenderPresent");
    s_wm_info = (wm_info_fn)GetProcAddress(g_sdl, "SDL_GetWindowWMInfo");
    s_quit = (quit_fn)GetProcAddress(g_sdl, "SDL_Quit");
    ((hint_fn)GetProcAddress(g_sdl, "SDL_SetHint"))("SDL_RENDER_DRIVER", "software");
    if (s_init(0x20u) != 0) {
        printf("FAIL SDL_Init\n");
        return 9;
    }
    /* As the game (0x408552..0x4085BD): through the game's own imports. */
    g_window = s_create_window("big_window_harness", START_X, START_Y, GAME_W, GAME_H, 0x20u);
    g_renderer = g_window ? s_create_renderer(g_window, -1, 0) : NULL;
    if (g_renderer == NULL || s_create_texture(g_renderer, 0x16362004u, 1, GAME_W, GAME_H) == NULL) {
        printf("FAIL SDL window, renderer or texture\n");
        return 10;
    }
    s_hint("SDL_RENDER_SCALE_QUALITY", "linear");
    s_logical(g_renderer, GAME_W, GAME_H);
    memset(info, 0, sizeof info);
    info[0] = 2;
    info[2] = 3;
    if (!s_wm_info(g_window, info) || (g_hwnd = *(HWND *)(info + 8)) == NULL) {
        printf("FAIL window handle\n");
        return 11;
    }
    settle();
    place_check("the game's window starts at its own place", START_X, START_Y);

    /* As vf1fun.dll: vf1fsmouse.dll (Fix Vanilla Game Bugs) first, then vf1bigwindow.dll. */
    if (!nomouse) {
        mouse = LoadLibraryA(argv[5]);
        if (mouse == NULL || GetProcAddress(mouse, "VF1FullscreenMouse_TestUseModule") == NULL ||
            (g_convert = (convert_fn)GetProcAddress(mouse, "VF1FullscreenMouse_TestConvert")) == NULL) {
            printf("FAIL load the vf1fsmouse test DLL %s (%lu)\n", argv[5], GetLastError());
            return 7;
        }
        ((use_module_fn)GetProcAddress(mouse, "VF1FullscreenMouse_TestUseModule"))((HMODULE)g_image);
        mouse_installed = ((startup_fn)GetProcAddress(mouse, "VF1FullscreenMouse_Startup"))();
        check(mouse_installed == 1, "vf1fsmouse.dll (Fix Vanilla Game Bugs) installed first");
    }
    big = LoadLibraryA(argv[4]);
    big_startup = big ? (startup_fn)GetProcAddress(big, "VF1BigWindow_Startup") : NULL;
    big_is_installed = big ? (installed_fn)GetProcAddress(big, "VF1BigWindow_Installed") : NULL;
    big_use_module = big ? (use_module_fn)GetProcAddress(big, "VF1BigWindow_TestUseModule") : NULL;
    if (big_startup == NULL || big_is_installed == NULL || big_use_module == NULL) {
        printf("FAIL big window companion exports (%s)\n", argv[4]);
        return 8;
    }
    big_use_module((HMODULE)g_image);
    big_startup();
    big_installed = big_is_installed();
    settle();

    if (!fixed) {
        check(big_installed == 0, nomouse ? "nothing installed without vf1fsmouse.dll (the mouse would be off)"
                                          : (hooked ? "nothing installed when SDL_SetWindowSize is someone else's hook"
                                                    : "nothing installed when the game's SDL_SetWindowSize call differs"));
        size_check("the game's window keeps its 800x600", GAME_W, GAME_H);
        place_check("and its place", START_X, START_Y);
        s_quit();
        printf("== %d check(s), %d failure(s) ==\n", g_checks, g_failures);
        return g_failures ? 1 : 0;
    }

    check(big_installed == 1, "installed with the stock SDL 2.0.3 and game, Sharp Full Screen Picture off");
    check(GetModuleHandleA("vf1sharp.dll") == NULL, "Sharp Full Screen Picture (vf1sharp.dll) is not loaded");
    size_check("A. the window opens at 1024x768", BIG_W, BIG_H);
    place_check("A. about the 800x600 window's middle (400,300 -> 288,216)", START_X - 112, START_Y - 84);
    mouse_scenario("A. the big window");

    s_fullscreen(g_window, 0x1001u);    /* the game's own full screen (0x40475F), through its import */
    settle();
    {
        /* the screen in this not-DPI-aware process's pixels: Windows may round the scaled size either way by one */
        int w = 0, h = 0, cw, ch;
        unsigned int flags = ((unsigned int(__cdecl *)(void *))GetProcAddress(g_sdl, "SDL_GetWindowFlags"))(g_window);
        char name[160];
        window_size(&w, &h, &cw, &ch);
        sprintf_s(name, sizeof name, "B. full screen covers the screen (%dx%d, the screen %dx%d)", cw, ch,
                  GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
        check((flags & 0x1001u) == 0x1001u && abs(cw - GetSystemMetrics(SM_CXSCREEN)) <= 1 &&
                  abs(ch - GetSystemMetrics(SM_CYSCREEN)) <= 1,
              name);
    }
    mouse_scenario("B. full screen");

    /* The game leaves full screen (0x404789 / 0x40479A): its own 800x600 and its own place, through its imports. */
    s_fullscreen(g_window, 0);
    settle();
    ((window_xy_fn)*game_import("SDL_SetWindowSize"))(g_window, GAME_W, GAME_H);
    ((window_xy_fn)*game_import("SDL_SetWindowPosition"))(g_window, START_X, START_Y);
    settle();
    size_check("C. back from full screen, 1024x768 again", BIG_W, BIG_H);
    place_check("C. about the 800x600 window's middle again (400,300 -> 288,216)", START_X - 112, START_Y - 84);
    mouse_scenario("C. back from full screen");

    /* Twice: nothing piles up. */
    s_fullscreen(g_window, 0x1001u);
    settle();
    s_fullscreen(g_window, 0);
    settle();
    ((window_xy_fn)*game_import("SDL_SetWindowSize"))(g_window, GAME_W, GAME_H);
    ((window_xy_fn)*game_import("SDL_SetWindowPosition"))(g_window, START_X, START_Y);
    settle();
    size_check("D. full screen and back a second time, 1024x768", BIG_W, BIG_H);
    place_check("D. the same place", START_X - 112, START_Y - 84);

    ((window_xy_fn)*game_import("SDL_SetWindowSize"))(g_window, 900, 700);
    ((window_xy_fn)*game_import("SDL_SetWindowPosition"))(g_window, 150, 120);
    settle();
    size_check("E. any other size the game asks for is the game's", 900, 700);
    place_check("E. and so is its place", 150, 120);

    s_quit();
    printf("== %d check(s), %d failure(s) ==\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}

int main(int argc, char **argv) {
    /* Not DPI aware, as the game.  Neither companion nor SDL writes a file; the game's code run here is its pump. */
    return run(argc, argv);
}
