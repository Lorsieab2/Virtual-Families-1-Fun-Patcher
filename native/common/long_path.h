/* long_path.h -- every DLL's file call on a save's path, past MAX_PATH too: the one shared long-path helper (the
   Virtual Families 2 patcher's runtime/native/common/long_path.h, its PR #790, ported with the same behavior).

   The game builds a save's path as an ANSI string (in the ANSI code page), and the DLLs build their sidecar, backup,
   temporary and log paths from it. A save folder deep enough puts those files past MAX_PATH (260), where every ANSI
   file call fails: before this header the files were never written there, and nothing was logged.

   Each vf2_long_* call below takes the ANSI path as the DLL built it:
     * shorter than VF2_LONG_FROM bytes (MAX_PATH - 12, the ANSI CreateDirectory's own limit): the very ANSI call the
       DLL made before, unchanged (the same function, the same arguments);
     * that long or longer: the wide call on the path's "\\?\" long form (vf2_long_form): "\\?\C:\...", or
       "\\?\UNC\server\share\..." for "\\server\share\...", converted from the ANSI code page (CP_ACP) exactly as the
       ANSI call converts it, made full by GetFullPathNameW as the ANSI call makes it (".." resolved, a name's
       trailing dots and spaces gone: the very file the short call names), and never ending in "\".
       A path that is not a whole one (no drive or server) is converted as it is.
   When even the long form cannot be made (it does not convert, or does not fit VF2_LONG_ROOM), the call fails with
   ERROR_FILENAME_EXCED_RANGE, as the ANSI call would: the caller's own failure path (keep the data, log) follows.
   Nothing else differs: the same flags (replace-existing, write-through), the same sharing, the same answers.

   The names are the Virtual Families 2 patcher's, so the file both patchers share word for word
   (native/vf1stats/family_stats.h) makes the very same calls. Beyond its calls, Virtual Families 1 needs four more:
   GetFileAttributesEx (the router, save_route.h), RemoveDirectory and SetFileAttributes (Start Over's wipe,
   vf1logs), and a folder's listing (FindFirstFile / FindNextFile on a pattern, the wipe too), each the same way.

   Header-only, file-static, kernel32 only, no C runtime. */
#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#define VF2_LONG_FROM 248       /* MAX_PATH - 12: a path of this many bytes or more goes by its long form */
/* the wide characters of one long form: a save's path (under MAX_PATH) with the deepest folders and helper names the
   DLLs add, and room to spare */
#define VF2_LONG_ROOM 768

static __inline unsigned vf2_long_len(const char *s) {
    unsigned n = 0;
    while (s[n]) ++n;
    return n;
}

/* The long form of the wide path `path` (nul-terminated) in `out` (`room` characters, the nul included):
   "\\?\C:\..." (or "\\?\UNC\server\share\..."), never ending in a backslash. A whole path (a drive or a server's) is
   first made full by GetFullPathNameW, as every ANSI or plain wide call makes it before it reaches the disk: ".."
   and "." are resolved, "/" becomes "\", and a name's trailing dots and spaces go ("Save 1." is "Save 1"), so the long
   form names the very file the short call would have (the "\\?\" form skips that step itself). A path already in
   that form ("\\?\" or "\\.\") or not a whole one (no drive or server) is kept as it is, its "/" made "\". Its length;
   0 when it cannot be made (does not fit). */
static __inline unsigned vf2_long_wform(const wchar_t *path, wchar_t *out, unsigned room) {
    wchar_t full[VF2_LONG_ROOM];
    const wchar_t *from = path, *prefix = L"";
    unsigned at = 0, i, n = 0;
    int slash0, slash1, drive;
    while (path[n]) ++n;
    if (n == 0 || room < 16) return 0;
    slash0 = path[0] == L'\\' || path[0] == L'/';
    slash1 = n > 1 && (path[1] == L'\\' || path[1] == L'/');
    drive = n > 2 && ((path[0] >= L'A' && path[0] <= L'Z') || (path[0] >= L'a' && path[0] <= L'z')) &&
            path[1] == L':' && (path[2] == L'\\' || path[2] == L'/');
    if (n > 3 && slash0 && slash1 && (path[2] == L'?' || path[2] == L'.') && (path[3] == L'\\' || path[3] == L'/')) {
        /* already "\\?\..." or "\\.\...": as it is */
    } else if ((slash0 && slash1) || drive) {
        DWORD got = GetFullPathNameW(path, VF2_LONG_ROOM, full, 0);
        if (got == 0 || got >= VF2_LONG_ROOM) return 0;
        if (slash0 && slash1) {                         /* \\server\share -> \\?\UNC\server\share */
            if (got < 2 || full[0] != L'\\' || full[1] != L'\\') return 0;
            prefix = L"\\\\?\\UNC";
            from = full + 1;
        } else {
            prefix = L"\\\\?\\";
            from = full;
        }
    }
    for (i = 0; prefix[i]; ++i) out[at++] = prefix[i];
    for (i = 0; from[i]; ++i) {
        if (at + 1 >= room) return 0;
        out[at++] = from[i] == L'/' ? L'\\' : from[i];  /* the long form takes only backslashes */
    }
    while (at > 7 && out[at - 1] == L'\\') --at;        /* "...\Save 1\" is "...\Save 1" */
    out[at] = 0;
    return at;
}

