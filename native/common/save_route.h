/* save_route.h -- one folder per save (the owner, #38): the one native answer to "where does this DLL read and write
   a save's patcher file", the older layout's shared folder or the save's own. The native twin of
   patcher/vf1_save_layout.py `route` (docs/per-save-folders.md section 5): both always pick the same file.

       the older layout   <save folder>\Virtual Families 1 Patcher Data\<Kind>\<save file><ext>
       the save's own     <save folder>\Virtual Families 1 Patcher\Save <S>\Data\<Kind>\<save file><ext>

   <save file> is "Virtual Families<n>.ldw" (n = S, S + 20 or S + 40: S's own save and its two older copies). A
   helper file (".tmp", ".new", ".unreadable-<k>.dat") goes where its file goes: each caller routes the file and puts
   its helpers beside the answer (a writer's temporary file: vf1_route_temp), except a helper whose own place in the
   save's own folder is itself a link (rule 2). An earlier family's ".earlier-<k>.dat" file never moves: it is set aside in the older
   layout's folder (`older`, `olderFolder`), whatever the answer.

   NOTHING IS MOVED HERE, and no folder is made (but by a writer's own calls: vf1_route_make_older_folders and
   vf1_route_temp's older place). The answer is decided only by what is already there (never a clock,
   never a guess), so every DLL and the patcher read and write the same file:

     1. a save's own place that does not fit the path limit is never used: its length (the ANSI bytes of the path the
        DLLs build; a UTF-16 count is never longer) plus 32 (the longest helper name) must be below 260. A link on the
        way to it (rule 2) is still found and logged, as the Python writer's log_written looks at links only;
     2. nor is one with a link (a junction or a symbolic link) on the way from the save folder down to it: "Virtual
        Families 1 Patcher", "Save <S>", "Data", "<Kind>" or the file itself. The older place is used, never anything
        through the link, and a writer logs it in the Python router's words (vf1_route_note). A helper file's own
        place there that is a link counts too, for that helper (vf1_save_layout._link_at): vf1_route_temp (a writer)
        and vf1_route_helper give its older place, even when its file is ordinary and stays in the save's own place,
        and its writer logs it (vf1_route_note_at);
     3. only the older place has the file: the older place;
     4. only the save's own place has it: that place;
     5. both have it: the one written last (a tie: the save's own);
     6. neither has it: the save's own place once its "Save <S>\Data\<Kind>" folder exists (the player's "Move Files
        to Save Folders..." made it), else the older place.

   Something there that cannot be examined counts as there, as the patcher counts it. With no save's own folder at
   all, one file-system question is asked ("Virtual Families 1 Patcher" is not there) and the answer is the older
   place: each DLL behaves exactly as before routing.

   vf1_route_marker is how the patcher can tell that a DLL routes (docs/per-save-folders.md section 6): every DLL
   that includes this header and writes a routed file carries it.

   Header-only, file-static, kernel32 only, no C runtime, ANSI (the game's own paths are ANSI). Every question and
   folder here goes through long_path.h: a path past MAX_PATH (a deep save folder) by its wide "\\?\" form, a shorter
   one by the ANSI call as before. */
#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include "long_path.h"   /* every file call on a save's path, past MAX_PATH too */

#define VF1_ROUTE_DATA "Virtual Families 1 Patcher Data"   /* the older layout: one folder for every save */
#define VF1_ROUTE_SAVES "Virtual Families 1 Patcher"       /* the save's own folders: VF1_ROUTE_SAVES\Save <S> */
#define VF1_ROUTE_MAX_PATH 260                              /* the games' path limit */
#define VF1_ROUTE_HELPER_ROOM 32                            /* the longest helper name a writer adds */
#define VF1_ROUTE_CAP (MAX_PATH + 96)                       /* every path below: room for the longest older path */

static const char vf1_route_marker[] = "Virtual Families 1 per-save routing, version 1";

typedef struct Vf1Route {
    char path[VF1_ROUTE_CAP];         /* the place to read and write */
    char folder[VF1_ROUTE_CAP];       /* its folder ("...\<Kind>") */
    char parent[VF1_ROUTE_CAP];       /* the folder above it: "...\Virtual Families 1 Patcher Data" or "...\Save <S>\Data" */
    char older[VF1_ROUTE_CAP];        /* the older layout's path, whatever the answer */
    char olderFolder[VF1_ROUTE_CAP];  /* its folder */
    char olderParent[VF1_ROUTE_CAP];  /* "...\Virtual Families 1 Patcher Data" */
    char link[VF1_ROUTE_CAP];         /* the link found on the way to the save's own place, or "": `path` is then the older */
    int own;                          /* 1: `path` is in the save's own folder */
} Vf1Route;

