/* The save folder companion: the player's save root stands in for Documents (docs/wip/custom-save-folder-plan.md).

   The owner, 2026-12-11: "Custom Save Folder Location for each of the games or all of them.  The default location =
   Documents\LDW\(Game Name) but I would like players to have the ability to select their own locations."  The player
   picks a folder for a patched copy, and the game keeps making LDW\<exe name> inside it.  The owner's "Full coverage"
   decision (2026-12-11, every patcher): every Documents lookup is redirected, or none is.

   PATCHER-NEUTRAL.  Every LDW-engine patcher ships this folder (native/vvfp_save_folder/) byte for byte; only the
   DLL's file name differs ("VVFP Save Folder.dll" here).  The companion finds its files beside itself, named after
   itself: the choice "<its name>.txt" (save_root.h) and the log "<its name> Log.txt".  No patcher's own header is
   included, and nothing in here names a game or a patcher.

   WHAT.  VvfpStartup, called by the patcher's startup loader before every other companion and before WinMain, reads
   the choice.  With a save root set it hot-patches shell32's eight Documents lookups for the whole process:

       SHGetSpecialFolderPathA/W, SHGetFolderPathA/W           (CSIDL_PERSONAL, any CSIDL_FLAG_*)
       SHGetKnownFolderPath, SHGetKnownFolderIDList            (FOLDERID_Documents)
       SHGetSpecialFolderLocation, SHGetFolderLocation         (CSIDL_PERSONAL, as an item ID list)

   so every Documents lookup -- the game's own SavePath and every companion's -- answers the save root.  Only the
   current user's Documents (no token) is answered; every other folder, and another user's Documents, go to Windows.
   With no file or an empty folder= nothing is patched: the stock game, byte for byte.

   ONE ANSWER FOR EVERY CALLER.  The game asks with the ANSI API and companions mostly with the wide one; both must
   name the same folder, or the game's saves and the companions' files would part.  The wide answers are the root as
   picked; the ANSI answers are its exact ANSI spelling (no best-fit letters), else its 8.3 short name.  A missing
   root is made again, with its missing parents, at every lookup, as the stock game re-makes its own folder.

   ALL OR NONE, AND NEVER SILENT.  32-bit system functions begin with the hot-patch point "mov edi, edi" after five
   bytes of padding: the padding becomes "jmp handler" and the two bytes "jmp $-5"; the original is entered past
   them.  Every entry is checked, and made writable, before any is written; anything unexpected leaves all eight
   alone (a lookup this Windows does not export at all has no caller to miss).  When the redirect cannot be used at
   start -- an unusable choice file, a root that cannot be made or reached, no ANSI spelling, or a hook that cannot
   be installed -- nothing is patched, the game saves in Documents exactly as the stock game, the reason goes to the
   log, and the player is told ONCE, at start: "Your chosen save folder couldn't be used; this session saves to
   Documents\LDW\<game>."  When the root stops being usable during play (a drive unplugged), every later lookup goes
   to Windows for the rest of the session, together, and that is logged.

   Kernel32 only, besides shell32's own functions, ole32's CoTaskMemAlloc and user32's MessageBoxW, all found with
   GetProcAddress. */
#include <windows.h>
#include "save_root.h"

#define CSIDL_PERSONAL_ID 0x0005
#define CSIDL_FLAG_MASK_ID 0xFF00
#define HOOK_COUNT 8
#define OWN_PATH_CAP 1024
#define LOG_LIMIT (256 * 1024)

#define REDIRECT_OFF 0              /* nothing patched: the stock game */
#define REDIRECT_ON 1               /* every Documents lookup answers the save root */
#define REDIRECT_GAVE_UP 2          /* patched, but the root stopped being usable: every lookup goes to Windows */

/* FOLDERID_Documents, {FDD39AD0-238F-46AF-ADB4-6C85480369C7} */
static const GUID documents_id = {0xFDD39AD0, 0x238F, 0x46AF, {0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7}};

