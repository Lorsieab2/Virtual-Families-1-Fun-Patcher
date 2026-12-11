/* sharp_picture_harness -- vf1sharp.dll (Sharp Full Screen Picture, the AI 4K Filter) with Virtual Families 1's own
   frame routine, the game's own SDL2.dll and Direct3D, before any live test.

   Ported from the Virtual Villagers Fun Patcher's native/vvfp_sharp_picture/sharp_picture_harness.c
   (feat/4k-filter): the same steps and checks, for Virtual Families 1.

   usage: sharp_picture_harness.exe <SDL2.dll folder> <game exe> <companion test DLL> <frame.argb> <out prefix>
                                    fixed|refused [stretch] [<vf1fsmouse test DLL> [<vf1bigwindow test DLL>]]

   The game's executable (a copy of the vanilla "Virtual Families.exe") is mapped at its own base, 0x400000; its
   SDL2.dll imports are bound to the real SDL2.dll.  A window is made as ldwGame's constructor makes it (0x408552..
   0x4085BD: SDL_CreateWindow 800x600 resizable, SDL_CreateRenderer(-1, 0), the ARGB8888 streaming texture, the
   "linear" hint, the logical size), through the mapped game's imports, HIDDEN (nobody sees it; Direct3D draws to a
   hidden window as to a shown one).  Then the companion's test build is started, as vf1fun.dll starts it from
   theGame::Init's slot once that window exists.  Then the game's OWN frame routine (0x404670) runs, unchanged, as
   machine code, with a stand-in for the game's window object and a surface holding <frame.argb> -- so
   SDL_UpdateTexture, SDL_RenderClear, SDL_RenderCopy and SDL_RenderPresent are the game's own calls through its
   imports.

     fixed    installed; the picture the companion drew (its test build keeps a copy) is compared with the CPU
              reference of the same filter (vv4k_filters.c) in the window, in a screen-size window and, after the
              step-down, at 2x; the picture's rectangle; a click on a black bar is dropped and one on the picture is
              not.  With the vf1fsmouse test DLL (copied as vf1sharp.dll's neighbour), the mouse maps onto the sharp
              picture.  The window's size is not this companion's: alone it keeps the game's 800x600 (and the game
              putting its window back to 800x600 gets 800x600); with the vf1bigwindow test DLL too (Big Game Window,
              started after vf1fsmouse.dll as vf1fun.dll starts it) the window becomes 1024x768 and the game putting
              it back to 800x600 gets 1024x768.  The pictures are written to <out prefix>.<state>.<w>x<h>.argb.
     refused  the frame routine of the mapped copy changed by one byte: nothing installed.
   With "stretch", settings.ini beside the companion says [SharpPicture] Fit=stretch first (else it is removed).
   "Sharp Picture.ini" beside the companion says [Sharp Picture] Strength=<VF1_SHARP_PICTURE_STRENGTH, else 100> (no
   Style or Stretch line).  The CPU reference is the AI 4K Filter at Strength 100 (the filter as before picture kit
   v5), so only Strength 100 is compared with it; at any other Strength the pictures are only written, and
   tests/test_sharp_picture.py compares them.

   Prints "ok <check>" / "FAIL <check>" and "== N check(s), M failure(s) ==".  Exit code 0 only with no failure. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vv4k_filters.h"

typedef int(__cdecl *init_fn)(unsigned int);
typedef void *(__cdecl *create_window_fn)(const char *, int, int, int, int, unsigned int);
typedef void *(__cdecl *create_renderer_fn)(void *, int, unsigned int);
typedef void *(__cdecl *create_texture_fn)(void *, unsigned int, int, int, int);
typedef int(__cdecl *hint_fn)(const char *, const char *);
typedef int(__cdecl *logical_fn)(void *, int, int);
typedef int(__cdecl *poll_fn)(void *);
typedef int(__cdecl *wm_info_fn)(void *, void *);
typedef void(__cdecl *window_xy_fn)(void *, int, int);
typedef void(__cdecl *get_xy_fn)(void *, int *, int *);
typedef void(__cdecl *quit_fn)(void);
typedef int(__cdecl *startup_fn)(void);
typedef int(__cdecl *installed_fn)(void);
typedef void(__cdecl *use_module_fn)(HMODULE);
typedef void(__cdecl *void_fn)(void);
typedef int(__cdecl *rect_fn)(int *, int *, int *, int *);
typedef int(__cdecl *picture_fn)(unsigned int *, int, int *, int *, int *);
typedef void(__cdecl *convert_fn)(int, int *, int *);

#define GAME_FRAME 0x404670u
#define GAME_W 800
#define GAME_H 600

static int g_strength = 100;   /* the Strength= written into "Sharp Picture.ini" (VF1_SHARP_PICTURE_STRENGTH) */