static __inline unsigned vf1_route_len(const char *s) {
    unsigned n = 0;
    while (s[n]) ++n;
    return n;
}

/* `out` (`*n` characters so far, `cap` with the nul) + the first `len` characters of `s`; 0 when it does not fit. */
static __inline int vf1_route_put(char *out, unsigned *n, unsigned cap, const char *s, unsigned len) {
    unsigned i;
    if (*n + len + 1 > cap) return 0;
    for (i = 0; i < len; ++i) out[*n + i] = s[i];
    *n += len;
    out[*n] = 0;
    return 1;
}

static __inline int vf1_route_puts(char *out, unsigned *n, unsigned cap, const char *s) {
    return vf1_route_put(out, n, cap, s, vf1_route_len(s));
}

static __inline void vf1_route_copy(char *out, const char *s, unsigned len) {
    unsigned i;
    for (i = 0; i < len; ++i) out[i] = s[i];
    out[len] = 0;
}

static __inline char vf1_route_lower(char c) { return c >= 'A' && c <= 'Z' ? (char)(c + 32) : c; }

/* The slot (1..5) of save file `name` ("Virtual Families<n>.ldw", n = S, S + 20 or S + 40, any case), or 0 when it is
   not one save's (the options file "Virtual Families0.ldw" among them): vf1_save_layout._slot and _SAVE_FILE. */
static __inline int vf1_route_slot(const char *name) {
    static const char stem[] = "virtual families", tail[] = ".ldw";
    unsigned i = 0, k, digits = 0, value = 0;
    for (; stem[i]; ++i)
        if (vf1_route_lower(name[i]) != stem[i]) return 0;
    for (; name[i] >= '0' && name[i] <= '9'; ++i, ++digits)
        if (value < 1000) value = value * 10 + (unsigned)(name[i] - '0');
    if (!digits) return 0;
    for (k = 0; tail[k]; ++k)
        if (vf1_route_lower(name[i + k]) != tail[k]) return 0;
    if (name[i + k]) return 0;
    for (k = 0; k <= 40; k += 20)
        if (value >= k + 1 && value <= k + 5) return (int)(value - k);
    return 0;
}

#define VF1_ROUTE_ABSENT 0
#define VF1_ROUTE_FILE 1
#define VF1_ROUTE_DIR 2
#define VF1_ROUTE_UNKNOWN 3   /* there, but it cannot be examined: counted as there */

/* What is at `path` (never following a link at its last part), with its attributes and last-write time. Absent only
   for the errors the patcher takes for "not there" (Python's FileNotFoundError and NotADirectoryError). */
static __inline int vf1_route_probe(const char *path, DWORD *attributes, FILETIME *written) {
    WIN32_FILE_ATTRIBUTE_DATA info;
    DWORD error;
    if (vf2_long_GetFileAttributesEx(path, GetFileExInfoStandard, &info)) {
        *attributes = info.dwFileAttributes;
        if (written) *written = info.ftLastWriteTime;
        return (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) ? VF1_ROUTE_DIR : VF1_ROUTE_FILE;
    }
    error = GetLastError();
    switch (error) {
    case ERROR_FILE_NOT_FOUND: case ERROR_PATH_NOT_FOUND: case ERROR_INVALID_DRIVE: case ERROR_NO_MORE_FILES:
    case ERROR_BAD_NETPATH: case ERROR_BAD_NET_NAME: case ERROR_BAD_PATHNAME: case ERROR_FILENAME_EXCED_RANGE:
    case ERROR_DIRECTORY:
        return VF1_ROUTE_ABSENT;
    default:
        return VF1_ROUTE_UNKNOWN;
    }
}

/* A link (vf1_long_paths.is_link): a reparse point whose tag has the name-surrogate bit (a junction or a symbolic
   link; a OneDrive placeholder or a deduplicated file stands for its own data and is not one). */