typedef HRESULT(WINAPI *folder_a_fn)(HWND, int, HANDLE, DWORD, LPSTR);
typedef HRESULT(WINAPI *folder_w_fn)(HWND, int, HANDLE, DWORD, LPWSTR);
typedef BOOL(WINAPI *special_a_fn)(HWND, LPSTR, int, BOOL);
typedef BOOL(WINAPI *special_w_fn)(HWND, LPWSTR, int, BOOL);
typedef HRESULT(WINAPI *known_path_fn)(const GUID *, DWORD, HANDLE, PWSTR *);
typedef HRESULT(WINAPI *known_list_fn)(const GUID *, DWORD, HANDLE, void **);
typedef HRESULT(WINAPI *special_location_fn)(HWND, int, void **);
typedef HRESULT(WINAPI *folder_location_fn)(HWND, int, HANDLE, DWORD, void **);
typedef void *(WINAPI *id_list_fn)(PCWSTR);
typedef LPVOID(WINAPI *task_alloc_fn)(SIZE_T);
typedef int(WINAPI *message_box_fn)(HWND, LPCWSTR, LPCWSTR, UINT);

static folder_a_fn real_folder_a;
static folder_w_fn real_folder_w;
static special_a_fn real_special_a;
static special_w_fn real_special_w;
static known_path_fn real_known_path;
static known_list_fn real_known_list;
static special_location_fn real_special_location;
static folder_location_fn real_folder_location;
static id_list_fn id_list_from_path;        /* shell32's ILCreateFromPathW */
static task_alloc_fn task_alloc;            /* ole32's CoTaskMemAlloc */

static HMODULE self;
static wchar_t save_root[MAX_PATH];
static volatile LONG redirect = REDIRECT_OFF;

/* ---------------------------------------------------------------------------------------- its own files */

/* "<this DLL's folder>\<this DLL's name without .dll><suffix>".  1 when it fits. */
static int own_file(wchar_t *out, DWORD cap, const wchar_t *suffix) {
    DWORD n = GetModuleFileNameW(self, out, cap);
    if (n <= 4 || n >= cap || lstrcmpiW(out + n - 4, L".dll") != 0
        || n - 4 + (DWORD)lstrlenW(suffix) + 1 > cap) {
        return 0;
    }
    lstrcpyW(out + n - 4, suffix);
    return 1;
}

/* The game's save folder name: the executable's file name up to its FIRST dot, as the engine cuts it. */
static void game_name(wchar_t *out, int cap) {
    wchar_t path[OWN_PATH_CAP];
    wchar_t *name = path;
    wchar_t *p;
    DWORD n = GetModuleFileNameW(NULL, path, OWN_PATH_CAP);
    if (n == 0 || n >= OWN_PATH_CAP) {
        lstrcpynW(out, L"<game>", cap);
        return;
    }
    for (p = path; *p != L'\0'; ++p) {
        if (*p == L'\\' || *p == L'/') {
            name = p + 1;
        }
    }
    for (p = name; *p != L'\0' && *p != L'.'; ++p) {
    }
    *p = L'\0';
    lstrcpynW(out, name, cap);
}

static void put_number(wchar_t *out, unsigned value, int digits) {
    int i;
    for (i = digits - 1; i >= 0; --i) {
        out[i] = (wchar_t)(L'0' + value % 10);
        value /= 10;
    }
}

/* Append "<local date and time>  <text>" to "<its name> Log.txt" (UTF-8), starting it again past LOG_LIMIT. */
static void log_line(const wchar_t *text) {
    wchar_t path[OWN_PATH_CAP];
    wchar_t line[1024];
    char bytes[3 * 1024];
    SYSTEMTIME now;
    LARGE_INTEGER size;
    LARGE_INTEGER zero;
    HANDLE file;
    DWORD written;
    int n;
    if (!own_file(path, OWN_PATH_CAP, L" Log.txt")) {
        return;
    }
    GetLocalTime(&now);
    lstrcpyW(line, L"0000-00-00 00:00:00  ");
    put_number(line, now.wYear, 4);
    put_number(line + 5, now.wMonth, 2);
    put_number(line + 8, now.wDay, 2);
    put_number(line + 11, now.wHour, 2);
    put_number(line + 14, now.wMinute, 2);
    put_number(line + 17, now.wSecond, 2);
    lstrcpynW(line + 21, text, 1024 - 21 - 2);
    lstrcatW(line, L"\r\n");
    n = WideCharToMultiByte(CP_UTF8, 0, line, -1, bytes, sizeof bytes, NULL, NULL);
    if (n <= 1) {
        return;
    }
    file = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_ALWAYS,
                       FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) {
        return;
    }
    zero.QuadPart = 0;
    if (GetFileSizeEx(file, &size) && size.QuadPart > LOG_LIMIT) {
        SetFilePointerEx(file, zero, NULL, FILE_BEGIN);
        SetEndOfFile(file);
    } else {
        SetFilePointerEx(file, zero, NULL, FILE_END);
    }
    WriteFile(file, bytes, (DWORD)(n - 1), &written, NULL);
    CloseHandle(file);
}