/* The wide long-path form of the ANSI `path` (`len` characters) in `out` (`room` characters, the nul included):
   converted from the ANSI code page (CP_ACP) exactly as the ANSI call converts it, then vf2_long_wform. Its length;
   0 when it cannot be made (does not fit or does not convert). */
static __inline unsigned vf2_long_form(const char *path, unsigned len, wchar_t *out, unsigned room) {
    wchar_t raw[VF2_LONG_ROOM];
    int got;
    if (len == 0 || room < 16) return 0;
    got = MultiByteToWideChar(CP_ACP, 0, path, (int)len, raw, VF2_LONG_ROOM - 1);
    if (got <= 0) return 0;
    raw[got] = 0;
    return vf2_long_wform(raw, out, room);
}

/* A wide path as a wide file call takes it: `path` itself when shorter than VF2_LONG_FROM characters (the very call as
   before), else its long form in `buffer` (VF2_LONG_ROOM). 0, with ERROR_FILENAME_EXCED_RANGE, when it cannot be
   made. For the DLLs' wide per-save paths (vf1fun's Custom Events file). */
static __inline const wchar_t *vf2_long_wpath(const wchar_t *path, wchar_t *buffer) {
    unsigned n = 0;
    while (path[n]) ++n;
    if (n < VF2_LONG_FROM) return path;
    if (vf2_long_wform(path, buffer, VF2_LONG_ROOM)) return buffer;
    SetLastError(ERROR_FILENAME_EXCED_RANGE);
    return 0;
}

/* `s` (ASCII) added to the wide path `out` (`*n` characters, `room` in all); 0 when it does not fit. */
static __inline int vf2_long_ascii(wchar_t *out, unsigned room, unsigned *n, const char *s) {
    unsigned i;
    for (i = 0; s[i]; ++i) {
        if (*n + 1 >= room) return 0;
        out[(*n)++] = (wchar_t)(unsigned char)s[i];
    }
    out[*n] = 0;
    return 1;
}

/* Whether `path` goes by the ANSI call, as it is (shorter than VF2_LONG_FROM). */
static __inline int vf2_long_short(const char *path) { return vf2_long_len(path) < VF2_LONG_FROM; }

/* `path`'s long form into `wide` (VF2_LONG_ROOM); 0, with ERROR_FILENAME_EXCED_RANGE, when it cannot be made. */
static __inline int vf2_long_wide(const char *path, wchar_t *wide) {
    if (vf2_long_form(path, vf2_long_len(path), wide, VF2_LONG_ROOM)) return 1;
    SetLastError(ERROR_FILENAME_EXCED_RANGE);
    return 0;
}

static __inline HANDLE vf2_long_CreateFile(const char *path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES sa,
                                           DWORD disposition, DWORD flags, HANDLE model) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return CreateFileA(path, access, share, sa, disposition, flags, model);
    if (!vf2_long_wide(path, wide)) return INVALID_HANDLE_VALUE;
    return CreateFileW(wide, access, share, sa, disposition, flags, model);
}

/* Both paths short: MoveFileExA; else both by their long forms (MoveFileExW), the same flags. */
static __inline BOOL vf2_long_MoveFileEx(const char *from, const char *to, DWORD flags) {
    wchar_t wideFrom[VF2_LONG_ROOM], wideTo[VF2_LONG_ROOM];
    if (vf2_long_short(from) && vf2_long_short(to)) return MoveFileExA(from, to, flags);
    if (!vf2_long_wide(from, wideFrom) || !vf2_long_wide(to, wideTo)) return FALSE;
    return MoveFileExW(wideFrom, wideTo, flags);
}

static __inline BOOL vf2_long_DeleteFile(const char *path) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return DeleteFileA(path);
    if (!vf2_long_wide(path, wide)) return FALSE;
    return DeleteFileW(wide);
}

static __inline DWORD vf2_long_GetFileAttributes(const char *path) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return GetFileAttributesA(path);
    if (!vf2_long_wide(path, wide)) return INVALID_FILE_ATTRIBUTES;
    return GetFileAttributesW(wide);
}