static __inline int vf1_route_is_link(const char *path, DWORD attributes) {
    DWORD found = 0, tag = 0;
    FILETIME written;
    if (!(attributes & FILE_ATTRIBUTE_REPARSE_POINT)) return 0;
    if (!vf2_long_find(path, &found, &written, &tag)) return 0;   /* FindFirstFile on the path itself */
    return (found & FILE_ATTRIBUTE_REPARSE_POINT) && (tag & 0x20000000u) != 0;
}

/* `r` = where save file `save`'s (its full path, as the game's MakePath gives it) file of `kind` ("Children",
   "Skin Tones"...) with extension `ext` (".dat", ".txt") is read and written, by the rules at the top. 0 when `save`
   has no folder or no name, or the older layout's path does not fit VF1_ROUTE_CAP; `r` must not be used then. */
static __inline int vf1_route_sidecar(Vf1Route *r, const char *save, const char *kind, const char *ext) {
    static const char sep[] = "\\";
    char fresh[VF1_ROUTE_CAP], slot[2];
    unsigned n, cut, m = 0, f = 0, ends[5], i;
    int s, states[5], number, fits;
    DWORD attributes = 0;
    FILETIME newTime = { 0, 0 }, oldTime = { 0, 0 };
    if (!r || !save || !kind || !ext) return 0;
    r->path[0] = r->folder[0] = r->parent[0] = r->older[0] = r->olderFolder[0] = r->olderParent[0] = r->link[0] = 0;
    r->own = 0;
    n = vf1_route_len(save);
    cut = n;
    while (cut > 0 && save[cut - 1] != '\\' && save[cut - 1] != '/') --cut;
    if (cut == 0 || cut == n) return 0;
    /* the older layout's path, and its two folders */
    if (!vf1_route_put(r->older, &m, VF1_ROUTE_CAP, save, cut) || !vf1_route_puts(r->older, &m, VF1_ROUTE_CAP, VF1_ROUTE_DATA))
        return 0;
    vf1_route_copy(r->olderParent, r->older, m);
    if (!vf1_route_puts(r->older, &m, VF1_ROUTE_CAP, sep) || !vf1_route_puts(r->older, &m, VF1_ROUTE_CAP, kind))
        return 0;
    vf1_route_copy(r->olderFolder, r->older, m);
    if (!vf1_route_puts(r->older, &m, VF1_ROUTE_CAP, sep) || !vf1_route_put(r->older, &m, VF1_ROUTE_CAP, save + cut, n - cut)
        || !vf1_route_puts(r->older, &m, VF1_ROUTE_CAP, ext))
        return 0;
    vf1_route_copy(r->path, r->older, m);
    vf1_route_copy(r->folder, r->olderFolder, vf1_route_len(r->olderFolder));
    vf1_route_copy(r->parent, r->olderParent, vf1_route_len(r->olderParent));
    number = vf1_route_slot(save + cut);
    if (!number) return 1;                                   /* not one save's: never moves */
    /* the save's own place, and where each of its parts ends */
    slot[0] = (char)('0' + number);
    slot[1] = 0;
    if (!vf1_route_put(fresh, &f, VF1_ROUTE_CAP, save, cut) || !vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, VF1_ROUTE_SAVES))
        return 1;
    ends[0] = f;
    if (!vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, "\\Save ") || !vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, slot)) return 1;
    ends[1] = f;
    if (!vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, sep) || !vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, "Data")) return 1;
    ends[2] = f;
    if (!vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, sep) || !vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, kind)) return 1;
    ends[3] = f;
    if (!vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, sep) || !vf1_route_put(fresh, &f, VF1_ROUTE_CAP, save + cut, n - cut)
        || !vf1_route_puts(fresh, &f, VF1_ROUTE_CAP, ext))
        return 1;
    ends[4] = f;
    fits = f + VF1_ROUTE_HELPER_ROOM < VF1_ROUTE_MAX_PATH;
    /* 2. every part from "Virtual Families 1 Patcher" down to the file: a link on the way, the older place (also when
       it does not fit: the link is found, and a writer logs it, as Python's log_written does whatever the length) */
    for (i = 0; i < 5; ++i) states[i] = VF1_ROUTE_ABSENT;
    for (i = 0; i < 5; ++i) {
        char kept = fresh[ends[i]];
        fresh[ends[i]] = 0;
        s = vf1_route_probe(fresh, &attributes, i == 4 ? &newTime : 0);
        if ((s == VF1_ROUTE_FILE || s == VF1_ROUTE_DIR) && vf1_route_is_link(fresh, attributes)) {
            vf1_route_copy(r->link, fresh, ends[i]);
            return 1;
        }
        fresh[ends[i]] = kept;
        states[i] = s;
        if (s == VF1_ROUTE_ABSENT) break;                    /* nothing further down is there either */
    }
    if (!fits) return 1;                                     /* 1. it does not fit: the older place */
    if (states[4] == VF1_ROUTE_ABSENT) {
        if (states[3] != VF1_ROUTE_DIR) return 1;            /* 3, or 6 before the move: the older place */
        if (vf1_route_probe(r->older, &attributes, 0) != VF1_ROUTE_ABSENT) return 1;   /* 3 */
    } else {
        s = vf1_route_probe(r->older, &attributes, &oldTime);
        if (s == VF1_ROUTE_FILE && states[4] == VF1_ROUTE_FILE
            && (oldTime.dwHighDateTime > newTime.dwHighDateTime
                || (oldTime.dwHighDateTime == newTime.dwHighDateTime && oldTime.dwLowDateTime > newTime.dwLowDateTime)))
            return 1;                                        /* 5: the older place was written last */
    }
    /* 4, 5 (the save's own written last, or a tie) and 6 (its kind folder is there): the save's own place */
    vf1_route_copy(r->path, fresh, ends[4]);
    vf1_route_copy(r->folder, fresh, ends[3]);
    vf1_route_copy(r->parent, fresh, ends[2]);
    r->own = 1;
    return 1;
}

