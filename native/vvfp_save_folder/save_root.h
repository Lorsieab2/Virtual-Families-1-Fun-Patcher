/* The save root: the folder that stands in for Documents (docs/wip/custom-save-folder-plan.md).

   The player may pick, per patched copy of a game, a folder that replaces "Documents" for that copy; the game then
   keeps making its own LDW\<exe name> folders inside it, so with D:\My Saves picked the saves are in
   D:\My Saves\LDW\<exe name>.  Nothing set = Documents, exactly as the stock game.

   The choice is ONE file, the source of truth for that copy, beside the save folder companion in the patcher's files
   folder, named like the companion with ".txt" for ".dll" ("VVFP Save Folder.txt" beside "VVFP Save Folder.dll").
   UTF-8 (a byte-order mark is skipped), "key=value" lines, ';' comment lines and blank lines ignored:

       version=1
       folder=D:\My Saves
       notice_title=<the start notice's title, in the copy's language>
       notice_text=<its words, in the copy's language>

   An empty "folder=" or a missing file is the default (Documents).  The two notice lines are optional, written by
   the patcher (already translated, through its own translation lookup) only when the copy's language is not
   English; the companion shows them, with the W API, in its one notice at start (save_root_notice).  In both, "\n"
   is a line break and "\\" a backslash; nothing else is escaped.  In the text, the first "%s" is the folder the
   session saves in ("Documents\LDW\<the game's name>").  A line that is missing, empty, has any other escape or a
   control character, is not UTF-8, or is longer than SAVE_ROOT_TITLE_CAP / SAVE_ROOT_TEXT_CAP wide characters is
   not used: the companion's own English is shown.  The notice lines never decide the choice itself.  A file with another version, or one that cannot
   be read or parsed, is NOT a choice: it is reported as unusable (SAVE_ROOT_UNUSABLE).  The patcher's Python side
   (src/vv_save_folder.py here) reads and writes the same format.

   Patcher-neutral: every patcher copies this folder (native/vvfp_save_folder/) byte for byte.
   Header-only, file-static, kernel32 only. */
#ifndef SAVE_FOLDER_SAVE_ROOT_H
#define SAVE_FOLDER_SAVE_ROOT_H

#include <windows.h>

#define SAVE_ROOT_VERSION 1
/* The longest save root used: room is left under MAX_PATH for "\LDW\<exe name>\<the game's and the patcher's
   files>".  src/vv_save_folder.py ROOT_LIMIT is the same number. */
#define SAVE_ROOT_LIMIT 150
#define SAVE_ROOT_FILE_CAP 16384    /* the folder line and both notice lines at their longest fit with room */
#define SAVE_ROOT_TITLE_CAP 64      /* wide characters, without the NUL */
#define SAVE_ROOT_TEXT_CAP 1024

#define SAVE_ROOT_DEFAULT 0      /* no file, or an empty folder=: Documents */
#define SAVE_ROOT_SET 1          /* `out` holds the save root */
#define SAVE_ROOT_UNUSABLE -1    /* a file that is not a usable choice: nothing is redirected */

static int save_root_key(const char *line, int len, const char *key, const char **value, int *value_len) {
    int k = lstrlenA(key);
    if (len < k + 1 || CompareStringA(LOCALE_INVARIANT, NORM_IGNORECASE, line, k, key, k) != CSTR_EQUAL
        || line[k] != '=') {
        return 0;
    }
    *value = line + k + 1;
    *value_len = len - k - 1;
    return 1;
}

/* Parse the file's bytes.  `out` (MAX_PATH wide characters) receives the save root, without trailing backslashes
   (a drive root keeps its one: "D:\"). */
static int save_root_parse(const char *data, int size, wchar_t *out) {
    int at = 0;
    int version = 0;
    int have_folder = 0;
    const char *folder = NULL;
    int folder_len = 0;
    int n;
    if (size >= 3 && (unsigned char)data[0] == 0xEF && (unsigned char)data[1] == 0xBB
        && (unsigned char)data[2] == 0xBF) {
        at = 3;
    }
    while (at < size) {
        int start = at;
        int end;
        const char *value;
        int value_len;
        while (at < size && data[at] != '\n') {
            ++at;
        }
        end = at;
        ++at;
        if (end > start && data[end - 1] == '\r') {
            --end;
        }
        while (start < end && (data[start] == ' ' || data[start] == '\t')) {
            ++start;
        }
        if (start == end || data[start] == ';') {
            continue;
        }
        if (save_root_key(data + start, end - start, "version", &value, &value_len)) {
            int i;
            version = 0;
            for (i = 0; i < value_len; ++i) {
                if (value[i] < '0' || value[i] > '9' || version > 1000) {
                    return SAVE_ROOT_UNUSABLE;
                }
                version = version * 10 + (value[i] - '0');
            }
        } else if (save_root_key(data + start, end - start, "folder", &value, &value_len)) {
            have_folder = 1;
            folder = value;
            folder_len = value_len;
        }
        /* Any other key is for a later version of this file and is ignored. */
    }
    if (version != SAVE_ROOT_VERSION || !have_folder) {
        return SAVE_ROOT_UNUSABLE;
    }
    while (folder_len > 0 && (folder[folder_len - 1] == ' ' || folder[folder_len - 1] == '\t')) {
        --folder_len;
    }
    if (folder_len == 0) {
        return SAVE_ROOT_DEFAULT;
    }
    n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, folder, folder_len, out, MAX_PATH - 1);
    if (n <= 0) {
        return SAVE_ROOT_UNUSABLE;
    }
    out[n] = L'\0';
    for (; n > 0; --n) {
        if (out[n - 1] != L'\\' && out[n - 1] != L'/') {
            break;
        }
    }
    out[n] = L'\0';
    if (n == 2 && out[1] == L':') {
        out[2] = L'\\';            /* "D:" -> "D:\" (a drive root) */
        out[3] = L'\0';
        n = 3;
    }
    /* Absolute only: "X:\..." or "\\server\share\...".  Never the current directory. */
    if (!((n >= 3 && out[1] == L':' && out[2] == L'\\'
           && ((out[0] >= L'A' && out[0] <= L'Z') || (out[0] >= L'a' && out[0] <= L'z')))
          || (n >= 5 && out[0] == L'\\' && out[1] == L'\\' && out[2] != L'?' && out[2] != L'.'))) {
        return SAVE_ROOT_UNUSABLE;
    }
    if (n > SAVE_ROOT_LIMIT) {
        return SAVE_ROOT_UNUSABLE;
    }
    {
        int i;
        for (i = 0; i < n; ++i) {
            if (out[i] < 0x20 || out[i] == L'"' || out[i] == L'<' || out[i] == L'>' || out[i] == L'|'
                || out[i] == L'*' || out[i] == L'?' || (out[i] == L':' && i != 1)) {
                return SAVE_ROOT_UNUSABLE;
            }
        }
    }
    return SAVE_ROOT_SET;
}