static HMODULE g_sdl;
static unsigned char *g_image;
static int g_checks, g_failures;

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
        printf("FAIL the game's base is taken in this process\n");
        return 0;
    }
    memcpy(g_image, raw, nt->OptionalHeader.SizeOfHeaders);
    section = IMAGE_FIRST_SECTION(nt);
    for (i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        memcpy(g_image + section[i].VirtualAddress, raw + section[i].PointerToRawData,
               min(section[i].SizeOfRawData,
                   section[i].Misc.VirtualSize ? section[i].Misc.VirtualSize : section[i].SizeOfRawData));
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

/* The game's frame routine: thiscall, one argument (the game's picture surface), ret 4. */
static void run_frame(unsigned int frame, void *self, void *surface) {
    __asm {
        push surface
        mov ecx, self
        call frame
    }
}

static unsigned char g_object[0x100];   /* the game's window object, as far as the frame routine looks */
static unsigned char g_surface[0x40];   /* an SDL_Surface: +0x10 pitch, +0x14 pixels */
static poll_fn s_poll;
static HWND g_hwnd;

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

/* A left press and release at window pixel (x, y), sent to the harness's own hidden window (no real input): 1 when
   SDL queued the press for the game. */
static int click_reaches_game(int x, int y) {
    unsigned char event[64];
    int pressed = 0;
    drain();
    SendMessageW(g_hwnd, WM_MOUSEMOVE, 0, MAKELPARAM(x, y));
    SendMessageW(g_hwnd, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(x, y));
    SendMessageW(g_hwnd, WM_LBUTTONUP, 0, MAKELPARAM(x, y));
    while (s_poll(event)) {
        if (*(unsigned int *)event == 0x401u) {
            pressed = 1;
        }
    }
    return pressed;
}

/* Run the game's frame routine a few times; compare the companion's picture with the CPU reference. */
static void compare(const char *label, picture_fn picture, const vv4k_image *frame, const char *prefix, int stretch,
                    int want_stages) {
    static unsigned int buffer[4096 * 2400];
    int w = 0, h = 0, stages = 0, i, worst = 0, cw, ch;
    long long over = 0;
    RECT client;
    vv4k_image reference;
    char name[256], path[MAX_PATH * 2];
    FILE *file;
    for (i = 0; i < 4; ++i) {
        run_frame(GAME_FRAME, g_object, g_surface);
        drain();
    }
    GetClientRect(g_hwnd, &client);
    cw = client.right;
    ch = client.bottom;
    if (!picture(buffer, (int)(sizeof buffer / sizeof buffer[0]), &w, &h, &stages)) {
        sprintf_s(name, sizeof name, "%s: the companion drew a picture", label);
        check(0, name);
        return;
    }
    sprintf_s(name, sizeof name, "%s: the picture is the window's size (%dx%d, the window %dx%d), %s", label, w, h, cw,
              ch, stages == 2 ? "4x" : "2x");
    if (want_stages < 0) {
        /* 4x exactly when the picture is shown more than twice its size */
        int fx, fy, fw, fh;
        if (stretch) {
            fw = cw;
            fh = ch;
        } else {
            vv4k_fit_rect(frame->width, frame->height, cw, ch, &fx, &fy, &fw, &fh);
        }
        want_stages = fw > 2 * frame->width && fh > 2 * frame->height ? 2 : 1;
    }
    check(w == cw && h == ch && (want_stages == 0 || stages == want_stages), name);
    if (vv4k_alloc(&reference, w, h) != 0) {
        return;
    }
    {
        int fx, fy, fw, fh;
        int k;
        for (k = 0; k < w * h; ++k) {
            reference.pixels[k] = 0xFF000000u;
        }
        if (stretch) {
            fx = fy = 0;
            fw = w;
            fh = h;
        } else {
            vv4k_fit_rect(frame->width, frame->height, w, h, &fx, &fy, &fw, &fh);
        }
        if (stages == 2) {
            vv4k_image x2, x4;
            vv4k_edge_directed_2x(frame, &x2);
            vv4k_edge_directed_2x(&x2, &x4);
            vv4k_fit_catmull_rom(&x4, frame->width, frame->height, 4.0, -1.5, &reference, fx, fy, fw, fh);
            vv4k_free(&x2);
            vv4k_free(&x4);
        } else {
            vv4k_image x2;
            vv4k_edge_directed_2x(frame, &x2);
            vv4k_fit_catmull_rom(&x2, frame->width, frame->height, 2.0, -0.5, &reference, fx, fy, fw, fh);
            vv4k_free(&x2);
        }
    }
    for (i = 0; i < w * h; ++i) {
        unsigned int a = buffer[i], b = reference.pixels[i];
        int c, d = 0;
        for (c = 0; c < 24; c += 8) {
            int e = abs((int)((a >> c) & 0xFF) - (int)((b >> c) & 0xFF));
            if (e > d) d = e;
        }
        if (d > worst) worst = d;
        if (d > 2) ++over;
    }
    if (g_strength == 100) {
        sprintf_s(name, sizeof name,
                  "%s: the picture is the filter's (largest difference %d/255, %.4f%% of pixels over 2)", label, worst,
                  100.0 * (double)over / ((double)w * h));
        check(worst <= 8 && over * 1000 < (long long)w * h, name);
    } else {
        printf("   %s: Strength %d, the picture written (largest difference from Strength 100's reference %d/255)\n",
               label, g_strength, worst);
    }
    sprintf_s(path, sizeof path, "%s.%s.%dx%d.argb", prefix, label, w, h);
    if (fopen_s(&file, path, "wb") == 0 && file != NULL) {
        fwrite(buffer, 4, (size_t)w * h, file);
        fclose(file);
    }
    vv4k_free(&reference);
}

/* vf1fsmouse.dll's conversion (window -> game) of window pixel (x, y). */
static void to_game(convert_fn convert, int x, int y, int *gx, int *gy) {
    *gx = x;
    *gy = y;
    convert(1, gx, gy);
}

static void mouse_checks(const char *label, convert_fn convert, rect_fn rect, int stretch) {
    int x, y, w, h, gx, gy, cw, ch;
    char name[200];
    RECT client;
    GetClientRect(g_hwnd, &client);
    cw = client.right;
    ch = client.bottom;
    if (!rect(&x, &y, &w, &h)) {
        sprintf_s(name, sizeof name, "%s: the sharp picture's rectangle is there for the mouse", label);
        check(0, name);
        return;
    }
    to_game(convert, x + w / 2, y + h / 2, &gx, &gy);
    sprintf_s(name, sizeof name, "%s: the mouse in the middle of the sharp picture is the game's middle (%d,%d)", label,
              gx, gy);
    check(abs(gx - GAME_W / 2) <= 1 && abs(gy - GAME_H / 2) <= 1, name);
    to_game(convert, x + w - 1, y + h - 1, &gx, &gy);
    sprintf_s(name, sizeof name, "%s: the picture's last pixel is the game's last (%d,%d)", label, gx, gy);
    check(gx == GAME_W - 1 && gy == GAME_H - 1, name);
    to_game(convert, x, y, &gx, &gy);
    sprintf_s(name, sizeof name, "%s: the picture's first pixel is the game's first (%d,%d)", label, gx, gy);
    check(gx == 0 && gy == 0, name);
    if (!stretch && x > 2) {
        to_game(convert, x / 2, ch / 2, &gx, &gy);
        sprintf_s(name, sizeof name, "%s: the mouse over the left bar is the picture's left edge (%d,%d)", label, gx,
                  gy);
        check(gx == 0, name);
    }
    {
        /* game -> window -> game: the pointer warp lands on the same picture pixel */
        int px = 123, py = 456, wx, wy;
        wx = px;
        wy = py;
        convert(0, &wx, &wy);
        to_game(convert, wx, wy, &gx, &gy);
        sprintf_s(name, sizeof name, "%s: the pointer warp lands on the same picture pixel (%d,%d -> %d,%d -> %d,%d)",
                  label, px, py, wx, wy, gx, gy);
        check(gx == px && gy == py && wx >= x && wx < x + w && wy >= y && wy < y + h, name);
    }
    (void)cw;
}

/* ---- still frames: a frame identical to the one on screen is not drawn again ---------------------------------------- */

typedef int(__cdecl *draws_fn)(void);
static unsigned int g_still_buffer[4096 * 2400];
static unsigned int g_still_first[4096 * 2400];

/* The largest color difference between the companion's last picture (g_still_buffer) and the CPU reference of
   `frame` (2x). */
static int still_worst(const vv4k_image *frame, int w, int h, int stretch) {
    vv4k_image reference, x2;
    int fx, fy, fw, fh, i, worst = 0;
    if (vv4k_alloc(&reference, w, h) != 0) {
        return 255;
    }
    for (i = 0; i < w * h; ++i) {
        reference.pixels[i] = 0xFF000000u;
    }
    if (stretch) {
        fx = fy = 0;
        fw = w;
        fh = h;
    } else {
        vv4k_fit_rect(frame->width, frame->height, w, h, &fx, &fy, &fw, &fh);
    }
    vv4k_edge_directed_2x(frame, &x2);
    vv4k_fit_catmull_rom(&x2, frame->width, frame->height, 2.0, -0.5, &reference, fx, fy, fw, fh);
    vv4k_free(&x2);
    for (i = 0; i < w * h; ++i) {
        unsigned int a = g_still_buffer[i], b = reference.pixels[i];
        int c;
        for (c = 0; c < 24; c += 8) {
            int e = abs((int)((a >> c) & 0xFF) - (int)((b >> c) & 0xFF));
            if (e > worst) worst = e;
        }
    }
    vv4k_free(&reference);
    return worst;
}

/* One game frame of `frame`: `want_draw` says whether the companion must draw it (1) or keep the picture on screen
   (0); either way the picture on screen must be the filter's picture of `frame`. */
static void still_step(const char *label, picture_fn picture, draws_fn draws, const vv4k_image *frame, int stretch,
                       int want_draw) {
    char name[256];
    int before = draws(), drew, w = 0, h = 0, stages = 0, worst;
    run_frame(GAME_FRAME, g_object, g_surface);
    drain();
    drew = draws() - before;
    sprintf_s(name, sizeof name, "still frames, %s: %s (%d drawn)", label, want_draw ? "drawn" : "not drawn again",
              drew);
    check(want_draw ? drew == 1 : drew == 0, name);
    if (!picture(g_still_buffer, (int)(sizeof g_still_buffer / sizeof g_still_buffer[0]), &w, &h, &stages)) {
        check(0, "still frames: the companion drew a picture");
        return;
    }
    if (g_strength == 100 && stages == 1) {
        worst = still_worst(frame, w, h, stretch);
        sprintf_s(name, sizeof name,
                  "still frames, %s: the picture on screen is this frame's (largest difference %d/255)", label, worst);
        check(worst <= 8, name);
    }
}

static void fill(vv4k_image *frame, int x0, int y0, int x1, int y1, unsigned int color) {
    int x, y;
    for (y = y0; y < y1; ++y) {
        for (x = x0; x < x1; ++x) {
            frame->pixels[y * frame->width + x] = color;
        }
    }
}

/* A still screen, a popup opening and closing, the mouse pointer moving, an animation, and a long still stretch.
   `frame` is the game's picture surface: changed in place, then put back. */
static void still_frames(picture_fn picture, draws_fn draws, vv4k_image *frame, int stretch) {
    vv4k_image base;
    int i, w = 0, h = 0, stages = 0;
    char name[200];
    if (vv4k_alloc(&base, frame->width, frame->height) != 0) {
        return;
    }
    memcpy(base.pixels, frame->pixels, (size_t)frame->width * frame->height * 4);
    still_step("a still screen", picture, draws, frame, stretch, 0);   /* the frames before drew it already */
    picture(g_still_first, (int)(sizeof g_still_first / sizeof g_still_first[0]), &w, &h, &stages);
    for (i = 0; i < 5; ++i) {
        still_step("a still screen", picture, draws, frame, stretch, 0);
    }
    /* a popup opens: a panel with a border in the middle */
    fill(frame, 200, 150, 600, 450, 0xFF3A6EA5u);
    fill(frame, 210, 160, 590, 440, 0xFFF4EEDCu);
    still_step("a popup opens", picture, draws, frame, stretch, 1);
    still_step("the popup stays", picture, draws, frame, stretch, 0);
    still_step("the popup stays", picture, draws, frame, stretch, 0);
    /* the popup closes: the screen under it again */
    memcpy(frame->pixels, base.pixels, (size_t)frame->width * frame->height * 4);
    still_step("the popup closes", picture, draws, frame, stretch, 1);
    picture(g_still_buffer, (int)(sizeof g_still_buffer / sizeof g_still_buffer[0]), &w, &h, &stages);
    check(memcmp(g_still_buffer, g_still_first, (size_t)w * h * 4) == 0,
          "still frames: after the popup closes the picture is the first one, byte for byte");
    still_step("the screen stays", picture, draws, frame, stretch, 0);
    /* the mouse pointer (the game draws it into its picture) appears, moves one pixel, stops */
    fill(frame, 400, 300, 412, 319, 0xFFFFFFFFu);
    still_step("the mouse pointer appears", picture, draws, frame, stretch, 1);
    memcpy(frame->pixels, base.pixels, (size_t)frame->width * frame->height * 4);
    fill(frame, 401, 300, 413, 319, 0xFFFFFFFFu);
    still_step("the mouse pointer moves one pixel", picture, draws, frame, stretch, 1);
    still_step("the mouse pointer stops", picture, draws, frame, stretch, 0);
    /* an animation: a small part changes every frame */
    for (i = 0; i < 4; ++i) {
        fill(frame, 100 + 8 * i, 500, 108 + 8 * i, 508, 0xFF00C000u + (unsigned int)i * 0x10u);
        sprintf_s(name, sizeof name, "an animation, frame %d", i + 1);
        still_step(name, picture, draws, frame, stretch, 1);
    }
    /* only the picture's last pixel changes */
    frame->pixels[frame->width * frame->height - 1] ^= 0x00010101u;
    still_step("only the last pixel changes", picture, draws, frame, stretch, 1);
    /* a long still stretch: drawn again once in 31 frames, the same picture */
    {
        int before = draws();
        for (i = 0; i < 31; ++i) {
            run_frame(GAME_FRAME, g_object, g_surface);
            drain();
        }
        sprintf_s(name, sizeof name, "still frames: 31 still frames are drawn again once (%d)", draws() - before);
        check(draws() - before == 1, name);
    }
    memcpy(frame->pixels, base.pixels, (size_t)frame->width * frame->height * 4);
    still_step("back to the first screen", picture, draws, frame, stretch, 1);
    picture(g_still_buffer, (int)(sizeof g_still_buffer / sizeof g_still_buffer[0]), &w, &h, &stages);
    check(memcmp(g_still_buffer, g_still_first, (size_t)w * h * 4) == 0,
          "still frames: the first screen again is the first picture, byte for byte");
    vv4k_free(&base);
}

static int run(int argc, char **argv) {
    char path[MAX_PATH * 2];
    int fixed, stretch, installed, big_window = 0;
    HMODULE fix, mouse = NULL;
    startup_fn startup;
    installed_fn is_installed;
    use_module_fn use_module;
    void_fn step_down;
    rect_fn rect;
    picture_fn picture;
    convert_fn convert = NULL;
    init_fn s_init;
    window_xy_fn real_size;
    void *window, *renderer, *texture;
    unsigned char info[64];
    vv4k_image frame;
    FILE *file;

    {
        MEMORY_BASIC_INFORMATION mbi;
        VirtualQuery((void *)0x400000, &mbi, sizeof mbi);
        if (!(mbi.State == MEM_RESERVE && mbi.AllocationBase == (void *)0x400000)) {
            /* Windows maps its own data into low addresses while a process starts: start again, suspended, with
               0x400000 held for the game's executable, and pass on the exit code. */
            STARTUPINFOW si;
            PROCESS_INFORMATION pi;
            DWORD code = 1;
            if (GetEnvironmentVariableA("VF1_SHARP_PICTURE_CHILD", path, sizeof path) != 0) {
                printf("FAIL 0x400000 could not be held for the game\n");
                return 2;
            }
            SetEnvironmentVariableA("VF1_SHARP_PICTURE_CHILD", "1");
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
    if (argc < 7) {
        printf("usage: sharp_picture_harness <SDL2.dll folder> <game exe> <companion> <frame.argb> <out prefix>"
               " fixed|refused [stretch] [<vf1fsmouse test DLL>]\n");
        return 2;
    }
    fixed = strcmp(argv[6], "fixed") == 0;
    stretch = argc > 7 && strcmp(argv[7], "stretch") == 0;
    if (vv4k_alloc(&frame, GAME_W, GAME_H) != 0 || fopen_s(&file, argv[4], "rb") != 0 || file == NULL) {
        printf("FAIL read %s\n", argv[4]);
        return 3;
    }
    fread(frame.pixels, 4, (size_t)GAME_W * GAME_H, file);
    fclose(file);
    {
        /* settings.ini beside the companion: [SharpPicture] Fit=stretch, or none (black bars) */
        char ini[MAX_PATH * 2], *slash;
        lstrcpynA(ini, argv[3], MAX_PATH);
        slash = strrchr(ini, '\\');
        if (slash != NULL) {
            lstrcpyA(slash + 1, "settings.ini");
            DeleteFileA(ini);
            if (stretch) {
                WritePrivateProfileStringA("SharpPicture", "Fit", "stretch", ini);
            }
            /* "Sharp Picture.ini": the AI 4K Filter's Strength only */
            {
                char value[16];
                if (GetEnvironmentVariableA("VF1_SHARP_PICTURE_STRENGTH", value, sizeof value) != 0) {
                    g_strength = atoi(value);
                }
                sprintf_s(value, sizeof value, "%d", g_strength);
                lstrcpyA(slash + 1, "Sharp Picture.ini");
                DeleteFileA(ini);
                WritePrivateProfileStringA("Sharp Picture", "Strength", value, ini);
            }
        }
    }
    sprintf_s(path, sizeof path, "%s\\SDL2.dll", argv[1]);
    g_sdl = LoadLibraryA(path);
    if (g_sdl == NULL || !map_game(argv[2])) {
        printf("FAIL load SDL2.dll or map %s\n", argv[2]);
        return 4;
    }
    if (!fixed) {
        /* the frame routine's first call (SDL_UpdateTexture) no longer reaches the import: not the stock game */
        unsigned char *at = (unsigned char *)(UINT_PTR)GAME_FRAME;
        int i;
        for (i = 0; i < 0x40; ++i) {
            if (at[i] == 0xE8) {
                at[i + 1] ^= 0x01;
                break;
            }
        }
    }
    fix = LoadLibraryA(argv[3]);
    startup = fix ? (startup_fn)GetProcAddress(fix, "VF1SharpPicture_Startup") : NULL;
    is_installed = fix ? (installed_fn)GetProcAddress(fix, "VF1SharpPicture_Installed") : NULL;
    use_module = fix ? (use_module_fn)GetProcAddress(fix, "VF1SharpPicture_TestUseModule") : NULL;
    step_down = fix ? (void_fn)GetProcAddress(fix, "VF1SharpPicture_TestStepDown") : NULL;
    rect = fix ? (rect_fn)GetProcAddress(fix, "VF1SharpPicture_Rect") : NULL;
    picture = fix ? (picture_fn)GetProcAddress(fix, "VF1SharpPicture_TestPicture") : NULL;
    if (!startup || !is_installed || !use_module || !step_down || !rect || !picture) {
        printf("FAIL companion exports\n");
        return 5;
    }
    use_module((HMODULE)g_image);
    s_poll = (poll_fn)GetProcAddress(g_sdl, "SDL_PollEvent");
    s_init = (init_fn)GetProcAddress(g_sdl, "SDL_Init");
    real_size = (window_xy_fn)GetProcAddress(g_sdl, "SDL_SetWindowSize");
    if (s_init(0x20u) != 0) {
        printf("FAIL SDL_Init\n");
        return 6;
    }
    /* As ldwGame's constructor: through the game's own imports; HIDDEN added so nobody sees it. */
    window = ((create_window_fn)*game_import("SDL_CreateWindow"))("sharp_picture_harness", 0x2FFF0000, 0x2FFF0000,
                                                                  GAME_W, GAME_H, 0x20u | 0x8u);
    renderer = window ? ((create_renderer_fn)*game_import("SDL_CreateRenderer"))(window, -1, 0) : NULL;
    texture = renderer ? ((create_texture_fn)*game_import("SDL_CreateTexture"))(renderer, 0x16362004u, 1, GAME_W,
                                                                                  GAME_H)
                       : NULL;
    if (texture == NULL) {
        printf("FAIL SDL window, renderer or texture\n");
        return 7;
    }
    ((hint_fn)*game_import("SDL_SetHint"))("SDL_RENDER_SCALE_QUALITY", "linear");
    ((logical_fn)*game_import("SDL_RenderSetLogicalSize"))(renderer, GAME_W, GAME_H);
    memset(info, 0, sizeof info);
    info[0] = 2;
    info[2] = 3;
    ((wm_info_fn)GetProcAddress(g_sdl, "SDL_GetWindowWMInfo"))(window, info);
    g_hwnd = *(HWND *)(info + 8);

    /* vf1fun.dll starts it now, from theGame::Init's slot */
    startup();
    installed = is_installed();
    check(installed == fixed, fixed ? "installed with the stock SDL 2.0.3 and game"
                                    : "nothing installed when the frame routine is not the stock one");
    if (!fixed) {
        RECT client;
        GetClientRect(g_hwnd, &client);
        check(client.right == GAME_W && client.bottom == GAME_H, "refused: the game's window keeps its 800x600");
        printf("== %d check(s), %d failure(s) ==\n", g_checks, g_failures);
        return g_failures ? 1 : 0;
    }
    if (argc > 8) {
        /* Fix Vanilla Game Bugs' mouse fix, started after this companion as vf1fun.dll starts it */
        typedef int(__cdecl *fm_startup_fn)(void);
        mouse = LoadLibraryA(argv[8]);
        if (mouse == NULL || GetProcAddress(mouse, "VF1FullscreenMouse_TestUseModule") == NULL) {
            printf("FAIL load the vf1fsmouse test DLL\n");
            return 8;
        }
        ((use_module_fn)GetProcAddress(mouse, "VF1FullscreenMouse_TestUseModule"))((HMODULE)g_image);
        check(((fm_startup_fn)GetProcAddress(mouse, "VF1FullscreenMouse_Startup"))() == 1,
              "vf1fsmouse.dll installed beside it");
        convert = (convert_fn)GetProcAddress(mouse, "VF1FullscreenMouse_TestConvert");
    }
    if (argc > 9) {
        /* Big Game Window (1024x768), started after the mouse fix as vf1fun.dll starts it */
        HMODULE big = LoadLibraryA(argv[9]);
        if (big == NULL || GetProcAddress(big, "VF1BigWindow_TestUseModule") == NULL) {
            printf("FAIL load the vf1bigwindow test DLL\n");
            return 9;
        }
        ((use_module_fn)GetProcAddress(big, "VF1BigWindow_TestUseModule"))((HMODULE)g_image);
        check(((startup_fn)GetProcAddress(big, "VF1BigWindow_Startup"))() == 1,
              "vf1bigwindow.dll (Big Game Window) installed beside it");
        big_window = 1;
    }
    drain();
    {
        RECT client;
        char name[160];
        GetClientRect(g_hwnd, &client);
        if (big_window) {
            sprintf_s(name, sizeof name, "the window is 1024x768 (the Virtual Villagers games' size): %ldx%ld",
                      client.right, client.bottom);
            check(client.right == 1024 && client.bottom == 768, name);
        } else {
            sprintf_s(name, sizeof name, "without Big Game Window the filter keeps the game's window size: %ldx%ld",
                      client.right, client.bottom);
            check(client.right == GAME_W && client.bottom == GAME_H, name);
        }
    }
    /* the game's window object and picture surface, as far as the frame routine reads them */
    *(void **)(g_object + 0x34) = renderer;
    *(void **)(g_object + 0x38) = window;
    *(void **)(g_object + 0x3C) = texture;
    *(int *)(g_object + 0x50) = -1;            /* no pointer to put back */
    *(int *)(g_surface + 0x10) = GAME_W * 4;
    *(void **)(g_surface + 0x14) = frame.pixels;

    compare("window", picture, &frame, argv[5], stretch, 1);
    {
        int x, y, w, h, cw, ch;
        char name[200];
        RECT client;
        GetClientRect(g_hwnd, &client);
        cw = client.right;
        ch = client.bottom;
        check(rect(&x, &y, &w, &h) && (stretch ? (x == 0 && y == 0 && w == cw && h == ch)
                                               : (h == ch && abs(w * GAME_H - h * GAME_W) <= GAME_H &&
                                                  x == (cw - w) / 2)),
              stretch ? "window: the picture fills the window (stretch)" : "window: the picture's rectangle");
        if (!stretch && x > 2) {
            check(!click_reaches_game(x / 2, ch / 2), "window: a click on a black bar does nothing");
        }
        check(click_reaches_game(cw / 2, ch / 2), "window: a click on the picture reaches the game");
        sprintf_s(name, sizeof name, "window: rectangle %d,%d %dx%d", x, y, w, h);
        printf("   %s\n", name);
        if (convert != NULL) {
            mouse_checks("window", convert, rect, stretch);
        }
    }
    /* Full screen's size: the window made exactly the screen's size, still hidden (the game's full screen would show
       it on the person's screen).  SDL's own SetWindowSize, not the game's import. */
    real_size(window, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
    drain();
    compare("screen", picture, &frame, argv[5], stretch, -1);
    {
        int x, y, w, h;
        RECT client;
        GetClientRect(g_hwnd, &client);
        check(client.right == GetSystemMetrics(SM_CXSCREEN) && client.bottom > 2 * GetSystemMetrics(SM_CYSCREEN) / 3,
              "screen-size window: as wide as the screen (Windows keeps its frame on the screen)");
        if (rect(&x, &y, &w, &h)) {
            printf("   fullscreen: rectangle %d,%d %dx%d of %ldx%ld\n", x, y, w, h, client.right, client.bottom);
            if (!stretch && x > 2) {
                check(!click_reaches_game(x / 2, client.bottom / 2),
                      "screen-size window: a click on a black bar does nothing");
            }
            check(click_reaches_game(client.right / 2, client.bottom / 2),
                  "screen-size window: a click on the picture reaches the game");
        }
        if (convert != NULL) {
            mouse_checks("screen-size window", convert, rect, stretch);
        }
    }
    /* The GPU ran late: the rest of the session at 2x, the same filter otherwise. */
    step_down();
    compare("screen-2x", picture, &frame, argv[5], stretch, 1);
    /* The game leaves full screen: its SDL_SetWindowSize(800, 600) and SDL_SetWindowPosition, through its imports. */
    {
        RECT client;
        int x = 0, y = 0;
        ((get_xy_fn)GetProcAddress(g_sdl, "SDL_GetWindowPosition"))(window, &x, &y);
        ((window_xy_fn)*game_import("SDL_SetWindowSize"))(window, GAME_W, GAME_H);
        ((window_xy_fn)*game_import("SDL_SetWindowPosition"))(window, 400, 300);
        drain();
        GetClientRect(g_hwnd, &client);
        ((get_xy_fn)GetProcAddress(g_sdl, "SDL_GetWindowPosition"))(window, &x, &y);
        if (big_window) {
            char name[160];
            check(client.right == 1024 && client.bottom == 768,
                  "the game putting its window back to 800x600 gets 1024x768");
            sprintf_s(name, sizeof name, "its place keeps the 800x600 window's middle (400,300 -> %d,%d)", x, y);
            check(x == 400 - 112 && y == 300 - 84, name);
        } else {
            char name[160];
            check(client.right == GAME_W && client.bottom == GAME_H,
                  "without Big Game Window the game putting its window back to 800x600 gets 800x600");
            sprintf_s(name, sizeof name, "and its own place (400,300 -> %d,%d)", x, y);
            check(x == 400 && y == 300, name);
        }
        compare("back", picture, &frame, argv[5], stretch, 1);
        {
            draws_fn draws = (draws_fn)GetProcAddress(fix, "VF1SharpPicture_TestDraws");
            if (draws == NULL) {
                check(0, "the companion counts its drawn pictures");
            } else {
                still_frames(picture, draws, &frame, stretch);
            }
        }
        ((window_xy_fn)*game_import("SDL_SetWindowSize"))(window, 900, 700);
        drain();
        GetClientRect(g_hwnd, &client);
        check(client.right == 900 && client.bottom == 700, "any other size the game asks for is the game's");
    }
    ((quit_fn)GetProcAddress(g_sdl, "SDL_Quit"))();
    printf("== %d check(s), %d failure(s) ==\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}

int main(int argc, char **argv) {
    /* The screen's real pixels (system DPI aware), so a screen-size window can show the picture more than twice its
       size (the 4x path) on a laptop at 150%, as the game's window does on a 4K screen at 100%. */
    typedef BOOL(WINAPI * context_fn)(HANDLE);
    context_fn context = (context_fn)GetProcAddress(GetModuleHandleA("user32.dll"), "SetProcessDpiAwarenessContext");
    if (context == NULL || !context((HANDLE)(INT_PTR)-2)) {
        SetProcessDPIAware();
    }
    return run(argc, argv);
}