/* Whether the `n` characters at `a` are `b` (all of it), whatever their case. */
static __inline int vf1_route_is(const char *a, unsigned n, const char *b) {
    unsigned i;
    for (i = 0; i < n; ++i)
        if (!b[i] || vf1_route_lower(a[i]) != vf1_route_lower(b[i])) return 0;
    return b[n] == 0;
}

/* The helper file (its name plus `suffix`) of the file at `path`, a place vf1_route_sidecar gave (either one), into
   `out` (`cap`, the nul included): beside the file, except when the helper's own place in the save's own folder is
   itself a link (a junction or a symbolic link): then its older place, that link into `link` (`linkCap`; else ""),
   and with `make` the older layout's two folders made for it. Only `path`'s names are used (never a new answer of
   the router: the file may have moved since), and one question is asked: what is at the helper's own place. */
static __inline int vf1_route_helper_at(const char *path, const char *suffix, char *out, unsigned cap, char *link,
                                        unsigned linkCap, int make) {
    char own[VF1_ROUTE_CAP + VF1_ROUTE_HELPER_ROOM], older[VF1_ROUTE_CAP + VF1_ROUTE_HELPER_ROOM], stem[VF1_ROUTE_CAP];
    char slot[2];
    unsigned n, cut[5] = { 0, 0, 0, 0, 0 }, k = 0, i, save, name, m = 0, o = 0, made[2];
    int number, s;
    DWORD attributes = 0;
    const char *beside = path;
    if (!path || !suffix || !out || !link || !cap || !linkCap) return 0;
    out[0] = link[0] = 0;
    n = vf1_route_len(path);
    for (i = n; i > 0 && k < 5; --i)
        if (path[i - 1] == '\\' || path[i - 1] == '/') cut[k++] = i - 1;
    /* "<save>\<older layout>\<Kind>\<file>" or "<save>\<saves>\Save <S>\Data\<Kind>\<file>": `save` ends the save folder */
    if (k >= 3 && vf1_route_is(path + cut[2] + 1, cut[1] - cut[2] - 1, VF1_ROUTE_DATA)) {
        save = cut[2];
    } else if (k == 5 && vf1_route_is(path + cut[2] + 1, cut[1] - cut[2] - 1, "Data")
               && cut[2] - cut[3] == 7 && vf1_route_is(path + cut[3] + 1, 5, "Save ")
               && vf1_route_is(path + cut[4] + 1, cut[3] - cut[4] - 1, VF1_ROUTE_SAVES)) {
        save = cut[4];
    } else {
        save = 0;
    }
    name = cut[0] + 1;
    number = 0;
    if (k >= 3 && save) {
        /* the save file's own name: the file's, up to and with its ".ldw" */
        for (i = name; i < n && path[i] != '.'; ++i) {}
        if (i + 4 <= n && i + 4 - name < sizeof stem) {
            vf1_route_copy(stem, path + name, i + 4 - name);
            number = vf1_route_slot(stem);
        }
    }
    if (number) {
        slot[0] = (char)('0' + number);
        slot[1] = 0;
        /* both places of the helper: the save's own and the older one, "\<Kind>\<file>" being `path`'s own */
        if (!vf1_route_put(own, &m, sizeof own, path, save) || !vf1_route_puts(own, &m, sizeof own, "\\")
            || !vf1_route_puts(own, &m, sizeof own, VF1_ROUTE_SAVES) || !vf1_route_puts(own, &m, sizeof own, "\\Save ")
            || !vf1_route_puts(own, &m, sizeof own, slot) || !vf1_route_puts(own, &m, sizeof own, "\\")
            || !vf1_route_puts(own, &m, sizeof own, "Data")
            || !vf1_route_put(own, &m, sizeof own, path + cut[1], n - cut[1]) || !vf1_route_puts(own, &m, sizeof own, suffix))
            return 0;
        if (!vf1_route_put(older, &o, sizeof older, path, save) || !vf1_route_puts(older, &o, sizeof older, "\\"))
            return 0;
        made[0] = o + vf1_route_len(VF1_ROUTE_DATA);
        made[1] = made[0] + cut[0] - cut[1];
        if (!vf1_route_puts(older, &o, sizeof older, VF1_ROUTE_DATA)
            || !vf1_route_put(older, &o, sizeof older, path + cut[1], n - cut[1])
            || !vf1_route_puts(older, &o, sizeof older, suffix))
            return 0;
        s = vf1_route_probe(own, &attributes, 0);
        if ((s == VF1_ROUTE_FILE || s == VF1_ROUTE_DIR) && vf1_route_is_link(own, attributes)) {
            m = 0;
            if (!vf1_route_puts(link, &m, linkCap, own)) return 0;
            if (make)                                        /* the older layout's folder, then its kind's */
                for (i = 0; i < 2; ++i) {
                    char kept = older[made[i]];
                    older[made[i]] = 0;
                    vf2_long_CreateDirectory(older, 0);
                    older[made[i]] = kept;
                }
            m = 0;
            return vf1_route_puts(out, &m, cap, older);      /* 2. the helper's own place is a link: the older place */
        }
    }
    m = 0;
    return vf1_route_puts(out, &m, cap, beside) && vf1_route_puts(out, &m, cap, suffix);
}

