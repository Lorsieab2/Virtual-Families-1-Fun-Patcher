/* The save root: the folder that stands in for Documents (docs/wip/custom-save-folder-plan.md).

   The player may pick, per patched copy of a game, a folder that replaces "Documents" for that copy; the game then
   keeps making its own LDW\<exe name> folders inside it, so with D:\My Saves picked the saves are in
   D:\My Saves\LDW\<exe name>.  Nothing set = Documents, exactly as the stock game.

   The choice is ONE file, the source of truth for that copy, beside the save folder companion in the patcher's files
   folder, named like the companion with ".txt" for ".dll" ("VVFP Save Folder.txt" beside "VVFP Save Folder.dll").
   UTF-8 (a byte-order mark is skipped), "key=value" lines, ';' comment lines and blank lines ignored:

       version=1
       folder=D:\My Saves

   An empty "folder=" or a missing file is the default (Documents).  A file with another version, or one that cannot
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
#define SAVE_ROOT_FILE_CAP 4096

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

/* Read the file at `path` (wide) and parse it. */
static int save_root_read(const wchar_t *path, wchar_t *out) {
    char data[SAVE_ROOT_FILE_CAP];
    DWORD size = 0;
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
                              OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) {
        DWORD error = GetLastError();
        return (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND) ? SAVE_ROOT_DEFAULT
                                                                                : SAVE_ROOT_UNUSABLE;
    }
    if (!ReadFile(file, data, sizeof data, &size, NULL) || size >= sizeof data) {
        CloseHandle(file);
        return SAVE_ROOT_UNUSABLE;          /* unreadable, or far too long to be this file */
    }
    CloseHandle(file);
    return save_root_parse(data, (int)size, out);
}

#endif /* SAVE_FOLDER_SAVE_ROOT_H */
