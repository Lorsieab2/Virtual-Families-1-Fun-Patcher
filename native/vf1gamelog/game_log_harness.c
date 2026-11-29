/* Runtime harness for vf1gamelog.dll (native/vf1gamelog), the Virtual Villagers Fun Patcher's own harness
   (native/vvfp_game_log/game_log_harness.c) on Virtual Families 1.

   Includes the companion's source whole and drives the replacement writer, write_line(), exactly as the game's
   call sites do (the log object, a format and its values), against a folder of its own under %TEMP% and a clock of
   its own -- never the player's Documents\LDW.  tests/test_game_log.py builds it (32-bit MSVC) and runs it, and
   expects every check to pass:
     the line format (asctime, ": ", CR-LF, a '\n' in the text as CR-LF);
     lines kept across runs (append, never "wt");
     an exact repeat written once a minute with its count;
     the per-minute cap and its note;
     the roll-over at 4 MiB to "ldwLog <n>.txt" after the highest n;
     a value the format cannot read keeps the format, never faults;
     the install refuses code whose writer bytes differ, and writes jmp write_line; nop over matching bytes. */
#define _CRT_SECURE_NO_WARNINGS
#include "vf1gamelog.c"

#include <stdlib.h>

static int checks, failures;
static ULONGLONG fake_now = 1000000;   /* seconds since Windows started */
static SYSTEMTIME fake_date = {2026, 9, 1, 28, 23, 27, 56, 0};   /* Mon Sep 28 23:27:56 2026 */

static ULONGLONG fake_seconds(void) {
    return fake_now;
}

static void fake_local_time(SYSTEMTIME *now) {
    *now = fake_date;
}

static void check(int ok, const char *what) {
    ++checks;
    if (ok) {
        printf("  ok %s\n", what);
    } else {
        ++failures;
        printf("  FAIL %s\n", what);
    }
}

static wchar_t root[MAX_PATH];

static void path_of(const wchar_t *name, wchar_t *out) {
    _snwprintf(out, MAX_PATH, L"%ls\\%ls", folder, name);
    out[MAX_PATH - 1] = 0;
}

/* The whole of a file in the folder, NUL-terminated (caller frees); NULL when absent. */
static char *read_all(const wchar_t *name, long *size) {
    wchar_t path[MAX_PATH];
    FILE *f;
    char *data;
    long n;
    path_of(name, path);
    f = _wfopen(path, L"rb");
    if (f == NULL) {
        return NULL;
    }
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    data = (char *)malloc((size_t)n + 1);
    if (data == NULL) {
        fclose(f);
        return NULL;
    }
    n = (long)fread(data, 1, (size_t)n, f);
    data[n] = 0;
    fclose(f);
    if (size) *size = n;
    return data;
}

/* What asctime() prints for the harness's date, without its newline. */
static void stamp_of(char *out) {
    static const char *days[] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"};
    static const char *months[] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
    sprintf(out, "%.3s %.3s%3d %.2d:%.2d:%.2d %d", days[fake_date.wDayOfWeek], months[fake_date.wMonth - 1],
            fake_date.wDay, fake_date.wHour, fake_date.wMinute, fake_date.wSecond, fake_date.wYear);
}

static int count_of(const char *hay, const char *needle) {
    int n = 0;
    const char *p = hay;
    if (hay == NULL) return -1;
    while ((p = strstr(p, needle)) != NULL) {
        ++n;
        p += strlen(needle);
    }
    return n;
}

static int has(const char *hay, const char *needle) {
    return hay != NULL && strstr(hay, needle) != NULL;
}

/* A new run of the game: the process state starts over, the files stay. */
static void new_run(void) {
    if (file != INVALID_HANDLE_VALUE) {
        CloseHandle(file);
        file = INVALID_HANDLE_VALUE;
    }
    file_size = 0;
    have_last = 0;
    last_line[0] = 0;
    repeats = 0;
    rate_start = 0;
    rate_count = 0;
    rate_dropped = 0;
}