/* A writer's temporary file (its name plus `suffix`: ".tmp", ".new") of the file at `path` (where the writer writes
   it, as vf1_route_sidecar gave it; `fileLink` the link the router found for the file, or ""), into `out` (`cap`, the
   nul included): beside the file, or in the older place when the temporary file's own place in the save's own
   folder is itself a link (it would be written through, even with its file ordinary): then the older layout's two
   folders are made, and `link` (`linkCap`) gets that link, else "". After writing it and moving it over `path`, the
   writer logs vf1_route_note_at(link, out): the Python writer's line for the helper (log_written), nothing without a
   link. With `fileLink` (the file itself is in the older place because of it, and the writer logs that) the
   temporary file is beside it and `link` is "". 0 when a path does not fit; `out` must not be used then. */
static __inline int vf1_route_temp(const char *path, const char *fileLink, const char *suffix, char *out, unsigned cap,
                                   char *link, unsigned linkCap) {
    unsigned m = 0;
    if (!path || !suffix || !out || !link || !cap || !linkCap) return 0;
    if (fileLink && fileLink[0]) {
        out[0] = link[0] = 0;
        return vf1_route_puts(out, &m, cap, path) && vf1_route_puts(out, &m, cap, suffix);
    }
    return vf1_route_helper_at(path, suffix, out, cap, link, linkCap, 1);
}

/* The place of a helper file of `r`'s file (as vf1_route_sidecar answered it): its name plus `suffix` (".tmp",
   ".new"), into `out` (`cap`, the nul included), the Python router's route of the helper's older place: beside the
   file, except when the helper's own place in the save's own folder is itself a link (rule 2): then its older place.
   `link` (`linkCap`) gets the link found on the way, the file's first (as _link_at gives it), or "": the line for the
   helper is vf1_route_note_at(link, out), the Python writer's (log_written). Nothing is made. 0 when a path does not
   fit; `out` and `link` must not be used then. */