/* One notice line's value (`key`, "notice_title" or "notice_text"), unescaped, as wide text of at most `cap`
   characters in `out` (cap + 1 room).  1 when it is there and usable; else 0, and the caller shows its English.
   The last line with the key counts, as for "folder". */
static int save_root_notice(const char *data, int size, const char *key, wchar_t *out, int cap) {
    static char bytes[SAVE_ROOT_FILE_CAP];
    const char *found = NULL;
    int found_len = 0;
    int at = 0;
    int n = 0;
    int i;
    if (size >= 3 && (unsigned char)data[0] == 0xEF && (unsigned char)data[1] == 0xBB
        && (unsigned char)data[2] == 0xBF) {
        at = 3;
    }
    while (at < size) {
        int start = at;
        int end;
        const char *value;
        int value_len;
        while (at < size && data[at] != '\n') {
            ++at;
        }
        end = at;
        ++at;
        if (end > start && data[end - 1] == '\r') {
            --end;
        }
        while (start < end && (data[start] == ' ' || data[start] == '\t')) {
            ++start;
        }
        if (start < end && data[start] != ';' && save_root_key(data + start, end - start, key, &value, &value_len)) {
            found = value;
            found_len = value_len;
        }
    }
    if (found == NULL || found_len <= 0 || found_len >= SAVE_ROOT_FILE_CAP) {
        return 0;
    }
    for (i = 0; i < found_len; ++i) {
        unsigned char c = (unsigned char)found[i];
        if (c == '\\') {
            if (i + 1 >= found_len) {
                return 0;                   /* a backslash that ends the line escapes nothing */
            }
            ++i;
            if (found[i] == 'n') {
                bytes[n++] = '\n';
            } else if (found[i] == '\\') {
                bytes[n++] = '\\';
            } else {
                return 0;                   /* no other escape */
            }
        } else if (c < 0x20 || c == 0x7F) {
            return 0;                       /* a raw control character: not this file's text */
        } else {
            bytes[n++] = (char)c;
        }
    }
    i = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes, n, NULL, 0);
    if (i <= 0 || i > cap) {
        return 0;                           /* not UTF-8, or longer than the notice allows */
    }
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes, n, out, cap);
    out[i] = L'\0';
    return 1;
}

/* The file's bytes, at most SAVE_ROOT_FILE_CAP - 1 of them: the size, SAVE_ROOT_DEFAULT's -2 when there is no
   file, or -1 when it cannot be read or is far too long to be this file. */
static int save_root_load(const wchar_t *path, char *data) {
    DWORD size = 0;
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
                              OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) {
        DWORD error = GetLastError();
        return (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND) ? -2 : -1;
    }
    if (!ReadFile(file, data, SAVE_ROOT_FILE_CAP, &size, NULL) || size >= SAVE_ROOT_FILE_CAP) {
        CloseHandle(file);
        return -1;
    }
    CloseHandle(file);
    return (int)size;
}

/* Read the file at `path` (wide) and parse it. */
static int save_root_read(const wchar_t *path, wchar_t *out) {
    static char data[SAVE_ROOT_FILE_CAP];
    int size = save_root_load(path, data);
    if (size < 0) {
        return size == -2 ? SAVE_ROOT_DEFAULT : SAVE_ROOT_UNUSABLE;
    }
    return save_root_parse(data, size, out);
}

/* The notice's title and text from the file at `path`, each 1 when usable (see save_root_notice). */
static void save_root_read_notice(const wchar_t *path, wchar_t *title, int *have_title, wchar_t *text,
                                  int *have_text) {
    static char data[SAVE_ROOT_FILE_CAP];
    int size = save_root_load(path, data);
    *have_title = size >= 0 && save_root_notice(data, size, "notice_title", title, SAVE_ROOT_TITLE_CAP);
    *have_text = size >= 0 && save_root_notice(data, size, "notice_text", text, SAVE_ROOT_TEXT_CAP);
}

#endif /* SAVE_FOLDER_SAVE_ROOT_H */