static void remove_folder(void) {
    wchar_t pattern[MAX_PATH], path[MAX_PATH];
    WIN32_FIND_DATAW f;
    HANDLE h;
    new_run();
    _snwprintf(pattern, MAX_PATH, L"%ls\\*", folder);
    h = FindFirstFileW(pattern, &f);
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if (f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;
            path_of(f.cFileName, path);
            DeleteFileW(path);
        } while (FindNextFileW(h, &f));
        FindClose(h);
    }
    RemoveDirectoryW(folder);
    RemoveDirectoryW(root);
}

int main(void) {
    wchar_t temp[MAX_PATH];
    char stamp[32], expect[512], *text;
    long size;
    int i;

    GetTempPathW(MAX_PATH, temp);
    _snwprintf(root, MAX_PATH, L"%lsvf1_game_log_harness_%lu", temp, GetCurrentProcessId());
    CreateDirectoryW(root, NULL);
    _snwprintf(folder, MAX_PATH, L"%ls\\Virtual Families", root);
    CreateDirectoryW(folder, NULL);
    folder_state = 1;                      /* never the real Documents\LDW */
    local_time = fake_local_time;
    seconds_now = fake_seconds;
    InitializeCriticalSection(&lock);
    lock_ready = 1;

    printf("== the line format ==\n");
    write_line(NULL, " Missing Graphic -> %s", "Images\\couch.png");
    write_line(NULL, "Font Image not found: %s\n", "SegoeUiBold18.png");
    write_line(NULL, "%s: %d", "a value", 42);
    text = read_all(L"ldwLog.txt", &size);
    stamp_of(stamp);
    _snprintf(expect, sizeof expect,
              "%s:  Missing Graphic -> Images\\couch.png\r\n"
              "%s: Font Image not found: SegoeUiBold18.png\r\n\r\n"
              "%s: a value: 42\r\n",
              stamp, stamp, stamp);
    check(text != NULL && strcmp(text, expect) == 0, "asctime stamp, the game's text, CR-LF, a newline in the text kept");
    free(text);
    {
        char out[64];
        unsigned int n;
        fake_date.wDay = 8;
        fake_date.wDayOfWeek = 2;
        n = stamp_text(out);
        out[n] = 0;
        stamp_of(stamp);
        check(strcmp(out, stamp) == 0 && strcmp(out, "Tue Sep  8 23:27:56 2026") == 0,
              "a one-digit day is padded with a space, as asctime does");
        fake_date.wDay = 28;
        fake_date.wDayOfWeek = 1;
    }

    printf("== lines are kept across runs ==\n");
    new_run();
    fake_now += 3600;
    write_line(NULL, "Seconds Timer out of bounds!");
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, "Images\\couch.png") && has(text, "Seconds Timer out of bounds!"),
          "a new run appends; the earlier run's lines stay");
    free(text);

    printf("== an exact repeat ==\n");
    for (i = 0; i < 500; ++i) {
        write_line(NULL, "Seconds Timer out of bounds!");
    }
    text = read_all(L"ldwLog.txt", &size);
    check(count_of(text, "Seconds Timer out of bounds!") == 1, "500 repeats within a minute write nothing more");
    free(text);
    fake_now += REPEAT_SECONDS;
    write_line(NULL, "Seconds Timer out of bounds!");
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, "(the line above was repeated 500 more times)\r\n")
          && count_of(text, "Seconds Timer out of bounds!") == 2, "after a minute: the count, then the line again");
    free(text);
    write_line(NULL, "Seconds Timer out of bounds!");
    write_line(NULL, "ldwSoundFx Missing File ->%s", "doorbell.ogg");
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, "(the line above was repeated 1 more time)\r\n")
          && has(text, "ldwSoundFx Missing File ->doorbell.ogg\r\n"), "a different line writes the count first");
    free(text);

    printf("== the per-minute cap ==\n");
    new_run();
    fake_now += 3600;
    for (i = 0; i < (int)RATE_LINES + 250; ++i) {
        write_line(NULL, " Missing Graphic -> %s", i % 2 ? "a.png" : "b.png");
    }
    text = read_all(L"ldwLog.txt", &size);
    check(count_of(text, " Missing Graphic -> ") == (int)RATE_LINES + 1, "at most 1000 lines in a minute");
    free(text);
    fake_now += RATE_SECONDS;
    write_line(NULL, " Missing Graphic -> %s", "b.png");
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, "(250 more lines were left out: the game wrote more than 1000 lines in a minute)\r\n")
          && count_of(text, " Missing Graphic -> ") == (int)RATE_LINES + 2,
          "the next minute says how many were left out, then goes on");
    free(text);

    printf("== roll-over ==\n");
    {
        wchar_t path[MAX_PATH];
        FILE *f;
        static char block[65536];
        long before;
        new_run();
        memset(block, 'x', sizeof block);
        path_of(L"ldwLog 3.txt", path);           /* an older roll-over: the next is 4 */
        f = _wfopen(path, L"wb");
        fputs("old\r\n", f);
        fclose(f);
        path_of(L"ldwLog - Copy.txt", path);      /* the player's own copy: not a number */
        f = _wfopen(path, L"wb");
        fclose(f);
        path_of(L"ldwLog.txt", path);
        f = _wfopen(path, L"ab");
        while (ftell(f) < (long)ROLL_BYTES - 50) {
            long left = (long)ROLL_BYTES - 50 - ftell(f);
            fwrite(block, 1, (size_t)(left < (long)sizeof block ? left : (long)sizeof block), f);
        }
        before = ftell(f);
        fclose(f);
        write_line(NULL, "ldwSoundFx Missing File ->%s and a line long enough to pass the cap", "doorbell.ogg");
        text = read_all(L"ldwLog 4.txt", &size);
        check(text != NULL && size == before, "the full file is kept whole as ldwLog 4.txt");
        free(text);
        text = read_all(L"ldwLog.txt", &size);
        stamp_of(stamp);
        _snprintf(expect, sizeof expect,
                  "%s: ldwSoundFx Missing File ->doorbell.ogg and a line long enough to pass the cap\r\n", stamp);
        check(text != NULL && strcmp(text, expect) == 0, "the new ldwLog.txt starts with the line that did not fit");
        free(text);
        text = read_all(L"ldwLog 3.txt", &size);
        check(text != NULL && strcmp(text, "old\r\n") == 0, "older roll-overs are never touched");
        free(text);
        text = read_all(L"ldwLog - Copy.txt", &size);
        check(text != NULL && size == 0, "a file named otherwise is never touched");
        free(text);
    }

    printf("== safety ==\n");
    write_line(NULL, "%s could not be read.", (const char *)(UINT_PTR)8);
    text = read_all(L"ldwLog.txt", &size);
    check(has(text, ": %s could not be read.\r\n"), "a value the format cannot read: the format is written, no fault");
    free(text);
    write_line(NULL, NULL);
    check(1, "a missing format is ignored");
    {
        /* The install over code of our own: refused when the bytes differ, jmp write_line; nop when they match. */
        unsigned char *code = (unsigned char *)VirtualAlloc(NULL, 4096, MEM_COMMIT | MEM_RESERVE,
                                                            PAGE_EXECUTE_READWRITE);
        unsigned int va = (unsigned int)(UINT_PTR)code, rel;
        memcpy(code, WRITER_STOCK, STOCK_LENGTH);
        code[12] = 0x3A;                       /* A New Home's jne +3Ah: not this game's writer */
        check(install(va, WRITER_STOCK) == 0 && install_state == -1 && memcmp(code + 13, WRITER_STOCK + 13, 3) == 0
              && code[0] == 0x56, "a writer whose bytes differ installs nothing and is left as it was");
        install_state = 0;
        code[12] = 0x38;
        check(install(va, WRITER_STOCK) == 1 && install_state == 1, "the stock writer's bytes install");
        memcpy(&rel, code + 1, 4);
        check(code[0] == 0xE9 && code[5] == 0x90 && va + 5 + rel == (unsigned int)(UINT_PTR)write_line
              && memcmp(code + 6, WRITER_STOCK + 6, STOCK_LENGTH - 6) == 0,
              "the writer's first six bytes become jmp write_line; nop, the rest unchanged");
        check(install(va, WRITER_STOCK) == 1, "a second Startup installs nothing more");
        VirtualFree(code, 0, MEM_RELEASE);
    }

    remove_folder();
    printf("== %d check(s), %d failure(s) ==\n", checks, failures);
    return failures ? 1 : 0;
}