static __inline int vf1_route_helper(const Vf1Route *r, const char *suffix, char *out, unsigned cap, char *link,
                                     unsigned linkCap) {
    unsigned m = 0, k = 0;
    if (!r || !suffix || !out || !link || !cap || !linkCap) return 0;
    if (r->link[0]) {
        out[0] = link[0] = 0;
        return vf1_route_puts(link, &k, linkCap, r->link) && vf1_route_puts(out, &m, cap, r->path)
            && vf1_route_puts(out, &m, cap, suffix);
    }
    return vf1_route_helper_at(r->path, suffix, out, cap, link, linkCap, 0);
}

/* The older layout's two folders, made: where an earlier family's file is set aside (it never moves). */
static __inline void vf1_route_make_older_folders(const Vf1Route *r) {
    vf2_long_CreateDirectory(r->olderParent, 0);
    vf2_long_CreateDirectory(r->olderFolder, 0);
}

/* `len` bytes of `line` (its "\r\n" included) appended to this DLL's own log: "<this DLL's name>.log" beside it. */
static __inline void vf1_route_log(const char *line, unsigned len) {
    wchar_t log[MAX_PATH + 8];
    HMODULE module = 0;
    HANDLE h;
    DWORD n, put = 0, i, dot = 0;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            (LPCWSTR)vf1_route_marker, &module))
        return;
    n = GetModuleFileNameW(module, log, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return;
    for (i = 0; i < n; ++i) {
        if (log[i] == L'\\' || log[i] == L'/') dot = 0;
        else if (log[i] == L'.') dot = i;
    }
    if (!dot) dot = n;
    log[dot] = L'.';
    log[dot + 1] = L'l';
    log[dot + 2] = L'o';
    log[dot + 3] = L'g';
    log[dot + 4] = 0;
    h = CreateFileW(log, FILE_APPEND_DATA, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    WriteFile(h, line, len, &put, 0);
    CloseHandle(h);
}

/* After a writer wrote `path` (a routed file in the older place:
   "<save folder>\Virtual Families 1 Patcher Data\<Kind>\<file>") with a link found at `link` on the way to the save's
   own place, the Python router's line
   (vf1_save_layout.LINK_WRITTEN, docs/per-save-folders.md section 5 rule 1), its paths relative to the save folder:
       A link (a junction or a symbolic link) was found at <link>, so <file> was written in the older place, <older
       folder>, instead.
   appended in English, as every log line, to this DLL's own log ("<this DLL's name>.log" beside it: vf1kids.log,
   vf1revive.log, vf1skin.log, vf1fun.log ...). Only writers call it; nothing when no link was found (`link` empty). */
static __inline void vf1_route_note_at(const char *link, const char *path) {
    static const char found[] = "A link (a junction or a symbolic link) was found at ", so[] = ", so ",
                      written[] = " was written in the older place, ", instead[] = ", instead.\r\n";
    char line[2 * VF1_ROUTE_CAP + 160], older[VF1_ROUTE_CAP];
    DWORD i;
    unsigned m = 0, len, cut[3] = { 0, 0, 0 }, k, save;
    if (!link || !link[0] || !path) return;
    len = vf1_route_len(path);
    /* the file's name, its folder (<Kind>) and the older layout's folder: the save folder is what is above them */
    for (k = 0, i = len; i > 0 && k < 3; --i)
        if (path[i - 1] == '\\') cut[k++] = i - 1;
    if (k < 3 || len >= sizeof older) return;
    save = cut[2] + 1;
    for (i = 0; i < save; ++i)
        if (link[i] != path[i]) return;                  /* a link outside this save folder: never */
    for (i = save; i < cut[0]; ++i) older[i - save] = path[i];
    older[cut[0] - save] = 0;
    if (!vf1_route_puts(line, &m, sizeof line, found) || !vf1_route_puts(line, &m, sizeof line, link + save)
        || !vf1_route_puts(line, &m, sizeof line, so) || !vf1_route_puts(line, &m, sizeof line, path + cut[0] + 1)
        || !vf1_route_puts(line, &m, sizeof line, written) || !vf1_route_puts(line, &m, sizeof line, older)
        || !vf1_route_puts(line, &m, sizeof line, instead))
        return;
    vf1_route_log(line, m);
}

/* The same for a writer that kept the whole answer. */
static __inline void vf1_route_note(const Vf1Route *r) {
    if (r) vf1_route_note_at(r->link, r->path);
}

/* Windows' own English words for `error` (FormatMessage's text, without its final period), into `out` (cap): the
   errors a rename beside the file gives from a table, so the line is English on any Windows, as every log line;
   any other from FormatMessage, in English when Windows has it, else in its own language. */
static __inline const char *vf1_route_error_words(DWORD error, char *out, unsigned cap) {
    static const struct { DWORD code; const char *words; } known[] = {
        { ERROR_FILE_NOT_FOUND, "The system cannot find the file specified" },
        { ERROR_PATH_NOT_FOUND, "The system cannot find the path specified" },
        { ERROR_ACCESS_DENIED, "Access is denied" },
        { ERROR_WRITE_PROTECT, "The media is write protected" },
        { ERROR_NOT_READY, "The device is not ready" },
        { ERROR_SHARING_VIOLATION, "The process cannot access the file because it is being used by another process" },
        { ERROR_LOCK_VIOLATION,
          "The process cannot access the file because another process has locked a portion of the file" },
        { ERROR_FILE_EXISTS, "The file exists" },
        { ERROR_INVALID_NAME, "The filename, directory name, or volume label syntax is incorrect" },
        { ERROR_BAD_PATHNAME, "The specified path is invalid" },
        { ERROR_ALREADY_EXISTS, "Cannot create a file when that file already exists" },
        { ERROR_FILENAME_EXCED_RANGE, "The filename or extension is too long" },
    };
    DWORD n, flags = FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS | FORMAT_MESSAGE_MAX_WIDTH_MASK;
    unsigned i;
    for (i = 0; i < sizeof known / sizeof known[0]; ++i)
        if (known[i].code == error) return known[i].words;
    n = FormatMessageA(flags, 0, error, MAKELANGID(LANG_ENGLISH, SUBLANG_ENGLISH_US), out, cap, 0);
    if (n == 0) n = FormatMessageA(flags, 0, error, 0, out, cap, 0);
    if (n == 0 || n >= cap) return "Windows has no words for it";
    while (n > 0 && (out[n - 1] == ' ' || out[n - 1] == '.' || out[n - 1] == '\r' || out[n - 1] == '\n')) --n;
    out[n] = 0;
    return n ? out : "Windows has no words for it";
}

/* A set-aside that failed is never silent. A DLL sets a save's unreadable file aside beside itself, where it was read
   ("<name less .dat>.unreadable-<k>.dat": never routed, never over another file, never deleted); when that rename
   fails (or no name is left), it calls this with the file and Windows' error, and this line is appended to the DLL's
   own log, as vf1_route_note_at's lines are:
       The unreadable file <path> could not be set aside (Windows error <number>: <Windows' words>), so it was kept
       where it is.
   The file is then left exactly as it was. `file` is how the line names it (vf1_route_aside_failed,
   vf1_route_earlier_aside_failed). */
static __inline void vf1_route_set_aside_failed(const char *file, const char *path, DWORD error) {
    static const char could[] = " could not be set aside (Windows error ", kept[] = "), so it was kept where it is.\r\n";
    char line[VF1_ROUTE_CAP + 400], number[12], words[256];
    unsigned m = 0, k = 0;
    DWORD v = error;
    do { number[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < sizeof number);
    if (!path || !vf1_route_puts(line, &m, sizeof line, file) || !vf1_route_puts(line, &m, sizeof line, path)
        || !vf1_route_puts(line, &m, sizeof line, could))
        return;
    while (k) if (!vf1_route_put(line, &m, sizeof line, &number[--k], 1)) return;
    if (!vf1_route_puts(line, &m, sizeof line, ": ")
        || !vf1_route_puts(line, &m, sizeof line, vf1_route_error_words(error, words, sizeof words))
        || !vf1_route_puts(line, &m, sizeof line, kept))
        return;
    vf1_route_log(line, m);
}

/* A save's unreadable file ("<name less .dat>.unreadable-<k>.dat") that could not be set aside. */
static __inline void vf1_route_aside_failed(const char *path, DWORD error) {
    vf1_route_set_aside_failed("The unreadable file ", path, error);
}

/* The same rule for an earlier family's file, set aside when a new family starts ("<name less .dat>.earlier-<k>.dat",
   in the older layout's folder, never moved again: vf1last's Last Names and Number Names files, vf1slots' list):
       The earlier family's file <path> could not be set aside (Windows error <number>: <Windows' words>), so it was
       kept where it is. */
static __inline void vf1_route_earlier_aside_failed(const char *path, DWORD error) {
    vf1_route_set_aside_failed("The earlier family's file ", path, error);
}