static HMODULE system_dll(const wchar_t *name) {
    HMODULE module = LoadLibraryExW(name, NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    return module != NULL ? module : LoadLibraryW(name);      /* before the KB2533623 search flags */
}

/* The one notice, at start: the save root cannot be used, so this session saves where the stock game would.  The
   same words go to the log, with the reason. */
static void give_up_at_start(const wchar_t *reason) {
    wchar_t name[MAX_PATH];
    wchar_t text[1024];
    message_box_fn message_box;
    HMODULE user;
    game_name(name, MAX_PATH);
    lstrcpyW(text, L"Your chosen save folder couldn't be used; this session saves to Documents\\LDW\\");
    lstrcatW(text, name);
    lstrcatW(text, L".");
    {
        wchar_t entry[1024];
        lstrcpyW(entry, text);
        lstrcatW(entry, L" Save folder: ");
        lstrcatW(entry, save_root[0] != L'\0' ? save_root : L"(not read)");
        lstrcatW(entry, L". Reason: ");
        lstrcpynW(entry + lstrlenW(entry), reason, 1024 - lstrlenW(entry) - 1);
        log_line(entry);
    }
#ifndef SAVE_FOLDER_NO_NOTICE_BOX
    user = system_dll(L"user32.dll");
    message_box = user != NULL ? (message_box_fn)(void *)GetProcAddress(user, "MessageBoxW") : NULL;
    if (message_box != NULL) {
        if (save_root[0] != L'\0') {
            lstrcatW(text, L"\n\n");
            lstrcatW(text, save_root);
        }
        message_box(NULL, text, L"Save Folder", MB_OK | MB_ICONWARNING | MB_SETFOREGROUND);
    }
#else
    (void)user;
    (void)message_box;
#endif
}

/* ---------------------------------------------------------------------------------------- the save root */

/* Make `path` and its missing parents (a drive root or a share is never made).  1 when it is a folder now. */
static int make_folder(const wchar_t *path) {
    wchar_t part[MAX_PATH];
    int n = lstrlenW(path);
    int i;
    int start;
    DWORD attributes = GetFileAttributesW(path);
    if (attributes != INVALID_FILE_ATTRIBUTES) {
        return (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
    }
    if (n >= MAX_PATH) {
        return 0;
    }
    lstrcpynW(part, path, MAX_PATH);
    if (part[0] == L'\\' && part[1] == L'\\') {
        /* \\server\share\ is never made: start after the share's name */
        int slashes = 0;
        for (start = 2; start < n; ++start) {
            if (part[start] == L'\\' && ++slashes == 2) {
                break;
            }
        }
        ++start;
    } else {
        start = 3;                 /* after "X:\" */
    }
    for (i = start; i <= n; ++i) {
        if (i == n || part[i] == L'\\') {
            wchar_t saved = part[i];
            part[i] = L'\0';
            if (!CreateDirectoryW(part, NULL) && GetLastError() != ERROR_ALREADY_EXISTS) {
                part[i] = saved;
                break;
            }
            part[i] = saved;
        }
    }
    attributes = GetFileAttributesW(path);
    return attributes != INVALID_FILE_ATTRIBUTES && (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
}

/* The root's ANSI spelling: exact, else its 8.3 short name spelled exactly.  1 when there is one. */
static int ansi_spelling(const wchar_t *root, char *out) {
    wchar_t short_name[MAX_PATH];
    BOOL lost = FALSE;
    DWORD n;
    if (WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, root, -1, out, MAX_PATH, NULL, &lost) > 0 && !lost) {
        return 1;
    }
    n = GetShortPathNameW(root, short_name, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) {
        return 0;
    }
    lost = FALSE;
    return WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, short_name, -1, out, MAX_PATH, NULL, &lost) > 0
        && !lost;
}

/* Why the root cannot be used right now (made again when missing); NULL when it can, with `ansi` its spelling. */
static const wchar_t *root_problem(char *ansi) {
    if (!make_folder(save_root)) {
        return L"the folder could not be made or reached (a drive that is not connected?)";
    }
    if (!ansi_spelling(save_root, ansi)) {
        return L"the game's ANSI calls cannot spell its name, and it has no 8.3 short name";
    }
    return NULL;
}

/* Whether this lookup is answered with the root, while the redirect is on.  A root that stopped being usable turns
   the redirect off for the rest of the session, for every lookup together. */
static int answer_root(char *ansi) {
    const wchar_t *problem;
    if (redirect != REDIRECT_ON) {
        return 0;
    }
    problem = root_problem(ansi);
    if (problem == NULL) {
        return 1;
    }
    if (InterlockedExchange(&redirect, REDIRECT_GAVE_UP) == REDIRECT_ON) {
        wchar_t entry[1024];
        lstrcpyW(entry, L"The chosen save folder stopped being usable during play; the rest of this session saves "
                        L"to Documents. Save folder: ");
        lstrcatW(entry, save_root);
        lstrcatW(entry, L". Reason: ");
        lstrcatW(entry, problem);
        log_line(entry);
    }
    return 0;
}

static int is_documents(int csidl, HANDLE token) {
    return (csidl & ~CSIDL_FLAG_MASK_ID) == CSIDL_PERSONAL_ID && token == NULL;
}

static int is_documents_id(const GUID *id, HANDLE token) {
    int i;
    if (id == NULL || token != NULL || id->Data1 != documents_id.Data1 || id->Data2 != documents_id.Data2
        || id->Data3 != documents_id.Data3) {
        return 0;
    }
    for (i = 0; i < 8; ++i) {
        if (id->Data4[i] != documents_id.Data4[i]) {
            return 0;
        }
    }
    return 1;
}

/* ---------------------------------------------------------------------------------------- the eight lookups */

static HRESULT WINAPI folder_a(HWND window, int csidl, HANDLE token, DWORD flags, LPSTR out) {
    char ansi[MAX_PATH];
    if (out != NULL && is_documents(csidl, token) && answer_root(ansi)) {
        lstrcpynA(out, ansi, MAX_PATH);
        return S_OK;
    }
    return real_folder_a(window, csidl, token, flags, out);
}

static HRESULT WINAPI folder_w(HWND window, int csidl, HANDLE token, DWORD flags, LPWSTR out) {
    char ansi[MAX_PATH];
    if (out != NULL && is_documents(csidl, token) && answer_root(ansi)) {
        lstrcpynW(out, save_root, MAX_PATH);
        return S_OK;
    }
    return real_folder_w(window, csidl, token, flags, out);
}

static BOOL WINAPI special_a(HWND window, LPSTR out, int csidl, BOOL create) {
    char ansi[MAX_PATH];
    if (out != NULL && is_documents(csidl, NULL) && answer_root(ansi)) {
        lstrcpynA(out, ansi, MAX_PATH);
        return TRUE;
    }
    return real_special_a(window, out, csidl, create);
}

static BOOL WINAPI special_w(HWND window, LPWSTR out, int csidl, BOOL create) {
    char ansi[MAX_PATH];
    if (out != NULL && is_documents(csidl, NULL) && answer_root(ansi)) {
        lstrcpynW(out, save_root, MAX_PATH);
        return TRUE;
    }
    return real_special_w(window, out, csidl, create);
}

/* The caller frees the path with CoTaskMemFree, as for Windows' own answer. */
static HRESULT WINAPI known_path(const GUID *id, DWORD flags, HANDLE token, PWSTR *out) {
    char ansi[MAX_PATH];
    if (out != NULL && is_documents_id(id, token) && answer_root(ansi)) {
        int length = lstrlenW(save_root) + 1;
        PWSTR copy = (PWSTR)task_alloc((SIZE_T)length * sizeof(wchar_t));
        *out = copy;
        if (copy == NULL) {
            return E_OUTOFMEMORY;
        }
        lstrcpynW(copy, save_root, length);
        return S_OK;
    }
    return real_known_path(id, flags, token, out);
}

/* The item ID list forms: the root's list, made by shell32 (ILCreateFromPathW), freed by the caller with ILFree or
   CoTaskMemFree, as for Windows' own answer. */
static HRESULT root_id_list(void **out) {
    *out = id_list_from_path(save_root);
    return *out != NULL ? S_OK : E_FAIL;
}

static HRESULT WINAPI known_list(const GUID *id, DWORD flags, HANDLE token, void **out) {
    char ansi[MAX_PATH];
    if (out != NULL && is_documents_id(id, token) && answer_root(ansi)) {
        return root_id_list(out);
    }
    return real_known_list(id, flags, token, out);
}

static HRESULT WINAPI special_location(HWND window, int csidl, void **out) {
    char ansi[MAX_PATH];
    if (out != NULL && is_documents(csidl, NULL) && answer_root(ansi)) {
        return root_id_list(out);
    }
    return real_special_location(window, csidl, out);
}

static HRESULT WINAPI folder_location(HWND window, int csidl, HANDLE token, DWORD flags, void **out) {
    char ansi[MAX_PATH];
    if (out != NULL && is_documents(csidl, token) && answer_root(ansi)) {
        return root_id_list(out);
    }
    return real_folder_location(window, csidl, token, flags, out);
}

/* ---------------------------------------------------------------------------------------- installing */

static const char *const hook_names[HOOK_COUNT] = {
    "SHGetFolderPathA", "SHGetFolderPathW", "SHGetSpecialFolderPathA", "SHGetSpecialFolderPathW",
    "SHGetKnownFolderPath", "SHGetKnownFolderIDList", "SHGetSpecialFolderLocation", "SHGetFolderLocation",
};

static wchar_t install_problem[200];

static const wchar_t *hook_problem(const wchar_t *what, const char *name) {
    wchar_t wide[64];
    if (MultiByteToWideChar(CP_ACP, 0, name, -1, wide, 64) <= 0) {
        wide[0] = L'\0';
    }
    lstrcpyW(install_problem, L"shell32's ");
    lstrcatW(install_problem, wide);
    lstrcatW(install_problem, what);
    return install_problem;
}

/* Whether shell32's entry `f` is an untouched hot-patch point: "mov edi, edi" after five bytes of padding. */
static int patchable(const unsigned char *f) {
    int k;
    if (f[0] != 0x8B || f[1] != 0xFF) {
        return 0;
    }
    for (k = 1; k <= 5; ++k) {
        if (f[-k] != 0xCC && f[-k] != 0x90) {
            return 0;
        }
    }
    return 1;
}

/* Patch all eight lookups or none.  NULL when every lookup this Windows has is redirected; else why none is. */
static const wchar_t *install(void) {
    void *handlers[HOOK_COUNT];
    unsigned char *points[HOOK_COUNT];
    DWORD protection[HOOK_COUNT];
    HMODULE shell;
    HMODULE ole;
    int i;
    int j;
    handlers[0] = (void *)folder_a;
    handlers[1] = (void *)folder_w;
    handlers[2] = (void *)special_a;
    handlers[3] = (void *)special_w;
    handlers[4] = (void *)known_path;
    handlers[5] = (void *)known_list;
    handlers[6] = (void *)special_location;
    handlers[7] = (void *)folder_location;
    shell = system_dll(L"shell32.dll");
    if (shell == NULL) {
        return L"shell32.dll could not be loaded";
    }
    for (i = 0; i < HOOK_COUNT; ++i) {
        points[i] = (unsigned char *)(void *)GetProcAddress(shell, hook_names[i]);
        if (points[i] == NULL) {
            continue;              /* not on this Windows: nothing can call it */
        }
        if (!patchable(points[i])) {
            return hook_problem(L" does not start as expected, so no Documents lookup was redirected", hook_names[i]);
        }
        for (j = 0; j < i; ++j) {
            if (points[j] == points[i]) {
                return hook_problem(L" shares its entry with another lookup, so no Documents lookup was redirected",
                                    hook_names[i]);
            }
        }
    }
    if (points[4] != NULL) {
        ole = system_dll(L"ole32.dll");
        task_alloc = ole != NULL ? (task_alloc_fn)(void *)GetProcAddress(ole, "CoTaskMemAlloc") : NULL;
        if (task_alloc == NULL) {
            return L"ole32's CoTaskMemAlloc was not found, so no Documents lookup was redirected";
        }
    }
    if (points[5] != NULL || points[6] != NULL || points[7] != NULL) {
        id_list_from_path = (id_list_fn)(void *)GetProcAddress(shell, "ILCreateFromPathW");
        if (id_list_from_path == NULL) {
            return L"shell32's ILCreateFromPathW was not found, so no Documents lookup was redirected";
        }
    }
    /* Every entry is made writable before any is written, and the protections are put back in reverse order
       only after all are written: two entries may share a page, and the first one's protection, put back early,
       would make the page read-only again under the second. */
    for (i = 0; i < HOOK_COUNT; ++i) {
        if (points[i] != NULL && !VirtualProtect(points[i] - 5, 7, PAGE_EXECUTE_READWRITE, &protection[i])) {
            for (j = i - 1; j >= 0; --j) {
                if (points[j] != NULL) {
                    VirtualProtect(points[j] - 5, 7, protection[j], &protection[j]);
                }
            }
            return hook_problem(L" could not be made writable, so no Documents lookup was redirected",
                                hook_names[i]);
        }
    }
    /* The originals are entered past the two patched bytes. */
    real_folder_a = (folder_a_fn)(void *)(points[0] + 2);
    real_folder_w = (folder_w_fn)(void *)(points[1] + 2);
    real_special_a = (special_a_fn)(void *)(points[2] + 2);
    real_special_w = (special_w_fn)(void *)(points[3] + 2);
    real_known_path = (known_path_fn)(void *)(points[4] + 2);
    real_known_list = (known_list_fn)(void *)(points[5] + 2);
    real_special_location = (special_location_fn)(void *)(points[6] + 2);
    real_folder_location = (folder_location_fn)(void *)(points[7] + 2);
    redirect = REDIRECT_ON;
    for (i = 0; i < HOOK_COUNT; ++i) {
        unsigned char *f = points[i];
        if (f == NULL) {
            continue;
        }
        f[-5] = 0xE9;
        *(LONG *)(f - 4) = (LONG)((unsigned char *)handlers[i] - f);
        *(volatile WORD *)f = 0xF9EB;
        FlushInstructionCache(GetCurrentProcess(), f - 5, 7);
    }
    for (i = HOOK_COUNT - 1; i >= 0; --i) {
        if (points[i] != NULL) {
            VirtualProtect(points[i] - 5, 7, protection[i], &protection[i]);
        }
    }
    return NULL;
}

static void start(void) {
    wchar_t choice[OWN_PATH_CAP];
    char ansi[MAX_PATH];
    const wchar_t *problem;
    int status;
    if (!own_file(choice, OWN_PATH_CAP, L".txt")) {
        return;
    }
    status = save_root_read(choice, save_root);
    if (status == SAVE_ROOT_DEFAULT) {
        return;                    /* no file, or Documents chosen: the stock game */
    }
    if (status != SAVE_ROOT_SET) {
        save_root[0] = L'\0';
        give_up_at_start(L"the save folder setting could not be read");
        return;
    }
    problem = root_problem(ansi);
    if (problem == NULL) {
        problem = install();
    }
    if (problem != NULL) {
        give_up_at_start(problem);
    }
}

/* Called by the patcher's startup loader first, before every other companion and before WinMain. */
void __stdcall VvfpStartup(int game, unsigned int shipped) {
    static LONG started;
    (void)game;
    (void)shipped;
    if (InterlockedExchange(&started, 1) != 0) {
        return;
    }
    __try {
        start();
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        self = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