static __inline BOOL vf2_long_CreateDirectory(const char *path, LPSECURITY_ATTRIBUTES sa) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return CreateDirectoryA(path, sa);
    if (!vf2_long_wide(path, wide)) return FALSE;
    return CreateDirectoryW(wide, sa);
}

/* What FindFirstFile says of the exact path `path` (never a pattern): its attributes, the time it was last written
   and its reparse tag (dwReserved0), the search closed. FALSE, with GetLastError, when it is not found. */
static __inline BOOL vf2_long_find(const char *path, DWORD *attributes, FILETIME *written, DWORD *tag) {
    HANDLE h;
    if (vf2_long_short(path)) {
        WIN32_FIND_DATAA found;
        h = FindFirstFileA(path, &found);
        if (h == INVALID_HANDLE_VALUE) return FALSE;
        *attributes = found.dwFileAttributes;
        *written = found.ftLastWriteTime;
        *tag = found.dwReserved0;
    } else {
        WIN32_FIND_DATAW found;
        wchar_t wide[VF2_LONG_ROOM];
        if (!vf2_long_wide(path, wide)) return FALSE;
        h = FindFirstFileW(wide, &found);
        if (h == INVALID_HANDLE_VALUE) return FALSE;
        *attributes = found.dwFileAttributes;
        *written = found.ftLastWriteTime;
        *tag = found.dwReserved0;
    }
    FindClose(h);
    return TRUE;
}

/* ---- Virtual Families 1's four more (the same way: the ANSI call as it was below VF2_LONG_FROM, else the wide one
   on the long form) */

static __inline BOOL vf2_long_GetFileAttributesEx(const char *path, GET_FILEEX_INFO_LEVELS level, void *data) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return GetFileAttributesExA(path, level, data);
    if (!vf2_long_wide(path, wide)) return FALSE;
    return GetFileAttributesExW(wide, level, data);
}

static __inline BOOL vf2_long_RemoveDirectory(const char *path) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return RemoveDirectoryA(path);
    if (!vf2_long_wide(path, wide)) return FALSE;
    return RemoveDirectoryW(wide);
}

static __inline BOOL vf2_long_SetFileAttributes(const char *path, DWORD attributes) {
    wchar_t wide[VF2_LONG_ROOM];
    if (vf2_long_short(path)) return SetFileAttributesA(path, attributes);
    if (!vf2_long_wide(path, wide)) return FALSE;
    return SetFileAttributesW(wide, attributes);
}

/* A folder's listing: FindFirstFile on `pattern` ("<folder>\*"), each entry handed back as the ANSI call hands it
   (WIN32_FIND_DATAA: the wide call's entry with its names converted to the ANSI code page, as FindFirstFileA converts
   them). `*wide` says which call the search is (for vf2_long_find_next). */
static __inline void vf2_long_find_narrow(const WIN32_FIND_DATAW *w, WIN32_FIND_DATAA *a) {
    a->dwFileAttributes = w->dwFileAttributes;
    a->ftCreationTime = w->ftCreationTime;
    a->ftLastAccessTime = w->ftLastAccessTime;
    a->ftLastWriteTime = w->ftLastWriteTime;
    a->nFileSizeHigh = w->nFileSizeHigh;
    a->nFileSizeLow = w->nFileSizeLow;
    a->dwReserved0 = w->dwReserved0;
    a->dwReserved1 = w->dwReserved1;
    if (WideCharToMultiByte(CP_ACP, 0, w->cFileName, -1, a->cFileName, (int)sizeof(a->cFileName), 0, 0) <= 0)
        a->cFileName[0] = 0;
    if (WideCharToMultiByte(CP_ACP, 0, w->cAlternateFileName, -1, a->cAlternateFileName,
                            (int)sizeof(a->cAlternateFileName), 0, 0) <= 0)
        a->cAlternateFileName[0] = 0;
}

static __inline HANDLE vf2_long_find_first(const char *pattern, WIN32_FIND_DATAA *found, int *wide) {
    WIN32_FIND_DATAW w;
    wchar_t form[VF2_LONG_ROOM];
    HANDLE h;
    *wide = 0;
    if (vf2_long_short(pattern)) return FindFirstFileA(pattern, found);
    if (!vf2_long_wide(pattern, form)) return INVALID_HANDLE_VALUE;
    h = FindFirstFileW(form, &w);
    if (h == INVALID_HANDLE_VALUE) return h;
    *wide = 1;
    vf2_long_find_narrow(&w, found);
    return h;
}

static __inline BOOL vf2_long_find_next(HANDLE h, WIN32_FIND_DATAA *found, int wide) {
    WIN32_FIND_DATAW w;
    if (!wide) return FindNextFileA(h, found);
    if (!FindNextFileW(h, &w)) return FALSE;
    vf2_long_find_narrow(&w, found);
    return TRUE;
}
